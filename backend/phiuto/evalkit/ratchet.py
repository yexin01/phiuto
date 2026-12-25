"""The gate a changed behaviour passes before it becomes a default (docs/adr/0028).

A new prompt, rule, ordering or threshold is judged on two scorecards, ``before`` and ``after``. It passes only if no
gated number got worse by more than its tolerance AND at least one got better by more than sampling noise explains:
paired cases by McNemar's exact test, two rates by Newcombe's interval, two per-run means by Welch's. Where a required
number rests on too few cases the answer is "too few to tell", which is never a pass.

Paired cases count net: ten that broke beside ten that were fixed is no loss, so a pass does not say that no tested case
got worse (the gate's detail counts both). A case one card never judged, because its runs turned the company away as
known or excluded, is not compared at all.

Two cards built with different marks are not compared on anything that rests on a mark (the paired cases, precision,
the bad-fit and wrong-person shares, calibration): a company marked since the first card would read as one the newer run
won. Cost, time, yield and grounding are judged as usual and can still block; the answer is otherwise "cannot tell".

The verdict also names the stage the change may move to: ``shadow`` (computed and logged beside the current behaviour,
which is what is shown), then ``canary`` (the operator's own workspace), then ``default``, one step at a time. Nothing
in the runtime reads a verdict: a person moves the change.

Pure and deterministic: dictionaries in, a verdict out."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import asdict, dataclass, fields
from typing import Any

from .stats import mcnemar_exact, newcombe, welch

ALPHA = 0.05          # a paired improvement below this two-sided McNemar p-value is not chance
MIN_SAMPLE = 30       # labelled cases, delivered leads or claims a rate needs before it says anything
MIN_RUNS = 5          # runs a per-run mean needs: cost and time vary widely from one run to the next
# where a change stands now -> where it may move on a pass; "default" is the end of the road
STAGES = ("off", "shadow", "canary", "default")
EXIT_CODES = {"pass": 0, "regressed": 1, "no_improvement": 3, "too_few_to_tell": 3}   # 2 is argparse's usage error
FROM_MARKS = ("precision_at_", "bad_fit_share", "wrong_person_share", "ece_", "brier_")     # metrics that rest on marks


@dataclass(frozen=True)
class Gate:
    direction: str                  # "higher" or "lower": which way is better
    tolerance: float = 0.0          # how much worse still counts as unchanged (absolute, or a share of ``before``)
    relative: bool = False
    min_n: int = MIN_SAMPLE         # below this on either side the gate cannot call anything an improvement
    paired: bool = False            # the gate's name is a family of cases (``scorecard["cases"]``), not a metric
    absent_wrong: bool = False      # paired: a case only one side has counts as wrong on the other side
    required: bool = True           # a required gate that cannot be judged stops a pass


# What a change is held to unless the operator passes gates of their own. Required gates are the ones whose silence
# would hide a worse product: recall and precision on what the seller labelled, grounding, signals, yield, cost, time.
# The optional ones are judged whenever there is enough data, and block on a regression like any other.
DEFAULT_GATES: Mapping[str, Gate] = {
    "good_delivered": Gate("higher", paired=True, absent_wrong=True),
    "bad_kept_out": Gate("higher", paired=True, required=False),
    "precision_at_10": Gate("higher", 0.02),
    "bad_fit_share": Gate("lower", 0.02),
    "wrong_person_share": Gate("lower", 0.02, required=False),       # a public scout names nobody
    "stated_claim_share": Gate("higher", 0.02, min_n=50),            # claims of one lead move together
    "verified_dated_signal_share": Gate("higher", 0.05),
    "leads_per_run": Gate("higher", 0.10, relative=True, min_n=MIN_RUNS),
    "cost_per_run_eur": Gate("lower", 0.05, relative=True, min_n=MIN_RUNS),
    "minutes_per_run": Gate("lower", 0.10, relative=True, min_n=MIN_RUNS),
    "cost_per_qualifying_eur": Gate("lower", 0.05, relative=True, required=False),
    "ece_company_fit": Gate("lower", 0.02, required=False),
    "ece_person_identification": Gate("lower", 0.02, required=False),
}


def parse_gate(name: str, data: Gate | Mapping[str, Any]) -> Gate:
    """A gate from a ``--gates`` file. A misspelt key is refused: a silently ignored ``tolerence`` would be a gate
    nobody asked for."""
    if isinstance(data, Gate):
        return data
    if not isinstance(data, Mapping):
        raise ValueError(f"gate {name!r} is not an object")
    known = {f.name for f in fields(Gate)}
    if unknown := sorted(set(data) - known):
        raise ValueError(f"gate {name!r} has unknown keys {unknown}; it takes {sorted(known)}")
    if data.get("direction") not in ("higher", "lower"):
        raise ValueError(f"gate {name!r}: direction is 'higher' or 'lower'")
    tolerance, min_n = data.get("tolerance", 0.0), data.get("min_n", MIN_SAMPLE)
    if not _number(tolerance) or tolerance < 0:
        raise ValueError(f"gate {name!r}: tolerance is a number, 0 or more")
    if not isinstance(min_n, int) or isinstance(min_n, bool) or min_n < 1:
        raise ValueError(f"gate {name!r}: min_n is a whole number, 1 or more")
    if any(not isinstance(data.get(key, False), bool) for key in ("relative", "paired", "absent_wrong", "required")):
        raise ValueError(f"gate {name!r}: relative, paired, absent_wrong and required are true or false")
    return Gate(**dict(data))


@dataclass(frozen=True)
class GateResult:
    gate: str
    status: str                     # improved | held | regressed | too_few | missing
    required: bool
    before: float | None = None
    after: float | None = None
    n_before: int = 0               # what the judgement rests on: cases, leads, labelled leads or runs
    n_after: int = 0
    p_value: float | None = None                        # paired gates: McNemar
    difference_95: tuple[float, float] | None = None    # rates and means: the interval of after - before
    detail: str = ""


@dataclass(frozen=True)
class Verdict:
    outcome: str                    # pass | regressed | too_few_to_tell | no_improvement
    from_stage: str
    stage: str                      # where the change may be now
    gates: tuple[GateResult, ...]
    note: str = ""                  # why something was not compared at all

    @property
    def passed(self) -> bool:
        return self.outcome == "pass"

    def as_dict(self) -> dict[str, Any]:
        return {"outcome": self.outcome, "passed": self.passed, "from_stage": self.from_stage, "stage": self.stage,
                "note": self.note, "gates": [asdict(result) for result in self.gates]}


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _count(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _metric(card: Mapping[str, Any], name: str) -> Mapping[str, Any] | None:
    metrics = card.get("metrics")
    found = metrics.get(name) if isinstance(metrics, Mapping) else None
    return found if isinstance(found, Mapping) and _number(found.get("value")) else None


def _sample(metric: Mapping[str, Any]) -> int:
    """How much a metric rests on: ``support`` where only part of the denominator carries information (the share of
    delivered leads marked bad is only as good as the number of them anybody marked), else its ``n``."""
    support = _count(metric.get("support"))
    return support if support is not None else _count(metric.get("n")) or 0


def _judged(metric: Mapping[str, Any]) -> float:
    """The number compared. A rate with a ``support`` is compared among the cases something is known about, not over its
    whole denominator: a run whose leads nobody has marked yet would otherwise look cleaner than one that was reviewed."""
    k, support = _count(metric.get("k")), _count(metric.get("support"))
    if metric.get("kind") == "rate" and support and k is not None and k <= support:
        return k / support
    return float(metric["value"])


def _difference(before: Mapping[str, Any], after: Mapping[str, Any]) -> tuple[float, float] | None:
    """The 95 % interval of ``after - before``, or None where the two numbers carry no measure of their own noise (a
    ratio, a calibration error, a median): such a number can block a change and can never carry it."""
    kind = before.get("kind")
    if kind != after.get("kind"):
        return None
    if kind == "rate":
        k1, k2, n1, n2 = _count(before.get("k")), _count(after.get("k")), _sample(before), _sample(after)
        if k1 is None or k2 is None or not (n1 and n2) or k1 > n1 or k2 > n2:
            return None
        return newcombe(k1, n1, k2, n2)
    if kind == "mean":
        n1, n2, sd1, sd2 = _sample(before), _sample(after), before.get("sd"), after.get("sd")
        if n1 < 2 or n2 < 2 or not (_number(sd1) and _number(sd2)):
            return None
        return welch(before["value"], sd1, n1, after["value"], sd2, n2)
    return None


def _judge_metric(name: str, gate: Gate, before: Mapping[str, Any], after: Mapping[str, Any]) -> GateResult:
    old, new = _metric(before, name), _metric(after, name)
    if old is None or new is None:
        side = "neither scorecard" if old is None and new is None else "the before scorecard" if old is None \
            else "the after scorecard"
        return GateResult(name, "missing", gate.required, old["value"] if old else None, new["value"] if new else None,
                          _sample(old) if old else 0, _sample(new) if new else 0, detail=f"no value in {side}")
    sign = 1.0 if gate.direction == "higher" else -1.0
    value_old, value_new = _judged(old), _judged(new)
    change = sign * (value_new - value_old)                             # positive is better
    slack = gate.tolerance * abs(value_old) if gate.relative else gate.tolerance
    interval = _difference(old, new)
    better = interval is not None and (interval[0] > 0 if sign > 0 else interval[1] < 0)
    worse = interval is not None and (interval[1] < 0 if sign > 0 else interval[0] > 0)
    n_old, n_new = _sample(old), _sample(new)
    enough = min(n_old, n_new) >= gate.min_n
    if -change > slack + 1e-9 and (enough or worse):
        status, detail = "regressed", "worse by more than the tolerance"
    elif not enough:
        status, detail = "too_few", f"needs at least {gate.min_n} on each side"
    elif change > slack + 1e-9 and better:
        status, detail = "improved", "better by more than the tolerance, and more than noise explains"
    elif change > slack + 1e-9:
        status, detail = "held", ("better, but within what noise explains" if interval is not None
                                  else "better, but this number carries no measure of its noise")
    else:
        status, detail = "held", "within the tolerance"
    if (value_old, value_new) != (old["value"], new["value"]):      # say why these differ from the cards' own values
        detail += "; compared among the marked"
    return GateResult(name, status, gate.required, round(value_old, 6), round(value_new, 6), n_old, n_new,
                      difference_95=None if interval is None else (round(interval[0], 6), round(interval[1], 6)),
                      detail=detail)


def _different_marks(before: Mapping[str, Any], after: Mapping[str, Any]) -> str:
    """Why nothing that rests on a mark is compared, or "" when both cards were built with the same marks."""
    old, new = before.get("labels"), after.get("labels")
    if old == new:
        return ""

    def differing(kind: str) -> int:
        a, b = (side.get(kind) or {} if isinstance(side, Mapping) else {} for side in (old, new))
        return sum(1 for key in set(a) | set(b) if a.get(key) != b.get(key))

    companies, leads = differing("companies"), differing("leads")
    return (f"the scorecards were built with different marks ({companies} compan{'y' if companies == 1 else 'ies'} and "
            f"{leads} marked lead{'' if leads == 1 else 's'} labelled differently), so nothing that rests on a mark is "
            "compared: build both cards again from the same database, after the last mark")


def _cases(card: Mapping[str, Any], name: str) -> dict[str, bool]:
    families = card.get("cases")
    family = families.get(name) if isinstance(families, Mapping) else None
    return {str(k): v for k, v in family.items() if isinstance(v, bool)} if isinstance(family, Mapping) else {}


def _unjudged(card: Mapping[str, Any]) -> set[str]:
    found = card.get("unjudged")
    return {str(key) for key in found} if isinstance(found, list) else set()


def _judge_paired(name: str, gate: Gate, before: Mapping[str, Any], after: Mapping[str, Any]) -> GateResult:
    """Paired binary outcomes: the same case judged under both behaviours, True where the behaviour was right. A case
    that was right and is now wrong was seen to break, so a net loss beyond the tolerance blocks whatever the sample;
    only calling a net gain an improvement needs the sample and the test."""
    old, new = _cases(before, name), _cases(after, name)
    ids = set(old) | set(new) if gate.absent_wrong else set(old) & set(new)
    # absent from a card because its runs never judged it is "cannot tell", not wrong
    skipped = {i for i in ids if (i not in old and i in _unjudged(before)) or (i not in new and i in _unjudged(after))}
    ids = sorted(ids - skipped)
    aside = f"; {len(skipped)} left out, turned away as known or excluded" if skipped else ""
    if not ids:
        return GateResult(name, "missing", gate.required, detail="no case both scorecards can be compared on" + aside)
    pairs = [(old.get(i, False), new.get(i, False)) for i in ids]
    lost = sum(1 for was, now in pairs if was and not now)
    gained = sum(1 for was, now in pairs if now and not was)
    n = len(ids)
    rate_old, rate_new = sum(was for was, _ in pairs) / n, sum(now for _, now in pairs) / n
    sign = 1.0 if gate.direction == "higher" else -1.0
    change = sign * (gained - lost) / n
    slack = gate.tolerance * rate_old if gate.relative else gate.tolerance
    p_value = mcnemar_exact(lost, gained)
    if -change > slack + 1e-9:
        status = "regressed"
    elif n < gate.min_n:
        status = "too_few"
    elif change > slack + 1e-9 and p_value < ALPHA:
        status = "improved"
    else:
        status = "held"
    detail = (f"{gained} case(s) gained, {lost} lost, of {n}" + (f"; needs {gate.min_n}" if status == "too_few" else "")
              + aside)
    return GateResult(name, status, gate.required, round(rate_old, 6), round(rate_new, 6), n, n,
                      p_value=round(p_value, 6), detail=detail)


def _next_stage(current: str, outcome: str) -> str:
    if outcome == "regressed":
        return "off"                        # whatever it had earned, a regression takes it back
    if current == "off":
        return "shadow"                     # shadow changes nothing anyone sees: not being worse is enough
    return STAGES[STAGES.index(current) + 1] if outcome == "pass" else current


def ratchet(before: Mapping[str, Any], after: Mapping[str, Any],
            gates: Mapping[str, Gate | Mapping[str, Any]] | None = None, *, stage: str = "off") -> Verdict:
    """Judge the change that took ``before`` to ``after``. ``stage`` is where that change stands now."""
    if stage not in STAGES[:-1]:
        raise ValueError(f"stage is one of {STAGES[:-1]}")
    chosen = DEFAULT_GATES if gates is None else gates
    if not chosen:
        raise ValueError("a ratchet with no gate judges nothing")
    note = _different_marks(before, after)
    results = []
    for name, data in chosen.items():
        gate = parse_gate(name, data)
        if note and (gate.paired or name.startswith(FROM_MARKS)):
            results.append(GateResult(name, "missing", gate.required, detail="not compared: different marks"))
        else:
            results.append((_judge_paired if gate.paired else _judge_metric)(name, gate, before, after))
    statuses = [r.status for r in results]
    if "regressed" in statuses:
        outcome = "regressed"
    elif note or any(r.required and r.status in ("too_few", "missing") for r in results) \
            or all(s in ("too_few", "missing") for s in statuses):
        outcome = "too_few_to_tell"
    elif "improved" in statuses:
        outcome = "pass"
    else:
        outcome = "no_improvement"
    return Verdict(outcome, stage, _next_stage(stage, outcome), tuple(results), note)
