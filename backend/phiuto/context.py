"""The per-run context every stage receives — with the run's provenance recorder: the lane a row
belongs to, and the sinks behind the fetch, free-search and paid-search seams — and the small
site-mapping helper both loops share (``site.map`` in ``identity/14`` §3.3)."""

from __future__ import annotations

import asyncio
import logging
import re
import sqlite3
import time
import traceback
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse

from . import namesafe
from .config import Settings
from .gateway import Gateway
from .geo import ISO as _ISO, country_code  # noqa: F401 — re-exported until 2026-10-13; new code imports phiuto.geo
from .htmltext import Page
from .llm import LLM, SearchHit
from .store import Store
from .untrusted import instructs, shown, withhold_instructions
from .urls import isolated_site, on_company_site

if TYPE_CHECKING:
    from .jev import JevClient
    from .sources import Sources
    from .websearch import WebResult

log = logging.getLogger("phiuto.context")


# ── provenance: which study a source row belongs to, and whose search it was ─
# Set around a stage, read where a row is recorded (Ctx.record_source). ContextVars, because the stages that record
# are asyncio tasks several levels down (gather'd per company, per page): a task copies the context it was created
# in, so sub-work keeps the lane and the scope of the stage that started it without any argument threaded through.
source_lane: ContextVar[str] = ContextVar("phiuto_source_lane", default="")
source_role: ContextVar[str] = ContextVar("phiuto_source_role", default="")
# Ruling 33 (redaction by SEAM): True inside work that looks for a person — the exploration for one, the signal
# research that corroborates a found owner. What a search there asked and what its results said may carry the name,
# so a row recorded under it keeps its address only. Hosted runs only in practice: a public scout names nobody.
person_scope: ContextVar[bool] = ContextVar("phiuto_person_scope", default=False)
# B5 (REVISIONS 6 and 10): a study that reads one platform's search results as LINKS — Reddit posts, LinkedIn company
# pages — keeps only the results it reads; the others its searches returned (a user's own profile, a person's page, a
# post on one, another site, a post titled with an account's name) are never recorded, whichever tier's search
# returned them. Called with the result's address and title. None: every result is kept.
source_keep: ContextVar[Callable[[str, str], bool] | None] = ContextVar("phiuto_source_keep", default=None)


@contextmanager
def keeping(keep: Callable[[str, str], bool]) -> Iterator[None]:
    """Record a ``hit`` inside only when ``keep(url, title)`` says the study reads it (:data:`source_keep`)."""
    token = source_keep.set(keep)
    try:
        yield
    finally:
        source_keep.reset(token)


@contextmanager
def lane(name: str, *, role: str = "") -> Iterator[None]:
    """Record the rows of the work inside under ``name`` (progress Ruling 8), and ``role`` in their meta when given
    (``"seller"``: the seller's own site). The store refuses a lane outside its vocabulary when the row is written."""
    lane_token, role_token = source_lane.set(name), source_role.set(role)
    try:
        yield
    finally:
        source_role.reset(role_token)
        source_lane.reset(lane_token)


@contextmanager
def person_scope_on() -> Iterator[None]:
    """Everything recorded inside keeps its addresses only (Ruling 33)."""
    token = person_scope.set(True)
    try:
        yield
    finally:
        person_scope.reset(token)


@contextmanager
def _the_runs_own() -> Iterator[None]:
    """For a row that belongs to the run, not to the search it was recorded beside (the free-search cap's marker): no
    person's scope, and no study's lane or role — those are the task's whose query happened to come back last, so the
    row would land in a different lane from one run to the next (review B3-2 m-2)."""
    scope, lane_token, role_token = person_scope.set(False), source_lane.set(""), source_role.set("")
    try:
        yield
    finally:
        source_role.reset(role_token)
        source_lane.reset(lane_token)
        person_scope.reset(scope)


# a row whose recorder named no lane and ran in no study's: a page is the website's, a search the web search's
_DEFAULT_LANE = {"fetch": "website", "query": "web_search", "hit": "web_search"}
# the paid tier's label everywhere it is stored or said (Ruling 22): never the provider's name
PROVIDER_SEARCH = "provider_search"
# the aggregate ``fetch`` event's buckets; every outcome not named here is "failed" (timeout, error, too_large, not_html)
FETCH_BUCKETS = ("ok", "blocked", "refused", "cache_hit", "failed")
_BUCKET_OF = {"ok": "ok", "cache_hit": "cache_hit", "blocked": "blocked", "robots_refused": "refused",
              "gateway_refused": "refused"}
_AGGREGATE_EVERY_S = 1.0        # the live view needs motion, not a flood: one fetch aggregate a second at most
_BUCKET_WORDS = {"ok": "read", "cache_hit": "read from the cache", "blocked": "refused by the site",
                 "refused": "not fetched by rule or robots.txt", "failed": "not read"}


def _fetch_sentence(lanes: dict[str, dict[str, int]]) -> str:
    """The aggregate in words, counts only, for the operator's run log (a visitor's screen composes its own)."""
    total = {bucket: sum(counts.get(bucket, 0) for counts in lanes.values()) for bucket in FETCH_BUCKETS}
    return "Pages so far: " + ", ".join(f"{n} {_BUCKET_WORDS[bucket]}" for bucket, n in total.items() if n) + "."


# ── other people's text on its way into a prompt (task U1, WP10's hand-off) ──

# What :func:`untrusted.shown` prints in place of a line addressed to a model: how :meth:`UntrustedText.line` counts one
# without reading the text twice (tests/test_untrusted_adoption.py holds the two equal).
_LINE_WITHHELD = "[text addressed to AI models was withheld]"


@dataclass
class UntrustedText:
    """Somebody else's text on its way into a model's prompt — a page, a search result, a link's words, a quote a page
    gave us — through the one filter, :mod:`phiuto.untrusted`, counting the lines it withheld. The prompts' task text,
    schema descriptions and the seller's own URL never pass through here; nor does fixed vocabulary.

    Best-effort by design (``untrusted``'s docstring): the gates that hold are grounding, the opened-host rule and the
    deny-list. What this adds is that an attack is SEEN: each run has one (``Ctx.untrusted``), and the run says the
    count once when it ends (``Ctx.flush_sources``) — a number, never the text, which is somebody else's words and may
    name a person. A prompt built in a worker thread keeps one of its own and hands it over on the loop (:meth:`add`),
    so the run's is only ever written from the loop."""

    withheld: int = 0

    def text(self, text: str) -> str:
        """A block — a page's text, a tool's answer — with every line addressed to a model withheld, two neighbouring
        lines read together too (:func:`untrusted.withhold_instructions`); the other lines lose their invisible payload
        characters."""
        kept, withheld = withhold_instructions(text)
        self.withheld += withheld
        return kept

    def line(self, text: str, limit: int) -> str:
        """One line — a title, a link's words, a search result, a fact a page gave us — collapsed to one line, clipped
        to ``limit`` and withheld whole when it is addressed to a model (:func:`untrusted.shown`)."""
        kept = shown(text, limit)
        if kept == _LINE_WITHHELD:
            self.withheld += 1
        return kept

    def value(self, text: str, limit: int) -> str:
        """One line that becomes a VALUE — a company's name read from a link's words or a search result's title — or
        "" when it is addressed to a model: the withheld marker must never become somebody's name."""
        kept = self.line(text, limit)
        return "" if kept == _LINE_WITHHELD else kept

    def addressed(self, text: str) -> bool:
        """Whether ``text`` is addressed to a model — counted when it is. For what is left out rather than shown
        withheld: a link whose address is (strategy.py's rule for the links a page shows its specialists)."""
        if instructs(text):
            self.withheld += 1
            return True
        return False

    def add(self, other: UntrustedText) -> None:
        self.withheld += other.withheld


def failure_frames(exc: BaseException) -> str:
    """The traceback's *frames* — files, lines, function names — and not its message. An exception's
    text can quote a prospect's name, a page's text or a URL (``KeyError('Karin …')``), and a
    container log is outside erasure entirely; the type and the frames are what a fix needs. The
    same rule ``server.py`` applies to a 500. File, line and function only — not the source line,
    which is code today and a string literal the day someone writes one."""
    return "\n".join(f'  File "{f.filename}", line {f.lineno}, in {f.name}'
                     for f in traceback.extract_tb(exc.__traceback__))


@dataclass
class Ctx:
    run_id: str
    s: Settings
    store: Store
    gw: Gateway
    llm: LLM
    started: float = field(default_factory=time.monotonic)
    max_minutes: float = 20.0
    cancelled: bool = False
    sources: Sources | None = None     # the free tiers (docs/adr/0010); None = paid search only
    # A visitor's scout only (progress Rulings 47 and 62): the folded words of every person's name on a card grid of a
    # page this run fetched (people.names_on_pages), so the same name is caught again on its own and in a URL's path
    # (namesafe). Never the words of a text the filter blanked: one company's headline must not blank another
    # company's own quotes. Memory only, for the life of the run; never stored.
    known_names: set[str] = field(default_factory=set)
    # provider searches the studies have bought this run, against Settings.study_paid_cap (progress Ruling 63;
    # research.take_study_paid is the one place that counts them)
    study_paid: int = 0
    # the provenance record (plan workstream D): rows the store refused or could not write — counted, never raised —
    # and rows a visitor's scout keeps out, for now or for good, because their address reads as one person's own
    # (Ruling 61)
    sources_dropped: int = 0
    sources_withheld: int = 0
    # A visitor's scout only: the registrable domains it may record although they read as one person's own — the
    # visitor's own website, and every candidate Ruling 61's check let through (``clear_domain``). The pages fetched
    # on such a domain before that decision wait in ``_held``, memory only; those still waiting when the run ends
    # (a left-out candidate's) are dropped by ``flush_sources``.
    cleared_domains: set[str] = field(default_factory=set)
    # every page, result and quote this run put in front of a model went through here; what it withheld is said once
    # when the run ends (task U1)
    untrusted: UntrustedText = field(default_factory=UntrustedText)
    # phiuto-12's extras (INTEGRATION-extras §2.3): the run's ``extras.ExtrasRun`` (its one API client and per-run
    # budgets — built by the facade on first use, closed by ``extras.close_run``) and a public scout's content check
    # (``moderation.ModerationRun``, from ``extras.moderation_run``). Memory only, for the life of the run.
    extras_run: Any = None
    moderation: Any = None
    # the extras that broke or timed out this run, and every company whose extras call failed whole — counted, never
    # raised: an extra never costs a company or the run (X1b item 5)
    extras_failed: int = 0
    jev: JevClient | None = None
    # what this run built its Product Model on, before the playbook (``understand.SellerRead``): what a correction
    # at the review pause is saved against
    seller_read: Any = None
    # the seller's own site as this run read it, documents apart (``understand.crawl_seller``): a customer is looked up
    # in an open register only by a name these pages print. Empty for a run that read no site (a continuation)
    seller_site: Any = ()
    _held: dict[str, list[dict[str, Any]]] = field(default_factory=dict, init=False, repr=False)
    _fetch_totals: dict[str, dict[str, int]] = field(default_factory=dict, init=False, repr=False)
    _fetch_pending: bool = field(default=False, init=False, repr=False)
    _fetch_timer: asyncio.TimerHandle | None = field(default=None, init=False, repr=False)
    _fetch_timer_loop: asyncio.AbstractEventLoop | None = field(default=None, init=False, repr=False)
    _sources_said: bool = field(default=False, init=False, repr=False)       # flush_sources ran: no aggregate after it
    _drops_logged: set[str] = field(default_factory=set, init=False, repr=False)

    def emit(self, kind: str, message: str, **data: Any) -> None:
        """Append to the ledger. Identifiers, counts and messages only — never a
        person's field values (``identity/12`` R6)."""
        if self.store is not None:
            self.store.add_event(self.run_id, kind, message, data)


    def emit_jev(self, seam: str, target: str, latency_ms: float, verdict: str,
                 confidence: float | None = None, cost_eur: float = 0.0) -> None:
        """Emit a structured System One decision to the run ledger and live SSE event stream.
        Adheres to identity/12 R6: domain, seam, latency, and metrics only — never personal data."""
        data: dict[str, Any] = {
            "seam": seam,
            "target": target,
            "latency_ms": round(latency_ms, 1),
            "verdict": verdict,
            "cost_eur": round(cost_eur, 6),
        }
        if confidence is not None:
            data["confidence"] = round(confidence, 3)
        model = getattr(self.jev, "model_seen", "")
        if isinstance(model, str) and model:
            data["model"] = model               # the version that answered, so a threshold's calibration can be traced
        msg = f"[System One] {seam} on {target}: {verdict} ({latency_ms:.0f}ms)"
        self.emit("system_one.decision", msg, **data)


    # ── provenance ───────────────────────────────────────────────────────────
    # Every search the run issued, every result it got back, every page it fetched: rows in the store's ``sources``
    # table, beside the ledger — which carries only the aggregate ``fetch`` and ``search`` events, counts and lanes,
    # never an address or a query (identity/12 R6). Recording never raises: provenance must not cost a run.

    def record_source(self, kind: str, *, lane: str = "", engine: str = "", tier: str = "", query: str = "",
                      url: str = "", title: str = "", snippet: str = "", outcome: str = "",
                      bytes: int = 0,  # noqa: A002 — the column's name
                      meta: dict[str, Any] | None = None) -> int | None:
        """One provenance row; its seq, or None when it was not stored. The lane is the caller's, else the study's
        (``lane()``), else the kind's default. Every row recorded under ``person_scope`` says so (``meta.redacted``),
        and a query or a result keeps its address only (Ruling 33). In a visitor's scout (Rulings 47, 61, 62) a
        title, snippet or query that names someone is blank, and an address whose path carries a name keeps its
        host. A row whose address reads as one person's own site (``karin-lindqvist.se``: its address alone would name
        her) is kept only once the run has cleared that domain (``clear_domain``); until then a page waits for the
        decision, and any other row is not kept — a result is filed under the search above it and cannot wait. A
        refused or failed write is counted in ``sources_dropped`` and logged by type. Inside :func:`keeping`, a result
        the study does not read is not recorded at all."""
        try:
            keep = source_keep.get()
            if keep is not None and kind == "hit" and not keep(url, title):
                return None
            meta = dict(meta or {})
            role = source_role.get()
            if role:
                meta.setdefault("role", role)
            if person_scope.get():
                query = title = snippet = ""
                meta["redacted"] = True
            row = {"lane": lane or source_lane.get() or _DEFAULT_LANE.get(kind, ""), "engine": engine, "tier": tier,
                   "query": query, "url": url, "title": title, "snippet": snippet, "outcome": outcome,
                   "bytes": bytes, "meta": meta}
            if self.s.visitor and url and not self._may_show(url):
                self.sources_withheld += 1
                if kind == "fetch":
                    self._held.setdefault(isolated_site(url), []).append(row)
                return None
            return self._write(kind, row)
        except Exception as exc:
            self.sources_dropped += 1
            self._dropped(exc)
            return None

    def _may_show(self, url: str) -> bool:
        """Whether a visitor's scout may record an address: not on a site that reads as one person's own, unless the
        run cleared it (Ruling 61)."""
        domain = isolated_site(url)       # a person's own page on a hosting platform is theirs, not the platform's
        return domain in self.cleared_domains or not namesafe.looks_personal("", domain)

    def _write(self, kind: str, row: dict[str, Any]) -> int:
        """The row as stored. A visitor's scout takes the names out first — from its words, and from its addresses:
        cut to the host when the path carries a name (``/erik-berg-utsedd-till-ny-cfo``), a redirect's end left out
        when it lands on a person's own site. Done at write time, so a page that waited is filtered with every name
        the run has learnt by then."""
        if self.s.visitor:
            final = str(row["meta"].get("final_url") or "")
            meta = {k: v for k, v in row["meta"].items() if k != "final_url"}
            if final and self._may_show(final):
                meta["final_url"] = namesafe.safe_url(final, self.known_names)
            row = {**row, "meta": meta, "url": namesafe.safe_url(row["url"], self.known_names) if row["url"] else "",
                   **{key: namesafe.safe_text(row[key], known=self.known_names) for key in ("query", "title", "snippet")}}
        return self.store.add_source(self.run_id, kind, **row)

    def clear_domain(self, domain: str) -> None:
        """Ruling 61, in the record: ``domain`` (a company's domain or an address on it) belongs to a company or to
        the visitor, so a visitor's scout records its rows although it reads as one person's own — the visitor's own
        website, a candidate shown a company by a register or its own pages. The pages fetched there while the check
        ran are written and counted now, so a lead the results show has its evidence in the explorer and in the
        live totals. A candidate left out is never cleared: its pages are never written."""
        domain = isolated_site(domain)
        self.cleared_domains.add(domain)
        for row in self._held.pop(domain, []):
            self.sources_withheld -= 1
            try:
                self._write("fetch", row)
            except Exception as exc:
                self.sources_dropped += 1
                self._dropped(exc)
            else:
                self._count_fetch(row["lane"], row["outcome"], row["meta"])

    def _dropped(self, exc: Exception) -> None:
        """The first drop of each kind is logged — by type, never by message: a message can quote the row — and the
        rest are only counted, so a store that fails for the whole run costs one line, not thousands."""
        name = type(exc).__name__
        if name in self._drops_logged:
            return
        self._drops_logged.add(name)
        if isinstance(exc, (sqlite3.Error, ValueError)):
            log.warning("run %s: a provenance row was not recorded (%s); later ones are counted only", self.run_id, name)
        else:                           # not the store saying no: a defect, so where it happened is worth the lines
            log.error("run %s: recording a provenance row failed with %s\n%s", self.run_id, name, failure_frames(exc))

    def record_fetch(self, report: dict[str, Any]) -> None:
        """The gateway's ``on_fetch`` sink: the page's row, and its outcome added to the run's CUMULATIVE per-lane totals
        that the aggregate ``fetch`` event carries. Only a row the store holds is counted, so the live totals and
        ``/sources`` agree: not one a visitor may not see (yet), nor one the store refused (a lane outside its
        vocabulary)."""
        try:
            lane_name = source_lane.get() or _DEFAULT_LANE["fetch"]
            url, final = str(report.get("url") or ""), str(report.get("final_url") or "")
            meta = dict(report.get("meta") or {}) | ({"final_url": final} if final and final != url else {})
            outcome = str(report.get("outcome") or "")
            if self.record_source("fetch", lane=lane_name, url=url, outcome=outcome, tier=str(report.get("tier") or ""),
                                  bytes=int(report.get("bytes") or 0), meta=meta) is not None:
                self._count_fetch(lane_name, outcome, meta)
        except Exception as exc:
            self._dropped(exc)

    def _count_fetch(self, lane_name: str, outcome: str, meta: dict[str, Any]) -> None:
        """A stored page row into the totals. A repeated verdict and a browser attempt the gateway set aside are rows of
        their own but no new outcome of a page, so they are not counted."""
        if meta.get("repeat") or meta.get("dom_bomb"):
            return
        totals = self._fetch_totals.setdefault(lane_name, dict.fromkeys(FETCH_BUCKETS, 0))
        totals[_BUCKET_OF.get(outcome, "failed")] += 1
        self._aggregate_later()

    def search_name(self) -> str:
        """The free search backend's own name, for the rows and events that say who was asked."""
        web = self.sources.web if self.sources is not None else None
        return str(getattr(getattr(web, "backend", None), "name", "") or "searxng")

    def record_keyed_search(self, provider: str, query: str, results: list[WebResult], seam: str) -> None:
        """One query put to a keyed search provider (``searchapis``): its ``query`` row, the ADDRESS of each result and
        one ``search`` event, all under the provider's own name and the paid tier. Titles and snippets are not kept: a
        provider's terms may not allow its results to be stored."""
        try:
            lane_name = source_lane.get() or _DEFAULT_LANE["query"]
            asked = self.record_source("query", lane=lane_name, engine=provider, tier="paid", query=query,
                                       meta={"seam": seam})
            stored = sum(self.record_source("hit", lane=lane_name, engine=provider, tier="paid", url=result.url)
                         is not None for result in results)
            if asked is not None:
                self._said_search(lane_name, provider, "paid", stored)
        except Exception as exc:
            self._dropped(exc)

    def record_free_search(self, query: str, results: list[WebResult], person_scoped: bool,
                           meta: dict[str, Any]) -> None:
        """``RunSearch.on_search``: an answered query is a ``query`` row and a ``hit`` per result, and one aggregate
        ``search`` event counting the results stored; a query the run's cap refused is a ``query`` row with outcome
        "capped" (and the ``seam`` that asked) and nothing else. The cap is the run's, so no capped row is recorded
        under the lane or role of the study whose search met it — that is whichever task happened to be in flight,
        and the row would land in a different lane from one run to the next (review B3-2 m-2, B4 I-1): it is always
        the web search's, as the callers' own rows of what they did not ask are (REVISION 6). A refused query about
        a person keeps its scope; the cap's own marker (no query: the allowance ran out here) takes no one's."""
        try:
            capped = bool(meta.get("capped"))
            with ExitStack() as scope:
                if capped:
                    scope.enter_context(_the_runs_own() if not query else lane(_DEFAULT_LANE["query"]))
                if person_scoped:
                    scope.enter_context(person_scope_on())
                lane_name = source_lane.get() or _DEFAULT_LANE["query"]
                backend = self.search_name()
                asked = self.record_source("query", lane=lane_name, engine=backend, tier="free", query=query,
                                           outcome="capped" if capped else "",
                                           meta={k: v for k, v in meta.items() if k != "capped"})
                if capped:
                    return
                stored = sum(self.record_source("hit", lane=lane_name, engine="+".join(result.engines) or backend,
                                                tier="free", url=result.url, title=result.title, snippet=result.snippet,
                                                meta={"published": result.published} if result.published else None)
                             is not None for result in results)
            if asked is not None:       # the live count says what /sources holds: nothing for a search it refused
                self._said_search(lane_name, backend, "free", stored)
        except Exception as exc:
            self._dropped(exc)

    def record_paid_search(self, hits: list[SearchHit], meta: dict[str, Any]) -> None:
        """The model object's ``provenance_sink``: the queries the provider reports it ran ("" when it reported none),
        every address it touched with whether the answer cited it and whether it opened it, and one aggregate
        ``search`` event counting the addresses stored. Stored and said as ``provider_search`` (Ruling 22); ``seam``
        says which stage asked."""
        try:
            lane_name = source_lane.get() or _DEFAULT_LANE["query"]
            seam = str(meta.get("seam") or "")
            asked = [self.record_source("query", lane=lane_name, engine=PROVIDER_SEARCH, tier="paid", query=str(query),
                                        meta={"seam": seam} if seam else None)
                     for query in meta.get("queries") or [""]]
            stored = sum(self.record_source("hit", lane=lane_name, engine=PROVIDER_SEARCH, tier="paid", url=hit.url,
                                            title=hit.title,
                                            meta={"cited": hit.cited} | ({"opened": True} if hit.opened else {}))
                         is not None for hit in hits)
            if any(seq is not None for seq in asked):
                self._said_search(lane_name, PROVIDER_SEARCH, "paid", stored)
        except Exception as exc:
            self._dropped(exc)

    def flush_sources(self) -> None:
        """The run's last word on its sources: the fetch totals as they stand now — said BEFORE the run's ``done`` or
        ``error`` event, so the totals a client last read are exact — and no aggregate event after it. Rows a late
        task still records are kept; they are simply not announced. Pages still waiting for Ruling 61's decision
        belong to candidates it left out: they go now, never written. Then how many lines of what it read no model was
        shown (:meth:`_say_withheld`)."""
        if self._sources_said:
            return
        if self._fetch_timer is not None:
            self._fetch_timer.cancel()
            self._fetch_timer = None
        self._aggregate_now()
        self._held.clear()
        self._say_withheld()
        self._sources_said = True

    def _say_withheld(self) -> None:
        """Task U1's one notice — safe, not silent: the lines of pages, results and quotes the run did not show a model
        because they read as an instruction to it. One ``info`` event per run at most, never a ``warn`` (a page's words
        are not the run's fault), a count and never the text; nothing when there were none."""
        n = self.untrusted.withheld
        if n:
            said = ("1 line from pages was ignored because it looked like an instruction" if n == 1
                    else f"{n} lines from pages were ignored because they looked like instructions")
            self.say_quietly("info", said, withheld_instructions=n)

    def _aggregate_later(self) -> None:
        """Coalesce: the first unannounced fetch arms a one-second timer on the run's loop, and every fetch until it
        fires rides on the same event. Recorded outside a loop (a unit test), the totals wait for ``flush_sources``."""
        self._fetch_pending = True
        if self._sources_said:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        if self._fetch_timer is None or self._fetch_timer_loop is not loop:
            self._fetch_timer, self._fetch_timer_loop = loop.call_later(_AGGREGATE_EVERY_S, self._aggregate_now), loop

    def _aggregate_now(self) -> None:
        self._fetch_timer = None
        if self._sources_said or not self._fetch_pending:
            return
        self._fetch_pending = False
        lanes = {name: dict(totals) for name, totals in self._fetch_totals.items()}
        self.say_quietly("fetch", _fetch_sentence(lanes), lanes=lanes)

    def _said_search(self, lane_name: str, engine: str, tier: str, n_hits: int) -> None:
        if self._sources_said:
            return
        which = "The model's web search" if tier == "paid" else "The free web search"
        self.say_quietly("search", f"{which} answered with {n_hits} result{'' if n_hits == 1 else 's'}.",
                         lane=lane_name, engine=engine, tier=tier, n_hits=n_hits)

    def say_quietly(self, kind: str, message: str, **data: Any) -> None:
        """A provenance event — an aggregate, a study's, a count of what the cap left unasked — that must not cost the
        run when the ledger cannot be written: the one place that decides how such a failure is logged."""
        try:
            self.emit(kind, message, **data)
        except Exception as exc:
            self._dropped(exc)

    @property
    def elapsed(self) -> float:
        return time.monotonic() - self.started

    @property
    def out_of_time(self) -> bool:
        return self.elapsed > self.max_minutes * 60

    @property
    def time_left(self) -> float:
        """Seconds of the run's wall clock still unspent, never below zero."""
        return max(0.0, self.max_minutes * 60 - self.elapsed)


# ── site.map ─────────────────────────────────────────────────────────────────
# URL-path and anchor-text vocabulary per page kind. English first, then the
# Nordic languages (the wedge), then the larger European ones.

PAGE_KINDS: dict[str, list[str]] = {
    "team": [
        "team", "people", "leadership", "management", "our-team", "staff", "who-we-are", "board",
        "ledning", "ledningsgrupp", "medarbetare", "personal", "vi-ar", "styrelse", "kontaktpersoner",
        "ansatte", "ledelse", "medarbejdere", "tiimi", "henkilosto", "johto", "yhteyshenkilot",
        "ueber-uns/team", "mitarbeiter", "ansprechpartner", "equipe", "equipo", "medewerkers",
    ],
    "about": [
        "about", "about-us", "company", "who-we-are", "our-story", "om-oss", "om", "foretaget",
        "företaget", "om-os", "virksomheden", "meista", "yritys", "ueber-uns", "uber-uns",
        "unternehmen", "a-propos", "qui-sommes-nous", "sobre", "quienes-somos", "over-ons",
    ],
    "contact": ["contact", "contact-us", "kontakt", "kontakta", "kontakta-oss", "yhteystiedot",
                "ota-yhteytta", "contacto", "contactez"],
    "product": ["product", "products", "platform", "solution", "solutions", "services", "features",
                "how-it-works", "produkt", "produkter", "tjanster", "tjänster", "losningar",
                "lösningar", "plattform", "tuotteet", "palvelut", "ratkaisut", "leistungen", "loesungen"],
    "customers": ["customers", "clients", "case", "cases", "case-studies", "stories", "references",
                  "testimonials", "kunder", "kundcase", "referenser", "kundreferenser", "asiakkaat",
                  "referenssit", "kunden", "referenzen", "klanten"],
    "pricing": ["pricing", "price", "prices", "plans", "priser", "pris", "hinnasto", "preise"],
    # who the seller serves, by sector: the page an ICP is read from when there are no case studies. Not fetched for a
    # candidate (its readers ask for team/contact/about/product/customers by name) — the seller's crawl and the spider only
    "industries": ["industries", "industry", "sectors", "markets", "verticals", "who-we-serve", "who-we-help",
                   "use-cases", "usecases", "use-case", "branscher", "bransch", "vem-vi-hjalper", "vilka-vi-hjalper",
                   "anvandningsomraden", "branchen", "branche", "einsatzbereiche", "brancher", "bransjer", "bransje",
                   "toimialat", "toimiala", "secteurs", "secteur", "industrias", "sectores", "sectoren", "branches"],
    "partners": ["partners", "partner", "integrations", "integration", "ecosystem", "marketplace", "integrationer",
                 "samarbetspartners", "partnere", "kumppanit", "integraatiot", "partenaires", "integraciones",
                 "partnerschaft", "partnerpaket"],
    "careers": ["careers", "career", "jobs", "join", "join-us", "work-with-us", "vacancies", "open-positions",
                "karriar", "karriär", "jobb", "jobba-hos-oss", "lediga-tjanster", "lediga-jobb",
                "karriere", "stillinger", "ura", "tyopaikat", "avoimet-tyopaikat", "stellen"],
    "news": ["news", "press", "newsroom", "media", "blog", "insights", "nyheter", "pressrum", "press-room",
             "pressmeddelanden", "aktuellt", "uutiset", "ajankohtaista", "presse", "aktuelles", "nieuws"],
}

_SKIP_EXT = re.compile(r"\.(pdf|jpe?g|png|gif|svg|webp|zip|docx?|xlsx?|pptx?|mp4|mp3|ics|xml|json)(\?|$)", re.I)
_PAGE_EXT = re.compile(r"\.(?:html?|php|aspx?|jsp)$")        # how a page is served, not what it is called
_ALL_PAGE_WORDS = frozenset(word for words in PAGE_KINDS.values() for word in words)
_PLAIN_ANCHOR = str.maketrans("åäö", "aao")
# words that END many a phrase about something else: "Läs mer om", "social media", "asset management", "job board"
_NOT_AS_AN_ENDING = frozenset({"om", "ura", "pris", "price", "join", "board", "media", "company", "management",
                               "leadership", "sobre", "stellen", "stories"})


def segment_matches(segment: str, word: str) -> bool:
    """Is ``word`` what a lower-cased path segment names: the segment without its file extension, ``_`` read as
    ``-``, is the word, or starts or ends with it as a whole part ("team.aspx", "medarbetare_sv")."""
    name = _PAGE_EXT.sub("", segment).replace("_", "-")
    return name == word or name.startswith(word + "-") or name.endswith("-" + word)


def _anchor_matches(anchor: str, words: list[str]) -> bool:
    """Does a link's words name a page of a kind: they are one of ``words``, start with one, or — in a short label
    that is not itself a known word — end with one ("Vårt team", "Our people")."""
    plain = anchor.translate(_PLAIN_ANCHOR)                 # "lediga-tjänster" is listed as "lediga-tjanster"
    if plain in words or any(anchor == w or anchor.startswith(w + "-") for w in words):
        return True
    if anchor.count("-") > 3 or plain in _ALL_PAGE_WORDS:
        return False                                        # a whole known word is that, not what it ends with
    return any(len(w) >= 4 and w not in _NOT_AS_AN_ENDING and anchor.endswith("-" + w) for w in words)


def classify_urls(urls: list[str], home_domain: str) -> dict[str, list[str]]:
    """The same vocabulary as :func:`site_map`, for URLs that arrive without a page around them —
    a sitemap's ``<loc>`` list. Shortest path first."""
    found: dict[str, list[tuple[int, str]]] = {}
    for url in urls:
        if not on_company_site(url, home_domain) or _SKIP_EXT.search(url):
            continue
        path = urlparse(url).path.lower().strip("/")
        segments = [seg for seg in path.split("/") if seg]
        for kind, words in PAGE_KINDS.items():
            if any(segment_matches(seg, w) for seg in segments for w in words):
                found.setdefault(kind, []).append((len(segments) * 10 + len(path), url))
    return {kind: [u for _d, u in sorted(set(items))][:4] for kind, items in found.items()}


def site_map(page: Page) -> dict[str, list[str]]:
    """Find the pages that matter from one fetched page's links. Same site only (a hosting platform's other customers
    are other sites); shortest path first, because ``/team`` beats ``/blog/2021/our-team-grew``."""
    home_domain = isolated_site(page.url)
    found: dict[str, list[tuple[int, str]]] = {kind: [] for kind in PAGE_KINDS}
    for link in page.links:
        if not on_company_site(link.url, home_domain) or _SKIP_EXT.search(link.url):
            continue
        parsed = urlparse(link.url)
        path = parsed.path.lower().strip("/")
        if not path:
            continue
        segments = [seg for seg in path.split("/") if seg]
        anchor = re.sub(r"[^a-z0-9åäöæøüéèß]+", "-", link.text.lower()).strip("-")
        for kind, words in PAGE_KINDS.items():
            hit = any(segment_matches(seg, w) for seg in segments for w in words)
            hit = hit or _anchor_matches(anchor, words)
            if hit:
                depth = len(segments) * 10 + len(path)
                found[kind].append((depth, link.url))
    out: dict[str, list[str]] = {}
    for kind, items in found.items():
        seen: set[str] = set()
        ranked: list[str] = []
        for _depth, url in sorted(items):
            if url not in seen:
                seen.add(url)
                ranked.append(url)
        out[kind] = ranked
    return out
