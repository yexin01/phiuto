"""``register.enumerate`` from OpenStreetMap — businesses that are on the map AND state a website, in the sectors a plan names.

Why: the national registers list limited companies by industry class, and Wikidata lists the famous ones. Neither
reaches the long tail the leads people ask for — workshops, clinics, hotels, builders, agencies — in countries with no open
register. OpenStreetMap does: a volunteer-kept map whose business objects carry a ``website`` tag. This is the
policy-compliant way to the lists people reach for a Google Maps scraper to get (those tools break Google's terms, which
forbid saving its listings in a database of your own; see docs/PIPELINE-REVIEW-2026-10-11.md); the data here is published
for reuse, under the Open Database Licence.

What it is, as deliberately:

* **Off unless the operator switches it on** (``PHIUTO_OSM_PLACES=1``) and refused in public mode (``hosting``). What leaves
  is a country code and a tag set from the table below — **nothing a client or a visitor wrote, no company name, no
  address.** The query is built from this file's own vocabulary and nothing else.
* **A lead to fetch, never a fact.** A map object is a volunteer's claim; the row carries a name, a website and a town, and
  the pipeline verifies the company from its own site like any other lead. The row proves no size, no legal form, no
  registration number: its identifier is the map object's (``osm:node/123``), which ``discover._registration_number`` does
  not read as a company number.
* **Companies, not people.** OpenStreetMap has no legal form, and a sole trader's shop can be named after its owner. The
  sectors here are businesses rather than individual practitioners (no doctors, no physiotherapists); in the professions and
  trades where sole traders dominate (``Sector.needs_form``: lawyers, accountants, dentists, builders, consultants, hairdressers…)
  a row is kept only when its name carries a legal form; a row whose name or whose website reads as one person's own
  (``namesafe.looks_personal``) is dropped everywhere; and of each object **only** its name, its website and its town are
  read: never a phone number, an e-mail address, an operator, an owner or any other tag. The ladder files what is left as
  directory leads, so the company check of a visitor's scout (Ruling 61) still applies to them.
* **The public instance unless the operator names another** (``PHIUTO_OVERPASS_URL``): its usage policy is not written for
  commercial bulk use, so a commercial deployment should run or rent its own. Only the host configured is contacted.
* **Light on a free public service** (its policy: under 10 000 queries and 1 GB a day, a User-Agent that says who we are, a
  pause after HTTP 429): one query per country and sector set, the whole answer kept for the week and paged from memory, a
  25 s query timeout, one shared cool-down after any 429/504, and no retry.
* **A repeat run is not handed the same objects.** An answer that fills its row cap is the same first rows every time, so
  such a country is then asked one latitude band at a time (:data:`BANDS`), the band turning with the week and with each
  run that asked — one more query a run, each kept for the week like the whole answer, and never a larger row cap.
* **ODbL.** Every row carries the licence and its object's address (``https://www.openstreetmap.org/node/123``), so wherever
  a lead's source is shown, its attribution travels with it (© OpenStreetMap contributors). Taking a substantial part of the
  map into a database of one's own triggers the licence's share-alike duty: the rows kept here are the cached query answers of
  a seller's own run, not a database anyone is handed, and an operator who changes that should read the licence first.

Shapes were checked against a live response on 2026-10-11 (``nwr["website"]["office"]`` in a Lund bounding box:
``{"elements":[{"type":"node","id":…,"lat":…,"lon":…,"tags":{"name":…,"office":"it","website":…}}]}``; a way or a relation
carries ``center`` instead of ``lat``/``lon``, and no geometry is requested).
"""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass
from datetime import date
from urllib.parse import urlsplit

from . import namesafe
from .apiclient import ApiClient, ApiUnavailable
from .registers import RegisterHit, RegisterPage, RegisterQuery, _Cached, _site, nace_class
from .store import Store
from .urls import isolated_site

log = logging.getLogger("phiuto.places_osm")

OVERPASS_HOST = "overpass-api.de"
_ENDPOINT = f"https://{OVERPASS_HOST}/api/interpreter"
QUERY_TIMEOUT_S = 25                # the query's own limit, asked of the server; the transfer gets a few seconds more
COOLDOWN_S = 60.0                   # after a 429/504 nobody in this process asks again for this long (policy: pause 30 s)
MAX_SECTORS_PER_QUERY = 3
MAX_ROWS = 400                      # the most elements one query returns (``out … N``)
LICENCE = "ODbL 1.0 — © OpenStreetMap contributors"
_NEXT_OK: list[float] = [0.0]       # process-wide, like apiclient._LAST_REQUEST: one egress IP, one shared "slow down"
_COUNTRY = re.compile(r"[A-Z]{2}")
_SAFE = re.compile(r"[a-z_]+(?:\|[a-z_]+)*")        # a tag key or a value (or an alternation of values) of the table below
_SITE_KEYS = ("website", "contact:website", "url")       # the tags an object states its website with, in the order read
# Latitude edges of the bands a capped country is asked in, southern edge first: mainland only, cut narrower where more
# people live. A country that is not here is asked whole.
BANDS: dict[str, tuple[float, ...]] = {
    "SE": (55.2, 57.0, 58.6, 59.5, 69.1), "NO": (57.9, 59.5, 60.2, 61.5, 71.2), "FI": (59.7, 60.5, 61.6, 63.0, 70.1),
    "DK": (54.5, 55.5, 56.2, 57.8), "DE": (47.2, 48.8, 50.2, 51.4, 52.6, 55.1), "NL": (50.7, 51.8, 52.3, 53.6),
    "BE": (49.4, 50.6, 51.0, 51.6), "AT": (46.3, 47.3, 48.0, 49.1), "CH": (45.8, 46.8, 47.4, 47.9),
    "FR": (41.3, 44.5, 47.0, 48.7, 51.1), "GB": (49.8, 51.4, 52.6, 54.0, 60.9),
}


def _week() -> int:
    return date.today().isocalendar()[1]


@dataclass(frozen=True)
class Sector:
    label: str                                  # what a lead's note says it was found as
    stems: tuple[str, ...]                      # plan terms that mean it: a word that STARTS with a stem matches
    tags: tuple[tuple[str, str], ...]           # (key, "value" or "a|b|c"): any one of them
    needs_form: bool = False                    # a profession or a trade, where sole traders dominate: a row is kept only when
                                                # its name carries a legal form (OpenStreetMap has no legal form of its own)


SECTORS: tuple[Sector, ...] = (
    Sector("restaurant, café or bar", ("restaurant", "cafe", "café", "coffee", "catering", "hospitality", "dining", "bar",
                                       "pub"),
           (("amenity", "restaurant|cafe|bar|pub|fast_food"), ("craft", "caterer"))),
    Sector("hotel or lodging", ("hotel", "lodging", "accommodation", "hostel", "hospitality"),
           (("tourism", "hotel|hostel|guest_house|motel|apartment"),)),
    Sector("dental clinic", ("dental", "dentist", "orthodont"), (("amenity", "dentist"), ("healthcare", "dentist")), needs_form=True),
    Sector("clinic or pharmacy", ("clinic", "medical", "healthcare", "pharmac", "wellness"),
           (("amenity", "clinic|pharmacy"), ("healthcare", "clinic|pharmacy"))),
    Sector("veterinary practice", ("veterinar", "vet"), (("amenity", "veterinary"),), needs_form=True),
    Sector("law firm", ("law", "legal", "lawyer", "attorney", "solicitor"), (("office", "lawyer|notary"),), needs_form=True),
    Sector("accounting or tax firm", ("account", "bookkeep", "audit", "tax"), (("office", "accountant|tax_advisor"),), needs_form=True),
    Sector("consultancy", ("consult", "advisory", "advisor"), (("office", "consulting|company"),), needs_form=True),
    Sector("architecture or engineering firm", ("architect", "engineering", "engineer"), (("office", "architect|engineer"),), needs_form=True),
    Sector("real estate agency", ("real estate", "estate", "property", "realtor", "realty"), (("office", "estate_agent"),)),
    Sector("insurance or financial firm", ("insurance", "financ", "wealth", "mortgage", "lending"),
           (("office", "insurance|financial|financial_advisor"),)),
    Sector("IT company", ("software", "saas", "technology", "tech", "information technology", "it services", "digital"),
           (("office", "it|software"),), needs_form=True),
    Sector("marketing or advertising agency", ("marketing", "advertis", "creative agency", "branding", "pr agency"),
           (("office", "advertising_agency|marketing|public_relations"),), needs_form=True),
    Sector("recruitment or staffing firm", ("recruit", "staffing", "hr", "human resources", "employment"),
           (("office", "employment_agency"),), needs_form=True),
    Sector("construction or trade contractor", ("construction", "contractor", "builder", "renovation", "roofing", "plumb",
                                                 "electric", "hvac", "heating", "painting", "carpent", "joiner"),
           (("craft", "builder|carpenter|roofer|plumber|electrician|hvac|plasterer|painter|tiler|glaziery|joiner|insulator"),
            ("office", "construction_company")), needs_form=True),
    Sector("manufacturer or workshop", ("manufactur", "industrial", "factory", "fabricat", "machining", "workshop",
                                        "metalwork", "engineering works", "production"),
           (("industrial", "factory|machine_shop|engineering|metal_processing|manufacturing"),
            ("craft", "metal_construction|machinery|sawmill|brewery|distillery|winery|electronics_repair"))),
    Sector("logistics or transport company", ("logistic", "transport", "freight", "shipping", "courier", "warehous", "haulage"),
           (("office", "logistics|forwarding"), ("industrial", "warehouse|logistics"))),
    Sector("automotive business", ("automotive", "car", "vehicle", "garage", "tyre", "tire", "dealership"),
           (("shop", "car|car_repair|car_parts|tyres|motorcycle|truck"),)),
    Sector("beauty or hair salon", ("beauty", "hair", "hairdress", "salon", "spa", "barber", "cosmetic"),
           (("shop", "hairdresser|beauty"),), needs_form=True),
    Sector("fitness centre", ("fitness", "gym", "yoga"), (("leisure", "fitness_centre|sports_centre"),)),
    Sector("school or training provider", ("school", "training", "education", "tutor", "academy", "driving"),
           (("amenity", "school|language_school|driving_school|training|music_school"),)),
    Sector("childcare", ("childcare", "daycare", "kindergarten", "nursery", "preschool"), (("amenity", "kindergarten|childcare"),)),
    Sector("travel agency", ("travel", "tour"), (("shop", "travel_agency"), ("office", "travel_agent"))),
    Sector("printer or photographer", ("print", "photograph", "signage"), (("craft", "printer|photographer|sign_maker"),), needs_form=True),
    Sector("energy business", ("energy", "solar", "utility", "utilities"), (("office", "energy_supplier"),
                                                                              ("craft", "electrician"))),
    Sector("association or non-profit", ("non-profit", "nonprofit", "ngo", "association", "foundation", "charity"),
           (("office", "association|ngo|foundation|charity"),)),
)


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

# Words of a plan's term that say nothing about which trade is meant: a "software industry" makes software, not things
GENERIC_WORDS = frozenset({"industry", "industries", "sector", "sectors", "business", "businesses", "company",
                           "companies", "firm", "firms", "services"})


def _means(stem: str, words: list[str], phrase: str) -> bool:
    """A stem of several words is a phrase of the term. A short stem is a whole word or its plural ("bar" is "bars", not
    "barber"); a longer one is the start of one ("restaurant" is "restaurants")."""
    if " " in stem:
        return f" {stem} " in phrase
    return any(w in (stem, stem + "s") or (len(stem) >= 5 and w.startswith(stem)) for w in words)


def sectors_for(terms: tuple[str, ...]) -> list[Sector]:
    """The table's sectors a plan's industry terms mean, in the order the plan gave them; at most
    :data:`MAX_SECTORS_PER_QUERY`. A term the table does not know matches nothing: the answer is "no places", never a guess."""
    found: list[Sector] = []
    for term in terms:
        words = re.findall(r"[a-zà-ÿ\-]+", term.casefold())
        phrase = " " + " ".join(words) + " "        # whole: a stem of several words may hold a generic one ("it services")
        telling = [w for w in words if w not in GENERIC_WORDS]
        for sector in SECTORS:
            if sector not in found and any(_means(stem, telling, phrase) for stem in sector.stems):
                found.append(sector)
    return found[:MAX_SECTORS_PER_QUERY]


def sectors_of_codes(codes: tuple[str, ...]) -> list[Sector]:
    """The table's sectors a plan's NACE classes stand for, for a plan whose words name none ("plastics industry")."""
    labels = [_NACE.get(c) or _NACE.get(c[:2]) for c in (nace_class(code) for code in codes) if c]
    return [s for s in SECTORS if s.label in labels]


def overpass_endpoint(url: str = "") -> tuple[str, str]:
    """``(interpreter address, host)`` to ask: the public instance when ``url`` is empty, else the operator's own. Raises
    ValueError on anything that is not a plain http(s) address; the message does not repeat it (it may hold a password)."""
    url = (url or "").strip() or _ENDPOINT
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        usable = bool(parts.scheme in ("http", "https") and host and "*" not in host and parts.username is None
                      and parts.password is None and not parts.query and not parts.fragment and parts.port != 0)
    except ValueError:                           # an address that cannot be read, or a port that is not one
        usable = False
    if not usable:
        raise ValueError("PHIUTO_OVERPASS_URL must be the http(s) address of an Overpass interpreter "
                         "(https://host/api/interpreter), without a user name, a query or a fragment")
    return url, host


def overpass_query(country: str, sectors: list[Sector], limit: int = MAX_ROWS, band: int | None = None) -> str:
    """The Overpass QL for ``sectors`` in ``country``: every map object (node, way or relation) carrying one of the tags and
    a website tag, name and town only — in one of the country's latitude bands when ``band`` says which. Built from the
    tables above and a validated country code; raises on anything else, so no text from outside this file reaches the
    server."""
    if not _COUNTRY.fullmatch(country):
        raise ValueError("not an ISO 3166-1 alpha-2 country code")
    within = ""
    if band is not None:
        south, north = BANDS[country][band:band + 2]
        within = f"({south},-180,{north},180)"
    statements: list[str] = []
    for sector in sectors:
        for key, value in sector.tags:
            if not (_SAFE.fullmatch(key) and _SAFE.fullmatch(value)):
                raise ValueError("a tag outside the table's alphabet")
            match = f'["{key}"~"^({value})$"]' if "|" in value else f'["{key}"="{value}"]'
            for site in _SITE_KEYS:
                statements.append(f'nwr(area.a){match}["{site}"]{within};')
    return (f'[out:json][timeout:{QUERY_TIMEOUT_S}];area["ISO3166-1"="{country}"][admin_level=2]->.a;'
            f'({"".join(statements)});out center tags {int(limit)};')


class OsmPlaces(_Cached):
    """The register adapter. Like Wikidata it is global and cannot say how many places match."""

    code, name = "osm_places", "OpenStreetMap"
    licence = LICENCE
    countries: frozenset[str] = frozenset()
    filters_size = False
    official = False        # a map, not a register: the ladder files its rows as directory leads (discover._from_register)

    def __init__(self, api: ApiClient, store: Store | None, *, max_rows: int = MAX_ROWS, url: str = "") -> None:
        super().__init__(api, store)
        self.endpoint, self.host = overpass_endpoint(url)
        self.max_rows = max(1, min(max_rows, MAX_ROWS))
        self._answers: dict[str, RegisterPage] = {}

    async def _count(self, q: RegisterQuery) -> int | None:
        return None

    async def _all(self, country: str, sectors: list[Sector]) -> RegisterPage:
        """What one run reads for a country and sector set, kept in memory so that :meth:`_enumerate` pages through one
        answer: the whole country's, or — where that fills the cap and so never changes — one band's."""
        key = f"register://{self.code}?country={country}&rows={self.max_rows}&sectors=" + ",".join(sorted(s.label for s in sectors))
        if key in self._answers:
            return self._answers[key]
        page = await self._kept(key, country, sectors)
        if page.total is None and country in BANDS:
            slot = self._turn(country, sectors) % len(BANDS[country])        # len(edges) - 1 bands, and the whole
            if slot:
                try:
                    page = await self._kept(f"{key}&band={slot - 1}", country, sectors, band=slot - 1)
                except ApiUnavailable as exc:
                    log.info("a band of the map was not read, the whole answer stands: %s", type(exc).__name__)
        self._answers[key] = page
        return page

    async def _kept(self, key: str, country: str, sectors: list[Sector], band: int | None = None) -> RegisterPage:
        """One answer, from the payload store while it is a week old or less, else asked and kept."""
        page = self._cache_get(key)
        if page is None:
            page = await self._ask(country, sectors, band)
            self._cache_put(key, page)
        return page

    def _turn(self, country: str, sectors: list[Sector]) -> int:
        """Which part of a capped country this run reads: it moves on with the week, and with every run that asked
        while the count of them is still kept (the store's retention drops it after a quiet week)."""
        if self.store is None:
            return _week()
        key = f"register://{self.code}/turn?country={country}&sectors=" + ",".join(sorted(s.label for s in sectors))
        row = self.store.get_payload(key)
        try:
            asked = int(json.loads(row["body"])["asked"]) if row else 0
        except (ValueError, TypeError, KeyError):
            asked = 0
        self.store.put_payload(key, key, 200, "application/json", json.dumps({"asked": asked + 1}))
        return _week() + asked

    async def _ask(self, country: str, sectors: list[Sector], band: int | None = None) -> RegisterPage:
        if time.monotonic() < _NEXT_OK[0]:
            raise ApiUnavailable(f"{self.host}: cooling down after a refusal")
        try:
            data = await self.api.get_json(self.endpoint,
                                           {"data": overpass_query(country, sectors, self.max_rows, band)},
                                           timeout_s=QUERY_TIMEOUT_S + 5)
            if "runtime error" in str(data.get("remark") or "").lower():
                # HTTP 200 with a half answer: the server ran out of time or memory. Not an empty list, and not kept.
                raise ApiUnavailable(f"{self.host}: the query did not finish", status=504)
        except ApiUnavailable as exc:
            if exc.status in (429, 503, 504):
                _NEXT_OK[0] = time.monotonic() + COOLDOWN_S
            raise
        hits = rows_from(data, country, sectors)
        return RegisterPage(hits, len(hits) if len(data.get("elements") or []) < self.max_rows else None)   # None: it hit its cap

    async def _enumerate(self, q: RegisterQuery) -> RegisterPage:
        sectors = sectors_for(q.industry_terms) or sectors_of_codes(q.industry_codes)[:MAX_SECTORS_PER_QUERY]
        if not sectors or not _COUNTRY.fullmatch(q.country or ""):
            return RegisterPage([], None)
        whole = await self._all(q.country, sectors)
        start = q.page * q.limit
        return RegisterPage(whole.hits[start:start + q.limit], whole.total)


def _sector_of(tags: dict[str, str], sectors: list[Sector]) -> Sector:
    for sector in sectors:
        for key, value in sector.tags:
            if tags.get(key) in value.split("|"):
                return sector
    return sectors[0]


def rows_from(data: dict, country: str, sectors: list[Sector]) -> list[RegisterHit]:
    """The register rows of one Overpass answer: a name, a website and a town of each object, one row per website domain,
    people's own businesses left out. Reads nothing else of the object."""
    hits: list[RegisterHit] = []
    seen: set[str] = set()
    for element in data.get("elements") or []:
        tags = element.get("tags") or {}
        kind, ident = str(element.get("type") or ""), element.get("id")
        if kind not in ("node", "way", "relation") or not isinstance(ident, int):
            continue
        name = " ".join(str(tags.get("name") or "").split())
        stated = str(tags.get("website") or tags.get("contact:website") or tags.get("url") or "")
        site = _site(stated.partition(";")[0])          # the map's own way of giving a tag several values
        # keyed as discovery keys a company: two tenants of one platform are two sites, and one of them may be a person's
        domain = isolated_site(site) if site else ""
        if not name or not domain or domain in seen or namesafe.looks_personal(name, domain):
            continue
        sector = _sector_of(tags, sectors)
        if sector.needs_form and not namesafe.has_legal_form(name):
            continue                                    # a sole practitioner or a one-man trade: not indexed
        seen.add(domain)
        hits.append(RegisterHit(
            name=name, orgnr=f"osm:{kind}/{ident}", website=site, city=" ".join(str(tags.get("addr:city") or "").split()),
            sector=sector.label, country=country, register=OsmPlaces.name, licence=LICENCE,
            source_url=f"https://www.openstreetmap.org/{kind}/{ident}"))
    return hits
