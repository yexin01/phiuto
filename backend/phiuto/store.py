"""SQLite persistence — one database file per workspace.

``identity/12`` specifies Postgres as the single store. The local demo had one hard
requirement that overrides that — *the only thing the user supplies is an API
key* — so it uses the SQLite that ships with Python: no service to install, one
file under ``backend/var/``. The shape is kept honest to ``12`` where it costs
nothing: an append-only event ledger that carries identifiers and counts (never
field values), a content-addressed payload cache, and an erasure index of peppered
hashes that blocks re-collection.

The hosted product (``docs/adr/0011``) keeps the file and turns it into the isolation model: every
workspace opens its *own* ``Store`` on its own file, so no query here carries a tenant column and
a forgotten ``WHERE`` cannot leak. What hosting adds to this module:

* **Erasure that holds across workspaces and across time.** ``is_erased`` also asks a callable the
  control plane supplies, erasing reports the hash back to it, cached page bodies go with the
  person, and what a run that is *still going* writes — its result snapshots, its other columns,
  events and provenance rows — is cleared on the way in: otherwise its next write would quietly
  bring an erased person back. A run that is going when the erasure is made is handed the name
  itself, in memory only (``_Since``); for any later one the index holds hashes, so that check can
  only find a name the written words offer it.
* **A client's key can never land here.** ``runs.error``, ledger messages and ledger data pass
  through ``redact.scrub`` before they are written.
* **Restarts are honest.** ``interrupted`` is a terminal status; a row left ``running`` by a dead
  process is closed with a final event so its stream ends and what it found stays exportable.
* **Retention, export, backup** — the primitives behind ``identity/12`` §6.4 and the workspace
  owner's right to read and delete everything.
* **Deleted means gone from the file.** ``secure_delete`` is switched on per connection, because
  SQLite otherwise leaves deleted values readable in free pages — and an online backup copies free
  pages. Whether the library was *built* with it on differs between a developer's Python and the
  container's, and an erasure cannot depend on a build flag nobody chose.
* Documents, seller models and playbook versions live beside the runs they feed — and are reached
  like them: a version records the documents it was read from and is deleted with any of them,
  every run that read a deleted document loses what it took from it, an erasure rewrites the
  versions and each run's own model and playbook (a later run reuses them), and the retention
  sweep takes versions as old as a swept result, except each site's newest approved model and playbook.

**Threads.** One connection, ``check_same_thread=False``, an ``RLock``. ``erase_person`` reads a
lot: a server calls it through ``asyncio.to_thread`` (``Workspaces.erase_person`` does), and it lets
go of the lock between rows so the event loop's own writes never wait for more than one row. The
lock only covers *this* object — the operator CLI and ``Workspaces.each_store`` open the same file
on another connection — so every read-modify-write runs inside ``BEGIN IMMEDIATE``.

**No cursor ever leaves the lock.** A statement is executed AND fetched while the lock is held
(``_one`` / ``_all`` / ``_run``), and a transaction holds it from ``BEGIN`` to ``COMMIT``. A cursor
that is stepped after the lock is released runs on the one shared connection beside whatever another
thread is executing there: a multi-row read can then see rows another thread is in the middle of
writing, and a rollback can find a statement still in progress. ``tests/test_store_hosted.py``
refuses any use of the connection outside the lock, by inspection and at run time.
"""

from __future__ import annotations

import functools
import hashlib
import html
import json
import math
import os
import re
import secrets
import sqlite3
import statistics
import threading
import time
import unicodedata
import uuid
from bisect import bisect_left, bisect_right
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, Mapping, Sequence
from urllib.parse import unquote_plus

from . import namesafe, tables
from .booking import MAX_REPORTED_INVITEES
from .htmltext import _INVISIBLE
from .lanes import LANE_POLICY
from .models import now_iso
from .outcomes import MARKS
from .redact import mask_personnummer, scrub, without_personnummer
from .urls import ascii_host, isolated_site, registrable_domain

# A lead's booking page (K1; K1g LOW g — one time of change, no column nobody reads): ``invitees`` is a JSON list of
# the Calendly invitee URIs reports named, at most booking.MAX_REPORTED_INVITEES of them (K1g M1.3). One statement, so
# the rebuild of a K1-shaped table runs it inside its transaction (``Store._migrate``).
_BOOKINGS = """
CREATE TABLE IF NOT EXISTS bookings (
  run_id TEXT NOT NULL, lead_id TEXT NOT NULL, ref TEXT NOT NULL UNIQUE, token_hash TEXT NOT NULL UNIQUE,
  status TEXT NOT NULL DEFAULT 'issued'
    CHECK (status IN ('issued','opened','reported_unverified','verified','verify_failed')),
  report_count INTEGER NOT NULL DEFAULT 0, invitees TEXT NOT NULL DEFAULT '[]',
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  PRIMARY KEY (run_id, lead_id)
)"""

# busy_timeout comes first: switching to WAL needs a lock, and the operator CLI may hold the file.
# secure_delete is per connection, like busy_timeout: deleted and rewritten values are zeroed, so an
# erased person is not left in free pages (and from there in every backup).
_SCHEMA = """
PRAGMA busy_timeout=5000;
PRAGMA journal_mode=WAL;
PRAGMA synchronous=NORMAL;
PRAGMA secure_delete=ON;
CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  status TEXT NOT NULL, stage TEXT NOT NULL DEFAULT '', website TEXT NOT NULL,
  options_json TEXT NOT NULL DEFAULT '{}', model_json TEXT, goal_json TEXT,
  plan_json TEXT, result_json TEXT, error TEXT, extras_json TEXT, strategy_json TEXT
);
CREATE TABLE IF NOT EXISTS events (
  run_id TEXT NOT NULL, seq INTEGER NOT NULL, ts TEXT NOT NULL, kind TEXT NOT NULL,
  message TEXT NOT NULL, data_json TEXT NOT NULL DEFAULT '{}',
  PRIMARY KEY (run_id, seq)
);
CREATE TABLE IF NOT EXISTS payloads (
  url TEXT PRIMARY KEY, final_url TEXT NOT NULL, status INTEGER NOT NULL,
  content_type TEXT NOT NULL DEFAULT '', fetched_at TEXT NOT NULL,
  payload_hash TEXT NOT NULL DEFAULT '', body TEXT NOT NULL DEFAULT '',
  outcome TEXT NOT NULL DEFAULT 'ok'
);
CREATE TABLE IF NOT EXISTS outcomes (
  run_id TEXT NOT NULL, lead_id TEXT NOT NULL, mark TEXT NOT NULL, ts TEXT NOT NULL,
  PRIMARY KEY (run_id, lead_id)
);
CREATE TABLE IF NOT EXISTS erasure_index (hash TEXT PRIMARY KEY, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS documents (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL, doc_type TEXT NOT NULL,
  bytes INTEGER NOT NULL DEFAULT 0, sha256 TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'ready',
  provenance TEXT NOT NULL DEFAULT '', chars INTEGER NOT NULL DEFAULT 0, text TEXT NOT NULL DEFAULT '',
  warnings_json TEXT NOT NULL DEFAULT '[]', created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS documents_sha256 ON documents(sha256);
CREATE TABLE IF NOT EXISTS seller_models (
  id TEXT PRIMARY KEY, content_key TEXT NOT NULL, status TEXT NOT NULL, json TEXT NOT NULL,
  created_at TEXT NOT NULL, document_ids TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS strategies (
  id TEXT PRIMARY KEY, version INTEGER NOT NULL UNIQUE, content_key TEXT NOT NULL,
  status TEXT NOT NULL, json TEXT NOT NULL, created_at TEXT NOT NULL, document_ids TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS sources (
  run_id TEXT NOT NULL, seq INTEGER NOT NULL, ts TEXT NOT NULL,
  kind TEXT NOT NULL, lane TEXT NOT NULL DEFAULT '',
  engine TEXT NOT NULL DEFAULT '', tier TEXT NOT NULL DEFAULT '',
  query TEXT NOT NULL DEFAULT '',
  url TEXT NOT NULL DEFAULT '', title TEXT NOT NULL DEFAULT '', snippet TEXT NOT NULL DEFAULT '',
  outcome TEXT NOT NULL DEFAULT '', bytes INTEGER NOT NULL DEFAULT 0, meta_json TEXT NOT NULL DEFAULT '{}',
  PRIMARY KEY (run_id, seq)
);
CREATE TABLE IF NOT EXISTS assessments (
  key TEXT PRIMARY KEY, domain TEXT NOT NULL, created_at TEXT NOT NULL, json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS assessments_domain ON assessments(domain);
CREATE TABLE IF NOT EXISTS booking_links (
  run_id TEXT PRIMARY KEY, provider TEXT NOT NULL, url TEXT NOT NULL, created_at TEXT NOT NULL
);
""" + _BOOKINGS + ";\n"

# columns a database written by an earlier version lacks; added in place, never by rebuilding
_RUN_MIGRATIONS = {"extras_json": "TEXT", "strategy_json": "TEXT"}
_MIGRATIONS = {"runs": _RUN_MIGRATIONS,
               # which documents a model or playbook was read from: deleting one deletes what was derived from it
               "seller_models": {"document_ids": "TEXT NOT NULL DEFAULT '[]'"},
               "strategies": {"document_ids": "TEXT NOT NULL DEFAULT '[]'"},
               # a cached page's validators (RFC 9110 §13) and what its site said about AI use when it was read
               "payloads": {column: "TEXT NOT NULL DEFAULT ''" for column in ("etag", "last_modified", "ai_use")}}
# the tables this module writes out itself: a feature table (``tables.py``) may not take one of their names — its
# CREATE TABLE IF NOT EXISTS would create nothing, and the feature would write into the store's own rows
_OWN_TABLES = frozenset(re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", _SCHEMA))
# The columns that hold what a page, or a visitor, said — the model, the goal, the plan, the playbook, the options — are
# written through ``update_run`` by several callers, so a sole trader's personnummer (their site prints it as the
# business's number) is masked HERE, at the one door, and not at whichever call site remembered to (the result's own
# snapshot is masked by the engine, and was the only one: a public visitor's view of the model carried it)
_PERSONNUMMER_FREE = ("model_json", "goal_json", "plan_json", "strategy_json", "options_json")
# update_run() interpolates column names into SQL, so the set is closed
_RUN_COLUMNS = {"status", "stage", "website", "options_json", "model_json", "goal_json", "plan_json",
                "result_json", "error", "extras_json", "strategy_json"}
_RUN_JSON = ("options_json", "model_json", "goal_json", "plan_json", "result_json", "strategy_json")

OUTCOME_MARKS = set(MARKS)          # the seller's words for what happened to a lead (``outcomes``)
TERMINAL = {"done", "failed", "cancelled", "interrupted"}
# ``registers._CACHE_DAYS``, restated here rather than imported: the sweep must not pull the register
# clients (and their HTTP client) into the store. Raise both together or the cache loses its week.
_REGISTER_CACHE_DAYS = 7
_LIVE = ("queued", "running", "awaiting_user")
DOCUMENT_KINDS = {"material", "customers", "targets", "exclusions", "lost_deals"}
DOCUMENT_STATUSES = {"ready", "needs_transcription", "failed"}

INTERRUPTED_ERROR = "The server restarted while this run was in progress."
INTERRUPTED_MESSAGE = ("Interrupted by a server restart — what was found so far is kept. "
                       "Run again to continue.")
# ... and of a run that ended without being able to say so, while the server went on (tenancy.Runs.reconcile_lost)
LOST_ERROR = "This run stopped without finishing: the program running it was closed, or could not save."
LOST_MESSAGE = "This run stopped without finishing. What was found so far is kept. Run again to continue."
_ERASED_MESSAGE = "A person was erased on request — the values stored about them in this run were removed."
_ERASED_NOTE = "An erasure request was applied to this workspace."
_ERASED_TEXT = "[erased on request]"
# The ledger of what happens to the workspace rather than to one run: an erasure that matched no
# stored run (a precautionary request, or one that only hit cached pages) still leaves a trace.
# Not a run id — those are twelve hex characters. Read it with events_after(WORKSPACE_LEDGER, 0).
WORKSPACE_LEDGER = "workspace"
_DOCUMENT_COLUMNS = "id,name,kind,doc_type,bytes,sha256,status,provenance,chars,warnings_json,created_at"
_ERASING = "erasing:"             # the meta key of an erasure that has started and not finished, then its hash
# free-text lines of a lead that can spell a person's name out (deliver.explain writes one)
_NARRATIVE_FIELDS = ("why", "why_not", "raise_confidence")
_SCAN_CHUNK = 20        # cached pages looked at per lock hold while searching for a name; a page can be a megabyte
_NEEDLE_MIN, _NEEDLE_MAX = 2, 4
_NAME_WORDS = 12            # the longest name looked for inside what a run writes, in words ("Anna-Karin von Ek Öberg")
_IN_ADDRESS = "@"           # before the letters an address spells ("@karinlindqvist"): a name looked for in addresses only
# in place of a name, the index entry saying SOMEBODY was erased at a company: no folded name holds a line break
_SOMEBODY = "\n"
# in the SHARED index only: this and a company's mark says somebody was erased at that company, this alone that there is
# such an entry at all, so that a write asks one question while there is none (``Store._at_erased``)
_AT = "at:"
_ENTRY_LISTS = frozenset({"exclusions", "competitors", "target_list", "named_customers"})    # lists of companies
_RUNS_REMEMBERED = 64       # runs whose company domains a Store keeps in memory (``Store._touched``)
_CLEARED_MAX = 200_000      # answers a Store keeps before it starts over (``Store._asked``): digests, no text
_ASKED_AT_ONCE = 500         # names looked up at once (``Store._held``)
_HASHES_AT_ONCE = 5000       # and their hashes in one question to the shared index: SQLite takes 32,766 values
# Python's locks are not fair: a scan that lets go of the lock and takes it straight back wins it
# every time, and a writer on the event loop waits for the whole scan after all. A millisecond
# between chunks is what actually hands the lock over.
_HANDOVER_S = 0.001
# what a swept run loses, and how a row that still has any of it is recognised (so a sweep is idempotent)
_SWEPT = ("result_json=NULL, model_json=NULL, strategy_json=NULL, goal_json=NULL, plan_json=NULL, "
          "extras_json=NULL, error=NULL, options_json='{}'")
_UNSWEPT = ("(result_json IS NOT NULL OR model_json IS NOT NULL OR strategy_json IS NOT NULL OR goal_json IS NOT NULL "
            "OR plan_json IS NOT NULL OR extras_json IS NOT NULL OR error IS NOT NULL OR options_json<>'{}')")
# the columns of a run an erasure reaches into, and those a deleted document is taken out of
_ERASABLE = ("result_json", "error", *_PERSONNUMMER_FREE)
_FORGOTTEN = ("options_json", "model_json", "goal_json", "plan_json", "strategy_json", "result_json")
_LIST_DOCUMENT_KINDS = frozenset({"customers", "targets", "exclusions"})     # documents.LIST_KINDS, without the import
# The provenance record (plan workstream D): a search Phiuto issued, a result it got back, a page it fetched. The
# lanes are the studies a visitor sees them under (progress Ruling 8): the lane table's (``lanes.LANE_POLICY``, R4), so
# every lane the record files — and the retention sweep and an erasure reach — has a public policy. That includes the
# two the extras asked for (X1: "statistics", "archive"); ``extras.route`` files a row under one only once this set
# AND ``extras_types.LANES`` both list it. A row in any other kind or lane is refused, never stored under a guess.
SOURCE_KINDS = frozenset({"query", "hit", "fetch"})
SOURCE_LANES = frozenset(LANE_POLICY)
# what one row may hold of a page's or a search's words; a longer value is cut, never refused
_SOURCE_CAPS = {"query": 300, "url": 2000, "title": 300, "snippet": 500}
_SOURCE_COLUMNS = "seq,ts,kind,lane,engine,tier,query,url,title,snippet,outcome,bytes,meta_json"
SOURCES_PAGE_MAX = 500     # the longest page of the record a reader is served, whatever it asks (api/views.py)
_SOURCES_CHUNK = 2000   # rows looked at per lock hold while an erasure searches the table for a name
_PAGES_CHUNK = 500      # cached pages deleted per lock hold: they are large, and each is zeroed as it goes
_PAUSE_S = 0.02         # and between two holds


def _squash_line(line: str) -> str:
    return " ".join(line.split())


# An apostrophe and a hyphen are each written with several characters, and pages, phones and request forms pick
# differently: they are one character each wherever names are compared. A long dash is as often punctuation
_APOSTROPHES = re.compile("[\u2018\u2019\u201a\u201b\u2032\u02b9\u02bc\u00b4\uff07]")
_DASHES = re.compile("[\u2010-\u2012\u2212\ufe63\uff0d]")
_LONG_DASHES = re.compile("[\u2013-\u2015\ufe58]")


def _one_form(text: str, long_dash: str = "-") -> str:
    """``text`` as names are compared: case and Unicode form folded, one apostrophe, one dash, and none of the characters
    nobody can see (a soft hyphen, a zero-width space: ``htmltext``'s). NFKC runs twice because casefolding can leave a
    string denormalised. A text that names are looked for in keeps a long dash apart (``long_dash``): "vd—Karin" is two
    words where "Anna-Karin" is one."""
    if text.isascii():
        return text.casefold()

    def plain(value: str) -> str:
        return _LONG_DASHES.sub(long_dash, _DASHES.sub("-", _APOSTROPHES.sub("'", value)))

    text = plain(_INVISIBLE.sub("", text))
    return plain(unicodedata.normalize("NFKC", unicodedata.normalize("NFKC", text).casefold()))


_read = functools.partial(_one_form, long_dash="\u2013")       # a text that names are looked for in


def _fold(text: str) -> str:
    """Same person, different bytes: ``_one_form``, and runs of whitespace (a no-break space included) as one space."""
    return " ".join(_one_form(text).split())


def folds(text: str) -> tuple[str, ...]:
    """``_fold`` of ``text``, and where it differs how a name was folded before apostrophes, dashes and unseen characters
    were: an index entry made then still holds."""
    older = unicodedata.normalize("NFKC", unicodedata.normalize("NFKC", text).casefold())
    return tuple(dict.fromkeys((_fold(text), " ".join(older.split()))))


def can_erase(name: str) -> bool:
    """Whether ``name`` can be told from the text around it. A single letter, a full stop, a legal form ("AB") or a title
    ("VD") on its own is in almost everything, and erasing "it" would take the seller's own work apart."""
    folded = _fold(name)
    return sum(c.isalpha() for c in folded) >= 2 and (" " in folded
                                                      or namesafe.fold(folded) not in namesafe.NO_NAME_ALONE)


NAME_TOO_SHORT = ("Give the person's name as it is written, in full: at least two letters, and not only a company form "
                  "like \"AB\" or a title like \"VD\". Those are in almost every text, so they do not tell one person.")


def is_company_address(domain: str) -> bool:
    """Whether an erasure can be filed at ``domain``: a person is blocked at their company's address, and a company's
    name in its place would be filed at an address no company has."""
    return "." in _norm_domain(domain) and not re.search(r"\s", domain.strip())


NOT_AN_ADDRESS = ("Give the company's web address, for example company.se, not its name: the person is found and blocked "
                  "by that address.")


_CALIBRATION_WINDOW = 50     # finished runs looked at, newest first, before the ones that ran their course are picked
ASSESSMENT_CACHE_VERSION = "1"      # bump when the assessment prompt or its schema changes: every stored proposal is then a miss


def assessment_key(system: str, user: str, model: str = "") -> str:
    """What a stored assessment is looked up by: the whole prompt the model was given (its rules, the criteria, the hints
    and the pages' words), the model it was asked of, and the cache version. Two prompts that differ by one byte are two
    keys, and a changed model starts afresh."""
    return hashlib.sha256("\x1f".join((ASSESSMENT_CACHE_VERSION, model, system, user)).encode()).hexdigest()


def _norm_name(name: str) -> str:
    return _fold(name)


def _norm_domain(domain: str) -> str:
    """The engine always asks with a registrable domain; a person filing an erasure request may
    paste a URL or a ``www.`` host. Both must reach the same hash."""
    return registrable_domain(domain).casefold()


_LEGACY_TWO_LABEL = {"co.uk", "org.uk", "ac.uk", "com.au", "co.nz", "com.br", "co.jp", "co.za"}


def _legacy_domain(domain: str) -> str:
    """The registrable domain as ``models.registrable_domain`` read it until 2026-09-29, before it knew the common
    public suffixes and before it read the host alone: "acme.co.in" was "co.in". An erasure indexed then was hashed
    with that reading and must still hold, so ``is_erased`` asks this form too; a result stored then names the lead's
    company by that reading, so an erasure made now tombstones it under both. Nothing is written with it.

    It is also the punycode spelling ("xn--keri-poa.se"): until 2026-12-25 that was a company of its own beside
    "åkeri.se", and what was hashed or filed under it must still be found."""
    host = re.sub(r"^[a-z]+://", "", domain.strip().lower()).split("/")[0].split("@")[-1]
    labels = [p for p in host.split(":")[0].removeprefix("www.").split(".") if p]
    if len(labels) > 2:
        labels = labels[-3:] if ".".join(labels[-2:]) in _LEGACY_TWO_LABEL else labels[-2:]
    return ascii_host(".".join(labels))


def _index_hash(pepper: str, folded_name: str, company: str) -> str:
    """One entry of the erasure index; ``company`` is already as ``_norm_domain`` reads it."""
    return hashlib.sha256(f"{pepper}|{folded_name}|{company}".encode()).hexdigest()


@functools.lru_cache(maxsize=4096)
def _company_marks(pepper: str, domain: str) -> frozenset[str]:
    """The entries that would say somebody was erased at ``domain``, under either reading of it. Cached: every event and
    provenance row of a run asks about each company the run has written about."""
    return frozenset(_index_hash(pepper, _SOMEBODY, d) for d in (_norm_domain(domain), _legacy_domain(domain)))


def _scrubbed(value: Any) -> Any:
    if isinstance(value, str):
        return scrub(value)
    if isinstance(value, dict):
        return {key: _scrubbed(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_scrubbed(item) for item in value]
    return value


def _finite(value: Any) -> Any:
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {key: _finite(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_finite(item) for item in value]
    return value


def _dumps(value: Any) -> str:
    """Python writes NaN and the infinities as bare tokens that no JSON parser accepts, so one such
    number in a row breaks every response built from it — the workspace export included. They are
    stored as ``null``. The second pass only runs for a value that has one."""
    try:
        return json.dumps(value, allow_nan=False)
    except ValueError:
        return json.dumps(_finite(value), allow_nan=False)


def _loads(raw: str) -> Any:
    """A row written before ``_dumps`` existed may still hold such a token; it reads as ``None``."""
    return json.loads(raw, parse_constant=lambda _token: None)


def _invitees(raw: Any) -> list[str]:
    """A booking page's reported invitees as the store keeps them (a JSON list of strings); anything else is none."""
    try:
        value = json.loads(raw) if isinstance(raw, str) else None
    except ValueError:
        return []
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []


def _page_row(row: Mapping[str, Any]) -> dict[str, Any]:
    return {**dict(row), "invitees": _invitees(row["invitees"])}


_TAG = re.compile(r"<[^>]*>")


# a page's tags, attribute names and style sheet are not words of it: "<li>" does not print anybody called Li
_STYLE = re.compile(r"<style\b.*?</style>", re.IGNORECASE | re.DOTALL)
_MARKUP = re.compile(r"</?[A-Za-z][\w:-]*|\s[\w:-]+=")


def _prints_name(body: str, folded_name: str) -> bool:
    """Whether a cached page prints the name — in its HTML as stored, or as a reader sees it: a page
    writes "P&aring;hittsson", "P&#229;hittsson", "Gunnar&nbsp;Påhittsson" or
    "<strong>Gunnar</strong> Påhittsson", and every one of them is the name on the screen. The SQL
    pre-filter (``_needles``) still narrows the rows: its ASCII stretches survive entities and tags."""
    names = [folded_name]
    body = _STYLE.sub(" ", body)
    if _mentions(html.unescape(_TAG.sub(" ", body)), names):
        return True
    # inside a tag: an image's description, a meta tag, a structured-data block
    return _mentions(body, names) and _mentions(_MARKUP.sub(" ", body), names)


def _needles(folded_name: str) -> list[str]:
    """The stretches of a name that SQLite can look for by itself, longest first, so rows that
    cannot hold the person are never read into Python. SQL's ``lower()`` folds ASCII only, and a
    stored result escapes everything that is not ASCII — so a stretch is ASCII letters and digits,
    and it never spans an "ss", which is what "ß" casefolds to. A row must hold ALL of them: one
    word alone is weak ("nobody" is in every result), and even two of two letters together leave few
    rows ("Bo Ek"). Empty when the name has no stretch of two characters: every row is then read. (A
    page that spells a name with compatibility letters — a ligature, full-width forms — is outside
    what this pre-filter sees; the Python check that follows it is form-insensitive.) What an inflected
    "Virtanen" does not keep ("Virtasen") is not looked for."""
    return list(_stretches(folded_name))


@functools.lru_cache(maxsize=1024)
def _stretches(folded_name: str) -> tuple[str, ...]:
    plain = _NEN.sub("", folded_name) if " " in folded_name else folded_name
    runs = {run for run in re.findall(r"[a-z0-9]+", plain.replace("ss", " ")) if len(run) >= _NEEDLE_MIN}
    return tuple(sorted(runs, key=lambda run: (-len(run), run))[:_NEEDLE_MAX])


# A name may be written with a character nobody sees inside it, which parts the stretches SQLite looks for: a column
# that holds one is read all the same — as written, as a stored result escapes it, and as a page writes it.
_UNSEEN = "\u00ad\u200b\u200c\u200d\u2060\ufeff"
_UNSEEN_WRITTEN = (*(f"\\u{ord(c):04x}" for c in _UNSEEN), "&shy;")


def _hides(*texts: Any) -> bool:
    """SQL's ``hides(column, …)``. In Python because SQLite's own search is many times slower over a long column."""
    for text in texts:
        if not isinstance(text, str):
            continue
        if not text.isascii() and any(c in text for c in _UNSEEN):
            return True
        if ("\\u" in text or "&" in text) and any(written in text for written in _UNSEEN_WRITTEN):
            return True
    return False


def _holds(needles: list[str], *columns: str) -> str:
    """SQL for "one of ``columns`` holds every needle, or a character that could hide one"; AND stops at the first needle
    that is missing. Its parameters are the needles, once a column."""
    every = " OR ".join("(" + " AND ".join(f"instr(lower({column}), ?)>0" for _ in needles) + ")" for column in columns)
    return f"({every} OR hides({', '.join(columns)}))"


def _may_name_sql(names: list[str], *columns: str) -> tuple[str, tuple[str, ...]]:
    """SQL, with its parameters, for "one of ``names`` can be in one of ``columns``": every row where a name has no stretch
    SQLite could look for (``_needles``)."""
    asked, args = [], []
    for name in names:
        needles = _needles(name)
        if not needles:
            return "1", ()
        asked.append(_holds(needles, *columns))
        args += needles * len(columns)
    return f"({' OR '.join(asked)})", tuple(args)


_GENITIVE = r"(?:[':]?[sn])?"       # on folded text: "s", ":s", "'s", and the Finnish "n"
# The Finnish case endings, with the "i" a name that ends in a consonant takes ("Lindqvistille", "Salolla"). A list and not
# "a few letters": those made "Anna Lindberg" an inflected "Anna Lind"
_CASE = r"[':]?(?:i?(?:ll[eaä]|lt[aä]|ss[aä]|st[aä]|n[aä]|ksi)|t[aä]|i[aä]|iin)"
_CASE_AFTER, _IN_AFTER = 4, 6       # letters the last word must have before a case, or an "in" ("Nordin" is another name)
# "Virtanen" changes before its endings: "Virtasen", "Virtaselle", "Virtasta"
_NEN = re.compile(r"(?<=\w\w)nen$")
_NEN_CASE = r"s(?:en|een|e(?:ll[eaä]|lt[aä]|ss[aä]|st[aä]|n[aä]|ksi)|t[aä])"
_VOWELS = "aeiouyåäö"
_EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+")     # from a run's start: else a long run is quadratic
_URL = re.compile(r"""https?://[^\s<>"'\[\]]*[^\s<>"'\[\].,;:!?)]""", re.IGNORECASE)
# a telephone number as pages write one: from "+" or a leading 0, then digits with spaces and the usual marks; not a
# date ("01.03.2024") or opening hours ("08.00-17.00")
_PHONE = re.compile(r"(?<![\w+/=.:])(?!\d{1,2}[./-]\d{1,2}[./-]\d{2,4}(?!\d))(?!\d{1,2}[.:]\d{2}\s?[\u2013-])"
                    r"(?:\+|\(?0)\d(?:[ \u00a0./()\u2013-]{0,2}\d){5,14}(?!\w)")
_SENTENCE_END = re.compile(r"[\n\r]+|(?<=[.!?])\s+(?=[A-ZÅÄÖÆØÜÉ])")


def _sets_words_apart(char: str) -> bool:
    """Whether the script of ``char`` separates words, so that a name can be asked to start and end at a word's edge
    (Chinese and Japanese run a name into what follows it)."""
    return ord(char) < 0x530 or unicodedata.name(char, "").startswith(("LATIN", "GREEK", "CYRILLIC"))


def _starts(word: str) -> str:
    # not inside a word, nor after the hyphen or apostrophe that joins one: "Li" is not in "Marie-Li" or "O'Li"
    return r"(?<![^\W_])(?<![^\W_]['-])" if _sets_words_apart(word[0]) else ""


def _endings(word: str) -> str:
    """What may follow ``word``, the last of a name of several words, and leave it the same name."""
    letters, more = sum(c.isalpha() for c in word), ""
    if letters >= _CASE_AFTER:
        more = f"|{_CASE}" + (f"|{word[-1]}n" if word[-1] in _VOWELS else "")           # "ota yhteyttä Juha Saloon"
    return f"(?:{_GENITIVE}{more}{'|in' if letters >= _IN_AFTER else ''})"


# How a letter with a mark is written without it: left out ("Asa Oberg"), or as two letters ("Soeren Moeller"). These have no
# decomposed form, or take two letters
_URL_LETTERS = str.maketrans({"ø": "o", "æ": "ae", "œ": "oe", "đ": "d", "ł": "l", "þ": "th", "ð": "d", "ı": "i"})
_TWO_LETTERS = str.maketrans({"å": "aa", "ä": "ae", "æ": "ae", "ö": "oe", "ø": "oe", "ü": "ue"})
_TWO_READ_AS_ONE = re.compile("(a)[ae]+|(o)e+|(u)e+")
_WORDS = re.compile(r"[^\W_]+")


def _plain(folded: str) -> str:
    """``folded`` without the marks on its letters: "åsa öberg" is "asa oberg"."""
    if folded.isascii():
        return folded
    return "".join(c for c in unicodedata.normalize("NFKD", folded.translate(_URL_LETTERS)) if not unicodedata.combining(c))


@functools.lru_cache(maxsize=1024)
def _name_pattern(folded_name: str) -> re.Pattern[str]:
    """Where folded text names ``folded_name``. It starts at a word's beginning. After its last word comes a genitive or,
    in a name of two words or more, a Finnish case (``_endings``). Such a name is also read without the marks on its
    letters ("Asa Oberg"), with its hyphen left out and with its full stop missing, as the index reads it (``_key``). A
    one-word name has to be the whole word as written, a hyphenated compound counting as one, and so is not in
    "lighting", "Li-ion" or "li@firm.example". "Last, First" names the person as well."""
    if folded_name.startswith(_IN_ADDRESS):
        return _NOWHERE
    words = folded_name.split()
    single = len(words) == 1

    def letter(char: str) -> str:
        if char == "-":
            return "[-\u2013]" if single else r"(?:[-\u2013]|\s+)?"
        if single or (char.isascii() and char not in "'."):
            return re.escape(char)
        ways = dict.fromkeys((char, _plain(char), char.translate(_TWO_LETTERS)))
        return f"(?:{'|'.join(map(re.escape, ways))})" + ("?" if char in "'." else "")

    def spelled(parts: list[str]) -> str:
        # between two given names a hyphen may stand; never before the surname, where a domain has one ("asa-oberg.se")
        written = ["".join(map(letter, part)) for part in parts]
        return r"(?:\s+|[-\u2013])".join(written[:-1]) + (r"\s+" if written[1:] else "") + written[-1]

    def ends(word: str) -> str:
        if not _sets_words_apart(word[-1]):
            return ""
        return r"(?!['.@_-]?[^\W_])" if single else r"(?![^\W_])"

    last = ends(words[-1])
    # what follows the name is looked at and not matched: a cut takes the name and leaves "Karins" its "s"
    ways = [_starts(words[0]) + spelled(words) + f"(?={_GENITIVE if single else _endings(words[-1])}{last})"]
    if not single and _NEN.search(words[-1]):       # its stem changes, so the whole word goes
        ways.append(_starts(words[0]) + spelled([*words[:-1], _NEN.sub("", words[-1])]) + _NEN_CASE + last)
    for i in range(1, len(words)):
        turned = _starts(words[i]) + spelled(words[i:]) + r"\s*,\s*" + spelled(words[:i])
        turned += f"(?={_GENITIVE}{ends(words[i - 1])})"
        # not where words stand on both sides: in "Anna Lindqvist, Karin Berg" that is two other people
        ways += [r"(?<![^\W_] )" + turned, turned + rf"(?!{_GENITIVE}\s+[^\W\d_])"]
    return re.compile("|".join(ways))


_NOWHERE = re.compile(r"(?!)")


# ── a name in an address ─────────────────────────────────────────────────────
#
# An address has no accents, no case and no fixed way to set words apart: "asa.oberg@", "karinlindqvist@", "/in/lindqvist-
# karin-1a2b". So both sides are compared as letters run together, in any order of the name's words. This is the one rule,
# for what is stored when an erasure is made and for what is written after it (``_offered``, ``_name_forms``).

# letters a part of a web address must have, and may have, to be a name run together: "/bo" or "/ek" names nobody
_SLUG_MIN, _SLUG_MAX = 6, 40
_PATH_PARTS = re.compile(r"[/?&=#]+")


def _run_together(text: str) -> str:
    """The letters of folded ``text`` as both ways of writing one without its mark agree: "Møller", "Moller" and "Moeller"
    are "moller"."""
    return _TWO_READ_AS_ONE.sub(r"\1\2\3", "".join(_WORDS.findall(_plain(text))))


@functools.lru_cache(maxsize=1024)
def _address_forms(name: str) -> frozenset[str]:
    """How an address may spell all of ``name``: its words in any order that keeps them beside each other, and of three words
    or more the first and the last alone."""
    words = _WORDS.findall(name)
    if len(words) == 1 and name.isascii():
        return frozenset(words)                 # as written: "du@" is not the erased Due
    ways = [words[i:] + words[:i] for i in range(len(words))]
    if len(words) > 2:
        ways += [[words[0], words[-1]], [words[-1], words[0]]]
    return frozenset(_run_together("".join(way)) for way in ways)


@functools.lru_cache(maxsize=1024)
def _short_forms(name: str) -> frozenset[str]:
    """An initial and the surname, or either name alone: the same person only where a sentence has just named them."""
    words = _WORDS.findall(name)
    if len(words) < 2:
        return frozenset()
    first, last = words[0], words[-1]
    return frozenset(map(_run_together, (first, last, first[0] + last, last + first[0], first + last[0])))


def _mailbox(address: str) -> str:
    """The letters of an e-mail address that can spell a name: before the "@", less a "+tag" and digits."""
    return "".join(c for c in _fold(address.split("@")[0]).split("+")[0] if c.isalpha())[:_SLUG_MAX]


def _slugs(url: str) -> Iterator[str]:
    """The letters of each part of a web address's path or query that can be a name and nothing else, less an ending
    (".html") and the number a profile's address ends in ("karin-lindqvist-1a2b")."""
    path = re.sub(r"^[a-z]+://[^/?#]*", "", _fold(unquote_plus(url)))
    for part in _PATH_PARTS.split(path):
        words = _WORDS.findall(re.sub(r"\.[a-z]{2,5}$", "", part))
        ids = next((i for i, word in enumerate(words) if any(c.isdigit() for c in word)), len(words))
        letters = "".join(words[:ids])
        if _SLUG_MIN <= len(letters) <= _SLUG_MAX:
            yield letters


def _url_names(url: str, names: Iterable[str]) -> bool:
    """Whether an address spells one of the folded ``names`` out: two words or more as consecutive words of it (a press
    article, ``/ny-vd-karin-lindqvist``) or as a whole part of its path or query (``_slugs``); one word only as such a
    part, or "/li-ion-batteries" would name everybody called Li."""
    if not url:
        return False
    names = list(names)
    folded = _fold(unquote_plus(url))
    words = _WORDS.findall(folded)
    runs = set().union(*map(_slug_runs, names))
    if any(tuple(words[i:i + len(run)]) == run for run in runs if len(run) > 1 for i in range(len(words) - len(run) + 1)):
        return True
    parts = _PATH_PARTS.split(re.sub(r"^[a-z]+://[^/?#]*", "", folded))
    if any((part,) in runs for part in parts):
        return True
    several = [_address_forms(name) for name in names if " " in name or name.startswith(_IN_ADDRESS)]
    return bool(several) and any(_run_together(slug) in forms for slug in _slugs(url) for forms in several)


def _email_names(address: str, names: Iterable[str], abbreviated: bool = False) -> bool:
    """Whether an address's local part spells one of the folded ``names`` (``_address_forms``). In a sentence that lost the
    name (``abbreviated``) an initial and the surname, or either name alone, is the same person."""
    letters = _mailbox(address)
    spelt = {letters, _run_together(letters)}
    return any(not spelt.isdisjoint(_address_forms(name))
               or (abbreviated and not spelt.isdisjoint(_short_forms(name))) for name in names)


def _addressed(folded: str, names: Iterable[str]) -> bool:
    """Whether an e-mail address or a web address in ``folded`` spells one of ``names``."""
    if "@" not in folded and "://" not in folded:
        return False
    seen = _fold(unquote_plus(folded)) if "%" in folded else folded
    # only the names whose letters are in the text at all: most texts that hold an address name nobody
    near = [name for name in names if name.startswith(_IN_ADDRESS) or all(run in seen for run in _stretches(name))]
    if not near:
        return False
    return any(_email_names(found, near) for found in _EMAIL.findall(folded)) \
        or any(_url_names(found, near) for found in _URL.findall(folded))


def _mentions(line: Any, names: list[str]) -> bool:
    """Whether ``line`` names one of the folded ``names``: in words (``_name_pattern``) or in an address. The one rule
    for "this text names this person"."""
    read = _read(str(line))             # spaces stay as they are: the pattern takes any run of them
    for name in names:
        for run in _stretches(name):
            if run not in read:         # by far the most texts: the pattern is not asked
                break
        else:
            if name and _name_pattern(name).search(read):
                return True
    return _addressed(read, names)


def _found(text: str, pattern: re.Pattern[str]) -> list[tuple[int, int]]:
    """Where ``pattern``, written for folded text, matches ``text`` as written: each character of the folded reading is
    traced back to the one it came from, so that a name is cut out and nothing else changes."""
    if text.isascii():
        return [match.span() for match in pattern.finditer(text.casefold())]
    folded: list[str] = []
    origin: list[tuple[int, int]] = []
    start = 0
    while start < len(text):
        end = start + 1
        while end < len(text) and unicodedata.combining(text[end]):     # a letter and its marks fold together
            end += 1
        piece = _read(text[start:end])
        folded.append(piece)
        origin += [(start, end)] * len(piece)
        start = end
    return [(origin[m.start()][0], origin[m.end() - 1][1]) for m in pattern.finditer("".join(folded)) if m.group()]


def _replaced(text: str, spans: list[tuple[int, int]], with_text: str) -> str:
    """``text`` with every span replaced, spans that overlap as one."""
    out, at = [], 0
    for start, end in sorted(spans):
        if start >= at:
            out += [text[at:start], with_text]
        at = max(at, end)
    return "".join(out) + text[at:]


def _cut(text: str, names: list[str]) -> str:
    """``text`` without what spells one of ``names``, and without the telephone numbers and shortened addresses of the
    sentences that did."""
    spans = [span for name in names for span in _found(text, _name_pattern(name))]
    spans += [m.span() for m in _URL.finditer(text) if _url_names(m.group(), names)]
    spans += [m.span() for m in _EMAIL.finditer(text) if _email_names(m.group(), names)]
    edges = [0, *(m.end() for m in _SENTENCE_END.finditer(text)), len(text)]
    named = {i for first, last in spans for i in range(bisect_right(edges, first) - 1, bisect_left(edges, last))}
    for i in sorted(named):
        start, sentence = edges[i], text[edges[i]:edges[i + 1]]
        spans += [(start + m.start(), start + m.end()) for m in _PHONE.finditer(sentence)]
        spans += [(start + m.start(), start + m.end()) for m in _EMAIL.finditer(sentence)
                  if _email_names(m.group(), names, abbreviated=True)]
    return _replaced(text, spans, _ERASED_TEXT)


_COMPANY_WORDS = re.compile(r"[^\W_]+(?:/[^\W_]+)*")          # "A/S" is one form


@functools.lru_cache(maxsize=4096)
def _bare(company: str) -> str:
    """A company's name without its legal form (``namesafe``'s list, and "(publ)"), folded as erased names are."""
    return " ".join(word for word in _COMPANY_WORDS.findall(_fold(company))
                    if namesafe.fold(word) not in namesafe.LEGAL_FORMS and namesafe.fold(word) != "publ")


def names_company(company: str, name: str) -> bool:
    """Whether a company called ``company`` is the person ``name`` (folded). A sole trader's firm goes by their full name,
    and more ("Karin Lindqvist Redovisning"). A single word is in many companies' names ("Berg Industri"), so one has to
    be all of the name but its legal form."""
    if " " in name:
        return _mentions(company, [name])
    word = _bare(name)
    return bool(word) and re.fullmatch(re.escape(word) + r"(?: ?[sn])?", _bare(company)) is not None


def _without_names(value: Any, names: list[str]) -> Any:
    """Every string under ``value`` that names one of ``names`` (``_mentions``) loses it — an evidence quote, a signal
    summary, an error text — and a string that is such a person's web address is blanked. When the name cannot be cut out
    cleanly the whole string goes. A string that names nobody is returned as it was."""
    if isinstance(value, str):
        if not _mentions(value, names):
            return value
        if _URL.fullmatch(value) and _url_names(value, names):
            return ""
        text = _cut(value, names)
        return _ERASED_TEXT if _mentions(text, names) else text
    if isinstance(value, dict):
        return {key: _without_names(item, names) for key, item in value.items()}
    if isinstance(value, list):
        return [_without_names(item, names) for item in value]
    return value


def was_erased_from(text: str) -> bool:
    """Whether an erasure has taken a name out of ``text``: the index can no longer tell from what is left."""
    return _ERASED_TEXT in text


@functools.lru_cache(maxsize=1024)
def _slug_runs(folded_name: str) -> frozenset[tuple[str, ...]]:
    """The name's words in order: as written, and in the two ways an address writes a letter that has a mark."""
    ways = (folded_name, _plain(folded_name), _plain(folded_name.translate(_TWO_LETTERS)))
    return frozenset(words for words in (tuple(_WORDS.findall(way)) for way in ways) if words)


def _studies_without(studies: dict[str, Any], name: str) -> dict[str, Any]:
    """A run's studies (``RunResult.studies``, progress Ruling 9) list other people's posts: an item whose title or
    snippet names the erased person loses it — blank, because the item is the post, not the name — and its address
    when the address spells the name; every other string of a study that names them loses the name as any stored
    text does."""
    def item_without(item: Any) -> Any:
        if not isinstance(item, dict):
            return _without_names(item, [name])
        return {key: "" if (key in ("title", "snippet") and isinstance(value, str) and _mentions(value, [name]))
                or (key == "url" and isinstance(value, str) and _url_names(value, [name]))
                else _without_names(value, [name]) for key, value in item.items()}

    return {key: {field: [item_without(item) for item in value] if field == "top" and isinstance(value, list)
                  else _without_names(value, [name]) for field, value in study.items()}
            if isinstance(study, dict) else _without_names(study, [name]) for key, study in studies.items()}


_ENDING_MAX = 5             # letters of the longest ending taken off a name ("Virtaselle")


@functools.lru_cache(maxsize=4096)
def _uninflected(word: str) -> tuple[str, ...]:
    """What the last word of a name may be without its ending: ``_endings``, read the other way round."""
    found = [stem for stem in (word[:cut] for cut in range(len(word) - 1, max(0, len(word) - 1 - _ENDING_MAX), -1))
             if re.fullmatch(_endings(stem), word[len(stem):])]
    changed = re.fullmatch(rf"(\w\w+?){_NEN_CASE}", word)
    return (*found, f"{changed[1]}nen") if changed else tuple(found)


def _one_name(gap: str, before: str) -> bool:
    """Whether ``gap``, in folded text, can stand between two words of one name, the first of them ``before``: a space, a
    hyphen, an apostrophe; a full stop only after an initial or a short form ("Jr. Berg"), not where a sentence ends."""
    return gap in (" ", "-", "'") or (gap in (".", ". ") and len(before) <= 3)


def _offered(value: Any) -> set[str]:
    """Every name the strings under ``value`` could spell, for an index that holds hashes and can only be asked: each run
    of up to ``_NAME_WORDS`` words that one name can hold, as written and without an ending; an address's words set
    apart; and, marked as such (``_IN_ADDRESS``), the letters an address runs together."""
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        return set().union(*map(_offered, value))
    if not isinstance(value, str):
        return set()
    texts = list(folds(value))
    names: set[str] = set()
    if "://" in value:
        texts.append(" ".join(_WORDS.findall(_fold(unquote_plus(value)))))
        for url in _URL.findall(value):
            names.add(_fold(url))               # somebody may have filed the address itself
            names.update(_IN_ADDRESS + slug for slug in _slugs(url))
    if "@" in value:
        for found in _EMAIL.findall(value):
            texts.append(" ".join(_WORDS.findall(_fold(found.split("@")[0]))))
            names.update((_fold(found), _IN_ADDRESS + _mailbox(found)))
    for text in texts:
        words = [match.span() for match in _WORDS.finditer(text)]
        for index in range(len(words) - 1):
            if text[words[index][1]:words[index + 1][0]].strip() != ",":
                continue
            for before in range(max(0, index - 2), index + 1):              # "Last, First", read the other way round
                for _, end in words[index + 1:index + 4]:
                    names.add(f"{text[words[index + 1][0]:end]} {text[words[before][0]:words[index][1]]}")
        for index, (start, _) in enumerate(words):
            previous = words[index]
            for last, end in words[index:index + _NAME_WORDS]:
                if last > previous[1] and not _one_name(text[previous[1]:last], text[previous[0]:previous[1]]):
                    break
                previous = (last, end)
                names.add(text[start:end])
                edge = text.rfind(" ", start, end) + 1 or start         # where its last word begins
                names.update(text[start:edge] + stem for stem in _uninflected(text[edge:end]))
                if end - last <= 3 and text.startswith(".", end):       # "Jr." ends in its full stop
                    names.add(text[start:end + 1])
    return names


def _strings(value: Any) -> Iterator[str]:
    """The strings ``_offered`` reads under ``value``, one by one."""
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        for item in value:
            yield from _strings(item)
    elif isinstance(value, str):
        yield value


def _key(folded_name: str) -> str:
    """What an index entry is made from: for a name of several words its letters as an address runs them together, so that
    "Åsa Öberg", "Asa Oberg" and asa.oberg@ are one entry. One word counts as written, as in a stored text: the entry says
    whether it has a mark, or every "par" would be the erased Pär."""
    if " " in folded_name:
        return f"2:{_run_together(folded_name)}"
    return f"1:{''.join(_WORDS.findall(folded_name))}" if folded_name.isascii() else f"1+:{_run_together(folded_name)}"


def _name_forms(name: str) -> tuple[str, ...]:
    """What an index entry about ``name`` may have been made from (``Store.is_erased``): ``_key`` first, then how earlier
    versions folded a name. Letters read off an address (``_IN_ADDRESS``) can be any name they spell, in any order.
    Most of what is offered was cut from folded text, which is seen without folding it again."""
    if name.startswith(_IN_ADDRESS):
        letters = name[1:]
        turned = [letters[cut:] + letters[:cut] for cut in range(len(letters))]
        halves = [(letters[:cut], letters[cut:]) for cut in range(1, len(letters))]
        return tuple(dict.fromkeys((f"1:{letters}", f"1+:{_run_together(letters)}",
                                    *(f"2:{_run_together(one)}" for one in turned), letters,
                                    *(f"{one} {other}" for pair in halves for one, other in (pair, pair[::-1])))))
    if name.casefold() == name and unicodedata.is_normalized("NFKC", name) \
            and (name.isascii() or not (_APOSTROPHES.search(name) or _DASHES.search(name) or _INVISIBLE.search(name))):
        folded = " ".join(name.split())
        return _key(folded), folded
    folded, *older = folds(name)
    return tuple(dict.fromkeys((_key(folded), folded, *older, " ".join(name.casefold().split()))))


def _sites(version: dict[str, Any]) -> list[str]:
    """The sites a Product Model or playbook is about: the seller's own and those it quotes or names by address."""
    return [str(version.get("seller_site") or ""),
            *(text for text in _strings(version) if text.startswith(("https://", "http://")))]


def _row_without(words: dict[str, str], meta: dict[str, Any],
                 names: list[str]) -> tuple[dict[str, str], dict[str, Any]]:
    """``_erase_from_sources``' rule for a provenance row on its way in: a row that spells the person out keeps no title,
    snippet, query or redirect's end, and its address only where the address does not spell them."""
    spelt = _url_names(words["url"], names)
    if spelt or _url_names(str(meta.get("final_url") or ""), names) \
            or any(_mentions(words[key], names) for key in ("title", "snippet", "query")):
        words = {**words, "title": "", "snippet": "", "query": "", **({"url": ""} if spelt else {})}
        meta = {key: value for key, value in meta.items() if key != "final_url"}
    return words, _without_names(meta, names)


def _scrubber(names: list[str]) -> tables.Scrub:
    """``tables.Scrub`` for these folded names. Its attributes are what a hook needs besides the words of a text:
    ``options``, for what a run was asked, where a list entry that names the person goes whole; ``is_company``, whether a
    company's name is the person (``names_company``); ``slugs``, each name's words as written and as ASCII, to compare a
    name letter by letter (``memory.spells_name`` on a domain); and ``where``, SQL and its parameters for the rows whose
    given columns can hold a name at all: the hook holds the file's write lock while it reads, so in a table that grows
    with every run SQLite passes over the others."""
    def scrub(value: Any) -> Any:
        return _without_names(value, names)

    scrub.options = lambda value: _rewrite(value, **_erasing_column("options_json", names))[0]  # type: ignore[attr-defined]
    scrub.is_company = lambda company: any(names_company(company, n) for n in names)  # type: ignore[attr-defined]
    scrub.slugs = frozenset(run for name in names for run in _slug_runs(name))  # type: ignore[attr-defined]
    scrub.where = functools.partial(_may_name_sql, names)  # type: ignore[attr-defined]
    return scrub


def _tombstone(result: dict[str, Any], is_target: Callable[[str, str], bool],
               named: tuple[str, frozenset[str]] | None = None) -> tuple[dict[str, Any], int, bool]:
    """Remove every person ``is_target(name, company_domain)`` points at from a stored run result.
    Copy-on-write — the caller's dict is never mutated. Returns the result, how many people were
    removed, and whether anything changed at all.

    ``named`` is ``(folded name, the company's registrable domains)`` when the caller knows who is being
    erased (``erase_person`` does; the snapshot check only has hashes) — the domain as it reads now and
    as it read before the public-suffix table (``_legacy_domain``: a result stored then says "co.in" for
    acme.co.in). Whatever else is stored about that company then loses the name too, person record or
    not: a signal's quote naming the new CEO, a rejected company's evidence.

    A lead whose PERSON goes is a company-only lead from then on, and everything computed from the
    person goes with them: the routing ("a named senior person… do this one yourself"), the person
    dial, the headline and what limits it, the basis lines about the person, the steps to raise
    confidence — recomputed by the rules ``deliver`` applies to a lead found without anybody. Then the
    leads are ranked again and the gap report counted again, or it keeps counting a named person nobody
    may name and the company-only lead keeps the first place a named person earned it."""
    from . import deliver           # here, not at the top: deliver → strategy → documents → … → store

    removed, changed, leads, persons_gone = 0, False, [], False
    for lead in result.get("leads") or []:
        domain = str((lead.get("company") or {}).get("domain", ""))
        patch: dict[str, Any] = {}
        names: list[str] = []
        person = lead.get("person")
        if person and is_target(str(person.get("name", "")), domain):
            names.append(_norm_name(str(person.get("name", ""))))
            patch.update(person=None, status="company_only", approach=None,
                         gaps=[*lead.get("gaps", []), "person_erased_on_request"], **deliver.without_person(lead))
            persons_gone = True
        group = lead.get("buying_group") or []
        hit = [is_target(str(p.get("name", "")), domain) for p in group]
        if any(hit):
            names += [_norm_name(str(p.get("name", ""))) for p, gone in zip(group, hit) if gone]
            patch["buying_group"] = [p for p, gone in zip(group, hit) if not gone]
        removed += len(names)
        if named and _norm_domain(domain) in named[1]:
            names.append(named[0])
        if names:
            for key in _NARRATIVE_FIELDS:
                lines = patch.get(key, lead.get(key))
                if lines:
                    patch[key] = [line for line in lines if not _mentions(line, names)]
            cleaned = _without_names({**lead, **patch}, names)
            changed = changed or cleaned != lead
            lead = cleaned
        leads.append(lead)
    rejected = result.get("rejected") or []
    if named:
        rejected = [_without_names(entry, [named[0]]) if _norm_domain(str(entry.get("domain", ""))) in named[1]
                    else entry for entry in rejected]
        # a row with no address is a target the seller wrote by name and nothing found: it goes as their list entry does
        rejected = [entry for entry in rejected
                    if entry.get("domain") or not names_company(str(entry.get("company_name", "")), named[0])]
        changed = changed or rejected != (result.get("rejected") or [])
    if not changed:
        return result, 0, False
    out = {**result, "leads": leads, **({"rejected": rejected} if "rejected" in result else {})}
    return (deliver.rerank_stored(out) if persons_gone else out), removed, True


def _cleared(result: dict[str, Any], is_target: Callable[[str, str], bool], name: str,
             domains: frozenset[str]) -> tuple[dict[str, Any], int, bool]:
    """What an erasure of ``name`` (folded) at ``domains`` does to a run's result: to the stored copy, and to every
    snapshot written after it. Returns as ``_tombstone`` does."""
    result, removed, changed = _tombstone(result, is_target, (name, domains))
    studies = result.get("studies")
    if isinstance(studies, dict):
        # a study's posts are about no company, so the tombstone's "about that company" never reaches them
        cleaned = _studies_without(studies, name)
        if cleaned != studies:
            result, changed = {**result, "studies": cleaned}, True
    return result, removed, changed


def _rewrite(value: Any, *, evidence_gone: Callable[[dict[str, Any]], bool],
             item_gone: Callable[[dict[str, Any]], bool], string_gone: Callable[[str], bool],
             text: Callable[[str], str], entry_named: Callable[[str], bool] | None = None) -> tuple[Any, int]:
    """A copy-on-write walk of one stored Product Model, playbook or run column, for the two things
    that must be able to reach into them: an erasure and a deleted document. It knows the shapes, not
    the schemas — a *claim* is a dict with an ``evidence`` list — so a model and a playbook are handled
    alike. An evidence entry ``evidence_gone`` points at is removed; a claim left with no evidence that
    said "stated" becomes "inferred", because stated means quoted; a claim in a list whose own words
    ``item_gone`` points at is removed whole (an alternative's angle, a proof, IS its quote); a string
    in a list ``string_gone`` points at is removed (a named customer, a page read); every other string
    passes through ``text``. With ``entry_named``, an entry of a list of companies (``_ENTRY_LISTS``) that it does not
    point at stays exactly as it is. Returns the new value and how many claims and evidence entries went."""
    removed = 0

    def walk(node: Any, listed: bool = False) -> Any:
        nonlocal removed
        if isinstance(node, str):
            return text(node)
        if isinstance(node, list):
            kept: list[Any] = []
            for item in node:
                if listed and isinstance(item, str) and not entry_named(item):
                    kept.append(item)       # cut down to "[erased on request]vigation" it would be searched for
                    continue
                if (isinstance(item, str) and string_gone(item)) or (
                        isinstance(item, dict) and isinstance(item.get("evidence"), list) and item_gone(item)):
                    removed += 1
                    continue
                kept.append(walk(item))
            return kept
        if isinstance(node, dict):
            out: dict[str, Any] = {}
            lost = False
            for key, item in node.items():
                if key == "evidence" and isinstance(item, list):
                    keep = [e for e in item if not (isinstance(e, dict) and evidence_gone(e))]
                    lost, removed = len(keep) < len(item), removed + len(item) - len(keep)
                    out[key] = [walk(e) for e in keep]
                else:
                    out[key] = walk(item, entry_named is not None and key in _ENTRY_LISTS)
            if lost and out.get("status") == "stated" and not out.get("evidence"):
                out["status"] = "inferred"
            return out
        return node

    return walk(value), removed


def _own_words(item: dict[str, Any]) -> list[str]:
    """What a claim itself says — its own strings, not those of the claims or evidence under it."""
    return [v for k, v in item.items() if isinstance(v, str) and k != "fetched_at"]


def _erasing(names: list[str]) -> dict[str, Callable[..., Any]]:
    """``_rewrite``'s rules for an erasure: whatever spells the person out goes, wherever it was read."""
    def mentions(item: dict[str, Any]) -> bool:
        return any(_mentions(value, names) for value in _own_words(item))

    return {"evidence_gone": mentions, "item_gone": mentions,
            "string_gone": lambda value: _fold(value) in names, "text": lambda value: _without_names(value, names),
            "entry_named": lambda value: any(names_company(value, name) for name in names)}


_ASKED = ("goal_json", "plan_json", "options_json")     # what a run was asked for, and what it planned


def _erasing_column(column: str, names: list[str]) -> dict[str, Callable[..., Any]]:
    """``_erasing`` for one column of a run. In what the run was asked and planned, a list entry that names the person
    goes whole: what would be left of it is nothing to exclude by, and a changed entry on the seller's own list is
    searched for as a newly named company."""
    rules = _erasing(names)
    if column in _ASKED:
        rules["string_gone"] = lambda value: _mentions(value, names)
    return rules


def without_named(options: Any, name: str) -> Any:
    """``options`` — a run's, or the ones a workspace saved for its later runs — as an erasure of ``name`` leaves them."""
    return _scrubber([_norm_name(name)]).options(options)  # type: ignore[attr-defined]


_REMOVED_TEXT = "[removed with a deleted document]"


def _forgetting(doc_id: str, entries: list[str], *, inside_text: bool = True) -> dict[str, Callable[..., Any]]:
    """``_rewrite``'s rules for a deleted document: what was quoted from it and the pages it was read
    as go; for a list, so do its entries — a customer, a target — wherever a run wrote them down. A
    list's entries are the very values a headerless upload may have taken for companies although
    they were people (``documents.list_warnings`` tells the client to delete such a list).

    ``inside_text`` also cuts an entry out of running text (a lookalike angle that names customers).
    That is a substring test per entry per string, so a caller passes False for a run's result, which
    holds thousands of strings: there an entry goes where it is a whole value (a rejected company)."""
    prefix = f"upload://{doc_id}/"
    folded = {_fold(entry) for entry in entries if len(_fold(entry)) >= 2}
    patterns: dict[str, re.Pattern[str]] = {}

    def rewrite(value: str) -> str:
        if not folded:
            return value
        low = _fold(value)
        if low in folded:
            return _REMOVED_TEXT
        hits = [entry for entry in folded if entry in low] if inside_text else []
        if not hits:
            return value
        spans = []
        for entry in hits:
            pattern = patterns.setdefault(entry, re.compile(
                r"(?<!\w)" + r"\s+".join(re.escape(part) for part in entry.split()) + r"(?!\w)"))
            spans += _found(value, pattern)
        return _replaced(value, spans, _REMOVED_TEXT)

    return {"evidence_gone": lambda e: str(e.get("url", "")).startswith(prefix), "item_gone": lambda _item: False,
            "string_gone": lambda value: value.startswith(prefix) or _fold(value) in folded, "text": rewrite}


@dataclass(frozen=True)
class _Since:
    """An erasure, or a deleted document, made while runs were going. Such a run works from copies read before, so what
    it writes afterwards is read by these rules too — the index holds hashes, which find a name only where a run has been.
    In memory only, and forgotten with the last of those runs."""

    waiting: set[str]                           # the runs that were going then and still are
    name: str = ""                              # an erasure: the folded name
    domains: frozenset[str] = frozenset()       # and the company's registrable domains
    doc_id: str = ""                            # a deleted document: its id
    entries: tuple[str, ...] = ()               # and, of a list, its lines


# by workspace file, for every Store on it: an erasure runs on a connection of its own, in a thread of its own
_since_lock = threading.Lock()
_going: dict[str, set[str]] = {}            # the runs an engine of this process is working on
_since: dict[str, list[_Since]] = {}
_open: dict[str, list[_Since]] = {}         # erasures that have not returned: a run that starts now is handed them too
_erasures = 0                               # counts the erasures this process has made (``Store._asked``)


def _cutoff(now: datetime | None, days: int) -> str:
    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    # same shape as now_iso(), so a string comparison in SQL is a time comparison
    return (moment.astimezone(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")


def _owner_only(path: Path) -> None:
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass        # a filesystem without modes (a Windows bind mount); the directory is the guard there


class Store:
    def __init__(self, path: Path, *, pepper: str | None = None,
                 is_globally_erased: Callable[[str], bool] | None = None,
                 on_erase: Callable[[str], None] | None = None,
                 previous_peppers: Sequence[str] = (), keeps_memory: bool = True,
                 globally_erased_among: Callable[[list[str]], set[str]] | None = None) -> None:
        from . import memory       # at call time: ``memory`` imports this module
        path.parent.mkdir(parents=True, exist_ok=True)
        self._path = path
        self._file = os.path.realpath(path)         # the key of ``_going`` and ``_since``
        # Page layouts were once remembered in a file of their own. Nothing reads it any more, and no erasure looks there
        for left in path.parent.glob("adaptive.sqlite3*"):
            with suppress(OSError):
                left.unlink()
        self._db = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self._db.create_function("hides", -1, _hides, deterministic=True)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        self._closed = False
        # run → the company domains written about through this Store, never stored (``_touched``)
        self._seen: dict[str, dict[str, None]] = {}
        # what the erasure indexes have already answered, never stored (``_asked``)
        self._answers: tuple[Any, dict[str, bool | None], dict[str, set[bytes]]] = (None, {}, {})
        # an unsound registry entry stops the workspace from opening: a table whose retention or erasure is undecided
        # must not half-work (docs/adr/0030)
        unsound = tables.check() + [f"{t.name} is one of the store's own tables" for t in tables.registered()
                                    if t.name in _OWN_TABLES]
        if unsound:
            self._db.close()
            raise RuntimeError("The feature-table registry is unsound: " + "; ".join(unsound))
        with self._lock:
            memory.note_upgrade(self._db)           # before any table is made
            self._db.executescript(_SCHEMA)
            feature_schema = tables.schema()
            if feature_schema:
                self._db.executescript(feature_schema)
        self._migrate()
        self._is_globally_erased, self._on_erase = is_globally_erased, on_erase
        self._globally_erased_among = globally_erased_among
        if pepper:
            # hosted: derived from PHIUTO_SECRET by the control plane, so it is NOT stored beside the
            # hashes it protects. A pepper an earlier local run left in this file is still honoured
            # for lookups — a change of mode must not forget anyone.
            self._pepper = pepper
            older = [*previous_peppers, self._stored_pepper()]
        else:
            self._pepper, older = self._ensure_pepper(), list(previous_peppers)
        # Only hashes are kept, so an erasure indexed under an earlier pepper cannot be re-hashed:
        # after PHIUTO_SECRET is rotated, the peppers of the secrets before it are still ASKED about
        # (new erasures are written under the current one). Without them a rotation forgets everyone.
        self._older_peppers = tuple(dict.fromkeys(p for p in older if p and p != self._pepper))
        # last, since it asks the erasure index about every company. False — memory switched off, or a public scout's
        # workspace — leaves it owed to a later opening
        if keeps_memory:
            memory.fill_from_history(self)
            from . import marks      # at call time, as ``memory`` above
            marks.tell_memory_what_it_missed(self)

    @property
    def path(self) -> Path:
        return self._path

    # -- low level: each helper finishes its statement, fetch included, before it lets go of the lock
    def _one(self, sql: str, args: tuple[Any, ...] = ()) -> sqlite3.Row | None:
        with self._lock:
            return self._db.execute(sql, args).fetchone()

    def _all(self, sql: str, args: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    def _run(self, sql: str, args: tuple[Any, ...] = ()) -> int:
        """A write; returns the number of rows it changed."""
        with self._lock:
            return self._db.execute(sql, args).rowcount

    def _exec(self, sql: str, args: tuple[Any, ...] = ()) -> int:
        """The old name, kept for code outside this module that only ever *wrote* through it. It is
        ``_run``: what comes back is a row count, never a cursor somebody could step later."""
        return self._run(sql, args)

    # -- the door a feature module reads and writes its own table through (``tables.py``): the helpers above, under
    # names that may be called from outside this module. The statement is finished inside the lock, as everywhere.
    def rows(self, sql: str, args: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
        return self._all(sql, args)

    def row(self, sql: str, args: tuple[Any, ...] = ()) -> sqlite3.Row | None:
        return self._one(sql, args)

    def write(self, sql: str, args: tuple[Any, ...] = ()) -> int:
        """A write to a feature table; returns the number of rows it changed."""
        return self._run(sql, args)

    def tx(self) -> Any:
        """``with store.tx() as db:`` — one atomic read-modify-write on a feature table (``_tx``)."""
        return self._tx()

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        """One atomic read-modify-write. ``BEGIN IMMEDIATE`` takes the file's write lock up front, so
        a second connection (the operator CLI, ``each_store``) waits instead of writing in between.
        Re-entrant: a block opened inside another joins its transaction."""
        with self._lock:
            if self._db.in_transaction:
                yield self._db
                return
            self._db.execute("BEGIN IMMEDIATE")
            try:
                yield self._db
                self._db.execute("COMMIT")
            except BaseException:
                if self._db.in_transaction:
                    self._db.execute("ROLLBACK")
                raise

    def _checkpoint(self) -> None:
        """What was just deleted is still readable in the write-ahead log until the log is folded
        back and truncated. Best effort — a reader on another connection can hold it back, and
        ``close()`` tries again."""
        try:
            with self._lock:
                if not self._db.in_transaction:
                    self._db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()
        except sqlite3.Error:
            pass

    def _migrate(self) -> None:
        wanted = {**_MIGRATIONS, **{t.name: dict(t.added_columns) for t in tables.registered() if t.added_columns}}
        with self._lock:
            for table, columns in wanted.items():
                have = {row["name"] for row in self._db.execute(f"PRAGMA table_info({table})").fetchall()}
                for column, decl in columns.items():
                    if column in have:
                        continue
                    try:
                        self._db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")
                    except sqlite3.OperationalError as exc:
                        # the server and the operator CLI may open an old file at the same moment
                        if "duplicate column" not in str(exc).lower():
                            raise
            if self._k1_bookings():
                # K1's pages had four timestamps nobody read and ONE reported invitee, and their tokens were derived
                # from the SHARE token, which no longer keys a page (K1g M1): rebuilt, not converted — nothing shipped
                # with it — so its pages go, the seller's link stays, and the owner's next PUT mints pages again. The
                # check is made again under the write lock: two openers of one old file rebuild it once (K1g LOW b).
                with self._tx() as db:
                    if self._k1_bookings():
                        db.execute("DROP TABLE bookings")
                        db.execute(_BOOKINGS)

    def _k1_bookings(self) -> bool:
        with self._lock:
            rows = self._db.execute("PRAGMA table_info(bookings)").fetchall()
        return "provider_invitee" in {row["name"] for row in rows}

    def _stored_pepper(self) -> str | None:
        row = self._one("SELECT value FROM meta WHERE key='erasure_pepper'")
        return str(row["value"]) if row else None

    def _ensure_pepper(self) -> str:
        stored = self._stored_pepper()
        if stored:
            return stored
        # OR IGNORE, then read back: the server and the operator CLI may open a new file at the same
        # moment, and both must end up with the pepper that was written first
        self._run("INSERT OR IGNORE INTO meta(key,value) VALUES('erasure_pepper',?)", (secrets.token_hex(16),))
        pepper = self._stored_pepper()
        if not pepper:
            raise RuntimeError(f"The erasure pepper could not be stored in {self._path.name}.")
        return pepper

    def close(self) -> None:
        """Fold the write-ahead log back into the main file, then close. Idempotent."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
            try:
                self._db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()
            except sqlite3.Error:
                pass    # another connection holds the file; closing still has to happen
            self._db.close()

    def backup(self, dest: Path) -> Path:
        """A consistent copy through SQLite's online backup — a plain file copy of a WAL database
        can be empty. The copy is verified before it is reported as a backup.

        The copy holds every prospect's name and contact route, and it lands outside the 0700
        workspace directory: it is owner-only BEFORE SQLite writes the first page into it."""
        dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.close(os.open(dest, os.O_CREAT | os.O_WRONLY, 0o600))
        _owner_only(dest)           # covers a file that was already there
        target = sqlite3.connect(str(dest))
        try:
            with self._lock:
                self._db.backup(target)
            verdict = [str(row[0]) for row in target.execute("PRAGMA integrity_check")]
        finally:
            target.close()
            _owner_only(dest)
        if verdict != ["ok"]:
            raise RuntimeError(f"The backup at {dest} failed SQLite's integrity check: {'; '.join(verdict[:3])}")
        return dest

    # -- runs
    def create_run(self, run_id: str, website: str, options: dict[str, Any]) -> None:
        ts = now_iso()
        self._run(
            "INSERT INTO runs(id,created_at,updated_at,status,website,options_json)"
            " VALUES(?,?,?,?,?,?)",
            (run_id, ts, ts, "queued", website, _dumps(without_personnummer(options))),
        )

    def update_run(self, run_id: str, **fields: Any) -> None:
        if not fields:
            return
        unknown = sorted(set(fields) - _RUN_COLUMNS)
        if unknown:
            raise ValueError(f"not a column of runs: {', '.join(unknown)}")
        if fields.get("error") is not None:
            fields["error"] = scrub(fields["error"])
        for column in _PERSONNUMMER_FREE:
            if fields.get(column) is not None:
                fields[column] = without_personnummer(fields[column])
        # a snapshot's check and its write are one transaction: an erasure on another connection (the server's runs in a
        # thread of its own) is then seen by the check, or rewrites what was written — it cannot land between the two
        with self._tx():
            said = {column: fields[column] for column in _ERASABLE if fields.get(column) is not None}
            if said:
                index = self._index()
                result = said.pop("result_json", None)
                if result is not None:
                    fields["result_json"] = self._without_erased(index, run_id, result)
                # what else a run writes from memory — an exception's text, the goal, the plan, the options
                names = self._erased_written(index, run_id, (), said) if said else []
                if names:
                    for column, value in said.items():
                        fields[column] = _rewrite(value, **_erasing_column(column, names))[0]
                for column in _ERASABLE:
                    if fields.get(column) is not None:
                        fields[column] = self.as_handed(run_id, column, fields[column])
            cols, args = [], []
            for key, value in fields.items():
                cols.append(f"{key}=?")
                args.append(value if isinstance(value, (str, int, float, type(None))) else _dumps(value))
            args += [now_iso(), run_id]
            self._run(f"UPDATE runs SET {', '.join(cols)}, updated_at=? WHERE id=?", tuple(args))

    def set_run_extras(self, run_id: str, extras: dict[str, Any]) -> None:
        """What the server attached to a run beyond the engine's own options (document ids, the
        playbook mode). Scrubbed like the ledger: it is written by request-handling code."""
        self.update_run(run_id, extras_json=_scrubbed(extras))

    def set_run_strategy(self, run_id: str, strategy: dict[str, Any]) -> None:
        self.update_run(run_id, strategy_json=strategy)

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        row = self._one("SELECT * FROM runs WHERE id=?", (run_id,))
        if not row:
            return None
        out = dict(row)
        for key in _RUN_JSON:
            raw = out.pop(key)
            out[key.removesuffix("_json")] = _loads(raw) if raw else None
        raw = out.pop("extras_json")
        out["extras"] = _loads(raw) if raw else {}
        out["outcomes"] = self.get_outcomes(run_id)
        return out

    def run_extras(self, run_id: str) -> dict[str, Any]:
        """``get_run(run_id)["extras"]`` without parsing the rest of the row — a stage of a run reads
        its inputs while that row also holds a result snapshot of any size. ``{}`` for a run started
        with none (the CLI), and for a run that does not exist."""
        row = self._one("SELECT extras_json FROM runs WHERE id=?", (run_id,))
        extras = _loads(row["extras_json"]) if row and row["extras_json"] else {}
        return extras if isinstance(extras, dict) else {}

    def run_strategy(self, run_id: str) -> dict[str, Any] | None:
        """``get_run(run_id)["strategy"]`` alone: the playbook this run works from, which is the
        seller's approved edit once there is one (``set_run_strategy``). Read once per lead."""
        row = self._one("SELECT strategy_json FROM runs WHERE id=?", (run_id,))
        strategy = _loads(row["strategy_json"]) if row and row["strategy_json"] else None
        return strategy if isinstance(strategy, dict) else None

    def list_runs(self, limit: int = 30) -> list[dict[str, Any]]:
        rows = self._all(
            "SELECT id,created_at,status,stage,website FROM runs ORDER BY created_at DESC LIMIT ?",
            (limit,),
        )
        return [dict(r) for r in rows]

    def run_sites(self) -> dict[str, str]:
        """``{run id: the seller's website}``, spelled as discovery keys a site (``urls.isolated_site``). Two websites in
        one workspace are two sellers: what runs for one teach is not read by runs for the other (``rules``,
        ``history``)."""
        rows = self._all("SELECT id, website FROM runs")
        site = {website: isolated_site(website) for website in {row["website"] for row in rows}}
        return {row["id"]: site[row["website"]] for row in rows}

    # what a run spends BEFORE the plan is made (the seller's site read, the playbook): the preview does not estimate it
    _PRE_PLAN_SEAMS = ("product.model", "doc.transcribe", "strategy.%")

    def estimate_calibration(self, limit: int = 12, minimum: int = 3) -> tuple[float, float]:
        """``(cost_scale, time_scale)``: by how much finished runs of this store ended up off the preview's raw
        estimate, as the median of ``actual / raw estimate`` over the last ``limit`` runs that have both. ``(1, 1)``
        until ``minimum`` runs say anything — one odd run does not move an estimate — and clamped to a quarter and four
        times: a calibration corrects a constant, it does not replace the estimate.

        Only a run that ran its course says anything: one that stopped on its budget or its clock, or was cancelled, cost
        what its ceiling said, and a continuation or a standing scout's run did a part of what was estimated; and a run that paused for the seller's review spent most of its minutes waiting for them,
        so it says nothing about time. It says what it cost when the lead count was not changed at the plan pause
        (``same_count_at_review``). A stored estimate that an earlier version priced from unit costs
        (``history_runs``) is left out of the cost ratio: the ratio corrects the plan's own constants, which it did not
        use.
        The spend counted is the plan's own (the model call that read the seller's site and the playbook, made before
        the plan existed, are left out, and so is the thorough search, which no plan counts; its minutes are in the
        run's clock, so a thorough run says nothing about time). Read in SQL, so a result of any size is never parsed
        here; a row that will not parse costs that row, never the estimate."""
        skip = " AND ".join(f"COALESCE(json_extract(c.value,'$.seam'), '') NOT LIKE '{seam}'"
                            for seam in (*self._PRE_PLAN_SEAMS, "seed.deep"))
        try:
            rows = self._all(
                "SELECT json_extract(plan_json,'$.preview.est_cost_eur') AS est_cost,"
                "       json_extract(plan_json,'$.preview.est_minutes') AS est_minutes,"
                "       json_extract(plan_json,'$.preview.cost_scale') AS cost_scale,"
                "       json_extract(plan_json,'$.preview.time_scale') AS time_scale,"
                "       json_extract(plan_json,'$.preview.history_runs') AS history_runs,"
                "       json_extract(plan_json,'$.preview.same_count_at_review') AS same_count,"
                "       json_extract(result_json,'$.elapsed_seconds') AS seconds,"
                "       json_extract(options_json,'$.review') AS review,"
                "       json_extract(options_json,'$.thorough') AS thorough,"
                f"      (SELECT COALESCE(SUM(json_extract(c.value,'$.est_eur')), 0)"
                f"         FROM json_each(result_json,'$.costs') AS c WHERE {skip}) AS spent "
                # the newest finished runs are picked by their ids FIRST, so the cost of this read does not grow with the
                # store's history, and only then are their (large) results parsed
                "FROM runs WHERE id IN (SELECT id FROM runs WHERE status='done' ORDER BY created_at DESC LIMIT ?) "
                "AND json_valid(plan_json) AND json_valid(result_json) AND json_type(result_json,'$.costs')='array' "
                "AND json_extract(result_json,'$.gap_report.termination') IN ('goal_satisfied','diminishing_returns') "
                # a continuation and a standing scout's run did a part of what their estimate counted on
                "AND COALESCE(CASE WHEN json_valid(extras_json) THEN COALESCE(json_extract(extras_json,'$.continues'),"
                "             json_extract(extras_json,'$.watch_id')) END, '') = '' "
                # one that judged no company (none delivered, none turned away on a reading) shows nothing of its cost
                "AND NOT CASE WHEN json_valid(result_json) THEN json_array_length(result_json,'$.leads') IS 0 AND "
                "    NOT EXISTS (SELECT 1 FROM json_each(result_json,'$.rejected') AS r WHERE "
                "                json_extract(r.value,'$.stage') IN ('website','criteria','rule')) ELSE 0 END "
                "ORDER BY created_at DESC LIMIT ?", (_CALIBRATION_WINDOW, limit))
        except sqlite3.Error:
            return 1.0, 1.0
        costs: list[float] = []
        times: list[float] = []
        for row in rows:
            comparable = not row["history_runs"] and (not row["review"] or row["same_count"])
            for ratios, estimate, actual, scale in (
                    (costs, row["est_cost"], row["spent"] if comparable else None, row["cost_scale"]),
                    (times, row["est_minutes"],
                     None if row["review"] or row["thorough"] else (row["seconds"] or 0) / 60, row["time_scale"])):
                try:
                    raw = float(estimate) / float(scale or 1.0)
                    if raw > 0 and actual is not None and float(actual) > 0:
                        ratios.append(float(actual) / raw)
                except (TypeError, ValueError, ZeroDivisionError):
                    continue
        cost, time = (round(min(4.0, max(0.25, statistics.median(r))), 3) if len(r) >= minimum else 1.0
                      for r in (costs, times))
        return cost, time

    # -- the assessment cache (docs/PIPELINE-STEP-3-4 D8): the model's PROPOSAL for one prompt, kept so that the same
    # prompt asked again costs nothing. Company facts read from the company's own pages — and a page can name a
    # person — so it is treated like a cached page: it goes with the company's erasure and at the pages' own age.
    def get_assessment(self, key: str, max_age_days: int) -> str | None:
        """The stored proposal for ``key``, or None when there is none, it is older than ``max_age_days``, or the
        database cannot answer (a cache miss is never an error)."""
        try:
            row = self._one("SELECT json, created_at FROM assessments WHERE key=?", (key,))
        except sqlite3.Error:
            return None
        if not row or str(row["created_at"]) < _cutoff(None, max_age_days):
            return None
        return str(row["json"])

    def put_assessment(self, key: str, domain: str, payload: str) -> None:
        """Keep a proposal, replacing an older row for the key (two runs writing the same key write the same thing, and an
        expired row left in place would leave the key uncached until the sweep). The text passes the same
        personal-number mask as a stored result."""
        try:
            with self._tx():
                domain = _norm_domain(domain)
                # as ``_purge_assessments``, for one read before an erasure and written after it
                if any(s.name and (domain in s.domains or _prints_name(payload, s.name)) for s in self._handed()):
                    return
                self._run("INSERT OR REPLACE INTO assessments(key,domain,created_at,json) VALUES(?,?,?,?)",
                          (key, domain, now_iso(), mask_personnummer(payload)))
        except sqlite3.Error:
            return

    def drop_assessment(self, key: str) -> None:
        try:
            self._run("DELETE FROM assessments WHERE key=?", (key,))
        except sqlite3.Error:
            return

    def _purge_assessments(self, name: str, company_domain: str) -> int:
        """Erasure: every proposal read from the company's pages, and any that prints the person's name."""
        domain, target = _norm_domain(company_domain), _norm_name(name)
        # an older row may be filed under the domain as it read before the public-suffix table (``_legacy_domain``)
        gone = self._run("DELETE FROM assessments WHERE domain IN (?,?)",
                         (domain, _legacy_domain(company_domain))) if domain else 0
        if target:
            # read as the payload cache is: the name as a reader sees it, folded the way the pages' are — SQLite's own
            # lower() folds ASCII only, and a proposal is stored with its accents as written
            may_name, args = _may_name_sql([target], "json")
            rows = self._all(f"SELECT key, json FROM assessments WHERE {may_name}", args)
            doomed = [row["key"] for row in rows if _prints_name(row["json"], target)]
            for start in range(0, len(doomed), 200):
                chunk = doomed[start:start + 200]
                gone += self._run(f"DELETE FROM assessments WHERE key IN ({','.join('?' * len(chunk))})", tuple(chunk))
        return gone

    def count_runs_since(self, iso_ts: str) -> int:
        row = self._one("SELECT COUNT(*) AS n FROM runs WHERE created_at>=?", (iso_ts,))
        return int(row["n"]) if row else 0

    def active_run_ids(self, created_before: str | None = None) -> list[str]:
        marks = ",".join("?" * len(_LIVE))
        rows = self._all(f"SELECT id FROM runs WHERE status IN ({marks}) AND (? IS NULL OR created_at < ?) "
                         "ORDER BY created_at", (*_LIVE, created_before, created_before))
        return [str(r["id"]) for r in rows]

    def mark_interrupted(self, run_id: str, *, error: str = INTERRUPTED_ERROR, message: str = INTERRUPTED_MESSAGE) -> bool:
        """Close one run as ``interrupted`` — or as ``done``, when all that is missing is the write of its end
        (:meth:`finish_delivered`). A run that already reached ``done`` or ``failed`` keeps
        its own ending; ``cancelled`` does not, because a shutdown cancels tasks to stop them."""
        if self.finish_delivered(run_id):
            return True
        with self._tx() as db:
            cur = db.execute(
                "UPDATE runs SET status='interrupted', error=?, updated_at=? "
                "WHERE id=? AND status NOT IN ('done','failed','interrupted')",
                (error, now_iso(), run_id))
            if cur.rowcount:
                # kind "done" is what ends the event stream a browser may still be holding open
                self.add_event(run_id, "done", message, {"status": "interrupted"})
            return bool(cur.rowcount)

    def finish_delivered(self, run_id: str) -> bool:
        """Close as ``done`` a run that is still open though it delivered: only a run's last result carries a gap
        report. False when the run is not such a one."""
        with self._tx() as db:
            cur = db.execute(
                "UPDATE runs SET status='done', stage='done', updated_at=? WHERE id=? "
                "AND status IN ('queued','running','awaiting_user') "
                "AND json_extract(result_json,'$.gap_report') IS NOT NULL", (now_iso(), run_id))
            if cur.rowcount:
                self.add_event(run_id, "done", "Done.", {})
            return bool(cur.rowcount)

    def reconcile_interrupted(self, keep: Iterable[str] = ()) -> int:
        """Approvals, keys and tasks live in memory, so after a restart no ``queued``/``running``/
        ``awaiting_user`` row has anything behind it. ``keep`` names runs that *are* alive in this
        process. Returns how many rows were closed."""
        alive = set(keep)
        return sum(1 for run_id in self.active_run_ids() if run_id not in alive and self.mark_interrupted(run_id))

    # -- the ledger: identifiers, counts and messages; never field values
    def add_event(self, run_id: str, kind: str, message: str, data: dict[str, Any] | None = None) -> int:
        message, data = scrub(message), _scrubbed(data or {})
        with self._tx() as db:      # MAX(seq)+1 then INSERT: two connections would otherwise pick the same seq
            # a run still going names its companies from memory: a name erased meanwhile is taken out on the way in
            domains = [str(data.get(key) or "") for key in ("domain", "target")]
            names = self._erased_written(self._index(), run_id, domains, [message, data])
            if names:
                message, data = _without_names(message, names), _without_names(data, names)
            row = db.execute(
                "SELECT COALESCE(MAX(seq),0)+1 AS n FROM events WHERE run_id=?", (run_id,)
            ).fetchone()
            seq = int(row["n"])
            db.execute(
                "INSERT INTO events(run_id,seq,ts,kind,message,data_json) VALUES(?,?,?,?,?,?)",
                (run_id, seq, now_iso(), kind, message, _dumps(data)),
            )
        return seq

    def events_after(self, run_id: str, after_seq: int) -> list[dict[str, Any]]:
        rows = self._all(
            "SELECT seq,ts,kind,message,data_json FROM events WHERE run_id=? AND seq>? ORDER BY seq",
            (run_id, after_seq),
        )
        return [
            {"seq": r["seq"], "ts": r["ts"], "kind": r["kind"], "message": r["message"],
             "data": _loads(r["data_json"])}
            for r in rows
        ]

    # -- the provenance record, beside the ledger (plan workstream D): every search a run issued, every result it got
    # back and every page it fetched, with the outcome. Unlike the ledger it holds page words — titles, snippets and
    # queries — so it is swept like the page cache, erased like a result, and never part of the workspace export.
    def add_source(self, run_id: str, kind: str, *, lane: str = "", engine: str = "", tier: str = "", query: str = "",
                   url: str = "", title: str = "", snippet: str = "", outcome: str = "",
                   bytes: int = 0,  # noqa: A002 — the column's name
                   meta: dict[str, Any] | None = None) -> int:
        """One row; returns its seq (per run, like the ledger's). Every string is scrubbed as a ledger message is,
        then cut to its cap; ``meta`` is plain JSON — identifiers, counts and flags, never page text. A kind or lane
        outside the vocabulary is a ValueError: a caller's typo must not file a row under a lane nobody reads."""
        if kind not in SOURCE_KINDS:
            raise ValueError(f"not a kind of source row: {kind!r}")
        if lane not in SOURCE_LANES:
            raise ValueError(f"not a provenance lane: {lane!r}")
        if meta is not None and not isinstance(meta, dict):
            raise ValueError("a source row's meta is an object")
        kept = _scrubbed(meta or {})
        try:
            meta_json = json.dumps(kept, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("a source row's meta is plain JSON: identifiers, counts and flags") from exc
        words = {name: scrub(value)[:cap] for name, cap, value in (
            ("query", _SOURCE_CAPS["query"], query), ("url", _SOURCE_CAPS["url"], url),
            ("title", _SOURCE_CAPS["title"], title), ("snippet", _SOURCE_CAPS["snippet"], snippet))}
        with self._tx() as db:      # MAX(seq)+1 then INSERT, in one transaction — as add_event does
            # as in ``add_event``: a row written after an erasure does not bring the name back
            domains = (words["url"], str(kept.get("final_url") or ""))
            names = self._erased_written(self._index(), run_id, domains, [words, kept])
            if names:
                words, kept = _row_without(words, kept, names)
                meta_json = json.dumps(kept, allow_nan=False)
            for since in self._handed(run_id):          # as ``_forget_document`` blanks a query with a list's entry
                if since.entries and words["query"] and self._read_it(since.doc_id, run_id):
                    without = _forgetting(since.doc_id, list(since.entries))["text"]
                    if without(words["query"]) != words["query"]:
                        words = {**words, "query": ""}
            row = db.execute("SELECT COALESCE(MAX(seq),0)+1 AS n FROM sources WHERE run_id=?", (run_id,)).fetchone()
            seq = int(row["n"])
            db.execute(
                "INSERT INTO sources(run_id,seq,ts,kind,lane,engine,tier,query,url,title,snippet,outcome,bytes,meta_json)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (run_id, seq, now_iso(), kind, lane, scrub(engine)[:100], scrub(tier)[:100], words["query"],
                 words["url"], words["title"], words["snippet"], scrub(outcome)[:100], max(0, int(bytes)), meta_json))
        return seq

    @staticmethod
    def _source(row: sqlite3.Row) -> dict[str, Any]:
        out = {key: row[key] for key in row.keys() if key != "meta_json"}
        meta = _loads(row["meta_json"] or "{}")
        out["meta"] = meta if isinstance(meta, dict) else {}
        return out

    def sources_after(self, run_id: str, after_seq: int, *, lane: str = "", limit: int = 200) -> list[dict[str, Any]]:
        """A page of a run's rows after ``after_seq``, in order; ``lane`` narrows it; ``limit`` is held to 1..500."""
        limit = max(1, min(SOURCES_PAGE_MAX, int(limit)))
        where, args = ("run_id=? AND seq>? AND lane=?", (run_id, after_seq, lane)) if lane else \
            ("run_id=? AND seq>?", (run_id, after_seq))
        rows = self._all(f"SELECT {_SOURCE_COLUMNS} FROM sources WHERE {where} ORDER BY seq LIMIT ?", (*args, limit))
        return [self._source(r) for r in rows]

    def source_counts(self, run_id: str) -> dict[str, dict[str, int]]:
        """``{lane: {kind: n}}`` over a run's whole record — the totals a lane shows before its rows are paged in."""
        out: dict[str, dict[str, int]] = {}
        for r in self._all("SELECT lane, kind, COUNT(*) AS n FROM sources WHERE run_id=? GROUP BY lane, kind",
                           (run_id,)):
            out.setdefault(str(r["lane"]), {})[str(r["kind"])] = int(r["n"])
        return out

    # -- booking pages (K1, ledger Ruling 77): the seller's booking link for a finished run — a table of its own, not a
    # column of the run: the run row is the engine's record, which every projection, its version and every export read
    # — and a page per lead, keyed by the SHA-256 of its token (booking.token_hash), with its status and nothing of the
    # prospect's but the invitee URIs a report named (Calendly's pseudonymous ids, at most three). They go with the run
    # (``sweep``), and a revocation deletes both. A page is read back with its ``invitees`` as a list.
    def booking_link(self, run_id: str) -> dict[str, Any] | None:
        row = self._one("SELECT provider,url,created_at FROM booking_links WHERE run_id=?", (run_id,))
        return dict(row) if row else None

    def booking_pages(self, run_id: str) -> list[dict[str, Any]]:
        """Every page of a run's booking link, in the order they were minted."""
        return [_page_row(r) for r in self._all("SELECT * FROM bookings WHERE run_id=? ORDER BY rowid", (run_id,))]

    def set_booking(self, run_id: str, provider: str, url: str,
                    pages: Sequence[tuple[str, str, str]]) -> list[dict[str, Any]]:
        """The run's link set (or changed — every page already minted stays, its token with it) and ``pages`` —
        ``(lead_id, ref, token_hash)`` — added where the lead has none yet (``INSERT OR IGNORE``: the row a lead
        already has wins), in one transaction. Returns every page."""
        now = now_iso()
        with self._tx() as db:
            db.execute("INSERT INTO booking_links(run_id,provider,url,created_at) VALUES(?,?,?,?) ON CONFLICT(run_id) "
                       "DO UPDATE SET provider=excluded.provider, url=excluded.url", (run_id, provider, url, now))
            db.executemany("INSERT OR IGNORE INTO bookings(run_id,lead_id,ref,token_hash,created_at,updated_at) "
                           "VALUES(?,?,?,?,?,?)",
                           [(run_id, lead_id, ref, token_hash, now, now) for lead_id, ref, token_hash in pages])
        return self.booking_pages(run_id)

    def booking_page(self, run_id: str, lead_id: str, token_hash: str, *,
                     opening: bool = False) -> dict[str, Any] | None:
        """The page of ``lead_id`` — only while its row still names ``token_hash``: a page minted again after a
        revocation has another token, so an older one opens nothing even if its control row outlived the revocation.
        ``opening``: an ``issued`` page becomes ``opened``, the first time only."""
        where = "run_id=? AND lead_id=? AND token_hash=?"
        if opening:
            self._run(f"UPDATE bookings SET status='opened', updated_at=? WHERE {where} AND status='issued'",
                      (now_iso(), run_id, lead_id, token_hash))
        row = self._one(f"SELECT * FROM bookings WHERE {where}", (run_id, lead_id, token_hash))
        return _page_row(row) if row else None

    def report_booking(self, run_id: str, lead_id: str, token_hash: str, invitee: str) -> dict[str, Any] | None:
        """A booking the page's browser reported — Calendly's invitee URI, whose path names its event too. Every report
        is counted; an invitee the page does not hold yet is kept while it holds fewer than
        ``booking.MAX_REPORTED_INVITEES`` and is not verified, and makes the page ``reported_unverified`` — a page
        Calendly did not confirm included, since its new invitee was never asked (K1g M1.3; audit BK-M1: the FIRST
        report pinned the page, so a forged one sent first hid the real booking from every check). ``None`` when the
        page is gone."""
        where, key, now = "run_id=? AND lead_id=? AND token_hash=?", (run_id, lead_id, token_hash), now_iso()
        with self._tx() as db:
            row = db.execute(f"SELECT status,invitees FROM bookings WHERE {where}", key).fetchone()
            kept = _invitees(row["invitees"]) if row is not None else []
            if row is not None and row["status"] != "verified" and invitee not in kept \
                    and len(kept) < MAX_REPORTED_INVITEES:
                db.execute(f"UPDATE bookings SET status='reported_unverified', invitees=?, "
                           f"report_count=report_count+1, updated_at=? WHERE {where}",
                           (json.dumps([*kept, invitee]), now, *key))
            elif row is not None:
                db.execute(f"UPDATE bookings SET report_count=report_count+1, updated_at=? WHERE {where}", (now, *key))
        return self.booking_page(run_id, lead_id, token_hash)

    def booking_verdicts(self, run_id: str, verdicts: Mapping[str, bool]) -> int:
        """What Calendly answered for reported pages, by ``ref``: ``verified`` or ``verify_failed``. A verified page
        stays so. Returns how many pages changed."""
        now = now_iso()
        with self._tx() as db:
            return sum(db.execute("UPDATE bookings SET status=?, updated_at=? WHERE run_id=? AND ref=? AND status IN "
                                  "('reported_unverified','verify_failed')",
                                  ("verified" if ok else "verify_failed", now, run_id, ref)).rowcount
                       for ref, ok in verdicts.items())

    def revoke_booking(self, run_id: str) -> int:
        """The link and every page of it gone. Returns how many pages went."""
        with self._tx() as db:
            db.execute("DELETE FROM booking_links WHERE run_id=?", (run_id,))
            return db.execute("DELETE FROM bookings WHERE run_id=?", (run_id,)).rowcount

    # -- payload cache (the warm universe, identity/13 §5)
    def get_payload(self, url: str) -> dict[str, Any] | None:
        row = self._one("SELECT * FROM payloads WHERE url=?", (url,))
        if row is None and url.startswith(("https://", "http://")):
            # the page another address redirected to: the same page, so it is not fetched a second time
            row = self._one("SELECT * FROM payloads WHERE final_url=? ORDER BY fetched_at DESC LIMIT 1", (url,))
        return dict(row) if row else None

    def put_payload(self, url: str, final_url: str, status: int, content_type: str,
                    body: str, outcome: str = "ok", *, etag: str = "", last_modified: str = "", ai_use: str = "") -> None:
        digest = hashlib.sha256(body.encode("utf-8", "ignore")).hexdigest() if body else ""
        with self._tx():
            # a run still going does not put back what ``_purge_payloads`` has just removed
            if any(s.name and ({_norm_domain(url), _norm_domain(final_url)} & s.domains or _prints_name(body, s.name))
                   for s in self._handed()):
                return
            self._run(
                "INSERT OR REPLACE INTO payloads(url,final_url,status,content_type,fetched_at,"
                "payload_hash,body,outcome,etag,last_modified,ai_use) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (url, final_url, status, content_type, now_iso(), digest, body, outcome, etag, last_modified, ai_use),
            )

    def drop_payload(self, url: str) -> int:
        """Forget one cached page, by either the URL asked for or the one that answered. For the
        moment a run finds an **erased** person on a page it just fetched: the person is dropped from
        the run, and the page that names them must not sit in the cache until the sweep (``people.py``
        calls this there). Returns the number of rows removed."""
        return self._run("DELETE FROM payloads WHERE url=? OR final_url=?", (url, url))

    # -- outcomes (loop 3's raw material)
    def set_outcome(self, run_id: str, lead_id: str, mark: str) -> None:
        if mark not in OUTCOME_MARKS:
            raise ValueError(f"unknown outcome mark: {mark}")
        self._run(
            "INSERT OR REPLACE INTO outcomes(run_id,lead_id,mark,ts) VALUES(?,?,?,?)",
            (run_id, lead_id, mark, now_iso()),
        )

    def outcome_rows(self, limit: int = 5000) -> list[tuple[str, str, str, str]]:
        """``(run_id, lead_id, mark, ts)`` of the newest ``limit`` marks of the store, newest first — the raw material of
        ``calibration``. Marks only: no name, no score."""
        rows = self._all("SELECT run_id, lead_id, mark, ts FROM outcomes ORDER BY ts DESC LIMIT ?", (max(1, limit),))
        return [(r["run_id"], r["lead_id"], r["mark"], r["ts"]) for r in rows]

    def calibration_pairs(self, dial: str, limit: int = 100_000) -> list[tuple[float, bool]]:
        """``(score, label)`` of every marked lead whose ``dial`` the mark tests (``outcomes.label``), in ONE statement:
        the marks joined to the run's stored leads. A run whose result is not a JSON object with a ``leads`` array costs
        that run's marks only. No name, no id leaves."""
        from .outcomes import label
        if dial not in ("company_fit", "person_identification"):
            raise ValueError(f"no score to calibrate for {dial!r}")
        rows = self._all(
            "SELECT o.mark AS mark, json_extract(l.value, ?) AS score FROM outcomes o "
            "JOIN runs r ON r.id = o.run_id "
            # CASE is the only guard SQLite promises to evaluate in order: a malformed result costs its own marks, not the query
            "JOIN json_each(CASE WHEN json_valid(r.result_json) THEN CASE WHEN json_type(r.result_json, '$.leads') = 'array' "
            "THEN r.result_json ELSE '{\"leads\":[]}' END ELSE '{\"leads\":[]}' END, '$.leads') l "
            "ON l.type = 'object' AND json_extract(l.value, '$.id') = o.lead_id "
            "ORDER BY o.ts DESC LIMIT ?", (f"$.confidence.{dial}", max(1, limit)))
        out: list[tuple[float, bool]] = []
        for row in rows:
            verdict = label(dial, row["mark"])
            score = row["score"]
            if verdict is not None and isinstance(score, (int, float)) and not isinstance(score, bool):
                out.append((float(score), verdict))
        return out

    def get_outcomes(self, run_id: str) -> dict[str, str]:
        rows = self._all("SELECT lead_id,mark FROM outcomes WHERE run_id=?", (run_id,))
        return {r["lead_id"]: r["mark"] for r in rows}

    # -- erasure: one primitive (03 constraint 8, 12 §6.4)
    @staticmethod
    def _digest(pepper: str, form: str, company_domain: str) -> str:
        return _index_hash(pepper, form, _norm_domain(company_domain))

    def _person_hash(self, name: str, company_domain: str) -> str:
        return self._digest(self._pepper, _name_forms(name)[0], company_domain)

    def person_hash(self, name: str, company_domain: str) -> str:
        """The value ``on_erase`` receives and ``is_globally_erased`` is asked about."""
        return self._person_hash(name, company_domain)

    def company_entries(self, company_domain: str) -> tuple[str, str]:
        """What the shared index is also told about an erasure: that somebody was erased at this company, so that other
        workspaces look for the name in what their runs write about it (``_at_erased``)."""
        return _AT + self._digest(self._pepper, _SOMEBODY, company_domain), _AT

    def is_erased(self, name: str, company_domain: str) -> bool:
        """Fails closed: if the control plane's lookup raises, so does this — the caller then does
        not collect the person, which is the safe side of not knowing."""
        # the later forms are how a name was folded before: an index entry written then still holds. A register writes the
        # surname first, so every order that keeps the words beside each other is asked
        words = _norm_name(name).replace(",", " ").split()
        forms = dict.fromkeys((*_name_forms(name), *(_key(" ".join(words[i:] + words[:i])) for i in range(1, len(words)))))
        # likewise the company's domain as it was read before the public-suffix table (_legacy_domain)
        domains = dict.fromkeys((_norm_domain(company_domain), _legacy_domain(company_domain)))
        hashes = [_index_hash(pepper, form, domain)
                  for pepper in (self._pepper, *self._older_peppers) for form in forms for domain in domains]
        marks = ",".join("?" * len(hashes))
        if self._one(f"SELECT 1 FROM erasure_index WHERE hash IN ({marks})", tuple(hashes)):
            return True
        # a person erased through ANY workspace is never collected again by any workspace (12:349);
        # the global index may hold her under the pepper of an earlier secret, so every hash is asked
        return bool(self._shared_among(hashes))

    def _shared_among(self, hashes: list[str]) -> set[str]:
        """Those of ``hashes`` the shared index holds, asked together where it can be."""
        if self._is_globally_erased is None:
            return set()
        if self._globally_erased_among is None:
            return {h for h in hashes if self._is_globally_erased(h)}
        return set().union(*(self._globally_erased_among(hashes[at:at + _HASHES_AT_ONCE])
                             for at in range(0, len(hashes), _HASHES_AT_ONCE)))

    def erased_scrub(self, names: Iterable[str], company_domain: str) -> tables.Scrub | None:
        """The scrubber for whichever of ``names`` the erasure index holds at this company, or None when it holds none —
        for a writer whose values no erasure has run over (``memory.is_erased_company``). The index keeps hashes, so the
        writer offers every name its values could spell; ``names`` is not read while nobody is erased."""
        if self._is_globally_erased is None and not self._one("SELECT 1 FROM erasure_index LIMIT 1"):
            return None
        found = [n for n in dict.fromkeys(map(_norm_name, names)) if can_erase(n) and self.is_erased(n, company_domain)]
        return _scrubber(found) if found else None

    def holds_erased(self, names: Iterable[str], company_domain: str) -> bool:
        """Whether this workspace's own index holds any of ``names`` at this company — or the shared one, where another
        workspace has erased somebody there. The index is read once, so a writer of many companies, each spelling its name
        many ways, stays cheap; ``names`` is not read while nobody is erased."""
        index = self._index()
        elsewhere = any(self._at_erased(index, [company_domain]).values())
        return bool(index or elsewhere) and bool(self._held(index, names, company_domain, elsewhere))

    def _index(self) -> frozenset[str]:
        """This workspace's own erasure index, whole: a few entries per erasure ever filed."""
        return frozenset(row["hash"] for row in self._all("SELECT hash FROM erasure_index"))

    def _touched(self, run_id: str, domains: Iterable[str]) -> list[str]:
        """Every company domain written about for a run, ``domains`` added: held in memory, never stored. An erasure
        filed after a company's pages were recorded must still find its name in what comes later."""
        new = dict.fromkeys(d for d in map(_norm_domain, domains) if d)
        with self._lock:
            seen = self._seen.pop(run_id, {})       # taken and put back: the run written to longest ago is first out
            seen.update(new)
            if seen:
                self._seen[run_id] = seen
                while len(self._seen) > _RUNS_REMEMBERED:
                    del self._seen[next(iter(self._seen))]
            return list(seen)

    def _at_erased(self, index: frozenset[str], domains: Iterable[str]) -> dict[str, bool]:
        """Those of ``domains`` where somebody has been erased, by the marks ``erase_person_report`` files — and for each,
        whether the shared index says so, and is then to be asked about names there too. A company is asked about once,
        until an erasure is made (``_asked``)."""
        peppers = (self._pepper, *self._older_peppers)
        known = self._asked(index)[0]
        shared = None
        at = {}
        for d in domains:
            if d not in known:
                if shared is None:
                    shared = self._is_globally_erased is not None and self._is_globally_erased(_AT)
                marks = [mark for pepper in peppers for mark in _company_marks(pepper, d)]
                elsewhere = shared and any(self._is_globally_erased(_AT + mark) for mark in marks)
                known[d] = elsewhere if elsewhere or not index.isdisjoint(marks) else None
            if known[d] is not None:
                at[d] = known[d]
        return at

    def _asked(self, index: frozenset[str]) -> tuple[dict[str, bool | None], dict[str, set[bytes]]]:
        """What the indexes have answered so far: company → whether the shared index says somebody was erased there (None:
        neither index does), and company → digests of what was asked about it and held nobody erased. All of it is
        dropped as soon as either index may have gained an entry: after an erasure made by this process (``_erasures``),
        and when this workspace's own index has changed, as it does when ``admin erase`` runs in another process."""
        state = (_erasures, index)
        with self._lock:
            held, marks, cleared = self._answers
            if held != state or len(marks) + sum(map(len, cleared.values())) > _CLEARED_MAX:
                marks, cleared = {}, {}
                self._answers = (state, marks, cleared)
            return marks, cleared

    def _spelt(self, index: frozenset[str], company: str, elsewhere: bool, units: Iterable[Any],
               offered: dict[bytes, set[str]], folded: dict[str, tuple[str, ...]]) -> set[str]:
        """Which names erased at ``company`` the ``units`` spell. A unit is a string, or ``(domain, name, people)`` of a
        company a result names. A unit already answered "nobody" for this company is not asked again (``_asked``): a
        run's next snapshot holds most of the last one's words. ``offered`` keeps what a unit could spell for the next
        company of the same write, and each name's foldings (``folded``)."""
        from . import memory       # at call time: ``memory`` imports this module
        cleared = self._asked(index)[1].setdefault(company, set())
        new: dict[bytes, set[str]] = {}
        for unit in units:
            key = hashlib.blake2b(repr(unit).encode(), digest_size=16).digest()
            if key in cleared or key in new:
                continue
            if key not in offered:
                offered[key] = _offered(unit) if isinstance(unit, str) else set(
                    memory._spellings(memory.company_key(unit[0]), memory._name(unit[1]), unit[2]))
            new[key] = offered[key]
        hits: set[str] = set()
        found = self._held(index, set().union(*new.values()), company, elsewhere, hits, folded)
        cleared.update(key for key, names in new.items() if names.isdisjoint(hits))
        return found

    def _held(self, index: frozenset[str], names: Iterable[str], domain: str, elsewhere: bool = False,
              hits: set[str] | None = None, folded: dict[str, tuple[str, ...]] | None = None) -> set[str]:
        """Which of ``names`` this workspace's index holds at ``domain``: the hashes ``is_erased`` asks, against the index
        as read once, since what a company's pages say spells names by the thousand. ``elsewhere``: the shared index is
        asked as well, about many names at once. ``hits`` is given the names as they were offered, ``folded`` keeps each
        name's foldings for the next company."""
        companies = dict.fromkeys((_norm_domain(domain), _legacy_domain(domain)))      # both as they are hashed
        peppers = (self._pepper, *self._older_peppers)
        folded = {} if folded is None else folded
        found: set[str] = set()
        offered = list(names)
        for start in range(0, len(offered), _ASKED_AT_ONCE):
            asked = []
            for name in offered[start:start + _ASKED_AT_ONCE]:
                forms = folded.get(name)
                if forms is None:
                    forms = folded[name] = _name_forms(name)
                # not one an earlier version let through: scrubbing every "a" would take the text apart
                if can_erase(name):
                    asked.append((name, [_index_hash(pepper, form, company) for pepper in peppers
                                         for form in forms for company in companies]))
            shared = self._shared_among([h for _name, held in asked for h in held]) if elsewhere else set()
            for name, held in asked:
                if any(h in index or h in shared for h in held):
                    found.add(_norm_name(name))
                    if hits is not None:
                        hits.add(name)
        return found

    def _erased_written(self, index: frozenset[str], run_id: str, domains: Iterable[str], values: Any) -> list[str]:
        """The erased names to take out of ``values`` — an event, a provenance row or a run's column on its way in: those
        they spell, erased at a company the run has written about (a press page or a query names no company of its own,
        hence every one), and every name erased while the run was going."""
        touched = self._touched(run_id, domains)
        found = {since.name for since in self._handed(run_id) if since.name}
        at = self._at_erased(index, touched) if index or self._is_globally_erased else {}
        if at:
            units, offered, folded = list(_strings(values)), {}, {}
            for domain, elsewhere in at.items():
                found |= self._spelt(index, domain, elsewhere, units, offered, folded)
        # longest first: where one erased name is part of another, the whole of the longer one goes
        return sorted(found, key=len, reverse=True)

    def _erased_in(self, index: frozenset[str], run_id: str, result: dict[str, Any]) -> dict[str, set[str]]:
        """``{name: company domains}`` of everybody this workspace has erased whom a run's result spells. The index holds
        hashes, so every name a value could spell is offered to it, at each company where somebody was erased: the
        company's name and address as company memory reads them (``memory._spellings``), every run of words of what is
        said about it, and of the studies' posts, which are about no company."""
        about: dict[str, list[tuple[str, str, list[str], Any]]] = {}
        for lead in result.get("leads") or []:
            company = lead.get("company") or {}
            people = [str(p.get("name", "")) for p in (lead.get("person"), *(lead.get("buying_group") or [])) if p]
            domain = str(company.get("domain", ""))
            about.setdefault(_norm_domain(domain), []).append((domain, str(company.get("name", "")), people, lead))
        for entry in result.get("rejected") or []:
            domain = str(entry.get("domain", ""))
            about.setdefault(_norm_domain(domain), []).append((domain, str(entry.get("company_name", "")), [], entry))
        at = self._at_erased(index, self._touched(run_id, about))
        studied = list(_strings(result.get("studies"))) if at else []
        found: dict[str, set[str]] = {}
        offered: dict[bytes, set[str]] = {}
        folded: dict[str, tuple[str, ...]] = {}
        for company, elsewhere in at.items():
            units: list[Any] = list(studied)
            for domain, name, people, entry in about.get(company, []):
                units += _strings(entry)
                units.append((domain, name, tuple(people)))
            for erased in self._spelt(index, company, elsewhere, units, offered, folded):
                found.setdefault(erased, set()).update((company, _legacy_domain(company)))
        return found

    def _without_erased(self, index: frozenset[str], run_id: str, result: Any) -> Any:
        """The live-run race: the engine holds its leads in memory and rewrites the whole result on
        every snapshot, so an erasure applied to the stored copy would be undone by the next one.
        Every incoming result is therefore checked against the erasure index: each person record,
        and — where this workspace has filed an erasure — what is said about a company, which is
        then cleared as the stored copy was (``_cleared``). Skipped outright while nobody has been
        erased, so an ordinary run pays one indexed lookup per snapshot."""
        if self._is_globally_erased is None and not index:
            return result
        parsed = result
        if isinstance(result, str):
            try:
                parsed = json.loads(result)
            except ValueError:
                return result
        if not isinstance(parsed, dict):
            return result

        def is_target(name: str, domain: str) -> bool:
            return bool(name) and self.is_erased(name, domain)

        cleaned, _, changed = _tombstone(parsed, is_target)
        if index or self._is_globally_erased:
            # asked of the result as it came in: a name its person record has just lost is still offered
            found = self._erased_in(index, run_id, parsed)
            for name in sorted(found, key=lambda held: (-len(held), held)):         # longest first
                cleaned, _, about_it = _cleared(cleaned, is_target, name, frozenset(found[name]))
                changed = changed or about_it
        if not changed:
            return result
        return _dumps(cleaned) if isinstance(result, str) else cleaned

    # -- runs that are going while something is erased or deleted (``_Since``)
    def run_started(self, run_id: str) -> None:
        """An engine of this process is working on ``run_id``, from before its row is made until its task has ended."""
        with _since_lock:
            _going.setdefault(self._file, set()).add(run_id)
            for since in _open.get(self._file, []):     # it may read a copy that erasure has not rewritten yet
                since.waiting.add(run_id)

    def going(self) -> frozenset[str]:
        """The runs an engine of this process is working on in this workspace (``run_started``)."""
        with _since_lock:
            return frozenset(_going.get(self._file, ()))

    def run_ended(self, run_id: str) -> None:
        with _since_lock:
            going = _going.get(self._file, set())
            going.discard(run_id)
            if not going:
                _going.pop(self._file, None)
            for since in (*_since.get(self._file, []), *_open.get(self._file, [])):
                since.waiting.discard(run_id)
            left = [since for since in _since.pop(self._file, []) if since.waiting]
            if left:
                _since[self._file] = left

    def _hand_over(self, **what: Any) -> None:
        """Inside the transaction that erases or deletes, so that every write after it sees this: each run that is going
        is handed ``what``."""
        with _since_lock:
            # not the rows that say "running": one no task works on would keep the name until the process ends
            live = set(_going.get(self._file, ()))
            if live:
                _since.setdefault(self._file, []).append(_Since(live, **what))

    def _open_hand_over(self, **what: Any) -> _Since:
        """``_hand_over`` for an erasure, which takes a while: until ``_close_hand_over``, a run that starts is handed
        ``what`` as well."""
        with _since_lock:
            since = _Since(set(_going.get(self._file, ())), **what)
            _open.setdefault(self._file, []).append(since)
        return since

    def _close_hand_over(self, since: _Since) -> None:
        global _erasures
        with _since_lock:
            _erasures += 1          # both indexes are written by now: nothing answered before this is reused
            still = [other for other in _open.pop(self._file, []) if other is not since]
            if still:
                _open[self._file] = still
            if since.waiting:
                _since.setdefault(self._file, []).append(since)

    def _handed(self, run_id: str | None = None) -> list[_Since]:
        """What ``run_id`` — None: any run of this workspace — was going through. Asked inside a write's transaction."""
        if not _since and not _open:        # the common case: nothing was erased or deleted while anything ran
            return []
        with _since_lock:
            held = (*_since.get(self._file, []), *_open.get(self._file, []))
            return [s for s in held if run_id is None or run_id in s.waiting]

    def _read_it(self, doc_id: str, run_id: str) -> bool:
        extras = self.run_extras(run_id)
        return doc_id in [*(extras.get("document_ids") or []), *(extras.get("inherited_document_ids") or [])]

    def as_handed(self, run_id: str, column: str, value: Any) -> Any:
        """``value``, bound for a run's ``column`` (or held in memory for it, to be searched with), without what was
        erased, or deleted with a document it read, while the run was going."""
        for since in self._handed(run_id):
            if since.doc_id:
                if self._read_it(since.doc_id, run_id) or f"upload://{since.doc_id}/" in _dumps(value):
                    rules = _forgetting(since.doc_id, list(since.entries), inside_text=column != "result_json")
                    value = _rewrite(value, **rules)[0]
            elif column != "result_json":
                value = _rewrite(value, **_erasing_column(column, [since.name]))[0]
            else:
                result = json.loads(value) if isinstance(value, str) else value
                if isinstance(result, dict):
                    def is_target(name: str, domain: str, since: _Since = since) -> bool:
                        return _norm_domain(domain) in since.domains and _norm_name(name) == since.name
                    cleaned = _cleared(result, is_target, since.name, since.domains)[0]
                    value = _dumps(cleaned) if isinstance(value, str) else cleaned
        return value

    def without_erased(self, run_id: str, domain: str, value: Any) -> Any:
        """``value`` as a feature table may keep it for this run about the company at ``domain``: without the name of
        anybody erased there before. An erasure goes through the rows it finds; one written after it comes through here."""
        names = self._erased_written(self._index(), run_id, [domain], value)
        return _without_names(value, names) if names else value

    def erase_since(self, db: sqlite3.Connection, run_id: str,
                    hook: Callable[[sqlite3.Connection, tables.Scrub, frozenset[str]], int]) -> None:
        """For a run's writer of a feature table, inside its transaction: what was erased while the run was going is taken
        out of what it has just written, by the table's own erasure rule."""
        for since in self._handed(run_id):
            if since.name:
                hook(db, _scrubber([since.name]), since.domains)

    def _as_version(self, value: Any, read_from: Sequence[str]) -> Any:
        """A Product Model or playbook on its way into the stored versions: without what was erased while a run was going,
        and None when it was read from a document deleted since — that one is not kept."""
        for since in self._handed():
            if since.name:
                value = _rewrite(value, **_erasing([since.name]))[0]
            elif since.doc_id in read_from or f"upload://{since.doc_id}/" in _dumps(value):
                return None
        return value

    def _without_indexed(self, version: Any, run_id: str) -> Any:
        """A Product Model or playbook on its way into the stored versions, checked against the erasure index as a run's
        columns are: at the seller's own site, at the sites it quotes and at every company the run has written about. A
        version is saved from the reading a run holds in memory, so it can hold what the seller was not shown; a later
        run reuses it, and the sweep keeps an approved one however old."""
        index = self._index()
        if not index and self._is_globally_erased is None:
            return version
        names = self._erased_written(index, run_id, _sites(version), [version])
        return _rewrite(version, **_erasing(names))[0] if names else version

    def _purge_payloads(self, name: str, company_domain: str) -> int:
        """Cached page bodies are person-bearing: the company's own pages (its team page is where
        the person was read) and any other cached page that prints the name, such as a press
        article. It is a cache — dropping a row costs one re-fetch.

        The cache can be hundreds of megabytes. Addresses are read first (no bodies); bodies are
        then looked at a chunk at a time, the lock is let go between chunks, and SQLite drops the
        pages that cannot hold the name before Python ever sees them."""
        domain, target = _norm_domain(company_domain), _norm_name(name)
        pages = self._all("SELECT rowid AS id, url, final_url FROM payloads ORDER BY rowid")
        doomed = [p["id"] for p in pages
                  if domain and domain in {_norm_domain(p["url"]), _norm_domain(p["final_url"])}]
        gone = set(doomed)
        rest = [p["id"] for p in pages if p["id"] not in gone] if target else []
        needles = _needles(target)
        sql = ("SELECT rowid AS id, body FROM payloads WHERE rowid BETWEEN ? AND ?"
               + (f" AND {_holds(needles, 'body')}" if needles else ""))
        for start in range(0, len(rest), _SCAN_CHUNK):
            chunk = rest[start:start + _SCAN_CHUNK]
            rows = self._all(sql, (chunk[0], chunk[-1], *needles))
            doomed += [row["id"] for row in rows if row["id"] not in gone and _prints_name(row["body"], target)]
            time.sleep(_HANDOVER_S)
        with self._tx() as db:
            db.executemany("DELETE FROM payloads WHERE rowid=?", [(page_id,) for page_id in doomed])
        return len(doomed)

    def _may_name(self, run_id: str, needles: list[str]) -> bool:
        """A plain read: a run that cannot hold the name is never parsed, and never takes the write lock."""
        if not needles:
            return True
        holds = _holds(needles, *(f"COALESCE({column},'')" for column in _ERASABLE))
        sql = f"SELECT 1 FROM runs WHERE id=? AND ({holds})"
        return self._one(sql, (run_id, *needles * len(_ERASABLE))) is not None

    def _erase_from_run(self, run_id: str, target: str, domains: frozenset[str]) -> tuple[int, bool]:
        """One run, one transaction. The row is read INSIDE it, so neither this process's engine nor
        another connection can land a newer snapshot between the read and the write-back — which
        would replace a run's final result with a tombstoned copy of an older one.

        The result loses the person record and what is said about their company; the Product Model,
        the playbook, the goal, the plan and the options the run worked from lose every quote, claim
        and list entry that spells the name out, wherever it was read — a trade-press sentence a
        playbook specialist quoted is on nobody's company domain, and a reused playbook would carry it
        into every later run.

        ``domains`` are the company's registrable domain as it reads now and as it read before the public-suffix
        table: a lead stored then carries the old reading, and the person in it must go all the same."""
        def is_target(person_name: str, lead_domain: str) -> bool:
            return _norm_domain(lead_domain) in domains and _norm_name(person_name) == target

        with self._tx() as db:
            row = db.execute(f"SELECT {', '.join(_ERASABLE)} FROM runs WHERE id=?", (run_id,)).fetchone()
            if row is None:
                return 0, False
            removed, sets, args = 0, [], []
            if row["result_json"]:
                result, removed, changed = _cleared(_loads(row["result_json"]), is_target, target, domains)
                if changed:
                    sets, args = ["result_json=?"], [_dumps(result)]
            error = _without_names(row["error"], [target]) if row["error"] else row["error"]
            if error != row["error"]:
                sets, args = [*sets, "error=?"], [*args, error]
            for column in _PERSONNUMMER_FREE:
                if row[column]:
                    value = _loads(row[column])
                    cleaned, _gone = _rewrite(value, **_erasing_column(column, [target]))
                    if cleaned != value:
                        sets, args = [*sets, f"{column}=?"], [*args, _dumps(cleaned)]
            if sets:
                db.execute(f"UPDATE runs SET {', '.join(sets)} WHERE id=?", (*args, run_id))
            return removed, bool(sets)

    def _erase_from_versions(self, target: str, needles: list[str]) -> int:
        """The stored Product Models and playbooks, one row per transaction: the name goes from every
        one of them, as from a run's own copy — they are what the next run with the same content
        reuses. A row that no longer parses but holds the name is deleted: nothing can read it."""
        rewritten = 0
        for table in ("seller_models", "strategies"):
            where = f" WHERE {_holds(needles, 'json')}" if needles else ""
            for version in self._all(f"SELECT id FROM {table}{where} ORDER BY rowid", tuple(needles)):
                with self._tx() as db:
                    row = db.execute(f"SELECT json FROM {table} WHERE id=?", (version["id"],)).fetchone()
                    if row is None:
                        continue
                    try:
                        value = _loads(row["json"])
                    except ValueError:
                        db.execute(f"DELETE FROM {table} WHERE id=?", (version["id"],))
                        rewritten += 1
                        continue
                    cleaned, _gone = _rewrite(value, **_erasing([target]))
                    if cleaned != value:
                        db.execute(f"UPDATE {table} SET json=? WHERE id=?", (_dumps(cleaned), version["id"]))
                        rewritten += 1
                time.sleep(_HANDOVER_S)
        return rewritten

    def _erase_from_sources(self, target: str) -> int:
        """Every provenance row of every run that names the person (ledger Ruling 33): a title, snippet or query that
        spells the name out loses all three; an address that spells it (a profile slug, a press article's path) goes
        too — the one asked for, and the one the page answered from (``meta.final_url``: a redirect's end, where a
        ``www.`` spelling of the slug or ``/team/42`` → ``/team/karin-lindqvist`` survives). A row that goes loses
        that end whatever it spells: the row is being blanked anyway. The lane, the outcome and the row itself stay —
        that a page was read is not about anyone. A chunk of rows per lock hold, with SQLite dropping rows that cannot
        hold the name, as the page-cache scan does (``meta_json`` escapes all that is not ASCII, as a stored result
        does, so the needles find it there too)."""
        needles = _needles(target)
        columns = ("title", "snippet", "query", "url", "meta_json")
        holds = _holds(needles, *columns) if needles else "1"
        bounds = self._one("SELECT MIN(rowid) AS lo, MAX(rowid) AS hi FROM sources")
        if bounds is None or bounds["lo"] is None:
            return 0
        sql = f"SELECT rowid AS id, {', '.join(columns)} FROM sources WHERE rowid BETWEEN ? AND ? AND ({holds})"
        blanked = 0
        for start in range(int(bounds["lo"]), int(bounds["hi"]) + 1, _SOURCES_CHUNK):
            doomed: list[tuple[int, bool, dict[str, Any]]] = []
            for row in self._all(sql, (start, start + _SOURCES_CHUNK - 1, *needles * len(columns))):
                meta = _loads(row["meta_json"] or "{}")
                meta = meta if isinstance(meta, dict) else {}           # as ``_source`` reads it
                spelt = _url_names(row["url"], [target])
                if spelt or _url_names(str(meta.get("final_url") or ""), [target]) \
                        or any(_mentions(row[column], [target]) for column in columns[:3]):
                    doomed.append((row["id"], spelt, {k: v for k, v in meta.items() if k != "final_url"}))
            if doomed:
                with self._tx() as db:
                    for row_id, spelt, meta in doomed:
                        db.execute("UPDATE sources SET title='', snippet='', query='', meta_json=?"
                                   + (", url=''" if spelt else "") + " WHERE rowid=?", (_dumps(meta), row_id))
                blanked += len(doomed)
            time.sleep(_HANDOVER_S)
        return blanked

    def _erase_from_events(self, target: str) -> int:
        """Every ledger entry that spells the name out — a stage line about a sole trader carries their name — loses it,
        in its message and its data; the entry stays. Read as ``_erase_from_sources`` reads the provenance rows.
        Returns how many entries changed."""
        needles = _needles(target)
        columns = ("message", "data_json")
        holds = _holds(needles, *columns) if needles else "1"
        bounds = self._one("SELECT MIN(rowid) AS lo, MAX(rowid) AS hi FROM events")
        rewritten = 0
        if bounds is None or bounds["lo"] is None:
            return rewritten
        sql = f"SELECT rowid AS id, message, data_json FROM events WHERE rowid BETWEEN ? AND ? AND ({holds})"
        for start in range(int(bounds["lo"]), int(bounds["hi"]) + 1, _SOURCES_CHUNK):
            doomed: list[tuple[str, str, int]] = []
            for row in self._all(sql, (start, start + _SOURCES_CHUNK - 1, *needles * len(columns))):
                data = _loads(row["data_json"] or "{}")
                message, cleaned = _without_names(row["message"], [target]), _without_names(data, [target])
                if (message, cleaned) != (row["message"], data):
                    doomed.append((message, _dumps(cleaned), row["id"]))
            if doomed:
                with self._tx() as db:
                    db.executemany("UPDATE events SET message=?, data_json=? WHERE rowid=?", doomed)
                rewritten += len(doomed)
            time.sleep(_HANDOVER_S)
        return rewritten

    def _erase_from_features(self, target: str, domains: frozenset[str]) -> int:
        """The registered tables that can carry somebody's words (``tables.FeatureTable.erase``): each takes the name
        out of its own rows, one transaction a table. A table without a hook has said why nobody is in it."""
        scrub = _scrubber([target])
        changed = 0
        for table in tables.registered():
            if table.erase is None:
                continue
            with self._tx() as db:
                changed += int(table.erase(db, scrub, domains))
            time.sleep(_HANDOVER_S)
        return changed

    def erase_person_report(self, name: str, company_domain: str,
                            erase_profile: Callable[[], int] | None = None) -> dict[str, int]:
        """``_erase_report``, with every run that starts before it has returned handed the name too (``_open``).
        ``ValueError`` on a name that cannot be told from the text around it (``NAME_TOO_SHORT``) and on a company's name
        in place of its address (``NOT_AN_ADDRESS``)."""
        if not can_erase(name):
            raise ValueError(NAME_TOO_SHORT)
        if not is_company_address(company_domain):
            raise ValueError(NOT_AN_ADDRESS)
        opened: list[_Since] = []
        try:
            return self._erase_report(name, company_domain, erase_profile, opened)
        finally:
            for since in opened:
                self._close_hand_over(since)

    def _erase_report(self, name: str, company_domain: str, erase_profile: Callable[[], int] | None,
                      opened: list[_Since]) -> dict[str, int]:
        """Tombstone every stored value about one person, block re-collection, and say what was
        done — in counts, which is all an audit row may carry.

        Searched: every stored run result (the person record, the buying group, and whatever else is
        stored about that company that spells the name out), ``runs.error``, the Product Model and
        playbook each run worked from, the stored model and playbook versions a later run reuses
        (a playbook quotes pages somebody else wrote: a trade-press sentence naming a prospect's
        head of sustainability is on nobody's company domain), the cached pages, the provenance record
        with the studies' posts (a search result's title, a profile address), and the options the
        workspace saved for later runs (``erase_profile``, which is kept outside this database). NOT
        searched: the seller's own uploaded documents — that is the seller's material, and taking a name
        out of it is the seller's decision (``delete_document``).

        The counts returned always carry the three the API has had from the start; whatever else
        was rewritten is counted beside them, so that a report of zeroes and nothing more means
        nothing changed.

        It is several transactions, not one, and only the person who asked knows the name again. So it is
        noted as started (by its hash and the company's domain) before the first change and struck off after
        the last: one that died or met a locked database is named by ``unfinished_erasures`` until it is
        filed again. What was done by then stays done.

        It reads a lot. A server calls it through ``asyncio.to_thread`` (``Workspaces.erase_person``
        does) and rate-limits the route; the lock is held for one row at a time."""
        h = self._person_hash(name, company_domain)
        # the index first: from here on is_erased() is true and no snapshot can carry the person in. The second entry
        # says only that somebody was erased at this company, so what a run writes later is searched for the name there
        mark, ts = self._digest(self._pepper, _SOMEBODY, company_domain), now_iso()
        target = _norm_name(name)
        # as it is hashed, as it was read before, and as a feature table holds it ("ß" is not folded there)
        domains = frozenset((_norm_domain(company_domain), _legacy_domain(company_domain), registrable_domain(company_domain)))
        with self._tx():
            self._run("INSERT OR IGNORE INTO erasure_index(hash,created_at) VALUES(?,?),(?,?)", (h, ts, mark, ts))
            self._run("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)", (_ERASING + h, _norm_domain(company_domain)))
            # a run that is going writes from copies read before this: it is handed the name, in memory only
            opened.append(self._open_hand_over(name=target, domains=domains))
        unshared: Exception | None = None
        try:
            # the shared index before the slow part, so that no other workspace collects the person meanwhile
            if self._on_erase:
                self._on_erase(h)
                if self._is_globally_erased:        # a shared index that is read: other workspaces look for the name too
                    for entry in self.company_entries(company_domain):
                        self._on_erase(entry)
        except Exception as exc:  # noqa: BLE001 — the local erasure still happens; the caller then hears of this
            unshared = exc
        purged = self._purge_payloads(name, company_domain)
        assessed = self._purge_assessments(name, company_domain)
        needles = _needles(target)
        versions = self._erase_from_versions(target, needles)
        sources = self._erase_from_sources(target)
        events = self._erase_from_events(target)
        featured = self._erase_from_features(target, domains)
        profiles = erase_profile() if erase_profile else 0
        run_ids = [str(r["id"]) for r in self._all(
            "SELECT id FROM runs WHERE " + " OR ".join(f"{column} IS NOT NULL" for column in _ERASABLE) + " ORDER BY rowid")]
        touched = people = 0
        for index, run_id in enumerate(run_ids):     # one at a time: one result in memory
            if index % _SCAN_CHUNK == _SCAN_CHUNK - 1:
                time.sleep(_HANDOVER_S)
            if not self._may_name(run_id, needles):
                continue
            removed, changed = self._erase_from_run(run_id, target, domains)
            if not changed:
                continue
            touched, people = touched + 1, people + removed
            # counts only — the ledger never carries a person's values, least of all this one's
            self.add_event(run_id, "erasure_applied", _ERASED_MESSAGE,
                           {"people_removed": removed, "payloads_purged": purged})
        # the versions once more: one copied from a run between the first pass and that run's rewrite still holds them
        versions += self._erase_from_versions(target, needles)
        report = {"runs_rewritten": touched, "people_removed": people, "payloads_purged": purged}
        also = {key: count for key, count in (
            ("versions_rewritten", versions), ("events_rewritten", events), ("sources_blanked", sources),
            ("feature_rows", featured), ("assessments_purged", assessed), ("profiles_rewritten", profiles)) if count}
        self.add_event(WORKSPACE_LEDGER, "erasure_applied", _ERASED_NOTE,
                       {**report, "versions_rewritten": versions, **also})
        if unshared:
            self._checkpoint()
            raise unshared
        noted = [_ERASING + self._digest(pepper, form, company_domain)      # one filed before a rotation or an upgrade too
                 for pepper in (self._pepper, *self._older_peppers) for form in _name_forms(name)]
        self._run(f"DELETE FROM meta WHERE key IN ({','.join('?' * len(noted))})", tuple(noted))
        self._checkpoint()
        return {**report, **also}

    def unfinished_erasures(self) -> list[str]:
        """The company domains of the erasures that were started and never finished (the process died, a database was
        locked). No name is kept, so only filing one again finishes it."""
        return [str(r["value"]) for r in self._all("SELECT value FROM meta WHERE key LIKE ? ORDER BY value",
                                                   (_ERASING + "%",))]

    def erase_person(self, name: str, company_domain: str) -> int:
        """``erase_person_report`` for a caller that only wants the number of runs that were rewritten."""
        return self.erase_person_report(name, company_domain)["runs_rewritten"]

    # -- documents the seller uploaded (docs/adr/0011; the originals live in <dir>/uploads/<sha256>)
    @staticmethod
    def _document(row: sqlite3.Row) -> dict[str, Any]:
        """A row as a dict. Warnings that are no longer a JSON list (damaged on disk, edited by hand)
        read as none: one damaged column must not make a document — or a run that chose it — unreadable."""
        out = dict(row)
        try:
            warnings = json.loads(out.pop("warnings_json") or "[]")
        except ValueError:
            warnings = None
        out["warnings"] = [str(w) for w in warnings] if isinstance(warnings, list) else []
        return out

    def add_document(self, *, name: str, kind: str, doc_type: str, sha256: str, size: int | None = None,
                     status: str = "ready", provenance: str = "", text: str = "",
                     warnings: list[str] | None = None, doc_id: str | None = None,
                     bytes: int | None = None) -> dict[str, Any]:  # noqa: A002 — the column's name, accepted too
        if kind not in DOCUMENT_KINDS:
            raise ValueError(f"unknown document kind: {kind}")
        if status not in DOCUMENT_STATUSES:
            raise ValueError(f"unknown document status: {status}")
        doc_id = doc_id or uuid.uuid4().hex[:12]
        n_bytes = size if size is not None else (bytes or 0)
        self._run(
            "INSERT INTO documents(id,name,kind,doc_type,bytes,sha256,status,provenance,chars,text,"
            "warnings_json,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (doc_id, name, kind, doc_type, int(n_bytes), sha256, status, provenance, len(text), text,
             json.dumps(warnings or []), now_iso()),
        )
        added = self.get_document(doc_id)
        assert added is not None
        return added

    def list_documents(self) -> list[dict[str, Any]]:
        """Metadata only — never the text: a list is what the UI polls."""
        rows = self._all(f"SELECT {_DOCUMENT_COLUMNS} FROM documents ORDER BY created_at, rowid")
        return [self._document(r) for r in rows]

    def get_document(self, doc_id: str, with_text: bool = False) -> dict[str, Any] | None:
        columns = _DOCUMENT_COLUMNS + (",text" if with_text else "")
        row = self._one(f"SELECT {columns} FROM documents WHERE id=?", (doc_id,))
        return self._document(row) if row else None

    def find_document_by_sha(self, sha256: str) -> dict[str, Any] | None:
        row = self._one(f"SELECT {_DOCUMENT_COLUMNS} FROM documents WHERE sha256=? ORDER BY created_at, rowid LIMIT 1",
                        (sha256,))
        return self._document(row) if row else None

    def documents_with_sha(self, sha256: str, with_text: bool = False) -> list[dict[str, Any]]:
        """Every document made from the same file, oldest first. A PDF is read by a model once per
        file, not once per row (spec §7), and its original may only go when no row still waits for it."""
        columns = _DOCUMENT_COLUMNS + (",text" if with_text else "")
        rows = self._all(f"SELECT {columns} FROM documents WHERE sha256=? ORDER BY created_at, rowid", (sha256,))
        return [self._document(r) for r in rows]

    def set_document_kind(self, doc_id: str, kind: str) -> bool:
        if kind not in DOCUMENT_KINDS:
            raise ValueError(f"unknown document kind: {kind}")
        return bool(self._run("UPDATE documents SET kind=? WHERE id=?", (kind, doc_id)))

    def set_document_text(self, doc_id: str, text: str, provenance: str, status: str = "ready",
                          warnings: list[str] | None = None, *, only_if_status: str | None = None) -> bool:
        """``warnings=None`` keeps the warnings the document already has. ``only_if_status`` makes the
        write a compare-and-set: it happens only while the row still has that status, and False says
        somebody else got there first — a run and the transcribe route may read the same PDF at once,
        and whichever answers second must not overwrite the transcript the first one stored."""
        if status not in DOCUMENT_STATUSES:
            raise ValueError(f"unknown document status: {status}")
        cols, args = "text=?, chars=?, provenance=?, status=?", [text, len(text), provenance, status]
        if warnings is not None:
            cols, args = cols + ", warnings_json=?", [*args, json.dumps(warnings)]
        where, keys = ("id=? AND status=?", (doc_id, only_if_status)) if only_if_status is not None else ("id=?", (doc_id,))
        changed = bool(self._run(f"UPDATE documents SET {cols} WHERE {where}", (*args, *keys)))
        if changed and not text:
            # text is cleared when it must not be kept (a list an earlier version stored whole): it does
            # not linger in the write-ahead log either, as with a deleted document
            self._checkpoint()
        return changed

    def delete_document(self, doc_id: str) -> dict[str, Any] | None:
        """Delete a document and what was derived from it. Returns what was deleted (without its text),
        so the caller can remove the original from ``uploads/``.

        "Deleted" has to mean gone (spec §5.6): the stored Product Models and playbooks read from it are
        deleted — they would otherwise be reused by the next run with the same content — and every run
        that read it loses what it took from it: the quotes and pages from ``upload://<id>/``, and for
        a list its entries. That is what makes :func:`documents.list_warnings`' advice true: a list
        whose first column held people rather than companies, deleted, takes those names with it."""
        with self._tx() as db:
            row = db.execute(f"SELECT {_DOCUMENT_COLUMNS},text FROM documents WHERE id=?", (doc_id,)).fetchone()
            if row is None:
                return None
            doc = self._document(row)
            db.execute("DELETE FROM documents WHERE id=?", (doc_id,))
            entries = ([_squash_line(line) for line in str(doc.get("text") or "").split("\n")]
                       if doc["kind"] in _LIST_DOCUMENT_KINDS else [])
            self._forget_document(doc_id, [entry for entry in entries if entry])
            self._hand_over(doc_id=doc_id, entries=tuple(entry for entry in entries if entry))
        self._checkpoint()              # a list of lost deals does not linger in the write-ahead log either
        doc.pop("text", None)
        return doc

    def _forget_document(self, doc_id: str, entries: list[str]) -> None:
        """Joins ``delete_document``'s transaction: the versions derived from the document, and the
        runs that chose it, quote it, or reused a version read from it (``extras`` name the latter too) — with the
        searches those runs recorded: a query the
        provider formed from a list ("the official website of each of these companies: …") or one asked about
        a listed company carries the entry, so it is blanked, as an erasure blanks a query that names a person."""
        marker = json.dumps(doc_id)             # as the id is written into a JSON list
        prefix = f"upload://{doc_id}/"
        without_entries = _forgetting(doc_id, entries)["text"]
        quotes = " OR ".join(f"instr(COALESCE({column},''), ?)>0" for column in _FORGOTTEN)
        with self._tx() as db:
            for table in ("seller_models", "strategies"):
                db.execute(f"DELETE FROM {table} WHERE instr(document_ids, ?)>0 OR instr(json, ?)>0", (marker, prefix))
            runs = db.execute(f"SELECT id, extras_json, ({quotes}) AS quoting FROM runs "
                              "WHERE quoting OR instr(COALESCE(extras_json,''), ?)>0",
                              (*[prefix] * len(_FORGOTTEN), marker)).fetchall()
            for run in runs:
                chosen = _loads(run["extras_json"]) if run["extras_json"] else {}
                chosen = chosen if isinstance(chosen, dict) else {}
                read = [*(chosen.get("document_ids") or []), *(chosen.get("inherited_document_ids") or [])]
                if not run["quoting"] and doc_id not in read:
                    continue
                row = db.execute(f"SELECT {', '.join(_FORGOTTEN)} FROM runs WHERE id=?", (run["id"],)).fetchone()
                sets, args = [], []
                for column in _FORGOTTEN:
                    try:
                        value = _loads(row[column]) if row[column] else None
                    except ValueError:
                        continue
                    if value is None:
                        continue
                    cleaned, _removed = _rewrite(value, **_forgetting(doc_id, entries,
                                                                      inside_text=column != "result_json"))
                    if cleaned != value:
                        sets.append(f"{column}=?")
                        args.append(_dumps(cleaned))
                if sets:
                    db.execute(f"UPDATE runs SET {', '.join(sets)} WHERE id=?", (*args, run["id"]))
                if entries:
                    queries = db.execute("SELECT rowid AS id, query FROM sources WHERE run_id=? AND query<>''",
                                         (run["id"],)).fetchall()
                    db.executemany("UPDATE sources SET query='' WHERE rowid=?",
                                   [(q["id"],) for q in queries if without_entries(q["query"]) != q["query"]])

    def documents_bytes(self) -> int:
        row = self._one("SELECT COALESCE(SUM(bytes),0) AS n FROM documents")
        return int(row["n"]) if row else 0

    # -- seller models and playbook versions: immutable rows, the newest one wins. Each row records the
    # documents it was read from, so deleting a document deletes what was derived from it; an erasure
    # and the retention sweep reach into them like into a run. Both are written from a site's pages (or a seller's
    # edit) and quote them, so both pass the personal-number mask at this door, as a run's model and playbook do in
    # update_run: the same words must not be masked in one table and kept in the next.
    def save_seller_model(self, content_key: str, model: dict[str, Any], status: str = "derived", *,
                          document_ids: Sequence[str] = (), run_id: str = "") -> str:
        model_id = uuid.uuid4().hex[:12]
        read_from = list(dict.fromkeys(document_ids))
        with self._tx() as db:
            kept = self._as_version(without_personnummer(model), read_from)
            if kept is not None:
                kept = self._without_indexed(kept, run_id)
                db.execute("INSERT INTO seller_models(id,content_key,status,json,created_at,document_ids) "
                           "VALUES(?,?,?,?,?,?)",
                           (model_id, content_key, status, _dumps(kept), now_iso(), json.dumps(read_from)))
        return model_id

    def seller_model(self, model_id: str) -> dict[str, Any] | None:
        """One stored version's JSON as it is now, which a run that waited reads again: an erasure rewrites it. None
        when it is gone (a deleted document takes its versions with it)."""
        row = self._one("SELECT json FROM seller_models WHERE id=?", (model_id,))
        payload = _loads(row["json"]) if row else None
        return payload if isinstance(payload, dict) else None

    def latest_seller_model(self, content_key: str | None = None, status: str | None = None, *,
                            site: str | None = None) -> dict[str, Any] | None:
        """The stored model plus ``id``, ``content_key``, ``status`` and ``created_at``. None for a row
        that holds valid JSON but no object (damaged, or edited by hand): there is no model in it."""
        row = self._latest("seller_models", "created_at DESC, rowid DESC", content_key, status, site)
        payload = _loads(row["json"]) if row else None
        if not isinstance(payload, dict):
            return None
        return {**payload, "id": row["id"], "content_key": row["content_key"],
                "status": row["status"], "created_at": row["created_at"]}

    def save_strategy(self, content_key: str, strategy: dict[str, Any], status: str = "draft", *,
                      document_ids: Sequence[str] | None = None, run_id: str = "") -> int:
        """Approving or editing a playbook saves a NEW version; nothing is updated in place. Without
        ``document_ids`` (the approve route) a version is read from what the newest version with the
        same content key was read from — an approved edit is the draft it was made from, edited."""
        with self._tx() as db:
            row = db.execute("SELECT COALESCE(MAX(version),0)+1 AS n FROM strategies").fetchone()
            version = int(row["n"])
            if document_ids is None:
                base = db.execute("SELECT document_ids FROM strategies WHERE content_key=? ORDER BY version DESC LIMIT 1",
                                  (content_key,)).fetchone()
                read_from = base["document_ids"] if base else "[]"
            else:
                read_from = json.dumps(list(dict.fromkeys(document_ids)))
            kept = self._as_version(without_personnummer(strategy), json.loads(read_from))
            if kept is not None:
                kept = self._without_indexed(kept, run_id)
                db.execute(
                    "INSERT INTO strategies(id,version,content_key,status,json,created_at,document_ids) "
                    "VALUES(?,?,?,?,?,?,?)",
                    (uuid.uuid4().hex[:12], version, content_key, status, _dumps(kept), now_iso(), read_from))
        return version

    def latest_strategy(self, content_key: str | None = None, status: str | None = None, *,
                        site: str | None = None) -> dict[str, Any] | None:
        """The stored playbook; ``id``, ``version``, ``content_key``, ``status`` and ``created_at``
        come from the row, which is the authority on them. None for a row with no object in it."""
        row = self._latest("strategies", "version DESC", content_key, status, site)
        payload = _loads(row["json"]) if row else None
        if not isinstance(payload, dict):
            return None
        return {**payload, "id": row["id"], "version": row["version"],
                "content_key": row["content_key"], "status": row["status"], "created_at": row["created_at"]}

    def _latest(self, table: str, order: str, content_key: str | None, status: str | None,
                site: str | None = None) -> sqlite3.Row | None:
        """``site``: the seller's website as the stored JSON names it in ``seller_site`` — how a version is found
        again once what was read has changed, and with it the content key."""
        where, args = [], []
        for column, value in (("content_key", content_key), ("status", status)):
            if value is not None:
                where.append(f"{column}=?")
                args.append(value)
        if site is not None:
            where.append("CASE WHEN json_valid(json) THEN json_extract(json, '$.seller_site') END=?")
            args.append(site)
        clause = f" WHERE {' AND '.join(where)}" if where else ""
        return self._one(f"SELECT * FROM {table}{clause} ORDER BY {order} LIMIT 1", tuple(args))

    # -- retention (identity/12 §6.4): page bodies for days, person-bearing results for months
    def sweep(self, *, payload_days: int, result_days: int | None, now: datetime | None = None) -> dict[str, int]:
        """Old runs keep their row — id, dates, status, stage, website — so history stays honest
        about what was run. Everything else goes: what they found, their ledger, and the columns a
        person can hide in (a brief, a target list, an error that echoes a page). No VACUUM: it
        rewrites the whole file under an exclusive lock; ``secure_delete`` zeroes what is freed.

        Stored Product Models and playbooks hold what a run's model and playbook hold — quotes from
        pages somebody else wrote, the names of an uploaded list — and a run reuses them, so they are
        kept no longer than a run's result: older versions go, except the newest Product Model and the newest
        playbook the seller APPROVED for each of their sites, which are their own work (an erasure and a deleted
        document still reach those). A swept run's provenance rows go with its ledger, and every
        row older than ``payload_days`` loses the page words it holds; its booking link and pages go too.
        ``versions``, ``sources`` (rows deleted), ``sources_blanked`` and ``bookings`` (pages deleted) are in
        the counts only when something went, so a caller that adds the counts up sees the shape it always saw.

        ``result_days`` None keeps everything that is the owner's own — runs, versions, and every table their download
        carries — and takes the rest: what was cached from other people's pages, and what the engine notes for itself."""
        cutoff = "" if result_days is None else _cutoff(now, result_days)
        payloads = self._sweep_payloads(payload_days, now)
        with self._lock:
            self._db.execute("DELETE FROM assessments WHERE created_at<?", (_cutoff(now, payload_days),))
            marks = ",".join("?" * len(TERMINAL))
            old = [r["id"] for r in self._db.execute(
                f"SELECT id FROM runs WHERE created_at<? AND status IN ({marks})",
                (cutoff, *sorted(TERMINAL))).fetchall()]
            runs = events = sources = bookings = 0
            # the registered feature tables (``tables.py``), each by the rule its entry declares
            featured = {table.name: 0 for table in tables.registered()}
            for run_id in old:
                runs += self._db.execute(f"UPDATE runs SET {_SWEPT} WHERE id=? AND {_UNSWEPT}", (run_id,)).rowcount
                events += self._db.execute("DELETE FROM events WHERE run_id=?", (run_id,)).rowcount
                sources += self._db.execute("DELETE FROM sources WHERE run_id=?", (run_id,)).rowcount
                # a swept run's booking pages go with it: a page reads the run it was minted for (K1)
                bookings += self._db.execute("DELETE FROM bookings WHERE run_id=?", (run_id,)).rowcount
                self._db.execute("DELETE FROM booking_links WHERE run_id=?", (run_id,))
                for table in tables.registered():
                    if table.retention == "run":
                        featured[table.name] += self._db.execute(
                            f"DELETE FROM {table.name} WHERE {table.run_column}=?", (run_id,)).rowcount
            for table in tables.registered():
                days = {"result": result_days, "payload": payload_days, "days": table.keep_days}.get(table.retention)
                if days is not None and (cutoff or table.retention == "payload" or not table.exported):
                    featured[table.name] += self._db.execute(
                        f"DELETE FROM {table.name} WHERE {table.ts_column}<?", (_cutoff(now, days),)).rowcount
            # a provenance row's title and snippet are words from a page or a search result — the page cache's class —
            # so they go at ``payload_days``; its address, query, lane and outcome stay with the run
            blanked = self._db.execute("UPDATE sources SET title='', snippet='' WHERE ts<? AND (title<>'' OR snippet<>'')",
                                       (_cutoff(now, payload_days),)).rowcount
            versions = 0
            for table, newest in ((("seller_models", "created_at DESC, rowid DESC"), ("strategies", "version DESC"))
                                  if cutoff else ()):
                versions += self._db.execute(       # "newest" as ``_latest`` reads it, a site at a time
                    f"DELETE FROM {table} WHERE created_at<? AND id NOT IN (SELECT id FROM (SELECT id, ROW_NUMBER() OVER ("
                    "PARTITION BY CASE WHEN json_valid(json) THEN json_extract(json, '$.seller_site') END "
                    f"ORDER BY {newest}) AS n FROM {table} WHERE status='approved') WHERE n=1)", (cutoff,)).rowcount
        featured = {name: gone for name, gone in featured.items() if gone}
        if payloads or runs or events or versions or sources or blanked or bookings or featured:
            self._checkpoint()
        return {"payloads": payloads, "runs": runs, "events": events, **({"versions": versions} if versions else {}),
                **({"sources": sources} if sources else {}), **({"sources_blanked": blanked} if blanked else {}),
                **({"bookings": bookings} if bookings else {}), **featured}

    def _sweep_payloads(self, payload_days: int, now: datetime | None) -> int:
        """Two things share this table and only one of them is about people. A fetched PAGE is reused for 24 hours
        (``Settings.cache_ttl_hours``) and can name anybody, so it goes at ``payload_days``. A cached REGISTER answer is
        company data — names, towns, industry codes of limited companies — and a re-run inside a week is meant to cost no
        request (``registers._CACHE_DAYS``), so it keeps that week even when pages go sooner.

        A stretch at a time, with a pause in which others get the lock: a workspace first swept after months holds
        gigabytes, and a run in another process waits for it 5 seconds at most (``_SCHEMA``)."""
        old = (_cutoff(now, payload_days), _cutoff(now, max(payload_days, _REGISTER_CACHE_DAYS)), _PAGES_CHUNK)
        gone = 0
        while True:
            batch = self._run(
                "DELETE FROM payloads WHERE rowid IN (SELECT rowid FROM payloads WHERE "
                "(content_type<>'application/json' AND fetched_at<?) OR (content_type='application/json' AND fetched_at<?) "
                "LIMIT ?)", old)
            gone += batch
            if batch < _PAGES_CHUNK:
                return gone
            time.sleep(_PAUSE_S)

    # -- what the workspace owner may download (docs/adr/0011): everything that is theirs
    def export_counts(self) -> dict[str, int]:
        return {table: self._one(f"SELECT COUNT(*) AS n FROM {table}")["n"] for table in ("runs", "documents")}

    def export_parts(self) -> Iterator[tuple[str, Any]]:
        """The owner's download, a name and its value at a time; a list is an iterator that reads its rows as they are
        asked for, because the whole of a large workspace is more than a server has memory for. No payload cache (other
        people's pages, re-fetchable), no provenance record (the same words: search results' titles and snippets), no
        erasure hashes, no pepper."""
        yield "exported_at", now_iso()
        yield "runs", ({**run, "events": self.events_after(run["id"], 0)}
                       for r in self._all("SELECT id FROM runs ORDER BY created_at, rowid") if (run := self.get_run(r["id"])))
        yield "documents", (doc for d in self.list_documents() if (doc := self.get_document(d["id"], with_text=True)))
        for table, order in (("seller_models", "created_at, rowid"), ("strategies", "version")):
            yield table, self._export_versions(table, order)
        yield "outcomes", (dict(r) for r in self._all("SELECT run_id,lead_id,mark,ts FROM outcomes ORDER BY ts"))
        # the registered feature tables whose entry says the owner's download carries them (``tables.py``)
        for table in tables.registered():
            if table.exported:
                yield table.name, self._export_rows(table.name)

    def _export_versions(self, table: str, order: str) -> Iterator[dict[str, Any]]:
        for found in self._all(f"SELECT id FROM {table} ORDER BY {order}"):
            if row := self._one(f"SELECT * FROM {table} WHERE id=?", (found["id"],)):
                yield {**{k: row[k] for k in row.keys() if k not in ("json", "document_ids")},
                       "document_ids": _loads(row["document_ids"] or "[]"), "json": _loads(row["json"])}

    def _export_rows(self, table: str, page: int = 500) -> Iterator[dict[str, Any]]:
        last = -1
        while rows := self._all(f"SELECT rowid AS _at, * FROM {table} WHERE rowid>? ORDER BY rowid LIMIT ?", (last, page)):
            for row in rows:
                yield {k: row[k] for k in row.keys() if k != "_at"}
            last = rows[-1]["_at"]

    def export_all(self) -> dict[str, Any]:
        """:meth:`export_parts` as one value, for a workspace that is known to fit in memory."""
        return {name: list(value) if isinstance(value, Iterator) else value for name, value in self.export_parts()}
