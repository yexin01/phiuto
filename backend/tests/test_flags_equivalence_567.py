"""Each steps 5–7 flag, off, leaves the stage it controls as the old code ran it; and the run economics are held
(docs/PIPELINE-STEP-5-6-7 §6.4, §1.4). Offline fixtures only; costs are the offline meter's."""
import pytest

OFF = {"early_stop": "off", "deficit_replan": False, "angle_dedupe": False, "llm_angles": False,
       "crm_triage_columns": False, "draft_claim_check": "off", "draft_cap": False, "gap_cost_note": False}


@pytest.fixture(autouse=True)
def _every_run_sees_the_same_world(settings):
    """These tests run the engine twice on one store and compare: company memory (ADR-0024) would have the second run
    skip what the first delivered."""
    settings.memory = False


def _apply(settings, **values):
    for name, value in {**OFF, **values}.items():
        setattr(settings, name, value)


def _shape(result):
    calls = {line.seam: line.calls for line in result.costs}
    return sorted((l.company.domain, l.status, l.rank) for l in result.leads), calls


@pytest.mark.parametrize("flag,on", [("early_stop", "always"), ("deficit_replan", True), ("angle_dedupe", True),
                                     ("llm_angles", True), ("draft_claim_check", "numbers")])
def test_a_wave_flag_alone_changes_nothing_when_the_goal_is_met_in_the_first_wave(settings, run_engine, flag, on):
    _apply(settings)
    _r, plain = run_engine(n_leads=3)
    _apply(settings, **{flag: on})
    _r, flagged = run_engine(n_leads=3)
    assert _shape(flagged) == _shape(plain), flag


def test_the_draft_cap_changes_only_how_many_drafts_are_made(settings, run_engine):
    _apply(settings)
    _r, legacy = run_engine(n_leads=3)
    _apply(settings, draft_cap=True)
    _r, capped = run_engine(n_leads=3)
    (leads_a, calls_a), (leads_b, calls_b) = _shape(legacy), _shape(capped)
    assert leads_a == leads_b
    assert calls_b["approach.draft"] <= calls_a["approach.draft"] and calls_b["approach.draft"] <= 4


def test_every_flag_off_the_gap_report_has_no_price_and_the_old_csv_header(settings, run_engine):
    from phiuto.deliver import to_crm_csv
    _apply(settings)
    _r, result = run_engine(n_leads=3)
    assert result.gap_report.cost_note == ""
    header = to_crm_csv(result, "hubspot", triage=False).splitlines()[0]
    assert "Phiuto route" not in header


def test_the_default_run_prices_itself_for_the_owner():
    from phiuto.config import Settings
    assert Settings(offline=True).gap_cost_note is True


def test_economics_for_three_leads_are_unchanged(settings, run_engine):
    _run, result = run_engine(n_leads=3)
    assert result.gap_report.termination == "goal_satisfied" and abs(result.total_cost_eur - 0.2255) < 0.002


def test_economics_for_twenty_leads_hold_the_spec_targets(settings, run_engine):
    _apply(settings)
    _r, before = run_engine(n_leads=20)
    settings.early_stop = "always"
    settings.deficit_replan = settings.angle_dedupe = settings.llm_angles = True
    _r, after = run_engine(n_leads=20)
    assert after.total_cost_eur <= 0.40 and after.total_cost_eur < before.total_cost_eur
    assert len(after.leads) >= len(before.leads) - 1        # no lead of value is given up for the saving
