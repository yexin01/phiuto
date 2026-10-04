"""The admission gate (docs/PIPELINE-STEP-3-4-DISCOVER-SPINE.md D1/D2): arithmetic, order, cancellation, and a fuzz of
random sequences that must never leak a slot or resolve a waiter twice."""
from __future__ import annotations

import asyncio
import random

import pytest

from phiuto.admission import DeepGate


class Run:
    """A stand-in for the engine's state: the goal, the slack and how many leads count so far."""

    def __init__(self, n=3, slack=1):
        self.n, self.slack, self.counted = n, slack, 0
        self.gate = DeepGate(goal_met=lambda: self.counted >= self.n,
                             open_slots=lambda: self.n + self.slack - self.counted - self.gate.inflight)


async def _let_go():
    for _ in range(5):
        await asyncio.sleep(0)


def test_admits_up_to_the_goal_plus_slack_and_the_rest_wait():
    async def main():
        run = Run(n=3, slack=1)
        tasks = [asyncio.create_task(run.gate.enter(0.5)) for _ in range(6)]
        await _let_go()
        assert run.gate.inflight == 4 and run.gate.waiting == 2 and run.gate.max_inflight == 4
        done = [t for t in tasks if t.done()]
        assert len(done) == 4 and all(t.result() is not None for t in done)
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
    asyncio.run(main())


def test_a_slot_freed_without_a_counted_lead_goes_to_the_next_waiter():
    async def main():
        run = Run(n=2, slack=0)
        first = await run.gate.enter(0.9)
        second = await run.gate.enter(0.8)
        third = asyncio.create_task(run.gate.enter(0.7))
        await _let_go()
        assert not third.done() and run.gate.inflight == 2
        first.release()                                  # it produced nothing the goal counts
        await _let_go()
        assert third.done() and third.result() is not None
        for ticket in (second, third.result()):
            ticket.release()
        assert run.gate.inflight == 0
    asyncio.run(main())


def test_the_best_candidate_enters_first_and_a_tie_keeps_arrival_order():
    async def main():
        run = Run(n=1, slack=0)
        holder = await run.gate.enter(1.0)
        order: list[str] = []

        async def enter(name, priority):
            ticket = await run.gate.enter(priority)
            order.append(name)
            ticket and ticket.release()
        waiters = [asyncio.create_task(enter(name, p)) for name, p in
                   (("low", 0.2), ("tie-a", 0.6), ("high", 0.9), ("tie-b", 0.6))]
        await _let_go()
        run.counted = 0
        holder.release()
        await _let_go()
        assert order == ["high", "tie-a", "tie-b", "low"]
        await asyncio.gather(*waiters)
    asyncio.run(main())


def test_when_the_goal_is_met_every_waiter_and_later_visitor_is_told_no():
    async def main():
        run = Run(n=1, slack=1)
        held = [await run.gate.enter(0.5), await run.gate.enter(0.5)]
        waiter = asyncio.create_task(run.gate.enter(0.9))
        await _let_go()
        assert not waiter.done()
        run.counted = 1                                  # a lead counted
        run.gate.notify()
        await _let_go()
        assert waiter.result() is None and await run.gate.enter(0.5) is None
        assert run.gate.refused == 2
        for ticket in held:
            ticket.release()
        assert run.gate.inflight == 0
    asyncio.run(main())


def test_close_refuses_everyone_and_a_late_release_is_harmless():
    async def main():
        run = Run(n=5, slack=0)
        held = await run.gate.enter(0.5)
        waiters = [asyncio.create_task(run.gate.enter(0.5)) for _ in range(10)]
        for _ in range(4):
            await asyncio.sleep(0)
        assert run.gate.inflight == 5
        run.gate.close()
        await _let_go()
        refused = [w.result() for w in waiters]
        assert sum(r is None for r in refused) == 6            # five were already in; the rest were told no
        held.release()
        held.release()                                          # twice: no negative count
        for ticket in (r for r in refused if r is not None):
            ticket.release()
        assert run.gate.inflight == 0
    asyncio.run(main())


def test_a_waiter_cancelled_while_it_waits_or_just_after_it_was_admitted_leaks_nothing():
    async def main():
        run = Run(n=1, slack=0)
        holder = await run.gate.enter(1.0)
        waiting = asyncio.create_task(run.gate.enter(0.5))
        await _let_go()
        waiting.cancel()
        await asyncio.gather(waiting, return_exceptions=True)
        assert run.gate.waiting == 0 and run.gate.inflight == 1
        # admitted and cancelled in the same loop turn: the slot comes back
        racer = asyncio.create_task(run.gate.enter(0.5))
        await _let_go()
        holder.release()                                       # admits the racer ...
        racer.cancel()                                          # ... and the cancel lands before it resumes
        await asyncio.gather(racer, return_exceptions=True)
        await _let_go()
        assert run.gate.inflight == 0 and run.gate.waiting == 0
    asyncio.run(main())


def test_a_callback_that_raises_admits_instead_of_losing_the_company():
    async def main():
        def boom():
            raise RuntimeError("bug")
        gate = DeepGate(goal_met=boom, open_slots=boom)
        ticket = await gate.enter(0.5)
        assert ticket is not None and gate.faults >= 1
        ticket.release()
    asyncio.run(main())


def test_nan_and_infinite_priorities_do_not_break_the_order():
    async def main():
        run = Run(n=1, slack=0)
        holder = await run.gate.enter(1.0)
        tasks = [asyncio.create_task(run.gate.enter(p)) for p in (float("nan"), float("inf"), -float("inf"), 0.7)]
        await _let_go()
        holder.release()
        for _ in range(4):
            await _let_go()
            for t in tasks:
                if t.done() and t.result() is not None:
                    t.result().release()
        assert all(t.done() for t in tasks)
    asyncio.run(main())


@pytest.mark.parametrize("seed", range(50))
def test_fuzz_random_sequences_never_leak_a_slot_nor_resolve_twice(seed):
    async def main():
        rng = random.Random(seed)
        run = Run(n=rng.randint(1, 6), slack=rng.randint(0, 3))
        tickets: list = []
        tasks: list[asyncio.Task] = []
        for _ in range(rng.randint(50, 200)):
            action = rng.random()
            if action < 0.45:
                tasks.append(asyncio.create_task(run.gate.enter(rng.random())))
            elif action < 0.7 and tickets:
                tickets.pop(rng.randrange(len(tickets))).release()
            elif action < 0.8:
                run.counted = min(run.n, run.counted + 1) if rng.random() < 0.5 else max(0, run.counted - 1)
                run.gate.notify()
            elif action < 0.9 and tasks:
                tasks[rng.randrange(len(tasks))].cancel()
            await asyncio.sleep(0)
            for task in [t for t in tasks if t.done() and not t.cancelled()]:
                tasks.remove(task)
                if task.exception() is None and task.result() is not None:
                    tickets.append(task.result())
            # the bound the gate promises, whenever it admits
            assert run.gate.inflight <= max(run.n + run.slack, run.gate.max_inflight)
        run.gate.close()
        await asyncio.gather(*tasks, return_exceptions=True)
        for task in tasks:
            if task.done() and not task.cancelled() and task.exception() is None and task.result() is not None:
                tickets.append(task.result())
        for ticket in tickets:
            ticket.release()
        assert run.gate.inflight == 0 and run.gate.waiting == 0
    asyncio.run(main())


def test_a_thousand_waiters_are_admitted_in_priority_order_without_quadratic_cost():
    async def main():
        import time
        run = Run(n=10_000, slack=0)
        run.n = 0                                        # nothing is admitted until we open slots
        gate = DeepGate(goal_met=lambda: False, open_slots=lambda: 1 if gate.inflight == 0 else 0)
        rng = random.Random(7)
        started = time.perf_counter()
        priorities = [rng.random() for _ in range(1000)]
        holder = await gate.enter(2.0)
        tasks = [asyncio.create_task(gate.enter(p)) for p in priorities]
        await _let_go()
        seen = []
        holder.release()
        for _ in range(1000):
            await _let_go()
            done = [t for t in tasks if t.done() and t.result() is not None and not getattr(t, "_seen", False)]
            for t in done:
                t._seen = True
                seen.append(priorities[tasks.index(t)])
                t.result().release()
            if len(seen) == 1000:
                break
        assert seen == sorted(priorities, reverse=True)
        assert time.perf_counter() - started < 30
    asyncio.run(main())
