"""How pages are read for people, dates and job postings: ordinary pages must not lose the company's real staff, and
nothing that is somebody else's may become the company's. Invented companies on ``.example`` domains and invented
people only."""

from __future__ import annotations

import pytest

from phiuto import dom
from tests.test_people_extraction import DOMAIN, Model, card, context, grid, page, read, said

STAFF = "<h1>Vårt team</h1>" + grid(card("Anna Testperson", "Platschef", f"anna.testperson@{DOMAIN}"),
                                    card("Bo Testperson", "Ekonomichef"))
STAFF_ANSWER = [said("Anna Testperson", "Platschef"), said("Bo Testperson", "Ekonomichef")]
QUOTES = grid(card("Anna Kundtestperson", "VD", f"anna.kundtestperson@{DOMAIN}"),
              card("Erik Annantestperson", "Platschef", f"erik@{DOMAIN}"))
QUOTES_ANSWER = [said("Anna Kundtestperson", "VD"), said("Erik Annantestperson", "Platschef")]


# ── a CMS wrapper's class name is not a testimonial ──────────────────────────


@pytest.mark.parametrize("wrapper", [
    '<div class="field field--name-field-content field--type-entity-reference-revisions field__items">{}</div>',
    '<div class="field field--name-field-personer field--type-entity-reference">{}</div>',
    '<div class="page-wrapper has-quote-button">{}</div>',
    '<div class="client-only">{}</div>',
    '<div id="content" class="kund-anpassad-sida">{}</div>',
    '<div class="site has-testimonials">{}</div>',
    '<div class="layout quotes-enabled">{}</div>',
    '<div class="client-wrapper">{}</div>',                 # one bare word, but it wraps the page and its h1
    '<div id="kund-content">{}</div>',
])
def test_a_cms_wrapper_class_does_not_make_the_staff_somebody_elses(settings, wrapper):
    team = page("team", wrapper.format(STAFF))
    model = Model({team.url: STAFF_ANSWER})
    ctx, _ = context(settings, model)
    assert [p.name for p in read(ctx, team, "team")] == ["Anna Testperson", "Bo Testperson"]
    assert model.refused == []


@pytest.mark.parametrize("wrapper", [
    '<div class="quote">{}</div>',
    '<div class="review-card">{}</div>',
    '<div class="c-quote">{}</div>',
    '<div class="wp-block-quote">{}</div>',
    '<div class="paragraph--type--quote">{}</div>',
    '<div class="reviews">{}</div>',
    '<section id="references">{}</section>',
    '<div class="elementor-widget-reviews">{}</div>',
    '<div class="our-clients">{}</div>',
    '<div class="kund-referenser">{}</div>',
    '<div class="reference-cases">{}</div>',
    '<div class="client-logos">{}</div>',
    '<div class="what-clients-say">{}</div>',
])
def test_a_block_of_what_others_say_is_still_nobodys_staff(settings, wrapper):
    home = page("", "<h1>Pumpar för industrin</h1><p>" + "Vi bygger pumpar i Köping. " * 20 + "</p>"
                + wrapper.format(QUOTES))
    model = Model({home.url: QUOTES_ANSWER})
    ctx, _ = context(settings, model)
    assert read(ctx, home) == []
    assert model.refused and set(model.refused) == {"people.testimonial"}


def test_a_wrapper_is_told_by_the_h1_or_the_bulk_of_the_text_it_holds():
    block = '<div class="quote"><p>Kund Testperson, VD</p></div>'
    rest = "<p>" + "Pumpar och ventiler. " * 10 + "</p>"
    url = f"https://{DOMAIN}/"
    assert "Kund Testperson" in dom.page_voices(f"<main><h1>Pumpar</h1>{rest}{block}</main>", url).marked
    held = f'<main><div class="quote"><h1>Kontor</h1><p>Kund Testperson, VD</p></div>{rest}</main>'
    assert dom.page_voices(held, url).marked == ""                          # it holds the page's h1
    bulk = f'<main><div class="quote">{rest * 3}<p>Kund Testperson, VD</p></div>{rest}</main>'
    assert dom.page_voices(bulk, url).marked == ""                          # it holds most of the page's text
    script = "<script>" + "var a = 1;" * 500 + "</script>"                  # script is not text a visitor reads
    bulk = f'<main><div class="quote">{rest * 3}</div>{script}<p>Slut.</p></main>'
    assert dom._voice_containers(dom.Selector(bulk, url=url)._root) == {}
