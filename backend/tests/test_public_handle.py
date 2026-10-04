"""Public mode — the share handle (ledger Ruling 16 REVISED; docs/security/HANDOFF-v1-public-mode.md §3.2) and the
record every deletion leaves (Ruling 39).

A scout is opened by a 128-bit share token and deleted only with a second, separate token. The control plane keeps
the plain SHA-256 of each — not the secret-keyed hash sessions use, so rotating PHIUTO_SECRET never kills a live link
— and the engine's 12-hex run id stays internal. Every way a handle can fail (malformed, unknown, a prefix, the wrong
delete token, deleted) answers alike, so a route can answer one 404. Offline fixtures, no network, no key."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import shutil
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from typing import Any

import pytest

import phiuto.tenancy as tenancy
from phiuto.control import ControlPlane
from phiuto.tenancy import PublicScout
from tests.conftest import SITE, service_secret
from tests.test_public_mode import small  # noqa: F401  (a fixture)
from tests.test_public_mode import VISITOR, Clock, held, public_runs, until, ws_dirs

UTC = timezone.utc
HEX32 = re.compile(r"[a-f0-9]{32}")
EVER = "9999-12-31T00:00:00+00:00"       # a cutoff every row is older than: the whole public_runs table


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


# ── the tokens ───────────────────────────────────────────────────────────────


def test_a_scout_is_opened_by_one_128_bit_token_and_deleted_by_another(settings):
    async def body() -> None:
        control, runs = public_runs(settings, engine_factory=held())
        first = runs.start_public(SITE, client_ip=VISITOR)
        second = runs.start_public(SITE, client_ip="198.51.100.7")          # another visitor: one live scout each
        for scout in (first, second):
            assert isinstance(scout, PublicScout)
            assert HEX32.fullmatch(scout.token) and HEX32.fullmatch(scout.delete_token), scout
            assert re.fullmatch(r"[a-f0-9]{12}", scout.run_id), "the engine's own id stays what it was"
        assert len({first.token, first.delete_token, second.token, second.delete_token}) == 4
        assert first.token not in repr(first) and first.delete_token not in repr(first), \
            "a log line that prints the result cannot leak a working link"
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_only_the_hashes_of_a_scouts_tokens_are_kept_anywhere(small, caplog):
    """A copy of either database — a backup, a 30-day volume snapshot — opens no scout: the control plane holds the
    SHA-256 of each token, the workspace holds neither, and no log line, event or run extra carries one."""
    async def body() -> PublicScout:
        control, runs = public_runs(small)
        scout = runs.start_public(SITE, client_ip=VISITOR)
        await runs.wait(scout.run_id)
        found = runs.public_lookup(scout.token)
        assert found is not None
        ws_id, run_id = found
        with runs.workspaces.reading(ws_id) as store:
            run = store.get_run(run_id)
            events = store.events_after(run_id, 0)
        assert run["status"] == "done" and run["extras"] == {"strategy": "auto"}, run["error"]
        assert scout.token not in json.dumps(events) and scout.delete_token not in json.dumps(events)
        await runs.shutdown()
        control.close()
        return scout

    with caplog.at_level(logging.DEBUG):
        scout = asyncio.run(body())
    files = [p for p in small.data_dir.rglob("*") if p.is_file()]
    assert {"control.sqlite3", "phiuto.sqlite3"} <= {p.name for p in files}
    for raw in (scout.token, scout.delete_token):
        assert all(raw.encode() not in p.read_bytes() for p in files), raw
        assert raw not in caplog.text
    control_bytes = b"".join(p.read_bytes() for p in files if p.name.startswith("control.sqlite3"))
    assert sha256(scout.token).encode() in control_bytes and sha256(scout.delete_token).encode() in control_bytes, \
        "what IS kept: so the search above reads the right bytes"


def test_a_token_that_is_not_32_lowercase_hex_never_reaches_sql(tmp_path):
    plane = ControlPlane(tmp_path / "control.sqlite3", service_secret(), require_secret=True)
    token, delete_token = plane.add_public_run("a1" * 6, "b2" * 6)
    statements: list[str] = []
    plane._db.set_trace_callback(statements.append)
    for bad in ("", token[:12], token.upper(), token + "\n", token + "0", " " + token, "g" * 32, "0" * 31, None, 7):
        assert plane.public_run(bad) is None, bad                               # type: ignore[arg-type]
        assert plane.public_delete_allowed(bad, delete_token) is False          # type: ignore[arg-type]
        assert plane.public_delete_allowed(token, bad) is False                 # type: ignore[arg-type]
        assert plane.delete_public_run_row(bad) is False                        # type: ignore[arg-type]
    assert statements == [], statements
    plane._db.set_trace_callback(None)
    assert plane.public_run(token) == ("a1" * 6, "b2" * 6) and plane.public_delete_allowed(token, delete_token)
    plane.close()


def test_every_way_a_handle_can_fail_answers_alike(settings):
    """One falsy answer for every miss, so B2 can answer one byte-identical 404: a prefix of the token (what the
    48-bit run id was), the run id itself, an unknown token of the right shape, the delete token used as the
    share token, the share token used as the delete token, and another scout's delete token."""
    async def body() -> None:
        control, runs = public_runs(settings, engine_factory=held())
        scout = runs.start_public(SITE, client_ip=VISITOR)
        neighbour = runs.start_public(SITE, client_ip="198.51.100.7")
        ws_id, run_id = runs.public_lookup(scout.token) or ("", "")
        assert run_id == scout.run_id and control.public_run(scout.token) == (run_id, ws_id)
        unknown = uuid.uuid4().hex
        for token in (scout.token[:12], scout.run_id, unknown, scout.delete_token, "not a token", scout.token.upper()):
            assert control.public_run(token) is None and runs.public_lookup(token) is None, token
        for token, delete_token in ((scout.token, uuid.uuid4().hex), (scout.token, scout.token),
                                    (scout.token, neighbour.delete_token), (unknown, scout.delete_token),
                                    (scout.delete_token, scout.token), (scout.token[:12], scout.delete_token),
                                    (scout.token, scout.delete_token.upper())):
            assert control.public_delete_allowed(token, delete_token) is False
            assert await runs.delete_public_run(token, delete_token) is False
        assert runs.public_lookup(scout.token) == (ws_id, run_id) and runs.active() == 2, "nothing was deleted"
        assert sorted(ws_dirs(settings)) == sorted([ws_id, (runs.public_lookup(neighbour.token) or ("",))[0]])
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_a_scout_can_be_read_the_moment_its_start_returns(settings):
    """A client fetches the run right after POST: the workspace, the run row, the handle and the reservation all
    exist before ``start_public`` returns — a 404 then would read as "gone"."""
    async def body() -> None:
        control, runs = public_runs(settings, engine_factory=held())
        scout = runs.start_public(SITE, client_ip=VISITOR)
        # no await since the start: nothing else has had a turn
        found = runs.public_lookup(scout.token)
        assert found is not None and found[1] == scout.run_id
        with runs.workspaces.reading(found[0]) as store:
            assert store.get_run(scout.run_id)["status"] == "queued"
        assert [row["run_id"] for row in control.spend_rows_today()] == [scout.run_id]
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_a_rotated_secret_keeps_every_share_link_working(tmp_path):
    """Plain SHA-256, not the secret-keyed hash of sessions: the token is 128 random bits, so there is nothing to
    brute-force, and a rotation of PHIUTO_SECRET — which signs everyone out on purpose — must not also kill every
    link a visitor was given."""
    plane = ControlPlane(tmp_path / "control.sqlite3", service_secret(), require_secret=True)
    token, delete_token = plane.add_public_run("a1" * 6, "b2" * 6)
    plane.close()
    rotated = ControlPlane(tmp_path / "control.sqlite3", "dummy-rotated-" + "y" * 40, require_secret=True)
    assert rotated.public_run(token) == ("a1" * 6, "b2" * 6) and rotated.public_delete_allowed(token, delete_token)
    rotated.close()


# ── deleting, and the record it leaves ───────────────────────────────────────


def test_the_owner_deletes_a_scout_whole_and_the_deletion_is_recorded_by_ids_only(settings):
    async def body() -> None:
        clock = Clock(datetime(2026, 9, 29, 10, 0, tzinfo=UTC))
        control, runs = public_runs(settings, clock=clock, engine_factory=held(meter_eur=0.2))
        scout = runs.start_public(SITE, client_ip=VISITOR)
        ws_id, run_id = runs.public_lookup(scout.token) or ("", "")
        assert await runs.delete_public_run(scout.token, scout.delete_token) is True
        assert ws_dirs(settings) == [] and runs.public_lookup(scout.token) is None and runs.active() == 0
        assert control.public_runs_older_than(EVER) == []
        with pytest.raises(ValueError):
            runs.workspaces.store_for(ws_id)                   # retired: a request in flight cannot recreate it
        assert await runs.delete_public_run(scout.token, scout.delete_token) is False, "a second delete finds nothing"
        assert control.spend_today() == pytest.approx(0.3), "a scout deleted mid-run still paid for what it read"
        assert control.public_deletions_since("2026-09-29") == [
            {"workspace_id": ws_id, "run_id": run_id, "ts": "2026-09-29T10:00:00+00:00", "reason": "owner"}]
        recorded = control.recent_audit(ws_id)
        assert [(row["actor"], row["action"], row["detail"]) for row in recorded] == [
            ("visitor", "public_run.deleted", {"run_id": run_id, "reason": "owner"})]
        assert scout.token not in json.dumps(recorded) and scout.delete_token not in json.dumps(recorded)
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_a_delete_whose_request_went_away_mid_removal_still_finishes_and_is_recorded(settings, monkeypatch):
    """Peer finding 10: the visitor's request can be cancelled (a closed tab, a proxy's timeout) while the directory
    is being removed in its worker thread. The thread removes it regardless; the handle and the audit row were then
    never written — a link that still resolved to a scout that was gone, and no record a restore could be checked
    against. The whole deletion is shielded from its request: it finishes, and is recorded once."""
    async def body() -> None:
        clock = Clock(datetime(2026, 9, 29, 10, 0, tzinfo=UTC))
        control, runs = public_runs(settings, clock=clock, engine_factory=held())
        scout = runs.start_public(SITE, client_ip=VISITOR)
        ws_id, run_id = runs.public_lookup(scout.token) or ("", "")
        reached, gate, real = threading.Event(), threading.Event(), shutil.rmtree

        def slow_rmtree(path: Any, *args: Any, **kwargs: Any) -> None:
            reached.set()
            gate.wait(5)
            real(path, *args, **kwargs)

        monkeypatch.setattr(tenancy.shutil, "rmtree", slow_rmtree)
        request = asyncio.create_task(runs.delete_public_run(scout.token, scout.delete_token))
        await until(reached.is_set, "the removal reaching its worker thread")
        request.cancel()
        with pytest.raises(asyncio.CancelledError):
            await request
        gate.set()
        await until(lambda: runs.public_lookup(scout.token) is None, "the link going with its scout", 5.0)
        await until(lambda: bool(control.public_deletions_since("2026-09-29")), "the deletion's record", 5.0)
        assert ws_dirs(settings) == [] and not runs._stopping
        assert control.public_deletions_since("2026-09-29") == [
            {"workspace_id": ws_id, "run_id": run_id, "ts": "2026-09-29T10:00:00+00:00", "reason": "owner"}]
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_the_retention_sweep_deletes_by_run_id_and_records_it(settings):
    async def body() -> None:
        clock = Clock(datetime(2026, 8, 1, 12, 0, tzinfo=UTC))
        control, runs = public_runs(settings, clock=clock, engine_factory=held(meter_eur=0.1))
        old = runs.start_public(SITE, client_ip=VISITOR)
        ws_id, run_id = runs.public_lookup(old.token) or ("", "")
        assert runs.cancel(ws_id, run_id)
        await runs.wait(run_id)
        await asyncio.sleep(0)
        clock.advance(days=31)
        young = runs.start_public(SITE, client_ip=VISITOR)
        assert await runs.sweep_public() == 1
        assert runs.public_lookup(old.token) is None and runs.public_lookup(young.token) is not None
        assert control.public_deletions_since("2026-09-01T00:00:00+00:00") == [
            {"workspace_id": ws_id, "run_id": run_id, "ts": "2026-09-01T12:00:00+00:00", "reason": "retention"}]
        assert [row["actor"] for row in control.recent_audit(ws_id)] == ["retention"]
        assert control.public_deletions_since("2026-09-01T12:00:01+00:00") == [], "since is inclusive, and no earlier"
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_a_scout_a_restore_brought_back_is_found_from_its_deletion_record(settings):
    """Ruling 39: a backup restored after a deletion brings the scout back — its row, its directory, and so a link
    that works again. The deletion's audit row (ids only) is what finds it (B1c's ``admin reapply-deletions``)."""
    async def body() -> None:
        clock = Clock(datetime(2026, 9, 29, 10, 0, tzinfo=UTC))
        control, runs = public_runs(settings, clock=clock, engine_factory=held(meter_eur=0.1))
        gone = runs.start_public(SITE, client_ip=VISITOR)
        kept = runs.start_public(SITE, client_ip="198.51.100.7")
        ws_id, run_id = runs.public_lookup(gone.token) or ("", "")
        row = control._one("SELECT * FROM public_runs WHERE run_id=?", (run_id,))
        saved = tuple(row) if row is not None else ()
        assert await runs.delete_public_run(gone.token, gone.delete_token)
        # the restore: the old row and the old directory are back, the audit table kept its record
        control._run("INSERT INTO public_runs(token_sha256,delete_sha256,run_id,workspace_id,created_at) "
                     "VALUES(?,?,?,?,?)", saved)
        (settings.data_dir / "ws" / ws_id).mkdir(parents=True)
        assert runs.public_lookup(gone.token) == (ws_id, run_id), "the danger: the deleted link opens again"
        present = set(control.public_runs_older_than(EVER))
        back = [d for d in control.public_deletions_since("2026-09-29") if (d["run_id"], d["workspace_id"]) in present]
        assert back == [{"workspace_id": ws_id, "run_id": run_id, "ts": "2026-09-29T10:00:00+00:00", "reason": "owner"}]
        assert ws_id in ws_dirs(settings) and (runs.public_lookup(kept.token) or ("",))[0] in ws_dirs(settings)
        await runs.shutdown()
        control.close()

    asyncio.run(body())


# ── a control plane from before the handle ───────────────────────────────────


def test_a_control_plane_b1_wrote_gets_the_token_table_and_a_ledger_that_knows_what_is_settled(tmp_path):
    """Public mode never shipped with the 48-bit run id as its credential: a table of that shape is dropped and
    recreated (its rows opened scouts by their run id, which no link may do again). B1's spend rows were each a
    run's final cost, so they arrive settled."""
    path = tmp_path / "control.sqlite3"
    con = sqlite3.connect(str(path))
    con.executescript(
        "CREATE TABLE public_runs (run_id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL, created_at TEXT NOT NULL);"
        "INSERT INTO public_runs VALUES ('a1a1a1a1a1a1', 'b2b2b2b2b2b2', '2026-09-28T20:00:00+00:00');"
        "CREATE INDEX public_runs_by_created ON public_runs(created_at);"
        "CREATE TABLE run_spend (run_id TEXT PRIMARY KEY, day TEXT NOT NULL, cost_eur REAL NOT NULL, ts TEXT NOT NULL);"
        "INSERT INTO run_spend VALUES ('a1a1a1a1a1a1', '2026-09-28', 0.4, '2026-09-28T20:30:00+00:00');")
    con.close()
    clock = Clock(datetime(2026, 9, 28, 21, 0, tzinfo=UTC))
    for _open in range(2):                      # the second open finds the new shape and changes nothing
        plane = ControlPlane(path, service_secret(), clock=clock, require_secret=True)
        columns = {table: [r[1] for r in plane._db.execute(f"PRAGMA table_info({table})")]
                   for table in ("public_runs", "run_spend")}
        assert columns == {"public_runs": ["token_sha256", "delete_sha256", "run_id", "workspace_id", "created_at"],
                           "run_spend": ["run_id", "day", "cost_eur", "ts", "settled"]}
        indexes = {r[1] for r in plane._db.execute("PRAGMA index_list(public_runs)")}
        assert "public_runs_by_created" in indexes
        assert plane.public_runs_older_than(EVER) == [], "no scout opens by its run id any more"
        assert plane.spend_rows_today() == [{"run_id": "a1a1a1a1a1a1", "cost_eur": 0.4, "settled": True}]
        plane.close()
