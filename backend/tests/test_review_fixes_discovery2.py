"""Where discovery learns from a seller's customers, what it sends out to do so, what it remembers of a lookup that
failed, whose staff a quoted voice is, which firm a Polish regional address is, and what the seller's crawl keeps.

No key and no network: registers, search and pages are stand-ins. Every company and person is invented.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

from phiuto import crawl, understand
from phiuto.gateway import FetchResult
from phiuto.registers import RegisterHit
from phiuto.registers_customers import match_customers
from phiuto.seed import _accept
from phiuto.sources import Sources
from phiuto.urls import registrable_domain
from phiuto.websearch import WebResult
from tests.test_discovery_recall import (_discovery, _events, _goal, _model, _record, _Register, _row)
from tests.test_people_extraction import DOMAIN, Model, card, context, grid, page, read, said


def _printing(*lines: str, url: str = "https://nordlys.example/kunder") -> FetchResult:
    html = "<html><body><main>" + "".join(f"<p>{line}</p>" for line in lines) + "</main></body></html>"
    return FetchResult(url=url, final_url=url, outcome="ok", html=html, fetched_at="2026-01-01T00:00:00+00:00")


def _prepared(settings, store, registers: list[Any], customers: list[str], *, site: list[str] | None = None,
              run_id: str = "r", **kw: Any):
    """Discovery after ``prepare``, for a seller whose site prints ``site`` (every customer, unless the test says)."""
    disc = _discovery(settings, store, Sources(registers=registers), model=_model(customers), run_id=run_id, **kw)
    disc.ctx.seller_site = [_printing(*(customers if site is None else site))]
    asyncio.run(disc.prepare())
    return disc


# ── customers are looked up only where the goal looks ────────────────────────


def test_customers_are_looked_up_only_in_the_registers_of_the_goals_countries(settings, store):
    customers = ["Hallsta Verkstad", "Berga Smide"]
    se = _Register("se", "SE", counts={"6201": 5})
    no = _Register("no", "NO", counts={"5610": 30, "4120": 8}, known={
        "Hallsta Verkstad": [_record("Hallsta Verkstad AS", "911000001", country="NO", code="5610")],
        "Berga Smide": [_record("Berga Smide AS", "911000002", country="NO", code="4120")]})
    disc = _prepared(settings, store, [se, no], customers)
    assert se.looked_up == customers and no.looked_up == []
    assert disc.codes == ["6201"] and not disc.customers.matched


@pytest.mark.parametrize("written, registered, same", [
    ("Nordwerk GmbH", "Nordwerk AS", False),
    ("Nordwerk AB", "Nordwerk Oy", False),
    ("Nordwerk AB", "Aktiebolaget Nordwerk", True),           # one form, spelled out
    ("Nordwerk AS", "Nordwerk ASA", True),                    # one company form, listed or not
    ("Nordwerk Oy", "Nordwerk Oyj", True),
    ("Nordwerk Ltd", "Nordwerk Limited", True),
    ("Nordwerk", "Nordwerk AS", True),                        # nothing written to contradict
])
def test_a_single_hit_under_another_legal_form_is_not_the_customer(written, registered, same):
    register = _Register("no", "NO", known={written: [_record(registered, "911000009", country="NO")]})
    target = asyncio.run(match_customers([written], [register]))
    assert bool(target.matched) is same


def test_a_namesake_of_another_form_is_not_turned_away_as_a_customer(settings, store):
    register = _Register("no", "NO", counts={"6201": 5}, known={
        "Nordwerk GmbH": [_record("Nordwerk AS", "911000009", country="NO", code="5610")]})
    disc = _prepared(settings, store, [register], ["Nordwerk GmbH"], goal=_goal(["Norway"]))
    hit = _row("Nordwerk AS", "911000009", "nordwerk.example", country="NO")
    assert not disc._is_named_customer(hit) and disc.rejected == []


# ── a name from the client's own list is sent to no register ─────────────────


def test_only_a_name_the_sellers_own_site_prints_is_looked_up(settings, store, monkeypatch):
    home = _printing("Vi levererar till Hallsta Verkstad sedan 2019.", url="https://nordlys.example/")
    upload = _printing("Referens: Dokument Gjuteri", url="upload://deck/referenser.pdf")

    async def site(_ctx: Any, _website: str) -> list[FetchResult]:
        return [home]

    async def documents_of(_ctx: Any) -> list[FetchResult]:
        return [upload]

    monkeypatch.setattr(understand, "_crawl_site", site)
    monkeypatch.setattr(understand, "_document_pages", documents_of)
    register = _Register("se", "SE", counts={"6201": 5})
    disc = _discovery(settings, store, Sources(registers=[register]),
                      model=_model(["Hallsta Verkstad", "Dokument Gjuteri"]))
    understand._merge_listed_customers(disc.model, understand._Listed(names=["Listad Smide AB"]))
    asyncio.run(understand.crawl_seller(disc.ctx, "https://nordlys.example/"))
    asyncio.run(disc.prepare())
    assert register.looked_up == ["Hallsta Verkstad"]
    assert "Listad Smide AB" in disc.model.named_customers          # still an exclusion and a lookalike seed


def test_a_run_that_read_no_site_looks_nobody_up(settings, store):
    """A continuation starts from the stopped run's model and reads no site: it cannot tell a printed name from a
    listed one."""
    register = _Register("se", "SE", counts={"6201": 5})
    disc = _discovery(settings, store, Sources(registers=[register]), model=_model(["Hallsta Verkstad"]))
    disc.ctx.seller_site = ()
    asyncio.run(disc.prepare())
    assert register.looked_up == [] and disc.codes == ["6201"]


# ── the customers' head-count span orders the queue ──────────────────────────


class _Pages:
    async def fetch(self, url: str, **_kw: Any) -> FetchResult:
        return FetchResult(url=url, final_url=url, outcome="ok", html="<html><body><p>Fixture</p></body></html>",
                           fetched_at="2026-01-01T00:00:00+00:00")


def test_the_customers_span_orders_the_register_queue_and_leaves_no_company_out(settings, store):
    heads = {"stor": 3000, "okand": None, "lika": 400, "liten": 5, "snarlik": 200}
    rows = [_row(f"{name.title()} Verkstad AB", f"55612345{n:02}", f"{name}.example")
            for n, name in enumerate(heads)]
    for hit, employees in zip(rows, heads.values()):
        hit.employees = employees
    register = _Register("se", "SE", counts={"2562": 9}, rows=rows, known={
        "Hallsta Verkstad": [_record("Hallsta Verkstad AB", "1", employees=320)],
        "Berga Smide": [_record("Berga Smide AB", "2", employees=480)]})
    disc = _prepared(settings, store, [register], ["Hallsta Verkstad", "Berga Smide"], gw=_Pages())
    found = asyncio.run(disc.wave(1, [], 10))
    assert [c.domain.split(".")[0] for c in found] == ["lika", "snarlik", "stor", "okand", "liten"]
    assert register.queries and all((q.size_min, q.size_max) == (None, None) for q in register.queries)
    assert "employees" not in disc.universe_note()


# ── a page that could not be read just now ───────────────────────────────────


HOME = "<html><body><p>Hallsta Verkstad AB, org.nr 556123-4567.</p></body></html>"


class _Site:
    """The company's site at ``hallstaverkstad.se``, answering ``failure`` while there is one; other guesses are dead."""

    def __init__(self, failure: dict[str, Any] | None, *, home: str = HOME, at: str = "/") -> None:
        self.failure, self.home, self.at, self.asked = failure, home, at, []

    async def fetch(self, url: str, **_kw: Any) -> FetchResult:
        self.asked.append(url)
        if "//hallstaverkstad.se" not in url:
            return FetchResult(url=url, final_url=url, outcome="error", detail="the domain does not exist (DNS)")
        if self.failure and url.endswith(self.at):
            return FetchResult(url=url, final_url=url, **self.failure)
        return FetchResult(url=url, final_url=url, outcome="ok", html=self.home)


class _Directory:
    available, cap, used = True, 100, 0

    def __init__(self) -> None:
        self.queries: list[str] = []

    async def search(self, query: str, **_kw: Any) -> list[WebResult]:
        self.queries.append(query)
        return [WebResult(url="https://katalog.example/x", title="Katalog")]

    def refused_by_cap(self, _query: str) -> bool:
        return False


def _hallsta() -> RegisterHit:
    return RegisterHit(name="Hallsta Verkstad AB", orgnr="556123-4567", website="", city="Hallsta", country="SE",
                       register="Fixture register", licence="CC0", source_url="https://register.example/1")


def _resolve(settings, store, site: _Site, run_id: str, hit: RegisterHit | None = None) -> tuple[tuple[str, str], int]:
    search = _Directory()
    disc = _discovery(settings, store, Sources(web=search), gw=site, run_id=run_id)  # type: ignore[arg-type]
    return asyncio.run(disc._resolve_website(hit or _hallsta())), len(search.queries)


@pytest.mark.parametrize("failure", [
    {"outcome": "timeout", "detail": "timed out"},
    {"outcome": "error", "detail": "ConnectionError"},
    {"outcome": "http_error", "status": 503, "transient": True},
    {"outcome": "http_error", "status": 429, "transient": True},
    {"outcome": "gateway_refused", "detail": "the site asked us to wait", "transient": True},
])
def test_a_site_that_could_not_be_read_just_now_is_not_remembered_as_none(settings, store, failure):
    assert _resolve(settings, store, _Site(failure), "one")[0] == ("", "")
    assert _resolve(settings, store, _Site(None), "two")[0] == ("https://hallstaverkstad.se/", "number")


def test_a_legal_page_that_could_not_be_read_just_now_leaves_the_question_open(settings, store):
    home = '<html><body><p>Vi svetsar.</p><a href="/kontakt">Kontakt</a></body></html>'
    failing = _Site({"outcome": "timeout"}, home=home, at="/kontakt")
    assert _resolve(settings, store, failing, "one")[0] == ("", "")
    again = _Site(None, home=HOME)
    assert _resolve(settings, store, again, "two")[0] == ("https://hallstaverkstad.se/", "number")


@pytest.mark.parametrize("failure", [
    {"outcome": "http_error", "status": 404}, {"outcome": "blocked"}, {"outcome": "robots_refused"},
])
def test_a_site_that_answered_no_is_still_not_asked_again_for_a_while(settings, store, failure):
    assert _resolve(settings, store, _Site(failure), "one") == (("", ""), 1)
    later = _Site(None)
    assert _resolve(settings, store, later, "two") == (("", ""), 0) and later.asked == []


# ── somebody quoted on an about or contact page ──────────────────────────────

QUOTED = ("<h2>Därför väljer man oss</h2>" + grid(
    card("Maria Kundtestperson", "Inköpschef på Volvo", extra="<p>Hallsta har levererat i tid varje gång.</p>"),
    card("Olof Kundtestperson", "Underhållsledare på Scania", extra="<p>Snabb service.</p>")))


@pytest.mark.parametrize("path", ["om-oss", "kontakt"])
def test_a_quoted_customers_employee_on_an_about_or_contact_page_is_not_this_companys(settings, path):
    result = page(path, QUOTED)
    model = Model({result.url: [said("Maria Kundtestperson", "Inköpschef på Volvo"),
                                said("Olof Kundtestperson", "Underhållsledare")]})
    ctx, _ = context(settings, model)
    assert read(ctx, result) == []
    assert "people.other_organisation" in model.refused


@pytest.mark.parametrize("path", ["om-oss", "kontakt"])
def test_a_known_department_or_town_is_still_the_companys_own_there(settings, path):
    shown = f"<p>anna.maria.testperson@{DOMAIN}</p>"            # an address printed on the card is not running text
    cards = grid(card("Anna Testperson", "Ansvarig på Service", f"anna@{DOMAIN}", extra=shown),
                 card("Bo Testperson", "Platschef på Göteborgsfabriken"))
    ctx, _ = context(settings, Model())
    assert [p.name for p in read(ctx, page(path, cards))] == ["Anna Testperson", "Bo Testperson"]


# ── two firms on a Polish regional address ───────────────────────────────────


@pytest.mark.parametrize("suffix", ["waw.pl", "wroclaw.pl", "slask.pl", "info.pl", "sklep.pl"])
def test_a_polish_regional_or_functional_zone_is_no_company(suffix):
    assert registrable_domain(f"https://www.alfa.{suffix}/x") == f"alfa.{suffix}"
    assert registrable_domain(f"https://alfa.{suffix}/") != registrable_domain(f"https://beta.{suffix}/")


def test_two_firms_on_one_regional_zone_are_two_companies():
    rejected: list[Any] = []
    rows = [("Alfa Metal", "https://alfa-metal.waw.pl/", "", ""), ("Beta Plast", "https://beta-plast.waw.pl/", "", "")]
    got = _accept(_goal(["Poland"]), rows, "search", set(), rejected)
    assert [c.domain for c in got] == ["alfa-metal.waw.pl", "beta-plast.waw.pl"] and rejected == []


# ── what the seller's crawl keeps ────────────────────────────────────────────


def test_the_sellers_spider_keeps_no_page_without_the_sites_word_on_ai_use(monkeypatch, settings, store):
    """The spider reads no AI-use preference, so what it read must not answer for that address later, nor replace
    what the gateway stored with one."""
    body = ("<html><body><main>" + "".join(f"<p>Nordlys bygger pumpar till verk nummer {n} i Köping.</p>" for n in range(20))
            + "</main></body></html>")
    new, refused = "https://nordlys.example/om-oss", "https://nordlys.example/produkter"
    store.put_payload(refused, refused, 200, "text/html", body, ai_use="refused")

    async def spider(_start: str, _domain: str, **_kw: Any) -> list[dict[str, Any]]:
        return [{"url": new, "status": 200, "html": body}, {"url": refused, "status": 200, "html": body}]

    async def proxy() -> str:
        return ""

    monkeypatch.setattr(crawl, "crawl_site", spider)
    store.create_run("s", "nordlys.example", {})
    gw = SimpleNamespace(scraper=SimpleNamespace(egress_proxy_url=proxy), permits=None, report_fetch=lambda *a, **k: None)
    from phiuto.context import Ctx
    ctx = Ctx(run_id="s", s=settings, store=store, gw=gw, llm=None)  # type: ignore[arg-type]
    home = _printing("Nordlys.", url="https://nordlys.example/")
    assert [p.final_url for p in asyncio.run(understand._spider_crawl(ctx, home))] == [home.url, new, refused]
    assert store.get_payload(new) is None
    assert store.get_payload(refused)["ai_use"] == "refused"
