"""What the seller approves at a review pause, and what the engine keeps of it: nothing erased or deleted while the
run waited comes back through the approval. Offline, synthetic companies and people only."""

from __future__ import annotations

import asyncio
import json
import shutil
from datetime import datetime, timedelta, timezone

import pytest

from phiuto import engine as engine_module
from phiuto import offline, understand
from phiuto.engine import Engine
from phiuto.config import BACKEND_DIR
from phiuto.models import ModelField, ProductModel, RunOptions
from phiuto.strategy import validate_edited
from phiuto.understand import compile_goal, settle_model
from phiuto.urls import normalise_url
from tests.conftest import PASSWORD, await_status, hosted_config, join, wait_until
from tests.test_api_hosted import upload
from tests.test_engine_robustness import _at_the_clock
from tests.test_seller_profile import ADDED, FIXTURE_WEB, add_criterion, approve, read, reused
from tests.test_understand_documents import add_text

PERSON = "Tora Syntetsson"
SAID = f"Nordlys saved us weeks of reporting work, says {PERSON} at Bergslagen."
DECK = "Our own deck says Fiktivia Pumpar cut its reporting time in half."
REVIEWED = {"n_leads": 3, "review": True}


def holds(value: object, words: str) -> bool:
    return words in json.dumps(value, ensure_ascii=False, default=str)


def quoting(monkeypatch, quote: str, source_url: str) -> None:
    """The offline model quotes ``quote`` as the proof of its first value proposition."""
    original = offline._product_model

    def patched(user):
        out = json.loads(json.dumps(original(user)))
        out["value_props"][0].update(quote=quote, source_url=source_url)
        return out

    monkeypatch.setattr(offline, "_product_model", patched)


# ── a person erased while the run waits ───────────────────────────────────────


@pytest.fixture
def client(serve, tmp_path, monkeypatch):
    web = tmp_path / "web"
    shutil.copytree(FIXTURE_WEB, web)
    about = web / "nordlys.example" / "about.html"
    about.write_text(about.read_text().replace("</body>", f"<p>{SAID}</p></body>"))
    monkeypatch.setattr(engine_module, "FIXTURE_WEB", web)
    quoting(monkeypatch, SAID, "https://nordlys.example/about")
    return serve(hosted_config())


def parked(store, run_id: str, stage: str) -> None:
    wait_until(lambda: (store.get_run(run_id)["status"], store.get_run(run_id)["stage"]) == ("awaiting_user", stage))


def stop(client, tenant, run_id: str) -> None:
    tenant.post(f"/api/runs/{run_id}/cancel")
    await_status(client, run_id, "cancelled", tenant.workspace_id)


@pytest.mark.parametrize("edit", ["model", "playbook", "none"])
def test_a_person_erased_at_the_model_pause_does_not_come_back_with_the_approval(client, edit):
    karin = join(client, "karin@nordlys.example")
    run_id = karin.run_to("awaiting_user", options=REVIEWED)
    store = client.app.state.workspaces.store_for(karin.workspace_id)
    assert holds(store.get_run(run_id)["model"], PERSON), "the model the seller is shown quotes the person"

    store.erase_person_report(PERSON, "nordlys.example")
    shown = karin.get(f"/api/runs/{run_id}").json()                       # the reload a stale tab is told to make
    body = {"stage": "model", "review_token": shown["review_token"]}
    if edit == "model":
        body["model"] = {**shown["model"], "tone": "Short and plain."}
    if edit == "playbook":
        body["strategy"] = {**shown["strategy"], "summary": "Manufacturers first."}
    assert karin.post(f"/api/runs/{run_id}/approve", json=body).json() == {"ok": True}
    parked(store, run_id, "plan")

    run = store.get_run(run_id)
    for column in ("model", "strategy", "goal", "plan"):
        assert not holds(run[column], PERSON), column
    assert not holds(store.latest_seller_model(status="approved"), PERSON)
    stop(client, karin, run_id)
    again = karin.run_to("awaiting_user", options=REVIEWED)
    assert not holds(store.get_run(again)["model"], PERSON), "the next run's model"
    assert not holds(store.export_all(), PERSON)
    stop(client, karin, again)


@pytest.mark.parametrize("patch", [{}, {"n_leads": 2}])
def test_a_person_erased_at_the_plan_pause_does_not_reach_the_search_that_follows(client, monkeypatch, patch):
    real, drafted_from = engine_module.draft_approach, []

    async def draft(ctx, lead, model, goal, **kw):
        drafted_from.append(model.model_dump())
        return await real(ctx, lead, model, goal, **kw)

    monkeypatch.setattr(engine_module, "draft_approach", draft)
    karin = join(client, "karin@nordlys.example")
    run_id = karin.run_to("awaiting_user", options=REVIEWED)
    store = client.app.state.workspaces.store_for(karin.workspace_id)
    assert karin.post(f"/api/runs/{run_id}/approve", json={"stage": "model"}).json() == {"ok": True}
    parked(store, run_id, "plan")

    store.erase_person_report(PERSON, "nordlys.example")
    assert karin.post(f"/api/runs/{run_id}/approve",
                      json={"stage": "plan", "options": patch}).json() == {"ok": True}
    await_status(client, run_id, "done", karin.workspace_id)

    assert drafted_from and not holds(drafted_from, PERSON), "what the drafts were written from"
    run = store.get_run(run_id)
    for column in ("model", "goal", "plan", "result"):
        assert not holds(run[column], PERSON), column


# ── a document deleted while the run waits ────────────────────────────────────


@pytest.fixture
def deck(store, monkeypatch):
    doc = add_text(store, "deck.md", "material", f"# Deck\n\n{DECK}\n")
    quoting(monkeypatch, DECK, f"upload://{doc['id']}/1")
    return doc


def nothing_kept_of_the_deck(settings, store, settled) -> None:
    assert not holds(settled.model_dump(), DECK), "the model this run searches with"
    assert not holds(store.latest_seller_model(status="approved"), DECK)
    assert not holds(store.export_all(), DECK)
    assert not holds(read(settings, store, "later").model.model_dump(), DECK), "the next run's model"


def test_a_deleted_documents_quotes_do_not_come_back_with_an_edit(settings, store, deck):
    run = read(settings, store, "r1", documents=(deck["id"],))
    assert holds(run.model.model_dump(), DECK)

    store.delete_document(deck["id"])
    posted = {**store.get_run("r1")["model"], "tone": "Short."}              # the scrubbed copy, as reloaded
    nothing_kept_of_the_deck(settings, store, settle_model(run.ctx, run.model, {"model": posted}))


def test_a_run_that_reused_a_version_read_from_the_document_loses_it_too(settings, store, deck):
    approve(read(settings, store, "r1", documents=(deck["id"],)), lambda model: setattr(model, "tone", "Short."))
    second = read(settings, store, "r2")                       # the deck not chosen: the approved model quotes it
    assert holds(second.model.model_dump(), DECK)

    store.delete_document(deck["id"])
    assert not holds(store.get_run("r2")["model"], DECK)
    posted = {**store.get_run("r2")["model"], "tone": "Plain."}
    nothing_kept_of_the_deck(settings, store, settle_model(second.ctx, second.model, {"model": posted}))


def test_a_run_that_quotes_a_deleted_document_is_scrubbed_though_it_never_chose_it(store):
    doc = add_text(store, "deck.md", "material", f"# Deck\n\n{DECK}\n")
    store.create_run("r1", "https://nordlys.example/", {})
    quoted = {"summary": "x", "segments": [{"rationale": {
        "text": "y", "status": "stated", "evidence": [{"url": f"upload://{doc['id']}/1", "quote": DECK}]}}]}
    store.update_run("r1", strategy_json=quoted)                             # a reused playbook
    store.delete_document(doc["id"])
    assert not holds(store.get_run("r1")["strategy"], DECK)


def test_a_deleted_lists_entries_do_not_return_in_the_options_the_run_holds(client):
    karin = join(client, "karin@nordlys.example")
    listing = upload(karin, "customers.csv", b"Company\nFiktivia Kunder AB\n", "customers").json()
    run_id = karin.run_to("awaiting_user", document_ids=[listing["id"]],
                          options={**REVIEWED, "exclusions": ["Fiktivia Kunder AB"]})
    store = client.app.state.workspaces.store_for(karin.workspace_id)
    assert karin.delete(f"/api/documents/{listing['id']}").status_code == 200

    assert karin.post(f"/api/runs/{run_id}/approve",
                      json={"stage": "model", "options": {"n_leads": 2}}).json() == {"ok": True}
    parked(store, run_id, "plan")
    run = store.get_run(run_id)
    for column in ("options", "goal", "model"):
        assert not holds(run[column], "Fiktivia Kunder AB"), column
    stop(client, karin, run_id)


# ── a clock that ends during the playbook research ────────────────────────────


def test_a_clock_that_ends_during_the_playbook_research_costs_the_playbook_only(settings, store, monkeypatch):
    async def research(*_args, **_kwargs):
        await asyncio.sleep(3600)

    monkeypatch.setattr(understand, "derive_strategy", research)
    _at_the_clock(monkeypatch, "understand", seconds=3.0)

    async def go() -> str:
        engine = Engine(settings, store)
        run_id = engine.start("nordlys.example", RunOptions(n_leads=4))
        store.set_run_extras(run_id, {"strategy": "auto"})
        await engine.handles[run_id].task
        return run_id

    run_id = asyncio.run(go())
    run = store.get_run(run_id)
    assert run["status"] == "done", run["error"]
    assert run["model"]["seller_name"] and run["strategy"] is None
    assert any(e["kind"] == "warn" and "without a playbook" in e["message"] for e in store.events_after(run_id, 0))


# ── whose approval a later run reuses ─────────────────────────────────────────


def tenants(web, *addresses: str) -> None:
    """Home pages on one path-hosted platform, word for word the same: only the address tells them apart."""
    home = (FIXTURE_WEB / "nordlys.example" / "index.html").read_text()
    for address in addresses:
        page = web / f"{address}.html"
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text(home)


def test_two_sellers_on_one_path_hosted_platform_do_not_share_an_approval(serve, tmp_path, monkeypatch):
    tenants(tmp_path / "web", "sites.google.com/view/acme-ab", "sites.google.com/view/beta-oy")
    monkeypatch.setattr(engine_module, "FIXTURE_WEB", tmp_path / "web")
    client = serve(hosted_config())
    karin = join(client, "karin@nordlys.example")
    store = client.app.state.workspaces.store_for(karin.workspace_id)

    def paused(name: str) -> tuple[str, dict]:
        run_id = karin.run_to("awaiting_user", website=f"https://sites.google.com/view/{name}", options=REVIEWED)
        return run_id, karin.get(f"/api/runs/{run_id}").json()

    def added(run: dict) -> bool:
        return ADDED in [a["value"] for a in run["model"]["qualifying_attributes"]]

    run_id, shown = paused("acme-ab")
    model, playbook = shown["model"], {**shown["strategy"], "summary": "Manufacturers first."}
    model["qualifying_attributes"].append({"value": ADDED})
    assert karin.post(f"/api/runs/{run_id}/approve", json={
        "stage": "model", "model": model, "strategy": playbook, "review_token": shown["review_token"],
    }).json() == {"ok": True}
    parked(store, run_id, "plan")
    stop(client, karin, run_id)

    run_id, other = paused("beta-oy")
    assert not added(other) and other["strategy"]["summary"] != "Manufacturers first."
    stop(client, karin, run_id)

    run_id, again = paused("acme-ab")
    assert added(again) and again["strategy"]["summary"] == "Manufacturers first."
    stop(client, karin, run_id)


def test_a_version_saved_under_a_platforms_name_is_not_served_to_its_tenants(settings, store, tmp_path):
    tenants(tmp_path / "web", "linktr.ee/acme-ab")
    old = read(settings, store, "r0").model.model_dump()
    old["qualifying_attributes"].append({"value": ADDED, "status": "stated", "evidence": []})
    store.save_seller_model("k", {**old, "seller_site": "linktr.ee"}, status="approved")     # the earlier key

    run = read(settings, store, "r1", web=tmp_path / "web", site=normalise_url("linktr.ee/acme-ab"))
    assert ADDED not in [a.value for a in run.model.qualifying_attributes] and not reused(run, "product_model")
    assert store.latest_seller_model(status="approved", site="linktr.ee")           # kept, and still erasable


def test_an_approval_of_a_seller_on_their_own_host_is_still_found_however_the_address_is_typed(settings, store):
    approve(read(settings, store, "r1"), add_criterion)
    later = read(settings, store, "r2", site="https://www.nordlys.example/")
    assert ADDED in [a.value for a in later.model.qualifying_attributes]


# ── what the retention sweep keeps of it ──────────────────────────────────────


NOW = datetime(2027, 6, 1, tzinfo=timezone.utc)


def saved(store, site: str, status: str, days: int, words: str = "", documents: tuple[str, ...] = ()) -> None:
    """One Product Model and one playbook version of ``site``, ``days`` old at ``NOW``."""
    body = {"seller_site": site, "summary": words, "tone": words}
    model = store.save_seller_model("k", body, status=status, document_ids=documents)
    version = store.save_strategy("k", body, status=status, document_ids=documents)
    then = (NOW - timedelta(days=days)).isoformat(timespec="seconds")
    store._run("UPDATE seller_models SET created_at=? WHERE id=?", (then, model))
    store._run("UPDATE strategies SET created_at=? WHERE version=?", (then, version))


def kept(store) -> dict[str, list[tuple[str, str]]]:
    out = store.export_all()
    return {table: sorted((v["json"]["seller_site"], v["json"]["summary"]) for v in out[table])
            for table in ("seller_models", "strategies")}


def test_the_sweep_keeps_the_newest_approved_model_and_playbook_of_each_site(store):
    saved(store, "a.example", "approved", 400, "older")
    saved(store, "a.example", "approved", 300, "newest")
    saved(store, "b.example", "approved", 500, "newest")
    saved(store, "a.example", "derived", 200, "unapproved")
    saved(store, "c.example", "draft", 200, "unapproved")
    store.sweep(payload_days=14, result_days=180, now=NOW)
    newest = [("a.example", "newest"), ("b.example", "newest")]
    assert kept(store) == {"seller_models": newest, "strategies": newest}


def test_what_the_sweep_keeps_is_still_reached_by_an_erasure_and_by_a_deleted_document(store):
    doc = add_text(store, "deck.md", "material", f"# Deck\n\n{DECK}\n")
    saved(store, "a.example", "approved", 400, f"Ask {PERSON} first")
    saved(store, "b.example", "approved", 400, "From the deck", documents=(doc["id"],))
    store.sweep(payload_days=14, result_days=180, now=NOW)
    assert len(kept(store)["seller_models"]) == 2

    store.erase_person_report(PERSON, "a.example")
    assert not holds(store.export_all(), PERSON)
    store.delete_document(doc["id"])
    assert [site for site, _words in kept(store)["seller_models"]] == ["a.example"]
    assert [site for site, _words in kept(store)["strategies"]] == ["a.example"]


def test_what_the_sweep_keeps_goes_with_the_workspace(serve):
    client = serve(hosted_config())
    karin = join(client, "karin@nordlys.example")
    workspaces = client.app.state.workspaces
    directory = workspaces.dir_for(karin.workspace_id)
    saved(workspaces.store_for(karin.workspace_id), "nordlys.example", "approved", 400, "newest")
    assert karin.delete("/api/workspace", json={"password": PASSWORD}).json() == {"ok": True}
    assert not directory.exists()


# ── one "not for" list, as the seller sees it ─────────────────────────────────


THEIRS = "Consultancies and agencies"      # the offline model's own "not for"


def approved_playbook(store, run, change) -> dict:
    """What the approve route does with an edited playbook."""
    stored = store.run_strategy(run.ctx.run_id)
    posted = json.loads(json.dumps(stored))
    change(posted)
    edited = validate_edited(posted, stored=stored).model_dump()
    version = store.save_strategy(stored["content_key"], {**edited, "seller_site": "nordlys.example"}, status="approved")
    store.set_run_strategy(run.ctx.run_id, {**edited, "version": version})
    return edited


def playbook_approval(store, run, change) -> ProductModel:
    """An approval that edits the playbook alone: the route, then the engine."""
    return settle_model(run.ctx, run.model, {"strategy": approved_playbook(store, run, change)})


def says_not_for(line: str):
    """Every segment of the playbook gets ``line`` as a disqualifier."""
    def change(playbook: dict) -> None:
        for segment in playbook["segments"]:
            segment["disqualifiers"] = [{"text": line}, *segment["disqualifiers"]][:4]
    return change


def stops_saying(line: str):
    def change(playbook: dict) -> None:
        for segment in playbook["segments"]:
            for field in ("disqualifiers", "criteria"):
                segment[field] = [c for c in segment[field] if c["text"] != line]
    return change


def values(fields) -> list[str]:
    return [f.value for f in fields]


def gates(model: ProductModel) -> list[str]:
    return values([*model.disqualifiers, *model.playbook_not_for])


def without(line: str, *names: str):
    def edit(model: ProductModel) -> None:
        for name in names:
            setattr(model, name, [f for f in getattr(model, name) if f.value != line])
    return edit


@pytest.mark.parametrize("deleted_from", ["disqualifiers", "playbook_not_for"])
def test_a_not_for_line_deleted_from_either_list_is_gone_and_stays_gone(settings, store, deleted_from):
    playbook_approval(store, read(settings, store, "r1"), says_not_for(THEIRS))
    second = read(settings, store, "r2")
    assert THEIRS in values(second.model.disqualifiers) and THEIRS in values(second.model.playbook_not_for)

    assert THEIRS not in gates(approve(second, without(THEIRS, deleted_from)))
    assert THEIRS not in gates(read(settings, store, "r3").model), "the approved playbook still says it"


def test_a_not_for_line_moved_to_the_other_list_is_still_theirs(settings, store):
    playbook_approval(store, read(settings, store, "r1"), says_not_for("Resellers"))
    second = read(settings, store, "r2")

    def move(model: ProductModel) -> None:
        model.disqualifiers += [f for f in model.playbook_not_for if f.value == "Resellers"]
        model.playbook_not_for = [f for f in model.playbook_not_for if f.value != "Resellers"]

    assert "Resellers" in values(approve(second, move).disqualifiers)
    assert "Resellers" in gates(read(settings, store, "r3").model)


def test_the_review_shows_every_not_for_line_that_gates():
    page = (BACKEND_DIR / "phiuto" / "ui" / "run.js").read_text(encoding="utf-8")
    row = page.split('h("dt", {}, "Not for")', 1)[1].split('h("div", { class: "card" }', 1)[0]
    assert "m.disqualifiers" in row and "m.playbook_not_for" in row


# ── a line the seller takes out, and writes again ─────────────────────────────


def says_hard(line: str):
    def change(playbook: dict) -> None:
        for segment in playbook["segments"]:
            criterion = {"id": "theirs", "text": line, "kind": "hard"}
            segment["criteria"] = [criterion, *segment["criteria"]][:8]
    return change


def says_title(title: str):
    def change(playbook: dict) -> None:
        for segment in playbook["segments"]:
            segment["buying_group"][0]["titles"] = [title, *segment["buying_group"][0]["titles"]][:14]
    return change


def stops_title(title: str):
    def change(playbook: dict) -> None:
        for role in (r for segment in playbook["segments"] for r in segment["buying_group"]):
            role["titles"] = [t for t in role["titles"] if t != title]
    return change


def hard(model: ProductModel) -> list[str]:
    """The texts that filter a company out under this model, "not for" lines among them."""
    goal = compile_goal(model, RunOptions(), default_n=4, max_n=50)
    return [c.text.removeprefix("Is NOT this kind of company: ") for c in goal.criteria if c.kind == "hard"]


def titles(model: ProductModel) -> list[str]:
    return [t for role in model.buying_group for t in role.titles]


def also(field: str, line: str):
    return lambda model: getattr(model, field).append(ModelField(value=line))


LINES = pytest.mark.parametrize("says, field, line, other", [
    (says_not_for, "playbook_not_for", "Resellers", "Franchises"),
    (says_hard, "qualifying_attributes", "Exports to the EU", "Has a works council")], ids=["not_for", "criterion"])


@LINES
def test_a_line_removed_from_the_playbook_stops_gating_after_an_edit_of_the_same_list(settings, store, says, field,
                                                                                      line, other):
    playbook_approval(store, read(settings, store, "r1"), says(line))
    approve(read(settings, store, "r2"), also(field, other))           # any later edit of that list
    third = read(settings, store, "r3")
    assert line in hard(third.model) and other in hard(third.model)

    settled = playbook_approval(store, third, stops_saying(line))
    assert line not in hard(settled) and other in hard(settled), "this run"
    fourth = read(settings, store, "r4")
    assert line not in hard(fourth.model) and other in hard(fourth.model), "and the next"
    # written again, and taken out again
    assert line in hard(playbook_approval(store, fourth, says(line)))
    assert line not in hard(playbook_approval(store, read(settings, store, "r5"), stops_saying(line)))
    assert line not in hard(read(settings, store, "r6").model)


def test_a_title_removed_from_the_playbook_is_not_kept_by_an_edit_of_the_buying_group(settings, store):
    title, theirs = "Utsläppssamordnare", "Miljöchef på plats"
    playbook_approval(store, read(settings, store, "r1"), says_title(title))
    second = read(settings, store, "r2")
    assert title in titles(second.model)
    approve(second, lambda model: model.buying_group[0].titles.append(theirs))

    third = read(settings, store, "r3")
    settled = playbook_approval(store, third, stops_title(title))
    assert title not in titles(settled) and theirs in titles(settled)
    assert title not in titles(read(settings, store, "r4").model)


@LINES
def test_a_line_the_seller_removed_gates_again_once_they_write_it_into_the_playbook(settings, store, says, field,
                                                                                    line, other):
    playbook_approval(store, read(settings, store, "r1"), says(line))
    approve(read(settings, store, "r2"), without(line, field))          # out, in the model
    playbook_approval(store, read(settings, store, "r3"), stops_saying(line))       # and out of the playbook
    fourth = read(settings, store, "r4")
    assert line not in hard(fourth.model)

    assert line in hard(playbook_approval(store, fourth, says(line))), "this run"
    assert line in hard(read(settings, store, "r5").model), "and the next"
    # the later word wins each way: out again in the model, then back through the model
    approve(read(settings, store, "r6"), without(line, field))
    assert line not in hard(read(settings, store, "r7").model)
    approve(read(settings, store, "r8"), also(field, line))
    assert line in hard(read(settings, store, "r9").model)


def test_a_title_the_seller_removed_returns_when_they_write_it_into_the_playbook(settings, store):
    title = "Utsläppssamordnare"
    playbook_approval(store, read(settings, store, "r1"), says_title(title))

    def drop(model: ProductModel) -> None:
        for role in model.buying_group:
            role.titles = [t for t in role.titles if t != title]

    approve(read(settings, store, "r2"), drop)
    playbook_approval(store, read(settings, store, "r3"), stops_title(title))
    assert title in titles(playbook_approval(store, read(settings, store, "r4"), says_title(title)))
    assert title in titles(read(settings, store, "r5").model)


def test_a_removal_the_seller_left_in_the_playbook_stands_until_they_write_the_line_there_again(settings, store):
    playbook_approval(store, read(settings, store, "r1"), says_not_for("Resellers"))
    approve(read(settings, store, "r2"), without("Resellers", "playbook_not_for"))
    third = read(settings, store, "r3")                                  # the playbook still says it
    assert "Resellers" not in hard(playbook_approval(store, third, lambda p: p.update(summary="Manufacturers first.")))
    assert "Resellers" not in hard(read(settings, store, "r4").model)


def test_a_removed_line_written_into_the_playbook_beside_an_unchanged_model_is_lifted(settings, store):
    playbook_approval(store, read(settings, store, "r1"), says_not_for("Resellers"))
    approve(read(settings, store, "r2"), without("Resellers", "playbook_not_for"))
    playbook_approval(store, read(settings, store, "r3"), stops_saying("Resellers"))
    fourth = read(settings, store, "r4")
    edited = approved_playbook(store, fourth, says_not_for("Resellers"))
    settle_model(fourth.ctx, fourth.model, {"model": fourth.model.model_dump(), "strategy": edited})
    assert "Resellers" in hard(read(settings, store, "r5").model)


def test_a_deleted_list_that_leaves_the_run_row_unreadable_does_not_end_the_run(client):
    karin = join(client, "karin@nordlys.example")
    listing = upload(karin, "customers.csv", b"Company\nFiktivia Kunder AB\nInferred\n", "customers").json()
    run_id = karin.run_to("awaiting_user", document_ids=[listing["id"]], options=REVIEWED)
    store = client.app.state.workspaces.store_for(karin.workspace_id)
    assert karin.delete(f"/api/documents/{listing['id']}").status_code == 200     # "inferred" is a model's own word too
    assert not holds(store.get_run(run_id)["model"], '"inferred"')

    assert karin.post(f"/api/runs/{run_id}/approve", json={"stage": "model"}).json() == {"ok": True}
    parked(store, run_id, "plan")
    assert store.latest_seller_model(status="approved") is None
    stop(client, karin, run_id)
