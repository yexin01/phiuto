"""PixelRAG as an optional extra for the free search tier: its response shape (``serve/api.py: Hit``), what it is
never sent, and that its failure never costs a query."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from phiuto.apiclient import ApiUnavailable
from phiuto.pixelrag import PixelRag, WithPixelRag
from phiuto.websearch import WebResult

BASE = "https://api.pixelrag.example"
HITS = {"results": [{"hits": [
    {"url": "https://en.wikipedia.org/wiki/Hallsta_Verkstad", "tile_index": 0},
    {"url": "https://en.wikipedia.org/wiki/Hallsta_Verkstad", "tile_index": 1},
    {"url": "https://evil.example/wiki/Hallsta", "tile_index": 0},
    {"url": "Bare_Title", "tile_index": 0},
    "not a hit",
    {"url": "https://sv.wikipedia.org/wiki/Z%C3%BCrich_AB", "tile_index": 0},
]}]}


def _pixelrag(handler) -> tuple[PixelRag, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    return PixelRag(BASE, user_agent="PhiutoTest/0", min_interval_s=0.0, transport=httpx.MockTransport(record)), seen


def test_only_wikipedia_articles_come_back_once_each_and_no_image_is_asked_for():
    px, seen = _pixelrag(lambda r: httpx.Response(200, json=HITS))
    results = asyncio.run(px.search("verkstad", max_results=5))
    assert [(r.url, r.title) for r in results] == [
        ("https://en.wikipedia.org/wiki/Hallsta_Verkstad", "Hallsta Verkstad"),
        ("https://en.wikipedia.org/wiki/Bare_Title", "Bare Title"),
        ("https://sv.wikipedia.org/wiki/Z%C3%BCrich_AB", "Zürich AB")]
    body = json.loads(seen[0].content)
    assert body == {"queries": [{"text": "verkstad"}], "n_docs": 5, "articles_only": True, "include_images": False}


def test_a_changed_shape_is_unavailable_not_a_crash():
    px, _ = _pixelrag(lambda r: httpx.Response(200, json={"results": []}))
    with pytest.raises(ApiUnavailable):
        asyncio.run(px.search("x"))


class _Primary:
    name = "searxng"

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail

    async def search(self, query, **_):
        if self.fail:
            raise ApiUnavailable("searxng down")
        return [WebResult(url="https://en.wikipedia.org/wiki/Hallsta_Verkstad"), WebResult(url="https://a.example/")]

    async def aclose(self) -> None: ...


def test_leads_are_appended_deduplicated_and_never_for_a_person_or_news():
    px, seen = _pixelrag(lambda r: httpx.Response(200, json=HITS))
    both = WithPixelRag(_Primary(), px)
    urls = [r.url for r in asyncio.run(both.search("verkstad"))]
    assert urls == ["https://en.wikipedia.org/wiki/Hallsta_Verkstad", "https://a.example/",
                    "https://en.wikipedia.org/wiki/Bare_Title", "https://sv.wikipedia.org/wiki/Z%C3%BCrich_AB"]
    for kwargs in ({"person_scoped": True}, {"news": True}, {"time_range": "year"}):
        asyncio.run(both.search("Anna Berg Hallsta", **kwargs))
    assert len(seen) == 1                      # only the first query left the machine


def test_pixelrag_failing_keeps_searxngs_answer_and_searxng_failing_still_raises():
    px, _ = _pixelrag(lambda r: httpx.Response(503))
    assert len(asyncio.run(WithPixelRag(_Primary(), px).search("x"))) == 2
    with pytest.raises(ApiUnavailable):
        asyncio.run(WithPixelRag(_Primary(fail=True), px).search("x"))


def test_a_run_search_tells_the_backend_which_queries_name_a_person():
    from phiuto.websearch import RunSearch
    got: list[bool] = []

    class Spy(_Primary):
        accepts_person_scope = True

        async def search(self, query, *, person_scoped=False, **_):
            got.append(person_scoped)
            return []

    run = RunSearch(Spy())
    asyncio.run(run.search("a", person_scoped=True))
    asyncio.run(run.search("b"))
    assert got == [True, False]


def test_the_live_answer_carries_bare_titles_and_each_becomes_an_english_wikipedia_address():
    # the shape api.pixelrag.ai really answered for "Stockholm" on 2026-10-06: ``url`` holds an article TITLE
    live = {"results": [{"hits": [{"url": "Stockholm", "tile_index": 0}, {"url": "Geography_of_Stockholm"},
                                  {"url": "Stockholm_(disambiguation)"}, {"url": "Stockholm"}]}]}
    px, _ = _pixelrag(lambda r: httpx.Response(200, json=live))
    assert [(r.url, r.title) for r in asyncio.run(px.search("Stockholm", max_results=10))] == [
        ("https://en.wikipedia.org/wiki/Stockholm", "Stockholm"),
        ("https://en.wikipedia.org/wiki/Geography_of_Stockholm", "Geography of Stockholm"),
        ("https://en.wikipedia.org/wiki/Stockholm_(disambiguation)", "Stockholm (disambiguation)")]


@pytest.mark.parametrize("bad", ["", "   ", "/wiki/Stockholm", "//evil.example/x", "a#frag", "x<y>", "http://evil.example/wiki/X"])
def test_a_title_that_is_not_one_never_becomes_an_address(bad):
    px, _ = _pixelrag(lambda r: httpx.Response(200, json={"results": [{"hits": [{"url": bad}]}]}))
    assert asyncio.run(px.search("x")) == []


@pytest.mark.parametrize("raw", ["..", "../x", "a/../b", "%2e%2e", "Foo\x00", "a\nb", "a\u202eb", "a\u200bb", "x" * 600])
def test_a_title_with_a_path_trick_or_a_control_character_is_refused(raw):
    from phiuto.pixelrag import _article
    assert _article(raw) is None


def test_a_title_with_a_question_mark_is_a_title():
    from phiuto.pixelrag import _article
    assert _article("What?") == ("https://en.wikipedia.org/wiki/What%3F", "What?")


def test_a_hit_whose_url_is_not_a_string_is_not_a_title():
    px, _ = _pixelrag(lambda r: httpx.Response(200, json={"results": [{"hits": [{"url": 5}, {"url": True}, {"url": None}]}]}))
    assert asyncio.run(px.search("x")) == []


@pytest.mark.parametrize("bad", ["https://evil.example\\.wikipedia.org/wiki/X", "https://evil.example%5C.wikipedia.org/wiki/X",
                                 "https://evil example.wikipedia.org/wiki/X"])
def test_an_address_whose_host_a_browser_would_read_as_another_is_dropped(bad):
    # urlparse reads the first as a host under wikipedia.org; a WHATWG parser (a browser) reads "\" as "/" — host evil.example
    good = "https://sv.wikipedia.org/wiki/Gnosj%C3%B6"
    px, _ = _pixelrag(lambda r: httpx.Response(200, json={"results": [{"hits": [{"url": bad}, {"url": good}]}]}))
    assert [r.url for r in asyncio.run(px.search("x"))] == [good]


def _searxng(handler):
    from phiuto.websearch import Searxng
    return Searxng("http://searx.local:8080", user_agent="PhiutoTest/0", min_interval_s=0.0,
                   transport=httpx.MockTransport(handler))


def test_a_deeper_page_reaches_searxng_as_that_page_and_is_never_sent_to_pixelrag():
    """Ledger.deepen asks for page 2 of a query that earned one. WithPixelRag took no ``page``: every such ask raised
    TypeError inside the run's search — a spent slot and a failure each, and two waves of them opened its circuit."""
    from phiuto.websearch import RunSearch
    pages: list[str] = []

    def searxng(request):
        pages.append(request.url.params["pageno"])
        return httpx.Response(200, json={"results": [{"url": "https://acme.example/", "title": "Acme"}]})

    px, sent = _pixelrag(lambda r: httpx.Response(200, json=HITS))
    run = RunSearch(WithPixelRag(_searxng(searxng), px))
    assert len(asyncio.run(run.search("verkstad"))) == 4 and len(sent) == 1          # page 1: SearXNG and the leads
    for page in (2, 3):
        results, ok = asyncio.run(run.search_ok("verkstad", page=page))
        assert ok and [r.url for r in results] == ["https://acme.example/"]
    assert pages == ["1", "2", "3"] and len(sent) == 1                               # PixelRAG has no page 2
    assert run.failures == 0 and run.available


def test_a_page_searxng_filled_is_never_sent_to_pixelrag():
    """RunSearch keeps the first ``max_results`` and the leads come after SearXNG's own: on a full page they were cut every
    time, and the query had still left the machine for a third party."""
    from phiuto.websearch import RunSearch
    full = {"results": [{"url": f"https://site{i}.example/", "title": f"S{i}"} for i in range(10)]}
    px, sent = _pixelrag(lambda r: httpx.Response(200, json=HITS))
    run = RunSearch(WithPixelRag(_searxng(lambda r: httpx.Response(200, json=full)), px))
    for n in (6, 10):                         # what register resolution and discover.search ask for
        assert [r.url for r in asyncio.run(run.search(f"verkstad {n}", max_results=n))] == [
            f"https://site{i}.example/" for i in range(n)]
    assert sent == []


def test_the_record_through_pixelrag_says_the_time_range_searxng_really_applied():
    from phiuto.websearch import RunSearch
    from tests.test_websearch import _ranged_only_when_empty
    told: list[dict] = []
    px, sent = _pixelrag(lambda r: httpx.Response(200, json=HITS))
    run = RunSearch(WithPixelRag(_searxng(_ranged_only_when_empty), px),
                    on_search=lambda query, results, scoped, meta: told.append(meta))
    assert len(asyncio.run(run.search("Hallsta Verkstad AB", news=True, time_range="year"))) == 1
    assert told == [{"news": True}] and sent == []


def test_a_page_searxng_filled_for_what_the_caller_keeps_is_never_sent_to_pixelrag():
    """RunSearch asks its backend for at least ten and keeps the caller's ``max_results``: register resolution keeps six.
    WithPixelRag compared SearXNG's answer with the ten it was asked for, so six to nine results still sent the query to
    PixelRAG — and every lead it returned came after the sixth, and was cut. The room is what the caller keeps."""
    from phiuto.websearch import RunSearch
    for n in (6, 7, 9):
        page = {"results": [{"url": f"https://site{i}.example/", "title": f"S{i}"} for i in range(n)]}
        px, sent = _pixelrag(lambda r: httpx.Response(200, json=HITS))
        run = RunSearch(WithPixelRag(_searxng(lambda r, page=page: httpx.Response(200, json=page)), px))
        assert [r.url for r in asyncio.run(run.search(f"Hallsta Verkstad AB {n}", max_results=6))] == [
            f"https://site{i}.example/" for i in range(6)]
        assert sent == [], n
    # a page with room left still gets the leads, up to what the caller keeps
    few = {"results": [{"url": f"https://site{i}.example/", "title": f"S{i}"} for i in range(4)]}
    px, sent = _pixelrag(lambda r: httpx.Response(200, json=HITS))
    run = RunSearch(WithPixelRag(_searxng(lambda r: httpx.Response(200, json=few)), px))
    urls = [r.url for r in asyncio.run(run.search("Hallsta Verkstad AB", max_results=6))]
    assert len(sent) == 1 and urls[4:] == ["https://en.wikipedia.org/wiki/Hallsta_Verkstad",
                                           "https://en.wikipedia.org/wiki/Bare_Title"]
