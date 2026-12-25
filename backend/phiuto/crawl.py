"""``site.crawl`` on Scrapling's Spider framework — a bounded, polite crawl of ONE site.

Used for the seller's own website, where coverage is worth paying for: the customers and case
studies two clicks deep are the exclusion list *and* the lookalike seed, and a keyword-mapped
fetch of a handful of top-level pages misses them.

The spider fetches outside :class:`phiuto.gateway.Gateway`, so the policy is restated as spider
configuration rather than assumed:

* the start URL has already been fetched **through the gateway** (SSRF rules, deny-list, robots),
  and the crawl is confined to that one registrable domain (``allowed_domains`` + ``LinkExtractor``);
* ``robots_txt_obey = True`` — Scrapling honours ``Disallow``, ``Crawl-delay`` and ``Request-rate``;
* the session is the **honest** one: ``impersonate=None``, ``stealthy_headers=False``, our own
  User-Agent; it follows no redirect itself (``follow_redirects=False``): a redirect's target is asked for
  like any link, so the domain filter and robots.txt apply to it. (curl's ``"safe"`` mode judges the connected
  peer, which behind the run's egress proxy is the proxy: it refused every redirect.)
* ``allows`` (:meth:`phiuto.gateway.Gateway.permits`) is asked about every address before it is queued: the
  gateway's policy, and robots.txt read as the gateway reads it — Scrapling takes a redirected or failing
  robots.txt for "everything is allowed";
* AutoThrottle backs off on its own when the site slows or refuses; concurrency per domain is 2;
* hard caps on pages and on depth. A crawl that cannot finish inside them stops and reports.
"""

from __future__ import annotations

import logging
import re
from typing import Any, AsyncGenerator, Awaitable, Callable
from urllib.parse import urljoin, urlparse

from scrapling.fetchers import FetcherSession
from scrapling.spiders import LinkExtractor, Spider

from .context import PAGE_KINDS

# which links to follow first: the pages that tell us what is sold, to whom, and who already bought
_PRIORITY = {"customers": 90, "product": 80, "industries": 75, "about": 70, "pricing": 60, "news": 30, "partners": 25,
             "team": 20, "careers": 10, "contact": 5}
_SKIP = re.compile(r"/(tag|tags|category|author|page|wp-json|feed|cart|checkout|login|account|search)(/|$)|[?&](s|q|page|replytocom)=", re.I)
_EXTENSIONS = ["pdf", "jpg", "jpeg", "png", "gif", "svg", "webp", "zip", "doc", "docx", "xls", "xlsx", "ppt", "pptx",
               "mp4", "mp3", "ics", "xml", "json", "css", "js", "woff", "woff2", "ico"]
_REDIRECTS = {301, 302, 303, 307, 308}
_MAX_REDIRECTS = 5          # in a row, as the gateway follows them


def link_priority(url: str) -> int:
    segments = [s for s in urlparse(url).path.lower().strip("/").split("/") if s]
    best = 0
    for kind, words in PAGE_KINDS.items():
        if any(seg == w or seg.startswith(w + "-") or seg.endswith("-" + w) for seg in segments for w in words):
            best = max(best, _PRIORITY.get(kind, 0))
    return best - 3 * len(segments)          # shallow pages first within a kind


class SiteSpider(Spider):
    """One site, breadth-first by usefulness, until ``max_pages`` or ``max_depth``."""

    name = "phiuto-site"
    robots_txt_obey = True
    concurrent_requests = 4
    concurrent_requests_per_domain = 2
    download_delay = 0.4
    autothrottle_enabled = True
    autothrottle_start_delay = 0.5
    autothrottle_max_delay = 8.0
    max_blocked_retries = 0                  # a refusal is an answer; the honest session does not argue
    logging_level = logging.WARNING

    def __init__(self, start_url: str, domain: str, *, user_agent: str, max_pages: int = 20, max_depth: int = 2,
                 timeout_s: float = 14.0, politeness_s: float | None = None, proxy: str = "",
                 allows: Callable[[str], Awaitable[bool]] | None = None) -> None:
        self._allows = allows
        self.start_urls = [start_url]
        # the engine matches on netloc, port included — so the start URL's own netloc is allowed too
        self.allowed_domains = {domain, urlparse(start_url).netloc.lower()}
        if politeness_s is not None:
            self.download_delay = politeness_s
            self.autothrottle_enabled = politeness_s > 0
        self._user_agent, self._timeout, self._proxy = user_agent, timeout_s, proxy
        self._max_pages, self._max_depth = max_pages, max_depth
        self._links = LinkExtractor(allow_domains=[domain], deny_extensions=_EXTENSIONS)
        self.collected = 0
        super().__init__()

    def configure_sessions(self, manager: Any) -> None:
        # ``proxy``: the run's egress proxy (Scraper.egress_proxy_url), so a name of the seller's that changes its answer
        # between the gateway's check and the spider's connection is refused like on every other path
        manager.add("honest", FetcherSession(
            proxy=self._proxy or None,
            impersonate=None, stealthy_headers=False, follow_redirects=False, timeout=self._timeout, retries=1,
            headers={"User-Agent": self._user_agent, "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
                     "Accept-Language": "en,sv;q=0.8,*;q=0.5"}), default=True)

    async def parse(self, response: Any) -> AsyncGenerator[Any, None]:
        if self.collected >= self._max_pages:
            return
        headers = {str(name).lower(): str(value) for name, value in dict(response.headers or {}).items()}
        content_type = headers.get("content-type", "").lower()
        if int(response.status) in _REDIRECTS:
            meta = response.meta or {}
            target = urljoin(str(response.url), headers.get("location", ""))
            hops = int(meta.get("redirects", 0))
            if (headers.get("location") and hops < _MAX_REDIRECTS and not _SKIP.search(target)
                    and await self._may_ask(target)):
                depth = int(meta.get("depth", 0))
                yield response.follow(target, priority=link_priority(target),
                                      meta={"depth": depth, "redirects": hops + 1})
            return
        if int(response.status) != 200 or (content_type and "html" not in content_type):
            return
        self.collected += 1
        yield {"url": str(response.url), "status": int(response.status), "html": response.html_content or ""}
        depth = int((response.meta or {}).get("depth", 0))
        if depth >= self._max_depth or self.collected >= self._max_pages:
            if self.collected >= self._max_pages:
                self.pause()                  # enough: stop scheduling, let in-flight requests land
            return
        links = [u for u in self._links.extract(response) if not _SKIP.search(u)]
        for url in sorted(set(links), key=link_priority, reverse=True)[: self._max_pages * 2]:
            if await self._may_ask(url):
                yield response.follow(url, priority=link_priority(url), meta={"depth": depth + 1, "redirects": 0})

    async def _may_ask(self, url: str) -> bool:
        if urlparse(url).scheme not in {"http", "https"}:
            return False
        return self._allows is None or await self._allows(url)


async def crawl_site(start_url: str, domain: str, *, user_agent: str, max_pages: int = 20, max_depth: int = 2,
                     timeout_s: float = 14.0, politeness_s: float | None = None, proxy: str = "",
                     allows: Callable[[str], Awaitable[bool]] | None = None) -> list[dict[str, Any]]:
    """Run the spider inside the caller's event loop and return ``[{url, status, html}, …]``."""
    spider = SiteSpider(start_url, domain, user_agent=user_agent, max_pages=max_pages, max_depth=max_depth,
                        timeout_s=timeout_s, politeness_s=politeness_s, proxy=proxy, allows=allows)
    pages: list[dict[str, Any]] = []
    # Drain the stream to its end — never `break` out of it. Scrapling resets a ContextVar in the
    # generator's cleanup, and closing it early from outside raises. The spider stops itself:
    # `parse` calls pause() at the cap and in-flight requests are allowed to land.
    async for item in spider.stream():
        if len(pages) < max_pages:
            pages.append(item)
    return pages
