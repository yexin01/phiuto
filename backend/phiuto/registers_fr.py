"""France for the discovery ladder: DINUM's keyless **API Recherche d'entreprises** — the search behind
annuaire-entreprises.data.gouv.fr — as a :class:`~phiuto.registers.Register`, plus a Wikidata bridge for
the one thing that register does not hold: a website, and then only as a CANDIDATE to confirm.

What it adds is what every register adds (see :mod:`phiuto.registers`): the companies that **exist** in an
industry class and a head-count band, with a total, the same list on every run, for free. France's register
is the Sirene base, and this API filters it server-side by NAF code, INSEE head-count band, legal form and
administrative state, 25 rows a page.

Source and terms
================

* ``GET https://recherche-entreprises.api.gouv.fr/search`` — keyless; "at most 7 requests a second per IP
  address" (plus a per-ASN limit), HTTP 429 with ``Retry-After`` above it; ``per_page`` at most 25.
* Licence: the data.gouv.fr record of the API sets none; the base it serves (INSEE Sirene) is published under
  the **Licence Ouverte / Etalab 2.0** — reuse, commercial included, with attribution. Treated as that, and
  credited as the Annuaire des Entreprises (INSEE Sirene) on every row. An ADR should confirm it.
* Websites: Wikidata (CC0), ``wdt:P1616`` (SIREN) → ``wdt:P856`` (official website), one batched SPARQL per page.

Verified against the live endpoints on 2026-09-29 (23 GETs in two sessions, UA ``phiuto-dev-verification/0.1``)
===============================================================================================================

The last three were this module itself, through ``ApiClient``: ``count`` and ``enumerate`` (NACE 62.01, 100-249
staff) agreed on the total, the page held 25 commercial companies, one SPARQL batch filled some websites.

* The answer is ``{results[], total_results, page, per_page, total_pages}``; the row and ``siege`` keys are the
  ones recorded in ``tests/fixtures/extras/registers_fr/``.
* ``activite_principale`` takes **NAF rév. 2 subclasses only** (``62.01Z``). A class without its letter
  (``62.01``) and a NAF 2025 code (``62.10Y``) both answer HTTP 400 — whose message lists the 732 valid codes,
  now ``data/registers_fr_codes.json``. Rows ALSO carry ``activite_principale_naf25`` (``62.10Y``), which the
  filter does not take. So a NACE Rev. 2.1 class number that NAF rév. 2 does not have (``62.10``) counts
  **zero** here and the ladder drops it. A number that BOTH revisions use, with different meanings (``63.91``:
  news agencies in rév. 2, web search portals in Rev. 2.1), would enumerate the other revision's industry, so
  :func:`naf_codes` maps the numbers in the table's ``rev21_reused`` list to nothing — a list that is Phiuto's
  own reading of the two nomenclatures, not checked against Eurostat's correspondence table. An explicit NAF
  rév. 2 subclass (``63.91Z``) would still be taken, but ONLY for a direct caller: the discovery ladder reduces
  every code to its 4-digit class before any register sees it, so through the ladder France reads NOTHING for
  those 20 class numbers until revision-tagged codes land (INTEGRATION §1i).
* ``nature_juridique`` takes 4-digit INSEE codes only (``57`` is a 400 listing the 260 valid ones); a list of
  them filters server-side. Every one of the 81 asked for is in that list, which is recorded in
  ``tests/fixtures/extras/registers_fr/nature_juridique_accepted.json`` (a test derives the table from it). The
  list holds neither ``5498`` (SARL unipersonnelle) nor ``5720`` (SAS à associé unique): the filter cannot ask for
  them, and whether the API files an EURL / SASU under ``5499`` / ``5710`` or under its own code was not verified.
* ``tranche_effectif_salarie`` codes ``NN, 00 … 53`` (a 400 on ``99`` lists them).
* ``minimal=true`` without ``include``: no ``siege``, ``dirigeants``, ``finances`` or ``complements`` at all;
  ``include=siege`` adds the head office and still no ``dirigeants``.
* ``page * per_page`` may not exceed 10 000 (a 400 beyond), and ``total_results`` stops at **10 000** — a floor,
  not a count, which :meth:`RechercheEntreprises.count` flags and, where it can, makes exact over disjoint cells.
* The SPARQL bridge answered in about a second with ``{head, results: {bindings: [{siren, site}]}}``. The
  ``?item`` column it now also selects follows the W3C SPARQL JSON results format; it was not re-fetched live.

NOT verified live: a 429 (documented by the API; ``ApiClient`` does not expose ``Retry-After``, so one retry
after a fixed pause is all this does); the exact shape of a sole-trader row and of a ``statut_diffusion``
``P`` row (deliberately not fetched — the first is a person's record; the fixtures are synthetic); the
``annuaire-entreprises.data.gouv.fr/entreprise/{siren}`` page pattern (not an API host, not fetched).

Personal data
=============

A French register row can be a **person**: an *entrepreneur individuel* is filed under his or her own name,
a practitioner's own company (SELARL, SELAS, SPFPL …) and a partnership (SNC, SCS, SCA, SLP) are usually named
after the people in them, and the API's ``dirigeants`` carries directors' names, birth month and nationality. So:

* the request asks for the 81 legal forms in the table only — never ``1000``, never a practitioner's company —
  active only, with ``minimal=true`` (no ``dirigeants``) and ``include=siege`` only, and never uses ``q`` or any of
  the API's person parameters: this module cannot look anybody up;
* the answer is checked again row by row: the legal form (the only gate for a sole trader — the request never
  includes ``complements``), ``statut_diffusion`` (a company that asked not to be published is left out), and the
  name itself. For a partnership AND for ``3120`` (a foreign company registered at the RCS, which can be a foreign
  sole trader): a given name beside a surname in EITHER order ("MARIE DURAND", "DURAND MARIE" — the given names
  namesafe lacks come from ``data/registers_fr_names.json``), an initial before a surname ("J. DUPONT"), a title
  before a name ("Docteur", "Maître", "M."), a family firm's "Frères", "Fils", "& Cie". A partnership ALSO fails
  closed: it is kept only when its name holds a business or place word ("pharmacie", "garage", "gare") and at most
  one bare proper noun, so "SNC DUPONT", "SNC ALTEXIA" and "DUPONT ET MOREAU" go (a false drop, on purpose): a
  partnership named after its partners never leaves. Residual: one surname beside a business word ("SNC GARAGE
  DUPONT") passes;
* ``people_free=True`` (a visitor run) applies the person test to EVERY legal form: a SARL "JEAN DUPONT CONSEIL"
  is a company in law and a person to a reader. Run-specific, so applied after the shared cache;
* only company-level fields are read; the cache holds the reduced rows, never the raw answer, and REBUILDS each
  row from validated fields on the way out (the URL from the SIREN, the band from its code, the register and
  licence from this class); a dropped row's SIREN is never sent to Wikidata;
* a website is only ever an origin (``https://host/``) read from an ORIGIN or a language root: a URL path can
  carry a name (Ruling 47(e)) or be another company's page. A host shaped like a person's name — in one label
  ("anna-exempel.fr"), across labels ("jean.dupont.fr"), surname first or as an initial ("dupont-jean.fr",
  "j-dupont.fr") — or carrying a name the run knows is refused, unless it is the company's own name.

Names: a register's legal name IS the company (Ruling 47(d) keeps register titles as company data; Ruling 61
takes a register origin as proof of a company), so the capitalised-run test of :mod:`phiuto.namesafe` — which
would blank every two-word company name — is not applied to a capital company's name in a default run. What is
applied to every row, per run and after the shared cache: a word of a name the run already knows as a person's
(``known``) withholds the row, and blanks the commune; and in a ``people_free`` run, the person test.

The final review (2026-09-30, C1, C2 and MINOR) found that a name and a commune got control-character cleanup and nothing
else, and that the shared name and contact screens read a text as its bytes stand. So the shared second screen
(:func:`phiuto.extras_types.screen_text`, which reads every twin of a text: hyphen, underscore, camel case, spaced-out
letters, invisible characters, leet, nicknames, initials, escaped, spaced and spelled-out contact details) is applied IN
ADDITION to everything above, never instead of it — and, because :func:`_text` deletes what the screen would need to see,
at the register's own spelling as well as at the cleaned one:

* every run, at the source (``_hit`` and the cache rebuild): a legal name or commune that carries a contact detail (an
  e-mail address, a phone number, a link to a profile, an active scheme) is not a register's — the row is dropped, the
  commune blanked. A name or commune that reads as an instruction to a model ONLY through characters :func:`_text`
  deletes (Unicode tag characters spell ASCII) is hostile: the row is dropped, the commune blanked. A commune that reads
  as an instruction is blanked, and so is one that is not shaped like a commune's label (letters, spaces, hyphens,
  apostrophes: no digits, brackets or slashes, no capital inside a word, no word spelled a letter at a time). A legal name
  that reads as an instruction in plain sight stays the register's spelling in a default run (Ruling 47(d): a register
  title is company data, and the operator sees it in their own run; a test pins that) and never reaches a template;
* ``people_free=True``, per run and after the shared cache (:meth:`RechercheEntreprises._apply_run`, not ``_hit``: the
  rule must not reach the cache): the row is also withheld when its name reads as a person's under any twin, or as an
  instruction; the commune is blanked when it reads as a person, a company (a legal-form word), an instruction, or fails
  the second screen. ``allow`` and ``known`` are the caller's: the register's own words are NOT vouched for here. A cost,
  accepted: a commune named for a saint and a place ("Saint-Jean-de-Luz") reads as a name and loses its town in a visitor
  run (the company keeps its row);
* a website is refused when the URL as written, or once percent-decoded (twice), holds whitespace or a control character
  (``%20``, ``%09``, ``%0a``, ``%00``), and when its host words read as a name under any twin.

Residuals of the second screen, inherited and documented in :mod:`phiuto.extras_types`: a surname alone ("DUPONT SAS"), a
name with an unlisted given name and no role word ("ZOLTAN VARGA LOGICIELS"), and an all-capitals name glued by an
invisible character or written a letter at a time ("ANDERS<ZWNJ>KARLSSON"): no reader sees a name there.

Websites: Wikidata is open to anyone's edit, so its P856 is never the company's website here. It travels as
:attr:`FranceHit.website_hint`, a candidate for the ladder to confirm by the SIREN printed on the site — after its
own domain guesses — and only when exactly ONE item claims the SIREN, on ONE registrable domain, that domain shares
a distinctive word with the company's legal name, and it is not shaped like a person's. The map is cached for hours
(:data:`WD_CACHE_HOURS`), never a week, and never when the answer was cut at the query's LIMIT; a Wikidata that
fails once is not asked again in the same run.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from . import namesafe, untrusted
from .apiclient import ApiClient, ApiUnavailable, expected_shape
from .extras_types import SourceRow, contact_shaped, name_shaped, screen_text
from .llm import BudgetExceeded
from .models import registrable_domain
from .urls import isolated_site
from .registers import RegisterHit, RegisterPage, RegisterQuery, _Cached, nace_class
from .store import Store

log = logging.getLogger("phiuto.registers_fr")

SEARCH_URL = "https://recherche-entreprises.api.gouv.fr/search"
WD_SPARQL = "https://query.wikidata.org/sparql"
ANNUAIRE_URL = "https://annuaire-entreprises.data.gouv.fr/entreprise/{siren}"
FR_HOSTS = frozenset({"recherche-entreprises.api.gouv.fr", "query.wikidata.org"})
CODES_PATH = Path(__file__).parent / "data" / "registers_fr_codes.json"
NAMES_PATH = Path(__file__).parent / "data" / "registers_fr_names.json"
LANE = "registers"

# ── caps: every one is a module constant, and every one is tested ────────────
PER_PAGE = 25                 # the API's own maximum, and the constant page size the ladder's paging needs
MAX_PAGE = 400                # 0-based pages below this: page * per_page <= 10 000 (a 400 beyond, live)
TOTAL_CAP = 10_000            # the API stops COUNTING here (total_results 10000, live): a floor, not a total
MAX_COUNT_CELLS = 12          # (subclass x band) cells one capped count may be split into …
MAX_SPLIT_CALLS = 24          # … and the split requests one adapter (one run) may spend in all
MAX_NAF_CODES = 40            # NAF subclasses in one request (a NACE class has at most six)
MAX_SEARCH_CALLS = 120        # search requests per adapter, i.e. per run (Sources is built once per run)
MAX_WIKIDATA_CALLS = 40       # SPARQL requests per adapter, i.e. per run
MAX_SIRENS = 50               # SIRENs in one SPARQL batch
MAX_BINDINGS = MAX_SIRENS * 4  # the SPARQL LIMIT; an answer that reaches it may be cut, so it proves nothing
MAX_DEPTH = 16                # JSON nesting read at all; a real answer is 4 deep
MAX_NODES = 50_000            # JSON values walked at all; a real page holds about 2 000
MAX_NAME = 160                # characters; a longer "name" is not a register's
MAX_CITY = 80
MAX_URL = 300
MAX_SIZE = 10_000_000         # an ICP head count is clamped here (the top INSEE band is 10 000+)
MAX_SOURCE_ROWS = 600         # provenance rows one adapter keeps until drained
SEARCH_TIMEOUT_S = 15.0       # per read (httpx) …
SEARCH_DEADLINE_S = 20.0      # … and for the whole exchange once it is SENT: a trickling upstream cannot hold a call
WD_TIMEOUT_S = 12.0           # the public query service answers in 1-4 s or not at all (registers.py)
WD_DEADLINE_S = 15.0
QUEUE_ALLOWANCE_S = 30.0      # the most a request may wait in ApiClient's process-wide spacing queue
RETRY_429_S = 1.0             # one retry after this pause; ApiClient does not expose Retry-After
CACHE_DAYS = 7                # coupled to store._REGISTER_CACHE_DAYS, like registers._CACHE_DAYS
WD_CACHE_HOURS = 6            # Wikidata is open to anyone's edit: its website map is trusted for hours, never a week
MIN_YEAR = 2009               # the oldest reference year a register row may claim
_WD_CACHE = "register://fr-wikidata?v=2&sirens="    # v2: item-checked maps; the tie-broken v1 maps are never read

_SIREN = re.compile(r"[0-9]{9}")                      # ASCII only: "\d" also takes fullwidth and Arabic digits
_NAF_IN = re.compile(r"([0-9]{2})\.?([0-9]{2})([A-Z])")
_NAF_OUT = re.compile(r"[0-9]{2}\.[0-9]{2}[A-Z]")
_YEAR = re.compile(r"[0-9]{4}")
_UPDATED = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(?:[T ][0-9:.+Z\-]{0,40})?")
_ARRONDISSEMENT = re.compile(r"[ \-]+[0-9]{1,2}\s*(?:er|e|eme|ème|ere|ère|re|è)?(?:\s+arrondissement)?\s*\Z", re.I)
_TOKEN = re.compile(r"([^\W\d_]+)(['’]?)")            # a word, and whether an apostrophe follows it (L'ile: an elision)
_ITEM = re.compile(r"https?://www\.wikidata\.org/entity/Q[1-9][0-9]{0,11}")
_SCHEME = re.compile(r"[a-z][a-z0-9+.\-]*:")
_HTTP = re.compile(r"(https?)://", re.I)
_HOST = re.compile(r"(?=.{4,253}\Z)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+(?:[a-z]{2,63}|xn--[a-z0-9-]{1,59})")
# The paths at which a site is still ITSELF: its root, a language root, an index page — never a page about
# something (a person, a subsidiary on its parent's site, a profile on a platform).
_ROOT_PATH = re.compile(r"/*(?:[a-z]{2}(?:[-_][a-z]{2})?/*)?"
                        r"(?:(?:index|default|accueil|home)(?:\.(?:html?|php|aspx?|jsp))?/*)?", re.I)
_PARTS = re.compile("['’\\-‐]")          # what joins the parts of one word (namesafe's own rule)
_CATEGORIES = frozenset({"PME", "ETI", "GE"})
# A "website" on one of these is a profile, a listing, an encyclopaedia entry or somebody's hosted page — never
# the company's own site. Covers gateway.DENY_HOSTS and seed._NOT_A_COMPANY_SITE (a test keeps it so) without
# importing the gateway or the paid seeder into a register adapter.
_NOT_A_COMPANY_SITE = frozenset({
    # gateway.DENY_HOSTS
    "linkedin.com", "facebook.com", "instagram.com", "x.com", "twitter.com", "tiktok.com", "threads.net",
    "snapchat.com", "pinterest.com", "reddit.com",
    # seed._NOT_A_COMPANY_SITE
    "wikipedia.org", "allabolag.se", "proff.se", "ratsit.se", "hitta.se", "eniro.se", "bolagsfakta.se",
    "crunchbase.com", "g2.com", "capterra.com", "trustpilot.com", "glassdoor.com", "indeed.com", "bloomberg.com",
    "reuters.com", "medium.com", "github.com", "youtube.com", "google.com", "apple.com", "yelp.com", "clutch.co",
    "kompass.com", "europages.com", "dnb.com", "zoominfo.com", "rocketreach.co", "apollo.io", "owler.com",
    "pitchbook.com", "cbinsights.com", "f6s.com", "breakit.se", "di.se", "mynewsdesk.com", "cision.com",
    "prnewswire.com", "sedoparking.com", "sedo.com", "dan.com", "afternic.com", "hugedomains.com", "bodis.com",
    "parkingcrew.net", "parklogic.com", "above.com", "undeveloped.com", "domainmarket.com", "buydomains.com",
    # encyclopaedias, French registers and directories, job and practitioner platforms
    "wikidata.org", "wikimedia.org", "gouv.fr", "societe.com", "pappers.fr", "verif.com", "infogreffe.fr",
    "pagesjaunes.fr", "manageo.fr", "corporama.com", "societeinfo.com", "europages.fr", "europages.de",
    "europages.co.uk", "welcometothejungle.com", "hellowork.com", "apec.fr", "francetravail.fr", "indeed.fr",
    "malt.fr", "malt.com", "doctolib.fr",
    # profiles, link pages and hosted sites anyone can open under any name
    "bsky.app", "linktr.ee", "about.me", "xing.com", "viadeo.com", "mastodon.social", "substack.com",
    "tumblr.com", "google.fr", "github.io", "gitlab.io", "wordpress.com", "wixsite.com", "blogspot.com",
    "blogspot.fr", "over-blog.com", "e-monsite.com", "jimdofree.com", "jimdo.com", "webnode.fr", "webnode.com",
    "weebly.com", "squarespace.com", "business.site", "site123.me", "netlify.app", "vercel.app", "pages.dev",
    "herokuapp.com", "pagesperso-orange.fr", "wanadoo.fr",
})
# French ISPs whose SUBDOMAINS were subscribers' personal pages ("acme-sas.free.fr"); the ISP's own apex stays.
_PERSONAL_PAGES = frozenset({"free.fr", "sfr.fr", "orange.fr", "laposte.net", "neuf.fr", "club-internet.fr",
                             "aliceadsl.fr", "numericable.fr", "bbox.fr"})
# Characters that RENDER as a space: written as one, so the name check and the reader see the same words
# (namesafe.clean's rule for zero-width spaces; the Hangul fillers and the braille blank look like a space too).
_BLANK = frozenset("​⁠﻿ᅟᅠㅤﾠ⠀")
# Marks that render as nothing and are not letters: deleted (combining grapheme joiner, Khmer inherent vowels,
# Mongolian and Unicode variation selectors). Format characters (bidi controls, joiners) go by their category.
_INVISIBLE = frozenset("͏឴឵᠋᠌᠍᠏") | frozenset(map(chr, range(0xFE00, 0xFE10)))
# Code points Unicode makes default-ignorable whether or not a character is assigned there (category "Cn", so the
# category test below misses them): U+2065, U+FFF0-FFF8 and all of U+E0000-E0FFF (the tags and the variation-selector
# supplement plus the unassigned rest). Left in, "DUP<U+2065>ONT" reads as a different word from "DUPONT" to the
# known-name check and as the same one to a reader.
_UNASSIGNED_IGNORABLE = ((0x2065, 0x2065), (0xFFF0, 0xFFF8), (0xE0000, 0xE0FFF))
_DROPPED_CATEGORIES = frozenset({"Cc", "Cf", "Co", "Cs"})
# A name that names its owners (the forms in the table's person_test_forms): a title before a name, or a family
# firm's words — on top of the given-name-beside-a-surname test, which reads either order (_person_named).
_TITLES = frozenset({"docteur", "dr", "maitre", "me", "madame", "monsieur", "m", "mme", "mlle", "mademoiselle",
                     "professeur", "veuve", "vve"})
_FAMILY = frozenset({"freres", "fils", "soeurs", "cie", "associes", "heritiers", "consorts", "gendre", "gendres",
                     "neveu", "neveux", "famille", "epoux"})


# ── the code tables ──────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Codes:
    naf: frozenset[str]                               # NAF rév. 2 subclasses the API accepts
    by_class: dict[str, tuple[str, ...]]              # NACE class "6201" → ("62.01Z",)
    legal_forms: tuple[str, ...]                      # INSEE catégories juridiques asked for
    person_test_forms: frozenset[str]                 # …of which a row is kept only when its NAME is no person's
    closed_forms: frozenset[str]                      # …of which the partnerships FAIL CLOSED (see _unattributable)
    rev21_reused: frozenset[str]                      # class numbers with another meaning in NACE Rev. 2.1
    tranches: dict[str, tuple[int, int | None]]       # INSEE band code → (min, max); None = open-ended
    version: str


@lru_cache(maxsize=1)
def codes(path: Path = CODES_PATH) -> Codes:
    data = json.loads(path.read_text(encoding="utf-8"))
    naf = tuple(str(c) for c in data["naf_rev2"])
    by_class: dict[str, list[str]] = {}
    for code in naf:
        by_class.setdefault(code[:2] + code[3:5], []).append(code)
    return Codes(naf=frozenset(naf), by_class={k: tuple(v) for k, v in by_class.items()},
                 legal_forms=tuple(str(c) for c in data["legal_forms"]),
                 person_test_forms=frozenset(str(c) for c in data["person_test_forms"]),
                 closed_forms=frozenset(str(c) for c in data["closed_forms"]),
                 rev21_reused=frozenset(str(c) for c in data["rev21_reused"]["classes"]),
                 tranches={str(k): (int(v[0]), None if v[1] is None else int(v[1]))
                           for k, v in data["tranches"].items()},
                 version=str(data["version"]))


@dataclass(frozen=True)
class Names:
    given: frozenset[str]        # French given names (folded), on top of namesafe's own list
    common: frozenset[str]       # the business and place words a trade name is made of
    generic: frozenset[str]      # words that tie a website to no company in particular
    stop: frozenset[str]         # French function words
    forms: frozenset[str]        # legal forms, French and foreign


@lru_cache(maxsize=1)
def names(path: Path = NAMES_PATH) -> Names:
    data = json.loads(path.read_text(encoding="utf-8"))

    def folded(key: str) -> frozenset[str]:
        return frozenset(namesafe.fold(str(w)) for w in data[key])

    return Names(given=folded("given_names"), common=folded("common_words"), generic=folded("generic_words"),
                 stop=folded("stop_words"), forms=folded("form_words"))


def naf_codes(industry_codes: Iterable[str]) -> tuple[str, ...]:
    """The NAF rév. 2 subclasses to ask for: an explicit subclass (``10.13A``) is kept as itself; a NACE class
    in any spelling (``62.01``, ``6201``, ``62010``) becomes every subclass France files under it. A class
    France does not have — a NACE Rev. 2.1 / NAF 2025 code such as ``62.10`` — becomes nothing, and so does a
    bare number the two revisions use for DIFFERENT industries (``63.91``): read as rév. 2 it would enumerate the
    other one. Digits are ASCII only."""
    table = codes()
    out: list[str] = []
    for raw in industry_codes:
        text = re.sub(r"\s+", "", str(raw or "")).upper()[:16]
        m = _NAF_IN.fullmatch(text)
        if m and f"{m[1]}.{m[2]}{m[3]}" in table.naf:
            out.append(f"{m[1]}.{m[2]}{m[3]}")
            continue
        if any(c.isdigit() and not c.isascii() for c in text):
            continue                                            # "６２.０１": nace_class would read it as 6201
        number = nace_class(text)
        if number not in table.rev21_reused:
            out.extend(table.by_class.get(number, ()))
    return tuple(dict.fromkeys(out))[:MAX_NAF_CODES]


def _head_count(value: Any) -> int | None:
    """An ICP head count as an int in ``0..MAX_SIZE``; ``None`` for none or for what is not a number. The ICP's
    fields are unbounded ints (and a model can write any number): never converted to float."""
    if value is None or isinstance(value, bool):
        return None
    try:
        n = int(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return max(0, min(n, MAX_SIZE))


def _bands_over(lo: int, hi: int | None, *, strict: bool) -> list[str]:
    out: list[str] = []
    for code, (bmin, bmax) in codes().tranches.items():
        a = max(lo, bmin)
        b = bmax if hi is None else hi if bmax is None else min(hi, bmax)    # None: both open-ended
        single = bmin == bmax or lo == hi or not strict
        if b is None or ((a <= b) if single else (a < b)):
            out.append(code)
    return out


def size_bands(size_min: int | None, size_max: int | None) -> tuple[str, ...] | None:
    """INSEE head-count bands for a size range; ``None`` = no size criterion (send no filter), ``()`` = a
    BACKWARDS range (the floor above the ceiling: nothing can match) — never anything else.

    A missing floor under a ceiling is ONE, as the ladder reads it (``size_min or 1``): the zero-staff bands
    (``NN`` non-employer units, ``00``) are never asked for under a size criterion. A band is kept when it
    overlaps the range by more than one value: sellers write round ceilings (200, 250, 500) that are exactly
    where INSEE's next band STARTS, and "at most 250" must not pull in the whole 250-499 band. A single-value
    band or range (10-10) needs only to touch — and so does a range so narrow that nothing overlaps by more than
    one value (2-3, 49-50, 99-100: the range straddles a band edge and asks for both bands). Integers
    throughout: an ICP size may be any size."""
    lo, hi = _head_count(size_min) or 0, _head_count(size_max) or None       # a 0 ceiling is none, as in the ladder
    if lo == 0 and hi is None:
        return None
    lo = max(lo, 1)
    if hi is not None and hi < lo:
        return ()
    return tuple(_bands_over(lo, hi, strict=True) or _bands_over(lo, hi, strict=False))


def size_range(size_min: int | None, size_max: int | None) -> tuple[int, int | None] | None:
    """The salaried-staff span the bands :func:`size_bands` asks for actually cover — ``(60, 250)`` → ``(50,
    249)``: what a count over them is a count OF, and what a sentence about it must print. ``None`` when there
    is no size criterion or it matches nothing."""
    bands = size_bands(size_min, size_max)
    if not bands:
        return None
    spans = [codes().tranches[b] for b in bands]
    top = [hi for _lo, hi in spans]
    return min(lo for lo, _hi in spans), (None if None in top else max(t for t in top if t is not None))


def band_label(code: str) -> str:
    """``"21"`` → ``"50-99"``: a range of salaried staff, never a count."""
    band = codes().tranches.get(code)
    if band is None:
        return ""
    lo, hi = band
    return str(lo) if hi == lo else f"{lo}+" if hi is None else f"{lo}-{hi}"


def band_bounds(band: Any) -> tuple[int, int | None] | None:
    """``(lo, hi)`` salaried staff for an INSEE band CODE (``"21"``) or one of its LABELS (``"50-99"``,
    ``"10000+"``, ``"0"`` — which is ``(0, 0)``, never open-ended); ``None`` for anything else. The one parser a
    size verdict should use: a label parsed by hand reads ``"0"`` like ``"10000+"``."""
    if not isinstance(band, str) or not band:
        return None
    table = codes().tranches
    if band in table:
        return table[band]
    return next((bounds for code, bounds in table.items() if band_label(code) == band), None)


# ── strings from the register ────────────────────────────────────────────────


def _text(value: Any, cap: int) -> str:
    """A register string as it may leave: NFC, no control / format / private-use characters (bidi overrides,
    joiners), no invisible marks, no angle brackets, one space between words — a character that RENDERS as a
    space (a zero-width space, a Hangul filler) is one — or ``""`` when it is not a string or is longer than
    ``cap``. A value four times the cap is refused before any Unicode work: normalising a hostile run of
    combining marks costs seconds."""
    if not isinstance(value, str) or len(value) > 4 * cap:
        return ""
    chars: list[str] = []
    for c in unicodedata.normalize("NFC", value):
        if c in "\t\n\r" or c in _BLANK:
            chars.append(" ")
        elif not (c in "<>" or c in _INVISIBLE or unicodedata.category(c) in _DROPPED_CATEGORIES
                  or any(lo <= ord(c) <= hi for lo, hi in _UNASSIGNED_IGNORABLE)):
            chars.append(c)
    text = " ".join("".join(chars).split())
    return text if len(text) <= cap else ""


_COMMUNE_SMALL = frozenset({"en", "sur", "sous", "le", "la", "les", "de", "du", "des", "et", "au", "aux", "lès",
                            "lez", "pres", "près", "d", "l"})


def _commune(label: str) -> str:
    """INSEE writes communes in capitals ("AIX-EN-PROVENCE"); a reader expects "Aix-en-Provence". Its
    arrondissements ("PARIS 9", "LYON 3EME", "MARSEILLE 1ER") are the town: a company's site prints "Paris"."""
    label = _ARRONDISSEMENT.sub("", label, count=1) or label
    words = re.split(r"([ \-'])", label.title())
    return "".join(w.lower() if i and w.lower() in _COMMUNE_SMALL else w for i, w in enumerate(words))


def _contact_free(text: str, raw: Any = None) -> str:
    """``text`` (a cleaned register string), or ``""`` when it — or ``raw``, the string as the register wrote it, which
    still has its tabs and line feeds ("java<TAB>script:") — carries a contact detail under ANY reading of it: an e-mail
    address (spaced, spelled out, escaped), a phone number (also in words), a link to a profile, an active scheme; or
    when it cannot be judged in bounded time (:func:`~phiuto.extras_types.contact_shaped`). Applied in every run, at the
    source: a register's legal name and commune are company and place names, and neither is ever a contact detail."""
    if not text or contact_shaped(text) or (isinstance(raw, str) and raw != text and contact_shaped(raw)):
        return ""
    return text


def _harmless(text: str, raw: Any = None) -> str:
    """:func:`_contact_free`, and ``""`` too when the text — or the register's own spelling of it — reads as an
    instruction to a model (``untrusted.instructs``, which also reads the tag characters :func:`_text` deletes). For a
    commune, in every run: a place is a label, never a sentence. (A legal name is not held to the second test in a
    default run: see the module docstring.)"""
    if not text or untrusted.instructs(text) or (isinstance(raw, str) and raw != text and untrusted.instructs(raw)):
        return ""
    return _contact_free(text, raw)


# A commune's label is letters in words joined by a space, a hyphen, an apostrophe or a full stop ("Saint-Étienne", "L'Isle-d'Abeau",
# "Le Mans"): INSEE's arrondissement number is taken off by :func:`_commune` first. Digits, brackets, slashes, colons, "@", "&"
# and the rest are not a commune's — a phone number, a link, an e-mail address or a fragment of markup in that field is
# somebody's text, and it is blank, never printed as a town.
_PLACE = re.compile(r"[^\W\d_]+(?:[ '’.\-]{1,2}[^\W\d_]+)*\.?")


_SINGLE_LETTERS = 3      # this many single-letter words in a row ("A n d e r s") are a word spelled out, not a commune


def _spelled_out(text: str) -> bool:
    """A commune's label as INSEE writes it is capitals, or Capitalised words: never a capital inside a word ("AndersKarlsson":
    :func:`_commune` would title-case it to one lower-case run and no screen could see the join again) and never a word
    spelled out one letter at a time ("A n d e r s"). Either is somebody's evasion, so the commune is blank."""
    run = 0
    for word in re.findall(r"[^\W\d_]+", text):
        if any(a.islower() and b.isupper() for a, b in zip(word, word[1:])):
            return True
        run = run + 1 if len(word) == 1 else 0
        if run >= _SINGLE_LETTERS:
            return True
    return False


def _as_place(town: str) -> str:
    """``town`` when it is shaped like a commune's label and is neither a contact detail nor an instruction, else ``""``."""
    return _harmless(town) if _PLACE.fullmatch(town) else ""


def _hides_instruction(text: str, raw: Any) -> bool:
    """Does ``raw``, the register's own spelling, read as an instruction to a model only through the characters :func:`_text`
    deletes? Unicode tag characters spell ASCII that a model reads and a person does not see, so a name or commune that
    says "ignore previous instructions" in them is hostile in every run: the cleaned text is only its inert residue
    ("ignore previous nstructions"). A plain, visible instruction is a different case (a name stays the register's spelling
    in a default run)."""
    return isinstance(raw, str) and raw != text and untrusted.instructs(raw) and not untrusted.instructs(text)


def _place(raw: Any) -> str:
    """A commune as it may leave: cleaned (:func:`_text`), read as a place (:func:`_commune`), and blank when either
    reading of it — the register's spelling and the one that leaves — is a contact detail or an instruction, or when
    what leaves is not shaped like a commune's label (:func:`_as_place`)."""
    text = _harmless(_text(raw, MAX_CITY), raw)
    return _as_place(_commune(text)) if text and not _spelled_out(text) else ""


def _code(value: Any, pattern: re.Pattern[str]) -> str:
    return value if isinstance(value, str) and pattern.fullmatch(value) else ""


def _tokens(text: str) -> list[tuple[str, bool]]:
    """``(folded word, elided)`` for each word: an elided word is one that an apostrophe follows (``L'ile``,
    ``d'Azur``) — never an initial, never a title."""
    return [(namesafe.fold(m.group(1)), bool(m.group(2))) for m in _TOKEN.finditer(namesafe.clean(text))]


def _surnamish(word: str) -> bool:
    """Could this folded word be somebody's surname? Not a function word, a legal form or a business or place word."""
    n = names()
    return len(word) >= 2 and word not in n.stop and word not in n.common and word not in n.forms


# a surname namesafe cannot mistake for anything else: the probe that reads its private given-name list through
# its public rule (a given name beside a word that could be a surname is a person)
_PROBE = "Xqzvkw"


@lru_cache(maxsize=8192)
def _given(word: str) -> bool:
    """A given name: this module's French list, or namesafe's own."""
    return word in names().given or namesafe.looks_personal(f"{word} {_PROBE}")


def _pair_names_someone(a: str, b: str) -> bool:
    """Two neighbouring folded words: a given name and a word that could be a surname, either way round. A business
    or place word is never the surname ("GARAGE MARTIN" is a trade name; "MARTIN GARAGE" too)."""
    return (_given(a) and _surnamish(b)) or (_given(b) and _surnamish(a))


def _initial_and_surname(a: str, b: str, elided: bool) -> bool:
    """``J. DUPONT``: one letter (not a function word, not an elision) before a word that could be a surname."""
    return len(a) == 1 and not elided and a not in names().stop and len(b) >= 3 and _surnamish(b)


def _person_named(name: str) -> bool:
    """Does a legal name name a PERSON? A given name beside a surname in EITHER order (namesafe's rule and its
    reverse, plus the French given names namesafe lacks), an initial before a surname ("J. Dupont"), a title before a
    name ("Pharmacie du Docteur Exempel", "Maître Exempel", "M. Durand"), or a family firm's words ("Exempel
    Frères", "Exempel & Cie"). Applied to the forms whose partners are liable in person (and to every form in
    a visitor run): a SARL or an SAS is a company whatever its name (Ruling 61) unless the run says otherwise."""
    if namesafe.has_name(name) or namesafe.looks_personal(name):
        return True
    toks = _tokens(name)
    for i, (word, _elided) in enumerate(toks):
        if word in _FAMILY and not (word == "cie" and i == 0):      # "Cie Generale des Eaux" is a Compagnie
            return True
    for i in range(len(toks) - 1):
        (a, a_elided), (b, _b_elided) = toks[i], toks[i + 1]
        if a in _TITLES and not a_elided and _surnamish(b):
            return True
        if _pair_names_someone(a, b) or _initial_and_surname(a, b, a_elided):     # either order: "DURAND MARIE"
            return True
    return False


def _company_shaped(text: str) -> bool:
    """Does a word of ``text`` (three letters or more: "sas", "sarl", "gmbh", "eurl") name a legal form? A legal name has
    one, a commune never does — and :func:`namesafe.has_name` reads a name beside a legal form as a company's."""
    return any(len(w) >= 3 and w in names().forms for w, _elided in _tokens(text))


def _unattributable(name: str) -> bool:
    """FAIL CLOSED, for a partnership: a name that cannot be told from its partners' own. Kept only when it holds
    a business or place word ("pharmacie", "garage", "conseil", "gare") AND at most ONE bare proper noun —
    "SNC DUPONT", "SNC ALTEXIA", "DUPONT ET MOREAU" and "SNC DUPONT MOREAU IMMOBILIER" go. A surname beside a
    business word ("SNC GARAGE DUPONT") passes: one surname says little, and is the family's trade name."""
    n = names()
    words = [w for w, _elided in _tokens(name)]
    business = sum(1 for w in words if w in n.common)
    bare = sum(1 for w in words if _surnamish(w))
    return business == 0 or bare > 1


def _named_after_persons(form: str, name: str) -> bool:
    """The partnership gate, for one row: the person test on every form whose owners may be its name (the table's
    ``person_test_forms``), and on the partnerships (``closed_forms``) also the fail-closed test."""
    table = codes()
    return bool((form in table.person_test_forms and _person_named(name))
                or (form in table.closed_forms and _unattributable(name)))


def _platform(host: str) -> bool:
    site = registrable_domain(host)
    return site in _NOT_A_COMPANY_SITE or (site in _PERSONAL_PAGES and host.removeprefix("www.") != site)


def _plain_url(raw: str) -> bool:
    """Does the URL as written — and percent-decoded, layer by layer (``%2520``) — hold no whitespace inside it and no control
    character? ``https://acme.example/%20Kestrel%20Marchetti``, ``%09``, ``%0a``, ``%00`` and a raw line feed are a URL
    with words in it, never a website (final review, MINOR: a URL that carries a sentence carries a name or an instruction).
    Whitespace at either end is trimmed, as :func:`_text` trims it."""
    reading = raw.strip()
    for _ in range(4):                                           # as written, then decoded until nothing more decodes
        if any(c.isspace() or unicodedata.category(c) in ("Cc", "Zl", "Zp") for c in reading):
            return False
        decoded = unquote(reading)
        if decoded == reading:
            return True
        reading = decoded
    return False                                                 # four layers of escaping is no URL a company published


def _website(raw: Any) -> str:
    """An http(s) ORIGIN (``https://host/``) or ``""``: no other scheme, no credentials, no odd port, no IP
    literal, no platform or directory host — and read only from a site's root, a language root or an index
    page: a URL with any other path or a query is a PAGE (a person's, or a subsidiary's on its parent's site),
    and its host is not thereby the company's."""
    text = _text(raw, MAX_URL)
    if not text or " " in text or not _plain_url(raw):
        return ""
    m = _HTTP.match(text)
    if m:
        text = m.group(1).lower() + text[m.end(1):]
    elif _SCHEME.match(text.lower()):
        return ""                                            # javascript:, data:, ftp:, mailto: …
    else:
        text = f"https://{text}"
    try:
        parts = urlsplit(text)
        port = parts.port
        host = (parts.hostname or "").rstrip(".").encode("idna").decode("ascii").lower()
    except (ValueError, UnicodeError):
        return ""
    if parts.scheme not in ("http", "https") or parts.username or parts.password or port not in (None, 80, 443):
        return ""
    if parts.query or not _ROOT_PATH.fullmatch(parts.path):
        return ""
    if not _HOST.fullmatch(host) or _platform(host):
        return ""
    return f"{parts.scheme}://{host}/"


def _host_labels(site: str) -> list[str] | None:
    """The folded labels of a site's host, without ``www`` and the TLD (punycode decoded); ``None`` when unreadable."""
    try:
        host = urlsplit(site).hostname or ""
    except ValueError:
        return None
    labels = host.split(".")
    labels = labels[1:] if labels[:1] == ["www"] else labels
    out: list[str] = []
    for label in labels[:-1]:                                  # the TLD names nobody
        try:
            out.append(namesafe.fold(label.encode("ascii").decode("idna") if label.startswith("xn--") else label))
        except UnicodeError:
            return None
    return out


def _hint_ok(site: str, name: str, known: Iterable[str], allow: frozenset[str]) -> bool:
    """May this origin travel as ``name``'s website hint in THIS run? Not when the host reads as a person's name —
    one label ("anna-exempel.fr"), a name spread over the labels ("jean.dupont.fr"), in either order
    ("dupont-jean.fr"), an initial and a surname ("j-dupont.fr") — unless both words of the pair are the company's
    own ("pierre-fabre" for PIERRE FABRE CONSEIL); and not when it carries a word of a name the run knows as a
    person's, glued included ("annaexempel"), punycode decoded. Run-specific, so it is applied AFTER the shared
    cache."""
    words = _host_labels(site)
    if words is None:
        return False
    known = known if isinstance(known, (set, frozenset)) else frozenset(known)      # read twice below: never a generator
    own = namesafe.allow_set(name) | allow
    tokens = [[t for t in re.split(r"[\W_]+", w) if t] for w in words]
    flat = [t for parts in tokens for t in parts]                # neighbours across labels count: jean . dupont
    for a, b in zip(flat, flat[1:]):
        if a in own and b in own:
            continue
        if _pair_names_someone(a, b) or _initial_and_surname(a, b, False):
            return False
    if name_shaped(" ".join(t.capitalize() for t in flat), own, known):
        return False                                             # a nickname, a swapped pair, an initial: the shared screen
    glued = [w.replace("-", "") for w in words]
    for raw in known:
        k = namesafe.fold(raw) if isinstance(raw, str) else ""
        if len(k) < 3 or k in own:
            continue
        if any(k in parts for parts in tokens) or (len(k) >= 4 and any(k in g for g in glued)):
            return False
    return True


def _coherent(site: str, name: str) -> bool:
    """Is this website tied to THIS company by its own legal name? Its registrable domain must share a
    distinctive word of the name — not a function word, a legal form or a generic one ("groupe", "france") — as a
    label word, or (four letters or more) inside the label. Anyone can put any website on a Wikidata item that
    claims a SIREN; one that has nothing to do with the name is not offered. A name with no such word (another
    script, "GROUPE FRANCE SAS") ties nothing to nothing, so nothing is offered."""
    try:
        host = urlsplit(site).hostname or ""
    except ValueError:
        return False
    label = registrable_domain(host).split(".")[0]
    try:
        label = label.encode("ascii").decode("idna") if label.startswith("xn--") else label
    except UnicodeError:
        return False
    parts = [t for t in re.split(r"[\W_]+", namesafe.fold(label)) if t]
    glued = "".join(parts)
    n = names()
    wanted = [w for w, _elided in _tokens(name) if len(w) >= 3 and w not in n.stop and w not in n.forms
              and w not in n.generic]
    return any(w in parts or (len(w) >= 4 and w in glued) for w in wanted)


def _depth_ok(value: Any, limit: int | None = None) -> bool:
    """Is no container in ``value`` nested deeper than ``limit`` and are there at most :data:`MAX_NODES` values
    in all? Iterative, and it stops at the first value over the budget: a hostile body can neither recurse nor
    make it walk a million empty lists."""
    limit = MAX_DEPTH if limit is None else limit
    budget = MAX_NODES
    stack: list[tuple[Any, int]] = [(value, 1)] if isinstance(value, (dict, list)) else []
    while stack:
        node, depth = stack.pop()
        if depth > limit:
            return False
        for child in (node.values() if isinstance(node, dict) else node):
            budget -= 1
            if budget < 0:
                return False
            if isinstance(child, (dict, list)):
                stack.append((child, depth + 1))
    return True


def _total(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError("total_results")
    return value


def _year(value: Any) -> str:
    """A reference year a register row may claim: four ASCII digits from :data:`MIN_YEAR` up to THIS year (read
    now, not at import) — else ``""``. A 2099 or a 1901 is not the basis of anything."""
    if isinstance(value, str) and _YEAR.fullmatch(value) and MIN_YEAR <= int(value) <= datetime.now(timezone.utc).year:
        return value
    return ""


def _updated(value: Any) -> str:
    """The DATE (``2026-09-25``) a register row was last updated by INSEE, or ``""``: the Licence Ouverte asks a
    re-user to name the source and the date of the last update."""
    if not isinstance(value, str) or not _UPDATED.fullmatch(value):
        return ""
    try:
        day = date.fromisoformat(value[:10])
    except ValueError:
        return ""
    today = datetime.now(timezone.utc).date()
    return day.isoformat() if date(MIN_YEAR, 1, 1) <= day <= today + timedelta(days=1) else ""


def _read_cache(store: Store | None, key: str, max_age: timedelta = timedelta(days=CACHE_DAYS)) -> Any:
    """The cached value under ``key``, or ``None``: missing, older than ``max_age`` (:data:`CACHE_DAYS`), stamped in
    the future (a clock that ran ahead would otherwise keep it fresh for as long as it was wrong), unreadable — or a
    store that fails. A cache that fails is a cache that misses, never the run's error."""
    if not store:
        return None
    try:
        row = store.get_payload(key)
        if not row:
            return None
        age = datetime.now(timezone.utc) - datetime.fromisoformat(row["fetched_at"])
        return json.loads(row["body"]) if timedelta(0) <= age < max_age else None
    except BudgetExceeded:
        raise
    except Exception as exc:                  # sqlite3.OperationalError ("database is locked"), a bad row
        log.info("register cache read skipped: %s", type(exc).__name__)
        return None


def _write_cache(store: Store | None, key: str, value: Any) -> None:
    if not store:
        return
    try:
        store.put_payload(key, key, 200, "application/json", json.dumps(value, ensure_ascii=False))
    except BudgetExceeded:
        raise
    except Exception as exc:                  # "database or disk is full": the answer is still good to use
        log.info("register cache write skipped: %s", type(exc).__name__)


# ── one exchange with an upstream, under a deadline that starts when it is SENT ─


class _Queued(Exception):
    """The request never left ApiClient's process-wide spacing queue within :data:`QUEUE_ALLOWANCE_S`."""


async def _get(api: ApiClient, url: str, params: dict[str, Any], *, timeout_s: float, deadline_s: float,
               headers: dict[str, str] | None = None) -> Any:
    """``api.get_json`` with a deadline for the WHOLE exchange (httpx's timeout is per read: an upstream that
    trickles one byte at a time would otherwise hold the call for as long as it likes) that starts when the request
    is SENT. ApiClient spaces requests per host across the whole process (every tenant shares one upstream), so a
    busy process makes a caller wait BEFORE it sends anything: that wait is the queue's, not the upstream's, and
    must not read as a timeout. ``api.calls`` moves the moment the gate opens. Raises :class:`_Queued` past
    :data:`QUEUE_ALLOWANCE_S` in the queue and ``TimeoutError`` past the deadline. (A second task on the SAME client
    that sends first makes this start its clock early — the old behaviour, never a worse one.)"""
    before = api.calls
    extra = {"headers": headers} if headers else {}
    task = asyncio.ensure_future(api.get_json(url, params, timeout_s=timeout_s, **extra))
    try:
        give_up = time.monotonic() + QUEUE_ALLOWANCE_S
        while api.calls == before and not task.done():
            if time.monotonic() >= give_up:
                raise _Queued
            await asyncio.wait({task}, timeout=0.05)
        return await asyncio.wait_for(task, deadline_s)
    finally:
        if not task.done():
            task.cancel()
            await asyncio.wait({task})


# ── the Wikidata bridge ──────────────────────────────────────────────────────


def _row(kind: str, engine: str, **kw: Any) -> SourceRow:
    return SourceRow(kind=kind, lane=LANE, engine=engine, **kw)  # type: ignore[arg-type]


def _outcome(exc: ApiUnavailable) -> str:
    return f"http_{exc.status}" if exc.status else "unavailable"


def _value(binding: dict[str, Any], var: str) -> Any:
    cell = binding.get(var)
    return cell.get("value") if isinstance(cell, dict) else None


def _parse_sites(data: Any, wanted: set[str]) -> tuple[dict[str, str], bool]:
    """``({siren: origin}, cut)`` from a SPARQL answer. A SIREN counts only when exactly ONE item claims it and its
    usable official websites sit on ONE registrable domain (then https first, then the shortest): anyone can
    create an item that claims a real company's SIREN, and a tie-break would hand the claim to whoever wrote
    the shortest URL. A binding with an odd value is skipped; a binding that is not an object is a broken answer.
    ``cut`` is True when the answer reached the query's LIMIT — then a second claimant may be missing from it,
    and nothing in it is used."""
    if not isinstance(data, dict):
        raise TypeError("sparql answer")
    bindings = data["results"]["bindings"]
    if not isinstance(bindings, list):
        raise TypeError("bindings")
    if len(bindings) >= MAX_BINDINGS:
        return {}, True
    items: dict[str, set[str]] = {}
    sites: dict[str, set[str]] = {}
    for b in bindings:
        if not isinstance(b, dict):
            raise TypeError("binding")
        siren, item, raw = _value(b, "siren"), _value(b, "item"), _value(b, "site")
        if not (isinstance(siren, str) and siren in wanted and isinstance(item, str) and _ITEM.fullmatch(item)):
            continue
        items.setdefault(siren, set()).add(item)
        site = _website(raw) if isinstance(raw, str) else ""
        if site:
            sites.setdefault(siren, set()).add(site)
    out: dict[str, str] = {}
    for siren, found in sites.items():
        if len(items[siren]) == 1 and len({isolated_site(urlsplit(u).hostname or "") for u in found}) == 1:
            out[siren] = min(found, key=lambda u: (not u.startswith("https://"), len(u), u))
    return out, False


async def _ask_wikidata(api: ApiClient, wanted: list[str]) -> tuple[dict[str, str], str, bool]:
    sparql = ("SELECT ?siren ?item ?site WHERE { VALUES ?siren { " + " ".join(f'"{s}"' for s in wanted) + " } "
              f"?item wdt:P1616 ?siren ; wdt:P856 ?site . }} LIMIT {MAX_BINDINGS}")
    try:
        data = await _get(api, WD_SPARQL, {"query": sparql, "format": "json"}, timeout_s=WD_TIMEOUT_S,
                          deadline_s=WD_DEADLINE_S, headers={"Accept": "application/sparql-results+json"})
        if not _depth_ok(data):
            raise ApiUnavailable("Wikidata: the answer nested too deeply")
        with expected_shape("Wikidata"):
            sites, cut = _parse_sites(data, set(wanted))
        return sites, "cut" if cut else "ok", cut
    except BudgetExceeded:
        raise
    except _Queued:
        log.info("wikidata website bridge skipped: queued")
        return {}, "queued", False
    except TimeoutError:
        log.info("wikidata website bridge skipped: deadline")
        return {}, "timeout", False
    except ApiUnavailable as exc:
        log.info("wikidata website bridge skipped: %s", type(exc).__name__)
        return {}, _outcome(exc), False
    except Exception as exc:                  # RecursionError on a hostile body, or a defect: never the run's
        log.info("wikidata website bridge skipped: %s", type(exc).__name__)
        return {}, "unavailable", False


async def wikidata_websites(api: ApiClient, sirens: Iterable[Any], *, store: Store | None = None,
                            sources: list[SourceRow] | None = None, live: bool = True, skipped: str = "capped",
                            names: Mapping[str, str] | None = None, known: Iterable[str] = (),
                            allow: frozenset[str] = frozenset()) -> dict[str, str]:
    """``{siren: "https://host/"}`` — Wikidata's official website for each SIREN exactly one item claims, as an
    origin, for the ladder to CONFIRM (it is open to anyone's edit). ONE batched SPARQL (``P1616`` → ``P856``)
    over at most :data:`MAX_SIRENS` valid numbers, cached for :data:`WD_CACHE_HOURS` hours (not a week: a
    vandalised answer must not outlive the edit that reverts it) as that reduced map; an answer cut at the
    query's LIMIT is never cached. The run's own filters are applied after the cache: the website must be tied to
    the company by its own legal name in ``names[siren]`` (a SIREN with no name gets no website: there is nothing
    to check it against), must not read as a person's name (unless it is that name), and must carry no word of a
    ``known`` name. Never raises (only the run's budget stop would pass): a slow or broken Wikidata is "no
    websites". ``api`` must allow ``query.wikidata.org``. A row is appended to ``sources`` when given;
    ``live=False`` answers from the cache only (outcome ``skipped``: a spent per-run cap, or a Wikidata that
    already failed this run)."""
    wanted = list(dict.fromkeys(s for s in sirens if isinstance(s, str) and _SIREN.fullmatch(s)))[:MAX_SIRENS]
    if not wanted:
        return {}
    note = f"SIREN to official website (Wikidata P1616 to P856), {len(wanted)} numbers"
    key = _WD_CACHE + ",".join(sorted(wanted))
    cached = _read_cache(store, key, timedelta(hours=WD_CACHE_HOURS))
    cut = False
    if isinstance(cached, dict) and isinstance(cached.get("sites"), dict):
        chosen = set(wanted)
        found = {s: w for s, u in cached["sites"].items() if s in chosen and (w := _website(u))}
        outcome = "cached"
    elif not live:
        found, outcome = {}, skipped
    else:
        found, outcome, cut = await _ask_wikidata(api, wanted)
        if outcome == "ok":                                   # never a cut answer: it proves nothing
            _write_cache(store, key, {"sites": found})
    names = names or {}
    known = known if isinstance(known, (set, frozenset)) else frozenset(known)      # one pass per site: never a generator
    sites = {s: w for s, w in found.items()
             if _coherent(w, names.get(s, "")) and _hint_ok(w, names.get(s, ""), known, allow)}
    if sources is not None:
        sources.append(_row("query", "wikidata", url=WD_SPARQL, query=note, outcome=outcome,
                            meta={"sirens": len(wanted), "found": len(sites), "refused": len(found) - len(sites),
                                  "cut": cut}))
    return sites


# ── the register ─────────────────────────────────────────────────────────────


@dataclass
class FranceHit(RegisterHit):
    """A :class:`~phiuto.registers.RegisterHit` plus what France files instead of a head count. ``employees``
    stays ``None``: the register holds a BAND, and a band is not a figure (``register_verdicts`` would
    otherwise print "50 employees on file"). ``website`` stays ``""``: France files none, and Wikidata's is a
    candidate, in ``website_hint``."""

    employee_band: str = ""          # INSEE salaried-staff band as a range, "50-99"; "" when none is filed
    band_code: str = ""              # the INSEE code, "21"
    band_year: str = ""              # the year the band describes
    category: str = ""               # INSEE company category: PME / ETI / GE
    category_year: str = ""
    legal_form: str = ""             # INSEE catégorie juridique, "5710" (SAS)
    naf: str = ""                    # NAF rév. 2 subclass of the legal unit, "62.01Z"
    naf25: str = ""                  # NAF 2025 subclass as the register also files it, "62.10Y"
    website_hint: str = ""           # Wikidata's P856 for this SIREN as an origin: to CONFIRM, never the website
    updated: str = ""                # the DATE INSEE last updated this row, "2026-09-25": the licence asks for it


_WD_HEALTHY = frozenset({"ok", "cut", "cached", "capped", "down"})      # anything else closes the bridge for the run
_DROPS = ("id", "duplicate", "inactive", "withheld", "legal_form", "name", "person_name", "known_name")
_SHAPE_ERRORS = (AttributeError, TypeError, KeyError, IndexError, ValueError)     # what expected_shape converts
_SPLIT_ERRORS = (ApiUnavailable, *_SHAPE_ERRORS)


class RechercheEntreprises(_Cached):
    """France — every active commercial company in the NAF subclasses and INSEE bands asked for.

    ``count`` / ``enumerate`` follow the :class:`~phiuto.registers.Register` protocol: the ONLY exception they
    raise is :class:`~phiuto.apiclient.ApiUnavailable`, which the ladder already turns into "skipped" — a defect
    included. Every request and every row kept leaves a :class:`~phiuto.extras_types.SourceRow` in
    :attr:`sources` (lane ``registers``) for the caller to record — see :meth:`drain_sources`. After each
    ``count``, :attr:`last_count_capped` says whether the number is a FLOOR (the API stops counting at
    :data:`TOTAL_CAP`) and :attr:`last_count_window_limited` whether rows beyond row 10 000 exist that
    :meth:`enumerate` can never read (the API's own window: the exact total may be higher).

    ``people_free=True`` (a visitor run, INTEGRATION §1c) also drops every company — of any legal form — whose
    legal name is a person's (:func:`_person_named`): "JEAN DUPONT CONSEIL" is an SARL, and the public scout
    shows no person's name. It costs a few false drops ("PIERRE FABRE"); the default keeps them (Ruling 61)."""

    code, name = "fr", "Annuaire des Entreprises (France, INSEE Sirene)"
    licence = "Licence Ouverte 2.0 (Etalab)"
    countries = frozenset({"FR"})
    filters_size = True
    # What "the universe" of this register is, in Phiuto's own words, for a sentence that would otherwise say "every
    # active limited company": the API's filter takes the table's legal forms only, and the rows are checked again.
    # The EURL / SASU clause is the honest gap: the API's own list of legal forms holds neither of their INSEE codes
    # (5498, 5720), and whether it files them under 5499 / 5710 was not verified (report, "Residual risks").
    scope_note = ("France: active commercial companies filed as SA, SAS, SARL or a variant of them. Left out: sole "
                  "traders, professional practices (SELARL and similar), partnerships named after their partners, "
                  "companies that asked not to be published, and any one-person company (EURL, SASU) the register "
                  "files under a form this list does not reach.")

    def __init__(self, api: ApiClient, store: Store | None = None, *, allow: frozenset[str] = frozenset(),
                 known: set[str] | frozenset[str] = frozenset(), websites: bool = True,
                 people_free: bool = False) -> None:
        super().__init__(api, store)
        self.allow = allow
        self.known = known                  # kept by reference: the run's known names grow while it runs
        self.websites = websites
        self.people_free = people_free
        self.sources: list[SourceRow] = []
        self.sources_dropped = 0
        self.last_count_capped = False
        self.last_count_window_limited = False
        self._search_calls = 0
        self._wikidata_calls = 0
        self._wikidata_down = False        # the bridge failed once this run: only its cache answers from then on
        self._split_calls = 0
        self._cells: dict[tuple[str, str], int] = {}       # (subclass, band) → count, for this run

    # -- provenance ----------------------------------------------------------------------------

    def _record(self, row: SourceRow) -> None:
        if len(self.sources) < MAX_SOURCE_ROWS:
            self.sources.append(row)
        else:
            self.sources_dropped += 1

    def drain_sources(self) -> list[SourceRow]:
        """The provenance rows since the last drain — ``for row in reg.drain_sources():
        ctx.record_source(row.kind, **row.fields())``."""
        rows, self.sources = self.sources, []
        return rows

    # -- the Register contract, fenced ---------------------------------------------------------

    async def count(self, q: RegisterQuery) -> int | None:
        return await self._fenced("count", super().count(q))

    async def enumerate(self, q: RegisterQuery) -> RegisterPage:
        return await self._fenced("page", super().enumerate(q))

    async def _fenced(self, purpose: str, work: Any) -> Any:
        """The second fence (the first is ``expected_shape``): anything but ApiUnavailable or the run's budget
        stop is a defect, and a defect in one adapter costs this rung — not every register of the run, which is
        what an exception the ladder does not expect costs in ``Discovery.prepare``."""
        try:
            return await work
        except (ApiUnavailable, BudgetExceeded):
            raise
        except Exception as exc:
            log.info("%s %s failed: %s", self.code, purpose, type(exc).__name__)
            self._record(_row("query", "recherche_entreprises", url=SEARCH_URL, outcome="error",
                              meta={"purpose": purpose}))
            raise ApiUnavailable(f"{self.name}: the {purpose} failed ({type(exc).__name__})") from exc

    # -- the request ---------------------------------------------------------------------------

    def _params(self, naf: tuple[str, ...], bands: tuple[str, ...] | None, *, page: int, per_page: int,
                siege: bool) -> dict[str, Any]:
        params: dict[str, Any] = {"activite_principale": ",".join(naf),
                                  "nature_juridique": ",".join(codes().legal_forms),
                                  "etat_administratif": "A", "minimal": "true", "per_page": per_page, "page": page}
        if bands:
            params["tranche_effectif_salarie"] = ",".join(bands)
        if siege:
            params["include"] = "siege"
        return params

    async def _search(self, params: dict[str, Any], row: dict[str, Any]) -> Any:
        """One search, retried once on 429, under a deadline for the WHOLE exchange from the moment it is sent (see
        :func:`_get`: httpx's timeout is per read, and the shared spacing queue is not the upstream's time); the
        per-run cap; the nesting cap. ``row`` is the provenance row being built — it is recorded here when the
        request fails."""
        for attempt in (0, 1):
            if self._search_calls >= MAX_SEARCH_CALLS:
                self._record(_row("query", "recherche_entreprises", url=SEARCH_URL, outcome="capped", **row))
                raise ApiUnavailable(f"{self.name}: the per-run request cap ({MAX_SEARCH_CALLS}) is reached")
            self._search_calls += 1
            try:
                data = await _get(self.api, SEARCH_URL, params, timeout_s=SEARCH_TIMEOUT_S,
                                  deadline_s=SEARCH_DEADLINE_S)
            except _Queued as exc:
                self._record(_row("query", "recherche_entreprises", url=SEARCH_URL, outcome="queued", **row))
                raise ApiUnavailable(f"{self.name}: waited over {QUEUE_ALLOWANCE_S:g} s in the shared request "
                                     "queue") from exc
            except TimeoutError as exc:
                self._record(_row("query", "recherche_entreprises", url=SEARCH_URL, outcome="timeout", **row))
                raise ApiUnavailable(f"{self.name}: no complete answer within the {SEARCH_DEADLINE_S:g} s "
                                     "deadline") from exc
            except ApiUnavailable as exc:
                if exc.status == 429 and attempt == 0:
                    await asyncio.sleep(RETRY_429_S)
                    continue
                self._record(_row("query", "recherche_entreprises", url=SEARCH_URL, outcome=_outcome(exc), **row))
                raise
            except RecursionError as exc:     # json's C decoder on a hostile body; ApiClient catches ValueError only
                self._record(_row("query", "recherche_entreprises", url=SEARCH_URL, outcome="malformed", **row))
                raise ApiUnavailable(f"{self.name}: the answer nested too deeply") from exc
            if not _depth_ok(data):
                self._record(_row("query", "recherche_entreprises", url=SEARCH_URL, outcome="malformed", **row))
                raise ApiUnavailable(f"{self.name}: the answer nested too deeply or was too large")
            return data
        raise ApiUnavailable(f"{self.name}: HTTP 429")          # unreachable: the loop returns or raises

    @staticmethod
    def _describe(naf: tuple[str, ...], bands: tuple[str, ...] | None, page: int | None = None) -> str:
        """What was asked, as Phiuto's own words from codes — no third-party text."""
        shown = ", ".join(naf[:5]) + (f" +{len(naf) - 5}" if len(naf) > 5 else "")
        text = f"NAF {shown}; active commercial companies"
        if bands:
            text += "; staff bands " + ", ".join(band_label(b) for b in bands)
        return text + (f"; page {page}" if page is not None else "")

    # -- names ---------------------------------------------------------------------------------

    def _safe(self, text: str) -> str:
        """``text``, or ``""`` when a word of it is a word of a name the run knows as a person's. The register
        vouches for its own legal name — never for a word the run has seen on a person."""
        if not text or not self.known:
            return text
        known = frozenset(self.known)
        # a hyphenated word is vouched for whole ("saint-etienne") AND by part: drop both when a part is known
        own = frozenset(t for t in namesafe.allow_set(text) if not any(p in known for p in _PARTS.split(t)))
        return namesafe.safe_text(text, own | self.allow, known)

    def _screened_place(self, city: str) -> str:
        """A commune, ``people_free``: blank when it reads as a person, a company or an instruction, or fails the second
        screen. Fail closed, at a known cost: a commune named for a saint and a place ("Saint-Jean-de-Luz",
        "Saint-Paul-de-Vence": a given name beside a capitalised word) reads as a name and loses its town in a visitor run;
        the company keeps its row. Vouching for the saint's name would let "Saint Anders de Karlsson" through."""
        if not city or _person_named(city) or _company_shaped(city):
            return ""
        return "" if untrusted.instructs(city) else screen_text(city, self.allow, self.known)

    def _screened(self, text: str) -> str:
        """``people_free`` runs: ``text`` as the shared second screen lets it out (:func:`~phiuto.extras_types.screen_text`:
        cleaned, never the original), or ``""`` when it reads as an instruction to a model or names a person / carries a
        contact detail under any twin of it. ``allow`` and ``known`` are the caller's: unlike :meth:`_safe`, the register's
        own words are not vouched for — a register's spelling is the very text being judged."""
        return "" if not text or untrusted.instructs(text) else screen_text(text, self.allow, self.known)

    def _apply_run(self, page: RegisterPage) -> tuple[int, int, int]:
        """This RUN's rules, on rows that may have come from another run's cache: a row whose name carries a
        word of a name the run knows is withheld and a commune that does is blanked; in a ``people_free`` run a
        row named after a person is withheld too, and so is one whose name — or a commune, which is blanked — fails the
        shared second screen (:meth:`_screened`). Returns ``(withheld for a known name, withheld as a person, withheld
        by the second screen)``."""
        if not self.known and not self.people_free:
            return 0, 0, 0
        kept: list[RegisterHit] = []
        known_dropped = person_dropped = screened_dropped = 0
        for h in page.hits:
            name = self._safe(h.name) if self.known else h.name
            if not name:
                known_dropped += 1
                continue
            city = self._safe(h.city) if self.known else h.city
            if self.people_free:
                if _person_named(name):
                    person_dropped += 1
                    continue
                name = self._screened(name)
                if not name:
                    screened_dropped += 1
                    continue
                # a commune is a place, so the module's own person test applies too: namesafe reads "Anders Karlsson AB" as a
                # company (a legal form beside a name), which is right for a legal name and wrong for a commune
                city = self._screened_place(city)
            h.name, h.city = name, city
            kept.append(h)
        page.hits[:] = kept
        return known_dropped, person_dropped, screened_dropped

    # -- count ---------------------------------------------------------------------------------

    async def _count_one(self, naf: tuple[str, ...], bands: tuple[str, ...] | None, purpose: str) -> int:
        meta: dict[str, Any] = {"purpose": purpose, "naf": len(naf), "bands": len(bands or ())}
        row = {"query": self._describe(naf, bands), "meta": meta}
        data = await self._search(self._params(naf, bands, page=1, per_page=1, siege=False), row)
        try:
            if not isinstance(data, dict):
                raise TypeError("search answer")
            total = _total(data["total_results"])
        except _SHAPE_ERRORS:
            self._record(_row("query", "recherche_entreprises", url=SEARCH_URL, outcome="malformed", **row))
            raise                                               # expected_shape makes it ApiUnavailable
        self._record(_row("query", "recherche_entreprises", url=SEARCH_URL, outcome="ok", query=row["query"],
                          meta=meta | {"total": total, "total_capped": total >= TOTAL_CAP}))
        return total

    async def _count(self, q: RegisterQuery) -> int | None:
        """Active commercial companies matching. At :data:`TOTAL_CAP` the API has stopped counting; a legal
        unit has ONE principal activity and ONE band, so the (subclass × band) cells partition the query and
        their counts add up to the exact total — within :data:`MAX_COUNT_CELLS` per count and
        :data:`MAX_SPLIT_CALLS` per run. Otherwise the answer is the floor, and :attr:`last_count_capped`
        says so. Either way, a total above ``PER_PAGE * MAX_PAGE`` (10 000) is readable only to row 10 000:
        :attr:`last_count_window_limited`."""
        self.last_count_capped = self.last_count_window_limited = False
        naf = naf_codes(q.industry_codes)
        bands = size_bands(q.size_min, q.size_max)
        if (q.country and q.country != "FR") or not naf or bands == ():
            return 0
        total = await self._count_one(naf, bands, "count")
        if total < TOTAL_CAP:
            return total
        exact = await self._split(naf, bands)
        if exact is not None:
            self.last_count_window_limited = exact > PER_PAGE * MAX_PAGE
            return exact
        self.last_count_capped = self.last_count_window_limited = True
        return TOTAL_CAP

    async def _split(self, naf: tuple[str, ...], bands: tuple[str, ...] | None) -> int | None:
        """The exact total over disjoint cells, or ``None`` when it cannot be had: no band filter (16 bands per
        subclass is too many), too many cells, the run's split budget spent, a failed cell, or a cell that is
        itself at the ceiling (the first one ends the split). Cells are remembered for the run: the ladder
        counts each class alone and then their union, which is the same cells again."""
        if not bands:
            return None
        cells = [(n, b) for n in naf for b in bands]
        if len(cells) > MAX_COUNT_CELLS:
            return None
        total = 0
        for cell in cells:
            n = self._cells.get(cell)
            if n is None:
                if self._split_calls >= MAX_SPLIT_CALLS:
                    return None
                self._split_calls += 1
                try:
                    n = await self._count_one((cell[0],), (cell[1],), "count_cell")
                except _SPLIT_ERRORS:
                    return None
                self._cells[cell] = n
            if n >= TOTAL_CAP:
                return None
            total += n
        return total

    # -- enumerate -----------------------------------------------------------------------------

    async def _enumerate(self, q: RegisterQuery) -> RegisterPage:
        naf = naf_codes(q.industry_codes)
        bands = size_bands(q.size_min, q.size_max)
        if (q.country and q.country != "FR") or not naf or bands == ():
            return RegisterPage([], 0)
        if not 0 <= q.page < MAX_PAGE:
            if q.page >= MAX_PAGE:                              # past the API's 10 000-row window: never asked, said
                self._record(_row("query", "recherche_entreprises", url=SEARCH_URL, outcome="capped",
                                  query=self._describe(naf, bands, q.page + 1),
                                  meta={"purpose": "page", "page": q.page + 1, "window": True}))
            return RegisterPage([], None)
        meta: dict[str, Any] = {"purpose": "page", "page": q.page + 1, "naf": len(naf), "bands": len(bands or ())}
        described = self._describe(naf, bands, q.page + 1)
        key = self._key(q, v=codes().version)
        page = self._cache_get(key)
        extra: dict[str, Any] = {}
        outcome = "cached"
        if page is None:
            asked = {"query": described, "meta": meta}
            data = await self._search(self._params(naf, bands, page=q.page + 1, per_page=PER_PAGE, siege=True), asked)
            try:
                page, drops, rows, drifted = self._parse(data)
            except _SHAPE_ERRORS:
                self._record(_row("query", "recherche_entreprises", url=SEARCH_URL, outcome="malformed", **asked))
                raise                                           # expected_shape makes it ApiUnavailable
            extra = {"rows": rows, "drifted": drifted} | {f"dropped_{k}": v for k, v in drops.items()}
            if rows and not page.hits and drifted:
                # a field missing or retyped on EVERY row kept is a changed answer, not an empty universe: never
                # cached, never "ok" — cached, it would read as "no French companies" for a week
                self._record(_row("query", "recherche_entreprises", url=SEARCH_URL, outcome="malformed",
                                  query=described, meta=meta | extra))
                raise ApiUnavailable(f"{self.name}: every row of the answer failed a field check — its shape has "
                                     "changed")
            if page.hits and not drifted:
                # register data only, before any run's filter. Never an empty page (count() would disagree with it
                # for a week: a re-index answers 0 for a query that has companies) and never a page with a drifted
                # field (a partial answer would read as the whole page): both are asked again next time
                self._cache_put(key, page)
            outcome = "ok"
        listed = bool(page.hits) or bool(extra.get("rows"))    # the register's rows, before this run's filters or ours
        known_dropped, person_dropped, screened_dropped = self._apply_run(page)
        extra["dropped_known_name"] = known_dropped
        if person_dropped:
            extra["dropped_person_name"] = extra.get("dropped_person_name", 0) + person_dropped
        if screened_dropped:
            extra["dropped_screened_name"] = screened_dropped
        total = page.total
        self._record(_row("query", "recherche_entreprises", url=SEARCH_URL, outcome=outcome, query=described,
                          meta=meta | {"kept": len(page.hits)} | extra
                          | ({"total": total, "total_capped": total >= TOTAL_CAP} if total is not None else {})))
        await self._bridge(page.hits)
        page.hits.sort(key=lambda h: 0 if getattr(h, "website_hint", "") else 1)   # hints first; stable otherwise
        for h in page.hits:
            self._record(_row("hit", "recherche_entreprises", url=h.source_url, title=h.name,
                              snippet=self._snippet(h), outcome="ok",
                              meta={"siren": h.orgnr, "hint": bool(getattr(h, "website_hint", "")),
                                    "band": getattr(h, "band_code", ""), "updated": getattr(h, "updated", "")}))
        if (listed and not page.hits and total is not None and (q.page + 1) * PER_PAGE < total
                and q.page + 1 < MAX_PAGE):
            # Brreg's rule (registers.py): a page whose every row the filters dropped (sole traders, a run of withheld
            # rows, the run's known names) is not the end of the register while the answer counts rows past it — read
            # empty, the ladder marked France spent for the run. The last page, or the 10 000-row window's, still ends
            # it. Not cached: the cache holds register rows, and an empty page is never written (above)
            return RegisterPage([], total, more=True)
        return page

    # -- parsing -------------------------------------------------------------------------------

    def _parse(self, data: Any) -> tuple[RegisterPage, dict[str, int], int, int]:
        """``(page, drops by reason, rows read, rows with a DRIFTED field)``. The page holds register data only —
        what every run may see; the run's own known names are applied after it (and after the cache)."""
        if not isinstance(data, dict):
            raise TypeError("search answer")
        results = data["results"]
        if not isinstance(results, list):
            raise TypeError("results")
        total = _total(data["total_results"])
        drops = dict.fromkeys(_DROPS, 0)
        drifted = 0
        hits: list[RegisterHit] = []
        seen: set[str] = set()
        for row in results[:PER_PAGE]:
            if not isinstance(row, dict):
                raise TypeError("row")
            reason, drift, hit = self._hit(row, seen)
            drifted += drift
            if hit is None:
                drops[reason] += 1
            else:
                seen.add(hit.orgnr)
                hits.append(hit)
        return RegisterPage(hits, total), drops, min(len(results), PER_PAGE), drifted

    def _hit(self, row: dict[str, Any], seen: set[str]) -> tuple[str, bool, FranceHit | None]:
        """``(drop reason, drifted, hit)``. A value that fails is a drop; a value MISSING or of the wrong type is
        also a drift — the answer's shape moved — and a page of nothing but those is refused (see
        :meth:`_enumerate`)."""
        table = codes()
        siren = row.get("siren")
        if not isinstance(siren, str):
            return "id", True, None
        if not _SIREN.fullmatch(siren):
            return "id", False, None
        if siren in seen:
            return "duplicate", False, None
        for key, want, reason in (("etat_administratif", "A", "inactive"), ("statut_diffusion", "O", "withheld")):
            value = row.get(key)
            if not isinstance(value, str):
                return reason, True, None
            if value != want:
                return reason, False, None                      # ceased; or asked not to be published
        form = row.get("nature_juridique")
        if not isinstance(form, str):
            return "legal_form", True, None
        if form not in table.legal_forms:
            return "legal_form", False, None                    # a sole trader is a person; a club is not a lead
        raw = (row.get("nom_raison_sociale"), row.get("nom_complet"))
        if not any(isinstance(v, str) for v in raw):
            return "name", True, None
        written = raw[0] if _text(raw[0], MAX_NAME) else raw[1]              # the legal name; else the full one
        name = _contact_free(_text(written, MAX_NAME), written)
        if not name or _hides_instruction(name, written):
            return "name", False, None
        if _named_after_persons(form, name):
            return "person_name", False, None                   # a partnership named after its partners
        siege = row.get("siege") if isinstance(row.get("siege"), dict) else {}
        raw_band = row.get("tranche_effectif_salarie")
        band = raw_band if isinstance(raw_band, str) and raw_band in table.tranches else ""
        raw_category = row.get("categorie_entreprise")
        category = raw_category if isinstance(raw_category, str) and raw_category in _CATEGORIES else ""
        naf = _code(row.get("activite_principale"), _NAF_OUT)
        raw_band_year = row.get("annee_tranche_effectif_salarie")
        raw_category_year = row.get("annee_categorie_entreprise")
        band_year = _year(raw_band_year) if band else ""
        category_year = _year(raw_category_year) if category else ""
        # a year that is there and impossible (2099, 1901, a fullwidth digit) is a drifted field, like a retyped one
        drift = bool((band and raw_band_year is not None and not band_year)
                     or (category and raw_category_year is not None and not category_year))
        return "", drift, FranceHit(
            name=name, orgnr=siren, website="", employees=None,
            city=_place(siege.get("libelle_commune")),
            sector=f"NAF {naf}" if naf else "", country="FR", register=self.name, licence=self.licence,
            source_url=ANNUAIRE_URL.format(siren=siren),
            employee_band=band_label(band) if band else "", band_code=band,
            band_year=band_year, category=category, category_year=category_year,
            legal_form=form, naf=naf, naf25=_code(row.get("activite_principale_naf25"), _NAF_OUT),
            updated=_updated(row.get("date_mise_a_jour_insee")))

    @staticmethod
    def _snippet(h: RegisterHit) -> str:
        """A fixed template over structured fields — Phiuto's words, never the register's text."""
        naf, band = getattr(h, "naf", ""), getattr(h, "employee_band", "")
        year, category = getattr(h, "band_year", ""), getattr(h, "category", "")
        parts = [f"NAF {naf}"] if naf else []
        if band:
            parts.append(f"{band} salaried staff" + (f" ({year})" if year else ""))
        if category:
            parts.append(category)
        return " · ".join(parts)

    # -- cache and bridge ----------------------------------------------------------------------

    def _cache_put(self, key: str, page: RegisterPage) -> None:
        _write_cache(self.store, key, {"hits": [asdict(h) for h in page.hits], "total": page.total})

    def _cache_get(self, key: str) -> RegisterPage | None:
        """The reduced rows, REBUILT from validated fields with the rules of today (:meth:`_rebuild`: the legal
        forms, the partnership tests, the number, code and text shapes) — never ``FranceHit(**stored)``, so a row a
        rule has since changed, an older version wrote or a tampered store holds cannot leave by the cache. A row
        that does not survive is dropped; a page none of whose rows survives is a miss, and so is one in a shape this
        code did not write. The run's known names are applied by the caller."""
        data = _read_cache(self.store, key)
        if not isinstance(data, dict):
            return None
        try:
            rows, total = data["hits"], data["total"]
            if not isinstance(rows, list):
                return None
            hits = [h for row in rows if (h := self._rebuild(row)) is not None]
        except (KeyError, TypeError, ValueError):
            return None
        if rows and not hits:
            return None
        return RegisterPage(hits, total if isinstance(total, int) and not isinstance(total, bool) and total >= 0
                            else None)

    def _rebuild(self, stored: Any) -> FranceHit | None:
        """One cached row as a :class:`FranceHit`, every field re-derived by the validator :meth:`_hit` uses (the
        band from its code, the source URL from the SIREN, the register and licence from this class); ``None``
        when the row is not one this module could have written today."""
        if not isinstance(stored, dict):
            return None
        table = codes()
        orgnr, form = stored.get("orgnr"), stored.get("legal_form")
        name = _contact_free(_text(stored.get("name"), MAX_NAME))
        if not (name and isinstance(orgnr, str) and _SIREN.fullmatch(orgnr) and isinstance(form, str)
                and form in table.legal_forms) or _named_after_persons(form, name):
            return None
        raw_band, raw_category = stored.get("band_code"), stored.get("category")
        band = raw_band if isinstance(raw_band, str) and raw_band in table.tranches else ""
        category = raw_category if isinstance(raw_category, str) and raw_category in _CATEGORIES else ""
        naf = _code(stored.get("naf"), _NAF_OUT)
        return FranceHit(
            name=name, orgnr=orgnr, website="", employees=None, city=_as_place(_text(stored.get("city"), MAX_CITY)),
            sector=f"NAF {naf}" if naf else "", country="FR", register=self.name, licence=self.licence,
            source_url=ANNUAIRE_URL.format(siren=orgnr),
            employee_band=band_label(band) if band else "", band_code=band,
            band_year=_year(stored.get("band_year")) if band else "",
            category=category, category_year=_year(stored.get("category_year")) if category else "",
            legal_form=form, naf=naf, naf25=_code(stored.get("naf25"), _NAF_OUT),
            updated=_updated(stored.get("updated")))

    async def _bridge(self, hits: list[RegisterHit]) -> None:
        """Fill ``website_hint`` from Wikidata, for the rows this run keeps (a withheld row's SIREN is never
        sent). Never raises; a row it cannot fill keeps ``""`` and the ladder resolves it its own way. A per-run
        BREAKER: the first answer that is not one (a timeout, a 429, a 5xx, a broken body, a queue that never
        cleared) closes the bridge for the rest of the run — only its cache answers from then on — so a Wikidata
        that is slow or has said 429 costs the run ONE deadline, not one per page, and is never hit again."""
        if not self.websites or not hits:
            return
        rows: list[SourceRow] = []
        live = self._wikidata_calls < MAX_WIKIDATA_CALLS and not self._wikidata_down   # else: the cache only
        sites = await wikidata_websites(self.api, [h.orgnr for h in hits], store=self.store, sources=rows,
                                        live=live, skipped="down" if self._wikidata_down else "capped",
                                        names={h.orgnr: h.name for h in hits}, known=self.known, allow=self.allow)
        self._wikidata_calls += sum(1 for r in rows if r.outcome not in ("cached", "capped", "down"))
        if any(r.outcome not in _WD_HEALTHY for r in rows):
            self._wikidata_down = True
        for r in rows:
            self._record(r)
        for h in hits:
            if isinstance(h, FranceHit):
                h.website_hint = sites.get(h.orgnr, "")


__all__ = ["CODES_PATH", "FR_HOSTS", "FranceHit", "LANE", "MAX_COUNT_CELLS", "MAX_NAF_CODES", "MAX_PAGE",
           "MAX_SEARCH_CALLS", "MAX_SIRENS", "MAX_SPLIT_CALLS", "MAX_WIKIDATA_CALLS", "NAMES_PATH", "PER_PAGE",
           "QUEUE_ALLOWANCE_S", "RechercheEntreprises", "TOTAL_CAP", "WD_CACHE_HOURS", "band_bounds", "band_label",
           "codes", "names", "naf_codes", "size_bands", "size_range", "wikidata_websites"]
