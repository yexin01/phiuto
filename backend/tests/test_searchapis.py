"""The keyed search providers (docs/adr/0026). No network: each API is an ``httpx.MockTransport`` answering in the shape
its documentation gives, and neither has been run live. Keys are built at run time.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

import httpx
import pytest

from phiuto import doctor, searchapis
from phiuto.apiclient import ApiUnavailable
from phiuto.config import Settings, get_settings
from phiuto.context import Ctx
from phiuto.discover import Discovery
from phiuto.hosting import HostingConfigError, load_hosting
from phiuto.llm import Meter
from phiuto.models import BuyingRole, GoalSpec, Icp, ModelField, ProductModel
from phiuto.offline import OfflineLLM
from phiuto.schemas import DiscoveryPlanOut, SearchQueryOut
from phiuto.searchapis import KeyedSearch, Linkup, Mojeek, ProviderClosed
from phiuto.sources import Sources, make_sources
from phiuto.store import Store
from phiuto.websearch import RunSearch, WebResult
from tests.test_hosting import GOOD
from tests.test_public_mode import ENV as PUBLIC

KEY = "fake-" + "k" * 30
LINKUP_OK = {"results": [
    {"type": "text", "name": "Berg Metall", "url": "https://bergmetall.example/?utm_source=x", "content": "Vi svetsar."},
    {"type": "image", "name": "Logga", "url": "https://bergmetall.example/logo.png"},
    {"type": "text", "name": "Profil", "url": "https://www.linkedin.com/company/berg", "content": "x"}]}
MOJEEK_OK = {"response": {"status": "OK", "head": {"results": 1}, "results": [
    {"url": "https://bergmetall.example/om-oss", "title": "Om oss", "desc": "Vi svetsar.", "pdate": "2026-01-05"}]}}


@pytest.fixture(autouse=True)
def _no_waiting(monkeypatch):
    monkeypatch.setattr(searchapis, "_RETRY_AFTER_S", 0.0)


def _mock(*answers: Any) -> tuple[httpx.MockTransport, list[httpx.Request]]:
    """Answers in turn, the last one repeated: a ``(status, body)`` pair, or an exception to raise."""
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        answer = answers[min(len(seen), len(answers)) - 1]
        if isinstance(answer, Exception):
            raise answer
        status, body = answer
        return httpx.Response(status, json=body)

    return httpx.MockTransport(handler), seen


def _linkup(*answers: Any) -> tuple[Linkup, list[httpx.Request]]:
    transport, seen = _mock(*answers)
    return Linkup(KEY, user_agent="t/0", transport=transport, min_interval_s=0.0), seen


def _mojeek(*answers: Any) -> tuple[Mojeek, list[httpx.Request]]:
    transport, seen = _mock(*answers)
    return Mojeek(KEY, user_agent="t/0", transport=transport, min_interval_s=0.0), seen


# ── Linkup ───────────────────────────────────────────────────────────────────


def test_linkup_is_asked_as_documented_and_its_results_carry_its_name():
    linkup, seen = _linkup((200, LINKUP_OK))
    results = asyncio.run(linkup.search("svetsverkstad skåne", max_results=10))
    [request] = seen
    assert (request.method, str(request.url)) == ("POST", "https://api.linkup.so/v1/search")
    assert request.headers["authorization"] == f"Bearer {KEY}" and KEY not in request.content.decode()
    body = json.loads(request.content)
    assert (body["q"], body["depth"], body["outputType"], body["maxResults"]) == (
        "svetsverkstad skåne", "standard", "searchResults", 10)
    assert "linkedin.com" in body["excludeDomains"]
    # the image is not a result, the tracking parameter is gone, and a host the gateway refuses is not returned
    assert [(r.url, r.title, r.engines) for r in results] == [
        ("https://bergmetall.example/", "Berg Metall", ("linkup",))]


def test_linkup_saying_it_found_nothing_is_an_empty_answer_not_a_failure():
    linkup, seen = _linkup((400, {"error": {"code": "SEARCH_QUERY_NO_RESULT", "message": "none"}}))
    assert asyncio.run(linkup.search("q")) == [] and len(seen) == 1


@pytest.mark.parametrize("status, code", [(429, "INSUFFICIENT_FUNDS_CREDITS"), (401, "UNAUTHORIZED"), (403, "")])
def test_linkup_out_of_credit_or_refusing_the_key_is_closed_and_not_retried(status, code):
    linkup, seen = _linkup((status, {"error": {"code": code, "message": f"about {KEY}"}}))
    with pytest.raises(ProviderClosed) as refused:
        asyncio.run(linkup.search("q"))
    assert len(seen) == 1 and KEY not in str(refused.value)


def test_linkup_too_many_requests_is_tried_once_more():
    busy = (429, {"error": {"code": "TOO_MANY_REQUESTS"}})
    linkup, seen = _linkup(busy, (200, LINKUP_OK))
    assert len(asyncio.run(linkup.search("q"))) == 1 and len(seen) == 2
    linkup, seen = _linkup(busy)
    with pytest.raises(ApiUnavailable, match="HTTP 429"):
        asyncio.run(linkup.search("q"))
    assert len(seen) == 2


def test_an_answer_of_another_shape_is_unavailable_not_a_crash():
    for provider, _seen in (_linkup((200, {"results": 7})), _mojeek((200, ["nope"])), _mojeek((200, {"response": {}}))):
        with pytest.raises(ApiUnavailable):
            asyncio.run(provider.search("q"))


# ── Mojeek ───────────────────────────────────────────────────────────────────


def test_mojeek_is_asked_as_documented_and_its_results_carry_its_name():
    mojeek, seen = _mojeek((200, MOJEEK_OK))
    results = asyncio.run(mojeek.search("svetsverkstad skåne", language="sv", max_results=10))
    [request] = seen
    assert (request.method, request.url.host, request.url.path) == ("GET", "api.mojeek.com", "/search")
    params = dict(request.url.params)
    assert (params["q"], params["api_key"], params["fmt"], params["t"], params["s"], params["date"]) == (
        "svetsverkstad skåne", KEY, "json", "10", "1", "1")
    assert (params["lb"], params["rb"]) == ("SV", "SE")
    assert [(r.url, r.snippet, r.engines, r.published) for r in results] == [
        ("https://bergmetall.example/om-oss", "Vi svetsar.", ("mojeek",), "2026-01-05")]


def test_mojeek_with_nothing_found_is_empty_and_its_daily_limit_closes_it():
    mojeek, _seen = _mojeek((200, {"response": {"status": "OK", "head": {}, "results": []}}))
    assert asyncio.run(mojeek.search("q")) == []
    mojeek, _seen = _mojeek((200, {"response": {"status": f"ERROR: daily limit reached for {KEY}"}}))
    with pytest.raises(ProviderClosed) as refused:
        asyncio.run(mojeek.search("q"))
    assert KEY not in str(refused.value)
    mojeek, _seen = _mojeek((429, {}))
    with pytest.raises(ApiUnavailable, match="HTTP 429"):
        asyncio.run(mojeek.search("q"))


# ── pinned to one host ───────────────────────────────────────────────────────


@pytest.mark.parametrize("make", [_linkup, _mojeek])
def test_a_provider_follows_no_redirect_and_reaches_no_other_host(make):
    provider, seen = make((302, {}))
    with pytest.raises(ApiUnavailable, match="HTTP 302"):
        asyncio.run(provider.search("q"))
    assert len(seen) == 1
    with pytest.raises(ApiUnavailable, match="allow-list"):
        asyncio.run(provider._api.answer("GET", "https://elsewhere.example/search"))
    assert len(seen) == 1
    assert provider._api._client.trust_env is False


def test_the_key_reaches_no_log_and_no_error(caplog):
    caplog.set_level(logging.DEBUG)
    failure = httpx.ConnectError(f"cannot connect to https://api.mojeek.com/search?api_key={KEY}")
    mojeek, _seen = _mojeek(failure)
    linkup, _seen = _linkup(RuntimeError(f"boom {KEY}"))
    with pytest.raises(ApiUnavailable) as refused:
        asyncio.run(mojeek.search("q"))
    assert KEY not in str(refused.value) and refused.value.__cause__ is None
    assert refused.value.__suppress_context__                       # no traceback prints the request's address
    keyed = KeyedSearch([(linkup, 0.01), (mojeek, 0.01)])
    assert asyncio.run(keyed.search("q", meter=_meter(1.0))) == ("", None)
    mojeek, _seen = _mojeek((200, MOJEEK_OK))
    asyncio.run(mojeek.search("q"))                                 # httpx's own request line would name the key
    assert KEY not in caplog.text and "ConnectError" not in str(refused.value.__cause__)


# ── the guard around them ────────────────────────────────────────────────────


def _meter(budget_eur: float) -> Meter:
    return Meter(budget_eur, Settings(offline=True))


def test_a_request_is_booked_before_it_is_sent_and_the_cap_and_the_budget_hold():
    linkup, seen = _linkup((200, LINKUP_OK))
    meter = _meter(0.025)
    keyed = KeyedSearch([(linkup, 0.01)], cap=10)
    for _ in range(4):
        asyncio.run(keyed.search("q", meter=meter))
    assert len(seen) == 2 and meter.total_eur == pytest.approx(0.02)           # a third would pass the ceiling
    linkup, seen = _linkup((200, LINKUP_OK))
    keyed = KeyedSearch([(linkup, 0.0)], cap=1)
    for _ in range(3):
        asyncio.run(keyed.search("q", meter=_meter(1.0)))
    assert len(seen) == 1 and not keyed.available


def test_the_second_provider_is_asked_only_when_the_first_cannot_answer():
    linkup, first = _linkup((429, {"error": {"code": "INSUFFICIENT_FUNDS_CREDITS"}}))
    mojeek, second = _mojeek((200, MOJEEK_OK))
    keyed, meter = KeyedSearch([(linkup, 0.01), (mojeek, 0.02)]), _meter(1.0)
    for _ in range(3):
        name, results = asyncio.run(keyed.search("q", meter=meter))
        assert name == "mojeek" and results
    assert (len(first), len(second)) == (1, 3)                                  # closed after saying so once
    assert meter.lines["search.linkup"].calls == 1 and meter.lines["search.mojeek"].calls == 3


def test_a_provider_that_keeps_failing_is_given_up_on():
    linkup, seen = _linkup((500, {}))
    keyed = KeyedSearch([(linkup, 0.0)])
    for _ in range(6):
        assert asyncio.run(keyed.search("q", meter=_meter(1.0))) == ("", None)
    assert len(seen) == 3


# ── configured, refused, described ───────────────────────────────────────────


def _settings(tmp_path, **kw) -> Settings:
    return Settings(**{"data_dir": tmp_path, "registers": False, **kw})


def test_the_providers_exist_only_for_an_operator_who_holds_a_key(tmp_path):
    store = Store(_settings(tmp_path).db_path)
    assert make_sources(_settings(tmp_path), store).keyed is None
    both = _settings(tmp_path, linkup_api_key=KEY, mojeek_api_key=KEY, search_query_cap=7)
    built = make_sources(both, store)
    assert built.keyed is not None and built.keyed.names == ["linkup", "mojeek"] and built.keyed.cap == 7
    assert KEY not in repr(both)
    asyncio.run(built.aclose())
    for off in ({"offline": True}, {"paid_search": "never"}, {"visitor": True}):
        assert make_sources(_settings(tmp_path, linkup_api_key=KEY, **off), store).keyed is None, off


def test_the_keys_and_the_booked_costs_come_from_the_environment(monkeypatch, tmp_path):
    import phiuto.config as config
    monkeypatch.setattr(config, "load_env", lambda: {
        "PHIUTO_DATA_DIR": str(tmp_path), "LINKUP_API_KEY": f" {KEY} ", "MOJEEK_API_KEY": KEY,
        "PHIUTO_LINKUP_EUR_PER_CALL": "-4", "PHIUTO_MOJEEK_EUR_PER_CALL": "0.003"})
    s = get_settings()
    assert (s.linkup_api_key, s.mojeek_api_key) == (KEY, KEY)
    assert (s.linkup_eur_per_call, s.mojeek_eur_per_call) == (0.0, 0.003)      # never negative: it would refund the run
    assert Settings(data_dir=tmp_path).linkup_eur_per_call == 0.01


@pytest.mark.parametrize("name", ["LINKUP_API_KEY", "MOJEEK_API_KEY"])
@pytest.mark.parametrize("base,mode", [(GOOD, "hosted"), (PUBLIC, "public")])
def test_a_hosted_or_public_server_refuses_a_provider_key(base, mode, name):
    assert load_hosting(base).mode == mode
    with pytest.raises(HostingConfigError) as refused:
        load_hosting({**base, name: KEY})
    assert f"{name} must NOT be set in {mode} mode" in str(refused.value) and KEY not in str(refused.value)


def test_the_doctor_says_when_a_provider_is_on_and_never_prints_its_key(tmp_path):
    checks = doctor._optional(_settings(tmp_path, linkup_api_key=KEY))
    [line] = [c for c in checks if c.name == "Linkup search"]
    assert line.level == doctor.WARN and "ON" in line.detail and KEY not in line.detail
    assert not [c for c in checks if c.name == "Mojeek search"]


# ── in the ladder ────────────────────────────────────────────────────────────


class _Free:
    name = "searxng"

    async def search(self, _query: str, **_kw: Any) -> list[WebResult]:
        return [WebResult(url="https://gratis.example/", title="Gratis AB", engines=("wikipedia",))]

    async def aclose(self) -> None: ...


def _ladder(settings, store, *, paid_search: str = "fallback") -> tuple[Discovery, list[httpx.Request]]:
    linkup, seen = _linkup((200, {"results": [
        {"type": "text", "name": "Betald AB", "url": "https://betald.example/", "content": "snippet"}]}))
    sources = Sources(web=RunSearch(_Free()), keyed=KeyedSearch([(linkup, 0.01)]), paid_search=paid_search)
    store.create_run("k", "nordlys.example", {})
    ctx = Ctx(run_id="k", s=settings, store=store, gw=None, llm=OfflineLLM(settings, 2.0),  # type: ignore[arg-type]
              sources=sources)
    goal = GoalSpec(statement="Manufacturers", geographies=["Sweden"],
                    persona=[BuyingRole(function="operations", titles=["platschef"])])
    model = ProductModel(seller_name="Nordlys", seller_domain="nordlys.example", offer=ModelField(value="x"),
                         category=ModelField(value="Software"), icp=Icp(sectors=["Manufacturing"]))
    disc = Discovery(ctx, goal, model, {"nordlys.example"}, [])
    disc.plan = DiscoveryPlanOut(industry_classes=[], industry_terms=[], language="sv",
                                 queries=[SearchQueryOut(query="verkstad skåne", kind="companies")])
    return disc, seen


def test_a_keyed_provider_is_asked_only_for_what_the_free_tier_left(settings, store):
    disc, seen = _ladder(settings, store)
    found = asyncio.run(disc.wave(1, [], need=3))
    assert [c.domain for c in found] == ["gratis.example", "betald.example"] and len(seen) == 1
    paid = found[1]
    assert paid.source_name == "web search (linkup)" and paid.origin_note == "Web search (linkup) for: verkstad skåne"
    assert disc.ctx.llm.meter.lines["search.linkup"].est_eur == pytest.approx(0.01)
    rows = [r for r in store.sources_after("k", 0) if r["engine"] == "linkup"]
    assert [(r["kind"], r["tier"], r["url"], r["title"], r["snippet"]) for r in rows] == [
        ("query", "paid", "", "", ""), ("hit", "paid", "https://betald.example/", "", "")]
    said = json.dumps([store.events_after("k", 0), store.sources_after("k", 0)], default=str)
    assert '"engine": "linkup"' in said and KEY not in said


@pytest.mark.parametrize("paid_search, need", [("fallback", 1), ("never", 5)])
def test_a_keyed_provider_is_not_asked_when_the_free_tier_sufficed_or_paid_search_is_off(settings, store,
                                                                                         paid_search, need):
    disc, seen = _ladder(settings, store, paid_search=paid_search)
    assert [c.domain for c in asyncio.run(disc.wave(1, [], need=need))] == ["gratis.example"]
    assert seen == []
