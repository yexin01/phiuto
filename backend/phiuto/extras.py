"""``extras`` — the ONE seam the nine extras plug into (an extra study: no lane of its own, no SourceRow of its own).

The extras are small, free, deterministic-first studies that run beside the engine's own rungs, each one a module of
its own with its own tests and its own integration note: ``ats`` (live hiring by team from the company's own ATS
board), ``sitefacts`` (markets, currencies, motion and declared identity from pages already read), ``marketsize``
(official segment counts), ``dnsfacts`` (mail platform and SaaS stack from public DNS), ``newsroom`` (the company's
own press events), ``timeline`` (dated site changes), ``registers_fr`` (a France register rung), ``gleif``
(corporate group roll-up) and ``moderation`` (a content net over a public scout's page). Wired one by one, the
engine would change in a dozen places; wired through this module it changes in a few:

* **per company** — :func:`company_extras` runs ats, sitefacts, dnsfacts, newsroom, timeline and gleif
  CONCURRENTLY for one assessed company, each under :func:`~phiuto.extras_types.quietly` with its own deadline, so
  one extra failing or running out of time never touches another, and returns a :class:`CompanyExtras`: signals,
  competitor views, JSON-plain facts and provenance rows for the caller to record;
* **per run** — :func:`run_extras` / :func:`start_run_extras` run the market study once;
* **the registers** — :func:`extra_registers`, :func:`bind_registers` and :data:`EXTRA_REGISTER_HOSTS` add France;
* **deliver time** — :func:`group_rollup` (one lead per corporate group), :func:`scrub_facts` (the second net, re-run
  with the names the run learned since), :func:`public_lead` / :func:`public_group` / :func:`public_market` (what a
  visitor's page may carry) and :func:`moderate_public`.

What this module does NOT do: it reads no environment variable and no ``Settings`` (:meth:`ExtrasFlags.from_env` is
a pure function of the mapping it is given); it never writes to the store (the caller records the rows through
``Ctx.record_source``, which keeps ONE writer for the ``sources`` table); it makes no request of its own — an API
call goes through the ONE :class:`ExtrasApiClient` it builds from the host sets of the extras that are switched ON
(a host of an extra that is off is not on the client's allow-list, so "flags off ⇒ no request" holds at the network
layer too), a company's own page through the gateway the caller passes.

Import order. ``signals`` and ``registers`` will import this module, ``ats`` imports ``signals``, and
``registers_fr`` imports ``registers``: so ``ats`` and ``registers_fr`` are imported inside the functions that need
them, and every other extra is bound as a MODULE (``from . import dnsfacts``) and read at call time, never
``from .dnsfacts import X`` and never an attribute at import time. ``tests/test_extras.py`` runs every order in fresh
interpreters, with ``signals`` and ``registers`` made to import this module first.

Honesty. Every fact carries the basis its module gave it ("read from the company's own sitemap", "DNS record",
"Eurostat SBS 2023", "site says"). A fact this facade could not vouch for as JSON-plain is dropped, not coerced.

The last net (final review 2026-09-30, C1 and C2). Each module screens the third-party text it lets out, and this
facade screens it once more at the seam, so that one module's gap is not the page's: :func:`scrub_facts` passes EVERY
string leaf of a fact (and every key) through :func:`phiuto.extras_types.screen_text` and every URL through a
whitespace-and-control check, AFTER the module's own re-screen and never instead of it; a public scout's signals,
provenance rows and DNS hits get the same net in :func:`company_extras`; and :func:`public_lead`,
:func:`public_group` and :func:`public_market` are WHITELIST projections of ``frontend/src/app/scout/extras/types.ts``
(a key that type does not declare never leaves, at any depth). A test reads types.ts and pins the whitelists to it.
"""

from __future__ import annotations

import asyncio
import copy
import dataclasses
import html
import json
import logging
import math
import time
import unicodedata
from collections.abc import Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, ClassVar
from urllib.parse import unquote, urlsplit

import httpx

from . import apiclient, dnsfacts, extras_types, gleif, marketsize, moderation, namesafe, newsroom, sitefacts, timeline
from .apiclient import ApiClient
from .extras_types import SourceRow, quietly
from .llm import BudgetExceeded
from .models import CompetitorView, Signal

log = logging.getLogger("phiuto.extras")


@contextmanager
def _no_person_scope() -> Iterator[None]:
    """The extras never look for a person and carry none, so what they fetch and record is not person-scoped work
    (progress Ruling 33): ``find_signals`` runs inside ``person_scope_on()`` when the run has found an owner, and a row
    recorded there keeps its address only. Turned off for the extras' own tasks (a task copies the context it is
    created in) and for :func:`record_sources`. ``context`` is imported here: it is heavy and this module is not."""
    from . import context
    token = context.person_scope.set(False)
    try:
        yield
    finally:
        context.person_scope.reset(token)


def _ats() -> Any:
    """The ``ats`` module, imported on first use. ``ats`` imports ``signals`` (→ ``qualify`` → ``discover`` →
    ``registers``), so a top-level import here would make ``registers → extras → ats → … → registers`` a cycle the day
    ``registers`` imports this module; every other extra is import-light and is bound at the top."""
    from . import ats
    return ats

# The per-company facts, in the order they are assembled, and where each one lands on the wire. ``lead`` keys are
# what ``frontend/src/app/scout/extras/types.ts`` (``LeadWire``) reads; ``group`` lands on the COMPANY (``CompanyWire``).
FACT_KEYS: tuple[str, ...] = ("ats", "sitefacts", "dnsfacts", "newsroom", "timeline", "group")
PUBLIC_LEAD_KEYS: dict[str, str] = {"ats": "hiring", "sitefacts": "site", "dnsfacts": "dns", "newsroom": "newsroom",
                                    "timeline": "site_timeline"}
PUBLIC_COMPANY_KEYS: dict[str, str] = {"group": "group"}

# The registers' extra host: France's API (Wikidata is already in ``registers.REGISTER_HOSTS``). The literal is pinned
# to ``registers_fr.FR_HOSTS`` by a test: importing that module here would make a cycle with ``registers``.
EXTRA_REGISTER_HOSTS: frozenset[str] = frozenset({"recherche-entreprises.api.gouv.fr", "query.wikidata.org"})

# A fact bigger than this is dropped whole rather than stored: a module's own caps keep every fact far below it.
MAX_FACT_BYTES = 131_072

# Lanes a module asks for that the vocabulary may not have yet (INTEGRATION-extras §3): the row goes out under the
# requested lane the moment BOTH vocabularies list it (``extras_types.LANES`` and ``store.SOURCE_LANES``), and under
# the closest existing one until then. Keyed by (the lane the module uses, its engine).
LANE_UPGRADES: dict[tuple[str, str], str] = {
    ("registers", "eurostat"): "statistics", ("registers", "scb"): "statistics", ("registers", "ssb"): "statistics",
    ("website", "wayback_cdx"): "archive",
}


# ── flags ────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class ExtrasFlags:
    """Which extras run and how much each may spend, as one value ``Settings`` can carry
    (``Settings.extras_flags: ExtrasFlags``; not ``extras``, and not ``Settings.extra``, which is an unrelated dict).
    Defaults are the ones each module's integration note proposed, with the two
    founder-gated switches OFF: ``dns`` (each company's domain goes to a new recipient, ``dns.google``, until
    phiuto-5a lists it in SUBPROCESSORS / privacy Part C and the ADR exists) and ``wayback`` (the Internet Archive's
    terms were not read). ``timeline`` is OFF too, on its module's own advice, until the gateway stops rendering
    short XML and text files (INTEGRATION-extras §7). Nothing here is a secret and nothing here is read from the
    environment by this module: :meth:`from_env` is given the mapping."""

    enabled: bool = True                    # master switch of the ENRICHMENT extras (moderation has its own)
    ats: bool = True
    ats_requests_per_run: int = 30
    sitefacts: bool = True
    dns: bool = False
    dns_run_requests: int = 600
    newsroom: bool = True
    newsroom_fetches_per_run: int = -1      # -1: scaled with the run, so every company it may enrich has its fetches
    timeline: bool = False
    wayback: bool = False
    wayback_run_cap: int = 0                # 0: TimelineBudget.for_run(max_companies)'s own scaling
    marketsize: bool = True
    marketsize_max_calls: int = 12
    marketsize_deadline_s: float = 40.0
    register_fr: bool = False               # OFF until registers_fr gates G2, G3 and G4 close (INTEGRATION-registers_fr)
    register_fr_websites: bool = True
    gleif: bool = True
    gleif_max_companies: int = 60
    gleif_max_requests: int = 150
    gleif_customer_lookups: int = 10
    moderation: bool = True
    moderation_max_requests: int = 80
    moderation_max_chars: int = 100_000
    max_companies: int = 60                 # companies enriched per run: the ones after it get nothing, no request
    timeout_scale: float = 1.0              # × every deadline below; an operator lever, and what tests shorten

    ENV: ClassVar[dict[str, str]] = {
        "enabled": "PHIUTO_EXTRAS",
        "ats": "PHIUTO_EXTRA_ATS", "ats_requests_per_run": "PHIUTO_ATS_REQUESTS_PER_RUN",
        "sitefacts": "PHIUTO_EXTRA_SITEFACTS",
        "dns": "PHIUTO_EXTRA_DNS", "dns_run_requests": "PHIUTO_EXTRA_DNS_RUN_REQUESTS",
        "newsroom": "PHIUTO_EXTRA_NEWSROOM", "newsroom_fetches_per_run": "PHIUTO_NEWSROOM_FETCHES",
        "timeline": "PHIUTO_EXTRA_TIMELINE", "wayback": "PHIUTO_EXTRA_WAYBACK", "wayback_run_cap": "PHIUTO_WAYBACK_RUN_CAP",
        "marketsize": "PHIUTO_EXTRA_MARKETSIZE", "marketsize_max_calls": "PHIUTO_MARKETSIZE_MAX_CALLS",
        "marketsize_deadline_s": "PHIUTO_MARKETSIZE_DEADLINE_S",
        "register_fr": "PHIUTO_EXTRA_REGISTER_FR", "register_fr_websites": "PHIUTO_EXTRA_REGISTER_FR_WEBSITES",
        "gleif": "PHIUTO_EXTRA_GLEIF", "gleif_max_companies": "PHIUTO_GLEIF_MAX_COMPANIES",
        "gleif_max_requests": "PHIUTO_GLEIF_MAX_REQUESTS", "gleif_customer_lookups": "PHIUTO_GLEIF_CUSTOMER_LOOKUPS",
        "moderation": "PHIUTO_MODERATION", "moderation_max_requests": "PHIUTO_MODERATION_MAX_REQUESTS",
        "moderation_max_chars": "PHIUTO_MODERATION_MAX_CHARS",
        "max_companies": "PHIUTO_EXTRAS_MAX_COMPANIES", "timeout_scale": "PHIUTO_EXTRAS_TIMEOUT_SCALE",
    }
    # (lowest, highest) an environment value is held to; a number outside is clamped, not refused
    BOUNDS: ClassVar[dict[str, tuple[float, float]]] = {
        "ats_requests_per_run": (0, 300), "dns_run_requests": (0, 5_000), "newsroom_fetches_per_run": (0, 400),
        "wayback_run_cap": (0, 1_000), "marketsize_max_calls": (0, 40), "marketsize_deadline_s": (1.0, 120.0),
        "gleif_max_companies": (0, 300), "gleif_max_requests": (0, 1_000), "gleif_customer_lookups": (0, 50),
        "moderation_max_requests": (0, 400), "moderation_max_chars": (0, 1_000_000), "max_companies": (0, 500),
        "timeout_scale": (0.05, 1.0),
    }

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> ExtrasFlags:
        """The flags an environment mapping asks for: a boolean is ``1/true/yes/on`` or ``0/false/no/off`` (anything
        else keeps the default), a number is finite and clamped to :attr:`BOUNDS`, garbage keeps the default. Pure:
        the CALLER passes ``config.load_env()``'s mapping; this module never touches ``os.environ``."""
        values: dict[str, Any] = {}
        for item in dataclasses.fields(cls):
            raw = env.get(cls.ENV[item.name]) if isinstance(env, Mapping) else None
            if raw is None or not str(raw).strip():
                continue
            text, default = str(raw).strip(), item.default
            if isinstance(default, bool):
                lowered = text.lower()
                if lowered in ("1", "true", "yes", "on"):
                    values[item.name] = True
                elif lowered in ("0", "false", "no", "off"):
                    values[item.name] = False
                continue
            try:
                number = float(text)
            except ValueError:
                continue
            if not math.isfinite(number):
                continue
            low, high = cls.BOUNDS.get(item.name, (-math.inf, math.inf))
            number = min(max(number, low), high)
            values[item.name] = int(number) if isinstance(default, int) else float(number)
        return cls(**values)

    @property
    def any_company(self) -> bool:
        """Whether :func:`company_extras` has anything to do."""
        return self.enabled and any((self.ats, self.sitefacts, self.dns, self.newsroom, self.timeline, self.gleif))


def flags_of(source: Any) -> ExtrasFlags:
    """The :class:`ExtrasFlags` a ``Settings`` (its ``extras_flags`` field) or a ``Ctx`` (its ``s.extras_flags``)
    carries, else the defaults: ``Settings.extras_flags`` is ``None`` until ``get_settings`` builds it (``config``
    cannot import this module at its top: ``extras → llm → config`` is a cycle). The field is NOT called ``extras``:
    ``Settings`` already has an unrelated ``extra: dict``, and one letter must not be the difference between the two."""
    for candidate in (source, getattr(source, "extras_flags", None),
                      getattr(getattr(source, "s", None), "extras_flags", None)):
        if isinstance(candidate, ExtrasFlags):
            return candidate
    return ExtrasFlags()


# ── the one API client ───────────────────────────────────────────────────────


def hosts_by_extra() -> dict[str, frozenset[str]]:
    """Every extra's frozen host set — for the egress allow-list (D1), for phiuto-5a's receiver list, and for the
    tests that pin the union. ``moderation`` is not an :class:`~phiuto.apiclient.ApiClient` extra (a POST to the
    provider the run already uses) and ``sitefacts`` makes no request; both are listed empty."""
    return {"ats": frozenset(_ats().ATS_HOSTS), "sitefacts": frozenset(), "dnsfacts": frozenset(dnsfacts.DNSFACTS_HOSTS),
            "newsroom": frozenset(), "timeline": frozenset(timeline.TIMELINE_HOSTS),
            "marketsize": frozenset(marketsize.MARKETSIZE_HOSTS), "gleif": frozenset(gleif.GLEIF_HOSTS),
            "registers_fr": EXTRA_REGISTER_HOSTS, "moderation": frozenset()}


def extras_hosts(flags: ExtrasFlags) -> frozenset[str]:
    """The allow-list of the run's extras client: the host sets of the extras that are ON, and nothing else. The
    Archive is in it only with ``timeline`` AND ``wayback``, ``dns.google`` only with ``dns``."""
    if not flags.enabled:
        return frozenset()
    hosts: set[str] = set()
    by_extra = hosts_by_extra()
    if flags.ats:
        hosts |= by_extra["ats"]
    if flags.dns:
        hosts |= by_extra["dnsfacts"]
    if flags.gleif:
        hosts |= by_extra["gleif"]
    if flags.marketsize:
        hosts |= by_extra["marketsize"]
    if flags.timeline and flags.wayback:
        hosts |= by_extra["timeline"]
    return frozenset(hosts)


class ExtrasApiClient(ApiClient):
    """The one :class:`~phiuto.apiclient.ApiClient` of a run's extras, with a spacing PER HOST: ``dns.google`` needs
    ~20 requests a second for a company's dozen lookups, while every publisher and vendor host wants the polite
    second the modules were written for (and each module keeps its own, longer, process-wide slot on top: ATS
    vendors, SCB, SSB, GLEIF, the Archive). The spacing state is ``apiclient``'s own process-wide table, so two runs
    still share one upstream's pace; only the interval is chosen per host."""

    def __init__(self, allowed_hosts: Iterable[str], *, user_agent: str, intervals: Mapping[str, float] | None = None,
                 default_interval_s: float = 1.0, timeout_s: float = 20.0,
                 transport: httpx.AsyncBaseTransport | None = None, max_calls: int | None = None,
                 max_calls_per_host: int | None = None) -> None:
        super().__init__(set(allowed_hosts), user_agent=user_agent, min_interval_s=default_interval_s,
                         timeout_s=timeout_s, transport=transport, max_calls=max_calls,
                         max_calls_per_host=max_calls_per_host)
        self._intervals = {host.lower(): max(0.0, float(gap)) for host, gap in (intervals or {}).items()}

    async def _space(self, host: str) -> None:
        interval = self._intervals.get(host, self._interval)
        while True:
            wait = apiclient._LAST_REQUEST.get(host, 0.0) + interval - time.monotonic()
            if wait <= 0:
                apiclient._LAST_REQUEST[host] = time.monotonic()
                return
            await asyncio.sleep(wait)


# The extras client's request ceiling, in all and to one host, whatever the flags say. Above the sum of every budget below
# at the highest value BOUNDS lets an environment set (7,340), so no setting from_env accepts is clipped; a budget built
# past BOUNDS in code is — a hostile page steering a lookup loop still ends here.
_EXTRAS_MAX_CALLS = 8_000


def _extras_call_caps(flags: ExtrasFlags) -> tuple[int, int]:
    """``(in all, to one host)`` the run's extras client may send. Each extra that is ON spends one unit of its own run
    budget per request it sends (``dnsfacts.RunBudget``, ``ats.RunBudget``, ``gleif.GleifRun``, ``marketsize``'s
    ``CallBudget``, ``timeline.TimelineBudget``), so the client needs their sum in all and, per host, the sum of the
    budgets of the extras that ask it. Never below ``apiclient``'s own caps (what this client had before), never above
    :data:`_EXTRAS_MAX_CALLS`. Under apiclient's 400 per host, ``dns`` at its default 600 lost a third of its lookups."""
    wayback = flags.wayback_run_cap or timeline.TimelineBudget.for_run(flags.max_companies).wayback_requests
    by_extra = hosts_by_extra()
    budgets = [(by_extra[extra], budget) for on, extra, budget in (
        (flags.ats, "ats", flags.ats_requests_per_run), (flags.dns, "dnsfacts", flags.dns_run_requests),
        (flags.gleif, "gleif", flags.gleif_max_requests), (flags.marketsize, "marketsize", flags.marketsize_max_calls),
        (flags.timeline and flags.wayback, "timeline", wayback)) if on]   # the extras_hosts conditions
    per_host: dict[str, int] = {}
    for hosts, budget in budgets:
        for host in hosts:
            per_host[host] = per_host.get(host, 0) + max(0, budget)
    total = max(apiclient.MAX_CALLS_PER_CLIENT, sum(max(0, budget) for _hosts, budget in budgets))
    largest = max(apiclient.MAX_CALLS_PER_HOST, max(per_host.values(), default=0))
    return min(total, _EXTRAS_MAX_CALLS), min(largest, _EXTRAS_MAX_CALLS)


def make_extras_client(flags: ExtrasFlags, *, user_agent: str,
                       transport: httpx.AsyncBaseTransport | None = None) -> ExtrasApiClient | None:
    """The run's extras client, or ``None`` when no extra that needs one is on. ``user_agent`` is
    ``Settings.open_data_user_agent`` (the honest agent with the operator's contact); ``transport`` is for tests."""
    hosts = extras_hosts(flags)
    if not hosts:
        return None
    total, per_host = _extras_call_caps(flags)
    return ExtrasApiClient(hosts, user_agent=user_agent, intervals={host: 0.05 for host in dnsfacts.DNSFACTS_HOSTS},
                           default_interval_s=1.0, transport=transport, max_calls=total, max_calls_per_host=per_host)


# ── the per-run state ────────────────────────────────────────────────────────


def _newsroom_fetches(flags: ExtrasFlags) -> int:
    """The run's newsroom fetches: the operator's number, else every company the run may enrich gets its own
    (:data:`newsroom.MAX_FETCHES_PER_COMPANY`), held to the flag's bound."""
    if flags.newsroom_fetches_per_run >= 0:
        return flags.newsroom_fetches_per_run
    highest = int(ExtrasFlags.BOUNDS["newsroom_fetches_per_run"][1])
    return min(highest, newsroom.MAX_FETCHES_PER_COMPANY * max(0, flags.max_companies))


@dataclass
class ExtrasRun:
    """What one run's extras share: the API client, and every per-run budget the modules expose. Built once per run
    — :func:`run_for` builds it on first use and keeps it on the ``Ctx`` as ``ctx.extras_run`` — and closed with the
    run (:func:`close_run`)."""

    flags: ExtrasFlags
    api: ApiClient | None
    offline: bool = False
    ats_budget: Any = None
    dns_budget: Any = None
    newsroom_budget: Any = None
    timeline_budget: Any = None
    gleif_run: Any = None
    companies: int = 0                      # companies that started their extras
    capped: int = 0                         # companies left without extras by ``max_companies``

    @classmethod
    def for_run(cls, flags: ExtrasFlags, *, user_agent: str, offline: bool = False,
                transport: httpx.AsyncBaseTransport | None = None, api: ApiClient | None = None) -> ExtrasRun:
        """An offline run has no client and reads no company page for an extra (the golden fixture web has no
        ATS, feed or sitemap, and a fixture run must not change): only ``sitefacts``, which reads pages already held."""
        if api is None and not offline:
            api = make_extras_client(flags, user_agent=user_agent, transport=transport)
        timeline_budget = timeline.TimelineBudget.for_run(flags.max_companies)
        if flags.wayback_run_cap > 0:
            timeline_budget.wayback_requests = flags.wayback_run_cap
        return cls(flags=flags, api=None if offline else api, offline=offline,
                   ats_budget=_ats().RunBudget(flags.ats_requests_per_run),
                   dns_budget=dnsfacts.RunBudget(flags.dns_run_requests),
                   newsroom_budget=newsroom.NewsroomBudget(fetches=_newsroom_fetches(flags)),
                   timeline_budget=timeline_budget,
                   gleif_run=gleif.GleifRun(max_companies=flags.gleif_max_companies,
                                            max_requests=flags.gleif_max_requests))

    async def aclose(self) -> None:
        if self.api is not None:
            await self.api.aclose()
            self.api = None


def run_for(ctx: Any, flags: ExtrasFlags) -> ExtrasRun:
    """The run's :class:`ExtrasRun`: ``ctx.extras_run`` when a caller set one, else built now from
    ``ctx.s.open_data_user_agent`` / ``ctx.s.offline`` and kept there (``Ctx`` is a plain dataclass, so the
    attribute is settable; X1 may declare it as a field). A ``Ctx`` that refuses the attribute gets a fresh run per
    call, which is bounded by ``max_companies`` per call and never shares a budget: say so in the log, once."""
    run = getattr(ctx, "extras_run", None)
    if isinstance(run, ExtrasRun):
        return run
    settings = getattr(ctx, "s", None)
    run = ExtrasRun.for_run(flags, user_agent=str(getattr(settings, "open_data_user_agent", "") or "phiuto"),
                            offline=bool(getattr(settings, "offline", False)))
    try:
        ctx.extras_run = run
    except Exception as exc:                # noqa: BLE001 — a slotted or frozen context: budgets are not shared
        log.warning("the extras' per-run state could not be kept on the context (%s): budgets are per call",
                    type(exc).__name__)
    return run


async def close_run(ctx: Any) -> None:
    """Close the run's extras client (``Engine._guarded``'s ``finally``, beside ``ctx.sources.aclose()``)."""
    run = getattr(ctx, "extras_run", None)
    if isinstance(run, ExtrasRun):
        await run.aclose()


# ── what one company's extras return ─────────────────────────────────────────


@dataclass
class CompanyExtras:
    """The result of :func:`company_extras`: everything JSON-plain except the objects the caller merges.

    ``facts`` is keyed by :data:`FACT_KEYS` (a key is absent when its extra found nothing or was off): ``ats``
    (``ats.HiringFacts.to_dict()``), ``sitefacts`` (``SiteFacts``), ``dnsfacts`` (``DnsFacts.to_public()``),
    ``newsroom`` (the newsroom fact), ``timeline`` (a bare list of events) and ``group`` (``GroupResult.fact()``).
    ``sources`` are provenance rows for ``Ctx.record_source(row.kind, **row.fields())``, already routed to the lanes
    the vocabulary has. ``failed`` names the extras that timed out or broke (each one already logged by type).
    ``capped`` says the run's ``max_companies`` was spent: nothing was run and no request was made."""

    signals: list[Signal] = field(default_factory=list)
    competitor_views: list[CompetitorView] = field(default_factory=list)
    facts: dict[str, Any] = field(default_factory=dict)
    sources: list[SourceRow] = field(default_factory=list)
    group_result: Any = None                # gleif.GroupResult, for group_rollup (not JSON)
    supersedes_careers: bool = False        # a VERIFIED ATS signal covers what signals._careers_signal grepped
    failed: list[str] = field(default_factory=list)
    capped: bool = False
    dns_hits: list[dict[str, Any]] = field(default_factory=list, repr=False)

    def merge_competitor_views(self, existing: Sequence[CompetitorView], model: Any = None) -> list[CompetitorView]:
        """``existing`` (the site-based views) with the DNS hits merged in by ``dnsfacts.merge_competitor_views``: a
        hit joins the view of the SAME VENDOR whatever name the site used, only when it is stronger; a vendor never
        gets two views. With ``model`` (the ``ProductModel``), a view that has no angle gets the one the seller
        wrote for that competitor. The inputs are not changed."""
        merged = dnsfacts.merge_competitor_views(list(existing), self.dns_hits)
        angles = {str(getattr(c, "name", "")).casefold(): str(getattr(c, "angle", "") or "")
                  for c in (getattr(model, "competitors", None) or [])}
        return [view.model_copy(update={"angle": angles[view.competitor.casefold()]})
                if not view.angle and angles.get(view.competitor.casefold()) else view for view in merged]

    def as_dict(self) -> dict[str, Any]:
        """Everything as JSON-plain data (tests, logs, a stored record): facts, signals, views and provenance."""
        return {"facts": copy.deepcopy(self.facts), "signals": [s.model_dump(mode="json") for s in self.signals],
                "competitor_views": [v.model_dump(mode="json") for v in self.competitor_views],
                "sources": [{"kind": r.kind, **r.fields()} for r in self.sources], "failed": list(self.failed),
                "capped": self.capped, "supersedes_careers": self.supersedes_careers}


@dataclass
class _Part:
    """One extra's contribution, filled in place so that what a cut-off run had already gathered is still there."""

    name: str
    fact: Any = None
    signals: list[Signal] = field(default_factory=list)
    sources: list[SourceRow] = field(default_factory=list)
    hits: list[dict[str, Any]] = field(default_factory=list)
    group: Any = None
    free: int = 0
    failed: bool = False


def _known(ctx: Any) -> set[str]:
    """The run's live set of names its card grids showed (``Ctx.known_names``), BY REFERENCE: it grows while the run
    reads pages. An empty set when the context has none (a test double, a local run)."""
    known = getattr(ctx, "known_names", None)
    return known if isinstance(known, set) else set()


def _local_allow(model: Any, goal: Any, company: Any) -> frozenset[str]:
    """The lead-wide allow-set recipe of ``deliver._allow`` (Ruling 62: a NAME vouches whole up to a few words, ``firm_set``;
    what a model wrote about the MARKET vouches for its words less every given name, ``vouchable``), for a context
    where ``deliver`` cannot be imported. A test pins the two equal."""
    icp = getattr(model, "icp", None)
    persona = getattr(goal, "persona", None) or []
    named = namesafe.firm_set(
        getattr(company, "name", ""), getattr(company, "city", ""), getattr(company, "country", ""),
        getattr(model, "seller_name", ""), *(getattr(goal, "competitors", None) or []),
        *(getattr(c, "name", "") for c in (getattr(model, "competitors", None) or [])))
    market = namesafe.vouchable(
        *(getattr(goal, "geographies", None) or []), *(getattr(icp, "geographies", None) or []),
        *(getattr(icp, "sectors", None) or []), *(getattr(icp, "company_types", None) or []),
        *(w for role in persona for w in (getattr(role, "function", ""), *(getattr(role, "titles", None) or []))),
        getattr(getattr(model, "offer", None), "value", ""), getattr(getattr(model, "category", None), "value", ""))
    return named | market


def allow_for(model: Any, goal: Any, company: Any) -> frozenset[str]:
    """What this company's strings may say without reading as a person's name: exactly the set ``deliver.lead_allow``
    gives the lead (the company's own name, city and country, the seller, the competitors, the market and its
    geography, the role to reach) — so no extra is stricter at the source than the second net, and none is looser.
    It does NOT include ``ats``'s job-board vocabulary: ``ats.screen_text`` applies that itself, to one rule only
    (a vouched word can complete a name, so it must never join the lead-wide set)."""
    try:
        from . import deliver               # here: deliver → strategy → documents must not load with signals
        return frozenset(deliver._allow(model, goal, getattr(company, "name", ""), getattr(company, "city", ""),
                                        getattr(company, "country", "")))
    except Exception as exc:                # noqa: BLE001 — ImportError, or deliver changed: the local recipe
        log.info("deliver's allow-set not used: %s", type(exc).__name__)
        return _local_allow(model, goal, company)


def _plain(value: Any) -> Any:
    """``value`` as JSON-plain data — dataclasses and pydantic models converted, NaN and any other type refused
    (TypeError/ValueError) — so what leaves this module can be stored, served and compared as JSON."""
    def reject(obj: Any) -> Any:
        if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
            return dataclasses.asdict(obj)
        if hasattr(obj, "model_dump"):
            return obj.model_dump(mode="json")
        raise TypeError(f"not plain data: {type(obj).__name__}")
    text = json.dumps(value, allow_nan=False, default=reject)
    if len(text.encode("utf-8")) > MAX_FACT_BYTES:
        raise ValueError("a fact larger than MAX_FACT_BYTES")
    return json.loads(text)


def _lane_ready(lane: str) -> bool:
    if lane not in extras_types.LANES:
        return False
    try:
        from .store import SOURCE_LANES     # here: store is heavy and this module is import-light
    except Exception:                       # noqa: BLE001
        return False
    return lane in SOURCE_LANES


def route(row: SourceRow) -> SourceRow:
    """``row`` under the lane it asked for once the vocabulary has it (:data:`LANE_UPGRADES`), else as it is."""
    wanted = LANE_UPGRADES.get((row.lane, row.engine))
    if wanted and _lane_ready(wanted):
        return dataclasses.replace(row, lane=wanted)
    return row


def record_sources(ctx: Any, rows: Iterable[SourceRow]) -> int:
    """``for row in rows: ctx.record_source(row.kind, **row.fields())`` — the ONE writer of the ``sources`` table stays
    the context's, and never under ``person_scope`` (see :func:`_no_person_scope`). Recording never raises (a
    provenance row must not cost a run); returns how many rows the context kept (``record_source`` answers None for
    a row it did not store)."""
    kept = 0
    with _no_person_scope():
        for row in rows:
            try:
                if ctx.record_source(row.kind, **row.fields()) is not None:
                    kept += 1
            except Exception as exc:        # noqa: BLE001
                log.info("a provenance row was not recorded: %s", type(exc).__name__)
    return kept


def _note_free(ctx: Any, seam: str, n: int) -> None:
    """The cost table shows a free tier's work (docs/adr/0010): counts only, and never a reason to raise."""
    try:
        if n > 0:
            ctx.llm.meter.note_free(seam, n)
    except Exception:                       # noqa: BLE001 — a double without a meter
        pass


def _timeouts(flags: ExtrasFlags) -> dict[str, float]:
    """Each extra's deadline: the module's own bound (which it always returns inside, rows included) scaled by
    ``flags.timeout_scale``. Read at call time: ``ats`` and ``newsroom`` export theirs."""
    scale = flags.timeout_scale if 0 < flags.timeout_scale <= 1.0 else 1.0
    return {"ats": _ats().STUDY_TIMEOUT_S * scale, "sitefacts": 10.0 * scale, "dnsfacts": 30.0 * scale,
            "newsroom": newsroom.STUDY_TIMEOUT_S * scale, "timeline": 45.0 * scale, "group": 30.0 * scale}


# ── the six per-company extras ───────────────────────────────────────────────


async def _do_ats(ctx: Any, run: ExtrasRun, goal: Any, assessed: Any, pages: Sequence[Any], allow: frozenset[str],
                  known: set[str], part: _Part) -> _Part:
    company = assessed.company
    careers = []
    for url in list((getattr(assessed, "smap", None) or {}).get("careers", []))[:1]:
        try:
            careers.append(await ctx.gw.fetch(url))      # a run-cache hit: signals._careers_signal fetched it
        except BudgetExceeded:
            raise
        except Exception as exc:                          # noqa: BLE001 — without that page, the pages already held
            log.info("extras.ats: the careers page was not read: %s", type(exc).__name__)
    persona = list(getattr(goal, "persona", None) or [])
    role = persona[0] if persona else None
    res = await _ats().study(run.api, [*pages, *careers], company.website or company.domain,
                          company_name=company.name, role_titles=list(getattr(role, "titles", None) or []),
                          role_function=str(getattr(role, "function", "") or ""), allow=allow, known=known,
                          budget=run.ats_budget, gw=ctx.gw)        # gw: a Teamtailor site on their own host
    part.sources = list(res.sources)
    part.free = sum(1 for row in res.sources if row.kind == "fetch")
    part.fact = res.facts.to_dict() if res.facts is not None else None
    part.signals = [res.signal] if res.signal is not None else []
    return part


async def _do_sitefacts(assessed: Any, pages: Sequence[Any], allow: frozenset[str], known: set[str],
                        part: _Part) -> _Part:
    company = assessed.company
    site = await sitefacts.extract_async(pages, company.domain, allow, known, company_name=company.name)
    declared = site.org or site.markets or site.page_locales or site.languages or site.currencies \
        or site.motion != "unknown" or site.has_public_pricing is not None or site.pricing_url
    part.fact = site.model_dump(mode="json") if declared else None       # nothing declared: nothing to show
    return part


async def _do_dns(run: ExtrasRun, goal: Any, assessed: Any, allow: frozenset[str], known: set[str],
                  part: _Part) -> _Part:
    company = assessed.company
    res = await dnsfacts.dns_facts(run.api, company.domain, list(getattr(goal, "competitors", None) or []),
                                   allow=allow, known=known, website=company.website, run_budget=run.dns_budget)
    part.sources = list(res.sources)
    part.free = int(res.facts.requests or 0)
    if res.facts.domain:                    # "" = nothing was checked: publish nothing
        part.fact = res.facts.to_public()
        part.hits = [dict(hit) for hit in res.facts.competitor_hits]
    return part


async def _do_newsroom(ctx: Any, run: ExtrasRun, assessed: Any, pages: Sequence[Any], visitor: bool,
                       allow: frozenset[str], known: set[str], part: _Part) -> _Part:
    company = assessed.company
    res = await newsroom.newsroom_study(ctx.gw, pages, company.domain, visitor=visitor, allow=allow,
                                        known=known, company_name=company.name, budget=run.newsroom_budget)
    part.sources = list(res.sources)
    part.free = sum(1 for row in res.sources if row.kind == "fetch")
    part.signals = list(res.signals)
    part.fact = res.facts.get("newsroom") or None
    return part


async def _do_timeline(ctx: Any, run: ExtrasRun, assessed: Any, allow: frozenset[str], known: set[str],
                       part: _Part) -> _Part:
    company = assessed.company
    archive = run.api if (run.flags.wayback and run.api is not None) else None
    facts = await timeline.timeline_facts(
        ctx.gw, company.domain, website=company.website, api=archive, wayback=archive is not None,
        home_market=str(getattr(company, "register_country", "") or getattr(company, "country", "") or ""),
        allow=allow, known=known, budget=run.timeline_budget)
    part.sources = list(facts.sources)
    part.signals = timeline.timeline_signals(facts)
    part.fact = [event.model_dump(mode="json") for event in facts.events] or None
    return part


async def _do_group(run: ExtrasRun, ctx: Any, assessed: Any, allow: frozenset[str], known: set[str], part: _Part,
                    budget_s: float) -> _Part:
    company = assessed.company
    result = gleif.GroupResult(company_id=str(getattr(company, "id", "") or ""))
    part.group = result                     # filled as the study goes: a cut-off study keeps its rows
    got = await gleif.group_for_company(run.api, company, run=run.gleif_run, store=getattr(ctx, "store", None),
                                        allow=allow, known=known, time_budget_s=budget_s, result=result)
    if not isinstance(got, gleif.GroupResult):
        raise TypeError("gleif answered in an unexpected shape")
    part.group = got
    part.sources, part.free = list(got.sources), int(got.requests or 0)
    part.fact = got.fact()
    return part


async def _guard(name: str, part: _Part, work: Any, timeout_s: float) -> _Part:
    """One extra under its own deadline: whatever goes wrong marks the part failed (``quietly`` logs the type and
    swallows it; only the run's budget stop passes through) and keeps what the part had gathered."""
    if await quietly(f"extras.{name}", None, work, timeout_s=timeout_s) is None:
        part.failed = True
    return part


async def company_extras(ctx: Any, goal: Any, model: Any, assessed: Any, *, visitor: bool,
                         flags: ExtrasFlags | None = None, run: ExtrasRun | None = None,
                         pages: Sequence[Any] | None = None) -> CompanyExtras:
    """Run the per-company extras for ONE assessed company, concurrently, and return what they found.

    ``ctx`` supplies ``gw`` (page fetches), ``known_names``, ``store`` and ``llm.meter`` (each optional); ``goal``
    the competitors, geographies and the persona; ``model`` the seller; ``assessed`` (``qualify.Assessed``) the
    company, the pages the run already holds and its site map. ``visitor`` is the Ruling 47 flag (a public scout:
    no leadership change, no name). ``flags`` defaults to ``ctx.s.extras_flags``. The per-run state (budgets, client) is
    ``run`` or, when absent, ``ctx.extras_run`` (built on first use, closed by :func:`close_run`).

    Each extra is bounded by its own deadline and its own caps; any failure is "that extra found nothing" and is named
    in ``result.failed``. Only the run's budget stop (``BudgetExceeded``) is raised, after every extra has ended.
    Provenance rows are NOT recorded here: ``for row in result.sources: ctx.record_source(row.kind, **row.fields())``.
    """
    flags = flags or flags_of(ctx)
    if not flags.any_company:
        return CompanyExtras()
    run = run or run_for(ctx, flags)
    if run.companies >= flags.max_companies:
        run.capped += 1
        return CompanyExtras(capped=True)
    run.companies += 1
    company = assessed.company
    known, allow, deadline = _known(ctx), allow_for(model, goal, company), _timeouts(flags)
    held = list(pages) if pages is not None else list(getattr(assessed, "pages", None) or [])
    network = not run.offline and getattr(ctx, "gw", None) is not None
    parts: list[_Part] = []
    jobs: list[Any] = []

    def add(name: str, work: Any, timeout_key: str | None = None) -> _Part:
        part = _Part(name)
        parts.append(part)
        jobs.append(_guard(name, part, work(part), deadline[timeout_key or name]))
        return part

    if flags.ats and run.api is not None:
        add("ats", lambda part: _do_ats(ctx, run, goal, assessed, held, allow, known, part))
    if flags.sitefacts:
        add("sitefacts", lambda part: _do_sitefacts(assessed, held, allow, known, part))
    if flags.dns and run.api is not None:
        add("dnsfacts", lambda part: _do_dns(run, goal, assessed, allow, known, part))
    if flags.newsroom and network:
        add("newsroom", lambda part: _do_newsroom(ctx, run, assessed, held, visitor, allow, known, part))
    if flags.timeline and network:
        add("timeline", lambda part: _do_timeline(ctx, run, assessed, allow, known, part))
    if flags.gleif and run.api is not None and getattr(company, "orgnr", ""):
        add("group", lambda part: _do_group(run, ctx, assessed, allow, known, part, deadline["group"] * 0.85), "group")

    with _no_person_scope():
        outcomes = await asyncio.gather(*jobs, return_exceptions=True)
    for outcome in outcomes:                # every extra has ended by now; only the budget stop is the run's business
        if isinstance(outcome, BudgetExceeded):
            raise outcome
    return _assemble(ctx, parts, outcomes, allow=allow, known=known, company_name=str(getattr(company, "name", "") or ""),
                     visitor=bool(visitor))


def _assemble(ctx: Any, parts: Sequence[_Part], outcomes: Sequence[Any], *, allow: frozenset[str] = frozenset(),
              known: set[str] | frozenset[str] = frozenset(), company_name: str = "", visitor: bool = False) -> CompanyExtras:
    """The parts as one :class:`CompanyExtras`, through the facade's last net (the module docstring): the facts always
    (every module is people-free in every mode, and ``scrub_facts`` will re-run at delivery anyway), and for a public
    scout (``visitor``) also the signals, the provenance rows and the DNS hits — a hosted client's newsroom signal may
    still carry the name in a leadership headline (progress Ruling 47), so those three are not screened for it."""
    if visitor:
        for part in parts:
            _net_part(part, allow, known)
    out = CompanyExtras()
    for part, outcome in zip(parts, outcomes):
        if isinstance(outcome, BaseException):          # never quietly's: a cancelled child, a defect in _guard
            log.info("extras.%s skipped: %s", part.name, type(outcome).__name__)
            part.failed = True
        if isinstance(part.group, gleif.GroupResult) and part.group.sources and not part.sources:
            part.sources = list(part.group.sources)    # the rows of a study cut off before it returned
            if visitor:
                part.sources = _net_rows(part.sources, allow, known, part.name)
        if part.failed:
            out.failed.append(part.name)
        if part.fact is not None:
            try:
                out.facts[part.name] = _plain(part.fact)
            except (TypeError, ValueError, RecursionError) as exc:
                log.info("extras.%s fact dropped: %s", part.name, type(exc).__name__)
                if part.name not in out.failed:
                    out.failed.append(part.name)
        out.signals.extend(part.signals)
        out.sources.extend(route(row) for row in part.sources)
        out.dns_hits.extend(part.hits)
        if part.name == "group" and isinstance(part.group, gleif.GroupResult):
            out.group_result = part.group
    out.facts = scrub_facts({key: out.facts[key] for key in FACT_KEYS if key in out.facts}, allow, known,
                            company_name=company_name)
    seen: set[str] = set()
    unique: list[Signal] = []
    for signal in out.signals:
        key = signal.summary.casefold()
        if key not in seen:
            seen.add(key)
            unique.append(signal)
    out.signals = unique
    out.competitor_views = dnsfacts.merge_competitor_views([], out.dns_hits) if out.dns_hits else []
    out.supersedes_careers = any(s.type == "hiring_relevant_role" and s.verified and _is_ats_signal(s, parts)
                                 for s in out.signals)
    seams = {"ats": "ats.read", "dnsfacts": "dns.lookup", "newsroom": "newsroom.read", "group": "gleif.lookup"}
    for part in parts:
        if part.name in seams:
            _note_free(ctx, seams[part.name], part.free)
    return out


def _is_ats_signal(signal: Signal, parts: Sequence[_Part]) -> bool:
    ats_part = next((p for p in parts if p.name == "ats"), None)
    return ats_part is not None and any(signal is s for s in ats_part.signals)


# ── once per run: the market study ───────────────────────────────────────────


@dataclass
class RunExtras:
    """The run-wide extras: ``market`` holds ``market_size``, ``market_context``, ``market_omitted`` and
    ``market_context_for`` (JSON-plain, markets in the order asked); ``sources`` the provenance rows."""

    market: dict[str, Any] = field(default_factory=dict)
    sources: list[SourceRow] = field(default_factory=list)

    def market_with_scout(self, qualified: int, examined: int) -> dict[str, Any]:
        """``market`` plus ``market_scout``: ONE run-wide sentence about the scout's own work
        (``marketsize.scout_line``: never a percentage). ``{}`` when there is no market card."""
        if not self.market:
            return {}
        return {**self.market, "market_scout": marketsize.scout_line(qualified, examined)}


class RunExtrasTask:
    """A :func:`start_run_extras` running beside the run: end it exactly once, with ``await result()`` where the run
    delivers or ``await stop()`` on every other exit (either returns the same value after the first). Neither raises
    into the run for a failed study (that is an empty :class:`RunExtras`), with ONE exception: the run's own budget
    stop, :class:`~phiuto.llm.BudgetExceeded`, is re-raised, because that one must end the run."""

    def __init__(self, handle: marketsize.MarketStudyTask | None) -> None:
        self._handle = handle
        self._done: RunExtras | None = None if handle is not None else RunExtras()

    async def result(self) -> RunExtras:
        return await self._end(stop=False)

    async def stop(self) -> RunExtras:
        return await self._end(stop=True)

    async def _end(self, *, stop: bool) -> RunExtras:
        if self._done is None:
            handle = self._handle
            try:
                study = await (handle.stop() if stop else handle.result())     # type: ignore[union-attr]
                market = _plain(study.facts())
                self._done = RunExtras(market=market if (market.get("market_size") or market.get("market_context")
                                                         or market.get("market_omitted")) else {},
                                       sources=[route(row) for row in study.sources])
            except BudgetExceeded:
                raise
            except Exception as exc:        # noqa: BLE001 — a market card is never worth a run
                log.info("extras.market skipped: %s", type(exc).__name__)
                self._done = RunExtras()
        return self._done


def start_run_extras(ctx: Any, goal: Any, model: Any, *, country: str | Iterable[str], nace_division: Any,
                     seller_category: str | None = None, flags: ExtrasFlags | None = None,
                     run: ExtrasRun | None = None, allow: frozenset[str] = frozenset()) -> RunExtrasTask:
    """Start the market study on the running loop and return the handle to end it. ``country``: the ISO target
    countries (``disc.countries``, or one code); ``nace_division``: a division (``"62"``) or the register-confirmed
    codes (``disc.codes``), of which ``marketsize.main_division`` picks the segment; ``seller_category``
    defaults to ``model.category.value``. Nothing starts — and no request is made — when the flag is off, the run is
    offline, the ``stats`` hosts are not on the client, or no division is known. Call it inside the run's event loop,
    after the plan review (INTEGRATION-extras §2)."""
    flags = flags or flags_of(ctx)
    if not (flags.enabled and flags.marketsize):
        return RunExtrasTask(None)
    run = run or run_for(ctx, flags)
    countries = [country] if isinstance(country, str) else [str(c) for c in (country or [])]
    division = nace_division if isinstance(nace_division, str) else marketsize.main_division(nace_division or ())
    if run.api is None or not division or not countries:
        return RunExtrasTask(None)
    icp = getattr(model, "icp", None)
    category = seller_category if seller_category is not None else getattr(getattr(model, "category", None), "value", "")
    handle = marketsize.start_market_study(
        run.api, getattr(ctx, "store", None), countries, division, getattr(icp, "size_min", None), category or "",
        max_employees=getattr(icp, "size_max", None), allow=allow, known=_known(ctx),
        max_calls=flags.marketsize_max_calls, deadline_s=flags.marketsize_deadline_s * (
            flags.timeout_scale if 0 < flags.timeout_scale <= 1.0 else 1.0))
    return RunExtrasTask(handle)


async def run_extras(ctx: Any, goal: Any, model: Any, *, country: str | Iterable[str], nace_division: Any,
                     seller_category: str | None = None, flags: ExtrasFlags | None = None,
                     run: ExtrasRun | None = None, allow: frozenset[str] = frozenset()) -> RunExtras:
    """:func:`start_run_extras` and wait for it (bounded by the study's own deadline). Use the two-step form to let
    the study overlap the run."""
    return await start_run_extras(ctx, goal, model, country=country, nace_division=nace_division,
                                  seller_category=seller_category, flags=flags, run=run, allow=allow).result()


# ── the registers ────────────────────────────────────────────────────────────


def extra_registers(api: ApiClient, store: Any, *, flags: ExtrasFlags | None = None,
                    allow: frozenset[str] = frozenset(), known: set[str] | frozenset[str] = frozenset(),
                    people_free: bool = False) -> list[Any]:
    """The extra register rungs for ``registers.build_registers``: France (``registers_fr.RechercheEntreprises``) when
    ``flags.register_fr``. ``api`` is the REGISTERS client, whose allow-list must include
    :data:`EXTRA_REGISTER_HOSTS`; ``allow``, ``known`` and ``people_free`` are usually set later, per run, by
    :func:`bind_registers`. ``registers_fr`` is imported here: it imports ``registers``, which imports this module."""
    flags = flags or ExtrasFlags()
    if not (flags.enabled and flags.register_fr):
        return []
    from .registers_fr import RechercheEntreprises
    return [RechercheEntreprises(api, store, allow=allow, known=known, websites=flags.register_fr_websites,
                                 people_free=people_free)]


def bind_registers(registers: Iterable[Any], *, known: set[str], allow: frozenset[str], people_free: bool) -> int:
    """The per-run inputs the extra registers need, set on each one (``Discovery.__init__``, once ``ctx`` and the
    model exist): ``known`` BY REFERENCE (the set grows while the run reads pages), the seller-and-market ``allow``,
    and ``people_free`` (a visitor's scout shows no person's name — without it a SARL trading under its owner's
    name reaches the public page). Takes registers or ``(country, register)`` pairs. Returns how many were bound."""
    from .registers_fr import RechercheEntreprises
    bound = 0
    for item in registers:
        reg = item[1] if isinstance(item, tuple) and len(item) == 2 else item
        if isinstance(reg, RechercheEntreprises):
            reg.known, reg.allow, reg.people_free = known, allow, people_free
            bound += 1
    return bound


# ── deliver time ─────────────────────────────────────────────────────────────


@dataclass
class GroupRollup:
    """``collapse_groups``' answer over one ranked list: the ids kept (strongest first), the sister companies merged
    into a kept one, the companies left out because their group holds the seller's customer (or the seller), and how
    many each kept company absorbed."""

    kept: list[str] = field(default_factory=list)
    merged: list[dict[str, str]] = field(default_factory=list)
    siblings: list[dict[str, str]] = field(default_factory=list)
    merged_counts: dict[str, int] = field(default_factory=dict)


def group_rollup(ranked: Sequence[tuple[str, str]], groups: Mapping[str, Any] | None = None, *,
                 customer_keys: Mapping[str, str] | None = None, seller_keys: Mapping[str, str] | None = None,
                 allow: frozenset[str] = frozenset(), known: set[str] | frozenset[str] = frozenset()) -> GroupRollup:
    """One lead per corporate group. ``ranked`` is ``(company_id, display name)`` STRONGEST FIRST (``deliver.rank``'s
    order) with the same ids the groups were stored under (``assessed.company.id``, the id ``group_for_company``
    used); ``groups`` maps that id to the :class:`~phiuto.gleif.GroupResult` a :class:`CompanyExtras` carried
    (a company without one is a group of its own and never merges). ``customer_keys`` / ``seller_keys`` come from
    :func:`customer_group_keys`. Fails OPEN: on any defect nothing is merged and nothing is left out."""
    groups = groups or {}
    ids = [str(cid) for cid, _name in ranked]
    try:
        entries = [groups[cid].entry(name) if cid in groups and hasattr(groups[cid], "entry")
                   else gleif.GroupEntry(cid, name, f"company:{cid}") for cid, name in ((str(c), n) for c, n in ranked)]
        kept, merged, siblings = gleif.collapse_groups(entries, dict(customer_keys or {}), seller_keys=seller_keys,
                                                       allow=allow, known=known)
    except BudgetExceeded:
        raise
    except Exception as exc:                # noqa: BLE001
        log.info("extras.group_rollup skipped: %s", type(exc).__name__)
        return GroupRollup(kept=ids)
    counts: dict[str, int] = {}
    for item in merged:
        target = str(item.get("into_company_id", ""))
        counts[target] = counts.get(target, 0) + 1
    return GroupRollup(kept=[entry.company_id for entry in kept], merged=[dict(m) for m in merged],
                       siblings=[dict(s) for s in siblings], merged_counts=counts)


async def customer_group_keys(ctx: Any, customers: Iterable[Any], *, flags: ExtrasFlags | None = None,
                              run: ExtrasRun | None = None) -> tuple[dict[str, str], list[SourceRow]]:
    """The group keys of the seller's customers, for :func:`group_rollup` — ``(name, country, number)`` rows of an
    uploaded customers document, Swedish numbers only, at most ``flags.gleif_customer_lookups``. ``({}, [])`` when
    GLEIF is off or the run is offline. Never raises except the run's budget stop."""
    flags = flags or flags_of(ctx)
    if not (flags.enabled and flags.gleif):
        return {}, []
    run = run or run_for(ctx, flags)
    if run.api is None:
        return {}, []
    scale = flags.timeout_scale if 0 < flags.timeout_scale <= 1.0 else 1.0
    outer = 60.0 * scale                    # our deadline; the study's own total is 15 s shorter (gleif's advice)
    found = gleif.CustomerKeys()            # filled as the study goes: a cut-off study keeps its keys and its rows
    await quietly("extras.customer_keys", None, gleif.customer_keys_for(
        run.api, customers, run=run.gleif_run, store=getattr(ctx, "store", None), limit=flags.gleif_customer_lookups,
        known=_known(ctx), total_budget_s=max(0.0, outer - 15.0), result=found), timeout_s=outer)
    return dict(found.keys), [route(row) for row in found.sources]


@dataclass
class Moderated:
    """:func:`moderate_public`'s answer: ``strings`` as given but with every flagged one ``""`` (withheld whole, never
    cut); ``withheld`` how many were; ``complete`` False when some text was shown unmoderated (fail OPEN: the reason
    is in ``reason``); ``meta`` counts and flags only, for the operator."""

    strings: dict[str, Any] = field(default_factory=dict)
    withheld: int = 0
    complete: bool = False
    reason: str = ""
    meta: dict[str, Any] = field(default_factory=dict)


async def moderate_public(client: Any, run_view_strings: Mapping[str, Any], *,
                          flags: ExtrasFlags | None = None, mod_run: moderation.ModerationRun | None = None) -> Moderated:
    """OpenAI's free moderation over the strings a public scout's page shows (``moderation.collect`` builds them from
    a run dict; the keys are opaque). ``client`` is ``moderation.client_for(ctx.llm)`` (``None`` is allowed: nothing is
    checked). With ``mod_run`` the run's caps and its no-text-twice cache apply. A flagged string comes back as ``""``;
    everything else is untouched. Never raises except the run's budget stop; fails open."""
    flags = flags or ExtrasFlags()
    given = dict(run_view_strings)
    if not flags.moderation:
        return Moderated(strings=given, complete=False, reason="disabled", meta={"complete": False, "checks": 0})
    scale = flags.timeout_scale if 0 < flags.timeout_scale <= 1.0 else 1.0
    active = mod_run or moderation.ModerationRun(client, max_requests=flags.moderation_max_requests,
                                                 max_chars=flags.moderation_max_chars)
    got = await quietly("extras.moderation", None, active.screen(given),
                        timeout_s=(moderation.CHECK_TIMEOUT_S + 5.0) * scale)
    if got is None:
        return Moderated(strings=given, complete=False, reason="timeout", meta=active.meta())
    withheld = sum(1 for key, before in given.items() if isinstance(before, str) and before and got.get(key) == "")
    meta = active.meta()
    return Moderated(strings=got, withheld=withheld, complete=bool(meta.get("complete")),
                     reason="ok" if meta.get("complete") else "unmoderated", meta=meta)


def moderation_run(ctx: Any, flags: ExtrasFlags | None = None) -> moderation.ModerationRun | None:
    """The run's :class:`~phiuto.moderation.ModerationRun` — ``ctx.moderation`` — or ``None`` when there is nothing to
    moderate with: only a PUBLIC scout (``ctx.s.visitor``) is moderated, only with the flag on, never offline (the
    offline LLM has no provider client, and every check would report ``no_client``). The run's own caps and cache
    (no text is ever sent twice) come with it."""
    flags = flags or flags_of(ctx)
    settings = getattr(ctx, "s", None)
    if not (flags.moderation and getattr(settings, "visitor", False)) or getattr(settings, "offline", False):
        return None
    client = moderation.client_for(getattr(ctx, "llm", None))
    if client is None:
        return None
    return moderation.ModerationRun(client, max_requests=flags.moderation_max_requests, max_chars=flags.moderation_max_chars,
                                    fail_closed=True)       # a public scout (see above): what was not checked is not shown


def public_moderation(meta: Mapping[str, Any] | None) -> dict[str, int]:
    """What a visitor may learn of the moderation record: how many lines were held back. Everything else
    (categories, reasons, error types, counts) is the operator's."""
    flagged = (meta or {}).get("flagged") if isinstance(meta, Mapping) else 0
    return {"withheld": int(flagged) if isinstance(flagged, int) and not isinstance(flagged, bool) and flagged > 0 else 0}


# ── the last net, the second net and the public projection ───────────────────


def _host_of(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


# The last net ---------------------------------------------------------------------------------------------------------
#
# Every module screens the third-party text it lets out with ``namesafe.safe_text`` (and its own extra rules), and the final
# review (2026-09-30, C1 and C2) showed what that misses: a hyphenated, underscored or camel-cased name, spaced-out or
# invisible characters, a spaced, escaped or spelled-out address or phone number, whitespace inside a URL. The shared
# screen ``extras_types.screen_text`` reads every twin of a string; this net applies it to EVERY string of a fact, at the one
# seam every fact passes on its way to a page (``scrub_facts``), after the module's own re-screen and never instead of it.

MAX_NET_DEPTH = 12                      # a fact nests six levels at most; deeper is not a fact of ours
MAX_NET_NODES = 20_000                  # values one net will read (facts are capped at MAX_FACT_BYTES; junk in a store is not)
MAX_MARKET_ROWS = 40                    # per list of the market card (five markets and a few indicators each, in practice)
MAX_CODES = 20
_DROP: Any = object()                   # what a walk returns for a value that must not be shown at all
# A list item that loses one of these strings is DROPPED whole (a posting without its title or address, an event without
# its label or page is no fact); any other withheld string is blanked, and "" is how the wire says "withheld".
_IDENTITY_KEYS = frozenset({"title", "url", "page_url", "label"})
_BAD_URL_CATEGORIES = frozenset({"Cc", "Cf", "Cs", "Zs", "Zl", "Zp", "Co"})


class _Withheld(Exception):
    """A strict walk met a string the screen withholds: the whole value is dropped."""


def _url_key(key: str) -> bool:
    return key == "url" or key.endswith("_url")


def url_is_clean(url: str) -> bool:
    """Whether ``url`` holds no whitespace, control or invisible character, as written or percent-escaped or written as an
    entity (``%20``, ``%09``, ``%0a``, ``%c2%a0``, ``&#32;``, ``%2520`` ...): whatever follows such a character in a URL is
    free text a page would show beside a link (final review, ``https://fiktivia.example/nyheter/x/ Kestrel Marchetti``)."""
    reading = url
    for _ in range(3):
        if any(ch.isspace() or unicodedata.category(ch) in _BAD_URL_CATEGORIES for ch in reading):
            return False
        nxt = unquote(html.unescape(reading))
        if nxt == reading:
            return True
        reading = nxt
    return not any(ch.isspace() or unicodedata.category(ch) in _BAD_URL_CATEGORIES for ch in reading)


class _Net:
    """One screen of strings under ONE allow-set and one ``known`` set, with the answers remembered (a fact repeats its
    dates, vendors and labels). ``vocab`` and ``places`` are ``ats``'s own vouching, used only as ``ats`` uses them: a text
    the lead-wide set alone reads as a person's name, with no name the RUN knows in it, is re-read with a listed place
    ("San Francisco Bay Area") replaced by a place-holder and with the job-board vocabulary added to the set, and only
    then withheld."""

    def __init__(self, allow: frozenset[str], known: set[str] | frozenset[str], vocab: frozenset[str] | None = None,
                 places: Any = None) -> None:
        self.allow, self.known, self.vocab, self.places = allow, known, vocab, places
        self.nodes = 0
        self._seen: dict[tuple[bool, str], str] = {}

    def text(self, value: str, *, url: bool = False) -> str:
        """``value`` as it may be shown: cleaned of hidden characters, or ``""`` when it names a person, carries a contact
        detail, is unreadable in bounded time — or, for a URL, holds whitespace or a control character."""
        got = self._seen.get((url, value))
        if got is None:
            if url and not url_is_clean(value):
                got = ""
            else:
                shown = value
                if url and extras_types.slug_names_someone(
                        value, self.allow | self.vocab if self.vocab else self.allow, self.known):
                    shown = _origin_of(value)       # a slug that names someone: the site's origin, never the page
                got = extras_types.screen_text(shown, self.allow, self.known)
                if not got and value and shown is value and (self.vocab is not None or self.places is not None):
                    got = self._reread(value)
            self._seen[(url, value)] = got
        return got

    def _reread(self, value: str) -> str:
        """The lead-wide screen withheld ``value``: is it a place or a job-board phrase rather than a person? Never when
        it names someone the run knows (the vocabulary never vouches for one); every re-read runs the shared screen again, so
        a contact detail stays withheld. A text whose place-holder reading is cleaned by the screen (a hidden character
        somewhere) stays withheld."""
        read = self.places(value) if self.places is not None else value
        if namesafe.names_known(read, self.known, self.allow):
            return ""
        for vouch in (self.allow, self.vocab):
            if vouch is None or (vouch is self.allow and read == value):
                continue                    # the plain screen has read exactly this
            got = extras_types.screen_text(read, vouch, self.known)
            if got:
                return got if read == value else (value if got == read else "")
        return ""

    def walk(self, value: Any, key: str = "", depth: int = 0, strict: bool = False) -> Any:
        """``value`` with every string screened (a list of strings loses the withheld ones, a list of objects loses the
        objects whose identity string was withheld, any other withheld string becomes ``""``), every non-string leaf that
        is not JSON-plain removed, and every key screened too (a key the screen changes takes its entry with it). With
        ``strict`` the first withheld string raises :class:`_Withheld` instead. A value too deep or too large raises
        ValueError: the caller drops the fact."""
        self.nodes += 1
        if depth > MAX_NET_DEPTH or self.nodes > MAX_NET_NODES:
            raise ValueError("too deep or too large to re-screen")
        if isinstance(value, str):
            got = self.text(value, url=_url_key(key))
            if strict and value and not got:
                raise _Withheld(key)
            return got
        if value is None or isinstance(value, (bool, int)):
            return value
        if isinstance(value, float):
            return value if math.isfinite(value) else _DROP
        if isinstance(value, Mapping):
            return self._mapping(value, depth, strict)[0]
        if isinstance(value, (list, tuple)):
            items: list[Any] = []
            for item in value:
                if isinstance(item, Mapping):
                    clean, lost = self._mapping(item, depth + 1, strict)
                    if not lost:
                        items.append(clean)
                    continue
                got = self.walk(item, key, depth + 1, strict)
                if got is _DROP or (isinstance(item, str) and item and not got):
                    continue
                items.append(got)
            return items
        return _DROP

    def _mapping(self, value: Mapping[Any, Any], depth: int, strict: bool) -> tuple[dict[str, Any], bool]:
        out: dict[str, Any] = {}
        lost = False
        for name, item in value.items():
            if not isinstance(name, str):
                continue
            if name and self.text(name) != name:
                if strict:
                    raise _Withheld(name)
                continue
            got = self.walk(item, name, depth + 1, strict)
            if got is _DROP:
                continue
            if name in _IDENTITY_KEYS and isinstance(item, str) and item and not got:
                lost = True
            out[name] = got
        return out, lost


def _board_vocabulary(allow: frozenset[str]) -> frozenset[str] | None:
    """``ats``'s own vouching set for its job-board words (its ``_strict``), or None when it cannot be read: the net is then
    the plain one, which withholds "Partner Manager, Strategic Alliances" — the safe way to be wrong."""
    try:
        got = _ats()._strict(allow)
        return frozenset(got) if got else None
    except Exception as exc:                # noqa: BLE001
        log.info("ats's vocabulary not read: %s", type(exc).__name__)
        return None


def _board_places() -> Any:
    """``text -> text`` with every listed place whose second word is a given name ("San Francisco") replaced by ``ats``'s
    place-holder, as ``ats`` reads a location; None when ``ats`` does not offer it (the net then withholds
    "San Francisco Bay Area": the safe way to be wrong)."""
    try:
        ats = _ats()
        pattern, word = ats._place_phrases(), str(ats._PLACE_WORD)
        return lambda text: pattern.sub(word, text)
    except Exception as exc:                # noqa: BLE001
        log.info("ats's place phrases not read: %s", type(exc).__name__)
        return None


def _fact_net(key: str, allow: frozenset[str], known: set[str] | frozenset[str], company_name: str) -> _Net:
    """The net for one fact. The corporate group's registered names are vouched for by the LEAD's own name, exactly as
    ``_scrub_group`` does (only when the caller gave it one: a name is never vouched for by itself); the hiring board's by
    the board's own words."""
    if key == "group" and company_name:
        allow = frozenset(allow) | namesafe.allow_set(company_name)
    if key == "ats":
        return _Net(frozenset(allow), known, _board_vocabulary(frozenset(allow)), _board_places())
    return _Net(frozenset(allow), known)


def _after_net_ats(fact: Any) -> Any:
    return fact if isinstance(fact, dict) and fact.get("board_url") else None    # a board with no address is not a fact


def _after_net_group(fact: Any) -> Any:
    """A registered name the net withheld takes the LEI, the record link and the group key with it (``GroupResult.fact``
    does the same), because the record names the entity one click away."""
    if not isinstance(fact, dict):
        return None
    if not fact.get("legal_name"):
        fact.update(legal_name="", lei="", record_url="", group_key="")
    parent = fact.get("parent")
    if isinstance(parent, dict) and not parent.get("name"):
        parent.update(name="", lei="", record_url="")
        fact["group_key"] = ""
    return fact


_AFTER_NET = {"ats": _after_net_ats, "group": _after_net_group}


# The facade's net over what a PUBLIC scout's per-company extras return (signals, provenance rows, DNS hits) ---------------


def _net_signals(signals: Sequence[Signal], net: _Net, what: str) -> list[Signal]:
    """The signals whose every string passes the net, cleaned. One that does not is dropped whole: a signal is a claim, and
    a claim with a withheld quote is not the claim the module made. An unchanged signal is the same OBJECT (the caller
    knows which one is ``ats``'s by identity)."""
    kept: list[Signal] = []
    for signal in signals:
        try:
            data = signal.model_dump(mode="json")
            clean = net.walk(data, strict=True)
            kept.append(signal if clean == data else Signal.model_validate(clean))
        except (_Withheld, ValueError, RecursionError, TypeError) as exc:
            log.info("extras.%s signal withheld by the last net: %s", what, type(exc).__name__)
    return kept


def _net_rows(rows: Sequence[SourceRow], allow: frozenset[str], known: set[str] | frozenset[str],
              what: str) -> list[SourceRow]:
    """The provenance rows with their title, snippet, query and address through the net (a withheld one is blanked, the
    row is kept: it still says what was read and how it went) and their ``meta`` walked (ids, counts and flags: a string
    the net withholds is blanked and a key it would change is removed)."""
    net = _fact_net(what, allow, known, "")
    out: list[SourceRow] = []
    for row in rows:
        try:
            def one(value: Any, *, url: bool = False) -> str:
                return net.text(value, url=url) if isinstance(value, str) else ""
            meta = net.walk(dict(row.meta)) if isinstance(row.meta, Mapping) else {}
            out.append(dataclasses.replace(row, title=one(row.title), snippet=one(row.snippet), query=one(row.query),
                                           url=one(row.url, url=True), meta=meta if isinstance(meta, dict) else {}))
        except (ValueError, RecursionError, TypeError) as exc:
            log.info("extras.%s row dropped by the last net: %s", what, type(exc).__name__)
    return out


def _net_hits(hits: Sequence[Mapping[str, Any]], net: _Net, what: str) -> list[dict[str, Any]]:
    kept: list[dict[str, Any]] = []
    for hit in hits:
        try:
            clean = net.walk(dict(hit), strict=True)
            if isinstance(clean, dict):
                kept.append(clean)
        except (_Withheld, ValueError, RecursionError, TypeError) as exc:
            log.info("extras.%s competitor hit withheld by the last net: %s", what, type(exc).__name__)
    return kept


def _net_part(part: _Part, allow: frozenset[str], known: set[str] | frozenset[str]) -> None:
    net = _fact_net(part.name, allow, known, "")
    part.signals = _net_signals(part.signals, net, part.name)
    part.sources = _net_rows(part.sources, allow, known, part.name)
    part.hits = _net_hits(part.hits, net, part.name)


# The second net -------------------------------------------------------------------------------------------------------


def _scrub_ats(fact: Mapping[str, Any], allow: frozenset[str], known: set[str] | frozenset[str],
               company_name: str = "") -> dict[str, Any] | None:
    """``ats``'s own re-screen (its integration note §6): the board's address, each matching title and address, the
    department names and the locations, with ``ats.screen_text`` / ``ats.screen_url`` — never the lead-wide text net,
    which blanks "San Francisco Bay Area" and keeps a mark-hidden name. A board whose address names someone now is
    dropped whole."""
    ats = _ats()
    out = copy.deepcopy(dict(fact))
    out["board_url"] = ats.screen_url(str(out.get("board_url") or ""), allow, known)
    if not out["board_url"]:
        return None
    matching = []
    for item in out.get("matching") or []:
        title = ats.screen_text(str(item.get("title") or ""), allow, known)
        url = ats.screen_url(str(item.get("url") or ""), allow, known)
        if title and url:
            matching.append({**item, "title": title, "url": url})
    out["matching"] = matching
    out["by_department"] = [{**d, "department": ats.screen_text(str(d.get("department") or ""), allow, known)}
                            for d in out.get("by_department") or []]
    out["locations"] = [x for x in (ats.screen_text(str(loc), allow, known) for loc in out.get("locations") or []) if x]
    return out


def _scrub_site(fact: Mapping[str, Any], allow: frozenset[str], known: set[str] | frozenset[str],
                company_name: str = "") -> dict[str, Any] | None:
    site = sitefacts.scrub(sitefacts.SiteFacts.model_validate(dict(fact)), allow, known, company_name=company_name)
    return site.model_dump(mode="json") if site is not None else None


def _scrub_dns(fact: Mapping[str, Any], allow: frozenset[str], known: set[str] | frozenset[str],
               company_name: str = "") -> dict[str, Any]:
    out = copy.deepcopy(dict(fact))
    for entry in [out.get("email_provider"), *(out.get("vendors") or [])]:
        if isinstance(entry, dict):
            entry["source_url"] = dnsfacts.rescrub(str(entry.get("source_url") or ""), "", known, allow)[0]
    return out


def _origin_of(url: str) -> str:
    """``scheme://host/`` of ``url``, or "" when it has none (or does not parse)."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return ""
    return f"{parts.scheme}://{parts.netloc}/" if parts.scheme and parts.netloc else ""


def _safe_link(url: str, known: set[str] | frozenset[str], allow: frozenset[str]) -> str:
    """``namesafe.safe_url``, then ``extras_types.slug_names_someone`` (a slug that names someone in a spelling ``safe_url``
    never reads: ``karlsson.anders``, ``karlsson-anders-1234``): the URL, or the site's origin as ``safe_url`` cuts one."""
    safe = namesafe.safe_url(url, known, allow)
    if safe and safe == url and extras_types.slug_names_someone(url, allow, known):
        return _origin_of(url)
    return safe


def _scrub_newsroom(fact: Mapping[str, Any], allow: frozenset[str], known: set[str] | frozenset[str],
                    company_name: str = "") -> dict[str, Any]:
    out = dict(fact)
    out["url"] = _safe_link(str(out.get("url") or ""), known, allow)
    return out


def _scrub_timeline(events: Sequence[Mapping[str, Any]], allow: frozenset[str],
                    known: set[str] | frozenset[str], company_name: str = "") -> list[dict[str, Any]]:
    """An event whose label, either address or host reads as a person's now is DROPPED, not blanked
    (timeline's integration note, "Second net")."""
    kept = []
    for event in events:
        label, url, page = str(event.get("label") or ""), str(event.get("url") or ""), str(event.get("page_url") or "")
        if (namesafe.safe_text(label, allow, known) != label or _safe_link(url, known, allow) != url
                or _safe_link(page, known, allow) != page
                or timeline.host_reads_personal(_host_of(page), known, allow)):
            continue
        kept.append(copy.deepcopy(dict(event)))
    return kept


def _scrub_group(fact: Mapping[str, Any], allow: frozenset[str], known: set[str] | frozenset[str],
                 company_name: str = "") -> dict[str, Any]:
    """The names re-held with ``gleif``'s own second-net tests, which are stricter than ``safe_text`` and know legal
    forms ("SPOTIFY TECHNOLOGY S.A."): the lead's registered name through ``lead_name`` (a given name in it only when the
    company's own name vouches for it), a parent's through ``parent_name`` (no given name at all, and a holding
    company's only when the LEAD's own words vouch for it). A name that fails is withheld as ``GroupResult.fact``
    withholds one: the LEI, the record link and the group key go with it, because the record names the entity one
    click away. ``company_name`` is the lead's own name (the registered name stands in when it is not given). The shared
    screen (``extras_types.screen_text``, which reads the twins these two do not) is the last net over the result, and
    :func:`_after_net_group` gives a name IT withholds the same consequences."""
    out = copy.deepcopy(dict(fact))
    own = namesafe.allow_set(company_name or str(out.get("legal_name") or ""))
    if out.get("legal_name") and gleif.lead_name(str(out["legal_name"]), allow, known, own=own) != out["legal_name"]:
        out.update(legal_name="", lei="", record_url="", group_key="")
    parent = out.get("parent")
    if isinstance(parent, dict) and parent.get("name") and gleif.parent_name(str(parent["name"]), own, known) != parent["name"]:
        parent.update(name="", lei="", record_url="")
        out["group_key"] = ""
    return out


_SCRUBBERS = {"ats": _scrub_ats, "sitefacts": _scrub_site, "dnsfacts": _scrub_dns, "newsroom": _scrub_newsroom,
              "timeline": _scrub_timeline, "group": _scrub_group}


def scrub_facts(facts: Mapping[str, Any] | None, allow: frozenset[str] = frozenset(),
                known: set[str] | frozenset[str] = frozenset(), *, company_name: str = "") -> dict[str, Any]:
    """``facts`` held again to the run's names AS THEY STAND NOW — each fact through its own module's re-screen, then
    every string of it (and every key) through the last net, ``extras_types.screen_text`` (URLs also through
    :func:`url_is_clean`) — for ``deliver.scrub_lead`` (which ``Engine._snapshot`` re-runs over every lead with the names
    learned since) and for the public projection. Pure, idempotent, and it fails CLOSED per fact: one that cannot be
    re-screened is dropped, the others stay. Keys it does not know are dropped. ``company_name`` is the lead's own name:
    the group's registered names are vouched for by it."""
    out: dict[str, Any] = {}
    if not isinstance(facts, Mapping):
        return out
    allow = allow if isinstance(allow, frozenset) else frozenset(allow or ())
    known = frozenset() if known is None else known
    for key in FACT_KEYS:
        if facts.get(key) in (None, "", [], {}):
            continue
        try:
            scrubbed = _SCRUBBERS[key](facts[key], allow, known, company_name)
            if scrubbed not in (None, "", [], {}):
                scrubbed = _fact_net(key, allow, known, company_name).walk(scrubbed)
                if scrubbed is not _DROP and key in _AFTER_NET:
                    scrubbed = _AFTER_NET[key](scrubbed)
        except Exception as exc:            # noqa: BLE001 — fail closed: a fact that cannot be re-held is not shown
            log.info("extras.scrub %s dropped: %s", key, type(exc).__name__)
            continue
        if scrubbed is not _DROP and scrubbed not in (None, "", [], {}):
            out[key] = scrubbed
    return out


# The public projection ------------------------------------------------------------------------------------------------
#
# WHITELISTS, not blacklists: a key that ``frontend/src/app/scout/extras/types.ts`` does not declare never leaves, at any
# depth (final review: ``recruiter``, ``hiring_manager``, ``contact``, ``officer`` and any vendor key the next release adds).
# ``WIRE_TYPES`` is keyed by the TypeScript type's own name; ``tests/test_extras.py`` reads types.ts and fails when a
# whitelist and its type differ, in either direction, so neither can drift on its own.

_SCALAR: Any = "scalar"                 # a leaf: a string, a boolean, a number or null


def _obj(*scalars: str, **nested: Any) -> dict[str, Any]:
    return {**dict.fromkeys(scalars, _SCALAR), **nested}


_DEPARTMENT_HIRING = _obj("department", "n", "newest")
_MATCHING_POSTING = _obj("title", "department", "date", "url")
_HIRING_VIEW = _obj("vendor", "vendor_label", "board_url", "postings_read", "n_open", "n_open_at_least", "n_matching",
                    "n_matching_at_least", "titles_withheld", "newest", "fetched_at", "basis", "only_linked",
                    by_department=[_DEPARTMENT_HIRING], locations=[_SCALAR], matching=[_MATCHING_POSTING])
_DNS_VENDOR = _obj("vendor", "category", "basis", "record_hint", "mapping", "source_url")
_DNS_STACK = _obj("domain", "checked_at", "complete", "spf_truncated", email_provider=_DNS_VENDOR, vendors=[_DNS_VENDOR])
_FACT_EVIDENCE = _obj("url", "basis", "value", "detail", "fetched_at")
_LOCALE_FACT = _obj("code", bases=[_SCALAR], evidence=[_FACT_EVIDENCE])
_CURRENCY_FACT = _obj("code", "count", "on_pricing_page", bases=[_SCALAR], evidence=[_FACT_EVIDENCE])
_MOTION_EVIDENCE = _obj("kind", "phrase", "lang", "url")
_HEADCOUNT = _obj("value", "min", "max", "label")
_WIKIDATA_REF = _obj("qid", "label")
_ORG_DECL = _obj("name", "legal_name", "url", "founding_date", "country", "locality", "vat_id", "lei_code", "duns",
                 "iso6523", "source_url", "fetched_at", "label", same_as=[_SCALAR], schema_types=[_SCALAR],
                 wikidata=_WIKIDATA_REF, number_of_employees=_HEADCOUNT)
_SITE_FACTS = _obj("company_domain", "pages_read", "pages_ignored", "motion", "has_public_pricing", "pricing_url",
                   "pricing_page_read", "basis", org=_ORG_DECL, markets=[_LOCALE_FACT], page_locales=[_LOCALE_FACT],
                   languages=[_LOCALE_FACT], currencies=[_CURRENCY_FACT], motion_evidence=[_MOTION_EVIDENCE],
                   pricing_evidence=[_FACT_EVIDENCE])
_SITE_TIMELINE_EVENT = _obj("date", "page_class", "kind", "market", "label", "url", "page_url", "source", "basis", "detail",
                            "is_new", "pages", "age_days", "observed_at")
_NEWSROOM_FACT = _obj("url", "host", "format", "items_read", "events_kept", "latest", "checked_at", "basis")
_GROUP_PARENT = _obj("relation", "lei", "name", "country", "lei_status", "corroboration", "record_url")
_CORPORATE_GROUP = _obj("source", "licence", "lei", "legal_name", "lei_status", "record_url", "group_key", "parent_known",
                        "number_source", "basis", "coverage", "merged", parent=_GROUP_PARENT)
_MARKET_BAND = _obj("code", "lower", "upper", "count", "employees")
_MARKET_SIZE_FACT = _obj("country", "nace", "nace_label", "size_band", "min_employees", "max_employees", "count", "unit",
                         "employees", "year", "dataset", "publisher", "source_url", "data_url", "licence", "attribution",
                         "updated", "approximate", "population", "official", "text", "enterprises", "establishments",
                         employee_flags=[_SCALAR], bands=[_MARKET_BAND], flags=[_SCALAR])
_MARKET_CONTEXT_LINE = _obj("text", "value", "unit", "dataset", "year", "source_url", "indicator", "country", "scope",
                            "updated", "data_url", "licence", "attribution", flags=[_SCALAR])

WIRE_TYPES: dict[str, dict[str, Any]] = {
    "DepartmentHiring": _DEPARTMENT_HIRING, "MatchingPosting": _MATCHING_POSTING, "HiringView": _HIRING_VIEW,
    "DnsVendor": _DNS_VENDOR, "DnsStack": _DNS_STACK, "FactEvidence": _FACT_EVIDENCE, "LocaleFact": _LOCALE_FACT,
    "CurrencyFact": _CURRENCY_FACT, "MotionEvidence": _MOTION_EVIDENCE, "Headcount": _HEADCOUNT,
    "WikidataRef": _WIKIDATA_REF, "OrgDecl": _ORG_DECL, "SiteFacts": _SITE_FACTS,
    "SiteTimelineEvent": _SITE_TIMELINE_EVENT, "NewsroomFact": _NEWSROOM_FACT, "GroupParent": _GROUP_PARENT,
    "CorporateGroup": _CORPORATE_GROUP, "MarketBand": _MARKET_BAND, "MarketSizeFact": _MARKET_SIZE_FACT,
    "MarketContextLine": _MARKET_CONTEXT_LINE,
}
# Fact key -> what the wire calls it and the shape it has there (``LeadWire`` in types.ts; ``stack`` is C2's, not ours)
_LEAD_SHAPES: dict[str, Any] = {"ats": _HIRING_VIEW, "sitefacts": _SITE_FACTS, "dnsfacts": _DNS_STACK,
                                "newsroom": _NEWSROOM_FACT, "timeline": [_SITE_TIMELINE_EVENT]}
MAX_PROJECTED_ITEMS = 500               # per list: a board's cap is far below it


def _project(value: Any, shape: Any) -> Any:
    """``value`` cut to ``shape``: an object keeps only the keys the shape names, a list only the items of the right kind,
    a leaf only a string, boolean, finite number or null. What does not fit is ``_DROP`` (or, inside an object or a list,
    simply absent): the projection never raises and never passes a key it was not given."""
    if value is None:
        return None
    if shape is _SCALAR:
        if isinstance(value, (str, bool, int)) or (isinstance(value, float) and math.isfinite(value)):
            return value
        return _DROP
    if isinstance(shape, list):
        if not isinstance(value, (list, tuple)):
            return _DROP
        items = (_project(item, shape[0]) for item in list(value)[:MAX_PROJECTED_ITEMS])
        return [item for item in items if item is not _DROP and item is not None]
    if not isinstance(value, Mapping):
        return _DROP
    out = {}
    for name, sub in shape.items():
        if name in value:
            got = _project(value[name], sub)
            if got is not _DROP:
                out[name] = got
    return out


# what nothing on a page renders and every one of which is an identifier a hostile site could claim for someone else
_SITE_IDENTIFIERS = ("vat_id", "lei_code", "duns", "iso6523")


def public_lead(facts: Mapping[str, Any] | None, allow: frozenset[str] = frozenset(),
                known: set[str] | frozenset[str] = frozenset(), *, company_name: str = "") -> dict[str, Any]:
    """The lead-level keys a visitor's page may carry (``hiring``, ``site``, ``dns``, ``newsroom``,
    ``site_timeline``): a WHITELIST projection of ``LeadWire`` (types.ts) — every key its types do not declare, at every
    level, is dropped — re-screened by :func:`scrub_facts`, so every string that stays has also passed the last net.
    Data minimisation on top: the site's declared identifiers (VAT id, LEI, DUNS, ISO 6523) and its ``sameAs`` profile
    links are not sent — no panel renders them."""
    try:
        return _public_lead(facts, allow, known, company_name)
    except Exception as exc:                # noqa: BLE001 — fail closed: a stored lead of a shape nobody expected shows no extras
        log.info("extras.public_lead dropped: %s", type(exc).__name__)
        return {}


def _public_lead(facts: Any, allow: frozenset[str], known: set[str] | frozenset[str], company_name: str) -> dict[str, Any]:
    if not isinstance(facts, Mapping):
        return {}
    held = {key: got for key, shape in _LEAD_SHAPES.items() if key in facts
            and (got := _project(facts[key], shape)) not in (_DROP, None)}
    scrubbed = scrub_facts(held, allow, known, company_name=company_name)
    out: dict[str, Any] = {}
    for key, wire in PUBLIC_LEAD_KEYS.items():
        if key in scrubbed:
            got = _project(scrubbed[key], _LEAD_SHAPES[key])
            if got not in (_DROP, None, {}, []):
                out[wire] = got
    site = out.get("site")
    if isinstance(site, dict) and isinstance(site.get("org"), dict):
        org = dict(site["org"])
        for name in _SITE_IDENTIFIERS:
            org.pop(name, None)
        org["same_as"] = []
        out["site"] = {**site, "org": org}
    return out


def public_group(facts: Mapping[str, Any] | None, allow: frozenset[str] = frozenset(),
                 known: set[str] | frozenset[str] = frozenset(), *, company_name: str = "") -> dict[str, Any] | None:
    """``company.group`` for the page, re-screened, or ``None``: a WHITELIST projection of ``CorporateGroup`` (types.ts).
    ``merged`` (the sister companies folded into this lead at delivery, set by the caller from
    :attr:`GroupRollup.merged_counts`) is always there: the page's type requires a number."""
    try:
        return _public_group(facts, allow, known, company_name)
    except Exception as exc:                # noqa: BLE001 — fail closed: no group line rather than a page that will not load
        log.info("extras.public_group dropped: %s", type(exc).__name__)
        return None


def _public_group(facts: Any, allow: frozenset[str], known: set[str] | frozenset[str],
                  company_name: str) -> dict[str, Any] | None:
    if not isinstance(facts, Mapping):
        return None
    held = _project(facts.get("group"), _CORPORATE_GROUP)
    if held in (_DROP, None, {}):
        return None
    group = scrub_facts({"group": held}, allow, known, company_name=company_name).get("group")
    group = _project(group, _CORPORATE_GROUP) if group is not None else None
    if group in (_DROP, None, {}):
        return None
    merged = group.get("merged")
    return {**group, "merged": merged if isinstance(merged, int) and not isinstance(merged, bool) else 0}


def _market_row(row: Any, shape: dict[str, Any], net: _Net, allow: frozenset[str],
                known: set[str] | frozenset[str]) -> dict[str, Any] | None:
    """One row of the market card, or None: a row of the wrong kind, or one with ANY string the nets withhold, is dropped
    whole (a figure whose label or link fails is not shown with a hole in it)."""
    if not isinstance(row, Mapping):
        return None
    text = row.get("text")
    if isinstance(text, str) and text and namesafe.safe_text(text, allow, known) != text:
        return None
    projected = _project(row, shape)
    if not isinstance(projected, dict):
        return None
    projected.pop("data_url", None)         # ``source_url`` is the link to show
    try:
        clean = net.walk(projected, strict=True)
    except (_Withheld, ValueError, RecursionError):
        return None
    return clean if isinstance(clean, dict) else None


def public_market(market: Mapping[str, Any] | None, known: set[str] | frozenset[str] = frozenset()) -> dict[str, Any]:
    """The run's market card for the page: a WHITELIST projection of ``MarketSizeFact`` / ``MarketContextLine`` /
    ``RunResultWire`` (types.ts), every ``text`` re-held with ``marketsize.template_allow()`` (without it "Statistics
    Sweden (SCB)" reads as a name and the sentence is withheld), ``data_url`` dropped (``source_url`` is the link to show),
    every other string through the last net. A figure whose sentence fails is dropped, never cut. It FAILS CLOSED: a
    list that is not a list is empty, a row that is not an object or cannot be read is skipped (never an exception:
    a stored card of the wrong shape must not turn a page into a 500)."""
    try:
        return _public_market(market, frozenset() if known is None else known)
    except Exception as exc:                # noqa: BLE001 — fail closed: no market card rather than a page that will not load
        log.info("extras.public_market dropped: %s", type(exc).__name__)
        return {}


def _public_market(market: Any, known: set[str] | frozenset[str]) -> dict[str, Any]:
    if not isinstance(market, Mapping):
        return {}
    allow = marketsize.template_allow()
    net = _Net(frozenset(allow), known)
    out: dict[str, Any] = {}
    for key, shape in (("market_size", _MARKET_SIZE_FACT), ("market_context", _MARKET_CONTEXT_LINE)):
        raw = market.get(key)
        rows: list[dict[str, Any]] = []
        for row in (list(raw)[:MAX_MARKET_ROWS] if isinstance(raw, (list, tuple)) else []):
            try:
                kept = _market_row(row, shape, net, allow, known)
            except Exception as exc:        # noqa: BLE001 — fail closed: this row is not shown, the others stay
                log.info("extras.public_market %s row dropped: %s", key, type(exc).__name__)
                continue
            if kept is not None:
                rows.append(kept)
        out[key] = rows
    for key in ("market_omitted", "market_context_for"):
        raw = market.get(key)
        # a code is a string; a whole number is read as its digits (as before), anything else is not a code
        codes = [str(x) for x in (raw if isinstance(raw, (list, tuple)) else [])
                 if isinstance(x, str) or (isinstance(x, int) and not isinstance(x, bool))][:MAX_CODES]
        out[key] = [code for code in codes if code and net.text(code) == code]
    scout = market.get("market_scout")
    out["market_scout"] = scout if (isinstance(scout, str) and scout and namesafe.safe_text(scout, allow, known) == scout
                                    and net.text(scout) == scout) else ""
    return out


__all__ = [
    "EXTRA_REGISTER_HOSTS", "FACT_KEYS", "LANE_UPGRADES", "MAX_FACT_BYTES", "PUBLIC_COMPANY_KEYS", "PUBLIC_LEAD_KEYS",
    "WIRE_TYPES", "CompanyExtras", "ExtrasApiClient", "ExtrasFlags", "ExtrasRun", "GroupRollup", "Moderated", "RunExtras",
    "RunExtrasTask", "allow_for", "bind_registers", "close_run", "company_extras", "customer_group_keys",
    "extra_registers", "extras_hosts", "flags_of", "group_rollup", "hosts_by_extra", "make_extras_client",
    "moderate_public", "moderation_run",
    "public_group", "public_lead", "public_market", "public_moderation", "record_sources", "route", "run_extras",
    "run_for", "scrub_facts", "start_run_extras", "url_is_clean",
]
