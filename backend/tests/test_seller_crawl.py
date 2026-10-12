"""The seller's crawl in hosted/public mode reads the homepage and one click (``seller_crawl_pages`` is forced to 1 there,
so the Scrapling spider never runs). Review 2026-10-11 found it blind to three cheap things this closes:

* a homepage that links few pages (a menu behind a script) — the site's own sitemap, robots.txt's ``Sitemap:`` lines first;
* the pages that say WHO the seller serves (industries, who we serve, use cases) and who its partners are — kinds the
  vocabulary did not have, in the Nordic and larger European languages;
* the case studies one click below a customers page, where an ICP is best read.
"""

from __future__ import annotations

import asyncio
import urllib.robotparser
from pathlib import Path

import pytest

from phiuto.config import Settings
from phiuto.context import Ctx, classify_urls, site_map
from phiuto.gateway import FetchResult
from phiuto.htmltext import extract
from phiuto.understand import _case_links, _crawl_site

BODY = "<p>" + "Acme builds reporting software for manufacturers across the Nordics. " * 6 + "</p>"


def _result(url: str, html: str, ct: str = "text/html") -> FetchResult:
    return FetchResult(url=url, final_url=url, status=200, html=html, content_type=ct, fetched_at="2026-10-11T00:00:00Z")


def _page(url: str, links: list[str], extra: str = "") -> FetchResult:
    anchors = "".join(f'<a href="{href}">{text}</a>' for href, text in ((l, l.strip("/").split("/")[-1]) for l in links))
    return _result(url, f"<html><body><main>{BODY}{extra}</main>{anchors}</body></html>")


# ── the vocabulary ───────────────────────────────────────────────────────────


@pytest.mark.parametrize("path,kind", [
    ("/industries", "industries"), ("/who-we-serve", "industries"), ("/use-cases/finance", "industries"),
    ("/branscher/tillverkning", "industries"), ("/branchen", "industries"), ("/bransjer", "industries"),
    ("/toimialat", "industries"), ("/secteurs", "industries"), ("/sectores", "industries"),
    ("/partners", "partners"), ("/integrations", "partners"), ("/integrationer", "partners"),
    ("/partenaires", "partners"), ("/kumppanit", "partners"),
])
def test_the_new_kinds_are_recognised_in_a_url_path(path, kind):
    assert kind in classify_urls([f"https://acme.se{path}"], "acme.se")


def test_the_new_kinds_are_recognised_from_a_links_words_too():
    page = extract('<a href="/vad-vi-gor">Industries</a><a href="/x">Partners</a>', "https://acme.se/")
    smap = site_map(page)
    assert smap["industries"] == ["https://acme.se/vad-vi-gor"] and smap["partners"] == ["https://acme.se/x"]


def test_a_candidates_readers_are_unaffected_by_the_new_kinds():
    # the pages a candidate's assessment asks for are named kinds; two more keys in the map change none of them
    page = extract('<a href="/team">Team</a><a href="/industries">Industries</a>', "https://acme.se/")
    smap = site_map(page)
    assert smap["team"] == ["https://acme.se/team"] and smap["customers"] == []


# ── the gateway hands on robots.txt's Sitemap lines ──────────────────────────


def test_the_gateway_hands_on_the_sitemap_lines_it_has_read(tmp_path: Path):
    from phiuto.engine import make_gateway
    from phiuto.store import Store

    settings = Settings(offline=True, data_dir=tmp_path, per_domain_interval_s=0.0)
    gateway = make_gateway(settings, Store(settings.db_path))
    parser = urllib.robotparser.RobotFileParser()
    parser.parse(["User-agent: *", "Disallow: /private", "Sitemap: https://acme.se/sitemap_index.xml",
                  "Sitemap: ftp://acme.se/not-http.xml", "Sitemap: https://cdn.example/other.xml"])
    gateway._robots["https://acme.se"] = parser
    gateway._robots["https://quiet.se"] = None                    # a host that published no rules
    assert gateway.robots_sitemaps("https://acme.se/anything") == ["https://acme.se/sitemap_index.xml",
                                                                    "https://cdn.example/other.xml"]
    assert gateway.robots_sitemaps("https://quiet.se/") == [] and gateway.robots_sitemaps("https://unread.se/") == []


# ── the crawl ────────────────────────────────────────────────────────────────


class FakeGateway:
    def __init__(self, pages: dict[str, FetchResult], sitemaps: list[str] | None = None) -> None:
        self.pages, self.sitemaps, self.fetched = pages, sitemaps or [], []
        self.scraper = None

    async def fetch(self, url: str, **_kw) -> FetchResult:
        self.fetched.append(url)
        return self.pages.get(url, FetchResult(url=url, final_url=url, status=404, outcome="error"))

    def robots_sitemaps(self, url: str) -> list[str]:
        return list(self.sitemaps)


def _ctx(tmp_path: Path, gateway: FakeGateway) -> Ctx:
    return Ctx(run_id="r", s=Settings(offline=True, data_dir=tmp_path, seller_crawl_pages=1), store=None,  # type: ignore[arg-type]
               gw=gateway, llm=None)  # type: ignore[arg-type]


def _urlset(*locs: str) -> str:
    return ('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            + "".join(f"<url><loc>{loc}</loc></url>" for loc in locs) + "</urlset>")


def test_a_homepage_that_links_nothing_is_supplemented_by_robots_sitemap_lines(tmp_path: Path):
    home = _page("https://acme.se/", [])
    gateway = FakeGateway({
        "https://acme.se/": home,
        "https://acme.se/sitemap-main.xml": _result("https://acme.se/sitemap-main.xml", _urlset(
            "https://acme.se/produkter", "https://acme.se/kunder", "https://acme.se/branscher", "https://acme.se/om-oss",
            "https://acme.se/kontakt", "https://other.example/produkter"), "application/xml"),
        "https://acme.se/produkter": _page("https://acme.se/produkter", []),
        "https://acme.se/kunder": _page("https://acme.se/kunder", []),
        "https://acme.se/branscher": _page("https://acme.se/branscher", []),
        "https://acme.se/om-oss": _page("https://acme.se/om-oss", []),
    }, sitemaps=["https://acme.se/sitemap-main.xml", "https://evil.example/sitemap.xml"])
    pages = asyncio.run(_crawl_site(_ctx(tmp_path, gateway), "https://acme.se/"))
    urls = {p.final_url for p in pages}
    assert {"https://acme.se/produkter", "https://acme.se/kunder", "https://acme.se/branscher",
            "https://acme.se/om-oss"} <= urls
    assert "https://evil.example/sitemap.xml" not in gateway.fetched            # another site's file is never asked for
    assert "https://other.example/produkter" not in gateway.fetched
    assert "https://acme.se/sitemap.xml" in gateway.fetched                      # the conventional place is tried as well


def test_a_homepage_that_links_enough_pages_does_not_read_the_sitemap(tmp_path: Path):
    home = _page("https://acme.se/", ["/produkter", "/kunder", "/om-oss"])
    gateway = FakeGateway({"https://acme.se/": home, "https://acme.se/produkter": _page("https://acme.se/produkter", []),
                           "https://acme.se/kunder": _page("https://acme.se/kunder", []),
                           "https://acme.se/om-oss": _page("https://acme.se/om-oss", [])})
    asyncio.run(_crawl_site(_ctx(tmp_path, gateway), "https://acme.se/"))
    assert "https://acme.se/sitemap.xml" not in gateway.fetched


def test_a_sitemap_index_is_followed_one_level_and_its_pages_file_first(tmp_path: Path):
    home = _page("https://acme.se/", [])
    gateway = FakeGateway({
        "https://acme.se/": home,
        "https://acme.se/sitemap.xml": _result("https://acme.se/sitemap.xml", _urlset(
            "https://acme.se/post-sitemap.xml", "https://acme.se/category-sitemap.xml", "https://acme.se/page-sitemap.xml",
            "https://acme.se/author-sitemap.xml"), "application/xml"),
        "https://acme.se/page-sitemap.xml": _result("https://acme.se/page-sitemap.xml", _urlset(
            "https://acme.se/products", "https://acme.se/customers", "https://acme.se/about"), "application/xml"),
        "https://acme.se/products": _page("https://acme.se/products", []),
    })
    pages = asyncio.run(_crawl_site(_ctx(tmp_path, gateway), "https://acme.se/"))
    assert "https://acme.se/products" in {p.final_url for p in pages}
    assert gateway.fetched.index("https://acme.se/page-sitemap.xml") < gateway.fetched.index("https://acme.se/post-sitemap.xml")


def test_the_case_studies_below_a_customers_page_are_read_up_to_a_bound(tmp_path: Path):
    cases = [f"/customers/case-{i}" for i in range(6)]
    pages = {"https://acme.se/": _page("https://acme.se/", ["/customers", "/products", "/about"]),
             "https://acme.se/customers": _page("https://acme.se/customers", ["/customers", *cases]),
             "https://acme.se/products": _page("https://acme.se/products", []),
             "https://acme.se/about": _page("https://acme.se/about", [])}
    pages.update({f"https://acme.se{c}": _page(f"https://acme.se{c}", []) for c in cases})
    gateway = FakeGateway(pages)
    read = asyncio.run(_crawl_site(_ctx(tmp_path, gateway), "https://acme.se/"))
    deeper = [p.final_url for p in read if "/customers/case-" in p.final_url]
    assert len(deeper) == 3 and deeper == [f"https://acme.se{c}" for c in cases[:3]]


def test_case_links_ignore_pages_that_are_not_customers_pages_and_pages_already_seen():
    about = _page("https://acme.se/about", ["/customers/x"])
    index = _page("https://acme.se/customers", ["/customers/a", "/customers/b"])
    seen = {"https://acme.se/customers/a"}
    from phiuto.urls import normalise_url
    seen = {normalise_url(u) for u in seen}
    assert _case_links([about, index], ["https://acme.se/customers"], seen) == ["https://acme.se/customers/b"]


# ── "acme.com" for a site that lives at "www.acme.com" ───────────────────────


def _no_such_domain(url: str) -> FetchResult:
    return FetchResult(url=url, final_url=url, outcome="error", detail="the domain acme.com does not exist (DNS)")


def test_an_apex_with_no_dns_record_is_retried_once_as_www(tmp_path: Path):
    gateway = FakeGateway({"https://acme.com/": _no_such_domain("https://acme.com/"),
                           "https://www.acme.com/": _page("https://www.acme.com/", [])})
    pages = asyncio.run(_crawl_site(_ctx(tmp_path, gateway), "https://acme.com/"))
    assert pages[0].ok and pages[0].final_url == "https://www.acme.com/"
    assert gateway.fetched[:2] == ["https://acme.com/", "https://www.acme.com/"]


def test_the_www_retry_is_for_a_missing_domain_only_and_for_an_ordinary_name_only(tmp_path: Path):
    blocked = FetchResult(url="https://acme.com/", final_url="https://acme.com/", outcome="blocked", detail="bot wall")
    gateway = FakeGateway({"https://acme.com/": blocked, "https://www.acme.com/": _page("https://www.acme.com/", [])})
    assert not asyncio.run(_crawl_site(_ctx(tmp_path, gateway), "https://acme.com/"))[0].ok
    assert gateway.fetched == ["https://acme.com/"]                      # a refusal is an answer: no second address
    from phiuto.understand import _www_variant
    assert _www_variant("https://acme.com/x?y=1") == "https://www.acme.com/x?y=1"
    assert _www_variant("https://www.acme.com/") == "" and _www_variant("https://shop.acme.com/") == ""
    assert _www_variant("https://acme.com:8443/") == "https://www.acme.com:8443/"
