"""The scraping layer — `Scrapling <https://github.com/D4Vinci/Scrapling>`_, under policy.

Scrapling does the fetching and the parsing; **the gateway still decides whether a URL may
be fetched at all**. Nothing in this module is reachable except through
:class:`phiuto.gateway.Gateway`, which has already applied the SSRF rules, the deny-list,
robots.txt and per-domain politeness before any tier here runs.

Four tiers, two postures:

===============  ==========================================  =====================================
tier             Scrapling engine                            posture
===============  ==========================================  =====================================
``http``         ``AsyncFetcher`` (curl_cffi)                **honest** — our own User-Agent, no
                                                             TLS impersonation, no generated
                                                             headers, no referer
``render``       ``AsyncDynamicSession`` (Playwright)        **honest** — real Chromium that says
                                                             who it is; ``google_search=False``
``stealth_http`` ``AsyncFetcher`` + ``impersonate`` +        **evasive** — off unless
                 ``stealthy_headers`` (+ ``ProxyRotator``)   ``PHIUTO_STEALTH=1``
``stealth``      ``AsyncStealthySession`` +                  **evasive** — off unless
                 ``solve_cloudflare``                        ``PHIUTO_STEALTH=1``
===============  ==========================================  =====================================

Why the split matters: Scrapling's *defaults* are evasive — verified against a local server,
a bare ``AsyncFetcher.get(url)`` presents a Chrome TLS fingerprint, a fabricated Chrome
User-Agent and ``Referer: https://www.google.com/``. ``identity/01`` says Phiuto does nothing
"that breaches a platform's terms" and what we collect is personal data, so the honest tiers
switch every one of those off explicitly, and a site that refuses automated clients is
reported as **blocked** — a delivered fact — rather than circumvented. The evasive tiers are
fully wired for a seller who decides otherwise (``docs/adr/0009``); robots.txt and the deny-list
hold in every tier either way.

The browser engine has no SSRF protection of its own (its HTTP engine does:
``follow_redirects="safe"``). A page can ask a headless browser on this machine to fetch
``http://169.254.169.254/`` or ``http://localhost:5432/``. So every browser page gets a route
guard installed through Scrapling's ``page_setup`` hook before navigation.

That guard is page-level, and Playwright's ``page.route`` does not see Service Worker traffic —
a worker is a separate context that outlives the page that registered it. So a rendered page
could have reached loopback, private and deny-listed hosts with neither the route guard nor the
deny-list consulted, and read CORS-permitted bodies back into the DOM. Service workers are
therefore blocked twice over: at the browser context, and by an init script that removes the
registration API before any page script runs.
"""

from __future__ import annotations

import asyncio
import html as html_text
import ipaddress
import logging
import os
import re
import shutil
import tempfile
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Mapping
from urllib.parse import urlparse

from .config import Settings
from .egress import REFUSED_HEADER, EgressProxy, Resolve
from .htmltext import decode_page
from .resolve import Resolver
from .urls import isolated_site, registrable_domain

import scrapling.core.utils  # noqa: F401,E402 — imported first: Scrapling configures its logger on import
from scrapling.engines.constants import EXTRA_RESOURCES  # noqa: E402 — what ``disable_resources`` drops

log = logging.getLogger("phiuto.scraping")

# What one rendered page may send (see ``_install_route_guard``): methods that read, and the most requests it may make.
_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
_RENDER_REQUESTS_MAX = 600
_RENDER_REQUESTS_PER_HOST_MAX = 200
# The resource types ``disable_resources`` (``_browser_kwargs``) drops — images, fonts, media, stylesheets... Scrapling drops
# them in a route of its own, which runs only after the route guard: counted there, a page's 199 images on its own host
# took the place of its one data call under the per-host cap (review 2026-10-07), though none of them was ever sent.
_DROPPED_TYPES = frozenset(EXTRA_RESOURCES)
logging.getLogger("scrapling").setLevel(logging.WARNING)      # one INFO line per fetch is the ledger's job

# What Chromium needs to start, and nothing else. Playwright hands a browser this process's WHOLE
# environment unless told otherwise, and this process holds the operator's OPENAI_API_KEY, PHIUTO_SECRET
# and whatever else they set: a renderer that a hostile page has compromised can read the environment
# block out of its own memory and send it to any public address the route guard lets through. An
# allowlist, never a denylist: the next secret someone puts in the environment is then excluded without
# anyone remembering to list it.
_BROWSER_ENV = ("PATH", "HOME", "TMPDIR", "LANG", "LC_ALL", "LC_CTYPE", "TZ", "FONTCONFIG_PATH", "FONTCONFIG_FILE",
                "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_RUNTIME_DIR")

# WebRTC opens UDP straight from the browser — ICE and STUN never pass the route guard or an HTTP proxy, so a
# rendered page could send datagrams to any address (measured 2026-09-29). With these flags WebRTC may only use
# what the proxy carries: no UDP, and TURN-over-TCP goes through the egress proxy and its policy. BOTH are needed,
# measured on the Playwright 1.62 builds: the headless shell obeys the valued force flag alone, full Chromium (the
# channel Scrapling launches) sent UDP until the policy flag was added too. Scrapling's own `block_webrtc` passes
# the policy flag with a value-less force flag, which the shell ignores.
_WEBRTC_OFF = ("--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
               "--webrtc-ip-handling-policy=disable_non_proxied_udp")
# Playwright adds this itself when it is given a proxy — unless PLAYWRIGHT_DISABLE_FORCED_CHROMIUM_PROXIED_LOOPBACK
# is in the environment, and then Chromium reaches localhost, 127.0.0.0/8, [::1] and 169.254/16 directly, past the
# proxy. Asked for here as well, so the environment cannot take it away. The cache flags keep what a page can leave
# in the profile small; ``_PROFILE_MAX_BYTES`` bounds the rest.
# A page's JavaScript heap is capped (security plan egress-08): objects and strings past 512 MB end the renderer. That
# is V8's heap ONLY — typed arrays' memory and the DOM's are outside it (measured 2026-10-06: a page held 768 MB of
# Uint8Arrays under this flag, one Chromium process at 865 MB). What bounds those is the container's memory limit
# (deploy/docker-compose.yml, no swap: the kernel kills a process, usually that browser) and, for what is READ of a DOM,
# the size guard in ``browser``.
_BROWSER_FLAGS = (*_WEBRTC_OFF, "--proxy-bypass-list=<-loopback>", "--disk-cache-size=33554432", "--media-cache-size=1",
                  "--js-flags=--max-old-space-size=512")
_PROFILE_MAX_BYTES = 150 * 1024 * 1024      # what a rendered page may leave on disk (IndexedDB, Cache Storage, OPFS)
_PROFILE_POLL_S = 2.0
_RENDER_GRACE_S = 15.0                      # past render_timeout_s before a tab that will not finish is killed
_CLOSE_TIMEOUT_S = 8.0                      # a browser that will not close is abandoned, not waited for
_STOP_TRIES, _STOP_AGAIN_S = 4, 0.1         # a page that is changing documents cannot be stopped for a moment
_DOM_NODES_MAX = 300_000                    # a 2.5 MB page is about 60,000 elements; the browser tier is not larger
# What Scrapling reads is ``page.content()`` — the doctype and ``documentElement.outerHTML``, the MARKUP — so that is
# what is measured, not the text: comments, attribute values, ``<template>`` contents and a doctype are in the markup and
# in no text (a page that kept 48 MB in them passed a ``textContent`` measure and was read whole, review 2026-10-06).
# Emptying takes away all of it, the root element's own attributes and the doctype too.
_DOM_SIZE_JS = ("() => { const d = document, t = d.doctype; return [d.getElementsByTagName('*').length,"
                " (t ? t.name.length + t.publicId.length + t.systemId.length : 0)"
                " + (d.documentElement ? d.documentElement.outerHTML.length : 0)]; }")
_DOM_EMPTY_JS = ("() => { const d = document; if (d.doctype) d.doctype.remove();"
                 " if (d.documentElement) d.documentElement.replaceWith(d.createElement('html')); return [0, 0]; }")
# The connection budgets of the two proxies of a run: Chromium alone opens about 64 connections at once for a busy
# page, and it must not be able to fill the curl tier's share (or the other way round).
_HTTP_TIER_CONNECTIONS = 48
_BROWSER_TIER_CONNECTIONS = 192
# The ports a fetcher may connect to — the gateway's rule for pages, now for every connection (see
# is_public_network_target). Anything else on a public host is port-scanning somebody else's machine.
_WEB_PORTS = frozenset({80, 443})
_GUARD_CACHE_MAX = 4096              # names the route guard remembers a verdict for: a page can name as many as it likes

_BLOCK_MARKERS = (
    "just a moment", "checking your browser", "cf-browser-verification", "cf-chl-", "challenge-platform",
    "attention required! | cloudflare", "verify you are human", "are you a robot", "unusual traffic",
    "request unsuccessful. incapsula", "access denied", "px-captcha", "datadome", "ddos protection by",
)
# Two of them are also script URLs a vendor puts into ORDINARY pages (Cloudflare's JavaScript detection snippet, the
# DataDome tag): on a page with text of its own they say who protects the site, not that we were turned away.
_SCRIPT_MARKERS = frozenset({"challenge-platform", "datadome"})
# What only a challenge page itself carries in its markup, for one that shows no words before its script runs.
_CHALLENGE_MARKUP = ("_cf_chl_opt", "/orchestrate/chl_page", "/orchestrate/managed", "cf-browser-verification")
_WALL_TEXT_MAX = 600                    # visible characters past which a page is a page, whatever it loads
_WALL_PAGE_MAX = 120_000                # a challenge page is never a large document
# Comments and the elements whose content a reader never sees. Every branch ends at its closer or at the end of the
# input and no quantifier crosses a "<", so a page cannot make the scan quadratic.
_HIDDEN = re.compile(r"<!--.*?(?:-->|\Z)|<(script|style|template|svg)\b[^<>]*>.*?(?:</\1\s*>|\Z)", re.I | re.S)
_TAG = re.compile(r"<[^<>]*>")
_TITLE = re.compile(r"<title\b[^<>]*>([^<]*)", re.I)


async def _refuse_websocket(ws: Any) -> None:
    """The WebSocket route of every rendered page: the socket is never connected to its server. (Not a Worker's: see
    ``_install_route_guard``.)"""
    log.info("render: refused a WebSocket to %s", (urlparse(ws.url).hostname or "?")[:80])
    await ws.close()


def strip_hidden(html: str) -> str:
    """``html`` without its comments and without the content of script, style, template and svg elements. One linear
    pass of regular expressions, no parser: it runs on the event loop."""
    return _HIDDEN.sub(" ", html)


def visible_text(html: str) -> str:
    """Roughly what a reader of ``html`` sees, the title included, with runs of white space made one space."""
    return " ".join(html_text.unescape(_TAG.sub(" ", strip_hidden(html))).split())


def _says(marker: str, text: str) -> bool:
    """``marker`` as words of ``text``: "are you a robot" is not found in "are you a robot-integrator?"."""
    return re.search(re.escape(marker) + (r"(?![\w-])" if marker[-1].isalnum() else ""), text) is not None


def _wall_in_a_page(html: str) -> str:
    """The marker that makes an answered page a bot wall: said in the title or the visible text of a page with next to
    nothing else to say, or markup only a challenge page carries. "" for every page with text of its own."""
    if len(html) > _WALL_PAGE_MAX:
        return ""
    seen = visible_text(html).lower()
    if len(seen) >= _WALL_TEXT_MAX:
        return ""
    title = _TITLE.search(html)
    words = (html_text.unescape(title.group(1)).lower() + "\n" if title else "") + seen
    marker = next((m for m in _BLOCK_MARKERS if m != "access denied" and _says(m, words)), "")
    if marker:
        return marker
    low = html.lower()
    return next((m for m in _CHALLENGE_MARKUP if m in low), "")


def looks_blocked(status: int, html: str) -> str:
    """Why this response is a bot wall rather than a page, or '' if it is a page.

    Three cases. 401 and 403 are refusals already: a marker, or next to no body, makes them a wall. 429 and 502/503/504
    are "slow down" and "not just now" (RFC 9110, RFC 6585): a wall only when a challenge marker says so, else an HTTP
    error that may be asked again. Anything else was answered: only a page that shows nothing but the challenge is one."""
    low = html[:8000].lower()
    if status in {401, 403}:
        marker = next((m for m in _BLOCK_MARKERS if m in low), "")
        if marker or len(low) < 2500:
            return f"HTTP {status}" + (f" with a bot challenge ('{marker}')" if marker else "")
        return ""
    if status in {429, 502, 503, 504}:
        markers = [m for m in _BLOCK_MARKERS if m in low and (m != "access denied" or status in {429, 503})]
        if markers and len(html) <= _WALL_PAGE_MAX and len(visible_text(html)) >= _WALL_TEXT_MAX:
            markers = [m for m in markers if m not in _SCRIPT_MARKERS]
        return f"HTTP {status} with a bot challenge ('{markers[0]}')" if markers else ""
    marker = _wall_in_a_page(html)
    return f"a bot challenge page ('{marker}')" if marker else ""


# A header sent twice arrives from both HTTP clients joined with ", ".
READ_HEADERS = ("retry-after", "etag", "last-modified", "x-robots-tag", "tdm-reservation", "content-usage")


def read_headers(headers: Mapping[str, str]) -> dict[str, str]:
    """The headers of an answer the gateway reads, and no others. ``headers`` finds a name in lower case."""
    return {name: headers[name] for name in READ_HEADERS if name in headers}


@dataclass
class Fetched:
    status: int
    final_url: str
    html: str
    content_type: str = ""
    location: str = ""
    tier: str = "http"
    truncated: bool = False                               # the transfer was cut off at fetch_max_bytes
    extra_text: list[str] = field(default_factory=list)   # same-site XHR bodies captured while rendering
    # the response headers the gateway reads, lower-cased (``READ_HEADERS``): waiting, revalidation, AI-use preferences
    headers: dict[str, str] = field(default_factory=dict)


class ScrapingUnavailable(Exception):
    """A tier cannot run here (no browser installed, Scrapling missing). Never fatal to a run."""


class _RenderState:
    """What one render learned about itself, read back after Scrapling has returned: its hooks run inside a session
    that logs and swallows what they raise, so a hook that failed can only be noticed by what it did not set."""

    def __init__(self) -> None:
        self.guarded = False            # the route guard went onto this tab before it navigated
        self.too_large = False          # the page built a DOM no page of ours has any use for
        self.document: Any = None       # the main frame's last document response: the one Scrapling reads
        self.sealed = False             # inspect_page has judged that response: no main-frame navigation may replace it
        self.unread: tuple[int, str, str, dict[str, str]] | None = None    # status, url, type, headers of one not read


class _Unread(BaseException):
    """Raised from ``page_action`` to end Scrapling's fetch BEFORE it reads the page's answer. Scrapling catches
    ``Exception`` around every hook and then reads the body anyway, so only what a cancellation is — a BaseException —
    gets past it. Caught in :meth:`Scraper.browser`, never anywhere else."""


class EgressUnavailable(Exception):
    """The run's egress proxy could not carry a request — it was busy, or it failed — which says nothing about the
    site that was asked for. Not a refusal, and not the site's own answer."""


class SiteUnreachable(Exception):
    """Nobody is at this address: nothing takes the connection, or TLS failed before a word was exchanged (no https
    there, a certificate for another name). The site may still answer at its other address."""


# curl's numbers for the same: no such host, no connection, the TLS handshake, the certificate (4x), QUIC
_NEVER_CONNECTED = frozenset({6, 7, 35, 51, 60, 83, 91, 96})
_CONNECT_ANSWER = re.compile(r"CONNECT tunnel failed, response (\d{3})")      # what this run's proxy answered curl


class Scraper:
    """Owns the Scrapling sessions for one run. One browser per tier, a small tab pool each,
    started lazily — most runs never need the stealth browser and many never need any."""

    def __init__(self, settings: Settings, network_guard: Callable[[str], Awaitable[bool]]) -> None:
        self.s = settings
        self._guard = network_guard
        self._dynamic: Any = None
        self._stealthy: Any = None
        self._lock = asyncio.Lock()
        self._rotator: Any = None
        # every fetcher connects through this run's pinning proxy (phiuto.egress); started on first use
        self._egress: EgressProxy | None = None              # the curl tier's and robots.txt's
        self._egress_browser: EgressProxy | None = None      # Chromium's: its own budget of connections
        self._egress_lock = asyncio.Lock()
        # Keyed by the BROWSER (``id`` of its session), never by tier: a render or a watcher still holding a browser
        # that was already replaced must not reach its successor's profile, watcher or count (review 2026-10-06)
        self._profiles: dict[int, str] = {}                  # the browser's profile directory
        self._watchers: dict[int, asyncio.Task[None]] = {}
        self._inflight: dict[int, int] = {}                  # renders using the browser right now
        self._closed = False
        self._warned_unpinned = False
        # Names a page chooses are resolved here, for the gateway's pre-check, the route guard and the proxy alike:
        # one bounded lookup per name per run, so what the pre-check judged is what the proxy connects to
        self.resolver = Resolver()
        self._egress_resolver: Resolve | None = None       # None = ``self.resolver``; tests inject one

    # ── shared configuration ─────────────────────────────────────────────────

    @property
    def browser_user_agent(self) -> str:
        """A real engine string so sites serve real markup, with who we are appended — the
        convention every well-behaved crawler follows. Used by the honest render tier only."""
        return ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 "
                f"Safari/537.36 (compatible; {self.s.user_agent})")

    async def egress_proxy_url(self, kind: str = "http") -> str:
        """The URL of this run's pinning proxy for ``kind`` — ``"http"`` (curl, robots.txt) or ``"browser"`` — as
        ``http://127.0.0.1:<port>``, starting it on first call. Every connection it opens goes to an address the
        network guard approved at connect time."""
        async with self._egress_lock:
            if self._closed:
                raise ScrapingUnavailable("this scraper is closed")
            browser = kind == "browser"
            proxy = self._egress_browser if browser else self._egress
            if proxy is None:
                proxy = EgressProxy(self._address_allowed, resolver=self._egress_resolver or self.resolver.addresses,
                                    max_connections=_BROWSER_TIER_CONNECTIONS if browser else _HTTP_TIER_CONNECTIONS)
                if browser:
                    self._egress_browser = proxy
                else:
                    self._egress = proxy
                if any(os.environ.get(name, "").strip() for name in ("NO_PROXY", "no_proxy")):
                    # hosted and public mode refuse to boot with it (hosting.py); on a local machine it is the
                    # operator's own business, but the hosts it lists skip the connect-time check
                    log.warning("NO_PROXY is set: curl connects to the hosts it lists without the egress proxy, "
                                "so those fetches are not checked at connection time")
            return await proxy.start()

    def _proxies(self) -> list[EgressProxy]:
        return [proxy for proxy in (self._egress, self._egress_browser) if proxy is not None]

    async def _address_allowed(self, address: str, port: int) -> bool:
        """The proxy's policy: the network guard, asked about the resolved ADDRESS (and port) it would connect to.
        Read at call time, so a guard swapped in later is the one that decides."""
        host = f"[{address}]" if ":" in address else address
        return await self._guard(f"http://{host}:{port}/")

    def _host_port(self, url: str) -> tuple[str, int] | None:
        parsed = urlparse(url)
        try:
            return parsed.hostname or "", parsed.port or (443 if parsed.scheme == "https" else 80)
        except ValueError:
            return None

    def refusal_mark(self, url: str) -> int:
        """How many connections to this URL's host and port the proxy has refused so far. Take it before a request
        and pass it to :meth:`refused_by_egress` after, so a refusal is attributed to the request that met it — not
        to whichever request last asked for the same host."""
        target = self._host_port(url)
        return sum(proxy.refusals(*target) for proxy in self._proxies()) if target else 0

    def refused_by_egress(self, url: str, *, since: int = 0) -> bool:
        """Whether the proxy refused a connection to this URL's host AND port after ``since`` (a
        :meth:`refusal_mark`) — the port too, so a page whose own sub-resource on another port was refused is not
        mistaken for a refused page."""
        target = self._host_port(url)
        return target is not None and sum(proxy.refusals(*target) for proxy in self._proxies()) > since

    def _egress_verdict(self, headers: dict[str, str]) -> str:
        """What the proxy itself said in this response — ``refused``/``unreachable``/``busy``/``bad``/``error`` — or
        ``""``: the marker counts only with this run's secret in it, which no origin has."""
        marker = headers.get(REFUSED_HEADER.lower(), "")
        return next((said for said in (proxy.verdict(marker) for proxy in self._proxies()) if said), "")

    def _warn_unpinned(self) -> None:
        """Behind a proxy rotator (evasive tiers, local mode only: refused at boot when hosted) Scrapling allows no
        second proxy, so those connections are not pinned to an address the network guard approved."""
        if not self._warned_unpinned:
            self._warned_unpinned = True
            log.warning("a proxy rotator is in use: connections through it are not checked at connection time")

    def _proxy_rotator(self) -> Any:
        """``ProxyRotator`` — evasive tiers only. Rotating exit IPs exists to defeat per-IP
        blocking; an honest client has one address and accepts being refused."""
        if self._rotator is None and self.s.stealth_proxies:
            from scrapling.fetchers import ProxyRotator
            self._rotator = ProxyRotator(self.s.stealth_proxies)
        return self._rotator

    async def _install_route_guard(self, page: Any, sealed: Callable[[], bool] | None = None) -> None:
        """``page_setup``: runs before navigation. Aborts any request — document, redirect target
        the browser re-requests, or sub-resource — whose host is loopback, private or link-local. Once ``sealed()``
        says so, every navigation of the main frame too (see ``browser``)."""
        from .gateway import DENY_HOSTS

        # A rendered page is a stranger's script running on Phiuto's address: besides what it may READ, it must not be
        # a way to SEND — a blind POST to a third party, or a flood of requests at one (security plan, egress-03). Per
        # render (this guard is registered afresh on every fetch): a request that changes state is allowed only to the
        # page's own site, and the number of requests, in all and to one host, is bounded.
        seen = {"site": "", "total": 0}
        per_host: dict[str, int] = {}

        async def on_route(route: Any) -> None:
            url = route.request.url
            if url.startswith(("data:", "blob:", "about:")):
                await route.fallback()
                return
            if str(getattr(route.request, "resource_type", "") or "") in _DROPPED_TYPES:
                await route.abort()                                 # never sent, so never counted against the caps
                return
            is_navigation = getattr(route.request, "is_navigation_request", None)
            if (sealed is not None and sealed() and callable(is_navigation) and is_navigation()
                    and route.request.frame == page.main_frame):
                # its answer would replace the one already judged, and be what Scrapling reads. "aborted": any other error
                # commits Chromium's error page in place of the document that was judged
                log.info("render: blocked a navigation of the page after it was judged")
                await route.abort("aborted")
                return
            # the deny-list by the host as a browser will say it: "linkedin.com." is linkedin.com, and Scrapling's own
            # blocked_domains compares the string
            host = (urlparse(url).hostname or "").lower().rstrip(".")
            site = isolated_site(host) if host else ""                # tenants of one platform are different sites
            method = str(getattr(route.request, "method", "GET") or "GET").upper()
            if not seen["site"] and site and callable(is_navigation) and is_navigation():
                seen["site"] = site                                  # the page the visitor asked for
            seen["total"] += 1
            per_host[host] = per_host.get(host, 0) + 1
            if host and registrable_domain(host) in DENY_HOSTS:
                log.info("render: blocked a request to a deny-listed host: %s", host[:80])
                await route.abort()
            elif method not in _SAFE_METHODS and site != seen["site"]:
                log.info("render: blocked a %s to another site: %s", method[:10], host[:80])
                await route.abort()
            elif seen["total"] > _RENDER_REQUESTS_MAX or per_host[host] > _RENDER_REQUESTS_PER_HOST_MAX:
                log.info("render: blocked a request past the per-render limit: %s", host[:80])
                await route.abort()
            elif await self._guard(url):
                await route.fallback()
            else:
                log.warning("render: blocked a request to a non-public address: %s", url[:120])
                await route.abort()
        # Registered on EVERY fetch, never "once per page": Scrapling calls ``page.unroute_all()`` each time it
        # hands out a pooled tab, so a guard registered once would be gone from every reused tab.
        await page.route("**/*", on_route)
        # WebSockets never reach `page.route` (Playwright documents it), so without a route of their own a
        # rendered page could open ws:// to a loopback or private address and read the answer into the DOM
        # (audit ssrf-03, reproduced 2026-09-29). Nothing Phiuto reads needs a live socket: every one of the PAGE's
        # is refused, public hosts included — a Worker's or SharedWorker's is not (Playwright routes only what a
        # page opens): for those the egress proxy is the barrier, which refuses every private address and leaves
        # public hosts on the web's ports reachable. Once per page: ``unroute_all`` (above) clears page routes, not
        # WebSocket routes, so this one survives a pooled tab's reuse.
        if not getattr(page, "_phiuto_ws_refused", False):
            await page.route_web_socket(lambda _url: True, _refuse_websocket)
            try:
                page._phiuto_ws_refused = True
            except Exception:       # a page that refuses attributes costs a duplicate route, not a failure
                log.debug("could not mark the page as websocket-refused", exc_info=True)
        # The second half of the Service Worker fix (see the module docstring). ``page.route``
        # above cannot see a worker's requests; an init script runs *before* the page's own
        # scripts, so the registration API is simply not there to call. The context option in
        # ``_browser_kwargs`` is the real barrier — this survives Scrapling changing how, or
        # whether, that option is passed through. Tabs are pooled and reused across fetches and
        # init scripts cannot be removed, hence the one-shot marker.
        if not getattr(page, "_phiuto_sw_blocked", False):
            await page.add_init_script("try { delete Navigator.prototype.serviceWorker; } catch (e) {}")
            try:
                page._phiuto_sw_blocked = True
            except Exception:       # a Playwright page that refuses attributes costs a duplicate, not a failure
                log.debug("could not mark the page as service-worker-blocked", exc_info=True)

    def _browser_kwargs(self, *, stealth: bool, egress: str = "") -> dict[str, Any]:
        from .gateway import DENY_HOSTS
        kwargs: dict[str, Any] = {
            "headless": True, "max_pages": self.s.render_tabs, "timeout": int(self.s.render_timeout_s * 1000),
            "network_idle": True, "load_dom": True, "retries": 1,
            "disable_resources": True,                  # no fonts, images, media: text is all we read
            "block_ads": True,                          # Scrapling's ~3,500-domain ad/tracker blocklist
            "blocked_domains": set(DENY_HOSTS),         # a rendered page must not pull social embeds either
            "page_setup": self._install_route_guard,
            "dns_over_https": self.s.dns_over_https,
            "extra_flags": list(_BROWSER_FLAGS),
        }
        if self.s.capture_xhr:
            kwargs["capture_xhr"] = self.s.capture_xhr
        if stealth:
            kwargs.update(solve_cloudflare=True, google_search=True, block_webrtc=True, hide_canvas=True)
            if self._proxy_rotator():
                kwargs["proxy_rotator"] = self._proxy_rotator()
        else:
            kwargs.update(google_search=False, useragent=self.browser_user_agent)
        # Every browser connection through the pinning proxy — except behind a proxy rotator (evasive tiers
        # only, refused on an internet-facing server), where Scrapling allows no second proxy.
        if egress and not (stealth and self._proxy_rotator()):
            kwargs["proxy"] = egress
        elif stealth and self._proxy_rotator():
            self._warn_unpinned()
        else:                           # no proxy and no rotator: a browser nothing pins — never launched
            raise ScrapingUnavailable("the browser has no egress proxy")
        # ``additional_args`` is merged into Playwright's *context* options by Scrapling
        # (scrapling/engines/_browsers/_base.py), after its own, so it is where a context option
        # belongs and it wins. Service workers are blocked there because a worker's requests never
        # reach `page.route` — see the module docstring. Scrapling's stealth session explicitly
        # sets them to "allow"; this overrides that, in both postures, because a bot wall is not
        # worth an open path to this machine's loopback.
        additional: dict[str, Any] = {"service_workers": "block", "accept_downloads": False}
        # Playwright launches Chromium with --no-sandbox unless told otherwise, so by default an
        # untrusted page is rendered with the renderer sandbox OFF. A hosted deployment that can
        # supply Playwright's seccomp profile and CAP_SYS_CHROOT turns it back on
        # (PHIUTO_CHROMIUM_SANDBOX=1, backend/DEPLOY.md). Off elsewhere: without that profile
        # Chromium refuses to start, and a run that cannot render is worse than one that can.
        if (self.s.extra or {}).get("chromium_sandbox") == "1" and not stealth:
            additional["chromium_sandbox"] = True
        # The browser gets an allowlisted environment (see _BROWSER_ENV), not this process's. ``env`` is a
        # LAUNCH option: with a proxy rotator Scrapling launches one browser and builds a context per
        # request, and Playwright's ``new_context`` rejects it — those sessions (evasive tiers only,
        # never internet-facing) keep the default.
        if not (stealth and self._proxy_rotator()):
            additional["env"] = {name: os.environ[name] for name in _BROWSER_ENV if name in os.environ}
        kwargs["additional_args"] = additional
        return kwargs

    # ── tier: http ───────────────────────────────────────────────────────────

    async def http(self, url: str, *, stealth: bool = False, validators: dict[str, str] | None = None) -> Fetched:
        """One hop, never following redirects: the gateway follows them itself so that every
        hop meets the same policy. ``impersonate=None`` and ``stealthy_headers=False`` are what
        make this tier honest — both are *on* by default in Scrapling. ``validators`` are the
        ``If-None-Match`` / ``If-Modified-Since`` headers of a copy already held (honest tier only)."""
        from curl_cffi.curl import CURL_WRITEFUNC_ERROR
        from scrapling.fetchers import AsyncFetcher
        cap = self.s.fetch_max_bytes
        body = bytearray()
        truncated = False

        def sink(chunk: bytes) -> int:
            """curl_cffi buffers and decodes the whole body before Scrapling returns, so this —
            libcurl's write callback — is the only place ``fetch_max_bytes`` can bite on the live
            path. ``CURL_WRITEFUNC_ERROR`` aborts the transfer, which is the point: the size of a body is
            chosen by the host we are fetching from. A short return does NOT: curl_cffi warns and reads on (0.16.3:
            all of a 100 MB body was sent past a 50 KB cap, and a gzip bomb inflated until the fetch timed out). It
            works for a chunked response too, where there is no Content-Length to believe."""
            nonlocal truncated
            if len(body) >= cap:
                truncated = True
                return CURL_WRITEFUNC_ERROR
            body.extend(chunk)          # not ``+=``: that would rebind, and ``body`` is a closure
            return len(chunk)

        kwargs: dict[str, Any] = {"timeout": self.s.fetch_timeout_s, "retries": 1, "follow_redirects": False,
                                  "content_callback": sink}
        if stealth:
            kwargs.update(impersonate="chrome", stealthy_headers=True, http3=self.s.http3)
            if self._proxy_rotator():
                kwargs["proxy_rotator"] = self._proxy_rotator()
                self._warn_unpinned()
        else:
            kwargs.update(impersonate=None, stealthy_headers=False, headers={
                "User-Agent": self.s.user_agent, "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
                "Accept-Language": "en,sv;q=0.8,*;q=0.5", **(validators or {})})
        if "proxy_rotator" not in kwargs:
            kwargs["proxy"] = await self.egress_proxy_url()
        mark = self.refusal_mark(url)
        try:
            page = await AsyncFetcher.get(url, **kwargs)
            status, final_url, raw_headers = page.status, page.url, page.headers
        except Exception as exc:        # an https CONNECT the proxy refused surfaces as a curl error
            if self.refused_by_egress(url, since=mark):
                raise connect_refused(url) from exc
            answered = getattr(exc, "response", None)
            status = int(getattr(answered, "status_code", 0) or 0)
            # The head had arrived when the sink stopped at the cap, or when the body broke off or did not decode: the
            # answer is what the head says, and only a page (2xx) needs the rest of its body
            if not status or not (truncated or status >= 300):
                proxy_said = _CONNECT_ANSWER.search(str(exc))
                if proxy_said and proxy_said.group(1) != "502":         # busy: ours, not the site's
                    raise EgressUnavailable(f"the egress proxy could not carry this request ({proxy_said.group(1)})") from exc
                if not status and getattr(exc, "code", 0) in _NEVER_CONNECTED:
                    raise SiteUnreachable(type(exc).__name__) from exc
                raise
            final_url, raw_headers = answered.url, answered.headers
        headers = {str(k).lower(): str(v) for k, v in dict(raw_headers or {}).items()}
        verdict = self._egress_verdict(headers)         # plain http: the proxy's own answer, not the origin's
        if verdict == "refused":
            raise connect_refused(url)
        if verdict == "unreachable":
            raise SiteUnreachable("no connection")
        if verdict:
            raise EgressUnavailable(f"the egress proxy could not carry this request ({verdict})")
        raw_type = headers.get("content-type", "")
        # A Content-Length past the cap is the cheap half of the same answer: some servers send it
        # and then the body, and the abort above may land a chunk later than the declaration.
        declared = headers.get("content-length", "").strip()
        if declared.isdigit() and int(declared) > cap:
            truncated = True
        # ``content_callback`` replaces libcurl's write buffer, so ``page.html_content`` is empty
        # and the bytes are ours to decode
        html = decode_page(bytes(body), raw_type)
        return Fetched(status=int(status), final_url=str(final_url or url), html=html,
                       content_type=raw_type.split(";")[0].strip().lower(),
                       location=headers.get("location", ""), truncated=truncated,
                       tier="stealth_http" if stealth else "http",
                       headers=read_headers(headers))

    # ── tiers: render, stealth ───────────────────────────────────────────────

    async def _session(self, *, stealth: bool) -> Any:
        async with self._lock:
            if self._closed:
                raise ScrapingUnavailable("this scraper is closed")
            attr = "_stealthy" if stealth else "_dynamic"
            if getattr(self, attr) is None:
                egress = "" if (stealth and self._proxy_rotator()) else await self.egress_proxy_url("browser")
                # a directory of its own, so what a page writes to disk (IndexedDB, Cache Storage, OPFS) can be
                # measured — and the browser killed — when it passes the bound
                profile = tempfile.mkdtemp(prefix="phiuto-chromium-")
                starting: asyncio.Future[None] | None = None
                try:
                    from scrapling.fetchers import AsyncDynamicSession, AsyncStealthySession
                    session = (AsyncStealthySession if stealth else AsyncDynamicSession)(
                        **self._browser_kwargs(stealth=stealth, egress=egress), user_data_dir=profile)
                    starting = asyncio.ensure_future(session.start())
                    await asyncio.shield(starting)        # a cancel must not stop a start halfway: see _end_start
                except BaseException as exc:      # a cancel during the start included: the profile must not outlive it
                    try:
                        if starting is not None:
                            await _end_start(session, starting)
                    finally:
                        shutil.rmtree(profile, ignore_errors=True)
                    if not isinstance(exc, Exception):
                        raise
                    if isinstance(exc, ScrapingUnavailable):
                        raise
                    raise ScrapingUnavailable(
                        f"the browser tier could not start ({type(exc).__name__}: {exc}). "
                        "Run `uv run scrapling install` once to download Chromium.") from exc
                setattr(self, attr, session)
                self._profiles[id(session)] = profile
                self._watchers[id(session)] = asyncio.create_task(self._watch_profile(attr, session, profile))
            return getattr(self, attr)

    async def _watch_profile(self, attr: str, session: Any, profile: str) -> None:
        """Kill the browser when what its pages have written to disk passes the bound: a profile is a page's to fill
        (measured: 309 MB of IndexedDB in 8 s), and /tmp is shared by every run in the container."""
        try:
            while True:
                await asyncio.sleep(_PROFILE_POLL_S)
                if await asyncio.to_thread(_tree_size, profile) > _PROFILE_MAX_BYTES:
                    log.warning("render: a page filled the browser's profile past %d MB; the browser is closed",
                                _PROFILE_MAX_BYTES // (1024 * 1024))
                    await self._discard(attr, session)
                    return
        except asyncio.CancelledError:
            raise
        except Exception:
            log.debug("watching the browser profile failed", exc_info=True)

    async def _discard(self, attr: str, session: Any) -> None:
        """End a browser that must not be used again — a page that will not finish, a profile past its bound — and
        let the next render start a fresh one. Bounded: a browser that will not close is abandoned. Only THIS browser's
        entries are touched, and its profile is removed even when the close is cancelled — the watchdog cancels exactly
        the runs whose browser will not close, and then nothing else would remove it."""
        if getattr(self, attr) is session:
            setattr(self, attr, None)
        watcher = self._watchers.pop(id(session), None)
        if watcher is not None and watcher is not asyncio.current_task():
            watcher.cancel()
        try:
            await asyncio.wait_for(session.close(), _CLOSE_TIMEOUT_S)
        except Exception:               # a browser that already died, or will not close, must not mask the result
            log.debug("discarding the %s browser failed", attr, exc_info=True)
        finally:
            profile = self._profiles.pop(id(session), "")
            if profile:
                shutil.rmtree(profile, ignore_errors=True)

    async def browser(self, url: str, *, stealth: bool = False) -> Fetched:
        """``render`` runs the page's JavaScript in real Chromium. ``stealth`` additionally uses
        Scrapling's patched browser and solves Cloudflare challenges."""
        session = await self._session(stealth=stealth)
        attr = "_stealthy" if stealth else "_dynamic"
        mark = self.refusal_mark(url)
        state = _RenderState()
        cap = self.s.fetch_max_bytes
        listening: list[tuple[Any, Callable[[Any], None]]] = []

        async def guard_page(page: Any) -> None:
            await self._install_route_guard(page, sealed=lambda: state.sealed)

            def on_response(response: Any) -> None:
                # the test Scrapling's own listener makes for the response it reads (``_base.py``), on the same events
                request = response.request
                if (request.resource_type == "document" and request.is_navigation_request()
                        and request.frame == page.main_frame):
                    state.document = response
            page.on("response", on_response)
            listening.append((page, on_response))
            state.guarded = True

        async def inspect_page(page: Any) -> None:
            """After load, before Scrapling reads the page: its answer is judged first, and Scrapling is stopped before
            it reads one that is not a page this tier is for, or is larger than one (``_judge_document``) — the guard is
            sealed first, and what is still loading stopped, so the answer judged is the answer Scrapling would read.

            Then a page that built more than any page of ours has a use for is emptied (reading 64 MB through the
            DevTools protocol took 97 s and 3 GB of this process). Measured in an ISOLATED world (``_measure_dom``), not
            the page's: a script in the page's own world can redefine ``getElementsByTagName`` and ``textContent`` and
            report whatever it likes (security plan egress-02). Both fail CLOSED: a page that cannot be judged or measured
            is not read (``Scrapling`` logs and swallows an exception here, which used to mean the guard was skipped)."""
            state.sealed = True
            try:
                await _stop_loading(page)
                verdict, media, headers = await _judge_document(state.document, cap)
            except Exception:
                log.warning("render: the page's answer could not be judged; it is not read", exc_info=True)
                raise _Unread
            if verdict != "read":
                state.too_large = verdict == "too_large"
                state.unread = (int(getattr(state.document, "status", 0) or 0), str(page.url or url), media, headers)
                raise _Unread
            try:
                nodes, chars = await _measure_dom(page, _DOM_SIZE_JS, empty=False)
            except Exception:
                log.warning("render: the DOM could not be measured; the page is not used", exc_info=True)
                nodes, chars = _DOM_NODES_MAX + 1, 0
            if nodes > _DOM_NODES_MAX or chars > 2 * cap:
                state.too_large = True
                try:
                    # leave the document: a script that watches its own <html> and puts it back (a MutationObserver) undoes
                    # any emptying done in place, and Scrapling would then read all of it
                    await asyncio.wait_for(page.goto("about:blank"), 5.0)
                except Exception:
                    log.warning("render: could not leave the oversized page; emptying it in place", exc_info=True)
                    try:
                        await _measure_dom(page, _DOM_EMPTY_JS, empty=True)
                    except Exception:
                        log.warning("render: the oversized DOM could not be emptied", exc_info=True)
        self._inflight[id(session)] = self._inflight.get(id(session), 0) + 1
        try:
            try:
                # ``page.content()`` and ``page.evaluate`` have no timeout of their own: a page that spins after it has
                # loaded would hold the run — and, hosted, a slot of the server — until the process restarts
                page = await asyncio.wait_for(session.fetch(url, page_setup=guard_page, page_action=inspect_page),
                                              self.s.render_timeout_s + _RENDER_GRACE_S)
            except _Unread:
                page = None                     # inspect_page stopped Scrapling before it read the page's answer
            except asyncio.TimeoutError:
                await self._discard(attr, session)
                raise
            except Exception as exc:
                if self.refused_by_egress(url, since=mark):
                    raise connect_refused(url) from exc
                # The tab or its browser died, or the page left the tab mid-navigation (a page that keeps navigating itself
                # aborts the NEXT goto on a pooled tab, so an innocent company's render would fail for it): in either case
                # the pool would keep handing the tab out, so the next render starts a fresh browser instead.
                await self._discard(attr, session)
                raise
        finally:
            for tab, listener in listening:     # a pooled tab outlives the render
                try:
                    tab.remove_listener("response", listener)
                except Exception:
                    log.debug("could not remove the response listener", exc_info=True)
            # One browser per render, never reused: a page can leave its tab mid-navigation, or state in the profile,
            # and the next company's render would inherit it. Renders in flight at the same moment share the browser,
            # so the last one out ends it — the last one on THIS browser: a render still running on one already replaced
            # says nothing about its successor.
            left = self._inflight.pop(id(session)) - 1
            if left:
                self._inflight[id(session)] = left
            elif getattr(self, attr) is session:
                await self._discard(attr, session)
        if not state.guarded:                   # Scrapling logs a failed page_setup and navigates anyway
            raise ScrapingUnavailable("the route guard was not installed on this tab; the page is not used")
        if page is None:
            if state.unread is None:
                raise ScrapingUnavailable("the page's answer could not be judged; the page is not used")
            status, final_url, media, headers = state.unread
            if self._egress_verdict(headers) == "refused":         # the proxy's refusal page is text/plain
                raise connect_refused(url)
            # what the http tier would call not_html (its content type says so) or, past the cap, too_large
            return Fetched(status=status, final_url=final_url, html="", content_type=media,
                           tier="stealth" if stealth else "render", truncated=state.too_large,
                           headers=read_headers(headers))
        # the navigation itself answered with the proxy's refusal page: its marker, with this run's secret in it
        headers = {str(k).lower(): str(v) for k, v in dict(getattr(page, "headers", None) or {}).items()}
        if self._egress_verdict(headers) == "refused":
            raise connect_refused(url)
        if state.too_large:
            return Fetched(status=int(getattr(page, "status", 200) or 200), final_url=str(getattr(page, "url", url) or url),
                           html="", content_type="text/html", tier="stealth" if stealth else "render", truncated=True)
        extra: list[str] = []
        for xhr in list(getattr(page, "captured_xhr", None) or [])[:6]:
            body = getattr(xhr, "body", b"") or b""
            extra.append(body.decode("utf-8", "replace")[:20000] if isinstance(body, (bytes, bytearray)) else str(body)[:20000])
        return Fetched(status=page.status, final_url=str(page.url), html=str(page.html_content or ""),
                       content_type="text/html", tier="stealth" if stealth else "render", extra_text=extra,
                       headers=read_headers(headers))

    def shutdown(self) -> None:
        """Everything that listens or watches, ended NOW and without an await. A teardown can be cancelled at any
        await (the watchdog does exactly that to a run whose browser will not close), and what is still open then
        stays until the process ends: so this is the first thing ``aclose`` does, and the gateway may call it alone."""
        self._closed = True             # a fetch still in flight must not start a browser or a proxy nobody will close
        for proxy in self._proxies():
            proxy.shutdown()
        for watcher in self._watchers.values():
            watcher.cancel()
        self._watchers.clear()

    async def aclose(self) -> None:
        self.shutdown()
        for attr in ("_dynamic", "_stealthy"):
            session, _ = getattr(self, attr), setattr(self, attr, None)
            if session is not None:
                try:
                    await asyncio.wait_for(session.close(), _CLOSE_TIMEOUT_S)
                except Exception:       # closing a browser that already died must not mask the run's result
                    log.debug("closing %s failed", attr, exc_info=True)
        for profile in self._profiles.values():
            shutil.rmtree(profile, ignore_errors=True)
        self._profiles.clear()
        self._egress = self._egress_browser = None


async def _end_start(session: Any, starting: asyncio.Future[None]) -> None:
    """End a browser whose ``start`` did not come back — a cancel (the start runs shielded, so it has gone on) or its
    own failure. Scrapling stops the Playwright driver its start launched only on an Exception, and its ``close`` does
    nothing for a session that never finished starting: cancelled halfway, the driver and its Chromium ran on, Chromium
    wrote the profile again after it was removed, and ``asyncio.run`` hung in its shutdown on the driver's tasks
    (2026-10-07, real Chromium cancelled at 0.6 s and 0.8 s). So the start is let finish, within the bound every close
    here has, and the browser is closed whole; one that will not finish starting is interrupted and its driver stopped."""
    try:
        if not starting.done():
            await asyncio.wait({starting}, timeout=_CLOSE_TIMEOUT_S)     # waits; never cancels what it waits for
        if starting.done() and not starting.cancelled() and starting.exception() is None:
            await asyncio.wait_for(session.close(), _CLOSE_TIMEOUT_S)
            return
        if not starting.done():
            starting.cancel()
            await asyncio.wait({starting}, timeout=1.0)
        driver = getattr(session, "playwright", None)           # None when Scrapling's own failure path stopped it
        if driver is not None:
            await asyncio.wait_for(driver.stop(), _CLOSE_TIMEOUT_S)
    except Exception:                   # a browser that will not close must not mask why it did not start
        log.debug("ending a browser that did not start failed", exc_info=True)


async def _judge_document(response: Any, cap: int) -> tuple[str, str, dict[str, str]]:
    """Whether Scrapling may read ``response`` — the main frame's last document, the one it reads — as ``(verdict, media
    type, headers)``, the verdict ``read``, ``too_large`` or ``unread``. Only headers and the size the browser counted are
    looked at: the body stays in the browser.

    Scrapling reads the DOM (``page.content()``, which ``inspect_page`` measures) when the raw Content-Type contains
    "html", and otherwise the BODY — ``response.body()``, all of it, into this process, where no DOM measure reaches: a
    comment before the root element is in the body and in no element (16 MB of it cost this process 1 GB, 2026-10-07).
    So an answer that is not a document (text, JSON, a PDF, a download) is never read — the browser tier is for JavaScript
    shells — and one whose body Scrapling would read (XML or SVG, no Content-Type at all, "TEXT/HTML") only when the
    browser counted it under the cap. Not a compressed one: its size once decoded is not known until it is read."""
    headers = {str(k).lower(): str(v) for k, v in (await response.all_headers()).items()}
    raw = headers.get("content-type", "")
    media = raw.split(";")[0].strip().lower()
    if media and "html" not in media and media not in ("application/xml", "text/xml") and not media.endswith("+xml"):
        return "unread", media, headers
    if "html" in raw:                   # exactly Scrapling's test, case and all
        return "read", media, headers
    if headers.get("content-encoding", "").strip().lower() not in ("", "identity"):
        return "unread", media, headers
    size = (await asyncio.wait_for(response.request.sizes(), 5.0)).get("responseBodySize", -1)
    return ("read" if 0 <= size <= cap else "too_large"), media, headers


async def _stop_loading(page: Any) -> None:
    """Cancel every navigation and fetch of ``page`` still under way, through the DevTools protocol (the page's own
    ``window.stop`` is whatever it made it): a navigation that left before the route guard was sealed could still answer,
    and its answer, never judged, would be the one Scrapling reads. A page caught between two documents answers "not
    attached to an active page" (on a busy machine, one render in ten of a page that never stops navigating), so it is
    asked again, on a new session: the sealed guard lets it begin no further navigation."""
    for left in reversed(range(_STOP_TRIES)):
        session = await page.context.new_cdp_session(page)
        try:
            await session.send("Page.stopLoading")
            return
        except Exception:
            if not left:
                raise
        finally:
            try:
                await asyncio.wait_for(session.detach(), 2.0)
            except Exception:           # a session whose page already closed
                log.debug("could not detach the stopping session", exc_info=True)
        await asyncio.sleep(_STOP_AGAIN_S)


async def _measure_dom(page: Any, function: str, *, empty: bool) -> tuple[int, int]:
    """Run ``function`` (an arrow function returning ``[nodes, characters]``) in an isolated JavaScript world of the page's
    main frame, through the DevTools protocol. An isolated world has its own copies of the language's built-ins and its own
    wrappers of the DOM, so nothing the page assigned to ``Document.prototype`` or ``Node.prototype`` is seen there, while
    the DOM it reads is the page's own. Raises when the answer is not two numbers."""
    session = await page.context.new_cdp_session(page)
    try:
        tree = await session.send("Page.getFrameTree")
        world = await session.send("Page.createIsolatedWorld", {"frameId": tree["frameTree"]["frame"]["id"],
                                                                  "worldName": "phiuto-guard"})
        answer = await session.send("Runtime.evaluate", {"expression": f"({function})()", "returnByValue": True,
                                                         "contextId": world["executionContextId"]})
    finally:
        try:
            # bounded: a renderer that is spinning answers nothing, and a detach waited on without a limit would hold the
            # cancellation that is supposed to end this render
            await asyncio.wait_for(session.detach(), 2.0)
        except Exception:               # a session whose page already closed, or a renderer that will not answer
            log.debug("could not detach the measuring session", exc_info=True)
    if answer.get("exceptionDetails"):
        raise ScrapingUnavailable("the DOM measurement threw")
    value = (answer.get("result") or {}).get("value")
    if (not isinstance(value, list) or len(value) != 2
            or not all(isinstance(n, (int, float)) and not isinstance(n, bool) for n in value)):
        raise ScrapingUnavailable("the DOM measurement did not answer two numbers")
    return int(value[0]), int(value[1])


def _tree_size(path: str) -> int:
    """Bytes under ``path`` (what a page has written into a browser profile)."""
    total = 0
    stack = [path]
    while stack:
        try:
            with os.scandir(stack.pop()) as entries:
                for entry in entries:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(entry.path)
                        else:
                            total += entry.stat(follow_symlinks=False).st_size
                    except OSError:
                        continue
        except OSError:
            continue
    return total


def connect_refused(url: str) -> Exception:
    """What the gateway already answers ``gateway_refused`` to: the name passed its check, but an address it
    resolved to AT CONNECTION TIME is not public (DNS rebinding, or a name that changed mid-run)."""
    from .gateway import GatewayRefused     # here: gateway imports this module
    return GatewayRefused(f"resolves to a non-public address at connection time: {urlparse(url).hostname or '?'}")


async def is_public_network_target(url: str, cache: dict[str, bool],
                                   resolve: Callable[[str], Awaitable[list[str]]] | None = None) -> bool:
    """The SSRF half of the gateway's policy, for requests a *browser* makes on its own —
    sub-resources have no deny-list, but they may never reach a private address, and only on the web's ports
    (the egress proxy asks this about every connection, CONNECT tunnels included). ``resolve`` is the run's
    :class:`~phiuto.resolve.Resolver` (a bounded lookup of its own, not the server's default executor)."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if not host:
        return False
    try:
        port = parsed.port
    except ValueError:              # a port out of range, or not a number
        return False
    if port is not None and port not in _WEB_PORTS:
        return False
    if host in cache:
        return cache[host]
    ok = True
    try:
        ok = is_public_address(host.strip("[]"))
    except ValueError:
        if host == "localhost" or host.endswith((".local", ".internal", ".localhost")):
            ok = False
        else:
            try:
                addresses = await (resolve or Resolver().addresses)(host)
                ok = all(is_public_address(address) for address in addresses)
            except OSError:
                return False        # a lookup that failed is not a verdict on the name: the next request asks again
    if len(cache) < _GUARD_CACHE_MAX:
        cache[host] = ok
    return ok


# NAT64 embeds an IPv4 address in an IPv6 one. ``ipaddress`` calls 64:ff9b::a9fe:a9fe "global", yet
# on a host with a NAT64 route it *is* 169.254.169.254 — the cloud metadata service.
# Only the /96 keeps the IPv4 address in the low 32 bits; the local-use 64:ff9b:1::/48 lays it out differently
# (RFC 6052 §2.2) and is outside global unicast, so it is refused as a whole.
_NAT64 = (ipaddress.ip_network("64:ff9b::/96"),)


# The only IPv6 space that holds public hosts: global unicast. The standard library's ``is_global`` is
# a list of ranges somebody marked private, so what it leaves out reads as public — the IPv4-compatible
# ``::a.b.c.d`` (``::169.254.169.254`` is the cloud metadata address), the IPv4-translated
# ``::ffff:0:a.b.c.d`` and site-local ``fec0::/10`` all came out "global". An allowlist by prefix cannot
# be walked around by a range nobody listed.
_GLOBAL_UNICAST_V6 = ipaddress.ip_network("2000::/3")
# Public addresses that are a cloud host's own service, reached from inside it: Azure's WireServer/DNS. Everything
# else of that kind (169.254.169.254, 100.100.100.200, fd00:ec2::254) sits in a range refused already. An operator on
# another provider whose host has such an address adds it here.
_PROVIDER_ADDRESSES = frozenset({ipaddress.ip_address("168.63.129.16")})


def is_public_address(literal: str) -> bool:
    """One definition of "an address the engine may talk to", shared by the gateway and the browser
    route guard: globally routable, not multicast, and — when it wraps an IPv4 address (v4-mapped,
    NAT64) — judged by the address inside. An IPv6 address outside global unicast (``2000::/3``) is
    never public. Raises ``ValueError`` when ``literal`` is not an IP."""
    addr = ipaddress.ip_address(literal)
    mapped = getattr(addr, "ipv4_mapped", None)
    if mapped is not None:
        addr = mapped
    elif isinstance(addr, ipaddress.IPv6Address):
        if any(addr in net for net in _NAT64):
            addr = ipaddress.IPv4Address(int(addr) & 0xFFFFFFFF)
        elif addr not in _GLOBAL_UNICAST_V6:
            return False
    return addr.is_global and not addr.is_multicast and addr not in _PROVIDER_ADDRESSES
