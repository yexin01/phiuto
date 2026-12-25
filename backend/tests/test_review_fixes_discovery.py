"""Discovery, the keyed providers, the open sources and the place IDs: a candidate's own address, one broken page, what
counts as asked, what an erasure and an age limit remove.

Every company and person here is invented; pages, search answers and every service come from memory.
"""

from __future__ import annotations

import asyncio
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
import pytest

from phiuto import places_google
from phiuto.apiclient import ApiUnavailable
from phiuto.llm import Meter
from phiuto.registers import RegisterQuery, Wikidata
from phiuto.searchapis import KeyedSearch, Linkup
from phiuto.urls import registrable_domain
from phiuto.websearch import WebResult
from tests.test_discovery_fixes import _discovery, _goal, _page, _plan, _Search
from tests.test_places_google import Google, _not_stopped, check, company, db, on  # noqa: F401  (fixtures)

# ── a candidate is read from the address the hit had ────────────────────────


def test_a_search_hits_own_scheme_and_host_are_the_candidates_website(settings, store):
    hits = [WebResult(url="https://www.acme-verkstad.example/sv/", title="Acme Verkstad"),
            WebResult(url="http://butik.berg-metall.example/", title="Berg Metall"),
            WebResult(url="https://user:pw@www.nordplast.example/en", title="Nordplast")]
    disc = _discovery(settings, store, search=_Search({"verkstad": hits}))
    disc.plan = _plan(("verkstad", "companies"))
    found = asyncio.run(disc.wave(1, [], 5))
    assert [(c.domain, c.website) for c in found] == [
        ("acme-verkstad.example", "https://www.acme-verkstad.example/"),   # a site may answer on www. and nowhere else
        ("berg-metall.example", "http://butik.berg-metall.example/"),
        ("nordplast.example", "https://www.nordplast.example/")]             # never with somebody's credentials


def test_a_list_link_keeps_its_host_too_and_loses_only_its_path(settings, store):
    listing = "https://forbundet.example/medlemmar"
    members = [(f"Medlem {i} Verkstad", f"https://www.medlem{i}.example/om-oss?ref=lista") for i in range(4)]
    disc = _discovery(settings, store, pages=(_page(listing, "Medlemmar", links=members),))
    found = asyncio.run(disc._mine_list_page(listing))
    assert [c.website for c in found] == [f"https://www.medlem{i}.example/" for i in range(4)]


def test_firms_under_a_two_label_suffix_are_each_their_own_company(settings, store):
    hits = [WebResult(url="https://www.alfa-metal.com.gr/", title="Alfa Metal"),
            WebResult(url="https://www.beta-plast.com.gr/", title="Beta Plast"),
            WebResult(url="https://gamma-tools.com.cy/", title="Gamma Tools"),
            WebResult(url="https://delta-ipar.co.hu/", title="Delta Ipar")]
    disc = _discovery(settings, store, search=_Search({"q": hits}), goal=_goal(["Greece", "Cyprus", "Hungary"]))
    disc.plan = _plan(("q", "companies"))
    found = asyncio.run(disc.wave(1, [], 10))
    assert [(c.domain, c.website) for c in found] == [
        ("alfa-metal.com.gr", "https://www.alfa-metal.com.gr/"),
        ("beta-plast.com.gr", "https://www.beta-plast.com.gr/"),       # was dropped as a second "com.gr"
        ("gamma-tools.com.cy", "https://gamma-tools.com.cy/"),
        ("delta-ipar.co.hu", "https://delta-ipar.co.hu/")]


@pytest.mark.parametrize("suffix", [
    "com.gr", "com.cy", "com.mt", "com.ro", "com.hr", "co.hu",                          # commercial, once missing
    "org.gr", "net.cy", "org.mt", "org.ro", "org.hu", "com.lv", "com.ee", "net.pl", "org.es", "net.pt", "com.fr",
    "org.se", "co.at", "or.at"])
def test_a_companys_two_label_suffix_is_never_read_as_the_company(suffix):
    assert registrable_domain(f"https://www.acme.{suffix}/x") == f"acme.{suffix}"
    assert registrable_domain(f"https://shop.acme.{suffix}/") == f"acme.{suffix}"
    assert registrable_domain(f"https://acme.{suffix}/") != registrable_domain(f"https://other.{suffix}/")


# ── one broken page costs that page and nothing else ─────────────────────────


def test_a_broken_rel_next_link_keeps_everything_the_tier_had_accepted(settings, store):
    good, bad = "https://forbund.example/medlemmar", "https://annat.example/lista"
    members = [(f"Firma {c}", f"https://firma{c}.example/") for c in "abcde"]
    others = [(f"Bolag {c}", f"https://bolag{c}.example/") for c in "fghij"]
    search = _Search({"medlem": [WebResult(url=good, title="Medlemmar"), WebResult(url=bad, title="Lista")]})
    disc = _discovery(settings, store, search=search, pages=(
        _page(good, "Medlemmar", links=members),
        _page(bad, "Lista", links=others, head='<link rel="next" href="http://[2">')))
    disc.plan = _plan(("medlem lista", "list"))
    found = asyncio.run(disc.wave(1, [], 20))
    assert [c.domain for c in found] == [f"firma{c}.example" for c in "abcde"] + [f"bolag{c}.example" for c in "fghij"]


def test_a_numbered_link_that_is_no_address_without_its_number_is_passed_over(settings, store):
    """"http://page/2/[x" is a link a page can hold; with "/page/2" cut out of it, what is left is no address."""
    base = "https://forbundet.example/medlemmar"
    first = [(f"Medlem {i} Verkstad", f"https://medlem{i}.example/") for i in range(4)]
    second = [(f"Medlem {i} Verkstad", f"https://medlem{i}.example/") for i in range(4, 8)]
    pages = (_page(base, "Medlemmar", links=[*first, ("2", "http://page/2/[x"), ("2", f"{base}?page=2")]),
             _page(f"{base}?page=2", "Medlemmar", links=second))
    disc = _discovery(settings, store, pages=pages)
    found = asyncio.run(disc._mine_list_page(base))
    assert [c.domain for c in found if c.domain.startswith("medlem")] == [f"medlem{i}.example" for i in range(8)]


# ── a plan query is used when it is sent ─────────────────────────────────────


class _Keyed(_Search):
    name = "linkup"


def _keyed_only(settings, store, backend: _Search, *, eur: float = 0.01) -> Any:
    """A key and no free search: what an operator who only adds a key has."""
    disc = _discovery(settings, store)
    disc.sources.paid_search = "fallback"
    disc.sources.keyed = KeyedSearch([(backend, eur)], cap=60)          # type: ignore[list-item]
    disc.plan = _plan(*[(f"q{i}", "companies") for i in range(9)])
    return disc


def test_a_query_a_full_wave_never_sent_is_the_next_waves(settings, store):
    backend = _Keyed({f"q{i}": [WebResult(url=f"https://firma{i}{j}.example/", title=f"Firma {i}{j}",
                                         engines=("linkup",))
                                for j in range(2)] for i in range(9)})
    disc = _keyed_only(settings, store, backend)
    for wave in (1, 2, 3):
        assert len(asyncio.run(disc.wave(wave, [], 2))) == 2
    assert backend.queries == ["q0", "q1", "q2"] and disc._query_cursor == 3


def test_a_failed_request_uses_up_the_query_it_sent_and_no_other(settings, store):
    class _Down(_Keyed):
        async def search(self, query: str, **kw: Any) -> list[WebResult]:
            await super().search(query, **kw)
            raise ApiUnavailable("api.linkup.so: HTTP 500", status=500)

    backend = _Down()
    disc = _keyed_only(settings, store, backend)
    asyncio.run(disc.wave(1, [], 5))
    assert backend.queries == ["q0"] and disc._query_cursor == 1
    asyncio.run(disc.wave(2, [], 5))
    assert backend.queries == ["q0", "q1"] and disc._query_cursor == 2


def test_a_query_the_euro_ceiling_refused_is_not_used_up(settings, store):
    backend = _Keyed()
    disc = _keyed_only(settings, store, backend, eur=1000.0)
    asyncio.run(disc.wave(1, [], 5))
    assert backend.queries == [] and disc._query_cursor == 0


# ── a request is a request ───────────────────────────────────────────────────


@pytest.mark.parametrize("status", [429, 504])
def test_the_query_cap_and_the_booking_count_every_request_sent(settings, status):
    """ADR-0026: at most the cap's number of requests, each booked before it is sent."""
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(status, json={"error": {"code": "BUSY"}})

    linkup = Linkup("fake-" + "k" * 20, user_agent="t/0", transport=httpx.MockTransport(handler), min_interval_s=0.0)
    keyed, meter = KeyedSearch([(linkup, 0.01)], cap=2), Meter(4.0, settings)

    async def go() -> None:
        for i in range(5):
            await keyed.search(f"q{i}", meter=meter)

    asyncio.run(go())
    assert (len(seen), keyed.used) == (2, 2) and meter.total_eur == pytest.approx(0.02)


# ── "too many requests" is not answered with another one ─────────────────────


class _Busy:
    """Wikidata, whose query service answers 429: to the country look-up, or (``companies``) to the company query."""

    def __init__(self, at: str) -> None:
        self.at, self.asked = at, []

    async def get_json(self, url: str, params: dict[str, Any] | None = None, **_kw: Any) -> Any:
        if "sparql" not in url:
            return {"search": [{"id": "Q1"}]}
        kind = "country" if "P297" in (params or {})["query"] else "companies"
        self.asked.append(kind)
        if kind == self.at:
            raise ApiUnavailable("query.wikidata.org: HTTP 429", status=429)
        return {"results": {"bindings": [{"x": {"value": "http://www.wikidata.org/entity/Q34"}}]}}


@pytest.mark.parametrize("at, sent", [("companies", ["country", "companies"]), ("country", ["country"])])
def test_a_429_from_the_query_service_ends_what_the_run_asks_of_it(settings, store, monkeypatch, at, sent):
    monkeypatch.setattr("phiuto.registers._WD_COUNTRY", {})
    api = _Busy(at)
    register = Wikidata(api, None)  # type: ignore[arg-type]
    disc = _discovery(settings, store, registers=[register], goal=_goal(["Europe"]))
    disc.plan = _plan()
    disc.plan.industry_terms = ["manufacturing"]
    assert asyncio.run(disc.wave(1, [], 10)) == []
    assert api.asked == sent                       # not the plain query after it, and no other country's after that
    asyncio.run(disc.wave(2, [], 10))
    assert api.asked == sent


def test_an_answer_already_held_is_still_given_after_a_429(store, monkeypatch):
    monkeypatch.setattr("phiuto.registers._WD_COUNTRY", {"NO": "Q20", "DK": "Q35"})

    class _Once(_Busy):
        async def get_json(self, url: str, params: dict[str, Any] | None = None, **kw: Any) -> Any:
            if "sparql" in url and "wd:Q20" in (params or {})["query"]:
                return {"results": {"bindings": [{"c": {"value": "http://www.wikidata.org/entity/Q7"},
                                                  "name": {"value": "Berg Metall"},
                                                  "site": {"value": "https://bergmetall.example/"}}]}}
            return await super().get_json(url, params, **kw)

    api = _Once("companies")
    register = Wikidata(api, store)                                      # type: ignore[arg-type]
    norway, denmark = (RegisterQuery(country=c, industry_terms=("metalworking",), limit=5) for c in ("NO", "DK"))
    assert [h.name for h in asyncio.run(register.enumerate(norway)).hits] == ["Berg Metall"]
    with pytest.raises(ApiUnavailable):
        asyncio.run(register.enumerate(denmark))
    assert [h.name for h in asyncio.run(register.enumerate(norway)).hits] == ["Berg Metall"]
    assert api.asked == ["companies"]


# ── an erasure reaches the place IDs ─────────────────────────────────────────


def _link(store, key: str, *, days: int = 0) -> None:
    linked = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
    store.write("INSERT INTO place_links(company,place_id,run_id,linked_at) VALUES(?,?,?,?)",
                (key, "ChIJabc", "r1", linked))


def _links(store) -> list[str]:
    return [r["company"] for r in store.rows("SELECT company FROM place_links ORDER BY company")]


@pytest.mark.parametrize("domain", [
    "siavash-bolourchi.example",            # a sole trader whose own domain is the name
    "sb-redovisning.example",               # …or is not: the row is a cached ID and is simply looked up again
    "siavash-bolourchi.hemsida24.se",       # …or is on a hosting platform
])
def test_erasing_a_person_drops_the_place_id_of_their_company(store, domain):
    _link(store, domain)
    _link(store, "hallsta-verkstad.example")
    report = store.erase_person_report("Siavash Bolourchi", domain)
    assert _links(store) == ["hallsta-verkstad.example"]
    assert report["runs_rewritten"] == 0


def test_erasing_a_person_by_their_companys_web_address_drops_it_too(store):
    _link(store, "siavash-bolourchi.example")
    store.erase_person_report("Siavash Bolourchi", "https://www.siavash-bolourchi.example/kontakt")
    assert _links(store) == []


# ── a place ID past its limit leaves the table where nothing sweeps ──────────


def test_a_link_past_its_limit_is_removed_even_when_google_names_no_place(db, on):
    _link(db, "hallsta-verkstad.example", days=400)
    assert check(db, on, Google(places=[])) is None
    assert _links(db) == []


def test_any_check_removes_every_link_past_its_limit_and_keeps_the_younger(db, on):
    _link(db, "old.example", days=400)
    _link(db, "young.example", days=places_google.LINK_DAYS - 5)
    check(db, on, Google())
    assert _links(db) == ["hallsta-verkstad.example", "young.example"]


def test_a_link_past_its_limit_is_removed_while_the_check_is_stopped(db, on, monkeypatch):
    _link(db, "hallsta-verkstad.example", days=400)
    monkeypatch.setattr(places_google, "_stopped", "stopped")
    with pytest.raises(places_google.Refused):
        check(db, on, Google())
    assert _links(db) == []


def test_a_database_that_cannot_remove_an_old_link_does_not_fail_the_check(db, on, monkeypatch):
    _link(db, "hallsta-verkstad.example", days=400)
    write = db.write

    def locked(sql: str, params: tuple = ()) -> int:
        if sql.lstrip().upper().startswith("DELETE"):
            raise sqlite3.OperationalError("database is locked")
        return write(sql, params)

    monkeypatch.setattr(db, "write", locked)
    google = Google()
    listing = check(db, on, google)
    assert listing is not None and google.masks[0] == places_google.LINK_MASK      # the old ID was not used
    assert company()["domain"] in _links(db)
