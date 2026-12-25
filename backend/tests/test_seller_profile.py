"""What the seller corrected stays corrected: the Product Model and the playbook they approve carry into later runs,
reach the search as criteria, and never inflate a fit number. Offline, synthetic companies and people only."""

from __future__ import annotations

import asyncio
import json
import shutil
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

import pytest

from phiuto import qualify, understand
from phiuto.config import BACKEND_DIR, Settings
from phiuto.context import Ctx
from phiuto.deliver import compute_confidence, draft_approach
from phiuto.gateway import FetchResult, Gateway, fixture_transport
from phiuto.models import (Company, CriterionResult, Evidence, GoalSpec, Lead, ModelField, Person, ProductModel,
                           RunOptions)
from phiuto.offline import OfflineLLM
from phiuto.schemas import CompanyAssessmentOut, ProductModelOut
from phiuto.seed import Exclusions
from phiuto.store import Store
from phiuto.strategy import (Claim, Ledger, SearchRecipe, _brief, _plan, _tier_rule, content_key, enrich_model,
                             load_strategy, seller_evidence, strategy_angles, validate_edited)
from phiuto.understand import compile_goal, crawl_seller, derive_product_model, settle_model
from phiuto.urls import normalise_url
from tests.conftest import await_status, hosted_config, join, wait_until
from tests.test_deliver import CO, _answer, _Drafting, _model_with_claims
from tests.test_strategy import _handmade, _model
from tests.test_understand_documents import add_text

FIXTURE_WEB = BACKEND_DIR / "tests" / "fixtures" / "web"
SITE = normalise_url("nordlys.example")
ADDED = "Has its own sustainability lead"


# ── a run's two Understand stages, and its "model" pause ──────────────────────


def read(settings: Settings, store: Store, run_id: str, *, refresh: bool = False, web: Path = FIXTURE_WEB,
         documents: tuple[str, ...] = (), options: RunOptions | None = None, site: str = SITE) -> SimpleNamespace:
    options = options or RunOptions()

    async def go() -> SimpleNamespace:
        store.create_run(run_id, site, options.model_dump())
        store.set_run_extras(run_id, {"document_ids": list(documents), "strategy": "auto", "refresh": refresh})
        llm = OfflineLLM(settings, 4.0)
        gw = Gateway(settings, store, transport=fixture_transport(web), trust_transport=True)
        ctx = Ctx(run_id=run_id, s=settings, store=store, gw=gw, llm=llm)
        try:
            model = await derive_product_model(ctx, site, await crawl_seller(ctx, site), options)
        finally:
            await gw.aclose()
        store.update_run(run_id, model_json=model.model_dump())          # what the engine stores before the pause
        return SimpleNamespace(ctx=ctx, model=model, llm=llm, events=store.events_after(run_id, 0))

    return asyncio.run(go())


def approve(run: SimpleNamespace, edit: Callable[[ProductModel], None] | None = None) -> ProductModel:
    """Answer the ``model`` pause the way the engine does: the browser posts the whole model back, edited or not."""
    posted = run.model.model_copy(deep=True)
    if edit:
        edit(posted)
    return settle_model(run.ctx, run.model, {"model": posted.model_dump()} if edit else {})


def reused(run: SimpleNamespace, what: str) -> list[dict]:
    return [e for e in run.events if e["data"].get("reused") == what]


def add_criterion(model: ProductModel) -> None:
    model.qualifying_attributes.append(ModelField(value=ADDED))


# ── a "not for" line is a gate ────────────────────────────────────────────────


def verdict(cid: str, outcome: str) -> CriterionResult:
    return CriterionResult(criterion_id=cid, text=cid, kind="hard", verdict=outcome,  # type: ignore[arg-type]
                           evidence=[Evidence(url="https://press.example/x", quote="q", grounded=True)])


def test_a_not_for_line_moves_no_fit_number_and_an_untested_one_is_still_said():
    real = [verdict("C-geo", "pass"), verdict("C-q1", "undecidable")]
    plain = compute_confidence(Lead(id="l", status="qualifying", company=CO, criteria=real), False, False)
    gated = compute_confidence(Lead(id="l", status="qualifying", company=CO, criteria=[
        *real, verdict("C-d1", "pass"), verdict("C-d2", "pass"), verdict("C-d3", "undecidable")]), False, False)
    assert (gated.company_fit, gated.headline) == (plain.company_fit, plain.headline) == (0.7, 0.42)
    assert "2 hard criterion could not be tested from public pages." in gated.basis


@pytest.mark.parametrize("verdicts, fit", [
    (("pass", "undecidable", "undecidable", "pass", "pass"), "undecidable"),     # one of three, gates aside
    (("pass", "pass", "undecidable", "undecidable", "undecidable"), "uncertain"),
    (("pass", "pass", "pass", "pass", "undecidable"), "uncertain"),              # an untested gate is no "fit"
    (("pass", "pass", "pass", "pass", "pass"), "fit")])
def test_a_passed_not_for_line_is_not_one_of_the_criteria_that_were_enough(settings, monkeypatch, verdicts, fit):
    results = [verdict(cid, outcome) for cid, outcome in zip(("C-geo", "C-sector", "C-q1", "C-d1", "C-d2"), verdicts)]

    async def gated(*_args):
        return results

    async def structured(*_args, **_kwargs):
        return CompanyAssessmentOut(is_operating_company=True, name="Fiktivia Pumpar AB", description="",
                                    description_quote="", sector="", country="", city="", employees="",
                                    employees_quote="", verdicts=[])

    monkeypatch.setattr(qualify, "_gate_verdicts", gated)
    company = Company(id="c", name="Fiktivia Pumpar AB", domain="fiktivia.example", website="https://fiktivia.example/")
    web = settings.data_dir / "web" / "fiktivia.example"
    web.mkdir(parents=True)
    said = "".join(f"<p>We have made pump number {n} in our own workshop in Sweden since {1970 + n}.</p>"
                   for n in range(12))
    (web / "index.html").write_text(f"<html><body><main><h1>Fiktivia Pumpar AB</h1>{said}</main></body></html>")

    async def go():
        gw = Gateway(settings, Store(settings.db_path), transport=fixture_transport(web.parent), trust_transport=True)
        ctx = Ctx(run_id="r1", s=settings, store=gw.store, gw=gw, llm=OfflineLLM(settings, 1.0))
        ctx.llm.structured = structured
        try:
            return await qualify.assess_company(ctx, GoalSpec(statement=""), _model(), company,
                                                Exclusions(GoalSpec(statement="")))
        finally:
            await gw.aclose()

    out = asyncio.run(go())
    assert getattr(out, "fit", None) == fit, getattr(out, "reason", "")


# ── what the seller approved at the "model" pause ─────────────────────────────


def test_a_changed_value_becomes_the_sellers_statement_and_an_untouched_one_keeps_the_servers_proof(settings, store):
    run = read(settings, store, "r1")
    assert run.model.offer.evidence[0].source_kind == "seller_site" and run.model.category.status == "inferred"

    def edit(model: ProductModel) -> None:
        model.offer.value = "CSRD reporting for food producers"
        model.category.status = "stated"                                      # a browser cannot vouch for itself
        model.category.evidence = [Evidence(url="https://nordlys.example/", quote="invented", grounded=True)]
        add_criterion(model)

    model = approve(run, edit)
    assert model.offer.status == "stated"
    assert [(e.source_kind, e.quote, e.url) for e in model.offer.evidence] == [
        ("seller_edit", "CSRD reporting for food producers", "")]
    assert model.category == run.model.category
    added = model.qualifying_attributes[-1]
    assert (added.value, added.status, added.evidence[0].source_kind) == (ADDED, "stated", "seller_edit")


def test_an_approved_model_is_what_the_next_run_reads_and_its_criteria_are_searched(settings, store):
    first = read(settings, store, "r1")

    def edit(model: ProductModel) -> None:
        model.offer.value = "CSRD reporting for food producers"
        add_criterion(model)

    approve(first, edit)
    second = read(settings, store, "r2")
    assert "product.model" not in second.llm.meter.lines
    assert second.model.offer.value == "CSRD reporting for food producers"
    assert second.model.offer.evidence[0].source_kind == "seller_edit"
    [said] = reused(second, "product_model")
    assert said["kind"] == "info" and "you approved" in said["message"]
    goal = compile_goal(second.model, RunOptions(), default_n=4, max_n=50)
    q = [(c.text, c.kind) for c in goal.criteria if c.id.startswith("C-q")]
    assert q == [(ADDED, "hard"), ("Runs its own production sites", "hard")]


def test_what_the_seller_took_out_is_not_brought_back_by_the_playbook(settings, store):
    first = read(settings, store, "r1")
    gone_sector = "Foundries and metalworking"
    gone_title = "Hållbarhetscontroller"
    gone_signal = "Is hiring a sustainability controller ahead of its first CSRD report"
    assert gone_sector in first.model.icp.sectors and gone_title in first.model.buying_group[0].titles
    assert gone_signal in [s.value for s in first.model.timing_signals]

    def edit(model: ProductModel) -> None:
        model.icp.sectors.remove(gone_sector)
        model.buying_group[0].titles.remove(gone_title)
        model.timing_signals = [s for s in model.timing_signals if s.value != gone_signal]

    def check(model: ProductModel) -> None:
        assert gone_sector not in model.icp.sectors and gone_title not in model.buying_group[0].titles
        assert gone_signal not in [s.value for s in model.timing_signals]

    check(approve(first, edit))
    second = read(settings, store, "r2")
    check(second.model)
    check(approve(second, add_criterion))               # a later correction keeps the earlier ones
    third = read(settings, store, "r3")
    check(third.model)
    assert ADDED in [a.value for a in third.model.qualifying_attributes]
    # and put back by the seller, it is theirs again
    approve(third, lambda model: model.icp.sectors.append(gone_sector))
    assert gone_sector in read(settings, store, "r4").model.icp.sectors


def approve_playbook(store: Store, run_id: str, summary: str) -> None:
    """What the approve route does with a posted playbook."""
    stored = store.run_strategy(run_id)
    edited = validate_edited({**stored, "summary": summary}, stored=stored).model_dump()
    version = store.save_strategy(stored["content_key"], {**edited, "seller_site": "nordlys.example"},
                                  status="approved")
    store.set_run_strategy(run_id, {**edited, "version": version})


def test_a_changed_site_keeps_what_was_approved_and_says_so(settings, store, tmp_path):
    first = read(settings, store, "r1")
    approve_playbook(store, "r1", "Manufacturers first.")
    approve(first, add_criterion)
    web = tmp_path / "web"
    shutil.copytree(FIXTURE_WEB, web)
    about = web / "nordlys.example" / "about.html"
    about.write_text(about.read_text().replace("</body>", "<p>We moved to a new office this winter.</p></body>"))
    store._run("DELETE FROM payloads")                       # the site as it is today, not yesterday's cached copy

    second = read(settings, store, "r2", web=web)
    assert ADDED in [a.value for a in second.model.qualifying_attributes]
    assert store.run_strategy("r2")["summary"] == "Manufacturers first."
    assert not {"product.model", "strategy.segments"} & set(second.llm.meter.lines)
    for what in ("product_model", "playbook"):
        [said] = reused(second, what)
        assert said["kind"] == "warn" and "changed since you approved" in said["message"]
    # the reused playbook keeps the key it is stored under, so approving it again keeps its link to what it was read from
    assert store.run_strategy("r2")["content_key"] == store.run_strategy("r1")["content_key"]


def test_a_customers_list_chosen_after_an_approval_is_still_never_returned(settings, store):
    approve(read(settings, store, "r1"), add_criterion)
    listing = add_text(store, "customers.csv", "customers", "Company\nFiktivia Kunder AB\n")
    second = read(settings, store, "r2", documents=(listing["id"],))
    assert reused(second, "product_model") and "Fiktivia Kunder AB" in second.model.named_customers
    goal = compile_goal(second.model, RunOptions(), default_n=4, max_n=50)
    assert "Fiktivia Kunder AB" in goal.exclusions


def test_two_tenants_of_one_hosting_platform_do_not_share_an_approval(settings, store, tmp_path):
    web = tmp_path / "web"
    for host in ("nordlys.web.app", "sydlys.web.app"):
        shutil.copytree(FIXTURE_WEB / "nordlys.example", web / host)
    approve(read(settings, store, "r1", web=web, site=normalise_url("nordlys.web.app")), add_criterion)
    other = read(settings, store, "r2", web=web, site=normalise_url("sydlys.web.app"))
    assert ADDED not in [a.value for a in other.model.qualifying_attributes]
    again = read(settings, store, "r3", web=web, site=normalise_url("nordlys.web.app"))
    assert ADDED in [a.value for a in again.model.qualifying_attributes]


def test_refresh_reads_again_and_what_is_approved_then_replaces_the_old(settings, store):
    first = read(settings, store, "r1")
    approve_playbook(store, "r1", "Manufacturers first.")
    approve(first, add_criterion)
    fresh = read(settings, store, "r2", refresh=True)
    assert "product.model" in fresh.llm.meter.lines
    assert ADDED not in [a.value for a in fresh.model.qualifying_attributes]
    assert approve(fresh) is fresh.model                                      # approved as it stands
    after = read(settings, store, "r3")
    assert ADDED not in [a.value for a in after.model.qualifying_attributes]
    assert store.run_strategy("r3")["summary"] != "Manufacturers first."
    assert "product.model" not in after.llm.meter.lines


def test_what_an_erasure_rewrote_while_the_run_waited_is_not_saved_back(settings, store):
    approve(read(settings, store, "r1"), add_criterion)
    fresh = read(settings, store, "r2", refresh=True)
    store.update_run("r2", model_json={**fresh.model.model_dump(), "named_customers": []})     # the rewritten copy
    before = store.latest_seller_model(status="approved")["id"]
    approve(fresh)
    assert store.latest_seller_model(status="approved")["id"] == before


def test_approving_without_a_change_pins_nothing(settings, store):
    approve(read(settings, store, "r1"))
    approve(read(settings, store, "r2"), lambda model: None)                  # the whole model posted back as shown
    assert store.latest_seller_model(status="approved") is None and store.latest_strategy(status="approved") is None


def test_deleting_a_document_deletes_what_was_approved_from_it(settings, store):
    deck = add_text(store, "deck.md", "material", "# Nordlys\n\nWe sell to manufacturers in Sweden.\n")
    approve(read(settings, store, "r1", documents=(deck["id"],)), add_criterion)
    second = read(settings, store, "r2")                     # the document no longer chosen: still the approved model
    first_saved = store.latest_seller_model(status="approved")["id"]
    approve(second, lambda model: setattr(model, "tone", "Short and plain."))
    assert store.latest_seller_model(status="approved")["id"] != first_saved
    store.delete_document(deck["id"])
    assert store.latest_seller_model(status="approved") is None


# ── how the seller's words become criteria ────────────────────────────────────


def theirs(value: str) -> ModelField:
    return ModelField(value=value, status="stated", evidence=[seller_evidence(value)])


def criteria(model: ProductModel, prefix: str, options: RunOptions | None = None) -> list[tuple[str, str]]:
    goal = compile_goal(model, options or RunOptions(), default_n=4, max_n=50)
    return [(c.text.removeprefix("Is NOT this kind of company: "), c.kind)
            for c in goal.criteria if c.id.startswith(prefix)]


def test_the_sellers_criteria_take_the_hard_slots_and_none_is_dropped_unsaid():
    model = _model()
    model.qualifying_attributes += [ModelField(value="Exports to the EU"), theirs("Has a works council")]
    assert criteria(model, "C-q") == [("Has a works council", "hard"), ("Runs its own production sites", "hard")]
    model.qualifying_attributes += [theirs("Files an annual report"), theirs("Buys raw materials abroad")]
    assert criteria(model, "C-q") == [("Has a works council", "hard"), ("Files an annual report", "hard"),
                                      ("Buys raw materials abroad", "soft")]
    goal = compile_goal(model, RunOptions(), default_n=4, max_n=50)
    assert any("count toward company fit and reject nobody" in a for a in goal.assumptions)


def test_a_not_for_line_every_segment_gives_or_the_seller_wrote_reaches_the_goal():
    model, playbook = _model(), _handmade()
    model.disqualifiers = [ModelField(value=f"inferred {i}") for i in range(3)]
    other = playbook.segments[0].model_copy(update={"id": "two", "name": "Foundries"}, deep=True)
    playbook.segments.append(other)
    playbook.segments[0].disqualifiers = [Claim(text="Public bodies"), Claim(text="Only the first segment's")]
    other.disqualifiers = [Claim(text="Public bodies"),
                           Claim(text="Franchises", status="stated", evidence=[seller_evidence("Franchises")])]
    enriched = enrich_model(model, playbook)
    assert [d.value for d in enriched.playbook_not_for] == ["Franchises", "Public bodies"]
    assert enriched.disqualifiers == model.disqualifiers
    assert enrich_model(enriched, playbook).playbook_not_for == enriched.playbook_not_for
    assert [text for text, _kind in criteria(enriched, "C-d")] == [
        "Franchises", "Public bodies", "inferred 0", "inferred 1"]
    enriched.disqualifiers.append(theirs("Resellers"))             # the seller's own, past the first two inferred
    assert [text for text, _kind in criteria(enriched, "C-d")][:2] == ["Resellers", "Franchises"]


def test_too_many_not_for_lines_are_said_not_silently_cut():
    goal = compile_goal(_model(), RunOptions(disqualifiers=[f"kind {i}" for i in range(6)]), default_n=4, max_n=50)
    assert len([c for c in goal.criteria if c.id.startswith("C-d")]) == 4
    assert any("Only the first 4" in a for a in goal.assumptions)


def test_a_playbook_criterion_the_seller_rewrote_is_a_hard_criterion_of_the_goal():
    model = _model()
    model.qualifying_attributes.append(ModelField(value="Exports to the EU"))        # both hard slots are taken
    stored = _handmade().model_dump()
    posted = _handmade().model_dump()
    posted["segments"][0]["criteria"][2]["text"] = "Has more than 200 employees"     # third shared, and a size
    posted["segments"][0]["criteria"][4]["kind"] = "hard"                            # only its kind changed
    enriched = enrich_model(model, validate_edited(posted, stored=stored))
    assert criteria(enriched, "C-q") == [("Has more than 200 employees", "hard"),
                                         ("Has budget for software", "hard")]


def test_a_query_the_seller_rewrote_is_run(settings, store):
    read(settings, store, "r1")
    stored = store.run_strategy("r1")
    recipes = stored["segments"][0]["recipes"]
    at = next(i for i, r in enumerate(recipes) if r["origin"] == "baseline")
    posted = load_strategy(stored).model_dump()
    posted["segments"][0]["recipes"][at]["query"] = "plastics moulders listed by a trade fair in Borås"
    goal = GoalSpec(statement="x", geographies=["Sweden"])
    angles = lambda playbook: " ".join(a for wave in range(1, 6) for a in strategy_angles(playbook, goal, wave))  # noqa: E731
    edited = validate_edited(posted, stored=stored)
    assert edited.segments[0].recipes[at].origin == "research" and "Borås" in angles(edited)
    untouched = validate_edited(stored, stored=stored)
    assert untouched.segments[0].recipes[at].origin == "baseline"
    assert isinstance(untouched.segments[0].recipes[at], SearchRecipe)


def test_who_the_seller_does_not_sell_to_is_in_the_brief_and_in_the_key():
    model, told = _model(), RunOptions(disqualifiers=["Public sector bodies"])
    ledger = Ledger([])
    brief = _brief(model, ledger, ["Sweden"], True, told, [])
    [line] = [line for line in brief.splitlines() if line.startswith("NOT FOR: ")]
    assert "Public sector bodies [stated]" in line
    assert "Public sector bodies" not in _brief(model, ledger, ["Sweden"], True, RunOptions(), [])
    plain = content_key("nordlys.example", [], RunOptions())
    assert content_key("nordlys.example", [], told) != plain
    assert content_key("nordlys.example", [], RunOptions(disqualifiers=[" "])) == plain


def test_the_playbook_promises_no_tiering_or_outcome_marking_that_nothing_does():
    segment = _handmade().segments[0]
    assert _tier_rule(segment).endswith("no lead is sorted into them for you.")
    ninety = _plan([segment], 20, False)[-1].action
    assert "outcomes you marked" not in ninety and "your conversations showed" in ninety


# ── a draft may name the person it is written to ──────────────────────────────


def test_greeting_the_recipient_by_name_and_title_is_not_an_unsupported_claim():
    person = Person(id="p", name="Tora Syntetsson", title="Hållbarhetschef", function="Sustainability")
    lead = Lead(id="l", status="qualifying", company=CO.model_copy(update={"description": "builds pumps"}),
                person=person)
    opener = "Your pumps caught my eye (F1). Is this yours, Tora, as Hållbarhetschef? Worth a call?"
    ctx = _Drafting(_answer(opener=opener, angle="Lead with their pumps (F1).", fact_ids_used=["F1"]))
    ctx.s = SimpleNamespace(draft_claim_check="full", use_jev=False)
    draft = asyncio.run(draft_approach(ctx, lead, _model_with_claims(), GoalSpec(statement="x")))
    assert draft is not None and "Tora, as Hållbarhetschef" in draft.opener


# ── through the API: approve in one run, search with it in the next ───────────


@pytest.fixture
def client(serve):
    return serve(hosted_config())


def test_a_correction_approved_over_the_api_is_what_the_next_run_searches(client):
    karin = join(client, "karin@nordlys.example")
    run_id = karin.run_to("awaiting_user", options={"n_leads": 3, "review": True})
    store = client.app.state.workspaces.store_for(karin.workspace_id)
    shown = karin.get(f"/api/runs/{run_id}").json()
    model, playbook = shown["model"], {**shown["strategy"], "summary": "Manufacturers first."}
    model["qualifying_attributes"].append({"value": ADDED})
    assert karin.post(f"/api/runs/{run_id}/approve", json={
        "stage": "model", "model": model, "strategy": playbook, "review_token": shown["review_token"],
    }).json() == {"ok": True}
    wait_until(lambda: (store.get_run(run_id)["status"], store.get_run(run_id)["stage"]) == ("awaiting_user", "plan"))
    planned = karin.get(f"/api/runs/{run_id}").json()                   # what the plan pause shows
    assert [c["text"] for c in planned["goal"]["criteria"] if c["id"] == "C-q1"] == [ADDED]
    assert planned["model"]["qualifying_attributes"][-1]["evidence"][0]["source_kind"] == "seller_edit"
    assert store.latest_strategy(status="approved", site="nordlys.example")["summary"] == "Manufacturers first."
    karin.post(f"/api/runs/{run_id}/cancel")
    await_status(client, run_id, "cancelled", karin.workspace_id)

    again = karin.run_to("awaiting_user", options={"n_leads": 3, "review": True})
    second = karin.get(f"/api/runs/{again}").json()
    assert ADDED in [a["value"] for a in second["model"]["qualifying_attributes"]]
    assert second["strategy"]["summary"] == "Manufacturers first."
    said = [e["message"] for e in store.events_after(again, 0)
            if e["data"].get("reused") in ("product_model", "playbook")]
    assert len(said) == 2 and all("approved" in message for message in said)
    karin.post(f"/api/runs/{again}/cancel")
    await_status(client, again, "cancelled", karin.workspace_id)

    # asked to read again, and approved unedited: what was read now is what later runs start from
    kept = store.latest_seller_model(status="approved")["id"]
    fresh = karin.run_to("awaiting_user", options={"n_leads": 3, "review": True}, refresh=True)
    assert karin.post(f"/api/runs/{fresh}/approve", json={"stage": "model"}).json() == {"ok": True}
    wait_until(lambda: (store.get_run(fresh)["status"], store.get_run(fresh)["stage"]) == ("awaiting_user", "plan"))
    replaced = store.latest_seller_model(status="approved")
    assert replaced["id"] != kept and ADDED not in [a["value"] for a in replaced["qualifying_attributes"]]
    karin.post(f"/api/runs/{fresh}/cancel")


def test_criteria_past_the_last_slot_are_counted_out_loud():
    model = _model()
    model.qualifying_attributes += [theirs(f"Criterion number {i}") for i in range(9)]
    goal = compile_goal(model, RunOptions(), default_n=4, max_n=50)
    assert len([c for c in goal.criteria if c.id.startswith("C-q")]) == 6
    said = " ".join(goal.assumptions)
    assert "the next 4 count toward company fit and reject nobody" in said and "The last 3 are not tested" in said


def test_one_not_for_line_written_two_unicode_ways_takes_one_slot():
    lines = ["Caf\u00e9 chains", "Cafe\u0301 chains"]
    goal = compile_goal(_model(), RunOptions(disqualifiers=lines), default_n=4, max_n=50)
    assert sum("chains" in c.text for c in goal.criteria) == 1


@pytest.mark.parametrize(("lo", "hi"), [(500, 10), (-5, 0), (0, -1)])
def test_a_size_read_from_the_site_that_is_no_range_is_left_out_and_said(lo, hi):
    raw = json.loads((Path(__file__).parent / "fixtures" / "llm" / "product_model.json").read_text())
    raw.update(icp_size_min=lo, icp_size_max=hi)
    page = FetchResult(url="https://acme.example/", final_url="https://acme.example/", html="<p>Acme.</p>",
                       fetched_at="2026-12-25T00:00:00Z")
    model = understand._assemble(ProductModelOut.model_validate(raw), "https://acme.example/", [page],
                                 understand._Listed(), people=True)
    assert (model.icp.size_min, model.icp.size_max) == (None, None)
    assert any(flag.startswith("The company size read from your site is not used") for flag in model.gaps_flagged)


def test_a_saved_band_that_is_no_range_filters_nothing_and_says_why():
    model = _model()
    model.icp.size_min, model.icp.size_max = 500, 10
    goal = compile_goal(model, RunOptions(), default_n=4, max_n=50)
    assert not any(c.id == "C-size" for c in goal.criteria)
    assert any("Company size is not used as a filter." in a for a in goal.assumptions)
