"""The run loop keeps its promises: paid work is kept, a failure of ours is never read as a finding about a company or a
market, the seller's time ceiling holds at every stage, an edit at a pause is what runs, and the same run gives the same
result however its companies happen to finish."""

from __future__ import annotations

import asyncio
import dataclasses
import logging
import random
import sqlite3
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlsplit

import pytest

from phiuto import deliver as deliver_module
from phiuto import engine as engine_module
from phiuto.admission import RankedGate
from phiuto.apiclient import ApiUnavailable
from phiuto.context import Ctx
from phiuto.engine import Engine
from phiuto.gateway import Gateway
from phiuto.gleif import GroupEntry
from phiuto.keycheck import explain_error_text
from phiuto.llm import BudgetExceeded, LLMFatal, LLMUnavailable, OutOfTime
from phiuto.models import GapReport, GoalSpec, Rejected, RunOptions, RunResult
from phiuto.offline import OfflineLLM
from phiuto.publicview import public_view
from phiuto.registers import RegisterHit
from phiuto.schemas import DiscoveryPlanOut, IndustryClassOut, SearchQueryOut
from phiuto.searchapis import KeyedSearch
from phiuto.sources import Sources
from phiuto.store import Store
from phiuto.websearch import RunSearch, WebResult

from .conftest import CSRF, SITE, await_status, wait_until
from .test_criteria_matrix import lead as a_lead
from .test_discover import FakeRegister

TARGET = "hallsta-verkstad.example"


async def _finished(engine: Engine, store: Store, **options: Any) -> dict:
    run_id = engine.start("nordlys.example", RunOptions(**options))
    await engine.handles[run_id].task
    row = store.get_run(run_id)
    assert row is not None
    row["events"] = store.events_after(run_id, 0)
    return row


def _go(settings, store, **options: Any) -> tuple[dict, RunResult]:
    row = asyncio.run(_finished(Engine(settings, store), store, **options))
    assert row["status"] == "done", row.get("error")
    return row, RunResult.model_validate(row["result"])


def _at_the_clock(monkeypatch, stage: str, seconds: float = 0.0) -> None:
    """From the moment the run announces ``stage``, it has ``seconds`` of wall clock left."""
    real = Ctx.emit

    def emit(self: Ctx, kind: str, message: str, **data: Any) -> None:
        if kind == "stage" and data.get("stage") == stage:
            self.max_minutes = min(self.max_minutes, (self.elapsed + seconds) / 60)
        real(self, kind, message, **data)
    monkeypatch.setattr(Ctx, "emit", emit)


# ── drafting: a refused call costs one draft, and nothing is still spending afterwards ────────────────────────────


def test_a_refused_draft_costs_that_lead_its_draft_and_no_other(settings, store, monkeypatch):
    real = engine_module.draft_approach
    running, refused, drafted = 0, [], set()

    async def draft(ctx: Any, lead: Any, model: Any, goal: Any, **kw: Any) -> Any:
        nonlocal running
        if not refused:
            refused.append(lead.company.domain)
            raise BudgetExceeded("the next call does not fit")
        running += 1
        try:
            await asyncio.sleep(0.2)
            out = await real(ctx, lead, model, goal, **kw)
            drafted.add(lead.company.domain)
            return out
        finally:
            running -= 1
    monkeypatch.setattr(engine_module, "draft_approach", draft)

    async def go() -> tuple[dict, int]:
        row = await _finished(Engine(settings, store), store, n_leads=4)
        return row, running
    row, still_running = asyncio.run(go())
    assert row["status"] == "done", row.get("error")
    assert still_running == 0               # nothing books a cost after the run's final figures
    leads = RunResult.model_validate(row["result"]).leads
    assert drafted and {l.company.domain for l in leads if l.approach} == drafted
    assert refused[0] not in drafted


def test_drafting_that_runs_into_the_clock_delivers_what_arrived(settings, store, monkeypatch):
    real = engine_module.draft_approach
    slow: list[str] = []

    async def draft(ctx: Any, lead: Any, model: Any, goal: Any, **kw: Any) -> Any:
        if not slow:
            slow.append(lead.company.domain)
            await asyncio.sleep(3)
        return await real(ctx, lead, model, goal, **kw)
    monkeypatch.setattr(engine_module, "draft_approach", draft)
    monkeypatch.setattr(engine_module, "_DELIVERY_GRACE_S", 0.5)
    _at_the_clock(monkeypatch, "deliver")

    row, result = _go(settings, store, n_leads=4)
    by_domain = {l.company.domain: l.approach for l in result.leads}
    assert by_domain[slow[0]] is None
    assert any(approach is not None for approach in by_domain.values())
    warnings = [e["message"] for e in row["events"] if e["kind"] == "warn"]
    assert any("Wall-clock ceiling reached while drafting" in message for message in warnings)


@pytest.mark.parametrize("ending", ["a refused key", "a cancel"])
def test_drafts_already_paid_for_are_kept_however_drafting_ends(settings, store, monkeypatch, ending):
    real = engine_module.draft_approach
    engine = Engine(settings, store)
    asked, drafted = [], set()

    async def draft(ctx: Any, lead: Any, model: Any, goal: Any, **kw: Any) -> Any:
        asked.append(lead.company.domain)
        if len(asked) == 3:
            await asyncio.sleep(0.1)        # the others have answered
            if ending == "a refused key":
                raise LLMFatal("the key was refused")
            engine.cancel(ctx.run_id)
            await asyncio.sleep(5)
        out = await real(ctx, lead, model, goal, **kw)
        drafted.add(lead.company.domain)
        return out
    monkeypatch.setattr(engine_module, "draft_approach", draft)

    async def go() -> dict:
        run_id = engine.start("nordlys.example", RunOptions(n_leads=4))
        await asyncio.wait({engine.handles[run_id].task})
        return store.get_run(run_id)
    row = asyncio.run(go())

    assert row["status"] == ("failed" if ending == "a refused key" else "cancelled")
    kept = {one["company"]["domain"] for one in row["result"]["leads"] if one["approach"]}
    assert drafted and kept == drafted


# ── one lead per corporate group, toward the goal as at delivery ─────────────


def _lei(digit: str) -> str:
    base = digit * 18
    return base + f"{98 - int(base + '00') % 97:02d}"


def _in_group(company_id: str, digit: str) -> Any:
    """A company's group result: it belongs to the group ``digit`` names."""
    return SimpleNamespace(entry=lambda name: GroupEntry(company_id, name, f"lei:{_lei(digit)}"))


def test_sisters_of_one_group_are_one_lead_toward_the_goal(settings, store, monkeypatch):
    """Every company read is of one group: counting each of them met the goal, and delivery then showed one."""
    real = engine_module.finish_signals

    async def finish(ctx: Any, goal: Any, model: Any, assessed: Any, owner: Any, partial: Any) -> Any:
        found = await real(ctx, goal, model, assessed, owner, partial)
        return dataclasses.replace(found, group_result=_in_group(assessed.company.id, "1"))
    monkeypatch.setattr(engine_module, "finish_signals", finish)

    _row, result = _go(settings, store, n_leads=2)

    assert len([one for one in result.leads if one.person is not None]) == 1
    assert result.gap_report.termination != "goal_satisfied"
    assert "merged into another of the same group" in result.gap_report.narrative
    assert "The goal was met." not in result.gap_report.narrative


def test_a_group_holding_a_customer_counts_for_nothing_toward_the_goal():
    state = engine_module._FindState(goal=GoalSpec(statement="find", n_leads=3, criteria=[]),
                                     model=SimpleNamespace(seller_name="Nordlys"), rejected=[], people=False,
                                     customer_keys={f"lei:{_lei('2')}": "Kund AB"})
    added = []
    for name, group in (("alfa", "1"), ("beta", "1"), ("gamma", "2"), ("delta", "3")):
        state.groups[name] = _in_group(name, group)
        state.leads.append(a_lead(name))
        added.append(state.saw_lead(state.leads[-1]))
    assert added == [True, False, False, True] and state.counted == 2
    kept = Engine._roll_up_groups(SimpleNamespace(known_names=set()), state, state.leads)
    assert [one.id for one in kept] == ["alfa", "delta"]


# ── our own failures ─────────────────────────────────────────────────────────


def test_a_fetch_that_raises_is_one_unusable_page(settings, store, monkeypatch):
    """The seller's crawl and the cheap probe ask for several pages at once: what one of them raises used to end the
    run."""
    real = Gateway.fetch
    raised: dict[str, str] = {}

    async def fetch(self: Gateway, url: str, *args: Any, **kwargs: Any) -> Any:
        parts = urlsplit(url)
        theirs = "nordlys.example" not in parts.netloc
        kind = "candidate" if theirs else "page of the seller's"
        if (theirs or parts.path.strip("/")) and kind not in raised:
            raised[kind] = url
            raise ValueError("a secret page")
        return await real(self, url, *args, **kwargs)
    monkeypatch.setattr(Gateway, "fetch", fetch)

    row, result = _go(settings, store, n_leads=4)

    assert set(raised) == {"candidate", "page of the seller's"} and result.leads
    assert "secret page" not in str(row["events"])




def test_a_company_our_own_fault_stopped_is_not_written_off_as_unresolvable(settings, store, monkeypatch):
    real = engine_module.assess_company

    async def assess(ctx: Any, goal: Any, model: Any, company: Any, excl: Any) -> Any:
        if company.domain == "smaland-plast.example":
            raise LLMUnavailable("the model did not answer about a secret page")
        return await real(ctx, goal, model, company, excl)
    monkeypatch.setattr(engine_module, "assess_company", assess)

    _row, result = _go(settings, store, n_leads=4)
    failed = next(r for r in result.rejected if r.domain == "smaland-plast.example")
    assert (failed.reason_code, failed.stage) == ("not_attempted", "internal_error")
    assert "a fault on our side" in failed.reason and "secret page" not in failed.reason
    assert "1 company could not be assessed because of a fault on our side." in result.gap_report.narrative


def test_a_company_read_twice_is_counted_once(settings, store, monkeypatch):
    real_assess, real_signals = engine_module.assess_company, engine_module.finish_signals
    real_snapshot = Engine._snapshot
    read: list[str] = []
    failed: list[str] = []
    final: list[Any] = []

    async def assess(ctx: Any, goal: Any, model: Any, company: Any, excl: Any) -> Any:
        read.append(company.domain)
        return await real_assess(ctx, goal, model, company, excl)

    async def signals(ctx: Any, goal: Any, model: Any, assessed: Any, owner: Any, partial: Any) -> Any:
        if not failed:
            failed.append(assessed.company.domain)
            raise TimeoutError("passes")            # after its assessment: the company is read once more
        return await real_signals(ctx, goal, model, assessed, owner, partial)

    def snapshot(self: Engine, ctx: Any, state: Any, **kwargs: Any) -> None:
        final[:] = [state]
        real_snapshot(self, ctx, state, **kwargs)
    monkeypatch.setattr(engine_module, "assess_company", assess)
    monkeypatch.setattr(engine_module, "finish_signals", signals)
    monkeypatch.setattr(Engine, "_snapshot", snapshot)

    _row, result = _go(settings, store, n_leads=10)     # enough that every company is read, and the one read again

    assert read.count(failed[0]) == 2 and failed[0] in [one.company.domain for one in result.leads]
    # where the leads came from, and the yield the next wave and the next run are sized by
    assert sum(final[0].source_candidates.values()) == final[0].assessed == final[0].supply.seen == len(set(read))
    assert final[0].supply.counted == final[0].counted      # the lead the second reading gave is in the yield


def test_a_company_that_failed_and_is_never_read_again_stays_in_the_yield(settings, store, monkeypatch):
    real_assess, real_snapshot = engine_module.assess_company, Engine._snapshot
    final: list[Any] = []

    async def assess(ctx: Any, goal: Any, model: Any, company: Any, excl: Any) -> Any:
        if company.domain == TARGET:
            return Rejected(company_name=company.name, domain=company.domain, reason_code="not_attempted",
                            stage="fetch_failed", reason="Not attempted — their site could not be read just now.")
        return await real_assess(ctx, goal, model, company, excl)

    def snapshot(self: Engine, ctx: Any, state: Any, **kwargs: Any) -> None:
        final[:] = [state]
        real_snapshot(self, ctx, state, **kwargs)
    monkeypatch.setattr(engine_module, "assess_company", assess)
    monkeypatch.setattr(Engine, "_snapshot", snapshot)
    monkeypatch.setattr(Gateway, "forget_passing_failure", lambda self, url: False)    # its site is left to rest

    _row, result = _go(settings, store, n_leads=10)

    assert [r.stage for r in result.rejected if r.domain == TARGET] == ["fetch_failed"]
    # one reading, one candidate seen: left out, the next wave is sized as if it had never been tried
    assert final[0].supply.seen == final[0].assessed


def test_a_failed_people_search_keeps_the_company_without_a_person(settings, store, monkeypatch):
    real_people, real_explore = engine_module.find_people, engine_module.explore_for_person

    async def people(ctx: Any, goal: Any, assessed: Any) -> Any:
        if assessed.company.domain == TARGET:
            raise LLMUnavailable("no answer")
        return await real_people(ctx, goal, assessed)

    async def explore(ctx: Any, goal: Any, assessed: Any) -> Any:
        return None if assessed.company.domain == TARGET else await real_explore(ctx, goal, assessed)
    monkeypatch.setattr(engine_module, "find_people", people)
    monkeypatch.setattr(engine_module, "explore_for_person", explore)

    # enough leads asked for that the admission gate researches every company, also one with no person to reach
    row, result = _go(settings, store, n_leads=10)
    assert not [r for r in result.rejected if r.domain == TARGET]
    lead = next(l for l in result.leads if l.company.domain == TARGET)
    assert lead.person is None and lead.status == "company_only"
    assert lead.company_route is not None               # the page already read still gives the company's own route
    assert "people_search_failed" in lead.gaps and "person_not_publicly_identifiable" not in lead.gaps
    assert any("people search failed" in line for line in lead.why_not)
    assert not any("publicly identifiable" in line for line in lead.why_not)
    assert lead.confidence.limited_by == "person identification (the people search did not complete)"
    assert "listed without a person because the people search failed" in result.gap_report.narrative
    assert any("LLMUnavailable" in e["message"] for e in row["events"] if e["kind"] == "warn")


def _failing_search(monkeypatch, *seams: str) -> None:
    real = OfflineLLM.search

    async def search(self: OfflineLLM, seam: str, *args: Any, **kwargs: Any) -> Any:
        if seam in seams:
            raise LLMUnavailable("the search did not answer")
        return await real(self, seam, *args, **kwargs)
    monkeypatch.setattr(OfflineLLM, "search", search)


def test_a_wave_whose_searches_all_failed_is_no_finding_about_the_market(settings, store, monkeypatch):
    """The searches stop answering after the first wave: a later wave that adds nothing has looked nowhere."""
    real = OfflineLLM.search
    asked = 0

    async def search(self: OfflineLLM, seam: str, *args: Any, **kwargs: Any) -> Any:
        nonlocal asked
        if seam == "seed.search":
            asked += 1
            if asked > 4:                       # the probe's and the first wave's are answered
                raise LLMUnavailable("the search did not answer")
        return await real(self, seam, *args, **kwargs)
    monkeypatch.setattr(OfflineLLM, "search", search)

    row, result = _go(settings, store, n_leads=30)

    waves = [e["message"] for e in row["events"] if e["kind"] == "evaluation"]
    assert waves[1] == "Wave 2: go on" and len(waves) == settings.max_waves
    assert result.gap_report.termination == "error" and "failed on our side" in result.gap_report.narrative


class _FreeDown:
    name = "searxng"

    async def search(self, query: str, **kw: Any) -> list[WebResult]:
        raise RuntimeError("down")


class _KeyedUp:
    """A keyed provider: one company that fits in its first answer, then only ones with no site to read."""

    name = "linkup"

    def __init__(self, fail: bool = False) -> None:
        self.fail, self.asked = fail, []

    async def search(self, query: str, **kw: Any) -> list[WebResult]:
        self.asked.append(query)
        if self.fail:
            raise TimeoutError("no answer")
        n = len(self.asked)
        hosts = ([TARGET] if n == 1 else []) + [f"skrot{n}x{i}.example" for i in range(10)]
        return [WebResult(url=f"https://{h}/", title=f"{h.split('.')[0].title()} AB") for h in hosts]


def _without_free_search(settings, store, monkeypatch, *, keyed: Any = None, register: Any = None,
                         n_leads: int = 2) -> tuple[list[bool], RunResult]:
    """A run whose free search is down from the start: ``(which waves were judged blind, its result)``."""
    real = OfflineLLM.structured

    async def structured(self: OfflineLLM, seam: str, system: str, user: str, schema: Any, **kw: Any) -> Any:
        if seam == "plan.discovery":
            return DiscoveryPlanOut(industry_classes=[IndustryClassOut(code="25.62", label="Machining of metals")],
                                    industry_terms=["metalworking"], language="sv",
                                    queries=[SearchQueryOut(query=f"fråga {i} industri", kind="companies")
                                             for i in range(40)])
        return await real(self, seam, system, user, schema, **kw)
    monkeypatch.setattr(OfflineLLM, "structured", structured)
    blind: list[bool] = []
    judge = engine_module.evaluate
    monkeypatch.setattr(engine_module, "evaluate",
                        lambda wave, policy: blind.append(wave.blind) or judge(wave, policy))
    engine = Engine(settings, store)
    engine.sources_factory = lambda *_a: Sources(
        web=RunSearch(_FreeDown(), clock=lambda: 0.0), registers=[register] if register else [],
        keyed=KeyedSearch([(keyed, 0.005)]) if keyed else None, paid_search="fallback" if keyed else "never")
    row = asyncio.run(_finished(engine, store, n_leads=n_leads))
    return blind, RunResult.model_validate(row["result"])


def test_a_wave_a_keyed_search_supplied_is_not_blind_and_its_answers_are_counted(settings, store, monkeypatch):
    settings.max_waves = 4
    blind, result = _without_free_search(settings, store, monkeypatch, keyed=_KeyedUp(), n_leads=3)
    assert blind == [False, False] and result.gap_report.termination == "diminishing_returns"
    assert result.gap_report.source_failures == {"search.free": 3}      # said, but it is not most of what was asked


def test_a_keyed_search_that_did_not_answer_is_said_to_have_failed(settings, store, monkeypatch):
    _blind, result = _without_free_search(settings, store, monkeypatch, keyed=_KeyedUp(fail=True))
    assert result.gap_report.source_failures["search.keyed"] >= 1
    assert "made failed on our side" in result.gap_report.narrative


def test_a_wave_read_from_a_registers_buffer_is_not_blind(settings, store, monkeypatch):
    settings.max_waves = 4
    hits = [RegisterHit("Hallsta Verkstad AB", "556123-4567", website=f"https://{TARGET}/", employees=140,
                        country="SE", register="fixture", licence="CC0")]
    hits += [RegisterHit(f"Skrot {i} AB", f"556{i:03d}-1111", website=f"https://skrot{i}.example/", employees=100,
                         country="SE", register="fixture", licence="CC0") for i in range(200)]
    blind, result = _without_free_search(settings, store, monkeypatch,
                                         register=FakeRegister(hits, {"2562": len(hits)}))
    assert blind == [False, False]      # the second wave added no fit and ended the run; it bought no third
    assert result.gap_report.termination == "diminishing_returns"       # the companies the register gave were judged


@pytest.mark.parametrize("made, failed, judged, unread, ours", [
    (4, 3, 14, 0, False),       # the free search is down, and a register supplied what was read
    (4, 3, 1, 0, True),         # hardly anything else was done
    (21, 20, 5, 0, True), (6, 3, 0, 0, False), (3, 0, 4, 5, True), (3, 0, 5, 4, False),
])
def test_a_short_result_is_blamed_on_us_when_most_of_the_work_failed(settings, store, made, failed, judged, unread, ours):
    engine = Engine(settings, store)
    state = engine_module._FindState(goal=GoalSpec(statement="x", n_leads=3), model=None, rejected=[
        Rejected(company_name="x", domain=f"x{i}.example", stage=stage, reason_code="not_attempted", reason="r")
        for i, stage in enumerate(["criteria"] * judged + ["fetch_failed"] * unread)])
    web = SimpleNamespace(used=made, failures=failed, available=False, capped=False)
    ctx = SimpleNamespace(sources=SimpleNamespace(web=web, keyed=None))
    assert engine._searches(ctx, state) == (made, failed)
    assert engine._mostly_ours(ctx, state) is ours


def test_a_register_that_is_down_when_it_is_counted_is_said_not_to_have_been_read(settings, store, monkeypatch):
    class _Down(FakeRegister):
        async def count(self, q: Any) -> int | None:
            raise ApiUnavailable("register.example: HTTP 503")

    _blind, result = _without_free_search(settings, store, monkeypatch, register=_Down([], {}))
    assert result.gap_report.source_failures["register.enumerate"] == 1


def test_nothing_to_ask_is_no_failure_unless_the_search_that_is_down_is_all_there_is(settings, store):
    engine = Engine(settings, store)
    web = SimpleNamespace(used=3, failures=3, available=False, capped=False)     # down, and no longer asked
    keyed = SimpleNamespace(answered=0, failures=0)
    ctx = SimpleNamespace(sources=SimpleNamespace(web=web, keyed=keyed))
    state = engine_module._FindState(goal=GoalSpec(statement="x", n_leads=3), model=None, rejected=[])

    def blind(**asked: int) -> bool:
        """Whether a wave that asks ``asked`` (nothing, by default) is blind."""
        before = engine._searches(ctx, state)
        for name, n in asked.items():
            setattr(keyed, name, getattr(keyed, name) + n)
        return engine._all_failed(ctx, state, before)

    assert blind()                              # nothing has ever answered and nothing can be asked
    assert blind(failures=2)                    # everything it did ask failed
    assert not blind(answered=2)
    assert not blind()                          # every angle a repeat: the keyed search answered all it was asked
    keyed.answered = 0
    state.calls.made["seed.search"] = 1
    assert not blind()                          # the paid search likewise


def test_a_news_study_that_failed_is_never_read_as_no_signal(settings, store, monkeypatch):
    _failing_search(monkeypatch, "signals.research")
    _row, result = _go(settings, store, n_leads=4)

    marked = [one for one in result.leads if "timing_not_checked" in one.gaps]
    assert marked and result.gap_report.source_failures["signals.research"] >= 1
    assert "Timing was not checked for" in result.gap_report.narrative
    for one in marked:
        said = " ".join([*one.why_not, *one.confidence.basis, *one.raise_confidence, one.routing.reason])
        assert "Timing was not checked" in said, one.company.domain
        assert "no evidence that now" not in said and "No dated buying signal" not in said and "no live signal" not in said
        assert "re-check in 30 days" not in said
        # held like a lead with no signal, and told why: the search failed, the company is not quiet
        if one.routing.route == "hold_for_signal" and one.status != "company_only":
            assert "timing not checked" in one.routing.reason, one.company.domain


def test_searches_that_failed_do_not_make_the_market_look_small(settings, store, monkeypatch):
    _failing_search(monkeypatch, "seed.search")
    _row, result = _go(settings, store, n_leads=4)
    report = result.gap_report
    assert report.termination == "error"
    assert report.source_failures.get("seed.search", 0) >= 1
    assert "failed on our side" in report.narrative and "unattainable" not in report.narrative
    assert report.next_steps[0].startswith("Run again")
    assert not any("Widen" in step for step in report.next_steps)


def test_a_run_in_which_nothing_failed_says_nothing_about_failures(settings, store):
    row, result = _go(settings, store, n_leads=4)
    assert "source_failures" not in row["result"]["gap_report"]
    assert "our side" not in result.gap_report.narrative
    assert result.gap_report.source_failures == {}


def test_a_report_recomputed_later_still_says_what_failed(settings, store, monkeypatch):
    real = OfflineLLM.search
    failed: list[str] = []

    async def search(self: OfflineLLM, seam: str, *args: Any, **kwargs: Any) -> Any:
        if seam == "signals.research" and not failed:
            failed.append(seam)
            raise LLMUnavailable("the search did not answer")
        return await real(self, seam, *args, **kwargs)
    monkeypatch.setattr(OfflineLLM, "search", search)

    row, result = _go(settings, store, n_leads=4)
    assert result.gap_report.source_failures == {"signals.research": 1}
    again = GapReport.model_validate(deliver_module.rerank_stored(row["result"])["gap_report"])
    assert again.source_failures == {"signals.research": 1}
    assert "1 of the searches and checks this run made failed on our side" in again.narrative


def test_a_visitor_reads_that_the_failure_was_ours_and_not_which_part_failed():
    report = deliver_module.gap_report(GoalSpec(statement="", n_leads=5), [], [], "error", 0, 0, people=False,
                                       visitor=True, source_failures={"seed.search": 3})
    run = {"status": "done", "result": {"gap_report": report.model_dump(), "leads": [], "rejected": []}}
    shown = public_view(run, token="t")["result"]["gap_report"]
    assert "3 of the searches and checks this scout made failed on our side" in shown["narrative"]
    assert "says nothing about how large the market is" in shown["narrative"]
    assert "source_failures" not in shown and "seed.search" not in str(shown)


# ── the wall clock ───────────────────────────────────────────────────────────


def test_the_seller_read_stops_at_the_wall_clock(settings, store, monkeypatch):
    real = engine_module.derive_product_model

    async def derive(*args: Any, **kwargs: Any) -> Any:
        await asyncio.sleep(3)
        return await real(*args, **kwargs)
    monkeypatch.setattr(engine_module, "derive_product_model", derive)
    _at_the_clock(monkeypatch, "understand", seconds=0.5)

    row = asyncio.run(_finished(Engine(settings, store), store, n_leads=4))
    assert row["status"] == "failed"
    assert "wall-clock ceiling" in row["error"]


def test_a_visitor_is_told_the_scouts_time_ran_out():
    code, _sentence = explain_error_text(engine_module._NOT_READ_IN_TIME[True])
    assert code == "time_limit"


def test_studies_that_never_end_are_cut_at_the_clock(settings, store, monkeypatch):
    async def studies(ctx: Any, model: Any, goal: Any, into: Any = None) -> dict:
        await asyncio.sleep(3600)
        return {}
    monkeypatch.setattr(engine_module, "run_studies", studies)
    _at_the_clock(monkeypatch, "find", seconds=2.0)

    async def go() -> dict:
        return await asyncio.wait_for(_finished(Engine(settings, store), store, n_leads=3), timeout=30)
    row = asyncio.run(go())
    assert row["status"] == "done", row.get("error")
    assert RunResult.model_validate(row["result"]).studies == {}


def test_the_search_does_not_wait_for_the_studies(settings, store, monkeypatch):
    real = engine_module.assess_company
    order: list[str] = []

    async def studies(ctx: Any, model: Any, goal: Any, into: Any = None) -> dict:
        for _ in range(200):
            if order:
                break
            await asyncio.sleep(0.01)
        order.append("studies ended")
        return {}

    async def assess(*args: Any) -> Any:
        order.append("a company read")
        return await real(*args)
    monkeypatch.setattr(engine_module, "run_studies", studies)
    monkeypatch.setattr(engine_module, "assess_company", assess)
    settings.visitor = True          # the studies run in a public scout

    _go(settings, store, n_leads=3)
    assert order.index("a company read") < order.index("studies ended")


def test_a_refused_key_in_a_study_still_fails_the_run(settings, store, monkeypatch):
    async def studies(ctx: Any, model: Any, goal: Any, into: Any = None) -> dict:
        raise LLMFatal("the key was refused")
    monkeypatch.setattr(engine_module, "run_studies", studies)
    settings.visitor = True

    row = asyncio.run(_finished(Engine(settings, store), store, n_leads=3))
    assert row["status"] == "failed" and "the key was refused" in row["error"]


def _provider_error(status: int) -> Exception:
    import httpx
    import openai
    request = httpx.Request("POST", "https://api.openai.com/v1/responses")
    if not status:
        return openai.APIConnectionError(request=request)
    kind = openai.RateLimitError if status == 429 else openai.InternalServerError
    return kind("no", response=httpx.Response(status, request=request), body=None)


@pytest.mark.parametrize("status", [429, 503, 0])
def test_a_provider_that_is_busy_is_said_to_be_and_not_called_a_fault_of_ours(settings, store, monkeypatch, status):
    """A step with no handler of its own ended the run as "internal error (RateLimitError)"."""
    async def derive(*_args: Any) -> Any:
        raise _provider_error(status)
    monkeypatch.setattr(engine_module, "derive_product_model", derive)

    row = asyncio.run(_finished(Engine(settings, store), store, n_leads=3))
    code, message = explain_error_text(row["error"]) or ("", "")
    assert (row["status"], code, row["error"]) == ("failed", "provider_busy", message)
    said = [e["message"] for e in row["events"] if e["kind"] == "error"]
    assert len(said) == 1 and said[0].startswith(message) and "internal error" not in said[0]


def test_the_engine_estimates_against_the_money_the_run_really_has(settings, store):
    row = asyncio.run(_finished(Engine(settings, store), store, n_leads=8, budget_eur=0.5))
    said = next(e["message"] for e in row["events"] if e["kind"] == "plan")
    assert "as far as the run's budget ceiling reaches" in said


def test_what_a_cut_search_had_already_found_is_listed_as_not_attempted(settings, store, monkeypatch):
    real = engine_module.Discovery.wave

    async def wave(self: Any, number: int, *args: Any, **kwargs: Any) -> Any:
        if number != 1:
            return await real(self, number, *args, **kwargs)
        self.known.add("cut-off-verkstad.example")
        await asyncio.sleep(3)
        return []
    monkeypatch.setattr(engine_module.Discovery, "wave", wave)
    _at_the_clock(monkeypatch, "find", seconds=1.0)

    _row, result = _go(settings, store, n_leads=8)
    lost = next(r for r in result.rejected if r.domain == "cut-off-verkstad.example")
    assert (lost.reason_code, lost.stage) == ("not_attempted", "clock")
    assert result.gap_report.termination == "wall_clock_ceiling"


def test_only_the_clock_cuts_a_stage_short():
    """The stage's own time-out and a refused key pass; the clock's expiry and a visitor's model clock do not."""
    ctx = SimpleNamespace(max_minutes=1.0, elapsed=0.0)

    async def raises(exc: Exception) -> None:
        raise exc

    async def go() -> None:
        for exc in (TimeoutError("its own"), LLMFatal("refused"), ValueError("a bug")):
            with pytest.raises(type(exc)):
                await engine_module._in_time(ctx, raises(exc), "default")
        assert await engine_module._in_time(ctx, raises(OutOfTime("late")), "default") == ("default", True)
        ctx.elapsed = 60.0
        assert await engine_module._in_time(ctx, asyncio.sleep(5, "answer"), "default") == ("default", True)
        in_grace = await engine_module._in_time(ctx, asyncio.sleep(0.01, "answer"), "default", grace_s=5)
        assert in_grace == ("answer", False)
    asyncio.run(go())


# ── a failure elsewhere, and what a snapshot costs ───────────────────────────


def test_a_write_that_fails_leaves_no_company_running(settings, store, monkeypatch):
    real = engine_module.assess_company
    running = 0

    async def assess(ctx: Any, goal: Any, model: Any, company: Any, excl: Any) -> Any:
        nonlocal running
        running += 1
        try:
            if company.domain != TARGET:
                await asyncio.sleep(1)
            return await real(ctx, goal, model, company, excl)
        finally:
            running -= 1

    def snapshot(*args: Any, **kwargs: Any) -> None:
        raise OSError("the disk is full")
    monkeypatch.setattr(engine_module, "assess_company", assess)
    monkeypatch.setattr(Engine, "_snapshot", snapshot)

    async def go() -> tuple[dict, int]:
        row = await _finished(Engine(settings, store), store, n_leads=3)
        return row, running
    row, still_running = asyncio.run(go())
    assert row["status"] == "failed"
    assert still_running == 0


def test_a_delivered_run_is_done_whatever_fails_around_its_ending(settings, store, monkeypatch):
    """Once the result is stored the run is delivered: a database busy at that moment, a ledger that takes no line, record
    keeping that raises and a cancel that arrives then change none of it."""
    real = Store.update_run
    busy = {"result": 1, "status": 1}
    engine = Engine(settings, store)
    cancelled: list[bool] = []

    def update_run(self: Store, run_id: str, **fields: Any) -> None:
        final = bool((fields.get("result_json") or {}).get("gap_report"))
        which = "result" if final else "status" if fields.get("status") == "done" else ""
        if busy.get(which):
            busy[which] -= 1
            raise sqlite3.OperationalError("database is locked")
        real(self, run_id, **fields)
        if final:
            cancelled.append(engine.cancel(run_id))

    def add_event(*args: Any, **kwargs: Any) -> int:
        raise sqlite3.OperationalError("database is locked")

    def record_run(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("a secret row")
    monkeypatch.setattr(Store, "update_run", update_run)
    monkeypatch.setattr(Store, "add_event", add_event)
    monkeypatch.setattr(engine_module.history, "record_run", record_run)

    async def go() -> dict:
        run_id = engine.start("nordlys.example", RunOptions(n_leads=4))
        await asyncio.wait({engine.handles[run_id].task})
        return store.get_run(run_id)
    row = asyncio.run(go())

    assert cancelled == [True] and busy == {"result": 0, "status": 0}
    assert (row["status"], row["error"]) == ("done", None) and row["result"]["leads"]


def test_live_writes_are_paced_and_the_end_is_always_written(settings, store, monkeypatch):
    real = Store.update_run
    writes: list[int] = []

    def update_run(self: Store, run_id: str, **fields: Any) -> Any:
        if fields.get("result_json") is not None:
            writes.append(len(fields["result_json"]["leads"]))
        return real(self, run_id, **fields)
    monkeypatch.setattr(Store, "update_run", update_run)
    monkeypatch.setattr(engine_module, "_SNAPSHOT_EVERY_S", 3600.0, raising=False)

    _row, result = _go(settings, store, n_leads=4)
    assert len(result.leads) >= 4
    assert len(writes) <= 5        # the first lead, what was held back, the wave's end, the drafts, the final result
    assert writes[-1] == len(result.leads)


def test_a_held_back_write_lands_and_never_after_the_final_one(monkeypatch):
    monkeypatch.setattr(engine_module, "_SNAPSHOT_EVERY_S", 0.05)
    engine = Engine.__new__(Engine)
    written: list[str] = []

    def snapshot(ctx: Any, state: Any, *, termination: str, final: bool) -> None:
        state.snapshot_at = asyncio.get_running_loop().time()
        written.append("final" if final else "live")
    engine._snapshot = snapshot
    ctx = SimpleNamespace(run_id="r")

    async def go() -> None:
        state = SimpleNamespace(leads=[], snapshot_at=0.0, snapshot_due=None)
        engine._snapshot_soon(ctx, state)           # at once
        engine._snapshot_soon(ctx, state)           # held back
        engine._snapshot_soon(ctx, state)           # covered by the one held back
        assert written == ["live"]
        await asyncio.sleep(0.15)
        assert written == ["live", "live"]
    asyncio.run(go())


# ── an edit at the plan pause ────────────────────────────────────────────────


async def _parked(store: Store, run_id: str, stage: str) -> None:
    for _ in range(2000):
        run = store.get_run(run_id)
        assert run is not None and run["status"] not in ("failed", "cancelled"), run
        if run["status"] == "awaiting_user" and run["stage"] == stage:
            return
        await asyncio.sleep(0.01)
    raise AssertionError(f"never parked at {stage}")


async def _edited_at_the_plan(settings, store: Store, patch: dict, **options: Any) -> tuple[dict, dict, list[str]]:
    """``(the plan shown at the pause, the finished run, what the search was asked after the approval)``."""
    engine = Engine(settings, store)
    run_id = engine.start("nordlys.example", RunOptions(review=True, **options))
    await _parked(store, run_id, "model")
    assert engine.approve(run_id, "model", {})
    await _parked(store, run_id, "plan")
    shown = store.get_run(run_id)["plan"]
    llm = engine.handles[run_id].ctx.llm
    before = len(llm.received)
    assert engine.approve(run_id, "plan", {"options": patch})
    await engine.handles[run_id].task
    run = store.get_run(run_id)
    assert run["status"] == "done", run.get("error")
    return shown, run, [user for seam, user in llm.received[before:] if seam == "seed.search"]


def test_an_edit_at_the_plan_pause_is_estimated_again(settings, store):
    shown, run, _asked = asyncio.run(_edited_at_the_plan(settings, store, {"n_leads": 9}, n_leads=3))
    assert run["plan"]["preview"]["est_cost_eur"] > shown["preview"]["est_cost_eur"]
    assert run["plan"]["preview"]["est_minutes"] >= shown["preview"]["est_minutes"]
    assert run["plan"]["preview"]["narrative"] != shown["preview"]["narrative"]


def test_a_market_changed_at_the_plan_pause_is_what_gets_searched(settings, store):
    shown, run, asked = asyncio.run(
        _edited_at_the_plan(settings, store, {"geographies": ["Norway"]}, n_leads=3, geographies=["Sweden"]))
    assert any("Norway" in angle for angle in run["plan"]["seed_queries"])
    assert asked and any("Norway" in user for user in asked)
    assert not any("Operating companies in Sweden" in user for user in asked)


def test_an_exclusion_and_a_named_target_added_at_the_plan_pause_reach_the_queue(settings, store):
    patch = {"exclusions": [TARGET], "target_list": ["gotland-glas.example"]}
    _shown, run, _asked = asyncio.run(_edited_at_the_plan(settings, store, patch, n_leads=3))
    result = RunResult.model_validate(run["result"])
    dropped = next(r for r in result.rejected if r.domain == TARGET)
    assert (dropped.reason_code, dropped.stage) == ("excluded_by_seller", "plan")
    listed = next(l for l in result.leads if l.company.domain == "gotland-glas.example")
    assert listed.company.origin == "seller_list"


def test_an_offer_or_playbook_posted_at_the_plan_pause_is_refused(serve):
    client = serve()
    run_id = client.post("/api/runs", json={"website": SITE, "options": {"n_leads": 3, "review": True}},
                         headers=CSRF).json()["run_id"]
    await_status(client, run_id, "awaiting_user")
    assert client.post(f"/api/runs/{run_id}/approve", json={"stage": "model"}, headers=CSRF).json() == {"ok": True}

    wait_until(lambda: (run := client.get(f"/api/runs/{run_id}").json())["stage"] == "plan"
               and run["status"] == "awaiting_user")
    model = client.get(f"/api/runs/{run_id}").json()["model"]
    refused = client.post(f"/api/runs/{run_id}/approve", json={"stage": "plan", "model": model}, headers=CSRF)
    assert refused.status_code == 422 and "first review" in refused.text
    assert client.get(f"/api/runs/{run_id}").json()["status"] == "awaiting_user"   # still parked: nothing was released
    assert client.post(f"/api/runs/{run_id}/approve", json={"stage": "plan"}, headers=CSRF).json() == {"ok": True}
    await_status(client, run_id, "done")


# ── the same run, the same result ────────────────────────────────────────────


@pytest.mark.parametrize("people,n", [(False, 3), (True, 3), (True, 4)])
def test_the_leads_delivered_do_not_depend_on_which_company_finished_first(tmp_path, monkeypatch, people, n):
    from dataclasses import replace

    from phiuto.config import Settings

    real = (Gateway.fetch, OfflineLLM.structured, OfflineLLM.agent)

    def late(call: Any, rng: random.Random) -> Any:
        async def inner(*args: Any, **kwargs: Any) -> Any:
            await asyncio.sleep(rng.random() * 0.02)
            return await call(*args, **kwargs)
        return inner

    outcomes = set()
    for seed in range(6):
        rng = random.Random(seed)
        for target, name, call in zip((Gateway, OfflineLLM, OfflineLLM), ("fetch", "structured", "agent"), real):
            monkeypatch.setattr(target, name, late(call, rng))
        base = Settings(offline=True, data_dir=tmp_path / str(seed), per_domain_interval_s=0.0)
        settings = replace(base, people=people)
        _row, result = _go(settings, Store(settings.db_path), n_leads=n)
        outcomes.add((tuple((l.company.domain, l.confidence.headline) for l in result.leads),
                      tuple(sorted((r.domain, r.reason_code) for r in result.rejected))))
    assert len(outcomes) == 1, outcomes


def _through_the_gate(order_of_arrival: list[int], ceilings: list[float], scores: list[float | None],
                      need: int, slack: int) -> set[int]:
    """Companies reach the gate in ``order_of_arrival``; ``scores[i]`` None means company ``i`` leaves before it, a
    score below 0.5 that it is researched and then does not count. Returns those admitted."""
    async def go() -> set[int]:
        gate = RankedGate(need=need, slack=slack, ceilings=ceilings, stopped=lambda: False)
        admitted: set[int] = set()

        async def company(order: int) -> None:
            score = scores[order]
            if score is None:
                gate.settle(order)
                return
            ticket = await gate.enter(score, order)
            if ticket is None:
                return
            admitted.add(order)
            await asyncio.sleep(0)
            ticket.release(counted=score >= 0.5)

        tasks = []
        for order in order_of_arrival:
            tasks.append(asyncio.ensure_future(company(order)))
            await asyncio.sleep(0)
        await asyncio.wait_for(asyncio.gather(*tasks), timeout=5)
        return admitted
    return asyncio.run(go())


def test_who_passes_the_gate_does_not_depend_on_who_arrived_first():
    rng = random.Random(7)
    for trial in range(60):
        size = rng.randint(2, 9)
        ceilings = [rng.choice([1.0, 0.8, 0.6]) for _ in range(size)]
        scores = [None if rng.random() < 0.25 else round(top * rng.choice([1.0, 0.8, 0.4]), 2) for top in ceilings]
        need, slack = rng.randint(1, 4), rng.randint(0, 2)
        results = set()
        for _ in range(8):
            arrival = rng.sample(range(size), size)
            results.add(frozenset(_through_the_gate(arrival, ceilings, scores, need, slack)))
        assert len(results) == 1, (trial, ceilings, scores, need, slack, results)


def test_a_failed_voice_check_is_logged_by_its_type_only(caplog):
    class Jev:
        async def evaluate_score(self, *args: Any, **kwargs: Any) -> Any:
            raise RuntimeError("quoting a page that names Testa Testsson")

    ctx = SimpleNamespace(jev=Jev(), llm=None, emit_jev=lambda *a, **k: None, s=SimpleNamespace(use_jev=True))
    with caplog.at_level(logging.WARNING, logger="phiuto.deliver"):
        assert asyncio.run(deliver_module.audit_approach_voice(ctx, "A short note.")).passed
    assert "RuntimeError" in caplog.text and "Testsson" not in caplog.text
