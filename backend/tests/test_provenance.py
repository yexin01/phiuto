"""The provenance record (plan workstream D, part 1): every search Phiuto issued, every result it got back and every
page it fetched, with the outcome — the ``sources`` table, the three seams that fill it (the gateway's fetch, the free
search, the provider's paid search), the aggregate ``fetch``/``search`` ledger kinds, retention and erasure; plus the
runtime limits on the fetch path (Ruling 38, REVISION 5), the engine's once-only teardown and the registrable-domain
parse. No network and no key: fixture web, MockTransport, OfflineLLM and a fake HTTP layer under the real SDK."""

from __future__ import annotations

import asyncio
import dataclasses
import json
import logging
import sqlite3
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from phiuto import engine as engine_module
from phiuto.config import Settings
from phiuto.context import Ctx, lane, person_scope_on
from phiuto.engine import FIXTURE_WEB, Engine
from phiuto.gateway import Gateway, fixture_transport
from phiuto.llm import LLMUnavailable, OpenAILLM, SearchHit, SearchOptions, ToolSpec
from phiuto.models import RunOptions, registrable_domain
from phiuto.offline import OfflineLLM
from phiuto.schemas import CandidatesOut, PersonMentionsOut
from phiuto.scraping import Fetched
from phiuto.sources import Sources
from phiuto.store import Store
from phiuto.websearch import RunSearch, WebResult
from tests.conftest import canary_key

RUN = "r1"


def _ctx(settings: Settings, store: Store, *, gw: Gateway | None = None, **over: Any) -> Ctx:
    s = dataclasses.replace(settings, **over)
    return Ctx(run_id=RUN, s=s, store=store, gw=gw or Gateway(s, store, trust_transport=True), llm=OfflineLLM(s, 1.0))


def _rows(store: Store, run_id: str = RUN, **kw: Any) -> list[dict[str, Any]]:
    return store.sources_after(run_id, 0, limit=500, **kw)


def _events(store: Store, run_id: str = RUN) -> list[dict[str, Any]]:
    return store.events_after(run_id, 0)


# ── 1. the table ──────────────────────────────────────────────────────────────


def test_rows_come_back_in_order_by_lane_and_within_the_limits(store):
    first = store.add_source(RUN, "query", lane="web_search", engine="searxng", tier="free", query="svetsverkstäder")
    second = store.add_source(RUN, "hit", lane="web_search", engine="searxng", tier="free",
                              url="https://hallsta-verkstad.example/", title="Hallsta Verkstad", snippet="Svetsning")
    third = store.add_source(RUN, "fetch", lane="website", url="https://hallsta-verkstad.example/", outcome="ok",
                             tier="http", bytes=1234, meta={"final_url": "https://hallsta-verkstad.example/"})
    store.add_source("other", "fetch", lane="website", url="https://elsewhere.example/", outcome="ok")
    assert (first, second, third) == (1, 2, 3)                      # a seq per run, like the ledger's
    rows = _rows(store)
    assert [r["seq"] for r in rows] == [1, 2, 3] and [r["kind"] for r in rows] == ["query", "hit", "fetch"]
    assert rows[2] == {**rows[2], "lane": "website", "tier": "http", "outcome": "ok", "bytes": 1234,
                       "meta": {"final_url": "https://hallsta-verkstad.example/"}}
    assert set(rows[0]) == {"seq", "ts", "kind", "lane", "engine", "tier", "query", "url", "title", "snippet",
                            "outcome", "bytes", "meta"}
    assert [r["seq"] for r in store.sources_after(RUN, 1)] == [2, 3]
    assert [r["kind"] for r in _rows(store, lane="website")] == ["fetch"]
    for n in range(10):
        store.add_source(RUN, "hit", lane="news", url=f"https://news.example/{n}")
    assert len(store.sources_after(RUN, 0, limit=0)) == 1           # clamped to 1..500
    assert len(store.sources_after(RUN, 0, limit=10_000)) == 13
    assert store.source_counts(RUN) == {"web_search": {"query": 1, "hit": 1}, "website": {"fetch": 1}, "news": {"hit": 10}}


@pytest.mark.parametrize("kind, lane_name", [("query", "nowhere"), ("peek", "website"), ("fetch", "")])
def test_an_unknown_kind_or_lane_is_refused_never_stored(store, kind, lane_name):
    with pytest.raises(ValueError):
        store.add_source(RUN, kind, lane=lane_name)
    assert _rows(store) == []


def test_every_value_is_scrubbed_capped_and_meta_is_plain_json(store):
    key = canary_key()
    store.add_source(RUN, "hit", lane="web_search", url="https://x.example/" + "p" * 3000, title=f"T {key} " + "t" * 400,
                     snippet="s" * 900, query="q" * 400, engine=f"e {key}", meta={"published": f"2026 {key}"})
    (row,) = _rows(store)
    assert key not in json.dumps(row)
    assert (len(row["url"]), len(row["title"]), len(row["snippet"]), len(row["query"])) == (2000, 300, 500, 300)
    with pytest.raises(ValueError):
        store.add_source(RUN, "hit", lane="web_search", meta={"when": datetime.now()})    # not JSON-plain


# ── 2. the full offline run ──────────────────────────────────────────────────


@pytest.mark.full_spine
def test_an_offline_run_records_its_pages_and_searches_and_the_ledger_carries_counts_only(run_engine, store):
    run, _result = run_engine(n_leads=4)
    rows = _rows(store, run["id"])
    fetches = [r for r in rows if r["kind"] == "fetch"]
    seller = [r for r in fetches if r["meta"].get("role") == "seller"]
    assert seller and all(r["lane"] == "website" for r in seller)
    assert any(r["outcome"] == "ok" and r["url"].startswith("https://nordlys.example") for r in seller)
    assert any(r["outcome"] == "cache_hit" and r["tier"] == "cache" for r in fetches)       # a page asked for twice
    paid = [r for r in rows if r["engine"] == "provider_search"]
    assert {r["kind"] for r in paid} == {"query", "hit"} and {r["tier"] for r in paid} == {"paid"}
    assert {"https://branschnytt.example/ostgota-hallbarhet"} <= {r["url"] for r in paid if r["kind"] == "hit"}
    # the discovery searches are the web search's; the signal research is the news study's (B4, Ruling 8)
    assert {r["lane"] for r in paid if r["meta"].get("seam") == "signals.research"} == {"news"}
    # the Reddit study's one search restricted to reddit.com is the Reddit study's (B5; no free tier offline)
    assert {r["lane"] for r in paid if r["meta"].get("seam") == "reddit.search"} == {"reddit"}
    assert {r["lane"] for r in paid if r["kind"] == "query"
            and r["meta"].get("seam") not in ("signals.research", "reddit.search")} == {"web_search"}

    events = run["events"]
    kinds = Counter(e["kind"] for e in events)
    assert kinds["fetch"] >= 1 and kinds["search"] >= 1
    search = next(e for e in events if e["kind"] == "search")
    assert search["data"] == {"lane": "web_search", "engine": "provider_search", "tier": "paid",
                              "n_hits": search["data"]["n_hits"]}
    # the last aggregate before "done" holds the run's exact totals, and nothing is said about a page after it
    last = max((e for e in events if e["kind"] == "fetch"), key=lambda e: e["seq"])
    done = next(e for e in events if e["kind"] == "done")
    assert last["seq"] < done["seq"]
    buckets = {"ok": ("ok",), "cache_hit": ("cache_hit",), "blocked": ("blocked",),
               "refused": ("robots_refused", "gateway_refused")}
    for lane_name, totals in last["data"]["lanes"].items():
        mine = [r for r in fetches if r["lane"] == lane_name and not r["meta"].get("repeat")]
        assert set(totals) == {"ok", "blocked", "refused", "cache_hit", "failed"}
        for bucket, outcomes in buckets.items():
            assert totals[bucket] == sum(1 for r in mine if r["outcome"] in outcomes), (lane_name, bucket)
        assert sum(totals.values()) == len(mine)
    # R6: no address and no query text in any event
    ledger = json.dumps([[e["message"], e["data"]] for e in events])
    for r in rows:
        for text in (r["url"], r["query"]):
            if text:
                assert text not in ledger, text
    assert "openai" not in json.dumps(rows).lower()                                      # Ruling 22


def test_the_engine_wires_the_free_search_the_gateway_and_the_model(settings, store, monkeypatch):
    class Blocked(Exception):
        pass

    async def stop_at_the_seller(ctx, website):
        raise Blocked()
    monkeypatch.setattr(engine_module, "crawl_seller", stop_at_the_seller)
    web = RunSearch(_Backend({}))

    async def scenario() -> Ctx:
        engine = Engine(settings, store)
        engine.sources_factory = lambda _s, _store: Sources(web=web)
        run_id = engine.start("nordlys.example", RunOptions())
        await engine.handles[run_id].task
        return engine.handles[run_id].ctx
    ctx = asyncio.run(scenario())
    assert ctx.gw.on_fetch == ctx.record_fetch and ctx.llm.provenance_sink == ctx.record_paid_search
    assert web.on_search == ctx.record_free_search


def test_free_tiers_that_carry_no_search_are_wired_without_one(settings, store):
    """The wiring must never fail a run: a stand-in for the free tiers need not have a search at all."""
    ctx = _ctx(settings, store)
    ctx.sources = SimpleNamespace()
    Engine._record_sources(ctx)
    assert ctx.gw.on_fetch == ctx.record_fetch and ctx.llm.provenance_sink == ctx.record_paid_search


@pytest.mark.full_spine
def test_what_is_recorded_while_looking_for_a_person_keeps_its_addresses_only(run_engine, store):
    """Ruling 33, by seam (hosted: a run that collects names): the exploration for a person and the signal research
    that corroborates a found owner are recorded url-only — whatever query the provider formed may carry the name."""
    run, result = run_engine(n_leads=4)
    rows = _rows(store, run["id"])
    seams = {r["meta"].get("seam") for r in rows if r["kind"] == "query"}
    assert {"people.explore", "signals.research", "seed.search"} <= seams
    explore = [r for r in rows if r["kind"] == "query" and r["meta"].get("seam") == "people.explore"]
    assert explore and all(r["meta"].get("redacted") and r["query"] == "" for r in explore)
    research = [r for r in rows if r["kind"] == "query" and r["meta"].get("seam") == "signals.research"]
    assert any(r["meta"].get("redacted") for r in research)                 # a company whose owner was found
    assert any(not r["meta"].get("redacted") for r in research)             # and one whose owner was not
    assert not any(r["meta"].get("redacted") for r in rows if r["meta"].get("seam") == "seed.search")
    owner_hits = [r for r in rows if r["kind"] == "hit" and r["url"] == "https://branschnytt.example/ostgota-hallbarhet"]
    assert owner_hits and all(r["title"] == "" and r["meta"].get("redacted") for r in owner_hits)
    assert any(lead.person for lead in result.leads)


def test_a_visitors_scout_records_nothing_under_a_persons_scope(settings, store):
    """A public scout collects no names (Ruling 15): nothing it records is person-scoped, so nothing is redacted."""
    visitor = dataclasses.replace(settings, people=False, visitor=True, linkedin_lookup=False)

    async def scenario() -> str:
        engine = Engine(visitor, store)
        run_id = engine.start("nordlys.example", RunOptions(n_leads=4))
        await engine.handles[run_id].task
        return run_id
    run_id = asyncio.run(scenario())
    rows = _rows(store, run_id)
    assert rows and not any(r["meta"].get("redacted") for r in rows)
    assert not any(r["meta"].get("seam") == "people.explore" for r in rows)


# ── the free search seam ──────────────────────────────────────────────────────


class _Backend:
    """``yields``: every query suspends once before it answers, as one sent to a real SearXNG does — so the queries a
    caller gathers are in flight together (``most_in_flight`` says how many were)."""
    name = "fixture-search"

    def __init__(self, answers: dict[str, list[WebResult]], *, fail: bool = False, yields: bool = False) -> None:
        self.answers, self.fail, self.yields, self.asked = answers, fail, yields, []
        self.in_flight = self.most_in_flight = 0

    async def search(self, query: str, **_kw: Any) -> list[WebResult]:
        self.asked.append(query)
        self.in_flight += 1
        self.most_in_flight = max(self.most_in_flight, self.in_flight)
        try:
            if self.yields:
                await asyncio.sleep(0)
            if self.fail:
                raise RuntimeError("upstream down")
            return self.answers.get(query, [])
        finally:
            self.in_flight -= 1

    async def aclose(self) -> None: ...


HITS = [WebResult(url="https://hallsta-verkstad.example/", title="Hallsta Verkstad AB", snippet="Svetsning i Dalarna",
                  engines=("bing", "duckduckgo"), published="2026-09-01"),
        WebResult(url="https://branschnytt.example/lista", title="Verkstäder i Mellansverige", snippet="En lista")]


def _free(ctx: Ctx, **answers: list[WebResult]) -> RunSearch:
    web = RunSearch(_Backend(answers or {"verkstäder": HITS}), cap=2)
    web.on_search = ctx.record_free_search
    return web


def test_an_answered_free_search_is_one_query_row_and_a_row_per_result(settings, store):
    ctx = _ctx(settings, store)
    web = _free(ctx)
    asyncio.run(web.search("verkstäder", news=True, time_range="year"))
    asyncio.run(web.search("verkstäder", news=True, time_range="year"))             # the run's cache: nothing new
    query, *hits = _rows(store)
    assert (query["kind"], query["query"], query["engine"], query["tier"], query["lane"]) == \
        ("query", "verkstäder", "searxng", "free", "web_search")
    assert query["meta"] == {"news": True, "time_range": "year", "engines": ["bing", "duckduckgo"]}
    assert [(h["url"], h["title"], h["snippet"], h["engine"]) for h in hits] == [
        ("https://hallsta-verkstad.example/", "Hallsta Verkstad AB", "Svetsning i Dalarna", "bing+duckduckgo"),
        ("https://branschnytt.example/lista", "Verkstäder i Mellansverige", "En lista", "searxng")]
    assert hits[0]["meta"] == {"published": "2026-09-01"}
    (search,) = [e for e in _events(store) if e["kind"] == "search"]
    assert search["data"] == {"lane": "web_search", "engine": "searxng", "tier": "free", "n_hits": 2}
    assert "verkstäder" not in json.dumps(search)


def test_a_capped_query_is_said_once_and_a_failed_one_records_nothing(settings, store):
    ctx = _ctx(settings, store)
    web = _free(ctx)
    for query in ("a", "b", "c", "c", "d"):
        asyncio.run(web.search(query))
    capped = [r for r in _rows(store) if r["outcome"] == "capped"]
    # the run's one marker once "b" spent the last slot, then each distinct query that still reached the seam
    assert [r["query"] for r in capped] == ["", "c", "d"] and all(r["kind"] == "query" for r in capped)
    assert [r["query"] for r in _rows(store) if r["kind"] == "query"] == ["a", "b", "", "c", "d"]
    assert sum(1 for e in _events(store) if e["kind"] == "search") == 2                   # capped queries were never asked

    broken = RunSearch(_Backend({}, fail=True), cap=5)
    broken.on_search = ctx.record_free_search
    before = len(_rows(store))
    asyncio.run(broken.search("e"))
    assert len(_rows(store)) == before
    spent_by_a_failure = RunSearch(_Backend({}, fail=True), cap=1)
    spent_by_a_failure.on_search = ctx.record_free_search
    asyncio.run(spent_by_a_failure.search("f"))                   # a failed query spends its slot too: the run is capped
    assert [(r["query"], r["outcome"]) for r in _rows(store)[before:]] == [("", "capped")]


def _seller_model():
    from phiuto.models import ModelField, ProductModel
    return ProductModel(seller_name="Nordlys", seller_domain="nordlys.example", offer=ModelField(value="reporting"),
                        category=ModelField(value="software"))


@pytest.mark.parametrize("cap", [1, 2])
def test_a_production_caller_that_spends_the_cap_leaves_the_runs_marker(settings, store, cap):
    """Review B3 I-1: every production caller asks ``available`` before it searches, so once the cap is spent no
    query reaches the seam, and a per-query "capped" row is written only when gathered searches straddle the last
    slot. The marker is written either way: signal research for one company spends the last slot (cap 2: its two
    queries exactly; cap 1: its second query straddles it), the next company is told "nothing more" without asking —
    and the record says, once and after everything that was asked, that the allowance ran out. The backend answers
    the way a real one does, a suspension later, so the two queries gathered for one company are in flight together
    (review B3-2 m-1): at cap 2 the first to come back finds the cap spent, and the marker must still wait for the
    other."""
    from phiuto.models import Company, GoalSpec
    from phiuto.research import free_research
    ctx = _ctx(settings, store)
    backend = _Backend({}, yields=True)
    web = RunSearch(backend, cap=cap)
    web.on_search = ctx.record_free_search
    ctx.sources = Sources(web=web)
    goal, model = GoalSpec(statement="", signal_focus=["hållbarhetsrapport"]), _seller_model()

    def research(name: str):
        domain = name.split()[0].lower() + ".example"
        company = Company(id=domain, name=name, domain=domain, website=f"https://{domain}/")
        return asyncio.run(free_research(ctx, goal, model, company, None))

    first, second = research("Alfa Konsult AB"), research("Beta Bygg AB")
    assert first is not None and second is not None and (second[0].signals, second[1]) == ([], [])  # nothing more
    assert len(backend.asked) == cap and not any("Beta" in q for q in backend.asked)                # and nothing asked
    assert backend.most_in_flight == cap                  # cap 2: both of the first company's queries out at once
    rows = _rows(store)
    (marker,) = [r for r in rows if r["outcome"] == "capped" and r["query"] == ""]
    assert (marker["kind"], marker["lane"], marker["engine"], marker["tier"]) == ("query", "web_search", "fixture-search", "free")
    asked = [r for r in rows if r["kind"] == "query" and r["outcome"] != "capped"]
    assert len(asked) == cap and all(r["seq"] < marker["seq"] for r in asked)
    # B4 (REVISION 6): the caller that did not ask says which questions went unasked — the second company's two, and
    # at cap 1 the first company's second, which met the cap in flight (review B4 I-1): every one the web search's,
    # like the marker, whichever study met the cap
    unasked = [r for r in rows if r["outcome"] == "capped" and r["meta"].get("seam") == "signals.free"]
    in_flight = [('"Alfa Konsult AB" hållbarhetsrapport', "web_search")] if cap == 1 else []
    assert [(r["query"], r["lane"]) for r in unasked] == in_flight + [('"Beta Bygg AB"', "web_search"),
                                                                     ('"Beta Bygg AB" hållbarhetsrapport', "web_search")]
    assert len([r for r in rows if r["outcome"] == "capped"]) == 1 + len(unasked)
    assert {r["lane"] for r in rows if r["outcome"] == "capped"} == {"web_search"}
    counts = [(e["data"]["domain"], e["data"]["capped"]) for e in _events(store) if e["kind"] == "info"]
    assert counts == ([("alfa.example", 1)] if cap == 1 else []) + [("beta.example", 2)]
    assert sum(1 for e in _events(store) if e["kind"] == "search") == cap        # the marker is no search: no event


def test_the_runs_marker_is_filed_under_the_web_search_whatever_study_spent_the_last_slot(settings, store):
    """Review B3-2 m-2: the marker is a fact about the run, not about the study whose query happened to come back
    last — so it takes neither that study's lane and role nor its person scope, and the explorer finds it in one place
    however the studies are wrapped (B4 puts research in its own lanes)."""
    ctx = _ctx(settings, store)
    web = _free(ctx)                                                                       # cap 2
    with lane("news", role="seller"):
        asyncio.run(web.search("a"))
        with person_scope_on():
            asyncio.run(web.search("b"))
    assert [(r["query"], r["lane"], r["outcome"], r["meta"]) for r in _rows(store) if r["kind"] == "query"] == [
        ("a", "news", "", {"role": "seller"}),
        ("", "news", "", {"role": "seller", "redacted": True}),
        ("", "web_search", "capped", {})]


def test_a_query_about_a_person_keeps_no_words_and_its_results_keep_their_address_only(settings, store):
    ctx = _ctx(settings, store)
    web = _free(ctx, **{"Karin Lindqvist Hallsta": HITS[:1], "Anna Svensson Hallsta": HITS[1:]})
    asyncio.run(web.search("Karin Lindqvist Hallsta", person_scoped=True))
    with person_scope_on():                                      # the seam-wide form (Ruling 33)
        asyncio.run(web.search("Anna Svensson Hallsta"))
    rows = _rows(store)
    assert [(r["kind"], r["query"], r["meta"].get("redacted")) for r in rows
            if r["kind"] == "query" and r["outcome"] != "capped"] == [("query", "", True), ("query", "", True)]
    # the second search spent the cap: the run's marker is recorded beside it, but it is no search about a person
    (marker,) = [r for r in rows if r["outcome"] == "capped"]
    assert (marker["query"], marker["meta"]) == ("", {})
    assert [(r["url"], r["title"], r["snippet"]) for r in rows if r["kind"] == "hit"] == \
        [(HITS[0].url, "", ""), (HITS[1].url, "", "")]
    assert "Karin" not in json.dumps(rows) and "Anna" not in json.dumps(rows)


def test_a_visitors_scout_blanks_a_named_headline_and_cuts_the_named_path(settings, store):
    ctx = _ctx(settings, store, visitor=True, people=False)
    named = WebResult(url="https://branschnytt.example/nyheter/erik-berg-utsedd-till-ny-cfo",
                      title="Erik Berg utsedd till ny CFO", snippet="Erik Berg tar över ekonomin.")
    personal = WebResult(url="https://karin-lindqvist.example/", title="Konsult")
    web = _free(ctx, **{"nyheter": [named, personal, HITS[0]]})
    asyncio.run(web.search("nyheter"))
    hits = [r for r in _rows(store) if r["kind"] == "hit"]
    assert (hits[0]["url"], hits[0]["title"], hits[0]["snippet"]) == ("https://branschnytt.example/", "", "")
    # a result whose own address reads as one person's is not kept at all; a company's is, whole
    assert [h["url"] for h in hits] == ["https://branschnytt.example/", HITS[0].url] and hits[1]["title"] == HITS[0].title
    assert ctx.sources_withheld == 1


def test_a_page_read_while_looking_for_a_person_says_so(settings, store):
    """REVISION 3 (review B3 M-3): every row recorded under the person scope carries ``meta.redacted`` — a page too,
    although it has no words to blank — so the explorer can mark what was read during a person search."""
    ctx = _ctx(settings, store)
    with person_scope_on():
        ctx.record_fetch({"url": "https://hallsta-verkstad.example/team", "outcome": "ok", "tier": "http", "bytes": 10})
    (row,) = _rows(store)
    assert (row["url"], row["outcome"], row["meta"]) == ("https://hallsta-verkstad.example/team", "ok", {"redacted": True})


def _page(url: str) -> dict[str, Any]:
    return {"url": url, "outcome": "ok", "tier": "http", "bytes": 10}


def test_a_visitors_scout_keeps_a_cleared_sites_pages_and_never_a_left_out_ones(settings, store):
    """Review B3 M-6: Ruling 61 KEEPS a candidate named like a person when its own pages state a company, so its
    pages belong in the record and in the live totals — a lead the results show must have its evidence. The pages
    of a site the check leaves out are never written. A page read before the decision waits for it; a search result
    on such a site cannot wait (it is filed under the search above it) and is kept only once the site is cleared."""
    ctx = _ctx(settings, store, visitor=True, people=False)
    web = _free(ctx, **{"konsulter": [WebResult(url="https://karin-lindqvist.example/", title="Konsult")]})

    async def scenario() -> list[dict[str, Any]]:
        await web.search("konsulter")
        ctx.record_fetch(_page("https://karin-lindqvist.example/"))         # the check's home fetch
        ctx.record_fetch(_page("https://karin-lindqvist.example/kontakt"))  # and its own contact page
        ctx.record_fetch(_page("https://erik-berg.example/"))               # another candidate's
        before = _rows(store)
        ctx.clear_domain("karin-lindqvist.example")         # "Karin Lindqvist Konsult AB" in the footer: a company
        ctx.record_fetch(_page("https://karin-lindqvist.example/om"))       # assessment reads on
        ctx.flush_sources()                                  # the run ends: erik-berg's page, still waiting, goes
        ctx.clear_domain("erik-berg.example")
        return before
    before = asyncio.run(scenario())
    assert [r["kind"] for r in before] == ["query"]                          # nothing on either site yet
    assert [r["url"] for r in _rows(store) if r["kind"] == "fetch"] == [
        "https://karin-lindqvist.example/", "https://karin-lindqvist.example/kontakt", "https://karin-lindqvist.example/om"]
    assert ctx.sources_withheld == 2                     # the search result (it could not wait) and erik-berg's page
    (fetch,) = [e for e in _events(store) if e["kind"] == "fetch"]
    assert fetch["data"]["lanes"] == {"website": {"ok": 3, "blocked": 0, "refused": 0, "cache_hit": 0, "failed": 0}}


def test_a_visitors_own_site_is_recorded_whatever_its_address_reads_as(settings, store):
    """A sole trader's own site reads as one person's (``karin-lindqvist.example``), but the visitor typed it: Ruling
    61 is about candidates, never the seller, so the seller's pages are in the website lane like anyone's — the
    home page even when the site refuses the scout, and the pages of the site it redirects to."""
    from phiuto import understand
    body = "".join(f"<p>Vi planerar produktionen i verkstad nummer {n} i Dalarna.</p>" for n in range(8))

    def handler(request: httpx.Request) -> httpx.Response:
        host, path = request.url.host, request.url.path
        if path == "/robots.txt":
            return httpx.Response(404)
        if host == "karin-lindqvist.example":
            return httpx.Response(301, headers={"location": "https://karin-berg.example/"})
        if host == "erik-berg.example":
            return httpx.Response(403, text="<title>Just a moment...</title>", headers={"content-type": "text/html"})
        nav = '<a href="/om-oss">Om oss</a>' if path == "/" else ""
        return httpx.Response(200, text=f"<html><body><nav>{nav}</nav><main>{body}</main></body></html>",
                              headers={"content-type": "text/html"})
    gw, _seen = _gateway(settings, store, handler)
    ctx = _ctx(settings, store, gw=gw, visitor=True, people=False)
    gw.on_fetch = ctx.record_fetch
    for site in ("https://karin-lindqvist.example/", "https://erik-berg.example/"):
        asyncio.run(understand.crawl_seller(ctx, site))
    assert ctx.sources_withheld == 0
    # the redirected home links one page, which is thin: the site's own sitemap is read too (understand._crawl_site), and a
    # fetch of it is a fetch like any other — recorded in the seller's lane, under the host it landed on
    assert [(r["url"], r["outcome"], r["meta"].get("role")) for r in _rows(store)] == [
        ("https://karin-lindqvist.example/", "ok", "seller"), ("https://karin-berg.example/sitemap.xml", "ok", "seller"),
        ("https://karin-berg.example/om-oss", "ok", "seller"), ("https://erik-berg.example/", "blocked", "seller")]


def test_a_candidate_the_company_check_lets_through_is_cleared_in_the_record(settings, store, monkeypatch):
    """The engine side of M-6: a visitor's candidate that Ruling 61's check keeps is cleared before it is assessed;
    one it leaves out is not."""
    from phiuto.engine import _FindState
    from phiuto.models import Company, GoalSpec, Rejected
    visitor = dataclasses.replace(settings, visitor=True, people=False)
    engine = Engine(visitor, store)
    ctx = _ctx(settings, store, visitor=True, people=False)
    left_out = {"karin-lindqvist.example": False, "erik-berg.example": True}

    async def check(_ctx: Ctx, _state: Any, company: Company) -> bool:
        return left_out[company.domain]

    async def assess(_ctx: Ctx, _goal: Any, _model: Any, company: Company, _excl: Any) -> Rejected:
        return Rejected(company_name=company.name, domain=company.domain, reason_code="duplicate", reason="r")
    monkeypatch.setattr(engine, "_a_persons_own_business", check)
    monkeypatch.setattr(engine_module, "assess_company", assess)
    state = _FindState(goal=GoalSpec(statement="x"), model=_seller_model(), rejected=[])
    for domain in left_out:
        company = Company(id=domain, name=domain, domain=domain, website=f"https://{domain}/")
        asyncio.run(engine._process_company(ctx, state, None, company))  # type: ignore[arg-type]
    assert ctx.cleared_domains == {"karin-lindqvist.example"}


# ── the paid search seam ──────────────────────────────────────────────────────


def _response(text: str, *, output: list[dict] | None = None, rid: str = "resp_1") -> dict:
    message = {"type": "message", "id": "msg_1", "status": "completed", "role": "assistant",
               "content": [{"type": "output_text", "text": text, "annotations": [
                   {"type": "url_citation", "start_index": 0, "end_index": 5, "title": "A list",
                    "url": "https://branschnytt.example/lista?utm_source=x"}]}]}
    return {"id": rid, "object": "response", "created_at": 1, "status": "completed", "model": "gpt-5.6-terra",
            "output": [*(output or []), message], "parallel_tool_calls": True, "tool_choice": "auto", "tools": [],
            "usage": {"input_tokens": 100, "output_tokens": 20, "total_tokens": 120,
                      "input_tokens_details": {"cached_tokens": 0}, "output_tokens_details": {"reasoning_tokens": 0}}}


def _searched(query: str | None = None, queries: list[str] | None = None, sources: list[str] = (), n: int = 1) -> dict:
    action: dict[str, Any] = {"type": "search", "sources": [{"type": "url", "url": u} for u in sources]}
    if query is not None:
        action["query"] = query
    if queries is not None:
        action["queries"] = queries
    return {"type": "web_search_call", "id": f"ws_{n}", "status": "completed", "action": action}


def _opened(url: str, n: int = 9) -> dict:
    return {"type": "web_search_call", "id": f"ws_{n}", "status": "completed", "action": {"type": "open_page", "url": url}}


def _openai(handler, **settings: Any) -> tuple[OpenAILLM, list[dict]]:
    sent: list[dict] = []

    def wrapped(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return handler(sent[-1])
    client = httpx.AsyncClient(transport=httpx.MockTransport(wrapped))
    s = Settings(openai_api_key=canary_key(), model_strong="gpt-5.6-terra", **settings)
    return OpenAILLM(s, budget_eur=1.0, http_client=client), sent


def test_a_paid_search_records_the_queries_the_provider_ran_and_every_address_it_touched(settings, store):
    answer = json.dumps({"candidates": []})
    output = [_searched("verkstäder dalarna", ["verkstäder dalarna", "svetsning mellansverige"],
                        sources=["https://forening.example/medlemmar"]),
              _opened("https://forening.example/om"), _opened("https://branschnytt.example/lista", n=10)]
    llm, _sent = _openai(lambda body: httpx.Response(200, json=_response(answer, output=output)))
    ctx = Ctx(run_id=RUN, s=settings, store=store, gw=Gateway(settings, store, trust_transport=True), llm=llm)
    llm.provenance_sink = ctx.record_paid_search
    _out, hits = asyncio.run(llm.search("seed.search", "sys", "user", CandidatesOut, options=SearchOptions()))
    assert {h.url: (h.cited, h.opened) for h in hits} == {"https://branschnytt.example/lista": (True, True),
                                                         "https://forening.example/medlemmar": (False, False),
                                                         "https://forening.example/om": (False, True)}
    rows = _rows(store)
    assert [r["query"] for r in rows if r["kind"] == "query"] == ["verkstäder dalarna", "svetsning mellansverige"]
    assert {r["url"]: r["meta"] for r in rows if r["kind"] == "hit"} == {
        "https://branschnytt.example/lista": {"cited": True, "opened": True},
        "https://forening.example/medlemmar": {"cited": False},
        "https://forening.example/om": {"cited": False, "opened": True}}
    assert {(r["engine"], r["tier"], r["lane"]) for r in rows} == {("provider_search", "paid", "web_search")}
    stored = json.dumps([rows, _events(store)]).lower()
    assert "openai" not in stored and "provider\"" not in stored                              # Ruling 22: no provider name
    (search,) = [e for e in _events(store) if e["kind"] == "search"]
    assert search["data"] == {"lane": "web_search", "engine": "provider_search", "tier": "paid", "n_hits": 3}


def test_a_paid_search_about_a_person_keeps_no_query_text(settings, store):
    output = [_searched("Karin Lindqvist Hallsta Verkstad", sources=["https://www.linkedin.com/in/karin-lindqvist-1a2b"])]
    llm, _sent = _openai(lambda body: httpx.Response(200, json=_response(json.dumps({"candidates": []}), output=output)))
    ctx = Ctx(run_id=RUN, s=settings, store=store, gw=Gateway(settings, store, trust_transport=True), llm=llm)
    llm.provenance_sink = ctx.record_paid_search
    with person_scope_on():
        asyncio.run(llm.search("signals.research", "sys", "user", CandidatesOut))
    assert "karin" not in json.dumps(_rows(store)).replace("karin-lindqvist-1a2b", "").lower()
    assert all(r["meta"].get("redacted") for r in _rows(store))


def test_the_agent_tells_its_caller_each_rounds_new_addresses_before_any_tool_runs(settings):
    answer = json.dumps({"mentions": []})
    seen: list[list[str]] = []
    order: list[str] = []

    def handler(body: dict) -> httpx.Response:
        rounds = sum(1 for item in body["input"] if item.get("type") == "function_call_output") \
            if isinstance(body["input"], list) else 0
        if rounds == 0:
            output = [_searched("q1", sources=["https://a.example/1", "https://b.example/2"]),
                      {"type": "function_call", "id": "fc_1", "call_id": "c1", "name": "fetch_page",
                       "arguments": json.dumps({"url": "https://a.example/1"}), "status": "completed"}]
        elif rounds == 1:
            output = [_searched("q2", sources=["https://a.example/1", "https://c.example/3"], n=2),
                      {"type": "function_call", "id": "fc_2", "call_id": "c2", "name": "fetch_page",
                       "arguments": json.dumps({"url": "https://c.example/3"}), "status": "completed"}]
        else:
            output = []
        resp = _response(answer, output=output)
        resp["output"][-1]["content"][0]["annotations"] = []
        return httpx.Response(200, json=resp)

    async def fetch_page(args: dict) -> str:
        order.append(f"fetch {args['url']}")
        return "TEXT"

    def on_hits(hits: list[SearchHit]) -> None:
        seen.append([h.url for h in hits])
        order.append("hits")
    spec = ToolSpec("fetch_page", "Open a page", {"type": "object", "additionalProperties": False, "required": ["url"],
                                                  "properties": {"url": {"type": "string"}}}, fetch_page)
    llm, _sent = _openai(handler)
    asyncio.run(llm.agent("people.explore", "sys", "user", PersonMentionsOut, tools=[spec], options=SearchOptions(),
                          max_rounds=4, on_hits=on_hits))
    assert seen == [["https://a.example/1", "https://b.example/2"], ["https://c.example/3"]]
    assert order == ["hits", "fetch https://a.example/1", "hits", "fetch https://c.example/3"]
    # without a callback nothing changes
    llm2, sent2 = _openai(handler)
    _out, hits = asyncio.run(llm2.agent("people.explore", "sys", "user", PersonMentionsOut, tools=[spec],
                                        options=SearchOptions(), max_rounds=4))
    assert [h.url for h in hits] == ["https://a.example/1", "https://b.example/2", "https://c.example/3"]


def test_a_model_that_is_not_available_is_named_by_its_class_and_status_never_by_the_providers_words(settings):
    canary = "proj_" + "C4n4ry" * 3

    def handler(body: dict) -> httpx.Response:
        return httpx.Response(403, json={"error": {"message": f"Project {canary} does not have access to model "
                                                              f"{body['model']} (request req_{canary})",
                                                   "type": "invalid_request_error", "code": "model_not_found"}})
    llm, _sent = _openai(handler)
    with pytest.raises(LLMUnavailable) as caught:
        asyncio.run(llm.structured("signal.quote_check", "sys", "user", CandidatesOut, tier="strong"))
    text = str(caught.value)
    assert canary not in text and "access" not in text
    assert "PermissionDeniedError" in text and "403" in text


# ── 3. the fetch seam: refusals, the deadlines, the parse off the loop ────────


def _gateway(settings: Settings, store: Store, handler, **over: Any) -> tuple[Gateway, list[dict]]:
    s = dataclasses.replace(settings, **over)
    gw = Gateway(s, store, transport=httpx.MockTransport(handler), trust_transport=True)
    seen: list[dict] = []
    gw.on_fetch = seen.append
    return gw, seen


def _html(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/robots.txt":
        return httpx.Response(200, text="User-agent: *\nDisallow: /private", headers={"content-type": "text/plain"})
    return httpx.Response(200, text="<html><body><main>" + "<p>Ett stycke text om svetsning.</p>" * 20 +
                          "</main></body></html>", headers={"content-type": "text/html"})


def test_a_robots_refusal_and_a_deny_listed_address_are_each_one_fetch_row(settings, store):
    gw, _seen = _gateway(settings, store, _html)
    ctx = _ctx(settings, store, gw=gw)
    gw.on_fetch = ctx.record_fetch
    asyncio.run(gw.fetch("https://site.example/private/x"))
    asyncio.run(gw.fetch("https://www.linkedin.com/in/someone"))
    asyncio.run(gw.fetch("https://site.example/public"))
    asyncio.run(gw.fetch("https://site.example/public"))                        # the run's cache
    rows = _rows(store)
    assert [(r["url"], r["outcome"], r["tier"]) for r in rows] == [
        ("https://site.example/private/x", "robots_refused", ""),
        ("https://www.linkedin.com/in/someone", "gateway_refused", ""),
        ("https://site.example/public", "ok", "http"),
        ("https://site.example/public", "cache_hit", "cache")]
    assert rows[2]["bytes"] > 0 and all(r["lane"] == "website" for r in rows)
    ctx.flush_sources()
    (fetch,) = [e for e in _events(store) if e["kind"] == "fetch"]
    assert fetch["data"] == {"lanes": {"website": {"ok": 1, "blocked": 0, "refused": 2, "cache_hit": 1, "failed": 0}}}


def test_every_way_a_fetch_ends_reports_once(settings, store):
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/robots.txt":
            return httpx.Response(404)
        if path == "/gone":
            return httpx.Response(404, text="<p>nope</p>" * 500, headers={"content-type": "text/html"})
        if path == "/file.pdf":
            return httpx.Response(200, content=b"%PDF", headers={"content-type": "application/pdf"})
        if path == "/wall":
            return httpx.Response(403, text="<title>Just a moment...</title>", headers={"content-type": "text/html"})
        return _html(request)
    gw, seen = _gateway(settings, store, handler)
    for path in ("gone", "file.pdf", "wall", "ok"):
        asyncio.run(gw.fetch(f"https://site.example/{path}"))
    asyncio.run(gw.fetch(""))
    asyncio.run(gw.fetch("https://site.example/gone"))                         # a remembered verdict: said again, marked
    assert [(p["outcome"], p["tier"]) for p in seen] == [("error", "http"), ("not_html", "http"), ("blocked", "http"),
                                                         ("ok", "http"), ("gateway_refused", ""), ("error", "")]
    assert seen[0]["meta"] == {"http_status": 404} and seen[-1]["meta"] == {"http_status": 404, "repeat": True}


def test_a_redirect_chain_given_up_on_records_the_address_asked_for_and_no_other(settings, store):
    """The gateway stops after six hops; the seventh address was never checked, and the record is served to a
    visitor — so it is not in it."""
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        hop = int(request.url.path.strip("/"))
        target = "http://internal.example/secret" if hop == 5 else f"https://site.example/{hop + 1}"
        return httpx.Response(302, headers={"location": target})
    gw, _seen = _gateway(settings, store, handler)
    ctx = _ctx(settings, store, gw=gw)
    gw.on_fetch = ctx.record_fetch
    result = asyncio.run(gw.fetch("https://site.example/0"))
    assert result.outcome == "gateway_refused"
    (row,) = _rows(store)
    assert (row["url"], row["outcome"], row["meta"]) == ("https://site.example/0", "gateway_refused", {})
    assert "internal.example" not in json.dumps(_rows(store))


def test_a_page_already_in_the_cache_is_a_cache_hit_and_is_parsed_off_the_loop(settings, store):
    gw, seen = _gateway(settings, store, _html)
    asyncio.run(gw.fetch("https://site.example/a"))
    fresh, _ = _gateway(settings, store, lambda r: httpx.Response(500))           # a new run: the payload cache answers
    fresh.on_fetch = seen.append
    got = asyncio.run(fresh.fetch("https://site.example/a"))
    assert got.from_cache and got._page is not None                           # parsed before it was handed back
    assert (seen[-1]["outcome"], seen[-1]["tier"]) == ("cache_hit", "cache")


def test_a_robots_txt_that_drips_for_ever_is_given_up_on_at_the_fetch_deadline(settings, store):
    class Drip(httpx.AsyncByteStream):
        async def __aiter__(self):
            while True:                                   # never a whole read-timeout of silence, never an end
                await asyncio.sleep(0.05)
                yield b"#"

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, stream=Drip(), headers={"content-type": "text/plain"})
        return _html(request)
    gw, seen = _gateway(settings, store, handler, fetch_timeout_s=0.4)
    started = time.monotonic()
    result = asyncio.run(gw.fetch("https://slow.example/page"))
    assert result.outcome == "robots_refused" and time.monotonic() - started < 2.0
    assert "https://slow.example" not in gw._robots                            # not durable: asked again next time


def test_a_page_that_drips_for_ever_times_out_at_the_whole_fetch_deadline(settings, store):
    class Drip(httpx.AsyncByteStream):
        async def __aiter__(self):
            while True:
                await asyncio.sleep(0.05)
                yield b"<p>a</p>"

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(200, stream=Drip(), headers={"content-type": "text/html"})
    gw, seen = _gateway(settings, store, handler, fetch_timeout_s=0.3, render_timeout_s=0.2)
    started = time.monotonic()
    result = asyncio.run(gw.fetch("https://slow.example/page"))
    assert result.outcome == "timeout" and time.monotonic() - started < 3.0
    assert seen[-1]["outcome"] == "timeout"


async def _max_lag(work) -> tuple[Any, float]:
    """Run ``work`` beside a ticker and return its result and the longest the event loop went without ticking."""
    lag, done = 0.0, False

    async def tick() -> None:
        nonlocal lag
        last = time.perf_counter()
        while not done:
            await asyncio.sleep(0.005)
            now = time.perf_counter()
            lag, last = max(lag, now - last), now
    ticker = asyncio.create_task(tick())
    await asyncio.sleep(0.02)
    try:
        result = await work
    finally:
        done = True
        await ticker            # its last tick measures a stall that ended just as the work did
    return result, lag


@pytest.mark.parametrize("body, outcome, cap", [
    ("<div>" * 200_000, "too_large", None),             # refused before any parse
    ("a" * 1_000_000, "ok", None),
    # the same 200,000 tags, allowed: about 0.6 s of parsing, which only a worker thread keeps off the loop
    ("<div>" * 200_000, "ok", 1_000_000),
], ids=["tags-refused", "text", "tags-parsed-off-loop"])
def test_a_megabyte_page_never_stalls_the_event_loop(settings, store, body, outcome, cap):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(200, text=body, headers={"content-type": "text/html"})
    gw, seen = _gateway(settings, store, handler, **({"max_html_tags": cap} if cap else {}))

    async def fetch_and_read():
        result = await gw.fetch("https://heavy.example/")
        return result, result.page.text[:10]                     # a caller reading the page, as every stage does
    (result, _text), lag = asyncio.run(_max_lag(fetch_and_read()))
    assert result.outcome == outcome and seen[-1]["outcome"] == outcome
    assert lag < 0.25, f"the event loop stalled {lag:.2f} s"
    if outcome == "too_large":
        assert "tags" in result.detail


class _FakeScraper:
    """The live tiers, faked: an http answer that is an empty shell, and a browser whose page is a DOM bomb."""

    def __init__(self, *, rendered: Fetched) -> None:
        self.rendered, self.resolver, self.shut = rendered, SimpleNamespace(), 0

    async def http(self, url: str, *, stealth: bool = False) -> Fetched:
        return Fetched(status=200, final_url=url, html="<html><body><div id=app></div></body></html>",
                       content_type="text/html")

    async def browser(self, url: str, *, stealth: bool = False) -> Fetched:
        return self.rendered

    def shutdown(self) -> None:
        self.shut += 1

    async def aclose(self) -> None: ...


@pytest.mark.parametrize("rendered", [
    Fetched(status=200, final_url="https://spa.example/app/secret-page", html="", content_type="text/html",
            tier="render", truncated=True),
    Fetched(status=200, final_url="https://spa.example/app/secret-page", html="<p>" + "x" * 3_000_000 + "</p>",
            tier="render"),
    Fetched(status=200, final_url="https://spa.example/app/secret-page", html="<i>" * 70_000, tier="render"),
])
def test_a_rendered_page_larger_than_any_page_read_is_not_used_and_is_recorded_as_one(settings, store, rendered,
                                                                                      caplog):
    scraper = _FakeScraper(rendered=rendered)
    gw = Gateway(settings, store, scraper=scraper, trust_transport=True)
    gw._robots_allows = _always                                          # robots are not what this is about
    ctx = _ctx(settings, store, gw=gw)
    seen: list[dict] = []

    def both(report: dict) -> None:
        seen.append(report)
        ctx.record_fetch(report)
    gw.on_fetch = both
    with caplog.at_level(logging.INFO, logger="phiuto.gateway"):
        result = asyncio.run(gw.fetch("https://spa.example/app/secret-page"))
    assert result.ok and result.tier == "http"                          # the honest answer is kept
    # the browser's attempt is a row of its own, then the fetch's own answer — the page that was read
    bomb, answer = seen
    assert (bomb["outcome"], bomb["tier"], bomb["meta"]) == ("too_large", "render", {"dom_bomb": True})
    assert (answer["outcome"], answer["tier"]) == ("ok", "http")
    ctx.flush_sources()
    (fetch,) = [e for e in _events(store) if e["kind"] == "fetch"]       # one page: one read, the attempt uncounted
    assert fetch["data"]["lanes"]["website"] == {"ok": 1, "blocked": 0, "refused": 0, "cache_hit": 0, "failed": 0}
    assert "secret-page" not in caplog.text and "spa.example" in caplog.text       # a log line names the host only


async def _always(_url: str) -> bool:
    return True


# ── 5. retention and erasure ──────────────────────────────────────────────────


def _age(store: Store, days: int, run_id: str = RUN) -> None:
    stamp = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
    store._run("UPDATE sources SET ts=? WHERE run_id=?", (stamp, run_id))


def test_the_sweep_blanks_what_a_page_said_after_the_payload_days_and_takes_a_swept_runs_rows(store):
    store.create_run("old", "https://nordlys.example", {})
    store.update_run("old", status="done")
    store._run("UPDATE runs SET created_at=? WHERE id='old'",
               ((datetime.now(timezone.utc) - timedelta(days=200)).isoformat(timespec="seconds"),))
    store.add_source("old", "hit", lane="news", url="https://news.example/a", title="T", snippet="S")
    store.create_run(RUN, "https://nordlys.example", {})
    store.add_source(RUN, "query", lane="news", query="svetsning dalarna")
    store.add_source(RUN, "hit", lane="news", url="https://news.example/b", title="Rubrik", snippet="Ingress")
    store.add_source("fresh", "hit", lane="news", url="https://news.example/c", title="Ny", snippet="Färsk")
    _age(store, 3)
    swept = store.sweep(payload_days=2, result_days=180)
    assert swept["sources_blanked"] == 1 and swept["sources"] == 1
    assert _rows(store, "old") == []
    query, hit = _rows(store)
    assert (query["query"], hit["url"], hit["title"], hit["snippet"], hit["lane"]) == \
        ("svetsning dalarna", "https://news.example/b", "", "", "news")
    assert _rows(store, "fresh")[0]["title"] == "Ny"
    again = store.sweep(payload_days=2, result_days=180)
    assert "sources_blanked" not in again and "sources" not in again                        # the shape it always had


def test_an_erasure_takes_the_name_out_of_every_row_and_every_study_title(store):
    store.create_run(RUN, "https://nordlys.example", {})
    store.update_run(RUN, status="done", result_json={"leads": [], "studies": {"reddit": {
        "study": "reddit", "source": "search", "n_queries": 1, "n_hits": 2, "themes": [],
        "top": [{"title": "Karin Lindqvist on welding audits", "url": "https://reddit.example/r/x/1"},
                {"title": "Welding audits in Sweden", "url": "https://reddit.example/r/x/2"}]}}})
    store.add_source(RUN, "query", lane="web_search", query="Karin Lindqvist Hallsta")
    store.add_source(RUN, "hit", lane="linkedin", url="https://se.linkedin.com/in/karin-lindqvist-1a2b",
                     title="Profile", snippet="")
    store.add_source(RUN, "hit", lane="news", url="https://news.example/x", title="Ny VD: KARIN  Lindqvist",
                     snippet="Hallsta")
    store.add_source(RUN, "hit", lane="news", url="https://news.example/y", title="Hallsta växer", snippet="Nyheter")
    store.erase_person_report("Karin Lindqvist", "hallsta-verkstad.example")
    dumped = json.dumps([_rows(store), store.get_run(RUN)["result"]]).lower()
    assert "lindqvist" not in dumped and "karin" not in dumped
    rows = _rows(store)
    assert rows[3]["title"] == "Hallsta växer" and rows[2]["url"] == "https://news.example/x"
    top = store.get_run(RUN)["result"]["studies"]["reddit"]["top"]
    assert [t["title"] for t in top] == ["", "Welding audits in Sweden"]
    note = [e for e in store.events_after("workspace", 0) if e["kind"] == "erasure_applied"][-1]
    assert note["data"]["sources_blanked"] == 3


def test_an_erasure_takes_the_name_out_of_the_address_a_page_answered_from(settings, store):
    """A page row keeps where the page answered from (``meta.final_url``, written by ``Ctx.record_fetch`` whenever it
    differs from the address asked for), and a redirect's end is where a person's address survives: the ``www.`` and
    trailing-slash spelling of a slug the row asked for, or a neutral address that lands on one. Hosted: nothing
    screens the row when it is written, so the erasure is the only thing that takes it out (review B3 I-1)."""
    ctx = _ctx(settings, store)
    assert not ctx.s.visitor
    store.create_run(RUN, "https://acme.example", {})
    for url, final in (("https://acme.example/team/karin-lindqvist", "https://www.acme.example/team/karin-lindqvist/"),
                       ("https://acme.example/team/42", "https://acme.example/team/karin-lindqvist"),
                       ("https://acme.example/team/7", "https://acme.example/team/%C3%85sa-%C3%96berg"),
                       ("https://acme.example/team/99", "https://www.acme.example/team/99/")):
        ctx.record_fetch({"url": url, "final_url": final, "outcome": "ok", "tier": "http", "bytes": 10})
    ctx.flush_sources()
    before = json.dumps(_rows(store)).lower()
    assert before.count("lindqvist") == 3 and "berg" in before       # every shape is stored as the probe found it
    store.erase_person_report("Karin Lindqvist", "acme.example")
    store.erase_person_report("Åsa Öberg", "acme.example")
    rows = _rows(store)
    dumped = json.dumps(rows).lower()
    assert "lindqvist" not in dumped and "karin" not in dumped and "berg" not in dumped
    # the address asked for goes only when it spells the name itself; the page that named nobody keeps both
    assert [(r["url"], r["meta"].get("final_url"), r["outcome"]) for r in rows] == [
        ("", None, "ok"), ("https://acme.example/team/42", None, "ok"), ("https://acme.example/team/7", None, "ok"),
        ("https://acme.example/team/99", "https://www.acme.example/team/99/", "ok")]
    notes = [e["data"].get("sources_blanked") for e in store.events_after("workspace", 0) if e["kind"] == "erasure_applied"]
    assert notes == [2, 1]


def test_the_workspace_export_leaves_the_sources_out(store):
    store.create_run(RUN, "https://nordlys.example", {})
    store.add_source(RUN, "hit", lane="news", url="https://news.example/only-here", title="Only here")
    assert "only-here" not in json.dumps(store.export_all())


# ── 6. provenance never costs a run ───────────────────────────────────────────


def test_recording_into_a_closed_store_is_counted_and_never_raised(settings, store, caplog):
    ctx = _ctx(settings, store)
    store.close()
    with caplog.at_level(logging.WARNING, logger="phiuto.context"):
        ctx.record_source("fetch", url="https://x.example/secret-path", outcome="ok")
        ctx.record_source("fetch", url="https://x.example/other", outcome="ok")
        ctx.flush_sources()
    assert ctx.sources_dropped == 2
    assert "secret-path" not in caplog.text and "ProgrammingError" in caplog.text


def test_a_run_whose_provenance_cannot_be_written_still_finishes(run_engine, store, monkeypatch):
    def broken(*_a: Any, **_kw: Any) -> int:
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(Store, "add_source", broken)
    run, result = run_engine(n_leads=4)
    assert result.leads and _rows(store, run["id"]) == []


def test_an_unknown_lane_costs_the_row_and_nothing_else(settings, store):
    """A lane outside the table's vocabulary (a typo in a future ``lane(...)``) loses its rows — counted, never raised —
    and is said nowhere either: no totals and no aggregate event under a lane ``/sources`` does not hold, so the live
    counters and the explorer agree (review B3 M-4)."""
    ctx = _ctx(settings, store)
    web = _free(ctx)
    with lane("no-such-lane"):
        ctx.record_source("fetch", url="https://x.example/", outcome="ok")
        ctx.record_fetch(_page("https://x.example/a"))
        asyncio.run(web.search("verkstäder"))
        ctx.record_paid_search([SearchHit(url="https://x.example/b")], {"seam": "seed.search", "queries": ["svets"]})
    ctx.flush_sources()
    assert _rows(store) == [] and ctx.sources_dropped == 1 + 1 + (1 + len(HITS)) + 2
    assert [e["kind"] for e in _events(store)] == []


# ── the engine's teardown: once, whole, in order (REVISION 6) ────────────────


def test_a_cancel_during_the_close_is_a_no_op_and_every_close_runs_exactly_once(settings, store, monkeypatch, caplog):
    order: list[str] = []
    closes: Counter[str] = Counter()

    async def forever(ctx, website):
        await asyncio.Event().wait()
    monkeypatch.setattr(engine_module, "crawl_seller", forever)

    class Scraper(_FakeScraper):
        def shutdown(self) -> None:
            order.append("scraper.shutdown")

    class SlowGateway(Gateway):
        release: asyncio.Event
        entered: asyncio.Event

        async def aclose(self) -> None:
            closes["gateway"] += 1
            order.append("gateway")
            self.entered.set()
            await self.release.wait()

    class ClosingLLM(OfflineLLM):
        async def aclose(self) -> None:
            closes["llm"] += 1
            order.append("llm")
            raise ValueError("another message that must not be logged: https://secret.example/key")

    class ClosingSources(Sources):
        async def aclose(self) -> None:
            closes["sources"] += 1
            order.append("sources")
            raise RuntimeError("a message that must not be logged: https://secret.example/")

    gateways: list[SlowGateway] = []

    def make_gateway(s, st):
        gw = SlowGateway(s, st, transport=fixture_transport(FIXTURE_WEB), trust_transport=True)
        gw.scraper = Scraper(rendered=Fetched(status=200, final_url="", html=""))
        gw.release, gw.entered = asyncio.Event(), asyncio.Event()
        gateways.append(gw)
        return gw
    monkeypatch.setattr(engine_module, "make_gateway", make_gateway)
    monkeypatch.setattr(engine_module, "make_llm", lambda s, budget: ClosingLLM(s, budget))

    async def scenario() -> tuple[list[bool], BaseException | None]:
        engine = Engine(settings, store)
        engine.sources_factory = lambda _s, _st: ClosingSources()
        run_id = engine.start("nordlys.example", RunOptions())
        await asyncio.sleep(0.05)
        task = engine.handles[run_id].task
        answers = [engine.cancel(run_id), engine.cancel(run_id)]          # a visitor's double POST: one cancel lands
        await gateways[0].entered.wait()                                  # the teardown is in flight
        requested = task.cancelling()
        answers.append(engine.cancel(run_id))                             # a no-op now: no cancel reaches the task
        assert task.cancelling() == requested
        task.cancel()                                                     # tenancy._abandon: a raw cancel, mid-close
        await asyncio.sleep(0.02)
        assert not task.done(), "the run is not over while its closes are still running"
        gateways[0].release.set()
        await asyncio.gather(task, return_exceptions=True)
        return answers, None if task.cancelled() else task.exception()

    with caplog.at_level(logging.WARNING):
        answers, failure = asyncio.run(scenario())
    assert answers == [True, True, True]
    assert closes == {"gateway": 1, "sources": 1, "llm": 1}
    assert order == ["scraper.shutdown", "gateway", "sources", "llm"]
    run_id = store.list_runs()[0]["id"]
    assert [e["message"] for e in _events(store, run_id) if e["kind"] == "done"] == ["Run cancelled."]
    # the first close that failed ends the task with its failure, which a supervisor reads by type (as an unshielded
    # close always did); a later one is logged by type; no message is logged anywhere
    assert isinstance(failure, RuntimeError)
    assert "ValueError" in caplog.text
    assert "secret.example" not in caplog.text and "must not be logged" not in caplog.text


def test_a_cancel_an_await_swallowed_can_be_issued_again_until_the_close_begins(settings, store, monkeypatch):
    """Only the close makes a cancel a no-op. A cancel before it can land in an await that swallows it (a third-party
    library's), and the next one — the visitor again, the supervisor's watchdog (tenancy ``_watchdog``, which cancels
    the task by hand only when the engine answers False) — must reach the task, not wait for ``_abandon`` a minute
    later to take the run off the books (review B3 M-1)."""
    swallowed: list[bool] = []

    async def swallowing(ctx, website):
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            swallowed.append(True)              # eaten, as a careless library does
        await asyncio.Event().wait()
    monkeypatch.setattr(engine_module, "crawl_seller", swallowing)

    async def scenario() -> tuple[list[bool], bool]:
        engine = Engine(settings, store)
        run_id = engine.start("nordlys.example", RunOptions())
        await asyncio.sleep(0.05)
        task = engine.handles[run_id].task
        answers = [engine.cancel(run_id)]
        await asyncio.sleep(0.05)
        assert swallowed and not task.done()
        answers.append(engine.cancel(run_id))                             # the watchdog's turn
        await asyncio.wait({task}, timeout=2.0)
        return answers, task.done()

    answers, ended = asyncio.run(scenario())
    assert answers == [True, True] and ended
    run_id = store.list_runs()[0]["id"]
    assert store.get_run(run_id)["status"] == "cancelled"
    assert [e["message"] for e in _events(store, run_id) if e["kind"] == "done"] == ["Run cancelled."]


# ── models.registrable_domain (REVISIONS 5 and 6) ─────────────────────────────


@pytest.mark.parametrize("raw, want", [
    ("evil.co.in", "evil.co.in"), ("acme.co.in", "acme.co.in"), ("https://www.acme.co.uk/om", "acme.co.uk"),
    ("shop.acme.com.au", "acme.com.au"), ("a.b.acme.co.jp", "acme.co.jp"), ("acme.ne.jp", "acme.ne.jp"),
    ("x.acme.com.br", "acme.com.br"), ("x.acme.com.cn", "acme.com.cn"), ("x.acme.com.tr", "acme.com.tr"),
    ("x.acme.gv.at", "gv.at"),                                       # not in the table: the last two labels, as before
    ("x.acme.ab.uk", "acme.ab.uk"),                                  # a two-letter second level under a listed ccTLD
    ("acme.se", "acme.se"), ("www.acme.se", "acme.se"), ("https://sub.acme.se:443/x", "acme.se"),
    ("http://192.0.2.1/x", "192.0.2.1"), ("http://[2001:db8::1]/", "2001:db8::1"), ("localhost", "localhost"),
    ("intranet", "intranet"),
    ("https://company.se?x=@third.example", "company.se"), ("https://user:pw@company.se/", "company.se"),
    ("https://company.se#@evil.example", "company.se"), ("company.se/path?q=@evil.example", "company.se"),
    ("info@company.se", "company.se"),
])
def test_the_registrable_domain_knows_the_common_public_suffixes_and_reads_the_host_only(raw, want):
    assert registrable_domain(raw) == want


def test_two_sites_under_one_public_suffix_are_two_sites():
    assert registrable_domain("evil.co.in") != registrable_domain("acme.co.in")
    assert registrable_domain("https://www.evil.ne.jp/") != registrable_domain("https://shop.acme.ne.jp/")
    # two subdomains of ONE registered name are one site
    assert registrable_domain("https://evil.example.co.uk/") == registrable_domain("https://acme.example.co.uk/")


def test_an_erasure_made_before_the_suffix_table_still_holds(store):
    """Until the table, "acme.co.in" read as "co.in", and an erasure was hashed with that reading: it must still
    stop the person from being collected at the company now that the domain reads as "acme.co.in"."""
    legacy = store._digest(store._pepper, "karin lindqvist", "co.in")
    store._run("INSERT INTO erasure_index(hash,created_at) VALUES(?,?)", (legacy, "2026-09-01T00:00:00+00:00"))
    assert store.is_erased("Karin Lindqvist", "https://www.acme.co.in/om")
    assert not store.is_erased("Karin Lindqvist", "acme.se")


def test_an_erasure_made_now_reaches_a_result_stored_before_the_suffix_table(store):
    """Review B3 M-2: a result stored before the table names acme.co.in's company "co.in"; an erasure made now for
    (the person, acme.co.in) takes her out of it — the person record and what the result says about the company —
    and leaves the same name at another company alone."""
    store.create_run(RUN, "https://nordlys.example", {})
    store.update_run(RUN, status="done", result_json={
        "leads": [{"company": {"domain": "co.in"}, "person": {"name": "Karin Lindqvist"}, "buying_group": []},
                  {"company": {"domain": "acme.se"}, "person": {"name": "Karin Lindqvist"}, "buying_group": []}],
        "rejected": [{"company_name": "Acme", "domain": "co.in", "reason": "Karin Lindqvist avböjde", "evidence": []}]})
    report = store.erase_person_report("Karin Lindqvist", "https://www.acme.co.in/")
    result = store.get_run(RUN)["result"]
    person = {lead["company"]["domain"]: lead["person"] for lead in result["leads"]}
    assert report["people_removed"] == 1 and person == {"co.in": None, "acme.se": {"name": "Karin Lindqvist"}}
    assert "Karin" not in json.dumps(result["rejected"])


def test_deleting_a_list_blanks_the_searches_its_runs_asked_about_its_entries(store):
    """Review B3 M-7: a query the provider formed from an uploaded list, or one asked about a listed company, carries
    the entry (REVISION 8 stores queries verbatim); deleting the list blanks it in the runs that chose the list, and
    nowhere else."""
    listing = store.add_document(name="mal.csv", kind="targets", doc_type="csv", size=9, sha256="a" * 64,
                                 text="Hallsta Verkstad AB\nKund Ett AB")
    for run_id, chosen in (("r1", [listing["id"]]), ("r2", [])):
        store.create_run(run_id, "https://nordlys.example", {})
        store.set_run_extras(run_id, {"document_ids": chosen})
        store.add_source(run_id, "query", lane="web_search", engine="provider_search", tier="paid",
                         query="The official website of each of these companies: Hallsta Verkstad AB, Kund Ett AB")
        store.add_source(run_id, "query", lane="news", engine="searxng", tier="free", query='"kund ett ab" nyheter')
        store.add_source(run_id, "query", lane="web_search", engine="searxng", tier="free", query="svetsverkstäder")
    store.delete_document(listing["id"])
    assert [r["query"] for r in _rows(store, "r1")] == ["", "", "svetsverkstäder"]
    assert [r["query"] for r in _rows(store, "r2")][1] == '"kund ett ab" nyheter'          # a run that never chose it


# ── 4. the seller's site ─────────────────────────────────────────────────────


def test_the_sellers_spider_pages_are_recorded_in_the_website_lane(settings, store, monkeypatch):
    from phiuto import crawl, understand

    async def fake_crawl(start_url, domain, **_kw):
        paragraphs = "".join(f"<p>Nordlys hjälper tillverkare i län {n} med hållbarhetsrapporter.</p>" for n in range(10))
        return [{"url": "https://nordlys.example/om-oss", "status": 200,
                 "html": "<html><body><main>" + paragraphs + "</main></body></html>"},
                {"url": "https://nordlys.example/huge", "status": 200, "html": "<i>" * 70_000}]
    monkeypatch.setattr(crawl, "crawl_site", fake_crawl)

    home = (FIXTURE_WEB / "nordlys.example" / "index.html").read_text(encoding="utf-8")

    class Proxied(_FakeScraper):
        async def http(self, url: str, *, stealth: bool = False) -> Fetched:
            return Fetched(status=200, final_url=url, html=home, content_type="text/html")

        async def egress_proxy_url(self, kind: str = "http") -> str:
            return "http://127.0.0.1:9"
    gw = Gateway(settings, store, scraper=Proxied(rendered=Fetched(status=200, final_url="", html="")),
                 trust_transport=True)
    gw._robots_allows = _always
    ctx = _ctx(settings, store, gw=gw, seller_crawl_pages=5)
    gw.on_fetch = ctx.record_fetch
    pages = asyncio.run(understand.crawl_seller(ctx, "https://nordlys.example/"))
    assert [p.final_url for p in pages][:2] == ["https://nordlys.example/", "https://nordlys.example/om-oss"]
    rows = _rows(store)
    assert all(r["lane"] == "website" and r["meta"].get("role") == "seller" for r in rows)
    assert [(r["url"], r["outcome"]) for r in rows] == [("https://nordlys.example/", "ok"),
                                                        ("https://nordlys.example/om-oss", "ok"),
                                                        ("https://nordlys.example/huge", "too_large")]
    assert rows[1]["meta"].get("spider") is True and rows[1]["tier"] == "http"          # the tier it is (review M-9)
