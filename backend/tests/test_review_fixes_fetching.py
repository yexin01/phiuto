"""The fetcher's manners (docs/adr/0027), four places where what the decision record says did not hold: a header
refusal after another crawler's line, a robots group matched one way for crawling and another for AI use, a long
``Retry-After`` forgotten with the run that heard it, and a page cache that held several times its cap.

No key, no network: ``httpx.MockTransport``, an injected clock and sleep."""

from __future__ import annotations

import asyncio

import httpx
import pytest

from phiuto import politeness
from phiuto.config import Settings
from phiuto.gateway import FetchResult, Gateway

AGENT = politeness.agent_token(Settings().user_agent)                  # "phiutodemo": what a site would name us by
TEXT = "Acme builds pumps and valves for industrial customers across the Nordics. " * 12
PAGE = f"<html><head><title>Acme</title></head><body><main><h1>Acme</h1><p>{TEXT}</p></main></body></html>"


def _fetch(gw: Gateway, *urls: str) -> list[FetchResult]:
    async def go():
        return [await gw.fetch(url) for url in urls]
    return asyncio.run(go())


# ── X-Robots-Tag lines arrive joined ─────────────────────────────────────────


@pytest.mark.parametrize("value,refused", [
    # "googlebot: noindex" and "noai" as two header lines, and the one line that reads the same: the cautious reading
    ("googlebot: noindex, noai", True),
    ("GoogleBot : NoIndex ,   NoAI ", True),
    ("otherbot: noindex, nofollow, noai", True),
    ("googlebot: noai, noai", True),
    ("noai, googlebot: noindex", True),
    ("PhiutoDemo :noai", True),
    # a refusal that names another crawler, and only that
    ("googlebot: noai", False),
    ("GoogleBot:  NoAI", False),
    ("googlebot: noai, otherbot: noindex", False),
    ("googlebot: noindex, otherbot: noai", False),
    ("otherbot: noindex, nofollow", False),
    ("unavailable_after: 25 Jun 2030 15:00:00 PST, max-snippet: -1", False),
])
def test_a_refusal_with_no_name_of_its_own_is_said_to_every_crawler(value, refused):
    assert politeness.header_refuses_ai({"x-robots-tag": value}, AGENT) is refused


@pytest.mark.parametrize("lines,refused", [
    (["googlebot: noindex", "noai"], True),
    (["noai", "googlebot: noindex"], True),
    (["googlebot: noai"], False),
    (["googlebot: noai", "otherbot: noindex"], False),
])
def test_separate_header_lines_as_the_gateway_receives_them(settings, store, lines, refused):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(200, text=PAGE,
                              headers=[("content-type", "text/html"), *(("x-robots-tag", line) for line in lines)])

    gw = Gateway(settings, store, transport=httpx.MockTransport(handler), trust_transport=True)
    [result] = _fetch(gw, "https://acme.example/")
    assert result.ok and result.ai_use == ("refused" if refused else "")
