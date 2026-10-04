"""The owner's delete, and the answers that must not read as "gone" (B2f; B2 review access-4, conformance-03,
conformance-09, tests-05, tests-06).

The site drops a scout AND its delete token on any 404, so a 404 may only ever mean "this link opens nothing": a store
or control plane that cannot be read right now is a 503 the site retries, a removal that is already under way or will
not finish is a 409 or a 503 — never the 404 a guesser gets. And a delete that opens nothing costs the caller's erase
allowance nothing, so junk deletes from a shared address cannot lock the owner out of erasing.

Offline fixture web, a held engine, no network."""

from __future__ import annotations

import asyncio
import sqlite3
import threading
from typing import Any

import pytest

from phiuto import tenancy
from phiuto.auth import RateLimiter
from phiuto.control import ControlError
from phiuto.publicplane import ScoutBusy
from phiuto.tenancy import RunRefused
from tests.conftest import CSRF, FakeClock
from tests.test_public_api import (FROM_SITE, NEIGHBOUR, NOT_FOUND, SITE_ORIGIN, VISITOR, scout, start,  # noqa: F401
                                   started, tokens_left)
from tests.test_public_mode import failing_once, held

BUSY = {"detail": "This scout cannot be read right now. Try again in a moment.", "code": "scout_busy"}


def delete(client, scout_: dict[str, str], *, delete_token: str | None = None, headers: dict | None = None):
    return client.delete(f"/api/public/runs/{scout_['id']}",
                         headers={**CSRF, "X-Phiuto-Delete": scout_["delete_token"] if delete_token is None
                                  else delete_token, **(headers or {})})


# ── tests-05: the site's own cross-origin delete ─────────────────────────────


def test_the_sites_cross_origin_delete_succeeds_and_its_page_can_read_the_answer(scout):
    client = scout(engine_factory=held(), limiter=RateLimiter(clock=FakeClock()))
    scout_ = started(client, headers={"Origin": SITE_ORIGIN, "Sec-Fetch-Site": "cross-site"})
    preflight = client.options(f"/api/public/runs/{scout_['id']}", headers={
        "Origin": SITE_ORIGIN, "Access-Control-Request-Method": "DELETE",
        "Access-Control-Request-Headers": "x-phiuto-request,x-phiuto-delete"})
    assert preflight.status_code == 200 and preflight.headers["access-control-allow-origin"] == SITE_ORIGIN
    gone = delete(client, scout_, headers=FROM_SITE)
    assert (gone.status_code, gone.content) == (204, b"")
    assert gone.headers["access-control-allow-origin"] == SITE_ORIGIN
    assert client.app.state.control.public_run(scout_["id"]) is None
    refused = delete(client, started(client, visitor=NEIGHBOUR),
                     headers={**FROM_SITE, "Origin": "https://evil.example"})
    assert (refused.status_code, refused.json()["code"]) == (403, "csrf_refused")


# ── tests-06 / conformance-03: what a delete costs ───────────────────────────


def test_junk_deletes_cost_the_erase_allowance_nothing_and_the_owner_still_deletes(scout):
    client = scout(engine_factory=held(), limiter=RateLimiter(clock=FakeClock()))
    scout_ = started(client)
    for n in range(12):                                 # more than the hour's ten erases, none of them opening anything
        junk = {"id": f"{n:x}" * 32 if n < 10 else "not-a-token", "delete_token": "a" * 32}
        assert delete(client, junk).content == NOT_FOUND
        assert delete(client, scout_, delete_token=f"{n:x}" * 32).content == NOT_FOUND
    assert delete(client, scout_, delete_token="").content == NOT_FOUND
    assert tokens_left(client, "public_erase.ip", VISITOR) == 10.0
    assert delete(client, scout_).status_code == 204
    assert tokens_left(client, "public_erase.ip", VISITOR) == 9.0, "a delete that opens a scout is charged"
    assert delete(client, scout_).content == NOT_FOUND, "a second delete of it opens nothing"
    assert tokens_left(client, "public_erase.ip", VISITOR) == 9.0


def test_the_erase_allowance_bounds_deletes_that_do_open_a_scout(scout):
    client = scout(engine_factory=held(), limiter=RateLimiter(clock=FakeClock()))
    for n in range(10):
        scout_ = started(client, visitor=f"192.0.2.{n + 1}")
        assert delete(client, scout_).status_code == 204, n
    last = started(client, visitor=NEIGHBOUR)
    spent = delete(client, last)
    assert (spent.status_code, spent.json()["code"]) == (429, "rate_limited")
    assert int(spent.headers["retry-after"]) == 3600 // 10
    assert client.get(f"/api/public/runs/{last['id']}").status_code == 200, "refused before anything was removed"


def test_a_run_that_will_not_stop_is_a_409_that_keeps_the_scout(scout, monkeypatch):
    client = scout(engine_factory=held(), limiter=RateLimiter(clock=FakeClock()))
    scout_ = started(client)

    async def stuck(ws_id: str, grace_s: float) -> None:
        raise RunRefused("workspace_busy", "A run in this workspace has not stopped yet. Nothing was deleted — try "
                                           "again in a minute.")

    monkeypatch.setattr(client.app.state.runs, "_stop_all", stuck)
    refused = delete(client, scout_)
    assert (refused.status_code, refused.json()["code"]) == (409, "workspace_busy")
    assert "retry-after" not in refused.headers
    assert client.get(f"/api/public/runs/{scout_['id']}").status_code == 200


# ── access-4: a scout being deleted, or a store that cannot be read ─────────


def test_a_delete_racing_a_delete_is_a_409_never_the_404(scout, monkeypatch):
    client = scout(engine_factory=held(), limiter=RateLimiter(clock=FakeClock()))
    scout_ = started(client)
    runs = client.app.state.runs
    ws_id, _run_id = runs.public_lookup(scout_["id"])
    gate = threading.Event()
    rmtree, calls = failing_once(PermissionError(13, "Permission denied"), gate=gate)
    calls.append(True)                                  # skip the one failure: this removal only waits at the gate
    monkeypatch.setattr(tenancy.shutil, "rmtree", rmtree)
    first = client.portal.start_task_soon(runs.delete_public_run, scout_["id"], scout_["delete_token"])
    client.portal.call(lambda: _until(lambda: runs._stopping[ws_id] > 0 and len(calls) >= 2))
    try:
        second = delete(client, scout_)
        assert (second.status_code, second.json()["code"]) == (409, "workspace_busy"), second.text
    finally:
        gate.set()
    assert first.result(timeout=10) is True
    assert delete(client, scout_).content == NOT_FOUND


async def _until(predicate) -> None:
    for _ in range(500):
        if predicate():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("never happened")


def test_a_control_plane_that_cannot_be_read_is_a_503_for_every_token_alike(scout, monkeypatch):
    client = scout(engine_factory=held(), limiter=RateLimiter(clock=FakeClock()))
    scout_ = started(client)
    control = client.app.state.control

    def locked(*_args: Any, **_kwargs: Any) -> Any:
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(control, "public_run", locked)
    for token in (scout_["id"], "e" * 32):          # a real link and a guess: the same answer, so no oracle
        for path in (f"/api/public/runs/{token}", f"/api/public/runs/{token}/events",
                     f"/api/public/runs/{token}/export/csv", f"/api/public/runs/{token}/sources"):
            answer = client.get(path)
            assert (answer.status_code, answer.json()) == (503, BUSY), path
            assert int(answer.headers["retry-after"]) >= 1
    busy = delete(client, scout_)
    assert (busy.status_code, busy.json()) == (503, BUSY)
    assert tokens_left(client, "public_miss.ip", VISITOR) == 30.0, "an unanswered lookup is not a miss"
    assert tokens_left(client, "public_erase.ip", VISITOR) == 10.0, "nor an erase"


def test_a_scouts_store_that_cannot_be_read_is_a_503_not_a_404(scout, monkeypatch):
    client = scout(engine_factory=held())
    scout_ = started(client)
    workspaces = client.app.state.workspaces
    real = workspaces.reading

    def broken(ws_id: str) -> Any:
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(workspaces, "reading", broken)
    for path in (f"/api/public/runs/{scout_['id']}", f"/api/public/runs/{scout_['id']}/events",
                 f"/api/public/runs/{scout_['id']}/sources", f"/api/public/runs/{scout_['id']}/export/json"):
        answer = client.get(path)
        assert (answer.status_code, answer.json()) == (503, BUSY), path
    monkeypatch.setattr(workspaces, "reading", real)
    assert client.get(f"/api/public/runs/{scout_['id']}").status_code == 200


@pytest.mark.parametrize("method", ["sources_after", "source_counts"])
def test_a_record_that_cannot_be_read_once_its_store_is_open_is_a_503_too(scout, monkeypatch, method):
    """The sources page opens the scout's store, then reads its provenance record: a failure at the second step is
    the store's as much as one at the first, never a scout that is gone."""
    from phiuto.store import Store

    client = scout(engine_factory=held())
    scout_ = started(client)

    def broken(self: Store, *args: Any, **kwargs: Any) -> Any:
        raise sqlite3.OperationalError("database is locked")

    real = getattr(Store, method)
    monkeypatch.setattr(Store, method, broken)
    answer = client.get(f"/api/public/runs/{scout_['id']}/sources")
    assert (answer.status_code, answer.json()) == (503, BUSY)
    monkeypatch.setattr(Store, method, real)
    assert client.get(f"/api/public/runs/{scout_['id']}/sources").status_code == 200


# ── conformance-09: a removal that cannot finish ─────────────────────────────


@pytest.mark.parametrize("failure", [PermissionError(13, "Permission denied"), OSError(16, "Device or resource busy")])
def test_a_removal_that_fails_on_disk_is_a_503_and_the_retry_finishes_it(scout, monkeypatch, failure):
    client = scout(engine_factory=held(), limiter=RateLimiter(clock=FakeClock()))
    scout_ = started(client)
    rmtree, calls = failing_once(failure)
    monkeypatch.setattr(tenancy.shutil, "rmtree", rmtree)
    failed = delete(client, scout_)
    assert (failed.status_code, failed.json()) == (503, BUSY)
    assert client.app.state.control.public_run(scout_["id"]) is not None, "the handle is kept for the retry"
    # B2f review m-8: a 503 is charged to nothing, so the owner's retries through an outage cost no erase
    assert tokens_left(client, "public_erase.ip", VISITOR) == 10.0
    assert delete(client, scout_).status_code == 204 and calls == [True, True]
    assert client.app.state.control.public_run(scout_["id"]) is None
    assert tokens_left(client, "public_erase.ip", VISITOR) == 9.0


@pytest.mark.parametrize("failure", [sqlite3.OperationalError("database is locked"),
                                     ControlError("The deletion could not be recorded.")],
                         ids=["sqlite", "control"])
def test_a_removal_whose_record_cannot_be_written_is_a_503_and_the_retry_finishes_it(scout, monkeypatch, failure):
    """conformance-09: the control plane's own error (B2f review m-3) as much as SQLite's."""
    client = scout(engine_factory=held(), limiter=RateLimiter(clock=FakeClock()))
    scout_ = started(client)
    control = client.app.state.control
    real = control.remove_public_run
    failures = [failure]

    def remove(*args: Any, **kwargs: Any) -> Any:
        if failures:
            raise failures.pop()
        return real(*args, **kwargs)

    monkeypatch.setattr(control, "remove_public_run", remove)
    failed = delete(client, scout_)
    assert (failed.status_code, failed.json()) == (503, BUSY)
    assert control.public_run(scout_["id"]) is not None, "the handle is kept for the retry"
    assert delete(client, scout_).status_code == 204
    assert control.public_run(scout_["id"]) is None


def test_the_plane_maps_its_own_failures_and_says_so_in_its_contract():
    from phiuto.publicplane import PublicPlane

    doc = PublicPlane.delete.__doc__ or ""
    assert "ScoutBusy" in doc and "RunRefused" in doc
    assert issubclass(ScoutBusy, Exception) and not issubclass(ScoutBusy, LookupError)
