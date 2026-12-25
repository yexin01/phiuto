"""Overture Maps Places — an open places index the operator imports once and discovery reads locally (``docs/adr/0023``).

Why: the company registers list limited companies by industry class, and few of them hold a website. Trades, shops, clinics
and workshops are on the map with a website long before anything else lists them. Overture Maps publishes such places as
open data (CDLA-Permissive-2.0; some of its sources are under Apache-2.0 or CC0-1.0).

Build the index (free, no key). The export is made with the operator's own tool, here DuckDB; take ``<RELEASE>`` from
Overture's release calendar::

    INSTALL httpfs;
    LOAD httpfs;
    SET s3_region = 'us-west-2';
    COPY (
      SELECT id,
             names.primary                             AS name,
             taxonomy.primary                          AS category,
             basic_category,
             array_to_string(taxonomy.hierarchy, ';')  AS hierarchy,
             array_to_string(taxonomy.alternates, ';') AS alternates,
             confidence,
             operating_status,
             array_to_string(websites, ' ')            AS websites,
             addresses[1].country                      AS country,
             addresses[1].region                       AS region,
             addresses[1].locality                     AS locality,
             addresses[1].postcode                     AS postcode,
             array_to_string(list_distinct([s.dataset FOR s IN sources]), ';') AS datasets,
             array_to_string(list_distinct([s.license FOR s IN sources]), ';') AS licences
      FROM read_parquet('s3://overturemaps-us-west-2/release/<RELEASE>/theme=places/type=place/*')
      WHERE addresses[1].country = 'SE' AND len(websites) > 0
    ) TO 'places-se.csv.gz' (FORMAT csv, HEADER, COMPRESSION gzip);

    uv run python -m phiuto.places_overture import places-se.csv.gz --country SE

Columns read: ``id, name, category, confidence, operating_status, websites, country, datasets`` (all required) and
``basic_category, hierarchy, alternates, region, locality, postcode, licences`` (optional). Lists are ``;``-separated,
``websites`` space-separated. Any other column is ignored. The names follow the published Overture ``places`` schema;
neither the query nor the import has been run against a real extract.

What the index deliberately does **not** hold — decided at ingestion, so it never reaches disk:

* **E-mail addresses, phone numbers, social links, street addresses, coordinates**, whatever the file carries. A website
  on a social platform or a directory is no company's site and is not kept, nor is a query string or a fragment.
* **Places that read as one person's** (``namesafe.looks_personal`` on the name and the site), or whose name carries a
  way to reach someone.
* Places marked closed, under the confidence threshold, without a name, or without a website of their own: a row with no
  website can be neither a lead nor a website for another source's company.

A row is a lead to fetch, never a fact: it proves no size, no legal form and no registration number. In the professions
and trades where sole traders dominate (``places_osm.Sector.needs_form``) a sector search returns only names that carry a
legal form, the rule the OpenStreetMap adapter keeps.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import gzip
import ipaddress
import logging
import math
import re
import sqlite3
import sys
import time
import zlib
from collections.abc import Iterable, Iterator, Sequence
from contextlib import closing
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import IO, Any
from urllib.parse import urlsplit, urlunsplit

from . import contact, namesafe
from .apiclient import ApiUnavailable
from .places_osm import Sector, SECTORS, sectors_for
from .registers import RegisterHit, RegisterPage, RegisterQuery, _site, nace_class
from .untrusted import instructs
from .urls import isolated_site

log = logging.getLogger("phiuto.places_overture")

DB_NAME = "places_overture.sqlite3"
MIN_CONFIDENCE = 0.7            # Overture's own measure that the place exists; a row without one is dropped
MAX_ROWS = 400                  # the most companies one query of one run is served
LICENCE = "CDLA-Permissive-2.0 (Overture Maps Foundation); some source records carry other licences"
# there is no public page per place: the link a lead carries is where every source's licence and notice is listed
ATTRIBUTION_URL = "https://docs.overturemaps.org/attribution/"
_BASE_LICENCE = "CDLA-Permissive-2.0"
# the sources whose records are not under the theme's base licence (Overture's attribution page, December 2026)
_OTHER_LICENCES = {"foursquare": "Apache-2.0", "alltheplaces": "CC0-1.0"}
_REQUIRED = ("id", "name", "category", "confidence", "operating_status", "websites", "country", "datasets")
_NAME_MAX, _URL_MAX, _CATEGORIES_MAX = 200, 300, 20
_ID = re.compile(r"[A-Za-z0-9._:\-]{1,80}")
_COUNTRY = re.compile(r"[A-Z]{2}")
_CATEGORY = re.compile(r"[a-z0-9_]{1,60}")
_SOURCE = re.compile(r"[\w .\-]{1,40}")
_PLACE = re.compile(r"[^\W\d_][\w .,'’\-()/]{0,59}")
_REGION = re.compile(r"[A-Za-z0-9\-]{1,12}")
_POSTCODE = re.compile(r"[A-Za-z0-9 \-]{1,12}")
_SCHEME = re.compile(r"^https?://", re.I)
_HOST = re.compile(r"[\w\-]+(?:\.[\w\-]+)+")       # names with a dot, nothing that glued two addresses together

# The sectors the OpenStreetMap adapter already names (``places_osm.SECTORS``, which also holds the words of a plan that
# mean each one) as Overture categories. A row matches on any level of its taxonomy, so a parent covers its children.
# Taken from the published taxonomy of release 2026-10-21.0; as there, no individual practitioner is listed.
CATEGORIES: dict[str, tuple[str, ...]] = {
    "restaurant, café or bar": ("restaurant", "cafe", "coffee_shop", "bar", "pub", "fast_food_restaurant", "bistro", "diner",
                                "gastropub", "caterer"),
    "hotel or lodging": ("hotel", "hostel", "bed_and_breakfast", "inn", "lodge", "resort"),
    "dental clinic": ("dental_clinic",),
    "clinic or pharmacy": ("pharmacy", "primary_care_or_general_clinic", "walk_in_clinic", "urgent_care_clinic"),
    "veterinary practice": ("veterinary_care", "veterinarian"),
    "law firm": ("legal_service",),
    "accounting or tax firm": ("accountant", "bookkeeper", "tax_service"),
    "consultancy": ("business_consulting", "manufacturing_and_industrial_consultant"),
    "architecture or engineering firm": ("architect", "architectural_designer", "landscape_architect", "engineering_service",
                                         "civil_engineer", "mechanical_engineer", "structural_engineer"),
    "real estate agency": ("real_estate_agent", "commercial_real_estate", "property_management"),
    "insurance or financial firm": ("insurance_agency", "financial_advising", "mortgage_broker", "mortgage_lender"),
    "IT company": ("information_technology_company", "software_development", "it_service_and_computer_repair", "web_designer"),
    "marketing or advertising agency": ("marketing_agency", "advertising_agency", "public_relations",
                                        "internet_marketing_service", "b2b_advertising_and_marketing_service"),
    "recruitment or staffing firm": ("employment_agency", "temp_agency", "b2b_human_resource_service",
                                     "b2b_executive_search_consultants"),
    "construction or trade contractor": ("building_or_construction_service", "contractor", "builder", "carpenter",
                                         "ceiling_and_roofing_repair_and_service", "electrician", "hvac_service", "painting",
                                         "plumbing", "masonry_contractor", "road_contractor", "waterproofing"),
    "manufacturer or workshop": ("manufacturer", "machine_shop", "sawmill", "metal_plating_service", "brewery", "distillery",
                                 "winery"),
    "logistics or transport company": ("b2b_transportation_and_storage_service", "courier_and_delivery_service"),
    "automotive business": ("auto_dealer", "used_auto_dealer", "motorcycle_dealer", "truck_dealer", "automotive_repair",
                            "auto_body_shop", "tire_shop", "auto_parts_store"),
    "beauty or hair salon": ("beauty_salon", "hair_salon", "barber", "nail_salon", "day_spa"),
    "fitness centre": ("gym", "fitness_studio", "boxing_gym", "rock_climbing_gym"),
    "school or training provider": ("school", "driving_school", "language_school", "music_school",
                                    "vocational_and_technical_school", "tutoring_service"),
    "childcare": ("child_care_and_day_care", "kindergarten", "preschool"),
    "travel agency": ("travel_agent", "tour_operator"),
    "printer or photographer": ("printing_service", "commercial_printer", "photography_service", "sign_making",
                                "screen_printing_service"),
    "energy business": ("energy_company", "solar_installation", "electric_utility_provider", "energy_management_service",
                        "b2b_energy_and_utility_service"),
    "association or non-profit": ("charity_organization", "non_governmental_association", "private_association",
                                  "volunteer_association"),
}

# For a plan whose words name no sector above but whose NACE classes do: class or division → sector label.
_NACE: dict[str, str] = {
    **{f"{d:02d}": "manufacturer or workshop" for d in range(10, 34)},
    **{d: "construction or trade contractor" for d in ("41", "42", "43")},
    **{d: "logistics or transport company" for d in ("49", "50", "51", "52", "53")},
    **{d: "insurance or financial firm" for d in ("64", "65", "66")},
    "35": "energy business", "45": "automotive business", "9531": "automotive business", "55": "hotel or lodging",
    "56": "restaurant, café or bar", "62": "IT company", "63": "IT company", "68": "real estate agency", "6910": "law firm",
    "6920": "accounting or tax firm", "70": "consultancy", "71": "architecture or engineering firm",
    "73": "marketing or advertising agency", "75": "veterinary practice", "78": "recruitment or staffing firm",
    "79": "travel agency", "85": "school or training provider", "86": "clinic or pharmacy", "8623": "dental clinic",
    "8891": "childcare", "94": "association or non-profit", "9602": "beauty or hair salon", "9621": "beauty or hair salon",
    "9622": "beauty or hair salon", "9313": "fitness centre", "1812": "printer or photographer",
    "7420": "printer or photographer",
}

_SCHEMA = """
CREATE TABLE place (id TEXT PRIMARY KEY, name TEXT NOT NULL, name_fold TEXT NOT NULL, key TEXT NOT NULL,
                    country TEXT NOT NULL, region TEXT NOT NULL, region_code TEXT NOT NULL, locality TEXT NOT NULL,
                    locality_fold TEXT NOT NULL, postcode TEXT NOT NULL, website TEXT NOT NULL, site TEXT NOT NULL,
                    confidence REAL NOT NULL, category TEXT NOT NULL, categories TEXT NOT NULL, datasets TEXT NOT NULL,
                    licences TEXT NOT NULL, has_form INTEGER NOT NULL);
CREATE TABLE category (category TEXT NOT NULL, id TEXT NOT NULL);
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""
_INDEXES = """
CREATE INDEX place_key ON place(country, key);
CREATE INDEX category_id ON category(category, id);
"""


class ImportRefused(ValueError):
    """The file cannot be made into an index: what was there before stays."""


@dataclass
class ImportReport:
    rows_read: int = 0
    kept: int = 0
    malformed: int = 0           # a row the CSV reader or the checks on its own shape refused; the import goes on
    duplicates: int = 0          # one id twice
    other_country: int = 0
    closed: int = 0
    low_confidence: int = 0
    no_name: int = 0
    no_website: int = 0          # none, or only a social page or a directory entry
    personal: int = 0            # reads as one person's, or the name carries a way to reach someone: never written
    seconds: float = 0.0


@dataclass(frozen=True)
class IndexInfo:
    built: str
    places: int
    countries: str


def _fold_words(text: str) -> str:
    """The words of ``text``, folded, one space apart."""
    return " ".join(namesafe.fold(word) for word in re.findall(r"[^\W_]+", text))


def _refused_hosts() -> frozenset[str]:
    """Hosts whose pages are no company's own website: social platforms, directories and aggregators."""
    from .seed import _NOT_A_COMPANY_SITE  # here: seed brings the whole run context with it, which reading the index does not need

    return frozenset(contact.PROFILE_HOSTS | _NOT_A_COMPANY_SITE | {"goo.gl", "g.page"})


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


def _website(raw: str, refused: frozenset[str]) -> str:
    """The first address of the field that can be a company's own site; "" when none can. The query and the fragment are
    dropped (tracking, and where a name or an address hides), and so is a path that names a person."""
    for token in re.split(r"[\s;|]+", raw):
        url = _site(_SCHEME.sub(lambda m: m.group(0).lower(), token.strip("[]'\",;")))
        if not url or len(url) > _URL_MAX:
            continue
        try:
            parts = urlsplit(url)
            port = parts.port
        except ValueError:
            continue
        host = (parts.hostname or "").rstrip(".")
        labels = host.split(".")
        if (parts.username is not None or parts.password is not None or port not in (None, 80, 443) or not _HOST.fullmatch(host)
                or _is_ip(host) or any(".".join(labels[i:]) in refused for i in range(len(labels)))):
            continue
        return namesafe.safe_url(urlunsplit((parts.scheme, host, parts.path.rstrip("/"), "", "")))
    return ""


@lru_cache(maxsize=4096)          # an extract repeats its towns many thousand times
def _locality(value: str) -> str:
    """A town as a lead may show it. It is a stranger's text that reaches prompts and vouches for words in the name
    screen, so anything that is not plainly a place is left out."""
    text = " ".join(namesafe.clean(value).split())
    if not _PLACE.fullmatch(text) or instructs(text) or namesafe.looks_personal(text) or namesafe.has_contact(text):
        return ""
    return text


def _shaped(value: str, shape: re.Pattern[str]) -> str:
    text = value.strip()
    return text if shape.fullmatch(text) else ""


def _listed(value: str, shape: re.Pattern[str]) -> list[str]:
    """The distinct well-formed items of a ``;``-separated cell."""
    return list(dict.fromkeys(item for item in (part.strip() for part in value.split(";")) if shape.fullmatch(item)))


def _row(cells: dict[str, str], wanted: frozenset[str], min_confidence: float,
         refused: frozenset[str]) -> tuple[tuple[Any, ...], list[str]] | str:
    """One line of the export as the index keeps it and its categories — or the :class:`ImportReport` count it goes to.
    Everything the index may hold is named here; no other cell is read."""
    ident = cells["id"].strip()
    country = cells["country"].strip().upper()
    if not _ID.fullmatch(ident) or not _COUNTRY.fullmatch(country):
        return "malformed"
    if wanted and country not in wanted:
        return "other_country"
    if "closed" in cells["operating_status"].lower():
        return "closed"
    if not cells["confidence"].strip():
        return "low_confidence"
    try:
        confidence = float(cells["confidence"])
    except ValueError:
        return "malformed"
    if not (math.isfinite(confidence) and 0.0 <= confidence <= 1.0):
        return "malformed"
    if confidence < min_confidence:
        return "low_confidence"
    name = " ".join(namesafe.clean(cells["name"]).split())[:_NAME_MAX]
    if not name:
        return "no_name"
    website = _website(cells["websites"], refused)
    if not website:
        return "no_website"
    site = isolated_site(website)          # a tenant of a hosting platform is its own site, and its own label is read below
    if namesafe.looks_personal(name, site) or namesafe.has_contact(name):
        return "personal"
    primary = _shaped(cells["category"], _CATEGORY)
    categories = list(dict.fromkeys(
        [c for c in (primary, _shaped(cells.get("basic_category", ""), _CATEGORY)) if c]
        + _listed(cells.get("hierarchy", ""), _CATEGORY) + _listed(cells.get("alternates", ""), _CATEGORY)))[:_CATEGORIES_MAX]
    region = _shaped(cells.get("region", ""), _REGION).upper()
    locality = _locality(cells.get("locality", ""))
    return ((ident, name, f" {_fold_words(name)} ", namesafe.company_key(name), country, region, region.rpartition("-")[2],
             locality, _fold_words(locality), _shaped(cells.get("postcode", ""), _POSTCODE), website, site, confidence,
             primary, f";{';'.join(categories)};", ";".join(_listed(cells["datasets"], _SOURCE)[:10]),
             ";".join(_listed(cells.get("licences", ""), _SOURCE)[:10]), int(namesafe.has_legal_form(name))), categories)


def _records(reader: Iterator[list[str]], width: int, report: ImportReport) -> Iterator[list[str]]:
    """The file's rows of the header's width. A row the reader cannot parse is counted and passed over."""
    while True:
        try:
            row = next(reader)
        except StopIteration:
            return
        except csv.Error:
            report.rows_read += 1
            report.malformed += 1
            continue
        if not row:
            continue
        report.rows_read += 1
        if len(row) != width:
            report.malformed += 1
            continue
        yield row


def _open(path: Path) -> IO[str]:
    opener = gzip.open if path.name.lower().endswith(".gz") else open
    return opener(path, "rt", encoding="utf-8-sig", errors="replace", newline="")  # type: ignore[return-value]


def build_index(csv_path: Path, db_path: Path, *, countries: Iterable[str] = (),
                min_confidence: float = MIN_CONFIDENCE) -> ImportReport:
    """Read the export into a fresh index, then swap it in: a failed import, or one that keeps nothing, leaves the old
    index untouched. The filters of :func:`_row` are the personal-data boundary."""
    started = time.monotonic()
    report = ImportReport()
    wanted = frozenset(c.upper() for c in countries)
    refused = _refused_hosts()
    seen_countries: set[str] = set()
    tmp = db_path.with_suffix(".building")
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(tmp)
    try:
        con.executescript(_SCHEMA)
        with _open(csv_path) as handle:
            reader = csv.reader(handle)
            header = [column.strip().lower() for column in next(reader, [])]
            missing = [column for column in _REQUIRED if column not in header]
            if missing:
                raise ImportRefused(f"the file has no column {', '.join(missing)}: export it with the query in "
                                    "phiuto/places_overture.py")
            for row in _records(reader, len(header), report):
                kept = _row(dict(zip(header, row)), wanted, min_confidence, refused)
                if isinstance(kept, str):
                    setattr(report, kept, getattr(report, kept) + 1)
                    continue
                values, categories = kept
                if not con.execute(f"INSERT OR IGNORE INTO place VALUES ({_marks(values)})", values).rowcount:
                    report.duplicates += 1
                    continue
                con.executemany("INSERT INTO category VALUES (?,?)", [(c, values[0]) for c in categories])
                seen_countries.add(values[4])
                report.kept += 1
        if not report.kept:
            raise ImportRefused(f"no place passed the filters ({report.rows_read} rows read): the index was left as it was")
        con.executescript(_INDEXES)
        con.executemany("INSERT INTO meta VALUES (?,?)", [
            ("built_at", date.today().isoformat()), ("places", str(report.kept)),
            ("countries", ",".join(sorted(seen_countries))), ("min_confidence", str(min_confidence))])
        con.commit()
    except BaseException:
        con.close()
        tmp.unlink(missing_ok=True)
        raise
    con.close()
    tmp.replace(db_path)
    report.seconds = round(time.monotonic() - started, 1)
    return report


def _marks(values: Sequence[Any]) -> str:
    return ",".join("?" * len(values))


def _connect(db_path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)


def index_info(data_dir: Path) -> IndexInfo | None:
    """What the index in ``data_dir`` says about itself; None when there is none. Raises ``sqlite3.Error`` or ``KeyError``
    on a file that is not an index of this module."""
    db_path = data_dir / DB_NAME
    if not db_path.is_file():
        return None
    with closing(_connect(db_path)) as con:
        meta = dict(con.execute("SELECT key, value FROM meta").fetchall())
    return IndexInfo(meta["built_at"], int(meta["places"]), meta["countries"])


def _wanted(q: RegisterQuery) -> tuple[list[Sector], list[str]]:
    """A query as the sectors it means and the words to look for in names (the terms that mean no sector)."""
    sectors: list[Sector] = []
    phrases: list[str] = []
    for term in q.industry_terms:
        found = sectors_for((term,))
        sectors += [s for s in found if s not in sectors]
        phrase = _fold_words(term)
        if not found and len(phrase) >= 4:          # shorter is in too many names to mean anything
            phrases.append(phrase)
    if not sectors:
        labels = [_NACE.get(c) or _NACE.get(c[:2]) for c in (nace_class(code) for code in q.industry_codes) if c]
        sectors = [s for s in SECTORS if s.label in labels]
    return sectors, list(dict.fromkeys(phrases))


def _licence(datasets: str, licences: str) -> str:
    """The attribution that travels with a lead: the places theme's licence, any other licence a source of this record is
    under, and the sources it was made of."""
    names = [d for d in datasets.split(";") if d]
    other = {x for x in licences.split(";") if x} | {_OTHER_LICENCES[n.casefold()] for n in names if n.casefold() in _OTHER_LICENCES}
    other.discard(_BASE_LICENCE)
    text = " and ".join([_BASE_LICENCE, *sorted(other)])
    return f"{text}; data: {', '.join(names)}" if names else text


class OverturePlaces:
    """The register adapter over the local index. Like the OpenStreetMap one it is a lead list and not a register.
    ``areas`` (towns, or ISO 3166-2 region codes) narrows every query that names none of its own
    (``RegisterQuery.areas``); empty means the whole country."""

    code, name = "overture_places", "Overture Maps"
    licence = LICENCE
    countries: frozenset[str] = frozenset()
    filters_size = False
    official = False        # the ladder files its rows as directory leads (discover._from_register)

    def __init__(self, data_dir: Path, *, max_rows: int = MAX_ROWS) -> None:
        self.db_path = data_dir / DB_NAME
        self.max_rows = max(1, max_rows)
        self.areas: tuple[str, ...] = ()

    @property
    def present(self) -> bool:
        return self.db_path.is_file()

    def describe(self, uncovered: str = "") -> str:
        """This source's line in the plan. ``uncovered`` (the countries no national register reaches) is what discovery
        hands every source that describes itself; this one reads the same wherever it is asked."""
        return ("Overture Maps — places that state a website, in the sectors of your plan, from an open index imported on this "
                "server; free, incomplete, and each one is a lead to verify on its own site (CDLA-Permissive-2.0, some "
                "records under other licences)")

    def _where(self, q: RegisterQuery) -> tuple[str, list[str], list[Sector]]:
        sectors, phrases = _wanted(q)
        wants: list[str] = []
        args: list[str] = [q.country]
        for sector in sectors:
            ids = CATEGORIES.get(sector.label, ())
            if not ids:
                continue
            want = f"p.id IN (SELECT id FROM category WHERE category IN ({_marks(ids)}))"
            wants.append(f"({want} AND p.has_form = 1)" if sector.needs_form else want)
            args += ids
        for phrase in phrases:
            wants.append("p.name_fold LIKE ?")      # at the start of a word; a short one must be the whole word
            args.append(f"% {phrase} %" if len(phrase) < 5 else f"% {phrase}%")
        if not wants or not _COUNTRY.fullmatch(q.country or ""):
            return "", [], []
        where = f"p.country = ? AND ({' OR '.join(wants)})"
        areas = q.areas or self.areas               # the run's own (the towns discovery narrows a country to) first
        towns = [_fold_words(a) for a in areas if _fold_words(a)]
        if towns:
            codes = [a.strip().upper().rpartition("-")[2] for a in areas]
            where += f" AND (p.locality_fold IN ({_marks(towns)}) OR p.region_code IN ({_marks(codes)}))"
            args += towns + codes
        return where, args, sectors

    def _search(self, q: RegisterQuery) -> RegisterPage:
        where, args, sectors = self._where(q)
        if not where:
            return RegisterPage([], 0)
        start = q.page * q.limit
        try:
            with closing(_connect(self.db_path)) as con:
                total = int(con.execute(f"SELECT COUNT(DISTINCT p.site) FROM place p WHERE {where}", args).fetchone()[0])
                # one row per website: a chain's branches are one company. The bare columns come from the MAX() row
                rows = con.execute(
                    f"SELECT p.id, p.name, p.website, p.locality, p.category, p.categories, p.datasets, p.licences, "
                    f"MAX(p.confidence) AS best FROM place p WHERE {where} GROUP BY p.site "
                    "ORDER BY best DESC, p.name, p.id LIMIT ? OFFSET ?",
                    [*args, max(0, min(q.limit, self.max_rows - start)), start]).fetchall()
        except sqlite3.Error as exc:
            raise ApiUnavailable(f"Overture places index: {type(exc).__name__}") from exc
        hits = []
        for ident, name, website, locality, primary, categories, datasets, licences, _best in rows:
            sector = next((s.label for s in sectors if any(f";{c};" in categories for c in CATEGORIES.get(s.label, ()))),
                          primary.replace("_", " ") or "name match")
            hits.append(RegisterHit(
                name=name, orgnr=f"overture:{ident}", website=website, city=locality, sector=sector, country=q.country,
                register=self.name, licence=_licence(datasets, licences), source_url=ATTRIBUTION_URL))
        return RegisterPage(hits, total)

    async def count(self, q: RegisterQuery) -> int | None:
        return (await asyncio.to_thread(self._search, q)).total

    async def enumerate(self, q: RegisterQuery) -> RegisterPage:
        return await asyncio.to_thread(self._search, q)

    def _websites(self, name: str, city: str, country: str, limit: int) -> list[str]:
        key, town = namesafe.company_key(name), _fold_words(city)
        if not (key and town and country):
            return []
        try:
            with closing(_connect(self.db_path)) as con:
                rows = con.execute(
                    "SELECT website, MAX(confidence) AS best FROM place WHERE country = ? AND key = ? AND locality_fold = ? "
                    "GROUP BY site ORDER BY best DESC, website LIMIT ?", (country, key, town, limit)).fetchall()
        except sqlite3.Error as exc:
            log.warning("Overture places index could not be read for a website (%s)", type(exc).__name__)
            return []
        return [website for website, _best in rows]

    async def websites_for(self, name: str, city: str, country: str, *, limit: int = 3) -> list[str]:
        """CANDIDATE websites for a company another source knows by name and town and not by website: places with the
        same name (legal forms aside) in the same town and country. A candidate proves nothing — the caller confirms it
        on the site itself, as it does a guessed domain."""
        return await asyncio.to_thread(self._websites, name, city, country, limit)


def _confidence(text: str) -> float:
    value = float(text)
    if not 0.0 <= value <= 1.0:
        raise argparse.ArgumentTypeError("a number from 0 to 1")
    return value


def _country(text: str) -> str:
    code = text.strip().upper()
    if not _COUNTRY.fullmatch(code):
        raise argparse.ArgumentTypeError("an ISO 3166-1 alpha-2 code, e.g. SE")
    return code


def main(argv: Sequence[str] | None = None) -> int:
    from .config import get_settings

    parser = argparse.ArgumentParser(prog="python -m phiuto.places_overture",
                                     description="The local index of Overture Maps places (docs/adr/0023).")
    command = parser.add_subparsers(dest="command", required=True).add_parser(
        "import", help="build the index from a CSV export, replacing the one that is there")
    command.add_argument("file", type=Path, help="the export: .csv or .csv.gz")
    command.add_argument("--country", type=_country, action="append", default=[], help="keep only this country (repeatable)")
    command.add_argument("--min-confidence", type=_confidence, default=MIN_CONFIDENCE, help=f"default {MIN_CONFIDENCE}")
    args = parser.parse_args(argv)
    directory = get_settings().registers_path
    print(f"Importing into {directory / DB_NAME} …", flush=True)
    try:
        directory.mkdir(parents=True, exist_ok=True)
        r = build_index(args.file, directory / DB_NAME, countries=args.country, min_confidence=args.min_confidence)
    except (OSError, EOFError, zlib.error, csv.Error, sqlite3.Error, ImportRefused) as exc:    # csv: a header that is not CSV
        print(f"FAILED: {exc}", file=sys.stderr)
        return 1
    print(f"Done in {r.seconds}s: {r.kept:,} of {r.rows_read:,} rows indexed. Left out: {r.other_country:,} other countries, "
          f"{r.closed:,} closed, {r.low_confidence:,} under the confidence threshold, {r.no_name:,} without a name, "
          f"{r.no_website:,} without a website of their own, {r.personal:,} personal (never written), "
          f"{r.duplicates:,} duplicates, {r.malformed:,} malformed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
