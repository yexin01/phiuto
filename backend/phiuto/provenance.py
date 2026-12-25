"""What a study files and says about itself (plan workstream D; ledger Ruling 8, REVISION 6) — for every study alike.

A study files what it asked, found and read under its own lane (``context.lane``) and says ONE ``study`` event per
invocation, identifiers and counts only (identity/12 R6): the lane, the engine that answered, how many results it got
and the company's domain ("" for a study of the market). A visitor's ticker composes its own line from those (Ruling
45); the message is the operator's log line. The searches a spent free-search cap left unasked are the run's, filed
under the web search whichever study met the cap. Recording never costs a run.

A leaf beside ``context`` (review B4 M-7): the discovery ladder, the people search and signal research record through
it without importing one another.
"""

from __future__ import annotations

from collections.abc import Awaitable, Iterable, Iterator
from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from typing import TYPE_CHECKING, Any, TypeVar

from .context import Ctx, lane, person_scope_on

if TYPE_CHECKING:
    from .jobs import JobAd

T = TypeVar("T")

# The studies whose event was said while the studies runner held one study (``phiuto.studies``, R4); None outside it.
# The runner says a study's one event itself only when the study answered without saying it: a study knows best what
# it read and which engine answered, and says so as soon as it knows (Reddit's, before its themes call).
_said: ContextVar[set[str] | None] = ContextVar("phiuto_studies_said", default=None)


@contextmanager
def said_studies() -> Iterator[set[str]]:
    """The names of the studies whose ``study`` event is said inside (:func:`say_study`)."""
    said: set[str] = set()
    token = _said.set(said)
    try:
        yield said
    finally:
        _said.reset(token)


def say_study(ctx: Ctx, study: str, engine: str, n_hits: int, company: str, message: str) -> None:
    """The one ``study`` event of one invocation of a study."""
    ctx.say_quietly("study", message, study=study, engine=engine, n_hits=n_hits, company=company)
    said = _said.get()
    if said is not None:
        said.add(study)


async def in_lane(name: str, work: Awaitable[T]) -> T:
    """``work`` with its rows in lane ``name``: for an awaitable handed to ``asyncio.gather``, whose task copies the
    lane in force where ``gather`` is called, not where the awaitable was written."""
    with lane(name):
        return await work


def record_job_ads(ctx: Ctx, asked: str, ads: Iterable[JobAd], *, company: str = "", whose: str = "") -> int:
    """What the job-ads API (``jobs.py``) was asked and answered, in the job-ads lane: the role title it was asked about
    — never the organisation number that also went — and each ad as its public page, its headline and its date. Never
    a recruiter or an ad's body: the API's field mask keeps them from ever arriving (``jobs._FIELDS``). One study
    event; ``company`` is the employer's domain, "" for the question about every employer. Returns the ads stored."""
    with lane("job_ads"):
        ctx.record_source("query", engine="jobtech", tier="free", query=asked)
        n = sum(ctx.record_source("hit", engine="jobtech", tier="free", url=ad.url, title=ad.headline,
                                  meta={"published": ad.published} if ad.published else None) is not None
                for ad in ads)
    say_study(ctx, "job_ads", "jobtech", n, company,
              f"Job ads: {n} live ad{'' if n == 1 else 's'} for “{asked}” {f'at {whose}' if whose else 'in Sweden'}.")
    return n


def record_capped(ctx: Ctx, seam: str, queries: Iterable[str], *, person_scoped: bool = False) -> int:
    """REVISION 6 (review B3 I-1, part 2): the searches a caller did not ask because the run's free searches are used
    up — a ``query`` row with outcome "capped" each, filed under the web search, never under the study that met the
    cap and never with its role: the cap is the run's (the run's own marker, ``RunSearch``, says only THAT it ran out;
    these say WHICH questions went unasked; a search the cap refused in flight is filed the same way by
    ``Ctx.record_free_search``). A search about a person keeps no words (Ruling 7). Returns the rows stored."""
    with lane("web_search"), person_scope_on() if person_scoped else nullcontext():
        # the engine whose cap it was: the free search, under its own name, as the queries it did ask are filed
        return sum(ctx.record_source("query", engine=ctx.search_name(), tier="free", query=query, outcome="capped",
                                     meta={"seam": seam}) is not None for query in queries)


def say_capped(ctx: Ctx, n: int, **ids: Any) -> None:
    """The ``info`` count beside the rows of what the cap left unasked — identifiers and a count only."""
    if n:
        ctx.say_quietly("info", f"{n} free search{'' if n == 1 else 'es'} not asked: this run's free searches are "
                                "used up.", capped=n, **ids)
