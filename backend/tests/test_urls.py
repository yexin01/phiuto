"""phiuto.urls — which page, which host, which site: the one home of URL and host identity.

Every function here used to be written two to four times with slightly different edges (``gateway``, ``models``,
``strategy``, ``people``, ``techdetect``, ``sitefacts``), and the sliced version of ``registrable_domain`` read the host
out of a ``?d=`` query — the shape an injected page uses to carry data to an address it composes.
"""

import ast
import inspect

import pytest

from phiuto import gateway, models, urls
from phiuto.urls import host_key, hostname, is_or_under, normalise_url, page_key, registrable_domain, same_site


# ── hostname: the host a fetch would connect to ──────────────────────────────

@pytest.mark.parametrize("raw, want", [
    ("https://www.Acme.SE/x?y=1#z", "www.acme.se"),
    ("acme.se", "acme.se"),                                        # a bare host is a host
    ("acme.se:8080/path", "acme.se"),                              # …with a port, and a path
    ("https://acme.se.:443/", "acme.se"),                          # a trailing dot is the same host
    ("https://user:pw@acme.se/", "acme.se"),
    ("https://good.example@evil.example/", "evil.example"),        # what is BEFORE the @ is not the host
    ("https://good.example:80@evil.example/", "evil.example"),
    ("https://evil.example#@good.example/", "evil.example"),
    ("https://x.example?d=y.acme.example", "x.example"),           # a query is not a host
    ("https://x.example#.acme.example", "x.example"),
    ("http://[2001:db8::1]:8080/a", "2001:db8::1"), ("http://[::1]/", "::1"),      # an IPv6 literal, without brackets
    ("http://127.0.0.1:3000/", "127.0.0.1"),
    ("https://ÅRE.se/", "åre.se"),                                 # not folded to ASCII: that is host_key's job
    ("", ""), ("   ", ""), (None, ""), ("http://", ""), ("http://[bad", ""), ("https://[::1", ""),
])
def test_hostname_is_parsed_out_of_the_url_not_sliced(raw, want):
    assert hostname(raw) == want


# ── host_key: what two places are compared by ────────────────────────────────

@pytest.mark.parametrize("raw, want", [
    ("https://www.Acme.SE:8443/x", "acme.se"),
    ("WWW.ACME.SE", "acme.se"),
    ("https://ÅRE.se/", "xn--re-xia.se"), ("xn--re-xia.se", "xn--re-xia.se"),   # 'åre.se' and its punycode are one host
    ("https://évil.example/", "xn--vil-9la.example"),
    ("https://acme.se。", "acme.se"),                                             # an ideographic full stop is a dot
    ("upload://doc/name.pdf", ""),                                               # a document has no host
    ("", ""), ("http://[bad", ""),
])
def test_host_key_is_ascii_lower_case_with_no_port_or_www(raw, want):
    assert host_key(raw) == want


# ── registrable_domain ───────────────────────────────────────────────────────

@pytest.mark.parametrize("raw, want", [
    ("https://www.acme.se/x", "acme.se"), ("HTTP://ACME.SE", "acme.se"), ("acme.se", "acme.se"),
    ("https://a.b.acme.se/p", "acme.se"), ("acme.se:8080", "acme.se"), ("user@acme.se", "acme.se"),
    ("acme.co.uk", "acme.co.uk"), ("https://a.b.acme.co.uk/p", "acme.co.uk"), ("https://a.b.c.acme.com.au/", "acme.com.au"),
    ("acme.se.", "acme.se"), ("https://acme.se./p", "acme.se"), ("www.www.acme.se", "acme.se"),
    ("localhost", "localhost"), ("http://localhost:3000", "localhost"), ("127.0.0.1", "127.0.0.1"), ("", ""), ("   ", ""),
    ("http://[::1]:80/", "::1"),
])
def test_registrable_domain_groups_by_the_last_two_labels_and_a_few_known_pairs(raw, want):
    assert registrable_domain(raw) == want


@pytest.mark.parametrize("raw, want", [
    # the case B3 found: the sliced version read these as acme.example, so a page could make "its own site" the target
    ("https://x.example?d=y.acme.example", "x.example"),
    ("https://collect.attacker.example#.acme.example", "attacker.example"),
    ("https://collect.attacker.example?d=customer-list.acme.example", "attacker.example"),
    ("https://evil.example#@nordlys.example/", "evil.example"),
    ("https://nordlys.example@evil.example/", "evil.example"),
    ("https://x.acme.se?d=x.acme.se", "acme.se"),
])
def test_a_query_a_fragment_or_userinfo_never_becomes_the_domain(raw, want):
    assert registrable_domain(raw) == want


@pytest.mark.parametrize("url", [
    "https://ｌｉｎｋｅｄｉｎ.com/in/x", "https://www.ＬＩＮＫＥＤＩＮ.ＣＯＭ/in/x",          # full-width letters
    "https://linkedin。com/in/x", "https://linkedin．com/in/x", "https://linkedin｡com/in/x",  # the full stops IDNA reads as one
    "https://link\u00adedin.com/in/x", "https://face\u200bbook.com/x",                     # code points IDNA deletes
])
def test_a_deny_listed_host_is_refused_under_every_spelling_the_resolver_reads_as_it(url):
    """The resolver maps these onto the ASCII name before it looks it up (Python's idna codec, curl's IDNA — measured on
    2026-10-06: CONNECT linkedin.com:443); ``registrable_domain``, the deny-list's key, did not, so they passed."""
    with pytest.raises(gateway.GatewayRefused, match="deny-listed host: linkedin.com|deny-listed host: facebook.com"):
        gateway.check_url_shape(url)
    # the key itself, which also judges search results, list-page links and providers' rows before any fetch
    assert registrable_domain(url) in gateway.DENY_HOSTS


@pytest.mark.parametrize("url, domain", [
    ("https://www.acme.se/x", "acme.se"), ("https://xn--re-xia.se/", "åre.se"), ("https://ÅRE.se/", "åre.se"),
    ("https://straße.de/", "straße.de"),         # an IDNA 2003/2008 deviation stays as written: dnsfacts and timeline refuse it
    ("https://linkedın.com/", "linkedın.com"),   # a dotless ı is another name (xn--linkedn-wfb.com), not a spelling of this one
])
def test_an_ordinary_punycode_or_internationalised_host_reads_as_before_and_passes(url, domain):
    assert registrable_domain(url) == domain
    gateway.check_url_shape(url)


# ── same_site / is_or_under ──────────────────────────────────────────────────

def test_same_site_compares_registrable_domains_and_never_calls_two_nothings_the_same():
    assert same_site("https://acme.se/a", "https://www.acme.se/b") and same_site("shop.acme.se", "acme.se:443")
    assert not same_site("https://acme.se/", "https://acme.example/") and not same_site("https://acme.se/", "")
    assert not same_site("", "") and not same_site("http://[bad", "http://[bad")
    assert not same_site("https://acme.se/", "https://acme.se.evil.example/")


@pytest.mark.parametrize("host, domain, want", [
    ("hs-scripts.com", "hs-scripts.com", True), ("js.hs-scripts.com", "hs-scripts.com", True),
    ("evil-hs-scripts.com", "hs-scripts.com", False), ("hs-scripts.com.evil.example", "hs-scripts.com", False),
    ("com", "hs-scripts.com", False), ("", "hs-scripts.com", False), ("hs-scripts.com", "", False), ("", "", False),
])
def test_is_or_under_is_a_label_boundary_not_a_suffix(host, domain, want):
    assert is_or_under(host, domain) is want


# ── page_key / normalise_url ─────────────────────────────────────────────────

def test_one_page_however_it_is_spelled():
    spellings = ["https://www.Acme.se/team/", "http://acme.se/team", "acme.se/team#top", "HTTPS://ACME.SE/team/#x"]
    assert len({page_key(s) for s in spellings}) == 1
    assert page_key("https://acme.se/team?id=1") != page_key("https://acme.se/team")      # a query is another request
    assert page_key("https://acme.se/") == page_key("https://acme.se") == "acme.se"


@pytest.mark.parametrize("raw, want", [
    ("acme.se", "https://acme.se/"), ("  https://ACME.se/A#frag ", "https://acme.se/A"), ("http://acme.se", "http://acme.se/"),
    ("", ""), ("   ", ""),
])
def test_normalise_url_is_the_url_the_gateway_fetches(raw, want):
    assert normalise_url(raw) == want


@pytest.mark.parametrize("raw", [
    "[company website]", "https://[company website]", "www.acme.example]", "[acme.example]", "acme.example[1]",
    "[acme.example](https://acme.example)", "http://[bad", "http://acme.example:abc/", "http://acme.example:99999999/",
    "acme .example", "https://", "\u2100.example",
])
def test_what_is_no_address_is_empty_and_never_raises(raw):
    assert normalise_url(raw) == "" and page_key(raw) == ""


@pytest.mark.parametrize("written", ["åkeri.example", "müller-bau.example", "strøm.example", "shop.åkeri.example"])
def test_the_punycode_and_the_unicode_spelling_of_a_domain_are_one_company(written):
    punycode = urls.ascii_host(written)
    assert punycode != written and punycode.isascii()
    for read in (registrable_domain, urls.isolated_site):
        assert read(f"https://{punycode}/om") == read(written) and not read(punycode).startswith("xn--")
    # a key stored in either spelling knows both addresses as the company's own
    for key in (punycode, written):
        domain = urls.isolated_site(written)
        assert urls.on_company_site(f"https://{key}/", domain) and urls.on_company_site(written, urls.isolated_site(key))


@pytest.mark.parametrize("label", [
    "xn--strae-oqa.de",       # "straße": IDNA 2003 writes it back as "strasse", another name
    "xn--a.example", "xn--.example", "xn--ls8h.example",     # no punycode, nothing to read, a symbol
])
def test_a_punycode_label_that_does_not_write_back_to_itself_stays_as_it_is(label):
    assert registrable_domain(label) == label


# ── where the names live ─────────────────────────────────────────────────────

def test_the_old_locations_still_name_the_same_functions():
    """Moved 2026-09-29; modules another session is editing still import the old names until 2026-10-13."""
    assert gateway.normalise_url is urls.normalise_url and models.registrable_domain is urls.registrable_domain


def test_the_module_imports_nothing_from_the_package():
    """A leaf, so anything may import it — and it can never be part of a cycle."""
    tree = ast.parse(inspect.getsource(urls))
    assert not [n for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.level]
    # pathlib: the tenant platforms are a data file next to the module (config.py and most of the package import it anyway)
    assert {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} <= {"__future__", "urllib.parse", "pathlib"}


def test_ascii_host_does_not_spend_the_event_loop_on_a_label_no_dns_label_can_be():
    """A 2,000-character internationalised label went through Python's punycode codec, whose work grows with the square of
    the label (0.2 to 0.8 s a request, on the sign-up form that is read before any rate limit is charged) — to be refused at
    the end for being longer than 63. Such a label is left as written, which is what the codec's refusal returned."""
    import time

    host = "".join(chr(0x4E00 + i % 500) for i in range(2000)) + ".com"
    started = time.perf_counter()
    assert urls.ascii_host(host) == host
    assert time.perf_counter() - started < 0.05
    assert urls.ascii_host("bücher.example") == "xn--bcher-kva.example"      # a label that fits is still punycode


@pytest.mark.parametrize("platform", ["mystore.se", "quickbutik.com", "starweb.se", "company.site", "webs.com",
                                      "site123.me", "ueniweb.com", "blogspot.se"])
def test_two_firms_on_one_site_builder_are_two_companies(platform):
    alfa, beta = (urls.isolated_site(f"https://{name}.{platform}/kontakt") for name in ("alfa", "beta"))
    assert (alfa, beta) == (f"alfa.{platform}", f"beta.{platform}")
    assert not urls.on_company_site(f"https://beta.{platform}/", alfa)
