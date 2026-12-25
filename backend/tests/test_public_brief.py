"""What a visitor's offer and roles may not hold (``api.bodies.public_brief_or_400``): a title before a name, a lower-case
name, a name asked for, a street address. The other half matters more: ordinary role and industry words, in the
languages the scout works in, are never refused."""

from __future__ import annotations

import pytest

from phiuto import namesafe
from phiuto.api.bodies import PUBLIC_BRIEF_NOT_ROLES, PublicStartBody, public_brief_or_400
from phiuto.api.errors import Problem


def _refused(*, offer: str | None = None, role: str | None = None) -> bool:
    body = PublicStartBody(website="nordlys.example", offer=offer, personas=[role] if role is not None else [])
    try:
        public_brief_or_400(body)
    except Problem as exc:
        assert exc.status_code == 400 and exc.code == "brief_not_roles"
        assert str(exc.detail) == PUBLIC_BRIEF_NOT_ROLES       # one fixed sentence: nothing typed comes back
        return True
    return False


# ── refused ──────────────────────────────────────────────────────────────────

_TITLED = [
    "Mr. Lindqvist", "Mr Lindqvist", "mr lindqvist", "Mrs Smith", "Ms. Jones", "Ms Jones", "Dr. Jones", "Sir Branson",
    "herr lindqvist", "Herr Müller", "Frau Schmidt", "Fräulein Meier", "fru Andersson", "Fröken Ur", "Frøken Berg",
    "Monsieur Dupont", "Madame Curie", "Mme Curie", "Mlle Martin", "M. Dupont", "Sig. Rossi", "Signora Bianchi",
    "Dott. Rossi", "Sra. Fernández", "Señor García", "Senhora Oliveira", "Dhr. de Vries", "Mevrouw Jansen",
    "Herra Virtanen", "Rouva Korhonen", "Pan Kowalski", "Pani Nowak", "Hr. Hansen", "Professor Svensson",
    "Prof. Anna", "MR LINDQVIST", "Mr. J. Smith", "Miss Anna", "Mister Svensson", "frk. Hansen",
]


@pytest.mark.parametrize("value", _TITLED)
def test_a_title_before_a_name_is_refused_in_a_role_and_in_an_offer(value):
    assert _refused(role=value), value
    assert _refused(offer=f"Pumps for {value} and others"), value


@pytest.mark.parametrize("value", [
    "anna svensson", "Anna svensson", "erik berg", "lars nyström", "karin lindqvist", "ole hansen", "johan andersson",
    "maria von dahl", "anna", "Anna", "anna-lena", "Head of IT, ask for Johan", "ask for johan", "kontakta karin",
    "fråga efter Erik", "attn: Anna", "fragen Sie nach Anna",
])
def test_a_lower_case_name_and_a_name_asked_for_are_refused_as_roles(value):
    assert _refused(role=value), value


@pytest.mark.parametrize("offer", [
    "software sold by anna svensson", "ESG reporting, ask for Johan", "pumps; contact karin for a demo",
])
def test_an_offer_with_a_lower_case_name_or_a_name_asked_for_is_refused(offer):
    assert _refused(offer=offer), offer


@pytest.mark.parametrize("value", [
    "Storgatan 12 Malmö", "storgatan 12", "Sankt Eriksgatan 25 A", "Kungsvägen 5", "Stortorget 1", "Karl Johans gate 5",
    "Nørrebrogade 12", "Hauptstrasse 5, Berlin", "Berliner Straße 5", "Bahnhofweg 3", "Keizersgracht 123",
    "Mannerheimintie 12", "Aleksanterinkatu 5", "12 Baker Street", "221B Baker Street", "12 Baker Street, London",
    "12 Baker Street London", "12 main street", "12 rue de la Paix", "3 avenue des Champs", "Calle Mayor 5",
    "Via Roma 12, Milano", "Rua Augusta 100", "ul. Marszałkowska 5",
])
def test_a_street_address_is_refused(value):
    assert _refused(role=value), value
    assert _refused(offer=f"We deliver from {value}") or _refused(offer=value), value


# ── kept ─────────────────────────────────────────────────────────────────────

_ROLES = [
    # English
    "CFO", "Head of Operations", "VP Sales", "Sr. Manager", "Sr. Buyer", "Sr Director of Procurement", "HR Business Partner",
    "HR Director", "Hr. Manager", "MS Dynamics consultants", "Ms Office trainers", "Ms Dynamics architects",
    "MR technologists", "DR specialists", "Dr of Engineering", "Assistant Professor", "Professor of Chemistry",
    "Professors", "Doctors", "M.Tech graduates", "M. Arch students", "Herr der Ringe fans", "Practice manager", "Call center manager", "Contact centre lead", "Email marketing manager",
    "Field services team", "Office manager", "IT", "SAM", "EVA", "BIM", "Per diem staff", "Julia developers",
    "Ada developers", "Plant manager", "Mark and ground crews", "Marine", "Marina", "Liv", "Gård", "Tine", "Rut",
    # Swedish, Norwegian, Danish
    "Inköpschef", "VD", "Verkställande direktör", "HR-chef", "Chef för herr- och damkläder", "Herr och dam",
    "Gatu- och parkchef", "Vägchef", "Fastighetsägare", "Ansvarig för lager och logistik", "Daglig leder",
    "Indkøbschef", "Direktør", "Driftsleder", "Platschef", "Kontaktperson",
    # German, Dutch
    "Leiter Einkauf", "Geschäftsführer", "Frauenärzte", "Frau und Beruf", "Herr der Prozesse", "Leiter Messen und Events",
    "Sales Frau", "Hoofd inkoop", "Directeur inkoop",
    # French, Spanish, Italian, Portuguese
    "Directeur des achats", "Responsable RH", "M. Sc. engineers", "M&A advisors", "Jefe de compras",
    "Responsabile acquisti", "Diretor de compras",
    # Finnish, Polish
    "Toimitusjohtaja", "Hankintapäällikkö", "Dyrektor zakupów", "Pan European buyers",
]


@pytest.mark.parametrize("role", _ROLES)
def test_an_ordinary_role_is_kept(role):
    assert not _refused(role=role), role


_OFFERS = [
    "Licences priced per person", "per season rental of equipment", "We sell per lesson booking software",
    "Payroll for HR teams", "Scanners for MR technologists", "Backup and DR planning", "FRU stock management",
    "SIR model software for epidemiology", "Sig Sauer dealers", "Pan-European logistics", "Pan Nordic freight",
    "Industry 4.0 sensors", "Industrie 4.0 Beratung", "Arbeitsplatz 4.0", "Marktführer Platz 1", "Messen 2025",
    "Vision 2030 consulting", "Vägen 2030 programmet", "Support 24/7", "ISO 9001 audits", "Stage gate 3 reviews",
    "Office 365 migration", "Backup delivered via Microsoft 365", "Via Office 365", "4 Wheel Drive dealers",
    "3 Phase Drive suppliers", "5 Star Street Food vendors", "Top 10 High Street retailers", "5G Road infrastructure",
    "Software for the top 50 High Street, online and wholesale retailers", "Via Microsoft Dynamics 365", "Ms Teams rollout",
    "Near Miss Reporting software", "MX Records monitoring",
    "360 degree feedback tool", "Companies with 10000 Employees", "Firms with 50-200 employees", "3 Day Close software",
    "3 avenues de croissance", "3 place de marché integrations", "10 chemin de fer", "Upgrade 365 services",
    "Brigade 2 logistics", "Contact center analytics", "Call tracking for agencies", "Email Alerts for tenders",
    "Write to PDF tools", "Ring frames for spinning mills", "Ask an expert service",
    "ESG reporting software for mid-sized manufacturers", "Programvara för hållbarhetsredovisning till industrin",
    "Logiciel de paie pour les PME", "Software für die Instandhaltung von Maschinen", "Herr- och damkläder i grossist",
    "Damen- und Herrenmode", "Ohjelmisto teollisuudelle", "Oprogramowanie dla magazynów",
]


@pytest.mark.parametrize("offer", _OFFERS)
def test_an_ordinary_offer_is_kept(offer):
    assert not _refused(offer=offer), offer


def test_the_words_the_brief_offers_as_signals_and_sizes_are_kept():
    for words in ("Hiring for a relevant role", "Regulatory obligation", "Competitor footprint", "250 or more"):
        assert not namesafe.unfit_for_a_brief(words), words
        assert not namesafe.unfit_for_a_brief(words, role=True), words


def test_the_documented_residual_is_the_one_documented():
    """No list of family names: a lower-case name outside the Nordic endings is not told from ordinary words. A role
    is refused for its first name alone, so the residual there is a first name the list does not hold."""
    assert not _refused(offer="john smith")
    assert not _refused(offer="hans müller")
    assert not _refused(role="vd zorblat")


def test_the_brief_rules_do_not_change_what_has_name_reads_in_a_page():
    """A company's own street and a title in a quote stay readable: these rules are the brief's alone."""
    for quote in ("Besök oss på Storgatan 12 i Malmö.", "12 rue de la Paix, Paris", "Herr Müller"):
        assert not namesafe.has_name(quote), quote
