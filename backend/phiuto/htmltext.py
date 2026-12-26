"""HTML → what a person would see, plus the links and published contact routes.

Hand-written on ``html.parser`` instead of pulling a parsing library: the job is
bounded (visible text, anchors, a few ``<meta>`` values) and the text this
produces is what the **grounding check** compares against — so it has to be text
we fully understand, not a library's idea of it.

Grounding (``identity/12`` R5): every value a model extracts must be a verbatim
substring of the page's visible text, after whitespace/quote normalisation. It is
the deterministic defence against both hallucination and prompt injection — a
page can *say* anything, but it cannot make us record something it did not say.
"""

from __future__ import annotations

import codecs
import json
import math
import re
import unicodedata
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from itertools import chain
from urllib.parse import unquote, urldefrag, urljoin, urlparse

# The encodings a web page may name (WHATWG Encoding Standard, its labels without case or punctuation: "ISO_8859-2" and
# "iso8859-2" are one), read as browsers read them: "iso-8859-1" and "ascii" mean windows-1252, whose quotes and dashes such
# pages carry. The name is a stranger's, so nothing outside this list is handed to Python, which also knows codecs that are
# no page's: "punycode" takes time quadratic in the page, minutes for one of 2.5 MB, on the event loop every run shares.
_ENCODINGS = {
    **dict.fromkeys(("utf8", "unicode11utf8"), "utf-8"),
    **dict.fromkeys(("iso88591", "iso885911987", "latin1", "l1", "ascii", "usascii", "ansix341968", "cp819"), "cp1252"),
    **{f"iso8859{n}": f"iso8859-{n}" for n in (2, 3, 4, 5, 6, 7, 8, 10, 13, 14, 15, 16)},
    **{f"latin{n}": f"iso8859-{part}" for n, part in ((2, 2), (3, 3), (4, 4), (6, 10), (9, 15))},
    **{name: f"iso8859-{part}" for name, part in (("cyrillic", 5), ("arabic", 6), ("greek", 7), ("hebrew", 8), ("iso88598i", 8))},
    **{f"{family}125{n}": f"cp125{n}" for family in ("windows", "cp") for n in range(9)},
    **dict.fromkeys(("iso88599", "latin5"), "cp1254"),
    **dict.fromkeys(("windows874", "cp874", "tis620", "iso885911"), "cp874"), **dict.fromkeys(("ibm866", "cp866"), "cp866"),
    **dict.fromkeys(("koi8r", "koi8"), "koi8_r"), **dict.fromkeys(("koi8u", "koi8ru"), "koi8_u"),
    **dict.fromkeys(("macintosh", "macroman"), "mac_roman"), "maccyrillic": "mac_cyrillic",
    "eucjp": "euc_jp", "iso2022jp": "iso2022_jp", **dict.fromkeys(("shiftjis", "sjis", "windows31j", "ms932"), "cp932"),
    **dict.fromkeys(("euckr", "ksc56011987", "ksc5601", "windows949"), "cp949"),
    **dict.fromkeys(("big5", "big5hkscs"), "big5hkscs"), **dict.fromkeys(("gb2312", "gbk", "gb18030"), "gb18030"),
    **dict.fromkeys(("utf16", "utf16le"), "utf-16-le"), "utf16be": "utf-16-be",
}
_BYTE_ORDER_MARKS = ((codecs.BOM_UTF8, "utf-8"), (codecs.BOM_UTF16_LE, "utf-16-le"), (codecs.BOM_UTF16_BE, "utf-16-be"))
# Where a page's encoding is stated: the header, its own ``<meta>`` (never a ``charset=`` of a script, a link or a comment),
# an XML declaration
_IN_HEADER = re.compile(rb"""charset\s*=\s*["']?\s*([A-Za-z0-9_.:+-]{1,40})""", re.I)
_IN_META = re.compile(rb"""<meta\b[^<>]*?\bcharset\s*=\s*["']?\s*([A-Za-z0-9_.:+-]{1,40})""", re.I)
_IN_XML = re.compile(rb"""\A\s*<\?xml\b[^<>]*?\bencoding\s*=\s*["']\s*([A-Za-z0-9_.:+-]{1,40})""", re.I)
_COMMENT = re.compile(rb"<!--.*?(?:-->|\Z)", re.S)
_STATED_WITHIN = 4096           # bytes of the page searched for its own statement


def _codec(name: str) -> str:
    """Python's codec for the encoding ``name`` a page states, "" for one that is no page's."""
    return _ENCODINGS.get(re.sub(r"[^a-z0-9]", "", name.lower()).removeprefix("x"), "")


def decode_page(body: bytes, content_type: str = "") -> str:
    """The text of a page's bytes, in the order a browser decides it: a byte-order mark, the header's charset, the page's
    own declaration, then UTF-8 — and windows-1252 for a page that declares nothing and is not UTF-8."""
    for mark, codec in _BYTE_ORDER_MARKS:
        if body.startswith(mark):
            return body[len(mark):].decode(codec, "replace")
    head = _COMMENT.sub(b"", body[:_STATED_WITHIN])
    for stated, place in ((_IN_HEADER, content_type.encode("ascii", "replace")), (_IN_META, head), (_IN_XML, head)):
        found = stated.search(place)
        known = _codec(found.group(1).decode("ascii")) if found else ""
        if known and not (place is head and known.startswith("utf-16")):       # read as ASCII a moment ago, so it is not
            return body.decode(known, "replace")
    try:
        return body.decode("utf-8")
    except UnicodeDecodeError as exc:
        # a transfer cut off at the size limit may end inside a character: still UTF-8
        return body.decode("utf-8" if exc.start >= len(body) - 3 else "cp1252", "replace")


# Below this much visible text a page is an SPA shell or a parked domain, not a site.
# Deliberately low: a real one-page company site can be under 200 characters.
MIN_READABLE_CHARS = 120
# What a quote needs to be EVIDENCE for a claim (Q1 item 1): at least this many characters and this many words. A
# shorter one is grounded by accident, not by evidence — "Hallsta" is on every page about Hallsta and says nothing
# about whether Hallsta fits a criterion. A name or a title is not a quote and keeps its own, shorter test ("VD" is a
# Swedish title: ``people._title_on_page``). The playbook (``strategy``) reads the same rule from here.
MIN_QUOTE = 12
MIN_QUOTE_WORDS = 2
# Every format character (Unicode category Cf): the soft hyphen a CMS puts inside "Hållbarhetschef", zero-width
# spaces and joiners, the word joiner, the byte-order mark, the bidi controls. Invisible on the page and in a quote, so
# never a difference between them (Q1 item 16). Written out as code-point ranges (Unicode 15.1, Python 3.13): reading
# all 1.1 million code points for them cost every process about 50 ms at import (review M-11). A test holds the list
# to the running Python's own tables, so a Unicode upgrade that adds one fails there, not silently here.
_CF_RANGES = (
    (0x00AD, 0x00AD), (0x0600, 0x0605), (0x061C, 0x061C), (0x06DD, 0x06DD), (0x070F, 0x070F), (0x0890, 0x0891),
    (0x08E2, 0x08E2), (0x180E, 0x180E), (0x200B, 0x200F), (0x202A, 0x202E), (0x2060, 0x2064), (0x2066, 0x206F),
    (0xFEFF, 0xFEFF), (0xFFF9, 0xFFFB), (0x110BD, 0x110BD), (0x110CD, 0x110CD), (0x13430, 0x1343F),
    (0x1BCA0, 0x1BCA3), (0x1D173, 0x1D17A), (0xE0001, 0xE0001), (0xE0020, 0xE007F),
)
_INVISIBLE = re.compile("[" + "".join(f"{re.escape(chr(low))}-{re.escape(chr(high))}"
                                      for low, high in _CF_RANGES) + "]")
# The published date a page states for machines (review M-7): the <meta> names and properties a news page uses (and
# the microdata ``itemprop="datePublished"``). A page lists a bounded number of them (a news index: one per article).
_DATE_META = frozenset({"article:published_time", "og:published_time", "pubdate", "publishdate", "publish_date",
                        "date", "dc.date", "dc.date.issued", "dcterms.created", "dcterms.issued"})
_MAX_DATES = 50
# Two ways pages also write those dates, both turned into ``YYYY-MM-DD``: eight digits ("20261110") and the form mail
# and feeds use (RFC 2822, "Tue, 10 Nov 2026 09:00:00 +0100"). Anything else is kept as written.
_COMPACT_DATE = re.compile(r"(\d{4})(\d{2})(\d{2})(?=$|[T ])")
_RFC2822_DATE = re.compile(r"(?:[A-Za-z]{3,9},\s*)?\d{1,2}[\s-]+[A-Za-z]{3,9}[\s-]+\d{4}\s+\d{1,2}:\d{2}")
# JSON-LD is a stranger's data: a bounded number of bounded blocks and of nodes in each, and only the two date keys of
# what the page is about are taken — an object at the top of a block or of its @graph, or such an object's mainEntity. A
# date further in (a list of related articles, a comment, a review) is something else's.
_LD_TYPE = "application/ld+json"
_LD_MAX_BLOCKS, _LD_MAX_CHARS, _LD_MAX_NODES = 8, 128_000, 200
_LD_PAGE_TYPES = ("article", "posting", "page", "report", "release", "creativework")      # the ends of their names
# a modification dates the page only as a correction of what it published: later, it is an editor's or a template's touch
_LD_CORRECTION_DAYS = 31
# A consent banner is what a visitor clicks away, not what the company says: left out of what models read. Matched on
# id and class names, the common consent tools' among them
_BANNER_MARKS = ("cookie", "consent", "onetrust", "cybot", "didomi", "usercentrics", "cmplz", "cky-")
_BANNER_TAGS = frozenset({"div", "section", "aside", "dialog", "form", "ul", "ol", "p", "span"})
_STATE_START = ("has-", "with-", "no-", "is-", "js-")          # a state flag on a page wrapper, not the banner itself
_STATE_END = ("-accepted", "-enabled", "-given", "-set")
_CONSENT_TOOLS = ("onetrust", "cybot", "didomi", "usercentrics", "cky-")      # their own elements, never a page's wrapper
_BANNER_READINGS = 3          # a page whose "banners" wrap it is read again, once for each of two nested wrappers
_NEVER_IN_A_BANNER = frozenset({"h1", "main", "article"})      # found inside one: it was a wrapper, keep all of it
_MAX_LIST_LINES = 500

_SKIP = {"script", "style", "noscript", "template", "svg", "iframe", "object", "canvas"}
_CHROME = {"nav", "header", "footer", "aside", "form"}
# …and the part of the chrome that is menu labels and form fields, which no model should read as the page's words
_CHROME_NOISE = {"nav", "form"}
_BLOCK = {
    "p", "div", "section", "article", "main", "br", "li", "ul", "ol", "tr", "td", "th",
    "table", "h1", "h2", "h3", "h4", "h5", "h6", "header", "footer", "nav", "aside",
    "blockquote", "figure", "figcaption", "address", "dd", "dt", "dl", "hr", "form",
}
# inline elements that are word boundaries in practice (menus, name/title spans, table-less grids).
# Not strong/em/b/i: those are used mid-word (drop caps), where a space would break grounding.
_INLINE_BREAK = {"a", "span", "button", "label", "time", "small"}
# "Logo of Acme" and "Acme – logo". The suffix is stripped without a pattern: one that ends in "logo" after a run of
# separators backtracks over the run from each position in it, quadratic in a string the page writes (review 2026-10-06:
# a 2.5 MB page of 240-character alts cost seconds of parser CPU).
_LOGO_PREFIX = re.compile(r"(?i)^(logo|logotype|logotyp)\s+(of|for|för)\s+")
_LOGO_WORDS = ("logotype", "logotyp", "logo")
_LOGO_SEPARATORS = " -–—:"          # and whitespace, which a squashed text holds only as single spaces
_MIN_LOGO, _MAX_LOGO, _MAX_LOGOS, _MAX_LOGO_WORDS = 2, 60, 80, 5
_LOGO_ATTR_MAX = _MAX_LOGO + len("logotype för ") + len(" – logotype")      # the longest name kept, decorated
_NOT_A_NAME = re.compile(r"://|@|[:;!?]|\.\s|\.$")
_GENERIC_ALT = {"logo", "image", "photo", "icon", "picture", "bild", "banner", "avatar", "close", "menu", "search",
                "arrow", "hero", "placeholder"}
_FORWARDS_TO = re.compile(r"url\s*=\s*['\"]?([^'\"\s]+)", re.I)       # <meta http-equiv="refresh" content="0; url=/sv/">
_VOID = {"br", "hr", "img", "input", "meta", "link", "source", "area", "base", "col", "wbr"}


@dataclass
class Link:
    url: str
    text: str


@dataclass
class Page:
    url: str
    title: str = ""
    description: str = ""
    lang: str = ""
    text: str = ""          # everything visible — what grounding checks against
    main_text: str = ""     # visible text minus nav/header/footer — what models read
    # what ``main_text`` left out and a reader would not call a menu: the header, sidebar and footer text, minus <nav> and
    # <form>. A hero line in a <header>, a "Trusted by" strip in an <aside>, a footer's address and registration number.
    # "" when ``main_text`` IS the whole text (the page was too short to stand without its chrome)
    side_text: str = ""
    links: list[Link] = field(default_factory=list)
    emails: list[str] = field(default_factory=list)
    phones: list[str] = field(default_factory=list)
    script_srcs: list[str] = field(default_factory=list)
    generator: str = ""
    # what the page's images say they are (``alt`` / ``title``): a customer wall is often logos and nothing else. Never
    # part of ``text`` — it is not what a visitor reads — so only the seller-customer read grounds a name on it
    logo_names: list[str] = field(default_factory=list)
    # dates the page states for machines, as written or as ``YYYY-MM-DD`` (:func:`_machine_date`): <time datetime>
    # values, the published time in its head and its JSON-LD's ``datePublished`` / ``dateModified``
    dates: list[str] = field(default_factory=list)
    # those of them that say when the page itself was published (never a <time> or a modification)
    published: list[str] = field(default_factory=list)
    # the lines of ``main_text`` that stand in a list item
    list_lines: list[str] = field(default_factory=list)

    @property
    def looks_rendered_client_side(self) -> bool:
        return len(self.text) < 400 and len(self.script_srcs) >= 3


class _Extractor(HTMLParser):
    def __init__(self, base_url: str, content: set[tuple[int, int]]) -> None:
        super().__init__(convert_charrefs=True)
        self._content = content                     # where "banners" stand that turned out to hold the page itself
        self._banner_at, self._sure_banner = (0, 0), False
        self.banners: list[tuple[tuple[int, int], int]] = []    # each doubtful one that closed: where, and how much it said
        self.readable = 0                           # characters outside the chrome, banners included
        self.base = base_url
        self.page = Page(url=base_url)
        self._skip = 0
        self._chrome = 0
        self._noise = 0
        self._in_title = False
        self._all: list[str] = []
        self._main: list[str] = []
        self._side: list[str] = []
        self._a_href: str | None = None
        self._a_text: list[str] = []
        self._plain: list[str] = []                 # everything but consent banners
        self._li: list[str] = []
        self._in_li = False
        self._ld: list[str] | None = None           # the JSON-LD block being read
        self._ld_size = self._ld_blocks = 0
        self._banner_tag, self._banner_depth = "", 0
        self._held: list[tuple[str, int, int]] = []     # an open banner's text, with where each piece would have gone

    # -- helpers
    def _date(self, value: str, *, published: bool = False) -> None:
        value = _machine_date(value)
        if value and len(self.page.dates) < _MAX_DATES:
            self.page.dates.append(value)
        if value and published and len(self.page.published) < _MAX_DATES:
            self.page.published.append(value)

    def _structured_dates(self) -> None:
        if self._ld is None or self._ld_size > _LD_MAX_CHARS:     # a block over the cap is not read at all
            return
        for node in _ld_main_objects("".join(self._ld)):
            published, modified = (_machine_date(v) if isinstance(v, str) else ""
                                   for v in (node.get("datePublished"), node.get("dateModified")))
            self._date(published, published=True)
            if _corrects(published, modified):
                self._date(modified)
            if len(self.page.dates) >= _MAX_DATES:
                return

    def _logo(self, value: str) -> None:
        squashed = _squash(value)
        # bound the attribute before anything else reads it: a page controls this string (2.5 MB of dashes froze the
        # shared event loop), and a real name with "logo" written before or after it is short
        if len(squashed) > _LOGO_ATTR_MAX:
            return
        name = _without_logo_words(squashed)
        # a company's name, not a sentence: an alt text that runs to a line of prose is a caption (or an instruction
        # to a model, which the image controls in the untrusted-text tests keep out of every prompt) — dropped
        if (_MIN_LOGO <= len(name) <= _MAX_LOGO and len(name.split()) <= _MAX_LOGO_WORDS
                and not _NOT_A_NAME.search(name) and name.casefold() not in _GENERIC_ALT
                and name not in self.page.logo_names and len(self.page.logo_names) < _MAX_LOGOS):
            self.page.logo_names.append(name)

    def _emit(self, s: str) -> None:
        self._all.append(s)
        if not self._chrome:
            self.readable += len(s.strip())
        if self._banner_depth:
            self._held.append((s, self._chrome, self._noise))
            return
        self._keep(s, self._chrome, self._noise)
        if self._in_li and not self._chrome:
            self._li.append(s)

    def _keep(self, s: str, chrome: int, noise: int) -> None:
        self._plain.append(s)
        if not chrome:
            self._main.append(s)
        elif not noise:
            self._side.append(s)

    def _release(self) -> None:
        """The open "banner" is not one (a wrapper of the page, or mark-up never closed): its text is the page's."""
        held, self._held, self._banner_depth = self._held, [], 0
        for piece in held:
            self._keep(*piece)

    def _item(self, inside: bool) -> None:
        self._in_li = inside
        self._li.append("\n")

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k: (v or "") for k, v in attrs}
        if tag == "html" and a.get("lang"):
            self.page.lang = a["lang"].split("-")[0].lower()
        if tag == "meta":
            name = (a.get("name") or a.get("property") or "").lower()
            if name in {"description", "og:description"} and not self.page.description:
                self.page.description = a.get("content", "").strip()
            if name == "generator":
                self.page.generator = a.get("content", "").strip()
            if name in _DATE_META or a.get("itemprop", "").lower() == "datepublished":
                self._date(a.get("content", ""), published=True)
            if a.get("http-equiv", "").lower() == "refresh" and (ahead := _FORWARDS_TO.search(a.get("content", ""))):
                self._add_link(ahead.group(1), "")
            return
        if (tag == "script" and not self._skip and self._ld_blocks < _LD_MAX_BLOCKS
                and a.get("type", "").split(";")[0].strip().lower() == _LD_TYPE):
            self._ld, self._ld_size = [], 0
            self._ld_blocks += 1
        if tag == "time" and not self._skip:     # in a <template>, <noscript> or <svg>: no visitor reads it (review m-5)
            self._date(a.get("datetime", ""))
        if tag == "script" and a.get("src"):
            src = _joined(self.base, a["src"])
            if src:
                self.page.script_srcs.append(src)
        if tag == "base" and a.get("href"):
            self.base = _joined(self.base, a["href"]) or self.base
        if tag == "img" and not self._skip:
            self._logo(a.get("alt", "") or a.get("title", ""))
        if tag in _SKIP:
            self._skip += 1
            return
        if tag in _VOID:
            if tag == "br":
                self._emit("\n")
            return
        if tag == "title":
            self._in_title = True
        if self._banner_depth:
            if tag == self._banner_tag:
                self._banner_depth += 1
            elif tag in _NEVER_IN_A_BANNER:
                self._release()
        elif tag in _BANNER_TAGS and _is_banner(a) and self.getpos() not in self._content:
            self._banner_tag, self._banner_depth = tag, 1
            self._banner_at, self._sure_banner = self.getpos(), _is_sure_banner(tag, a)
        if tag in {"li", "ul", "ol"}:
            self._item(tag == "li")
        if tag in _CHROME:
            self._chrome += 1
            if tag in _CHROME_NOISE:
                self._noise += 1
        if tag in _BLOCK:
            self._emit("\n")
        elif tag in _INLINE_BREAK:
            self._emit(" ")
        if tag == "a":
            href = a.get("href", "").strip()
            self._a_href, self._a_text = href, []
            low = href.lower()
            if low.startswith("mailto:"):
                self.page.emails.extend(mailto_addresses(href))
            elif low.startswith("tel:"):
                self.page.phones.append(href[4:].strip())

    def handle_endtag(self, tag: str) -> None:
        if tag == "script" and self._ld is not None:
            self._structured_dates()
            self._ld = None
        if tag in _SKIP:
            self._skip = max(0, self._skip - 1)
            return
        if tag == "title":
            self._in_title = False
        if self._banner_depth and tag == self._banner_tag:
            self._banner_depth -= 1
            if not self._banner_depth:
                if not self._sure_banner:
                    said = sum(len(piece.strip()) for piece, chrome, _noise in self._held if not chrome)
                    self.banners.append((self._banner_at, said))
                self._held.clear()                  # closed: its words stay out
        if tag in {"li", "ul", "ol"}:
            self._item(False)
        if tag in _CHROME:
            self._chrome = max(0, self._chrome - 1)
            if tag in _CHROME_NOISE:
                self._noise = max(0, self._noise - 1)
        if tag in _BLOCK:
            self._emit("\n")
        elif tag in _INLINE_BREAK:
            self._emit(" ")
        if tag == "a" and self._a_href is not None:
            href = self._a_href
            if href and not href.lower().startswith(("mailto:", "tel:", "javascript:", "#")):
                self._add_link(href, _squash(" ".join(self._a_text)))
            self._a_href = None

    def _add_link(self, href: str, text: str) -> None:
        absolute = _joined(self.base, href)
        if absolute and _scheme(absolute) in {"http", "https"}:
            self.page.links.append(Link(url=absolute, text=text))

    def handle_data(self, data: str) -> None:
        if self._ld is not None:
            if self._ld_size <= _LD_MAX_CHARS:
                self._ld.append(data)
            self._ld_size += len(data)
        if self._skip:
            return
        if self._in_title:
            self.page.title += data
            return
        self._emit(data)
        if self._a_href is not None:
            self._a_text.append(data)


def _machine_date(value: str) -> str:
    value = value.strip()[:64]
    try:
        if compact := _COMPACT_DATE.match(value):
            return date(int(compact[1]), int(compact[2]), int(compact[3])).isoformat()
        if _RFC2822_DATE.match(value):
            return parsedate_to_datetime(value).date().isoformat()
    except (TypeError, ValueError, IndexError, OverflowError):
        pass
    return value[:40]


def _ld_main_objects(block: str) -> Iterator[dict[str, object]]:
    """The objects of one JSON-LD block that the page can be about; none when the block cannot be read."""
    block = block.strip()
    start = block.find("[" if block.startswith("[") else "{")        # past a CDATA or comment wrapper
    if start < 0:
        return
    try:
        stack = [json.JSONDecoder(strict=False).raw_decode(block, start)[0]]
    except (ValueError, RecursionError):        # a broken or absurdly nested block dates nothing
        return
    budget = _LD_MAX_NODES
    while stack and budget:
        node = stack.pop()
        budget -= 1
        if isinstance(node, list):
            stack.extend(reversed(node[:budget]))
        elif isinstance(node, dict):
            stack.append(node.get("@graph"))
            kinds = node.get("@type") or ""
            if any(not k or str(k).casefold().endswith(_LD_PAGE_TYPES)
                   for k in (kinds if isinstance(kinds, list) else [kinds])):
                stack.append(node.get("mainEntity"))
                yield node


def _corrects(published: str, modified: str) -> bool:
    try:
        days = (date.fromisoformat(modified[:10]) - date.fromisoformat(published[:10])).days
    except ValueError:
        return False
    return 0 <= days <= _LD_CORRECTION_DAYS


def _is_banner(attrs: dict[str, str]) -> bool:
    """Does an element's id or class name a consent banner? A state flag a page wrapper carries ("has-cookie-bar",
    "cookies-accepted") does not."""
    names = f"{attrs.get('id', '')[:200]} {attrs.get('class', '')[:500]}".lower()
    if not any(mark in names for mark in _BANNER_MARKS):      # asked of every element: the cheap test first
        return False
    return any(any(mark in name for mark in _BANNER_MARKS) and not name.startswith(_STATE_START)
               and not name.endswith(_STATE_END) for name in names.split())


def _is_sure_banner(tag: str, attrs: dict[str, str]) -> bool:
    """Is it a banner however much it says: a dialog, or a consent tool's own element?"""
    names = f"{attrs.get('id', '')[:200]} {attrs.get('class', '')[:500]}".lower()
    return (tag == "dialog" or attrs.get("role", "").lower() in {"dialog", "alertdialog"}
            or attrs.get("aria-modal", "").lower() == "true" or any(tool in names for tool in _CONSENT_TOOLS))


def _joined(base: str, href: str) -> str:
    """``href`` made absolute against ``base``, without its fragment — or "" when either cannot be parsed. One
    malformed address ("http://[bad", an IPv6 bracket never closed) raises ``ValueError`` in ``urljoin``; raised inside
    the parser it ended the whole page, every link and every word after it (Q1 item 4). It costs its own link only."""
    try:
        return urldefrag(urljoin(base, href)).url
    except ValueError:
        return ""


def _scheme(url: str) -> str:
    try:
        return urlparse(url).scheme
    except ValueError:
        return ""


def _squash(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _without_logo_words(squashed: str) -> str:
    """A :func:`_squash`-ed alt text without "Logo of" before the name and "logo" after it, with the separators before
    that ("Acme AB – Logotype" is "Acme AB"). Linear: :data:`_LOGO_PREFIX` is anchored, the rest is ``endswith`` and
    ``rstrip``."""
    name = _LOGO_PREFIX.sub("", squashed)
    for word in _LOGO_WORDS:
        before = name[:-len(word)]
        if name[-len(word):].lower() == word and not (before[-1:].isalnum() or before[-1:] == "_"):
            return before.rstrip(_LOGO_SEPARATORS)          # a whole word only: "Acmelogo" is a name
    return name


def _blocks(parts: list[str]) -> str:
    raw = "".join(parts)
    lines = [_squash(line) for line in raw.split("\n")]
    out: list[str] = []
    for line in lines:
        if line and (not out or out[-1] != line):
            out.append(line)
    return "\n".join(out)


def _parsed(html: str, url: str, content: set[tuple[int, int]]) -> _Extractor:
    parser = _Extractor(url, content)
    try:
        parser.feed(html)
        parser.close()
    except Exception:  # a malformed page still yields whatever was parsed so far
        pass
    if parser._banner_depth:
        parser._release()
    return parser


def extract(html: str, url: str) -> Page:
    content: set[tuple[int, int]] = set()
    parser = _parsed(html, url, content)
    for _again in range(_BANNER_READINGS - 1):
        # a "banner" that holds most of the page's text is a wrapper with a cookie word in its class, not a banner
        most = {at for at, said in parser.banners if said * 2 > parser.readable}
        if not most:
            break
        content |= most
        parser = _parsed(html, url, content)
    page = parser.page
    page.title = _squash(page.title)
    page.text = _blocks(parser._all)
    main = _blocks(parser._main)
    if len(main) >= 200:
        page.main_text, page.side_text = main, _blocks(parser._side)
    else:
        plain = _blocks(parser._plain)
        # nothing readable beside the banner: better the whole page than none of it
        page.main_text = plain if len(plain) >= MIN_READABLE_CHARS else page.text
    page.list_lines = [line for line in _blocks(parser._li).split("\n") if line][:_MAX_LIST_LINES]
    seen: set[str] = set()
    unique: list[Link] = []
    for link in page.links:
        if link.url not in seen:
            seen.add(link.url)
            unique.append(link)
    page.links = unique
    page.emails = sorted({e.lower() for e in page.emails})
    return page


# ── grounding ────────────────────────────────────────────────────────────────

_QUOTES = str.maketrans({
    "‘": "'", "’": "'", "‚": "'", "“": '"', "”": '"', "„": '"', "«": '"', "»": '"',
    "–": "-", "—": "-", "‑": "-", "\u2010": "-", "\u2012": "-", "\u2212": "-", " ": " ", "​": "",
})


def normalise(s: str) -> str:
    s = unicodedata.normalize("NFKC", _INVISIBLE.sub("", s)).translate(_QUOTES)
    return re.sub(r"\s+", " ", s).strip().casefold()


def is_grounded(quote: str, visible_text: str, *, min_len: int = 3) -> bool:
    """True only when ``quote`` appears verbatim in the text we fetched ourselves. For a VALUE — a name, a town, a
    country; a claim's evidence is held to :func:`grounds_claim`."""
    q = normalise(quote).strip(" .,:;\"'")
    if len(q) < min_len:
        return False
    return q in normalise(visible_text)


_PLAIN_LETTERS = str.maketrans("åäöéèüøæ", "aaoeeuoa")


def fold_letters(text: str) -> str:
    """Case-folded, with the Nordic and accented letters a name is written with or without ("Åström", "Astrom") as
    their plain letter. The one fold that discovery's and research's name matching share (Q1 REVISION 3); the
    store's own fold is not this one — it keys erasure digests and never changes."""
    return text.casefold().translate(_PLAIN_LETTERS)


def grounds_claim(quote: str, visible_text: str) -> bool:
    """Is ``quote`` EVIDENCE for a claim — a verdict, a signal, a description: verbatim on the page, and long enough
    (:data:`MIN_QUOTE` characters, :data:`MIN_QUOTE_WORDS` words) to have been chosen for what it says rather than
    found by accident?"""
    q = normalise(quote).strip(" .,:;\"'")
    return len(q) >= MIN_QUOTE and len(q.split()) >= MIN_QUOTE_WORDS and q in normalise(visible_text)


_BEST_SENTENCES_TEXT_MAX = 150_000     # characters of a page looked at: a quote further down than this is not found


def best_sentences(claim: str, text: str, n: int = 3) -> list[str]:
    """Up to ``n`` sentences of visible text that lexically overlap with ``claim`` (two words or more, best first),
    each one only if it satisfies ``grounds_claim`` — verbatim, so a caller may quote it as evidence. Ties keep their
    order on the page. Lexical overlap finds the sentences worth judging; it does not say any of them supports the
    claim, which is what a caller that quotes one must still ask."""
    claim_words = {w.casefold() for w in re.findall(r"\w+", claim) if len(w) > 3}
    if not claim_words:
        return []
    text = text[:_BEST_SENTENCES_TEXT_MAX]
    # the page is normalised ONCE: ``grounds_claim`` normalises its whole text each call, which made this quadratic in the
    # number of sentences — seconds for a long page, on the event loop every run shares (a hostile page could stall it)
    haystack = normalise(text)
    scored: list[tuple[int, str]] = []
    seen: set[str] = set()
    for raw in re.split(r"(?<=[.!?\n])\s+", text):
        clean = raw.strip()
        if clean in seen:
            continue
        q = normalise(clean).strip(" .,:;\"'")
        if not (len(q) >= MIN_QUOTE and len(q.split()) >= MIN_QUOTE_WORDS and q in haystack):
            continue                                    # the same test ``grounds_claim`` makes, against the one haystack
        seen.add(clean)
        words = {w.casefold() for w in re.findall(r"\w+", clean) if len(w) > 3}
        overlap = len(claim_words & words)
        if overlap >= 2:
            scored.append((overlap, clean))
    scored.sort(key=lambda pair: -pair[0])          # stable: the first of equals on the page stays first
    return [sentence for _overlap, sentence in scored[:n]]


# ── small deterministic extractors ───────────────────────────────────────────

_ORGNR = re.compile(r"(?<!\d)(\d{6})\s?[-–]?\s?(\d{4})(?!\d)")
_ORG_HINT = re.compile(r"org(?:ani[sz]ations?)?[.\s-]*(?:nr|nummer|number|no)|reg\.?\s*(?:nr|no)|corporate identity", re.I)
# A Swedish VAT number is the organisation number between "SE" and "01": it labels itself.
_SE_VAT = re.compile(r"(?<![^\W_])SE\s?(\d{6})\s?[-–]?\s?(\d{4})\s?01(?!\d)")
# Linear on purpose. Without the look-behind and the possessive ``++`` the engine retries the
# local part from every start position: a fetched page with a 300,000-character run and no "@" cost
# minutes of CPU on the one event loop every client shares (measured 3.8 s at 40,000 characters,
# 1 ms with this form). The text comes from pages somebody else wrote.
_EMAIL = re.compile(r"(?<![A-Za-z0-9._%+\-])[A-Za-z0-9._%+\-]++@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")


def valid_orgnr(value: str) -> bool:
    """A Swedish organisationsnummer, *checked*: ten digits, the third at least 2 (a 0 or 1 there is a
    birth month — a personnummer, a person), and the last a Luhn check digit (Skatteverket SKV 709).
    A number that fails is a typo, a phone number or a person; it must not decide a criterion or key
    another source's lookup."""
    digits = re.sub(r"[\s\-–]", "", value or "")
    # ASCII digits only (Q1 item 9): ``isdigit`` says yes to "²", which ``int`` then refuses, and to fullwidth digits
    if not re.fullmatch(r"[0-9]{10}", digits) or digits[2] < "2":
        return False
    total = 0
    for i, c in enumerate(digits):
        n = int(c) * (2 if i % 2 == 0 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


# Words that are in a registered name but say nothing about WHICH company it is, dropped wherever they stand: the
# Swedish legal forms, every form of two letters (Finland's "Oy" and Estonia's "AS" are written first: "Oy Acme Ab"),
# and words a great many Swedish pages carry ("Svenska" is a language-switcher link on half of them).
_DROPPED = frozenset({
    "ab", "aktiebolag", "aktiebolaget", "publ", "hb", "kb", "ek", "för", "och", "the", "and", "of",
    "handelsbolag", "kommanditbolag",
    "oy",
    "svenska", "svensk", "sverige", "sweden", "swedish", "nordic", "nordiska", "norden",
    "scandinavia", "scandinavian", "group", "gruppen", "koncernen", "holding", "international",
})
# ...and the words a register writes AFTER the brand (Q1 review N-1): another country's legal form ("EQUINOR ASA",
# "Nokia Oyj", "Wärtsilä Oyj Abp", "Maersk ApS", "Acme GmbH"), a subsidiary's country or region ("Siemens Norge AS",
# "Acme Europe AB"), an association's form ("Lantmännen ekonomisk förening"). The Norwegian and Finnish registers set
# ``Company.name`` to such a name verbatim, and a page about the company prints the brand alone. Leading a name the same
# word IS the brand, so it is kept there: "SAS AB", "Sia Glass AB", "Europa Möbler AB" (dropping it left nothing, or a
# trade every page carries).
_AFTER_THE_BRAND = frozenset({
    "asa", "oyj", "abp", "aps", "ivs", "gmbh", "ohg", "ltd", "limited", "plc", "llc", "llp", "inc", "incorporated",
    "corp", "corporation", "sas", "sarl", "srl", "spa", "sro", "uab", "sia", "ehf", "ekonomisk", "förening",
    "norge", "norway", "danmark", "denmark", "finland", "suomi", "europe", "europa", "nordics",
    # two-letter forms that, LEADING a Swedish name, are the owner's initials ("AG Bygg AB", "SA Transport AB",
    # "LP Konsult AB"); written last they are another country's legal form ("Acme SA", "Siemens SE", "Acme AG").
    # Only Finland's "oy" commonly leads a Nordic registered name ("Oy Acme Ab"), so only it sits in ``_DROPPED``; "as"
    # and "ou" lead in Norway and Estonia but are Swedish owner initials too (measured on the register: 21 + 52 names),
    # so they follow the brand like the rest (Q1 N-2, review 3).
    "as", "ou", "ag", "kg", "bv", "nv", "sa", "sl", "se", "hf", "lp", "ug",
})
# Every form ``namesafe.LEGAL_FORMS`` knows is one of these: a test holds the two lists together, as namesafe imports
# this module and cannot be imported by it.
_NOT_DISTINCTIVE = _DROPPED | _AFTER_THE_BRAND


def _name_words(name: str) -> list[str]:
    """The words of a company name, normalised, that may say which company it is: :data:`_DROPPED` gone wherever it
    stands, :data:`_AFTER_THE_BRAND` everywhere but first."""
    words = [w for w in re.findall(r"[^\W_]+", normalise(name)) if w not in _DROPPED]
    return [w for i, w in enumerate(words) if not (i and w in _AFTER_THE_BRAND)]


def distinctive_words(name: str) -> list[str]:
    """The words of a company name that identify it, normalised: legal forms and filler dropped."""
    return [w for w in _name_words(name) if len(w) >= 3 and not w.isdigit()]


def company_anchor(name: str) -> str:
    """The one word a page must carry to be about this company. It used to be the name's first
    token, which for "AB Volvo"-style names is "AB" — two letters, which ``is_grounded`` never
    grounds, so every page was dropped — and for "Svenska …" a word nearly every Swedish page has."""
    words = distinctive_words(name)
    return words[0] if words else ""


def _starts_word(word: str) -> str:
    return rf"(?<![^\W\d_]){re.escape(word)}"


# Words a company name shares with thousands of others: trades and kinds of business, in Swedish and English. On a
# page they name an activity, not a company — "Bygg AB" is not named by a page about "Bygg Sverige AB", nor "Teknik
# Service AB" by "our technology and service" (Q1 item 6). Only :func:`names_company` reads this list:
# ``distinctive_words`` keeps them, so an anchor or a profile check that needs every word of a name still has them.
_GENERIC = frozenset({
    "bygg", "byggnad", "byggnads", "teknik", "tekniska", "tech", "technology", "technologies", "service", "services",
    "konsult", "konsulter", "consult", "consulting", "consultants", "partner", "partners", "verkstad", "verkstäder",
    "mekanik", "mekaniska", "industri", "industrier", "industries", "industrial", "entreprenad", "fastighet",
    "fastigheter", "transport", "logistik", "logistics", "system", "systems", "solutions", "lösningar", "handel",
    "trading", "data", "digital", "software", "mjukvara", "media", "design", "energi", "energy", "miljö", "invest",
    "finans", "finance", "management", "maskin", "maskiner", "elektro", "vvs", "måleri", "bemanning", "redovisning",
    "revision", "byrå", "company", "företag", "företaget",
})
# Below this length the word a page must carry is matched as a whole word (a genitive allowed), not as the start of
# one: "Hallsta" begins "Hallstakoncernen" and means it, "Acme" begins "Acmegruppen", another firm's name.
_LONE_WORD = 7


def names_company(name: str, domain: str, text: str) -> bool:
    """Is this page about THIS company?

    The words that say so are the name's first two TELLING words — words of three letters or more that are not a legal
    form, a subsidiary's country (:func:`_name_words`: "EQUINOR ASA" and "Siemens Norge AS" have one, review N-1),
    filler, or a trade every other name shares (:data:`_GENERIC`): a page about "Bygg Sverige AB" does not name
    "Bygg AB", nor "our technology and service" "Teknik Service AB" (Q1 item 6), nor one about "Atlas Copco" "Atlas
    Pumpar AB" (review I-2). Each must begin a word on the page — so a genitive or a compound ("Hallstas",
    "Hallstakoncernen") still counts and a word merely containing it ("Västhallstad") does not — and when it is short
    (below :data:`_LONE_WORD`) it must BE a word there, a genitive allowed ("SCA", "SCAs"; never "Scania" or
    "Acmegruppen"). A name with ONE telling word is named by it alone, short or not ("SCA", "Acme Nordic"): the brief's
    seven-letter floor for a lone word refused the short brands a newsroom credits (a departure the controller rules
    on). When the first word is too short to identify anyone ("IT-Konsult", "HR Partner", "4C Strategies"), EVERY word
    of the name must be on the page, the short ones as whole words. A name with no telling word at all is named by its
    domain alone: the page must print the company's registrable domain as a host, not inside a longer one
    ("mjukvara.se" is not in "bästamjukvara.se")."""
    hay = normalise(text)
    words = _name_words(name)
    telling = [w for w in words if len(w) >= 3 and w not in _GENERIC and not w.isdigit()]
    if words and len(words[0]) < 3:
        if all(re.search(_starts_word(w) + (r"(?![^\W\d_])" if len(w) < 3 else ""), hay) for w in words):
            return True
    elif telling and all(re.search(_starts_word(w) + (r"(?:s|'s|:s)?(?![^\W\d_])" if len(w) < _LONE_WORD else ""), hay)
                         for w in telling[:2]):
        return True
    return bool(domain) and re.search(rf"(?<![\w.-]){re.escape(domain.casefold())}(?![\w-])", hay) is not None


def find_orgnr(text: str) -> str:
    """A Swedish organisationsnummer, only when the page labels it as one — an
    unlabelled ten-digit number is as likely a phone number — or prints it as a VAT number."""
    labelled = (_ORGNR.search(text, m.end(), m.end() + 40) for m in _ORG_HINT.finditer(text))
    for hit in chain(labelled, _SE_VAT.finditer(text)):
        if hit and valid_orgnr(hit.group(1) + hit.group(2)):     # a typo, a phone number or a person: next label
            return f"{hit.group(1)}-{hit.group(2)}"
    return ""


def find_emails(text: str) -> list[str]:
    return sorted({m.group(0).lower().rstrip(".") for m in _EMAIL.finditer(text)})


# One address out of a ``mailto:`` link's list: a mailbox, one "@", a host — no space, no bracket, no second "@", so
# what a percent-escape decodes to (a line break, a second recipient, markup) is never stored as an address.
_MAILTO_ADDRESS = re.compile(r"""[^\s<>()\[\]"',;:@]++@[^\s<>()\[\]"',;:@]++""")
_MAILTO_MAX_ADDRESSES = 10          # one link's; a page that lists more in one href is not publishing a contact route
_MAX_ADDRESS = 254                  # RFC 5321


def mailto_addresses(href: str) -> list[str]:
    """The addresses a ``mailto:`` link writes to, as a mail program reads them: the scheme in any case, the list
    percent-decoded and split at "," and ";", "Name <a@b>" read as ``a@b``, the ``?subject=…`` query left out. An
    href of any other scheme, and a part that is not one plain address, give nothing."""
    href = href.strip()
    if href[:7].lower() != "mailto:":
        return []
    out: list[str] = []
    for part in re.split("[,;]", unquote(href[7:].split("?", 1)[0])):
        part = part.strip()
        if part.endswith(">") and "<" in part:
            part = part[part.rindex("<") + 1:-1].strip()
        if len(part) <= _MAX_ADDRESS and _MAILTO_ADDRESS.fullmatch(part):
            out.append(part)
            if len(out) == _MAILTO_MAX_ADDRESSES:
                break
    return out


def clip(text: str, limit: int) -> str:
    """Trim to a hard character cap on a line boundary (token caps, ``13`` §5)."""
    if len(text) <= limit:
        return text
    cut = text.rfind("\n", 0, limit)
    return text[: cut if cut > limit * 0.6 else limit] + "\n[…trimmed]"


# ── what of a long page to send a model ──────────────────────────────────────

_PASSAGE_CHARS = 400            # a passage: the page's lines gathered up to about this many characters
_SELECT_TEXT_MAX = 150_000      # characters of a page ranked: a passage further down is not found
_BM25_K1, _BM25_B = 1.5, 0.75
_GAP = "[…]"


def _stems(text: str) -> list[str]:
    """Words of three characters or more, cut to six: a crude stem that lets "hållbarhetschef" meet "hållbarhet"."""
    return [word[:6] for word in re.findall(r"\w{3,}", text.casefold())]


def _passages(text: str, size: int) -> list[str]:
    out: list[str] = []
    held = ""
    for line in text.split("\n"):
        start = 0
        while len(line) - start > size:             # one very long line: cut at a space, never copied whole again
            if held:
                out.append(held)
                held = ""
            cut = line.rfind(" ", start + size // 2, start + size)
            cut = cut if cut > 0 else start + size
            out.append(line[start:cut])
            start = cut + 1 if line[cut:cut + 1] == " " else cut
        rest = line[start:]
        if held and len(held) + 1 + len(rest) > size:
            out.append(held)
            held = ""
        held = f"{held}\n{rest}" if held else rest
    if held:
        out.append(held)
    return out


def select_passages(text: str, query: str, limit: int) -> str:
    """About ``limit`` characters of ``text``: its first passage, then the passages that answer ``query`` best (BM25
    over passages), then whatever else fits, all sent in the page's order with a mark where something was left out. A
    text within the limit is returned as it is. Deterministic. Every passage is the page's own words, so a quote taken
    from one is still grounded against the page."""
    if len(text) <= limit:
        return text
    passages = _passages(text[:_SELECT_TEXT_MAX], max(80, min(_PASSAGE_CHARS, limit // 4)))
    counts = [Counter(_stems(passage)) for passage in passages]
    lengths = [sum(count.values()) for count in counts]
    average = sum(lengths) / max(1, len(lengths)) or 1.0
    scores = [0.0] * len(passages)
    for term in sorted(set(_stems(query[:2000]))):      # sorted: the sum is the same in every process
        holding = [i for i, count in enumerate(counts) if term in count]
        idf = math.log(1 + (len(passages) - len(holding) + 0.5) / (len(holding) + 0.5))
        for i in holding:
            tf = counts[i][term]
            scores[i] += idf * tf * (_BM25_K1 + 1) / (tf + _BM25_K1 * (1 - _BM25_B + _BM25_B * lengths[i] / average))
    if not any(scores):
        return clip(text, limit)
    chosen: set[int] = set()
    room = limit
    for i in [0, *sorted(range(1, len(passages)), key=lambda i: (-scores[i], i))]:
        cost = len(passages[i]) + len(_GAP) + 2
        if cost <= room:
            chosen.add(i)
            room -= cost
    out: list[str] = []
    last = -1
    for i in sorted(chosen):
        if i != last + 1:
            out.append(_GAP)
        out.append(passages[i])
        last = i
    out.append("[…trimmed]")
    return "\n".join(out)
