"""Supply follows yield (docs/PIPELINE-STEP-3-4-DISCOVER-SPINE.md D4)."""
import random

import pytest

from phiuto.yields import YieldEstimator


def test_before_anything_is_seen_the_configured_multiplier_stands():
    estimator = YieldEstimator(prior_rate=0.25)
    assert estimator.multiplier(4) == 4 and estimator.multiplier(6) == 6 and estimator.rate == 0.25


def test_the_estimate_moves_from_the_prior_to_what_the_run_sees():
    low, high = YieldEstimator(prior_rate=0.25), YieldEstimator(prior_rate=0.25)
    for _ in range(40):
        low.observe(False)
        high.observe(True)
    assert low.multiplier(4) == 8 and high.multiplier(4) == 2          # the clamps
    mixed = YieldEstimator(prior_rate=0.25)
    for i in range(32):
        mixed.observe(i % 2 == 0)                                       # half of them count
    assert 2 <= mixed.multiplier(4) <= 3


def test_a_prior_equal_run_buys_what_the_constant_bought():
    estimator = YieldEstimator(prior_rate=0.25)
    for i in range(80):
        estimator.observe(i % 4 == 0)                                   # exactly the prior yield
    assert estimator.multiplier(4) == 4


@pytest.mark.parametrize("seed", range(50))
def test_the_multiplier_never_leaves_its_bounds_and_never_rises_with_yield(seed):
    rng = random.Random(seed)
    estimator = YieldEstimator(prior_rate=rng.choice([0.05, 0.25, 0.5, 1.0]), prior_weight=rng.randint(1, 20))
    for _ in range(rng.randint(0, 300)):
        estimator.observe(rng.random() < 0.3)
        value = estimator.multiplier(4)
        assert 2 <= value <= 8
    fresh = YieldEstimator(prior_rate=estimator.prior_rate, prior_weight=estimator.prior_weight)
    better = YieldEstimator(prior_rate=estimator.prior_rate, prior_weight=estimator.prior_weight)
    for _ in range(30):
        fresh.observe(False)
        better.observe(True)
    assert better.multiplier(4) <= fresh.multiplier(4)


def test_a_zero_or_absurd_prior_does_not_divide_by_zero():
    for prior in (0.0, -1.0, 7.0):
        estimator = YieldEstimator(prior_rate=prior)
        estimator.observe(False)
        assert 2 <= estimator.multiplier(4) <= 8


# ── D10: which paid angle to spend next ─────────────────────────────────────────────────────────────────────────────
from phiuto.seed import angle_origin                      # noqa: E402
from phiuto.yields import SourceBandit                    # noqa: E402

ANGLES = ["Companies that resemble these customers", "Companies hiring a sustainability lead", "Operating companies in Sweden"]


def _bandit(seed=1, floor=0.0):
    return SourceBandit(random.Random(seed), floor=floor)


def test_an_angle_is_known_by_the_kind_of_company_it_returns():
    assert [angle_origin(a) for a in ANGLES] == ["lookalike", "signal_first", "search"]
    assert angle_origin("Companies where this recently happened: x") == "signal_first"
    assert angle_origin("Companies similar to these good matches") == "lookalike"


def test_without_history_the_order_given_is_kept():
    assert _bandit().rank(ANGLES, angle_origin, {}, {}) == ANGLES
    assert _bandit().rank(ANGLES[:1], angle_origin, {"search": 3}, {}) == ANGLES[:1]
    assert _bandit().rank([], angle_origin, {"search": 3}, {}) == []


def test_the_kind_that_has_counted_most_goes_first_and_nothing_is_lost():
    ranked = _bandit().rank(ANGLES, angle_origin, {"search": 10, "lookalike": 10, "signal_first": 10},
                            {"search": 1, "lookalike": 8, "signal_first": 4})
    assert ranked == [ANGLES[0], ANGLES[1], ANGLES[2]] and sorted(ranked) == sorted(ANGLES)


def test_a_kind_nobody_tried_is_worth_a_coin_flip_and_is_tried():
    ranked = _bandit().rank(ANGLES, angle_origin, {"search": 10, "lookalike": 10}, {"search": 1, "lookalike": 1})
    assert ranked[0] == ANGLES[1]                                    # untried (1/2) beats 2/12


def test_ties_keep_the_given_order():
    assert _bandit().rank(ANGLES, angle_origin, {"x": 1}, {}) == ANGLES


def test_the_same_seed_gives_the_same_order_and_exploration_happens_about_as_often_as_the_floor():
    stats = ({"search": 20, "lookalike": 20, "signal_first": 20}, {"search": 2, "lookalike": 15, "signal_first": 5})
    assert _bandit(7, 0.3).rank(ANGLES, angle_origin, *stats) == _bandit(7, 0.3).rank(ANGLES, angle_origin, *stats)
    rng, explored, best = random.Random(11), 0, None
    for _ in range(10_000):
        out = SourceBandit(rng, floor=0.2).rank(ANGLES, angle_origin, *stats)
        best = out[0] if best is None else best
        explored += out[0] != ANGLES[0]
    assert 0.12 < explored / 10_000 < 0.2 * 1.05 + 0.02            # the floor, less the draws that promote the best again
    assert SourceBandit(random.Random(1), floor=0.0).rank(ANGLES, angle_origin, *stats)[0] == ANGLES[0]
