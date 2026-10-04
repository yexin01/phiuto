"""Scrapling's Spider framework, for real, against a local multi-page site."""

import asyncio

from phiuto.crawl import crawl_site, link_priority
from tests.test_scraping_live import Site


def _site() -> Site:
    nav = '<a href="/customers">Customers</a><a href="/product">Product</a><a href="/blog/2021/old">Blog</a>' \
          '<a href="/private/admin">Admin</a><a href="https://elsewhere.example/x">Partner</a><a href="/brochure.pdf">PDF</a>'
    filler = "<p>" + "Nordlys hjälper tillverkande bolag att rapportera enligt CSRD utan konsult. " * 3 + "</p>"
    page = lambda body: (200, f"<html><body><nav>{nav}</nav><main>{body}{filler}</main></body></html>")   # noqa: E731
    return Site({
        "/": page("<h1>Nordlys</h1>"),
        "/customers": page('<h1>Customers</h1><a href="/customers/bergslagen-stal">Bergslagen Stål AB</a>'),
        "/customers/bergslagen-stal": page("<h1>Case: Bergslagen Stål AB cut reporting time by 60 percent</h1>"),
        "/product": page("<h1>Product</h1>"), "/blog/2021/old": page("<h1>Old post</h1>"),
        "/private/admin": page("<h1>SECRET ADMIN</h1>"),
        "/robots.txt": (200, "User-agent: *\nDisallow: /private\n"),
    })


def _crawl(site: Site, **kw):
    return asyncio.run(crawl_site(site.base + "/", "127.0.0.1", user_agent="PhiutoDemo/0.1 (test)", politeness_s=0.0, **kw))


def test_the_spider_reaches_the_case_study_two_clicks_deep():
    site = _site()
    try:
        pages = _crawl(site, max_pages=10, max_depth=2)
    finally:
        site.close()
    paths = {p["url"].split("127.0.0.1")[1].split(":", 1)[-1].lstrip("0123456789") for p in pages}
    assert "/customers/bergslagen-stal" in paths                    # the exclusion list lives two clicks down
    assert any("Bergslagen Stål AB cut reporting time" in p["html"] for p in pages)


def test_the_spider_obeys_robots_stays_on_the_domain_and_skips_binaries():
    site = _site()
    try:
        pages = _crawl(site, max_pages=10, max_depth=2)
        requested = site.paths()
    finally:
        site.close()
    assert "/private/admin" not in requested and not any("SECRET ADMIN" in p["html"] for p in pages)
    assert "/brochure.pdf" not in requested
    assert all("elsewhere.example" not in p["url"] for p in pages)


def test_the_spider_is_honest_about_who_it_is():
    site = _site()
    try:
        _crawl(site, max_pages=4)
        seen = [s for s in site.seen if s["path"] != "/robots.txt"]
    finally:
        site.close()
    assert seen and all(s["ua"].startswith("PhiutoDemo/") for s in seen)
    assert all("google.com" not in s["referer"] for s in seen)       # no spoofed search referer


def test_the_page_cap_and_the_depth_cap_both_hold():
    site = _site()
    try:
        assert len(_crawl(site, max_pages=2, max_depth=2)) == 2
        shallow = _crawl(site, max_pages=10, max_depth=1)
    finally:
        site.close()
    assert not any("bergslagen-stal" in p["url"] for p in shallow)   # depth 2 was not visited


def test_useful_pages_are_followed_before_the_blog_archive():
    assert link_priority("https://x.example/customers") > link_priority("https://x.example/product") \
        > link_priority("https://x.example/blog/2021/old-post") > link_priority("https://x.example/whatever/deep/page")


def test_the_seller_crawl_uses_the_spider_and_feeds_the_case_study_to_the_model(tmp_path):
    """End of the wiring: `crawl_seller` → gateway for the homepage → Scrapling Spider for the rest."""
    from phiuto.config import Settings
    from phiuto.context import Ctx
    from phiuto.offline import OfflineLLM
    from phiuto.store import Store
    from phiuto.understand import crawl_seller
    from tests.test_scraping_live import _gateway

    site = _site()
    settings = Settings(data_dir=tmp_path, per_domain_interval_s=0.0)
    store = Store(settings.db_path)
    store.create_run("r1", site.base, {})

    async def go():
        gw = _gateway(tmp_path)
        try:
            return await crawl_seller(Ctx(run_id="r1", s=settings, store=store, gw=gw, llm=OfflineLLM(settings, 1.0)), site.base + "/")
        finally:
            await gw.aclose()
    try:
        pages = asyncio.run(go())
    finally:
        site.close()
    assert pages[0].final_url.rstrip("/") == site.base and {p.tier for p in pages[1:]} == {"spider"}
    assert any("Bergslagen Stål AB cut reporting time" in p.page.text for p in pages)
    assert pages[1].final_url.endswith("/customers")               # the most useful page is ranked first for the model
    assert any(e["data"].get("method") == "spider" for e in store.events_after("r1", 0))
