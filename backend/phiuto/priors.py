"""What is known about a candidate before it is read: how likely it is to fit (``docs/PIPELINE-STEP-3-4`` D3), and how
much it deserves a place in the expensive stage (D2). Pure functions of numbers and labels — no I/O, no clock, no
model — so the order they produce can be tested and tuned without running anything.

Only ORDER comes out of here. Nothing in this module filters a candidate, and a value it cannot read ranks as the
middle (0.5): a mistake in a heuristic costs a worse order, never a lost company.
"""

from __future__ import annotations

import math
from collections.abc import Mapping

from .models import Company

NEUTRAL = 0.5
# what a candidate's origin says about whether it is a real company, before any page is read
_ORIGIN_PRIOR = {"seller_list": 1.0, "register": 0.9}

_FIT_WEIGHT = {"fit": 1.0, "uncertain": 0.6}
_NO_OWNER = 0.5          # a company with nobody named cannot raise the goal's count in a run that names people
_NO_ROUTE = 0.8          # a named owner nobody can be reached through is a weaker lead (it ranks lower at delivery)


def clamp01(value: float) -> float:
    """``value`` in [0, 1]; NaN and the infinities rank as the middle."""
    if not isinstance(value, (int, float)) or math.isnan(value) or math.isinf(value):
        return NEUTRAL
    return min(1.0, max(0.0, float(value)))


def prior_of(company: Company) -> float:
    """The candidate's prior as discovery recorded it, else what its origin alone says."""
    recorded = getattr(company, "_prior", None)
    if recorded is not None and recorded != NEUTRAL:
        return clamp01(recorded)
    return _ORIGIN_PRIOR.get(company.origin, NEUTRAL)


def consensus_prior(score: float, batches: int, k: int) -> float:
    """A candidate's prior from reciprocal-rank fusion (``seed.consensus``): 0.5 for no information, up to 1.0 for
    one every search ranked first. ``score`` is its fused score; the best possible is ``batches / (k + 1)``."""
    best = batches / (k + 1)
    if best <= 0:
        return NEUTRAL
    return clamp01(NEUTRAL + NEUTRAL * min(1.0, max(0.0, score) / best))


def queue_key(company: Company, origin_priority: Mapping[str, int]) -> tuple[int, float]:
    """Sort key of the wave's queue: where it came from first (as ever), then the likelier fit first."""
    return origin_priority[company.origin], -prior_of(company)


# a company at least this deserving of the expensive stage never waits for stronger ones: a fit with a named owner and a
# published route clears it at any prior from neutral up; a fit with an owner and no route does not
STRONG = 0.7


def deep_priority(fit: str, owner_found: bool, prior: float, *, people: bool, has_route: bool = False) -> float:
    """How much a company that has been read deserves the expensive stage, in [0, 1]. A clearer fit, a named owner with
    a way to reach them (in a run that names people) and a higher prior all raise it. Ties are the caller's: the gate
    keeps arrival order."""
    if not people:
        person = 1.0
    elif owner_found:
        person = 1.0 if has_route else _NO_ROUTE
    else:
        person = _NO_OWNER
    return clamp01(_FIT_WEIGHT.get(fit, 0.3) * person * (0.5 + 0.5 * clamp01(prior)))
