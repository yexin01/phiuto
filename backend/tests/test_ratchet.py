"""The gate a changed behaviour passes (docs/adr/0028): no gated number worse than its tolerance, at least one better
than noise explains, and "too few to tell" instead of a pass when the sample is small. Every statistic is checked
against arithmetic written out here."""

from __future__ import annotations

import copy
import math

import pytest

from phiuto.evalkit import stats
from phiuto.evalkit.ratchet import DEFAULT_GATES, EXIT_CODES, Gate, parse_gate, ratchet

Z = 1.959963984540054


def rate(k: int, n: int, **over) -> dict:
    return {"kind": "rate", "value": k / n, "k": k, "n": n, **over}


def mean(value: float, sd: float | None, n: int) -> dict:
    return {"kind": "mean", "value": value, "sd": sd, "n": n}


def card(cases: dict | None = None, **metrics: dict) -> dict:
    return {"metrics": metrics, "cases": cases or {}}


PRECISION = {"precision": {"direction": "higher", "tolerance": 0.02}}


def only(verdict):
    (result,) = verdict.gates
    return result


# ── the arithmetic ───────────────────────────────────────────────────────────

def test_the_wilson_interval_matches_the_formula_by_hand():
    # p = 0.8, n = 10: centre (p + z²/2n) / (1 + z²/n), half z·√(p(1−p)/n + z²/4n²) / (1 + z²/n)
    denom = 1 + Z * Z / 10
    centre = (0.8 + Z * Z / 20) / denom
    half = Z * math.sqrt(0.8 * 0.2 / 10 + Z * Z / 400) / denom
    assert stats.wilson(8, 10) == pytest.approx((centre - half, centre + half))
    assert stats.wilson(8, 10) == pytest.approx((0.4902, 0.9433), abs=5e-4)


def test_newcombes_interval_of_a_difference_by_hand():
    # 0 of 10 then 10 of 10: wilson(0, 10) ends at z²/(10 + z²) = 0.2775 and wilson(10, 10) begins at 1 − 0.2775, so the
    # lower end is 1 − √2·0.2775 = 0.6075 and the upper end is exactly the difference, 1
    edge = Z * Z / (10 + Z * Z)
    assert stats.newcombe(0, 10, 10, 10) == pytest.approx((1 - math.sqrt(2) * edge, 1.0))
    # 40/50 -> 48/50: wilson = [0.6696, 0.8876] and [0.8654, 0.9890]
    low, high = stats.newcombe(40, 50, 48, 50)
    assert low == pytest.approx(0.16 - math.sqrt((0.96 - 0.8654) ** 2 + (0.8876 - 0.8) ** 2), abs=1e-3)
    assert high == pytest.approx(0.16 + math.sqrt((0.9890 - 0.96) ** 2 + (0.8 - 0.6696) ** 2), abs=1e-3)
    assert (low, high) == pytest.approx((0.0311, 0.2935), abs=1e-3)


def test_welchs_interval_by_hand():
    # n = 5 on each side, sd 1: standard error √(1/5 + 1/5) = 0.6325, t for 4 degrees of freedom = 2.776
    half = 2.776 * math.sqrt(0.4)
    assert stats.welch(10.0, 1.0, 5, 8.0, 1.0, 5) == pytest.approx((-2 - half, -2 + half))
    with pytest.raises(ValueError):
        stats.welch(1.0, 0.0, 1, 2.0, 0.0, 5)
    # past 30 degrees of freedom the last value stands in for the normal 1.96, a hair wider
    assert stats.welch(0.0, 1.0, 100, 0.0, 1.0, 100)[1] == pytest.approx(2.042 * math.sqrt(0.02))


def test_mcnemars_exact_p_by_hand():
    # only discordant cases count: all six one way is 2 · (1/2⁶), five is 2 · (1/2⁵), one against nine is 2 · 11/2¹⁰
    assert stats.mcnemar_exact(0, 6) == 2 / 64 == 0.03125
    assert stats.mcnemar_exact(0, 5) == 2 / 32 == 0.0625
    assert stats.mcnemar_exact(1, 9) == 22 / 1024


# ── rates ────────────────────────────────────────────────────────────────────

def test_a_rate_that_beats_the_noise_passes_and_moves_one_stage_at_a_time():
    before, after = card(precision=rate(40, 50)), card(precision=rate(48, 50))      # interval [+0.031, +0.294]
    stages = {stage: ratchet(before, after, PRECISION, stage=stage) for stage in ("off", "shadow", "canary")}
    assert [v.outcome for v in stages.values()] == ["pass"] * 3 and stages["off"].passed
    assert [v.stage for v in stages.values()] == ["shadow", "canary", "default"]
    assert only(stages["off"]).status == "improved" and only(stages["off"]).difference_95[0] > 0


def test_a_gain_that_noise_explains_is_not_an_improvement():
    verdict = ratchet(card(precision=rate(40, 50)), card(precision=rate(44, 50)), PRECISION, stage="shadow")
    assert verdict.outcome == "no_improvement" and verdict.stage == "shadow" and not verdict.passed
    assert only(verdict).difference_95[0] < 0 < only(verdict).difference_95[1]


def test_below_the_minimum_sample_the_answer_is_too_few_never_a_pass():
    # 0 of 8 to 8 of 8 is beyond noise (lower end > 0), and 8 is still under the 30 the gate asks for
    before, after = card(precision=rate(0, 8)), card(precision=rate(8, 8))
    assert stats.newcombe(0, 8, 8, 8)[0] > 0
    for stage, next_stage in (("off", "shadow"), ("shadow", "shadow"), ("canary", "canary")):
        verdict = ratchet(before, after, PRECISION, stage=stage)
        assert (verdict.outcome, verdict.stage, only(verdict).status) == ("too_few_to_tell", next_stage, "too_few")
    # one side large enough is not enough
    assert ratchet(card(precision=rate(20, 40)), card(precision=rate(8, 8)), PRECISION).outcome == "too_few_to_tell"


def test_a_regression_blocks_whatever_else_got_better_and_takes_the_change_off():
    gates = {**PRECISION, "signals": {"direction": "higher", "tolerance": 0.05}}
    before = card(precision=rate(40, 50), signals=rate(30, 50))
    after = card(precision=rate(48, 50), signals=rate(20, 50))
    verdict = ratchet(before, after, gates, stage="canary")
    assert verdict.outcome == "regressed" and verdict.stage == "off"
    assert {g.gate: g.status for g in verdict.gates} == {"precision": "improved", "signals": "regressed"}
    assert EXIT_CODES[verdict.outcome] == 1


def test_worse_within_the_tolerance_is_held_and_a_sure_loss_blocks_under_the_minimum():
    assert only(ratchet(card(precision=rate(40, 50)), card(precision=rate(39, 50)), PRECISION)).status == "held"
    # 8 of 8 to 0 of 8 is too small to promote on and far too clear to wave through
    assert only(ratchet(card(precision=rate(8, 8)), card(precision=rate(0, 8)), PRECISION)).status == "regressed"


def test_a_share_with_little_support_is_judged_by_what_is_known_not_by_its_denominator():
    # the share of delivered leads marked bad: 100 delivered, only 12 of them ever marked
    gates = {"bad": {"direction": "lower", "tolerance": 0.02}}
    before = card(bad=rate(10, 100, support=12))
    after = card(bad=rate(0, 100, support=12))
    result = only(ratchet(before, after, gates))
    assert result.status == "too_few" and (result.n_before, result.n_after) == (12, 12)


def test_fewer_marked_leads_do_not_hide_more_bad_ones():
    gates = {"bad": {"direction": "lower", "tolerance": 0.02}}
    # both runs: 10 of 100 delivered leads marked bad. All 100 were reviewed before, only 40 after: 10 % -> 25 %
    result = only(ratchet(card(bad=rate(10, 100, support=100)), card(bad=rate(10, 100, support=40)), gates))
    assert (result.status, result.before, result.after) == ("regressed", 0.1, 0.25)
    assert result.detail.endswith("compared among the marked")


# ── paired cases ─────────────────────────────────────────────────────────────

GOOD = {"good": {"direction": "higher", "paired": True}}


def cases(right: int, wrong: int, prefix: str = "c") -> dict:
    return {f"{prefix}{i}": i < right for i in range(right + wrong)}


def test_paired_cases_improve_only_past_mcnemars_test():
    before = card({"good": cases(34, 6)})
    six = card({"good": cases(40, 0)})
    verdict = ratchet(before, six, GOOD)
    assert verdict.outcome == "pass" and only(verdict).p_value == 0.03125 and only(verdict).n_before == 40
    five = card({"good": {**cases(34, 6), **{f"c{i}": True for i in range(34, 39)}}})
    assert only(ratchet(before, five, GOOD)).status == "held" and only(ratchet(before, five, GOOD)).p_value == 0.0625


def test_one_case_that_broke_blocks_even_on_a_tiny_sample():
    verdict = ratchet(card({"good": cases(3, 0)}), card({"good": cases(2, 1)}), GOOD)
    assert verdict.outcome == "regressed" and "1 lost" in only(verdict).detail
    # as many broken as fixed is no net loss, and on 4 cases it is no gain either
    swapped = ratchet(card({"good": {"a": True, "b": False, "c": True, "d": True}}),
                      card({"good": {"a": False, "b": True, "c": True, "d": True}}), GOOD)
    assert swapped.outcome == "too_few_to_tell"


def test_a_case_only_one_side_has_counts_only_where_absence_is_a_loss():
    before, after = card({"good": {"a": True, "b": True}}), card({"good": {"a": True}})
    assert only(ratchet(before, after, GOOD)).status == "too_few"                      # "b" is not comparable
    lost = only(ratchet(before, after, {"good": {**GOOD["good"], "absent_wrong": True}}))
    assert lost.status == "regressed" and lost.n_before == 2


def test_a_case_a_side_never_judged_is_left_out_not_counted_as_lost():
    gates = {"good": {**GOOD["good"], "absent_wrong": True, "min_n": 1}}
    before = card({"good": {"a": True, "b": True, "c": False}})
    after = {**card({"good": {"a": True}}), "unjudged": ["b", "c"]}          # turned away as known or excluded
    result = only(ratchet(before, after, gates))
    assert (result.status, result.n_before) == ("held", 1) and "2 left out" in result.detail
    # the other way round: what the first run never judged is no gain either
    assert only(ratchet(after, before, gates)).n_before == 1
    # listed as unjudged and yet absent for no reason on the other side: still lost
    assert only(ratchet(card({"good": {"a": True, "d": True}}), after, gates)).status == "regressed"
    nothing = only(ratchet(card({"good": {"b": True}}), {**card({"good": {}}), "unjudged": ["b"]}, gates))
    assert nothing.status == "missing" and ratchet(before, {**card(), "unjudged": ["a", "b", "c"]}, gates).outcome \
        == "too_few_to_tell"


# ── means, ratios, gates that cannot be judged ───────────────────────────────

def test_a_per_run_mean_needs_enough_runs_and_a_difference_bigger_than_its_spread():
    gates = {"cost": {"direction": "lower", "tolerance": 0.05, "relative": True, "min_n": 5}}
    before = card(cost=mean(10.0, 1.0, 5))
    assert only(ratchet(before, card(cost=mean(8.0, 1.0, 5)), gates)).status == "improved"      # margin 1.76 < 2
    assert only(ratchet(before, card(cost=mean(8.5, 1.0, 5)), gates)).status == "held"          # margin 1.76 > 1.5
    assert only(ratchet(before, card(cost=mean(10.4, 1.0, 5)), gates)).status == "held"         # 4 % of 10
    assert only(ratchet(before, card(cost=mean(10.6, 1.0, 5)), gates)).status == "regressed"    # 6 %
    assert only(ratchet(before, card(cost=mean(5.0, 0.1, 4)), gates)).status == "too_few"


def test_a_number_with_no_measure_of_its_noise_can_block_and_can_never_carry_a_change():
    gates = {"ece": {"direction": "lower", "tolerance": 0.02}}
    value = lambda v: {"kind": "value", "value": v, "n": 100}                                    # noqa: E731
    assert ratchet(card(ece=value(0.2)), card(ece=value(0.05)), gates).outcome == "no_improvement"
    assert ratchet(card(ece=value(0.05)), card(ece=value(0.2)), gates).outcome == "regressed"
    # a mean without a spread (a liverun report) is the same: it blocks and never carries
    cost = {"cost": {"direction": "lower"}}
    assert ratchet(card(cost=mean(2.0, None, 40)), card(cost=mean(1.0, None, 40)), cost).outcome == "no_improvement"


def test_a_required_gate_that_cannot_be_judged_stops_a_pass_and_an_optional_one_does_not():
    better = {"precision": rate(48, 50)}
    before = card(precision=rate(40, 50))
    gates = {**PRECISION, "signals": {"direction": "higher"}}
    missing = ratchet(before, card(**better), gates)
    assert missing.outcome == "too_few_to_tell"
    assert [g.status for g in missing.gates] == ["improved", "missing"]
    assert ratchet(before, card(**better), {**gates, "signals": {"direction": "higher", "required": False}}).passed
    nothing = {"signals": {"direction": "higher", "required": False}}
    assert ratchet(before, card(**better), nothing).outcome == "too_few_to_tell"      # nothing was judged at all


def test_a_value_that_is_not_a_number_is_missing_not_compared():
    for junk in (None, "0.9", True, float("nan"), float("inf")):
        verdict = ratchet(card(precision=rate(40, 50)), card(precision={"kind": "rate", "value": junk, "n": 50}), PRECISION)
        assert only(verdict).status == "missing"
    assert ratchet({}, {}, PRECISION).outcome == "too_few_to_tell"


def test_the_verdict_is_the_same_every_time_and_the_cards_are_not_touched():
    before, after = card({"good": cases(34, 6)}, precision=rate(40, 50)), card({"good": cases(40, 0)}, precision=rate(48, 50))
    kept = copy.deepcopy((before, after))
    gates = {**PRECISION, **GOOD}
    assert ratchet(before, after, gates).as_dict() == ratchet(before, after, gates).as_dict()
    assert (before, after) == kept


# ── gates ────────────────────────────────────────────────────────────────────

def test_the_default_gates_ask_for_what_a_silent_regression_would_hide():
    required = {name for name, gate in DEFAULT_GATES.items() if gate.required}
    assert required == {"good_delivered", "precision_at_10", "bad_fit_share", "stated_claim_share",
                        "verified_dated_signal_share", "leads_per_run", "cost_per_run_eur", "minutes_per_run"}
    assert DEFAULT_GATES["good_delivered"].paired and DEFAULT_GATES["good_delivered"].absent_wrong
    assert not DEFAULT_GATES["bad_kept_out"].absent_wrong          # a company that merely vanished earns no credit
    assert ratchet({}, {}).outcome == "too_few_to_tell"


@pytest.mark.parametrize("data", [
    {"direction": "up"}, {"tolerance": 0.1}, {"direction": "higher", "tolerence": 0.1},
    {"direction": "higher", "tolerance": -0.1}, {"direction": "higher", "tolerance": "0"},
    {"direction": "higher", "min_n": 0}, {"direction": "higher", "min_n": 2.5},
    {"direction": "higher", "paired": "yes"}, "higher",
])
def test_a_misspelt_or_impossible_gate_is_refused(data):
    with pytest.raises(ValueError):
        parse_gate("g", data)


def test_a_gate_reads_from_an_object_or_is_taken_as_it_is():
    gate = Gate("lower", 0.1, relative=True)
    assert parse_gate("g", gate) is gate
    assert parse_gate("g", {"direction": "lower", "tolerance": 0.1, "relative": True}) == gate
    with pytest.raises(ValueError, match="judges nothing"):
        ratchet({}, {}, {})
    with pytest.raises(ValueError, match="stage"):
        ratchet({}, {}, PRECISION, stage="default")
