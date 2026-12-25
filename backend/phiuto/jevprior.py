"""Rank before you read: how well a candidate fits the seller's ideal customer, judged from what is already known about
it — a register row's name, industry, town and head-count — before a single page of it is fetched.

Why: the expensive stage (the people exploration, the signal research) is 36–48 % of a run's cost, and it is admitted by
``priors.deep_priority``, which reads ``Company._prior``. For a register row that prior was a constant (0.9), so which
companies reached the expensive stage first was the order the register listed them in — in Sweden, the oldest companies
first. TypeSafe's Jev answers a yes/no question about a short text in ~100 ms for a fraction of a cent, and one request
asks it of twelve candidates (``jev.noul_table``), so a wave of forty costs four requests.

What it may do, and not: **order only** (``priors`` says it in its first lines). The probability becomes a prior; no
candidate is removed, held back from assessment or rejected because of it, and a candidate Jev did not judge keeps the
prior it had. What is sent is a table of company facts a register publishes — name, domain, industry, town, head-count —
and the seller's ideal-customer sentence; never a person, never a page of text. Where Jev is off, nothing here runs.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Sequence
from typing import Any

from .jev import noul_table
from .jev import note as jev_note
from .models import Company, GoalSpec, ProductModel
from .priors import NEUTRAL

log = logging.getLogger("phiuto.jevprior")

MAX_PER_RUN = 120            # candidates judged in one run: ten requests at most
_JUDGED = {"register", "directory", "search", "lookalike", "signal_first"}   # origins ranked here; a list the seller gave is left as given
_FLOOR, _SPAN = 0.2, 0.75    # a prior runs from 0.2 (clearly not) to 0.95 (clearly yes)
_QUESTION = ("The company in `{ref}` is a plausible ideal customer for this seller: {icp}. Judge from the facts given about "
             "the company only; where they say too little, answer close to 0.5.")
# the buckets of ``replan.bucket_counts`` that say something about a company's facts, and how many make it worth saying
_TURNED_AWAY = {"geography": "outside the target geography", "sector": "outside the sector or without its traits",
                "not_for": "of a kind the seller is not for"}
_MIN_TURNED_AWAY = 3


def prior_from(probability: float) -> float:
    """A Noul probability as a candidate's prior: monotone, inside 0.2–0.95, and never exactly the neutral 0.5 —
    ``priors.prior_of`` reads 0.5 as "nothing recorded" and falls back to the origin's constant."""
    p = min(1.0, max(0.0, float(probability)))
    value = _FLOOR + _SPAN * p
    return NEUTRAL + 1e-3 if abs(value - NEUTRAL) < 1e-3 else value


def icp_sentence(model: ProductModel, goal: GoalSpec) -> str:
    """The ideal customer in a sentence, from the Product Model the seller reviewed and the goal."""
    icp = model.icp
    parts = [f"{model.seller_name} sells {model.offer.value or 'its product'}"]
    if icp.sectors:
        parts.append("to companies in " + ", ".join(icp.sectors[:5]))
    if icp.size_min or icp.size_max:
        low, high = icp.size_min or 1, icp.size_max
        parts.append(f"with {low}–{high} employees" if high else f"with at least {low} employees")
    if icp.company_types:
        parts.append("of the kind " + ", ".join(icp.company_types[:3]))
    where = [g for g in (goal.geographies or icp.geographies) if g][:4]
    if where:
        parts.append("in " + ", ".join(where))
    return " ".join(parts)[:500]


def _learned(line: Any, model: ProductModel, turned_away: Sequence[tuple[str, int]]) -> str:
    """What narrows "ideal customer" beyond the sentence: the seller's not-fors, and what this run keeps turning away."""
    out = ""
    not_for = [line(f.value, 100) for f in (*model.disqualifiers, *model.playbook_not_for)]
    not_for = list(dict.fromkeys(v for v in not_for if v))[:4]
    if not_for:
        out += ". Not a customer: " + "; ".join(not_for)
    often = [_TURNED_AWAY[kind] for kind, n in turned_away if kind in _TURNED_AWAY and n >= _MIN_TURNED_AWAY]
    if often:
        out += ". Companies this search has had to turn away were " + " or ".join(often)
    return out


def _line(ctx: Any) -> Any:
    """Text from outside — a register's name, a search result's, the seller's own page — passes the run's guard first: a line
    addressed to a model is withheld before Jev reads it (task U1)."""
    untrusted = getattr(ctx, "untrusted", None)
    return (lambda text, n: untrusted.line(text, n)) if untrusted is not None else (lambda text, n: text[:n])


def _row(ctx: Any, company: Company) -> dict[str, str]:
    line = _line(ctx)
    row = {"name": line(company.name, 80), "website": company.domain[:80]}
    for key, value in (("industry", company.sector), ("town", company.city)):
        if value:
            row[key] = line(value, 80)
    if company.employees.isdigit():
        row["employees"] = company.employees
    return row


async def icp_fit_priors(ctx: Any, model: ProductModel, goal: GoalSpec, queue: list[Company], *, asked_so_far: int = 0,
                         turned_away: Sequence[tuple[str, int]] = ()) -> int:
    """Set ``Company._prior`` on the candidates of ``queue`` that have none yet, from Jev's judgement of their fit; returns
    how many it asked about (the caller keeps the run's count, :data:`MAX_PER_RUN`). Never raises, and changes nothing
    when Jev is off or does not answer."""
    jev = getattr(ctx, "jev", None)
    settings = getattr(ctx, "s", None)
    if jev is None or not getattr(settings, "use_jev", False) or not getattr(settings, "jev_prior", False):
        return 0
    room = max(0, MAX_PER_RUN - asked_so_far)
    todo = [c for c in queue if c.origin in _JUDGED and getattr(c, "_prior", NEUTRAL) == NEUTRAL][:room]
    if len(todo) < 3:                        # a couple of candidates are ordered well enough by what they already carry
        return 0
    rows = {f"c{i}": _row(ctx, c) for i, c in enumerate(todo)}
    started = time.monotonic()
    meter = getattr(getattr(ctx, "llm", None), "meter", None)
    line = _line(ctx)
    icp = line(icp_sentence(model, goal), 500) + _learned(line, model, turned_away)
    icp = icp.replace("{", "(").replace("}", ")")                        # the question is a format string
    answers = await noul_table(jev, "companies", rows, _QUESTION.replace("{icp}", icp), meter=meter)
    for i, company in enumerate(todo):
        if f"c{i}" in answers:
            company._prior = prior_from(answers[f"c{i}"])
    if answers:
        mean = sum(answers.values()) / len(answers)
        # a candidate whose chunk the service did not answer sits in the middle of the judged ones: left at its origin's
        # constant (0.9 for a register row) it would outrank every candidate Jev judged below 0.93
        for i, company in enumerate(todo):
            if f"c{i}" not in answers:
                company._prior = prior_from(mean)
        jev_note(ctx, "engine.icp_fit_prior", "-", started, f"{len(answers)} of {len(todo)} ranked", mean)
    return len(todo)
