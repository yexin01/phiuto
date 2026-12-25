"""The fetcher's manners (docs/adr/0027): what counts as a bot wall, asking again, conditional requests, one read of
one URL, waiting without holding a slot, remembering a host, and a site's published word about AI use.

No key, no network: ``httpx.MockTransport``, an injected clock and sleep, and for the spider a server on loopback."""

from __future__ import annotations

import asyncio
import dataclasses
import http.server
import socket
import socketserver
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from types import SimpleNamespace

import httpx
import pytest

from phiuto import config, gateway as gateway_module, politeness, qualify
from phiuto.config import Settings
from phiuto.context import Ctx
from phiuto.crawl import crawl_site
from phiuto.gateway import FetchResult, Gateway
from phiuto.models import Company, Rejected
from phiuto.qualify import _add_from_sitemap, _fetch_gave_out, assess_company
from phiuto.scraping import Fetched, Scraper, looks_blocked
from phiuto.store import Store

_real_sleep = asyncio.sleep
TEXT = "Acme builds pumps and valves for industrial customers across the Nordics. " * 12
PAGE = f"<html><head><title>Acme</title></head><body><main><h1>Acme</h1><p>{TEXT}</p></main></body></html>"
AGENT = "phiutodemo"


def _page(body: str = PAGE, status: int = 200, **headers: str) -> httpx.Response:
    return httpx.Response(status, text=body, headers={"content-type": "text/html", **{
        name.replace("_", "-"): value for name, value in headers.items()}})


def _web(routes, robots: str | None = None):
    """A transport over ``routes`` (path -> response, or a function of the request), and the paths asked of it."""
    asked: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            asked.append("/robots.txt")
            if callable(robots):
                return robots(request)
            return httpx.Response(404) if robots is None else httpx.Response(200, text=robots,
                                                                            headers={"content-type": "text/plain"})
        asked.append(request.url.path)
        answer = routes.get(request.url.path, _page("<p>gone</p>", 404))
        return answer(request) if callable(answer) else httpx.Response(
            answer.status_code, content=answer.content, headers=answer.headers)

    return httpx.MockTransport(handler), asked


def _pages(asked: list[str]) -> list[str]:
    return [path for path in asked if path != "/robots.txt"]


def _offline(settings, store, transport) -> Gateway:
    return Gateway(settings, store, transport=transport, trust_transport=True)


class _Clock:
    """The gateway's clock and sleep, under the test's hand."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float, result=None):
        self.slept.append(seconds)
        self.now += seconds
        await _real_sleep(0)
        return result


class _Names:
    """A resolver that answers every name with one public address, or raises what it was given."""

    def __init__(self, error: BaseException | None = None) -> None:
        self.error, self.asked = error, 0

    async def addresses(self, host: str, port: int | None = None) -> list[str]:
        self.asked += 1
        if self.error is not None:
            raise self.error
        return ["93.184.216.34"]


@pytest.fixture
def clock(monkeypatch) -> _Clock:
    held = _Clock()
    monkeypatch.setattr(gateway_module, "_now", held)
    monkeypatch.setattr(gateway_module.asyncio, "sleep", held.sleep)
    monkeypatch.setattr(gateway_module, "_DOMAIN_LAST_SENT", {})
    return held


def _live(settings, store, transport, names: _Names | None = None) -> Gateway:
    """The gateway as a live run has it — politeness, waiting and memory on — over a mock transport."""
    gw = Gateway(settings, store, transport=transport)
    gw.resolver = names or _Names()                          # type: ignore[assignment]
    return gw


def _fetch(gw: Gateway, *urls: str) -> list[FetchResult]:
    async def go():
        return [await gw.fetch(url) for url in urls]
    return asyncio.run(go())


# ── what a bot wall is ───────────────────────────────────────────────────────


@pytest.mark.parametrize("html", [
    f"<body><p>{TEXT}</p><script src='/cdn-cgi/challenge-platform/scripts/jsd/main.js'></script></body>",
    "<body><h1>Acme</h1><p>Pumps.</p><script src='/cdn-cgi/challenge-platform/scripts/jsd/main.js'></script></body>",
    f"<body><p>{TEXT}</p><script src='https://js.datadome.co/tags.js'></script></body>",
    "<body><p>Are you a robot-integrator? Talk to us.</p></body>",
    "<body><p>Acme</p><!-- just a moment --><script>var t = 'verify you are human'</script></body>",
    f"<title>Acme</title><body><p>{TEXT}</p><p>We protect you against unusual traffic.</p></body>",
])
def test_a_page_with_words_of_its_own_is_not_a_wall_for_what_it_loads_or_mentions(html):
    assert looks_blocked(200, html) == ""


@pytest.mark.parametrize("status,html", [
    (200, "<title>Just a moment...</title><body>Checking your browser before accessing.</body>"),
    (200, "<html><body><script>window._cf_chl_opt={cvId:'3'}</script></body></html>"),
    (200, "<html><body><h1>Verify you are human</h1></body></html>"),
    (403, ""),
    (429, "<title>Just a moment...</title>"),
    (503, "<title>Attention Required! | Cloudflare</title>"),
])
def test_a_challenge_page_is_still_a_wall(status, html):
    assert looks_blocked(status, html)


@pytest.mark.parametrize("status", [429, 502, 503, 504])
def test_a_busy_or_failing_server_is_not_a_bot_wall(status):
    assert looks_blocked(status, "<html><body><h1>Service Unavailable</h1></body></html>") == ""
    assert looks_blocked(status, "") == ""


def test_a_page_of_openers_that_never_close_is_judged_in_one_pass():
    assert looks_blocked(200, "<script " * 14_000) == "" and looks_blocked(200, "<!--" * 25_000) == ""


# ── asking again ─────────────────────────────────────────────────────────────


@pytest.mark.parametrize("value,seconds", [
    ("120", 120.0), ("0", 0.0), ("5, 5", 5.0), ("", None), ("soon", None), ("-5", None),
    ("Thu, 31 Dec 2026 23:59:30 GMT", 30.0), ("Thu, 31 Dec 2020 23:59:30 GMT", 0.0),
])
def test_retry_after_is_read_as_seconds_or_as_a_date(value, seconds):
    assert politeness.retry_after_s(value, datetime(2026, 12, 31, 23, 59, tzinfo=timezone.utc)) == seconds


@pytest.mark.parametrize("as_date", [False, True])
def test_a_429_is_asked_once_more_after_the_wait_it_names(settings, store, clock, as_date):
    # the date is made here, not when the tests are collected: a whole-suite run gets here minutes later
    header = format_datetime(datetime.now(timezone.utc) + timedelta(seconds=9), usegmt=True) if as_date else "3"
    calls: list[int] = []

    def answer(_request):
        calls.append(1)
        return _page("", 429, retry_after=header) if len(calls) == 1 else _page()
    transport, asked = _web({"/a": answer})
    [result] = _fetch(_live(settings, store, transport), "https://busy.example/a")
    assert result.ok and _pages(asked) == ["/a", "/a"] and sum(clock.slept) >= 2.5


def test_a_server_that_stays_unavailable_is_an_http_error_asked_twice(settings, store):
    transport, asked = _web({"/a": _page("<h1>Unavailable</h1>", 503)})
    gw = _offline(settings, store, transport)
    told: list[dict] = []
    gw.on_fetch = told.append
    [result] = _fetch(gw, "https://down.example/a")
    assert (result.outcome, result.status, result.detail, result.transient) == ("http_error", 503, "HTTP 503", True)
    assert _pages(asked) == ["/a", "/a"] and gw.blocked == 0 and told[-1]["outcome"] == "error"


def test_a_retry_that_cannot_be_made_leaves_the_first_answer_standing(settings, store):
    calls: list[int] = []

    def answer(request):
        calls.append(1)
        if len(calls) == 1:
            return _page("", 502)
        raise httpx.ConnectError("reset", request=request)
    transport, _asked = _web({"/a": answer})
    [result] = _fetch(_offline(settings, store, transport), "https://flaky.example/a")
    assert (result.outcome, result.status) == ("http_error", 502)


def test_asked_to_wait_a_long_time_the_site_is_left_alone_until_then(settings, store, clock):
    transport, asked = _web({"/a": _page("", 429, retry_after="120"), "/b": _page()})
    gw = _live(settings, store, transport)
    first, second, other = _fetch(gw, "https://slow.example/a", "https://slow.example/b", "https://other.example/b")
    assert first.outcome == "http_error" and _pages(asked) == ["/a", "/b"] and other.ok
    assert second.outcome == "gateway_refused" and second.transient and gw.refused == 0
    assert _fetch_gave_out(second) and not clock.slept
    clock.now += 121                                    # not remembered for the run: asked again once the time has passed
    assert _fetch(gw, "https://slow.example/b")[0].ok


def test_a_long_wait_named_on_robots_txt_is_kept_for_robots_txt_too(settings, store, clock):
    transport, asked = _web({"/a": _page(), "/b": _page()},
                            robots=lambda _r: httpx.Response(429, headers={"retry-after": "600"}))
    first, second = _fetch(_live(settings, store, transport), "https://slow.example/a", "https://slow.example/b")
    assert asked == ["/robots.txt"] and second.outcome == "robots_refused" and second.transient
    assert first.detail == "robots.txt could not be read (HTTP 429)"


def test_a_host_that_said_it_was_too_busy_is_asked_more_slowly_for_the_rest_of_the_run(settings, store, clock):
    calls: list[int] = []

    def answer(_request):
        calls.append(1)
        return _page("", 429) if len(calls) == 1 else _page()
    transport, _asked = _web({"/a": answer, "/b": _page(), "/c": _page()})
    gw = _live(dataclasses.replace(settings, per_domain_interval_s=1.0), store, transport)
    _fetch(gw, "https://busy.example/a")
    clock.slept.clear()
    assert all(r.ok for r in _fetch(gw, "https://busy.example/b", "https://busy.example/c"))
    assert clock.slept == [pytest.approx(2.0), pytest.approx(2.0)]
    pace = 1.0
    for _ in range(20):
        pace = politeness.slower(pace, 1.0)
    assert pace == politeness.SLOW_MAX_S


def test_retry_after_on_an_ordinary_answer_moves_the_sites_next_turn(settings, store, clock):
    transport, _asked = _web({"/a": _page(retry_after="7"), "/b": _page()})
    _fetch(_live(settings, store, transport), "https://calm.example/a", "https://calm.example/b")
    assert clock.slept == [pytest.approx(7.0)]


def test_rules_that_could_not_be_read_are_not_called_a_disallow(settings, store):
    transport, asked = _web({"/a": _page()}, robots=lambda _r: httpx.Response(503))
    [unread] = _fetch(_offline(settings, store, transport), "https://unwell.example/a")
    assert (unread.outcome, unread.detail, unread.transient) == (
        "robots_refused", "robots.txt could not be read (HTTP 503)", True)
    transport, _asked = _web({"/a": _page()}, robots="User-agent: *\nDisallow: /\n")
    [said_no] = _fetch(_offline(settings, store, transport), "https://closed.example/a")
    assert (said_no.detail, said_no.transient) == ("disallowed by robots.txt", False)
    assert _fetch_gave_out(unread) and not _fetch_gave_out(said_no) and _pages(asked) == []


@pytest.mark.parametrize("status,gave_out", [(429, True), (500, True), (503, True), (404, False), (410, False)])
def test_a_429_or_5xx_is_not_a_finding_about_the_company(status, gave_out):
    assert _fetch_gave_out(FetchResult(url="https://acme.example/", outcome="http_error", status=status)) is gave_out


@pytest.mark.parametrize("pattern_path,allowed", [
    ("/doc.pdf", False), ("/doc.pdf?page=2", True), ("/shop/basket", False), ("/shop/open/basket", True),
    ("/team-a/private", False), ("/team-a/public", True),
])
def test_robots_wildcard_end_anchor_and_longest_match(settings, store, pattern_path, allowed):
    """A regression guard: the matching is the standard library's, and it depends on the Python patch release."""
    robots = "User-agent: *\nDisallow: /*.pdf$\nDisallow: /shop\nAllow: /shop/open\nDisallow: /team*/private\n"
    transport, _asked = _web({}, robots=robots)
    gw = _offline(settings, store, transport)
    assert asyncio.run(gw.permits("https://acme.example" + pattern_path)) is allowed


# ── conditional requests ─────────────────────────────────────────────────────

MODIFIED = "Tue, 01 Dec 2026 10:00:00 GMT"


def _age(store: Store, hours: int = 48) -> str:
    old = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat(timespec="seconds")
    store.write("UPDATE payloads SET fetched_at=?", (old,))
    return old


def _versioned(sent: list[dict], state: dict):
    def answer(request):
        sent.append(dict(request.headers))
        if state.get("etag") and request.headers.get("if-none-match") == state["etag"]:
            return httpx.Response(304, headers=state.get("on_304", {}))
        headers = {"content-type": "text/html", **state.get("headers", {})}
        if state.get("etag"):
            headers.update({"etag": state["etag"], "last-modified": MODIFIED})
        return httpx.Response(200, text=state.get("body", PAGE), headers=headers)
    return answer


def test_a_stale_page_is_revalidated_and_a_304_refreshes_it_without_a_download(settings, store):
    sent: list[dict] = []
    transport, _asked = _web({"/a": _versioned(sent, {"etag": '"v1"'})})
    url = "https://acme.example/a"
    _fetch(_offline(settings, store, transport), url)
    old = _age(store)
    gw = _offline(settings, store, transport)
    told: list[dict] = []
    gw.on_fetch = told.append
    [again] = _fetch(gw, url)
    assert again.ok and again.revalidated and again.from_cache and again.html == PAGE and again.status == 200
    assert sent[-1]["if-none-match"] == '"v1"' and sent[-1]["if-modified-since"] == MODIFIED
    assert store.get_payload(url)["fetched_at"] > old and store.get_payload(url)["etag"] == '"v1"'
    assert (told[-1]["outcome"], told[-1]["meta"]) == ("cache_hit", {"revalidated": True})
    _fetch(_offline(settings, store, transport), url)
    assert len(sent) == 2                                                       # fresh again: nothing is asked


def test_a_changed_page_is_downloaded_and_a_page_without_validators_is_asked_for_plainly(settings, store):
    sent: list[dict] = []
    state = {"etag": '"v1"'}
    transport, _asked = _web({"/a": _versioned(sent, state)})
    url = "https://acme.example/a"
    _fetch(_offline(settings, store, transport), url)
    _age(store)
    state.update(etag='"v2"', body=PAGE.replace("pumps", "fans"))
    [changed] = _fetch(_offline(settings, store, transport), url)
    assert "fans" in changed.html and not changed.revalidated and store.get_payload(url)["etag"] == '"v2"'
    state.pop("etag")
    _age(store)
    _fetch(_offline(settings, store, transport), url)
    _age(store)
    _fetch(_offline(settings, store, transport), url)
    assert "if-none-match" not in sent[-1] and "if-modified-since" not in sent[-1]


def test_validators_are_sent_only_to_the_address_that_gave_them(settings, store):
    sent: list[dict] = []
    moved: list[dict] = []

    def old(request):
        moved.append(dict(request.headers))
        return httpx.Response(301, headers={"location": "/new"})
    transport, _asked = _web({"/old": old, "/new": _versioned(sent, {"etag": '"n"'})})
    _fetch(_offline(settings, store, transport), "https://acme.example/old")
    _age(store)
    [again] = _fetch(_offline(settings, store, transport), "https://acme.example/old")
    assert again.revalidated and again.final_url == "https://acme.example/new"
    assert "if-none-match" not in moved[-1] and sent[-1]["if-none-match"] == '"n"'


def test_a_refused_page_is_read_in_full_again_and_a_304_can_bring_a_reservation(settings, store):
    sent: list[dict] = []
    state: dict = {"etag": '"v1"', "headers": {"x-robots-tag": "noai"}}
    transport, _asked = _web({"/a": _versioned(sent, state)})
    url = "https://acme.example/a"
    assert _fetch(_offline(settings, store, transport), url)[0].ai_use == "refused"
    _age(store)
    state["headers"] = {}                                                       # withdrawn
    assert _fetch(_offline(settings, store, transport), url)[0].ai_use == ""
    assert "if-none-match" not in sent[-1]
    _age(store)
    state["on_304"] = {"tdm-reservation": "1"}
    [kept] = _fetch(_offline(settings, store, transport), url)
    assert kept.revalidated and kept.ai_use == "refused"


def test_a_workspace_written_before_the_validator_columns_gets_them(tmp_path):
    path = tmp_path / "old.sqlite3"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE payloads (url TEXT PRIMARY KEY, final_url TEXT, status INTEGER, content_type TEXT, "
                   "fetched_at TEXT, payload_hash TEXT, body TEXT, outcome TEXT)")
        db.execute("INSERT INTO payloads VALUES('https://a.example/','https://a.example/',200,'text/html',"
                   "'2026-12-01T00:00:00+00:00','','<p>old</p>','ok')")
    row = Store(path).get_payload("https://a.example/")
    assert (row["etag"], row["last_modified"], row["ai_use"], row["body"]) == ("", "", "", "<p>old</p>")


# ── one read of one URL, and no slot held while waiting ──────────────────────


def test_fetches_of_one_url_at_the_same_moment_are_one_request(settings, store):
    async def body():
        release, started = asyncio.Event(), []

        async def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/robots.txt":
                return httpx.Response(404)
            started.append(request.url.path)
            await release.wait()
            return _page()
        gw = _offline(settings, store, httpx.MockTransport(handler))
        tasks = [asyncio.create_task(gw.fetch("https://acme.example/a")) for _ in range(5)]
        for _ in range(50):
            await asyncio.sleep(0)
        tasks[0].cancel()                               # the one doing the reading gives up: another takes it on
        for _ in range(50):
            await asyncio.sleep(0)
        release.set()
        done = await asyncio.gather(*tasks[1:])
        return started, done, gw
    started, done, gw = asyncio.run(body())
    assert started == ["/a", "/a"] and all(r.ok for r in done) and gw.cache_hits == 3


def test_a_page_is_also_remembered_under_the_address_that_answered(settings, store):
    transport, asked = _web({"/old": httpx.Response(301, headers={"location": "/new"}), "/new": _page()})
    gw = _offline(settings, store, transport)
    [first] = _fetch(gw, "https://acme.example/old")
    [later] = _fetch(_offline(settings, store, transport), "https://acme.example/new")       # another run: the store
    assert later.from_cache and later.html == first.html and _pages(asked) == ["/old", "/new"]
    store.write("DELETE FROM payloads")
    [second] = _fetch(gw, "https://acme.example/new")                                        # this run: its own memory
    assert second.ok and second.url == "https://acme.example/new" and _pages(asked) == ["/old", "/new"]


def test_a_site_is_waited_for_without_holding_a_fetch_slot(settings, store, clock, monkeypatch):
    transport, _asked = _web({"/1": _page(), "/2": _page(), "/": _page()})
    one_slot = dataclasses.replace(settings, per_domain_interval_s=5.0, fetch_concurrency=1)

    async def body():
        turn = asyncio.Event()

        async def sleep(seconds, result=None):
            await turn.wait()
            clock.now += seconds
        monkeypatch.setattr(gateway_module.asyncio, "sleep", sleep)
        gw = _live(one_slot, store, transport)
        assert (await gw.fetch("https://a.example/1")).ok
        queued = asyncio.create_task(gw.fetch("https://a.example/2"))
        for _ in range(20):
            await _real_sleep(0)
        other = await asyncio.wait_for(gw.fetch("https://b.example/"), 5)
        waiting = not queued.done()
        turn.set()
        return other, waiting, await queued
    other, waiting, queued = asyncio.run(body())
    assert other.ok and waiting and queued.ok


def test_waiting_for_a_turn_does_not_count_against_the_fetch_deadline(settings, store, clock, monkeypatch):
    transport, _asked = _web({"/1": _page(), "/2": _page()})
    tight = dataclasses.replace(settings, per_domain_interval_s=1.0, fetch_timeout_s=0.5, render_timeout_s=0.0)

    async def sleep(seconds, result=None):
        await _real_sleep(2.0)                          # longer than the whole fetch may take (3 x 0.5 s)
        clock.now += seconds
    monkeypatch.setattr(gateway_module.asyncio, "sleep", sleep)
    results = _fetch(_live(tight, store, transport), "https://a.example/1", "https://a.example/2")
    assert [r.outcome for r in results] == ["ok", "ok"]


def test_the_run_cache_is_bounded_by_bytes_and_the_store_still_answers(settings, store, monkeypatch):
    monkeypatch.setattr(gateway_module, "_RUN_CACHE_BYTES", 3 * len(PAGE))
    transport, asked = _web({f"/{n}": _page() for n in range(8)})
    gw = _offline(settings, store, transport)
    _fetch(gw, *(f"https://acme.example/{n}" for n in range(8)))
    assert sum(len(r.html) for r in gw._run_cache.values()) <= 3 * len(PAGE) and len(gw._run_cache) < 8
    [first] = _fetch(gw, "https://acme.example/0")
    assert first.ok and first.from_cache and len(_pages(asked)) == 8


def test_an_answer_that_is_not_html_is_never_rendered(settings, store):
    class Scripted:
        def __init__(self, content_type: str) -> None:
            self.content_type, self.rendered, self.resolver = content_type, 0, _Names()

        async def http(self, url, *, stealth=False):
            return Fetched(status=200, final_url=url, html="<a><b>tiny</b></a>", content_type=self.content_type)

        async def browser(self, url, *, stealth=False):
            self.rendered += 1
            return Fetched(status=200, final_url=url, html=PAGE, content_type="text/html", tier="render")

    async def allowed(url: str) -> bool:
        return True

    for content_type, renders in (("application/xml", 0), ("text/plain", 0), ("text/html", 1), ("", 1)):
        scraper = Scripted(content_type)
        gw = Gateway(settings, store, scraper=scraper, trust_transport=True)        # type: ignore[arg-type]
        gw._robots_allows = allowed                                                 # type: ignore[method-assign]
        asyncio.run(gw.fetch("https://acme.example/sitemap.xml", use_cache=False))
        assert scraper.rendered == renders, content_type


# ── what is remembered about a host ──────────────────────────────────────────


RULES = ("# hello\nUser-agent: *\nDisallow: /private\nCrawl-delay: 1\nContent-Signal: ai-input=no\n"
         "Sitemap: https://acme.example/map.xml\n")


def test_robots_answers_are_remembered_across_runs_for_a_day(settings, store, clock):
    transport, asked = _web({"/a": _page(), "/b": _page()}, robots=RULES)
    _fetch(_live(settings, store, transport), "https://acme.example/a")
    second = _live(settings, store, transport)
    refused, allowed = _fetch(second, "https://acme.example/private/x", "https://acme.example/b")
    assert refused.outcome == "robots_refused" and allowed.ai_use == "refused" and asked.count("/robots.txt") == 1
    assert second.robots_sitemaps("https://acme.example/") == ["https://acme.example/map.xml"]
    assert "hello" not in store.row("SELECT body FROM host_memory")["body"]                  # no comments are kept
    store.write("UPDATE host_memory SET ts=?",
                ((datetime.now(timezone.utc) - timedelta(hours=25)).isoformat(timespec="seconds"),))
    _fetch(_live(settings, store, transport), "https://acme.example/c")
    assert asked.count("/robots.txt") == 2


def test_no_rules_is_remembered_but_a_failure_to_read_them_is_not(settings, store, clock):
    for robots, reads in (((lambda _r: httpx.Response(404)), 1), ((lambda _r: httpx.Response(503)), 2)):
        store.write("DELETE FROM host_memory")
        store.write("DELETE FROM payloads")
        transport, asked = _web({"/a": _page(), "/b": _page()}, robots=robots)
        _fetch(_live(settings, store, transport), "https://acme.example/a")
        _fetch(_live(settings, store, transport), "https://acme.example/b")
        assert asked.count("/robots.txt") == reads


def test_a_name_that_does_not_exist_is_remembered_and_a_passing_dns_failure_is_not(settings, store, clock):
    transport, _asked = _web({})
    for error, asked_again in ((socket.gaierror(socket.EAI_NONAME, "no such name"), 0),
                               (socket.gaierror(socket.EAI_AGAIN, "try again"), 1)):
        store.write("DELETE FROM host_memory")
        first, second = _Names(error), _Names(error)
        for names in (first, second):
            [result] = _fetch(_live(settings, store, transport, names), "https://gone.example/")
            assert result.outcome == "error"
            # a resolver that could not answer says nothing about the name: the failure is ours, and passing
            assert ("does not exist (DNS)" in result.detail) is (error.errno == socket.EAI_NONAME)
            assert result.transient is (error.errno == socket.EAI_AGAIN)
            assert _fetch_gave_out(result) is (error.errno == socket.EAI_AGAIN)
        assert (first.asked, second.asked) == (1, asked_again)


def test_host_memory_is_swept_erased_and_never_written_by_the_offline_web(settings, store, clock):
    transport, _asked = _web({"/a": _page()}, robots=RULES)
    _fetch(_offline(settings, store, transport), "https://acme.example/a")
    assert store.rows("SELECT * FROM host_memory") == []
    store.write("DELETE FROM payloads")
    _fetch(_live(settings, store, transport), "https://acme.example/a")
    assert len(store.rows("SELECT * FROM host_memory")) == 1
    store.sweep(payload_days=14, result_days=180, now=datetime.now(timezone.utc) + timedelta(days=2))
    assert store.rows("SELECT * FROM host_memory") == []
    store.write("DELETE FROM payloads")
    _fetch(_live(settings, store, transport), "https://acme.example/a")
    store.erase_person("Karin Lindqvist-Testperson", "hallsta-verkstad.example")
    assert store.rows("SELECT * FROM host_memory") == []
    assert "host_memory" not in store.export_all()


# ── the site's published word about AI use ───────────────────────────────────


def _refused(robots: str, path: str = "/x") -> bool:
    rules = politeness.HostRules()
    rules.parse(robots.splitlines())
    return rules.ai_refused(AGENT, "https://acme.example" + path)


def test_robots_content_signal_and_content_usage_lines():
    assert _refused("User-agent: *\nContent-Signal: search=yes, ai-input=no\nAllow: /")
    assert _refused("User-agent: *\nContent-Usage: train-ai=y, ai-use=n")
    assert not _refused("User-agent: *\nContent-Signal: search=yes, ai-train=no, use=reference\nAllow: /")
    assert not _refused("User-agent: *\nContent-Usage: train-ai=n\nContent-Signal: ai-input=yes")
    assert not _refused("Content-Signal: ai-input=no\nUser-agent: *\nAllow: /")             # outside any group
    assert not _refused("User-agent: otherbot\nContent-Signal: ai-input=no")
    scoped = "User-agent: *\nContent-Usage: /blog ai-use=n"
    assert _refused(scoped, "/blog/post") and not _refused(scoped, "/about")
    wider = "User-agent: *\nContent-Usage: ai-use=n\nContent-Usage: /open/ ai-use=y"
    assert _refused(wider, "/x") and not _refused(wider, "/open/x")
    assert not _refused("User-agent: *\nContent-Signal: ai-input=no\n\nUser-agent: PhiutoDemo\nAllow: /")
    assert _refused("User-agent: *\nAllow: /\n\nUser-agent: PhiutoDemo\nContent-Signal: ai-input=no")


@pytest.mark.parametrize("headers,refused", [
    ({"x-robots-tag": "noindex, noai"}, True), ({"x-robots-tag": "phiutodemo: noai"}, True),
    ({"x-robots-tag": "otherbot: noai"}, False), ({"x-robots-tag": "noimageai, noindex"}, False),
    ({"x-robots-tag": "max-snippet: 20, noai"}, True), ({"tdm-reservation": "1"}, True), ({"tdm-reservation": "0"}, False),
    ({"content-usage": "train-ai=n, ai-use=n"}, True), ({"content-usage": "train-ai=n"}, False),
])
def test_response_headers(headers, refused):
    assert politeness.header_refuses_ai(headers, AGENT) is refused


@pytest.mark.parametrize("html,refused", [
    ('<meta name="robots" content="noai, noimageai">', True), ('<meta content="1" name="tdm-reservation">', True),
    ("<META NAME=PhiutoDemo CONTENT=noai>", True), ('<meta name="robots" content="noindex">', False),
    ('<!-- <meta name="robots" content="noai"> -->', False), ("<p>We wrote about noai and tdm-reservation.</p>", False),
    ('<meta name="tdm-reservation" content="0">', False),
])
def test_meta_tags(html, refused):
    assert politeness.meta_refuses_ai(html, AGENT) is refused


def test_the_verdict_is_on_the_fetched_page_and_survives_the_payload_cache(settings, store):
    transport, asked = _web({"/a": _page('<meta name="robots" content="noai">' + PAGE), "/b": _page()})
    a, b = _fetch(_offline(settings, store, transport), "https://acme.example/a", "https://acme.example/b")
    assert (a.ai_use, b.ai_use) == ("refused", "")
    [again] = _fetch(_offline(settings, store, transport), "https://acme.example/a")
    assert again.from_cache and again.ai_use == "refused" and len(_pages(asked)) == 2


class _Fetches:
    def __init__(self, pages: dict[str, FetchResult]) -> None:
        self.pages = pages

    async def fetch(self, url: str) -> FetchResult:
        return self.pages.get(url, FetchResult(url=url, final_url=url, status=404, outcome="http_error"))


class _Asked(Exception):
    pass


def _assess(monkeypatch, settings, pages: dict[str, FetchResult]):
    """``assess_company`` up to its first model call: the pages that call was given, or the rejection before it."""
    async def model(ctx, criteria, given, hints, domain):
        raise _Asked([p.url for p in given], hints)
    monkeypatch.setattr(qualify, "_ask_model", model)
    ctx = Ctx(run_id="r", s=settings, store=None, gw=_Fetches(pages), llm=None)              # type: ignore[arg-type]
    company = Company(id="c1", name="Acme AB", domain="acme.example", website="https://acme.example/")
    try:
        return asyncio.run(assess_company(ctx, SimpleNamespace(criteria=[]), None, company, None))  # type: ignore[arg-type]
    except _Asked as reached:
        return reached.args


def _served(url: str, body: str = PAGE, **more) -> FetchResult:
    return FetchResult(url=url, final_url=url, status=200, html=body, content_type="text/html", **more)


def test_a_company_whose_site_refuses_ai_is_set_aside_before_any_model(monkeypatch, settings):
    home = _served("https://acme.example/", ai_use="refused")
    outcome = _assess(monkeypatch, settings, {"https://acme.example/": home})
    assert isinstance(outcome, Rejected)
    assert (outcome.reason_code, outcome.stage) == ("not_attempted", "ai_preference")
    assert outcome.reason.startswith("Their site asks not to be read by AI systems")
    off = dataclasses.replace(settings, honour_ai_preferences=False)
    assert _assess(monkeypatch, off, {"https://acme.example/": home})[0] == ["https://acme.example/"]


def test_a_refused_second_page_is_kept_from_the_model_but_still_read_by_code(monkeypatch, settings):
    home = _served("https://acme.example/", PAGE + '<a href="/about">About us</a><a href="/team">Team</a>')
    about = _served("https://acme.example/about", PAGE + "<p>Org.nr 556036-0793</p>", ai_use="refused")
    given, hints = _assess(monkeypatch, settings, {"https://acme.example/": home, "https://acme.example/about": about})
    assert given == ["https://acme.example/"] and "556036-0793" in hints


def test_a_server_error_is_worded_as_not_a_finding_about_the_company(monkeypatch, settings):
    down = FetchResult(url="https://acme.example/", outcome="http_error", status=503, detail="HTTP 503", transient=True)
    outcome = _assess(monkeypatch, settings, {"https://acme.example/": down})
    assert (outcome.reason_code, outcome.stage) == ("not_attempted", "fetch_failed")
    assert "could not be read just now" in outcome.reason and "our side" not in outcome.reason


def test_the_setting_is_on_unless_the_operator_turns_it_off(monkeypatch, tmp_path):
    for env, honoured in (({}, True), ({"PHIUTO_HONOUR_AI_PREFERENCES": "0"}, False)):
        monkeypatch.setattr(config, "load_env", lambda env=env: {**env, "PHIUTO_DATA_DIR": str(tmp_path)})
        assert config.get_settings().honour_ai_preferences is honoured


# ── a candidate's sitemap, and the seller spider ─────────────────────────────


def _xml(root: str, item: str, *locs: str) -> httpx.Response:
    body = f"<{root}>" + "".join(f"<{item}><loc>{loc}</loc></{item}>" for loc in locs) + f"</{root}>"
    return httpx.Response(200, text=body, headers={"content-type": "application/xml"})


def test_a_candidates_sitemap_is_found_through_robots_txt(settings, store):
    transport, _asked = _web({
        "/": _page(),
        "/maps.xml": _xml("sitemapindex", "sitemap", "https://acme.example/page-sitemap.xml?v=2"),
        "/page-sitemap.xml": _xml("urlset", "url", "https://acme.example/team"),
    }, robots="User-agent: *\nSitemap: https://acme.example/maps.xml\n")
    gw = _offline(settings, store, transport)
    said: list[str] = []
    ctx = SimpleNamespace(s=settings, gw=gw, emit=lambda kind, message, **data: said.append(message))
    smap: dict[str, list[str]] = {}

    async def body():
        await gw.fetch("https://acme.example/")
        await _add_from_sitemap(ctx, "acme.example", "https://acme.example/", smap)         # type: ignore[arg-type]
    asyncio.run(body())
    assert smap["team"] == ["https://acme.example/team"] and len(said) == 1


def test_permits_is_the_gateways_policy_and_robots(settings, store):
    transport, asked = _web({}, robots="User-agent: *\nDisallow: /private\n")
    gw = _offline(settings, store, transport)

    async def body():
        return [await gw.permits(url) for url in (
            "https://acme.example/open", "https://acme.example/private/x", "https://www.linkedin.com/company/acme",
            "http://127.0.0.1/", "mailto:x@acme.example")]
    assert asyncio.run(body()) == [True, False, False, False, False]
    assert _pages(asked) == [] and gw.fetches == 0


def test_the_spider_follows_a_redirect_through_the_egress_proxy_under_the_same_rules(tmp_path):
    """curl's "safe" redirect mode judged the proxy's address and refused every one. Each target is now asked for like a
    link: the same site only, and only what ``allows`` allows."""
    words = "<p>" + "Vi tillverkar pumpar. " * 30 + "</p>"
    asked: list[str] = []
    routes = {
        "/": (200, "".join(f"<a href='{p}'>{p}</a>" for p in ("/a", "/b", "/c", "/loop", "/no")) + words),
        "/a": (301, "/a/"), "/a/": (200, "<h1>A</h1>" + words), "/c": (302, "/secret"), "/loop": (302, "/loop"),
    }

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):  # noqa: N802
            asked.append(self.path)
            status, body = routes.get(self.path, (404, ""))
            data = b"" if 300 <= status < 400 else body.encode()
            self.send_response(status)
            if 300 <= status < 400:
                self.send_header("Location", body)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    routes["/b"] = (302, f"http://elsewhere.test:{port}/offsite")

    async def anywhere(url: str) -> bool:
        return True

    async def names(host: str, port: int | None = None) -> list[str]:
        return ["127.0.0.1"]

    async def allows(url: str) -> bool:
        return not url.endswith(("/secret", "/no"))

    async def crawl() -> list[dict]:
        scraper = Scraper(Settings(data_dir=tmp_path), anywhere)
        scraper._egress_resolver = names
        try:
            return await crawl_site(f"http://seller.test:{port}/", "seller.test", user_agent="PhiutoTest/0",
                                    politeness_s=0.0, max_pages=8, proxy=await scraper.egress_proxy_url(), allows=allows)
        finally:
            await scraper.aclose()
    try:
        pages = asyncio.run(crawl())
    finally:
        server.shutdown()
        server.server_close()
    assert sorted(p["url"].split(f":{port}")[1] for p in pages) == ["/", "/a/"]
    assert not {"/offsite", "/secret", "/no"} & set(asked) and asked.count("/loop") == 1
