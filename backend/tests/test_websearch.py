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


def test_a_time_range_that_no_active_engine_supports_is_asked_again_without_it():
    # SearXNG skips every engine without time_range_support and answers {"results": []} — not an error
    def handler(request):
        if request.url.params.get("time_range"):
            return httpx.Response(200, json={"results": []})
        return httpx.Response(200, json={"results": [{"url": "https://hallsta-verkstad.example/nyheter", "title": "Nytt", "engine": "wikipedia"}]})

    sx, seen = _searxng(handler)
    results = asyncio.run(sx.search("hallsta verkstad", time_range="year", news=True))
    assert [r.url for r in results] == ["https://hallsta-verkstad.example/nyheter"]
    assert [bool(r.url.params.get("time_range")) for r in seen] == [True, False]


def test_an_empty_answer_without_a_time_range_is_not_asked_twice():
    sx, seen = _searxng(lambda r: httpx.Response(200, json={"results": []}))
    assert asyncio.run(sx.search("nothing")) == [] and len(seen) == 1
    sx, seen = _searxng(lambda r: httpx.Response(200, json={"results": []}))
    assert asyncio.run(sx.search("nothing", time_range="year")) == [] and len(seen) == 2    # one retry, never a loop


def test_a_failed_second_try_keeps_the_first_answer_which_was_empty_and_fine():
    def handler(request):
        return httpx.Response(200, json={"results": []}) if request.url.params.get("time_range") else httpx.Response(500)

    sx, _seen = _searxng(handler)
    rs = RunSearch(sx)
    results, ok = asyncio.run(rs.search_ok("q", time_range="year"))
    assert results == [] and ok is True and rs.failures == 0


def test_a_refused_host_spelt_the_way_the_resolver_reads_as_it_never_comes_back_either():
    # full-width letters, an ideographic full stop and a zero-width space: linkedin.com and facebook.com to the resolver
    sx, _seen = _searxng(lambda r: httpx.Response(200, json={"results": [
        {"url": "https://ｌｉｎｋｅｄｉｎ.com/in/anna-berg", "title": "Anna Berg"},
        {"url": "https://linkedin。com/company/hallsta", "title": "Hallsta"},
        {"url": "https://face\u200bbook.com/hallsta", "title": "Hallsta"},
        {"url": "https://hallsta-verkstad.example/", "title": "Hallsta Verkstad AB"}]}))
    assert [r.url for r in asyncio.run(sx.search("hallsta"))] == ["https://hallsta-verkstad.example/"]


def _ranged_only_when_empty(request: httpx.Request) -> httpx.Response:
    if request.url.params.get("time_range"):
        return httpx.Response(200, json={"results": []})
    return httpx.Response(200, json={"results": [{"url": "https://press.example/2016/old-news", "title": "Old",
                                                  "publishedDate": "2016-03-01T00:00:00"}]})


def test_the_record_of_a_search_says_the_time_range_its_answer_was_really_asked_with():
    """After the retry without the range, the provenance row said "within a year" of a 2016 article."""
    told: list[dict] = []
    sx, seen = _searxng(_ranged_only_when_empty)
    run = RunSearch(sx, on_search=lambda query, results, scoped, meta: told.append(meta))
    results, ok = asyncio.run(run.search_ok('"Hallsta Verkstad AB"', news=True, time_range="year"))
    assert ok and [r.published for r in results] == ["2016-03-01"] and len(seen) == 2
    assert told == [{"news": True}]                       # the answer was not ranged, so the row names no range
    ranged, _seen = _searxng(lambda r: httpx.Response(200, json={"results": [{"url": "https://press.example/2026/x"}]}))
    run = RunSearch(ranged, on_search=lambda query, results, scoped, meta: told.append(meta))
    asyncio.run(run.search("Hallsta", news=True, time_range="year"))
    assert told[-1] == {"news": True, "time_range": "year"}      # a range that was applied is still named


def test_a_spent_request_allowance_is_the_free_cap_reached_never_a_broken_tier_that_buys_paid_search():
    """Profile A's engines support no time range, so every ranged query is two requests to SearXNG: the per-run allowance
    of 400 requests (apiclient RT-06) ran out at query 200 of a query cap of 300. Each refusal counted as a failure, three
    opened the circuit, and ``company_search`` read the free tier as BROKEN — and allowed the client's metered search, which
    a spent free cap must not buy (founder decision 2026-09-24). Driven at the production allowance, through Searxng's own
    ApiClient, into the run's search and the ladder's one question."""
    from phiuto.apiclient import MAX_CALLS_PER_HOST
    from phiuto.sources import Sources

    sx, seen = _searxng(_ranged_only_when_empty)
    told: list[tuple[str, dict]] = []
    run = RunSearch(sx, cap=300, on_search=lambda query, results, scoped, meta: told.append((query, meta)))
    queries = MAX_CALLS_PER_HOST // 2

    async def go() -> list[bool]:
        oks = []
        for i in range(queries + 5):
            _results, ok = await run.search_ok(f"Company {i} news", news=True, time_range="year", max_results=6,
                                               seam="signals")
            oks.append(ok)
        return oks

    oks = asyncio.run(go())
    assert len(seen) == MAX_CALLS_PER_HOST                     # every request the allowance had, and not one more
    assert run.used == queries                                 # one query is one count, however many requests it took
    assert all(oks) and run.failures == 0 and run.capped and not run.available
    assert run.refused_by_cap(f"Company {queries} news")       # refused as a query past the cap is: told, and answered
    assert (f"Company {queries} news", {"capped": True, "seam": "signals"}) in told and ("", {"capped": True}) in told
    sources = Sources(web=run, paid_search="fallback")
    assert sources.free_cap_spent and sources.company_search() == (None, False)


# ── engines that did not answer, and a tier that comes back ──────────────────

_SUSPENDED = {"results": [], "unresponsive_engines": [["mojeek", "CAPTCHA"], ["ddg", "CAPTCHA"]]}


def test_an_empty_answer_from_an_instance_whose_engines_did_not_respond_is_a_failure():
    sx, _seen = _searxng(lambda r: httpx.Response(200, json=_SUSPENDED))
    run = RunSearch(sx, cap=60)
    for q in ("a", "b", "c", "d"):
        assert asyncio.run(run.search_ok(q)) == ([], False)
    assert run.failures == 3 and not run.available and "did not answer" in run.last_error


def _some_suspended(*suspended: str):
    """An instance two of whose engines work and some are suspended: SearXNG names those on every answer, for hours."""
    def answer(request: httpx.Request) -> httpx.Response:
        q = request.url.params["q"]
        return httpx.Response(200, json={
            "results": [{"url": f"https://{q}.example/", "engines": ["mojeek"]}] if q in {"Sweden", "Hallsta"} else [],
            "infoboxes": [{"infobox": q, "engine": "wikipedia"}] if q == "Sweden" else [],
            "unresponsive_engines": [[engine, "CAPTCHA"] for engine in suspended]})
    return _searxng(answer)


@pytest.mark.parametrize("news", [False, True])
@pytest.mark.parametrize("suspended, first", [(["ddg"], "a"), (["ddg", "brave"], "Hallsta")])
def test_an_empty_answer_is_an_answer_while_as_many_engines_work_as_are_suspended(suspended, first, news):
    sx, seen = _some_suspended(*suspended)
    run = RunSearch(sx, cap=60)

    async def go() -> list[tuple[list, bool]]:
        await run.search(first, news=news)
        return await asyncio.gather(*(run.search_ok(q, news=news) for q in "bcde"))

    assert asyncio.run(go()) == [([], True)] * 4 and run.available and run.failures == 0
    assert [r.url.params["q"] for r in seen].count("Sweden") == 1, "which engines work is asked once"


def test_an_empty_answer_with_most_engines_suspended_is_a_failure():
    sx, _seen = _some_suspended("ddg", "brave", "mwmbl")
    assert asyncio.run(RunSearch(sx, cap=60).search_ok("a")) == ([], False)


@pytest.mark.parametrize("unranged, ok", [
    (httpx.Response(200, json=_SUSPENDED), False),      # the engines the range had left out are down as well
    (httpx.Response(200, json={"results": []}), True),  # the question was put, and nothing is there
    (httpx.Response(200, json={"results": [{"url": "https://hallsta-verkstad.example/"}]}), True),
])
def test_a_ranged_question_with_engines_down_is_judged_by_the_second_try(unranged, ok):
    sx, _seen = _searxng(lambda r: httpx.Response(200, json=_SUSPENDED) if r.url.params.get("time_range") else unranged)
    assert asyncio.run(RunSearch(sx).search_ok("q", time_range="year"))[1] is ok


class _Outage:
    name = "outage"

    def __init__(self) -> None:
        self.calls, self.down = 0, True

    async def search(self, query: str, **_kw) -> list[WebResult]:
        self.calls += 1
        await asyncio.sleep(0)
        if self.down:
            raise ApiUnavailable("searxng.internal: ReadTimeout")
        return []

    async def aclose(self) -> None: ...


def test_queries_that_fail_together_count_once_and_an_open_circuit_is_tried_again_after_a_minute():
    backend, now = _Outage(), [1000.0]
    run = RunSearch(backend, cap=60, clock=lambda: now[0])

    async def ask(*queries: str) -> None:
        await asyncio.gather(*(run.search(q) for q in queries))

    asyncio.run(ask("a", "b", "c", "d", "e", "f"))          # one blip, six queries on their way
    assert run.available and run.failures == 6
    asyncio.run(ask("g"))
    asyncio.run(ask("h"))
    assert not run.available and backend.calls == 8
    now[0] += 59
    asyncio.run(ask("i"))
    assert backend.calls == 8
    now[0] += 1
    asyncio.run(ask("j", "k", "l"))                          # one of them finds out; it is still down
    assert backend.calls == 9 and not run.available
    now[0] += 60
    backend.down = False
    asyncio.run(ask("m"))
    assert run.available
    asyncio.run(ask("n", "o"))
    assert backend.calls == 12


def test_a_probe_that_is_cancelled_does_not_leave_the_circuit_waiting_for_it():
    backend, now = _Outage(), [1000.0]
    run = RunSearch(backend, cap=60, clock=lambda: now[0])

    async def go() -> None:
        for q in ("a", "b", "c"):
            await run.search(q)
        now[0] += 60
        probe = asyncio.create_task(run.search("d"))
        await asyncio.sleep(0)
        assert not run.available
        probe.cancel()
        with pytest.raises(asyncio.CancelledError):
            await probe
        assert run.available

    asyncio.run(go())
