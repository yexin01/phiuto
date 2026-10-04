"""Where a goal's geography points: an ISO country for a place name, the countries a region stands for, and the web
suffix a country's companies usually use — and the closed list of places a public scout's visitor may name
(:data:`MARKETS`, :func:`canonical_market`).

Stdlib only, so anything may import it. It was three copies of one idea in three modules: ``context`` (the country a
search engine should answer from), ``discover`` (which registers to open, and which domains a company of that name
might own) and, by import, ``seed`` and ``strategy``.
"""

from __future__ import annotations

import unicodedata

ISO = {
    "sweden": "SE", "sverige": "SE", "norway": "NO", "norge": "NO", "denmark": "DK", "danmark": "DK",
    "finland": "FI", "suomi": "FI", "iceland": "IS", "nordics": "SE", "nordic": "SE", "scandinavia": "SE",
    "germany": "DE", "deutschland": "DE", "austria": "AT", "switzerland": "CH", "dach": "DE",
    "netherlands": "NL", "belgium": "BE", "benelux": "NL", "luxembourg": "LU", "france": "FR", "spain": "ES",
    "portugal": "PT", "italy": "IT", "ireland": "IE", "united kingdom": "GB", "uk": "GB", "great britain": "GB",
    "england": "GB", "poland": "PL", "czechia": "CZ", "czech republic": "CZ", "estonia": "EE", "latvia": "LV",
    "lithuania": "LT", "united states": "US", "usa": "US", "us": "US", "canada": "CA", "australia": "AU",
    # every other EU/EEA country a public scout's visitor may name (C1 review I-1), and the Baltics' first country
    "bulgaria": "BG", "croatia": "HR", "cyprus": "CY", "greece": "GR", "hungary": "HU", "liechtenstein": "LI",
    "malta": "MT", "romania": "RO", "slovakia": "SK", "slovenia": "SI", "baltics": "EE",
}
# what a region name stands for — a region is several countries where ISO has one (``nordics`` is "SE" above, the
# first of them, because a search engine wants ONE country; a register lookup wants all of them)
REGIONS = {
    "nordics": ["SE", "NO", "DK", "FI", "IS"], "nordic": ["SE", "NO", "DK", "FI", "IS"],
    "scandinavia": ["SE", "NO", "DK"], "dach": ["DE", "AT", "CH"], "benelux": ["NL", "BE", "LU"],
    "baltics": ["EE", "LV", "LT"],
}
COUNTRY_TLD = {"SE": "se", "NO": "no", "FI": "fi", "DK": "dk", "DE": "de", "NL": "nl"}


def country_code(geographies: list[str]) -> str:
    """The first geography that maps to an ISO 3166-1 alpha-2 code — a country, a region's first country, or the
    country a named place lies in ("Stockholm" is SE, :data:`_PLACE_COUNTRY`) — what ``web_search``'s
    ``user_location`` wants, so results come from the target market and not from the US."""
    for geo in geographies:
        code = ISO.get(geo.strip().casefold()) or _PLACE_COUNTRY.get(_key(geo), "")
        if code:
            return code
    return ""


def _whole(geo: str) -> list[str]:
    """The countries ``geo`` names whole: a region's, or the one a country name or code stands for."""
    key = geo.strip().casefold()
    return REGIONS.get(key) or ([ISO[key]] if key in ISO else [])


def whole_countries(geographies: list[str]) -> list[str]:
    """ISO codes of every country the goal names WHOLE, regions expanded, and never of a place inside one — *what a
    register row's country proves*: a company on Sweden's register is in "Sweden" or the "Nordics", but whether it
    is in "Stockholm" only its own site can show (``discover.register_verdicts``; C1 review I-1)."""
    return list(dict.fromkeys(code for geo in geographies for code in _whole(geo)))


def target_countries(geographies: list[str]) -> list[str]:
    """ISO codes of every country the goal names, regions expanded, and of every country a named place lies in (a
    Swedish län opens Sweden's) — *which registers to open*. Whether a register row then meets the goal's geography
    is :func:`whole_countries`' answer, not this one's."""
    codes: list[str] = []
    for geo in geographies:
        place = _PLACE_COUNTRY.get(_key(geo))
        codes += _whole(geo) or ([place] if place else [])
    return list(dict.fromkeys(codes))


# ── where a public scout looks (C1; ledger Ruling 46) ────────────────────────
# A visitor may name up to five places in the scout's "where to look" field. Each must be a row of this closed table,
# matched exactly, and only the row's canonical value goes on — the English name the engine's prompts already use,
# which ``country_code`` and ``target_countries`` read. The visitor's own text never does: an instruction or a
# homoglyph has no row, and a place the table does not name is refused in words, never guessed at.

MAX_MARKETS = 5
_MAX_PLACE_CHARS = 64           # longer than any row: refused before it is normalised

# canonical name -> its other spellings: the Swedish name, the ISO 3166-1 alpha-2 code, and the ISO table's own
# aliases. The EU and the EEA, the UK, Switzerland (an ISO-table country), the US, Canada, Australia — and England,
# which the ISO table names too (as GB).
_COUNTRIES: dict[str, tuple[str, ...]] = {
    "Austria": ("Österrike", "AT"), "Belgium": ("Belgien", "BE"), "Bulgaria": ("Bulgarien", "BG"),
    "Croatia": ("Kroatien", "HR"), "Cyprus": ("Cypern", "CY"), "Czechia": ("Tjeckien", "Czech Republic", "CZ"),
    "Denmark": ("Danmark", "DK"), "Estonia": ("Estland", "EE"), "Finland": ("Suomi", "FI"),
    "France": ("Frankrike", "FR"), "Germany": ("Tyskland", "Deutschland", "DE"), "Greece": ("Grekland", "GR"),
    "Hungary": ("Ungern", "HU"), "Iceland": ("Island", "IS"), "Ireland": ("Irland", "IE"),
    "Italy": ("Italien", "IT"), "Latvia": ("Lettland", "LV"), "Liechtenstein": ("LI",),
    "Lithuania": ("Litauen", "LT"), "Luxembourg": ("Luxemburg", "LU"), "Malta": ("MT",),
    "Netherlands": ("Nederländerna", "The Netherlands", "Holland", "NL"), "Norway": ("Norge", "NO"),
    "Poland": ("Polen", "PL"), "Portugal": ("PT",), "Romania": ("Rumänien", "RO"), "Slovakia": ("Slovakien", "SK"),
    "Slovenia": ("Slovenien", "SI"), "Spain": ("Spanien", "ES"), "Sweden": ("Sverige", "SE"),
    "Switzerland": ("Schweiz", "CH"),
    "United Kingdom": ("Storbritannien", "Förenade kungariket", "Great Britain", "Britain", "UK", "GB"),
    "United States": ("USA", "Förenta staterna", "United States of America", "US"), "Canada": ("Kanada", "CA"),
    "Australia": ("Australien", "AU"), "England": (),
}
_REGION_NAMES: dict[str, tuple[str, ...]] = {
    "Nordics": ("Nordic", "Norden"), "Scandinavia": ("Skandinavien",), "DACH": (), "Benelux": (),
    "Baltics": ("Baltikum",), "EU": ("European Union", "Europeiska unionen"), "Europe": ("Europa",),
}
# Sweden's 21 län: the county's name (canonical — how the engine names a place) and the genitive of its official
# name, "<genitive> län"
_LAN = (
    ("Stockholm", "Stockholms"), ("Uppsala", "Uppsala"), ("Södermanland", "Södermanlands"),
    ("Östergötland", "Östergötlands"), ("Jönköping", "Jönköpings"), ("Kronoberg", "Kronobergs"), ("Kalmar", "Kalmar"),
    ("Gotland", "Gotlands"), ("Blekinge", "Blekinge"), ("Skåne", "Skåne"), ("Halland", "Hallands"),
    ("Västra Götaland", "Västra Götalands"), ("Värmland", "Värmlands"), ("Örebro", "Örebro"),
    ("Västmanland", "Västmanlands"), ("Dalarna", "Dalarnas"), ("Gävleborg", "Gävleborgs"),
    ("Västernorrland", "Västernorrlands"), ("Jämtland", "Jämtlands"), ("Västerbotten", "Västerbottens"),
    ("Norrbotten", "Norrbottens"),
)
_UNACCENTED = str.maketrans("åäöÅÄÖ", "aaoAAO")


def _key(text: str) -> str:
    """The form a place is matched in: NFKC, casefolded, every run of whitespace one space, none at the edges."""
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def _market_rows() -> dict[str, str]:
    """:data:`MARKETS`, built once from the tables above. Each spelling is also a row without its Swedish letters
    ("Vastra Gotaland") — a spelling of OURS, so the match stays exact: nothing a visitor types is folded. A spelling
    two places claim is a mistake in the tables, refused at import."""
    named = [(canonical, written) for canonical, others in (*_COUNTRIES.items(), *_REGION_NAMES.items())
             for written in (canonical, *others)]
    for county, genitive in _LAN:
        named += [(county, county), (county, f"{genitive} län"), (county, f"{county} County")]
    rows: dict[str, str] = {}
    for canonical, written in named:
        for spelling in (written, written.translate(_UNACCENTED)):
            key = _key(spelling)
            if rows.setdefault(key, canonical) != canonical:
                raise ValueError(f"{spelling!r} names both {rows[key]} and {canonical}")
    return rows


# every spelling a visitor may use, in its matched form (:func:`_key`) -> the canonical name the engine reads
MARKETS: dict[str, str] = _market_rows()

# a place inside a country, in its matched form -> that country: every spelling of a Swedish län the table holds is
# Sweden, so a län — the visitor's, or one the model read off a site — localises the search and opens Sweden's
# registers (``country_code``, ``target_countries``) instead of switching both off (C1 review I-1)
_COUNTIES = frozenset(county for county, _genitive in _LAN)
_PLACE_COUNTRY: dict[str, str] = {key: "SE" for key, place in MARKETS.items() if place in _COUNTIES}


def canonical_market(text: str) -> str | None:
    """The canonical name of the place ``text`` names — "Sweden" for "sverige", "SE" or "Sverige", "Stockholm" for
    "Stockholms län", "Nordics" for "nordic" — or ``None`` for anything that is not a row of :data:`MARKETS`.

    Exact: NFKC (a no-break space is a space, decomposed accents compose, full-width letters are letters),
    casefolded, whitespace collapsed, then one lookup and nothing looser — and exact is what refuses the rest. A
    homoglyph ("Sweden" written with U+0435, the Cyrillic small ie) is another letter; a bidirectional control, a
    zero-width or other invisible character, a control character that is not whitespace, is kept by all three steps —
    and a row is Latin letters and single spaces only, so such a text matches nothing, whatever it looks like. What
    comes back is always one of the table's own values, so the visitor's text never reaches the engine."""
    if len(text) > _MAX_PLACE_CHARS:
        return None
    return MARKETS.get(_key(text))
