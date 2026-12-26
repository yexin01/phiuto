"""The model seam — the one place this engine talks to a model provider.

Rules this module exists to enforce (``identity/12`` R5, ``03`` constraints 2, 5):

* Models are called at **declared seams only**, each with a typed output schema.
  Scoring, confidence, routing, budgets and evaluation are deterministic code
  elsewhere — a model never produces a confidence score.
* **Search results are fetch leads, never facts** (``14`` §3.2). The web-search tool
  returns URLs and what to look for; every claim is re-fetched through the gateway
  and grounded before it becomes evidence.
* **The budget is a hard ceiling.** Every call is metered; once the estimated spend
  reaches the ceiling, further calls raise :class:`BudgetExceeded` and the run
  terminates honestly with what it has.

The provider is OpenAI because the demo's contract is "one API key". The surface
the engine depends on is :class:`LLM` — two methods — so another provider is a
second implementation, not a rewrite (``13`` §2: providers swappable).
"""

from __future__ import annotations

import asyncio
import itertools
import json
import logging
import random
import re
import time
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Iterator, Literal, Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from .config import (
    FAST_MODELS, STRONG_MODELS, USD_PER_WEB_SEARCH_CALL, USD_PER_WEB_SEARCH_PREVIEW_CALL, USD_TO_EUR, Settings,
    price_for,
)
from .hosting import OPENAI_BASE_URL
from .keycheck import _NO_CREDIT
from .models import CallStat, CostLine

log = logging.getLogger("phiuto.llm")

T = TypeVar("T", bound=BaseModel)
R = TypeVar("R")
Tier = Literal["strong", "fast"]
LONG_CONTEXT_TOKENS = 272_000     # above this, the whole request is billed at 2x input / 1.5x output
# Output ceilings per call. ``max_output_tokens`` includes reasoning tokens, so these are generous —
# their job is to stop one runaway response from overshooting a client's budget ceiling. They are also
# what a call in flight is reserved at (``Meter.reserve``), so they are never dropped (L1 REVISION 4).
# A caller that legitimately needs more (a PDF transcript) says so.
MAX_OUTPUT_TOKENS: dict[str, int] = {"fast": 8_000, "strong": 16_000, "background": 64_000}

# The provider's client retries nothing itself (``max_retries=0``): a retry the SDK made was billed by the provider and
# seen by no meter. OUR loop (``OpenAILLM._send``) retries what the SDK retried — a lost connection, a time-out, 408,
# 409, 429, 5xx, and whatever ``x-should-retry`` says — as often as this service let the SDK (three), on the SDK's own
# schedule, and books every attempt that may have been billed at its worst case (ledger Ruling 37). The one it repeats
# less is a time-out, where another model can be asked instead (``_send``).
RETRIES = 3
CALL_TIMEOUT_S = 180.0
_BACKOFF_MAX_S = 8.0
# A Retry-After of up to two minutes is waited exactly, and a longer one ends the call — the pinned SDK's
# MAX_RETRY_AFTER_DELAY (openai 2.54.0, _base_client ``_should_retry`` and ``_calculate_retry_timeout``)
_RETRY_AFTER_MAX_S = 120.0
# A search call's worst case: every search the request may run brings search content, billed as input at the model's
# rate (pricing page, 2026-09-29). Nothing publishes its size, so this is an estimate on the high side — it only ever
# stands for a call whose answer never came, or is held while one is in flight; an answer replaces it.
SEARCH_CONTENT_TOKENS_EST = 10_000
UNCAPPED_SEARCHES_EST = 10        # a search request whose ``max_tool_calls`` the account rejected
_CLEANUP_TIMEOUT_S = 10.0         # cancelling and deleting a stored response is best effort, and bounded
# How long a run's calls go to the next model after one did not answer a whole call. Every unanswered attempt is booked at
# its worst case, so a first model that is down for the length of a run would spend the run's money on nothing.
MODEL_REST_S = 120.0
# what reading a 200 of the wrong shape raises inside the SDK (a body that is not JSON is a ValueError)
_UNREADABLE = (ValueError, TypeError, AttributeError, KeyError, IndexError)


_TIER_FACTORS = {"": 1.0, "default": 1.0, "auto": 1.0, "flex": 0.5, "priority": 2.5, "fast": 2.5}
_UNKNOWN_TIER_FACTOR = 6.0


def tier_factor(service_tier: str | None) -> float:
    """What the ``service_tier`` a response reports does to the price of its TOKENS: Standard — ``default``, ``auto``
    or nothing — 1x, Flex 0.5x, Fast mode — ``priority`` or ``fast`` — 2.5x. Any other value (``ultrafast``, ``scale``,
    a tier this code has never heard of) is priced at 6x. The two upper rates are not confirmed against the pricing
    page and err high on purpose: an estimate may run high, never low. A tool's fee (web search) is the same in every
    tier."""
    return _TIER_FACTORS.get((service_tier or "").strip().lower(), _UNKNOWN_TIER_FACTOR)


# Which company the running code is spending on. ``qualify.assess_company`` sets it at the top of a
# company's own asyncio task, so every seam that company reaches later — people, exploration,
# signals — inherits it; ``deliver.draft_approach`` sets and resets it around one lead's draft. Work
# that belongs to the whole run (the product model, the playbook, discovery) stays at "" and is
# reported as a fixed cost, never spread across leads. A meter delta around one company cannot do
# this: six companies are in flight at once and each delta would include the other five.
cost_scope: ContextVar[str] = ContextVar("phiuto_cost_scope", default="")


class BudgetExceeded(Exception):
    pass


class OutOfTime(BudgetExceeded):
    """A visitor's call that would start after the run's wall clock ran out (L1 item 7). A kind of
    :class:`BudgetExceeded` because every seam already stops on that: the run's time is an allowance like its money."""


class LLMUnavailable(Exception):
    # False: this call failed and the run may go on without it. :class:`LLMFatal` says the run cannot.
    fatal: bool = False


class ProviderHealth:
    """Whether the operator's OpenAI account is answering at all (security plan C1-02, the breaker half). Only the faults that
    are the ACCOUNT's, never a visitor's or a page's — the key refused (401/403), the project out of quota (429
    ``insufficient_quota``), the key refused at the MODERATION endpoint — count; content errors, rate limits and timeouts do
    not, so no hostile page can trip it. After :data:`FAULTS_TO_OPEN` of them in a row with no answer between, a public server
    admits no new scouts for :data:`COOL_DOWN_S` (then EXACTLY ONE is let through to find out, :meth:`claim_probe`; the rest
    stay refused until it answers, faults again, ends without asking the provider anything — :meth:`release_probe` — or
    :data:`PROBE_TIMEOUT_S` passes); any answered request closes it at once. Process-wide, because the key is the operator's,
    not a run's.

    A moderation refusal TRIPS it on its own and is *sticky*: an answered Responses call proves the key works there, not at
    the moderation endpoint, so only a successful moderation check clears it. Without that, a key lacking the Moderations
    permission made every scout's first answered call zero the count and the breaker never opened. The converse holds too:
    faults of the Responses endpoint are cleared by a Responses answer only, so a scout already running cannot reopen the
    door with the free moderation answers it keeps getting while the account is out of credit. Faults within
    :data:`DEBOUNCE_S` of the last are one incident (two concurrent calls of one run answered 401 together)."""

    FAULTS_TO_OPEN = 2
    COOL_DOWN_S = 300.0
    PROBE_TIMEOUT_S = 180.0          # a probe that never reached the provider (refused elsewhere) must not hold the door shut
    DEBOUNCE_S = 1.0

    def __init__(self) -> None:
        self.resp_faults = 0             # the Responses endpoint's account faults in a row
        self.last_fault = 0.0
        self.probe_at: float | None = None
        self.sticky = False              # opened by the moderation endpoint: only a moderation answer closes it

    @property
    def faults(self) -> int:
        """Faults standing, of either cause: a moderation trip counts as enough to open on its own."""
        return max(self.resp_faults, self.FAULTS_TO_OPEN if self.sticky else 0)

    def fault(self, *, trips: bool = False) -> None:
        now = time.monotonic()
        if not trips and self.faults and now - self.last_fault < self.DEBOUNCE_S:
            return                       # the same incident, seen twice
        before = self.faults
        if trips:
            self.sticky = True
        else:
            self.resp_faults += 1
        if before < self.FAULTS_TO_OPEN <= self.faults:           # said once, when it happens: nothing else tells the operator
            log.warning("provider breaker OPEN after %d account faults%s: new public scouts are refused for %d s, then one "
                        "probe", self.faults, " (the moderation endpoint refused the key)" if self.sticky else "",
                        int(self.COOL_DOWN_S))
        self.last_fault = now
        self.probe_at = None             # the probe found out: another cool-down starts

    def ok(self, *, moderation: bool = False) -> None:
        """An answer clears ITS OWN cause and no other: a Responses answer proves nothing about the moderation endpoint, and
        a moderation answer — free, and still arriving for a scout already running — nothing about an account out of credit."""
        was_open = self.faults >= self.FAULTS_TO_OPEN
        if moderation:
            self.sticky = False
        else:
            self.resp_faults = 0
        if was_open and self.faults < self.FAULTS_TO_OPEN:
            log.warning("provider breaker closed: the provider answered; public scouts are admitted again")
        if self.faults < self.FAULTS_TO_OPEN:
            self.probe_at = None

    def _probing(self) -> bool:
        return self.probe_at is not None and time.monotonic() - self.probe_at < self.PROBE_TIMEOUT_S

    def down(self) -> bool:
        """Would a new scout be refused now? A pure question (the health route asks it too): open once the cool-down
        has passed, until a probe is in flight."""
        if self.faults < self.FAULTS_TO_OPEN:
            return False
        return time.monotonic() - self.last_fault < self.COOL_DOWN_S or self._probing()

    def claim_probe(self) -> bool:
        """The admission's last step, synchronous (no await between :meth:`down` and here, so two scouts arriving
        together cannot both pass): True for a healthy account, and for the ONE scout that finds out after a cool-down."""
        if self.faults < self.FAULTS_TO_OPEN:
            return True
        if self.down():
            return False
        self.probe_at = time.monotonic()
        return True

    def release_probe(self, token: float | None) -> None:
        """The scout that claimed the probe (``token`` is its ``probe_at``) ended without the provider answering or faulting:
        the next visitor may be the probe. A no-op for any other scout, and once the probe has been settled."""
        if token is not None and self.probe_at == token:
            self.probe_at = None

    def reset(self) -> None:
        self.resp_faults, self.last_fault, self.probe_at, self.sticky = 0, 0.0, None, False


PROVIDER_HEALTH = ProviderHealth()


class LLMFatal(LLMUnavailable):
    """No call of this run can succeed: the key is refused, the project is out of quota, or no model on the ladder
    answers (L1 REVISION 2). :func:`soft` never swallows it, so a run ends ``failed`` instead of ``done`` with nothing.
    Never a :class:`BudgetExceeded` — a seam that stops quietly at its budget must not stop quietly here too."""

    fatal = True


async def soft(ctx: Any, what: str, call: Callable[[], Awaitable[R]], default: R, *,
               on_budget: Literal["raise", "default"] = "raise",
               on_error: Callable[[Exception], None] | None = None, **data: Any) -> R:
    """The one soft-fail rule of the seams (architecture plan WP14): ``await call()``; on an ordinary failure emit
    ``what`` as a ``warn`` — ``{kind}`` replaced by the exception's TYPE, never its text, which can quote a page or a
    person — and return ``default``. ``what == ""`` says nothing. ``data`` rides on the event; ``on_error`` is told
    the failure first (a caller's own log line).

    Not swallowed: :class:`LLMFatal` (the run cannot go on), and :class:`BudgetExceeded` — re-raised with
    ``on_budget="raise"``, or ``default`` returned in silence with ``on_budget="default"`` for a seam whose caller reads
    the meter itself. A cancel is not an ``Exception`` and passes through."""
    try:
        return await call()
    except BudgetExceeded:
        if on_budget == "raise":
            raise
        return default
    except LLMFatal:
        raise
    except Exception as exc:
        if on_error is not None:
            on_error(exc)
        if what:
            ctx.emit("warn", what.replace("{kind}", type(exc).__name__), **data)
        return default


@dataclass
class SearchHit:
    """A URL the provider's search touched. ``cited`` = the model referenced it in its answer;
    otherwise it was only *consulted* — still a lead worth fetching, never a fact. ``opened`` = the
    provider opened the page itself (an ``open_page`` or ``find_in_page`` action), cited or not."""

    url: str
    title: str = ""
    cited: bool = True
    opened: bool = False


# what a caller of ``agent`` learns each round, and what the provenance record is told per search response
HitsCallback = Callable[[list[SearchHit]], None]
ProvenanceSink = Callable[[list[SearchHit], dict[str, Any]], None]


Effort = Literal["low", "medium", "high"]


@dataclass
class SearchOptions:
    """How the built-in ``web_search`` tool is configured for one call. Every field beyond
    ``context`` is an optional extra: if the API rejects one, it is dropped for the rest of the
    run and the call is retried — a tuning knob must never cost a run."""

    context: Effort = "low"
    country: str = ""                                   # ISO 3166-1 alpha-2 → user_location
    # NOT sent (ledger Ruling 60): the pinned SDK's ``Filters`` knows ``allowed_domains`` only. The deny-list it
    # carries is enforced after the search — seed._accept and the gateway refuse those hosts — and stays here as
    # the record of what a caller asked to keep out.
    blocked_domains: list[str] = field(default_factory=list)
    allowed_domains: list[str] = field(default_factory=list)      # sent as filters.allowed_domains
    effort: Effort = "low"                              # reasoning effort = how agentic the search is
    # the provider's own tool calls (searches) allowed inside ONE request. Without it a single call may
    # search as often as it likes and the meter learns the count only when the call ends. Carried here,
    # not as a keyword on the LLM protocol, so every implementation and test double keeps its signature.
    max_tool_calls: int | None = None


@dataclass
class ToolSpec:
    """A function tool: the model decides *when* to call it, OUR code decides *what it does*.
    This is how the model gets to drive the fetch gateway without ever touching the network."""

    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[[dict[str, Any]], Awaitable[str]]


@dataclass
class Meter:
    budget_eur: float
    settings: Settings
    lines: dict[str, CostLine] = field(default_factory=dict)
    # € by company (see ``cost_scope``) then by seam; "" holds the run's fixed costs
    by_scope: dict[str, dict[str, float]] = field(default_factory=dict)
    # how often each deterministic gate refused what a model proposed: names and counts only — never
    # the value refused, which can be a person's name. The share refused by code is a quality figure
    # that needs no human label.
    refusals: dict[str, int] = field(default_factory=dict)
    # how each seam's attempts at the provider went — count, wall time, outcome (:meth:`note_call`). Apart from ``lines``:
    # a line is a cost, and an attempt refused before any work is none
    calls: dict[str, CallStat] = field(default_factory=dict)
    # The worst case of every call in flight, by ticket (ledger Ruling 37; L1 REVISIONS 2 and 7). Held from the moment
    # a call is admitted until its answer REPLACES it with what the call cost — or, when no answer comes (a time-out,
    # a lost connection, a 5xx, a cancel: the provider may have billed it), until it is BOOKED as a cost line at that
    # worst case. ``total_eur`` is what is booked; admission (:meth:`admit`) counts what is held too, so calls in
    # flight together can never jointly pass the ceiling, and a run cancelled mid-call (a visitor's delete) leaves
    # the call's cost behind.
    held: dict[int, float] = field(default_factory=dict)
    _tickets: Iterator[int] = field(default_factory=itertools.count, repr=False)
    # calls waiting at admission for a hold to settle, woken by every release (:meth:`admit`)
    _waiters: list[asyncio.Future[None]] = field(default_factory=list, repr=False)

    @property
    def total_eur(self) -> float:
        return round(sum(line.est_eur for line in self.lines.values()), 4)

    @property
    def held_eur(self) -> float:
        return sum(self.held.values())

    @property
    def committed_eur(self) -> float:
        return self.total_eur + self.held_eur

    @property
    def exhausted(self) -> bool:
        """What is BOOKED has reached the ceiling: no call can be admitted again, for nothing booked comes back. Holds
        are not counted (L1 review I-1): a hold is a worst case its answer usually replaces with far less, and a call
        that meets one waits at :meth:`admit` rather than being refused — so a stage that reads this flag to decide
        whether to start more work must not stop on a hold either."""
        return self.total_eur >= self.budget_eur

    def check(self) -> None:
        if self.exhausted:
            raise BudgetExceeded(f"budget ceiling reached (≈€{self.total_eur:.2f} of €{self.budget_eur:.2f})")

    async def admit(self, eur: float, *, within: float | None = None) -> int:
        """Hold one call's worst case until its answer settles it (:meth:`release`, :meth:`book`) — the ceiling,
        reservation-aware (L1 item 2, REVISIONS 2 and 7):

        * booked has reached the ceiling: refused (:class:`BudgetExceeded`), as :meth:`check` refuses;
        * booked and held together are below it: admitted at once. The test and the hold are one step with no await
          between them, so of two calls the second sees the first's hold, and the most a run can pass its ceiling by
          is one call's worst case;
        * only holds of calls in flight reach it: the call WAITS for one of them to settle, then asks again. Refusing
          there ended a run's spending on worst cases that settled far lower a moment later — its queue written off,
          every approach draft of a gather lost — with a third of its budget unspent (L1 review I-1). Once nothing is
          held, what is booked decides, so the wait always ends.

        ``within`` bounds the wait (a visitor's clock): past it, :class:`OutOfTime`. A cancel while waiting holds
        nothing."""
        end = None if within is None else time.monotonic() + within
        while True:
            self.check()
            if self.committed_eur < self.budget_eur:
                ticket = next(self._tickets)
                self.held[ticket] = max(0.0, eur)
                return ticket
            left = None if end is None else end - time.monotonic()
            if left is not None and left <= 0:
                raise OutOfTime("the run's time limit was reached while calls in flight held its budget")
            waiter: asyncio.Future[None] = asyncio.get_running_loop().create_future()
            self._waiters.append(waiter)
            try:
                await asyncio.wait((waiter,), timeout=left)
            finally:
                if waiter in self._waiters:
                    self._waiters.remove(waiter)

    def release(self, ticket: int) -> None:
        """The call answered (its actual is added by :meth:`add`) or was refused before any work: nothing is held,
        and every call waiting at :meth:`admit` asks again."""
        self.held.pop(ticket, None)
        waiters, self._waiters = self._waiters, []
        for waiter in waiters:
            if not waiter.done():
                waiter.set_result(None)

    def book(self, ticket: int, seam: str, model: str, tokens_in: int, tokens_out: int, searches: int = 0, *,
             search_usd: float = USD_PER_WEB_SEARCH_CALL, service_tier: str = "") -> None:
        """A call whose answer never came: its reservation becomes a cost line at the worst case it held. A cost
        nobody knows is never counted as nothing. (The waiters :meth:`release` wakes run after this returns, so they
        see the line.)"""
        self.release(ticket)
        self.add(seam, model, tokens_in, tokens_out, searches, search_usd=search_usd, service_tier=service_tier)

    @staticmethod
    def cost_eur(model: str, tokens_in: int, tokens_out: int, searches: int = 0, cached_in: int = 0,
                 cache_write_in: int = 0, *, search_usd: float = USD_PER_WEB_SEARCH_CALL,
                 service_tier: str = "") -> float:
        """Priced by the model that actually answered (a fallback may have been used), with
        cached input at its real, lower rate. Two list-price rules a hosted product cannot skip,
        because the ceiling now guards a *client's* money (pricing page, read 2026-09-21): a cache
        **write** costs 1.25x the input rate, and a request over 272K input tokens is billed at 2x
        input / 1.5x output for the whole request. Both are applied to every model — an estimate
        may run high, never low. The tokens are scaled by the service tier that answered
        (:func:`tier_factor`); each search is priced at the rate of the tool that ran it."""
        usd_in, usd_cached, usd_out = price_for(model)
        if tokens_in > LONG_CONTEXT_TOKENS:
            usd_in, usd_cached, usd_out = usd_in * 2.0, usd_cached * 2.0, usd_out * 1.5
        written = max(0, min(cache_write_in, tokens_in - cached_in))
        fresh = max(0, tokens_in - cached_in - written)
        tokens_usd = (fresh * usd_in + written * usd_in * 1.25 + cached_in * usd_cached + tokens_out * usd_out) / 1e6
        return (tokens_usd * tier_factor(service_tier) + searches * search_usd) * USD_TO_EUR

    def add(self, seam: str, model: str, tokens_in: int, tokens_out: int, searches: int = 0,
            cached_in: int = 0, cache_write_in: int = 0, *, search_usd: float = USD_PER_WEB_SEARCH_CALL,
            service_tier: str = "") -> None:
        """One call's cost on its seam's line, priced by :meth:`cost_eur`."""
        eur = self.cost_eur(model, tokens_in, tokens_out, searches, cached_in, cache_write_in,
                            search_usd=search_usd, service_tier=service_tier)
        line = self.lines.setdefault(seam, CostLine(seam=seam))
        line.calls += 1
        line.model = model
        if service_tier:
            line.service_tier = service_tier
        line.input_tokens += tokens_in
        line.cached_tokens += cached_in
        line.output_tokens += tokens_out
        line.searches += searches
        line.est_eur += eur         # unrounded: rounded one by one, small charges added up to nothing
        scope = self.by_scope.setdefault(cost_scope.get(), {})
        scope[seam] = scope.get(seam, 0.0) + eur

    def note_call(self, seam: str, model: str, seconds: float, outcome: str) -> None:
        """One attempt's wall time and how it ended. Observability only: it prices nothing, holds nothing and never
        raises, so a bad value costs the figure and not the run."""
        try:
            seconds = float(seconds)
            seconds = seconds if 0.0 <= seconds < float("inf") else 0.0       # nan, a negative, infinity: no time at all
            stat = self.calls.setdefault(seam, CallStat(seam=seam))
            stat.model = model or stat.model
            stat.attempts += 1
            stat.seconds = round(stat.seconds + seconds, 3)
            stat.slowest_s = max(stat.slowest_s, round(seconds, 3))
            stat.outcomes[outcome] = stat.outcomes.get(outcome, 0) + 1
        except (TypeError, ValueError, OverflowError):
            log.warning("could not record a call's timing for %s", seam)

    def scope_eur(self, scope: str) -> float:
        return round(sum(self.by_scope.get(scope, {}).values()), 4)

    def refused(self, gate: str, n: int = 1) -> None:
        if n > 0:
            self.refusals[gate] = self.refusals.get(gate, 0) + n

    def note_free(self, seam: str, results: int) -> None:
        """A free tier did work (``docs/adr/0010``). It costs the client nothing, and the cost
        table should *show* that rather than leave the work invisible."""
        if results <= 0:
            return
        line = self.lines.setdefault(seam, CostLine(seam=seam, model="free source"))
        line.calls += results

    def note_spend(self, seam: str, tokens_in: int, tokens_out: int, eur: float, *,
                   model: str = "jev-latest", scope: str = "") -> None:
        """Record explicit spend from an external decision engine (e.g. Jev System One)."""
        line = self.lines.setdefault(seam, CostLine(seam=seam))
        line.calls += 1
        line.model = model
        line.input_tokens += tokens_in
        line.output_tokens += tokens_out
        line.est_eur += eur
        target_scope = scope if scope else cost_scope.get()
        s_dict = self.by_scope.setdefault(target_scope, {})
        s_dict[seam] = s_dict.get(seam, 0.0) + eur


@dataclass(frozen=True)
class _Worst:
    """The most one attempt can cost, in the terms an answer is priced in — what it is reserved at while in flight,
    and booked at when its answer never comes."""

    seam: str
    model: str
    tokens_in: int
    tokens_out: int
    searches: int
    search_usd: float
    service_tier: str

    @property
    def eur(self) -> float:
        return Meter.cost_eur(self.model, self.tokens_in, self.tokens_out, self.searches, search_usd=self.search_usd,
                              service_tier=self.service_tier)


_REASON = re.compile(r"[a-z_]{1,32}")


def answer_outcome(resp: Any, *, structured: bool) -> str:
    """How an ANSWERED request ended, in one word for the meter's call record: ``incomplete:<reason>`` (cut off at the
    output ceiling, or by the provider's content filter), ``failed``, ``refused`` (the model declined: a refusal part in
    its message), ``unparsed`` (a structured request with neither a parsed answer nor a tool call to run), else ``ok``.
    Reads attributes only, so a response of any shape gets an answer and none raises."""
    status = getattr(resp, "status", "")
    if status == "incomplete":
        reason = str(getattr(getattr(resp, "incomplete_details", None), "reason", "") or "")
        return f"incomplete:{reason if _REASON.fullmatch(reason) else 'other'}"
    if status in {"failed", "cancelled"}:
        return "failed"
    items = getattr(resp, "output", None) or []
    for item in items:
        for part in getattr(item, "content", None) or []:
            if getattr(part, "type", "") == "refusal":
                return "refused"
    if structured and getattr(resp, "output_parsed", None) is None \
            and not any(getattr(item, "type", "") == "function_call" for item in items):
        return "unparsed"
    return "ok"


def _whole(value: Any) -> bool:
    """A count a price can be worked out from. The SDK checks nothing, so a usage figure can be text, a fraction,
    NaN or negative: priced, those break the sum or lower what the run is known to have spent."""
    return type(value) is int and 0 <= value < 2**53


def cost_unreported(resp: Any) -> bool:
    """An answer that cannot settle its own reservation: it names no usage (the SDK types the field optional) or one
    that is not whole numbers, or it ended ``failed`` / ``cancelled`` — the provider may have run some of it and nobody
    says how much. It is BOOKED at the worst case, as a background job that ends so is
    (:meth:`OpenAILLM._await_background`): a cost nobody knows is never counted as nothing."""
    usage = getattr(resp, "usage", None)
    details = getattr(usage, "input_tokens_details", None)
    cached = [getattr(details, name, None) for name in ("cached_tokens", "cache_write_tokens")]
    counts = [getattr(usage, "input_tokens", None), getattr(usage, "output_tokens", None),
              *(count for count in cached if count is not None)]
    return not all(map(_whole, counts)) or getattr(resp, "status", "") in {"failed", "cancelled"}


def _is_response(resp: Any) -> bool:
    """Whether a 200 held a response at all. The SDK builds one from whatever came: a proxy's page is a string, another
    service's JSON an object with no output."""
    return isinstance(getattr(resp, "output", None), list) and all(
        isinstance(getattr(resp, name, None), (str, type(None))) for name in ("model", "status"))


def never_sent(exc: BaseException | None) -> bool:
    """Whether a request failed before any of it left this machine: nobody can have run it, so nobody billed it."""
    import httpx        # at call time, as the SDK is: whoever only wants this module's shapes loads no network code

    return isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout))


def failure_outcome(exc: BaseException) -> str:
    """How an attempt that got no answer ended: ``rate_limited`` (429), ``server_error`` (5xx), ``rejected`` (any other
    refusal before work), ``timeout`` or ``connection``."""
    from openai import APITimeoutError

    code = getattr(exc, "status_code", None)
    if isinstance(code, int):
        return "rate_limited" if code == 429 else "server_error" if code >= 500 else "rejected"
    return "timeout" if isinstance(exc, APITimeoutError) else "connection"


def count_refusal(llm: Any, gate: str) -> None:
    """``llm.meter.refused(gate)`` for an LLM whose meter keeps the counts. Another implementation or
    a test double may carry a narrower meter, and a counter is bookkeeping: it never costs a run."""
    refused = getattr(getattr(llm, "meter", None), "refused", None)
    if callable(refused):
        refused(gate)


class LLM(Protocol):
    meter: Meter
    provenance_sink: ProvenanceSink | None      # set per run by the engine; None records nothing

    # ``user`` is a string, or — for the one seam that reads a file (``doc.transcribe``) — a list of
    # Responses-API input messages whose content parts may include ``input_file``.
    async def structured(self, seam: str, system: str, user: str | list[Any], schema: type[T], *,
                         tier: Tier = "fast", max_output_tokens: int | None = None) -> T: ...

    async def search(self, seam: str, system: str, user: str, schema: type[T], *,
                     options: SearchOptions | None = None) -> tuple[T, list[SearchHit]]: ...

    async def agent(self, seam: str, system: str, user: str, schema: type[T], *, tools: list[ToolSpec],
                    options: SearchOptions | None = None, max_rounds: int = 6, tier: Tier = "strong",
                    max_tool_calls: int | None = None,
                    on_hits: HitsCallback | None = None) -> tuple[T, list[SearchHit]]: ...

    async def deep_search(self, seam: str, system: str, user: str, schema: type[T], *,
                          options: SearchOptions | None = None, max_tool_calls: int = 40,
                          max_wait_s: float = 600.0) -> tuple[T, list[SearchHit]]: ...

    async def describe(self) -> dict[str, Any]: ...


def _failure(exc: BaseException | None) -> str:
    """An API failure as a run may keep it — in ``runs.error``, in an ``error`` event, in front of a visitor: its class
    and HTTP status. Never its text, which quotes the provider's JSON body — project id, model access, request ids
    (ledger Ruling 30)."""
    if exc is None:
        return "no answer"
    status = getattr(exc, "status_code", None)
    return f"{type(exc).__name__} (HTTP {status})" if status else type(exc).__name__


@dataclass
class _Voice:
    """Whose loop a tool loop is. What a model thought is handed back to it encrypted, round after round, and no other
    model can read it: the loop stays with the model that ``wrote``, for as long as that one answers."""
    wrote: str = ""
    asked: str = ""         # the last one that was asked


_RUNNING = frozenset({"queued", "in_progress"})       # a background response's states before its end
# 400s about WHAT was sent rather than how: a page's text tripped the provider's filter, a replayed page is too long,
# the prompt is too large. Final — nothing optional is dropped for them, no model is skipped, no two-step search is
# tried, and the run is never flipped to stored state (L1 item 5).
_CONTENT_CODES = frozenset({"invalid_prompt", "content_policy_violation", "content_filter", "context_length_exceeded",
                            "string_above_max_length"})
# Bump when a seam's prompt changes in a way that makes the provider's cached prefix worthless: the cache key names the
# prompt family, so a new version starts a new family (docs/PIPELINE-STEP-3-4 D9).
PROMPT_VERSION = 1
_NEVER_DROPPED = frozenset({"max_output_tokens", "safety_identifier"})      # L1 REVISION 4
_OPTIONAL_EXTRAS = 11       # the ten extras ``_degrade`` can drop, and the search tool's rename to its preview name
# The seams whose whole answer is a few generated phrases, asked to be terse. Never one that copies text from a page: a
# shorter answer would cut the quote the grounding check needs.
_SHORT_ANSWER_SEAMS = frozenset({"replan.angles", "plan.followup"})
# What a refusal of the stateless replay itself names (L1 REVISION 3): the parameter that asks for stored state, or,
# in the message, the store switch or a replayed reasoning item ("Item with id 'rs_…' not found. Items are not
# persisted when `store` is set to false.").
_STATE_PARAMS = frozenset({"previous_response_id", "store"})
# reasoning handed back that the provider cannot read: written by a deployment, or a model, other than the one now asked
_STATE_CODES = frozenset({"invalid_encrypted_content"})
_STATE_WORDS = re.compile(r"`store`|\bstore\s+(?:is\s+)?set\b|previous_response_id|\breasoning items?\b"
                          r"|type 'reasoning'|\bid 'rs_")


def _error_fields(exc: BaseException) -> tuple[str, str, str]:
    """``(code, param, message)`` of a provider error, each lower-cased, "" when absent — read to CLASSIFY the error,
    never to quote it."""
    body = getattr(exc, "body", None)
    message = body.get("message") if isinstance(body, dict) else ""
    return (str(getattr(exc, "code", None) or "").lower(), str(getattr(exc, "param", None) or "").lower(),
            str(message or "").lower())


def _missing_scope(exc: BaseException) -> bool:
    """A refusal that says the KEY lacks a permission ("Missing scopes: model.request", "insufficient permissions") — the
    reading ``keycheck`` gives it. Never a reason to try the next model: every model on the ladder is refused the same way,
    and it is the account's fault (:class:`ProviderHealth`)."""
    text = _error_fields(exc)[2] or str(exc).lower()
    return "missing scope" in text or "insufficient permissions" in text


def _out_of_money(exc: BaseException) -> str:
    """The code of a 429 that is about MONEY, not pace — "" when it is not one. OpenAI's error docs and SDK name
    several: ``credit_balance_exhausted``, ``billing_not_active``, the organization, project and API-key spend limits,
    ``organization_usage_limit_exceeded`` and the older ``insufficient_quota`` (which may still arrive as the error's
    TYPE with another code). ``keycheck._NO_CREDIT`` is the table. None of them is retried, and each is the account's
    fault (:class:`ProviderHealth`), never a page's."""
    code = _error_fields(exc)[0]
    if code in _NO_CREDIT:
        return code
    body = getattr(exc, "body", None)
    kind = str((body.get("type") if isinstance(body, dict) else None) or getattr(exc, "type", None) or "").lower()
    return "insufficient_quota" if kind == "insufficient_quota" else ""


def _replayed_state(exc: BaseException) -> bool:
    """A 400 that refuses the stateless replay itself — the one kind that may flip a run to stored state."""
    code, param, message = _error_fields(exc)
    # the message is read for its first words only (security plan llm-flip-01): the provider's own sentence about a
    # replayed item opens the message, while a message that QUOTES the refused input carries a page's words after it
    return code in _STATE_CODES or (code not in _CONTENT_CODES
                                    and (param in _STATE_PARAMS or bool(_STATE_WORDS.search(message[:160]))))


def _open_location(sent: dict[str, Any]) -> bool:
    """Whether ``sent`` searched with the bare approximate location — the one that names no country."""
    return any(tool.get("user_location") == {"type": "approximate"} for tool in sent.get("tools") or [])


def _carried(feature: str, sent: dict[str, Any]) -> bool:
    """Whether the request ``sent`` carried the optional extra ``feature`` (a name ``OpenAILLM._degrade`` drops) —
    read from what was SENT, because a call alongside may have dropped it after this request was built."""
    include = sent.get("include") or []
    if feature == "include_sources":
        return "web_search_call.action.sources" in include
    if feature == "encrypted_reasoning":
        return "reasoning.encrypted_content" in include
    if feature in {"filters", "user_location", "return_token_budget"}:
        return any(feature in tool for tool in sent.get("tools") or [])
    if feature == "open_location":
        return _open_location(sent)
    if feature == "verbosity":
        return "verbosity" in (sent.get("text") or {})
    return feature in sent          # max_tool_calls, prompt_cache_key, service_tier: top-level parameters


def _retry_after(headers: Any) -> float | None:
    """Seconds a ``retry-after-ms`` or ``retry-after`` header asks for, or None (absent, or an HTTP date: the backoff
    decides instead)."""
    for name, scale in (("retry-after-ms", 0.001), ("retry-after", 1.0)):
        value = headers.get(name)
        if value is not None:
            try:
                return float(value) * scale
            except ValueError:
                return None
    return None


async def aclose_llm(llm: Any) -> None:
    """Close an implementation that holds a provider client, once its run or its one call is over.
    The offline LLM and the test doubles hold nothing and define no ``aclose``, so the seam stays two
    methods wide (``13`` §2) and this stays a duck-typed courtesy. Closing is best effort: a run must
    not fail on its way out because a socket would not shut."""
    closer = getattr(llm, "aclose", None)
    if closer is None:
        return
    try:
        await closer()
    except Exception as exc:
        log.warning("closing the provider client failed with %s", type(exc).__name__)


# what a search asked in two steps is told, so that its notes can be structured (``_search_then_structure``)
_PROSE = "\n\nAnswer in plain prose. For every item give its exact URL and copy any supporting quote verbatim."

_STRUCTURE_SYSTEM = ("Convert the research notes into the required structure. Use ONLY what the notes say: "
                     "copy names, URLs and quotes exactly, and never add an item the notes do not contain.")


class OpenAILLM:
    """OpenAI Responses API. Tools in use, and why (docs checked 2026-09-18):

    * **structured outputs** (``responses.parse``) — every seam returns a strict typed object.
    * **web_search** — always with an approximate ``user_location`` (the country, when there is one; left out, the
      provider localises to the United States), narrowed to given sites when a lane asks
      (``filters.allowed_domains``; the deny-list is enforced after the search, ledger Ruling 60), and
      the *complete* list of consulted URLs requested (``include: web_search_call.action.sources``),
      because every URL is a lead to fetch.
    * **function calling** — :meth:`agent` lets a reasoning model drive our own fetch gateway,
      which is ``identity/13``'s bounded exploration loop (seam 7).
    * **background mode** + ``return_token_budget`` — :meth:`deep_search`, opt-in.
    * **file inputs** (``input_file`` with inline ``file_data``) — the one way a seller's uploaded
      PDF becomes text (``doc.transcribe``): no PDF parser may be installed, and inline data leaves
      nothing behind in the key owner's Files API. Office files and lists are parsed locally.

    Every request is sent with ``store=False``, ``service_tier="default"`` (never whatever the project is set to),
    an output ceiling and — when hosted — a hashed end-user identifier (``docs/adr/0011``; docs checked 2026-09-21).
    The single exception is a **background** request (:meth:`deep_search`): it is retrieved by id after it completes,
    and only a stored response can be retrieved, so that one request is sent with ``store=True`` — and is
    deleted from the key owner's OpenAI project once it has been read, or cancelled and deleted
    when it is abandoned (:meth:`_await_background`).

    What the meter sees is what the provider bills: the SDK retries nothing behind its back, each
    attempt reserves its worst case inside a concurrency slot, and an attempt that may have been
    billed but never answered stays booked at that worst case (:meth:`_send`, ledger Ruling 37).

    Deliberately not used: ``file_search`` and vector stores (a seller's handful of documents fits
    in context; its citations carry no span to ground against, it cannot ingest a customer list,
    and those endpoints keep data until deleted), ``code_interpreter`` / ``shell`` / ``apply_patch`` / ``skills`` (nothing here
    executes code), ``image_generation``, ``tool_search`` (two tools need no registry), remote
    ``mcp`` (no credential-free server adds a source), and ``computer_use`` — it would browse
    outside the gateway, past the SSRF rules, robots.txt and the deny-list that are the point.
    """

    def __init__(self, settings: Settings, budget_eur: float, *, http_client: Any = None,
                 base_url: str | None = None) -> None:
        if not settings.openai_api_key:
            raise LLMUnavailable("OPENAI_API_KEY is not set. Put it in backend/.env and restart.")
        from openai import AsyncOpenAI, DefaultAsyncHttpxClient  # imported here so offline mode never needs the key

        self.s = settings
        self.meter = Meter(budget_eur=budget_eur, settings=settings)
        # Two decisions, both made here rather than left to the process's environment.
        #
        # The ROUTE: the SDK would otherwise build its own httpx client, and httpx trusts the
        # environment — an HTTPS_PROXY/HTTP_PROXY/ALL_PROXY anywhere in the process would send every
        # prompt, the client's key with it, through an endpoint the operator chose, TLS terminated
        # there. DefaultAsyncHttpxClient, not a bare AsyncClient, keeps the SDK's own defaults (its
        # connection limits and follow_redirects).
        #
        # The DESTINATION: without an explicit ``base_url`` the SDK reads OPENAI_BASE_URL from the
        # environment (openai/_client.py) and addresses that endpoint directly — no proxy needed,
        # and trust_env=False does not touch it. So the official endpoint is named here, from the
        # one constant hosting.py also refuses as a variable.
        #
        # hosting.load_hosting refuses both kinds of variable in hosted mode; these two arguments are
        # the half that does not depend on that list being complete, and the half local mode has too.
        # A caller that passes ``http_client`` or ``base_url`` owns that choice — the same decision
        # keycheck.check_key makes.
        #
        # ``max_retries=0``: an SDK retry is billed by the provider and seen by no meter. :meth:`_send`
        # retries instead, and meters every attempt.
        self._client = AsyncOpenAI(api_key=settings.openai_api_key, max_retries=0, timeout=CALL_TIMEOUT_S,
                                   base_url=base_url or OPENAI_BASE_URL,
                                   http_client=http_client or DefaultAsyncHttpxClient(trust_env=False,
                                                                                      timeout=CALL_TIMEOUT_S))
        self.retry_backoff_s = 0.5      # the first retry's wait, doubled per retry up to 8 s: the SDK's own schedule
        self._sem = asyncio.Semaphore(settings.llm_concurrency)
        self._models: dict[Tier, list[str]] = {
            "strong": [settings.model_strong] if settings.model_strong else list(STRONG_MODELS),
            "fast": [settings.model_fast] if settings.model_fast else list(FAST_MODELS),
        }
        self._no_reasoning: set[str] = set()
        self._resting: dict[str, float] = {}        # model -> when to ask it again (MODEL_REST_S), monotonic
        self._search_tool = "web_search"
        self._dropped: set[str] = set()      # optional search extras this account/model rejected
        self._lock = asyncio.Lock()
        self.poll_interval_s = 3.0
        # ``store=False``: nothing this engine sends is kept as application state in the key owner's
        # OpenAI project (the default keeps every prompt — prospects' names included — for 30 days,
        # outside our erasure primitive). The price is that the agent loop cannot lean on
        # ``previous_response_id`` and replays its own transcript instead. If an account rejects the
        # replay, this flips to True for the rest of the run and the loop goes back to stored state:
        # a privacy preference must never cost a run (docs/adr/0011).
        self._store = False
        # a stable, hashed per-user id so OpenAI can act on one abusive end user rather than on the
        # whole key (safety best practices); set per run by the hosted supervisor, absent locally
        self._safety_identifier = (settings.extra or {}).get("safety_identifier", "")[:64]
        # the provenance seam (plan workstream D), set by the engine per run: told, for every response that searched,
        # the addresses the search touched and the queries the provider says it ran. It records; it decides nothing.
        self.provenance_sink: ProvenanceSink | None = None
        # the dearest service tier an answer has reported this run: a call whose answer never comes is priced at it
        self._tier_seen = ""
        # a background response, by id: its reservation, until _await_background settles or books it
        self._pending: dict[str, tuple[int, _Worst, Tier, float]] = {}      # …and when the request was sent
        # A visitor's scout ends at its wall clock (L1 item 7): a call is given no more time than the run has left,
        # and one that would start after it is refused (OutOfTime). Started here, a moment before the run's own clock
        # (the engine builds this object just before its Ctx), so it can only run out first. Visitor runs only: a
        # hosted run can park at an approval, which moves the run's clock (Engine._await_user) and could not move
        # this one; a visitor's scout never parks (ledger Ruling 12: no review).
        self._deadline = time.monotonic() + settings.max_minutes * 60 if settings.visitor else None

    async def describe(self) -> dict[str, Any]:
        return {"provider": "openai", "strong": self._models["strong"][0], "fast": self._models["fast"][0],
                "search_tool": self._search_tool, "dropped_extras": sorted(self._dropped)}

    async def aclose(self) -> None:
        """The provider client holds the CLIENT's key and a pool of open sockets to OpenAI
        (``docs/adr/0011``: the key lives in memory for one run and is gone). Dropping the reference
        leaves both half-alive until a garbage collection nobody schedules — so the run that
        authorised the key closes it, as it closes the fetch gateway."""
        await self._client.close()

    # ── request construction ─────────────────────────────────────────────────

    def _search_tool_spec(self, o: SearchOptions, *, unlimited: bool = False) -> dict[str, Any]:
        tool: dict[str, Any] = {"type": self._search_tool, "search_context_size": o.context}
        # Always an approximate location: left out, the provider localises the search to the United States. With no
        # country (several, or one this code cannot map) the bare form says "nowhere in particular". The bare form has
        # its own degrade key, so a server that refuses only that one still gets the country of a search that has one.
        if "user_location" not in self._dropped:
            if o.country:
                tool["user_location"] = {"type": "approximate", "country": o.country}
            elif "open_location" not in self._dropped:
                tool["user_location"] = {"type": "approximate"}
        # A domain filter exists on `web_search` only — the preview tool rejects it — and only ``allowed_domains`` is
        # sent (ledger Ruling 60): the pinned SDK's ``Filters`` has no ``blocked_domains``, and the deny-list is
        # enforced after the search, by seed._accept and the gateway.
        if self._search_tool == "web_search" and "filters" not in self._dropped and o.allowed_domains:
            tool["filters"] = {"allowed_domains": o.allowed_domains[:100]}
        if unlimited and self._search_tool == "web_search" and "return_token_budget" not in self._dropped:
            tool["return_token_budget"] = "unlimited"
        return tool

    def _degrade(self, param: str, message: str, include: list[str], sent: dict[str, Any]) -> bool:
        """The optional extra the API NAMED in the error's ``param`` was rejected: drop it for the rest of the run.
        True = retry. Named by ``param``, never by a word in the message, which can quote what was sent — a page's
        text, a prospect's name (L1 REVISION 4). Within the one parameter the API named, ``include``, the message
        or the index tells which of the two includes it was.

        An extra already dropped by a call running alongside is retried once more by every call whose request
        ``sent`` was built before the drop and still carried it; a request built without it that is refused for it
        all the same ends the call — the next request would be the same one.

        Never the output ceiling or the end-user identifier (``llm-08``): without the first, one answer could spend
        without bound and nothing could be reserved for it; without the second, the provider loses the per-visitor
        attribution it acts on. A rejection of either ends the call, never the knob."""
        feature = ""
        if param.startswith("include") or "encrypted_content" in param:
            index = re.fullmatch(r"include\[(\d+)\]", param)
            named = (include[int(index.group(1))] if index and int(index.group(1)) < len(include)
                     else param if "encrypted_content" in param else message)
            feature = "encrypted_reasoning" if "encrypted_content" in named else "include_sources"
        else:
            for name, marks in (("filters", ("filters", "allowed_domains")), ("user_location", ("user_location",)),
                                ("return_token_budget", ("return_token_budget",)),
                                ("max_tool_calls", ("max_tool_calls",)),
                                ("prompt_cache_key", ("prompt_cache_key",)),
                                ("service_tier", ("service_tier",)), ("verbosity", ("verbosity",))):
                if any(mark in param for mark in marks):
                    feature = name
                    break
            if feature == "user_location" and _open_location(sent):
                feature = "open_location"
        if not feature:
            return False
        if feature in self._dropped:
            return _carried(feature, sent)
        log.warning("OpenAI rejected the optional %s; continuing without it", feature)
        self._dropped.add(feature)
        return True

    def _on_bad_request(self, exc: Any, model: str, search: SearchOptions | None, include: list[str],
                        sent: dict[str, Any]) -> str:
        """What a 400 asks of the call: "retry" (without what it named), "next_model", or "raise" — by the error's
        ``code`` and ``param``, never by its message alone (L1 item 5, REVISION 4). A 400 about WHAT was sent — a page
        that tripped the provider's filter, a replayed page too long — is final: nothing is dropped for it, no model
        is skipped. A 400 that names no parameter is final here too; :meth:`search` and :meth:`agent` decide
        whether it means something to them. ``sent`` is the refused request: a change a call alongside has already
        made is retried by a request built before it, never by one built after (see :meth:`_degrade`)."""
        code, param, message = _error_fields(exc)
        if code in _CONTENT_CODES:
            return "raise"
        if code == "model_not_found" or param == "model":
            return "next_model"
        if not param or param in _NEVER_DROPPED:
            return "raise"
        # "reasoning.encrypted_content" names the include, not reasoning: it must drop the include, not switch
        # reasoning off for the model
        if param.startswith("reasoning") and "encrypted_content" not in param:
            if model in self._no_reasoning:
                return "retry" if "reasoning" in sent else "raise"
            self._no_reasoning.add(model)
            return "retry"
        if search is not None and re.fullmatch(r"tools(\[0\])?(\.type)?", param):
            if self._search_tool == "web_search":
                self._search_tool = "web_search_preview"       # older accounts only know this name
                return "retry"
            if any(tool.get("type") == "web_search" for tool in sent.get("tools") or []):
                return "retry"
        return "retry" if self._degrade(param, message, include, sent) else "raise"

    def _worst(self, seam: str, model: str, system: str, input: Any, out_cap: int, kwargs: dict[str, Any],
               search_usd: float | None) -> _Worst:
        """The most one attempt can cost: the input it sends (estimated, as for an answer lost to a parse error),
        each search it may run with that search's content, and its output ceiling — priced as an answer is, at the
        dearest service tier seen this run."""
        searches = int(kwargs.get("max_tool_calls") or UNCAPPED_SEARCHES_EST) if search_usd is not None else 0
        tokens_in = _input_estimate(system, input) + searches * SEARCH_CONTENT_TOKENS_EST
        return _Worst(seam=seam, model=model, tokens_in=tokens_in, tokens_out=out_cap, searches=searches,
                      search_usd=search_usd or USD_PER_WEB_SEARCH_CALL, service_tier=self._tier_seen)

    def _reasons(self, model: str) -> bool:
        return model.startswith(("gpt-5", "gpt-6", "o")) and model not in self._no_reasoning

    def _search_usd(self, model: str) -> float:
        """What one search of ``model``'s costs, by the tool that runs it: the preview tool on a model that does not
        reason is $25 / 1k calls, everything else $10 (pricing page, 2026-09-29; security handoff llm-09)."""
        return (USD_PER_WEB_SEARCH_PREVIEW_CALL if self._search_tool == "web_search_preview"
                and not self._reasons(model) else USD_PER_WEB_SEARCH_CALL)

    def _time_left(self) -> float | None:
        return None if self._deadline is None else self._deadline - time.monotonic()

    def _call_timeout(self) -> float:
        """The time-out of the next attempt: the client's own, or — in a visitor's scout — no more than the run has
        left. :class:`OutOfTime` when nothing is left: the call is refused, not started."""
        left = self._time_left()
        if left is None:
            return CALL_TIMEOUT_S
        if left <= 0:
            raise OutOfTime("the run's time limit was reached")
        return min(CALL_TIMEOUT_S, left)

    def _retry_delay(self, exc: Exception, attempt: int) -> float | None:
        """Seconds to wait before attempt ``attempt + 1``, or None to give up — the SDK's own rules
        (openai/_base_client.py ``_should_retry`` and ``_calculate_retry_timeout``), moved here so that every attempt
        is metered. A quota refusal is money, not pace: never retried. A visitor's scout never waits past its clock."""
        from openai import APIConnectionError, APIStatusError

        if attempt >= RETRIES:
            return None
        wait: float | None = None
        if isinstance(exc, APIStatusError):
            if exc.status_code == 429 and _out_of_money(exc):
                return None
            after = _retry_after(exc.response.headers)
            if after is not None and after > _RETRY_AFTER_MAX_S:
                return None
            told = exc.response.headers.get("x-should-retry")
            if told == "false" or (told != "true" and exc.status_code not in {408, 409, 429}
                                   and exc.status_code < 500):
                return None
            if after is not None and 0 < after <= _RETRY_AFTER_MAX_S:
                wait = after
        elif not isinstance(exc, APIConnectionError):
            return None
        if wait is None:
            wait = min(self.retry_backoff_s * 2.0 ** attempt, _BACKOFF_MAX_S) * (1 - 0.25 * random.random())
        left = self._time_left()
        return None if left is not None and wait >= left else wait

    def _book(self, ticket: int, worst: _Worst) -> None:
        self.meter.book(ticket, worst.seam, worst.model, worst.tokens_in, worst.tokens_out, worst.searches,
                        search_usd=worst.search_usd, service_tier=worst.service_tier)

    async def _request(self, seam: str, tier: Tier, *, system: str, input: Any, schema: type[T] | None = None,
                       search: SearchOptions | None = None, functions: list[ToolSpec] | None = None,
                       effort: Effort = "low", voice: _Voice | None = None, **extra: Any) -> Any:
        """The one call path: model fallback, and recovery from every rejection that is about an
        *optional* parameter rather than about the request itself. The budget, the clock and the
        retries are per attempt, in :meth:`_send`; the answer comes back already metered. ``voice``: the
        tool loop this is a round of."""
        from openai import APIConnectionError, APIStatusError, APITimeoutError, BadRequestError, NotFoundError

        # at once, not after waiting for a slot: what is BOOKED only — holds of calls in flight are _send's admission
        # to weigh, and it waits for them rather than refusing (L1 review I-1)
        self.meter.check()
        self._call_timeout()        # the clock likewise (OutOfTime)
        unlimited = bool(extra.pop("unlimited_search", False))
        background = bool(extra.get("background"))
        out_cap = int(extra.pop("max_output_tokens", 0) or 0) or MAX_OUTPUT_TOKENS[
            "background" if background else tier]
        # The ONE exception to ``store=False``, and the reason the thorough search can finish at all:
        # a background response is read back later by id, and only a stored response can be retrieved
        # — an unstored one answers 400/404 for ever. It is retained in the key owner's OpenAI project
        # (the operator's, in every mode) for this one request, until _await_background deletes it.
        store = True if background else self._store
        last_error: Exception | None = None
        # Which rung answers, in one rule: a refusal that costs nothing is retried; a call whose rung stays silent or
        # refuses to the end turns to the next one; a rung that was silent is rested. ``silent`` are the rungs that did
        # not answer THIS call: passed over for it, and the rested ones left alone by the next calls for a while and then
        # asked again. Never dropped: a short outage of the provider would empty the ladder for the rest of the run
        silent: set[str] = set()
        silence: Exception | None = None
        waited_out = False          # one rung of this call has let a sent request time out
        # every retry that is not the last changes something — a model dropped from the ladder or passed over, an
        # optional extra dropped, reasoning switched off for a model, the search tool renamed — so the loop is bounded by
        # how much there is to change, not by a number that a longer ladder outgrows
        for _attempt in range(3 * len(self._models[tier]) + _OPTIONAL_EXTRAS + 1):
            left = [name for name in self._models[tier] if name not in silent]
            if not left:
                break
            if voice is not None:
                left.sort(key=lambda name: name != voice.wrote)         # the others keep their order
            model = next(iter(self._awake(left)), left[0])      # all of them resting: the provider is down, so as ever
            if voice is not None:
                voice.asked = model
            others = [name for name in left if name != model]   # what this call could turn to instead
            # whether a rested model is back is for one call to find out, with one request; the others go on without it
            trying = model in self._resting and model in self._awake(left)
            if trying:
                self._rest(model)
            kwargs: dict[str, Any] = {"model": model, "instructions": system, "input": input,
                                      "store": store, **extra}
            reasons = self._reasons(model)
            tools: list[dict[str, Any]] = []
            include: list[str] = []
            search_usd: float | None = None
            if search is not None:
                tools.append(self._search_tool_spec(search, unlimited=unlimited))
                if "include_sources" not in self._dropped:
                    include.append("web_search_call.action.sources")
                search_usd = self._search_usd(model)
            for fn in functions or []:
                tools.append({"type": "function", "name": fn.name, "description": fn.description,
                              "parameters": fn.parameters, "strict": True})
            # a stateless tool loop hands reasoning items back on the next round; without their
            # encrypted content the model would have to re-derive its own plan every round
            if functions and reasons and not self._store and "encrypted_reasoning" not in self._dropped:
                include.append("reasoning.encrypted_content")
            if tools:
                kwargs["tools"] = tools
            if include:
                kwargs["include"] = include
            if "max_tool_calls" in self._dropped:
                kwargs.pop("max_tool_calls", None)
            # never dropped (L1 REVISION 4): the ceiling bounds what one answer can cost, and is what it is reserved at
            kwargs["max_output_tokens"] = out_cap
            if self._safety_identifier:
                kwargs["safety_identifier"] = self._safety_identifier
            # which prompts share a prefix: the provider routes requests with the same key to the same cache, and a prefix
            # it has already read is billed at a tenth. The key names the SEAM and the prompt version — nothing of a run,
            # a visitor, a company or a person — and it is an optional extra like the search ones: refused once, dropped
            if getattr(self.meter.settings, "prompt_cache_key", False) and "prompt_cache_key" not in self._dropped:
                kwargs["prompt_cache_key"] = f"phiuto:{seam}:v{PROMPT_VERSION}"[:64]
            if reasons:
                kwargs["reasoning"] = {"effort": effort}
            # Standard, asked for by name: left out, the project's own setting decides, and a project set to Fast mode
            # would be billed above what a call was reserved at
            if "service_tier" not in self._dropped:
                kwargs["service_tier"] = "default"
            if (seam in _SHORT_ANSWER_SEAMS and model.startswith(("gpt-5", "gpt-6"))
                    and "verbosity" not in self._dropped):
                kwargs["text"] = {"verbosity": "low"}       # the SDK adds the schema's ``format`` beside it
            worst = self._worst(seam, model, system, input, out_cap, kwargs, search_usd)
            try:
                # an attempt that may be billed is not repeated on a stand-in rung, nor by the one call that finds out
                # whether a rested model is back; a refusal that costs nothing is, on every rung (:meth:`_send`)
                resp = await self._send(seam, tier, schema, kwargs, worst, background=background,
                                        retries=0 if silent or trying and others else RETRIES, waited=waited_out,
                                        others=others, probe=trying)
                self._resting.pop(model, None)
                if voice is not None:
                    voice.wrote = model
                return resp
            except ValidationError as exc:
                # The SDK parses the text into the schema *inside* the call, so an answer cut off at
                # the output ceiling surfaces here as invalid JSON and the response object — usage
                # included — is lost. It was billed all the same: _send booked the attempt at its worst
                # case — the ceiling, the most it can have produced, and an estimate of the input it read
                # (for a PDF transcription the larger half) — and the seam ends as a plain failure.
                raise LLMUnavailable(f"seam {seam}: the answer was cut off or was not valid JSON "
                                     f"({exc.error_count()} schema error(s))") from exc
            except NotFoundError as exc:
                last_error = exc
                if not await self._drop_model(tier, model):
                    break
            except BadRequestError as exc:
                last_error = exc
                action = self._on_bad_request(exc, model, search, include, kwargs)
                if action == "next_model":
                    if not await self._drop_model(tier, model):
                        break
                elif action == "raise":
                    raise
            except APIConnectionError as exc:       # a time-out too
                if background and not never_sent(exc.__cause__):
                    raise           # the job may have been made: it is not asked for a second time
                self._rest(model)
                if isinstance(exc, APITimeoutError) and not never_sent(exc.__cause__):
                    # each wait is CALL_TIMEOUT_S of the run's clock: the next rung is waited for once, and where none
                    # is awake the one repeat :meth:`_send` made was all
                    if waited_out or not self._awake(others):
                        raise
                    waited_out = True
                silent.add(model)
                silence = exc
            except APIStatusError as exc:
                last_error = exc
                if exc.status_code >= 500 and not background:   # a background create that failed may have made its job
                    silent.add(model)
                    self._rest(model)
                    silence = exc
                elif exc.status_code == 403 and "model" in str(exc).lower() and not _missing_scope(exc):
                    if not await self._drop_model(tier, model):   # a valid key whose project lacks this model
                        break
                elif exc.status_code in {401, 403}:
                    PROVIDER_HEALTH.fault()
                    raise LLMFatal(f"OpenAI rejected the API key ({exc.status_code}).") from exc
                elif exc.status_code == 429:
                    if money := _out_of_money(exc):
                        # money, not pace: no retry restores it and no later call of the run can succeed. Worded as the
                        # SDK words its errors, with the code and never the provider's message, so keycheck reads it as
                        # "no_credit" (Ruling 30: class and status only)
                        PROVIDER_HEALTH.fault()
                        raise LLMFatal(f"{type(exc).__name__}: Error code: 429 - {money}") from exc
                    # pace: the next rung is asked. This one answered, so it is not rested — and a probe that heard no
                    # worse than this takes back the rest it put on the model itself
                    if trying:
                        self._resting.pop(model, None)
                    silent.add(model)
                    silence = exc
                else:
                    raise
        if silence is not None:
            # a rung that is down or rate-limited passes by itself: not a model the account does not have
            raise silence
        raise LLMFatal(f"no usable {tier} model for seam {seam}: {_failure(last_error)}")

    async def _send(self, seam: str, tier: Tier, schema: type[T] | None, kwargs: dict[str, Any], worst: _Worst, *,
                    background: bool, retries: int, others: list[str], probe: bool, waited: bool) -> Any:
        """One request, retried where the SDK would have retried it (:meth:`_retry_delay`). Each attempt runs inside
        a concurrency slot and, first, is ADMITTED by the meter at its worst case (L1 REVISION 2: a check made before
        the slot let twelve queued calls each pass it at €0), waiting there while only the holds of calls in flight
        stand in its way (:meth:`Meter.admit`). Then:

        * an answer REPLACES the reservation with what it cost (:meth:`_record`) — unless it names no usage or says it
          failed (:func:`cost_unreported`), when the worst case is booked — or, for a background request, hands it to
          :meth:`_await_background`, which settles it however the job ends;
        * a refusal before any work — any 4xx — releases it, and so does a request that was never sent
          (:func:`never_sent`): nothing was billed;
        * a time-out, a lost connection, a 5xx, a cancel, an answer that is no response or is lost to the SDK's own
          parse: the provider may have billed it, so it stays BOOKED at the worst case (REVISION 7: a visitor's delete
          mid-call must not book the call at zero), and a retry reserves again — each attempt is booked once.

        A refusal before any work is retried :data:`RETRIES` times; any other failure ``retries`` times. ``others`` are
        the rungs this call could turn to instead: while one of them is awake, a request that was sent and timed out is
        not sent to this model again, and a model another call has found down is not retried (``probe``: this call put
        the rest on it itself, to ask alone). With none awake, a time-out is repeated once, unless the call has already
        ``waited`` one out on another rung. A background request creates a job, so it is sent again only where no job
        can have been made: a lost answer would leave one running, billed, with no id to cancel or delete it by."""
        from openai import APIConnectionError, APIStatusError, APITimeoutError

        attempt, timed_out = -1, int(waited)
        while True:
            attempt += 1
            async with self._sem:
                ticket, timeout = await self._admit(worst)
                started = time.monotonic()
                try:
                    if schema is not None:
                        resp = await self._client.responses.parse(text_format=schema, timeout=timeout, **kwargs)
                    else:
                        resp = await self._client.responses.create(timeout=timeout, **kwargs)
                except APIStatusError as exc:
                    if exc.status_code >= 500:
                        self._book(ticket, worst)
                    else:
                        self.meter.release(ticket)
                    self.meter.note_call(seam, worst.model, time.monotonic() - started, failure_outcome(exc))
                    failure: Exception = exc
                except APIConnectionError as exc:       # a time-out too
                    if never_sent(exc.__cause__):
                        self.meter.release(ticket)
                    else:                               # sent, perhaps run, never answered
                        self._book(ticket, worst)
                    self.meter.note_call(seam, worst.model, time.monotonic() - started, failure_outcome(exc))
                    failure = exc
                except BaseException as exc:
                    self._book(ticket, worst)
                    if isinstance(exc, ValidationError):    # the SDK's own parse of an answer cut off or not JSON
                        self.meter.note_call(seam, worst.model, time.monotonic() - started, "unparsed")
                    elif isinstance(exc, Exception):        # an error of a kind not named above; a cancel is no outcome
                        self.meter.note_call(seam, worst.model, time.monotonic() - started, "error")
                    if isinstance(exc, _UNREADABLE) and not isinstance(exc, ValidationError):
                        raise LLMUnavailable(f"seam {seam}: the answer could not be read "
                                             f"({type(exc).__name__})") from exc
                    raise
                else:
                    if not _is_response(resp) or background and not (isinstance(resp.id, str) and resp.id):
                        self._book(ticket, worst)
                        self.meter.note_call(seam, worst.model, time.monotonic() - started, "unparsed")
                        raise LLMUnavailable(f"seam {seam}: what answered was not a model response")
                    PROVIDER_HEALTH.ok()                # an answered request: the account works
                    if background:
                        self._pending[resp.id] = (ticket, worst, tier, started)
                    else:
                        if cost_unreported(resp):
                            self._book(ticket, worst)
                        else:
                            self.meter.release(ticket)
                            self._record(seam, tier, resp, worst.search_usd)
                        self.meter.note_call(seam, getattr(resp, "model", "") or worst.model, time.monotonic() - started,
                                             answer_outcome(resp, structured=schema is not None))
                    return resp
            status = getattr(failure, "status_code", None)
            refused = isinstance(status, int) and status < 500          # before any work: it cost nothing
            delay = self._retry_delay(failure, attempt) if attempt < (RETRIES if refused else retries) else None
            if background and not (never_sent(failure.__cause__) or status == 429):
                delay = None
            if isinstance(failure, APITimeoutError) and not never_sent(failure.__cause__):
                timed_out += 1          # each one is CALL_TIMEOUT_S of the run's clock, and is booked
                if timed_out > 1 or self._awake(others):
                    delay = None
            # another call has found this model down meanwhile, and there is one to turn to
            if not probe and not self._awake([worst.model]) and self._awake(others):
                delay = None
            if delay is None:
                raise failure
            await asyncio.sleep(delay)

    async def _admit(self, worst: _Worst) -> tuple[int, float]:
        """An attempt's ticket at the meter, and its time-out. The run's clock may have run out while the call waited
        for its slot, or while it waited at the meter — then :class:`OutOfTime`, and nothing is held: nothing was
        sent."""
        self._call_timeout()
        ticket = await self.meter.admit(worst.eur, within=self._time_left())
        try:
            return ticket, self._call_timeout()
        except OutOfTime:
            self.meter.release(ticket)
            raise

    def _rest(self, model: str) -> None:
        self._resting[model] = time.monotonic() + MODEL_REST_S

    def _awake(self, models: list[str]) -> list[str]:
        """Those of ``models`` that are not resting."""
        return [name for name in models if self._resting.get(name, 0.0) <= time.monotonic()]

    async def _drop_model(self, tier: Tier, model: str) -> bool:
        """Take a model the account does not have off the ladder. True = retry is worthwhile."""
        async with self._lock:
            models = self._models[tier]
            if model not in models:
                return True   # a concurrent call already took it off
            if len(models) == 1:
                return False  # nothing left to fall back to
            log.warning("model %s unavailable; it is off the %s ladder for this run", model, tier)
            models.remove(model)
            return True

    def _record(self, seam: str, tier: Tier, resp: Any, search_usd: float = USD_PER_WEB_SEARCH_CALL) -> None:
        """An answer's cost as the provider reports it: its usage, its searches at the rate of the tool that ran
        them, and the service tier it was answered in (L1 REVISION 5: a project set to Fast mode is billed about
        twice what was metered). Every ``web_search_call`` is counted, though only those whose action is a search
        are billed (an ``open_page`` is not): the over-count is the safe side."""
        usage = getattr(resp, "usage", None)
        details = getattr(usage, "input_tokens_details", None)
        searches = sum(1 for item in (resp.output or []) if getattr(item, "type", "") == "web_search_call")
        service_tier = str(getattr(resp, "service_tier", "") or "")
        if tier_factor(service_tier) > tier_factor(self._tier_seen):
            self._tier_seen = service_tier
        self.meter.add(seam, getattr(resp, "model", "") or self._models[tier][0],
                       getattr(usage, "input_tokens", 0) or 0, getattr(usage, "output_tokens", 0) or 0,
                       searches, getattr(details, "cached_tokens", 0) or 0,
                       getattr(details, "cache_write_tokens", 0) or 0, search_usd=search_usd,
                       service_tier=service_tier)

    @staticmethod
    def _unparsed(seam: str, resp: Any, what: str) -> LLMUnavailable:
        """Why there is no parsed output — a truncation is a different instruction to the caller
        (ask for less, or split the input) than a refusal."""
        if getattr(resp, "status", "") == "incomplete":
            reason = getattr(getattr(resp, "incomplete_details", None), "reason", "") or "unknown"
            return LLMUnavailable(f"seam {seam}: the answer was cut off ({reason}) before it was complete")
        return LLMUnavailable(f"seam {seam}: {what}")

    @staticmethod
    def _hits(resp: Any) -> list[SearchHit]:
        """Citations first, then every other URL the search consulted; a page the provider opened is ``opened``."""
        hits: dict[str, SearchHit] = {}
        for item in resp.output or []:
            for content in getattr(item, "content", None) or []:
                for ann in getattr(content, "annotations", None) or []:
                    url = _strip_tracking(getattr(ann, "url", "") or "")
                    if getattr(ann, "type", "") == "url_citation" and url:
                        hits.setdefault(url, SearchHit(url=url, title=getattr(ann, "title", "") or ""))
        for item in resp.output or []:
            if getattr(item, "type", "") != "web_search_call":
                continue
            action = getattr(item, "action", None)
            for source in getattr(action, "sources", None) or []:
                url = _strip_tracking(getattr(source, "url", "") or "")
                if url.startswith("http"):
                    hits.setdefault(url, SearchHit(url=url, cited=False))
            opened = getattr(action, "url", None)       # open_page / find_in_page actions
            if isinstance(opened, str) and opened.startswith("http") and (url := _strip_tracking(opened)):
                hits.setdefault(url, SearchHit(url=url, cited=False)).opened = True
        return list(hits.values())

    @staticmethod
    def _queries(resp: Any) -> list[str]:
        """The queries the provider says it ran — ``action.query`` and ``action.queries`` of each search call — once
        each, in order. The pinned SDK returns them (``ActionSearch``); a response that carries none gives []."""
        found: dict[str, None] = {}
        for item in resp.output or []:
            if getattr(item, "type", "") != "web_search_call":
                continue
            action = getattr(item, "action", None)
            for query in (getattr(action, "query", None), *(getattr(action, "queries", None) or [])):
                if isinstance(query, str) and query.strip():
                    found.setdefault(" ".join(query.split()), None)
        return list(found)

    def _tell_provenance(self, seam: str, resp: Any, hits: list[SearchHit]) -> None:
        """``provenance_sink`` for one response that searched: ``hits`` and the queries the provider ran. Never raises —
        the record of a search must not cost the search."""
        if self.provenance_sink is None or not any(getattr(item, "type", "") == "web_search_call"
                                                   for item in resp.output or []):
            return
        try:
            self.provenance_sink(hits, {"seam": seam, "queries": self._queries(resp)})
        except Exception as exc:
            log.warning("recording a search's sources failed with %s", type(exc).__name__)

    # ── the seams' four shapes ───────────────────────────────────────────────

    async def structured(self, seam: str, system: str, user: str | list[Any], schema: type[T], *,
                         tier: Tier = "fast", max_output_tokens: int | None = None) -> T:
        """``user`` may be a list of input messages so a seam can attach a file the seller uploaded
        (``input_file`` with inline ``file_data`` — nothing is left in the Files API)."""
        extra: dict[str, Any] = {"max_output_tokens": max_output_tokens} if max_output_tokens else {}
        resp = await self._request(seam, tier, system=system, input=user, schema=schema, **extra)
        if resp.output_parsed is None:
            raise self._unparsed(seam, resp, "the model returned no parseable output (refusal or truncation)")
        return resp.output_parsed

    async def search(self, seam: str, system: str, user: str, schema: type[T], *,
                     options: SearchOptions | None = None) -> tuple[T, list[SearchHit]]:
        from openai import BadRequestError

        options = options or SearchOptions()
        capped: dict[str, Any] = {"max_tool_calls": options.max_tool_calls} if options.max_tool_calls else {}
        try:
            resp = await self._request(seam, "strong", system=system, input=user, schema=schema,
                                       search=options, effort=options.effort, **capped)
        except BadRequestError as exc:
            if _error_fields(exc)[0] in _CONTENT_CODES:
                raise           # about what was asked, not how: two steps would only ask it again
            # Some model/account combinations refuse a tool call and strict structured output in
            # one request. Rather than lose the run at its first search, do it in two steps:
            # search to prose with citations, then structure that prose. One cheap extra call.
            # the TYPE only: a 400 from the Responses API quotes the input it refused, which can be a
            # prospect's name or a page's text, and a container log is outside erasure (engine.py)
            log.warning("search+schema rejected for %s (%s); falling back to two steps", seam, type(exc).__name__)
            return await self._search_then_structure(seam, system, user, schema, options, **capped)
        hits = self._hits(resp)
        self._tell_provenance(seam, resp, hits)             # the search ran, whether or not its answer parses
        if resp.output_parsed is None:
            raise LLMUnavailable(f"seam {seam}: search returned no parseable output")
        return resp.output_parsed, hits

    async def _search_then_structure(self, seam: str, system: str, user: str, schema: type[T],
                                     options: SearchOptions, **extra: Any) -> tuple[T, list[SearchHit]]:
        max_wait_s = float(extra.pop("max_wait_s", 0) or 0)      # ours, not OpenAI's — never sent
        background = bool(extra.get("background"))
        resp = await self._request(seam, "strong", system=system + _PROSE, input=user, search=options,
                                   effort=options.effort, **extra)
        if background:          # stored, however it answered: read to its end, then deleted
            resp = await self._await_background(seam, resp, max_wait_s)
        hits = self._hits(resp)
        self._tell_provenance(seam, resp, hits)
        parsed = await self.structured(f"{seam}.structure", _STRUCTURE_SYSTEM, resp.output_text or "",
                                       schema, tier="fast")
        return parsed, hits

    async def agent(self, seam: str, system: str, user: str, schema: type[T], *, tools: list[ToolSpec],
                    options: SearchOptions | None = None, max_rounds: int = 6, tier: Tier = "strong",
                    max_tool_calls: int | None = None,
                    on_hits: HitsCallback | None = None) -> tuple[T, list[SearchHit]]:
        """A bounded tool-using loop. The model may search the web and may call the function tools
        it is given; each function runs in OUR process, through OUR gateway. Hard caps: rounds
        here, fetches in the handler, euros in the meter. Its final answer is still only a typed
        proposal — the caller grounds every value before believing it.

        ``max_tool_calls`` caps the provider's OWN tool calls (web searches) inside one request —
        without it a single round may search as often as it likes, and the meter only learns the
        cost when the round ends. ``tier`` lets a cheap specialist run on the fast model.

        ``on_hits`` (ledger Ruling 57) is told each round's NEW search hits — the addresses the provider's
        search showed the model this round — before that round's function calls run, so a caller can let
        its fetch tool open exactly what the model was shown (``strategy.fetch_page``'s allow-list). Once
        per round that found any; None changes nothing."""
        from openai import BadRequestError

        voice, starts = _Voice(), 0
        while True:
            starts += 1
            stored = self._store
            try:
                return await self._agent_loop(seam, system, user, schema, tools, options, max_rounds, tier, max_tool_calls,
                                              on_hits, voice)
            except BadRequestError as exc:
                # Only a refusal of the stateless replay ITSELF flips the run (L1 item 5, REVISION 3): a page that trips
                # the provider's prompt filter (``invalid_prompt``) or any other 400 must not put the rest of the run's
                # prompts — page text, prospects — into stored state in the key owner's project.
                if stored or not _replayed_state(exc):
                    raise
                # Either way the loop starts again: the gateway's run cache makes the pages it already opened free the
                # second time. The type only in the log: the message quotes the refused input.
                if _error_fields(exc)[0] in _STATE_CODES and voice.asked != voice.wrote:
                    # the model that began the loop was busy or down, and its stand-in cannot read what it thought: no
                    # refusal by the account, so nothing is stored for it. The stand-in has the loop from its start
                    if starts >= len(self._models[tier]):
                        raise
                    log.warning("the model changed in the middle of %s; starting it again", seam)
                    voice.wrote = voice.asked
                    continue
                # The stateless replay was refused. Go back to stored conversation state for the rest of this run.
                log.warning("stateless tool loop rejected for %s (%s); falling back to stored state",
                            seam, type(exc).__name__)
                self._store = True

    async def _agent_loop(self, seam: str, system: str, user: str, schema: type[T], tools: list[ToolSpec],
                          options: SearchOptions | None, max_rounds: int, tier: Tier, max_tool_calls: int | None,
                          on_hits: HitsCallback | None, voice: _Voice) -> tuple[T, list[SearchHit]]:
        by_name = {t.name: t for t in tools}
        stored = self._store        # to its end: a loop alongside may flip the run, and what this one began is not stored
        max_tool_calls = max_tool_calls or (options.max_tool_calls if options else None)
        hits: dict[str, SearchHit] = {}
        request_input: Any = user
        transcript: list[Any] = [{"role": "user", "content": user}]   # what a stateless round replays
        previous: str | None = None
        for round_no in range(max_rounds + 1):
            final = round_no == max_rounds
            extra: dict[str, Any] = {"tool_choice": "none"} if final else {}
            if previous:
                extra["previous_response_id"] = previous
            if max_tool_calls and not final and options is not None:
                extra["max_tool_calls"] = max_tool_calls      # dropped by _request if the API rejects it
            resp = await self._request(seam, tier, system=system, input=request_input, schema=schema,
                                       search=None if final else options, functions=tools,
                                       effort=(options.effort if options else "low"), voice=voice, **extra)
            new = [hit for hit in self._hits(resp) if hit.url not in hits]
            for hit in new:
                hits[hit.url] = hit
            self._tell_provenance(seam, resp, new)
            if on_hits is not None and new:
                on_hits(new)        # before this round's calls run: what was just shown may be opened now
            calls = [i for i in resp.output or [] if getattr(i, "type", "") == "function_call"]
            if not calls:
                if resp.output_parsed is None:
                    raise self._unparsed(seam, resp, "the agent ended without a parseable answer")
                return resp.output_parsed, list(hits.values())

            async def run(call: Any) -> dict[str, Any]:
                spec = by_name.get(call.name)
                try:
                    out = await spec.handler(json.loads(call.arguments or "{}")) if spec else f"ERROR: no tool named {call.name}"
                except BudgetExceeded:
                    raise
                except Exception as exc:  # a tool failure is information for the model, not a crash
                    out = f"ERROR: {type(exc).__name__}: {exc}"
                return {"type": "function_call_output", "call_id": call.call_id, "output": out}

            outputs = list(await asyncio.gather(*(run(c) for c in calls)))
            if stored:
                request_input, previous = outputs, resp.id
            else:
                transcript += [_replayable(item) for item in resp.output or []] + outputs
                request_input = list(transcript)
        raise LLMUnavailable(f"seam {seam}: the agent did not finish")   # unreachable: the last round forbids tools

    async def deep_search(self, seam: str, system: str, user: str, schema: type[T], *,
                          options: SearchOptions | None = None, max_tool_calls: int = 40,
                          max_wait_s: float = 600.0) -> tuple[T, list[SearchHit]]:
        """OpenAI's long-running agentic search: high reasoning effort, an uncapped search-result
        budget, run in background mode and polled. Minutes, not seconds — opt-in only."""
        options = SearchOptions(**{**(options or SearchOptions()).__dict__, "effort": "high", "context": "high"})
        return await self._search_then_structure(
            seam, system, user, schema, options, background=True, max_tool_calls=max_tool_calls,
            unlimited_search=True, max_wait_s=max_wait_s)

    def deep_search_worst_eur(self, system: str, user: str, *, max_tool_calls: int = 40) -> float:
        """What :meth:`deep_search`'s job for this question would be held at, for whoever decides to start one: the
        meter admits a call of any size while anything is left, so a job several times the ceiling is booked in full."""
        ladder = self._models["strong"]
        model = next(iter(self._awake(ladder)), ladder[0])          # the one that would be asked now
        return self._worst("seed.deep", model, system + _PROSE, user, MAX_OUTPUT_TOKENS["background"],
                           {"max_tool_calls": max_tool_calls}, self._search_usd(model)).eur

    async def _await_background(self, seam: str, resp: Any, max_wait_s: float) -> Any:
        """Poll a background response to its end; one whose POST already answered it ended needs no poll.

        The job was sent with ``store=True`` — only a stored response can be retrieved — so however this ends, it is
        DELETED from the key owner's project (security handoff ``llm-02``): the copy would otherwise sit there, the
        prompt with it, for 30 days — a job that answered its POST already completed included (L1 review M-2). One
        that never finished — our deadline, a cancel of the run, a poll that failed — is cancelled first. Its
        reservation, handed over by :meth:`_send`, is REPLACED by the usage reported for a job that ran to its own
        end (completed, or incomplete at a limit); any other end books the worst case (REVISIONS 3 and 7): a failed
        or abandoned job was billed for what it did, and nobody reports how much."""
        ticket, worst, tier, started = self._pending.pop(resp.id)
        response_id, settled = resp.id, False
        try:
            deadline = time.monotonic() + (max_wait_s or 600.0)
            while resp.status in _RUNNING:
                if time.monotonic() > deadline:
                    raise LLMUnavailable(f"seam {seam}: the background search did not finish in {max_wait_s:.0f}s")
                await asyncio.sleep(self.poll_interval_s)
                resp = await self._poll(response_id)
            if resp.status in {"completed", "incomplete"} and not cost_unreported(resp):
                self.meter.release(ticket)
                self._record(seam, tier, resp, worst.search_usd)
                self.meter.note_call(seam, getattr(resp, "model", "") or worst.model, time.monotonic() - started,
                                     answer_outcome(resp, structured=False))
                settled = True
            if resp.status != "completed":
                raise LLMUnavailable(f"seam {seam}: the background search ended as '{resp.status}'")
            return resp
        finally:
            if not settled:
                self._book(ticket, worst)
                status = getattr(resp, "status", "")
                ended = ("failed" if status in {"failed", "cancelled"} else
                         answer_outcome(resp, structured=False) if status in {"completed", "incomplete"} else "abandoned")
                self.meter.note_call(seam, worst.model, time.monotonic() - started, ended)    # our deadline, a poll, a cancel
            await self._discard_through_cancels(response_id, running=getattr(resp, "status", "") in _RUNNING)

    async def _poll(self, response_id: str) -> Any:
        """``responses.retrieve``, retried as a request is (the client retries nothing itself). Not metered: reading a
        response back is not billed."""
        from openai import APIConnectionError, APIStatusError

        attempt = -1
        while True:
            attempt += 1
            try:
                resp = await self._client.responses.retrieve(response_id, timeout=self._call_timeout())
            except (APIConnectionError, APIStatusError) as exc:
                delay = self._retry_delay(exc, attempt)
                if delay is None:
                    raise
                await asyncio.sleep(delay)
                continue
            except _UNREADABLE as exc:
                raise LLMUnavailable(f"the stored response could not be read ({type(exc).__name__})") from exc
            if not _is_response(resp):
                raise LLMUnavailable("what answered was not a model response")
            return resp

    async def _discard_through_cancels(self, response_id: str, *, running: bool) -> None:
        """:meth:`_discard` as ONE task awaited through a shield (the idiom of ``Engine._close``): a second cancel — a
        double click on delete, the supervisor's net — cannot cut the clean-up short and leave the stored prompt in the key
        owner's project for 30 days (``llm-02``: however a job ends, it is deleted). A cancel that arrived mid-way is raised
        again once the clean-up is done."""
        cleaning = asyncio.ensure_future(self._discard(response_id, running=running))
        interrupted = False
        while not cleaning.done():
            try:
                await asyncio.shield(cleaning)
            except asyncio.CancelledError:
                interrupted = True
        if interrupted:
            raise asyncio.CancelledError

    async def _discard(self, response_id: str, *, running: bool) -> None:
        """Cancel (when still ``running``) and delete one stored response. Best effort and bounded: the run has what
        it needs, or has ended, and a clean-up must not cost it. Logged by exception TYPE only — a provider's error
        text can quote the stored input."""
        steps = [("cancel", self._client.responses.cancel)] if running else []
        for what, step in (*steps, ("delete", self._client.responses.delete)):
            try:
                await asyncio.wait_for(step(response_id), _CLEANUP_TIMEOUT_S)
            except Exception as exc:
                log.warning("could not %s a stored background response: %s", what, type(exc).__name__)


# The same generous rule as documents.pdf_input_tokens, restated here so the seam does not import
# the upload module: a page per 60 KB of PDF, 3,000 tokens a page.
_PDF_BYTES_PER_PAGE_EST = 60_000
_PDF_TOKENS_PER_PAGE_EST = 3_000


def _input_estimate(system: str, value: Any) -> int:
    """Input tokens a request probably costs — what an attempt is reserved at, and booked at when its
    answer is lost: four characters a token for text, the PDF rule for an inline file. A replayed
    item without ``content`` (a function call, its output, a reasoning item) goes back whole."""
    total = len(system or "") // 4
    if isinstance(value, str):
        return total + len(value) // 4
    for message in value or []:
        if isinstance(message, dict) and "content" not in message:
            total += len(json.dumps(message, default=str)) // 4
            continue
        content = message.get("content") if isinstance(message, dict) else None
        for part in ([content] if isinstance(content, str) else content or []):
            if isinstance(part, str):
                total += len(part) // 4
            elif isinstance(part, dict):
                total += len(str(part.get("text") or "")) // 4
                data = str(part.get("file_data") or "")
                if data:
                    raw_bytes = len(data) * 3 // 4             # base64 → bytes
                    total += (raw_bytes // _PDF_BYTES_PER_PAGE_EST + 1) * _PDF_TOKENS_PER_PAGE_EST
    return total


def _replayable(item: Any) -> dict[str, Any]:
    """One output item in the shape the API accepts back as *input*. ``responses.parse`` decorates
    items with client-side fields (``parsed``, ``parsed_arguments``) that are not part of the wire
    format; everything else — reasoning items with their encrypted content, function calls, search
    calls, messages — goes back exactly as it came."""
    data = item.model_dump(mode="json", exclude_none=True) if hasattr(item, "model_dump") else dict(item)
    data.pop("parsed_arguments", None)
    for part in data.get("content") or []:
        if isinstance(part, dict):
            part.pop("parsed", None)
    return data


def _strip_tracking(url: str) -> str:
    """``url`` without its campaign parameters, or "" when it cannot be read as an address at all (``http://[2``):
    every caller drops "", so one broken row in a search answer costs that row and not the whole answer."""
    from urllib.parse import parse_qsl, urlencode, urlparse

    try:
        parsed = urlparse(url)
    except ValueError:
        return ""
    query = [(k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=True)
             if not k.lower().startswith("utm_")]
    return parsed._replace(query=urlencode(query)).geturl()
