"""The discovery ladder, end to end, on the synthetic corpus (docs/adr/0010).

The engine, the gateway, the grounding gates and the offline model answers are the real ones from
the golden run. What is swapped in is the *free tier*: a fake register and a fake search service —
so these tests prove the thing the ladder exists for: when a free source can answer, the client's
metered search is never called, and nothing a free source says is believed without being fetched.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
from datetime import date, timedelta
from typing import Any

import httpx
import pytest

from phiuto.context import Ctx
from phiuto.discover import Discovery, Sources, target_countries
from phiuto.engine import Engine, make_gateway
from phiuto.models import BuyingRole, GoalSpec, Icp, ModelField, ProductModel, RunOptions, RunResult
from phiuto.offline import OfflineLLM
from phiuto.registers import RegisterHit, RegisterPage, RegisterQuery
from phiuto.websearch import RunSearch, WebResult

REGISTER = "Bolagsregistret (fixture)"
SITES = [("Hallsta Verkstad AB", "hallsta-verkstad.example", "556123-4567", 140),
         ("Östgöta Gjuteri AB", "ostgota-gjuteri.example", "556234-5677", 210),
         ("Småland Plast AB", "smaland-plast.example", "556345-6788", 95),
         ("Injektion Verktyg AB", "injection-ab.example", "556567-8900", 60),
         ("Värmland Stål AB", "varmland-stal.example", "556890-1234", 4200),     # outside the 50–500 band
         ("Dalarna Mekan AB", "dalarna-mekan.example", "556678-9011", 75),
         ("Nordic Consult AB", "nordic-consult.example", "556456-7898", 55)]


def _hit(name: str, domain: str, orgnr: str, employees: int | None, *, site: bool = True) -> RegisterHit:
    return RegisterHit(name=name, orgnr=orgnr, website=f"https://{domain}/" if site else "", employees=employees,
                       city="Fixtureby", sector="Tillverkning av metallvaror", country="SE", register=REGISTER,
                       licence="CC0", source_url=f"https://register.example/foretag/{orgnr}")


class FakeRegister:
    code, name, licence = "fixture", REGISTER, "CC0"
    countries = frozenset({"SE"})
    filters_size = True

    def __init__(self, hits: list[RegisterHit], counts: dict[str, int]) -> None:
        self.hits, self.counts = hits, counts
        self.queries: list[RegisterQuery] = []

    async def count(self, q: RegisterQuery) -> int | None:
        return max((self.counts.get(c, 0) for c in q.industry_codes), default=0)

    async def enumerate(self, q: RegisterQuery) -> RegisterPage:
        self.queries.append(q)
        start = q.page * q.limit
        return RegisterPage(self.hits[start: start + q.limit], len(self.hits))


class FakeSearch:
    name = "fixture-search"

    def __init__(self, answers: dict[str, list[WebResult]]) -> None:
        self.answers, self.queries = answers, []

    async def search(self, query: str, **_kw: Any) -> list[WebResult]:
        self.queries.append(query)
        return next((results for needle, results in self.answers.items() if needle in query), [])

    async def aclose(self) -> None: ...


class LadderLLM(OfflineLLM):
    """The golden run's canned model, plus answers for the three seams the free tiers add."""

    def __init__(self, settings, budget_eur, canned: dict[str, Any]) -> None:
        super().__init__(settings, budget_eur)
        self.canned = canned
        self.agent_calls: list[tuple[list[str], Any]] = []

    async def structured(self, seam, system, user, schema, *, tier="fast", **kw):
        if seam in self.canned:
            self.meter.check()
            self.meter.add(seam, "gpt-5.6-luna", len(user) // 4, 200)
            answer = self.canned[seam]
            return schema.model_validate(answer(user) if callable(answer) else answer)
        return await super().structured(seam, system, user, schema, tier=tier, **kw)

    async def agent(self, seam, system, user, schema, *, tools, options=None, max_rounds=6):
        self.agent_calls.append(([t.name for t in tools], options))
        return await super().agent(seam, system, user, schema, tools=tools, options=options, max_rounds=max_rounds)


PLAN = {"industry_classes": [{"code": "25.62", "label": "Machining of metals"},
                             {"code": "62.01", "label": "Computer programming (NACE Rev. 2 — renumbered in 2025)"}],
        "industry_terms": ["metalworking industry"], "language": "sv",
        "queries": [{"query": "medlemsföretag teknikförbundet", "kind": "list"},
                    {"query": "verkstadsföretag mellansverige", "kind": "companies"},
                    {"query": "tillverkande företag sverige", "kind": "companies"}]}


@pytest.fixture
def run_ladder(settings, store, monkeypatch):
    def go(sources: Sources, canned: dict[str, Any], **options) -> tuple[dict, RunResult, LadderLLM]:
        monkeypatch.setattr("phiuto.engine.make_llm", lambda s, budget: LadderLLM(s, budget, canned))

        async def run_it() -> dict:
            engine = Engine(settings, store)
            engine.sources_factory = lambda _s, _store: sources
            run_id = engine.start("nordlys.example", RunOptions(**options))
            await engine.handles[run_id].task
            run = store.get_run(run_id)
            run["events"] = store.events_after(run_id, 0)
            run["_llm"] = engine.handles[run_id].ctx.llm
            return run

        run = asyncio.run(run_it())
        assert run["status"] == "done", run.get("error")
        return run, RunResult.model_validate(run["result"]), run["_llm"]
    return go


# ── tier 0 ───────────────────────────────────────────────────────────────────


def test_a_register_that_covers_the_universe_means_the_paid_seed_search_never_runs(run_ladder):
    padding = [_hit(f"Nedlagd Sajt {i} AB", f"nedlagd-sajt-{i}.example", f"55600{i}-0000", 80) for i in range(1, 11)]
    register = FakeRegister([_hit(*s) for s in SITES] + padding, counts={"2562": 17})
    run, result, _llm = run_ladder(Sources(registers=[register]), {"plan.discovery": PLAN}, n_leads=4)

    costs = {c.seam: c for c in result.costs}
    assert "seed.search" not in costs                                   # the client's metered search was not needed
    assert costs["register.enumerate"].model == "free source" and costs["register.enumerate"].est_eur == 0.0
    assert {l.company.origin for l in result.leads} == {"register"}
    assert {l.company.name for l in result.leads if l.person} >= {"Hallsta Verkstad AB", "Dalarna Mekan AB"}
    assert result.gap_report.termination == "goal_satisfied"
    # a dead website on file is a rejected row with its reason — not a crash, and not a silent drop
    assert any(r.company_name.startswith("Nedlagd Sajt") and r.reason_code == "unresolvable_entity" for r in result.rejected)

    # the seller is told where the universe came from, and how big it really is
    plan = run["plan"]
    assert plan["rungs"][0]["sources"][0].startswith("open company register — " + REGISTER)
    assert "register.enumerate" in plan["rungs"][0]["capabilities"]
    assert "lists 17 active companies" in plan["preview"]["narrative"] and "(25.62)" in plan["preview"]["narrative"]


def test_an_industry_class_the_register_does_not_know_is_dropped_before_it_is_used(run_ladder):
    register = FakeRegister([_hit(*s) for s in SITES], counts={"2562": 7})
    run, _result, _llm = run_ladder(Sources(registers=[register]), {"plan.discovery": PLAN}, n_leads=2)
    assert all(q.industry_codes == ("2562",) for q in register.queries)          # 62.01 never reached the register
    dropped = [e["message"] for e in run["events"] if "match no active company" in e["message"]]
    assert dropped and "62.01" in dropped[0] and "25.62" not in dropped[0]


def test_country_and_head_count_are_decided_by_the_register_not_by_a_model(run_ladder):
    register = FakeRegister([_hit(*s) for s in SITES], counts={"2562": 7})
    _run, result, _llm = run_ladder(Sources(registers=[register]), {"plan.discovery": PLAN}, n_leads=4)
    leads = {l.company.name: l for l in result.leads}

    hallsta = {c.criterion_id: c for c in leads["Hallsta Verkstad AB"].criteria}
    assert hallsta["C-geo"].verdict == "pass" and REGISTER in hallsta["C-geo"].reason
    ev = hallsta["C-geo"].evidence[0]
    assert (ev.source_kind, ev.grounded, ev.url) == ("register", True, "https://register.example/foretag/556123-4567")
    assert hallsta["C-size"].verdict == "pass" and "140 employees" in hallsta["C-size"].reason
    assert leads["Hallsta Verkstad AB"].company.orgnr == "556123-4567"            # the register's, kept

    # size is a soft criterion: outside the band is reported, with its source, and does not reject
    varmland = {c.criterion_id: c for c in leads["Värmland Stål AB"].criteria}
    assert varmland["C-size"].verdict == "fail" and varmland["C-size"].evidence[0].source_kind == "register"


def test_a_short_register_is_topped_up_by_paid_search_for_the_deficit_only(run_ladder):
    register = FakeRegister([_hit(*s) for s in SITES[:3]], counts={"2562": 3})
    _run, result, llm = run_ladder(Sources(registers=[register]), {"plan.discovery": PLAN}, n_leads=4)
    origins = {l.company.origin for l in result.leads}
    assert "register" in origins and origins - {"register"}              # both tiers contributed
    # without the ladder this run spends 4 metered searches (1 probe + 3 wave-1 angles); with a
    # register that is merely short, it buys only as many angles as the shortfall needs
    assert 1 <= next(c for c in result.costs if c.seam == "seed.search").calls < 4
    assert llm._seed_calls < 4


def test_with_paid_search_switched_off_nothing_metered_is_ever_called(run_ladder):
    register = FakeRegister([_hit(*s) for s in SITES[:3]], counts={"2562": 3})
    run, result, llm = run_ladder(Sources(registers=[register], paid_search="never"), {"plan.discovery": PLAN}, n_leads=4)
    assert not {"seed.search", "signals.research", "seed.deep"} & {c.seam for c in result.costs}
    assert llm.search_options_seen == []
    assert any("paid search is switched off" in e["message"] for e in run["events"])
    assert result.leads and result.gap_report.termination != "goal_satisfied"     # short, and says so


# ── tier 1 ───────────────────────────────────────────────────────────────────


def _recent(days: int) -> str:
    return (date.today() - timedelta(days=days)).isoformat()


def _signals_answer(user: str) -> dict:
    if "Hallsta Verkstad AB" not in user.split("PAGES:")[0]:
        return {"signals": [], "person_mentions": []}
    return {"signals": [
        {"type": "expansion", "summary": "Investing 40 MSEK in a new production line in Köping", "date": _recent(20),
         "url": "https://branschnytt.example/hallsta-expansion", "competitor": "",
         "quote": "Hallsta Verkstad investerar 40 miljoner i en ny produktionslinje i Köping."},
        {"type": "funding", "summary": "Raised a large round", "date": _recent(5), "competitor": "",
         "url": "https://never-shown.example/funding", "quote": "Hallsta Verkstad raised 900 MSEK"}],    # a page it was never given
        "person_mentions": [{"name": "Karin Lindqvist-Testperson", "title": "hållbarhetschef", "date": "",
                             "url": "https://branschnytt.example/hallsta-hallbarhet",
                             "quote": "Karin Lindqvist-Testperson, hållbarhetschef på Hallsta Verkstad"}]}


LIST_PICKS = {"candidates": [
    {"name": "Hallsta Verkstad AB", "website": "https://hallsta-verkstad.example/", "why_candidate": "member, manufacturer", "source_url": ""},
    {"name": "Dalarna Mekan AB", "website": "https://dalarna-mekan.example/", "why_candidate": "member, manufacturer", "source_url": ""},
    {"name": "Värmland Stål AB", "website": "https://varmland-stal.example/", "why_candidate": "member, steel", "source_url": ""},
    {"name": "Östgöta Gjuteri AB", "website": "https://ostgota-gjuteri.example/", "why_candidate": "member, foundry", "source_url": ""},
    # the model adds a company the page does not link to — it must never become a candidate
    {"name": "Spökföretaget AB", "website": "https://ghost-ab.example/", "why_candidate": "invented", "source_url": ""}]}

SERP = {
    "medlemsföretag": [WebResult(url="https://teknikforbundet.example/medlemmar", title="Medlemsföretag — Teknikförbundet")],
    "verkstadsföretag": [WebResult(url="https://smaland-plast.example/", title="Småland Plast AB – formsprutning", engines=("mojeek",)),
                         WebResult(url="https://www.allabolag.se/5563456788", title="Småland Plast AB - Allabolag")],
    '"Hallsta Verkstad AB"': [WebResult(url="https://branschnytt.example/hallsta-expansion", published=_recent(20)),
                              WebResult(url="https://branschnytt.example/hallsta-hallbarhet"),
                              WebResult(url="https://branschnytt.example/dalarna-vd")],      # about another company — dropped
}


def test_free_search_mines_a_list_page_and_the_model_cannot_add_a_company_the_page_lacks(run_ladder):
    search = FakeSearch(SERP)
    sources = Sources(web=RunSearch(search), paid_search="never")
    canned = {"plan.discovery": PLAN, "directory.extract": LIST_PICKS, "signals.extract": _signals_answer}
    run, result, llm = run_ladder(sources, canned, n_leads=4)
    blob = json.dumps(run["result"], ensure_ascii=False)
    leads = {l.company.name: l for l in result.leads}

    assert leads["Hallsta Verkstad AB"].company.origin == "directory"
    assert "teknikforbundet.example" in leads["Hallsta Verkstad AB"].company.origin_note
    assert leads["Småland Plast AB"].company.origin == "search"
    assert "ghost-ab.example" not in blob and "Spökföretaget" not in blob
    assert not any("allabolag" in r.domain for r in result.rejected)              # SERP noise is filtered, not reported
    assert not {"seed.search", "signals.research"} & {c.seam for c in result.costs}

    # signals came from the free tier — and were re-fetched and grounded exactly like paid ones
    verified = [s for s in leads["Hallsta Verkstad AB"].signals if s.verified and s.type == "expansion"]
    assert verified and verified[0].evidence[0].url == "https://branschnytt.example/hallsta-expansion"
    assert "never-shown.example" not in blob                                      # a URL the model was never shown
    assert leads["Hallsta Verkstad AB"].person.corroborated is True               # the free tier found the second source

    # the exploration agent searched through OUR tool; the provider's metered search was not attached
    assert llm.agent_calls and all(names == ["fetch_page", "search_web"] and opts is None for names, opts in llm.agent_calls)


def test_a_search_tier_that_is_down_falls_back_to_the_paid_search_without_failing_the_run(run_ladder):
    class Down(FakeSearch):
        async def search(self, query: str, **_kw: Any) -> list[WebResult]:
            from phiuto.apiclient import ApiUnavailable
            raise ApiUnavailable("searxng: HTTP 502", status=502)

    web = RunSearch(Down({}))
    _run, result, _llm = run_ladder(Sources(web=web), {"plan.discovery": PLAN}, n_leads=4)
    assert not web.available and web.failures == 3
    assert {"seed.search", "signals.research"} <= {c.seam for c in result.costs}   # the ladder's last rung carried the run
    assert result.gap_report.termination == "goal_satisfied"


def test_a_free_source_with_a_bug_in_it_costs_a_tier_never_the_run(run_ladder):
    """Not ApiUnavailable — a plain defect, the kind a reshaped API response produces deep inside an
    adapter. The engine promises there is no failed run that returns nothing; a free tier must not
    be the thing that breaks that promise."""
    class BrokenCount(FakeRegister):
        async def count(self, q: RegisterQuery) -> int | None:
            raise AttributeError("'list' object has no attribute 'get'")

    class BrokenEnumerate(FakeRegister):
        async def enumerate(self, q: RegisterQuery) -> RegisterPage:
            raise TypeError("string indices must be integers")

    class BrokenSearch(FakeSearch):
        async def search(self, query: str, **_kw: Any) -> list[WebResult]:
            raise KeyError("results")

    for sources in (Sources(registers=[BrokenCount([_hit(*s) for s in SITES], {"2562": 7})]),
                    Sources(registers=[BrokenEnumerate([], {"2562": 7})], web=RunSearch(BrokenSearch({})))):
        # both kinds of bug run on one store, and each is to find the same companies (include_seen, ADR-0024)
        run, result, _llm = run_ladder(sources, {"plan.discovery": PLAN}, n_leads=4, include_seen=True)
        assert run["status"] == "done" and result.gap_report.termination == "goal_satisfied"
        assert "seed.search" in {c.seam for c in result.costs}                   # the last rung carried it
        assert any(e["kind"] == "warn" and ("skipped" in e["message"] or "falling back" in e["message"])
                   for e in run["events"])                                       # and the seller was told


def test_always_means_the_metered_search_runs_everywhere_it_used_to(run_ladder):
    sources = Sources(web=RunSearch(FakeSearch(SERP)), paid_search="always")
    assert sources.free_search is None and sources.web is not None
    canned = {"plan.discovery": PLAN, "directory.extract": LIST_PICKS, "signals.extract": _signals_answer}
    _run, result, llm = run_ladder(sources, canned, n_leads=4)
    seams = {c.seam for c in result.costs}
    assert {"seed.search", "signals.research"} <= seams and "signals.extract" not in seams
    assert llm.agent_calls and all(names == ["fetch_page"] and opts is not None for names, opts in llm.agent_calls)
    assert "search.pattern" in seams                       # the free tier still added candidates on top


def test_the_front_page_a_list_query_surfaces_is_mined_not_dropped_and_never_a_candidate(run_ladder):
    serp = {"medlemsföretag": [WebResult(url="https://teknikforbundet.example/", title="Teknikförbundet")]}
    picks = {"candidates": [{"name": "Norrland Trä AB", "website": "https://norrland-tra.example/", "why_candidate": "member", "source_url": ""},
                            {"name": "Gotland Glas AB", "website": "https://gotland-glas.example/", "why_candidate": "member", "source_url": ""}]}
    sources = Sources(web=RunSearch(FakeSearch(serp)), paid_search="never")
    _run, result, _llm = run_ladder(sources, {"plan.discovery": PLAN, "directory.extract": picks}, n_leads=2)
    seen = {l.company.domain: l.company.origin for l in result.leads} | {r.domain: "rejected" for r in result.rejected}
    assert {"norrland-tra.example", "gotland-glas.example"} <= set(seen)
    assert "teknikforbundet.example" not in seen           # the association itself is not a lead


def test_a_namesake_at_another_employer_is_not_corroboration(run_ladder, monkeypatch):
    """The paid path hands check_mention whatever pages the model claimed name the person; the page
    must name the EMPLOYER too, or a same-named person elsewhere confirms a role they do not hold."""
    from phiuto.schemas import PersonMentionOut
    original = OfflineLLM.search

    async def search(self, seam, system, user, schema, *, options=None):
        out, hits = await original(self, seam, system, user, schema, options=options)
        if seam == "signals.research" and "hallsta-verkstad.example" in user:
            out.person_mentions.insert(0, PersonMentionOut(
                name="Karin Lindqvist-Testperson", title="hållbarhetschef", date="",
                url="https://branschnytt.example/namne", quote="Karin Lindqvist-Testperson, hållbarhetschef"))
        return out, hits

    monkeypatch.setattr(OfflineLLM, "search", search)
    _run, result, _llm = run_ladder(Sources(), {"plan.discovery": PLAN}, n_leads=4)
    lead = {l.company.name: l for l in result.leads}["Hallsta Verkstad AB"]
    urls = [e.url for e in lead.person.evidence]
    assert "https://branschnytt.example/namne" not in urls                       # names Karin, not Hallsta: refused
    assert "https://branschnytt.example/hallsta-hallbarhet" in urls and lead.person.corroborated


def test_after_an_erasure_a_later_run_does_not_keep_the_pages_that_name_the_person(run_engine, store, settings):
    """The gateway caches a page before anyone can know whose name it carries. The erasure check in
    people.py is the first moment the run knows — so the page is dropped from the cache there, and
    a re-run cannot leave a cached copy of an erased person behind for the next fourteen days."""
    import sqlite3

    def cached_bodies_naming(name: str) -> list[str]:
        con = sqlite3.connect(settings.db_path)
        try:
            return [u for u, body in con.execute("SELECT url, body FROM payloads") if name in (body or "")]
        finally:
            con.close()

    run_engine(n_leads=4)
    assert cached_bodies_naming("Karin Lindqvist-Testperson")                   # the team page is cached, as designed
    assert store.erase_person("Karin Lindqvist-Testperson", "hallsta-verkstad.example") == 1
    assert cached_bodies_naming("Karin Lindqvist-Testperson") == []             # erasure purges the cache
    _run, again = run_engine(n_leads=4, include_seen=True)                      # …and a re-run re-fetches the page
    assert "Karin" not in json.dumps([l.model_dump() for l in again.leads], ensure_ascii=False)
    assert cached_bodies_naming("Karin Lindqvist-Testperson") == []             # …but does not keep it
    assert store.get_payload("https://hallsta-verkstad.example/") is not None    # other pages stay cached


def test_an_internal_error_never_puts_the_exceptions_message_in_the_run_the_ledger_or_the_log(settings, store, monkeypatch, caplog):
    """An exception's text can quote a person (KeyError('Karin …')). The run row is erasable; the
    event ledger and the container log are not — so only the TYPE goes anywhere."""
    import logging

    def boom(*_a, **_k):
        raise KeyError("Karin Lindqvist-Testperson <karin@hallsta-verkstad.example>")

    monkeypatch.setattr("phiuto.engine.rank", boom)

    async def run_it() -> dict:
        engine = Engine(settings, store)
        run_id = engine.start("nordlys.example", RunOptions(n_leads=4))
        await engine.handles[run_id].task
        run = store.get_run(run_id)
        run["events"] = store.events_after(run_id, 0)
        return run

    with caplog.at_level(logging.ERROR, logger="phiuto.engine"):
        run = asyncio.run(run_it())
    assert run["status"] == "failed" and run["error"] == "internal error (KeyError)"
    errors = [e for e in run["events"] if e["kind"] == "error"]
    assert errors and "KeyError" in errors[0]["message"] and "kept" in errors[0]["message"]
    everything = json.dumps(run["events"], ensure_ascii=False) + run["error"] + caplog.text
    assert "Karin" not in everything and "karin@" not in everything
    assert "KeyError" in caplog.text and 'File "' in caplog.text            # the type and the frames: what a fix needs


# ── entity resolution ────────────────────────────────────────────────────────


def _ctx(settings, store, sources: Sources, *, gw=None, canned: dict[str, Any] | None = None) -> Ctx:
    return Ctx(run_id="t", s=settings, store=store, gw=gw or make_gateway(settings, store),
               llm=LadderLLM(settings, 5.0, canned or {"plan.discovery": PLAN}), sources=sources)


def test_a_register_row_with_no_website_is_resolved_only_by_its_number_printed_on_the_site(settings, store):
    # the search returns the WRONG company's site first; only the right one prints this registration number
    search = FakeSearch({"Dalarna Mekan": [WebResult(url="https://nordic-consult.example/om-oss"),
                                           WebResult(url="https://www.allabolag.se/5566789011"),
                                           WebResult(url="https://dalarna-mekan.example/kontakt")],
                         "Ingen Sajt": [WebResult(url="https://nordic-consult.example/")]})
    register = FakeRegister([_hit("Dalarna Mekan AB", "", "556678-9011", 75, site=False),
                             _hit("Ingen Sajt AB", "", "559999-0000", 60, site=False)], counts={"2562": 2})
    sources = Sources(registers=[register], web=RunSearch(search), paid_search="never")

    async def go() -> tuple[list, list[dict]]:
        ctx = _ctx(settings, store, sources)
        store.create_run("t", "nordlys.example", {})
        goal = GoalSpec(statement="Manufacturers in Sweden", n_leads=4, geographies=["Sweden"],
                        persona=[BuyingRole(function="sustainability", titles=["hållbarhetschef"])])
        model = ProductModel(seller_name="Nordlys", seller_domain="nordlys.example",
                             offer=ModelField(value="Sustainability reporting software"),
                             category=ModelField(value="Software"), icp=Icp(sectors=["Manufacturing"], size_min=50, size_max=500))
        disc = Discovery(ctx, goal, model, {"nordlys.example"}, [])
        await disc.prepare()
        found = await disc.wave(1, [], need=5)
        await ctx.gw.aclose()
        return found, store.events_after("t", 0)

    found, events = asyncio.run(go())
    assert [(c.name, c.domain, c.origin) for c in found] == [("Dalarna Mekan AB", "dalarna-mekan.example", "register")]
    assert "confirmed by the registration number" in found[0].origin_note and found[0].orgnr == "556678-9011"
    assert any("1 more have no website on file" in e["message"] for e in events)


@pytest.mark.parametrize("filed", ["https://www.facebook.com/dalarnamekan", "https://www.xing.com/pages/dalarna-mekan"])
def test_a_register_row_that_files_a_social_page_as_its_website_is_looked_up_like_one_with_none(settings, store, filed):
    """Small companies file their Facebook page. It is no website, but the company may well have one: it was turned away as
    "an aggregator or social host" without a look."""
    search = FakeSearch({"Dalarna Mekan": [WebResult(url="https://dalarna-mekan.example/kontakt")]})
    row = dataclasses.replace(_hit("Dalarna Mekan AB", "", "556678-9011", 75, site=False), website=filed)
    sources = Sources(registers=[FakeRegister([row], counts={"2562": 1})], web=RunSearch(search), paid_search="never")

    async def go() -> tuple[list, list]:
        ctx = _ctx(settings, store, sources)
        store.create_run("t", "nordlys.example", {})
        goal = GoalSpec(statement="Manufacturers in Sweden", n_leads=1, geographies=["Sweden"],
                        persona=[BuyingRole(function="sustainability", titles=["hållbarhetschef"])])
        model = ProductModel(seller_name="Nordlys", seller_domain="nordlys.example",
                             offer=ModelField(value="Sustainability reporting software"),
                             category=ModelField(value="Software"), icp=Icp(sectors=["Manufacturing"], size_min=50, size_max=500))
        rejected: list = []
        disc = Discovery(ctx, goal, model, {"nordlys.example"}, rejected)
        await disc.prepare()
        found = await disc.wave(1, [], need=1)
        await ctx.gw.aclose()
        return found, rejected

    found, rejected = asyncio.run(go())
    assert [(c.name, c.domain) for c in found] == [("Dalarna Mekan AB", "dalarna-mekan.example")] and not rejected


def test_a_right_site_ranked_third_by_the_search_is_still_opened_and_confirmed(settings, store):
    # two sites that load but print another company's number come first; the third prints this row's number. Reading only
    # the first two (the old limit) left a row unresolved when its own site ranked third.
    search = FakeSearch({"Dalarna Mekan": [WebResult(url="https://nordic-consult.example/"),
                                           WebResult(url="https://hallsta-verkstad.example/"),
                                           WebResult(url="https://dalarna-mekan.example/kontakt")]})
    register = FakeRegister([_hit("Dalarna Mekan AB", "", "556678-9011", 75, site=False)], counts={"2562": 1})
    sources = Sources(registers=[register], web=RunSearch(search), paid_search="never")

    async def go() -> list:
        ctx = _ctx(settings, store, sources)
        store.create_run("t", "nordlys.example", {})
        goal = GoalSpec(statement="Manufacturers in Sweden", n_leads=4, geographies=["Sweden"],
                        persona=[BuyingRole(function="sustainability", titles=["hållbarhetschef"])])
        model = ProductModel(seller_name="Nordlys", seller_domain="nordlys.example",
                             offer=ModelField(value="Sustainability reporting software"),
                             category=ModelField(value="Software"), icp=Icp(sectors=["Manufacturing"], size_min=50, size_max=500))
        disc = Discovery(ctx, goal, model, {"nordlys.example"}, [])
        await disc.prepare()
        found = await disc.wave(1, [], need=5)
        await ctx.gw.aclose()
        return found

    found = asyncio.run(go())
    assert [(c.name, c.domain) for c in found] == [("Dalarna Mekan AB", "dalarna-mekan.example")]


def test_rows_the_look_up_allowance_starved_are_met_first_by_the_next_wave_not_lost(settings, store, monkeypatch):
    monkeypatch.setattr("phiuto.discover._RESOLVE_PER_WAVE", 2)
    rows = [("Dalarna Mekan AB", "dalarna-mekan.example", "556678-9011"), ("Hallsta Verkstad AB", "hallsta-verkstad.example", "556123-4567"),
            ("Östgöta Gjuteri AB", "ostgota-gjuteri.example", "556234-5677"), ("Småland Plast AB", "smaland-plast.example", "556345-6788")]
    search = FakeSearch({name.split()[0]: [WebResult(url=f"https://{domain}/")] for name, domain, _o in rows})
    register = FakeRegister([_hit(name, "", orgnr, 80, site=False) for name, _d, orgnr in rows], counts={"2562": 4})
    sources = Sources(registers=[register], web=RunSearch(search), paid_search="never")

    async def go() -> tuple[list[str], list[str], list[dict]]:
        ctx = _ctx(settings, store, sources)
        store.create_run("t", "nordlys.example", {})
        goal = GoalSpec(statement="Manufacturers in Sweden", n_leads=4, geographies=["Sweden"],
                        persona=[BuyingRole(function="sustainability", titles=["hållbarhetschef"])])
        model = ProductModel(seller_name="Nordlys", seller_domain="nordlys.example",
                             offer=ModelField(value="Sustainability reporting software"), category=ModelField(value="Software"))
        disc = Discovery(ctx, goal, model, {"nordlys.example"}, [])
        await disc.prepare()
        first = [c.name for c in await disc.wave(1, [], need=10)]
        second = [c.name for c in await disc.wave(2, [], need=10)]
        await ctx.gw.aclose()
        return first, second, store.events_after("t", 0)

    first, second, events = asyncio.run(go())
    assert first == ["Dalarna Mekan AB", "Hallsta Verkstad AB"]                   # the allowance: two look-ups
    assert second == ["Östgöta Gjuteri AB", "Småland Plast AB"]                   # the other two, next wave — not dropped
    assert len(register.queries) == 2                                             # page 0, then the empty page 1: nothing re-read
    assert not any("could not be resolved" in e["message"] for e in events)       # postponed is not "unresolvable"


def test_the_playbooks_recipes_reach_the_free_tier_ahead_of_the_plans_own_queries(settings, store):
    """docs/adr/0011 §9: the seller approved these recipes. With a register that fills the wave, the
    paid rung never runs — so a recipe must enter the FREE tier: its list page mined, its query run."""
    search = FakeSearch({"verkstadsföretag": [WebResult(url="https://smaland-plast.example/", title="Småland Plast AB")]})
    sources = Sources(web=RunSearch(search), paid_search="never")

    async def go() -> tuple[list, list, list[str], list[str]]:
        ctx = _ctx(settings, store, sources)
        ctx.llm.canned["directory.extract"] = LIST_PICKS
        store.create_run("t", "nordlys.example", {})
        goal = GoalSpec(statement="p", n_leads=4, geographies=["Sweden"], persona=[BuyingRole(function="sustainability")])
        model = ProductModel(seller_name="Nordlys", seller_domain="nordlys.example", offer=ModelField(value="x"),
                             category=ModelField(value="Software"))
        disc = Discovery(ctx, goal, model, {"nordlys.example"}, [])
        assert disc.plan is None                                     # no preparation call was made at all
        disc.add_queries([("branschförening medlemmar", "list"), ("  branschförening   medlemmar ", "list"),
                          ("verkstadsföretag", "companies"), ("", "list"), ("x", "nonsense-kind")])
        queued = [(q.query, q.kind) for q in disc.plan.queries]
        mined_first = await disc.mine_many(["https://teknikforbundet.example/medlemmar", "https://teknikforbundet.example/medlemmar", ""])
        mined_again = await disc.mine_many(["https://teknikforbundet.example/medlemmar"])
        searched = await disc.wave(1, [], need=10)
        await ctx.gw.aclose()
        return mined_first, mined_again, queued, [c.domain for c in searched]

    mined, again, queued, searched = asyncio.run(go())
    assert queued == [("branschförening medlemmar", "list"), ("verkstadsföretag", "companies"), ("x", "companies")]
    assert {c.domain for c in mined} == {"hallsta-verkstad.example", "dalarna-mekan.example", "varmland-stal.example", "ostgota-gjuteri.example"}
    assert all(c.origin == "directory" and c.origin_note.startswith("On a list page the playbook verified") for c in mined)
    assert not any(c.domain == "ghost-ab.example" for c in mined)      # the page does not link to it: refused, as always
    assert again == []                                                 # never mined twice
    assert search.queries[:2] == ["branschförening medlemmar", "verkstadsföretag"]   # the recipes ran first
    assert "smaland-plast.example" in searched


def test_regions_open_every_national_register_they_contain():
    assert target_countries(["Nordics"]) == ["SE", "NO", "DK", "FI", "IS"]
    assert target_countries(["Norway", "norge", "DACH"]) == ["NO", "DE", "AT", "CH"]
    assert target_countries(["Atlantis"]) == []


# ── what the seller is told, and what one lead is ────────────────────────────


class FakeFallback(FakeRegister):
    """The global rung, in Wikidata's shape: no country of its own, and no total to quote."""

    code, name, licence = "fallback", "Wikidata (fixture)", "CC0"
    countries: frozenset[str] = frozenset()
    filters_size = False

    async def count(self, q: RegisterQuery) -> int | None:
        return None


def _goal_and_model(geographies: list[str]) -> tuple[GoalSpec, ProductModel]:
    goal = GoalSpec(statement="Manufacturers", n_leads=4, geographies=geographies,
                    persona=[BuyingRole(function="sustainability", titles=["hållbarhetschef"])])
    model = ProductModel(seller_name="Nordlys", seller_domain="nordlys.example",
                         offer=ModelField(value="Sustainability reporting software"),
                         category=ModelField(value="Software"), icp=Icp(sectors=["Manufacturing"]))
    return goal, model


def _gateway_with_redirects(settings, store, moved: dict[str, str]):
    """The fixture web plus a permanent redirect from one host to another — the one shape a folder
    of HTML files cannot express, and the shape of a company reachable at a second domain."""
    from phiuto.engine import FIXTURE_WEB
    from phiuto.gateway import Gateway, fixture_transport

    fixtures = fixture_transport(FIXTURE_WEB)

    def handler(request: httpx.Request) -> httpx.Response:
        target = moved.get(request.url.host or "")
        if target:
            return httpx.Response(301, headers={"location": f"https://{target}{request.url.path}"})
        return fixtures.handler(request)

    return Gateway(settings, store, transport=httpx.MockTransport(handler), trust_transport=True)


def test_a_region_only_partly_covered_by_registers_makes_the_claim_country_by_country(settings, store):
    """"The whole universe" is only ever true of the countries a register actually reaches. The
    Nordics expand to five and three of them have a credential-free register; the total was
    presented as complete anyway, and the Wikidata caveat was printed only when there was no
    national register at all — so the countries missing from the total went unmentioned."""
    register = FakeRegister([_hit(*s) for s in SITES], counts={"2562": 17})
    sources = Sources(registers=[register, FakeFallback([], {})], paid_search="never")

    async def go() -> tuple[str, list[str]]:
        ctx = _ctx(settings, store, sources)
        store.create_run("t", "nordlys.example", {})
        goal, model = _goal_and_model(["Nordics"])
        disc = Discovery(ctx, goal, model, {"nordlys.example"}, [])
        await disc.prepare()
        await ctx.gw.aclose()
        return disc.universe_note(), disc.describe_sources()

    note, shown = asyncio.run(go())
    assert "lists 17 active companies" in note and "(25.62)" in note
    assert "the whole universe in SE" in note                     # named, not "the whole universe" flat
    for iso in ("NO", "DK", "FI", "IS"):
        assert iso in note                                        # every country missing from the total
    caveat = next(line for line in shown if line.startswith("Wikidata"))
    assert "NO, DK, FI and IS" in caveat


def test_website_resolution_leaves_the_free_searches_signal_research_needs(settings, store):
    """Sources.web is ONE budget shared by website resolution, per-company signal research and the
    exploration agent. Sweden's register holds no website at all, so resolution will spend every
    query in it if it is allowed to — and research then finds the free tier closed and falls
    through to the metered search on the client's key, once per company, in silence."""
    rows = [(f"Okänt Bolag {i} AB", f"5560{i:02d}-0000") for i in range(1, 21)]
    web = RunSearch(FakeSearch({}), cap=10)          # nothing resolves: each row costs one free query
    register = FakeRegister([_hit(name, "", orgnr, None, site=False) for name, orgnr in rows],
                            counts={"2562": 20})
    sources = Sources(registers=[register], web=web, paid_search="never")

    async def go() -> list[dict]:
        ctx = _ctx(settings, store, sources, canned={"plan.discovery": {**PLAN, "queries": []}})
        store.create_run("t", "nordlys.example", {})
        goal, model = _goal_and_model(["Sweden"])
        disc = Discovery(ctx, goal, model, {"nordlys.example"}, [])
        await disc.prepare()
        await disc.wave(1, [], need=20)
        await ctx.gw.aclose()
        return store.events_after("t", 0)

    events = asyncio.run(go())
    assert web.used == 5                             # half the cap, and not one query more
    assert sources.free_search is not None           # …so per-company research still has a free tier
    assert any(e["kind"] == "warn" and "signal research" in e["message"] for e in events)


def test_a_company_reachable_at_two_domains_is_one_lead_not_two(settings, store):
    """One country is enumerated by its national register AND by the global fallback, and the two
    hold different domains for the same company. Keyed on the domain each filed, it is delivered
    twice; keyed on the host the gateway lands on, the second is the same lead."""
    national = FakeRegister([_hit("Dalarna Mekan AB", "dalarna-mekan.example", "556678-9011", 75)],
                            counts={"2562": 1})
    fallback = FakeFallback([_hit("Dalarna Mekan", "dalarnamekan.example", "Q4711", 75)], {})
    sources = Sources(registers=[national, fallback], paid_search="never")

    async def go() -> tuple[list[tuple[str, str]], list]:
        rejected: list = []
        ctx = _ctx(settings, store, sources,
                   gw=_gateway_with_redirects(settings, store, {"dalarnamekan.example": "dalarna-mekan.example"}))
        store.create_run("t", "nordlys.example", {})
        goal, model = _goal_and_model(["Sweden"])
        disc = Discovery(ctx, goal, model, {"nordlys.example"}, rejected)
        await disc.prepare()
        found = await disc.wave(1, [], need=5)
        await ctx.gw.aclose()
        return [(c.name, c.domain) for c in found], rejected

    found, rejected = asyncio.run(go())
    assert found == [("Dalarna Mekan AB", "dalarna-mekan.example")]
    assert rejected == []           # the same company twice is a duplicate, not something to report


def test_two_companies_on_one_shared_host_do_not_collapse_into_one_in_silence(settings, store):
    """A group site, a shared brand site, or a wrong resolution: two organisation numbers, one
    website. The second row was dropped because the domain was already known — no lead, no
    rejection, no trace — and merging them would write a lead about one company from another
    company's site."""
    register = FakeRegister([_hit("Hallsta Verkstad AB", "hallsta-verkstad.example", "556123-4567", 140),
                             _hit("Hallsta Industri AB", "hallsta-verkstad.example", "556999-1111", 60)],
                            counts={"2562": 2})
    sources = Sources(registers=[register], paid_search="never")

    async def go() -> tuple[list[str], list]:
        rejected: list = []
        ctx = _ctx(settings, store, sources)
        store.create_run("t", "nordlys.example", {})
        goal, model = _goal_and_model(["Sweden"])
        disc = Discovery(ctx, goal, model, {"nordlys.example"}, rejected)
        await disc.prepare()
        found = await disc.wave(1, [], need=5)
        await ctx.gw.aclose()
        return [c.name for c in found], rejected

    found, rejected = asyncio.run(go())
    assert found == ["Hallsta Verkstad AB"]
    assert len(rejected) == 1
    collision = rejected[0]
    assert collision.company_name == "Hallsta Industri AB" and collision.reason_code == "duplicate"
    assert collision.domain == "hallsta-verkstad.example"
    assert "556999-1111" in collision.reason and "556123-4567" in collision.reason


# ── what an open register's own answers can do to the tier ───────────────────


def _open_data(handler):
    from phiuto.apiclient import ApiClient
    from phiuto.registers import REGISTER_HOSTS
    return ApiClient(REGISTER_HOSTS, user_agent="phiuto-test", min_interval_s=0.0, transport=httpx.MockTransport(handler))


@pytest.mark.parametrize("body", [b'{"_embedded": {"enheter": []}, "page": {"totalElements": 1e400}}',
                                  b"[" * 100_000 + b"]" * 100_000], ids=["total-1e400", "nested-100k"])
def test_an_answer_that_overflows_or_nests_too_deep_costs_its_register_and_no_other(settings, store, body):
    """int(1e400) is an OverflowError and a body nested past the parser a RecursionError: neither was a shape error, so
    both escaped every ``except ApiUnavailable`` and prepare's last-resort handler dropped EVERY register of the run."""
    from phiuto.registers import Brreg
    brreg = Brreg(_open_data(lambda request: httpx.Response(200, content=body)), None)
    sources = Sources(registers=[FakeRegister([_hit(*s) for s in SITES], counts={"2562": 7}), brreg], paid_search="never")

    async def go() -> tuple[Discovery, list]:
        ctx = _ctx(settings, store, sources)
        store.create_run("t", "nordlys.example", {})
        goal, model = _goal_and_model(["Sweden", "Norway"])
        disc = Discovery(ctx, goal, model, {"nordlys.example"}, [])
        await disc.prepare()
        found = await disc.wave(1, [], need=4)
        await ctx.gw.aclose()
        return disc, found

    disc, found = asyncio.run(go())
    assert [(country, reg.code) for country, reg in disc.registers] == [("SE", "fixture")] and disc.codes == ["2562"]
    assert len(found) == 4


def _brreg(heads: list[int]):
    """Brønnøysund's search API over limited companies with these head-counts, in class 25.62 only: filtered by the band
    it is SENT and sorted by head-count, as the live one is — so a bound the adapter widened shows. Also returns the pages
    of companies it was asked for (a count asks for a page of one)."""
    from phiuto.registers import Brreg
    pages: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        p = request.url.params
        if "25.62" not in p.get("naeringskode", ""):
            return httpx.Response(200, json={"_embedded": {"enheter": []}, "page": {"totalElements": 0}})
        lo, hi = int(p.get("fraAntallAnsatte", 0)), int(p.get("tilAntallAnsatte", 10**9))
        firms = sorted(((n, i) for i, n in enumerate(heads) if lo <= n <= hi), key=lambda firm: -firm[0])
        size, page = int(p["size"]), int(p["page"])
        if size > 1:
            pages.append(page)
        return httpx.Response(200, json={"page": {"totalElements": len(firms)}, "_embedded": {"enheter": [
            {"organisasjonsnummer": f"9{i:08d}", "navn": f"Firma {i} AS", "hjemmeside": f"www.firma{i}.example",
             "antallAnsatte": n, "harRegistrertAntallAnsatte": True, "organisasjonsform": {"kode": "AS"},
             "naeringskode1": {"beskrivelse": "Bearbeiding av metaller"}, "forretningsadresse": {"poststed": "BERGEN"}}
            for n, i in firms[page * size:(page + 1) * size]]}})

    return Brreg(_open_data(handler), None), pages


def _in(geographies: list[str], size_min: int | None = None, size_max: int | None = None) -> tuple[GoalSpec, ProductModel]:
    goal = GoalSpec(statement="Machining firms", n_leads=10, geographies=geographies,
                    persona=[BuyingRole(function="operations", titles=["daglig leder"])])
    model = ProductModel(seller_name="Nordlys", seller_domain="nordlys.example", offer=ModelField(value="x"),
                         category=ModelField(value="Software"),
                         icp=Icp(sectors=["Manufacturing"], size_min=size_min, size_max=size_max))
    return goal, model


def _waves(settings, store, registers: list, goal: GoalSpec, model: ProductModel, waves: int,
           on_wave=lambda: None) -> tuple[Discovery, list[list]]:
    async def go() -> tuple[Discovery, list[list]]:
        ctx = _ctx(settings, store, Sources(registers=registers, paid_search="never"))
        if store.get_run("t") is None:                  # one test may set up several registers in turn
            store.create_run("t", "nordlys.example", {})
        disc = Discovery(ctx, goal, model, {"nordlys.example"}, [])
        await disc.prepare()
        found = []
        for wave in range(1, waves + 1):
            on_wave()
            found.append(await disc.wave(wave, [], need=10))
        await ctx.gw.aclose()
        return disc, found
    return asyncio.run(go())


# one register, r2 of the 2026-10-06 intake review: sorted by head-count, the first 120 rows are four-person firms
_HEADS = [4] * 120 + [3] * 30 + [2] * 30 + [1] * 200


def test_a_band_brreg_is_asked_only_widened_is_never_quoted_as_that_band_s_universe(settings, store):
    """Brreg refuses a band that narrows to 1-4 people, so 2-3 is ASKED as 1-4 and the exact band applied to the rows.
    The count was sent the widened band too, and the plan quoted its 380 as the 60 companies of 2-3 employees — "the
    whole universe in NO, not a sample". A count that cannot be exact is no count; the class is still searched."""
    widened, _pages = _brreg(_HEADS)
    disc, _found = _waves(settings, store, [widened], *_in(["Norway"], 2, 3), waves=0)
    assert disc.universe_note() == "" and disc.register_total is None and disc.codes == ["2562"]
    exact, _pages = _brreg(_HEADS + [12] * 7)                       # 5-50 is a band Brreg filters exactly
    disc, _found = _waves(settings, store, [exact], *_in(["Norway"], 5, 50), waves=0)
    assert "lists 7 active companies" in disc.universe_note() and "with 5–50 employees" in disc.universe_note()
    # two countries, one total missing: Sweden's 17 must not be quoted as the whole universe in SE AND NO
    widened, _pages = _brreg(_HEADS)
    sweden = FakeRegister([_hit(*s) for s in SITES], counts={"2562": 17})
    disc, _found = _waves(settings, store, [sweden, widened], *_in(["Sweden", "Norway"], 2, 3), waves=0)
    assert disc.universe_note() == "" and disc.codes == ["2562"]


def test_a_band_is_claimed_only_where_every_register_of_the_total_counted_it(settings, store):
    """Sweden's file holds no head-count and PRH none either: their totals are of every size, and PRH's holds companies
    that are dissolved too. The plan claimed "active companies with 50–200 employees" for the sum of all of them."""
    class Unsized(FakeRegister):
        code, name, countries = "unsized", "Unsized Register (fixture)", frozenset({"FI"})
        filters_size, counts_dissolved = False, True

    registers = [FakeRegister([], counts={"2562": 17}), Unsized([], counts={"2562": 900})]
    disc, _found = _waves(settings, store, registers, *_in(["Sweden", "Finland"], 50, 200), waves=0)
    note, sources = disc.universe_note(), " ".join(disc.describe_sources())
    assert "lists 917 registered companies" in note and "In FI companies of every size are counted." in note
    assert "50–200" not in note and "size band" not in sources
    assert "(companies in FI are listed at every size)" in sources


def test_a_band_whose_lowest_is_above_its_highest_reaches_no_register(settings, store):
    """Saved with a run before the engine refused it: the goal has no size criterion, and a register asked for 500 to 50
    employees answers with nobody."""
    register = FakeRegister([], counts={"2562": 17})
    disc, _found = _waves(settings, store, [register], *_in(["Sweden"], 500, 50), waves=1)
    assert register.queries and {(q.size_min, q.size_max) for q in register.queries} == {(None, None)}
    assert "500" not in disc.universe_note() and "size band" not in " ".join(disc.describe_sources())


def test_a_page_the_band_empties_does_not_end_the_wave_while_its_allowance_lasts(settings, store):
    """A page every row of which the exact band drops says ``more``: the wave stopped there anyway — one page read where
    it may read three — and handed its shortfall to search."""
    brreg, pages = _brreg(_HEADS)
    _disc, found = _waves(settings, store, [brreg], *_in(["Norway"], None, 3), waves=1)
    assert pages == [0, 1, 2] and len(found[0]) == 10            # pages 0 and 1 are four-person firms; 2 has the rest


def test_a_register_whose_every_page_the_band_empties_is_read_three_pages_a_wave_and_still_ends(settings, store):
    brreg, pages = _brreg([4] * 400)
    starts: list[int] = []
    disc, found = _waves(settings, store, [brreg], *_in(["Norway"], None, 3), waves=4,
                         on_wave=lambda: starts.append(len(pages)))
    ends = [*starts[1:], len(pages)]
    assert [pages[a:b] for a, b in zip(starts, ends)] == [[0, 1, 2], [3, 4, 5], [6, 7, 8], []]   # 8: past the last row
    assert not any(found) and ("NO", "brreg") in disc._exhausted


def test_a_finnish_page_of_dissolved_companies_does_not_end_finland_for_the_run(settings, store):
    """r6 of the 2026-10-06 intake review: the ``more`` rule was Brreg's alone. PRH's filters (dissolved, not on the
    trade register, not an Oy) emptied page 1, and Finland was marked spent for the run with 200 companies to go."""
    from phiuto.registers import Prh
    from tests.test_registers import _prh_company
    asked: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.params.get("mainBusinessLine") != "2562":
            return httpx.Response(200, json={"totalResults": 0, "companies": []})
        page = int(request.url.params["page"])
        asked.append(page)
        return httpx.Response(200, json={"totalResults": 300, "companies": [
            _prh_company(f"{1000000 + 100 * page + i}-{i % 10}", f"Yritys {page} {i} Oy", site=f"www.yritys{page}x{i}.example",
                         dissolved=page == 1) for i in range(100 if page <= 3 else 0)]})

    prh = Prh(_open_data(handler), None)
    disc, found = _waves(settings, store, [prh], *_in(["Finland"]), waves=2)
    assert ("FI", "prh") not in disc._exhausted and 2 in asked and sum(len(f) for f in found) >= 10



# ── what the registers cannot answer is asked of a search ────────────────────


def _unfit_rows(count: int) -> list[RegisterHit]:
    return [_hit(f"Nedlagd Sajt {i} AB", f"nedlagd-sajt-{i}.example", f"5561{i:06d}", 80) for i in range(count)]


def test_a_register_full_of_rows_that_do_not_fit_does_not_end_the_run_before_a_search(run_ladder):
    register = FakeRegister(_unfit_rows(300), counts={"2562": 300})
    _run, result, _llm = run_ladder(Sources(registers=[register]), {"plan.discovery": PLAN}, n_leads=4)
    assert "seed.search" in {c.seam for c in result.costs}


def test_an_angle_the_shortfall_did_not_reach_is_offered_to_the_next_wave(run_ladder, monkeypatch):
    waves: list[tuple[list[str], set[str]]] = []        # (what a wave was offered, what had been sent by its end)
    real = Discovery.wave

    async def spy(self, wave, angles, need, **kw):
        out = await real(self, wave, angles, need, **kw)
        sent = {user.split("SEARCH ANGLE FOR THIS CALL: ")[-1].strip()
                for seam, user in self.ctx.llm.received if seam == "seed.search"}
        waves.append((list(angles), sent))
        return out

    monkeypatch.setattr(Discovery, "wave", spy)
    register = FakeRegister(_unfit_rows(300), counts={"2562": 300})
    run_ladder(Sources(registers=[register]), {"plan.discovery": PLAN}, n_leads=8)

    searched = waves[1:]                                 # the probe is offered one angle and no more
    assert len(searched) > 1 and any(set(offered) - sent for offered, sent in searched[:-1])
    for (offered, sent), (after, _sent) in zip(searched, searched[1:]):
        assert [a for a in offered if a not in sent and a not in after] == []


@pytest.mark.parametrize(("paid", "count"), [("never", 2), ("fallback", 40)])
def test_every_target_the_seller_named_is_looked_up_or_listed_with_the_reason(run_ladder, paid, count):
    names = [f"Zylqo Target {i:02d} AB" for i in range(count)]
    _run, result, llm = run_ladder(Sources(web=RunSearch(FakeSearch({})), paid_search=paid),
                                   {"plan.discovery": PLAN}, n_leads=3, target_list=names)
    listed = [r.company_name for r in result.rejected if r.stage == "seed" and r.company_name.startswith("Zylqo")]
    assert sorted(listed) == names
    asked = " ".join(user for seam, user in llm.received if seam == "seed.search")
    assert all((name in asked) == (paid == "fallback") for name in names)


def test_a_named_target_the_free_search_never_answered_for_is_not_said_to_have_no_website(run_ladder):
    class _Down(FakeSearch):
        async def search(self, query: str, **_kw: Any) -> list[WebResult]:
            raise RuntimeError("down")

    names = [f"Zylqo Target {i:02d} AB" for i in range(5)]     # more than the circuit lets through
    _run, result, _llm = run_ladder(Sources(web=RunSearch(_Down({})), paid_search="never"), {"plan.discovery": PLAN},
                                    n_leads=3, target_list=names)
    rows = [r for r in result.rejected if r.company_name.startswith("Zylqo")]
    assert sorted(r.company_name for r in rows) == names
    assert {(r.reason_code, r.stage) for r in rows} == {("not_attempted", "seed")}
    assert all("was not looked up" in r.reason and "No website" not in r.reason for r in rows)


def test_a_named_target_there_was_no_search_left_for_is_not_said_to_have_no_website(run_ladder):
    names = [f"Zylqo Target {i:02d} AB" for i in range(6)]
    search = FakeSearch({})
    _run, result, _llm = run_ladder(Sources(web=RunSearch(search, cap=8), paid_search="never"), {"plan.discovery": PLAN},
                                    n_leads=3, target_list=names)
    ruled = {r.company_name: r.reason_code for r in result.rejected if r.company_name.startswith("Zylqo")}
    asked = [name for name in names if name in search.queries]
    assert 0 < len(asked) < len(names)
    assert ruled == {name: "unresolvable_entity" if name in asked else "not_attempted" for name in names}


def test_a_named_target_whose_look_up_broke_is_not_said_to_have_no_website(run_ladder, monkeypatch):
    async def broken(self, name: str, *_args: Any) -> None:
        raise ValueError("a defect in one look-up")

    monkeypatch.setattr(Discovery, "_site_of", broken)
    _run, result, _llm = run_ladder(Sources(web=RunSearch(FakeSearch({})), paid_search="never"), {"plan.discovery": PLAN},
                                    n_leads=3, target_list=["Zylqo Target AB"])
    [row] = [r for r in result.rejected if r.company_name == "Zylqo Target AB"]
    assert (row.reason_code, row.stage) == ("not_attempted", "seed")


def test_a_named_target_is_found_by_its_name_without_any_paid_search(run_ladder):
    search = FakeSearch({"Hallsta": [WebResult(url="https://hallsta-verkstad.example/", title="Hallsta Verkstad")]})
    _run, result, _llm = run_ladder(Sources(web=RunSearch(search), paid_search="never"), {"plan.discovery": PLAN},
                                    n_leads=3, target_list=["Hallsta Verkstad AB"])
    assert [(x.company.domain, x.company.origin) for x in result.leads] == [("hallsta-verkstad.example", "seller_list")]


def test_looking_up_a_long_list_of_names_leaves_money_to_read_what_is_found(run_ladder):
    names = [f"Zylqo Target {i:03d} AB" for i in range(200)]
    _run, result, llm = run_ladder(Sources(web=RunSearch(FakeSearch({})), paid_search="fallback"),
                                   {"plan.discovery": PLAN}, n_leads=3, target_list=names, budget_eur=0.4)
    listed = [r for r in result.rejected if r.company_name.startswith("Zylqo")]
    assert len(listed) == 200 and {r.stage for r in listed} == {"seed", "budget"}
    assert result.gap_report.termination != "budget_ceiling"
