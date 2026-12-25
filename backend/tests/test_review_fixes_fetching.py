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


# ── which robots.txt group speaks for us ─────────────────────────────────────


def _rules(robots: str) -> politeness.HostRules:
    rules = politeness.HostRules()
    rules.parse(robots.splitlines())
    return rules


def _group(name: str, *lines: str) -> str:
    return "\n".join([f"User-agent: {name}", *lines]) + "\n\n"


@pytest.mark.parametrize("name,ours", [
    ("Phiuto", True), ("PhiutoDemo", True), ("phiutodemo", True), ("*", True),
    ("otherbot", False), ("PhiutoDemoPro", False), ("PhiutoDemo/0.1", False),
])
def test_the_ai_refusal_of_a_group_applies_exactly_when_its_crawl_rules_do(name, ours):
    assert AGENT == "phiutodemo"                               # the names above are written against it
    rules = _rules(_group(name, "Content-Signal: ai-input=no", "Disallow: /private"))
    assert rules.can_fetch(Settings().user_agent, "https://acme.example/private") is not ours
    assert rules.ai_refused(AGENT, "https://acme.example/x") is ours


SAYS_NO, SAYS_NOTHING = "Content-Usage: ai-use=n", "Allow: /"


@pytest.mark.parametrize("groups,refused", [
    ([("*", SAYS_NO), ("Phiuto", SAYS_NOTHING)], False),            # a group that names us speaks, not "*"
    ([("*", SAYS_NOTHING), ("Phiuto", SAYS_NO)], True),
    ([("Phiuto", SAYS_NO), ("PhiutoDemo", SAYS_NOTHING)], False),   # the most specific of the names that apply
    ([("Phiuto", SAYS_NOTHING), ("PhiutoDemo", SAYS_NO)], True),
    ([("*", SAYS_NO), ("otherbot", SAYS_NOTHING)], True),
    ([("phiu", SAYS_NO), ("demo", SAYS_NOTHING)], True),            # two as specific: a refusal wins
    ([("phiu", SAYS_NOTHING), ("demo", SAYS_NO)], True),
])
def test_of_several_groups_that_apply_the_most_specific_speaks(groups, refused):
    for ordered in (groups, groups[::-1]):
        rules = _rules("".join(_group(name, line) for name, line in ordered))
        assert rules.ai_refused(AGENT, "https://acme.example/x") is refused


def test_a_refusal_in_a_group_for_the_short_name_is_on_the_fetched_page(settings, store):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=_group("Phiuto", "Content-Signal: ai-input=no", "Allow: /"),
                                  headers={"content-type": "text/plain"})
        return httpx.Response(200, text=PAGE, headers={"content-type": "text/html"})

    gw = Gateway(settings, store, transport=httpx.MockTransport(handler), trust_transport=True)
    [result] = _fetch(gw, "https://acme.example/")
    assert result.ok and result.ai_use == "refused"
