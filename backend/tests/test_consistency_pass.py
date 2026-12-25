"""One gate and one company identity, at every seam (docs/adr/0027, docs/adr/0026).

A page whose site refuses AI use reaches no model; each test runs a seam twice, with the preference honoured and with it
turned off, so that the gate is what keeps the words out. Every company and person here is invented.
"""

from __future__ import annotations

import asyncio
import dataclasses
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from phiuto import deliver, people, qualify, research, signals, strategy, understand
from phiuto.context import Ctx, site_map
from phiuto.discover import Discovery
from phiuto.gateway import FetchResult, Gateway
from phiuto.models import (
    BuyingRole, Company, ContactRoute, Criterion, CriterionResult, Evidence, GoalSpec, Icp, Lead, ModelField, Person,
    ProductModel, Rejected,
)
from phiuto.offline import OfflineLLM
from phiuto.politeness import may_be_read_by_a_model, model_may_use_words_of
from phiuto.qualify import Assessed
from phiuto.schemas import CandidatesOut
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
