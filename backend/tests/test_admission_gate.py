"""The admission gate (docs/PIPELINE-STEP-3-4-DISCOVER-SPINE.md D1/D2): arithmetic, rank order, cancellation, and a fuzz
of random sequences that must never leak a slot, resolve a waiter twice or leave one waiting for ever."""
from __future__ import annotations

import asyncio
import random
import time

import pytest

from phiuto.admission import RankedGate


def _gate(need: int = 3, slack: int = 1, ceilings: list[float] | None = None, stopped=lambda: False) -> RankedGate:
    return RankedGate(need=need, slack=slack, ceilings=[0.5] * 6 if ceilings is None else ceilings, stopped=stopped)


async def _let_go():
    for _ in range(5):
        await asyncio.sleep(0)


def test_admits_up_to_the_goal_plus_slack_and_the_rest_wait():
    async def main():
        gate = _gate(need=3, slack=1)
        tasks = [asyncio.create_task(gate.enter(0.5, i)) for i in range(6)]
        await _let_go()
        assert gate.inflight == 4 and gate.waiting == 2 and gate.max_inflight == 4
        done = [t for t in tasks if t.done()]
        assert done == tasks[:4] and all(t.result() is not None for t in done)
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
    asyncio.run(main())


def test_a_slot_freed_without_a_counted_lead_goes_to_the_next_waiter():
    async def main():
        gate = _gate(need=2, slack=0, ceilings=[0.9, 0.8, 0.7])
        first = await gate.enter(0.9, 0)
        second = await gate.enter(0.8, 1)
        third = asyncio.create_task(gate.enter(0.7, 2))
        await _let_go()
        assert not third.done() and gate.inflight == 2
        first.release()                                  # it produced nothing the goal counts
        await _let_go()
        assert third.done() and third.result() is not None
        for ticket in (second, third.result()):
            ticket.release()
        assert gate.inflight == 0
    asyncio.run(main())


def test_the_best_candidate_enters_first_and_a_tie_keeps_the_place_in_the_queue():
    async def main():
        ranks = [("holder", 1.0), ("low", 0.2), ("tie-a", 0.6), ("high", 0.9), ("tie-b", 0.6)]
        gate = _gate(need=1, slack=0, ceilings=[p for _n, p in ranks])
        holder = await gate.enter(1.0, 0)
        order: list[str] = []

        async def enter(place):
            name, priority = ranks[place]
            ticket = await gate.enter(priority, place)
            order.append(name)
            ticket and ticket.release()
        waiters = [asyncio.create_task(enter(place)) for place in (4, 1, 2, 3)]        # arrival decides nothing
        await _let_go()
        holder.release()
        await _let_go()
        assert order == ["high", "tie-a", "tie-b", "low"]
        await asyncio.wait_for(asyncio.gather(*waiters), timeout=5)
    asyncio.run(main())


def test_when_the_goal_is_met_every_waiter_and_later_visitor_is_told_no():
    async def main():
        gate = _gate(need=1, slack=1, ceilings=[0.5, 0.5, 0.4, 0.3])
        held = [await gate.enter(0.5, 0), await gate.enter(0.5, 1)]
        waiter = asyncio.create_task(gate.enter(0.4, 2))
        await _let_go()
        assert not waiter.done()
        held[0].release(counted=True)
        await _let_go()
        assert waiter.result() is None and await gate.enter(0.3, 3) is None
        assert gate.refused == 2
        held[1].release()
        assert gate.inflight == 0
        assert await _gate(need=0, slack=3).enter(0.5, 0) is None          # nothing is missing: nobody is researched
    asyncio.run(main())


def test_close_refuses_everyone_and_a_late_release_is_harmless():
    async def main():
        gate = _gate(need=5, slack=0, ceilings=[0.5] * 11)
        held = await gate.enter(0.5, 0)
        waiters = [asyncio.create_task(gate.enter(0.5, i)) for i in range(1, 11)]
        await _let_go()
        assert gate.inflight == 5
        gate.close()
        await _let_go()
        refused = [w.result() for w in waiters]
        assert sum(r is None for r in refused) == 6            # five were already in; the rest were told no
        held.release()
        held.release()                                          # twice: no negative count
        for ticket in (r for r in refused if r is not None):
            ticket.release()
        assert gate.inflight == 0
    asyncio.run(main())


def test_a_waiter_cancelled_while_it_waits_or_just_after_it_was_admitted_leaks_nothing():
    async def main():
        gate = _gate(need=1, slack=0, ceilings=[1.0, 0.5, 0.5])
        holder = await gate.enter(1.0, 0)
        waiting = asyncio.create_task(gate.enter(0.5, 1))
        await _let_go()
        waiting.cancel()
        await asyncio.gather(waiting, return_exceptions=True)
        assert gate.waiting == 0 and gate.inflight == 1
        # admitted and cancelled in the same loop turn: the slot comes back
        racer = asyncio.create_task(gate.enter(0.5, 2))
        await _let_go()
        holder.release()                                        # admits the racer ...
        racer.cancel()                                          # ... and the cancel lands before it resumes
        await asyncio.gather(racer, return_exceptions=True)
        await _let_go()
        assert gate.inflight == 0 and gate.waiting == 0
    asyncio.run(main())


def test_a_callback_that_raises_admits_instead_of_losing_the_company():
    async def main():
        def boom():
            raise RuntimeError("bug")
        gate = _gate(need=1, slack=0, stopped=boom)
        ticket = await gate.enter(0.5, 0)
        assert ticket is not None and gate.faults >= 1
        ticket.release()
    asyncio.run(main())


def test_nan_and_infinite_priorities_do_not_break_the_order():
    async def main():
        odd = [1.0, float("nan"), float("inf"), -float("inf"), 0.7]
        gate = _gate(need=1, slack=0, ceilings=odd)
        holder = await gate.enter(1.0, 0)
        tasks = [asyncio.create_task(gate.enter(p, i)) for i, p in enumerate(odd) if i]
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
def test_fuzz_random_sequences_never_leak_a_slot_nor_resolve_twice_nor_starve(seed):
    async def main():
        rng = random.Random(seed)
        need, slack = rng.randint(0, 6), rng.randint(0, 3)
        ceilings = [rng.choice([1.0, 0.8, 0.6, rng.random()]) for _ in range(rng.randint(0, 60))]
        run = {"stopped": False}
        gate = _gate(need, slack, ceilings, stopped=lambda: run["stopped"])
        coming = list(range(len(ceilings)))
        rng.shuffle(coming)
        tickets: list = []
        tasks: list[asyncio.Task] = []
        counted = 0

        def collect():
            for task in [t for t in tasks if t.done()]:
                tasks.remove(task)
                if not task.cancelled() and task.result() is not None:     # a waiter resolved twice would raise here
                    tickets.append(task.result())

        def release():
            nonlocal counted
            did = rng.random() < 0.5
            counted += did
            tickets.pop(rng.randrange(len(tickets))).release(counted=did)

        for _ in range(rng.randint(50, 200)):
            action = rng.random()
            if action < 0.35 and coming:
                order = coming.pop()
                priority = ceilings[order] * rng.choice([1.0, 1.0, 0.5])
                tasks.append(asyncio.create_task(gate.enter(priority, order)))
            elif action < 0.45 and coming:
                gate.settle(coming.pop())
            elif action < 0.75 and tickets:
                release()
            elif action < 0.8:
                gate.notify()
            elif action < 0.88 and tasks:
                tasks[rng.randrange(len(tasks))].cancel()
            elif action < 0.881:
                run["stopped"] = True
                gate.notify()
            await asyncio.sleep(0)
            collect()
            # the bound the gate promises: beside those that counted, never more in research than the goal and slack need
            assert gate.inflight + counted <= (need + slack if need else 0)
        # everyone still to come leaves, everything admitted ends: nobody may be left waiting, and no slot held
        while coming:
            gate.settle(coming.pop())
        for _ in range(3 * len(ceilings) + 3):
            await _let_go()
            collect()
            if tickets:
                release()
        assert not tasks and not tickets and gate.inflight == 0 and gate.waiting == 0
    asyncio.run(main())


def test_a_thousand_waiters_are_admitted_in_priority_order_without_quadratic_cost():
    async def main():
        rng = random.Random(7)
        priorities = [rng.random() for _ in range(1000)]
        gate = _gate(need=1, slack=0, ceilings=[2.0, *priorities])
        started = time.perf_counter()
        holder = await gate.enter(2.0, 0)
        seen: list[float] = []

        async def one(place, priority):
            ticket = await gate.enter(priority, place)
            seen.append(priority)
            ticket.release()
        tasks = [asyncio.create_task(one(i, p)) for i, p in enumerate(priorities, 1)]
        await _let_go()
        holder.release()
        await asyncio.wait_for(asyncio.gather(*tasks), timeout=30)     # a waiter left behind fails, never hangs
        assert seen == sorted(priorities, reverse=True)
        assert time.perf_counter() - started < 30
    asyncio.run(main())
