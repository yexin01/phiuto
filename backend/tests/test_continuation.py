"""A stopped run is continued without paying again for what it learned (``phiuto/continuation.py``), a company that
failed for a passing reason is read once more, and a workspace has spending ceilings larger than one run. Offline, on
the synthetic web."""

from __future__ import annotations

import asyncio
import csv
import io
import json
from datetime import datetime, timezone
from types import SimpleNamespace

import httpx
import pytest
from openai import APIStatusError, BadRequestError, RateLimitError

import phiuto.config as config
import phiuto.discover as discover_module
import phiuto.engine as engine_module
import phiuto.gateway as gateway_module
import phiuto.offline as offline
from phiuto import continuation, memory
from phiuto.control import over_ceiling, reserve_workspace_spend, spend_window
from phiuto.deliver import to_csv
from phiuto.gateway import FetchResult, Gateway
from phiuto.hosting import Hosting
from phiuto.llm import BudgetExceeded, LLMUnavailable, OutOfTime
from phiuto.models import Company, CriterionResult, Evidence, Lead, Rejected, RunOptions, RunResult, short_id
from phiuto.schemas import DiscoveryPlanOut, SearchQueryOut
from phiuto.searchapis import KeyedSearch
from phiuto.sources import Sources
from phiuto.sourceyield import candidates_in
from phiuto.store import Store
from phiuto.tenancy import RunRefused, Runs, Workspaces
from phiuto.websearch import RunSearch, WebResult
from tests.conftest import CSRF, SITE, await_status, hosted_config

LOCAL = "local"


@pytest.fixture
def one_at_a_time(settings):
    settings.company_concurrency = 1        # so that which companies were read before the stop is not a race
    return settings


def _reading(monkeypatch, stop_after: int | None = None) -> list[str]:
    """Every company the engine reads, in order. ``stop_after``: from then on the run's clock has run out."""
    real = _ASSESS
    read: list[str] = []

    async def assess(ctx, goal, model, company, excl):
        if stop_after is not None and len(read) >= stop_after:
            raise OutOfTime("the run's time ran out")
        read.append(company.domain)
        return await real(ctx, goal, model, company, excl)

    monkeypatch.setattr(engine_module, "assess_company", assess)
    return read


_ASSESS = engine_module.assess_company


class Session:
    """The local server's supervisor, as the API uses it, inside one event loop."""

    def __init__(self, settings, hosting: Hosting | None = None) -> None:
        hosting = hosting or Hosting()
        self.workspaces = Workspaces(settings, hosting)
        self.runs = Runs(self.workspaces, settings, hosting)
        self.store = self.workspaces.store_for(LOCAL)

    async def finish(self, run_id: str) -> tuple[dict, RunResult]:
        await self.runs.wait(run_id)
        run = self.store.get_run(run_id)
        assert run["status"] == "done", run["error"]
        return run, RunResult.model_validate(run["result"])


def _domains(result: RunResult, *, carried: bool | None = None) -> set[str]:
    return {lead.company.domain for lead in result.leads if carried is None or lead.carried is carried}


def _seams(result: RunResult) -> set[str]:
    return {line.seam for line in result.costs}


def _candidates(store: Store, run_id: str) -> set[str]:
    return {row["domain"] for row in store.rows("SELECT domain FROM run_candidates WHERE run_id=?", (run_id,))}


async def _stopped_then_continued(settings, monkeypatch, **options):
    s = Session(settings)
    read_first = _reading(monkeypatch, stop_after=4)
    old_id = s.runs.start(LOCAL, SITE, RunOptions(n_leads=8, **options))
    old_run, old = await s.finish(old_id)
    read_second = _reading(monkeypatch)
    new_id = s.runs.continue_run(LOCAL, old_id)
    new_run, new = await s.finish(new_id)
    await s.runs.shutdown()
    return s, (old_id, old_run, old, read_first), (new_id, new_run, new, read_second)


# ── 1 · continuing a stopped run ─────────────────────────────────────────────


def test_a_run_stopped_by_the_clock_is_continued_without_paying_for_it_twice(one_at_a_time, monkeypatch):
    async def body():
        s, (old_id, old_run, old, read_first), (new_id, new_run, new, read_second) = await _stopped_then_continued(
            one_at_a_time, monkeypatch)
        assert old.gap_report.termination == "wall_clock_ceiling" and old.leads
        unread = {r.domain for r in old.rejected if r.reason_code == "not_attempted"}
        assert unread and "product.model" in _seams(old)

        # the leads the stopped run delivered are delivered again, marked, and new ones beside them
        assert _domains(new, carried=True) == _domains(old)
        assert _domains(new, carried=False) and len(new.leads) > len(old.leads)
        assert all(lead.cost_eur == 0 for lead in new.leads if lead.carried)
        assert all(lead.id == short_id(new_id, lead.company.domain) for lead in new.leads)
        # nothing about the seller is read, modelled or planned a second time, and no company is read twice
        assert _seams(new).isdisjoint({"product.model", "plan.discovery", "strategy.playbook"})
        assert not set(read_first) & set(read_second)
        assert unread & set(read_second), "what the stopped run had found and not read is what is read now"
        assert new_run["model"] == old_run["model"]
        assert new_run["plan"]["seed_queries"] == old_run["plan"]["seed_queries"]
        # the old run's rejections are carried as its judgement, and are not looked up again
        turned_away = {r.domain for r in old.rejected if r.reason_code != "not_attempted"}
        assert turned_away <= {r.domain for r in new.rejected if r.carried}
        assert not turned_away & set(read_second)

        # the stopped run is as it was, but for the pointer
        after = s_store_get(s, old_id)
        assert after["extras"]["continued_by"] == new_id
        assert (after["status"], after["result"], after["updated_at"]) == (
            old_run["status"], old_run["result"], after["updated_at"])
        assert new_run["extras"]["continues"] == old_id
        assert new_run["extras"]["first_started"] == old_run["created_at"], "a chain's age is its first run's"
        with pytest.raises(continuation.NotContinuable, match="already continued"):
            s2 = Session(one_at_a_time)
            s2.runs.continue_run(LOCAL, old_id)

    def s_store_get(s, run_id):
        return Store(one_at_a_time.db_path).get_run(run_id)

    asyncio.run(body())


def test_a_carried_lead_is_not_already_delivered_to_the_run_that_carries_it(one_at_a_time, monkeypatch):
    async def body():
        s, (old_id, _r, old, _a), (new_id, _n, new, _b) = await _stopped_then_continued(one_at_a_time, monkeypatch)
        store = Store(one_at_a_time.db_path)
        remembered = {row["company_key"]: row for row in memory.companies(store)}
        assert {memory.company_key(d) for d in _domains(old)} <= set(remembered), "memory held them already"
        assert not [r for r in new.rejected if r.reason_code == "already_delivered" and r.domain in _domains(old)]
        assert _domains(old) <= _domains(new)
        # written once, by the run that delivered them; the new run writes only its own
        for domain in _domains(old):
            assert remembered[memory.company_key(domain)]["last_run_id"] == old_id
        for domain in _domains(new, carried=False):
            assert remembered[memory.company_key(domain)]["last_run_id"] == new_id

    asyncio.run(body())


def test_the_goal_met_by_what_is_carried_reads_and_searches_nothing_more(one_at_a_time, monkeypatch):
    async def body():
        s = Session(one_at_a_time)
        _reading(monkeypatch, stop_after=4)
        old_id = s.runs.start(LOCAL, SITE, RunOptions(n_leads=8))
        _run, old = await s.finish(old_id)
        store = Store(one_at_a_time.db_path)
        # as a run interrupted while it was drafting: its goal is met and it never said "done"
        counted = sum(1 for lead in old.leads if lead.person)
        options = {**store.get_run(old_id)["options"], "n_leads": counted}
        goal = {**store.get_run(old_id)["goal"], "n_leads": counted}
        store.update_run(old_id, status="interrupted", options_json=options, goal_json=goal)
        read = _reading(monkeypatch)
        _new_run, new = await s.finish(s.runs.continue_run(LOCAL, old_id))
        await s.runs.shutdown()
        assert counted and not read and "seed.search" not in _seams(new)
        assert new.gap_report.termination == "goal_satisfied" and _domains(new) == _domains(old)

    asyncio.run(body())


def test_what_discovery_returns_is_kept_with_the_run_and_leaves_with_it(one_at_a_time, monkeypatch):
    async def body():
        s = Session(one_at_a_time)
        _reading(monkeypatch, stop_after=4)
        run_id = s.runs.start(LOCAL, SITE, RunOptions(n_leads=8))
        _run, result = await s.finish(run_id)
        await s.runs.shutdown()
        return run_id, result

    run_id, result = asyncio.run(body())
    store = Store(one_at_a_time.db_path)
    held = _candidates(store, run_id)
    assert _domains(result) <= held
    assert {r.domain for r in result.rejected if r.reason_code == "not_attempted"} <= held
    assert any(row["run_id"] == run_id for row in store.export_all()["run_candidates"])
    store.sweep(payload_days=1, result_days=1, now=datetime(2099, 1, 1, tzinfo=timezone.utc))
    assert not _candidates(store, run_id)


def test_an_erased_person_leaves_the_companies_found(store):
    continuation.found(store, store_settings := _settings_for(store), "0123456789ab", [
        Company(id="a", name="Testina Provperson Konsult", domain="provperson-konsult.example",
                website="https://provperson-konsult.example/"),
        Company(id="b", name="Plåt AB", domain="plat.example", website="https://plat.example/")])
    assert store_settings and len(_candidates(store, "0123456789ab")) == 2
    store.erase_person("Testina Provperson", "provperson-konsult.example")
    rows = store.rows("SELECT domain,company_json FROM run_candidates")
    assert [row["domain"] for row in rows] == ["plat.example"]


def _settings_for(store):
    from phiuto.config import Settings
    return Settings(offline=True, data_dir=store.path.parent)


def _sole_trader() -> Company:
    return Company(id="s", name="Testina Provperson", domain="testina-provperson.example",
                   website="https://testina-provperson.example/")


def test_a_company_read_before_an_erasure_is_not_written_back_after_it(store):
    store.erase_person("Testina Provperson", "testina-provperson.example")
    continuation.found(store, _settings_for(store), "0123456789ab", [
        _sole_trader(), Company(id="b", name="Plåt AB", domain="plat.example", website="https://plat.example/")])
    assert set(_candidates(store, "0123456789ab")) == {"plat.example"}
    trader = Lead(id="s", status="company_only", rank=1, company=_sole_trader(), carried=True)
    assert continuation.to_remember(store, [trader]) == []


def test_an_erasure_during_the_plan_pause_of_a_continuation_holds(one_at_a_time, monkeypatch):
    async def body():
        s = Session(one_at_a_time)
        _reading(monkeypatch, stop_after=4)
        old_id = s.runs.start(LOCAL, SITE, RunOptions(n_leads=8))
        await s.finish(old_id)
        # found and not yet read: a sole trader; and a judgement whose words spell the same name
        continuation.found(s.store, one_at_a_time, old_id, [_sole_trader()])
        result = s.store.get_run(old_id)["result"]
        result["rejected"].append({"company_name": "Plåt AB", "domain": "plat.example", "stage": "criteria",
                                   "reason_code": "failed_hard_criterion", "reason": "Testina Provperson declined"})
        s.store.update_run(old_id, result_json=result)
        read = _reading(monkeypatch)
        new_id = s.runs.continue_run(LOCAL, old_id, review=True)
        for _ in range(2000):
            run = s.store.get_run(new_id)
            if run["status"] == "awaiting_user" and run["stage"] == "plan":
                break
            await asyncio.sleep(0.01)
        for domain in ("testina-provperson.example", "plat.example"):
            s.store.erase_person("Testina Provperson", domain)
        assert s.runs.approve(LOCAL, new_id, "plan", {})
        run, new = await s.finish(new_id)
        held = _candidates(s.store, new_id)
        await s.runs.shutdown()
        assert "testina-provperson.example" not in read
        assert "Provperson" not in str(run["result"]), "nothing held from before the pause came back"
        assert [r for r in new.rejected if r.domain == "plat.example" and r.carried], "the judgement itself stays"
        assert "testina-provperson.example" not in held

    asyncio.run(body())


def test_nothing_is_continued_while_an_erasure_is_being_carried_out(one_at_a_time, monkeypatch):
    async def body():
        s = Session(one_at_a_time)
        _reading(monkeypatch, stop_after=4)
        old_id = s.runs.start(LOCAL, SITE, RunOptions(n_leads=8))
        await s.finish(old_id)
        monkeypatch.setattr(s.workspaces, "erasing", lambda ws_id: True)
        with pytest.raises(continuation.NotContinuable, match="erasure"):
            s.runs.continue_run(LOCAL, old_id)
        assert len(s.store.list_runs()) == 1
        await s.runs.shutdown()

    asyncio.run(body())


def test_a_public_scout_keeps_no_candidates_and_is_never_continued(settings, store, tmp_path):
    company = Company(id="a", name="Plåt AB", domain="plat.example", website="https://plat.example/")
    settings.visitor = True
    continuation.found(store, settings, "0123456789ab", [company])
    assert not store.rows("SELECT 1 FROM run_candidates")

    from phiuto.hosting import Hosting
    hosting = Hosting(mode="public", public_url="https://phiuto.example", max_daily_spend_eur=10.0)

    async def body():
        runs = Runs(Workspaces(settings, hosting), settings, hosting)
        with pytest.raises(continuation.NotContinuable, match="public scout"):
            runs.continue_run("ws-anything", "0123456789ab")
        assert runs.continuation_offer(LOCAL, {"id": "0123456789ab"}) is None

    asyncio.run(body())


def test_a_run_of_another_workspace_does_not_exist_here(settings, one_at_a_time, monkeypatch):
    hosting = hosted_config(max_runs_per_workspace=2)

    async def body():
        workspaces = Workspaces(settings, hosting)
        runs = Runs(workspaces, settings, hosting)
        _reading(monkeypatch, stop_after=4)
        mine, theirs = "a" * 12, "b" * 12
        old_id = runs.start(mine, SITE, RunOptions(n_leads=8))
        await runs.wait(old_id)
        with pytest.raises(continuation.NotContinuable, match="no such run"):
            runs.continue_run(theirs, old_id)
        assert not workspaces.store_for(theirs).list_runs()
        _reading(monkeypatch)
        new_id = runs.continue_run(mine, old_id)
        await runs.wait(new_id)
        assert workspaces.store_for(mine).get_run(new_id)["status"] == "done"
        await runs.shutdown()

    asyncio.run(body())


def _stored(**over):
    run = {"id": "0123456789ab", "created_at": datetime.now(timezone.utc).isoformat(), "status": "done", "stage": "done", "model": {"m": 1}, "goal": {"n_leads": 8},
           "plan": {"p": 1}, "options": {"budget_eur": 4.0, "max_minutes": 20.0, "n_leads": 8, "thorough": True},
           "result": {"total_cost_eur": 1.234, "elapsed_seconds": 450.0, "leads": [],
                      "gap_report": {"termination": "wall_clock_ceiling"}}, "extras": {}}
    return {**run, **over}


def test_the_ceilings_of_a_continuation_are_what_the_stopped_run_did_not_spend(settings):
    run = _stored()
    assert continuation.remainder(run, settings, None) == (2.76, 12.5)
    assert continuation.remainder(run, settings, 3.5) == (0.5, 12.5), "the ledger knows of calls after the snapshot"
    options = continuation.options_for(run, settings, ledger_eur=None, budget_eur=None, max_minutes=None, review=False)
    assert (options.budget_eur, options.max_minutes, options.n_leads, options.thorough) == (2.76, 12.5, 8, False)
    said = continuation.options_for(run, settings, ledger_eur=None, budget_eur=9.0, max_minutes=30.0, review=True)
    assert (said.budget_eur, said.max_minutes, said.review) == (9.0, 30.0, True)
    spent = _stored(result={"total_cost_eur": 4.0, "elapsed_seconds": 1300.0})
    assert continuation.remainder(spent, settings, None) == (0.0, 0.0)
    for missing, given in (("budget_eur", {"budget_eur": None, "max_minutes": 5.0}),
                           ("max_minutes", {"budget_eur": 1.0, "max_minutes": None})):
        with pytest.raises(continuation.NotContinuable, match=missing):
            continuation.options_for(spent, settings, ledger_eur=None, review=False, **given)


@pytest.mark.parametrize(("over", "why"), [
    ({"status": "running"}, "has not ended"),
    ({"status": "cancelled", "stage": "plan"}, "before its plan was approved"),
    ({"status": "failed", "stage": "understand", "model": None, "goal": None, "plan": None}, "before its plan"),
    ({"result": {"leads": [], "gap_report": {"termination": "diminishing_returns"}, "rejected": [
        {"reason_code": "not_attempted", "stage": "ai_preference", "domain": "a.example"},
        {"reason_code": "not_attempted", "stage": "queue", "domain": "b.example"}]}}, "not cut short"),
    ({"result": {"leads": [{"person": {"full_name": "x"}}] * 8, "gap_report": {"termination": "wall_clock_ceiling"}}},
     "found the companies it was asked for"),
    ({"created_at": "2020-01-01T00:00:00+00:00"}, "more than 30 days ago"),
    ({"extras": {"first_started": "2020-01-01T00:00:00+00:00"}}, "more than 30 days ago"),
])
def test_only_a_run_that_was_cut_short_after_approval_is_continued(store, over, why):
    with pytest.raises(continuation.NotContinuable, match=why):
        continuation.check(store, _stored(**over))


@pytest.mark.parametrize("over", [
    {"status": "cancelled", "stage": "find"},
    {"status": "interrupted", "stage": "deliver"},
    {"status": "failed", "stage": "find"},
    {"result": {"leads": [], "gap_report": {"termination": "budget_ceiling"}}},
    {"result": {"leads": [], "gap_report": {"termination": "diminishing_returns", "source_failures": {"seed": 1}}}},
    {"result": {"leads": [], "rejected": [{"reason_code": "not_attempted", "stage": "internal_error"}]}},
])
def test_each_way_of_stopping_early_can_be_continued(store, over):
    continuation.check(store, _stored(**over))


def test_a_company_the_seller_took_out_at_the_plan_pause_is_not_brought_back(settings, store, monkeypatch):
    real = engine_module.Discovery.wave

    async def wave(self, number, *args, **kwargs):
        return await real(self, number, *args, **kwargs) if number == 0 else []

    monkeypatch.setattr(engine_module.Discovery, "wave", wave)

    async def parked(run_id, stage):
        for _ in range(2000):
            run = store.get_run(run_id)
            if run["status"] == "awaiting_user" and run["stage"] == stage:
                return
            await asyncio.sleep(0.01)
        raise AssertionError(stage)

    async def body():
        engine = engine_module.Engine(settings, store)
        run_id = engine.start(SITE, RunOptions(n_leads=3, review=True, geographies=["Sweden"]))
        await parked(run_id, "model")
        engine.approve(run_id, "model", {})
        await parked(run_id, "plan")
        probed = set(_candidates(store, run_id))
        engine.approve(run_id, "plan", {"options": {"geographies": ["Norway"]}})
        await engine.handles[run_id].task
        return probed, set(_candidates(store, run_id))

    probed, after = asyncio.run(body())
    assert probed and not probed & after


def test_the_api_offers_and_starts_a_continuation(serve, settings, monkeypatch):
    settings.company_concurrency = 1
    client = serve()
    _reading(monkeypatch, stop_after=4)
    old_id = client.post("/api/runs", json={"website": SITE, "options": {"n_leads": 8}}, headers=CSRF).json()["run_id"]
    await_status(client, old_id, "done")
    offer = client.get(f"/api/runs/{old_id}").json()["continuation"]
    assert offer["leads"] and offer["candidates"] and 0 < offer["budget_eur"] <= settings.budget_eur
    assert client.post(f"/api/runs/{old_id}/continue", json={"budget_eur": -1}, headers=CSRF).status_code in {400, 422}
    _reading(monkeypatch)
    started = client.post(f"/api/runs/{old_id}/continue", json={"max_minutes": 9}, headers=CSRF)
    assert started.status_code == 200, started.text
    new_id = started.json()["run_id"]
    await_status(client, new_id, "done")
    new = client.get(f"/api/runs/{new_id}").json()
    assert new["options"]["max_minutes"] == 9 and new["options"]["budget_eur"] == offer["budget_eur"]
    assert any(lead.get("carried") for lead in new["result"]["leads"])
    assert client.get(f"/api/runs/{old_id}").json()["continuation"] == {"continued_by": new_id}
    again = client.post(f"/api/runs/{old_id}/continue", json={}, headers=CSRF)
    assert again.status_code == 409 and again.json()["code"] == "not_continuable"


def test_a_run_is_continued_once_though_two_processes_ask_at_once(one_at_a_time, monkeypatch):
    async def body():
        one, two = Session(one_at_a_time), Session(one_at_a_time)    # two servers over one store
        _reading(monkeypatch, stop_after=4)
        old_id = one.runs.start(LOCAL, SITE, RunOptions(n_leads=8))
        await one.finish(old_id)
        _reading(monkeypatch)
        real, started = continuation.lists_now, []

        def the_other_gets_there_first(store):      # after this one's first check, before anything of it is written
            monkeypatch.setattr(continuation, "lists_now", real)
            started.append(two.runs.continue_run(LOCAL, old_id))
            return real(store)

        monkeypatch.setattr(continuation, "lists_now", the_other_gets_there_first)
        with pytest.raises(continuation.NotContinuable, match="already continued"):
            one.runs.continue_run(LOCAL, old_id)
        await two.finish(started[0])
        await one.runs.shutdown()
        await two.runs.shutdown()
        store = Store(one_at_a_time.db_path)
        assert store.run_extras(old_id)["continued_by"] == started[0]
        reserved = {row["run_id"] for row in store.rows("SELECT run_id FROM workspace_spend")}
        assert reserved == {old_id, started[0]}, "nothing is held for the one that was refused"

    asyncio.run(body())


def test_a_continuation_cut_at_any_of_its_writes_leaves_neither_half(one_at_a_time, monkeypatch):
    async def stopped():
        s = Session(one_at_a_time)
        _reading(monkeypatch, stop_after=4)
        old_id = s.runs.start(LOCAL, SITE, RunOptions(n_leads=8))
        await s.finish(old_id)
        await s.runs.shutdown()
        return old_id

    old_id = asyncio.run(stopped())
    store = Store(one_at_a_time.db_path)
    real = {name: getattr(Store, name) for name in ("write", "update_run")}
    for cut_at in range(1, 200):
        new_id, seen = f"{cut_at:012x}", [0]
        store.create_run(new_id, SITE, {})

        def dying(name):
            def method(self, *args, **kwargs):
                seen[0] += 1
                if seen[0] == cut_at:
                    raise KeyboardInterrupt("the process dies here")
                return real[name](self, *args, **kwargs)
            return method

        with monkeypatch.context() as patched:
            for name in real:
                patched.setattr(Store, name, dying(name))
            try:
                continuation.carry(store, old_id, new_id)
                break
            except KeyboardInterrupt:
                pass
        assert not store.get_run(new_id).get("result") and not _candidates(store, new_id), f"cut at write {cut_at}"
        assert "continued_by" not in store.run_extras(old_id), f"cut at write {cut_at}"
    assert cut_at > 5 and store.run_extras(old_id)["continued_by"] == new_id


# ── 2 · one more reading for what failed for a passing reason ────────────────


def _rate_limited() -> APIStatusError:
    request = httpx.Request("POST", "https://api.example/v1")
    return RateLimitError("rate limit", response=httpx.Response(429, request=request), body=None)


def _bad_request() -> APIStatusError:
    request = httpx.Request("POST", "https://api.example/v1")
    return BadRequestError("refused", response=httpx.Response(400, request=request), body=None)


def _failing(monkeypatch, domain: str, error, times: int = 1) -> list[str]:
    """``domain``'s reading raises ``error()`` the first ``times`` it is tried."""
    read: list[str] = []

    async def assess(ctx, goal, model, company, excl):
        read.append(company.domain)
        if company.domain == domain and read.count(domain) <= times:
            raise error()
        return await _ASSESS(ctx, goal, model, company, excl)

    monkeypatch.setattr(engine_module, "assess_company", assess)
    return read


FLAKY = "smaland-plast.example"


def _entry(result: RunResult, domain: str):
    return next((r for r in result.rejected if r.domain == domain), None)


@pytest.mark.parametrize("error", [TimeoutError, _rate_limited, lambda: httpx.ConnectError("gone")])
def test_a_passing_failure_is_read_once_more_after_the_others(run_engine, one_at_a_time, monkeypatch, error):
    read = _failing(monkeypatch, FLAKY, error)
    _run, result = run_engine(n_leads=10)
    assert read.count(FLAKY) == 2
    first_wave = read[: read.index(FLAKY, read.index(FLAKY) + 1)]
    assert len(set(first_wave)) == len(first_wave), "each of the others was read before the second try"
    assert FLAKY in _domains(result) and _entry(result, FLAKY) is None
    assert (result.gap_report.retried, result.gap_report.recovered) == (1, 1)
    assert "read again; 1 recovered" in result.gap_report.narrative


def test_a_second_failure_is_final_and_keeps_its_reason(run_engine, one_at_a_time, monkeypatch):
    read = _failing(monkeypatch, FLAKY, TimeoutError, times=9)
    _run, result = run_engine(n_leads=10)
    assert read.count(FLAKY) == 2
    entry = _entry(result, FLAKY)
    assert (entry.reason_code, entry.stage) == ("not_attempted", "internal_error") and "TimeoutError" in entry.reason
    assert (result.gap_report.retried, result.gap_report.recovered) == (1, 0)
    assert len([r for r in result.rejected if r.domain == FLAKY]) == 1


@pytest.mark.parametrize("error", [_bad_request, lambda: LLMUnavailable("cut off"), lambda: KeyError("a fault")])
def test_a_refusal_or_a_fault_of_ours_is_never_read_again(run_engine, one_at_a_time, monkeypatch, error):
    read = _failing(monkeypatch, FLAKY, error)
    _run, result = run_engine(n_leads=10)
    assert read.count(FLAKY) == 1 and _entry(result, FLAKY).stage == "internal_error"
    assert result.gap_report.retried == 0 and "retried" not in _run["result"]["gap_report"]


def test_nothing_is_read_again_once_the_goal_is_met(run_engine, one_at_a_time, monkeypatch):
    read = _failing(monkeypatch, FLAKY, TimeoutError, times=9)
    _run, result = run_engine(n_leads=1)
    assert read.count(FLAKY) <= 1 and result.gap_report.retried == 0


@pytest.mark.parametrize(("answer", "asked"), [
    ({"outcome": "timeout"}, 2),
    ({"outcome": "http_error", "status": 500}, 2),
    ({"outcome": "http_error", "status": 503, "transient": True}, 1),     # the gateway has already asked twice
    ({"outcome": "robots_refused", "transient": True}, 2),                # robots.txt gave out: nobody has refused
    ({"outcome": "robots_refused"}, 1),                                   # what robots.txt says is a refusal
    ({"outcome": "blocked"}, 1),
    ({"outcome": "http_error", "status": 404}, 1),
    ({"outcome": "error", "detail": "could not resolve (DNS)"}, 1),
])
def test_a_page_is_asked_for_again_only_when_it_gave_out_in_passing(
        run_engine, one_at_a_time, monkeypatch, answer, asked):
    real, live = Gateway._fetch_within_deadline, []

    async def fetch(self, url, held):
        if url == f"https://{FLAKY}/":
            live.append(url)
            if len(live) == 1:
                return FetchResult(url=url, final_url=url, **{"detail": "", **answer})
        return await real(self, url, held)

    monkeypatch.setattr(Gateway, "_fetch_within_deadline", fetch)
    _run, result = run_engine(n_leads=10)
    assert len(live) == asked
    assert (FLAKY in _domains(result)) == (asked == 2)


def test_a_site_the_gateway_has_put_to_rest_is_not_asked_again(settings, store):
    gateway = Gateway(settings, store)
    url = "https://rest.example/"
    gateway._keep(url, FetchResult(url=url, outcome="timeout"))
    gateway_module._SITE_REST["rest.example"] = 10**12
    assert not gateway.forget_passing_failure(url) and url in gateway._run_cache
    gateway_module._SITE_REST.clear()
    assert gateway.forget_passing_failure(url) and url not in gateway._run_cache
    assert gateway._run_cache_bytes == 0, "the cache's count goes down by what it went up by"
    assert not gateway.forget_passing_failure(url), "nothing kept, nothing to forget"


# ── 3 · ceilings larger than one run ─────────────────────────────────────────


class Days:
    def __init__(self, *start) -> None:
        self.now = datetime(*start, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.now


def _supervisor(settings, clock) -> Runs:
    return Runs(Workspaces(settings, Hosting()), settings, Hosting(), clock=clock)


def test_a_run_that_would_pass_the_days_ceiling_is_refused_and_the_next_utc_day_starts_afresh(settings):
    settings.day_eur = 5.0
    clock = Days(2026, 3, 10, 23, 59)

    async def body():
        runs = _supervisor(settings, clock)
        store = runs.workspaces.store_for(LOCAL)
        reserve_workspace_spend(store, "earlier", 3.0, clock())
        with pytest.raises(RunRefused) as refused:
            runs.start(LOCAL, SITE, RunOptions(n_leads=4, budget_eur=2.5))
        assert (refused.value.code, refused.value.http_status) == ("spend_ceiling", 429)
        assert "€2.00 left" in refused.value.message and refused.value.retry_after_s == 60
        assert not store.list_runs(), "refused before anything exists"
        first = runs.start(LOCAL, SITE, RunOptions(n_leads=4, budget_eur=2.0))     # exactly what is left
        await runs.wait(first)
        clock.now = datetime(2026, 3, 11, 0, 1, tzinfo=timezone.utc)
        await runs.wait(runs.start(LOCAL, SITE, RunOptions(n_leads=4, budget_eur=4.0)))
        await runs.shutdown()

    asyncio.run(body())


def test_the_months_ceiling_counts_every_day_of_it_and_resets_with_the_month(store):
    jan = datetime(2026, 1, 31, 23, 59, tzinfo=timezone.utc)
    feb = datetime(2026, 2, 1, 0, 1, tzinfo=timezone.utc)
    reserve_workspace_spend(store, "a", 3.0, datetime(2026, 1, 2, tzinfo=timezone.utc))
    reserve_workspace_spend(store, "b", 4.0, jan)
    assert spend_window(store, jan) == (4.0, 7.0)
    assert spend_window(store, feb) == (0.0, 0.0)
    assert "a month" in over_ceiling(store, 1.01, jan, day_eur=0.0, month_eur=8.0)
    assert over_ceiling(store, 1.0, jan, day_eur=0.0, month_eur=8.0) == ""
    assert over_ceiling(store, 8.0, feb, day_eur=0.0, month_eur=8.0) == ""
    assert over_ceiling(store, 999.0, jan, day_eur=0.0, month_eur=0.0) == "", "0 is no ceiling"


def test_a_crash_between_reserve_and_settle_keeps_the_whole_budget_counted(settings):
    settings.day_eur = 5.0

    async def body():
        dead = _supervisor(settings, Days(2026, 3, 10, 9, 0))
        run_id = dead.start(LOCAL, SITE, RunOptions(n_leads=4, budget_eur=4.0, review=True))   # parks: never ends
        after = _supervisor(settings, Days(2026, 3, 10, 9, 5))       # the next process, on the same files
        store = after.workspaces.store_for(LOCAL)
        assert spend_window(store, after._clock())[0] == 4.0
        with pytest.raises(RunRefused, match="ceiling"):
            after.start(LOCAL, SITE, RunOptions(budget_eur=1.5))
        dead._live[run_id].engine.cancel(run_id)
        await dead.wait(run_id)
        await dead.shutdown()

    asyncio.run(body())


def test_a_finished_run_is_settled_at_what_it_cost(settings):
    settings.day_eur = 100.0

    async def body():
        runs = _supervisor(settings, Days(2026, 3, 10, 9, 0))
        run_id = runs.start(LOCAL, SITE, RunOptions(n_leads=4, budget_eur=4.0))
        store = runs.workspaces.store_for(LOCAL)
        assert spend_window(store, runs._clock()) == (4.0, 4.0), "counted whole while it runs"
        await runs.wait(run_id)
        cost = store.get_run(run_id)["result"]["total_cost_eur"]
        assert cost < 4.0 and spend_window(store, runs._clock())[0] == pytest.approx(cost, abs=1e-6)
        assert runs.spend(LOCAL)["day_ceiling_eur"] == 100.0
        await runs.shutdown()

    asyncio.run(body())


def test_a_continuation_cannot_pass_the_workspaces_ceiling(one_at_a_time, monkeypatch):
    async def body():
        s = Session(one_at_a_time)
        _reading(monkeypatch, stop_after=4)
        old_id = s.runs.start(LOCAL, SITE, RunOptions(n_leads=8))
        await s.finish(old_id)
        one_at_a_time.day_eur = 1.0
        with pytest.raises(RunRefused, match="ceiling"):
            s.runs.continue_run(LOCAL, old_id, budget_eur=2.0)
        assert "continued_by" not in s.store.get_run(old_id)["extras"]
        await s.runs.shutdown()

    asyncio.run(body())


def test_the_api_says_what_is_spent_and_refuses_over_the_ceiling(serve, settings):
    settings.month_eur = 2.0
    client = serve()
    assert client.get("/api/spend").json() == {
        "day_eur": 0.0, "month_eur": 0.0, "day_ceiling_eur": 0.0, "month_ceiling_eur": 2.0}
    refused = client.post("/api/runs", json={"website": SITE, "options": {"budget_eur": 3}}, headers=CSRF)
    assert refused.status_code == 429 and refused.json()["code"] == "spend_ceiling"
    assert int(refused.headers["Retry-After"]) > 0


# ── 4 · the two throughput settings ──────────────────────────────────────────


@pytest.mark.parametrize(("env", "read"), [
    ({}, (3, 4, 0.0, 0.0)),
    ({"PHIUTO_MAX_WAVES": "5", "PHIUTO_CANDIDATE_MULTIPLIER": "7", "PHIUTO_DAY_EUR": "2.5",
      "PHIUTO_MONTH_EUR": "40"}, (5, 7, 2.5, 40.0)),
    ({"PHIUTO_MAX_WAVES": "999", "PHIUTO_CANDIDATE_MULTIPLIER": "999"}, (6, 10, 0.0, 0.0)),
    ({"PHIUTO_MAX_WAVES": "0", "PHIUTO_CANDIDATE_MULTIPLIER": "-3"}, (1, 1, 0.0, 0.0)),
    ({"PHIUTO_MAX_WAVES": "nan", "PHIUTO_CANDIDATE_MULTIPLIER": "lots"}, (3, 4, 0.0, 0.0)),
])
def test_the_waves_the_multiplier_and_the_ceilings_are_read_within_bounds(monkeypatch, env, read):
    monkeypatch.setattr(config, "load_env", lambda: dict(env))
    s = config.get_settings()
    assert (s.max_waves, s.candidate_multiplier, s.day_eur, s.month_eur) == read


@pytest.mark.parametrize("raw", ["10,5", "-1", "nan", "inf", "ten"])
def test_a_ceiling_that_cannot_be_read_stops_the_boot_rather_than_meaning_none(monkeypatch, raw):
    monkeypatch.setattr(config, "load_env", lambda: {"PHIUTO_MONTH_EUR": raw})
    with pytest.raises(ValueError, match="PHIUTO_MONTH_EUR"):
        config.get_settings()


# ── 5 · when each source was read ────────────────────────────────────────────


def test_the_owners_export_says_when_each_source_was_read_and_a_public_one_does_not():
    early = Evidence(url="https://plat.example/om", quote="q", fetched_at="2026-01-02T10:00:00+00:00")
    late = Evidence(url="https://plat.example/jobb", quote="q", fetched_at="2026-03-04T10:00:00+00:00")
    lead = Lead(id="l", status="company_only",
                company=Company(id="c", name="Plåt AB", domain="plat.example", website="https://plat.example/"),
                criteria=[CriterionResult(criterion_id="C-geo", text="t", kind="hard", verdict="pass",
                                          evidence=[late, early])])
    result = RunResult(leads=[lead])
    header, row = list(csv.reader(io.StringIO(to_csv(result).lstrip("﻿"))))
    cell = dict(zip(header, row))
    assert cell["sources"] == "https://plat.example/jobb https://plat.example/om"
    assert cell["sources_read_on"] == "2026-03-04 2026-01-02", "in the order of the sources"
    assert "sources_read_on" not in to_csv(result, public=True).splitlines()[0]


def test_a_run_cancelled_before_its_first_step_costs_the_ceiling_nothing(settings):
    async def body():
        runs = _supervisor(settings, Days(2026, 3, 10, 9, 0))
        run_id = runs.start(LOCAL, SITE, RunOptions(n_leads=4))
        runs._live[run_id].engine.cancel(run_id)
        await runs.wait(run_id)
        assert spend_window(runs.workspaces.store_for(LOCAL), runs._clock()) == (0.0, 0.0)
        await runs.shutdown()

    asyncio.run(body())


# ── 6 · pages the stopped run read are not fetched again ─────────────────────


def test_a_continuation_fetches_no_page_the_stopped_run_had_read(one_at_a_time, monkeypatch):
    real_fetch, real_signals, live = Gateway._fetch_within_deadline, engine_module.find_company_signals, []

    async def fetch(self, url, held):
        result = await real_fetch(self, url, held)
        if result.ok:
            live.append(url)
        return result

    signalled: list[str] = []

    async def signals(ctx, goal, model, assessed, *more):      # stops a company half read: its pages are in hand
        if len(signalled) >= 2:
            raise OutOfTime("the run's time ran out")
        signalled.append(assessed.company.domain)
        return await real_signals(ctx, goal, model, assessed, *more)

    monkeypatch.setattr(Gateway, "_fetch_within_deadline", fetch)
    monkeypatch.setattr(engine_module, "find_company_signals", signals)

    async def body():
        s = Session(one_at_a_time)
        old_id = s.runs.start(LOCAL, SITE, RunOptions(n_leads=8))
        _run, old = await s.finish(old_id)
        first = set(live)
        live.clear()
        monkeypatch.setattr(engine_module, "find_company_signals", real_signals)
        _new_run, new = await s.finish(s.runs.continue_run(LOCAL, old_id))
        await s.runs.shutdown()
        half_read = {r.domain for r in old.rejected if r.stage == "clock"}
        assert half_read and half_read & _domains(new, carried=False)
        assert any(domain in url for url in first for domain in half_read), "the stopped run had read its pages"
        assert first and not first & set(live)

    asyncio.run(body())


def test_a_continuation_that_stops_early_is_continued_in_turn(one_at_a_time, monkeypatch):
    async def body():
        s = Session(one_at_a_time)
        _reading(monkeypatch, stop_after=3)
        first_id = s.runs.start(LOCAL, SITE, RunOptions(n_leads=8))
        _run, first = await s.finish(first_id)
        read = _reading(monkeypatch, stop_after=2)
        second_id = s.runs.continue_run(LOCAL, first_id)
        second_run, second = await s.finish(second_id)
        assert second.gap_report.termination == "wall_clock_ceiling" and len(read) == 2
        read_last = _reading(monkeypatch)
        third_run, third = await s.finish(s.runs.continue_run(LOCAL, second_id))
        await s.runs.shutdown()
        assert _domains(second) <= _domains(third, carried=True) and len(third.leads) > len(second.leads)
        assert not set(read) & set(read_last)
        assert third_run["extras"]["first_started"] == second_run["extras"]["first_started"]

    asyncio.run(body())


def test_a_carried_market_card_drops_the_stopped_runs_own_count():
    resume = continuation.Resume(continues="x", model=None, plan=None,
                                 market={"market": "SE", "market_scout": "2 of 9 companies qualified."})
    state = SimpleNamespace(leads=[], rejected=[], people=True, claim=lambda company: "", source_candidates={})
    resume.seed(state)
    assert state.market == {"market": "SE"}


# ── what a continuation asks, and what it keeps ──────────────────────────────


def _answers_by_question(monkeypatch) -> list[str]:
    """The paid search as a question's own answer, whichever run asks it and in whatever turn; and every question sent."""
    real = offline.OfflineLLM.search
    batches = json.loads((offline.LLM_FIXTURES / "candidates.json").read_text())
    answers: dict[str, list] = {}
    sent: list[str] = []

    async def search(self, seam, system, user, schema, *, options=None):
        _out, hits = await real(self, seam, system, user, schema, options=options)
        if seam != "seed.search":
            return _out, hits
        sent.append(user.rpartition(offline._ANGLE_MARK)[2])
        if sent[-1] not in answers:
            answers[sent[-1]] = batches[len(answers)] if len(answers) < len(batches) else []
        return schema.model_validate({"candidates": answers[sent[-1]]}), hits

    monkeypatch.setattr(offline.OfflineLLM, "search", search)
    return sent


@pytest.mark.parametrize("read_before_stop", [0, 4, 7])
def test_no_question_is_paid_for_twice_along_a_chain_of_stopped_runs(one_at_a_time, monkeypatch, read_before_stop):
    async def body():
        s = Session(one_at_a_time)
        sent = _answers_by_question(monkeypatch)
        _reading(monkeypatch, stop_after=read_before_stop)
        ids = [s.runs.start(LOCAL, SITE, RunOptions(n_leads=12))]
        await s.finish(ids[0])
        asked_first = len(sent)
        _reading(monkeypatch, stop_after=1)
        ids.append(s.runs.continue_run(LOCAL, ids[-1]))
        await s.finish(ids[-1])
        _reading(monkeypatch)
        ids.append(s.runs.continue_run(LOCAL, ids[-1]))
        run, _last = await s.finish(ids[-1])
        await s.runs.shutdown()
        assert asked_first and len(sent) == len(set(sent)), "a question already answered was asked again"
        assert set(sent) == set(run["plan"]["asked"])
        assert set(run["plan"]["seed_queries"]) <= set(sent), "a first question no run came to ask was passed over"

    asyncio.run(body())


@pytest.mark.parametrize("judged", [0, 3])
def test_what_was_turned_away_before_a_cancel_is_kept_and_not_read_again(one_at_a_time, monkeypatch, judged):
    """A rejection is paid for like a lead: it is written as it is made, not only when a lead follows it. So is what
    the search itself turned away, whose question is not asked again."""
    async def body():
        s = Session(one_at_a_time)
        turned_away: list[str] = []
        run: dict[str, str] = {}
        real = engine_module.Engine._process_company

        async def process(self, ctx, state, excl, company):
            if ctx.run_id != run.get("id"):
                return await real(self, ctx, state, excl, company)
            if len(turned_away) == judged:
                s.runs._live[ctx.run_id].engine.cancel(ctx.run_id)
                await asyncio.sleep(1)
            turned_away.append(company.domain)
            return Rejected(company_name=company.name, domain=company.domain, reason_code="failed_hard_criterion",
                            stage="criteria", reason="Not what is sold to.")

        monkeypatch.setattr(engine_module.Engine, "_process_company", process)
        run["id"] = s.runs.start(LOCAL, SITE, RunOptions(n_leads=12))
        await s.runs.wait(run["id"])
        read = _reading(monkeypatch)
        _r, new = await s.finish(s.runs.continue_run(LOCAL, run["id"]))
        await s.runs.shutdown()
        assert len(turned_away) == judged and not set(turned_away) & set(read)
        kept = {r.domain for r in new.rejected if r.carried}
        assert set(turned_away) <= kept and "bergslagen-stal.example" in kept     # the second: excluded at the search

    asyncio.run(body())


def test_a_named_target_there_was_no_money_to_look_up_is_looked_up_by_the_continuation(one_at_a_time, monkeypatch):
    async def body():
        s = Session(one_at_a_time)
        sent = _answers_by_question(monkeypatch)
        monkeypatch.setattr(discover_module, "_NAMED_BUDGET_SHARE", 0.0)     # no money for looking names up
        ids = [s.runs.start(LOCAL, SITE, RunOptions(n_leads=8, target_list=["Zebulon Widgets"]))]
        _reading(monkeypatch, stop_after=1)
        await s.finish(ids[0])
        ids.append(s.runs.continue_run(LOCAL, ids[-1]))      # still none, and it stops too
        run, _second = await s.finish(ids[-1])
        assert run["plan"]["targets_left"] == ["Zebulon Widgets"]
        assert not [q for q in sent if "Zebulon" in q]
        monkeypatch.setattr(discover_module, "_NAMED_BUDGET_SHARE", 0.5)
        _reading(monkeypatch)
        ids.append(s.runs.continue_run(LOCAL, ids[-1]))
        run, last = await s.finish(ids[-1])
        await s.runs.shutdown()
        assert len([q for q in sent if "Zebulon" in q]) == 1 and run["plan"]["targets_left"] == []
        assert [r.reason_code for r in last.rejected if r.company_name == "Zebulon Widgets"] == ["unresolvable_entity"]

    asyncio.run(body())


@pytest.mark.parametrize("failure", [TimeoutError("slow"), BudgetExceeded("does not fit")], ids=["timeout", "budget"])
def test_a_named_target_whose_search_gave_no_answer_is_looked_up_by_the_continuation(one_at_a_time, monkeypatch,
                                                                                    failure):
    real = offline.OfflineLLM.search
    asked: list[str] = []

    async def search(self, seam, system, user, schema, *, options=None):
        if seam == "seed.search" and "Zebulon Widgets" in user:
            asked.append(user)
            if len(asked) == 1:
                raise failure
        return await real(self, seam, system, user, schema, options=options)

    monkeypatch.setattr(offline.OfflineLLM, "search", search)

    async def body():
        s = Session(one_at_a_time)
        first = s.runs.start(LOCAL, SITE, RunOptions(n_leads=8, target_list=["Zebulon Widgets"]))
        run, result = await s.finish(first)
        [row] = [r for r in result.rejected if r.company_name == "Zebulon Widgets"]
        assert (row.reason_code, row.stage) == ("not_attempted", "seed") and "was not looked up" in row.reason
        assert run["plan"]["targets_left"] == ["Zebulon Widgets"]
        run, last = await s.finish(s.runs.continue_run(LOCAL, first))
        await s.runs.shutdown()
        assert len(asked) == 2 and run["plan"]["targets_left"] == []
        assert [r.reason_code for r in last.rejected if r.company_name == "Zebulon Widgets"] == ["unresolvable_entity"]

    asyncio.run(body())


def test_a_delivered_company_the_seller_named_twice_is_one_candidate(one_at_a_time, monkeypatch):
    """By its address and by its name: the second is listed as the same company, and is not a second one of its source."""
    async def body():
        s = Session(one_at_a_time)
        _reading(monkeypatch, stop_after=2)
        first = s.runs.start(LOCAL, SITE, RunOptions(n_leads=30, target_list=["hallsta-verkstad.example", "Hallsta Verkstad AB"]))
        _run, stopped = await s.finish(first)
        assert [lead.company.domain for lead in stopped.leads if lead.company.origin == "seller_list"] == ["hallsta-verkstad.example"]
        assert [r.reason_code for r in stopped.rejected if r.domain == "hallsta-verkstad.example"] == ["duplicate"]
        counted = {}
        real = continuation.count_candidates
        monkeypatch.setattr(continuation, "count_candidates",
                            lambda counts, companies: (counted.update(got=[c.domain for c in companies]), real(counts, companies)))
        _reading(monkeypatch)
        await s.finish(s.runs.continue_run(LOCAL, first))
        await s.runs.shutdown()
        assert counted["got"].count("hallsta-verkstad.example") == 1

    asyncio.run(body())


@pytest.mark.parametrize("stop_at", [3, 4, 5, 6, 7, 9])
def test_every_named_target_is_answered_for_once_wherever_the_first_run_stopped(one_at_a_time, monkeypatch, stop_at):
    """What came of a look-up is only in memory until the first company is read: a run cancelled before that lists none
    of the names it had looked up."""
    names = [f"Zetterqvist {word}" for word in "Alfa Bravo Cesar Delta Erik Filip Gustav Helge Ivar Johan Kalle Ludvig".split()]
    calls = 0

    async def body():
        s = Session(one_at_a_time)
        run: dict[str, str] = {}

        def counted(real):
            async def call(self, *args, **kw):
                nonlocal calls
                calls += 1
                if calls == stop_at:
                    s.runs.cancel(LOCAL, run["id"])
                await asyncio.sleep(0)
                return await real(self, *args, **kw)
            return call
        for method in ("search", "structured"):
            monkeypatch.setattr(offline.OfflineLLM, method, counted(getattr(offline.OfflineLLM, method)))
        run["id"] = s.runs.start(LOCAL, SITE, RunOptions(n_leads=3, target_list=[*names, "Hallsta Verkstad AB"]))
        await s.runs.wait(run["id"])
        stopped = s.store.get_run(run["id"])
        assert stopped["status"] == "cancelled"
        if stopped["stage"] not in ("find", "deliver"):
            await s.runs.shutdown()
            pytest.skip("stopped before there was a plan to continue")
        _run, result = await s.finish(s.runs.continue_run(LOCAL, run["id"]))
        await s.runs.shutdown()
        listed = [r.company_name for r in result.rejected]
        assert {name: listed.count(name) for name in names} == dict.fromkeys(names, 1)
        met = [lead.company.domain for lead in result.leads] + [r.domain for r in result.rejected]
        assert met.count("hallsta-verkstad.example") == 1

    asyncio.run(body())


class _Searches:
    """A keyed provider with two companies a query, and a free search that finds nothing."""

    name = "linkup"

    def __init__(self) -> None:
        self.asked: list[str] = []

    async def search(self, query, **kw):
        self.asked.append(query)
        n = query.rsplit(" ", 1)[-1]
        return [WebResult(url=f"https://gjuteri{n}-{i}.example/", title=f"Gjuteri {n} {i} AB") for i in range(2)]


class _NothingFound:
    name = "searxng"

    async def search(self, query, **kw):
        return []


def _with_a_keyed_provider(monkeypatch, *, free: bool = False) -> _Searches:
    """Every run from here on searches with a keyed provider, and a free search beside it if ``free``."""
    real = offline.OfflineLLM.structured

    async def structured(self, seam, system, user, schema, **kw):
        if seam == "plan.discovery":
            return DiscoveryPlanOut(industry_classes=[], industry_terms=[], language="sv",
                                    queries=[SearchQueryOut(query=f"plan query {i}", kind="companies")
                                             for i in range(30)])
        return await real(self, seam, system, user, schema, **kw)

    monkeypatch.setattr(offline.OfflineLLM, "structured", structured)
    keyed = _Searches()
    monkeypatch.setattr(engine_module, "make_sources", lambda *_a: Sources(
        web=RunSearch(_NothingFound()) if free else None, keyed=KeyedSearch([(keyed, 0.005)])))
    return keyed


@pytest.mark.parametrize("free", [True, False], ids=["beside a free search", "alone"])
def test_a_query_a_keyed_provider_answered_is_not_bought_again(one_at_a_time, monkeypatch, free):
    keyed = _with_a_keyed_provider(monkeypatch, free=free)

    async def body():
        s = Session(one_at_a_time)
        _reading(monkeypatch, stop_after=5)
        first = s.runs.start(LOCAL, SITE, RunOptions(n_leads=8))
        await s.finish(first)
        bought = list(keyed.asked)
        keyed.asked.clear()
        _reading(monkeypatch)
        run, _result = await s.finish(s.runs.continue_run(LOCAL, first))
        await s.runs.shutdown()
        assert bought and keyed.asked and not set(bought) & set(keyed.asked)
        assert {f"keyed: {q}" for q in bought + keyed.asked} <= set(run["plan"]["asked"])

    asyncio.run(body())


def test_a_continued_runs_sources_add_up_to_its_candidates(one_at_a_time, monkeypatch):
    """Candidates per source count what the funnel counts, what an earlier run of the chain turned away with what it
    delivered. Only what the search itself turned away is nobody's candidate, in a new run as in a continued one."""
    _with_a_keyed_provider(monkeypatch)

    def adds_up(result: RunResult) -> bool:
        at_the_search = sum(r.stage == "seed" for r in result.rejected)
        per_source = candidates_in(result.gap_report.source_yield)
        return sum(per_source.values()) == result.gap_report.funnel[0].count - at_the_search

    async def body():
        s = Session(one_at_a_time)
        _reading(monkeypatch, stop_after=6)
        run_id = s.runs.start(LOCAL, SITE, RunOptions(n_leads=30))
        _run, result = await s.finish(run_id)
        assert adds_up(result)
        # one of the companies it did not come to is excluded before the first continuation: listed, never read
        unread = next(r.company_name for r in result.rejected if r.reason_code == "not_attempted" and r.domain)
        for stop_after, excluded in ((5, [unread]), (None, [])):
            _reading(monkeypatch, stop_after=stop_after)
            run_id = s.runs.continue_run(LOCAL, run_id, saved_exclusions=excluded)
            _run, result = await s.finish(run_id)
            assert any(r.carried and r.stage != "seed" for r in result.rejected) and adds_up(result)
            assert any(r.company_name == unread and r.reason_code == "excluded_by_seller" for r in result.rejected)
        await s.runs.shutdown()

    asyncio.run(body())


def test_what_a_goal_already_met_leaves_unread_is_still_listed(settings, monkeypatch):
    real = offline.OfflineLLM.structured

    async def body():
        s = Session(settings)
        stop: list[str] = []

        async def structured(self, seam, *args, **kwargs):
            if seam == "approach.draft" and stop:       # the goal is met and the drafts are being written
                s.runs.cancel(LOCAL, stop.pop())
                await asyncio.sleep(0)
            return await real(self, seam, *args, **kwargs)

        monkeypatch.setattr(offline.OfflineLLM, "structured", structured)
        first = s.runs.start(LOCAL, SITE, RunOptions(n_leads=3))
        stop.append(first)
        await s.runs.wait(first)
        assert s.store.get_run(first)["status"] == "cancelled"
        _run, result = await s.finish(s.runs.continue_run(LOCAL, first))
        await s.runs.shutdown()
        held = [r for r in result.rejected if r.stage == "queue" and "goal was already satisfied" in r.reason]
        assert held and {r.reason_code for r in held} == {"not_attempted"}
        listed = len(result.leads) + sum(r.stage != "memory" for r in result.rejected)
        assert result.gap_report.funnel[0].count == listed

    asyncio.run(body())


def test_a_paid_search_is_told_which_companies_the_run_already_has(one_at_a_time, monkeypatch):
    briefs: list[str] = []
    real = offline.OfflineLLM.search

    async def search(self, seam, system, user, schema, *, options=None):
        if seam == "seed.search":
            briefs.append(user)
        return await real(self, seam, system, user, schema, options=options)

    monkeypatch.setattr(offline.OfflineLLM, "search", search)

    async def body():
        s = Session(one_at_a_time)
        _r, result = await s.finish(s.runs.start(LOCAL, SITE, RunOptions(n_leads=12)))
        await s.runs.shutdown()
        told = [line for line in briefs[-1].splitlines() if line.startswith("NEVER RETURN (already found): ")]
        assert told and result.leads[0].company.name in told[0]
        assert "already found" not in briefs[0]

    asyncio.run(body())
