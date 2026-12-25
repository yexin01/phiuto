"""What a run's stored verdicts add up to: which criterion turns companies away, and every company's verdicts side
by side.

Pure functions over the leads and rejections a run keeps. No model is asked anything here, and nothing counted is a
score of a company. Only companies whose criteria were judged are counted: one left out as already known, merged as a
duplicate before it was read, or never read at all carries no verdict.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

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


def grid(result: Mapping[str, Any] | None, goal: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """Every judged company against every criterion of the goal, from a result and a goal as the store holds them:
    the leads in their order, then the rejected companies whose criteria were judged. A cell is the stored verdict
    with its reason and quotes, or None where the company holds no verdict for that criterion. None when there is
    nothing to lay out."""
    criteria = [c for c in (goal or {}).get("criteria") or [] if c.get("id")]
    stored = result or {}
    rows = [_row(lead.get("criteria"), criteria, company=(lead.get("company") or {}).get("name", ""),
                 domain=(lead.get("company") or {}).get("domain", ""), lead_id=lead.get("id", ""))
            for lead in stored.get("leads") or []]
    rows += [_row(gone.get("criteria"), criteria, company=gone.get("company_name", ""), domain=gone.get("domain", ""),
                  rejected=True, reason_code=gone.get("reason_code", ""))
             for gone in stored.get("rejected") or []]
    rows = [row for row in rows if row]
    if not rows:
        return None
    return {"criteria": [{"id": c["id"], "text": c.get("text", ""), "kind": c.get("kind", "hard")} for c in criteria],
            "rows": rows}


def _row(results: list[Mapping[str, Any]] | None, criteria: list[Mapping[str, Any]], *, company: str, domain: str,
         lead_id: str = "", rejected: bool = False, reason_code: str = "") -> dict[str, Any] | None:
    held = {r.get("criterion_id"): r for r in results or []}
    cells = [None if (r := held.get(c["id"])) is None else
             {"verdict": r.get("verdict"), "reason": r.get("reason", ""), "evidence": r.get("evidence") or []}
             for c in criteria]
    if not any(cells):
        return None
    return {"company": company, "domain": domain, "lead_id": lead_id, "rejected": rejected,
            "reason_code": reason_code, "cells": cells}
