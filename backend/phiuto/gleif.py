"""``gleif`` — corporate group roll-up from the Global LEI Index (an extra study; lane ``registers``).

Three sister subsidiaries are one account, not three leads, and a sister of a company the seller
already sells to is not a new prospect. The Global Legal Entity Identifier Foundation (GLEIF) publishes
every LEI record and the parent relationships companies report with it, keyless, under **CC0 1.0**
("The data available through the Access Service are provided under the CC0 licence";
https://www.gleif.org/en/meta/lei-data-terms-of-use). Nothing here may imply GLEIF endorses Phiuto.

The join is **exact**: a company's national register number (``entity.registeredAs``) and its legal
address country — never a name search, which returns look-alikes (a bank registered under another
number came back for a Swedish company's name while this was researched). Then the reported ultimate
(or direct) parent: the relationship record first, validated, then the parent's own LEI record.

Shapes verified against the live endpoint (``api.gleif.org/api/v1``) on 2026-09-29, eleven requests:

* ``GET /lei-records?filter[entity.registeredAs]=…&filter[entity.legalAddress.country]=…&page[size]=5``.
  The filter is an exact string match: Sweden holds ``556703-7485`` (the undashed spelling returns
  nothing), Norway ``979 443 471`` (the unspaced spelling returns nothing), and a comma is an OR — one
  request carries both spellings. Records carry ``relationships.ultimate-parent.links`` with either a
  ``relationship-record`` (a parent is reported) or a ``reporting-exception``.
* ``GET /lei-records/{lei}/ultimate-parent-relationship`` and ``…/direct-parent-relationship``:
  ``startNode``/``endNode`` LEIs, ``type`` ``IS_ULTIMATELY_CONSOLIDATED_BY`` / ``IS_DIRECTLY_CONSOLIDATED_BY``,
  ``status`` ``ACTIVE``, ``registration.status`` ``PUBLISHED``, ``corroborationLevel``. An entity with no
  relationship record answers **404** (``{"errors": [{"status": "404", …}]}``).
* ``GET /lei-records/{lei}``: one record in ``data``. A parent's LEI may be ``LAPSED`` (not renewed)
  and still name the parent; that is the live case for the Swedish example used in the tests.
* Answers are ``application/vnd.api+json``; the verification asked with that ``Accept`` header and so
  does this module, plus ``Accept-Encoding: identity`` (no compressed body is asked for). ``ApiClient`` reads a
  whole body before its 4 MB check, so a server that compressed anyway would still be inflated first: that
  bound is the client's, not this module's (requested in the integration note).

A twelfth request (2026-09-29) asked ``/entity-legal-forms`` for the Nordic and French legal-form codes: the
``filter[countryCode]`` parameter was ignored (3,599 codes, unfiltered), so no sole-trader ELF code list could
be verified and ``entity.legalForm`` is not read.

UNVERIFIED: the rate limit (60 requests a minute per a search snippet of GLEIF's docs; no rate-limit
header was seen), the register-number spellings GLEIF holds for Finland, Denmark, France and the UK
(both likely spellings are sent in one OR filter and the answer is compared digit for digit), and
relationship statuses other than the ones named above (anything else is ignored).

Personal data. A person is never looked up and never read as a company:

* **Numbers sent.** A Swedish number whose third digit is 0 or 1 is a personnummer and a British
  Companies House number belongs to an incorporated body, so SE and GB numbers are checked by their
  format. A Norwegian, Finnish, Danish or French number looks the same for a sole trader (ENK,
  toiminimi, enkeltmandsvirksomhed, entrepreneur individuel) as for a company: it is sent only with
  ``number_source="register"``, the caller's word that a register adapter which refuses sole traders
  supplied it (``registers.py``: Brreg AS/ASA/NUF only, PRH Oy only). Numbers read from a site or a
  document are Swedish only.
* **Records read.** Only entity categories ``GENERAL`` and ``BRANCH`` (a ``FUND`` at the top of a chain is
  not a corporate group either). A record whose number is shaped like a personal identity number, whose
  name carries a sole-trader marker ("EI", "Tmi", "ENK", "enskild firma" …), or whose name holds a given
  name with no legal form ("SVENSSON ANNA", "Anna Svensson") is a person filed under the wrong category:
  refused whole — nothing of it is returned, and the week's cache remembers only the refusal.
* **Names that leave.** A company named after its owner ("Karin Lindqvist Holding AB") still groups, by
  its LEI, inside the module; its name, its LEI and every link to its record stay out of the facts and the
  provenance rows, and a parent's such name is never cached. The lead's own name passes
  :func:`lead_name` (a given name in it must be vouched for by the lead's own name); a parent's passes
  :func:`parent_name` (no given name at all, and a holding company's name only when the lead's own name
  vouches for it). A parent's register number is never returned. Every name that may leave (the lead's, a
  parent's, the name in a merge or exclusion reason) passes the shared second screen
  (``extras_types.screen_text``) as well, on the name as it came and as cleaned: a hyphen, an underscore, a
  camel-case boundary, spaced-out letters or an invisible character no longer hides a person's name, and a
  name carrying an address, a phone number or a profile link is withheld (final review 2026-09-30, C1 and C2).
  What leaves is the cleaned text, never the original. The other strings of a fact and of a provenance row are
  not free text: the LEI (ISO 17442 checksum), the country (two capitals), the statuses and the corroboration
  level (closed sets), and URLs the module builds from a checked LEI and its own fixed paths, which
  :func:`_public_url` re-checks (no whitespace, no encoded control, nothing off ``api.gleif.org``).
* Only the LEI, the legal name, the legal-address COUNTRY, the register number and the statuses are
  read — other names, address lines (``c/o`` lines, ``mailRouting``), headquarters and reporting-exception
  reasons (one of which is "natural persons") are never looked at.

Coverage is honest by construction: LEI holders skew to larger or finance-active companies, so a missing
LEI or a reporting exception means UNKNOWN — never "no parent" — and a company without one is its own
group. Load: :data:`MAX_REQUESTS_PER_COMPANY` (lookup + relationship + parent record), a per-run
:class:`GleifRun`, one request per :data:`MIN_INTERVAL_S` across the whole process, a pause after a 429
(:data:`RATE_LIMIT_PAUSE_S`) or after :data:`MAX_CONSECUTIVE_FAILURES` failures in a row
(:data:`OUTAGE_PAUSE_S`), one in-flight request per answer within a run, and answers cached a week in the
payload store (:data:`CACHE_DAYS`, the register week). The seller's customers are asked one after another inside a
TOTAL deadline (:data:`CUSTOMER_TOTAL_BUDGET_S`; a cold customer is about 3 s at the shared second) and gathered
progressively (:class:`CustomerKeys`), so a caller that cuts the study off keeps what was found and every row sent.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import unicodedata
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timedelta, timezone
from typing import Any, Literal, Protocol
from urllib.parse import urlencode

from . import namesafe
from .apiclient import ApiClient, ApiUnavailable, expected_shape
from .extras_types import SourceRow, name_shaped, screen_text, slug_names_someone
from .htmltext import valid_orgnr
from .llm import BudgetExceeded

log = logging.getLogger("phiuto.gleif")

GLEIF_HOSTS = frozenset({"api.gleif.org"})
_API = "https://api.gleif.org/api/v1"
_RECORDS_URL = f"{_API}/lei-records"      # a record row's URL when the record may not be linked (see _parent)
LANE = "registers"
ENGINE = "gleif"
LICENCE = "CC0 1.0"

CACHE_DAYS = 7                   # the register week: store._REGISTER_CACHE_DAYS keeps application/json rows that long
MAX_REQUESTS_PER_COMPANY = 3     # lookup + ultimate-parent relationship + parent record
MAX_COMPANIES_PER_RUN = 60       # companies that SENT a request; a cached or never-asked company takes no slot
MAX_REQUESTS_PER_RUN = 150
MAX_CUSTOMER_LOOKUPS = 10        # distinct seller-customer numbers resolved per call of customer_keys_for
# The whole customer study: ten cold customers are thirty requests (lookup + relationship + parent record each) at the
# process-wide MIN_INTERVAL_S, so 30 s before GLEIF's own latency. 45 s holds that with a little slack and ends BEFORE
# the facade's own 60 s deadline (extras.customer_group_keys: 60 * timeout_scale), so the study returns what it found
# instead of being cut off; a caller with a shorter deadline passes its own ``total_budget_s`` and ``result=``.
CUSTOMER_TOTAL_BUDGET_S = 45.0
REQUEST_TIMEOUT_S = 10.0         # the whole request, a slow drip included
MIN_WINDOW_S = 2.0               # a request starts only if this much of the caller's budget is left
MIN_INTERVAL_S = 1.0             # one request a second across the process: GLEIF's 60 a minute (UNVERIFIED)
MAX_CONSECUTIVE_FAILURES = 2     # 5xx / 403 / timeouts / unreadable answers in a row: an outage
OUTAGE_PAUSE_S = 120.0
RATE_LIMIT_PAUSE_S = 60.0        # after a 429, nothing from any run for a minute
PAGE_SIZE = 5                    # an exact register-number match is one record; five is room for duplicates
MAX_JSON_DEPTH = 32              # a live record is 8 deep
MAX_JSON_NODES = 50_000          # a live page of five records is a few hundred
MAX_NAME_CHARS = 160             # longer is withheld whole, never cut
MAX_REGNO_CHARS = 40
MAX_REASON_NAME_WORDS = 8        # a name longer than this is a sentence, not a company, in a reason
_MAX_CACHE_BYTES = 64_000
_CACHE_SKEW = timedelta(minutes=5)   # a cache row dated further ahead than this is a miss
_MAX_WAKES = 1_000

BASIS = ("GLEIF LEI records (CC0 1.0): the parent relationship as the company reported it to its LEI issuer, "
         "matched on its organisation number from the company register.")
BASIS_SITE = ("GLEIF LEI records (CC0 1.0): the parent relationship as the company reported it to its LEI issuer, "
              "matched on the organisation number printed on the company's own website (self-declared) and on a "
              "registered name that matches the company's.")
COVERAGE = ("LEI records cover mostly larger or finance-active companies; a company without one, or without a "
            "reported parent, may still belong to a group.")

_ACCEPT = {"Accept": "application/vnd.api+json", "Accept-Encoding": "identity"}
_ACCEPTED_CATEGORIES = frozenset({"GENERAL", "BRANCH"})
# LEI registration statuses that still describe a live entity. LAPSED = not renewed: the entity and its name
# stand. RETIRED / MERGED / ANNULLED / DUPLICATE describe an identifier that no longer should key anything.
_USABLE_REGISTRATION = frozenset({"ISSUED", "LAPSED", "PENDING_TRANSFER", "PENDING_ARCHIVAL"})
_REL_TYPE = {"ultimate": "IS_ULTIMATELY_CONSOLIDATED_BY", "direct": "IS_DIRECTLY_CONSOLIDATED_BY"}
_CORROBORATION = frozenset({"FULLY_CORROBORATED", "PARTIALLY_CORROBORATED", "ENTITY_SUPPLIED_ONLY"})
SUPPORTED_COUNTRIES = frozenset({"SE", "NO", "FI", "DK", "FR", "GB"})
# Countries whose company-number FORMAT can never be a natural person's: a Swedish organisationsnummer (a
# personnummer has a 0 or 1 third digit and is refused) and a Companies House number (incorporated bodies only).
PERSON_SAFE_COUNTRIES = frozenset({"SE", "GB"})

_LEI = re.compile(r"[0-9A-Z]{18}[0-9]{2}")
_REGNO_CHARS = re.compile(r"[0-9A-Za-z \t .\-‐-―]+")
_SCHEME = re.compile(r"^\s*(?:javascript|data|vbscript|file|about|blob)\s*:", re.IGNORECASE)
_DOTTED = re.compile(r"(?<![^\W\d_])((?:[^\W\d_]\.){2,4})")      # "S.A.", "N.V.", "S.p.A." → one legal-form word
_FORM_TOKEN = re.compile(r"[^\W\d_]+(?:[./][^\W\d_]+)*\.?")

Which = Literal["ultimate", "direct"]
Link = Literal["reported", "exception", ""]
NumberSource = Literal["register", "site", "document"]
Relation = Literal["sister", "parent", "subsidiary", "same_entity"]

_MISS: Any = object()


class PayloadStore(Protocol):
    def get_payload(self, url: str) -> dict[str, Any] | None: ...

    def put_payload(self, url: str, final_url: str, status: int, content_type: str,
                    body: str, outcome: str = "ok") -> None: ...


# ── the upstream every run shares ────────────────────────────────────────────


def _clock() -> float:
    return time.monotonic()


class _Upstream:
    """api.gleif.org as every run in this process shares it: when it was last asked, until when it rests
    (after a 429, or after consecutive failures), and the answers being fetched right now (so a second company,
    of this run or another, waits for an answer instead of asking again). The pacing and pause state is plain
    floats; an in-flight entry lives only while its request does."""

    def __init__(self) -> None:
        self.last_sent = float("-inf")
        self.paused_until = float("-inf")
        self.failures = 0
        self.inflight: dict[str, _Flight] = {}

    def blocked(self) -> bool:
        return _clock() < self.paused_until

    def failed(self) -> None:
        self.failures += 1
        if self.failures >= MAX_CONSECUTIVE_FAILURES:
            self.paused_until = max(self.paused_until, _clock() + OUTAGE_PAUSE_S)

    def answered(self) -> None:
        self.failures = 0

    def rate_limited(self) -> None:
        self.paused_until = max(self.paused_until, _clock() + RATE_LIMIT_PAUSE_S)


_UPSTREAM = _Upstream()


class _Flight:
    """One answer being fetched within a run: the other companies that need it wait for it instead of asking."""

    __slots__ = ("done", "sent", "value")

    def __init__(self) -> None:
        self.done = asyncio.Event()
        self.value: Any = _MISS
        self.sent = False


# ── what the module hands back ───────────────────────────────────────────────


@dataclass(frozen=True)
class LeiRecord:
    """One legal entity as GLEIF holds it — the fields this module reads, nothing else."""

    lei: str
    legal_name: str              # "" when withheld (namesafe, a name built on a person's, a hostile string)
    country: str                 # legal-address country, ISO 3166-1 alpha-2
    registered_as: str           # the lead's own register number as GLEIF spells it; "" on every parent
    status: str                  # LEI registration status: ISSUED, LAPSED, PENDING_TRANSFER, PENDING_ARCHIVAL
    entity_status: str = "ACTIVE"
    category: str = "GENERAL"    # GENERAL or BRANCH — nothing else is ever returned
    ultimate_link: Link = ""     # "reported": a parent relationship exists; "exception": the parent is UNKNOWN
    direct_link: Link = ""

    @property
    def record_url(self) -> str:
        return _public_url(f"{_API}/lei-records/{self.lei}")     # "" for anything that is not a checked LEI's path


@dataclass
class GleifRun:
    """One run's GLEIF allowance, shared by every company of the run. A company takes a slot when it sends
    its first request; a 429 pauses the run (and, for a minute, every run)."""

    max_companies: int = MAX_COMPANIES_PER_RUN
    max_requests: int = MAX_REQUESTS_PER_RUN
    companies: int = 0
    requests: int = 0
    paused: bool = False


@dataclass
class Trail:
    """One company's request allowance and provenance: pass the same trail to every call made for it.
    ``deadline`` (a :func:`_clock` time) ends the asking early instead of being cut off mid-request."""

    cap: int = MAX_REQUESTS_PER_COMPANY
    run: GleifRun | None = None
    requests: int = 0
    sources: list[SourceRow] = field(default_factory=list)
    capped: bool = False
    rate_limited: bool = False
    deadline: float | None = None

    def _may_send(self) -> bool:
        run = self.run
        if self.rate_limited or (run is not None and run.paused) or _UPSTREAM.blocked():
            return False
        if self.requests >= self.cap:
            return False
        if run is not None and (run.requests >= run.max_requests
                                or (self.requests == 0 and run.companies >= run.max_companies)):
            return False
        return True

    async def acquire(self) -> bool:
        """Wait for GLEIF's next free second, then charge one request — only when it is sent right now, so a
        caller that gives up (or is cancelled) while waiting has spent nothing."""
        for _ in range(_MAX_WAKES):
            if not self._may_send():
                break
            now = _clock()
            wait = max(0.0, _UPSTREAM.last_sent + MIN_INTERVAL_S - now)
            # no request starts that could not finish inside the caller's budget — an idle upstream included: a
            # request sent with no time left is a request wasted (and charged), whoever's fault the timeout is
            if self.deadline is not None and now + wait + min(REQUEST_TIMEOUT_S, MIN_WINDOW_S) > self.deadline:
                break
            if wait <= 0:
                _UPSTREAM.last_sent = now
                if self.run is not None:
                    if self.requests == 0:
                        self.run.companies += 1
                    self.run.requests += 1
                self.requests += 1
                return True
            await asyncio.sleep(wait)
        self.capped = True
        return False

    def timeout(self) -> float:
        if self.deadline is None:
            return REQUEST_TIMEOUT_S
        return max(0.001, min(REQUEST_TIMEOUT_S, self.deadline - _clock()))

    async def wait(self, event: asyncio.Event) -> bool:
        if self.deadline is None:
            await event.wait()
            return True
        remaining = self.deadline - _clock()
        if remaining <= 0:
            return False
        try:
            async with asyncio.timeout(remaining):
                await event.wait()
        except TimeoutError:
            return False
        return True


@dataclass(frozen=True)
class GroupEntry:
    """A company handed to :func:`collapse_groups`: its id, its display name, its :func:`group_key`, its own
    LEI when known (so a parent that is itself on the list joins its subsidiaries), and whether its number is
    ``verified`` (a register's) or self-declared (printed on its own site)."""

    company_id: str
    name: str
    key: str
    lei: str = ""
    verified: bool = True


@dataclass
class GroupResult:
    """What :func:`group_for` found for one company. ``parent`` is the reported ultimate parent; None means
    UNKNOWN (no LEI, a reporting exception, nothing usable reported) — never "has no parent"."""

    company_id: str
    record: LeiRecord | None = None
    parent: LeiRecord | None = None
    direct: LeiRecord | None = None
    parent_basis: Literal["reported", "unknown"] = "unknown"
    corroboration: str = ""
    sources: list[SourceRow] = field(default_factory=list)
    requests: int = 0
    capped: bool = False
    number_source: str = "register"

    @property
    def key(self) -> str:
        return group_key(self.company_id, self.record, self.parent)

    def entry(self, name: str) -> GroupEntry:
        return GroupEntry(self.company_id, name, self.key, self.record.lei if self.record else "",
                          verified=self.number_source != "site")

    def fact(self) -> dict[str, Any] | None:
        """The visitor-safe fact: structured fields only — the client composes the sentence. None when this
        company has no LEI record (absence proves nothing, so nothing is said). A record whose name is
        withheld is not linked and its LEI is not shown: the record names it one click away."""
        rec = self.record
        if rec is None:
            return None
        shown = bool(rec.legal_name)
        parent = None
        parent_shown = True
        if self.parent is not None:
            parent_shown = bool(self.parent.legal_name)
            parent = {"relation": "ultimate", "lei": self.parent.lei if parent_shown else "",
                      "name": self.parent.legal_name, "country": self.parent.country,
                      "lei_status": self.parent.status, "corroboration": self.corroboration,
                      "record_url": self.parent.record_url if parent_shown else ""}
        return {"source": "GLEIF", "licence": LICENCE, "lei": rec.lei if shown else "", "legal_name": rec.legal_name,
                "lei_status": rec.status, "record_url": rec.record_url if shown else "",
                "group_key": self.key if shown and parent_shown else "", "parent_known": parent is not None,
                "parent": parent, "number_source": self.number_source,
                "basis": BASIS_SITE if self.number_source == "site" else BASIS, "coverage": COVERAGE}


@dataclass
class CustomerKeys:
    """What :func:`customer_keys_for` has gathered, filled AS IT GOES: pass one as ``result=`` and a caller that cuts
    the study off (``quietly``'s deadline, a cancelled task) still holds every key found and the provenance row of
    every request sent. ``keys`` maps a customer's LEI and its ultimate parent's to the customer's name (company
    data, for :func:`collapse_groups`); ``sources`` are the rows (the only thing that may be recorded); ``asked`` is how
    many distinct customer numbers were looked up (a customer the time ran out before is not counted),
    ``resolved`` how many of those have an LEI record, ``requests`` how
    many GLEIF requests were sent; ``capped`` is True when the study stopped short (time, run allowance, a pause)."""

    keys: dict[str, str] = field(default_factory=dict)
    sources: list[SourceRow] = field(default_factory=list)
    asked: int = 0
    resolved: int = 0
    requests: int = 0
    capped: bool = False


# ── identifiers ──────────────────────────────────────────────────────────────


def valid_lei(value: Any) -> bool:
    """An ISO 17442 LEI: 18 upper-case alphanumerics and two check digits, mod 97 == 1. Anything else never
    reaches a URL path."""
    if not isinstance(value, str) or not _LEI.fullmatch(value):
        return False
    return int("".join(str(int(c, 36)) for c in value)) % 97 == 1


def _mod11(digits: str, weights: Sequence[int]) -> int:
    return sum(int(d) * w for d, w in zip(digits, weights)) % 11


def _luhn(digits: str) -> bool:
    total = 0
    for i, c in enumerate(reversed(digits)):
        n = int(c) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


def company_number(country: str, regno: str) -> str:
    """The register number in one spelling (digits, or GB's letters and digits), or ``""`` when it is not a
    checked register number of a supported country — a personnummer, a typo, or anything that could widen the
    API's OR filter. A FORMAT check: whether a NO/FI/DK/FR number is a sole trader's only a register knows."""
    country = (country or "").strip().upper()
    raw = (regno or "").strip() if isinstance(regno, str) else ""
    if country not in SUPPORTED_COUNTRIES or not raw or len(raw) > MAX_REGNO_CHARS or not _REGNO_CHARS.fullmatch(raw):
        return ""
    compact = re.sub(r"[^0-9A-Za-z]", "", raw).upper()
    if country == "GB":
        return compact if re.fullmatch(r"\d{8}|[A-Z]{2}\d{6}", compact) else ""
    if not compact.isdigit():
        return ""
    if country == "SE":
        if len(compact) == 12 and compact.startswith("16"):      # the century-style prefix some systems print
            compact = compact[2:]
        return compact if valid_orgnr(compact) else ""           # a 0/1 third digit is a birth month: a person
    if country == "NO":
        if len(compact) != 9:
            return ""
        rest = 11 - _mod11(compact[:8], (3, 2, 7, 6, 5, 4, 3, 2))
        return compact if (0 if rest == 11 else rest) == int(compact[8]) else ""
    if country == "FI":
        if len(compact) != 8:
            return ""
        rest = _mod11(compact[:7], (7, 9, 10, 5, 8, 4, 2))
        return compact if rest != 1 and (0 if rest == 0 else 11 - rest) == int(compact[7]) else ""
    if country == "DK":
        return compact if len(compact) == 8 and _mod11(compact, (2, 7, 6, 5, 4, 3, 2, 1)) == 0 else ""
    if country == "FR":
        return compact if len(compact) == 9 and _luhn(compact) else ""
    return ""


def _askable(country: str, regno: str, number_source: str) -> str:
    """The number to send, or "" — a site's or a document's number only where its format can never be a
    person's, and a site's only in Sweden (``htmltext.find_orgnr`` reads Swedish numbers only)."""
    if number_source == "site" and country != "SE":
        return ""
    if number_source != "register" and country not in PERSON_SAFE_COUNTRIES:
        return ""
    return company_number(country, regno)


def query_formats(country: str, number: str) -> list[str]:
    """The spellings to ask for in one OR filter: GLEIF matches the string exactly (verified live: SE with a
    dash, NO with spaces; the others are the two likely spellings, unverified)."""
    n = number
    if country == "SE":
        return [f"{n[:6]}-{n[6:]}", n]
    if country == "NO":
        return [f"{n[:3]} {n[3:6]} {n[6:]}", n]
    if country == "FI":
        return [f"{n[:7]}-{n[7:]}", n]
    if country == "DK":
        return [n, f"{n[:2]} {n[2:4]} {n[4:6]} {n[6:]}"]
    if country == "FR":
        return [n, f"{n[:3]} {n[3:6]} {n[6:]}"]
    return [n]


def _same_number(country: str, registered_as: str, number: str) -> bool:
    compact = re.sub(r"[^0-9A-Za-z]", "", registered_as or "").upper()
    if country == "SE" and len(compact) == 12 and compact.startswith("16"):
        compact = compact[2:]
    return bool(compact) and compact == number


def _person_number(country: str, value: Any) -> bool:
    """A personal identity number in a record's register-number field: the entity is a person."""
    if not isinstance(value, str):
        return False
    digits = re.sub(r"\D", "", value)
    if country == "SE":
        if len(digits) == 12 and digits[:2] in ("18", "19", "20"):
            digits = digits[2:]
        return len(digits) == 10 and digits[2] < "2"
    if country == "NO":
        return len(digits) == 11                     # a fødselsnummer; an organisation number has nine digits
    if country == "DK":
        return len(digits) == 10                     # a CPR number; a CVR number has eight
    if country == "FI":
        return re.fullmatch(r"\d{6}[-+A-Y]\d{3}[0-9A-Y]", value.strip().upper()) is not None   # a henkilötunnus
    if country == "FR":
        return len(digits) in (13, 15)               # a NIR; a SIREN has nine
    return False


# ── names ────────────────────────────────────────────────────────────────────

# Letters that render as a blank but are not whitespace (namesafe deletes some, which joins the words either side
# into one it cannot read), and small capitals / phonetic letters that read as ordinary capitals. A name holding
# one is withheld whole, never cleaned: "AnnaㅤSvensson" and "Aɴɴᴀ Sᴠᴇɴssᴏɴ" read as a person's name.
_BLANK_LETTERS = frozenset("ᅟᅠㅤﾠ⠀")
_LOOKALIKE_RANGES = ((0x0250, 0x02AF), (0x1D00, 0x1DBF), (0xA730, 0xA731))
_SYMBOLS_OK = frozenset("®™©°")


def _unreadable(c: str) -> bool:
    if c in _BLANK_LETTERS:
        return True
    o = ord(c)
    if any(lo <= o <= hi for lo, hi in _LOOKALIKE_RANGES):
        return True
    return unicodedata.category(c) in ("So", "Sk", "Me") and c not in _SYMBOLS_OK


def _clean_name(value: Any) -> str:
    """A third party's name as data: controls, bidi and zero-width characters out, NFC, whitespace folded —
    repeated to a fixed point, so cleaning twice changes nothing. Markup, a URL scheme, an over-long value, or
    a letter that renders as a blank or as a look-alike capital withholds it whole. An input over four times
    the cap is refused before any character is read (it runs on the event loop every run shares)."""
    if not isinstance(value, str) or len(value) > MAX_NAME_CHARS * 4:
        return ""
    text = value
    for _ in range(4):
        step = "".join(" " if c.isspace() else c for c in text if c.isspace() or unicodedata.category(c)[0] != "C")
        step = " ".join(unicodedata.normalize("NFC", step).split())
        if step == text:
            break
        text = step
    else:
        return ""
    if (not text or len(text) > MAX_NAME_CHARS or "<" in text or ">" in text or "://" in text or _SCHEME.match(text)
            or any(_unreadable(c) for c in text)):
        return ""
    return text


# Every URL this module lets out is built from ``_API`` and a checked LEI or a fixed path; none is copied from an answer.
# This is the last check on them (final review 2026-09-30: a whitespace, ``%20``, ``%09`` or ``%0a`` inside a URL carried a
# person's name out of two sibling modules). The only escapes it allows are the three ``urlencode`` writes for the lookup
# filter: ``[``, ``]`` and the comma of the OR; a ``+`` (a Norwegian number's spaces) is digits' company only.
_URL_ESCAPES = re.compile(r"%(?:5[BD]|2C)", re.I)
_URL_SHAPE = re.compile(r"https://api\.gleif\.org/api/v1/[A-Za-z0-9/_.\-]*(?:\?[A-Za-z0-9_.\-=&+]*)?")


def _public_url(url: Any) -> str:
    """``url`` when it is a plain ``https://api.gleif.org/api/v1/...`` address with no whitespace, no control character
    (raw or percent-encoded), no userinfo and no other host; else ``""``."""
    if not isinstance(url, str) or len(url) > 400 or ".." in url or "//" in url[8:]:
        return ""
    if not _URL_SHAPE.fullmatch(_URL_ESCAPES.sub("", url)) or slug_names_someone(url):
        return ""      # the shared slug reader (``extras_types.slug_names_someone``): no path or query value that names anyone
    return url


def _clean_regno(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    text = " ".join(value.split())
    return text if text and len(text) <= MAX_REGNO_CHARS and _REGNO_CHARS.fullmatch(text) else ""


def _folded(*words: str) -> frozenset[str]:
    return frozenset(namesafe.fold(w) for w in words)


# Legal forms as a registered name prints them, folded and without dots or slashes ("A/S" → "as", "S.A." → "sa").
_LEGAL_FORMS = _folded(*(
    "ab aktiebolag aktiebolaget publ hb handelsbolag handelsbolaget kb kommanditbolag kommanditbolaget ekonomisk "
    "förening föreningen stiftelse stiftelsen bostadsrättsförening brf as asa nuf aps is ivs ks ps amba smba fmba oy "
    "oyj ky ay osk ltd limited plc llp lp llc inc incorporated corp corporation company gmbh ag kg ohg ug kgaa "
    "sa sas sasu sarl eurl sca scs snc sci scop scp sel selarl gie sem se bv nv vof cv srl spa sl slu sro ou uab "
    "sia ehf hf sf ans da ba kf").split())
_LEGAL_FORM_PAIRS = frozenset({("ek", "for"), ("sp", "z")})
# Words a sole trader's registered name carries by law or by custom: a French EI (since 2022 "EI" or
# "entrepreneur individuel" stands beside the name), a Finnish toiminimi ("Tmi"), a Norwegian ENK.
_SOLE_TRADER = _folded(*"ei eirl tmi toiminimi enk enkeltpersonforetak enkeltmandsvirksomhed".split())
_SOLE_TRADER_PAIRS = frozenset({("entrepreneur", "individuel"), ("enskild", "firma"), ("enskild", "naringsidkare"),
                                ("yksityinen", "elinkeinonharjoittaja"), ("micro", "entrepreneur"),
                                ("auto", "entrepreneur")})
# The words of an owner's holding vehicle: "Lindqvist Holding AB" is a family's name on a company.
_HOLDING = _folded(*("holding holdings förvaltning förvaltnings invest invests investment investments investering "
                     "investeringar intressenter kapital capital family familj familjen familie ägande ägarbolag "
                     "beteiligung beteiligungen participations").split())
_FILLER = _folded(*"i och and of the de du la le von af av og und et".split())
_GENERIC = _folded(*("group gruppen koncernen holding holdings sverige sweden svenska svensk nordic nordics norden "
                     "norge norway danmark denmark suomi finland international scandinavia").split())


def _form_keys(name: str) -> list[str]:
    return [namesafe.fold(t).replace(".", "").replace("/", "") for t in _FORM_TOKEN.findall(namesafe.clean(name))]


def _pair(keys: list[str], pairs: frozenset[tuple[str, str]]) -> bool:
    return any((a, b) in pairs for a, b in zip(keys, keys[1:]))


def _given_tokens(name: str) -> frozenset[str]:
    """The given names in a name, in any position and any case ("SVENSSON ANNA" holds "anna"): the words
    ``namesafe.vouchable`` leaves out of ``namesafe.allow_set``."""
    return namesafe.allow_set(name) - namesafe.vouchable(name)


def _reads_as(name: str) -> Literal["company", "owner", "person", "unreadable"]:
    """What a registered name says the entity is. "person": a sole-trader marker, or a given name with no legal
    form — the record is refused whole. "owner": a company named after a person ("Karin Lindqvist Holding
    AB") — it groups, its name never leaves unless vouched for. "unreadable": withheld by :func:`_clean_name`."""
    if not name:
        return "unreadable"
    keys = _form_keys(name)
    if any(k in _SOLE_TRADER for k in keys) or _pair(keys, _SOLE_TRADER_PAIRS):
        return "person"
    if not (_given_tokens(name) or namesafe.looks_personal(name)):
        return "company"
    has_form = any(k in _LEGAL_FORMS for k in keys) or _pair(keys, _LEGAL_FORM_PAIRS)
    return "owner" if has_form else "person"


def _bare(text: str) -> str:
    """``text`` with its legal-form words taken off ("Karin Lindqvist Holding AB" -> "Karin Lindqvist Holding",
    "SPOTIFY TECHNOLOGY S.A." -> "SPOTIFY TECHNOLOGY"): what a person could be read from once the form no longer
    excuses it. Nothing else is touched: the characters between the words are the ones the caller gave."""
    keep: list[str] = []
    tokens = list(_FORM_TOKEN.finditer(text))
    keys = [namesafe.fold(t.group(0)).replace(".", "").replace("/", "") for t in tokens]
    drop = {i for i, k in enumerate(keys) if k in _LEGAL_FORMS}
    drop.update(j for i, pair in enumerate(zip(keys, keys[1:])) if pair in _LEGAL_FORM_PAIRS for j in (i, i + 1))
    last = 0
    for i, m in enumerate(tokens):
        keep.append(text[last:m.start()])
        keep.append(" " if i in drop else m.group(0))
        last = m.end()
    keep.append(text[last:])
    return "".join(keep).strip(" ")          # the gaps stay as they were: a wide space inside a word is what the screen reads


def _spaced_only(raw: Any, cleaned: str) -> bool:
    """Does ``cleaned`` differ from ``raw`` only by runs of ordinary spaces and spaces at its ends? Then nothing the reader
    saw was lost in cleaning ("Spotify  AB "); a tab, a newline, a no-break space or any deleted character is."""
    return isinstance(raw, str) and re.sub(" {2,}", " ", raw).strip(" ") == cleaned


def _withheld(text: str, allow: frozenset[str], known: set[str] | frozenset[str]) -> bool:
    """Would the shared second screen keep ``text`` from leaving? It does when any reading of it names a person or
    carries a contact detail, and when — the legal forms off — any reading of what is left names a person:
    ``namesafe`` reads "<Given> <Surname> AB" as a firm (a legal form beside a name excuses it). Here that excuse is
    the owner-named company the caller must vouch for, and a spelled-out, spaced, abbreviated or right-to-left name
    ("A n d e r s K a r l s s o n AB", "A. Karlsson AB") would otherwise slip past the given-name rule, which reads
    words as written."""
    return not screen_text(text, allow, known) or name_shaped(_bare(text), allow, known)


def _vetted(name: Any, allow: frozenset[str], known: set[str] | frozenset[str]) -> str:
    """:func:`_clean_name`, then the shared second screen (``extras_types.screen_text``): the name cleaned, or ``""`` when
    any reading of it is withheld (:func:`_withheld`). The screen reads the name as it CAME as well as cleaned (cleaning
    deletes a zero-width space, which a reader saw as the gap between two words, and so joins them; and it reads a
    right-to-left override as the reversed text it shows), and returns cleaned text, never the original; that text is
    cleaned once more, so every rule of this module reads the text that would leave and nothing it has not seen.
    Idempotent."""
    text = _clean_name(name)
    if not text:
        return ""
    if name != text and _withheld(name, allow, known):
        return ""
    text = _clean_name(screen_text(text, allow, known))
    return "" if not text or _withheld(text, allow, known) else text


def safe_name(name: str, allow: frozenset[str] = frozenset(), known: set[str] | frozenset[str] = frozenset()) -> str:
    """``namesafe.safe_text`` for a registered entity's name, and then the shared second screen
    (``extras_types.screen_text``: a hyphen, an underscore, a camel-case boundary, spaced-out letters, an invisible
    character, an escaped, spaced or spelled-out address, a phone number or a profile link). A dotted legal form is read
    as one word ("SPOTIFY TECHNOLOGY S.A." is tested as "… SA" when the dotted spelling is withheld). Returns the
    cleaned name, or ``""``. It is NOT the owner-name rule: a company named after its owner still passes here
    ("Karin Lindqvist Holding AB"); :func:`lead_name` and :func:`parent_name` add that. Public so a second net
    (publicview) can apply the same test."""
    if not name:
        return ""
    if not namesafe.safe_text(name, allow, known):
        undotted = _DOTTED.sub(lambda m: m.group(1).replace(".", ""), name)
        if undotted == name or not namesafe.safe_text(undotted, allow, known):
            return ""
    return screen_text(name, allow, known)        # the second screen: the cleaned name, "" on a person or a contact detail


def lead_name(name: str, allow: frozenset[str] = frozenset(), known: set[str] | frozenset[str] = frozenset(), *,
              own: frozenset[str] | None = None) -> str:
    """The lead's OWN registered name as it may leave: never a person's; a given name in it only when ``own``
    (``namesafe.allow_set`` of the lead's own name; ``allow`` when not given) vouches for it; the shared second screen
    reads it as it came and cleaned, and again with its legal forms off (:func:`_withheld`); then :func:`safe_name`.
    Returns the cleaned name, never the original. Public for the publicview second net."""
    vouch = allow if own is None else own
    text = _vetted(name, allow | vouch, known)
    if not text or _reads_as(text) == "person":
        return ""
    if _given_tokens(text) - vouch:
        return ""
    return safe_name(text, allow | vouch, known)


def _holding_unvouched(text: str, allow: frozenset[str]) -> bool:
    holding, stems = False, set()
    for word in namesafe.allow_set(text):
        if any(mark in word for mark in "-'’‐"):
            continue                                   # its parts are in the set too
        if word in _HOLDING:
            holding = True
            continue
        suffix = next((h for h in _HOLDING if word.endswith(h) and len(word) - len(h) >= 2), "")
        if suffix:                                     # "lindqvistholding": a compound
            holding = True
            stems.add(word[:-len(suffix)])
        elif len(word) >= 2 and word not in _LEGAL_FORMS and word not in _FILLER:
            stems.add(word)
    return holding and not stems <= allow


def parent_name(name: str, allow: frozenset[str] = frozenset(), known: set[str] | frozenset[str] = frozenset()) -> str:
    """A PARENT's registered name as it may leave — a stricter test than the lead's, because nobody on the lead
    vouches for its owner: no given name at all (in any position), no person's name; a holding company's name
    ("Spotify Holding AB", "Lindqvist Holding AB") only when ``allow`` — ``namesafe.allow_set`` of the LEAD's
    own name, never the seller's or a competitor's — holds its other words; the shared second screen as in
    :func:`lead_name`; then :func:`safe_name`."""
    text = _vetted(name, allow, known)
    if not text or _reads_as(text) != "company":
        return ""
    if _holding_unvouched(text, allow):
        return ""
    return safe_name(text, allow, known)


def _reason_name(name: str, allow: frozenset[str], known: set[str] | frozenset[str]) -> str:
    """A name as a reason in Phiuto's own voice may carry it: a company's name — short, no sentence in it
    (an instruction is written in lower-case words), no person's name — or "" for the fallback wording."""
    text = _vetted(name, allow, known)
    if not text or len(text) > 80:
        return ""
    words = text.split()
    if len(words) > MAX_REASON_NAME_WORDS or any(c in text for c in ':;!?"`{}[]'):
        return ""
    if sum(1 for w in words if len(w) >= 3 and w.isalpha() and w == w.lower()) >= 3:
        return ""
    return safe_name(text, allow, known)


def _distinct(name: str) -> set[str]:
    return {w for w in namesafe.allow_set(name) if len(w) >= 2 and w not in _LEGAL_FORMS and w not in _GENERIC}


def _names_match(own: str, legal: str) -> bool:
    """Does a registered name belong to the company that printed its number? Their distinctive words agree,
    one side's all within the other's ("Spotify" / "Spotify AB"; never "Evil Widgets AB" / "Spotify AB")."""
    mine, theirs = _distinct(own), _distinct(legal)
    return bool(mine) and bool(theirs) and (mine <= theirs or theirs <= mine)


# ── the store: reduced answers, a week ───────────────────────────────────────


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _cache_get(store: PayloadStore | None, key: str) -> Any:
    if store is None:
        return _MISS
    try:
        row = store.get_payload(key)
        if not row:
            return _MISS
        fetched = datetime.fromisoformat(str(row["fetched_at"]))
        if fetched.tzinfo is None:
            fetched = fetched.replace(tzinfo=timezone.utc)
        body = row["body"]
        now = _now()
        if (now - fetched >= timedelta(days=CACHE_DAYS) or fetched - now > _CACHE_SKEW or not isinstance(body, str)
                or len(body) > _MAX_CACHE_BYTES):
            return _MISS
        data = json.loads(body)
        return data if isinstance(data, dict) else _MISS
    except Exception as exc:          # a corrupt or unreachable cache is a miss, never a failure
        log.info("gleif cache read skipped: %s", type(exc).__name__)
        return _MISS


def _cache_put(store: PayloadStore | None, key: str, value: dict[str, Any]) -> None:
    if store is None:
        return
    try:
        store.put_payload(key, key, 200, "application/json", json.dumps(value, ensure_ascii=False))
    except Exception as exc:
        log.info("gleif cache write skipped: %s", type(exc).__name__)


_RECORD_FIELDS = ("lei", "legal_name", "country", "registered_as", "status", "entity_status", "category",
                  "ultimate_link", "direct_link")


def _record_from_value(value: Any) -> tuple[bool, LeiRecord | None]:
    """(usable, record) from a cached or shared ``{"record": …}``; an entry that does not validate is not
    usable. A record that reads as a person's (by the rules of today) is a usable "no record"."""
    rec_value = value.get("record", _MISS) if isinstance(value, dict) else _MISS
    if rec_value is None:
        return True, None
    if not isinstance(rec_value, dict) or not all(isinstance(rec_value.get(k), str) for k in _RECORD_FIELDS):
        return False, None
    rec = LeiRecord(**{k: rec_value[k] for k in _RECORD_FIELDS})
    ok = (valid_lei(rec.lei) and rec.category in _ACCEPTED_CATEGORIES and rec.status in _USABLE_REGISTRATION
          and re.fullmatch(r"[A-Z]{2}|", rec.country) is not None and rec.legal_name == _clean_name(rec.legal_name)
          and rec.registered_as == _clean_regno(rec.registered_as)
          and rec.ultimate_link in ("reported", "exception", "") and rec.direct_link in ("reported", "exception", ""))
    if not ok:
        return False, None
    if _reads_as(rec.legal_name) == "person" or _person_number(rec.country, rec.registered_as):
        return True, None
    return True, rec


def _record_usable(value: Any) -> bool:
    return _record_from_value(value)[0]


def _stored_by_lei(rec: LeiRecord) -> dict[str, Any]:
    """A record fetched by its LEI (a parent's, a declared one) as the week's cache keeps it: its name only when
    it reads as a company's, its register number only when it is a checked company number."""
    name = rec.legal_name if _reads_as(rec.legal_name) == "company" else ""
    number = rec.registered_as if company_number(rec.country, rec.registered_as) else ""
    return asdict(replace(rec, legal_name=name, registered_as=number))


# ── requests ─────────────────────────────────────────────────────────────────


def _row(trail: Trail, kind: Literal["query", "hit", "fetch"], url: str, *, outcome: str = "", title: str = "",
         query: str = "", meta: dict[str, Any] | None = None) -> None:
    trail.sources.append(SourceRow(kind=kind, lane=LANE, engine=ENGINE, url=_public_url(url), title=title, query=query,
                                   outcome=outcome, meta=dict(meta or {})))


def _depth_ok(value: Any) -> bool:
    """Depth and node caps on a parsed answer; a container's size is counted before it is walked."""
    stack: list[tuple[Any, int]] = [(value, 1)]
    nodes = 1
    while stack:
        item, depth = stack.pop()
        if depth > MAX_JSON_DEPTH:
            return False
        if isinstance(item, (dict, list)):
            nodes += len(item)
            if nodes > MAX_JSON_NODES:
                return False
            stack.extend((v, depth + 1) for v in (item.values() if isinstance(item, dict) else item))
    return True


async def _get(api: ApiClient, trail: Trail, path: str, params: dict[str, Any] | None = None, *,
               query: str = "", shown: str = "") -> tuple[Any, str, str]:
    """(body, outcome, url shown in provenance). A failure writes its own provenance row — so does a request
    cut off by its caller once it was sent; a success leaves the row to the caller, which knows what it found."""
    url = f"{_API}{path}"
    shown = shown or (f"{url}?{urlencode(params)}" if params else url)
    if not await trail.acquire():
        return None, "skipped", shown
    limit = trail.timeout()
    # sent with less than a full timeout left, a request that times out was cut by the caller's budget: that says
    # nothing about GLEIF, so it never counts toward the outage pause that every run in the process shares
    shortened = limit < REQUEST_TIMEOUT_S
    try:
        async with asyncio.timeout(limit):
            data = await api.get_json(url, params, headers=_ACCEPT, timeout_s=limit)
    except ApiUnavailable as exc:
        outcome = {404: "not_found", 429: "rate_limited"}.get(exc.status, "unavailable")
        if exc.status == 429:          # be polite: nothing more from GLEIF for this company, this run, or a minute
            trail.rate_limited = True
            if trail.run is not None:
                trail.run.paused = True
            _UPSTREAM.rate_limited()
        elif exc.status in (0, 403) or exc.status >= 500:
            if not (shortened and exc.status == 0):
                _UPSTREAM.failed()
        else:
            _UPSTREAM.answered()
        log.info("gleif %s: %s", outcome, type(exc).__name__)
        _row(trail, "query", shown, outcome=outcome, query=query, meta={"status": exc.status})
        return None, outcome, shown
    except TimeoutError as exc:        # the whole request, a slow drip included
        if not shortened:
            _UPSTREAM.failed()
        log.info("gleif unavailable: %s", type(exc).__name__)
        _row(trail, "query", shown, outcome="unavailable", query=query, meta={"status": 0})
        return None, "unavailable", shown
    except RecursionError as exc:      # nesting past the JSON parser's limit escapes the client's ValueError net
        _UPSTREAM.answered()
        log.info("gleif malformed: %s", type(exc).__name__)
        _row(trail, "query", shown, outcome="malformed", query=query, meta={"status": 200})
        return None, "malformed", shown
    except BaseException:              # cut off by the caller after it was sent: the row still says so
        _row(trail, "query", shown, outcome="cancelled", query=query, meta={"status": 0})
        raise
    _UPSTREAM.answered()
    if not _depth_ok(data):
        _row(trail, "query", shown, outcome="malformed", query=query, meta={"status": 200})
        return None, "malformed", shown
    return data, "ok", shown


async def _load(trail: Trail, store: PayloadStore | None, key: str, usable: Callable[[Any], bool],
                fetch: Callable[[], Awaitable[Any]]) -> tuple[Any, str]:
    """(value, how) — the reduced answer for ``key`` from the week's cache, from another company that is fetching
    it right now ("shared"), or fetched here ("fetched"); ``_MISS`` when there is none. The cache check and the
    in-flight entry are made with no await between them, so two companies never both miss and both ask."""
    cached = _cache_get(store, key)
    if cached is not _MISS and usable(cached):
        return cached, "cache"
    flights = _UPSTREAM.inflight
    while key in flights:
        flight = flights[key]
        if not await trail.wait(flight.done):
            trail.capped = True
            return _MISS, "none"
        if flight.value is not _MISS:
            return flight.value, "shared"
        if flight.sent:                # GLEIF was asked just now and did not answer: it is not asked again for it
            return _MISS, "none"
    flight = _Flight()
    flights[key] = flight
    before = trail.requests
    try:
        flight.value = await fetch()
        return flight.value, "fetched"
    finally:
        flight.sent = trail.requests > before
        flight.done.set()
        if flights.get(key) is flight:
            del flights[key]


def _link(block: Any) -> Link:
    links = block.get("links") if isinstance(block, dict) else None
    if not isinstance(links, dict):
        return ""
    if "relationship-record" in links:
        return "reported"
    if "reporting-exception" in links:
        return "exception"
    return ""


def _parse_record(item: Any) -> LeiRecord | None:
    """A record this module may use, or None; a record in an unexpected SHAPE raises (the caller's
    ``expected_shape`` makes that "malformed"). A person — by category, by a personal identity number, or by
    a name that reads as one — is None. The name is cleaned here and judged again on the way out."""
    if item["type"] != "lei-records":
        return None
    attrs = item["attributes"]
    ent = attrs["entity"]
    reg = attrs.get("registration") or {}
    lei = str(attrs.get("lei") or "")
    if not valid_lei(lei) or str(item.get("id") or lei) != lei:
        return None
    if ent.get("category") not in _ACCEPTED_CATEGORIES or ent.get("status") != "ACTIVE":
        return None
    status = reg.get("status")
    if status not in _USABLE_REGISTRATION:
        return None
    country = str((ent.get("legalAddress") or {}).get("country") or "").upper()
    country = country if re.fullmatch(r"[A-Z]{2}", country) else ""
    raw_number = ent.get("registeredAs")
    if _person_number(country, raw_number):
        return None
    raw_name = ent["legalName"]["name"]
    name = _clean_name(raw_name)
    if name and not _spaced_only(raw_name, name) and _withheld(raw_name, frozenset(), frozenset()):
        # cleaning deletes what a reader sees the name THROUGH: a zero-width space (the gap between two words), a
        # right-to-left override (the text is read reversed), a tab inside a URL scheme. So the name is screened as it
        # CAME, here, where it still is one: nobody vouches for a name at this point, and the rare record whose name needs
        # cleaning at all is a record whose name is shown to no one (it still groups, by its LEI)
        name = ""
    if _reads_as(name) == "person":
        return None
    rels = item.get("relationships") or {}
    return LeiRecord(lei=lei, legal_name=name, country=country, registered_as=_clean_regno(raw_number),
                     status=str(status), entity_status="ACTIVE", category=str(ent["category"]),
                     ultimate_link=_link(rels.get("ultimate-parent")), direct_link=_link(rels.get("direct-parent")))


def _choose(records: list[LeiRecord]) -> LeiRecord | None:
    """One company, or nothing: two different LEIs on one register number are ambiguous unless exactly one
    is a current GENERAL registration."""
    if len(records) <= 1:
        return records[0] if records else None
    for keep in (lambda r: r.status == "ISSUED", lambda r: r.category == "GENERAL"):
        narrowed = [r for r in records if keep(r)]
        if len(narrowed) == 1:
            return narrowed[0]
        records = narrowed or records
    return None


async def _lookup(api: ApiClient, trail: Trail, store: PayloadStore | None, country: str, number: str,
                  accept: Callable[[LeiRecord], bool] | None) -> tuple[LeiRecord | None, str]:
    """The reduced record joined on (number, country) — the lead's own registered name kept, as a register
    keeps it — and how it was found. ``accept`` (a site number's name check) runs on every answer, cached too."""
    key = f"gleif://lei?country={country}&regno={number}"

    async def fetch() -> Any:
        params = {"filter[entity.registeredAs]": ",".join(query_formats(country, number)),
                  "filter[entity.legalAddress.country]": country, "page[size]": PAGE_SIZE}
        data, outcome, shown = await _get(api, trail, "/lei-records", params, query=number)
        if outcome != "ok":
            return _MISS
        try:
            with expected_shape("GLEIF"):
                items = data["data"]
                if not isinstance(items, list):
                    raise TypeError("data is not a list")
                total = ((data.get("meta") or {}).get("pagination") or {}).get("total", len(items))
                total = total if isinstance(total, int) and not isinstance(total, bool) else len(items)
                found: dict[str, LeiRecord] = {}
                for item in items[:PAGE_SIZE]:
                    rec = _parse_record(item)
                    if rec is not None and rec.country == country and _same_number(country, rec.registered_as, number):
                        found.setdefault(rec.lei, rec)
        except ApiUnavailable as exc:
            log.info("gleif malformed: %s", type(exc).__name__)
            _row(trail, "query", shown, outcome="malformed", query=number, meta={"status": 200})
            return _MISS
        oversized = len(items) > PAGE_SIZE           # the server ignored page[size]: what it did not show is unknown
        total = max(total, len(items))
        chosen = _choose(list(found.values())) if not oversized and total <= len(items) else None
        if not items:
            result = "empty"
        elif chosen is not None:
            result = "ok" if accept is None or accept(chosen) else "name_mismatch"
        elif oversized or len(found) > 1 or total > len(items):
            result = "ambiguous"
        else:
            result = "no_match"
        _row(trail, "query", shown, outcome=result, query=number,
             meta={"status": 200, "results": len(items), "matched": len(found)})
        value = {"record": asdict(chosen) if chosen else None}
        if not oversized:
            _cache_put(store, key, value)
        return value

    value, how = await _load(trail, store, key, _record_usable, fetch)
    if value is _MISS:
        return None, how
    rec = _record_from_value(value)[1]
    if rec is None or (accept is not None and not accept(rec)):
        return None, how
    return rec, how


def _publish_lead(trail: Trail, rec: LeiRecord | None, how: str, allow: frozenset[str],
                  known: set[str] | frozenset[str], own: frozenset[str] | None) -> LeiRecord | None:
    if rec is None:
        return None
    public = replace(rec, legal_name=lead_name(rec.legal_name, allow, known, own=own))
    if public.legal_name:              # a record whose name is withheld is never linked: it names them one click away
        _row(trail, "hit", public.record_url, title=public.legal_name,
             meta={"lei": public.lei, "cached": how != "fetched"})
    return public


async def lei_for(api: ApiClient, country: str, regno: str, *, trail: Trail | None = None,
                  store: PayloadStore | None = None, allow: frozenset[str] = frozenset(),
                  known: set[str] | frozenset[str] = frozenset(), number_source: NumberSource = "register",
                  own_name: str = "") -> LeiRecord | None:
    """The company's LEI record, joined EXACTLY on its register number and legal-address country, or None
    (no LEI, not a company number, a person, ambiguous, unavailable — all "unknown"). One request, or none.

    ``number_source``: "register" — a register adapter that refuses sole traders supplied the number (the only
    source a NO/FI/DK/FR number is sent from); "site" — printed on the company's own site: Swedish only, and
    the record's name must match ``own_name``; "document" — a seller's own list: SE/GB only. ``own_name`` (the
    lead's display name) is also what vouches for a given name in its registered name; without it, ``allow``."""
    trail = trail if trail is not None else Trail()
    country = (country or "").strip().upper()
    number = _askable(country, regno, number_source)
    own = namesafe.allow_set(own_name) if own_name else None
    if not number or (number_source == "site" and not own):
        return None
    accept = (lambda rec: _names_match(own_name, rec.legal_name)) if number_source == "site" else None
    rec, how = await _lookup(api, trail, store, country, number, accept)
    return _publish_lead(trail, rec, how, allow, known, own)


async def _record_by_lei(api: ApiClient, trail: Trail, store: PayloadStore | None, lei: str, *, named: bool,
                         show: Callable[[LeiRecord], bool]) -> tuple[LeiRecord | None, str]:
    """The reduced record of ``lei`` (see :func:`_stored_by_lei`) and how it was found. ``named``: a relationship
    named this LEI, so a 404 contradicts it — a blip, never remembered. Its provenance row links the record only
    when ``show`` says its name may be shown; otherwise the row points at the collection."""
    key = f"gleif://record?lei={lei}"

    async def fetch() -> Any:
        data, outcome, _ = await _get(api, trail, f"/lei-records/{lei}", shown=_RECORDS_URL)
        if outcome == "not_found":
            if named:
                return _MISS
            value: dict[str, Any] = {"record": None}
            _cache_put(store, key, value)
            return value
        if outcome != "ok":
            return _MISS
        try:
            with expected_shape("GLEIF"):
                rec = _parse_record(data["data"])
        except ApiUnavailable as exc:
            log.info("gleif malformed: %s", type(exc).__name__)
            _row(trail, "query", _RECORDS_URL, outcome="malformed", meta={"status": 200})
            return _MISS
        if rec is not None and rec.lei != lei:
            rec = None
        visible = rec is not None and show(rec)
        _row(trail, "query", rec.record_url if visible and rec else _RECORDS_URL, outcome="ok" if rec else "unusable",
             meta={"status": 200, "lei": lei} if visible else {"status": 200})
        value = {"record": _stored_by_lei(rec) if rec else None}
        _cache_put(store, key, value)
        return value

    value, how = await _load(trail, store, key, _record_usable, fetch)
    if value is _MISS:
        return None, how
    return _record_from_value(value)[1], how


def _publish_parent(trail: Trail, rec: LeiRecord, how: str, allow: frozenset[str],
                    known: set[str] | frozenset[str]) -> LeiRecord:
    public = replace(rec, legal_name=parent_name(rec.legal_name, allow, known), registered_as="")
    if public.legal_name:
        _row(trail, "hit", public.record_url, title=public.legal_name,
             meta={"lei": public.lei, "cached": how != "fetched"})
    return public


async def lei_record(api: ApiClient, lei: str, *, trail: Trail | None = None, store: PayloadStore | None = None,
                     allow: frozenset[str] = frozenset(),
                     known: set[str] | frozenset[str] = frozenset()) -> LeiRecord | None:
    """One LEI record by its LEI, judged as a parent's (:func:`parent_name`; ``allow`` = the lead's own name's
    words), register number never returned. For a leiCode a company declares on its own site use
    :func:`declared_lei`, which checks that the record is that company's."""
    trail = trail if trail is not None else Trail()
    if not valid_lei(lei):
        return None
    rec, how = await _record_by_lei(api, trail, store, lei, named=False,
                                    show=lambda r: bool(parent_name(r.legal_name, allow, known)))
    return None if rec is None else _publish_parent(trail, rec, how, allow, known)


async def declared_lei(api: ApiClient, lei: str, country: str, orgnr: str, *, name: str,
                       trail: Trail | None = None, store: PayloadStore | None = None,
                       allow: frozenset[str] = frozenset(),
                       known: set[str] | frozenset[str] = frozenset()) -> LeiRecord | None:
    """A leiCode a company declares on its own site (SELF-DECLARED), trusted only when GLEIF's record holds the
    company's own checked register number, in its ISO ``country``, under a name that matches ``name`` and reads
    as a company's. Nothing is asked when either side cannot be checked — no number, a number that fails its
    check, a country that is not an ISO code of a supported country: a vacuous comparison never trusts a claim."""
    trail = trail if trail is not None else Trail()
    country = (country or "").strip().upper()
    number = company_number(country, orgnr)
    if not number or not valid_lei(lei) or not _distinct(name or ""):
        return None
    own = namesafe.allow_set(name)

    def fits(rec: LeiRecord) -> bool:
        return (rec.country == country and _same_number(country, rec.registered_as, number)
                and _reads_as(rec.legal_name) == "company" and _names_match(name, rec.legal_name))

    rec, how = await _record_by_lei(api, trail, store, lei, named=False,
                                    show=lambda r: fits(r) and bool(lead_name(r.legal_name, allow, known, own=own)))
    if rec is None or not fits(rec):
        return None
    return _publish_lead(trail, rec, how, allow, known, own)


def _parse_relationship(data: Any, lei: str, which: Which) -> tuple[str, str]:
    """(parent LEI, corroboration level) of a PUBLISHED, ACTIVE, current relationship about ``lei``;
    ("", "") for anything else — a reported relationship we cannot stand behind is unknown."""
    d = data["data"]
    attrs = d["attributes"]
    rel = attrs["relationship"]
    start, end = rel["startNode"], rel["endNode"]
    reg = attrs["registration"]
    extension = attrs.get("extension") or {}
    if (d["type"] != "relationship-records" or start["type"] != "LEI" or start["id"] != lei
            or end["type"] != "LEI" or not valid_lei(end["id"]) or end["id"] == lei
            or rel["type"] != _REL_TYPE[which] or rel["status"] != "ACTIVE" or reg["status"] != "PUBLISHED"
            or attrs.get("validTo") is not None or extension.get("deletedAt") is not None):
        return "", ""
    level = reg.get("corroborationLevel")
    return end["id"], level if level in _CORROBORATION else ""


async def _relationship(api: ApiClient, which: Which, lei: str, *, trail: Trail, store: PayloadStore | None,
                        reported: bool) -> tuple[str, str]:
    """``reported``: the subject's own record links a relationship record, so a 404 contradicts it."""
    key = f"gleif://rel?kind={which}&lei={lei}"

    def usable(value: Any) -> bool:
        parent, level = value.get("parent_lei", ""), value.get("corroboration", "")
        return (isinstance(parent, str) and (parent == "" or (valid_lei(parent) and parent != lei))
                and isinstance(level, str))

    async def fetch() -> Any:
        data, outcome, shown = await _get(api, trail, f"/lei-records/{lei}/{which}-parent-relationship")
        if outcome == "not_found":
            if reported:
                return _MISS
            value = {"parent_lei": "", "corroboration": ""}       # no relationship record: unknown, a week's quiet
            _cache_put(store, key, value)
            return value
        if outcome != "ok":
            return _MISS
        try:
            with expected_shape("GLEIF"):
                parent, level = _parse_relationship(data, lei, which)
        except ApiUnavailable as exc:
            log.info("gleif malformed: %s", type(exc).__name__)
            _row(trail, "query", shown, outcome="malformed", meta={"status": 200})
            return _MISS
        # no parent LEI in the row: when the parent's name is withheld, its LEI is one click from that name
        _row(trail, "query", shown, outcome="ok" if parent else "unusable",
             meta={"status": 200, "relationship": which, "found": bool(parent)})
        value = {"parent_lei": parent, "corroboration": level}
        _cache_put(store, key, value)
        return value

    value, _ = await _load(trail, store, key, usable, fetch)
    if value is _MISS:
        return "", ""
    level = value["corroboration"]
    return value["parent_lei"], level if level in _CORROBORATION else ""


async def _parent(api: ApiClient, which: Which, subject: LeiRecord | str, *, trail: Trail,
                  store: PayloadStore | None, allow: frozenset[str],
                  known: set[str] | frozenset[str]) -> tuple[LeiRecord, str] | None:
    link: Link = ""
    if isinstance(subject, LeiRecord):
        lei = subject.lei
        link = subject.ultimate_link if which == "ultimate" else subject.direct_link
        if link == "exception":
            return None               # a reporting exception: the parent is UNKNOWN, and asking costs a request
    else:
        lei = subject if isinstance(subject, str) else ""
    if not valid_lei(lei):
        return None
    parent_lei, level = await _relationship(api, which, lei, trail=trail, store=store, reported=link == "reported")
    if not parent_lei:
        return None
    rec, how = await _record_by_lei(api, trail, store, parent_lei, named=True,
                                    show=lambda r: bool(parent_name(r.legal_name, allow, known)))
    if rec is None:
        return None
    return _publish_parent(trail, rec, how, allow, known), level


async def ultimate_parent(api: ApiClient, lei: LeiRecord | str, *, trail: Trail | None = None,
                          store: PayloadStore | None = None, allow: frozenset[str] = frozenset(),
                          known: set[str] | frozenset[str] = frozenset()) -> LeiRecord | None:
    """The reported ULTIMATE parent's LEI record, or None = unknown (a reporting exception, no relationship
    record, one not PUBLISHED/ACTIVE/current, a self-parent, a parent that is a fund or a person). Pass the
    :class:`LeiRecord` from :func:`lei_for` to skip the request when GLEIF already says "exception". ``allow``:
    the lead's OWN name's words (see :func:`parent_name`)."""
    found = await _parent(api, "ultimate", lei, trail=trail if trail is not None else Trail(), store=store,
                          allow=allow, known=known)
    return found[0] if found else None


async def direct_parent(api: ApiClient, lei: LeiRecord | str, *, trail: Trail | None = None,
                        store: PayloadStore | None = None, allow: frozenset[str] = frozenset(),
                        known: set[str] | frozenset[str] = frozenset()) -> LeiRecord | None:
    """The reported DIRECT parent, on the same terms as :func:`ultimate_parent`."""
    found = await _parent(api, "direct", lei, trail=trail if trail is not None else Trail(), store=store,
                          allow=allow, known=known)
    return found[0] if found else None


async def group_for(api: ApiClient, company_id: str, country: str, regno: str, *, run: GleifRun | None = None,
                    store: PayloadStore | None = None, allow: frozenset[str] = frozenset(),
                    known: set[str] | frozenset[str] = frozenset(), want_direct: bool = False,
                    number_source: NumberSource = "register", own_name: str = "",
                    time_budget_s: float | None = None, result: GroupResult | None = None) -> GroupResult:
    """One company's group, within :data:`MAX_REQUESTS_PER_COMPANY` and the run's :class:`GleifRun`: the LEI
    record, then — when the record's name may be shown — the ultimate parent; the direct parent only when asked
    for AND the cap still has room (a warm cache). ``number_source`` and ``own_name``: see :func:`lei_for`; a
    parent's name is vouched for by ``own_name`` alone, never by ``allow``. ``time_budget_s`` ends the asking
    on time: no request starts unless :data:`MIN_WINDOW_S` (plus its wait for GLEIF's next free second) still
    fits in it, so a budget under that sends nothing, 0 is no time and None is no limit, and a request the
    budget then cuts short is never counted as a GLEIF failure;
    ``result`` is filled as the study goes, so a caller that cuts it off keeps every row of what was sent.
    Never raises — except the run's own budget stop."""
    result = result if result is not None else GroupResult(company_id=str(company_id or ""))
    result.company_id = str(company_id or "")
    result.number_source = number_source if number_source in ("register", "site", "document") else "document"
    trail = Trail(run=run, deadline=_clock() + time_budget_s if time_budget_s is not None else None)
    try:
        record = await lei_for(api, country, regno, trail=trail, store=store, allow=allow, known=known,
                               number_source=result.number_source, own_name=own_name)   # type: ignore[arg-type]
        result.record = record
        if record is not None and record.legal_name:
            parent_allow = namesafe.allow_set(own_name) if own_name else frozenset()
            found = await _parent(api, "ultimate", record, trail=trail, store=store, allow=parent_allow, known=known)
            if found is not None:
                result.parent, result.corroboration = found
                result.parent_basis = "reported"
            if want_direct:
                direct = await _parent(api, "direct", record, trail=trail, store=store, allow=parent_allow,
                                       known=known)
                result.direct = direct[0] if direct else None
    except BudgetExceeded:
        raise
    except Exception as exc:          # a free source failing must never cost the lead
        log.info("gleif group lookup skipped: %s", type(exc).__name__)
    finally:
        result.sources = list(trail.sources)
        result.requests = trail.requests
        result.capped = result.capped or trail.capped
    return result


async def group_for_company(api: ApiClient, company: Any, *, company_id: str = "", run: GleifRun | None = None,
                            store: PayloadStore | None = None, allow: frozenset[str] = frozenset(),
                            known: set[str] | frozenset[str] = frozenset(), want_direct: bool = False,
                            time_budget_s: float | None = None, result: GroupResult | None = None) -> GroupResult:
    """:func:`group_for` for a ``models.Company``: its register row's number in its ISO ``register_country`` when
    an open register supplied it (``register_name`` set), else the number printed on its own site — Swedish
    only, name-checked, labelled self-declared. ``Company.country`` (a display name, "Sweden") is never read.
    ``company_id`` labels the result (the engine's ``Lead.id``, which :func:`collapse_groups` joins on); it
    defaults to ``company.id``."""
    name = str(getattr(company, "name", "") or "")
    orgnr = str(getattr(company, "orgnr", "") or "")
    register_country = str(getattr(company, "register_country", "") or "").strip().upper()
    from_register = bool(getattr(company, "register_name", "")) and re.fullmatch(r"[A-Z]{2}", register_country)
    return await group_for(api, str(company_id or getattr(company, "id", "") or ""),
                           register_country if from_register else "SE", orgnr, run=run, store=store, allow=allow, known=known, want_direct=want_direct,
                           number_source="register" if from_register else "site", own_name=name,
                           time_budget_s=time_budget_s, result=result)


async def customer_keys_for(api: ApiClient, customers: Iterable[Any], *, run: GleifRun | None = None,
                            store: PayloadStore | None = None, limit: int = MAX_CUSTOMER_LOOKUPS,
                            known: set[str] | frozenset[str] = frozenset(),
                            time_budget_s: float | None = None,
                            total_budget_s: float | None = CUSTOMER_TOTAL_BUDGET_S,
                            result: CustomerKeys | None = None) -> tuple[dict[str, str], list[SourceRow]]:
    """The group keys of the seller's customers — ``(name, country, number)`` rows of an uploaded customers
    document — for :func:`collapse_groups`, and every provenance row. Swedish numbers only (a document's number
    elsewhere may be a sole trader's), each number asked once, at most ``limit`` numbers. A customer the
    document does not name is named by its registered name.

    Time. The customers are asked one after another and every request waits for GLEIF's next free second
    (:data:`MIN_INTERVAL_S`, across the whole process): a COLD customer is three requests, about 3 s, and ten of
    them about 30 s before GLEIF's own latency; a customer answered from the week's cache costs none.
    ``total_budget_s`` (default :data:`CUSTOMER_TOTAL_BUDGET_S`, 45 s; ``None`` = no limit, 0 = no time) is the
    WHOLE study's deadline: no customer starts unless :data:`MIN_WINDOW_S` still fits in what is left, and each
    customer's own budget is what is left (or ``time_budget_s``, an optional per-customer cap, if smaller), so
    the study ends by itself, on time, with what it found. A caller that wraps it in its own deadline must give it
    at least that long, or lose the customers it did not reach: it passes a shorter ``total_budget_s`` (some 15 s
    under its own deadline) and ``result``.

    ``result`` (a :class:`CustomerKeys`) is filled as the study goes — the keys found, the rows and the requests
    charged, per customer, even for one cut short mid-request — so a caller that CANCELS the study keeps all of
    it. The return value repeats the same two lists for a caller that lets it finish. Never raises — except the
    run's budget stop."""
    out = result if result is not None else CustomerKeys()
    asked: set[str] = set()
    started = _clock()
    try:
        for item in customers or ():
            if len(asked) >= limit:
                break
            if not (isinstance(item, (tuple, list)) and len(item) == 3 and all(isinstance(x, str) for x in item)):
                continue
            name, country, number = item
            if country.strip().upper() != "SE":
                continue
            checked = company_number("SE", number)
            if not checked or checked in asked:
                continue
            budget = time_budget_s
            if total_budget_s is not None:
                left = started + max(0.0, float(total_budget_s)) - _clock()
                if left < min(REQUEST_TIMEOUT_S, MIN_WINDOW_S):       # not even one request would fit
                    out.capped = True
                    break
                budget = left if budget is None else min(budget, left)
            asked.add(checked)
            # the document's own name for the customer vouches for a given name in its registered name
            # ("Erik Olsson Bygg AB"), so the parent is asked for; a name GLEIF alone holds is never vouched for
            res = GroupResult(company_id=f"customer:{checked}")
            try:
                await group_for(api, f"customer:{checked}", "SE", checked, run=run, store=store, known=known,
                                number_source="document", own_name=_clean_name(name), time_budget_s=budget,
                                result=res)
            finally:                        # also when the caller cancels the study: nothing sent goes unrecorded
                out.sources.extend(res.sources)
                out.requests += res.requests
                out.capped = out.capped or res.capped
                if res.sources or res.record is not None:    # a customer the budget left no time for was not asked
                    out.asked += 1
                if res.record is not None:
                    out.resolved += 1
                    out.keys.update(customer_keys(_clean_name(name) or res.record.legal_name, res.record, res.parent))
    except BudgetExceeded:
        raise
    except Exception as exc:
        log.info("gleif customer lookup skipped: %s", type(exc).__name__)
    return dict(out.keys), list(out.sources)


# ── grouping: pure ───────────────────────────────────────────────────────────


def group_key(company: Any, lei: LeiRecord | None, parent: LeiRecord | None) -> str:
    """``lei:<ultimate parent>`` when one is reported, else ``lei:<the company's own LEI>``, else
    ``company:<id>`` — a company GLEIF does not know is a group of its own and never merges."""
    for rec in (parent, lei):
        if rec is not None and valid_lei(getattr(rec, "lei", "")):
            return f"lei:{rec.lei}"
    return f"company:{getattr(company, 'id', company)}"


def customer_keys(name: str, record: LeiRecord | None, parent: LeiRecord | None) -> dict[str, str]:
    """The keys a customer (or the seller itself) is known by — its own LEI and its ultimate parent's — each
    mapped to its name, for :func:`collapse_groups`."""
    return {f"lei:{rec.lei}": name for rec in (record, parent) if rec is not None and valid_lei(rec.lei)}


def _is_lei_key(key: Any) -> bool:
    return isinstance(key, str) and key.startswith("lei:") and valid_lei(key[4:])


def _tokens(entry: GroupEntry) -> list[str]:
    out = [entry.key] if _is_lei_key(entry.key) else []
    if valid_lei(entry.lei) and f"lei:{entry.lei}" not in out:
        out.append(f"lei:{entry.lei}")
    return out


def _relation(entry: GroupEntry, into: GroupEntry) -> Relation:
    if valid_lei(entry.lei) and entry.lei == into.lei:
        return "same_entity"
    if valid_lei(entry.lei) and into.key == f"lei:{entry.lei}":
        return "parent"
    if valid_lei(into.lei) and entry.key == f"lei:{into.lei}":
        return "subsidiary"
    return "sister"


_MERGED_REASON: dict[str, tuple[str, str]] = {
    "sister": ("same corporate group as {}", "same corporate group as another company in this list"),
    "parent": ("parent company of {}, which is kept for this group", "parent company of another company in this list"),
    "subsidiary": ("subsidiary of {}, which is kept for this group", "subsidiary of another company in this list"),
    "same_entity": ("the same company as {}", "the same company as another company in this list"),
}
_EXCLUDED_REASON: dict[str, tuple[str, str]] = {
    "seller": ("same group as your own company {}", "same group as your own company"),
    "customer": ("same group as your customer {}", "same group as one of your customers"),
}


def collapse_groups(companies_with_keys: Sequence[GroupEntry], seller_customer_keys: Mapping[str, str], *,
                    seller_keys: Mapping[str, str] | None = None, allow: frozenset[str] = frozenset(),
                    known: set[str] | frozenset[str] = frozenset(),
                    ) -> tuple[list[GroupEntry], list[dict[str, str]], list[dict[str, str]]]:
    """One lead per corporate group. ``companies_with_keys`` come STRONGEST FIRST (the caller's order, e.g.
    ``deliver.rank``): the first VERIFIED member of each group is kept, the others are merged into it with their
    ``relation`` (sister, parent, subsidiary, same_entity) and a ``duplicate`` reason code. A group that holds
    one of the seller's customers (``seller_customer_keys``, see :func:`customer_keys`) is left out whole —
    "same group as your customer X" — and so is the seller's own group (``seller_keys``). Companies are joined
    when they share an LEI key, their own LEI included, so a parent on the list joins its subsidiaries and a
    cycle in the reported data is one group. Only ``lei:`` keys ever join anything, and a SELF-DECLARED entry
    (``verified=False``: its number came from its own site) never keeps a group a verified entry belongs to,
    never joins two groups, never merges with another self-declared entry and never gets a verified company
    excluded. Every name put in a reason passes the name filter with ``allow``/``known`` and must read as a
    company's name, not a sentence; otherwise the reason says "another company". Returns ``(kept, merged,
    customer_siblings)``, each in input order."""
    customers = {k: v for k, v in (seller_customer_keys or {}).items() if _is_lei_key(k)}
    sellers = {k: v for k, v in (seller_keys or {}).items() if _is_lei_key(k)}
    entries: list[GroupEntry] = []
    seen: set[str] = set()
    for entry in companies_with_keys:
        if entry.company_id not in seen:          # the same company twice is one company
            seen.add(entry.company_id)
            entries.append(entry)
    root = list(range(len(entries)))

    def find(i: int) -> int:
        while root[i] != i:
            root[i] = root[root[i]]
            i = root[i]
        return i

    tokens = [_tokens(e) for e in entries]
    owner: dict[str, int] = {}
    for i, toks in enumerate(tokens):
        if not entries[i].verified:
            continue
        for tok in toks:
            if tok in owner:
                a, b = find(i), find(owner[tok])
                if a != b:
                    root[max(a, b)] = min(a, b)     # the root is always the group's first (strongest) verified member
            else:
                owner[tok] = i
    group_of: list[int] = []
    for i, entry in enumerate(entries):
        if entry.verified:
            group_of.append(find(i))
        else:                                      # joins the strongest verified group it claims, or stands alone
            claimed = [find(owner[tok]) for tok in tokens[i] if tok in owner]
            group_of.append(min(claimed) if claimed else i)
    members: dict[int, list[int]] = {}
    for i, g in enumerate(group_of):
        members.setdefault(g, []).append(i)
    excluded: dict[int, tuple[str, str]] = {}
    for g, group in members.items():
        judged = [i for i in group if entries[i].verified] or group
        group_tokens = [tok for i in judged for tok in tokens[i]]
        hit = next((("seller", sellers[t]) for t in group_tokens if t in sellers), None) or \
            next((("customer", customers[t]) for t in group_tokens if t in customers), None)
        if hit is not None:
            excluded[g] = hit

    kept: list[GroupEntry] = []
    merged: list[dict[str, str]] = []
    siblings: list[dict[str, str]] = []
    for i, entry in enumerate(entries):
        g = group_of[i]
        if g in excluded:
            relation, name = excluded[g]
            shown = _reason_name(name, allow, known)
            template, fallback = _EXCLUDED_REASON[relation]
            siblings.append({"company_id": entry.company_id, "customer": shown, "relation": relation,
                             "reason_code": "excluded_by_seller", "reason": template.format(shown) if shown else fallback})
        elif g == i:
            kept.append(entry)
        else:
            into = entries[g]
            relation = _relation(entry, into)
            shown = _reason_name(into.name, allow, known)
            template, fallback = _MERGED_REASON[relation]
            merged.append({"company_id": entry.company_id, "into_company_id": into.company_id, "relation": relation,
                           "reason_code": "duplicate", "reason": template.format(shown) if shown else fallback})
    return kept, merged, siblings


__all__ = ["BASIS", "BASIS_SITE", "CACHE_DAYS", "COVERAGE", "CUSTOMER_TOTAL_BUDGET_S", "GLEIF_HOSTS", "LICENCE", "MAX_COMPANIES_PER_RUN",
           "MAX_CONSECUTIVE_FAILURES", "MAX_CUSTOMER_LOOKUPS", "MAX_REQUESTS_PER_COMPANY", "MAX_REQUESTS_PER_RUN",
           "MIN_INTERVAL_S", "MIN_WINDOW_S", "OUTAGE_PAUSE_S", "PERSON_SAFE_COUNTRIES", "RATE_LIMIT_PAUSE_S",
           "SUPPORTED_COUNTRIES", "CustomerKeys", "GleifRun", "GroupEntry", "GroupResult", "LeiRecord", "Trail", "collapse_groups", "company_number",
           "customer_keys", "customer_keys_for", "declared_lei", "direct_parent", "group_for", "group_for_company",
           "group_key", "lead_name", "lei_for", "lei_record", "parent_name", "query_formats", "safe_name",
           "ultimate_parent", "valid_lei"]
