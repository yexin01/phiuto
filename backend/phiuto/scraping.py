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
import ipaddress
import logging
import os
import re
import shutil
import tempfile
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable
from urllib.parse import urlparse

from .config import Settings
from .egress import REFUSED_HEADER, EgressProxy, Resolve
from .resolve import Resolver
from .urls import registrable_domain

import scrapling.core.utils  # noqa: F401,E402 — imported first: Scrapling configures its logger on import

log = logging.getLogger("phiuto.scraping")
logging.getLogger("scrapling").setLevel(logging.WARNING)      # one INFO line per fetch is the ledger's job

# ``<meta charset=...>`` / ``<meta http-equiv=content-type ... charset=...>``: the fallback when a
# host sends no charset in the header, which is where curl_cffi's own detection used to step in.
_META_CHARSET = re.compile(rb"""charset\s*=\s*["']?\s*([A-Za-z0-9_.:+-]+)""", re.I)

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
_BROWSER_FLAGS = (*_WEBRTC_OFF, "--proxy-bypass-list=<-loopback>", "--disk-cache-size=33554432", "--media-cache-size=1")
_PROFILE_MAX_BYTES = 150 * 1024 * 1024      # what a rendered page may leave on disk (IndexedDB, Cache Storage, OPFS)
_PROFILE_POLL_S = 2.0
_RENDER_GRACE_S = 15.0                      # past render_timeout_s before a tab that will not finish is killed
_CLOSE_TIMEOUT_S = 8.0                      # a browser that will not close is abandoned, not waited for
_DOM_NODES_MAX = 300_000                    # a 2.5 MB page is about 60,000 elements; the browser tier is not larger
_DOM_SIZE_JS = ("() => [document.getElementsByTagName('*').length,"
                " (document.documentElement && document.documentElement.textContent || '').length]")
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


async def _refuse_websocket(ws: Any) -> None:
    """The WebSocket route of every rendered page: the socket is never connected to its server. (Not a Worker's: see
    ``_install_route_guard``.)"""
    log.info("render: refused a WebSocket to %s", (urlparse(ws.url).hostname or "?")[:80])
    await ws.close()


def looks_blocked(status: int, html: str) -> str:
    """Why this response is a bot wall rather than a page, or '' if it is a page."""
    low = html[:8000].lower()
    marker = next((m for m in _BLOCK_MARKERS if m in low), "")
    if status in {401, 403, 429, 503} and (marker or len(low) < 2500):
        return f"HTTP {status}" + (f" with a bot challenge ('{marker}')" if marker else "")
    if marker and len(low) < 6000 and marker != "access denied":
        return f"a bot challenge page ('{marker}')"
    return ""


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


class ScrapingUnavailable(Exception):
    """A tier cannot run here (no browser installed, Scrapling missing). Never fatal to a run."""


class _RenderState:
    """What one render learned about itself, read back after Scrapling has returned: its hooks run inside a session
    that logs and swallows what they raise, so a hook that failed can only be noticed by what it did not set."""

    def __init__(self) -> None:
        self.guarded = False            # the route guard went onto this tab before it navigated
        self.too_large = False          # the page built a DOM no page of ours has any use for


class EgressUnavailable(Exception):
    """The run's egress proxy could not carry a request — it was busy, or it failed — which says nothing about the
    site that was asked for. Not a refusal, and not the site's own answer."""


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
        self._profiles: dict[str, str] = {}                  # tier attribute -> the browser's profile directory
        self._watchers: dict[str, asyncio.Task[None]] = {}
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
        """What the proxy itself said in this response — ``refused``/``busy``/``bad``/``error`` — or ``""``: the
        marker counts only with this run's secret in it, which no origin has."""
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

    async def _install_route_guard(self, page: Any) -> None:
        """``page_setup``: runs before navigation. Aborts any request — document, redirect target
        the browser re-requests, or sub-resource — whose host is loopback, private or link-local."""
        from .gateway import DENY_HOSTS

        async def on_route(route: Any) -> None:
            url = route.request.url
            if url.startswith(("data:", "blob:", "about:")):
                await route.fallback()
                return
            # the deny-list by the host as a browser will say it: "linkedin.com." is linkedin.com, and Scrapling's own
            # blocked_domains compares the string
            host = (urlparse(url).hostname or "").lower().rstrip(".")
            if host and registrable_domain(host) in DENY_HOSTS:
                log.info("render: blocked a request to a deny-listed host: %s", host[:80])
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

    async def http(self, url: str, *, stealth: bool = False) -> Fetched:
        """One hop, never following redirects: the gateway follows them itself so that every
        hop meets the same policy. ``impersonate=None`` and ``stealthy_headers=False`` are what
        make this tier honest — both are *on* by default in Scrapling."""
        from scrapling.fetchers import AsyncFetcher
        cap = self.s.fetch_max_bytes
        body = bytearray()
        truncated = False

        def sink(chunk: bytes) -> int:
            """curl_cffi buffers and decodes the whole body before Scrapling returns, so this —
            libcurl's write callback — is the only place ``fetch_max_bytes`` can bite on the live
            path. Returning short aborts the transfer, which is the point: the size of a body is
            chosen by the host we are fetching from. It works for a chunked response too, where
            there is no Content-Length to believe."""
            nonlocal truncated
            if len(body) >= cap:
                truncated = True
                return 0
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
                "Accept-Language": "en,sv;q=0.8,*;q=0.5"})
        if "proxy_rotator" not in kwargs:
            kwargs["proxy"] = await self.egress_proxy_url()
        mark = self.refusal_mark(url)
        try:
            page = await AsyncFetcher.get(url, **kwargs)
        except Exception as exc:        # an https CONNECT the proxy refused surfaces as a curl error
            if self.refused_by_egress(url, since=mark):
                raise connect_refused(url) from exc
            raise
        headers = {str(k).lower(): str(v) for k, v in dict(page.headers or {}).items()}
        verdict = self._egress_verdict(headers)         # plain http: the proxy's own answer, not the origin's
        if verdict == "refused":
            raise connect_refused(url)
        if verdict:
            raise EgressUnavailable(f"the egress proxy could not carry this request ({verdict})")
        raw_type = headers.get("content-type", "")
        # A Content-Length past the cap is the cheap half of the same answer: some servers send it
        # and then the body, and the abort above may land a chunk later than the declaration.
        declared = headers.get("content-length", "").strip()
        if declared.isdigit() and int(declared) > cap:
            truncated = True
        # ``content_callback`` replaces libcurl's write buffer, so ``page.html_content`` is empty
        # and the bytes are ours to decode. Header charset first, then the document's own
        # declaration, then UTF-8 — the order a browser uses.
        charset = raw_type.partition("charset=")[2].split(";")[0].strip().strip("\"'")
        if not charset:
            declared_charset = _META_CHARSET.search(bytes(body[:4096]))
            charset = declared_charset.group(1).decode("ascii", "replace") if declared_charset else "utf-8"
        try:
            html = bytes(body).decode(charset, "replace")
        except (LookupError, TypeError):
            html = bytes(body).decode("utf-8", "replace")
        return Fetched(status=int(page.status), final_url=str(page.url or url), html=html,
                       content_type=raw_type.split(";")[0].strip().lower(),
                       location=headers.get("location", ""), truncated=truncated,
                       tier="stealth_http" if stealth else "http")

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
                try:
                    from scrapling.fetchers import AsyncDynamicSession, AsyncStealthySession
                    session = (AsyncStealthySession if stealth else AsyncDynamicSession)(
                        **self._browser_kwargs(stealth=stealth, egress=egress), user_data_dir=profile)
                    await session.start()
                except Exception as exc:
                    shutil.rmtree(profile, ignore_errors=True)
                    if isinstance(exc, ScrapingUnavailable):
                        raise
                    raise ScrapingUnavailable(
                        f"the browser tier could not start ({type(exc).__name__}: {exc}). "
                        "Run `uv run scrapling install` once to download Chromium.") from exc
                setattr(self, attr, session)
                self._profiles[attr] = profile
                self._watchers[attr] = asyncio.create_task(self._watch_profile(attr, session, profile))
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
        let the next render start a fresh one. Bounded: a browser that will not close is abandoned."""
        if getattr(self, attr) is session:
            setattr(self, attr, None)
        profile = self._profiles.pop(attr, "")
        watcher = self._watchers.pop(attr, None)
        if watcher is not None and watcher is not asyncio.current_task():
            watcher.cancel()
        try:
            await asyncio.wait_for(session.close(), _CLOSE_TIMEOUT_S)
        except Exception:               # a browser that already died, or will not close, must not mask the result
            log.debug("discarding the %s browser failed", attr, exc_info=True)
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

        async def guard_page(page: Any) -> None:
            await self._install_route_guard(page)
            state.guarded = True

        async def inspect_page(page: Any) -> None:
            """After load, before Scrapling reads the DOM: a page that built more than any page of ours has a use for
            is emptied first (reading 64 MB through the DevTools protocol took 97 s and 3 GB of this process)."""
            nodes, chars = await page.evaluate(_DOM_SIZE_JS)
            if nodes > _DOM_NODES_MAX or chars > 2 * cap:
                state.too_large = True
                await page.evaluate("() => document.documentElement.replaceChildren()")
        try:
            # ``page.content()`` and ``page.evaluate`` have no timeout of their own: a page that spins after it has
            # loaded would hold the run — and, hosted, a slot of the server — until the process restarts
            page = await asyncio.wait_for(session.fetch(url, page_setup=guard_page, page_action=inspect_page),
                                          self.s.render_timeout_s + _RENDER_GRACE_S)
        except asyncio.TimeoutError:
            await self._discard(attr, session)
            raise
        except Exception as exc:
            if self.refused_by_egress(url, since=mark):
                raise connect_refused(url) from exc
            if type(exc).__name__ == "TargetClosedError":       # the tab or its browser died: the pool keeps handing it out
                await self._discard(attr, session)
            raise
        if not state.guarded:                   # Scrapling logs a failed page_setup and navigates anyway
            raise ScrapingUnavailable("the route guard was not installed on this tab; the page is not used")
        # the navigation itself answered with the proxy's refusal page: its marker, with this run's secret in it
        if self._egress_verdict({str(k).lower(): str(v) for k, v in dict(getattr(page, "headers", None) or {}).items()}) == "refused":
            raise connect_refused(url)
        if state.too_large:
            return Fetched(status=int(getattr(page, "status", 200) or 200), final_url=str(getattr(page, "url", url) or url),
                           html="", content_type="text/html", tier="stealth" if stealth else "render", truncated=True)
        extra: list[str] = []
        for xhr in list(getattr(page, "captured_xhr", None) or [])[:6]:
            body = getattr(xhr, "body", b"") or b""
            extra.append(body.decode("utf-8", "replace")[:20000] if isinstance(body, (bytes, bytearray)) else str(body)[:20000])
        return Fetched(status=page.status, final_url=str(page.url), html=str(page.html_content or ""),
                       content_type="text/html", tier="stealth" if stealth else "render", extra_text=extra)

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
