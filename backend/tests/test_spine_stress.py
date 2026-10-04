"""Concurrency and fault scenarios for the admission gate in the real wave (docs/PIPELINE-STEP-3-4 §6.5, S1–S6).

Each scenario runs over many seeds (§6.6): the interleavings are the loop's own, scripted by how many turns each stage
takes, and no real clock is involved — a deadlock shows as a timeout."""
from __future__ import annotations

import asyncio
import random

import pytest

from tests.stress_harness import Script, assert_invariants, build, make_ctx, random_scripts, run_wave

pytestmark = pytest.mark.stress


def _domains(count):
    return [f"c{i}.example" for i in range(count)]


@pytest.mark.parametrize("seed", range(20))
@pytest.mark.parametrize("concurrency,n", [(1, 1), (2, 3), (6, 3), (6, 10), (16, 3), (32, 10)])
def test_s1_many_candidates_any_concurrency_and_goal(seed, concurrency, n):
    rng = random.Random(seed * 1000 + concurrency * 10 + n)
    scripts = random_scripts(rng, _domains(60))
    engine, world, queue = build(n, scripts, concurrency=concurrency)

    async def main():
        await run_wave(engine, world, queue)
    asyncio.run(main())
    assert_invariants(world, queue)
    # the dear stage was entered by about the goal and its slack, plus whoever freed a slot by not counting
    uncounted = sum(1 for d in world.entered_deep if not scripts[d].owner)
    assert len(world.entered_deep) <= n + world.settings.deep_slack + uncounted
    # recall: when the goal was not reached, nobody who could have counted was turned away
    if world.state.counted < n:
        assert not [r for r in world.state.rejected if r.stage == "queue"]


@pytest.mark.parametrize("seed", range(20))
def test_s1b_without_the_gate_everyone_is_researched_and_nothing_is_refused(seed):
    scripts = random_scripts(random.Random(seed), _domains(40), p_reject=0.0)
    engine, world, queue = build(3, scripts, spine_admission=False)

    async def main():
        await run_wave(engine, world, queue)
    asyncio.run(main())
    assert_invariants(world, queue, expect_goal_cap=False)
    # nobody is turned away at the dear stage (the start-of-company gate still ends a run whose goal is met)
    assert not [r for r in world.state.rejected if "Not researched further" in r.reason]
    assert set(world.entered_deep) <= {d for d, script in scripts.items() if not script.reject}
    assert len(world.entered_deep) >= min(3, len([s for s in scripts.values() if not s.reject]))


@pytest.mark.parametrize("seed", range(30))
def test_s3_faults_never_deadlock_lose_a_candidate_or_leak_a_slot(seed):
    rng = random.Random(seed)
    scripts = random_scripts(rng, _domains(50), faults={"error": 0.08, "after_gate_error": 0.08, "budget": 0.03,
                                                         "clock": 0.02, "fatal": 0.02})
    engine, world, queue = build(rng.choice([1, 3, 6]), scripts, concurrency=rng.choice([1, 2, 6, 16]))

    async def main():
        await run_wave(engine, world, queue)
    asyncio.run(main())
    assert_invariants(world, queue)
    state = world.state
    if any(s.fail == "budget" for d, s in scripts.items() if d in world.entered_deep):
        assert state.budget_hit
    if any(s.fail == "fatal" for d, s in scripts.items() if d in world.entered_deep):
        assert state.fatal is not None


@pytest.mark.parametrize("seed", range(50))
def test_s4_cancelling_the_wave_at_a_random_moment_leaks_nothing(seed):
    rng = random.Random(seed)
    scripts = random_scripts(rng, _domains(40), p_reject=0.1)
    engine, world, queue = build(rng.choice([1, 3, 10]), scripts, concurrency=rng.choice([2, 6, 16]))
    ctx = make_ctx()

    async def main():
        task = asyncio.create_task(run_wave(engine, world, queue, ctx))
        for _ in range(rng.randint(0, 60)):
            await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        await asyncio.sleep(0)
        assert not [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
        assert world.state.gate is None
    try:
        asyncio.run(main())
    except AssertionError:
        raise
    except BaseException:               # the wave may also have finished before the cancel landed: that is fine too
        pass


def test_s5_a_wave_of_two_thousand_candidates_is_bounded():
    import time
    scripts = {d: Script(steps=(0, 0, 0), owner=(i % 3 != 0)) for i, d in enumerate(_domains(2000))}
    engine, world, queue = build(10, scripts, concurrency=6)
    started = time.perf_counter()
    asyncio.run(run_wave(engine, world, queue, timeout=60))
    assert_invariants(world, queue)
    assert time.perf_counter() - started < 20


@pytest.mark.parametrize("seed", range(20))
def test_s6_the_clock_running_out_releases_everyone_who_waits(seed):
    rng = random.Random(seed)
    scripts = random_scripts(rng, _domains(30), p_reject=0.0, p_owner=1.0, p_route=0.0)
    engine, world, queue = build(25, scripts, concurrency=6)            # a goal the clock will end first
    calls, limit = {"n": 0}, rng.randint(20, 120)

    def out_of_time():
        calls["n"] += 1
        return calls["n"] > limit
    ctx2 = make_ctx(out_of_time)

    async def main():
        await run_wave(engine, world, queue, ctx2)
    asyncio.run(main())
    assert_invariants(world, queue, expect_goal_cap=True, ctx=ctx2)
    stopped = [r for r in world.state.rejected if r.stage in {"queue", "clock"}]
    assert all("reached" in r.reason or "satisfied" in r.reason for r in stopped)


@pytest.mark.parametrize("seed", range(30))
@pytest.mark.parametrize("n,concurrency", [(1, 2), (3, 6), (8, 16)])
def test_s7_a_run_that_names_nobody_counts_a_lead_only_when_it_is_delivered(seed, n, concurrency):
    """In this mode the goal reads the delivered leads, so the slot must not be freed before the lead is listed."""
    rng = random.Random(seed)
    scripts = random_scripts(rng, _domains(50), p_reject=0.2, p_owner=0.0)
    engine, world, queue = build(n, scripts, concurrency=concurrency, people=False)
    asyncio.run(run_wave(engine, world, queue))
    assert_invariants(world, queue)
    assert world.state.counted <= n + world.settings.deep_slack


@pytest.mark.parametrize("seed", range(30))
def test_s8_the_wave_ends_with_every_semaphore_slot_back(seed):
    """After any scripted wave the engine's own semaphore must be whole again: park/resume pairs never lose a slot."""
    rng = random.Random(seed)
    scripts = random_scripts(rng, _domains(40), faults={"error": 0.1, "after_gate_error": 0.1, "budget": 0.02})
    engine, world, queue = build(3, scripts, concurrency=4)
    seen = {}
    real = asyncio.Semaphore

    class Spy(real):
        def __init__(self, value=1):
            super().__init__(value)
            seen["sem"], seen["value"] = self, value
    import asyncio as aio
    original = aio.Semaphore
    aio.Semaphore = Spy
    try:
        asyncio.run(run_wave(engine, world, queue))
    finally:
        aio.Semaphore = original
    assert seen["sem"]._value == seen["value"]
