"""A run's ledger as server-sent events — one generator for every route that serves one (architecture plan §5
rule 8): the signed-in ``/api/runs/{id}/events`` and the public ``/api/public/runs/{token}/events``.

The framing is the one the browser's ``EventSource`` has always read: ``retry`` first, each ledger entry as an
``id:`` + ``data:`` frame, a keep-alive comment when nothing happens, and ``event: end`` with the run's terminal
status — or ``gone`` for a run that no longer exists — once it has ended and every entry is out. One response lasts
at most ``StreamTiming.max_s`` and then closes WITHOUT an end frame: the browser reconnects after the ``retry`` it
was given and resumes from ``Last-Event-ID`` (:func:`resume_from`), so a shutdown never waits on a stream for longer
than that, and every reconnect passes the route's checks again. A response that cannot say how the run ended — its
store could not be read at that moment — closes the same way, and so, on the public route, does one that has
written ``StreamTiming.max_bytes`` (B2 review streams-03, streams-06).

What differs per route is passed in: how a tick reads (``tick``), what the end says (``final_status``), what each
entry may say (``project``: ``publicview.public_event`` for a visitor) and, for a session, whether it still holds
(``still_allowed``)."""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass
from typing import Any, AsyncIterator, Awaitable, Callable

from fastapi import Request
from fastapi.responses import StreamingResponse
from starlette.types import Receive, Scope, Send

from ..store import TERMINAL
from .responses import json_text

# The public stream's clock. The signed-in route keeps its own (api/runs.py's STREAM_MAX_S, _STREAM_TICK_S and
# _SESSION_RECHECK_TICKS, which tests set) and builds its StreamTiming from them at call time, as the public route
# builds this one from these — so a test's monkeypatch reaches the stream it means.
STREAM_MAX_S = 15.0
TICK_S = 0.5
MAX_SEQ = 10 ** 11                              # far past any ledger, far inside SQLite's INTEGER
_LAST_EVENT_ID = re.compile(r"[0-9]{1,11}")     # ASCII digits only: "²".isdigit() is True, int("²") is not
_KEEP_ALIVE_TICKS = 20
# The frames one public response writes (B2 review streams-03): below the 64 KiB at which asyncio's transport stops
# taking writes (its high-water mark), so a client that never reads cannot make one of them wait — once the socket's
# buffers are full, a write that waits is a clock that is never read again, and a gauge place held for as long as the
# client likes. What is not written here goes out in the next response, after Last-Event-ID.
MAX_RESPONSE_BYTES = 48 * 1024
# ... and should a write wait all the same, how long past its life a public response is given to end before it is
# ended from outside (sse_response's deadline). So the hard bound on one public response is STREAM_MAX_S plus this,
# 20 s, not STREAM_MAX_S alone: a deadline AT the life would race the stream's own end and cut responses that were
# ending cleanly. Each response ended this way is one ERROR line from uvicorn ("ASGI callable returned without
# completing response."), which a client that stops reading can cause — bounded by public_events.ip (B2f review m-9).
WRITE_GRACE_S = 5.0

Event = dict[str, Any]


@dataclass(frozen=True)
class StreamTiming:
    max_s: float                # one response's life
    tick_s: float               # between two reads of the ledger
    recheck_ticks: int = 0      # ticks between two ``still_allowed`` checks; 0: never
    max_bytes: int = 0          # the frames one response may write; 0: no bound


def public_timing() -> StreamTiming:
    """The public stream's timing, read from this module's globals when the stream starts."""
    return StreamTiming(STREAM_MAX_S, TICK_S, max_bytes=MAX_RESPONSE_BYTES)


def public_deadline(timing: StreamTiming) -> float:
    """How long a public response may take in all, a blocked write included: its life and :data:`WRITE_GRACE_S`."""
    return timing.max_s + WRITE_GRACE_S


def sse_frame(event: Event) -> str:
    return f"id: {event['seq']}\ndata: {json_text(event, compact=False)}\n\n"


def end_frame(status: str) -> str:
    return f"event: end\ndata: {json.dumps({'status': status})}\n\n"


def resume_from(request: Request, after: int) -> int:
    """Where a (re)connecting stream starts: the later of ``?after=`` and the ``Last-Event-ID`` the browser resends
    — the one parser of that header."""
    resumed = request.headers.get("last-event-id", "").strip()
    return max(after, int(resumed)) if _LAST_EVENT_ID.fullmatch(resumed) else after


def _as_is(event: Event) -> Event:
    return event


async def event_stream(*, start: int, tick: Callable[[int], Awaitable[tuple[bool, list[Event]]]],
                       final_status: Callable[[], Awaitable[str | None]],
                       is_disconnected: Callable[[], Awaitable[bool]],
                       timing: StreamTiming, project: Callable[[Event], Event | None] = _as_is,
                       still_allowed: Callable[[], Awaitable[bool]] | None = None) -> AsyncIterator[str]:
    """The frames of one response. ``tick(seq)`` answers ``(live, entries after seq)`` — liveness read BEFORE the
    batch, so a run that ends between the two reads is caught next tick with its last entries instead of being
    closed without them. ``project`` may leave an entry out (``None``). Once the run is not live and nothing is left,
    ``final_status()`` names the end (anything not terminal is ``gone``) — or ``None``, when it cannot tell right now,
    and the response closes without an end, for the browser to ask again. A ``still_allowed`` that answers False
    ends it as ``signed_out``; ``timing.max_bytes`` of frames end it as its life does."""
    seq, idle, ticks, written = start, 0, 0, 0
    closes_at = asyncio.get_running_loop().time() + timing.max_s
    yield "retry: 1000\n\n"
    while True:
        if await is_disconnected():
            return
        live, batch = await tick(seq)
        for event in batch:
            shown = project(event)
            if shown is None:
                seq = event["seq"]
                continue
            frame = sse_frame(shown)
            size = len(frame.encode("utf-8"))
            if timing.max_bytes and written and written + size > timing.max_bytes:
                return          # no "end": the rest goes out in the next response, after the last id sent here
            seq, written = event["seq"], written + size
            yield frame
        if not live and not batch:
            status = await final_status()
            if status is None:
                return          # no "end": how it ended is asked again on the reconnect
            yield end_frame(status if status in TERMINAL else "gone")
            return
        if not live:
            continue            # it has ended: drain what is left without waiting
        ticks += 1
        if still_allowed is not None and timing.recheck_ticks and ticks % timing.recheck_ticks == 0 and \
                not await still_allowed():
            yield end_frame("signed_out")
            return
        if asyncio.get_running_loop().time() >= closes_at:
            return              # no "end": the browser reconnects and resumes after `seq`
        idle = 0 if batch else idle + 1
        if idle % _KEEP_ALIVE_TICKS == _KEEP_ALIVE_TICKS - 1:
            yield ": keep-alive\n\n"
        await asyncio.sleep(timing.tick_s)


class _EventStreamResponse(StreamingResponse):
    """A stream that gives back what it holds when the RESPONSE ends — ``on_close`` runs in a ``finally`` around the
    whole ``__call__``, not in the generator's own ``finally``: Starlette cancels the body when the client goes away,
    and can do so before the generator's first step, in which case the generator's ``finally`` never runs.

    With a ``deadline_s``, the response is also ended from outside once that long has passed (B2 review streams-03):
    the generator reads its own clock only between writes, and a write to a client that does not read can wait for
    good. The connection is then dropped — the server closes it, as it does for any response left unfinished — and
    the browser reconnects as after any other end without an end frame."""

    def __init__(self, content: AsyncIterator[str], *, on_close: Callable[[], Awaitable[None]] | None,
                 deadline_s: float | None) -> None:
        super().__init__(content, media_type="text/event-stream",
                         headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
        self._on_close, self._deadline_s = on_close, deadline_s

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        deadline = asyncio.timeout(self._deadline_s)
        try:
            async with deadline:
                await super().__call__(scope, receive, send)
        except TimeoutError:
            if not deadline.expired():
                raise
        finally:
            if self._on_close is not None:
                await self._on_close()


def sse_response(frames: AsyncIterator[str], *, on_close: Callable[[], Awaitable[None]] | None = None,
                 deadline_s: float | None = None) -> StreamingResponse:
    return _EventStreamResponse(frames, on_close=on_close, deadline_s=deadline_s)
