"""What a run says about itself when it stops short: a failure of ours is blamed on us and nothing else is, a company
kept waiting by the run's own clock is not told it was slow, and a study that finished is not lost with one that did
not."""

from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace
from typing import Any

import pytest

from phiuto import engine as engine_module
from phiuto import studies as studies_module
from phiuto.deliver import PEOPLE_SEARCH_FAILED, gap_report
from phiuto.engine import Engine
from phiuto.gateway import FetchResult, Gateway
from phiuto.models import Company, GoalSpec, Lead, Rejected, Study

from .test_engine_robustness import _at_the_clock, _go

SELLER = "nordlys.example"


# ── "most of what it tried failed on our side" ───────────────────────────────


def _rows(n: int, stage: str, code: str = "not_attempted") -> list[Rejected]:
    return [Rejected(company_name=f"{stage} {i}", domain=f"{stage}-{i}.example", reason_code=code, stage=stage,
                     reason="x") for i in range(n)]


def _screened(n: int) -> list[Rejected]:
    return _rows(n, "website", "unresolvable_entity")


def _mostly_ours(settings, store, rejected: list[Rejected], leads: list[Lead] | None = None) -> bool:
    state = engine_module._FindState(goal=GoalSpec(statement="x", n_leads=10), model=None, rejected=rejected,
                                     leads=leads or [])
    state.calls.made["seed.search"] = 8             # every search worked
    return Engine(settings, store)._mostly_ours(SimpleNamespace(sources=None), state)


def test_one_fault_among_many_companies_read_and_screened_out_is_not_most_of_the_run(settings, store):
    assert not _mostly_ours(settings, store, _screened(39) + _rows(1, "internal_error"))


def test_every_fetch_giving_out_is_our_failure(settings, store):
    assert _mostly_ours(settings, store, _rows(40, "fetch_failed"))


def test_exactly_half_is_not_most(settings, store):
    judged = _screened(3) + _rows(2, "criteria", "failed_hard_criterion")
    assert not _mostly_ours(settings, store, judged + _rows(3, "fetch_failed") + _rows(2, "internal_error"))
    assert _mostly_ours(settings, store, judged + _rows(4, "fetch_failed") + _rows(2, "internal_error"))


def test_a_company_never_read_counts_for_neither_side(settings, store):
    never = [row for stage in ("queue", "clock", "budget", "fatal", "seed", "register", "plan", "dedupe")
             for row in _rows(5, stage)]
    assert _mostly_ours(settings, store, never + _rows(2, "fetch_failed"))
    assert not _mostly_ours(settings, store, never)


def test_a_site_that_refuses_ai_reading_was_tried_and_is_no_fault_of_ours(settings, store):
    assert not _mostly_ours(settings, store, _rows(40, "ai_preference"))
    assert not _mostly_ours(settings, store, _rows(39, "ai_preference") + _rows(1, "internal_error"))


def test_a_lead_whose_people_search_failed_still_counts_as_our_failure(settings, store):
    def lead(domain: str, gaps: list[str]) -> Lead:
        company = Company(id=domain, name=domain, domain=domain, website=f"https://{domain}")
        return Lead(id=domain, status="company_only", company=company, gaps=gaps)

    failed = [lead("a.example", [PEOPLE_SEARCH_FAILED]), lead("b.example", [PEOPLE_SEARCH_FAILED])]
    assert _mostly_ours(settings, store, [], failed)
    assert not _mostly_ours(settings, store, _screened(2), failed)


def test_the_report_of_fetches_that_gave_out_blames_us_and_no_criterion():
    report = gap_report(GoalSpec(statement="x", n_leads=10), [], _rows(40, "fetch_failed"), "error", 40, 0)
    assert "failed on our side" in report.narrative and "stopped on an error" not in report.narrative
    assert report.next_steps[0].startswith("Run again") and not any("Widen" in s for s in report.next_steps)


def _sites(monkeypatch, answer: Any) -> None:
    """Every site but the seller's own answers with ``answer(the real fetch's result)``."""
    real = Gateway.fetch

    async def fetch(self: Gateway, raw_url: str, **kwargs: Any) -> FetchResult:
        result = await real(self, raw_url, **kwargs)
        return result if SELLER in raw_url else answer(result)
    monkeypatch.setattr(Gateway, "fetch", fetch)


def test_a_run_whose_every_fetch_gave_out_says_the_failure_was_ours(settings, store, monkeypatch):
    _sites(monkeypatch, lambda real: FetchResult(url=real.url, final_url=real.url, outcome="timeout"))
    _row, result = _go(settings, store, n_leads=4)
    assert {r.stage for r in result.rejected if r.stage in ("website", "criteria", "fetch_failed")} == {"fetch_failed"}
    report = result.gap_report
    assert report.termination == "error"
    assert "failed on our side" in report.narrative and "smaller than it seems" not in report.narrative
    assert report.next_steps[0].startswith("Run again")


@pytest.mark.parametrize("max_waves", [1, 3])
def test_a_run_of_nothing_but_refusals_blames_neither_us_nor_the_market(settings, store, monkeypatch, max_waves):
    settings.max_waves = max_waves              # one wave ends "unattainable", more end on diminishing returns
    # every candidate's site answers, and says no
    _sites(monkeypatch, lambda real: FetchResult(url=real.url, final_url=real.url, html="<p>x</p>", ai_use="refused"))
    _row, result = _go(settings, store, n_leads=4)
    assert not result.leads
    assert any(r.stage == "ai_preference" for r in result.rejected)
    assert not any(r.stage in ("website", "criteria") for r in result.rejected)
    report = result.gap_report
    assert report.termination != "error" and "on our side" not in report.narrative
    assert "not to be read by AI systems" in report.narrative
    assert "says nothing about how large the market is" in report.narrative
    assert "smaller than it seems" not in report.narrative
    assert not any("doing the most rejecting" in step for step in report.next_steps)


def test_refusals_beside_companies_that_were_judged_leave_the_report_as_it_was():
    rejected = _rows(3, "ai_preference") + _rows(2, "criteria", "failed_hard_criterion")
    report = gap_report(GoalSpec(statement="x", n_leads=10), [], rejected, "unattainable_within_constraints", 5, 0)
    assert "smaller than it seems" in report.narrative
    assert any("doing the most rejecting" in step for step in report.next_steps)


# ── the clock that cut a company ─────────────────────────────────────────────


def _wave(settings, store, monkeypatch, *, company_s: float, run_s: float, research_s: float, companies: int):
    """One wave of ``companies`` through the real admission gate, each researched for ``research_s``."""
    settings.people, settings.deep_slack, settings.candidate_prior = False, 0, False
    monkeypatch.setattr(engine_module, "_COMPANY_SECONDS", company_s)

    async def company_signals(*args: Any) -> None:
        return None

    async def research(*args: Any) -> Any:
        await asyncio.sleep(research_s)
        return SimpleNamespace()

    monkeypatch.setattr(engine_module, "find_company_signals", company_signals)
    monkeypatch.setattr(engine_module, "finish_signals", research)
    engine = Engine(settings, store)

    async def process(ctx: Any, state: Any, excl: Any, company: Company) -> Rejected:
        held = engine_module._CURRENT_HELD.get()
        got = await engine._signals(ctx, state, SimpleNamespace(fit="fit", company=company), None, held)
        return Rejected(company_name=company.name, domain=company.domain, reason_code="not_attempted", stage="queue",
                        reason="researched" if got is not None else "refused")
    monkeypatch.setattr(engine, "_process_company", process)

    started = time.monotonic()

    class Run:
        max_minutes, cancelled, moderation, s = run_s / 60, False, None, settings
        elapsed = property(lambda self: time.monotonic() - started)
        out_of_time = property(lambda self: self.elapsed > run_s)

        def emit(self, *args: Any, **kwargs: Any) -> None:
            pass

    queue = [Company(id=f"c{i}", name=f"Company {i}", domain=f"c{i}.example", website=f"https://c{i}.example")
             for i in range(companies)]
    state = engine_module._FindState(goal=GoalSpec(statement="x", n_leads=1), model=None, rejected=[], people=False)
    asyncio.run(engine._process_wave(Run(), state, None, queue))
    return state


def test_a_company_waiting_at_the_gate_when_the_run_clock_ends_is_told_that(settings, store, monkeypatch):
    # more than a company's own limit is left when each starts, and the run's clock is what ends the wait
    state = _wave(settings, store, monkeypatch, company_s=0.7, run_s=1.0, research_s=30, companies=5)
    said = {r.domain: r.reason for r in state.rejected}
    assert len(said) == 5 and state.time_hit
    # the first was researched past its own limit with run time to spare: that sentence stays true for it
    assert "took longer than 0.7 seconds" in said.pop("c0.example")
    assert all("wall-clock ceiling was reached" in reason for reason in said.values()), said


def test_a_company_past_its_own_limit_with_run_time_to_spare_is_still_told_it_was_slow(settings, store, monkeypatch):
    state = _wave(settings, store, monkeypatch, company_s=0.2, run_s=60, research_s=30, companies=1)
    assert "took longer than 0.2 seconds" in state.rejected[0].reason
    assert not state.time_hit


# ── a study that finished ────────────────────────────────────────────────────


def test_a_finished_study_survives_the_clock_that_cuts_the_next_one(settings, store, monkeypatch):
    async def quick(ctx: Any, model: Any, goal: Any) -> Study:
        return Study(study="reddit", source="search", n_queries=1)

    async def endless(ctx: Any, model: Any, goal: Any) -> Study:
        await asyncio.sleep(3600)
        raise AssertionError("never answered")

    monkeypatch.setattr(studies_module, "RUN_STUDIES", (("reddit", quick), ("hackernews", endless)))
    _at_the_clock(monkeypatch, "find", seconds=2.0)
    settings.visitor, settings.linkedin_company_lookup = True, False
    _row, result = _go(settings, store, n_leads=3)
    assert list(result.studies) == ["reddit"]
