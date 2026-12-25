"""Which criteria do the work, and whether a confidence dial is right as often as it says (docs/adr/0028).

Per criterion: how many rejections it decided, how often a delivered lead left it undecidable, and how often a lead it
passed was later marked ``bad_fit``. Per confidence band: the observed rate with its interval. It reports and changes
nothing: loosening a criterion is the seller's decision, moving a threshold goes through the ratchet.

The output is counts and closed codes. A criterion's text is the seller's or a model's words and can name a company, so
a criterion is shown as its id, its family and a fingerprint of its wording (two runs that word ``C-q1`` differently are
two rows). Verdicts are counted over delivered leads only; for a rejected company, only the criterion that rejected
it is."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Mapping
from typing import Any

from ..calibration import INDICATIVE, brier, ece, reliability
from .scorecard import Labels, _dict, _dicts, _score_of
from .stats import wilson

_FAMILIES = (("C-geo", "geography"), ("C-sector", "sector"), ("C-size", "size"), ("C-q", "attribute"),
             ("C-d", "disqualifier"), ("C-p", "segment"))
_VERDICTS = ("pass", "fail", "undecidable")
_DIALS = {"company_fit": "company_fit", "person_identification": "person"}      # confidence key -> LeadMarks field


def _family(criterion_id: str) -> str:
    return next((family for prefix, family in _FAMILIES if criterion_id.startswith(prefix)), "other")


def _wording(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


def _safe_id(criterion_id: Any) -> str:
    """The engine's ids (``C-geo``, ``C-q1``); anything else in that column is not printed."""
    text = str(criterion_id)
    return text if len(text) <= 12 and text.startswith("C-") and text[2:].isalnum() else "other"


def _bands(pairs: list[tuple[float, bool]]) -> dict[str, Any]:
    bands = []
    for band in reliability(pairs):
        right = round(band.rate * band.n)
        low, high = wilson(right, band.n)
        bands.append({"from": band.lo, "to": band.hi, "n": band.n, "mean_score": round(band.mean_p, 4),
                      "observed_rate": round(band.rate, 4), "wilson_95": [round(low, 4), round(high, 4)],
                      "too_few": band.n < INDICATIVE})
    error, squared = ece(pairs), brier(pairs)
    return {"n": len(pairs), "too_few": len(pairs) < INDICATIVE, "ece": None if error is None else round(error, 4),
            "brier": None if squared is None else round(squared, 4), "bands": bands}


def report(runs: Iterable[Mapping[str, Any]], labels: Labels) -> dict[str, Any]:
    """Over ``{id, goal, result}`` runs, with the marks made on their own leads."""
    rows: dict[tuple[str, str], dict[str, Any]] = {}
    pairs: dict[str, list[tuple[float, bool]]] = {dial: [] for dial in _DIALS}
    reasons: dict[str, int] = {}
    counted = without_result = unattributed = 0

    def row(criterion_id: Any, text: str, kind: Any) -> dict[str, Any]:
        ident, wording = _safe_id(criterion_id), _wording(text)
        return rows.setdefault((ident, wording), {
            "criterion": ident, "family": _family(ident), "wording": wording,
            "kind": kind if kind in ("hard", "soft") else "other", "decided_rejections": 0, "assessed_on_delivered": 0,
            **{verdict: 0 for verdict in _VERDICTS}, "passed_and_marked": 0, "passed_then_bad_fit": 0})

    for run in runs:
        result = run.get("result")
        if not isinstance(result, Mapping):
            without_result += 1
            continue
        counted += 1
        goal = [c for c in _dicts(_dict(run.get("goal")).get("criteria")) if isinstance(c.get("text"), str)]
        goal.sort(key=lambda c: len(c["text"]), reverse=True)       # one wording can begin another
        for gone in _dicts(result.get("rejected")):
            code = str(gone.get("reason_code"))
            reasons[code] = reasons.get(code, 0) + 1
            if code != "failed_hard_criterion":
                continue
            decided = next((c for c in goal if c.get("id") == gone.get("criterion_id")), None) \
                if gone.get("criterion_id") else None
            if decided is None:
                # a result stored before rejections carried the id: ``qualify.assess_company`` words the reason
                # "<criterion> — <why>", so the criterion is read off its start
                reason = str(gone.get("reason"))
                decided = next((c for c in goal if reason.startswith(c["text"] + " — ")), None)
            if decided is None:
                unattributed += 1
            else:
                row(decided.get("id"), decided["text"], decided.get("kind"))["decided_rejections"] += 1
        for lead in _dicts(result.get("leads")):
            own = labels.leads.get((str(run.get("id")), str(lead.get("id"))))
            for criterion in _dicts(lead.get("criteria")):
                verdict = criterion.get("verdict")
                if verdict not in _VERDICTS:
                    continue
                entry = row(criterion.get("criterion_id"), str(criterion.get("text")), criterion.get("kind"))
                entry["assessed_on_delivered"] += 1
                entry[verdict] += 1
                if verdict == "pass" and own is not None and own.company_fit is not None:
                    entry["passed_and_marked"] += 1
                    entry["passed_then_bad_fit"] += not own.company_fit
            if own is None:
                continue
            for dial, held in _DIALS.items():
                verdict, score = getattr(own, held), _score_of(lead, dial)
                if verdict is not None and score is not None and (dial == "company_fit" or lead.get("person")):
                    pairs[dial].append((score, verdict))

    criteria = []
    for key in sorted(rows):
        entry = rows[key]
        assessed, marked = entry["assessed_on_delivered"], entry["passed_and_marked"]
        entry["undecidable_share"] = round(entry["undecidable"] / assessed, 4) if assessed else None
        entry["bad_fit_rate"] = round(entry["passed_then_bad_fit"] / marked, 4) if marked else None
        entry["bad_fit_wilson_95"] = ([round(x, 4) for x in wilson(entry["passed_then_bad_fit"], marked)]
                                      if marked else None)
        entry["too_few"] = marked < INDICATIVE
        criteria.append(entry)
    return {"kind": "criteria_report", "runs": counted, "runs_without_result": without_result,
            "rejections_by_reason": dict(sorted(reasons.items())), "rejections_not_attributed": unattributed,
            "criteria": criteria, "confidence": {dial: _bands(points) for dial, points in pairs.items()},
            "marked_leads_without_a_stored_result": labels.unplaced, "min_n": INDICATIVE,
            "note": "decided_rejections counts rejected companies; the verdict counts are over delivered leads only"}
