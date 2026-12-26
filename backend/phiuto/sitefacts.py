"""``sitefacts`` — what a company's own pages declare about where it sells, in which currency, how it sells, and
who it says it is. Read from pages the gateway ALREADY fetched: this module makes no request of any kind.

A seller's first questions about an account are "do they sell in my markets?" and "will they buy from a sales
rep or a sign-up page?". The home and pricing pages the engine already read answer both for free:

=====================  ==============================================================  ============================
fact                   read from                                                        label
=====================  ==============================================================  ============================
markets (countries)    ``<link rel=alternate hreflang>`` (language versions of the      declared on their site
                       site); ``<html lang>`` / ``og:locale`` regions are only
                       ``page_locales`` (often a CMS default such as ``en-US``)
languages              the same tags, language part                                    declared on their site
currencies             JSON-LD ``priceCurrency``; a currency sign, ``kr`` or one of     read from their prices
                       ``SEK NOK DKK EUR USD GBP CHF ISK`` next to a number
motion                 link and button text: "Start free trial" vs "Book a demo", in    read from their buttons
                       en, sv, no, da, fi, de, fr (``data/sitefacts_rules.json``)
public pricing         prices on their own pricing page, or a JSON-LD ``Offer`` price   read from their prices
identity (``org``)     schema.org ``Organization`` JSON-LD: name, legal name, founded,  **site says** (self-declared)
                       headcount, country, VAT/LEI/DUNS/ISO 6523, company profiles
=====================  ==============================================================  ============================

Everything here is the company's own statement about itself. ``numberOfEmployees`` is marketing and is labelled
``self_declared``; an organisation number the site declares is "site says" and never overrides a register; a
Wikidata id the site declares is an ``unverified_entity`` until the caller checks it names an organisation.

Shapes: the JSON-LD and hreflang forms were checked against live pages on 2026-09-29 (hubspot.com: an
``Organization`` inside ``@graph`` with ``foundingDate``, ``address`` and a mixed ``sameAs`` list; hreflang
alternates on the brand's other country domains ``hubspot.fr`` / ``hubspot.de``; sinch.com: ``sameAs`` with a
``youtube.com/channel/UC…`` id; a pricing page whose prices are rendered client-side, so its HTML shows none;
bokio.se, a Swedish page with ``<html lang="sv">`` and no hreflang, a "Skapa konto" link, kronor prices read as SEK
on ``/priser/`` and JSON-LD ``Offer`` prices whose script type is written ``application/ld&#x2B;json``).
Everything else — the rest of the CTA phrase table, the price patterns, the Nordic forms — is Phiuto's own and
unverified live.

People-free (progress Rulings 15 and 47): JSON-LD ``Person`` nodes (and person-shaped untyped nodes) are dropped
whole, as are ``founder``, ``employee``, ``member``, ``author``, ``contactPoint``, ``review`` and the other
properties that hold people, every ``email`` / ``telephone`` / ``faxNumber``, and every URL that points at a
person's profile or a team page. A page whose own path is a person page (``/team``, ``/people``,
``/medarbetare``, ``/about/leadership`` …) is not read at all. A declared name, legal name or locality that holds
an e-mail address, a phone-shaped number, a URL, hidden characters or a look-alike spelling is withheld whole.
Identifiers that can be a person's own number are refused: a VAT id is kept only for a country whose VAT id is
never a personal ID number (a Swedish one only when it holds an organisationsnummer, not a sole trader's
personnummer; a Czech one only as an IČO, a Spanish one only with a company letter …), and an ISO 6523 id only
under a scheme that numbers legal entities. A ``sameAs`` profile is kept only when its handle is made of the
company's own words (its domain, its declared name, the caller's allow-set) and does not read as a person's name.
Every string from a page that leaves the module passes :func:`namesafe.safe_text`; every URL loses its query
string, loses its path when that path holds an ``@``, a phone-shaped number or a name, falls back to the company's
own domain when a subdomain label reads as a name, and passes :func:`namesafe.safe_url`; :func:`scrub` holds a
stored result to the names the run has seen SINCE. The CTA evidence is Phiuto's own table phrase, never the page's
button text; a language tag's evidence is the validated ISO codes only.

A second screen (final review 2026-09-30, C1 and C2): ``namesafe`` and ``contact`` judge a text as its bytes stand and
return the original, so a hyphen, an underscore, a camel-case boundary, spaced-out or look-alike letters, an invisible
character, a nickname, a surname first or a leet digit hid a name, and a spaced, escaped or spelled-out address, a
phone number in an unusual layout, a profile or a ``javascript:`` / ``data:`` scheme hid a contact detail. Every
declared text (organisation name, legal name, locality), every evidence value and every motion phrase now also passes
``extras_types.screen_text`` (:func:`_screen`, imported on first use because ``extras_types`` reaches ``models`` and
so this module) AFTER the module's own, stricter rules: it reads the text as written, with its first letters raised
(``namesafe`` reads a name only where it is capitalised) and every twin the shared screen reads, and what it returns is
the cleaned text, never the original. A declared name that is a sentence addressed to a model (``untrusted.instructs``)
is withheld as well. No URL leaves holding white space or an escaped control: a space, a tab or a line break anywhere in
it, a ``%20`` / ``%09`` / ``%0a`` / ``%c2%a0`` (also written twice, ``%2520``), or a path that reads as a person's
name or holds a contact detail on the shared screen (``andy-karlsson``, ``4nders-k4rlsson``, ``a-n-d-e-r-s``,
``anders(at)gmail(dot)com``) is shown as the host alone. A tab or line break INSIDE a URL is a gap, not nothing (a
browser drops it and so joins two words a reader would see apart). Residuals, as documented in ``extras_types``: a name
that is on no list with no role word beside it, one written backwards or in ROT13, a name in letters spaced one apart
with no wider gap between the words in a slug, and a person-named company that carries a legal form (``namesafe`` reads
"Anders Karlsson AB" as a company). A declared identifier (VAT, LEI, DUNS, ISO 6523) is checked against its own shape,
not read as text.

Bounded: per-page and per-call caps on characters and on parser events (every tag, end tag, text run, comment and
declaration counts), JSON-LD blocks and bytes, nesting depth, CTAs, alternates, prices, organisation candidates
and pricing links, and a cap on pages per call (module constants below). Anything unexpected is "nothing found":
:func:`extract` never raises. It is CPU-only; call :func:`extract_async` from the event loop so a large page never
stalls it.
"""

from __future__ import annotations

import asyncio
import functools
import json
import logging
import math
import re
import threading
import unicodedata
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache
from html.parser import HTMLParser
from itertools import accumulate
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, NamedTuple
from urllib.parse import unquote, urljoin, urlsplit

from pydantic import BaseModel, Field

# Import-light on purpose: only stdlib, pydantic and a few pure modules at import time, so ``models.py`` can import
# ``SiteFacts`` for a ``Lead`` field without a cycle (extras_types → llm → models).
from . import namesafe, untrusted
from .htmltext import valid_orgnr
from .urls import ascii_host, isolated_site

if TYPE_CHECKING:
    from .extras_types import SourceRow

log = logging.getLogger("phiuto.sitefacts")


def registrable_domain(host_or_url: str) -> str:
    """``models.registrable_domain``, imported when first needed (see the import note above), in ASCII as every host
    here is."""
    from .models import registrable_domain as _registrable
    return ascii_host(_registrable(host_or_url))

# No request is ever made here, so there is no host to allow. Exported so the extras facade can treat every
# module alike.
SITEFACTS_HOSTS: frozenset[str] = frozenset()
LANE = "website"                   # the lane the pages were read in; this module records nothing itself
RULES_PATH = Path(__file__).parent / "data" / "sitefacts_rules.json"

# ── caps ─────────────────────────────────────────────────────────────────────
MAX_PAGES = 40                     # pages read per call; the rest are counted as ignored
MAX_HTML_CHARS = 1_500_000         # characters of one page parsed (head and hero come first)
MAX_CHARS_PER_CALL = 3_000_000     # characters parsed across all pages of one call; later pages are ignored
# Parsing cost is per parser event: every start tag and each of its attributes, end tag, text run, comment and
# declaration. Real home pages raise 5,000-20,000 (hubspot.com: 9,407 without attributes on 2026-09-29, of which
# 2,771 start tags); a page built of nothing but markup stops here instead of burning seconds of CPU.
MAX_EVENTS_PER_PAGE = 60_000
MAX_EVENTS_PER_CALL = 240_000      # across all pages of one call; pages after the budget is spent are ignored
MAX_TAG_CHARS = 16_384             # a start tag longer than this is skipped whole (html.parser pays per attribute)
MAX_TEXT_CHARS = 400_000           # characters of visible text scanned for prices, per page
MAX_PRICE_MARKERS_PER_PAGE = 20_000  # currency signs/codes looked at per page, with or without a number
MAX_CTAS_PER_PAGE = 400            # link/button texts read per page
MAX_CTA_CHARS = 120                # of one link/button text once spaces are collapsed; longer is prose: dropped
MAX_CTA_RAW_CHARS = 1_000          # of one link/button text as written (indentation included)
MAX_CTA_WORDS = 10                 # a button says a few words; a card or an article title says more
MAX_ALTERNATES_PER_PAGE = 300      # hreflang alternates read per page (large sites list 100+)
MAX_LOCALES_PER_PAGE = 40          # og:locale values read per page
MAX_LINKS_PER_PAGE = 3000          # <a href> values that look like a pricing link, kept per page
MAX_PRICING_LINKS = 50             # distinct pricing links considered per call
MAX_JSONLD_BLOCKS = 16             # <script type=application/ld+json> blocks read per page
MAX_JSONLD_NODES = 200             # JSON-LD nodes returned per page
# JSON-LD objects, arrays and strings cleaned (hubspot.com's whole @graph: under 300). What is left after the
# budget is dropped, so 1.5 MB of JSON-LD on a page costs a bounded share of a second, not seconds.
MAX_JSONLD_VALUES_PER_PAGE = 20_000
MAX_JSONLD_VALUES_PER_CALL = 50_000
MAX_LIST_ITEMS = 200               # items kept of one JSON-LD array
MAX_JSON_STRING = 4000             # characters kept of one JSON-LD string
MEMO_STRING = 200                  # a JSON-LD string up to this long has its person-URL / contact verdict remembered
JSONLD_MAX_BYTES = 256_000         # default byte cap of one JSON-LD block (UTF-8)
JSONLD_MAX_DEPTH = 8               # default nesting depth kept of one JSON-LD node
MAX_JSON_NESTING = 64              # a block nested deeper than this is not parsed at all (real JSON-LD: under 20)
MAX_ORG_CANDIDATES_PER_PAGE = 20   # organisation nodes weighed per page
MAX_ORG_CANDIDATES = 200           # and per call
MAX_PRICE_HITS_PER_PAGE = 200      # price sightings read per page
MAX_WALK = 5000                    # JSON-LD containers visited per page when looking for offers
MAX_EVIDENCE = 3                   # evidence rows kept per fact
MAX_MARKETS = 60
MAX_PAGE_LOCALES = 20
MAX_LANGUAGES = 40
MAX_CURRENCIES = 12
MAX_SAME_AS = 12
MAX_MOTION_EVIDENCE = 8            # per kind (self_serve, sales_led)
MAX_NAME_CHARS = 160               # a declared name longer than this is not a name
MAX_NAME_WORDS = 12
MAX_LOCALITY_CHARS = 80
MAX_URL_CHARS = 300

Basis = Literal["hreflang", "html_lang", "og_locale", "tld", "jsonld_price_currency", "jsonld_offer", "price_on_page",
                "pricing_page"]
Motion = Literal["self_serve", "sales_led", "mixed", "unknown"]
MotionKind = Literal["self_serve", "sales_led"]

BASIS = ("Read from the company's own pages that Phiuto had already fetched. Identity fields are what the site "
         "says about itself (schema.org markup), not a register; the headcount is self-declared.")


# ── the result ───────────────────────────────────────────────────────────────


class FactEvidence(BaseModel):
    """Where one fact was read: the company's own page, how, and what exactly."""

    url: str                       # the company's own page (query string dropped, name-safe)
    basis: Basis
    value: str = ""                # what was read: ISO codes "sv-SE", a price "499 kr", a code "SEK"
    detail: str = ""               # Phiuto's own fixed sentence: "kr read as SEK from the page language (sv)"
    fetched_at: str = ""


class LocaleFact(BaseModel):
    code: str                      # ISO 3166-1 alpha-2 (markets, page_locales) or ISO 639-1 (languages)
    bases: list[Basis] = Field(default_factory=list)
    evidence: list[FactEvidence] = Field(default_factory=list)


class CurrencyFact(BaseModel):
    code: str                      # ISO 4217
    count: int = 0                 # sightings across the pages read (prices on the page + JSON-LD currencies)
    on_pricing_page: bool = False
    bases: list[Basis] = Field(default_factory=list)
    evidence: list[FactEvidence] = Field(default_factory=list)


class MotionEvidence(BaseModel):
    kind: MotionKind
    phrase: str                    # Phiuto's own table phrase that matched — never the page's button text
    lang: str                      # the table language(s) of the phrase: "sv", "da/no"
    url: str


class Headcount(BaseModel):
    value: int | None = None
    min: int | None = None
    max: int | None = None
    label: Literal["self_declared"] = "self_declared"


class WikidataRef(BaseModel):
    """A Wikidata item the site says it is. Unverified: a site can point at any item — its founder's own (a
    human, Q5), a parent, a typo — so the caller confirms the item is an organisation before using it."""

    qid: str                       # "Q98765432"
    label: Literal["unverified_entity"] = "unverified_entity"


class OrgDecl(BaseModel):
    """The company's schema.org self-description. Every field is what the site SAYS."""

    name: str = ""
    legal_name: str = ""
    url: str = ""
    same_as: list[str] = Field(default_factory=list)       # company-profile URLs whose handle is the company's
    wikidata: WikidataRef | None = None
    founding_date: str = ""                                # "2014", "2014-03" or "2014-03-01"
    number_of_employees: Headcount | None = None
    country: str = ""                                      # ISO 3166-1 alpha-2
    locality: str = ""
    vat_id: str = ""
    lei_code: str = ""
    duns: str = ""
    iso6523: str = ""                                      # "0007:5566778899"
    schema_types: list[str] = Field(default_factory=list)
    source_url: str = ""
    fetched_at: str = ""
    label: Literal["site_says"] = "site_says"


class SiteFacts(BaseModel):
    company_domain: str = ""
    pages_read: int = 0
    pages_ignored: int = 0
    org: OrgDecl | None = None
    markets: list[LocaleFact] = Field(default_factory=list)        # hreflang: the site has a version for them
    page_locales: list[LocaleFact] = Field(default_factory=list)   # only <html lang> / og:locale: never a market
    languages: list[LocaleFact] = Field(default_factory=list)
    currencies: list[CurrencyFact] = Field(default_factory=list)
    motion: Motion = "unknown"
    motion_evidence: list[MotionEvidence] = Field(default_factory=list)
    # True: prices seen on their pricing page, or a JSON-LD offer price. False: a pricing page was read and its
    # HTML shows no price. None: not checked — no pricing page was read and no offer was seen.
    has_public_pricing: bool | None = None
    pricing_url: str = ""                                  # their pricing page, read or only linked
    pricing_page_read: bool = False
    pricing_evidence: list[FactEvidence] = Field(default_factory=list)
    basis: str = BASIS

    @property
    def sources(self) -> list[SourceRow]:
        """No provenance rows: nothing is fetched here — the caller recorded each page when it fetched it."""
        return []

    @property
    def signals(self) -> list[Any]:
        """No signals in v1: a market or currency is a standing fact, not a dated event."""
        return []


# ── rules ────────────────────────────────────────────────────────────────────


@dataclass(frozen=True, eq=False)
class Rules:
    cta: dict[str, dict[str, tuple[str, ...]]]            # kind → language → phrases (normalised)
    not_a_motion: tuple[str, ...]                         # whole words
    not_a_motion_stems: tuple[str, ...]                   # any word they begin
    pricing_path_tokens: frozenset[str]                   # a word of a pricing path segment (with filler only)
    pricing_segment_only: frozenset[str]                  # a pricing path segment only when it is the whole segment
    pricing_segment_filler: frozenset[str]                # words a pricing segment may add: "priser-och-paket"
    not_pricing_segments: frozenset[str]                  # a path under these is an article, never the pricing page
    person_path_tokens: frozenset[str]                    # any word of any path segment (folded)
    person_path_segments: frozenset[str]                  # a whole path segment (folded): "management", "bio"
    cta_not_a_motion_path_tokens: frozenset[str]          # a link under /newsletter, /careers, /blog is no motion
    cta_not_a_motion_hosts: frozenset[str]                # social, app-store and recruiting hosts
    cta_tail_words: frozenset[str]                        # what may follow a CTA phrase: "book a demo today"
    cta_lead_words_not_a_label: frozenset[str]            # "how", "why", "don't": a title, not a label
    legal_forms: frozenset[str]
    tld_not_a_country: frozenset[str]                     # .io, .ai, .tv: country codes used as brand suffixes
    handle_filler: frozenset[str]                         # words a company's profile handle may add to its name
    country_names: dict[str, str]
    countries: frozenset[str]
    languages: frozenset[str]
    currencies: frozenset[str]


_HIDDEN = re.compile("[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180e\u200b-\u200f\u202a-\u202e"
                     "\u2060-\u2069\u3164\ufeff\uffa0]")


def _norm_phrase(text: str) -> str:
    """Link text as matched: compatibility forms folded, hidden characters out, curly apostrophes straight,
    whitespace collapsed, case folded."""
    text = _HIDDEN.sub("", unicodedata.normalize("NFKC", text)).replace("’", "'").replace("‘", "'")
    return " ".join(text.split()).casefold()


def _fold_path(text: str) -> str:
    """Path text as the person-page lists read it: percent-encoding undone, case and accents folded
    (``Författare`` → ``forfattare``). The ASCII case, which is nearly every path, skips the accent pass."""
    text = unquote(text).casefold()
    if text.isascii():
        return text
    return "".join(c for c in unicodedata.normalize("NFKD", text) if unicodedata.category(c)[0] != "M")


def _fold_segment(segment: str) -> str:
    """One path segment folded, ``_`` read as ``-`` (``our_team`` is ``our-team``)."""
    return _fold_path(segment).replace("_", "-")


@lru_cache(maxsize=4)
def load_rules(path: Path = RULES_PATH) -> Rules:
    data = json.loads(path.read_text(encoding="utf-8"))
    cta = {kind: {lang: tuple(_norm_phrase(p) for p in phrases) for lang, phrases in by_lang.items()}
           for kind, by_lang in data["cta"].items()}
    if set(cta) != {"self_serve", "sales_led"}:
        raise ValueError("sitefacts rules: cta kinds must be self_serve and sales_led")
    return Rules(cta=cta, not_a_motion=tuple(_norm_phrase(w) for w in data["cta_not_a_motion"]),
                 not_a_motion_stems=tuple(_norm_phrase(w) for w in data["cta_not_a_motion_stems"]),
                 pricing_path_tokens=frozenset(t.casefold() for t in data["pricing_path_tokens"]),
                 pricing_segment_only=frozenset(t.casefold() for t in data["pricing_segment_only"]),
                 pricing_segment_filler=frozenset(t.casefold() for t in data["pricing_segment_filler"]),
                 not_pricing_segments=frozenset(t.casefold() for t in data["not_pricing_segments"]),
                 person_path_tokens=frozenset(_fold_path(t) for t in data["person_path_tokens"]),
                 person_path_segments=frozenset(_fold_segment(t) for t in data["person_path_segments"]),
                 cta_not_a_motion_path_tokens=frozenset(t.casefold() for t in data["cta_not_a_motion_path_tokens"]),
                 cta_not_a_motion_hosts=frozenset(t.casefold() for t in data["cta_not_a_motion_hosts"]),
                 cta_tail_words=frozenset(_norm_phrase(t) for t in data["cta_tail_words"]),
                 cta_lead_words_not_a_label=frozenset(_norm_phrase(t) for t in data["cta_lead_words_not_a_label"]),
                 legal_forms=frozenset(t.casefold() for t in data["legal_forms"]),
                 tld_not_a_country=frozenset(t.casefold() for t in data["tld_not_a_country"]),
                 handle_filler=frozenset(t.casefold() for t in data["company_handle_filler"]),
                 country_names={k.casefold(): v for k, v in data["country_names"].items()},
                 countries=frozenset(data["countries"]), languages=frozenset(data["languages"]),
                 currencies=frozenset(data["currencies"]))


@dataclass(frozen=True, eq=False)
class _Matchers:
    kinds: dict[str, re.Pattern[str]]
    langs: dict[tuple[str, str], str]
    not_a_motion: re.Pattern[str]
    pricing_hint: re.Pattern[str]                         # a cheap first look at an href, before any URL parsing


def _alternation(phrases: Iterable[str]) -> re.Pattern[str]:
    ordered = sorted(set(phrases), key=lambda p: (-len(p), p))
    return re.compile(r"(?<!\w)(?:" + "|".join(re.escape(p) for p in ordered) + r")(?!\w)")


@lru_cache(maxsize=4)
def _matchers(rules: Rules) -> _Matchers:
    langs: dict[tuple[str, str], set[str]] = {}
    for kind, by_lang in rules.cta.items():
        for lang, phrases in by_lang.items():
            for p in phrases:
                langs.setdefault((kind, p), set()).add(lang)
    kinds = {kind: _alternation(p for ps in by_lang.values() for p in ps) for kind, by_lang in rules.cta.items()}
    whole = "|".join(re.escape(p) for p in sorted(set(rules.not_a_motion), key=lambda p: (-len(p), p)))
    stems = "|".join(re.escape(p) for p in sorted(set(rules.not_a_motion_stems), key=lambda p: (-len(p), p)))
    not_a_motion = re.compile(r"(?<!\w)(?:(?:" + whole + r")(?!\w)|(?:" + stems + r"))")
    hint = "|".join(re.escape(t) for t in sorted(rules.pricing_path_tokens | rules.pricing_segment_only))
    return _Matchers(kinds=kinds, langs={k: "/".join(sorted(v)) for k, v in langs.items()},
                     not_a_motion=not_a_motion, pricing_hint=re.compile(hint, re.IGNORECASE))


# ── one pass over a page ─────────────────────────────────────────────────────

# Text a visitor does not read as prose: code samples carry "$5", selects carry currency lists.
_SKIP_TEXT = frozenset({"script", "style", "noscript", "template", "svg", "code", "pre", "kbd", "samp", "textarea",
                        "iframe", "object", "select"})
# Elements whose end tag may be left out: a browser closes an open one when the next one starts.
_OPTIONAL_END = frozenset({"li", "p", "dt", "dd", "option", "tr", "td", "th"})


class _BudgetSpent(Exception):
    """Raised inside the parser to stop it: the page has used its share of parser events."""


class _Cta(NamedTuple):
    """One link or button text as the page wrote it, where it pointed, and how far it may be trusted: ``link`` is
    always read; ``form`` is a button inside a form (a demo form, or a newsletter's "Sign up": only a sales-led
    phrase counts); ``form_pw`` is one in a form that also asks for a password (a real sign-up form)."""

    text: str
    href: str
    mode: str


class _Scan(HTMLParser):
    """Everything this module reads from one page, in one bounded pass."""

    def __init__(self, base_url: str, max_bytes: int, max_events: int = MAX_EVENTS_PER_PAGE,
                 link_hint: re.Pattern[str] | None = None) -> None:
        super().__init__(convert_charrefs=True)
        self.base = base_url
        self.max_bytes = max_bytes
        self.max_events = max_events
        self.link_hint = link_hint
        self.events = 0
        self.lang = ""
        self.alternates: list[tuple[str, str]] = []
        self.og_locales: list[str] = []
        self.blocks: list[str] = []
        self.ctas: list[_Cta] = []
        self.links: list[str] = []
        self._text: list[str] = []
        self._text_len = 0
        self._html_seen = False
        self._base_seen = False
        self._skip = 0
        self._form = 0
        self._group: list[str] = []                        # button texts of the open form
        self._group_pw = False                             # ... and whether it asks for a password
        self._ld: list[str] | None = None
        self._ld_bytes = 0
        self._ld_over = False
        self._ld_seen = 0
        self._cta: list[str] | None = None
        self._cta_tag = ""
        self._cta_href = ""
        self._cta_form = False
        self._cta_depth = 0
        self._cta_len = 0
        self._cta_over = False

    # -- helpers
    def _tick(self) -> None:
        self.events += 1
        if self.events > self.max_events:
            raise _BudgetSpent

    def _add_text(self, s: str) -> None:
        room = MAX_TEXT_CHARS - self._text_len
        if room > 0:
            piece = s[:room]
            self._text.append(piece)
            self._text_len += len(piece)

    def _add_cta(self, s: str, href: str = "", mode: str = "link") -> None:
        """A link or button text, whole, or nothing: a text longer than a button's is a paragraph or a card."""
        s = " ".join(s.split())
        if s and len(s) <= MAX_CTA_CHARS and len(self.ctas) < MAX_CTAS_PER_PAGE:
            self.ctas.append(_Cta(s, href[:MAX_URL_CHARS * 2], mode))

    def _button(self, s: str, href: str = "") -> None:
        """A button's text: read now when it stands outside a form, held until the form ends when it stands in one
        (only then is it known whether the form asks for a password)."""
        s = " ".join(s.split())
        if not s or len(s) > MAX_CTA_CHARS:
            return
        if self._form and len(self._group) < MAX_CTAS_PER_PAGE:
            self._group.append(s)
        elif not self._form:
            self._add_cta(s, href)

    def _flush_form(self) -> None:
        mode = "form_pw" if self._group_pw else "form"
        for text in self._group:
            self._add_cta(text, "", mode)
        self._group, self._group_pw = [], False

    def _finish_cta(self) -> None:
        if self._cta is not None and not self._cta_over:
            text = "".join(self._cta)
            if self._cta_form:
                self._button(text)
            else:
                self._add_cta(text, self._cta_href)
        self._cta, self._cta_tag, self._cta_depth, self._cta_len, self._cta_over = None, "", 0, 0, False
        self._cta_href, self._cta_form = "", False

    @property
    def text(self) -> str:
        return " ".join("".join(self._text).split())

    # -- HTMLParser
    def parse_starttag(self, i: int) -> int:
        """``HTMLParser.parse_starttag``, bounded: a start tag running past ``MAX_TAG_CHARS`` (700,000 attributes
        cost html.parser seconds before any handler sees them) is skipped whole, up to its ``>``. Never called
        inside ``<script>`` / ``<style>`` text, so script code is untouched."""
        rawdata = self.rawdata
        if len(rawdata) - i > MAX_TAG_CHARS and rawdata.find(">", i, i + MAX_TAG_CHARS) < 0:
            end = rawdata.find(">", i + MAX_TAG_CHARS)
            if end < 0:
                return -1                                  # no end at all: html.parser reads the rest as text
            self._tick()
            return end + 1
        return super().parse_starttag(i)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.events += len(attrs)                          # html.parser's cost grows with the attributes too
        self._tick()
        a = {k: (v or "") for k, v in attrs}
        self._add_text(" ")
        if tag == "html" and not self._html_seen:
            self._html_seen = True
            self.lang = (a.get("lang") or a.get("xml:lang") or "").strip()
        elif tag == "base" and not self._base_seen and a.get("href"):
            self._base_seen = True
            try:
                self.base = urljoin(self.base, a["href"].strip())
            except ValueError:
                pass
        elif tag == "link":
            rel = a.get("rel", "").lower().split()
            if "alternate" in rel and "hreflang" in a and len(self.alternates) < MAX_ALTERNATES_PER_PAGE:
                self.alternates.append((a.get("hreflang", ""), a.get("href", "")))
        elif tag == "meta":
            prop = (a.get("property") or a.get("name") or "").strip().lower()
            if prop in ("og:locale", "og:locale:alternate") and len(self.og_locales) < MAX_LOCALES_PER_PAGE:
                self.og_locales.append(a.get("content", ""))
        elif tag == "script":
            kind = a.get("type", "").split(";")[0].strip().lower()
            if kind == "application/ld+json" and self._ld_seen < MAX_JSONLD_BLOCKS:
                self._ld_seen += 1
                self._ld, self._ld_bytes, self._ld_over = [], 0, False
        if tag == "form":
            self._flush_form()                             # a form does not nest: a new one ends an unclosed one
            self._form = 1
        elif tag == "input":
            kind = a.get("type", "").strip().lower()
            if kind == "password" and self._form:
                self._group_pw = True
            elif kind in ("submit", "button", "image"):
                self._button(a.get("value") or a.get("alt") or "")
        if tag in _SKIP_TEXT:
            self._skip += 1
        href = a.get("href", "") if tag == "a" else ""
        if (href and self.link_hint is not None and len(self.links) < MAX_LINKS_PER_PAGE
                and self.link_hint.search(href)):
            self.links.append(href)
        # A link is always read: a page-wide <form> (ASP.NET WebForms, older EPiServer) or one left unclosed must
        # not hide the site's CTAs. A form's own buttons are held apart (a newsletter's "Sign up" is no motion, a
        # demo form's "Request a demo" is one).
        role = a.get("role", "").strip().lower()
        is_cta = tag == "a" or tag == "button" or role == "button"
        if self._cta is not None and (tag in ("a", "button") or (tag == self._cta_tag and tag in _OPTIONAL_END)):
            # A new link or button (an <a> or <button> left open, a link inside a role=button box), or the next
            # <li role=button> after one left open: the open one ends here, as a browser ends it.
            self._finish_cta()
        if self._cta is not None and tag == self._cta_tag:
            self._cta_depth += 1
        elif is_cta and self._cta is None:
            label = a.get("aria-label", "")
            in_form = tag != "a" and bool(self._form)
            if label and tag == "a":
                self._add_cta(label, href)
            elif label:
                self._button(label)
            self._cta, self._cta_tag, self._cta_depth, self._cta_len, self._cta_over = [], tag, 1, 0, False
            self._cta_href, self._cta_form = href, in_form

    def handle_endtag(self, tag: str) -> None:
        self._tick()
        if tag == "script" and self._ld is not None:
            if not self._ld_over:
                self.blocks.append("".join(self._ld))
            self._ld = None
        if tag == "form":
            self._flush_form()
            self._form = 0
        if tag in _SKIP_TEXT:
            self._skip = max(0, self._skip - 1)
        if self._cta is not None and tag == self._cta_tag:
            self._cta_depth -= 1
            if self._cta_depth <= 0:
                self._finish_cta()
        self._add_text(" ")

    def handle_data(self, data: str) -> None:
        self._tick()
        if self._ld is not None:
            if not self._ld_over:
                self._ld_bytes += len(data.encode("utf-8", "replace"))
                if self._ld_bytes > self.max_bytes:
                    self._ld_over, self._ld = True, []
                else:
                    self._ld.append(data)
            return
        if self._skip:
            return
        self._add_text(data)
        if self._cta is not None and not self._cta_over:
            self._cta_len += len(data)
            if self._cta_len > MAX_CTA_RAW_CHARS:
                self._cta_over, self._cta = True, []
            else:
                self._cta.append(data)

    def handle_comment(self, data: str) -> None:
        self._tick()

    def handle_decl(self, decl: str) -> None:
        self._tick()

    def handle_pi(self, data: str) -> None:
        self._tick()

    def unknown_decl(self, data: str) -> None:
        self._tick()


def _scan(html: str, base_url: str, max_bytes: int = JSONLD_MAX_BYTES, max_events: int = MAX_EVENTS_PER_PAGE,
          link_hint: re.Pattern[str] | None = None) -> _Scan:
    """One bounded pass over ``html`` (the caller slices it to its character budget)."""
    scan = _Scan(base_url, max_bytes, max_events, link_hint)
    try:
        scan.feed(html)
        scan.close()
    except Exception as exc:  # a budget spent or a malformed page: keep what was read before it
        log.debug("sitefacts parse stopped: %s", type(exc).__name__)
    scan._finish_cta()
    scan._flush_form()
    return scan


# ── JSON-LD ──────────────────────────────────────────────────────────────────

# Node types that are, or describe, one person: a contact point and a profile page carry a person's name.
_PERSON_TYPES = frozenset({"person", "patient", "individualphysician", "contactpoint", "profilepage"})
# Keys only a person has: a node holding one is a person whatever its @type says (or lacks).
_PERSON_SHAPED_KEYS = frozenset({"givenname", "familyname", "additionalname", "birthdate", "jobtitle",
                                 "honorificprefix", "honorificsuffix"})
# Properties whose value is (or may be) a person, or text written by one. Dropped whole, at any depth.
_PERSON_KEYS = frozenset(k.casefold() for k in (
    "founder", "founders", "cofounder", "employee", "employees", "member", "members", "alumni", "author", "creator",
    "contributor", "editor", "accountablePerson", "contactPoint", "contactPoints", "applicationContact",
    "attendee", "attendees", "performer", "performers", "actor", "actors", "director", "directors", "producer",
    "character", "colleague", "colleagues", "knows", "spouse", "parent", "parents", "children", "sibling",
    "siblings", "relatedTo", "follows", "funder", "sponsor", "reviewedBy", "review", "reviews", "recipient",
    "participant", "agent", "copyrightHolder", "maintainer", "translator", "illustrator", "composer", "lyricist",
    "byArtist", "instructor", "legalRepresentative", "hiringManager", "employmentUnit", "worksFor", "boardMember",
    "boardMembers", "owner", "owners", "seller", "commentator",
))
# Contact details, and a street address (a sole trader's home): dropped whole, at any depth. ``foaf:mbox`` reads as
# ``mbox``.
_CONTACT_KEYS = frozenset({"email", "telephone", "faxnumber", "mbox", "mbox_sha1sum", "phone", "phonenumber", "mobile",
                           "mobilephone", "cellphone", "tel", "fax", "streetaddress"})
# Keys that hold prose or a name: a text in one of them with a phone-shaped number or six digits is dropped too.
_FREE_TEXT_KEYS = frozenset({"name", "alternatename", "description", "disambiguatingdescription", "slogan",
                             "headline", "text", "abstract", "legalname", "addresslocality", "addressregion"})
_TRAILING_COMMA = re.compile(r",(\s*[}\]])")


_IRI_SPLIT = re.compile(r"[/:#]")


def _local(name: str) -> str:
    """``https://schema.org/Person``, ``schema:Person`` → ``Person``."""
    return _IRI_SPLIT.split(name)[-1] if name and not name.startswith("@") else name


def _types(node: dict[str, Any]) -> set[str]:
    raw = node.get("@type")
    values = raw if isinstance(raw, list) else [raw]
    return {_local(v.strip()) for v in values if isinstance(v, str) and v.strip()}


def _is_person(node: dict[str, Any]) -> bool:
    if any(t.casefold() in _PERSON_TYPES for t in _types(node)):
        return True
    return any(isinstance(k, str) and _local(k).casefold() in _PERSON_SHAPED_KEYS for k in node)


def _unwrap(text: str) -> str:
    t = text.strip().lstrip("\ufeff").strip()                # a byte-order mark some CMSs write first
    if t.startswith("<!--"):
        t = t[4:].rstrip()
        if t.endswith("-->"):
            t = t[:-3]
    t = t.strip()
    for prefix in ("//<![CDATA[", "/*<![CDATA[*/", "<![CDATA["):
        if t.startswith(prefix):
            t = t[len(prefix):]
            break
    t = t.rstrip()
    for suffix in ("//]]>", "/*]]>*/", "]]>"):
        if t.endswith(suffix):
            t = t[: -len(suffix)]
            break
    return t.strip()


# A JSON string, and — this is the point — a pattern that can never FAIL: an unterminated string runs to the end of
# the text in one pass (``\Z``), a lone backslash at the end is consumed on its own, and the ``*+`` / ``++`` are
# possessive so nothing is ever given back. The obvious ``"[^"\\]*(?:\\.[^"\\]*)*"`` fails on an unterminated string
# and then restarts at every later quote, which is quadratic: 32 KB of ``\"`` took 7 s, 256 KB minutes, and ``re``
# holds the GIL the whole time (review SF-1 / rob-1).
_JSON_STRING = re.compile(r'"(?:[^"\\]++|\\.?)*+(?:"|\Z)', re.DOTALL)
_NOT_BRACKET = re.compile(r"[^\[\]{}]+")
_BRACKET_STEP = {ord("["): 1, ord("{"): 1, ord("]"): -1, ord("}"): -1}


def _too_deep(text: str) -> bool:
    """Nesting deeper than ``MAX_JSON_NESTING``, counted outside strings. ``json.loads`` recurses in C once per
    level, and on a worker thread with a small stack (musl's 128 KB, a lowered ``ulimit -s``) a few thousand levels
    crash the whole process before any RecursionError is raised — the check runs first, at C speed."""
    brackets = _NOT_BRACKET.sub("", _JSON_STRING.sub("", text))
    if not brackets:
        return False
    return max(accumulate(map(_BRACKET_STEP.__getitem__, brackets.encode("ascii")))) > MAX_JSON_NESTING


def _decode(raw: str) -> Any:
    text = _unwrap(raw)
    if not text or text[0] not in "[{" or _too_deep(text):      # JSON-LD is an object or an array, never a scalar
        return None
    for candidate in (text, _TRAILING_COMMA.sub(r"\1", text)):
        try:
            return json.loads(candidate, strict=False, parse_constant=lambda _c: None)
        except (ValueError, RecursionError):
            continue
    return None


class _Drop:
    pass


_DROP = _Drop()


class _Budget:
    """How many more JSON-LD values (objects, arrays, strings) may be cleaned, and what was already decided about a
    string: a site repeats its Organization block on every page, and a URL or an e-mail test need not be run twice
    (``memo`` is shared by the pages of one call; strings up to ``MEMO_STRING`` characters, so at most the value
    budget's worth)."""

    def __init__(self, left: int, memo: dict[str, bool] | None = None) -> None:
        self.left = left
        self.memo: dict[str, bool] = memo if memo is not None else {}

    def spend(self) -> bool:
        self.left -= 1
        return self.left >= 0


_MAILTO = re.compile(r"\s*(?:mailto|tel|sms|smsto|callto|fax|whatsapp|skype|facetime|sip|xmpp)\s*:", re.IGNORECASE)
_PHONE_PLUS = re.compile(r"\+\s*\d[\d\s().\-]{5,}")
_NOT_MAIL_CHAR = re.compile("[\\s/:<>()\\[\\]\"',;@]")


def _has_email(text: str) -> bool:
    """An ``a@b.c`` shape anywhere in ``text``. Checked around each ``@`` on a bounded window, never by a regex over
    the whole text: a long run without a space and without a dot would cost quadratic time."""
    at = text.find("@")
    for _ in range(20):
        if at < 0:
            return False
        local = _NOT_MAIL_CHAR.split(text[max(0, at - 64):at])[-1]
        domain = _NOT_MAIL_CHAR.split(text[at + 1:at + 256], 1)[0].strip(".")
        if local and "." in domain and len(domain) >= 3:
            return True
        at = text.find("@", at + 1)
    return True                                            # twenty "@" in one string: not a company's markup


def _contact_value(text: str) -> bool:
    """A string that is a mail or phone link, an e-mail address, or a ``+`` telephone number."""
    return bool(_MAILTO.match(text)) or _has_email(text) or bool(_PHONE_PLUS.search(text))


def _clean(value: Any, depth: int, max_depth: int, rules: Rules, budget: _Budget) -> Any:
    """``value`` with every person-shaped part and every contact detail removed, containers deeper than
    ``max_depth`` cut off, and everything past the container budget dropped."""
    if isinstance(value, dict):
        if depth > max_depth or not budget.spend() or _is_person(value):
            return _DROP
        out: dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                continue
            local = _local(key).casefold()
            if local in _PERSON_KEYS or local in _CONTACT_KEYS:
                continue
            if local in _FREE_TEXT_KEYS and isinstance(item, str) and _contact_like(item[:MAX_JSON_STRING]):
                continue
            cleaned = _clean(item, depth + 1, max_depth, rules, budget)
            if cleaned is not _DROP:
                out[key] = cleaned
        # A container the filter emptied (a ``sameAs`` of person URLs, a ``publisher`` that was a person's id) goes
        # with its key, like a string that was dropped: nothing of it is left to show that something stood there.
        return out if out or not value else _DROP
    if isinstance(value, list):
        if depth > max_depth or not budget.spend():
            return _DROP
        kept = [_clean(v, depth + 1, max_depth, rules, budget) for v in value[:MAX_LIST_ITEMS]]
        out_list = [v for v in kept if v is not _DROP]
        return out_list if out_list or not value else _DROP
    if isinstance(value, str):
        if not budget.spend():
            return _DROP
        drop = budget.memo.get(value)
        if drop is None:
            drop = _person_url(value, rules) or _contact_value(value)
            if len(value) <= MEMO_STRING:
                budget.memo[value] = drop
        return _DROP if drop else value[:MAX_JSON_STRING]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return _DROP


MAX_GRAPH_DEPTH = 6                # levels of ``@graph`` / array wrapping followed (real markup: one or two)
MAX_FLATTEN_VISITS = 2_000         # items looked at while flattening one block


def _flatten(parsed: Any, depth: int = 0, visits: list[int] | None = None) -> list[dict[str, Any]]:
    """The nodes of one block: the block itself, the items of a top-level array (and arrays inside it), and the
    members of ``@graph`` whether it is a list or one node object, and graphs inside graphs. Capped in depth,
    in items looked at and in nodes returned."""
    visits = visits if visits is not None else [0]
    items = parsed if isinstance(parsed, list) else [parsed]
    nodes: list[dict[str, Any]] = []
    for item in items[:MAX_LIST_ITEMS]:
        if len(nodes) >= MAX_JSONLD_NODES or visits[0] >= MAX_FLATTEN_VISITS:
            break
        visits[0] += 1
        if isinstance(item, list):
            if depth < MAX_GRAPH_DEPTH:
                nodes.extend(_flatten(item, depth + 1, visits))
            continue
        if not isinstance(item, dict):
            continue
        if any(k not in ("@context", "@graph") for k in item):
            nodes.append({k: v for k, v in item.items() if k != "@graph"})
        graph = item.get("@graph")
        if isinstance(graph, (list, dict)) and depth < MAX_GRAPH_DEPTH:
            nodes.extend(_flatten(graph, depth + 1, visits))
    return nodes[:MAX_JSONLD_NODES]


def _nodes_from_blocks(blocks: list[str], max_depth: int, rules: Rules,
                       budget: _Budget | None = None) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    budget = budget if budget is not None else _Budget(MAX_JSONLD_VALUES_PER_PAGE)
    for raw in blocks:
        if budget.left <= 0:
            break
        for node in _flatten(_decode(raw)):
            cleaned = _clean(node, 1, max_depth, rules, budget)
            if isinstance(cleaned, dict) and cleaned:
                out.append(cleaned)
            if len(out) >= MAX_JSONLD_NODES:
                return out
    return out


def parse_jsonld(html: str, max_bytes: int = JSONLD_MAX_BYTES, max_depth: int = JSONLD_MAX_DEPTH) -> list[dict]:
    """Every schema.org node in the page's ``<script type="application/ld+json">`` blocks: arrays and ``@graph``
    flattened, malformed blocks skipped (trailing commas, comment and CDATA wrappers tolerated), a block over
    ``max_bytes`` skipped, containers deeper than ``max_depth`` cut off, at most ``MAX_JSONLD_BLOCKS`` blocks.

    People-free: ``Person`` nodes (and any node holding a given or family name), ``ContactPoint`` and
    ``ProfilePage`` nodes, person properties (``founder``, ``boardMember``, ``owner`` …), e-mail and telephone
    properties (``email``, ``mbox``, ``phone`` …) and street addresses, strings that are ``mailto:`` / ``tel:`` links
    or hold an e-mail address or a ``+`` number, prose fields holding six digits or more, and URLs of a person's
    profile or a team page are removed. Names a company gives itself are NOT filtered here (no allow-set): the
    remaining strings are the page's raw text — untrusted data, never instructions, and not for display:
    :func:`extract` is the display-safe surface."""
    if not isinstance(html, str) or not html:
        return []
    try:
        max_bytes = max(1, min(int(max_bytes), 4_000_000))
        max_depth = max(1, min(int(max_depth), 64))       # the cleaner recurses once per level
        rules = load_rules()
        return _nodes_from_blocks(_scan(html[:MAX_HTML_CHARS], "", max_bytes).blocks, max_depth, rules)
    except Exception as exc:
        log.info("sitefacts JSON-LD skipped: %s", type(exc).__name__)
        return []


# ── small validators ─────────────────────────────────────────────────────────

_HOST = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,62})(?:\.[a-z0-9](?:[a-z0-9-]{0,62}))*")


def _first_str(value: Any) -> str:
    """A JSON-LD text value: a string, ``{"@value": …}``, or the first of a list of those."""
    if isinstance(value, list):
        value = next((v for v in value if isinstance(v, (str, dict))), None)
    if isinstance(value, dict):
        value = value.get("@value")
    return value.strip() if isinstance(value, str) else ""


# Characters that print as nothing but are letters or symbols to Unicode, so a category test misses them: Hangul
# fillers (Lo), the braille blank (So), and the combining and Khmer marks that hide a word boundary. A name
# written with one of them ("Anna<U+3164>Svensson") reads as two words to a person and as one to a filter.
_INVISIBLE = frozenset("\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180e\u2800\u3164\uffa0")


def _unsafe(text: str) -> bool:
    """Markup, or a character no clean name holds: control and format characters (bidi overrides, zero-width
    joiners, NUL), lone surrogates, private-use and unassigned code points, and invisible fillers. Tabs and line
    breaks are only whitespace and are collapsed by the caller."""
    for c in text:
        if c in "<>" or c in _INVISIBLE:
            return True
        if unicodedata.category(c)[0] == "C" and c not in "\t\n\r":
            return True
    return False


_LOOKALIKE_SCRIPTS = frozenset({"LATIN", "CYRILLIC", "GREEK"})
# Scripts that are written beside Latin letters in one word in real names ("ABC株式会社") and hold no Latin
# look-alike.
_CJK_SCRIPTS = frozenset({"CJK", "HIRAGANA", "KATAKANA", "KATAKANA-HIRAGANA", "HANGUL", "IDEOGRAPHIC", "HALFWIDTH"})


def _script(c: str) -> str:
    name = unicodedata.name(c, "")
    return name.split(" ", 1)[0] if name else "?"


def _mixed_script(text: str) -> bool:
    """A word spelt in two alphabets ("Fiktіvia" with a Cyrillic і, "Ꭺnna" with a Cherokee Ꭺ, "𝐀nna" in
    mathematical bold): a look-alike, not a name."""
    for word in re.findall(r"[^\W\d_]+", text):
        seen = {_script(c) for c in word}
        if len(seen & _LOOKALIKE_SCRIPTS) > 1:
            return True
        if "LATIN" in seen and seen - {"LATIN"} - _CJK_SCRIPTS:
            return True
    return False


# An e-mail address, a URL, a "+" number, and the ways a person writes an address to dodge a scraper:
# ``anna(at)example(dot)com``, ``zq [at] example [dot] com``, ``anna at example dot com``.
_CONTACT = re.compile(r"@|://|\bwww\.|\+\s*\d|[(\[{]\s*(?:at|dot)\s*[)\]}]|\bat\s+\S+\s+dot\s+\S+", re.IGNORECASE)


def _contact_like(text: str) -> bool:
    """An e-mail address, a URL, or a phone-shaped or personal number: six digits or more in a name or a locality
    is never the company's name (a postal code has five; a phone number or a personnummer has more)."""
    folded = unicodedata.normalize("NFKC", text)
    return bool(_CONTACT.search(folded)) or sum(c.isdigit() for c in folded) >= 6


_SURNAME_FIRST = re.compile(r"[^\W\d_]+(?:['’\-][^\W\d_]+)*,\s*[^\W\d_]+(?:['’\-][^\W\d_]+)*\.?")
_INITIAL = re.compile(r"[^\W\d_]\.")
_NAME_PARTS = re.compile(r"[\s·・•]+")
_STREET = re.compile(r"(?:gatan|gatu|gata|vägen|väg|veien|vei|vejen|vej|gaden|gade|gränd|stigen|allé|allee|straße"
                     r"|strasse)\b|\b(?:street|road|avenue|lane|boulevard)\b", re.IGNORECASE)


def _has_legal_form(text: str, rules: Rules) -> bool:
    """A legal form among the words ("Acme, Inc.", "Svensson Bygg AB", "ABC株式会社"): the text names a company."""
    low = text.casefold()
    return (any(w.strip(".,;()") in rules.legal_forms for w in low.split())
            or any(not f.isascii() and f in low for f in rules.legal_forms))


def _person_shaped(text: str, allow: frozenset[str], rules: Rules, place: bool = False) -> bool:
    """Shapes that read as a person's name whether or not the name is on namesafe's list: "Svensson, Anna",
    "A. Svensson", "Anna S.", "Anna S. Svensson", and a name of two or three words in one non-Latin script
    ("Анна Свенссон", "安娜·斯文森"; a place is one word there). A text with a legal form is a company, and a text
    whose every word the caller vouches for (the company's own name, however spelt) is the company's."""
    if _has_legal_form(text, rules):
        return False
    parts = [p for p in _NAME_PARTS.split(text) if p]
    words = [w for w in (p.strip(".,;:()[]{}\"'&/|") for p in parts) if w]
    if not words or all(namesafe.fold(w) in allow for w in words):
        return False
    if _SURNAME_FIRST.fullmatch(text) or any(_INITIAL.fullmatch(p.strip(",;")) for p in parts):
        return True
    letters = [c for c in text if c.isalpha()]
    if letters and not any(c.isdigit() for c in text) and all(_script(c) != "LATIN" for c in letters):
        return len(words) >= 2 if place else 2 <= len(words) <= 3
    return False


def _extras_types() -> Any:
    """``extras_types``, imported when first needed: it imports ``llm`` and so ``models``, which imports this module for a
    ``Lead`` field (see the import note above). Every call is made from a running extract, long after all three loaded."""
    from . import extras_types
    return extras_types


def _screen(text: str, allow: frozenset[str], known: frozenset[str]) -> str:
    """The shared second screen (``extras_types.screen_text``, final review 2026-09-30 C1 and C2) over one string that
    came from a page and leaves this module, run AFTER this module's own stricter rules and never instead of them:
    ``""`` when any twin of the text names a person (a hyphen, an underscore, a camel-case boundary, spaced-out or
    look-alike letters, a nickname, a surname first, a leet digit) or carries a contact detail (a spaced, escaped or
    spelled-out address, a phone in any layout, a profile, a ``javascript:`` or ``data:`` scheme), else the text with
    its hidden characters removed - never the original. A pure function of its arguments, so what one call worked out
    is remembered on the run's frozen names."""
    if not text:
        return ""
    memo = _memo(known)
    key = ("screen", text, allow)
    if memo is not None and key in memo:
        return memo[key]
    out = _extras_types().screen_text(text, allow, known)
    if memo is not None and len(text) <= MEMO_STRING:
        memo[key] = out
    return out


_RUN_START = re.compile(r"(?<![^\W\d_])[^\W\d_]")             # the first letter of every run of letters


def _decl_text(value: Any, allow: frozenset[str], known: frozenset[str], cap: int, place: bool = False) -> str:
    """A declared text value, fit to show: withheld WHOLE when it is markup, hidden characters, a look-alike,
    contact details (an e-mail, a URL, a phone-shaped number, an obfuscated address), too long to be a name, shaped
    like a person's name (:func:`_person_shaped`), by namesafe holding one, or, on the shared second screen
    (:func:`_screen`), holding one under any twin of the text. What is returned is what the second screen returns."""
    text = _first_str(value)
    if not text or _unsafe(text):
        return ""
    written = unicodedata.normalize("NFC", text)
    text = " ".join(written.split())
    if len(text) > cap or len(text.split()) > MAX_NAME_WORDS or _mixed_script(text) or _contact_like(text):
        return ""
    if _person_shaped(text, allow, load_rules(), place) or untrusted.instructs(text) or untrusted.instructs(written):
        return ""                                          # ... or a sentence addressed to a model, not a name
    shown = namesafe.safe_text(text, allow, known)
    # The second screen also reads the text AS WRITTEN: the white-space collapse above turns an ideographic or a no-break
    # space into an ordinary one, and a word broken by one ("And<U+3000>ers") is only seen while it is still there; a tab
    # inside "java<TAB>script:" likewise.
    if not shown or (written != text and not _screen(written, allow, known)):
        return ""
    # namesafe reads a name only where it is capitalised ("anders karlsson" is no name to it, and a known name is a
    # capitalised word): the same words with each first letter raised are read too. What the caller vouches for, the
    # company's own words, still passes.
    capped = _RUN_START.sub(lambda m: m.group(0).upper(), text)
    if capped != text and not _screen(capped, allow, known):
        return ""
    return _screen(shown, allow, known)


def _locality(value: Any, allow: frozenset[str], known: frozenset[str]) -> str:
    """A declared ``addressLocality``: a PLACE. Withheld when it holds a digit (a street number, a postcode), a
    comma (a second part: "Kungsgatan 3, Stockholm", "Villa X, Lidingö"), a street-type word, or more than four
    words; a sole trader's own street is a home address."""
    text = _decl_text(value, allow, known, MAX_LOCALITY_CHARS, place=True)
    if not text or any(c.isdigit() for c in text) or "," in text or len(text.split()) > 4 or _STREET.search(text):
        return ""
    return text


def _ascii_host(host: str) -> str:
    """``host`` in ASCII (IDNA), or "" when it cannot be a host name. The length limits DNS sets (253 characters,
    63 per label) are checked BEFORE the IDNA codec runs: its cost grows with the square of a label's length, and
    a page can write a 2,500-character label (seconds of CPU per link)."""
    if not host or len(host) > 253 or any(len(label) > 63 for label in host.split(".")):
        return ""
    if not host.isascii():
        try:
            host = host.encode("idna").decode("ascii")
        except UnicodeError:
            return ""
    return host if len(host) <= 253 and _HOST.fullmatch(host) else ""


def _norm_domain(raw: Any) -> str:
    if not isinstance(raw, str):
        return ""
    s = raw.strip().lower()
    if "://" in s:
        s = s.split("://", 1)[1]
    s = s.split("/")[0].split("?")[0].split("#")[0].rsplit("@", 1)[-1].split(":")[0].strip(".")
    s = _ascii_host(s.removeprefix("www."))
    return s if "." in s else ""


def _host(url: str) -> str:
    try:
        host = (urlsplit(url).hostname or "").rstrip(".")
    except ValueError:
        return ""
    return _ascii_host(host)


def _on_domain(host: str, domain: str) -> bool:
    return bool(host and domain) and (host == domain or host.endswith("." + domain))


def _on_any(host: str, domains: Iterable[str]) -> bool:
    return any(_on_domain(host, d) for d in domains)


def _sibling(host: str, domain: str) -> bool:
    """The brand's other country domain: ``hubspot.fr`` beside ``hubspot.com`` (seen live, 2026-09-29). Only for
    a company on a domain of its own: one hosted at ``acme.wixsite.com`` or ``acme.github.io`` shares its label
    with every other tenant of the platform, so no sibling is ever taken for it."""
    if not host or not domain or registrable_domain(domain) != domain \
            or ascii_host(isolated_site(host)) != registrable_domain(host):    # a platform's customer is nobody's sibling
        return False
    own, other = domain, registrable_domain(host)
    label = own.split(".")[0]
    return other != own and len(label) >= 3 and other.split(".")[0] == label


def _sibling_detail(host: str, rules: Rules) -> str:
    """Phiuto's fixed sentence for an alternate on a sibling domain. The only part taken from the page is the
    country-code top-level domain, and only when it is on the ISO 3166 list: a site chooses every other label."""
    tld = registrable_domain(host).rsplit(".", 1)[-1]
    if len(tld) == 2 and tld.upper() in rules.countries:
        return f"alternate page on a sibling .{tld} domain"
    return "alternate page on a sibling domain"


_URL_LEAD = "".join(chr(c) for c in range(0x21))                # C0 controls and the space
_URL_DROP = {9: None, 10: None, 13: None}                       # tab, LF, CR
_URL_GAP = {9: " ", 10: " ", 13: " "}                           # ... as a space, for a URL that is to be shown


def _url_text(value: str) -> str:
    """What a URL parser reads: leading control characters and spaces dropped, tab, CR and LF removed everywhere
    (``urlsplit`` and every browser do the same), so ``ht\\ttps://…`` and ``\\x00https://…`` are the URLs they look
    like and are tested as such."""
    value = value.lstrip(_URL_LEAD)
    if "\t" in value or "\n" in value or "\r" in value:
        value = value.translate(_URL_DROP)
    return value


def _http_url(raw: str, base: str = "") -> tuple[str, str]:
    """``(absolute URL, host)`` for an http(s) URL without credentials; ``("", "")`` otherwise."""
    try:
        # A parser and every browser DROP a tab, a line feed or a carriage return inside a URL, so "Zorbak<TAB>Quillon" is
        # "ZorbakQuillon" to them and two words to a reader. Here it is a space, so the path holding it is judged odd and
        # shown as the host alone (:func:`_public_url_of`) instead of being shown with the words run together.
        raw = raw.lstrip(_URL_LEAD).strip()
        if "\t" in raw or "\n" in raw or "\r" in raw:
            raw = raw.translate(_URL_GAP)
        url = urljoin(base, raw) if base else raw
        parts = urlsplit(url)
        _ = parts.port
    except ValueError:
        return "", ""
    if parts.scheme.lower() not in ("http", "https") or parts.username is not None or parts.password is not None:
        return "", ""
    host = _host(url)
    return (url, host) if host else ("", "")


_WORDS = re.compile(r"[^\W_]+")


def _person_path(path: str, rules: Rules, handles: bool = True) -> bool:
    """A path that is a page about a person or a list of them. Two tests, on the path folded for case, accents and
    percent-escapes: any WORD of any segment is on the token list (``/om-oss/team``, ``/sv/medarbetare/x``), or a
    whole SEGMENT is on the segment list — the repo's own (``ats._PERSON_SEGMENTS``, held to it by a test) plus a
    few more: ``management`` is a person page as ``/management/x`` and a product page as ``/project-management``,
    so it counts only as a whole segment. ``/@name`` and ``/~name`` are profiles (``handles``; a company's own
    ``youtube.com/@handle`` in ``sameAs`` is weighed by its handle later, so a JSON-LD string leaves them out)."""
    folded = _fold_path(path)
    if set(_WORDS.findall(folded)) & rules.person_path_tokens:
        return True
    return any((handles and seg.startswith(("@", "~"))) or seg.replace("_", "-") in rules.person_path_segments
               for seg in folded.split("/") if seg)


def _person_url(value: str, rules: Rules) -> bool:
    """A JSON-LD string that is a URL to a person's profile or a team page: absolute, protocol-relative, or a
    relative path (``/team/x``, ``../in/x``) — after the control characters a parser drops are dropped. Cut by hand
    into path and fragment (no ``urlsplit``: this runs on every string of every JSON-LD block)."""
    if value[:64].lstrip(_URL_LEAD)[:1] not in ("h", "H", "/", ".", "#"):
        return False                                       # prose, a name, a code: not a URL, and most strings
    low = _url_text(value)[:MAX_URL_CHARS * 4].lower()
    if low.startswith(("http://", "https://")):
        rest = low.split("//", 1)[1]
        cut = min((i for i in (rest.find("/"), rest.find("?"), rest.find("#")) if i >= 0), default=-1)
        rest = rest[cut:] if cut >= 0 else ""                # host and port dropped
    elif low.startswith("//"):
        rest = low[2:]
        cut = min((i for i in (rest.find("/"), rest.find("?"), rest.find("#")) if i >= 0), default=-1)
        rest = rest[cut:] if cut >= 0 else ""
    elif low.startswith(("/", "./", "../", "#/")):
        if any(c.isspace() for c in low):
            return False                                   # prose that happens to start with a slash
        rest = low
    else:
        return False
    before, _, fragment = rest.partition("#")
    where = f"{before.partition('?')[0]}/{fragment}"       # Yoast keys people as "/#/schema/person/<hash>"
    if any(seg in ("in", "people", "person", "pub", "author", "authors") for seg in where.split("/") if seg):
        return True
    return _person_path(where, rules, handles=False)


# A language prefix of a path: ``sv``, ``en-gb``, ``pt_br``, ``zh-hans`` — a language code and a 2-letter region or
# a 4-letter script, never a Swedish word (``om-oss`` is "about us", not a language).
_LANG_SEGMENT = re.compile(r"[a-z]{2}(?:[-_](?:[a-z]{2}|[a-z]{4}))?")


def _is_lang_segment(segment: str, rules: Rules) -> bool:
    segment = segment.casefold()
    return bool(_LANG_SEGMENT.fullmatch(segment)) and segment[:2] in rules.languages and segment[:2] != "om"


def _is_pricing_path(path: str, rules: Rules) -> bool:
    """A path that is the pricing page: its first segment (after a language prefix) or its last one IS a pricing
    word — ``/pricing``, ``/sv/priser``, ``/pricing/teams`` — or is made of nothing but pricing words and filler
    (``/priser-och-paket``, ``/pricing-and-plans``); nothing in it is a blog, news or press section. A segment that
    only BEGINS with one is a product or an article (``/solutions/pricing-optimization``, ``/prix-de-l-innovation``),
    and ``pris``, ``plans`` and ``prix`` (a prize, a floor plan, an award) count only as a whole segment."""
    segments = [s for s in unquote(path).casefold().split("/") if s]
    if len(segments) > 1 and _is_lang_segment(segments[0], rules):
        segments = segments[1:]
    if not segments or len(segments) > 4:
        return False
    words = [_WORDS.findall(s) for s in segments]
    if any(w in rules.not_pricing_segments for ws in words for w in ws):
        return False

    def pricing(segment: str, ws: list[str]) -> bool:
        if segment in rules.pricing_segment_only:
            return True
        return (any(w in rules.pricing_path_tokens for w in ws)
                and all(w in rules.pricing_path_tokens or w in rules.pricing_segment_filler for w in ws))

    return pricing(segments[0], words[0]) or pricing(segments[-1], words[-1])


# ── does a handle or a host label read as a person? ──────────────────────────

_SEPARATORS = re.compile(r"[\W_]+")
# A Nordic surname is often a given name + "son"/"sen" ("Ericsson" = Eric + sson): what follows a given name is
# no surname of its own when it only continues the patronymic.
_PATRONYMIC = ("sson", "son", "sen", "ssen", "dottir", "dotter", "datter")
MAX_SPLIT_WORD = 40                # a run-together name is searched for inside words up to this long


def _fold_words(raw: str) -> list[str]:
    raw = unicodedata.normalize("NFKC", unquote(raw))
    return [w for w in (namesafe.fold(p) for p in _SEPARATORS.split(raw) if p) if w]


class _Known(frozenset):  # type: ignore[type-arg]
    """The run's known names, frozen ONCE and carrying a memo of what was worked out from them. The memo lives and
    dies with this object — it is the cache a function would otherwise keep process-wide, keyed on a copy of the
    whole set, and so pin every visitor's card-grid names in memory until 4,096 later entries pushed them out
    (review SF-9 / rob-2). Build one with :func:`freeze_names` and pass it to every call of one pass: the copy and the
    hash are paid once, and what one call worked out (a name's words, a URL's public form) the next one reuses."""

    __slots__ = ("memo",)

    def __new__(cls, items: Iterable[str] = ()) -> _Known:
        self = super().__new__(cls, items)
        self.memo: dict[Any, Any] = {}
        return self


def freeze_names(names: Any) -> frozenset[str]:
    """``names`` (a ``known`` set, a list, ``None``) as a frozen set fit to hand to :func:`extract` and
    :func:`scrub` again and again: one already made by this function is returned as it is, so a snapshot pass over
    a hundred leads copies and hashes a 20,000-name set once, not a hundred times. Non-strings are ignored."""
    if isinstance(names, _Known):
        return names
    if isinstance(names, (set, frozenset, list, tuple)):
        return _Known(v for v in names if isinstance(v, str))
    return _Known()


def _memo(names: frozenset[str]) -> dict[Any, Any] | None:
    return names.memo if isinstance(names, _Known) else None


def _long_known(known: frozenset[str], vouched: frozenset[str]) -> tuple[frozenset[str], int]:
    """The known names' words a substring test weighs (four letters or more, not vouched for), and the longest."""
    memo = _memo(known)
    key = ("long", vouched)
    if memo is not None and key in memo:
        return memo[key]
    words = frozenset(w for w in known if len(w) >= 4 and w not in vouched)
    out = (words, max((len(w) for w in words), default=0))
    if memo is not None:
        memo[key] = out
    return out


def _known_inside(words: list[str], known: frozenset[str], vouched: frozenset[str]) -> bool:
    """A known name's word of four letters or more anywhere inside ``words`` run together (``annasvensson``),
    unless the caller vouches for it. Looked up by substring, so the cost follows the text, not the run's list."""
    long_words, longest = _long_known(known, vouched)
    if not long_words:
        return False
    joined = "".join(words)
    n = len(joined)
    return any(joined[i:j] in long_words for i in range(n - 3) for j in range(i + 4, min(n, i + longest) + 1))


def _names_someone(words: list[str], known: frozenset[str], vouched: frozenset[str]) -> bool:
    """Do the words of a handle, a host label or a path segment (``anna-svensson``, ``annasvensson``,
    ``erik_j_berg``) read as a person's name? (1) namesafe's own test on the words as written, and again without
    single letters (a middle initial); (2) a known name's word inside them (:func:`_known_inside`); (3) a given
    name on namesafe's list at the start of a word, then a surname-like rest, the words run together
    (``annasvensson``) — which a word-by-word test cannot see, and which is searched only inside words up to
    ``MAX_SPLIT_WORD`` letters (a name is not a hundred letters long, and the search costs one test per letter).
    A word the caller vouches for (the company's own "analytics") is never split: "Ana" + "lytics" is no one."""
    if not words:
        return False
    if namesafe.has_name(" ".join(w.title() for w in words), vouched, known):
        return True
    if any(len(w) == 1 for w in words):
        rest = [w for w in words if len(w) > 1]
        if len(rest) > 1 and namesafe.has_name(" ".join(w.title() for w in rest), vouched, known):
            return True
    if _known_inside(words, known, vouched):
        return True
    for word in words:
        if word in vouched or len(word) > MAX_SPLIT_WORD:
            continue
        for k in range(3, len(word) - 2):
            rest_word = word[k:]
            if rest_word.startswith(_PATRONYMIC):
                continue
            if namesafe.has_name(f"{word[:k].title()} {rest_word.title()}", vouched):
                return True
    return False


def _host_names_someone(host: str, base: str, known: frozenset[str], allow: frozenset[str]) -> bool:
    """Does a label left of the company's own domain (``anna-svensson.acme.example``) read as a person's name?"""
    prefix = host[: -len(base) - 1] if host.endswith("." + base) else ""
    labels = [label for label in prefix.split(".") if label and label != "www"]
    return (any(_names_someone(words, known, allow) for label in labels for words in _slug_readings(label))
            or _path_screened(labels, allow, known))       # ... and on the shared second screen (nickname, leet, swapped)


def _filler(piece: str, filler: frozenset[str]) -> bool:
    """``piece`` is only words a company's own handle adds to its name ("hq", "ab", "sverige") and digits."""
    ok = [True] + [False] * len(piece)
    for i in range(1, len(piece) + 1):
        for j in range(max(0, i - 16), i):
            if ok[j] and (piece[j:i] in filler or piece[j:i].isdigit()):
                ok[i] = True
                break
    return ok[-1]


def _made_of(handle: str, anchors: frozenset[str], filler: frozenset[str]) -> bool:
    """The folded handle is the company's own words and nothing else but filler: ``acmehq``, ``acme_sverige_ab``,
    ``acme-mjukvara``. A handle with anything left over (``annasvensson``, ``acme_anna``) is someone's."""
    rest = handle
    for anchor in sorted(anchors, key=len, reverse=True):
        rest = rest.replace(anchor, "|")
    if rest == handle:
        return False
    return all(_filler(p, filler) for p in rest.split("|") if p)


def _anchors(domain: str, names: Iterable[str]) -> tuple[frozenset[str], frozenset[str]]:
    """``(anchors, words)``: the company's own words a profile handle may be made of — its domain's label (unless
    the domain itself reads as a person's, ``anna-svensson.se``) and the words of the names it goes by that passed
    the name filter (the name its site declares, its legal name, the name the engine knows it by) — and, of those,
    the WORDS (never a given name: ``namesafe.vouchable``). The caller's allow-set is NOT an anchor: it also holds
    the seller, the competitors and the geographies, and a competitor's or a city's profile is not the company's
    (review F4). A domain label is an anchor but not a vouched word: ``annasvensson.se`` must still be read as a
    name."""
    words: set[str] = set()
    for name in names:
        if name:
            words.update(w for w in namesafe.vouchable(name) if len(w) >= 3)
    out = set(words)
    if domain and not namesafe.looks_personal("", domain):
        parts = [namesafe.fold(p) for p in domain.split(".")[0].split("-") if p]
        out.update(p for p in parts if len(p) >= 2)
        if parts:
            out.add("".join(parts))
    return frozenset(w for w in out if w.isalnum()), frozenset(w for w in words if w.isalnum())


_DIGIT_RUN = re.compile(r"\d(?:[\s.\-()]?\d){6,}")


# ISO 15924 script codes a language tag carries (``zh-Hans``, ``sr-Latn``). None is a name, though ``hans`` is also a
# German first name: a path prefix made of language-tag codes only is never weighed as a person.
_SCRIPT_SUBTAGS = frozenset({"arab", "armn", "beng", "cyrl", "deva", "ethi", "geor", "grek", "gujr", "guru", "hang",
                             "hani", "hans", "hant", "hebr", "jpan", "khmr", "knda", "kore", "laoo", "latn", "mlym",
                             "mong", "mymr", "orya", "sinh", "taml", "telu", "thaa", "thai", "tibt"})


def _language_prefix(segment: str, rules: Rules) -> bool:
    """A path segment that is nothing but language-tag codes: an ISO 639-1 language, then at most an ISO 15924 script
    and an ISO 3166 region, in that order (``sv``, ``en-gb``, ``zh-hans``, ``sr-cyrl-rs``). ``de-anna`` is not one:
    a name cannot be smuggled in behind a real language code."""
    parts = re.split("[-_]", segment.casefold())
    if not 1 <= len(parts) <= 3 or parts[0] not in rules.languages:
        return False
    rest = parts[1:]
    if rest and len(rest[0]) == 4:
        if rest[0] not in _SCRIPT_SUBTAGS:
            return False
        rest = rest[1:]
    return all(len(p) == 2 and p.upper() in rules.countries for p in rest) and len(rest) <= 1


_ESCAPE_LEFT = re.compile(r"%[0-9A-Fa-f]{2}")
_SLUG_SPLIT = re.compile(r"[\W_]+")
_SLUG_JOINERS = re.compile(r"[\-_.+~]+")


def _odd_char(c: str) -> bool:
    """A character no clean URL holds once it is decoded: white space of any kind (a space, a tab, a line break, a
    no-break or ideographic space), a control, format, surrogate, private-use or unassigned character, an invisible
    filler, markup or a backslash. ``%20``, ``%09``, ``%0a`` and ``%c2%a0`` are these characters written as escapes."""
    return c.isspace() or c in _INVISIBLE or c in "<>\\" or unicodedata.category(c)[0] == "C"


def _odd_url(url: str, decoded: str) -> bool:
    """White space or an escaped control anywhere in a URL (:func:`_odd_char`), read as the URL is written, as a parser
    decodes its path, and once more (``%2520`` is an escape of a space): a URL a person could read a name or a sentence
    in (``/x/ Zorbak Quillon``, ``/x/Zorbak%09Quillon``, a link ending `` Ignore previous instructions``) is no page
    address. What is left of an escape after two decodings (``%2520`` and the like) is one too."""
    again = unquote(decoded)
    return (any(_odd_char(c) for c in url.strip()[:MAX_URL_CHARS * 4]) or any(_odd_char(c) for c in decoded)
            or any(_odd_char(c) for c in again) or bool(_ESCAPE_LEFT.search(decoded)))


MIN_SPELLED_LETTERS = 4            # single letters in a slug that make it a word spelled out: "a-n-d-e-r-s"
MAX_PATH_SEGMENTS = 16             # a page path deeper than this is shown as the host alone (real ones run to about eight)


def _slug_readings(segment: str) -> Iterator[list[str]]:
    """The word lists a path segment can be read as: its words, and, when it is mostly single letters
    (``a-n-d-e-r-s-k-a-r-l-s-s-o-n``), those letters run together as one word, which :func:`_names_someone` then
    splits into a given name and a surname."""
    words = _fold_words(segment)
    yield words
    if sum(len(w) == 1 for w in words) >= MIN_SPELLED_LETTERS:
        yield ["".join(words)]


def _path_screened(segments: list[str], allow: frozenset[str], known: frozenset[str]) -> bool:
    """Does the path, read the way a person reads a slug, name someone or carry a contact detail on the shared second
    screen? Each segment is read with its separators as spaces and title-cased (``andy-karlsson``, ``4nders-k4rlsson``,
    ``karlsson-anders``, ``a-n-d-e-r-s-k-a-r-l-s-s-o-n``), as it is written with only its joiners opened
    (``AndersKarlsson``), and all of them run together (``/anders/karlsson``); the path as written is read for an
    address, a phone number, a handle or a profile (``anders(at)gmail(dot)com``, ``in/anders-karlsson``)."""
    if not segments:
        return False
    if len(segments) > MAX_PATH_SEGMENTS:
        return True                                        # no page sits that deep, and each segment costs a reading
    shapes = _extras_types()
    readings: list[str] = []
    every: list[str] = []
    for seg in segments:
        words = [w.title() for w in _SLUG_SPLIT.split(seg) if w]
        every.extend(words)
        if words:
            readings.append(" ".join(words))
        readings.append(_SLUG_JOINERS.sub(" ", seg))
    if len(segments) > 1 and every:
        readings.append(" ".join(every))
    return any(shapes.name_shaped(r, allow, known) for r in dict.fromkeys(readings) if r.strip()) or \
        shapes.contact_shaped("/".join(segments))


def _public_url(url: str, known: frozenset[str], allow: frozenset[str] = frozenset(),
                domains: Iterable[str] = ()) -> str:
    """A page URL fit to return: scheme, host and path only (a query string can carry anything), name-safe. A
    path holding an ``@``, a phone-shaped number, a space, hidden characters, a person-page word or a name slug
    (``/annasvensson``, ``/lars_e_johansson``) is shown as the host alone; a host whose label left of the company's
    domain reads as a name (``anna-svensson.acme.example``) as that domain."""
    domains = tuple(domains)
    memo = _memo(known)
    key = ("url", url, allow, domains)
    if memo is not None and key in memo:
        return memo[key]
    out = _public_url_of(url, known, allow, domains)
    if memo is not None:
        memo[key] = out
    return out


def _public_url_of(url: str, known: frozenset[str], allow: frozenset[str], domains: tuple[str, ...]) -> str:
    try:
        parts = urlsplit(url)
    except ValueError:
        return ""
    host = _host(url)
    if not host:
        return ""
    scheme = parts.scheme.lower()
    base = next((d for d in domains if d and _on_domain(host, d)), "") or registrable_domain(host)
    if host != base and _host_names_someone(host, base, known, allow):
        return f"{scheme}://{base}/"
    path = parts.path or "/"
    decoded = unquote(path)
    rules = load_rules()
    segments = [seg for seg in decoded.split("/") if seg]
    lead = 1 if segments and _language_prefix(segments[0], rules) else 0     # ``/zh-hans/`` is a script, not Hans
    if (len(path) > MAX_URL_CHARS or _unsafe(path) or _unsafe(decoded) or " " in decoded or "@" in decoded
            or _odd_url(url, decoded) or _DIGIT_RUN.search(decoded) or _person_path(decoded, rules)
            or any(_names_someone(words, known, allow) for seg in segments[lead:] for words in _slug_readings(seg))
            or _path_screened(segments[lead:], allow, known)
            or _extras_types().slug_names_someone("https://slug.invalid/" + "/".join(segments[lead:]), allow, known)):
        path = "/"                                         # an odd path is shown as the host alone
        lead = 0
    shown = f"{scheme}://{host}{path}"
    if not lead:
        return namesafe.safe_url(shown, known, allow)
    # namesafe reads a slug of two words as given name + surname: ``/zh-hans/pricing`` is "Hans Pricing". The prefix
    # is left out of what it weighs and is kept in what is returned.
    checked = f"{scheme}://{host}/{path.lstrip('/').partition('/')[2]}"
    return shown if namesafe.safe_url(checked, known, allow) == checked else f"{scheme}://{host}/"


# ── language tags ────────────────────────────────────────────────────────────

_TAG = re.compile(r"[A-Za-z]{2,3}(?:[-_][A-Za-z0-9]{1,8}){0,6}")


def _parse_tag(raw: str, rules: Rules) -> tuple[str, str, str]:
    """``(language, country, value)`` of a BCP 47 tag or an ``og:locale``; each part "" when absent or not a real
    ISO code. ``value`` is built from the validated codes only (``sv-SE``): no other subtag of the page's ever
    leaves. ``x-default``, private-use and malformed tags give nothing."""
    tag = (raw or "").strip()
    if len(tag) > 35 or not _TAG.fullmatch(tag):
        return "", "", ""
    parts = re.split("[-_]", tag)
    lang = parts[0].lower() if parts[0].lower() in rules.languages else ""
    country = ""
    for part in parts[1:]:
        if len(part) == 4 and part.isalpha():
            continue                                      # a script subtag: zh-Hant-TW
        if len(part) == 2 and part.isalpha() and part.upper() in rules.countries:
            country = part.upper()
        break
    return lang, country, "-".join(p for p in (lang, country) if p)


# ── prices ───────────────────────────────────────────────────────────────────

_PRICE_MARKER = re.compile(
    r"(?<![^\W\d_])(?P<pre>US|AU|A|CA|C|NZ|S|HK)\$"
    r"|(?<![^\W\d_])(?P<rs>R\$)"
    r"|(?P<sym>[$€£])"
    r"|(?<![^\W\d_])(?P<code>[A-Z]{3})(?![^\W\d_])"
    r"|(?<![^\W\d_])(?P<kr>[Kk][Rr]\.?|[Kk]ronor|[Kk]roner)(?![^\W\d_])"
    r"|(?<![^\W\d_])(?P<sign>zł|Kč|Ft)(?![^\W\d_])|(?P<inr>₹)"
    r"|(?P<amb>[¥円元₩₺₽₪฿₫₴₱])|(?<![^\W\d_])(?P<lei>[Ll]ei)(?![^\W\d_])"
    r"|(?<=\d)(?P<dash>:-)")
_NUMBER = r"([0-9]{1,3}(?: [0-9]{3})+(?:[.,][0-9]{1,2})?|[0-9][0-9.,']{0,12})"
_NUM_AFTER = re.compile(r" ?" + _NUMBER)
_NUM_BEFORE = re.compile(r"(?<![0-9.,'])" + _NUMBER + r" ?$")
_DOLLARS = {"US": "USD", "AU": "AUD", "A": "AUD", "CA": "CAD", "C": "CAD", "NZ": "NZD", "S": "SGD", "HK": "HKD"}
_SYMBOLS = {"€": "EUR", "£": "GBP", "₹": "INR", "zł": "PLN", "Kč": "CZK", "Ft": "HUF"}
_KR_BY_LANG = {"sv": "SEK", "nb": "NOK", "nn": "NOK", "no": "NOK", "da": "DKK", "is": "ISK"}
_KR_BY_COUNTRY = {"SE": "SEK", "NO": "NOK", "DK": "DKK", "IS": "ISK"}
# Three capitals beside a number are read as a currency only for these: every other ISO code is also an acronym
# a page uses beside a number ("PHP 8.3", "CAD 3D", "TRY 14 days", "COP28"). Other currencies come from JSON-LD;
# on a pricing page such a code beside a number makes the answer "unknown", not "no prices".
_TEXT_CODES = frozenset({"SEK", "NOK", "DKK", "EUR", "USD", "GBP", "CHF", "ISK"})
_YEAR = re.compile(r"(?:19|20)\d\d")
# A magnitude after a number ("$2M saved", "€49k", "3 million", "5 mn", "2 tusen"): a saving, a funding round or a
# market size, never the price. Words that only START like one ("/mo", "month", "minimum", "b2b") are not matched.
_MAGNITUDE = re.compile(r"\s?(?:k|m|b|bn|mn|mm|mrd|mio|tkr|mkr|mdr|milj|(?:million|miljon|milliard|miljard|billion"
                        r"|thousand|tusen|tusind|tuhat)\w*)(?![^\W_])", re.IGNORECASE)
_LEADING_ZERO = re.compile(r"0[0-9]")
MAX_PRICE_DIGITS = 7               # 9,999,999 is a price; eight digits or more is a phone or an ID number
# A bare "$" is the dollar of the page's region; where the peso or another dollar is written "$" and we have no
# rule, it is not read.
_DOLLAR_BY_REGION = {"US": "USD", "AU": "AUD", "CA": "CAD", "NZ": "NZD", "SG": "SGD", "MX": "MXN", "HK": "HKD"}
_OWN_DOLLAR = frozenset({"AR", "CL", "CO", "CU", "DO", "UY", "TW", "LR", "NA", "BS", "BB", "BZ", "BN", "FJ", "GY",
                         "JM", "KY", "SB", "SR", "TT", "ZW", "BM", "CV", "NI", "PH", "TO", "WS"})


@dataclass(frozen=True)
class _Price:
    code: str
    value: str
    detail: str = ""


def _digit(ch: str) -> bool:
    return len(ch) == 1 and "0" <= ch <= "9"


def _price_shaped(number: str) -> bool:
    """A number a price can be: at most ``MAX_PRICE_DIGITS`` digits, and no leading zero before another digit (a
    phone number, ``0701234567``, or a postal or personal number starts that way; a price writes ``0,99``)."""
    return (sum(c in "0123456789" for c in number) <= MAX_PRICE_DIGITS and not _LEADING_ZERO.match(number))


def _dash_is_kronor(text: str, start: int, end: int) -> bool:
    """``199:-`` (kronor) and not ``10:-)`` (a smiley), ``2:-(``, ``3:-x`` or ``4:-1`` (a ratio): what follows the dash
    is no letter, digit or opening bracket, and a closing bracket only closes one opened just before the number."""
    nxt = text[end:end + 1]
    if nxt.isalnum() or nxt == "(":
        return False
    return nxt != ")" or "(" in text[max(0, start - 24):start]


def _kr_hint(lang: str, region: str, address_country: str, tld: str) -> tuple[str, str]:
    """``(code, detail)`` for a bare "kr": the page language first, then the page's region tag, then the country
    the site's own ``Organization`` declares, then a country-code domain of the company's. "" when none says."""
    if lang in _KR_BY_LANG:
        return _KR_BY_LANG[lang], f"kr read as {_KR_BY_LANG[lang]} from the page language ({lang})"
    if region in _KR_BY_COUNTRY:
        return _KR_BY_COUNTRY[region], f"kr read as {_KR_BY_COUNTRY[region]} from the page region ({region})"
    if address_country in _KR_BY_COUNTRY:
        code = _KR_BY_COUNTRY[address_country]
        return code, f"kr read as {code} from the address the site declares ({address_country})"
    if tld.upper() in _KR_BY_COUNTRY:
        code = _KR_BY_COUNTRY[tld.upper()]
        return code, f"kr read as {code} from the company's domain (.{tld})"
    return "", ""


def _prices(text: str, page_lang: str, rules: Rules, page_region: str = "",
            kr: tuple[str, str] = ("", "")) -> tuple[list[_Price], int]:
    """``(prices, unresolved)``: the currency signs and codes standing next to a price-shaped number, and how many
    numbers stand next to a currency marker this reader cannot resolve (a "kr" no signal explains, ``¥``, ``lei``,
    ``PLN``, an unnamed dollar), which is not the same as no price. A sign alone ("we take € and $") is not a
    price; "kr" is SEK, NOK, DKK or ISK and is read only when ``kr`` (from :func:`_kr_hint`) says which; a bare
    "$" follows the page's region; a code touches its number or stands one space from it ("EUR 49", "49EUR",
    "EUR49" — never a year, "3D" or "7.4+"); a number of eight digits or more, or one that starts with a zero, is a
    phone or an ID number and is no price; a number followed by a magnitude ("$2M", "€49k", "3 million") is a saving
    or a funding round, not a price; ``199:-`` is kronor, ``10:-)`` is a smiley."""
    found: list[_Price] = []
    unresolved = 0
    if not text.isascii():
        text = unicodedata.normalize("NFKC", text)       # mathematical and fullwidth digits are digits
    for looked, m in enumerate(_PRICE_MARKER.finditer(text)):
        if len(found) >= MAX_PRICE_HITS_PER_PAGE or looked >= MAX_PRICE_MARKERS_PER_PAGE:
            break
        start, end = m.span()
        is_code = bool(m.group("code"))
        # A number must touch the marker (one space allowed) — checked by hand first, so a page of bare signs
        # costs one comparison per sign, not two regex searches.
        digit_after = _digit(text[end:end + 1]) or (text[end:end + 1] == " " and _digit(text[end + 1:end + 2]))
        digit_before = start > 0 and (_digit(text[start - 1])
                                      or (text[start - 1] == " " and start > 1 and _digit(text[start - 2])))
        if not (digit_after or digit_before):
            continue
        marker, detail, code, unknown = m.group(0), "", "", False
        if m.group("pre"):
            code = _DOLLARS[m.group("pre")]
        elif m.group("rs") or m.group("amb") or m.group("lei"):
            unknown = True                                # R$, ¥, 円, ₩, ₺, lei: a currency, but which one
        elif m.group("sym"):
            if marker == "$":
                if start > 0 and text[start - 1].isascii() and text[start - 1].isalpha():
                    unknown = True                        # Z$ and the like: not a dollar we can name
                elif page_region in _DOLLAR_BY_REGION:
                    code = _DOLLAR_BY_REGION[page_region]
                    if page_region != "US":
                        detail = f"$ read as {code} from the page region ({page_region})"
                elif page_region in _OWN_DOLLAR:
                    unknown = True
                else:
                    code = "USD"
            else:
                code = _SYMBOLS[marker]
        elif m.group("sign") or m.group("inr"):
            code = _SYMBOLS[marker]
        elif is_code:
            if marker in _TEXT_CODES and marker in rules.currencies:
                code = marker
            else:
                unknown = marker in rules.currencies      # PLN, PHP, COP: an ISO code, but no rule to read it
        elif m.group("kr"):
            code, detail = kr
            unknown = not code
        elif m.group("dash"):
            if not _dash_is_kronor(text, start, end):
                continue
            code, detail = "SEK", "an amount ending in :- is the Swedish way of writing kronor"
        if not code and not unknown:
            continue
        after = _NUM_AFTER.match(text, end) if digit_after else None
        before = _NUM_BEFORE.search(text, max(0, start - 24), start) if digit_before else None
        prefer_before = bool(m.group("kr") or m.group("dash") or is_code or m.group("lei") or m.group("amb"))
        order = (before, after) if prefer_before else (after, before)
        hit = next((h for h in order if h), None)
        if hit is None:
            continue
        number = hit.group(1).rstrip(".,'")
        if not _price_shaped(number):
            continue
        if hit is after and _MAGNITUDE.match(text, hit.end()):
            continue                                      # "$2M", "€49k", "3 million": not a price
        if is_code:
            if _YEAR.fullmatch(number):
                continue                                  # "2024 EUR figures": a year, not an amount
            if hit is after:
                nxt = text[hit.end():hit.end() + 1]
                if nxt.isalpha() or nxt == "+":
                    continue                              # "CAD 3D", "PHP 7.4+": a product or a version
        if unknown:
            unresolved += 1
            continue
        symbol_first = m.group("sym") or m.group("pre") or m.group("inr")
        if hit is before:
            value = f"{number}{marker}" if m.group("dash") else f"{number} {marker}"
        else:
            value = f"{marker}{number}" if symbol_first else f"{marker} {number}"
        found.append(_Price(code=code, value=value[:32], detail=detail))
    return found, unresolved


def _amount(value: Any) -> float:
    """A JSON-LD price as a positive, price-shaped number (:func:`_price_shaped`: at most seven digits before the
    decimals, no leading zero), else 0 — a 400-digit integer, NaN, text, a phone number written as a price."""
    if isinstance(value, bool):
        return 0.0
    if isinstance(value, (int, float)):
        try:
            amount = float(value)
        except (OverflowError, ValueError):
            return 0.0
    elif isinstance(value, str) and re.fullmatch(r"\s*[0-9]{1,9}(?:[.,][0-9]{1,4})?\s*", value):
        if not _price_shaped(value.strip().replace(",", ".").split(".")[0]):
            return 0.0
        amount = float(value.strip().replace(",", "."))
    else:
        return 0.0
    return amount if math.isfinite(amount) and 0 < amount < 10 ** MAX_PRICE_DIGITS else 0.0


# ── identity ─────────────────────────────────────────────────────────────────

_ORG_TYPES = frozenset({
    "Organization", "Corporation", "LocalBusiness", "OnlineStore", "OnlineBusiness", "ProfessionalService", "Store",
    "AutomotiveBusiness", "AutoRepair", "HomeAndConstructionBusiness", "GeneralContractor", "Electrician", "Plumber",
    "LegalService", "AccountingService", "FinancialService", "EmploymentAgency", "TravelAgency", "RealEstateAgent",
    "InsuranceAgency", "NewsMediaOrganization", "EducationalOrganization", "NGO", "SportsOrganization",
})
_NESTED_ORG_KEYS = ("publisher", "mainEntity", "provider")
_STRONG_KEYS = ("legalName", "vatID", "leiCode", "duns", "iso6523Code", "foundingDate")
_ORG_FIELDS = ("name", "legalName", "url", "sameAs", "foundingDate", "numberOfEmployees", "address", "vatID",
               "leiCode", "duns", "iso6523Code")

# Company-profile URLs, by host. Anything else in sameAs is dropped (Instagram, TikTok, Wikipedia: not on the
# list the brief allows).
_RESERVED_GITHUB = frozenset({"orgs", "features", "about", "pricing", "login", "join", "enterprise", "topics",
                              "sponsors", "marketplace", "explore", "settings", "site", "security", "collections",
                              "trending", "events", "apps", "customer-stories", "readme", "team", "home",
                              "contact", "new", "notifications", "search"})
_RESERVED_X = frozenset({"home", "intent", "share", "i", "search", "hashtag", "explore", "settings", "login",
                         "signup", "messages", "notifications", "tos", "privacy"})
_RESERVED_FACEBOOK = frozenset({"profile.php", "people", "pages", "groups", "events", "watch", "sharer",
                                "sharer.php", "share", "login", "home.php", "photo.php", "story.php",
                                "permalink.php", "marketplace", "gaming"})
_PERSON_SEGMENTS = frozenset({"in", "people", "person", "pub", "profile"})


@dataclass(frozen=True)
class _Owner:
    """What a profile handle is weighed against: the company's own words and the run's names."""

    anchors: frozenset[str]                               # what a handle may be made of
    vouched: frozenset[str]                               # the words no name test weighs: allow + declared names
    known: frozenset[str]
    allow: frozenset[str]
    filler: frozenset[str]


def _profile_shape(url: str, host: str) -> tuple[str, str]:
    """``(normalised URL template, handle)`` of a company-profile URL shape, or ``("", "")``."""
    segments = [seg for seg in urlsplit(url).path.split("/") if seg]
    if any(seg.lower() in _PERSON_SEGMENTS for seg in segments):
        return "", ""
    if re.fullmatch(r"(?:www\.|[a-z]{2,3}\.)?linkedin\.com", host):
        if len(segments) == 2 and segments[0].lower() == "company" and re.fullmatch(r"[\w\-.%]{1,100}", segments[1]):
            return f"https://{host}/company/{{}}", segments[1]
    elif host in ("www.crunchbase.com", "crunchbase.com"):
        if len(segments) == 2 and segments[0] == "organization" and re.fullmatch(r"[\w\-]{1,100}", segments[1]):
            return "https://www.crunchbase.com/organization/{}", segments[1]
    elif host in ("github.com", "www.github.com"):
        if (len(segments) == 1 and segments[0].lower() not in _RESERVED_GITHUB
                and re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})", segments[0])):
            return "https://github.com/{}", segments[0]
    elif host in ("x.com", "www.x.com", "mobile.x.com", "twitter.com", "www.twitter.com", "mobile.twitter.com"):
        if (len(segments) == 1 and segments[0].lower() not in _RESERVED_X
                and re.fullmatch(r"[A-Za-z0-9_]{1,15}", segments[0])):
            return f"https://{host.split('.')[-2]}.com/{{}}", segments[0]
    elif host in ("www.facebook.com", "facebook.com", "m.facebook.com"):
        if (len(segments) == 1 and segments[0].lower() not in _RESERVED_FACEBOOK
                and re.fullmatch(r"[A-Za-z0-9.\-]{2,80}", segments[0])):
            return "https://www.facebook.com/{}", segments[0]
    elif host in ("www.youtube.com", "youtube.com", "m.youtube.com"):
        # A @handle only: a channel/UC… id names nothing, so it can never be matched to the company.
        if len(segments) == 1 and re.fullmatch(r"@[A-Za-z0-9._\-]{3,30}", segments[0]):
            return "https://www.youtube.com/@{}", segments[0][1:]
    return "", ""


def _profile_url(raw: Any, owner: _Owner) -> str:
    """A ``sameAs`` URL kept only when it is a company-profile shape AND its handle is the company's own:
    made of the company's words, and not a person's name. Handles are case-folded (every one of these platforms
    reads them without case), so ``x.com/Acme`` and ``x.com/acme`` are one profile. "" otherwise."""
    if not isinstance(raw, str):
        return ""
    s = raw.strip()
    if not s or len(s) > MAX_URL_CHARS or _unsafe(s):
        return ""
    url, host = _http_url(s)
    if not url or urlsplit(url).port is not None:
        return ""
    template, handle = _profile_shape(url, host)
    if not template:
        return ""
    if "%" in handle or not handle.isascii():
        return ""                                          # an escape (%00, a bidi override) or a look-alike letter
    words = _fold_words(handle)
    if not words or _names_someone(words, owner.known, owner.vouched):
        return ""                                          # a person's handle: the founder's own X or GitHub
    if not _made_of("".join(words), owner.anchors, owner.filler):
        return ""                                          # not the company's: someone's, a partner's, a typo
    out = template.format(handle.lower())
    if namesafe.safe_url(out, owner.known, owner.allow) != out:
        return ""                                          # the handle carries a name the run has seen
    return out


MAX_SAME_AS_EXAMINED = 3 * MAX_SAME_AS    # ``sameAs`` items weighed per company (each costs a name test)


def _same_as(value: Any, owner: _Owner) -> list[str]:
    raw = value if isinstance(value, list) else [value]
    out: list[str] = []
    for item in raw[:MAX_SAME_AS_EXAMINED]:
        url = _profile_url(item, owner)
        if url and url not in out:
            out.append(url)
            if len(out) >= MAX_SAME_AS:
                break
    return out


def _wikidata(value: Any) -> WikidataRef | None:
    """The first Wikidata item in ``sameAs``, kept apart from the profiles and labelled unverified."""
    for item in (value if isinstance(value, list) else [value])[:MAX_LIST_ITEMS]:
        if not isinstance(item, str) or len(item) > MAX_URL_CHARS or _unsafe(item):
            continue
        url, host = _http_url(item.strip())
        if host not in ("www.wikidata.org", "wikidata.org", "m.wikidata.org"):
            continue
        segments = [seg for seg in urlsplit(url).path.split("/") if seg]
        if len(segments) == 2 and segments[0] in ("wiki", "entity") and re.fullmatch(r"Q[1-9][0-9]{0,11}", segments[1]):
            return WikidataRef(qid=segments[1])
    return None


_EPOCH_DAYS = frozenset({date(1970, 1, 1), date(1969, 12, 31)})     # the zero timestamp, east and west of Greenwich


def _founding(value: Any) -> str:
    """A founding date that has already happened (a day of slack for time zones); the zero timestamp many CMSs
    print (1970-01-01, or 1969-12-31 in a western time zone) is a placeholder, not a date."""
    if isinstance(value, list):
        value = next((v for v in value if isinstance(v, (str, int, dict))), None)
    if isinstance(value, dict):
        value = value.get("@value")                           # a typed JSON-LD value: {"@value": "2014"}
    if isinstance(value, bool):
        return ""
    if isinstance(value, int):
        value = str(value)
    if not isinstance(value, str):
        return ""
    value = unicodedata.normalize("NFKC", value)
    m = re.fullmatch(r"\s*([0-9]{4})(?:-([0-9]{2})(?:-([0-9]{2}))?)?(?:[T ][0-9:.+\-Z]{0,20})?\s*", value)
    if not m:
        return ""
    latest = date.today() + timedelta(days=1)
    year = int(m.group(1))
    if not 1600 <= year <= latest.year:
        return ""
    try:
        if m.group(3):
            day = date(year, int(m.group(2)), int(m.group(3)))
            return "" if day > latest or day in _EPOCH_DAYS else day.isoformat()
        if m.group(2):
            month = date(year, int(m.group(2)), 1).month
            return "" if (year, month) > (latest.year, latest.month) else f"{year:04d}-{month:02d}"
    except ValueError:
        return ""
    return f"{year:04d}"


def _count(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, str) and re.fullmatch(r"\s*\d{1,7}\s*", value):
        value = int(value)
    return value if isinstance(value, int) and 0 < value < 10_000_000 else None


def _headcount(value: Any) -> Headcount | None:
    exact = low = high = None
    if isinstance(value, dict):
        exact, low, high = _count(value.get("value")), _count(value.get("minValue")), _count(value.get("maxValue"))
    elif isinstance(value, str) and (m := re.fullmatch(r"\s*(\d{1,7})\s*[-–]\s*(\d{1,7})\s*", value)):
        low, high = _count(m.group(1)), _count(m.group(2))
    else:
        exact = _count(value)
    if low is not None and high is not None and low > high:
        return None
    if exact is None and low is None and high is None:
        return None
    return Headcount(value=exact, min=low, max=high)


def _country(value: Any, rules: Rules) -> str:
    if isinstance(value, dict):
        value = value.get("name") or value.get("@id") or ""
    text = _first_str(value)
    if not text or _unsafe(text):
        return ""
    if len(text) == 2 and text.upper() in rules.countries:
        return text.upper()
    return rules.country_names.get(" ".join(text.split()).casefold(), "")


def _address(value: Any, rules: Rules, allow: frozenset[str], known: frozenset[str]) -> tuple[str, str]:
    if isinstance(value, list):
        value = next((v for v in value if isinstance(v, (dict, str))), None)
    if isinstance(value, str):
        return _country(value.rsplit(",", 1)[-1], rules), ""
    if not isinstance(value, dict):
        return "", ""
    return (_country(value.get("addressCountry"), rules),
            _locality(value.get("addressLocality"), allow, known))


def _ascii_id(value: Any) -> str:
    """An identifier's text with compatibility forms folded (fullwidth digits are digits), or "" when anything
    non-ASCII is left: ``\\d`` reads Arabic-Indic digits too, and an identifier check must see what a reader sees."""
    text = str(value) if isinstance(value, int) and not isinstance(value, bool) else _first_str(value)
    text = unicodedata.normalize("NFKC", text)
    return text if text.isascii() else ""


# A VAT id is kept only when its BODY has the shape of a legal entity's number — for every country that is kept at
# all. Where a sole trader's VAT id IS a personal number — Sweden (personnummer), Czechia (rodné číslo), Spain
# (DNI/NIE), Portugal, Bulgaria (EGN), Latvia (personas kods), Romania (the CNP, 13 digits) — only the legal-entity
# form passes; where a personal number has a different length from a company's — Denmark (CPR 10 digits, CVR 8),
# Norway (fødselsnummer 11, org.nr 9), Finland (henkilötunnus, Y-tunnus 8), Poland (PESEL 11, NIP 10), Germany
# (Steuer-ID 11, USt-IdNr 9), Hungary (adóazonosító 10, adószám 8), Lithuania (asmens kodas 11, PVM 9) — the length
# decides. Where the two cannot be told apart — Ireland (PPSN), the Netherlands (the BSN in pre-2020 numbers),
# Croatia (OIB), Greece (AFM), Slovakia, Cyprus — and outside this table, nothing is kept. Last, for the countries
# whose shape is only a length, a body that STARTS with a date (YYYYMMDD, DDMMYY) is refused: it is a birth date in
# front of a serial number (a 12-digit UK number "19850312 1234", a French key + SIREN "15" + "038512345").
_VAT_SHAPES: dict[str, Callable[[str], bool]] = {
    "SE": lambda b: bool(re.fullmatch(r"[0-9]{10}01", b)) and valid_orgnr(b[:10]),
    "CZ": lambda b: bool(re.fullmatch(r"[0-9]{8}", b)),                       # IČO; 9-10 digits: a birth number
    "ES": lambda b: bool(re.fullmatch(r"[ABCDEFGHJNPQRSUVW][0-9]{7}[0-9A-J]", b)),   # a company's letter first
    "PT": lambda b: bool(re.fullmatch(r"[569][0-9]{8}", b)),                  # 1-3: a person's NIF
    "BG": lambda b: bool(re.fullmatch(r"[0-9]{9}", b)),                       # 10 digits: an EGN
    "LV": lambda b: bool(re.fullmatch(r"[45][0-9]{10}", b)),                  # 0-3: a personas kods
    "IT": lambda b: bool(re.fullmatch(r"[0-9]{11}", b)),                      # never a codice fiscale
    "AT": lambda b: bool(re.fullmatch(r"U[0-9]{8}", b)),
    "BE": lambda b: bool(re.fullmatch(r"0[0-9]{9}", b)),
    "CH": lambda b: bool(re.fullmatch(r"E[0-9]{9}(?:MWST|TVA|IVA)?", b)),
    "DE": lambda b: bool(re.fullmatch(r"[0-9]{9}", b)),
    "DK": lambda b: bool(re.fullmatch(r"[0-9]{8}", b)),
    "EE": lambda b: bool(re.fullmatch(r"[0-9]{9}", b)),
    "FI": lambda b: bool(re.fullmatch(r"[0-9]{8}", b)),
    "FR": lambda b: bool(re.fullmatch(r"[0-9A-Z]{2}[0-9]{9}", b)),
    "GB": lambda b: bool(re.fullmatch(r"[0-9]{9}(?:[0-9]{3})?", b)),
    "HU": lambda b: bool(re.fullmatch(r"[0-9]{8}", b)),
    "LT": lambda b: bool(re.fullmatch(r"[0-9]{9}", b)),
    "LU": lambda b: bool(re.fullmatch(r"[0-9]{8}", b)),
    "MT": lambda b: bool(re.fullmatch(r"[0-9]{8}", b)),
    "NO": lambda b: bool(re.fullmatch(r"[0-9]{9}(?:MVA)?", b)),
    "PL": lambda b: bool(re.fullmatch(r"[0-9]{10}", b)),
    "RO": lambda b: bool(re.fullmatch(r"[0-9]{2,9}", b)),                     # a 10-digit CIF exists, but is refused:
    "SI": lambda b: bool(re.fullmatch(r"[0-9]{8}", b)),                       # the shape of a Danish CPR
    "XI": lambda b: bool(re.fullmatch(r"[0-9]{9}(?:[0-9]{3})?", b)),
}
_VAT_OWN_SHAPE = frozenset({"SE", "CZ", "ES", "PT", "BG", "LV", "IT"})   # shapes that already exclude a personal number
_BIRTH_DATE_LEAD = re.compile(r"(?:(?:19|20)[0-9]{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12][0-9]|3[01])"
                              r"|(?:0[1-9]|[12][0-9]|3[01])(?:0[1-9]|1[0-2])[0-9]{2})")


def _vat(value: Any) -> str:
    text = re.sub(r"[\s.\-]", "", _ascii_id(value)).upper()
    if not re.fullmatch(r"[A-Z]{2}[0-9A-Z]{2,14}", text) or sum(c in "0123456789" for c in text) < 2:
        return ""
    country, body = text[:2], text[2:]
    check = _VAT_SHAPES.get(country)
    if check is None or not check(body):
        return ""
    if country not in _VAT_OWN_SHAPE and _BIRTH_DATE_LEAD.match(body.lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ")):
        return ""
    return text


def _lei(value: Any) -> str:
    text = re.sub(r"\s", "", _ascii_id(value)).upper()
    if not re.fullmatch(r"[A-Z0-9]{18}[0-9]{2}", text):
        return ""
    return text if int("".join(str(int(c, 36)) for c in text)) % 97 == 1 else ""       # ISO 17442 check digits


def _duns(value: Any) -> str:
    text = re.sub(r"[\s\-]", "", _ascii_id(value))
    return text if re.fullmatch(r"[0-9]{9}", text) else ""


# ISO 6523 schemes (Peppol ICDs) that number legal entities only, each with its shape. Any other scheme — the
# Icelandic kennitala (0196), the Italian codice fiscale (0210, 9907), which also number people — is refused.
_ICD_CHECKS: dict[str, Callable[[str], bool]] = {
    "0007": lambda i: bool(re.fullmatch(r"[0-9]{10}", i)) and valid_orgnr(i),                 # SE organisationsnr
    "9955": lambda i: bool(re.fullmatch(r"SE[0-9]{10}01", i)) and valid_orgnr(i[2:12]),       # SE VAT
    "0060": lambda i: bool(re.fullmatch(r"[0-9]{9}", i)),                                     # DUNS
    "0088": lambda i: bool(re.fullmatch(r"[0-9]{13}", i)),                                    # GS1 GLN
    "0192": lambda i: bool(re.fullmatch(r"[0-9]{9}", i)),                                     # NO org.nr
    "0184": lambda i: bool(re.fullmatch(r"[0-9]{8}", i)),                                     # DK CVR
    "0212": lambda i: bool(re.fullmatch(r"[0-9]{8}", i)),                                     # FI Y-tunnus
    "0213": lambda i: bool(re.fullmatch(r"FI[0-9]{8}", i)),                                   # FI VAT
    "0199": lambda i: _lei(i) == i,                                                           # LEI
}


def _iso6523(value: Any) -> str:
    m = re.fullmatch(r"([0-9]{4}):([A-Za-z0-9.\- ]{1,40})", _ascii_id(value))
    if not m:
        return ""
    icd, ident = m.group(1), re.sub(r"[.\-\s]", "", m.group(2)).upper()
    check = _ICD_CHECKS.get(icd)
    return f"{icd}:{ident}" if check is not None and ident and check(ident) else ""


@dataclass
class _Candidate:
    node: dict[str, Any]
    page_url: str
    fetched_at: str
    key: str                                               # the node's resolved @id, or its folded name
    nested: bool = False                                   # found under publisher / mainEntity / provider


def _node_hosts(node: dict[str, Any], page_url: str) -> list[str]:
    hosts = []
    for field in ("url", "@id"):
        raw = _first_str(node.get(field))
        if raw:
            _url, host = _http_url(raw, page_url)
            if host:
                hosts.append(host)
    return hosts


def _org_nodes(nodes: list[dict[str, Any]], limit: int) -> list[tuple[dict[str, Any], bool]]:
    """``(node, nested)`` for the organisation nodes at the top of the page's JSON-LD, and one level down under
    ``publisher`` / ``mainEntity`` / ``provider`` (a WebSite's publisher is usually the company). At most
    ``limit``."""
    found: list[tuple[dict[str, Any], bool]] = []
    for node in nodes:
        if len(found) >= limit:
            break
        if _types(node) & _ORG_TYPES:
            found.append((node, False))
        for key in _NESTED_ORG_KEYS:
            child = node.get(key)
            for c in (child if isinstance(child, list) else [child])[:limit]:
                if isinstance(c, dict) and _types(c) & _ORG_TYPES:
                    found.append((c, True))
    return found[:limit]


def _is_home(page_url: str, rules: Rules) -> bool:
    """The site's front page: the root, or the root of one language (``/sv/``). A page with no URL counts."""
    segments = [seg for seg in urlsplit(page_url).path.split("/") if seg] if page_url else []
    return not segments or (len(segments) == 1 and _is_lang_segment(segments[0], rules))


def _candidates(nodes: list[dict[str, Any]], page_url: str, fetched_at: str, domain: str,
                own: Iterable[str] = (), limit: int = MAX_ORG_CANDIDATES_PER_PAGE,
                rules: Rules | None = None) -> list[_Candidate]:
    """The organisation nodes that may be the company. A node whose ``url`` / ``@id`` names another domain is a
    customer, partner or parent. A node that names NO domain is taken only when it stands at the top of the home
    page: nested under a page's ``publisher`` or ``mainEntity`` it is whoever the page says published it, and on an
    inner page it is as likely a partner (review F5)."""
    out = []
    ours = tuple(own) or (domain,)
    rules = rules or load_rules()
    for node, nested in _org_nodes(nodes, limit):
        hosts = _node_hosts(node, page_url)
        if hosts and not any(_on_any(h, ours) or _sibling(h, domain) for h in hosts):
            continue                                       # a customer, partner or parent: not this company
        if not hosts and (nested or not _is_home(page_url, rules)):
            continue
        raw_id = _first_str(node.get("@id"))
        key = _http_url(raw_id, page_url)[0] if raw_id else ""
        if not key:
            name = _first_str(node.get("legalName")) or _first_str(node.get("name"))
            key = "name:" + " ".join(name.split()).casefold()
        out.append(_Candidate(node=node, page_url=page_url, fetched_at=fetched_at, key=key, nested=nested))
    return out


def _on_domain_node(c: _Candidate, ours: tuple[str, ...]) -> bool:
    return any(_on_any(h, ours) for h in _node_hosts(c.node, c.page_url))


def _score(c: _Candidate, own: Iterable[str]) -> int:
    """A node on the company's own domain outranks one that names none; the strong keys (a legal name, a VAT id)
    break a tie only for a node on the domain: a hostless partner node stuffed with them must not win."""
    on_domain = _on_domain_node(c, tuple(own))
    return (2 if on_domain else 0) + (1 if on_domain and any(k in c.node for k in _STRONG_KEYS) else 0)


def _build_org(cands: list[_Candidate], domain: str, rules: Rules, allow: frozenset[str],
               known: frozenset[str], own: Iterable[str] = (), company_name: str = "") -> OrgDecl | None:
    if not cands:
        return None
    ours = tuple(own) or (domain,)
    if any(_on_domain_node(c, ours) for c in cands):
        cands = [c for c in cands if _node_hosts(c.node, c.page_url)]   # a hostless node yields to one that names us
    best = max(cands, key=lambda c: _score(c, ours))      # max keeps the first of equals: page order wins
    node = dict(best.node)
    if best.key not in ("", "name:"):
        for other in cands:
            if other is not best and other.key == best.key:
                for field in _ORG_FIELDS:
                    if field not in node and field in other.node:
                        node[field] = other.node[field]
    declared = _first_str(node.get("url"))
    url, host = _http_url(declared, best.page_url) if declared else ("", "")   # no url declared: none (not the page's)
    if url and _person_url(url, rules):
        url = ""                                           # a relative or escaped url that resolves to a person page
    country, locality = _address(node.get("address"), rules, allow, known)
    name = _decl_text(node.get("name"), allow, known, MAX_NAME_CHARS)
    legal_name = _decl_text(node.get("legalName"), allow, known, MAX_NAME_CHARS)
    engine_name = _decl_text(company_name, allow, known, MAX_NAME_CHARS)
    anchors, words = _anchors(domain, (name, legal_name, engine_name))
    owner = _Owner(anchors=anchors, vouched=allow | words, known=known, allow=allow, filler=rules.handle_filler)
    org = OrgDecl(
        name=name, legal_name=legal_name,
        url=_public_url(url, known, allow, ours) if url and (_on_any(host, ours) or _sibling(host, domain)) else "",
        same_as=_same_as(node.get("sameAs"), owner),
        wikidata=_wikidata(node.get("sameAs")),
        founding_date=_founding(node.get("foundingDate")),
        number_of_employees=_headcount(node.get("numberOfEmployees")),
        country=country, locality=locality,
        vat_id=_vat(node.get("vatID")), lei_code=_lei(node.get("leiCode")), duns=_duns(node.get("duns")),
        iso6523=_iso6523(node.get("iso6523Code")),
        schema_types=sorted(_types(node) & _ORG_TYPES),
        source_url=_public_url(best.page_url, known, allow, ours) if best.page_url else "",
        fetched_at=best.fetched_at)
    facts = (org.name, org.legal_name, org.url, org.same_as, org.wikidata, org.founding_date,
             org.number_of_employees, org.country, org.locality, org.vat_id, org.lei_code, org.duns, org.iso6523)
    return org if any(facts) else None


def org_from_jsonld(nodes: list[dict], *, company_domain: str, page_url: str = "",
                    allow: frozenset[str] = frozenset(),
                    known: set[str] | frozenset[str] = frozenset(), company_name: str = "") -> OrgDecl | None:
    """The company's own ``Organization`` among ``nodes`` (as :func:`parse_jsonld` returns them), or None. A node
    whose ``url`` / ``@id`` names another domain is a customer or partner and is never taken for the company; a
    node that names no domain is taken only from the top of the home page (``page_url`` empty counts as home).
    ``company_name`` is the name the engine knows the company by: with the domain and the declared names it anchors
    a ``sameAs`` handle."""
    try:
        domain = _norm_domain(company_domain)
        rules = load_rules()
        budget = _Budget(MAX_JSONLD_VALUES_PER_PAGE)
        cleaned = [n for n in (_clean(x, 1, JSONLD_MAX_DEPTH, rules, budget)
                               for x in list(nodes or [])[:MAX_JSONLD_NODES]) if isinstance(n, dict)]
        return _build_org(_candidates(cleaned, page_url, "", domain), domain, rules, _names(allow),
                          freeze_names(known), company_name=company_name if isinstance(company_name, str) else "")
    except Exception as exc:
        log.info("sitefacts org skipped: %s", type(exc).__name__)
        return None


# ── putting it together ──────────────────────────────────────────────────────


class _Facts:
    """Per-code accumulation of one kind of fact, with capped, de-duplicated evidence. Evidence rows are built
    only while there is room for them: a site listing 200 locales on 40 pages costs no 8,000 rows."""

    def __init__(self, limit: int) -> None:
        self.limit = limit                                   # distinct codes kept while reading
        self.bases: dict[str, set[str]] = {}
        self.evidence: dict[str, list[FactEvidence]] = {}
        self.seen: dict[str, set[tuple[str, str, str]]] = {}
        self.count: dict[str, int] = {}
        self.pricing: set[str] = set()

    def add(self, code: str, basis: str, make: Callable[[], FactEvidence], key: tuple[str, str, str], *,
            on_pricing: bool = False) -> None:
        if code not in self.bases and len(self.bases) >= self.limit:
            return
        self.bases.setdefault(code, set()).add(basis)
        self.count[code] = self.count.get(code, 0) + 1
        if on_pricing:
            self.pricing.add(code)
        rows, seen = self.evidence.setdefault(code, []), self.seen.setdefault(code, set())
        if len(rows) < MAX_EVIDENCE and key not in seen:
            seen.add(key)
            rows.append(make())

    def locales(self, limit: int, keep: Callable[[set[str]], bool] = lambda _b: True) -> list[LocaleFact]:
        order = sorted(c for c in self.bases if keep(self.bases[c]))
        return [LocaleFact(code=c, bases=sorted(self.bases[c]), evidence=self.evidence[c])  # type: ignore[arg-type]
                for c in order[:limit]]

    def currencies(self) -> list[CurrencyFact]:
        order = sorted(self.bases, key=lambda c: (-self.count[c], c))
        return [CurrencyFact(code=c, count=self.count[c], on_pricing_page=c in self.pricing,
                             bases=sorted(self.bases[c]), evidence=self.evidence[c])  # type: ignore[arg-type]
                for c in order[:MAX_CURRENCIES]]


def _page_url(page: Any) -> str:
    final = getattr(page, "final_url", "") or getattr(page, "url", "")
    return final if isinstance(final, str) else ""


_LEADING = re.compile(r"[\W_]*")
_CLAUSE_END = (":", "–", "—", "-", "|", "·", "•", "/", "›", "»", "→", ">")
_CLAUSE_OPEN = (":", "–", "—", "-", "|", "·", "•", "/", ",", "(", "[", "…")
_TAIL_WORD = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)?")
MAX_LABEL_WORDS = 4                # a label before a clause ("Fiktivia Pro: book a demo")
MAX_CLAUSE_WORDS = 8               # what may follow a dash or a comma after the phrase ("no credit card needed")
MAX_TAIL_WORDS = 3                 # what may follow the phrase directly ("today", "with us", "for free")


def _short_tail(tail: str, rules: Rules) -> bool:
    """What follows a CTA phrase in a button: nothing, an arrow or a "!", a dash or comma clause ("– no credit card"),
    a parenthesis, or up to three of Phiuto's own closing words ("now", "today", "with us"). Anything else — "Sign up
    flow redesign", "Get started with our 10 favourite recipes", "Sign up with Stripe" — makes it a title or a
    different action."""
    rest = tail.strip().rstrip(" !.…»›→>")
    if not rest:
        return True
    if rest.startswith(_CLAUSE_OPEN):
        return len(rest.split()) <= MAX_CLAUSE_WORDS
    words = _TAIL_WORD.findall(rest)
    return (len(words) <= MAX_TAIL_WORDS and not any(c.isdigit() for c in rest)
            and all(w in rules.cta_tail_words for w in words))


def _href_is_no_motion(href: str, rules: Rules) -> bool:
    """A link to a newsletter, a jobs or careers or blog page, or a social, app-store or recruiting host: its text
    may say "Sign up" or "Contact sales" and still not be the company's way of selling."""
    target = _url_text(href).strip()
    if not target or len(target) > MAX_URL_CHARS * 2:
        return False
    try:
        parts = urlsplit(target)
    except ValueError:
        return False
    if parts.scheme.lower() in ("http", "https") or target.startswith("//"):
        host = _host(target if parts.scheme else "https:" + target)
        if host and any(_on_domain(host, d) for d in rules.cta_not_a_motion_hosts):
            return True
    return bool(set(_WORDS.findall(_fold_path(parts.path))) & rules.cta_not_a_motion_path_tokens)


def _motion_hits(ctas: list[_Cta], matchers: _Matchers, rules: Rules) -> list[tuple[str, str]]:
    """The table phrases a button or link text IS: the phrase is the whole text, or opens it and is followed only by
    an arrow, a dash or comma clause, or a few closing words (:func:`_short_tail`), or opens a clause after a short
    label ("Fiktivia Pro: book a demo"). A phrase inside a sentence or a title ("How to book a demo", "Why buy now",
    "Don't book a demo yet", "Sign up flow redesign") is not a button, and a text of more than a button's words is a
    card. A link into a newsletter, jobs, careers or blog path, or to a social, app-store or recruiting host, is
    skipped whatever it says. A button in a form is read for the sales-led phrases only ("Request a demo": a demo
    form), and for the self-serve ones only when the same form asks for a password (a real sign-up form: a
    newsletter's "Sign up" asks for an e-mail address and nothing else)."""
    hits: list[tuple[str, str]] = []
    for cta in ctas:
        text = _norm_phrase(cta.text)
        if (not text or len(text) > MAX_CTA_CHARS or len(text.split()) > MAX_CTA_WORDS
                or matchers.not_a_motion.search(text)):
            continue
        if cta.href and _href_is_no_motion(cta.href, rules):
            continue
        lead = _LEADING.match(text).end()                    # type: ignore[union-attr]
        for kind, pattern in matchers.kinds.items():
            if cta.mode == "form" and kind != "sales_led":
                continue
            for m in pattern.finditer(text):
                head = text[:m.start()].split()
                opens = m.start() <= lead
                label = (bool(head) and text[:m.start()].rstrip().endswith(_CLAUSE_END)
                         and len(head) <= MAX_LABEL_WORDS
                         and _norm_phrase(head[0]).strip(":") not in rules.cta_lead_words_not_a_label)
                if (opens or label) and _short_tail(text[m.end():], rules):
                    hits.append((kind, m.group(0)))
    return hits


def _names(value: Any) -> frozenset[str]:
    """``allow`` as namesafe takes it; None or a stray type is "none"."""
    if isinstance(value, (set, frozenset, list, tuple)):
        return frozenset(v for v in value if isinstance(v, str))
    return frozenset()


def extract(pages: Iterable[Any], company_domain: str, allow: frozenset[str] = frozenset(),
            known: set[str] | frozenset[str] = frozenset(), *, company_name: str = "") -> SiteFacts:
    """Markets, languages, currencies, motion, public pricing and declared identity from ``pages`` (gateway
    ``FetchResult``s the run already holds). Only a page that fetched ``ok`` and whose final URL is on
    ``company_domain`` (or a subdomain of it), or on the brand's sibling domain (``fiktivia.se`` redirecting to
    ``www.fiktivia.com``), counts; a person page is not read, and a page fetched twice under one URL is read once. Pass
    the domain the engine actually read (``registrable_domain(company.website)``, not the stored candidate domain): a
    home page that redirected to another brand's domain is ignored, on purpose. ``allow`` / ``known`` are handed to namesafe for
    every string that leaves; ``known`` may be a set frozen once by :func:`freeze_names` and passed to every call
    of a pass. ``company_name`` is the name the engine knows the company by: it anchors a ``sameAs`` handle beside
    the domain and the declared names (the caller's allow-set does not: it also holds the seller and the
    competitors). Never raises; never makes a request."""
    domain = _norm_domain(company_domain)
    try:
        return _extract(pages, domain, _names(allow), freeze_names(known),
                        company_name if isinstance(company_name, str) else "")
    except Exception as exc:
        log.info("sitefacts skipped: %s", type(exc).__name__)
        return SiteFacts(company_domain=domain)


MAX_WORKERS = 2                    # threads of the module's own pool (see extract_async)
_POOL: ThreadPoolExecutor | None = None
_POOL_LOCK = threading.Lock()


def _pool() -> ThreadPoolExecutor:
    global _POOL
    with _POOL_LOCK:
        if _POOL is None:
            _POOL = ThreadPoolExecutor(max_workers=MAX_WORKERS, thread_name_prefix="phiuto-sitefacts")
        return _POOL


async def extract_async(pages: Iterable[Any], company_domain: str, allow: frozenset[str] = frozenset(),
                        known: set[str] | frozenset[str] = frozenset(), *, company_name: str = "") -> SiteFacts:
    """:func:`extract` off the event loop: parsing a large page is CPU work. It runs on the module's own small
    pool, not the loop's default executor: a caller's deadline returns at once but cannot stop a thread, and a
    call still running must not hold a worker the store or the live view is waiting for. A call cancelled while
    queued never starts. Never raises (a cancellation still propagates, so a caller's deadline works)."""
    try:
        job = functools.partial(extract, list(pages), company_domain, _names(allow), freeze_names(known),
                                company_name=company_name)
        return await asyncio.get_running_loop().run_in_executor(_pool(), job)
    except Exception as exc:
        log.info("sitefacts skipped: %s", type(exc).__name__)
        return SiteFacts(company_domain=_norm_domain(company_domain))


def scrub(site: SiteFacts | None, allow: frozenset[str] = frozenset(),
          known: set[str] | frozenset[str] = frozenset(), *, company_name: str = "") -> SiteFacts | None:
    """``site`` with every string that came from a page held again to the run's names AS THEY STAND NOW.

    :func:`extract` checks each string against the names the run knew at that moment; ``known`` only grows (a card
    grid on a LATER company's page names a colleague), so the engine's snapshot pass runs this over what it stored
    (progress Ruling 47, "once more over everything this result stores"). A new name withholds ``org.name`` /
    ``legal_name`` / ``locality`` and every evidence ``value`` whole, cuts a URL to its host, and drops a
    ``same_as`` profile whose handle names someone; a ``pricing_url`` that is no longer a pricing path is emptied.
    Facts, counts and Phiuto's own sentences are untouched. Returns a new object, never changes ``site``; anything
    that is not a :class:`SiteFacts`, or any failure, gives ``None`` / an empty result — it fails closed.

    Pass ``known`` through :func:`freeze_names` ONCE per snapshot pass and hand the same object to every lead's
    call: the copy and hash of a big set are paid once and what one call worked out the next reuses. A lead need
    only be scrubbed again when the run's names have grown since its last scrub."""
    if site is None or not isinstance(site, SiteFacts):
        return None
    try:
        return _scrub(site, _names(allow), freeze_names(known), company_name if isinstance(company_name, str) else "")
    except Exception as exc:
        log.info("sitefacts scrub skipped: %s", type(exc).__name__)
        return SiteFacts(company_domain=site.company_domain)


def _scrub(site: SiteFacts, allow: frozenset[str], known: frozenset[str], company_name: str = "") -> SiteFacts:
    rules = load_rules()
    domains = (site.company_domain,) if site.company_domain else ()

    def url(value: str) -> str:
        return _public_url(value, known, allow, domains) if value else ""

    def text(value: str) -> str:
        return _screen(namesafe.safe_text(value, allow, known), allow, known) if value else ""

    def rows(evidence: list[FactEvidence]) -> list[FactEvidence]:
        return [e.model_copy(update={"url": url(e.url), "value": text(e.value)}) for e in evidence]

    def locales(facts: list[LocaleFact]) -> list[LocaleFact]:
        return [f.model_copy(update={"evidence": rows(f.evidence)}) for f in facts]

    org = None
    if site.org is not None:
        o = site.org
        name, legal_name = text(o.name), text(o.legal_name)
        anchors, words = _anchors(site.company_domain, (name, legal_name, _decl_text(company_name, allow, known,
                                                                                     MAX_NAME_CHARS)))
        owner = _Owner(anchors=anchors, vouched=allow | words, known=known, allow=allow, filler=rules.handle_filler)
        org = o.model_copy(update={
            "name": name, "legal_name": legal_name, "locality": text(o.locality), "url": url(o.url),
            "source_url": url(o.source_url), "same_as": [u for u in (_profile_url(s, owner) for s in o.same_as) if u]})
        facts = (org.name, org.legal_name, org.url, org.same_as, org.wikidata, org.founding_date,
                 org.number_of_employees, org.country, org.locality, org.vat_id, org.lei_code, org.duns, org.iso6523)
        org = org if any(facts) else None
    pricing_url = url(site.pricing_url)
    if pricing_url and not _is_pricing_path(urlsplit(pricing_url).path, rules):
        pricing_url = ""
    return site.model_copy(update={
        "org": org, "markets": locales(site.markets), "page_locales": locales(site.page_locales),
        "languages": locales(site.languages), "pricing_url": pricing_url,
        "currencies": [c.model_copy(update={"evidence": rows(c.evidence)}) for c in site.currencies],
        "motion_evidence": [m.model_copy(update={"url": url(m.url)}) for m in site.motion_evidence],
        "pricing_evidence": rows(site.pricing_evidence)})


# Offers under these are not the company's price list: a ticket, a course, a book, a film, a recipe, a job.
_NON_PRODUCT_TYPES = frozenset({"course", "courseinstance", "book", "audiobook", "ebook", "movie", "musicalbum",
                                "musicrecording", "recipe", "jobposting", "ticket", "trip", "flight", "festival",
                                "hackathon", "donateaction", "tvseries", "podcastseries", "hotelroom",
                                "lodgingreservation", "eventreservation"})
# What an offer may hang under to count as the company's own pricing on a page that is not a pricing page.
_PRODUCT_TYPES = frozenset({"softwareapplication", "webapplication", "mobileapplication", "service", "product",
                            "productgroup", "productmodel", "individualproduct", "someproducts", "software"})


def _offered_types(offer: dict[str, Any]) -> frozenset[str]:
    """The (lower-cased) ``@type``s of what an offer is FOR: its ``itemOffered`` (a shop's Offer for a Product)."""
    item = offer.get("itemOffered")
    items = item if isinstance(item, list) else [item]
    return frozenset(t.casefold() for i in items[:MAX_EVIDENCE * 4] if isinstance(i, dict) for t in _types(i))


def _non_product(types: frozenset[str]) -> bool:
    return any(t in _NON_PRODUCT_TYPES or t.endswith("event") for t in types)


def _offers(nodes: list[dict[str, Any]]) -> Iterator[tuple[dict[str, Any], frozenset[str]]]:
    """Every JSON-LD object, with the (lower-cased) ``@type``s of all the objects above it."""
    stack: list[tuple[Any, frozenset[str]]] = [(n, frozenset()) for n in reversed(nodes)]
    visited = 0
    while stack and visited < MAX_WALK:
        value, above = stack.pop()
        visited += 1
        if isinstance(value, dict):
            yield value, above
            own = frozenset(t.casefold() for t in _types(value))
            inner = above | own if own else above
            stack.extend((v, inner) for v in reversed(list(value.values())))
        elif isinstance(value, list):
            stack.extend((v, above) for v in reversed(value))


def _declared_country(nodes: list[dict[str, Any]], page_url: str, domain: str, own: Iterable[str],
                      rules: Rules) -> str:
    """The country the company's own ``Organization`` on this page declares in its address: a top-level node that
    names no other domain (also on an inner page: it is only a hint at which krona "kr" is, not the company's
    identity), or a nested one that names ours."""
    ours = tuple(own) or (domain,)
    for node, nested in _org_nodes(nodes, MAX_ORG_CANDIDATES_PER_PAGE):
        hosts = _node_hosts(node, page_url)
        if hosts and not any(_on_any(h, ours) or _sibling(h, domain) for h in hosts):
            continue                                       # a customer, partner or parent
        if nested and not hosts:
            continue
        address = node.get("address")
        if isinstance(address, list):
            address = next((a for a in address if isinstance(a, (dict, str))), None)
        if isinstance(address, dict):
            country = _country(address.get("addressCountry"), rules)
        elif isinstance(address, str):
            country = _country(address.rsplit(",", 1)[-1], rules)
        else:
            country = ""
        if country:
            return country
    return ""


def _tld_country(domain: str, rules: Rules) -> tuple[str, str]:
    """``(ISO country, tld)`` of a country-code domain (``acme.se`` → ``("SE", "se")``, ``acme.com.br`` → ``BR``),
    or ``("", "")``: ``.com``, ``.eu`` and the country codes brands use as suffixes (``.io``, ``.ai``, ``.tv``,
    ``.co``, ``.me``) name no country."""
    tld = domain.rsplit(".", 1)[-1].casefold() if domain else ""
    if len(tld) == 2 and tld not in rules.tld_not_a_country and tld.upper() in rules.countries:
        return tld.upper(), tld
    return "", ""


def _extract(pages: Iterable[Any], domain: str, allow: frozenset[str], known: frozenset[str],
             company_name: str = "") -> SiteFacts:
    rules = load_rules()
    matchers = _matchers(rules)
    read = ignored = 0
    events_left, chars_left = MAX_EVENTS_PER_CALL, MAX_CHARS_PER_CALL
    values_left = MAX_JSONLD_VALUES_PER_CALL
    own = [domain]                     # the company's domain, then each sibling domain one of its pages sits on
    locales, languages, currencies = _Facts(MAX_MARKETS * 2), _Facts(MAX_LANGUAGES * 2), _Facts(MAX_CURRENCIES * 4)
    motion: dict[str, list[MotionEvidence]] = {"self_serve": [], "sales_led": []}
    candidates: list[_Candidate] = []
    pricing_read = False                                    # a pricing page was read (whatever its URL shows)
    pricing_unread = False                                  # ... and a price on it was in a notation not read
    pricing_pages: list[str] = []                           # their public URLs, when still a pricing path
    link_seen: set[str] = set()
    pages_seen: set[str] = set()                            # host + path + query of every page read: one read each
    pricing_links: list[tuple[int, str]] = []               # (path length, absolute URL), at most MAX_PRICING_LINKS
    pricing_evidence: list[FactEvidence] = []
    first_read: tuple[str, str] | None = None               # (public URL, fetched_at) of the first page read
    json_memo: dict[str, bool] = {}                         # JSON-LD strings already judged, shared by the pages
    tld_country, tld = _tld_country(domain, rules)

    for page in pages:
        url = _page_url(page)
        html = getattr(page, "html", "")
        page_url, host = _http_url(url) if url else ("", "")
        on_own = _on_any(host, own)
        sibling = not on_own and _sibling(host, domain)
        eligible = (getattr(page, "outcome", "") == "ok" and isinstance(html, str) and bool(html)
                    and (on_own or sibling) and not _person_path(urlsplit(page_url).path, rules))
        parts = urlsplit(page_url) if page_url else None
        seen_key = f"{host}{parts.path}?{parts.query}" if parts else ""
        if (not eligible or seen_key in pages_seen or read >= MAX_PAGES or events_left <= 0 or chars_left <= 0):
            ignored += 1                                    # a page fetched twice under one URL is read once
            continue
        pages_seen.add(seen_key)
        read += 1
        if sibling:
            own.append(registrable_domain(host))
        try:
            fetched_at = str(getattr(page, "fetched_at", "") or "")
            shown = _public_url(page_url, known, allow, own)
            if first_read is None:
                first_read = (shown, fetched_at)
            chunk = html[:min(MAX_HTML_CHARS, chars_left)]
            chars_left -= len(chunk)
            scan = _scan(chunk, page_url, max_events=min(MAX_EVENTS_PER_PAGE, events_left),
                         link_hint=matchers.pricing_hint)
            events_left -= scan.events
            path = urlsplit(page_url).path
            is_pricing = _is_pricing_path(path, rules)

            def ev(basis: str, value: str = "", detail: str = "") -> Callable[[], FactEvidence]:
                return lambda: FactEvidence(url=shown, basis=basis,  # type: ignore[arg-type]
                                            value=_screen(namesafe.safe_text(value, allow, known), allow, known),
                                            detail=detail, fetched_at=fetched_at)

            # JSON-LD first: its Organization address is one of the signals that says which krona "kr" is
            budget = _Budget(min(MAX_JSONLD_VALUES_PER_PAGE, values_left), json_memo)
            nodes = _nodes_from_blocks(scan.blocks, JSONLD_MAX_DEPTH, rules, budget)
            values_left -= min(MAX_JSONLD_VALUES_PER_PAGE, values_left) - max(budget.left, 0)
            room = MAX_ORG_CANDIDATES - len(candidates)
            if room > 0:
                candidates.extend(_candidates(nodes, page_url, fetched_at, domain, own,
                                              min(room, MAX_ORG_CANDIDATES_PER_PAGE), rules))

            # languages and markets
            for raw_tag, href in scan.alternates:
                alt_url, alt_host = _http_url(href, scan.base) if href.strip() else ("", "")
                if not alt_url:
                    continue
                if _on_any(alt_host, own):
                    detail = ""
                elif _sibling(alt_host, domain):
                    detail = _sibling_detail(alt_host, rules)
                else:
                    continue                               # another company's domain: not a market of this one
                lang, country, tag = _parse_tag(raw_tag, rules)
                if lang:
                    languages.add(lang, "hreflang", ev("hreflang", tag, detail), (shown, "hreflang", tag))
                if country:
                    locales.add(country, "hreflang", ev("hreflang", tag, detail), (shown, "hreflang", tag))
            lang, country, tag = _parse_tag(scan.lang, rules)
            page_lang, page_region = lang, country
            if lang:
                languages.add(lang, "html_lang", ev("html_lang", tag), (shown, "html_lang", tag))
            if country:
                locales.add(country, "html_lang", ev("html_lang", tag), (shown, "html_lang", tag))
            for raw in scan.og_locales:
                lang, country, tag = _parse_tag(raw, rules)
                page_lang, page_region = page_lang or lang, page_region or country
                if lang:
                    languages.add(lang, "og_locale", ev("og_locale", tag), (shown, "og_locale", tag))
                if country:
                    locales.add(country, "og_locale", ev("og_locale", tag), (shown, "og_locale", tag))

            # currencies seen next to a number
            kr = _kr_hint(page_lang, page_region, _declared_country(nodes, page_url, domain, own, rules), tld)
            prices, unresolved = _prices(scan.text, page_lang, rules, page_region, kr)
            for price in prices:
                currencies.add(price.code, "price_on_page", ev("price_on_page", price.value, price.detail),
                               (shown, "price_on_page", price.value), on_pricing=is_pricing)
            if is_pricing:
                pricing_read = True
                pricing_unread = pricing_unread or unresolved > 0
                if _is_pricing_path(urlsplit(shown).path, rules):
                    pricing_pages.append(shown)
                if prices:
                    pricing_evidence.append(ev("pricing_page", prices[0].value)())

            # JSON-LD offers: currencies, and a price under the company's own product, service or software
            offer_seen = False
            for node, above in _offers(nodes):
                code = _first_str(node.get("priceCurrency")).upper()
                if code not in rules.currencies:
                    continue
                above = above | _offered_types(node)
                if _non_product(above):
                    continue
                currencies.add(code, "jsonld_price_currency", ev("jsonld_price_currency", code),
                               (shown, "jsonld_price_currency", code), on_pricing=is_pricing)
                price_value = node.get("price") if _amount(node.get("price")) > 0 else node.get("lowPrice")
                if (not offer_seen and _amount(price_value) > 0
                        and (is_pricing or above & _PRODUCT_TYPES)):
                    offer_seen = True
                    pricing_evidence.append(ev("jsonld_offer", f"{str(price_value).strip()[:16]} {code}")())

            # motion
            for kind, phrase in _motion_hits(scan.ctas, matchers, rules):
                rows = motion[kind]
                if _screen(phrase, allow, known) != phrase:
                    continue                               # a table phrase never differs; if one did, nothing is shown
                if len(rows) < MAX_MOTION_EVIDENCE and not any(r.phrase == phrase and r.url == shown for r in rows):
                    rows.append(MotionEvidence(kind=kind, phrase=phrase,  # type: ignore[arg-type]
                                               lang=matchers.langs.get((kind, phrase), ""), url=shown))

            # the pricing page, when only linked: distinct candidates now, name checks only for the one shown
            for href in scan.links:
                if len(pricing_links) >= MAX_PRICING_LINKS:
                    break
                link, link_host = _http_url(href, scan.base)
                if not link or not _on_any(link_host, own):
                    continue
                link_path = urlsplit(link).path
                key = f"{link_host}{link_path}"
                if key in link_seen:
                    continue
                link_seen.add(key)
                if _is_pricing_path(link_path, rules) and not _person_path(link_path, rules):
                    pricing_links.append((len(link_path), link))
        except Exception as exc:
            log.info("sitefacts page skipped: %s", type(exc).__name__)

    if tld_country and first_read is not None:
        shown, fetched_at = first_read
        locales.add(tld_country, "tld",
                    lambda: FactEvidence(url=shown, basis="tld", value=f".{tld}", fetched_at=fetched_at,
                                         detail=f"the company's own domain ends in .{tld}"),
                    (shown, "tld", tld))

    self_serve, sales_led = bool(motion["self_serve"]), bool(motion["sales_led"])
    verdict: Motion = ("mixed" if self_serve and sales_led else "self_serve" if self_serve
                       else "sales_led" if sales_led else "unknown")
    evidence: list[FactEvidence] = []
    for row in pricing_evidence:
        if not any((r.url, r.basis) == (row.url, row.basis) for r in evidence) and len(evidence) < MAX_EVIDENCE:
            evidence.append(row)
    # The pricing page to show: one whose prices were read, else the first read, else the shortest link to one —
    # each only while its public form is still a pricing path (never the bare home page).
    priced = [r.url for r in evidence if r.basis == "pricing_page" and _is_pricing_path(urlsplit(r.url).path, rules)]
    pricing_url = priced[0] if priced else pricing_pages[0] if pricing_pages else ""
    if not pricing_url:
        for _length, link in sorted(pricing_links):
            public = _public_url(link, known, allow, own)
            if public and _is_pricing_path(urlsplit(public).path, rules):
                pricing_url = public
                break
    # True: a price was read. False: a pricing page was read and shows no number beside any currency marker. None:
    # nothing was checked, or the page shows a number beside a marker this reader cannot resolve (a "kr" no signal
    # explains, "¥", "PLN"): unknown, never "no prices".
    has_public: bool | None = True if evidence else (False if pricing_read and not pricing_unread else None)
    return SiteFacts(
        company_domain=domain, pages_read=read, pages_ignored=ignored,
        org=_build_org(candidates, domain, rules, allow, known, own, company_name),
        markets=locales.locales(MAX_MARKETS, lambda b: "hreflang" in b),
        page_locales=locales.locales(MAX_PAGE_LOCALES, lambda b: "hreflang" not in b),
        languages=languages.locales(MAX_LANGUAGES), currencies=currencies.currencies(), motion=verdict,
        motion_evidence=motion["self_serve"] + motion["sales_led"],
        has_public_pricing=has_public, pricing_url=pricing_url,
        pricing_page_read=pricing_read, pricing_evidence=evidence)


__all__ = [
    "BASIS", "JSONLD_MAX_BYTES", "JSONLD_MAX_DEPTH", "LANE", "MAX_CHARS_PER_CALL", "MAX_CTAS_PER_PAGE",
    "MAX_CURRENCIES", "MAX_EVENTS_PER_CALL", "MAX_EVENTS_PER_PAGE", "MAX_EVIDENCE", "MAX_HTML_CHARS",
    "MAX_JSONLD_BLOCKS", "MAX_LANGUAGES", "MAX_MARKETS", "MAX_MOTION_EVIDENCE", "MAX_PAGES", "MAX_SAME_AS",
    "MAX_SAME_AS_EXAMINED", "MAX_WORKERS", "SITEFACTS_HOSTS", "CurrencyFact", "FactEvidence", "Headcount",
    "LocaleFact", "MotionEvidence", "OrgDecl", "Rules", "SiteFacts", "WikidataRef", "extract", "extract_async",
    "freeze_names", "load_rules", "org_from_jsonld", "parse_jsonld", "scrub",
]
