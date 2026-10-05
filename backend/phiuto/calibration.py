"""Is a score what it says it is? (``docs/PIPELINE-STEP-5-6-7`` V2.) Pure arithmetic over ``(score, label)`` pairs.

A company-fit of 0.8 should be right about four times in five. This module measures how far a dial is from that —
reliability bins, Brier score, expected calibration error — and prints what a recalibrated score would look like (Platt
scaling, isotonic regression). It MEASURES and never changes a live score: nothing at runtime imports it. Every statistic
that needs both labels present is ``None`` rather than NaN when only one is.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

INDICATIVE = 30      # below this the report says "not enough"
FIT_MIN = 200        # a fitted curve is printed only from here


def _clean(pairs: Iterable[tuple[float, bool]]) -> list[tuple[float, bool]]:
    """Scores clamped into [0, 1]; a pair whose score is not a finite number is dropped."""
    out: list[tuple[float, bool]] = []
    for score, label in pairs:
        try:
            value = float(score)
        except (TypeError, ValueError):
            continue
        if math.isfinite(value):
            out.append((min(1.0, max(0.0, value)), bool(label)))
    return out


@dataclass(frozen=True)
class Bin:
    lo: float
    hi: float
    n: int
    mean_p: float
    rate: float


def reliability(pairs: Iterable[tuple[float, bool]], bins: int = 5) -> list[Bin]:
    """Equal-width bins over [0, 1]; empty bins are left out. The top bin includes 1.0."""
    bins = max(1, bins)
    buckets: list[list[tuple[float, bool]]] = [[] for _ in range(bins)]
    for score, label in _clean(pairs):
        buckets[min(bins - 1, int(score * bins))].append((score, label))
    out = []
    for i, items in enumerate(buckets):
        if items:
            out.append(Bin(i / bins, (i + 1) / bins, len(items), sum(s for s, _ in items) / len(items),
                           sum(1 for _, y in items if y) / len(items)))
    return out


def brier(pairs: Iterable[tuple[float, bool]]) -> float | None:
    data = _clean(pairs)
    return sum((s - (1.0 if y else 0.0)) ** 2 for s, y in data) / len(data) if data else None


def ece(pairs: Iterable[tuple[float, bool]], bins: int = 5) -> float | None:
    """Expected calibration error: the bins' |rate − mean score|, weighted by how many leads each holds."""
    data = _clean(pairs)
    if not data:
        return None
    return sum(b.n * abs(b.rate - b.mean_p) for b in reliability(data, bins)) / len(data)


def isotonic_fit(pairs: Iterable[tuple[float, bool]]) -> list[tuple[float, float]]:
    """Pool-adjacent-violators: ``(score, calibrated)`` knots, calibrated non-decreasing in score."""
    data = sorted(_clean(pairs))
    blocks: list[list[float]] = []      # [sum of labels, count, last score]
    for score, label in data:
        blocks.append([1.0 if label else 0.0, 1.0, score])
        while len(blocks) > 1 and blocks[-2][0] / blocks[-2][1] > blocks[-1][0] / blocks[-1][1]:
            top = blocks.pop()
            blocks[-1][0] += top[0]
            blocks[-1][1] += top[1]
            blocks[-1][2] = top[2]
    return [(b[2], b[0] / b[1]) for b in blocks]


def platt_fit(pairs: Iterable[tuple[float, bool]], *, iterations: int = 50, ridge: float = 1e-3) -> tuple[float, float] | None:
    """``(a, b)`` of ``p = 1 / (1 + exp(-(a·score + b)))``, by regularised Newton steps. ``None`` with one label only."""
    data = _clean(pairs)
    positives = sum(1 for _, y in data if y)
    if not data or positives in (0, len(data)):
        return None
    a, b = 1.0, 0.0
    for _ in range(iterations):
        ga = gb = haa = hab = hbb = 0.0
        for s, y in data:
            z = max(-30.0, min(30.0, a * s + b))
            p = 1 / (1 + math.exp(-z))
            w = p * (1 - p)
            ga += (p - (1.0 if y else 0.0)) * s
            gb += p - (1.0 if y else 0.0)
            haa += w * s * s
            hab += w * s
            hbb += w
        ga += ridge * a
        haa += ridge
        hbb += ridge
        det = haa * hbb - hab * hab
        if abs(det) < 1e-12:
            break
        da, db = (hbb * ga - hab * gb) / det, (haa * gb - hab * ga) / det
        a, b = a - da, b - db
        if abs(da) + abs(db) < 1e-9:
            break
    return (a, b) if math.isfinite(a) and math.isfinite(b) else None


@dataclass(frozen=True)
class CalibrationReport:
    dial: str
    n: int
    positives: int
    brier: float | None
    ece: float | None
    bins: list[Bin] = field(default_factory=list)
    enough: bool = False
    platt: tuple[float, float] | None = None
    isotonic: list[tuple[float, float]] = field(default_factory=list)
    note: str = ""


def report(pairs: Sequence[tuple[float, bool]], dial: str, bins: int = 5) -> CalibrationReport:
    data = _clean(pairs)
    n, positives = len(data), sum(1 for _, y in data if y)
    if n < INDICATIVE:
        return CalibrationReport(dial, n, positives, brier(data), ece(data, bins), reliability(data, bins), False,
                                 note=f"not enough outcomes ({n}); at least {INDICATIVE} are needed for an indication")
    fit = n >= FIT_MIN
    note = ("indicative only" if not fit else "") + ("; one label only, no fit is possible" if positives in (0, n) else "")
    return CalibrationReport(dial, n, positives, brier(data), ece(data, bins), reliability(data, bins), True,
                             platt_fit(data) if fit else None, isotonic_fit(data) if fit else [], note.strip("; "))
