"""The arithmetic of a quality claim, in stdlib only (spec 2026-09-24 §7).

Every accuracy figure Phiuto states carries its n and an interval: 25 correct out of 25 proves only
that the true rate is probably above 86.7 %, and a bare "100 %" would say far more than the sample
does. Wilson for everyday reporting and Clopper–Pearson where a conservative bound is wanted (Brown,
Cai & DasGupta 2001 — the Wald interval's coverage is erratic at these sample sizes). Kappa for two
annotators agreeing. Prediction-powered inference (Angelopoulos et al. 2023) to combine a small
human-labelled sample with many judge labels without inheriting the judge's bias. McNemar's exact
test to decide whether a cheaper configuration got worse on the same items. Newcombe's interval for the
difference of two rates and Welch's for the difference of two means, which is what the ratchet asks before
it calls a change an improvement."""

from __future__ import annotations

import math
from collections.abc import Sequence

Z95 = 1.959963984540054


def wilson(k: int, n: int, z: float = Z95) -> tuple[float, float]:
    """The Wilson score interval for k successes in n trials."""
    if n <= 0:
        raise ValueError("an interval needs at least one trial")
    if not 0 <= k <= n:
        raise ValueError("k must be between 0 and n")
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    # at the edges the bound is exact, not 0.9999999999999999 from rounding
    return (0.0 if k == 0 else max(0.0, centre - half)), (1.0 if k == n else min(1.0, centre + half))


def _binom_cdf(k: int, n: int, p: float) -> float:
    """P(X ≤ k) for X ~ Binomial(n, p), summed in log space so large n does not overflow."""
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    if p <= 0.0:
        return 1.0
    if p >= 1.0:
        return 0.0
    logs = [math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * math.log(p)
            + (n - i) * math.log1p(-p) for i in range(k + 1)]
    top = max(logs)
    return min(1.0, math.exp(top) * sum(math.exp(v - top) for v in logs))


def _solve(f, lo: float = 0.0, hi: float = 1.0) -> float:
    """The root of a decreasing f on [lo, hi], by bisection (f(lo) ≥ 0 ≥ f(hi))."""
    for _ in range(100):
        mid = (lo + hi) / 2
        if f(mid) > 0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def clopper_pearson(k: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    """The exact (conservative) binomial interval."""
    if n <= 0 or not 0 <= k <= n:
        raise ValueError("need 0 ≤ k ≤ n and n ≥ 1")
    # lower: the p at which seeing k or more is exactly alpha/2 likely; upper: k or fewer
    lower = 0.0 if k == 0 else _solve(lambda p: alpha / 2 - (1 - _binom_cdf(k - 1, n, p)))
    upper = 1.0 if k == n else _solve(lambda p: _binom_cdf(k, n, p) - alpha / 2)
    return lower, upper


def n_required(p: float, margin: float, z: float = Z95) -> int:
    """How many audited items give a ±margin interval at an expected rate p (normal approximation)."""
    if not 0 < margin < 1:
        raise ValueError("margin must be between 0 and 1")
    return math.ceil(z * z * p * (1 - p) / (margin * margin))


def cohen_kappa(a: Sequence[object], b: Sequence[object]) -> float:
    """Agreement between two annotators beyond what chance would give. 1 = perfect, 0 = chance."""
    if len(a) != len(b) or not a:
        raise ValueError("two equally long, non-empty label lists are needed")
    n = len(a)
    observed = sum(x == y for x, y in zip(a, b)) / n
    labels = set(a) | set(b)
    expected = sum((list(a).count(c) / n) * (list(b).count(c) / n) for c in labels)
    if expected >= 1.0:
        return 1.0
    return (observed - expected) / (1 - expected)


def ppi_mean(human: Sequence[float], judge_on_human: Sequence[float], judge_on_rest: Sequence[float],
             z: float = Z95) -> tuple[float, float, float]:
    """A mean (e.g. precision) from a few human labels plus many judge labels, corrected for the
    judge's bias: the judge's mean on the unlabelled items, plus the average human-minus-judge gap on
    the labelled ones. Returns (estimate, low, high). The human sample must be a random draw from the
    same items the judge labelled — that is what makes the correction valid."""
    n, big = len(human), len(judge_on_rest)
    if n != len(judge_on_human) or n < 2 or big < 2:
        raise ValueError("need at least 2 human-labelled and 2 judge-only items, paired on the labelled ones")
    rectifier = [h - j for h, j in zip(human, judge_on_human)]
    mean_rest = sum(judge_on_rest) / big
    mean_rect = sum(rectifier) / n
    var_rest = sum((x - mean_rest) ** 2 for x in judge_on_rest) / (big - 1)
    var_rect = sum((x - mean_rect) ** 2 for x in rectifier) / (n - 1)
    estimate = mean_rest + mean_rect
    half = z * math.sqrt(var_rest / big + var_rect / n)
    return estimate, estimate - half, estimate + half


def newcombe(k1: int, n1: int, k2: int, n2: int, z: float = Z95) -> tuple[float, float]:
    """The interval for ``p2 - p1`` of two independent proportions, built from their Wilson intervals (Newcombe 1998,
    method 10). It holds up at the small counts this project has, where the Wald interval of a difference collapses to
    a point at 0 of n or n of n."""
    l1, u1 = wilson(k1, n1, z)          # refuses n of 0 and k outside 0..n
    l2, u2 = wilson(k2, n2, z)
    p1, p2 = k1 / n1, k2 / n2
    diff = p2 - p1
    return (diff - math.sqrt((p2 - l2) ** 2 + (u1 - p1) ** 2), diff + math.sqrt((u2 - p2) ** 2 + (p1 - l1) ** 2))


# Student's t, two-sided 95 %, for 1 to 30 degrees of freedom. Above 30 the last value is used: a hair wider than the
# normal 1.96, which errs towards "too close to call".
_T95 = (12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228, 2.201, 2.179, 2.160, 2.145, 2.131,
        2.120, 2.110, 2.101, 2.093, 2.086, 2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042)


def welch(mean1: float, sd1: float, n1: int, mean2: float, sd2: float, n2: int) -> tuple[float, float]:
    """The 95 % interval for ``mean2 - mean1`` of two samples with their own spreads (Welch), taking the smaller
    sample's degrees of freedom, which is the conservative choice."""
    if n1 < 2 or n2 < 2:
        raise ValueError("a spread needs at least two values on each side")
    half = _T95[min(min(n1, n2) - 1, len(_T95)) - 1] * math.sqrt(sd1 ** 2 / n1 + sd2 ** 2 / n2)
    return (mean2 - mean1 - half, mean2 - mean1 + half)


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p-value. ``b`` = items the baseline got right and the candidate got
    wrong; ``c`` = the reverse. Only the discordant items say anything about a difference."""
    if b < 0 or c < 0:
        raise ValueError("counts cannot be negative")
    m = b + c
    if m == 0:
        return 1.0
    tail = sum(math.comb(m, i) for i in range(min(b, c) + 1)) / 2 ** m
    return min(1.0, 2 * tail)
