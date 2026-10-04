"""``market.size`` — how many companies a segment holds, and why-now market context, from official statistics.

A register (:mod:`phiuto.registers`) lists the companies that exist, one page at a time. This module
answers the question a seller asks first — how many are there? — "2,034 Swedish enterprises in NACE
division 62 with 10+ employees (Statistics Sweden, 2025)". That count is the denominator for the segment
table and for an honest coverage line (the official count, then the scout's own RUN-WIDE numbers: "in total,
across every market and segment it searched, this scout examined 60 companies and qualified 14"), and it
comes from the office that counts them, dated and cited:

============  ================================================  ==============  ====================================
source        dataset                                           counts          licence
============  ================================================  ==============  ====================================
``scb``       Statistics Sweden, table TAB5166 (Sweden)         enterprises     CC0 1.0
``ssb``       Statistics Norway, table 07091 (Norway)           establishments  CC BY 4.0 (credit, say what changed)
``eurostat``  Eurostat ``sbs_sc_ovw`` (EU27 + EFTA; fallback)   enterprises     reuse with acknowledgement
============  ================================================  ==============  ====================================

Why-now context lines — about a market, never about a company — come from Eurostat alone, picked from the
seller's category by a fixed map (:data:`CATEGORY_INDICATORS`) and written from fixed templates: business
births (``bd_size``, per NACE division), the job vacancy rate (``jvs_a_rate_r2``, per NACE *section* only),
and enterprise use of AI (``isoc_eb_ai``), business software (``isoc_eb_iip``) and cloud services
(``isoc_cicce_use``). The last three are national averages from Eurostat's ICT usage survey, for enterprises
with 10+ persons employed in NACE Rev. 2 sections C to N except K, plus group 95.1 — no agriculture, mining,
finance, public administration, education, health, arts or other services — so they are not shown for a
segment in a section the survey leaves out.

Shapes: every data query this module sends was made live on 2026-09-29 in exactly this form — only the
country, the division and the start year vary — and each answer is a test fixture (``tests/fixtures/extras/
marketsize/_provenance.json`` lists the GETs). The Eurostat data-browser page used as ``source_url`` answered
200 for ``sbs_sc_ovw``, and SCB's own HTML table of the same query (``outputFormat=html``, the SCB
``source_url``) answered 200 through the streamed path this module uses (``ApiClient.get_bytes``, ``Accept:
*/*``). The same data-browser URL pattern for the other datasets, and SSB's StatBank page
``https://www.ssb.no/en/statbank/table/07091``, were not opened. JSON-stat is decoded exactly
(:func:`decode_jsonstat`): the research sweep that found these tables mis-read the flat index twice.

Two traps this module is built around:

* **Two classifications.** The registers moved to NACE Rev. 2.1 in 2025; these statistics are NACE Rev. 2
  (SNI 2007 and SIC2007 are Rev. 2 at this level). Work is done at the 2-digit DIVISION, which most
  divisions keep; ``data/marketsize_nace.json`` marks the ones where Rev. 2.1 moved classes: an 'approx'
  division is counted and marked approximate, a 'split' one (45, 60, 63, 70, 73, 95) is refused. That table
  is Phiuto's own reading, NOT Eurostat's official correspondence table.
* **Different populations.** SCB counts units registered for VAT, preliminary tax or as an employer (sole
  traders included at size 0), SSB counts establishments, Eurostat counts enterprises sized by persons
  employed, and business demography (``bd_size``) is yet another population. Every figure carries its
  dataset, unit, year and size band; nothing here divides one population by another, and :func:`sum_sizes`
  refuses to add across them.

Bounded and polite: a study stops starting requests in time to end by its own deadline, each request has a
wall-clock bound (the publishers' spacing included) and is streamed and cut off at :data:`MAX_BYTES`, each
publisher's published rate limit is kept by this module whatever the client's spacing
(:data:`HOST_MIN_INTERVAL_S`), a refusal (an HTTP error, an unreadable or oversize answer) is remembered for an
hour and an empty answer for a day, an answer is decoded off the event loop, and two studies of the SAME
workspace asking the same question at once send one request. Studies of different workspaces never share a
request, and so never learn that another workspace is asking; a study that joined another's request takes only a
real answer from it, never the other's cancellation or timeout.

Personal data: none is asked for — these are aggregates — and the ``extension.contact`` block PxWeb returns
(a statistician's name, phone and e-mail) is never read. Only numbers, category codes, years and the
dataset's ``updated`` date are taken from an answer; every sentence is one of Phiuto's fixed templates, and
the payload cache holds the reduced numbers, never a response.

Final review round (2026-09-30). No string of a response leaves this module: the NACE labels, the publishers' names and
the country names are Phiuto's own tables (``data/marketsize_nace.json``, :data:`_PUBLISHERS`, :data:`COUNTRY_NAMES`), the
sentences are fixed templates filled from them and from numbers, and what the answer contributes is a count, a year of four
ASCII digits, a status flag of ``b``, ``e`` or ``p`` and an ``updated`` date that must be ``YYYY-MM-DD`` — a hostile label,
title, note, annotation, source or ``extension`` changes nothing that is returned (the tests replay every string of the review
into every one of those slots and compare the output with the honest answer's, whole). Even so the finished sentences pass
:func:`~phiuto.extras_types.screen_text` in addition to ``namesafe`` (:func:`_screened`), the table is screened when it is
loaded (:func:`divisions`), and every URL that is returned or recorded is refused when it hides whitespace, a control or an
invisible character once decoded (:func:`_link_ok`): the URLs are built from table codes, and a table can be edited.
"""

from __future__ import annotations

import asyncio
import html
import json
import logging
import math
import re
import sqlite3
import time
import unicodedata
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from itertools import islice
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Literal
from urllib.parse import unquote_plus, urlencode, urlparse

from . import namesafe
from .apiclient import ApiClient, ApiUnavailable, expected_shape
from .extras_types import SourceRow, quietly, screen_text

if TYPE_CHECKING:
    from .store import Store

log = logging.getLogger("phiuto.marketsize")

MARKETSIZE_HOSTS = frozenset({"ec.europa.eu", "statistikdatabasen.scb.se", "data.ssb.no"})
LANE = "registers"                 # the closest lane in extras_types.LANES; the integration note asks for:
REQUESTED_LANE = "statistics"
CACHE_DAYS = 30                    # the tables change once a year; a month-old answer is still the answer
EMPTY_TTL = timedelta(days=1)      # an answer with nothing for this market: asked again tomorrow
NEGATIVE_TTL = timedelta(hours=1)  # a refusal (an HTTP error, an unreadable or oversize answer): not asked for an hour
CLOCK_SKEW = timedelta(hours=1)    # a cache row dated later than now + this is a miss (a clock ran ahead)
MAX_COUNTRIES = 5                  # markets counted per study: the Nordics, the largest region, whole; the rest: omitted
MAX_CONTEXT_COUNTRIES = 2          # markets that also get why-now lines
MAX_CONTEXT_LINES = 3              # lines per market
MAX_CALLS_PER_STUDY = 12           # requests per study, across every host
MAX_CALLS_PER_QUERY = 4            # the budget a lone segment_size / segment_context call gets
MAX_BYTES = 1_000_000              # streamed and cut off here; the largest answer to a module query live was 26 KB
MAX_CELLS = 10_000                 # a JSON-stat cube larger than this is refused before it is walked; the largest live
                                   # answer is 3,840 cells (bd_size); 10,000 cost under 50 ms, off the event loop
MAX_DIMS = 16
MAX_DEPTH = 16                     # the live documents nest 8 deep
MAX_NODES = 250_000
MAX_COUNT = 50_000_000             # no country holds more units than this in one division
_MAX_JOINS = 2                     # times one question waits for another study's request before it asks for itself
TIMEOUT_S = 12.0                   # wall clock per request, the publishers' spacing included
STUDY_DEADLINE_S = 40.0            # a study stops starting requests in time to return by this
MIN_CALL_S = 3.0                   # a request is not started with less than this left before the deadline
DEADLINE_GRACE_S = 5.0             # start_market_study's outer bound is the deadline plus this
# Each publisher's own published limit, kept here whatever spacing the ApiClient was built with (its spacing is
# per host and process-wide; so is this): SSB allows 30 queries a minute per IP, SCB 30 calls per 10 s. Eurostat
# documents none, and gets the client's spacing only.
HOST_MIN_INTERVAL_S: Mapping[str, float] = MappingProxyType({"data.ssb.no": 2.1, "statistikdatabasen.scb.se": 0.4})
_CATEGORY_CHARS = 400
_EXACT = 2 ** 53                   # the largest integer a float holds exactly

_EUROSTAT_API = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
_EUROSTAT_PAGE = "https://ec.europa.eu/eurostat/databrowser/view/{}/default/table?lang=en"
_SCB_API = "https://statistikdatabasen.scb.se/api/v2/tables/"
_SSB_API = "https://data.ssb.no/api/pxwebapi/v2/tables/"
_SSB_PAGE = "https://www.ssb.no/en/statbank/table/{}"

# Worded without "authorised": publicview's strict net (Ruling 20) withholds an engine string matching "authoris".
EUROSTAT_LICENCE = "Eurostat: reuse permitted with the source acknowledged (Commission Decision 2011/833/EU)"
SCB_LICENCE = "CC0 1.0 (Statistics Sweden open data)"
SSB_LICENCE = "CC BY 4.0 (Statistics Norway)"
_PUBLISHERS = {"eurostat": "Eurostat", "scb": "Statistics Sweden (SCB)", "ssb": "Statistics Norway (SSB)"}

# EU27 and EFTA: the countries Eurostat's reuse policy covers for commercial redissemination (candidate
# countries are covered too, but not wired). Greece is "EL" to Eurostat.
COUNTRY_NAMES: Mapping[str, str] = MappingProxyType({
    "AT": "Austria", "BE": "Belgium", "BG": "Bulgaria", "HR": "Croatia", "CY": "Cyprus", "CZ": "Czechia",
    "DK": "Denmark", "EE": "Estonia", "FI": "Finland", "FR": "France", "DE": "Germany", "GR": "Greece",
    "HU": "Hungary", "IE": "Ireland", "IT": "Italy", "LV": "Latvia", "LT": "Lithuania", "LU": "Luxembourg",
    "MT": "Malta", "NL": "Netherlands", "PL": "Poland", "PT": "Portugal", "RO": "Romania", "SK": "Slovakia",
    "SI": "Slovenia", "ES": "Spain", "SE": "Sweden",
    "IS": "Iceland", "LI": "Liechtenstein", "NO": "Norway", "CH": "Switzerland",
})
_EUROSTAT_GEO = {"GR": "EL"}
_ISO_ALIASES = {"EL": "GR"}


# ── the second screen (final review 2026-09-30) ────────────────────────────────────

_INVISIBLE = re.compile(
    "[\\s\x00-\x1f\x7f-\x9f\xa0\xad\u034f\u061c\u115f\u1160\u1680\u17b4\u17b5\u180e\u2000-\u200f\u2028-\u202f\u205f-\u206f"
    "\u3000\u3164\ufe00-\ufe0f\ufeff\uffa0\U000e0000-\U000e01ef\ud800-\udfff]")


def _link_ok(url: object) -> bool:
    """May this URL be returned or recorded? Read as a browser reads it — entities and percent-escapes undone (twice, ``+`` a
    space) — it holds no whitespace, control or invisible character (``%20``, ``%09``, ``%0a``, ``%e2%80%8b``, ``&#32;``), and
    it is https."""
    if not isinstance(url, str) or not url.startswith("https://") or len(url) > 2048:
        return False
    text = url
    for _ in range(2):
        nxt = unquote_plus(html.unescape(text))
        if nxt == text:
            break
        text = nxt
    return _INVISIBLE.search(text) is None


def _screened(text: str, allow: frozenset[str], known: set[str] | frozenset[str]) -> str:
    """``text`` when it passes ``namesafe.safe_text`` AND the second screen (:func:`~phiuto.extras_types.screen_text`: every
    twin of it — spaced letters, a hyphen or camel-case boundary, an invisible character, an address or a number in an unusual
    layout — read, the cleaned text returned), else "". A fixed sentence passes both unchanged."""
    once = namesafe.safe_text(text, allow, known)
    twice = screen_text(once, allow, known) if once else ""
    return twice if twice == once else ""


# ── the NACE Rev. 2 division table ────────────────────────────────────────────────

TABLE_PATH = Path(__file__).parent / "data" / "marketsize_nace.json"


@dataclass(frozen=True)
class Division:
    code: str                                   # NACE Rev. 2 division, "62"
    section: str                                # NACE Rev. 2 section letter, "J"
    label: str
    section_label: str
    eurostat_sbs: bool                          # published in Eurostat's size-class SBS (and business demography)
    rev21: Literal["same", "approx", "split"]   # how NACE Rev. 2.1 changed it (Phiuto's reading, see the table)
    rev21_note: str = ""


@lru_cache(maxsize=1)
def divisions() -> Mapping[str, Division]:
    raw = json.loads(TABLE_PATH.read_text(encoding="utf-8"))
    sections: dict[str, str] = raw["sections"]
    out: dict[str, Division] = {}
    for code, row in raw["divisions"].items():
        if not re.fullmatch(r"\d\d", code) or row["rev21"] not in ("same", "approx", "split"):
            raise ValueError(f"marketsize_nace.json: bad division row {code!r}")
        if not re.fullmatch(r"[A-U]", str(row["section"])) or row["section"] not in sections:
            raise ValueError(f"marketsize_nace.json: bad section for division {code!r}")
        out[code] = Division(code=code, section=row["section"], label=row["label"],
                             section_label=sections[row["section"]], eurostat_sbs=bool(row["eurostat_sbs"]),
                             rev21=row["rev21"], rev21_note=row.get("rev21_note", ""))
    # Phiuto's own words, screened once when the table is loaded: an entry that names someone, carries a contact detail or an
    # invisible character fails here, loudly, and the facade's ``quietly`` turns that into "no market study"
    for word in (*sections.values(), *(d.label for d in out.values()), *(d.rev21_note for d in out.values())):
        if word and screen_text(word) != word:
            raise ValueError("marketsize_nace.json: a label that does not pass the name and contact screen")
    return MappingProxyType(out)


_NACE = re.compile(r"[A-Za-z]?([0-9]{2})(?:\.?[0-9]{1,4})?")


def nace_division_of(code: object) -> str | None:
    """``'62'``, ``'62.10'``, ``'6210'``, ``'62.100'``, ``'J62'`` → ``'62'``; anything that does not start with a
    known 2-digit division → ``None``. A leading section letter is ignored: sections were re-lettered in NACE
    Rev. 2.1 (Rev. 2.1's K62 is Rev. 2's J62), the division number was not."""
    if not isinstance(code, str) or len(code) > 16:
        return None
    m = _NACE.fullmatch(unicodedata.normalize("NFKC", code).strip())
    return m.group(1) if m and m.group(1) in divisions() else None


def main_division(codes: Iterable[object]) -> str | None:
    """The NACE Rev. 2 division most of a run's register-confirmed classes fall in (a tie goes to the first one
    seen); ``None`` when none maps to a known division. The market card is about this one segment."""
    counts = Counter(d for d in (nace_division_of(c) for c in islice(codes or (), 256)) if d)
    return counts.most_common(1)[0][0] if counts else None


def _iso_shaped(code: object) -> str | None:
    """Two ASCII letters, upper-cased — a country code, whether or not it is one this module covers (so a card can
    say "not shown: GB"). Nothing else is ever echoed."""
    if not isinstance(code, str) or len(code) > 8:
        return None
    cc = unicodedata.normalize("NFKC", code).strip().upper()
    return cc if re.fullmatch(r"[A-Z]{2}", cc) else None


def normalise_country(code: object) -> str | None:
    """An ISO 3166-1 alpha-2 code this module covers (EU27 + EFTA), upper-cased; ``EL`` is read as Greece."""
    if not isinstance(code, str) or len(code) > 8:
        return None
    cc = unicodedata.normalize("NFKC", code).strip().upper()
    cc = _ISO_ALIASES.get(cc, cc)
    return cc if cc in COUNTRY_NAMES else None


# ── JSON-stat 2.0, decoded exactly ────────────────────────────────────────────────


class JsonStatError(ValueError):
    """Not a JSON-stat 2.0 dataset this module can decode exactly. A ``ValueError``, so
    :func:`~phiuto.apiclient.expected_shape` turns it into "this source is unavailable"."""


Point = tuple[float, str]
_USABLE = frozenset("bep")      # b break in series, e estimated, p provisional; anything else (c u n z d : ..) is out


def _usable(flag: str) -> bool:
    return len(flag) <= 8 and set(flag) <= _USABLE


def _number(value: object) -> bool:
    """A JSON number a float holds: not a bool, and not an integer literal past 2**53 (Python's parser reads a
    309-digit literal as an int that ``math.isfinite`` cannot even look at)."""
    return type(value) is float or (type(value) is int and -_EXACT <= value <= _EXACT)


def _qualifier(flags: str | Sequence[str]) -> str:
    return ", provisional" if "p" in flags else ", estimated" if "e" in flags else ""


@dataclass(frozen=True)
class Cube:
    ids: tuple[str, ...]
    codes: Mapping[str, tuple[str, ...]]                 # each dimension's category codes, in index order
    cells: Mapping[tuple[str, ...], Point]              # every finite value, with its status ("" when none)
    status: Mapping[tuple[str, ...], str]               # every position that carries a status
    updated: str                                        # YYYY-MM-DD, or "" when the document's date is not one


def _bounded(doc: Any) -> None:
    stack: list[tuple[Any, int]] = [(doc, 1)]
    nodes = 0
    while stack:
        node, depth = stack.pop()
        nodes += 1
        if depth > MAX_DEPTH or nodes > MAX_NODES:
            raise JsonStatError("the document is nested too deep or is too large")
        if isinstance(node, dict):
            stack.extend((v, depth + 1) for v in node.values())
        elif isinstance(node, list):
            stack.extend((v, depth + 1) for v in node)


def _categories(spec: Any, size: int) -> tuple[str, ...]:
    cat = spec.get("category") if isinstance(spec, dict) else None
    if not isinstance(cat, dict):
        raise JsonStatError("a dimension without a category")
    index = cat.get("index")
    if index is None:           # the spec lets a single-category dimension omit its index
        label = cat.get("label")
        if size == 1 and isinstance(label, dict) and len(label) == 1:
            return (str(next(iter(label))),)
        raise JsonStatError("a category without an index")
    if isinstance(index, list):
        if len(index) != size or not all(isinstance(c, str) for c in index) or len(set(index)) != size:
            raise JsonStatError("a category list that does not match its size")
        return tuple(index)
    if isinstance(index, dict):
        if len(index) != size:
            raise JsonStatError("a category index that does not match its size")
        slots: list[str | None] = [None] * size
        for code, pos in index.items():
            if type(pos) is not int or not 0 <= pos < size or slots[pos] is not None:
                raise JsonStatError("a category index with a bad position")
            slots[pos] = code
        return tuple(str(c) for c in slots)
    raise JsonStatError("a category index that is neither a list nor an object")


_INDEX_KEY = re.compile(r"0|[1-9][0-9]{0,8}")


def _flat(raw: Any, n: int, *, numbers: bool) -> dict[int, Any]:
    """``value`` or ``status`` as {flat index: entry}: an array of exactly ``n`` entries, or a sparse object keyed
    by canonical indices below ``n``. Nulls are left out; a wrong type anywhere refuses the document."""
    if isinstance(raw, list):
        if len(raw) != n:
            raise JsonStatError("an array that does not match the cube")
        items: Iterable[tuple[int, Any]] = enumerate(raw)
    elif isinstance(raw, dict):
        pairs = []
        for key, entry in raw.items():
            if not isinstance(key, str) or not _INDEX_KEY.fullmatch(key) or int(key) >= n:
                raise JsonStatError("a sparse key that is not an index into the cube")
            pairs.append((int(key), entry))
        items = pairs
    else:
        raise JsonStatError("value/status is neither an array nor an object")
    out: dict[int, Any] = {}
    for i, entry in items:
        if entry is None:
            continue
        if numbers:
            if not _number(entry):
                raise JsonStatError("a value that is not a number a float holds")
            if math.isfinite(entry):
                out[i] = entry
        else:
            if not isinstance(entry, str):
                raise JsonStatError("a status that is not a string")
            out[i] = entry.strip()
    return out


_DATE = re.compile(r"([0-9]{4}-[0-9]{2}-[0-9]{2})(?:[T ][0-9:.]{2,15}(?:Z|[+-][0-9]{2}:?[0-9]{2})?)?")
_EARLIEST_UPDATE = date(2000, 1, 1)     # JSON-stat is from 2013; an earlier "updated" is a default value, not a date


def _date(raw: object) -> str:
    """The dataset's ``updated`` as YYYY-MM-DD; ``""`` when it is not a date, or not a plausible one (before 2000, or
    later than tomorrow: a publisher's glitch must not become a confidently dated card)."""
    if not isinstance(raw, str) or len(raw) > 40:
        return ""
    m = _DATE.fullmatch(raw.strip())
    if not m:
        return ""
    try:
        day = date.fromisoformat(m.group(1))
    except ValueError:
        return ""
    if not _EARLIEST_UPDATE <= day <= datetime.now(timezone.utc).date() + timedelta(days=1):
        return ""
    return m.group(1)


def read_jsonstat(doc: Any) -> Cube:
    """A JSON-stat 2.0 dataset as a :class:`Cube`. The flat index runs over the dimensions in ``id`` order with
    the LAST dimension changing fastest; each dimension's categories are placed by their ``index`` (an array of
    codes, or an object of code → position). Sparse ``value``/``status`` objects, a status string that applies
    to every cell, and an index omitted for a single category are all read."""
    if not isinstance(doc, dict):
        raise JsonStatError("not an object")
    _bounded(doc)
    ids, sizes, dimension = doc.get("id"), doc.get("size"), doc.get("dimension")
    if not isinstance(ids, list) or not isinstance(sizes, list) or not isinstance(dimension, dict):
        raise JsonStatError("no id, size or dimension")
    if not ids or len(ids) != len(sizes) or len(ids) > MAX_DIMS:
        raise JsonStatError("id and size do not match")
    if not all(isinstance(i, str) and i for i in ids) or len(set(ids)) != len(ids):
        raise JsonStatError("dimension ids are not distinct strings")
    n = 1
    for s in sizes:
        if type(s) is not int or s < 0:
            raise JsonStatError("a size that is not a count")
        n *= s
        if n > MAX_CELLS:
            raise JsonStatError("the cube is larger than this module reads")
    codes = [_categories(dimension.get(dim), size) for dim, size in zip(ids, sizes)]
    if "value" not in doc:
        raise JsonStatError("no value")
    values = _flat(doc["value"], n, numbers=True)
    raw_status = doc.get("status")
    every = ""
    if isinstance(raw_status, str):
        every, explicit = raw_status.strip(), {}
    elif raw_status is None:
        explicit = {}
    else:
        explicit = _flat(raw_status, n, numbers=False)
    strides = [1] * len(sizes)
    for k in range(len(sizes) - 2, -1, -1):
        strides[k] = strides[k + 1] * sizes[k + 1]

    def coord(i: int) -> tuple[str, ...]:
        return tuple(codes[k][(i // strides[k]) % sizes[k]] for k in range(len(ids)))

    cells: dict[tuple[str, ...], Point] = {}
    status: dict[tuple[str, ...], str] = {}
    for i in sorted({*explicit, *values}):       # one pass: each position's coordinate is worked out once
        key, flag = coord(i), explicit.get(i, every)
        if i in values:
            cells[key] = (values[i], flag)
        if flag:
            status[key] = flag
    return Cube(ids=tuple(ids), codes=MappingProxyType(dict(zip(ids, codes))), cells=MappingProxyType(cells),
                status=MappingProxyType(status), updated=_date(doc.get("updated")))


def decode_jsonstat(doc: Any) -> dict[tuple[str, ...], float]:
    """Every usable cell of a JSON-stat 2.0 dataset, keyed by its category codes in the document's ``id``
    order. A cell is usable when it holds a finite number and its status flag, if any, is only b (break in
    series), e (estimated) or p (provisional): ':' (not available), 'c' (confidential), 'u' (low reliability)
    and every other flag leave the cell out, whatever value it carries. Raises :class:`JsonStatError`."""
    cube = read_jsonstat(doc)
    return {key: value for key, (value, flag) in cube.cells.items() if _usable(flag)}


def jsonstat_status(doc: Any) -> dict[tuple[str, ...], str]:
    """The status flag of every position that has one, keyed as :func:`decode_jsonstat` keys its cells."""
    return dict(read_jsonstat(doc).status)


# ── one query, its reduced answer, and the cache ──────────────────────────────────


@dataclass(frozen=True)
class _Select:
    fixed: tuple[tuple[str, str], ...]                        # dimension → the one code the query asked for
    series: tuple[tuple[str, frozenset[str]], ...] = ()       # dimensions kept apart, and the codes kept
    time: str = "time"


_YEAR = re.compile(r"(?:19|20)[0-9]{2}")        # ASCII digits: \d also matches Arabic-Indic and full-width ones


def _year(code: str) -> int | None:
    """A reference year: four ASCII digits, from 1990 to next year (a count taken on 1 January is next year's).
    Anything else — look-alike digits, 2031, 2099 — is not a year this module reads."""
    if not isinstance(code, str) or not _YEAR.fullmatch(code):
        return None
    year = int(code)
    return year if 1990 <= year <= datetime.now(timezone.utc).year + 1 else None


def _reduce(cube: Cube, sel: _Select) -> dict[str, dict[int, Point]]:
    """The cells the query asked for, as {series key: {year: (value, flags)}}. The answer must be about what
    was asked: a dimension the query names that is missing, or an unnamed one that varies, refuses the
    document; a fixed dimension answered with another code (another country, another division) yields
    nothing."""
    pos = {dim: i for i, dim in enumerate(cube.ids)}
    named = [d for d, _ in sel.fixed] + [d for d, _ in sel.series] + [sel.time]
    if any(d not in pos for d in named):
        raise JsonStatError("a dimension the query needs is missing")
    if any(len(cube.codes[d]) > 1 for d in cube.ids if d not in named):
        raise JsonStatError("a dimension the query did not name varies")
    fixed = [(pos[d], code) for d, code in sel.fixed]
    series = [(pos[d], keep) for d, keep in sel.series]
    t = pos[sel.time]
    points: dict[str, dict[int, Point]] = {}
    for key, (value, flag) in cube.cells.items():
        if not _usable(flag) or any(key[i] != code for i, code in fixed):
            continue
        parts = [key[i] for i, _ in series]
        year = _year(key[t])
        if year is None or any(p not in keep for p, (_, keep) in zip(parts, series)):
            continue
        series_points = points.setdefault("|".join(parts), {})
        if year in series_points:       # never a guess between two cells for one year
            raise JsonStatError("two cells claim one year of one series")
        series_points[year] = (value, "".join(sorted(set(flag))))
    return points


@dataclass(frozen=True)
class _Reduced:
    updated: str
    points: Mapping[str, Mapping[int, Point]]

    @property
    def cells(self) -> int:
        return sum(len(s) for s in self.points.values())

    def dump(self) -> str:
        return json.dumps({"v": 1, "updated": self.updated,
                           "points": {k: {str(y): [v, f] for y, (v, f) in s.items()} for k, s in self.points.items()}})

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> _Reduced | None:
        if not isinstance(data.get("points"), dict):
            return None
        points: dict[str, dict[int, Point]] = {}
        for key, series in data["points"].items():
            if not isinstance(series, dict):
                return None
            out: dict[int, Point] = {}
            for year, cell in series.items():
                if _year(str(year)) is None or not isinstance(cell, list) or len(cell) != 2:
                    return None
                value, flag = cell
                if not _number(value) or not math.isfinite(value) or not isinstance(flag, str) or not _usable(flag):
                    return None
                out[int(year)] = (value, flag)
            points[str(key)] = out
        return cls(_date(data.get("updated")), points) if points else None


@dataclass(frozen=True)
class _Miss:
    """A question that got no count: the publisher had nothing for it ("empty"), or refused or could not be
    reached ("unavailable", with its HTTP status when it answered one)."""

    outcome: Literal["empty", "unavailable"]
    status: int = 0
    timeout: bool = False                        # the call ran out of wall clock (never remembered)
    sent: bool = True                            # False: it ran out while still waiting for the publisher's spacing

    @property
    def ttl(self) -> timedelta:
        return EMPTY_TTL if self.outcome == "empty" else NEGATIVE_TTL

    def dump(self) -> str:
        return json.dumps({"v": 1, "none": self.outcome, "status": self.status})


def _load(body: str) -> _Reduced | _Miss | None:
    data = json.loads(body)
    if not isinstance(data, dict) or data.get("v") != 1:
        return None
    if "none" not in data:
        return _Reduced.from_data(data)
    outcome, status = data.get("none"), data.get("status", 0)
    if outcome in ("empty", "unavailable") and type(status) is int and 0 <= status < 1000:
        return _Miss(outcome, status)
    return None


def _cache_get(store: Store | None, key: str) -> _Reduced | _Miss | None:
    """The remembered answer to a question — a count for :data:`CACHE_DAYS`, nothing for a day, a refusal for an
    hour — or ``None`` (ask). A row dated in the future, or one that cannot be read, is a miss."""
    if store is None:
        return None
    try:
        row = store.get_payload(key)
        if not row:
            return None
        fetched = datetime.fromisoformat(str(row["fetched_at"]))
        if fetched.tzinfo is None:
            fetched = fetched.replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        if fetched > now + CLOCK_SKEW:
            return None                  # written while a clock ran ahead: not trusted, and overwritten next time
        got = _load(str(row["body"]))
        ttl = got.ttl if isinstance(got, _Miss) else timedelta(days=CACHE_DAYS)
        return got if got is not None and now - fetched < ttl else None
    except (sqlite3.Error, KeyError, TypeError, ValueError, ArithmeticError, RecursionError):
        return None                      # an unreadable cache row is a miss: ask again


def _cache_put(store: Store | None, key: str, entry: _Reduced | _Miss) -> None:
    if store is None:
        return
    try:
        store.put_payload(key, key, 200, "application/json", entry.dump(),
                          entry.outcome if isinstance(entry, _Miss) else "ok")
    except sqlite3.Error as exc:
        log.info("marketsize: cache write skipped (%s)", type(exc).__name__)


class CallBudget:
    """How many requests a study may still make and how long it has — shared by every call it is handed — and
    the answers it already has, so one question is asked once per study (two indicators from one dataset cost
    one request)."""

    def __init__(self, max_calls: int, *, deadline_s: float | None = None) -> None:
        self.max_calls = max(0, int(max_calls))
        self.used = 0
        self.memo: dict[str, _Reduced | None] = {}
        timed = isinstance(deadline_s, (int, float)) and not isinstance(deadline_s, bool) and math.isfinite(deadline_s)
        self._end = time.monotonic() + max(0.0, float(deadline_s)) if timed else None   # type: ignore[arg-type]

    def left(self) -> float | None:
        """Seconds until the deadline; ``None`` when there is none."""
        return None if self._end is None else self._end - time.monotonic()

    def late(self) -> bool:
        """Too late to start a request: less than :data:`MIN_CALL_S` left."""
        left = self.left()
        return left is not None and left < MIN_CALL_S

    def limit(self) -> float:
        """The wall clock one request may take: :data:`TIMEOUT_S`, or what is left when that is less."""
        left = self.left()
        return TIMEOUT_S if left is None else max(0.0, min(TIMEOUT_S, left))

    def take(self) -> bool:
        if self.used >= self.max_calls:
            return False
        self.used += 1
        return True


@dataclass(frozen=True)
class _Query:
    publisher: str           # "eurostat" | "scb" | "ssb" — the provenance row's engine
    dataset: str
    url: str                 # the request, exactly as sent
    key: str                 # "stats://…" — the cache key of the reduced answer
    select: _Select
    label: str               # what was asked, in Phiuto's words, for the provenance row

    def row(self, kind: Literal["query", "hit"], outcome: str, *, url: str = "", **meta: Any) -> SourceRow:
        url = url or self.url
        return SourceRow(kind=kind, lane=LANE, engine=self.publisher, url=url if _link_ok(url) else "",
                         title=f"{_PUBLISHERS[self.publisher]} {self.dataset}", query=self.label, outcome=outcome,
                         meta={"dataset": self.dataset, **{k: v for k, v in meta.items() if v is not None}})


# host → monotonic time this module last started a request there. Module-level, like apiclient's spacing: every
# run in the process shares the publisher's limit. Check-and-set between awaits is atomic.
_PACE: dict[str, float] = {}
# (workspace, cache key) → the answer another study of the SAME workspace is fetching right now (its future lives on
# that study's event loop). Isolation in this repo is per workspace — one Store each, and in public mode one workspace
# per scout — so a question in flight in one workspace is invisible to every other: no shared request, and no way to
# tell that someone else is asking. The future holds the leader's answer, or ``None`` when the leader got none
# (cancelled, out of time, connection failed): a joiner never takes that for the publisher's word.
_INFLIGHT: dict[tuple[str | int, str], asyncio.Future[_Reduced | _Miss | None]] = {}


def _flight_scope(store: Store | None) -> str | int | None:
    """Whose studies may share one request: those on the same workspace's store (its file path names it, even
    when two objects open the file). ``None`` — no store, so no workspace to share within — shares nothing."""
    if store is None:
        return None
    path = getattr(store, "path", None)
    return str(path) if isinstance(path, Path) else id(store)


async def _pace(host: str) -> None:
    interval = HOST_MIN_INTERVAL_S.get(host, 0.0)
    while interval > 0:
        wait = _PACE.get(host, -math.inf) + interval - time.monotonic()
        if wait <= 0:
            _PACE[host] = time.monotonic()
            return
        await asyncio.sleep(wait)


def _oversize(exc: ApiUnavailable) -> bool:
    """The client refused an answer over the byte cap. That is the publisher's answer (a changed API stays changed),
    not the network's: unlike a connection error or a timeout it is remembered. ``ApiUnavailable`` carries no
    reason field, so this reads the client's own message (INTEGRATION §10.9 asks for one)."""
    return exc.status == 0 and exc.__cause__ is None and "response larger than" in str(exc)


def _decode(body: bytes, select: _Select) -> _Reduced:
    cube = read_jsonstat(json.loads(body))
    return _Reduced(cube.updated, _reduce(cube, select))


async def _ask(api: ApiClient, q: _Query, limit: float, progress: dict[str, bool]) -> tuple[_Reduced | _Miss, bool]:
    """One request, bounded by ``limit`` seconds of wall clock (the publishers' spacing included), streamed and cut
    off at :data:`MAX_BYTES`, then decoded. Returns the reduced answer or the miss, and whether to remember it: an
    answer — a count, nothing, an HTTP refusal, an unreadable or oversize body — is remembered; a timeout or a
    failed connection is the network's, not the publisher's, and is not. ``progress['paced']`` turns True once the
    publisher's spacing let the request go. Never raises but for a cancellation."""
    source = f"{q.publisher} {q.dataset}"
    try:
        async with asyncio.timeout(limit):
            await _pace(urlparse(q.url).hostname or "")
            progress["paced"] = True
            body, _total = await api.get_bytes(q.url, max_bytes=MAX_BYTES)
    except TimeoutError:
        log.info("marketsize: %s unavailable (TimeoutError)", source)
        return _Miss("unavailable", timeout=True, sent=progress["paced"]), False
    except ApiUnavailable as exc:
        log.info("marketsize: %s unavailable (%s)", source, type(exc.__cause__ or exc).__name__)
        return _Miss("unavailable", exc.status), exc.status != 0 or _oversize(exc)
    except Exception as exc:             # anything else from the transport is still "this source: nothing"
        log.info("marketsize: %s unavailable (%s)", source, type(exc).__name__)
        return _Miss("unavailable"), False
    try:
        with expected_shape(source):        # CPU-bound: off the event loop, so no answer can stall every stream
            reduced = await asyncio.to_thread(_decode, body, q.select)
    except Exception as exc:             # a shape refusal, a body nested past the parser, a number no float holds
        log.info("marketsize: %s unavailable (%s)", source, type(exc.__cause__ or exc).__name__)
        return _Miss("unavailable"), True
    return (reduced, True) if reduced.points else (_Miss("empty"), True)


def _settle(q: _Query, entry: _Reduced | _Miss, budget: CallBudget, rows: list[SourceRow],
            **meta: Any) -> _Reduced | None:
    if isinstance(entry, _Reduced):
        budget.memo[q.key] = entry
        rows.append(q.row("query", "ok", cells=entry.cells, **meta))
        return entry
    budget.memo[q.key] = None
    rows.append(q.row("query", entry.outcome, status=entry.status or None, timeout=entry.timeout or None,
                      sent=None if entry.sent else False, **meta))
    return None


async def _fetch(api: ApiClient, store: Store | None, q: _Query, budget: CallBudget,
                 rows: list[SourceRow]) -> _Reduced | None:
    """One question, asked at most once per study: answered from the study's memo, the cache (a remembered miss
    included), another study of the same workspace asking it at this moment, or one request. Appends one 'query'
    row. Never raises but for a cancellation, which is recorded and passed on: 'cancelled', with ``sent=False`` when
    it was still waiting for the publisher's spacing (otherwise the request may have been sent). A question skipped
    at a cap is recorded once per study.

    A study that joins another's request takes only a real answer from it — a count, nothing, the publisher's
    refusal. If that study went away without one (it was cancelled, ran out of its own time, lost its connection)
    the joiner asks for itself, or joins whoever asks next, at most :data:`_MAX_JOINS` times."""
    if q.key in budget.memo:
        return budget.memo[q.key]
    if not _link_ok(q.url):              # built from table codes: a table that was edited badly asks nothing
        budget.memo[q.key] = None
        rows.append(q.row("query", "refused"))
        return None
    cached = _cache_get(store, q.key)
    if isinstance(cached, _Reduced):
        budget.memo[q.key] = cached
        rows.append(q.row("query", "cached", cached=True, cells=cached.cells))
        return cached
    if isinstance(cached, _Miss):
        budget.memo[q.key] = None
        rows.append(q.row("query", cached.outcome, cached=True, status=cached.status or None))
        return None
    loop = asyncio.get_running_loop()
    scope = _flight_scope(store)
    flight = (scope, q.key) if scope is not None else None
    joins = 0
    while True:
        if budget.late():
            budget.memo[q.key] = None
            rows.append(q.row("query", "capped", deadline=True))
            return None
        shared = _INFLIGHT.get(flight) if flight is not None else None
        if shared is None or shared.done() or shared.get_loop() is not loop or joins >= _MAX_JOINS:
            break
        joins += 1
        try:                             # another study is asking this now: wait for its answer, ask nothing
            async with asyncio.timeout(budget.limit()):
                joined = await asyncio.shield(shared)
        except TimeoutError:
            return _settle(q, _Miss("unavailable", timeout=True), budget, rows, shared=True)
        if joined is not None:
            return _settle(q, joined, budget, rows, shared=True)
    if not budget.take():
        budget.memo[q.key] = None
        rows.append(q.row("query", "capped"))
        return None
    mine: asyncio.Future[_Reduced | _Miss | None] = loop.create_future()
    if flight is not None:
        _INFLIGHT[flight] = mine
    answer: _Reduced | _Miss | None = None          # what a joiner is given: a real answer, or nothing
    progress = {"paced": False}
    try:
        entry, keep = await _ask(api, q, budget.limit(), progress)
        answer = entry if keep else None
    except asyncio.CancelledError:
        rows.append(q.row("query", "cancelled", sent=None if progress["paced"] else False))
        raise
    finally:
        if not mine.done():
            mine.set_result(answer)
        if flight is not None and _INFLIGHT.get(flight) is mine:
            del _INFLIGHT[flight]
    if keep:
        _cache_put(store, q.key, entry)
    return _settle(q, entry, budget, rows)


def _eurostat_url(dataset: str, params: list[tuple[str, str]]) -> str:
    return f"{_EUROSTAT_API}{dataset}?{urlencode(params)}"


def _since(years: int) -> str:
    return str(datetime.now(timezone.utc).year - years)


# ── segment size ───────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class _Band:
    code: str
    lower: int
    upper: int | None


@dataclass(frozen=True)
class _SizeSource:
    publisher: str
    dataset: str
    unit: Literal["enterprises", "establishments"]
    workers: str                         # what the size classes count: "employees" | "persons employed"
    bands: tuple[_Band, ...]             # disjoint, smallest first
    total: str                           # the dataset's all-sizes code, "" when it has none
    count_series: str                    # prefix of a count's series key
    employee_series: str | None          # prefix of persons employed, None when the dataset has no such measure
    licence: str
    population: str
    official: bool                       # the publisher designates the table official statistics (read live)

    def query(self, cc: str, div: Division) -> _Query:
        codes = frozenset(b.code for b in self.bands) | ({self.total} if self.total else frozenset())
        if self.publisher == "scb":
            return _Query("scb", self.dataset, (
                f"{_SCB_API}TAB5166/data?lang=en&valueCodes[SNI2007]={div.code}&valueCodes[Storleksklass]=*"
                "&valueCodes[Tid]=top(3)&valueCodes[ContentsCode]=*&outputFormat=json-stat2"),
                f"stats://scb/TAB5166?SNI2007={div.code}",
                _Select(fixed=(("SNI2007", div.code), ("ContentsCode", "000002YB")),
                        series=(("Storleksklass", codes),), time="Tid"),
                f"TAB5166 SNI2007={div.code} all size classes, latest 3 years")
        if self.publisher == "ssb":
            return _Query("ssb", self.dataset, (
                f"{_SSB_API}07091/data?lang=en&valueCodes[Region]=0&valueCodes[NACE2007]={div.code}"
                "&valueCodes[AntAnsatte]=*&valueCodes[ContentsCode]=*&valueCodes[Tid]=top(3)&outputFormat=json-stat2"),
                f"stats://ssb/07091?NACE2007={div.code}",
                _Select(fixed=(("Region", "0"), ("NACE2007", div.code), ("ContentsCode", "Bedrifter")),
                        series=(("AntAnsatte", codes),), time="Tid"),
                f"07091 NACE2007={div.code} whole country, all size classes, latest 3 years")
        geo, nace = _EUROSTAT_GEO.get(cc, cc), f"{div.section}{div.code}"
        return _Query("eurostat", self.dataset, _eurostat_url(self.dataset, [
            ("geo", geo), ("nace_r2", nace), ("indic_sbs", "ENT_NR"), ("indic_sbs", "EMP_NR"),
            ("sinceTimePeriod", _since(6))]),
            f"stats://eurostat/sbs_sc_ovw?geo={geo}&nace_r2={nace}",
            _Select(fixed=(("freq", "A"), ("geo", geo), ("nace_r2", nace)),
                    series=(("indic_sbs", frozenset({"ENT_NR", "EMP_NR"})), ("size_emp", codes))),
            f"sbs_sc_ovw geo={geo} nace_r2={nace} ENT_NR EMP_NR")

    def source_url(self, div: Division, year: int) -> str:
        if self.publisher == "scb":      # SCB's own HTML table of exactly these rows (verified live 2026-09-29)
            return (f"{_SCB_API}TAB5166/data?lang=en&valueCodes[SNI2007]={div.code}&valueCodes[Storleksklass]=*"
                    f"&valueCodes[Tid]={year}&valueCodes[ContentsCode]=*&outputFormat=html")
        if self.publisher == "ssb":
            return _SSB_PAGE.format(self.dataset)
        return _EUROSTAT_PAGE.format(self.dataset)


_SCB = _SizeSource(
    "scb", "TAB5166", "enterprises", "employees",
    (_Band("SGR0", 0, 0), _Band("SGR1", 1, 4), _Band("SGR2", 5, 9), _Band("SGR3", 10, 19), _Band("SGR4", 20, 49),
     _Band("SGR5", 50, 99), _Band("SGR6", 100, 199), _Band("SGR7", 200, 499), _Band("SGR8", 500, None)),
    "", "", None, SCB_LICENCE,
    "Units registered for VAT, for preliminary tax or as an employer, counted in November; the 0-employee "
    "class includes sole traders. SCB's business-register counts, not designated official statistics.",
    official=False)       # TAB5166's own metadata: "official-statistics": false (2026-09-29)
_SSB = _SizeSource(
    "ssb", "07091", "establishments", "employees",
    (_Band("00", 0, 0), _Band("01", 1, 4), _Band("02", 5, 9), _Band("03", 10, 19), _Band("04", 20, 49),
     _Band("05", 50, 99), _Band("15", 100, 249), _Band("16", 250, None)),
    "99", "", None, SSB_LICENCE,
    "Establishments (local units), not enterprises, counted on 1 January; one company can have several.",
    official=True)        # 07091's own metadata: "official-statistics": true (2026-09-29)
_EUROSTAT_SBS = _SizeSource(
    "eurostat", "sbs_sc_ovw", "enterprises", "persons employed",
    (_Band("0_1", 0, 1), _Band("2-9", 2, 9), _Band("10-19", 10, 19), _Band("20-49", 20, 49),
     _Band("50-249", 50, 249), _Band("GE250", 250, None)),
    "TOTAL", "ENT_NR|", "EMP_NR|", EUROSTAT_LICENCE,
    "Enterprises in Eurostat's structural business statistics, sized by persons employed "
    "(employees and working owners).",
    official=True)        # European statistics under Regulation (EU) 2019/2152


_NO_EMPLOYEES = "including sole traders and units with no employees"


@dataclass(frozen=True)
class BandCount:
    code: str                    # the dataset's own size-class code
    lower: int
    upper: int | None            # None: open-ended ("500+")
    count: int
    employees: int | None = None


@dataclass(frozen=True)
class SegmentSize:
    """How many units one country's statistics count in one NACE division within one size band — a fact about
    a market, with its basis, never about a company."""

    country: str                 # ISO 3166-1 alpha-2
    nace: str                    # NACE Rev. 2 division, "62"
    nace_label: str              # from Phiuto's table (Eurostat's own label), never from the response
    size_band: str               # "10+ employees" | "10-49 persons employed" | "all sizes"
    min_employees: int           # the lower bound actually counted: the smallest size class at or above the ask
    count: int
    unit: Literal["enterprises", "establishments"]
    employees: int | None        # persons employed in those units, where the dataset has the measure
    year: int                    # the reference year
    dataset: str                 # "TAB5166" | "07091" | "sbs_sc_ovw"
    publisher: str               # "Statistics Sweden (SCB)" | "Statistics Norway (SSB)" | "Eurostat"
    source_url: str              # a public page a visitor can open
    data_url: str                # the exact query that answered
    licence: str
    attribution: str
    updated: str                 # the dataset's own "updated" date, YYYY-MM-DD ("" when it gave none)
    approximate: bool            # NACE Rev. 2.1 moved some classes in or out of this division
    population: str              # what the dataset counts, in one fixed sentence
    official: bool               # the publisher designates the table official statistics
    bands: tuple[BandCount, ...] = ()
    flags: tuple[str, ...] = ()  # status flags on the counted cells: b break in series, e estimated, p provisional
    max_employees: int | None = None             # the upper bound actually counted; None: open-ended
    employee_flags: tuple[str, ...] = ()         # the same, on the persons-employed cells behind ``employees``

    @property
    def enterprises(self) -> int | None:
        """The count when it counts enterprises; ``None`` for establishments — never one read as the other."""
        return self.count if self.unit == "enterprises" else None

    @property
    def establishments(self) -> int | None:
        return self.count if self.unit == "establishments" else None

    @property
    def includes_unemployed_units(self) -> str:
        """What a count from zero employees also holds — sole traders and units with no employees, most of the
        smallest class in all three datasets — said out loud; ``""`` for any band that starts higher."""
        return _NO_EMPLOYEES if self.min_employees == 0 else ""

    def sentence(self) -> str:
        about = "about " if self.approximate else ""
        including = f", {self.includes_unemployed_units}" if self.min_employees == 0 else ""
        return (f"{COUNTRY_NAMES[self.country]}, NACE division {self.nace} ({self.nace_label}), "
                f"{self.size_band}{including}: {about}{self.count:,} {self.unit} "
                f"({self.publisher}, {self.dataset}, {self.year}{_qualifier(self.flags)}).")

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "enterprises": self.enterprises, "establishments": self.establishments,
                "text": self.sentence()}


def _floor(bands: Sequence[_Band], minimum: int) -> int | None:
    lows = [b.lower for b in bands if b.lower >= minimum]
    return min(lows) if lows else None


def _ceiling(bands: Sequence[_Band], floor: int, maximum: int | None) -> int | None:
    """The top to count to: the largest class top at or below ``maximum`` (the count stays inside the ask), else
    the smallest one above it (the tightest classes that hold the ask — the label says so); ``None``: open-ended."""
    if maximum is None:
        return None
    tops = [b.upper for b in bands if b.lower >= floor and b.upper is not None]
    inside = [t for t in tops if t <= maximum]
    if inside:
        return max(inside)
    above = [t for t in tops if t > maximum]
    return min(above) if above else None


def _band_label(floor: int, ceiling: int | None, workers: str) -> str:
    if ceiling is not None:
        return f"{floor}-{ceiling} {workers}"
    return "all sizes" if floor == 0 else f"{floor}+ {workers}"


def _whole(points: Mapping[str, Mapping[int, Point]], key: str, year: int) -> tuple[int, str] | None:
    cell = points.get(key, {}).get(year)
    if cell is None:
        return None
    value, flag = cell
    if not 0 <= value <= MAX_COUNT or value != int(value):
        return None
    return int(value), flag


def _summed(points: Mapping[str, Mapping[int, Point]], prefix: str, codes: Sequence[str],
            year: int) -> tuple[list[int], str] | None:
    """Every class's count for ``year`` and their flags — or None when any class is missing: a band is never
    summed around a hole."""
    parts: list[int] = []
    flags = ""
    for code in codes:
        got = _whole(points, prefix + code, year)
        if got is None:
            return None
        parts.append(got[0])
        flags += got[1]
    return parts, flags


def _size(src: _SizeSource, reduced: _Reduced, cc: str, div: Division, floor: int, ceiling: int | None,
          q: _Query) -> SegmentSize | None:
    counted = [b for b in src.bands
               if b.lower >= floor and (ceiling is None or (b.upper is not None and b.upper <= ceiling))]
    codes = [b.code for b in counted]
    for year in sorted({y for s in reduced.points.values() for y in s}, reverse=True):
        part = _summed(reduced.points, src.count_series, codes, year)
        total = None
        if part is None and floor == 0 and ceiling is None and src.total:
            total = _whole(reduced.points, src.count_series + src.total, year)
        if part is None and total is None:
            continue                                  # this year is incomplete: try the one before
        employees: int | None = None
        per_band: list[int] | None = None
        employee_flags = ""
        if src.employee_series is not None:
            emp = _summed(reduced.points, src.employee_series, codes, year)
            if emp is not None:
                per_band, employees, employee_flags = emp[0], sum(emp[0]), emp[1]
            elif part is None and total is not None:
                emp_total = _whole(reduced.points, src.employee_series + src.total, year)
                if emp_total is not None:
                    employees, employee_flags = emp_total
        count, flags = (sum(part[0]), part[1]) if part else (total[0], total[1])  # type: ignore[index]
        bands = tuple(BandCount(b.code, b.lower, b.upper, n, per_band[i] if per_band else None)
                      for i, (b, n) in enumerate(zip(counted, part[0]))) if part else ()
        size = SegmentSize(
            country=cc, nace=div.code, nace_label=div.label,
            size_band=_band_label(floor, ceiling, src.workers), min_employees=floor,
            count=count, unit=src.unit, employees=employees, year=year, dataset=src.dataset,
            publisher=_PUBLISHERS[src.publisher], source_url=src.source_url(div, year), data_url=q.url,
            licence=src.licence,
            attribution=(f"Source: {_PUBLISHERS[src.publisher]}, "
                         f"{'table ' if src.publisher != 'eurostat' else ''}{src.dataset}; "
                         "size classes added up by Phiuto."),
            updated=reduced.updated, approximate=div.rev21 == "approx", population=src.population,
            official=src.official, bands=bands, flags=tuple(sorted(set(flags))), max_employees=ceiling,
            employee_flags=tuple(sorted(set(employee_flags))))
        # a fixed sentence of Phiuto's tables and numbers: the second net never fires on an honest table
        if not (_link_ok(size.source_url) and _link_ok(size.data_url)
                and _screened(size.sentence(), template_allow(), frozenset()) and _screened(size.population, template_allow(), frozenset())):
            return None
        return size
    return None


def _size_sources(cc: str, div: Division) -> list[_SizeSource]:
    """The national office first where one is wired (newer, and SE/NO's own definitions), Eurostat after it."""
    national = {"SE": [_SCB], "NO": [_SSB]}.get(cc, [])
    return national + ([_EUROSTAT_SBS] if div.eurostat_sbs else [])


def _ranked(cc: str, div: Division, lo: int, hi: int | None) -> list[tuple[_SizeSource, int, int | None]]:
    """The sources whose size classes can count this ask, the closest fit first — the lower boundary nearest the
    ask's minimum, then the top nearest its maximum — and on an equal fit the national office. A source with no
    class boundary inside the ask is left out."""
    ranked = []
    for rank, src in enumerate(_size_sources(cc, div)):
        floor = _floor(src.bands, lo)
        if floor is None or (hi is not None and floor > hi):
            continue
        ceiling = _ceiling(src.bands, floor, hi)
        top_gap = 0.0 if hi is None else (abs(ceiling - hi) if ceiling is not None else math.inf)
        ranked.append(((floor - lo, top_gap, rank), src, floor, ceiling))
    return [(src, floor, ceiling) for _, src, floor, ceiling in sorted(ranked, key=lambda r: r[0])]


async def segment_size(api: ApiClient, store: Store | None, country: str, nace_division: str,
                       min_employees: int | None, *, max_employees: int | None = None,
                       sources: list[SourceRow] | None = None, budget: CallBudget | None = None) -> SegmentSize | None:
    """How many units one country's official statistics count in a NACE division within a size band, for the
    newest year every counted size class is present. ``nace_division`` is a register's code (NACE Rev. 2.1, any
    spelling); its division is looked up in NACE Rev. 2, and a division Rev. 2.1 split is refused. The band starts
    at the smallest class boundary at or above ``min_employees`` (never a smaller one: the count must not
    overstate the ask; ``None`` is read as one employee, as everywhere in the engine — ``size_min or 1`` — so an
    open ask is not mostly sole traders, while an explicit ``0`` counts them and the sentence says so) and, when
    ``max_employees`` is given, ends at the largest class top at or below it (else
    the tightest class that holds it); no class boundary inside the ask → ``None``. Of the sources that can count
    it, the one whose classes fit the ask best is asked first. ``None`` too for a country outside EU27 + EFTA, or
    when no source answers. Provenance rows are appended to ``sources``; never raises for a source's failure."""
    rows = sources if sources is not None else []
    budget = budget if budget is not None else CallBudget(MAX_CALLS_PER_QUERY)
    cc, code = normalise_country(country), nace_division_of(nace_division)
    if min_employees is not None and type(min_employees) is not int:
        return None
    if max_employees is not None and type(max_employees) is not int:
        return None
    if not cc or not code:
        return None
    div = divisions()[code]
    if div.rev21 == "split":
        return None
    lo = 1 if min_employees is None else max(0, min_employees)
    hi = max_employees if max_employees is not None and max_employees >= lo else None
    for src, floor, ceiling in _ranked(cc, div, lo, hi):
        q = src.query(cc, div)
        reduced = await _fetch(api, store, q, budget, rows)
        if reduced is None:
            continue
        size = _size(src, reduced, cc, div, floor, ceiling, q)
        if size is not None:
            rows.append(q.row("hit", "ok", url=size.source_url, year=size.year))
            return size
    return None


def sum_sizes(sizes: Sequence[SegmentSize]) -> int | None:
    """The total over several countries — only when every figure counts the same unit, from the same dataset
    and year, for the same division and band, once per country. Anything else is two populations, and
    ``None``."""
    if not sizes:
        return None
    first = sizes[0]
    shape = (first.unit, first.dataset, first.year, first.nace, first.min_employees, first.max_employees)
    if any((s.unit, s.dataset, s.year, s.nace, s.min_employees, s.max_employees) != shape for s in sizes):
        return None
    if len({s.country for s in sizes}) != len(sizes):
        return None
    return sum(s.count for s in sizes)


def scout_line(qualified: int, examined: int) -> str:
    """One fixed, RUN-WIDE sentence about the scout's own work — every market and every segment it searched, not any
    one country or division — to show once beside the market card. "" for inconsistent numbers."""
    if type(qualified) is not int or type(examined) is not int or not 0 <= qualified <= examined:
        return ""
    return (f"In total, across every market and segment it searched, this scout examined {examined:,} companies "
            f"and qualified {qualified:,}.")


def coverage_line(size: SegmentSize, qualified: int, examined: int, *,
                  scope: Literal["run", "market"] = "run") -> str:
    """One fixed sentence setting the scout's own numbers beside the official count — side by side, never as a
    share of it (the scout's companies are not drawn from that population) — naming the population counted
    (country, NACE division, size band), so it is never read as the seller's segment. The numbers are the RUN's
    unless the caller counted them for this market: ``scope="run"`` (the default) words the clause as run-wide
    (:func:`scout_line`), so it is never read as this country's companies; ``scope="market"`` says "in that country
    and division", and is for numbers counted for exactly that country and division. "" for inconsistent numbers or
    another scope."""
    scout = scout_line(qualified, examined)
    if not scout or scope not in ("run", "market"):
        return ""
    about = "about " if size.approximate else ""
    band = "of all sizes" if size.size_band == "all sizes" else f"with {size.size_band}"
    if size.min_employees == 0:
        band += f", {size.includes_unemployed_units}"
    official = (f"{size.publisher} counts {about}{size.count:,} {size.unit} in {COUNTRY_NAMES[size.country]} in NACE "
                f"division {size.nace} {band} ({size.dataset}, {size.year})")
    if scope == "market":
        return (f"{official}; in that country and division this scout examined {examined:,} companies and "
                f"qualified {qualified:,}.")
    return f"{official}. {scout}"


# ── why-now context ─────────────────────────────────────────────────────────────────

# Eurostat's ICT usage survey (isoc_e_esms) covers NACE Rev. 2 sections C to N except K, and group 95.1. Its
# aggregate code C10-S951_X_K is labelled "All activities (except agriculture, forestry and fishing, and mining
# and quarrying), without financial sector" — which reads wider than the survey is.
_ICT_SCOPE = ("national; enterprises with 10+ persons employed in NACE Rev. 2 sections C to N except K, and group "
              "95.1: not agriculture, mining, finance, public administration, education, health, arts or other "
              "services")
_ALL_BUT_FARMS_AND_FINANCE = "C10-S951_X_K"      # Eurostat's ICT-survey activity aggregate
_ICT_OUTSIDE = frozenset("ABKOPQRTU")             # sections the survey leaves out; S too, but for division 95


def _ict_covers(div: Division | None) -> bool:
    """Whether the ICT survey's population includes this segment's division (unknown division: say the national
    figure, with its scope)."""
    if div is None:
        return True
    if div.section == "S":
        return div.code == "95"
    return div.section not in _ICT_OUTSIDE


@dataclass(frozen=True)
class Indicator:
    key: str
    dataset: str
    level: Literal["national", "section", "division"]
    series: str                  # the series key in the reduced answer ("" for a single series)
    template: str                # fields: country, value, year, source, division, division_label, section, section_label
    scope: str
    ict: bool = False            # a figure from the ICT usage survey (its population: see _ICT_SCOPE)

    def render(self, **fields: Any) -> str:
        return self.template.format(**fields)

    def allow(self, country: str, div: Division | None) -> frozenset[str]:
        """The words of this line namesafe must not read as a name: the country, the NACE labels, the source."""
        return namesafe.allow_set(country, "Eurostat", "NACE", *((div.label, div.section_label) if div else ()))


_TEN_PLUS = "In {country}, {value:.1f}% of enterprises with 10+ persons employed "
INDICATORS: Mapping[str, Indicator] = MappingProxyType({ind.key: ind for ind in (
    Indicator("ai_use", "isoc_eb_ai", "national", "",
              _TEN_PLUS + "used at least one AI technology in {year} ({source}).", _ICT_SCOPE, ict=True),
    Indicator("crm_use", "isoc_eb_iip", "national", "E_CRM1",
              _TEN_PLUS + "used CRM software in {year} ({source}).", _ICT_SCOPE, ict=True),
    Indicator("erp_use", "isoc_eb_iip", "national", "E_ERP1",
              _TEN_PLUS + "used an ERP software package in {year} ({source}).", _ICT_SCOPE, ict=True),
    Indicator("bi_use", "isoc_eb_iip", "national", "E_ITBI",
              _TEN_PLUS + "used business intelligence software in {year} ({source}).", _ICT_SCOPE, ict=True),
    Indicator("business_software_use", "isoc_eb_iip", "national", "E_BSANY",
              _TEN_PLUS + "used ERP, CRM or business intelligence software in {year} ({source}).", _ICT_SCOPE,
              ict=True),
    Indicator("cloud_use", "isoc_cicce_use", "national", "",
              _TEN_PLUS + "bought cloud computing services in {year} ({source}).", _ICT_SCOPE, ict=True),
    Indicator("vacancy_rate", "jvs_a_rate_r2", "section", "",
              "In {country}, the job vacancy rate in NACE section {section} ({section_label}) was {value:.1f}% "
              "in {year} ({source}).",
              "national, NACE Rev. 2 section {section}; all enterprise sizes"),
    Indicator("birth_rate", "bd_size", "division", "ENT_BRTHR_PC",
              "In {country}, newly born enterprises were {value:.1f}% of all active enterprises in NACE division "
              "{division} ({division_label}) in {year} ({source}).",
              "national, NACE Rev. 2 division {division}; all enterprise sizes"),
)})

# The seller's category → the indicators that set its stage. Fixed and deterministic: no model picks a figure.
CATEGORY_INDICATORS: Mapping[str, tuple[str, ...]] = MappingProxyType({
    "ai": ("ai_use",),
    "crm": ("crm_use", "business_software_use"),
    "erp": ("erp_use", "business_software_use"),
    "bi": ("bi_use", "business_software_use"),
    "cloud": ("cloud_use",),
    "hr": ("vacancy_rate",),
    "finance": ("birth_rate",),
    "automation": ("ai_use", "business_software_use"),
})
# Which words in a category (free text from the Product Model, or a techdetect slug) name which category —
# English plus the Swedish/Norwegian/Danish stems a Nordic seller's own site uses. Checked in this order. The
# payroll stems stop short of "profitable" (lönsam, lønnsom, lønsom), and "bi" before a hyphen is "bi-weekly".
_CATEGORY_WORDS: tuple[tuple[str, re.Pattern[str]], ...] = tuple((key, re.compile(pattern, re.I)) for key, pattern in (
    ("ai", r"\b(?:ai|artificial intelligence|machine learning|llms?|generative|chat ?bots?|copilots?)\b"),
    ("crm", r"\b(?:crm|customer relationship|sales (?:software|platform|pipeline)|kundhantering|kundregister)\b"),
    ("erp", r"\b(?:erp|enterprise resource planning|affärssystem\w*|forretningssystem\w*|inventory management)\b"),
    ("bi", r"\b(?:bi\b(?!-)|business intelligence\b|analytics\b|dashboards?\b)"),
    ("cloud", r"\b(?:cloud|saas|iaas|paas|hosting|moln\w*|sky ?tjenest\w*)\b"),
    ("hr", r"\b(?:hr|hris|human resources?|recruit\w*|rekryter\w*|hiring|ats|applicant tracking|staffing|"
           r"bemanning\w*|talent)\b"),
    ("finance", r"\b(?:accounting|bookkeeping|bokför\w*|redovisning\w*|regnskap\w*|invoic\w*|faktur\w*|payroll|"
                r"lön(?!sam)\w*|lønn(?!som)\w*|løn(?!som|n)\w*|onboarding|incorporation|company formation|"
                r"business banking)\b"),
    ("automation", r"\b(?:automation|automate|rpa|workflows?)\b"),
))


def indicators_for(seller_category: object) -> tuple[str, ...]:
    """The indicator keys a seller's category earns, in :data:`CATEGORY_INDICATORS` order; () when none."""
    if not isinstance(seller_category, str):
        return ()
    text = unicodedata.normalize("NFKC", seller_category[:_CATEGORY_CHARS])
    keys = [ind for cat, pattern in _CATEGORY_WORDS if pattern.search(text) for ind in CATEGORY_INDICATORS[cat]]
    return tuple(dict.fromkeys(keys))


@dataclass(frozen=True)
class ContextLine:
    """One sourced sentence about a MARKET — a national or sector figure, never a statement about a company."""

    text: str                    # a fixed template, filled from the fields below
    value: float
    unit: str                    # "%"
    dataset: str
    year: int
    source_url: str              # a public URL a visitor can open
    indicator: str               # a key of INDICATORS
    country: str
    scope: str                   # which population the figure describes
    updated: str
    data_url: str
    licence: str
    attribution: str
    flags: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _context_query(dataset: str, cc: str, div: Division | None) -> _Query:
    geo = _EUROSTAT_GEO.get(cc, cc)
    if dataset in ("isoc_eb_ai", "isoc_cicce_use"):
        indic = "E_AI_TANY" if dataset == "isoc_eb_ai" else "E_CC"
        return _Query("eurostat", dataset, _eurostat_url(dataset, [
            ("geo", geo), ("unit", "PC_ENT"), ("indic_is", indic), ("size_emp", "GE10"), ("sinceTimePeriod", _since(5))]),
            f"stats://eurostat/{dataset}?geo={geo}&indic_is={indic}",
            _Select(fixed=(("freq", "A"), ("geo", geo), ("unit", "PC_ENT"), ("indic_is", indic), ("size_emp", "GE10"),
                           ("nace_r2", _ALL_BUT_FARMS_AND_FINANCE))),
            f"{dataset} geo={geo} {indic} GE10")
    if dataset == "isoc_eb_iip":
        keep = frozenset(INDICATORS[k].series for k in ("crm_use", "erp_use", "bi_use", "business_software_use"))
        return _Query("eurostat", dataset, _eurostat_url(dataset, [
            ("geo", geo), ("unit", "PC_ENT"), ("size_emp", "GE10"), ("sinceTimePeriod", _since(5))]),
            f"stats://eurostat/isoc_eb_iip?geo={geo}",
            _Select(fixed=(("freq", "A"), ("geo", geo), ("unit", "PC_ENT"), ("size_emp", "GE10"),
                           ("nace_r2", _ALL_BUT_FARMS_AND_FINANCE)), series=(("indic_is", keep),)),
            f"isoc_eb_iip geo={geo} GE10")
    if div is None:                                         # segment_context never asks without one
        raise ValueError(f"{dataset} is a sector figure and needs a division")
    if dataset == "jvs_a_rate_r2":
        return _Query("eurostat", dataset, _eurostat_url(dataset, [
            ("geo", geo), ("nace_r2", div.section), ("sinceTimePeriod", _since(5))]),
            f"stats://eurostat/jvs_a_rate_r2?geo={geo}&nace_r2={div.section}",
            _Select(fixed=(("freq", "A"), ("geo", geo), ("nace_r2", div.section), ("sizeclas", "TOTAL"),
                           ("unit", "AVG_A"))),
            f"jvs_a_rate_r2 geo={geo} nace_r2={div.section}")
    nace = f"{div.section}{div.code}"                       # bd_size
    return _Query("eurostat", dataset, _eurostat_url(dataset, [
        ("geo", geo), ("nace_r2", nace), ("sinceTimePeriod", _since(5))]),
        f"stats://eurostat/bd_size?geo={geo}&nace_r2={nace}",
        _Select(fixed=(("freq", "A"), ("geo", geo), ("nace_r2", nace), ("age", "TOTAL"), ("sizeclas", "TOTAL")),
                series=(("indic_sbs", frozenset({"ENT_BRTHR_PC"})),)),
        f"bd_size geo={geo} nace_r2={nace}")


def _line(ind: Indicator, reduced: _Reduced, q: _Query, cc: str, div: Division | None,
          allow: frozenset[str], known: set[str] | frozenset[str]) -> ContextLine | None:
    series = reduced.points.get(ind.series)
    if not series:
        return None
    year = max(series)                                  # the newest year with a usable value
    value, flag = series[year]
    if not 0 <= value <= 100:                           # every indicator here is a percentage
        return None
    source = "Eurostat" + _qualifier(flag)
    country = COUNTRY_NAMES[cc]
    fields = {"country": country, "value": value, "year": year, "source": source,
              "division": div.code if div else "", "division_label": div.label if div else "",
              "section": div.section if div else "", "section_label": div.section_label if div else ""}
    # a fixed template filled from numbers and Phiuto's own table; the net is a second one, and never fires
    text = _screened(ind.render(**fields), ind.allow(country, div) | allow, known)
    source_url = _EUROSTAT_PAGE.format(ind.dataset)
    if not text or not _link_ok(source_url) or not _link_ok(q.url):
        return None
    return ContextLine(text=text, value=round(float(value), 2), unit="%", dataset=ind.dataset, year=year,
                       source_url=source_url, indicator=ind.key, country=cc,
                       scope=ind.scope.format(**fields), updated=reduced.updated, data_url=q.url,
                       licence=EUROSTAT_LICENCE, attribution=f"Source: Eurostat, {ind.dataset}.",
                       flags=tuple(sorted(set(flag))))


async def segment_context(api: ApiClient, store: Store | None, country: str, nace_division: str | None,
                          seller_category: str | None, *, sources: list[SourceRow] | None = None,
                          budget: CallBudget | None = None, allow: frozenset[str] = frozenset(),
                          known: set[str] | frozenset[str] = frozenset(),
                          into: list[ContextLine] | None = None) -> list[ContextLine]:
    """Up to :data:`MAX_CONTEXT_LINES` why-now lines for one country, chosen by the seller's category through
    :data:`CATEGORY_INDICATORS` (a category outside the map → ``[]`` and no request). National lines need no
    division, but an ICT-survey line is not given for a division in a section the survey leaves out; a section
    or division line needs one that NACE Rev. 2.1 did not split. Each line is the newest year with a usable
    value. ``allow``/``known`` are the run's namesafe inputs for the (second) net over the finished sentence.
    Each line is also appended to ``into`` the moment it is found."""
    rows = sources if sources is not None else []
    budget = budget if budget is not None else CallBudget(MAX_CALLS_PER_QUERY)
    cc = normalise_country(country)
    keys = indicators_for(seller_category)
    if not cc or not keys:
        return []
    code = nace_division_of(nace_division)
    div = divisions()[code] if code else None
    lines: list[ContextLine] = []
    for key in keys:
        if len(lines) >= MAX_CONTEXT_LINES:
            break
        ind = INDICATORS[key]
        if ind.ict and not _ict_covers(div):
            continue
        if ind.level != "national" and (div is None or div.rev21 == "split"):
            continue
        if ind.level == "division" and not div.eurostat_sbs:   # type: ignore[union-attr]
            continue
        q = _context_query(ind.dataset, cc, div)
        reduced = await _fetch(api, store, q, budget, rows)
        line = _line(ind, reduced, q, cc, div, allow, known) if reduced is not None else None
        if line is not None:
            lines.append(line)
            if into is not None:
                into.append(line)
            rows.append(q.row("hit", "ok", url=line.source_url, year=line.year, indicator=ind.key))
    return lines


# ── the study: what the engine calls ─────────────────────────────────────────────────


@dataclass
class MarketStudy:
    sizes: list[SegmentSize] = field(default_factory=list)
    context: list[ContextLine] = field(default_factory=list)
    sources: list[SourceRow] = field(default_factory=list)
    markets: list[str] = field(default_factory=list)       # the countries studied, in the order asked
    omitted: list[str] = field(default_factory=list)       # ISO codes asked for, left out: over the cap or not covered
    context_markets: list[str] = field(default_factory=list)   # the markets asked for why-now lines (a category maps)

    @classmethod
    def empty(cls) -> MarketStudy:
        return cls()

    def facts(self) -> dict[str, list[Any]]:
        """The visitor-safe facts, as JSON-ready values: aggregates and fixed sentences only, markets in the order
        asked (whatever order they were answered in). ``market_omitted`` lists the countries asked for and NOT
        counted, and ``market_context_for`` the ones asked for why-now lines — a card must say both."""
        order = {cc: i for i, cc in enumerate(self.markets)}

        def place(item: SegmentSize | ContextLine) -> int:
            return order.get(item.country, len(order))

        return {"market_size": [s.to_dict() for s in sorted(self.sizes, key=place)],
                "market_context": [c.to_dict() for c in sorted(self.context, key=place)],
                "market_omitted": list(self.omitted), "market_context_for": list(self.context_markets)}


async def market_study(api: ApiClient, store: Store | None, countries: Iterable[str], nace_division: str | None,
                       min_employees: int | None, seller_category: str | None, *,
                       max_employees: int | None = None, allow: frozenset[str] = frozenset(),
                       known: set[str] | frozenset[str] = frozenset(), max_calls: int = MAX_CALLS_PER_STUDY,
                       deadline_s: float | None = STUDY_DEADLINE_S, into: MarketStudy | None = None) -> MarketStudy:
    """Segment size for up to :data:`MAX_COUNTRIES` markets — counted side by side, since SCB, SSB and Eurostat
    are different hosts — then why-now lines for the first :data:`MAX_CONTEXT_COUNTRIES`, within ``max_calls``
    requests in all. No request is started with less than :data:`MIN_CALL_S` left of ``deadline_s`` and each is
    bounded by the time left, so the study returns by its deadline on its own (``None``: no deadline, only the
    per-request bound). Everything lands in ``into`` (a new, empty :class:`MarketStudy` by default) the moment it
    is found — sizes, lines and a provenance row for every question, answered from cache, skipped at a cap, or
    cancelled in flight — so a caller that is cut off still holds what was found and the record of every request
    made. Countries asked for and left out (past :data:`MAX_COUNTRIES`, or outside EU27 + EFTA) are listed in
    ``study.omitted`` and the markets asked for why-now lines in ``study.context_markets``, so a card can say
    both."""
    study = into if into is not None else MarketStudy()
    rows = study.sources
    budget = CallBudget(max_calls, deadline_s=deadline_s)
    ccs: list[str] = []
    left_out: list[str] = []
    for raw in islice(countries or (), 64):                 # never read an unbounded iterable to the end
        cc = normalise_country(raw)
        if cc is None:                                       # an ISO-shaped code this module does not cover
            cc = _iso_shaped(raw)
            if cc and cc not in left_out:
                left_out.append(cc)
        elif cc not in ccs and cc not in left_out:
            (ccs if len(ccs) < MAX_COUNTRIES else left_out).append(cc)
    study.markets[:] = ccs
    study.omitted[:] = left_out
    study.context_markets[:] = ccs[:MAX_CONTEXT_COUNTRIES] if indicators_for(seller_category) else []

    async def count(cc: str) -> None:
        size = await segment_size(api, store, cc, nace_division or "", min_employees, max_employees=max_employees,
                                  sources=rows, budget=budget)
        if size is not None:
            study.sizes.append(size)

    await asyncio.gather(*(count(cc) for cc in ccs))
    study.sizes.sort(key=lambda s: ccs.index(s.country))
    for cc in study.context_markets:
        await segment_context(api, store, cc, nace_division, seller_category, sources=rows, budget=budget,
                              allow=allow, known=known, into=study.context)
    return study


@dataclass
class MarketStudyTask:
    """A :func:`market_study` running beside a run. Hold it (the strong reference its task needs) and end it
    exactly once: ``await result()`` where the run delivers, or ``await stop()`` on every other exit — an early
    one, or a plan edit that changed the markets (then start a new one). Either returns the study: what was found
    and a provenance row for every request made, a request cut off in flight included. Neither raises."""

    study: MarketStudy
    task: asyncio.Task[MarketStudy]

    async def result(self) -> MarketStudy:
        """Wait for the study — bounded by its own deadline — and return it."""
        await asyncio.wait({self.task})
        return self._settled()

    async def stop(self) -> MarketStudy:
        """Cancel the study if it is still running and return what it has."""
        self.task.cancel()
        await asyncio.wait({self.task})
        return self._settled()

    def _settled(self) -> MarketStudy:
        if not self.task.cancelled() and (exc := self.task.exception()) is not None:
            log.info("marketsize skipped: %s", type(exc).__name__)
        return self.study


def start_market_study(api: ApiClient, store: Store | None, countries: Iterable[str], nace_division: str | None,
                       min_employees: int | None, seller_category: str | None, *,
                       max_employees: int | None = None, allow: frozenset[str] = frozenset(),
                       known: set[str] | frozenset[str] = frozenset(), max_calls: int = MAX_CALLS_PER_STUDY,
                       deadline_s: float = STUDY_DEADLINE_S) -> MarketStudyTask:
    """Start :func:`market_study` as a task on the running loop, filling a study the handle holds, under
    ``quietly`` with an outer bound of the deadline plus :data:`DEADLINE_GRACE_S` (the study ends by its own
    deadline first; the outer bound is the backstop, and even then the study keeps what it found)."""
    loop = asyncio.get_running_loop()       # first: with no running loop there is no coroutine to leak
    deadline = STUDY_DEADLINE_S
    if isinstance(deadline_s, (int, float)) and not isinstance(deadline_s, bool) and math.isfinite(deadline_s):
        deadline = max(0.0, float(deadline_s))
    study = MarketStudy()

    async def work() -> MarketStudy:
        # built here, inside the task: a task cancelled before its first step never starts this, so no coroutine
        # is left un-awaited
        return await quietly(
            "marketsize", study,
            market_study(api, store, countries, nace_division, min_employees, seller_category,
                         max_employees=max_employees, allow=allow, known=known, max_calls=max_calls,
                         deadline_s=deadline, into=study),
            timeout_s=deadline + DEADLINE_GRACE_S)

    coro = work()
    try:
        task = loop.create_task(coro, name="marketsize")
    except BaseException:
        coro.close()
        raise
    return MarketStudyTask(study, task)


@lru_cache(maxsize=1)
def template_allow() -> frozenset[str]:
    """Every word this module's own sentences use that namesafe could read as a name ("Statistics Sweden",
    division labels): the allow-set a SECOND net over these facts (publicview) must pass."""
    table = divisions()
    return namesafe.allow_set("Eurostat", "NACE", *_PUBLISHERS.values(), *COUNTRY_NAMES.values(),
                              *(d.label for d in table.values()), *(d.section_label for d in table.values()))


__all__ = [
    "CACHE_DAYS", "CATEGORY_INDICATORS", "COUNTRY_NAMES", "EUROSTAT_LICENCE", "HOST_MIN_INTERVAL_S", "INDICATORS",
    "LANE", "MARKETSIZE_HOSTS", "MAX_BYTES", "MAX_CALLS_PER_QUERY", "MAX_CALLS_PER_STUDY", "MAX_CONTEXT_COUNTRIES",
    "MAX_CONTEXT_LINES", "MAX_COUNTRIES", "REQUESTED_LANE", "SCB_LICENCE", "SSB_LICENCE", "STUDY_DEADLINE_S",
    "BandCount", "CallBudget", "ContextLine", "Cube", "Division", "Indicator", "JsonStatError", "MarketStudy",
    "MarketStudyTask", "SegmentSize", "coverage_line", "decode_jsonstat", "divisions", "indicators_for",
    "jsonstat_status", "main_division", "market_study", "nace_division_of", "normalise_country", "read_jsonstat",
    "scout_line", "segment_context", "segment_size", "start_market_study", "sum_sizes", "template_allow",
]
