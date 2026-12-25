"""Scrapling's parser features, on realistic markup: card grids, testimonials, other parties' and former staff's."""

import re

import pytest

from phiuto.dom import page_voices, people_cards, sitemap_urls

TITLE = re.compile(r"\b(hållbarhet\w*|vd|cfo|ceo|\w*chef|head of|manager|director|platschef)\b", re.I)

GRID = """<html><body><nav><a href="/">Hem</a></nav><main><h1>Ledning</h1>
<div class="team-grid">
  <div class="member"><img src="a.jpg"><h3>Karin Lindqvist-Testperson</h3><p class="role">Hållbarhetschef</p>
       <a href="mailto:karin.lindqvist@acme.example?subject=Hej">Mejla</a></div>
  <div class="member"><img src="b.jpg"><h3>Olle Provsson</h3><p class="role">VD</p><a href="mailto:olle@acme.example">Mejla</a></div>
  <div class="member"><img src="c.jpg"><h3>Maja von Exempel</h3><p class="role">CFO</p></div>
</div>
<div class="quote"><p>"Fantastiskt verktyg!"</p><h3>Kund Kundsson</h3><p class="role">VD, Annat Bolag AB</p></div>
</main></body></html>"""

LIST = ("<html><body><main><h1>Team</h1><ul><li>Karin Lindqvist-Testperson — Hållbarhetschef — "
        '<a href="mailto:karin@acme.example">karin@acme.example</a></li><li>Olle Provsson — VD</li></ul></main></body></html>')


def test_find_similar_reads_the_whole_grid_and_leaves_the_testimonial_out():
    cards = people_cards(GRID, "https://acme.example/team", TITLE)
    assert [(c.name, c.title) for c in cards] == [("Karin Lindqvist-Testperson", "Hållbarhetschef"),
                                                  ("Olle Provsson", "VD"), ("Maja von Exempel", "CFO")]
    assert "Kund Kundsson" not in {c.name for c in cards}     # same words, different structure


def test_an_address_belongs_to_a_person_only_through_their_own_card():
    cards = people_cards(GRID, "https://acme.example/team", TITLE)
    by_name = {c.name: c.email for c in cards}
    assert by_name == {"Karin Lindqvist-Testperson": "karin.lindqvist@acme.example",    # query string stripped
                       "Olle Provsson": "olle@acme.example", "Maja von Exempel": ""}     # none printed → none given


def test_a_plain_list_is_a_grid_too():
    cards = people_cards(LIST, "https://acme.example/team", TITLE)
    assert [(c.name, c.title, c.email) for c in cards] == [("Karin Lindqvist-Testperson", "Hållbarhetschef", "karin@acme.example"),
                                                           ("Olle Provsson", "VD", "")]


def test_a_lone_name_beside_a_title_is_left_to_the_model():
    prose = "<html><body><main><p>Vår hållbarhetschef heter Tove Syntetsson.</p><div><h3>Kund Kundsson</h3><p>VD, Annat Bolag AB</p></div></main></body></html>"
    assert people_cards(prose, "https://acme.example/om", TITLE) == []


def test_company_names_and_headings_are_never_mistaken_for_people():
    html = ("<html><body><main><div class=c><h3>Acme Industri AB</h3><p>Hållbarhetschef sökes</p></div>"
            "<div class=c><h3>Om Oss</h3><p>VD har ordet</p></div></main></body></html>")
    assert people_cards(html, "https://acme.example/", TITLE) == []


EVERYONE = ["Karin Lindqvist-Testperson", "Olle Provsson", "Maja von Exempel"]


def test_a_grid_is_never_mistaken_for_one_persons_card():
    from scrapling.parser import Selector
    from phiuto.dom import _parse
    grid = Selector(GRID).css(".team-grid")[0]
    assert _parse(grid, TITLE) is None and _parse(grid.children[0], TITLE).name == "Karin Lindqvist-Testperson"


def test_sitemap_locs_are_read_from_a_urlset_and_from_an_index():
    urlset = ('<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
              "<url><loc>https://acme.example/</loc></url><url><loc> https://acme.example/organisationen/nyckelpersoner </loc></url></urlset>")
    assert sitemap_urls(urlset) == ["https://acme.example/", "https://acme.example/organisationen/nyckelpersoner"]
    realistic = '<?xml version="1.0" encoding="UTF-8"?>\n' + urlset.split("?>", 1)[1]
    assert sitemap_urls(realistic) == sitemap_urls(urlset)          # the encoding declaration must not blank the result
    index = ('<?xml version="1.0" encoding="UTF-8"?><sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
             "<sitemap><loc>https://acme.example/sitemap-pages.xml</loc></sitemap></sitemapindex>")
    assert sitemap_urls(index) == ["https://acme.example/sitemap-pages.xml"]
    assert sitemap_urls("not xml at all") == [] and sitemap_urls("") == []


# ── a testimonial or customer grid is not the staff ─────────────────────────


def _quotes(cards: int, wrapper: str = '<section class="testimonials">{}</section>') -> str:
    """A grid of customers' quotes, shaped exactly like a staff grid."""
    return wrapper.format('<div class="stories">' + "".join(
        f'<div class="story"><h3>Kund Testperson{chr(65 + i)}</h3><p class="role">VD</p></div>' for i in range(cards))
        + "</div>")


def _own(card) -> bool:
    return not card.quoted


def test_a_larger_testimonial_grid_cannot_hide_the_staff_below_it():
    html = GRID.replace("<main><h1>Ledning</h1>", "<main><h1>Ledning</h1>" + _quotes(5))
    url = "https://acme.example/"
    everyone = people_cards(html, url, TITLE)
    assert len(everyone) == 5                                   # without ``keep``, the largest grid: the name filter's
    assert [c.name for c in people_cards(html, url, TITLE, keep=_own)] == EVERYONE


@pytest.mark.parametrize("heading", [
    "Våra partners", "Samarbetspartners", "Våra återförsäljare", "Forhandlere", "Våra leverantörer", "Distributörer",
    "Our customers", "Kunder", "Talare", "Tidigare medarbetare", "Former staff", "Till minne", "In memoriam",
])
def test_a_grid_of_another_party_or_of_former_staff_is_not_the_staff(heading):
    """Larger than the staff grid above it and built the same way: the heading over it says whose people they are."""
    html = GRID.replace("</main>", f"<section><h2>{heading}</h2>{_quotes(5, '{}')}</section></main>")
    cards = people_cards(html, "https://acme.example/team", TITLE, keep=_own)
    assert [c.name for c in cards] == EVERYONE


@pytest.mark.parametrize("heading", [
    "Partners", "Vårt partnerteam", "Kontaktpersoner för återförsäljare", "Customer success", "Våra säljare",
    "Tidigare projekt", "Styrelsen", "Vi som tar hand om leverantörsfrågor",
])
def test_a_heading_about_the_companys_own_staff_marks_nothing(heading):
    html = f"<html><body><main><section><h2>{heading}</h2>{_quotes(2, '{}')}</section></main></body></html>"
    cards = people_cards(html, "https://acme.example/team", TITLE, keep=lambda card: True)
    assert [c.quoted for c in cards] == [False, False]


def test_a_card_says_whether_it_is_somebody_elses_voice():
    for wrapper in ('<section class="testimonials">{}</section>', "<blockquote>{}</blockquote>",
                    "<section><h2>Vad våra kunder säger</h2>{}</section>", '<div id="referenser">{}</div>'):
        cards = people_cards(f"<html><body><main>{_quotes(2, wrapper)}</main></body></html>",
                             "https://acme.example/", TITLE, keep=lambda card: True)
        assert [c.quoted for c in cards] == [True, True], wrapper
    for wrapper in ("<section><h2>Vårt team</h2>{}</section>", '<div class="team-quotes">{}</div>',
                    '<body class="has-testimonials">{}</body>'):
        cards = people_cards(f"<html>{_quotes(2, wrapper)}</html>", "https://acme.example/", TITLE,
                             keep=lambda card: True)
        assert [c.quoted for c in cards] == [False, False], wrapper


def test_a_card_that_holds_a_quotation_says_so():
    card = "<div class=c><blockquote>Bra!</blockquote><h3>Kund Testperson{}</h3><p>VD</p></div>"
    quoted = "".join(card.format(x) for x in "AB")
    cards = people_cards(f"<html><body><main><div class=g>{quoted}</div></main></body></html>",
                         "https://acme.example/", TITLE)
    assert [c.quoted for c in cards] == [False, False]              # asked for by ``keep`` only
    cards = people_cards(f"<html><body><main><div class=g>{quoted}</div></main></body></html>",
                         "https://acme.example/", TITLE, keep=lambda card: True)
    assert [c.has_quote for c in cards] == [True, True]


def test_a_heading_marks_the_blocks_under_it_and_stops_at_the_next_section():
    html = ("<html><body><main><h2>Referenser</h2><div><h3>Kund Testperson</h3><p>VD</p></div>"
            "<div><h3>Annan Testperson</h3><p>CFO</p></div><h2>Vårt erbjudande</h2><p>Pumpar.</p>"
            "<section><h2>Kontakt</h2><p>Olle Provsson, VD</p></section></main></body></html>")
    voices = page_voices(html, "https://acme.example/")
    assert "Kund Testperson" in voices.marked and "Annan Testperson" in voices.marked
    assert "Pumpar" in voices.outside and "Olle Provsson" in voices.outside and "Referenser" in voices.outside


def test_a_bare_quotation_and_a_marked_one_are_told_apart():
    html = ('<?xml version="1.0" encoding="UTF-8"?><html><body><p>Utanför</p><figure><blockquote>Citat</blockquote>'
            '<figcaption>Kund Testperson</figcaption></figure> mellan <blockquote class="testimonial">Omdöme'
            '</blockquote><blockquote class="wp-block-quote">Block</blockquote>efter</body></html>')
    voices = page_voices(html, "https://acme.example/")
    assert voices.marked.split() == ["Omdöme"]
    assert voices.quoted.split() == ["Citat", "Kund", "Testperson", "Block"]
    assert voices.outside.split() == ["Utanför", "mellan", "efter"]
