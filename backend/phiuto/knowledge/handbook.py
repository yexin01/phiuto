"""The platform handbook: what Ask Phiuto knows about Phiuto itself (knowledge spec section 3).

One reviewed file, ``data/platform_handbook.json``. Text is plain sentences with no markdown and no link. A number that
can change is a placeholder rendered from the RUNNING configuration by :func:`load`, never at import, so the
handbook cannot drift from the code and a test can build one with a tuned ``Hosting``. ``authority`` and ``avoid``
are the reviewer's and are dropped at load; ``draft`` and ``blocked`` entries are not served.

This module is a leaf: it imports ``auth`` and ``hosting`` for the limits and the retention days, and never the
``agent``, ``agentplane``, ``server`` or ``api`` packages. The minutes of the chat buffer arrive as an argument from
the backend, which owns ``TURN_TTL_S``.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from ..auth import rate_limit
from ..hosting import Hosting
from .retrieval import Doc, Index

HANDBOOK_PATH = Path(__file__).resolve().parent.parent / "data" / "platform_handbook.json"
TEXT_MAX = 900
TITLE_MAX = 80
_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")
_NOT_PLAIN = re.compile(r"://|www\.|\]\(|\*\*|`|^#", re.MULTILINE)

DATA_ERROR_CODES = ("bad_shape", "bad_id", "unknown_key", "bad_type", "bad_text", "bad_date", "bad_stem", "bad_status")
ID_MAX = 36                       # [S] "own:" + id is at most 40 characters, inside wire.SOURCE_ID_MAX (64; X1 pins it)
TOPICS_MAX = 24                   # [S]
TOPIC_MAX = 60                    # [S]
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_ENTRY_KEYS = frozenset({"id", "title", "topics", "text_en", "reviewed_on", "draft", "blocked", "closed", "authority",
                         "stale_if", "avoid"})


class KnowledgeDataError(ValueError):
    """A reviewed data file is malformed. ``code`` is one of :data:`DATA_ERROR_CODES`; the message names the file, the
    entry and the rule, never the text (a ``ValueError`` subclass, so a caller that catches ``ValueError`` still works)."""

    def __init__(self, code: str, owner: str, who: str, rule: str) -> None:
        super().__init__(f"{owner}: {who}: {rule}")
        self.code = code


def check_text(owner: str, who: str, value: object, values: Mapping[str, str], *, limit: int, required: bool = True) -> str:
    """One authored text: a ``str`` (never coerced: ``null`` is not "None"), rendered, plain, single-spaced, within ``limit``."""
    if not isinstance(value, str):
        raise KnowledgeDataError("bad_type", owner, who, "must be a string")
    try:
        out = render(value, values)
    except ValueError as exc:
        raise KnowledgeDataError("bad_text", owner, who, str(exc)) from None
    if required and not out:
        raise KnowledgeDataError("bad_text", owner, who, "must not be empty")
    if len(out) > limit or _NOT_PLAIN.search(out) or out != " ".join(out.split()):
        raise KnowledgeDataError("bad_text", owner, who,
                                 f"must be plain sentences of at most {limit} characters, single-spaced, no markdown, no link")
    return out


def check_date(owner: str, who: str, value: object) -> str:
    try:
        if not isinstance(value, str) or not _ISO_DATE.fullmatch(value):
            raise ValueError
        date.fromisoformat(value)
    except ValueError:
        raise KnowledgeDataError("bad_date", owner, who, "must be a calendar date, YYYY-MM-DD") from None
    return value


def check_keys(owner: str, who: str, row: Mapping[str, object], allowed: frozenset[str]) -> None:
    if set(row) - allowed:
        raise KnowledgeDataError("unknown_key", owner, who, "unknown key (a typo, or a field this loader would silently drop)")


def placeholder_values(hosting: Hosting, chat_buffer_minutes: int) -> dict[str, str]:
    """Every number the handbook and the closed answers may carry, read from the running configuration."""
    if isinstance(chat_buffer_minutes, bool) or not isinstance(chat_buffer_minutes, int) or chat_buffer_minutes < 1:
        raise KnowledgeDataError("bad_type", "placeholders", "chat_buffer_minutes", "must be a whole number of minutes, at least 1")
    return {
        "retention_days": str(hosting.anon_retention_days),
        "page_cache_days": str(hosting.payload_retention_days),
        "starts_per_hour": str(rate_limit("run_start.ip", hosting)[0]),
        "starts_per_day": str(rate_limit("run_start_daily.ip", hosting)[0]),
        "chat_buffer_minutes": str(chat_buffer_minutes),
    }


def render(text: str, values: Mapping[str, str]) -> str:
    """Fill ``{name}`` placeholders. An unknown name or a stray brace is a ``ValueError``: a typo must fail at load,
    not reach a visitor as a literal ``{retention_dys}``."""
    def fill(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in values:
            raise ValueError(f"unknown placeholder {{{name}}}")
        return values[name]

    out = _PLACEHOLDER.sub(fill, text)
    if "{" in out or "}" in out:
        raise ValueError("stray brace in text")
    return out


@dataclass(frozen=True)
class Entry:
    id: str
    title: str
    topics: tuple[str, ...]
    text_en: str            # rendered; empty for a pointer to the closed answers
    reviewed_on: str
    stale_if: str
    draft: bool
    blocked: bool
    closed: bool            # a pointer: the closed answers hold the words (entry "cost-provider-key")

    @property
    def servable(self) -> bool:
        return bool(self.text_en) and not self.blocked and not self.closed


class Handbook:
    """The rendered entries and a BM25 index over the ones a visitor may be served."""

    def __init__(self, entries: tuple[Entry, ...], *, include_draft: bool) -> None:
        self.entries = entries
        self.by_id = {e.id: e for e in entries}
        self._served = {e.id for e in entries if e.servable and (include_draft or not e.draft)}
        self.index = Index([Doc(e.id, e.title, e.topics, e.text_en) for e in entries if e.id in self._served])

    def served(self, entry_id: str) -> bool:
        return entry_id in self._served


def _fail(entry_id: str, why: str, code: str = "bad_type") -> KnowledgeDataError:
    return KnowledgeDataError(code, "platform_handbook.json", f"entry {entry_id!r}", why)


def _entry_id(row: object, seen: set[str]) -> str:
    eid = row.get("id") if isinstance(row, dict) else None
    if not isinstance(eid, str) or not _ID.fullmatch(eid) or len(eid) > ID_MAX or eid == "scout" or eid in seen:
        raise _fail("?", "bad, reserved or duplicate id (never 'scout': own:scout is the visitor's run)", "bad_id")
    seen.add(eid)
    return eid


def _topics(eid: str, raw: object) -> tuple[str, ...]:
    if not isinstance(raw, list) or not 1 <= len(raw) <= TOPICS_MAX or not all(isinstance(t, str) and 0 < len(t) <= TOPIC_MAX for t in raw):
        raise _fail(eid, f"topics must be 1 to {TOPICS_MAX} strings of at most {TOPIC_MAX} characters")
    return tuple(raw)


def _entry(row: dict[str, object], values: Mapping[str, str], seen: set[str]) -> Entry:
    eid = _entry_id(row, seen)
    owner, who = "platform_handbook.json", f"entry {eid!r}"
    check_keys(owner, who, row, _ENTRY_KEYS)
    title = check_text(owner, f"{who} title", row.get("title"), values, limit=TITLE_MAX)
    text = check_text(owner, f"{who} text_en", row.get("text_en"), values, limit=TEXT_MAX, required=row.get("closed") is not True)
    stale_if = check_text(owner, f"{who} stale_if", row.get("stale_if"), values, limit=300)
    flags = {name: row.get(name) for name in ("draft", "blocked", "closed")}
    if not all(isinstance(v, bool) for v in flags.values()):
        raise _fail(eid, "draft, blocked and closed must be true or false")
    return Entry(id=eid, title=title, topics=_topics(eid, row.get("topics")), text_en=text,
                 reviewed_on=check_date(owner, f"{who} reviewed_on", row.get("reviewed_on")), stale_if=stale_if, **flags)


def parse(raw: object, values: Mapping[str, str]) -> tuple[Entry, ...]:
    """Validate the file's shape and render every text. Messages name the entry and the rule, never its text."""
    if not isinstance(raw, dict) or raw.get("version") != 1 or not isinstance(raw.get("entries"), list):
        raise KnowledgeDataError("bad_shape", "platform_handbook.json", "file", "expected {version: 1, entries: [...]}")
    seen: set[str] = set()
    return tuple(_entry(row, values, seen) for row in raw["entries"])


def load(hosting: Hosting, *, chat_buffer_minutes: int, path: Path = HANDBOOK_PATH,
         include_draft: bool = False) -> Handbook:
    """Read, validate and render the handbook against the running ``hosting``. ``include_draft`` is for tests and for
    the reviewer's preview: production serves only entries the founder has approved (``draft: false``)."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise KnowledgeDataError("bad_shape", "platform_handbook.json", "file", "cannot be read as JSON") from None
    return Handbook(parse(raw, placeholder_values(hosting, chat_buffer_minutes)), include_draft=include_draft)
