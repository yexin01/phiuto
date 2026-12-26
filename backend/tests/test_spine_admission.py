"""The admission gate in a whole offline run (docs/PIPELINE-STEP-3-4-DISCOVER-SPINE.md D1/D2, §6.3, §6.4).

The numbers are the ones recorded from the unmodified engine for ``nordlys.example`` and a goal of three leads."""
from __future__ import annotations

import pytest

from phiuto.models import RunResult

BASELINE_SIGNAL_CALLS = 7          # every fitting company reached the dear stage
TOP_THREE = {"hallsta-verkstad.example", "varmland-stal.example", "ostgota-gjuteri.example"}


def _calls(result: RunResult, seam: str) -> int:
    return sum(line.calls for line in result.costs if line.seam == seam)


def _off(settings, **flags):
    settings.spine_admission = False
    settings.candidate_prior = False
    for name, value in flags.items():
        setattr(settings, name, value)


def test_the_dear_stage_is_entered_by_the_goal_plus_slack_not_by_every_company(run_engine):
    _run, result = run_engine(n_leads=3)
    assert _calls(result, "signals.research") <= 3 + 1 + 1             # n + deep_slack, and one that did not count
    top = {lead.company.domain for lead in result.leads[:3]}
    assert top == TOP_THREE                                             # the best three are still the ones delivered
    assert result.gap_report.termination == "goal_satisfied"
    assert result.total_cost_eur <= 0.24 < 0.2991                       # cheaper than the unmodified run


def test_a_company_not_researched_further_is_listed_with_the_reason(run_engine):
    _run, result = run_engine(n_leads=3)
    refused = [r for r in result.rejected if r.stage == "queue"]
    assert refused and all(r.reason_code == "not_attempted" for r in refused)
    assert all("Not researched further" in r.reason for r in refused)


def test_every_candidate_is_accounted_for_exactly_once(run_engine):
    _run, result = run_engine(n_leads=3)
    domains = [lead.company.domain for lead in result.leads] + [r.domain for r in result.rejected]
    assert len(domains) == len(set(domains))                            # never twice (the conservation law)


def test_with_the_gate_off_the_run_is_the_unmodified_run(settings, store, run_engine):
    _off(settings, draft_cap=False)     # the draft cap (steps 5–7, V5) is its own refinement, tested in test_draft_cap
    _run, result = run_engine(n_leads=3)
    assert _calls(result, "signals.research") == BASELINE_SIGNAL_CALLS
    assert len(result.leads) == 7 and abs(result.total_cost_eur - 0.2991) < 0.002
    assert not [r for r in result.rejected if r.stage == "queue"]


@pytest.mark.parametrize("slack", [0, 1, 2])
def test_slack_bounds_how_many_enter_the_dear_stage(settings, run_engine, slack):
    settings.deep_slack = slack
    _run, result = run_engine(n_leads=3)
    assert _calls(result, "signals.research") <= 3 + slack + 1
    assert len([lead for lead in result.leads if lead.person]) >= 3     # the goal is still met


def test_one_lead_and_a_run_that_names_nobody_still_work(settings, run_engine):
    _run, result = run_engine(n_leads=1)
    assert result.leads and result.gap_report.termination == "goal_satisfied"
    settings.people = False
    _run, result = run_engine(n_leads=2)
    assert len(result.leads) >= 2 and all(lead.person is None for lead in result.leads)


def test_running_the_company_signals_beside_the_people_search_changes_no_lead(settings, run_engine):
    """D6: with the gate off, the overlap alone must deliver the same leads with the same signals and the same calls."""
    settings.spine_admission = False
    settings.candidate_prior = False
    settings.memory = False                 # or the second run skips what the first delivered (ADR-0024)

    def shape(result):
        return (sorted((lead.company.domain, lead.status, tuple(sorted(s.type for s in lead.signals))) for lead in result.leads),
                {line.seam: line.calls for line in result.costs})

    settings.overlap_stages = False
    _r, plain = run_engine(n_leads=4)
    settings.overlap_stages = True
    _r, overlapped = run_engine(n_leads=4)
    assert shape(overlapped) == shape(plain)
