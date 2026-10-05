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
                    "https://sv.wikipedia.org/wiki/Z%C3%BCrich_AB"]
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
