"""The public event stream's bounds (B2f; B2 review streams-02, streams-03, streams-06, tests-01, tests-09).

One response lives at most ``api.streams.STREAM_MAX_S`` and writes at most ``api.streams.MAX_RESPONSE_BYTES`` — both
ending WITHOUT an end frame, so the browser resumes from Last-Event-ID — and its clock holds even while a write is
blocked by a client that does not read. Its place in the live-stream gauge goes back before anything else it holds
is closed. A store that cannot be read at the stream's end is not a deleted scout: the site would forget the scout and
its delete token on an ``end gone``.

In-memory planes (the ``PublicPlane`` seam) and the ASGI app driven directly; no network."""

from __future__ import annotations

import asyncio
import hashlib
import re
import time
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from phiuto.api import streams
from phiuto.auth import RateLimiter
from phiuto.publicplane import ScoutBusy, ScoutGone
from tests.conftest import FakeClock
from tests.test_public_api import (VISITOR, FakePlane, events_text, finish, frames, scout, started,  # noqa: F401
                                   tokens_left, watch)
from tests.test_publicview import hosted_row

TOKEN = FakePlane.TOKEN


def ledger(n: int, *, padding: int = 0) -> list[dict[str, Any]]:
    return [{"seq": seq, "ts": "t", "kind": "stage", "message": "Reading the site" + " …" * padding,
             "data": {"stage": "understand"}} for seq in range(1, n + 1)]


class Plane(FakePlane):
    """A FakePlane with a say in how its reads fail and how long its scout stays live, recording the order in which a
    stream gives back what it held."""

    def __init__(self, events: list[dict[str, Any]], *, live: bool = False) -> None:
        super().__init__(hosted_row(status="done", error=None), events)
        self.live, self.closed, self.status_read, self.lookup_fails = live, [], "done", False

    async def lookup(self, token: str) -> Any:
        if self.lookup_fails:
            raise ScoutBusy()
        return await super().lookup(token)

    async def is_live(self, ref: Any) -> bool:
        return self.live

    @asynccontextmanager
    async def reader(self, ref: Any) -> AsyncIterator[Any]:
        async with super().reader(ref) as inner:
            plane = self

            class Reader:
                async def events_after(self, after_seq: int) -> list[dict]:
                    return await inner.events_after(after_seq)

                async def status(self) -> str:
                    return plane.status_read

            try:
                yield Reader()
            finally:
                self.closed.append("reader")

    async def release(self) -> None:
        self.closed.append("place")
        await super().release()


def seqs(text: str) -> list[int]:
    return [int(n) for n in re.findall(r"^id: (\d+)$", text, re.M)]


# ── tests-01: the fifteen-second life ────────────────────────────────────────


def test_a_public_stream_lasts_at_most_its_life_and_the_reconnect_resumes(scout, monkeypatch):
    monkeypatch.setattr(streams, "STREAM_MAX_S", 0.3)
    monkeypatch.setattr(streams, "TICK_S", 0.02)
    plane = Plane(ledger(3), live=True)
    client = scout(public=plane)
    began = time.monotonic()
    # a stream that ignored its life would never end: the test is bounded from outside, and fails instead of hanging
    first = client.portal.call(lambda: asyncio.wait_for(watch(client.app, f"/api/public/runs/{TOKEN}/events"), 5))
    assert time.monotonic() - began < 3, "the response ended on its own clock"
    assert first.startswith("<200>retry: 1000\n\n") and "event: end" not in first
    assert seqs(first) == [1, 2, 3]
    plane.events.append({"seq": 4, "ts": "t", "kind": "stage", "message": "", "data": {"stage": "find"}})
    plane.live = False
    second = events_text(client, TOKEN, **{"Last-Event-ID": "3"})
    assert seqs(second) == [4] and second.endswith('event: end\ndata: {"status": "done"}\n\n')
    assert plane.streams == 0


# ── streams-03: the bytes of one response, and its clock while a write is blocked ──


def test_one_response_writes_less_than_the_transports_high_water_mark_and_the_reconnect_loses_nothing(scout):
    plane = Plane(ledger(600, padding=40))
    client = scout(public=plane)
    seen: list[int] = []
    after, rounds = "0", 0
    while True:
        rounds += 1
        text = events_text(client, TOKEN, **{"Last-Event-ID": after})
        assert len(text.encode()) < 64 * 1024, len(text.encode())
        seen += seqs(text)
        if "event: end" in text:
            break
        assert rounds < 50
        after = str(seqs(text)[-1])
    assert rounds > 1, "the ledger is larger than one response"
    assert seen == list(range(1, 601)), "every entry once, in order"
    assert text.endswith('event: end\ndata: {"status": "done"}\n\n')


def test_a_frame_larger_than_the_cap_still_goes_out_alone(scout, monkeypatch):
    monkeypatch.setattr(streams, "MAX_RESPONSE_BYTES", 200)
    plane = Plane(ledger(3, padding=80))
    client = scout(public=plane)
    text = events_text(client, TOKEN)
    assert seqs(text) == [1] and "event: end" not in text, "progress, one frame at a time"


def test_the_life_of_a_response_holds_while_a_write_is_blocked(scout, monkeypatch):
    """A client that never reads: once the socket's buffers are full every write waits for it, and a clock read
    between writes is never read again. The response is ended from outside, and its place given back."""
    monkeypatch.setattr(streams, "STREAM_MAX_S", 0.2)
    monkeypatch.setattr(streams, "WRITE_GRACE_S", 0.2)
    plane = Plane(ledger(3), live=True)
    client = scout(public=plane)
    blocked = asyncio.Event()

    async def run() -> float:
        scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET",
                 "scheme": "http", "path": f"/api/public/runs/{TOKEN}/events",
                 "raw_path": f"/api/public/runs/{TOKEN}/events".encode(), "query_string": b"", "root_path": "",
                 "client": (VISITOR, 5555), "server": ("127.0.0.1", 8000), "headers": [(b"host", b"127.0.0.1:8000")]}

        async def receive() -> dict:
            await asyncio.Event().wait()
            raise AssertionError("unreachable")

        async def send(message: dict) -> None:
            if message["type"] == "http.response.body":
                blocked.set()
                await asyncio.Event().wait()            # the client never reads: this write never returns

        began = time.monotonic()
        await asyncio.wait_for(client.app(scope, receive, send), timeout=10)
        return time.monotonic() - began

    took = client.portal.call(run)
    assert blocked.is_set() and took < 3, took
    assert plane.streams == 0 and plane.closed == ["place", "reader"]


# ── streams-02: the gauge's place goes back first ────────────────────────────


def test_a_stream_gives_its_place_back_before_it_closes_its_reader(scout):
    plane = Plane(ledger(2))
    client = scout(public=plane)
    assert seqs(events_text(client, TOKEN)) == [1, 2]
    assert plane.closed == ["place", "reader"], "the place first: closing a reader can wait on a worker thread"
    plane.closed.clear()
    client.portal.call(lambda: watch(client.app, f"/api/public/runs/{TOKEN}/events", disconnect=True))
    assert plane.closed == ["place", "reader"] and plane.streams == 0


def test_a_reader_that_cannot_open_gives_the_place_back_and_answers_404(scout, monkeypatch):
    plane = Plane(ledger(2))
    client = scout(public=plane)

    @asynccontextmanager
    async def gone(ref: Any) -> AsyncIterator[Any]:
        raise ScoutGone()
        yield

    monkeypatch.setattr(plane, "reader", gone)
    answer = client.get(f"/api/public/runs/{TOKEN}/events")
    assert answer.status_code == 404 and plane.streams == 0 and plane.closed == ["place"]


# ── streams-06: an unreadable store at the end is not "gone" ─────────────────


def test_a_store_that_cannot_be_read_at_the_end_ends_the_response_without_an_end_frame(scout):
    plane = Plane(ledger(2))
    plane.status_read = ""                          # the store could not be read this time
    client = scout(public=plane)
    text = events_text(client, TOKEN)
    assert seqs(text) == [1, 2] and "event: end" not in text


def test_a_handle_that_cannot_be_looked_up_at_the_end_ends_the_response_without_an_end_frame(scout):
    plane = Plane(ledger(2))
    client = scout(public=plane)

    real_lookup = plane.lookup
    calls = {"n": 0}

    async def busy_at_the_end(token: str) -> Any:
        calls["n"] += 1
        if calls["n"] > 1:                          # the stream's own lookup passed; the one at its end fails
            raise ScoutBusy()
        return await real_lookup(token)

    plane.lookup = busy_at_the_end                  # type: ignore[method-assign]
    text = events_text(client, TOKEN)
    assert seqs(text) == [1, 2] and "event: end" not in text


def test_a_scout_deleted_since_the_stream_opened_still_ends_gone(scout):
    plane = Plane(ledger(2))
    client = scout(public=plane)
    real_lookup = plane.lookup
    calls = {"n": 0}

    async def deleted_at_the_end(token: str) -> Any:
        calls["n"] += 1
        return await real_lookup(token) if calls["n"] == 1 else None

    plane.lookup = deleted_at_the_end               # type: ignore[method-assign]
    assert events_text(client, TOKEN).endswith('event: end\ndata: {"status": "gone"}\n\n')


# ── tests-09: a full gauge refunds both stream allowances ────────────────────


def test_a_full_gauge_hands_back_both_stream_allowances(scout):
    client = scout(limiter=RateLimiter(clock=FakeClock()))
    token = started(client)["id"]
    finish(client, token)
    plane = client.app.state.public
    taken = 0
    while client.portal.call(plane.claim):
        taken += 1
    try:
        for _ in range(25):             # more than the address's twenty a minute: none of them was charged
            full = client.get(f"/api/public/runs/{token}/events")
            assert (full.status_code, full.json()["code"]) == (429, "streams_busy")
        assert tokens_left(client, "public_events.ip", VISITOR) == 20.0
        assert tokens_left(client, "public_events.run", hashlib.sha256(token.encode()).hexdigest()) == 120.0
    finally:
        for _ in range(taken):
            client.portal.call(plane.release)
    assert frames(events_text(client, token)), "a place is free again"
