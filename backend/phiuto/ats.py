"""``hiring.ats`` — live hiring by team, read from the company's OWN public job board (an applicant tracking
system's hosted board), for companies anywhere — including the many that never post to Platsbanken.

Two steps, both deterministic, no model and no search engine:

1. **Detect** (no request). The pages the run already fetched from the company's own site (home, /careers,
   /jobs) are read for a link, a ``<script src>`` or an ``<iframe src>`` (of the page's live markup: never one in a
   comment, a script, a style or a template) pointing at a known board — and a careers address of their own that the
   gateway followed to a vendor's board counts too (only that address is read, never the vendor's page). A page that
   names no vendor host is not parsed at all. A link to a vendor's marketing site ("Powered by Greenhouse") is not
   a board; neither is a page on anyone else's site, a person page, a look-alike host (``evil-lever.co``,
   ``jobs.lever.co.attacker.example``) or a board token outside ``^[A-Za-z0-9_-]{1,64}$``. When a page links
   several boards and none of them names the company (an investor's "jobs in our portfolio" page), no board is
   attributed at all; a lone board whose token does not name the company is theirs only when it was seen on their
   home or careers page, embedded, or redirected to — on a customers, news or case-study page it is somebody
   else's — and unless its token names the company, or the board states a company that agrees, it is only "linked"
   (:attr:`HiringFacts.only_linked`: not verified, worded neutrally). The company's
   own site is its registrable domain; on a shared-hosting suffix (``fiktivia.github.io``) its own host only; on a
   second-level suffix (``acme.co.uk``, ``acme.com.sg``, ``acme.co.at``) its name plus the suffix, never the suffix
   (``models.registrable_domain`` lists only some of them, so the module guards this itself).
2. **Read** one board per company, one keyless GET, through :class:`~phiuto.apiclient.ApiClient` on the frozen
   :data:`ATS_HOSTS`:

   =========================  ===============================================================  ====================
   vendor                     endpoint                                                         read / detect-only
   =========================  ===============================================================  ====================
   Greenhouse                 ``boards-api.greenhouse.io/v1/boards/<token>/departments``       read
   Lever (global / EU)        ``api.lever.co`` / ``api.eu.lever.co`` ``/v0/postings/<site>``   read
   Ashby                      ``api.ashbyhq.com/posting-api/job-board/<name>``                 read
   Workable                   ``apply.workable.com/api/v1/widget/accounts/<sub>``              read
   Teamtailor (2026-10-11)    ``<c>.teamtailor.com/jobs.rss`` — an RSS feed, first 100 jobs    read
   Personio (2026-10-11)      ``<c>.jobs.personio.de`` / ``.com`` ``/xml?language=en``         read
   Greenhouse EU data centre  no keyless API host found (``boards-api.eu.greenhouse.io``      detect-only
                              does not resolve)
   Recruitee                  ``<c>.recruitee.com/api/offers/`` answers today, but calls need  detect-only
                              a token the company's own admin issues from 2027-02-10; its XML
                              feed has no public address
   Teamtailor on the          a script from ``teamtailor-cdn.com`` names no tenant: the feed   read through the
   company's own domain       is ``/jobs.rss`` on that host                                    gateway
   SmartRecruiters            its API's robots.txt disallows every agent but LinkedInBot      detect-only
   =========================  ===============================================================  ====================

   A tenant vendor's board is the customer's name under the vendor's domain, so its host is built from the board's token (one
   DNS label, checked twice — here and by ``ApiClient``'s ``*.vendor`` entries, which admit one label and nothing deeper) and a
   customer who moved to their own domain answers a redirect that is not followed. Teamtailor's feed and Personio's list are
   XML, read with nothing expanded or fetched (a DTD or an entity in the prolog refuses the whole body) and only the
   allow-listed fields: never the posting's description (Teamtailor escapes it into ``<description>``; Personio puts it in
   ``jobDescriptions``), a recruiter, a salary, a keyword or an office's street address. Shapes: Teamtailor's feed was fetched
   live on 2026-10-11 (``tt:`` namespace ``https://teamtailor.com/locations``; ``pubDate`` is RFC 2822); Personio's from its
   developer documentation and one live list.

   A careers site a company serves from its own host is its own website, so that feed is not read through the API
   client: it goes through the gateway, where its robots.txt, the politeness delay and the deny list apply.

   A detect-only board is still a fact: "their own site links a Teamtailor job board", with the board's URL.

The company's own careers page may also state its openings for machines (schema.org ``JobPosting`` JSON-LD):
:func:`declared_hiring` reads title, ``datePosted`` and ``validThrough`` from it, with no request of its own.

Greenhouse is read through ``/departments``, not ``/jobs?content=false``: the job objects are the same
content-free ones (no description) but grouped by department, which is the point of "hiring by team", in the same
one request. Shapes verified against the live endpoints on 2026-09-29: Greenhouse ``/departments`` and ``/jobs``
(board ``discord``: 58 departments, 48 jobs listed once each, a "No Department" entry with id 0, ISO dates with an
offset), Lever global and EU (``leverdemo``, ``spotify``; ``createdAt`` in epoch milliseconds; ``limit`` honoured),
Ashby (``linear``; ISO ``publishedAt`` with milliseconds, ``isListed``; an unknown board is HTTP 404), Workable
(``huggingface``; ``published_on``/``created_at`` as ``YYYY-MM-DD``; a location may be ``hidden``). Greenhouse EU
hosts, Workable's legacy ``<sub>.workable.com`` spelling and every detect-only vendor's URL shape are from vendor
docs, unverified live.

Terms, as found: Greenhouse — "Job Board data is publicly available, so authentication is not required for any GET
endpoints"; its API robots.txt disallows only ``/embed/``. Lever — published postings are "publicly viewable";
robots ``Allow: /``, ``Crawl-delay: 1`` (so this module spaces its requests one second per host). Ashby — the docs
state no terms (unclear); its robots.txt answers 401, which RFC 9309 reads as "no rules". Workable — documents this
endpoint for building careers pages; robots allow all, ``Content-Signal: ai-train=no`` (Phiuto trains nothing).

Personal data: postings are people-free by construction. Per vendor an ALLOW-LIST is read — title, department /
team, location, the created / first-published date and the job's absolute URL — and nothing else: never a
description, opening, list, "additional" block, Greenhouse ``metadata`` (a hiring-manager custom field), Workable's
company blurb, a recruiter, a mailbox or compensation. Every string that leaves passes :func:`screen_text`: it is
withheld whole when it holds an e-mail address (also written out: "anna.svensson at fiktivia.se", "[ät]"), a
messenger handle, a phone number, a link, a letter that only looks Latin, wording addressed to a model
(:func:`untrusted.instructs`: a board is written by whoever owns it), a person cue ("contact:", "reports to",
"hiring manager") beside a name of any shape, or — by :mod:`namesafe` — a name. Every one of those tests is run on the
text as it stands and on a twin without marks (every character of category M, whatever its combining class: variation
selectors and enclosing marks too), since ``namesafe`` joins the two words of a name across white space only (a mark
or a blank letter between "Anna" and "Svensson" splits the name for it, not for a reader). (The job-board vocabulary
in ``data/ats_vocabulary.json`` vouches for title words beside a role word, never for a given name, a surname or a
name the run knows.) Then the SHARED second screen (``extras_types.screen_text``, final review 2026-09-30) reads the
string as the board sent it and as it would leave, IN ADDITION to all of the above: a name written around the filters
(a hyphen, an underscore, a camel-case boundary, spaced-out letters, an invisible character inside a word or where a
space belongs, the surname first, an initial, a nickname), an address written out or escaped
("anders . karlsson @ gmail . com", "anders&#64;gmail.com", "anders%40gmail.com", "snabel-a … punkt …"), a profile
without its host ("in/anders-karlsson", "lnkd.in/x", "anders.bsky.social") and a phone number in digit words or in a
layout the module's own pattern does not read. The text that leaves is still this module's own (a variation selector
inside an emoji stays); the shared screen only judges. A URL that leaves passes :func:`screen_url` (https, a plain
ASCII DNS host — no backslash, escape or IP address —, not a person page, no name in its path or in the labels of its
host, and no white space, control, format or invisible character however it is written: "%20", "%09", "%0a",
"%E2%80%8B", "&#32;", "%2520"); a job URL is rebuilt
from its host and path plus a job id, and is kept only on the vendor's board host or on a host of the company's own
pages that the run held. A board whose URL itself names someone is not
attributed at all. The company name a board states (Greenhouse ``company_name``, Workable ``name``) is used only to
check the board is theirs and never leaves this module.

Bounded and quiet: one board and one request per company (:data:`MAX_BOARDS_PER_COMPANY`,
:data:`REQUESTS_PER_BOARD`), a per-run request budget (:class:`RunBudget`), a process-wide slot per vendor host
(:data:`HOST_INTERVAL_S`, waited for at most :data:`MAX_QUEUE_S` before the transfer deadline starts), a
process-wide cool-down after HTTP 429/503 (:data:`HOST_COOLDOWN_S`), a streamed body cap, a JSON depth cap, a
transfer deadline, and a CPU deadline for parsing and screening a body (:data:`MAX_DIGEST_S`) and one for reading
the company's pages for boards (:data:`MAX_DETECT_S`, kept between two pages), both on this module's own two worker
threads and both started by the worker when it starts (a wait for a free worker, at most :data:`MAX_POOL_WAIT_S`, is
not charged to it). A parse counts every step — a duplicate, a junk element, a department — against a cap of
:data:`STEP_FACTOR` per counted posting, and the depth walk keeps the deadline too. :data:`STUDY_TIMEOUT_S` covers every
bound. Anything unexpected is "nothing found"; nothing here raises
into a run.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field, replace
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from functools import lru_cache
from html import unescape
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, quote, unquote, urlencode, urljoin, urlsplit

import httpx
from lxml import etree

from . import extras_types as _shared      # the shared second screen (final review 2026-09-30)
from . import namesafe, sitefacts
from . import signals as _signals          # a module binding: resolved at call time, so signals may import this one
from .apiclient import ApiClient, ApiUnavailable, expected_shape
from .context import PAGE_KINDS, segment_matches
from .extras_types import SourceRow
from .gateway import DENY_HOSTS, FetchResult
from .htmltext import distinctive_words, names_company, normalise
from .models import Evidence, Signal, now_iso, registrable_domain
from .untrusted import instructs
from .urls import ascii_host, isolated_site

log = logging.getLogger("phiuto.ats")

ATS_HOSTS: frozenset[str] = frozenset({
    "boards-api.greenhouse.io", "api.lever.co", "api.eu.lever.co", "api.ashbyhq.com", "apply.workable.com",
    # a customer's board is its name under the vendor's domain: exactly one label (``apiclient``), built from a token that
    # passed ``_TOKEN`` and ``_TENANT``
    "*.teamtailor.com", "*.jobs.personio.de", "*.jobs.personio.com"})
LANE = "job_ads"
ENGINE = "ats"

# ── caps (per company unless named per run or process-wide) ─────────────────
MAX_BOARDS_PER_COMPANY = 1          # only the board chosen by choose_board is ever read
REQUESTS_PER_BOARD = 1              # no paging, no fallback host: the board's link says which instance it is on
MAX_REQUESTS_PER_RUN = 30           # RunBudget's default: ATS reads across every company of one run
MAX_POSTINGS_READ = 500             # postings screened and kept, the newest first; every posting is still counted
MAX_POSTINGS_COUNTED = 20_000       # postings counted for n_open and by_department
MAX_BODY_BYTES = 4_000_000          # streamed; Lever and Ashby always send descriptions, which we then drop
MAX_JSON_DEPTH = 32                 # the deepest live shape is 8
LEVER_LIMIT = 100                   # research-ats: Lever sends each ad's text several times (10-17 KB a posting)
REQUEST_TIMEOUT_S = 15.0            # the transfer only: the host slot is waited for before it starts
HOST_INTERVAL_S = 1.0               # between two ATS requests to one vendor host, process-wide (Lever: Crawl-delay 1)
MAX_QUEUE_S = 10.0                  # the longest a read waits for its host slot; past it: not read this time
HOST_COOLDOWN_S = 900.0             # after HTTP 429/503: no request to that host for 15 minutes, process-wide
MAX_DIGEST_S = 3.0                  # CPU for parsing and screening one body; past it the read is cut short
DIGEST_GRACE_S = 1.0                # how long past MAX_DIGEST_S the caller waits for the worker thread
MAX_DETECT_S = 5.0                  # detection over the company's pages, on the worker threads
MAX_POOL_WAIT_S = 5.0               # the longest a body or a page set waits for one of the two worker threads
STEP_FACTOR = 4                     # parse steps allowed per counted posting: duplicates and junk are steps too
MAX_OWN_HOSTS = 16                  # hosts of the company's own pages remembered for a job URL
MAX_PAGES_SCANNED = 12
MAX_HTML_CHARS = 2_000_000          # of each page, read for iframes (the page extractor skips them)
MAX_URLS_PER_PAGE = 2_000
MAX_IFRAMES_PER_PAGE = 50
MAX_BOARDS_DETECTED = 8
MAX_LOCATIONS_PER_POSTING = 8
MAX_DEPARTMENTS_OUT = 15
MAX_LOCATIONS_OUT = 12
MAX_MATCHING_OUT = 10
MAX_TEXT_CHARS = 160
MAX_URL_CHARS = 600
MAX_SIGNAL_AGE_DAYS = 730           # as signals._MAX_AGE_DAYS: nothing older than 24 months is a reason to call
_STUDY_MARGIN_S = 4.0


@dataclass(frozen=True)
class AtsCaps:
    max_postings: int = MAX_POSTINGS_READ
    max_counted: int = MAX_POSTINGS_COUNTED
    max_body_bytes: int = MAX_BODY_BYTES
    max_json_depth: int = MAX_JSON_DEPTH
    lever_limit: int = LEVER_LIMIT
    timeout_s: float = REQUEST_TIMEOUT_S
    host_interval_s: float = HOST_INTERVAL_S
    queue_s: float = MAX_QUEUE_S
    cooldown_s: float = HOST_COOLDOWN_S
    digest_s: float = MAX_DIGEST_S
    detect_s: float = MAX_DETECT_S
    pool_wait_s: float = MAX_POOL_WAIT_S
    max_pages_scanned: int = MAX_PAGES_SCANNED
    max_html_chars: int = MAX_HTML_CHARS
    max_boards_detected: int = MAX_BOARDS_DETECTED

    @property
    def study_timeout_s(self) -> float:
        """The longest :func:`study` can take with these caps: a wait for a worker and detection, the host slot, the
        transfer, a wait for a worker and the parse, a second of grace for each worker, and a margin. The caller's
        ``quietly`` deadline must be at least this, or provenance rows are lost."""
        return (2 * self.pool_wait_s + self.detect_s + self.queue_s + self.timeout_s + self.digest_s
                + 2 * DIGEST_GRACE_S + _STUDY_MARGIN_S)


DEFAULT_CAPS = AtsCaps()
STUDY_TIMEOUT_S = DEFAULT_CAPS.study_timeout_s


class RunBudget:
    """The ATS requests one run may still make, shared by every company in it. Build one per run. A unit is spent
    only when a request is about to leave the process."""

    def __init__(self, requests: int = MAX_REQUESTS_PER_RUN) -> None:
        self.left = max(0, requests)
        self.used = 0

    def take(self) -> bool:
        if self.left <= 0:
            return False
        self.left -= 1
        self.used += 1
        return True


# Process-wide, like apiclient._LAST_REQUEST: every run of this process shares one egress IP, so a vendor host's
# pace and its "slow down" are everyone's. No asyncio primitive is held across event loops: each check-and-set
# below runs between two awaits, so it is atomic.
_NEXT_SLOT: dict[str, float] = {}       # host → monotonic time the next ATS request to it may start
_COOLING: dict[str, float] = {}         # host → monotonic time until which it gets no request (after 429/503)
# Parsing and screening a body, and reading pages for boards, are CPU work: two threads of this module's own, so
# a slow board never takes the loop's default executor from the rest of the run (as people._CARD_POOL).
_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="phiuto-ats")


# ── vendors ──────────────────────────────────────────────────────────────────

VENDORS: dict[str, str] = {
    "greenhouse": "Greenhouse", "lever": "Lever", "ashby": "Ashby", "workable": "Workable",
    "recruitee": "Recruitee", "teamtailor": "Teamtailor", "personio": "Personio", "smartrecruiters": "SmartRecruiters"}
_READ_VENDORS = frozenset({"greenhouse", "lever", "ashby", "workable", "teamtailor", "personio"})
_TEAMTAILOR_PAGE = 100                                      # jobs in Teamtailor's feed unless ``per_page`` / ``offset`` are sent
_XML_VENDORS = frozenset({"teamtailor", "personio"})        # an RSS feed and an XML feed, not a JSON API
_TOKEN = re.compile(r"[A-Za-z0-9_-]{1,64}")
_TENANT = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")      # a token that is also one DNS label (a host is built from it)
_TENANT_SUFFIXES = (".teamtailor.com", ".jobs.personio.de", ".jobs.personio.com")

_GH_HOSTS = frozenset({"boards.greenhouse.io", "job-boards.greenhouse.io"})
_GH_EU_HOSTS = frozenset({"boards.eu.greenhouse.io", "job-boards.eu.greenhouse.io"})
_LEVER_HOSTS = {"jobs.lever.co": "", "jobs.eu.lever.co": "eu"}
# Subdomains and first path segments that are the vendor's own site, product or aggregator — never a tenant.
_RESERVED_SUBS = frozenset({
    "www", "app", "api", "apply", "jobs", "job", "career", "careers", "help", "support", "docs", "status", "blog",
    "resources", "developers", "developer", "partners", "marketplace", "cdn", "assets", "static", "scripts", "login",
    "auth", "go", "get", "info", "mail", "community", "academy", "integrations", "workable", "recruitee", "teamtailor",
    "personio"})
_RESERVED_PATHS = {
    "greenhouse": frozenset({"embed", "v1", "static", "assets"}),
    "lever": frozenset({"embed", "static", "assets"}),
    "ashby": frozenset({"api", "static", "assets"}),
    "workable": frozenset({"j", "api", "embed", "static", "assets", "careers"}),
    "smartrecruiters": frozenset({"oneclick-ui", "sr-jobs", "ni", "static", "assets", "api"}),
}
# Where a posting's own URL may point: the vendor's board host, or the company's own host.
_JOB_HOSTS = {
    "greenhouse": _GH_HOSTS | _GH_EU_HOSTS, "lever": frozenset(_LEVER_HOSTS), "ashby": frozenset({"jobs.ashbyhq.com"}),
    "workable": frozenset({"apply.workable.com"})}
# The query parameters that name a job on a company's own careers page (Greenhouse and Ashby embeds); every other
# parameter, and the fragment, is dropped from a job URL.
_JOB_ID_PARAMS = frozenset({"gh_jid", "ashby_jid"})
_EMBED_HOW = frozenset({"script", "iframe"})
# Hosting suffixes whose subdomains are different people's and companies' sites: there, a company owns its own
# host only, never the registrable domain (``fiktivia.github.io`` is not ``annasvensson.github.io``).
_SHARED_HOSTING = frozenset({
    "github.io", "gitlab.io", "netlify.app", "netlify.com", "vercel.app", "herokuapp.com", "webflow.io",
    "wixsite.com", "wordpress.com", "blogspot.com", "pages.dev", "web.app", "firebaseapp.com", "azurewebsites.net",
    "appspot.com", "squarespace.com", "myshopify.com", "notion.site", "framer.website", "framer.app", "carrd.co",
    "glitch.me", "onrender.com", "fly.dev", "surge.sh", "weebly.com", "jimdosite.com", "strikingly.com",
    "godaddysites.com", "business.site", "cloudfront.net", "amazonaws.com", "ghost.io", "substack.com"})


@dataclass(frozen=True)
class Board:
    vendor: str            # a key of VENDORS
    token: str             # board token / site / name / subdomain; "" when only a vendor script was seen
    board_url: str         # the public board page, or the host of the company's own site that embeds it
    site_domain: str       # the company's site: its registrable domain, or its own host on a shared-hosting suffix
    found_on: str          # the page it was found on (for the caller's provenance; never in HiringFacts)
    how: str               # link | script | iframe | redirect (their own careers address led to the vendor's board)
    region: str = ""       # "eu" for Lever's and Greenhouse's EU instances
    own_hosts: tuple[str, ...] = ()     # the hosts of their own pages the run held ("www." dropped): a job URL may sit on one
    trusted: bool = True   # seen on their home or careers page, or embedded / redirected to: not only on a customers page

    @property
    def label(self) -> str:
        return VENDORS.get(self.vendor, self.vendor)

    @property
    def fetchable(self) -> bool:
        return (self.vendor in _READ_VENDORS and _TOKEN.fullmatch(self.token) is not None
                and not (self.vendor == "greenhouse" and self.region == "eu")
                and (self.vendor not in _XML_VENDORS or _TENANT.fullmatch(self.token.casefold()) is not None))


def api_url(board: Board, caps: AtsCaps = DEFAULT_CAPS) -> str:
    """The one request a readable board costs (the token already passed ``_TOKEN``; quoted all the same)."""
    token = quote(board.token, safe="")
    if board.vendor == "greenhouse":
        return f"https://boards-api.greenhouse.io/v1/boards/{token}/departments"
    if board.vendor == "lever":
        host = "api.eu.lever.co" if board.region == "eu" else "api.lever.co"
        return f"https://{host}/v0/postings/{token}?mode=json&limit={max(1, caps.lever_limit)}"
    if board.vendor == "ashby":
        return f"https://api.ashbyhq.com/posting-api/job-board/{token}?includeCompensation=false"
    if board.vendor == "workable":
        return f"https://apply.workable.com/api/v1/widget/accounts/{token}"
    if board.vendor in _XML_VENDORS and not board.fetchable:
        return ""                         # no tenant (a script on their own site), or a token that is not one DNS label
    if board.vendor == "teamtailor":      # the board's RSS feed: its first 100 jobs by default (Teamtailor's support guide)
        return f"https://{token.casefold()}.teamtailor.com/jobs.rss"
    if board.vendor == "personio":        # ``language`` only picks the description language, which is never read
        family = "jobs.personio.com" if (urlsplit(board.board_url).hostname or "").endswith(".jobs.personio.com") else "jobs.personio.de"
        return f"https://{token.casefold()}.{family}/xml?language=en"
    return ""


# ── the company's own site; person pages ────────────────────────────────────


# A host as a resolver takes it: ASCII letters, digits and hyphens in labels of at most 63, a last label that is not all
# digits (no IP address). ``urlsplit`` hands back whatever sits before the first "/" of the authority — a backslash
# (which every browser reads as a "/"), a "%2f", a space — so a host is checked, not trusted.
_LDH = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+")
# The second-level labels countries register commercial, academic and government names under (``co.uk``, ``com.sg``,
# ``ne.jp``, ``co.at``): two of them beside a two-letter country code are a public suffix, not a company. Not the Public
# Suffix List — ``models.registrable_domain`` knows only some of them — and it errs to the safe side: a company whose
# own name is one of these labels ("go.se") is not found, where the other error would credit every ``.co.at`` site to
# one company.
_GENERIC_SECOND = frozenset({
    "com", "co", "net", "org", "gov", "edu", "ac", "or", "ne", "go", "mil", "ltd", "plc", "nom", "asso", "gouv", "nhs",
    "sch", "biz", "gen", "firm", "ind", "res", "web", "govt", "school", "gob", "gv", "ad", "ed", "gr", "lg"})
# Suffixes of a country code under a generic top level that anyone can register under.
_PRIVATE_SUFFIXES = frozenset({"eu.com", "uk.com", "gb.com", "us.com", "de.com", "cn.com", "ru.com", "sa.com",
                               "za.com", "br.com", "kr.com", "jpn.com", "hu.com", "gb.net", "uk.net"})


def _ascii_host(host: str | None) -> str:
    """``host`` as lower-case ASCII DNS labels (an internationalised name in punycode), or "" when it is no plain DNS
    name: a backslash, an escape, a space, an IP address, an empty or over-long label."""
    text = (host or "").rstrip(".").casefold()
    if not text or len(text) > 253:
        return ""
    if not text.isascii():
        try:
            text = text.encode("idna").decode("ascii")
        except UnicodeError:
            return ""
    return text if _LDH.fullmatch(text) and not text.rsplit(".", 1)[-1].isdigit() else ""


def _registrable(host: str) -> str:
    """The registrable domain of an ASCII host — ``models.registrable_domain`` — corrected where that function falls
    back to the last two labels: a generic second-level label under a country code (``co.at``, ``com.ro``), or a
    country code under ``.com`` (``eu.com``), is a public suffix, and one more label is the company. "" when the host
    is nothing but a suffix."""
    host = host.removeprefix("www.")
    reg = ascii_host(registrable_domain(host))
    labels = reg.split(".")
    if len(labels) == 2 and (reg in _PRIVATE_SUFFIXES or (labels[0] in _GENERIC_SECOND and len(labels[1]) == 2)):
        parts = host.split(".")
        return ".".join(parts[-3:]) if len(parts) > 2 else ""
    return reg


def _site_key(company_domain: str) -> str:
    """What the company's own site is: its registrable domain, or — on a shared-hosting suffix — its own host;
    "" when there is none (a bare suffix is nobody's site). ASCII (an internationalised name in punycode)."""
    raw = (company_domain or "").strip()
    try:
        host = _ascii_host(urlsplit(raw if "://" in raw else f"https://{raw}").hostname).removeprefix("www.")
    except ValueError:
        return ""
    reg = _registrable(host) if host else ""
    if reg in _SHARED_HOSTING:
        return "" if host == reg else host
    tenant = ascii_host(isolated_site(host))
    # one customer's name on a platform the list above does not know is that customer's site
    return tenant if reg and tenant.endswith("." + reg) else reg


def _on_site(host: str, site: str) -> bool:
    host = _ascii_host(host)
    return bool(site) and bool(host) and (host == site or host.endswith("." + site))


def _fold_segment(segment: str) -> str:
    """One path segment as the person-page list reads it: percent-decoding undone, accents and case folded, ``_`` as
    ``-`` ("Författare", "our_team")."""
    text = unicodedata.normalize("NFKD", unquote(segment))
    return "".join(c for c in text if unicodedata.category(c)[0] != "M").casefold().replace("_", "-")


# Path segments of a page about a person or a list of them: never read, never returned. The engine's own
# team-page vocabulary (``context.PAGE_KINDS["team"]``) and the extras' person lists, in one place here (a test
# holds it to the timeline table's).
_PERSON_SEGMENTS = frozenset(_fold_segment(word) for word in {
    "team", "our-team", "the-team", "meet-the-team", "vart-team", "people", "our-people", "person", "persons", "staff",
    "employees", "author", "authors", "autor", "autoren", "writer", "writers", "forfattare", "forfatter",
    "leadership", "management", "management-team", "board", "board-of-directors", "board-members", "directors",
    "founders", "founder", "advisors", "advisory-board", "experts", "consultants", "speaker", "speakers", "profile",
    "profiles", "user", "users", "member", "members", "contacts", "contact-people", "contact-person",
    "contact-persons", "press-contacts", "presskontakter", "presskontakt", "pressekontakt", "medarbetare",
    "medarbetarna", "var-personal", "personal", "personalen", "ledning", "ledningen", "ledningsgrupp",
    "ledningsgruppen", "styrelse", "styrelsen", "kontaktpersoner", "konsulter", "medarbeidere", "ansatte", "ledelse",
    "ledelsen", "styre", "styret", "konsulenter", "medarbejdere", "bestyrelse", "henkilosto", "henkilöstö", "johto",
    "johtoryhma", "hallitus", "yhteyshenkilot", "mitarbeiter", "vorstand", "geschaftsfuhrung", "geschaeftsfuehrung",
    "geschäftsführung", "ansprechpartner", "equipe", "équipe", "dirigeants", "gouvernance",
    # the timeline table's second pass: staff, colleagues, lawyers and consultants, in the languages it covers
    "advokat", "advokater", "ansatt", "anstallda", "attorney", "attorneys", "colleagues", "consultant", "employee",
    "jurist", "jurister", "kollegaer", "kollegor", "konsulent", "lawyer", "lawyers", "medarbeider", "medarbejder",
    "personer", "profil", "profiler",
} | {word for word in PAGE_KINDS["team"] if "/" not in word})


def _person_url(url: str) -> bool:
    """A URL that is a person page (``/team``, ``/about/management``, ``/~anna``) or a deny-listed social host."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return True
    if registrable_domain(parts.hostname or "") in DENY_HOSTS:
        return True
    for segment in parts.path.split("/"):
        if _fold_segment(segment) in _PERSON_SEGMENTS or unquote(segment).startswith(("@", "~")):
            return True
    return False


# ── detection ────────────────────────────────────────────────────────────────

# A page names a vendor's host, or it holds no board: nothing else of it is parsed. Plain substring tests on the
# lower-cased page — a case-insensitive alternation costs ~200 ms on a 2.5 MB page, these ~10 ms.
_VENDOR_HINTS = ("greenhouse.io", "lever.co", "ashbyhq.com", "workable.com", "recruitee.com", "teamtailor",
                 "personio.de", "personio.com", "smartrecruiters.com")


def _names_a_vendor(html: str) -> bool:
    low = html.lower()
    return any(hint in low for hint in _VENDOR_HINTS)


# One left-to-right pass over the page: a comment, a script, a style, a template (and the other elements whose text is
# never markup) is consumed whole — to its end, or to the end of the page when it is never closed, as a browser reads
# it — and an <iframe> tag is taken only where the pass meets it outside all of those. So a board that the company
# migrated away from and left in a comment, or an <iframe> written inside a script string, is not a live embed. Each
# alternative consumes what it matches, so the scan is linear on any page.
_LIVE_IFRAME = re.compile(
    r"<!--.*?(?:-->|\Z)|<(script|style|template|textarea|title|noembed|xmp)\b.*?(?:</\1\s*>|\Z)"
    r"|<iframe\b([^<>]{0,2000})>", re.I | re.S)
_SRC_ATTR = re.compile(r"""(?:^|\s)(?:data-)?src\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+))""", re.I)


def _iframe_srcs(html: str, base: str) -> list[str]:
    """``<iframe src>`` (and ``data-src``) of the page's live markup only: the page extractor skips iframes, and an
    embedded board is often one. At most :data:`MAX_IFRAMES_PER_PAGE`."""
    out: list[str] = []
    for tag in _LIVE_IFRAME.finditer(html or ""):
        if tag.group(2) is None:            # a comment, a script or the like: consumed, not read
            continue
        for m in _SRC_ATTR.finditer(tag.group(2)):
            value = unescape(next(g for g in m.groups() if g is not None)).strip()
            if not value:
                continue
            try:
                out.append(urljoin(base, value))
            except ValueError:
                continue
            if len(out) >= MAX_IFRAMES_PER_PAGE:
                return out
    return out


def _sent_from_own_site(page: FetchResult, site: str) -> bool:
    """The address the run asked for is on the company's own site (and is no person page), though the page it got
    is somewhere else: their careers link redirected to a vendor's board."""
    try:
        asked = urlsplit(page.url)
    except ValueError:
        return False
    return (asked.scheme in ("http", "https") and _on_site(asked.hostname or "", site)
            and not _person_url(page.url))


def _candidates(page: FetchResult, page_url: str, caps: AtsCaps) -> list[tuple[str, str]]:
    text = page.html or ""
    if not _names_a_vendor(text):
        return []
    try:
        parsed = page.page
    except Exception:
        return []
    out = [(src, "script") for src in parsed.script_srcs[:MAX_URLS_PER_PAGE]]
    out += [(src, "iframe") for src in _iframe_srcs(text[: caps.max_html_chars], page_url)]
    out += [(link.url, "link") for link in parsed.links[:MAX_URLS_PER_PAGE]]
    return out


def _single_sub(host: str, parent: str) -> str:
    """``fiktivia`` for ``fiktivia.recruitee.com``; "" for the parent itself or a deeper host
    (``a.b.recruitee.com``)."""
    if not host.endswith("." + parent):
        return ""
    sub = host[: -len(parent) - 1]
    return sub if sub and "." not in sub and sub not in _RESERVED_SUBS else ""


def _board_at(url: str, how: str) -> tuple[str, str, str, str] | None:
    """``(vendor, token, region, board_url)`` when ``url`` points at a job board, else None."""
    try:
        parts = urlsplit(url.strip())
        port = parts.port
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or parts.username or parts.password or port not in (None, 80, 443):
        return None
    host = (parts.hostname or "").rstrip(".")
    segments = [s for s in parts.path.split("/") if s]
    first = segments[0] if segments else ""
    region = ""
    if host in _GH_HOSTS or host in _GH_EU_HOSTS:
        vendor, region = "greenhouse", "eu" if host in _GH_EU_HOSTS else ""
        token = next((v for k, v in parse_qsl(parts.query) if k == "for"), "") if first == "embed" else first
        if first != "embed" and first in _RESERVED_PATHS["greenhouse"]:
            return None
        board_url = f"https://job-boards{'.eu' if region else ''}.greenhouse.io/{token}"
    elif host in _LEVER_HOSTS:
        vendor, region, token = "lever", _LEVER_HOSTS[host], first
        board_url = f"https://{host}/{token}"
    elif host == "jobs.ashbyhq.com":
        vendor, token = "ashby", first
        board_url = f"https://jobs.ashbyhq.com/{token}"
    elif host == "apply.workable.com" or _single_sub(host, "workable.com"):
        vendor, token = "workable", first if host == "apply.workable.com" else _single_sub(host, "workable.com")
        board_url = f"https://apply.workable.com/{token}/"
    elif _single_sub(host, "recruitee.com"):
        vendor, token = "recruitee", _single_sub(host, "recruitee.com")
        board_url = f"https://{token}.recruitee.com/"
    elif _single_sub(host, "teamtailor.com"):
        vendor, token = "teamtailor", _single_sub(host, "teamtailor.com")
        board_url = f"https://{token}.teamtailor.com/jobs"
    elif how == "script" and (host == "teamtailor-cdn.com" or host.endswith(".teamtailor-cdn.com")):
        return ("teamtailor", "", "", "")      # their own careers site runs on Teamtailor: its host is the board
    elif _single_sub(host, "jobs.personio.de") or _single_sub(host, "jobs.personio.com"):
        parent = "jobs.personio.de" if host.endswith(".jobs.personio.de") else "jobs.personio.com"
        vendor, token = "personio", _single_sub(host, parent)
        board_url = f"https://{token}.{parent}/"
    elif host in ("jobs.smartrecruiters.com", "careers.smartrecruiters.com"):
        vendor, token = "smartrecruiters", first
        board_url = f"https://jobs.smartrecruiters.com/{token}"
    else:
        return None
    if token in _RESERVED_PATHS.get(vendor, ()) or _TOKEN.fullmatch(token) is None:
        return None
    return vendor, token, region, board_url


def _ascii_fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text or "")
    return re.sub(r"[^0-9a-z]", "", "".join(c for c in decomposed if not unicodedata.combining(c)).casefold())


def _fits(token: str, site: str, company_name: str = "") -> bool:
    """Does the board token name this company — its site's first label or a distinctive word of its name? A label of
    three letters names a board only by the whole token ("ica"), never inside a longer one ("medical-…"); a label
    that is a generic second level ("com") is nobody's name."""
    t = _ascii_fold(token)
    if len(t) < 3:
        return False
    label = _ascii_fold(site.split(".")[0]) if site else ""
    if label in _GENERIC_SECOND:
        label = ""
    if (len(label) >= 4 and (label in t or (len(t) >= 4 and t in label))) or (len(label) == 3 and t == label):
        return True
    return any(len(w) >= 4 and w in t for w in (_ascii_fold(x) for x in distinctive_words(company_name or "")))


_LOCALE = re.compile(r"[a-z]{2}(?:-[a-z]{2})?")
_HOME_FILE = re.compile(r"(?:index|home|default|start)(?:\.\w{2,5})?")


def _trusted_page(url: str) -> bool:
    """A page a company's own board is linked from: its home page (or a language's), or a careers page — never a
    customers, news or case-study page, where the link is about somebody else."""
    try:
        segments = [s for s in urlsplit(url).path.lower().split("/") if s]
    except ValueError:
        return False
    if segments and _LOCALE.fullmatch(segments[0]):
        segments = segments[1:]
    if segments and _HOME_FILE.fullmatch(segments[0]):
        segments = segments[1:]
    return not segments or any(segment_matches(seg, w) for seg in segments for w in PAGE_KINDS["careers"])


_CAREERS_LABELS = frozenset({"career", "careers", "jobs", "jobb", "job", "karriar", "karriere"})


def _careers_address(url: str) -> bool:
    """A careers host ("career.acme.example") or a careers path ("/karriar")."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    segments = [s for s in parts.path.lower().split("/") if s]
    return ((parts.hostname or "").split(".")[0] in _CAREERS_LABELS
            or any(segment_matches(seg, w) for seg in segments for w in PAGE_KINDS["careers"]))


@dataclass
class _Sighting:
    board: Board
    rank: int
    order: int
    pages: set[str] = field(default_factory=set)
    trusted: bool = False


def detect_boards(pages: Iterable[FetchResult], company_domain: str, caps: AtsCaps = DEFAULT_CAPS, *,
                  deadline: float | None = None) -> list[Board]:
    """Every job board the company's OWN pages link, embed or redirect to, once each (the strongest sighting kept),
    best first: a token that names the company, then an embed over a link, then the most pages. No request is made.
    CPU work: :func:`study` runs it on this module's worker threads, and passes a ``time.monotonic`` ``deadline`` the
    worker keeps between two pages (a thread cannot be cancelled): the boards found by then are the answer."""
    site = _site_key(company_domain)
    if "." not in site:
        return []
    found: dict[tuple[str, str, str], _Sighting] = {}
    own_hosts: dict[str, None] = {}         # the hosts of their own pages (without "www."), in the order met
    scanned = 0
    for page in pages:
        if scanned >= caps.max_pages_scanned or (deadline is not None and time.monotonic() > deadline):
            break
        if not getattr(page, "ok", False):
            continue
        page_url = page.final_url or page.url
        try:
            parts = urlsplit(page_url)
        except ValueError:
            continue
        if parts.scheme not in ("http", "https"):
            continue
        if _on_site(parts.hostname or "", site):
            if _person_url(page_url):
                continue
            found_on, candidates, own = page_url, _candidates(page, page_url, caps), parts.hostname
        elif _sent_from_own_site(page, site):
            # their own careers address led to the vendor's board: only that address is read, never the vendor's page
            found_on, candidates, own = page.url, [(page_url, "redirect")], urlsplit(page.url).hostname
        else:
            continue
        scanned += 1
        own_host = _ascii_host(own).removeprefix("www.")
        if own_host and len(own_hosts) < MAX_OWN_HOSTS:
            own_hosts.setdefault(own_host)
        for url, how in candidates:
            hit = _board_at(url, how)
            if hit is None:
                continue
            vendor, token, region, board_url = hit
            key = (vendor, token.casefold(), region)
            rank = 0 if how in _EMBED_HOW else 1
            trusted = how in _EMBED_HOW or how == "redirect" or _trusted_page(found_on)
            seen = found.get(key)
            if seen is None:
                if len(found) >= caps.max_boards_detected:
                    continue
                board = Board(vendor=vendor, token=token, board_url=board_url or f"{parts.scheme}://{_ascii_host(own)}/",
                              site_domain=site, found_on=found_on, how=how, region=region)
                seen = found[key] = _Sighting(board=board, rank=rank, order=len(found))
            elif rank < seen.rank:
                seen.board, seen.rank = replace(seen.board, how=how, found_on=found_on), rank
            elif not token and _careers_address(found_on) and not _careers_address(seen.board.found_on):
                # the home page may carry a widget: the careers site is the host whose own feed lists the jobs
                seen.board = replace(seen.board, board_url=f"{parts.scheme}://{_ascii_host(own)}/", found_on=found_on)
            seen.pages.add(found_on)
            seen.trusted = seen.trusted or trusted
    tokened = {vendor for (vendor, token, _r) in found if token}
    kept = [s for (vendor, token, _r), s in found.items() if token or vendor not in tokened]
    kept.sort(key=lambda s: (not _fits(s.board.token, site), s.rank, -len(s.pages), s.order))
    hosts = tuple(own_hosts)
    return [replace(s.board, own_hosts=hosts, trusted=s.trusted) for s in kept]


def choose_board(boards: list[Board], company_domain: str, company_name: str = "") -> Board | None:
    """The one board to read (:data:`MAX_BOARDS_PER_COMPANY`): the first whose token names the company; else the only
    board seen on their home or careers page (or embedded, or redirected to) — one seen only on a customers or news
    page is about somebody else; else none: several boards, none of them theirs by name, is a list of other
    employers."""
    if not boards:
        return None
    site = _site_key(company_domain)
    fitting = [b for b in boards if _fits(b.token, site, company_name)]
    if fitting:
        return fitting[0]
    trusted = [b for b in boards if b.trusted]
    return trusted[0] if len(trusted) == 1 else None


# ── the screen: text and URLs that may leave ────────────────────────────────


@lru_cache(maxsize=1)
def _vocabulary() -> frozenset[str]:
    """Phiuto's job-board words (``data/ats_vocabulary.json``) as ``namesafe`` allow-set tokens, less any given
    name, plus the one word a listed place phrase is read as. :func:`screen_text` lets them vouch for rule (b)
    only."""
    data = json.loads((Path(__file__).parent / "data" / "ats_vocabulary.json").read_text(encoding="utf-8"))
    groups = [value for key, value in data.items() if key not in ("version", "about") and isinstance(value, str)]
    return namesafe.vouchable(*groups) | namesafe.allow_set(_PLACE_WORD)


_PLACE_WORD = "Placename"


@lru_cache(maxsize=1)
def _place_phrases() -> re.Pattern[str]:
    """The listed places whose second word is a given name ("San Francisco"), as whole words."""
    data = json.loads((Path(__file__).parent / "data" / "ats_vocabulary.json").read_text(encoding="utf-8"))
    phrases = sorted((p for p in data.get("place_phrases", []) if isinstance(p, str) and p.strip()), key=len,
                     reverse=True)
    body = "|".join(r"\s+".join(re.escape(w) for w in p.split()) for p in phrases) or r"(?!x)x"
    return re.compile(rf"(?<![^\W\d_])(?:{body})(?![^\W\d_])", re.I)


_ZW_SPACE = re.compile("[​⁠﻿]")      # stands where a space was meant (as namesafe reads it)
# Letters and symbols that render as a blank cell and are not white space to Unicode: the Braille blank, the Hangul
# fillers (NFKC folds U+3164 and U+FFA0 into U+1160), the ideographic half fill space and the Egyptian hieroglyph blank
# quadrats. "Anna" + one of them + "Svensson" reads as two words to a reader and as one to the name filter, which
# deletes the filler: they stand for a space (reviews ATS-PR-1, ATS-V-1). Marks that draw nothing are the twin's
# business (:func:`_without_marks`), not this list's.
_BLANK_LETTERS = frozenset("\u2800\u115f\u1160\u3164\uffa0\u303f\U00013441\U00013442")
_TAG = re.compile(r"<(?![/\s]*(?:at|ät|dot)\s*>)[^<>]{0,300}>")     # "<at>" is no tag: it is how an address is written out
_SPACES = re.compile(r"\s+")


def _folded(raw: str, size: int) -> str:
    """NFKC of ``raw``, cut to ``size``, folding no more than that: one character can fold into eighteen (U+FDFA),
    so a long field is folded a few characters at a time — never splitting a letter from its marks —
    until ``size`` characters are out."""
    if unicodedata.is_normalized("NFKC", raw):
        return raw[:size]
    out: list[str] = []
    done = start = 0
    while start < len(raw) and done < size:
        end = min(len(raw), start + 32)
        while end < len(raw) and _is_mark(raw[end]):
            end += 1
        piece = unicodedata.normalize("NFKC", raw[start:end])
        out.append(piece)
        done += len(piece)
        start = end
    return "".join(out)[:size]


def _tidy(value: Any, limit: int = MAX_TEXT_CHARS) -> str:
    """Plain display text: compatibility forms folded, tags out, control / format / bidi characters out. Cut to
    twice what is shown, before and after folding: the screen then reads everything a reader will see, and the
    words either side of the cut."""
    if not isinstance(value, str) or not value:
        return ""
    text = _folded(_ZW_SPACE.sub(" ", value[: limit * 4]), limit * 2)
    text = _TAG.sub(" ", text)
    text = "".join(" " if unicodedata.category(c) == "Zs" or c in "\t\n\r\f\v" or c in _BLANK_LETTERS else c
                   for c in text if c in "\t\n\r\f\v" or unicodedata.category(c)[0] != "C")
    return _SPACES.sub(" ", text).strip()


def _clip(text: str, limit: int = MAX_TEXT_CHARS) -> str:
    """Cut to ``limit``, marked with an ASCII ellipsis: NFKC folds "…" into three dots, so a cut marked with the single
    character would change again — and lose two more letters — when :func:`screen_text` reads it a second time."""
    return text if len(text) <= limit else text[: limit - 3].rstrip() + "..."


# Contact details: an e-mail address, an "@handle", "anna [at] …", "anna dot svensson at …", "anna.svensson at
# fiktivia.se", a messenger handle, a link, a profile or messenger host, a phone number. "at" beside a domain reads as
# an address ("Engineer at spotify.com" is withheld too: the safe side).
_AT = re.compile(
    r"@[^\W_]|[\[({<]\s*(?:at|ät|snabel-?a)\s*[\])}>]"
    r"|(?<![^\W_])dot(?![^\W_]).{0,80}(?<![^\W_])at(?![^\W_])"
    r"|(?<![^\W_])at(?![^\W_]).{0,80}(?<![^\W_])dot(?![^\W_])"
    r"|(?<![^\W_])(?:at|ät|snabel-?a)(?![^\W_])\s*[\[\](){}<>]?\s*[a-z0-9][a-z0-9-]*(?:\.[a-z0-9-]+)*\.[a-z]{2,}(?![a-z0-9])",
    re.I)
_CONTACT_HOSTS = frozenset({"t.me", "wa.me", "bit.ly", "linktr.ee", "calendly.com", "github.com", "gitlab.com",
                            "discord.gg", "youtu.be", "xing.com", "bsky.app", "signal.me", "signal.group",
                            "mastodon.social", "skype.com"})
# A messenger or a network named as a label ("Skype: anna.svensson", "Discord: anna#1234"), or a Discord tag. The bare
# word is a product or a skill in a title ("Slack Administrator", "Signal Processing Engineer").
_HANDLE = re.compile(
    r"(?<![^\W_])(?:skype|signal|telegram|discord|slack|xing|bsky|bluesky|mastodon|whatsapp|wechat|kakao|snapchat|"
    r"threema)\s*(?:[:=@#]|(?:id|handle|user(?:name)?|nick(?:name)?)(?![^\W_]))"
    r"|(?<![^\W_])[^\W\d_][\w.]{1,31}#\d{4}(?!\d)", re.I)
_LINK = re.compile(r"[a-z][a-z0-9+.\-]{1,15}://|(?<![^\W_])www\.|(?<![^\W_])(?:"
                   + "|".join(re.escape(h) for h in sorted(DENY_HOSTS | _CONTACT_HOSTS)) + r")(?![^\W_])", re.I)
_PHONE = re.compile(r"\+?\(?\d[\d \t.()\-‐‑‒–—/]{4,}\d")
_DIGITS = re.compile(r"\d+")


def _a_date(groups: list[str]) -> bool:
    """"2026-2027", "2026/27", "2026-10-01": a year with at most day and month numbers beside it."""
    return any(len(g) == 4 and g[:2] in ("19", "20") for g in groups) and all(
        (len(g) == 4 and g[:2] in ("19", "20")) or len(g) <= 2 for g in groups)


def _phone(text: str) -> bool:
    """Seven digits or more written as one number (spaces, dots, dashes, brackets between them), not a date."""
    for m in _PHONE.finditer(text):
        groups = _DIGITS.findall(m.group(0))
        if sum(len(g) for g in groups) >= 7 and not _a_date(groups):
            return True
    return False


# Letters that only look Latin: IPA, phonetic small capitals, Latin Extended-C/D/E, Cherokee, Lisu.
_ODD_LETTERS = re.compile("[\u0250-\u02af\u1d00-\u1dbf\u13a0-\u13ff\u2c60-\u2c7f\ua4d0-\ua4ff\ua720-\ua7ff"
                          "\uab30-\uabbf]")
_LETTER_RUN = re.compile(r"[^\W\d_]+")
_EAST_ASIAN = frozenset({"CJK", "HIRAGANA", "KATAKANA", "KATAKANA-HIRAGANA", "HANGUL", "IDEOGRAPHIC", "BOPOMOFO"})


@lru_cache(maxsize=8192)
def _script(char: str) -> str:
    return unicodedata.name(char, "?").split(" ", 1)[0]


def _plain_latin(char: str) -> bool:
    """A Latin letter of a European or Vietnamese alphabet: ASCII, Latin-1 and Extended-A, the Vietnamese block, and
    every letter that is a plain letter with a mark (Ș, Ơ, Ǎ: they decompose). What is left — Ɛ, Ǝ, Ɔ, Ǥ, Ƶ and the
    rest of Extended-B without a plain form — is what a reader takes for E, e, O, G, Z, and namesafe's confusable
    table does not fold it."""
    code = ord(char)
    return code < 0x180 or 0x1E00 <= code <= 0x1EFF or bool(unicodedata.decomposition(char))


def _disguised(text: str) -> bool:
    """A word that mixes Latin letters with another script's ("Аnna" with a Cyrillic A), a Latin letter no European
    alphabet has, or a letter that only looks Latin anywhere. Japanese, Chinese and Korean beside Latin
    ("Webエンジニア") are ordinary."""
    if _ODD_LETTERS.search(text):
        return True
    for word in _LETTER_RUN.findall(text):
        if word.isascii():
            continue
        scripts = {_script(c) for c in word}
        if "LATIN" in scripts and (scripts - {"LATIN"} - _EAST_ASIAN
                                   or any(not _plain_latin(c) for c in word if _script(c) == "LATIN")):
            return True
    return False


# A phrase that introduces a person: "contact: K. Lindqvist", "reports to Åsa Berg", "hiring manager Иван Петров". A
# title, a department or a location has no reason to hold one, and what follows may be a name namesafe cannot read
# (an initial and a surname, a given name it does not list, a name in another script). STRONG cues withhold on any
# capitalised word among the next four; the weak ones, which are also ordinary words ("Contact Center Agent",
# "Referral Marketing Manager"), only when a colon, a dash or a bracket follows them, or an initial and a surname, or
# another script, stands right after.
_CUE_STRONG = re.compile(
    r"(?<![^\W_])(?:hiring\s+manager|hiring\s+contact|recruiting\s+manager|reports?\s+to|reporting\s+to|"
    r"rapporterar\s+till|c/o|attn|kontaktperson(?:er)?|contact\s+person(?:s)?|ansvarig\s+rekryter(?:are|ing)|"
    r"rekryterande\s+chef|referred\s+by)(?![^\W_])", re.I)
_CUE_WEAK = re.compile(r"(?<![^\W_])(?:contacts?|kontakt|kontakta|referrals?)(?![^\W_])", re.I)
_CUE_MARK = re.compile(r"\s*[:\-–—(=]")
_CUE_WORD = re.compile(r"[^\W\d_]+\.?")
_CUE_WINDOW = 4                     # words read on either side of a cue


def _looks_like_a_person(words: list[str], *, capitalised: bool, at_once: bool = False) -> bool:
    """Do these words (letters, a final dot kept) read as a person? Any letter of another script; an initial and a
    word ("K. Lindqvist"); with ``capitalised``, any capitalised word. ``at_once`` reads the first word only."""
    for i, token in enumerate(words[: 1 if at_once and not capitalised else _CUE_WINDOW]):
        word = token.rstrip(".")
        if any(_script(c) != "LATIN" for c in word):
            return True
        if len(word) == 1 and token.endswith(".") and word.isupper() and i + 1 < len(words) and words[i + 1][:1].isupper():
            return True
        if capitalised and word[:1].isupper():
            return True
    return False


def _cued_person(text: str) -> bool:
    """A person cue with a person-shaped word after it — or, beside a strong cue or a mark, in another script or as an
    initial and a surname just before it ("李明 (hiring manager)")."""
    for cue, strong in [(m, True) for m in _CUE_STRONG.finditer(text)] + [(m, False) for m in _CUE_WEAK.finditer(text)]:
        marked = _CUE_MARK.match(text, cue.end()) is not None
        tail = _CUE_WORD.findall(text[cue.end(): cue.end() + 80])
        if _looks_like_a_person(tail, capitalised=strong or marked, at_once=not marked):
            return True
        if strong or marked:
            head = _CUE_WORD.findall(text[max(0, cue.start() - 80): cue.start()])[-_CUE_WINDOW:]
            if _looks_like_a_person(head, capitalised=False):
                return True
    return False


def _is_mark(char: str) -> bool:
    """A mark of any category (Mn, Mc, Me) — not only one with a combining class: variation selectors, enclosing marks
    (U+20DD), Mongolian free variation selectors, the grapheme joiner, Khmer inherent vowels, Indic and Thaana signs
    all have class 0, and a renderer draws them as nothing or beside the letter before them (review ATS-V-1)."""
    return unicodedata.category(char)[0] == "M"


def _without_marks(text: str) -> str:
    """The text as a reader who ignores marks sees it: decomposed, every mark dropped ("Anna͓ Svensson", or one with an
    emoji variation selector after "Anna", is "Anna Svensson"; "А́nna" with a Cyrillic A is a word of two scripts).
    Only for reading: what leaves is the text as it stands, so the accents of "Göteborg" and the vowel signs of a
    Devanagari title are never dropped from it."""
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not _is_mark(c))


def _trips(text: str, allow: frozenset[str], strict: frozenset[str], known: frozenset[str] | set[str]) -> bool:
    """Does ``text`` hold a contact detail, a disguised letter, wording addressed to a model, a person cue with a
    name, or a name? See :func:`_screened`."""
    if (_AT.search(text) or _LINK.search(text) or _HANDLE.search(text) or _phone(text) or _disguised(text)
            or instructs(text) or _cued_person(text)):
        return True
    read = _place_phrases().sub(_PLACE_WORD, text)
    return bool(namesafe.names_known(read, known, allow)
                or (namesafe.has_name(read, strict) and namesafe.has_name(read, allow)))


def _screened(text: str, allow: frozenset[str], strict: frozenset[str], known: frozenset[str] | set[str]) -> str:
    """``text`` clipped, or "" when it holds a contact detail, a disguised letter, wording addressed to a model
    (``untrusted.instructs``: a job board is written by whoever owns it), a person cue with a name, or a name. Every
    test is run on the text as it stands AND on a twin without marks (:func:`_without_marks`, every character of
    category M): ``namesafe`` joins the two words of a name across white space only, so one mark or blank letter where
    a space was expected ("Anna͓ Svensson", or a variation selector or an enclosing mark, which have no combining
    class) splits the name for the filter and not for a reader (reviews ATS-PR-1, ATS-V-1). Three reads for a name:

    * rule (c), a name the run knows, is read with the caller's allow-set alone — the vocabulary never vouches for
      it;
    * ``strict`` is the caller's allow-set less its given names, plus the vocabulary. It reads a given name beside
      a surname (rule (a)) whenever there is one, whatever the vocabulary holds, so a vocabulary word never
      completes a name — not even beside a given name the caller vouches for ("Victoria Welder" at "Victoria
      Fastigheter");
    * a name is withheld only when ``strict`` AND the caller's own allow-set both read one. So the vocabulary can
      quiet rule (b) alone — a role word beside two capitalised title words ("Partner Manager, Strategic
      Alliances") — and the caller can vouch for BOTH words of a name (a competitor "Victoria Lind")."""
    if not text:
        return ""
    if _trips(text, allow, strict, known):
        return ""
    twin = _without_marks(text)
    if twin != text and _trips(twin, allow, strict, known):
        return ""
    return _clip(text)


@lru_cache(maxsize=256)
def _strict(allow: frozenset[str]) -> frozenset[str]:
    """The caller's allow-set less its given names, plus the vocabulary. Cached: the second net asks once a string."""
    return namesafe.vouchable(*allow) | _vocabulary()


# A degree or a credential written with dots: "Ph.D. Researcher", "R.N. Nurse", "J.D. Attorney". The shared screen reads
# "D. Researcher" as an initial and a surname, so the dots come out before it reads them. The first group cannot be a
# person's initials, whatever follows; the second can ("J.D. Karlsson" is a person), so its dots come out only before a
# word of the job-board vocabulary, which is never a surname.
_DEGREE_ALWAYS = re.compile(r"(?<![^\W\d_])(?:ph\.\s?d|d\.\s?phil|ll\.\s?[mb])(?![^\W\d_])\.?", re.I)
_DEGREE_BEFORE_A_ROLE = re.compile(
    r"(?<![^\W\d_])(?:m\.d|m\.a|m\.sc|b\.sc|b\.a|m\.b\.a|j\.d|r\.n|c\.p\.a|p\.e)\.(?=\s+([^\W\d_]+))", re.I)


def _undotted(text: str) -> str:
    """``text`` with the dots of a listed degree or credential taken out ("Ph.D." is "PhD"); every other text as it is."""
    if "." not in text:
        return text
    text = _DEGREE_ALWAYS.sub(lambda m: m.group(0).replace(".", "").replace(" ", ""), text)
    vocabulary = _vocabulary()
    return _DEGREE_BEFORE_A_ROLE.sub(
        lambda m: m.group(0).replace(".", "") if namesafe.fold(m.group(1)) in vocabulary else m.group(0), text)


@lru_cache(maxsize=256)
def _vouching(allow: frozenset[str]) -> frozenset[str]:
    """What the shared screen is told to vouch for: the caller's allow-set and this module's job-board vocabulary. The
    module's own rules ran first and are stricter about a vouched given name (:func:`_screened`); the twins below are the
    same text written another way, so the vocabulary may quiet rule (b) for them as it does for the text itself."""
    return allow | _vocabulary()


def _shared_screen(raw: str, kept: str, allow: frozenset[str], known: set[str] | frozenset[str]) -> str:
    """``kept`` (what this module would let leave), or "" when the SHARED second screen (``extras_types.screen_text``,
    final review 2026-09-30, C1 and C2) reads a name or a contact detail in it, under any twin. The module's own screen
    runs first and stays as strict as it was; this one is IN ADDITION, and reads two texts:

    * ``raw`` as the board sent it (cut to what :func:`_tidy` reads). :func:`_tidy` turns a zero-width space into a space
      and deletes every other format character, so "And<ZWSP>ers Karl<ZWSP>sson" reaches :func:`_screened` as the
      harmless "And ers Karl sson"; the shared screen must see the hidden characters to delete them and read the name,
      the hyphen, underscore, camel-case boundary, spaced-out letters, spelled-out or escaped address, profile without
      its host, and phone number in digit words that the module's own tests do not;
    * ``kept``, what is about to leave — so a text is judged as the next net will read it, and the module's second net
      (:func:`screen_text` over its own output) is a fixed point.

    The text that leaves is ``kept``, not the shared screen's cleaned copy: this module keeps a variation selector
    inside an emoji ("❤️"), which the copy would drop, and every reading of the hidden characters is judged anyway."""
    if not kept:
        return ""
    vouch = _vouching(allow)
    places = _place_phrases()
    head = raw[: MAX_TEXT_CHARS * 4]
    for text in (head,) if head == kept else (head, kept):     # an ordinary text is one string: read it once
        if not _shared.screen_text(_undotted(places.sub(_PLACE_WORD, text)), vouch, known):
            return ""
    return kept


def screen_text(text: str, allow: frozenset[str] = frozenset(), known: set[str] | frozenset[str] = frozenset()) -> str:
    """One third-party string (a title, a department, a location) as this module lets it leave: whole, or "" (see
    :func:`_screened` and :func:`_shared_screen`). For the engine's second nets over this module's own fields
    (``lead.hiring``); the lead-wide screens keep their own allow-set — this module's vocabulary never joins it."""
    tidy = _tidy(text)
    if not tidy:
        return ""
    allow = frozenset(allow)
    return _shared_screen(text, _screened(tidy, allow, _strict(allow), known), allow, known)


class _Screen:
    """One board's screen, memoised: a board repeats its departments and locations on every posting."""

    def __init__(self, allow: frozenset[str], known: frozenset[str]) -> None:
        self.allow, self.known = allow, known
        self.strict = _strict(allow)
        self._seen: dict[str, str] = {}

    def __call__(self, value: Any) -> str:
        if not isinstance(value, str) or not value:
            return ""
        got = self._seen.get(value)
        if got is None:
            got = self._seen[value] = _shared_screen(
                value, _screened(_tidy(value), self.allow, self.strict, self.known), self.allow, self.known)
        return got


_BOARD_SCHEMES = ("https", "http")


def _labels_ok(host: str, allow: frozenset[str], known: set[str] | frozenset[str]) -> bool:
    """The labels of ``host`` left of its registrable domain name no one: ``namesafe.safe_url`` reads a URL's path,
    query and fragment, never its host, and a host label is free text — the tenant of a per-tenant vendor
    (``anna-svensson.recruitee.com``), a subdomain of the company's own site (``erik-berg.fiktivia.example``). They are
    read as the segments of a path would be. A host that is nothing but a public suffix is nobody's."""
    reg = _registrable(host)
    if not reg:
        return False
    labels = host[: -len(reg) - 1].split(".") if host.endswith("." + reg) else []
    if not labels:
        return True
    probe = "https://tenant.example/" + "/".join(labels)
    return namesafe.safe_url(probe, frozenset(known) - allow, allow) == probe


# Invisible marks: variation selectors, the grapheme joiner, the Khmer inherent vowels and the Mongolian free variation
# selectors. They are marks (category M), not format characters, so the category test below does not see them.
_INVISIBLE_MARKS = re.compile("[\u034f\u17b4\u17b5\u180b-\u180d\ufe00-\ufe0f\U000e0100-\U000e01ef]")


def _plain_url(url: str) -> bool:
    """No white space, control, format, separator or invisible character in ``url``, however it is written: as it
    stands, percent-escaped ("%20", "%09", "%0a", "%C2%A0", "%E2%80%8B"), an HTML entity ("&#32;") or escaped twice
    ("%2520"). ``urlsplit`` keeps an escape as text, so ``.../jobs/5001%20Kestrel%20Marchetti`` looked like one path
    segment to every test of a URL and read as a person's name once a browser or a person decoded it (final review
    2026-09-30: a URL ending in an escaped name and an escaped instruction). A URL still changing after three layers of
    escaping is not a plain address either."""
    cur = url
    for _ in range(3):
        if _INVISIBLE_MARKS.search(cur) or any(
                c.isspace() or c in _BLANK_LETTERS or unicodedata.category(c)[0] in "CZ" for c in cur):
            return False
        decoded = unquote(unescape(cur))
        if decoded == cur:
            return True
        cur = decoded
    return False


def _url_words(parts: Any, host: str) -> str:
    """What a reader of a URL reads as words: the host labels left of its registrable domain and the decoded path and
    query, separated by spaces — the text the shared screen judges for a name (a slug written "AndersKarlsson" or
    "Anders_Karlsson", which ``namesafe.safe_url`` reads only when it is lower-case words apart)."""
    reg = _registrable(host)
    labels = host[: -len(reg) - 1].replace(".", " ") if reg and host.endswith("." + reg) else ""
    return re.sub(r"[/?&=#;:+]+", " ", f"{labels} {unquote(unescape(parts.path))} {unquote(unescape(parts.query))}").strip()


def _url_ok(url: Any, allow: frozenset[str], known: set[str] | frozenset[str],
            schemes: tuple[str, ...] = ("https",)) -> bool:
    """A URL this module may hand out: of a listed scheme, no credentials, no odd port, no backslash (a browser reads it
    as "/", so the host it navigates to is not the host ``urlsplit`` reports), no white space, control or invisible
    character (raw or escaped: :func:`_plain_url`), a plain ASCII DNS host, not a person page, no "@" in its path, and
    no name in it (``namesafe.safe_url``: a given-surname slug, or a word of a name the run knows that the caller does
    not vouch for; and the shared screen's twins of its words: :func:`_url_words`) — in its path, or in the host labels
    left of its registrable domain. Then ``extras_types.slug_names_someone``: the path and query values read as slugs
    (``karlsson.anders``, ``karlsson-anders-1234`` beside a Lever uuid or a Greenhouse id), surname-first too."""
    if not isinstance(url, str) or not url or len(url) > MAX_URL_CHARS or "\\" in url:
        return False
    if not _plain_url(url):
        return False
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return False
    if parts.scheme not in schemes or parts.username or parts.password or port not in (None, 80, 443):
        return False
    host = parts.hostname or ""
    if not host or _ascii_host(host) != host or _person_url(url) or "@" in unquote(parts.path):
        return False
    return (namesafe.safe_url(url, frozenset(known) - allow, allow) == url and _labels_ok(host, allow, known)
            and not _shared.name_shaped(_url_words(parts, host), _vouching(allow), known)
            and not _shared.slug_names_someone(url, _vouching(allow), known))


def screen_url(url: str, allow: frozenset[str] = frozenset(), known: set[str] | frozenset[str] = frozenset()) -> str:
    """``url`` as this module lets it leave, or "" — never a stripped vendor root, which would be no board at all."""
    return url if _url_ok(url, frozenset(allow), known, _BOARD_SCHEMES) else ""


def _tenant_host(board: Board) -> str:
    """The host a tenant vendor's postings live on, or "": the board's own (``acme.teamtailor.com``)."""
    if board.vendor not in _XML_VENDORS or not board.fetchable:
        return ""
    return _ascii_host(urlsplit(api_url(board)).hostname)


def _job_url(raw: Any, board: Board, allow: frozenset[str], known: set[str] | frozenset[str]) -> str:
    """The posting's public page, rebuilt from its host and path (plus a job id), when it is https, on the vendor's
    board host or on a host of the company's own pages the run held, not a person page, and names no one; else ""."""
    if not isinstance(raw, str) or not raw or len(raw) > MAX_URL_CHARS or "\\" in raw:
        return ""
    if any(c.isspace() or unicodedata.category(c)[0] == "C" for c in raw):
        return ""
    try:
        parts = urlsplit(raw)
        port = parts.port
    except ValueError:
        return ""
    if parts.scheme != "https" or parts.username or parts.password or port not in (None, 443):
        return ""
    host = _ascii_host(parts.hostname)
    if not host or not (host in _JOB_HOSTS.get(board.vendor, ()) or host == _tenant_host(board)
                        or host.removeprefix("www.") in board.own_hosts):
        return ""
    ids = [(k, v) for k, v in parse_qsl(parts.query) if k in _JOB_ID_PARAMS and _TOKEN.fullmatch(v)]
    url = f"https://{host}{parts.path or '/'}" + (f"?{urlencode(ids[:1])}" if ids else "")
    return url if _url_ok(url, allow, known) else ""


# ── reading: the allow-list ─────────────────────────────────────────────────


@dataclass(frozen=True)
class Posting:
    title: str                      # "" when missing, or withheld by the screen
    department: str
    team: str
    locations: tuple[str, ...]
    date: str                       # YYYY-MM-DD, the posting's created / first-published day; "" when unknown
    url: str                        # the posting's public page, or the board's when that one is unusable


@dataclass(frozen=True)
class DepartmentCount:
    department: str                 # "" = postings the board files under no department (or a withheld name)
    n: int
    newest: str


@dataclass
class BoardRead:
    board: Board
    # ok | not_theirs | withheld | detect_only | capped | busy | cooling | http_error | timeout | too_large | error
    outcome: str = "detect_only"
    postings: list[Posting] = field(default_factory=list)    # screened and kept (the newest first, up to the cap)
    truncated: bool = False         # the board may list more than was counted
    fetched_at: str = ""
    api_url: str = ""
    owner_matches: bool | None = None   # the board states a company name: does it name this company?
    titles_withheld: int = 0
    sources: list[SourceRow] = field(default_factory=list)
    n_listed: int = 0               # every posting counted (may exceed len(postings))
    departments: list[DepartmentCount] = field(default_factory=list)    # over every posting counted
    screened_all: bool = True       # every counted posting was screened and kept
    named: bool = True              # the board's token names this company (by its site or its name): not only a link


@dataclass
class _Raw:
    key: tuple[str, str] | None
    title: Any
    department: Any
    team: Any
    locations: list[Any]
    date: str
    url: Any


def _iso_date(value: Any) -> str:
    """``YYYY-MM-DD`` from ISO 8601 (the posting's own calendar day), a bare date, or epoch milliseconds; "" for
    anything else, before 2000, or in the future (a parse error, not a signal)."""
    if isinstance(value, bool):
        return ""
    try:
        if isinstance(value, (int, float)):
            day = datetime.fromtimestamp(value / 1000, tz=timezone.utc).date()
        elif isinstance(value, str) and value.strip():
            text = value.strip()[:40]
            try:
                day = datetime.fromisoformat(text).date()
            except ValueError:
                day = date.fromisoformat(text[:10])
        else:
            return ""
    except (ValueError, OverflowError, OSError):
        return ""
    if day.year < 2000 or day > datetime.now(timezone.utc).date() + timedelta(days=2):
        return ""
    return day.isoformat()


def _key(ident: Any, url: Any) -> tuple[str, str] | None:
    if isinstance(ident, (int, str)) and not isinstance(ident, bool) and str(ident):
        return ("id", str(ident)[:100])
    if isinstance(url, str) and url:
        return ("url", url[:MAX_URL_CHARS])
    return None


def _place(*parts: Any) -> str:
    return ", ".join(p.strip() for p in parts if isinstance(p, str) and p.strip())


def _items(value: Any) -> list[Any]:
    if not isinstance(value, list):
        raise TypeError("expected a list")
    return value


# One parser per vendor: a generator over the allow-listed fields of each posting, so reading stops at the cap
# instead of walking a 30 000-job board. ``names`` collects the company name the board itself states. Every step of
# every loop yields something — a :class:`_Raw`, ``None`` for an element that is not a posting, ``_TICK`` for a
# department — so the caller counts steps and looks at the clock however much of the body is junk.


class _Tick:
    """A step that is neither a posting nor junk (a department the parser is about to walk)."""


_TICK = _Tick()


def _greenhouse(data: Any, names: Counter[str]) -> Iterator[_Raw | _Tick | None]:
    for dept in _items(data["departments"]):
        if not isinstance(dept, dict) or not isinstance(dept.get("jobs"), list):
            yield None
            continue
        yield _TICK
        name = dept.get("name")
        unfiled = (dept.get("id") == 0 and not isinstance(dept.get("id"), bool)) or (
            isinstance(name, str) and name.strip().casefold() == "no department")
        for job in dept["jobs"]:
            if not isinstance(job, dict):
                yield None
                continue
            company = job.get("company_name")
            if isinstance(company, str) and company.strip():
                names[company.strip()[:200]] += 1
            location = job.get("location")
            # the day it was first published — never ``updated_at``, which any edit moves (review C2)
            yield _Raw(key=_key(job.get("id"), job.get("absolute_url")), title=job.get("title"),
                       department="" if unfiled else name, team="",
                       locations=[location.get("name")] if isinstance(location, dict) else [],
                       date=_iso_date(job.get("first_published")), url=job.get("absolute_url"))


def _lever(data: Any, names: Counter[str]) -> Iterator[_Raw | _Tick | None]:
    for posting in _items(data):
        if not isinstance(posting, dict):
            yield None
            continue
        cats = posting.get("categories") if isinstance(posting.get("categories"), dict) else {}
        every = cats.get("allLocations") if isinstance(cats.get("allLocations"), list) else []
        yield _Raw(key=_key(posting.get("id"), posting.get("hostedUrl")), title=posting.get("text"),
                   department=cats.get("department"), team=cats.get("team"),
                   locations=[cats.get("location"), *every], date=_iso_date(posting.get("createdAt")),
                   url=posting.get("hostedUrl"))


def _ashby(data: Any, names: Counter[str]) -> Iterator[_Raw | _Tick | None]:
    for job in _items(data["jobs"]):
        if not isinstance(job, dict):
            yield None
            continue
        if job.get("isListed") is False:
            yield _TICK
            continue
        more = job.get("secondaryLocations") if isinstance(job.get("secondaryLocations"), list) else []
        yield _Raw(key=_key(job.get("id"), job.get("jobUrl")), title=job.get("title"),
                   department=job.get("department"), team=job.get("team"),
                   locations=[job.get("location"), *(m.get("location") for m in more if isinstance(m, dict))],
                   date=_iso_date(job.get("publishedAt")), url=job.get("jobUrl"))


def _workable_places(job: dict[str, Any]) -> list[str]:
    """The locations the company shows: the visible entries of ``locations``; the top-level city and country only
    when there is no ``locations`` list at all — a location the company marked ``hidden`` stays hidden (live: the
    top-level city repeats it). Remote work is "Remote"."""
    entries = job.get("locations")
    if isinstance(entries, list) and entries:
        places = [_place(e.get("city"), e.get("country"))
                  for e in entries if isinstance(e, dict) and not e.get("hidden")]
    else:
        places = [_place(job.get("city"), job.get("country"))]
    places = [p for p in places if p]
    if job.get("telecommuting") is True:
        places.append("Remote")
    return places


def _workable(data: Any, names: Counter[str]) -> Iterator[_Raw | _Tick | None]:
    jobs = _items(data["jobs"])
    name = data.get("name")
    if isinstance(name, str) and name.strip():
        names[name.strip()[:200]] += 1
    for job in jobs:
        if not isinstance(job, dict):
            yield None
            continue
        yield _Raw(key=_key(job.get("shortcode"), job.get("url")), title=job.get("title"),
                   department=job.get("department"), team="", locations=_workable_places(job),
                   date=_iso_date(job.get("published_on")) or _iso_date(job.get("created_at")), url=job.get("url"))


# The two XML boards. Both are public feeds their vendors document for exactly this reading; the same ALLOW-LIST rule holds:
# a title, a department, the places, the day it was published and the posting's address — never ``description`` (Teamtailor
# escapes a posting's HTML into it, Personio puts it in ``jobDescriptions``), never a recruiter, a salary or a keyword.

_TT_NS = "https://teamtailor.com/locations"


def _name(el: etree._Element) -> str:
    """The tag without its namespace; "" for a comment, an entity or a processing instruction (whose tag is no string)."""
    tag = el.tag
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _text_of(parent: etree._Element, name: str, ns: str = "") -> str:
    """The text of ``parent``'s first child called ``name`` (in namespace ``ns``), clipped; "" when there is none."""
    child = parent.find(f"{{{ns}}}{name}" if ns else name)
    return " ".join((child.text or "").split())[:400] if child is not None and isinstance(child.text, str) else ""


def _rfc2822_day(value: str) -> str:
    """``YYYY-MM-DD`` from an RSS ``pubDate`` ("Fri, 24 Jul 2026 09:05:16 +0200"), through the same bounds as every other
    board's date (``_iso_date``); "" for anything else."""
    try:
        return _iso_date(parsedate_to_datetime(value).isoformat())
    except (TypeError, ValueError, IndexError, OverflowError):
        return ""


def _teamtailor(root: etree._Element, names: Counter[str]) -> Iterator[_Raw | _Tick | None]:
    if _name(root) != "rss":
        raise TypeError("expected an RSS feed")
    for channel in root:
        if _name(channel) != "channel":
            yield None
            continue
        yield _TICK
        for item in channel:
            if _name(item) != "item":
                continue                        # the channel's own title, link and description are not postings
            places = [_place(_text_of(loc, "city", _TT_NS), _text_of(loc, "country", _TT_NS)) or _text_of(loc, "name", _TT_NS)
                      for loc in item.iterfind(f"{{{_TT_NS}}}locations/{{{_TT_NS}}}location")]
            if _text_of(item, "remoteStatus") == "fully":
                places.append("Remote")
            yield _Raw(key=_key(_text_of(item, "guid"), _text_of(item, "link")), title=_text_of(item, "title"),
                       department=_text_of(item, "department", _TT_NS), team="", locations=[p for p in places if p],
                       date=_rfc2822_day(_text_of(item, "pubDate")), url=_text_of(item, "link"))


def _personio(root: etree._Element, names: Counter[str]) -> Iterator[_Raw | _Tick | None]:
    if _name(root) != "workzag-jobs":
        raise TypeError("expected a Personio job feed")
    for position in root:
        if _name(position) != "position":
            yield None
            continue
        offices = [_text_of(position, "office")] + [" ".join((o.text or "").split())[:400]
                                                    for o in position.iterfind("additionalOffices/office")]
        ident = _text_of(position, "id")
        yield _Raw(key=_key(ident, ""), title=_text_of(position, "name"), department=_text_of(position, "department"),
                   team="", locations=[o for o in offices if o], date=_iso_date(_text_of(position, "createdAt")),
                   # the feed carries no address: the posting's page is the board's ``/job/<id>``, completed in ``_digest``
                   url=f"/job/{ident}" if ident.isdigit() else "")


_PARSERS: dict[str, Callable[[Any, Counter[str]], Iterator[_Raw | _Tick | None]]] = {
    "greenhouse": _greenhouse, "lever": _lever, "ashby": _ashby, "workable": _workable,
    "teamtailor": _teamtailor, "personio": _personio}


class _TooDeep(ValueError):
    pass


class _Slow(ValueError):
    pass


_WALK_CHECK_EVERY = 2048        # nodes between two looks at the clock while the depth is measured
_HUGE_NUMBER = re.compile(rb"[0-9]{64}")     # no id, count or timestamp of a job board has 64 digits in a row


def _deeper_than(data: Any, limit: int, deadline: float | None = None) -> bool:
    stack: list[tuple[Any, int]] = [(data, 1)]
    walked = 0
    while stack:
        walked += 1
        if deadline is not None and walked % _WALK_CHECK_EVERY == 0 and time.monotonic() > deadline:
            raise _Slow()
        node, depth = stack.pop()
        children = node.values() if isinstance(node, dict) else node if isinstance(node, list) else None
        if children is None:
            continue
        if depth > limit:
            return True
        stack.extend((child, depth + 1) for child in children if isinstance(child, (dict, list)))
    return False


def _load_json(body: bytes, limit: int, deadline: float | None = None) -> Any:
    """The body as JSON, no deeper than ``limit``. Raises ``_TooDeep``, ``_Slow`` (the depth walk passed
    ``deadline``) or ``ValueError``."""
    if _HUGE_NUMBER.search(body):               # int() of thousands of digits holds the GIL for a second
        raise ValueError("a number of 64 digits or more")
    try:
        data = json.loads(body)
    except RecursionError as exc:                # deeper than the parser itself will go
        raise _TooDeep() from exc
    if _deeper_than(data, limit, deadline):
        raise _TooDeep()
    return data


_XML_PARSER = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False, recover=False,
                              dtd_validation=False, remove_comments=True, remove_pis=True, collect_ids=False)
_FIRST_ELEMENT = re.compile(rb"<[A-Za-z_]")
_DTD = re.compile(rb"<!\s*(?:DOCTYPE|ENTITY)", re.I)


def _xml_deeper_than(root: etree._Element, limit: int, deadline: float | None = None) -> bool:
    stack: list[tuple[etree._Element, int]] = [(root, 1)]
    walked = 0
    while stack:
        walked += 1
        if deadline is not None and walked % _WALK_CHECK_EVERY == 0 and time.monotonic() > deadline:
            raise _Slow()
        node, depth = stack.pop()
        if depth > limit:
            return True
        stack.extend((child, depth + 1) for child in node if isinstance(child.tag, str))
    return False


def _load_xml(body: bytes, limit: int, deadline: float | None = None) -> etree._Element:
    """The body as an XML tree, no deeper than ``limit``: a feed declares no DTD and no entity (a declaration before the first
    element is refused, as ``newsroom`` and ``documents`` refuse it; the parser itself resolves none and fetches nothing, and
    it does not recover from a malformed body). Raises
    ``_TooDeep``, ``_Slow`` or ``ValueError``."""
    start = _FIRST_ELEMENT.search(body)
    if start is not None and _DTD.search(body, 0, start.start()):
        raise ValueError("a DTD or an entity declaration")
    try:
        root = etree.fromstring(body, _XML_PARSER)
    except (etree.XMLSyntaxError, etree.ParserError, ValueError, RecursionError) as exc:
        raise ValueError("not well-formed XML") from exc
    if _xml_deeper_than(root, limit, deadline):
        raise _TooDeep()
    return root


def _failure(exc: ApiUnavailable) -> str:
    if exc.status:
        return "http_error"
    if isinstance(exc.__cause__, httpx.TimeoutException):
        return "timeout"
    return "too_large" if "larger than" in str(exc) else "error"


def _covered(words: list[str], within: list[str]) -> bool:
    """Every word of ``words`` begins, or is begun by, a word of ``within`` ("hallsta" in "hallstakoncernen")."""
    return all(any(w.startswith(v) or v.startswith(w) for v in within) for w in words)


def _owner_matches(listed: str, company_name: str, site: str) -> bool | None:
    """Does the company a board states agree with this company? Every distinctive word of the shorter name must be in
    the longer one — "Alfa Laval" is not "Alfa Romeo", "Global Payments Sweden" is "Global Payments Inc", "Acme Robotics"
    is not "Acme Bakery" (review ATS-X4: agreeing on the first word alone let namesakes through). None when either
    name is missing."""
    if not listed or not (company_name or "").strip():
        return None
    mine, theirs = distinctive_words(company_name), distinctive_words(listed)
    if mine and theirs:
        return _covered(mine, theirs) or _covered(theirs, mine) or bool(names_company("", site, listed))
    return bool(names_company(company_name, site, listed) or names_company(listed, "", company_name))


def _pace_key(host: str) -> str:
    """The key a host's pace and cool-down are kept under: a vendor's tenants share one (a customer's name is not a new
    upstream — every ``*.teamtailor.com`` is Teamtailor's servers), every other host is its own."""
    for suffix in _TENANT_SUFFIXES:
        if host.endswith(suffix):
            return "*" + suffix
    return host


def _cooling(host: str) -> bool:
    return _COOLING.get(_pace_key(host), 0.0) > time.monotonic()


async def _slot(host: str, caps: AtsCaps) -> bool:
    """This request's turn at ``host``: reserved now, in order, waited for — or False when it is further off than
    ``caps.queue_s`` (nothing reserved, nothing sent)."""
    now = time.monotonic()
    start = max(now, _NEXT_SLOT.get(host, 0.0))
    if start - now > caps.queue_s:
        return False
    _NEXT_SLOT[host] = start + max(0.0, caps.host_interval_s)
    if start > now:
        await asyncio.sleep(start - now)
    return True


class _Busy(Exception):
    """Both worker threads stayed busy for :attr:`AtsCaps.pool_wait_s`: the work was never started."""


async def _in_pool(work: Callable[[], Any], wait_s: float, run_s: float) -> Any:
    """Run ``work`` on this module's worker threads. The wait for a free worker is capped at ``wait_s`` and is NOT
    part of ``run_s``, the time the work itself may take — a worker busy with one company's slow body must not make
    the next company's read late before it has begun (review ROB-B). Raises :class:`_Busy` when no worker came free
    (the work is dropped from the queue), ``TimeoutError`` when it ran past ``run_s`` (a thread cannot be cancelled;
    the work checks its own deadline and stops on its own)."""
    loop = asyncio.get_running_loop()
    started = asyncio.Event()

    def job() -> Any:
        try:
            loop.call_soon_threadsafe(started.set)
        except RuntimeError:                    # the loop is gone: nobody is waiting for the answer
            pass
        return work()

    future = loop.run_in_executor(_POOL, job)
    try:
        await asyncio.wait_for(started.wait(), max(0.0, wait_s))
    except BaseException as exc:
        future.cancel()
        if isinstance(exc, TimeoutError):
            raise _Busy from None
        raise
    async with asyncio.timeout(run_s):
        return await future


_XML_DECLARATION = re.compile(rb"\A(?:\xef\xbb\xbf)?\s*<\?xml[^>]*\?>")
_PAGE_FAILURES = frozenset({"http_error", "timeout", "too_large"})       # a page's outcome that is a board's too


def own_feed_url(board: Board) -> str:
    """``/jobs.rss`` of a Teamtailor careers site on the company's own host (only the vendor's script named it, so
    there is no tenant), or "" for any other board."""
    if board.vendor != "teamtailor" or board.token or board.how != "script":
        return ""
    host = _ascii_host(urlsplit(board.board_url).hostname)
    return f"https://{host}/jobs.rss" if host and _on_site(host, board.site_domain) else ""


async def fetch_postings(api: ApiClient, board: Board, caps: AtsCaps = DEFAULT_CAPS, *, company_name: str = "",
                         allow: frozenset[str] = frozenset(), known: set[str] | frozenset[str] = frozenset(),
                         budget: RunBudget | None = None, gw: Any = None) -> BoardRead:
    """Read one board in ONE request, keeping the allow-listed fields only. Never raises for anything the source
    does: every failure is an outcome. A ``fetch`` row is recorded only for a request that left the process; a
    board not read (detect-only, withheld, budget spent, the host busy or cooling down) costs no request and no row.

    The client's own per-host spacing never counts against the transfer deadline: this module waits for its host
    slot first (:data:`HOST_INTERVAL_S` ≥ the client's ``min_interval_s``). A careers site on the company's own host
    (:func:`own_feed_url`) is read through ``gw`` instead, which paces and polices it as the website it is; without a
    gateway it stays detect-only."""
    vouched = frozenset(allow) | namesafe.allow_set(company_name)
    if not _url_ok(board.board_url, vouched, known, _BOARD_SCHEMES):    # read or not, its address is a fact that leaves
        log.info("ats board not read: %s %s", board.vendor, "withheld")
        return BoardRead(board=board, outcome="withheld")
    own = own_feed_url(board) if gw is not None else ""
    if not board.fetchable and not own:
        return BoardRead(board=board, outcome="detect_only")
    url = own or api_url(board, caps)
    host = urlsplit(url).hostname or ""
    shown = url if _url_ok(url, vouched, known) else f"https://{host}/"

    def skipped(outcome: str) -> BoardRead:
        log.info("ats board not read: %s %s", board.vendor, outcome)
        return BoardRead(board=board, outcome=outcome)

    if _cooling(host):
        return skipped("cooling")
    if budget is not None and budget.left <= 0:
        return skipped("capped")
    if not own and not await _slot(_pace_key(host), caps):
        return skipped("busy")
    if _cooling(host):                          # another read met a 429 while this one waited
        return skipped("cooling")
    if budget is not None and not budget.take():
        return skipped("capped")
    fetched_at = now_iso()

    def failed(outcome: str, *, status: int = 0, reason: str = "", size: int = 0) -> BoardRead:
        meta: dict[str, Any] = {"vendor": board.vendor, "status": status}
        if reason:
            meta["reason"] = reason
        if size:
            meta["bytes"] = size
        log.info("ats board not read: %s %s %s", board.vendor, outcome, reason or status)   # never the URL
        row = SourceRow(kind="fetch", lane=LANE, engine=ENGINE, url=shown, outcome=outcome, meta=meta)
        return BoardRead(board=board, outcome=outcome, fetched_at=fetched_at, api_url=shown, sources=[row])

    try:
        async with asyncio.timeout(caps.timeout_s):
            if own:
                got_page = await gw.fetch(url)
                if not got_page.ok:
                    outcome = got_page.outcome if got_page.outcome in _PAGE_FAILURES else "error"
                    return failed(outcome, status=got_page.status, reason=got_page.outcome)
                if not _on_site(_ascii_host(urlsplit(got_page.final_url).hostname), board.site_domain):
                    return failed("error", status=got_page.status, reason="moved")
                # the gateway hands over text: the declaration's encoding is no longer what the bytes are in
                body = _XML_DECLARATION.sub(b"", got_page.html.encode("utf-8", "replace"))
                if len(body) > caps.max_body_bytes:
                    return failed("too_large", status=got_page.status, size=len(body))
            else:
                body, _total = await api.get_bytes(url, max_bytes=caps.max_body_bytes)
    except TimeoutError:
        return failed("timeout")
    except ApiUnavailable as exc:
        if exc.status in (429, 503):            # the host asked us to slow down: every run leaves it alone a while
            _COOLING[_pace_key(host)] = time.monotonic() + max(0.0, caps.cooldown_s)
        return failed(_failure(exc), status=exc.status)
    # Parsing up to 4 MB and screening every string is CPU work: on this module's own threads, under a deadline
    # the worker itself keeps (a thread cannot be cancelled) and starts counting when it starts. ``known`` is
    # snapshotted — the run's set may grow.
    frozen_known = frozenset(known)

    def work() -> _Digest | str:
        return _digest(body, board, caps, vouched, frozen_known, company_name, time.monotonic() + caps.digest_s)

    try:
        got = await _in_pool(work, caps.pool_wait_s, caps.digest_s + DIGEST_GRACE_S)
    except _Busy:
        return failed("timeout", status=200, reason="queue", size=len(body))
    except TimeoutError:
        return failed("timeout", status=200, reason="parse", size=len(body))
    if isinstance(got, str):
        return failed("error", status=200, reason=got, size=len(body))
    meta: dict[str, Any] = {"vendor": board.vendor, "status": 200, "listed": got.n_listed,
                            "postings": len(got.postings), "truncated": got.truncated, "bytes": len(body)}
    if got.owner is not None:
        meta["owner_matches"] = got.owner
    row = SourceRow(kind="fetch", lane=LANE, engine=ENGINE, url=shown, outcome="ok", meta=meta)
    if got.owner is False:                      # the board states another company: not theirs, keep nothing of it
        return BoardRead(board=board, outcome="not_theirs", fetched_at=fetched_at, api_url=shown, owner_matches=False,
                         sources=[row])
    return BoardRead(board=board, outcome="ok", postings=got.postings, truncated=got.truncated, fetched_at=fetched_at,
                     api_url=shown, owner_matches=got.owner, titles_withheld=got.withheld, sources=[row],
                     n_listed=got.n_listed, departments=got.departments, screened_all=got.screened_all,
                     named=bool(own) or _fits(board.token, board.site_domain, company_name))


@dataclass
class _Digest:
    postings: list[Posting]
    n_listed: int
    departments: list[DepartmentCount]
    truncated: bool
    screened_all: bool
    withheld: int
    owner: bool | None


_CHECK_EVERY = 64                               # parse steps between two looks at the clock


def _usable(item: _Raw) -> bool:
    """A posting has a title, an id or an address: an error envelope, a schema that renamed every field, or ``{}``
    has none of them and is not an open posting."""
    return item.key is not None or (isinstance(item.title, str) and bool(item.title.strip()))


def _digest(body: bytes, board: Board, caps: AtsCaps, allow: frozenset[str], known: frozenset[str],
            company_name: str, deadline: float) -> _Digest | str:
    """The body → every posting counted by department, the newest ``caps.max_postings`` screened and kept; or the
    reason it is nothing ("json", "depth", "shape", "slow"). Every step of the parse counts — a duplicate, a junk
    element and a department as much as a posting — against a step cap of :data:`STEP_FACTOR` per counted posting and
    against ``deadline`` (``time.monotonic``, looked at every :data:`_CHECK_EVERY` steps, the depth walk included):
    a body of four million bytes of one repeated posting is cut, not read to its end. Says the count may be short."""
    try:
        data = (_load_xml if board.vendor in _XML_VENDORS else _load_json)(body, caps.max_json_depth, deadline)
    except _TooDeep:
        return "depth"
    except _Slow:
        return "slow"
    except ValueError:
        return "json"
    screen = _Screen(allow, known)
    names: Counter[str] = Counter()
    raws: list[_Raw] = []
    filed: list[tuple[str, str]] = []           # each counted posting's screened (department, team)
    tally: dict[str, list[Any]] = {}            # department or team → [count, newest date]
    seen: set[tuple[str, str]] = set()
    truncated = False
    steps = junk = 0
    step_cap = STEP_FACTOR * max(1, caps.max_counted)
    try:
        with expected_shape(board.label):
            for item in _PARSERS[board.vendor](data, names):
                if steps >= step_cap or (steps % _CHECK_EVERY == 0 and time.monotonic() > deadline):
                    truncated = True
                    break
                steps += 1
                if item is _TICK:
                    continue
                if item is None or not _usable(item):
                    junk += 1
                    continue
                if item.key is not None:
                    if item.key in seen:
                        continue
                    seen.add(item.key)
                if board.vendor == "personio" and isinstance(item.url, str) and item.url.startswith("/job/"):
                    item.url = board.board_url.rstrip("/") + item.url
                if len(raws) >= caps.max_counted:
                    truncated = True
                    break
                department, team = screen(item.department), screen(item.team)
                raws.append(item)
                filed.append((department, team))
                count = tally.setdefault(department or team, [0, ""])
                count[0] += 1
                count[1] = max(count[1], item.date)
    except ApiUnavailable:
        return "shape"
    if not raws and junk:
        return "shape"                          # a list of things, none of them a posting: an error, not an empty board
    if not raws and truncated:
        return "slow"
    if board.vendor == "lever" and isinstance(data, list) and len(data) >= max(1, caps.lever_limit):
        truncated = True                        # a full page: Lever may list more than it sent
    if board.vendor == "teamtailor" and len(raws) >= _TEAMTAILOR_PAGE:
        truncated = True                        # its feed shows the first 100 jobs unless asked for more
    newest_first = sorted(range(len(raws)), key=lambda i: raws[i].date, reverse=True)
    chosen = sorted(newest_first[: max(0, caps.max_postings)])      # the newest, in the board's own order
    postings: list[Posting] = []
    withheld = 0
    for i in chosen:
        if time.monotonic() > deadline:
            break
        item = raws[i]
        title_text = _tidy(item.title)
        title = screen(item.title)
        withheld += bool(title_text) and not title
        places = (screen(p) for p in item.locations[:MAX_LOCATIONS_PER_POSTING])
        department, team = filed[i]
        postings.append(Posting(
            title=title, department=department, team=team, locations=tuple(dict.fromkeys(p for p in places if p)),
            date=item.date, url=_job_url(item.url, board, allow, known) or screen_url(board.board_url, allow, known)))
    listed = names.most_common(1)[0][0] if names else ""
    return _Digest(postings=postings, n_listed=len(raws),
                   departments=[DepartmentCount(department=k, n=n, newest=d) for k, (n, d) in tally.items()],
                   truncated=truncated, screened_all=len(postings) == len(raws), withheld=withheld,
                   owner=_owner_matches(listed, company_name, board.site_domain))


# ── facts ────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class MatchingRole:
    title: str
    department: str
    date: str
    url: str


@dataclass
class HiringFacts:
    vendor: str
    vendor_label: str
    board_url: str
    postings_read: bool
    n_open: int | None = None       # None when the postings were not read; postings, not distinct roles
    n_open_at_least: bool = False   # the board may list more than n_open (a cap or the deadline was reached)
    n_matching: int = 0             # postings in the role's function, among those screened, before the output cap
    n_matching_at_least: bool = False   # not every posting was screened, or a title was withheld: n_matching is a floor
    titles_withheld: int = 0
    by_department: list[DepartmentCount] = field(default_factory=list)
    locations: list[str] = field(default_factory=list)
    matching: list[MatchingRole] = field(default_factory=list)      # each title once per department, the newest first
    newest: str = ""
    fetched_at: str = ""
    basis: str = ""                 # Phiuto's own sentence: where this came from
    only_linked: bool = False       # nothing ties the board to them but a link on their site (see hiring_facts)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# Short function words ("Data", "IT", "HR") are below signals.function_stems' five letters and would never match;
# these are the short words of a persona that are NOT a function. ``signals._GENERIC_TITLE_WORDS`` ("vice", "team",
# "head" ...) is added at call time, and the modifiers below: a persona "Vice President of Sales" or "Area Sales
# Manager" names its function in "Sales", not in "Vice" or "Area" (review ATS-X1), nor "EMEA" or "US" its region.
_SHORT_GENERIC = frozenset({
    "head", "lead", "chef", "vp", "svp", "evp", "avp", "ceo", "cto", "cfo", "coo", "cmo", "cio", "cso", "cpo", "cro",
    "chro", "of", "and", "the", "for", "och", "för", "med", "av", "på", "hos", "und", "der", "die", "das", "de", "la",
    "le", "sr", "jr", "mgr", "dir", "team", "new", "ny", "nya", "all", "any", "top", "key", "our", "vår",
    "vice", "area", "unit", "line", "site", "exec", "assoc", "sub", "mid", "pre", "main", "core", "home", "best",
    "emea", "apac", "latam", "dach", "nord", "asia", "east", "west", "north", "south", "usa", "us", "uk", "eu"})
# Long modifier words ``signals.function_stems`` keeps as stems (to nine letters): "Regional Sales Manager" is sales,
# and "Regional Facilities Manager" is not.
_STEM_MODIFIERS = frozenset(w[:9] for w in (
    "associate", "assistant", "principal", "regional", "national", "international", "european", "deputy", "interim",
    "acting", "country", "district", "enterprise", "corporate", "nordic", "nordics", "staff", "americas", "worldwide"))
_LETTERS = r"[^\W\d_]"
# A stem that begins another trade's word: "sales" is not Salesforce (a CRM), "product" is not production.
_FALSE_FRIENDS: dict[str, frozenset[str]] = {
    "sales": frozenset({"salesforce"}),
    "product": frozenset({"production", "productions", "productivity", "productive"}),
    "account": frozenset({"accountant", "accountants", "accounting", "accountancy"}),
    "market": frozenset({"marketplace", "marketplaces"}),
    "design": frozenset({"designated"}),
}


def _matcher(role_titles: Iterable[str], role_function: str) -> Callable[[Posting], bool]:
    """Is a posting in the seller's buyer function? Read from its TITLE only — a department is an org unit ("Product
    Engineering" holds software engineers), never the posting's function (review C1). A stem matches at the start
    of a word (Nordic compounds: "hållbarhe" in "Hållbarhetscontroller"), unless the word is another trade's; a
    short function word ("Data", "IT") matches as a whole word, two letters in capitals only. The persona's
    modifier words (vice, area, regional, EMEA ...) are no function."""
    titles = [t for t in role_titles if isinstance(t, str)]
    function = role_function if isinstance(role_function, str) else ""
    stems = [x for x in _signals.function_stems(titles, function) if x not in _STEM_MODIFIERS]
    generic = _SHORT_GENERIC | _signals._GENERIC_TITLE_WORDS
    short = {w.casefold() for w in re.findall(r"[^\W\d_]+", " ".join([*titles, function]))
             if 2 <= len(w) <= 4 and w.casefold() not in generic}
    patterns = [re.compile(rf"(?<!{_LETTERS}){re.escape(w.upper())}(?!{_LETTERS})") if len(w) == 2
                else re.compile(rf"(?<!{_LETTERS}){re.escape(w)}(?!{_LETTERS})", re.I) for w in sorted(short)]

    def match(p: Posting) -> bool:
        title = p.title
        if not title or _signals.OPEN_APPLICATION.search(normalise(title)):
            return False
        for word in (w.casefold() for w in _LETTER_RUN.findall(title)):
            if any(word.startswith(s) and word not in _FALSE_FRIENDS.get(s, ()) for s in stems):
                return True
        return any(rx.search(title) for rx in patterns)
    return match


def _board_basis(board: Board, outcome: str) -> str:
    verb = "embeds" if board.how in _EMBED_HOW else "sends visitors to" if board.how == "redirect" else "links"
    tail = "Its postings are not read by this scout." if outcome == "detect_only" else \
        "Its postings were not read this time."
    return f"Their own site {verb} a {board.label} job board. {tail}"


def _tally(posts: list[Posting]) -> list[DepartmentCount]:
    groups: dict[str, list[Posting]] = {}
    for p in posts:
        groups.setdefault(p.department or p.team, []).append(p)
    return [DepartmentCount(department=k, n=len(v), newest=max((p.date for p in v), default=""))
            for k, v in groups.items()]


def hiring_facts(read: BoardRead | None, role_titles: Iterable[str] = (), role_function: str = "") -> HiringFacts | None:
    """Hiring by team from one board read: open postings per department (with the newest date) over every posting
    counted, the locations hired in, and the postings in the seller's buyer function. A board that was not read is
    still a fact — its URL — with ``n_open`` None; a board that states another company, or whose URL names someone,
    is nothing (None)."""
    if read is None or read.outcome in ("not_theirs", "withheld"):
        return None
    board = read.board
    base = {"vendor": board.vendor, "vendor_label": board.label, "board_url": board.board_url,
            "fetched_at": read.fetched_at}
    if read.outcome != "ok":
        return HiringFacts(**base, postings_read=False, basis=_board_basis(board, read.outcome))
    posts = read.postings
    depts = list(read.departments) or _tally(posts)
    depts.sort(key=lambda d: d.department)
    depts.sort(key=lambda d: d.newest, reverse=True)
    depts.sort(key=lambda d: d.n, reverse=True)
    places = Counter(place for p in posts for place in p.locations)
    locations = [place for place, _n in sorted(places.items(), key=lambda kv: (-kv[1], kv[0]))]
    match = _matcher(role_titles, role_function)
    matched = [p for p in posts if match(p)]
    newest_first = sorted((p for p in matched if p.title), key=lambda p: p.date, reverse=True)
    listed: list[Posting] = []
    once: set[tuple[str, str]] = set()          # a job listed once per region is one title: the newest is kept
    for p in newest_first:
        title_and_team = (p.title.casefold(), (p.department or p.team).casefold())
        if title_and_team not in once:
            once.add(title_and_team)
            listed.append(p)
    # nothing but a link on their site ties the board to them: its token does not name them and the board states no
    # company that agrees (Lever and Ashby state none)
    only_linked = read.owner_matches is not True and not read.named
    date_of = read.fetched_at[:10]
    basis = (f"Read on {date_of} from a public {board.label} job board that their own site links. "
             "The board does not say which company it is.") if only_linked else \
        f"Read from their public {board.label} job board on {date_of}."
    return HiringFacts(
        **base, postings_read=True, n_open=max(read.n_listed, len(posts)), n_open_at_least=read.truncated,
        n_matching=len(matched),
        # a title the screen withheld may have matched: the count is then a floor, not a total
        n_matching_at_least=read.truncated or not read.screened_all or read.titles_withheld > 0,
        titles_withheld=read.titles_withheld, by_department=depts[:MAX_DEPARTMENTS_OUT],
        locations=locations[:MAX_LOCATIONS_OUT],
        matching=[MatchingRole(title=p.title, department=p.department or p.team, date=p.date, url=p.url)
                  for p in listed[:MAX_MATCHING_OUT]],
        newest=max((d.newest for d in depts), default=""), basis=basis, only_linked=only_linked)


def _age_days(iso: str, today: date) -> int | None:
    try:
        day = date.fromisoformat(iso[:10])
    except ValueError:
        return None
    age = (today - day).days
    return age if age >= -2 else None


def hiring_signal(facts: HiringFacts | None, *, today: date | None = None) -> Signal | None:
    """``hiring_relevant_role`` from the newest matching posting: its URL and title as the evidence (read from the
    board's structured data by us, so grounded), dated by the posting, scored by ``signals.score_signal``. The
    summary is Phiuto's own sentence filled from counts — never the posting's text."""
    if facts is None or not facts.postings_read or not facts.matching:
        return None
    role = next((m for m in facts.matching if m.title and m.url), None)
    if role is None:
        return None
    age = _age_days(role.date, today or datetime.now(timezone.utc).date()) if role.date else None
    if age is not None and age > MAX_SIGNAL_AGE_DAYS:
        return None
    more = "+" if facts.n_matching_at_least else ""
    roles = "an open posting" if facts.n_matching == 1 and not more else f"{facts.n_matching}{more} open postings"
    who = (f"A {facts.vendor_label} job board that their site links" if facts.only_linked
           else f"Their public {facts.vendor_label} job board")
    evidence = Evidence(url=role.url, quote=role.title, grounded=True, fetched_at=facts.fetched_at or now_iso(),
                        source_kind="job_post")
    return _signals.score_signal(Signal(
        type="hiring_relevant_role", verified=not facts.only_linked and age is not None, evidence=[evidence],
        date=role.date if age is not None else "", age_days=age,
        summary=f"{who} lists {roles} in the function you sell to."))


# ── postings a careers page declares for machines ───────────────────────────

MAX_DECLARED_POSTINGS = 100


@dataclass(frozen=True)
class DeclaredHiring:
    signal: Signal | None = None
    expired: tuple[str, ...] = ()       # the titles (:func:`htmltext.normalise`d) of postings whose end date passed
    unread: tuple[str, ...] = ()        # …and of those that state an end date nobody can read: their words verify nothing


def _ld_text(value: Any) -> str:
    """A JSON-LD text value: a string, ``{"@value": …}``, or the first of a list of those."""
    if isinstance(value, list):
        value = next((v for v in value if isinstance(v, (str, dict))), None)
    if isinstance(value, dict):
        value = value.get("@value") or value.get("name")
    return value.strip() if isinstance(value, str) else ""


def _job_posting(node: dict[str, Any]) -> bool:
    kinds = node.get("@type")
    return any(isinstance(k, str) and re.split(r"[/:#]", k)[-1] == "JobPosting"
               for k in (kinds if isinstance(kinds, list) else [kinds]))


# year-month-day with "-", "/" or "." and no padding, or day.month.year: dots are written day first
_END_DAY = re.compile(r"(?:(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})|(\d{1,2})\.(\d{1,2})\.(\d{4}))(?!\d)")


def _end_day(value: str) -> date | None:
    """A posting's last day from ISO 8601 or one of :data:`_END_DAY`'s shapes; None for anything else — "01/10/2026"
    could be either way round."""
    text = value.strip()
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        pass
    found = _END_DAY.match(text)
    if not found:
        return None
    year, month, day = found.group(1, 2, 3) if found[1] else found.group(6, 5, 4)
    try:
        return date(int(year), int(month), int(day))
    except ValueError:
        return None


def declared_hiring(html: str, page_url: str, company_domain: str, *, company_name: str = "",
                    role_titles: Iterable[str] = (), role_function: str = "",
                    known: set[str] | frozenset[str] = frozenset(), fetched_at: str = "",
                    today: date | None = None) -> DeclaredHiring:
    """``hiring_relevant_role`` from the ``JobPosting`` JSON-LD of the company's OWN careers page (the caller's to
    establish): the newest posting in the buyer's function that has not expired, is not older than two years and does
    not name another employer. Dated by ``datePosted``, and verified only when it has one and any end date it states
    can be read. Only the title, the two
    dates, the address and the employer's name are read; the title is screened as a job board's is. CPU work: run it
    off the event loop."""
    today = today or datetime.now(timezone.utc).date()
    match = _matcher(role_titles, role_function)
    site = _site_key(company_domain)
    vouched = namesafe.allow_set(company_name)
    expired: list[str] = []
    unread: list[str] = []
    found: list[tuple[bool, str, int, str, str]] = []       # (verified, date, order, title, url)
    postings = [n for n in sitefacts.parse_jsonld(html) if _job_posting(n)][:MAX_DECLARED_POSTINGS]
    for order, node in enumerate(postings):
        raw = _ld_text(node.get("title"))
        employer = _ld_text(node.get("hiringOrganization"))
        if not raw or (employer and _owner_matches(employer, company_name, site) is False):
            continue
        ends = node.get("validThrough")
        until = _end_day(_ld_text(ends))
        if until is not None and until < today:
            if words := normalise(raw):
                expired.append(words)
            continue
        unsure = until is None and bool(ends.strip() if isinstance(ends, str) else ends not in (None, []))
        if unsure and (words := normalise(raw)):
            unread.append(words)
        title = screen_text(raw, vouched, known)
        if not title or not match(Posting(title=title, department="", team="", locations=(), date="", url="")):
            continue
        posted = _iso_date(_ld_text(node.get("datePosted")))
        age = _age_days(posted, today) if posted else None
        if age is not None and age > MAX_SIGNAL_AGE_DAYS:
            continue
        try:
            linked = urljoin(page_url, _ld_text(node.get("url")) or page_url)
            own = _on_site(_ascii_host(urlsplit(linked).hostname), site) and _url_ok(linked, vouched, known)
        except ValueError:
            own = False
        dated = posted if age is not None else ""
        found.append((bool(dated) and not unsure, dated, -order, title, linked if own else page_url))
    if not found:
        return DeclaredHiring(expired=tuple(expired), unread=tuple(unread))
    verified, posted, _order, title, url = max(found)
    age = _age_days(posted, today) if posted else None
    read = "title and date" if posted else "title"
    evidence = Evidence(url=url, quote=title, grounded=True, fetched_at=fetched_at, source_kind="job_post")
    signal = _signals.score_signal(Signal(
        type="hiring_relevant_role", verified=verified, evidence=[evidence], date=posted, age_days=age,
        summary=f"Their careers page lists a role in {role_function} — the function you sell to is being staffed "
                f"({read} read from the page's structured data)."))
    return DeclaredHiring(signal=signal, expired=tuple(expired), unread=tuple(unread))


# ── the facade ───────────────────────────────────────────────────────────────


@dataclass
class AtsResult:
    facts: HiringFacts | None = None
    signal: Signal | None = None
    sources: list[SourceRow] = field(default_factory=list)


async def study(api: ApiClient, pages: Iterable[FetchResult], company_domain: str, *, company_name: str = "",
                role_titles: Iterable[str] = (), role_function: str = "", allow: frozenset[str] = frozenset(),
                known: set[str] | frozenset[str] = frozenset(), caps: AtsCaps = DEFAULT_CAPS,
                budget: RunBudget | None = None, today: date | None = None, gw: Any = None) -> AtsResult:
    """Detect → choose one board → read it (one request, or none) → facts, signal and provenance rows. Returns
    within ``caps.study_timeout_s`` (:data:`STUDY_TIMEOUT_S`), with every row of what it did."""
    page_list = list(pages)

    def detect() -> list[Board]:               # the deadline starts when the worker does, not when the job was queued
        return detect_boards(page_list, company_domain, caps, deadline=time.monotonic() + caps.detect_s)

    try:
        boards = await _in_pool(detect, caps.pool_wait_s, caps.detect_s + DIGEST_GRACE_S)
    except (_Busy, TimeoutError):
        log.info("ats detection skipped: %s", "slow")
        return AtsResult()
    if not boards:
        return AtsResult()
    chosen = choose_board(boards, company_domain, company_name)
    if chosen is None:
        # several boards and none theirs by name, or one seen only where a company writes about other companies
        outcome = "ambiguous" if len(boards) > 1 else "unattributed"
        return AtsResult(sources=[SourceRow(kind="hit", lane=LANE, engine=ENGINE, outcome=outcome,
                                            meta={"boards_seen": len(boards)})])
    vouched = frozenset(allow) | namesafe.allow_set(company_name)
    if not _url_ok(chosen.board_url, vouched, known, _BOARD_SCHEMES):
        # the board's own address names someone: not attributed, and nothing of it — not even the host — is kept
        return AtsResult(sources=[SourceRow(kind="hit", lane=LANE, engine=ENGINE, outcome="withheld",
                                            meta={"vendor": chosen.vendor, "boards_seen": len(boards)})])
    got = await fetch_postings(api, chosen, caps, company_name=company_name, allow=allow, known=known, budget=budget,
                               gw=gw)
    sources = [SourceRow(kind="hit", lane=LANE, engine=ENGINE, url=chosen.board_url, title=f"{chosen.label} job board",
                         outcome="detected", meta={"vendor": chosen.vendor, "how": chosen.how,
                                                   "fetchable": chosen.fetchable, "boards_seen": len(boards),
                                                   "read": got.outcome}), *got.sources]
    facts = hiring_facts(got, role_titles, role_function)
    if facts is None:
        return AtsResult(sources=sources)
    sources += [SourceRow(kind="hit", lane=LANE, engine=ENGINE, url=m.url, title=m.title, outcome="matched",
                          meta={"vendor": chosen.vendor}) for m in facts.matching]
    signal = hiring_signal(facts, today=today)
    if signal is not None:
        for ev in signal.evidence:          # their own board is theirs: one group with their own site, not "lever.co"
            ev.independence_group = chosen.site_domain
    return AtsResult(facts=facts, signal=signal, sources=sources)


__all__ = [
    "ATS_HOSTS", "DEFAULT_CAPS", "DIGEST_GRACE_S", "ENGINE", "HOST_COOLDOWN_S", "HOST_INTERVAL_S", "LANE",
    "LEVER_LIMIT", "MAX_BOARDS_DETECTED", "MAX_BOARDS_PER_COMPANY", "MAX_BODY_BYTES", "MAX_DEPARTMENTS_OUT",
    "MAX_DETECT_S", "MAX_DIGEST_S", "MAX_IFRAMES_PER_PAGE", "MAX_JSON_DEPTH", "MAX_LOCATIONS_OUT", "MAX_MATCHING_OUT",
    "MAX_OWN_HOSTS", "MAX_PAGES_SCANNED", "MAX_POOL_WAIT_S", "MAX_POSTINGS_COUNTED", "MAX_POSTINGS_READ", "MAX_QUEUE_S",
    "MAX_REQUESTS_PER_RUN", "MAX_SIGNAL_AGE_DAYS", "MAX_TEXT_CHARS", "REQUESTS_PER_BOARD", "REQUEST_TIMEOUT_S",
    "STEP_FACTOR", "STUDY_TIMEOUT_S", "VENDORS",
    "AtsCaps", "AtsResult", "Board", "BoardRead", "DeclaredHiring", "DepartmentCount", "HiringFacts", "MatchingRole",
    "Posting", "RunBudget", "api_url", "choose_board", "declared_hiring", "detect_boards", "fetch_postings",
    "hiring_facts", "hiring_signal", "own_feed_url", "screen_text", "screen_url", "study"]
