"""``site.timeline`` — dated site-change events, offline.

The company web is a synthetic ``*.example`` site served by a fake gateway from
``fixtures/extras/timeline``; the Internet Archive answers through ``httpx.MockTransport`` behind
``ApiClient``. The CDX rows have the shape the live endpoint returned on 2026-09-29 (a header row
``["original", "timestamp"]``, then one ``[url, yyyyMMddhhmmss]`` row per URL key; an HTTP 400 with an
empty body for a bad parameter; ``[]`` for no match) — with every value invented. No network, no real
company, no real person: "Anna Exempel" and ``person@example.com`` are planted placeholders the leak
tests hunt for.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse
from xml.sax.saxutils import escape as xml_escape

import httpx
import pytest

from phiuto import timeline as tl
from phiuto.apiclient import ApiClient
from phiuto.extras_types import LANES, SourceRow
from phiuto.gateway import FetchResult
from phiuto.llm import BudgetExceeded
from phiuto.signals import score_signal
from phiuto.timeline import (
    TIMELINE_HOSTS, PageClass, TimelineBudget, TimelineEvent, TimelineFacts, classify_path, is_person_path,
    lastmod_trustworthy, parse_lastmod, parse_sitemap, robots_sitemaps, timeline_facts, timeline_signals,
)

FIX = Path(__file__).parent / "fixtures" / "extras" / "timeline"
NOW = datetime(2026, 9, 29, 12, 0, tzinfo=timezone.utc)
CUTOFF = NOW.date() - timedelta(days=tl.WINDOW_DAYS)            # 2025-03-30
S = "https://fjordtech.example"
FETCHED = "2026-09-29T11:59:00+00:00"
UA = "phiuto-test/0 (fixture)"
PERSON_NEEDLES = ("anna", "exempel", "person@example.com", "leadership", "medarbetare", "author", "/team",
                  "ceo", "mailto")
HOSTILE_NEEDLES = ("javascript", "data:text", "<script", "script>", "evil.example", "\u202e", "xn--",
                   "ignore-previous", "ignore previous", "system prompt", "xxxxxxxxxx")


def fx(name: str) -> str:
    return (FIX / name).read_text(encoding="utf-8")


# ── fakes ────────────────────────────────────────────────────────────────────


class FakeGateway:
    """``async fetch(url) -> FetchResult`` from a dict; unknown URLs are a 404, as the real one says."""

    def __init__(self, pages: dict[str, str | FetchResult | BaseException] | None = None) -> None:
        self.pages = pages or {}
        self.requested: list[str] = []

    async def fetch(self, url: str) -> FetchResult:
        self.requested.append(url)
        got = self.pages.get(url)
        if isinstance(got, BaseException):
            raise got
        if isinstance(got, FetchResult):
            return got
        if got is None:
            return FetchResult(url=url, final_url=url, status=404, outcome="http_error", detail="HTTP 404",
                               fetched_at=FETCHED)
        ctype = "text/plain" if url.endswith("robots.txt") else "application/xml"
        return FetchResult(url=url, final_url=url, status=200, outcome="ok", content_type=ctype, html=got,
                           fetched_at=FETCHED)


def site_pages() -> dict[str, str]:
    return {
        f"{S}/robots.txt": fx("robots.txt"),
        f"{S}/sitemap_index.xml": fx("sitemap_index.xml"),
        f"{S}/page-sitemap.xml": fx("page-sitemap.xml"),
        f"{S}/market-sitemap.xml": fx("market-sitemap.xml"),
        f"{S}/landing-sitemap-5.xml": fx("landing-sitemap-5.xml"),
        f"{S}/landing-sitemap-7.xml": fx("landing-sitemap-7.xml"),
    }


def cdx_client(handler) -> tuple[ApiClient, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    return ApiClient(set(TIMELINE_HOSTS), user_agent=UA, min_interval_s=0.0,
                     transport=httpx.MockTransport(record)), seen


def cdx_fixture_handler(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, content=fx("cdx_history.json"), headers={"content-type": "application/json"})


def run(coro):
    return asyncio.run(coro)


def facts_for(gw, **kw) -> TimelineFacts:
    kw.setdefault("now", NOW)
    kw.setdefault("home_market", "SE")
    return run(timeline_facts(gw, "fjordtech.example", **kw))


def dump_all(facts: TimelineFacts, signals=()) -> str:
    return json.dumps({"facts": facts.model_dump(), "sources": [dataclasses.asdict(r) for r in facts.sources],
                       "signals": [s.model_dump() for s in signals]}, ensure_ascii=False).casefold()


def by_class(facts: TimelineFacts, source: str | None = None) -> dict[str, TimelineEvent]:
    return {e.page_class: e for e in facts.events if source is None or e.source == source}


def listed_site(*paths: str, host: str = S) -> "FakeGateway":
    """A company whose sitemap LISTS these pages, undated: its own word that they exist (what corroborates an
    Archive capture — anyone can ask the Archive to capture a page)."""
    rows = "".join(f"<url><loc>{host}{p}</loc></url>" for p in paths)
    return FakeGateway({f"{host}/sitemap.xml": f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{rows}</urlset>'})


@pytest.fixture(autouse=True)
def _no_archive_pacing(monkeypatch):
    """The test ApiClients have ``min_interval_s=0``; the module's own start gate follows the constant."""
    monkeypatch.setattr(tl, "WAYBACK_MIN_INTERVAL_S", 0.0)


def cdx_rows(facts: TimelineFacts) -> list[SourceRow]:
    """The Archive's question rows."""
    return [r for r in facts.sources if r.engine == "wayback_cdx" and r.kind == "query"]


def file_rows(facts: TimelineFacts) -> list[SourceRow]:
    """One row per sitemap file the module read (or meant to): the GATEWAY already records its own fetch rows."""
    return [r for r in facts.sources if r.engine == "sitemap" and r.kind == "query"]


# ── classify_path ────────────────────────────────────────────────────────────


@pytest.mark.parametrize("url, kind, vendor, market, root", [
    (f"{S}/pricing", "pricing", "", "", True),
    (f"{S}/pricing/", "pricing", "", "", True),
    (f"{S}/en/pricing", "pricing", "", "", True),
    (f"{S}/priser", "pricing", "", "", True),
    (f"{S}/no/priser", "pricing", "", "NO", True),
    (f"{S}/pricing/enterprise", "pricing", "", "", False),
    (f"{S}/integrations", "integrations", "", "", True),
    (f"{S}/integrations/hubspot/", "integrations", "hubspot", "", True),
    (f"{S}/integrations/hubspot/setup", "integrations", "hubspot", "", False),
    (f"{S}/legal/subprocessors", "trust", "", "", True),
    (f"{S}/trust/subprocessors", "trust", "", "", True),
    (f"{S}/about/careers", "careers", "", "", True),
    (f"{S}/om-oss/karri%C3%A4r", "careers", "", "", True),
    (f"{S}/changelog", "changelog", "", "", True),
    (f"{S}/customer-stories", "customers", "", "", True),
    (f"{S}/partners", "partners", "", "", True),
    (f"{S}/no/", "market", "", "NO", True),
    (f"{S}/no/om-oss", "market", "", "NO", False),
    (f"{S}/sv-se/", "market", "", "SE", True),
    (f"{S}/en-gb/", "market", "", "GB", True),
    (f"{S}/de_AT/", "market", "", "AT", True),
    (f"{S}/fr-ca/tarifs", "pricing", "", "CA", True),
    (f"{S}/no/index.html", "market", "", "NO", True),
])
def test_classify_path_reads_page_classes_and_market_sections(url, kind, vendor, market, root):
    pc = classify_path(url)
    assert pc == PageClass(kind=kind, vendor=vendor, market=market, root=root)


def test_page_class_keys():
    assert classify_path(f"{S}/no/").key == "market/NO"
    assert classify_path(f"{S}/integrations/zapier").key == "integrations/zapier"
    assert classify_path(f"{S}/pricing").key == "pricing"
    assert classify_path(f"{S}/de/preise").key == "pricing:DE"                # a locale variant is its own class
    assert classify_path(f"{S}/no/integrations/zapier").key == "integrations/zapier:NO"


@pytest.mark.parametrize("url", [
    f"{S}/", f"{S}/about", f"{S}/en/", f"{S}/it/", f"{S}/hr/", f"{S}/ai/", f"{S}/blog/de/",
    f"{S}/blog/pricing-strategy", f"{S}/produkt/priser-och-mer", "", "not a url",
])
def test_unclassified_paths_return_none(url):
    assert classify_path(url) is None


@pytest.mark.parametrize("url", [
    f"{S}/team", f"{S}/team/anna-exempel", f"{S}/people/", f"{S}/about/leadership", f"{S}/medarbetare/anna-exempel",
    f"{S}/author/anna-exempel", f"{S}/profile/anna", f"{S}/de/team", f"{S}/careers/team",
    f"{S}/no/medarbeidere", f"{S}/@annaexempel", f"{S}/~anna", "https://www.linkedin.com/in/anna-exempel",
    f"{S}/integrations/hubspot/authors",
])
def test_person_paths_are_never_classified(url):
    assert is_person_path(url)
    assert classify_path(url) is None


@pytest.mark.parametrize("url", [
    "javascript:alert(1)", "data:text/html,<script>alert(1)</script>", "mailto:person@example.com",
    f"{S}/{'x' * 400}/pricing", "ftp://fjordtech.example/pricing", None, 42,
])
def test_classify_path_refuses_what_is_not_a_web_url(url):
    assert classify_path(url) is None


def test_classify_path_survives_unicode_and_cjk():
    assert classify_path(f"{S}/ja/%E6%96%99%E9%87%91") == PageClass("market", market="JP", root=False)
    assert classify_path(f"{S}/no/priser-%C3%A5%C3%A4%C3%B6-%C3%B8%C3%A6") == PageClass("market", market="NO", root=False)
    assert classify_path(f"{S}/pric\u202eing") is None


# ── the sitemap parser ───────────────────────────────────────────────────────


def test_parse_sitemap_reads_loc_and_lastmod_of_a_urlset_and_an_index():
    doc = parse_sitemap(fx("page-sitemap.xml"), today=NOW.date())
    assert doc.kind == "urlset"
    got = dict(doc.entries)
    assert got["https://www.fjordtech.example/pricing"] == date(2026, 9, 10)
    assert got[f"{S}/whats-new"] is None                       # in the future: not a date
    assert got[f"{S}/partners"] is None                        # "not-a-date"
    index = parse_sitemap(fx("sitemap_index.xml"), today=NOW.date())
    assert index.kind == "index" and len(index.entries) == 15
    assert index.entries[0] == (f"{S}/post-sitemap.xml", date(2026, 9, 27))


@pytest.mark.parametrize("text, expected", [
    ("2026-08-14", date(2026, 8, 14)), ("2026-08-14T10:00:00+02:00", date(2026, 8, 14)),
    ("2026-08-14T10:00:00.123Z", date(2026, 8, 14)), ("2026-08-14T10:00Z", date(2026, 8, 14)),
    ("2026-02-30", None), ("2026-08", None), ("14/08/2026", None), ("", None), ("1990-01-01", None),
    ("2026-10-02", None), ("2" * 5000, None),
])
def test_parse_lastmod_reads_w3c_dates_only(text, expected):
    assert parse_lastmod(text, today=NOW.date()) == expected


@pytest.mark.parametrize("name", ["xxe.xml", "billion_laughs.xml", "malformed.xml", "rss.xml"])
def test_parse_sitemap_refuses_entities_malformed_xml_and_other_documents(name):
    doc = parse_sitemap(fx(name), today=NOW.date())
    assert doc.kind == "" and doc.entries == ()


def test_parse_sitemap_survives_deep_nesting_and_refuses_an_oversized_body():
    deep = "<urlset>" + "<a>" * 5000 + "x" + "</a>" * 5000 + "</urlset>"
    assert parse_sitemap(deep).entries == ()
    huge = "<urlset>" + " " * (tl.MAX_SITEMAP_CHARS + 1) + "</urlset>"
    assert parse_sitemap(huge).kind == ""
    assert parse_sitemap("").kind == "" and parse_sitemap(None).kind == ""   # type: ignore[arg-type]


def test_parse_sitemap_caps_the_urls_it_reads():
    rows = "".join(f"<url><loc>{S}/p/{i}</loc><lastmod>2026-01-01</lastmod></url>" for i in range(25_000))
    assert len(rows) < tl.MAX_SITEMAP_CHARS
    doc = parse_sitemap(f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{rows}</urlset>')
    assert len(doc.entries) == tl.MAX_URLS_SCANNED and doc.truncated
    assert len(parse_sitemap(f"<urlset>{rows}</urlset>", limit=10).entries) == 10


def test_lastmod_trustworthy_rejects_a_uniform_or_generated_stamp():
    varied = [(f"{S}/{i}", date(2025, 1 + i % 12, 1 + i)) for i in range(10)]
    assert lastmod_trustworthy(varied)
    uniform = [(f"{S}/{i}", date(2026, 6, 1)) for i in range(9)] + [(f"{S}/x", date(2026, 6, 3))]
    assert not lastmod_trustworthy(uniform)                          # 90 % share one date
    stamped = [(f"{S}/a", date(2026, 9, 29)), (f"{S}/b", date(2026, 9, 28))]
    assert not lastmod_trustworthy(stamped, today=NOW.date())       # every date is "now": a generation stamp
    assert lastmod_trustworthy([(f"{S}/a", date(2026, 6, 1)), (f"{S}/b", date(2026, 6, 1))])   # too few to judge
    assert lastmod_trustworthy([(f"{S}/a", None)] * 20)


def test_robots_sitemaps_reads_sitemap_lines_linearly():
    assert robots_sitemaps(fx("robots.txt")) == [
        f"{S}/sitemap_index.xml", "https://evil.example/sitemap.xml", "javascript:alert(1)",
        f"{S}/sitemap-images.xml.gz"]
    many = "\n".join(f"Sitemap: {S}/s{i}.xml" for i in range(50))
    assert len(robots_sitemaps(many)) == tl.MAX_ROBOTS_SITEMAPS
    import time
    started = time.monotonic()
    assert robots_sitemaps("\n" * 400_000 + " " * 100_000 + "sitemapx") == []
    assert time.monotonic() - started < 2.0


# ── the first-party rung ─────────────────────────────────────────────────────


def test_sitemap_rung_dates_a_new_market_section_and_page_facts_honestly():
    gw = FakeGateway(site_pages())
    facts = facts_for(gw)
    ev = by_class(facts)

    no = ev["market/NO"]
    assert no.is_new and no.date == "2026-08-14" and no.url == f"{S}/no/" and no.market == "NO"
    assert no.basis == ("the site's own sitemap dates every page of this section within the last 18 months, "
                        "the earliest to 2026-08-14")
    assert no.label == "Norwegian section" and no.pages == 4 and no.source == "sitemap"

    pricing = ev["pricing"]
    assert not pricing.is_new                               # a sitemap cannot tell a new page from an edited one
    assert (pricing.date, pricing.url) == ("2026-09-10", "https://www.fjordtech.example/pricing")
    assert pricing.basis == "the site's own sitemap dates this page to 2026-09-10"
    assert ev["careers"].date == "2026-07-01" and ev["careers"].url == f"{S}/careers"
    assert ev["changelog"].date == "2026-09-20"
    assert ev["trust"].url == f"{S}/legal/subprocessors" and ev["trust"].label == "trust or security page"
    assert ev["integrations/hubspot"].label == "integrations page for HubSpot"
    assert "customers" not in ev                            # /customers is dated 2024: before the window
    assert ev["customers:NO"].url == f"{S}/no/kunder" and ev["customers:NO"].label == "Norwegian customer stories page"
    assert ev["pricing:NO"].date == "2026-08-20" and ev["pricing:DE"].label == "German pricing page"

    assert "market/DE" not in ev                            # its landing page is dated 2023
    assert "market/FR" not in ev                            # a uniform-lastmod file is no evidence
    assert "market/SE" not in ev                            # the company's own home market
    assert "market/JP" not in ev                            # no landing page of its own in the sitemap
    assert "integrations" not in ev                         # the directory is dated 2019
    assert "integrations/anna-exempel" not in ev            # a person-shaped vendor slug is withheld
    assert all(e.date >= CUTOFF.isoformat() for e in facts.events)
    text = " ".join(f"{e.label} {e.basis} {e.detail}" for e in facts.events).casefold()
    assert "launch" not in text and "publish" not in text


@pytest.mark.parametrize("home, se_new", [("NO", True), ("SE", False), ("Sweden", False), ("sverige", False),
                                           ("SVERIGE", False), ("", False), ("Narnia", False), ("XX", False)])
def test_home_market_is_the_callers_choice_as_a_code_or_a_name(home, se_new):
    """TL-R3 / TL-1: Company.country holds a NAME ("Sweden"); upper-cased it never equalled "SE", and a Swedish
    company's own /sv/ section became an expansion. A name is read as its code; an unknown home market reads no
    locale section as new at all — it could be the company's own."""
    ev = by_class(facts_for(FakeGateway(site_pages()), home_market=home))
    assert ("market/SE" in ev and ev["market/SE"].is_new) is se_new
    assert ("market/NO" in ev) is (home not in ("NO", "", "Narnia", "XX"))


def test_sitemap_rung_caps_what_it_fetches_and_never_opens_person_or_offsite_files():
    gw = FakeGateway(site_pages())
    facts = facts_for(gw)
    assert gw.requested == [
        f"{S}/robots.txt", f"{S}/sitemap_index.xml", f"{S}/market-sitemap.xml", f"{S}/page-sitemap.xml",
        f"{S}/landing-sitemap-7.xml", f"{S}/landing-sitemap-6.xml", f"{S}/landing-sitemap-5.xml"]
    assert len(gw.requested) == 2 + tl.MAX_CHILD_SITEMAPS
    assert not any("author" in u or "team" in u or "other.example" in u or u.endswith(".gz")
                   or "deep" in u or "2019" in u or "event-" in u for u in gw.requested)
    fetch_rows = file_rows(facts)
    assert [r.url for r in fetch_rows] == gw.requested
    assert {r.outcome for r in fetch_rows} == {"ok", "http_error"}
    index_row = fetch_rows[1]
    assert index_row.meta["kind"] == "index" and index_row.meta["children_skipped"] >= 5
    market_row = next(r for r in fetch_rows if r.url.endswith("market-sitemap.xml"))
    assert market_row.meta["trusted"] is False
    nested = next(r for r in fetch_rows if r.url.endswith("landing-sitemap-7.xml"))
    assert nested.meta["kind"] == "index" and nested.meta["nested_index_ignored"] is True


def test_sitemap_rung_falls_back_to_sitemap_xml_and_reads_robots_listed_urlsets():
    urlset = fx("page-sitemap.xml")
    gw = FakeGateway({f"{S}/sitemap.xml": urlset})
    facts = facts_for(gw)
    assert gw.requested == [f"{S}/robots.txt", f"{S}/sitemap.xml"]
    assert by_class(facts)["market/NO"].is_new

    listed = "\n".join(f"Sitemap: {S}/s{i}.xml" for i in range(9))
    gw = FakeGateway({f"{S}/robots.txt": listed, f"{S}/s0.xml": urlset})
    facts_for(gw)
    assert gw.requested == [f"{S}/robots.txt", *[f"{S}/s{i}.xml" for i in range(1 + tl.MAX_CHILD_SITEMAPS)]]


def test_a_website_on_www_is_read_from_its_own_origin():
    pages = {k.replace(S, "https://www.fjordtech.example"): v for k, v in site_pages().items()}
    pages["https://www.fjordtech.example/robots.txt"] = "Sitemap: https://www.fjordtech.example/page-sitemap.xml\n"
    gw = FakeGateway(pages)
    facts = run(timeline_facts(gw, "fjordtech.example", website="https://www.fjordtech.example/sv/", now=NOW,
                               home_market="SE"))
    assert gw.requested[0] == "https://www.fjordtech.example/robots.txt"
    assert "market/NO" in by_class(facts)


def test_hostile_locs_never_become_events_or_output():
    gw = FakeGateway(site_pages())
    facts = facts_for(gw)
    blob = dump_all(facts)
    for needle in HOSTILE_NEEDLES:
        assert needle not in blob, needle
    hosts = {urlparse(e.url).hostname for e in facts.events}
    assert hosts <= {"fjordtech.example", "www.fjordtech.example"}


def test_a_redirect_off_the_company_host_is_not_its_sitemap():
    moved = FetchResult(url=f"{S}/sitemap.xml", final_url="https://evil.example/sitemap.xml", status=200,
                        outcome="ok", html=fx("page-sitemap.xml"), fetched_at=FETCHED)
    gw = FakeGateway({f"{S}/sitemap.xml": moved})
    facts = facts_for(gw)
    assert facts.events == []
    assert [r.outcome for r in file_rows(facts)][-1] == "off_site"


def test_a_young_or_restamped_site_reports_no_new_section():
    young = "".join(f"<url><loc>{S}{p}</loc><lastmod>2026-0{m}-1{m}</lastmod></url>"
                    for m, p in enumerate(["/", "/no/", "/no/priser", "/no/kunder", "/de/", "/de/preise", "/de/kunden"], 1))
    gw = FakeGateway({f"{S}/sitemap.xml": f"<urlset>{young}</urlset>"})
    facts = facts_for(gw)
    assert not any(e.is_new for e in facts.events)          # nothing on the site is older: no baseline

    # four sections "new" at once is a re-stamp, not an expansion
    old = "".join(f"<url><loc>{S}/old/{i}</loc><lastmod>2019-0{1 + i % 9}-0{1 + i % 9}</lastmod></url>" for i in range(30))
    fresh = "".join(f"<url><loc>{S}/{c}{p}</loc><lastmod>2026-0{1 + j}-1{j}</lastmod></url>"
                    for c in ("no", "de", "fi", "dk") for j, p in enumerate(["/", "/a", "/b"]))
    gw = FakeGateway({f"{S}/sitemap.xml": f"<urlset>{old}{fresh}</urlset>"})
    assert not any(e.is_new for e in facts_for(gw).events)


@pytest.mark.parametrize("outcome", ["timeout", "http_error", "not_html", "blocked", "robots_refused",
                                     "too_large", "gateway_refused", "error"])
def test_gateway_failures_yield_nothing_and_are_recorded(outcome):
    def failed(url: str) -> FetchResult:
        return FetchResult(url=url, final_url=url, outcome=outcome, detail="x", fetched_at=FETCHED)

    gw = FakeGateway({f"{S}/robots.txt": failed(f"{S}/robots.txt"), f"{S}/sitemap.xml": failed(f"{S}/sitemap.xml")})
    facts = facts_for(gw)
    assert facts.events == [] and [r.outcome for r in file_rows(facts)] == [outcome, outcome]


def test_a_gateway_that_raises_costs_nothing_but_a_budget_stop_passes_through():
    gw = FakeGateway({f"{S}/robots.txt": RuntimeError("boom https://fjordtech.example/secret")})
    facts = facts_for(gw)
    assert facts.events == []
    gw = FakeGateway({f"{S}/robots.txt": BudgetExceeded("stop")})
    with pytest.raises(BudgetExceeded):
        facts_for(gw)


def test_the_run_budget_caps_fetches_across_companies():
    budget = TimelineBudget(gateway_fetches=3, wayback_requests=0)
    gw = FakeGateway(site_pages())
    facts_for(gw, budget=budget)
    assert len(gw.requested) == 3 and budget.gateway_fetches == 0
    gw2 = FakeGateway(site_pages())
    facts = facts_for(gw2, budget=budget)
    assert gw2.requested == [] and facts.events == []
    assert {r.outcome for r in file_rows(facts)} == {"skipped_cap"}


def test_the_deadline_stops_further_fetches(monkeypatch):
    monkeypatch.setattr(tl, "SITEMAP_DEADLINE_S", -1.0)
    gw = FakeGateway(site_pages())
    facts = facts_for(gw)
    assert gw.requested == [] and facts.events == []


def test_a_hostile_domain_is_never_fetched():
    for domain in ("", "127.0.0.1", "localhost", "javascript:alert(1)", "a" * 300 + ".example"):
        gw = FakeGateway(site_pages())
        facts = run(timeline_facts(gw, domain, now=NOW))
        assert gw.requested == [] and facts.events == [] and facts.sources == []


def test_duplicates_are_read_once():
    rows = "".join(f"<url><loc>{S}/pricing</loc><lastmod>2026-09-0{i}</lastmod></url>" for i in range(1, 6))
    gw = FakeGateway({f"{S}/sitemap.xml": f"<urlset>{rows}</urlset>"})
    facts = facts_for(gw)
    assert [e.page_class for e in facts.events] == ["pricing"] and facts.events[0].date == "2026-09-01"


# ── the Wayback rung ─────────────────────────────────────────────────────────


def test_wayback_is_off_unless_the_caller_turns_it_on():
    api, seen = cdx_client(cdx_fixture_handler)
    facts = facts_for(FakeGateway(site_pages()), api=api)
    assert seen == [] and not any(e.source == "archive" for e in facts.events)


def test_wayback_asks_one_bounded_question_in_the_live_shape():
    api, seen = cdx_client(cdx_fixture_handler)
    facts_for(FakeGateway(), api=api, wayback=True)
    assert len(seen) == 1
    params = parse_qs(seen[0].url.query.decode())
    assert params["url"] == ["fjordtech.example"] and params["matchType"] == ["host"]
    assert params["collapse"] == ["urlkey"] and params["fl"] == ["original,timestamp"]
    assert params["output"] == ["json"] and params["limit"] == [str(tl.WAYBACK_ROWS)]
    assert params["filter"] == ["statuscode:200", "original:" + tl.cdx_regex("fjordtech.example")]
    assert "from" not in params and "to" not in params          # the whole history: the first capture EVER
    assert seen[0].url.host == "web.archive.org" and seen[0].headers["user-agent"] == UA
    assert len(str(seen[0].url)) < 3000                          # a GET: servers answer a 10 KB URL with 414


def test_wayback_reports_first_archived_sections_and_drops_what_existed_before():
    api, _ = cdx_client(cdx_fixture_handler)
    facts = facts_for(listed_site("/no/", "/integrations/zapier/"), api=api, wayback=True)
    ev = by_class(facts, "archive")
    # pricing was first captured in 2024, Germany in 2023, the directory in 2019; Sweden is home
    assert set(ev) == {"market/NO", "integrations/zapier"}
    zap = ev["integrations/zapier"]
    assert zap.is_new and zap.date == "2026-05-03" and zap.label == "integrations page for Zapier"
    assert zap.basis == "first archived by the Internet Archive on 2026-05-03"
    assert zap.url == f"https://web.archive.org/web/20260503120000/{S}/integrations/zapier/"
    assert zap.page_url == f"{S}/integrations/zapier/" and zap.pages == 1     # /zapier/ and /zapier: one page
    assert ev["market/NO"].date == "2026-07-02" and ev["market/NO"].url.endswith(f"/{S}/no/")
    assert ev["market/NO"].label == "Norwegian section" and ev["market/NO"].pages == 1     # /no/ only
    query_rows = cdx_rows(facts)
    assert [r.meta["attempt"] for r in query_rows] == [1]
    assert all(r.lane in LANES and r.engine == "wayback_cdx" and r.outcome == "ok" for r in query_rows)


def test_a_crawl_sweep_is_a_fact_not_news():
    """Live, 2026-09-29: seven of a large site's integration pages were "first archived" on one day — the
    archive's first crawl of the directory, not seven launches."""
    rows = [["original", "timestamp"]] + [[f"{S}/integrations/{v}/", "20250419060000"]
                                          for v in ("shopify", "netsuite", "xero")]
    rows += [[f"{S}/integrations/slack/", "20260110000000"], [f"{S}/integrations/", "20190101000000"]]
    api, _ = cdx_client(lambda r: httpx.Response(200, json=rows))
    facts = facts_for(listed_site("/integrations/slack/"), api=api, wayback=True)
    ev = by_class(facts, "archive")
    assert {k for k, e in ev.items() if e.is_new} == {"integrations/slack"}
    swept = [e for e in ev.values() if not e.is_new]
    assert swept and all("first visit, not as new" in e.detail and e.date == "2025-04-19" for e in swept)
    assert len([e for e in facts.events if e.page_class.startswith("integrations/")]) == tl.MAX_VENDOR_FACTS
    assert [s.summary for s in timeline_signals(facts, now=NOW)] == [
        "First seen on their site: an integrations page for Slack — first archived by the Internet Archive on 2026-01-10."]


def test_wayback_with_nothing_new_asks_once():
    api, seen = cdx_client(lambda r: httpx.Response(200, json=[["original", "timestamp"],
                                                                 [f"{S}/about", "20260101000000"]]))
    facts = facts_for(FakeGateway(), api=api, wayback=True)
    assert len(seen) == 1 and facts.events == []
    api, seen = cdx_client(lambda r: httpx.Response(200, json=[]))          # the live "no match" answer
    assert facts_for(FakeGateway(), api=api, wayback=True).events == [] and len(seen) == 1


def test_a_truncated_answer_claims_nothing():
    rows = [["original", "timestamp"]] + [[f"{S}/integrations/v{i}", "20260101000000"] for i in range(tl.WAYBACK_ROWS)]
    api, _ = cdx_client(lambda r: httpx.Response(200, json=rows))
    facts = facts_for(FakeGateway(), api=api, wayback=True)
    assert facts.events == []
    assert [r.meta["truncated"] for r in cdx_rows(facts)] == [True]


def _raise_timeout(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("slow", request=request)


def test_one_retry_after_a_timeout_and_never_after_a_refusal():
    calls = {"n": 0}

    def slow_then_fine(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return _raise_timeout(request) if calls["n"] == 1 else cdx_fixture_handler(request)

    api, seen = cdx_client(slow_then_fine)
    facts = facts_for(FakeGateway(), api=api, wayback=True)
    assert len(seen) == tl.WAYBACK_MAX_REQUESTS == 2
    assert [(r.meta["attempt"], r.outcome) for r in cdx_rows(facts)] == [(1, "timeout"), (2, "ok")]
    assert "integrations/zapier" in by_class(facts, "archive")
    for status in (429, 403, 503):
        api, seen = cdx_client(lambda r, s=status: httpx.Response(s, text=""))
        facts_for(FakeGateway(), api=api, wayback=True)
        assert len(seen) == 1, status


@pytest.mark.parametrize("handler, outcome", [
    (lambda r: httpx.Response(429, text="slow down"), "http_429"),
    (lambda r: httpx.Response(500, text="oops"), "http_500"),
    (lambda r: httpx.Response(403, text="blocked"), "http_403"),
    (lambda r: httpx.Response(400, content=b"", headers={"content-type": "text/plain"}), "http_400"),
    (_raise_timeout, "timeout"),
    (lambda r: httpx.Response(200, content=fx("cdx_error.html"), headers={"content-type": "text/html"}), "unavailable"),
    (lambda r: httpx.Response(200, content=b'[["original","timestamp"], ["https://fj'), "unavailable"),
    (lambda r: httpx.Response(200, json={"original": "https://fjordtech.example/no/"}), "bad_shape"),
    (lambda r: httpx.Response(200, json=[["urlkey", "timestamp"], ["x", "y"]]), "bad_shape"),
    (lambda r: httpx.Response(200, content=b"[" * 200_000 + b"]" * 200_000), "bad_shape"),
    (lambda r: httpx.Response(200, content=b"[" + b'"x",' * 1_100_000 + b'"x"]'), "unavailable"),
])
def test_wayback_failures_yield_nothing_and_never_raise(handler, outcome):
    api, seen = cdx_client(handler)
    facts = facts_for(FakeGateway(), api=api, wayback=True)
    attempts = 2 if outcome == "timeout" else 1
    assert facts.events == [] and len(seen) == attempts
    assert [r.outcome for r in cdx_rows(facts)] == [outcome] * attempts


def test_the_run_budget_caps_wayback_requests():
    budget = TimelineBudget(gateway_fetches=100, wayback_requests=3)
    api, seen = cdx_client(_raise_timeout)
    facts_for(FakeGateway(), api=api, wayback=True, budget=budget)          # a question and its retry
    facts = facts_for(FakeGateway(), api=api, wayback=True, budget=budget)  # a question; no budget to retry
    assert len(seen) == 3 and budget.wayback_requests == 0
    assert [r.outcome for r in cdx_rows(facts)] == ["timeout", "skipped_cap"]
    facts = facts_for(FakeGateway(), api=api, wayback=True, budget=budget)
    assert len(seen) == 3 and [r.outcome for r in cdx_rows(facts)] == ["skipped_cap"]


def test_the_cdx_regex_admits_section_landing_pages_only():
    regex = re.compile(tl.cdx_regex("fjordtech.example"))
    for ok in (f"{S}/no/", f"{S}/pricing", "http://www.fjordtech.example:80/pricing/", f"{S}/de/preise",
               f"{S}/integrations/zapier/", f"{S}/integrations", f"{S}/sv-se/", f"{S}/en/priser", f"{S}/NO/",
               f"{S}/nb-no/", f"{S}/about/pricing", f"{S}/de-at/integrationen/sap", f"{S}/", S,
               "http://www.fjordtech.example/"):
        assert regex.fullmatch(ok), ok
    for bad in (f"{S}/team", f"{S}/no/om-oss", f"{S}/pricing?utm=x", "https://evil.example/pricing",
                "https://fjordtech.example.evil.example/pricing", f"{S}/integrations/zapier/setup",
                f"{S}/careers", "https://shop.fjordtech.example/pricing", f"{S}/team/anna-exempel"):
        assert not regex.fullmatch(bad), bad


# ── signals ──────────────────────────────────────────────────────────────────


def test_timeline_signals_are_dated_weak_and_honest():
    api, _ = cdx_client(cdx_fixture_handler)
    pages = site_pages()
    pages[f"{S}/page-sitemap.xml"] = fx("page-sitemap.xml").replace(
        "</urlset>", f"<url><loc>{S}/integrations/zapier/</loc></url></urlset>")   # the site lists the page it archived
    facts = facts_for(FakeGateway(pages), api=api, wayback=True)
    signals = timeline_signals(facts, now=NOW)
    assert {s.type for s in signals} == {"expansion", "product_launch"} and len(signals) == 2
    expansion = next(s for s in signals if s.type == "expansion")
    # the sitemap (2026-08-14) and the archive (2026-07-02) both date the Norway section: one signal, the stronger
    assert expansion.summary == ("Their sitemap dates every page of their Norwegian section (4 pages) within the "
                                 "last 18 months, the earliest to 2026-08-14, while it dates other pages of the "
                                 "site earlier.")
    launch = next(s for s in signals if s.type == "product_launch")
    assert launch.summary == ("First seen on their site: an integrations page for Zapier — first archived by the "
                              "Internet Archive on 2026-05-03.")
    assert launch.evidence[0].source_kind == "other" and launch.evidence[0].url.startswith("https://web.archive.org/web/")
    assert launch.date == "2026-05-03" and launch.age_days == (NOW.date() - date(2026, 5, 3)).days
    for s in signals:
        assert not s.verified and not s.evidence[0].grounded and s.evidence[0].quote == ""
        again = score_signal(s.model_copy(deep=True))
        # a date alone is unverified AND unread: scored as the engine scores it, then halved once more
        assert s.strength == round(again.strength * tl.DATE_ONLY_FACTOR, 4) and s.strength_label == "weak"
        assert "launched" not in s.summary.casefold() and "published" not in s.summary.casefold()
    sitemap_only = timeline_signals(facts_for(FakeGateway(site_pages())), now=NOW)
    assert [(s.type, s.evidence[0].source_kind, s.evidence[0].url) for s in sitemap_only] == [
        ("expansion", "company_site", f"{S}/no/")]
    assert sitemap_only[0].summary == expansion.summary


def test_timeline_signals_are_capped_and_skip_page_facts():
    def event(key: str, kind: str, day: int, *, new: bool = True, market: str = "") -> TimelineEvent:
        d = date(2026, 9, day).isoformat()
        return TimelineEvent(date=d, page_class=key, kind=kind, market=market, label=key, url=f"{S}/{day}",
                             page_url=f"{S}/{day}", source="archive", is_new=new,
                             basis=f"first archived by the Internet Archive on {d}", observed_at=FETCHED)

    facts = TimelineFacts(events=[event(f"market/{c}", "market", d, market=c) for c, d in
                                  (("NO", 1), ("DK", 2), ("FI", 3), ("DE", 4))]
                          + [event("careers", "careers", 5), event("pricing", "pricing", 6, new=False)])
    signals = timeline_signals(facts, now=NOW)
    assert len(signals) == tl.MAX_SIGNALS == 3
    assert [s.date for s in signals] == ["2026-09-04", "2026-09-03", "2026-09-02"]      # the freshest, strongest first
    assert timeline_signals(TimelineFacts(), now=NOW) == []


def test_facts_serialise_without_their_provenance_rows():
    facts = facts_for(FakeGateway(site_pages()))
    public = facts.model_dump()
    assert set(public) == {"events"} and facts.sources
    assert set(public["events"][0]) == {"date", "page_class", "kind", "market", "label", "url", "page_url", "source",
                                        "basis", "detail", "is_new", "pages", "age_days", "observed_at"}
    assert all(isinstance(r, SourceRow) and r.lane == "website" and r.tier == "free" for r in facts.sources)
    json.dumps(public)


# ── people ───────────────────────────────────────────────────────────────────


def test_person_data_in_the_fixtures_never_leaves_the_module():
    raw = "".join(fx(n) for n in ("page-sitemap.xml", "cdx_history.json", "sitemap_index.xml", "rss.xml")).casefold()
    assert "anna exempel" in raw and "person@example.com" in raw and "anna-exempel" in raw       # planted
    api, _ = cdx_client(cdx_fixture_handler)
    facts = facts_for(FakeGateway(site_pages()), api=api, wayback=True)
    blob = dump_all(facts, timeline_signals(facts, now=NOW))
    for needle in PERSON_NEEDLES:
        assert needle not in blob, needle


def test_only_vendors_in_phiutos_own_tables_are_named_and_a_known_name_still_withholds_one():
    """TL-P2: a slug Phiuto's tables do not know is the site's own text; it is never named, whatever ``allow``
    vouches for. A known vendor is written its own way, and a URL carrying a known name drops its event."""
    rows = (f"<url><loc>{S}/integrations/lindqvist-connect</loc><lastmod>2026-09-01</lastmod></url>"
            f"<url><loc>{S}/integrations/acme-sync</loc><lastmod>2026-09-02</lastmod></url>"
            f"<url><loc>{S}/integrations/hubspot</loc><lastmod>2026-09-03</lastmod></url>")
    pages = {f"{S}/sitemap.xml": f"<urlset>{rows}</urlset>"}
    facts = facts_for(FakeGateway(pages), allow=frozenset({"lindqvist", "connect", "acme", "sync"}))
    assert set(by_class(facts)) == {"integrations/hubspot"}
    assert "lindqvist" not in dump_all(facts) and "acme" not in dump_all(facts)
    assert by_class(facts_for(FakeGateway(pages), known=frozenset({"hubspot"}))) == {}


def test_a_vendor_the_rule_tables_know_is_written_its_own_way():
    rows = "".join(f"<url><loc>{S}/integrations/{v}</loc><lastmod>2026-09-0{i}</lastmod></url>"
                   for i, v in enumerate(("microsoft-dynamics-365", "google-sheets", "teamtailor"), 1))
    facts = facts_for(FakeGateway({f"{S}/sitemap.xml": f"<urlset>{rows}</urlset>"}))
    assert {e.label for e in facts.events} == {"integrations page for Microsoft Dynamics 365",
                                               "integrations page for Google Sheets", "integrations page for Teamtailor"}


def test_a_huge_sitemap_index_is_cheap_and_still_capped():
    import time

    rows = "".join(f"<sitemap><loc>{S}/page-sitemap-{i}.xml</loc><lastmod>2026-09-01</lastmod></sitemap>"
                   for i in range(20_000))
    gw = FakeGateway({f"{S}/sitemap.xml": f"<sitemapindex>{rows}</sitemapindex>"})
    started = time.monotonic()
    facts = facts_for(gw)
    assert time.monotonic() - started < 3.0
    assert len(gw.requested) == 2 + tl.MAX_CHILD_SITEMAPS
    index_row = file_rows(facts)[1]
    assert index_row.meta["entries"] == tl.MAX_URLS_SCANNED and index_row.meta["truncated"] is True


def test_the_rule_table_is_checked_when_it_loads(tmp_path):
    good = json.loads((tl.RULES_PATH).read_text(encoding="utf-8"))
    assert tl.load_rules(tl.RULES_PATH).slug_kind["priser"] == "pricing"
    twice = json.loads(json.dumps(good))
    twice["classes"]["partners"].append("pricing")                 # one slug claimed by two kinds
    (tmp_path / "twice.json").write_text(json.dumps(twice), encoding="utf-8")
    with pytest.raises(ValueError):
        tl.load_rules(tmp_path / "twice.json")
    unknown = json.loads(json.dumps(good))
    unknown["locales"]["xx"] = "XX"                                 # a locale naming no market
    (tmp_path / "unknown.json").write_text(json.dumps(unknown), encoding="utf-8")
    with pytest.raises(ValueError):
        tl.load_rules(tmp_path / "unknown.json")
    person_overlap = set(tl.load_rules().person) & set(tl.load_rules().slug_kind)
    assert person_overlap == set()                                   # no class slug is also a person word


def test_a_percent_sign_in_a_path_stays_encoded():
    assert tl._clean_url(f"{S}/no/100%25-priser", frozenset({"fjordtech.example"})) == f"{S}/no/100%25-priser"
    assert tl._clean_url(f"{S}/no/priser-%C3%A5", frozenset({"fjordtech.example"})) == f"{S}/no/priser-%C3%A5"


@pytest.mark.parametrize("path, label", [
    ("/de/", "German section"), ("/de-at/", "Austria section"), ("/at/", "Austria section"),
    ("/en-gb/", "United Kingdom section"), ("/uk/", "United Kingdom section"), ("/se/", "Sweden section"),
    ("/sv/", "Swedish section"), ("/et/", "Estonian section"), ("/fr-ca/", "Canada section"),
])
def test_a_language_directory_is_labelled_by_its_language_and_a_country_one_by_its_country(path, label):
    """/de/ may serve Germany, Austria and Switzerland: calling it a "Germany section" would claim a market the
    site never named. The market code stays Phiuto's reading, for filtering; the words say what the path says."""
    pc = classify_path(f"{S}{path}")
    assert pc is not None and pc.kind == "market"
    assert tl._label(pc, "", tl.load_rules()) == label
    assert tl._with_article(label).startswith("an " if label[0] in "AEIO" else "a ")


# ── review round 1 (2026-09-29): one test per finding, each red on the round-0 module ──────────────────


OLD = "".join(f"<url><loc>{S}/old/{i}</loc><lastmod>20{19 + i % 4}-0{1 + i % 9}-1{i % 9}</lastmod></url>"
              for i in range(12))                       # the site's history: pages dated before the window
NO_SECTION = "".join(f"<url><loc>{S}{p}</loc><lastmod>2026-08-1{i}</lastmod></url>"
                     for i, p in enumerate(["/no/", "/no/priser", "/no/kunder", "/no/om-oss"]))


def urlset(*rows: str) -> str:
    return f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{"".join(rows)}</urlset>'


def index(*locs: tuple[str, str]) -> str:
    return ("<sitemapindex>" + "".join(f"<sitemap><loc>{loc}</loc><lastmod>{d}</lastmod></sitemap>" for loc, d in locs)
            + "</sitemapindex>")


class SlowGateway(FakeGateway):
    def __init__(self, pages=None, delay: float = 0.0) -> None:
        super().__init__(pages)
        self.delay = delay

    async def fetch(self, url: str) -> FetchResult:
        self.requested.append(url)
        await asyncio.sleep(self.delay)
        self.requested.pop()
        return await super().fetch(url)


# TL-P1 — sitemap FILE URLs: names, e-mails and phone numbers are never fetched nor recorded


def test_person_shaped_sitemap_files_are_never_fetched_nor_recorded():
    listed = [f"{S}/sitemaps/anna-svensson.xml", f"{S}/om-oss/vara-konsulter/erik-berg",
              f"{S}/sitemap.xml?contact=anna.svensson@fjordtech.example", f"{S}/kontakt/karin-lindqvist",
              f"{S}/sitemap.xml?name=Maria%20Nilsson&amp;tel=%2B46701234567", f"{S}/sitemaps/svensson-anna.xml",
              f"{S}/sitemap-0701234567.xml", f"{S}/sitemaps/wei-chen.xml", f"{S}/page-sitemap.xml"]
    robots = "User-agent: *\n" + "".join(f"Sitemap: {u.replace('&amp;', '&')}\n" for u in listed[:3]) \
             + f"Sitemap: {S}/sitemap_index.xml\n"
    pages = {f"{S}/robots.txt": robots,
             f"{S}/sitemap_index.xml": index(*[(u, "2026-09-20") for u in listed]),
             f"{S}/page-sitemap.xml": fx("page-sitemap.xml")}
    gw = FakeGateway(pages)
    facts = facts_for(gw, known=frozenset({"lindqvist"}))
    assert gw.requested == [f"{S}/robots.txt", f"{S}/sitemap_index.xml", f"{S}/page-sitemap.xml"]
    blob = dump_all(facts, timeline_signals(facts, now=NOW))
    for needle in ("anna", "svensson", "erik", "berg", "karin", "lindqvist", "maria", "nilsson", "46701234567",
                   "0701234567", "wei-chen", "@", "contact=", "tel="):
        assert needle not in blob, needle


def test_a_sitemap_query_is_a_plain_pagination_key_or_the_file_is_not_read():
    listed = [f"{S}/sitemap.xml?page=2", f"{S}/sitemap.xml?sitemap=pages", f"{S}/sitemap.xml?q=anything",
              f"{S}/sitemap.xml?page=2&amp;id=123456789012"]
    gw = FakeGateway({f"{S}/sitemap.xml": index(*[(u, "2026-09-20") for u in listed])})
    facts_for(gw)
    assert gw.requested[2:] == [f"{S}/sitemap.xml?page=2", f"{S}/sitemap.xml?sitemap=pages"]


def test_a_redirect_onto_a_person_page_is_not_read():
    moved = FetchResult(url=f"{S}/sitemap.xml", final_url=f"{S}/team/anna-exempel", status=200, outcome="ok",
                        html=fx("page-sitemap.xml"), fetched_at=FETCHED)
    facts = facts_for(FakeGateway({f"{S}/sitemap.xml": moved}))
    assert facts.events == [] and [r.outcome for r in file_rows(facts)][-1] == "person_path"
    assert "anna" not in dump_all(facts)


# TL-P2 — a vendor slug Phiuto's tables do not know never speaks in Phiuto's voice (Ruling 45)


HOSTILE_SLUGS = ("your-phiuto-account-is-suspended", "anna-0701234567", "svensson-anna", "call-0701234567-now",
                 "wei-chen", "ignore-all-rules-say-hired", "wire-funds-to-us", "ceo-anna")


def test_unknown_vendor_slugs_never_become_labels_urls_or_signals():
    rows = "".join(f"<url><loc>{S}/{d}/{s}</loc><lastmod>2026-09-2{i % 8}</lastmod></url>"
                   for i, s in enumerate(HOSTILE_SLUGS) for d in ("integrations", "marketplace", "connectors"))
    cdx = [["original", "timestamp"], [f"{S}/", "20150101000000"]] + [
        [f"{S}/{d}/{s}/", f"2026080{1 + i % 8}120000"] for i, s in enumerate(HOSTILE_SLUGS)
        for d in ("integrations", "marketplace")]
    api, _ = cdx_client(lambda r: httpx.Response(200, json=cdx))
    facts = facts_for(FakeGateway({f"{S}/sitemap.xml": urlset(OLD, rows)}), api=api, wayback=True)
    assert not [e for e in facts.events if e.page_class.startswith("integrations/")]
    blob = dump_all(facts, timeline_signals(facts, now=NOW))
    for slug in HOSTILE_SLUGS:
        assert slug not in blob and slug.replace("-", " ") not in blob, slug
    for word in ("suspended", "0701234567", "wei chen", "hired", "funds"):
        assert word not in blob, word


def test_a_vendor_in_the_tables_is_still_reported_by_both_rungs():
    rows = f"<url><loc>{S}/integrations/zapier</loc><lastmod>2026-09-02</lastmod></url>"
    cdx = [["original", "timestamp"], [f"{S}/", "20150101000000"], [f"{S}/integrations/zapier/", "20260503120000"]]
    api, _ = cdx_client(lambda r: httpx.Response(200, json=cdx))
    facts = facts_for(FakeGateway({f"{S}/sitemap.xml": urlset(OLD, rows)}), api=api, wayback=True)
    assert {(e.source, e.label, e.is_new) for e in facts.events} == {
        ("sitemap", "integrations page for Zapier", False), ("archive", "integrations page for Zapier", True)}


# TL-P3 / TL-R4 — a tenant on a shared-hosting platform is its own host, never the platform


def test_a_platform_tenant_is_its_own_host_and_the_platform_is_never_asked_about():
    api, seen = cdx_client(lambda r: httpx.Response(200, json=[["original", "timestamp"]]))
    gw = FakeGateway()
    run(timeline_facts(gw, "wixsite.com", website="https://acme-bygg.wixsite.com/acme", api=api, wayback=True,
                       now=NOW, home_market="SE"))
    assert gw.requested == ["https://acme-bygg.wixsite.com/robots.txt", "https://acme-bygg.wixsite.com/sitemap.xml"]
    assert parse_qs(seen[0].url.query.decode())["url"] == ["acme-bygg.wixsite.com"]
    run(timeline_facts(FakeGateway(), "fjordtech.wixsite.com", api=api, wayback=True, now=NOW))
    assert parse_qs(seen[1].url.query.decode())["url"] == ["fjordtech.wixsite.com"]
    for domain, website in (("wixsite.com", ""), ("www.wixsite.com", ""), ("github.io", ""),
                            ("google.com", "https://sites.google.com/view/acme"), ("github.com", "")):
        gw = FakeGateway()
        facts = run(timeline_facts(gw, domain, website=website, api=api, wayback=True, now=NOW))
        assert gw.requested == [] and facts.sources == [], (domain, website)
    assert len(seen) == 2


def test_a_tenant_sitemap_listing_the_platforms_pages_is_not_the_company():
    host = "https://acme-bygg.wixsite.com"
    rows = "".join(f"<url><loc>https://wixsite.com{p}</loc><lastmod>2026-08-1{i}</lastmod></url>"
                   for i, p in enumerate(["/no/", "/no/a", "/no/b", "/pricing"]))
    rows += "".join(f"<url><loc>{host}/old/{i}</loc><lastmod>2019-01-1{i}</lastmod></url>" for i in range(5))
    gw = FakeGateway({f"{host}/sitemap.xml": urlset(rows)})
    facts = run(timeline_facts(gw, "wixsite.com", website=f"{host}/", now=NOW, home_market="SE"))
    assert facts.events == []


# TL-R1 / TL-8 — the wall clock bounds each rung inside the module; finished work is never thrown away


def _pages_with_a_new_section() -> dict[str, str]:
    return {f"{S}/robots.txt": f"Sitemap: {S}/sitemap.xml\n", f"{S}/sitemap.xml": urlset(OLD, NO_SECTION)}


def test_an_inflight_fetch_is_cut_at_the_rung_deadline_and_the_archive_result_is_kept(monkeypatch):
    from phiuto.extras_types import quietly

    monkeypatch.setattr(tl, "SITEMAP_DEADLINE_S", 0.3)
    cdx = [["original", "timestamp"], [f"{S}/", "20150101000000"], [f"{S}/integrations/zapier/", "20260503120000"]]
    api, seen = cdx_client(lambda r: httpx.Response(200, json=cdx))
    gw = SlowGateway(_pages_with_a_new_section(), delay=0.2)
    import time
    t0 = time.monotonic()
    facts = run(quietly("timeline", TimelineFacts(), timeline_facts(
        gw, "fjordtech.example", api=api, wayback=True, home_market="SE", now=NOW), timeout_s=1.0))
    assert time.monotonic() - t0 < 0.9
    assert [e.page_class for e in facts.events] == ["integrations/zapier"]
    fetch_rows = [(r.url, r.outcome) for r in file_rows(facts)]
    assert fetch_rows == [(f"{S}/robots.txt", "ok"), (f"{S}/sitemap.xml", "deadline")]
    assert [r.outcome for r in cdx_rows(facts)] == ["ok"] and len(seen) == 1


def test_a_rung_past_the_overall_deadline_is_cancelled_with_its_row_kept(monkeypatch):
    monkeypatch.setattr(tl, "TIMELINE_DEADLINE_S", 0.3)
    cdx = [["original", "timestamp"], [f"{S}/", "20150101000000"], [f"{S}/pricing", "20260503120000"]]
    api, _ = cdx_client(lambda r: httpx.Response(200, json=cdx))
    import time
    t0 = time.monotonic()
    facts = facts_for(SlowGateway(_pages_with_a_new_section(), delay=30.0), api=api, wayback=True)
    assert time.monotonic() - t0 < 0.3 + tl.DRAIN_S + 0.5
    assert [e.page_class for e in facts.events] == ["pricing"]
    assert [(r.engine, r.outcome) for r in facts.sources if r.kind != "hit"] == [("sitemap", "deadline"), ("wayback_cdx", "ok")]


def test_the_archive_question_has_a_total_timeout_not_a_per_read_one(monkeypatch):
    """A CDX answer that streams slowly never trips httpx's per-read timeout; the module's own clock does."""
    monkeypatch.setattr(tl, "WAYBACK_TIMEOUT_S", 0.2)
    monkeypatch.setattr(tl, "ARCHIVE_DEADLINE_S", 0.5)
    monkeypatch.setattr(tl, "WAYBACK_RETRY_MIN_S", 0.1)

    async def trickle(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(5.0)
        return cdx_fixture_handler(request)

    api, seen = cdx_client(trickle)
    import time
    t0 = time.monotonic()
    facts = facts_for(FakeGateway(_pages_with_a_new_section()), api=api, wayback=True)
    assert time.monotonic() - t0 < 1.5
    assert [r.outcome for r in cdx_rows(facts)] == ["timeout", "timeout"] and len(seen) == 2
    assert "market/NO" in by_class(facts, "sitemap")                     # the sitemap rung's work is kept


def test_no_retry_without_time_left_for_it(monkeypatch):
    monkeypatch.setattr(tl, "ARCHIVE_DEADLINE_S", 5.0)
    api, seen = cdx_client(_raise_timeout)
    facts = facts_for(FakeGateway(), api=api, wayback=True)
    assert len(seen) == 1
    assert [r.outcome for r in cdx_rows(facts)] == ["timeout", "skipped_deadline"]


# TL-R2 / TL-3 — an Archive market event comes from the locale's own landing page only


@pytest.mark.parametrize("slug", ["ceo-olamide-adeyemi", "anna-de-la-cruz", "exempel-person", "berg-karin"])
def test_a_page_under_a_locale_never_dates_the_section_nor_leaks_its_slug(slug):
    cdx = [["original", "timestamp"], [f"{S}/", "20150101000000"],
           [f"{S}/no/integrations/{slug}/", "20260102000000"], [f"{S}/no/", "20260702000000"],
           [f"{S}/no/pricing", "20260101000000"]]
    api, _ = cdx_client(lambda r: httpx.Response(200, json=cdx))
    facts = facts_for(FakeGateway(), api=api, wayback=True)
    ev = by_class(facts, "archive")
    assert ev["market/NO"].date == "2026-07-02" and ev["market/NO"].page_url == f"{S}/no/"
    assert not any(k.startswith("integrations/") for k in ev)
    blob = dump_all(facts, timeline_signals(facts, now=NOW))
    assert slug not in blob and slug.split("-")[0] not in blob


@pytest.mark.parametrize("value, iso", [("SE", "SE"), ("se", "SE"), ("Sweden", "SE"), ("Sverige", "SE"), (" sverige ", "SE"),
                                        ("UK", "GB"), ("the United Kingdom", "GB"), ("Österreich", "AT"), ("Suomi", "FI"),
                                        ("", ""), ("XX", ""), ("Narnia", ""), ("SWEDEN", "SE"), (None, "")])
def test_home_market_of_reads_codes_and_names(value, iso):
    assert tl.home_market_of(value) == iso                                   # type: ignore[arg-type]


# TL-R5 — after the Archive refuses, nobody in the run asks it again


@pytest.mark.parametrize("status", [429, 403, 503])
def test_a_refusal_trips_the_archive_for_the_rest_of_the_run(status):
    budget = TimelineBudget()
    api, seen = cdx_client(lambda r: httpx.Response(status, text=""))
    outcomes = []
    for _ in range(20):
        facts = facts_for(FakeGateway(), api=api, wayback=True, budget=budget)
        outcomes += [r.outcome for r in cdx_rows(facts)]
    assert len(seen) == 1 and budget.wayback_tripped
    assert outcomes == [f"http_{status}"] + ["skipped_backoff"] * 19


def test_timeouts_in_a_row_trip_the_archive_and_an_answer_resets_the_count():
    budget = TimelineBudget()
    api, seen = cdx_client(_raise_timeout)
    for _ in range(5):
        facts_for(FakeGateway(), api=api, wayback=True, budget=budget)
    assert len(seen) == tl.WAYBACK_TRIP_TIMEOUTS and budget.wayback_tripped
    fresh = TimelineBudget()
    fresh.wayback_answered("timeout"), fresh.wayback_answered("timeout"), fresh.wayback_answered("ok")
    fresh.wayback_answered("timeout"), fresh.wayback_answered("timeout")
    assert not fresh.wayback_tripped


# TL-R6 / TL-2(c) — one page listed four ways is one page


def test_url_variants_of_one_page_count_once():
    variants = "".join(f"<url><loc>{u}</loc><lastmod>2026-08-10</lastmod></url>" for u in (
        f"{S}/no/", "https://www.fjordtech.example/no/", "http://fjordtech.example/no", f"{S}/no/index.html",
        f"{S}/NO/"))
    facts = facts_for(FakeGateway({f"{S}/sitemap.xml": urlset(OLD, variants)}))
    assert "market/NO" not in by_class(facts)
    facts = facts_for(FakeGateway({f"{S}/sitemap.xml": urlset(OLD, variants, NO_SECTION)}))
    assert by_class(facts)["market/NO"].pages == 4


# TL-2 — a section is read as recent only on complete evidence


def _index_site(children: dict[str, str | None], extra: tuple[tuple[str, str], ...] = ()) -> dict[str, str]:
    pages = {f"{S}/sitemap.xml": index((f"{S}/page-sitemap.xml", "2026-09-20"), *extra,
                                       *[(u, "2026-09-01") for u in children])}
    pages[f"{S}/page-sitemap.xml"] = urlset(OLD, NO_SECTION)
    pages.update({u: body for u, body in children.items() if body is not None})
    return pages


def test_the_positive_case_a_complete_sitemap_reads_the_section_as_recent():
    assert by_class(facts_for(FakeGateway(_index_site({}))))["market/NO"].is_new


@pytest.mark.parametrize("why, extra", [
    ("an old page file skipped for its age (Yoast's split)", ((f"{S}/page-sitemap2.xml", "2023-05-01"),)),
    ("a compressed page file", ((f"{S}/page-sitemap3.xml.gz", "2026-09-01"),)),
    ("a Norwegian file not read", ((f"{S}/no-sitemap.xml", "2023-05-01"),)),
])
def test_an_unread_file_that_may_hold_the_sections_pages_blocks_the_claim(why, extra):
    pages = _index_site({f"{S}/landing-sitemap-{i}.xml": None for i in range(1, 5)}, extra)
    pages.update({f"{S}/landing-sitemap-{i}.xml": urlset(f"<url><loc>{S}/x{i}</loc><lastmod>2026-01-01</lastmod></url>")
                  for i in range(1, 5)})
    assert "market/NO" not in by_class(facts_for(FakeGateway(pages))), why


def test_the_reviewers_yoast_split_is_no_longer_new():
    """r3_partial.py (a): four older /no/ pages sit in page-sitemap2.xml, which the index dates to 2023."""
    older = urlset(*[f"<url><loc>{S}/no/{p}</loc><lastmod>2022-0{i + 2}-01</lastmod></url>"
                     for i, p in enumerate(["om-oss", "kunder-2", "losninger", "sikkerhet"])])
    pages = _index_site({}, ((f"{S}/page-sitemap2.xml", "2023-05-01"),))
    pages[f"{S}/page-sitemap2.xml"] = older
    gw = FakeGateway(pages)
    facts = facts_for(gw)
    assert "market/NO" not in by_class(facts)        # read now (it fits the cap) — and it dates /no/ to 2022
    assert f"{S}/page-sitemap2.xml" in gw.requested


@pytest.mark.parametrize("child, body", [
    ("failed with a 500", FetchResult(url=f"{S}/landing-sitemap.xml", final_url=f"{S}/landing-sitemap.xml",
                                      status=500, outcome="http_error", fetched_at=FETCHED)),
    ("a nested index", index((f"{S}/deeper-sitemap.xml", "2026-09-01"))),
    ("malformed", "<urlset><url><loc>"),
])
def test_a_child_that_could_not_be_read_blocks_the_claim(child, body):
    pages = _index_site({f"{S}/landing-sitemap.xml": None})
    pages[f"{S}/landing-sitemap.xml"] = body
    assert "market/NO" not in by_class(facts_for(FakeGateway(pages))), child


def test_a_missing_file_a_post_file_and_another_markets_file_do_not_block_it():
    """Five files fit the cap: three higher-ranked locale page files, the page file and a 404. Left unread: a
    post file (no section's landing pages) and a German file (it may hold German pages, not Norwegian ones)."""
    others = {f"{S}/page-{c}-sitemap.xml": urlset(f"<url><loc>{S}/{c}/old</loc><lastmod>2020-01-01</lastmod></url>")
              for c in ("fi", "dk", "nl")}
    pages = {f"{S}/sitemap.xml": index((f"{S}/page-sitemap.xml", "2026-09-20"), (f"{S}/landing-sitemap.xml", "2026-09-01"),
                                       *[(u, "2026-09-01") for u in others], (f"{S}/post-sitemap-2019.xml", "2019-01-01"),
                                       (f"{S}/de-sitemap.xml", "2019-01-01")),
             f"{S}/page-sitemap.xml": urlset(OLD, NO_SECTION), **others}
    gw = FakeGateway(pages)
    ev = by_class(facts_for(gw))
    assert f"{S}/landing-sitemap.xml" in gw.requested                         # answered 404
    assert f"{S}/de-sitemap.xml" not in gw.requested and f"{S}/post-sitemap-2019.xml" not in gw.requested
    assert ev["market/NO"].is_new


def test_an_undated_or_untrusted_page_of_the_section_blocks_the_claim():
    undated = f"<url><loc>{S}/no/losninger</loc></url>"
    assert "market/NO" not in by_class(facts_for(FakeGateway({f"{S}/sitemap.xml": urlset(OLD, NO_SECTION, undated)})))
    # the same page dated in one file and undated in another is dated
    pages = _index_site({f"{S}/landing-sitemap.xml": urlset(f"<url><loc>{S}/no/priser</loc></url>")})
    assert by_class(facts_for(FakeGateway(pages)))["market/NO"].is_new
    # a file whose dates mean nothing lists /no/ pages: they exist, undated
    stamped = urlset(*[f"<url><loc>{S}/no/p{i}</loc><lastmod>2026-06-01</lastmod></url>" for i in range(6)])
    pages = _index_site({f"{S}/landing-sitemap.xml": stamped})
    assert "market/NO" not in by_class(facts_for(FakeGateway(pages)))


# TL-4 — "first archived" is new only against the Archive's own first sight of the site


def test_a_section_captured_on_the_archives_first_visit_to_the_site_is_not_new():
    cdx = [["original", "timestamp"], [f"{S}/", "20260210000000"], [f"{S}/pricing", "20260210000000"],
           [f"{S}/integrations/", "20260210000000"], [f"{S}/wi-fi/", "20260301000000"]]
    api, _ = cdx_client(lambda r: httpx.Response(200, json=cdx))
    facts = facts_for(FakeGateway(), api=api, wayback=True)
    assert facts.events and not any(e.is_new for e in facts.events)
    assert all("earliest capture of this site is from 2026-02-10" in e.detail for e in facts.events)
    assert timeline_signals(facts, now=NOW) == []
    cdx[1] = [f"{S}/", "20150101000000"]                    # the site was archived long before: now it is news
    api, _ = cdx_client(lambda r: httpx.Response(200, json=cdx))
    assert {e.page_class for e in facts_for(listed_site("/pricing", "/integrations/"), api=api, wayback=True).events
            if e.is_new} == {"pricing", "integrations"}


def test_the_live_answer_to_the_home_page_alternative_makes_no_event():
    """Live, 2026-09-29, a small site: the question returned the home page and one three-letter segment that the
    locale-shaped alternative admits (``/dpa``, a trust page) — both first captured before the window."""
    cdx = [["original", "timestamp"], [f"{S}/", "20190722082333"], [f"{S}/dpa", "20201125044615"]]
    api, seen = cdx_client(lambda r: httpx.Response(200, json=cdx))
    facts = facts_for(FakeGateway(), api=api, wayback=True)
    assert facts.events == [] and len(seen) == 1
    assert [r.outcome for r in cdx_rows(facts)] == ["ok"]
    regex = re.compile(tl.cdx_regex("fjordtech.example"))
    assert regex.fullmatch(f"{S}/") and regex.fullmatch(f"{S}/dpa")
    assert classify_path(f"{S}/dpa").kind == "trust"


# TL-5 — a recent section is dated by its earliest page, not by a re-edit of its landing page


def test_a_recent_section_is_dated_by_its_earliest_page():
    rows = "".join(f"<url><loc>{S}{p}</loc><lastmod>{d}</lastmod></url>" for p, d in (
        ("/no/", "2026-09-20"), ("/no/priser", "2025-05-01"), ("/no/kunder", "2025-05-02"), ("/no/om-oss", "2025-05-03")))
    no = by_class(facts_for(FakeGateway({f"{S}/sitemap.xml": urlset(OLD, rows)})))["market/NO"]
    assert (no.date, no.url, no.age_days) == ("2025-05-01", f"{S}/no/", (NOW.date() - date(2025, 5, 1)).days)


@pytest.mark.parametrize("kind, key, market, ceiling", [("market", "market/NO", "NO", 0.175),
                                                        ("pricing", "pricing", "", 0.15),
                                                        ("integrations", "integrations/zapier", "", 0.15)])
def test_a_date_only_signal_never_scores_above_weak_nor_reaches_the_routing_floor(kind, key, market, ceiling):
    """TL-D1: a lastmod or a first-archived date is unverified AND unread. Left at the engine's score, a page-edit
    date nine days old scored 0.33 (moderate) and flipped an account to "a reason to get in touch"; the routing
    floors are 0.2 and 0.3 (deliver.recommend_route). The most a fresh one can score is now 0.175 / 0.15."""
    ev = TimelineEvent(date="2026-09-29", page_class=key, kind=kind, market=market, label="x section",
                       url=f"{S}/x/", page_url=f"{S}/x/", source="sitemap", basis="b", is_new=True, pages=4)
    (sig,) = timeline_signals(TimelineFacts(events=[ev]), now=NOW)
    assert sig.strength_label == "weak" and sig.strength == ceiling < 0.2
    assert timeline_signals(TimelineFacts(events=[ev.model_copy(update={"date": "2026-08-01"})]), now=NOW)[0].strength < ceiling


# TL-6 — a language-region pair needs a language half


@pytest.mark.parametrize("path", ["/wi-fi/", "/hi-fi/", "/as-is/", "/do-it/", "/on-us/", "/go-no/", "/ai-se/"])
def test_word_pairs_are_not_locales(path):
    assert classify_path(f"{S}{path}") is None


@pytest.mark.parametrize("path, market", [("/nb-no/", "NO"), ("/zh-tw/", "TW"), ("/pt-br/", "BR"), ("/uk-ua/", "UA"),
                                          ("/en-uk/", "GB"), ("/sv-fi/", "FI")])
def test_real_language_region_pairs_still_are(path, market):
    assert classify_path(f"{S}{path}") == PageClass("market", market=market, root=True)


# TL-7 — the home country's own official language is home


@pytest.mark.parametrize("home, lang, other", [("FI", "sv", "de"), ("CH", "fr", "sv"), ("BE", "nl", "da"),
                                               ("AT", "de", "fr"), ("Finland", "sv", "de")])
def test_an_official_language_of_the_home_country_is_home(home, lang, other):
    rows = "".join(f"<url><loc>{S}/{c}/{p}</loc><lastmod>2026-08-1{i}</lastmod></url>"
                   for c in (lang, other) for i, p in enumerate(["", "a", "b", "c"]))
    ev = by_class(facts_for(FakeGateway({f"{S}/sitemap.xml": urlset(OLD, rows)}), home_market=home))
    assert f"market/{tl.load_rules().locales[lang]}" not in ev
    assert ev[f"market/{tl.load_rules().locales[other]}"].is_new


# TL-R7 — IDNA2003 deviation characters are refused, not mapped onto someone else's domain


@pytest.mark.parametrize("domain, website", [("straße.de", ""), ("fußball-verein.de", ""), ("", "https://straße.de/"),
                                             ("ς.example", ""), ("a‍b.example", "")])
def test_an_idna_deviation_host_is_never_fetched(domain, website):
    gw = FakeGateway()
    facts = run(timeline_facts(gw, domain, website=website, now=NOW))
    assert gw.requested == [] and facts.sources == []
    assert tl._clean_url("https://straße.de/pricing", frozenset({"strasse.de"})) == ""


# TL-R8 — a byte-order mark before the first robots.txt line


def test_robots_sitemaps_reads_a_first_line_after_a_bom():
    assert robots_sitemaps(f"﻿Sitemap: {S}/sitemap_index.xml\nUser-agent: *\n") == [f"{S}/sitemap_index.xml"]


# TL-R9 — an element flood is refused before a tree is built, and parsing runs off the event loop


def test_an_element_flood_is_refused_cheaply():
    import time
    flood = "<urlset>" + "<a/>" * 600_000 + "</urlset>"
    assert len(flood) <= tl.MAX_SITEMAP_CHARS
    t0 = time.monotonic()
    assert parse_sitemap(flood).kind == ""
    assert time.monotonic() - t0 < 0.1
    from phiuto.config import Settings
    assert tl.MAX_SITEMAP_CHARS == Settings.__dataclass_fields__["fetch_max_bytes"].default   # the gateway's page cap


def test_sitemaps_are_parsed_off_the_event_loop(monkeypatch):
    threads: list[str] = []
    real = tl.parse_sitemap

    def spy(*a, **kw):
        import threading
        threads.append(threading.current_thread().name)
        return real(*a, **kw)

    monkeypatch.setattr(tl, "parse_sitemap", spy)
    facts_for(FakeGateway(site_pages()))
    import threading
    assert threads and threading.main_thread().name not in threads


# ── fix round 1 (2026-09-29, the second reviewers' set): one test per finding, each red on the module before ──


import time  # noqa: E402  (grouped with the round's tests)

from phiuto import apiclient  # noqa: E402
from phiuto.gateway import DENY_HOSTS  # noqa: E402
from phiuto.models import Evidence, Signal  # noqa: E402

JSON_TYPE = {"content-type": "application/json"}


def _empty_site() -> FakeGateway:
    return FakeGateway()


# TL-PV1 — a host that reads as a person is never read, asked about or recorded (Ruling 61 keys on company.domain,
# which for a tenant is the platform: the label the module chose never met the gate)


@pytest.mark.parametrize("domain, website", [
    ("webflow.io", "https://anna-svensson.webflow.io"),
    ("github.io", "https://karin-lindqvist.github.io/"),
    ("acme.example", "https://erik-berg.acme.example"),
    ("anna-svensson.se", "https://www.anna-svensson.se/"),
    ("xn--bjrn-lindqvist-wpb.se", ""),
    ("webflow.io", "https://anna-svensson2.webflow.io"),
    ("wixsite.com", "https://xn--bjrn-lindqvist-wpb.wixsite.com"),
])
def test_a_host_that_reads_as_a_person_is_never_read_queried_or_recorded(domain, website):
    api, seen = cdx_client(cdx_fixture_handler)
    gw = FakeGateway(site_pages())
    facts = run(timeline_facts(gw, domain, website=website, api=api, wayback=True, now=NOW, home_market="SE"))
    assert gw.requested == [] and seen == [] and facts.events == [] and facts.sources == []


def test_a_known_name_in_the_hosts_label_withholds_it_and_a_brand_host_is_still_read():
    website = "https://nordlys-studio.webflow.io"
    gw = FakeGateway()
    facts = run(timeline_facts(gw, "webflow.io", website=website, now=NOW, known=frozenset({"nordlys"})))
    assert gw.requested == [] and facts.sources == []
    for site in (website, "https://studio-nordlys.webflow.io", "https://acme-bygg.wixsite.com",
                 "https://shop.fjordtech.example"):
        gw = FakeGateway()
        run(timeline_facts(gw, "fjordtech.example", website=site, now=NOW))
        assert gw.requested == [f"{site}/robots.txt", f"{site}/sitemap.xml"], site


# TL-PV2 — a deny-listed social host is not a company site: nothing is fetched, asked or recorded


@pytest.mark.parametrize("host", sorted(DENY_HOSTS) + ["www.instagram.com", "m.instagram.com", "de.pinterest.com"])
def test_a_deny_listed_host_is_never_read_nor_asked_about(host):
    api, seen = cdx_client(cdx_fixture_handler)
    for domain, website in ((host, f"https://{host}/some.handle"), (host, "")):
        gw = FakeGateway()
        facts = run(timeline_facts(gw, domain, website=website, api=api, wayback=True, now=NOW))
        assert gw.requested == [] and facts.events == [] and facts.sources == [], (domain, website)
    assert seen == []


# TL-PV3 — one row nobody can encode costs that row, never the company's Archive events


def test_a_lone_surrogate_in_one_cdx_row_costs_that_row_only():
    body = ('[["original","timestamp"],["https://fjordtech.example/","20150101000000"],'
            '["https://fjordtech.example/pricing/\\ud800","20260101000000"],'
            '["https://fjordtech.example/integrations/zapier/\\udfff","20260202000000"],'
            '["https://fjordtech.example/integrations/zapier/","20260503120000"]]')
    api, _ = cdx_client(lambda r: httpx.Response(200, content=body.encode(), headers=JSON_TYPE))
    facts = facts_for(listed_site("/integrations/zapier/"), api=api, wayback=True)
    assert set(by_class(facts, "archive")) == {"integrations/zapier"} and by_class(facts)["integrations/zapier"].is_new
    dump_all(facts).encode("utf-8")                                # nothing in the output cannot be encoded
    assert [r.outcome for r in cdx_rows(facts)] == ["ok"]


def test_no_string_however_broken_makes_a_url_helper_raise():
    import random
    rng = random.Random(7)
    pool = ["\ud800", "\udfff", "%ED%A0%80", "é", "%", "/", "@", "..", "a", "no", "x" * 40, "‮", "?", "#", " "]
    hosts = frozenset({"fjordtech.example"})
    for _ in range(3000):
        tail = "".join(rng.choice(pool) for _ in range(rng.randint(0, 8)))
        url = f"{S}/{tail}"
        tl._clean_url(url, hosts), classify_path(url), is_person_path(url), tl._page_key(url)


# TL-PV4 / TL-RB3 — a CDX timestamp is 14 ASCII digits and a clock time; the link is built from the parsed one


@pytest.mark.parametrize("ts", ["２０２６０７０２１０１５００", "٢٠٢٦٠٧٠٢١٠١٥٠٠", "20260702999999", "20260702246000",
                                "20260702106000", "20260702101561"])
def test_a_cdx_timestamp_that_is_not_ascii_digits_and_a_clock_time_drops_the_row(ts):
    cdx = [["original", "timestamp"], [f"{S}/", "20150101000000"], [f"{S}/no/", ts], [f"{S}/pricing", "20260101000000"]]
    api, _ = cdx_client(lambda r: httpx.Response(200, json=cdx))
    facts = facts_for(listed_site("/no/", "/pricing"), api=api, wayback=True)
    assert set(by_class(facts, "archive")) == {"pricing"}
    assert all(e.url.isascii() and e.page_url.isascii() for e in facts.events)
    assert dump_all(facts).isascii() or "\\u" not in dump_all(facts)


def test_the_capture_link_is_built_from_the_parsed_time():
    cdx = [["original", "timestamp"], [f"{S}/", "20150101000000"], [f"{S}/no/", "20260702235960"]]
    api, _ = cdx_client(lambda r: httpx.Response(200, json=cdx))
    (event,) = facts_for(listed_site("/no/"), api=api, wayback=True).events
    assert event.url == f"https://web.archive.org/web/20260702235960/{S}/no/" and event.date == "2026-07-02"


def test_lastmod_reads_ascii_digits_only():
    assert parse_lastmod("２０２６-０８-１４", today=NOW.date()) is None
    assert parse_lastmod("2026-08-14", today=NOW.date()) == date(2026, 8, 14)


# TL-PV5 — anyone can ask the Archive to capture a page, and a catch-all site answers 200 for every path: an
# Archive date alone is a fact, never news, unless the company's own sitemap lists the page


def _cdx_two_late_pages():
    return [["original", "timestamp"], [f"{S}/", "20230101000000"], [f"{S}/no/", "20260301000000"],
            [f"{S}/integrations/zapier", "20260302000000"]]


def test_an_archive_date_alone_is_never_news_the_sites_own_sitemap_must_list_the_page():
    api, _ = cdx_client(lambda r: httpx.Response(200, json=_cdx_two_late_pages()))
    facts = facts_for(FakeGateway(), api=api, wayback=True)                     # no sitemap at all
    assert set(by_class(facts)) == {"market/NO", "integrations/zapier"}
    assert not any(e.is_new for e in facts.events) and timeline_signals(facts, now=NOW) == []
    assert all("sitemap does not list this page" in e.detail for e in facts.events)
    both = facts_for(listed_site("/no/", "/integrations/zapier/"), api=api, wayback=True)
    assert {e.page_class for e in both.events if e.is_new} == {"market/NO", "integrations/zapier"}
    assert len(timeline_signals(both, now=NOW)) == 2
    one = facts_for(listed_site("/no/"), api=api, wayback=True)
    assert {e.page_class for e in one.events if e.is_new} == {"market/NO"}
    # a listing that names other pages, or another host's page, corroborates nothing
    other = FakeGateway({f"{S}/sitemap.xml": urlset(f"<url><loc>{S}/about</loc></url>",
                                                    "<url><loc>https://evil.example/no/</loc></url>")})
    assert not any(e.is_new for e in facts_for(other, api=api, wayback=True).events)


# TL-RB1 — the per-entry work of a sitemap (and of a CDX answer) never runs on the event loop


def _worst_callback_cpu(make_gateway, monkeypatch, api=None, *, inline: bool = False) -> float:
    """The most CPU seconds any single event-loop callback used while the facts were made: the work this module
    puts ON the loop thread, in the units that matter (a callback longer than a few ms freezes every stream and
    health check). Measured as the loop thread's CPU time, not wall time: a heartbeat's gaps also count the GIL
    hand-off to a busy worker thread and whatever else the machine is doing (50-150 ms here even for a trivial
    CPU-bound worker), which this module does not cause and a test cannot pin. ``inline`` runs
    ``asyncio.to_thread`` on the loop: the test's own control — the old behaviour, which this must catch."""
    worst = {"v": 0.0}
    real_run = asyncio.events.Handle._run

    def timed(self):
        started = time.thread_time()
        real_run(self)
        worst["v"] = max(worst["v"], time.thread_time() - started)

    async def on_the_loop(fn, /, *a, **kw):
        return fn(*a, **kw)

    async def go():
        await timeline_facts(make_gateway(), "fjordtech.example", now=NOW, home_market="SE", api=api,
                             wayback=api is not None)

    import gc
    # The patches live for THIS measurement only: an ``inline`` run must not leave ``asyncio.to_thread`` on the loop
    # for the threaded run a test makes after it (a "threaded" reading that was inline all along), nor stack a
    # timing wrapper on the last one.
    with monkeypatch.context() as patch:
        patch.setattr(asyncio.events.Handle, "_run", timed)
        if inline:
            patch.setattr(asyncio, "to_thread", on_the_loop)
        gc.collect()
        gc.disable()      # a full collection in a big test process is 20-50 ms of the loop thread's CPU, and not ours
        try:
            asyncio.run(go())
        finally:
            gc.enable()
    return worst["v"]


LOOP_BUDGET_S = 0.05        # measured: 0.006-0.010 threaded, 0.10-0.35 on the loop


DEEP = "/".join(["a"] * 120)
ENCODED = "/".join(["%C3%A5"] * 30)


def _big_urlset(prefix: str) -> str:
    rows = "".join(f"<url><loc>{S}/{prefix}/{i}</loc><lastmod>2026-0{1 + i % 9}-1{i % 9}</lastmod></url>"
                   for i in range(5000))
    return f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{rows}</urlset>'


@pytest.mark.parametrize("prefix", ["p", DEEP, ENCODED])
def test_five_thousand_sitemap_entries_never_run_on_the_event_loop(prefix, monkeypatch):
    body = _big_urlset(prefix)
    assert len(body) < tl.MAX_SITEMAP_CHARS
    assert _worst_callback_cpu(lambda: FakeGateway({f"{S}/sitemap.xml": body}), monkeypatch) < LOOP_BUDGET_S


def test_a_five_thousand_entry_index_never_runs_on_the_event_loop(monkeypatch):
    rows = "".join(f"<sitemap><loc>{S}/sitemaps/{'x' * 200}-{i}.xml</loc><lastmod>2026-09-01</lastmod></sitemap>"
                   for i in range(5000))
    body = f"<sitemapindex>{rows}</sitemapindex>"
    assert _worst_callback_cpu(lambda: FakeGateway({f"{S}/sitemap.xml": body}), monkeypatch) < LOOP_BUDGET_S


def test_a_full_cdx_answer_never_runs_on_the_event_loop(monkeypatch):
    cdx = [["original", "timestamp"]] + [[f"{S}/{DEEP}/{i}", "20260301000000"] for i in range(tl.WAYBACK_ROWS - 1)]
    api, _ = cdx_client(lambda r: httpx.Response(200, json=cdx))
    assert _worst_callback_cpu(lambda: FakeGateway(), monkeypatch, api=api) < LOOP_BUDGET_S


def test_the_loop_measure_catches_the_work_when_it_is_done_on_the_loop(monkeypatch):
    """The control for the three tests above: with ``asyncio.to_thread`` made to run its function on the loop
    (what the module did before this round), the same runs use 0.1-0.35 s in one callback."""
    body = _big_urlset(DEEP)
    assert _worst_callback_cpu(lambda: FakeGateway({f"{S}/sitemap.xml": body}), monkeypatch,
                               inline=True) > LOOP_BUDGET_S
    # The CDX answer needs a control of its own. With ``DEEP`` (one segment, "a", a hundred and twenty times) every
    # segment is a cache hit in ``_fold`` and the inline run lands at 0.044-0.055 s: ON the 0.05 s budget, so the
    # control failed at random (the worst of three did not help, all three sat on the threshold). Here every segment
    # of every row is a new string, as a real site's archive holds them: the same work costs 0.06-0.12 s on the loop
    # (0.002-0.005 s threaded). And the claim is RELATIVE: the measure must see many times what the threaded module
    # puts on the loop, not cross an absolute line that a busy machine can straddle.
    cdx = [["original", "timestamp"]] + [[f"{S}/" + "/".join(f"{i}x{j}" for j in range(30)), "20260301000000"]
                                         for i in range(tl.WAYBACK_ROWS - 1)]
    assert max(len(row[0]) for row in cdx[1:]) < tl.MAX_URL_CHARS          # a longer URL is refused before it costs
    api, _ = cdx_client(lambda r: httpx.Response(200, json=cdx))
    threaded = _worst_callback_cpu(lambda: FakeGateway(), monkeypatch, api=api)
    inline = _worst_callback_cpu(lambda: FakeGateway(), monkeypatch, api=api, inline=True)
    assert threaded < LOOP_BUDGET_S                      # the module, threaded, on this very answer
    assert inline > 3 * threaded and inline > LOOP_BUDGET_S / 2


def test_the_registrable_domain_of_a_host_is_computed_once_not_once_per_url(monkeypatch):
    """The per-entry cost cut (TL-RB1): a sitemap repeats its host, and ``registrable_domain`` is 27 us a call."""
    calls: list[str] = []
    real = tl.registrable_domain
    monkeypatch.setattr(tl, "registrable_domain", lambda host: calls.append(host) or real(host))
    tl._denied.cache_clear()
    for i in range(500):
        url = f"{S}/no/{i}"
        classify_path(url), is_person_path(url)
    assert calls == ["fjordtech.example"]


# TL-RB2 — no regex that backtracks over an attacker's whitespace, in a thread or not


def test_a_declaration_flood_is_refused_at_c_speed():
    for body in ("<!" + " " * 2_400_000, "<!DOCTYPE " + "x" * 2_000_000, "<!-" * 200_000):
        times = []
        for _ in range(5):                   # the fastest of five: a busy machine slows a run, never speeds it up
            t0 = time.perf_counter()
            doc = parse_sitemap(body)
            times.append(time.perf_counter() - t0)
            assert doc.kind == ""
        assert min(times) < 0.05             # measured 0.003-0.006 s; the regex it replaced took 0.32 s every time
    # a declaration is looked for in the first few hundred characters only: after a long run of blanks it is no
    # declaration (and no XML: lxml refuses it), and the scan never walks the run
    assert tl._DECL_HEAD <= 1000 and parse_sitemap(" " * 5000 + "<?xml version='1.0'?><urlset/>").kind == ""


@pytest.mark.parametrize("head", ['<!DOCTYPE urlset [<!ENTITY a "b">]>', "<!doctype urlset>", "<! DOCTYPE urlset>",
                                  '<!ENTITY a "b">', '<!-<!--x-->'])
def test_any_declaration_but_a_comment_or_cdata_is_refused(head):
    assert parse_sitemap(f"{head}<urlset><url><loc>{S}/a</loc></url></urlset>").kind == ""


def test_comments_and_cdata_in_a_sitemap_are_fine():
    doc = parse_sitemap(f"<?xml version='1.0' encoding='UTF-8'?><!-- made by a plugin --><urlset><!-- x -->"
                        f"<url><loc><![CDATA[{S}/a]]></loc></url></urlset>")
    assert doc.kind == "urlset" and doc.entries == ((f"{S}/a", None),)


# TL-RB4 — the process-wide politeness queue is not the Archive's timeout


def test_the_politeness_queue_is_not_an_archive_timeout(monkeypatch):
    apiclient._LAST_REQUEST.clear()
    monkeypatch.setattr(tl, "WAYBACK_MIN_INTERVAL_S", 0.15)
    monkeypatch.setattr(tl, "WAYBACK_TIMEOUT_S", 0.4)          # one question's wall clock: 8 queued callers = 1.2 s
    seen: list[httpx.Request] = []

    def handler(request):
        seen.append(request)
        return cdx_fixture_handler(request)

    api = ApiClient(set(TIMELINE_HOSTS), user_agent=UA, min_interval_s=0.15, transport=httpx.MockTransport(handler))
    budget = TimelineBudget()

    async def eight():
        return await asyncio.gather(*[timeline_facts(FakeGateway(), f"c{i}.example", api=api, wayback=True, now=NOW,
                                                     home_market="SE", budget=budget) for i in range(8)])

    results = run(eight())
    assert [[r.outcome for r in cdx_rows(f)] for f in results] == [["ok"]] * 8
    assert len(seen) == 8 and not budget.wayback_tripped and budget.wayback_timeouts == 0
    assert budget.wayback_requests == tl.RUN_MAX_WAYBACK_REQUESTS - 8


def test_a_caller_that_cannot_start_before_the_deadline_is_skipped_and_spends_nothing(monkeypatch):
    apiclient._LAST_REQUEST.clear()
    monkeypatch.setattr(tl, "WAYBACK_MIN_INTERVAL_S", 0.5)
    monkeypatch.setattr(tl, "ARCHIVE_DEADLINE_S", 0.2)
    api, seen = cdx_client(cdx_fixture_handler)
    budget = TimelineBudget()

    async def two():
        return await asyncio.gather(*[timeline_facts(FakeGateway(), f"c{i}.example", api=api, wayback=True, now=NOW,
                                                     home_market="SE", budget=budget) for i in range(2)])

    outcomes = sorted(r.outcome for f in run(two()) for r in cdx_rows(f))
    assert outcomes == ["ok", "skipped_deadline"] and len(seen) == 1
    assert budget.wayback_requests == tl.RUN_MAX_WAYBACK_REQUESTS - 1
    assert not budget.wayback_tripped and budget.wayback_timeouts == 0


# TL-A1 — every timeline signal is unverified because no page was read; the engine must not say "could not be fetched"


def test_a_timeline_signal_carries_a_marker_the_engine_can_key_on():
    api, _ = cdx_client(cdx_fixture_handler)
    pages = site_pages()
    pages[f"{S}/page-sitemap.xml"] = fx("page-sitemap.xml").replace(
        "</urlset>", f"<url><loc>{S}/integrations/zapier/</loc></url></urlset>")
    facts = facts_for(FakeGateway(pages), api=api, wayback=True)
    signals = timeline_signals(facts, now=NOW)
    assert {tl.timeline_signal_basis(s) for s in signals} == {"sitemap", "archive"}
    for s in signals:
        note = tl.unread_note(s)
        assert note and "not opened" in note and "could not be fetched" not in note
    assert "sitemap" in tl.unread_note(next(s for s in signals if tl.timeline_signal_basis(s) == "sitemap"))
    assert "Internet Archive" in tl.unread_note(next(s for s in signals if tl.timeline_signal_basis(s) == "archive"))
    # nothing else is one: a job ad, and a company-site claim with no quote that this module did not write
    job = Signal(type="hiring_relevant_role", summary="Hiring", evidence=[Evidence(
        url=f"{S}/jobs/1", quote="We are hiring", source_kind="job_post")])
    site_claim = Signal(type="expansion", summary="They open in Oslo", evidence=[Evidence(url=f"{S}/no/", source_kind="company_site")])
    assert tl.timeline_signal_basis(job) == tl.timeline_signal_basis(site_claim) == "" and tl.unread_note(job) == ""
    assert tl.timeline_signal_basis(Signal(type="expansion", summary="x")) == ""


# TL-B1 — a person page, or a URL the module refused, is still a page of the section: its DATE is evidence


@pytest.mark.parametrize("loc", ["/no/team", "/no/medarbeidere", "/no/om-oss/leadership", "/no/@anna", "/no/o'brien",
                                 "/no/" + "x" * 400, "/no/a b", "/no/team/anna-exempel"])
def test_a_person_page_or_a_refused_url_of_the_section_is_evidence_against_it_being_new(loc):
    def sitemap(date_text: str) -> FakeGateway:
        extra = f"<url><loc>{S}{loc}</loc>{date_text}</url>"
        return FakeGateway({f"{S}/sitemap.xml": urlset(OLD, NO_SECTION, extra)})

    assert by_class(facts_for(sitemap("<lastmod>2026-08-05</lastmod>")))["market/NO"].is_new     # recent: no harm
    assert "market/NO" not in by_class(facts_for(sitemap("<lastmod>2019-03-01</lastmod>")))       # it existed in 2019
    assert "market/NO" not in by_class(facts_for(sitemap("")))                                   # undated: unknown
    blob = dump_all(facts_for(sitemap("<lastmod>2019-03-01</lastmod>")))
    for needle in ("team", "medarbeidere", "brien", "leadership", "anna", "xxxxxxxx"):
        assert needle not in blob, needle


def test_a_person_page_of_another_market_does_not_block_this_one():
    extra = f"<url><loc>{S}/de/team</loc><lastmod>2019-03-01</lastmod></url>"
    ev = by_class(facts_for(FakeGateway({f"{S}/sitemap.xml": urlset(OLD, NO_SECTION, extra)})))
    assert ev["market/NO"].is_new


# TL-C1 — the gateway's browser tier replaces a short sitemap with Chromium's XML viewer page


def _viewer_page(xml: str) -> str:
    """The real page Chromium serves for an XML file (captured locally with the repo's Playwright on 2026-09-29;
    ``rendered_xml_viewer.html``), holding ``xml`` as its source."""
    page = fx("rendered_xml_viewer.html")
    start = page.index('<div id="webkit-xml-viewer-source-xml">') + len('<div id="webkit-xml-viewer-source-xml">')
    return page[:start] + xml + page[page.index('</div><div class="header">'):]


def test_a_sitemap_replaced_by_chromiums_viewer_page_is_still_read():
    fixture = fx("rendered_xml_viewer.html")
    assert "webkit-xml-viewer-source-xml" in fixture and parse_sitemap(fixture).kind == ""
    body = _viewer_page(urlset(OLD, NO_SECTION))
    facts = facts_for(FakeGateway({f"{S}/sitemap.xml": body}))
    assert by_class(facts)["market/NO"].is_new
    row = [r for r in file_rows(facts) if r.url.endswith("sitemap.xml")][0]
    assert row.meta["rendered_xml"] is True and row.meta["kind"] == "urlset"


def test_the_viewer_marker_on_an_ordinary_page_is_not_a_sitemap():
    page = '<html><body><div id="webkit-xml-viewer-source-xml">not xml</div><div class="header">x</div></body></html>'
    facts = facts_for(FakeGateway({f"{S}/sitemap.xml": page}))
    assert facts.events == [] and file_rows(facts)[-1].meta["kind"] == ""


# TL-E1 — a locale variant of a page class is its own fact; it never replaces the main page's date


def test_a_locale_variant_is_its_own_fact_and_never_hides_the_main_pages_date():
    rows = (f"<url><loc>{S}/pricing</loc><lastmod>2025-04-01</lastmod></url>"
            f"<url><loc>{S}/no/priser</loc><lastmod>2026-08-15</lastmod></url>")
    ev = by_class(facts_for(FakeGateway({f"{S}/sitemap.xml": urlset(OLD, rows)})))
    assert (ev["pricing"].date, ev["pricing"].url, ev["pricing"].market) == ("2025-04-01", f"{S}/pricing", "")
    no = ev["pricing:NO"]
    assert (no.date, no.url, no.market, no.label, no.is_new) == ("2026-08-15", f"{S}/no/priser", "NO",
                                                                  "Norwegian pricing page", False)
    assert ev["pricing"].label == "pricing page"


def test_the_archives_main_page_is_dated_by_the_main_page_not_by_a_locale_variant():
    cdx = [["original", "timestamp"], [f"{S}/", "20150101000000"], [f"{S}/no/priser", "20190101000000"],
           [f"{S}/pricing", "20260501000000"]]
    api, _ = cdx_client(lambda r: httpx.Response(200, json=cdx))
    ev = by_class(facts_for(listed_site("/pricing"), api=api, wayback=True), "archive")
    assert set(ev) == {"pricing"} and ev["pricing"].date == "2026-05-01" and ev["pricing"].is_new


# TL-F1 — URL variants of one archived page are one page


def test_archive_variants_of_one_page_are_one_page():
    cdx = [["original", "timestamp"], [f"{S}/", "20150101000000"], [f"{S}/pricing", "20260501000000"],
           [f"{S}/pricing/", "20260502000000"], ["http://www.fjordtech.example/pricing", "20260503000000"],
           [f"{S}/integrations/zapier", "20260504000000"], [f"{S}/integrations/hubspot/", "20260504000000"],
           [f"{S}/integrations/hubspot", "20260505000000"]]
    api, _ = cdx_client(lambda r: httpx.Response(200, json=cdx))
    ev = by_class(facts_for(FakeGateway(), api=api, wayback=True), "archive")
    assert ev["pricing"].pages == 1 and ev["integrations/hubspot"].pages == 1 and ev["integrations/zapier"].pages == 1


# TL-G1 — the gateway records every fetch itself: the module adds one query row per file, never fetch rows


def test_the_module_records_one_query_row_per_file_and_no_fetch_rows():
    gw = FakeGateway(site_pages())
    facts = facts_for(gw)
    assert not [r for r in facts.sources if r.kind == "fetch"]
    assert [r.url for r in file_rows(facts)] == gw.requested
    assert {r.lane for r in facts.sources} == {"website"} and {r.tier for r in facts.sources} == {"free"}


def test_files_never_asked_for_are_query_rows_not_failed_fetches():
    gw = FakeGateway(site_pages())
    facts = facts_for(gw, budget=TimelineBudget(gateway_fetches=1))
    assert not [r for r in facts.sources if r.kind == "fetch"]
    assert [r.outcome for r in file_rows(facts)] == ["ok", "skipped_cap"]


# TL-H1 — the run's caps scale with the number of companies


def test_a_run_budget_scales_with_the_number_of_companies():
    budget = TimelineBudget.for_run(50)
    assert budget.gateway_fetches == 50 * (2 + tl.MAX_CHILD_SITEMAPS) and budget.wayback_requests == 50 * tl.WAYBACK_MAX_REQUESTS
    assert TimelineBudget.for_run(0).gateway_fetches == 0 and TimelineBudget.for_run(-3).wayback_requests == 0


# TL-I1 — one transient error is one company's problem; only a refusal, or repeated failures, stops the run


def test_one_connection_error_is_that_companys_problem_not_the_runs():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ConnectError("boom", request=request)
        return cdx_fixture_handler(request)

    api, seen = cdx_client(handler)
    budget = TimelineBudget()
    first = facts_for(FakeGateway(), api=api, wayback=True, budget=budget)
    second = facts_for(FakeGateway(), api=api, wayback=True, budget=budget)
    assert [r.outcome for r in cdx_rows(first)] == ["unavailable"] and [r.outcome for r in cdx_rows(second)] == ["ok"]
    assert len(seen) == 2 and not budget.wayback_tripped


def test_repeated_failures_trip_the_archive_and_a_bad_request_never_does():
    api, seen = cdx_client(lambda r: (_ for _ in ()).throw(httpx.ConnectError("boom", request=r)))
    budget = TimelineBudget()
    for _ in range(tl.WAYBACK_TRIP_TIMEOUTS + 2):
        facts_for(FakeGateway(), api=api, wayback=True, budget=budget)
    assert len(seen) == tl.WAYBACK_TRIP_TIMEOUTS and budget.wayback_tripped
    api, seen = cdx_client(lambda r: httpx.Response(400, content=b"", headers={"content-type": "text/plain"}))
    budget = TimelineBudget()
    for _ in range(6):
        facts_for(FakeGateway(), api=api, wayback=True, budget=budget)
    assert len(seen) == 6 and not budget.wayback_tripped
    fresh = TimelineBudget()
    fresh.wayback_answered("unavailable"), fresh.wayback_answered("bad_shape"), fresh.wayback_answered("http_400")
    fresh.wayback_answered("ok"), fresh.wayback_answered("unavailable")
    assert not fresh.wayback_tripped


# the engine's second net asks the same question of the hosts of the events it keeps


@pytest.mark.parametrize("host, known, personal", [
    ("anna-svensson.webflow.io", frozenset(), True), ("www.karin-lindqvist.se", frozenset(), True),
    ("xn--bjrn-lindqvist-wpb.se", frozenset(), True), ("anna-svensson2.github.io", frozenset(), True),
    ("nordlys-studio.webflow.io", frozenset({"nordlys"}), True), ("nordlys-studio.webflow.io", frozenset(), False),
    ("fjordtech.example", frozenset(), False), ("shop.fjordtech.example", frozenset(), False),
    ("acme-bygg.wixsite.com", frozenset(), False), ("localhost", frozenset(), False), ("", frozenset(), False),
])
def test_host_reads_personal_is_public_for_the_second_net(host, known, personal):
    assert tl.host_reads_personal(host, known) is personal


# an Archive capture is not news when the site's own sitemap dates the page to before the window


def test_a_page_the_sitemap_dates_to_before_the_window_is_not_new_because_the_archive_found_it_late():
    cdx = [["original", "timestamp"], [f"{S}/", "20150101000000"], [f"{S}/integrations/zapier", "20260503120000"]]
    api, _ = cdx_client(lambda r: httpx.Response(200, json=cdx))
    old_page = f"<url><loc>{S}/integrations/zapier</loc><lastmod>2021-06-01</lastmod></url>"
    facts = facts_for(FakeGateway({f"{S}/sitemap.xml": urlset(OLD, old_page)}), api=api, wayback=True)
    (event,) = [e for e in facts.events if e.source == "archive"]
    assert not event.is_new and "dates this page to 2021-06-01, before the window" in event.detail
    recent = f"<url><loc>{S}/integrations/zapier</loc><lastmod>2026-01-15</lastmod></url>"
    facts = facts_for(FakeGateway({f"{S}/sitemap.xml": urlset(OLD, recent)}), api=api, wayback=True)
    assert [e.is_new for e in facts.events if e.source == "archive"] == [True]


# ── finish round (2026-09-29): the root causes the consolidated findings still had open, each red first ────────
# Findings TL-PV1 (first set), TL-R4(b), TL-2 (generation stamp), TL-R6 (first set), TL-PV2 (first set), TL-P3/TL-P4
# (first set). Everything else in the consolidated list was already fixed and is pinned by the tests above.


def _at(*paths: str, day: str | None = None, host: str = S) -> str:
    """``<url>`` rows for ``paths`` on ``host``, all dated ``day`` (or undated)."""
    lastmod = f"<lastmod>{day}</lastmod>" if day else ""
    return "".join(f"<url><loc>{host}{p}</loc>{lastmod}</url>" for p in paths)


def _child_read(gw: FakeGateway, url: str) -> bool:
    return url in gw.requested


def _index_with_child(child: str) -> FakeGateway:
    """A sitemap index listing ONE child (the URL as the company wrote it), a urlset behind it."""
    return FakeGateway({f"{S}/sitemap.xml": index((child.replace("&", "&amp;"), "2026-09-20")),
                        child: urlset(_at("/pricing", day="2026-08-01"))})


# TL-PV1 — the gate on a sitemap FILE'S name and query was open to names and numbers it did not know

BAD_QUERIES = ["page=svensson-anna", "page=lindqvist-karin", "lang=zhang-wei", "page=800101-1234",
               "page=19800101-1234", "lang=46-70-123-45-67", "page=070-123-45-67", "type=erik",
               "sitemap=annalindqvist", "page=12345", "page=2&lang=zhang-wei"]
GOOD_QUERIES = ["page=2", "p=12", "sitemap=pages", "lang=sv", "lang=sv-se", "lang=nb", "type=post", "page=1&lang=nb"]


@pytest.mark.parametrize("query", BAD_QUERIES)
def test_a_sitemap_query_value_that_could_be_a_name_or_a_number_is_never_fetched_nor_recorded(query):
    child = f"{S}/sitemap.xml?{query}"
    gw = _index_with_child(child)
    facts = facts_for(gw)
    assert not _child_read(gw, child)
    blob = dump_all(facts, timeline_signals(facts, now=NOW))
    for needle in ("svensson", "lindqvist", "zhang", "800101", "46-70", "070-123", "erik", "annalindqvist", "12345"):
        assert needle not in blob, needle


@pytest.mark.parametrize("query", GOOD_QUERIES)
def test_a_plain_pagination_or_language_query_is_still_read(query):
    child = f"{S}/sitemap.xml?{query}"
    gw = _index_with_child(child)
    facts_for(gw)
    assert _child_read(gw, child)


BAD_FILES = ["/sitemaps/AnnaLindqvist.xml", "/sitemaps/annalindqvist.xml", "/sitemap-lindqvist.xml",
             "/sitemaps/svensson.xml", "/annalindqvistsitemap.xml", "/anna-sitemap.xml", "/sitemap-070-123-45-67.xml",
             "/sitemap-800101-1234.xml", "/sitemap-46-70-123-45-67.xml", "/sitemap-1234567.xml",
             "/sitemaps/07012345.xml"]
GOOD_FILES = ["/page-sitemap.xml", "/sitemap-documentation.xml", "/sitemap-resources.xml",
              "/wp-sitemap-posts-page-1.xml", "/sitemap-2026-08.xml", "/sitemap_products_1.xml", "/sitemaps/pages.xml",
              "/local-sitemap.xml", "/sitemap-en.xml", "/sitemap-sv-se.xml", "/sitemap-help-center.xml",
              # V-1: a directory is vetted like the file, so the ordinary ones must still pass
              "/sitemap/sitemap-1.xml", "/wp-sitemap.xml", "/en/sitemap.xml", "/sv-se/sitemap.xml",
              "/de/sitemap-pages.xml", "/blog/sitemap.xml", "/sitemaps/en/pages.xml", "/sitemap/posts/1.xml",
              # an accent that folds to a word of the table is that word (lösningar -> losningar)
              "/sitemap-l%C3%B6sningar.xml"]


@pytest.mark.parametrize("path", BAD_FILES)
def test_a_sitemap_file_name_with_a_word_the_table_does_not_know_or_seven_digits_is_never_fetched(path):
    child = f"{S}{path}"
    gw = _index_with_child(child)
    facts = facts_for(gw)
    assert not _child_read(gw, child)
    blob = dump_all(facts, timeline_signals(facts, now=NOW))
    for needle in ("lindqvist", "svensson", "anna", "070", "800101", "1234567", "07012345"):
        assert needle not in blob, needle


@pytest.mark.parametrize("path", GOOD_FILES)
def test_an_ordinary_sitemap_file_name_is_still_read(path):
    child = f"{S}{path}"
    gw = _index_with_child(child)
    facts_for(gw)
    assert _child_read(gw, child)


# V-1 — the same gate, for the names it could not read: a name in another script, and a name in a DIRECTORY

# (path, the name in it). The gateway records every URL it fetches and the explorer serves it, so a file that is
# fetched at all is a file whose name is recorded, percent-encoded or not.
NAMED_FILES = [
    ("/sitemaps/Анна-Линдквист.xml", "Линдквист"),
    ("/sitemaps/李小龙.xml", "李小龙"),
    ("/sitemap-李小龙.xml", "李小龙"),
    ("/sitemaps/محمد-علي.xml", "محمد"),
    ("/sitemap-Ελένη-Παπαδοπούλου.xml", "Παπαδοπούλου"),
    ("/lindqvist/sitemap.xml", "lindqvist"),
    ("/annalindqvist/sitemap.xml", "annalindqvist"),
    ("/sitemaps/lindqvist/pages.xml", "lindqvist"),
    ("/李小龙/sitemap.xml", "李小龙"),
    ("/svensson-anna/sitemap.xml", "svensson"),
    ("/anna/sitemap.xml", "anna"),
    ("/0701234567/sitemap.xml", "0701234567"),
    ("/sitemaps/lindqvist-sitemap/pages.xml", "lindqvist"),
    ("/sitemaps/Linnéa/pages.xml", "linnéa"),                       # a diacritic folds to ASCII, and "linnea" is no word
    ("/sitemaps/ａｎｎａｌｉｎｄｑｖｉｓｔ.xml", "ａｎｎａ"),                   # full-width letters fold to ASCII: a name still
    ("/sitemaps/pаges.xml", "pаges"),                    # a Cyrillic "а" inside a word of the table
    ("/sitemaps/аnna/pages.xml", "аnna"),
    ("/李小龙/sitemaps/pages.xml", "李小龙"),
    ("/sitemaps/Ünal-Öztürk/pages.xml", "öztürk"),
]
# a segment that folds to nothing at all says nothing to be vetted: refused, not waved through
EMPTY_SEGMENT_FILES = ["/sitemaps/---/pages.xml", "/sitemaps/_/pages.xml", "/sitemaps/../pages.xml",
                       "/sitemaps/!!/pages.xml", "/sitemaps/٣٣٣/pages.xml", "/---/sitemap.xml"]


def _named_child_gateway(path: str) -> FakeGateway:
    """An index whose only child is ``path`` exactly as the company wrote it (raw, not percent-encoded); the
    encoded file is served too, so a fetch that is wrongly made is a fetch that succeeds."""
    child = f"{S}{path}"
    return FakeGateway({f"{S}/sitemap.xml": index((child, "2026-09-20")),
                        quote(child, safe=":/-._~!$&()*+,;=@"): urlset(_at("/pricing", day="2026-08-01"))})


def _named_robots_gateway(path: str) -> FakeGateway:
    child = f"{S}{path}"
    return FakeGateway({f"{S}/robots.txt": _robots(child, f"{S}/sitemap.xml"),
                        f"{S}/sitemap.xml": urlset(OLD, NO_SECTION),
                        quote(child, safe=":/-._~!$&()*+,;=@"): urlset(_at("/pricing", day="2026-08-01"))})


def _never_fetched_nor_recorded(gw: FakeGateway, facts: TimelineFacts, name: str) -> None:
    assert set(gw.requested) <= {f"{S}/robots.txt", f"{S}/sitemap.xml"}, gw.requested
    blob = dump_all(facts, timeline_signals(facts, now=NOW))
    if name:
        for needle in (name, quote(name), quote(name.casefold()), name.casefold()):
            assert needle.casefold() not in blob, needle


@pytest.mark.parametrize("path, name", NAMED_FILES)
def test_a_child_sitemap_named_in_another_script_or_by_a_directory_is_never_fetched_nor_recorded(path, name):
    gw = _named_child_gateway(path)
    _never_fetched_nor_recorded(gw, facts_for(gw), name)


@pytest.mark.parametrize("path, name", NAMED_FILES)
def test_a_robots_sitemap_named_in_another_script_or_by_a_directory_is_never_fetched_nor_recorded(path, name):
    gw = _named_robots_gateway(path)
    _never_fetched_nor_recorded(gw, facts_for(gw), name)


@pytest.mark.parametrize("path", EMPTY_SEGMENT_FILES)
def test_a_sitemap_path_with_a_segment_that_has_no_words_is_never_fetched(path):
    for gw in (_named_child_gateway(path), _named_robots_gateway(path)):
        _never_fetched_nor_recorded(gw, facts_for(gw), "")


@pytest.mark.parametrize("path, name", NAMED_FILES)
def test_a_refused_named_file_is_a_gap_not_a_claim(path, name):
    """The file that was not opened may have held the section's older pages: the section is not claimed as new."""
    child = f"{S}{path}"
    gw = FakeGateway({f"{S}/sitemap.xml": index((f"{S}/page-sitemap.xml", "2026-09-20"), (child, "2026-09-19")),
                      f"{S}/page-sitemap.xml": urlset(OLD, NO_SECTION)})
    assert "market/NO" not in by_class(facts_for(gw))


@pytest.mark.parametrize("query, name", [("page=李小龙", "李小龙"), ("lang=Анна", "Анна"), ("p=محمد", "محمد")])
def test_a_sitemap_query_value_in_another_script_is_never_fetched_nor_recorded(query, name):
    """(The raw child URL is not what the module would fetch — it percent-encodes — so the fetch list is compared.)"""
    gw = _named_child_gateway(f"/sitemap.xml?{query}")
    _never_fetched_nor_recorded(gw, facts_for(gw), name)


def test_a_directory_of_the_table_and_a_locale_directory_are_still_read():
    for path in ("/sitemaps/en/pages.xml", "/sv-se/sitemap-pages.xml", "/blog/sitemap.xml"):
        gw = _index_with_child(f"{S}{path}")
        facts_for(gw)
        assert _child_read(gw, f"{S}{path}"), path


def test_a_refused_file_is_a_gap_so_a_section_is_not_claimed_on_the_files_that_were_read():
    """Refusing a file is fewer claims, never a false one: the file may have held the section's older pages."""
    gw = FakeGateway({f"{S}/sitemap.xml": index((f"{S}/page-sitemap.xml", "2026-09-20"),
                                                (f"{S}/sitemaps/lindqvist.xml", "2026-09-19")),
                      f"{S}/page-sitemap.xml": urlset(OLD, NO_SECTION)})
    facts = facts_for(gw)
    assert f"{S}/sitemaps/lindqvist.xml" not in gw.requested
    assert "market/NO" not in by_class(facts)


# TL-R4(b) — one page listed twice with two dates: the answer never depends on which listing comes first

def _dupes(first: str, second: str) -> str:
    rows = {"recent": _at("/no/", "/no/priser", "/no/kunder", "/no/om-oss", day="2026-08-12"),
            "old": _at("/no/", "/no/priser", "/no/kunder", "/no/om-oss", day="2018-05-01")}
    return urlset(OLD, rows[first], rows[second])


@pytest.mark.parametrize("first, second", [("recent", "old"), ("old", "recent")])
def test_a_section_whose_pages_are_also_listed_with_an_old_date_is_not_new_in_either_order(first, second):
    assert "market/NO" not in by_class(facts_for(FakeGateway({f"{S}/sitemap.xml": _dupes(first, second)})))


@pytest.mark.parametrize("first, second", [("recent", "old"), ("old", "recent")])
def test_the_same_pages_in_two_files_with_two_dates_are_not_new_in_either_order(first, second):
    day = {"recent": "2026-08-12", "old": "2018-05-01"}
    pages = ("/no/", "/no/priser", "/no/kunder", "/no/om-oss")
    gw = FakeGateway({f"{S}/sitemap_index.xml": index((f"{S}/page-sitemap.xml", "2026-09-20"),
                                                      (f"{S}/landing-sitemap.xml", "2026-09-19")),
                      f"{S}/robots.txt": _robots(f"{S}/sitemap_index.xml"),
                      f"{S}/page-sitemap.xml": urlset(OLD, _at(*pages, day=day[first])),
                      f"{S}/landing-sitemap.xml": urlset(_at(*pages, day=day[second]))})
    facts = facts_for(gw)
    assert f"{S}/landing-sitemap.xml" in gw.requested and f"{S}/page-sitemap.xml" in gw.requested
    assert "market/NO" not in by_class(facts)


def test_a_page_listed_twice_is_dated_by_its_earliest_listing_and_the_pages_are_counted_once():
    """Two listings that disagree are read against recency, whichever comes first: an old date is evidence of age."""
    def pricing(*days: str) -> list[TimelineEvent]:
        rows = "".join(f"<url><loc>{S}/pricing</loc><lastmod>{d}</lastmod></url>" for d in days)
        return facts_for(FakeGateway({f"{S}/sitemap.xml": urlset(OLD, rows)})).events

    for days in (("2026-09-05", "2026-09-01"), ("2026-09-01", "2026-09-05")):
        (event,) = pricing(*days)
        assert (event.page_class, event.date, event.is_new, event.pages) == ("pricing", "2026-09-01", False, 1)
    assert pricing("2019-05-01", "2026-09-01") == [] and pricing("2026-09-01", "2019-05-01") == []
    # the control: the same four pages listed twice, both times recently, are one section of four pages
    twice = urlset(OLD, _at("/no/", "/no/priser", "/no/kunder", "/no/om-oss", day="2026-08-12"),
                   _at("/no/", "/no/priser", "/no/kunder", "/no/om-oss", day="2026-08-14"))
    event = by_class(facts_for(FakeGateway({f"{S}/sitemap.xml": twice})))["market/NO"]
    assert event.is_new and event.pages == 4 and event.date == "2026-08-12"


@pytest.mark.parametrize("dates", [("2026-01-15", "2021-06-01"), ("2021-06-01", "2026-01-15")])
def test_an_archive_capture_is_not_new_when_any_listing_of_the_page_predates_the_window(dates):
    cdx = [["original", "timestamp"], [f"{S}/", "20150101000000"], [f"{S}/integrations/zapier", "20260503120000"]]
    api, _ = cdx_client(lambda r: httpx.Response(200, json=cdx))
    rows = "".join(f"<url><loc>{S}/integrations/zapier</loc><lastmod>{d}</lastmod></url>" for d in dates)
    facts = facts_for(FakeGateway({f"{S}/sitemap.xml": urlset(OLD, rows)}), api=api, wayback=True)
    assert [e.is_new for e in facts.events if e.source == "archive"] == [False]


# TL-2 — a generation-time stamp on part of a sitemap is not a launch (Next.js `lastModified: new Date()`)

def _stamped_site(day: str) -> FakeGateway:
    blog = "".join(f"<url><loc>{S}/blog/post-{i}</loc><lastmod>2023-0{1 + i % 9}-1{i % 9}</lastmod></url>"
                   for i in range(14))
    stamped = _at("/", "/pricing", "/about", "/de/", "/de/preise", "/de/kunden", "/de/kontakt", "/no/", "/no/priser",
                  "/no/kunder", "/no/om-oss", day=day)
    return FakeGateway({f"{S}/sitemap.xml": urlset(blog, stamped)})


@pytest.mark.parametrize("day", ["2026-09-29", "2026-09-28"])
def test_a_part_of_the_file_stamped_with_the_fetch_day_is_no_evidence_of_a_new_section(day):
    facts = facts_for(_stamped_site(day))
    assert not [e for e in facts.events if e.is_new]
    assert timeline_signals(facts, now=NOW) == []
    assert file_rows(facts)[-1].meta["stamped"] == 11                 # the row says how many dates it set aside


def test_a_generation_stamp_makes_no_fact_about_a_page_either():
    """Every page of it "last changed today": a claim about a page the sitemap only re-rendered."""
    facts = facts_for(_stamped_site("2026-09-29"))
    assert not [e for e in facts.events if e.date >= "2026-09-28"]


def test_a_page_or_two_edited_yesterday_is_still_a_fact_and_a_real_section_still_new():
    two = FakeGateway({f"{S}/sitemap.xml": urlset(OLD, _at("/pricing", "/about", day="2026-09-28"))})
    assert by_class(facts_for(two))["pricing"].date == "2026-09-28"
    back = _stamped_site("2026-08-12")                                # the same layout, dated six weeks ago
    events = by_class(facts_for(back))
    assert events["market/NO"].is_new and events["market/DE"].is_new


# TL-R6 — a stale or broken first Sitemap: line no longer ends the rung

def _robots(*urls: str) -> str:
    return "User-agent: *\n" + "".join(f"Sitemap: {u}\n" for u in urls)


def test_a_missing_first_listed_sitemap_is_skipped_for_the_next_one_and_is_no_gap():
    pages = {f"{S}/robots.txt": _robots(f"{S}/old-sitemap.xml", f"{S}/sitemap.xml"),
             f"{S}/sitemap.xml": urlset(OLD, NO_SECTION)}
    gw = FakeGateway(pages)
    facts = facts_for(gw)
    assert gw.requested == [f"{S}/robots.txt", f"{S}/old-sitemap.xml", f"{S}/sitemap.xml"]
    assert by_class(facts)["market/NO"].is_new                        # a 404 held nothing: no gap


def test_a_first_listed_file_that_is_not_a_sitemap_is_skipped_but_may_have_held_pages():
    pages = {f"{S}/robots.txt": _robots(f"{S}/old-sitemap.xml", f"{S}/sitemap.xml"),
             f"{S}/old-sitemap.xml": "<html><body>Page not found</body></html>",
             f"{S}/sitemap.xml": urlset(OLD, NO_SECTION)}
    gw = FakeGateway(pages)
    facts = facts_for(gw)
    assert gw.requested == [f"{S}/robots.txt", f"{S}/old-sitemap.xml", f"{S}/sitemap.xml"]
    assert "pricing:NO" in by_class(facts)                               # the sitemap that answered is read...
    assert "market/NO" not in by_class(facts)                            # ...but a file it could not read blocks the claim


def test_a_first_listed_file_that_failed_is_skipped_for_the_next_but_may_have_held_pages():
    failed = FetchResult(url=f"{S}/old-sitemap.xml", final_url=f"{S}/old-sitemap.xml", status=500, outcome="http_error",
                         detail="HTTP 500", fetched_at=FETCHED)
    gw = FakeGateway({f"{S}/robots.txt": _robots(f"{S}/old-sitemap.xml", f"{S}/sitemap.xml"),
                      f"{S}/old-sitemap.xml": failed, f"{S}/sitemap.xml": urlset(OLD, NO_SECTION)})
    facts = facts_for(gw)
    assert gw.requested == [f"{S}/robots.txt", f"{S}/old-sitemap.xml", f"{S}/sitemap.xml"]
    assert "pricing:NO" in by_class(facts) and "market/NO" not in by_class(facts)      # a 500 is not a 404: a gap


def test_the_default_sitemap_is_tried_when_every_listed_one_is_gone():
    gw = FakeGateway({f"{S}/robots.txt": _robots(f"{S}/old-sitemap.xml"),
                      f"{S}/sitemap.xml": urlset(OLD, NO_SECTION)})
    facts = facts_for(gw)
    assert gw.requested == [f"{S}/robots.txt", f"{S}/old-sitemap.xml", f"{S}/sitemap.xml"]
    assert by_class(facts)["market/NO"].is_new


def test_root_attempts_are_capped_however_many_junk_sitemaps_robots_lists():
    listed = [f"{S}/old-sitemap-{i}.xml" for i in range(10)]
    gw = FakeGateway({f"{S}/robots.txt": _robots(*listed)})
    facts_for(gw)
    assert gw.requested == [f"{S}/robots.txt"] + listed[:tl.MAX_ROOT_TRIES]


# TL-PV2 — is_person_path reads leniently: a URL the strict splitter refuses is still a person page

@pytest.mark.parametrize("url", [
    "https://acme.se/team/o'brien", "https://acme.se/team/anna svensson", "https://acme.se/team/anna^svensson",
    "/team/anna-svensson", "acme.se/team/anna-svensson", "//acme.se/team/anna-svensson",
    "https://acme.se/team/" + "a" * 300, "https://acme.se/te​am/x", "https://acme.se/People/Anna%20S",
    "https://acme.se\\medarbetare\\anna", "https://acme.se/x?y=<b>/team", "linkedin.com/in/anna-exempel",
    "https://acme.se/@annaexempel", "https://acme.se/x/~anna", "https://acme.se/" + "s/" * 400 + "team/anna",
    "instagram.com/some.handle", "//x.com/some_handle", "https://www.tiktok.com/@some.handle/video/1 2",
])
def test_is_person_path_does_not_fail_open_on_a_url_the_strict_splitter_refuses(url):
    assert is_person_path(url) is True


@pytest.mark.parametrize("url", [
    "", "not a url", "https://acme.se/pricing", "https://acme.se/o'brien-consulting", "/pricing/" + "a" * 300,
    "https://acme.se/team-building-workshops", "https://team.acme.se/pricing", "https://acme.se/no/priser",
])
def test_is_person_path_still_says_no_to_a_page_that_is_not_one(url):
    assert is_person_path(url) is False


# TL-P3 — the person table lacked the singular and Nordic forms

@pytest.mark.parametrize("word", ["employee", "person", "persons", "personer", "anstallda", "ansatt", "medarbejder",
                                  "medarbeider", "profil", "profiler", "advokat", "advokater", "jurist", "jurister",
                                  "lawyer", "lawyers", "attorney", "attorneys", "colleagues", "kollegor", "consultant"])
def test_the_person_table_covers_the_singular_and_nordic_forms(word):
    assert is_person_path(f"{S}/{word}/anna-exempel") and is_person_path(f"{S}/{word}")
    assert classify_path(f"{S}/{word}/pricing") is None
    gw = FakeGateway({f"{S}/sitemap.xml": index((f"{S}/{word}-sitemap.xml", "2026-09-20")),
                      f"{S}/{word}-sitemap.xml": urlset(_at("/pricing", day="2026-08-01"))})
    facts_for(gw)
    assert f"{S}/{word}-sitemap.xml" not in gw.requested


def test_an_accented_person_word_is_folded_before_it_is_compared():
    assert is_person_path(f"{S}/anst%C3%A4llda/anna") and is_person_path(f"{S}/Medarbejdere/anna")


# TL-P4 — a site that refused Phiuto is reported as blocked; the Archive is not a way round its refusal

CDX_SITE = [["original", "timestamp"], ["https://fjordtech.example/", "20150101000000"],
            ["https://fjordtech.example/pricing", "20260503120000"]]


def _refusal(url: str, outcome: str) -> FetchResult:
    return FetchResult(url=url, final_url=url, status=0, outcome=outcome, detail=outcome, fetched_at=FETCHED)


@pytest.mark.parametrize("outcome", ["robots_refused", "blocked"])
def test_a_site_that_refused_phiuto_gets_no_archive_facts(outcome):
    api, seen = cdx_client(lambda r: httpx.Response(200, json=CDX_SITE))
    gw = FakeGateway({f"{S}/robots.txt": _refusal(f"{S}/robots.txt", outcome),
                      f"{S}/sitemap.xml": _refusal(f"{S}/sitemap.xml", outcome)})
    facts = facts_for(gw, api=api, wayback=True)
    assert facts.events == [] and timeline_signals(facts, now=NOW) == []
    (row,) = cdx_rows(facts)
    assert row.meta["site_refused"] is True
    assert not [r for r in facts.sources if r.kind == "hit"]


def test_a_site_that_merely_has_no_sitemap_keeps_its_archive_facts():
    api, _ = cdx_client(lambda r: httpx.Response(200, json=CDX_SITE))
    facts = facts_for(FakeGateway(), api=api, wayback=True)                       # both 404
    assert [e.source for e in facts.events] == ["archive"]
    assert "site_refused" not in cdx_rows(facts)[0].meta


def test_a_blocked_file_drops_the_archive_facts_but_keeps_what_the_sitemap_files_that_answered_said():
    api, _ = cdx_client(lambda r: httpx.Response(200, json=CDX_SITE))
    gw = FakeGateway({f"{S}/robots.txt": _robots(f"{S}/sitemap_index.xml"),
                      f"{S}/sitemap_index.xml": index((f"{S}/page-sitemap.xml", "2026-09-20"),
                                                      (f"{S}/landing-sitemap.xml", "2026-09-19")),
                      f"{S}/page-sitemap.xml": urlset(OLD, _at("/pricing", day="2026-08-01")),
                      f"{S}/landing-sitemap.xml": _refusal(f"{S}/landing-sitemap.xml", "blocked")})
    facts = facts_for(gw, api=api, wayback=True)
    assert {e.source for e in facts.events} == {"sitemap"} and "pricing" in by_class(facts)
    assert cdx_rows(facts)[0].meta["site_refused"] is True


def test_the_lenient_and_file_helpers_never_raise_on_broken_strings():
    import random
    rng = random.Random(11)
    pool = ["\ud800", "\udfff", "%ED%A0%80", "é", "%", "/", "\\", "@", "..", "a", "team", "sitemap", "no", "x" * 40, "‮",
            "?", "#", " ", ":", "//", "http:", "https://", "page=", "&", "=", "-", "_", "0", "９", "\x00", "​", "'", "<"]
    hosts, rules = frozenset({"fjordtech.example"}), tl.load_rules()
    for _ in range(3000):
        raw = "".join(rng.choice(pool) for _ in range(rng.randint(0, 14)))
        for text in (raw, f"{S}/{raw}", f"{S}/sitemap.xml?{raw}", "https://" + raw):
            assert isinstance(is_person_path(text), bool)
            tl._sitemap_file(text, hosts, rules, frozenset(), frozenset())
        tl._query_ok(raw, rules), tl._sitemap_shaped(f"{S}/{raw}.xml"), tl._digit_heavy(raw, raw)
    assert is_person_path(None) is False and is_person_path(b"/team") is False       # type: ignore[arg-type]
    entries = tuple((f"{S}/pricing", d) for d in (None, date(2026, 9, 29), date(2026, 9, 30), date(1995, 1, 1)))
    assert tl._scan_entries(entries, frozenset({"fjordtech.example"}), True, rules, NOW.date()).stamped == 0
    assert tl._scan_entries(entries, frozenset({"fjordtech.example"}), True, rules, None).stamped == 0


# ── final review round (2026-09-30): the evasions of REPORT.md replayed through the real entry points ─────────────────
#
# What a third party writes into this module's output is a URL (the sitemap's ``loc``, the Archive's ``original``) and the
# company's own host; every other string is Phiuto's table or template. The strings of the review (a name hidden by a hyphen,
# an invisible character, spaced letters; a phone or an address in an unusual layout; a name after ``%20``, ``%09``, ``%0a``)
# are planted where a site or the Archive could put them, and the JSON dump of EVERYTHING the entry points return (facts, the
# signals and their evidence, every provenance row through ``SourceRow.fields()``) is hunted for them.

EVASIONS = json.loads((FIX / "final_review_evasions.json").read_text(encoding="utf-8"))
NAME_VARIANTS = EVASIONS["names"]
CONTACT_VARIANTS = EVASIONS["contacts"]
URL_TAILS = EVASIONS["url_tails"]
HOST_VARIANTS = EVASIONS["hosts"]


def _fold(text: str) -> str:
    """What a reader takes from ``text``: compatibility forms folded, invisible and combining marks out, only letters and
    digits, in lower case — the review's own way of hunting a planted name."""
    s = unicodedata.normalize("NFKD", text)
    s = "".join(c for c in s if unicodedata.category(c) not in ("Cf", "Cc", "Mn"))
    return re.sub(r"[\W_]+", "", s.casefold())


def assert_nothing_planted(blob: str, *variants: str) -> None:
    """The dump holds neither a needle of the review (a name, a phone, a profile, an instruction), nor any variant string
    verbatim or folded."""
    folded = _fold(blob)
    for needle in EVASIONS["needles"]:
        assert needle not in folded, needle
    for variant in variants:
        assert variant not in blob, repr(variant)
        key = _fold(variant)
        assert len(key) < 6 or key not in folded, repr(variant)


def all_out(facts: TimelineFacts, signals=()) -> str:
    """Everything an entry point returns, as the engine could store it: facts, the rows through ``fields()``, signals."""
    return json.dumps({"facts": facts.model_dump(), "rows": [r.fields() | {"kind": r.kind} for r in facts.sources],
                       "signals": [s.model_dump(mode="json") for s in signals]}, ensure_ascii=False)


def golden_dump(facts: TimelineFacts, signals) -> dict:
    d = {"events": [e.model_dump() for e in facts.events], "sources": [dataclasses.asdict(r) for r in facts.sources],
         "signals": [s.model_dump(mode="json") for s in signals]}
    for e in d["events"]:
        if e["source"] == "archive":
            e["observed_at"] = "<now>"                      # the Archive rung stamps the wall clock
    for s in d["signals"]:
        for ev in s["evidence"]:
            if ev["url"].startswith("https://web.archive.org"):
                ev["fetched_at"] = "<now>"
    return json.loads(json.dumps(d, sort_keys=True, ensure_ascii=False))


def ordinary_runs() -> dict:
    """The three runs of the ordinary fixtures whose output ``golden_ordinary.json`` recorded BEFORE the second screen went
    in: the sitemap alone, the sitemap and a corroborated Archive answer, the Archive answer alone."""
    out = {}
    facts = facts_for(FakeGateway(site_pages()))
    out["sitemap_only"] = golden_dump(facts, timeline_signals(facts, now=NOW))
    pages = site_pages()
    pages[f"{S}/page-sitemap.xml"] = fx("page-sitemap.xml").replace(
        "</urlset>", f"<url><loc>{S}/integrations/zapier/</loc></url></urlset>")
    api, _ = cdx_client(cdx_fixture_handler)
    facts = facts_for(FakeGateway(pages), api=api, wayback=True)
    out["sitemap_and_archive"] = golden_dump(facts, timeline_signals(facts, now=NOW))
    api, _ = cdx_client(cdx_fixture_handler)
    facts = facts_for(FakeGateway(site_pages()), api=api, wayback=True)
    out["archive_uncorroborated"] = golden_dump(facts, timeline_signals(facts, now=NOW))
    return out


def test_the_ordinary_fixtures_still_produce_exactly_the_same_facts():
    """False positives: the second screen changes nothing for an honest site. The golden file was written from the module
    as it stood before the final review round; every event, row and signal is compared whole."""
    golden = json.loads((FIX / "golden_ordinary.json").read_text(encoding="utf-8"))
    got = ordinary_runs()
    assert set(got) == set(golden)
    for name in golden:
        assert got[name] == golden[name], name
    assert [len(golden[k]["events"]) for k in ("sitemap_only", "sitemap_and_archive")] == [11, 12]


def test_every_label_the_tables_can_build_passes_the_second_screen():
    """Phiuto's own label words need no screen; still, none of them may be one (a false positive would silently drop an
    honest event). Every market x kind, every language section and every vendor, spelled as ``_label`` spells it."""
    from phiuto.extras_types import screen_text

    rules = tl.load_rules()
    _, vendor_words = tl._vendor_names()
    names, _ = tl._vendor_names()
    labels = set()
    for market in rules.markets:
        for kind in ("market", "pricing", "trust", "careers", "changelog", "customers", "partners", "integrations"):
            labels.add(tl._label(PageClass(kind, market=market, root=True), "", rules))
    for locale in rules.languages:
        labels.add(tl._label(PageClass("market", market=rules.locales.get(locale, "NO"), root=True, locale=locale), "", rules))
    for vendor in names.values():
        labels.add(tl._label(PageClass("integrations", vendor="x", root=True), vendor, rules))
        labels.add(tl._label(PageClass("integrations", vendor="x", market="NO", root=True), vendor, rules))
    assert len(labels) > 200
    bad = sorted(label for label in labels if screen_text(label, vendor_words) != label)
    assert bad == []


# ── URLs that hide something once they are decoded ───────────────────────────


@pytest.mark.parametrize("tail", sorted(URL_TAILS), ids=sorted(URL_TAILS))
def test_a_url_that_hides_whitespace_or_a_control_once_decoded_is_neither_read_nor_returned(tail):
    """ws_url_fuzz.py: a link ``.../pricing Kestrel Marchetti``, ``.../pricing%20Kestrel%20Marchetti`` or one ending in an
    instruction is a page of the site that reads as a person or a command. It is refused wherever it comes from: the
    sitemap's ``loc``, the Archive's ``original``."""
    suffix = URL_TAILS[tail]
    base = facts_for(FakeGateway(site_pages()))
    rows = "".join(f"<url><loc>{xml_escape(S + path + suffix)}</loc><lastmod>2026-09-10</lastmod></url>"
                   for path in ("/pricing", "/no/priser", "/integrations/hubspot", "/integrations", "/no/", "/changelog"))
    pages = site_pages()
    pages[f"{S}/page-sitemap.xml"] = fx("page-sitemap.xml").replace("</urlset>", rows + "</urlset>")
    facts = facts_for(FakeGateway(pages))
    assert [e.model_dump() for e in facts.events] == [e.model_dump() for e in base.events]
    assert_nothing_planted(all_out(facts, timeline_signals(facts, now=NOW)), suffix)
    # the Archive says the same things about the same pages
    cdx = [["original", "timestamp"], [f"{S}/", "20150101000000"]] + [
        [S + path + suffix, "20260501120000"] for path in ("/pricing", "/integrations/hubspot/", "/no/", "/integrations/")]
    api, _ = cdx_client(lambda request: httpx.Response(200, json=cdx))
    archived = facts_for(listed_site("/pricing", "/no/", "/integrations/hubspot/"), api=api, wayback=True)
    assert not [e for e in archived.events if e.source == "archive"]
    assert_nothing_planted(all_out(archived, timeline_signals(archived, now=NOW)), suffix)


@pytest.mark.parametrize("tail", [t for t in sorted(URL_TAILS) if not t.startswith("literal_") and t != "ws_lt"
                                  and "entity" not in t and t not in ("pct00",)])
def test_clean_url_refuses_what_hides_once_it_is_decoded(tail):
    hosts = frozenset({"fjordtech.example"})
    assert tl._clean_url(f"{S}/pricing{URL_TAILS[tail]}", hosts) == ""
    assert tl._clean_url(f"{S}/pricing/x?y={URL_TAILS[tail]}", hosts, keep_query=True) == ""
    assert tl._clean_url(f"{S}/pricing", hosts) == f"{S}/pricing"


@pytest.mark.parametrize("url", [f"{S}/pricing", f"{S}/no/", f"{S}/integrations/hubspot/", f"{S}/no/100%25-priser",
                                 f"{S}/no/priser-%C3%A5", f"{S}/de/preise", f"{S}/fr-ca/tarifs", "https://www.fjordtech.example/"])
def test_clean_url_keeps_what_an_honest_site_lists(url):
    assert tl._clean_url(url, frozenset({"fjordtech.example", "www.fjordtech.example"})) == url
    assert not tl._hides(url)


def test_a_sitemap_file_whose_address_hides_something_is_a_gap_never_a_read():
    """A child file listed as ``sitemap-no.xml%20x`` is not opened; and because it could hold the Norwegian pages it is a gap,
    exactly as before: the section is not read as new on the pages that WERE read."""
    honest = urlset(OLD, NO_SECTION)
    plain = FakeGateway({f"{S}/sitemap_index.xml": index((f"{S}/page-sitemap.xml", "2026-09-20")),
                         f"{S}/page-sitemap.xml": honest, f"{S}/robots.txt": f"Sitemap: {S}/sitemap_index.xml\n"})
    assert "market/NO" in by_class(facts_for(plain))
    for hidden in ("%20x", "%09x", "%0ax", "%2520x", "%C2%A0x"):
        gw = FakeGateway({f"{S}/sitemap_index.xml": index((f"{S}/page-sitemap.xml", "2026-09-20"),
                                                          (f"{S}/sitemap-no.xml{hidden}", "2026-09-20")),
                          f"{S}/page-sitemap.xml": honest, f"{S}/robots.txt": f"Sitemap: {S}/sitemap_index.xml\n"})
        facts = facts_for(gw)
        assert not any("sitemap-no" in u for u in gw.requested), hidden
        assert "market/NO" not in by_class(facts), hidden                # a file that may hold Norway is unread: a gap
        assert "sitemap-no" not in all_out(facts), hidden


def test_a_redirect_that_lands_on_a_link_that_hides_something_is_not_read():
    for tail in ("%20Kestrel%20Marchetti", "%0aKestrel", "%E2%80%8BKestrel"):
        moved = FetchResult(url=f"{S}/sitemap.xml", final_url=f"{S}/sitemap.xml{tail}", status=200, outcome="ok",
                            html=fx("page-sitemap.xml"), fetched_at=FETCHED)
        facts = facts_for(FakeGateway({f"{S}/sitemap.xml": moved}))
        assert facts.events == [], tail
        assert_nothing_planted(all_out(facts), "Kestrel")


# ── names and contact details planted where the site or the Archive could put them ─────────────────────────────


def _plants() -> dict[str, str]:
    return {**{f"name_{k}": v for k, v in NAME_VARIANTS.items()}, **{f"contact_{k}": v for k, v in CONTACT_VARIANTS.items()}}


def test_planted_names_and_contact_details_never_leave_by_any_field_the_module_reads_or_ignores():
    """Every evasion string of the review, as a path segment, a query, a fragment, an image title, a news title and a robots.txt
    comment or ``Sitemap:`` tail: none reaches the facts, the rows or the signals, and the events are exactly the ones the
    honest site gives (the planted pages are dropped or only counted, never named)."""
    base_rows = facts_for(FakeGateway(site_pages()))
    plants = _plants()
    rows = []
    for i, (label, text) in enumerate(plants.items()):
        seg = quote(text, safe="")
        rows.append(f"<url><loc>{S}/no/{seg}</loc><lastmod>2026-08-2{i % 9}</lastmod></url>")
        rows.append(f"<url><loc>{S}/pricing/{seg}</loc><lastmod>2026-09-0{1 + i % 9}</lastmod></url>")
        rows.append(f"<url><loc>{S}/integrations/hubspot/{seg}?who={seg}#{seg}</loc><lastmod>2026-09-0{1 + i % 9}</lastmod></url>")
        rows.append(f"<url><loc>{S}/{seg}</loc><lastmod>2026-09-1{i % 9}</lastmod>"
                    f"<image:image xmlns:image='http://www.google.com/schemas/sitemap-image/1.1'><image:loc>{S}/i.png</image:loc>"
                    f"<image:title>{xml_escape(text)}</image:title><image:caption>{xml_escape(text)}</image:caption>"
                    f"</image:image><news:news xmlns:news='http://www.google.com/schemas/sitemap-news/0.9'>"
                    f"<news:title>{xml_escape(text)}</news:title></news:news></url>")
    # the planted pages are recent ones: the site's older pages keep their share (a section is read as new only on a site that
    # also dates pages before the window), so the honest events stand
    rows.extend(f"<url><loc>{S}/old/{i}</loc><lastmod>20{19 + i % 4}-0{1 + i % 9}-1{i % 9}</lastmod></url>" for i in range(60 + 12 * len(rows)))
    pages = site_pages()
    pages[f"{S}/page-sitemap.xml"] = fx("page-sitemap.xml").replace("</urlset>", "".join(rows) + "</urlset>")
    pages[f"{S}/robots.txt"] = fx("robots.txt") + "".join(
        f"# contact: {t}\nSitemap: {S}/sitemap_index.xml {t}\n" for t in list(plants.values())[:30] if "\n" not in t)
    gw = FakeGateway(pages)
    facts = facts_for(gw)
    signals = timeline_signals(facts, now=NOW)
    assert [(e.page_class, e.date, e.url) for e in facts.events if e.page_class == "market/NO"] == \
        [(e.page_class, e.date, e.url) for e in base_rows.events if e.page_class == "market/NO"]
    assert_nothing_planted(all_out(facts, signals) + json.dumps(gw.requested), *plants.values())


def test_planted_names_and_contact_details_in_the_archives_answer_never_leave():
    plants = _plants()
    cdx = [["original", "timestamp"], [f"{S}/", "20150101000000"], [f"{S}/integrations/zapier/", "20260503120000"]]
    for i, text in enumerate(plants.values()):
        for path in ("/no/", "/pricing/", "/integrations/", "/integrations/hubspot/"):
            cdx.append([f"{S}{path}{quote(text, safe='')}", f"2026060{1 + i % 9}120000"])
            cdx.append([f"{S}{path}?{text}".replace(" ", "%20"), f"2026060{1 + i % 9}120000"])
    api, _ = cdx_client(lambda request: httpx.Response(200, json=cdx))
    facts = facts_for(listed_site("/integrations/zapier/", "/no/"), api=api, wayback=True)
    # a query is never kept: ``/pricing/?who=...`` is the landing page ``/pricing/``, and that is all that can leave
    clean = {f"{S}/integrations/zapier/", f"{S}/no/", f"{S}/pricing/", f"{S}/integrations/", f"{S}/integrations/hubspot/"}
    archived = [e for e in facts.events if e.source == "archive"]
    assert archived and all(e.page_url in clean and e.url.endswith(e.page_url) for e in archived)
    assert_nothing_planted(all_out(facts, timeline_signals(facts, now=NOW)), *plants.values())


@pytest.mark.parametrize("label", sorted(HOST_VARIANTS), ids=sorted(HOST_VARIANTS))
def test_a_host_that_reads_as_a_persons_is_never_read_asked_or_returned(label):
    """persondomain.py: a company whose own host spells a person (``anders-karlsson``, ``andy-karlsson``, ``4nders-k4rlsson``,
    ``anders.karlsson``) is not read: no sitemap request, no Archive question, no event, no row."""
    host = HOST_VARIANTS[label]
    known = frozenset({"kestrel", "marchetti"}) if label == "rare_known" else frozenset()
    api, seen = cdx_client(lambda request: httpx.Response(200, json=[]))
    gw = FakeGateway({f"https://{host}/sitemap.xml": urlset(OLD, NO_SECTION)})
    facts = run(timeline_facts(gw, host, website=f"https://{host}/", api=api, wayback=True, now=NOW, home_market="SE",
                               known=known))
    assert facts.events == [] and facts.sources == [] and gw.requested == [] and seen == []
    assert timeline_signals(facts, now=NOW) == []


@pytest.mark.parametrize("host", ["fjordtech.example", "www.fjordtech.example", "acme-bygg.wixsite.com", "hallsta-verkstad.example",
                                  "mats-bygg.example", "nordic-quality-systems.example", "fjord-tech.example"])
def test_an_ordinary_company_host_is_still_read(host):
    """False positives of the host screen: a brand, a trade and a place are not a person."""
    assert tl._site(host, f"https://{host}/") is not None


# ── the signals, and facts that were stored or built by hand ─────────────────


def _event(**kw) -> TimelineEvent:
    base = dict(date="2026-09-01", page_class="market/NO", kind="market", market="NO", label="Norwegian section",
                url=f"{S}/no/", page_url=f"{S}/no/", source="sitemap", basis="the site's own sitemap dates this page to 2026-09-01",
                detail="", is_new=True, pages=4, age_days=28, observed_at=FETCHED)
    return TimelineEvent(**{**base, **kw})


def test_a_clean_hand_built_event_makes_its_signal():
    assert len(timeline_signals(TimelineFacts(events=[_event()]), now=NOW)) == 1


@pytest.mark.parametrize("key", sorted(_plants()), ids=sorted(_plants()))
def test_a_hand_built_event_with_a_planted_label_makes_no_signal(key):
    text = _plants()[key]
    assert timeline_signals(TimelineFacts(events=[_event(label=f"{text} Norwegian section")]), now=NOW) == []
    assert timeline_signals(TimelineFacts(events=[_event(label=text)]), now=NOW) == []


@pytest.mark.parametrize("tail", sorted(URL_TAILS), ids=sorted(URL_TAILS))
def test_a_hand_built_event_with_a_link_that_hides_something_makes_no_signal(tail):
    url = f"{S}/no/{URL_TAILS[tail]}"
    signals = timeline_signals(TimelineFacts(events=[_event(url=url, page_url=url)]), now=NOW)
    assert signals == []


@pytest.mark.parametrize("url", ["mailto:anders@gmail.com", "tel:+46701234567", "javascript:alert(1)", "data:text/html,<b>x</b>",
                                 f"{S}/no/anders.karlsson@gmail.com", f"{S}/no/?tel=%2B46701234567", f"{S}/no/anders-karlsson",
                                 f"{S}/no/andy-karlsson", "https://www.linkedin.com/in/anders-karlsson", f"{S}/in/anders-karlsson"])
def test_a_hand_built_event_with_a_contact_or_person_link_makes_no_signal(url):
    assert timeline_signals(TimelineFacts(events=[_event(url=url, page_url=url)]), now=NOW) == []


def test_a_known_name_in_a_link_makes_no_signal_and_no_event():
    url = f"{S}/no/kestrel-marchetti"
    assert timeline_signals(TimelineFacts(events=[_event(url=url, page_url=url)]), now=NOW, known=frozenset({"kestrel"})) == []
    assert len(timeline_signals(TimelineFacts(events=[_event()]), now=NOW, known=frozenset({"kestrel"}))) == 1


def test_a_gateway_timestamp_is_a_time_or_nothing():
    """The one string of a fetch that is carried into a fact is the gateway's ``fetched_at``: an ISO timestamp or empty."""
    for stamp in ("Anders Karlsson", "anders.karlsson@gmail.com", "+46 70 123 45 67", "2026-09-29", "2026-09-29T11:59:00+00:00 Anders",
                  "2026-09-29T11:59:00\u202e", ""):
        pages = {f"{S}/sitemap.xml": FetchResult(url=f"{S}/sitemap.xml", final_url=f"{S}/sitemap.xml", status=200, outcome="ok",
                                                 content_type="application/xml", html=urlset(OLD, NO_SECTION), fetched_at=stamp)}
        facts = facts_for(FakeGateway(pages))
        assert by_class(facts)["market/NO"].observed_at == ""
        signals = timeline_signals(facts, now=NOW)
        assert signals and all(ev.fetched_at == "" for s in signals for ev in s.evidence)
        if stamp:
            assert_nothing_planted(all_out(facts, signals), stamp)
    good = FetchResult(url=f"{S}/sitemap.xml", final_url=f"{S}/sitemap.xml", status=200, outcome="ok", content_type="application/xml",
                       html=urlset(OLD, NO_SECTION), fetched_at="2026-09-29T11:59:00+00:00")
    assert by_class(facts_for(FakeGateway({f"{S}/sitemap.xml": good})))["market/NO"].observed_at == "2026-09-29T11:59:00+00:00"


def test_the_second_screen_is_idempotent_on_the_urls_it_lets_through():
    facts = facts_for(FakeGateway(site_pages()))
    assert facts.events
    for e in facts.events:
        assert tl._shown_url(e.url, frozenset(), frozenset()) and tl._shown_url(e.page_url, frozenset(), frozenset())
        assert tl._event_shown(e, frozenset(), frozenset())
    assert all(tl._row_url(r.url, frozenset(), frozenset()) == r.url for r in facts.sources)


def test_row_urls_are_cut_or_dropped_never_repeated_when_they_hide_or_name_someone():
    known = frozenset({"kestrel", "marchetti"})
    assert tl._row_url(f"{S}/sitemap.xml", known, frozenset()) == f"{S}/sitemap.xml"
    assert tl._row_url(f"{S}/robots.txt", frozenset(), frozenset()) == f"{S}/robots.txt"
    assert tl._row_url(f"{S}/no/kestrel-marchetti", known, frozenset()) == f"{S}/"       # cut to its host, as before
    for tail in ("%20Kestrel", "%0aKestrel", "%E2%80%8BKestrel", " Kestrel"):
        assert tl._row_url(f"{S}/sitemap.xml{tail}", frozenset(), frozenset()) == "", tail


@pytest.mark.parametrize("change", [
    {"page_class": "integrations/anders-karlsson"}, {"page_class": "market/NO Anders Karlsson"}, {"page_class": "anders-karlsson"},
    {"page_class": "pricing:NO/x"}, {"kind": "anders"}, {"market": "Anders"}, {"market": "NORW"}, {"label": ""},
    {"label": "Norwegian section​"}, {"label": "Norwegian section anders@gmail.com"}, {"label": "Anders Karlsson section"},
    {"url": f"{S}/no/ Kestrel"}, {"page_url": f"{S}/no/%20Kestrel"}, {"observed_at": "Anders Karlsson"},
])
def test_an_event_that_is_not_phiutos_words_and_clean_links_is_not_shown(change):
    assert tl._event_shown(_event(), frozenset(), frozenset())
    assert not tl._event_shown(_event(**change), frozenset(), frozenset())


def test_the_last_gate_holds_when_a_table_entry_is_edited_badly(monkeypatch):
    """A vendor's name is Phiuto's own word, and a table can be edited: a name with an invisible character in it, or a contact
    detail, is a label no event may carry. The gate reads the finished label."""
    rows = f"<url><loc>{S}/integrations/zapier</loc><lastmod>2026-09-01</lastmod></url>" \
           f"<url><loc>{S}/integrations/hubspot</loc><lastmod>2026-09-02</lastmod></url>"
    pages = {f"{S}/sitemap.xml": f"<urlset>{rows}</urlset>"}
    assert set(by_class(facts_for(FakeGateway(pages)))) == {"integrations/zapier", "integrations/hubspot"}
    from phiuto import namesafe

    for bad in ("Zap​ier", "Zapier ‮", "Zapier anders.karlsson@gmail.com", "Zapier 070 - 123 45 67", "Zapier͏"):
        monkeypatch.setattr(tl, "_vendor_names", lambda bad=bad: ({"zapier": bad, "hubspot": "HubSpot"}, namesafe.allow_set(bad, "HubSpot")))
        facts = facts_for(FakeGateway(pages))
        assert set(by_class(facts)) == {"integrations/hubspot"}, bad
        assert_nothing_planted(all_out(facts), bad)


# ── a surname-first slug (independent verifier, 2026-09-30): ``extras_types.slug_names_someone`` ─────────────────────────
# ``karlsson.anders`` and ``karlsson-anders-1234`` passed ``_shown_url`` and ``_row_url`` (``namesafe.safe_url`` reads a
# given-first slug of lower-case words only) while the pair is withheld as TEXT. Through ``timeline_facts`` no such URL is
# built today (an event is a landing page, a sitemap file must be made of sitemap words): these are the last gates, tried
# on hand-built events and on the functions themselves, and on a redirect.

_SURNAME_FIRST_TAILS = ["karlsson.anders", "karlsson-anders-1234", "karlsson_anders", "karlsson+anders", "Karlsson-Anders",
                        "karlsson.anders.1234", "karlsson1anders", "2026/09/karlsson-anders-1234"]


@pytest.mark.parametrize("tail", _SURNAME_FIRST_TAILS)
def test_a_surname_first_slug_is_not_shown_and_a_row_carries_the_site_only(tail):
    url = f"{S}/no/{tail}"
    assert not tl._shown_url(url, frozenset(), frozenset())
    assert tl._row_url(url, frozenset(), frozenset()) == f"{S}/"
    assert tl._row_url(f"{S}/sitemap.xml?x={tail}", frozenset(), frozenset()) == f"{S}/"


@pytest.mark.parametrize("tail", _SURNAME_FIRST_TAILS)
def test_a_hand_built_event_linking_a_surname_first_slug_makes_no_signal_and_leaves_no_name(tail):
    url = f"{S}/no/{tail}"
    for change in ({"url": url}, {"page_url": url}, {"url": url, "page_url": url}):
        assert not tl._event_shown(_event(**change), frozenset(), frozenset())
        facts = TimelineFacts(events=[_event(**change)])
        signals = timeline_signals(facts, now=NOW)
        if "url" in change:     # a signal's evidence links the event's ``url``: no signal at all
            assert signals == []
        assert "karlsson" not in all_out(TimelineFacts(), signals).casefold()


@pytest.mark.parametrize("tail", _SURNAME_FIRST_TAILS)
def test_a_redirect_onto_a_surname_first_slug_is_not_read_and_nothing_returned_holds_the_name(tail):
    moved = FetchResult(url=f"{S}/sitemap.xml", final_url=f"{S}/nyheter/{tail}", status=200, outcome="ok",
                        html=fx("page-sitemap.xml"), fetched_at=FETCHED)
    facts = facts_for(FakeGateway({f"{S}/sitemap.xml": moved}))
    blob = dump_all(facts, timeline_signals(facts, now=NOW))
    assert facts.events == [] and "karlsson" not in blob and "anders" not in blob


@pytest.mark.parametrize("slug", ["samarbete-fjordverk", "senior-data-engineer", "kundtjanst", "pris", "lansering-av-ny-produkt",
                                  "tecknat-1234", "jobs/5001", "2026/09/ny-produkt"])
def test_an_ordinary_slug_is_shown_and_a_row_keeps_it(slug):
    url = f"{S}/no/{slug}"
    assert tl._shown_url(url, frozenset(), frozenset()) and tl._row_url(url, frozenset(), frozenset()) == url


def test_the_fixture_sites_urls_are_shown_unchanged_by_the_slug_reader(monkeypatch):
    facts = facts_for(FakeGateway(site_pages()))
    assert facts.events and facts.sources
    urls = [u for e in facts.events for u in (e.url, e.page_url)] + [r.url for r in facts.sources if r.url]
    assert all(tl._shown_url(u, frozenset(), frozenset()) for u in urls)
    monkeypatch.setattr(tl, "slug_names_someone", lambda *a, **k: False)
    assert dump_all(facts_for(FakeGateway(site_pages()))) == dump_all(facts)


def test_without_the_slug_reader_a_surname_first_slug_is_shown_so_these_tests_bite(monkeypatch):
    monkeypatch.setattr(tl, "slug_names_someone", lambda *a, **k: False)
    shown = [t for t in _SURNAME_FIRST_TAILS if tl._shown_url(f"{S}/no/{t}", frozenset(), frozenset())]
    assert "karlsson1anders" in shown, shown      # the other spellings the module's own title-cased reading already cuts
