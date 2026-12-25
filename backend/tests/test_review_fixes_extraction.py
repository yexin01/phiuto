"""How pages are read for people, dates and job postings: ordinary pages must not lose the company's real staff, and
nothing that is somebody else's may become the company's. Invented companies on ``.example`` domains and invented
people only."""

from __future__ import annotations

import asyncio
import json
import threading
from datetime import date

import pytest
from scrapling.parser import Selector

from phiuto import ats, dom, people, research, signals, understand
from phiuto.gateway import FetchResult
from phiuto.htmltext import Page, extract
from phiuto.qualify import Assessed
from tests.test_people_extraction import ACME, DOMAIN, GOAL, Model, card, context, grid, page, read, said
from tests.test_structured_signals import ago, careers, posting

STAFF = "<h1>Vårt team</h1>" + grid(card("Anna Testperson", "Platschef", f"anna.testperson@{DOMAIN}"),
                                    card("Bo Testperson", "Ekonomichef"))
STAFF_ANSWER = [said("Anna Testperson", "Platschef"), said("Bo Testperson", "Ekonomichef")]
QUOTES = grid(card("Anna Kundtestperson", "VD", f"anna.kundtestperson@{DOMAIN}"),
              card("Erik Annantestperson", "Platschef", f"erik@{DOMAIN}"))
QUOTES_ANSWER = [said("Anna Kundtestperson", "VD"), said("Erik Annantestperson", "Platschef")]


# ── a CMS wrapper's class name is not a testimonial ──────────────────────────


@pytest.mark.parametrize("wrapper", [
    '<div class="field field--name-field-content field--type-entity-reference-revisions field__items">{}</div>',
    '<div class="field field--name-field-personer field--type-entity-reference">{}</div>',
    '<div class="page-wrapper has-quote-button">{}</div>',
    '<div class="client-only">{}</div>',
    '<div id="content" class="kund-anpassad-sida">{}</div>',
    '<div class="site has-testimonials">{}</div>',
    '<div class="layout quotes-enabled">{}</div>',
    '<div class="client-wrapper">{}</div>',                 # one bare word, but it wraps the page and its h1
    '<div id="kund-content">{}</div>',
])
def test_a_cms_wrapper_class_does_not_make_the_staff_somebody_elses(settings, wrapper):
    team = page("team", wrapper.format(STAFF))
    model = Model({team.url: STAFF_ANSWER})
    ctx, _ = context(settings, model)
    assert [p.name for p in read(ctx, team, "team")] == ["Anna Testperson", "Bo Testperson"]
    assert model.refused == []


@pytest.mark.parametrize("wrapper", [
    '<div class="quote">{}</div>',
    '<div class="review-card">{}</div>',
    '<div class="c-quote">{}</div>',
    '<div class="wp-block-quote">{}</div>',
    '<div class="paragraph--type--quote">{}</div>',
    '<div class="reviews">{}</div>',
    '<section id="references">{}</section>',
    '<div class="elementor-widget-reviews">{}</div>',
    '<div class="our-clients">{}</div>',
    '<div class="kund-referenser">{}</div>',
    '<div class="reference-cases">{}</div>',
    '<div class="client-logos">{}</div>',
    '<div class="what-clients-say">{}</div>',
])
def test_a_block_of_what_others_say_is_still_nobodys_staff(settings, wrapper):
    home = page("", "<h1>Pumpar för industrin</h1><p>" + "Vi bygger pumpar i Köping. " * 20 + "</p>"
                + wrapper.format(QUOTES))
    model = Model({home.url: QUOTES_ANSWER})
    ctx, _ = context(settings, model)
    assert read(ctx, home) == []
    assert model.refused and set(model.refused) == {"people.testimonial"}


def test_a_wrapper_is_told_by_the_h1_or_the_bulk_of_the_text_it_holds():
    block = '<div class="quote"><p>Kund Testperson, VD</p></div>'
    rest = "<p>" + "Pumpar och ventiler. " * 10 + "</p>"
    url = f"https://{DOMAIN}/"
    assert "Kund Testperson" in dom.page_voices(f"<main><h1>Pumpar</h1>{rest}{block}</main>", url).marked
    held = f'<main><div class="quote"><h1>Kontor</h1><p>Kund Testperson, VD</p></div>{rest}</main>'
    assert dom.page_voices(held, url).marked == ""                          # it holds the page's h1
    bulk = f'<main><div class="quote">{rest * 3}<p>Kund Testperson, VD</p></div>{rest}</main>'
    assert dom.page_voices(bulk, url).marked == ""                          # it holds most of the page's text
    script = "<script>" + "var a = 1;" * 500 + "</script>"                  # script is not text a visitor reads
    bulk = f'<main><div class="quote">{rest * 3}</div>{script}<p>Slut.</p></main>'
    assert dom._voice_containers(dom.Selector(bulk, url=url)._root) == {}


# ── a department or a site of one's own is not another organisation ──────────

OWN_DEPARTMENTS = [
    "Ansvarig på Service", "Teamledare på Montering", "Chef på Kundservice", "Ansvarig på Eftermarknad",
    "Manager på E-handel", "Säljchef på Västkusten", "Platschef på Gjuteriet", "Platschef på Södermalm",
    "Platschef på Hisingen", "Platschef på Skogås", "Platschef på Rosersberg", "Platschef på Hallstahammar",
    "Platschef på Verket", "Manager at Aftermarket", "Leder ved Montasje", "Leiter bei Instandhaltung",
]
OTHER_ORGANISATIONS = [
    "Manager at Northwind Ltd", "Chef på Testbolaget", "Chef på Hallsta kommun", "Marknadschef på Nordic Pumps",
    "Chef hos Examplecorp", "Manager @ Examplecorp", "VD på Examplecorp", "CFO at Examplecorp",
    "Ansvarig på Fiktivholding",
]


@pytest.mark.parametrize("title", OWN_DEPARTMENTS)
def test_a_department_or_site_title_on_the_team_page_is_the_companys_own(settings, title):
    team = page("team", grid(card("Anna Testperson", title), card("Bo Testperson", "Ekonomichef")))
    model = Model({team.url: [said("Anna Testperson", title)]})
    ctx, _ = context(settings, model)
    assert [(p.name, p.title) for p in read(ctx, team, "team")] == [("Anna Testperson", title),
                                                                    ("Bo Testperson", "Ekonomichef")]
    assert model.refused == []


@pytest.mark.parametrize("title", OTHER_ORGANISATIONS)
def test_a_title_that_says_another_organisation_is_still_refused_on_the_team_page(settings, title):
    team = page("team", grid(card("Anna Kundtestperson", title), card("Erik Annantestperson", title)))
    model = Model({team.url: [said("Anna Kundtestperson", title)]})
    ctx, _ = context(settings, model)
    assert read(ctx, team, "team") == []
    assert model.refused == ["people.other_organisation"]


@pytest.mark.parametrize("title", ["Konsult på Acme AB", "Advisor at Northwind Ltd"])
def test_a_legal_form_is_another_firm_on_any_page(title):
    company = ACME.model_copy(update={"name": "Pumpverket AB", "domain": "pumpverket.example"})
    assert people._names_other_org(title, company, True) and people._names_other_org(title, company)


def test_a_title_the_model_cut_short_is_read_the_same_way(settings):
    team = page("team", "<p>Anna Testperson, Platschef på Södermalm. Ring henne.</p>")
    model = Model({team.url: [said("Anna Testperson", "Platschef")]})
    ctx, _ = context(settings, model)
    assert [p.name for p in read(ctx, team, "team")] == ["Anna Testperson"]


@pytest.mark.parametrize("title", ["Inköpschef på Volvo", "Inköpschef"])
def test_away_from_the_companys_people_pages_one_word_is_still_another_firm(settings, title):
    home = page("", "<p>Anna Kundtestperson, Inköpschef på Volvo, har handlat av oss i tio år.</p>")
    model = Model({home.url: [said("Anna Kundtestperson", title)]})
    ctx, _ = context(settings, model)
    assert read(ctx, home) == []
    assert model.refused == ["people.other_organisation"]


# ── another tenant of a hosting platform is another company ──────────────────

TENANT = "https://acme.vercel.app/"
NEIGHBOUR = "https://annan.vercel.app"


def _served(url: str, body: str, final_url: str = "") -> FetchResult:
    return FetchResult(url=url, final_url=final_url or url, outcome="ok", html=body)


def _loc(*urls: str) -> str:
    return "<urlset>" + "".join(f"<url><loc>{u}</loc></url>" for u in urls) + "</urlset>"


class _Web:
    """A gateway over a few pages, with a robots.txt that names sitemaps and a record of what was asked for."""

    def __init__(self, pages: dict[str, FetchResult], sitemaps: tuple[str, ...] = ()) -> None:
        self.pages, self.sitemaps, self.asked = pages, sitemaps, []

    async def fetch(self, url: str) -> FetchResult:
        self.asked.append(url)
        return self.pages.get(url) or FetchResult(url=url, final_url=url, outcome="http_error", status=404)

    def robots_sitemaps(self, _url: str) -> list[str]:
        return list(self.sitemaps)


def test_a_sitemap_cannot_hand_the_company_another_tenants_pages(settings):
    mine = _loc(f"{TENANT}team", f"{NEIGHBOUR}/team", f"{NEIGHBOUR}/sitemap-pages.xml", "https://vercel.app/about",
                f"{TENANT}sitemap-pages.xml")
    web = _Web({f"{TENANT}sitemap.xml": _served(f"{TENANT}sitemap.xml", mine),
                f"{TENANT}sitemap-pages.xml": _served(f"{TENANT}sitemap-pages.xml", _loc(f"{TENANT}kontakt")),
                f"{NEIGHBOUR}/sitemap.xml": _served(f"{NEIGHBOUR}/sitemap.xml", _loc(f"{NEIGHBOUR}/om-oss"))},
               sitemaps=(f"{NEIGHBOUR}/sitemap.xml", "https://vercel.app/sitemap.xml"))
    ctx, _ = context(settings, Model())
    ctx.gw = web                                                                    # type: ignore[assignment]
    found = asyncio.run(understand._sitemap_kinds(ctx, _served(TENANT, "")))
    assert found == {"team": [f"{TENANT}team"], "contact": [f"{TENANT}kontakt"]}
    assert web.asked == [f"{TENANT}sitemap.xml", f"{TENANT}sitemap-pages.xml"]


def test_a_companys_subdomains_are_still_read_from_its_sitemap(settings):
    url = "https://acme.example/sitemap.xml"
    web = _Web({url: _served(url, _loc("https://jobb.acme.example/team"))})
    ctx, _ = context(settings, Model())
    ctx.gw = web                                                                    # type: ignore[assignment]
    found = asyncio.run(understand._sitemap_kinds(ctx, _served("https://acme.example/", "")))
    assert found == {"team": ["https://jobb.acme.example/team"]}


def test_the_people_stage_never_reads_another_sites_team_page(settings):
    staff = f"<main><h1>Team</h1>{grid(card('Sara Annantestperson', 'Platschef'), card('Olof Testsson', 'VD'))}</main>"
    theirs, moved = f"{NEIGHBOUR}/team", f"{TENANT}om-oss"
    web = _Web({theirs: _served(theirs, staff), moved: _served(moved, staff, f"{NEIGHBOUR}/om-oss")})
    ctx, _ = context(settings, Model())
    ctx.gw = web                                                                    # type: ignore[assignment]
    company = ACME.model_copy(update={"domain": "acme.vercel.app", "website": TENANT})
    home = _served(TENANT, "<main><p>Pumpar.</p></main>")
    assessed = Assessed(company=company, criteria=[], home=home, pages=[home],
                        smap={"team": [theirs], "about": [moved]})
    result = asyncio.run(people.find_people(ctx, GOAL, assessed))
    assert result.owner is None and result.buying_group == [] and result.pages_checked == 1
    assert web.asked == [moved]                       # asked for on their own site, and dropped where it led elsewhere


# ── a page's date is the date of what the page is about ──────────────────────

NEWS_URL = "https://press.example/a"
BODY = "<main><h1>Acme opens a new factory</h1><p>The investment in Borås was decided long ago.</p></main>"


def _dated(*blocks: object) -> FetchResult:
    scripts = "".join(f'<script type="application/ld+json">{b if isinstance(b, str) else json.dumps(b)}</script>'
                      for b in blocks)
    return _served(NEWS_URL, f"<html><head>{scripts}</head><body>{BODY}</body></html>")


OTHER_NEWS = {"@type": "NewsArticle", "headline": "Other news", "datePublished": "2026-12-22"}


@pytest.mark.parametrize("block", [
    {"@type": "ItemList", "itemListElement": [OTHER_NEWS]},
    {"@graph": [{"@type": "ItemList", "itemListElement": [{"@type": "ListItem", "item": OTHER_NEWS}]}]},
    {"@type": "Organization", "name": "Acme", "datePublished": "2026-12-22"},
    {"@type": "WebPage", "hasPart": [OTHER_NEWS], "comment": {"@type": "Comment", "datePublished": "2026-12-22"}},
    {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "datePublished": "2026-12-22"}]},
    {"@type": "WebPage", "datePublished": "2023-02-01", "dateModified": "2026-12-22"},     # a template's touch
    {"@type": "WebPage", "dateModified": "2026-12-22"},
])
def test_a_related_articles_date_or_a_late_touch_is_not_the_pages(block):
    fetched = _dated(block)
    assert "2026-12-22" not in fetched.page.dates + fetched.page.published
    assert not signals._date_on_page("2026-12-22", fetched.page)
    assert "2026-12-22" not in research._published(fetched, {})


@pytest.mark.parametrize("block", [
    {"@type": "NewsArticle", "datePublished": "2026-12-22"},
    {"@graph": [{"@type": "ItemList", "itemListElement": []}, {"@type": ["Article"], "datePublished": "2026-12-22"}]},
    {"@type": "WebPage", "mainEntity": {"@type": "BlogPosting", "datePublished": "2026-12-22"}},
    [{"@type": "JobPosting", "datePublished": "2026-12-22"}],
    '//<![CDATA[\n{"@type": "Article", "datePublished": "2026-12-22"}\n//]]>',
    '{"@type": "Article", "headline": "two\nlines", "datePublished": "2026-12-22"}',
    {"@type": "Article", "datePublished": "2026-12-20", "dateModified": "2026-12-22"},      # a correction
])
def test_the_main_objects_date_is_still_the_pages(block):
    assert signals._date_on_page("2026-12-22", _dated(block).page)


# ── relocation is bounded before it starts ───────────────────────────────────


@pytest.fixture
def relocations(monkeypatch) -> list[int]:
    calls: list[int] = []
    real = Selector.relocate

    def counting(self: Selector, *args: object, **kwargs: object) -> object:
        calls.append(1)
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Selector, "relocate", counting)
    return calls


def test_an_ordinary_team_page_is_still_relocated(settings, relocations):
    ctx, _ = context(settings, Model())
    for _visit in range(2):                                 # the second visit has a saved grid to find
        assert [p.name for p in read(ctx, page("team", STAFF), "team")] == ["Anna Testperson", "Bo Testperson"]
    assert relocations == [1]


def test_a_huge_page_is_read_afresh_and_leaves_the_card_workers_free(settings, relocations):
    ctx, _ = context(settings, Model())
    read(ctx, page("team", STAFF), "team")                  # saves the grid's fingerprint
    huge = page("team", "<div class='g'></div>" * 8_000 + STAFF)
    assert [p.name for p in read(ctx, huge, "team")] == ["Anna Testperson", "Bo Testperson"]
    assert relocations == []
    free = threading.Barrier(3)                             # both workers take a job at once
    jobs = [people._PEOPLE_POOL.submit(free.wait, 2) for _ in range(2)]
    free.wait(2)
    assert all(job.result(2) is not None for job in jobs)


# ── a "banner" that holds the page is not one ────────────────────────────────

MENU = "<nav>" + " ".join(f"<a href='/n{i}'>Navigeringslänk nummer {i} i menyn</a>" for i in range(3)) + "</nav>"
WORDS = "<div><h2>Om oss</h2><p>" + "Vi tillverkar pumpar och ventiler för industrin sedan 1952. " * 8 + "</p></div>"
FOOT = "<footer>Acme Pumpverk AB, Industrigatan 1, Borås.</footer>"


def _extracted(body: str) -> Page:
    return extract(f"<html><body>{MENU}{body}{FOOT}</body></html>", f"https://{DOMAIN}/")


@pytest.mark.parametrize("wrapper", [
    '<div class="site cookiebar-visible">{}</div>',
    '<div id="page" class="page-cookie-law">{}</div>',
    '<div id="cookie-consent-wrapper">{}</div>',
    '<div class="consent-active">{}</div>',
    '<div class="content cmplz-optin">{}</div>',
    '<div class="wp-cookies-blocked">{}</div>',
    '<section class="product cookies">{}</section>',
    '<section class="consent-management-features">{}</section>',
    '<div class="consent-active"><div class="cookies-blocked">{}</div></div>',
])
def test_a_wrapper_with_a_cookie_word_keeps_the_pages_text(wrapper):
    got = _extracted(wrapper.format(WORDS))
    assert "pumpar" in got.main_text and "Om oss" in got.main_text


BANNER_TEXT = "<p>" + "Vi och våra partner lagrar kakor på din enhet för att mäta besök. " * 30 + "</p>"


@pytest.mark.parametrize("banner", [
    '<dialog class="cookie-banner">{}</dialog>',
    '<div class="cookie-banner" role="dialog">{}</div>',
    '<div class="consent-box" aria-modal="true">{}</div>',
    '<div id="onetrust-consent-sdk">{}</div>',
    '<div id="CybotCookiebotDialog">{}</div>',
])
def test_a_long_dialog_of_a_consent_tool_is_left_out_however_much_it_says(banner):
    got = _extracted(WORDS + banner.format(BANNER_TEXT))
    assert "pumpar" in got.main_text and "kakor" not in got.main_text and "kakor" in got.text


def test_a_banner_inside_a_wrapper_is_still_left_out():
    inner = '<div class="cookie-notice"><p>Vi använder kakor.</p></div>'
    got = _extracted(f'<div class="cookiebar-visible">{inner}{WORDS}</div>')
    assert "pumpar" in got.main_text and "kakor" not in got.main_text


# ── a posting's end date ─────────────────────────────────────────────────────

WRITTEN = ["{d.year}-{d.month}-{d.day}", "{d.year}/{d.month:02}/{d.day:02}", "{d.year}.{d.month}.{d.day}",
           "{d.day:02}.{d.month:02}.{d.year}", "{d.day}.{d.month}.{d.year}", "{d.year}-{d.month}-{d.day}T23:59"]


@pytest.mark.parametrize("shape", WRITTEN)
def test_an_end_date_is_read_however_it_is_written(settings, shape):
    over, ahead = date.fromisoformat(ago(30)), date.fromisoformat(ago(-30))
    assert careers(settings, posting(posted=ago(40), until=shape.format(d=over))) is None
    found = careers(settings, posting(posted=ago(5), until=shape.format(d=ahead)))
    assert found is not None and found.verified and found.date == ago(5)


def test_a_dotted_date_is_read_day_first():
    assert ats._end_day("01.10.2026") == date(2026, 10, 1) and ats._end_day("10.31.2026") is None


@pytest.mark.parametrize("until", ["01/10/2026", "snarast", "Q4 2026", "31.02.2026", 1759276800])
def test_an_end_date_nobody_can_read_verifies_nothing(settings, until):
    dated = careers(settings, posting(posted=ago(5), until=until))
    assert dated is not None and not dated.verified
    # nor do the same posting's words in the page's text
    undated = careers(settings, "<ul><li>Hållbarhetschef</li></ul>" + posting(until=until))
    assert undated is not None and not undated.verified


def test_a_posting_with_a_readable_end_date_is_preferred_to_one_without(settings):
    found = careers(settings, posting("Hållbarhetschef Nord", posted=ago(2), until="snarast")
                    + posting("Hållbarhetschef Syd", posted=ago(9), until=ago(-30)))
    assert found is not None and found.verified and found.evidence[0].quote == "Hållbarhetschef Syd"
