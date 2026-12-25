import time

import pytest

from phiuto.htmltext import decode_page, extract, find_orgnr, grounds_claim, is_grounded

HTML = """<html lang="sv-SE"><head><title> Acme  AB </title><style>.x{color:red}</style>
<script>var secret = "INVISIBLE";</script></head><body>
<nav><a href="/team">Team</a><a href="https://other.example/x#frag">Other</a></nav>
<main><h1>Acme AB</h1><p>Vi  tillverkar   pumpar.</p>
<a href="mailto:Info@Acme.example?subject=hi">mejla</a><a href="javascript:void(0)">x</a></main>
<footer>Org.nr 556123-4567 · Tel 0701-234567</footer></body></html>"""


def test_visible_text_excludes_script_and_style():
    page = extract(HTML, "https://acme.example/")
    assert "INVISIBLE" not in page.text and "color:red" not in page.text
    assert "Vi tillverkar pumpar." in page.text
    assert page.title == "Acme AB" and page.lang == "sv"


def test_main_text_drops_nav_and_footer_but_grounding_text_keeps_them():
    long_main = HTML.replace("<p>Vi  tillverkar   pumpar.</p>", "<p>" + "Vi tillverkar pumpar av hög kvalitet. " * 8 + "</p>")
    page = extract(long_main, "https://acme.example/")
    assert "Org.nr" in page.text and "Team" in page.text
    assert "Org.nr" not in page.main_text and "Team" not in page.main_text


def test_adjacent_inline_elements_do_not_glue_into_one_word():
    page = extract("<nav><a href='/a'>Team</a><a href='/b'>Other</a></nav><p><span>Karin Test</span><span>VD</span></p>", "https://x.example/")
    assert "TeamOther" not in page.text and "Karin Test VD" in page.text


def test_links_are_absolute_and_mailto_is_a_published_route_not_a_link():
    page = extract(HTML, "https://acme.example/")
    assert [l.url for l in page.links] == ["https://acme.example/team", "https://other.example/x"]
    assert page.emails == ["info@acme.example"]


def test_grounding_is_verbatim_modulo_whitespace_case_and_quotes():
    text = "Hon säger: “Vi  är 180\nanställda” — och växer."
    assert is_grounded('"vi är 180 anställda"', text)
    assert not is_grounded("Vi är 190 anställda", text)
    assert not is_grounded("", text) and not is_grounded("ab", text)


@pytest.mark.parametrize("dash", ["\u2010", "\u2011", "\u2012", "\u2013", "\u2014", "\u2212"])
def test_every_way_a_page_writes_a_hyphen_grounds_the_typed_one(dash):
    assert grounds_claim("We are a family-run machine shop", f"We are a family{dash}run machine shop in Lund.")
    assert grounds_claim("Temperatures from -20 to 40 degrees", f"Temperatures from {dash}20 to 40 degrees.")


def test_a_two_letter_title_grounds_only_when_asked():
    # "VD" is Swedish for CEO. The default minimum would silently drop every one of them.
    assert not is_grounded("VD", "Olle Provsson — VD")
    assert is_grounded("VD", "Olle Provsson — VD", min_len=2)


def test_orgnr_needs_a_label_so_a_phone_number_is_never_mistaken_for_one():
    assert find_orgnr("Org.nr 556123-4567") == "556123-4567"
    assert find_orgnr("Organisationsnummer: 5561234567") == "556123-4567"
    assert find_orgnr("Ring 0701-234567 eller 556123-4567") == ""


@pytest.mark.parametrize("text", [
    "Organisationsnr: 556012-5790", "Org-nr 556012-5790", "org.nr.: 556012 - 5790", "Organization number 5560125790",
    "Reg.nr 556012-5790", "Corporate identity number 556012-5790", "VAT: SE556012579001", "Momsreg.nr SE 556012-5790 01",
    "Org.nr: 556012-5791 (gammalt) Org.nr 556012-5790"])
def test_an_orgnr_is_read_under_every_label_swedish_sites_use(text):
    assert find_orgnr(text) == "556012-5790"


@pytest.mark.parametrize("text", [
    "VAT: 5560125790", "VAT: PL5560125790", "ABSE556012579001", "SE55601257900", "Org.nr 850101-1234", "Org.nr 912 345 678"])
def test_a_number_that_is_no_swedish_companys_is_not_taken_for_one(text):
    """Another country's ten-digit VAT number passes the check digit one time in ten, so only "SE…01" labels itself."""
    assert find_orgnr(text) == ""


@pytest.mark.parametrize("body, content_type, text", [
    ("Kök & bad – “hållbart”".encode("cp1252"), "text/html; charset=ISO-8859-1", "Kök & bad – “hållbart”"),
    (b'<meta charset="latin1">' + "’s Hertogenbosch".encode("cp1252"), "text/html", '<meta charset="latin1">’s Hertogenbosch'),
    ("Björn Åsén".encode("cp1252"), "text/html", "Björn Åsén"),                            # declares nothing, is not UTF-8
    ("Björn Åsén".encode(), "text/html", "Björn Åsén"),
    ("Gjuteriet i Åå".encode()[:-1], "text/html", "Gjuteriet i Å\N{REPLACEMENT CHARACTER}"),      # cut off at the size limit
    ("\ufeffBjörn".encode("utf-8"), "text/html; charset=iso-8859-1", "Björn"),              # a byte-order mark settles it
    ("Björn".encode("utf-16"), "text/html", "Björn"),
    ("Björn".encode(), "text/html; charset=no-such-thing", "Björn"),
    (b"\x81\x8d", "text/html; charset=windows-1252", "\N{REPLACEMENT CHARACTER}" * 2),
    # the other names the web has for the same encodings
    ("Мы строим мосты".encode("cp1251"), "text/html; charset=x-cp1251", "Мы строим мосты"),
    ("Zażółć gęślą jaźń".encode("iso8859-2"), "text/html; charset=Latin2", "Zażółć gęślą jaźń"),
    ("Zażółć".encode("iso8859-2"), "text/html; charset=ISO_8859-2", "Zażółć"),
    ("สวัสดี".encode("cp874"), "text/html; charset=TIS-620", "สวัสดี"),
    ("안녕하세요".encode("cp949"), "text/html; charset=ks_c_5601-1987", "안녕하세요"),
    ("Björn".encode("utf-16-le"), "text/html; charset=utf-16", "Björn"),
    ("<?xml version='1.0' encoding='windows-1251'?><p>Мы</p>".encode("cp1251"), "text/xml",
     "<?xml version='1.0' encoding='windows-1251'?><p>Мы</p>"),
])
def test_a_page_is_decoded_as_a_browser_would(body, content_type, text):
    assert decode_page(body, content_type) == text


@pytest.mark.parametrize("before", [
    '<script charset="ISO-8859-1" src="a.js"></script>', '<link href="https://f.example/css?family=X&charset=latin1">',
    "<!-- <meta charset=windows-1252> -->", '<meta charset="utf-16">'])
def test_only_the_pages_own_meta_names_its_encoding(before):
    """A script's, a stylesheet's or a comment's ``charset`` made "GÃ¶teborg" of a page that says it is UTF-8 — and one that
    is read as ASCII to be found is no UTF-16."""
    page = before + '<meta charset="utf-8"><p>Vi bygger bryggor i Göteborg</p>'
    assert decode_page(page.encode(), "text/html") == page


def test_a_page_cannot_name_a_codec_that_takes_minutes():
    """``bytes.decode("punycode")`` is quadratic: 14 s for 640 KB, minutes at the size limit, on the loop every run shares."""
    page = b"<meta charset=punycode>-" + b"9a" * 1_000_000
    started = time.perf_counter()
    assert decode_page(page, "text/html").startswith("<meta") and decode_page(page, "text/html; charset=Punycode")
    assert time.perf_counter() - started < 2


def test_finding_emails_is_linear_on_text_a_stranger_wrote():
    """A fetched page is hostile input and the server is one event loop for every client. The first
    pattern was quadratic: 40,000 address-characters with no "@" cost 3.8 s, a 2.5 MB page minutes."""
    import time

    from phiuto.htmltext import find_emails
    text = "Kontakt: Karin.Holm@hallsta-verkstad.example, VD. info@x.example; a+b@c.example."
    assert find_emails(text) == ["a+b@c.example", "info@x.example", "karin.holm@hallsta-verkstad.example"]
    started = time.perf_counter()
    assert find_emails("a" * 400_000) == [] and find_emails("x." * 200_000 + "@") == []
    assert time.perf_counter() - started < 1.0, "the e-mail pattern went quadratic again"
