"""Reading a scout, many times over (B2f; B2 review streams-01 HIGH, access-1, access-2, access-3, access-5; B2f
review 1).

A finished scout is immutable, and its projection (``publicview.public_view``) reads every string of it through the name
and contact nets — tens of milliseconds of CPU that held the GIL on every read and every export, charged to nothing but
the reader's own address. Here: a finished version is projected once and its bytes kept, a live one is shared while it
is made and then dropped, and a deleted or swept scout's are forgotten; a projection — not a read — is charged to its
scout, so a finished link's repeat reads spend no one's allowance; pages of its sources are charged to it too; the
projections run on two threads of their own, so the health probe and every lookup never queue behind them; a row's
version is taken off the event loop; a guess is charged before it is looked up; a store that cannot be read hands back
what the route charged; a link past its retention answers 404 before any sweep; and an export's file name carries
nothing of the link.

Offline fixture web, OfflineLLM, no network, no key. Assertions count projections, never wall time."""

from __future__ import annotations

import asyncio
import json
import math
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any

import pytest

from phiuto import auth, publicplane, publicview, server
from phiuto.api import deps, exports, projections
from phiuto.api.responses import JSONResponse
from phiuto.auth import RateLimiter
from phiuto.hosting import Hosting, HostingConfigError, load_hosting
from phiuto.publicplane import StoredRun
from tests.conftest import CSRF, FakeClock
from tests.test_public_api import (NEIGHBOUR, NOT_FOUND, VISITOR, finish, scout, start, started,  # noqa: F401
                                   tokens_left)
from tests.test_public_mode import ENV, Clock, held, public_config

BUSY = {"detail": "This scout cannot be read right now. Try again in a moment.", "code": "scout_busy"}


def counting_projection(monkeypatch) -> list[str]:
    """Every call of the projection, by the name of the thread it ran on."""
    calls: list[str] = []
    real = publicview.public_view

    def counted(run: dict[str, Any], *, token: str) -> dict[str, Any]:
        calls.append(threading.current_thread().name)
        return real(run, token=token)

    monkeypatch.setattr(publicview, "public_view", counted)
    return calls


def stored_row(client, token: str) -> dict[str, Any]:
    ws_id, run_id = client.app.state.runs.public_lookup(token)
    with client.app.state.workspaces.reading(ws_id) as store:
        return store.get_run(run_id)


def stored_run(client, token: str) -> tuple[publicplane.ScoutRef, StoredRun]:
    """The scout's handle and its stored run, as the routes get them from the plane."""
    plane = client.app.state.public
    ref = client.portal.call(plane.lookup, token)
    return ref, client.portal.call(plane.read_run, ref)


def row(status: str, n: int = 0) -> StoredRun:
    """A stored run small enough to project in a test, at version ``v<n>``."""
    return StoredRun({"status": status, "website": f"https://s{n}.example/"}, f"v{n}")


# ── streams-01 / access-1: one projection per version of a scout ─────────────


def test_three_hundred_reads_of_a_finished_scout_project_it_once_on_its_own_threads(scout, monkeypatch):
    client = scout(limiter=RateLimiter(clock=FakeClock()))
    token = started(client)["id"]
    finish(client, token)
    calls = counting_projection(monkeypatch)
    first = client.get(f"/api/public/runs/{token}")
    assert first.status_code == 200 and first.headers["content-type"] == "application/json"
    for n in range(299):
        again = client.get(f"/api/public/runs/{token}", headers={"X-Test-Client": f"192.0.2.{n % 250 + 1}"})
        assert (again.status_code, again.content) == (200, first.content), n
    for fmt in ("json", "csv", "html"):
        assert client.get(f"/api/public/runs/{token}/export/{fmt}").status_code == 200, fmt
    assert len(calls) == 1, "one projection for three hundred reads and three exports"
    assert calls[0].startswith(projections.THREAD_PREFIX), calls
    # B2f review m-7: the per-scout allowance paid for the one projection, not for the reads that found it kept
    assert tokens_left(client, "public_read.run", deps.scout_key(token)) == 119.0
    # the kept bytes are exactly what the projection renders to: the cache changes nothing a visitor reads
    row_ = stored_row(client, token)
    assert first.content == JSONResponse(publicview.public_view(row_, token=token)).body
    assert json.loads(first.content)["id"] == token


def test_exports_of_a_kept_projection_lay_its_result_out_once(scout, monkeypatch):
    """B2f review m-5: CSV and HTML are written from the result laid out ONCE per kept projection
    (``Projection.result``), not validated again per export."""
    client = scout(limiter=RateLimiter(clock=FakeClock()))
    token = started(client)["id"]
    finish(client, token)
    laid: list[str] = []
    real = exports.laid_out

    def counted(run: dict[str, Any]) -> Any:
        laid.append(threading.current_thread().name)
        return real(run)

    monkeypatch.setattr(exports, "laid_out", counted)
    monkeypatch.setattr(projections, "laid_out", counted)
    for fmt in ("csv", "html", "csv", "html"):
        assert client.get(f"/api/public/runs/{token}/export/{fmt}").status_code == 200, fmt
    assert len(laid) == 1 and laid[0].startswith(projections.THREAD_PREFIX), laid


def test_a_scout_that_changes_is_projected_again_and_its_old_version_is_never_served(scout, monkeypatch):
    client = scout(engine_factory=held())
    token = started(client)["id"]
    calls = counting_projection(monkeypatch)
    assert client.get(f"/api/public/runs/{token}").json()["stage"] != "deliver"
    ws_id, run_id = client.app.state.runs.public_lookup(token)
    with client.app.state.workspaces.reading(ws_id) as store:
        store.update_run(run_id, stage="deliver")           # within the same second: updated_at may not move
    assert client.get(f"/api/public/runs/{token}").json()["stage"] == "deliver"
    assert len(calls) == 2, "a new version of the row is a new projection"


def test_a_rewrite_that_leaves_updated_at_alone_is_a_new_version_too(scout):
    """An erasure (``Store._erase_from_runs``) and a forgotten document rewrite a finished run's columns WITHOUT
    touching ``updated_at`` — and ``updated_at`` has whole seconds. A cache keyed on (updated_at, status) would serve
    the erased name for good; the version is the row's content."""
    client = scout()
    token = started(client)["id"]
    finish(client, token)
    before = client.get(f"/api/public/runs/{token}").json()
    ws_id, run_id = client.app.state.runs.public_lookup(token)
    with client.app.state.workspaces.reading(ws_id) as store:
        row = store.get_run(run_id)
        assert row["result"]["leads"], "the fixture scout finds companies"
        row["result"]["leads"][0]["company"]["name"] = "Omskriven Verkstad AB"
        store._run("UPDATE runs SET result_json=? WHERE id=?", (json.dumps(row["result"]), run_id))
        assert store.get_run(run_id)["updated_at"] == before["updated_at"]
    after = client.get(f"/api/public/runs/{token}").json()
    assert after["result"]["leads"][0]["company"]["name"] == "Omskriven Verkstad AB"
    exported = client.get(f"/api/public/runs/{token}/export/csv")
    assert "Omskriven Verkstad AB" in exported.text, "the export is laid out from the new version as well"


def test_a_concurrent_burst_waits_on_one_projection_and_pays_for_one(scout, monkeypatch):
    client = scout()
    token = started(client)["id"]
    finish(client, token)
    calls = counting_projection(monkeypatch)
    ref, stored = stored_run(client, token)
    kept = client.app.state.projections
    charged: list[int] = []

    async def burst() -> list[bytes]:
        done = await asyncio.gather(*(kept.of(ref, stored, charge=lambda: charged.append(1)) for _ in range(50)))
        return [p.answer(token) for p in done]

    answers = client.portal.call(burst)
    assert len(set(answers)) == 1 and len(calls) == 1
    assert charged == [1], "the readers who joined the projection being made were not charged for it (m-7)"


def test_a_reader_who_goes_away_mid_projection_does_not_cancel_it_for_the_others(monkeypatch):
    """B2f review m-5: the projection two readers wait on is shielded from each of them — the first one's cancel (a
    closed tab) must not end it for the second, nor make it be projected twice."""
    gate, calls = threading.Event(), []
    real = publicview.public_view

    def slow(run: dict[str, Any], *, token: str) -> dict[str, Any]:
        calls.append(1)
        gate.wait(5)
        return real(run, token=token)

    monkeypatch.setattr(publicview, "public_view", slow)
    kept = projections.Projections()
    live = row("running")

    async def two_readers() -> tuple[asyncio.Future, projections.Projection]:
        first = asyncio.ensure_future(kept.of("a scout", live))
        second = asyncio.ensure_future(kept.of("a scout", live))
        await asyncio.sleep(0.05)                       # both are waiting on the one projection
        first.cancel()
        await asyncio.sleep(0.05)
        gate.set()
        return first, await second

    try:
        first, got = asyncio.run(two_readers())
    finally:
        gate.set()
        kept.close()
    assert first.cancelled() and got.view["website"] == "https://s0.example/" and calls == [1]
    assert not kept._making and not kept._kept, "a live version is shared while it is made, then dropped"


def test_a_projection_that_fails_is_not_kept_and_the_next_read_projects_again(scout, monkeypatch):
    """B2f review m-4: a projection that raised is not kept for the next reader to be handed the same failure."""
    client = scout(limiter=RateLimiter(clock=FakeClock()))
    token = started(client)["id"]
    finish(client, token)
    real, failures = publicview.public_view, [RuntimeError("a bug of ours")]

    def once(run: dict[str, Any], *, token: str) -> dict[str, Any]:
        if failures:
            raise failures.pop()
        return real(run, token=token)

    monkeypatch.setattr(publicview, "public_view", once)
    kept = client.app.state.projections
    broken = client.get(f"/api/public/runs/{token}")
    assert (broken.status_code, broken.json()["code"]) == (500, "internal_error")
    assert not kept._making and not kept._kept, "nothing of a failed projection is kept"
    assert client.get(f"/api/public/runs/{token}").status_code == 200
    assert len(kept._kept) == 1


def test_the_kept_projections_hold_no_share_link(scout):
    client = scout()
    token = started(client)["id"]
    finish(client, token)
    assert client.get(f"/api/public/runs/{token}").status_code == 200
    kept = list(client.app.state.projections._kept.values())
    assert kept, "the read was kept"
    for projection in kept:
        assert token not in projection.body.decode() and projection.view["id"] == "", "no working link in memory"


def test_the_kept_projections_are_bounded():
    kept = projections.Projections(entries=2)

    async def fill() -> None:
        for n in range(5):
            await kept.of(("a scout", n), row("done", n))

    try:
        asyncio.run(fill())
        assert len(kept._kept) == 2
    finally:
        kept.close()


def test_only_a_finished_version_is_kept_and_a_live_scouts_reads_cannot_push_it_out(monkeypatch):
    """B2f review m-6: every read of a live scout is a version of its own. Kept in the same table, a few watched live
    scouts pushed a finished scout's projection out within seconds, and every read of a shared finished link projected
    it again. Only a finished version is kept; a live one is shared while it is made, then dropped."""
    calls = counting_projection(monkeypatch)
    kept = projections.Projections(entries=2)

    async def reads() -> None:
        await kept.of("finished", row("done"))
        for n in range(1, 11):                          # a live scout, read on and on
            await kept.of("live", row("running", n))
        assert list(kept._kept) == [("finished", "v0")] and not kept._making
        await kept.of("finished", row("done"))

    try:
        asyncio.run(reads())
    finally:
        kept.close()
    assert len(calls) == 11, "the finished scout was projected once; each live version once, and none of them kept"


def test_a_scout_forgotten_while_it_is_projected_is_not_kept(monkeypatch):
    """A delete that lands while a reader's projection is being made: the reader already waiting gets its answer (it
    looked the scout up before the delete), and nothing of it is kept."""
    gate = threading.Event()
    real = publicview.public_view

    def slow(run: dict[str, Any], *, token: str) -> dict[str, Any]:
        gate.wait(5)
        return real(run, token=token)

    monkeypatch.setattr(publicview, "public_view", slow)
    kept = projections.Projections()

    async def read_then_forget() -> projections.Projection:
        reading = asyncio.ensure_future(kept.of("a scout", row("done")))
        await asyncio.sleep(0.05)
        kept.forget("a scout")
        gate.set()
        return await reading

    try:
        got = asyncio.run(read_then_forget())
    finally:
        gate.set()
        kept.close()
    assert got.view["website"] == "https://s0.example/"
    assert not kept._kept and not kept._making


def test_a_deleted_scouts_projections_are_forgotten(scout):
    """B2f review m-6: never served after the delete (the lookup answers 404 first), but not kept in memory either."""
    client = scout(limiter=RateLimiter(clock=FakeClock()))
    scout_ = started(client)
    other = started(client, visitor=NEIGHBOUR)
    for token in (scout_["id"], other["id"]):
        finish(client, token)
        assert client.get(f"/api/public/runs/{token}").status_code == 200
    kept = client.app.state.projections
    assert len(kept._kept) == 2
    gone = client.delete(f"/api/public/runs/{scout_['id']}",
                         headers={**CSRF, "X-Phiuto-Delete": scout_["delete_token"]})
    assert gone.status_code == 204
    assert [key[0] for key in kept._kept] == [stored_run(client, other["id"])[0]], "only the other scout's is kept"


def test_a_swept_scouts_projections_are_forgotten(scout):
    clock = Clock(datetime(2030, 3, 1, 12, 0, tzinfo=timezone.utc))
    client = scout(clock=clock)
    token = started(client)["id"]
    finish(client, token)
    assert client.get(f"/api/public/runs/{token}").status_code == 200
    kept = client.app.state.projections
    assert len(kept._kept) == 1
    clock.advance(days=31)
    client.portal.call(server._sweep, client.app)
    assert client.app.state.control.public_run(token) is None, "the sweep removed it"
    assert not kept._kept, "and the server forgot what it kept of it"


def test_the_health_probe_and_the_lookups_never_wait_behind_projections(scout):
    """The loop's default executor is cut to as many threads as the projections' pool first (B2f review m-2): were the
    projections run there, the two blocked below would hold every thread a lookup needs, and the lookup would wait —
    here, time out — behind them."""
    client = scout()
    token = started(client)["id"]
    finish(client, token)
    kept = client.app.state.projections
    lookups = ThreadPoolExecutor(max_workers=projections.WORKERS, thread_name_prefix="test-default")

    async def narrow() -> None:
        asyncio.get_running_loop().set_default_executor(lookups)

    client.portal.call(narrow)
    gate = threading.Event()
    blockers = [client.portal.start_task_soon(kept.run, gate.wait) for _ in range(projections.WORKERS)]
    aside = ThreadPoolExecutor(max_workers=1)
    try:
        # every projection thread is taken; the probe, the health answer and a lookup still answer at once
        assert aside.submit(client.get, "/healthz").result(timeout=5).json() == {"ok": True}
        assert aside.submit(client.get, "/api/health").result(timeout=5).status_code == 200
        assert aside.submit(client.get, f"/api/public/runs/{'e' * 32}").result(timeout=5).content == NOT_FOUND
        assert client.portal.start_task_soon(client.app.state.public.lookup, token).result(timeout=5) is not None
    finally:
        gate.set()
        aside.shutdown(wait=True)
    for blocker in blockers:
        blocker.result(timeout=5)
    assert client.get(f"/api/public/runs/{token}").status_code == 200


def test_a_rows_version_is_taken_in_the_reads_worker_thread_never_on_the_event_loop(scout, monkeypatch):
    """B2f review m-13: the digest of a whole stored row, on every read and export, was taken on the event loop."""
    client = scout()
    token = started(client)["id"]
    finish(client, token)
    loop_thread = client.portal.call(threading.current_thread)
    threads: list[threading.Thread] = []
    real = publicplane.row_version

    def counted(row_: dict[str, Any]) -> str:
        threads.append(threading.current_thread())
        return real(row_)

    monkeypatch.setattr(publicplane, "row_version", counted)
    assert client.get(f"/api/public/runs/{token}").status_code == 200
    assert client.get(f"/api/public/runs/{token}/export/csv").status_code == 200
    assert len(threads) == 2 and loop_thread not in threads


# ── the per-scout read, export and sources allowances ────────────────────────


def settled(client) -> None:
    """Returns once everything the event loop had scheduled has handed its work to the projections' pool (one turn
    of the loop: a task started in a request's last step takes its first step there), and everything on the pool has
    run: a task per worker, each waiting for the others, can only all be running once every earlier task is done."""
    client.portal.call(asyncio.sleep, 0)
    barrier = threading.Barrier(projections.WORKERS + 1)
    for _ in range(projections.WORKERS):
        client.app.state.projections._pool.submit(barrier.wait, 5)
    barrier.wait(5)


def test_a_live_scouts_reads_are_charged_to_that_scout_and_a_refused_one_projects_nothing(scout, monkeypatch):
    """Each read of a live scout is a projection of its own (m-6), so each is charged to the scout — BEFORE it is
    started, so a read past the allowance costs no CPU."""
    client = scout(public_config(public_reads_per_minute=3), engine_factory=held(),
                   limiter=RateLimiter(clock=FakeClock()))
    token = started(client)["id"]
    calls = counting_projection(monkeypatch)
    for n in range(3):
        assert client.get(f"/api/public/runs/{token}", headers={"X-Test-Client": f"192.0.2.{n + 1}"}).status_code == 200
    refused = client.get(f"/api/public/runs/{token}", headers={"X-Test-Client": NEIGHBOUR})
    assert (refused.status_code, refused.json()["code"]) == (429, "rate_limited")
    assert int(refused.headers["retry-after"]) == math.ceil(60 / 3)
    settled(client)
    assert len(calls) == 3, "the refused read was never projected"
    # keyed by a hash of the link: no working link is a key in the limiter's memory
    assert token not in json.dumps(list(client.app.state.limiter._scopes["public_read.run"]))
    # a second scout is not the first one's reads
    other = started(client, visitor=NEIGHBOUR)["id"]
    assert client.get(f"/api/public/runs/{other}").status_code == 200


def test_a_finished_scouts_repeat_reads_spend_no_ones_allowance(scout):
    """B2f review m-7: charged per READ, anyone holding a finished link could spend its allowance from one address
    (``default.ip`` lets through more) and every other viewer got 429. The allowance bounds projections — CPU —, and a
    finished scout is projected once."""
    client = scout(public_config(public_reads_per_minute=3), limiter=RateLimiter(clock=FakeClock()))
    token = started(client)["id"]
    finish(client, token)
    for n in range(30):
        assert client.get(f"/api/public/runs/{token}").status_code == 200, n
    assert tokens_left(client, "public_read.run", deps.scout_key(token)) == 2.0
    # exports have an allowance of their own, charged for every one of them
    limit, per = auth.rate_limit("public_export.run", client.app.state.hosting)
    assert (limit, per) == auth.PUBLIC_RATE_LIMITS["public_export.run"]
    for n in range(limit):
        assert client.get(f"/api/public/runs/{token}/export/csv").status_code == 200, n
    spent = client.get(f"/api/public/runs/{token}/export/json")
    assert (spent.status_code, spent.json()["code"]) == (429, "rate_limited")
    assert token not in json.dumps(list(client.app.state.limiter._scopes["public_export.run"]))
    assert client.get(f"/api/public/runs/{token}").status_code == 200, "reads are not the exports' allowance"


def test_pages_of_one_scouts_sources_are_charged_to_that_scout(scout):
    """B2f review m-12: a page of the provenance record runs on the projections' two threads; charged to nothing but
    ``default.ip``, a few addresses paging one scout's sources queued every run view behind them."""
    client = scout(limiter=RateLimiter(clock=FakeClock()))
    token = started(client)["id"]
    finish(client, token)
    limit, per = auth.rate_limit("public_sources.run", client.app.state.hosting)
    assert (limit, per) == (120, 60.0)
    for n in range(limit):
        page = client.get(f"/api/public/runs/{token}/sources", headers={"X-Test-Client": f"192.0.2.{n % 250 + 1}"})
        assert page.status_code == 200, n
    refused = client.get(f"/api/public/runs/{token}/sources", headers={"X-Test-Client": NEIGHBOUR})
    assert (refused.status_code, refused.json()["code"]) == (429, "rate_limited")
    assert int(refused.headers["retry-after"]) == math.ceil(per / limit)
    assert token not in json.dumps(list(client.app.state.limiter._scopes["public_sources.run"]))
    assert client.get(f"/api/public/runs/{token}").status_code == 200, "the run view is not the pages' allowance"


def test_the_read_allowance_is_120_a_minute_the_operators_to_set_and_the_banner_says_it(tmp_path):
    """Ledger Ruling 101: 120 a minute, as ``public_events.run`` — about ten people watching one live link."""
    from phiuto.__main__ import _public_numbers
    from phiuto.config import Settings

    assert load_hosting(ENV).public_reads_per_minute == 120 == Hosting().public_reads_per_minute
    assert auth.PUBLIC_RATE_LIMITS["public_read.run"] == (120, 60.0) == auth.PUBLIC_RATE_LIMITS["public_events.run"]
    tuned = load_hosting({**ENV, "PHIUTO_PUBLIC_READS_PER_MINUTE": "90"})
    assert tuned.public_reads_per_minute == 90 and auth.rate_limit("public_read.run", tuned) == (90, 60.0)
    with pytest.raises(TypeError, match="Hosting"):
        auth.rate_limit("public_read.run")
    for wrong in ("0", "-3", "a lot", "1.5"):
        with pytest.raises(HostingConfigError, match="PHIUTO_PUBLIC_READS_PER_MINUTE"):
            load_hosting({**ENV, "PHIUTO_PUBLIC_READS_PER_MINUTE": wrong})
    lines = _public_numbers(Settings(offline=True, data_dir=tmp_path), tuned)
    assert ("  Reads           90 a minute of one scout, whoever reads it; repeat reads of a finished scout are not "
            "counted (PHIUTO_PUBLIC_READS_PER_MINUTE)") in lines


# ── B2f review m-8: 503 scout_busy is charged to nothing ─────────────────────


@pytest.mark.parametrize("path, scopes", [
    ("", ("public_read.run",)),
    ("/export/csv", ("public_export.run",)),
    ("/sources", ("public_sources.run",)),
    ("/events", ("public_events.ip", "public_events.run")),
], ids=["read", "export", "sources", "events"])
def test_a_store_that_cannot_be_read_hands_back_what_the_route_charged(scout, monkeypatch, path, scopes):
    """A 503 the site retries every few seconds through a database outage must not drain the scout's allowances (and
    its viewers' with them): what the route charged before the store turned out unreadable is handed back."""
    client = scout(limiter=RateLimiter(clock=FakeClock()))
    token = started(client)["id"]
    finish(client, token)
    workspaces = client.app.state.workspaces
    real = workspaces.reading

    def broken(ws_id: str) -> Any:
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(workspaces, "reading", broken)
    for _ in range(3):
        answer = client.get(f"/api/public/runs/{token}{path}")
        assert (answer.status_code, answer.json()) == (503, BUSY)
    for scope in scopes:
        key = VISITOR if scope.endswith(".ip") else deps.scout_key(token)
        limit, _per = auth.rate_limit(scope, client.app.state.hosting)
        assert tokens_left(client, scope, key) == float(limit), scope
    monkeypatch.setattr(workspaces, "reading", real)
    assert client.get(f"/api/public/runs/{token}{path}").status_code == 200


# ── access-2: a guess is charged before it is looked up ──────────────────────


def test_a_guess_is_charged_before_its_lookup_and_a_hit_costs_nothing(scout, monkeypatch):
    client = scout(limiter=RateLimiter(clock=FakeClock()))
    token = started(client)["id"]
    finish(client, token)
    plane = client.app.state.public
    looked: list[str] = []
    real_lookup = plane.lookup

    async def lookup(asked: str) -> Any:
        looked.append(asked)
        return await real_lookup(asked)

    monkeypatch.setattr(plane, "lookup", lookup)
    for _ in range(40):
        assert client.get(f"/api/public/runs/{token}").status_code == 200
    assert tokens_left(client, "public_miss.ip", VISITOR) == 30.0, "a hit hands its charge back"
    for _ in range(30):
        assert client.get(f"/api/public/runs/{'e' * 32}").content == NOT_FOUND
    before = len(looked)
    refused = client.get(f"/api/public/runs/{'d' * 32}")
    assert (refused.status_code, refused.json()["code"]) == (429, "rate_limited")
    assert len(looked) == before, "a guess past the allowance is never looked up"
    assert client.get(f"/api/public/runs/{token}", headers={"X-Test-Client": NEIGHBOUR}).status_code == 200


# ── access-3: retention holds at read time ───────────────────────────────────


def test_a_scout_past_its_retention_opens_nothing_before_any_sweep_has_run(scout):
    clock = Clock(datetime(2030, 3, 1, 12, 0, tzinfo=timezone.utc))
    client = scout(clock=clock)
    token = started(client)["id"]
    finish(client, token)
    clock.advance(days=29, hours=23)
    assert client.get(f"/api/public/runs/{token}").status_code == 200
    clock.advance(days=1, hours=2)                  # 31 days after it started; the daily sweep has not run since boot
    for path in (f"/api/public/runs/{token}", f"/api/public/runs/{token}/events",
                 f"/api/public/runs/{token}/export/json", f"/api/public/runs/{token}/sources"):
        answer = client.get(path)
        assert (answer.status_code, answer.content) == (404, NOT_FOUND), path
    assert client.app.state.control.public_run(token) is not None, "the row is still there: no sweep has run"


# ── access-5: the export's file name carries nothing of the link ────────────


def test_an_exports_file_name_is_the_day_it_ran_never_a_piece_of_the_link(scout):
    client = scout()
    token = started(client)["id"]
    finish(client, token)
    day = stored_row(client, token)["created_at"][:10]
    assert len(day) == 10 and day[4] == day[7] == "-"
    for fmt in ("json", "csv", "html"):
        exported = client.get(f"/api/public/runs/{token}/export/{fmt}")
        assert exported.headers["content-disposition"] == f'attachment; filename="scout-{day}.{fmt}"'
        assert token[:6] not in exported.headers["content-disposition"]


# ── tests-09: what a refusal of ours hands back ──────────────────────────────


def test_a_start_that_fails_on_our_side_costs_the_visitor_nothing(scout, monkeypatch):
    client = scout(limiter=RateLimiter(clock=FakeClock()))
    plane = client.app.state.public

    async def broken(website: str, *, client_ip: str) -> Any:
        raise RuntimeError("a bug of ours")

    monkeypatch.setattr(plane, "start", broken)
    answer = start(client)
    assert (answer.status_code, answer.json()["code"]) == (500, "internal_error")
    assert tokens_left(client, "run_start.ip", VISITOR) == 5.0
    assert tokens_left(client, "run_start_daily.ip", VISITOR) == 20.0
