"""What Jev answered, per seam and per model version that answered (docs/adr/0018, 0028): the figures its thresholds are
calibrated against, read from the ``system_one.decision`` events before the retention sweep takes them.

Verdicts and confidences only. An event's target is a company's domain or a mandate's name and is never read."""

from __future__ import annotations

import re
import statistics
from collections.abc import Iterable, Mapping
from typing import Any

# a verdict as a shape: its digits folded, so "score 0.53" and "3 of 5 ranked" count together
_NUMBER = re.compile(r"\d+(?:\.\d+)?")
_CLOSED = re.compile(r"[A-Za-z_#=|,. %-]{1,40}")
# seams whose verdict is words a model wrote (the chosen buying function), not one of a fixed set
_FREE_TEXT = frozenset({"people.role_choice"})
_BINS = 5


def _bucket(seam: str, verdict: Any) -> str:
    text = str(verdict).strip()
    if seam in _FREE_TEXT:
        return text if text == "other" else "chosen"
    text = _NUMBER.sub("#", text)
    return text if _CLOSED.fullmatch(text) else "unreadable"


def _code(value: Any, fallback: str) -> str:
    text = str(value or "")
    return text if re.fullmatch(r"[A-Za-z0-9_.:/-]{1,60}", text) else fallback


def report(decisions: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    cells: dict[tuple[str, str], dict[str, Any]] = {}
    total = 0
    for data in decisions:
        total += 1
        seam, model = _code(data.get("seam"), "unknown"), _code(data.get("model"), "not recorded")
        cell = cells.setdefault((seam, model), {"n": 0, "verdicts": {}, "confidences": []})
        cell["n"] += 1
        bucket = _bucket(seam, data.get("verdict"))
        cell["verdicts"][bucket] = cell["verdicts"].get(bucket, 0) + 1
        confidence = data.get("confidence")
        if isinstance(confidence, (int, float)) and not isinstance(confidence, bool) and 0 <= confidence <= 1:
            cell["confidences"].append(float(confidence))
    seams = []
    for (seam, model), cell in sorted(cells.items()):
        found = cell["confidences"]
        bins = [0] * _BINS
        for value in found:
            bins[min(_BINS - 1, int(value * _BINS))] += 1
        seams.append({
            "seam": seam, "model": model, "n": cell["n"],
            "verdicts": {name: {"n": n, "share": round(n / cell["n"], 4)}
                         for name, n in sorted(cell["verdicts"].items(), key=lambda kv: (-kv[1], kv[0]))},
            "confidence": {"n": len(found), "mean": round(statistics.fmean(found), 4) if found else None,
                           "bins_of_a_fifth": bins}})
    return {"kind": "jev_report", "decisions": total, "seams": seams}
