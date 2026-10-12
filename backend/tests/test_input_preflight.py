"""A signed-in client's website meets the gateway's shape policy at the form, with the reason in words (review 2026-10-11),
and a site's ``Crawl-delay`` spaces our requests to it. A public visitor is still told one thing for every cause."""

from __future__ import annotations

import asyncio
import time

import pytest

from phiuto.api import bodies
from phiuto.api.errors import Problem
from phiuto.gateway import _DOMAIN_NEXT_SLOT, Gateway


@pytest.mark.parametrize("typed,fragment", [
    ("https://www.linkedin.com/company/acme", "social or professional network"),
    ("http://127.0.0.1/", "not an IP address"),
    ("https://10.1/", "not an IP address"),
    ("http://intranet.local/", "internal address"),
    ("https://acme.se:8081/", "standard web ports"),
    ("https://user:pw@acme.se/", "user name and password"),
])
def test_a_signed_in_client_is_told_which_rule_the_address_broke(typed, fragment):
    with pytest.raises(Problem) as refused:
        bodies.website_or_400(typed)
    assert refused.value.status_code == 400 and refused.value.code == "bad_website"
    assert fragment in refused.value.detail


@pytest.mark.parametrize("typed", ["https://www.linkedin.com/company/acme", "http://127.0.0.1/", "http://intranet.local/",
                                   "https://acme.se:8081/"])
def test_a_public_visitor_is_told_one_thing_whatever_the_cause(typed):
    with pytest.raises(Problem) as refused:
        bodies.website_or_400(typed, public=True)
    assert refused.value.code == "bad_website" and refused.value.detail == bodies.NOT_A_WEBSITE


def test_an_ordinary_address_passes_for_both():
    assert bodies.website_or_400("acme.se") == "https://acme.se/" == bodies.website_or_400("acme.se", public=True)


@pytest.mark.parametrize("typed,distinctive", [
    ("https://www.linkedin.com/company/zq9xk-widgets", ["zq9xk", "widgets", "company/"]),
    ("http://10.9.8.7/", ["10.9.8.7"]),
    ("http://zq9intranet.local/", ["zq9intranet"]),
    ("https://acme-zq9.se:8081/", ["zq9", "8081"]),
    ("https://nina:Zq9pass@acme.se/", ["nina", "zq9pass"]),   # guard:allow-secret (a made-up credential the form must refuse)
])
def test_the_answer_is_one_of_the_fixed_sentences_and_never_repeats_what_was_typed(typed, distinctive):
    with pytest.raises(Problem) as refused:
        bodies.website_or_400(typed)
    assert refused.value.detail in {sentence for _rule, sentence in bodies._SHAPE_SENTENCES}
    assert not [part for part in distinctive if part in refused.value.detail.lower()]


# ── Crawl-delay ──────────────────────────────────────────────────────────────


def _spaced(settings, store, host: str, robots: str | None) -> float:
    """Seconds after now that the NEXT request to ``host`` may go, once one has been taken. The fixture web skips
    politeness altogether (``trust_transport``), so it is switched back on for this one call; nothing sleeps for the
    first request to a host."""
    import urllib.robotparser

    _DOMAIN_NEXT_SLOT.clear()
    gateway = Gateway(settings, store, trust_transport=True)
    gateway._skip_dns = False
    if robots is not None:
        parser = urllib.robotparser.RobotFileParser()
        parser.parse(robots.splitlines())
        gateway._robots[f"https://{host}"] = parser
    started = time.monotonic()
    asyncio.run(gateway._politeness(f"https://{host}/"))
    return _DOMAIN_NEXT_SLOT[host] - started


def test_a_sites_crawl_delay_sets_the_spacing_of_the_next_request(settings, store):
    assert 3.5 <= _spaced(settings, store, "slowhost.example", "User-agent: *\nCrawl-delay: 4\n") <= 5.0


def test_a_crawl_delay_is_capped_and_a_site_without_one_keeps_our_own_spacing(settings, store):
    assert _spaced(settings, store, "greedy.example", "User-agent: *\nCrawl-delay: 3600\n") <= 11.0
    assert _spaced(settings, store, "plain.example", "User-agent: *\nDisallow: /x\n") <= settings.per_domain_interval_s + 0.5
    assert _spaced(settings, store, "unread.example", None) <= settings.per_domain_interval_s + 0.5
    assert _spaced(settings, store, "zero.example", "User-agent: *\nCrawl-delay: 0\n") <= settings.per_domain_interval_s + 0.5
