"""What a model may ask a tool to open (phiuto.shown): the addresses our own tools put in front of it.

The playbook's use of it is tested where the playbook is (tests/test_strategy.py, "cannot be steered"); these are
the rules themselves, on the spellings a hostile page would try.
"""

import pytest

from phiuto.shown import PLAIN_PATH_MAX, ShownUrls, address_key, host_of, plain_address

OWN = ["https://www.nordlys.example/", "upload-is-not-a-host"]


def _no_provider(*shown: str) -> ShownUrls:
    urls = ShownUrls(own_hosts=OWN[:1])
    urls.add(shown)
    return urls


def test_a_seller_host_is_always_open_and_a_stranger_is_not():
    urls = _no_provider()
    assert urls.refusal("https://nordlys.example/product?x=1") == ""                 # www. and the query do not matter here
    assert urls.refusal("HTTPS://NORDLYS.EXAMPLE/anything") == ""
    assert urls.refusal("https://evil.example/collect?d=secret").startswith("ERROR: that address is not on the seller's own site")


@pytest.mark.parametrize("url", [
    "https://nordlys.example.evil.example/",              # the seller's name as a prefix of somebody else's host
    "https://evil.example/?u=nordlys.example",             # …inside a query
    "https://evil.example/nordlys.example",                # …inside a path
    "https://nordlys.example@evil.example/",               # …as userinfo: the host is what follows the @
    "https://evil.example#@nordlys.example/",
    "https://evil.example\\.nordlys.example/",             # a browser reads the backslash as a slash: host evil.example
    "https://nordlys.example\\@evil.example/",
    "https://sub.nordlys.example/",                        # a sub-domain is not the seller's host until a page links to it
    "javascript:alert(1)",
    "//evil.example/x",
    "",
])
def test_a_spelling_cannot_borrow_a_sellers_host(url):
    assert _no_provider().refusal(url) != ""


def test_an_address_a_tool_showed_is_open_however_it_is_spelled():
    urls = _no_provider("https://Association.example/members/", "https://www.jobs.example/p/1?id=7#top")
    for spelling in ("https://association.example/members", "http://www.association.example/members/",
                     "https://ASSOCIATION.example/members", "https://jobs.example/p/1?id=7"):
        assert urls.refusal(spelling) == "", spelling
    # a different address on the same host is another address: a query is a message
    for other in ("https://association.example/members?d=secret", "https://association.example/other",
                  "https://jobs.example/p/1?id=8", "https://jobs.example/p/1"):
        assert urls.refusal(other) != "", other


def test_with_the_providers_search_an_unshown_address_must_be_plain():
    urls = ShownUrls(own_hosts=OWN[:1], provider_search=True)
    assert urls.refusal("https://somewhere.example/report") == ""
    assert urls.refusal("https://somewhere.example/" + "a" * PLAIN_PATH_MAX) != ""          # a long path carries data too
    for leaky in ("https://somewhere.example/x?d=secret", "https://somewhere.example/x#secret"):
        refused = urls.refusal(leaky)
        assert refused.startswith("ERROR: that address is not on the seller's own site") and "must be plain" in refused
    urls.add(["https://somewhere.example/x?d=1"])
    assert urls.refusal("https://somewhere.example/x?d=1") == ""                            # shown, so open


def test_nothing_is_added_by_an_empty_address_and_the_subject_names_the_owner():
    urls = ShownUrls(subject="this company's site")
    urls.add(["", "   "])
    assert urls.refusal("") != "" and "this company's site" in urls.refusal("https://evil.example/")


def test_a_company_owns_every_host_of_its_registrable_domain_when_asked_to_and_only_then():
    """people.explore_for_person's rule (``own_sites``): the company's domain and everything under it, nothing else. The
    playbook's stricter one (``own_hosts``: exactly these hosts) is what a shared suffix needs."""
    urls = ShownUrls(own_sites=["acme.se"], subject="this company's site", hint="open the company's own pages.")
    assert urls.refusal("https://blog.acme.se/a?b=1") == "" and urls.refusal("https://www.acme.se/") == ""
    refused = urls.refusal("https://acme.se.evil.example/?d=secret")
    assert refused.startswith("ERROR: that address is not on this company's site") and refused.endswith("open the company's own pages.")
    assert urls.refusal("https://x.example?d=y.acme.se") != ""                  # a query is not the company's domain
    assert ShownUrls(own_hosts=["acme.se"]).refusal("https://blog.acme.se/") != ""
