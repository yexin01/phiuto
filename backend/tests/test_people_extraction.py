"""Reading people off a company's pages: whose staff they are, whose address that is, and where the reading runs.

A customer quoted on a page is not this company's buyer; a shared mailbox is nobody's own address; a stranger's page is
never parsed on the event loop. Invented companies on ``.example`` domains and invented people only."""

from __future__ import annotations

import asyncio
import json
import re
import threading
from types import SimpleNamespace
from typing import Any

import pytest

from phiuto import dom, people
from phiuto.config import Settings
from phiuto.context import Ctx
from phiuto.gateway import FetchResult
from phiuto.htmltext import extract, mailto_addresses
from phiuto.models import BuyingRole, Company, GoalSpec
from phiuto.qualify import Assessed
from phiuto.schemas import PeopleOut, PersonMentionsOut, PersonOut

DOMAIN = "acme.example"
ACME = Company(id="c1", name="Acme Pumpverk AB", domain=DOMAIN, website=f"https://{DOMAIN}/")
GOAL = GoalSpec(statement="", persona=[BuyingRole(function="Production", titles=["Platschef"])])


def page(path: str, body: str, head: str = "") -> FetchResult:
    url = f"https://{DOMAIN}/{path}"
    return FetchResult(url=url, final_url=url, outcome="ok", fetched_at="2026-01-01T00:00:00+00:00",
                       html=f"<html><head>{head}</head><body><main>{body}</main></body></html>")


def card(name: str, title: str, mail: str = "", extra: str = "") -> str:
    link = f'<a href="mailto:{mail}">Mejla</a>' if mail else ""
    return f'<div class="m"><h3>{name}</h3><p>{title}</p>{link}{extra}</div>'


def grid(*cards: str) -> str:
    return '<div class="g">' + "".join(cards) + "</div>"


def said(name: str, title: str, email: str = "") -> PersonOut:
    return PersonOut(name=name, title=title, function="other", seniority="unknown", work_email=email, source_url="")


class Model:
    """The model seam: answers each page with what the test tells it to, and keeps what it was asked about."""

    def __init__(self, answers: dict[str, list[PersonOut]] | None = None) -> None:
        self.answers = answers or {}
        self.asked: list[str] = []
        self.refused: list[str] = []
        self.meter = SimpleNamespace(refused=self.refused.append)

    async def structured(self, seam: str, system: str, user: str, schema: Any, **_: Any) -> PeopleOut:
        found = re.search(r"PAGE: (\S+)", user)
        assert found
        self.asked.append(found.group(1))
        return PeopleOut(people=self.answers.get(found.group(1), []))


def context(settings: Settings, model: Any, erased: tuple[str, ...] = ()) -> tuple[Ctx, list[tuple[str, str, dict]]]:
    events: list[tuple[str, str, dict]] = []
    store = SimpleNamespace(add_event=lambda run, kind, message, data: events.append((kind, message, data)),
                            is_erased=lambda name, domain: name in erased, drop_payload=lambda url: 0)
    return Ctx(run_id="r", s=settings, gw=None, llm=model, store=store), events        # type: ignore[arg-type]


def read(ctx: Ctx, result: FetchResult, kind: str | None = None) -> list[Any]:
    return asyncio.run(people._people_on_page(ctx, GOAL, ACME, result, kind))


def routes(found: list[Any]) -> dict[str, str]:
    return {p.name: p.contact_route.value if p.contact_route else "" for p in found}


# ── testimonial and customer grids are not staff ─────────────────────────────

CUSTOMERS = grid(card("Anna Kundtestperson", "VD", f"anna.kundtestperson@{DOMAIN}"),
                 card("Erik Annantestperson", "Platschef", f"erik@{DOMAIN}"))
CUSTOMER_ANSWER = [said("Anna Kundtestperson", "VD"), said("Erik Annantestperson", "Platschef")]


@pytest.mark.parametrize("wrapper", [
    '<section class="testimonials">{}</section>',
    '<div class="customerStories">{}</div>',
    '<div id="kundcitat">{}</div>',
    '<div class="client-references">{}</div>',
    "<blockquote>{}</blockquote>",
    "<section><h2>Vad våra kunder säger</h2>{}</section>",
    "<section><h2>What our customers say</h2>{}</section>",
    "<section><h2>Hva kundene sier</h2>{}</section>",
    "<section><h2>Det siger vores kunder</h2>{}</section>",
    "<section><h2>Das sagen unsere Kunden</h2>{}</section>",
    "<div><div><h2>Referenser</h2></div></div>{}",
])
def test_a_testimonial_grid_is_nobodys_staff_from_the_cards_or_from_the_model(settings, wrapper):
    home = page("", wrapper.format(CUSTOMERS))
    model = Model({home.url: CUSTOMER_ANSWER})
    ctx, _ = context(settings, model)
    assert read(ctx, home) == []
    assert model.asked == [home.url]                        # a grid away from the team page never ends the search
    assert "people.testimonial" in model.refused


def test_the_same_cards_with_nothing_marking_them_are_read(settings):
    """What makes the test above mean something: it is the marker that refuses them, not the cards."""
    ctx, _ = context(settings, Model())
    assert [p.name for p in read(ctx, page("", CUSTOMERS))] == ["Anna Kundtestperson", "Erik Annantestperson"]


def test_a_customer_service_section_is_a_department_not_a_customer(settings):
    ctx, _ = context(settings, Model())
    found = read(ctx, page("kontakt", f'<section class="customer-service">{CUSTOMERS}</section>'))
    assert len(found) == 2


ELSEWHERE = ["VD, Kundbolaget", "Platschef, Annat Bolag", "VD på Volvo Testverken", "Platschef, Testbolaget AB",
             "CEO at Examplecorp", "Geschäftsführer bei Musterfirma GmbH", "VD - Hallsta kommun", "VD för Kundbolaget",
             "CEO of Examplecorp", "Daglig leder, Fiktiv AS"]


@pytest.mark.parametrize("title", ELSEWHERE)
def test_a_title_held_at_another_organisation_is_never_this_companys(settings, title):
    team = page("team", grid(card("Anna Kundtestperson", title), card("Erik Annantestperson", title)))
    model = Model({team.url: [said("Anna Kundtestperson", title)]})
    ctx, _ = context(settings, model)
    assert read(ctx, team) == []
    assert model.refused == ["people.other_organisation"]


@pytest.mark.parametrize("title", [
    "Platschef, Acme Pumpverk AB", "Platschef på Bolaget", "Platschef på Göteborgsfabriken", "Platschef på Acme Borås",
    "Platschef, region Väst", "Chef, Inköp och Logistik", "Manager at Enterprise Sales", "VD för Acme Sverige",
    "Head of Sales, Europe", "Chef på Marknad",
])
def test_the_companys_own_titles_are_not_mistaken_for_another_organisations(settings, title):
    ctx, _ = context(settings, Model())
    found = read(ctx, page("team", grid(card("Anna Testperson", title), card("Bo Testperson", title))))
    assert [p.title for p in found] == [title, title]


def test_an_organisation_on_its_own_line_is_the_one_the_title_is_held_at(settings):
    cards = grid(card("Anna Testperson", "Platschef", extra="<p>Kundbolaget AB</p>"),
                 card("Bo Testperson", "Platschef", extra="<p>Annat Bolag</p>"))
    team = page("team", cards)
    model = Model({team.url: [said("Anna Testperson", "Platschef"), said("Bo Testperson", "Platschef")]})
    ctx, _ = context(settings, model)
    assert read(ctx, team) == []
    assert model.refused == ["people.other_organisation"] * 2


def test_an_organisation_after_the_title_in_prose_refuses_the_model_answer_that_cut_it_off(settings):
    about = page("om-oss", "<p>Anna Kundtestperson, Platschef på Volvo Testverken, har handlat av oss i tio år.</p>")
    model = Model({about.url: [said("Anna Kundtestperson", "Platschef")]})
    ctx, _ = context(settings, model)
    assert read(ctx, about) == []
    assert model.refused == ["people.other_organisation"]


@pytest.mark.parametrize("lines, refused", [
    (("VD Anna Kundtestperson, Kundbolaget AB, om samarbetet",), True),
    (("VD Anna Kundtestperson, Borås",), False),
    (("Vår VD Anna Kundtestperson leder bolaget", "VD, Kundbolaget"), False),      # the next line's title is another's
    (("Anna Kundtestperson, VD", "Kundbolaget AB"), True),
    (("Anna Kundtestperson, VD, Kundbolaget AB", "Anna Kundtestperson, VD"), False),   # one plain mention keeps them
])
def test_only_the_title_set_beside_a_name_says_where_it_is_held(lines, refused):
    text = "\n".join(lines)
    assert people._credited_elsewhere("Anna Kundtestperson", "VD", text, ACME) is refused


def test_testimonials_on_the_home_page_do_not_hide_the_staff_named_in_its_prose(settings):
    home = page("", '<p>Vår VD Sara Prosasson leder bolaget.</p><section class="testimonials">'
                + grid(card("Anna Kundtestperson", "VD, Kundbolaget"),
                       card("Erik Annantestperson", "Platschef, Annat Bolag"))
                + "</section>")
    model = Model({home.url: [said("Sara Prosasson", "VD"), said("Anna Kundtestperson", "VD, Kundbolaget")]})
    ctx, _ = context(settings, model)
    assert [(p.name, p.title) for p in read(ctx, home)] == [("Sara Prosasson", "VD")]
    assert model.asked == [home.url]


def test_away_from_team_about_and_contact_pages_a_card_needs_a_company_address(settings):
    bare = grid(card("Anna Testperson", "Platschef"), card("Bo Testperson", "VD"))
    ctx, _ = context(settings, Model())
    assert read(ctx, page("", bare)) == [] and read(ctx, page("produkter", bare)) == []
    assert len(read(ctx, page("team", bare))) == 2
    assert len(read(ctx, page("om-oss", bare))) == 2 and len(read(ctx, page("kontakt", bare))) == 2
    outside = grid(card("Anna Testperson", "Platschef", "anna@annan.example"), card("Bo Testperson", "VD"))
    assert read(ctx, page("", outside)) == []
    addressed = grid(card("Anna Testperson", "Platschef", f"anna@{DOMAIN}"), card("Bo Testperson", "VD"))
    assert [p.name for p in read(ctx, page("", addressed))] == ["Anna Testperson"]


def test_a_team_page_whose_cards_name_the_role_needs_no_model(settings):
    team = page("team", grid(card("Anna Testperson", "Platschef"), card("Bo Testperson", "Ekonomichef")))
    model = Model()
    ctx, events = context(settings, model)
    assert len(read(ctx, team)) == 2
    assert model.asked == []
    assert [data["method"] for _, _, data in events if "method" in data] == ["deterministic"]


@pytest.mark.parametrize("path", ["team", "om-oss"])
def test_cards_that_do_not_answer_the_role_are_merged_with_what_the_model_reads(settings, path):
    if path == "team":          # nobody in the grid holds the persona's title or runs the company
        cards = grid(card("Anna Testperson", "HR-chef"), card("Bo Testperson", "Ekonomichef"))
    else:                       # somebody does, but the grid is not on the team page
        cards = grid(card("Anna Testperson", "Platschef"), card("Bo Testperson", "Ekonomichef"))
    result = page(path, cards + "<p>Cia Prosasson är produktionschef.</p>")
    model = Model({result.url: [said("Cia Prosasson", "produktionschef"), said("Anna Testperson", "Platschef")]})
    ctx, events = context(settings, model)
    found = [p.name for p in read(ctx, result)]
    assert model.asked == [result.url]
    assert found[:2] == ["Anna Testperson", "Bo Testperson"] and "Cia Prosasson" in found and len(found) == 3
    assert not [data for _, _, data in events if data.get("method") == "deterministic"]


# ── parsing happens off the event loop, on a bounded page, for a bounded time ─

STAFF = grid(card("Anna Testperson", "Platschef"), card("Bo Testperson", "Ekonomichef"))


def test_no_page_is_parsed_on_the_event_loop(settings, monkeypatch):
    seen: dict[str, set[bool]] = {}

    def spy(name: str) -> None:
        real = getattr(dom, name)

        def noting(*args: Any, **kwargs: Any) -> Any:
            seen.setdefault(name, set()).add(threading.current_thread() is threading.main_thread())
            return real(*args, **kwargs)

        monkeypatch.setattr(dom, name, noting)

    for name in ("people_cards", "page_voices", "schema_people"):
        spy(name)
    ctx, _ = context(settings, Model())
    read(ctx, page("team", STAFF))                              # asyncio.run: the loop is this, the main, thread
    assert seen == {name: {False} for name in ("people_cards", "page_voices", "schema_people")}


def test_the_card_parser_is_given_a_bounded_page(settings, monkeypatch):
    sizes: list[int] = []
    real = dom.people_cards

    def noting(html: str, *args: Any, **kwargs: Any) -> Any:
        sizes.append(len(html))
        return real(html, *args, **kwargs)

    monkeypatch.setattr(dom, "people_cards", noting)
    monkeypatch.setattr(people, "_PEOPLE_HTML_MAX", 500)
    ctx, _ = context(settings, Model())
    read(ctx, page("team", STAFF + "<p>x</p>" * 5_000))
    assert sizes and max(sizes) <= 500


def test_a_page_that_takes_too_long_to_parse_goes_to_the_model(settings, monkeypatch):
    release = threading.Event()

    def stuck(*_args: Any, **_kwargs: Any) -> list[Any]:
        release.wait(10)
        return []

    monkeypatch.setattr(dom, "people_cards", stuck)
    monkeypatch.setattr(people, "_PEOPLE_SECONDS", 0.05)
    team = page("team", STAFF)
    model = Model({team.url: [said("Anna Testperson", "Platschef")]})
    ctx, _ = context(settings, model)
    try:
        assert [p.name for p in read(ctx, team)] == ["Anna Testperson"]
    finally:
        release.set()
    assert model.asked == [team.url]


def test_a_pages_text_is_normalised_once_however_many_cards_it_holds(settings, monkeypatch):
    letters = "abcdefghijklmnopqrstuvwxyz"
    cards = grid(*(card(f"Anna Test{a}{b}", "Platschef") for a in letters[:2] for b in letters))
    team = page("team", cards)
    whole = len(team.page.text)
    long_texts: list[int] = []
    real = people.normalise

    def counting(text: str) -> str:
        if len(text) >= whole // 2:
            long_texts.append(len(text))
        return real(text)

    monkeypatch.setattr(people, "normalise", counting)
    ctx, _ = context(settings, Model())
    assert len(read(ctx, team)) == 52
    # the page's text once, and the voices' "outside" text once
    assert len(long_texts) == 2


def test_the_saved_grids_are_read_and_written_from_several_threads_at_once(settings):
    pages = [page(f"team/{i}", grid(card("Anna Testperson", "Platschef", extra=f"<i>{i}</i>"),
                                    card("Bo Testperson", "VD"))) for i in range(8)]
    ctx, _ = context(settings, Model())

    async def all_at_once() -> list[list[Any]]:
        return await asyncio.gather(*(people._people_on_page(ctx, GOAL, ACME, p, "team") for p in pages))

    for _round in range(2):                     # the second round relocates what the first one saved
        assert [len(found) for found in asyncio.run(all_at_once())] == [2] * 8


# ── a shared mailbox is nobody's own address ─────────────────────────────────


@pytest.mark.parametrize("local", [
    "ekonomi", "hr", "jobb", "vd", "order", "personal", "reception", "kundtjanst", "kund.tjanst", "info2", "faktura",
    "no-reply", "salg", "regnskap", "bestilling", "laskutus", "rekrytointi", "bewerbung", "vertrieb", "empfang",
    "sales", "careers", "invoices", "management", "ceo",
])
def test_a_role_mailbox_in_a_persons_card_is_not_their_address(settings, local):
    cards = grid(card("Anna Testperson", "Platschef", f"{local}@{DOMAIN}"), card("Bo Testperson", "VD"))
    ctx, _ = context(settings, Model())
    assert routes(read(ctx, page("team", cards)))["Anna Testperson"] == ""
    assert people._work_email(f"{local}@{DOMAIN}", DOMAIN) == ""           # nor from a licensed provider


def test_a_colleagues_address_in_a_persons_card_is_not_theirs(settings):
    cards = grid(card("Dan Testperson", "Platschef", f"maja@{DOMAIN}"), card("Bo Testperson", "VD"))
    ctx, _ = context(settings, Model())
    assert routes(read(ctx, page("team", cards))) == {"Dan Testperson": "", "Bo Testperson": ""}


def test_among_a_cards_addresses_the_persons_own_is_chosen(settings):
    both = card("Anna Testperson", "Platschef", f"ekonomi@{DOMAIN}",
                extra=f'<a href="mailto:anna.testperson@{DOMAIN}">Direkt</a>')
    ctx, _ = context(settings, Model())
    found = read(ctx, page("team", grid(both, card("Bo Testperson", "VD"))))
    assert routes(found)["Anna Testperson"] == f"anna.testperson@{DOMAIN}"
    assert found[0].contact_route.scope == "personal_work"


@pytest.mark.parametrize("name, local", [
    ("Karin Lindqvist-Testperson", "karin.lindqvist"), ("Karin Testperson", "karin"),
    ("Karin Testperson", "testperson"),
    ("Karin Testperson", "karint"), ("Karin Testperson", "ktestperson"), ("Björn Testperson", "bjorn"),
    ("Björn Testperson", "bjoern.testperson"), ("Anna von Testperson", "anna.testperson"),
    ("Åsa Testperson", "aasa"),
])
def test_an_address_that_names_the_person_on_their_own_card_is_theirs(settings, name, local):
    cards = grid(card(name, "Platschef", f"{local}@{DOMAIN}"), card("Bo Testperson", "VD"))
    ctx, _ = context(settings, Model())
    assert routes(read(ctx, page("team", cards)))[name] == f"{local}@{DOMAIN}"


# ── the company's own route ──────────────────────────────────────────────────


def test_a_generic_address_printed_as_text_is_the_companys_route():
    contact = page("kontakt", "<p>Maila oss på info@acme.example.</p>")
    route = people._generic_route(ACME, [contact], [contact.url])
    assert route and (route.kind, route.value, route.scope) == ("email", "info@acme.example", "generic")
    assert route.evidence and route.evidence.url == contact.url and route.evidence.quote == "info@acme.example"


@pytest.mark.parametrize("printed", ["info@annan.example", "anna.testperson@acme.example", "ingen adress här"])
def test_only_a_generic_address_on_the_companys_own_domain_is_read_from_the_text(printed):
    contact = page("kontakt", f"<p>Maila oss på {printed}</p>")
    route = people._generic_route(ACME, [contact], [contact.url])
    assert route and (route.kind, route.value) == ("contact_page", contact.url)


def test_a_linked_address_is_preferred_to_a_printed_one():
    home = page("", "<p>info@acme.example</p>")
    contact = page("kontakt", '<a href="mailto:kontakt@acme.example">Mejla</a>')
    route = people._generic_route(ACME, [home, contact], [contact.url])
    assert route and route.value == "kontakt@acme.example"


# ── what a mailto: link says ─────────────────────────────────────────────────


@pytest.mark.parametrize("href, addresses", [
    ("mailto:anna%2Eberg%40acme.example", ["anna.berg@acme.example"]),
    ("mailto:info@acme.example,vd@acme.example", ["info@acme.example", "vd@acme.example"]),
    ("mailto:a@acme.example; b@acme.example", ["a@acme.example", "b@acme.example"]),
    ("Mailto:x.y@acme.example?subject=Hej%20d%C3%A4r", ["x.y@acme.example"]),
    ("MAILTO:Anna%20Testperson%20%3Canna@acme.example%3E", ["anna@acme.example"]),
    ("mailto:a%0Ab@acme.example", []), ("mailto:a@b@acme.example", []), ("mailto:?subject=x", []),
    ("https://acme.example/mailto:a@acme.example", []),
])
def test_a_mailto_link_is_decoded_split_and_stripped(href, addresses):
    assert mailto_addresses(href) == addresses


def test_the_page_reader_and_the_card_reader_read_mailto_links_the_same_way(settings):
    link = '<a href="Mailto:anna%2Etestperson%40acme.example?subject=Hej">Mejla</a>'
    assert extract(link, "https://acme.example/").emails == ["anna.testperson@acme.example"]
    cards = grid(card("Anna Testperson", "Platschef", extra=link), card("Bo Testperson", "VD"))
    ctx, _ = context(settings, Model())
    assert routes(read(ctx, page("team", cards)))["Anna Testperson"] == "anna.testperson@acme.example"


# ── team pages first, later pages only while nobody answers the persona ──────


def _find(ctx: Ctx, pages: list[FetchResult], smap: dict[str, list[str]]) -> Any:
    assessed = Assessed(company=ACME.model_copy(), criteria=[], home=pages[0], pages=pages, smap=smap)
    return asyncio.run(people.find_people(ctx, GOAL, assessed))


def _site(team_title: str) -> tuple[list[FetchResult], dict[str, list[str]]]:
    home = page("", "<p>Vår VD leder bolaget.</p>")
    about = page("om-oss", "<p>Vår VD leder bolaget sedan starten.</p>")
    team = page("team", grid(card("Anna Testperson", team_title), card("Bo Testperson", "Ekonomichef")))
    return [home, about, team], {"team": [team.url], "about": [about.url]}


def test_a_match_on_the_team_page_ends_the_model_calls(settings):
    pages, smap = _site("Platschef")
    model = Model()
    ctx, _ = context(settings, model)
    result = _find(ctx, pages, smap)
    assert model.asked == []
    assert result.owner is not None and result.owner.name == "Anna Testperson"


def test_without_a_match_the_team_page_is_read_first_and_the_later_pages_until_one(settings):
    pages, smap = _site("HR-chef")
    home, about, team = pages
    model = Model()
    ctx, _ = context(settings, model)
    _find(ctx, pages, smap)
    assert model.asked == [team.url, about.url, home.url]
    about.html = about.html.replace("sedan starten", "sedan starten. Cia Prosasson är platschef")
    about._page = None
    model = Model({about.url: [said("Cia Prosasson", "platschef")]})
    ctx, _ = context(settings, model)
    result = _find(ctx, pages, smap)
    assert model.asked == [team.url, about.url]
    assert result.owner is not None and result.owner.name == "Cia Prosasson"


@pytest.mark.parametrize("path, kind", [("mot-oss", "team"), ("vilka-vi-ar", "team"), ("referenser", ""),
                                        ("kundcase/pumpbyte", ""), ("nyheter/ny-chef", "")])
def test_a_page_chosen_for_the_team_is_not_read_as_one_when_its_address_says_customers_or_news(path, kind):
    assert people._chosen_kind(page(path, "")) == kind


# ── schema.org Person ────────────────────────────────────────────────────────


def jsonld(*nodes: dict[str, Any]) -> str:
    return f'<script type="application/ld+json">{json.dumps({"@graph": list(nodes)})}</script>'


def person(name: str, title: str, **more: Any) -> dict[str, Any]:
    return {"@type": "Person", "name": name, "jobTitle": title, **more}


def prose(*lines: str) -> str:
    return "".join(f"<p>{line}</p>" for line in lines)


def test_a_person_in_the_employers_own_markup_is_read_without_the_model(settings):
    markup = jsonld({"@type": "Organization", "name": "Acme Pumpverk AB",
                     "employee": [person("Anna Testperson", "Platschef", email="mailto:anna@acme.example"),
                                  person("Bo Testperson", "Ekonomichef", email="bo@acme.example")]})
    team = page("team", prose("Anna Testperson, Platschef, anna@acme.example", "Bo Testperson, Ekonomichef"),
                head=markup)
    model = Model()
    ctx, events = context(settings, model)
    found = read(ctx, team)
    assert model.asked == []
    # Bo's address is only in the markup: the page does not publish it, so it is nobody's route
    assert routes(found) == {"Anna Testperson": "anna@acme.example", "Bo Testperson": ""}
    anna = found[0]
    assert anna.contact_route.scope == "personal_work"
    assert [(e.url, e.source_kind, e.grounded) for e in anna.evidence] == [(team.url, "company_site", True)]
    assert [data["method"] for _, _, data in events if "method" in data] == ["structured-data"]


def test_microdata_people_are_read_and_the_employers_name_is_not_theirs(settings):
    item = ('<div itemscope itemtype="https://schema.org/Person"><span itemprop="name">Anna Testperson</span>'
            '<span itemprop="jobTitle">Platschef</span><div itemprop="worksFor" itemscope '
            'itemtype="https://schema.org/Organization"><span itemprop="name">Acme Pumpverk AB</span></div></div>')
    ctx, _ = context(settings, Model())
    assert [(p.name, p.title) for p in read(ctx, page("team", item))] == [("Anna Testperson", "Platschef")]
    assert dom.schema_people(page("team", item).html, f"https://{DOMAIN}/team") == [
        dom.SchemaPerson(name="Anna Testperson", title="Platschef", works_for="Acme Pumpverk AB")]


@pytest.mark.parametrize("markup", [
    jsonld({"@type": "Review", "author": person("Anna Kundtestperson", "Platschef")}),
    jsonld({"@type": "Organization", "review": [{"author": person("Anna Kundtestperson", "Platschef")}]}),
    jsonld({"@type": "Article", "author": person("Anna Kundtestperson", "Platschef")}),
    jsonld(person("Anna Kundtestperson", "Platschef", worksFor={"@type": "Organization", "name": "Kundbolaget AB"})),
])
def test_a_reviewer_a_writer_or_another_employers_person_is_not_staff(settings, markup):
    team = page("team", prose("Anna Kundtestperson, Platschef"), head=markup)
    ctx, _ = context(settings, Model())
    assert read(ctx, team) == []


def test_a_review_authors_microdata_is_not_staff():
    html = ('<div itemprop="review" itemscope itemtype="https://schema.org/Review"><div itemprop="author" itemscope '
            'itemtype="https://schema.org/Person"><span itemprop="name">Anna Kundtestperson</span>'
            '<span itemprop="jobTitle">VD</span></div></div>')
    assert dom.schema_people(html, "https://acme.example/team") == []


@pytest.mark.parametrize("shown", ["<p>Vårt team.</p>", "<p>Anna Testperson</p>", "<p>Vår Platschef.</p>"])
def test_a_person_the_page_does_not_show_is_not_read_from_its_markup(settings, shown):
    team = page("team", shown, head=jsonld(person("Anna Testperson", "Platschef")))
    ctx, _ = context(settings, Model())
    assert read(ctx, team) == []


def test_markup_is_read_on_team_about_and_contact_pages_only(settings):
    markup = jsonld(person("Anna Testperson", "Platschef"))
    ctx, _ = context(settings, Model())
    for path in ("", "produkter", "nyheter/platschef"):
        assert read(ctx, page(path, prose("Anna Testperson, Platschef"), head=markup)) == []
    for path in ("team", "om-oss", "kontakt"):
        assert len(read(ctx, page(path, prose("Anna Testperson, Platschef"), head=markup))) == 1


def test_an_erased_person_is_not_read_from_markup(settings):
    team = page("team", prose("Anna Testperson, Platschef"), head=jsonld(person("Anna Testperson", "Platschef")))
    model = Model()
    ctx, _ = context(settings, model, erased=("Anna Testperson",))
    assert read(ctx, team) == []
    assert "people.erased" in model.refused


def test_a_role_mailbox_in_the_markup_is_not_the_persons_address(settings):
    team = page("team", prose("Anna Testperson, Platschef, vd@acme.example"),
                head=jsonld(person("Anna Testperson", "Platschef", email="vd@acme.example")))
    ctx, _ = context(settings, Model())
    assert routes(read(ctx, team)) == {"Anna Testperson": ""}


@pytest.mark.parametrize("people_on, visitor", [(False, True), (False, False), (True, True)])
def test_no_person_is_read_from_markup_unless_the_run_names_people(settings, monkeypatch, people_on, visitor):
    settings.people, settings.visitor = people_on, visitor
    calls: list[str] = []
    monkeypatch.setattr(dom, "schema_people", lambda *a, **k: calls.append("read") or [])
    team = page("team", prose("Anna Testperson, Platschef"), head=jsonld(person("Anna Testperson", "Platschef")))
    ctx, _ = context(settings, Model())
    assert read(ctx, team) == [] and calls == []


@pytest.mark.parametrize("visitor", [True, False])
def test_a_whole_run_reads_markup_people_only_when_it_is_not_a_visitors(settings, run_engine, monkeypatch, visitor):
    settings.people, settings.visitor = not visitor, visitor
    calls: list[str] = []
    real = dom.schema_people
    monkeypatch.setattr(dom, "schema_people", lambda html, url: calls.append(url) or real(html, url))
    run_engine(n_leads=3)
    assert bool(calls) is not visitor


def test_broken_or_endless_markup_costs_only_itself():
    deep = "[" * 100_000 + "]" * 100_000
    html = ('<script type="application/ld+json">{not json</script>'
            f'<script type="application/ld+json">{deep}</script>'
            + jsonld(person("Anna Testperson", "Platschef"))
            + '<div itemscope itemtype="https://schema.org/Person">' * 3_000 + "</div>" * 3_000)
    assert [p.name for p in dom.schema_people(html, "https://acme.example/team")] == ["Anna Testperson"]


# ── the exploration's answer meets the same rules ────────────────────────────


class _Explorer(Model):
    """An exploration that opens one page and reports one person from it."""

    def __init__(self, url: str, name: str, title: str) -> None:
        super().__init__()
        self.url, self.name, self.title = url, name, title

    async def agent(self, seam: str, system: str, user: str, schema: Any, *, tools: list[Any], **_: Any) -> Any:
        await next(t for t in tools if t.name == "fetch_page").handler({"url": self.url})
        mention = {"name": self.name, "title": self.title, "url": self.url, "quote": "", "date": ""}
        return PersonMentionsOut.model_validate({"mentions": [mention]}), []


def _explore(settings: Settings, body: str, name: str, title: str) -> tuple[Any, list[str]]:
    opened = page("om-oss", body)
    home = page("", f'<a href="{opened.url}">Om oss</a>')

    async def fetch(url: str) -> FetchResult:
        return opened

    model = _Explorer(opened.url, name, title)
    ctx, _ = context(settings, model)
    ctx.gw = SimpleNamespace(fetch=fetch)                                               # type: ignore[assignment]
    assessed = Assessed(company=ACME.model_copy(), criteria=[], home=home, pages=[home])
    return asyncio.run(people.explore_for_person(ctx, GOAL, assessed)), model.refused


def test_the_exploration_cannot_bring_back_a_customer(settings):
    quoted = f'<section class="testimonials">{grid(card("Anna Kundtestperson", "Platschef"))}</section>'
    found, refused = _explore(settings, quoted, "Anna Kundtestperson", "Platschef")
    assert found is None and "people.testimonial" in refused
    found, refused = _explore(settings, "<p>Anna Kundtestperson, Platschef, Kundbolaget AB</p>",
                              "Anna Kundtestperson", "Platschef")
    assert found is None and "people.other_organisation" in refused
    found, _refused = _explore(settings, "<p>Anna Testperson är vår Platschef.</p>", "Anna Testperson", "Platschef")
    assert found is not None and found.name == "Anna Testperson"


def test_the_exploration_cannot_name_somebody_in_another_role(settings):
    found, _refused = _explore(settings, "<p>Marcus Testperson, marknadskoordinator, hälsar välkommen.</p>",
                               "Marcus Testperson", "marknadskoordinator")
    assert found is None
    found, _refused = _explore(settings, "<p>Siv Testperson, VD, hälsar välkommen.</p>", "Siv Testperson", "VD")
    assert found is not None and found.relation == "sponsor"          # who runs the company: a fallback, said as one


# ── whose role a title names, and who runs the company ───────────────────────


@pytest.mark.parametrize(("function", "titles", "title", "wanted"), [
    ("Technology", ["CTO", "IT Director"], "Sales Director", False),
    ("Technology", ["CTO", "IT Director"], "Factory Manager", False),
    ("Technology", ["CTO", "IT Director"], "CTO & Co-founder", True),
    ("Operations", ["COO"], "Marketing Coordinator", False),
    ("Sales", ["Försäljningschef"], "Försäljningschef Norden", True),
    ("Production", ["Produktionsleiter"], "Produktionsleiterin", True),
    ("Sales", ["Myyntijohtaja"], "Myyntijohtaja", True),
    ("Production", ["Produksjonsleder"], "Produksjonssjef", True),
    ("Sales", ["Salgschef"], "Salgschef Danmark", True),
    ("Management", ["VD", "CEO"], "VD och grundare", True),
    ("Management", ["VD", "CEO"], "VD-assistent", False),
    ("Management", ["VD", "CEO"], "Assistant to the CEO", False),
    ("Product", ["Product Manager"], "Product Owner", True),
])
def test_a_title_names_a_role_by_whole_words_and_compounds(function, titles, title, wanted):
    role = BuyingRole(function=function, titles=titles)
    assert (people._role_for(title, "", [role]) is not None) is wanted


def test_a_persons_name_is_no_title_for_holding_a_short_one():
    goal = GoalSpec(statement="", persona=[BuyingRole(function="Technology", titles=["CTO", "CIO"])])
    pattern = people.title_pattern(goal)
    assert dom.is_name("Victoria Testperson", pattern) and dom.is_name("Marcio Testperson", pattern)


@pytest.mark.parametrize("title", ["Product Owner", "Process Owner", "VD-assistent", "VD:s assistent", "Vice VD",
                                   "Assistant to the CEO", "Executive Assistant to the CEO", "Tidigare VD",
                                   "Former CEO", "Founder's Associate"])
def test_a_title_that_only_mentions_the_boss_is_no_fallback_owner(title):
    assert not people._runs_the_company(title)


@pytest.mark.parametrize("title", ["VD", "Verkställande direktör", "Owner", "Ägare och VD", "Adm. direktør",
                                   "Geschäftsführerin", "Toimitusjohtaja", "Co-founder & CEO", "Group FD & CEO"])
def test_whoever_runs_the_company_is_the_fallback_owner(title):
    assert people._runs_the_company(title)


def test_a_ceo_card_does_not_end_the_search_for_the_wanted_role(settings):
    team = page("team", grid(card("Siv Exempelsson", "VD"), card("Lars Exempelsson", "Ekonomichef"))
                + "<p>Karin Testperson är vår Platschef.</p>")
    model = Model({team.url: [said("Karin Testperson", "Platschef")]})
    ctx, _ = context(settings, model)
    assert "Karin Testperson" in [p.name for p in read(ctx, team, "team")] and model.asked == [team.url]


# ── people who have left ─────────────────────────────────────────────────────


@pytest.mark.parametrize("sentence", [
    "Tidigare platschefen Per Uppdiktad går i pension.",
    "Per Uppdiktad lämnade sin roll som platschef 2023.",
    "Per Uppdiktad, fd platschef, är nu rådgivare.",
    "Our former Platschef Per Uppdiktad now runs his own firm.",
    "Per Uppdiktad, platschef, gick bort 2024.",
])
def test_a_former_holder_is_not_read_as_the_current_one(settings, sentence):
    team = page("team", f"<p>{sentence}</p>")
    model = Model({team.url: [said("Per Uppdiktad", "Platschef")]})
    ctx, _ = context(settings, model)
    assert read(ctx, team, "team") == [] and model.refused == ["people.former"]


@pytest.mark.parametrize("sentence", [
    "Anna Testperson, tidigare säljchef, är nu Platschef.",
    "Platschef Anna Testperson har tidigare arbetat på ett gjuteri.",
    "Tidigare VD Bo Gammalsson har slutat. Anna Testperson, Platschef, tar över.",
])
def test_what_somebody_did_before_does_not_hide_what_they_do_now(settings, sentence):
    team = page("team", f"<p>{sentence}</p>")
    model = Model({team.url: [said("Anna Testperson", "Platschef")]})
    ctx, _ = context(settings, model)
    assert [p.name for p in read(ctx, team, "team")] == ["Anna Testperson"]


@pytest.mark.parametrize("former", [card("Per Uppdiktad", "Tidigare platschef"),
                                    card("Per Uppdiktad", "Platschef", extra="<p>Slutade 2024</p>")])
def test_a_former_holders_card_is_passed_by(settings, former):
    team = page("team", grid(card("Siv Exempelsson", "VD"), former, card("Lars Exempelsson", "Ekonomichef")))
    ctx, _ = context(settings, Model({team.url: []}))
    assert [p.name for p in read(ctx, team, "team")] == ["Siv Exempelsson", "Lars Exempelsson"]


# ── an address that spells only an initial ───────────────────────────────────


@pytest.mark.parametrize(("text", "given"), [
    ("Anders Testperson, VD, a.testperson@acme.example. Anna Testperson, Platschef.", ""),
    ("Anna Testperson, Platschef, a.testperson@acme.example. Skriven av A. Testperson.", "a.testperson@acme.example"),
    ("Anders Testperson, VD. Anna Testperson, Platschef, anna.testperson@acme.example.", "anna.testperson@acme.example"),
])
def test_an_initial_is_one_persons_only_when_nobody_else_on_the_page_fits(text, given):
    route = people._observed_email_for("Anna Testperson", page("team", f"<p>{text}</p>"), DOMAIN)
    assert (route.value if route else "") == given
