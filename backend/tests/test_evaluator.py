"""The wave decision as a pure function (docs/PIPELINE-STEP-5-6-7 E1, E2, E3).

``legacy_decision`` below is the engine's own if-chain, copied verbatim from before the refactor: it is the oracle."""
from __future__ import annotations

import dataclasses
import random

import pytest

from phiuto.evaluator import (BUDGET, CLOCK, DIMINISHING, GOAL, UNATTAINABLE, Deficit, Policy, WaveSnapshot,
                              cost_per_lead, diagnose, evaluate)


def legacy_decision(s: WaveSnapshot):
    """The chain exactly as ``Engine._execute`` had it (fatal errors are raised before it, so they are not in it)."""
    if s.counted >= s.n:
        return True, "goal_satisfied"
    if s.time_hit or s.out_of_time:
        return True, "wall_clock_ceiling"
    if s.budget_hit or s.meter_exhausted:
        return True, "budget_ceiling"
    if s.wave > 1 and s.fit_count == s.fit_before:
        return True, "diminishing_returns"
    if s.wave >= s.max_waves:
        return True, "unattainable_within_constraints"
    return False, None


def random_snapshot(rng: random.Random) -> WaveSnapshot:
    n = rng.randint(1, 60)
    counted_before = rng.randint(0, n)
    fit_before = rng.randint(0, 40)
    return WaveSnapshot(
        wave=rng.randint(1, 5), max_waves=rng.randint(1, 5), n=n, counted=min(n + 3, counted_before + rng.randint(0, 8)),
        counted_before=counted_before, fit_count=fit_before + rng.choice([0, 0, 1, 2, 5]), fit_before=fit_before,
        assessed=rng.randint(0, 80), candidates_new=rng.randint(0, 40), time_hit=rng.random() < 0.1,
        out_of_time=rng.random() < 0.1, budget_hit=rng.random() < 0.1, meter_exhausted=rng.random() < 0.1,
        spent_eur=rng.choice([0.0, rng.random() * 5, float("nan")]), budget_eur=rng.choice([0.0, 1.0, 4.0, 10.0]),
        elapsed_s=rng.random() * 1200, max_s=1200.0, named=rng.randint(0, 20), named_before=rng.randint(0, 20),
        routes=rng.randint(0, 10), first_gain=rng.randint(0, 10),
        rejections=tuple(rng.sample([("geography", rng.randint(0, 9)), ("directory", rng.randint(0, 9)),
                                     ("sector", rng.randint(0, 9)), ("not_for", rng.randint(0, 9)),
                                     ("known", rng.randint(0, 9))], rng.randint(0, 5))))


@pytest.mark.parametrize("seed", range(50))
def test_the_legacy_policy_reproduces_the_old_chain_on_random_snapshots(seed):
    rng = random.Random(seed)
    for _ in range(400):
        s = random_snapshot(rng)
        d = evaluate(s, Policy.legacy())
        assert (d.stop, d.termination) == legacy_decision(s), s
        assert d.diagnosis == ()


def _snap(**kw):
    base = dict(wave=1, max_waves=3, n=10, counted=0, fit_count=0, fit_before=0)
    base.update(kw)
    return WaveSnapshot(**base)


@pytest.mark.parametrize("snapshot,expected", [
    (_snap(counted=10), GOAL),
    (_snap(counted=10, time_hit=True, budget_hit=True), GOAL),                    # the goal wins every tie
    (_snap(time_hit=True, budget_hit=True), CLOCK),
    (_snap(out_of_time=True), CLOCK),
    (_snap(meter_exhausted=True), BUDGET),
    (_snap(wave=2, fit_count=4, fit_before=4), DIMINISHING),
    (_snap(wave=1, fit_count=0, fit_before=0), None),                              # wave 1 never ends for no new fit
    (_snap(wave=3, fit_count=5, fit_before=4), UNATTAINABLE),
    (_snap(wave=2, fit_count=5, fit_before=4), None),
])
def test_every_termination_and_every_tie(snapshot, expected):
    d = evaluate(snapshot)
    assert d.termination == expected and d.stop == (expected is not None)


# ── E2 ───────────────────────────────────────────────────────────────────────────────────────────────────────────────
ON = Policy(early_stop=True, prior_cpl_eur=0.1, reserve_eur=0.1)


def test_a_wave_that_counted_little_next_to_the_first_ends_the_run():
    s = _snap(wave=2, counted=7, counted_before=6, first_gain=6, fit_count=9, fit_before=8, budget_eur=4.0, spent_eur=0.4)
    d = evaluate(s, ON)
    assert (d.stop, d.termination, d.note) == (True, DIMINISHING, "marginal")
    assert evaluate(s, Policy.legacy()).stop is False                              # the old chain would have gone on
    assert evaluate(_snap(wave=2, counted=12, counted_before=6, first_gain=6, n=20, budget_eur=40.0, fit_count=9,
                          fit_before=8), ON).stop is False


def test_a_wave_whose_searches_all_failed_ends_nothing_for_adding_little():
    s = _snap(wave=2, counted=6, counted_before=6, first_gain=6, fit_count=8, fit_before=8, budget_eur=4.0, spent_eur=0.4)
    for policy in (ON, Policy.legacy()):
        assert evaluate(s, policy).termination == DIMINISHING
        assert evaluate(dataclasses.replace(s, blind=True), policy).stop is False


def test_a_goal_that_the_money_left_cannot_reach_ends_the_run_now():
    s = _snap(wave=2, n=20, counted=3, counted_before=2, first_gain=2, fit_count=5, fit_before=3, budget_eur=1.0,
              spent_eur=0.8)
    d = evaluate(s, ON)
    assert (d.stop, d.termination, d.note) == (True, BUDGET, "projected")
    rich = _snap(wave=2, n=20, counted=3, counted_before=0, first_gain=3, fit_count=5, fit_before=3, budget_eur=100.0,
                 spent_eur=0.8)
    assert evaluate(rich, ON).stop is False


def test_the_cost_aware_rules_never_end_the_first_wave_nor_a_met_goal_and_are_off_by_default():
    first = _snap(wave=1, n=20, counted=1, first_gain=1, budget_eur=0.5, spent_eur=0.4)
    assert evaluate(first, ON).stop is False
    met = _snap(wave=2, n=3, counted=3, first_gain=1, budget_eur=0.0)
    assert evaluate(met, ON).termination == GOAL
    s = _snap(wave=2, n=20, counted=3, first_gain=2, budget_eur=1.0, spent_eur=0.8, fit_count=1, fit_before=0)
    assert evaluate(s, Policy.legacy()).stop is False


@pytest.mark.parametrize("seed", range(50))
def test_the_new_rules_only_add_stops_and_never_override_the_goal_or_the_clock(seed):
    rng = random.Random(seed)
    for _ in range(400):
        s = random_snapshot(rng)
        old, new = evaluate(s, Policy.legacy()), evaluate(s, ON)
        if old.stop:
            assert new.stop
            if old.termination in (GOAL, CLOCK, BUDGET):
                assert new.termination == old.termination
        # an early stop is always one of the closed set
        assert new.termination in (None, GOAL, CLOCK, BUDGET, DIMINISHING, UNATTAINABLE)


def test_the_cost_estimate_starts_at_the_plans_and_moves_to_the_runs_own():
    base = dict(counted=0, spent_eur=0.0)
    assert cost_per_lead(_snap(**base), Policy(prior_cpl_eur=0.2)) == pytest.approx(0.2)
    rich = _snap(counted=20, spent_eur=2.0)
    assert 0.09 < cost_per_lead(rich, Policy(prior_cpl_eur=0.5)) < 0.15              # mostly the run's own 0.10
    assert cost_per_lead(_snap(counted=5, spent_eur=1.0), Policy(prior_cpl_eur=0.0, pre_plan_eur=1.0)) == 0.0
    for bad in (float("nan"), float("inf"), -1.0):
        assert cost_per_lead(_snap(counted=2, spent_eur=bad), Policy(prior_cpl_eur=bad)) >= 0.0


# ── E3 ───────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _kinds(s, **policy):
    return [d.kind for d in diagnose(s, Policy(**policy))]


def test_each_deficit_at_just_below_and_just_above_its_threshold():
    quiet = dict(n=10, candidates_new=10)
    assert _kinds(_snap(**quiet, rejections=(("geography", 2), ("known", 6)))) == []
    assert _kinds(_snap(**quiet, rejections=(("geography", 3), ("known", 6)))) == ["wrong_geography"]
    assert _kinds(_snap(**quiet, rejections=(("geography", 3), ("known", 20)))) == []          # under 25 %
    assert _kinds(_snap(**quiet, rejections=(("directory", 3), ("known", 6)))) == ["directories_dominate"]
    assert "criteria_too_strict" not in _kinds(_snap(**quiet, rejections=(("sector", 4), ("known", 1))))
    assert "criteria_too_strict" in _kinds(_snap(**quiet, rejections=(("sector", 5), ("known", 1))))
    assert _kinds(_snap(n=10, candidates_new=2)) == ["short_of_candidates"]
    assert _kinds(_snap(**quiet, fit_count=5, fit_before=2, named=1, named_before=0)) == ["fit_but_no_owner"]
    assert _kinds(_snap(**quiet, fit_count=5, fit_before=2, named=2, named_before=0)) == []
    assert _kinds(_snap(**quiet, counted=3, routes=0)) == ["all_unreachable"]
    assert _kinds(_snap(**quiet, counted=3, routes=0), people=False) == []                   # no owners in this mode


def test_the_diagnosis_is_ordered_pure_and_free_of_text():
    s = _snap(n=10, candidates_new=1, counted=3, routes=0, fit_count=5, fit_before=1, named=1,
              rejections=(("geography", 6), ("directory", 6), ("sector", 1)))
    first = diagnose(s, Policy())
    assert first == diagnose(s, Policy())
    assert [d.kind for d in first] == ["short_of_candidates", "wrong_geography", "directories_dominate",
                                       "criteria_too_strict", "fit_but_no_owner", "all_unreachable"][:len(first)]
    assert all(isinstance(d, Deficit) and isinstance(d.magnitude, float) for d in first)
    assert evaluate(s, Policy(diagnose=True)).diagnosis == first and evaluate(s, Policy()).diagnosis == ()


@pytest.mark.parametrize("seed", range(20))
def test_diagnose_never_raises_on_any_snapshot(seed):
    rng = random.Random(seed)
    for _ in range(500):
        diagnose(random_snapshot(rng), Policy(people=rng.random() < 0.5))


def test_ten_thousand_rejections_are_read_at_once():
    import time
    s = _snap(rejections=tuple((f"b{i}", 1) for i in range(10_000)) + (("geography", 10_000),))
    started = time.perf_counter()
    kinds = [d.kind for d in diagnose(s)]
    assert time.perf_counter() - started < 1.0
    assert "wrong_geography" in kinds and "short_of_candidates" in kinds
