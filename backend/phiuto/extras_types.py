"""Shapes every extra study shares (the 2026-09-29 extras: ATS boards, site facts, DNS stack, newsroom,
site timeline, market size, France register, GLEIF groups, moderation).

An extra is a small, free, deterministic-first study that runs beside the engine's own rungs. It never
raises into a run and never writes to the store itself: it RETURNS what it found — signals, visitor-safe
facts, and provenance rows — and the engine decides what to keep and records the rows through
``Ctx.record_source``. That keeps each extra testable offline on its own and keeps one writer for the
``sources`` table.

The rules every extra obeys (progress Rulings 15, 22, 47 and the extras boundary of Ruling 53):

* **People-free.** An extra never asks a source for a person and drops every person-shaped field a source
  returns (authors, recruiters, officers, JSON-LD ``Person`` nodes, contact e-mails and phone numbers).
  Text that came from a third party passes ``namesafe.safe_text`` before it leaves the module.
* **Fixed hosts.** API calls go through :class:`~phiuto.apiclient.ApiClient` with the module's own host
  allow-list; a company's own pages go through the gateway (robots, SSRF, deny-list). No other network.
* **Bounded.** Every call has a timeout and every extra a cap; :func:`quietly` turns any failure into
  "nothing found" — a free source failing must never cost the run.
* **A second screen.** ``namesafe.safe_text`` and ``contact.has_contact`` read a text as its bytes stand and hand back the
  original, so a hyphen, an underscore, a camel-case boundary, spaced-out letters or an invisible character hid a name,
  and a spaced, escaped or spelled-out address or a phone number in an unusual layout hid a contact detail (final review
  2026-09-30, C1 and C2). Every string an extra lets leave passes :func:`screen_text` AFTER its own ``namesafe`` screen:
  it reads every twin of the text and returns the cleaned text, never the original.
"""

from __future__ import annotations

import asyncio
import html
import logging
import re
import unicodedata
from collections.abc import Awaitable
from dataclasses import dataclass, field
from types import ModuleType
from typing import Any, Literal, TypeVar
from urllib.parse import parse_qsl, unquote, urlsplit

from .llm import BudgetExceeded

log = logging.getLogger("phiuto.extras")

# The provenance lanes the sources table accepts today (B3), with the two the extras asked for (statistics, archive:
# added by X1, which owns this list, with their policies in ``lanes.LANE_POLICY``). An extra that needs another lane
# says so in its integration note instead of inventing one here.
LANES = frozenset({"website", "registers", "job_ads", "web_search", "linkedin", "reddit", "filings", "tech",
                   "news", "hackernews", "statistics", "archive"})


@dataclass(frozen=True)
class SourceRow:
    """One provenance row, in the shape ``Ctx.record_source(kind, **fields)`` takes. ``meta`` carries
    identifiers, counts and flags only — never page text."""

    kind: Literal["query", "hit", "fetch"]
    lane: str
    engine: str
    url: str = ""
    title: str = ""
    snippet: str = ""
    query: str = ""
    outcome: str = ""
    tier: str = "free"
    meta: dict[str, Any] = field(default_factory=dict)

    def fields(self) -> dict[str, Any]:
        """Keyword arguments for ``Ctx.record_source(self.kind, **row.fields())``."""
        return {"lane": self.lane, "engine": self.engine, "tier": self.tier, "query": self.query, "url": self.url,
                "title": self.title, "snippet": self.snippet, "outcome": self.outcome, "meta": dict(self.meta)}


T = TypeVar("T")


async def quietly(what: str, empty: T, work: Awaitable[T], *, timeout_s: float) -> T:
    """Await one extra under a deadline; any failure — a timeout, an unavailable API, a response in an
    unexpected shape, a defect — is "this extra found nothing" and returns ``empty``. Only the run's own
    budget stop passes through, because that one must end the run. Logs the exception TYPE only: a
    message can carry a URL or page text."""
    try:
        async with asyncio.timeout(timeout_s):
            return await work
    except BudgetExceeded:
        raise
    except Exception as exc:
        log.info("%s skipped: %s", what, type(exc).__name__)
        return empty


def _deps() -> tuple[ModuleType, ModuleType]:
    """The two peer leaf modules the screen reads, ``contact`` and ``namesafe``, imported on first use: neither imports this
    module, and a shared shapes module should not pull them in for a caller that only wants ``SourceRow``."""
    from . import contact, namesafe
    return contact, namesafe


# ── the second screen ────────────────────────────────────────────────────────────────────────────────────────────────
#
# Why a second screen (final review 2026-09-30, C1 and C2): ``namesafe.safe_text`` and ``contact.has_contact`` judge the
# text as the bytes stand, and return the ORIGINAL. So "Anders-Karlsson" (one hyphenated word to ``namesafe``), "AndersKarlsson",
# "A n d e r s", an invisible character where a space belongs, "anders . karlsson @ gmail . com", "(555) 123-4567" and
# "070 - 123 45 67" all reached a visitor as written. This screen reads a text the way a person does: it deletes what is
# hidden, decodes and folds what is escaped or compatibility-styled, and then judges every TWIN of it (each reading a person
# could take from it). It RETURNS the cleaned text, never the original, and withholds the whole text (returns "") on the
# first hit. Every decision is a function of the cleaned text, so screening twice is screening once.
#
# Names are judged by ``namesafe.has_name`` on the text as it stands and on each twin. Contact details are judged by this
# module's own readers plus the address, handle and profile patterns of ``contact`` (``AT``, ``HANDLE``, ``PROFILE_LINK``):
# ``safe_text`` on every twin would run ``contact.has_contact`` once per twin, and two of its parts are wrong for a scout's
# text: ``AT`` backtracks cubically on a long hyphenated run (``"a-" * 1000`` took 10.3 s, measured 2026-09-30), and ``phone``
# reads opening hours ("08.00-17.00") as a phone number. A text with a run of over ``_MAX_RUN`` word characters is
# therefore withheld before any pattern reads it.
#
# What it does NOT do, on purpose (documented residuals): read a name that is not on ``namesafe``'s list with no role
# word beside it, or a surname alone; ROT13 or a string written backwards (no reader sees a name in them); letters spaced
# one apart with no wider gap between the words ("A N D E R S K A R L S S O N": one unbroken run is one word); an all-capitals
# name with nothing between its parts ("ANDERSKARLSSON"); an address or a phone number spelled in words in a language not
# listed here; a surname-first name is read only when its surname ends like a Nordic or German one ("Karlsson Anders"
# and "Karlsson, Anders" are withheld, "Smith, John" is read as written). It over-blocks by design what reads as a name once
# its hyphen, underscore or camel-case boundary is a space ("Sophia-Antipolis", "MarkLogic", "Karl-Marx-Allee"): the
# caller's ``allow`` set vouches for those, as it does for "Sophia Antipolis".

SCREEN_MAX_CHARS = 2000     # a longer text is withheld: no title, label or headline is that long
_MAX_RUN = 128              # the longest unbroken word/URL-segment run a text may hold (see ``_hostile``)


def _hidden(ch: str) -> bool:
    """A character a reader does not see: a format character (Cf: zero-width, bidi controls, joiners, the soft hyphen, the
    BOM), a tag character, a variation selector, the combining grapheme joiner, the Mongolian vowel separator, the Arabic
    letter mark, a Hangul or Khmer filler, or a lone surrogate."""
    o = ord(ch)
    if o < 0x80:
        return False
    if ch in _EXTRA_HIDDEN or 0xE0000 <= o <= 0xE007F or 0xFE00 <= o <= 0xFE0F or 0xE0100 <= o <= 0xE01EF:
        return True
    return unicodedata.category(ch) in ("Cf", "Cs")


_EXTRA_HIDDEN = frozenset("\u034f\u00ad\u180e\u061c\u115f\u1160\u17b4\u17b5\u3164\uffa0")
_CONTROLS = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")   # C0 and C1, less tab, line feed, carriage return
_RLO = "\u202e"
_EXOTIC_SPACES = re.compile(r"[^\S \t\n\r]")      # no-break, ideographic, thin ...: any space but the ordinary ones


def _strip(text: str) -> str:
    """``text`` with every hidden character (and stray control character) removed."""
    text = _CONTROLS.sub("", text)
    if text.isascii():
        return text
    return "".join(ch for ch in text if not _hidden(ch))


def _reverse_overrides(text: str) -> str:
    """What a reader SEES of text inside a right-to-left override (U+202E ... U+202C): the segment reversed."""
    if _RLO not in text:
        return text
    parts = text.split(_RLO)
    out = [parts[0]]
    for part in parts[1:]:
        segment, sep, rest = part.partition("\u202c")
        out.append(segment[::-1])
        out.append(rest if sep else "")
    return "".join(out)


# Letters written as symbols that NFKC leaves alone: small capitals, and the negative-circled, negative-squared and
# regional-indicator alphabets. Each is the capital letter it looks like.
_SMALL_CAPITALS = {0x1D00: "A", 0x0299: "B", 0x1D04: "C", 0x1D05: "D", 0x1D07: "E", 0xA730: "F", 0x0262: "G", 0x029C: "H",
                   0x026A: "I", 0x1D0A: "J", 0x1D0B: "K", 0x029F: "L", 0x1D0D: "M", 0x0274: "N", 0x1D0F: "O", 0x1D18: "P",
                   0xA7AF: "Q", 0x0280: "R", 0xA731: "S", 0x1D1B: "T", 0x1D1C: "U", 0x1D20: "V", 0x1D21: "W", 0x028F: "Y",
                   0x1D22: "Z"}
_LOOKALIKES: dict[int, str] = dict(_SMALL_CAPITALS)
for _base in (0x1F150, 0x1F170, 0x1F1E6):
    for _i in range(26):
        _LOOKALIKES[_base + _i] = chr(65 + _i)
_LOOKALIKES.update({0x3002: ".", 0xFE12: ".", 0x2024: "."})


def _fold(text: str) -> str:
    """The text as a reader takes it: compatibility forms folded (full-width, mathematical, circled, superscript, the
    ideographic full stop), look-alike alphabets folded, every decimal digit of every script an ASCII digit."""
    t = unicodedata.normalize("NFKC", text)
    if t.isascii():
        return t
    out: list[str] = []
    for ch in t:
        if ord(ch) < 0x80:
            out.append(ch)
        elif ord(ch) in _LOOKALIKES:
            out.append(_LOOKALIKES[ord(ch)])
        elif unicodedata.category(ch) == "Nd":
            out.append(str(unicodedata.digit(ch)))
        else:
            out.append(ch)
    return "".join(out)


def _decode(text: str) -> str:
    """HTML entities and percent-escapes undone, at most twice (an entity of an escape of a character is still a
    character to a browser and to a person)."""
    cur = text
    for _ in range(2):
        nxt = unquote(html.unescape(cur))
        if nxt == cur:
            break
        cur = nxt
    return cur


_RUN = re.compile(r"[\w.+\-]{%d,}" % (_MAX_RUN + 1))


def _hostile(reading: str) -> bool:
    """A run of more than ``_MAX_RUN`` word characters, dots, plus signs and hyphens: no title is written like that, and
    it is exactly the input that sends the address pattern of ``phiuto.contact`` (``AT``) into cubic backtracking
    (measured 2026-09-30: ``"a-" * 1000`` took 10.3 s). It is withheld before any pattern reads it."""
    return _RUN.search(reading) is not None


def _readings(raw: str) -> tuple[str, list[str]]:
    """(the cleaned text, the distinct folded readings a person could take from it). The cleaned text is what a caller
    gets back: the original less its hidden characters. Every decision is a function of it, never of the original, so a
    text that was let through screens the same the second time."""
    cleaned = _strip(raw)
    reads = [cleaned]
    if _EXOTIC_SPACES.search(cleaned):
        reads.append(_EXOTIC_SPACES.sub("", cleaned))       # a word broken by a space that is not one: "And\u3000ers"
    decoded = _decode(cleaned)
    if decoded != cleaned:
        reads.append(_strip(decoded))
    if _RLO in raw:
        reads.append(_strip(_reverse_overrides(raw)))
    seen: dict[str, None] = {}
    for r in reads:
        seen.setdefault(_fold(r), None)
    return cleaned, list(seen)


# ── name twins ───────────────────────────────────────────────────────────────────────────────────────────────────────

_LETTER = r"[^\W\d_]"
# A run of three or more single letters set one apart by ONE separator ("A n d e r s", "A.n.d.e.r.s", "A-N-D-E-R-S"): the
# letters of one word. A wider gap ("s  K") is the gap between two words and ends the run.
_SPACED = re.compile(rf"(?<!{_LETTER})({_LETTER})([ .\-_\u00b7\u2022])({_LETTER})(?:\2{_LETTER})+(?!{_LETTER})")
_SEPARATORS = re.compile(r"[ .\-_\u00b7\u2022]")
# Punctuation that joins the parts of one written name without a space: hyphens, dashes, underscores, dots, middle dots.
_JOINERS = re.compile(r"[\-_.\u00b7\u2022\u2027\u22c5\u2219\u30fb\u2010-\u2015\u2212\u2e3a\u2e3b\ufe58]")
_WHITESPACE = re.compile(r"\s")


def _join_letters(text: str) -> str:
    return _SPACED.sub(lambda m: _SEPARATORS.sub("", m.group(0)), text)


_CAMEL_WORD = re.compile(r"[^\W\d_]{4,}")


def _camel(text: str, allow: frozenset[str]) -> str:
    """A space at every lower-to-upper boundary, and before the last capital of an acronym that a word follows:
    "AndersKarlsson" is "Anders Karlsson", "CEOAnders" is "CEO Anders". A word the caller vouches for stays whole
    ("MarkLogic" beside ``allow_set("MarkLogic")``)."""
    fold = _deps()[1].fold

    def split(m: re.Match[str]) -> str:
        word = m.group(0)
        if fold(word) in allow:
            return word
        out: list[str] = []
        for i, ch in enumerate(word):
            if i and ((word[i - 1].islower() and ch.isupper()) or (
                    i >= 2 and ch.isupper() and word[i - 1].isupper() and word[i - 2].isupper()
                    and i + 1 < len(word) and word[i + 1].islower())):
                out.append(" ")
            out.append(ch)
        return "".join(out)
    return _CAMEL_WORD.sub(split, text)


_LEET = {"0": "o", "3": "e", "4": "a", "5": "s", "7": "t"}
_LEET_WORD = re.compile(r"[^\W_]+")
_LEET_SYMBOL = re.compile(r"(?<=[^\W\d_])@(?=[^\W\d_])|(?<=[^\W\d_])\$")


def _leet(text: str, one: str) -> str:
    """"4nders K4rlsson": a digit inside a word of three or more letters stands for the letter it looks like, a capital at
    the start of the word or beside capitals."""
    table = {**_LEET, "1": one}

    def word(m: re.Match[str]) -> str:
        w = m.group(0)
        if sum(c.isalpha() for c in w) < 3:
            return w
        rest_upper = all(c.isupper() for c in w if c.isalpha())
        return "".join(table[c].upper() if c in table and (i == 0 or rest_upper) else table.get(c, c)
                       for i, c in enumerate(w))
    return _LEET_SYMBOL.sub(lambda m: "a" if m.group(0) == "@" else "s", _LEET_WORD.sub(word, text))


# Diminutives that are not on ``namesafe``'s list of given names, each read as the given name it shortens. Only words
# that are not ordinary words too ("Bill", "Rob", "Sandy" are left out).
_NICKNAMES = re.compile(
    r"(?<![^\W\d_])(?:andy|andi|bob|bobby|jim|jimmy|dan|danny|sam|sammy|pete|johnny|liz|jenny|becky|kathy|katie|mandy|"
    r"cindy|tammy|terry|larry|barry|gary|harry|jerry|kenny|ronnie|billy|nicky|timmy|freddie|teddy|charlie|joey|davey|"
    r"stevie|robbie|micky|mickey|jonny|chrissy|betty|peggy|patty|wendy|debbie)(?![^\W\d_'’])", re.I)


def _nicknames(text: str) -> str:
    def stand_in(m: re.Match[str]) -> str:
        w = m.group(0)
        return "ANDERS" if w.isupper() else "Anders" if w[0].isupper() else "anders"
    return _NICKNAMES.sub(stand_in, text)


# "A. Karlsson": a single initial and a capitalised word is a first name and a surname. The words after which a single
# capital and a full stop are a label, not an initial ("Plan B. Stockholm", "Series A. Nordic").
_INITIAL = re.compile(rf"(?<!{_LETTER})({_LETTER})\.( ?)({_LETTER})(?={_LETTER}{{2}})")
_LABEL_BEFORE = re.compile(
    r"(?:series|plan|option|vitamin|class|type|grade|level|tier|phase|round|part|section|appendix|version|model|"
    r"category|group|team|unit|serie|klass|typ|nivå|del|steg|grupp|alternativ|runde|stufe|gruppe|klasse|teil|"
    r"vaihe|osa|ryhmä|série|niveau|phase|groupe|partie)\s+$", re.I)


def _initials(text: str) -> str:
    def expand(m: re.Match[str]) -> str:
        if not (m.group(1).isupper() and m.group(3).isupper()) or _LABEL_BEFORE.search(text[max(0, m.start() - 16):m.start()]):
            return m.group(0)
        return "Anna " + m.group(3)
    return _INITIAL.sub(expand, text)


_WORDS = re.compile(r"[^\W\d_]+")
_PAIR_GAP = re.compile(r" {1,2}|, {0,2}")
# A surname's ending in the registers this scout reads (Swedish, Norwegian, Danish, Finnish, German): the surname-first
# order "Karlsson Anders", "Karlsson, Anders" is read only after a word that ends like one. Any capitalised word before a
# given name would make "Mumbai, India" and "Atlanta, Georgia" names.
_SURNAME_ENDING = re.compile(r"(?:sson|ssen|son|sen|dotter|dottir|nen|berg|bergh|str[o\u00f6]m|gren|qvist|quist|stedt|mann|meyer)$",
                             re.I)


def _name_twins(reading: str, allow: frozenset[str]) -> tuple[list[str], str]:
    """The readings a person could take from ``reading`` that ``namesafe`` alone does not make: the whitespace closed, the
    spaced-out letters joined, the joining punctuation turned into spaces, the camel-case boundaries opened, leet digits,
    nicknames and initials read as the names they stand for."""
    spaced = _WHITESPACE.sub(" ", reading)
    joined = _join_letters(spaced)
    opened = _camel(joined, allow)
    unjoined = _JOINERS.sub(" ", joined)
    both = _camel(unjoined, allow)
    twins = [reading, spaced, joined, opened, unjoined, both, _initials(joined), _nicknames(both)]
    if any(c.isdigit() or c in "@$" for c in both):
        twins.append(_leet(both, "i"))
        if "1" in both:
            twins.append(_leet(both, "l"))
    return twins, both


def _swapped_pair(text: str, allow: frozenset[str], known: set[str] | frozenset[str]) -> bool:
    """"Karlsson Anders", "Karlsson, Anders": two capitalised words side by side, read in the other order. Each pair is
    judged alone, so what stands beside it cannot change the verdict."""
    _, namesafe = _deps()
    toks = list(_WORDS.finditer(text))
    for a, b in zip(toks, toks[1:]):
        if (a.group(0)[0].isupper() and b.group(0)[0].isupper() and _SURNAME_ENDING.search(a.group(0))
                and _PAIR_GAP.fullmatch(text[a.end():b.start()])):
            if namesafe.has_name(f"{b.group(0)} {a.group(0)}", allow, known):
                return True
    return False


def _name_hit(raw: str, cleaned: str, readings: list[str], allow: frozenset[str],
              known: set[str] | frozenset[str]) -> bool:
    _, namesafe = _deps()
    # The text as it stands first: ``namesafe`` reads a zero-width SPACE (U+200B, U+2060, U+FEFF) as the gap it shows, which
    # the cleaned text, with it deleted, no longer has ("ANDERS<ZWSP>KARLSSON" is two words to a reader).
    if namesafe.has_name(raw, allow, known) or namesafe.has_name(cleaned, allow, known):
        return True
    tried: set[str] = set()
    for reading in readings:
        twins, both = _name_twins(reading, allow)
        for twin in twins:
            if twin and twin not in tried:
                tried.add(twin)
                if namesafe.has_name(twin, allow, known):
                    return True
        if _swapped_pair(both, allow, known):
            return True
    return False


# ── contact ──────────────────────────────────────────────────────────────────────────────────────────────────────────

_AT_WORDS = r"(?:at|ät|snabel-?\s?a|snabela|arobase|arroba|klammeraffe)"
_DOT_WORDS = r"(?:dot|punkt|prik|point|piste|pisteen)"
_BRACKET_AT = re.compile(rf"(?<!\s)\s*[\[({{<]\s*{_AT_WORDS}\s*[\])}}>]\s*", re.I)
_BRACKET_DOT = re.compile(rf"(?<!\s)\s*[\[({{<]\s*{_DOT_WORDS}\s*[\])}}>]\s*", re.I)
_WORD_AT = re.compile(r"(?<=\w)\s+(?:(?:snabel-?a|snabela|klammeraffe|arobase|arroba)\s+(?=\w)|\u00e4t\s+(?=[\w-]+\.[\w-]+))", re.I)
_WORD_DOT = re.compile(rf"(?<=\w)\s+{_DOT_WORDS}\s+(?=\w)", re.I)
_WORD_SLASH = re.compile(r"(?<=\w)\s+(?:slash|snedstreck|skråstreck)\s+(?=\w)", re.I)
# ``contact.AT`` can only match where one of these stands; the hint keeps its slowest alternative away from a text with none.
_AT_HINT = re.compile(r"@|(?<![^\W_])(?:at|\u00e4t|dot|snabel-?a)(?![^\W_])|[\[({<]\s*(?:at|\u00e4t|snabel-?a)", re.I)
_TIGHT = re.compile(r"(?<!\s)\s*([@./])\s*")
_EMAIL = re.compile(r"[\w.+'’-]+@[\w-]+(?:\.[\w-]+)*\.[^\W\d_]{2,}")


def _spelled(text: str) -> str:
    """"anders (at) gmail [dot] com", "anders snabel-a gmail punkt com", "linkedin dot com slash in ...": the symbols."""
    text = _BRACKET_AT.sub("@", text)
    text = _BRACKET_DOT.sub(".", text)
    text = _WORD_AT.sub("@", text)
    text = _WORD_DOT.sub(".", text)
    return _WORD_SLASH.sub("/", text)


# A page of a host where a person's own page lives, that ``contact.PROFILE_HOSTS`` does not list.
_MORE_PROFILE_HOSTS = ("lnkd.in", "linked.in", "keybase.io", "about.me", "mastodon.online", "mstdn.social", "fosstodon.org",
                       "hachyderm.io", "threads.com", "orcid.org", "gravatar.com", "vk.com", "weibo.com", "line.me",
                       "behance.net", "dribbble.com", "zoom.us")
_MORE_PROFILES = re.compile(
    r"(?<![^\W_])(?:" + "|".join(re.escape(h) for h in _MORE_PROFILE_HOSTS) + r")/[^\s/]"
    r"|(?<![^\W_])[\w-]+\.bsky\.(?:social|app)(?![^\W_])", re.I)
# "in/anders-karlsson": the path of a LinkedIn profile without its host. A slug is a person's when it reads as a name, ends
# in LinkedIn's id suffix, or the text names LinkedIn ("Log in/out" and "plug-in/extension" are prose).
_BARE_IN = re.compile(r"(?<![\w.\-/])in/([\w%.\-]{2,})", re.I)
_LINKEDIN_ID = re.compile(r"-[0-9a-f]{5,}$|\d{4,}$", re.I)
_SCHEME = re.compile(
    r"(?<![^\W_])(?:" + "|".join(r"[\t\r\n]*".join(re.escape(c) for c in w) for w in ("javascript", "vbscript", "livescript"))
    + r")\s*:(?!\s)"
    r"|(?<![^\W_])mailto\s*:\s*\S"
    r"|(?<![^\W_])(?:callto|sms|smsto|sip|sips|facetime|tel)\s*:\s*(?:[+\d(]|//)"
    r"|(?<![^\W_])data\s*:(?:(?:text|image|application|audio|video|font|multipart|message|model)/[\w.+-]+)?(?:;[\w=.+-]+)*[;,]"
    r"|(?<![^\W_])(?:file|ftp|wss?)\s*:\s*//|(?<![^\W_])blob\s*:\s*(?:https?|null)", re.I)


def _profile_hit(r: str, tight: str) -> bool:
    contact, namesafe = _deps()
    if contact.PROFILE_LINK.search(tight) or _MORE_PROFILES.search(tight):
        return True
    m = _BARE_IN.search(tight)
    if m is None:
        return False
    slug = m.group(1)
    if "linkedin" in r.casefold() or _LINKEDIN_ID.search(slug):
        return True
    words = [w for w in re.split(r"[\-_.%\d]+", slug) if w]
    return len(words) >= 2 and namesafe.has_name(" ".join(w.capitalize() for w in words))


# Numbers. A span is digits in groups, one to three separators apart ("070 - 123 45 67", "(070) 123 4567", "+46(0)70...").
_SPAN = re.compile(r"(?<![\w.,/=])(?<![^\W_]-)\+?\(?\d+(?:[ ()./\-\u2010-\u2014]{1,3}\d+)*")
_DIGITS = re.compile(r"\d+")
_COUNTRY_CODES = frozenset("30 31 32 33 34 36 39 40 41 43 44 45 46 47 48 49 351 352 353 354 358 370 371 372".split())
_MONEY_AFTER = re.compile(
    r"\s?(?:kr\b|sek\b|nok\b|dkk\b|eur\b|usd\b|gbp\b|chf\b|isk\b|pln\b|[€$£%]|kronor|mkr\b|tkr\b|msek\b|mnok\b|"
    r"mdkk\b|meur\b|musd\b|mn\b|mio\b|bn\b|mdr\b|miljon|miljard|million|billion|procent|percent|prosent|prozent|prosenttia)",
    re.I)
_MONEY_BEFORE = re.compile(r"(?:[€$£]|\b(?:sek|usd|eur|nok|dkk|gbp)) ?$", re.I)
_NANP = re.compile(r"(?<![\w.,/=+-])(?:1[ .\-]?)?(?:\([2-9]\d{2}\)[ .\-]?|[2-9]\d{2}[ .\-])\d{3}[ .\-]\d{4}(?![\w-])")
_PERSONNUMMER = re.compile(
    r"(?<![\w.,/=+-])(?:19|20)?(\d{2})(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01]|[6-8]\d|9[01])[-+]?(\d{4})(?![\w-])")
_CUE = re.compile(
    r"(?<![^\W_])(?:tel(?:efon|efone|efonnr|éphone)?\.?|tlf\.?|phone|ph\.|ring|mobil(?:e|nummer)?|mob\.?|direkt(?:nummer)?|"
    r"direct|fax|call|cell|gsm|handy|portable|puhelin|puh\.?|whatsapp|sms)"
    r"[\s:.=-]{0,4}\+?\(?\d(?:[ ().\-\u2010-\u2014/]*\d){5,}(?!\w)", re.I)
_DIGIT_WORDS = {
    **dict.fromkeys(("zero", "noll", "nolla", "null", "nul", "zéro"), "0"),
    **dict.fromkeys(("one", "ett", "en", "eins", "ein", "yksi", "un", "une"), "1"),
    **dict.fromkeys(("two", "två", "zwei", "to", "kaksi", "deux"), "2"),
    **dict.fromkeys(("three", "tre", "drei", "kolme", "trois"), "3"),
    **dict.fromkeys(("four", "fyra", "vier", "fire", "neljä", "quatre"), "4"),
    **dict.fromkeys(("five", "fem", "fünf", "funf", "viisi", "cinq"), "5"),
    **dict.fromkeys(("six", "sex", "sechs", "seks", "kuusi"), "6"),
    **dict.fromkeys(("seven", "sju", "sieben", "syv", "seitsemän", "sept"), "7"),
    **dict.fromkeys(("eight", "åtta", "åtte", "acht", "otte", "kahdeksan", "huit"), "8"),
    **dict.fromkeys(("nine", "nio", "ni", "neun", "yhdeksän", "neuf"), "9"),
}
_DIGIT_WORD_RUN = 7


def _luhn(digits: str) -> bool:
    total = 0
    for i, c in enumerate(digits):
        n = int(c) * (2 if i % 2 == 0 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


def _orgnr(digits: str) -> bool:
    """A Swedish organisationsnummer: ten digits, the third at least 2 (a 0 or 1 there is a birth month), Luhn."""
    return len(digits) == 10 and digits[2] >= "2" and _luhn(digits)


def _dateish(groups: list[str]) -> bool:
    """"2026-09-29 10", "01.10.2026", "29/09/2026": a year with at most day, month and hour numbers beside it."""
    return any(len(g) == 4 and g[:2] in ("19", "20") for g in groups) and all(
        (len(g) == 4 and g[:2] in ("19", "20")) or len(g) <= 2 for g in groups)


def _time_range(groups: list[str]) -> bool:
    """"08.00-17.00": opening hours, four numbers of at most two digits that read as two clock times."""
    return (len(groups) == 4 and all(len(g) <= 2 for g in groups) and int(groups[0]) <= 24 and int(groups[2]) <= 24
            and int(groups[1]) < 60 and int(groups[3]) < 60)


def _thousands(groups: list[str]) -> bool:
    """"12 345 678": a first group of up to three digits, then groups of three: an amount, not a phone number."""
    return len(groups) >= 2 and len(groups[0]) <= 3 and all(len(g) == 3 for g in groups[1:])


def _money_near(r: str, start: int, end: int) -> bool:
    return bool(_MONEY_AFTER.match(r, end)) or bool(_MONEY_BEFORE.search(r, max(0, start - 6), start))


def _span_is_phone(r: str, m: re.Match[str]) -> bool:
    end = m.end()
    if end < len(r) and (r[end].isalnum() or r[end] == "_"):
        return False                                    # digits inside an identifier ("0123456789abcdef")
    span = m.group(0)
    groups = _DIGITS.findall(span)
    total = sum(len(g) for g in groups)
    if total < 7 or total > 15 or _dateish(groups) or _time_range(groups):
        return False
    first = groups[0]
    if span.startswith("+"):
        return not _money_near(r, m.start(), end) and (first in _COUNTRY_CODES or not _thousands(groups))
    if first.startswith("0"):                           # a trunk zero: 070-123 45 67, 08-123 456 78, 0701234567, 0046 70 ...
        if len(groups) == 1:
            return total >= 7
        return not (len(first) == 1 and "." in span)    # "0.12.34.56" is a version, "0.125-0.375" a range of decimals
    if _money_near(r, m.start(), end):
        return False
    if first in _COUNTRY_CODES and 10 <= total <= 13 and not _thousands(groups) and len(groups) != 2:
        return True                                     # a country code without its plus: "46 70 123 45 67", "46701234567"
    if len(groups) == 1 and 10 <= total <= 15:
        digits = groups[0]
        if total == 10:
            return not _orgnr(digits)
        if total == 12 and ((digits.endswith("01") and _orgnr(digits[:10])) or (digits.startswith("16") and _orgnr(digits[2:]))):
            return False                                # an organisationsnummer with its VAT suffix, or in its 12-digit form
        if total == 13 and digits[:3] in ("978", "979"):
            return False                                # an ISBN
        if total == 14 and digits[:2] in ("19", "20") and "01" <= digits[4:6] <= "12" and "01" <= digits[6:8] <= "31" and digits[8:10] < "24":
            return False                                # a timestamp: 20260929101500
        return True
    return False


def _digit_words(r: str) -> bool:
    """"zero seven zero one two three four five six seven": a phone number spelled out."""
    run = 0
    last_end = 0
    for m in _WORDS.finditer(r):
        if m.group(0).casefold() in _DIGIT_WORDS and (run == 0 or re.fullmatch(r"[\s,.\-]*", r[last_end:m.start()])):
            run += 1
            if run >= _DIGIT_WORD_RUN:
                return True
        else:
            run = 1 if m.group(0).casefold() in _DIGIT_WORDS else 0
        last_end = m.end()
    return False


def _number_hit(r: str) -> bool:
    if any(c.isdigit() for c in r):
        for m in _SPAN.finditer(r):
            if _span_is_phone(r, m):
                return True
        for m in _CUE.finditer(r):
            groups = _DIGITS.findall(re.sub(r"^\D+", "", m.group(0)))
            if not _dateish(groups) and not _time_range(groups):
                return True
        if _NANP.search(r):
            return True
        for m in _PERSONNUMMER.finditer(r):
            if _luhn(m.group(1) + m.group(2) + m.group(3) + m.group(4)):
                return True
    return _digit_words(r)


def _contact_hit(readings: list[str]) -> bool:
    contact, _ = _deps()
    for r in readings:
        spelled = _spelled(r)
        tight = _TIGHT.sub(r"\1", spelled)
        if (_AT_HINT.search(r) and contact.AT.search(r)) or contact.HANDLE.search(r):
            return True
        if (_EMAIL.search(tight) or _profile_hit(r, tight) or _SCHEME.search(r)
                or _number_hit(r)):
            return True
        # the forms the public projection's net reads and this screen's own readers do not (review 2026-10-07): an at-sign
        # in braces or as a bracketed "a" ("anna{@}acme.se", "matti(a)yritys.fi"), the Norwegian "krøllalfa", a dot in
        # brackets, and a Norwegian or Danish number after its label ("Tlf.nr.: 22 12 34 56", "M: 412 34 567")
        if ((contacted := contact.spelled_out(r)) != r and contact.AT.search(contacted)) or contact.cued_phone(r):
            return True
    return False


# ── the public functions ─────────────────────────────────────────────────────────────────────────────────────────────


def _judge(text: object) -> tuple[str, list[str]] | None:
    """(cleaned text, readings), or None when the text cannot be judged in bounded time: not a string, longer than
    ``SCREEN_MAX_CHARS``, or holding a run of more than ``_MAX_RUN`` word characters."""
    if not isinstance(text, str) or len(text) > SCREEN_MAX_CHARS:
        return None
    cleaned, readings = _readings(text)
    if _hostile(text) or any(_hostile(r) for r in readings):
        return None
    return cleaned, readings


def _vouchers(allow: object, known: object) -> tuple[frozenset[str], set[str] | frozenset[str]]:
    return (allow if isinstance(allow, frozenset) else frozenset(allow or ())), (known if known is not None else frozenset())


def name_shaped(text: str, allow: frozenset[str] = frozenset(), known: set[str] | frozenset[str] = frozenset()) -> bool:
    """Does ``text`` name a person under ANY twin of it (see the section comment)? ``allow`` and ``known`` are
    ``namesafe.has_name``'s: what the caller vouches for, and the names the run has seen. A text this screen cannot
    judge in bounded time (not a string, over ``SCREEN_MAX_CHARS``, a run of over 128 word characters) counts as
    name-shaped: it is withheld, never passed unread."""
    judged = _judge(text)
    if judged is None:
        return True
    allow, known = _vouchers(allow, known)
    return bool(judged[0]) and _name_hit(text, judged[0], judged[1], allow, known)


def contact_shaped(text: str) -> bool:
    """Does ``text`` carry a contact detail under any reading of it: an e-mail address (also spaced, spelled out, escaped),
    a handle, a link to a profile, a phone number (also spelled in digit words), a personnummer, or an active scheme
    (``javascript:``, ``mailto:``, ``data:`` ...)? An unjudgeable text counts as contact-shaped, as in
    :func:`name_shaped`."""
    judged = _judge(text)
    return True if judged is None else bool(judged[0]) and _contact_hit(judged[1])


def screen_text(text: str, allow: frozenset[str] = frozenset(), known: set[str] | frozenset[str] = frozenset()) -> str:
    """The second screen over one string of third-party text that leaves a module: ``""`` when it names a person or carries
    a contact detail (whole, never cut around the hit) or cannot be judged in bounded time, else the text with its hidden
    characters removed - never the original. Idempotent: ``screen_text(screen_text(x)) == screen_text(x)``."""
    judged = _judge(text)
    if judged is None:
        return ""
    cleaned, readings = judged
    allow, known = _vouchers(allow, known)
    if not cleaned or _name_hit(text, cleaned, readings, allow, known) or _contact_hit(readings):
        return ""
    return cleaned


# ── a URL that names a person ─────────────────────────────────────────────────────────────────────────────────────────
#
# Why (independent verifier, 2026-09-30): ``namesafe.safe_url`` reads a slug given-first and only where its words are
# lower-case letters between hyphens, so ``/karlsson.anders``, ``/karlsson_anders``, ``/karlsson-anders-1234`` and the same
# beside a Lever uuid or a Greenhouse id passed every URL guard of the extras, while the very pair is withheld as TEXT
# ("Karlsson Anders"). :func:`slug_names_someone` reads a URL's path and query values the way :func:`name_shaped` reads a
# text: each segment is cut into words at ``- _ . +`` and at digits (a hex or uuid piece, and a pure number, is no word),
# each word is Title-cased, and every pair of neighbours is judged given-first AND surname-first. A pair, not the whole
# phrase: a role word beside two unknown words is a person in a TEXT ("Manager Strategic Alliances") and an ordinary job
# slug in a URL. Documented residuals: a lone surname ("/karlsson"); a given name ``namesafe`` does not list
# ("/zoltan-varga"); a name split across two path segments ("/karlsson/anders"); a separator that is none of ``- _ . +``
# or a digit (an ideographic full stop joins the two words into one: "karlsson。anders" is "Karlssonanders").

URL_MAX_CHARS = 2000        # a longer URL is not judged (and counts as naming someone): no page a scout cites is that long
URL_MAX_SEGMENTS = 40       # path segments, query values and the fragment, together
_URL_MAX_WORDS = 300        # words judged per URL; more counts as naming someone
_SLUG_SPLIT = re.compile(r"[\-_.+;\s]+")
_SLUG_DIGITS = re.compile(r"\d+")
_SLUG_HEX = re.compile(r"[0-9a-f]+", re.I)
_SLUG_CAMEL = re.compile(r"(?<=[a-z\u00df-\u00ff])(?=[A-Z\u00c0-\u00de])")
# Particles that only ever sit inside a surname. "de", "av", "den", "la", "di" ... are also ordinary words ("chef-de-projet",
# "lansering-av-ny-produkt"), and a role word before two more words reads as a person in a text: they get no triple.
_SLUG_PARTICLES = frozenset("von van der af zu vom zum zur ten ter bin ibn".split())
_SLUG_PATH_SPLIT = re.compile(r"/+")


def _slug_hexlike(token: str) -> bool:
    """A piece of a uuid, a hash or an id: hex digits with at least one digit ("8f3e2a10", "1234"), or eight hex letters."""
    return _SLUG_HEX.fullmatch(token) is not None and (len(token) >= 8 or any(c.isdigit() for c in token))


def _slug_words(segment: str) -> list[str]:
    words: list[str] = []
    for token in _SLUG_SPLIT.split(segment):
        if not token or _slug_hexlike(token):
            continue
        for piece in _SLUG_DIGITS.split(token):
            for word in _SLUG_CAMEL.sub(" ", piece).split():
                word = "".join(ch for ch in word if ch.isalpha())
                if word:
                    words.append(word[:1].upper() + word[1:].lower())
    return words


def slug_names_someone(url: str, allow: frozenset[str] = frozenset(), known: set[str] | frozenset[str] = frozenset()) -> bool:
    """Does the path or a query value of ``url`` name a person: a pair of neighbouring words that :func:`name_shaped` reads as
    one, given-first or surname-first, in any slug spelling (``karlsson-anders``, ``karlsson.anders``, ``karlsson_anders``,
    ``karlsson+anders``, ``Karlsson-Anders-1234``, ``AndersKarlsson``, percent-escaped or with hidden characters)? The host is
    not read. ``allow`` vouches for words as in :func:`name_shaped`; a word of ``known`` names a person alone. Not a string, a
    URL over ``URL_MAX_CHARS`` characters, one with over ``URL_MAX_SEGMENTS`` segments or ``300`` words, or one that will not
    parse, counts as naming someone (withheld, never passed unread). Bounded: a 100 000-character URL returns at once."""
    if not isinstance(url, str) or len(url) > URL_MAX_CHARS:
        return True
    allow, known = _vouchers(allow, known)
    decoded = _strip(_decode(_strip(url)))
    try:
        parts = urlsplit(decoded)
        parts.port  # noqa: B018 - raises ValueError on a malformed port
    except ValueError:
        return True
    pieces = [parts.path, parts.fragment]
    pieces += [value or key for key, value in parse_qsl(parts.query, keep_blank_values=True)]
    segments = [seg for piece in pieces for seg in _SLUG_PATH_SPLIT.split(piece) if seg]
    if len(segments) > URL_MAX_SEGMENTS:
        return True
    tried: set[str] = set()
    total = 0
    for segment in segments:
        words = _slug_words(segment)
        total += len(words)
        if total > _URL_MAX_WORDS:
            return True
        candidates: list[str] = []
        if known:
            candidates.extend(words)
        for i in range(len(words) - 1):
            a, b = words[i], words[i + 1]
            if len(a) >= 2 and len(b) >= 2:
                candidates.append(f"{a} {b}")
                if b.lower() in _SLUG_PARTICLES and i + 2 < len(words):
                    candidates.append(f"{a} {b} {words[i + 2]}")
        for phrase in candidates:
            if phrase not in tried:
                tried.add(phrase)
                if name_shaped(phrase, allow, known):
                    return True
    return False


__all__ = ["LANES", "SourceRow", "SCREEN_MAX_CHARS", "URL_MAX_CHARS", "URL_MAX_SEGMENTS", "contact_shaped", "name_shaped",
           "quietly", "screen_text", "slug_names_someone"]
