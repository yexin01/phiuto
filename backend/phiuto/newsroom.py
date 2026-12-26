"""``newsroom`` — a prospect's own press releases, read as dated, typed events (the 2026-09-29 extras).

A search for "news about X" returns what other sites wrote, in whatever order a ranker liked. A company's own
newsroom says, in its own words and with its own date, what it did: opened an office in Oslo, signed a framework
agreement, raised a round, launched a product. This module finds that newsroom from pages the run already holds,
reads it through the gateway, and turns each headline into an event of a fixed type — with keyword rules Phiuto
wrote (``data/newsroom_rules.json``: English, Swedish, Norwegian, Danish, Finnish, German, French), never a model.
It is free: discovery reads pages already fetched, and a company costs at most two gateway GETs.

Sources, and what they allow:

* **The company's own site** — ``<link rel="alternate">`` feeds (RSS 2.0, Atom, RSS 1.0/RDF; the autodiscovery
  convention, rssboard.org), links to a feed path (``/feed``, ``/rss``, ``/news.xml``) and to a press list page
  (``/press``, ``/pressreleases``, ``/nyheter``, ``/pressmeddelanden`` and their siblings). Its own public pages,
  read under its robots.txt by the gateway.
* **MyNewsdesk** (``www.mynewsdesk.com``, :data:`NEWSROOM_HOSTS`), common among Nordic companies — only a newsroom
  the company's OWN site links to, and only that newsroom's ``current_news`` feed or its start page. A room whose
  slug does not spell the company ranks below every source on the company's own site, and a link to one release
  in body text (a customer's story, say) is a citation, never a newsroom. Its robots.txt (read live 2026-09-29)
  disallows ``/analytics/``, ``*.pdf`` and ``?after=`` pages only; its help centre calls the feed links
  "permanently valid". Wire services (Cision, MFN) are left out: unreviewed, and MFN's robots.txt disallows its
  feeds.

Verified live on 2026-09-29 (five GETs, logged in the report): a MyNewsdesk newsroom page and its ``current_news``
feed (RSS 2.0 served as ``application/xml``; items carry title, pubDate in RFC 822, a utm-tagged link, description,
``dc:creator`` and an enclosure; the channel ``<link>`` is the newsroom), the ``<time datetime="YYYY-MM-DD
HH:MM:SS">`` cards on that page, and a WordPress feed served as ``application/rss+xml``. Atom and RDF shapes are
from their specifications and were NOT verified against a live company feed.

Two facts shape the reading. The gateway accepts ``application/xml`` and ``text/xml`` but answers ``not_html``
for ``application/rss+xml`` and ``application/atom+xml`` — the type WordPress serves every feed with — so a feed
that is refused falls back to the press page the site links, read by :func:`parse_press_page` (dated cards only).
And a newsroom page offers a feed of its press CONTACTS beside its news: that one is people and is never read.
A host that answered "slow down" (a 429, or a robots.txt that could not be read this time), walled the request,
timed out or sent too much is not asked a second time; a second source is read only after "nothing here" (404/410,
a refused type, an empty or unreadable document, a path its robots.txt disallows) or on another host.

Personal data: a newsroom names people — authors, press contacts, the person appointed. Only three fields of an
item are ever read: title, link, date. ``author``, ``dc:creator``, ``managingEditor``, ``description``, content,
enclosures, image text and, on a press page, bylines, excerpts and dates inside a card are never taken as the
headline; no page whose path is a person page (``/team``, ``/our-people``, ``/author/``, ``/@handle``,
``/contact_people`` …) is fetched or returned. A headline is third-party text: it leaves only through
``namesafe.safe_text`` (withheld whole when it names someone, and then its link falls back to the newsroom page,
because the slug usually carries the same name); invisible variation selectors are deleted first and a headline
whose words mix alphabets (a Cyrillic or Armenian look-alike inside a Latin word) is withheld too. Then (final review,
2026-09-30) it must not read as a sentence addressed to a model (``untrusted.instructs``: such a headline is also typed
as plain news, never as a funding round) and it passes the shared second screen ``extras_types.screen_text``, which
judges every twin of the text and returns the CLEANED text; a link with white space or an escaped gap inside it is no
link (the item is dropped), and a link whose path or query reads as a person or a contact detail under that screen is
cut to the site. What is not covered: a name written in lower case (``namesafe`` and the screen read capitalised runs).
An appointment
is a person: a visitor's scout drops it (progress Ruling 47) — and, because keyword typing misses phrasings, it
also drops ANY headline that carries a person-role word or an appointment, welcome or departure verb, whatever
type it got. The summary on a signal is Phiuto's own fixed sentence built from the event type and the date, never
the headline (Ruling 45). A funding or contract claim needs the company named in the headline, and a partnership or
launch needs that or the first person. Growth needs the company, or "we", as the one that grew: "Acme opens an office in
Oslo", not "New office in Oslo" or "Fjordverk buys Acme". Anything else is plain news. Plain news and bad news (a bankruptcy, reconstruction, lay-off, hiring freeze, closure or lost contract) carry no
strength: they are shown, and are never a reason to get in touch.

The work is bounded per page (links, anchors, element visits, children per feed entry) and runs off the event loop
(``asyncio.to_thread``), and each gateway fetch has its own deadline, so a hostile page can neither stall other
clients nor outlive the caller's deadline with its provenance rows lost.
"""

from __future__ import annotations

import asyncio
import html as html_entities
import json
import logging
import re
import threading
import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, fields
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
from functools import lru_cache
from html.entities import html5 as _HTML5
from html.parser import HTMLParser
from itertools import islice
from pathlib import Path
from typing import Any, Literal, Protocol, get_args
from urllib.parse import parse_qsl, unquote, urlencode, urljoin, urlsplit, urlunsplit

from lxml import etree
from lxml import html as lxml_html

from . import namesafe
from .extras_types import (SourceRow, contact_shaped as _screen_contact, name_shaped as _screen_name, screen_text,
                           slug_names_someone as _slug_reads_a_name)
from .gateway import DENY_HOSTS, FetchResult
from .geo import is_place
from .htmltext import _AFTER_THE_BRAND, _DROPPED, _GENERIC, _name_words, names_company, normalise
from .llm import BudgetExceeded
from .models import Evidence, Signal, SignalType, now_iso, registrable_domain
from .untrusted import instructs
from .urls import ascii_host, isolated_site, on_company_site

# NOT ``from .signals import score_signal`` here: signals.py imports this module (integration note §1), so the
# scorer is imported where it is used, in :func:`_events`.

log = logging.getLogger("phiuto.newsroom")

RULES_PATH = Path(__file__).parent / "data" / "newsroom_rules.json"

# ── caps (per company unless named per run) ──────────────────────────────────
MAX_FEEDS = 2                    # sources discover_feeds returns: the best one and a fallback
MAX_FETCHES_PER_COMPANY = 2      # gateway GETs for one company; the second only when the first gave nothing
MAX_FETCHES_PER_RUN = 40         # a NewsroomBudget given no number. A run gives one (``extras._newsroom_fetches``):
                                 # PHIUTO_NEWSROOM_FETCHES, else MAX_FETCHES_PER_COMPANY for each company it may enrich
MAX_CANDIDATES = 8               # ranked sources kept from one company's pages
MAX_PAGES_SCANNED = 12           # fetched pages looked at for links
MAX_HEAD_CHARS = 512_000         # of a page, scanned for <link rel=alternate> (and only up to </head>)
MAX_LINK_TAGS = 60               # <link> tags looked at per page
MAX_LINKS_PER_PAGE = 2_000       # body links looked at per page
MAX_LINKS_SCANNED = 6_000        # body links looked at across one company's pages
MAX_ROOM_LINKS = 200             # links to the newsroom host parsed across one company's pages
MAX_ITEMS = 20                   # items kept from one feed or page (MyNewsdesk serves 20)
MAX_BYTES = 2_000_000            # a feed or page larger than this is not parsed at all
MAX_CHANNEL_CHILDREN = 4_000     # children of a feed's channel looked at for items
MAX_ENTRY_CHILDREN = 64          # children of one feed item looked at for its title, link and date
MAX_ANCHORS = 600                # anchors looked at on a press page
MAX_CLIMB = 4                    # ancestors of a press-page link searched for its date
MAX_CARD_NODES = 200             # elements in one card; more is a list or a page, not a card
MAX_CARD_CHARS = 800             # text of one card searched for a printed date (a card holds at most 4x this)
MAX_TIMES_PER_CARD = 3           # <time> elements of one card read
MAX_PAGE_VISITS = 60_000         # element visits for one press page; a page that needs more yields nothing
MAX_TITLE_CHARS = 300            # a headline longer than this is cut on a word
MAX_URL_CHARS = 600
MAX_SIGNALS = 5                  # signals per company
MAX_OTHER_SIGNALS = 1            # untyped news: only in a slot the typed events left free
MAX_AGE_DAYS = 730               # 24 months, as signals._MAX_AGE_DAYS
FETCH_TIMEOUT_S = 20.0           # one gateway fetch; cut here, it is recorded as "timeout" and never retried
STUDY_TIMEOUT_S = 45.0           # for quietly(): two cut fetches plus bounded parsing, so rows are always returned

# The newsroom platform a company may link to. Exact hosts: help.mynewsdesk.com and the asset CDN are not newsrooms.
NEWSROOM_HOSTS = frozenset({"www.mynewsdesk.com", "mynewsdesk.com"})
_NEWSROOM_LABEL = "Mynewsdesk"

EventType = Literal["funding", "expansion", "product_launch", "partnership", "contract_win", "leadership", "bad_news",
                    "other"]
EVENT_TYPES: tuple[EventType, ...] = get_args(EventType)
_TO_SIGNAL: dict[str, SignalType] = {
    "funding": "funding", "expansion": "expansion", "product_launch": "product_launch",
    "partnership": "news_mention", "contract_win": "news_mention", "other": "news_mention",
    "leadership": "leadership_change", "bad_news": "news_mention"}
# A claim about money or a contract needs the company named in the headline; a partnership or a launch needs that or the
# company speaking in the first person ("Vi lanserar …"). Growth needs more, and ``classify`` sees to it: the company, or
# "we", as the one that grew ("Ny fabrik i Lund" may be anybody's). A press path no longer stands in for any of them: a site
# that republishes industry news at /nyheter/ would be credited with everyone's launches (review round 2, NR2-4). Anything
# else is plain news (review round 1, NR-2/NR-4 set B).
_NEEDS_NAME = frozenset({"funding", "contract_win"})
_NEEDS_NAME_OR_FIRST_PERSON = frozenset({"partnership", "product_launch"})
_SUBJECT_WORDS = 5               # the headline words the company's name must appear in to be its subject

# How the summary of a bad-news signal starts: delivery reads it as a warning, never as a reason to get in touch
BAD_NEWS = "Bad news"
# Neither is a reason to get in touch: shown, at no strength, so it moves no timing and no route
_NO_REASON = frozenset({"bad_news", "other"})

# Phiuto's own sentences (Ruling 45). Filled from the event type, the date and the kind of newsroom only.
_SUMMARY: dict[str, str] = {
    "funding": "Funding announced by the company on {date} ({where}).",
    "expansion": "Expansion (a new market, new or larger premises, an investment, a company bought or new jobs) announced by the "
                 "company on {date} ({where}).",
    "product_launch": "Product launch announced by the company on {date} ({where}).",
    "partnership": "Partnership announced by the company on {date} ({where}).",
    "contract_win": "Contract or customer win announced by the company on {date} ({where}).",
    "leadership": "Leadership change announced by the company on {date} ({where}).",
    "bad_news": BAD_NEWS + " (a bankruptcy, reconstruction, lay-off, hiring freeze, closure or lost contract) published by the company "
                "on {date} ({where}).",
    "other": "News published by the company on {date} ({where}).",
}
_WHERE = {"press": f"their newsroom on {_NEWSROOM_LABEL}", "newsroom": "their own newsroom",
          "site": "their own website"}
_BASIS = {("own_site", "html"): "Read from the company's own news page",
          ("own_site", "newsroom_feed"): "Read from the company's own newsroom feed",
          ("own_site", "site_feed"): "Read from the company's own website feed",
          ("mynewsdesk", "html"): f"Read from the company's newsroom on {_NEWSROOM_LABEL}, linked from their own website",
          ("mynewsdesk", "feed"): f"Read from the company's newsroom on {_NEWSROOM_LABEL}, linked from their own website"}


class _Fetches(Protocol):
    async def fetch(self, url: str) -> FetchResult: ...


@dataclass(frozen=True)
class FeedItem:
    """One newsroom item as read: the headline, its link, and its date (``YYYY-MM-DD``, the calendar day the source
    wrote, or ``""`` when the source gave no publication date that parses — an Atom ``<updated>`` time is not one).

    ``title`` is RAW third-party text, kept for classification: it has NOT been through namesafe and must never be
    displayed or stored as is. Only :func:`newsroom_signals` and :func:`newsroom_study` produce output meant to
    leave the module; the integration calls :func:`newsroom_study` only.

    ``view`` is the same headline with the spaces that are not U+0020 (no-break, ideographic, thin ...) still in it, which
    ``title`` has collapsed: the shared second screen must read them ("And<U+3000>ers Karl<U+3000>sson" is one name broken
    by spaces that are not spaces). It is deliberately NOT a dataclass field (an item is title, link and date: three
    fields, and ``asdict`` / equality / ``repr`` show three): a plain attribute the parsers set through :func:`_viewed`,
    empty on an item built by hand."""

    title: str
    link: str
    published: str
    view = ""


def _viewed(title: str, link: str, published: str, view: str) -> FeedItem:
    """A :class:`FeedItem` that also carries ``view`` (see there)."""
    got = FeedItem(title=title, link=link, published=published)
    object.__setattr__(got, "view", view)
    return got


@dataclass
class NewsroomBudget:
    """The per-run cap on newsroom fetches: one per run, shared by every company's study."""

    fetches: int = MAX_FETCHES_PER_RUN

    def take(self) -> bool:
        if self.fetches <= 0:
            return False
        self.fetches -= 1
        return True


@dataclass
class NewsroomResult:
    """What one company's study returns. ``facts`` is visitor-safe (URLs of the company's own newsroom, counts, a
    date, a fixed basis sentence) and empty when nothing was read; see the integration note for its shape."""

    signals: list[Signal] = field(default_factory=list)
    facts: dict[str, Any] = field(default_factory=dict)
    sources: list[SourceRow] = field(default_factory=list)


@dataclass
class _Stats:
    garbled: int = 0                # items dropped because their headline arrived mis-decoded (U+FFFD)
    foreign_room: bool = False      # a Mynewsdesk feed whose channel is another company's newsroom


# ── text and URL hygiene ─────────────────────────────────────────────────────

_SCRIPT_BLOCK = re.compile(r"(?is)<(script|style)\b[^>]{0,200}>.*?</\1\s*>")
_TAG = re.compile(r"<[^<>]{0,500}>")
_SPACES = re.compile(r"\s+")
_ASCII_SPACES = re.compile(r" +")          # by then every control and line break of a headline is a plain space
_TRACKING = re.compile(r"^(?:utm_[a-z0-9_]*|fbclid|gclid|dclid|mc_cid|mc_eid|_hsenc|_hsmi|mkt_tok)$", re.I)
# Marks a reader never sees but that split a word for a pattern (review round 1, NR-4): variation selectors
# (U+FE00–FE0F, U+E0100–E01EF), the combining grapheme joiner, Mongolian free variation selectors, Hangul fillers
# and the Khmer inherent vowels. Categories Cf/Co/Cs are removed below as well.
_INVISIBLE = re.compile("[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u3164\ufe00-\ufe0f\uffa0\U000e0100-\U000e01ef]")
_GARBLED = "�"             # the replacement character: the body was decoded with the wrong charset


def _clean_text(raw: str, limit: int = MAX_TITLE_CHARS, *, exotic: bool = False) -> str:
    """A headline as plain text: markup and scripts out (twice, for markup that arrived escaped), control and
    invisible characters out (bidi overrides, zero-width joiners, variation selectors), whitespace collapsed, cut
    on a word. With ``exotic=True`` a space that is not U+0020 (no-break, ideographic, thin ...) is KEPT as it stands:
    that is the reading the shared second screen needs, because "And<U+3000>ers Karl<U+3000>sson" is one name broken
    twice by spaces that are not spaces, and collapsing them first ("And ers Karl sson") hides it from the screen."""
    text = (raw or "")[: limit * 4]            # bound the work on hostile input before any pattern runs
    for _ in range(2):
        text = _TAG.sub(" ", _SCRIPT_BLOCK.sub(" ", text))
        text = html_entities.unescape(text)
    text = _INVISIBLE.sub("", _TAG.sub(" ", _SCRIPT_BLOCK.sub(" ", text)))
    text = "".join(" " if unicodedata.category(c) in ("Cc", "Zl", "Zp") else "" if unicodedata.category(c) in
                   ("Cf", "Co", "Cs") else c for c in text)
    text = (_ASCII_SPACES if exotic else _SPACES).sub(" ", unicodedata.normalize("NFC", text)).strip()
    if len(text) > limit:
        cut = text.rfind(" ", 0, limit)
        text = text[: cut if cut > limit * 0.6 else limit].rstrip(" ,;:-–") + "…"
    return text


# Alphabets with letters that pass for Latin ones. A word that mixes two of them ("Svensson" with a Cyrillic U+0435
# for "e", "Anna" with Armenian U+0578 for "n") reads as one name to a person and as noise to namesafe: its headline
# is withheld.
_LOOKALIKE_SCRIPTS = frozenset({"LATIN", "CYRILLIC", "GREEK", "ARMENIAN", "CHEROKEE", "COPTIC", "GEORGIAN", "LISU",
                                "VAI", "DESERET", "OSAGE", "GOTHIC", "RUNIC", "OGHAM", "GLAGOLITIC", "TIFINAGH",
                                "CANADIAN", "NKO", "OLD"})
_LETTER_RUN = re.compile(r"[^\W\d_]+")


def _skeleton(text: str) -> str:
    """The text with every combining mark removed ("A\u0345nna" → "Anna"): what namesafe must also be shown,
    because a mark inside a word splits it for a pattern while a reader still sees the name."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    return unicodedata.normalize("NFC", "".join(c for c in decomposed if unicodedata.category(c) not in ("Mn", "Me")))


def _mixed_script(text: str) -> bool:
    """Does one word of ``text`` mix two look-alike alphabets? Latin beside CJK, or a word wholly in one
    alphabet, is honest text and passes."""
    for word in _LETTER_RUN.findall(text or ""):
        if word.isascii():
            continue
        scripts = set()
        for ch in word:
            try:
                scripts.add(unicodedata.name(ch).split(" ", 1)[0])
            except ValueError:
                continue
        if len(scripts & _LOOKALIKE_SCRIPTS) > 1:
            return True
    return False


# Full stops a browser, IDNA and httpx all read as "." (review round 1, NR-6): folded before any host is compared.
_DOTS = str.maketrans({"\u3002": ".", "\uff0e": ".", "\uff61": "."})
_ASCII_HOST = re.compile(r"[a-z0-9_-]+(?:\.[a-z0-9_-]+)*")


@lru_cache(maxsize=4096)
def _norm_host(host: str) -> str:
    """A host as the network will resolve it: the Unicode full stops folded, IDNA-encoded to ASCII (fullwidth
    letters folded with it), lower case, no trailing dot — or ``""`` when it is not a valid host name."""
    host = (host or "").translate(_DOTS).strip().rstrip(".").lower()
    if not host or len(host) > 253:
        return ""
    if not host.isascii():
        try:
            host = host.encode("idna").decode("ascii").lower()
        except (UnicodeError, ValueError):
            return ""
    if not _ASCII_HOST.fullmatch(host) or any(len(label) > 63 for label in host.split(".")):
        return ""
    if "xn--" in host:
        try:
            host.encode("ascii").decode("idna")
        except (UnicodeError, ValueError):
            return ""
    return host


def _norm_domain(domain_or_url: str) -> str:
    """Whose site a host, a domain or a URL is (:func:`urls.isolated_site`: the registrable domain, or one customer's
    name on a hosting platform), compared in its ASCII (IDNA) spelling."""
    raw = (domain_or_url or "").strip()
    try:
        host = urlsplit(raw).hostname if "://" in raw else raw.split("/")[0].split(":")[0]
    except ValueError:
        return ""
    return isolated_site(_norm_host(host or ""))


def _unseen(ch: str) -> bool:
    """A character a URL never carries: white space of any kind, a control or format character (zero-width, bidi
    override, tag), a separator, a lone surrogate. A person cannot tell one apart from a gap in the text around the
    URL, and a browser drops or encodes it, so it only ever splits a word for a pattern or hides one."""
    return ch.isspace() or unicodedata.category(ch) in ("Cc", "Cf", "Zs", "Zl", "Zp", "Cs")


def _encoded_gap(part: str) -> bool:
    """Does a percent-encoded path or query hold, once decoded (up to three times: an encoded escape is still one to a
    server that decodes twice), a character :func:`_unseen` — ``%20``, ``%09``, ``%0a``, ``%c2%a0``, ``%e2%80%8b``,
    ``%2520``? (Final review 2026-09-30: ``.../x/%20Kestrel%20Marchetti`` reached ``evidence.url``.) A literal ``+`` is
    left alone: it is a query separator, and a value that has one is cut from the URL anyway (:func:`_public_url`)."""
    cur = part
    for _ in range(3):
        if any(_unseen(c) for c in cur):
            return True
        nxt = unquote(cur)
        if nxt == cur:
            return False
        cur = nxt
    return any(_unseen(c) for c in cur)


def _clean_url(raw: str, base: str = "") -> str:
    """An absolute http(s) URL on a default port with no credentials, an IDNA/ASCII host, tracking parameters and
    fragment removed — or ``""``. A URL with white space or an escaped one (``%20``, ``%09``, ``%0a`` ...) INSIDE it
    is not returned at all: a feed ``<link>`` such as ``https://acme.example/x/ Kestrel Marchetti`` or one that ends in
    a sentence is text, not an address, and the tail would otherwise be printed beside the link (final review
    2026-09-30). Leading and trailing white space is a feed's indentation and is trimmed."""
    raw = raw or ""
    if len(raw) > MAX_URL_CHARS * 2:
        return ""
    raw = raw.strip()
    if not raw or len(raw) > MAX_URL_CHARS:
        return ""
    if any(c.isspace() or unicodedata.category(c) in ("Zs", "Zl", "Zp") for c in raw):
        return ""
    if not (raw.isascii() and raw.isprintable()):
        raw = "".join(c for c in raw if unicodedata.category(c) not in ("Cc", "Cf"))
        if not raw:
            return ""
    try:
        parts = urlsplit(urljoin(base, raw) if base else raw)
        host = _norm_host(parts.hostname or "")
        port = parts.port
    except ValueError:
        return ""
    if parts.scheme.lower() not in ("http", "https") or not host or parts.username or parts.password:
        return ""
    if port not in (None, 80, 443):
        return ""
    if _encoded_gap(parts.path) or _encoded_gap(parts.query):
        return ""
    query = urlencode([(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not _TRACKING.match(k)])
    return urlunsplit((parts.scheme.lower(), host, parts.path or "/", query, ""))


# What a URL that LEAVES the module may keep of its query string (review round 2, NR-P1): a permalink key with a plain
# value. A contact e-mail, a phone number, a given name or an author handle travels in an arbitrary parameter, so
# everything else is dropped; a key that names a person page (`?author=`) makes the whole URL off limits instead.
# A URL the module FETCHES keeps its query (`/?feed=rss2` is a feed).
_QUERY_KEEP = frozenset({
    "p", "pageid", "id", "post", "postid", "article", "articleid", "news", "newsid", "item", "itemid", "story",
    "storyid", "nid", "pid", "entry", "entryid", "lang", "language", "l", "cid", "contentid", "newsitem",
    "pressrelease", "prid", "release", "releaseid"})
_QUERY_PERSON = frozenset({
    "author", "authors", "authorname", "authorid", "user", "username", "userid", "uid", "profile", "person", "people",
    "employee", "staff", "member", "speaker", "contact", "contactperson"})
_QUERY_VALUE = re.compile(r"[\w.~-]{1,64}")


def _query_key(key: str) -> str:
    return re.sub(r"[-_\s\[\]]", "", key.casefold())


def _public_url(url: str) -> str:
    """``url`` as it may leave the module: only the permalink keys of its query string, and only with a plain value."""
    if not url:
        return url
    try:
        parts = urlsplit(url)
    except ValueError:
        return ""
    if not parts.query:
        return url
    keep = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
            if _query_key(k) in _QUERY_KEEP and _QUERY_VALUE.fullmatch(v) and "@" not in v]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(keep), ""))


def _item_url(raw: str, base: str = "") -> str:
    """An item's link as it may be read and returned: cleaned, and — unless it is a person page — cut to its permalink
    query keys. The person test looks at the query BEFORE it is cut (``?author=3`` makes the whole URL a person's)."""
    url = _clean_url(raw, base)
    if not url or _off_limits(url):
        return ""
    return _public_url(url)


def _host(url: str) -> str:
    try:
        return _norm_host(urlsplit(url).hostname or "")
    except ValueError:
        return ""


def _origin(url: str) -> str:
    host = _host(url)
    try:
        scheme = urlsplit(url).scheme
    except ValueError:
        return ""
    return f"{scheme}://{host}/" if scheme and host else ""


_SLUG_SEPARATORS = re.compile(r"[-_.+~]+")
_MAX_URL_PIECES = 40             # path segments and query values judged per URL; a URL with more is not judged
_MAX_PIECE_CHARS = 128           # a piece longer than this is a headline's slug, not a phone number or an address


def _slug_names_someone(url: str, allow: frozenset[str], known: set[str] | frozenset[str]) -> bool:
    """Does a path segment or a query value of ``url`` name a person or carry a contact detail under any reading of it?
    ``namesafe.safe_url`` reads a slug as it is written; the shared screen also reads the surname-first order
    ("Karlsson-Anders"), letters spaced out with dots ("A.n.d.e.r.s"), a nickname ("Andy-Karlsson") and a phone number or
    an address written into a segment. A URL it cannot judge (too many pieces, an unbroken run of letters over 128) counts
    as one that names someone: a link is only ever a pointer, and the newsroom page stands in for it."""
    try:
        parts = urlsplit(url)
        pieces = [unquote(seg) for seg in parts.path.split("/") if seg]
        pieces += [unquote(value) for _key, value in parse_qsl(parts.query, keep_blank_values=True) if value]
    except ValueError:
        return True
    if len(pieces) > _MAX_URL_PIECES:
        return True
    for piece in pieces:
        if _screen_name(_SLUG_SEPARATORS.sub(" ", piece), allow, known):
            return True
        if len(piece) <= _MAX_PIECE_CHARS and _screen_contact(piece):
            return True
    return False


def _safe_link(url: str, known: set[str] | frozenset[str], allow: frozenset[str]) -> str:
    """``namesafe.safe_url``, then :func:`_slug_names_someone`, then the shared slug reader
    (``extras_types.slug_names_someone``: the lower-case, dotted, underscored, plus-joined and digit-numbered spellings
    ``karlsson.anders``, ``karlsson-anders-1234``, surname-first or given-first): the URL, or the site's origin (as
    ``safe_url`` cuts one) when its path or query names someone, or ``""`` when it is empty."""
    safe = namesafe.safe_url(url, known, allow)
    if safe and safe == url and (_slug_names_someone(url, allow, known) or _slug_reads_a_name(url, allow, known)):
        return _origin(url) or ""
    return safe


def _fold_segment(segment: str) -> str:
    decomposed = unicodedata.normalize("NFKD", segment.casefold().replace("ß", "ss"))
    return "".join(c for c in decomposed if not unicodedata.combining(c))


_FILE_EXT = re.compile(r"\.(?:x?html?|shtml|php\d?|aspx?|jspx?|cfm|cgi|pl)$")
_SEGMENT_TOKENS = re.compile(r"[-_.+\s]+")


def _person_segment(raw: str, rules: Rules) -> bool:
    """Is this URL path segment a page about a person or a list of them? A personal handle (``@anna``, ``~anna``); a
    segment from the person table, with or without a file extension (``team.html``, ``management-team.aspx``); or a
    short one made ONLY of person words and fillers (``team-member``, ``meet-the-team``, ``ledning-och-styrelse``).
    A news slug that merely contains one (``team-acme-vinner-pris``) is not a person page."""
    segment = raw.split(";", 1)[0].strip().casefold()
    if not segment:
        return False
    if segment[0] in "@~":
        return True
    bare = _FILE_EXT.sub("", segment)
    for candidate in {segment, bare, _fold_segment(bare)}:
        if candidate in rules.person:
            return True
    tokens = [t for t in _SEGMENT_TOKENS.split(_fold_segment(bare)) if t]
    return (0 < len(tokens) <= 6 and any(t in rules.person_words for t in tokens)
            and all(t in rules.person_words or t in rules.person_fillers for t in tokens))


def _off_limits(url: str) -> bool:
    """A URL this module never fetches or returns: a person page (see :func:`_person_segment`, or a query key that
    names one: ``?author=3``), or a host the gateway deny-lists (profiles). ``;params`` are ignored."""
    try:
        parts = urlsplit(url)
        host = _norm_host(parts.hostname or "")
    except ValueError:
        return True
    if not host or registrable_domain(host) in DENY_HOSTS:
        return True
    rules = load_rules()
    if any(_person_segment(raw, rules) for raw in unquote(parts.path).split("/")):
        return True
    if parts.query:
        try:
            return any(_query_key(k) in _QUERY_PERSON for k, _v in parse_qsl(parts.query, keep_blank_values=True))
        except ValueError:
            return True
    return False


# ── MyNewsdesk ───────────────────────────────────────────────────────────────

_MND_FEED = re.compile(r"^/(?:[a-z]{2}/)?rss/current_news/\d{1,12}/?$")
_MND_SLUG = re.compile(r"[a-z0-9][a-z0-9_\-]{1,80}")
_MND_LIST_PAGES = frozenset({"latest_news", "pressreleases", "news"})
_MND_RESERVED = frozenset({
    "rss", "search", "about", "user", "users", "signin", "login", "signup", "pricing", "blog", "resources",
    "contact", "customers", "customer-cases", "customer_cases", "partners", "features", "sitemap", "legal", "terms",
    "privacy", "careers", "jobs", "newsrooms", "api", "help", "demo", "integrations", "product", "products",
    "solutions", "platform", "events", "wp-content", "wp-json", "category", "tag", "author", "assets", "static",
    "images", "cookies", "gdpr", "home", "start", "academy", "webinars", "guides", "analytics", "material", "news",
    "pressreleases", "latest_news", "contact_people", "services", "tour", "en", "sv", "de", "fi", "da", "no",
    # the vendor's own marketing pages in the languages of its markets (review round 2, NR2-5)
    "priser", "pris", "produkter", "produkt", "kundcase", "kundcases", "kunder", "pressrum", "logga-in", "loggain",
    "kontakt", "kontakta-oss", "om-oss", "tjanster", "losningar", "resurser", "blogg", "funktioner", "integrationer",
    "hjalp", "support", "karriar", "nyheter", "pressmeddelanden", "pressemeldinger", "pressemitteilungen", "preise",
    "produkte", "uber-uns", "loesungen", "ressourcen", "tarifs", "produits", "ressources", "a-propos", "connexion",
    "se-connecter", "prisliste", "priser-og-pakker", "kundecases", "lösningar", "tjänster", "hitta-oss",
})


def _mnd_newsroom(url: str) -> str:
    """The newsroom a MyNewsdesk URL belongs to (``https://www.mynewsdesk.com/se/acme``), or ``""``."""
    if _host(url) not in NEWSROOM_HOSTS:
        return ""
    segments = [s for s in urlsplit(url).path.casefold().split("/") if s]
    if not segments:
        return ""
    if re.fullmatch(r"[a-z]{2}", segments[0]):
        if len(segments) < 2:
            return ""
        market, slug = segments[0] + "/", segments[1]
    else:
        market, slug = "", segments[0]
    if slug in _MND_RESERVED or not _MND_SLUG.fullmatch(slug):
        return ""
    return f"https://www.mynewsdesk.com/{market}{slug}"


# Words a newsroom slug or a domain label may add to or drop from the company's own name: legal forms, "group", a
# market. "acme-nordic-ab" spells acme-nordic.se; "nordic" alone spells nothing (review round 2, NR-P3/NR2-5).
_SLUG_FILLER = frozenset({
    "ab", "as", "asa", "oy", "oyj", "aps", "gmbh", "ag", "sa", "sas", "nv", "bv", "ltd", "inc", "plc", "corp", "llc",
    "kb", "hb", "publ", "group", "gruppen", "groupe", "gruppe", "holding", "holdings", "international", "intl",
    "global", "sverige", "sweden", "norge", "norway", "danmark", "denmark", "suomi", "finland", "se", "no", "dk",
    "fi", "nordic", "nordics", "norden", "the", "press", "newsroom", "pressrum", "pressroom", "news"})


_LONG_FILLER = tuple(sorted((w for w in _SLUG_FILLER if len(w) >= 4), key=len, reverse=True))


def _core(text: str) -> str:
    """The distinctive part of a slug or a domain label: split on separators, filler words dropped, joined; a long
    filler word (group, nordic, sweden) glued to the name ("acmenordic") is taken off it too."""
    core = "".join(t for t in re.split(r"[^a-z0-9]+", text.casefold()) if t and t not in _SLUG_FILLER)
    for word in _LONG_FILLER:
        if core.endswith(word) and len(core) - len(word) >= 3:
            core = core[: -len(word)]
        elif core.startswith(word) and len(core) - len(word) >= 3:
            core = core[len(word):]
    return core


def _mnd_names_company(room: str, domain: str) -> bool:
    """Does the newsroom's slug spell the company's domain label ("acme-nordic" for acme-nordic.se)? Equal once the
    separators and the filler words (legal forms, "group", a market) are gone — never merely a substring: 'scania'
    does not spell sca.com, 'abbott-laboratories' does not spell abb.com."""
    slug = _core(urlsplit(room).path.rstrip("/").rsplit("/", 1)[-1])
    label = _core(domain.split(".")[0])
    return len(label) >= 3 and slug == label


def _mnd_fetchable(url: str) -> bool:
    """On the newsroom host only a ``current_news`` feed or a newsroom's own list page is ever fetched."""
    path = urlsplit(url).path.casefold()
    if _MND_FEED.match(path):
        return True
    root = _mnd_newsroom(url)
    if not root:
        return False
    rest = path[len(urlsplit(root).path):].strip("/")
    return rest == "" or rest in _MND_LIST_PAGES


# ── scope: which links a source may yield ────────────────────────────────────


@dataclass(frozen=True)
class _Scope:
    kind: Literal["own_site", "mynewsdesk"]
    domain: str = ""          # own_site: the company's site every item link must be on (urls.on_company_site)
    prefix: str = ""          # mynewsdesk: the newsroom path every item link must start with ("" = not yet known)


# Hosting platforms' own names. One of these is nobody's site: as a company's scope it would be every tenant of the
# platform (NR-P5), so the module reads nothing for it. A customer whose name urls.isolated_site keeps
# apart (``acme.github.io``) is its own site, and a neighbour there is a stranger.
_SHARED_SUFFIXES = frozenset({
    "github.io", "gitlab.io", "vercel.app", "netlify.app", "pages.dev", "workers.dev", "wixsite.com", "wix.com",
    "webflow.io", "myshopify.com", "blogspot.com", "blogspot.se", "blogspot.no", "blogspot.dk", "blogspot.fi",
    "wordpress.com", "weebly.com", "squarespace.com", "herokuapp.com", "azurewebsites.net", "web.app",
    "firebaseapp.com", "appspot.com", "onrender.com", "fly.dev", "glitch.me", "carrd.co", "notion.site",
    "framer.website", "framer.app", "ghost.io", "medium.com", "substack.com", "tumblr.com", "pp.se", "surge.sh",
    "cloudfront.net", "amazonaws.com", "s3.amazonaws.com", "repl.co", "replit.app", "bubbleapps.io", "strikingly.com",
    "webnode.com", "jimdofree.com", "site123.me", "godaddysites.com", "mystrikingly.com", "editorx.io"})


def _scope_for(url: str, company_domain: str) -> _Scope | None:
    """Where a source's items may point, or ``None`` when the source is not the company's to begin with. With no
    ``company_domain`` the source's own site (urls.isolated_site) is the scope, never wider."""
    host = _host(url)
    if not host:
        return None
    if host in NEWSROOM_HOSTS:
        root = _mnd_newsroom(url)
        return _Scope("mynewsdesk", prefix=(urlsplit(root).path.casefold() + "/") if root else "")
    if isolated_site(host) in _SHARED_SUFFIXES \
            or (company_domain and not on_company_site(host, _norm_domain(company_domain))):
        return None
    return _Scope("own_site", domain=_norm_domain(company_domain) if company_domain else isolated_site(host))


def _in_scope(url: str, scope: _Scope) -> bool:
    if not url or _off_limits(url):
        return False
    host = _host(url)
    if scope.kind == "mynewsdesk":
        return host in NEWSROOM_HOSTS and (not scope.prefix or urlsplit(url).path.casefold().startswith(scope.prefix))
    return host not in NEWSROOM_HOSTS and on_company_site(host, scope.domain)


def _same_source(scope: _Scope, final: str, company_domain: str) -> bool:
    """Is the URL a fetch ended on (after the gateway's redirects) still the source that was asked for — the same
    registrable domain, or the same newsroom on the newsroom host? A redirect never widens the scope."""
    got = _scope_for(final, company_domain)
    if got is None or got.kind != scope.kind or got.domain != scope.domain or _off_limits(final):
        return False
    if scope.kind == "mynewsdesk":
        if scope.prefix:
            return (urlsplit(final).path.casefold().rstrip("/") + "/").startswith(scope.prefix)
        return _mnd_fetchable(final)
    return True


# ── discovery ────────────────────────────────────────────────────────────────

_FEED_TYPES = frozenset({"application/rss+xml", "application/atom+xml", "application/rdf+xml"})
_FEED_LAST = frozenset({"feed", "rss", "atom", "rss2", "rss.xml", "feed.xml", "atom.xml", "news.xml", "index.xml",
                        "rss.rdf", "feed.rss"})
_PRESS_LAST = frozenset({
    "press", "pressreleases", "press-releases", "pressmeddelanden", "nyheter", "news", "newsroom", "pressrum",
    "press-room", "pressroom", "nyheder", "pressemeldinger", "pressemeddelelser", "presse", "pressemitteilungen",
    "tiedotteet", "uutiset", "communiques", "communiques-de-presse", "actualites", "media", "mediarum"})
# A path segment that says "this is a press release" (an item's own address, or the list it sits in).
_PRESS_SEGMENTS = _PRESS_LAST | frozenset({
    "pressrelease", "press-release", "pressmeddelande", "pressemelding", "pressemeddelelse", "pressemitteilung",
    "tiedote", "uutinen", "nyhet", "nyhed", "communique", "communique-de-presse", "actualite", "aktuellt", "aktuelt",
    "newsroom", "media-releases", "announcements", "latest_news"})
# A word, not a substring: "newsletter" and "Express" are not a newsroom (review round 2, NR2-10).
_NEWSY = re.compile(
    r"(?<![a-z])(?:press(?:releases?|meddelanden?|rum|room|emeldinger?|emeddelelser?|emitteilungen?|e)?|news(?:room)?"
    r"|nyheter|nyhet|nyheder|uutiset|tiedotteet?|actualit[eé]s?|communiqu[eé]s?|mediarum|media)(?![a-z])", re.I)
# A comments feed by its own words, in the languages a WordPress site is set to (NR-5 of the first set).
_COMMENTS = re.compile(r"comment|comentari|comentár|kommentar|kommentti|kommentit|kommentare|commentaire|reactie|reacties|"
                       r"komentar|reaktion|opmerking|responses? to", re.I)
_COMMENT_FRAGMENT = re.compile(r"#(?:comment|respond|kommentar)", re.I)

# Source scores, best first. A newsroom whose slug does not spell the company is not offered at all: it ranked last
# in round 1 (NR-1 set B), and round 2 found that reading it still credited a partner's or a customer's news to the
# prospect (NR2-5, NR-P3). A head-declared feed is tested after it is read (its channel is the room).
_S_MND_FEED, _S_NEWSY_FEED, _S_MND_OWN_ROOM, _S_SITE_FEED, _S_FEED_LINK, _S_PRESS_PAGE = (100, 90, 85, 70, 60, 50)


class _HeadLinks(HTMLParser):
    """``<base href>`` and the ``<link rel="alternate">`` feeds of a page, nothing else."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.base = ""
        self.feeds: list[tuple[str, str]] = []
        self._seen = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag not in ("link", "base"):
            return
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "base":
            self.base = self.base or a.get("href", "")
            return
        self._seen += 1
        if self._seen > MAX_LINK_TAGS:
            return
        rels = a.get("rel", "").lower().split()
        kind = a.get("type", "").lower().split(";")[0].strip()
        if "alternate" in rels and kind in _FEED_TYPES and a.get("href"):
            self.feeds.append((a["href"], a.get("title", "")[:200]))


_LINK_TAG = re.compile(r"<(?:link|base)\b[^<>]{0,2000}>", re.I)


def _head_feeds(page_html: str) -> tuple[str, list[tuple[str, str]]]:
    """``<base href>`` and the feeds of a page's head. Only the ``<link>``/``<base>`` tags (found by one bounded,
    linear pattern) reach the HTML parser, so a hostile head costs nothing more than its length."""
    head = (page_html or "")[:MAX_HEAD_CHARS]
    end = head.lower().find("</head")
    tags = [m.group(0) for m in islice(_LINK_TAG.finditer(head[:end] if end >= 0 else head), MAX_LINK_TAGS * 2)]
    parser = _HeadLinks()
    try:
        parser.feed("".join(tags))
        parser.close()
    except Exception:            # a malformed page still yields what was read before the fault
        pass
    return parser.base, parser.feeds


def _segments(url: str) -> list[str]:
    return [s for s in urlsplit(url).path.casefold().split("/") if s]


def _press_path(url: str) -> bool:
    """Is this the address of a press release or of a list of them (``/nyheter/…``, ``/pressreleases/…``)?"""
    try:
        return any(s.split(";", 1)[0] in _PRESS_SEGMENTS for s in _segments(url))
    except ValueError:
        return False


def _unicode_domain(domain: str) -> str:
    try:
        return domain.encode("ascii").decode("idna")
    except (UnicodeError, ValueError):
        return domain


def rank_sources(pages: Iterable[FetchResult], company_domain: str) -> list[tuple[str, str]]:
    """Every newsroom source the company's own pages point to, best first, as ``(url, "feed" | "page")`` —
    at most :data:`MAX_CANDIDATES`. Only pages ON the company's registrable domain are read (a link from anyone
    else is not the company's word); person pages, comment feeds and other hosts are never offered."""
    return _ranked(pages, company_domain)[:MAX_CANDIDATES]


def _post_feed(feed_url: str, page_url: str) -> bool:
    """Is this ``<permalink>/feed/`` — the feed WordPress hangs on every post page, whose items are its comments? A
    section's own feed (``/nyheter/feed/`` on ``/nyheter/``) looks the same, so this only ranks it lower (NR-5)."""
    try:
        page = urlsplit(page_url).path.rstrip("/")
        feed = urlsplit(feed_url).path.rstrip("/")
    except ValueError:
        return False
    return bool(page) and page.count("/") >= 2 and feed.startswith(page + "/") and feed.rsplit("/", 1)[-1] in _FEED_LAST


def _ranked(pages: Iterable[FetchResult], company_domain: str) -> list[tuple[str, str]]:
    domain = _norm_domain(company_domain)
    if not domain or domain in _SHARED_SUFFIXES:
        return []
    needles = tuple({domain, _unicode_domain(domain).lower()})
    scored: dict[str, tuple[int, int, str]] = {}      # url → (score, first seen, kind)
    order = 0
    links_left = MAX_LINKS_SCANNED
    rooms_left = MAX_ROOM_LINKS

    def offer(url: str, kind: str, score: int) -> None:
        nonlocal order
        if not url or _off_limits(url):
            return
        if _host(url) in NEWSROOM_HOSTS and not _mnd_fetchable(url):
            return
        if _host(url) not in NEWSROOM_HOSTS and not on_company_site(_host(url), domain):
            return
        order += 1
        if url not in scored or scored[url][0] < score:
            scored[url] = (score, scored.get(url, (0, order, kind))[1], kind)

    for fetched in islice(pages, MAX_PAGES_SCANNED):
        page_url = fetched.final_url or fetched.url
        if not fetched.ok or not on_company_site(_host(page_url), domain):
            continue
        base, feeds = _head_feeds(fetched.html)
        base_url = _clean_url(base, page_url) or page_url
        for href, title in feeds:
            url = _clean_url(href, base_url)
            if not url or _COMMENTS.search(urlsplit(url).path + " " + urlsplit(url).query + " " + title):
                continue
            if _host(url) in NEWSROOM_HOSTS:
                offer(url, "feed", _S_MND_FEED if _MND_FEED.match(urlsplit(url).path.casefold()) else 0)
            elif _post_feed(url, page_url):
                offer(url, "feed", _S_FEED_LINK)              # a post page's own feed: below the site feed (NR-5)
            else:
                offer(url, "feed", _S_NEWSY_FEED if _NEWSY.search(urlsplit(url).path + " " + title) else _S_SITE_FEED)
        for link in islice(fetched.page.links, min(MAX_LINKS_PER_PAGE, links_left)):
            links_left -= 1
            raw = link.url or ""
            if len(raw) > MAX_URL_CHARS:
                continue
            low = raw.lower()                          # the cheap tests first: string work, no URL parsing
            if "mynewsdesk.com" in low:
                rooms_left -= 1
                if rooms_left < 0:
                    continue                           # an honest page links its newsroom a handful of times
            else:
                if not any(n in low for n in needles):
                    continue                           # not the company's host
                tail = low.split("#", 1)[0].split("?", 1)[0].rstrip("/").rsplit("/", 1)[-1]
                if not (tail in _FEED_LAST or tail in _PRESS_LAST or tail.endswith((".rss", ".atom"))):
                    continue                           # neither a feed nor a press page by its last segment
            url = _clean_url(raw)
            if not url or _off_limits(url):          # before a newsroom root is derived from it
                continue
            if _host(url) in NEWSROOM_HOSTS:
                room = _mnd_newsroom(url)
                if room and _mnd_names_company(room, domain):
                    offer(room, "page", _S_MND_OWN_ROOM)
                continue                             # another company's room (a partner's, a customer's) is a
                                                     # citation, never this company's newsroom (review round 2)
            segments = _segments(url)
            if not segments or not on_company_site(_host(url), domain):
                continue
            last = segments[-1]
            if (last in _FEED_LAST or last.endswith((".rss", ".atom"))) and not _COMMENTS.search(url):
                offer(url, "feed", _S_FEED_LINK)
            elif last in _PRESS_LAST and len(segments) <= 3:
                offer(url, "page", _S_PRESS_PAGE)
        if links_left <= 0:
            break
    ranked = sorted(((score, seen, url, kind) for url, (score, seen, kind) in scored.items() if score > 0),
                    key=lambda r: (-r[0], r[1]))
    return [(url, kind) for _score, _seen, url, kind in ranked]


def discover_feeds(pages: Iterable[FetchResult], company_domain: str) -> list[str]:
    """The newsroom sources to read for one company, best first, at most :data:`MAX_FEEDS`: the best source, and —
    when that is a feed and the site also links a press page — that page, as the fallback for a feed the gateway
    refuses (``not_html``) or that yields nothing."""
    ranked = _ranked(pages, company_domain)
    if not ranked:
        return []
    first = ranked[0]
    rest = ranked[1:]
    if first[1] == "feed":
        page = next((r for r in rest if r[1] == "page"), None)
        if page:
            return [first[0], page[0]][:MAX_FEEDS]
    return [url for url, _kind in [first, *rest]][:MAX_FEEDS]


def _discover(pages: list[FetchResult], company_domain: str) -> list[str]:
    """:func:`discover_feeds`, as the study runs it off the event loop."""
    return discover_feeds(pages, company_domain)


# ── keyword rules ────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Rules:
    order: tuple[str, ...]                             # the types as tried
    patterns: dict[str, re.Pattern[str]]               # type → its patterns; those of "expansion" are ``growth``
    growth: tuple[tuple[re.Pattern[str], bool], ...]   # one by one, for what each catches is looked at after the match;
                                                       # False: of a language that writes every noun with a capital
    unless: dict[str, re.Pattern[str]]                 # type → what takes it back, wherever it stands: "again", "for charity"
    months: dict[str, int]                             # month word (normalised) → month number
    people: re.Pattern[str]                            # a person-role word or an appointment/welcome/departure verb
    person: frozenset[str]                             # URL path segments of a page about a person
    adverse: re.Pattern[str]                           # a denial, a loss, a delay, a fire, a question opener: no announcement
    person_words: frozenset[str]                       # words a person page's short URL segment is made of
    person_fillers: frozenset[str]                     # words that may stand beside them ("meet-the-team")
    places: frozenset[str]                             # countries and cities (normalised): never a name
    towns: frozenset[str]                              # more of them, some of which are names, too ("Sofia")
    turned: tuple[re.Pattern[str], re.Pattern[str], re.Pattern[str]]   # what turns bad news around: before it, behind it, anywhere
    shut_for_now: re.Pattern[str]                      # a door shut over a holiday or for stock-taking
    labels: re.Pattern[str]                            # what a news page writes before a colon: "News", "Press release"
    speakers: re.Pattern[str]                          # who else says "we" after one: "Our customer", "Guest"
    no_name: frozenset[str]                            # words written with a capital that are no place and no company

    def a_place(self, name: str) -> bool:
        return name in self.places or name in self.towns or is_place(name)


def _compile(patterns: Iterable[str]) -> re.Pattern[str]:
    """The patterns as one, each from the start of a word or a number. One that finds something in an empty text is a broken
    table."""
    compiled = re.compile(r"(?<![^\W\d_])(?!(?<=\d)\d)(?:" + "|".join(f"(?:{p})" for p in patterns) + ")")
    if compiled.match("") or re.search(r"\{(?!\d+(?:,\d*)?\})", compiled.pattern):
        raise ValueError(f"newsroom rules: a pattern matches an empty text or holds a part's name, in {compiled.pattern[:90]!r}")
    return compiled


def _spelled_out(pattern: str, parts: dict[str, str]) -> str:
    """``pattern`` with each ``{part}`` it names written out, and each part those name; a name that ends in "s" is read as its
    own genitive too. A part nobody defined and a part that names itself are a broken table."""
    for _ in range(len(parts) + 1):
        written = re.sub(r"\{([A-Za-z_]+)\}", lambda m: f"(?:{parts[m[1]]})", pattern)
        if written == pattern:
            return re.sub(r"\b(?:(WE)|OUR)\b", lambda m: "WE(?:OUR)?" if m[1] else "(?:WE)?OUR", pattern)
        pattern = written
    raise ValueError("newsroom rules: a part names itself")


def _listed(key: str, value: object) -> list[str]:
    """``value`` as the list of texts it must be: a text in its place would be read letter by letter."""
    if not isinstance(value, list) or not value or not all(isinstance(v, str) and v.strip() for v in value):
        raise ValueError(f"newsroom rules: {key!r} must be a list of texts, and not empty")
    return value


def _once(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """A JSON object that names each of its keys once; of two, the first would be lost without a word."""
    if len(dict(pairs)) != len(pairs):
        raise ValueError(f"newsroom rules: a key is there twice, among {[key for key, _ in pairs][:12]}")
    return dict(pairs)


_SECTIONS = frozenset({f.name for f in fields(Rules)} - {"patterns", "growth", "person", "turned"} | {
    "_about", "rules", "parts", "person_segments", "bad_news_unless"})
_READING = threading.Lock()


def load_rules(path: Path = RULES_PATH) -> Rules:
    """The compiled rules table. Several companies are studied at once: the first of them compiles it (half a second), and the
    others wait for that instead of each doing it again."""
    with _READING:
        return _read_rules(path)


@lru_cache(maxsize=4)
def _read_rules(path: Path) -> Rules:
    """Compile the rules table; a type with no pattern, a type outside the vocabulary or a growth pattern that does not say
    WHO grew is a broken table."""
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_once)
    if data.keys() != _SECTIONS:
        raise ValueError(f"newsroom rules: a section is missing or unknown: {sorted(data.keys() ^ _SECTIONS)}")
    rules, unless, known = data["rules"], data["unless"], {*EVENT_TYPES, "report"}
    if set(data["order"]) != known - {"other"} or len(data["order"]) != len(set(data["order"])) or set(rules) != set(data["order"]):
        raise ValueError("newsroom rules: 'order' and 'rules' must name every event type once (and 'report')")
    if not {"expansion"} <= set(unless) <= set(rules) - {"bad_news", "report", "leadership"}:
        raise ValueError("newsroom rules: 'unless' must say what is no growth, and nothing of a type that is never taken back")
    parts = {lang: {part: words if isinstance(words, str) else "|".join(_listed(part, words)) for part, words in listed.items()}
             for lang, listed in data["parts"].items()}

    def by_language(key: str, patterns: dict[str, list[str]]) -> dict[str, list[str]]:
        """The patterns under ``key``, each written out in every language it is listed for ("sv no da")."""
        written: dict[str, list[str]] = {}
        for langs, listed in patterns.items():
            for lang in langs.split():
                if lang not in parts:
                    raise ValueError(f"newsroom rules: {key!r} has patterns for {lang!r}, a language without 'parts'")
                written.setdefault(lang, []).extend(_spelled_out(p, parts[lang]) for p in _listed(f"{key} {langs}", listed))
        if not written:
            raise ValueError(f"newsroom rules: {key!r} has no pattern")
        return written

    def spelled_out(key: str, patterns: dict[str, list[str]]) -> re.Pattern[str]:
        return _compile(dict.fromkeys(p for listed in by_language(key, patterns).values() for p in listed))

    for langs, patterns in rules["expansion"].items():
        if nobody := [p for p in patterns if not re.search(r"\{(?:we|us|our)\}|WE|OUR|US", p)]:
            raise ValueError(f"newsroom rules: a growth pattern ({langs}) does not name the company: {nobody[0]!r}")
    growth = tuple((_compile([p]), lang != "de") for lang, listed in by_language("expansion", rules["expansion"]).items() for p in listed)
    before, after, anywhere = (_compile(_listed(where, data["bad_news_unless"][where])) for where in ("before", "after", "anywhere"))
    months = {normalise(word): int(number) for number, words in data["months"].items() for word in _listed("months", words)}
    return Rules(
        order=tuple(data["order"]), growth=growth,
        patterns={kind: spelled_out(kind, listed) for kind, listed in rules.items() if kind != "expansion"},
        unless={kind: spelled_out(f"unless {kind}", patterns) for kind, patterns in unless.items()}, months=months,
        people=spelled_out("people", data["people"]), adverse=spelled_out("adverse", data["adverse"]),
        person=frozenset(s.casefold() for s in _listed("person_segments", data["person_segments"])),
        person_words=frozenset(_fold_segment(w) for w in _listed("person_words", data["person_words"])),
        person_fillers=frozenset(_fold_segment(w) for w in _listed("person_fillers", data["person_fillers"])),
        places=frozenset(normalise(c) for c in _listed("places", data["places"])),
        towns=frozenset(normalise(c) for c in _listed("towns", data["towns"])), turned=(before, after, anywhere),
        shut_for_now=spelled_out("shut_for_now", data["shut_for_now"]), labels=_compile(_listed("labels", data["labels"])),
        speakers=_compile(_listed("speakers", data["speakers"])),
        no_name=frozenset(normalise(w) for w in _listed("no_name", data["no_name"])) | months.keys())


# The company in a headline, written by where it stands: WE where it may be the one that acts, OUR for its genitive, US after
# a preposition ("a new office for Acme"). Private-use characters until the text is normalised (``_clean_text`` lets none
# through), capitals after that (a normalised text has none). A name that ends in "s" is its own genitive: WE or OUR.
_WE, _OUR, _US, _WE_OR_OUR = "\ue000", "\ue001", "\ue002", "\ue003"
_COMPANY = str.maketrans({_WE: "WE", _OUR: "OUR", _US: "US", _WE_OR_OUR: "WEOUR"})
_OURSELVES = r"(?:we|we're|we've|our|vi|vår|vårt|våra|våre|vores|wir|unser(?:e[rnms]?)?|nous|notre|nos|me|meidän)"
_SAYS_WHO = re.compile(rf"WE|OUR|US|\b{_OURSELVES}\b|[aeiouyäö]mme\b")       # Finnish says "we" with the verb: "kasvamme"
_NAME_WORD = re.compile(r"[^\W_]+")
_NAME_JOINT = re.compile(r"[\s.,&+/'’(-]{1,3}")           # what stands between two words of one name: "Acme AB (publ)"
_GENITIVE_MARK = re.compile(r"['’:](?:s|n)(?![^\W_])|['’](?![^\W_])")
_GENITIVE_END = re.compile(r"(?:s|i?n|ll[aäe])$")        # "Acmes", and Finnish "Acmen", "Acmella on", "Acmelle"
_GROUP_END = re.compile(r"(?:koncernen|gruppen|konsernet)$")             # "Acmekoncernen" is Acme
_QUOTED_NAME = re.compile(f"[\"'“”„«»‹›‘‚(\\[] ?([{_WE}-{_WE_OR_OUR}]) ?[\"'“”»«›‹’‘)\\]]")
_AND = frozenset("och og and und et ja".split())
_JOINING = _AND | frozenset("the of för for le la les".split())
_BEYOND_THE_NAME = (_DROPPED | _AFTER_THE_BRAND | namesafe.LEGAL_FORMS | frozenset(
    "uk usa deutschland france gruppe groupe konsern konsernet koncern co company a s".split())) - _JOINING
_FORMS_THAT_ARE_WORDS = frozenset("a s as sa se ou spa limited".split())  # "se dote", "as": the form is written with a capital
# trades that lead a name in the languages ``htmltext._GENERIC`` does not know: "Autohaus Krüger" is Krüger
_WORKS = _GENERIC | frozenset(
    "autohaus bäckerei metzgerei schreinerei tischlerei werkstatt elektrotechnik fabrik fabriken boulangerie menuiserie imprimerie fonderie "
    "ateliers usine société groupe etablissements établissements ets entreprise transports engineering tømrer murer smedje byggeri "
    "åkeri rakennus kuljetus autoliike konditori bageri bakeri".split())
_TRADES = _WORKS | frozenset("gasthof gasthaus hotel hotell restaurant restaurang café cafe garage boutique atelier maison butik".split())
_ARTICLES = frozenset("the la le les l die der das den dem".split())
_PREPOSITIONS = frozenset(
    "of by behind from with for to at in on near against via about over inside into after than that "
    "av till til hos från fra med bakom bak bag för mot mod på åt i under över af ved vid "
    "von vom bei beim mit für hinter zu zum zur an durch gegen neben de d du des chez avec pour par contre sur".split())
# a word with a capital before the name is part of another one ("Anna Smith", "Café Nord"), unless it only opens the headline
_OPENERS = _PREPOSITIONS | _ARTICLES | _JOINING | _WORKS | frozenset(
    "nu nå now today idag heute jetzt nun nyt tänään hier ici her here da så so thus how why what when where as if when before once "
    "när när då om wenn wie warum wo hvordan hvorfor når hvor hur varför kun miten miksi comment pourquoi quand dass que att at "
    "welcome willkommen välkommen velkommen tervetuloa bienvenue new nya nye neue swedish norwegian danish finnish german french "
    "svenska norska danska finska svenske norske danske finske deutsche team firma firman familjeföretaget familienunternehmen "
    "unternehmen företaget bolaget selskapet virksomheden koncernen konzern group gruppe société groupe entreprise company".split())


@lru_cache(maxsize=256)
def _own_words(name: str, own_site: bool) -> tuple[tuple[frozenset[str], ...], frozenset[str]]:
    """The words that together say which company ``name`` is (as :func:`names_company` reads it), and every word that may
    stand among them. On the company's own site the first of those words says it too, where a headline has no more: not a
    town's, which is in the news for itself ("Uppsala växer" is not Uppsala Bygg AB)."""
    is_a_place = load_rules().a_place
    written, telling = _NAME_WORD.findall(normalise(name)), [w for w in _name_words(name) if w not in _JOINING]
    said = [w for w in telling if len(w) >= 3 and w not in _TRADES and not w.isdigit()]
    own = frozenset(written) | _BEYOND_THE_NAME
    if all(is_a_place(w) for w in said):              # towns and trades: all of it ("Uppsala Bygg", "3 Step"), or as registered
        registered = written[:-1] if len(written) > 2 and written[-1] in namesafe.LEGAL_FORMS else written
        on_its_own = own_site and len(telling) == 1 and not said and not telling[0].isdigit()          # Fabriken AB: "Fabriken"
        said = telling if len(telling) > 1 or on_its_own else registered
        return (frozenset(said),) if said else (), own
    whole = telling if len(telling) > 1 and len(telling[0]) < 3 else said[:2]
    needs = [whole] + ([said[:1], said[1:2] if said[0] in namesafe.LEGAL_FORMS else []] if own_site else [])     # "SARL Martin"
    return tuple(dict.fromkeys(frozenset(some) for some in needs if some and not is_a_place(some[0]) or some is whole)), own


def _as_we(title: str, name: str, domain: str = "", own_site: bool = False) -> str:
    """The headline normalised, with the company written WE, OUR or US. What a name is made of says nothing about the news
    ("Nu bjuder Lunds Bageri in till bokcirkel"), and who did what is read from where the company stands."""
    text = re.sub(rf"(?<![\w.-]){re.escape(domain)}(?![\w-])", _WE, title, flags=re.I) if domain else title
    needs, own = _own_words(name, own_site)
    for need in needs:                               # the longest first, then the short name in what is left of the headline
        text = _marked(text, name, need, own)
    text = normalise(_QUOTED_NAME.sub(r"\1", text)).translate(_COMPANY)
    said = re.sub(r" [|·-] (?:WE(?:OUR)?|US)$", "", text)                         # a page's title: "We are moving | Acme"
    return said if _SAYS_WHO.search(said) else text


def _marked(text: str, name: str, need: frozenset[str], own: frozenset[str]) -> str:
    """``text`` with a sign for each run of ``own`` words that holds all of ``need``."""
    # A name is written with a capital, or "Fabriken stänger fabriken" would close nothing. Not where the headline has none
    # at all, nor a word that the company itself writes small: it does so, too, where the headline begins ("fieldly öppnar")
    shouted, loud = not any(c.isupper() for c in text), not any(c.islower() for c in text)
    named = _NAME_WORD.findall(name)
    ours = {normalise(w) for w in named}
    small = _BEYOND_THE_NAME - _FORMS_THAT_ARE_WORDS | _JOINING | {normalise(w) for w in named if w[0].islower()}
    words = [(m, normalise(m[0])) for m in _NAME_WORD.finditer(text)]

    def stem(at: int) -> str:
        """The word of the name that the ``at``-th of the headline is, its genitive ending off; "" for one of something else."""
        written, word = words[at][0][0], words[at][1]
        if word not in own and word not in _AND:     # "Ross & Co" is "Ross and Co", too
            if word.endswith("sen") and word[:-3] + "nen" in ours:       # Finnish: "Mäkisen" is Mäkinen's
                word = word[:-3] + "nen"
            word = (_GROUP_END if _GROUP_END.search(word) else _GENITIVE_END).sub("", word) if word not in ours else word
            if len(word) < 3 or word not in ours:
                return ""
        return word if shouted or word in small or at == 0 or not written[0].islower() else ""

    def of_another_name(at: int) -> bool:
        """Does the ``at``-th word go on from a name that is not the company's: "Anna Smith", "Jones & Smith"?"""
        joint = _NAME_JOINT.fullmatch(text, words[at - 1][0].end(), words[at][0].start()) if at and not loud else None
        if not joint or "," in joint[0] or "." in joint[0]:
            return False
        if words[at - 1][1] in _AND and at > 1:
            at -= 1
        return words[at - 1][0][0][0].isupper() and words[at - 1][1] not in _OPENERS

    out, last, i = "", 0, 0
    while i < len(words):
        end = i
        while end < len(words) and stem(end) and (
                end == i or _NAME_JOINT.fullmatch(text, words[end - 1][0].end(), words[end][0].start())):
            end += 1
        first, stop, i = i, end, max(end, i + 1)
        while first < stop and words[first][1] in _JOINING:
            first += 1
        while first < stop and words[stop - 1][1] in _JOINING:
            stop -= 1
        if first == stop or not need <= {stem(at) for at in range(first, stop)} or of_another_name(first):
            continue
        begins, (ends, tail) = words[first][0], words[stop - 1]
        mark = _GENITIVE_MARK.match(text, ends.end())
        if mark and len(mark[0]) == 1 and text[:begins.start()].endswith(("'", "‘", "‚")):
            mark = None                              # a quotation mark that closes: ‘Acme’
        before = [w for _, w in words[max(0, first - 2):first]]
        while before and before[-1] in _ARTICLES:
            before.pop()
        token = (_OUR if mark or tail not in own and not _GROUP_END.search(tail) else _US if before and before[-1] in _PREPOSITIONS
                 else _WE_OR_OUR if tail.endswith("s") and tail in ours else _WE)
        out += text[last:begins.start()] + token
        last = mark.end() if mark else ends.end()
        if "(" in text[begins.start():last] and text.startswith(")", last) or len(tail) <= 4 and text.startswith(". ", last):
            last += 1                                # "Acme AB (publ)", "Ek & Co. öppnar"
    return out + text[last:]


_EDGES = " .,;:!?()[]\"'’”“-–"
_IN_FRONT = re.compile(r"^(?:\W*\d{1,4}[./-]\d{1,2}[./-]\d{1,4}\b[.:,]?(?: [-–|])?)?[^\w\"'“”„«»‹›‘‚(\[£$€+-]*")      # a date, an emoji
_BEHIND = re.compile(r"[^\w\"'“”„«»‹›‘’)\]%£$€.!?…+-]+$")
_PART_END = re.compile(r"[:;,|.!?](?= |$)| - ")
_SENTENCE_END = re.compile(r"[?!|]|\.(?= |$)| - ")
_FIRST_PERSON_AFTER_A_LABEL = re.compile(rf"^([^:|]{{2,60}}?) ?: ?\W?{_OURSELVES}\b")
_A_YEAR = re.compile(                                     # a year, and no number of square metres or of jobs
    r"(?:(?<![^\W_])(?:in|i|im|en|år|anno|vuonna|from|från|fra|seit|depuis|since|sedan|siden) "
    r"|^(?=\d{4} (?:öppna|åpne|åbne|eröffne|gründe|haben|hat|war|wurde|open|we|vi|wir|nous|start|began|flytt|etabler|grunda|ouvr|avasi)))"
    r"((?:19|20)\d\d)(?![\w]|[.,]\d)(?! ?(?:kvm|m2|m²|qm|sqm|square|kvadrat|quadrat|neli))")
_OLD_NEWS_YEARS = 2
_AT_THE_COMPANY = re.compile(r"^\W*(?:(?:\S+ )?(?:WE|OUR|US)\b\W*)?")       # "Lay-offs at Acme averted"


def _asks(text: str, at: int) -> bool:
    """Does the sentence that holds position ``at`` end in a question mark?"""
    end = _SENTENCE_END.search(text, at)
    return end is not None and end[0] == "?"


def _bad_news(text: str, rules: Rules) -> bool:
    """Does the headline tell of the company's own bad news? A word that turns it around stands before it, in the same part of
    the headline ("avoids lay-offs"), or right behind it; "to cut 50 jobs to save £2m" saves nobody."""
    before, after, anywhere = rules.turned
    return not anywhere.search(text) and any(
        not (_asks(text, m.end()) or before.search(_PART_END.split(text[:m.start()])[-1])
             or after.match(_AT_THE_COMPANY.sub("", text[m.end():])))
        for m in rules.patterns["bad_news"].finditer(text))


def _grew(text: str, title: str, name: str, rules: Rules) -> bool:
    """Does the headline say that THE COMPANY grew: opened, built, moved to something larger, hired a number, bought another
    company, went into a new market? ``text``: as :func:`_as_we` writes it. Each pattern names the company, "we" or "our" as
    the one that did it or whose it is (the loader sees to that), so somebody else's growth on its news page is not its own.
    A wrong reason to call is worse than a missed one: a place or a bought company that no list knows must be written with a
    capital where a capital says something, and be no month, standard or trade fair (``no_name``)."""
    today = datetime.now(timezone.utc).year
    if rules.unless["expansion"].search(text) or any(int(m[1]) < today - _OLD_NEWS_YEARS for m in _A_YEAR.finditer(text)):
        return False
    words = [w for w in (w.strip(_EDGES) for w in re.split(r"[\s'’]+", title)) if w]
    capitals = {normalise(w) for w in words if w[0].isupper()}
    ours = {normalise(w) for w in _NAME_WORD.findall(name)}
    other = [(w[0].isupper(), folded) for w in words[1:] for folded in [normalise(w)]     # those that a sentence writes small
             if w[0].isalpha() and folded not in _PREPOSITIONS | _ARTICLES | _AND | ours and _GENITIVE_END.sub("", folded) not in ours]

    def named(group: str, what: str, capital_tells: bool) -> bool:
        what = what.strip(_EDGES)
        several = what.split(" ")
        rest = [large for large, w in other if w not in several]
        capital_tells = capital_tells and not (rest and all(rest))             # "Acme Grows Into Its New Role", "ACME WÄCHST"
        if group == "country":
            return rules.a_place(what) or rules.a_place(several[0])
        if group == "place" and rules.a_place(what):
            return True
        return capital_tells and all(
            w in capitals and w.split("-")[0] not in rules.no_name and not any(c.isdigit() for c in w)
            or group == "place" and rules.a_place(w) for w in several)

    if label := _FIRST_PERSON_AFTER_A_LABEL.match(text):  # "Tesco: we're opening a new store" is Tesco's
        who = label[1]
        if rules.speakers.search(who) or named("firm", who, True) and not (
                rules.labels.search(who) or re.search("WE|OUR|US", who) or rules.a_place(who)):
            return False
    return any(all(named(group, what, capital_tells) for group, what in m.groupdict().items() if what)
               for pattern, capital_tells in rules.growth for m in pattern.finditer(text) if not _asks(text, m.end()))


def classify(title: str, name: str = "", domain: str = "", *, own_site: bool = False) -> EventType:
    """The event a headline announces, by Phiuto's keyword rules; ``"other"`` when none applies. Bad news is tried first
    (:func:`_bad_news`), then an appointment, so a headline that is about a person is typed ``leadership`` whatever else it
    says. After it and the formal reports, a denial, a loss, a delay, a question ("How to …") and a door shut for the holidays
    are no announcement of the event they name: ``other`` (review round 2, NR-P4). ``name`` and ``domain``: the company's, for
    only its own growth is news of growth (:func:`_grew`); ``own_site``: the headline stands on its website, where the first
    telling word of its name is enough."""
    clean = _BEHIND.sub("", _IN_FRONT.sub("", _clean_text(title)))
    text = _as_we(clean, name, domain, own_site)[:MAX_TITLE_CHARS]      # one sign may be many letters once it is normalised
    if not text:
        return "other"
    rules = load_rules()
    for_good = rules.shut_for_now.sub(" ", text)
    announces = for_good == text and not rules.adverse.search(text)
    for kind in rules.order:
        if kind == "bad_news":
            found = _bad_news(for_good, rules)
        elif kind in ("report", "leadership"):
            found = rules.patterns[kind].search(text) is not None
        elif kind == "expansion":
            found = announces and _grew(text, clean, name, rules)
        else:
            found = (announces and any(not _asks(text, m.end()) for m in rules.patterns[kind].finditer(text))
                     and not (kind in rules.unless and rules.unless[kind].search(text)))
        if found:
            return "other" if kind == "report" else kind  # type: ignore[return-value]
    return "other"


def classify_reported(quote: str, summary: str, name: str, domain: str, *, own_site: bool) -> EventType:
    """The event of a page that a search found: typed from its own words. The summary, a model's, can only take a reason
    away (bad news in either is bad news) or say whom a paper means by half of the name, or by "we": "Hedin öppnar ny
    bilhall" is news of Hedin Bil where the summary says that Hedin Bil opens one."""
    event, told = classify(quote, name, domain, own_site=own_site), classify(summary, name, domain)
    if "bad_news" in (event, told):
        return "bad_news"
    if event == "expansion" != told and not own_site and not re.search("WE|OUR|US", _as_we(_clean_text(quote), name, domain)):
        return "other"
    return told if event == "other" and told == classify(quote, name, domain, own_site=True) else event


def weigh_event(sig: Signal, event: EventType) -> None:
    """Bad news, and news of no known kind, is shown and is never a reason to get in touch (:data:`_NO_REASON`)."""
    if event in _NO_REASON:
        sig.strength, sig.strength_label = 0.0, "weak"


def _about_a_person(title: str) -> bool:
    """Does the headline carry a person-role word (CEO, vd, toimitusjohtaja, Geschäftsführer …) or an
    appointment, welcome or departure verb? A visitor's scout drops it whatever it was typed: keyword typing misses
    phrasings, and a missed appointment would publish the appointee's name (review round 1, NR-1)."""
    text = normalise(_clean_text(title))
    return bool(text) and load_rules().people.search(text) is not None


def signal_type(event: str, *, visitor: bool) -> SignalType | None:
    """The closed signal vocabulary for an event type; ``None`` for an appointment in a visitor's scout."""
    if event == "leadership" and visitor:
        return None
    return _TO_SIGNAL.get(event, "news_mention")


# ── dates ────────────────────────────────────────────────────────────────────

_ISO_START = re.compile(r"^\d{4}-\d{2}-\d{2}")
_D_ISO = re.compile(r"(?<!\d)(20\d\d)-(\d{1,2})-(\d{1,2})(?!\d)")
_D_DMY = re.compile(r"(?<![\d.])(\d{1,2})[./](\d{1,2})[./](20\d\d)(?!\d)")
_D_DAY_MONTH = re.compile(r"(?<!\d)(\d{1,2})\.?\s+([^\W\d_]{3,12})\.?,?\s+(20\d\d)(?!\d)")
_D_MONTH_DAY = re.compile(r"(?<![^\W\d_])([^\W\d_]{3,12})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(20\d\d)(?!\d)")
_URL_DATE = re.compile(r"/(20\d\d)/(\d{1,2})/(\d{1,2})(?:/|$)")
_PRINTED_YEAR = re.compile(r"(?<![\d:+-])(\d{3,4})(?![\d:])")


def _valid(year: int, month: int, day: int) -> date | None:
    try:
        found = date(year, month, day)
    except (ValueError, OverflowError):
        return None
    return found if 2000 <= found.year <= 2100 else None


def _text_date(text: str) -> date | None:
    """The first date printed in a text: ISO, day-month-year with dots or slashes (European order), or with a month
    word in any of the seven languages."""
    text = (text or "")[:MAX_CARD_CHARS]
    months = load_rules().months
    found: list[tuple[int, date]] = []
    for m in _D_ISO.finditer(text):
        d = _valid(int(m[1]), int(m[2]), int(m[3]))
        if d:
            found.append((m.start(), d))
            break
    for m in _D_DMY.finditer(text):
        day, month = int(m[1]), int(m[2])
        d = _valid(int(m[3]), month, day) or (_valid(int(m[3]), day, month) if month > 12 else None)
        if d:
            found.append((m.start(), d))
            break
    for m in _D_DAY_MONTH.finditer(text):
        month = months.get(normalise(m[2]))
        d = _valid(int(m[3]), month, int(m[1])) if month else None
        if d:
            found.append((m.start(), d))
            break
    for m in _D_MONTH_DAY.finditer(text):
        month = months.get(normalise(m[1]))
        d = _valid(int(m[3]), month, int(m[2])) if month else None
        if d:
            found.append((m.start(), d))
            break
    return min(found)[1] if found else None


def _parse_date(raw: str) -> date | None:
    """A feed's date (RFC 822, ISO 8601 with or without a zone, or a printed date) as the calendar day the source
    wrote (in its own offset); ``None`` for anything that does not parse or falls outside 2000–2100 — never an
    exception."""
    try:
        return _parse_date_unguarded(raw)
    except (OverflowError, ValueError, TypeError, IndexError, AttributeError):
        return None


def _parse_date_unguarded(raw: str) -> date | None:
    raw = (raw or "").strip()[:80]
    if not raw:
        return None
    moment: datetime | None = None
    if _ISO_START.match(raw):
        value = raw.replace("Z", "+00:00").replace("z", "+00:00")
        try:
            moment = datetime.fromisoformat(value)
        except ValueError:
            try:
                moment = datetime.fromisoformat(value[:10])
            except ValueError:
                return None
    else:
        try:
            moment = parsedate_to_datetime(raw)
        except (TypeError, ValueError, IndexError, OverflowError):
            return _text_date(raw)
        printed = _PRINTED_YEAR.search(raw)
        if printed and abs(int(printed[1]) - moment.year) > 1:
            return None                     # "01 Jan 0001" is a placeholder, not 2001
    # The calendar date as the source wrote it, in its own offset: a CMS that stamps a date-only field as local midnight
    # ("00:00:00 +0200") published on THAT day, not on the UTC day before (review round 2, NR2-7).
    return _valid(moment.year, moment.month, moment.day)


# ── feeds ────────────────────────────────────────────────────────────────────

_XML_DECL = re.compile(r"^\s*<\?xml[^>]{0,200}\?>")
_ENTITY_DECL = re.compile(r"<!ENTITY", re.I)
_MARKUP_START = re.compile(r"<!\[CDATA\[|<!--|<!ENTITY", re.I)
# A document type with no internal subset (RSS 0.91's Netscape DTD): dropped before parsing, because libxml2 refuses
# the whole document when it may not fetch the DTD — and nothing here needs one. An internal subset is left in place;
# one that declares an entity was refused above, and any other is whatever libxml2 makes of it without loading.
_EXTERNAL_DOCTYPE = re.compile(r"<!DOCTYPE\s[^\[\]<>]{0,500}>", re.I)
# An HTML named reference (&nbsp; &ouml; &ndash;) that XML does not declare: made numeric before parsing, so one
# of them in a hand-rolled feed does not sink it (review round 1, NR-ROB-5 / NR-8 set B). Each maps to one or two
# code points: nothing expands.
_ENTITY_REF = re.compile(r"&([A-Za-z][A-Za-z0-9]{0,31});")
_XML_NAMED = frozenset({"amp", "lt", "gt", "quot", "apos"})
_RSS1_NS = {"", "http://purl.org/rss/1.0/", "http://my.netscape.com/rdf/simple/0.9/", "http://backend.userland.com/rss2"}
_ATOM_NS = "http://www.w3.org/2005/Atom"


def _xml_parser() -> etree.XMLParser:
    return etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False, recover=False,
                           dtd_validation=False, remove_comments=True, remove_pis=True, collect_ids=False)


def _exceeds(text: str, limit: int) -> bool:
    """More than ``limit`` UTF-8 bytes, measured without a second full copy (as the gateway does)."""
    if len(text) > limit:
        return True
    total = 0
    for start in range(0, len(text), 65536):
        total += len(text[start:start + 65536].encode("utf-8", "ignore"))
        if total > limit:
            return True
    return False


_FEED_DOCTYPE = re.compile(r"<!doctype\s+(?:rss|rdf:rdf|rdf|feed)\b")


def _looks_like_xml(text: str) -> bool:
    head = text.lstrip("\ufeff \t\r\n")[:1024].lower()
    return head.startswith(("<?xml", "<rss", "<feed", "<rdf:rdf")) or (
        head.startswith("<!--") and any(t in head for t in ("<rss", "<feed", "<rdf:rdf"))) or (
        _FEED_DOCTYPE.match(head) is not None)         # RSS 0.91 written without an XML prolog


def _declares_entities(text: str) -> bool:
    """Does the document declare an entity (XXE, billion laughs)? ``<!ENTITY`` inside CDATA or a comment is text —
    a security blog's post body — and is skipped, in one linear pass."""
    if _ENTITY_DECL.search(text) is None:
        return False
    at = 0
    while True:
        m = _MARKUP_START.search(text, at)
        if m is None:
            return False
        token = m.group(0)
        if token[2:].upper().startswith("ENTITY"):
            return True
        end = text.find("]]>" if token.startswith("<![") else "-->", m.end())
        if end < 0:
            return False              # unterminated: the rest is inside it, and the parser refuses the document
        at = end + 3


def _numeric_entities(text: str) -> str:
    def numeric(m: re.Match[str]) -> str:
        name = m.group(1)
        if name in _XML_NAMED:
            return m.group(0)
        chars = _HTML5.get(name + ";")
        return "".join(f"&#x{ord(c):X};" for c in chars) if chars else ""
    return _ENTITY_REF.sub(numeric, text)


def _local(tag: Any) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _ns(tag: Any) -> str:
    return tag[1:tag.index("}")] if isinstance(tag, str) and tag.startswith("{") and "}" in tag else ""


def _index(el: Any, limit: int) -> dict[str, list[Any]]:
    """The first ``limit`` element children of ``el``, by local name — one pass, however wide ``el`` is."""
    out: dict[str, list[Any]] = {}
    for child in islice(el, limit):
        name = _local(child.tag)
        if name:
            out.setdefault(name, []).append(child)
    return out


def _text_of(el: Any | None, limit: int = MAX_TITLE_CHARS * 4) -> str:
    if el is None:
        return ""
    parts: list[str] = []
    size = 0
    for piece in el.itertext():
        parts.append(piece)
        size += len(piece)
        if size > limit:
            break
    return "".join(parts)[:limit]


def _parse_xml(text: str, base_url: str, max_bytes: int) -> Any | None:
    if not text or _exceeds(text, max_bytes) or _declares_entities(text):
        return None                      # oversized, or a document that declares entities (XXE, billion laughs)
    text = _EXTERNAL_DOCTYPE.sub("", _XML_DECL.sub("", text.lstrip("\ufeff"), count=1), count=1)
    try:
        return etree.fromstring(_numeric_entities(text), _xml_parser(), base_url=base_url or None)
    except (etree.XMLSyntaxError, ValueError):
        return None


def _rss_link(idx: dict[str, list[Any]]) -> str:
    link = next((c for c in idx.get("link", ()) if _ns(c.tag) in _RSS1_NS), None)
    return _text_of(link, MAX_URL_CHARS * 2).strip()


def _atom_link(idx: dict[str, list[Any]], base: str) -> str:
    for link in idx.get("link", ()):
        rel = (link.get("rel") or "alternate").strip().lower()
        kind = (link.get("type") or "text/html").strip().lower()
        if rel == "alternate" and ("html" in kind) and link.get("href"):
            return urljoin(link.base or base, link.get("href", ""))
    return ""


_DC_NS = frozenset({"http://purl.org/dc/elements/1.1/", "http://purl.org/dc/terms/"})
_ATOM_OR_RSS_NS = frozenset({_ATOM_NS}) | frozenset(_RSS1_NS)


def _pick(idx: dict[str, list[Any]], name: str, namespaces: frozenset[str] | set[str]) -> Any | None:
    """The first child called ``name`` that is in one of ``namespaces`` — ``<media:title>``, ``<itunes:title>`` and
    ``<x:date>`` are other vocabularies' fields, never the item's headline or date (review round 2, NR-P9)."""
    return next((c for c in idx.get(name, ()) if _ns(c.tag) in namespaces), None)


def _first_date(idx: dict[str, list[Any]], specs: tuple[tuple[str, frozenset[str] | set[str]], ...]) -> tuple[str, str]:
    """``(YYYY-MM-DD, the text it was read from)`` of the first date field that parses, or ``("", "")``."""
    for name, namespaces in specs:
        for child in idx.get(name, ()):
            if _ns(child.tag) not in namespaces:
                continue
            raw = _text_of(child, 200).strip()
            found = _parse_date(raw)
            if found:
                return found.isoformat(), raw
    return "", ""


_ONE_TIMESTAMP = 3      # this many items sharing one exact time of day is a build time, not a publication time
_MIDNIGHT = re.compile(r"(?<![\d:])00:00(?::00)?(?![\d:])")


def _shared_stamp(stamps: list[str]) -> frozenset[str]:
    """The exact timestamps (with a time of day other than midnight) that at least three of the items share AND that
    at least half of the dated items share: a CMS that stamps every item with its build or import time (review round
    2, NR2-9). A date alone, or local midnight, is what a CMS prints for a date-only field, so several releases on one
    day pass; so do three releases scheduled for the same second of a busy morning, among many others."""
    dated = [raw for raw in stamps if raw]
    counts: dict[str, int] = {}
    for raw in dated:
        if ":" in raw and not _MIDNIGHT.search(raw):
            counts[raw] = counts.get(raw, 0) + 1
    return frozenset(raw for raw, n in counts.items() if n >= _ONE_TIMESTAMP and n * 2 >= len(dated))


def _collect(rows: list[tuple[str, str, str]], scope: _Scope, max_items: int, stats: _Stats) -> list[FeedItem]:
    """FeedItems from the ``(title, link, date)`` rows a feed's entries gave."""
    items: list[FeedItem] = []
    seen: set[str] = set()
    considered = comments = 0
    for title_raw, link_raw, published in rows:
        considered += 1
        if _COMMENT_FRAGMENT.search(link_raw or ""):
            comments += 1                   # a link to "#comment-12": this feed lists comments, not releases
        title, link = _clean_text(title_raw), _item_url(link_raw)
        if len(title) < 3 or not _in_scope(link, scope):
            continue
        if _GARBLED in title:
            stats.garbled += 1
            continue
        key = link.casefold()
        title_key = normalise(title) + "|" + published
        if key in seen or title_key in seen:
            continue
        seen.update((key, title_key))
        items.append(_viewed(title, link, published, _clean_text(title_raw, exotic=True)))
        if len(items) >= max_items:
            break
    if considered and comments * 2 >= considered:
        return []
    return items


# Publication dates only: Atom's required <updated> (and "modified") is the last edit, so an old release someone
# touched would read as fresh news (review round 1, NR-6 set B). An item with no publication date is undated.
_ATOM_DATES = (("published", frozenset({_ATOM_NS})), ("issued", frozenset({_ATOM_NS}) | _DC_NS))
_RSS_DATES = (("pubDate", frozenset(_RSS1_NS)), ("date", _DC_NS),
              ("published", _ATOM_OR_RSS_NS), ("issued", _ATOM_OR_RSS_NS | _DC_NS))
_TITLE_NS = {"rss": frozenset(_RSS1_NS), "rdf": frozenset(_RSS1_NS), "atom": frozenset({_ATOM_NS})}


def _read_feed_tree(root: Any, feed_url: str, scope: _Scope, max_items: int, stats: _Stats,
                    company_domain: str = "") -> tuple[str, list[FeedItem], str]:
    """``(format, items, newsroom page)`` from a parsed feed; ``("", [], "")`` for any other document."""
    kind = _local(root.tag).casefold()
    top = _index(root, MAX_CHANNEL_CHILDREN)
    channel_title = None
    if kind == "rss":
        channel = next(iter(top.get("channel", ())), None)
        if channel is None:
            return "", [], ""
        body = _index(channel, MAX_CHANNEL_CHILDREN)
        home, entries, fmt = _rss_link(body), body.get("item", []), "rss"
        channel_title = _pick(body, "title", _TITLE_NS["rss"])
    elif kind == "rdf":
        channel = next(iter(top.get("channel", ())), None)
        head = _index(channel, MAX_ENTRY_CHILDREN) if channel is not None else {}
        home = _rss_link(head) if channel is not None else ""
        entries, fmt = top.get("item", []), "rdf"
        channel_title = _pick(head, "title", _TITLE_NS["rdf"])
    elif kind == "feed" and _ns(root.tag) == _ATOM_NS:
        home, entries, fmt = _atom_link(top, feed_url), top.get("entry", []), "atom"
        channel_title = _pick(top, "title", _TITLE_NS["atom"])
    else:
        return "", [], ""
    if _COMMENTS.search(_text_of(channel_title, 300)):
        return "", [], ""                        # "Comments on: …" in the site's own language: not the newsroom
    home = _clean_url(home, feed_url)
    if scope.kind == "mynewsdesk":
        room = _mnd_newsroom(home) if home else ""      # the channel link names the newsroom; items must be in it
        if room and not scope.prefix:
            if company_domain and not _mnd_names_company(room, _norm_domain(company_domain)):
                stats.foreign_room = True               # the feed a page declared is another company's newsroom
                return "", [], ""
            scope = _Scope("mynewsdesk", prefix=urlsplit(room).path.casefold() + "/")
        home = room if room and urlsplit(room).path.casefold() + "/" == scope.prefix else ""
    elif home and not _in_scope(home, scope):
        home = ""
    title_ns = _TITLE_NS[fmt]
    date_specs = _ATOM_DATES if fmt == "atom" else _RSS_DATES

    def read(entry: Any) -> tuple[str, str, str, str]:
        idx = _index(entry, MAX_ENTRY_CHILDREN)
        title = _pick(idx, "title", title_ns)
        published, stamp = _first_date(idx, date_specs)
        if fmt == "atom":
            return _text_of(title), _atom_link(idx, feed_url), published, stamp
        raw_link = _rss_link(idx)
        link = urljoin(feed_url, raw_link) if raw_link else ""
        if not link:
            guid = next(iter(idx.get("guid", ())), None)
            if guid is not None and (guid.get("isPermaLink") or "true").strip().lower() != "false":
                link = _text_of(guid, MAX_URL_CHARS * 2).strip()
        return _text_of(title), link, published, stamp

    read_rows: list[tuple[str, str, str, str]] = []
    for entry in entries[: max_items * 2]:
        try:
            read_rows.append(read(entry))
        except (ValueError, TypeError, OverflowError, AttributeError):
            continue                         # one malformed entry is skipped, never the whole feed
    # one build time stamped on many of the COMPANY's items dates none of them (an entry of another room is not counted)
    build_times = _shared_stamp([stamp for _t, link, _p, stamp in read_rows if _in_scope(_item_url(link), scope)])
    rows = [(title, link, "" if stamp in build_times else published) for title, link, published, stamp in read_rows]
    return fmt, _collect(rows, scope, max_items, stats), home


def parse_feed(text: str, feed_url: str, *, company_domain: str = "", max_items: int = MAX_ITEMS,
               max_bytes: int = MAX_BYTES) -> list[FeedItem]:
    """Items of an RSS 2.0, Atom or RSS 1.0 feed — title, link and date only — whose links stay on the company's
    site (``company_domain``, or the feed's own registrable domain when none is given) or in its own newsroom on the
    newsroom host. A feed that is oversized, declares entities, is malformed or is some other XML document yields
    nothing; nothing raises. ``FeedItem.title`` is RAW: never display it (see :class:`FeedItem`)."""
    try:
        return _parse_feed(text, feed_url, company_domain, max_items, max_bytes, _Stats())[1]
    except Exception as exc:            # the contract is "every failure is nothing"
        log.info("newsroom feed parse skipped: %s", type(exc).__name__)
        return []


def _parse_feed(text: str, feed_url: str, company_domain: str, max_items: int, max_bytes: int,
                stats: _Stats) -> tuple[str, list[FeedItem], str]:
    scope = _scope_for(feed_url, company_domain)
    if scope is None or not _looks_like_xml(text or ""):
        return "", [], ""
    root = _parse_xml(text, feed_url, max_bytes)
    if root is None:
        return "", [], ""
    return _read_feed_tree(root, feed_url, scope, max_items, stats, company_domain)


# ── press list pages (the fallback) ──────────────────────────────────────────

# Page chrome, dropped before any link is read. A <form> goes only when it holds no content: ASP.NET WebForms and
# EPiServer wrap the whole page in one (review round 1, NR-9 set B).
_CHROME_XPATH = ("//script|//style|//noscript|//template|//nav|//aside|//select|//button|//svg|//iframe"
                 "|//form[not(.//main or .//article or .//time or .//h1 or .//h2 or .//h3)]"
                 "|//header[not(ancestor::article)]|//footer[not(ancestor::article)]")
_LINK_LABELS = frozenset({
    "read more", "read", "more", "continue reading", "learn more", "more info", "details", "las mer", "läs mer",
    "läs hela", "läs", "mer", "les mer", "læs mere", "læs mer", "lue lisää", "lue lisaa", "weiterlesen", "mehr lesen",
    "mehr", "lire la suite", "en savoir plus", "lire plus", "suite"})
_ARCHIVE_SEGMENTS = frozenset({"page", "sida", "sivu", "seite", "category", "categories", "kategori", "kategorie",
                               "tag", "tags", "taggar", "etikett", "archive", "arkiv", "search", "sok", "sök",
                               "feed", "rss", "wp-login.php", "login"})
_MIN_TITLE = 12
_HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")
_BLOCKS = frozenset({"div", "p", "section", "article", "ul", "ol", "li", "dl", "dt", "dd", "table", "header",
                     "footer", "blockquote", *_HEADINGS})
# Inside a link, what is never the headline: a byline, an excerpt, a date, a label, a picture and its caption.
_NEVER_TITLE_TAGS = frozenset({"time", "img", "picture", "figure", "figcaption", "small", "cite", "address"})
_NOT_TITLE_WORDS = frozenset({
    "author", "authors", "byline", "writer", "creator", "excerpt", "summary", "teaser", "ingress", "preamble", "intro",
    "lead", "description", "desc", "meta", "metadata", "date", "time", "published", "updated", "tag", "tags",
    "category", "categories", "label", "badge", "kicker", "more", "readmore", "caption", "credit", "credits",
    "avatar", "comments"})
_TITLE_WORDS = frozenset({"title", "headline", "heading", "rubrik", "otsikko", "titel", "titre"})
_BYLINE_TEXT = re.compile(r"^\W*(?:by|av|af|von|par|text|foto|photo|bild|kuva|teksti|written by|posted by|"
                          r"skrivet av|publicerad av|kirjoittanut)\b\W", re.I)
_MARK_SPLIT = re.compile(r"[\s_\-]+")


class _Exhausted(Exception):
    """The page's element-visit budget ran out: it is a list too large, or hostile, to read as cards."""


class _Meter:
    def __init__(self, visits: int) -> None:
        self.left = visits

    def spend(self, n: int = 1) -> None:
        self.left -= n
        if self.left < 0:
            raise _Exhausted


def _html_parser() -> lxml_html.HTMLParser:
    return lxml_html.HTMLParser(no_network=True, remove_comments=True, remove_pis=True, huge_tree=False)


def _squash(text: str) -> str:
    return _SPACES.sub(" ", text or "").strip()


# White space that is not a "space" (tabs, line breaks, U+0085, U+2028/9) - and the spaces that are not U+0020, which
# :func:`_squash_view` keeps.
_LINE_SPACES = re.compile("[^\\S \u00a0\u1680\u2000-\u200a\u202f\u205f\u3000]+")


def _squash_view(text: str) -> str:
    """:func:`_squash` that keeps the spaces that are not U+0020 (see ``FeedItem.view``)."""
    return _ASCII_SPACES.sub(" ", _LINE_SPACES.sub(" ", text or "")).strip()


def _generic(text: str) -> bool:
    return normalise(re.sub(r"[^\w\s]", " ", text)).strip() in _LINK_LABELS


def _item_link(url: str, scope: _Scope, page_url: str) -> bool:
    if not _in_scope(url, scope) or url.rstrip("/") == page_url.rstrip("/"):
        return False
    segments = _segments(url)
    if not segments or any(s in _ARCHIVE_SEGMENTS for s in segments):
        return False
    return not (segments[-1] in _PRESS_LAST or segments[-1] in _MND_LIST_PAGES)


def _marks(el: Any) -> set[str]:
    return {w for w in _MARK_SPLIT.split(" ".join(el.get(a) or "" for a in ("class", "itemprop", "rel")).casefold())
            if w}


def _not_title(el: Any) -> bool:
    if not isinstance(el.tag, str) or el.tag in _NEVER_TITLE_TAGS:
        return True
    marks = _marks(el)
    if marks & _NOT_TITLE_WORDS and not marks & _TITLE_WORDS:
        return True
    return bool(_BYLINE_TEXT.match(el.text or ""))


def _own_text(el: Any, depth: int = 0) -> str:
    """The text of ``el`` without the descendants that are never a headline (bylines, dates, excerpts …)."""
    parts = [el.text or ""]
    for child in el:
        if depth < 32 and not _not_title(child):
            parts.append(_own_text(child, depth + 1))
        parts.append(child.tail or "")
    return "".join(parts)


def _anchor_labels(anchor: Any, meter: _Meter) -> tuple[str, str]:
    """``(label, the same label with its exotic spaces kept)``: what a link says its article is called. A card that is one link (heading, byline, date and excerpt all
    inside the ``<a>``) gives its heading, or the element marked as its title, or its first innermost plain block —
    never the whole card (review round 1, NR-2). One metered walk: no work grows with nesting depth."""
    heading = None
    blocks: list[Any] = []                       # block elements in document order (kept alive: ids stay stable)
    not_leaf: set[int] = set()                   # ids of blocks with a block below them, or inside a byline
    inside: list[bool] = []                      # per open element: within a byline, a date, an excerpt …
    holds_block: list[bool] = []                 # per open element: has a block element below it
    for event, el in etree.iterwalk(anchor, events=("start", "end")):
        if event == "start":
            meter.spend()
            skipped = (inside[-1] if inside else False) or (el is not anchor and _not_title(el))
            inside.append(skipped)
            holds_block.append(False)
            if heading is None and el is not anchor and not skipped and (
                    el.tag in _HEADINGS or _marks(el) & _TITLE_WORDS):
                heading = el
            if el is not anchor and el.tag in _BLOCKS:
                blocks.append(el)
            continue
        skipped, below = inside.pop(), holds_block.pop()
        is_block = el is not anchor and isinstance(el.tag, str) and el.tag in _BLOCKS
        if is_block and (below or skipped):
            not_leaf.add(id(el))
        if holds_block and (is_block or below):
            holds_block[-1] = True
    if heading is not None:
        raw = _own_text(heading)
        text = _squash(raw)
        if len(text) >= 3:
            return text, _squash_view(raw)
    if not blocks:
        raw = _own_text(anchor)
        return _squash(raw), _squash_view(raw)
    for el in blocks:
        if id(el) in not_leaf:
            continue                             # a wrapper (its inner blocks come next) or a byline's block
        raw = _own_text(el)
        text = _squash(raw)
        if len(text) >= _MIN_TITLE:
            return text, _squash_view(raw)
    return "", ""


@dataclass
class _Card:
    date: date | None
    links: int                                   # distinct article links inside, counted to 2


def _scan(node: Any, link_of: Callable[[Any], str], meter: _Meter) -> _Card | None:
    """One bounded walk of ``node``: its date (a ``<time>``, else the first printed date) and how many distinct
    article links it holds. ``None`` when it is too big to be one card — more than :data:`MAX_CARD_NODES`
    elements or ``4 × MAX_CARD_CHARS`` characters — so no work grows with the size of a list."""
    times: list[Any] = []
    parts: list[str] = []
    size = count = 0
    urls: set[str] = set()
    for event, el in etree.iterwalk(node, events=("start", "end")):
        if event == "end":
            if el is not node and el.tail:
                parts.append(el.tail)
                size += len(el.tail)
        else:
            count += 1
            meter.spend()
            if count > MAX_CARD_NODES:
                return None
            tag = el.tag if isinstance(el.tag, str) else ""
            if tag == "time" and len(times) < MAX_TIMES_PER_CARD:
                times.append(el)
            elif tag == "a" and len(urls) < 2:
                url = link_of(el)
                if url:
                    urls.add(url)
            if el.text:
                parts.append(el.text)
                size += len(el.text)
        if size > MAX_CARD_CHARS * 4:
            return None
    found = None
    for tag in times:
        found = _parse_date(tag.get("datetime") or "") or _text_date(_squash(_own_text(tag)))
        if found:
            break
    return _Card(date=found or _text_date(_squash(" ".join(parts))), links=len(urls))


def parse_press_page(text: str, page_url: str, *, company_domain: str = "", max_items: int = MAX_ITEMS,
                     max_bytes: int = MAX_BYTES) -> list[FeedItem]:
    """Dated items of a press list page: each link to an article on the company's site (or in its newsroom) whose
    own card — the link and the few elements around it that hold no other article — prints a date, in a
    ``<time>`` element, as text, or in the URL (``/2026/05/20/``). An undated link is not an item. Only the link's
    headline (see :func:`_anchor_labels`) or a heading in its card is read: never image text, bylines, excerpts or
    body text. The work is bounded per card and per page; nothing raises. ``FeedItem.title`` is RAW."""
    try:
        return _parse_press_page(text, page_url, company_domain, max_items, max_bytes, _Stats())
    except Exception as exc:            # the contract is "every failure is nothing"
        log.info("newsroom page parse skipped: %s", type(exc).__name__)
        return []


def _parse_press_page(text: str, page_url: str, company_domain: str, max_items: int, max_bytes: int,
                      stats: _Stats) -> list[FeedItem]:
    scope = _scope_for(page_url, company_domain)
    if scope is None or not text or _exceeds(text, max_bytes):
        return []
    try:
        doc = lxml_html.document_fromstring(_XML_DECL.sub("", text.lstrip("\ufeff"), count=1), parser=_html_parser())
    except (etree.ParserError, etree.XMLSyntaxError, ValueError):
        return []
    meter = _Meter(MAX_PAGE_VISITS)
    base = next(iter(doc.xpath("//base/@href")), "")
    base_url = _clean_url(str(base), page_url) or page_url
    chrome = doc.xpath(_CHROME_XPATH)
    try:
        meter.spend(len(chrome))
    except _Exhausted:
        return []
    for el in chrome:
        if el.getparent() is not None:
            el.drop_tree()

    targets: dict[str, str] = {}             # href as written → the article URL it points to, or ""

    def link_of(a: Any) -> str:
        href = a.get("href") or ""
        if href not in targets:
            meter.spend(5)                    # a URL test costs more than a visit
            url = _item_url(href, base_url)
            targets[href] = url if url and _item_link(url, scope, page_url) else ""
        return targets[href]

    items: list[FeedItem] = []
    taken: set[str] = set()
    try:
        for n, anchor in enumerate(doc.iter("a")):
            if n >= MAX_ANCHORS or len(items) >= max_items:
                break
            meter.spend()
            url = link_of(anchor)
            if not url or url in taken:
                continue
            card = _scan(anchor, link_of, meter)
            if card is None:
                continue                        # a "link" wrapping a whole page is not a headline
            label, label_view = _anchor_labels(anchor, meter)
            if len(label) < _MIN_TITLE or _generic(label):
                raw_attr = (anchor.get("title") or "")[: MAX_TITLE_CHARS * 4]
                attr = _squash(raw_attr)
                if len(attr) >= _MIN_TITLE and not _generic(attr):
                    label, label_view = attr, _squash_view(raw_attr)
                elif not _generic(label):
                    continue                    # a short label that is not "read more" is a tag or a menu
                else:
                    label = label_view = ""
            node, found = anchor, card.date
            for _ in range(MAX_CLIMB):
                if found:
                    break
                parent = node.getparent()
                if parent is None or parent.tag in ("body", "html", "main"):
                    break
                around = _scan(parent, link_of, meter)
                if around is None or around.links > 1:
                    break                       # a list of articles, or too big to be one card: not this card's date
                node, found = parent, around.date
            if found is None:
                m = _URL_DATE.search(urlsplit(url).path)
                found = _valid(int(m[1]), int(m[2]), int(m[3])) if m else None
            if found is None:
                continue
            if not label:
                heading = next((h for h in node.iter(*_HEADINGS[:4]) if len(_squash(_own_text(h))) >= _MIN_TITLE),
                               None)
                raw_heading = _own_text(heading) if heading is not None else ""
                label, label_view = _squash(raw_heading), _squash_view(raw_heading)
            title = _clean_text(label)
            if len(title) < 3:
                continue
            if _GARBLED in title:
                stats.garbled += 1
                continue
            taken.add(url)
            items.append(_viewed(title, url, found.isoformat(), _clean_text(label_view, exotic=True)))
    except _Exhausted:
        return []
    return items


# ── reading one source through the gateway ───────────────────────────────────


@dataclass
class _Read:
    url: str
    outcome: str = ""
    status: int = 0
    fmt: str = ""                   # rss | atom | rdf | html
    host: str = "own_site"          # own_site | mynewsdesk
    items: list[FeedItem] = field(default_factory=list)
    channel: str = ""               # a feed's channel link (in scope), or the page itself: what "their newsroom" points at
    newsroom_url: str = ""          # the same, only when it is a page a visitor may be sent to: a press page or a room
    fetched_at: str = ""
    garbled: int = 0
    transient: bool = False         # refused for now only (the gateway's word): not "nothing here"


def _parse_body(text: str, final: str, company_domain: str, max_items: int,
                max_bytes: int) -> tuple[str, list[FeedItem], str, int, bool]:
    """``(format, items, newsroom page, garbled items, foreign room)`` of one fetched body; run off the event loop."""
    stats = _Stats()
    if _looks_like_xml(text) and "<html" not in text[:4096].lower():
        fmt, items, home = _parse_feed(text, final, company_domain, max_items, max_bytes, stats)
        return fmt, items, home, stats.garbled, stats.foreign_room
    items = _parse_press_page(text, final, company_domain, max_items, max_bytes, stats)
    return "html", items, final, stats.garbled, False


async def _read(gw: _Fetches, url: str, *, company_domain: str, max_items: int, max_bytes: int) -> _Read:
    url = _clean_url(url)
    scope = _scope_for(url, company_domain) if url else None
    if scope is None or _off_limits(url) or (scope.kind == "mynewsdesk" and not _mnd_fetchable(url)):
        return _Read(url=url, outcome="refused")
    got = _Read(url=url, host=scope.kind)
    try:
        async with asyncio.timeout(FETCH_TIMEOUT_S):
            fetched = await gw.fetch(url)
    except BudgetExceeded:
        raise
    except TimeoutError:            # cut here, so the row is recorded before any caller's deadline
        got.outcome = "timeout"
        return got
    except Exception as exc:        # a free source failing must never cost the run
        log.info("newsroom fetch skipped: %s", type(exc).__name__)
        got.outcome = "error"
        return got
    got.outcome, got.status, got.fetched_at = fetched.outcome, fetched.status, fetched.fetched_at
    got.transient = fetched.transient
    if not fetched.ok:
        return got
    final = _clean_url(fetched.final_url or url)
    if not final or not _same_source(scope, final, company_domain):
        got.outcome = "off_site"        # a redirect off the company's own site (or room) is not the company's word
        return got
    if _exceeds(fetched.html, max_bytes):
        got.outcome = "too_large"
        return got
    foreign = False
    try:
        got.fmt, got.items, got.channel, got.garbled, foreign = await asyncio.to_thread(
            _parse_body, fetched.html, final, company_domain, max_items, max_bytes)
        if foreign:
            got.outcome = "off_site"        # the feed a page declared is another company's newsroom
        elif not got.fmt:
            got.outcome = "unreadable"      # XML, but not a feed (or refused: entities, depth, malformed)
    except BudgetExceeded:
        raise
    except Exception as exc:
        log.info("newsroom parse skipped: %s", type(exc).__name__)
        got.outcome, got.items = "unreadable", []
    got.channel = got.channel or (_mnd_newsroom(final) if scope.kind == "mynewsdesk" else "")
    # a feed FILE, or the site's root, is not "the newsroom page": the fact points only at a press page or a room
    if got.channel and (scope.kind == "mynewsdesk" or got.fmt == "html" or _press_path(got.channel)):
        got.newsroom_url = got.channel
    return got


def _own_domain_of(url: str) -> str:
    host = _host(url)
    return "" if not host or host in NEWSROOM_HOSTS else isolated_site(host)


async def read_feed(gw: _Fetches, url: str, max_items: int = MAX_ITEMS, max_bytes: int = MAX_BYTES, *,
                    company_domain: str = "", fallback_page: str = "") -> list[FeedItem]:
    """Items of one newsroom source, fetched through the gateway: a feed (RSS, Atom, RDF) or a press list page.
    With no ``company_domain`` the URL's own registrable domain (or newsroom) is the scope, and a redirect can
    never widen it. When the gateway refuses the feed's content type (``not_html``) and ``fallback_page`` is given,
    that page is read instead. Every failure is ``[]``; only the run's budget stop passes through.
    ``FeedItem.title`` is RAW: never display it — the integration calls :func:`newsroom_study` only."""
    domain = company_domain or _own_domain_of(url)
    got = await _read(gw, url, company_domain=domain, max_items=max_items, max_bytes=max_bytes)
    if not got.items and got.outcome == "not_html" and fallback_page:
        got = await _read(gw, fallback_page, company_domain=company_domain or _own_domain_of(fallback_page),
                          max_items=max_items, max_bytes=max_bytes)
    return got.items


# ── signals ──────────────────────────────────────────────────────────────────


def newsroom_signals(items: Iterable[FeedItem], visitor: bool, allow: frozenset[str] = frozenset(),
                     known: set[str] | frozenset[str] = frozenset(), *, now: datetime | None = None,
                     newsroom_url: str = "", fetched_at: str = "", company_name: str = "",
                     company_domain: str = "", newsroom_read: bool = False) -> list[Signal]:
    """Dated, typed signals from newsroom items: at most :data:`MAX_SIGNALS`, none older than 24 months, none dated
    in the future, none undated. Typed events first by strength; one plain news item only in a slot they left
    free. In a visitor's scout, an appointment — or any headline about a person — is dropped.

    Each carries the item's link as evidence and its headline as the quote, through namesafe (``allow`` vouches for
    the company's own words in the headline AND the URL). In a visitor's scout a headline is also withheld when it
    holds two capitalised words nobody vouches for (a name, listed or not), and in any scout when it holds an e-mail
    address, a phone number, an @handle or a profile address. When the headline is withheld or the link reads as a
    name, the evidence points to ``newsroom_url`` (never the newsroom host's bare homepage) or the company's own
    homepage, and the quote is kept only when ``newsroom_read`` says ``newsroom_url`` is the page the headline was
    read from — otherwise it is dropped and the evidence is not grounded. ``company_name``/``company_domain``, when
    given, gate the strong types: see ``_NEEDS_NAME``."""
    return [sig for _event, sig in _events(
        items, visitor, allow, known, now=now, newsroom_url=newsroom_url, fetched_at=fetched_at,
        company_name=company_name, company_domain=company_domain, newsroom_read=newsroom_read,
        press_channel=bool(newsroom_url) and _press_path(newsroom_url))[0]]


# A company's own name needs its whole first word for a short one: "Scania" is not SCA (review round 2, NR2-5).
_GENITIVE = r"(?:s|'s|:s)?"


def _names_the_company(title: str, name: str, domain: str) -> bool:
    """Is the company named among the headline's first words (its subject position, allowing a lead-in such as
    "Nu lanserar" or "Today,")? A name whose first word is short ("SCA") must appear as that whole word, with at most
    a genitive: a prefix match would credit Scania's news to SCA."""
    first = " ".join(title.split()[:_SUBJECT_WORDS])
    if not names_company(name, domain, first):
        return False
    words = [w for w in re.findall(r"[^\W_]+", normalise(name)) if w not in _SLUG_FILLER]
    head = words[0] if words else ""
    if len(head) >= 4 or not head:
        return True
    return re.search(rf"(?<![^\W\d_]){re.escape(head)}{_GENITIVE}(?![^\W\d_])", normalise(first)) is not None


# Function words a heading capitalises without meaning a name: they end a run of capitalised words.
_FUNCTION_WORDS = frozenset(namesafe.fold(w) for w in (
    "the a an and or but our we us you your it its this that these those their in on at for from to of by with since "
    "after before when while if is are was were be been has have had new more read see about contact welcome why what "
    "how who where which not no yes here there now also then than just only very vi vår våra vårt det den dem en ett "
    "och eller men om på med för till från av som är var har hade hos nu här där alla nya ny mer se mot under över "
    "efter utan inom genom og til fra er wir unser unsere unseren die der das dem des und oder ein eine einen mit für "
    "bei im am zum zur ist sind auf aus nach vor über seit le la les un une des du de et au aux en pour avec sur dans "
    "par nouveau nouvelle me ja").split())
_PARTICLE_WORDS = frozenset(namesafe.fold(w) for w in (
    "von van der den de af av da di du la le zu ten ter del dos das vom zum zur y bin ibn al").split())
_ONE_SPACE = re.compile(r"[ \t ]+")
_WORD = re.compile(r"[^\W\d_]+(?:['’‐-][^\W\d_]+)*")
_LEAD_INS = frozenset(namesafe.fold(w) for w in (
    "we our vi vår vårt våra vores wir unser unsere nous notre nos me "
    "nu nå now today idag ny nya new introducing announcing här hier voici nyt uusi uusia").split())


def _capitalised(word: str) -> bool:
    return len(word) >= 2 and word[0].isupper() and any(c.islower() for c in word[1:])


def _vouched_word(word: str, vouched: frozenset[str]) -> bool:
    """A capitalised word that is no name here: a function word, a place, or one the caller vouches for."""
    folded = namesafe.fold(word)
    parts = [p for p in re.split(r"['’‐-]", folded) if len(p) > 1]
    return (folded in _FUNCTION_WORDS or folded in vouched or normalise(word) in load_rules().places
            or (bool(parts) and all(p in vouched or p in _FUNCTION_WORDS for p in parts)))


def _name_shaped(text: str, vouched: frozenset[str]) -> bool:
    """Do two or more capitalised words stand side by side that nobody vouches for — the shape of a person's name,
    whether or not it is on any list ("Chidi Okafor")? A visitor's scout withholds such a headline whole: keyword
    cues and namesafe's list catch the names they know, this catches the ones nobody listed. Title Case English
    headlines are withheld with them — the price of not printing a stranger's name (review round 2, NR-P2)."""
    run, last_end = 0, -1
    for m in _WORD.finditer(text):
        word = m.group(0)
        adjacent = last_end >= 0 and _ONE_SPACE.fullmatch(text[last_end:m.start()]) is not None
        if _capitalised(word) and not _vouched_word(word, vouched):
            run = run + 1 if adjacent and run else 1
            if run >= 2:
                return True
        elif not (adjacent and run and namesafe.fold(word) in _PARTICLE_WORDS):
            run = 0
        last_end = m.end()
    return False


def _first_person(title: str, vouched: frozenset[str]) -> bool:
    """Does the headline speak as the company ("Vi lanserar …", "Nu lanserar vi …", "Ny app …") and name nobody else
    in its first words? Then a launch or a partnership it announces is the company's own."""
    words = _WORD.findall(title)[:_SUBJECT_WORDS]
    if not words or namesafe.fold(words[0]) not in _LEAD_INS:
        return False
    return not any(_capitalised(w) and not _vouched_word(w, vouched) for w in words[1:])


# What no headline may carry out of the module (hard rule 1): a contact e-mail (also written "name (at) host"), a
# phone number, an @handle, a personnummer, or the address of a social profile.
_EMAIL = re.compile(r"[^\s@<>()\[\]]{1,64}@[^\s@<>()\[\]]{1,255}\.[a-z]{2,}", re.I)
_AT_WORD = re.compile(r"[\[(]\s*(?:at|@)\s*[\])]", re.I)
_HANDLE = re.compile(r"(?<![\w@.])@[\w.]{2,30}")
_PHONE_INTL = re.compile(r"(?<![\w+])(?:\+|00)\d{1,3}[\s().-]*\d[\d\s().-]{5,}\d")
_PHONE_NATIONAL = re.compile(r"(?<![\w+.,])0\d{1,3}[\s.-]\d{2,4}(?:[\s.-]?\d{2,4}){1,3}(?!\d)")
_PERSONNUMMER = re.compile(r"(?<!\d)(?:19|20)?\d{6}[-+]\d{4}(?!\d)")
_PROFILE = re.compile(r"(?:linkedin|lnkd|facebook|instagram|twitter|xing|tiktok|snapchat|whatsapp|telegram)\.\w{2,3}\b"
                      r"|\bfb\.(?:com|me)\b|\bx\.com/|\bt\.me/|github\.com/", re.I)


def _contact_shaped(text: str) -> bool:
    """This module's own patterns, and then the shared second screen's (``extras_types.contact_shaped``: an address that
    is spaced, escaped or spelled out, a phone number in a national layout, a profile without its host, an active
    scheme ...). The module's rules stay: they are stricter in places (any ``@handle``)."""
    return (any(p.search(text) for p in (_EMAIL, _AT_WORD, _HANDLE, _PHONE_INTL, _PHONE_NATIONAL, _PERSONNUMMER, _PROFILE))
            or _screen_contact(text))


def _quote(title: str, allow: frozenset[str], known: set[str] | frozenset[str], visitor: bool,
           vouched: frozenset[str], view: str = "") -> str:
    """The headline as it may be shown, or ``""`` when it names someone (namesafe, also on its mark-free skeleton; a
    word that mixes alphabets), carries a contact detail, is written to a model (``untrusted.instructs``: a headline
    is written by whoever owns the newsroom, and the Mynewsdesk route lets anyone with a room write one), or — in a
    visitor's scout — holds a name-shaped run. Then the shared second screen (``extras_types.screen_text``), which reads
    every twin of the text (a hyphen, an underscore or a camel-case boundary for a space, spaced-out letters, an
    invisible character, an escaped or spelled-out address, a phone number in a national layout) and returns the cleaned
    text, never the original (final review 2026-09-30, C1 and C2). It comes AFTER the module's own rules, never instead
    of them. ``view`` is ``title`` before its exotic spaces were collapsed (:func:`_clean_text`); the screen reads it too."""
    quote = namesafe.safe_text(title, allow, known)
    if not quote:
        return ""
    if (_mixed_script(quote) or not namesafe.safe_text(_skeleton(quote), allow, known) or _contact_shaped(quote)
            or instructs(quote) or instructs(title)):
        return ""
    if visitor and _name_shaped(quote, vouched):
        return ""
    if view and view != title and not screen_text(view, allow, known):
        return ""                               # ``view``: the headline with its exotic spaces kept, as the screen must read it
    return screen_text(quote, allow, known)


# Words a company's own subdomain is made of ("investor-relations.acme.se"): a label of two other words reads as a name.
_SUBDOMAIN_WORDS = frozenset(namesafe.fold(w) for w in (
    "www press news media investor investors relations ir customer customers portal support help docs blog shop store "
    "my app api dev test staging careers jobs en sv no dk fi de fr newsroom pressroom corporate group global web mail "
    "cdn static assets images learn academy community events partners partner about info live secure login account pay "
    "status cloud releases release center centre hub room updates stories insights resources solutions services "
    "products platform labs lab digital online client clients nyheter pressrum pressmeddelanden kunder kund").split())


def _host_reads_as_name(url: str, known: set[str] | frozenset[str], allow: frozenset[str],
                        visitor: bool = False) -> bool:
    """Does a label LEFT of the registrable domain read as a name (``erik-berg.example.se``)? namesafe reads a URL's
    path, query and fragment only; the reader sees the host (review round 2, NR-P6). A visitor's scout also refuses a
    label of two words that are neither the company's own nor an ordinary subdomain word: ``chidi-okafor``, a name
    on nobody's list."""
    host = _host(url)
    registrable = ascii_host(registrable_domain(host)) if host else ""
    sub = host[: -len(registrable)].rstrip(".") if registrable and host.endswith(registrable) else ""
    if not sub:
        return False
    probe = "https://host.invalid/" + sub
    if namesafe.safe_url(probe, known, allow) != probe:
        return True
    if visitor:
        for label in sub.split("."):
            words = [w for w in label.split("-") if w]
            if len(words) == 2 and all(w.isalpha() and len(w) >= 3 and namesafe.fold(w) not in _SUBDOMAIN_WORDS
                                       and namesafe.fold(w) not in allow for w in words):
                return True
    return False


def _safe_room(newsroom_url: str, known: set[str] | frozenset[str], allow: frozenset[str]) -> str:
    """The newsroom page as evidence may show it: through ``namesafe.safe_url``, its query cut to permalink keys, and
    never the newsroom host's bare homepage (the vendor's marketing page carries nothing of the company's)."""
    room = _public_url(_clean_url(newsroom_url))
    room = _safe_link(room, known, allow) if room else ""
    if room and (_host_reads_as_name(room, known, allow)
                 or (_host(room) in NEWSROOM_HOSTS and urlsplit(room).path in ("", "/"))):
        return ""
    return room


def _where(link: str, press_channel: bool) -> str:
    if _host(link) in NEWSROOM_HOSTS:
        return "press"
    return "newsroom" if _press_path(link) or press_channel else "site"


def _events(items: Iterable[FeedItem], visitor: bool, allow: frozenset[str], known: set[str] | frozenset[str], *,
            now: datetime | None, newsroom_url: str, fetched_at: str, company_name: str = "",
            company_domain: str = "", newsroom_read: bool = False,
            press_channel: bool = False) -> tuple[list[tuple[str, Signal]], str]:
    """``(kept events, latest)``: the signals, and the newest date among the items that could have been one (in
    the window, dated, not dropped for a visitor) — the only date the public fact may print."""
    from .signals import score_signal       # here, not at the top: signals imports this module

    today = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).date()
    domain = _norm_domain(company_domain) if company_domain else ""
    name = company_name or (domain.split(".")[0].replace("-", " ") if domain else "")
    gate = bool(name or domain)
    vouched = frozenset(allow) | namesafe.allow_set(company_name, domain.split(".")[0] if domain else "")
    room = _safe_room(newsroom_url, known, allow)
    # on its own site "Acme raises 40 MSEK" is about Acme Pumpverk AB; elsewhere it takes the telling words of the name
    brand = next((w for w in _name_words(name) if len(w) >= 3 and w not in _GENERIC and not w.isdigit()), "")
    typed: list[tuple[str, Signal]] = []
    plain: list[tuple[str, Signal]] = []
    bad: list[tuple[str, Signal]] = []
    seen: set[str] = set()
    latest = ""
    for item in items:
        try:
            when = date.fromisoformat((item.published or "")[:10])
        except ValueError:
            continue
        age = (today - when).days
        if age < 0 or age > MAX_AGE_DAYS:
            continue
        title, link = _clean_text(item.title), _item_url(item.link)
        view = _clean_text(item.view or item.title, exotic=True)
        if not title or _GARBLED in title or not link or _off_limits(link):
            continue
        own_site = bool(brand and domain) and _norm_domain(link) == domain
        event = classify(title, name, domain, own_site=own_site)
        if visitor and (event == "leadership" or _about_a_person(title)):
            continue                            # a person, however the headline is phrased (Ruling 47)
        latest = max(latest, when.isoformat())
        if instructs(title) or instructs(item.title):
            event = "other"                     # a headline written to a model cannot type itself ("funding")
        named = _names_the_company(title, name, domain) or own_site and _names_the_company(title, brand, domain)
        if gate and event in _NEEDS_NAME and not named:
            event = "other"
        elif gate and event in _NEEDS_NAME_OR_FIRST_PERSON and not (named or _first_person(title, vouched)):
            event = "other"                     # someone else's launch on the company's news page is not the company's
        kind = signal_type(event, visitor=visitor)
        if kind is None:
            continue
        if link.casefold() in seen or normalise(title) in seen:
            continue
        seen.update((link.casefold(), normalise(title)))
        quote = _quote(title, allow, known, visitor, vouched, view)
        url = _safe_link(link, known, allow)
        if url == link and (_mixed_script(unquote(urlsplit(link).path))
                            or _host_reads_as_name(link, known, vouched, visitor)):
            url = ""
        grounded = True
        if not quote or url != link:            # the slug of a headline that names someone names them too
            url = room or (_origin(link) if _host(link) not in NEWSROOM_HOSTS else "")
            if not url or _host_reads_as_name(url, known, vouched, visitor):
                continue                        # nowhere honest to point
            grounded = bool(quote) and newsroom_read and url == room
            if not grounded:
                quote = ""                      # a quote is shown only beside the page it was read from
        source_kind = "press" if _host(link) in NEWSROOM_HOSTS else "company_site"
        sig = score_signal(Signal(
            type=kind, date=when.isoformat(), age_days=age, verified=True,
            summary=_SUMMARY[event].format(date=when.isoformat(), where=_WHERE[_where(link, press_channel)]),
            evidence=[Evidence(url=url, quote=quote, grounded=grounded, fetched_at=fetched_at or now_iso(),
                               source_kind=source_kind)]))
        weigh_event(sig, event)
        (plain if event == "other" else bad if event == "bad_news" else typed).append((event, sig))

    def strongest(row: tuple[str, Signal]) -> tuple[float, int]:
        return -row[1].strength, _neg_date(row[1].date)

    typed.sort(key=strongest)
    plain.sort(key=strongest)
    bad.sort(key=strongest)
    typed = bad[:1] + typed[:MAX_SIGNALS - len(bad[:1])]             # the newest bad news is never crowded out
    kept = typed + plain[: min(MAX_OTHER_SIGNALS, MAX_SIGNALS - len(typed))]
    return sorted(kept, key=strongest), latest


def _neg_date(iso: str) -> int:
    try:
        return -date.fromisoformat(iso[:10]).toordinal()
    except ValueError:
        return 0


# ── the study ────────────────────────────────────────────────────────────────

# After these outcomes the host has said "nothing here", so a second source on it may be read. robots.txt is one: it
# is per path (WordPress SEO plugins often disallow /feed/ and nothing else), it was already fetched, and no request
# reached the host for the refused path (review round 2, NR2-8; the gateway refuses the next path too if it is
# disallowed). After any other — a bot wall ("blocked"), a plain 429 or server error ("http_error": not just now,
# which is not a refusal), a robots.txt that could not be read this time, a timeout, too large — the same host is
# not asked again (review round 1, NR-ROB-8); another host (the company's own after its newsroom host) still may be.
_NOTHING_HERE = frozenset({"not_html", "unreadable", "off_site", "ok", "robots_refused"})


def _may_fall_back(previous: _Read, url: str) -> bool:
    nothing_here = previous.outcome in _NOTHING_HERE and not previous.transient
    if nothing_here or (previous.outcome == "http_error" and previous.status in (404, 410)):
        return True
    return registrable_domain(_host(previous.url)) != registrable_domain(_host(url))


def _basis(got: _Read) -> str:
    if got.host == "mynewsdesk":
        return _BASIS[("mynewsdesk", "html" if got.fmt == "html" else "feed")]
    if got.fmt == "html":
        return _BASIS[("own_site", "html")]
    newsy = _press_path(got.url) or _press_path(got.channel) or bool(_NEWSY.search(urlsplit(got.url).path))
    return _BASIS[("own_site", "newsroom_feed" if newsy else "site_feed")]


async def newsroom_study(gw: _Fetches, pages: Iterable[FetchResult], company_domain: str, *, visitor: bool,
                         allow: frozenset[str] = frozenset(), known: set[str] | frozenset[str] = frozenset(),
                         now: datetime | None = None, budget: NewsroomBudget | None = None,
                         max_items: int = MAX_ITEMS, max_bytes: int = MAX_BYTES,
                         company_name: str = "") -> NewsroomResult:
    """One company's newsroom, end to end: discover from the pages in hand, read the best source (and the fallback
    only when the first said "nothing here", or is on another host), return the signals, a visitor-safe fact, and
    a provenance row for every fetch and every kept event. At most :data:`MAX_FETCHES_PER_COMPANY` fetches, fewer
    when ``budget`` runs out; each is cut at :data:`FETCH_TIMEOUT_S`, and discovery and parsing run off the event
    loop. Never raises except the run's budget stop; wrap it in ``quietly(..., timeout_s=STUDY_TIMEOUT_S)``.
    ``allow`` should be the set the second net uses (``deliver.lead_allow``'s words); ``company_name`` gates the
    strong event types (the domain's label stands in when it is empty)."""
    res = NewsroomResult()
    domain = _norm_domain(company_domain)
    if not domain:
        return res
    held = list(islice(pages, MAX_PAGES_SCANNED))
    sources = await asyncio.to_thread(_discover, held, domain)
    fetches = 0
    previous: _Read | None = None
    chosen: tuple[_Read, list[tuple[str, Signal]], str] | None = None
    for url in sources:
        if previous is not None and not _may_fall_back(previous, url):
            break
        if fetches >= MAX_FETCHES_PER_COMPANY or (budget is not None and not budget.take()):
            break
        fetches += 1
        got = await _read(gw, url, company_domain=domain, max_items=max_items, max_bytes=max_bytes)
        if got.outcome == "refused":           # refused before any request: nothing was fetched, nothing to record
            continue
        meta: dict[str, Any] = {"format": got.fmt, "items": len(got.items), "host": got.host, "status": got.status}
        if got.garbled:
            meta["garbled"] = got.garbled
        res.sources.append(SourceRow(
            kind="fetch", lane="news", engine="newsroom", url=_safe_link(_public_url(got.url or url), known, allow),
            outcome=got.outcome or "error", meta=meta))
        previous = got
        if not got.items:
            continue
        events, latest = await asyncio.to_thread(                   # ``known`` grows while the run reads other companies
            _events, got.items, visitor, allow, frozenset(known), now=now, newsroom_url=got.newsroom_url, fetched_at=got.fetched_at,
            company_name=company_name, company_domain=domain, newsroom_read=got.fmt == "html",
            press_channel=bool(got.channel) and _press_path(got.channel))
        if chosen is None or (events and not chosen[1]):
            chosen = (got, events, latest)     # the first source that read anything, or the first that gave a signal
        if events:
            break                              # a source that read but yielded none lets the next one run (NR2-8)
    if chosen is not None:
        got, events, latest = chosen
        res.signals = [sig for _event, sig in events]
        res.facts = {"newsroom": {
            "url": _safe_room(got.newsroom_url, known, allow), "host": got.host, "format": got.fmt,
            "items_read": len(got.items), "events_kept": len(res.signals), "latest": latest,
            "checked_at": got.fetched_at, "basis": _basis(got)}}
        for event, sig in events:
            ev = sig.evidence[0]
            res.sources.append(SourceRow(
                kind="hit", lane="news", engine="newsroom", url=ev.url, title=ev.quote, outcome="kept",
                meta={"event": event, "type": sig.type, "date": sig.date}))
    return res


__all__ = [
    "EVENT_TYPES", "EventType", "FETCH_TIMEOUT_S", "FeedItem", "MAX_BYTES", "MAX_FEEDS", "MAX_FETCHES_PER_COMPANY",
    "MAX_FETCHES_PER_RUN", "MAX_ITEMS", "MAX_SIGNALS", "NEWSROOM_HOSTS", "NewsroomBudget", "NewsroomResult", "Rules",
    "STUDY_TIMEOUT_S", "classify", "classify_reported", "discover_feeds", "load_rules", "newsroom_signals", "newsroom_study",
    "parse_feed", "parse_press_page", "rank_sources", "read_feed", "signal_type",
]
