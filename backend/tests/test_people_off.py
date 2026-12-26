"""A public scout names companies and the ROLE to reach, never a person (founder decision 2026-09-28,
"Companies + roles only", progress Ruling 15). ``Settings.people=False`` switches person finding off and
``Settings.visitor=True`` makes the engine write for an anonymous reader: no money, no provider.

These tests run the whole offline loop with both switched the way ``tenancy.run_settings`` switches them
for a public run. The fixture companies' team pages NAME people, so a leak has something to leak.
"""

import asyncio
import copy
import csv
import dataclasses
import io
import json
import re
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from phiuto import offline
from phiuto.config import Settings
from phiuto.context import UntrustedText
from phiuto.deliver import (
    CSV_BOM, SWITCHBOARD_STEP, _NO_PERSON_WHY_NOT, _PRESS_STEP, compute_confidence, draft_approach, explain,
    gap_report, raise_confidence, recommend_route, to_csv, to_html,
)
from phiuto.engine import Engine
from phiuto.gateway import FetchResult
from phiuto.hosting import Hosting
from phiuto.llm import BudgetExceeded
from phiuto.models import (
    Approach, BuyingRole, Company, Confidence, ContactRoute, CriterionResult, Evidence, GoalSpec, Icp, Lead, ModelField,
    ProductModel, Rejected, Routing, RunOptions, RunResult,
)
from phiuto.people import _GENERIC_LOCALPARTS, find_company_route, names_on_pages
from phiuto.plan import build_plan, preview_from_probe
from phiuto.qualify import Assessed, _add_from_sitemap
from phiuto.tenancy import Runs, open_tenancy
from phiuto.understand import _flag_gaps, compile_goal
from tests.conftest import BASE_URL, SITE, _run, service_secret

FIXTURE_WEB = Path(__file__).parent / "fixtures" / "web"
# Every person the synthetic web names, read off its team, organisation and press pages.
FIXTURE_PEOPLE = ["Karin Lindqvist-Testperson", "Sven Fiktivsson", "Rut Modellsson", "Tove Syntetsson",
                  "Bo Hittepåsson", "Gunnar Påhittsson", "Olle Provsson", "Maja Exempelsson", "Ylva Påhittad",
                  "Nils Fejksson", "Hedvig Låtsasson", "Arvid Påhittlund", "Elsa Låtsasdotter"]
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_MONEY_OR_PERSON = ("named person", "budget", "€", "ceiling", "authorised")


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """What ``tenancy.run_settings`` hands a public run; ``run_engine`` (conftest) runs with it."""
    return Settings(offline=True, data_dir=tmp_path, per_domain_interval_s=0.0, people=False, visitor=True)


def _route_rule(fit: float, timing: float) -> str:
    if fit >= 0.7 and timing >= 0.55:
        return "personal_priority"
    if fit >= 0.6 and timing >= 0.3:
        return "personal_standard"
    if fit >= 0.6:
        return "hold_for_signal" if timing < 0.2 else "sequence_candidate"
    return "skip"


# ── the whole loop, people off ───────────────────────────────────────────────


def test_the_fixture_people_are_really_on_the_fixture_pages():
    """The leak tests below prove nothing if the names they look for are not in the corpus."""
    corpus = "\n".join(p.read_text(encoding="utf-8") for p in FIXTURE_WEB.rglob("*.html"))
    assert all(name in corpus for name in FIXTURE_PEOPLE)


def test_a_people_free_scout_counts_companies_and_stops_when_the_goal_is_met(run_engine):
    run, result = run_engine(n_leads=3)
    assert result.gap_report.termination == "goal_satisfied"
    # one wave was enough: with people off, `named` never moves, so counting it ran every wave to the ceiling
    assert not any(e["kind"] == "replan" and "wave" in e["data"] for e in run["events"])
    assert result.people is False and run["result"]["people"] is False
    assert len(result.leads) >= 3
    for lead in result.leads:
        assert lead.status == "company_only", lead.company.name
        assert lead.person is None and lead.buying_group == []
        assert "names_not_collected" in lead.gaps and "person_not_publicly_identifiable" not in lead.gaps
        assert _NO_PERSON_WHY_NOT not in lead.why_not
    seams = set(run["_llm"].meter.lines)
    assert "page.find_people" not in seams and "people.explore" not in seams


def test_every_drafted_approach_is_a_company_brief_with_no_opener(run_engine):
    _run, result = run_engine(n_leads=3)
    drafted = [l for l in result.leads if l.approach]
    assert drafted, "the approach is still drafted for the companies that fit"
    assert len(drafted) == min(len(result.leads), 3 + 3)
    for lead in drafted:
        assert lead.approach.opener == ""
        assert lead.approach.angle and lead.approach.risk_factors


def test_no_persons_name_or_personal_address_is_created_anywhere_in_the_run(run_engine):
    run, result = run_engine(n_leads=3)
    blob = json.dumps(result.model_dump(), ensure_ascii=False)
    rest = json.dumps([run["plan"], run["goal"], run["model"], run["events"]], ensure_ascii=False)
    for name in FIXTURE_PEOPLE:
        family = name.split()[-1]
        assert name not in blob and family not in blob, name
        assert name not in rest and family not in rest, name
    for address in _EMAIL.findall(blob + rest):
        assert address.split("@")[0] in _GENERIC_LOCALPARTS, address
    assert '"profile_url"' not in blob and "personal_work" not in blob


def test_confidence_and_routing_are_about_the_company(run_engine):
    _run, result = run_engine(n_leads=3)
    for lead in result.leads:
        c = lead.confidence
        assert c.person_identification == 0.0 and c.headline == c.company_fit and c.limited_by == "company fit"
        assert "Names are not collected in public scouts, so this score is about the company." in c.basis
        assert lead.routing.route == _route_rule(c.company_fit, c.timing), lead.company.name
        assert lead.routing.automation_allowed is False
        assert not re.search(r"person|named|nobody", lead.routing.reason, re.I), lead.routing.reason
        assert SWITCHBOARD_STEP in lead.raise_confidence


def test_the_companys_own_route_is_generic_and_read_from_pages_already_fetched(run_engine):
    _run, result = run_engine(n_leads=3)
    routes = {l.company.name: l.company_route for l in result.leads}
    assert routes["Östgöta Gjuteri AB"].value == "info@ostgota-gjuteri.example"      # printed on its homepage
    # Hallsta prints info@ only on /kontakt, which person finding used to fetch: without it, nothing more is
    # fetched to find a route, and the contact page itself is the route
    hallsta = routes["Hallsta Verkstad AB"]
    assert (hallsta.kind, hallsta.value) == ("contact_page", "https://hallsta-verkstad.example/kontakt")
    for name, route in routes.items():
        if route is None:
            continue
        assert route.scope == "generic", name
        if route.kind == "email":
            assert route.value.split("@")[0] in _GENERIC_LOCALPARTS, route.value
    # Dalarna Mekan prints gunnar@ — one person's own address — and it is never the company's route
    dalarna = routes.get("Dalarna Mekan AB")
    assert dalarna is None or "gunnar" not in dalarna.value


def test_the_gap_report_and_plan_speak_to_a_visitor(run_engine):
    run, result = run_engine(n_leads=3)
    gr = result.gap_report
    assert gr.narrative.startswith(f"Found {gr.company_only} companies that fit your profile, 3 asked for.")
    for word in _MONEY_OR_PERSON:
        assert word not in gr.narrative and word not in " ".join(gr.next_steps), word
    labels = [s.label for s in gr.funnel]
    assert "Person identified" not in labels and "With a contact route" not in labels
    assert "With a published company contact route" in labels
    assert (gr.qualifying, gr.unreachable) == (0, 0)
    assert not any("named person" in s.note for s in gr.source_yield)
    plan = run["plan"]
    assert [r["id"] for r in plan["rungs"]] == ["A", "A′", "C", "D"]
    assert plan["personal_data"] == [] and plan["stop_conditions"][0] == "3 companies that fit"
    assert "name the role that owns" in plan["sentence"]
    text = json.dumps(plan, ensure_ascii=False)
    assert "OpenAI" not in text and "€" not in text and "budget" not in text and "ceiling" not in text
    assert plan["preview"]["est_cost_eur"] > 0             # still estimated — the model keeps it, the visitor reads none
    assert "the role most likely to own the problem" in run["goal"]["statement"]
    assert "the person" not in run["goal"]["statement"]


def test_a_scout_that_hits_its_limit_says_so_without_money_words(settings, store):
    # the limit is the operator's (Settings): a visitor's scout ignores any ceiling in its options
    tight = dataclasses.replace(settings, budget_eur=0.06)
    run = asyncio.run(_run(tight, store, RunOptions(n_leads=6)))
    assert run["status"] == "done", run.get("error")
    gr = RunResult.model_validate(run["result"]).gap_report
    assert gr.termination == "budget_ceiling"
    assert "Stopped at this scout's limit." in gr.narrative
    for word in _MONEY_OR_PERSON:
        assert word not in gr.narrative and word not in " ".join(gr.next_steps), word


# ── the rules, one at a time ─────────────────────────────────────────────────

CO = Company(id="c", name="Acme AB", domain="acme.example", website="https://acme.example/")


def _crit(verdict: str, group: str = "acme.example") -> CriterionResult:
    ev = [Evidence(url=f"https://{group}/", quote="q", grounded=True)] if verdict == "pass" else []
    return CriterionResult(criterion_id="x", text="t", kind="hard", verdict=verdict, evidence=ev)


def test_without_people_the_headline_is_the_company_fit():
    lead = Lead(id="l", status="company_only", company=CO, criteria=[_crit("pass"), _crit("pass")])
    c = compute_confidence(lead, False, False, people=False)
    assert (c.company_fit, c.person_identification, c.headline, c.limited_by) == (0.9, 0.0, 0.9, "company fit")
    assert "Names are not collected in public scouts, so this score is about the company." in c.basis
    # people on, the same company-only lead is still held back by the person it lacks
    assert compute_confidence(lead, False, False).headline == 0.54


def test_without_people_routing_follows_fit_and_timing():
    s = Settings(people=False)
    cases = [((0.9, 0.6), "personal_priority"), ((0.7, 0.55), "personal_priority"), ((0.65, 0.6), "personal_standard"),
             ((0.9, 0.3), "personal_standard"), ((0.6, 0.25), "sequence_candidate"), ((0.8, 0.1), "hold_for_signal"),
             ((0.59, 0.9), "skip")]
    for (fit, timing), route in cases:
        lead = Lead(id="l", status="company_only", company=CO,
                    confidence=Confidence(company_fit=fit, timing=timing, headline=fit, limited_by="company fit"))
        routing = recommend_route(lead, s)
        assert routing.route == route, (fit, timing)
        assert routing.automation_allowed is False
        assert not re.search(r"person|named|nobody", routing.reason, re.I), routing.reason
    strong = Lead(id="l", status="company_only", company=CO, confidence=Confidence(company_fit=0.9, timing=0.6, headline=0.9))
    assert recommend_route(strong, s).reason == "Strong fit and a fresh signal: work this account this week."
    untestable = Lead(id="u", status="undecidable", company=CO, confidence=Confidence(company_fit=0.9, timing=0.9))
    assert recommend_route(untestable, s).route == "skip"


def test_without_people_the_dossier_says_nothing_about_a_person():
    lead = Lead(id="l", status="company_only", company=CO, criteria=[_crit("pass")])
    lead.confidence = compute_confidence(lead, False, False, people=False)
    explain(lead, [], people=False)
    assert _NO_PERSON_WHY_NOT not in lead.why_not and lead.why_not
    assert not any("person" in line.casefold() for line in lead.why + lead.why_not)
    steps = raise_confidence(lead)
    assert steps[0] == SWITCHBOARD_STEP and _PRESS_STEP not in steps and not any("€" in s for s in steps)


def _gap(*leads: Lead, termination: str = "goal_satisfied", requested: int = 5, people: bool = False,
         visitor: bool = True):
    rejected = [Rejected(company_name="R", reason_code="failed_hard_criterion", reason="r")]
    return gap_report(GoalSpec(statement="x", n_leads=requested), list(leads), rejected, termination, 12, 9,
                      people=people, visitor=visitor)


def _company_lead(i: int, timing: float = 0.0, route: ContactRoute | None = None) -> Lead:
    return Lead(id=str(i), status="company_only", company=CO, company_route=route,
                confidence=Confidence(company_fit=0.8, timing=timing, headline=0.8))


def test_without_people_the_gap_report_counts_companies():
    info = ContactRoute(kind="email", value="info@acme.example", scope="generic")
    report = _gap(_company_lead(1, 0.6, info), _company_lead(2, 0.1))
    assert report.narrative.startswith("Found 2 companies that fit your profile, 5 asked for.")
    assert "1 was rejected for failing a hard criterion" in report.narrative
    assert [(s.label, s.count) for s in report.funnel] == [
        ("Candidate companies", 12), ("Usable website", 9), ("Fit the criteria", 2),
        ("With a published company contact route", 1), ("With a live signal", 1)]
    assert all(s.note == "" for s in report.source_yield)
    one = _gap(_company_lead(1), requested=3)
    assert one.narrative.startswith("Found 1 company that fits your profile, 3 asked for.")
    assert not any("switchboard" in s for s in report.next_steps)
    assert (report.qualifying, report.unreachable, report.company_only) == (0, 0, 2)


def test_a_visitor_reads_the_scouts_limits_not_budgets():
    budget = _gap(_company_lead(1), termination="budget_ceiling")
    clock = _gap(_company_lead(1), termination="wall_clock_ceiling")
    assert budget.narrative.endswith("Stopped at this scout's limit.")
    assert clock.narrative.endswith("Stopped at this scout's time limit.")
    for report in (budget, clock):
        text = " ".join([report.narrative, *report.next_steps])
        assert not any(word in text for word in ("budget", "ceiling", "authorised", "€", "cache")), text
    # the operator's own run keeps its wording
    own = _gap(_company_lead(1), termination="budget_ceiling", visitor=False)
    assert "budget ceiling you authorised" in own.narrative
    assert any(s.startswith("Raise the budget or time ceiling") for s in own.next_steps)


def _model() -> ProductModel:
    return ProductModel(seller_name="Nordlys", seller_domain="nordlys.example", offer=ModelField(value="CSRD software"),
                        category=ModelField(value="Software"), icp=Icp(sectors=["Manufacturing"]),
                        buying_group=[BuyingRole(function="Sustainability", titles=["Hållbarhetschef"])])


def test_the_goal_names_a_role_not_a_person():
    on = compile_goal(_model(), RunOptions(n_leads=3), default_n=10, max_n=50)
    off = compile_goal(_model(), RunOptions(n_leads=3), default_n=10, max_n=50, people=False)
    assert "the person most likely to own the problem (Sustainability)" in on.statement
    assert "the role most likely to own the problem (Sustainability)" in off.statement
    assert "person" not in off.statement
    assert off.persona == on.persona and off.criteria == on.criteria


def test_the_plan_without_people_drops_the_person_rung_and_the_personal_data():
    goal = compile_goal(_model(), RunOptions(n_leads=3), default_n=10, max_n=50, people=False)
    plan = build_plan(goal, _model(), 4, profile_lookup=True, people=False, visitor=True)
    assert [r.id for r in plan.rungs] == ["A", "A′", "C", "D"]
    assert plan.personal_data == [] and plan.stop_conditions[0] == "3 companies that fit"
    assert "name the role that owns Sustainability, then check timing" in plan.sentence
    text = plan.model_dump_json()
    for word in ("OpenAI", "€", "budget", "ceiling", "opener", "Corroborate the person"):
        assert word not in text, word
    # the operator's plan is the one it always was
    own = build_plan(goal, _model(), 4, profile_lookup=True)
    assert [r.id for r in own.rungs] == ["A", "A′", "B", "C", "D"] and "OpenAI" in own.model_dump_json()


def test_the_preview_estimates_money_but_never_says_it_to_a_visitor():
    goal = GoalSpec(statement="x", n_leads=3)
    visitor = preview_from_probe(goal, 8, 6, 5, 4, 4, 3, people=False, visitor=True)
    assert "€" not in visitor.narrative and "named person" not in visitor.narrative
    assert "companies that fit" in visitor.narrative and visitor.est_cost_eur > 0
    assert visitor.est_qualifying == 0
    own = preview_from_probe(goal, 8, 6, 5, 4, 4, 3)
    assert "for roughly €" in own.narrative and "named person" in own.narrative


class _Drafting:
    """A ctx whose model answers ``approach.draft`` with an opener anyway, and remembers the prompt."""

    def __init__(self) -> None:
        self.prompts: list[tuple[str, str]] = []
        self.run_id = "r"
        self.store = SimpleNamespace(run_strategy=lambda _run_id: None)
        self.llm = SimpleNamespace(structured=self._structured)
        self.untrusted = UntrustedText()        # as every Ctx carries it (task U1)

    async def _structured(self, seam, system, user, schema, *, tier="fast"):
        self.prompts.append((system, user))
        return schema.model_validate({
            "channel": "Contact form", "angle": "Lead with their plant data (F1).",
            "opener": "Hi Anna, I saw your plant news (F1).", "fact_ids_used": ["F1"], "facts_to_mention": ["F1"],
            "avoid": [], "success_factors": ["Fit (F1)"], "risk_factors": ["Timing unknown"]})

    def emit(self, *_args, **_kwargs) -> None:
        pass


def test_without_people_the_approach_is_a_company_brief_and_never_an_opener():
    lead = Lead(id="l", status="company_only", company=CO.model_copy(update={"description": "builds pumps"}),
                company_route=ContactRoute(kind="email", value="info@acme.example", scope="generic"))
    ctx = _Drafting()
    draft = asyncio.run(draft_approach(ctx, lead, _model(), GoalSpec(statement="x"), people=False))
    system, user = ctx.prompts[0]
    assert "This is a company-level brief for an anonymous reader: write no opener and address no person" in system
    # one prompt that says one thing: no rule for an opener to contradict, no risk about "the wrong person"
    for said in ("The opener is 2-4 sentences", "wrong person", "the opener and angle depend on"):
        assert said not in system, said
    assert "the wrong fit or the wrong moment" in system
    assert "\nLANGUAGE (ISO 639-1): " in user and "OPENER LANGUAGE" not in user
    assert "CONTACT ROUTE: Published company contact route: info@acme.example" in user
    assert draft.opener == "" and draft.angle == "Lead with their plant data."      # the model's opener is not trusted
    bare = Lead(id="m", status="company_only", company=CO.model_copy(update={"description": "builds pumps"}))
    asyncio.run(draft_approach(ctx, bare, _model(), GoalSpec(statement="x"), people=False))
    assert "CONTACT ROUTE: No company contact route is published" in ctx.prompts[1][1]


FETCHED_AT = "2026-09-29T00:00:00+00:00"


def _served(url: str, body: str) -> FetchResult:
    return FetchResult(url=url, final_url=url, html=f"<html><body><main>{body}</main></body></html>",
                       fetched_at=FETCHED_AT)


def _assessed(*pages: FetchResult, contact: list[str] | None = None) -> Assessed:
    return Assessed(company=CO, criteria=[], home=pages[0], pages=list(pages), smap={"contact": contact or []})


def test_the_company_route_is_a_generic_mailbox_or_the_contact_page_never_a_persons_address():
    personal = _served("https://acme.example/", '<p><a href="mailto:karin.lindqvist@acme.example">Karin</a> '
                                                '<a href="mailto:gunnar@acme.example">Gunnar</a> '
                                                '<a href="mailto:info@elsewhere.example">x</a></p>')
    assert find_company_route(_assessed(personal)) is None
    page = find_company_route(_assessed(personal, contact=["https://acme.example/kontakt"]))
    assert (page.kind, page.value, page.scope) == ("contact_page", "https://acme.example/kontakt", "generic")
    with_info = _served("https://acme.example/om-oss", '<p><a href="mailto:info@acme.example">info@acme.example</a></p>')
    route = find_company_route(_assessed(personal, with_info, contact=["https://acme.example/kontakt"]))
    assert (route.kind, route.value, route.scope) == ("email", "info@acme.example", "generic")
    assert route.evidence.grounded and route.evidence.url == "https://acme.example/om-oss"


def test_a_result_stored_before_people_existed_still_reads_as_a_people_run():
    assert RunResult.model_validate({"leads": []}).people is True
    assert RunResult().people is True


# ── the review's round 1 (P1-review-1: C-1, I-1..I-4, M-1..M-4) ─────────────

LLM_FIXTURES = Path(__file__).parent / "fixtures" / "llm"
# What tests/fixtures/llm/named_people.json's pages say about people: a founder in an about-page sentence, a CFO in
# a press headline and its URL, two colleagues on a card grid — one of whom only ever reaches the result as a slug.
_SURNAMES = re.compile(r"\b(svensson|berg|ekstr[oö]m|holm)\b", re.I)
_GIVEN = re.compile(r"\b(Anna|Erik|Per|Lina)\b")
_SLUGS = ("anna-svensson", "erik-berg", "per-ekstrom", "lina-holm")


@pytest.fixture
def named_web(monkeypatch):
    """The first search batch gains a company whose own pages and press NAME people, one rejected on a sentence
    that names someone, and two candidates that may be a person's own business. Merged here only, so no other
    test's run meets them."""
    extra = json.loads((LLM_FIXTURES / "named_people.json").read_text(encoding="utf-8"))
    real = offline._load

    def load(name: str):
        data = real(name)
        if name == "candidates.json":
            return [extra["candidates"] + data[0], *data[1:]]
        if name == "research.json":
            return {**data, **copy.deepcopy(extra["research"])}
        return data

    monkeypatch.setattr(offline, "_load", load)


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def _public_scout(base: Settings) -> tuple[dict, list[dict]]:
    """One scout the way production starts it: ``Runs.start_public`` on a public ``Hosting``, whose ``run_settings``
    switches people off and the visitor on — the operator's own settings here have people ON."""
    hosting = Hosting(mode="public", public_url=BASE_URL, allowed_hosts=("127.0.0.1",), secret=service_secret(),
                      contact_url="https://phiuto.example/bot", client_origin="http://localhost:3000",
                      max_daily_spend_eur=100.0, privacy_url="https://phiuto.example/privacy")

    async def body() -> tuple[dict, list[dict]]:
        control, workspaces = open_tenancy(base, hosting)
        runs = Runs(workspaces, base, hosting, control=control, engine_factory=Engine)
        try:
            scout = runs.start_public(SITE, client_ip="203.0.113.9")
            await runs.wait(scout.run_id)
            ws_id, run_id = runs.public_lookup(scout.token)
            with runs.workspaces.reading(ws_id) as store:
                return store.get_run(run_id), store.events_after(run_id, 0)
        finally:
            await runs.shutdown()
            control.close()

    return asyncio.run(body())


def test_a_public_scout_keeps_no_name_from_any_page_or_model_text(named_web, tmp_path):
    """Ruling 47, through the path production takes. The about page says "Grundare Anna Svensson leder bolaget",
    the press names the new CFO in its headline and its URL, a colleague's name is in a trade-press slug: none of
    them may be in the stored result or the ledger — quotes, reasons, summaries, why lines, drafts or URLs."""
    base = Settings(offline=True, data_dir=tmp_path, per_domain_interval_s=0.0, default_n_leads=4)
    assert base.people and not base.visitor
    run, events = _public_scout(base)
    assert run["status"] == "done", run["error"]
    result = run["result"]
    assert result["people"] is False
    lead = next(l for l in result["leads"] if l["company"]["name"] == "Mälardalens Svets AB")
    assert lead["status"] == "company_only"

    # the leadership change is a person, so it is gone whole; the expansion on the same page stays, in the
    # engine's words, under the page's host alone
    by_type = {s["type"]: s for s in lead["signals"]}
    assert "leadership_change" not in by_type
    assert by_type["expansion"]["summary"] == "Expansion reported"
    assert by_type["expansion"]["evidence"][0]["url"] == "https://branschnytt.example/"
    # the trade-press slug names a colleague the page never names in a quote: learnt from the team's card grid
    assert by_type["news_mention"]["evidence"][0]["url"] == "https://industrinytt.example/"
    founder = next(c for c in lead["criteria"] if c["criterion_id"] == "C-q1")
    assert founder["verdict"] == "pass" and founder["evidence"][0]["quote"] == "" and founder["reason"]
    # a company rejected on a sentence that names its adviser stays in the rejected set, in the engine's words
    adviser = next(r for r in result["rejected"] if r["company_name"] == "Västerås Rådgivning AB")
    assert adviser["reason"] == "Failed one of your hard criteria." and adviser["evidence"][0]["quote"] == ""
    # Ruling 61: a name with no legal form is no reason to hide a rejection — an aggregator's page stays listed
    assert "Some Register Page" in {r["company_name"] for r in result["rejected"]}

    strings = list(_strings(result)) + list(_strings(events))
    leaks = [s for s in strings if _SURNAMES.search(s) or _GIVEN.search(s) or any(g in s.casefold() for g in _SLUGS)]
    assert leaks == []

    # Ruling 61: karin-lindqvist.example is named like a person, came from no register and states no company on its
    # own pages — left out, counted, never named; lindqvist-konsult.example prints "Karin Lindqvist Konsult AB" in
    # its footer, so it is a company, assessed and listed like any other
    assert not any("karin-lindqvist.example" in s for s in strings)
    assert not any(s == "Karin Lindqvist Konsult" or "Karin Lindqvist Konsult:" in s for s in strings)
    assert "Karin Lindqvist Konsult AB" in {r["company_name"] for r in result["rejected"]}
    skipped = [e for e in events if e["data"].get("skipped")]
    assert sum(e["data"]["skipped"] for e in skipped) == 1
    assert all("Karin" not in e["message"] and "lindqvist" not in e["message"] for e in skipped)


@pytest.mark.full_spine
def test_a_company_that_fits_but_is_never_delivered_does_not_meet_the_goal(run_engine, monkeypatch):
    """A fitting company counts once it is DELIVERED. Counted when it passed the criteria, one whose signal
    research then ran out of budget made "Found 1 company … 2 asked for. The goal was met." (review I-1)."""
    from phiuto import engine as engine_module
    real, calls = engine_module.find_signals, []

    async def then_out_of_money(*args, **kwargs):
        calls.append(1)
        if len(calls) > 1:
            raise BudgetExceeded("the envelope ran out")
        return await real(*args, **kwargs)

    monkeypatch.setattr(engine_module, "find_signals", then_out_of_money)
    _run, result = run_engine(n_leads=2)
    assert len(calls) >= 2, "a second fitting company reached signal research"
    assert [l.status for l in result.leads if l.status == "company_only"] == ["company_only"]
    gr = result.gap_report
    assert gr.termination == "budget_ceiling" and "The goal was met" not in gr.narrative
    assert not any("goal was already satisfied" in r.reason for r in result.rejected)


def test_a_visitors_scout_runs_on_the_operators_envelope_whatever_its_options_say(settings, store):
    """Peer finding 01:25: a client-sent ceiling must not reach a visitor's scout — not a higher one, and not a
    zero that would refuse it. The operator's own run keeps what it asked for."""
    async def go(s: Settings, options: RunOptions):
        engine = Engine(s, store)
        run_id = engine.start(SITE, options)
        await engine.handles[run_id].task
        return store.get_run(run_id), engine.handles[run_id].ctx

    for options in (RunOptions(n_leads=3, budget_eur=25.0, max_minutes=45.0), RunOptions(n_leads=3, budget_eur=0)):
        run, ctx = asyncio.run(go(settings, options))
        assert run["status"] == "done", run["error"]
        assert (ctx.llm.meter.budget_eur, ctx.max_minutes) == (settings.budget_eur, settings.max_minutes)
    own = dataclasses.replace(settings, people=True, visitor=False)
    run, ctx = asyncio.run(go(own, RunOptions(n_leads=3, budget_eur=9.0, max_minutes=30.0)))
    assert (ctx.llm.meter.budget_eur, ctx.max_minutes) == (9.0, 30.0)


def test_the_exports_of_a_people_free_scout_give_the_companys_route_and_name_nobody():
    """Review I-3: the CSV and the HTML read only a person's route, so a people-free scout exported "not published"
    beside the info@ it had found, and "not publicly identifiable" — nobody had looked — and an empty opener."""
    info = ContactRoute(kind="email", value="info@acme.example", scope="generic")
    dials = Confidence(company_fit=0.8, headline=0.8, limited_by="company fit")
    lead = Lead(id="l", status="company_only", company=CO, company_route=info, rank=1, confidence=dials,
                routing=Routing(route="hold_for_signal", reason="r"), approach=Approach(angle="Their plant data"))
    bare = Lead(id="m", status="company_only", company=CO, rank=2, confidence=dials)
    result = RunResult(leads=[lead, bare], people=False)
    rows = list(csv.reader(io.StringIO(to_csv(result).removeprefix(CSV_BOM))))
    head = rows[0]
    assert [r[head.index("contact_route")] for r in rows[1:]] == ["info@acme.example", "not published"]
    assert {r[head.index(c)] for r in rows[1:] for c in ("person", "title", "opener", "profile_link_seen_in_search")} == {""}
    goal = {"statement": "x", "persona": [{"function": "Sustainability", "titles": ["Hållbarhetschef"]}]}
    page = to_html(SITE, {}, goal, result)
    assert "info@acme.example" in page and "<b>Role to reach</b> Sustainability" in page
    for said in ("not publicly identifiable", "Opener draft", "<b>Person</b>"):
        assert said not in page, said
    # a run that looked for people exports what it always did
    looked = to_html(SITE, {}, goal, RunResult(leads=[bare], people=True))
    assert "not publicly identifiable" in looked and "<b>Person</b>" in looked


_GRID = ('<div class="team"><div class="card"><h3>Lina Holm</h3><p>Produktionschef</p></div>'
         '<div class="card"><h3>Per Ekström</h3><p>Inköpschef</p></div></div>')
_ROLE = GoalSpec(statement="", persona=[BuyingRole(function="Sustainability", titles=["Hållbarhetschef"])])


def test_the_names_on_a_team_grid_are_learnt_for_the_filter():
    page = _served("https://acme.example/om-oss", _GRID)
    assert asyncio.run(names_on_pages(_ROLE, [page])) == {"lina", "holm", "per", "ekstrom"}


def test_reading_names_off_a_huge_team_page_never_stalls_the_event_loop(monkeypatch):
    """Peer finding 01:25: the card parser is O(40 x N) over a page — 73 s on a 2.5 MB one. It is handed the first
    300 KB only, in a worker thread, under a hard 2 s cap: a parser stuck on a hostile page costs this company its
    card names, while the loop every scout shares keeps turning and the company goes on."""
    from phiuto import dom
    real, handed, release = dom.people_cards, [], threading.Event()

    def stuck(html, url, pattern, **kwargs):
        handed.append(len(html))
        release.wait(10)                    # stuck for as long as the test lets it be
        return real(html, url, pattern, **kwargs)

    monkeypatch.setattr(dom, "people_cards", stuck)
    card = '<div class="card"><h3>Lina Holm</h3><p>Produktionschef</p></div>'
    html = "<html><body><main><div class='team'>" + card * (2_500_000 // len(card)) + "</div></main></body></html>"
    page = FetchResult(url="https://acme.example/team", final_url="https://acme.example/team", html=html,
                       fetched_at=FETCHED_AT)

    async def body() -> tuple[set[str], float, float]:
        gaps: list[float] = []
        last = time.monotonic()

        async def tick() -> None:
            nonlocal last
            while True:
                await asyncio.sleep(0.01)
                now = time.monotonic()
                gaps.append(now - last)
                last = now

        ticker = asyncio.create_task(tick())
        started = time.monotonic()
        names = await names_on_pages(_ROLE, [page])
        elapsed = time.monotonic() - started
        ticker.cancel()
        return names, elapsed, max(gaps)

    try:
        names, elapsed, stall = asyncio.run(body())
    finally:
        release.set()
    assert names == set() and 1.5 < elapsed < 3.0, elapsed
    assert stall < 0.25, f"the loop stood still for {stall:.2f} s"
    assert handed == [300_000]


def test_a_scout_without_a_buying_group_does_not_promise_a_person_search():
    """Review M-3: the Product Model's gaps said "person search will fall back to general management"."""
    own, scout = _model().model_copy(update={"buying_group": []}), _model().model_copy(update={"buying_group": []})
    _flag_gaps(own)
    _flag_gaps(scout, people=False)
    assert any("person search will fall back to general management" in g for g in own.gaps_flagged)
    assert not any("person" in g for g in scout.gaps_flagged)
    assert any("general management is named as the role to reach" in g for g in scout.gaps_flagged)


def test_a_people_page_found_in_a_sitemap_is_not_announced_to_a_scout_that_reads_no_people():
    """Review M-4: "A people page was found through the site's own sitemap" in a run that never opens one."""
    sitemap = ('<?xml version="1.0" encoding="UTF-8"?><urlset><url><loc>https://acme.example/team</loc></url>'
               "</urlset>")

    async def fetch(url: str) -> FetchResult:
        return FetchResult(url=url, final_url=url, html=sitemap, fetched_at=FETCHED_AT)

    for people, announced in ((True, 1), (False, 0)):
        said: list[str] = []
        ctx = SimpleNamespace(s=Settings(people=people), gw=SimpleNamespace(fetch=fetch),
                              emit=lambda kind, message, **data: said.append(message))
        smap: dict[str, list[str]] = {}
        asyncio.run(_add_from_sitemap(ctx, "acme.example", "https://acme.example/", smap))
        assert smap["team"] == ["https://acme.example/team"]
        assert len(said) == announced


# ── the review's round 2 (P1-review-1 re-issued: C-1 Ruling 61, I-1 Ruling 62, I-2, M-2) ────────────


def test_a_brand_name_without_a_legal_form_is_read_like_any_company(settings, store, monkeypatch):
    """Ruling 61 (review C-1): search, lookalike and directory candidates are named by brand ("Hallsta Verkstad",
    "Pipedrive"). Ruling 48's test of the NAME dropped every one before a page was read — 0 leads outside the
    register lane. They are read now; only a candidate named like a person must show a company on its own pages."""
    real = offline._load

    def brands(name: str):
        data = real(name)
        if name == "candidates.json":
            data = [[{**c, "name": c["name"].removesuffix(" AB")} for c in batch] for batch in data]
        return data

    monkeypatch.setattr(offline, "_load", brands)
    run = asyncio.run(_run(settings, store, RunOptions(n_leads=3)))
    assert run["status"] == "done", run["error"]
    result = RunResult.model_validate(run["result"])
    assert result.gap_report.termination == "goal_satisfied" and len(result.leads) >= 3
    # which of the brand-named candidates become the three counted leads is scheduling (a run stops once enough are counted,
    # and under load another can finish first: this failed twice in about ten full-suite runs): what must hold is that the
    # first one was RECEIVED as a company — a lead, or a rejection with a reason — and not dropped for its name
    received = {l.company.domain for l in result.leads} | {r.domain for r in result.rejected}
    assert "hallsta-verkstad.example" in received
    assert not any(e["data"].get("skipped") for e in run["events"])


def _one_site(pages: dict[str, str], fetched: list[str]) -> SimpleNamespace:
    async def fetch(url: str) -> FetchResult:
        fetched.append(url)
        html = pages.get(url, "")
        return FetchResult(url=url, final_url=url, html=html, outcome="ok" if html else "http_error",
                           fetched_at=FETCHED_AT)
    return SimpleNamespace(gw=SimpleNamespace(fetch=fetch))


def test_a_candidate_named_like_a_person_is_left_out_unless_its_own_pages_state_a_company(settings):
    """Ruling 61: left out iff no register origin AND named like a person AND no legal marker on its OWN pages —
    decided after the home fetch, before anything is assessed or recorded. The same site with "Karin Lindqvist
    Konsult AB" in its footer is a company."""
    from phiuto.engine import _FindState
    engine = Engine(settings, store=None)
    home = ('<html><body><header><nav><a href="/kontakt">Kontakt</a></nav></header><main><h1>Karin Lindqvist</h1>'
            '<p>Konsult i produktionsplanering sedan 2012.</p></main><footer><p>{footer}</p></footer></body></html>')
    contact = "<html><body><main><p>Ring eller skriv.</p></main></body></html>"
    site = "https://karin-lindqvist.se/"
    karin = Company(id="k", name="Karin Lindqvist", domain="karin-lindqvist.se", website=site)
    state = _FindState(goal=GoalSpec(statement="x"), model=_model(), rejected=[])

    def left_out(company: Company, footer: str | None, fetched: list[str]) -> bool:
        pages = {} if footer is None else {site: home.format(footer=footer), site + "kontakt": contact}
        return asyncio.run(engine._a_persons_own_business(_one_site(pages, fetched), state, company))

    fetched: list[str] = []
    assert left_out(karin, "© Karin Lindqvist", fetched) is True
    # its own contact page was read before it was left out (first as the way in from so short a front page: the gateway's
    # cache answers the second time)
    assert list(dict.fromkeys(fetched)) == [site, site + "kontakt"]
    assert left_out(karin, None, []) is True                    # a site that cannot be read shows no company either
    assert state.cleared == set()
    assert left_out(karin, "© 2026 Karin Lindqvist Konsult AB", []) is False
    assert state.cleared == {"karin-lindqvist.se"}
    # a brand is never held up, and nothing is fetched to decide it; nor is a register's company, whatever its name
    fetched = []
    for company in (Company(id="p", name="Pipedrive", domain="pipedrive.com", website="https://pipedrive.com/"),
                    Company(id="h", name="Hallsta Verkstad", domain="hallsta-verkstad.example",
                            website="https://hallsta-verkstad.example/"),
                    karin.model_copy(update={"domain": "erik-berg.se", "origin": "register",
                                             "register_name": "Bolagsverket"})):
        assert left_out(company, None, fetched) is False, company.name
    assert fetched == []
    # the rejected set lists a person-named candidate only once it was shown to be a company
    assert engine._listed(Rejected(company_name="Karin Lindqvist", domain="karin-lindqvist.se",
                                   reason_code="not_attempted", reason="r"), state)
    assert not engine._listed(Rejected(company_name="Anna Svensson", domain="anna-svensson.se",
                                       reason_code="not_attempted", reason="r"), state)
    assert engine._listed(Rejected(company_name="Pipedrive", domain="pipedrive.com", reason_code="duplicate",
                                   reason="r"), state)


def test_the_gap_report_counts_every_rejection_whatever_the_rejected_set_lists(settings):
    """Review C-1: the rejected set a visitor read hid every name without a legal form — brands included — and the
    report counted that scrubbed set, so "N were rejected for failing a hard criterion" moved with what was hidden.
    Brands are listed now, only an unconfirmed person's name is not, and the report counts every rejection."""
    from phiuto.engine import _FindState
    stored: dict = {}
    engine = Engine(settings, SimpleNamespace(update_run=lambda _run_id, **fields: stored.update(fields)))
    ctx = SimpleNamespace(s=settings, run_id="r", known_names=set(), elapsed=1.0,
                          llm=SimpleNamespace(meter=SimpleNamespace(lines={}, total_eur=0.0)),
                          gw=SimpleNamespace(fetches=0, cache_hits=0, renders=0, blocked=0, stealth_used=0))
    rows = [Rejected(company_name="Västerås Rådgivning", domain="vasteras-radgivning.example",
                     reason_code="failed_hard_criterion", reason="Not a consultancy — one that Anna Svensson runs"),
            Rejected(company_name="Pipedrive", domain="pipedrive.com", reason_code="failed_hard_criterion", reason="r"),
            Rejected(company_name="Anna Svensson", domain="anna-svensson.se", reason_code="failed_hard_criterion",
                     reason="r")]
    state = _FindState(goal=GoalSpec(statement="x", n_leads=3), model=_model(), rejected=rows)
    engine._snapshot(ctx, state, termination="goal_satisfied", final=True)
    result = RunResult.model_validate(stored["result_json"])
    assert [r.company_name for r in result.rejected] == ["Västerås Rådgivning", "Pipedrive"]
    assert result.rejected[0].reason == "Failed one of your hard criteria."
    assert result.gap_report.disqualified == 3
    assert "3 were rejected for failing a hard criterion" in result.gap_report.narrative


def test_a_blank_on_one_company_never_blanks_another_companys_own_words_or_urls():
    """Review I-1, Ruling 62 (3): the filter learnt every blanked run as a name, so one lead's headline blanked
    another company's own quote and cut its own press URL to the host. It learns nothing from what it blanks."""
    from phiuto.deliver import lead_allow, scrub_lead
    from phiuto.models import Signal
    model, goal, known = _model(), GoalSpec(statement="x"), set()
    timber = Company(id="a", name="Nordic Timber Group AB", domain="nordic-timber.example",
                     website="https://nordic-timber.example/")
    press = Evidence(url="https://nordic-timber.example/nyheter/plant", quote="Erik Berg Opens the Plant in Köping",
                     grounded=True)
    a = Lead(id="a", status="company_only", company=timber,
             signals=[Signal(type="expansion", summary="Nordic Timber Group Opens Plant in Köping", evidence=[press])])
    scrub_lead(a, lead_allow(a, model, goal), known)
    assert a.signals[0].summary == "Nordic Timber Group Opens Plant in Köping"      # Title Case is no name
    assert a.signals[0].evidence[0].quote == ""                                     # a person is
    assert known == set()                                                            # and nothing was learnt
    scandi = Company(id="b", name="Scandi Group AB", domain="scandi-group.example", website="https://scandi-group.example/")
    own = Evidence(url="https://scandi-group.example/nyheter/new-plant-opens", quote="Our Plant in Köping runs two shifts.",
                   grounded=True)
    b = Lead(id="b", status="company_only", company=scandi,
             criteria=[CriterionResult(criterion_id="C-q1", text="Runs its own plant", kind="hard", verdict="pass",
                                       reason="Opens Plant In Köping", evidence=[own])])
    scrub_lead(b, lead_allow(b, model, goal), known)
    assert b.criteria[0].reason == "Opens Plant In Köping"
    assert (b.criteria[0].evidence[0].quote, b.criteria[0].evidence[0].url) == (own.quote, own.url)


class _Echo(_Drafting):
    """A model that copies a playbook proof into its facts worth raising, word for word."""

    def __init__(self, mention: str) -> None:
        super().__init__()
        self.mention, self.known_names = mention, set()

    async def _structured(self, seam, system, user, schema, *, tier="fast"):
        self.prompts.append((system, user))
        return schema.model_validate({
            "channel": "Contact form", "angle": "Lead with their plant data (F1).", "opener": "",
            "fact_ids_used": ["F1"], "facts_to_mention": [self.mention, "F1"],
            "avoid": [], "success_factors": ["Fit (F1)"], "risk_factors": ["Timing unknown"]})


def test_a_named_testimonial_in_the_playbook_never_reaches_a_visitors_approach(monkeypatch):
    """Review I-2: the playbook's proofs are the seller's own words — often a customer's signed testimonial — and
    reached the model unscreened, then came back in the facts worth raising. A visitor's draft is told only the
    proofs that name nobody; an operator's run is told what it always was."""
    from phiuto import deliver
    from phiuto.deliver import PLAYBOOK_FACT
    signed = ("Messaging theme for Tillverkare (Phiuto's wording): Faster audits — the seller's own words: "
              "“Anna Svensson, CFO at Kund AB: Nordlys halved our reporting time.”")
    plain = ("Messaging theme for Tillverkare (Phiuto's wording): Plant data — the seller's own words: "
             "“Audit-ready ESRS reports in weeks, not quarters.”")
    monkeypatch.setattr(deliver, "messaging_facts", lambda _strategy, _lead: [signed, plain])
    lead = Lead(id="l", status="company_only", company=CO.model_copy(update={"description": "builds pumps"}))
    ctx = _Echo(PLAYBOOK_FACT + signed)
    draft = asyncio.run(draft_approach(ctx, lead, _model(), GoalSpec(statement="x"), people=False, visitor=True))
    user = ctx.prompts[0][1]
    assert "Anna Svensson" not in user and plain in user
    assert draft is not None and not any("Anna Svensson" in fact for fact in draft.facts_to_mention)
    operator = _Echo(PLAYBOOK_FACT + signed)
    asyncio.run(draft_approach(operator, lead, _model(), GoalSpec(statement="x")))
    assert signed in operator.prompts[0][1]


def test_a_signal_type_or_verdict_added_later_costs_its_own_text_never_the_run():
    """Review M-2: the fallbacks were plain lookups, and the snapshot pass runs outside the per-company guard — a
    signal type or a verdict added later (a tech stack, a SignalSpec) whose text is blanked must not raise."""
    from phiuto.deliver import scrub_lead
    from phiuto.models import Signal
    lead = Lead(id="l", status="company_only", company=CO,
                signals=[Signal(type="funding", summary="Erik Berg invests in Acme")],
                criteria=[CriterionResult(criterion_id="x", text="t", kind="hard", verdict="pass",
                                          reason="Erik Berg says so")])
    lead.signals[0].type = "tech_stack"                 # not a SignalType today
    lead.criteria[0].verdict = "partly"                 # not a Verdict today
    scrub_lead(lead, frozenset(), set())
    assert lead.signals[0].summary == "A buying signal was found"
    assert lead.criteria[0].reason == "Assessed from the pages this scout read."


def test_a_person_named_in_the_sellers_offer_is_vouched_for_on_no_lead():
    """P1 review 2, m-3: the offer and the category are sentences a model wrote, and every word of them joined the
    allow-set — "The Anna Svensson method" let "Grundare Anna Svensson leder bolaget" through on every lead. Their
    given names are left out now; the company's, the seller's and the competitors' names are still vouched whole."""
    from phiuto.deliver import lead_allow
    from phiuto.namesafe import has_name
    model = _model().model_copy(update={
        "offer": ModelField(value="The Anna Svensson method: ESG reporting for manufacturers"),
        "category": ModelField(value="Sustainability software by Erik Berg")})
    allow = lead_allow(Lead(id="l", status="company_only", company=CO), model,
                       GoalSpec(statement="x", competitors=["Martin & Servera"]))
    assert has_name("Grundare Anna Svensson leder bolaget", allow)
    assert has_name("Erik Berg utsedd till ny CFO", allow)
    assert not has_name("Martin Servera levererar", allow)                  # a competitor's name, whole
    assert not has_name("Acme AB och Nordlys: ESG Reporting Method For Manufacturers", allow)
