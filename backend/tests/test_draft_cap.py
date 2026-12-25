"""Approach drafts only for what is delivered (docs/PIPELINE-STEP-5-6-7 V5)."""
import pytest


def _drafts(result):
    return sum(line.calls for line in result.costs if line.seam == "approach.draft")


def test_without_the_gate_the_cap_holds_the_drafts_to_the_goal_and_the_slack(settings, run_engine):
    settings.spine_admission = False                 # everyone is researched: seven leads for a goal of three
    settings.draft_cap = False
    settings.memory = False                          # two runs of one world: the second skips nothing (ADR-0024)
    _r, legacy = run_engine(n_leads=3)
    settings.draft_cap = True
    _r, capped = run_engine(n_leads=3)
    assert _drafts(legacy) == 6 and _drafts(capped) == 4                    # n + 3, then n + deep_slack
    assert len(capped.leads) == len(legacy.leads) == 7                      # the leads themselves are not touched
    assert sum(1 for lead in capped.leads if lead.approach) == 4


@pytest.mark.parametrize("slack", [1, 2, 3])
def test_the_cap_follows_the_slack(settings, run_engine, slack):
    settings.spine_admission = False
    settings.deep_slack = slack
    _r, result = run_engine(n_leads=3)
    assert _drafts(result) <= 3 + slack


def test_a_lead_without_a_draft_still_renders_in_every_export(settings, run_engine):
    from phiuto.deliver import to_crm_csv, to_csv, to_html
    settings.spine_admission = False
    _r, result = run_engine(n_leads=3)
    assert any(lead.approach is None for lead in result.leads)
    assert to_csv(result) and to_crm_csv(result, "hubspot", triage=True) and to_html("s.se", {}, {}, result)


def test_one_lead_and_the_slack_floor(settings, run_engine):
    settings.deep_slack = 0                          # the cap never goes below one beyond the goal
    _r, result = run_engine(n_leads=1)
    assert _drafts(result) <= 2
