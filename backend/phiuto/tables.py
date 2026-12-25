"""Tables a feature module owns — declared once, so the schema, the sweep, the export and the erasure cannot disagree.

The store's first tables are written out in ``store._SCHEMA``, and each has hand-written lines of its own in the
retention sweep, in the owner's export and in the erasure. Nothing made a NEW table join them: ``outcomes`` is in the
export and in no sweep, and no test noticed. A table added from here on is declared in this registry — what a row
holds, how long it is kept, whether the owner's download carries it, and what an erasure does to it — and ``Store``
reads the registry: it creates the table when a workspace opens, takes its rows in the retention sweep by the rule
declared here, puts them in ``export_all`` and calls its erasure hook. ``tests/test_feature_tables.py`` refuses an
entry that leaves any of the four undecided (docs/adr/0030).

Two rules hold for every entry:

* **A row is about a company, a run or the workspace's own work — never about a person.** Keys are a run id, a
  registrable domain, the organisation number of a limited company, or a word from a closed vocabulary; values are
  counts, dates, flags and identifiers. A sole trader's organisation number is the owner's personal identity number,
  so a writer passes it through ``redact.without_personnummer`` first. An entry whose rows can nevertheless carry
  words somebody typed or a page printed (a stored plan, a seller's note) must give an ``erase`` hook; every other
  entry says in ``erase_note`` why an erasure has nobody to find there.
* **One workspace.** A row never leaves the file it was written to. Nothing declared here is pooled across workspaces.

The SQL that reads and writes a table lives in the module named as its ``owner``, through ``Store.rows``,
``Store.row``, ``Store.write`` and ``Store.tx`` — the store's lock-holding helpers under names a feature module may
call. A statement is executed AND fetched inside them; no cursor leaves the lock (see ``store.py``, "Threads").

This module imports nothing from the package: the store imports it, and every feature module may import the store.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping

# How long a row is kept. ``run``: it belongs to one run (``run_column``) and goes when that run is swept.
# ``result``: it carries a timestamp (``ts_column``) and goes once that is older than the workspace's result
# retention. ``payload``: the same against the page cache's retention — the class for anything a page said.
# ``days``: against the entry's own ``keep_days``, for a record that must outlive the run it came from.
# ``standing``: the seller's own standing work (a rule they approved, a scout they scheduled) or a bare counter;
# kept until they delete it or the workspace goes.
RETENTIONS = frozenset({"run", "result", "payload", "days", "standing"})

# A JSON value in, the same value out with the erased person's name taken out of every string under it. Its ``named``
# does the same only for strings that name the person on word edges (``store._scrubber``).
Scrub = Callable[[Any], Any]
# (the connection, inside the store's transaction; the scrubber; the erased person's company domains) -> rows changed
EraseHook = Callable[[sqlite3.Connection, Scrub, frozenset[str]], int]

_NAME = re.compile(r"[a-z][a-z0-9_]*\Z")


@dataclass(frozen=True)
class FeatureTable:
    name: str                   # the table, as the DDL creates it
    ddl: str                    # CREATE TABLE IF NOT EXISTS … ; and its indexes, each IF NOT EXISTS
    owner: str                  # the module that reads and writes it, e.g. "memory"
    holds: str                  # one sentence: what a row is
    retention: str              # one of RETENTIONS
    exported: bool              # whether the workspace owner's download carries the rows (``Store.export_all``)
    ts_column: str = "ts"       # the ISO timestamp the ``result`` / ``payload`` / ``days`` rules compare
    run_column: str = "run_id"  # the run a ``run`` row belongs to
    keep_days: int = 0          # ``days`` only
    erase: EraseHook | None = None      # what an erasure does to the rows…
    erase_note: str = ""                # …or why there is nobody in them to find; exactly one of the two is given
    # columns a database written before they existed lacks: added in place on open, like ``store._MIGRATIONS``
    added_columns: Mapping[str, str] = field(default_factory=dict)

    def problems(self) -> list[str]:
        """What is undecided or inconsistent about this entry; empty when it may be registered."""
        said: list[str] = []
        if not _NAME.match(self.name):
            said.append(f"{self.name!r} is not a plain lower-case table name")
        if f"CREATE TABLE IF NOT EXISTS {self.name} " not in " ".join(self.ddl.split()) + " ":
            said.append(f"{self.name}: the DDL does not create it with CREATE TABLE IF NOT EXISTS")
        if not self.owner.strip() or not self.holds.strip():
            said.append(f"{self.name}: the owner module and what a row holds must both be said")
        if self.retention not in RETENTIONS:
            said.append(f"{self.name}: retention {self.retention!r} is not one of {sorted(RETENTIONS)}")
        if not _NAME.match(self.ts_column) or not _NAME.match(self.run_column):
            said.append(f"{self.name}: ts_column and run_column are plain column names")
        if (self.retention == "days") != (self.keep_days > 0):
            said.append(f"{self.name}: keep_days goes with the 'days' retention and with no other")
        if (self.erase is None) == (not self.erase_note.strip()):
            said.append(f"{self.name}: give an erase hook or an erase_note, and not both")
        return said


KNOWN_DAYS = 730        # marks and company memory outlive the result of the run they came from (docs/adr/0024)


def _erase_marks(db: sqlite3.Connection, scrub: Scrub, domains: frozenset[str]) -> int:
    from . import marks         # at call time: the store imports this module, and ``marks`` imports the store
    return marks.erase(db, scrub, domains)


def _erase_memory(db: sqlite3.Connection, scrub: Scrub, domains: frozenset[str]) -> int:
    from . import memory        # at call time, as above
    return memory.erase(db, scrub, domains)


def _erase_place_links(db: sqlite3.Connection, scrub: Scrub, domains: frozenset[str]) -> int:
    from . import places_google         # at call time, as above
    return places_google.erase(db, scrub, domains)


def _erase_candidates(db: sqlite3.Connection, scrub: Scrub, domains: frozenset[str]) -> int:
    from . import continuation  # at call time, as above
    return continuation.erase(db, scrub, domains)


def _erase_watches(db: sqlite3.Connection, scrub: Scrub, domains: frozenset[str]) -> int:
    from . import watch         # at call time, as above
    return watch.erase(db, scrub, domains)


def _erase_rules(db: sqlite3.Connection, scrub: Scrub, domains: frozenset[str]) -> int:
    from . import rules         # at call time, as above
    return rules.erase(db, scrub, domains)


def _forget_hosts(db: sqlite3.Connection, scrub: Scrub, domains: frozenset[str]) -> int:
    """Everything the fetcher remembers about hosts goes on any erasure: a robots.txt path can spell a name in ways no
    text match is sure to find, and all of it can be read again."""
    return db.execute("DELETE FROM host_memory").rowcount


HISTORY_DAYS = 400      # what runs cost and yielded: a year, so last year's season is still there (docs/adr/0029)


def _erase_yields(db: sqlite3.Connection, scrub: Scrub, domains: frozenset[str]) -> int:
    from . import history       # at call time, as above
    return history.erase_yields(db, scrub, domains)


def _erase_sites(db: sqlite3.Connection, scrub: Scrub, domains: frozenset[str]) -> int:
    from . import history       # at call time, as above
    return history.erase_sites(db, scrub, domains)


# One block per feature, under a comment that names the feature and its module; a blank line between blocks.
FEATURE_TABLES: tuple[FeatureTable, ...] = (
    # -- what the seller marked on a lead, and the companies a workspace already knows (marks.py, memory.py) --
    FeatureTable(
        name="mark_events", owner="marks",
        ddl="CREATE TABLE IF NOT EXISTS mark_events (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, "
            "run_id TEXT NOT NULL, lead_id TEXT NOT NULL, company_key TEXT NOT NULL DEFAULT '', mark TEXT NOT NULL, "
            "reason TEXT NOT NULL DEFAULT '', actor TEXT NOT NULL DEFAULT '', facts_json TEXT NOT NULL DEFAULT '{}', "
            "manifest TEXT NOT NULL DEFAULT ''); "
            "CREATE INDEX IF NOT EXISTS mark_events_lead ON mark_events(run_id, lead_id, id)",
        holds="One thing the seller said about a lead (a mark, or taking it back), with the company facts it was about.",
        retention="days", keep_days=KNOWN_DAYS, exported=True, erase=_erase_marks),
    FeatureTable(
        name="company_memory", owner="memory",
        ddl="CREATE TABLE IF NOT EXISTS company_memory (company_key TEXT PRIMARY KEY, state TEXT NOT NULL, "
            "until TEXT NOT NULL DEFAULT '', name TEXT NOT NULL DEFAULT '', first_run_id TEXT NOT NULL DEFAULT '', "
            "last_run_id TEXT NOT NULL DEFAULT '', last_seen TEXT NOT NULL, source_mark_id INTEGER NOT NULL DEFAULT 0)",
        holds="One company this workspace was already given, or has said something about.",
        retention="days", keep_days=KNOWN_DAYS, ts_column="last_seen", exported=True, erase=_erase_memory),

    # -- a lead's Google Maps place ID, and the count of requests made (places_google.py) --
    FeatureTable(
        name="place_links", owner="places_google", retention="days", keep_days=365, ts_column="linked_at",
        holds="Google's place ID for one company a person checked: the site's name, the ID, two dates and the run",
        # not in the download: the ID is Google's, and nothing of Google's leaves in an export
        exported=False, erase=_erase_place_links,      # a sole trader's site is their name
        ddl="CREATE TABLE IF NOT EXISTS place_links (company TEXT PRIMARY KEY, place_id TEXT NOT NULL, "
            "run_id TEXT NOT NULL, linked_at TEXT NOT NULL, checked_at TEXT NOT NULL DEFAULT '')"),
    FeatureTable(
        name="place_usage", owner="places_google", retention="standing",
        holds="how many requests of one kind were made in one month, or for one run; about no company",
        exported=True, erase_note="a month, a counter's name and a number",
        ddl="CREATE TABLE IF NOT EXISTS place_usage (month TEXT NOT NULL, counter TEXT NOT NULL, "
            "count INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (month, counter))"),

    # -- what the fetcher remembers about a host between runs (politeness.py) --
    FeatureTable(
        name="host_memory",
        ddl="""CREATE TABLE IF NOT EXISTS host_memory (
                 key TEXT NOT NULL, kind TEXT NOT NULL, domain TEXT NOT NULL, ts TEXT NOT NULL, body TEXT NOT NULL,
                 PRIMARY KEY (key, kind))""",
        owner="politeness",
        holds="a host's robots.txt directive lines, or the fact that its name did not resolve, for at most a day",
        retention="days", keep_days=1, exported=False,
        erase=_forget_hosts,
    ),

    # -- what discovery resolved or mined before (discover.py) --

    # -- standing scouts and their runs (watch.py) --
    FeatureTable(
        name="watches", owner="watch", retention="standing", exported=True, erase=_erase_watches,
        holds="One search the seller approved to run again: the site, the options typed for it, how often, under what "
              "ceilings, and which approved versions it was approved with.",
        ddl="CREATE TABLE IF NOT EXISTS watches (id TEXT PRIMARY KEY, created_at TEXT NOT NULL, state TEXT NOT NULL, "
            "reason TEXT NOT NULL DEFAULT '', website TEXT NOT NULL, options_json TEXT NOT NULL, "
            "documents_json TEXT NOT NULL DEFAULT '[]', source_run_id TEXT NOT NULL, model_id TEXT NOT NULL, "
            "strategy_id TEXT NOT NULL DEFAULT '', cadence_days INTEGER NOT NULL, budget_eur REAL NOT NULL, "
            "max_minutes REAL NOT NULL, month_cap_eur REAL NOT NULL, next_due_at TEXT NOT NULL, "
            "running_run_id TEXT NOT NULL DEFAULT '', lease_until TEXT NOT NULL DEFAULT '', "
            "failures INTEGER NOT NULL DEFAULT 0, last_run_id TEXT NOT NULL DEFAULT '', last_new_count INTEGER)"),
    FeatureTable(
        name="watch_runs", owner="watch", retention="days", keep_days=400, ts_column="scheduled_at", exported=True,
        holds="One scheduled slot of a standing scout: the run it started, the euros reserved and spent, how it ended.",
        erase_note="ids, dates, euro amounts, counts and words from a closed vocabulary",
        ddl="CREATE TABLE IF NOT EXISTS watch_runs (watch_id TEXT NOT NULL, scheduled_at TEXT NOT NULL, "
            "run_id TEXT NOT NULL, month TEXT NOT NULL, reserved_eur REAL NOT NULL, cost_eur REAL NOT NULL DEFAULT 0, "
            "settled INTEGER NOT NULL DEFAULT 0, new_count INTEGER, outcome TEXT NOT NULL DEFAULT '', "
            "PRIMARY KEY (watch_id, scheduled_at)); "
            "CREATE INDEX IF NOT EXISTS watch_runs_run ON watch_runs(run_id)"),

    # -- what runs cost and what each source yielded (history.py) --
    FeatureTable(
        name="seam_costs", owner="history", retention="days", keep_days=HISTORY_DAYS, exported=True,
        holds="What one seam of one finished run cost: its calls, its euros and the count that drives them.",
        erase_note="a run id, a seam's name, counts and euros; no words from a page or a person",
        ddl="CREATE TABLE IF NOT EXISTS seam_costs (run_id TEXT NOT NULL, ts TEXT NOT NULL, seam TEXT NOT NULL, "
            "calls INTEGER NOT NULL, cost_eur REAL NOT NULL, unit TEXT NOT NULL DEFAULT '', "
            "units INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (run_id, seam))"),
    FeatureTable(
        name="run_records", owner="history", retention="days", keep_days=HISTORY_DAYS, exported=True,
        holds="One finished run: the version of the engine that made it and what its approved plan had counted on.",
        erase_note="a run id, hashes of the engine's version, flags and planned counts",
        ddl="CREATE TABLE IF NOT EXISTS run_records (run_id TEXT PRIMARY KEY, ts TEXT NOT NULL, "
            "offline INTEGER NOT NULL DEFAULT 0, comparable INTEGER NOT NULL DEFAULT 0, "
            "planned_json TEXT NOT NULL DEFAULT '{}', manifest TEXT NOT NULL DEFAULT '', "
            "manifest_json TEXT NOT NULL DEFAULT '{}')"),
    FeatureTable(
        name="yield_obs", owner="history", retention="days", keep_days=HISTORY_DAYS, exported=True,
        holds="What one source gave one run: an origin, a list host, a register or a query (by hash), as counts.",
        # a list page's address is a page's words: the one column here a name could be in
        erase=_erase_yields,
        ddl="CREATE TABLE IF NOT EXISTS yield_obs (run_id TEXT NOT NULL, ts TEXT NOT NULL, "
            "offline INTEGER NOT NULL DEFAULT 0, kind TEXT NOT NULL, key TEXT NOT NULL, "
            "country TEXT NOT NULL DEFAULT '', asked INTEGER NOT NULL DEFAULT 0, "
            "candidates INTEGER NOT NULL DEFAULT 0, fit INTEGER NOT NULL DEFAULT 0, miss INTEGER NOT NULL DEFAULT 0, "
            "delivered INTEGER NOT NULL DEFAULT 0, leads_json TEXT NOT NULL DEFAULT '[]', "
            "page TEXT NOT NULL DEFAULT '', PRIMARY KEY (run_id, kind, key))"),
    FeatureTable(
        name="resolved_sites", owner="history", retention="days", keep_days=HISTORY_DAYS, exported=True,
        holds="The website found for one registered limited company, or that a lookup found none.",
        erase=_erase_sites,
        ddl="CREATE TABLE IF NOT EXISTS resolved_sites (orgnr TEXT NOT NULL, country TEXT NOT NULL DEFAULT '', "
            "offline INTEGER NOT NULL DEFAULT 0, website TEXT NOT NULL DEFAULT '', how TEXT NOT NULL DEFAULT '', "
            "run_id TEXT NOT NULL DEFAULT '', ts TEXT NOT NULL, PRIMARY KEY (orgnr, country, offline))"),

    # -- rules the seller approved (rules.py) --
    FeatureTable(
        name="rules", owner="rules",
        ddl="CREATE TABLE IF NOT EXISTS rules (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, "
            "ident TEXT NOT NULL, value_json TEXT NOT NULL, state TEXT NOT NULL, "
            "source_mark_ids TEXT NOT NULL DEFAULT '[]', created_at TEXT NOT NULL, "
            "decided_at TEXT NOT NULL DEFAULT '', preview_json TEXT NOT NULL DEFAULT '{}'); "
            "CREATE UNIQUE INDEX IF NOT EXISTS rules_ident ON rules(kind, ident)",
        holds="One rule the seller was offered, switched on or set aside, with the marks it was read from.",
        retention="standing", exported=True, erase=_erase_rules),

    # -- the companies a run found, so that a stopped run can be continued (continuation.py) --
    FeatureTable(
        name="run_candidates", owner="continuation", retention="run", exported=True, erase=_erase_candidates,
        holds="One company a run's discovery returned: its record, and whether the run judged it or left it unread.",
        ddl="CREATE TABLE IF NOT EXISTS run_candidates (run_id TEXT NOT NULL, domain TEXT NOT NULL, "
            "company_json TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'found', ts TEXT NOT NULL, "
            "PRIMARY KEY (run_id, domain))"),

    # -- what a workspace's runs reserved and spent, for the day and month ceilings (control.py) --
    FeatureTable(
        name="workspace_spend", owner="control", retention="days", keep_days=62, exported=True,
        holds="One run's cost in euros on the day it started: its whole budget until it ends, then what it spent.",
        erase_note="a run id, a date and an amount",
        ddl="CREATE TABLE IF NOT EXISTS workspace_spend (run_id TEXT PRIMARY KEY, day TEXT NOT NULL, "
            "cost_eur REAL NOT NULL, ts TEXT NOT NULL, settled INTEGER NOT NULL DEFAULT 0); "
            "CREATE INDEX IF NOT EXISTS workspace_spend_by_day ON workspace_spend(day)"),
)


def registered() -> tuple[FeatureTable, ...]:
    """The registry as it stands now (read at call time, so a test can register a table of its own)."""
    return FEATURE_TABLES


def check(tables: tuple[FeatureTable, ...] | None = None) -> list[str]:
    """Every problem in the registry, a name declared twice included; empty when it is sound."""
    tables = registered() if tables is None else tables
    said = [problem for table in tables for problem in table.problems()]
    names = [table.name for table in tables]
    said += [f"{name} is declared twice" for name in sorted({n for n in names if names.count(n) > 1})]
    return said


def schema(tables: tuple[FeatureTable, ...] | None = None) -> str:
    """The DDL of every registered table as one script; "" when none is registered."""
    tables = registered() if tables is None else tables
    return "".join(table.ddl.strip().rstrip(";") + ";\n" for table in tables)
