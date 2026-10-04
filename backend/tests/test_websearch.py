"""The free search tier: SearXNG's JSON API through a fake HTTP layer, and the per-run guard
around it. The response shape is ``searx/webutils.py: get_json_response`` as of 2026-09-21."""

from __future__ import annotations

import asyncio

import httpx
import pytest

from phiuto.apiclient import ApiUnavailable
from phiuto.websearch import RunSearch, Searxng, WebResult

BASE = "http://searxng.internal:8080"


def _searxng(handler) -> tuple[Searxng, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    return Searxng(BASE, user_agent="PhiutoTest/0", min_interval_s=0.0, transport=httpx.MockTransport(record)), seen


def test_results_are_parsed_cleaned_and_the_refused_hosts_never_come_back():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"query": "x", "results": [
            {"url": "https://teknikforbundet.example/medlemmar?utm_source=serp&id=7", "title": " Medlemmar ",
             "content": "Våra medlemsföretag", "engines": ["mojeek", "brave"], "publishedDate": "2026-08-30T10:00:00"},
            {"url": "https://www.linkedin.com/company/hallsta", "title": "Hallsta | LinkedIn", "engine": "brave"},
            {"url": "https://teknikforbundet.example/medlemmar?utm_source=serp&id=7", "title": "dup"},
            {"url": "ftp://files.example/list", "title": "not http"},
            {"url": "https://hallsta-verkstad.example/", "title": "Hallsta Verkstad AB", "engine": "mojeek"},
        ], "unresponsive_engines": [["google", "CAPTCHA"], ["bing", "timeout"]]})

    sx, seen = _searxng(handler)
    results = asyncio.run(sx.search("medlemsföretag verkstad", language="sv", time_range="year", news=True))
    assert dict(seen[0].url.params) == {"q": "medlemsföretag verkstad", "format": "json", "safesearch": "0",
                                        "pageno": "1", "categories": "news", "language": "sv", "time_range": "year"}
    assert [r.url for r in results] == ["https://teknikforbundet.example/medlemmar?id=7", "https://hallsta-verkstad.example/"]
    assert results[0].engines == ("brave", "mojeek") and results[0].published == "2026-08-30"
    assert (results[0].is_site_root, results[1].is_site_root) == (False, True)
    assert sx.unresponsive == {"google": "CAPTCHA", "bing": "timeout"}      # an operator can see WHY results thinned


def test_a_front_door_is_told_from_a_page_buried_in_a_path():
    roots = ["https://a.example", "https://a.example/", "https://a.example/en", "https://a.example/sv/"]
    deep = ["https://a.example/medlemmar", "https://a.example/news/2026/item", "https://a.example/index.html"]
    assert all(WebResult(url=u).is_site_root for u in roots) and not any(WebResult(url=u).is_site_root for u in deep)


def test_json_disabled_on_the_instance_says_exactly_what_to_change():
    sx, _seen = _searxng(lambda r: httpx.Response(403))
    with pytest.raises(ApiUnavailable, match=r"search\.formats"):
        asyncio.run(sx.search("anything"))


def test_one_malformed_row_is_skipped_and_a_reshaped_answer_is_unavailable_not_a_crash():
    good = {"url": "https://hallsta-verkstad.example/", "title": "Hallsta Verkstad AB"}
    sx, _seen = _searxng(lambda r: httpx.Response(200, json={"results": ["not-a-dict", None, good]}))
    assert [r.url for r in asyncio.run(sx.search("x"))] == ["https://hallsta-verkstad.example/"]

    for body in ({"results": 5}, {"results": [{"url": "https://a.example/", "engines": 7}]}, ["a", "list"]):
        sx, _seen = _searxng(lambda r, body=body: httpx.Response(200, json=body))
        with pytest.raises(ApiUnavailable):
            asyncio.run(sx.search("x"))


def test_never_raises_means_never_even_for_a_backend_with_a_bug_in_it():
    class Buggy:
        name = "buggy"

        async def search(self, query: str, **_kw) -> list[WebResult]:
            raise AttributeError("'str' object has no attribute 'get'")

        async def aclose(self) -> None: ...

    run = RunSearch(Buggy(), cap=10)
    assert asyncio.run(run.search("a")) == [] and run.failures == 1 and "AttributeError" in run.last_error


def test_a_run_never_pays_twice_for_a_query_and_never_exceeds_its_cap():
    calls: list[str] = []

    class Backend:
        name = "fake"

        async def search(self, query: str, **_kw) -> list[WebResult]:
            calls.append(query)
            return [WebResult(url=f"https://{len(calls)}.example/")]

        async def aclose(self) -> None: ...

    run = RunSearch(Backend(), cap=2)
    a = asyncio.run(run.search("same  question"))
    assert asyncio.run(run.search("same question")) == a and calls == ["same question"]    # whitespace-normalised, cached
    asyncio.run(run.search("second"))
    assert asyncio.run(run.search("third")) == [] and calls == ["same question", "second"]  # capped, silently
    assert run.available is False


def test_three_failures_in_a_row_open_the_circuit_and_nothing_is_raised():
    class Down:
        name = "down"
        calls = 0

        async def search(self, query: str, **_kw) -> list[WebResult]:
            Down.calls += 1
            raise ApiUnavailable("searxng.internal: HTTP 429", status=429)

        async def aclose(self) -> None: ...

    run = RunSearch(Down(), cap=50)
    for q in ("a", "b", "c", "d", "e"):
        assert asyncio.run(run.search(q)) == []
    assert Down.calls == 3 and run.failures == 3 and not run.available and "429" in run.last_error
