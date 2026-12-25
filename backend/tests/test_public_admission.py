"""Public mode — admission fairness, the spend reservation and the watchdog (ledger Rulings 17 REVISED and 19;
docs/security/HANDOFF-v1-public-mode.md §3.3 and §6).

One address must not be able to take every run slot or most of the day: one live scout per visitor, and at most a
share of the day's € ceiling per visitor, both kept in memory (Ruling 3: no address, and no hash of one, is stored).
The day's ceiling counts every scout at its whole budget from the moment it starts — a reservation in ``run_spend``
— until its cost settles it (conservatively: ``tenancy.SETTLE_SAFETY``), so a crash errs towards spending less, never
more. A scout stuck past its own time is cancelled by the supervisor, and abandoned if its teardown never returns.
Offline, no network, no key; every address is from the documentation ranges."""

from __future__ import annotations

import asyncio
import gc
import logging
import math
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from typing import Any

import pytest

import phiuto.engine as engine_module
import phiuto.tenancy as tenancy
from phiuto import auth
from phiuto.config import Settings
from phiuto.control import ControlPlane
from phiuto.engine import Engine
from phiuto.store import Store
from phiuto.tenancy import PublicScout, RunRefused, Runs, open_tenancy
from tests.conftest import SITE, FakeClock, service_secret
from tests.test_public_mode import (VISITOR, Clock, HeldEngine, held, public_config, public_runs, until, ws_dirs,
                                    ws_of)

UTC = timezone.utc
OTHER = "198.51.100.7"
BUSY = "You already have a scout running. It will finish in a few minutes."
SHARE = "You have used your share of today's scouts. Try again tomorrow."
OVERTIME = "This scout ran past its time limit and was stopped. What it found is kept."
# what a close error's message can carry — a page's text, a person's name — and so must never reach a log
PAGE_TEXT = "PAGE-TEXT-Anna-Svensson"


async def end(runs: Runs, scout: PublicScout) -> None:
    """Cancel a held scout and let its supervisor settle it."""
    found = runs.public_lookup(scout.token)
    assert found is not None
    assert runs.cancel(found[0], scout.run_id)
    await runs.wait(scout.run_id)
    await asyncio.sleep(0)


def at_rest(settings: Settings, control: ControlPlane) -> tuple[Any, ...]:
    """Everything a start could leave behind: directories, handles, the spend ledger."""
    return (ws_dirs(settings), control.public_runs_older_than("9999-12-31T00:00:00+00:00"), control.spend_rows_today())


# ── one visitor, one live scout ──────────────────────────────────────────────


def test_one_visitor_has_one_live_scout_at_a_time_and_nobody_else_waits_for_it(settings):
    async def body() -> None:
        control, runs = public_runs(settings, engine_factory=held(meter_eur=0.5))
        first = runs.start_public(SITE, client_ip="2001:db8:0:1::7")
        with pytest.raises(RunRefused) as busy:
            runs.start_public(SITE, client_ip="2001:db8:0:1::99")          # the same /64 is the same visitor
        assert (busy.value.code, busy.value.http_status, busy.value.message) == ("visitor_busy", 429, BUSY)
        assert runs.admission_state_for("2001:db8:0:1::99") == (False, "visitor_busy")
        assert runs.admission_state() == (True, "ok"), "the service-wide answer is nobody's own"
        runs.start_public(SITE, client_ip=VISITOR)                         # another visitor is not held up
        assert runs.active() == 2 and runs.admission_state_for(VISITOR) == (False, "visitor_busy")
        await end(runs, first)
        assert runs.admission_state_for("2001:db8:0:1::7") == (True, "ok")
        runs.start_public(SITE, client_ip="2001:db8:0:1::7")               # its scout has ended
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_a_visitor_may_hold_at_most_their_share_of_the_day(settings):
    """40 € a day at a 0.25 share is 10 € a visitor. A scout counts at its whole 4 € budget while it runs and at
    its settled cost once it has ended — its meter times ``SETTLE_SAFETY`` (1.5) — so a visitor whose scouts meter
    1 € gets five, not two."""
    async def body() -> None:
        control, runs = public_runs(settings, public_config(max_daily_spend_eur=40.0),
                                    engine_factory=held(meter_eur=4.0))
        for _ in range(2):                                                  # 0 + 4 ≤ 10, then 6 + 4 ≤ 10
            await end(runs, runs.start_public(SITE, client_ip=VISITOR))
        with pytest.raises(RunRefused) as share:
            runs.start_public(SITE, client_ip=VISITOR)                      # 12 + 4 > 10
        assert (share.value.code, share.value.http_status, share.value.message) == ("visitor_share", 429, SHARE)
        assert runs.admission_state_for(VISITOR) == (False, "visitor_share")
        assert runs.admission_state() == (True, "ok") and control.spend_today() == pytest.approx(12.0)
        runs._engine_factory = held(meter_eur=1.0)
        admitted = 0
        while runs.admission_state_for(OTHER) == (True, "ok") and admitted < 20:
            await end(runs, runs.start_public(SITE, client_ip=OTHER))
            admitted += 1
        assert admitted == 5 and runs.admission_state_for(OTHER) == (False, "visitor_share")    # 6 + 4 ≤ 10 < 7.5 + 4
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_a_visitors_share_starts_again_on_the_next_utc_day_and_a_late_scout_is_the_old_days(settings):
    """Kept in memory and reset when the UTC day changes (and on a restart). A scout that started before midnight
    was counted against the day it started — the control plane's ``day`` column says the same — so what it costs
    when it ends after midnight is not charged to the new day."""
    async def body() -> None:
        clock = Clock(datetime(2026, 9, 29, 23, 0, tzinfo=UTC))
        control, runs = public_runs(settings, public_config(max_visitor_share=0.05), clock=clock,
                                    engine_factory=held(meter_eur=4.0))          # 5 € a visitor
        await end(runs, runs.start_public(SITE, client_ip=VISITOR))
        assert runs.admission_state_for(VISITOR) == (False, "visitor_share")     # 4 + 4 > 5
        late = runs.start_public(SITE, client_ip=OTHER)
        clock.advance(hours=1, minutes=1)
        assert runs.admission_state_for(VISITOR) == (True, "ok")
        # it spends past its reservation, and ends after midnight
        runs._live[late.run_id].engine.handles[late.run_id].ctx.llm.meter.total_eur = 6.0
        await end(runs, late)
        assert runs.admission_state_for(OTHER) == (True, "ok"), "yesterday's scout is not charged to today"
        await runs.shutdown()
        control.close()

    asyncio.run(body())


@pytest.mark.parametrize("refusal", ["visitor_busy", "visitor_share", "budget_paused", "at_capacity", "closing",
                                     "no_key"])
def test_a_refused_scout_leaves_nothing_behind(settings, refusal):
    """Every refusal is decided before a workspace directory, a handle or a reservation exists."""
    async def body() -> None:
        hosting = {"visitor_share": public_config(max_visitor_share=0.05),
                   "budget_paused": public_config(max_daily_spend_eur=4.0, max_visitor_share=1.0),
                   "at_capacity": public_config(max_runs_global=1)}.get(refusal, public_config())
        base = Settings(offline=False, data_dir=settings.data_dir) if refusal == "no_key" else settings
        control, runs = public_runs(base, hosting, engine_factory=held(meter_eur=4.0))
        if refusal == "visitor_share":
            await end(runs, runs.start_public(SITE, client_ip=VISITOR))
        elif refusal in {"visitor_busy", "budget_paused", "at_capacity"}:
            runs.start_public(SITE, client_ip=OTHER if refusal != "visitor_busy" else VISITOR)
        elif refusal == "closing":
            await runs.shutdown()
        before, live = at_rest(settings, control), dict(runs._live)
        with pytest.raises(RunRefused) as refused:
            runs.start_public(SITE, client_ip=VISITOR)
        assert refused.value.code == {"closing": "at_capacity"}.get(refusal, refusal)
        assert at_rest(settings, control) == before and runs._live == live
        await runs.shutdown()
        control.close()

    asyncio.run(body())


# ── the reservation ──────────────────────────────────────────────────────────


def test_a_live_scout_is_counted_at_its_whole_budget_until_its_real_cost_settles_it(settings):
    async def body() -> None:
        control, runs = public_runs(settings, engine_factory=held(meter_eur=1.25))
        scout = runs.start_public(SITE, client_ip=VISITOR)
        assert control.spend_rows_today() == [{"run_id": scout.run_id, "cost_eur": 4.0, "settled": False}]
        assert control.spend_today() == pytest.approx(4.0)
        await end(runs, scout)
        assert control.spend_rows_today() == [{"run_id": scout.run_id, "cost_eur": 1.875, "settled": True}]   # × 1.5
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_a_scout_settles_at_its_larger_known_cost_times_the_safety_factor_and_so_does_its_visitor(settings):
    """HANDOFF §6 "Meter under-counts": the meter misses the SDK's retries and timeouts and prices web_search_preview
    low (Ruling 37, L1), so settling a scout at its meter handed the day back money the operator's bill never got
    back. Until L1 meters those, a scout settles at ``SETTLE_SAFETY`` (1.5) times the LARGER of its meter and its
    row's last snapshot — never below either — and the visitor's share takes the same figure."""
    assert tenancy.SETTLE_SAFETY == 1.5

    async def body() -> None:
        control, runs = public_runs(settings, public_config(max_daily_spend_eur=40.0),      # 10 € a visitor
                                    engine_factory=held(meter_eur=1.25))
        first = runs.start_public(SITE, client_ip=VISITOR)
        found = runs.public_lookup(first.token)
        assert found is not None
        runs.workspaces.store_for(found[0]).update_run(first.run_id, result_json={"leads": [], "total_cost_eur": 2.0})
        await end(runs, first)
        assert control.spend_rows_today() == [{"run_id": first.run_id, "cost_eur": 3.0, "settled": True}], \
            "max(1.25 metered, 2.0 snapshot) × 1.5"
        for _ in range(2):                                   # 3 + 4 ≤ 10, then 4.875 + 4 ≤ 10; each settles 1.875
            await end(runs, runs.start_public(SITE, client_ip=VISITOR))
        # 6.75 + 4 > 10. At the bare meter (2 + 1.25 + 1.25 = 4.5) the visitor would still be let in
        assert runs.admission_state_for(VISITOR) == (False, "visitor_share")
        assert control.spend_today() == pytest.approx(6.75)
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_a_scout_whose_cost_nobody_knows_keeps_its_whole_reservation(settings):
    """No meter (the engine never built one) and no snapshot on its row: an unknown cost is never counted as 0."""
    async def body() -> None:
        control, runs = public_runs(settings, engine_factory=held())
        scout = runs.start_public(SITE, client_ip=VISITOR)
        await end(runs, scout)
        assert control.spend_rows_today() == [{"run_id": scout.run_id, "cost_eur": 4.0, "settled": False}]
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_the_day_admits_a_scout_only_while_its_whole_budget_still_fits_under_the_ceiling(settings):
    """``spend_today() + budget > ceiling`` refuses: never over-commit. 8 € a day holds two 4 € scouts exactly."""
    async def body() -> None:
        control, runs = public_runs(settings, public_config(max_daily_spend_eur=8.0, max_visitor_share=1.0,
                                                            max_runs_global=5), engine_factory=held(meter_eur=0.5))
        first = runs.start_public(SITE, client_ip="198.51.100.1")               # 0 + 4 ≤ 8
        assert runs.admission_state() == (True, "ok")                           # 4 + 4 = 8: still fits
        runs.start_public(SITE, client_ip="198.51.100.2")
        assert runs.admission_state() == (False, "daily_cap") and control.spend_today() == pytest.approx(8.0)
        with pytest.raises(RunRefused) as paused:
            runs.start_public(SITE, client_ip="198.51.100.3")                   # 8 + 4 > 8
        assert (paused.value.code, paused.value.http_status) == ("budget_paused", 429)
        assert paused.value.message == "Phiuto has reached today's limit for new scouts. It opens again tomorrow."
        assert runs.admission_state_for("198.51.100.3") == (False, "daily_cap")
        await end(runs, first)                                          # settles at 0.5 × 1.5: 4.75 + 4 > 8
        assert control.spend_today() == pytest.approx(4.75) and runs.admission_state() == (False, "daily_cap")
        control.settle_spend(control.spend_rows_today()[1]["run_id"], 3.25)     # 4.0 + 4 = 8: fits again
        assert runs.admission_state() == (True, "ok")
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_the_day_never_loses_a_scout_between_its_end_and_its_settling(settings):
    """A scout's done-callback settles it a loop turn after its task ends. In that turn the day still holds the
    ended scout at its whole reservation — its row is there, unsettled — and the next turn replaces the reservation
    with the settled cost in one step, so there is no moment at which the scout is counted at nothing."""
    async def body() -> None:
        control, runs = public_runs(settings, public_config(max_daily_spend_eur=8.0, max_visitor_share=1.0),
                                    engine_factory=held(meter_eur=2.0))
        first = runs.start_public(SITE, client_ip=VISITOR)
        second = runs.start_public(SITE, client_ip=OTHER)
        task = runs._live[first.run_id].task
        task.cancel()
        await asyncio.sleep(0)
        assert task.done() and first.run_id in runs._live, "ended, and not settled yet"
        assert control.spend_rows_today() == [{"run_id": first.run_id, "cost_eur": 4.0, "settled": False},
                                              {"run_id": second.run_id, "cost_eur": 4.0, "settled": False}]
        assert runs.admission_state() == (False, "daily_cap")
        await asyncio.sleep(0)
        assert first.run_id not in runs._live
        assert control.spend_rows_today() == [{"run_id": first.run_id, "cost_eur": 3.0, "settled": True},
                                              {"run_id": second.run_id, "cost_eur": 4.0, "settled": False}]
        assert runs.admission_state() == (False, "daily_cap")                  # 7 + 4 > 8
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_a_reservation_settles_once_to_the_real_cost_even_above_it(tmp_path):
    clock = Clock(datetime(2026, 9, 29, 23, 30, tzinfo=UTC))
    plane = ControlPlane(tmp_path / "control.sqlite3", service_secret(), clock=clock, require_secret=True)
    run, other, odd = "a1" * 6, "b2" * 6, "c3" * 6
    assert plane.reserve_spend(run, 4.0) is True and plane.reserve_spend(run, 9.0) is False    # the first stands
    assert plane.spend_today() == pytest.approx(4.0)
    assert plane.settle_spend(run, 5.5) is True, "a meter can pass its ceiling by the one call that crossed it"
    assert plane.settle_spend(run, 1.0) is False and plane.spend_today() == pytest.approx(5.5)
    assert plane.settle_spend(other, 1.0) is False, "nothing reserved, nothing to settle"
    plane.reserve_spend(odd, 4.0)
    for nonsense in (math.nan, math.inf, -1.0, True):
        assert plane.settle_spend(odd, nonsense) is False, nonsense     # type: ignore[arg-type]
    assert plane.spend_rows_today() == [{"run_id": run, "cost_eur": 5.5, "settled": True},
                                        {"run_id": odd, "cost_eur": 4.0, "settled": False}]
    for nonsense in (math.nan, math.inf, -0.5):
        with pytest.raises(ValueError):
            plane.reserve_spend(other, nonsense)
    clock.advance(hours=1)                                   # past midnight UTC: a new day starts from nothing
    assert plane.spend_today() == 0.0 and plane.spend_rows_today() == []
    assert plane.settle_spend(odd, 0.25) is True, "a scout that ends after midnight settles its own day's row"
    clock.advance(hours=-1)
    assert plane.spend_today() == pytest.approx(5.75)
    plane.close()


def test_a_scout_the_server_died_under_keeps_its_whole_reservation_after_the_boot(settings):
    """HANDOFF §6: recorded only at a run's end, a crash forgot the spend of every run in flight, and the day
    started again from what had settled. Its reservation stays whole instead: what it spent after its last
    snapshot is unknown, and the boot's reconcile does not guess."""
    control, workspaces = open_tenancy(settings, public_config())
    ws_id, stranded = "d4" * 6, uuid.uuid4().hex[:12]
    store = workspaces.store_for(ws_id)
    store.create_run(stranded, "https://nordlys.example", {})
    store.update_run(stranded, status="running", result_json={"leads": [], "total_cost_eur": 0.6})
    control.reserve_spend(stranded, 4.0)
    control.add_public_run(stranded, ws_id)
    workspaces.close_all()                                          # the process dies
    runs = Runs(workspaces, settings, public_config(), control=control)
    assert runs.reconcile_on_boot() == 1 and runs.reconcile_on_boot() == 0
    assert control.spend_rows_today() == [{"run_id": stranded, "cost_eur": 4.0, "settled": False}]
    workspaces.close_all()
    control.close()


def test_a_failed_start_leaves_no_reservation_standing(settings, monkeypatch):
    """The start failed after its reservation was written, before its task took a step: it spent nothing, and it
    must not hold 4 € of the day."""
    async def body() -> None:
        control, runs = public_runs(settings, engine_factory=held())

        def locked(*_args: Any) -> None:
            raise sqlite3.OperationalError("database is locked")

        monkeypatch.setattr(control, "add_public_run", locked)
        with pytest.raises(sqlite3.OperationalError):
            runs.start_public(SITE, client_ip=VISITOR)
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        assert control.spend_today() == 0.0 and runs._live == {} and ws_dirs(settings) == []
        assert runs.admission_state_for(VISITOR) == (True, "ok"), "nor any of the visitor's share"
        await runs.shutdown()
        control.close()

    asyncio.run(body())


# ── the watchdog ─────────────────────────────────────────────────────────────


class Stuck(HeldEngine):
    """A scout whose await never returns control to the engine's own clock checks, which unwinds for a while once
    cancelled (a Chromium page closing does) — and whose own cancel() finds nothing to cancel, so the supervisor
    cancels the task itself."""

    async def _body(self) -> None:
        try:
            await asyncio.sleep(3600)
        finally:
            await asyncio.shield(asyncio.sleep(1.0))

    def cancel(self, run_id: str) -> bool:
        return False


def test_the_watchdog_stops_a_scout_past_its_time_and_counts_it_until_it_has_unwound(settings):
    async def body() -> None:
        control, runs = public_runs(settings, public_config(max_minutes=0.001, watchdog_grace_s=0.05),
                                    engine_factory=lambda s, store: Stuck(s, store, 0.25))
        scout = runs.start_public(SITE, client_ip=VISITOR)
        found = runs.public_lookup(scout.token)
        assert found is not None
        live = runs._live[scout.run_id]
        await until(lambda: live.stopping == "watchdog", "the watchdog")        # 0.06 s + 0.05 s of grace
        assert not live.task.done() and runs.active() == 1, "unwinding, and still holding its slot"
        assert runs.admission_state_for(VISITOR) == (False, "visitor_busy")
        abandon = live.watchdog
        assert abandon is not None, "a second timer stands behind the cancel"
        await runs.wait(scout.run_id)
        await asyncio.sleep(0)
        assert abandon.cancelled(), "a scout that unwound in time disarms its abandonment"
        with runs.workspaces.reading(found[0]) as store:
            events = store.events_after(scout.run_id, 0)
            status = store.get_run(scout.run_id)["status"]
        warned = [(e["message"], e["data"]) for e in events if e["kind"] == "warn"]
        assert warned == [(OVERTIME, {"reason": "time_limit"})]
        assert status == "cancelled" and runs.active() == 0 and runs._live == {}
        assert control.spend_rows_today() == [{"run_id": scout.run_id, "cost_eur": 0.375, "settled": True}]
        await runs.shutdown()
        control.close()

    asyncio.run(body())


async def hang_until(release: asyncio.Event) -> None:
    """Wait for ``release`` through every cancel: a close that never returns, not even to a cancel."""
    while not release.is_set():
        try:
            await release.wait()
        except asyncio.CancelledError:
            continue                     # swallowed: the second cancel does not end it either


def unretrieved_or_page_text(records: list[logging.LogRecord]) -> list[str]:
    """Every log line that is asyncio's "never retrieved" traceback, or that carries ``PAGE_TEXT`` in its message or
    in the exception it prints — what common.md forbids: an exception's message is never logged."""
    return [r.getMessage() for r in records
            if "never retrieved" in r.getMessage() or PAGE_TEXT in r.getMessage()
            or (r.exc_info and r.exc_info[1] is not None and PAGE_TEXT in str(r.exc_info[1]))]


class HungSources:
    """A real engine's free tiers whose close never returns — not even to a cancel — until the test lets it go: what
    a Chromium that will not close looks like to the supervisor, not a teardown that ends a second later. Let go, it
    fails with an error whose message quotes a page, as a browser's or a client library's close error can."""

    def __init__(self) -> None:
        self.release, self.closing = asyncio.Event(), False

    async def aclose(self) -> None:
        self.closing = True
        await hang_until(self.release)
        raise RuntimeError(PAGE_TEXT)


def test_the_watchdog_abandons_a_scout_whose_teardown_never_returns(settings, monkeypatch, caplog):
    """Peer finding 6: the watchdog's cancel lands in a stuck await, the engine closes the run as ``cancelled`` —
    and its ``finally`` then waits on a close that never returns, so the task never ends. Held in the books, that
    run kept a global slot for the life of the process (``max_runs_global`` of them lock the service). Past
    ``watchdog_abandon_s`` the supervisor cancels once more and takes it off the books: the slot and the visitor are
    free, the reservation stays whole — unsettled, since nobody knows what it spent — and one ERROR line names the
    run by its id. The REAL engine, so its own ``cancel()`` (which answers True) is the path taken.

    Review B1b-2 N-1: when that task ends at last — with an error whose message quotes a page — its done-callback
    found nothing left to do and never read the error, and asyncio's "never retrieved" traceback printed the message
    at garbage collection. It is read now, and logged by its type only."""
    sources = HungSources()

    async def stuck_crawl(_ctx: Any, _website: str) -> None:
        try:                             # a fetch that never hands control back to the engine's own clock checks:
            await asyncio.sleep(3600)    # it ignores the clock's cancel, so only the watchdog's ends it
        except asyncio.CancelledError:
            await asyncio.sleep(3600)

    def factory(s: Settings, store: Store) -> Engine:
        engine = Engine(s, store)
        engine.sources_factory = lambda _s, _store: sources
        return engine

    monkeypatch.setattr(engine_module, "crawl_seller", stuck_crawl)

    async def body() -> None:
        try:
            await abandoned()
        finally:
            sources.release.set()        # a failing assertion must fail the test, not hang the loop's cleanup

    async def abandoned() -> None:
        control, runs = public_runs(settings, public_config(max_minutes=0.001, watchdog_grace_s=0.05,
                                                            watchdog_abandon_s=0.3, max_runs_global=1),
                                    engine_factory=factory)
        scout = runs.start_public(SITE, client_ip=VISITOR)
        live = runs._live[scout.run_id]
        await until(lambda: sources.closing, "the engine's teardown reaching the close that hangs")
        assert live.stopping == "watchdog" and not live.task.done()
        assert runs.admission_state() == (False, "concurrency"), "the hung run still holds the one slot"
        await until(lambda: scout.run_id not in runs._live, "the supervisor abandoning the run")
        assert not live.task.done(), "abandoned, not ended: its close is still hanging"
        assert scout.run_id not in live.engine.handles and runs.active() == 0
        assert runs.admission_state() == (True, "ok") and runs.admission_state_for(VISITOR) == (True, "ok")
        assert control.spend_rows_today() == [{"run_id": scout.run_id, "cost_eur": 4.0, "settled": False}]
        errors = [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR and r.name == "phiuto.tenancy"]
        assert len(errors) == 1 and scout.run_id in errors[0], errors
        assert scout.token not in errors[0] and "anon-" not in errors[0] and VISITOR not in errors[0]
        runs._engine_factory = held()
        runs.start_public(SITE, client_ip=VISITOR)                          # the slot and the visitor are free
        task = live.task
        del live
        sources.release.set()
        await asyncio.wait([task], timeout=5)
        await asyncio.sleep(0)
        assert task.done() and not task.cancelled()      # its exception is NOT read here: that is the point
        assert control.spend_rows_today()[0] == \
            {"run_id": scout.run_id, "cost_eur": 4.0, "settled": False}, "ending later settles nothing"
        errors = [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR and r.name == "phiuto.tenancy"]
        assert errors[1:] == [f"run {scout.run_id} ended after it was taken off the books (RuntimeError)"], errors
        del task
        gc.collect()                    # where an unread exception is reported: the task is dropped
        assert unretrieved_or_page_text(caplog.records) == []
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_an_abandoned_scout_whose_cancel_never_reached_the_engine_ends_its_row(settings):
    """Review B1b-2 N-2: the real engine closes its row as ``cancelled`` in its own handler, before its teardown
    hangs. A cancel swallowed BEFORE that handler (the ``Stuck`` shape: the engine's own ``cancel()`` finds nothing)
    left the row ``queued``/``running`` after the abandonment, and the public page showed a live scout until the next
    boot's reconcile. The supervisor's own net closes it, once; the reservation still stays whole."""
    async def body() -> None:
        control, runs = public_runs(settings, public_config(max_minutes=0.001, watchdog_grace_s=0.05,
                                                            watchdog_abandon_s=0.1),         # < Stuck's 1 s unwind
                                    engine_factory=lambda s, store: Stuck(s, store, 0.25))
        scout = runs.start_public(SITE, client_ip=VISITOR)
        ws_id = ws_of(runs, scout)
        task = runs._live[scout.run_id].task
        await until(lambda: scout.run_id not in runs._live, "the supervisor abandoning the run")

        def row() -> tuple[str, list[tuple[str, str]]]:
            with runs.workspaces.reading(ws_id) as store:
                events = store.events_after(scout.run_id, 0)
                return store.get_run(scout.run_id)["status"], [(e["kind"], e["message"]) for e in events]

        status, events = row()
        assert status == "cancelled", "abandoned, its row is no longer a live scout"
        assert events == [("warn", OVERTIME), ("done", "Run cancelled.")]
        assert control.spend_rows_today() == [{"run_id": scout.run_id, "cost_eur": 4.0, "settled": False}]
        await asyncio.wait([task], timeout=5)
        await asyncio.sleep(0)
        assert task.done() and row() == (status, events), "its end later writes nothing more"
        assert control.spend_rows_today() == [{"run_id": scout.run_id, "cost_eur": 4.0, "settled": False}]
        await runs.shutdown()
        control.close()

    asyncio.run(body())


class Hung(HeldEngine):
    """A scout whose own cancel() finds nothing, so the supervisor cancels its task — and whose teardown then hangs
    through every cancel until the test lets it go. ``fails_with``: let go, the teardown fails with an error that
    carries that message."""

    fails_with = ""

    def __init__(self, settings: Settings, store: Store, meter_eur: float | None = None) -> None:
        super().__init__(settings, store, meter_eur)
        self.release = asyncio.Event()

    async def _body(self) -> None:
        try:
            await asyncio.sleep(3600)
        finally:
            await hang_until(self.release)
            if self.fails_with:
                raise RuntimeError(self.fails_with)

    def cancel(self, run_id: str) -> bool:
        return False


def test_deleting_an_abandoned_scout_closes_its_store_off_the_event_loop(settings, monkeypatch):
    """Review B1b-2 N-3: an abandoned scout is off the books, so its owner's delete (or the retention sweep) no longer
    meets ``workspace_busy`` and goes ahead — and its Store, left open and cached for the hung task, was closed by
    ``Workspaces.retire`` ON the event loop: the TRUNCATE checkpoint stall of Ruling 26. It is handed back and
    closed in a worker thread before the directory goes."""
    async def body() -> None:
        control, runs = public_runs(settings, public_config(max_minutes=0.001, watchdog_grace_s=0.05,
                                                            watchdog_abandon_s=0.1),
                                    engine_factory=lambda s, store: Hung(s, store))
        scout = runs.start_public(SITE, client_ip=VISITOR)
        ws_id = ws_of(runs, scout)
        live = runs._live[scout.run_id]
        await until(lambda: scout.run_id not in runs._live, "the supervisor abandoning the run")
        store = runs.workspaces._stores.get(ws_id)
        assert store is live.store and not live.task.done(), "abandoned: its Store still cached, its task still hung"
        loop_thread, closed_on = threading.get_ident(), []
        close = Store.close

        def recorded(self: Store) -> None:
            if self is store:
                closed_on.append(threading.get_ident())
            close(self)

        monkeypatch.setattr(Store, "close", recorded)
        try:
            assert await runs.delete_public_run(scout.token, scout.delete_token)
            assert closed_on and loop_thread not in closed_on, closed_on
            assert ws_id not in runs.workspaces._stores and ws_dirs(settings) == [] and \
                runs.public_lookup(scout.token) is None
        finally:
            live.engine.release.set()
        await asyncio.wait([live.task], timeout=5)
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_abandoned_scouts_still_alive_count_against_the_service_until_their_tasks_end(settings):
    """Review B1b-1 (05:50) M-1: abandoning a scout frees its slot, not its task, nor the browser whose close hung. If
    every teardown hangs, each slot sheds one live task per watchdog-and-abandon period until the process restarts.
    A task taken off the books is counted until it ends, and the service keeps at most ``TASKS_PER_SLOT`` tasks alive
    per run slot: past that, new scouts meet ``concurrency`` and nothing of them is created, until one of the hung
    tasks ends and gives its place back."""
    async def body() -> None:
        control, runs = public_runs(settings, public_config(max_minutes=0.001, watchdog_grace_s=0.05,
                                                            watchdog_abandon_s=0.1, max_runs_global=1),
                                    engine_factory=lambda s, store: Hung(s, store))
        hung: list[Any] = []
        try:
            for ip in (VISITOR, OTHER):
                scout = runs.start_public(SITE, client_ip=ip)
                hung.append(runs._live[scout.run_id].engine)
                await until(lambda run_id=scout.run_id: run_id not in runs._live, "the supervisor abandoning the run")
                assert not hung[-1].release.is_set()
            assert runs.active() == 0, "both abandoned: neither holds the one slot"
            assert runs.admission_state() == (False, "concurrency"), "two hung tasks for one slot: the bound"
            before = at_rest(settings, control)
            with pytest.raises(RunRefused) as refused:
                runs.start_public(SITE, client_ip="192.0.2.44")
            assert refused.value.code == "at_capacity" and at_rest(settings, control) == before
            hung[0].release.set()                                   # one hung teardown ends at last
            await until(lambda: runs.admission_state() == (True, "ok"), "the ended task giving its place back")
            runs._engine_factory = held()
            runs.start_public(SITE, client_ip="192.0.2.44")
            assert runs.admission_state() == (False, "concurrency"), "the slot is taken again"
        finally:
            for engine in hung:
                engine.release.set()
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_a_scout_that_outlasts_the_shutdown_grace_and_then_fails_is_logged_by_its_type_only(settings, caplog):
    """Review B1b-2 N-5: a run still unwinding when a shutdown gives up on it is taken off the books, as an abandoned
    one is; when its task ends later with an error, nothing read it, and asyncio printed the error's message. Read
    and logged by type only, like the abandoned run's (N-1)."""
    caplog.set_level(logging.ERROR)

    class Failing(Hung):
        fails_with = PAGE_TEXT

    async def body() -> None:
        control, runs = public_runs(settings, engine_factory=lambda s, store: Failing(s, store, 0.25))
        scout = runs.start_public(SITE, client_ip=VISITOR)
        live = runs._live[scout.run_id]
        await asyncio.sleep(0)
        task, release = live.task, live.engine.release
        del live
        try:
            await runs.shutdown(grace_s=0.05)
            assert not task.done() and runs._live == {}
        finally:
            release.set()
        await asyncio.wait([task], timeout=5)
        await asyncio.sleep(0)
        assert task.done() and not task.cancelled()      # its exception is NOT read here: that is the point
        errors = [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR and r.name == "phiuto.tenancy"]
        assert errors == [f"run {scout.run_id} ended after it was taken off the books (RuntimeError)"], errors
        del task
        gc.collect()
        assert unretrieved_or_page_text(caplog.records) == []
        assert control.spend_rows_today() == [{"run_id": scout.run_id, "cost_eur": 0.375, "settled": True}]
        control.close()

    asyncio.run(body())


# ── when a scout's row has ended ─────────────────────────────────────────────


def test_a_scout_whose_row_has_ended_frees_its_visitor_while_its_task_tears_down(settings, monkeypatch):
    """Peer finding 7: the engine says ``done`` before its teardown closes the gateway and the provider client, and
    a visitor who presses "scout again" on that event met ``visitor_busy``. A run whose row is terminal no longer
    holds its visitor; it still holds its global slot until its task has ended, and a row nobody can read counts
    as live."""
    async def body() -> None:
        control, runs = public_runs(settings, public_config(max_runs_global=2), engine_factory=held())
        first = runs.start_public(SITE, client_ip=VISITOR)
        store = runs.workspaces.store_for(ws_of(runs, first))
        assert runs.admission_state_for(VISITOR) == (False, "visitor_busy")
        store.update_run(first.run_id, status="done")
        assert runs.admission_state_for(VISITOR) == (True, "ok") and runs.active() == 1

        def unreadable(_run_id: str) -> None:
            raise sqlite3.OperationalError("database is locked")

        monkeypatch.setattr(store, "get_run", unreadable)
        assert runs.admission_state_for(VISITOR) == (False, "visitor_busy"), "unreadable counts as live"
        monkeypatch.undo()
        runs.start_public(SITE, client_ip=VISITOR)
        assert runs.active() == 2 and runs.admission_state() == (False, "concurrency"), \
            "the ended one still holds its slot while it tears down"
        await runs.shutdown()
        control.close()

    asyncio.run(body())


# ── what /api/health can promise ─────────────────────────────────────────────


@pytest.mark.parametrize(("ceiling", "share", "state"), [
    (10.0, 0.25, (False, "misconfigured")),       # 2.50 € a visitor: less than one 4 € scout, so nobody gets in
    (3.0, 1.0, (False, "misconfigured")),         # the day itself cannot hold one scout
    (16.0, 0.25, (True, "ok")),                   # exactly one scout a visitor
    (40.0, 0.25, (True, "ok")),
])
def test_health_says_misconfigured_when_no_fresh_visitor_could_ever_be_admitted(settings, ceiling, share, state):
    """Peer finding 3: the service-wide answer skipped the visitor's share, so with a 10 € day at the 0.25 default
    ``/api/health`` said "accepting" while every visitor's start was refused ``visitor_share``. Both answers now ask
    first whether a FRESH visitor could ever be admitted; the start itself refuses in its own words."""
    async def body() -> None:
        control, runs = public_runs(settings, public_config(max_daily_spend_eur=ceiling, max_visitor_share=share),
                                    engine_factory=held())
        assert runs.admission_state() == state and runs.admission_state_for(VISITOR) == state
        if state[0]:
            runs.start_public(SITE, client_ip=VISITOR)
        else:
            with pytest.raises(RunRefused) as refused:
                runs.start_public(SITE, client_ip=VISITOR)
            assert refused.value.code == ("budget_paused" if ceiling < 4.0 else "visitor_share")
            assert ws_dirs(settings) == []
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_a_scout_that_ends_in_time_disarms_its_watchdog(settings):
    async def body() -> None:
        control, runs = public_runs(settings, engine_factory=held(meter_eur=0.1))
        scout = runs.start_public(SITE, client_ip=VISITOR)
        timer = runs._live[scout.run_id].watchdog
        assert timer is not None
        # the run's own wall clock (Settings.max_minutes 20, under the service's 45) and two minutes of grace
        assert timer.when() - asyncio.get_running_loop().time() == pytest.approx(20 * 60 + 120, abs=5)
        await end(runs, scout)
        assert timer.cancelled()
        await runs.shutdown()
        control.close()

    asyncio.run(body())


# ── the per-address limits ───────────────────────────────────────────────────


def test_a_full_public_scope_forgets_its_oldest_visitor_while_the_sign_in_scopes_still_refuse_new_keys(caplog):
    """HANDOFF §3.3 item 5: failing closed, a public scope lets anyone who rotates addresses lock every NEW visitor
    out of the scout. There the oldest bucket goes instead; what it hands back is bounded by the day's ceiling and
    the run slots. Sign-up and password reset do the same, since each takes a token nobody can guess. At sign-in a
    fresh allowance is fresh password guesses, so those scopes keep refusing."""
    clock = FakeClock()
    limiter = auth.RateLimiter(clock, max_buckets=3, sweep_every=10_000)
    assert set(auth.PUBLIC_RATE_LIMITS) == {"run_start.ip", "run_start_daily.ip", "public_erase.ip", "public_miss.ip",
                                            "public_events.ip", "public_events.run", "public_read.run",
                                            "public_export.run", "public_sources.run", "public_feedback.run",
                                            "book_view.ip",
                                            "book_report.ip", "book_report.page", "booking_owner.ip",
                                            "booking_verify.ip", "booking_verify.run", "booking_verify.calls"}
    for scope, (limit, per) in auth.PUBLIC_RATE_LIMITS.items():
        keys = [f"198.51.100.{n}" for n in range(1, 5)] if scope.endswith(".ip") else [f"{n:064x}" for n in range(4)]
        for key in keys[:3]:                                  # three visitors, none of whose buckets has refilled
            while limiter.allow(scope, key, limit=limit, per_seconds=per)[0]:
                pass
        assert limiter.allow(scope, keys[3], limit=limit, per_seconds=per)[0], f"{scope}: a new visitor gets in"
        assert len(limiter._scopes[scope]) == 3, scope
        assert limiter.allow(scope, keys[0], limit=limit, per_seconds=per)[0], f"{scope}: the oldest was forgotten"
    for scope, admits in (("signup.ip", True), ("reset.ip", True), ("login.ip", False), ("login.email", False),
                          ("login_any_ip.email", False)):
        keys = [f"198.51.100.{n}" for n in range(1, 5)] if scope.endswith(".ip") else \
            [f"u{n}@x.example" for n in range(4)]
        for key in keys[:3]:
            while limiter.allow(scope, key, limit=5, per_seconds=3600.0)[0]:
                pass
        assert limiter.allow(scope, keys[3], limit=5, per_seconds=3600.0)[0] is admits, scope
    notes = [r.getMessage() for r in caplog.records if "is full" in r.getMessage()]
    assert any("run_start.ip" in n and "oldest" in n for n in notes) and any("login.ip" in n and "refusing" in n
                                                                             for n in notes)
    assert all("198.51.100." not in n and "@" not in n for n in notes), "the operator is told which scope — not whom"


def test_a_charge_hands_back_its_token_once_and_only_a_token_it_really_spent():
    """Peer REFUND-ONCE: B2 refunds a visitor's start tokens when admission refuses (Ruling 17 REVISED), and
    ``refund`` cannot tell whether the matching ``allow`` succeeded — a refund after a denied allow, or a second
    one, minted a free start. ``charge`` returns a receipt only for a token it spent, and the receipt refunds once."""
    limiter = auth.RateLimiter(FakeClock())
    scope, limit, per = "run_start.ip", 2, 3600.0
    first = limiter.charge(scope, VISITOR, limit=limit, per_seconds=per)
    second = limiter.charge(scope, VISITOR, limit=limit, per_seconds=per)
    assert first is not None and second is not None
    assert limiter.charge(scope, VISITOR, limit=limit, per_seconds=per) is None, "denied: no receipt to refund"
    assert VISITOR not in repr(first), "a log line that prints a receipt does not carry the address"
    assert first.refund() is True and first.refund() is False, "one token back, once"
    assert limiter.charge(scope, VISITOR, limit=limit, per_seconds=per) is not None, "the token it handed back"
    assert limiter.charge(scope, VISITOR, limit=limit, per_seconds=per) is None, "and only that one"
    assert limiter.allow(scope, OTHER, limit=limit, per_seconds=per) == (True, 0.0), "allow and refund stay"


def test_a_receipt_whose_bucket_was_forgotten_hands_nothing_back():
    """A bucket swept (it had refilled) or evicted (a full public scope forgets its oldest) and then started again is
    a new allowance: a receipt from the old one must not add a token to it."""
    clock = FakeClock()
    limit, per = 2, 3600.0
    evicting = auth.RateLimiter(clock, max_buckets=1, sweep_every=10_000)
    old = evicting.charge("run_start.ip", VISITOR, limit=limit, per_seconds=per)
    assert evicting.charge("run_start.ip", OTHER, limit=limit, per_seconds=per) is not None    # VISITOR's bucket goes
    assert evicting.charge("run_start.ip", VISITOR, limit=limit, per_seconds=per) is not None  # a new one: 1 left
    assert old is not None and old.refund() is False
    assert evicting.charge("run_start.ip", VISITOR, limit=limit, per_seconds=per) is not None
    assert evicting.charge("run_start.ip", VISITOR, limit=limit, per_seconds=per) is None, "no token was minted"
    sweeping = auth.RateLimiter(clock, sweep_every=1)
    old = sweeping.charge("run_start.ip", VISITOR, limit=limit, per_seconds=per)
    clock.advance(per)                                                    # refilled: the next call sweeps it away
    assert sweeping.charge("run_start.ip", VISITOR, limit=limit, per_seconds=per) is not None  # a new one: 1 left
    assert old is not None and old.refund() is False
    assert sweeping.charge("run_start.ip", VISITOR, limit=limit, per_seconds=per) is not None
    assert sweeping.charge("run_start.ip", VISITOR, limit=limit, per_seconds=per) is None, "no token was minted"


def test_a_scout_stream_is_counted_by_a_hash_of_its_token_never_the_token():
    """``public_events.run`` is keyed by the scout: the limiter keeps the SHA-256 of whatever it is given, so no
    working link is ever a key in its memory."""
    limiter = auth.RateLimiter(FakeClock())
    token = uuid.uuid4().hex
    limit, per = auth.rate_limit("public_events.run")
    # 120 a minute: about ten viewers of one shared link, each reconnecting every 15 s (ledger Ruling 66(g); B2)
    assert (limit, per) == (120, 60.0) and auth.rate_limit("public_events.ip") == (20, 60.0)
    assert auth.rate_limit("public_miss.ip") == (30, 600.0)
    assert limiter.allow("public_events.run", token, limit=limit, per_seconds=per)[0]
    assert token not in repr(limiter._scopes) and len(next(iter(limiter._scopes["public_events.run"]))) == 64


def test_a_store_opened_for_a_run_is_the_one_its_supervisor_evicts(settings):
    """``Workspaces.evict`` pops the cached Store under the lock and hands it back unclosed: closing is the caller's,
    off the event loop."""
    control, workspaces = open_tenancy(settings, public_config())
    store = workspaces.store_for("e5" * 6)
    assert isinstance(store, Store) and workspaces.evict("e5" * 6) is store and workspaces._stores == {}
    assert workspaces.evict("e5" * 6) is None
    store.get_run("0" * 12)                                          # still open: closing it is the caller's
    store.close()
    workspaces.close_all()
    control.close()
