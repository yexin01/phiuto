"""The decision between two waves of a run, as one pure function (``docs/PIPELINE-STEP-5-6-7`` E1–E3).

After every wave the engine knows a handful of numbers — how many leads count, how many companies fit, what was spent,
how much clock is left. What to do next used to be an ``if``-chain inside ``Engine._execute``, which could not be tested
without running an engine and which nothing could extend without editing it. Here the numbers are an immutable
:class:`WaveSnapshot`, the policy is a :class:`Policy`, and :func:`evaluate` returns a :class:`Decision`: stop (and with
which of the closed set of termination codes) or go on, and — when asked — a diagnosis of what the wave got wrong.

Nothing in this module does I/O, reads a clock or knows an engine. With :meth:`Policy.legacy` it reproduces the old chain
exactly (``tests/test_evaluator.py`` holds the old chain as an oracle and compares the two on twenty thousand random
snapshots). Every rule added on top only ever ADDS a stop: a run the old chain would end is ended, and a run whose goal is
met ends as ``goal_satisfied`` first.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

# the closed set of termination codes this module may return (``models.Termination``); no new code is ever added here
GOAL = "goal_satisfied"
CLOCK = "wall_clock_ceiling"
BUDGET = "budget_ceiling"
DIMINISHING = "diminishing_returns"
UNATTAINABLE = "unattainable_within_constraints"


@dataclass(frozen=True)
class WaveSnapshot:
    """What the run knows when a wave has ended. Counts only — never a name, a page or a quote."""

    wave: int                       # the wave that just ended, from 1
    max_waves: int
    n: int                          # leads asked for
    counted: int                    # leads the goal counts, now
    counted_before: int = 0         # …and when this wave began
    fit_count: int = 0              # companies that passed the criteria, now
    fit_before: int = 0             # …and when this wave began
    assessed: int = 0
    candidates_new: int = 0         # candidates this wave brought
    blind: bool = False             # every search of this wave failed: what it added says nothing about the market
    time_hit: bool = False
    out_of_time: bool = False
    budget_hit: bool = False
    meter_exhausted: bool = False
    spent_eur: float = 0.0          # the run's own spend (see ``Policy.pre_plan_eur``)
    budget_eur: float = 0.0
    elapsed_s: float = 0.0
    max_s: float = 0.0
    named: int = 0
    named_before: int = 0
    routes: int = 0                 # counted leads with a published way to reach them
    first_gain: int = 0             # leads the FIRST wave counted (0 until wave 1 has ended)
    rejections: tuple[tuple[str, int], ...] = ()    # (bucket, count) of this wave's rejections (``replan.bucket_counts``)


@dataclass(frozen=True)
class Policy:
    """How a run decides. The default is the old chain and nothing more."""

    early_stop: bool = False        # the cost-aware rules (E2) apply to this run
    omega: float = 0.25             # stop when a wave's gain is at most omega × the first wave's
    diagnose: bool = False          # compute a diagnosis (E3)
    people: bool = True
    prior_cpl_eur: float = 0.0      # the plan's estimate of € per counted lead, before the run has its own
    reserve_eur: float = 0.0        # what the delivery stage will spend (the approach drafts), kept out of the search
    pre_plan_eur: float = 0.0       # spend that happened before the plan existed (the seller's site, the playbook)

    @classmethod
    def legacy(cls) -> "Policy":
        return cls()


@dataclass(frozen=True)
class Deficit:
    kind: str
    magnitude: float = 0.0


@dataclass(frozen=True)
class Decision:
    stop: bool
    termination: str | None = None
    note: str = ""                  # why, for the operator's ledger: an enum-like word, never text from a page
    diagnosis: tuple[Deficit, ...] = field(default=())


def _finite(value: float) -> float:
    return value if isinstance(value, (int, float)) and math.isfinite(value) else 0.0


def evaluate(s: WaveSnapshot, policy: Policy | None = None) -> Decision:
    """Stop or go on, in the order the engine has always used: the goal first, then the clock, then the money, then a wave
    that added no fitting company, then the last wave there is. With the cost-aware rules on, two more stops sit between
    the money and the old diminishing-returns test."""
    policy = policy or Policy.legacy()
    diagnosis = diagnose(s, policy) if policy.diagnose else ()

    def stop(termination: str, note: str = "") -> Decision:
        return Decision(True, termination, note, diagnosis)

    if s.counted >= s.n:
        return stop(GOAL)
    if s.time_hit or s.out_of_time:
        return stop(CLOCK)
    if s.budget_hit or s.meter_exhausted:
        return stop(BUDGET)
    if policy.early_stop and s.wave >= 2:
        if _unreachable_on_budget(s, policy):
            return stop(BUDGET, "projected")
        if _marginal(s, policy) and not s.blind:
            return stop(DIMINISHING, "marginal")
    if s.wave > 1 and s.fit_count == s.fit_before and not s.blind:
        return stop(DIMINISHING)
    if s.wave >= s.max_waves:
        return stop(UNATTAINABLE)
    return Decision(False, None, "", diagnosis)


# ── E2: the cost-aware rules (only ever added stops) ─────────────────────────────────────────────────────────────────

_SAFETY = 1.25          # the projection must clear the money left by this margin before a run is ended for it
_PRIOR_WEIGHT = 2       # the plan's estimate is worth this many counted leads of the run's own evidence


def cost_per_lead(s: WaveSnapshot, policy: Policy) -> float:
    """€ per counted lead in this run: what the search spent (without what happened before the plan), shrunk toward the
    plan's own estimate until the run has evidence of its own."""
    spent = max(0.0, _finite(s.spent_eur) - max(0.0, _finite(policy.pre_plan_eur)))
    return (spent + max(0.0, _finite(policy.prior_cpl_eur)) * _PRIOR_WEIGHT) / (max(0, s.counted) + _PRIOR_WEIGHT)


def _unreachable_on_budget(s: WaveSnapshot, policy: Policy) -> bool:
    """The leads still wanted would cost more than the money that is left once delivery has its share."""
    left = _finite(s.budget_eur) - _finite(s.spent_eur) - max(0.0, _finite(policy.reserve_eur))
    need = max(0, s.n - s.counted)
    return need * cost_per_lead(s, policy) * _SAFETY > left


def _marginal(s: WaveSnapshot, policy: Policy) -> bool:
    """This wave counted at most omega times what the first wave did — and the first wave counted something."""
    omega = min(0.99, max(0.01, _finite(policy.omega) or 0.25))
    gain = s.counted - s.counted_before
    return s.first_gain > 0 and gain <= omega * s.first_gain


# ── E3: what the wave got wrong, as a closed set ─────────────────────────────────────────────────────────────────────

# thresholds, named and in one place; each is "at least this many AND at least this share of the wave's rejections"
_MIN_COUNT, _MIN_SHARE = 3, 0.25
_STRICT_COUNT, _STRICT_SHARE = 5, 0.5
_KINDS = ("short_of_candidates", "wrong_geography", "directories_dominate", "criteria_too_strict", "fit_but_no_owner",
          "all_unreachable")


def diagnose(s: WaveSnapshot, policy: Policy | None = None) -> tuple[Deficit, ...]:
    """The deficits of the wave that just ended, in the fixed order of ``_KINDS`` (a pure function of the snapshot)."""
    policy = policy or Policy.legacy()
    buckets = dict(s.rejections)
    total = sum(max(0, n) for n in buckets.values())
    found: list[Deficit] = []

    def share(bucket: str) -> float:
        return buckets.get(bucket, 0) / total if total else 0.0

    if s.candidates_new < max(3, s.n // 2):
        found.append(Deficit("short_of_candidates", 1.0 - min(1.0, s.candidates_new / max(3, s.n // 2))))
    if buckets.get("geography", 0) >= _MIN_COUNT and share("geography") >= _MIN_SHARE:
        found.append(Deficit("wrong_geography", share("geography")))
    if buckets.get("directory", 0) >= _MIN_COUNT and share("directory") >= _MIN_SHARE:
        found.append(Deficit("directories_dominate", share("directory")))
    failed = sum(buckets.get(b, 0) for b in ("geography", "not_for", "sector"))
    if failed >= _STRICT_COUNT and total and failed / total >= _STRICT_SHARE:
        found.append(Deficit("criteria_too_strict", failed / total))
    fits = s.fit_count - s.fit_before
    if policy.people and fits >= 3 and (s.named - s.named_before) / fits < 0.5:
        found.append(Deficit("fit_but_no_owner", 1.0 - (s.named - s.named_before) / fits))
    if s.counted >= 3 and s.routes == 0 and policy.people:
        found.append(Deficit("all_unreachable", 1.0))
    order = {kind: i for i, kind in enumerate(_KINDS)}
    return tuple(sorted(found, key=lambda d: (order[d.kind], -d.magnitude)))
