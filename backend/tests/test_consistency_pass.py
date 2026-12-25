"""One gate and one company identity, at every seam (docs/adr/0027, docs/adr/0026).

A page whose site refuses AI use reaches no model; each test runs a seam twice, with the preference honoured and with it
turned off, so that the gate is what keeps the words out. Every company and person here is invented.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import sqlite3
from contextlib import closing
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from phiuto import (
    ats, crawl, deliver, dnsfacts, documents, engine, newsroom, people, places_osm, qualify, registers_fr, research,
    signals, sitefacts, strategy, timeline, treg, understand,
)
from phiuto.apiclient import ApiClient
from phiuto.context import Ctx, site_map
from phiuto.discover import Discovery
from phiuto.evalkit import liverun
from phiuto.evalkit.__main__ import main as evalkit_main
from phiuto.evalkit.economics import summarise
from phiuto.gateway import FetchResult, Gateway
from phiuto.models import (
    BuyingRole, Company, ContactRoute, Criterion, CriterionResult, Evidence, GoalSpec, Icp, Lead, ModelField, Person,
    ProductModel, Rejected,
)
from phiuto.offline import OfflineLLM
from phiuto.politeness import may_be_read_by_a_model, model_may_use_words_of
from phiuto.qualify import Assessed
from phiuto.schemas import CandidatesOut
from phiuto.shown import ShownUrls
from phiuto.store import Store
from phiuto.websearch import WebResult

MARK = "Kvarnhjul"          # a word only the page that refuses (or its person) prints
NOW = "2026-12-01T00:00:00+00:00"

GOAL = GoalSpec(statement="Tillverkare i Sverige", n_leads=3, geographies=["Sweden"],
                persona=[BuyingRole(function="Sustainability", titles=["Hållbarhetschef"])])
MODEL = ProductModel(seller_name="Nordlys", seller_domain="nordlys.example", offer=ModelField(value="rapportering"),
                     category=ModelField(value="software"), icp=Icp(sectors=["Manufacturing"]))
COMPANY = Company(id="c1", name="Acme Pumpverk AB", domain="acme.example", website="https://acme.example/")
HOME = "https://acme.example/"

HONOURED = pytest.mark.parametrize("honoured", [True, False])


def _page(url: str, *lines: str, refused: bool = False, links: list[tuple[str, str]] | None = None,
          title: str = "") -> FetchResult:
    body = "".join(f"<p>{line}</p>" for line in lines)
    body += "".join(f'<a href="{href}">{text}</a>' for text, href in links or [])
    html = f"<html><head><title>{title}</title></head><body><main>{body}</main></body></html>"
    return FetchResult(url=url, final_url=url, status=200, html=html, content_type="text/html", fetched_at=NOW,
                       ai_use="refused" if refused else "")


class _Gateway:
    """Pages from memory; anything else cannot be reached."""

    def __init__(self, *pages: FetchResult) -> None:
        self.pages = {p.url: p for p in pages}

    async def fetch(self, url: str, **_kw: Any) -> FetchResult:
        return self.pages.get(url) or FetchResult(url=url, final_url=url, outcome="error", detail="not served")

    def held(self, url: str) -> FetchResult | None:
        return self.pages.get(url)


class _Jev:
    """Records everything a judgement was given; answers that nothing is certain."""

    def __init__(self) -> None:
        self.seen: list[str] = []

    async def evaluate_noul(self, *args: Any, **_kw: Any) -> float:
        self.seen.append(repr(args))
        return 0.5

    async def evaluate_nouls(self, *args: Any, **_kw: Any) -> dict[str, float]:
        self.seen.append(repr(args))
        return {}

    async def evaluate_choice(self, *args: Any, **_kw: Any) -> tuple[str, float]:
        self.seen.append(repr(args))
        return "other", 0.1


def _off(settings, honoured: bool, **more: Any):
    return dataclasses.replace(settings, honour_ai_preferences=honoured, **more)


def _ctx(settings, store, *pages: FetchResult, llm: Any = None, jev: Any = None, run_id: str = "c1") -> Ctx:
    store.create_run(run_id, "nordlys.example", {})
    return Ctx(run_id=run_id, s=settings, store=store, gw=_Gateway(*pages),  # type: ignore[arg-type]
               llm=llm or OfflineLLM(settings, 5.0), jev=jev)


def _shown(ctx: Ctx) -> str:
    """Every word any model of this run was given."""
    judged = ctx.jev.seen if ctx.jev is not None else []
    return "\n".join([user for _seam, user in ctx.llm.received] + judged)


def _asked(ctx: Ctx) -> list[str]:
    return [seam for seam, _user in ctx.llm.received]


def _skips(ctx: Ctx) -> set[tuple[str, str]]:
    rows = ctx.store.sources_after(ctx.run_id, 0, limit=500)
    return {(row["url"], row["meta"]["seam"]) for row in rows if row["meta"].get("stage") == "ai_preference"}


def _assessed(*pages: FetchResult) -> Assessed:
    home = pages[0]
    return Assessed(company=COMPANY.model_copy(), criteria=[], home=home, pages=list(pages), smap=site_map(home.page))


# ── the question itself ──────────────────────────────────────────────────────


def test_only_a_refusal_that_is_honoured_keeps_a_page_from_a_model(settings):
    refused, silent = _page(HOME, "x", refused=True), _page(HOME, "x")
    assert not may_be_read_by_a_model(settings, refused)
    assert may_be_read_by_a_model(settings, silent)
    assert may_be_read_by_a_model(_off(settings, False), refused)


def test_the_gateway_hands_over_what_the_run_already_holds_without_fetching(settings, store):
    asked: list[str] = []

    def serve(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path == "/old":
            return httpx.Response(301, headers={"location": "https://acme.example/new"})
        return httpx.Response(200, html="<p>Pumps.</p>", headers={"tdm-reservation": "1"})

    async def go() -> tuple[FetchResult | None, FetchResult, FetchResult | None, FetchResult | None]:
        gw = Gateway(settings, store, transport=httpx.MockTransport(serve), trust_transport=True)
        before = gw.held("https://acme.example/old")
        page = await gw.fetch("https://acme.example/old")
        return before, page, gw.held("https://acme.example/old"), gw.held("https://acme.example/new")

    before, page, by_asked, by_answered = asyncio.run(go())
    assert before is None and page.ai_use == "refused"
    assert by_asked is not None and by_answered is not None and by_answered.ai_use == "refused"
    assert asked.count("/old") == 1 and asked.count("/new") == 1           # held() asked for nothing


def test_words_of_a_refused_page_are_still_known_after_the_run_let_the_page_go(settings, store):
    ctx = _ctx(settings, store)                     # the run's cache holds nothing: a long run drops old bodies
    store.put_payload(HOME + "team", HOME + "team", 200, "text/html", "<p>x</p>", ai_use="refused")
    assert not model_may_use_words_of(ctx, HOME + "team", seam="test")
    assert model_may_use_words_of(ctx, HOME + "about", seam="test")                 # never read: nobody's refusal
    assert model_may_use_words_of(ctx, "not a [ url", seam="test")
    assert _skips(ctx) == {(HOME + "team", "test")}


# ── the company assessment ───────────────────────────────────────────────────


@HONOURED
def test_the_assessment_records_the_page_it_kept_from_the_model(monkeypatch, settings, store, honoured):
    home = _page(HOME, "Acme Pumpverk tillverkar pumpar i Köping. " * 10, links=[("About us", HOME + "about")])
    about = _page(HOME + "about", f"Vårt {MARK} sedan 1902. " * 10, refused=True)
    given: list[str] = []

    async def model(_ctx_, _criteria, pages, _hints, _domain):
        given.extend(p.final_url for p in pages)
        raise LookupError

    monkeypatch.setattr(qualify, "_ask_model", model)
    ctx = _ctx(_off(settings, honoured), store, home, about)
    with pytest.raises(LookupError):
        asyncio.run(qualify.assess_company(ctx, GOAL, MODEL, COMPANY.model_copy(), None))  # type: ignore[arg-type]
    assert (about.url in given) is not honoured
    assert _skips(ctx) == ({(about.url, "company.assess")} if honoured else set())


def test_a_company_set_aside_for_its_preference_leaves_a_row_in_the_ledger(settings, store):
    home = _page(HOME, f"{MARK} " * 40, refused=True)
    ctx = _ctx(settings, store, home)
    outcome = asyncio.run(qualify.assess_company(ctx, GOAL, MODEL, COMPANY.model_copy(), None))  # type: ignore[arg-type]
    assert isinstance(outcome, Rejected) and outcome.stage == "ai_preference"
    assert _skips(ctx) == {(HOME, "company.assess")} and not ctx.llm.received


@HONOURED
def test_the_second_look_is_not_given_a_refused_page(settings, store, honoured):
    home = _page(HOME, "Acme Pumpverk. " * 40, links=[("Products", HOME + "products")])
    products = _page(HOME + "products", f"Vi driver {MARK} och ett eget lager. " * 10, refused=True)
    ctx = _ctx(_off(settings, honoured), store, home, products)
    goal = GoalSpec(statement="x", criteria=[Criterion(id="C-q1", kind="hard", status="stated",
                                                       text="Runs its own warehouse", test_hint="")], persona=[])
    undecided = CriterionResult(criterion_id="C-q1", text="Runs its own warehouse", kind="hard", verdict="undecidable")
    asyncio.run(qualify._second_look(ctx, goal, [undecided], [home], site_map(home.page), "", {}, None))
    assert (MARK in _shown(ctx)) is not honoured
    assert _skips(ctx) == ({(products.url, "company.assess")} if honoured else set())


# ── the people search ────────────────────────────────────────────────────────


@HONOURED
def test_the_people_search_does_not_put_a_refused_page_to_the_model(settings, store, honoured):
    about = _page(HOME + "om-oss", f"Tove {MARK} är hållbarhetschef hos oss sedan i våras.", refused=True)
    ctx = _ctx(_off(settings, honoured), store, about)
    asyncio.run(people._people_on_page(ctx, GOAL, COMPANY, about, "about"))
    assert (MARK in _shown(ctx)) is not honoured
    assert _skips(ctx) == ({(about.url, "page.find_people")} if honoured else set())


@HONOURED
def test_a_page_the_assessment_left_out_is_not_given_to_a_model_by_the_people_search(settings, store, honoured):
    # the assessment keeps a refused page out of its pages; the people search then takes it from the run cache
    home = _page(HOME, "Acme bygger pumpar.", links=[("Om oss", HOME + "om-oss"), ("Team", HOME + "team")])
    about = _page(HOME + "om-oss", f"Platschef Tove {MARK} leder fabriken.", refused=True)
    team = _page(HOME + "team", f"Inköpschef Sten {MARK} leder laget.", refused=True)
    ctx = _ctx(_off(settings, honoured), store, home, about, team)
    asyncio.run(people.find_people(ctx, GOAL, _assessed(home)))
    assert (MARK in _shown(ctx)) is not honoured
    assert _skips(ctx) == ({(about.url, "page.find_people"), (team.url, "page.find_people")} if honoured else set())


class _Explorer(OfflineLLM):
    """An exploration that opens two pages and says nobody."""

    def __init__(self, settings, opens: list[str]) -> None:
        super().__init__(settings, 5.0)
        self.opens, self.answers = opens, []

    async def agent(self, seam: str, system: str, user: str, schema: Any, *, tools: list[Any], **_kw: Any) -> Any:
        self.received.append((seam, user))
        fetch = next(tool.handler for tool in tools if tool.name == "fetch_page")
        self.answers += [await fetch({"url": url}) for url in self.opens]
        self.received += [("tool", answer) for answer in self.answers]
        return schema.model_validate({"mentions": []}), []


@HONOURED
def test_the_exploration_is_not_given_a_refused_page(settings, store, honoured):
    home = _page(HOME, "Acme Pumpverk tillverkar pumpar.", links=[("Team", HOME + "team"), ("Om oss", HOME + "om")])
    team = _page(HOME + "team", f"{MARK} leder vår verkstad.", refused=True,
                 links=[(f"{MARK} i pressen", HOME + "press")])
    plain = _page(HOME + "om", "Vi finns i Köping.")
    off = _off(settings, honoured)
    llm = _Explorer(off, [team.url, plain.url])
    ctx = _ctx(off, store, home, team, plain, llm=llm)
    asyncio.run(people.explore_for_person(ctx, GOAL, _assessed(home)))
    assert (MARK in _shown(ctx)) is not honoured
    assert "Vi finns i Köping." in llm.answers[1]                   # the page that says nothing is read as ever
    assert (llm.answers[0].startswith("ERROR: this site asks not to be read by AI")) is honoured
    assert _skips(ctx) == ({(team.url, "people.explore")} if honoured else set())


@HONOURED
def test_a_title_read_off_a_refused_page_is_not_put_to_the_role_judge(settings, store, honoured):
    team = _page(HOME + "team", "x", refused=True)
    jev = _Jev()
    ctx = _ctx(_off(settings, honoured, use_jev=True), store, team, jev=jev)
    person = Person(id="p1", name="Tove Testsson", title=f"{MARK}sansvarig",
                    evidence=[Evidence(url=team.url, quote="q", grounded=True, source_kind="company_site")])
    asyncio.run(people._select(ctx, GOAL, [person]))
    assert (MARK in _shown(ctx)) is not honoured
    assert _skips(ctx) == ({(team.url, "people.role_choice")} if honoured else set())


# ── signals and research ─────────────────────────────────────────────────────


@HONOURED
def test_a_quote_on_a_refused_page_is_checked_by_code_only(settings, store, honoured):
    news = _page("https://branschnytt.example/a", f"Acme Pumpverk bygger {MARK} i Köping under året.", refused=True)
    jev = _Jev()
    ctx = _ctx(_off(settings, honoured, use_jev=True), store, news, jev=jev)
    claim = f"Acme Pumpverk bygger {MARK} i Köping"
    outcome, *_ = asyncio.run(signals._verify(ctx, claim, news.url, "a quote that is not on the page"))
    assert (MARK in "\n".join([*jev.seen, *(u.split("PAGE:", 1)[1] for _s, u in ctx.llm.received)])) is not honoured
    if honoured:
        assert outcome == signals.UNCHECKED and not ctx.llm.received and not jev.seen
        assert _skips(ctx) == {(news.url, "signal.quote_check")}
    # a quote the page does print is still verified: code may read the page
    said = f"Acme Pumpverk bygger {MARK} i Köping under året."
    assert asyncio.run(signals._verify(ctx, claim, news.url, said))[0] == signals.VERIFIED


def _owner(url: str) -> Person:
    return Person(id="p1", name=f"Tove {MARK}", title="Hållbarhetschef",
                  evidence=[Evidence(url=url, quote="q", grounded=True, source_kind="company_site")])


@HONOURED
def test_a_name_read_off_a_refused_page_is_not_sent_to_the_news_search(settings, store, honoured):
    team = _page(HOME + "team", "x", refused=True)
    ctx = _ctx(_off(settings, honoured), store, team)
    asyncio.run(signals._research(ctx, GOAL, MODEL, _assessed(_page(HOME, "x")), _owner(team.url),
                                  signals.SignalResult(competitor_view=[])))
    sent = [user for seam, user in ctx.llm.received if seam == "signals.research"]
    assert sent and (MARK in sent[0]) is not honoured
    assert ("PERSON TO CORROBORATE: none" in sent[0]) is honoured


@HONOURED
def test_signal_extraction_reads_neither_a_refused_page_nor_a_name_from_one(settings, store, honoured):
    refused = _page("https://branschnytt.example/b", f"Acme Pumpverk köper {MARK}verken.", refused=True)
    others = [_page(f"https://branschnytt.example/{n}", f"Acme Pumpverk anställer i år, del {n}.") for n in "cde"]
    team = _page(HOME + "team", "x", refused=True)
    jev = _Jev()
    ctx = _ctx(_off(settings, honoured, use_jev=True), store, refused, *others, team, jev=jev)
    found = [WebResult(url=page.url) for page in (refused, *others)]
    asyncio.run(research._read_pages_for_signals(ctx, GOAL, MODEL, COMPANY, _owner(team.url), [found, [], []]))
    assert "signals.extract" in _asked(ctx)                                 # the other pages are still read
    assert (MARK in _shown(ctx)) is not honoured
    assert _skips(ctx) == ({(refused.url, "signals.extract"), (team.url, "signals.extract")} if honoured else set())


# ── the playbook's studies ───────────────────────────────────────────────────


@HONOURED
def test_a_study_neither_reads_nor_keeps_a_refused_market_page(settings, store, honoured):
    market = _page("https://marknad.example/rapport", f"Pumpmarknaden och {MARK}.", refused=True)
    seller = _page("https://nordlys.example/produkt", "Nordlys gör rapporten.", refused=True)
    ctx = _ctx(_off(settings, honoured), store, market, seller)
    ledger = strategy.Ledger([_page("https://nordlys.example/", "Nordlys.", refused=True)])
    tool = strategy.make_fetch_tool(ctx, ledger)
    answered = asyncio.run(tool.handler({"url": market.url}))
    assert (MARK in answered) is not honoured
    assert (ledger.by_url(market.url) is None) is honoured
    # the seller's own site is read whatever it says: the seller asked for it to be
    assert "Nordlys gör rapporten." in asyncio.run(tool.handler({"url": seller.url}))
    assert _skips(ctx) == ({(market.url, "strategy.study")} if honoured else set())


def test_the_sellers_own_site_is_read_although_it_refuses_ai_use(settings, store):
    home = _page("https://nordlys.example/", "Nordlys gör hållbarhetsrapporten åt tillverkande företag. " * 4,
                 refused=True)
    ctx = _ctx(settings, store, home)
    ctx.gw.scraper = None                                                   # type: ignore[attr-defined]
    pages = asyncio.run(understand.crawl_seller(ctx, home.url))
    assert [p.url for p in pages][:1] == [home.url] and not _skips(ctx)


# ── discovery's list pages ───────────────────────────────────────────────────


class _Picks(OfflineLLM):
    async def structured(self, seam: str, system: str, user: Any, schema: Any, *, tier: str = "fast", **kw: Any) -> Any:
        if seam == "directory.extract":
            self.received.append((seam, user))
            return CandidatesOut.model_validate({"candidates": []})
        return await super().structured(seam, system, user, schema, tier=tier, **kw)


MEMBERS = [(f"Medlem {n} AB", f"https://medlem{n}.example/") for n in range(8)]
LISTING = "https://forbundet.example/medlemmar"


@HONOURED
def test_a_refused_list_page_is_not_put_to_the_model(settings, store, honoured):
    listing = _page(LISTING, "Våra medlemmar", refused=True, links=[(f"{MARK} AB", "https://m.example/"), *MEMBERS])
    off = _off(settings, honoured)
    ctx = _ctx(off, store, listing, llm=_Picks(off, 5.0))
    discovery = Discovery(ctx, GOAL, MODEL, set(), [])
    asyncio.run(discovery._mine_list_page(LISTING))
    assert (MARK in _shown(ctx)) is not honoured
    assert (LISTING in discovery._unreadable) is honoured       # not read: it says nothing about the search behind it
    assert _skips(ctx) == ({(LISTING, "directory.extract")} if honoured else set())


@HONOURED
def test_a_refused_later_page_of_a_list_is_left_out(settings, store, honoured):
    second = LISTING + "?page=2"
    first = _page(LISTING, "Våra medlemmar", links=[*MEMBERS, ("2", second), ("Nästa", second)])
    later = _page(second, "Fler", refused=True, links=[(f"{MARK} AB", "https://m.example/")])
    off = _off(settings, honoured)
    ctx = _ctx(off, store, first, later, llm=_Picks(off, 5.0))
    asyncio.run(Discovery(ctx, GOAL, MODEL, set(), [])._mine_list_page(LISTING))
    assert "directory.extract" in _asked(ctx)
    assert (MARK in _shown(ctx)) is not honoured
    assert _skips(ctx) == ({(second, "directory.extract")} if honoured else set())


# ── the approach draft ───────────────────────────────────────────────────────


def _route(url: str, value: str, scope: str) -> ContactRoute:
    return ContactRoute(kind="email", value=value, scope=scope,          # type: ignore[arg-type]
                        evidence=Evidence(url=url, quote=value, grounded=True, source_kind="company_site"))


@HONOURED
def test_the_draft_is_not_told_a_name_or_an_address_read_off_a_refused_page(settings, store, honoured):
    team = _page(HOME + "team", "x", refused=True)
    ctx = _ctx(_off(settings, honoured), store, team)
    person = _owner(team.url)
    person.contact_route = _route(team.url, f"tove.{MARK.lower()}@acme.example", "personal_work")
    lead = Lead(id="l", status="qualifying", company=COMPANY.model_copy(update={"description": "builds pumps"}),
                person=person)
    asyncio.run(deliver.draft_approach(ctx, lead, MODEL, GOAL))
    sent = [user for seam, user in ctx.llm.received if seam == "approach.draft"][0]
    assert (MARK.lower() in sent.lower()) is not honoured
    assert ("A contact route is published; it is not given here" in sent) is honoured
    assert lead.person is person and person.contact_route is not None          # the seller still sees what was found
    assert _skips(ctx) == ({(team.url, "approach.draft")} if honoured else set())


@HONOURED
def test_a_company_brief_is_not_told_an_address_read_off_a_refused_page(settings, store, honoured):
    contact = _page(HOME + "kontakt", "x", refused=True)
    ctx = _ctx(_off(settings, honoured), store, contact)
    lead = Lead(id="l", status="company_only", company=COMPANY.model_copy(update={"description": "builds pumps"}),
                company_route=_route(contact.url, f"{MARK.lower()}@acme.example", "generic"))
    asyncio.run(deliver.draft_approach(ctx, lead, MODEL, GOAL, people=False))
    sent = ctx.llm.received[-1][1]
    assert (MARK.lower() in sent.lower()) is not honoured
    assert "No company contact route is published" not in sent               # it is published, and only withheld


# ── one company identity: a neighbour on a platform is never the company ─────

# ``co.at`` and a site builder's name are one registrable domain to ``registrable_domain``; each is many companies.
TENANTS = [("acme.co.at", "annan.co.at"), ("acme.jimdosite.com", "annan.jimdosite.com"),
           ("acme.webnode.page", "annan.webnode.page")]


@pytest.mark.parametrize(("mine", "theirs"), TENANTS)
def test_the_newsroom_never_takes_a_neighbours_feed_for_the_companys(mine, theirs):
    head = '<link rel="alternate" type="application/rss+xml" title="Nyheter" href="https://{}/nyheter/feed.xml">'
    own = served(f"https://{mine}/", head.format(mine), f'<a href="https://{theirs}/press">Press</a>')
    neighbour = served(f"https://{theirs}/", head.format(theirs))
    offered = [url for url, _kind in newsroom.rank_sources([own, neighbour], mine)]
    assert offered == [f"https://{mine}/nyheter/feed.xml"]


@pytest.mark.parametrize(("mine", "theirs"), TENANTS)
def test_a_feed_that_redirects_to_a_neighbour_is_off_the_companys_site(mine, theirs):
    feed = f"https://{mine}/feed.xml"
    home = served(f"https://{mine}/", f'<link rel="alternate" type="application/rss+xml" href="{feed}">')

    class Moved:
        async def fetch(self, url: str) -> FetchResult:
            return FetchResult(url=url, final_url=f"https://{theirs}/feed.xml", status=200, content_type="text/xml",
                               html="<rss><channel><title>x</title></channel></rss>", fetched_at=NOW)

    result = asyncio.run(newsroom.newsroom_study(Moved(), [home], mine, visitor=False))
    assert [row.outcome for row in result.sources] == ["off_site"] and not result.signals


def served(url: str, head: str = "", body: str = "") -> FetchResult:
    html = f"<html><head>{head}</head><body>{body}</body></html>"
    return FetchResult(url=url, final_url=url, status=200, html=html, content_type="text/html", fetched_at=NOW)


@pytest.mark.parametrize("platform", ["webnode.page", "se.net", "square.site"])
def test_a_platforms_customer_has_no_dns_of_its_own_to_ask_about(platform):
    # asking about "webnode.page" would credit the platform's own mail and records to its customer
    assert dnsfacts.company_domain(f"acme.{platform}") == ""
    assert dnsfacts.company_domain("acme.example.se", f"https://acme.{platform}/") == ""
    assert dnsfacts.company_domain("acme.se", "https://www.acme.se/") == "acme.se"


@pytest.mark.parametrize("platform", ["webnode.page", "se.net", "square.site"])
def test_a_job_board_link_is_read_as_the_companys_only_from_its_own_name_on_a_platform(platform):
    own = f"https://acme.{platform}/"
    theirs = served(f"https://annan.{platform}/", body='<a href="https://jobs.lever.co/annan">Lediga jobb</a>')
    mine = served(own, body='<a href="https://jobs.lever.co/acme">Lediga jobb</a>')
    boards = ats.detect_boards([theirs, mine], own)
    assert [(b.vendor, b.token, b.site_domain) for b in boards] == [("lever", "acme", f"acme.{platform}")]


def test_a_neighbour_named_like_the_company_is_not_its_other_country_site():
    # "square.se" and every customer of "square.site" share a label; none of them is the company's sibling domain
    head = '<link rel="alternate" hreflang="nl-NL" href="https://annan.square.site/nl/">'
    facts = sitefacts.extract([served("https://square.se/", head)], "square.se")
    assert [market.code for market in facts.markets] == []


def test_the_visitor_check_reads_only_the_companys_own_legal_pages():
    home = served("https://acme.wixsite.com/", body=(
        '<a href="https://annan.wixsite.com/integritetspolicy">Integritetspolicy</a>'
        '<a href="https://acme.wixsite.com/villkor">Villkor</a>'))
    assert engine._own_legal_pages(home.page) == ["https://acme.wixsite.com/villkor"]


@pytest.mark.parametrize(("website", "confined_to"), [("https://acme.wixsite.com/", "acme.wixsite.com"),
                                                      ("https://www.nordlys.example/", "nordlys.example")])
def test_the_sellers_crawl_stays_on_the_sellers_own_name(monkeypatch, settings, store, website, confined_to):
    asked: list[str] = []

    async def crawl_site(_start: str, domain: str, **_kw: Any) -> list[dict[str, Any]]:
        asked.append(domain)
        return []

    async def proxy() -> str:
        return ""

    monkeypatch.setattr(crawl, "crawl_site", crawl_site)
    ctx = _ctx(settings, store)
    ctx.gw.scraper, ctx.gw.permits = SimpleNamespace(egress_proxy_url=proxy), None    # type: ignore[attr-defined]
    asyncio.run(understand._spider_crawl(ctx, served(website)))
    assert asked == [confined_to]


def test_the_exploration_may_open_the_companys_own_pages_on_a_platform_and_no_neighbours():
    shown = ShownUrls(own_sites=["acme.wixsite.com"], subject="this company's site")
    assert shown.refusal("https://acme.wixsite.com/om-oss") == ""
    assert shown.refusal("https://annan.wixsite.com/om-oss").startswith("ERROR")
    assert ShownUrls(own_sites=["acme.se"]).refusal("https://jobb.acme.se/") == ""


def test_the_exploration_does_not_list_a_neighbours_link_as_the_companys(settings, store):
    home = _page("https://acme.wixsite.com/", "Acme.", links=[("Team", "https://acme.wixsite.com/team")])
    team = _page("https://acme.wixsite.com/team", "Vårt lag.", links=[
        ("Om oss", "https://acme.wixsite.com/om"), ("Grannen", "https://annan.wixsite.com/om")])
    llm = _Explorer(settings, [team.url])
    ctx = _ctx(settings, store, home, team, llm=llm)
    assessed = _assessed(home)
    assessed.company.domain, assessed.company.website = "acme.wixsite.com", home.url
    asyncio.run(people.explore_for_person(ctx, GOAL, assessed))
    assert "https://acme.wixsite.com/om" in llm.answers[0] and "annan.wixsite.com" not in llm.answers[0]


def test_a_customer_list_names_the_customer_and_not_its_platform():
    assert documents._domains("acme.wixsite.com") == ["acme.wixsite.com"]
    assert documents._domains("kontakt@annan.co.at") == ["annan.co.at"]
    assert documents._domains("anna@blog.acme.se") == ["acme.se"]


def test_a_providers_row_about_a_neighbour_is_not_about_the_company():
    def row(domain: str) -> dict[str, str]:
        return {"name": "Tove Testsson", "title": "Hållbarhetschef", "company_domain": domain}

    for mine, theirs in TENANTS:
        kept = treg.hits_from_rows([row(mine)], mine, 5, require_company=True)
        assert [hit.name for hit in kept] == ["Tove Testsson"], mine
        assert treg.hits_from_rows([row(theirs)], mine, 5) == [], theirs


def test_two_shops_on_one_platform_are_two_rows_of_the_map():
    answer = {"elements": [{"type": "node", "id": n, "tags": {"name": name, "website": site}} for n, name, site in (
        (1, "Nordlys Juridik AB", "https://nordlysjuridik.wixsite.com/"),
        (2, "Fjord Advokater AB", "https://fjordadvokater.wixsite.com/"))]}
    sector = places_osm.Sector("law firm", ("law",), (("office", "lawyer"),), needs_form=True)
    rows = places_osm.rows_from(answer, "SE", [sector])
    assert [r.name for r in rows] == ["Nordlys Juridik AB", "Fjord Advokater AB"]


def test_two_sites_under_one_public_suffix_are_not_one_companys_website():
    def binding(site: str) -> dict[str, Any]:
        return {"siren": {"value": "900100001"}, "item": {"value": "http://www.wikidata.org/entity/Q1"},
                "site": {"value": site}}

    data = {"results": {"bindings": [binding("https://acme.co.at/"), binding("https://annan.co.at/")]}}
    assert registers_fr._parse_sites(data, {"900100001"}) == ({}, False)


# ── not just now is not a refusal ───────────────────────────────────────────


class _Unread:
    """The gateway when a robots.txt answered 429: every page of the host is refused for now, and only for now."""

    def __init__(self, *, transient: bool) -> None:
        self.asked: list[str] = []
        self.transient = transient

    async def fetch(self, url: str) -> FetchResult:
        self.asked.append(url)
        return FetchResult(url=url, final_url=url, outcome="robots_refused", transient=self.transient, fetched_at=NOW,
                           detail="robots.txt could not be read (HTTP 429)" if self.transient else "disallowed")

    def robots_sitemaps(self, _url: str) -> list[str]:
        return []


@pytest.mark.parametrize("transient", [True, False])
def test_a_robots_txt_that_answered_429_is_not_the_site_refusing_the_archive(transient):
    rows = [["original", "timestamp"], ["https://fjordtech.example/", "20150101000000"],
            ["https://fjordtech.example/pricing", "20260503120000"]]
    api = ApiClient(set(timeline.TIMELINE_HOSTS), user_agent="phiuto-test/0", min_interval_s=0.0,
                    transport=httpx.MockTransport(lambda _request: httpx.Response(200, json=rows)))
    facts = asyncio.run(timeline.timeline_facts(_Unread(transient=transient), "fjordtech.example", api=api,
                                                wayback=True, home_market="SE"))
    assert any(row.meta.get("site_refused") for row in facts.sources) is not transient
    assert bool(facts.events) is transient


@pytest.mark.parametrize(("transient", "asked"), [(True, 1), (False, 2)])
def test_a_host_that_said_slow_down_about_its_robots_txt_is_not_asked_for_a_second_source(transient, asked):
    home = served("https://fjordtech.example/", '''<link rel="alternate" type="application/rss+xml"
                  href="https://fjordtech.example/nyheter/feed.xml">''', '<a href="/press">Press</a>')
    gw = _Unread(transient=transient)
    asyncio.run(newsroom.newsroom_study(gw, [home], "fjordtech.example", visitor=False))
    assert len(gw.asked) == asked, gw.asked


# ── the evaluation commands read a workspace and never write it ─────────────


def _workspace(path: Any) -> None:
    """A finished run with one marked lead, in a file that holds no erasure pepper: opening it through ``Store`` would
    write one."""
    store = Store(path / "phiuto.sqlite3")
    lead = {"id": "L0", "status": "qualifying", "confidence": {"company_fit": 0.8, "person_identification": 0.6},
            "company": {"name": "Nordlys Verkstad AB", "domain": "nordlys.example"}, "why": ["fits"]}
    store.create_run("r1", "seller.example", {})
    store.update_run("r1", status="done", result_json={"leads": [lead], "rejected": [], "total_cost_eur": 0.5,
                                                       "elapsed_seconds": 60})
    store.set_outcome("r1", "L0", "replied")
    store.write("DELETE FROM meta WHERE key='erasure_pepper'")
    store.close()


COMMANDS = [["economics"], ["calibration"], ["labels", "{out}"], ["liverun"]]


@pytest.mark.parametrize("command", COMMANDS, ids=[c[0] for c in COMMANDS])
def test_an_evaluation_command_leaves_the_database_as_it_found_it(tmp_path, capsys, command):
    _workspace(tmp_path)
    db = tmp_path / "phiuto.sqlite3"
    before = db.read_bytes()
    out = tmp_path / "sheet.csv"
    assert evalkit_main([part.format(out=out) for part in command] + ["--data-dir", str(tmp_path)]) == 0
    printed = capsys.readouterr().out
    assert db.read_bytes() == before
    with closing(sqlite3.connect(db)) as conn:
        assert conn.execute("SELECT value FROM meta WHERE key='erasure_pepper'").fetchone() is None
    # ...and it read the run all the same
    assert out.read_text(encoding="utf-8-sig").count("Nordlys Verkstad AB") == 1 if command[0] == "labels" else printed
    if command[0] == "economics":
        assert json.loads(printed) == summarise(Store(db))
    if command[0] == "liverun":
        assert json.loads(printed) == liverun.report(Store(db))


@pytest.mark.parametrize("command", COMMANDS, ids=[c[0] for c in COMMANDS])
def test_a_workspace_from_an_older_version_is_named_and_not_upgraded(tmp_path, capsys, command):
    with closing(sqlite3.connect(tmp_path / "phiuto.sqlite3")) as conn:
        conn.execute("CREATE TABLE runs (id TEXT, created_at TEXT, status TEXT, stage TEXT, website TEXT)")
        conn.commit()
    before = (tmp_path / "phiuto.sqlite3").read_bytes()
    with pytest.raises(SystemExit) as stopped:
        evalkit_main([part.format(out=tmp_path / "sheet.csv") for part in command] + ["--data-dir", str(tmp_path)])
    assert stopped.value.code == 2 and "older version" in capsys.readouterr().err
    assert (tmp_path / "phiuto.sqlite3").read_bytes() == before and not (tmp_path / "sheet.csv").exists()
