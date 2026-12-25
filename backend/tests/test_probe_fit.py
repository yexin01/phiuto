"""The probe measures the share that fits instead of assuming it (docs/PIPELINE-STEP-1-2-UNDERSTAND-PLAN.md C1, C2)."""
import pytest

from phiuto.models import GoalSpec, Icp, ModelField, ProductModel
from phiuto.plan import _wilson, preview_from_probe, preview_of_remainder
from phiuto.publicview import STRICT
from phiuto.qualify import screen_fit


def _goal(geo="Sweden"):
    return GoalSpec(statement="x", n_leads=20, geographies=[geo], criteria=[], persona=[])


def _model(*sectors):
    field = ModelField(value="x", status="inferred")
    return ProductModel(seller_name="S", seller_domain="s.se", offer=field, category=field,
                        icp=Icp(sectors=list(sectors)))


@pytest.mark.parametrize("people", [True, False])
@pytest.mark.parametrize("visitor", [False, True])
def test_an_estimate_the_ceiling_cannot_pay_for_says_so_and_promises_that_much_less(visitor, people):
    """It said "about 20 leads ... for roughly €9" to a run whose ceiling was €4."""
    base = (_goal(), 30, 8, 8, 8, 4, 1)
    full = preview_from_probe(*base, people=people, visitor=visitor)
    half = preview_from_probe(*base, people=people, visitor=visitor, budget_eur=full.est_cost_eur / 2)
    ceiling = "this scout's limit" if visitor else "the run's budget ceiling"
    assert half.binding_constraint == ceiling and f"as far as {ceiling} reaches" in half.narrative
    found = lambda p: p.est_qualifying if people else p.est_company_only
    assert 0 < found(half) <= found(full) / 2 and found(full) <= 20
    assert half.est_cost_eur == full.est_cost_eur, "the figure stays what reading everything costs"
    if visitor:
        assert not STRICT.search(half.narrative)                     # a visitor reads no money and no budget words
    assert found(preview_from_probe(*base, people=people, visitor=visitor, budget_eur=0.0)) == 0
    assert preview_from_probe(*base, people=people, visitor=visitor, budget_eur=1000.0) == full


def test_the_remainder_of_a_stopped_run_is_held_to_the_ceiling_too():
    goal = _goal()
    full = preview_of_remainder(goal, carried=4, held=3, undrafted=0, candidate_multiplier=4)
    half = preview_of_remainder(goal, carried=4, held=3, undrafted=0, candidate_multiplier=4,
                                budget_eur=full.est_cost_eur / 2)
    assert (full.est_qualifying, half.est_qualifying) == (16, 8)
    assert "expect about 8 of the 16 leads still wanted" in half.narrative
    assert half.binding_constraint == "the run's budget ceiling" and not full.binding_constraint


@pytest.mark.parametrize("n", [3, 10, 50])
def test_one_more_candidate_never_lowers_the_estimate_and_the_search_waves_bound_it(n: int):
    goal = GoalSpec(statement="x", n_leads=n, geographies=["Sweden"], criteria=[], persona=[])
    costs = [preview_from_probe(goal, found, 8, 6, 3, 4, 1).est_cost_eur for found in range(0, 601)]
    assert costs == sorted(costs)
    assert preview_from_probe(goal, 4000, 8, 6, 3, 4, 1).est_universe == n * 4 * 3
    many = preview_from_probe(goal, 4000, 8, 6, 3, 4, 1, max_waves=1)
    assert many.est_universe == n * 4 and f"Over the ~{n * 4} of them the run can read" in many.narrative


def test_the_screen_reads_geography_and_sector_for_free():
    model = _model("Plastic injection moulding")
    assert screen_fit(_goal(), model, "acme.se", "We make moulding tools")
    assert not screen_fit(_goal(), model, "acme.com", "We make moulding tools")           # no country signal
    assert screen_fit(_goal(), model, "acme.com", "Based in Sweden. Moulding tools.")
    assert not screen_fit(_goal(), model, "acme.se", "We sell shoes")                      # wrong sector
    assert screen_fit(_goal(), _model(), "acme.se", "anything")                            # no sector read: not a filter


def test_the_screen_does_not_pass_a_number_for_a_market_it_is_not():
    assert not screen_fit(_goal("Germany"), _model(), "acme.com", "Org.nr 556016-0680")


def test_a_measured_fit_replaces_the_assumed_one():
    base = (_goal(), 12, 6, 6, 3, 1, 4)
    assumed = preview_from_probe(*base, people=False)
    low = preview_from_probe(*base, people=False, fit_hits=0, fit_screened=6)
    high = preview_from_probe(*base, people=False, fit_hits=6, fit_screened=6)
    assert low.est_company_only < assumed.est_company_only < high.est_company_only


def test_the_interval_narrows_with_a_larger_sample():
    lo6, hi6 = _wilson(3, 6)
    lo60, hi60 = _wilson(30, 60)
    assert hi60 - lo60 < hi6 - lo6 and lo6 < 0.5 < hi6
    assert _wilson(0, 0) == (0.0, 1.0)


def _finished(store, run_id, est_cost, est_min, cost, seconds, scale=1.0, *, termination="goal_satisfied",
              review=False, pre_plan=0.0, same_count=False):
    store.create_run(run_id, "https://s.se", {"review": review})
    costs = [{"seam": "company.assess", "est_eur": cost}]
    if pre_plan:
        costs += [{"seam": "product.model", "est_eur": pre_plan}, {"seam": "strategy.buyers", "est_eur": pre_plan}]
    store.update_run(run_id, status="done",
                     plan_json={"preview": {"est_cost_eur": est_cost, "est_minutes": est_min,
                                            "cost_scale": scale, "time_scale": scale,
                                            **({"same_count_at_review": True} if same_count else {})}},
                     result_json={"costs": costs, "elapsed_seconds": seconds,
                                  "gap_report": {"requested": 1, "termination": termination}})


def test_estimates_are_corrected_by_what_finished_runs_really_cost(store):
    assert store.estimate_calibration() == (1.0, 1.0)                    # no history: no correction
    _finished(store, "a", 2.0, 5.0, 1.0, 600)
    _finished(store, "b", 2.0, 5.0, 1.0, 600)
    assert store.estimate_calibration() == (1.0, 1.0)                    # two runs say nothing yet
    _finished(store, "c", 2.0, 5.0, 1.0, 600)
    assert store.estimate_calibration() == (0.5, 2.0)                    # half the money, twice the time


def test_an_already_corrected_estimate_is_measured_raw(store):
    for run_id in "abc":
        _finished(store, run_id, 1.0, 10.0, 1.0, 600, scale=0.5)         # raw estimate was 2.0 € / 20 min
    assert store.estimate_calibration() == (0.5, 0.5)


def test_the_scales_reach_the_preview():
    base = (_goal(), 12, 6, 6, 3, 1, 4)
    plain = preview_from_probe(*base, people=False)
    scaled = preview_from_probe(*base, people=False, cost_scale=0.5, time_scale=2.0)
    assert abs(scaled.est_cost_eur - plain.est_cost_eur * 0.5) <= 0.01
    assert abs(scaled.est_minutes - plain.est_minutes * 2) <= 0.1 and scaled.cost_scale == 0.5


def test_a_company_two_searches_agree_on_is_assessed_first():
    from phiuto.seed import consensus
    a = [("Solo", "https://solo.se", "", ""), ("Both", "https://both.se", "", "")]
    b = [("Other", "https://other.se", "", ""), ("Both", "https://www.both.se/x", "", "")]
    score = consensus([a, b])
    assert max(score, key=score.get) == "both.se" and set(score) == {"solo.se", "both.se", "other.se"}
    assert consensus([]) == {}


def test_the_sellers_own_not_for_list_leads_the_goal():
    from phiuto.models import RunOptions
    from phiuto.understand import compile_goal
    model = _model("Plastics")
    model.disqualifiers = [ModelField(value=f"inferred {i}", status="inferred") for i in range(3)]
    goal = compile_goal(model, RunOptions(disqualifiers=["Public sector bodies", " Agencies  and consultancies "]),
                        default_n=10, max_n=50)
    d = [c for c in goal.criteria if c.id.startswith("C-d")]
    assert [c.text.removeprefix("Is NOT this kind of company: ") for c in d] == [
        "Public sector bodies", "Agencies and consultancies", "inferred 0", "inferred 1"]
    assert [c.status for c in d] == ["stated", "stated", "inferred", "inferred"]
    assert not [c for c in compile_goal(model, RunOptions(), default_n=10, max_n=50).criteria
                if c.id.startswith("C-d") and "inferred" not in c.text]


def test_without_the_sellers_words_two_inferred_not_fors_remain_the_most():
    from phiuto.models import RunOptions
    from phiuto.understand import compile_goal
    model = _model("Plastics")
    model.disqualifiers = [ModelField(value=f"inferred {i}", status="inferred") for i in range(3)]
    d = [c for c in compile_goal(model, RunOptions(), default_n=10, max_n=50).criteria if c.id.startswith("C-d")]
    assert len(d) == 2


def test_only_a_run_that_ran_its_course_calibrates_and_only_its_own_spend_counts(store):
    for run_id in "abc":                                       # three clean runs: half the money, the plan's own spend
        _finished(store, run_id, 2.0, 5.0, 1.0, 600, pre_plan=5.0)       # reading the seller's site is not in the estimate
    for run_id, kind in (("d", "budget_ceiling"), ("e", "wall_clock_ceiling"), ("f", "cancelled")):
        _finished(store, run_id, 2.0, 5.0, 4.0, 6000, termination=kind)  # stopped by a ceiling: says nothing
    # waited on the seller, lead count left alone: cost counts, time does not
    _finished(store, "g", 2.0, 5.0, 1.0, 36000, review=True, same_count=True)
    cost, time = store.estimate_calibration()
    assert (cost, time) == (0.5, 2.0)


def test_a_row_that_will_not_parse_costs_that_row_not_the_estimate(store):
    for run_id in "abc":
        _finished(store, run_id, 2.0, 5.0, 1.0, 600)
    store.create_run("bad", "https://s.se", {})
    store._run("UPDATE runs SET status='done', plan_json='{not json', result_json='[' WHERE id='bad'")
    assert store.estimate_calibration() == (0.5, 2.0)


def test_the_screen_never_holds_an_unknown_market_or_a_foreign_page_against_a_company():
    model = _model("Plastic injection moulding")
    # a market it cannot judge ("DACH" is a group it knows; "EU" is not): passes rather than counting against everyone
    assert screen_fit(_goal("EU"), model, "acme.com", "Plastic moulding", "en")
    assert screen_fit(_goal("DACH"), model, "acme.de", "Plastic moulding", "en")
    assert not screen_fit(_goal("DACH"), model, "acme.se", "Plastic moulding", "en")
    assert screen_fit(_goal("Nordics"), model, "acme.dk", "Plastic moulding", "en")
    # the sector words are the model's English: a Swedish page cannot be judged on them
    assert screen_fit(_goal(), model, "acme.se", "Vi tillverkar detaljer", "sv")
    assert not screen_fit(_goal(), model, "acme.se", "We sell shoes", "en")
    # the country's own language name, as a word; a port or a www in the host; a two-letter market is not a substring
    assert screen_fit(_goal(), model, "acme.com", "Tillverkare i Sverige. Plastic moulding", "en")
    assert screen_fit(_goal(), model, "acme.se:8080", "Plastic moulding", "en")
    assert not screen_fit(_goal(), model, "acme.com", "Swedenborg plastic moulding", "en")
    assert screen_fit(_goal("SE"), model, "acme.se", "Plastic moulding", "en")
    assert not screen_fit(_goal("SE"), model, "acme.com", "These are mouldings. Plastic", "en")
    assert not screen_fit(_goal(), model, "", "", "en")


def test_the_sellers_own_not_for_words_are_not_repeated_by_the_sites():
    from phiuto.models import RunOptions
    from phiuto.understand import compile_goal
    model = _model("Plastics")
    model.disqualifiers = [ModelField(value="public sector bodies", status="inferred"),
                           ModelField(value="Agencies", status="inferred")]
    goal = compile_goal(model, RunOptions(disqualifiers=["Public sector bodies", "  ", ""]), default_n=10, max_n=50)
    d = [c for c in goal.criteria if c.id.startswith("C-d")]
    assert [c.text.removeprefix("Is NOT this kind of company: ") for c in d] == ["Public sector bodies", "Agencies"]
    assert [c.status for c in d] == ["stated", "inferred"]


def test_one_odd_row_in_the_history_does_not_switch_the_calibration_off(store):
    for run_id in "abc":
        _finished(store, run_id, 2.0, 5.0, 1.0, 600)
    store.create_run("odd", "https://s.se", {})
    store.update_run("odd", status="done", plan_json={"preview": {"est_cost_eur": 2.0, "est_minutes": 5.0}},
                     result_json={"costs": 7, "gap_report": {"termination": "goal_satisfied"}})   # a scalar, not a list
    assert store.estimate_calibration() == (0.5, 2.0)


def test_a_cost_line_without_a_seam_still_counts_and_a_review_run_of_a_changed_count_calibrates_neither(store):
    for run_id in "abc":
        _finished(store, run_id, 2.0, 5.0, 1.0, 600)
    store.create_run("noseam", "https://s.se", {})
    store.update_run("noseam", status="done", plan_json={"preview": {"est_cost_eur": 2.0, "est_minutes": 5.0}},
                     result_json={"costs": [{"est_eur": 1.0}], "elapsed_seconds": 600,
                                  "gap_report": {"termination": "goal_satisfied"}})
    for run_id in ("rv1", "rv2", "rv3", "rv4"):     # the lead count was changed at the pause (or is not known)
        _finished(store, run_id, 2.0, 5.0, 8.0, 36000, review=True)
    assert store.estimate_calibration() == (0.5, 2.0)


def test_reviewed_runs_whose_lead_count_was_left_alone_calibrate_cost_and_never_time(store):
    for run_id in "abc":                                    # the hosted default: every run is reviewed
        _finished(store, run_id, 2.0, 5.0, 1.0, 36000, review=True, same_count=True)
    assert store.estimate_calibration() == (0.5, 1.0)
