"""What the waves already run say about the next one (``docs/PIPELINE-STEP-3-4-DISCOVER-SPINE.md`` D4, D10).

The engine used to buy four candidates for every lead still wanted, whatever the run's own pass rate was. These are the
small pieces of arithmetic that replace the constant with a measurement — pure, seeded where they must choose, and
bounded, so a run that has seen nothing behaves exactly as it did.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass


@dataclass
class YieldEstimator:
    """How many candidates a run needs per lead the goal counts, estimated from the companies it has finished.

    ``prior_rate`` is the share of candidates expected to count before any is seen (the engine passes ``1 /
    candidate_multiplier``, so the prior and the old constant agree by construction) and is worth ``prior_weight``
    observed companies: the estimate starts at the prior and moves to the run's own rate as evidence arrives."""

    prior_rate: float = 0.25
    prior_weight: int = 8
    seen: int = 0
    counted: int = 0
    learned: bool = False       # the prior came from earlier runs (history.py), so it speaks before this run has seen any

    def observe(self, counted: bool) -> None:
        """One company that was read ended — as a lead the goal counts or as anything else."""
        self.seen += 1
        self.counted += int(counted)

    @property
    def rate(self) -> float:
        prior = min(1.0, max(1e-6, self.prior_rate))
        return (self.counted + prior * self.prior_weight) / (self.seen + self.prior_weight)

    def multiplier(self, default: int, *, lo: int = 2, hi: int = 8) -> int:
        """Candidates to look for per lead still wanted: the configured ``default`` until something is seen (or a prior
        was learned), then ``ceil(1 / rate)`` held between ``lo`` and ``hi`` — so a run that passes nobody cannot ask for
        more than ``hi`` times what it needs, and one that passes everybody still looks for ``lo`` times."""
        if self.seen == 0 and not self.learned:
            return default
        return max(lo, min(hi, math.ceil(1.0 / self.rate)))


@dataclass
class SourceBandit:
    """Which search angle to spend the next paid search on, from what the earlier waves' angles yielded.

    The arms are the origins an angle's companies carry. An arm's worth is the posterior mean of its yield — the share of
    its assessed companies that counted — under a flat prior, so an arm nobody has tried is worth one half, no worse and
    no better than a coin: it is tried. Angles are ordered by their arm's worth, best first; with probability ``floor`` one
    angle from further down is moved to the front, so an arm that started badly is not written off on thin evidence.
    The generator is the caller's, seeded from the run: the same run asks the same questions in the same order."""

    rng: random.Random
    floor: float = 0.2

    @staticmethod
    def worth(assessed: float, counted: float) -> float:
        return (counted + 1) / (assessed + 2)

    def rank(self, angles: Sequence[str], origin_of: Callable[[str], str],
             assessed: Mapping[str, float], counted: Mapping[str, float]) -> list[str]:
        """``angles`` best first. Nothing is dropped or added; with no history the order is the one given."""
        if len(angles) < 2 or not assessed:
            return list(angles)
        ordered = sorted(angles, key=lambda a: -self.worth(assessed.get(origin_of(a), 0), counted.get(origin_of(a), 0)))
        if self.floor > 0 and len(ordered) > 1 and self.rng.random() < self.floor:
            promoted = ordered.pop(self.rng.randrange(1, len(ordered)))
            ordered.insert(0, promoted)
        return ordered
