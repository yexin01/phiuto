"""Where a goal's geography points: an ISO country for a place name, the countries a region stands for, and the web
suffix a country's companies usually use — and the closed list of places a public scout's visitor may name
(:data:`MARKETS`, :func:`canonical_market`).

Stdlib only, so anything may import it. It was three copies of one idea in three modules: ``context`` (the country a
search engine should answer from), ``discover`` (which registers to open, and which domains a company of that name
might own) and, by import, ``seed`` and ``strategy``.
"""

from __future__ import annotations

import re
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
# the EU's members and, with them, the rest of what "Europe" means to a seller here — in the order a capped run takes
# them (``discover`` reads registers for only so many countries)
_EU_MEMBERS = ["SE", "FI", "FR", "DK", "DE", "NL", "BE", "AT", "IE", "ES", "IT", "PL", "PT", "CZ", "EE", "LV", "LT",
               "LU", "BG", "HR", "CY", "GR", "HU", "MT", "RO", "SK", "SI"]
_EUROPE = ["SE", "NO", *_EU_MEMBERS[1:5], "GB", "CH", *_EU_MEMBERS[5:], "IS", "LI"]
# what a region name stands for — a region is several countries where ISO has one (``nordics`` is "SE" above, the
# first of them, because a search engine wants ONE country; a register lookup wants all of them). The EU and Europe
# have no row in ``ISO``: no one country stands for them.
REGIONS = {
    "eu": _EU_MEMBERS, "european union": _EU_MEMBERS, "europeiska unionen": _EU_MEMBERS,
    "europe": _EUROPE, "europa": _EUROPE,
    "nordics": ["SE", "NO", "DK", "FI", "IS"], "nordic": ["SE", "NO", "DK", "FI", "IS"],
    "scandinavia": ["SE", "NO", "DK"], "dach": ["DE", "AT", "CH"], "benelux": ["NL", "BE", "LU"],
    "baltics": ["EE", "LV", "LT"],
}
COUNTRY_TLD = {"SE": "se", "NO": "no", "FI": "fi", "DK": "dk", "DE": "de", "NL": "nl"}
# the language a company's own market is searched in
LANGUAGE = {"SE": "sv", "NO": "nb", "FI": "fi", "DK": "da", "IS": "is", "DE": "de", "AT": "de", "NL": "nl",
            "FR": "fr", "ES": "es", "IT": "it", "PL": "pl", "PT": "pt", "GB": "en", "IE": "en", "US": "en", "CA": "en",
            "AU": "en"}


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


# ── towns and cities ─────────────────────────────────────────────────────────
# Sweden's register holds a postal town and nothing finer, so a goal that names a län is read as the postal towns in it:
# the municipal seats and larger localities, not every postal address. A company with another postal town is missed by
# the register and left to search.
_SE_TOWNS: dict[str, str] = {
    "Stockholm": "Stockholm, Södertälje, Solna, Sundbyberg, Täby, Nacka, Huddinge, Tumba, Tullinge, Norsborg, Jakobsberg, "
                 "Järfälla, Sollentuna, Upplands Väsby, Märsta, Sigtuna, Arlandastad, Rosersberg, Norrtälje, Rimbo, "
                 "Hallstavik, Nynäshamn, Haninge, Handen, Vendelsö, Jordbro, Västerhaninge, Tyresö, Värmdö, Gustavsberg, "
                 "Saltsjö-Boo, Saltsjöbaden, Älta, Lidingö, Vallentuna, Danderyd, Djursholm, Stocksund, Enebyberg, Ekerö, "
                 "Åkersberga, Vaxholm, Bro, Kungsängen, Rönninge, Kista, Spånga, Bromma, Hässelby, Vällingby, "
                 "Hägersten, Johanneshov, Enskede, Enskededalen, Årsta, Bandhagen, Älvsjö, Skärholmen, Farsta, Sköndal, "
                 "Skarpnäck, Trångsund, Skogås, Segeltorp, Vårby",
    "Uppsala": "Uppsala, Enköping, Bålsta, Tierp, Östhammar, Gimo, Öregrund, Heby, Knivsta, Älvkarleby, Skutskär, "
               "Storvreta, Björklinge, Örbyhus, Alsike, Morgongåva",
    "Södermanland": "Nyköping, Eskilstuna, Torshälla, Katrineholm, Strängnäs, Flen, Oxelösund, Trosa, Vagnhärad, Gnesta, "
                    "Vingåker, Malmköping, Mariefred",
    "Östergötland": "Linköping, Norrköping, Motala, Mjölby, Finspång, Söderköping, Vadstena, Åtvidaberg, Kisa, Boxholm, "
                    "Valdemarsvik, Ödeshög, Ljungsbro, Skärblacka, Österbymo",
    "Jönköping": "Jönköping, Huskvarna, Värnamo, Nässjö, Vetlanda, Eksjö, Tranås, Gislaved, Anderstorp, Smålandsstenar, "
                 "Vaggeryd, Skillingaryd, Sävsjö, Aneby, Habo, Mullsjö, Gnosjö, Hillerstorp, Bankeryd",
    "Kronoberg": "Växjö, Ljungby, Älmhult, Alvesta, Markaryd, Tingsryd, Åseda, Lessebo, Lenhovda, Strömsnäsbruk, Ryd, "
                 "Urshult",
    "Kalmar": "Kalmar, Västervik, Oskarshamn, Nybro, Vimmerby, Hultsfred, Emmaboda, Borgholm, Mönsterås, Torsås, "
              "Högsby, Mörbylånga, Färjestaden, Gamleby, Virserum",
    "Gotland": "Visby, Slite, Hemse, Klintehamn, Fårösund, Romakloster",
    "Blekinge": "Karlskrona, Karlshamn, Ronneby, Sölvesborg, Olofström, Jämjö, Mörrum, Bräkne-Hoby, Kallinge",
    "Skåne": "Malmö, Helsingborg, Lund, Kristianstad, Landskrona, Trelleborg, Ängelholm, Hässleholm, Ystad, Eslöv, "
             "Höganäs, Vellinge, Höllviken, Staffanstorp, Lomma, Bjärred, Kävlinge, Arlöv, Åkarp, Svedala, Sjöbo, "
             "Skurup, Simrishamn, Tomelilla, Hörby, Höör, Osby, Broby, Perstorp, Klippan, Åstorp, Bjuv, Örkelljunga, "
             "Båstad, Svalöv, Löddeköpinge, Oxie, Limhamn, Bunkeflostrand, Dalby, Södra Sandby, Förslöv, Bromölla, "
             "Vinslöv, Tyringe, Skanör, Falsterbo",
    "Halland": "Halmstad, Varberg, Kungsbacka, Falkenberg, Laholm, Hyltebruk, Oskarström, Onsala, Särö, Vallda, "
               "Frillesås, Veddige",
    "Västra Götaland": "Göteborg, Borås, Trollhättan, Uddevalla, Skövde, Lidköping, Alingsås, Kungälv, Vänersborg, "
                       "Falköping, Mariestad, Mölndal, Mölnlycke, Partille, Lerum, Floda, Stenungsund, Lysekil, "
                       "Strömstad, Ulricehamn, Kinna, Skene, Tidaholm, Vara, Skara, Götene, Töreboda, Hjo, Tibro, "
                       "Karlsborg, Herrljunga, Vårgårda, Svenljunga, Tranemo, Bollebygd, Öckerö, Hönö, Nol, "
                       "Nödinge, Älvängen, Surte, Bohus, Lilla Edet, Färgelanda, Mellerud, Bengtsfors, Åmål, Munkedal, "
                       "Tanumshede, Kungshamn, Henån, Skärhamn, Gråbo, Askim, Västra Frölunda, Hisings Backa, "
                       "Hisings Kärra, Torslanda, Angered, Billdal, Landvetter, Härryda, Hindås, Kållered, Lindome, "
                       "Sävedalen, Jonsered, Olofstorp, Grästorp, Nossebro, Gullspång, Hova, Ed",
    "Värmland": "Karlstad, Kristinehamn, Arvika, Filipstad, Säffle, Hagfors, Torsby, Sunne, Forshaga, Skoghall, "
                "Hammarö, Kil, Grums, Storfors, Munkfors, Årjäng, Charlottenberg, Deje, Molkom",
    "Örebro": "Örebro, Karlskoga, Lindesberg, Kumla, Hallsberg, Nora, Askersund, Degerfors, Laxå, Kopparberg, "
              "Hällefors, Fjugesta, Odensbacken, Frövi, Vintrosa",
    "Västmanland": "Västerås, Köping, Sala, Fagersta, Arboga, Hallstahammar, Surahammar, Kungsör, Norberg, "
                   "Skinnskatteberg, Kolbäck",
    "Dalarna": "Falun, Borlänge, Ludvika, Avesta, Mora, Hedemora, Säter, Leksand, Rättvik, Orsa, Malung, Sälen, "
               "Älvdalen, Vansbro, Gagnef, Djurås, Smedjebacken, Idre, Grangärde, Krylbo",
    "Gävleborg": "Gävle, Sandviken, Hudiksvall, Söderhamn, Bollnäs, Ljusdal, Ockelbo, Hofors, Edsbyn, Alfta, Iggesund, "
                 "Delsbo, Färila, Valbo, Kilafors",
    "Västernorrland": "Sundsvall, Örnsköldsvik, Härnösand, Sollefteå, Kramfors, Timrå, Ånge, Matfors, Njurunda, Husum, "
                      "Bjästa",
    "Jämtland": "Östersund, Åre, Krokom, Strömsund, Sveg, Bräcke, Hammarstrand, Svenstavik, Järpen, Frösön",
    "Västerbotten": "Umeå, Skellefteå, Lycksele, Holmsund, Vännäs, Vindeln, Robertsfors, Nordmaling, Bjurholm, Norsjö, "
                    "Malå, Sorsele, Storuman, Vilhelmina, Dorotea, Åsele, Obbola, Sävar, Ursviken, Skelleftehamn, Bureå",
    "Norrbotten": "Luleå, Piteå, Boden, Kiruna, Gällivare, Kalix, Haparanda, Älvsbyn, Arvidsjaur, Arjeplog, Jokkmokk, "
                  "Pajala, Överkalix, Övertorneå, Gammelstad, Råneå, Malmberget, Södra Sunderbyn",
}
# town names that are also ordinary words or names elsewhere: read as part of their län, never as a goal of their own
_AMBIGUOUS_TOWNS = frozenset({"bro", "ed", "nora", "kil", "nol", "ryd", "hova", "sala", "habo", "vara", "floda", "husum"})


def _spellings(written: str) -> tuple[str, str]:
    """The matched forms of one spelling: as written, and without its Swedish letters."""
    return _key(written), _key(written.translate(_UNACCENTED))


# a town's matched form -> (its name as the register writes a postal town, its län)
_TOWNS: dict[str, tuple[str, str]] = {key: (town, county) for county, towns in _SE_TOWNS.items()
                                      for town in towns.split(", ") if town.casefold() not in _AMBIGUOUS_TOWNS
                                      for key in _spellings(town)}
_TOWNS["gothenburg"] = _TOWNS[_key("Göteborg")]

# major cities outside Sweden a goal may name in place of their country
_CITIES: dict[str, str] = {
    "NO": "Oslo, Bergen, Trondheim, Stavanger", "DK": "Copenhagen, København, Köpenhamn, Aarhus, Århus, Odense, Aalborg",
    "FI": "Helsinki, Helsingfors, Tampere, Turku, Oulu, Espoo", "IS": "Reykjavik",
    "DE": "Berlin, Hamburg, Munich, München, Cologne, Köln, Frankfurt, Stuttgart, Düsseldorf, Leipzig",
    "AT": "Vienna, Wien, Graz, Linz", "CH": "Zurich, Zürich, Geneva, Genève, Basel, Bern",
    "NL": "Amsterdam, Rotterdam, Utrecht, Eindhoven, The Hague", "BE": "Brussels, Bruxelles, Antwerp, Antwerpen, Ghent",
    "FR": "Paris, Lyon, Marseille, Toulouse, Lille, Nantes", "GB": "London, Manchester, Birmingham, Leeds, Glasgow",
    "IE": "Dublin, Cork", "ES": "Madrid, Barcelona, Valencia", "PT": "Lisbon, Lisboa, Porto",
    "IT": "Rome, Roma, Milan, Milano, Turin, Torino", "PL": "Warsaw, Warszawa, Kraków, Krakow, Wrocław, Gdańsk",
    "CZ": "Prague, Praha, Brno", "HU": "Budapest", "GR": "Athens", "EE": "Tallinn", "LV": "Riga", "LT": "Vilnius",
}
_CITY_COUNTRY: dict[str, str] = {key: code for code, cities in _CITIES.items() for city in cities.split(", ")
                                 for key in _spellings(city)}


def is_place(name: str) -> bool:
    """Is ``name`` a market, a Swedish town or a major city by the tables above (two-letter codes are not names)?"""
    key = _key(name)
    return len(key) > 2 and (key in MARKETS or key in _TOWNS or key in _CITY_COUNTRY)


# ── reading a goal's geography ───────────────────────────────────────────────
# A goal's geography is free text: a model's reading of the seller's site, or what a client typed. It is matched against
# the tables above and nothing is guessed: a text that names no country is told to the seller (``discover``).

# A place, or a short list of them. A longer text is read to here: the patterns below take the square of its length, on the
# event loop, many times a run.
_MAX_GEOGRAPHY_CHARS = 300
# words around a place's name that do not narrow it, what separates the places of a list, and what turns a name round
_AROUND = re.compile(r"^(?:(?:the|greater) )+|(?: (?:region|area|countries|market|markets))+$")
_LISTED = re.compile(r"\s*(?:[;/+&|]|\b(?:and|or|och|eller)\b)\s*", re.IGNORECASE)
_NOT_THERE = re.compile(r"\b(?:not|outside|except|excluding|without|utanför|förutom|exklusive|utom)\b", re.IGNORECASE)
_PART_OF = re.compile(r"\b(?:north|south|east|west|central|northern|southern|eastern|western)[ -]$", re.IGNORECASE)


def _codes(place: str) -> list[str]:
    """The countries of one canonical name of :data:`MARKETS` that is a country or a region."""
    return REGIONS.get(place.casefold()) or [ISO[place.casefold()]]


# the names looked for inside a longer text: countries and regions. Not a county or a town; of the two-letter codes,
# which are also words ("it", "no", "at"), only "US", "UK" and "EU" in capitals; "Island" is Iceland in Swedish only
_IN_TEXT: dict[str, list[str]] = {
    key: _codes(place) for key, place in MARKETS.items()
    if (len(key) > 2 and place not in _COUNTIES and key != "island") or key in ("us", "uk", "eu")}
_IN_TEXT |= {"northern ireland": ["GB"], "new england": ["US"]}       # not the country the name ends in
_IN_TEXT_NAMES = re.compile(r"(?<!\w)(?:(?-i:US|UK|EU)|" + "|".join(
    sorted((re.escape(key) for key in _IN_TEXT if len(key) > 2), key=len, reverse=True)) + r")(?!\w)", re.IGNORECASE)


def _named(name: str) -> tuple[list[str], bool] | None:
    """What one name on its own stands for: its countries, and whether it names them whole (a country, a region) or is a
    place inside one (a county, a town, a city). ``None`` for a name the tables do not hold."""
    key = _AROUND.sub("", _key(name).strip(" ."))
    place = MARKETS.get(key)
    if place and place not in _COUNTIES:
        return _codes(place), True
    code = _PLACE_COUNTRY.get(key) or ("SE" if key in _TOWNS else "") or _CITY_COUNTRY.get(key, "")
    return ([code], False) if code else None


def _one_line(geo: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", geo[:_MAX_GEOGRAPHY_CHARS]).split())


def _locate(geo: str) -> list[tuple[list[str], bool]]:
    """The places ``geo`` names, each as its countries and whether they are named whole."""
    text = _one_line(geo)
    alone = _named(text)
    if alone:
        return [alone]
    turned = _NOT_THERE.search(text)
    if turned:                                  # "Nordics except Iceland": only what stands before the exception
        text = text[:turned.start()]
    # a list of places, each perhaps with what it lies in: "Oslo, Norway and Sweden"
    items = [parts for item in _LISTED.split(text)
             if (parts := [_named(part) for part in item.split(",") if part.strip(" .")])]
    found: list[tuple[list[str], bool]] = []
    if all(all(parts) for parts in items):
        for parts in items:
            countries = [part for part in parts if part and part[1]]
            if len(countries) == len(parts):
                found += countries
            else:                               # "City, Country" opens the country and says nothing of all of it
                found += [(part[0], False) for part in countries or parts if part]
    else:                                       # other words as well: the countries and regions written in them
        for match in _IN_TEXT_NAMES.finditer(text):
            codes = _IN_TEXT[match.group().casefold()]
            # "Southern Sweden" is in Sweden; which countries "Northern Europe" is, is not ours to guess
            if codes not in (_EU_MEMBERS, _EUROPE) or not _PART_OF.search(text, 0, match.start()):
                found.append((codes, False))
    return [(codes, whole and not turned) for codes, whole in found]


def country_code(geographies: list[str]) -> str:
    """The first geography that maps to an ISO 3166-1 alpha-2 code — a country, a region's first country, or the
    country a named place lies in ("Stockholm" is SE) — what ``web_search``'s ``user_location`` wants, so results come
    from the target market and not from the US. The EU and Europe name no one country."""
    return next((codes[0] for geo in geographies for codes, _whole in _locate(geo)
                 if codes not in (_EU_MEMBERS, _EUROPE)), "")


def whole_countries(geographies: list[str]) -> list[str]:
    """ISO codes of every country the goal names WHOLE, regions expanded, and never of a place inside one — *what a
    register row's country proves*: a company on Sweden's register is in "Sweden" or the "Nordics", but whether it
    is in "Stockholm" or "Southern Sweden" only its own site can show (``discover.register_verdicts``; C1 review I-1)."""
    return list(dict.fromkeys(code for geo in geographies for codes, whole in _locate(geo) if whole for code in codes))


def target_countries(geographies: list[str]) -> list[str]:
    """ISO codes of every country the goal names, regions expanded, and of every country a named place lies in (a
    Swedish län or town, or a major city, opens its country's) — *which registers to open*. Whether a register row then
    meets the goal's geography is :func:`whole_countries`' answer, not this one's."""
    return list(dict.fromkeys(code for geo in geographies for codes, _whole in _locate(geo) for code in codes))


def swedish_areas(geographies: list[str]) -> list[str]:
    """The postal towns Sweden's register is to be read for, as it writes them — ``[]`` for the whole country: the goal
    names Sweden (or a region it is in) or a part of it no town list stands for, or names nothing in Sweden."""
    towns: list[str] = []
    for geo in (geo for geo in map(_one_line, geographies) if "SE" in target_countries([geo])):
        if _NOT_THERE.search(geo):              # "Sweden outside Stockholm": no town list says that
            return []
        for item in _LISTED.split(geo):
            found: list[str] = []
            for key in (_AROUND.sub("", _key(part).strip(" .")) for part in item.split(",")):
                place = MARKETS.get(key)
                if place in _COUNTIES:
                    found += _SE_TOWNS[place].split(", ")
                elif key in _TOWNS:
                    found.append(_TOWNS[key][0])
            if not found and "SE" in target_countries([item]):
                return []
            towns += found
    return list(dict.fromkeys(town.title() for town in towns))
