"""The studies of the seller's market and the lanes of the provenance record (architecture plan WP15; task R4; ledger
Rulings 8, 22, 33, 46; B4 REVISION 7): ONE lane table every reader asks, and ONE runner every study goes through — its
lane, its one ``study`` event, its soft failure, its person scope, and a lane the record keeps.

Offline: stand-in studies, a real store and context, a real meter; no network, no key. Every name below is invented."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import logging
from pathlib import Path
from typing import Any, get_args

import pytest

from phiuto import lanes, publicview, studies
from phiuto.config import Settings
from phiuto.context import Ctx, source_lane
from phiuto.engine import Engine
from phiuto.gateway import Gateway, fixture_transport
from phiuto.lanes import LANE_POLICY, Lane, LanePolicy
from phiuto.llm import BudgetExceeded, LLMFatal, Meter, OutOfTime
from phiuto.models import GoalSpec, ModelField, ProductModel, Study, StudyItem
from phiuto.provenance import say_study
from phiuto.store import SOURCE_LANES, Store
from phiuto.studies import RUN_STUDIES, run_studies
from phiuto.studies.hackernews import hackernews_study
from phiuto.studies.reddit import reddit_study

WEB = Path(__file__).parent / "fixtures" / "web"
MODEL = ProductModel(seller_name="Nordlys", seller_domain="nordlys.example",
                     offer=ModelField(value="CSRD reporting software"),
                     category=ModelField(value="Sustainability reporting software"))
GOAL = GoalSpec(statement="Mid-sized manufacturers in Sweden", geographies=["Sweden"])
# the lanes a visitor's sources explorer knows, and the four the market studies and the extras add (R4 brief)
LANES = {"website", "registers", "job_ads", "web_search", "news", "linkedin", "reddit", "filings", "tech",
         "hackernews", "visibility", "statistics", "archive"}


class _Model:
    """What the runner reads of the run's model: its meter."""

    def __init__(self, settings: Settings, budget: float = 5.0) -> None:
        self.meter = Meter(budget_eur=budget, settings=settings)
        self.provenance_sink = None


def _ctx(tmp_path: Path, *, budget: float = 5.0, **over: Any) -> Ctx:
    settings = Settings(**{"offline": True, "data_dir": tmp_path, "per_domain_interval_s": 0.0, **over})
    store = Store(settings.db_path)
    store.create_run("t", "nordlys.example", {})
    gw = Gateway(settings, store, transport=fixture_transport(WEB), trust_transport=True)
    ctx = Ctx(run_id="t", s=settings, store=store, gw=gw, llm=_Model(settings, budget))
    Engine._record_sources(ctx)
    return ctx


def _events(ctx: Ctx, kind: str) -> list[dict[str, Any]]:
    return [e for e in ctx.store.events_after(ctx.run_id, 0) if e["kind"] == kind]


def _found(n_hits: int = 3, source: str = "search") -> Study:
    return Study(study="reddit", source=source, n_queries=1, n_hits=n_hits,
                 top=[StudyItem(title="Spreadsheets or software for CSRD?", url="https://forum.example/t/1")])


class _Stand:
    """A stand-in study: it records what it read, says its own event when asked to, then answers or raises."""

    def __init__(self, answer: Any = None, *, says: str = "", records: bool = True) -> None:
        self.answer, self.says, self.records = answer, says, records
        self.calls = 0
        self.lanes: list[str] = []

    async def __call__(self, ctx: Ctx, model: ProductModel, goal: GoalSpec) -> Study | None:
        self.calls += 1
        self.lanes.append(source_lane.get())
        if self.records:
            ctx.record_source("query", engine="stand_in", tier="free", query="sustainability reporting software")
            ctx.record_source("hit", engine="stand_in", tier="free", url="https://forum.example/t/1",
                              title="Spreadsheets or software for CSRD?")
        if self.says:
            say_study(ctx, self.says, "stand_in_api", 7, "", "The stand-in read seven threads.")
        if isinstance(self.answer, BaseException):
            raise self.answer
        return self.answer


def _register(monkeypatch, *entries: tuple[str, Any]) -> None:
    monkeypatch.setattr(studies, "RUN_STUDIES", tuple(entries))


def go(coro):
    return asyncio.run(coro)


# ── 1. one lane table ────────────────────────────────────────────────────────


def test_every_lane_has_one_policy_and_every_policy_one_lane():
    assert set(LANE_POLICY) == set(get_args(Lane))
    assert all(isinstance(policy, LanePolicy) for policy in LANE_POLICY.values())


def test_the_lanes_are_the_studies_a_visitor_sees_and_the_four_the_market_studies_and_extras_add():
    assert set(get_args(Lane)) == LANES


def test_a_new_lanes_rows_are_other_peoples_words_until_its_task_decides_otherwise():
    """C3 (Hacker News) and C4 (AI visibility) read strangers' titles and a search model's answers; the extras' archive
    lane is a third party's copy of a company page (X1, INTEGRATION-extras §4). X1 decided statistics otherwise
    (``tests/test_extras_seam.py`` pins it)."""
    for name in ("hackernews", "visibility", "archive"):
        assert LANE_POLICY[name] == LanePolicy(snippet_public=False, title_name_filtered=True, person_scope=False), name


def test_only_company_data_serves_its_snippet_every_title_but_phiutos_own_passes_the_name_net_and_no_lane_is_a_persons():
    # Ruling 22: registers, job ads, tech stacks and the companies' own pages are company data
    assert {name for name, p in LANE_POLICY.items() if p.snippet_public} == {"registers", "job_ads", "tech", "website"}
    # B4 REVISION 7: a register can list a sole trader and a team page's title names its people — no lane is exempt
    # but the extras' official statistics, whose titles are Phiuto's own publisher-and-dataset labels (X1, §4)
    assert {name for name, p in LANE_POLICY.items() if not p.title_name_filtered} == {"statistics"}
    # Ruling 33: a person's scope is set by the SEAM that looks for one, not by a lane; a scout names nobody
    assert not any(p.person_scope for p in LANE_POLICY.values())


def test_the_studies_package_is_where_the_table_is_read_from_and_the_leaf_is_where_it_is_written():
    assert studies.LANE_POLICY is lanes.LANE_POLICY and studies.Lane is lanes.Lane
    assert studies.LanePolicy is lanes.LanePolicy


# ── 2. what reads it: the record, the public explorer ────────────────────────


def test_the_record_keeps_every_lane_of_the_table(tmp_path):
    """Retention and erasure reach every row the record holds; the record's lanes are the table's — the extras'
    statistics and archive too since X1 (``extras.route`` files their rows there once both vocabularies list them)."""
    assert SOURCE_LANES == set(LANE_POLICY)
    store = Store(tmp_path / "p.sqlite3")
    store.create_run("r", "nordlys.example", {})
    for name in ("hackernews", "visibility", "statistics", "archive"):
        assert store.add_source("r", "hit", lane=name, engine="stand_in", url="https://forum.example/") > 0
    with pytest.raises(ValueError):
        store.add_source("r", "hit", lane="people_pages", engine="stand_in", url="https://stats.example/")


def _row(lane_name: str, title: str, snippet: str) -> dict[str, Any]:
    return {"seq": 1, "ts": "t", "kind": "hit", "lane": lane_name, "engine": "searxng", "tier": "free", "query": "",
            "url": "https://hallsta-verkstad.example/om", "title": title, "snippet": snippet, "outcome": "",
            "bytes": 0, "meta": {}}


def test_the_public_explorer_serves_a_snippet_where_the_table_says_so_and_nowhere_else(monkeypatch):
    for name in sorted(SOURCE_LANES):
        shown = publicview.public_source(_row(name, "Hallsta Verkstad AB", "Vi svetsar detaljer i Västerås."))
        assert (shown["snippet"] == "Vi svetsar detaljer i Västerås.") is LANE_POLICY[name].snippet_public, name
    monkeypatch.setitem(LANE_POLICY, "news", LanePolicy(snippet_public=True, title_name_filtered=True,
                                                        person_scope=False))
    assert publicview.public_source(_row("news", "Hallsta Verkstad AB", "Ny fabrik."))["snippet"] == "Ny fabrik."


def test_the_public_explorer_reads_a_lanes_titles_through_the_name_net_because_the_table_says_so(monkeypatch):
    named = _row("website", "Team — Olle Provsson, VD", "")
    assert publicview.public_source(named)["title"] == ""
    monkeypatch.setitem(LANE_POLICY, "website", LanePolicy(snippet_public=True, title_name_filtered=False,
                                                           person_scope=False))
    assert publicview.public_source(named)["title"] == "Team — Olle Provsson, VD"


# ── 3. the registry ──────────────────────────────────────────────────────────


def test_the_studies_are_registered_once_each_under_a_lane_the_record_keeps():
    assert isinstance(RUN_STUDIES, tuple)
    names = [name for name, _study in RUN_STUDIES]
    assert names == ["reddit", "hackernews"] and RUN_STUDIES[0][1] is reddit_study
    assert RUN_STUDIES[1][1] is hackernews_study
    assert len(set(names)) == len(names) and set(names) <= SOURCE_LANES and set(names) <= set(LANE_POLICY)


def test_the_reddit_study_lives_in_the_studies_package_and_nowhere_else():
    assert importlib.util.find_spec("phiuto.studies.reddit") is not None
    assert importlib.util.find_spec("phiuto.reddit") is None


# ── 4. the runner ────────────────────────────────────────────────────────────


def test_a_study_files_what_it_reads_under_its_own_lane_and_the_lane_ends_with_it(tmp_path, monkeypatch):
    stand = _Stand(_found())
    _register(monkeypatch, ("hackernews", stand))
    ctx = _ctx(tmp_path)
    got = go(run_studies(ctx, MODEL, GOAL))
    assert got == {"hackernews": _found()} and stand.lanes == ["hackernews"]
    rows = ctx.store.sources_after("t", 0)
    assert [(r["kind"], r["lane"]) for r in rows] == [("query", "hackernews"), ("hit", "hackernews")]
    assert source_lane.get() == ""


def test_a_study_that_answered_without_saying_so_gets_the_runners_one_event(tmp_path, monkeypatch):
    _register(monkeypatch, ("hackernews", _Stand(_found(n_hits=3, source="api"))))
    ctx = _ctx(tmp_path)
    go(run_studies(ctx, MODEL, GOAL))
    (said,) = _events(ctx, "study")
    assert said["data"] == {"study": "hackernews", "engine": "api", "n_hits": 3, "company": ""}
    assert said["message"] == "The hackernews study read 3 results."
    shown = publicview.public_event(said)
    assert shown is not None and shown["data"] == said["data"] and shown["message"] == ""


def test_a_study_that_said_its_own_event_is_not_announced_twice(tmp_path, monkeypatch):
    _register(monkeypatch, ("hackernews", _Stand(_found(), says="hackernews")))
    ctx = _ctx(tmp_path)
    go(run_studies(ctx, MODEL, GOAL))
    assert [e["data"] for e in _events(ctx, "study")] == [
        {"study": "hackernews", "engine": "stand_in_api", "n_hits": 7, "company": ""}]


def test_a_study_that_could_ask_nothing_says_nothing(tmp_path, monkeypatch):
    """Ruling 8: a lane that did not run is 'not run in this scout', never 'nothing found'."""
    _register(monkeypatch, ("hackernews", _Stand(None, records=False)))
    ctx = _ctx(tmp_path)
    assert go(run_studies(ctx, MODEL, GOAL)) == {}
    assert not _events(ctx, "study") and not _events(ctx, "warn")


def test_a_studys_failure_costs_that_study_one_warn_by_type_and_the_next_study_still_runs(tmp_path, monkeypatch):
    broken, after = _Stand(ValueError("Anna Svensson's thread could not be parsed")), _Stand(_found())
    _register(monkeypatch, ("hackernews", broken), ("visibility", after))
    ctx = _ctx(tmp_path)
    assert go(run_studies(ctx, MODEL, GOAL)) == {"visibility": _found()}
    assert [e["message"] for e in _events(ctx, "warn")] == ["The Hackernews study could not be completed: ValueError"]
    assert "Anna" not in json.dumps(ctx.store.events_after("t", 0), ensure_ascii=False)
    assert after.calls == 1 and after.lanes == ["visibility"]


@pytest.mark.parametrize("stop", [BudgetExceeded("budget ceiling reached"), OutOfTime("the scout's time is up")])
def test_a_budget_or_clock_stop_ends_the_studies_there_and_keeps_those_done(tmp_path, monkeypatch, stop):
    first, stopped, never = _Stand(_found()), _Stand(stop), _Stand(_found())
    _register(monkeypatch, ("reddit", first), ("hackernews", stopped), ("visibility", never))
    ctx = _ctx(tmp_path)
    assert go(run_studies(ctx, MODEL, GOAL)) == {"reddit": _found()}
    assert (first.calls, stopped.calls, never.calls) == (1, 1, 0)
    assert not _events(ctx, "warn"), "the run's stop is not the study's failure"
    assert [e["data"]["study"] for e in _events(ctx, "study")] == ["reddit"]


def test_a_refused_key_ends_the_run_as_anywhere(tmp_path, monkeypatch):
    after = _Stand(_found())
    _register(monkeypatch, ("hackernews", _Stand(LLMFatal("the key was refused (401)"))), ("visibility", after))
    with pytest.raises(LLMFatal):
        go(run_studies(_ctx(tmp_path), MODEL, GOAL))
    assert after.calls == 0


def test_a_run_whose_budget_is_spent_starts_no_study(tmp_path, monkeypatch):
    stand = _Stand(_found())
    _register(monkeypatch, ("hackernews", stand))
    ctx = _ctx(tmp_path, budget=0.0)
    assert go(run_studies(ctx, MODEL, GOAL)) == {} and stand.calls == 0


def test_a_lane_that_looks_for_people_keeps_the_addresses_of_what_its_study_read_and_nothing_else(tmp_path,
                                                                                                   monkeypatch):
    monkeypatch.setitem(LANE_POLICY, "hackernews", LanePolicy(snippet_public=False, title_name_filtered=True,
                                                              person_scope=True))
    _register(monkeypatch, ("hackernews", _Stand(_found())))
    ctx = _ctx(tmp_path)
    go(run_studies(ctx, MODEL, GOAL))
    rows = ctx.store.sources_after("t", 0)
    assert rows and all(r["meta"].get("redacted") is True and r["query"] == r["title"] == "" for r in rows)
    assert [r["url"] for r in rows if r["kind"] == "hit"] == ["https://forum.example/t/1"]


def test_a_study_whose_lane_the_record_does_not_keep_is_not_run(tmp_path, monkeypatch, caplog):
    """Ruling 46: what a study reads is filed, swept and erased with the run's other sources — a study whose rows the
    record would refuse is a registry defect, and its results would stand on no source a visitor could open."""
    unkept, kept = _Stand(_found()), _Stand(_found())
    _register(monkeypatch, ("statistics", unkept), ("hackernews", kept))
    # every lane of the table is in the record since X1: a record that has lost one is the defect the runner guards
    monkeypatch.setattr(studies, "SOURCE_LANES", SOURCE_LANES - {"statistics"})
    ctx = _ctx(tmp_path)
    with caplog.at_level(logging.ERROR, logger="phiuto.studies"):
        assert go(run_studies(ctx, MODEL, GOAL)) == {"hackernews": _found()}
    assert unkept.calls == 0 and kept.calls == 1
    assert any("statistics" in r.getMessage() for r in caplog.records if r.name == "phiuto.studies")


# ── 5. the engine studies the market through the runner ──────────────────────


@pytest.mark.parametrize("visitor", [True, False])
def test_the_engine_studies_the_market_through_the_runner(settings, run_engine, monkeypatch, visitor):
    """A public scout's pages are the only place a study or the market card is shown: a seller's own run buys neither."""
    settings.visitor, settings.linkedin_company_lookup = visitor, False
    stand = _Stand(_found(n_hits=1, source="api"))
    _register(monkeypatch, ("reddit", reddit_study), ("hackernews", stand))
    carded: list[str] = []
    real = Engine._start_market
    monkeypatch.setattr(Engine, "_start_market",
                        staticmethod(lambda ctx, *args: carded.append(ctx.run_id) or real(ctx, *args)))
    run, result = run_engine(n_leads=2)
    if not visitor:
        assert (result.studies, stand.lanes, carded) == ({}, [], [])
        return
    assert set(result.studies) == {"reddit", "hackernews"} and stand.lanes == ["hackernews"] and carded == [run["id"]]
    assert result.studies["hackernews"] == _found(n_hits=1, source="api")
    said = [e["data"] for e in run["events"] if e["kind"] == "study" and e["data"]["study"] == "hackernews"]
    assert said == [{"study": "hackernews", "engine": "api", "n_hits": 1, "company": ""}]
