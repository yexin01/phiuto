"""``site.timeline`` — dated site-change events: a new market section, a pricing or integrations page.

A seller's best opening line is a dated one: "your sitemap dates your whole Norwegian section to this
year", "your Zapier integration page was first archived in May". The prospect's own site says when it
changed, twice over and for free, and this module reads both — no model, no key, no cost:

=================  ==========================================  =========  ==============================
rung               source                                      default    what a date means
=================  ==========================================  =========  ==============================
first party        the site's own ``robots.txt`` ``Sitemap:``   on         ``<lastmod>``: when the site says
                   lines and XML sitemap (sitemaps.org 0.9)                the page last CHANGED
Internet Archive   Wayback CDX server, ``web.archive.org``      off        the first capture: when the
                   (keyless)                                               Archive first SAW the page
=================  ==========================================  =========  ==============================

Neither date is a publication date, and nothing here says "launched". A date alone is a weak signal: the
signals made from one are scored as unverified AND unread — halved once more (:data:`DATE_ONLY_FACTOR`) — so the
most a fresh one can score is 0.175 (expansion) or 0.15 (product launch), below both routing floors. A ``lastmod`` is a last-modified
stamp, so a single page's date is reported as exactly that — "the site's own sitemap dates this page to
{date}" — and never as new. Only a whole locale section is read as recent from a sitemap, and only when
the evidence is complete: three or more distinct pages, every one dated inside the 18-month window, none
of the section's pages listed undated, no sitemap file that could hold more of its pages left unread
(skipped for the cap, compressed, failed, truncated, a nested index), on a site whose sitemap also carries
older dates, and at most three such sections at once (more is a CMS re-stamping everything). It is dated
by its EARLIEST page, and the summary says what was observed ("their sitemap dates every page of their
Norwegian section within the last 18 months"), because a section launched years ago whose few pages were
all edited recently looks the same. A sitemap file whose dates are more than 80 % one value, or all
"today", is no evidence at all (Google's own rule: lastmod is used only when it is "consistently and
verifiably accurate"). The Archive rung asks for the EARLIEST capture the Archive holds of each section
landing page and of the site's home page, and says "first archived by the Internet Archive on {date}" as
NEW only when that capture falls inside the window, at least 90 days after the Archive's earliest capture
of the site itself (else it is the Archive first finding the site, not the page), not on a day it
first captured three or more sections at once (its first crawl of a directory), and only when the company's
OWN sitemap lists that very page (:func:`_corroborate`): anyone can ask the Archive to capture a page (Save
Page Now), and a site that answers 200 for every path gets a "first capture" for a page it does not have. A locale section is never
read as an expansion when the company's home market is unknown, and a directory in one of the home
country's own official languages (a Finnish company's ``/sv/``) is home. Archived snapshot BODIES are
never fetched: no page text of any kind enters the run here.

Bounded by the wall clock, not only by counts: every gateway fetch runs under the first-party rung's
deadline and every Archive question under its own total timeout (httpx's ``timeout`` is per read, and a
slowly streamed answer never trips it); both rungs together stop at :data:`TIMELINE_DEADLINE_S`, and a
rung still running then is cancelled while the other rung's events and every provenance row are kept —
so the caller's ``quietly()`` facade, whose timeout must be larger, never throws finished work away.
An Archive question's clock starts when its request is about to go out: the process-wide politeness queue
is served first, outside it (:func:`_wait_to_start`), so queueing is never counted as the Archive timing out.
After the Archive refuses (a 403, a 429, any 5xx), or fails :data:`WAYBACK_TRIP_TIMEOUTS` times in a row (a
timeout, a dropped connection, an answer that is not the CDX shape), nobody in the run asks it again; one
odd answer (a 400 for one host) is that company's own.

Nothing here runs on the event loop for longer than a few milliseconds. A sitemap holds up to 5000 entries
and a hostile site chooses them, so everything per entry — cleaning, classifying, ranking the children of an
index, scanning a CDX answer — is a pure function of strings run in a worker thread; only lxml's parse and the
per-entry scan are ever long, and lxml is fed in pieces because it holds the GIL for a whole call. No regex
backtracks over attacker text (a DOCTYPE is refused by three C-speed substring counts).

A page inside a locale section is its own fact, never folded into the main page's: ``/pricing`` and
``/no/priser`` are ``pricing`` and ``pricing:NO`` ("Norwegian pricing page"), each with its own date.

Provenance: the gateway records every fetch it makes; this module adds one QUERY row per sitemap file (its
outcome, entry counts, trust) and per Archive question, and one hit row per fact — never ``fetch`` rows, which
would list every file twice and which the explorer shows as failed fetches whenever the outcome is not one it
knows (``skipped_cap``, ``deadline``).

Sources and terms, as found on 2026-09-29. Sitemaps are the company's own public files, read through the
gateway (robots.txt, SSRF rules, deny-list, politeness) like any page of theirs. The CDX server is keyless;
its rate is undocumented (the research sweep kept to about one request a second) and the Internet
Archive announced new protections against high-volume automated traffic on 2026-09-15; its terms page
could not be read (unclear), and ``web.archive.org/robots.txt`` answers 404. That is why the Archive rung
is OFF unless the caller turns it on (a founder decision, proposed in the integration note), asks ONE
question per company (and once more only after a timeout), and only through
:class:`~phiuto.apiclient.ApiClient` with :data:`TIMELINE_HOSTS`.

Shapes verified against the live endpoint on 2026-09-29 (twelve GETs to ``web.archive.org/cdx/search/cdx``,
sinch.com as the large-site case): ``output=json`` answers a JSON array whose first row is the field names
(``["original", "timestamp"]``) and then one row per URL key; ``collapse=urlkey`` keeps each key's EARLIEST
capture (a history-wide question returned exactly the timestamps a question bounded to before the window
did); ``matchType=host`` on the bare domain returns ``www.`` URLs too; ``filter=original:<regex>`` is a Java
regex matched against the WHOLE value (``original:pricing`` matched nothing), repeatable, and accepts
``(?i)`` and the module's section-page regex; no match is ``[]``; a bad parameter is HTTP 400 with an
empty body. Latency on the large site: 0.7-13 s per question, one question over 30 s. A thirteenth GET,
after review round 1, closed the one open item: the home-page alternative the regex gained there
(``https://host/``, for the baseline) is accepted by the live server on a small site (200, two rows, the home
page's earliest capture among them, 10 s, a 1.4 kB URL). Chromium's XML viewer page (what the gateway's browser
tier hands back for a short XML file it took for an empty JavaScript shell) was observed locally, not on a public
host: the file's own markup sits whole in ``<div id="webkit-xml-viewer-source-xml">`` (:func:`_viewer_source`;
fixture ``rendered_xml_viewer.html``). The sitemap shapes (``sitemapindex``/``sitemap``, ``urlset``/``url``,
``loc``, ``lastmod``) are the protocol's and the research sweep's (sinch.com's index, 2026-09-28); no
company sitemap was fetched while this was built.

Whose site. The company's own host is its ``website``'s host (else ``domain``): an apex and its ``www.``
twin, or ONE subdomain host — a shop on ``acme-bygg.wixsite.com`` is that host only, and the Archive is
asked about that host, never about ``wixsite.com``. A shared-hosting platform's own host, and a host whose
tenants live under a path (``sites.google.com``, ``github.com``), yield nothing; so does a deny-listed social
host (``instagram.com``, ``x.com`` …: nobody's company site) and a host that reads as a person's — a label like
``anna-svensson`` (``webflow.io`` tenants are mostly personal sites), or one carrying a word of a name the run
knows, judged as a reader sees it (punycode decoded, digits out): the engine's Ruling 61 gate keys on
``company.domain``, which for a tenant is the platform, so the label this module chose never met it. A host
whose Unicode form IDNA2003 and IDNA2008 read differently (``ß``, ``ς``, joiners: ``straße.de`` is not
``strasse.de``) yields nothing.

The root is the first robots-listed sitemap that answers as one, else ``/sitemap.xml`` — a stale first line (a 404, an
HTML soft-404) does not end the rung, at most :data:`MAX_ROOT_TRIES` files are tried, and one that failed or was not a
sitemap is a gap. A page listed more than once, with different dates, is one page dated by its EARLIEST listing (a
conflict is read against recency, whichever listing comes first). Three or more pages of one file dated within a day
of the fetch are a generation stamp (a sitemap rendered per request, ``lastModified: new Date()``) and carry no date:
"today" is the sitemap's clock, not the page's. A site that told Phiuto to keep out (a ``robots_refused`` that
is not transient, or ``blocked``, on a file of its own; a plain 429 is neither) is reported as refusing: the Internet
Archive's facts about it are set aside (the question is asked at the same time as the site's robots.txt is read, so
its host name has already gone to the Archive; only the answer is dropped).

Personal data: none is asked for and none leaves. A path is a person page when any segment is one of the
table's person words (/team, /people, /about/leadership, /medarbetare, /author/, /profile/ …) or a handle
(``@name``, ``~name``); such a URL is never classified, never fetched, never counted and never returned.
Its DATE is used, without the URL: a person page (or a URL this module refused) of a locale section that is
old, or undated, is evidence that the section is not new — the sitemap says it existed — and it is kept as
just a date and a market, never stored as a page.
A sitemap FILE is fetched only when it is on the company's own host, named like a sitemap (its name holds
"sitemap", or it is an ``.xml`` file) in WORDS OF THE TABLE ONLY, in EVERY segment of its path, the directories as
much as the file — ``page-sitemap.xml``, ``sitemaps/en/pages.xml`` — never a word namesafe cannot judge
(``anna-sitemap.xml``, ``AnnaLindqvist.xml``, ``lindqvist.xml``, ``lindqvist/sitemap.xml``: the gateway records every
URL it fetches, so a file named after a person is not opened), never a path with a character outside ASCII once
accents are folded (a name in Cyrillic, CJK, Arabic or Greek has no vocabulary here to be checked against) or a
segment that folds to no word at all, with no person word, fewer than seven digits
in its path and query however they are spaced (a phone number, a personnummer), no query but a plain pagination
key whose value is a number of at most four digits, a locale or a sitemap word (``?page=2``, ``?lang=sv-se``; never
``?page=svensson-anna``), and passes ``namesafe.safe_url``; a redirect that lands on a person page is not read. Only the ``loc`` and ``lastmod`` of a sitemap entry are read — image titles
and every other extension are ignored. The only URLs that leave are a section's own landing page, built
of table words (locale, container, class slug) and at most one vendor slug from PHIUTO'S OWN vendor tables
(an integrations page for any other slug is never reported: a title-cased slug in Phiuto's voice is how
"Your Phiuto Account Is Suspended" or a phone number would get in — Ruling 45); every returned URL also
passes ``namesafe.safe_url``, and provenance rows record URLs through it. The gateway's page cache keeps
the sitemap files it fetched, as it already does for ``qualify``'s sitemap read.

Final review round (2026-09-30). What leaves this module is Phiuto's own words (the class labels, a vendor's name from its
tables, the fixed summaries, dates it parsed) and two kinds of string a third party writes: a URL (a sitemap ``loc``, an
Archive ``original``) and the company's own host. A locale segment or a vendor slug of a URL never leaves as written: the
label is the rule table's word for it, and an ``integrations/<slug>`` page is reported only for a slug in Phiuto's vendor
tables. Both are now screened in addition to ``namesafe`` and ``is_person_path``, by ``extras_types``' second screen
(:func:`_shown_url`, :func:`host_reads_personal`): a URL is refused when, once its entities and percent-escapes are undone, it
holds whitespace, a control or an invisible character (``%20``, ``%09``, ``%0a``, ``%e2%80%8b``: :func:`_hides`, applied inside
:func:`_clean_url`, so a page that hides is "refused: still a page of its section" like any odd one, and a sitemap FILE that hides
is a gap, never a read); a URL that leaves also carries no contact detail and its words, capitalised one by one, name nobody;
a host is read as a person's when its labels' words do (``andy-karlsson``, ``4nders-k4rlsson``). The last gate before an event
leaves (:func:`_event_shown`) re-reads the finished event: class key, kind and market in the table's spellings, the label
through ``extras_types.screen_text``, both links, and ``observed_at`` as an ISO timestamp or empty (:func:`_stamp`); the same
checks stand in front of every signal (:func:`_signal_shown`), whatever built the facts.
"""

from __future__ import annotations

import asyncio
import html
import json
import logging
import re
import time
import unicodedata
import weakref
from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal, Protocol
from urllib.parse import quote, unquote, urlsplit

from lxml import etree
from pydantic import BaseModel, Field

from . import namesafe
from .apiclient import ApiClient, ApiUnavailable, expected_shape
from .extras_types import SourceRow, contact_shaped, name_shaped, screen_text, slug_names_someone
from .gateway import DENY_HOSTS
from .llm import BudgetExceeded
from .models import Evidence, Signal, SignalType, registrable_domain
from .urls import ascii_host

log = logging.getLogger("phiuto.timeline")

RULES_PATH = Path(__file__).parent / "data" / "timeline_rules.json"

# ── the Internet Archive ─────────────────────────────────────────────────────
TIMELINE_HOSTS = frozenset({"web.archive.org"})
WAYBACK_CDX = "https://web.archive.org/cdx/search/cdx"
WAYBACK_CAPTURE = "https://web.archive.org/web/{ts}/{url}"
WAYBACK_MIN_INTERVAL_S = 1.0     # ~1 request a second: the ApiClient the caller builds for TIMELINE_HOSTS, and our own start gate
WAYBACK_TIMEOUT_S = 25.0         # one question, WALL CLOCK (live: 0.7-13 s; once more than 30 s)
WAYBACK_RETRY_MIN_S = 8.0        # the retry after a timeout is asked only with this much of the rung's time left
WAYBACK_ROWS = 1500              # rows asked for; a full answer is treated as truncated and claims nothing
WAYBACK_MAX_REQUESTS = 2         # per company: one question, and one retry only after a timeout
WAYBACK_TRIP_TIMEOUTS = 4        # consecutive timeouts, across the run, after which the run stops asking
ARCHIVE_SWEEP_MIN = 3            # sections first captured on one day: the archive's first crawl, not news
ARCHIVE_BASELINE_GAP_DAYS = 90   # a section first captured this soon after the site itself was is not new
WAYBACK_KINDS = frozenset({"market", "pricing", "integrations"})     # the kinds a signal can come from

# ── the first-party rung ─────────────────────────────────────────────────────
WINDOW_DAYS = 548                # 18 months
MAX_CHILD_SITEMAPS = 5           # after one index (or one robots-listed urlset)
MAX_ROOT_TRIES = 3               # robots-listed sitemaps (then /sitemap.xml) tried before one answers as a sitemap
MAX_ROBOTS_SITEMAPS = 10         # Sitemap: lines read from robots.txt
MAX_URLS_SCANNED = 5000          # sitemap entries read per company, all files together
MAX_SITEMAP_CHARS = 2_500_000    # per file: the gateway's own page cap
MAX_SITEMAP_TAGS = 300_000       # "<" in one file: a real 2.5 MB sitemap has fewer, an element flood more
MAX_ROBOTS_CHARS = 512 * 1024
MAX_URL_CHARS = 300
SECTION_MIN_PAGES = 3            # a locale section is read as recent only with this many distinct dated pages...
HISTORY_MIN_SHARE = 0.2          # ...on a site whose sitemap dates at least this share of pages before the window
MAX_NEW_SECTIONS = 3             # more "new" sections at once is a re-stamp, not an expansion
UNIFORM_SHARE = 0.8              # a file whose dates are more than this share one value is not evidence
UNIFORM_MIN_ENTRIES = 5
STAMP_DAYS = 1                   # a date this close to the fetch day, shared by STAMP_MIN_ENTRIES pages of one file...
STAMP_MIN_ENTRIES = 3            # ...is a generation stamp (a sitemap rendered per request), not an edit
MAX_FILE_DIGITS = 7              # digits, separators ignored, in the path and query of a sitemap file we will fetch

# ── the wall clock (the facade's quietly() timeout must exceed TIMELINE_DEADLINE_S + DRAIN_S) ──
SITEMAP_DEADLINE_S = 36.0        # the first-party rung, in-flight fetches included
ARCHIVE_DEADLINE_S = 36.0        # the Archive rung, its retry included
TIMELINE_DEADLINE_S = 40.0       # both rungs: a rung still running then is cancelled, its rows kept
DRAIN_S = 1.0                    # how long a cancelled rung gets to record its in-flight row

# ── output ───────────────────────────────────────────────────────────────────
MAX_EVENTS = 12
MAX_VENDOR_FACTS = 3
MAX_SIGNALS = 3
DATE_ONLY_FACTOR = 0.5           # a signal read from a date alone: scored, then halved once more

# ── per run (the caller holds one TimelineBudget per run) ────────────────────
RUN_MAX_GATEWAY_FETCHES = 140    # 20 companies at the 7-fetch per-company maximum
RUN_MAX_WAYBACK_REQUESTS = 40    # 20 companies at 2 questions each

_PER_COMPANY_FETCHES = 2 + MAX_CHILD_SITEMAPS        # robots.txt, one root sitemap, the children
_KINDS = ("pricing", "integrations", "trust", "careers", "changelog", "customers", "partners")
_SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_VENDOR = re.compile(r"(?=[a-z0-9-]{2,60}$)(?![0-9-]+$)[a-z0-9]+(?:-[a-z0-9]+){0,4}")
_LANG_REGION = re.compile(r"([a-z]{2})-([a-z]{2})")
_DOMAIN = re.compile(r"(?=.{4,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?")
# never in a URL this module repeats: whitespace, controls, bidi and zero-width marks, quotes, markup
_UNSAFE = re.compile("[\x00-\x20\x7f-\x9f­؜ᅟᅠ឴឵᠎​-‏ -‮"
                     "⁠-⁯﻿<>\"'`\\\\{}|^\ud800-\udfff]")
# IDNA2003 (Python's "idna" codec) maps these away; IDNA2008 (registries, browsers, httpx) keeps them — so
# "straße.de" would become someone else's "strasse.de"
_IDNA_DEVIATIONS = frozenset("ßς‌‍")
_LASTMOD = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})(?:[T ][0-9]{2}:[0-9]{2}(?::[0-9]{2}(?:\.[0-9]{1,9})?)?"
                      r"(?:Z|[+-][0-9]{2}:?[0-9]{2})?)?")
_TS = re.compile(r"([0-9]{4})([0-9]{2})([0-9]{2})([0-9]{2})([0-9]{2})([0-9]{2})")   # ASCII digits: \d is every script
_DECL = re.compile(r"\s*<\?xml[^>]*\?>")          # matched against the first _DECL_HEAD characters only
_DECL_HEAD = 400
_PARSE_CHUNK = 32 * 1024
# Chromium's XML viewer page, as the gateway's browser tier returns it for a short XML file (see _viewer_source)
_VIEWER_OPEN = '<div id="webkit-xml-viewer-source-xml">'
_VIEWER_CLOSE = '</div><div class="header">'
_XML_OPTIONS: dict[str, Any] = dict(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False,
                                    dtd_validation=False, remove_comments=True, remove_pis=True)
_INDEX_PAGES = {"index.html", "index.htm", "index.php"}
# a sitemap file's query: a plain pagination key, and a value that is a small number or a word of sitemap
# vocabulary — never a name, an e-mail, a phone number (_query_ok)
_PAGE_KEY = r"(?:page|p|sitemap|type|lang)=[a-z0-9_-]{1,24}"
_SITEMAP_QUERY = re.compile(rf"{_PAGE_KEY}(?:&{_PAGE_KEY}){{0,2}}", re.I)
_QUERY_NUMBER = 4                                # digits a pagination number may have
_FILE_WORDS = frozenset({
    "sitemap", "sitemaps", "index", "xml", "wp", "all", "main", "site", "www", "default", "root", "map", "misc",
    "other", "general", "custom", "local", "cat", "type",
    # the nouns real sitemap files are named after (a file of any OTHER word is never fetched: it could be a name)
    "doc", "docs", "documentation", "help", "support", "resource", "resources", "guide", "guides", "learn", "academy",
    "library", "review", "reviews", "tutorial", "tutorials", "job", "jobs", "legal", "terms", "privacy", "company",
    "about", "contact", "feature", "features", "case", "cases", "study", "studies", "story", "stories", "app", "apps",
    "plugin", "plugins", "template", "templates", "community", "forum", "forums", "release", "releases", "note",
    "notes", "update", "updates", "roadmap", "status", "developer", "developers", "api", "sdk", "lp", "pt", "section",
    "sections", "content", "core", "primary", "secondary", "store", "shop", "taxonomy", "taxonomies", "attachments",
    "posttype", "v", "old", "new", "archive", "archived", "backup", "current", "latest", "recent", "legacy", "temp",
    "test", "staging", "live", "prod", "dev", "dynamic", "static", "portfolio", "service", "services", "testimonial",
    "testimonials", "location", "locations", "collection", "collections", "blogs", "project", "projects", "work",
    "works", "gallery", "download", "downloads", "faq", "faqs",
    # the same nouns in the languages of the sites this is read for
    "produkt", "produkter", "produkte", "sida", "sidor", "sider", "seite", "seiten", "kunskapsbank", "kunskap",
    "vidensbank", "tjenester", "tjanster", "losningar", "losninger", "losungen", "kunder", "kunden", "kundcase"})

# ── the rule table ───────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Rules:
    locales: dict[str, str]              # a bare locale segment → ISO market
    neutral: frozenset[str]              # locale segments that name no market ("en", "global")
    region_aliases: dict[str, str]
    region_languages: frozenset[str]     # the language half a language-region segment must carry
    markets: dict[str, str]              # ISO → English name, for labels
    market_names: dict[str, str]         # a folded country name (English or native) → ISO
    official: dict[str, frozenset[str]]  # ISO → the bare language segments that are the home country's own
    languages: dict[str, str]            # a bare locale segment that is a language code → the language
    slug_kind: dict[str, str]            # a class slug → its kind
    kind_slugs: dict[str, tuple[str, ...]]
    containers: frozenset[str]
    person: frozenset[str]
    prefer: frozenset[str]
    avoid: frozenset[str]
    vendors: dict[str, str]              # a vendor slug → how the vendor writes its name
    shared_suffixes: frozenset[str]      # platforms whose tenants each get a subdomain
    path_hosts: frozenset[str]           # hosts whose tenants live under a path


def _fold_name(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text or "")
    folded = " ".join("".join(c for c in folded if not unicodedata.combining(c)).casefold().split())
    return folded.removeprefix("the ")


@lru_cache(maxsize=2)
def load_rules(path: Path = RULES_PATH) -> Rules:
    data = json.loads(path.read_text(encoding="utf-8"))
    slug_kind: dict[str, str] = {}
    for kind in _KINDS:
        for slug in data["classes"][kind]:
            if not _SLUG.fullmatch(slug) or slug in slug_kind:
                raise ValueError(f"timeline rule slug {slug!r} is malformed or claimed twice")
            slug_kind[slug] = kind
    locales = {str(k): str(v) for k, v in data["locales"].items()}
    markets = {str(k): str(v) for k, v in data["markets"].items()}
    bad = [k for k, v in locales.items() if v not in markets or not re.fullmatch(r"[a-z]{2,3}", k)]
    official = {str(k): frozenset(map(str, v)) for k, v in data.get("official_languages", {}).items()}
    names = {_fold_name(v): k for k, v in markets.items()}
    names.update({_fold_name(str(k)): str(v) for k, v in data.get("market_names", {}).items()})
    bad += [k for k in official if k not in markets] + [f"{k}→{v}" for k, v in names.items() if v not in markets]
    if bad:
        raise ValueError(f"timeline locale rules name no known market: {bad}")
    return Rules(
        locales=locales, neutral=frozenset(data["neutral_locales"]),
        region_aliases={str(k): str(v) for k, v in data.get("region_aliases", {}).items()},
        region_languages=frozenset(data.get("region_languages", ())), markets=markets, market_names=names,
        official=official, languages={str(k): str(v) for k, v in data.get("languages", {}).items()},
        slug_kind=slug_kind, kind_slugs={k: tuple(data["classes"][k]) for k in _KINDS},
        containers=frozenset(data["containers"]), person=frozenset(data["person_segments"]),
        prefer=frozenset(data["child_sitemap_prefer"]), avoid=frozenset(data["child_sitemap_avoid"]),
        vendors={str(k): str(v) for k, v in data["vendors"].items()},
        shared_suffixes=frozenset(data.get("shared_hosting", ())), path_hosts=frozenset(data.get("path_hosting", ())))


def home_market_of(value: str) -> str:
    """The ISO market of a home country given as a code or a name — "SE", "se", "Sweden", "Sverige", "the
    United Kingdom", "UK" — or "" when it is none this module knows. ``Company.country`` holds a NAME;
    upper-casing "Sweden" would never equal "SE", and the company's own section would read as an expansion."""
    if not isinstance(value, str):
        return ""
    rules = load_rules()
    folded = _fold_name(value)
    if re.fullmatch(r"[a-z]{2}", folded):
        code = rules.region_aliases.get(folded, folded.upper())
        return code if code in rules.markets else ""
    return rules.market_names.get(folded, "")


# ── classifying a path ───────────────────────────────────────────────────────


@dataclass(frozen=True)
class PageClass:
    """What kind of page a URL is. ``market`` is the ISO country Phiuto reads the locale section as ("" when
    none) — a reading, not a fact: ``/de/`` may serve three countries; ``root`` says the URL IS the section's
    own page (``/pricing``, ``/no/``, ``/integrations/hubspot``) rather than a page inside it — only a root URL
    is ever returned. ``locale`` is the segment itself, kept for the label and left out of equality."""

    kind: str                  # pricing | integrations | trust | careers | changelog | customers | partners | market
    vendor: str = ""           # integrations only: the vendor slug
    market: str = ""
    root: bool = False
    locale: str = field(default="", compare=False)

    @property
    def key(self) -> str:
        """``pricing``, ``integrations/zapier``, ``market/NO`` — and, for a page inside a locale section, the class
        with the market appended: ``pricing:NO``. /pricing and /no/priser are two pages with two dates; folded into
        one key the newer would stand for the main page."""
        if self.kind == "market":
            return f"market/{self.market}"
        base = f"integrations/{self.vendor}" if self.kind == "integrations" and self.vendor else self.kind
        return f"{base}:{self.market}" if self.market else base


@lru_cache(maxsize=8192)
def _fold(segment: str) -> str:
    text = unicodedata.normalize("NFKD", unquote(segment))
    return "".join(c for c in text if not unicodedata.combining(c)).casefold().replace("_", "-")


def _split(url: object) -> tuple[str, list[str]] | None:
    """(host, folded path segments) of an http(s) URL this module may look at; None otherwise."""
    if not isinstance(url, str) or not url or len(url) > MAX_URL_CHARS or _UNSAFE.search(url):
        return None
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").rstrip(".")
    except ValueError:
        return None
    if parts.scheme.lower() not in ("http", "https") or not host:
        return None
    segments = [s for s in (_fold(p) for p in parts.path.split("/")) if s]
    if segments and segments[-1] in _INDEX_PAGES:
        segments.pop()
    return host, segments


@lru_cache(maxsize=4096)
def _denied(host: str) -> bool:
    """A deny-listed social host (the gateway's list): nobody's company site. Cached: a sitemap repeats its host."""
    return registrable_domain(host) in DENY_HOSTS


def _person_segment(segment: str, rules: Rules) -> bool:
    return segment in rules.person or segment.startswith(("@", "~"))


_LENIENT_CHARS = 4096          # how much of a URL the lenient person test reads
_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:")
_PIECES = re.compile(r"[/?#;]")


def _lenient_split(url: str) -> tuple[str, list[str]]:
    """(host, folded path pieces) of ANY string that may hold a URL — a scheme-less one, a relative one, one with a
    space, an apostrophe, a control or a zero-width mark, one over the length cap — read without judging it. Only
    used to answer "is this a person's page?": a URL the strict splitter refuses must not be taken for "not one"."""
    text = url.strip()[:_LENIENT_CHARS].replace("\\", "/")
    head = _SCHEME.match(text)
    if head:
        text = text[head.end():]
    host = ""
    if text.startswith("//"):
        authority, _, text = text[2:].partition("/")
        host = authority.rsplit("@", 1)[-1].split(":", 1)[0].strip().lower()[:253]
    elif "." in text.split("/", 1)[0]:                       # "instagram.com/some.handle": no scheme, a host first
        host = text.split("/", 1)[0].split(":", 1)[0].strip().lower()[:253]
    pieces = (_fold(_UNSAFE.sub("", p)) for p in _PIECES.split(text))
    return host, [p for p in pieces if p]


def is_person_path(url: str) -> bool:
    """A person's page — a profile host, or any path segment the table calls a person page. Never fetched,
    never classified, never stored. A URL the strict splitter refuses (scheme-less, relative, over-long, with a
    space, a quote, a control or a zero-width mark) is read leniently, never taken for "not a person's": a
    caller filtering raw sitemap or link URLs with this function would otherwise let ``/team/o'brien`` through."""
    if not isinstance(url, str):
        return False
    rules = load_rules()
    split = _split(url)
    host, segments = split if split is not None else _lenient_split(url)
    return bool(host) and _denied(host) or any(_person_segment(s, rules) for s in segments)


def _locale(segment: str, rules: Rules) -> tuple[bool, str]:
    """(is a locale segment, its market or ""). A language-region pair counts only when BOTH halves are
    codes: /sv-se/ is Sweden, /wi-fi/, /do-it/ and /on-us/ are words."""
    if segment in rules.neutral:
        return True, ""
    if segment in rules.locales:
        return True, rules.locales[segment]
    m = _LANG_REGION.fullmatch(segment)
    if m and m.group(1) in rules.region_languages:
        region = rules.region_aliases.get(m.group(2), m.group(2).upper())
        if region in rules.markets:
            return True, region
    return False, ""


def classify_path(url: str) -> PageClass | None:
    """The page class of ``url`` (see :class:`PageClass`), or None — for a person page, a URL that is not
    http(s), and every page no class covers."""
    split = _split(url)
    if split is None:
        return None
    return _classify_split(*split, load_rules())[1]


def _classify_split(host: str, segments: list[str], rules: Rules) -> tuple[bool, PageClass | None]:
    """(is a person page, its class) of a URL already split — one split serves both, as a sitemap of five
    thousand entries would otherwise pay for three."""
    if _denied(host) or any(_person_segment(s, rules) for s in segments):
        return True, None
    market, locale, rest = "", "", segments
    is_locale, found = _locale(segments[0], rules) if segments else (False, "")
    if is_locale:
        market, locale, rest = found, segments[0], segments[1:]
    at = 1 if len(rest) > 1 and rest[0] in rules.containers and rest[1] in rules.slug_kind else 0
    if len(rest) > at and rest[at] in rules.slug_kind:
        kind, tail = rules.slug_kind[rest[at]], rest[at + 1:]
        if kind == "integrations" and tail and tail[0] not in rules.slug_kind:
            if not _VENDOR.fullmatch(tail[0]):
                return False, PageClass(kind, market=market, root=False, locale=locale)
            return False, PageClass(kind, vendor=tail[0], market=market, root=len(tail) == 1, locale=locale)
        return False, PageClass(kind, market=market, root=all(t in rules.kind_slugs[kind] for t in tail),
                                locale=locale)
    if market:
        return False, PageClass("market", market=market, root=not rest, locale=locale)
    return False, None


def _is_home(pc: PageClass, home: str, rules: Rules) -> bool:
    """The company's own home section: its market, or a bare directory in one of its official languages."""
    return pc.market == home or (pc.locale in rules.languages and pc.locale in rules.official.get(home, ()))


# ── the second screen (final review 2026-09-30, C1/C2 and the URL whitespace finding) ───────────────────────────
#
# What this module lets out is Phiuto's own words (the class labels, a vendor's name from its tables, fixed templates, dates
# it parsed) and URLs: the company's own host and a path spelled by the rule table's words. The site chooses every URL it
# lists, so a URL is the one string a third party writes here. ``_UNSAFE`` refuses the characters a reader sees; it did not
# refuse the ones a URL HIDES until they are decoded — ``%20`` and ``%09`` (a name after a space in a link that still
# reads as a page of the site), ``%0a``, ``%e2%80%8b`` — nor the ones outside its list (a no-break space, U+3000, a
# variation selector). Every URL is now read as a browser reads it (entities and percent-escapes undone, twice) and refused
# when it holds whitespace, a control or an invisible character; and every URL that leaves the module passes
# ``extras_types``' screen as well as ``namesafe.safe_url``: no contact detail in it, and its words, read one by one, name
# nobody (a slug ``anders-karlsson`` is "Anders Karlsson" to a reader, ``andy-karlsson`` too).
_INVISIBLE = re.compile(
    "[\\s\x00-\x1f\x7f-\x9f\xa0\xad\u034f\u061c\u115f\u1160\u1680\u17b4\u17b5\u180e\u2000-\u200f\u2028-\u202f\u205f-\u206f"
    "\u3000\u3164\ufe00-\ufe0f\ufeff\uffa0\U000e0000-\U000e01ef\ud800-\udfff]")
_WORDS = re.compile(r"[^\W_]+")
_ISO_STAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,9})?(?:Z|[+-][0-9]{2}:[0-9]{2})?")
# the shapes a page class key takes: ``market/NO``, ``pricing``, ``pricing:NO``, ``integrations/zapier``, ``integrations/zapier:NO``
_KEY_SHAPE = re.compile(rf"(?:market/[A-Z]{{2,3}}|(?:{'|'.join(_KINDS)})(?:/[a-z0-9-]{{2,60}})?(?::[A-Z]{{2,3}})?)")


def _decoded(text: str) -> str:
    """``text`` with HTML entities and percent-escapes undone, twice at most: an entity of an escape of a character is still
    that character to a browser."""
    cur = text
    for _ in range(2):
        if "%" not in cur and "&" not in cur:
            break
        nxt = unquote(html.unescape(cur))
        if nxt == cur:
            break
        cur = nxt
    return cur


def _hides(raw: str) -> bool:
    """Does ``raw``, once decoded, hold whitespace, a control character or an invisible one? ``%20`` is a space, ``%0a`` a
    line break, ``%E2%80%8B`` a zero-width space: none of them belongs in the address of a page."""
    return _INVISIBLE.search(_decoded(raw)) is not None


def _stamp(raw: object) -> str:
    """The gateway's ``fetched_at`` when it is an ISO 8601 timestamp, else "": the one string of a fetch that is carried
    into a fact (``observed_at``, ``Evidence.fetched_at``) is a time, never text."""
    return raw if isinstance(raw, str) and _ISO_STAMP.fullmatch(raw) else ""


def _url_words(text: str) -> str:
    """The words of a decoded URL a reader would read, one segment at a time (hyphens, underscores and dots are gaps; a
    digit stays in its word: "4nders" is "Anders" to the leet reading), each capitalised, segments apart by a bar so a
    host's last word and the path's first never read as one name; the scheme and the top-level domain are left out."""
    body = text.split("://", 1)[-1]
    host, _, rest = body.partition("/")
    labels = host.split(".")[:-1] + rest.replace("?", "/").replace("#", "/").split("/")
    parts = (" ".join(w.capitalize() for w in _WORDS.findall(label)) for label in labels)
    return " | ".join(p for p in parts if p)


def _shown_url(url: str, known: frozenset[str] | set[str], allow: frozenset[str]) -> bool:
    """May this URL leave the module? ``namesafe.safe_url`` leaves it whole, nothing in it hides after decoding, it carries
    no contact detail, and its words name nobody (the caller's ``allow`` and Phiuto's vendor names vouch)."""
    if not isinstance(url, str) or not url or _hides(url) or namesafe.safe_url(url, known, allow) != url:
        return False
    text = _decoded(url)
    return (not contact_shaped(text) and not name_shaped(_url_words(text), allow | _vendor_names()[1], known)
            and not slug_names_someone(url, allow | _vendor_names()[1], known))


def _row_origin(url: str) -> str:
    """``scheme://host/`` of ``url``, or "" when it has none."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return ""
    return f"{parts.scheme}://{parts.netloc}/" if parts.scheme and parts.netloc else ""


def _row_url(url: str, known: frozenset[str] | set[str], allow: frozenset[str]) -> str:
    """A URL for a provenance row: cut to its host when its path names someone (``safe_url``), and "" when even that
    cannot be shown."""
    cut = namesafe.safe_url(url, known, allow)
    if cut == url and slug_names_someone(url, allow | _vendor_names()[1], known):
        cut = _row_origin(url)          # a slug that names someone (``karlsson.anders``): the site's origin, as safe_url cuts one
    return cut if _shown_url(cut, known, allow) else ""


# ── hosts and URLs this module repeats ───────────────────────────────────────


@lru_cache(maxsize=2048)
def _ascii_host(host: str) -> str:
    """``host`` in lower-case ASCII (IDNA), or "" for one whose IDNA2003 and IDNA2008 readings differ."""
    host = (host or "").strip().rstrip(".").lower()
    if not host or any(c in _IDNA_DEVIATIONS for c in host):
        return ""
    try:
        return host.encode("idna").decode("ascii").lower()
    except UnicodeError:
        return ""


def _clean_url(raw: object, hosts: frozenset[str], *, keep_query: bool = False, hidden_ok: bool = False) -> str:
    """``raw`` as this module may repeat it — http(s), on the company's own host, no credentials, a default
    port, no fragment (and no query unless asked), the path percent-encoded, and nothing in it that hides once it is
    decoded (``%20``, ``%09``, ``%0a``, ``%e2%80%8b``: :func:`_hides`) — or "" when it is none of that. ``hidden_ok`` is for the
    callers that must tell a sitemap FILE that hides something (a gap: it may hold pages) from one that is not the
    company's (nothing): they check :func:`_hides` themselves."""
    if not isinstance(raw, str):
        return ""
    raw = raw.strip()
    if not raw or len(raw) > MAX_URL_CHARS or _UNSAFE.search(raw) or (not hidden_ok and _hides(raw)):
        return ""
    try:
        parts = urlsplit(raw)
        port = parts.port
    except ValueError:
        return ""
    host = _ascii_host(parts.hostname or "")
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https") or parts.username or parts.password or port not in (None, 80, 443):
        return ""
    if not host or host not in hosts:
        return ""
    try:
        path = quote(unquote(parts.path or "/"), safe="/-._~!$&()*+,;=:@")
        query = quote(unquote(parts.query), safe="=&-._~!$()*+,;:@/?%") if keep_query and parts.query else ""
    except (UnicodeError, ValueError):         # a lone surrogate cannot be encoded: that URL is not ours to repeat
        return ""
    return f"{scheme}://{host}{path}" + (f"?{query}" if query else "")


def _page_key(url: str) -> tuple[str, tuple[str, ...]]:
    """One key per page, whatever variant a sitemap lists it as: scheme, ``www.``, a trailing slash, an
    ``index.html`` and case make no difference — one page counted four times must not make a section."""
    split = _split(url)
    if split is None:
        return url, ()
    host, segments = split
    return host.lower().removeprefix("www."), tuple(segments)


@dataclass(frozen=True)
class _Site:
    site: str                  # the host the Archive is asked about (matchType=host)
    hosts: frozenset[str]      # the hosts whose URLs are the company's own
    base: str                  # the origin its robots.txt and sitemap are read from


def _origin(raw: str) -> tuple[str, str]:
    """(scheme, ASCII host) of a website URL or a bare domain; the host is "" when there is none to read."""
    raw = (raw or "").strip() if isinstance(raw, str) else ""
    if not raw or len(raw) > 2048 or _UNSAFE.search(raw):
        return "https", ""
    if "://" not in raw:
        raw = f"https://{raw}"
    try:
        parts = urlsplit(raw)
        port = parts.port
    except ValueError:
        return "https", ""
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https") or parts.username or parts.password or port not in (None, 80, 443):
        return "https", ""
    host = _ascii_host(parts.hostname or "")
    return scheme, host if _DOMAIN.fullmatch(host) else ""


_DIGITS = re.compile(r"[0-9]+")
_NAME_PROBE = "https://names.invalid/"


def host_reads_personal(host: str, known: frozenset[str] | set[str] = frozenset(),
                        allow: frozenset[str] = frozenset()) -> bool:
    """Does any label of ``host`` (below its TLD) read as a person's — given-surname (``anna-svensson``), or a
    word of a name this run knows — as a reader sees it (punycode decoded) and with the digits out
    (``anna-svensson2``)? The engine's Ruling 61 gate judges ``company.domain``; for a tenant that is the
    platform, so the label this module chose to read never met it. Same test as ``dnsfacts._person_domain``."""
    try:
        shown = host.encode("ascii").decode("idna")
    except UnicodeError:
        shown = host
    for text in dict.fromkeys((shown, _DIGITS.sub("", shown))):
        if any(namesafe.looks_personal("", label) for label in text.split(".")[:-1] if label):
            return True
        probe = f"{_NAME_PROBE}{text}"
        if namesafe.safe_url(probe, known, allow) != probe:
            return True
        # the second screen: the labels' words read one by one, capitalised as a reader reads a name ("andy-karlsson",
        # "4nders-k4rlsson"), which the lower-case host never was to the name net
        if name_shaped(_url_words(f"https://{text}/"), allow, known):
            return True
    return False


def _site(domain: str, website: str, known: frozenset[str] | set[str] = frozenset(),
          allow: frozenset[str] = frozenset()) -> _Site | None:
    """Whose site this is. The website's host (else the domain's): an apex answers for itself and its
    ``www.`` twin; any other host — a tenant on a shared-hosting platform, a company subdomain — for itself
    ONLY, so ``acme-bygg.wixsite.com`` is never read as ``wixsite.com``. None for a platform's own host, a
    host whose tenants live under a path, a deny-listed social host, a host that reads as a person's
    (:func:`host_reads_personal`), and anything that is not a host at all."""
    rules = load_rules()
    scheme, host = _origin(website)
    if not host:
        scheme, host = _origin(domain)
    if not host:
        return None
    bare = host.removeprefix("www.")
    if (_denied(bare) or bare in rules.shared_suffixes or bare in rules.path_hosts
            or any(bare.endswith(f".{p}") for p in rules.path_hosts) or host_reads_personal(bare, known, allow)):
        return None
    tenant = any(bare.endswith(f".{s}") for s in rules.shared_suffixes)
    if not tenant and ascii_host(registrable_domain(bare)) == ascii_host(bare):
        return _Site(bare, frozenset({bare, f"www.{bare}"}), f"{scheme}://{host}")
    return _Site(host, frozenset({host}), f"{scheme}://{host}")


# ── sitemaps ─────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class SitemapDoc:
    kind: str                                            # "index" | "urlset" | "" (not a sitemap)
    entries: tuple[tuple[str, date | None], ...] = ()    # (loc, lastmod)
    truncated: bool = False


_NOT_A_SITEMAP = SitemapDoc("")


def parse_lastmod(text: str, *, today: date | None = None) -> date | None:
    """The date of a W3C ``lastmod`` (``2026-08-14``, ``2026-08-14T10:00:00+02:00``); None for anything
    else, for a date before 1995, and for one more than two days in the future (a parsing error, not a fact)."""
    if not text or len(text) > 40:
        return None
    m = _LASTMOD.fullmatch(text.strip())
    if not m:
        return None
    try:
        day = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None
    today = today or datetime.now(timezone.utc).date()
    return day if date(1995, 1, 1) <= day <= today + timedelta(days=2) else None


def _local(tag: object) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def parse_sitemap(xml: str, *, today: date | None = None, limit: int = MAX_URLS_SCANNED) -> SitemapDoc:
    """``loc`` and ``lastmod`` of a sitemap index or urlset, parsed without a network, a DTD or entity
    expansion; anything else — malformed XML, a feed, a page, a document with a DOCTYPE, a flood of
    elements no sitemap has — is not a sitemap. Pure and synchronous: the rung runs it off the event loop."""
    if (not isinstance(xml, str) or not xml.strip() or len(xml) > MAX_SITEMAP_CHARS
            or xml.count("<") > MAX_SITEMAP_TAGS):
        return _NOT_A_SITEMAP
    # lxml refuses a str that carries its own encoding declaration (see dom.sitemap_urls); the text is decoded
    xml = xml.lstrip("﻿")
    head = _DECL.match(xml[:_DECL_HEAD])
    if head:
        xml = xml[head.end():]
    # A sitemap never needs a DOCTYPE or an ENTITY; an entity bomb always does. Only comments and CDATA may open
    # with "<!": three C-speed counts, where a regex would backtrack over an attacker's whitespace with the GIL held
    # (a worker thread does not help: ``re`` never lets go of it).
    if xml.count("<!") != xml.count("<!--") + xml.count("<![CDATA["):
        return _NOT_A_SITEMAP
    try:
        # fed in pieces: lxml holds the GIL for the whole of one call, so one call over 2.5 MB is 50-100 ms in
        # which nothing else in the process runs, worker thread or not; a piece is a millisecond or two
        parser = etree.XMLParser(**_XML_OPTIONS)
        data = xml.encode("utf-8")
        for at in range(0, len(data), _PARSE_CHUNK):
            parser.feed(data[at:at + _PARSE_CHUNK])
        root = parser.close()
    except (etree.LxmlError, ValueError):
        return _NOT_A_SITEMAP
    name = _local(root.tag)
    if name not in ("sitemapindex", "urlset"):
        return _NOT_A_SITEMAP
    item = "sitemap" if name == "sitemapindex" else "url"
    entries: list[tuple[str, date | None]] = []
    truncated = False
    for element in root.iterchildren(f"{{*}}{item}"):            # filtered in C: other children cost nothing
        if len(entries) >= limit:
            truncated = True
            break
        loc = lastmod = ""
        for child in element.iterchildren("{*}loc", "{*}lastmod"):
            if _local(child.tag) == "loc" and not loc:
                loc = (child.text or "").strip()[:MAX_URL_CHARS + 1]
            elif _local(child.tag) == "lastmod" and not lastmod:
                lastmod = (child.text or "").strip()[:41]
        if loc:
            entries.append((loc, parse_lastmod(lastmod, today=today)))
    return SitemapDoc("index" if item == "sitemap" else "urlset", tuple(entries), truncated)


def lastmod_trustworthy(entries: list[tuple[str, date | None]] | tuple[tuple[str, date | None], ...], *,
                        today: date | None = None) -> bool:
    """Do this file's dates mean anything? Not when more than 80 % of them are one value (a CMS stamping
    every URL alike), and not when every one of them is today or yesterday (a sitemap generated per request).
    Fewer than five dates are too few to judge and pass. A PART of a file stamped with the fetch day passes here and
    is set aside per entry (:func:`_stamped_days`)."""
    dated = [d for _, d in entries if d]
    if today is not None and len(dated) >= 2 and all(abs((today - d).days) <= 1 for d in dated):
        return False
    if len(dated) < UNIFORM_MIN_ENTRIES:
        return True
    return Counter(dated).most_common(1)[0][1] / len(dated) <= UNIFORM_SHARE


def robots_sitemaps(robots_txt: str) -> list[str]:
    """The ``Sitemap:`` URLs of a robots.txt, in order, at most :data:`MAX_ROBOTS_SITEMAPS`; read line by line.
    A byte-order mark before the first line is not part of its field name."""
    out: list[str] = []
    for line in (robots_txt or "")[:MAX_ROBOTS_CHARS].splitlines():
        head, sep, value = line.strip().lstrip("﻿").partition(":")
        if sep and head.strip().casefold() == "sitemap" and value.strip():
            url = value.strip().split()[0]
            if url not in out:
                out.append(url)
                if len(out) >= MAX_ROBOTS_SITEMAPS:
                    break
    return out


# ── the facts ────────────────────────────────────────────────────────────────


class TimelineEvent(BaseModel):
    """One dated observation about one section of the company's own site."""

    date: str                                   # YYYY-MM-DD
    page_class: str                             # "pricing", "integrations/hubspot", "market/NO" …
    kind: str
    market: str = ""                            # ISO country of the section, when it is a locale section
    label: str                                  # Phiuto's words: "Norwegian section", "pricing page"
    url: str                                    # the evidence: the page itself, or the archive capture
    page_url: str                               # the company's own page
    source: Literal["sitemap", "archive"]
    basis: str                                  # "the site's own sitemap dates this page to 2026-08-14"
    detail: str = ""                            # what the date is and is not
    is_new: bool = False                        # the evidence supports "appeared inside the window"
    pages: int = 1                              # distinct dated pages behind the observation
    age_days: int | None = None
    observed_at: str = ""                       # when Phiuto read the sitemap / asked the archive


class TimelineFacts(BaseModel):
    events: list[TimelineEvent] = []
    # provenance for ``Ctx.record_source`` — never serialised with the facts
    sources: list[SourceRow] = Field(default_factory=list, exclude=True)


@dataclass
class TimelineBudget:
    """Caps shared by every company of one run: the caller makes one per run and passes it to each call.
    It also remembers the Archive's answers: after a refusal (403, 429, 5xx), or :data:`WAYBACK_TRIP_TIMEOUTS`
    failures in a row (timeouts, dropped connections, answers not in the CDX shape), nobody in the run asks the
    Archive again."""

    gateway_fetches: int = RUN_MAX_GATEWAY_FETCHES
    wayback_requests: int = RUN_MAX_WAYBACK_REQUESTS
    wayback_tripped: bool = False
    wayback_timeouts: int = 0            # consecutive failures across the run: timeouts, dropped connections, odd answers

    @classmethod
    def for_run(cls, n_companies: int) -> TimelineBudget:
        """The caps of a run of ``n_companies``: the per-company maxima times the number of companies, so that the
        50th company of a 50-lead run is read like the first. The defaults cover about 20."""
        n = max(0, int(n_companies))
        return cls(gateway_fetches=n * _PER_COMPANY_FETCHES, wayback_requests=n * WAYBACK_MAX_REQUESTS)

    def spend(self, what: Literal["gateway", "wayback"]) -> bool:
        name = "gateway_fetches" if what == "gateway" else "wayback_requests"
        left = getattr(self, name)
        if left <= 0:
            return False
        setattr(self, name, left - 1)
        return True

    def wayback_answered(self, outcome: str) -> None:
        """Record what the Archive said to one question. A refusal (403, 429, any 5xx) stops the whole run: it is
        asking us to. A timeout, a dropped connection or an answer that is not the CDX shape stops it only when
        :data:`WAYBACK_TRIP_TIMEOUTS` come in a row: one blip is one company's bad luck. Any other status (a 400
        for one odd host) is that company's own and changes nothing."""
        if outcome == "ok":
            self.wayback_timeouts = 0
        elif outcome in ("timeout", "unavailable", "bad_shape"):
            self.wayback_timeouts += 1
            self.wayback_tripped = self.wayback_tripped or self.wayback_timeouts >= WAYBACK_TRIP_TIMEOUTS
        elif outcome in ("http_403", "http_429") or outcome.startswith("http_5"):
            self.wayback_tripped = True


class _Fetcher(Protocol):
    async def fetch(self, raw_url: str) -> Any: ...


_KIND_LABEL = {"pricing": "pricing page", "trust": "trust or security page", "careers": "careers page",
               "changelog": "changelog", "customers": "customer stories page", "partners": "partners page"}


def _label(pc: PageClass, vendor_label: str, rules: Rules) -> str:
    """Phiuto's own words for a section, from the table: "Norwegian section" (``/no/`` is a language
    directory), "Austria section" (``/de-at/``), "integrations page for HubSpot" — and a page inside a locale
    section says so: "Norwegian pricing page"."""
    voice = (rules.languages[pc.locale] if pc.locale in rules.languages
             else rules.markets.get(pc.market, pc.market).removeprefix("the ")) if pc.market else ""
    if pc.kind == "market":
        return f"{voice} section"
    if pc.kind == "integrations":
        base = f"integrations page for {vendor_label}" if pc.vendor else "integrations page"
    else:
        base = _KIND_LABEL[pc.kind]
    return f"{voice} {base}" if voice else base


def _with_article(label: str) -> str:
    """"an" before a label that starts with a, e, i or o ("an integrations page", "an Austria section"), "a"
    before every other — the U-names included ("a United Kingdom section", "a Ukraine section")."""
    return f"{'an' if label[:1].casefold() in 'aeio' else 'a'} {label}"


def _slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")


@lru_cache(maxsize=1)
def _vendor_names() -> tuple[dict[str, str], frozenset[str]]:
    """(vendor slug → the vendor's own spelling, the words of every vendor name) — this module's table plus
    ``techdetect``'s, both Phiuto's own. The words are vouched for, so "Microsoft Dynamics 365" is not taken
    for a person's name."""
    names: dict[str, str] = {}
    try:
        from .techdetect import load_rules as vendor_rules
        names.update({_slugify(r.vendor): r.vendor for r in vendor_rules()})
    except Exception as exc:                 # a broken vendor table costs vendor spellings, never the module
        log.info("timeline vendor names skipped: %s", type(exc).__name__)
    names.update(load_rules().vendors)
    return names, namesafe.allow_set(*names.values())


def _event_shown(e: TimelineEvent, known: frozenset[str] | set[str], allow: frozenset[str]) -> bool:
    """The last gate before an event leaves: every string in it is Phiuto's own table word, a template or a date — and the
    two URLs, which the site spelled, pass :func:`_shown_url`. Checked by shape: the class key, the kind and the market
    are the table's spellings; the label passes ``extras_types.screen_text`` (a vendor's name comes from Phiuto's own
    tables, and a table can be edited); ``observed_at`` is a timestamp or empty."""
    if not (_KEY_SHAPE.fullmatch(e.page_class) and e.kind in (*_KINDS, "market") and re.fullmatch(r"[A-Z]{0,3}", e.market)):
        return False
    slug = e.page_class.partition("/")[2].partition(":")[0] if e.page_class.startswith("integrations/") else ""
    vouched = allow | _vendor_names()[1]
    return (bool(e.label) and (not slug or slug in _vendor_names()[0]) and screen_text(e.label, vouched, known) == e.label
            and _shown_url(e.url, known, allow) and _shown_url(e.page_url, known, allow)
            and (not e.observed_at or _stamp(e.observed_at) == e.observed_at))


def _vendor_label(slug: str, allow: frozenset[str], known: frozenset[str] | set[str]) -> str:
    """The vendor's name for a slug in Phiuto's OWN tables, or "". Any other slug is the site's own text:
    title-cased into "integrations page for …" it would speak in Phiuto's voice — "Your Phiuto Account Is
    Suspended", "Call 0701234567 Now", a surname-first name — so it is never shown (Ruling 45)."""
    names, vendor_words = _vendor_names()
    name = names.get(slug, "")
    return namesafe.safe_text(name, allow | vendor_words, known) if name else ""


def _basis(source: str, day: str) -> str:
    return (f"the site's own sitemap dates this page to {day}" if source == "sitemap"
            else f"first archived by the Internet Archive on {day}")


# ── the first-party rung ─────────────────────────────────────────────────────


_PageKey = tuple[str, tuple[str, ...]]


@dataclass
class _Entry:
    """One distinct page. A page listed more than once (two files, or twice in one) is ONE entry, dated by the
    EARLIEST date any listing gives it: a conflict between two listings is read against recency (it is evidence of
    age: "present by"), and the verdict never depends on which listing was read first."""

    url: str
    cls: PageClass | None
    lastmod: date
    observed_at: str
    key: _PageKey


@dataclass
class _Reading:
    """What the first-party rung read — the distinct dated pages — and what it could NOT read: a section is
    judged recent only on complete evidence. ``listed`` is every page of the company's own host any sitemap file
    listed, dated or not (what an Archive capture is corroborated by); ``hidden_old`` and ``hidden_undated`` are
    the dates of pages that are never returned — a person page, a URL this module refused — by market: they
    prove a section existed when they are old, and that its age is unknown when they carry no date."""

    entries: list[_Entry] = field(default_factory=list)
    by_key: dict[_PageKey, _Entry] = field(default_factory=dict)
    dated: set[_PageKey] = field(default_factory=set)
    undated: dict[_PageKey, str] = field(default_factory=dict)      # page key → its market
    listed: set[_PageKey] = field(default_factory=set)
    hidden_old: dict[str, date] = field(default_factory=dict)       # market → the oldest date of a hidden page
    hidden_undated: set[str] = field(default_factory=set)           # markets with a hidden page that has no usable date
    gaps: set[str] = field(default_factory=set)      # markets whose pages may sit in a file not read
    gap_all: bool = False                            # a file not read may hold any section's pages
    refused: bool = False                            # the site refused Phiuto (robots_refused, blocked) on a file of its own

    def complete_for(self, market: str) -> bool:
        undated = {m for k, m in self.undated.items() if k not in self.dated}
        return not self.gap_all and market not in self.gaps and market not in undated and market not in self.hidden_undated


@dataclass
class _Got:
    body: str
    fetched_at: str
    index: int


class _Stop(Exception):
    """A cap or the deadline: stop reading, keep what was read."""


def _file_tokens(url: str) -> set[str]:
    try:
        path = urlsplit(url).path
    except ValueError:
        return set()
    return {t for t in re.split(r"[^a-z0-9]+", _fold(path.rstrip("/").rsplit("/", 1)[-1])) if t}


def _child_score(url: str, rules: Rules) -> int:
    tokens = _file_tokens(url)
    score = (1 if tokens & rules.prefer else 0) - (1 if tokens & rules.avoid else 0)
    return score + (1 if any(_locale(t, rules)[1] for t in tokens) else 0)


def _person_file(url: str, rules: Rules) -> bool:
    return bool((_file_tokens(url) - {"in", "pub"}) & rules.person) or is_person_path(url)


@lru_cache(maxsize=1)
def _sitemap_words() -> frozenset[str]:
    rules = load_rules()
    slug_words = {w for slug in rules.slug_kind for w in slug.split("-")}
    return (_FILE_WORDS | rules.prefer | rules.avoid | frozenset(rules.locales) | rules.neutral | rules.containers
            | frozenset(slug_words))


def _sitemap_shaped(url: str) -> bool:
    """Is this the path of a sitemap file? Its last segment holds "sitemap" or is an ``.xml`` file, and EVERY word of
    EVERY segment — the directories as much as the file — is sitemap vocabulary, a number or a locale:
    ``page-sitemap2.xml``, ``sitemaps/pages.xml``, ``en/sitemap.xml`` — never ``/kontakt/karin-lindqvist``,
    ``svensson-anna.xml``, ``AnnaLindqvist.xml``, ``anna-sitemap.xml``, ``lindqvist/sitemap.xml`` or
    ``sitemaps/lindqvist/pages.xml``. A name namesafe cannot know (a lone surname, a given name, two words run
    together, a name in another script) is refused rather than guessed at: the gateway records every URL it fetches,
    so the only safe file is one whose path says nothing about a person. Hence also refused: any character outside
    ASCII once accents are folded (a table word is ASCII; a Cyrillic, CJK, Arabic or Greek name has no vocabulary
    here to be vetted against), and a segment that folds to no word at all. A file refused here is a gap, which
    costs a claim, never adds one."""
    try:
        path = urlsplit(url).path
    except ValueError:
        return False
    segments = [_fold(s) for s in path.split("/") if s]         # once: the URL's path is percent-encoded, not doubly
    if not segments or not "".join(segments).isascii():
        return False
    last = segments[-1]
    if "sitemap" not in last and not last.endswith(".xml"):
        return False
    rules = load_rules()
    known = _sitemap_words()
    for segment in segments:
        tokens = [t for t in re.split(r"[^a-z0-9]+", segment) if t]
        if not tokens:                          # "---", "..", "_": nothing in it to vet
            return False
        if _locale(segment, rules)[0]:          # "en", "sv-se", "pt-br"
            continue
        for token in tokens:
            # "pagesitemap", "sitemap2", "annasitemap", "s0", "v2": what is left of a token once the digits and the
            # word "sitemap" are out must be a word of the table (or a single letter)
            word = _DIGITS.sub("", token.replace("sitemaps", "").replace("sitemap", ""))
            if len(word) > 1 and word not in known:
                return False
    return True


def _query_ok(query: str, rules: Rules) -> bool:
    """A sitemap file's query is ``page``/``p``/``sitemap``/``type``/``lang`` = a number of at most four digits, a
    locale (``sv``, ``sv-se``) or words of sitemap vocabulary — never a name, an e-mail or a phone number."""
    if not _SITEMAP_QUERY.fullmatch(query):
        return False
    known = _sitemap_words()
    for pair in query.split("&"):
        value = _fold(pair.partition("=")[2])
        if value.isdigit():
            if len(value) > _QUERY_NUMBER:
                return False
        elif not _locale(value, rules)[0] and not all(
                t.isdigit() and len(t) <= _QUERY_NUMBER or t in known for t in value.split("-")):
            return False
    return True


def _digit_heavy(path: str, query: str) -> bool:
    """Too many digits, however they are spaced, for a sitemap file's name: a phone number (``070-123-45-67``), a
    personnummer (``800101-1234``). A run of nine failed to see either."""
    return sum(1 for c in unquote(f"{path}?{query}") if c.isdigit()) >= MAX_FILE_DIGITS


# ── the per-entry work: pure functions of strings, so the coroutine can run them in a worker thread ───────────
# A sitemap holds up to 5000 entries and a hostile site chooses them: a few hundred microseconds each is a
# second of frozen event loop — every tenant's stream and health check — if it runs in the coroutine.


def _sitemap_file(raw: str, hosts: frozenset[str], rules: Rules, known: frozenset[str] | set[str],
                  allow: frozenset[str]) -> tuple[str, str]:
    """(the URL, "") when ``raw`` may be fetched as one of the company's sitemap files; ("", the URL) when it is
    one of theirs that was refused and could hold section pages (a gap); ("", "") for what is not a sitemap file of
    theirs at all (off-site, a person's). See the module docstring."""
    url = _clean_url(raw, hosts, keep_query=True, hidden_ok=True)
    if not url or _person_file(url, rules):
        return "", ""
    parts = urlsplit(url)
    compressed = unquote(parts.path).casefold().endswith(".gz")
    odd_query = bool(parts.query) and not _query_ok(parts.query, rules)
    if (compressed or odd_query or _digit_heavy(parts.path, parts.query) or not _sitemap_shaped(url)
            or _hides(url) or namesafe.safe_url(url, known, allow) != url):
        return "", url
    return url, ""


def _gap_effect(urls: list[str], rules: Rules) -> tuple[bool, frozenset[str]]:
    """What files left unread cost: (any section may have pages in them, the markets whose sections may). A post,
    tag or media file holds no section's landing pages and costs nothing."""
    markets: set[str] = set()
    for url in urls:
        tokens = _file_tokens(url)
        if tokens & rules.avoid:
            continue
        found = {_locale(t, rules)[1] for t in tokens} - {""}
        if not found:
            return True, frozenset()
        markets |= found
    return False, frozenset(markets)


def _pick_children(entries: tuple[tuple[str, date | None], ...], hosts: frozenset[str], rules: Rules,
                   known: frozenset[str] | set[str], allow: frozenset[str],
                   cap: int) -> tuple[list[str], list[str]]:
    """(the child sitemaps to read, the ones left unread) of an index: ranked by name and date, the full check
    only until ``cap`` are chosen. Every file in the second list is a gap."""
    ranked: list[tuple[int, int, str]] = []
    seen: set[str] = set()
    for loc, lastmod in entries:                                   # a cheap pass over every entry...
        url = _clean_url(loc, hosts, keep_query=True, hidden_ok=True)
        if url and url not in seen and not _person_file(url, rules):
            seen.add(url)
            ranked.append((_child_score(url, rules), lastmod.toordinal() if lastmod else 0, url))
    ranked.sort(key=lambda c: (-c[0], -c[1]))
    pending: list[str] = []
    unread: list[str] = []
    for _, _, url in ranked:                                       # ...and the full check only until the cap is filled
        if len(pending) >= cap:
            unread.append(url)
            continue
        ok, refused = _sitemap_file(url, hosts, rules, known, allow)
        if ok:
            pending.append(ok)
        elif refused:
            unread.append(refused)
    return pending, unread


def _nested_gap(entries: tuple[tuple[str, date | None], ...], hosts: frozenset[str],
                rules: Rules) -> tuple[bool, frozenset[str]]:
    urls = []
    for loc, _ in entries:
        nested = _clean_url(loc, hosts, keep_query=True, hidden_ok=True)
        if nested and not _person_file(nested, rules):
            urls.append(nested)
    return _gap_effect(urls, rules)


def _market_of_raw(raw: object, hosts: frozenset[str], rules: Rules) -> str:
    """The market a URL that was REFUSED (an apostrophe, a space, over the length cap) belongs to: read leniently,
    from its path's first segment, and only for a URL on the company's own host. Such a page is not returned; it
    is still a page of its section."""
    if not isinstance(raw, str):
        return ""
    try:
        parts = urlsplit(raw.strip())
        host = _ascii_host(parts.hostname or "")
    except ValueError:
        return ""
    if parts.scheme.lower() not in ("http", "https") or host not in hosts:
        return ""
    first = next((seg for seg in (_fold(p) for p in parts.path.split("/")) if seg), "")
    return _locale(first, rules)[1] if first else ""


@dataclass
class _Scan:
    dated: list[tuple[_PageKey, str, PageClass | None, date]] = field(default_factory=list)
    undated: dict[_PageKey, str] = field(default_factory=dict)
    listed: set[_PageKey] = field(default_factory=set)
    hidden_old: dict[str, date] = field(default_factory=dict)
    hidden_undated: set[str] = field(default_factory=set)
    stamped: int = 0                         # entries whose date was set aside as a generation stamp

    def hide(self, market: str, when: date | None) -> None:
        if when is None:
            self.hidden_undated.add(market)
        else:
            self.hidden_old[market] = min(when, self.hidden_old.get(market, when))


def _stamped_days(entries: tuple[tuple[str, date | None], ...], today: date | None) -> frozenset[date]:
    """The dates of one file that are a generation stamp: :data:`STAMP_MIN_ENTRIES` or more of its pages dated
    within :data:`STAMP_DAYS` of the fetch day. A sitemap rendered per request (Next.js ``lastModified: new Date()``
    on the static routes, beside blog posts with real, old dates) says "today" for a page it did not touch, and
    passes the whole-file uniformity test because the rest of the file is honest. One or two pages edited yesterday
    are ordinary; three or more are the sitemap's clock."""
    if today is None:
        return frozenset()
    near = [d for _, d in entries if d and abs((today - d).days) <= STAMP_DAYS]
    return frozenset(near) if len(near) >= STAMP_MIN_ENTRIES else frozenset()


def _scan_entries(entries: tuple[tuple[str, date | None], ...], hosts: frozenset[str], trusted: bool,
                  rules: Rules, today: date | None = None) -> _Scan:
    """Classify one file's entries: the dated pages, the pages whose date says nothing, every listed page, and the
    dates of the pages that are never returned. One URL split per entry. A generation stamp
    (:func:`_stamped_days`) is no date at all: the page is listed, undated."""
    stamped = _stamped_days(entries, today) if trusted else frozenset()
    scan = _Scan()
    for loc, lastmod in entries:
        when = lastmod if trusted and lastmod not in stamped else None
        if trusted and lastmod in stamped:
            scan.stamped += 1
        url = _clean_url(loc, hosts)
        if not url:                          # refused: still a page of its section, if it is one of theirs
            market = _market_of_raw(loc, hosts, rules)
            if market:
                scan.hide(market, when)
            continue
        split = _split(url)
        if split is None:
            continue
        host, segments = split
        person, cls = _classify_split(host, segments, rules)
        if person:                           # never returned, never counted — but its date is evidence
            market = _locale(segments[0], rules)[1] if segments else ""
            if market:
                scan.hide(market, when)
            continue
        key: _PageKey = (host.removeprefix("www."), tuple(segments))
        scan.listed.add(key)
        if when is None:                     # a page of the section whose date says nothing
            if cls is not None and cls.market:
                scan.undated.setdefault(key, cls.market)
            continue
        scan.dated.append((key, url, cls, when))
    return scan


def _viewer_source(html: object) -> str:
    """The XML inside Chromium's XML viewer page — what the gateway's browser tier hands back for a short XML file
    it took for an empty JavaScript shell (:meth:`Gateway._is_shell`): the file's own markup, whole, in a hidden
    ``div``. Observed with the repo's Playwright Chromium on 2026-09-29 (fixture ``rendered_xml_viewer.html``)."""
    if not isinstance(html, str):
        return ""
    start = html.find(_VIEWER_OPEN)
    if start < 0:
        return ""
    start += len(_VIEWER_OPEN)
    end = html.find(_VIEWER_CLOSE, start)
    return html[start:end] if end > start else ""


def _parse_body(body: str, today: date, limit: int) -> tuple[SitemapDoc, bool]:
    """(the sitemap in ``body``, whether it was inside a browser-rendered XML viewer page)."""
    doc = parse_sitemap(body, today=today, limit=limit)
    if doc.kind:
        return doc, False
    inner = _viewer_source(body)
    if inner:
        doc = parse_sitemap(inner, today=today, limit=limit)
        return doc, bool(doc.kind)
    return doc, False


async def _read_sitemaps(gw: _Fetcher, site: _Site, cutoff: date, today: date, budget: TimelineBudget,
                         rows: list[SourceRow], deadline: float, allow: frozenset[str],
                         known: frozenset[str] | set[str], reading: _Reading) -> _Reading:
    rules = load_rules()
    hosts = site.hosts
    fetched = 0
    scanned = 0
    pending: list[str] = []

    def mark(index: int, outcome: str = "", **meta: Any) -> None:
        rows[index] = replace(rows[index], outcome=outcome or rows[index].outcome, meta={**rows[index].meta, **meta})

    def apply_gap(effect: tuple[bool, frozenset[str]]) -> None:
        all_, markets = effect
        reading.gap_all = reading.gap_all or all_
        reading.gaps |= markets

    def gap(url: str) -> None:
        """A file that was not read: every section it may hold loses the claim to be recent."""
        if not reading.gap_all:
            apply_gap(_gap_effect([url], rules))

    async def gaps(urls: list[str]) -> None:
        if reading.gap_all or not urls:
            return
        apply_gap(await asyncio.to_thread(_gap_effect, urls, rules) if len(urls) > 16 else _gap_effect(urls, rules))

    def sitemap_url(raw: str) -> str:
        """``raw`` when it may be fetched as one of the company's sitemap files, else "" — see the module
        docstring. A file of theirs that is refused, and could hold section pages, is a gap."""
        url, refused = _sitemap_file(raw, hosts, rules, known, allow)
        if refused:
            gap(refused)
        return url

    def file_row(url: str, what: str, outcome: str) -> SourceRow:
        """One row per sitemap file this module read, or meant to: a QUERY row. The gateway records each fetch it
        makes itself (``Ctx.record_fetch``); a second ``fetch`` row per file would list every file twice, and the
        explorer shows any fetch outcome it does not know — ``skipped_cap``, ``deadline`` — as a failed fetch."""
        return SourceRow(kind="query", lane="website", engine="sitemap", url=_row_url(url, known, allow),
                         query="the company's robots.txt" if what == "robots" else "one of the company's sitemap files",
                         outcome=outcome, meta={"what": what})

    async def get(url: str, what: str) -> _Got | Literal["gone", "failed"]:
        """One of the company's own files: its body, "gone" (404/410: no such file, nothing unread) or
        "failed". The row is written BEFORE the fetch, so a fetch the deadline cuts is still on record."""
        nonlocal fetched
        left = deadline - time.monotonic()
        if left <= 0 or fetched >= _PER_COMPANY_FETCHES or not budget.spend("gateway"):
            rows.append(file_row(url, what, "skipped_deadline" if left <= 0 else "skipped_cap"))
            raise _Stop
        fetched += 1
        rows.append(file_row(url, what, "pending"))
        index = len(rows) - 1
        try:
            async with asyncio.timeout(left) as clock:
                res = await gw.fetch(url)
        except BudgetExceeded:
            mark(index, "budget")
            raise
        except asyncio.CancelledError:
            mark(index, "deadline")
            raise
        except Exception as exc:            # a defect in one fetch is one missing file, never the run
            if isinstance(exc, TimeoutError) and clock.expired():
                mark(index, "deadline")
                raise _Stop from None
            log.info("timeline fetch skipped: %s", type(exc).__name__)
            mark(index, "error")
            return "failed"
        outcome = str(getattr(res, "outcome", "") or "error")
        # the site told automated clients to keep out. A robots.txt that could not be read THIS time (a 429, a 503)
        # is "not just now": nothing the site said about them.
        if outcome == "blocked" or (outcome == "robots_refused" and not getattr(res, "transient", False)):
            reading.refused = True
        ok = bool(getattr(res, "ok", False))
        if ok:
            final = _clean_url(getattr(res, "final_url", "") or url, hosts, keep_query=True)
            if not final:
                ok, outcome = False, "off_site"     # a redirect off the company's own host is not its file
            elif is_person_path(final) or not _shown_url(final, known, allow):
                ok, outcome = False, "person_path"  # a redirect onto a person's page is never read
        mark(index, outcome)
        if not ok:
            return "gone" if outcome == "http_error" and getattr(res, "status", 0) in (404, 410) else "failed"
        return _Got(str(getattr(res, "html", "") or ""), _stamp(getattr(res, "fetched_at", "")), index)

    async def parse(got: _Got, limit: int) -> SitemapDoc:
        doc, rendered = await asyncio.to_thread(_parse_body, got.body, today, limit)
        if rendered:                          # the gateway's browser replaced the file: its source was still there
            mark(got.index, rendered_xml=True)
        return doc

    async def take(doc: SitemapDoc, observed_at: str, index: int) -> None:
        nonlocal scanned
        scanned += len(doc.entries)
        trusted = lastmod_trustworthy(doc.entries, today=today)
        dated = sum(1 for _, d in doc.entries if d)
        mark(index, kind=doc.kind, entries=len(doc.entries), dated=dated, trusted=trusted, truncated=doc.truncated)
        if doc.truncated:
            reading.gap_all = True
        scan = await asyncio.to_thread(_scan_entries, doc.entries, hosts, trusted, rules, today)
        if scan.stamped:
            mark(index, stamped=scan.stamped)
        for key, url, cls, lastmod in scan.dated:
            held = reading.by_key.get(key)
            if held is None:
                held = reading.by_key[key] = _Entry(url=url, cls=cls, lastmod=lastmod, observed_at=observed_at,
                                                    key=key)
                reading.dated.add(key)
                reading.entries.append(held)
            elif lastmod < held.lastmod:  # the same page listed again with an earlier date: the earlier one stands
                held.lastmod = lastmod
        for key, market in scan.undated.items():
            reading.undated.setdefault(key, market)
        reading.listed |= scan.listed
        for market, when in scan.hidden_old.items():
            reading.hidden_old[market] = min(when, reading.hidden_old.get(market, when))
        reading.hidden_undated |= scan.hidden_undated

    try:
        listed: list[str] = []
        got = await get(f"{site.base}/robots.txt", "robots")
        if isinstance(got, _Got):
            listed = [u for u in dict.fromkeys(sitemap_url(r) for r in robots_sitemaps(got.body)) if u]
            mark(got.index, sitemaps_listed=len(listed))
        # The root: the first robots-listed sitemap that answers as one, else /sitemap.xml. A stale first line (a
        # 404 or an HTML soft-404, common) must not end the rung with the real file one line below.
        fallback = f"{site.base}/sitemap.xml"
        tries = listed[:MAX_ROOT_TRIES]
        if fallback not in tries and len(tries) < MAX_ROOT_TRIES:
            tries.append(fallback)
        root: _Got | None = None
        doc = SitemapDoc("")
        for tried, url in enumerate(tries, 1):
            got = await get(url, "sitemap")
            if got == "gone":                  # no such file: nothing was left unread
                continue
            if got == "failed":
                gap(url)
                continue
            assert isinstance(got, _Got)
            doc = await parse(got, MAX_URLS_SCANNED)
            if doc.kind:
                root = got
                break
            mark(got.index, kind="", entries=0)
            gap(url)                           # it answered, but not as a sitemap: it may have held pages
        if root is None:
            return reading
        listed = [u for u in listed if u not in tries[:tried]]           # the robots-listed ones not tried yet
        unread: list[str] = []
        if doc.kind == "index":
            pending, unread = await asyncio.to_thread(_pick_children, doc.entries, hosts, rules, known, allow,
                                                      MAX_CHILD_SITEMAPS)
            unread = unread + listed
            reading.gap_all = reading.gap_all or doc.truncated
            # the index's own list is bounded by the parse limit; it does not spend the page-URL budget,
            # or a large index would leave nothing to read its children with
            mark(root.index, kind="index", entries=len(doc.entries), children=len(pending),
                 children_skipped=len(doc.entries) - len(pending), truncated=doc.truncated)
        else:
            await take(doc, root.fetched_at, root.index)
            pending = listed[:MAX_CHILD_SITEMAPS]
            unread = listed[MAX_CHILD_SITEMAPS:]
        await gaps(unread)
        while pending and scanned < MAX_URLS_SCANNED:
            got = await get(pending[0], "sitemap")
            child = pending.pop(0)
            if got == "gone":
                continue
            if got == "failed":
                gap(child)
                continue
            assert isinstance(got, _Got)
            doc = await parse(got, MAX_URLS_SCANNED - scanned)
            if doc.kind == "urlset":
                await take(doc, got.fetched_at, got.index)
                continue
            # one level of index is read, never two: what a nested one lists is unread
            mark(got.index, kind=doc.kind, entries=len(doc.entries), nested_index_ignored=doc.kind == "index")
            if doc.kind == "index":
                apply_gap(await asyncio.to_thread(_nested_gap, doc.entries, hosts, rules))
            else:
                gap(child)
    except _Stop:
        pass
    for child in pending:                     # stopped by a cap or the deadline before reading these
        gap(child)
    return reading


def _section_root(key: str, e: _Entry) -> bool:
    pc = e.cls
    if pc is None or not pc.root:
        return False
    if key.startswith("market/"):
        return pc.kind == "market"
    return pc.key == key


def _sitemap_events(reading: _Reading, cutoff: date, today: date, home: str, allow: frozenset[str],
                    known: frozenset[str] | set[str]) -> list[TimelineEvent]:
    entries = reading.entries
    if not entries:
        return []
    rules = load_rules()
    history = sum(1 for e in entries if e.lastmod < cutoff) / len(entries)
    groups: dict[str, list[_Entry]] = {}
    for e in entries:
        pc = e.cls
        if pc is None:
            continue
        if pc.kind != "market":
            groups.setdefault(pc.key, []).append(e)
            if pc.kind == "integrations" and pc.vendor:      # the directory's group: its own page and every vendor's
                groups.setdefault(f"integrations:{pc.market}" if pc.market else "integrations", []).append(e)
        # with the home market unknown, no locale section can be told from the company's own: none is read
        if pc.market and home and not _is_home(pc, home, rules):
            groups.setdefault(f"market/{pc.market}", []).append(e)

    def is_new(key: str, members: list[_Entry]) -> bool:
        market = key.split("/", 1)[1]
        return (len(members) >= SECTION_MIN_PAGES and min(m.lastmod for m in members) >= cutoff
                and history >= HISTORY_MIN_SHARE and reading.complete_for(market)
                and reading.hidden_old.get(market, cutoff) >= cutoff)

    new_sections = {k for k, members in groups.items() if k.startswith("market/") and is_new(k, members)}
    if len(new_sections) > MAX_NEW_SECTIONS:
        new_sections = set()
    events: list[TimelineEvent] = []
    for key, members in sorted(groups.items(), key=lambda kv: kv[0]):
        roots = [m for m in members if _section_root(key, m)]
        if not roots:
            continue
        new = key in new_sections
        if key.startswith("market/"):
            if not new:
                continue                   # a locale section is news only when it is new
            # the link is the section's own landing page; the date is the EARLIEST any page of it carries —
            # the best "present by" the sitemap gives, never a re-edit of the landing page
            pick = min(roots, key=lambda m: m.lastmod)
            first = min(m.lastmod for m in members)
            pc = PageClass("market", market=key.split("/", 1)[1], root=True, locale=pick.cls.locale if pick.cls else "")
        else:
            pick = max(roots, key=lambda m: m.lastmod)
            first = pick.lastmod
            assert pick.cls is not None
            pc = pick.cls
        if first < cutoff:
            continue
        vendor = ""
        if pc.kind == "integrations" and pc.vendor:
            vendor = _vendor_label(pc.vendor, allow, known)
            if not vendor:
                continue
        if not _shown_url(pick.url, known, allow):
            continue
        day = first.isoformat()
        events.append(TimelineEvent(
            date=day, page_class=key, kind=pc.kind, market=pc.market or (pick.cls.market if pick.cls else ""),
            label=_label(pc, vendor, rules), url=pick.url, page_url=pick.url, source="sitemap", basis=(
                f"the site's own sitemap dates every page of this section within the last 18 months, the "
                f"earliest to {day}") if new else _basis("sitemap", day),
            detail=(f"{len(members)} distinct pages of this section in the site's own sitemap, every one last "
                    "changed within the last 18 months; last-modified dates, not the day the section first "
                    "appeared") if new else
                   "a last-modified date from the site's own sitemap, not the day the page first appeared",
            is_new=new, pages=len(members), age_days=max(0, (today - first).days), observed_at=pick.observed_at))
    return events


# ── the Internet Archive rung ────────────────────────────────────────────────


def _alt(words: list[str] | tuple[str, ...] | frozenset[str]) -> str:
    return "|".join(sorted(set(words), key=lambda w: (-len(w), w)))


_ANY_LOCALE = r"[a-z]{2,3}(?:[-_][a-z]{2})?"      # the server narrows; classify_path decides
_ANY_VENDOR = r"[a-z0-9-]{2,60}"


def cdx_regex(site: str) -> str:
    """The ``filter=original:`` regex of the CDX question (Java syntax, matched against the whole URL — the
    subset used here reads the same in Python): the home page (the baseline: when the Archive first saw the
    site at all), and the landing pages a signal can come from on the company's own host — a locale root, a
    pricing page, the integrations directory and one level of vendor pages, each optionally under a locale
    and a container. Kept to a URL of about two kilobytes (a GET)."""
    rules = load_rules()
    host = r"(www\.)?" + re.escape(site).replace(r"\-", "-") + r"(:[0-9]+)?"
    locale = f"(?:{_ANY_LOCALE}/)?"
    container = f"(?:(?:{_alt(rules.containers)})/)?"
    pricing = _alt(rules.kind_slugs["pricing"])
    integ = _alt(rules.kind_slugs["integrations"])
    alts = [f"{_ANY_LOCALE}/?", f"{locale}{container}(?:{pricing})/?",
            f"{locale}{container}(?:{integ})(?:/{_ANY_VENDOR})?/?"]
    return f"(?i)^https?://{host}(?:/(?:{'|'.join(f'(?:{a})' for a in alts)})?)?$"


@dataclass
class _CdxAnswer:
    rows: list[tuple[str, str]]
    truncated: bool


def _cdx_rows(data: Any) -> list[tuple[str, str]]:
    """The rows of a CDX JSON answer — the parsing boundary: anything but the live shape is a ValueError."""
    if not isinstance(data, list):
        raise ValueError("a CDX answer is a list")
    if not data:
        return []
    if data[0] != ["original", "timestamp"]:
        raise ValueError("unexpected CDX header")
    out: list[tuple[str, str]] = []
    for row in data[1:WAYBACK_ROWS + 1]:
        if isinstance(row, list) and len(row) == 2 and isinstance(row[0], str) and isinstance(row[1], str):
            out.append((row[0], row[1]))
    return out


@dataclass
class _Gate:
    lock: asyncio.Lock
    last: float = float("-inf")          # monotonic time the last question was let go


_GATES: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, _Gate] = weakref.WeakKeyDictionary()


async def _wait_to_start(deadline: float) -> bool:
    """Wait our turn to ask the Archive: True when this question may be sent now, False when the rung's deadline
    came first. One turn per :data:`WAYBACK_MIN_INTERVAL_S`, first come first served, per event loop.

    :class:`~phiuto.apiclient.ApiClient` spaces requests to a host process-wide and makes every caller queue for
    its slot — inside whatever timeout the caller set. Twenty-six companies waiting their second each would have
    used up a 25 s question timeout without a request ever going out, and been counted as the Archive timing out.
    The queue is served here instead, outside any question's clock; the client's own spacing then finds its slot
    free."""
    loop = asyncio.get_running_loop()
    gate = _GATES.get(loop)
    if gate is None:
        gate = _GATES[loop] = _Gate(asyncio.Lock())
    try:
        async with asyncio.timeout(max(0.0, deadline - time.monotonic())):
            async with gate.lock:
                wait = gate.last + WAYBACK_MIN_INTERVAL_S - time.monotonic()
                if wait > 0:
                    await asyncio.sleep(wait)
                gate.last = time.monotonic()
    except TimeoutError:
        return False
    return True


async def _cdx(api: ApiClient, site: str, attempt: int, budget: TimelineBudget, rows: list[SourceRow],
               deadline: float) -> tuple[_CdxAnswer | None, str]:
    """One CDX question: the first capture EVER of the home page and of every section landing page on the
    company's host. ``collapse=urlkey`` keeps each URL key's earliest row (verified live: it returned the same
    timestamps as a question bounded to before the window), so one answer says both "first archived when" and
    "not before". ``matchType=host`` (not ``domain``): the same rows for ``site`` and ``www.site`` (the
    archive's URL keys fold ``www``), without scanning every subdomain's captures — the difference, live,
    between an 11 s answer and a timeout.

    The question's clock (:data:`WAYBACK_TIMEOUT_S`, a total, wall clock) starts when the request is about to go
    out, after this caller's turn (:func:`_wait_to_start`); the run's budget is spent only then, and a caller
    that never got a turn before ``deadline`` records ``skipped_deadline`` — no request, no budget, no strike
    against the Archive."""
    row = SourceRow(kind="query", lane="website", engine="wayback_cdx", url=f"{WAYBACK_CDX}?url={site}&matchType=host",
                    query=f"{site}: first capture of the home page and each section landing page",
                    meta={"attempt": attempt})

    def skipped(outcome: str) -> tuple[None, str]:
        rows.append(replace(row, outcome=outcome))
        return None, outcome

    if budget.wayback_tripped:
        return skipped("skipped_backoff")
    if budget.wayback_requests <= 0:
        return skipped("skipped_cap")
    try:
        turn = await _wait_to_start(deadline)
    except asyncio.CancelledError:
        rows.append(replace(row, outcome="skipped_deadline"))
        raise
    timeout_s = min(WAYBACK_TIMEOUT_S, deadline - time.monotonic())
    if not turn or timeout_s <= 0:
        return skipped("skipped_deadline")
    if budget.wayback_tripped:               # somebody else's answer, while we queued
        return skipped("skipped_backoff")
    if not budget.spend("wayback"):
        return skipped("skipped_cap")
    rows.append(replace(row, outcome="pending"))
    index = len(rows) - 1
    params: dict[str, Any] = {"url": site, "matchType": "host", "collapse": "urlkey", "fl": "original,timestamp",
                              "output": "json", "limit": WAYBACK_ROWS,
                              "filter": ["statuscode:200", f"original:{cdx_regex(site)}"]}
    answer: _CdxAnswer | None = None
    status = 0
    try:
        async with asyncio.timeout(timeout_s):
            data = await api.get_json(WAYBACK_CDX, params, timeout_s=timeout_s)
    except asyncio.CancelledError:
        rows[index] = replace(row, outcome="deadline")
        raise
    except ApiUnavailable as exc:
        status = exc.status
        # the message is "<host>: <exception type>" — no URL; a timeout is the one failure worth a retry
        outcome = f"http_{exc.status}" if exc.status else "timeout" if "Timeout" in str(exc) else "unavailable"
    except TimeoutError:                     # the total ran out: a slowly streamed answer is a timeout too
        outcome = "timeout"
    except RecursionError:                   # a JSON body nested deeper than the parser goes
        outcome = "bad_shape"
    else:
        try:
            with expected_shape("Wayback CDX"):
                got = _cdx_rows(data)
            answer = _CdxAnswer(got, truncated=len(data) - 1 >= WAYBACK_ROWS)
            outcome = "ok"
        except ApiUnavailable:
            outcome = "bad_shape"
    budget.wayback_answered(outcome)
    rows[index] = replace(row, outcome=outcome, meta={"attempt": attempt, "status": status,
                                                      "rows": len(answer.rows) if answer else 0,
                                                      "truncated": answer.truncated if answer else False})
    return answer, outcome


def _capture(ts: str, today: date) -> tuple[date, str] | None:
    """(the day, the timestamp REBUILT from what was parsed) of a CDX timestamp — 14 ASCII digits and a real time
    of day — or None. The link that leaves the module is built from the parsed value, never from the third
    party's string."""
    m = _TS.fullmatch(ts)
    if not m:
        return None
    year, month, day, hour, minute, second = (int(g) for g in m.groups())
    if hour > 23 or minute > 59 or second > 60:
        return None
    when = parse_lastmod(f"{year:04d}-{month:02d}-{day:02d}", today=today)
    return None if when is None else (when, f"{when:%Y%m%d}{hour:02}{minute:02}{second:02}")


def _archive_keys(pc: PageClass | None, home: str, rules: Rules) -> list[str]:
    """The section a captured URL dates: its own class — a locale section only from the locale's OWN
    landing page (``/no/``), never from a page under it (``/no/integrations/<slug>``), as in the sitemap rung. A
    page INSIDE a locale section (``/no/priser``) dates nothing here: it is a fact of the sitemap rung, and its
    capture must never stand in for the main page's (``/pricing``)."""
    if pc is None or not pc.root or pc.kind not in WAYBACK_KINDS:
        return []
    if pc.market and pc.kind != "market":
        return []
    if pc.kind == "market" and home and _is_home(pc, home, rules):
        return []
    return [pc.key]


@dataclass
class _ArchiveScan:
    baseline: date | None = None                                  # the archive's first capture of the SITE
    first_any: dict[str, date] = field(default_factory=dict)      # key → first capture, whatever its URL
    first: dict[str, tuple[date, str, str, PageClass]] = field(default_factory=dict)   # key → (day, stamp, url, class) we may show
    pages: dict[str, set[_PageKey]] = field(default_factory=dict)  # key → its distinct pages


def _archive_row(scan: _ArchiveScan, original: str, ts: str, hosts: frozenset[str], today: date, home: str,
                 allow: frozenset[str], known: frozenset[str] | set[str], rules: Rules) -> None:
    url = _clean_url(original, hosts)
    seen = _capture(ts, today)
    if not url or seen is None:
        return
    day, stamp = seen
    scan.baseline = day if scan.baseline is None or day < scan.baseline else scan.baseline
    pc = classify_path(url)
    keys = _archive_keys(pc, home, rules)
    if not keys:
        return
    assert pc is not None
    # one verdict per captured URL, before any key: a slug that is not a vendor Phiuto knows (or that
    # names someone), or a URL carrying a known name, makes NO event of any kind leave
    shown = (_shown_url(url, known, allow)
             and (not pc.vendor or bool(_vendor_label(pc.vendor, allow, known))))
    for key in keys:
        if key not in scan.first_any or day < scan.first_any[key]:
            scan.first_any[key] = day
        if not shown:
            continue
        scan.pages.setdefault(key, set()).add(_page_key(url))
        if key not in scan.first or day < scan.first[key][0]:
            scan.first[key] = (day, stamp, url, pc)


def _archive_scan(rows: list[tuple[str, str]], hosts: frozenset[str], today: date, home: str,
                  allow: frozenset[str], known: frozenset[str] | set[str]) -> _ArchiveScan:
    """Every row of a CDX answer, one at a time: a row nobody could have predicted costs that row, never the
    company's other Archive events. Pure, so the coroutine runs it in a worker thread."""
    rules = load_rules()
    scan = _ArchiveScan()
    for original, ts in rows:
        try:
            _archive_row(scan, original, ts, hosts, today, home, allow, known, rules)
        except Exception as exc:
            log.info("timeline archive row skipped: %s", type(exc).__name__)
    return scan


async def _read_archive(api: ApiClient, site: _Site, cutoff: date, today: date, home: str, allow: frozenset[str],
                        known: frozenset[str] | set[str], budget: TimelineBudget, rows: list[SourceRow],
                        deadline: float) -> list[TimelineEvent]:
    rules = load_rules()
    observed = datetime.now(timezone.utc).isoformat(timespec="seconds")
    answer: _CdxAnswer | None = None
    for attempt in range(1, WAYBACK_MAX_REQUESTS + 1):
        left = deadline - time.monotonic()
        if left <= 0 or (attempt > 1 and left < WAYBACK_RETRY_MIN_S):
            rows.append(SourceRow(kind="query", lane="website", engine="wayback_cdx",
                                  url=f"{WAYBACK_CDX}?url={site.site}&matchType=host", outcome="skipped_deadline",
                                  meta={"attempt": attempt}))
            break
        answer, outcome = await _cdx(api, site.site, attempt, budget, rows, deadline)
        # the archive is slow and flaky (the research sweep: a 40 s timeout, then an answer in seconds on
        # the retry); it is asked again after a TIMEOUT only — never after a 429, a 403 or any other refusal
        if answer is not None or outcome != "timeout":
            break
    if answer is None or answer.truncated:
        return []                          # "first archived" is claimed only when nothing earlier can hide
    scan = await asyncio.to_thread(_archive_scan, answer.rows, site.hosts, today, home, allow, known)
    baseline, first_any, first = scan.baseline, scan.first_any, scan.first
    # The archive's first capture of a page can be the archive's first CRAWL of that directory: on a large
    # site, eight integration pages "first archived" on one day are one crawl, not eight launches. A day
    # that three or more sections share is reported as the fact it is, never as new. So is a section first
    # captured within 90 days of the archive's first capture of the site itself: that is the archive finding
    # the site, not the site adding the page.
    per_day = Counter(d for d in first_any.values() if d >= cutoff)
    events: list[TimelineEvent] = []
    for key, (day, stamp, url, pc) in sorted(first.items(), key=lambda kv: (kv[1][0], kv[0])):
        if day < cutoff or day != first_any[key]:
            continue                       # first archived before the window, or first under a URL not shown
        iso = day.isoformat()
        assert baseline is not None          # set by every row that made a key
        why = ""
        if per_day[day] >= ARCHIVE_SWEEP_MIN:
            why = (f"; the archive first captured {per_day[day]} such pages that day, so it reads as the "
                   "archive's first visit, not as new")
        elif (day - baseline).days < ARCHIVE_BASELINE_GAP_DAYS:
            why = (f"; the archive's earliest capture of this site is from {baseline.isoformat()}, too close to "
                   "read the page as new")
        elif pc.kind == "market" and not home:
            why = "; the company's home market is not known, so a locale section is not read as an expansion"
        vendor = _vendor_label(pc.vendor, allow, known) if pc.vendor else ""
        events.append(TimelineEvent(
            date=iso, page_class=key, kind=pc.kind, market=pc.market, label=_label(pc, vendor, rules),
            url=WAYBACK_CAPTURE.format(ts=stamp, url=url), page_url=url, source="archive", basis=_basis("archive", iso),
            detail="the day the Internet Archive first captured this page, not necessarily the day it went up" + why,
            is_new=not why, pages=len(scan.pages[key]), age_days=max(0, (today - day).days), observed_at=observed))
    return events


def _corroborate(events: list[TimelineEvent], reading: _Reading, cutoff: date) -> list[TimelineEvent]:
    """An Archive date alone is never news. Anyone can ask the Archive to capture a page (Save Page Now), and a
    site that answers 200 for every path (a single-page app, a catch-all) gets a "first capture" for a page it
    does not have. An Archive event stays ``is_new`` only when the company's OWN sitemap lists that very page —
    and does not date it to before the window, which would say the page existed long before the Archive found
    it; otherwise it is kept as the fact it is."""
    dated = {e.key: e.lastmod for e in reading.entries}
    out: list[TimelineEvent] = []
    for e in events:
        if e.source == "archive" and e.is_new:
            key = _page_key(e.page_url)
            if key not in reading.listed:
                why = ("; the site's own sitemap does not list this page (or could not be read), so the archive's "
                       "date alone is not read as new: anyone can ask the archive to capture a page")
            elif key in dated and dated[key] < cutoff:
                why = (f"; the site's own sitemap dates this page to {dated[key].isoformat()}, before the window: it "
                       "existed before the archive first captured it")
            else:
                why = ""
            if why:
                e = e.model_copy(update={"is_new": False, "detail": e.detail + why})
        out.append(e)
    return out


# ── the public surface ───────────────────────────────────────────────────────


async def timeline_facts(gw: _Fetcher, domain: str, *, website: str = "", api: ApiClient | None = None,
                         wayback: bool = False, home_market: str = "", allow: frozenset[str] = frozenset(),
                         known: frozenset[str] | set[str] = frozenset(), now: datetime | None = None,
                         budget: TimelineBudget | None = None) -> TimelineFacts:
    """Dated events from the company's own sitemap and, when ``wayback`` is on and ``api`` is given (an
    :class:`ApiClient` over :data:`TIMELINE_HOSTS`), from the Internet Archive. Never raises except
    ``BudgetExceeded``; a failing source is an empty answer and a provenance row. Returns within about
    :data:`TIMELINE_DEADLINE_S` + :data:`DRAIN_S` seconds, keeping whatever either rung finished.

    ``domain``: the company's domain; ``website``: its site URL (its host wins: a tenant on a shared-hosting
    platform is its own host, never the platform); ``home_market``: the company's home country as an ISO
    code or a country name ("SE", "Sweden", "Sverige") — its section is never an expansion, and with no
    home market that this module knows, no locale section is read as one; ``allow``/``known``: the run's
    ``namesafe`` vouched-for words and known names."""
    started = time.monotonic()
    now = now or datetime.now(timezone.utc)
    today = now.date() if isinstance(now, datetime) else now
    site = _site(domain, website, known, allow)
    if site is None:
        return TimelineFacts()
    cutoff = today - timedelta(days=WINDOW_DAYS)
    budget = budget if budget is not None else TimelineBudget()
    home = home_market_of(home_market)
    site_rows: list[SourceRow] = []
    archive_rows: list[SourceRow] = []
    reading = _Reading()                     # ours, not the rung's: what it read survives the rung being cut off

    async def first_party() -> list[TimelineEvent]:
        await _read_sitemaps(gw, site, cutoff, today, budget, site_rows, started + SITEMAP_DEADLINE_S, allow, known,
                             reading)
        return _sitemap_events(reading, cutoff, today, home, allow, known)

    async def archive() -> list[TimelineEvent]:
        assert api is not None
        return await _read_archive(api, site, cutoff, today, home, allow, known, budget, archive_rows,
                                   started + ARCHIVE_DEADLINE_S)

    tasks = [asyncio.ensure_future(first_party())]
    if wayback and api is not None:
        tasks.append(asyncio.ensure_future(archive()))
    try:
        waiting = set(tasks)
        while waiting:
            left = started + TIMELINE_DEADLINE_S - time.monotonic()
            if left <= 0:
                break
            done, waiting = await asyncio.wait(waiting, timeout=left, return_when=asyncio.FIRST_EXCEPTION)
            for task in done:
                if not task.cancelled() and isinstance(task.exception(), BudgetExceeded):
                    raise task.exception()  # type: ignore[misc]
    except BaseException:                    # the run's budget stop, or the caller cancelling us: no orphans
        for task in tasks:
            task.cancel()
        raise
    late = [task for task in tasks if not task.done()]
    for task in late:                        # a rung past the deadline: cancelled, its rows kept
        task.cancel()
    if late:
        await asyncio.wait(late, timeout=DRAIN_S)
    events: list[TimelineEvent] = []
    for task in tasks:
        if not task.done() or task.cancelled():
            log.info("timeline rung stopped at the deadline")
            continue
        exc = task.exception()
        if exc is not None:
            log.info("timeline rung skipped: %s", type(exc).__name__)
            continue
        events += task.result()
    if reading.refused:
        # The site told automated clients to keep out (robots_refused, blocked): it is reported as refusing, and
        # the Internet Archive is not a way round that. The question was already on its way (both rungs run at once,
        # and only the host name was sent); its answer is set aside, and the row says so.
        events = [e for e in events if e.source != "archive"]
        archive_rows[:] = [replace(r, meta={**r.meta, "site_refused": True}) for r in archive_rows]
    events = [e for e in events if _event_shown(e, known, allow)]      # the last gate: nothing but Phiuto's words and clean URLs
    events = sorted(_corroborate(events, reading, cutoff), key=lambda e: (e.is_new, e.date), reverse=True)
    # one page per vendor could flood the list on a site with fifty integrations: per source, the new ones
    # first and then the freshest few
    per_source: Counter[str] = Counter()
    kept: list[TimelineEvent] = []
    for e in events:
        if e.page_class.startswith("integrations/"):
            per_source[e.source] += 1
            if per_source[e.source] > MAX_VENDOR_FACTS:
                continue
        kept.append(e)
    events = kept[:MAX_EVENTS]
    hits = [SourceRow(kind="hit", lane="website", engine="sitemap" if e.source == "sitemap" else "wayback_cdx",
                      url=e.url, title=e.label, outcome="ok",
                      meta={"page_class": e.page_class, "is_new": e.is_new, "date": e.date}) for e in events]
    return TimelineFacts(events=events, sources=site_rows + archive_rows + hits)


_SIGNAL_TYPE: dict[str, SignalType] = {"market": "expansion", "pricing": "product_launch",
                                       "integrations": "product_launch"}

# What a timeline signal SAYS is a fixed template (Phiuto's voice); the engine keys on it, with the evidence's shape,
# to tell a signal read from a date from one whose page could not be fetched (see :func:`timeline_signal_basis`).
_SITEMAP_SUMMARY = ("Their sitemap dates every page of their {label} ({pages} pages) within the last 18 months, the "
                    "earliest to {date}, while it dates other pages of the site earlier.")
_ARCHIVE_SUMMARY = "First seen on their site: {labelled} — {basis}."
_SITEMAP_LEAD = _SITEMAP_SUMMARY.split("{", 1)[0]
_ARCHIVE_LEAD = _ARCHIVE_SUMMARY.split("{", 1)[0]
UNREAD_NOTE: dict[str, str] = {
    "sitemap": "read from a date in their own sitemap; the page itself was not opened",
    "archive": "read from the Internet Archive's first-capture date; the archived page was not opened",
}


def timeline_signal_basis(signal: Signal) -> Literal["sitemap", "archive", ""]:
    """Which date a signal was read from — ``"sitemap"`` or ``"archive"`` — when this module made it, else "".
    Every timeline signal is unverified BECAUSE no page was read, not because one could not be fetched: an
    engine that writes "the source page could not be fetched" for an unverified signal (``deliver.explain``) must
    ask this first. Keyed on the fixed summary template and the evidence's shape (no quote, ungrounded, a
    ``company_site`` URL or an Internet Archive capture), so a company-site claim written by anyone else is not
    taken for one."""
    if not isinstance(signal, Signal) or signal.verified or not signal.evidence:
        return ""
    if any(e.quote or e.grounded for e in signal.evidence):
        return ""
    if signal.summary.startswith(_SITEMAP_LEAD) and all(e.source_kind == "company_site" for e in signal.evidence):
        return "sitemap"
    if signal.summary.startswith(_ARCHIVE_LEAD) and all(
            e.source_kind == "other" and e.url.startswith("https://web.archive.org/web/") for e in signal.evidence):
        return "archive"
    return ""


def unread_note(signal: Signal) -> str:
    """The honest reason a timeline signal is unverified ("read from a date in their own sitemap; the page
    itself was not opened"), or "" for any signal this module did not make."""
    return UNREAD_NOTE.get(timeline_signal_basis(signal), "")


def _signal_shown(ev: TimelineEvent, known: frozenset[str] | set[str], allow: frozenset[str]) -> bool:
    """What a signal repeats of an event — its label, in Phiuto's voice, and its link — passes the second screen (facts
    built by :func:`timeline_facts` already have: this is for facts that were stored, edited or built by hand)."""
    return (bool(ev.label) and screen_text(ev.label, allow | _vendor_names()[1], known) == ev.label
            and _shown_url(ev.url, known, allow) and (not ev.observed_at or _stamp(ev.observed_at) == ev.observed_at))


def _date_only(sig: Signal) -> Signal:
    """Halve a score once more: a signal read from a DATE alone (a page-edit stamp, a first-capture day) is
    unverified (``score_signal`` already halves that) and unread. The most a fresh one can score is then 0.175
    (expansion) or 0.15 (product launch) — below both routing floors (0.2, 0.3): a page-edit date cannot by
    itself make an account "a good fit and a reason to get in touch"."""
    sig.strength = round(sig.strength * DATE_ONLY_FACTOR, 4)     # 4 places: 3 would tie neighbouring days
    sig.strength_label = "strong" if sig.strength >= 0.55 else "moderate" if sig.strength >= 0.3 else "weak"
    return sig


def timeline_signals(facts: TimelineFacts, *, now: datetime | None = None, allow: frozenset[str] = frozenset(),
                     known: frozenset[str] | set[str] = frozenset()) -> list[Signal]:
    """At most :data:`MAX_SIGNALS` signals from the NEW sections: a market section is ``expansion``, a
    pricing or integrations page ``product_launch``. Scored by ``signals.score_signal`` and then halved again
    (:func:`_date_only`), so every one is weak and none reaches a routing floor; never verified (Phiuto read a
    date, not the page: :func:`timeline_signal_basis` says so); one per section, the strongest. ``allow``/``known`` are the
    run's ``namesafe`` inputs: an event whose label or link does not pass the second screen (:func:`_signal_shown`) makes
    no signal, whatever built the facts."""
    from .signals import score_signal       # signals will call this module (X1): a top-level import would be a cycle

    today = (now or datetime.now(timezone.utc)).date()
    best: dict[str, Signal] = {}
    for ev in facts.events:
        kind = _SIGNAL_TYPE.get(ev.kind)
        if not ev.is_new or kind is None or not _signal_shown(ev, known, allow):
            continue
        try:
            day = date.fromisoformat(ev.date)
        except ValueError:
            continue
        # a fixed template filled from structured fields; the label is Phiuto's own (a vendor name in it
        # comes from Phiuto's own tables), the basis is Phiuto's sentence — no third-party text in Phiuto's voice
        if ev.source == "sitemap":
            summary = _SITEMAP_SUMMARY.format(label=ev.label, pages=ev.pages, date=ev.date)
        else:
            summary = _ARCHIVE_SUMMARY.format(labelled=_with_article(ev.label), basis=ev.basis)
        sig = _date_only(score_signal(Signal(
            type=kind, summary=summary, date=ev.date, age_days=max(0, (today - day).days), verified=False,
            evidence=[Evidence(url=ev.url, quote="", grounded=False, fetched_at=ev.observed_at or "",
                               source_kind="company_site" if ev.source == "sitemap" else "other")])))
        held = best.get(ev.page_class)
        if held is None or sig.strength > held.strength:
            best[ev.page_class] = sig
    return sorted(best.values(), key=lambda s: (-s.strength, s.date))[:MAX_SIGNALS]


__all__ = [
    "DATE_ONLY_FACTOR", "MAX_SIGNALS", "PageClass", "UNREAD_NOTE", "Rules", "SitemapDoc", "TIMELINE_HOSTS", "TimelineBudget", "TimelineEvent",
    "TimelineFacts", "WAYBACK_CDX", "WAYBACK_MIN_INTERVAL_S", "WINDOW_DAYS", "cdx_regex", "classify_path",
    "home_market_of", "host_reads_personal", "is_person_path", "lastmod_trustworthy", "load_rules", "parse_lastmod", "parse_sitemap",
    "robots_sitemaps", "timeline_facts", "timeline_signal_basis", "timeline_signals", "unread_note",
]
