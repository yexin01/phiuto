"""Read a workspace database without being able to change it (docs/adr/0028).

The evaluation commands look at a client's results, so they open the file with SQLite's ``mode=ro``: opening it through
``Store`` would create missing tables, migrate columns and write an erasure pepper. What is read here: finished runs,
the seller's marks, the version each run was recorded with and the Jev decisions of the event ledger;
:class:`ReadOnlyStore` gives the commands that use the store's own readers the same guarantee."""

from __future__ import annotations

import heapq
import json
import sqlite3
import threading
from collections.abc import Collection, Iterator, Sequence
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from ..store import _RUN_JSON, TERMINAL, Store
from . import scorecard
from .liverun import UnknownRuns


def open_readonly(path: Path) -> sqlite3.Connection:
    """A connection that cannot write; ``ValueError`` when the file is not a workspace database."""
    conn = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        known = _has_table(conn, "runs")
    except sqlite3.Error as exc:
        conn.close()
        raise ValueError(f"{path} could not be read as a database ({type(exc).__name__})") from None
    if not known:
        conn.close()
        raise ValueError(f"{path} is not a Phiuto workspace database: it has no table of runs")
    return conn


class ReadOnlyStore(Store):
    """The store's own readers (the same queries, so the same output) over :func:`open_readonly`. ``Store.__init__`` is
    deliberately not run. A file an older version wrote is named and left as it is: upgrading it is a write."""

    def __init__(self, path: Path) -> None:
        self._db = open_readonly(path)
        self._path, self._lock, self._closed = path, threading.RLock(), False
        columns = {row["name"] for row in self._db.execute("PRAGMA table_info(runs)")}
        if not {*_RUN_JSON, "extras_json"} <= columns or not _has_table(self._db, "outcomes"):
            self._db.close()
            raise ValueError(f"{path} was written by an older version of Phiuto: start the server on it once, "
                             "which upgrades it")

    def calibration_pairs(self, dial: str, limit: int = 100_000) -> list[tuple[float, bool]]:
        """``(score, label)`` of every marked lead whose ``dial`` a mark tests, with the labels every other reader of
        marks gives (``scorecard.lead_marks``). Not from ``outcomes``: it holds the newest mark only, and "contacted"
        after a meeting takes nothing back. No name, no id leaves."""
        if dial not in ("company_fit", "person_identification"):
            raise ValueError(f"no score to calibrate for {dial!r}")
        said = scorecard.lead_marks(marks(self._db))
        out: list[tuple[float, bool]] = []
        for run in runs_by_id(self._db, {run_id for run_id, _lead in said}):
            leads = (run["result"] or {}).get("leads")
            for lead in leads if isinstance(leads, list) else []:
                held = said.get((run["id"], lead.get("id"))) if isinstance(lead, dict) else None
                verdict = None if held is None else held.company_fit if dial == "company_fit" else held.person
                confidence = lead.get("confidence") if verdict is not None else None
                score = confidence.get(dial) if isinstance(confidence, dict) else None
                if isinstance(score, (int, float)) and not isinstance(score, bool):
                    out.append((float(score), verdict))
        return out[:max(1, limit)]


def _has_table(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def _object(raw: Any) -> dict[str, Any] | None:
    """A stored JSON column as an object; None for NULL (swept, or never written) and for anything that is not one."""
    if not raw:
        return None
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def finished_runs(conn: sqlite3.Connection, run_ids: Sequence[str] | None = None) -> Iterator[dict[str, Any]]:
    """``{id, status, seller, result, goal}`` of the finished runs, oldest first, one parsed at a time. A run id the database
    does not hold, or holds unfinished, is named and refused before anything is read."""
    held = {row["id"]: row["status"] for row in conn.execute("SELECT id, status FROM runs ORDER BY created_at, rowid")}
    if run_ids:
        if bad := [i for i in dict.fromkeys(run_ids) if held.get(i) not in TERMINAL]:
            raise UnknownRuns(f"--run-id names runs that are not in this database or not finished: {', '.join(bad)}")
    wanted = set(run_ids or ())
    ids = [i for i, status in held.items() if status in TERMINAL and (not wanted or i in wanted)]
    return _runs(conn, ids)


def recorded_manifest(conn: sqlite3.Connection, run_ids: Sequence[str] | None = None) -> dict[str, Any] | None:
    """The version manifest the finished runs being carded were recorded with (``run_records``, docs/adr/0029) — when
    every one of them that has a result has a record and all say the same; else None, and the caller says which code
    built the card instead."""
    if not _has_table(conn, "run_records"):
        return None
    wanted = set(run_ids or ())
    found: list[dict[str, Any] | None] = []
    for row in conn.execute("SELECT r.id, r.status, v.manifest_json FROM runs r LEFT JOIN run_records v "
                            "ON v.run_id=r.id WHERE r.result_json IS NOT NULL"):
        if row["status"] in TERMINAL and (not wanted or row["id"] in wanted):
            found.append(_object(row["manifest_json"]))
    if not found or not found[0] or not isinstance(found[0].get("prompts"), dict):
        return None
    return found[0] if all(manifest == found[0] for manifest in found) else None


def runs_by_id(conn: sqlite3.Connection, run_ids: Collection[str]) -> Iterator[dict[str, Any]]:
    """The named runs whatever their state; an id that is not there is simply absent (a mark can outlive its run)."""
    return _runs(conn, sorted(run_ids))


def _seller(website: Any) -> str:
    """The host of the site a run was made for: what a mark says about a company holds for that seller only."""
    text = str(website or "").strip()
    try:
        host = urlsplit(text if "://" in text else f"//{text}").hostname or ""
    except ValueError:
        return ""
    return host.removeprefix("www.")


def _runs(conn: sqlite3.Connection, ids: Sequence[str]) -> Iterator[dict[str, Any]]:
    for run_id in ids:
        row = conn.execute("SELECT id, status, website, goal_json, result_json FROM runs WHERE id=?", (run_id,)).fetchone()
        if row is not None:
            yield {"id": row["id"], "status": row["status"], "seller": _seller(row["website"]),
                   "goal": _object(row["goal_json"]), "result": _object(row["result_json"])}


def marks(conn: sqlite3.Connection) -> list[tuple[str, str, str]]:
    """``(run_id, lead_id, mark)`` in the order the marks were made. ``mark_events``, the append-only history, is read
    where the database has it, by id as the app reads it (the clock may have been set back between two presses);
    ``outcomes`` (one mark per lead, the latest) supplies every lead the history does not hold, or holds only an older
    mark of."""
    history: list[tuple[str, str, str, str]] = []       # (ts, run_id, lead_id, mark)
    latest: dict[tuple[str, str], tuple[str, str]] = {}  # lead -> (ts, mark) of its newest event
    if _has_table(conn, "mark_events"):
        for row in conn.execute("SELECT ts, run_id, lead_id, mark FROM mark_events ORDER BY id"):
            history.append((str(row["ts"]), row["run_id"], row["lead_id"], str(row["mark"] or "")))
            latest[(row["run_id"], row["lead_id"])] = (history[-1][0], history[-1][3])
    older: list[tuple[str, str, str, str]] = []
    if _has_table(conn, "outcomes"):
        for row in conn.execute("SELECT ts, run_id, lead_id, mark FROM outcomes ORDER BY ts"):
            ts, mark, held = str(row["ts"]), str(row["mark"] or ""), latest.get((row["run_id"], row["lead_id"]))
            if held is None or (mark != held[1] and ts >= held[0]):
                older.append((ts, row["run_id"], row["lead_id"], mark))
    # merged by time, each list keeping its own order: the history's is never re-sorted
    return [(run_id, lead_id, mark) for _ts, run_id, lead_id, mark in heapq.merge(history, older, key=lambda r: r[0])]


def jev_decisions(conn: sqlite3.Connection) -> Iterator[dict[str, Any]]:
    """The data of every ``system_one.decision`` event still in the ledger (the retention sweep takes them with their
    run)."""
    if not _has_table(conn, "events"):
        return
    for row in conn.execute("SELECT data_json FROM events WHERE kind='system_one.decision'"):
        if data := _object(row["data_json"]):
            yield data
