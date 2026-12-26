"""The orchestrator — owns the objective end to end (``identity/03``).

    UNDERSTAND → PLAN (+ preview) → [ SEED → per-company spine → EVALUATE → RE-PLAN ]* → DELIVER

Companies flow **individually** through the spine, not in rung barriers (``13`` §5): a
fast company reaches delivery while a slow one is still fetching. The evaluator runs
between waves; when the goal is unmet it re-plans in order — a targeted micro-strategy
for the specific deficit (press, for companies with no named person), then a new
search wave that looks somewhere *different* — and it stops honestly.

Termination is explicit and always one of: goal satisfied · diminishing returns ·
budget ceiling · wall-clock ceiling · unattainable within constraints. Every one of
them produces a delivery; there is no failed run that returns nothing (``14`` §5.4).
"""

from __future__ import annotations

import asyncio
import contextvars
import functools
import itertools
import random
import zlib
import logging
import math
import re
import time
import uuid
from collections import Counter
from collections.abc import Awaitable, Callable, Iterator, Mapping
from contextlib import nullcontext, suppress
from dataclasses import dataclass, field
from typing import Any, TypeVar
from urllib.parse import urlparse

import httpx

from . import continuation, extras, history, keycheck, memory, namesafe, rules, scoutbrief, techdetect, watch
from .config import BACKEND_DIR, Settings
from .admission import RankedGate, Ticket
from .concurrency import Background, together
from .evaluator import DIMINISHING, Decision, Policy, WaveSnapshot, evaluate
from .context import Ctx, failure_frames, person_scope_on, site_map
from .deliver import (
    OUTSIDE_SIZE_BAND, PEOPLE_SEARCH_FAILED, TIMING_NOT_CHECKED, apply_capacity, calibrate_lead_route,
    compute_confidence, cost_note, draft_approach, explain, gap_report, lead_allow, outside_size_band, raise_confidence,
    rank, recommend_route, scrub_lead, scrub_rejected,
)
from .discover import KEYED_ASKED, NAMED_BATCH, Discovery, judged, keyed_asked, make_sources
from .gateway import DENY_HOSTS, FetchResult, Gateway, fixture_transport, front_page
from .geo import country_code, target_countries
from .htmltext import MIN_READABLE_CHARS, Page, valid_orgnr
from .llm import LLM, BudgetExceeded, LLMFatal, LLMUnavailable, OpenAILLM, OutOfTime, aclose_llm, soft
from .models import (
    Company, Evidence, GateStop, GoalSpec, Lead, Person, Plan, PlanPreview, ProductModel, Rejected, RunOptions,
    RunResult, StackSummary, Study, StudyItem, short_id,
)
from .people import (
    BROKER_NOTE, PeopleResult, explore_for_person, find_company_route, find_people, find_via_broker, names_on_pages,
)
from .websearch import PROFILE_HOST
from .jevprior import icp_fit_priors
from .matrix import criteria_funnel, market_estimate
from .priors import deep_priority, prior_of, queue_key
from .angles import propose_angles
from .replan import bucket_counts, dedupe_angles, merge_avoid, plan_next, rejection_digest
from .plan import _EST as _PLAN_EST, build_plan, preview_from_probe, preview_of_remainder, seed_angles, unpriced_search
from .publicview import PUBLIC_VOCAB
from .qualify import Assessed, assess_company, looked_again, page_allowance, page_shares, screen_fit
from .redact import without_personnummer
from .research import linkedin_company_page
from .seed import (
    _NOT_A_COMPANY_SITE, Exclusions, angle_origin, companies_from_target_list, deep_seed, deep_seed_worst_eur,
)
from .sourceyield import count_candidates
from .signals import find_company_signals, find_signals, finish_signals
from .store import Store
from .studies import run_studies
from .studies.reddit import RedditConfig
from .understand import (
    GATE_WARNINGS, as_stored, compile_goal, crawl_seller, derive_product_model, gate, settle_model,
    model_without_playbook, playbook_angles, playbook_sources, soft_fetch,
)
from .urls import is_legal_page, isolated_site, normalise_url, on_company_site
from .yields import SourceBandit, YieldEstimator

log = logging.getLogger("phiuto.engine")
FIXTURE_WEB = BACKEND_DIR / "tests" / "fixtures" / "web"
_ASKED_WINDOW = 60                      # earlier angles a new one is compared with (a bound, not a memory)
_EST_APPROACH = _PLAN_EST["approach"]      # what one approach draft is expected to cost (the delivery stage's share)
_PROBE_SAMPLE = 6       # companies the preview samples before the budget is committed (14 §5.2)
_ORIGIN_PRIORITY = {"seller_list": 0, "signal_first": 1, "lookalike": 2, "register": 2, "directory": 3, "search": 3}
# The ceilings a run stops at, in its reader's words: the operator's run names its budget and wall clock,
# an anonymous visitor's scout names its own limits (progress Ruling 20 — no money words at the source).
_CEILINGS = {False: ("the budget ceiling", "the wall-clock ceiling"),
             True: ("this scout's limit", "this scout's time limit")}
# The most one company may take (Q1 item 11): the run's wall clock was checked only between companies and waves, so one
# company whose pages or model calls never answered held the whole run past its ceiling. Each company gets the smaller
# of this and the run's time left, and so does each discovery wave (the run's time left).
_COMPANY_SECONDS = 180.0
# How long a review pause waits for the person who asked for it (Q1 item 12). Nobody answering is no approval: the run
# is cancelled rather than continued on defaults, which spent the key of someone who had walked away.
_REVIEW_WAIT_S = 45 * 60
# What a run may take past ``max_minutes`` to draft and hand over what it already has: a run that hits its clock still
# delivers. Well inside the public watchdog's own grace (``tenancy.Runs._watchdog``).
_DELIVERY_GRACE_S = 60.0
# A live result is written at most this often between wave ends, and past ten leads the pause grows with their number:
# writing the whole result after every lead made a run's write cost grow with the square of its leads.
_SNAPSHOT_EVERY_S = 1.0
_WRITE_WAITS_S = (0.1, 0.5)     # a run's result and ending are tried this many times more: a database can be busy
# The model seams and the register reads that FIND candidates: when most of them fail, a short result is our failure and
# says nothing about the market (the free web search is counted beside them, from its own tallies)
_DISCOVERY_SEAMS = ("seed.search", "seed.deep", "plan.discovery", "directory.extract", "register.enumerate")
_PEOPLE_FAILED_NOTE = ("The people search failed for this company, so no person is named. That says nothing about who "
                       "works there.")
_PEOPLE_FAILED_LIMIT = "person identification (the people search did not complete)"
# The clock ran out before there was anything to search with. The visitor's sentence opens as the public vocabulary's
# classifier expects (``keycheck.explain_error_text``: time_limit).
_NOT_READ_IN_TIME = {
    False: "The wall-clock ceiling was reached while the seller's website was still being read, so nothing was "
           "searched. Run again with a higher max_minutes.",
    True: "This scout ran past its time limit while the website was still being read.",
}
_T = TypeVar("_T")


# Why a company went unread once the model service refused the run (Q1 item 3), in its reader's words: the operator's
# run says what happened, a visitor's scout says it in Ruling 30's words — no provider, key or money (Ruling 20).
_STOPPED = {False: "the run stopped: the model service refused its calls",
            True: "the scout stopped on a problem on our side"}


class _NobodyConfirmed(Exception):
    """A review pause ran out with no answer (:data:`_REVIEW_WAIT_S`): the run ends ``cancelled``."""


def _write_again(run_id: str, write: Callable[[], object]) -> None:
    """``write`` — the run's result, its final status, the line that ends its stream — tried a few times; the last try's
    error is raised. It waits without yielding, so that no cancel lands between a stored result and its status."""
    for wait in _WRITE_WAITS_S:
        try:
            write()
            return
        except Exception as exc:
            log.warning("run %s: a write failed and is tried again: %s", run_id, type(exc).__name__)
            time.sleep(wait)
    write()


def _time_left(ctx: Ctx) -> float:
    """Seconds of the run's wall clock still unspent, never below zero."""
    return max(0.0, ctx.max_minutes * 60 - ctx.elapsed)


def _corroborated(owner: Person, corroboration: list[Evidence]) -> bool:
    """Whether the owner is named by two independent sources: the evidence they were found on, and what the corroboration
    search turned up. For a person a people-data provider reported (docs/adr/0013) the professional-network profile is left
    out — the provider's data most likely comes from it, so a search finding it is one source asked twice. The provider's
    own host is already the one group such a person carries, so a page on that host is not a second one either."""
    groups = {e.independence_group for e in owner.evidence} | {e.independence_group for e in corroboration}
    if owner.from_provider:
        groups.discard(PROFILE_HOST)
    return len(groups) >= 2


def _broker_name(ctx: Ctx) -> str:
    """The people-data provider this run will ask (docs/adr/0013), by name — "" when none is wired or the run collects
    no names. The plan the seller reads before anything is searched says it, so it is decided in one place."""
    people = getattr(ctx.sources, "people", None)
    return people.backend.name if people is not None and ctx.s.people and not ctx.s.visitor else ""


_THOROUGH_NOT_RUN = "The thorough search you asked for does not run"


def _thorough_too_dear(ctx: Ctx, goal: GoalSpec, model: ProductModel) -> str:
    """Why the thorough search is not started, "" when its worst case fits what is left of the run's ceiling. Asked
    before anything is sent, as for a PDF (``understand._transcribe_waiting``): the meter admits a call of any size."""
    worst = deep_seed_worst_eur(ctx, goal, model)
    left = max(0.0, ctx.llm.meter.budget_eur - ctx.llm.meter.committed_eur)
    if worst <= left:
        return ""
    return (f"{_THOROUGH_NOT_RUN}: it could cost up to ≈€{math.ceil(worst * 100) / 100:.2f}, more than the "
            f"€{math.floor(left * 100) / 100:.2f} left under this run's budget ceiling.")


def _passes(exc: BaseException) -> bool:
    """Whether a failure passes by itself, so that its company is worth one more reading: a timeout, a lost
    connection, a rate limit or a server error. A refusal (any other 4xx), an answer cut off or refused
    (``LLMUnavailable``) and a fault in our own code are not."""
    from openai import APIConnectionError       # its timeout is a subclass

    if isinstance(exc, (TimeoutError, httpx.TransportError, APIConnectionError)):
        return True
    status = getattr(exc, "status_code", None) or getattr(getattr(exc, "response", None), "status_code", None)
    return isinstance(status, int) and (status == 429 or status >= 500)


async def _in_time(ctx: Ctx, work: Awaitable[_T], default: _T, *, grace_s: float = 0.0) -> tuple[_T, bool]:
    """``(work's answer, False)``, or ``(default, True)`` where the run's wall clock runs out first: ``max_minutes``
    holds for every stage of every run. ``grace_s``: only what delivers may run that far past it. A time-out or any
    other failure ``work`` raised itself passes."""
    clock = asyncio.timeout(max(0.0, ctx.max_minutes * 60 + grace_s - ctx.elapsed))
    try:
        async with clock:
            return await work, False
    except OutOfTime:       # a visitor's model clock, which runs out a moment before the run's own
        return default, True
    except LLMFatal:
        raise
    except Exception:
        if not clock.expired():
            raise
        return default, True


def _first_angles(ctx: Ctx, goal: GoalSpec, plan: Plan, learned: list[str]) -> list[str]:
    """The angles of wave one. The playbook's recipes join each wave (docs/adr/0011 §9; [] when the run has none) —
    but the PROBE keeps the plan's own first angle: the preview is extrapolated from it, and one recipe aimed at one
    segment is not a representative sample of the whole universe. ``learned``: the angles of the seller's lookalike
    rules, which come right after it (docs/adr/0031)."""
    own = list(plan.seed_queries)
    return own[:1] + learned + playbook_angles(ctx, goal, 1) + own[1:]


def _plus(earlier: Mapping[str, float], here: Mapping[str, int]) -> dict[str, float]:
    """Counts by key, the earlier runs' discounted ones and this run's own, added."""
    return {key: earlier.get(key, 0) + here.get(key, 0) for key in {**earlier, **here}}


@dataclass
class _Probe:
    """What the cheap probe learned, kept so that an edit at the plan pause is re-estimated without probing again."""

    sampled: int
    usable: list[FetchResult]
    scales: tuple[float, float]     # what earlier runs showed the cost and time estimates to be off by


@dataclass
class _Calls:
    """The run's model calls and register reads by seam, and how many of them failed. A budget stop and a refused key
    are not failures of a source: each has its own ending."""

    made: Counter[str] = field(default_factory=Counter)
    failed: Counter[str] = field(default_factory=Counter)

    def watched(self, call: Callable[..., Awaitable[Any]], seam: str = "", *,
                finds: bool = True) -> Callable[..., Awaitable[Any]]:
        """``call``, counted under ``seam`` — or under its own first argument, as every model call names its seam. One
        that ``finds`` nothing by itself is counted only when it fails: its answer is no search that worked."""
        @functools.wraps(call)          # the signature stays readable: a caller asks it what the call accepts
        async def counted(*args: Any, **kwargs: Any) -> Any:
            name = seam or str(args[0] if args else kwargs.get("seam", ""))
            self.made[name] += finds
            try:
                return await call(*args, **kwargs)
            except (BudgetExceeded, LLMFatal):
                raise
            except Exception:
                self.made[name] += not finds
                self.failed[name] += 1
                raise
        return counted

    def watch(self, ctx: Ctx) -> None:
        for name in ("structured", "search", "agent", "deep_search"):
            call = getattr(ctx.llm, name, None)
            if call is not None:
                setattr(ctx.llm, name, self.watched(call))
        for register in getattr(ctx.sources, "registers", None) or ():
            with suppress(AttributeError):      # a register that cannot be wrapped is only not counted
                register.enumerate = self.watched(register.enumerate, "register.enumerate")
                # one that is down when its classes are counted is not read either
                register.count = self.watched(register.count, "register.enumerate", finds=False)


def _source_failures(ctx: Ctx, calls: _Calls) -> dict[str, int]:
    """What failed on our side, by seam, for the gap report — {} for a run in which nothing did."""
    out = dict(sorted(calls.failed.items()))
    for seam, tier in (("search.free", "web"), ("search.keyed", "keyed")):
        failures = getattr(getattr(getattr(ctx, "sources", None), tier, None), "failures", 0)
        if failures:
            out[seam] = failures
    return out


def _own_legal_pages(page: Page) -> list[str]:
    """The about, contact and legal page a home page links to on its own site — at most one of each."""
    own = isolated_site(page.url)
    legal = [link.url for link in page.links
             if on_company_site(link.url, own) and is_legal_page(link.url, link.text)]
    smap = site_map(page)
    urls = smap.get("about", [])[:1] + smap.get("contact", [])[:1] + legal[:1]
    return [u for u in dict.fromkeys(urls) if u.rstrip("/") != page.url.rstrip("/")]


@dataclass
class _Held:
    """What one company holds while it is inside the expensive stage: its admission ticket, and the two clocks that
    bound it — the company's own cap and the run's deadline. The cap must not be spent waiting for a slot, so a wait is
    given back to it (never beyond the run's own deadline)."""

    cap: Any = None                 # the company's ``asyncio.timeout``
    run_deadline: float = float("inf")
    ticket: Ticket | None = None
    assessed: bool = False          # its assessment ran: it counts toward the run's measured yield
    background: Background | None = None    # the company-level signals, started beside the people search (D6)
    gate: RankedGate | None = None  # set until the company has arrived at the gate, or left without arriving
    sem: Any = None                 # the wave's concurrency semaphore, and whether this company holds a slot of it
    sem_held: bool = False
    order: int = -1                 # its place in the wave's queue, which is half of its rank at the gate
    prior: float | None = None      # its queue prior: the gate's ceiling for it was read off the same number
    counted: bool = False           # it ended as a lead the goal counts

    async def park(self) -> None:
        """Waiting at the gate is not work: the company's concurrency slot goes to one that still has to arrive."""
        if self.sem is not None and self.sem_held:
            self.sem_held = False
            self.sem.release()

    def stretch(self) -> float:
        """The company is about to wait for a slot: its own cap stops counting (it is pushed out to the run's deadline) and
        what was left of it is returned for :meth:`restore`. The cap must never run while a company waits for others — a
        wait that outlasted what was left would cancel a company that had cleared every test."""
        when = self.cap.when() if self.cap is not None else None
        if when is None:
            return 0.0
        remaining = when - asyncio.get_running_loop().time()
        self.cap.reschedule(self.run_deadline)
        return remaining

    def restore(self, remaining: float) -> None:
        """The wait is over: the company has again what it had left before it, never beyond the run's deadline."""
        if self.cap is not None and remaining > 0:
            self.cap.reschedule(min(asyncio.get_running_loop().time() + remaining, self.run_deadline))

    def settle(self) -> None:
        gate, self.gate = self.gate, None
        if gate is not None:
            gate.settle(self.order)

    async def drain(self) -> None:
        """No work of this company outlives it: stop the background signals if nobody consumed them."""
        background, self.background = self.background, None
        if background is not None:
            await background.cancel()

    def release(self) -> None:
        self.settle()
        ticket, self.ticket = self.ticket, None
        if ticket is not None:
            ticket.release(self.counted)


# the company the running task is reading: what it holds in the expensive stage (``_Held``). A context variable and not
# an argument, so ``_process_company`` keeps the signature other code wraps; every task has its own value.
_CURRENT_HELD: contextvars.ContextVar["_Held | None"] = contextvars.ContextVar("phiuto_company_held", default=None)


@dataclass
class RunHandle:
    run_id: str
    task: asyncio.Task[None] | None = None
    ctx: Ctx | None = None
    approvals: dict[str, asyncio.Future[dict[str, Any]]] = field(default_factory=dict)
    # set by the hosted supervisor before it cancels a run at server shutdown: the supervisor then
    # records the interruption itself, and the run must not also call itself "cancelled"
    shutdown: bool = False
    # the run's close has begun: from here ``Engine.cancel`` is a no-op (REVISION 6); a cancel before it still cancels
    closing: bool = False
    # the market study running beside the run (``extras.RunExtrasTask``, INTEGRATION-extras §2.2): ended exactly once,
    # by its result where the run delivers, else by its stop in ``_guarded`` — so no early exit leaves it running
    market: Any = None
    # the studies of the market beside the search: awaited before the result is final, cancelled on any other exit
    studies: asyncio.Task[None] | None = None
    calls: _Calls = field(default_factory=_Calls)


def make_llm(settings: Settings, budget_eur: float) -> LLM:
    if settings.offline:
        from .offline import OfflineLLM
        return OfflineLLM(settings, budget_eur)
    return OpenAILLM(settings, budget_eur)


def make_gateway(settings: Settings, store: Store) -> Gateway:
    if settings.offline:
        return Gateway(settings, store, transport=fixture_transport(FIXTURE_WEB), trust_transport=True)
    return Gateway(settings, store)


class Engine:
    def __init__(self, settings: Settings, store: Store) -> None:
        self.s = settings
        self.store = store
        self.handles: dict[str, RunHandle] = {}
        self.sources_factory = make_sources      # the free tiers (docs/adr/0010); a test swaps in fakes

    # ── lifecycle ────────────────────────────────────────────────────────────

    def start(self, website: str, options: RunOptions) -> str:
        run_id = uuid.uuid4().hex[:12]
        # before the row is made: whatever is erased from here on reaches all that this run writes (Store._Since)
        self.store.run_started(run_id)
        try:
            self.store.create_run(run_id, normalise_url(website), options.model_dump())
            handle = RunHandle(run_id=run_id)
            self.handles[run_id] = handle
            handle.task = asyncio.create_task(self._guarded(handle, normalise_url(website), options))
        except BaseException:
            self.store.run_ended(run_id)
            raise
        handle.task.add_done_callback(lambda _task: self.store.run_ended(run_id))
        return run_id

    def approve(self, run_id: str, stage: str, edits: dict[str, Any]) -> bool:
        handle = self.handles.get(run_id)
        fut = handle.approvals.get(stage) if handle else None
        if fut and not fut.done():
            fut.set_result(edits)
            return True
        return False

    def cancel(self, run_id: str) -> bool:
        """Stop a run: True while it has not ended. Until its close begins every cancel reaches the task again: one can
        land in an await that swallows it, and the next caller — the visitor again, the supervisor's watchdog, which
        cancels the task by hand only on False — must not wait for ``_abandon`` a minute later (review B3 M-1). Once
        the close is under way a cancel is a no-op that still answers True, so no caller falls back to cancelling the
        task by hand inside it: the close is shielded and re-raises one cancel at its end (REVISION 6)."""
        handle = self.handles.get(run_id)
        if not handle or not handle.task or handle.task.done():
            return False
        if handle.closing:
            return True
        if handle.ctx:
            handle.ctx.cancelled = True
        handle.task.cancel()
        return True

    async def _await_user(self, handle: RunHandle, ctx: Ctx, stage: str, message: str) -> dict[str, Any]:
        fut: asyncio.Future[dict[str, Any]] = asyncio.get_running_loop().create_future()
        handle.approvals[stage] = fut
        self.store.update_run(ctx.run_id, status="awaiting_user", stage=stage)
        ctx.emit("await", message, stage=stage)
        paused = time.monotonic()
        try:
            return await asyncio.wait_for(fut, timeout=_REVIEW_WAIT_S)
        except asyncio.TimeoutError:
            ctx.emit("warn", f"Nobody confirmed the review within {round(_REVIEW_WAIT_S / 60)} minutes — the run was "
                             "cancelled, and nothing more was spent.", stage=stage)
            raise _NobodyConfirmed from None
        finally:
            ctx.started += time.monotonic() - paused     # a parked run does not burn its wall clock
            self.store.update_run(ctx.run_id, status="running")

    def _apply_envelope(self, ctx: Ctx, options: RunOptions) -> None:
        """An approval's edited ceilings, pushed into the RUN — the meter's budget and the wall
        clock — and written back to the run row.

        Without this a client who cut a parked run short was answered ``ok`` and then watched it
        spend the ceiling it had just replaced. Lower only: ``clamp_options`` has already bounded
        what was asked for, but a run half-way through its money must not be handed a fresh
        allowance mid-flight — raising a live ceiling is a new run's decision, not an approval's."""
        if options.budget_eur is not None:
            ctx.llm.meter.budget_eur = min(ctx.llm.meter.budget_eur, options.budget_eur)
        if options.max_minutes is not None:
            ctx.max_minutes = min(ctx.max_minutes, options.max_minutes)
        # the row is what the client reads back: it must say the envelope the run actually holds
        self.store.update_run(ctx.run_id, options_json={**options.model_dump(),
                                                        "budget_eur": ctx.llm.meter.budget_eur,
                                                        "max_minutes": ctx.max_minutes})

    async def _guarded(self, handle: RunHandle, website: str, options: RunOptions) -> None:
        ctx: Ctx | None = None
        try:
            # ``is None`` and not truthiness: a ceiling of zero is an ANSWER — "spend nothing of my
            # key" — and reading it as "not given" handed the run the service's default while the run
            # row showed the client €0.00. A run that cannot pay for its first call is refused here
            # rather than started: refusing spends nothing, a floor would spend a little.
            # A visitor's scout runs on the operator's envelope and on nothing a client sent (progress Ruling 12): the
            # public route builds its options without a ceiling, and this holds even if one ever arrives here.
            budget = self.s.budget_eur if options.budget_eur is None or self.s.visitor else options.budget_eur
            minutes = self.s.max_minutes if options.max_minutes is None or self.s.visitor else options.max_minutes
            # a finite, positive number or nothing (Q1 item 11): NaN passed every "<= 0" test and then every "spent >=
            # ceiling" test too — a run with no ceiling at all — and an infinite one is no ceiling either
            if not (math.isfinite(budget) and budget > 0):
                raise LLMUnavailable(f"A budget ceiling of €{budget:.2f} cannot pay for a run. Ask for at least €0.50"
                                     + (", or leave budget_eur out to use the service's default." if self.s.budget_eur > 0
                                        else "."))
            if not (math.isfinite(minutes) and minutes > 0):
                raise LLMUnavailable(f"A wall-clock ceiling of {minutes:g} minutes cannot run anything. Ask for at least a "
                                     "minute" + (", or leave max_minutes out to use the service's default."
                                                 if self.s.max_minutes > 0 else "."))
            llm = make_llm(self.s, budget)
            gw = make_gateway(self.s, self.store)
            jev = None
            # a fixture run reaches no third party, whatever keys the environment happens to carry: offline is hermetic
            if self.s.typesafe_api_key and self.s.use_jev and not self.s.offline:
                from .jev import JevClient
                jev = JevClient(
                    api_key=self.s.typesafe_api_key,
                    base_url=self.s.typesafe_base_url,
                    timeout_s=self.s.typesafe_timeout_s,
                )
            ctx = Ctx(run_id=handle.run_id, s=self.s, store=self.store, gw=gw, llm=llm,
                      max_minutes=minutes, sources=self.sources_factory(self.s, self.store),
                      jev=jev)
            self._record_sources(ctx)
            handle.calls.watch(ctx)
            handle.ctx = ctx
            self.store.update_run(handle.run_id, status="running", stage="understand")
            try:
                await self._execute(handle, ctx, website, options)
            finally:
                await self._stop_studies(handle)    # before any ending is written: nothing of the run speaks after it
        except asyncio.CancelledError:
            if ctx:
                ctx.flush_sources()     # before the event that ends the stream: the totals it last read are exact
            if handle.shutdown:
                return                  # a server restart, not a user's cancel: the supervisor writes that
            self._ended(handle.run_id, "cancelled", "done", "Run cancelled.")
        except _NobodyConfirmed:          # the warn event said why; the run ends as a cancelled one does
            if ctx:
                ctx.flush_sources()
            self._ended(handle.run_id, "cancelled", "done", "Run cancelled.")
        except LLMUnavailable as exc:
            if ctx:
                ctx.flush_sources()
            if keycheck.operators_fault(str(exc)):
                # a hosted client is told only that the fault is ours (api/runs.py): the operator reads which it is.
                # The one such fault with no code of its own is a ladder with no model left
                log.error("run %s stopped on a model-service fault: %s", handle.run_id,
                          keycheck.explain_openai_error(exc)[0] or "model_blocked")
            self._ended(handle.run_id, "failed", "error", str(exc), error=str(exc))
        except Exception as exc:  # the run must end in a state the UI can show, never hang
            if ctx:
                ctx.flush_sources()
            # the exception's TYPE only, everywhere: its message can quote a person's name or a
            # page's text, and neither the event ledger nor the container log is erasable
            kind = type(exc).__name__
            log.error("run %s failed with %s\n%s", handle.run_id, kind, failure_frames(exc))
            error = f"internal error ({kind})"
            said = f"The run stopped on an internal error ({kind}). What was found so far is kept."
            # the provider not answering, or limiting the key, is no fault of this program and passes by itself
            if _passes(exc) and keycheck.explain_openai_error(exc)[0]:
                error = keycheck.PROVIDER_BUSY
                said = f"{keycheck.PROVIDER_BUSY} What was found so far is kept."
            self._ended(handle.run_id, "failed", "error", said, error=error)
        finally:
            # what a run cut short had used, for a continuation of it (continuation.py)
            continuation.ended(self.store, self.s, handle.run_id, ctx.elapsed if ctx else 0.0,
                               ctx.llm.meter.total_eur if ctx else 0.0)
            # a standing scout's run settles what it reserved, at what the meter counted (watch.py)
            watch.run_ended(self.store, handle.run_id, ctx.llm.meter.total_eur if ctx else 0.0)
            if ctx:
                try:
                    await self._stop_market(handle, ctx)
                finally:
                    try:
                        self._log_finish(ctx)   # before the close: a close failure must not skip the operator's line
                    finally:
                        await self._close(handle, ctx)

    def _ended(self, run_id: str, status: str, kind: str, message: str, **fields: Any) -> None:
        """A run that delivered nothing ends: its status, and the line that ends its stream. Neither raises — a page
        following the run sees the end from the row's status even without the line."""
        for write in (lambda: self.store.update_run(run_id, status=status, **fields),
                      lambda: self.store.add_event(run_id, kind, message, {})):
            try:
                _write_again(run_id, write)
            except Exception as exc:
                log.error("run %s: its end as %s could not be written: %s", run_id, status, type(exc).__name__)

    @staticmethod
    async def _stop_studies(handle: RunHandle) -> None:
        """End studies still running on an exit that did not await them, and see any failure of theirs."""
        task, handle.studies = handle.studies, None
        if task is None:
            return
        task.cancel()
        await asyncio.wait({task})
        if not task.cancelled():
            task.exception()

    @staticmethod
    async def _study(ctx: Ctx, model: ProductModel, goal: GoalSpec, into: dict[str, Study]) -> None:
        """The studies of the market, beside the search: what they found lands in ``into``, which the snapshots read —
        each as it ends, so the run's clock takes no finished study with the one it cuts."""
        found, _cut = await _in_time(ctx, run_studies(ctx, model, goal, into), {})
        into.update(found)

    @staticmethod
    async def _stop_market(handle: RunHandle, ctx: Ctx) -> None:
        """An early exit — a cancel, a budget or clock stop, an internal error — ends the market study too, and records
        every request it sent (INTEGRATION-extras §2.2). The run has already ended in its own state here, so nothing
        this raises may change it or skip the close: the study's budget stop (§16.6), which the delivering path lets
        through, is only logged, by type, like any other failure. A cancel still reaches the caller, after the close."""
        task, handle.market = handle.market, None
        if task is None:
            return
        try:
            got = await task.stop()
        except Exception as exc:        # noqa: BLE001 — see the docstring; BudgetExceeded included
            log.info("run %s: stopping the market study ended with %s", ctx.run_id, type(exc).__name__)
            return
        extras.record_sources(ctx, got.sources)

    @staticmethod
    def _log_finish(ctx: Ctx) -> None:
        """The operator's line for the run's extras (moderation §4 E): counts only, never a string the check held back."""
        mod = ctx.moderation.meta() if ctx.moderation is not None else None
        log.info("run %s extras: moderation=%s withheld=%d extras_failed=%d", ctx.run_id,
                 "off" if mod is None else "complete" if mod.get("complete") else "incomplete",
                 int(mod.get("flagged", 0)) if mod else 0, ctx.extras_failed)

    @staticmethod
    def _record_sources(ctx: Ctx) -> None:
        """The three provenance seams (plan workstream D) into this run's ``sources`` table: every answer the gateway
        gives, every query the free search answers, every search the provider runs for the model."""
        ctx.gw.on_fetch = ctx.record_fetch
        web = getattr(ctx.sources, "web", None)      # a stand-in for the free tiers need not carry a search at all
        if web is not None:
            web.on_search = ctx.record_free_search
        ctx.llm.provenance_sink = ctx.record_paid_search

    async def _close(self, handle: RunHandle, ctx: Ctx) -> None:
        """Close what the run opened — once each, all of them, in this order: the browser tier's listeners (no await,
        so nothing can interrupt it), the gateway, the free tiers, the provider client, which holds the client's key
        and its sockets (REVISION 6). The awaits run as ONE task this method waits on through a shield: a second
        cancel — a double POST, the supervisor's net — cannot cut the sequence short and skip a close. Afterwards the
        first close that failed ends the run's task with its failure, as an unshielded close always did, and the
        supervisor reads it by type; a cancel that arrived mid-close is raised again once everything is closed."""
        handle.closing = True
        try:
            if ctx.gw.scraper is not None:
                ctx.gw.scraper.shutdown()
        except Exception as exc:        # the gateway's own close tries again; the closes below must run regardless
            log.warning("run %s: stopping the browser tier failed with %s", ctx.run_id, type(exc).__name__)
        closing = asyncio.ensure_future(self._teardown(ctx))
        interrupted = False
        while not closing.done():
            try:
                await asyncio.shield(closing)
            except asyncio.CancelledError:
                interrupted = True
        failure = None if closing.cancelled() else closing.result()
        if failure is not None:
            raise failure
        if interrupted or closing.cancelled():
            raise asyncio.CancelledError

    @staticmethod
    async def _teardown(ctx: Ctx) -> Exception | None:
        """Every close, whatever the one before it did; the first failure is returned for :meth:`_close` to raise, any
        later one is logged by type — never by message, which can quote a page or an address."""
        first: Exception | None = None
        # the extras' one client is not one of the free tiers' (INTEGRATION-extras §6): it is closed on its own
        steps = [("gateway", ctx.gw.aclose), *([("free tiers", ctx.sources.aclose)] if ctx.sources else []),
                 *([("jev client", ctx.jev.aclose)] if ctx.jev else []),
                 ("extras client", lambda: extras.close_run(ctx)), ("provider client", lambda: aclose_llm(ctx.llm))]
        for what, close in steps:
            try:
                await close()
            except Exception as exc:
                if first is None:
                    first = exc
                else:
                    log.warning("run %s: closing the %s failed with %s", ctx.run_id, what, type(exc).__name__)
        return first

    # ── the loop ─────────────────────────────────────────────────────────────

    async def _execute(self, handle: RunHandle, ctx: Ctx, website: str, options: RunOptions) -> None:
        s, store, run_id = self.s, self.store, ctx.run_id
        # a run that continues a stopped one starts from that run's approved model and plan and carries what it judged:
        # nothing is read, planned or looked up a second time (continuation.py). None for every other run
        resume = continuation.load(store, run_id)
        standing = watch.standing_id(store, run_id)     # the standing scout that started this run, "" for any other
        if standing:
            ctx.emit("info", "Standing scout run, under the ceilings you approved.")
        ctx.emit("stage", f"Continuing run {resume.continues} — its approved model and plan are used again" if resume
                 else "Understanding the seller — reading their own website", stage="understand")
        pages, cut = ([], False) if resume else await _in_time(ctx, crawl_seller(ctx, website), [])
        if cut:
            raise LLMUnavailable(_NOT_READ_IN_TIME[s.visitor])
        if not resume and not pages[0].ok:
            raise LLMUnavailable(f"Could not read {website}: {pages[0].outcome} {pages[0].detail}".strip())
        model, cut = (resume.model, False) if resume else await _in_time(
            ctx, derive_product_model(ctx, website, pages, options), None)
        if cut:
            model = model_without_playbook(ctx)     # read and paid for: the clock costs the playbook only
            if model is None:
                raise LLMUnavailable(_NOT_READ_IN_TIME[s.visitor])
        # a public scout's content check (moderation §4; None for every other run, and offline)
        ctx.moderation = extras.moderation_run(ctx)
        await self._store_shown(ctx, model_json=model)
        await self._screen_playbook(ctx)
        ctx.emit("model", f"Product Model derived for {model.seller_name}: {model.offer.value}",
                 stated=sum(1 for f in [model.offer, model.category] if f.status == "stated"))
        # the understanding gate (ledger Ruling 66(a)), before anything is searched: a visitor's scout stops on it, an
        # operator's run is warned ahead of its review pause and goes on
        stop = None if resume else gate(model)
        if stop is not None:
            if s.visitor:
                self._stop_at_gate(ctx, stop)
                return
            ctx.emit("warn", GATE_WARNINGS[stop], gate=stop)

        if options.review and not resume:
            edits = await self._await_user(handle, ctx, "model",
                                           "Here is what I read from your site. I marked what I inferred. Correct me, then continue.")
            # a deletion rewrites the run row while the run waits: what was read before the wait is read again
            options = RunOptions.model_validate(store.get_run(run_id)["options"])
            # what the seller corrected (the model, or the playbook it is drawn from) is what the search reads
            # and what later runs start from (docs/adr/0011 §9)
            settled = settle_model(ctx, model, edits)
            if settled is not model:
                model = settled
                await self._store_shown(ctx, model_json=model)
            if edits.get("options"):
                options = options.model_copy(update=edits["options"])
                self._apply_envelope(ctx, options)

        # what was erased or deleted while the site was being read is not searched for either
        model = self._as_handed(run_id, "model_json", model)
        options = self._as_handed(run_id, "options_json", options)
        model = scoutbrief.sized(model, options.size_band)  # a size the seller chose; model_json stays as read
        ruled = rules.active(store, s, website)     # what the seller switched on; nothing for a public scout
        goal = compile_goal(model, ruled.options(options), default_n=s.default_n_leads, max_n=s.max_n_leads,
                            people=s.people)
        ruled.settle(goal, options)
        rejected: list[Rejected] = []
        # the seller's own domain, plus the companies the workspace remembers: every discovery path asks this set first
        known = watch.known_companies(store, ctx.s, options, model.seller_domain, standing)
        # before anything is asked of ``known``: what the stopped run judged is not "already delivered" to the run that
        # carries it; what it found and never read is this run's to read first
        held_over = resume.take_up(known) if resume else []
        if resume:      # what the seller has chosen since that run: exclusions, lists, rules and marks
            held_over = resume.as_chosen_now(store, ctx.s, options, goal, ruled, held_over, rejected)
        await self._store_shown(ctx, goal_json=goal)
        store.update_run(run_id, stage="plan")
        ctx.emit("stage", "Planning — and probing cheaply before committing", stage="plan")
        # the discovery ladder: free sources first, the client's key last (docs/adr/0010)
        disc = Discovery(ctx, goal, model, known, rejected)
        # preparing the free sources costs a model call: a continuing run makes it only if it has to search again
        clock_hit = False if resume else (await _in_time(ctx, disc.prepare(), None))[1]
        erasures = history.erasure_mark(store)      # what was read before an erasure is not remembered after it
        plan = resume.plan if resume else build_plan(
            goal, model, s.candidate_multiplier, universe_sources=disc.describe_sources(),
            free_first=disc.has_free_tiers, profile_lookup=s.linkedin_lookup, people=s.people, visitor=s.visitor,
            people_broker=_broker_name(ctx), jev=ctx.jev is not None)
        disc.keyed_before = keyed_asked(plan.asked)
        await self._store_shown(ctx, plan_json=plan)
        for note in goal.assumptions:
            ctx.emit("info", f"Assumption: {note}")

        # a continuing run holds the targets given by address already, and looks up only the names not looked up yet
        listed, names = companies_from_target_list(goal, set() if resume else known)
        listed = [] if resume else listed
        plan.targets_left = [n for n in names if not resume or n in plan.targets_left]
        done = [n for n in names if n not in plan.targets_left]
        angles = _first_angles(ctx, goal, plan, ruled.angles(goal))
        # the targets the seller wrote by name are looked up one by one: the probe takes the first few, the search the rest
        first = plan.targets_left[:_PROBE_SAMPLE]
        looked_up = done + first
        named, cut = (await self._discover(ctx, disc.resolve_named(first), known, rejected)
                      if first else ([], False))
        self._looked_up(plan, first, rejected)
        clock_hit |= cut
        probe, cut = (held_over, False) if resume else await self._discover(
            ctx, disc.wave(0, angles[:1], need=_PROBE_SAMPLE), known, rejected)
        clock_hit |= cut
        await self._note_asked(ctx, plan, disc)
        pool = self._not_erased(listed + named + probe)
        continuation.found(store, ctx.s, run_id, listed)      # what a search returned is already noted (_discover)
        sample = pool[:_PROBE_SAMPLE]
        homes, cut = await _in_time(ctx, together(*(soft_fetch(lambda url: front_page(ctx.gw, url), c.website)
                                                   for c in sample)), [])
        clock_hit |= cut
        scales = (await asyncio.to_thread(ctx.store.estimate_calibration) if ctx.store is not None else (1.0, 1.0))
        probed = _Probe(sampled=len(homes), scales=scales,                   # none sampled where the clock cut the probe
                        usable=[h for h in homes if h.ok and len(h.page.text) >= MIN_READABLE_CHARS])
        paid_ok = ctx.sources.paid_allowed if ctx.sources is not None else True
        plan.preview = self._preview(ctx, goal, model, disc, probed, candidates=len(pool),
                                     queries=len(angles) + math.ceil(len(names) / NAMED_BATCH),
                                     thorough=options.thorough, resume=resume)
        await self._store_shown(ctx, plan_json=plan)
        ctx.emit("plan", plan.preview.narrative, est_cost_eur=plan.preview.est_cost_eur)

        if options.review:
            shown_leads = goal.n_leads
            edits = await self._await_user(handle, ctx, "plan", "This is the plan and what a cheap probe found. Edit or approve.")
            options = RunOptions.model_validate(store.get_run(run_id)["options"])   # as at the first pause
            # the row holds the model as read: the size the seller chose is put back on what the search works from
            model = disc.model = scoutbrief.sized(as_stored(ctx, model), options.size_band)
            patch = edits.get("options") or {}
            if patch:
                options = options.model_copy(update=patch)
                self._apply_envelope(ctx, options)
            ruled = rules.active(store, s, website)     # the pause can last hours: what was switched off or erased is gone
            before, goal = goal, compile_goal(model, ruled.options(options), default_n=s.default_n_leads,
                                              max_n=s.max_n_leads, people=s.people)
            ruled.settle(goal, options)
            if patch or goal != before:         # edited, or a deletion took something the goal was drawn from
                if goal.geographies != disc.goal.geographies:
                    # a different market means different registers and different classes to confirm
                    earlier, disc = disc, Discovery(ctx, goal, model, known, rejected)
                    disc.angles_sent, disc.searched = earlier.angles_sent, earlier.searched     # the probe's
                    disc.unread_told, disc.keyed_before = earlier.unread_told, earlier.keyed_before
                    clock_hit |= (await _in_time(ctx, disc.prepare(), None))[1]
                disc.goal = goal
                held_before = {c.domain for c in pool}
                pool, names, cut = await self._repool(ctx, disc, before, goal, pool, looked_up, known, rejected)
                clock_hit |= cut
                continuation.dropped(store, run_id, held_before - {c.domain for c in pool})
                before_plan, plan = plan, build_plan(
                    goal, model, s.candidate_multiplier, universe_sources=disc.describe_sources(),
                    free_first=disc.has_free_tiers, profile_lookup=s.linkedin_lookup, people=s.people, visitor=s.visitor,
                    people_broker=_broker_name(ctx), jev=ctx.jev is not None)
                plan.asked = before_plan.asked
                plan.targets_left = list(names)
                self._looked_up(plan, looked_up, rejected)
                angles = _first_angles(ctx, goal, plan, ruled.angles(goal))
                # the estimate the seller's edit implies, from what the probe already learned
                plan.preview = self._preview(ctx, goal, model, disc, probed, candidates=len(pool),
                                             queries=len(angles) + math.ceil(len(names) / NAMED_BATCH),
                                             thorough=options.thorough, resume=resume)
                await self._store_shown(ctx, goal_json=goal, plan_json=plan)
                ctx.emit("plan", plan.preview.narrative, est_cost_eur=plan.preview.est_cost_eur)
            if goal.n_leads == shown_leads and plan.preview is not None:
                plan.preview.same_count_at_review = True        # so what it spends calibrates later estimates
                await self._store_shown(ctx, plan_json=plan)

        if ruled.rules:     # ids only: what ``rules.lessons`` reads back for this run
            ctx.emit("rules", f"Rules of yours applied to this run: {len(ruled.rules)}",
                     applied=[rule.id for rule in ruled.rules])

        # the market card's study (INTEGRATION-extras §2.2): only here are the target countries and the register's
        # classes final; it runs beside the studies and the search and is ended at delivery (or by ``_guarded``)
        # Only a public scout's pages show the card and the studies: a seller's own run reads them nowhere, buys neither
        handle.market = None if resume or standing or not s.visitor else self._start_market(ctx, goal, model, disc)

        # ── studies of the market (plan workstream E): once per run, beside the lead search, by the one runner
        # (phiuto.studies). Optional: a failure, a budget or a clock stop costs a study, never the run; a refused key
        # (LLMFatal) still ends it, as anywhere
        studies: dict[str, Study] = dict(resume.studies) if resume else {}
        # a continued run carries the stopped run's studies, and a scout's run is for new companies: neither buys any
        handle.studies = (None if resume or standing or not s.visitor
                          else asyncio.create_task(self._study(ctx, model, goal, studies)))

        # ── find ──
        store.update_run(run_id, stage="find")
        ctx.emit("stage", "Searching — companies flow individually through the spine", stage="find")
        # Thorough search IS the metered search, run longer: ``PHIUTO_PAID_SEARCH=never`` is the operator's word that
        # nothing on the client's key may buy a search, and an option the client set cannot overrule it (it used to).
        if options.thorough and not paid_ok:            # ``paid_ok``: Sources.paid_allowed, read for the preview above
            ctx.emit("info", "Thorough search was skipped: paid search is switched off (PHIUTO_PAID_SEARCH=never).")
        elif options.thorough and not ctx.llm.meter.exhausted:
            if too_dear := _thorough_too_dear(ctx, goal, model):
                ctx.emit("warn", too_dear)
                if _THOROUGH_NOT_RUN not in plan.preview.narrative:      # the estimate could not know yet
                    plan.preview.narrative += " " + too_dear
                    await self._store_shown(ctx, plan_json=plan)
            else:
                # a visitor's scout never runs it (Ruling 12), and never names a provider if it one day does (Ruling 20)
                ctx.emit("stage", "Thorough search — a long-running agentic search builds the universe (minutes)"
                         if s.visitor else
                         "Thorough search — OpenAI's long-running agentic search builds the universe (minutes)",
                         stage="find")
                found_deep, cut = await _in_time(ctx, deep_seed(ctx, goal, model, known, rejected), [])
                disc.searched = True
                clock_hit |= cut
                pool = pool + found_deep
                continuation.found(store, ctx.s, run_id, found_deep)
        rest = [name for name in names if name not in looked_up]      # the named targets the probe did not come to
        if rest:
            named, cut = await self._discover(ctx, disc.resolve_named(rest), known, rejected)
            clock_hit |= cut
            pool = pool + named
            self._looked_up(plan, rest, rejected)
            await self._store_shown(ctx, plan_json=plan)
        if resume:      # the plan pause and the probe were waits: an erasure made meanwhile must hold
            pool = resume.reread(store, run_id, pool, ctx.s, options, goal, ruled, rejected)
            studies = dict(resume.studies)
        # what sources yielded in this website's earlier runs (docs/adr/0029); empty changes nothing
        past = history.source_history(store, ctx.s, website, target_countries(goal.geographies),
                                      multiplier=s.candidate_multiplier)
        supply = YieldEstimator(prior_rate=past.prior_rate or 1.0 / max(1, s.candidate_multiplier),
                                learned=past.prior_rate is not None)
        state = _FindState(goal=goal, model=model, rejected=rejected, candidates=len(pool), people=s.people,
                           studies=studies, supply=supply, known=known, calls=handle.calls, time_hit=clock_hit,
                           ruled=ruled)
        if resume:
            resume.leads = [lead for lead in resume.leads if not memory.is_erased_company(
                store, memory.company_key(lead.company.domain), lead.company.name)]
            resume.seed(state)
            state.carried = state.counted      # one per corporate group: the carried leads' groups are in by now
        covered, uncovered = disc.coverage()
        state.register = {"register_count": disc.register_total, "countries": covered, "uncovered": uncovered,
                          "narrowed": bool(disc.areas) and "SE" in covered}
        if resume and disc.register_total is None:      # not asked again: the stopped run's count, for the same market
            state.register.update(resume.counted_before(disc.countries, goal.geographies, bool(disc.areas)))
        handed: list[Company] = []      # every company the spine is given, for what each source yielded
        excl = Exclusions(goal)
        termination = "goal_satisfied"
        # R3: every question this run has put to the search, so none is put twice; what was offered and not sent waits.
        # A continued run's probe was the stopped run's
        asked_angles = ([a for a in plan.asked if not a.startswith(KEYED_ASKED)] if resume
                        else list(disc.angles_sent))
        wave, queue, pending_angles = 1, pool, [a for a in angles if a not in asked_angles]
        goal_carried = resume is not None and state.counted >= goal.n_leads     # nothing left to read or look for
        if goal_carried:        # what was found and is not read is still listed, and counted where it came from
            held = self._not_erased(queue)
            count_candidates(state.source_candidates, held)
            why = f"Not attempted — {self._why_not(ctx, state)}."
            state.rejected.extend(Rejected(company_name=c.name, domain=c.domain, reason_code="not_attempted",
                                           stage="queue", reason=why) for c in held)
            queue = []
        avoid: list[str] = []           # D5: what the previous wave got wrong, for this wave's paid search brief
        policy = self._policy(ctx, plan, goal, state.carried)
        first_gain = 0
        held_waves = 0      # a wave that only reads what a stopped run had found is no search wave to the evaluator
        while True:
            mark = len(rejected)
            counted_before, named_before, fit_before_wave = state.counted, state.named, state.fit_count
            searches_before = self._searches(ctx, state)
            # the approved playbook's recipes enter the FREE tiers first (docs/adr/0011 §9): its verified
            # list pages are mined and its queries queued for the operator's search — the paid rung,
            # which only ever runs for a shortfall, would otherwise be the only place a recipe could run
            # a continuation reads what the stopped run had found before it pays to find more
            reading_held = resume is not None and wave == 1 and (bool(queue) or goal_carried)
            held_waves += reading_held
            urls, recipe_queries = ([], []) if reading_held else playbook_sources(ctx, wave)
            if resume is not None and not reading_held and not resume.prepared:
                resume.prepared = True
                state.time_hit |= (await _in_time(ctx, disc.prepare(), None))[1]
            if wave == 1 and past.list_pages and not reading_held:     # pages that paid before, first
                mined, cut = await self._discover(ctx, disc.mine_many(
                    list(past.list_pages), why="On a list page that yielded leads in an earlier run",
                    tier="proven list page"), known, rejected)
                state.time_hit |= cut
                queue = queue + mined
                ctx.emit("info", f"{len(past.list_pages)} list page(s) that yielded leads before mined first",
                         list_pages=len(past.list_pages), candidates=len(mined))
            if urls or recipe_queries:
                disc.add_queries(recipe_queries)
                mined, cut = await self._discover(ctx, disc.mine_many(urls), known, rejected)
                state.time_hit |= cut
                queue = queue + mined
                ctx.emit("info", f"Playbook · wave {wave}: {len(urls)} verified list page(s) mined, "
                                 f"{len(recipe_queries)} recipe quer{'y' if len(recipe_queries) == 1 else 'ies'} "
                                 "queued for the free search", wave=wave, list_pages=len(urls), queries=len(recipe_queries))
            read_by_origin = _plus(past.assessed, state.origin_assessed)
            if s.source_bandit and read_by_origin and (wave > 1 or past.assessed):
                # the paid search is spent on the angles whose kind of company has counted most so far (D10), in earlier
                # runs too; seeded from the run, so the same run asks the same questions in the same order
                bandit = SourceBandit(random.Random(zlib.crc32(f"{run_id}:{wave}".encode())))
                pending_angles = bandit.rank(pending_angles, angle_origin, read_by_origin,
                                             _plus(past.counted, state.origin_counted))
            if resume:      # what the stopped run never came to ask goes before anything newer
                pending_angles = sorted(pending_angles, key=lambda a: a not in angles)
            if not reading_held and (pending_angles or disc.has_free_tiers):
                multiplier = (state.supply.multiplier(s.candidate_multiplier) if s.adaptive_supply
                              else s.candidate_multiplier)
                need = max(0, (goal.n_leads - state.counted) * multiplier - len(queue))
                disc.found_names = self._names_found(ctx, state, queue)
                searched, cut = await self._discover(ctx, disc.wave(wave, pending_angles, need, avoid=avoid),
                                                     known, rejected)
                state.time_hit |= cut
                queue = queue + searched
                asked_angles += [a for a in disc.angles_sent if a not in asked_angles]
                await self._note_asked(ctx, plan, disc)
            # a wave that was supplied (a list page, a register's buffer, a keyed search, the queue) is not blind
            blind = not queue and self._all_failed(ctx, state, searches_before)    # its own, before any company is read
            state.candidates = len(known) - 1
            queue = self._not_erased(queue)
            handed += queue
            fit_before = state.fit_count
            await self._process_wave(ctx, state, excl, queue)
            # docs/adr/0019: what fit shapes the next wave — but a wave that ends the run has no next one to shape
            ending = (state.counted >= goal.n_leads or state.time_hit or ctx.out_of_time or state.budget_hit
                      or ctx.llm.meter.exhausted or state.fatal is not None)
            await _in_time(ctx, disc.adapt(wave, queue, state.leads, state.rejected, finishing=ending), None)
            self._snapshot(ctx, state, termination="", final=False)
            if state.fatal is not None:
                # the key was refused or the project is out of quota (Q1 item 3): no call of this run can succeed,
                # so it ends ``failed`` with the error's own (public-safe) words, never ``done`` with "diminishing returns"
                raise state.fatal
            if handle.studies is not None and handle.studies.done():
                handle.studies.result()     # a refused key met by a study ends the run too, before more is spent
            if wave == 1:
                first_gain = state.counted - counted_before
            decision = evaluate(WaveSnapshot(
                wave=wave - held_waves, max_waves=s.max_waves, n=goal.n_leads, counted=state.counted,
                counted_before=counted_before,
                fit_count=state.fit_count, fit_before=fit_before, assessed=state.assessed, candidates_new=len(queue),
                blind=blind,
                time_hit=state.time_hit, out_of_time=ctx.out_of_time, budget_hit=state.budget_hit,
                meter_exhausted=bool(ctx.llm.meter.exhausted), spent_eur=ctx.llm.meter.total_eur,
                budget_eur=float(getattr(ctx.llm.meter, "budget_eur", 0.0) or 0.0), elapsed_s=ctx.elapsed,
                max_s=ctx.max_minutes * 60, named=state.named, named_before=named_before,
                routes=sum(1 for lead in state.leads if lead.person and lead.person.contact_route),
                first_gain=first_gain, rejections=bucket_counts(rejected[mark:], goal)), policy)
            # a wave that found nothing has been to every source; one the registers filled has asked no search
            if (decision.stop and decision.termination == DIMINISHING and queue and wave - held_waves < s.max_waves
                    and disc.search_untried()):
                decision = Decision(False, diagnosis=decision.diagnosis)
            # counts and enums only, to the operator's ledger (an event kind a visitor's stream never carries)
            ctx.emit("evaluation", f"Wave {wave}: {'stop' if decision.stop else 'go on'}"
                                   + (f" ({decision.termination}{', ' + decision.note if decision.note else ''})"
                                      if decision.stop else ""),
                     wave=wave, counted=state.counted, fits=state.fit_count - fit_before_wave,
                     deficits=[d.kind for d in decision.diagnosis])
            if decision.stop:
                termination = decision.termination or termination
                state.stop_note = _EARLY_STOPS.get(decision.note, "")
                break
            wave += 1
            avoid = rejection_digest(rejected[mark:], goal) if s.rejection_replan else []
            # R1: what the evaluator found wrong with this wave decides which families the next one draws from
            nxt = plan_next(decision.diagnosis) if s.deficit_replan else plan_next(())
            avoid = merge_avoid(avoid, nxt.avoid_extra)
            if avoid:
                ctx.emit("info", f"Re-planning with {len(avoid)} correction{'' if len(avoid) == 1 else 's'} "
                                 "from the candidates the last wave turned away", wave=wave, corrections=len(avoid))
            # the good matches a lookalike angle starts from: without people, every company that fits is one
            found = [l.company.name for l in state.leads
                     if l.person or (not s.people and l.status == "company_only")][:6]
            templated = seed_angles(goal, model, wave=wave, found=found, kinds=nxt.kinds)
            if resume and not dedupe_angles(templated, asked_angles):   # the stopped run asked these: the next families
                templated = seed_angles(goal, model, wave=wave + 1, found=found)
            if s.llm_angles and templated:
                # R2: a fast-model proposal replaces the templates when it has valid, new angles; never more of them
                proposed, _cut = await _in_time(
                    ctx, propose_angles(ctx, goal, model, decision.diagnosis, found, asked_angles,
                                        turned_away=bucket_counts(rejected[mark:], goal), paid=disc.paid_families(),
                                        themes=[t.theme for study in studies.values() for t in study.themes]), [])
                if proposed:
                    templated = proposed[:max(1, len(templated))]
                    ctx.emit("info", f"Wave {wave}: {len(templated)} proposed search angle"
                                     f"{'' if len(templated) == 1 else 's'}", wave=wave, proposed=len(templated))
            unsent = [a for a in pending_angles if a not in asked_angles]     # the shortfall did not reach them
            pending_angles = playbook_angles(ctx, goal, wave, found) + templated
            if s.angle_dedupe:
                pending_angles = dedupe_angles(pending_angles, [*asked_angles[-_ASKED_WINDOW:], *unsent])
            pending_angles += [a for a in unsent if a not in pending_angles]
            queue = []
            ctx.emit("replan", f"{state.counted} of {goal.n_leads} so far — re-planning: wave {wave} looks in new places "
                               "rather than asking the same question again.", wave=wave)

        # a scout asks the same first questions every time, so its first search coming up empty is ordinary: only when the
        # re-planned one found nobody either is there nobody new
        state.nothing_new = bool(standing) and not handed
        # a short result is blamed on the market only when the run's own searching and reading mostly worked
        if (termination in ("diminishing_returns", "unattainable_within_constraints")
                and (blind or self._mostly_ours(ctx, state))):
            termination, state.stop_note = "error", ""

        # ── deliver ──
        store.update_run(run_id, stage="deliver")
        ctx.emit("stage", "Delivering — confidence, routing and an evidence-bound approach per lead", stage="deliver")
        leads = self._roll_up_groups(ctx, state, rank(state.leads))
        state.leads = leads     # one lead per group from here on: what any write of this run stores
        # the top n + 3 get an approach: the leads with a named person — or, in a run that collects no
        # names, every company that fits, as a company-level brief with no opener
        eligible = [l for l in leads if (l.person is not None if s.people else l.status != "undecidable")]
        # V5: a draft only for what is delivered — the goal and the slack the admission gate allows (legacy: three more)
        # a carried lead keeps the approach the stopped run wrote for it
        to_draft = [l for l in eligible[: goal.n_leads + (max(1, s.deep_slack) if s.draft_cap else 3)]
                    if l.approach is None]
        if not ctx.llm.meter.exhausted:
            try:
                refused, cut = await self._draft(ctx, to_draft, model, goal)
            finally:    # however drafting ends, and before anything after it can: the drafts paid for are stored
                self._write_live(ctx, state)
            if refused is not None or cut:
                timed = cut or isinstance(refused, OutOfTime)       # the clock, not money (L1 review I-2)
                ctx.emit("warn", (f"This scout's {'time ' if timed else ''}limit was reached while drafting approaches — "
                                  "the remaining companies are delivered without one.") if s.visitor else
                                 f"{'Wall-clock' if timed else 'Budget'} ceiling reached while drafting approaches — "
                                 "remaining leads are delivered without a draft.")
                if termination == "goal_satisfied" and state.counted < goal.n_leads:
                    termination = "wall_clock_ceiling" if timed else "budget_ceiling"
        if handle.studies is not None:      # before the content check and the final write, which both carry them
            await handle.studies
            handle.studies = None
        apply_capacity(leads, goal.capacity_per_week)
        rank(leads)
        if handle.market is not None:
            # the scout's own sentence counts what this result delivers (marketsize §4). Ends
            # by the study's own deadline; only the run's budget stop is raised, and that one ends the run
            # cleared only after the wait: a cancel mid-wait leaves it set, so _stop_market still stops the study
            got, cut = await _in_time(ctx, handle.market.result(), None, grace_s=_DELIVERY_GRACE_S)
            if cut:
                got = await handle.market.stop()
            handle.market = None
            extras.record_sources(ctx, got.sources)
            state.market = got.market_with_scout(state.counted, state.fetched_ok)
        if ctx.moderation is not None:      # moderation §4 C: every lead as delivered, before the final write
            await self._moderate(ctx, {"result": {"leads": [l.model_dump() for l in leads],
                                                  "studies": {k: v.model_dump() for k, v in state.studies.items()}}})
        _write_again(run_id, lambda: self._snapshot(ctx, state, termination=termination, final=True))
        # the result is stored, so the run is delivered: nothing from here on may end it any other way
        try:
            # before "done": whoever sees it can rely on the memory
            memory.remember_delivery(store, ctx.s, run_id, continuation.to_remember(store, leads))
            fit, missed = judged(leads, rejected)
            # a continuation and a standing scout's run do a part of what their plan counted on: they price nothing
            history.record_run(store, ctx.s, run_id, plan=plan, termination=termination, reviewed=options.review,
                               countries=target_countries(goal.geographies), companies=handed, leads=leads, fit=fit,
                               missed=missed, lines=ctx.llm.meter.lines, failed=handle.calls.failed,
                               assessed=state.assessed, fits=state.fit_count, ledger=disc.ledger,
                               erased_since=erasures, proven=disc.looked_at(past.list_pages),
                               partial=resume is not None or bool(standing))
        except Exception as exc:        # noqa: BLE001 — by type: its message can quote a delivered row
            log.error("run %s: what it delivered was not remembered whole: %s", run_id, type(exc).__name__)
        try:
            _write_again(run_id, lambda: store.update_run(run_id, status="done", stage="done"))
        except Exception as exc:        # noqa: BLE001
            log.error("run %s: it delivered, and that could not be written: %s", run_id, type(exc).__name__)
        # the proposals' previews count this run's result too. In a thread: it parses the results of many runs. The run
        # is delivered, so a cancel that comes now ends the wait and not the run
        with suppress(asyncio.CancelledError):
            await asyncio.to_thread(rules.propose_quietly, store, ctx.s, website)
        result = state.result
        ctx.flush_sources()             # the fetch totals, exact, before the event that ends the stream
        ctx.emit("done", result.gap_report.narrative if result and result.gap_report else "Done.",
                 cost_eur=ctx.llm.meter.total_eur, seconds=round(ctx.elapsed))

    def _as_handed(self, run_id: str, column: str, value: _T) -> _T:
        """``value``, which the engine holds in memory and searches with, as an erasure or a deleted document since it was
        read leaves it (``Store.as_handed``, which also does this to everything the run writes)."""
        held = value.model_dump()
        left = self.store.as_handed(run_id, column, held)
        if left == held:
            return value
        try:
            return type(value).model_validate(left)
        except ValueError as exc:       # as ``as_stored``: the run goes on with what it holds, and writes without it
            log.error("what a run holds could not be cleared: %s", type(exc).__name__)
            return value

    def _not_erased(self, companies: list[Company]) -> list[Company]:
        """Without the companies that are somebody an erasure is about, before anything of theirs is read. Nothing is
        said of it: a count or a line would point at the person."""
        return [c for c in companies if not memory.is_erased_find(self.store, c.name, c.domain)]

    def _preview(self, ctx: Ctx, goal: GoalSpec, model: ProductModel, disc: Discovery, probed: _Probe, *,
                 candidates: int, queries: int, thorough: bool = False,
                 resume: continuation.Resume | None = None) -> PlanPreview:
        """The estimate ``goal`` implies, read off what the probe learned: no search and no model call. A run that
        continues another is estimated for what is left of the goal."""
        s = self.s
        usable = probed.usable
        fit_hits = sum(screen_fit(goal, model, urlparse(h.final_url).hostname or "", h.page.text, h.page.lang)
                       for h in usable)
        with_people = sum(1 for h in usable if any(site_map(h.page).get(k) for k in ("team", "contact", "about")))
        # the studies' provider searches in the estimate (review B5-1 M-8): what the run's sources let them buy
        free_web, paid_ok = ((ctx.sources.free_search is not None, ctx.sources.paid_allowed) if ctx.sources is not None
                             else (False, True))
        cost_scale, time_scale = probed.scales
        keyed = ctx.sources.keyed if ctx.sources is not None and paid_ok and not s.visitor else None
        too_dear = _thorough_too_dear(ctx, goal, model) if thorough and paid_ok else ""
        note = unpriced_search(keyed.names if keyed else [],
                               min(keyed.most_eur, ctx.llm.meter.budget_eur) if keyed else 0.0,
                               thorough and paid_ok and not too_dear, people_data=_broker_name(ctx))
        note += too_dear + " " if too_dear else ""
        money = ctx.llm.meter.budget_eur - ctx.llm.meter.total_eur      # what the ceiling leaves for all of this
        if resume:      # ``candidates``: what the stopped run found and never read
            return preview_of_remainder(
                goal, carried=resume.counted(s.people), held=candidates,
                undrafted=sum(lead.approach is None and (lead.person is not None if s.people
                                                         else lead.status != "undecidable") for lead in resume.leads),
                candidate_multiplier=s.candidate_multiplier, free_seed=disc.has_free_tiers, people=s.people,
                cost_scale=cost_scale, time_scale=time_scale, note=note, budget_eur=money)
        return preview_from_probe(goal, candidates, probed.sampled, len(usable), with_people,
                                  s.candidate_multiplier, queries,
                                  universe_note=disc.universe_note(), free_seed=disc.has_free_tiers,
                                  people=s.people, visitor=s.visitor, free_web=free_web,
                                  company_pages=s.linkedin_company_lookup,
                                  study_cap=s.study_paid_cap if paid_ok else 0,
                                  # the operator's Reddit app answers the study with no search bought
                                  reddit_api=RedditConfig.from_settings(s) is not None and not s.offline,
                                  fit_hits=fit_hits, fit_screened=len(usable),
                                  cost_scale=cost_scale, time_scale=time_scale, note=note,
                                  max_waves=s.max_waves, budget_eur=money)

    async def _note_asked(self, ctx: Ctx, plan: Plan, disc: Discovery) -> None:
        """The questions a paid search has answered, kept with the plan once what they found is kept too."""
        new = [a for a in disc.answered if a not in plan.asked]
        if new and not ctx.s.visitor:       # a public scout is never continued
            plan.asked = [*plan.asked, *new]
            await self._store_shown(ctx, plan_json=plan)

    @staticmethod
    def _looked_up(plan: Plan, names: list[str], rejected: list[Rejected]) -> None:
        """``names`` are done with, but for those there was no time or money to look up: they stay to be looked up."""
        waiting = {r.company_name for r in rejected if r.reason_code == "not_attempted" and not r.domain}
        plan.targets_left = [n for n in plan.targets_left if n not in names or n in waiting]

    def _names_found(self, ctx: Ctx, state: "_FindState", queue: list[Company]) -> Iterator[str]:
        """The companies the run has, for a paid search not to return them again: the leads first, then what waits to
        be read, then the latest turned away. A public scout names none it may not show. One at a time: a search is told
        the first few only, so only those are asked of the erasure list, however long the run has grown."""
        found = itertools.chain(
            ((l.company.name, l.company.domain) for l in state.leads),
            ((c.name, c.domain) for c in queue
             if not ctx.s.visitor or c.register_name or not namesafe.looks_personal(c.name, c.domain)),
            ((r.company_name, r.domain) for r in reversed(state.rejected)
             if r.domain and (not ctx.s.visitor or self._listed(r, state))))
        told: set[str] = set()
        for name, domain in found:
            if name not in told and not memory.is_erased_find(self.store, name, domain):
                told.add(name)
                yield name

    async def _discover(self, ctx: Ctx, wave: Awaitable[list[Company]], known: set[str],
                        rejected: list[Rejected]) -> tuple[list[Company], bool]:
        """One discovery step under the run's wall clock (Q1 item 11). Where the clock cuts it, whatever it had already
        taken in is recorded as not attempted: its domain is known from then on, so it would otherwise be in no list."""
        before = set(known)
        found, cut = await _in_time(ctx, wave, [])
        continuation.found(self.store, ctx.s, ctx.run_id, found)
        if cut:
            _budget, clock = _CEILINGS[self.s.visitor]
            listed = {r.domain for r in rejected}
            for domain in sorted(known - before - listed - _NOT_A_COMPANY_SITE - set(DENY_HOSTS)):
                if memory.is_erased_find(self.store, domain, domain):
                    continue            # not even by its address (:meth:`_not_erased`)
                rejected.append(Rejected(company_name=domain, domain=domain, reason_code="not_attempted", stage="clock",
                                         reason=f"Not attempted — {clock} was reached during the search."))
        return found, cut

    async def _repool(self, ctx: Ctx, disc: Discovery, before: GoalSpec, goal: GoalSpec, pool: list[Company],
                      looked_up: list[str], known: set[str],
                      rejected: list[Rejected]) -> tuple[list[Company], list[str], bool]:
        """``(candidates, named targets, cut)`` under the goal the seller approved at the plan pause. Of what the probe
        found, those of a market that was taken out go, as do the newly excluded and the targets no longer listed; newly
        named targets are looked up, as many as the probe takes (``looked_up``: the names done so far, added to here)."""
        if not set(before.geographies) <= set(goal.geographies):
            known.difference_update(c.domain for c in pool if c.origin != "seller_list")
            pool = [c for c in pool if c.origin == "seller_list"]
        every, names = companies_from_target_list(goal, set())
        targets = {c.domain for c in every} | {n.casefold() for n in names}
        excl = Exclusions(goal)
        kept: list[Company] = []
        for company in pool:
            if company.origin == "seller_list" and not ({company.domain, company.name.casefold()} & targets):
                continue
            reason = excl.hit(company.name, company.domain, orgnr=company.orgnr)
            if reason:
                rejected.append(Rejected(company_name=company.name, domain=company.domain,
                                         reason_code="excluded_by_seller", stage="plan", reason=reason))
                continue
            kept.append(company)
        listed, _ = companies_from_target_list(goal, known)
        fresh = [n for n in names if n not in looked_up][:_PROBE_SAMPLE]
        cut = False
        if fresh:
            found, cut = await self._discover(ctx, disc.resolve_named(fresh), known, rejected)
            listed += found
            looked_up += fresh
        return listed + kept, names, cut

    # What became of each company the run turned away, by the stage its row records — the one classification behind
    # "most of what it tried failed on our side":
    #   judged   its site was looked at and ruled on: "website" (no usable company site, or excluded by the seller),
    #            "criteria" (a failed hard criterion) and "rule" (a rule the seller switched on turned it away, on its
    #            site or on the facts on file). Every lead was judged too
    #   ours     not read, through a failure of ours: "fetch_failed" (the fetch gave out) and "internal_error"
    #   theirs   "ai_preference": the site asks not to be read by AI systems — tried, no judgement, no fault of ours
    #   neither  never read or never finished, so not among what was tried: "queue", "clock", "budget", "fatal"; set
    #            aside by its name or address ("seed", "register", "plan"); one company once ("dedupe", "group")
    _OUR_FAULT_STAGES = ("fetch_failed", "internal_error")
    _TRIED_NO_FAULT_STAGES = ("website", "criteria", rules.RULE_STAGE, "ai_preference")

    @staticmethod
    def _searches(ctx: Ctx, state: "_FindState") -> tuple[int, int]:
        """The searches (free, keyed, paid) and register reads the run has made to find companies, and how many of them
        failed."""
        sources = getattr(ctx, "sources", None)
        web, keyed = getattr(sources, "web", None), getattr(sources, "keyed", None)
        failed = getattr(web, "failures", 0) + getattr(keyed, "failures", 0)
        return (sum(state.calls.made[seam] for seam in _DISCOVERY_SEAMS) + getattr(web, "used", 0)
                + getattr(keyed, "answered", 0) + getattr(keyed, "failures", 0),
                sum(state.calls.failed[seam] for seam in _DISCOVERY_SEAMS) + failed)

    @staticmethod
    def _paid_search_answered(ctx: Ctx, state: "_FindState") -> bool:
        """Whether a search other than the free one has ever answered in this run: the model's, or a keyed one."""
        keyed = getattr(getattr(ctx, "sources", None), "keyed", None)
        return (getattr(keyed, "answered", 0) > 0
                or any(state.calls.made[seam] > state.calls.failed[seam] for seam in ("seed.search", "seed.deep")))

    def _all_failed(self, ctx: Ctx, state: "_FindState", before: tuple[int, int]) -> bool:
        """Whether everything asked since ``before`` (:meth:`_searches`) failed, so that what was not found is no
        finding. Nothing asked is no failure (every angle a repeat), unless the free search is down and nothing else has
        ever answered."""
        made, failed = (now - then for now, then in zip(self._searches(ctx, state), before))
        if made:
            return failed >= made
        web = getattr(getattr(ctx, "sources", None), "web", None)
        down = web is not None and not web.available and not web.capped
        return down and not self._paid_search_answered(ctx, state)

    def _mostly_ours(self, ctx: Ctx, state: "_FindState") -> bool:
        """Whether most of the run's own work failed: its searches and register reads, or what it tried to read of the
        companies it found (the classification above; a lead whose people search failed is a failure too)."""
        made, failed = self._searches(ctx, state)
        own_leads = [lead for lead in state.leads if not lead.carried]     # this run's own work, not what it carried
        own_rejected = [r for r in state.rejected if not r.carried]
        ours = (sum(r.stage in self._OUR_FAULT_STAGES for r in own_rejected)
                + sum(PEOPLE_SEARCH_FAILED in lead.gaps for lead in own_leads))
        others = (sum(r.stage in self._TRIED_NO_FAULT_STAGES for r in own_rejected)
                  + sum(PEOPLE_SEARCH_FAILED not in lead.gaps for lead in own_leads))
        return failed * 2 > made or ours > others

    async def _draft(self, ctx: Ctx, leads: list[Lead], model: ProductModel,
                     goal: GoalSpec) -> tuple[BudgetExceeded | None, bool]:
        """An approach for each of ``leads``, kept as it arrives: a refused call costs that lead its draft and no other.
        Returns the first refusal, and whether the clock cut the drafting. Nothing is drafting after this returns."""
        refused: list[BudgetExceeded] = []

        async def one(lead: Lead) -> None:
            try:
                lead.approach = await draft_approach(ctx, lead, model, goal, people=self.s.people,
                                                     visitor=self.s.visitor)
            except BudgetExceeded as exc:
                refused.append(exc)

        _done, cut = await _in_time(ctx, together(*(one(lead) for lead in leads)), [], grace_s=_DELIVERY_GRACE_S)
        return (refused[0] if refused else None), cut

    async def _a_persons_own_business(self, ctx: Ctx, state: "_FindState", company: Company) -> bool:
        """Progress Ruling 61 (it replaced Ruling 48's test of the NAME, which dropped every brand — "Pipedrive",
        "Hallsta Verkstad" — before it was read): a visitor's scout reads companies, and a candidate from search, a
        lookalike or a directory can be one person's own business, karin-lindqvist.se. It is left out iff all three
        hold: it came from no register; its name or its domain reads as a person's (``namesafe.looks_personal``);
        and its OWN pages — the home page, then its about, contact and legal pages — state no registered company
        (``namesafe.legal_marker``: a legal form beside its name, a checked organisation number, a VAT or register
        number). Decided after the home fetch and before anything about it is assessed, recorded or emitted. The
        home fetch is the one assessment makes anyway (the run's page cache); only a candidate that reads as a
        person's costs up to three more small pages. Every candidate it lets through is ``cleared``."""
        if company.origin == "register" or company.register_name or not namesafe.looks_personal(company.name,
                                                                                                 company.domain):
            state.cleared.add(company.domain)
            return False

        def states_a_company(fetched: FetchResult) -> bool:
            return fetched.ok and namesafe.legal_marker(fetched.page.text, company.name, company.domain)

        try:
            home = await front_page(ctx.gw, company.website)
            ours = home.ok and (states_a_company(home) or any(
                states_a_company(page) for page in await asyncio.gather(*(ctx.gw.fetch(u)
                                                                          for u in _own_legal_pages(home.page)))))
        except Exception as exc:    # a fetch that fails in an odd way shows no company: left out, like an unread site
            log.error("the company check failed with %s\n%s", type(exc).__name__, failure_frames(exc))
            ours = False
        if ours:
            state.cleared.add(company.domain)
        return not ours

    @staticmethod
    def _listed(rejected: Rejected, state: "_FindState") -> bool:
        """Ruling 61, for the rejected set a visitor reads: a candidate named like a person is listed only once its
        own pages or a register showed it to be a company. Discovery rejects some before any page is read, and
        the queue gives up on others when the goal is met; their names are left out. Brand names are listed."""
        return rejected.domain in state.cleared or not namesafe.looks_personal(rejected.company_name, rejected.domain)

    async def _process_wave(self, ctx: Ctx, state: "_FindState", excl: Exclusions, queue: list[Company],
                            *, retrying: bool = False) -> None:
        # where a candidate came from first, as ever; within an origin the likelier fit first (docs/PIPELINE-STEP-3-4 D3).
        # With Jev on, a register row's fit is judged from its facts first (order only: nobody is dropped by it)
        if self.s.candidate_prior and not retrying:      # a second reading keeps the fit it was given the first time
            asked, _cut = await _in_time(
                ctx, icp_fit_priors(ctx, state.model, state.goal, queue, asked_so_far=state.prior_asked,
                                    turned_away=bucket_counts(state.rejected, state.goal)), 0)
            state.prior_asked += asked
        queue = sorted(queue, key=(lambda c: queue_key(c, _ORIGIN_PRIORITY)) if self.s.candidate_prior
                       else (lambda c: _ORIGIN_PRIORITY[c.origin]))
        if not retrying:                # a second reading is no second candidate
            count_candidates(state.source_candidates, queue)
        sem = asyncio.Semaphore(self.s.company_concurrency)
        priors = [prior_of(c) for c in queue]
        # admission follows the candidates' rank, so which of them are researched does not depend on who finished first
        ceilings = [deep_priority("fit", True, p, people=self.s.people, has_route=True) for p in priors]
        gate = RankedGate(need=state.goal.n_leads - state.counted, slack=self.s.deep_slack, ceilings=ceilings,
                          stopped=lambda: (state.budget_hit or state.time_hit or state.fatal is not None
                                           or ctx.out_of_time)) if self.s.spine_admission else None
        state.gate = gate
        first_lead, first_rejected = len(state.leads), len(state.rejected)
        budget, clock = _CEILINGS[self.s.visitor]
        stopped = _STOPPED[self.s.visitor]
        left_out = state.left_out
        # the companies a failure that passes put down, by domain — whether it was their page that gave out — and each
        # as it was before it was read, for the one more reading they get after the others
        again: dict[str, bool] = {}
        untouched = {} if retrying else {c.domain: c.model_copy(deep=True) for c in queue}

        # shared out before any company starts, by rank, so who gets a second look does not depend on who finished first
        shares = page_shares(self.s.second_look_max - looked_again(ctx).pages, len(queue))

        async def one(order: int, company: Company) -> None:
            held = _Held(gate=gate, sem=sem, order=order, prior=priors[order])
            page_allowance.set(shares[order])
            token = _CURRENT_HELD.set(held)
            await sem.acquire()
            held.sem_held = True
            try:
                if ctx.cancelled:
                    return
                timed = state.time_hit or ctx.out_of_time
                if state.counted >= state.goal.n_leads + 2 or state.budget_hit or timed or state.fatal:
                    if retrying:
                        return          # what its first reading said stands
                    why = self._why_not(ctx, state)
                    state.rejected.append(Rejected(company_name=company.name, domain=company.domain,
                                                   reason_code="not_attempted", stage="queue",
                                                   reason=f"Not attempted — {why}."))
                    return
                # its own cap, and never past the run's wall clock (Q1 item 11): a company whose pages or calls never
                # answer is left out; the others and the run go on
                left = _time_left(ctx)
                cap = asyncio.timeout(min(left, _COMPANY_SECONDS))
                held.cap, held.run_deadline = cap, asyncio.get_running_loop().time() + left
                try:
                    try:
                        async with cap:
                            outcome = await self._process_company(ctx, state, excl, company)
                    except Exception:
                        state.release(company.domain)       # whatever cut it off, it was not delivered (review M-3)
                        raise
                except OutOfTime:
                    if gate is not None:
                        gate.close()                        # nobody waiting for the expensive stage will get it now
                    # a visitor's model clock, which runs out a moment before the run's own (llm.OpenAILLM._deadline):
                    # the scout ran out of time, not money (L1 review I-2)
                    state.time_hit = True
                    state.rejected.append(Rejected(company_name=company.name, domain=company.domain,
                                                   reason_code="not_attempted", stage="clock",
                                                   reason=f"Not finished — {clock} was reached mid-way."))
                    return
                except BudgetExceeded:
                    state.budget_hit = True
                    if gate is not None:
                        gate.close()
                    state.rejected.append(Rejected(company_name=company.name, domain=company.domain,
                                                   reason_code="not_attempted", stage="budget",
                                                   reason=f"Not finished — {budget} was reached mid-way."))
                    return
                except Exception as exc:  # one company's failure stalls one company, not the run
                    if cap.expired():       # cut off by its cap: whatever the cut raised inside, time is what ended it
                        # the run's, where that was all it had at its start — or became all it had while it waited at
                        # the gate, its cap pushed out to the run's own deadline (:meth:`_Held.stretch`)
                        run_clock = left <= _COMPANY_SECONDS or ctx.out_of_time
                        state.time_hit = state.time_hit or run_clock
                        state.rejected.append(Rejected(
                            company_name=company.name, domain=company.domain, reason_code="not_attempted",
                            stage="clock",
                            reason=(f"Not finished — {clock} was reached mid-way." if run_clock else
                                    f"Not finished — reading this company took longer than {_COMPANY_SECONDS:g} "
                                    "seconds, so it was left out.")))
                        return
                    if isinstance(exc, LLMUnavailable) and exc.fatal:
                        # …but a refused key stalls every company (Q1 item 3): not a finding about this one, whose
                        # record says it was not finished; the wave's end fails the run (:meth:`_execute`)
                        state.fatal = state.fatal or exc
                        if gate is not None:
                            gate.close()
                        state.rejected.append(Rejected(company_name=company.name, domain=company.domain,
                                                       reason_code="not_attempted", stage="fatal",
                                                       reason=f"Not finished — {stopped}."))
                        return
                    log.error("company %s failed with %s\n%s", company.domain, type(exc).__name__, failure_frames(exc))
                    if _passes(exc):
                        again[company.domain] = False
                    # our failure, so no finding about the company: never "could not be resolved"
                    state.rejected.append(Rejected(
                        company_name=company.name, domain=company.domain, reason_code="not_attempted",
                        stage="internal_error",
                        reason=f"Not assessed — a fault on our side stopped the reading of this company "
                               f"({type(exc).__name__}). That says nothing about the company."))
                    return
                counted = False
                # the funnel's "Usable website": the site was read, whatever was then decided about the company
                if outcome is not None and company._site_read:
                    state.fetched_ok += 1
                if outcome is None:             # one person's own business: nothing about it is kept (Ruling 61)
                    state.left_out += 1
                elif isinstance(outcome, Rejected):
                    if outcome.stage == "fetch_failed":
                        again[company.domain] = True
                    state.rejected.append(outcome)
                    ctx.emit("rejected", f"{outcome.company_name}: {outcome.reason_code.replace('_', ' ')}",
                             domain=outcome.domain, reason=outcome.reason_code)
                    self._snapshot_soon(ctx, state)     # judged and paid for: a stop now must not have it read again
                else:
                    if ctx.moderation is not None:      # moderation §4 B: the lead's own lines, before it is shown
                        try:
                            await self._moderate(ctx, {"result": {"leads": [outcome.model_dump()]}})
                        except LLMFatal as exc:
                            # a key the content check refuses (decision D2) stalls every company, like a refused key: the
                            # same route, so the other companies' tasks are told to stop and the partial result is kept
                            state.fatal = state.fatal or exc
                            if gate is not None:
                                gate.close()
                            state.rejected.append(Rejected(company_name=company.name, domain=company.domain,
                                                           reason_code="not_attempted", stage="fatal",
                                                           reason=f"Not finished — {stopped}."))
                            return
                    state.leads.append(outcome)
                    counted = held.counted = state.saw_lead(outcome)
                    held.release()                          # only now: the lead is counted, so the slot is free for a reason
                    if gate is not None:
                        gate.notify()                       # a counted lead may close the goal, or free a slot
                    ctx.emit("lead", f"{outcome.company.name}: {outcome.status.replace('_', ' ')}",
                             lead_id=outcome.id, status=outcome.status, confidence=outcome.confidence.headline)
                    self._snapshot_soon(ctx, state)
                if held.assessed:       # seen once a company: a second reading adds only the lead it now gives
                    if company.domain in state.observed_domains:
                        state.supply.counted += int(counted)
                    else:
                        state.observed_domains.add(company.domain)
                        state.supply.observe(counted)
            finally:
                try:
                    await held.drain()
                finally:
                    held.release()              # whatever happened: it has left the gate's count and holds no slot
                    if held.sem_held:
                        held.sem_held = False
                        sem.release()
                    _CURRENT_HELD.reset(token)

        if state.rejected:      # what the search itself turned away: a question once answered is not asked again
            self._snapshot_soon(ctx, state)
        try:
            await together(*(one(order, c) for order, c in enumerate(queue)))
        finally:
            # in the queue's order, not the order the companies happened to finish in: what the next wave is told about
            # this one (its good matches, its corrections) then reads the same every time
            place = {c.domain: order for order, c in enumerate(queue)}
            state.leads[first_lead:] = sorted(state.leads[first_lead:],
                                              key=lambda l: (place.get(l.company.domain, -1), l.company.domain))
            state.rejected[first_rejected:] = sorted(state.rejected[first_rejected:],
                                                     key=lambda r: (place.get(r.domain, -1), r.domain))
            self._flush_snapshot(ctx, state)
            state.gate = None
            if gate is not None:
                gate.close()
                # counts only, to the operator's ledger — an event kind a visitor's stream never carries
                ctx.emit("admission", f"Expensive stage: {gate.admitted} admitted, {gate.refused} refused, at most "
                                      f"{gate.max_inflight} at once, {gate.max_waiting} waiting at most",
                         admitted=gate.admitted, refused=gate.refused, max_inflight=gate.max_inflight,
                         max_waiting=gate.max_waiting, faults=gate.faults)
        skipped = state.left_out - left_out
        if skipped:     # a count, never a name: the candidate may be a person
            ctx.emit("info", f"Skipped {skipped} candidate{'' if skipped == 1 else 's'} that may be one person's own "
                             "business — this scout looks at companies only.", skipped=skipped)
        if again and not retrying:
            await self._read_again(ctx, state, excl, queue, again, untouched, first_rejected)

    async def _read_again(self, ctx: Ctx, state: "_FindState", excl: Exclusions, queue: list[Company],
                          again: dict[str, bool], untouched: dict[str, Company], first_rejected: int) -> None:
        """One more reading for the companies of this wave that failed for a passing reason, after all the others, if the
        goal is still short and the clock and the budget allow. A second failure is final, with its own reason."""
        if (state.counted >= state.goal.n_leads or state.budget_hit or state.time_hit or state.fatal is not None
                or ctx.out_of_time or ctx.cancelled or ctx.llm.meter.exhausted):
            return
        # a page is asked for again only if the gateway agrees: never a site it has put to rest, never a refusal
        todo = [untouched[c.domain] for c in queue
                if c.domain in again and (not again[c.domain] or ctx.gw.forget_passing_failure(c.website))]
        if not todo:
            return
        chosen = {c.domain for c in todo}
        first = [r for r in state.rejected[first_rejected:] if r.domain in chosen]
        state.rejected[:] = [r for r in state.rejected if not any(r is entry for entry in first)]
        ctx.emit("info", f"Reading {len(todo)} compan{'y' if len(todo) == 1 else 'ies'} once more: the first try failed "
                         "for a reason that passes.", retried=len(todo))
        try:
            await self._process_wave(ctx, state, excl, todo, retrying=True)
        finally:
            verdicts = {r.domain: r for r in state.rejected if r.domain in chosen}
            leads = {lead.company.domain for lead in state.leads} & chosen
            for entry in first:
                if entry.domain not in verdicts and entry.domain not in leads:
                    state.rejected.append(entry)        # never reached: the first reason stands
            state.retried += len(leads | set(verdicts))
            state.recovered += len(leads | {d for d, r in verdicts.items() if r.reason_code != "not_attempted"})

    def _policy(self, ctx: Ctx, plan: Plan, goal: GoalSpec, carried: int = 0) -> Policy:
        """How this run decides between waves (docs/PIPELINE-STEP-5-6-7 E1–E3): the old chain, plus — when the setting and
        the kind of run say so — the rules that end a run whose next wave is not worth its price."""
        s = self.s
        early = s.early_stop == "always" or (s.early_stop == "visitor" and s.visitor)
        preview = plan.preview
        # a continued run's preview is of the leads it still wants
        per_lead = (preview.est_cost_eur / max(1, goal.n_leads - carried)) if preview is not None else 0.0
        pre_plan = sum(line.est_eur for seam, line in ctx.llm.meter.lines.items()
                       if seam in ("product.model", "doc.transcribe") or seam.startswith("strategy."))
        return Policy(early_stop=early, omega=s.marginal_omega, diagnose=s.deficit_replan, people=s.people,
                      prior_cpl_eur=per_lead, reserve_eur=goal.n_leads * _EST_APPROACH, pre_plan_eur=pre_plan)

    def _why_not(self, ctx: Ctx, state: "_FindState") -> str:
        """Why a company that is not read, or not researched further, was not: the words the start gate has always used
        — the goal, the model service, the clock or the money."""
        budget, clock = _CEILINGS[self.s.visitor]
        timed = state.time_hit or ctx.out_of_time
        return ("the goal was already satisfied" if state.counted >= state.goal.n_leads
                else _STOPPED[self.s.visitor] if state.fatal else f"{clock} was reached" if timed
                else f"{budget} was reached")

    async def _signals(self, ctx: Ctx, state: "_FindState", assessed: Any, owner: Person | None,
                       held: _Held) -> Any:
        """The company's signals — or ``None`` when it was not admitted to the expensive stage (the goal was met while
        it waited). Without a gate (switched off), exactly what the engine always did. With one: the owner-independent
        part first (cheap), then a place in the gate, then the news study and the owner's corroboration."""
        goal, model, gate = state.ruled.rivals(state.goal, assessed.company), state.model, state.gate
        if gate is None:
            if held.background is not None:
                return await finish_signals(ctx, goal, model, assessed, owner, await held.background.result())
            return await find_signals(ctx, goal, model, assessed, owner)
        partial = await held.background.result() if held.background is not None else (
            await find_company_signals(ctx, goal, model, assessed))
        priority = deep_priority(assessed.fit, owner is not None,
                                 prior_of(assessed.company) if held.prior is None else held.prior, people=self.s.people,
                                 has_route=owner is not None and owner.contact_route is not None)
        held.gate = None            # arriving: ``enter`` itself takes the company out of the gate's count
        # Waiting is not work, so while it waits the company holds neither its concurrency slot (an unstarted company can
        # use it) nor its time: the cap is paused (:meth:`_Held.stretch`) and resumed with what was left. Once admitted it
        # does NOT queue for a concurrency slot again — the slots are first-come, and an admitted company would stand
        # behind every company still to start while it holds a place the gate gives to nobody else; the gate itself bounds
        # how many companies are in this stage (goal plus slack), so the stage needs no second limit.
        await held.park()
        remaining = held.stretch()
        gate_failed = False
        try:
            held.ticket = await gate.enter(priority, held.order)
        except Exception as exc:        # the gate is a saving, never a reason to lose a company: carry on ungated
            log.warning("the admission gate failed (%s); the company goes on ungated", type(exc).__name__)
            held.ticket, gate_failed = None, True
        finally:
            held.restore(remaining)
        if held.ticket is None and not gate_failed:
            return None                 # refused: the goal was met (or the run stopped) while it waited
        return await finish_signals(ctx, goal, model, assessed, owner, partial)

    async def _process_company(self, ctx: Ctx, state: "_FindState", excl: Exclusions,
                               company: Company) -> Lead | Rejected | None:
        """A lead, a rejection — or None: a visitor's scout left the candidate out as one person's own business."""
        goal, model = state.goal, state.model
        held = _CURRENT_HELD.get() or _Held()
        if self.s.visitor:
            if await self._a_persons_own_business(ctx, state, company):
                return None
            ctx.clear_domain(company.domain)        # a company: its pages, read while the check ran, join the record
        # one company reached on two domains is one lead (Q1 item 15): what discovery already knows of it first — a
        # register's number, its name — at no cost, then what its own pages said, before anything more is spent on it
        twin = state.twin_of(company)
        if twin:
            return Rejected(company_name=company.name, domain=company.domain, reason_code="duplicate", stage="dedupe",
                            reason=twin)
        turned = state.ruled.check(company)     # a register's own facts can say it before anything is spent
        if turned:
            return turned
        assessed = await assess_company(ctx, goal, model, company, excl)
        if company.domain not in state.assessed_domains:        # a company read twice was assessed once
            state.assessed_domains.add(company.domain)
            state.saw_assessed(company)
        if isinstance(assessed, Assessed):      # one that was assessed was read
            company._site_read = True
        current = _CURRENT_HELD.get()
        if current is not None:
            current.assessed = True
        if isinstance(assessed, Rejected):
            return state.ruled.label(assessed)
        turned = state.ruled.check(assessed.company)        # and what its own pages added
        if turned:
            return turned
        twin = state.claim(assessed.company)
        if twin:
            return Rejected(company_name=assessed.company.name, domain=company.domain, reason_code="duplicate",
                            stage="dedupe", reason=twin)
        goal = state.ruled.rivals(goal, assessed.company)       # nobody "uses" itself
        if self.s.visitor:
            # progress Ruling 47: the names a card grid on its pages lists — a colleague the scout will never quote
            # can still stand in a press URL's path
            ctx.known_names |= await names_on_pages(goal, assessed.pages)
        lead = Lead(id=short_id(ctx.run_id, company.domain), status="undecidable", company=assessed.company,
                    criteria=assessed.criteria)
        notes: list[str] = []
        corroborated = fallback = named = unsearched = False
        if assessed.fit != "undecidable":
            owner: Person | None = None
            if self.s.overlap_stages:
                # the owner-independent signals (careers, job ads, extras) need nobody's name: they run while the
                # people search does (D6); ``_signals`` takes their result, and ``held.drain`` ends them if it never does
                # Ruling 33: in a run that looks for people the owner is not known yet, and a company whose owner is held is
                # researched under that person's scope — so the part that starts early starts under it too, always: its
                # rows keep their addresses only, the safe side, and never a title or a query the owner's scope would blank
                with person_scope_on() if self.s.people else nullcontext():
                    held.background = Background(find_company_signals(ctx, goal, model, assessed))
            if self.s.people:
                # one failed call costs the company its person, never the company: it has been read and judged
                people = await soft(ctx, "The people search failed for one company ({kind}) — it is kept without a "
                                         "named person.",
                                    lambda: find_people(ctx, goal, assessed), None, domain=company.domain)
                unsearched = people is None
                if people is None:
                    people = PeopleResult(generic_route=find_company_route(assessed))
                owner, notes = people.owner, list(people.notes)
                fallback = bool(notes)
                if owner is None:
                    # docs/adr/0013 — the people-data provider, when the operator wired one: a lookup costs cents, the
                    # exploration below a strong-model loop. Nothing it names is read from a page, so it says so.
                    owner, group, broker_notes = await find_via_broker(ctx, goal, assessed)
                    if owner:
                        # beside, never instead of, the colleagues the company's own pages named (grounded)
                        people.buying_group = [*people.buying_group, *(p for p in group if p.id not in
                                                                         {q.id for q in people.buying_group})]
                        fallback = bool(broker_notes)
                        notes += [*broker_notes, BROKER_NOTE]
                if owner is None and not ctx.llm.meter.exhausted:
                    why = "their pages could not be read for people" if unsearched else "the mapped pages name nobody"
                    ctx.emit("replan", f"{company.name}: {why} — exploring their site, then press.",
                             domain=company.domain)
                    # Ruling 33: what an exploration for a person searched and found is recorded by address only
                    with person_scope_on():
                        owner = await explore_for_person(ctx, goal, assessed)
                    if owner and owner.evidence[0].source_kind == "press":
                        notes.append("Found in press, not on the company's own site — confirm they are still in the role.")
                if owner:   # exploration may surface someone the mapped pages listed as a colleague
                    people.buying_group = [p for p in people.buying_group if p.id != owner.id]
                owner, people.buying_group, said = state.ruled.prefer_owner(owner, people.buying_group)
                notes += [said] if said else []
                lead.person, lead.buying_group, lead.company_route = owner, people.buying_group, people.generic_route
            else:
                # founder decision 2026-09-28 (progress Ruling 15): a run that collects no names never looks
                # for one — no team page, no exploration, no model call about people. The company is reached
                # through the route it publishes itself, read from the pages the assessment already holds.
                lead.company_route = find_company_route(assessed)
            # Ruling 33: with an owner, the research corroborates that PERSON too — one provider search whose queries
            # and results may carry the name — so all of it is recorded by address only
            with person_scope_on() if owner is not None else nullcontext():
                research = await self._signals(ctx, state, assessed, owner, held)
            if research is None:        # not admitted to the expensive stage: the goal was met while it waited
                held.assessed = False   # a company the run chose not to research says nothing about its yield
                return Rejected(company_name=company.name, domain=company.domain, reason_code="not_attempted",
                                stage="queue", reason=f"Not researched further — {self._why_not(ctx, state)}.",
                                criteria=assessed.criteria)     # they were judged, so the funnel counts it
            lead.signals, lead.competitor_view = research.signals, research.competitor_view
            if research.unchecked:      # said before anything is scored or routed: no signal is not a finding here
                lead.gaps = [TIMING_NOT_CHECKED]
            # INTEGRATION-extras §2.2: the facts are stored as the facade screened them (scrub_lead screens them
            # again), and the group result waits for the deliver-time roll-up, keyed by company.id as it joins
            lead.extra_facts = research.extra_facts
            if research.group_result is not None:
                state.groups[assessed.company.id] = research.group_result
            if owner:
                corroborated = _corroborated(owner, research.corroboration)
                owner.corroborated = corroborated
                owner.evidence += research.corroboration
                lead.status = "qualifying" if owner.contact_route else "unreachable"
                named = True
            else:
                lead.status = "company_only"
            # docs/adr/0012 (B5): the company's own LinkedIn page, from search results only (Settings
            # .linkedin_company_lookup). Optional: a budget or clock stop here costs the page, never the lead above
            page, asked = await soft(ctx, "The LinkedIn company page could not be looked up for one company: {kind}",
                                     lambda: linkedin_company_page(ctx, lead.company), (None, 0), on_budget="default")
            state.linkedin_asked += asked
            if page is not None:
                lead.company.profiles = [page.evidence]
                state.linkedin_titles[lead.company.domain] = page.title
            if assessed.fit == "uncertain":
                notes.append("Some hard criteria could not be tested from public pages; the fit is probable, not proven.")
        # competitor spec C2, "What they run": the vendors the company's own pages load, read off the pages its
        # assessment already fetched — no request, no model call. Evidence of a page, never a signal or a dial
        lead.stack = techdetect.company_stack(ctx, assessed)
        if self.s.visitor:
            # progress Ruling 47, at the source: before anything is scored, explained, drafted or stored, the quotes,
            # reasons and summaries a page or a model wrote that name a person go, and so does a leadership change
            scrub_lead(lead, lead_allow(lead, model, goal), ctx.known_names)
        lead.confidence = compute_confidence(lead, corroborated, fallback, people=self.s.people)
        # a search that failed found out nothing: the lead must not say that nobody is publicly identifiable
        unsearched = unsearched and lead.person is None
        if unsearched:
            lead.confidence.limited_by = _PEOPLE_FAILED_LIMIT
            notes.append(_PEOPLE_FAILED_NOTE)
            if current is not None:
                current.assessed = False        # nor does it say anything about the yield of such companies
        explain(lead, notes, people=self.s.people and not unsearched)
        lead.raise_confidence = raise_confidence(lead)
        # without people "not publicly identifiable" would be a false claim — nobody looked — so the gap is
        # named for what it is: a decision about this run, not a finding about the company
        nobody = (PEOPLE_SEARCH_FAILED if unsearched
                  else "person_not_publicly_identifiable" if self.s.people else "names_not_collected")
        lead.gaps = [g for g in (
            nobody if lead.status == "company_only" else "",
            "contact_route_not_published" if lead.status == "unreachable" else "",
            "criteria_untestable" if lead.status == "undecidable" else "",
            OUTSIDE_SIZE_BAND if outside_size_band(goal, lead) else "",
            TIMING_NOT_CHECKED if TIMING_NOT_CHECKED in lead.gaps else "") if g]
        routing = recommend_route(lead, self.s)
        if ctx.jev and self.s.use_jev:
            routing = await calibrate_lead_route(ctx, lead, routing)
        lead.routing = routing
        # what THIS company's own task spent (``llm.cost_scope``, set by assess_company) — a meter delta around it also
        # counted every company in flight beside it (Q1 item 8)
        lead.cost_eur = ctx.llm.meter.scope_eur(company.domain)
        # counted with the lead in hand, not before (review M-3): a company its cap, the clock, money or a refused key
        # cut off after its assessment is no new fit of its wave, no named lead
        state.fit_count += int(assessed.fit != "undecidable")
        state.named += int(named)
        if state.gate is not None:
            state.gate.notify()         # the goal's count moved: waiters may be told the goal is met
        return lead

    def _snapshot_soon(self, ctx: Ctx, state: "_FindState") -> None:
        """The live result after a company is judged: paced by :data:`_SNAPSHOT_EVERY_S`, and one held back is written
        when its time is up. A wave's end and the run's end always write."""
        wait = state.snapshot_at + _SNAPSHOT_EVERY_S * max(1.0, len(state.leads) / 10) - time.monotonic()
        if wait <= 0:
            self._snapshot(ctx, state, termination="", final=False)
        elif state.snapshot_due is None:
            state.snapshot_due = asyncio.get_running_loop().call_later(wait, self._flush_snapshot, ctx, state)

    def _flush_snapshot(self, ctx: Ctx, state: "_FindState") -> None:
        """Write what :meth:`_snapshot_soon` held back, if anything. Also on a cancel or a failure, so a lead already
        paid for is stored."""
        due, state.snapshot_due = state.snapshot_due, None
        if due is None:
            return
        due.cancel()
        self._write_live(ctx, state)

    def _write_live(self, ctx: Ctx, state: "_FindState") -> None:
        """The live result as it stands, where a failing write must not take the place of what the run is doing."""
        try:
            self._snapshot(ctx, state, termination="", final=False)
        except Exception as exc:        # noqa: BLE001 — see the docstring
            log.warning("run %s: writing the live result failed with %s", ctx.run_id, type(exc).__name__)

    def _snapshot(self, ctx: Ctx, state: "_FindState", *, termination: str, final: bool) -> None:
        state.snapshot_at = time.monotonic()
        if state.snapshot_due is not None:      # this write covers it; after the final one nothing may overwrite
            state.snapshot_due.cancel()
            state.snapshot_due = None
        leads = list(state.leads)
        if not final:
            leads = rank([l.model_copy() for l in leads])
        # kept out of ``state.rejected``: a remembered company says nothing about the criteria or the search
        skipped = state.known.skipped() if state.known is not None else []
        rejected = [*state.rejected, *skipped]
        if ctx.s.visitor:
            # progress Rulings 47, 61 and 62, once more over everything this result stores, with every name the run's
            # card grids have shown it by now: a colleague listed on a later company's page strips an earlier one's
            # URL too, a draft is checked, and a candidate named like a person is listed only once shown a company
            for lead in leads:
                scrub_lead(lead, lead_allow(lead, state.model, state.goal), ctx.known_names)
            rejected = scrub_rejected([r for r in rejected if self._listed(r, state)], state.model, state.goal,
                                      ctx.known_names, vouch=state.group_vouch)
        result = RunResult(
            leads=leads, rejected=rejected,
            # counted over every rejection, listed or not: what the report counts must not move with what is shown
            gap_report=gap_report(state.goal, leads, state.rejected, termination or "goal_satisfied",
                                  state.candidates, state.fetched_ok,
                                  people=ctx.s.people, visitor=ctx.s.visitor,
                                  skipped_known=sum(r.stage == "memory" for r in skipped), nothing_new=state.nothing_new,
                                  cost=(cost_note(ctx.llm.meter.total_eur, state.counted - state.carried,
                                                  state.goal.n_leads - state.carried, state.stop_note)
                                        if ctx.s.gap_cost_note and not ctx.s.visitor else ""),
                                  source_failures=_source_failures(ctx, state.calls),
                                  source_candidates=state.source_candidates, retried=state.retried,
                                  recovered=state.recovered,
                                  # a visitor keeps no verdicts of a rejected company, and is told no count of them
                                  criteria_funnel=None if ctx.s.visitor else
                                      criteria_funnel(state.goal.criteria, leads, state.rejected),
                                  market_estimate=None if ctx.s.visitor or not state.register else
                                      market_estimate(leads=leads, rejected=state.rejected, **state.register),
                                  looked_again=0 if ctx.s.visitor else looked_again(ctx).companies,
                                  criteria_settled=0 if ctx.s.visitor else looked_again(ctx).settled)
                        if final else None,
            **_totals(ctx), people=ctx.s.people, studies=_studies(state, leads), stack_summary=_stack_summary(leads),
            market=state.market)
        state.result = result
        # the quote path (Q1 item 17): a sole trader's page prints its owner's personnummer as the business's number,
        # and a search can bring one into any run — so no personal identity number is stored with the result
        dumped = without_personnummer(result.model_dump())
        if not final:       # a run stopped from here on has no funnel to say it, and a continuation counts on from this
            dumped["sites_read"] = state.fetched_ok
        if getattr(ctx, "moderation", None) is not None:       # a snapshot of a stand-in context has no check
            # moderation §4 D: what the run's checks flagged so far is withheld (""), with no request. Applied AFTER
            # the name nets above, so it can only blank more, never bring back a line they took out
            dumped = self._withheld(ctx, {"result": dumped}).get("result", dumped)
            if final:
                dumped["moderation"] = ctx.moderation.meta()
        self.store.update_run(ctx.run_id, result_json=dumped)

    # ── the run-level extras (INTEGRATION-extras §2.2, moderation §4) ─────────

    @staticmethod
    def _start_market(ctx: Ctx, goal: GoalSpec, model: ProductModel, disc: Discovery) -> Any:
        """The market study, started beside the run (``extras.RunExtrasTask``), or None. A run whose budget or clock is
        already spent starts none: an extra is skipped then, never failed (X1c item 5) — the study itself is keyless
        and bounded by its own call cap and deadline (``ExtrasFlags.marketsize_max_calls`` / ``_deadline_s``). The
        facade starts nothing offline, with the flag off or with no division; a fault in it costs the card only."""
        if ctx.llm.meter.exhausted or ctx.out_of_time:
            return None
        try:
            return extras.start_run_extras(ctx, goal, model, country=disc.countries, nace_division=disc.codes)
        except Exception as exc:        # noqa: BLE001 — a market card is never worth a run
            log.info("run %s: the market study did not start: %s", ctx.run_id, type(exc).__name__)
            return None

    @staticmethod
    def _roll_up_groups(ctx: Ctx, state: "_FindState", leads: list[Lead]) -> list[Lead]:
        """One lead per corporate group (gleif, INTEGRATION-extras §2.2): ``leads`` strongest first, less every sister
        company merged into the one kept (:meth:`_FindState.rollup`) and every company whose group holds the seller's customer — each of those
        recorded as rejected at stage "group", and each kept lead's ``group.merged`` set to how many it absorbed. No
        group result, nothing to roll up; the roll-up fails open (nothing merged) on any defect."""
        if not state.groups:
            return leads
        model, goal = state.model, state.goal
        by_id = {l.company.id: l for l in leads}
        roll = state.rollup(leads, allow=namesafe.allow_set(model.seller_name, *goal.competitors), known=ctx.known_names)
        if set(roll.kept) - set(by_id):         # ids it was never given: read as a defect, nothing merged
            return leads
        for m in roll.merged + roll.siblings:
            lead = by_id.get(str(m.get("company_id", "")))
            if lead is None or lead.company.id in roll.kept:
                continue
            state.rejected.append(Rejected(company_name=lead.company.name, domain=lead.company.domain,
                                           reason_code=m.get("reason_code") or "duplicate",
                                           reason=str(m.get("reason", "")), stage="group", criteria=lead.criteria))
            into = by_id.get(str(m.get("into_company_id", "")))
            if into is not None:                # the reason names the kept company: its name vouches (deliver §8)
                state.group_vouch[lead.company.domain] = into.company.name
        for cid, n in roll.merged_counts.items():
            group = by_id[cid].extra_facts.get("group") if cid in by_id else None
            if isinstance(group, dict):
                group["merged"] = n + (group.get("merged") or 0)     # a carried lead had merged some already
        dropped = set(by_id) - set(roll.kept)
        return [l for l in leads if l.company.id not in dropped]

    async def _screen_playbook(self, ctx: Ctx) -> None:
        """The playbook was stored while the seller's site was being read, before the run had a content check: a public
        scout's passes it here, as its model does (moderation §4 A). Whoever reads it after this, the engine included,
        reads what was stored."""
        stored = ctx.store.run_strategy(ctx.run_id) if ctx.moderation is not None else None
        if stored is not None:
            await self._store_shown(ctx, strategy_json=stored)

    @staticmethod
    async def _store_shown(ctx: Ctx, **parts: Any) -> None:
        """Write the model, the goal, the plan or the playbook (``model_json``, ``goal_json``, ``plan_json``,
        ``strategy_json``) as a visitor may read them: a public scout's content check withholds a flagged line
        (moderation §4 A, A2). The engine keeps working with what it was given — a display net, not a gate on what a
        seller sells. A check that fails stores the text as before (fail open): it was never name-netted here, so
        nothing a net would block gets through by it. A public scout is fail CLOSED (what nobody checked is not shown),
        so when its own screening breaks the lines are stored blank instead."""
        dumped = {column: value if isinstance(value, dict) else value.model_dump() for column, value in parts.items()}
        if ctx.moderation is not None:
            view = {column.removesuffix("_json"): value for column, value in dumped.items()}
            try:
                shown = await ctx.moderation.screen_run(view)
                dumped = {column: shown.get(column.removesuffix("_json"), value) for column, value in dumped.items()}
            except LLMFatal:
                raise                   # a key the content check refuses ends a public scout (decision D2)
            except Exception as exc:    # noqa: BLE001 — see the docstring
                log.warning("run %s: the content check failed with %s", ctx.run_id, type(exc).__name__)
                if getattr(ctx.moderation, "fail_closed", False):
                    shown = ctx.moderation.blank_all(view)
                    dumped = {column: shown.get(column.removesuffix("_json"), value) for column, value in dumped.items()}
        ctx.store.update_run(ctx.run_id, **dumped)

    @staticmethod
    async def _moderate(ctx: Ctx, part: dict[str, Any]) -> None:
        """Moderation §4 B and C: check a part shaped like the run (``{"result": {...}}``) so the next snapshot knows
        what to withhold. Never blocks the run: a failure leaves the lines to the name nets alone (fail open)."""
        try:
            await ctx.moderation.check_run(part)
        except LLMFatal:
            raise                       # the one failure that does stop the run: the key is refused (decision D2)
        except Exception as exc:        # noqa: BLE001 — see the docstring
            log.warning("run %s: the content check failed with %s", ctx.run_id, type(exc).__name__)

    @staticmethod
    def _withheld(ctx: Ctx, run: dict[str, Any]) -> dict[str, Any]:
        """Moderation §4 D: ``run`` with every line the run's checks flagged blanked, no request; ``run`` as it was
        when that fails (fail open to the name nets, which have already run over it) — but a public scout is fail
        CLOSED, and its snapshot then goes out with every checked line blank: nothing was cleared, so nothing is shown."""
        try:
            return ctx.moderation.withhold_run(run)
        except Exception as exc:        # noqa: BLE001 — see the docstring
            log.warning("run %s: withholding flagged lines failed with %s", ctx.run_id, type(exc).__name__)
            if not getattr(ctx.moderation, "fail_closed", False):
                return run
            try:
                return ctx.moderation.blank_all(run)
            except Exception as again:      # noqa: BLE001 — a structure too deep to copy: nothing may go out unchecked
                log.warning("run %s: blanking the unchecked lines failed with %s", ctx.run_id, type(again).__name__)
                return {key: {} for key in run}

    def _stop_at_gate(self, ctx: Ctx, stop: GateStop) -> None:
        """A visitor's scout the understanding gate stopped (ledger Ruling 66(a)): ``done``, before anything was
        searched, with its reason in the result and the public vocabulary's sentence for it in the event that ends the
        stream — the ticker composes its line from ``data.stop_reason`` (Ruling 45). No lead and no gap report: nothing
        was looked for. What reading the site cost is in the result as in every other, so the supervisor settles the
        spend and releases the reservation as it does for every scout."""
        result = RunResult(stop_reason=stop, people=ctx.s.people, **_totals(ctx))
        _write_again(ctx.run_id, lambda: self.store.update_run(ctx.run_id, result_json=result.model_dump(),
                                                                status="done", stage="done"))
        ctx.flush_sources()             # the fetch totals, exact, before the event that ends the stream
        ctx.emit("done", PUBLIC_VOCAB[stop], stop_reason=stop, cost_eur=ctx.llm.meter.total_eur,
                 seconds=round(ctx.elapsed))


_EARLY_STOPS = {"projected": "Stopped early: the leads still missing would have cost more than the budget left.",
                "marginal": "Stopped early: another wave was expected to add very little."}


def _totals(ctx: Ctx) -> dict[str, Any]:
    """What a result counts of its run, whatever it found: the meter's lines and total, the clock, the gateway's
    counts."""
    return {"costs": list(ctx.llm.meter.lines.values()),
            "call_stats": list(getattr(ctx.llm.meter, "calls", {}).values()),     # a narrower double's meter keeps none
            "total_cost_eur": ctx.llm.meter.total_eur,
            "elapsed_seconds": round(ctx.elapsed, 1), "fetches": ctx.gw.fetches, "cache_hits": ctx.gw.cache_hits,
            "renders": ctx.gw.renders, "blocked": ctx.gw.blocked, "stealth_used": ctx.gw.stealth_used}


def _studies(state: "_FindState", leads: list[Lead]) -> dict[str, Study]:
    """The run's studies as a result carries them: those run before the search (Reddit), and the LinkedIn study built
    from the leads this result holds — each lookup counted, each company page found on a lead listed (B5 brief §3), so
    it lists no page of a company the result does not show. No LinkedIn study when no lookup asked anything (Ruling 8:
    a lane that did not run is not "nothing found"). A page is listed under its search result's own title and at the
    address the lead keeps — and not at all once a visitor's snapshot scrub has blanked its quote: the quote is that
    title and its snippet, so a name the run learnt since may be in the title, and the page goes whole (the safe side)."""
    studies = dict(state.studies)
    if state.linkedin_asked:
        top = [StudyItem(title=state.linkedin_titles[lead.company.domain], url=page.url)
               for lead in leads if lead.company.domain in state.linkedin_titles
               for page in lead.company.profiles if page.quote]
        studies["linkedin"] = Study(study="linkedin", source="search", n_queries=state.linkedin_asked,
                                    n_hits=len(top), top=top)
    return studies


def _stack_summary(leads: list[Lead]) -> list[StackSummary]:
    """C2's signals-across-companies line for the results page: each vendor the leads' own pages load and how many of
    those companies load it, most shared first. Counted over the leads this result holds, so it counts no company the
    result does not show; a company counts once per vendor."""
    companies: dict[str, set[str]] = {}
    category: dict[str, str] = {}
    for lead in leads:
        for item in lead.stack:
            companies.setdefault(item.vendor, set()).add(lead.company.domain)
            category.setdefault(item.vendor, item.category)
    return [StackSummary(vendor=vendor, category=category[vendor], n_companies=len(domains))
            for vendor, domains in sorted(companies.items(), key=lambda kv: (-len(kv[1]), kv[0]))]


@dataclass
class _FindState:
    goal: GoalSpec
    model: ProductModel
    rejected: list[Rejected]
    candidates: int = 0
    leads: list[Lead] = field(default_factory=list)
    stop_note: str = ""             # why the evaluator ended the run early, in a sentence for the operator (V6)
    nothing_new: bool = False       # a standing scout's searches turned up nobody to assess
    named: int = 0                  # leads whose owner was found — only ever moves when the run looks for people
    fit_count: int = 0
    fetched_ok: int = 0
    carried: int = 0                # counted leads taken over from the run this one continues (continuation.py)
    retried: int = 0                # companies read a second time after a passing failure, and how many of those
    recovered: int = 0              # then got their verdict
    prior_asked: int = 0            # candidates Jev has judged the ICP fit of (phiuto/jevprior.py), against its per-run cap
    # the funnel by where a candidate came from, for the supply and source feedback (docs/PIPELINE-STEP-3-4 D4, D10):
    # companies whose assessment ran, and how many of them ended as a lead the goal counts. Keyed by ``Company.origin``
    # — six values at most — so it is bounded by construction
    gate: RankedGate | None = None  # the wave's admission gate (D1), None between waves and when switched off
    supply: YieldEstimator = field(default_factory=YieldEstimator)   # D4: candidates needed per counted lead
    assessed: int = 0
    assessed_domains: set[str] = field(default_factory=set)
    observed_domains: set[str] = field(default_factory=set)     # read and ended: what the yield estimate has seen
    origin_assessed: dict[str, int] = field(default_factory=dict)
    origin_counted: dict[str, int] = field(default_factory=dict)
    source_candidates: dict[str, int] = field(default_factory=dict)    # by ``Company.source_name`` (``sourceyield``)
    budget_hit: bool = False
    time_hit: bool = False          # a model call was refused by a visitor's clock (llm.OutOfTime), not by money
    result: RunResult | None = None
    people: bool = True             # Settings.people: does this run look for a named person at all?
    # a visitor's scout (Ruling 61): candidates left out as one person's own business, and the domains the check
    # let through — from a register, not named like a person, or shown a company by their own pages
    left_out: int = 0
    cleared: set[str] = field(default_factory=set)
    # the studies run before the search (Reddit), the LinkedIn company-page lookups asked so far (B5), and the title
    # of each company page found, by the lead's domain, as its search result showed it (review B5-1 M-4)
    studies: dict[str, Study] = field(default_factory=dict)
    linkedin_asked: int = 0
    linkedin_titles: dict[str, str] = field(default_factory=dict)
    # the model service refused the run (``LLMUnavailable.fatal``: a refused key, no quota, no usable model): the first
    # such error, which ends the run ``failed`` once the wave in flight has recorded its companies (Q1 item 3)
    fatal: LLMUnavailable | None = None
    # who the run's companies are, one entry per company read (Q1 item 15): its domain, its checked Swedish organisation
    # number (digits), its LEGAL name as ``namesafe.company_key`` writes it ("" for a brand name), and its country
    identities: list[tuple[str, str, str, str]] = field(default_factory=list)
    # each fit company's GLEIF group result (``gleif.GroupResult``) by ``company.id``, as find_signals' extras found
    # it, for the deliver-time roll-up (INTEGRATION-extras §2.2)
    groups: dict[str, Any] = field(default_factory=dict)
    # the run's taken-up domains, which also hold which remembered companies it turned away (docs/adr/0024)
    known: memory.KnownDomains | None = None
    # what the open registers counted for this goal (``matrix.market_estimate``'s arguments); empty: no register asked
    register: dict[str, Any] = field(default_factory=dict)
    ruled: rules.Applied = field(default_factory=rules.Applied)     # the rules this run works under (ADR-0031)
    # the deliver-time roll-up's inputs: the seller's customers' and its own group keys (``extras.customer_group_keys``;
    # empty while no customers document reaches a public scout) — and its output for the rejected set's name net: the
    # kept company's name by the domain of each company merged into it, which its reason names (deliver §8)
    customer_keys: dict[str, str] = field(default_factory=dict)
    seller_keys: dict[str, str] = field(default_factory=dict)
    group_vouch: dict[str, str] = field(default_factory=dict)
    # the market card (``extras.RunExtras.market_with_scout``), set at delivery
    market: dict[str, Any] = field(default_factory=dict)
    calls: _Calls = field(default_factory=_Calls)       # what this run asked for, and what failed
    # the live result: when it was last written, and the write held back since (:meth:`Engine._snapshot_soon`)
    snapshot_at: float = 0.0
    snapshot_due: asyncio.TimerHandle | None = None

    def saw_assessed(self, company: Company) -> None:
        """A company's assessment ran (it was read, whatever it then turned out to be)."""
        self.assessed += 1
        self.origin_assessed[company.origin] = self.origin_assessed.get(company.origin, 0) + 1

    def counts(self, lead: Lead) -> bool:
        """Whether the goal counts ``lead`` by itself: it names a person — or, in a run that names nobody, it is a fitting
        company."""
        return lead.person is not None if self.people else lead.status == "company_only"

    def rollup(self, leads: list[Lead], **names: Any) -> extras.GroupRollup:
        """Which of ``leads`` stay, one per corporate group (``extras.group_rollup``): what delivery keeps, and so what
        the goal counts. The leads it counts go first, so a group keeps one of those wherever it has one; otherwise the
        order given — strongest first at delivery, which is where it is decided which company of a group is shown."""
        ordered = sorted(leads, key=lambda lead: not self.counts(lead))
        return extras.group_rollup([(lead.company.id, lead.company.name) for lead in ordered], self.groups,
                                   customer_keys=self.customer_keys, seller_keys=self.seller_keys, **names)

    def _counted_among(self, leads: list[Lead]) -> int:
        """How many of ``leads`` the goal counts: those that count by themselves and that delivery keeps — one a
        corporate group, none of a group that holds the seller's customer."""
        kept = set(self.rollup(leads).kept) if self.groups else None
        return sum(1 for lead in leads if self.counts(lead) and (kept is None or lead.company.id in kept))

    def saw_lead(self, lead: Lead) -> bool:
        """``lead`` was delivered; says whether it adds to :attr:`counted` — a further company of a group does not."""
        others = [other for other in self.leads if other is not lead]
        counted = self._counted_among([*others, lead]) > self._counted_among(others)
        if counted:
            origin = lead.company.origin
            self.origin_counted[origin] = self.origin_counted.get(origin, 0) + 1
        return counted

    @staticmethod
    def _identity(company: Company) -> tuple[str, str, str, str]:
        """``company`` as :attr:`identities` holds it. A name keys it only when it is a legal name — a register's row
        (item 19 keeps it), or a name printing a legal form: a search candidate's brand name ("Atlas") is shared with
        other firms, and only a number may say it is the "Atlas AB" already read (review M-2). A country is its ISO
        code however it was written — a register's "SE", a model's "Sweden" or "Sverige" — else its name, casefolded."""
        digits = re.sub(r"\D", "", company.orgnr)
        legal = company.origin == "register" or bool(company.register_name) or namesafe.has_legal_form(company.name)
        country = company.country.strip()
        iso = country_code([country]) or (country.upper() if re.fullmatch(r"[A-Za-z]{2}", country) else "")
        return (company.domain, digits if valid_orgnr(digits) else "",
                namesafe.company_key(company.name) if legal else "", iso or country.casefold())

    def twin_of(self, company: Company) -> str:
        """Why ``company`` is one this run already reads on another domain — the same checked organisation number, or
        the same legal name — or "". Two companies whose numbers differ, or whose countries do, are two companies
        whatever their names say ("Nordic Steel AB" and "Nordic Steel AS")."""
        _domain, digits, key, country = self._identity(company)
        for domain, their_digits, their_key, their_country in self.identities:
            if domain == company.domain:
                continue
            if digits and digits == their_digits:
                return (f"{company.name} carries the organisation number {digits[:6]}-{digits[6:]}, as the company "
                        f"at {domain} does: one company, delivered once.")
            if (key and key == their_key and not (digits and their_digits)
                    and not (country and their_country and country != their_country)):
                return f"{company.name} has the same legal name as the company at {domain}: one company, delivered once."
        return ""

    def claim(self, company: Company) -> str:
        """:meth:`twin_of`, and when there is none the company joins the run's identities. One step with no await in
        it, so of two twins in flight together the second is the one told."""
        twin = self.twin_of(company)
        if not twin:
            self.identities.append(self._identity(company))
        return twin

    def release(self, domain: str) -> None:
        """The company at ``domain`` was cut off after its claim — by its cap, the run's clock or money, a refused key —
        and never delivered: a twin on another domain is then read, not turned away as "delivered once" (review
        M-3). Residual (review m-4): only a twin that meets the release. One in the same wave that met the claim
        BEFORE the cut is already rejected "duplicate" and is not read again, so that company is delivered by neither
        domain. That needs one company on two domains in one wave AND its first reading cut off (the 180 s cap, the
        clock, money, a refused key). Re-queueing that twin into a later wave is not built: the last wave has none."""
        self.identities = [identity for identity in self.identities if identity[0] != domain]

    @property
    def counted(self) -> int:
        """What the goal counts, wherever progress is compared or shown: leads with a named person — or, in a run that
        collects no names, fitting companies — DELIVERED as leads, and one of each corporate group, as delivery keeps
        them. ``fit_count`` counted a company the moment it passed the criteria, so one whose signal research then ran
        out of budget still met the goal it never reached (review I-1); counting every sister stopped the search at a goal
        the result then fell short of."""
        return self._counted_among(self.leads)


__all__ = ["Engine", "RunHandle", "make_llm", "make_gateway", "Plan"]
