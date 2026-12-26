"""The guards every request meets first (spec §5.2; moved verbatim from ``server.py``, WP23): body cap and body clock →
peer (local mode) → host → CSRF → rate limit → a place inside the app → the route, with the security headers on whatever
comes back — a pure ASGI middleware, so an event stream is never buffered. ``Guards`` reads the deployment from the app
(``scope["app"].state``: it is the one layer that runs before a route exists). Its unhandled-error line and its refusal
counts are logged as ``phiuto.server`` (the operator's alerts and two tests name that logger)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import time
import traceback
from collections import Counter
from collections.abc import Callable
from typing import Any

from fastapi import Request
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .. import auth, booking
from ..auth import SAFE_METHODS
from ..hosting import Hosting
from .errors import Problem
from .responses import JSONResponse

log = logging.getLogger("phiuto.server")

MAX_JSON_BODY = 1024 * 1024             # every body but an upload; an upload has its own streamed cap
# ... and its clock (HANDOFF §6 "Streams and bodies"): a body with no Content-Length, or one that drips, only met the
# byte cap, so one slow client held a connection and a request task for as long as it liked. A body that sends
# nothing for JSON_BODY_IDLE_S, or is not whole JSON_BODY_DEADLINE_S after it was first asked for, is refused 408.
# An upload keeps its own clock (UPLOAD_IDLE_S and after).
JSON_BODY_IDLE_S = 10.0
JSON_BODY_DEADLINE_S = 30.0
# What leaves has a clock too. A client that stops reading its answer makes the next write wait for good, and the request
# keeps its place inside the app, and whatever else it holds, for as long as the connection is open. A write that is not
# taken within SEND_IDLE_S is given up. The system takes up to some megabytes ahead of the client and the next write once
# about a third of them has gone, so what is timed is that third: a client that reads 5 kB a second keeps its download.
# The place is free then; the socket is the server's, which closes it once its buffer is read or the client is gone.
SEND_IDLE_S = 300.0
# Public mode reads no body larger than a website address (well under 2 KB) and takes no upload, so its clock is
# shorter: every second a dripping body may take is a second it holds a place (audit B1c review, G1).
PUBLIC_JSON_BODY_IDLE_S = 3.0
PUBLIC_JSON_BODY_DEADLINE_S = 8.0
PUBLIC_SEND_IDLE_S = 60.0               # nor does it send megabytes
# Places inside the app, every mode (audit G1). Per address — its /64 for IPv6, as every per-address limit
# (auth.ip_bucket) — at most IN_FLIGHT_PER_ADDRESS state-changing requests at once: past them the request is refused
# 429 at once, before anything reads its body, so one address cannot hold the service's places with slow bodies. The
# service as a whole holds at most Hosting.limit_concurrency requests of any kind; past it, 503 at once. That cap was
# uvicorn's, which refused before any code of ours ran — the platform's health probe included — and logged a WARNING
# per refusal; here the probe keeps HEALTH_HEADROOM places of its own beyond it (bounded: Caddy proxies /healthz from
# the internet too).
IN_FLIGHT_PER_ADDRESS = 4
IN_FLIGHT_RETRY_S = 5
HEALTH_HEADROOM = 16
BUSY_RETRY_S = 5
_HEALTH_PATH = "/healthz"
# Guards' refusals are logged as counts, one line when refusing starts and at most one a REFUSAL_LOG_EVERY_S after
# (audit G7): the scout ledger is the container log, which the platform rotates by size, so a line per refused request
# let a flood rotate the operator's record away. Never an address.
REFUSAL_LOG_EVERY_S = 60.0
_UPLOAD_PATH = "/api/documents"
_BODY_TOO_LARGE = booking.REFUSALS["body_too_large"]     # the one sentence, in the public vocabulary (K1 review M-4)
_BODY_TOO_SLOW = "The request stopped arriving before it was complete, so it was not read. Send it again."
_IN_FLIGHT = ("Too many requests from this address are still being answered. Wait for them to finish, then try "
              "again.")
_BUSY = "Phiuto is answering as many requests as it can right now. Try again in a few seconds."
_INTERNAL = "Phiuto hit an internal error while answering. Try again; if it keeps happening, tell us."
_PEER_REFUSED = ("This Phiuto runs in local mode, which has no sign-in and answers this machine only. PHIUTO_ALLOW_LAN=1 "
                 "is for a container whose published port you open from its own host, at a loopback address such as "
                 "http://localhost:8000. To use Phiuto from another device, run it in hosted mode (DEPLOY.md) or through "
                 "a tunnel that has its own sign-in.")


# ── the guards (spec §5.2) ───────────────────────────────────────────────────


class _NotRead(Exception):
    """The client has stopped reading its answer (``SEND_IDLE_S``)."""


class _Body:
    """What Guards knows of a request's body: whether the client said it sends one (``Content-Length`` above 0, or
    chunked), and whether the app has read all of it yet. The one reader of a request's body messages, so an answer
    can tell whether it starts before that body was read whole (``unread``)."""

    def __init__(self, headers: Any) -> None:
        declared = headers.get("content-length", "")
        self.expected = "transfer-encoding" in headers or (declared.isdigit() and int(declared) > 0)
        self.whole = False

    @property
    def unread(self) -> bool:
        return self.expected and not self.whole

    def reader(self, receive: Receive, clock: tuple[float, float] | None) -> Receive:
        """``receive`` as the app gets it. With ``clock`` — ``(idle, total)`` seconds, a JSON body's — the body is
        also capped at MAX_JSON_BODY as it arrives (a body without Content-Length is counted), and one that stalls
        or drips is refused 408, both counted from the first time the route asks for it. Once the body is whole the
        next message is the client going away, which may rightly take as long as the answer: it is not timed."""
        seen, deadline = 0, None

        async def read() -> Message:
            nonlocal seen, deadline
            if self.whole:
                return await receive()
            if clock is None:
                message = await receive()
            else:
                loop = asyncio.get_running_loop()
                if deadline is None:
                    deadline = loop.time() + clock[1]
                try:
                    async with asyncio.timeout_at(min(loop.time() + clock[0], deadline)):
                        message = await receive()
                except TimeoutError:
                    raise Problem(408, _BODY_TOO_SLOW, code="request_timeout") from None
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if clock is not None and seen > MAX_JSON_BODY:
                    raise Problem(413, _BODY_TOO_LARGE, code="body_too_large")
                self.whole = not message.get("more_body", False)
            else:
                self.whole = True                   # http.disconnect: nothing more will arrive
            return message

        return read


def _body_clock(hosting: Hosting) -> tuple[float, float]:
    """``(idle, total)`` for a JSON body on this server, read when the request arrives."""
    if hosting.public:
        return PUBLIC_JSON_BODY_IDLE_S, PUBLIC_JSON_BODY_DEADLINE_S
    return JSON_BODY_IDLE_S, JSON_BODY_DEADLINE_S


def _send_idle(hosting: Hosting) -> float:
    return PUBLIC_SEND_IDLE_S if hosting.public else SEND_IDLE_S


class _RefusalLog:
    """Guards' refusals, counted by code and logged as ONE line when refusing starts and at most one every
    REFUSAL_LOG_EVERY_S after, with what was refused since and when (audit G7). A code and a count, never an address.

    What is still counted when refusing stops is written by :meth:`flush` — the server's tick (:func:`refusal_ticks`)
    and its shutdown — so a flood that ended is reported within two REFUSAL_LOG_EVERY_S, not by the next refusal,
    whenever that comes, in a line that could not say when the flood was (B1d review M-2)."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._counts: Counter[str] = Counter()
        self._last = float("-inf")                  # when the last line was written
        self._first = self._latest = 0.0            # when the first and the latest refusal still counted arrived

    def note(self, code: str) -> None:
        now = self._clock()
        if not self._counts:
            self._first = now
        self._counts[code] += 1
        self._latest = now
        if now - self._last >= REFUSAL_LOG_EVERY_S:
            self._write(now)

    def flush(self, *, final: bool = False) -> None:
        """Writes what is still counted, within the one-line-a-REFUSAL_LOG_EVERY_S rule — or, ``final``, now."""
        now = self._clock()
        if self._counts and (final or now - self._last >= REFUSAL_LOG_EVERY_S):
            self._write(now)

    def _write(self, now: float) -> None:
        log.warning("guards refused %d request(s), the first %.0f s and the latest %.0f s before this line: %s "
                    "(counted, at most one line every %g s)", sum(self._counts.values()), now - self._first,
                    now - self._latest,
                    ", ".join(f"{code} {count}" for code, count in sorted(self._counts.items())), REFUSAL_LOG_EVERY_S)
        self._counts.clear()
        self._last = now


class Guards:
    """Body cap → peer (local mode) → host → CSRF → rate limit → a place inside the app → the app; security headers
    on whatever comes back. The deployment is read from the app (``app.state.hosting``), the one copy every route
    reads too. In public mode ``CORSMiddleware`` sits OUTSIDE this (``create_app``), so each refusal here — and the
    500 — still carries the site's CORS headers, and a preflight is answered before it gets here.

    Against slow and parallel clients (audit, B1c review): at most IN_FLIGHT_PER_ADDRESS state-changing requests of
    one address and Hosting.limit_concurrency requests in all are inside the app at once, each extra one refused at
    once (G1) — the health probe keeps HEALTH_HEADROOM places of its own. Every refusal here, and every answer that
    starts before its request's body was read whole, says ``Connection: close`` (G2, T-01): uvicorn keeps a
    connection open after its answer while the client is still sending the body, and every byte it receives restarts
    the keep-alive timer — so a 404, a DELETE or a 408 that did not read the body left a socket that a byte every few
    seconds held for ever. A websocket is refused with 1008 whatever its path — no library for one is installed, and
    one added later must not be reached unguarded (G6); the lifespan passes through."""

    def __init__(self, app: ASGIApp, *, refusals: _RefusalLog | None = None) -> None:
        self.app = app
        self._in_flight = 0                                 # requests inside the app right now, every path
        self._by_address: Counter[str] = Counter()          # state-changing requests inside the app, per address
        # create_app hands in app.state.refusals, the one the lifespan's tick flushes
        self._refusals = refusals if refusals is not None else _RefusalLog()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            await self.app(scope, receive, send)
            return
        if scope["type"] != "http":
            if scope["type"] == "websocket":
                await send({"type": "websocket.close", "code": 1008})
            return
        state = scope["app"].state
        hosting: Hosting = state.hosting
        request = Request(scope)
        path, method = str(scope["path"]), str(scope["method"]).upper()
        security = auth.security_headers(hosting, path)
        body = _Body(request.headers)
        started = False

        async def guarded_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                headers = MutableHeaders(scope=message)
                for name, value in security.items():
                    # a response's own policy is kept: the only one that sets it is the public HTML export's
                    # sandbox (api/exports.py), which is stricter than the default
                    if name == "Content-Security-Policy" and name in headers:
                        continue
                    headers[name] = value
                if body.unread:
                    headers["Connection"] = "close"
            try:
                async with asyncio.timeout(_send_idle(hosting)):
                    await send(message)
            except TimeoutError:
                raise _NotRead from None

        async def answer(status: int, message: str, code: str, headers: dict[str, str] | None = None) -> None:
            response = JSONResponse({"detail": message, "code": code}, status_code=status,
                                    headers={**(headers or {}), "Connection": "close"})
            with contextlib.suppress(_NotRead):
                await response(scope, receive, guarded_send)

        async def refuse(status: int, message: str, code: str, headers: dict[str, str] | None = None, *,
                         counted_as: str = "") -> None:
            self._refusals.note(counted_as or code)
            await answer(status, message, code, headers)

        # 1. the body cap and the body's clock. An upload is streamed by its own route under its own, larger cap
        #    and its own clock.
        json_body = method not in SAFE_METHODS and not (method == "PUT" and path == _UPLOAD_PATH)
        if json_body:
            declared = request.headers.get("content-length", "")
            if declared.isdigit() and int(declared) > MAX_JSON_BODY:
                await refuse(413, _BODY_TOO_LARGE, "body_too_large")
                return
        read = body.reader(receive, _body_clock(hosting) if json_body else None)

        # 2. who is asking. Local mode answers THIS machine only: the Host check below stops a browser
        #    being turned against it (DNS rebinding), but a Host header is whatever any other client
        #    writes — and the image serves local mode on 0.0.0.0. So the peer itself must be loopback,
        #    unless the operator opted in (PHIUTO_ALLOW_LAN=1, which drops this check only: the Host and
        #    Origin below stay loopback names). Not the operator's client-address
        #    header: that is a header, and in local mode anyone may send it. An internet-facing server
        #    (hosted or public) is meant for peers on the internet.
        if not hosting.internet_facing and not getattr(state, "allow_lan", False) and \
                not auth.peer_is_local(request.client.host if request.client else None):
            await refuse(403, _PEER_REFUSED, "peer_refused")
            return
        # 3. the host: DNS rebinding locally, anything but our own names when hosted. A platform's
        #    health check arrives with an IP for a Host, so /healthz is exempt — and says nothing.
        health = path == _HEALTH_PATH
        if not health and not auth.host_allowed(request.headers.get("host"), hosting):
            await refuse(421, "This address is not served here.", "host_refused")
            return
        # 4. CSRF
        problem = auth.csrf_problem(method, request.headers, hosting)
        if problem:
            await refuse(403, problem, "csrf_refused")
            return
        # 5. the everything-else limit, per client address
        ip = auth.client_ip(request, state.client_ip_header)
        if not health:
            limit, per = auth.rate_limit("default.ip")
            allowed, retry = state.limiter.allow("default.ip", ip, limit=limit, per_seconds=per)
            if not allowed:
                refusal = auth.rate_limited(retry)
                await refuse(429, str(refusal.detail), "rate_limited", dict(refusal.headers or {}))
                return
        # 6. a place inside the app: the service's, then — for a request that changes something — the address's
        if self._in_flight >= hosting.limit_concurrency + (HEALTH_HEADROOM if health else 0):
            await refuse(503, _BUSY, "server_busy", {"Retry-After": str(BUSY_RETRY_S)})
            return
        address = auth.ip_bucket(ip) if method not in SAFE_METHODS else None
        if address is not None and self._by_address[address] >= IN_FLIGHT_PER_ADDRESS:
            # the client's code is the rate limit's (the site says one thing for every 429); the log tells them apart
            await refuse(429, _IN_FLIGHT, "rate_limited", {"Retry-After": str(IN_FLIGHT_RETRY_S)},
                         counted_as="in_flight")
            return
        self._in_flight += 1
        if address is not None:
            self._by_address[address] += 1
        try:
            await self.app(scope, read, guarded_send)
        except _NotRead:        # the answer stays unfinished
            self._refusals.note("answer_not_read")
        except Exception as exc:  # noqa: BLE001 — the client gets a sentence and the headers, never a traceback
            # The type and WHERE, never the exception's text: a validation error quotes the value it
            # refused (a prospect's name from a stored row, say), and stdout goes to a log service that
            # neither erasure nor retention reaches. The frames name files and lines, not values. WHERE is
            # the route's template, never the path a request carried (_where).
            log.error("unhandled %s serving %s %s\n%s", type(exc).__name__, _escaped(method), _where(scope),
                      "".join(traceback.format_tb(exc.__traceback__)).rstrip())
            if started:
                raise
            await answer(500, _INTERNAL, "internal_error")
        finally:
            # given back however the request ended — answered, failed, or cancelled by a client that went away
            self._in_flight -= 1
            if address is not None:
                self._by_address[address] -= 1
                if not self._by_address[address]:
                    del self._by_address[address]


# A path that reached no route is logged with these segments masked: a run's id, and anything as long as a token.
_RUN_SEGMENT = re.compile(r"(/runs/)[^/]+")
_TOKEN_SEGMENT = re.compile(r"(?<=/)[A-Za-z0-9_-]{16,}(?=/|$)")


def _escaped(text: str) -> str:
    """Anything from a request, made safe for one log line: every control character (a ``%0A`` in a path arrives
    decoded, and would start a forged line of its own) and every non-ASCII one written as its escape."""
    return text.encode("unicode_escape").decode("ascii")


def _where(scope: Scope) -> str:
    """What the unhandled-exception line says about WHERE (HANDOFF §3.2(6)): the matched route's template —
    ``/api/public/runs/{token}``, never the share token a visitor's link carried in that place — or, for a request
    no route took (a mounted app, a middleware), its path with every run segment and every token-long segment
    masked. Escaped either way (:func:`_escaped`)."""
    template = getattr(scope.get("route"), "path", None)
    if isinstance(template, str) and template:
        return _escaped(template)
    masked = _RUN_SEGMENT.sub(r"\1:id", str(scope.get("path", "")))
    return _escaped(_TOKEN_SEGMENT.sub(":id", masked))


async def refusal_ticks(refusals: _RefusalLog) -> None:
    """Once a REFUSAL_LOG_EVERY_S, what Guards still counts is written (B1d review M-2): a line was written only when
    a refusal arrived, so a flood that stopped waited for the next one — days, perhaps."""
    while True:
        await asyncio.sleep(REFUSAL_LOG_EVERY_S)
        refusals.flush()
