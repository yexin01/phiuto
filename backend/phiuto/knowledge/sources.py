"""The sources of ONE turn: the single source type of the whole assistant, and the one road untrusted text takes to a model.

A :class:`SourceTable` lives for one turn and is discarded in the backend's ``finally``; nothing in it is logged or
serialised except through :meth:`SourceTable.wire_sources`, an allow-list of twelve scalar fields. The text a page
held and its normalised copy never leave server memory. IDs are per turn (``s1``, ``s2`` ...), plus ``own:<entry id>``
for a handbook entry and ``own:scout`` for the visitor's own run data.

``Source.kind`` and ``Source.tier`` are SET BY WHOEVER REGISTERS THE SOURCE (the trusted-source registry, in a later
phase, sets the tier of a page to its row's tier only when the row is verified), so this module never imports the
registry, and :meth:`SourceTable.bylines` is a pure function of those two fields. Pure: no file, no network, no clock.
"""

from __future__ import annotations

import re
import threading
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field

from .. import claimcheck, htmltext
from ..untrusted import shown, withhold_instructions
from .hygiene import drop_surrogates, normalise_text
from .limits import (AUTHORS_PER_SOURCE_MAX, FENCE_INPUT_MAX, FENCE_MAX_CHARS, FENCE_OUTPUT_MAX, NORMALISE_SLICE,
                     QUOTE_TEXT_MAX, SNIPPET_MAX, WIRE_URL_MAX)

# The closed vocabularies of the wire (knowledge spec 8.1 and 8.3). ``cls`` may also be "": a page off the registry
# has no evidence class.
KINDS = ("structured", "page", "snippet", "pack", "card", "handbook", "scout")
TIERS = ("A", "B", "C", "unreviewed", "own")
CLASSES = ("official", "law", "research", "survey", "vendor", "practitioner", "own")
ACCESSES = ("read", "reviewed", "link_only", "snippet", "own")
NOTICES = ("instructions_ignored", "source_unavailable", "module_stale", "ai_draft")
FIELD_STATUSES = ("stated", "inferred", "unknown")
VERIFIED_TIERS = ("A", "B", "C")                              # a verified registry row
OWN_KINDS = ("handbook", "scout")                              # Phiuto's own text: tier and access ``own``
SCOUT_ID = "own:scout"

# Number words, English and Swedish [S]. ``claimcheck.numbers`` reads digits only, so a claim that writes its figure as a
# word ("sixty-one percent", "two thirds", "tolv tusen") would be graded on its quote alone. Each such word a claim
# uses must stand on the page as a whole word (``claims`` checks it). "one", the ordinals and "percent" are left out:
# idiom or unit, not figure. The price: a claim that spells a figure in words over a page that spells it in digits is
# graded ``inferred``, never ``stated`` (spec question SQ17, a founder decision).
NUMBER_WORDS = frozenset(
    "two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen "
    "nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand million billion trillion dozen half "
    "halves thirds quarters twice "
    "två tre fyra fem sex sju åtta nio tio elva tolv tretton fjorton femton sexton sjutton arton nitton tjugo trettio "
    "fyrtio femtio sextio sjuttio åttio nittio hundra tusen miljon miljoner miljard miljarder dussin hälften halva "
    "tredjedelar fjärdedelar".split())
_SV_TENS = ("tjugo", "trettio", "fyrtio", "femtio", "sextio", "sjuttio", "åttio", "nittio")      # "sextioett" is one word
_SV_UNITS = ("", "en", "ett", "två", "tre", "fyra", "fem", "sex", "sju", "åtta", "nio")
_LETTERS = re.compile(r"[^\W\d_]+")
_SPACE = re.compile(r"\s")

_MUTABLE = frozenset({"cited", "withheld"})                    # the only public fields the turn sets after construction
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9:_.-]{0,63}\Z")
_DATE = re.compile(r"[0-9]{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12][0-9]|3[01])(?:T[0-9:.+Z-]{1,20})?\Z")
BYLINE_MAX = 200
_HOST = re.compile(r"[a-z0-9.-]{1,100}\Z")
_LINES = re.compile("\n|\U00002028|\U00002029")
# what ``untrusted.shown`` returns for a line addressed to a model; a test pins it so a change there shows here
_SHOWN_WITHHELD = "[text addressed to AI models was withheld]"


def own_id(entry_id: str) -> str:
    """The id of a handbook entry or a closed answer: ``own:<entry id>``."""
    return f"own:{entry_id}"


@dataclass(frozen=True)
class ScoutField:
    """One value out of the visitor's own scout, with the status the scout itself gave it."""
    text: str = field(repr=False)
    status: str

    def __post_init__(self) -> None:
        if self.status not in FIELD_STATUSES:
            raise ValueError(f"unknown scout field status: {self.status!r}")


@dataclass
class Source:
    """One thing the assistant may cite this turn. Fail-safe defaults: tier ``unreviewed``, access ``snippet``.

    ``text`` is the full visible text of a page (or the served text of a handbook entry or pack claim, or the scout
    tool outputs), kept in server memory for the verbatim check. It is never in ``repr``, never serialised.

    NOT FROZEN, on purpose (the one waiver of the frozen-value-object standard): mutable for exactly ``cited`` and
    ``withheld`` (set by ``mark_cited`` and ``fence``) and the private lazy caches. Every other field is sealed once
    validation has passed (``__setattr__``), so a later assignment cannot
    raise a tier or make a page ``own``; build a changed copy with ``dataclasses.replace``, which validates again."""
    id: str
    kind: str
    host: str = ""
    url: str = ""
    title: str = ""
    publisher: str = ""
    authors: tuple[str, ...] = ()
    tier: str = "unreviewed"
    cls: str = ""
    access: str = "snippet"
    fetched_at: str = ""
    reviewed_on: str = ""
    published: str = ""
    stale: bool = False
    withheld: int = 0
    capped: bool = False              # a verified row whose claims are capped at inferred (the Wikipedia rows)
    review: str = ""                  # a pack claim's own review: read | summary_only | inferred
    facts: tuple[str, ...] = ()       # structured sources only: the sentences an adapter's figures came from
    fields: tuple[ScoutField, ...] = ()   # the scout source only: each value with the status the scout gave it
    text: str = field(default="", repr=False)
    cited: bool = False
    licence: str = ""
    attribution: str = ""
    _norm: str | None = field(default=None, init=False, repr=False, compare=False)
    _figures: frozenset[str] | None = field(default=None, init=False, repr=False, compare=False)
    _stated: tuple[str, ...] | None = field(default=None, init=False, repr=False, compare=False)
    _stated_figures: frozenset[str] | None = field(default=None, init=False, repr=False, compare=False)
    _words: frozenset[str] | None = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if not _ID.match(self.id):
            raise ValueError(f"not a source id: {self.id!r}")
        for name, allowed in (("kind", KINDS), ("tier", TIERS), ("access", ACCESSES), ("cls", CLASSES + ("",))):
            if getattr(self, name) not in allowed:
                raise ValueError(f"unknown source {name}: {getattr(self, name)!r}")
        # Phiuto's own text, and only that, is tier and access ``own``: a registry bug that made a page ``own`` would
        # slip past every check on the three outside tiers
        if (self.kind in OWN_KINDS) != (self.tier == "own") or (self.kind in OWN_KINDS) != (self.access == "own"):
            raise ValueError(f"kind {self.kind!r} does not go with tier {self.tier!r} and access {self.access!r}")
        object.__setattr__(self, "_sealed", True)

    def __setattr__(self, name: str, value: object) -> None:
        if self.__dict__.get("_sealed") and name not in _MUTABLE and not name.startswith("_"):
            raise AttributeError(f"Source.{name} cannot be changed after construction")
        object.__setattr__(self, name, value)

    @property
    def norm_text(self) -> str:
        """``htmltext.normalise`` of the first :data:`QUOTE_TEXT_MAX` characters of ``text``, computed once, on first
        use (inside the backend's pooled ``answer.resolve``), never serialised or logged. At most ``QUOTE_TEXT_MAX``
        characters LONG, however much a character expands (see :func:`_normalise_bounded`)."""
        if self._norm is None:
            self._norm = _normalise_bounded(self.text)
        return self._norm

    @property
    def figures(self) -> frozenset[str]:
        """Every figure in ``norm_text``, spelled as ``claimcheck.number_key`` spells it; computed once."""
        if self._figures is None:
            self._figures = frozenset(claimcheck.numbers(self.norm_text))
        return self._figures

    @property
    def words(self) -> frozenset[str]:
        """Every number word in ``norm_text``; computed once."""
        if self._words is None:
            self._words = number_words(self.norm_text)
        return self._words

    @property
    def stated_figures(self) -> frozenset[str]:
        """Every figure in the stated fields of the scout source (a claim may be stated only on figures they hold)."""
        if self._stated_figures is None:
            self._stated_figures = frozenset(k for text in self.stated_norms for k in claimcheck.numbers(text))
        return self._stated_figures

    @property
    def stated_norms(self) -> tuple[str, ...]:
        """The normalised text of each scout field whose own status is stated (the scout source only)."""
        if self._stated is None:
            self._stated = tuple(htmltext.normalise(f.text[:QUOTE_TEXT_MAX]) for f in self.fields
                                 if f.status == "stated")
        return self._stated


def number_words(normalised: str) -> frozenset[str]:
    """The number words of a NORMALISED text, as whole words (``NUMBER_WORDS``, and a Swedish tens word with or without
    its unit: "sextioett")."""
    return frozenset(w for w in _LETTERS.findall(normalised)
                     if w in NUMBER_WORDS or any(w.startswith(t) and w[len(t):] in _SV_UNITS for t in _SV_TENS))


def _normalise_bounded(text: str) -> str:
    """``htmltext.normalise(text[:QUOTE_TEXT_MAX])``, computed in slices that end at whitespace and stopped once
    ``QUOTE_TEXT_MAX`` characters of OUTPUT exist: the bound is on what is kept, however much a character expands
    (U+FDFA becomes 18 letters), and no single ``normalise`` call is longer than ``NORMALISE_SLICE``. Equal to the
    one-call result unless a single word is longer than a slice. Linear in the input."""
    text = text[:QUOTE_TEXT_MAX]
    out: list[str] = []
    size = start = 0
    while start < len(text) and size < QUOTE_TEXT_MAX:
        end = min(len(text), start + NORMALISE_SLICE)
        if end < len(text):
            cut = max((m.start() for m in _SPACE.finditer(text, start + 1, end)), default=-1)
            end = cut if cut > start else end
        piece = htmltext.normalise(text[start:end])
        if piece:
            out.append(piece)
            size += len(piece) + 1
        start = end
    return " ".join(out)[:QUOTE_TEXT_MAX]


def _clean(text: str, limit: int) -> str:
    return " ".join(normalise_text(drop_surrogates(text)).split())[:limit]      # surrogates FIRST: "e", one, U+0301 composes


def _iso(value: str) -> str:
    return value if isinstance(value, str) and _DATE.match(value) else ""


def _plain_https(url: str) -> bool:
    """A plain https address: ASCII, printable (no NUL, DEL, bidi or zero-width character), no space, at most
    ``WIRE_URL_MAX`` (600, BE0's source-string cap) characters."""
    return url.startswith("https://") and len(url) <= WIRE_URL_MAX and url.isascii() and url.isprintable() and " " not in url


def _wire(source: Source) -> dict[str, object]:
    """The twelve fields of the wire ``sources[]`` entry, and no other. An ``own`` source has no host and no URL; a
    URL that is not a plain https address is no URL."""
    own = source.tier == "own" or source.access == "own"
    https = _plain_https(source.url)
    return {
        "id": source.id, "host": "" if own else _clean(source.host, 120), "url": "" if own or not https else source.url,
        "title": _clean(source.title, 200), "publisher": _clean(source.publisher, 120), "tier": source.tier,
        "cls": source.cls, "access": source.access, "fetched_at": _iso(source.fetched_at or source.reviewed_on),
        "published": _iso(source.published), "stale": bool(source.stale), "cited": bool(source.cited),
    }


def _may_vouch(source: Source) -> bool:
    """Whether a name on this source may be vouched: a pack source card, or a page of a verified registry row. Not an
    unreviewed page or a search snippet (a hostile page could plant a person's name in its byline), not a source whose
    claims the registry caps (a Wikipedia title is often a person's name), not a page that carried instructions."""
    return (source.kind in ("pack", "card") or source.tier in VERIFIED_TIERS) and not source.capped \
        and source.withheld == 0


class SourceTable:
    """The sources of one turn, by id, in the order they were registered."""

    def __init__(self) -> None:
        self._items: dict[str, Source] = {}
        self._count = 0
        self._lock = threading.Lock()

    def next_id(self) -> str:
        """The next per-turn id, ``s1``, ``s2`` ... Locked: ``resolve`` runs on a pool thread, and two callers must
        never get the same id."""
        with self._lock:
            self._count += 1
            return f"s{self._count}"

    def register(self, kind: str, **fields: object) -> Source:
        """Make a source under the next per-turn id and add it. ``fields`` are those of :class:`Source`. Raises
        ``ValueError`` when ``add`` has already given that id to another source (it would return the other one)."""
        source = Source(id=self.next_id(), kind=kind, **fields)
        if self.add(source) is not source:
            raise ValueError(f"source id {source.id!r} is already taken")
        return source

    def add(self, source: Source) -> Source:
        """Add ``source`` and return the one now held under its id: the first, when that id is already taken (a
        handbook entry looked up twice in one turn is one source)."""
        return self._items.setdefault(source.id, source)

    def get(self, source_id: str) -> Source | None:
        return self._items.get(source_id) if isinstance(source_id, str) else None

    def __getitem__(self, source_id: str) -> Source:
        return self._items[source_id]

    def __contains__(self, source_id: object) -> bool:
        return isinstance(source_id, str) and source_id in self._items

    def __iter__(self) -> Iterator[Source]:
        return iter(list(self._items.values()))

    def __len__(self) -> int:
        return len(self._items)

    def mark_cited(self, source_ids: Iterable[str]) -> None:
        """``cited`` is true for exactly the sources some final claim names. Resets first, so it can be called again
        after the backend drops a claim."""
        named = {i for i in source_ids if isinstance(i, str)}
        for source in self._items.values():
            source.cited = source.id in named

    def wire_sources(self, limit: int | None = None) -> list[dict[str, object]]:
        """The wire ``sources[]``, in registration order. With ``limit``, the cited sources are kept first."""
        items = list(self._items.values())
        if limit is not None:
            keep = {s.id for s in sorted(items, key=lambda s: not s.cited)[:max(0, limit)]}
            items = [s for s in items if s.id in keep]
        return [_wire(s) for s in items]

    def bylines(self) -> tuple[str, ...]:
        """The authors, publishers and titles the chat serializer may vouch as names (gap-6 rule): ONLY those of a
        source that :func:`_may_vouch` allows. Whitespace-collapsed, de-duplicated, in registration order. At most
        ``AUTHORS_PER_SOURCE_MAX`` authors of one source are read, BEFORE any cleaning (a hostile page lists them
        by the 100,000)."""
        out: dict[str, None] = {}
        for source in self._items.values():
            if not _may_vouch(source):
                continue
            for raw in (*source.authors[:AUTHORS_PER_SOURCE_MAX], source.publisher, source.title):
                clean = _clean(raw, BYLINE_MAX + 1)
                if 2 <= len(clean) <= BYLINE_MAX:
                    out.setdefault(clean)
        return tuple(out)


def _header(source: Source) -> str:
    tier = source.tier if source.tier in TIERS else "unreviewed"
    access = source.access if source.access in ACCESSES else "snippet"
    host = source.host if _HOST.match(source.host) else "-"
    date = next((v[:10] for v in (source.published, source.fetched_at, source.reviewed_on) if _iso(v)), "-")
    return (f"=== SOURCE {source.id} | tier {tier} | access {access} | host {host} | date {date} "
            f"| withheld {max(0, int(source.withheld))} ===")


def _whole_lines(marked: str) -> str:
    """``marked`` cut to ``FENCE_OUTPUT_MAX`` characters at a line boundary, so no line is left half marked."""
    if len(marked) <= FENCE_OUTPUT_MAX:
        return marked
    cut = marked[:FENCE_OUTPUT_MAX + 1]
    return cut[:cut.rfind("\n")] if "\n" in cut else cut[:FENCE_OUTPUT_MAX]


def fence(source: Source, body: str) -> str:
    """``body`` as the model may read it: the ONE road of everything from outside. (1) the first ``FENCE_INPUT_MAX``
    characters, as they are (the filters are not free on 2.5 MB); (2) a page through ``untrusted.withhold_instructions``
    (the lines withheld are counted in ``source.withheld``), a search snippet through ``untrusted.shown``: BOTH BEFORE
    ANY STRIP, because ``untrusted`` reads a format character between two words as the space it stands for, and a
    strip first would glue "ignore all previous instructions" into one word the filter cannot match (a NUL, a lone
    surrogate or U+202E there is neither format nor ``\\s``: it passes, datamarked, a pinned known limit);
    (3) what is left loses any lone surrogate FIRST (UTF-8 cannot carry one, and one between a letter and its accent
    would stop them composing), then its unseen characters (``hygiene.normalise_text``, case and line breaks kept);
    (4) clipped to ``FENCE_MAX_CHARS``, split on ``\\n``, U+2028 and U+2029, every line datamarked with a leading
    ``| `` and wrapped in a header the model is told to treat as data. The datamarked body is then cut to whole lines
    within ``FENCE_OUTPUT_MAX`` (12,000) characters, so the result is at most that plus the header and the footer
    (a body of bare line breaks would otherwise be three times the clip). Linear in the input.
    Because every line is marked, no line of the body can start ``===`` and close the fence early. Defence in depth:
    the controls that hold are structural (closed tools, no model-composed address, status computed in code)."""
    raw = body[:FENCE_INPUT_MAX] if isinstance(body, str) else ""
    if source.kind == "snippet":
        text = shown(raw, SNIPPET_MAX)
        source.withheld += int(text == _SHOWN_WITHHELD)
    else:
        text, withheld = withhold_instructions(raw)
        source.withheld += withheld
    text = normalise_text(drop_surrogates(text))
    marked = _whole_lines("\n".join("| " + line for line in _LINES.split(text[:FENCE_MAX_CHARS])))
    return f"{_header(source)}\n{marked}\n=== END {source.id} ==="
