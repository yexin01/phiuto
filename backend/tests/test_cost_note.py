"""V6 — the operator's price of a run (docs/PIPELINE-STEP-5-6-7 §4 V6)."""
import json
import math

import pytest

from phiuto.deliver import cost_note, gap_report
from phiuto.models import GapReport, GoalSpec, RunResult
from phiuto.publicview import _gap_report, _Screen


@pytest.mark.parametrize("spent,counted,wanted,expect", [
    (0.40, 4, 8, "about €0.10 per counted lead (€0.40 in all); the remaining 4 would need about €0.40 more."),
    (0.30, 3, 3, "about €0.10 per counted lead (€0.30 in all)."),
    (0.30, 6, 3, "about €0.05 per counted lead (€0.30 in all)."),
])
def test_wording(spent, counted, wanted, expect):
    assert expect in cost_note(spent, counted, wanted)


@pytest.mark.parametrize("spent,counted", [(1.0, 0), (float("nan"), 3), (float("inf"), 3), (-1.0, 3), (1.0, -2)])
def test_nothing_counted_or_a_bad_spend_gives_no_sentence(spent, counted):
    assert cost_note(spent, counted, 5) == ""


def test_the_early_stop_reason_is_appended():
    assert cost_note(0.4, 4, 8, "Stopped early: the next wave would not pay.").endswith("Stopped early: the next wave would not pay.")


def _report(visitor, cost="a note"):
    return gap_report(GoalSpec(statement="x", n_leads=3), [], [], "goal_satisfied", 5, 4, visitor=visitor, cost=cost)


def test_a_visitor_never_gets_the_note_and_an_owner_does():
    assert _report(True).cost_note == "" and _report(False).cost_note == "a note"


def test_an_old_stored_result_without_the_field_still_validates():
    old = json.loads(_report(False).model_dump_json())
    del old["cost_note"]
    assert GapReport.model_validate(old).cost_note == ""
    assert RunResult.model_validate({"leads": [], "gap_report": old}).gap_report.cost_note == ""


def test_the_public_view_omits_the_note():
    public = _gap_report(_report(False, "€0.10 per counted lead").model_dump(), _public_screen())
    assert "cost_note" not in public and "€" not in json.dumps(public)


def test_a_rerank_keeps_the_stored_note():
    from phiuto.deliver import rerank_stored
    stored = RunResult(leads=[], gap_report=_report(False, "kept")).model_dump()
    assert rerank_stored(stored)["gap_report"]["cost_note"] == "kept"


def test_nan_never_reaches_the_sentence():
    assert math.isnan(float("nan")) and cost_note(float("nan"), 2, 3) == ""


def _public_screen():
    return _Screen(frozenset())
