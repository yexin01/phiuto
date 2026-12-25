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
import random
import zlib
import logging
import math
import re
import time
import uuid
from collections.abc import Awaitable
from contextlib import nullcontext
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

from . import extras, memory, namesafe, techdetect
from .config import BACKEND_DIR, Settings
from .admission import DeepGate, Ticket
from .concurrency import Background
from .evaluator import Policy, WaveSnapshot, evaluate
from .context import Ctx, failure_frames, person_scope_on, site_map
from .deliver import (
    apply_capacity, calibrate_lead_route, compute_confidence, cost_note, draft_approach, explain, gap_report, lead_allow, raise_confidence,
    rank, recommend_route, scrub_lead, scrub_rejected,
)
from .discover import Discovery, make_sources
from .gateway import FetchResult, Gateway, fixture_transport
from .geo import country_code
from .htmltext import MIN_READABLE_CHARS, Page, valid_orgnr
from .llm import LLM, BudgetExceeded, LLMFatal, LLMUnavailable, OpenAILLM, OutOfTime, aclose_llm, soft
from .models import (
    Company, Evidence, GateStop, GoalSpec, Lead, Person, Plan, ProductModel, Rejected, RunOptions, RunResult, StackSummary,
    Study, StudyItem, short_id,
)
from .people import BROKER_NOTE, explore_for_person, find_company_route, find_people, find_via_broker, names_on_pages
from .websearch import PROFILE_HOST
from .jevprior import icp_fit_priors
from .priors import STRONG, deep_priority, prior_of, queue_key
from .angles import propose_angles
from .replan import bucket_counts, dedupe_angles, merge_avoid, plan_next, rejection_digest
from .plan import _EST as _PLAN_EST, build_plan, preview_from_probe, seed_angles
from .publicview import PUBLIC_VOCAB
from .qualify import assess_company, screen_fit
from .redact import without_personnummer
from .research import linkedin_company_page
from .seed import Exclusions, angle_origin, companies_from_target_list, deep_seed
from .signals import find_company_signals, find_signals, finish_signals
from .store import Store
from .studies import run_studies
from .studies.reddit import RedditConfig
from .understand import (
    GATE_WARNINGS, compile_goal, crawl_seller, derive_product_model, gate, model_for_approved_playbook,
    playbook_angles, playbook_sources,
)
from .urls import normalise_url, registrable_domain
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
# Where a company states who it legally is, besides its home page (progress Ruling 61): an imprint or a privacy
# notice names the data controller, a terms page the contracting party.
_LEGAL_PAGE = re.compile(r"impressum|imprint|legal|privacy|integritet|personuppgift|personvern|privatliv|tietosuoja|"
                         r"gdpr|villkor|terms|juridisk|cookie", re.I)
# The most one company may take (Q1 item 11): the run's wall clock was checked only between companies and waves, so one
# company whose pages or model calls never answered held the whole run past its ceiling. Each company gets the smaller
# of this and the run's time left, and so does each discovery wave (the run's time left).
_COMPANY_SECONDS = 180.0
# How long a review pause waits for the person who asked for it (Q1 item 12). Nobody answering is no approval: the run
# is cancelled rather than continued on defaults, which spent the key of someone who had walked away.
_REVIEW_WAIT_S = 45 * 60


# Why a company went unread once the model service refused the run (Q1 item 3), in its reader's words: the operator's
# run says what happened, a visitor's scout says it in Ruling 30's words — no provider, key or money (Ruling 20).
_STOPPED = {False: "the run stopped: the model service refused its calls",
            True: "the scout stopped on a problem on our side"}


class _NobodyConfirmed(Exception):
    """A review pause ran out with no answer (:data:`_REVIEW_WAIT_S`): the run ends ``cancelled``."""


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


async def _discovered_in_time(ctx: Ctx, wave: Awaitable[list[Company]]) -> list[Company]:
    """One discovery wave, cut off where the run's wall clock runs out (Q1 item 11) — ``[]`` then: the companies
    already queued meet the clock in :meth:`Engine._process_wave`, each recorded as not attempted, and the run ends on
    its wall clock. A time-out raised by the wave's own work is its own and passes."""
    clock = asyncio.timeout(_time_left(ctx))
    try:
        async with clock:
            return await wave
    except TimeoutError:
        if not clock.expired():
            raise
        return []


def _own_legal_pages(page: Page) -> list[str]:
    """The about, contact and legal page a home page links to on its own site — at most one of each."""
    own = registrable_domain(page.url)
    legal = [link.url for link in page.links
             if registrable_domain(link.url) == own and _LEGAL_PAGE.search(f"{urlparse(link.url).path} {link.text}")]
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
    gate: DeepGate | None = None    # set until the company has arrived at the gate, or left without arriving
    sem: Any = None                 # the wave's concurrency semaphore, and whether this company holds a slot of it
    sem_held: bool = False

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
            gate.settle()

    async def drain(self) -> None:
        """No work of this company outlives it: stop the background signals if nobody consumed them."""
        background, self.background = self.background, None
        if background is not None:
            await background.cancel()

    def release(self) -> None:
        self.settle()
        ticket, self.ticket = self.ticket, None
        if ticket is not None:
            ticket.release()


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
        self.store.create_run(run_id, normalise_url(website), options.model_dump())
        handle = RunHandle(run_id=run_id)
        self.handles[run_id] = handle
        handle.task = asyncio.create_task(self._guarded(handle, normalise_url(website), options))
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
                raise LLMUnavailable(f"A budget ceiling of €{budget:.2f} cannot pay for a run. Ask for at least "
                                     "€0.50, or leave budget_eur out to use the service's default.")
            if not (math.isfinite(minutes) and minutes > 0):
                raise LLMUnavailable(f"A wall-clock ceiling of {minutes:g} minutes cannot run anything. Ask for at "
                                     "least a minute, or leave max_minutes out to use the service's default.")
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
            handle.ctx = ctx
            self.store.update_run(handle.run_id, status="running", stage="understand")
            await self._execute(handle, ctx, website, options)
        except asyncio.CancelledError:
            if ctx:
                ctx.flush_sources()     # before the event that ends the stream: the totals it last read are exact
            if handle.shutdown:
                return                  # a server restart, not a user's cancel: the supervisor writes that
            self.store.update_run(handle.run_id, status="cancelled")
            self.store.add_event(handle.run_id, "done", "Run cancelled.", {})
        except _NobodyConfirmed:          # the warn event said why; the run ends as a cancelled one does
            if ctx:
                ctx.flush_sources()
            self.store.update_run(handle.run_id, status="cancelled")
            self.store.add_event(handle.run_id, "done", "Run cancelled.", {})
        except LLMUnavailable as exc:
            if ctx:
                ctx.flush_sources()
            self.store.update_run(handle.run_id, status="failed", error=str(exc))
            self.store.add_event(handle.run_id, "error", str(exc), {})
        except Exception as exc:  # the run must end in a state the UI can show, never hang
            if ctx:
                ctx.flush_sources()
            # the exception's TYPE only, everywhere: its message can quote a person's name or a
            # page's text, and neither the event ledger nor the container log is erasable
            kind = type(exc).__name__
            log.error("run %s failed with %s\n%s", handle.run_id, kind, failure_frames(exc))
            self.store.update_run(handle.run_id, status="failed", error=f"internal error ({kind})")
            self.store.add_event(handle.run_id, "error",
                                 f"The run stopped on an internal error ({kind}). What was found so far is kept.", {})
        finally:
            if ctx:
                try:
                    await self._stop_market(handle, ctx)
                finally:
                    try:
                        self._log_finish(ctx)   # before the close: a close failure must not skip the operator's line
                    finally:
                        await self._close(handle, ctx)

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
        ctx.emit("stage", "Understanding the seller — reading their own website", stage="understand")
        pages = await crawl_seller(ctx, website)
        if not pages[0].ok:
            raise LLMUnavailable(f"Could not read {website}: {pages[0].outcome} {pages[0].detail}".strip())
        model = await derive_product_model(ctx, website, pages, options)
        # a public scout's content check (moderation §4; None for every other run, and offline)
        ctx.moderation = extras.moderation_run(ctx)
        await self._store_shown(ctx, model_json=model)
        ctx.emit("model", f"Product Model derived for {model.seller_name}: {model.offer.value}",
                 stated=sum(1 for f in [model.offer, model.category] if f.status == "stated"))
        # the understanding gate (ledger Ruling 66(a)), before anything is searched: a visitor's scout stops on it, an
        # operator's run is warned ahead of its review pause and goes on
        stop = gate(model)
        if stop is not None:
            if s.visitor:
                self._stop_at_gate(ctx, stop)
                return
            ctx.emit("warn", GATE_WARNINGS[stop], gate=stop)

        if options.review:
            edits = await self._await_user(handle, ctx, "model",
                                           "Here is what I read from your site. I marked what I inferred. Correct me, then continue.")
            if edits.get("model"):
                model = ProductModel.model_validate(edits["model"])
                await self._store_shown(ctx, model_json=model)
            elif edits.get("strategy"):
                # an edited playbook was approved: re-enrich from the APPROVED version, so a criterion,
                # trigger or title the seller took out is not still searched for (docs/adr/0011 §9)
                model = model_for_approved_playbook(ctx, model)
                await self._store_shown(ctx, model_json=model)
            if edits.get("options"):
                options = options.model_copy(update=edits["options"])
                self._apply_envelope(ctx, options)

        goal = compile_goal(model, options, default_n=s.default_n_leads, max_n=s.max_n_leads, people=s.people)
        rejected: list[Rejected] = []
        # the seller's own domain, plus the companies the workspace remembers: every discovery path asks this set first
        known = memory.known_companies(store, ctx.s, options, model.seller_domain)
        await self._store_shown(ctx, goal_json=goal)
        store.update_run(run_id, stage="plan")
        ctx.emit("stage", "Planning — and probing cheaply before committing", stage="plan")
        # the discovery ladder: free sources first, the client's key last (docs/adr/0010)
        disc = Discovery(ctx, goal, model, known, rejected)
        await disc.prepare()
        plan = build_plan(goal, model, s.candidate_multiplier, universe_sources=disc.describe_sources(),
                          free_first=disc.has_free_tiers, profile_lookup=s.linkedin_lookup,
                          people=s.people, visitor=s.visitor, people_broker=_broker_name(ctx), jev=ctx.jev is not None)
        await self._store_shown(ctx, plan_json=plan)
        for note in goal.assumptions:
            ctx.emit("info", f"Assumption: {note}")

        listed, names = companies_from_target_list(goal, known)
        # The playbook's recipes join each wave (docs/adr/0011 §9; [] when the run has none) — but the
        # PROBE keeps the plan's own first angle: the preview is extrapolated from it, and one recipe
        # aimed at one segment is not a representative sample of the whole universe.
        own = list(plan.seed_queries)
        angles = own[:1] + playbook_angles(ctx, goal, 1) + own[1:]
        if names:
            angles.insert(0, "Find the official website of each of these named companies: " + ", ".join(names[:25]))
        # resolving the seller's own named targets is not discovery — that one angle always runs
        probe = await _discovered_in_time(ctx, disc.wave(0, angles[:1], need=_PROBE_SAMPLE, always_paid=bool(names)))
        for company in probe:
            if names and company.name.casefold() in {n.casefold() for n in names}:
                company.origin, company.origin_note = "seller_list", "From your own target list"
        pool = listed + probe
        sample = pool[:_PROBE_SAMPLE]
        homes = await asyncio.gather(*(ctx.gw.fetch(c.website) for c in sample))
        usable = [h for h in homes if h.ok and len(h.page.text) >= MIN_READABLE_CHARS]
        cost_scale, time_scale = (await asyncio.to_thread(ctx.store.estimate_calibration)
                                  if ctx.store is not None else (1.0, 1.0))
        fit_hits = sum(screen_fit(goal, model, urlparse(h.final_url).hostname or "", h.page.text, h.page.lang)
                       for h in usable)
        with_people = sum(1 for h in usable if any(site_map(h.page).get(k) for k in ("team", "contact", "about")))
        # the studies' provider searches in the estimate (review B5-1 M-8): what the run's sources let them buy
        free_web, paid_ok = ((ctx.sources.free_search is not None, ctx.sources.paid_allowed) if ctx.sources is not None
                             else (False, True))
        plan.preview = preview_from_probe(goal, len(pool), len(sample), len(usable), with_people,
                                          s.candidate_multiplier, len(angles),
                                          universe_note=disc.universe_note(), free_seed=disc.has_free_tiers,
                                          people=s.people, visitor=s.visitor, free_web=free_web,
                                          company_pages=s.linkedin_company_lookup,
                                          study_cap=s.study_paid_cap if paid_ok else 0,
                                          # the operator's Reddit app answers the study with no search bought
                                          reddit_api=RedditConfig.from_settings(s) is not None and not s.offline,
                                          fit_hits=fit_hits, fit_screened=len(usable),
                                          cost_scale=cost_scale, time_scale=time_scale)
        await self._store_shown(ctx, plan_json=plan)
        ctx.emit("plan", plan.preview.narrative, est_cost_eur=plan.preview.est_cost_eur)

        if options.review:
            edits = await self._await_user(handle, ctx, "plan", "This is the plan and what a cheap probe found. Edit or approve.")
            patch = edits.get("options") or {}
            if patch:
                options = options.model_copy(update=patch)
                self._apply_envelope(ctx, options)
                goal = compile_goal(model, options, default_n=s.default_n_leads, max_n=s.max_n_leads, people=s.people)
                if goal.geographies != disc.goal.geographies:
                    # a different market means different registers and different classes to confirm
                    disc = Discovery(ctx, goal, model, known, rejected)
                    await disc.prepare()
                disc.goal = goal
                plan = build_plan(goal, model, s.candidate_multiplier, universe_sources=disc.describe_sources(),
                                  free_first=disc.has_free_tiers, profile_lookup=s.linkedin_lookup,
                                  people=s.people, visitor=s.visitor,
                                  people_broker=_broker_name(ctx), jev=ctx.jev is not None).model_copy(update={"preview": plan.preview})
                await self._store_shown(ctx, goal_json=goal, plan_json=plan)

        # the market card's study (INTEGRATION-extras §2.2): only here are the target countries and the register's
        # classes final; it runs beside the studies and the search and is ended at delivery (or by ``_guarded``)
        handle.market = self._start_market(ctx, goal, model, disc)

        # ── studies of the market (plan workstream E): once per run, beside the lead search, by the one runner
        # (phiuto.studies). Optional: a failure, a budget or a clock stop costs a study, never the run; a refused key
        # (LLMFatal) still ends it, as anywhere
        studies = await run_studies(ctx, model, goal)

        # ── find ──
        store.update_run(run_id, stage="find")
        ctx.emit("stage", "Searching — companies flow individually through the spine", stage="find")
        # Thorough search IS the metered search, run longer: ``PHIUTO_PAID_SEARCH=never`` is the operator's word that
        # nothing on the client's key may buy a search, and an option the client set cannot overrule it (it used to).
        if options.thorough and not paid_ok:            # ``paid_ok``: Sources.paid_allowed, read for the preview above
            ctx.emit("info", "Thorough search was skipped: paid search is switched off (PHIUTO_PAID_SEARCH=never).")
        elif options.thorough and not ctx.llm.meter.exhausted:
            # a visitor's scout never runs it (Ruling 12), and never names a provider if it one day does (Ruling 20)
            ctx.emit("stage", "Thorough search — a long-running agentic search builds the universe (minutes)" if s.visitor
                     else "Thorough search — OpenAI's long-running agentic search builds the universe (minutes)",
                     stage="find")
            pool = pool + await deep_seed(ctx, goal, model, known, rejected)
        state = _FindState(goal=goal, model=model, rejected=rejected, candidates=len(pool), people=s.people,
                           studies=studies, supply=YieldEstimator(prior_rate=1.0 / max(1, s.candidate_multiplier)),
                           known=known)
        excl = Exclusions(goal)
        termination = "goal_satisfied"
        wave, queue, pending_angles = 1, pool, angles[1:]
        avoid: list[str] = []           # D5: what the previous wave got wrong, for this wave's paid search brief
        policy = self._policy(ctx, plan, goal)
        first_gain = 0
        asked_angles: list[str] = list(angles)      # R3: every question this run has put, so none is put twice
        while True:
            mark = len(rejected)
            counted_before, named_before, fit_before_wave = state.counted, state.named, state.fit_count
            # the approved playbook's recipes enter the FREE tiers first (docs/adr/0011 §9): its verified
            # list pages are mined and its queries queued for the operator's search — the paid rung,
            # which only ever runs for a shortfall, would otherwise be the only place a recipe could run
            urls, recipe_queries = playbook_sources(ctx, wave)
            if urls or recipe_queries:
                disc.add_queries(recipe_queries)
                queue = queue + await disc.mine_many(urls)
                ctx.emit("info", f"Playbook · wave {wave}: {len(urls)} verified list page(s) mined, "
                                 f"{len(recipe_queries)} recipe quer{'y' if len(recipe_queries) == 1 else 'ies'} "
                                 "queued for the free search", wave=wave, list_pages=len(urls), queries=len(recipe_queries))
            if s.source_bandit and wave > 1 and state.origin_assessed:
                # the paid search is spent on the angles whose kind of company has counted most so far (D10); seeded from
                # the run, so the same run asks the same questions in the same order
                bandit = SourceBandit(random.Random(zlib.crc32(f"{run_id}:{wave}".encode())))
                pending_angles = bandit.rank(pending_angles, angle_origin, state.origin_assessed, state.origin_counted)
            if pending_angles or disc.has_free_tiers:
                multiplier = (state.supply.multiplier(s.candidate_multiplier) if s.adaptive_supply
                              else s.candidate_multiplier)
                need = max(0, (goal.n_leads - state.counted) * multiplier - len(queue))
                queue = queue + await _discovered_in_time(ctx, disc.wave(wave, pending_angles, need, avoid=avoid))
            state.candidates = len(known) - 1
            fit_before = state.fit_count
            await self._process_wave(ctx, state, excl, queue)
            # docs/adr/0019: what fit shapes the next wave — but a wave that ends the run has no next one to shape
            ending = (state.counted >= goal.n_leads or state.time_hit or ctx.out_of_time or state.budget_hit
                      or ctx.llm.meter.exhausted or state.fatal is not None)
            await disc.adapt(wave, queue, state.leads, state.rejected, finishing=ending)
            self._snapshot(ctx, state, termination="", final=False)
            if state.fatal is not None:
                # the key was refused or the project is out of quota (Q1 item 3): no call of this run can succeed,
                # so it ends ``failed`` with the error's own (public-safe) words, never ``done`` with "diminishing returns"
                raise state.fatal
            if wave == 1:
                first_gain = state.counted - counted_before
            decision = evaluate(WaveSnapshot(
                wave=wave, max_waves=s.max_waves, n=goal.n_leads, counted=state.counted, counted_before=counted_before,
                fit_count=state.fit_count, fit_before=fit_before, assessed=state.assessed, candidates_new=len(queue),
                time_hit=state.time_hit, out_of_time=ctx.out_of_time, budget_hit=state.budget_hit,
                meter_exhausted=bool(ctx.llm.meter.exhausted), spent_eur=ctx.llm.meter.total_eur,
                budget_eur=float(getattr(ctx.llm.meter, "budget_eur", 0.0) or 0.0), elapsed_s=ctx.elapsed,
                max_s=ctx.max_minutes * 60, named=state.named, named_before=named_before,
                routes=sum(1 for lead in state.leads if lead.person and lead.person.contact_route),
                first_gain=first_gain, rejections=bucket_counts(rejected[mark:], goal)), policy)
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
            if s.llm_angles and templated:
                # R2: a fast-model proposal replaces the templates when it has valid, new angles; never more of them
                proposed = await propose_angles(ctx, goal, model, decision.diagnosis, found, asked_angles)
                if proposed:
                    templated = proposed[:max(1, len(templated))]
                    ctx.emit("info", f"Wave {wave}: {len(templated)} proposed search angle"
                                     f"{'' if len(templated) == 1 else 's'}", wave=wave, proposed=len(templated))
            pending_angles = playbook_angles(ctx, goal, wave, found) + templated
            if s.angle_dedupe:
                pending_angles = dedupe_angles(pending_angles, asked_angles[-_ASKED_WINDOW:])
            asked_angles += pending_angles
            queue = []
            ctx.emit("replan", f"{state.counted} of {goal.n_leads} so far — re-planning: wave {wave} looks in new places "
                               "rather than asking the same question again.", wave=wave)

        # ── deliver ──
        store.update_run(run_id, stage="deliver")
        ctx.emit("stage", "Delivering — confidence, routing and an evidence-bound approach per lead", stage="deliver")
        leads = self._roll_up_groups(ctx, state, rank(state.leads))
        # the top n + 3 get an approach: the leads with a named person — or, in a run that collects no
        # names, every company that fits, as a company-level brief with no opener
        eligible = [l for l in leads if (l.person is not None if s.people else l.status != "undecidable")]
        # V5: a draft only for what is delivered — the goal and the slack the admission gate allows (legacy: three more)
        to_draft = eligible[: goal.n_leads + (max(1, s.deep_slack) if s.draft_cap else 3)]
        if not ctx.llm.meter.exhausted:
            try:
                drafts = await asyncio.gather(*(draft_approach(ctx, l, model, goal, people=s.people, visitor=s.visitor)
                                                for l in to_draft))
                for lead, draft in zip(to_draft, drafts):
                    lead.approach = draft
            except BudgetExceeded as exc:
                timed = isinstance(exc, OutOfTime)          # a visitor's model clock, not money (L1 review I-2)
                ctx.emit("warn", (f"This scout's {'time ' if timed else ''}limit was reached while drafting approaches — "
                                  "the remaining companies are delivered without one.") if s.visitor else
                                 "Budget ceiling reached while drafting approaches — remaining leads are delivered without a draft.")
                if termination == "goal_satisfied" and state.counted < goal.n_leads:
                    termination = "wall_clock_ceiling" if timed else "budget_ceiling"
        apply_capacity(leads, goal.capacity_per_week)
        rank(leads)
        state.leads = leads
        if handle.market is not None:
            # after ``state.leads``: the scout's own sentence counts what this result delivers (marketsize §4). Ends
            # by the study's own deadline; only the run's budget stop is raised, and that one ends the run
            # cleared only after the wait: a cancel mid-wait leaves it set, so _stop_market still stops the study
            got = await handle.market.result()
            handle.market = None
            extras.record_sources(ctx, got.sources)
            state.market = got.market_with_scout(state.counted, state.fetched_ok)
        if ctx.moderation is not None:      # moderation §4 C: every lead as delivered, before the final write
            await self._moderate(ctx, {"result": {"leads": [l.model_dump() for l in leads],
                                                  "studies": {k: v.model_dump() for k, v in state.studies.items()}}})
        self._snapshot(ctx, state, termination=termination, final=True)
        memory.remember_delivery(store, ctx.s, run_id, leads)     # before "done": whoever sees it can rely on the memory
        store.update_run(run_id, status="done", stage="done")
        result = state.result
        ctx.flush_sources()             # the fetch totals, exact, before the event that ends the stream
        ctx.emit("done", result.gap_report.narrative if result and result.gap_report else "Done.",
                 cost_eur=ctx.llm.meter.total_eur, seconds=round(ctx.elapsed))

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
            home = await ctx.gw.fetch(company.website)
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

    async def _process_wave(self, ctx: Ctx, state: "_FindState", excl: Exclusions, queue: list[Company]) -> None:
        # where a candidate came from first, as ever; within an origin the likelier fit first (docs/PIPELINE-STEP-3-4 D3).
        # With Jev on, a register row's fit is judged from its facts first (order only: nobody is dropped by it)
        if self.s.candidate_prior:
            state.prior_asked += await icp_fit_priors(ctx, state.model, state.goal, queue, asked_so_far=state.prior_asked)
        queue = sorted(queue, key=(lambda c: queue_key(c, _ORIGIN_PRIORITY)) if self.s.candidate_prior
                       else (lambda c: _ORIGIN_PRIORITY[c.origin]))
        sem = asyncio.Semaphore(self.s.company_concurrency)
        goal, slack = state.goal, self.s.deep_slack
        gate = DeepGate(goal_met=lambda: (state.counted >= goal.n_leads or state.budget_hit or state.time_hit
                                          or state.fatal is not None or ctx.out_of_time),
                        open_slots=lambda: goal.n_leads + slack - state.counted - gate.inflight,
                        hold_below=STRONG, expecting=len(queue)) if self.s.spine_admission else None
        state.gate = gate
        budget, clock = _CEILINGS[self.s.visitor]
        stopped = _STOPPED[self.s.visitor]
        left_out = state.left_out

        async def one(company: Company) -> None:
            held = _Held(gate=gate, sem=sem)
            token = _CURRENT_HELD.set(held)
            await sem.acquire()
            held.sem_held = True
            try:
                if ctx.cancelled:
                    return
                timed = state.time_hit or ctx.out_of_time
                if state.counted >= state.goal.n_leads + 2 or state.budget_hit or timed or state.fatal:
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
                        run_clock = left <= _COMPANY_SECONDS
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
                    state.rejected.append(Rejected(company_name=company.name, domain=company.domain,
                                                   reason_code="unresolvable_entity", stage="internal_error",
                                                   reason=f"Processing failed ({type(exc).__name__}); recorded, not retried."))
                    return
                counted = False
                if outcome is None:             # one person's own business: nothing about it is kept (Ruling 61)
                    state.left_out += 1
                elif isinstance(outcome, Rejected):
                    state.rejected.append(outcome)
                    ctx.emit("rejected", f"{outcome.company_name}: {outcome.reason_code.replace('_', ' ')}",
                             domain=outcome.domain, reason=outcome.reason_code)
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
                    counted = state.saw_lead(outcome)
                    held.release()                          # only now: the lead is counted, so the slot is free for a reason
                    if gate is not None:
                        gate.notify()                       # a counted lead may close the goal, or free a slot
                    ctx.emit("lead", f"{outcome.company.name}: {outcome.status.replace('_', ' ')}",
                             lead_id=outcome.id, status=outcome.status, confidence=outcome.confidence.headline)
                    self._snapshot(ctx, state, termination="", final=False)
                if held.assessed:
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

        try:
            await asyncio.gather(*(one(c) for c in queue))
        finally:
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

    def _policy(self, ctx: Ctx, plan: Plan, goal: GoalSpec) -> Policy:
        """How this run decides between waves (docs/PIPELINE-STEP-5-6-7 E1–E3): the old chain, plus — when the setting and
        the kind of run say so — the rules that end a run whose next wave is not worth its price."""
        s = self.s
        early = s.early_stop == "always" or (s.early_stop == "visitor" and s.visitor)
        preview = plan.preview
        per_lead = (preview.est_cost_eur / max(1, goal.n_leads)) if preview is not None else 0.0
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
        goal, model, gate = state.goal, state.model, state.gate
        if gate is None:
            if held.background is not None:
                return await finish_signals(ctx, goal, model, assessed, owner, await held.background.result())
            return await find_signals(ctx, goal, model, assessed, owner)
        partial = await held.background.result() if held.background is not None else (
            await find_company_signals(ctx, goal, model, assessed))
        priority = deep_priority(assessed.fit, owner is not None, prior_of(assessed.company), people=self.s.people,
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
            held.ticket = await gate.enter(priority)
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
        assessed = await assess_company(ctx, goal, model, company, excl)
        state.saw_assessed(company)
        current = _CURRENT_HELD.get()
        if current is not None:
            current.assessed = True
        if isinstance(assessed, Rejected):
            return assessed
        twin = state.claim(assessed.company)
        if twin:
            return Rejected(company_name=assessed.company.name, domain=company.domain, reason_code="duplicate",
                            stage="dedupe", reason=twin)
        if self.s.visitor:
            # progress Ruling 47: the names a card grid on its pages lists — a colleague the scout will never quote
            # can still stand in a press URL's path
            ctx.known_names |= await names_on_pages(goal, assessed.pages)
        lead = Lead(id=short_id(ctx.run_id, company.domain), status="undecidable", company=assessed.company,
                    criteria=assessed.criteria)
        notes: list[str] = []
        corroborated = fallback = named = False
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
                people = await find_people(ctx, goal, assessed)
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
                    ctx.emit("replan", f"{company.name}: the mapped pages name nobody — exploring their site, then press.",
                             domain=company.domain)
                    # Ruling 33: what an exploration for a person searched and found is recorded by address only
                    with person_scope_on():
                        owner = await explore_for_person(ctx, goal, assessed)
                    if owner and owner.evidence[0].source_kind == "press":
                        notes.append("Found in press, not on the company's own site — confirm they are still in the role.")
                if owner:   # exploration may surface someone the mapped pages listed as a colleague
                    people.buying_group = [p for p in people.buying_group if p.id != owner.id]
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
                                stage="queue", reason=f"Not researched further — {self._why_not(ctx, state)}.")
            lead.signals, lead.competitor_view = research.signals, research.competitor_view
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
        explain(lead, notes, people=self.s.people)
        lead.raise_confidence = raise_confidence(lead)
        # without people "not publicly identifiable" would be a false claim — nobody looked — so the gap is
        # named for what it is: a decision about this run, not a finding about the company
        nobody = "person_not_publicly_identifiable" if self.s.people else "names_not_collected"
        lead.gaps = [g for g in (
            nobody if lead.status == "company_only" else "",
            "contact_route_not_published" if lead.status == "unreachable" else "",
            "criteria_untestable" if lead.status == "undecidable" else "") if g]
        routing = recommend_route(lead, self.s)
        if ctx.jev and self.s.use_jev:
            routing = await calibrate_lead_route(ctx, lead, routing)
        lead.routing = routing
        # what THIS company's own task spent (``llm.cost_scope``, set by assess_company) — a meter delta around it also
        # counted every company in flight beside it (Q1 item 8)
        lead.cost_eur = ctx.llm.meter.scope_eur(company.domain)
        # counted with the lead in hand, not before (review M-3): a company its cap, the clock, money or a refused key
        # cut off after its assessment is no usable website of the funnel, no new fit of its wave, no named lead
        state.fetched_ok += 1
        state.fit_count += int(assessed.fit != "undecidable")
        state.named += int(named)
        if state.gate is not None:
            state.gate.notify()         # the goal's count moved: waiters may be told the goal is met
        return lead

    def _snapshot(self, ctx: Ctx, state: "_FindState", *, termination: str, final: bool) -> None:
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
                                  people=ctx.s.people, visitor=ctx.s.visitor, skipped_known=len(skipped),
                                  cost=(cost_note(ctx.llm.meter.total_eur, state.counted, state.goal.n_leads, state.stop_note)
                                        if ctx.s.gap_cost_note and not ctx.s.visitor else "")) if final else None,
            **_totals(ctx), people=ctx.s.people, studies=_studies(state, leads), stack_summary=_stack_summary(leads),
            market=state.market)
        state.result = result
        # the quote path (Q1 item 17): a sole trader's page prints its owner's personnummer as the business's number,
        # and a search can bring one into any run — so no personal identity number is stored with the result
        dumped = without_personnummer(result.model_dump())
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
        company merged into a stronger one and every company whose group holds the seller's customer — each of those
        recorded as rejected at stage "group", and each kept lead's ``group.merged`` set to how many it absorbed. No
        group result, nothing to roll up; the roll-up fails open (nothing merged) on any defect."""
        if not state.groups:
            return leads
        model, goal = state.model, state.goal
        by_id = {l.company.id: l for l in leads}
        roll = extras.group_rollup([(l.company.id, l.company.name) for l in leads], state.groups,
                                   customer_keys=state.customer_keys, seller_keys=state.seller_keys,
                                   allow=namesafe.allow_set(model.seller_name, *goal.competitors), known=ctx.known_names)
        if set(roll.kept) - set(by_id):         # ids it was never given: read as a defect, nothing merged
            return leads
        for m in roll.merged + roll.siblings:
            lead = by_id.get(str(m.get("company_id", "")))
            if lead is None or lead.company.id in roll.kept:
                continue
            state.rejected.append(Rejected(company_name=lead.company.name, domain=lead.company.domain,
                                           reason_code=m.get("reason_code") or "duplicate",
                                           reason=str(m.get("reason", "")), stage="group"))
            into = by_id.get(str(m.get("into_company_id", "")))
            if into is not None:                # the reason names the kept company: its name vouches (deliver §8)
                state.group_vouch[lead.company.domain] = into.company.name
        for cid, n in roll.merged_counts.items():
            group = by_id[cid].extra_facts.get("group") if cid in by_id else None
            if isinstance(group, dict):
                group["merged"] = n
        dropped = set(by_id) - set(roll.kept)
        return [l for l in leads if l.company.id not in dropped]

    @staticmethod
    async def _store_shown(ctx: Ctx, **parts: Any) -> None:
        """Write the model, the goal or the plan (``model_json`` / ``goal_json`` / ``plan_json``) as a visitor may read
        them: a public scout's content check withholds a flagged line (moderation §4 A, A2). The engine keeps working
        with what it was given — a display net, not a gate on what a seller sells. A check that fails stores the text
        as before (fail open): it was never name-netted here, so nothing a net would block gets through by it. A public
        scout is fail CLOSED (what nobody checked is not shown), so when its own screening breaks the lines are stored
        blank instead."""
        dumped = {column: value.model_dump() for column, value in parts.items()}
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
        self.store.update_run(ctx.run_id, result_json=result.model_dump(), status="done", stage="done")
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
    named: int = 0                  # leads whose owner was found — only ever moves when the run looks for people
    fit_count: int = 0
    fetched_ok: int = 0
    prior_asked: int = 0            # candidates Jev has judged the ICP fit of (phiuto/jevprior.py), against its per-run cap
    # the funnel by where a candidate came from, for the supply and source feedback (docs/PIPELINE-STEP-3-4 D4, D10):
    # companies whose assessment ran, and how many of them ended as a lead the goal counts. Keyed by ``Company.origin``
    # — six values at most — so it is bounded by construction
    gate: DeepGate | None = None    # the wave's admission gate (D1), None between waves and when switched off
    supply: YieldEstimator = field(default_factory=YieldEstimator)   # D4: candidates needed per counted lead
    assessed: int = 0
    origin_assessed: dict[str, int] = field(default_factory=dict)
    origin_counted: dict[str, int] = field(default_factory=dict)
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
    # the deliver-time roll-up's inputs: the seller's customers' and its own group keys (``extras.customer_group_keys``;
    # empty while no customers document reaches a public scout) — and its output for the rejected set's name net: the
    # kept company's name by the domain of each company merged into it, which its reason names (deliver §8)
    customer_keys: dict[str, str] = field(default_factory=dict)
    seller_keys: dict[str, str] = field(default_factory=dict)
    group_vouch: dict[str, str] = field(default_factory=dict)
    # the market card (``extras.RunExtras.market_with_scout``), set at delivery
    market: dict[str, Any] = field(default_factory=dict)

    def saw_assessed(self, company: Company) -> None:
        """A company's assessment ran (it was read, whatever it then turned out to be)."""
        self.assessed += 1
        self.origin_assessed[company.origin] = self.origin_assessed.get(company.origin, 0) + 1

    def saw_lead(self, lead: Lead) -> bool:
        """``lead`` was delivered; says whether the goal counts it, with the same rule as :attr:`counted` — a named
        person, or in a run that names nobody a fitting company."""
        counted = lead.person is not None if self.people else lead.status == "company_only"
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
        """What the goal counts, wherever progress is compared or shown: leads with a named person — or,
        in a run that collects no names, fitting companies DELIVERED as leads. Counting ``named`` there never
        reached the goal, so every public scout would have run every wave and spent its whole envelope; counting
        ``fit_count`` counted a company the moment it passed the criteria, so one whose signal research then ran
        out of budget still met the goal it never reached (review I-1)."""
        return self.named if self.people else sum(1 for lead in self.leads if lead.status == "company_only")


__all__ = ["Engine", "RunHandle", "make_llm", "make_gateway", "Plan"]
