"""The free search tier's own queries: what a seller would type into a search engine, in each target country's own
language. Templates in code, filled with words the run already has; no model call.

The discovery plan writes six to nine queries in ONE language. These give the self-hosted search more to ask once those
run out, and give every other target country a query it can understand. They only ever go to the free tier.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from .geo import LANGUAGE, target_countries, whole_countries
from .schemas import SearchQueryOut

# where a country's companies write in more than the one language a search is put in (``geo.LANGUAGE``)
_SEVERAL = {"FI": ("fi", "sv"), "BE": ("nl", "fr"), "CH": ("de", "fr"), "LU": ("fr", "de")}
_SAME_LANGUAGE = {"no": "nb", "nn": "nb"}
_MAX_TERMS = 2           # words for the trade one country and language is searched with
_MAX_PLACES = 2
_MAX_TERM_CHARS = 60
# quotes and search operators: a word taken from elsewhere is searched as words
_OPERATORS = re.compile(r"[\"“”„«»]|\b\w+:\S*|(?<!\w)-(?=\w)")

# family, what the results should be, the query. {term}: the trade as firms there call it; {place}: a region or town.
# In the order asked: companies first — their front pages are candidates at once, which is what gives a second country
# its share of a wave — then the lists, turn and turn about with the narrower company queries.
_TEMPLATES: dict[str, tuple[tuple[str, str, str], ...]] = {
    language: (("sector", "companies", sector), ("directory", "list", members), ("directory", "list", exhibitors),
               ("regional", "companies", f"{sector} {{place}}"), ("directory", "list", suppliers),
               ("hiring", "companies", f"{sector} {hiring}"))
    for language, (members, sector, exhibitors, suppliers, hiring) in {
        "sv": ("{term} medlemsföretag branschförening", "{term} företag", "{term} utställare mässa",
               "{term} leverantörer företagslista", "lediga jobb"),
        "nb": ("{term} medlemsbedrifter bransjeforening", "{term} bedrift", "{term} utstillere messe",
               "{term} leverandører oversikt", "ledige stillinger"),
        "da": ("{term} medlemsvirksomheder brancheforening", "{term} virksomhed", "{term} udstillere messe",
               "{term} leverandører oversigt", "ledige stillinger"),
        "fi": ("{term} jäsenyritykset toimialaliitto", "{term} yritys", "{term} näytteilleasettajat messut",
               "{term} toimittajat yritysluettelo", "avoimet työpaikat"),
        "de": ("{term} Mitgliedsunternehmen Verband", "{term} Unternehmen", "{term} Aussteller Messe",
               "{term} Zulieferer Verzeichnis", "Stellenangebote"),
        "nl": ("{term} leden brancheorganisatie", "{term} bedrijf", "{term} exposanten beurs",
               "{term} leveranciers overzicht", "vacatures"),
        "fr": ("{term} entreprises adhérentes fédération", "{term} entreprise", "{term} exposants salon",
               "{term} fournisseurs annuaire", "recrutement"),
        "es": ("{term} empresas asociadas asociación", "{term} empresa", "{term} expositores feria",
               "{term} proveedores directorio", "ofertas de empleo"),
        "it": ("{term} aziende associate associazione", "{term} azienda", "{term} espositori fiera",
               "{term} fornitori elenco", "posizioni aperte"),
        "pl": ("{term} firmy członkowskie izba", "{term} firma", "{term} wystawcy targi",
               "{term} dostawcy katalog", "praca"),
        "pt": ("{term} empresas associadas associação", "{term} empresa", "{term} expositores feira",
               "{term} fornecedores diretório", "vagas"),
        "en": ("{term} member companies trade association", "{term} company", "{term} exhibitors trade show",
               "{term} suppliers directory", "careers"),
    }.items()
}


@dataclass(frozen=True)
class PackQuery:
    country: str
    language: str
    family: str                # "directory", "sector", "regional" or "hiring"
    query: SearchQueryOut


def language_code(code: str) -> str:
    """One spelling per language: "NO", "no" and "nn" are all searched as "nb"."""
    code = (code or "").strip().casefold()[:2]
    return _SAME_LANGUAGE.get(code, code)


def languages_of(country: str) -> tuple[str, ...]:
    return _SEVERAL.get(country) or ((LANGUAGE[country],) if country in LANGUAGE else ())


def clean_term(text: str) -> str:
    """A word or short phrase fit to search with, else ""."""
    term = " ".join(_OPERATORS.sub(" ", str(text)).split())
    return term if 3 <= len(term) <= _MAX_TERM_CHARS and "://" not in term and "@" not in term else ""


def places_in(country: str, geographies: Iterable[str], towns: Sequence[str] = ()) -> list[str]:
    """Where in ``country`` to look: the places inside it the goal names (a region, a city — never the whole country),
    then ``towns``."""
    named = [g for g in geographies if not whole_countries([g]) and target_countries([g]) == [country]]
    return list(dict.fromkeys(t for t in (clean_term(x) for x in [*named, *towns]) if t))[:_MAX_PLACES]


def pack(country: str, language: str, terms: Sequence[str], places: Sequence[str]) -> list[PackQuery]:
    """The queries for one country in one language, the first term's before the second's; none without a template for
    the language or a word for the trade."""
    words = list(dict.fromkeys(t for t in (clean_term(x) for x in terms) if t))[:_MAX_TERMS]
    out: dict[str, PackQuery] = {}
    for term in words:
        for family, kind, template in _TEMPLATES.get(language, ()):
            for place in (places if "{place}" in template else ("",)):
                text = template.replace("{term}", term).replace("{place}", place)
                out.setdefault(text.casefold(), PackQuery(country, language, family,
                                                          SearchQueryOut(query=text, kind=kind)))  # type: ignore[arg-type]
    return list(out.values())
