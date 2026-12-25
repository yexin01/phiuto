"""What a run's stored verdicts add up to: which criterion turns companies away.

Pure functions over the leads and rejections a run keeps. No model is asked anything here, and nothing counted is a
score of a company. Only companies whose criteria were judged are counted: one left out as already known, merged as a
duplicate before it was read, or never read at all carries no verdict.
"""

from __future__ import annotations

from collections.abc import Iterable

from .models import Criterion, CriterionResult, CriterionStep, Lead, Rejected


def assessed_verdicts(leads: Iterable[Lead], rejected: Iterable[Rejected]) -> list[list[CriterionResult]]:
    """The verdicts of every company this run judged, one list per company."""
    return [lead.criteria for lead in leads if lead.criteria] + [r.criteria for r in rejected if r.criteria]


def criteria_funnel(criteria: Iterable[Criterion], leads: Iterable[Lead],
                    rejected: Iterable[Rejected]) -> list[CriterionStep]:
    """Per criterion of the goal, in the goal's order: how many assessed companies passed it, failed it and could not
    be tested against it. A "not for" gate is a criterion like any other, under its own text."""
    companies = [{r.criterion_id: r.verdict for r in results} for results in assessed_verdicts(leads, rejected)]
    if not companies:
        return []
    steps = []
    for c in criteria:
        verdicts = [company[c.id] for company in companies if c.id in company]
        passed, failed, untestable = (verdicts.count(v) for v in ("pass", "fail", "undecidable"))
        steps.append(CriterionStep(
            label=c.text, criterion_id=c.id, kind=c.kind, count=failed, passed=passed, failed=failed,
            untestable=untestable, note=f"{passed} passed, {failed} failed, {untestable} could not be tested"))
    return steps


def most_rejecting(funnel: Iterable[CriterionStep]) -> str:
    """The sentence naming the hard criterion that turned away the most, when that was more than half of the companies
    it was judged on; else "". A tie goes to the criterion the goal lists first."""
    hard = [step for step in funnel if step.kind == "hard"]
    if not hard:
        return ""
    top = max(hard, key=lambda step: step.failed)
    judged = top.passed + top.failed + top.untestable
    if top.failed * 2 <= judged:
        return ""
    return (f"The criterion that turned away the most: “{top.label}” — {top.failed} of the {judged} companies "
            "assessed failed it.")
