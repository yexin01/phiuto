"""Money and time where nobody measured them: what a continuation may offer of a run that stopped, what the thorough
search does to later estimates, what an estimate says about a paid search it does not price, and two processes reaching
for the last of a day's ceiling. Offline, on the synthetic web."""

from __future__ import annotations

import asyncio
import json
import threading
from contextlib import suppress
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

import phiuto.engine as engine_module
import phiuto.tenancy as tenancy
from phiuto import continuation, history
from phiuto.control import reserve_workspace_spend, spend_window, workspace_run_cost
from phiuto.hosting import Hosting
from phiuto.models import GoalSpec, RunOptions, now_iso
from phiuto.peoplesearch import RunPeople
from phiuto.plan import preview_of_remainder
from phiuto.searchapis import KeyedSearch
from phiuto.sources import Sources
from phiuto.store import Store
from phiuto.tenancy import RunRefused, Runs, Workspaces
from phiuto.websearch import WebResult
from tests.conftest import SITE
from tests.test_continuation import Session, _reading
from tests.test_discover import PLAN, LadderLLM

LOCAL = "local"
RUN = "aaaaaaaaaaaa"
NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


def _offer(store: Store, settings, run_id: str) -> dict:
    offer = continuation.offer(store, store.get_run(run_id), settings, workspace_run_cost(store, run_id))
    assert offer is not None
    return offer


# ── a run that stopped before anything said what it had used ─────────────────


def _died(store: Store, *, reserved: bool, result: dict | None = None) -> dict:
    """What a process that was killed leaves behind, once the next boot has closed the run."""
    store.create_run(RUN, "https://nordlys.example", RunOptions(budget_eur=4.0, max_minutes=20).model_dump())
    if reserved:        # as ``Runs.start``; a terminal run reserves nothing
        reserve_workspace_spend(store, RUN, 4.0, datetime.now(timezone.utc))
    store.update_run(RUN, status="running", stage="find", model_json={"m": 1}, goal_json={"n_leads": 8},
                     plan_json={"p": 1}, **({"result_json": result} if result else {}))
    store.reconcile_interrupted()
    return store.get_run(RUN)


@pytest.mark.parametrize("reserved", [True, False])
@pytest.mark.parametrize("result", [None, {"total_cost_eur": 0.4, "elapsed_seconds": 60.0}])     # or one snapshot
def test_a_run_that_died_is_offered_nothing_of_what_nobody_measured(settings, store, reserved, result):
    run = _died(store, reserved=reserved, result=result)
    assert run["status"] == "interrupted"
    offer = _offer(store, settings, RUN)
    assert (offer["budget_eur"], offer["max_minutes"]) == (0.0, 0.0)

    def options(**said):
        return continuation.options_for(run, settings, ledger_eur=workspace_run_cost(store, RUN), review=False,
                                        **{"budget_eur": None, "max_minutes": None, **said})

    with pytest.raises(continuation.NotContinuable, match="budget_eur"):
        options(max_minutes=5.0)
    with pytest.raises(continuation.NotContinuable, match="max_minutes"):
        options(budget_eur=1.0)
    said = options(budget_eur=1.0, max_minutes=5.0)
    assert (said.budget_eur, said.max_minutes) == (1.0, 5.0)


def _search_that_stops(monkeypatch, *, fails: bool) -> asyncio.Event:
    """The run's first search after its plan: ten minutes in, it breaks or never returns. No result is written yet."""
    real = engine_module.Discovery.wave
    reached = asyncio.Event()

    async def wave(self, number, *args, **kwargs):
        if number == 0:
            return await real(self, number, *args, **kwargs)
        self.ctx.started -= 600
        reached.set()
        if fails:
            raise RuntimeError("the search broke")
        await asyncio.sleep(3600)

    monkeypatch.setattr(engine_module.Discovery, "wave", wave)
    return reached


@pytest.mark.parametrize(("how", "status"), [("cancel", "cancelled"), ("fail", "failed"), ("shutdown", "interrupted")])
def test_a_run_stopped_during_its_first_search_is_not_offered_the_minutes_it_used(settings, monkeypatch, how, status):
    async def body():
        s = Session(settings)
        reached = _search_that_stops(monkeypatch, fails=how == "fail")
        run_id = s.runs.start(LOCAL, SITE, RunOptions(n_leads=8, budget_eur=4.0, max_minutes=20))
        await asyncio.wait_for(reached.wait(), 30)
        if how == "cancel":
            assert s.runs.cancel(LOCAL, run_id)
        elif how == "shutdown":
            await s.runs.shutdown()
        await s.runs.wait(run_id)
        store = Store(settings.db_path)
        run = store.get_run(run_id)
        assert run["status"] == status and not run["result"], "nothing had been written of the result"
        offer = _offer(store, settings, run_id)
        await s.runs.shutdown()
        return offer

    offer = asyncio.run(body())
    assert 9.0 < offer["max_minutes"] <= 10.0
    assert 0 < offer["budget_eur"] < 4.0, "the calls made before the stop are not offered again"


def test_a_terminal_run_cancelled_before_any_result_is_not_offered_its_whole_budget(settings, store, monkeypatch):
    async def body():
        engine = engine_module.Engine(settings, store)     # as ``phiuto run``: no spend ledger row
        reached = _search_that_stops(monkeypatch, fails=False)
        run_id = engine.start(SITE, RunOptions(n_leads=8, budget_eur=4.0, max_minutes=20))
        await asyncio.wait_for(reached.wait(), 30)
        task = engine.handles[run_id].task
        engine.cancel(run_id)
        with suppress(asyncio.CancelledError):
            await task
        return run_id

    run_id = asyncio.run(body())
    assert workspace_run_cost(store, run_id) is None
    offer = _offer(store, settings, run_id)
    assert 0 < offer["budget_eur"] < 4.0 and 9.0 < offer["max_minutes"] <= 10.0


# ── the thorough search prices no later run ──────────────────────────────────


def _records(store: Store, deep_eur: float) -> None:
    store.write("DELETE FROM run_records")
    store.write("DELETE FROM seam_costs")
    planned = {"seed_query": 4, "assess": 40, "people": 20, "signals": 15, "approach": 10, "study_themes": 1,
               "study_search": 0}
    for i in range(6):
        run_id = f"{i:012x}"
        store.write("INSERT INTO run_records(run_id,ts,offline,comparable,planned_json,manifest,manifest_json) "
                    "VALUES(?,?,0,1,?,'','{}')", (run_id, now_iso(), json.dumps(planned)))
        for seam, eur in (("seed.search", 0.24), *((("seed.deep", deep_eur),) if deep_eur else ())):
            store.write("INSERT INTO seam_costs(run_id,ts,seam,calls,cost_eur,unit,units) VALUES(?,?,?,?,?,?,?)",
                        (run_id, now_iso(), seam, 4, eur, "searches asked", 4))


def test_the_thorough_search_of_earlier_runs_prices_no_ordinary_search(settings, store):
    settings = replace(settings, offline=False)
    _records(store, 0.0)
    ordinary = history.unit_costs(store, settings).units
    _records(store, 1.5)                    # the same runs with the thorough-search box ticked
    assert history.unit_costs(store, settings).units == ordinary


def test_a_thorough_run_corrects_no_whole_run_estimate(store):
    for i in range(3):
        run_id = f"{i:012x}"
        store.create_run(run_id, "https://nordlys.example", {"thorough": True})
        store.update_run(run_id, status="done", plan_json={"preview": {"est_cost_eur": 0.5, "est_minutes": 5.0}},
                         result_json={"leads": [], "elapsed_seconds": 900,
                                      "rejected": [{"company_name": "A", "domain": "a.example", "stage": "criteria"}],
                                      "costs": [{"seam": "seed.search", "est_eur": 0.5},
                                                {"seam": "seed.deep", "est_eur": 1.5}],
                                      "gap_report": {"termination": "goal_satisfied"}})
    assert store.estimate_calibration() == (1.0, 1.0)


# ── what the estimate does not price, it says ────────────────────────────────


class _Keyed:
    name = "linkup"

    async def search(self, _query: str, **_kw) -> list[WebResult]:
        return [WebResult(url="https://betald.example/", title="Betald AB", engines=("linkup",))]

    async def aclose(self) -> None: ...


def _keyed(monkeypatch, paid_search: str = "fallback") -> None:
    """A provider the operator holds a key for, and a model that answers the one call that plans its queries."""
    monkeypatch.setattr(engine_module, "make_llm", lambda s, budget: LadderLLM(s, budget, {"plan.discovery": PLAN}))
    monkeypatch.setattr(engine_module, "make_sources", lambda _s, _store: Sources(
        keyed=KeyedSearch([(_Keyed(), 0.01)], cap=60), paid_search=paid_search))


def _narrative(run_engine, **options) -> str:
    run, _result = run_engine(n_leads=8, **options)
    return run["plan"]["preview"]["narrative"]


def test_the_estimate_says_what_a_keyed_search_may_add(run_engine, monkeypatch):
    _keyed(monkeypatch)
    run, result = run_engine(n_leads=8)
    assert any(line.seam == "search.linkup" and line.est_eur > 0 for line in result.costs), "the run is billed for it"
    said = run["plan"]["preview"]["narrative"]
    assert "Keyed web search (Linkup)" in said and "up to €0.60" in said


def test_the_estimate_promises_no_more_keyed_search_than_the_budget_holds(run_engine, monkeypatch):
    _keyed(monkeypatch)
    assert "up to €0.50" in _narrative(run_engine, budget_eur=0.5)


def test_nothing_is_said_of_a_keyed_search_that_will_not_be_asked(run_engine, monkeypatch):
    _keyed(monkeypatch, paid_search="never")
    assert "Keyed" not in _narrative(run_engine)


class _Broker:
    name = "treg"

    async def find(self, *_args, **_kw) -> list:
        return []

    async def aclose(self) -> None: ...


def test_the_estimate_says_a_people_data_lookup_is_not_in_it(run_engine, monkeypatch):
    monkeypatch.setattr(engine_module, "make_sources", lambda _s, _store: Sources(
        people=RunPeople(_Broker(), eur_per_hit=0.01)))
    assert "people-data lookup (Treg) is paid per answer" in _narrative(run_engine)


def test_the_estimate_says_the_thorough_search_is_not_in_it(run_engine):
    assert "thorough search you asked for is not priced" in _narrative(run_engine, thorough=True)
    assert "thorough" not in _narrative(run_engine, include_seen=True)


def test_a_continuation_estimate_says_it_too(settings, monkeypatch):
    settings.company_concurrency = 1
    _keyed(monkeypatch)

    async def body():
        s = Session(settings)
        _reading(monkeypatch, stop_after=1)
        old_id = s.runs.start(LOCAL, SITE, RunOptions(n_leads=8))
        await s.finish(old_id)
        _reading(monkeypatch)
        new_run, _new = await s.finish(s.runs.continue_run(LOCAL, old_id))
        await s.runs.shutdown()
        return new_run["plan"]["preview"]["narrative"]

    said = asyncio.run(body())
    assert "carried over" in said and "Keyed web search (Linkup)" in said
    met = preview_of_remainder(GoalSpec(statement="Find them", n_leads=3), carried=3, held=0, undrafted=0,
                               candidate_multiplier=4, note="Keyed. ")
    assert "Keyed" not in met.narrative, "the goal is met by what is carried: nothing will be searched for"


# ── two processes and the last of a ceiling ──────────────────────────────────


@pytest.mark.parametrize("first", ["run", "call"])
def test_two_processes_cannot_both_take_the_last_of_a_day_ceiling(settings, monkeypatch, first):
    settings = replace(settings, day_eur=4.0, budget_eur=4.0)

    def process() -> tuple[Runs, Store]:        # its own supervisor and connection, as a terminal beside a server
        workspaces = Workspaces(settings, Hosting())
        return Runs(workspaces, settings, Hosting(), clock=lambda: NOW), workspaces.store_for(LOCAL)

    here, mine = process()
    there, theirs = process()
    refused: list[str] = []

    def other() -> None:
        try:
            there.hold_call(theirs, "theirs", 4.0)
        except RunRefused as exc:
            refused.append(exc.code)

    looking = tenancy.over_ceiling
    elsewhere = threading.Thread(target=other)

    def between_check_and_row(*args, **kwargs):
        answer = looking(*args, **kwargs)
        if elsewhere.ident is None:             # the first look only: the other process comes in right after it
            elsewhere.start()
            elsewhere.join(1.0)                 # a ceiling taken inside one write keeps it waiting here
        return answer

    monkeypatch.setattr(tenancy, "over_ceiling", between_check_and_row)

    async def body():
        outcome = ""
        try:
            if first == "run":
                here.start(LOCAL, SITE, RunOptions(n_leads=1))
            else:
                here.hold_call(mine, "mine", 4.0)
        except RunRefused as exc:
            outcome = exc.code
        elsewhere.join(30)
        held = spend_window(mine, NOW + timedelta(seconds=1))[0]
        if outcome:                             # a refused start leaves nothing to run
            for run in mine.list_runs():
                await here.wait(run["id"])      # its task is cancelled before the first step, then closed
            assert not [r for r in mine.list_runs() if r["status"] in ("queued", "running")]
        await here.shutdown()
        return outcome, held

    outcome, held = asyncio.run(body())
    assert [outcome, *refused].count("spend_ceiling") == 1 and held <= 4.0
