"""The fetch gateway — the only network path to the public web (``identity/12`` §6.2).

Every URL this engine touches arrives from somewhere untrusted: the seller typed
it, a search tool returned it, or a fetched page linked to it. So one component
owns egress and enforces, for every hop of every redirect:

* **SSRF rules** — http(s) only, default ports only, no IP literals, and the
  hostname must resolve exclusively to public addresses (no loopback, private,
  link-local or metadata ranges).
* **A deny-list** — social/profile hosts are never fetched. People are found from
  public evidence; profiles are not scraped (``01``, ``13`` §4).
* **robots.txt**, per-domain politeness, a global concurrency cap, size and time
  caps. A site is waited for before a slot is taken, ``Retry-After`` is kept, and a
  host that says it is too busy is asked more slowly (:mod:`phiuto.politeness`).

The fetching itself is Scrapling's (:mod:`phiuto.scraping`) — an escalation ladder that the
policy above always runs *in front of*: honest HTTP → JavaScript rendering when a page is an
empty shell → and, only if the seller has switched evasion on, the stealth tiers. With
evasion off, a bot wall is reported as ``blocked``, not climbed.

Egress is pinned, not only checked. The checks above are made on the NAME, and a hostile DNS server can answer
differently when the name is looked up again to connect. So every live connection this engine makes to an address
somebody else chose — the curl tier, Chromium and the robots.txt read — goes through the run's egress proxy
(:mod:`phiuto.egress`): it resolves the name once (:mod:`phiuto.resolve`), requires every answer to be public and
connects to exactly that answer, so a name that changes its mind is refused (``gateway_refused``).
What is not covered, stated rather than hidden: the fixed API hosts of :mod:`phiuto.apiclient` and the register
download (destinations that are configuration, not input), and — local mode only, and logged — the evasive tiers
behind a proxy rotator, where Scrapling allows no second proxy. ``docs/security/SECURITY-OVERVIEW.md`` §4 is the
buyer-facing statement of the same.
"""

from __future__ import annotations

import asyncio
import contextlib
import contextvars
import ipaddress
import logging
import re
import sys
import socket
import time
import unicodedata
import urllib.robotparser
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, AsyncIterator, Callable
from urllib.parse import urljoin, urlparse

import httpx

from . import politeness
from .config import Settings
from .htmltext import MIN_READABLE_CHARS, Link, Page, decode_page, extract
from .resolve import Resolver
from .scraping import (
    EgressUnavailable, Fetched, Scraper, ScrapingUnavailable, SiteUnreachable, connect_refused, is_public_address,
    is_public_network_target, looks_blocked, read_headers,
)
from .store import Store

# ``normalise_url`` and ``registrable_domain`` moved to phiuto.urls (2026-09-29); ``gateway.normalise_url`` stays importable
# until 2026-10-13, for code another session is still editing
from .urls import (  # noqa: F401
    ascii_host, is_legal_page, isolated_site, normalise_url, on_company_site, page_key, registrable_domain,
)

log = logging.getLogger("phiuto.gateway")

# reddit.com joined 2026-09-30 (B5, founder decision 2026-09-28): its robots.txt is "User-agent: * / Disallow: /", which
# robots handling already obeys; listing it too means no study, redirect or search result can ever reach a Reddit page
# through this gateway. Reddit is read through its official API or as search results only (phiuto.reddit).
DENY_HOSTS = {
    "linkedin.com", "facebook.com", "instagram.com", "x.com", "twitter.com",
    "tiktok.com", "threads.net", "snapchat.com", "pinterest.com", "reddit.com",
}
_ALLOWED_PORTS = {None, 80, 443}
_ROBOTS_MAX_BYTES = 512 * 1024
_ROBOTS_MAX_REDIRECTS = 5      # RFC 9309 §2.3.1.2: "at least five consecutive redirects"
_MAX_CRAWL_DELAY_S = 10.0     # the longest ``Crawl-delay`` honoured: a host names its own number, and the queue below bounds the rest
_ROBOTS_MAX_SITEMAPS = 5       # ``Sitemap:`` lines :meth:`Gateway.robots_sitemaps` hands on: a host chooses how many it prints
_REDIRECT_STATUSES = {301, 302, 303, 307, 308}
# Why robots.txt, the first thing asked of any site, was not read. Two of them say that the site is not at this address:
# a closed port or a certificate for another name, and an https address that only leads to http. A connection that was
# made and then broke off does not: somebody is there (a bot filter that hangs up looks like this)
_NO_NAME, _NO_CONNECTION, _BROKE_OFF = ("its name did not resolve", "no connection could be made", "the connection failed")
_LEAVES_HTTPS = "it redirects to an address without https"
_NOT_REACHED = frozenset({_NO_CONNECTION, _LEAVES_HTTPS})
# What the gateway reads as a page. RSS and Atom are XML a reader may parse (the newsroom study reads a company's feed); they were
# refused as ``not_html`` until 2026-09-30, which is why the newsroom fell back to the linked press page.
_WAYS_IN = 2                   # pages read behind a front page that says nothing
_HTML_TYPES = ("text/html", "application/xhtml+xml", "text/plain", "application/xml", "text/xml", "application/rss+xml",
               "application/atom+xml")
# The provenance record's fetch outcomes are the ones the live view and the explorer name (frontend FetchOutcome):
# an HTTP error is an "error" there, with its status in the row's meta.
_REPORTED_OUTCOME = {"http_error": "error"}
_DOCUMENT_TYPES = ("", "text/html", "application/xhtml+xml")    # the only answers a browser can make anything more of
_VALIDATOR = re.compile(r"[ -~]{1,200}\Z")       # an ETag or a date we will store and send back: printable, and short
_RUN_CACHE_BYTES = 64 * 1024 * 1024              # pages one run holds in memory, parsed; older ones come from the store
_LINK_BYTES = 96            # a parsed ``Link`` without its two strings, as CPython 3.13 holds it (``getsizeof`` says 48)


def _validator(value: str) -> str:
    return value if _VALIDATOR.match(value or "") else ""


def _conditions(row: dict[str, Any]) -> dict[str, str]:
    """The conditional-request headers (RFC 9110 §13) for a page we already hold; {} when its server gave no validator."""
    asks = {"If-None-Match": _validator(row.get("etag", "")), "If-Modified-Since": _validator(row.get("last_modified", ""))}
    return {name: value for name, value in asks.items() if value}


def _exceeds_utf8(text: str, limit: int) -> bool:
    """Is ``text`` longer than ``limit`` UTF-8 bytes? Asked without ``len(text.encode())``, which
    materialises a second, larger copy of a page that is already megabytes — precisely the
    allocation the size cap exists to avoid. UTF-8 never spends less than one byte per character,
    so the cheap comparison settles the big ones, and the rest are measured a slice at a time."""
    if len(text) > limit:
        return True
    total = 0
    for start in range(0, len(text), 65536):
        total += len(text[start:start + 65536].encode("utf-8", "ignore"))
        if total > limit:
            return True
    return False


def oversized(html: str, settings: Settings) -> str:
    """Why a body is too large to read — more bytes than ``fetch_max_bytes``, or more tags than ``max_html_tags`` — or
    "" when it is not. Asked BEFORE anything parses the body: the parser's cost grows with the tags, a megabyte of
    ``<div>`` is 200,000 of them, and the page's author chose that number (REVISION 5). Counting ``<`` is one pass in
    C, and it over-counts — a ``<`` in text or script — which only ever errs toward not reading."""
    if _exceeds_utf8(html, settings.fetch_max_bytes):
        return f">{settings.fetch_max_bytes} bytes"
    if html.count("<") > settings.max_html_tags:
        return f"more than {settings.max_html_tags} tags"
    return ""


@dataclass
class FetchResult:
    url: str
    final_url: str = ""
    status: int = 0
    outcome: str = "ok"   # ok | blocked | http_error | timeout | robots_refused | gateway_refused | too_large | not_html | error
    tier: str = "http"    # http | render | stealth_http | stealth — which Scrapling engine produced this; "" for none
    #                      (refused, or failed before any answer)
    detail: str = ""
    content_type: str = ""
    html: str = ""
    fetched_at: str = ""
    from_cache: bool = False
    _page: Page | None = field(default=None, repr=False)
    # Not this time, and no statement about the site: busy, asked to wait, or its rules could not be read just now
    transient: bool = False
    # Nobody answered at this address: its name does not exist, no connection could be made, or it only leads to another
    # address of the same site where that is so, or out of https. Never after an answer, cut short or not: whoever gave it
    # settles the matter. The site may still be at its other address (:func:`front_page`)
    unreached: bool = False
    ai_use: str = ""      # "" | "refused" — the site's published word that this page is not to be fed to an AI system
    etag: str = ""        # the validators this answer can be asked about again with (honest HTTP tier only)
    last_modified: str = ""
    revalidated: bool = False     # the body is the copy we held: the server answered 304 Not Modified
    _held: int = field(default=0, repr=False, compare=False)        # see :meth:`held_bytes`

    @property
    def ok(self) -> bool:
        return self.outcome == "ok" and bool(self.html)

    @property
    def page(self) -> Page:
        if self._page is None:
            self._page = extract(self.html, self.final_url or self.url)
        return self._page

    def held_bytes(self) -> int:
        """About what remembering this answer costs: the body and what was parsed from it, which stays on this object
        and is often several times the body. Worked out once, so what is taken off a count is what was put on."""
        if not self._held:
            size = sys.getsizeof(self.html)
            for value in vars(self._page).values() if self._page is not None else ():
                size += sys.getsizeof(value)
                if isinstance(value, list):
                    size += sum(_LINK_BYTES + sys.getsizeof(item.url) + sys.getsizeof(item.text)
                                if isinstance(item, Link) else sys.getsizeof(item) for item in value)
            self._held = size
        return self._held


async def parse_off_loop(result: FetchResult) -> FetchResult:
    """``result``, its page already parsed — in a worker thread. The parser is pure Python and pays per tag: on the
    event loop one heavy page stalls every run, every event stream and the health check with it (REVISION 5). The
    gateway hands back every readable page parsed this way, so the stages reading ``.page`` never parse on the loop."""
    if result.ok and result._page is None:
        result._page = await asyncio.to_thread(extract, result.html, result.final_url or result.url)
    return result


def _other_doors(url: str) -> list[str]:
    """The other addresses the site at ``url`` may answer on, as a browser and its user would try them: https before
    http, and with or without ``www.`` for a site under a name of its own (a subdomain or a hosting platform's customer
    has one host). None for an address with a port, which names one server."""
    parsed = urlparse(normalise_url(url))
    host = parsed.hostname or ""
    if parsed.scheme not in ("http", "https") or not host or parsed.port is not None:
        return []
    bare = host.removeprefix("www.")
    own = ascii_host(registrable_domain(bare)) == ascii_host(bare)
    hosts = [host, bare if host != bare else f"www.{bare}"] if own else [host]
    return [parsed._replace(scheme=scheme, netloc=name).geturl()
            for scheme in ("https", "http") for name in hosts if (scheme, name) != (parsed.scheme, host)]


def _within_site(trail: list[str]) -> bool:
    """Has a walk along ``trail`` stayed on the site it set out for? "It moved to https" with nobody there is no answer; "it
    moved to another site" is one, wherever that leads. An empty trail is a walk that was answered."""
    return bool(trail) and isolated_site(trail[-1]) == isolated_site(trail[0])


def _no_such_name(host: str) -> str:
    return f"the domain {host} does not exist (DNS)"


async def front_page(gw: Any, url: str) -> FetchResult:
    """A company's front page: what answers for ``url`` (:func:`_answering`), or, when that is a splash, a choice of
    language or a page that only sends its reader on, the first page behind it that says something."""
    page = await _answering(gw, url)
    for door in _ways_in(page):
        behind = await gw.fetch(door)
        if behind.ok and len(behind.page.text) >= MIN_READABLE_CHARS:
            return behind
    return page


def _ways_in(page: FetchResult) -> list[str]:
    """The first pages of its own that a page with nothing to read links to, its legal notices aside: those say nothing of
    what the company does, and would stand as its front page."""
    if not page.ok or len(page.page.text) >= MIN_READABLE_CHARS:
        return []
    site = isolated_site(page.final_url)
    seen = {page_key(page.final_url)}
    return [link.url for link in page.page.links if on_company_site(link.url, site)
            and not is_legal_page(link.url, link.text)
            and not (page_key(link.url) in seen or seen.add(page_key(link.url)))][:_WAYS_IN]


async def _answering(gw: Any, url: str) -> FetchResult:
    """The page at ``url``, or, when no server answers there, at the site's other address. A register, a map
    or a person writes "acme.se" for a site that is only at "www.acme.se", or that has no https; both are common among
    small firms and neither is "no website". The first server that answers settles it, whatever it says: a refusal at
    one address is never gone around at another. When none answers, the result is the one for ``url``."""
    first = await gw.fetch(url)
    said = {first.detail}
    for door in _other_doors(url) if first.unreached else ():
        if _no_such_name(urlparse(door).hostname or "") in said:
            continue                                    # the same name under the other scheme does not exist either
        page = await gw.fetch(door, again=True)
        if not page.unreached:
            return page
        said.add(page.detail)
    return first


# When the next request to a registrable domain may go, for the whole process (see ``Gateway._politeness``).
_DOMAIN_NEXT_SLOT: dict[str, float] = {}
# The detail of a fetch refused because its domain's queue is full: the site is BUSY, not forbidden — so it is not counted or
# reported as a refusal by rule, and not remembered for the rest of the run (a later stage may ask again once it drains).
_QUEUE_FULL = "this site is already queued behind other fetches; not adding to its backlog"
_ASKED_TO_WAIT = "this site asked us to wait before asking again"       # a Retry-After longer than a fetch sits out
_BUSY = frozenset({_QUEUE_FULL, _ASKED_TO_WAIT})
# When a request was last SENT to a domain: turns are reserved before a fetch slot is free, so they are checked again.
_DOMAIN_LAST_SENT: dict[str, float] = {}
# Sites that asked to be left alone (a long ``Retry-After``): site -> not before, monotonic. For the whole process, so the
# next run waits too, whoever it is for; only the site and the time are kept, and a time that has passed is dropped.
_SITE_REST: dict[str, float] = {}
_now = time.monotonic


def _is_busy(result: "FetchResult") -> bool:
    return result.outcome == "gateway_refused" and result.detail in _BUSY


_MAX_POLITE_WAIT_S = 30.0       # the longest one fetch queues behind others on a domain; past it the backlog stops growing
_DOMAIN_SLOTS_MAX = 5000
# The running fetch's deadline, so that waiting for a turn can stand outside it
_DEADLINE: contextvars.ContextVar[asyncio.Timeout | None] = contextvars.ContextVar("phiuto_fetch_deadline", default=None)


@contextlib.asynccontextmanager
async def _off_the_clock() -> AsyncIterator[None]:
    """Waiting for our turn is not time the site took: the fetch's deadline stands still meanwhile."""
    deadline = _DEADLINE.get()
    due = None if deadline is None or deadline.expired() else deadline.when()
    if deadline is None or due is None:
        yield
        return
    loop = asyncio.get_running_loop()
    left = due - loop.time()
    deadline.reschedule(None)
    try:
        yield
    finally:
        deadline.reschedule(loop.time() + left)

class GatewayRefused(Exception):
    """A policy decision: this URL is one the gateway will not fetch."""


class DoesNotResolve(Exception):
    """Not a refusal — the domain simply does not exist. Reported as such, so the rejected set
    never reads as if Phiuto chose not to look."""


class LookupGaveOut(DoesNotResolve):
    """The resolver could not answer this time (``EAI_AGAIN``): nothing is known about the name, so nothing is said
    about the company."""


def check_url_shape(url: str) -> None:
    """The half of the fetch policy that needs no network: scheme, host, port, credentials, the
    deny-list, IP literals and internal names. Sign-up runs it on the website a client types, so a
    private address is refused at the form and not ten seconds later inside their first run.
    ``Gateway._check_url`` runs it first and then resolves the host."""
    try:
        parsed = urlparse(url)
    except ValueError as exc:                # "http://[::1", "http://[::1]./": not a URL, and not a 500 at the sign-up form
        raise GatewayRefused("not a valid address") from exc
    if parsed.scheme not in {"http", "https"}:
        raise GatewayRefused(f"scheme not allowed: {parsed.scheme or '(none)'}")
    # "localhost." and "10.0.0.1." are those hosts: a trailing dot is a root label, and the checks below compare the name.
    # Compared as the resolver and the HTTP client will read it: "linkedin．com" (a fullwidth or ideographic dot) is
    # linkedin.com to the IDNA codec both use, so a deny-list that read it as typed was one character away from useless
    host = ascii_host(parsed.hostname or "")
    if not host:
        raise GatewayRefused("no host")
    # a control character (a NUL, a tab, a line break) is no part of a host name; some resolvers and clients cut the name there
    if any(ord(c) <= 32 or ord(c) == 127 for c in host):
        raise GatewayRefused("not a valid address")
    # only a TRAILING dot is the root label: ascii_host strips leading dots too, and ".internal" read as "internal" is a
    # single-label name a resolver completes with its search domains — malformed, not a host to judge
    if unicodedata.normalize("NFKC", parsed.hostname or "").replace("。", ".").startswith("."):
        raise GatewayRefused("not a valid address")
    if not host.isascii():
        # Python's codec is IDNA2003, which cannot encode some names IDNA2008 allows (a right-to-left label ending in
        # a digit: "موقع1.com"); the HTTP client encodes with IDNA2008, so such a name is judged as it will send it.
        # Neither able to put it in punycode: nothing below can judge it
        try:
            host = ascii_host(httpx.URL(url).raw_host.decode("ascii"))
        except (httpx.InvalidURL, UnicodeError):
            raise GatewayRefused("not a valid address") from None
        if not host or not host.isascii():
            raise GatewayRefused("not a valid address")
    try:
        port = parsed.port
    except ValueError:                      # "http://a.se:abc/": not a number
        raise GatewayRefused("not a valid address") from None
    if port not in _ALLOWED_PORTS:
        raise GatewayRefused(f"port not allowed: {port}")
    if parsed.username or parsed.password:
        raise GatewayRefused("credentials in URL")
    if registrable_domain(host) in DENY_HOSTS:
        raise GatewayRefused(f"deny-listed host: {registrable_domain(host)}")
    try:
        ipaddress.ip_address(host.strip("[]"))
        raise GatewayRefused("IP-literal host")
    except ValueError:
        pass
    # "127.1", "0x7f.1", "0177.1", "10.1" and the fullwidth forms are addresses to inet_aton and to most clients, not names;
    # no real top-level domain is a number
    if re.fullmatch(r"(?:0x[0-9a-f]+|[0-9]+)(?:\.(?:0x[0-9a-f]+|[0-9]+)){0,3}", host):
        raise GatewayRefused("IP-literal host")
    if host == "localhost" or host.endswith((".local", ".internal", ".localhost")):
        raise GatewayRefused("internal hostname")


class Gateway:
    def __init__(self, settings: Settings, store: Store, *,
                 transport: httpx.AsyncBaseTransport | None = None,
                 trust_transport: bool = False, scraper: Scraper | None = None) -> None:
        self.s = settings
        self.store = store
        # An injected transport means the offline fixture web (or a test): those hosts exist only
        # in a MockTransport, which Scrapling's curl engine cannot see, so that one case keeps the
        # plain httpx hop. Every live fetch goes through Scrapling.
        self._dns_cache: dict[str, bool] = {}
        self.scraper: Scraper | None = scraper if scraper is not None else (
            None if transport is not None else Scraper(settings, self._network_guard))
        # one bounded lookup per name per run, shared with the scraper's proxy when there is one: what the pre-check
        # judged is what the proxy connects to
        self.resolver = self.scraper.resolver if self.scraper is not None else Resolver()
        # ``trust_transport`` is set only for the offline fixture web, whose hosts do
        # not exist in DNS. It never widens what a live run may reach.
        self._skip_dns = trust_transport
        self._client = self._build_client(transport=transport)
        # live, robots.txt is read through the scraper's pinning proxy like every page: built on first use
        self._pinned: httpx.AsyncClient | None = None
        self._pinned_lock = asyncio.Lock()
        self._robots_unsafe: dict[str, str] = {}      # origin -> why the proxy would not connect to it
        self._sem = asyncio.Semaphore(settings.fetch_concurrency)
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self._robots_locks: dict[str, asyncio.Lock] = {}
        self._robots_unread: dict[str, tuple[str, bool]] = {}     # origin -> (why its rules were not read, transient)
        self._run_cache: dict[str, FetchResult] = {}
        self._run_cache_bytes = 0
        self._inflight: dict[str, asyncio.Future[None]] = {}      # one read of one URL at a time
        self._slow: dict[str, float] = {}      # domain -> the interval it is paced at since it said it was too busy
        # what earlier runs of this workspace learned about hosts; the offline fixture web has none to learn
        self._memory = None if trust_transport else politeness.HostMemory(store)
        self._agent = politeness.agent_token(settings.user_agent)
        # the provenance seam (plan workstream D): told once for every answer ``fetch`` gives, whatever it is — the run's
        # sources table records it. None (a test, the CLI's own fetches) records nothing.
        self.on_fetch: Callable[[dict[str, Any]], None] | None = None
        self.fetches = 0
        self.cache_hits = 0
        self.refused = 0
        self.renders = 0
        self.blocked = 0
        self.stealth_used = 0

    async def _network_guard(self, url: str) -> bool:
        return await is_public_network_target(url, self._dns_cache, self.resolver.addresses)

    def _build_client(self, *, transport: httpx.AsyncBaseTransport | None = None, proxy: str | None = None) -> httpx.AsyncClient:
        settings = self.s
        return httpx.AsyncClient(
            transport=transport,
            proxy=proxy,
            follow_redirects=False,
            # no environment proxy: where this engine's traffic goes is decided here, not by
            # whatever HTTPS_PROXY happens to be set in the shell or container it runs in
            trust_env=False,
            timeout=httpx.Timeout(settings.fetch_timeout_s, connect=8.0),
            headers={
                "User-Agent": settings.user_agent,
                "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
                "Accept-Language": "en,sv;q=0.8,*;q=0.5",
            },
            limits=httpx.Limits(max_connections=settings.fetch_concurrency * 2),
        )

    async def _robots_client(self) -> httpx.AsyncClient:
        """The client robots.txt is read with. With no scraper (the offline fixture web) that is the plain client;
        live it is one that connects through the scraper's egress proxy: this address was checked by NAME a moment
        ago, and the connection must go to an address that is checked too (a name can answer 'public' to the one and
        'internal' to the other)."""
        if self.scraper is None:
            return self._client
        async with self._pinned_lock:
            if self._pinned is None:
                self._pinned = self._build_client(proxy=await self.scraper.egress_proxy_url())
            return self._pinned

    async def aclose(self) -> None:
        if self.scraper is not None:
            self.scraper.shutdown()             # first, and without an await: see Scraper.shutdown
        try:
            await self._client.aclose()
        finally:
            try:
                if self._pinned is not None:
                    await self._pinned.aclose()
            finally:                            # one that fails must not skip the browser
                if self.scraper is not None:
                    await self.scraper.aclose()

    # ── policy ───────────────────────────────────────────────────────────────

    async def _check_url(self, url: str) -> None:
        # The pre-DNS half lives in ``check_url_shape`` (module level) so sign-up can run it on a
        # bare website with no Gateway, no event loop and no resolver. What stays here is the half
        # that genuinely needs one: an actual DNS lookup, and ``self._skip_dns`` — an instance flag
        # that exists only for the offline fixture web — so it cannot move with the rest.
        check_url_shape(url)
        host = (urlparse(url).hostname or "").lower()
        if self._skip_dns:
            return
        if self._memory is not None and self._memory.dns_dead(host):
            raise DoesNotResolve(host)
        try:
            addresses = await self.resolver.addresses(host)
        except TimeoutError:                        # a name whose DNS does not answer in time: slow, not absent
            raise
        except OSError as exc:
            if isinstance(exc, socket.gaierror) and exc.errno == getattr(socket, "EAI_AGAIN", None):
                raise LookupGaveOut(host) from exc
            if self._memory is not None and politeness.no_such_name(exc):
                self._memory.save_dns_dead(host)
            raise DoesNotResolve(host) from exc
        for literal in addresses:
            if not is_public_address(literal):      # one definition, shared with the browser route guard
                # the address stays in the log: what a visitor is told must not map our internal names
                log.info("refused %s: it resolves to %s", host[:120], literal)
                raise GatewayRefused("resolves to a non-public address")

    async def _robots_allows(self, url: str) -> bool:
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        lock = self._robots_locks.setdefault(origin, asyncio.Lock())
        async with _off_the_clock():        # another fetch may be reading these rules: that is waiting our turn
            await lock.acquire()
        try:
            if origin in self._robots_unsafe:
                raise GatewayRefused(self._robots_unsafe[origin])
            if origin in self._robots:
                rp = self._robots[origin]
            else:
                # remembered across runs only for an origin the gateway would fetch from (no other port passes it)
                memory = self._memory if parsed.port in _ALLOWED_PORTS else None
                durable, rp = memory.robots(origin) if memory is not None else (False, None)
                if not durable:
                    try:
                        rp, durable = await self._fetch_robots(origin)
                    except GatewayRefused as exc:       # the connection-time check said no: a fact about the origin
                        if str(exc) not in _BUSY:       # (a site we are waiting for is a fact about the moment)
                            self._robots_unsafe[origin] = str(exc)
                        raise
                    if durable and memory is not None:
                        memory.save_robots(origin, rp)
                # Only a durable answer is remembered. A disallow-all that came from one 503, one
                # 429 or one reset socket is a fact about this second, not about the origin:
                # caching it would refuse every later page of that host for the whole run, losing a
                # domain to a hiccup. It holds for this fetch; the next one asks again — except for
                # the one URL that was in flight during the hiccup, which keeps its refusal because
                # ``fetch`` memoises every verdict in ``_run_cache``: one attempt per URL per run is
                # intended, so a page several stages ask for costs the run one fetch and gives them
                # all the same answer.
                if durable:
                    self._robots[origin] = rp
            unread = getattr(rp, "unread", "")
            if unread:
                self._robots_unread[origin] = (unread, getattr(rp, "transient", False))
            else:
                self._robots_unread.pop(origin, None)
        finally:
            lock.release()
        return True if rp is None else rp.can_fetch(self.s.user_agent, url)

    def _robots_refuse_ai(self, url: str) -> bool:
        """Do the rules the allow check kept for this origin say the page is not input for an AI system?"""
        parsed = urlparse(url)
        rules = self._robots.get(f"{parsed.scheme}://{parsed.netloc}")
        ask = getattr(rules, "ai_refused", None)
        return bool(ask and ask(self._agent, url))

    def _crawl_delay(self, url: str) -> float:
        """Seconds the site's robots.txt asks between two requests of ours (``Crawl-delay``, not in RFC 9309 but sent by many
        hosts and honoured by well-behaved crawlers), at most :data:`_MAX_CRAWL_DELAY_S`; 0 when it asks for none or its
        rules were not read. Read from the parser the allow check kept: no request is made here."""
        parsed = urlparse(url)
        parser = getattr(self, "_robots", {}).get(f"{parsed.scheme}://{parsed.netloc}")      # a bare stand-in has read none
        try:
            asked = parser.crawl_delay(self.s.user_agent) if parser is not None else None
            return min(float(asked), _MAX_CRAWL_DELAY_S) if asked and float(asked) > 0 else 0.0
        except (TypeError, ValueError):
            return 0.0

    def robots_sitemaps(self, url: str) -> list[str]:
        """The ``Sitemap:`` lines of ``url``'s origin — the files a site itself says list its pages (sitemaps.org; RFC 9309
        §2.3). Only what the allow check has already read and kept: a site whose robots.txt was not read, or published
        none, answers []. No request is made here, and each address still goes through :meth:`fetch` like any other."""
        parsed = urlparse(url)
        parser = getattr(self, "_robots", {}).get(f"{parsed.scheme}://{parsed.netloc}")      # a bare stand-in has read none
        listed = parser.site_maps() if parser is not None else None
        return [u for u in (listed or [])[:_ROBOTS_MAX_SITEMAPS] if urlparse(u).scheme in {"http", "https"}]

    async def _fetch_robots(self, origin: str) -> tuple[urllib.robotparser.RobotFileParser | None, bool]:
        """``_read_robots`` under ONE deadline for the whole read, every redirect hop included: ``fetch_timeout_s``
        (ledger Ruling 38). The client's timeout bounds each read, so a host that drips a byte just inside it — for
        ever — held the fetch, its slot and the run with it. Past the deadline the answer is the one a transport
        failure gets: we could not read the rules, so this fetch is disallowed, and the next one asks again."""
        if not self._skip_dns and _SITE_REST.get(isolated_site(origin), 0.0) > _now():
            # a run that has not tried these rules only waits, as for any page: robots.txt has not refused it
            if origin not in self._robots_unread:
                raise GatewayRefused(_ASKED_TO_WAIT)
            return politeness.unreadable("the site asked us to wait", transient=True), False
        async with self._slot(origin, spaced=False):
            deadline = asyncio.timeout(self.s.fetch_timeout_s)
            try:
                async with deadline:
                    return await self._read_robots(origin)
            except TimeoutError:
                if not deadline.expired():
                    raise                       # a name whose DNS did not answer in time: the caller's to report
                return politeness.unreadable("no answer in time", transient=True), False

    async def _read_robots(self, origin: str) -> tuple[urllib.robotparser.RobotFileParser | None, bool]:
        """Read one origin's rules. ``None`` means "this host published none, so nothing is
        disallowed"; a disallow-all parser means "we could not read them", which is *not* the
        same fact and must not be answered with "fetch everything" (RFC 9309 §2.3.1).

        The second element says whether the answer is durable enough to cache for the run: a
        parsed parser and the 4xx "no rules published" are, and so is a refusal that is a property
        of the origin itself (policy, or rules we are served but cannot read). A transport failure
        and a 5xx/429 are not — they disallow this fetch only.

        The client deliberately does not follow redirects — every hop of every fetch is
        policy-checked by hand — so robots.txt has to be walked here too, exactly as ``_walk``
        walks a page: a robots.txt URL and its redirect targets are chosen by the same
        untrusted host as the page, and get the same SSRF rules and deny-list.
        """
        target = origin + "/robots.txt"
        for _hop_no in range(_ROBOTS_MAX_REDIRECTS + 1):
            try:
                await self._check_url(target)
            except GatewayRefused:          # a policy decision: asking again changes nothing
                return politeness.unreadable("it is at an address we do not fetch", transient=False), True
            except DoesNotResolve:          # a name can fail to resolve for a moment
                return politeness.unreadable(_NO_NAME, transient=True), False
            mark = self.scraper.refusal_mark(target) if self.scraper is not None else 0
            try:
                # streamed and capped: robots.txt is fetched from a host somebody else chose, and
                # an endless one must cost 512 KiB, not the process's memory
                async with (await self._robots_client()).stream("GET", target) as resp:
                    if self.scraper is not None:            # plain http: the egress proxy's own answer, not the origin's
                        said = self.scraper._egress_verdict({k.lower(): v for k, v in resp.headers.items()})
                        if said == "refused":
                            raise connect_refused(target)
                        if said:                    # the proxy could not carry it: not the site's word
                            return politeness.unreadable(_NO_CONNECTION if said == "unreachable" else _BROKE_OFF,
                                                         transient=True), False
                    if resp.status_code in _REDIRECT_STATUSES:
                        nxt = urljoin(target, resp.headers.get("location", ""))
                        # an https origin whose rules arrive over http has not told us anything we can rely on. The
                        # other way round is what nearly every site does with an http address, robots.txt included
                        if urlparse(target).scheme == "https" and urlparse(nxt).scheme != "https":
                            return politeness.unreadable(_LEAVES_HTTPS, transient=False), True
                        target = nxt
                        continue
                    if resp.status_code >= 500 or resp.status_code == 429:
                        # §2.3.1.4 — unavailable means complete disallow, for this fetch only
                        self._heed(target, resp.status_code, {"retry-after": resp.headers.get("retry-after", "")})
                        return politeness.unreadable(f"HTTP {resp.status_code}", transient=True), False
                    if resp.status_code != 200:
                        return None, True                    # §2.3.1.3 — 4xx: no rules published
                    # media types are case-insensitive (RFC 9110 §8.3.1): a host serving TEXT/PLAIN
                    # publishes rules we can read perfectly well, and so does one that sends a file
                    # without saying what it is ("binary/octet-stream" is a storage bucket's default)
                    kind = resp.headers.get("content-type", "text").lower()
                    if "text" not in kind and "octet-stream" not in kind:
                        return politeness.unreadable("it is not a text file", transient=False), True
                    body = bytearray()
                    async for chunk in resp.aiter_bytes():
                        body += chunk
                        if len(body) >= _ROBOTS_MAX_BYTES:
                            break
                    rp = politeness.HostRules()
                    # decoded as a page is: a byte-order mark left on it hides the first line, and with it a whole group
                    rp.parse(decode_page(bytes(body[:_ROBOTS_MAX_BYTES]), resp.headers.get("content-type", "")).splitlines())
                    return rp, True
            except httpx.HTTPError as exc:
                if self.scraper is not None and self.scraper.refused_by_egress(target, since=mark):   # https: refused CONNECT
                    raise connect_refused(target) from exc
                # a reset or a timeout is not consent — but it is also not an answer about the
                # origin, so it disallows this fetch without settling the rest of the run
                nobody = isinstance(exc, httpx.ConnectError) or (
                    isinstance(exc, httpx.ProxyError) and str(exc).startswith("502"))       # "503": the proxy was busy
                return politeness.unreadable(_NO_CONNECTION if nobody else _BROKE_OFF, transient=True), False
        return politeness.unreadable("it redirects too many times", transient=False), True

    async def _politeness(self, url: str) -> None:
        """One request a ``per_domain_interval_s`` to one registrable domain — across every run of the process, not each
        run on its own (security plan egress-04: three live scouts of the same prospect were three requests a second).
        A slot is TAKEN before the wait, with no await between reading the map and writing it, so two runs arriving
        together are spaced, not released together."""
        if self._skip_dns:
            # the offline fixture web: no real host is asked, so none needs sparing — and nothing sleeps there, so slots
            # taken would only pile up (nine offline scouts in a row ended refusing their own seller's homepage)
            return
        # the tenant's own name on a hosting platform ("acme.vercel.app"), not the platform's: with one slot a second for
        # all of github.io, netlify.app or herokuapp.com across every visitor, the small companies that live there would
        # queue behind one another and the full queue would refuse their pages as "busy"
        domain = isolated_site(url)
        now = _now()
        if _SITE_REST.get(domain, 0.0) > now:
            raise GatewayRefused(_ASKED_TO_WAIT)
        slot = max(now, _DOMAIN_NEXT_SLOT.get(domain, 0.0))
        if slot - now > _MAX_POLITE_WAIT_S:
            # the queue is full: clamping the wait would release EVERY later fetch at the same instant (a burst at one
            # prospect, what this is for). Refuse it, and leave the queue as it is.
            raise GatewayRefused(_QUEUE_FULL)
        _DOMAIN_NEXT_SLOT[domain] = slot + self._interval(url, domain)
        if len(_DOMAIN_NEXT_SLOT) > _DOMAIN_SLOTS_MAX:           # bounded: a stranger names the domains
            for stale in [d for d, due in _DOMAIN_NEXT_SLOT.items() if due <= now]:
                del _DOMAIN_NEXT_SLOT[stale]
                _DOMAIN_LAST_SENT.pop(stale, None)
        if slot > now:
            async with _off_the_clock():
                await asyncio.sleep(slot - now)

    def _interval(self, url: str, domain: str) -> float:
        """The slowest of our own spacing, the site's robots.txt ``Crawl-delay`` (capped) and the pace it has been put
        on since it said it was too busy."""
        return max(self.s.per_domain_interval_s, self._crawl_delay(url), getattr(self, "_slow", {}).get(domain, 0.0))

    def _too_soon(self, url: str) -> float:
        """Seconds still to wait before a request may be SENT to ``url``'s site; 0 takes the turn."""
        if self._skip_dns:
            return 0.0
        domain, now = isolated_site(url), _now()
        if _SITE_REST.get(domain, 0.0) > now:
            raise GatewayRefused(_ASKED_TO_WAIT)        # it asked while this one stood in the queue
        sent = _DOMAIN_LAST_SENT.get(domain)
        wait = 0.0 if sent is None else sent + self._interval(url, domain) - now
        if wait > 0.001:
            return wait
        _DOMAIN_LAST_SENT[domain] = now
        return 0.0

    @contextlib.asynccontextmanager
    async def _slot(self, url: str, *, spaced: bool = True) -> AsyncIterator[None]:
        """One of the run's ``fetch_concurrency`` slots, never held while waiting for a site's turn. Turns are reserved
        before a slot is free, so ``spaced`` requests check again that the site's last one is long enough ago."""
        held = False
        try:
            async with _off_the_clock():
                while not held:
                    await self._sem.acquire()
                    held = True
                    wait = self._too_soon(url) if spaced else 0.0
                    if wait:
                        self._sem.release()
                        held = False
                        await asyncio.sleep(wait)
            yield
        finally:
            if held:
                self._sem.release()

    def _heed(self, url: str, status: int, headers: dict[str, str]) -> None:
        """What an answer asks of the next request to its site. ``Retry-After`` moves the site's next turn (on any
        status); 429 and 503 also slow it down for the rest of the run; asked to wait longer than a fetch sits out,
        the site is left alone until then, by every run of the process."""
        if self._skip_dns:
            return
        domain, now = isolated_site(url), _now()
        asked = politeness.retry_after_s(headers.get("retry-after", ""))
        if status in politeness.SLOW_STATUSES:
            self._slow[domain] = politeness.slower(self._slow.get(domain, 0.0),
                                                   max(self.s.per_domain_interval_s, self._crawl_delay(url)))
        again = status in politeness.RETRY_STATUSES
        if again and asked is not None and asked > politeness.RETRY_WAIT_MAX_S:
            for passed in [d for d, until in _SITE_REST.items() if until <= now]:     # bounded: a stranger names them
                del _SITE_REST[passed]
            _SITE_REST[domain] = max(_SITE_REST.get(domain, 0.0), now + min(asked, politeness.REST_MAX_S))
            return
        wait = min(asked, politeness.RETRY_WAIT_MAX_S) if asked is not None else (
            politeness.RETRY_DEFAULT_S if again else 0.0)
        if status in politeness.SLOW_STATUSES:
            wait = max(wait, self._slow[domain])
        if wait:
            _DOMAIN_NEXT_SLOT[domain] = max(_DOMAIN_NEXT_SLOT.get(domain, 0.0), now + wait)

    # ── fetch ────────────────────────────────────────────────────────────────

    def _fresh(self, fetched_at: str) -> bool:
        try:
            ts = datetime.fromisoformat(fetched_at)
        except ValueError:
            return False
        # abs: a page stored while the clock ran ahead would be fresh until that day came
        return abs(datetime.now(timezone.utc) - ts) < timedelta(hours=self.s.cache_ttl_hours)

    def held(self, url: str) -> FetchResult | None:
        """This run's answer for ``url`` (the address asked for, or the one that answered), or None. Nothing is
        fetched, counted or recorded: for a reader that only wants what is already in hand."""
        try:
            return self._run_cache.get(normalise_url(url))
        except (ValueError, UnicodeError):
            return None

    async def fetch(self, raw_url: str, *, use_cache: bool = True, again: bool = False) -> FetchResult:
        """One page, through the policy. Whatever the answer — a page, a cache hit, a refusal, a timeout — this is the
        one place it is told to ``on_fetch``; and a readable page comes back already parsed, off the event loop.
        ``again``: another address of a site where nobody answered (:func:`front_page`): nobody there either is told as
        the same failure, not as one more page that could not be read."""
        result, served = await self._answer(raw_url, use_cache=use_cache)
        self._tell(result, served, repeated=again and result.unreached)
        return result

    async def _answer(self, raw_url: str, *, use_cache: bool) -> tuple[FetchResult, str]:
        """The answer, and where it came from: "live", "run" (this run's cache: every verdict is memoised, so a page
        several stages ask for costs one fetch), "store" (a page another run fetched within ``cache_ttl_hours``) or
        "revalidated" (an older copy the server said is still the page)."""
        try:
            url = normalise_url(raw_url)
            url.encode("utf-8")             # a lone surrogate parses and then fails at the first database write or socket
        except (ValueError, UnicodeError):      # "http://[x/": a page can name any string in a sitemap or a link
            return FetchResult(url=str(raw_url)[:200], outcome="gateway_refused", detail="not a valid address", tier=""), "live"
        if not url:
            return FetchResult(url=raw_url, outcome="gateway_refused", detail="empty url", tier=""), "live"
        while True:
            if url in self._run_cache:
                self.cache_hits += 1
                return self._run_cache[url], "run"
            if url not in self._inflight:
                break
            await asyncio.wait([self._inflight[url]])       # somebody is reading this page now: theirs is our answer
        flight = self._inflight[url] = asyncio.get_running_loop().create_future()
        try:
            return await self._read(url, use_cache=use_cache)
        finally:
            self._inflight.pop(url, None)
            flight.set_result(None)

    async def _read(self, url: str, *, use_cache: bool) -> tuple[FetchResult, str]:
        held: dict[str, Any] | None = None
        if use_cache:
            row = self.store.get_payload(url)
            if row and row["outcome"] == "ok":
                if self._fresh(row["fetched_at"]):
                    self.cache_hits += 1
                    result = await parse_off_loop(FetchResult(
                        url=url, final_url=row["final_url"], status=row["status"], html=row["body"],
                        content_type=row["content_type"], fetched_at=row["fetched_at"], from_cache=True,
                        ai_use=row.get("ai_use", ""),
                    ))
                    self._keep(url, result)
                    return result, "store"
                # a refused page is read in full again, so that a reservation since withdrawn is seen to be
                if row.get("ai_use", "") != "refused" and _conditions(row):
                    held = row
        result = await parse_off_loop(await self._fetch_within_deadline(url, held))
        if result.ok:
            self.store.put_payload(url, result.final_url, result.status, result.content_type, result.html,
                                   etag=result.etag, last_modified=result.last_modified, ai_use=result.ai_use)
        # counted after it is stored: the database leaves a UTF-8 copy on a body that is not ASCII
        if not _is_busy(result):            # a busy verdict is of this moment, not of the run
            self._keep(url, result)
        if result.revalidated:
            self.cache_hits += 1
            return result, "revalidated"
        return result, "live"

    def forget_passing_failure(self, raw_url: str) -> bool:
        """For the one more reading of a company whose page gave out: drop this run's kept verdict, so the page is asked
        for again. Only a timeout, a broken connection — reading robots.txt, the first thing asked of a site, included — or
        a server error; never a refusal (what robots.txt says, a block page, a 4xx), never a status :meth:`_ask_again` has
        already asked twice about, never a site the run has put to rest. ``False``: leave the first answer standing."""
        try:
            url = normalise_url(raw_url)
            if _SITE_REST.get(isolated_site(url), 0.0) > _now():
                return False
            asked = [url, *_other_doors(url)]       # it may be the site's other address that gave out (:func:`front_page`)
        except (ValueError, UnicodeError):
            return False
        passing = [address for address in asked if (kept := self._run_cache.get(address)) is not None and (
            kept.outcome == "timeout" or (kept.outcome == "error" and "(DNS)" not in kept.detail)
            or (kept.outcome == "robots_refused" and kept.transient)
            or (kept.outcome == "http_error" and kept.status >= 500 and kept.status not in politeness.RETRY_STATUSES))]
        for address in passing:
            self._run_cache_bytes -= self._run_cache.pop(address).held_bytes()
        return bool(passing)

    def _keep(self, url: str, result: FetchResult) -> None:
        """One verdict remembered for the run, and a page under the address that answered as well as the one asked."""
        self._remember(url, result)
        if not (result.ok and result.final_url):
            return
        try:
            final = normalise_url(result.final_url)
        except ValueError:
            return
        if final and final not in self._run_cache:
            self._remember(final, replace(result, url=final))

    def _remember(self, url: str, result: FetchResult) -> None:
        """The pages held, body and parsed, are bounded (a long run reads hundreds of megabytes): the oldest go first,
        and are read back from the payload cache if asked for again. Verdicts without a body are kept."""
        replaced = self._run_cache.pop(url, None)          # the same page, kept under this address a moment ago
        if replaced is not None:
            self._run_cache_bytes -= replaced.held_bytes()
        self._run_cache[url] = result
        self._run_cache_bytes += result.held_bytes()
        if self._run_cache_bytes <= _RUN_CACHE_BYTES:
            return
        for key in [k for k, kept in self._run_cache.items() if kept.html and k != url]:
            self._run_cache_bytes -= self._run_cache.pop(key).held_bytes()
            if self._run_cache_bytes <= _RUN_CACHE_BYTES:
                return

    def _tell(self, result: FetchResult, served: str, *, repeated: bool = False) -> None:
        """``fetch``'s answer, as the provenance record words it: a page served from a cache is a ``cache_hit``; a
        verdict this run already reached is said again, marked ``repeat`` (asked twice, not fetched twice). A refusal
        records the address that was asked for and no other: the last hop of a redirect chain it gave up on was never
        checked, and the record is served to a visitor."""
        meta: dict[str, Any] = {"http_status": result.status} if result.outcome == "http_error" else {}
        if served == "revalidated":
            meta["revalidated"] = True
        if served != "live" and result.ok:
            outcome, tier = "cache_hit", "cache"
        else:
            outcome = _REPORTED_OUTCOME.get(result.outcome, result.outcome)
            if _is_busy(result):
                outcome = "error"           # "not read this time" in the run's words, not "not fetched by rule"
            tier = result.tier if served == "live" else ""
            if served == "run" or repeated:
                meta["repeat"] = True
        final_url = "" if result.outcome == "gateway_refused" else result.final_url
        self.report_fetch(result.url, final_url=final_url, outcome=outcome, tier=tier, size=len(result.html), meta=meta)

    def report_fetch(self, url: str, *, final_url: str = "", outcome: str, tier: str, size: int = 0,
                     meta: dict[str, Any] | None = None) -> None:
        """Tell ``on_fetch`` about one page — ``fetch``'s own answers and a browser attempt it set aside. Never raises:
        provenance is a record of the run, not a condition of it."""
        if self.on_fetch is None:
            return
        try:
            self.on_fetch({"url": url, "final_url": final_url, "outcome": outcome, "tier": tier, "bytes": size,
                           "meta": dict(meta or {})})
        except Exception as exc:
            log.warning("recording a fetch failed with %s", type(exc).__name__)

    async def _hop(self, url: str, *, stealth: bool, validators: dict[str, str] | None = None) -> Fetched:
        """One request, no redirect following. Scrapling's HTTP engine live; httpx for fixtures."""
        if self.scraper is not None:
            if validators:
                return await self.scraper.http(url, stealth=stealth, validators=validators)
            return await self.scraper.http(url, stealth=stealth)
        async with self._client.stream("GET", url, headers=validators) as resp:
            ctype = resp.headers.get("content-type", "").split(";")[0].strip().lower()
            location = resp.headers.get("location", "")
            body = b""
            if resp.status_code < 300 and (not ctype or ctype.startswith(_HTML_TYPES)):
                async for chunk in resp.aiter_bytes():
                    body += chunk
                    if len(body) > self.s.fetch_max_bytes:
                        break
            return Fetched(status=resp.status_code, final_url=url, content_type=ctype, location=location,
                           html=decode_page(body, resp.headers.get("content-type", "")),
                           truncated=len(body) > self.s.fetch_max_bytes,
                           headers=read_headers(resp.headers))

    async def _request(self, url: str, *, stealth: bool, validators: dict[str, str] | None) -> Fetched:
        """One hop in a fetch slot; what the answer asks of the next request is noted."""
        async with self._slot(url):
            self.fetches += 1
            got = await self._hop(url, stealth=stealth, validators=validators)
        self._heed(url, got.status, got.headers)
        return got

    async def _ask_again(self, url: str, first: Fetched, *, stealth: bool,
                         validators: dict[str, str] | None) -> Fetched:
        """The one retry of "not just now": after the wait the server named, or a short one. A site that said to come
        back much later, or whose turn is further off than one fetch waits, is not asked again; and a retry that cannot
        be made leaves the first answer standing."""
        asked = politeness.retry_after_s(first.headers.get("retry-after", ""))
        if asked is not None and asked > politeness.RETRY_WAIT_MAX_S:
            return first
        if not self._skip_dns and _DOMAIN_NEXT_SLOT.get(isolated_site(url), 0.0) - _now() > politeness.RETRY_WAIT_MAX_S:
            return first
        try:
            await self._politeness(url)
            return await self._request(url, stealth=stealth, validators=validators)
        except GatewayRefused as exc:
            if str(exc) not in _BUSY:
                raise
            return first
        except Exception as exc:
            log.info("asking again failed with %s", type(exc).__name__)
            return first

    async def _walk(self, url: str, fetched_at: str, trail: list[str], *, stealth: bool,
                    held: dict[str, Any] | None = None) -> FetchResult:
        """Follow redirects ourselves so EVERY hop meets the same policy: SSRF rules, deny-list,
        robots.txt, politeness. Scrapling could follow them, but only its SSRF rule would apply.
        ``held`` is an older copy of the page: the address that answered it is asked only whether it changed.
        ``trail`` learns each address as it is asked, for the caller to know where a walk that raised had got to."""
        current = url
        retried = False
        for _hop_no in range(6):
            trail.append(current)
            await self._check_url(current)
            if not await self._robots_allows(current):
                self.refused += 1
                parsed = urlparse(current)
                why, transient = self._robots_unread.get(f"{parsed.scheme}://{parsed.netloc}", ("", False))
                return FetchResult(url=url, final_url=current, outcome="robots_refused", fetched_at=fetched_at, tier="",
                                   detail=f"robots.txt could not be read ({why})" if why else "disallowed by robots.txt",
                                   transient=transient, unreached=why in _NOT_REACHED and _within_site(trail))
            await self._politeness(current)
            validators = _conditions(held) if held and not stealth and current == held["final_url"] else None
            got = await self._request(current, stealth=stealth, validators=validators)
            if not retried and got.status in politeness.RETRY_STATUSES and not looks_blocked(got.status, got.html):
                retried = True
                got = await self._ask_again(current, got, stealth=stealth, validators=validators)
            if got.status in _REDIRECT_STATUSES and got.location:
                current = urljoin(current, got.location)
                continue
            base = dict(url=url, final_url=current, status=got.status, content_type=got.content_type,
                        fetched_at=fetched_at, tier=got.tier)
            refuses_ai = politeness.header_refuses_ai(got.headers, self._agent) or self._robots_refuse_ai(current)
            if got.status == 304 and held and validators:
                base.update(status=held["status"], content_type=held["content_type"])
                return FetchResult(**base, html=held["body"], from_cache=True, revalidated=True,
                                   ai_use="refused" if refuses_ai else "",
                                   etag=_validator(got.headers.get("etag", "")) or held.get("etag", ""),
                                   last_modified=_validator(got.headers.get("last-modified", ""))
                                   or held.get("last_modified", ""))
            why = looks_blocked(got.status, got.html)
            if why:
                return FetchResult(**base, outcome="blocked", detail=why)
            if got.status >= 400:
                return FetchResult(**base, outcome="http_error", detail=f"HTTP {got.status}",
                                   transient=got.status == 429 or got.status >= 500)
            if got.content_type and not got.content_type.startswith(_HTML_TYPES):
                return FetchResult(**base, outcome="not_html", detail=got.content_type)
            # ``truncated`` is the http tier saying it stopped the transfer at the cap; the
            # measurement is the second half, for bodies that arrived whole (the fixture branch),
            # and the tag count the third: a small body can still be too many tags to parse
            too_large = f">{self.s.fetch_max_bytes} bytes" if got.truncated else oversized(got.html, self.s)
            if too_large:
                return FetchResult(**base, outcome="too_large", detail=too_large)
            honest = not stealth and got.status == 200
            return FetchResult(**base, html=got.html,
                               ai_use="refused" if refuses_ai or politeness.meta_refuses_ai(got.html, self._agent) else "",
                               etag=_validator(got.headers.get("etag", "")) if honest else "",
                               last_modified=_validator(got.headers.get("last-modified", "")) if honest else "")
        return FetchResult(url=url, final_url=current, outcome="gateway_refused",
                           detail="too many redirects", fetched_at=fetched_at, tier="")

    async def _via_browser(self, base: FetchResult, *, stealth: bool) -> FetchResult | None:
        """Render a URL the policy has already cleared. The browser's own final URL is checked
        again afterwards — a page can navigate itself somewhere the policy would have refused."""
        assert self.scraper is not None
        asked = base.final_url or base.url
        # what a log line names: the host. A path can carry a person's name or a token, and a browser's error text
        # quotes whatever the page did (ledger Ruling 30)
        host = urlparse(asked).hostname or "?"
        try:
            async with self._slot(asked, spaced=False):
                if not self._skip_dns and _SITE_REST.get(isolated_site(asked), 0.0) > _now():
                    raise GatewayRefused(_ASKED_TO_WAIT)        # asked since the page was answered, or with that answer
                got = await self.scraper.browser(asked, stealth=stealth)
            self._heed(asked, got.status, got.headers)
            # a DOM larger than any page we read — the browser tier stopped it, or it came back over the byte or the
            # tag cap (the render branch had no size cap of its own: Ruling 38) — is not read and is not the page's
            # answer. It is a row of its own in the record, so the explorer can say why the browser's version was
            # set aside; the answer stays the honest-HTTP one. Where the page navigated to is not recorded: that
            # address has not been checked.
            if got.truncated or oversized(got.html, self.s):
                log.warning("browser tier skipped for %s: the rendered page is larger than any page read", host)
                self.report_fetch(base.url, outcome="too_large", tier=got.tier, size=len(got.html),
                                  meta={"dom_bomb": True})
                return None
            await self._check_url(got.final_url)
            # ...and robots.txt too. The SSRF rules pass a same-site `location.replace()` happily,
            # but robots.txt is a promise about what this engine *fetches*, not only about what it
            # types in: a shell that walks itself into a disallowed path must not come back as a
            # stored page. Falling back to the honest-HTTP result keeps what the site did allow.
            if got.final_url != asked and not await self._robots_allows(got.final_url):
                log.warning("browser tier skipped for %s: robots.txt disallows the address the page moved to", host)
                return None
        except (ScrapingUnavailable, GatewayRefused, DoesNotResolve) as exc:
            log.warning("browser tier skipped for %s: %s", host, exc)       # our own words, a host at most
            return None
        except Exception as exc:            # a crashed tab costs one page, not the run
            log.warning("browser tier failed for %s: %s", host, type(exc).__name__)
            return None
        # the browser asked the site once more, and "too many requests" can have more words than the shell it was asked
        # about: an error never takes the place of the page that was answered
        if got.status >= 400 or looks_blocked(got.status, got.html):
            return None
        html = got.html
        if got.extra_text:                  # same-site XHR bodies: data the page showed, as text
            html += "\n<pre data-phiuto-captured-xhr>" + "\n".join(
                t.replace("<", "&lt;") for t in got.extra_text) + "</pre>"
        refuses_ai = (base.ai_use == "refused" or self._robots_refuse_ai(got.final_url)
                      or politeness.header_refuses_ai(got.headers, self._agent)
                      or politeness.meta_refuses_ai(got.html, self._agent))
        return FetchResult(url=base.url, final_url=got.final_url, status=got.status, content_type="text/html",
                           html=html, fetched_at=base.fetched_at, tier=got.tier, ai_use="refused" if refuses_ai else "")

    @staticmethod
    def _is_shell(result: FetchResult) -> bool:
        page = result.page
        return (page.looks_rendered_client_side or len(page.text) < MIN_READABLE_CHARS
                or "enable javascript" in page.text.lower()[:600])

    async def _fetch_within_deadline(self, url: str, held: dict[str, Any] | None = None) -> FetchResult:
        """``_fetch_live`` under ONE deadline for the whole fetch — every hop with its robots.txt, the browser, the
        stealth retry: ``3 x fetch_timeout_s + render_timeout_s`` (ledger Ruling 38). Each tier bounds its own
        requests, and a host that answers just inside each of them, hop after hop, would otherwise hold a fetch slot
        for as long as it liked. Time spent waiting for a turn or a slot is not counted (:func:`_off_the_clock`)."""
        deadline = asyncio.timeout(self.s.fetch_timeout_s * 3 + self.s.render_timeout_s)
        running = _DEADLINE.set(deadline)
        try:
            async with deadline:
                return await self._fetch_live(url, held)
        except TimeoutError:
            if not deadline.expired():
                raise
            return FetchResult(url=url, final_url=url, outcome="timeout", detail="the whole fetch took too long",
                               fetched_at=datetime.now(timezone.utc).isoformat(timespec="seconds"), tier="")
        finally:
            _DEADLINE.reset(running)

    async def _fetch_live(self, url: str, held: dict[str, Any] | None = None) -> FetchResult:
        fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        trail: list[str] = []
        try:
            result = await parse_off_loop(await self._walk(url, fetched_at, trail, stealth=False, held=held))
            trail.clear()                   # answered: nothing that goes wrong from here says that nobody is there

            # rung 2 — the page answered but is an empty JavaScript shell: render it, honestly. HTML only: Chromium
            # makes nothing of a feed or a text file that the text itself does not already say
            if (result.ok and self.scraper is not None and self.s.render and result.content_type in _DOCUMENT_TYPES
                    and self._is_shell(result) and self.renders < self.s.render_cap):
                self.renders += 1
                rendered = await self._via_browser(result, stealth=False)
                if rendered is not None and len((await parse_off_loop(rendered)).page.text) > len(result.page.text):
                    result = rendered

            # rung 3 — the site refused an honest client
            if result.outcome == "blocked":
                self.blocked += 1
                if not (self.s.stealth and self.scraper is not None):
                    result.detail += " — the site refuses automated clients; not circumvented (PHIUTO_STEALTH is off)"
                    return result
                self.stealth_used += 1
                retry = await self._walk(url, fetched_at, [], stealth=True)
                if retry.outcome == "blocked" and self.renders < self.s.render_cap:
                    self.renders += 1
                    retry = await self._via_browser(retry, stealth=True) or retry
                result = retry
            return result
        except GatewayRefused as exc:
            busy = str(exc) in _BUSY
            if not busy:
                self.refused += 1
            return FetchResult(url=url, final_url=url, outcome="gateway_refused", detail=str(exc), fetched_at=fetched_at,
                               tier="", transient=busy)
        except LookupGaveOut as exc:
            return FetchResult(url=url, final_url=url, outcome="error", detail=f"the name {exc} could not be looked up",
                               fetched_at=fetched_at, tier="", transient=True)
        except DoesNotResolve as exc:
            return FetchResult(url=url, final_url=url, outcome="error", detail=_no_such_name(str(exc)),
                               fetched_at=fetched_at, tier="", unreached=_within_site(trail))
        except (SiteUnreachable, httpx.ConnectError):
            return FetchResult(url=url, final_url=url, outcome="error", detail=_NO_CONNECTION, fetched_at=fetched_at,
                               tier="", unreached=_within_site(trail))
        except (httpx.TimeoutException, asyncio.TimeoutError):
            return FetchResult(url=url, final_url=url, outcome="timeout", detail="timed out", fetched_at=fetched_at,
                               tier="")
        except Exception as exc:            # curl_cffi / playwright errors: one page, never the run
            name = type(exc).__name__
            outcome = "timeout" if "timeout" in name.lower() or "timed out" in str(exc).lower() else "error"
            return FetchResult(url=url, final_url=url, outcome=outcome, detail=name, fetched_at=fetched_at, tier="",
                               transient=isinstance(exc, EgressUnavailable))


# ── the offline fixture web ──────────────────────────────────────────────────


_FIXTURE_DAYS_AGO = re.compile(rb"@-(\d+)d\b")


def _dated(content: bytes) -> bytes:
    """``@-20d`` in a fixture page, written as the date that many days ago — as ``offline._days_ago`` writes it for the
    model's fixtures, so a signal's date and the date its page prints are one and the same whatever day the run is on (a
    date the page does not print is not kept: signals.py, Q1 item 1)."""
    return _FIXTURE_DAYS_AGO.sub(lambda m: (date.today() - timedelta(days=int(m.group(1)))).isoformat().encode(), content)


def fixture_transport(root: Path) -> httpx.MockTransport:
    """Serve ``https://<host>/<path>`` from ``<root>/<host>/<path>.html``. Used by the
    golden run and by ``PHIUTO_OFFLINE=1`` — a synthetic corpus, so no real person's
    data ever lands in git or CI (``identity/13`` §0.2). A page may carry ``@-Nd`` for "N days ago" (:func:`_dated`)."""

    def handler(request: httpx.Request) -> httpx.Response:
        host = request.url.host
        path = request.url.path.strip("/") or "index"
        base = root / host
        for candidate in (base / path, base / f"{path}.html", base / path / "index.html"):
            if candidate.is_file():
                ctype = "text/plain" if candidate.name == "robots.txt" else "text/html; charset=utf-8"
                return httpx.Response(200, content=_dated(candidate.read_bytes()), headers={"content-type": ctype})
        return httpx.Response(404, text="not found", headers={"content-type": "text/html"})

    return httpx.MockTransport(handler)
