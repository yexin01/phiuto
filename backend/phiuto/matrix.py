"""What a run's stored verdicts add up to: which criterion turns companies away, every company's verdicts side by
side, and how much of the market an open register counted may match.

Pure functions over the leads and rejections a run keeps. No model is asked anything here, and nothing counted is a
score of a company. Only companies whose criteria were judged are counted: one left out as already known, merged as a
duplicate before it was read, or never read at all carries no verdict.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from .models import Criterion, CriterionResult, CriterionStep, Lead, MarketEstimate, Rejected
from .strategy import is_not_for_criterion

MIN_ASSESSED = 10               # fewer companies judged than this tell nothing about a share
_Z95 = 1.959963984540054


def fit_of(results: Sequence[CriterionResult]) -> str:
    """What a company that failed no hard criterion amounts to: ``"fit"``, ``"uncertain"``, or ``"undecidable"`` when
    fewer than half of its measured hard criteria passed. "Not for" lines are gates (a failed one rejects): passing
    them is no part of "enough criteria passed", but one that could not be tested keeps a company from a fit."""
    hard = [r for r in results if r.kind == "hard"]
    measured = [r for r in hard if not is_not_for_criterion(r.criterion_id)]
    passed = sum(1 for r in measured if r.verdict == "pass")
    return ("fit" if all(r.verdict == "pass" for r in hard)
            else "uncertain" if passed * 2 >= len(measured) else "undecidable")


def assessed_verdicts(leads: Iterable[Lead], rejected: Iterable[Rejected]) -> list[list[CriterionResult]]:
    """The verdicts of every company this run judged, one list per company."""
    return [lead.criteria for lead in leads if lead.criteria] + [r.criteria for r in rejected if r.criteria]


def criteria_funnel(criteria: Iterable[Criterion], leads: Iterable[Lead],
                    rejected: Iterable[Rejected]) -> list[CriterionStep]:
    """Per criterion of the goal, in the goal's order: how many assessed companies passed it, failed it and could not
    be tested against it. A "not for" gate is a criterion like any other, under its own text. A verdict counts under
    the line it was asked: ids are positions, and a goal compiled again (a continuation's) can put another line under
    one."""
    companies = [{r.text: r.verdict for r in results} for results in assessed_verdicts(leads, rejected)]
    if not companies:
        return []
    steps = []
    for c in criteria:
        verdicts = [company[c.text] for company in companies if c.text in company]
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


def wilson(passed: int, of: int) -> tuple[float, float]:
    """The 95 % Wilson score interval on a share: honest about a small sample, and never outside 0 to 1."""
    if of <= 0:
        return 0.0, 1.0
    share, z2 = passed / of, _Z95 * _Z95
    centre = share + z2 / (2 * of)
    half = _Z95 * math.sqrt(share * (1 - share) / of + z2 / (4 * of * of))
    return max(0.0, (centre - half) / (1 + z2 / of)), min(1.0, (centre + half) / (1 + z2 / of))


def _about(value: float, *, up: bool) -> int:
    """Two significant figures, rounded outward, so the figure never looks more exact than it is."""
    step = 10 ** max(0, len(str(int(value))) - 2)
    return (math.ceil(value / step) if up else math.floor(value / step)) * step


def market_estimate(register_count: int | None, leads: Iterable[Lead], rejected: Iterable[Rejected], *,
                    countries: Sequence[str] = (), uncovered: Sequence[str] = (),
                    narrowed: bool = False) -> MarketEstimate | None:
    """How many of the companies the open registers count may match: that count times the share of assessed companies
    that fit, as a range. None without a register count; a count with no range while fewer than
    :data:`MIN_ASSESSED` companies were judged. ``uncovered``: countries of the goal no register counted;
    ``narrowed``: Sweden's count was held to the postal towns of the seller's area."""
    if not register_count:
        return None
    judged = assessed_verdicts(leads, rejected)
    matched = sum(1 for results in judged
                  if not any(r.kind == "hard" and r.verdict == "fail" for r in results)
                  and fit_of(results) != "undecidable")
    found = MarketEstimate(register_count=register_count, countries=list(countries), assessed=len(judged),
                           matched=matched)
    where = f" ({', '.join(countries)})" if countries else ""
    counted = f"The open registers count {register_count} companies in the plan's industry classes and countries{where}"
    if len(judged) < MIN_ASSESSED:
        found.summary = (f"Too few to tell how many of them match: {len(judged)} companies were assessed and "
                         f"{MIN_ASSESSED} are needed. {counted}.")
        return found
    share_low, share_high = wilson(matched, len(judged))
    found.low = _about(share_low * register_count, up=False)
    found.high = min(register_count, _about(share_high * register_count, up=True))
    span = f"up to about {found.high}" if not found.low else f"about {found.low}–{found.high}"
    found.summary = (f"Estimate: {span} companies in this market may match. {counted}; {matched} of the "
                     f"{len(judged)} companies assessed fit the criteria, and the range is the 95 % interval on that "
                     "share.")
    found.caveat = ("This is an inference, not a count. The companies assessed are not a random sample of those the "
                    "registers list, so the share that fits among the rest may differ by more than the range shows.")
    if uncovered:
        found.caveat += f" Companies in {', '.join(uncovered)} are not in the register count."
    if narrowed:
        found.caveat += " The Swedish count holds only postal towns in your area."
    return found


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
    held = {r.get("text"): r for r in results or []}
    cells = [None if (r := held.get(c.get("text"))) is None else
             {"verdict": r.get("verdict"), "reason": r.get("reason", ""), "evidence": r.get("evidence") or []}
             for c in criteria]
    if not any(cells):
        return None
    return {"company": company, "domain": domain, "lead_id": lead_id, "rejected": rejected,
            "reason_code": reason_code, "cells": cells}
