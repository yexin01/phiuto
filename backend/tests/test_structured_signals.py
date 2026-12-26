"""Timing signals from what a company publishes: openings (not prose) on its careers page, the dates and job postings
it states for machines, its own Teamtailor feed, and the parts of a long page a model is sent. Offline; every company
and person here is invented."""

from __future__ import annotations

import asyncio
import json
from datetime import timedelta
from types import SimpleNamespace
from typing import Any

import pytest

from phiuto import ats, research, signals, techdetect
from phiuto.context import classify_urls, site_map
from phiuto.extras import ExtrasFlags, ExtrasRun
from phiuto.gateway import FetchResult
from phiuto.htmltext import extract, grounds_claim, select_passages
from phiuto.models import BuyingRole, Company, Competitor, GoalSpec, ModelField, Signal
from phiuto.qualify import Assessed
from phiuto.schemas import QuoteCheckOut, ResearchOut, SignalOut
from tests.test_ats import FETCHED, SITE, TODAY, board, client, fast, link_page, serve
from tests.test_ats_xml import tt_feed, tt_item
from tests.test_pipeline_fixes import MODEL, UTC_TODAY, _ctx, _signals, page, served

CAREERS = "https://acme.example/karriar"
HOME = "https://acme.example/"
SCRIPT = '<script src="https://scripts.teamtailor-cdn.com/widget/build/app.js"></script>'


def careers(settings, body: str, titles: tuple[str, ...] = ("Hållbarhetschef",), function: str = "Sustainability",
            head: str = "", url: str = CAREERS) -> Signal | None:
    fetched = served(url, f"<html><head>{head}</head><body><main><h1>Karriär</h1>{body}</main></body></html>")
    home = page(HOME, "Acme Pumpverk tillverkar pumpar.")
    company = Company(id="c", name="Acme Pumpverk AB", domain="acme.example", website=HOME)
    assessed = Assessed(company=company, criteria=[], home=home, pages=[home], smap={"careers": [url]})
    goal = GoalSpec(statement="", persona=[BuyingRole(function=function, titles=list(titles))])
    return asyncio.run(signals._careers_signal(_ctx(settings, pages={url: fetched}), goal, assessed))


def posting(title: str = "Hållbarhetschef", *, posted: str | None = None, until: str | None = None,
            employer: str = "Acme Pumpverk AB", url: str | None = None) -> str:
    node: dict[str, Any] = {"@context": "https://schema.org", "@type": "JobPosting", "title": title,
                            "hiringOrganization": {"@type": "Organization", "name": employer}}
    for key, value in (("datePosted", posted), ("validThrough", until), ("url", url)):
        if value is not None:
            node[key] = value
    return f'<script type="application/ld+json">{json.dumps(node)}</script>'


def ago(days: int) -> str:
    return (UTC_TODAY - timedelta(days=days)).isoformat()


# ── a careers page's prose is not an opening ─────────────────────────────────


@pytest.mark.parametrize("body", [
    "<p>Vi har just nu inga lediga tjänster.</p><p>Hållbarhet genomsyrar allt vi gör på Acme.</p>",
    "<p>Hållbarhet genomsyrar allt vi gör på Acme.</p>",
    "<ul><li>Hållbarhet</li><li>Arbetsglädje</li></ul>",
    "<p><a href='/hallbarhet'>Hållbarhet</a></p>",
    "<p>Möt vår hållbarhetschef och läs hur vi arbetar.</p>",
    "<ul><li>Möt vår hållbarhetschef</li></ul>",
    "<ul><li>Hållbarhetschefen berättar om sin vardag hos oss.</li></ul>",
])
def test_prose_values_and_menu_items_about_the_function_are_not_hiring(settings, body):
    assert careers(settings, body) is None


@pytest.mark.parametrize(("body", "quote"), [
    ("<ul><li>Hållbarhetscontroller, Köping</li></ul>", "Hållbarhetscontroller, Köping"),
    ("<p><a href='/jobb/7'>Senior Hållbarhetsstrateg</a> Köping</p>", "Senior Hållbarhetsstrateg Köping"),
    ("<a href='/jobb/8'><h3>Hållbarhetsspecialist</h3><p>Köping</p></a>", "Hållbarhetsspecialist"),
    ("<p>Vi söker en Hållbarhetscontroller till Köping.</p>", "Vi söker en Hållbarhetscontroller till Köping."),
    ("<p>Vi søker en bærekraftig leder innen hållbarhet.</p>", "Vi søker en bærekraftig leder innen hållbarhet."),
])
def test_a_listed_linked_or_announced_role_still_counts(settings, body, quote):
    found = careers(settings, body)
    assert found is not None and found.verified and found.evidence[0].quote == quote


def test_an_english_title_behind_a_modifier_counts_in_a_list(settings):
    found = careers(settings, "<ul><li>Head of Sustainability</li></ul>", titles=("Head of Sustainability",))
    assert found is not None and found.evidence[0].quote == "Head of Sustainability"


@pytest.mark.parametrize("sentence", [
    "Vi har just nu inga lediga tjänster.",
    "There are currently no open positions at Acme.",
    "We are not hiring at the moment.",
    "We aren't currently recruiting new people.",
    "Vi rekryterar inte just nu.",
    "Vi har ingen ledige stillinger akkurat nå.",
    "Meillä ei ole tällä hetkellä avoimia työpaikkoja.",
    "Derzeit haben wir keine offenen Stellen.",
])
def test_a_page_that_says_it_has_no_openings_yields_nothing(settings, sentence):
    body = f"<p>{sentence}</p><ul><li>Hållbarhetschef</li></ul>"
    assert careers(settings, body) is None
    assert careers(settings, body + posting(posted=ago(3))) is None          # a posting left in the mark-up is stale
    assert careers(settings, f"<p>{sentence}</p><p>Vi söker en ny VD.</p>", titles=("VD",), function="Management") is None


@pytest.mark.parametrize("sentence", [
    "Hittar du inga lediga tjänster som passar dig? Skicka en spontanansökan.",
    "If there are no open positions, send us a spontaneous application.",
    "Vi har inga lediga tjänster som matchar just din profil? Hör av dig ändå.",
    "We are not hiring just anyone.",
    "Vi anställer inte för meriter utan för inställning.",
])
def test_boilerplate_about_spontaneous_applications_does_not_hide_a_listed_opening(settings, sentence):
    assert careers(settings, f"<p>{sentence}</p><ul><li>Hållbarhetschef</li></ul>") is not None


@pytest.mark.parametrize(("line", "titles", "function"), [
    ("Vi söker alltid människor som brinner för kvalitet.", ("Kvalitetschef",), "Quality"),
    ("We are proud of our position as a quality leader in pumps.", ("Quality Manager",), "Quality"),
    ("Ansök idag och bli en del av vår hållbarhetsresa!", ("Hållbarhetschef",), "Sustainability"),
    ("Our hiring process reflects our commitment to sustainability.", ("Sustainability Manager",), "Sustainability"),
    ("Our CTO explains why we are in a strong position in the market.", ("CTO", "IT-chef"), "Technology"),
    ("Ansök gärna, vår IT-chef berättar mer om kulturen.", ("CTO", "IT-chef"), "Technology"),
    ("We are hiring! Join a company with a leading market position in marketing automation.", ("Head of Marketing",),
     "Marketing"),
    ("Vi söker en ekonomiassistent till försäljningsavdelningen.", ("Försäljningschef",), "Sales"),
    ("Looking for an opening? Read how our sales team works.", ("Sales Director",), "Sales"),
    ("Vi söker en assistent till vår kvalitetschef.", ("Kvalitetschef",), "Quality"),
    ("We are hiring an Executive Assistant to the CEO.", ("CEO",), "Management"),
    ("Ingen ledig tjänst för dig? Skicka en spontanansökan till vår hållbarhetschef.", ("Hållbarhetschef",),
     "Sustainability"),
    ("Möt Kim som fick bli vår nya platschef. Vi söker fler till teamet!", ("Platschef",), "Production"),
    ("Vill du bli assistent till vår nya platschef?", ("Platschef",), "Production"),
    ("Our quality manager (since 2012) explains our hiring process.", ("Quality Manager",), "Quality"),
    ("Du kan läsa hur Kim fick bli vår nya platschef.", ("Platschef",), "Production"),
    ("Vill du bli vår nästa platschef? Skicka en spontanansökan.", ("Platschef",), "Production"),
    ("Kim, quality manager (who also leads our hiring), tells more.", ("Quality Manager",), "Quality"),
])
def test_a_line_that_only_mentions_hiring_and_the_function_is_no_opening(settings, line, titles, function):
    assert careers(settings, f"<p>{line}</p>", titles=titles, function=function) is None


@pytest.mark.parametrize(("line", "titles", "function"), [
    ("Lediga tjänster: Hållbarhetschef", ("Hållbarhetschef",), "Sustainability"),
    ("Hållbarhetschef sökes till vår fabrik i Köping.", ("Hållbarhetschef",), "Sustainability"),
    ("Vi söker vår nya hållbarhetschef.", ("Hållbarhetschef",), "Sustainability"),
    ("Vi söker en driven, noggrann och erfaren hållbarhetschef.", ("Hållbarhetschef",), "Sustainability"),
    ("Open position: Quality Manager (f/m/d)", ("Quality Manager",), "Quality"),
    ("We are hiring a quality assurance manager.", ("Quality Manager",), "Quality"),
    ("Apply for the position of Head of Sustainability.", ("Head of Sustainability",), "Sustainability"),
    ("Haemme laatupäällikköä Tampereelle.", ("Laatupäällikkö",), "Quality"),
    ("Wir suchen einen Qualitätsmanager (m/w/d).", ("Qualitätsmanager",), "Quality"),
    ("We are recruiting a new CTO.", ("CTO",), "Technology"),
    ("Vi söker dig som vill bli vår nya platschef.", ("Platschef", "Produktionschef"), "Production"),
    ("Vill du bli vår nästa produktionschef? Ansök senast 1 februari.", ("Platschef", "Produktionschef"), "Production"),
    ("Production Manager (full time) – apply today", ("Platschef", "Produktionschef"), "Production"),
])
def test_a_job_title_right_beside_the_hiring_word_is_an_opening(settings, line, titles, function):
    found = careers(settings, f"<p>{line}</p>", titles=titles, function=function)
    assert found is not None and found.evidence[0].quote == line


@pytest.mark.parametrize("title", ["Spontanansökan – Hållbarhetschef", "Open application: Hållbarhetschef",
                                   "Initiativbewerbung Hållbarhetschef"])
def test_an_open_application_is_no_opening_declared_or_listed(settings, title):
    assert careers(settings, posting(title, posted=ago(3))) is None
    assert careers(settings, f"<ul><li><a href='/jobb/1'>{title}</a></li></ul>") is None


# ── dates stated for machines ────────────────────────────────────────────────


def test_json_ld_and_the_two_other_meta_date_forms_are_read_as_iso_dates():
    block = json.dumps({"@graph": [{"@type": "NewsArticle", "datePublished": "2026-11-02T08:00:00+01:00",
                                    "dateModified": "2026-11-04"}]})
    html = (f'<html><head><script type="application/ld+json">{block}</script>'
            '<meta name="date" content="20261105">'
            '<meta name="pubdate" content="Fri, 06 Nov 2026 09:05:16 +0100"></head><body><p>Nyhet</p></body></html>')
    got = extract(html, HOME)
    assert got.dates == ["2026-11-02T08:00:00+01:00", "2026-11-04", "2026-11-05", "2026-11-06"]
    assert got.published == ["2026-11-02T08:00:00+01:00", "2026-11-05", "2026-11-06"]        # never the modification
    assert got.text == "Nyhet"


def test_json_ld_is_read_within_bounds_and_only_where_a_browser_would_read_it():
    one = '<script type="application/ld+json">{"datePublished": "2026-11-02"}</script>'
    huge = ('<script type="application/ld+json">{"pad": "' + "x" * 200_000
            + '", "datePublished": "2026-01-01"}</script>')
    assert extract(f"<template>{one}</template><p>a</p>", HOME).dates == []
    assert extract(huge + one, HOME).dates == ["2026-11-02"]                 # the block over the cap is not read
    assert len(extract(one * 40, HOME).dates) == 8                           # nor more than eight blocks
    nested = '<script type="application/ld+json">' + "[" * 100_000 + "</script><p>b</p>"
    assert extract(nested, HOME).text == "b"


def test_a_date_only_the_mark_up_states_dates_the_signal_and_says_so(settings):
    url = "https://branschnytt.example/acme-plant"
    quote = "Acme Pumpverk bygger en ny fabrik i Köping."
    signal = SignalOut(type="expansion", summary="A new plant in Köping", date=ago(10), url=url, quote=quote,
                       competitor="")
    block = f'<script type="application/ld+json">{{"datePublished": "{ago(10)}"}}</script>'
    marked, _ = _signals(settings, {url: page(url, quote, head=block)}, signal)
    assert marked.signals[0].age_days == 10
    assert marked.signals[0].summary == "A new plant in Köping (date read from the page's markup)"
    printed, _ = _signals(settings, {url: page(url, quote, f"Publicerad {ago(10)}", head=block)}, signal)
    assert printed.signals[0].summary == "A new plant in Köping"


# ── postings the careers page declares ───────────────────────────────────────


def test_a_declared_posting_is_a_dated_signal_quoting_its_title(settings):
    found = careers(settings, "<p>Kom och jobba hos oss.</p>"
                    + posting(posted=ago(5), until=ago(-20), url="/jobb/42"))
    assert found is not None and found.verified and found.date == ago(5) and found.age_days == 5
    assert found.evidence[0].quote == "Hållbarhetschef" and found.evidence[0].source_kind == "job_post"
    assert found.evidence[0].url == "https://acme.example/jobb/42"
    assert "read from the page's structured data" in found.summary


@pytest.mark.parametrize("kw", [
    {"posted": "2026-01-10", "until": "2026-02-01"},                 # expired
    {"posted": "2020-01-10"},                                        # older than two years
    {"posted": "2026-11-01", "employer": "Annat Bolag AB"},          # another employer's ad
    {"posted": "2026-11-01", "title": "Lagerarbetare"},              # not the function the seller sells to
])
def test_a_posting_that_is_expired_old_or_not_theirs_is_no_signal(settings, kw):
    title = kw.pop("title", "Hållbarhetschef")
    assert careers(settings, posting(title, **kw)) is None


def test_an_undated_posting_is_kept_but_not_verified(settings):
    found = careers(settings, posting())
    assert found is not None and not found.verified and found.date == "" and found.age_days is None


def test_the_words_of_an_expired_posting_are_not_an_opening(settings):
    body = "<ul><li>Hållbarhetschef</li></ul>" + posting(posted="2026-01-10", until="2026-02-01")
    assert careers(settings, body) is None
    other = careers(settings, "<ul><li>Hållbarhetschef</li><li>Hållbarhetsstrateg</li></ul>"
                    + posting(posted="2026-01-10", until="2026-02-01"))
    assert other is not None and other.evidence[0].quote == "Hållbarhetsstrateg"


def test_a_careers_page_without_postings_is_not_handed_to_a_worker(settings, monkeypatch):
    # a thread hop for every careers page reorders which company's spend is reserved first, so two equal runs differ
    def read(*_args, **_kwargs):
        raise AssertionError("there is no posting to read")

    monkeypatch.setattr(ats, "declared_hiring", read)
    found = careers(settings, "<ul><li>Hållbarhetschef</li></ul>")
    assert found is not None and found.evidence[0].quote == "Hållbarhetschef"


def test_postings_on_a_careers_page_that_is_not_their_own_site_are_not_read(settings):
    found = careers(settings, posting(posted=ago(5)), url="https://jobbtavlan.example/acme")
    assert found is None


# ── a Teamtailor careers site on the company's own host ──────────────────────


class Feed:
    """The gateway's ``fetch`` over one answer, recording what was asked."""

    def __init__(self, body: bytes = b"", *, outcome: str = "ok", final_url: str = "") -> None:
        self.asked: list[str] = []
        self.body, self.outcome, self.final_url = body, outcome, final_url

    async def fetch(self, url: str) -> FetchResult:
        self.asked.append(url)
        ok = self.outcome == "ok"
        return FetchResult(url=url, final_url=self.final_url or url, outcome=self.outcome, status=200 if ok else 404,
                           html=self.body.decode("utf-8") if ok else "", content_type="application/rss+xml",
                           fetched_at=FETCHED)


def own_site_study(gw: Any, *, today=TODAY) -> ats.AtsResult:
    careers_page = link_page(f"https://career.{SITE}/", scripts=("https://scripts.teamtailor-cdn.com/w.js",))
    api, seen = client(serve({}))
    result = asyncio.run(ats.study(api, [careers_page], SITE, company_name="Fiktivia AB", role_titles=["Head of Data"],
                                   role_function="Data", caps=fast(), today=today, gw=gw))
    assert seen == []                       # their own site is never read through the vendor API client
    return result


def test_their_own_teamtailor_site_is_read_from_its_jobs_feed_through_the_gateway():
    gw = Feed(tt_feed(tt_item("Head of Data", link=f"https://career.{SITE}/jobs/1-head-of-data")))
    got = own_site_study(gw)
    assert gw.asked == [f"https://career.{SITE}/jobs.rss"]
    assert got.facts.postings_read and got.facts.n_matching == 1 and not got.facts.only_linked
    assert got.signal.verified and got.signal.date == "2026-07-24"
    assert got.signal.evidence[0].url == f"https://career.{SITE}/jobs/1-head-of-data"
    assert got.signal.evidence[0].independence_group == SITE


@pytest.mark.parametrize("gw", [
    Feed(outcome="robots_refused"), Feed(outcome="http_error"),
    Feed(tt_feed(tt_item("Head of Data")), final_url="https://elsewhere.example/jobs.rss"),
    Feed(b"<!DOCTYPE rss [<!ENTITY a 'b'>]><rss/>"),
])
def test_a_feed_that_is_refused_moved_or_unsafe_is_a_board_and_no_postings(gw):
    got = own_site_study(gw)
    assert got.signal is None and got.facts is not None and not got.facts.postings_read


def test_the_feed_is_read_from_the_careers_host_not_the_home_page_that_carries_a_widget():
    pages = [link_page(f"https://{SITE}/", scripts=("https://scripts.teamtailor-cdn.com/w.js",)),
             link_page(f"https://career.{SITE}/", scripts=("https://scripts.teamtailor-cdn.com/w.js",))]
    [found] = ats.detect_boards(pages, SITE)
    assert ats.own_feed_url(found) == f"https://career.{SITE}/jobs.rss"
    assert ats.own_feed_url(board("teamtailor", how="link")) == ""


def test_an_undated_board_posting_is_not_verified():
    jobs = {"departments": [{"id": 1, "name": "Data", "jobs": [
        {"id": 1, "title": "Data Engineer", "absolute_url": "https://job-boards.greenhouse.io/fiktivia/jobs/1",
         "first_published": "not a date"}]}]}
    api, _seen = client(serve({"boards-api.greenhouse.io": jobs}))
    read = asyncio.run(ats.fetch_postings(api, board(), fast(), company_name="Fiktivia AB"))
    signal = ats.hiring_signal(ats.hiring_facts(read, ["Head of Data"], "Data"), today=TODAY)
    assert signal.date == "" and not signal.verified


# ── page classification ──────────────────────────────────────────────────────


def test_file_extensions_and_underscores_do_not_hide_a_page():
    urls = [f"https://acme.example{path}" for path in
            ("/team.aspx", "/kontakt.php", "/medarbetare_sv", "/om_oss.html", "/sv/karriar.jsp")]
    got = classify_urls(urls, "acme.example")
    assert set(got["team"]) == {urls[0], urls[2]}
    assert got["contact"] == [urls[1]] and got["about"] == [urls[3]] and got["careers"] == [urls[4]]


def test_an_anchor_may_end_with_a_page_word_but_not_any_phrase_does():
    labels = ["Vårt team", "Våra kunder", "Lediga tjänster", "Läs mer om", "Social media", "Asset management",
              "Job board"]
    html = "".join(f'<a href="https://acme.example/p{i}">{label}</a>' for i, label in enumerate(labels))
    got = {kind: urls for kind, urls in site_map(extract(html, HOME)).items() if urls}
    assert got == {"team": ["https://acme.example/p0"], "customers": ["https://acme.example/p1"],
                   "careers": ["https://acme.example/p2"]}


# ── consent banners ──────────────────────────────────────────────────────────


FILLER = "<p>" + "Acme Pumpverk bygger pumpar i Köping. " * 8 + "</p>"


@pytest.mark.parametrize("banner", [
    '<div id="onetrust-consent-sdk"><div><p>Vi använder kakor.</p></div></div>',
    '<div class="CybotCookiebotDialog"><h2>Kakor</h2><div>Godkänn alla kakor</div></div>',
    '<section class="page cookie-notice"><p>Kakor gör sidan bättre.</p></section>',
    '<aside id="didomi-host">Kakor</aside>',
    '<div id="usercentrics-root">Kakor</div>',
])
def test_a_consent_banner_is_left_out_of_what_a_model_reads(banner):
    got = extract(f"<html><body>{banner}<main>{FILLER}</main></body></html>", HOME)
    assert "kakor" not in got.main_text.lower() and "kakor" not in got.side_text.lower()
    assert "kakor" in got.text.lower() and "pumpar" in got.main_text


@pytest.mark.parametrize("markup", [
    '<div class="has-cookie-banner">{filler}</div>',
    '<div class="cookie-consent-wrapper"><h1>Kakor AB</h1>{filler}</div>',
    '<div class="cookie-banner">{filler}',                                  # never closed
])
def test_a_wrapper_or_broken_markup_keeps_its_words(markup):
    got = extract(f"<html><body>{markup.format(filler=FILLER)}</body></html>", HOME)
    assert "pumpar" in got.main_text


# ── the passages a model is sent ─────────────────────────────────────────────


NEWS = "Acme Pumpverk rekryterar en hållbarhetschef när bolaget öppnar en ny fabrik i Köping."
LONG = "\n".join([f"Rad {i} handlar om vår långa historia och våra värderingar." for i in range(120)] + [NEWS]
                 + [f"Stycke {i} med allmän text." for i in range(40)])


def test_the_relevant_passage_is_sent_even_from_far_down_the_page_and_stays_quotable():
    sent = select_passages(LONG, "rekryterar hållbarhetschef fabrik", 2600)
    assert NEWS in sent and sent.startswith("Rad 0 ") and len(sent) <= 2650
    assert sent.index("Rad 0 ") < sent.index(NEWS) and "[…]" in sent and sent.endswith("[…trimmed]")
    assert grounds_claim(NEWS, LONG)
    assert sent == select_passages(LONG, "rekryterar hållbarhetschef fabrik", 2600)
    assert select_passages("kort text", "kort", 2600) == "kort text"


def test_one_endless_line_is_cut_into_passages_not_sent_whole():
    line = "ord " * 5000 + "rekryterar hållbarhetschef nu " + "ord " * 5000
    sent = select_passages(line, "rekryterar hållbarhetschef", 1000)
    assert "rekryterar hållbarhetschef" in sent and len(sent) <= 1100


class _Capture:
    def __init__(self) -> None:
        self.prompts: list[str] = []
        self.meter = SimpleNamespace(note_free=lambda *a, **k: None, refused=lambda *a, **k: None)

    async def structured(self, seam: str, _system: str, user: str, schema: type, **_kw: Any) -> Any:
        self.prompts.append(user)
        if schema is QuoteCheckOut:
            return QuoteCheckOut(supported=False, quote="", date="")
        return ResearchOut(signals=[], person_mentions=[])


def test_signal_research_and_the_quote_check_read_the_relevant_part_of_a_long_page(settings):
    url = "https://branschnytt.example/acme"
    head = f'<script type="application/ld+json">{{"datePublished": "{ago(4)}"}}</script>'
    llm = _Capture()
    ctx = _ctx(settings, pages={url: page(url, *LONG.split("\n"), head=head)}, llm=llm)
    company = Company(id="c1", name="Acme Pumpverk AB", domain="acme.example", website=HOME)
    goal = GoalSpec(statement="", persona=[BuyingRole(function="Sustainability", titles=["Hållbarhetschef"])])
    result = SimpleNamespace(url=url, domain="branschnytt.example", published="", title="", snippet="")
    asyncio.run(research._read_pages_for_signals(ctx, goal, MODEL, company, None, [[result], [], []]))
    assert NEWS in llm.prompts[0]
    assert f"PUBLISHED: {ago(4)} (stated in the page's mark-up)" in llm.prompts[0]
    asyncio.run(signals._verify(ctx, "Acme Pumpverk öppnar en ny fabrik i Köping", url, "not on the page at all"))
    assert NEWS in llm.prompts[1]


# ── pages the run already holds ──────────────────────────────────────────────


def _held(settings, pages: dict[str, FetchResult], smap: dict[str, list[str]]):
    home = page(HOME, "Acme Pumpverk tillverkar pumpar.")
    company = Company(id="c", name="Acme Pumpverk AB", domain="acme.example", website=HOME)
    assessed = Assessed(company=company, criteria=[], home=home, pages=[home], smap=smap)
    ctx = _ctx(settings, pages=pages)
    ctx.gw.held = dict(pages).get                                            # what the run has fetched so far
    return ctx, assessed


def test_tech_detection_reads_the_team_contact_and_careers_pages_already_fetched(settings):
    team = served("https://acme.example/team", '<script src="https://widget.intercom.io/w.js"></script><p>Team</p>')
    ctx, assessed = _held(settings, {team.url: team}, {"team": [team.url], "contact": ["https://acme.example/kontakt"]})
    assert [p.url for p in signals.held_pages(ctx, assessed, ("team", "contact"))] == [team.url]
    ctx.record_source = lambda *a, **k: None                                 # type: ignore[method-assign]
    ctx.emit = lambda *a, **k: None                                          # type: ignore[method-assign]
    assert [item.vendor for item in techdetect.company_stack(ctx, assessed)] == ["Intercom"]


def test_a_neighbour_on_the_same_hosting_platform_is_not_the_companys_own_page(settings):
    # a hosting platform's customer is keyed on its own name there (``urls.isolated_site``): another customer's page is
    # no more theirs than a stranger's, though both end in the platform's name
    home = page("https://acme.wixsite.com/", "Acme Pumpverk tillverkar pumpar.")
    company = Company(id="c", name="Acme Pumpverk AB", domain="acme.wixsite.com", website=home.url)
    mine = served("https://acme.wixsite.com/team", '<script src="https://widget.intercom.io/w.js"></script><p>Team</p>')
    theirs = served("https://annan.wixsite.com/team", '<script src="https://js.hs-scripts.com/1.js"></script><p>Team</p>')
    jobs = served("https://annan.wixsite.com/jobb", "<main><h1>Jobb</h1>" + posting(posted=ago(5)) + "</main>")
    assessed = Assessed(company=company, criteria=[], home=home, pages=[home],
                        smap={"team": [theirs.url, mine.url], "careers": [jobs.url]})
    held = {fetched.url: fetched for fetched in (mine, theirs, jobs)}
    ctx = _ctx(settings, pages=held)
    ctx.gw.held = dict(held).get
    assert [p.url for p in signals.held_pages(ctx, assessed, ("team", "careers"))] == [mine.url]
    ctx.record_source = lambda *a, **k: None                                 # type: ignore[method-assign]
    ctx.emit = lambda *a, **k: None                                          # type: ignore[method-assign]
    assert [item.vendor for item in techdetect.company_stack(ctx, assessed)] == ["Intercom"]
    goal = GoalSpec(statement="", persona=[BuyingRole(function="Sustainability", titles=["Hållbarhetschef"])])
    assert asyncio.run(signals._careers_signal(ctx, goal, assessed)) is None


def test_a_tool_the_careers_page_asks_for_is_a_footprint(settings):
    jobs = page(CAREERS, "Vi söker en controller med vana av Reportly.")
    ctx, assessed = _held(settings, {CAREERS: jobs}, {"careers": [CAREERS]})
    model = MODEL.model_copy(update={"competitors": [Competitor(name="Reportly", angle="swap")]})
    goal = GoalSpec(statement="", competitors=["Reportly"],
                    persona=[BuyingRole(function="Sustainability", titles=["Hållbarhetschef"])])
    got = asyncio.run(signals.find_company_signals(ctx, goal, model, assessed))
    assert [v.competitor for v in got.competitor_view] == ["Reportly"]
    assert got.competitor_view[0].evidence[0].url == CAREERS


# ── the newsroom budget ──────────────────────────────────────────────────────


@pytest.mark.parametrize(("flags", "fetches"), [
    (ExtrasFlags(), 120), (ExtrasFlags(max_companies=10), 20), (ExtrasFlags(max_companies=500), 400),
    (ExtrasFlags(newsroom_fetches_per_run=3), 3), (ExtrasFlags.from_env({"PHIUTO_NEWSROOM_FETCHES": "0"}), 0),
])
def test_the_newsroom_budget_covers_every_company_the_run_may_enrich_unless_the_operator_says(flags, fetches):
    run = ExtrasRun.for_run(flags, user_agent="PhiutoTest/0", offline=True)
    assert run.newsroom_budget.fetches == fetches
