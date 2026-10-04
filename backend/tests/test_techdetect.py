"""``tech.detect`` from pages already fetched (docs/superpowers/specs/2026-09-24-phiuto-tech-sellers-
sweden-design.md, S0.6). Free, deterministic, no personal data — and a hostname that merely looks
like a vendor's is not the vendor."""

from phiuto.gateway import FetchResult
from phiuto.techdetect import load_rules, detect

FETCHED_AT = "2026-09-24T00:00:00+00:00"


def page(url: str, head: str = "", body: str = "") -> FetchResult:
    html = f"<html><head>{head}</head><body><main><p>Fiktivia Pumpar tillverkar pumpar.</p>{body}</main></body></html>"
    return FetchResult(url=url, final_url=url, html=html, fetched_at=FETCHED_AT)


def vendors(pages) -> dict[str, str]:
    return {d.vendor: d.kind for d in detect(pages)}


def test_a_vendor_is_read_from_a_script_the_page_loads():
    home = page("https://fiktivia.example/", '<script src="https://js.hs-scripts.com/123.js"></script>'
                                             '<script src="https://www.googletagmanager.com/gtm.js?id=X"></script>')
    found = detect([home])
    assert {d.vendor for d in found} == {"HubSpot", "Google Tag Manager"}
    hubspot = next(d for d in found if d.vendor == "HubSpot")
    # the basis names the rule's domain, never the page's host: a subdomain is the page's to write (C2)
    assert hubspot.kind == "script_host" and hubspot.basis == "script from hs-scripts.com"
    assert hubspot.url == "https://fiktivia.example/" and hubspot.category == "crm-marketing"


def test_a_lookalike_hostname_is_not_the_vendor():
    evil = page("https://fiktivia.example/", '<script src="https://evil-hs-scripts.com/x.js"></script>'
                                             '<script src="https://hs-scripts.com.evil.example/x.js"></script>')
    assert vendors([evil]) == {}


def test_a_recruiting_system_is_read_from_the_careers_link_and_a_cms_from_its_generator():
    home = page("https://fiktivia.example/", '<meta name="generator" content="WordPress 6.6.2">',
                '<a href="https://fiktivia.teamtailor.com/jobs">Lediga jobb</a>')
    assert vendors([home]) == {"WordPress": "generator", "Teamtailor": "link_host"}


def test_one_vendor_seen_twice_is_reported_once_at_its_strongest():
    linked = page("https://fiktivia.example/karriar", body='<a href="https://fiktivia.teamtailor.com/">Jobb</a>')
    loaded = page("https://fiktivia.example/", '<script src="https://scripts.teamtailor-cdn.com/w.js"></script>')
    found = detect([linked, loaded])
    assert [(d.vendor, d.kind) for d in found] == [("Teamtailor", "script_host")]


def test_a_page_that_did_not_load_contributes_nothing():
    failed = FetchResult(url="https://fiktivia.example/", final_url="https://fiktivia.example/", outcome="blocked")
    assert detect([failed]) == []


def test_every_rule_loads_names_a_category_and_matches_something():
    rules = load_rules()
    assert len(rules) >= 50
    names = [r.vendor for r in rules]
    assert len(names) == len(set(names))                       # one rule per vendor
    for r in rules:
        assert r.category and (r.script_hosts or r.link_hosts or r.script_path_tokens or r.generator_prefixes)
        for host in r.script_hosts + r.link_hosts:
            assert "/" not in host and ":" not in host and host == host.lower() and "." in host, (r.vendor, host)
    # the Nordic vendors the open fingerprint sets were found to miss (research, 2026-09-24)
    assert {"Upsales", "SuperOffice", "Apsis", "Teamtailor", "Varbi", "Sitevision", "Mynewsdesk"} <= set(names)


def test_the_strongest_sighting_wins_whichever_page_comes_first():
    linked = page("https://fiktivia.example/karriar", body='<a href="https://fiktivia.teamtailor.com/">Jobb</a>')
    loaded = page("https://fiktivia.example/", '<script src="https://scripts.teamtailor-cdn.com/w.js"></script>')
    for order in ([linked, loaded], [loaded, linked]):
        assert [(d.vendor, d.kind) for d in detect(order)] == [("Teamtailor", "script_host")]


def test_a_host_that_serves_several_products_is_not_read_as_one_of_them():
    """review 2026-09-24: googletagmanager.com also serves plain gtag.js; facebook.net also serves the
    page-plugin SDK; googlesyndication.com is AdSense — a publisher, not an advertiser."""
    gtag = page("https://fiktivia.example/", '<script src="https://www.googletagmanager.com/gtag/js?id=G-X"></script>')
    assert vendors([gtag]) == {"Google Analytics or Google tag": "script_path"}
    gtm = page("https://fiktivia.example/", '<script src="https://www.googletagmanager.com/gtm.js?id=GTM-X"></script>')
    assert "Google Tag Manager" in vendors([gtm])
    sdk = page("https://fiktivia.example/", '<script src="https://connect.facebook.net/sv_SE/sdk.js"></script>')
    assert "Meta Pixel" not in vendors([sdk])
    pixel = page("https://fiktivia.example/", '<script src="https://connect.facebook.net/en_US/fbevents.js"></script>')
    assert "Meta Pixel" in vendors([pixel])
    adsense = page("https://fiktivia.example/", '<script src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js"></script>')
    assert vendors([adsense]) == {"Google AdSense": "script_host"}
