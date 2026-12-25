"""The public scout's page and brief: how many set-aside companies the view does not list, a website address it shows
only in part, a first name anywhere in a role, and a brand with a title in an offer.

The site's own words for the first two are checked in ``tools/checks/check-scout-feedback.mjs``. Every name here is
invented or a brand; offline fixture web, no network, no key."""

from __future__ import annotations

from typing import Any

import pytest

from phiuto import publicview
from phiuto.api.bodies import PublicStartBody, public_brief_or_400
from phiuto.api.errors import Problem
from tests.test_public_api import scout, started  # noqa: F401
from tests.test_public_feedback import _finished, _stored, _view
from tests.test_public_mode import held
from tests.test_publicview import TOKEN, hosted_row

# ── how many rows the view leaves out ────────────────────────────────────────


def _excluded(name: str, domain: str) -> dict[str, Any]:
    return {"company_name": name, "domain": domain, "reason_code": "excluded_by_seller", "stage": "seed",
            "reason": f"domain {domain} is on the exclusion list", "evidence": []}


def _with_rows(typed: list[str], *rows: dict[str, Any]) -> dict[str, Any]:
    row = hosted_row()
    row["options"]["exclusions"] = typed
    row["result"]["rejected"] = list(rows)
    return publicview.public_view(row, token=TOKEN)["result"]


def test_the_view_says_how_many_rows_it_left_out_and_nothing_else_about_them():
    result = _with_rows(["typed.example", "shown-before.example"], _excluded("Typed AB", "www.typed.example"),
                        _excluded("Kund AB", "kund.example"), _excluded("Before AB", "shown-before.example"))
    assert [r["domain"] for r in result["rejected"]] == ["kund.example"]
    assert result["hidden_rejected"] == 2
    said = str(result)
    assert not [word for word in ("Typed", "typed.example", "Before AB", "shown-before.example") if word in said]


def test_a_view_that_lists_every_row_says_nothing_about_left_out_ones():
    assert "hidden_rejected" not in _with_rows([], _excluded("Kund AB", "kund.example"))
    assert "hidden_rejected" not in _with_rows(["typed.example"], _excluded("Kund AB", "kund.example"))


def test_scouting_again_says_how_many_companies_its_page_does_not_list(scout):
    client = scout()
    first, key, leads = _finished(client)
    again, _key, _leads = _finished(client, based_on=first, headers={"X-Phiuto-Delete": key})
    stored = _stored(client, again)[1]["result"]["rejected"]
    listed = _view(client, again)["result"]["rejected"]
    assert len(leads) and len(stored) > len(listed)
    assert _view(client, again)["result"]["hidden_rejected"] == len(stored) - len(listed)
    for fmt in ("json", "csv", "html"):         # the writers take the view as it is, the new count included
        assert client.get(f"/api/public/runs/{again}/export/{fmt}").status_code == 200, fmt


# ── an address shown only in part is said to be ──────────────────────────────


@pytest.mark.parametrize("website", [
    "https://nordlys.example/anna-svensson", "https://linktr.example/?page=anna-svensson",
    "https://nordlys.example/karin.lindqvist@post.example",
])
def test_a_website_shown_without_its_path_is_flagged(website):
    view = publicview.public_view({**hosted_row(), "website": website}, token=TOKEN)
    assert view["website"] != website and "svensson" not in view["website"] and "karin" not in view["website"]
    assert view["website_cut"] is True


@pytest.mark.parametrize("website", [
    "https://nordlys.example", "https://nordlys.example/", "https://www.nordlys.example/om-oss",
])
def test_a_website_shown_whole_carries_no_flag(website):
    view = publicview.public_view({**hosted_row(), "website": website}, token=TOKEN)
    assert view["website"] == website and "website_cut" not in view


def test_a_scout_of_a_path_that_reads_as_a_name_says_so_on_its_page(scout):
    client = scout(engine_factory=held())
    view = _view(client, started(client, website="nordlys.example/anna-svensson")["id"])
    assert view["website"] == "https://nordlys.example/" and view["website_cut"] is True


# ── a first name anywhere in a role, and a brand in an offer ─────────────────


def _refused(*, offer: str | None = None, role: str | None = None) -> bool:
    body = PublicStartBody(website="nordlys.example", offer=offer, personas=[role] if role is not None else [])
    try:
        public_brief_or_400(body)
    except Problem as exc:
        assert exc.code == "brief_not_roles"
        return True
    return False


_NAMED_ROLES = [
    # Swedish
    "VD Johan", "Ekonomichef Johan", "Johan i ekonomi", "Anna på inköp", "Inköpschef (Erik)", "prata med Erik",
    "hör med Karin", "SVENSSON ANNA", "svensson anna", "VD ANNA", "per olsson", "Inköp: bo lindgren", "J Andersson",
    "a.svensson", "anna.s", "Säljchef Lars Ek", "lars ek", "kalle anka", "Chef Dag",
    # Finnish
    "Toimitusjohtaja Matti", "matti virtanen", "Hankintapäällikkö Päivi", "Ostopäällikkö (Jukka)",
    # Norwegian
    "Daglig leder Kjetil", "Innkjøpssjef Liv Hansen", "liv hansen", "Kontakt Øystein", "Silje på innkjøp",
    # English
    "CEO Anna", "Head of IT Johan", "Head of Sales - Maria", "Peter at Volvo", "our contact is Peter",
    "mark jensen", "Buyer (John)", "Ada", "Julia in purchasing", "SVENSSON PER",
]


@pytest.mark.parametrize("role", _NAMED_ROLES)
def test_a_role_that_holds_a_first_name_is_refused(role):
    assert _refused(role=role), role


_PLAIN_ROLES = [
    # Swedish
    "VD", "Ekonomichef", "Inköpschef", "Verksamhetschef", "Marknadschef", "Platschef", "Säljare per region",
    "Dag- och nattpersonal", "Kvalitetsansvarig", "Ansvarig för mark och exploatering", "Markentreprenörer",
    "Chef för bo och trivsel", "Stig- och ledansvarig", "Gårdsägare", "Rektorer", "Vaktmästare", "Kock",
    "Fastighetsförvaltare i Lindberg", "Lagerchef i Berg", "Julia utvecklare", "Inköp per bolag",
    # Finnish
    "Toimitusjohtaja", "Hankintapäällikkö", "Talousjohtaja", "Myyntipäällikkö", "Henkilöstöjohtaja", "Kehitysjohtaja",
    "Tuotantopäällikkö", "Ostaja", "Java kehittäjät",
    # Norwegian
    "Daglig leder", "Innkjøpssjef", "Økonomisjef", "Markedssjef", "Stein- og betongarbeidere", "Driftsleder",
    "Gårdbrukere", "Ada utviklere", "Butikksjefer per kjede",
    # English
    "CFO", "Head of Operations", "Julia developers", "Ada developers", "Senior Julia engineers", "Per diem staff",
    "Mark and ground crews", "Marine engineers", "Marina managers", "SAM", "EVA manager", "BIM coordinators",
    "Web developer", "Art director", "Grant writer", "Plan B coordinators", "R&D director", "M. Sc. engineers",
    "Head of People & Culture", "Chef de Partie", "Deans", "Buyers per site", "Vice President, a new role",
]


@pytest.mark.parametrize("role", _PLAIN_ROLES)
def test_an_ordinary_role_in_any_of_the_four_languages_is_kept(role):
    assert not _refused(role=role), role


_BRAND_OFFERS = [
    "Dr Martens resellers", "Dr Oetker suppliers", "Dr. Pepper bottlers", "Mr Green cleaning franchise software",
    "Sir Vival outdoor gear", "Herr Voss barbershop software", "Dr Fischer lamps", "Dr. Martens' retailers",
    "Återförsäljare av Dr Martens skor och Dr Scholl produkter", "Dr Martens-återförsäljare",
    "Dr Oetker-leverandører i Norge", "Dr. Oetker tuotteet ravintoloille", "Contact Alex, our AI agent",
    "Ask Alex, our chatbot for procurement",
]


@pytest.mark.parametrize("offer", _BRAND_OFFERS)
def test_an_offer_that_names_a_brand_or_a_program_is_kept(offer):
    assert not _refused(offer=offer), offer


_NAMED_OFFERS = [
    "Pumps for Mr Smith and others", "Pumps for Dr Jones", "ESG software, founded by Dr Martens",
    "Our founder Dr Jones software", "Software for Mr Lindqvist products", "Dr Anna resellers",
    "Produkter från herr Andersson", "Steel parts, Mr Smith, software included", "Pumps sold by Mrs Jones",
    "Kontakta Dr Berg om produkter", "contact Alex for a demo", "Contact Alex, our AI consultant",
    "pumps; contact karin for a demo", "Contact Alex, our agent",
]


@pytest.mark.parametrize("offer", _NAMED_OFFERS)
def test_an_offer_that_names_a_person_is_still_refused(offer):
    assert _refused(offer=offer), offer


@pytest.mark.parametrize("offer", [
    "ESG software, talk to our founder Anna", "Pumps sold by VD Johan", "Pumps, vd johan svarar", "Built by CEO Maria",
    "Toimitusjohtaja Matti myy pumppuja", "Pumper fra gründer Kjetil",
])
def test_an_offer_with_a_first_name_right_after_a_persons_role_is_refused(offer):
    assert _refused(offer=offer), offer


@pytest.mark.parametrize("offer", [
    "Dashboards for CEO and CFO teams", "Rapporter för VD per region", "Software for founder-led firms",
    "Toimitusjohtaja raportointi", "Head lamps and chef knives", "Tools for Julia developers", "CEO, Marine division",
])
def test_an_offer_that_only_speaks_of_a_role_is_kept(offer):
    assert not _refused(offer=offer), offer


@pytest.mark.parametrize("role", ["Dr Martens buyers", "Buyer for Dr Oetker products", "Contact Alex, our AI agent"])
def test_a_role_keeps_the_wider_rule(role):
    assert _refused(role=role), role
