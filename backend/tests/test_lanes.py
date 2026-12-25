"""Provenance, part 2 (plan workstream D; ledger Rulings 7-9, 22, 33; B4): every study files what it asked, found and read
under its own lane, and says ONE ``study`` event per invocation — identifiers and counts only; a caller that skips a
search because the run's free searches are used up records the question it did not ask; and the record is read back
by the owner's route (``/api/runs/{id}/sources``) and the visitor's (``/api/public/runs/{token}/sources``), the latter
through ``publicview.public_source`` alone.

Offline: the fixture web, OfflineLLM, fake registers, a fake search service and a fake job-ads API; no network, no key.
Every name below is invented."""

from __future__ import annotations

import asyncio
import json
from collections import Counter
from typing import Any

import pytest
from starlette.testclient import TestClient

from phiuto import publicview
from phiuto.apiclient import ApiUnavailable
from phiuto.context import FETCH_BUCKETS, Ctx, lane, person_scope_on
from phiuto.discover import Discovery
from phiuto.engine import Engine, make_gateway
from phiuto.models import BuyingRole, Company, GoalSpec, ModelField, Person, ProductModel
from phiuto.offline import OfflineLLM
from phiuto.qualify import Assessed
from phiuto.registers_se import SwedenRegister
from phiuto.sources import Sources
from phiuto.store import SOURCE_LANES, SOURCES_PAGE_MAX, Store
from phiuto.websearch import RunSearch, WebResult
from tests.conftest import CSRF, SITE, await_status
from tests.test_discover import (  # noqa: F401 — run_ladder is a fixture
    LIST_PICKS, PLAN, SERP, FakeRegister, FakeSearch, _ctx as discovery_ctx, _goal_and_model, _hit, _signals_answer,
    run_ladder,
)
from tests.test_golden import served
from tests.test_people_off import _GIVEN, _SLUGS, _SURNAMES, named_web  # noqa: F401 — named_web is a fixture
from tests.test_public_api import (  # noqa: F401 — scout is a fixture
    NAMED, NOT_FOUND, FakePlane, Forbidden, finish, scout, started,
)
from tests.test_sweden import FakeJobs, index  # noqa: F401 — index is a fixture

STUDY_KEYS = {"study", "engine", "n_hits", "company"}


def rows_of(store: Store, run_id: str) -> list[dict[str, Any]]:
    """Every source row of a run, paged the way a client pages them."""
    out: list[dict[str, Any]] = []
    while True:
        page = store.sources_after(run_id, out[-1]["seq"] if out else 0, limit=500)
        if not page:
            return out
        out += page


def studies(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [e for e in events if e["kind"] == "study"]


def assert_counts_match(store: Store, run_id: str, rows: list[dict[str, Any]]) -> None:
    """``source_counts`` — what a lane shows before its rows are paged in — is the rows, lane by lane, kind by kind."""
    seen: dict[str, Counter[str]] = {}
    for r in rows:
        seen.setdefault(r["lane"], Counter())[r["kind"]] += 1
    assert store.source_counts(run_id) == {name: dict(kinds) for name, kinds in seen.items()}


def assert_events_carry_no_address_and_no_query(events: list[dict[str, Any]], rows: list[dict[str, Any]]) -> None:
    """identity/12 R6 for what B4 adds: no event's data carries an address or a search's words, and no study, search
    or fetch event says one in its message either. (A job-ads query is a role title, which the discovery ladder's own
    "live job ad for …" line has always named.)"""
    data = json.dumps([e["data"] for e in events], ensure_ascii=False)
    said = json.dumps([e["message"] for e in events if e["kind"] in ("study", "search", "fetch")], ensure_ascii=False)
    for r in rows:
        if r["url"]:
            assert r["url"] not in data and r["url"] not in said, r["url"]
        if r["query"]:
            assert r["query"] not in data, r["query"]
            if r["engine"] != "jobtech":
                assert r["query"] not in said, r["query"]
    for study in studies(events):
        assert set(study["data"]) == STUDY_KEYS, study
        assert study["data"]["study"] in SOURCE_LANES and isinstance(study["data"]["n_hits"], int)


# ── 1. the studies that run today, end to end ────────────────────────────────


def _swedish_run(index, run_ladder, monkeypatch, store) -> tuple[dict, list[dict], FakeJobs]:  # noqa: F811
    """The Swedish hosted run of test_sweden: the bulk-file register, website resolution, the job-ads API both ways,
    the free signal research and the owner's corroboration with a LinkedIn result."""
    monkeypatch.setattr("phiuto.discover._COUNTRY_TLD", {"SE": "example"})
    serp = {'"Karin Lindqvist-Testperson"': [
        WebResult(url="https://se.linkedin.com/in/karin-lindqvist-testperson", snippet="Hallstahammar",
                  title="Karin Lindqvist-Testperson – Hållbarhetschef – Hallsta Verkstad AB | LinkedIn")]}
    jobs = FakeJobs()
    sources = Sources(registers=[SwedenRegister(index)], web=RunSearch(FakeSearch(serp)), jobs=jobs)
    plan = {**PLAN, "industry_classes": [{"code": "25.53", "label": "Machining of metals"}]}
    run, _result, _llm = run_ladder(sources, {"plan.discovery": plan, "signals.extract": _signals_answer}, n_leads=4)
    return run, rows_of(store, run["id"]), jobs


@pytest.mark.full_spine
def test_every_study_of_a_swedish_run_files_its_rows_in_its_own_lane_and_says_one_event(index, run_ladder,  # noqa: F811
                                                                                       monkeypatch, store):
    run, rows, jobs = _swedish_run(index, run_ladder, monkeypatch, store)
    by_lane: dict[str, list[dict]] = {}
    for r in rows:
        by_lane.setdefault(r["lane"], []).append(r)
    assert {"website", "registers", "job_ads", "news", "linkedin"} <= set(by_lane), sorted(by_lane)
    assert_counts_match(store, run["id"], rows)

    # the register: one hit per company it listed — its registered name, its website once known, the register's id
    registers = by_lane["registers"]
    assert {(r["kind"], r["engine"], r["tier"]) for r in registers} == {("hit", "scb_se", "free")}
    listed = {r["title"]: r for r in registers}
    assert {"Hallsta Verkstad AB", "Dalarna Mekan AB", "Östgöta Gjuteri AB"} <= set(listed)
    assert listed["Hallsta Verkstad AB"]["url"] == "https://hallsta-verkstad.example/"
    assert all(r["meta"] == {"orgnr_present": True} and not r["query"] and not r["snippet"] for r in registers)
    assert len(listed) == len(registers), "a register row is recorded once, however many waves meet it"

    # the job-ads API: what was asked (a role title, never an organisation number) and the ads, headline and page
    job_ads = by_lane["job_ads"]
    assert {r["engine"] for r in job_ads} == {"jobtech"} and {r["tier"] for r in job_ads} == {"free"}
    asked = {r["query"] for r in job_ads if r["kind"] == "query"}
    assert set(jobs.asked) <= asked <= {"", *jobs.asked} and not [q for q in asked if any(c.isdigit() for c in q)]
    ads = {r["url"]: r for r in job_ads if r["kind"] == "hit"}
    assert (ads["https://arbetsformedlingen.se/platsbanken/annonser/2"]["title"],
            ads["https://arbetsformedlingen.se/platsbanken/annonser/2"]["meta"]) == ("Hållbarhetschef",
                                                                                   {"published": "2026-09-10"})
    # Hallsta's owner was found, and the engine researches a company whose owner it holds under that person's scope
    # (Ruling 33, engine.py): its ads, and its news searches, keep their addresses only — the safe side
    assert ads["https://arbetsformedlingen.se/platsbanken/annonser/1"]["title"] == ""
    assert ads["https://arbetsformedlingen.se/platsbanken/annonser/1"]["meta"] == {"published": "2026-09-01",
                                                                                  "redacted": True}

    # the free signal research: the company's own searches and the pages they led to are the news lane's
    news = by_lane["news"]
    assert '"Småland Plast AB"' in {r["query"] for r in news if r["kind"] == "query"}      # no owner: words kept
    assert {r["engine"] for r in news if r["kind"] == "query"} == {"fixture-search"}
    # the corroboration of the owner is a search about a person: its lane is LinkedIn's, and it keeps addresses only
    linkedin = by_lane["linkedin"]
    corroboration = [r for r in linkedin if r["meta"].get("redacted")]
    assert {r["url"] for r in corroboration if r["kind"] == "hit"} == {
        "https://se.linkedin.com/in/karin-lindqvist-testperson"}
    assert all(not r["query"] and not r["title"] and not r["snippet"] for r in corroboration)
    # the company-page lookup (B5) shares the lane: a company's words, and company pages only — never a profile
    lookups = [r for r in linkedin if not r["meta"].get("redacted")]
    assert lookups and all(r["kind"] == "query" and r["query"].endswith('" linkedin') for r in lookups)

    said: dict[tuple[str, str, str], list[int]] = {}
    for e in studies(run["events"]):
        said.setdefault((e["data"]["study"], e["data"]["engine"], e["data"]["company"]), []).append(e["data"]["n_hits"])
    assert said[("registers", "scb_se", "")] == [len(registers)]
    assert said[("job_ads", "jobtech", "")] == [1]                                   # the employers hiring, once
    assert said[("job_ads", "jobtech", "hallsta-verkstad.example")] == [1]           # this company's own ads
    assert said[("news", "fixture-search", "hallsta-verkstad.example")] == [0]              # asked, and nothing came back
    # the corroboration found the profile; the company-page lookup then found no company page
    assert said[("linkedin", "fixture-search", "hallsta-verkstad.example")] == [1, 0]
    assert_events_carry_no_address_and_no_query(run["events"], rows)
    assert "karin" not in json.dumps(run["events"], ensure_ascii=False).casefold()


def test_the_offline_run_puts_the_model_searches_signal_research_in_the_news_lane(run_engine, store):
    run, _result = run_engine(n_leads=4)
    rows = rows_of(store, run["id"])
    lanes = {r["lane"] for r in rows}
    # no free tier, no register here; the Reddit study's one search restricted to reddit.com (B5) is Reddit's, the
    # Hacker News study's questions to the fixture API are its own lane's (C3), and what Hallsta's own pages load is
    # the tech lane's (C2)
    assert lanes == {"website", "web_search", "news", "reddit", "hackernews", "tech"}, lanes
    assert_counts_match(store, run["id"], rows)
    seed = [r for r in rows if r["kind"] == "query" and r["meta"].get("seam") == "seed.search"]
    research = [r for r in rows if r["kind"] == "query" and r["meta"].get("seam") == "signals.research"]
    assert seed and {r["lane"] for r in seed} == {"web_search"}
    assert research and {r["lane"] for r in research} == {"news"}
    # the consulted pages, and the signal pages it re-fetched to check a quote, are the news lane's too
    assert "https://branschnytt.example/ostgota-hallbarhet" in {r["url"] for r in rows if r["lane"] == "news"}
    assert {r["kind"] for r in rows if r["lane"] == "news"} == {"query", "hit", "fetch"}
    news = [e["data"] for e in studies(run["events"]) if e["data"]["study"] == "news"]
    assert len(news) == len(research) and {d["engine"] for d in news} == {"provider_search"}
    assert all(d["company"] for d in news)
    assert_events_carry_no_address_and_no_query(run["events"], rows)


def test_the_free_discovery_searches_and_the_list_pages_they_surface_are_the_web_searchs(run_ladder, store):  # noqa: F811
    """A member list found by the free search is read as part of that search, so its page is the web search's lane;
    the companies it lists are fetched later as companies, in the website's."""
    sources = Sources(web=RunSearch(FakeSearch(SERP)), paid_search="never")
    canned = {"plan.discovery": PLAN, "directory.extract": LIST_PICKS, "signals.extract": _signals_answer}
    run, _result, _llm = run_ladder(sources, canned, n_leads=4)
    rows = rows_of(store, run["id"])
    fetched = {r["url"]: r["lane"] for r in rows if r["kind"] == "fetch"}
    assert fetched["https://teknikforbundet.example/medlemmar"] == "web_search"
    assert fetched["https://hallsta-verkstad.example/"] == "website"
    asked = {r["query"]: r["lane"] for r in rows if r["kind"] == "query" and r["engine"] == "fixture-search"}
    assert asked["medlemsföretag teknikförbundet"] == "web_search"
    research = {lane_name for query, lane_name in asked.items()                               # '"<company>" …'
                if query.startswith('"') and not query.endswith('" linkedin')}
    assert research == {"news"}
    # B5: the company-page lookup is LinkedIn's
    assert {lane_name for query, lane_name in asked.items() if query.endswith('" linkedin')} == {"linkedin"}
    assert_counts_match(store, run["id"], rows)
    assert_events_carry_no_address_and_no_query(run["events"], rows)


def test_the_owners_corroboration_is_a_search_about_a_person_whoever_calls_it(settings, store):
    """Ruling 7 at the query itself, not only by the engine's scope: research called with an owner outside any
    person's scope still keeps no words of the corroboration, and files it in LinkedIn's lane."""
    from phiuto.research import free_research

    web = RunSearch(FakeSearch({'"Karin Lindqvist-Testperson"': [
        WebResult(url="https://se.linkedin.com/in/karin-lindqvist-testperson", title="Karin Lindqvist-Testperson")]}))
    ctx = _research_ctx(settings, store, web)
    web.on_search = ctx.record_free_search
    goal, model = _goal()
    owner = Person(id="p1", name="Karin Lindqvist-Testperson", title="Driftchef")
    asyncio.run(free_research(ctx, goal, model, _company(), owner))
    rows = rows_of(store, "r1")
    person = [r for r in rows if r["lane"] == "linkedin"]
    assert [(r["kind"], r["query"], r["title"]) for r in person] == [("query", "", ""), ("hit", "", "")]
    words = json.dumps([[r["query"], r["title"], r["snippet"]] for r in rows], ensure_ascii=False).casefold()
    assert all(r["meta"].get("redacted") for r in person) and "karin" not in words     # the address alone is kept
    assert {r["lane"] for r in rows if r["kind"] == "query" and r["query"]} == {"news"}      # the company's own
    said = {e["data"]["study"]: e["data"]["n_hits"] for e in store.events_after("r1", 0) if e["kind"] == "study"}
    assert said == {"news": 0, "linkedin": 1}


def test_a_register_row_is_listed_once_and_a_register_read_empty_still_says_so(settings, store):
    empty = FakeRegister([], counts={"2562": 1})
    sources = Sources(registers=[empty], paid_search="never")

    async def go() -> Discovery:
        ctx = discovery_ctx(settings, store, sources, canned={"plan.discovery": {**PLAN, "queries": []}})
        store.create_run("t", "nordlys.example", {})
        goal, model = _goal_and_model(["Sweden"])
        disc = Discovery(ctx, goal, model, {"nordlys.example"}, [])
        await disc.prepare()
        await disc.wave(1, [], need=4)
        await ctx.gw.aclose()
        return disc

    disc = asyncio.run(go())
    (study,) = [e["data"] for e in store.events_after("t", 0) if e["kind"] == "study"]
    assert study == {"study": "registers", "engine": "fixture", "n_hits": 0, "company": ""}      # read, found none
    row = _hit("Hallsta Verkstad AB", "hallsta-verkstad.example", "556123-4567", 140)
    assert (disc._listed(empty, row, row.website), disc._listed(empty, row, row.website)) == (1, 0)
    assert [(r["lane"], r["title"]) for r in rows_of(store, "t")] == [("registers", "Hallsta Verkstad AB")]


def test_a_register_that_cannot_be_reached_says_its_warning_and_no_study(settings, store):
    """Review B4 I-2 (Ruling 8): an outage is not "nothing found". A register whose page could not be read is no study
    of it — its lane stays "not run in this scout" — and the warning says why."""
    class Unreachable(FakeRegister):
        async def enumerate(self, q):
            raise ApiUnavailable("register.example answered 503", status=503)

    sources = Sources(registers=[Unreachable([], counts={"2562": 1})], paid_search="never")

    async def go() -> None:
        ctx = discovery_ctx(settings, store, sources, canned={"plan.discovery": {**PLAN, "queries": []}})
        store.create_run("t", "nordlys.example", {})
        goal, model = _goal_and_model(["Sweden"])
        disc = Discovery(ctx, goal, model, {"nordlys.example"}, [])
        await disc.prepare()
        await disc.wave(1, [], need=4)
        await disc.wave(2, [], need=4)              # and a register left behind is not read, nor said, again
        await ctx.gw.aclose()

    asyncio.run(go())
    events = store.events_after("t", 0)
    assert not studies(events) and rows_of(store, "t") == []
    assert len([e for e in events if e["kind"] == "warn" and "could not be reached" in e["message"]]) == 1


# ── 2. a skipped search is recorded, not silent (REVISION 6) ─────────────────


class _Nothing:
    async def search(self, query: str, **_kw: Any) -> list[WebResult]:
        return []


def _research_ctx(settings, store: Store, web: RunSearch) -> Ctx:
    store.create_run("r1", "nordlys.example", {})
    return Ctx(run_id="r1", s=settings, store=store, gw=None, llm=OfflineLLM(settings, 1.0),  # type: ignore[arg-type]
               sources=Sources(web=web))


def _company() -> Company:
    return Company(id="c1", name="Alfa Konsult AB", domain="alfa-konsult.example", website="https://alfa-konsult.example/")


def _goal() -> tuple[GoalSpec, ProductModel]:
    goal = GoalSpec(statement="", signal_focus=["hållbarhetsrapport"],
                    persona=[BuyingRole(function="Operations", titles=["Driftchef"])])
    model = ProductModel(seller_name="Nordlys", seller_domain="nordlys.example", offer=ModelField(value="reporting"),
                         category=ModelField(value="software"))
    return goal, model


def test_research_after_the_cap_records_the_searches_it_did_not_ask_in_the_web_search_lane(settings, store):
    from phiuto.research import free_research

    web = RunSearch(_Nothing(), cap=0)
    ctx = _research_ctx(settings, store, web)
    goal, model = _goal()
    owner = Person(id="p1", name="Karin Lindqvist-Testperson", title="Driftchef")

    async def go():
        with lane("news", role="seller"):           # whatever study wraps the call: the record is the run's
            with person_scope_on():                 # the engine's scope around research that corroborates an owner
                return await free_research(ctx, goal, model, _company(), owner)
    out = asyncio.run(go())
    assert out is not None and out[0].signals == [] and web.used == 0

    rows = rows_of(store, "r1")
    assert [(r["kind"], r["lane"], r["engine"], r["tier"], r["outcome"]) for r in rows] == \
        [("query", "web_search", "searxng", "free", "capped")] * 3
    assert all(r["meta"] == {"seam": "signals.free", "redacted": True} for r in rows)       # no role; the scope said
    assert "karin" not in json.dumps(rows, ensure_ascii=False).casefold()
    events = store.events_after("r1", 0)
    (info,) = [e for e in events if e["kind"] == "info"]
    assert info["data"] == {"seam": "signals.free", "capped": 3, "domain": "alfa-konsult.example"}
    assert not [e for e in events if e["kind"] in ("search", "study")]


def test_research_after_the_cap_outside_a_persons_scope_keeps_the_company_searches_words(settings, store):
    from phiuto.research import free_research

    ctx = _research_ctx(settings, store, RunSearch(_Nothing(), cap=0))
    goal, model = _goal()
    owner = Person(id="p1", name="Karin Lindqvist-Testperson", title="Driftchef")
    asyncio.run(free_research(ctx, goal, model, _company(), owner))
    rows = rows_of(store, "r1")
    assert [r["query"] for r in rows] == ['"Alfa Konsult AB"', '"Alfa Konsult AB" hållbarhetsrapport', ""]
    # the owner's corroboration is a search about a person whatever scope the caller set (Ruling 7)
    assert [r["meta"] for r in rows] == [{"seam": "signals.free"}] * 2 + [{"seam": "signals.free", "redacted": True}]


def test_a_broken_free_tier_is_not_a_spent_cap_and_records_nothing(settings, store):
    from phiuto.research import free_research

    class Broken:
        async def search(self, query: str, **_kw: Any) -> list[WebResult]:
            raise ConnectionError("down")

    web = RunSearch(Broken(), cap=60)
    ctx = _research_ctx(settings, store, web)
    for q in ("a", "b", "c"):
        asyncio.run(web.search(q))
    assert not web.available and not web.capped
    goal, model = _goal()
    assert asyncio.run(free_research(ctx, goal, model, _company(), None)) is None      # unavailable: may fall back
    assert rows_of(store, "r1") == [] and not store.events_after("r1", 0)


def test_discovery_after_the_cap_records_each_question_once_and_says_one_count_per_wave(settings, store):
    web = RunSearch(FakeSearch({}), cap=0)
    sources = Sources(web=web, paid_search="never")

    async def go() -> None:
        ctx = discovery_ctx(settings, store, sources)
        store.create_run("t", "nordlys.example", {})
        goal, model = _goal_and_model(["Sweden"])
        disc = Discovery(ctx, goal, model, {"nordlys.example"}, [])
        await disc.prepare()
        await disc.wave(1, [], need=10)
        await disc.wave(2, [], need=10)             # the same questions again: recorded once
        await ctx.gw.aclose()

    asyncio.run(go())
    rows = rows_of(store, "t")
    first_three = [q["query"] for q in PLAN["queries"][:3]]
    assert [r["query"] for r in rows] == first_three
    assert {(r["kind"], r["lane"], r["outcome"], json.dumps(r["meta"])) for r in rows} == \
        {("query", "web_search", "capped", '{"seam": "discover.search"}')}
    counts = [e["data"] for e in store.events_after("t", 0) if e["kind"] == "info" and "capped" in e["data"]]
    assert counts == [{"wave": 1, "capped": 3}], counts


def test_website_look_ups_past_their_share_are_recorded_as_not_asked(settings, store):
    rows_in = [(f"Okänt Bolag {i} AB", f"5560{i:02d}-0000") for i in range(1, 9)]
    web = RunSearch(FakeSearch({}), cap=4)          # a share of 2 look-ups; the other rows are not searched for
    register = FakeRegister([_hit(name, "", orgnr, None, site=False) for name, orgnr in rows_in], counts={"2562": 8})
    sources = Sources(registers=[register], web=web, paid_search="never")

    async def go() -> None:
        ctx = discovery_ctx(settings, store, sources, canned={"plan.discovery": {**PLAN, "queries": []}})
        Engine._record_sources(ctx)                 # the seams, wired as a run wires them
        store.create_run("t", "nordlys.example", {})
        goal, model = _goal_and_model(["Sweden"])
        disc = Discovery(ctx, goal, model, {"nordlys.example"}, [])
        await disc.prepare()
        await disc.wave(1, [], need=8)
        await ctx.gw.aclose()

    asyncio.run(go())
    assert web.used == 2
    rows = rows_of(store, "t")
    capped = [r for r in rows if r["outcome"] == "capped"]
    asked = [r for r in rows if r["kind"] == "query" and not r["outcome"]]
    assert len(asked) == 2 and len(capped) == 6
    assert {r["query"] for r in capped} | {r["query"] for r in asked} == {f"{name} Fixtureby" for name, _ in rows_in}
    assert {(r["lane"], r["meta"]["seam"]) for r in capped} == {("web_search", "register.resolve")}
    # every row the register listed is one hit, resolved or not
    assert sorted(r["title"] for r in rows if r["lane"] == "registers") == sorted(name for name, _ in rows_in)
    assert {r["url"] for r in rows if r["lane"] == "registers"} == {""}


def test_an_exploration_after_the_cap_records_that_it_could_not_search(settings, store):
    from phiuto.people import explore_for_person

    store.create_run("r3", "nordlys.example", {})
    home = served("https://acme.example/", "<html><body><main><p>Acme AB</p></main></body></html>")
    ctx = Ctx(run_id="r3", s=settings, store=store, gw=make_gateway(settings, store), llm=OfflineLLM(settings, 1.0),
              sources=Sources(web=RunSearch(_Nothing(), cap=0)))
    company = Company(id="c1", name="Acme AB", domain="acme.example", website="https://acme.example/")
    goal = GoalSpec(statement="", persona=[BuyingRole(function="Sustainability", titles=["Hållbarhetschef"])])

    async def go():
        with person_scope_on():
            try:
                return await explore_for_person(ctx, goal, Assessed(company=company, criteria=[], home=home,
                                                                    pages=[home]))
            finally:
                await ctx.gw.aclose()
    assert asyncio.run(go()) is None
    (row,) = rows_of(store, "r3")
    assert (row["kind"], row["lane"], row["query"], row["outcome"]) == ("query", "web_search", "", "capped")
    assert row["meta"] == {"seam": "people.explore", "redacted": True}
    assert [e["data"] for e in store.events_after("r3", 0) if "capped" in e["data"]] == \
        [{"seam": "people.explore", "capped": 1, "domain": "acme.example"}]


class _InFlight:
    """A search service that answers after one suspension, as a real one does: the searches a caller gathers are out
    together, so the run's last free slot can go to one of them while the others meet the spent cap in flight."""

    def __init__(self) -> None:
        self.asked: list[str] = []

    async def search(self, query: str, **_kw: Any) -> list[WebResult]:
        self.asked.append(query)
        await asyncio.sleep(0)
        return []


def _capped_rows(rows: list[dict[str, Any]]) -> list[tuple[str, str, dict[str, Any]]]:
    return [(r["query"], r["lane"], r["meta"]) for r in rows if r["outcome"] == "capped"]


def test_a_cap_met_inside_the_news_study_files_what_it_refused_as_the_web_searchs_and_says_so(settings, store):
    """Review B4 I-1 and M-1: what the spent cap refused while this company's searches were in flight is the run's —
    the web search's lane, no study's role, the seam that asked, one count — however the study that met it is filed,
    so it lands in one place from one run to the next; and the search this company did ask is still its news study."""
    from phiuto.research import free_research

    backend = _InFlight()
    web = RunSearch(backend, cap=1)
    ctx = _research_ctx(settings, store, web)
    web.on_search = ctx.record_free_search
    goal, model = _goal()
    owner = Person(id="p1", name="Karin Lindqvist-Testperson", title="Driftchef")

    async def go():
        with lane("news", role="seller"):           # whatever study wraps the call
            return await free_research(ctx, goal, model, _company(), owner)
    out = asyncio.run(go())
    assert out is not None and out[0].signals == [] and backend.asked == ['"Alfa Konsult AB"']      # nothing more

    rows = rows_of(store, "r1")
    assert _capped_rows(rows) == [('"Alfa Konsult AB" hållbarhetsrapport', "web_search", {"seam": "signals.free"}),
                                  ("", "web_search", {"seam": "signals.free", "redacted": True}),      # the owner's
                                  ("", "web_search", {})]                                              # the run's marker
    assert [(r["query"], r["lane"]) for r in rows if r["kind"] == "query" and not r["outcome"]] == \
        [('"Alfa Konsult AB"', "news")]
    assert "karin" not in json.dumps(rows, ensure_ascii=False).casefold()
    events = store.events_after("r1", 0)
    assert [e["data"] for e in events if e["kind"] == "info"] == \
        [{"seam": "signals.free", "capped": 2, "domain": "alfa-konsult.example"}]
    # asked, answered with nothing: the news study ran; the corroboration was never asked, so LinkedIn's did not
    assert [e["data"] for e in studies(events)] == \
        [{"study": "news", "engine": "searxng", "n_hits": 0, "company": "alfa-konsult.example"}]


def test_a_news_search_asked_beside_its_same_worded_twin_the_cap_refused_is_still_the_news_study(settings, store):
    """Review B4-2 M-2: with no signal focus the company's two searches share their words (one asks the news). When
    the run's last free slot goes to the news search, the twin the cap refused must not make the search that WAS
    asked read as refused: the news study ran — the lane is not "not run" — and one search went unasked."""
    from phiuto.research import free_research

    backend = _InFlight()
    web = RunSearch(backend, cap=1)
    ctx = _research_ctx(settings, store, web)
    web.on_search = ctx.record_free_search
    goal, model = _goal()
    out = asyncio.run(free_research(ctx, goal.model_copy(update={"signal_focus": []}), model, _company(), None))
    assert out is not None and out[0].signals == [] and backend.asked == ['"Alfa Konsult AB"']

    rows = rows_of(store, "r1")
    assert _capped_rows(rows) == [('"Alfa Konsult AB"', "web_search", {"seam": "signals.free"}),
                                  ("", "web_search", {})]
    assert [(r["query"], r["lane"]) for r in rows if r["kind"] == "query" and not r["outcome"]] == \
        [('"Alfa Konsult AB"', "news")]
    events = store.events_after("r1", 0)
    assert [e["data"] for e in events if e["kind"] == "info"] == \
        [{"seam": "signals.free", "capped": 1, "domain": "alfa-konsult.example"}]
    assert [e["data"] for e in studies(events)] == \
        [{"study": "news", "engine": "searxng", "n_hits": 0, "company": "alfa-konsult.example"}]


def test_discovery_searches_the_cap_refused_in_flight_carry_their_seam_and_the_waves_count(settings, store):
    web = RunSearch(_InFlight(), cap=1)
    sources = Sources(web=web, paid_search="never")

    async def go() -> None:
        ctx = discovery_ctx(settings, store, sources)
        Engine._record_sources(ctx)
        store.create_run("t", "nordlys.example", {})
        goal, model = _goal_and_model(["Sweden"])
        disc = Discovery(ctx, goal, model, {"nordlys.example"}, [])
        await disc.prepare()
        await disc.wave(1, [], need=10)
        await ctx.gw.aclose()

    asyncio.run(go())
    rows = rows_of(store, "t")
    first, *refused = [q["query"] for q in PLAN["queries"][:3]]
    assert _capped_rows(rows) == [(q, "web_search", {"seam": "discover.search"}) for q in refused] + \
        [("", "web_search", {})]
    assert [r["query"] for r in rows if r["kind"] == "query" and not r["outcome"]] == [first]
    counts = [e["data"] for e in store.events_after("t", 0) if e["kind"] == "info" and "capped" in e["data"]]
    assert counts == [{"wave": 1, "capped": 2}], counts


def test_an_exploration_search_the_cap_refused_says_its_seam_and_its_count(settings, store):
    from phiuto.people import explore_for_person

    class SearchesTwice:
        """people.explore as a model that searches twice; the run's last free slot goes to the first."""

        async def agent(self, seam, system, user, schema, *, tools, **_kw):
            handler = {t.name: t.handler for t in tools}
            for query in ("Karin Lindqvist-Testperson Acme", "Acme AB hållbarhetschef"):
                await handler["search_web"]({"query": query})
            return schema.model_validate({"mentions": []}), []

    store.create_run("r3", "nordlys.example", {})
    home = served("https://acme.example/", "<html><body><main><p>Acme AB</p></main></body></html>")
    web = RunSearch(_InFlight(), cap=1)
    ctx = Ctx(run_id="r3", s=settings, store=store, gw=make_gateway(settings, store),
              llm=SearchesTwice(), sources=Sources(web=web))  # type: ignore[arg-type]
    web.on_search = ctx.record_free_search
    company = Company(id="c1", name="Acme AB", domain="acme.example", website="https://acme.example/")
    goal = GoalSpec(statement="", persona=[BuyingRole(function="Sustainability", titles=["Hållbarhetschef"])])

    async def go():
        try:
            return await explore_for_person(ctx, goal, Assessed(company=company, criteria=[], home=home, pages=[home]))
        finally:
            await ctx.gw.aclose()
    assert asyncio.run(go()) is None
    rows = rows_of(store, "r3")
    assert _capped_rows(rows) == [("", "web_search", {}),                                             # the marker
                                  ("", "web_search", {"seam": "people.explore", "redacted": True})]
    assert "karin" not in json.dumps(rows, ensure_ascii=False).casefold()
    assert [e["data"] for e in store.events_after("r3", 0) if "capped" in e["data"]] == \
        [{"seam": "people.explore", "capped": 1, "domain": "acme.example"}]


# ── 3. what a visitor may read of a row and of an event ──────────────────────

# A person in the words of every lane: a register row that is a sole trader, a job ad naming who to write to, a vendor
# "name", a company page, press, a search result, a LinkedIn result and a Reddit post.
NAMED_ROWS = [
    ("registers", "Sven Enskild-Firmasson", "Innehavare Sven Enskild-Firmasson"),
    ("job_ads", "Assistent till VD Anna Svensson", "Skicka ansökan till Anna Svensson"),
    ("tech", "Anna Svensson", "Anna Svensson installerade HubSpot"),
    ("website", "Om oss — Anna Svensson", "Grundare Anna Svensson leder bolaget."),
    ("news", "Erik Berg utsedd till ny CFO", "Erik Berg tar över efter sommaren."),
    ("web_search", "Ask Anna Svensson anything", "Anna Svensson svarar"),
    ("linkedin", "Karin Lindqvist-Testperson – Hållbarhetschef – Hallsta Verkstad AB | LinkedIn",
     "Karin Lindqvist-Testperson, Hallstahammar"),
    ("reddit", "Anyone worked with Erik Berg at Hallsta?", "Erik Berg was great"),
]


def _row(lane_name: str, title: str, snippet: str, **over: Any) -> dict[str, Any]:
    return {"seq": 1, "ts": "2026-09-30T00:00:00+00:00", "kind": "hit", "lane": lane_name, "engine": "searxng",
            "tier": "free", "query": "", "url": "https://hallsta-verkstad.example/", "title": title, "snippet": snippet,
            "outcome": "", "bytes": 0, "meta": {}, **over}


@pytest.mark.parametrize("lane_name, title, snippet", NAMED_ROWS, ids=[r[0] for r in NAMED_ROWS])
def test_no_lane_shows_a_visitor_a_persons_name_in_a_title_or_a_snippet(lane_name, title, snippet):
    shown = publicview.public_source(_row(lane_name, title, snippet))
    text = json.dumps(shown, ensure_ascii=False)
    for word in ("Svensson", "Enskild", "Berg", "Lindqvist"):
        assert word not in text, (lane_name, text)
    assert shown["title"] == "" and shown["snippet"] == ""


def test_company_data_keeps_its_words_and_other_peoples_lanes_keep_no_snippet():
    kept = {name: publicview.public_source(_row(name, "Hallsta Verkstad AB", "Vi tillverkar svetsade detaljer."))
            for name in sorted(SOURCE_LANES)}
    for name, shown in kept.items():
        assert shown["title"] == "Hallsta Verkstad AB", name
        company_data = name in ("registers", "job_ads", "tech", "website")
        assert shown["snippet"] == ("Vi tillverkar svetsade detaljer." if company_data else ""), name
    # a contact detail in a snippet a lane serves is a person's too
    phoned = publicview.public_source(_row("website", "Kontakt", "Ring direkt 070-123 45 67"))
    assert phoned["snippet"] == "" and phoned["title"] == "Kontakt"
    # what the run vouches for (the company, the seller) is not a name
    vouched = publicview.public_source(_row("registers", "Anna Svensson Design AB", ""),
                                       allow=frozenset({"anna", "svensson", "design"}))
    assert vouched["title"] == "Anna Svensson Design AB"


def test_a_rows_meta_keeps_the_explorers_keys_and_nothing_else():
    meta = {"seam": "signals.research", "role": "seller", "spider": True, "repeat": True, "dom_bomb": True,
            "http_status": 503, "opened": True, "cited": False, "published": "2026-09-01", "redacted": True,
            "final_url": "https://branschnytt.example/erik-berg-utsedd-till-ny-cfo", "orgnr_present": True,
            "provider": "openai", "query_text": "Erik Berg", "subreddit": "sweden", "score": 12}
    shown = publicview.public_source(_row("news", "", "", engine="openai_web_search", meta=meta))
    assert set(shown["meta"]) == {"seam", "role", "spider", "repeat", "dom_bomb", "http_status", "opened", "cited",
                                  "published", "redacted", "final_url", "subreddit", "score"}
    assert shown["meta"]["final_url"] == "https://branschnytt.example/"
    assert shown["engine"] == "provider_search" and "openai" not in json.dumps(shown).casefold()


PROFILE_POST = "https://www.reddit.com/r/u_erik_b/comments/abc/my_week/"     # a post on a user's own profile
SHORT_POST = "https://www.reddit.com/comments/abc/my_week/"                   # its address without the community
COMMUNITY_POST = "https://www.reddit.com/r/sweden/comments/x1/line_down_again/"


def test_a_reddit_rows_community_is_not_shown_when_it_is_a_users_own_page():
    """Review B4 M-4 (Ruling 9, no usernames): a post on a user's own profile names its community ``u_<username>``."""
    mine = publicview.public_source(_row("reddit", "", "", meta={"subreddit": "u_Erik_Berg_1972", "score": 3}))
    assert mine["meta"] == {"score": 3}
    assert publicview.public_source(_row("reddit", "", "", meta={"subreddit": "U_erik"}))["meta"] == {}
    assert publicview.public_source(_row("reddit", "", "", meta={"subreddit": "sweden"}))["meta"] == \
        {"subreddit": "sweden"}


@pytest.mark.parametrize("subreddit, url", [
    *[(name, SHORT_POST) for name in ("u_erik_b", "U_Erik_B", "u/erik", "U/Erik", "r/u_erik_b", " u/erik ")],
    ("u_erik_b", PROFILE_POST), ("", PROFILE_POST), ("", PROFILE_POST.replace("www.", "old.")),
])
@pytest.mark.parametrize("lane_name", ["reddit", "web_search", "website"])
def test_a_row_on_a_users_own_reddit_page_keeps_nothing_that_leads_to_them(lane_name, subreddit, url):
    """Review B4-2 I-3 (REVISION 8(b); Ruling 9, no usernames): a user's own profile is a community named
    ``u_<username>`` — ``u/<username>`` as it is also written — at ``/r/u_<username>/``. Its row keeps no community,
    no title and no snippet, and only the host of its address, whichever lane filed it: the title is what the user
    wrote on their own page, and the address names them."""
    meta = {"subreddit": subreddit, "score": 3} if subreddit else {"score": 3}
    shown = publicview.public_source(_row(lane_name, "My week switching ERP vendors", "We moved to a new ERP.",
                                          url=url, meta=meta))
    assert shown["meta"] == {"score": 3}
    assert (shown["title"], shown["snippet"]) == ("", "")
    assert shown["url"] == url[:url.index("/", len("https://"))] + "/"
    assert "erik" not in json.dumps(shown).casefold()


def test_a_row_of_an_ordinary_community_keeps_its_community_title_and_address():
    shown = publicview.public_source(_row("reddit", "Line down again", "", url=COMMUNITY_POST,
                                          meta={"subreddit": "sweden", "score": 5}))
    assert (shown["meta"], shown["title"], shown["url"]) == ({"subreddit": "sweden", "score": 5}, "Line down again",
                                                             COMMUNITY_POST)
    # a snippet lane keeps its snippet when the row is not on anyone's own page
    assert publicview.public_source(_row("website", "Kontakt", "Vi svarar inom en dag.", url=COMMUNITY_POST,
                                         meta={"subreddit": "unitedkingdom"}))["snippet"] == "Vi svarar inom en dag."
    # the path is Reddit's only on Reddit
    elsewhere = publicview.public_source(_row("web_search", "Svängar", "", url="https://vagverket.example/r/u_sving/"))
    assert (elsewhere["title"], elsewhere["url"]) == ("Svängar", "https://vagverket.example/r/u_sving/")


def test_a_reddit_studys_post_on_a_users_own_page_keeps_nothing_that_leads_to_them():
    """Review B4-2 M-4 (Ruling 9): the study's top posts follow the rows' rule. The post itself stays, blanked, so the
    themes' indexes still point at the posts they cite (Ruling 13)."""
    study = {"study": "reddit", "source": "api", "n_queries": 1, "n_hits": 3,
             "themes": [{"theme": "Switching ERP is slow", "posts": [0, 1, 2]}],
             "top": [{"title": "My week switching ERP vendors", "url": PROFILE_POST, "subreddit": "u_erik_b",
                      "score": 3, "snippet": "We moved to a new ERP."},
                     {"title": "ERP rant", "url": SHORT_POST.replace("://", "://erik_b@"), "subreddit": "U/Erik",
                      "score": 2},
                     {"title": "Line down again", "url": COMMUNITY_POST, "subreddit": "sweden", "score": 5}]}
    shown = publicview.public_view({"result": {"studies": {"reddit": study}}}, token="t")["result"]["studies"]["reddit"]
    assert [(p["title"], p["url"], p["subreddit"], p["snippet"], p["score"]) for p in shown["top"]] == [
        ("", "https://www.reddit.com/", "", "", 3), ("", "https://www.reddit.com/", "", "", 2),
        ("Line down again", COMMUNITY_POST, "sweden", "", 5)]
    assert shown["themes"] == [{"theme": "Switching ERP is slow", "posts": [0, 1, 2]}]
    assert "erik" not in json.dumps(shown).casefold()


def test_the_aggregate_and_study_events_carry_identifiers_and_counts_only():
    search = publicview.public_event({"seq": 3, "ts": "t", "kind": "search", "message": "The free web search answered.",
                                      "data": {"lane": "news", "engine": "searxng", "tier": "free", "n_hits": 4,
                                               "query": '"Hallsta Verkstad AB"', "url": "https://x.example/a"}})
    assert search["data"] == {"lane": "news", "engine": "searxng", "tier": "free", "n_hits": 4}
    fetch = publicview.public_event({"seq": 4, "ts": "t", "kind": "fetch", "message": "Pages so far: 1 read.",
                                     "data": {"lanes": {"news": {"ok": 1, "blocked": 0, "refused": 0, "cache_hit": 0,
                                                                 "failed": 0, "url": "https://x.example/a"}},
                                              "urls": ["https://x.example/a"]}})
    assert fetch["data"] == {"lanes": {"news": {"ok": 1, "blocked": 0, "refused": 0, "cache_hit": 0, "failed": 0}}}
    assert publicview._FETCH_BUCKETS == FETCH_BUCKETS             # the one table of buckets, read in two places
    study = publicview.public_event({"seq": 5, "ts": "t", "kind": "study",
                                     "message": "Job ads: 1 live ad for “Assistent till VD Anna Svensson”.",
                                     "data": {"study": "job_ads", "engine": "jobtech", "n_hits": 1,
                                              "company": "hallsta-verkstad.example", "query": "Hållbarhetschef",
                                              "url": "https://arbetsformedlingen.se/platsbanken/annonser/1"}})
    assert study["data"] == {"study": "job_ads", "engine": "jobtech", "n_hits": 1,
                             "company": "hallsta-verkstad.example"}
    assert study["message"] == ""                   # the ticker composes its own line (Ruling 45)


# ── 4. the read routes ───────────────────────────────────────────────────────


def _pages(client: TestClient, path: str, **params: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    after = 0
    while True:
        answer = client.get(path, params={**params, "after": after})
        assert answer.status_code == 200, answer.text
        assert answer.headers["cache-control"] == "no-store"
        body = answer.json()
        out.append(body)
        if not body["items"]:
            assert body["next_after"] == after
            return out
        assert body["next_after"] == body["items"][-1]["seq"]
        after = body["next_after"]


def test_the_visitor_reads_the_record_of_a_whole_scout_and_no_one_in_it_is_named(scout, named_web):  # noqa: F811
    client = scout()
    token = started(client)["id"]
    run_id = finish(client, token)
    path = f"/api/public/runs/{token}/sources"
    pages = _pages(client, path, limit=40)
    items = [item for page in pages for item in page["items"]]
    counts = pages[0]["counts"]
    assert items and sum(n for kinds in counts.values() for n in kinds.values()) == len(items)
    assert [i["seq"] for i in items] == sorted({i["seq"] for i in items})
    # a people-free scout, offline — with the B5 studies: Reddit's search, and the leads' LinkedIn company pages —
    # C3's Hacker News study, whose fixture API names a person in one title (the name checks below), and C2's vendors
    # read off a lead's own pages
    assert {i["lane"] for i in items} <= {"website", "web_search", "news", "reddit", "linkedin", "hackernews", "tech"}
    assert {"website", "web_search", "news", "reddit", "linkedin", "hackernews", "tech"} <= set(counts)
    for item in items:
        assert set(item) == {"seq", "ts", "kind", "lane", "engine", "tier", "query", "url", "title", "snippet",
                             "outcome", "bytes", "meta"}
        if item["lane"] in ("news", "web_search", "linkedin", "reddit", "hackernews"):
            assert item["snippet"] == "", item
    text = json.dumps(pages, ensure_ascii=False)
    assert "openai" not in text.casefold() and run_id not in text
    folded = text.casefold()
    assert not [n for n in NAMED if n.split(" ", 1)[1].casefold() in folded]
    assert not _SURNAMES.search(text) and not _GIVEN.search(text), (_SURNAMES.search(text), _GIVEN.search(text))
    assert not [slug for slug in _SLUGS if slug in folded]

    # one lane at a time, and a page is never longer than 500 rows whatever is asked
    news = _pages(client, path, lane="news")
    assert {i["lane"] for page in news for i in page["items"]} == {"news"}
    assert len(client.get(path, params={"limit": 100_000}).json()["items"]) == min(500, len(items))
    assert len(client.get(path, params={"limit": 0}).json()["items"]) == 1
    unknown = client.get(path, params={"lane": "gossip"})
    assert (unknown.status_code, unknown.json()["code"]) == (400, "unknown_lane")
    assert client.get(f"/api/public/runs/{'a' * 32}/sources").content == NOT_FOUND
    assert client.get("/api/public/runs/not-a-token/sources").content == NOT_FOUND


def test_the_sources_route_stands_on_the_plane_alone(scout):  # noqa: F811
    from tests.test_publicview import hosted_row

    rows = [_row("news", "Erik Berg utsedd till ny CFO", "Erik Berg tar över", seq=1),
            _row("registers", "Hallsta Verkstad AB", "Registrerad 1972", seq=2, engine="scb_se",
                 meta={"orgnr_present": True})]
    plane = FakePlane(hosted_row(status="done", error=None), [], rows)
    client = scout(public=plane)
    state = client.app.state
    real = state.runs, state.workspaces, state.control
    state.runs, state.workspaces, state.control = Forbidden("runs"), Forbidden("workspaces"), Forbidden("control")
    try:
        body = client.get(f"/api/public/runs/{FakePlane.TOKEN}/sources").json()
        assert [(i["lane"], i["title"], i["snippet"]) for i in body["items"]] == \
            [("news", "", ""), ("registers", "Hallsta Verkstad AB", "Registrerad 1972")]
        assert body["items"][1]["meta"] == {} and body["next_after"] == 2
        assert body["counts"] == {"news": {"hit": 1}, "registers": {"hit": 1}}
        assert client.get(f"/api/public/runs/{FakePlane.TOKEN}/sources", params={"after": 1}).json()["items"][0][
            "seq"] == 2
        # the page size is the route's to hold, whatever plane answers
        assert len(client.get(f"/api/public/runs/{FakePlane.TOKEN}/sources", params={"limit": 0}).json()["items"]) == 1
        plane.deleted = True
        assert client.get(f"/api/public/runs/{FakePlane.TOKEN}/sources").content == NOT_FOUND
    finally:
        state.runs, state.workspaces, state.control = real


def test_a_page_is_never_longer_than_the_stores_whatever_a_client_asks(scout):  # noqa: F811
    """Review B4 M-5: held by the route, so a plane that would answer more serves the store's page size too."""
    from tests.test_publicview import hosted_row

    rows = [_row("website", "Hallsta Verkstad AB", "", seq=n) for n in range(1, SOURCES_PAGE_MAX + 101)]
    client = scout(public=FakePlane(hosted_row(status="done", error=None), [], rows))
    body = client.get(f"/api/public/runs/{FakePlane.TOKEN}/sources", params={"limit": 100_000}).json()
    assert len(body["items"]) == SOURCES_PAGE_MAX == 500 and body["next_after"] == SOURCES_PAGE_MAX


def test_the_owner_reads_the_record_of_a_local_run_as_it_is_stored(serve):
    client = serve()
    started_run = client.post("/api/runs", json={"website": SITE, "options": {"n_leads": 4}}, headers=CSRF)
    assert started_run.status_code == 200, started_run.text
    run_id = started_run.json()["run_id"]
    await_status(client, run_id, "done")
    path = f"/api/runs/{run_id}/sources"
    pages = _pages(client, path, limit=100)
    items = [item for page in pages for item in page["items"]]
    store = client.app.state.workspaces.store_for("local")
    assert items == rows_of(store, run_id), "the owner's route serves the rows as stored"
    assert pages[0]["counts"] == store.source_counts(run_id)
    assert {i["lane"] for i in _pages(client, path, lane="website")[0]["items"]} == {"website"}
    assert client.get(path, params={"lane": "gossip"}).json()["code"] == "unknown_lane"
    assert client.get("/api/runs/0123456789ab/sources").status_code == 404
    assert client.get("/api/runs/not-an-id/sources").status_code == 404
