"""Each refinement of the spine, on its own, must leave the offline run as the unmodified engine runs it, except the one
that exists to change it (docs/PIPELINE-STEP-3-4-DISCOVER-SPINE.md §6.4); and with every one off the run is the old run."""
import pytest

FLAGS = ["spine_admission", "candidate_prior", "adaptive_supply", "rejection_replan", "overlap_stages", "second_look",
         "assess_cache", "prompt_cache_key", "source_bandit"]
BASELINE_CALLS = {"company.assess": 8, "signals.research": 7, "approach.draft": 6, "page.find_people": 2,
                  "people.explore": 2, "seed.search": 4}


@pytest.fixture(autouse=True)
def _every_run_sees_the_same_world(settings):
    """These tests run the engine twice on one store and compare: company memory (ADR-0024) would have the second run
    skip what the first delivered."""
    settings.memory = False


def steps_5_to_7_off(settings):
    """The steps 5–7 refinements (docs/PIPELINE-STEP-5-6-7-…) off: the old evaluator, templates and one draft per candidate."""
    settings.early_stop = "off"
    for flag in ("deficit_replan", "angle_dedupe", "llm_angles", "draft_cap"):
        setattr(settings, flag, False)


def _shape(result):
    leads = sorted((lead.company.domain, lead.status, lead.rank) for lead in result.leads)
    calls = {line.seam: line.calls for line in result.costs}
    return leads, calls


def _only(settings, name):
    for flag in FLAGS:
        setattr(settings, flag, flag == name)


def test_with_every_refinement_off_the_run_is_the_unmodified_run(settings, run_engine):
    for flag in FLAGS:
        setattr(settings, flag, False)
    steps_5_to_7_off(settings)
    _run, result = run_engine(n_leads=3)
    leads, calls = _shape(result)
    assert {seam: calls.get(seam) for seam in BASELINE_CALLS} == BASELINE_CALLS
    assert len(leads) == 7 and abs(result.total_cost_eur - 0.3215) < 0.002
    assert not [r for r in result.rejected if r.stage == "queue"]


@pytest.mark.parametrize("flag", [f for f in FLAGS if f not in ("spine_admission", "overlap_stages")])
def test_a_refinement_that_does_not_change_the_offline_world_changes_nothing_there(settings, run_engine, flag):
    for other in FLAGS:
        setattr(settings, other, False)
    _r, plain = run_engine(n_leads=3)
    _only(settings, flag)
    _r, with_flag = run_engine(n_leads=3)
    assert _shape(with_flag) == _shape(plain), flag


def test_overlapping_the_stages_alone_changes_no_lead(settings, run_engine):
    for other in FLAGS:
        setattr(settings, other, False)
    _r, plain = run_engine(n_leads=4)
    _only(settings, "overlap_stages")
    _r, overlapped = run_engine(n_leads=4)
    assert _shape(overlapped) == _shape(plain)
