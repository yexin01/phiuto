"""The studies of the seller's market (plan workstream E; architecture plan WP15; ledger Rulings 8, 9, 46, 63): what
Reddit and Hacker News (C3) say about its category today — the AI-visibility check (C4) next — each once per run,
beside the lead search, and every one through ONE runner. What the studies share — the words they ask in, the one theme
step, the study they build — is :mod:`phiuto.studies.market`.

A study is a :class:`RunStudy`, ``(ctx, model, goal) -> Study | None`` (B5's shape), registered in :data:`RUN_STUDIES`
under the lane it studies (``phiuto.lanes``), in the order it runs: one that buys searches goes last, so the meter is
read before it. None means nothing could be asked; a Study with nothing in it, that the lane was asked and said
nothing. What every study gets from :func:`run_studies`, so none can leave it out:

* **its lane**: every row it records is filed under it (``context.lane``) and, when the lane's policy says it looks for
  a person, recorded in a person's scope — addresses only (``LanePolicy.person_scope``, Ruling 33);
* **a lane the record keeps**: what it reads is filed with the run's other sources, so the sources explorer shows it
  and the retention sweep and an erasure reach it (Ruling 46) — a study whose rows the record would refuse is a
  registry defect, and it is not run;
* **one ``study`` event** (Ruling 8: a lane that ran says so, one that did not says nothing): the study's own, said
  when it knows what it read and which engine answered — or, for a study that answered without one, the runner's;
* **soft failure**: a study that fails costs that study — one warn, by type, never by its text — and the next one
  runs; a budget or clock stop (``BudgetExceeded``, ``OutOfTime``) propagates out of the study as the RUN's stop, not
  its failure: no later study starts, no warn is said, and the studies done are kept (they are paid for; the lead
  search meets the same stop at its first call); a refused key (``LLMFatal``) ends the run, as anywhere.

The lane table lives in the leaf ``phiuto.lanes`` — the store and the public view read it, and this package imports
the context, which imports the store — and is re-exported here, the plan's home for it.
"""

from __future__ import annotations

import logging
from contextlib import nullcontext
from typing import Protocol

from ..context import Ctx, lane, person_scope_on
from ..lanes import LANE_POLICY, Lane, LanePolicy
from ..llm import BudgetExceeded, soft
from ..models import GoalSpec, ProductModel, Study
from ..provenance import said_studies, say_study
from ..store import SOURCE_LANES
from .hackernews import hackernews_study
from .reddit import reddit_study

__all__ = ["LANE_POLICY", "RUN_STUDIES", "Lane", "LanePolicy", "RunStudy", "run_studies"]

log = logging.getLogger("phiuto.studies")


class RunStudy(Protocol):
    """One study of the market: what it read, as the result carries it (``RunResult.studies``), or None when it could
    ask nothing. It records under the lane the runner sets, may say its own ``study`` event, and lets a
    ``BudgetExceeded`` propagate, as at every metered seam."""

    async def __call__(self, ctx: Ctx, model: ProductModel, goal: GoalSpec) -> Study | None: ...


RUN_STUDIES: tuple[tuple[Lane, RunStudy], ...] = (
    ("reddit", reddit_study),
    ("hackernews", hackernews_study),       # keyless and free: no search bought, one themes call
)


async def run_studies(ctx: Ctx, model: ProductModel, goal: GoalSpec,
                      into: dict[str, Study] | None = None) -> dict[str, Study]:
    """Every registered study, in order, under the runner's rules (module docstring): what each found, by its lane —
    the studies a result carries (``RunResult.studies``). A run whose budget is spent starts none. ``into``: the
    caller's dict, filled as each study ends and returned, so that a caller which cancels this at the run's wall clock
    keeps the studies that had finished."""
    studies: dict[str, Study] = {} if into is None else into
    for name, study in RUN_STUDIES:
        if ctx.llm.meter.exhausted:
            break
        if name not in SOURCE_LANES:
            log.error("the %s study is not run: the provenance record has no %r lane (store.SOURCE_LANES), so what "
                      "it read could not be shown, swept or erased with the run's other sources", name, name)
            continue
        try:
            found = await _run(ctx, name, study, model, goal)
        except BudgetExceeded:
            break
        if found is not None:
            studies[name] = found
    return studies


async def _run(ctx: Ctx, name: Lane, study: RunStudy, model: ProductModel, goal: GoalSpec) -> Study | None:
    """One study in its lane (and a person's scope, when the lane's policy says so), its failure soft, and its one
    ``study`` event said by the runner when the study answered without saying it."""
    scope = person_scope_on() if LANE_POLICY[name].person_scope else nullcontext()
    with lane(name), scope, said_studies() as said:
        found = await soft(ctx, f"The {name.capitalize()} study could not be completed: {{kind}}",
                           lambda: study(ctx, model, goal), None)
    if found is not None and name not in said:
        n = found.n_hits
        say_study(ctx, name, found.source, n, "", f"The {name} study read {n} result{'' if n == 1 else 's'}.")
    return found
