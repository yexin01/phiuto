"""Workspaces and the run supervisor (docs/adr/0011): isolation by directory, caps, clamps, honest
restarts — and the operator's key that is nowhere on disk afterwards. Real engine, offline fixtures;
``review=True`` parks a run at its first pause, which holds it "in flight" without sleeping."""

from __future__ import annotations

import asyncio
import dataclasses
import gc
import json
import logging
import math
import os
import sqlite3
import stat
import threading
import time
import uuid
import weakref
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

import pytest

from phiuto import __version__, localprofile
from phiuto.config import Settings
from phiuto.engine import Engine, RunHandle
from phiuto.hosting import Hosting
from phiuto.models import RunOptions
from phiuto.store import INTERRUPTED_MESSAGE, WORKSPACE_LEDGER, Store
from phiuto.tenancy import LOCAL, RunRefused, Runs, Workspaces, clamp_options, open_tenancy, run_settings

WS_A, WS_B, WS_C = "a" * 12, "b" * 12, "c0ffee" * 2
SITE = "nordlys.example"
PERSON, PERSON_DOMAIN = "Karin Lindqvist-Testperson", "hallsta-verkstad.example"
PARKED = RunOptions(n_leads=4, review=True)
# a stand-in, deliberately not key-shaped; the one key-shaped value in this file is built by canary()
OPERATOR = "held by the operator"
FILLER = "phiuto test filler "


def hosted(**over: Any) -> Hosting:
    fields = {"public_url": "https://app.phiuto.example", "allowed_hosts": ("app.phiuto.example",),
              "secret": FILLER * 3, "contact_url": "https://phiuto.example/bot", **over}
    return Hosting(mode="hosted", **fields)


def canary() -> str:
    # built at runtime: the repo's commit guard matches key-shaped literals
    return "sk-" + "proj-" + "A1b2C3d4" * 5


async def until(predicate: Callable[[], bool], timeout_s: float = 20.0) -> None:
    deadline = time.monotonic() + timeout_s
    while not predicate():
        assert time.monotonic() < deadline, "the run never got there"
        await asyncio.sleep(0.01)


async def parked(store: Store, run_id: str) -> None:
    await until(lambda: store.get_run(run_id)["status"] == "awaiting_user")


class StubEngine:
    """For the paths a real engine must not take in a test: a run that is NOT offline and has a key."""

    built: list["StubEngine"] = []

    def __init__(self, settings: Settings, store: Store) -> None:
        self.s, self.store, self.handles = settings, store, {}
        StubEngine.built.append(self)

    def start(self, website: str, options: RunOptions) -> str:
        run_id = uuid.uuid4().hex[:12]
        self.store.create_run(run_id, website, options.model_dump())
        self.handles[run_id] = RunHandle(run_id=run_id, task=asyncio.create_task(asyncio.sleep(3600)))
        return run_id

    def cancel(self, run_id: str) -> bool:
        return self.handles[run_id].task.cancel()


class SlowToStop(StubEngine):
    """A run that needs a while to unwind once it is cancelled — a Chromium page closing, a fetch in a
    worker thread that cannot be interrupted. ``release`` lets a test end the unwinding when it chooses."""

    def start(self, website: str, options: RunOptions) -> str:
        run_id = uuid.uuid4().hex[:12]
        self.store.create_run(run_id, website, options.model_dump())
        self.release = asyncio.Event()

        async def body() -> None:
            try:
                await asyncio.sleep(3600)
            finally:
                # deaf to a second cancel, as such work is — but not for ever: when an assertion fails,
                # asyncio.run() cancels what is left, and the test must then fail, not hang
                deadline = time.monotonic() + 2.0
                while not self.release.is_set() and time.monotonic() < deadline:
                    try:
                        await asyncio.wait_for(self.release.wait(), timeout=max(0.0, deadline - time.monotonic()))
                    except (asyncio.CancelledError, asyncio.TimeoutError):
                        continue
                self.store.update_run(run_id, status="cancelled")

        self.handles[run_id] = RunHandle(run_id=run_id, task=asyncio.create_task(body()))
        return run_id


# ── workspaces ───────────────────────────────────────────────────────────────


def test_two_workspaces_get_two_directories_and_cannot_see_each_others_runs(settings):
    async def body() -> None:
        ws = Workspaces(settings, hosted())
        runs = Runs(ws, settings, hosted())
        a = runs.start(WS_A, SITE, RunOptions(n_leads=4))
        b = runs.start(WS_B, SITE, RunOptions(n_leads=4))
        await asyncio.gather(runs.wait(a), runs.wait(b))

        dir_a, dir_b = ws.dir_for(WS_A), ws.dir_for(WS_B)
        assert dir_a == settings.data_dir / "ws" / WS_A and dir_a != dir_b
        for path in (settings.data_dir / "ws", dir_a, dir_b):
            assert stat.S_IMODE(path.stat().st_mode) == 0o700
        for folder in (dir_a, dir_b):                     # the database AND Scrapling's fingerprints are per workspace
            assert (folder / "phiuto.sqlite3").is_file() and (folder / "adaptive.sqlite3").is_file()
        assert not settings.db_path.exists()              # nothing of a hosted run lands in the shared data dir

        store_a, store_b = ws.store_for(WS_A), ws.store_for(WS_B)
        assert store_a is ws.store_for(WS_A) and store_a is not store_b
        assert store_a.get_run(a)["status"] == "done" and store_b.get_run(b)["status"] == "done"
        assert store_a.get_run(b) is None and store_b.get_run(a) is None
        assert [r["id"] for r in store_a.list_runs()] == [a] and [r["id"] for r in store_b.list_runs()] == [b]
        assert store_a.get_payload("https://hallsta-verkstad.example/team") and ws.all_ids() == [WS_A, WS_B]
        await runs.shutdown()

    asyncio.run(body())


def test_the_local_workspace_is_the_existing_data_dir(settings):
    async def body() -> None:
        ws = Workspaces(settings, Hosting())
        assert ws.dir_for(LOCAL) == settings.data_dir and ws.store_for(LOCAL).path == settings.db_path
        assert ws.all_ids() == [LOCAL]
        runs = Runs(ws, settings, Hosting())
        run_id = runs.start(LOCAL, SITE, RunOptions(n_leads=4))
        await runs.wait(run_id)
        await runs.shutdown()
        plain = Store(settings.db_path)                   # what `python -m phiuto run` and older code open
        assert plain.get_run(run_id)["status"] == "done"
        plain.close()

    asyncio.run(body())
    assert not (settings.data_dir / "ws").exists()
    # a hosted deployment that began life as a local one still reaches that database
    assert Workspaces(settings, hosted()).all_ids() == [LOCAL]


@pytest.mark.parametrize("bad", ["", "..", "../../etc", "A" * 12, "a" * 11, "a" * 13, "a" * 12 + "\n", "a" * 11 + "/",
                                 "g" * 12, "local/", " local", None, 12])
def test_anything_that_is_not_a_workspace_id_is_refused_not_cleaned(settings, bad):
    ws = Workspaces(settings, hosted())
    for call in (ws.dir_for, ws.store_for, ws.delete, ws.uploads_dir):
        with pytest.raises(ValueError, match="not a workspace id"):
            call(bad)

    async def start() -> None:
        with pytest.raises(ValueError, match="not a workspace id"):
            Runs(ws, settings, hosted()).start(bad, SITE, RunOptions())

    asyncio.run(start())
    assert list(settings.data_dir.iterdir()) == []        # and nothing was created on the way to refusing


def test_deleting_a_workspace_removes_its_directory_and_nothing_else(settings):
    async def body() -> None:
        ws = Workspaces(settings, hosted())
        runs = Runs(ws, settings, hosted())
        held = runs.start(WS_A, SITE, PARKED)
        kept = runs.start(WS_B, SITE, RunOptions(n_leads=4))
        await parked(ws.store_for(WS_A), held)
        (ws.uploads_dir(WS_A) / ("f" * 64)).write_bytes(b"a deck")
        assert await runs.stop_workspace(WS_A) == 1 and runs.active(WS_A) == 0      # stop first, then delete
        ws.delete(WS_A)
        assert not (settings.data_dir / "ws" / WS_A).exists() and ws.all_ids() == [WS_B]
        await runs.wait(kept)
        assert ws.store_for(WS_B).get_run(kept)["status"] == "done"
        assert ws.store_for(WS_A).list_runs() == []       # the id is free again, and empty
        await runs.shutdown()

    asyncio.run(body())


def test_deleting_the_local_workspace_leaves_the_rest_of_the_data_dir_alone(settings):
    ws = Workspaces(settings, Hosting())
    ws.store_for(LOCAL).create_run("r1", "https://nordlys.example", {})
    (settings.data_dir / "control.sqlite3").write_bytes(b"accounts live here")
    (ws.uploads_dir(LOCAL) / ("f" * 64)).write_bytes(b"a deck")
    ws.dir_for(WS_B)
    ws.delete(LOCAL)
    assert sorted(p.name for p in settings.data_dir.iterdir()) == ["control.sqlite3", "ws"]
    assert (settings.data_dir / "ws" / WS_B).is_dir()


def test_an_erasure_filed_through_the_local_server_holds_for_every_other_opener_of_the_file(settings):
    """`python -m phiuto run` and older code open Store(settings.db_path) and know nothing of a control plane."""
    async def body() -> None:
        reported: list[tuple[str, str]] = []
        ws = Workspaces(settings, Hosting(), pepper="the-control-planes-pepper",
                        on_erase=lambda h, ws_id: reported.append((h, ws_id)))
        counts = await ws.erase_person(LOCAL, "Karin Lindqvist-Testperson", "hallsta-verkstad.example")
        assert counts == {"runs_rewritten": 0, "people_removed": 0, "payloads_purged": 0}
        assert [ws_id for _hash, ws_id in reported] == [LOCAL]
        ws.close_all()

    asyncio.run(body())
    plain = Store(settings.db_path)                       # the terminal's run must not collect her again
    assert plain.is_erased("Karin Lindqvist-Testperson", "hallsta-verkstad.example")
    plain.close()


def test_hosted_workspaces_share_the_supplied_pepper_and_honour_the_ones_before_a_rotation(settings):
    before = Workspaces(settings, hosted(), pepper="pepper-of-secret-1")
    before.store_for(WS_A).erase_person("Karin Lindqvist-Testperson", "hallsta-verkstad.example")
    assert before.store_for(WS_A).person_hash("K L", "x.example") == before.store_for(WS_B).person_hash("K L", "x.example")
    before.close_all()

    bare = Workspaces(settings, hosted(), pepper="pepper-of-secret-2")           # the control: a bare rotation forgets her
    assert not bare.store_for(WS_A).is_erased("Karin Lindqvist-Testperson", "hallsta-verkstad.example")
    bare.close_all()
    after = Workspaces(settings, hosted(), pepper="pepper-of-secret-2", previous_peppers=["pepper-of-secret-1"])
    assert after.store_for(WS_A).is_erased("Karin Lindqvist-Testperson", "hallsta-verkstad.example")
    assert all(store.is_erased("Karin Lindqvist-Testperson", "hallsta-verkstad.example") == (ws_id == WS_A)
               for ws_id, store in after.each_store())    # the operator's walk opens its stores the same way
    after.close_all()


def test_a_route_erases_off_the_event_loop(settings):
    async def body() -> None:
        threads: list[threading.Thread] = []
        ws = Workspaces(settings, hosted(),
                        on_erase=lambda _hash, _ws: threads.append(threading.current_thread()))
        with pytest.raises(ValueError, match="not a workspace id"):
            await ws.erase_person("../etc", "Karin Lindqvist-Testperson", "hallsta-verkstad.example")
        await ws.erase_person(WS_A, "Karin Lindqvist-Testperson", "hallsta-verkstad.example")
        assert len(threads) == 1 and threads[0] is not threading.main_thread()   # one tenant's scan stalls nobody else
        assert ws.store_for(WS_A).is_erased("Karin Lindqvist-Testperson", "hallsta-verkstad.example")
        ws.close_all()

    asyncio.run(body())


def test_an_erasure_is_in_progress_until_its_thread_is_done_even_when_its_caller_hangs_up(settings):
    """The approve route refuses an edited review while ``erasing`` is true: the erasure is rewriting
    the stored copy in its thread, and a check-then-save could land in between. So the flag must hold
    for exactly as long as the thread works — not end when the request that asked is cancelled."""
    async def body() -> None:
        inside, release = threading.Event(), threading.Event()

        def slow(_hash: str, _ws: str) -> None:  # on_erase runs last, in the erasure's own thread
            inside.set()
            release.wait(10)

        ws = Workspaces(settings, hosted(), on_erase=slow)
        assert not ws.erasing(WS_A)
        caller = asyncio.create_task(ws.erase_person(WS_A, "Karin Lindqvist-Testperson", "hallsta-verkstad.example"))
        await until(inside.is_set)
        assert ws.erasing(WS_A) and not ws.erasing(WS_B)
        caller.cancel()                         # the client hung up
        with pytest.raises(asyncio.CancelledError):
            await caller
        await asyncio.sleep(0.05)
        assert ws.erasing(WS_A), "the rewrite is still going, so the flag stays"
        release.set()
        await until(lambda: not ws.erasing(WS_A))
        assert ws.store_for(WS_A).is_erased("Karin Lindqvist-Testperson", "hallsta-verkstad.example")
        ws.close_all()

    asyncio.run(body())


def _fingerprints(ws_dir: Path, identifiers: list[str]) -> Path:
    """Scrapling's adaptive store as the crawler leaves it: one row per fingerprinted page, keyed
    ``<company domain>:<path>`` — which is what ``Store._forget_adaptive`` deletes by prefix."""
    path = ws_dir / "adaptive.sqlite3"
    con = sqlite3.connect(str(path))
    con.execute("CREATE TABLE IF NOT EXISTS storage (identifier TEXT PRIMARY KEY, value TEXT NOT NULL)")
    con.executemany("INSERT OR REPLACE INTO storage(identifier,value) VALUES(?,'{}')",
                    [(i,) for i in identifiers])
    con.commit()
    con.close()
    return path


def _rows_in(adaptive: Path) -> list[str]:
    con = sqlite3.connect(str(adaptive))
    try:
        return [r[0] for r in con.execute("SELECT identifier FROM storage ORDER BY identifier")]
    finally:
        con.close()


def test_a_global_suppression_records_the_workspace_that_filed_it_and_the_operator_can_lift_it(settings):
    """The shared index reaches every tenant by design, which is also how one tenant could blank a
    person in everybody else's results. So the entry carries the workspace that filed it, and the
    operator has a way back — for the neighbours who never asked for it."""
    async def body() -> None:
        control, ws = open_tenancy(settings, hosted())
        assert control is not None
        await ws.erase_person(WS_A, PERSON, PERSON_DOMAIN)
        person = ws.store_for(WS_A).person_hash(PERSON, PERSON_DOMAIN)
        assert control.is_erased_hash(person) and control.erasure_source(person) == WS_A
        assert ws.store_for(WS_B).is_erased(PERSON, PERSON_DOMAIN), "the reach is global, and stays global"

        assert control.remove_erasure_hash(person) is True
        assert not ws.store_for(WS_B).is_erased(PERSON, PERSON_DOMAIN), "the neighbour is no longer suppressed"
        assert ws.store_for(WS_A).is_erased(PERSON, PERSON_DOMAIN), "what the asker erased stays erased"
        assert control.recent_audit(WS_A)[0]["action"] == "erasure.removed"
        ws.close_all()
        control.close()

    asyncio.run(body())


def test_an_erasure_that_really_cleared_the_fingerprints_says_nothing_extra(settings):
    """The counts the API and the first UI read are the three the report has always carried; a
    fingerprint key appears only when there is a failure to report."""
    async def body() -> None:
        ws = Workspaces(settings, hosted())
        adaptive = _fingerprints(ws.dir_for(WS_A), [f"{PERSON_DOMAIN}:/om-oss", f"{PERSON_DOMAIN}:/team/karin",
                                                    "ostgota-gjuteri.example:/om-oss"])
        counts = await ws.erase_person(WS_A, PERSON, PERSON_DOMAIN)
        assert set(counts) == {"runs_rewritten", "people_removed", "payloads_purged"}
        assert _rows_in(adaptive) == ["ostgota-gjuteri.example:/om-oss"], "hers went, nobody else's is touched"
        ws.close_all()

    asyncio.run(body())


@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root writes a read-only file anyway")
def test_an_erasure_that_cannot_clear_the_fingerprint_store_does_not_report_success(settings, caplog):
    """``Store._forget_adaptive`` swallows every ``sqlite3.Error``: a fingerprint store that is
    read-only, locked by a crawl still running, or damaged kept the company's layout fingerprints
    while the report said the erasure was done. Telling a data subject their data is gone when it is
    not is the one failure an erasure primitive must never have."""
    async def body() -> None:
        ws = Workspaces(settings, hosted())
        adaptive = _fingerprints(ws.dir_for(WS_A), [f"{PERSON_DOMAIN}:/om-oss", f"{PERSON_DOMAIN}:/team/karin"])
        adaptive.chmod(0o400)
        try:
            counts = await ws.erase_person(WS_A, PERSON, PERSON_DOMAIN)
        finally:
            adaptive.chmod(0o600)
        assert counts["fingerprints_failed"] == 2 and counts["fingerprints_removed"] == 0
        assert len(_rows_in(adaptive)) == 2, "the rows really are still there — this is not a false alarm"
        assert counts["runs_rewritten"] == 0, "the rest of the report is unchanged"

        ledger = [e for e in ws.store_for(WS_A).events_after(WORKSPACE_LEDGER, 0)
                  if e["kind"] == "erasure_incomplete"]
        assert len(ledger) == 1 and ledger[0]["data"]["fingerprints_failed"] == 2
        assert "Karin" not in json.dumps(ledger, ensure_ascii=False)
        ws.close_all()

    with caplog.at_level(logging.ERROR, logger="phiuto.tenancy"):
        asyncio.run(body())
    said = [r.getMessage() for r in caplog.records if r.levelname == "ERROR" and "fingerprint" in r.getMessage()]
    assert len(said) == 1 and WS_A in said[0]
    assert "Karin" not in caplog.text and "Lindqvist" not in caplog.text


def test_a_fingerprint_store_that_cannot_be_read_at_all_is_reported_as_a_failure(settings):
    """Not knowing is not success: a store that will not open counts as one that was not cleared."""
    async def body() -> None:
        ws = Workspaces(settings, hosted())
        (ws.dir_for(WS_A) / "adaptive.sqlite3").write_bytes(b"this is not a SQLite file")
        counts = await ws.erase_person(WS_A, PERSON, PERSON_DOMAIN)
        assert counts["fingerprints_failed"] == 1 and counts["fingerprints_removed"] == 0
        ws.close_all()

    asyncio.run(body())


def test_a_workspace_without_a_fingerprint_store_reports_nothing_to_remove(settings):
    """A workspace that never crawled has no ``adaptive.sqlite3``, and one that opened Scrapling's
    store without writing has no ``storage`` table. Neither is a failure."""
    async def body() -> None:
        ws = Workspaces(settings, hosted())
        counts = await ws.erase_person(WS_A, PERSON, PERSON_DOMAIN)
        assert "fingerprints_failed" not in counts
        empty = ws.dir_for(WS_B) / "adaptive.sqlite3"
        sqlite3.connect(str(empty)).close()
        counts = await ws.erase_person(WS_B, PERSON, PERSON_DOMAIN)
        assert "fingerprints_failed" not in counts
        ws.close_all()

    asyncio.run(body())


# ── per-run settings ─────────────────────────────────────────────────────────


def test_hosted_run_settings_force_what_a_client_must_not_reach(tmp_path):
    base = Settings(offline=True, data_dir=tmp_path, openai_api_key=OPERATOR, stealth=True,
                    stealth_proxies=["http://proxy.example:8080"], budget_eur=90.0,
                    extra={"k": "v"})
    got = run_settings(base, hosted(chromium_sandbox=True), tmp_path / "ws" / WS_A)
    assert (got.stealth, got.stealth_proxies) == (False, [])
    assert got.user_agent == f"Phiuto/{__version__} (+https://phiuto.example/bot; respects robots.txt)"
    assert got.data_dir == tmp_path / "ws" / WS_A and got.db_path.parent == got.data_dir
    assert got.openai_api_key == OPERATOR and got.budget_eur == 25.0
    assert got.extra == {"k": "v", "chromium_sandbox": "1"} and got.offline
    assert run_settings(base, hosted(contact_url=""), tmp_path).user_agent == f"Phiuto/{__version__} (respects robots.txt)"
    # the base object is never touched and shares nothing mutable with the copy
    got.stealth_proxies.append("x")
    got.extra["leak"] = "y"
    assert (base.stealth, base.stealth_proxies, base.extra) == (True, ["http://proxy.example:8080"], {"k": "v"})
    assert OPERATOR not in repr(got)          # Settings.openai_api_key is repr=False regardless of whose key it is


def test_local_run_settings_keep_the_operators_choices(tmp_path):
    base = Settings(offline=True, data_dir=tmp_path, openai_api_key=OPERATOR, stealth=True,
                    stealth_proxies=["http://proxy.example:8080"], budget_eur=90.0)
    got = run_settings(base, Hosting(), tmp_path / "elsewhere")
    assert (got.stealth, got.stealth_proxies, got.budget_eur, got.user_agent) == \
        (True, ["http://proxy.example:8080"], 90.0, base.user_agent)
    assert got.data_dir == tmp_path / "elsewhere" and got.openai_api_key == OPERATOR


def test_a_hosted_run_spends_the_operators_key_from_settings(settings, tmp_path):
    from phiuto.hosting import Hosting
    from phiuto.tenancy import run_settings
    base = dataclasses.replace(settings, openai_api_key="sk-" + "proj-" + "A1b2C3d4" * 5)
    hosted = Hosting(mode="hosted", public_url="https://app.phiuto.example", secret="x" * 40)
    run = run_settings(base, hosted, tmp_path / "ws" / "abc")
    assert run.openai_api_key == base.openai_api_key and run.stealth is False and run.stealth_proxies == []
    assert run.data_dir == tmp_path / "ws" / "abc"


def test_options_are_clamped_into_a_new_object():
    asked = RunOptions(n_leads=5000, budget_eur=1000.0, max_minutes=600.0, brief="x" * 5000,
                       exclusions=[f"c{i}.example" for i in range(700)], target_list=["one.example"])
    got = clamp_options(asked, hosted(max_budget_eur=12.0, max_minutes=30.0))
    assert (got.n_leads, got.budget_eur, got.max_minutes, len(got.brief), len(got.exclusions)) == (50, 12.0, 30.0, 4000, 500)
    assert got.target_list == ["one.example"] and got.target_list is not asked.target_list
    assert (asked.n_leads, asked.budget_eur, len(asked.brief), len(asked.exclusions)) == (5000, 1000.0, 5000, 700)
    low = clamp_options(RunOptions(n_leads=0, budget_eur=-3.0), hosted())
    assert (low.n_leads, low.budget_eur, low.max_minutes) == (1, 0.0, None)      # unset stays unset: the engine's default
    assert clamp_options(RunOptions(), hosted()) == RunOptions()
    # local mode cannot configure the ceilings, so the operator's own envelope is never clamped below itself…
    own = Settings(offline=True, budget_eur=40.0, max_minutes=60.0)
    wide = RunOptions(budget_eur=40.0, max_minutes=500.0)
    assert (clamp_options(wide, Hosting(), own).budget_eur, clamp_options(wide, Hosting(), own).max_minutes) == (40.0, 60.0)
    assert clamp_options(wide, hosted(), own).budget_eur == 25.0           # …which a hosted client never benefits from


def test_a_number_that_is_not_a_number_cannot_switch_the_ceilings_off(settings):
    """Starlette parses a bare NaN, pydantic accepts it as a float, and `spent >= NaN` is never true."""
    nan, inf = float("nan"), float("inf")
    asked = RunOptions.model_validate(json.loads('{"budget_eur": NaN, "max_minutes": NaN}'))      # what the route receives
    assert math.isnan(asked.budget_eur)                                                           # the control
    for h in (hosted(), Hosting()):
        got = clamp_options(asked, h, settings)
        assert (got.budget_eur, got.max_minutes) == (None, None)           # not given: the service's default envelope
    assert math.isnan(asked.max_minutes)                                   # the caller's object is still the caller's
    high = clamp_options(RunOptions(budget_eur=inf, max_minutes=inf), hosted())
    low = clamp_options(RunOptions(budget_eur=-inf, max_minutes=-inf), hosted())
    assert (high.budget_eur, high.max_minutes, low.budget_eur, low.max_minutes) == (25.0, 45.0, 0.0, 0.0)

    runs = Runs(Workspaces(settings, hosted()), settings, hosted())
    bounded = runs._bounded({"options": {"budget_eur": nan, "max_minutes": inf, "n_leads": 4}})     # the approve path
    assert bounded["options"] == {"budget_eur": None, "max_minutes": 45.0, "n_leads": 4}

    async def body() -> None:                              # and end to end: the row a NaN start leaves is valid JSON
        run_id = runs.start(WS_A, SITE, asked.model_copy(update={"review": True, "n_leads": 4}))
        store = runs.workspaces.store_for(WS_A)
        await parked(store, run_id)
        run = store.get_run(run_id)
        assert (run["options"]["budget_eur"], run["options"]["max_minutes"]) == (None, None)
        json.dumps([run, store.export_all()], allow_nan=False)
        await runs.shutdown()

    asyncio.run(body())


# ── the supervisor ───────────────────────────────────────────────────────────


def test_start_clamps_stores_the_extras_at_once_and_leaves_the_callers_options_alone(settings):
    async def body() -> None:
        h = hosted()
        ws = Workspaces(settings, h)
        runs = Runs(ws, settings, h)
        asked = RunOptions(n_leads=900, budget_eur=500.0, max_minutes=999.0, brief="b" * 9000, review=True,
                           competitors=[f"rival{i}.example" for i in range(600)])
        extras = {"document_ids": ["d1", "d2"], "strategy": "auto", "refresh": False}
        run_id = runs.start(WS_A, SITE, asked, extras=extras)
        row = ws.store_for(WS_A).get_run(run_id)          # no await yet: the task has not taken a step
        assert row["status"] == "queued" and row["extras"] == extras
        stored = row["options"]
        assert (stored["n_leads"], stored["budget_eur"], stored["max_minutes"]) == (50, h.max_budget_eur, h.max_minutes)
        assert len(stored["brief"]) == 4000 and len(stored["competitors"]) == 500 and stored["review"] is True
        assert asked.n_leads == 900 and len(asked.competitors) == 600 and len(asked.brief) == 9000
        plain = runs.start(WS_B, SITE, RunOptions(n_leads=4))
        assert ws.store_for(WS_B).get_run(plain)["extras"] == {}
        await runs.shutdown()

    asyncio.run(body())


def test_a_second_run_in_a_workspace_and_a_run_beyond_capacity_are_refused(settings):
    async def body() -> None:
        h = hosted(max_runs_per_workspace=1, max_runs_global=2)
        ws = Workspaces(settings, h)
        runs = Runs(ws, settings, h)
        first = runs.start(WS_A, SITE, PARKED)
        with pytest.raises(RunRefused) as busy:
            runs.start(WS_A, SITE, PARKED)
        assert (busy.value.code, busy.value.http_status) == ("workspace_busy", 429) and "already in progress" in str(busy.value)
        second = runs.start(WS_B, SITE, PARKED)
        with pytest.raises(RunRefused) as full:
            runs.start(WS_C, SITE, PARKED)
        assert full.value.code == "at_capacity" and "capacity" in full.value.message
        assert len(ws.store_for(WS_A).list_runs()) == 1 and ws.store_for(WS_C).list_runs() == []   # a refusal writes no row
        assert (runs.active(), runs.active(WS_A), runs.active(WS_C)) == (2, 1, 0)

        await parked(ws.store_for(WS_A), first)
        assert runs.cancel(WS_A, first)
        await runs.wait(first)
        assert ws.store_for(WS_A).get_run(first)["status"] == "cancelled"
        third = runs.start(WS_A, SITE, PARKED)    # the slot is free again
        assert runs.live_run_ids() == [second, third]
        await runs.shutdown()

    asyncio.run(body())


def test_the_daily_allowance_is_per_workspace_and_rolls_over(settings):
    async def body() -> None:
        now = [datetime.now(timezone.utc)]
        h = hosted(runs_per_day=2)
        ws = Workspaces(settings, h)
        runs = Runs(ws, settings, h, clock=lambda: now[0])
        for _ in range(2):
            run_id = runs.start(WS_A, SITE, PARKED)
            assert runs.cancel(WS_A, run_id)
            await runs.wait(run_id)
        with pytest.raises(RunRefused) as spent:
            runs.start(WS_A, SITE, PARKED)
        assert spent.value.code == "daily_limit" and "2 runs" in spent.value.message
        runs.start(WS_B, SITE, PARKED)     # another workspace has its own allowance
        now[0] += timedelta(hours=25)
        runs.start(WS_A, SITE, PARKED)
        await runs.shutdown()

        local = Runs(Workspaces(settings, Hosting(runs_per_day=1)), settings, Hosting(runs_per_day=1))
        for _ in range(2):                                # on your own machine there is nobody to protect
            run_id = local.start(LOCAL, SITE, PARKED)
            local.cancel(LOCAL, run_id)
            await local.wait(run_id)
        await local.shutdown()

    asyncio.run(body())


def test_a_run_cancelled_before_its_first_step_still_ends_in_a_state_the_ui_can_show(settings):
    """The engine's handler never runs for a task cancelled before it starts; the supervisor's net does."""
    async def body() -> None:
        ws = Workspaces(settings, hosted())
        runs = Runs(ws, settings, hosted())
        run_id = runs.start(WS_A, SITE, RunOptions(n_leads=4))
        assert runs.cancel(WS_A, run_id)                  # no await in between
        await runs.wait(run_id)
        await asyncio.sleep(0)
        store = ws.store_for(WS_A)
        assert store.get_run(run_id)["status"] == "cancelled" and store.events_after(run_id, 0)[-1]["kind"] == "done"
        await runs.shutdown()

    asyncio.run(body())


def test_approve_and_cancel_reach_only_a_live_run_of_that_workspace(settings):
    async def body() -> None:
        ws = Workspaces(settings, hosted())
        runs = Runs(ws, settings, hosted())
        run_id = runs.start(WS_A, SITE, PARKED)
        store = ws.store_for(WS_A)
        await parked(store, run_id)
        assert not runs.approve(WS_B, run_id, "model", {}) and not runs.cancel(WS_B, run_id)
        assert not runs.approve(WS_A, "0" * 12, "model", {}) and not runs.cancel(WS_A, "0" * 12)
        assert not runs.approve(WS_A, run_id, "plan", {})          # nothing is waiting at that stage yet
        assert store.get_run(run_id)["status"] == "awaiting_user"

        with pytest.raises(ValueError) as bad:                     # the patch is validated, and never echoed
            runs.approve(WS_A, run_id, "model", {"options": {"n_leads": "PASTED-BY-MISTAKE"}})
        assert "n_leads" in str(bad.value) and "PASTED" not in str(bad.value) and bad.value.__cause__ is None

        assert runs.approve(WS_A, run_id, "model", {"options": {"n_leads": 4}})
        await until(lambda: store.get_run(run_id)["stage"] == "plan" and store.get_run(run_id)["status"] == "awaiting_user")
        assert runs.cancel(WS_A, run_id)
        await runs.wait(run_id)
        assert store.get_run(run_id)["status"] == "cancelled" and not runs.cancel(WS_A, run_id)
        await runs.shutdown()

    asyncio.run(body())


def test_an_approval_cannot_carry_options_past_the_clamps(settings):
    runs = Runs(Workspaces(settings, hosted()), settings, hosted())
    edits = {"model": {"seller_name": "Nordlys"},
             "options": {"n_leads": 9999, "budget_eur": 1e6, "exclusions": [f"c{i}.example" for i in range(700)]}}
    bounded = runs._bounded(edits)
    assert bounded["model"] == {"seller_name": "Nordlys"}
    assert set(bounded["options"]) == {"n_leads", "budget_eur", "exclusions"}      # only what the client sent
    assert (bounded["options"]["n_leads"], bounded["options"]["budget_eur"], len(bounded["options"]["exclusions"])) == (50, 25.0, 500)
    assert len(edits["options"]["exclusions"]) == 700 and runs._bounded({"model": {}}) == {"model": {}}


def test_the_engine_and_its_handle_are_dropped_when_the_run_ends(settings):
    async def body() -> None:
        engines: list[weakref.ref[Engine]] = []

        def factory(s: Settings, store: Store) -> Engine:
            engine = Engine(s, store)
            engines.append(weakref.ref(engine))
            return engine

        ws = Workspaces(settings, hosted())
        runs = Runs(ws, settings, hosted(), engine_factory=factory)
        run_id = runs.start(WS_A, SITE, RunOptions(n_leads=4))
        assert runs.active() == 1 and engines[0]() is not None
        await runs.wait(run_id)
        await asyncio.sleep(0)                            # the done-callback runs on the next turn of the loop
        assert runs.active() == 0 and runs._live == {}
        gc.collect()
        assert engines[0]() is None                       # and with it the page cache and the per-run Settings
        assert ws.store_for(WS_A).get_run(run_id)["status"] == "done"
        await runs.shutdown()

    asyncio.run(body())


def test_a_start_that_fails_after_the_task_exists_leaves_no_run_outside_the_books(settings, monkeypatch):
    """engine.start() schedules the task; whatever raises after that must not leave it running unsupervised —
    uncounted by the caps, deaf to cancel, alive after shutdown, holding the operator's key."""
    async def body() -> None:
        StubEngine.built.clear()
        h = hosted(max_runs_per_workspace=1, max_runs_global=1)
        ws = Workspaces(settings, h)
        runs = Runs(ws, settings, h, engine_factory=StubEngine)
        store = ws.store_for(WS_A)

        with pytest.raises(ValueError, match="plain JSON") as refused:            # a set cannot be stored…
            runs.start(WS_A, SITE, RunOptions(), extras={"document_ids": {"PASTED-BY-MISTAKE"}})
        assert "PASTED" not in str(refused.value) and refused.value.__cause__ is None
        assert StubEngine.built == [] and store.list_runs() == []                 # …and is refused before anything exists

        def locked(*_args: Any) -> None:
            raise sqlite3.OperationalError("database is locked")                  # the operator CLI holds the file

        monkeypatch.setattr(store, "set_run_extras", locked)
        for _ in range(3):                                                        # a client that retries its 500
            with pytest.raises(sqlite3.OperationalError):
                runs.start(WS_A, SITE, RunOptions(), extras={"document_ids": ["d1"]})
            await asyncio.sleep(0)
            await asyncio.sleep(0)
        assert runs.active() == 0 and runs._live == {}
        assert len(StubEngine.built) == 3 and all(e.handles == {} for e in StubEngine.built)
        assert [r["status"] for r in store.list_runs()] == ["cancelled"] * 3      # each row says what happened to it
        assert not [t for t in asyncio.all_tasks() if t is not asyncio.current_task() and not t.done()]

        monkeypatch.undo()
        held = runs.start(WS_A, SITE, RunOptions())               # the slot was never lost
        assert runs.cancel(WS_A, held)
        await runs.shutdown()

    asyncio.run(body())


def test_start_outside_an_event_loop_is_refused_before_a_row_exists(settings):
    ws = Workspaces(settings, hosted())
    with pytest.raises(RuntimeError, match="no running event loop"):
        Runs(ws, settings, hosted(), engine_factory=StubEngine).start(WS_A, SITE, RunOptions())
    assert not (settings.data_dir / "ws").exists()
    ws.close_all()


def test_a_run_that_is_still_unwinding_keeps_its_slot_and_its_workspace_admits_nothing(settings):
    async def body() -> None:
        StubEngine.built.clear()
        h = hosted(max_runs_per_workspace=2, max_runs_global=2)
        ws = Workspaces(settings, h)
        runs = Runs(ws, settings, h, engine_factory=SlowToStop)
        first = runs.start(WS_A, SITE, RunOptions())
        await asyncio.sleep(0)
        stopping = asyncio.create_task(runs.stop_workspace(WS_A, grace_s=0.2))
        await asyncio.sleep(0.05)                          # cancelled, not yet ended: its Chromium is still there
        assert (runs.active(), runs.active(WS_A), runs.live_run_ids()) == (1, 1, [first])
        with pytest.raises(RunRefused) as closing:         # the per-workspace cap of 2 would have let this one in
            runs.start(WS_A, SITE, RunOptions())
        assert closing.value.code == "workspace_busy" and "being stopped" in closing.value.message
        other = runs.start(WS_B, SITE, RunOptions())
        with pytest.raises(RunRefused) as full:            # and it still counts against the global cap
            runs.start(WS_C, SITE, RunOptions())
        assert full.value.code == "at_capacity"

        assert await stopping == 0                         # grace ran out: nothing ENDED, and it says so
        assert runs.active(WS_A) == 1 and first in runs._live                   # still in the books, still supervised
        with pytest.raises(RunRefused) as busy:
            await runs.delete_workspace(WS_A, grace_s=0.05)
        assert busy.value.code == "workspace_busy" and "Nothing was deleted" in busy.value.message
        assert (ws.dir_for(WS_A) / "phiuto.sqlite3").is_file()

        StubEngine.built[0].release.set()                  # the page finally closed
        await runs.wait(first)
        await asyncio.sleep(0)
        assert runs.active(WS_A) == 0 and first not in runs._live and StubEngine.built[0].handles == {}
        assert ws.store_for(WS_A).get_run(first)["status"] == "cancelled"
        await runs.delete_workspace(WS_A)
        assert not (settings.data_dir / "ws" / WS_A).exists() and runs.live_run_ids() == [other]
        assert runs._stopping == {}                        # and the door is open again
        runs.start(WS_A, SITE, RunOptions())
        for engine in StubEngine.built:
            engine.release.set()
        await runs.shutdown()

    asyncio.run(body())


def test_deleting_a_workspace_through_the_supervisor_stops_its_runs_first(settings):
    async def body() -> None:
        ws = Workspaces(settings, hosted())
        runs = Runs(ws, settings, hosted())
        held = runs.start(WS_A, SITE, PARKED)
        await parked(ws.store_for(WS_A), held)
        await runs.delete_workspace(WS_A)
        assert not (settings.data_dir / "ws" / WS_A).exists() and runs.active() == 0 and runs._live == {}
        with pytest.raises(ValueError, match="not a workspace id"):
            await runs.delete_workspace("../" + WS_B)
        await runs.shutdown()

    asyncio.run(body())


def test_shutdown_does_not_wait_for_ever_and_still_tells_the_truth_on_the_row(settings):
    async def body() -> Path:
        StubEngine.built.clear()
        ws = Workspaces(settings, hosted())
        runs = Runs(ws, settings, hosted(), engine_factory=SlowToStop)
        run_id = runs.start(WS_A, SITE, RunOptions())
        await asyncio.sleep(0)
        await runs.shutdown(grace_s=0.05)                  # the task never ends within the grace period
        assert runs._live == {} and StubEngine.built[0].handles == {}
        task = next(t for t in asyncio.all_tasks() if t is not asyncio.current_task())
        StubEngine.built[0].release.set()                  # it ends later, against a closed database…
        await asyncio.gather(task, return_exceptions=True)
        return ws.dir_for(WS_A) / "phiuto.sqlite3"         # …and the row already says what happened

    store = Store(asyncio.run(body()))
    run = store.list_runs()[0]
    assert run["status"] == "interrupted" and store.events_after(run["id"], 0)[-1]["message"] == INTERRUPTED_MESSAGE
    store.close()


# ── restarts ─────────────────────────────────────────────────────────────────


def test_reconcile_on_boot_closes_rows_that_nothing_stands_behind(settings):
    before = Workspaces(settings, hosted())
    for ws_id, status in ((WS_A, "running"), (WS_B, "awaiting_user")):
        store = before.store_for(ws_id)
        store.create_run("r1", "https://nordlys.example", {})
        store.update_run("r1", status=status, result_json={"leads": [{"company": {"domain": "hallsta-verkstad.example"}}]})
        store.create_run("r2", "https://nordlys.example", {})
        store.update_run("r2", status="done")
    before.close_all()                                    # the process dies

    ws = Workspaces(settings, hosted())
    runs = Runs(ws, settings, hosted())
    assert runs.reconcile_on_boot() == 2 and runs.reconcile_on_boot() == 0
    for ws_id in (WS_A, WS_B):
        store = ws.store_for(ws_id)
        run = store.get_run("r1")
        assert run["status"] == "interrupted" and run["error"] and run["result"]["leads"]    # the partial result stays
        last = store.events_after("r1", 0)[-1]
        assert (last["kind"], last["message"]) == ("done", INTERRUPTED_MESSAGE)
        assert store.get_run("r2")["status"] == "done" and store.events_after("r2", 0) == []
    ws.close_all()


def test_shutdown_marks_live_runs_interrupted_and_closes_the_stores(settings):
    async def body() -> tuple[str, Path]:
        ws = Workspaces(settings, hosted())
        runs = Runs(ws, settings, hosted())
        run_id = runs.start(WS_A, SITE, PARKED)
        await parked(ws.store_for(WS_A), run_id)
        await runs.shutdown()
        assert runs.active() == 0 and runs._live == {}
        with pytest.raises(RunRefused) as closing:
            runs.start(WS_A, SITE, PARKED)
        assert closing.value.code == "at_capacity" and "not starting new scouts" in closing.value.message
        return run_id, ws.dir_for(WS_A) / "phiuto.sqlite3"

    run_id, path = asyncio.run(body())
    wal = path.with_name(path.name + "-wal")
    assert not wal.exists() or wal.stat().st_size == 0    # checkpointed: a file copy taken now is whole
    store = Store(path)
    run = store.get_run(run_id)
    assert run["status"] == "interrupted" and "restarted" in run["error"] and run["model"]    # what it had read is kept
    last = store.events_after(run_id, 0)[-1]
    assert (last["kind"], last["message"]) == ("done", INTERRUPTED_MESSAGE)
    store.close()


def test_the_retention_sweep_walks_every_workspace(settings):
    ws = Workspaces(settings, hosted())
    for ws_id in (WS_A, WS_B):
        store = ws.store_for(ws_id)
        store.put_payload("https://old.example/", "https://old.example/", 200, "text/html", "<p>old</p>")
        store._exec("UPDATE payloads SET fetched_at='2026-01-01T00:00:00+00:00'")
        store.put_payload("https://new.example/", "https://new.example/", 200, "text/html", "<p>new</p>")
    runs = Runs(ws, settings, hosted(payload_retention_days=14))
    assert runs.sweep_all() == {"workspaces": 2, "payloads": 2, "runs": 0, "events": 0}
    assert ws.store_for(WS_A).get_payload("https://new.example/") and not ws.store_for(WS_B).get_payload("https://old.example/")
    ws.close_all()


# ── the operator's key ───────────────────────────────────────────────────────


def test_a_run_without_the_operators_key_is_refused_unless_offline(tmp_path):
    """``_admit`` no longer branches on hosted vs. local: one check, and the same message, for
    whichever mode is missing ``OPENAI_API_KEY`` and is not running on offline fixtures."""
    async def body() -> None:
        StubEngine.built.clear()
        base = Settings(offline=False, data_dir=tmp_path, per_domain_interval_s=0.0)      # no key, not offline
        ws = Workspaces(base, hosted())
        runs = Runs(ws, base, hosted(), engine_factory=StubEngine)
        with pytest.raises(RunRefused, match="backend/.env") as refused:
            runs.start(WS_A, SITE, RunOptions())
        assert (refused.value.code, refused.value.http_status) == ("no_key", 400) and StubEngine.built == []
        await runs.shutdown()

        unkeyed = Runs(Workspaces(base, Hosting()), base, Hosting(), engine_factory=StubEngine)
        with pytest.raises(RunRefused, match="backend/.env") as local:
            unkeyed.start(LOCAL, SITE, RunOptions())
        assert local.value.code == "no_key" and StubEngine.built == []
        await unkeyed.shutdown()

    asyncio.run(body())


def test_the_operators_key_is_nowhere_on_disk_after_a_run(settings, tmp_path):
    key = canary()
    base = dataclasses.replace(settings, openai_api_key=key)
    seen: list[str] = []

    def factory(s: Settings, store: Store) -> Engine:
        seen.append(s.openai_api_key)                     # the positive control: the run really held the key
        return Engine(s, store)

    def on_disk() -> list[str]:
        files = [p for p in tmp_path.rglob("*") if p.is_file()]
        assert any(p.name == "phiuto.sqlite3" for p in files)
        return [p.name for p in files if key.encode() in p.read_bytes() or ("A1b2C3d4" * 2).encode() in p.read_bytes()]

    async def body() -> None:
        ws = Workspaces(base, hosted())
        runs = Runs(ws, base, hosted(), engine_factory=factory)
        # extras are written by request-handling code; a key that strays into them must not land either
        run_id = runs.start(WS_A, SITE, RunOptions(n_leads=4), extras={"note": f"X-OpenAI-Key: {key}"})
        await runs.wait(run_id)
        store = ws.store_for(WS_A)
        run = store.get_run(run_id)
        assert run["status"] == "done" and seen == [key]
        assert key not in json.dumps([run, store.events_after(run_id, 0), store.export_all()], ensure_ascii=False)
        assert any(p.name.endswith("-wal") for p in tmp_path.rglob("*"))     # open databases: the -wal files are scanned too
        assert on_disk() == []
        await runs.shutdown()

    asyncio.run(body())
    assert on_disk() == []                                # and after the checkpoint


def test_a_provider_error_that_echoes_the_key_cannot_land_it_on_disk(settings, tmp_path, monkeypatch):
    """The offline run above never touches the key. This one fails the way a provider does — with the key in
    the exception text — and the engine writes that text to runs.error and to the ledger."""
    key = canary()
    base = dataclasses.replace(settings, openai_api_key=key)

    def provider_says_no(s: Settings, _budget: float) -> Any:
        raise RuntimeError(f"Error code: 401 - Incorrect API key provided: {s.openai_api_key}. Authorization: Bearer {key}")

    monkeypatch.setattr("phiuto.engine.make_llm", provider_says_no)

    async def body() -> None:
        ws = Workspaces(base, hosted())
        runs = Runs(ws, base, hosted())
        run_id = runs.start(WS_A, SITE, RunOptions(n_leads=4))
        await runs.wait(run_id)
        store = ws.store_for(WS_A)
        run = store.get_run(run_id)
        # the run DID fail on the key-bearing error. (engine.py now stores an unexpected exception's TYPE
        # only — its text can quote a person — which is stricter still; either form must hold no key.)
        assert run["status"] == "failed" and ("Incorrect API key provided" in run["error"] or
                                              run["error"] == "internal error (RuntimeError)"), run["error"]
        assert key not in json.dumps([run, store.events_after(run_id, 0), store.export_all()], ensure_ascii=False)
        await runs.shutdown()

    asyncio.run(body())
    for file in tmp_path.rglob("*"):
        if file.is_file():
            assert ("A1b2C3d4" * 2).encode() not in file.read_bytes(), file.name


def test_an_erasure_reaches_the_options_a_workspace_saved_for_later_runs(settings):
    kept = {"exclusions": ["Roman Lindberg AB"], "n_leads": 4}
    named = {**kept, "target_list": [PERSON], "brief": f"Never contact {PERSON}."}
    left = {**kept, "target_list": [], "brief": "Never contact [erased on request]."}

    async def body() -> None:
        control, ws = open_tenancy(settings, hosted())
        acme = control.create_workspace("Acme AB")
        control.update_workspace(acme.id, profile=named)
        assert (await ws.erase_person(acme.id, PERSON, PERSON_DOMAIN))["profiles_rewritten"] == 1
        assert control.get_workspace(acme.id).profile == left
        ws.close_all()
        control.close()

        localprofile.save(settings, {"name": "Acme", "website": "", "profile": named})
        here = Workspaces(settings, Hosting())
        assert (await here.erase_person(LOCAL, PERSON, PERSON_DOMAIN))["profiles_rewritten"] == 1
        assert localprofile.read(settings) == {**localprofile.DEFAULT, "name": "Acme", "profile": left}
        assert "profiles_rewritten" not in await here.erase_person(LOCAL, PERSON, PERSON_DOMAIN)
        here.close_all()

    asyncio.run(body())


def test_a_boot_names_an_erasure_that_never_finished(settings, caplog):
    ws = Workspaces(settings, hosted())
    ws.store_for(WS_A).write("INSERT INTO meta(key,value) VALUES('erasing:abc', ?)", (PERSON_DOMAIN,))
    with caplog.at_level(logging.WARNING, logger="phiuto.tenancy"):
        Runs(ws, settings, hosted()).reconcile_on_boot()
    assert f"an erasure at {PERSON_DOMAIN} in workspace {WS_A} is not finished; file it again" in caplog.text
    ws.close_all()
