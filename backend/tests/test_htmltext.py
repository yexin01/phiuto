from phiuto.htmltext import extract, find_orgnr, is_grounded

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


def test_a_two_letter_title_grounds_only_when_asked():
    # "VD" is Swedish for CEO. The default minimum would silently drop every one of them.
    assert not is_grounded("VD", "Olle Provsson — VD")
    assert is_grounded("VD", "Olle Provsson — VD", min_len=2)


def test_orgnr_needs_a_label_so_a_phone_number_is_never_mistaken_for_one():
    assert find_orgnr("Org.nr 556123-4567") == "556123-4567"
    assert find_orgnr("Organisationsnummer: 5561234567") == "556123-4567"
    assert find_orgnr("Ring 0701-234567 eller 556123-4567") == ""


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
