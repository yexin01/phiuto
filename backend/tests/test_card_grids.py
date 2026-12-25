"""A grid of cards is not proof of people: products, services, partners and offices are laid out like a staff grid.

The card parser takes a grid only where the headings give a sign of being people's names; any other is left to the model,
as a page without a grid is. Invented companies on ``.example`` domains and invented people only."""

from __future__ import annotations

from typing import Any

import pytest

from phiuto import dom, people
from tests.test_people_extraction import ACME, DOMAIN, GOAL, Model, card, context, grid, page, read, routes, said

PRODUCTS = [card("Smart Flow", "Energy Controller"), card("Power Grid", "Pump Controller"),
            card("Flex Pump", "Flow Controller")]
NOT_PEOPLE = {
    "products": PRODUCTS,
    "services": [card("Total Care", "Service Manager"), card("Prime Support", "Fleet Manager"),
                 card("Easy Start", "Project Manager")],
    "software": [card("Pump Insight", "Plant Manager Edition"), card("Asset Hub", "Production Manager Suite")],
    "partners": [card("Nordic Valves", "Sales partner, Production"),
                 card("Baltic Seals", "Sales partner, Maintenance")],
    "offices": [card("Norra Kontoret", "Platschef region Nord"), card("Södra Kontoret", "Platschef region Syd")],
    # towns end as family names do
    "towns": [card("Kontor Varberg", "Platschef"), card("Kontor Falkenberg", "Platschef")],
    # named after a person, with a business word where the family name would stand
    "firms": [card("Oscar Logistics", "Fleet Manager"), card("Linus Systems", "Product Manager"),
              card("Clara Environmental", "Project Manager")],
    "mailboxes": [card("Smart Flow", "Energy Controller", f"smartflow@{DOMAIN}"),
                  card("Flex Pump", "Flow Controller", f"flexpump@{DOMAIN}")],
    "desk mailboxes": [card("Kontor Norra", "Platschef", f"kontor.norra@{DOMAIN}"),
                       card("Total Care", "Service Manager", f"total.care@{DOMAIN}")],
    "one named like a person": [card("Nora Flex", "Flow Controller"), *PRODUCTS[:2]],
}
STAFF = grid(card("Karin Lindqvist", "Platschef"), card("Olle Persson", "VD"))


def names(found: list[Any]) -> list[str]:
    return [p.name for p in found]


def cards_only(settings, result, kind: str = "team") -> tuple[list[str], list[str]]:
    """(names delivered, pages the model was asked about) with a model that finds nobody: what the parser alone read."""
    model = Model()
    ctx, _ = context(settings, model)
    return names(read(ctx, result, kind)), model.asked


@pytest.mark.parametrize("kind", ["team", "about"])
@pytest.mark.parametrize("cards", NOT_PEOPLE.values(), ids=NOT_PEOPLE.keys())
def test_a_grid_that_shows_no_names_is_not_read_as_people(settings, cards, kind):
    result = page(kind, "<h2>Om oss</h2>" + grid(*cards))
    assert cards_only(settings, result, kind) == ([], [result.url])


@pytest.mark.parametrize("cards", [
    [card("Karin Lindqvist", "Platschef"), card("Olle Persson", "VD")],
    [card("Ylva Berg", "Production Manager"), card("Jon Strand", "Energy Controller")],
    # given names the list does not hold, with a "-son" or "-sen" family name
    [card("Ngozi Andersson", "VD"), card("Xiulan Mikkelsen", "Platschef")],
    # names the lists do not know at all, each with its owner's mailbox
    [card("Ngozi Adeyemi", "VD", f"ngozi.adeyemi@{DOMAIN}"), card("Chen Wei", "Platschef", f"cwei@{DOMAIN}")],
    # a board is people like any other
    [card("Anna Exempelsson", "Director"), card("Per Holm", "Partner"), card("Sara Ek", "VD")],
    # given names the name list leaves out because they read as other words
    [card("Åsa Exempel", "VD"), card("Dan Exempel", "Platschef"), card("Pär Exempel", "Controller")],
    # one unusual name among known ones
    [card("Karin Lindqvist", "Platschef"), card("Chen Wei", "Production Manager"), card("Olle Persson", "VD")],
], ids=["swedish", "titles-like-a-product", "family-names", "mailboxes", "board", "unlisted", "one-unusual"])
def test_a_staff_grid_is_read_without_a_model(settings, cards):
    delivered, asked = cards_only(settings, page("team", grid(*cards)))
    assert len(delivered) == len(cards) and asked == []


@pytest.mark.parametrize("mail", ["", "info@" + DOMAIN, "chen.wei@other.example", "chenwei@" + DOMAIN])
def test_staff_the_parser_cannot_tell_for_people_are_read_by_the_model(settings, mail):
    team = page("team", grid(card("Ngozi Adeyemi", "VD", mail), card("Chen Wei", "Platschef")))
    model = Model({team.url: [said("Ngozi Adeyemi", "VD"), said("Chen Wei", "Platschef")]})
    ctx, _ = context(settings, model)
    assert names(read(ctx, team)) == ["Ngozi Adeyemi", "Chen Wei"] and model.asked == [team.url]


def test_one_person_among_product_cards_is_left_to_the_model(settings):
    about = page("about", grid(card("Karin Lindqvist", "Platschef", f"karin.lindqvist@{DOMAIN}"), *PRODUCTS))
    model = Model({about.url: [said("Karin Lindqvist", "Platschef", f"karin.lindqvist@{DOMAIN}")]})
    ctx, _ = context(settings, model)
    found = read(ctx, about, "about")
    assert routes(found) == {"Karin Lindqvist": f"karin.lindqvist@{DOMAIN}"} and model.asked == [about.url]


# ── two grids on one page ────────────────────────────────────────────────────

FOUR_STAFF = [card("Karin Lindqvist", "Platschef"), card("Olle Persson", "VD"), card("Ylva Berg", "Controller"),
              card("Jon Strand", "Manager")]


@pytest.mark.parametrize("body", [
    # built alike, so ``find_similar`` returns them as one set: each box is judged by itself
    grid(*FOUR_STAFF) + "<h2>Produkter</h2>" + grid(*PRODUCTS[:2]),
    "<h2>Produkter</h2>" + grid(*PRODUCTS[:2]) + "<h2>Team</h2>" + grid(*FOUR_STAFF),
    # built differently, and the larger one is the products'
    grid(*FOUR_STAFF[:2]) + "<ul>" + "".join(f"<li><h3>{n}</h3><p>Controller</p></li>" for n in (
        "Smart Flow", "Power Grid", "Flex Pump", "Asset Hub")) + "</ul>",
], ids=["staff-first", "products-first", "larger-product-grid"])
def test_the_staff_are_read_from_their_own_grid_and_the_page_is_read_by_the_model_too(settings, body):
    delivered, asked = cards_only(settings, page("team", body))
    assert {"Karin Lindqvist", "Olle Persson"} <= set(delivered) <= {c for c in ("Karin Lindqvist", "Olle Persson",
                                                                                 "Ylva Berg", "Jon Strand")}
    assert asked == [f"https://{DOMAIN}/team"]


@pytest.mark.parametrize("cards, delivered", [
    (PRODUCTS, []),
    ([card("Karin Lindqvist", "Platschef"), card("Chen Wei", "Manager"), card("Olle Persson", "VD")],
     ["Karin Lindqvist", "Chen Wei", "Olle Persson"]),
], ids=["products", "staff"])
def test_cards_wrapped_one_by_one_are_judged_together(settings, cards, delivered):
    wrapped = "<ul>" + "".join(f"<li>{c}</li>" for c in cards) + "</ul>"
    assert cards_only(settings, page("team", wrapped))[0] == delivered


def test_a_card_passed_over_still_shows_that_its_title_is_a_label(settings):
    """"Platschef på Hisingen" on an about page is the company's own site only for a card that says nothing in running
    text — which the card shows whether or not the parser could tell its heading for a name."""
    about = page("about", grid(card("Ngozi Adeyemi", "Platschef på Hisingen"), card("Chen Wei", "VD")))
    model = Model({about.url: [said("Ngozi Adeyemi", "Platschef på Hisingen")]})
    ctx, _ = context(settings, model)
    assert names(read(ctx, about, "about")) == ["Ngozi Adeyemi"]


# ── a grid remembered from an earlier run ────────────────────────────────────


def test_a_remembered_grid_of_products_is_not_read_as_people(settings):
    """A fingerprint saved while such a grid was still taken for people is relocated on the next run."""
    result = page("team", grid(*PRODUCTS))
    storage, identifier = settings.data_dir / "adaptive.sqlite3", f"{DOMAIN}:/team:people"
    pattern = people.title_pattern(GOAL)
    assert dom.people_cards(result.html, result.url, pattern, storage_file=storage, identifier=identifier)
    again = dom.relocate_cards(result.html, result.url, pattern, storage_file=storage, identifier=identifier)
    assert [c.name for c in again] == ["Smart Flow", "Power Grid", "Flex Pump"]     # positive control: it is found
    ctx, _ = context(settings, Model())
    assert read(ctx, result, "team") == []


def test_a_remembered_staff_grid_is_found_again(settings):
    storage, identifier = settings.data_dir / "adaptive.sqlite3", f"{DOMAIN}:/team:people"
    pattern = people.title_pattern(GOAL)
    person = lambda c: people._heads_a_person(c, ACME)                              # noqa: E731
    url = f"https://{DOMAIN}/team"
    assert dom.people_cards(page("team", STAFF).html, url, pattern, storage_file=storage, identifier=identifier,
                            person=person)
    moved = page("team", "<div><section>" + STAFF + "</section></div>")
    again = dom.relocate_cards(moved.html, url, pattern, storage_file=storage, identifier=identifier, person=person)
    assert [c.name for c in again] == ["Karin Lindqvist", "Olle Persson"]
