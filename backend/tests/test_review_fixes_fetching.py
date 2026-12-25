"""The fetcher's manners (docs/adr/0027), four places where what the decision record says did not hold: a header
refusal after another crawler's line, a robots group matched one way for crawling and another for AI use, a long
``Retry-After`` forgotten with the run that heard it, and a page cache that held several times its cap.

No key, no network: ``httpx.MockTransport``, an injected clock and sleep."""

from __future__ import annotations

import asyncio
import dataclasses
import gc
import tracemalloc

import httpx
import pytest

from phiuto import gateway as gateway_module, politeness
from phiuto.config import Settings
from phiuto.gateway import FetchResult, Gateway
from phiuto.scraping import Fetched
from phiuto.store import Store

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


# ── a long Retry-After is the process's, not one run's ───────────────────────

_real_sleep = asyncio.sleep


class _Clock:
    """The gateway's clock and sleep, under the test's hand."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float, result=None):
        self.now += seconds
        await _real_sleep(0)
        return result


@pytest.fixture
def clock(monkeypatch) -> _Clock:
    held = _Clock()
    monkeypatch.setattr(gateway_module, "_now", held)
    monkeypatch.setattr(gateway_module.asyncio, "sleep", held.sleep)
    return held


class _Names:
    async def addresses(self, host: str, port: int | None = None) -> list[str]:
        return ["93.184.216.34"]


def _live(settings, store, transport) -> Gateway:
    """The gateway as a live run has it, politeness and memory on, over a mock transport."""
    gw = Gateway(settings, store, transport=transport)
    gw.resolver = _Names()                          # type: ignore[assignment]
    return gw


def _busy_web(*, on: str, retry_after: str = "3600"):
    """A site that answers its first request for ``on`` with a 429 naming ``retry_after``, and is well afterwards.
    Returns the transport and the (host, path) of everything asked of it."""
    asked: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        first = not any(path == on for _host, path in asked)
        asked.append((request.url.host, request.url.path))
        if request.url.path == on and first:
            return httpx.Response(429, text="slow down",
                                  headers={"content-type": "text/html", "retry-after": retry_after})
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(200, text=PAGE, headers={"content-type": "text/html"})

    return httpx.MockTransport(handler), asked


def _other_workspace(settings, tmp_path) -> tuple[Settings, Store]:
    theirs = dataclasses.replace(settings, data_dir=tmp_path / "theirs")
    theirs.data_dir.mkdir()
    return theirs, Store(theirs.db_path)


@pytest.mark.parametrize("same_workspace", [True, False])
def test_the_next_run_waits_too_whoever_it_is_for(settings, store, tmp_path, clock, same_workspace):
    transport, asked = _busy_web(on="/page1")
    [first] = _fetch(_live(settings, store, transport), "https://busy.example/page1")
    assert first.status == 429
    later_settings, later_store = (settings, store) if same_workspace else _other_workspace(settings, tmp_path)
    later = _live(later_settings, later_store, transport)
    told: list[dict] = []
    later.on_fetch = told.append
    before = len(asked)

    async def go():
        waiting = await later.fetch("https://busy.example/page2")
        clock.now += politeness.REST_MAX_S + 1
        return waiting, await later.fetch("https://busy.example/page2")
    waiting, served = asyncio.run(go())
    assert (waiting.outcome, waiting.transient, waiting.detail) == (
        "gateway_refused", True, "this site asked us to wait before asking again")
    # it is only a delay: no refusal by rule, no slower pace, and the answer is not kept once the time has passed
    assert told[0]["outcome"] == "error" and later.refused == 0 and later._slow == {}
    assert served.ok and [path for _host, path in asked[before:] if path != "/robots.txt"] == ["/page2"]


def test_a_wait_named_on_robots_txt_delays_another_run_and_is_no_refusal_by_rule(settings, store, tmp_path, clock):
    transport, asked = _busy_web(on="/robots.txt", retry_after="600")
    [first] = _fetch(_live(settings, store, transport), "https://busy.example/a")
    assert first.outcome == "robots_refused" and first.transient
    theirs, their_store = _other_workspace(settings, tmp_path)
    other = _live(theirs, their_store, transport)

    async def go():
        waiting = await other.fetch("https://busy.example/a")
        during = list(asked)
        clock.now += 601
        return waiting, during, await other.fetch("https://busy.example/a")
    waiting, during, served = asyncio.run(go())
    assert (waiting.outcome, waiting.transient) == ("gateway_refused", True) and other.refused == 0
    assert during == [("busy.example", "/robots.txt")] and served.ok


def test_the_rest_keeps_only_the_site_and_the_time_is_capped_and_is_dropped_once_passed(settings, store, clock):
    def rest(host: str, retry_after: str) -> None:
        transport, _asked = _busy_web(on="/a", retry_after=retry_after)
        _fetch(_live(settings, store, transport), f"https://{host}/a")

    rest("www.long.example", "999999")
    rest("short.example", "30")
    assert gateway_module._SITE_REST == {"long.example": clock.now + politeness.REST_MAX_S,
                                         "short.example": clock.now + 30.0}
    clock.now += 31
    rest("third.example", "60")
    assert sorted(gateway_module._SITE_REST) == ["long.example", "third.example"]


def test_a_site_that_asked_us_to_wait_is_not_opened_in_a_browser_either(settings, store, clock):
    class Scripted:
        def __init__(self) -> None:
            self.resolver, self.rendered = _Names(), 0

        async def http(self, url, *, stealth=False):
            gw._heed(url, 429, {"retry-after": "600"})           # another request to the site was told to wait meanwhile
            return Fetched(status=200, final_url=url, html="<a><b>tiny</b></a>", content_type="text/html")

        async def browser(self, url, *, stealth=False):
            self.rendered += 1
            return Fetched(status=200, final_url=url, html=PAGE, content_type="text/html", tier="render")

    async def allowed(url: str) -> bool:
        return True

    scraper = Scripted()
    gw = Gateway(settings, store, scraper=scraper)              # type: ignore[arg-type]
    gw._robots_allows = allowed                                 # type: ignore[method-assign]
    [result] = _fetch(gw, "https://busy.example/")
    assert result.ok and result.tier == "http" and scraper.rendered == 0


# ── what a browser may add to an answer ──────────────────────────────────────


class _Rendering:
    """A site whose plain answer is an empty JavaScript shell, and whose answer to the browser is ``rendered``."""

    def __init__(self, rendered: Fetched) -> None:
        self.resolver, self.rendered = _Names(), rendered

    async def http(self, url, *, stealth=False):
        return Fetched(status=200, final_url=url, html="<div id=root></div><script src=a.js></script>", content_type="text/html")

    async def browser(self, url, *, stealth=False):
        return dataclasses.replace(self.rendered, final_url=url, content_type="text/html", tier="render")


def _rendered(settings, store, status: int, html: str, **headers: str) -> tuple[Gateway, FetchResult]:
    async def allowed(url: str) -> bool:
        return True
    gw = Gateway(settings, store, scraper=_Rendering(Fetched(status=status, final_url="", html=html, headers=headers)))  # type: ignore[arg-type]
    gw._robots_allows = allowed                                 # type: ignore[method-assign]
    return gw, _fetch(gw, "https://shell.example/")[0]


@pytest.mark.parametrize("status", [401, 404, 429, 500, 503])
def test_an_error_the_browser_was_given_never_replaces_the_page_that_was_answered(settings, store, clock, status):
    """"You have sent too many requests" has more words than an empty shell: it was kept as the company's website for a
    day, and the company judged on it."""
    error = "<h1>Sorry</h1>" + "<p>You have sent too many requests in a short time. Please try again later.</p>" * 40
    gw, page = _rendered(settings, store, status, error)
    assert page.tier == "http" and page.status == 200 and "requests" not in page.html
    assert "requests" not in store.get_payload("https://shell.example/")["body"] and gw.renders == 1


def test_what_the_browsers_answer_asks_of_the_next_visit_is_kept(settings, store, clock):
    gw, _page = _rendered(settings, store, 429, PAGE, **{"retry-after": "600"})
    assert _fetch(gw, "https://shell.example/team")[0].detail == gateway_module._ASKED_TO_WAIT


def test_a_page_rendered_after_all_carries_its_own_answers_word_on_ai_use(settings, store, clock):
    assert _rendered(settings, store, 200, PAGE)[1].tier == "render"
    assert _rendered(settings, Store(settings.data_dir / "other.sqlite3"), 200, PAGE,
                     **{"x-robots-tag": "noai"})[1].ai_use == "refused"


# ── robots.txt as Windows editors save it ────────────────────────────────────


@pytest.mark.parametrize("encoding", ["utf-8-sig", "utf-16"])
def test_a_byte_order_mark_does_not_hide_the_first_rules_of_robots_txt(settings, store, encoding):
    """Left on, it makes the first line "\\ufeffUser-agent: *", a directive nobody knows, and the whole group is dropped:
    every page of the site was allowed, and its word on AI use lost, for this run and, remembered, for the next ones."""
    rules = "User-agent: *\r\nDisallow: /private\r\nContent-Signal: ai-input=no\r\n".encode(encoding)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, content=rules, headers={"content-type": "text/plain"})
        return httpx.Response(200, text=PAGE, headers={"content-type": "text/html"})
    for _run in ("the rules as they are read", "the rules as they are remembered"):
        private, public = _fetch(_live(settings, store, httpx.MockTransport(handler)),
                                 "https://site.example/private/staff", "https://site.example/")
        assert private.detail == "disallowed by robots.txt" and public.ai_use == "refused"


# ── the run's page cache holds what its cap says ─────────────────────────────

_SHAPES = {
    "links": "".join(f'<ul><li><a href="/p{i}">Produkt {i} med en längre beskrivning av pumpar</a></li></ul>\n'
                     for i in range(300)),
    "prose": "".join(f"<p>{'Vi tillverkar pumpar och ventiler för industrin. ' * 8}{i}</p>\n" for i in range(75)),
    # mostly scripts, one word that is not ASCII: the database keeps a UTF-8 copy on the string it is given
    "scripts": f"<script>var settings = '{'y' * 30_000}';</script><p>Välkommen till Acme</p>",
}


@pytest.mark.parametrize("shape", sorted(_SHAPES))
def test_the_pages_a_run_holds_stay_within_the_cap_parsed_copies_included(settings, store, monkeypatch, shape):
    """Only the body was counted; the parsed page kept on the same object is several times its size."""
    cap = 1024 * 1024
    monkeypatch.setattr(gateway_module, "_RUN_CACHE_BYTES", cap)
    body = f"<html><body><main>{_SHAPES[shape]}</main></body></html>"

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path.startswith("/old"):                  # held under both addresses
            return httpx.Response(301, headers={"location": request.url.path.replace("old", "new")})
        return httpx.Response(200, text=body, headers={"content-type": "text/html"})

    gw = Gateway(settings, store, transport=httpx.MockTransport(handler), trust_transport=True)

    async def read() -> None:                   # keeps no result: what stays in memory is what the gateway holds
        for n in range(40):
            assert (await gw.fetch(f"https://acme.example/{'old' if n % 9 == 0 else 'page'}{n}")).ok

    tracemalloc.start()
    try:
        asyncio.run(read())
        gc.collect()
        before = tracemalloc.get_traced_memory()[0]
        gw._run_cache.clear()
        gc.collect()
        held = before - tracemalloc.get_traced_memory()[0]
    finally:
        tracemalloc.stop()
    assert cap / 3 < held <= cap * 1.25, f"{held / cap:.2f} times the cap"
