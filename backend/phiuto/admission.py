"""The admission gate in front of a run's expensive stage (``docs/PIPELINE-STEP-3-4-DISCOVER-SPINE.md`` D1, D2).

The spine is cheap first and dear last: reading a company's site costs a fraction of a cent, the study of its news
costs about twelve times that. The engine used to test the goal once, as a company STARTED, so with six companies in
flight the goal was met while six of them were already past the test and on their way to the dear stage.

``DeepGate`` stands in front of that stage. A company that has done the cheap work asks to ``enter`` with a
``priority``; it is admitted while ``counted + inflight < n + slack`` and the goal is still open, the best candidate
first. One that is not admitted WAITS — it is not dropped — and is told "no" only when the goal is met or the run
stops. A slot a company frees by not producing a lead the goal counts goes to the next waiter, so recall is not capped
by who happened to enter first.

Nothing here knows about companies, money or the model: it is the one concurrency primitive of this change, small
enough to be tested to exhaustion (``tests/test_admission_gate.py``). Whatever the gate itself gets wrong must cost a
saving, never a candidate: a callback that raises is counted and the company is admitted (fail open).

The engine uses :class:`RankedGate`. Companies reach the gate, and leave it, in the order their pages and model calls
happened to answer; a gate that looks at that order researches different companies on a busy machine than on an idle
one. The ranked gate decides by rank alone.
"""

from __future__ import annotations

import asyncio
import heapq
import itertools
import logging
from bisect import bisect_left, insort
from collections.abc import Callable, Sequence

log = logging.getLogger("phiuto.admission")


class Ticket:
    """One admission. ``release`` frees the slot and is safe to call twice."""

    __slots__ = ("_free", "_held")

    def __init__(self, free: Callable[[bool], None]) -> None:
        self._free = free
        self._held = True

    def release(self, counted: bool = False) -> None:
        """``counted``: the company produced a lead the goal counts (only :class:`RankedGate` keeps it)."""
        if self._held:
            self._held = False
            self._free(counted)


class DeepGate:
    def __init__(self, *, goal_met: Callable[[], bool], open_slots: Callable[[], int],
                 hold_below: float = 0.0, expecting: int = 0) -> None:
        """``goal_met()``: does the run already hold what it was asked for? ``open_slots()``: how many more companies
        may be admitted right now (``n + slack − counted − inflight``). Both are read on every wake-up, never cached.

        ``hold_below``: a waiter whose priority is lower than this is a weak candidate, and is admitted only once no
        company is still to arrive — a stronger one may yet come, and companies reach the gate in the order their pages
        happened to answer, not in the order of their worth. A strong one never waits for that. ``expecting`` is how many
        companies will either arrive (:meth:`enter`) or leave without arriving (:meth:`settle`); each does one of the
        two, exactly once. Nothing waits for ever on this: whoever is still to arrive is working, or waiting for the
        concurrency slot a parked waiter gives up (the engine releases it while a company waits here)."""
        self._goal_met = goal_met
        self._open_slots = open_slots
        self._hold_below = hold_below
        self._pending = max(0, expecting)
        self._heap: list[tuple[float, int, asyncio.Future[Ticket | None]]] = []
        self._seq = itertools.count()
        self._inflight = 0
        self._closed = False
        # counts only (docs/PIPELINE-STEP-3-4 §8): what the run's ledger says about the gate
        self.admitted = 0
        self.refused = 0
        self.max_waiting = 0
        self.max_inflight = 0
        self.faults = 0

    def settle(self) -> None:
        """A company that was expected left without asking to enter (rejected, failed, cut off, never started)."""
        self._pending = max(0, self._pending - 1)
        self._pump()

    @property
    def inflight(self) -> int:
        return self._inflight

    @property
    def waiting(self) -> int:
        return sum(1 for _p, _s, fut in self._heap if not fut.done())

    async def enter(self, priority: float) -> Ticket | None:
        """A ``Ticket`` once admitted (the caller releases it in a ``finally``); ``None`` when the goal was met or the
        gate closed while the company waited — it is then not researched further."""
        self._pending = max(0, self._pending - 1)           # it has arrived: no longer to come
        if self._closed or self._met():
            self.refused += 1
            self._pump()
            return None
        # highest priority first; arrival order breaks a tie, so the queue is stable
        return await self._wait(priority, next(self._seq))

    async def _wait(self, priority: float, order: int) -> Ticket | None:
        future: asyncio.Future[Ticket | None] = asyncio.get_running_loop().create_future()
        heapq.heappush(self._heap, (-_finite(priority), order, future))
        self.max_waiting = max(self.max_waiting, len(self._heap))
        self._pump()
        try:
            return await future
        except asyncio.CancelledError:
            # cancelled while waiting — or admitted a moment before the cancel was delivered: that slot is returned
            if future.done() and not future.cancelled():
                ticket = future.result()
                if ticket is not None:
                    ticket.release()
            self._heap = [entry for entry in self._heap if not entry[2].done()]     # a cancelled waiter leaves no trace
            heapq.heapify(self._heap)
            self._pump()                                    # it may have been the one the others waited behind
            raise

    def notify(self) -> None:
        """The run's state moved (a lead was counted): somebody may now be admitted, or told the goal is met."""
        self._pump()

    def close(self) -> None:
        """The run stops: every waiter is told "no", and so is every later ``enter``."""
        self._closed = True
        self._pump()

    def _release(self) -> None:
        self._inflight = max(0, self._inflight - 1)
        self._pump()

    def _met(self) -> bool:
        try:
            return bool(self._goal_met())
        except Exception:                                   # a faulty callback must not stop a company: admit
            self.faults += 1
            return False

    def _slots(self) -> int:
        try:
            return int(self._open_slots())
        except Exception:
            self.faults += 1
            return 1

    def _pump(self) -> None:
        while self._heap:
            if self._closed or self._met():
                while self._heap:
                    _p, _s, future = heapq.heappop(self._heap)
                    if not future.done():
                        self.refused += 1
                        future.set_result(None)
                return
            if self._slots() <= 0:
                return
            if -self._heap[0][0] < self._hold_below and self._pending > 0:
                return                                      # only weak ones are left, and a stronger may still come
            _p, _s, future = heapq.heappop(self._heap)
            if future.done():                               # cancelled while it waited
                continue
            self._admit(future, lambda _counted: self._release())

    def _admit(self, future: "asyncio.Future[Ticket | None]", free: Callable[[bool], None]) -> None:
        self._inflight += 1
        self.admitted += 1
        self.max_inflight = max(self.max_inflight, self._inflight)
        future.set_result(Ticket(free))

    def _refuse_all(self) -> None:
        while self._heap:
            _p, _s, future = heapq.heappop(self._heap)
            if not future.done():
                self.refused += 1
                future.set_result(None)


class RankedGate(DeepGate):
    """Who is admitted follows from the candidates' rank — priority, then place in the queue — and from how their
    research ended, never from who arrived or finished first.

    ``need`` leads are still missing and ``slack`` more may be researched beside them. A candidate is admitted when it
    ranks among the first ``need + slack``, or when those ranked above it cannot reach ``need`` even if every one of
    them that is still open counts; it is refused when it ranks past ``need + slack`` and they already have. Until
    one of the two is certain it waits. A slot freed by a candidate that did not count is therefore handed on only
    when the goal could otherwise be missed, so the gate never researches more than ``need + slack`` plus one for
    every candidate that did not count.

    ``ceilings[i]`` is the highest priority candidate ``i`` (its place in the queue) can turn out to have: what a
    candidate still on its way could rank at. ``stopped()``: the run cannot go on (money, clock, a refused key)."""

    def __init__(self, *, need: int, slack: int, ceilings: Sequence[float], stopped: Callable[[], bool]) -> None:
        super().__init__(goal_met=stopped, open_slots=lambda: 0, expecting=len(ceilings))
        self._need, self._slack = need, max(0, slack)
        best = [(-_finite(ceiling), order) for order, ceiling in enumerate(ceilings)]
        self._best = dict(enumerate(best))      # still to arrive: the best rank each could take
        self._coming = sorted(best)
        self._above: list[tuple[float, int]] = []       # ranks admitted,
        self._open: list[tuple[float, int]] = []        # of those the ones not yet ended,
        self._counted: list[tuple[float, int]] = []     # and the ones that ended with a lead the goal counts

    def _arrived(self, order: int) -> None:
        key = self._best.pop(order, None)
        if key is not None:
            del self._coming[bisect_left(self._coming, key)]

    def settle(self, order: int = -1) -> None:
        self._arrived(order)
        self._pump()

    async def enter(self, priority: float, order: int = -1) -> Ticket | None:
        self._arrived(order)
        if self._closed or self._met() or self._need <= 0:
            self.refused += 1
            self._pump()
            return None
        return await self._wait(priority, order)

    def _end(self, key: tuple[float, int], counted: bool) -> None:
        del self._open[bisect_left(self._open, key)]
        if counted:
            insort(self._counted, key)
        self._release()

    def _pump(self) -> None:
        # the best-ranked waiter decides for all: nobody behind it can be admitted while it has to wait
        while self._heap:
            if self._closed or self._met():
                self._refuse_all()
                return
            priority, order, future = self._heap[0]
            if future.done():
                heapq.heappop(self._heap)
                continue
            key = (priority, order)
            above, counted = bisect_left(self._above, key), bisect_left(self._counted, key)
            coming, undecided = bisect_left(self._coming, key), bisect_left(self._open, key)
            if above + coming < self._need + self._slack or counted + undecided + coming < self._need:
                heapq.heappop(self._heap)
                insort(self._above, key)
                insort(self._open, key)
                self._admit(future, lambda done, key=key: self._end(key, done))
            elif above >= self._need + self._slack and counted >= self._need:
                heapq.heappop(self._heap)
                self.refused += 1
                future.set_result(None)
            else:
                return


def _finite(value: float) -> float:
    """A priority is a number; NaN and the infinities order nothing, so they rank as the middle."""
    return value if value == value and abs(value) != float("inf") else 0.5
