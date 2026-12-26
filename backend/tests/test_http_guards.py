"""The HTTP guards against slow and parallel clients (task B1d; the security session's review of B1c, finding G1 and
its neighbours G2, G6, G7, T-01, T-06 — docs/security/internal/AUDIT-2026-09-28.md "B1c review").

What the review reproduced against the real ``python -m phiuto serve``: a request body may stall or drip for as long as
its clocks allow, each such request held one of uvicorn's ``limit_concurrency`` slots, and uvicorn answered 503 to
EVERYONE — ``/healthz`` included — before any of this package's code ran. About sixteen addresses took the service down.
The fix, tested here: at most four state-changing requests per address inside the app at once, the fifth refused 429 at
once (``middleware.IN_FLIGHT_PER_ADDRESS``); the service-wide cap moved out of uvicorn into ``Guards``, which refuses 503
fast and keeps the health probe answerable (``Hosting.limit_concurrency``, ``middleware.HEALTH_HEADROOM``); shorter body
clocks in public mode; every response that starts before its request's body was read whole closes the connection, so a
byte every few seconds cannot hold the socket past its answer; websockets refused; refusals logged at most once a
minute.

The last test drives the real uvicorn on an ephemeral port with raw dripping sockets. Every wait has a client timeout,
so a protection removed FAILS a test here rather than hanging it (T-06). Offline; every address is from the
documentation ranges."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import socket
import threading
import time
from types import SimpleNamespace

import pytest
from fastapi import Request
from starlette.testclient import TestClient

import phiuto.server as server
from phiuto.api import middleware
from phiuto.auth import RateLimiter
from phiuto.server import create_app
from tests.conftest import BASE_URL, SITE, hosted_config
from tests.test_public_mode import held, public_config, until

VISITOR, NEIGHBOUR, OTHER = "203.0.113.9", "198.51.100.7", "192.0.2.44"
CLIENT_TIMEOUT_S = 10.0          # T-06: the longest any request here may take before the test fails instead of hanging


# ── driving an app at the ASGI level ─────────────────────────────────────────


def scope_of(method: str, path: str, *, client: str = VISITOR, body_length: int | None = None,
             host: str = "127.0.0.1:8000", chunked: bool = False) -> dict:
    headers = {"host": host, "x-phiuto-request": "1", "content-type": "application/json"}
    if body_length is not None:
        headers["content-length"] = str(body_length)
    if chunked:
        headers["transfer-encoding"] = "chunked"
    return {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method, "scheme": "http",
            "path": path, "raw_path": path.encode(), "query_string": b"", "root_path": "",
            "client": (client, 50_000), "server": ("127.0.0.1", 8000),
            "headers": [(k.encode(), v.encode()) for k, v in headers.items()]}


async def drive(app, scope: dict, receive, *, timeout_s: float = CLIENT_TIMEOUT_S) -> tuple[int, dict, dict]:
    """``(status, json body, headers)``. A client timeout: a guard that is gone fails the test, never hangs it."""
    sent: list[dict] = []

    async def send(message: dict) -> None:
        sent.append(message)

    await asyncio.wait_for(app(scope, receive, send), timeout_s)
    body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    headers = {k.decode().lower(): v.decode() for k, v in sent[0].get("headers", [])}
    return sent[0]["status"], json.loads(body) if body else {}, headers


def body(*chunks: bytes, then: str = "end", every_s: float = 0.0):
    """A ``receive`` that hands over ``chunks``, then: ``end`` (the body is whole), ``never`` (waits for good) or
    ``drip`` (one byte every ``every_s``, for ever)."""
    queue = list(chunks)

    async def receive() -> dict:
        if queue:
            data = queue.pop(0)
            return {"type": "http.request", "body": data, "more_body": then != "end" or bool(queue)}
        if then == "drip":
            await asyncio.sleep(every_s)
            return {"type": "http.request", "body": b" ", "more_body": True}
        if then == "end":
            await asyncio.Event().wait()             # nothing more: the client waits for its answer
        await asyncio.Event().wait()
        raise AssertionError("unreachable")
    return receive


def no_body():
    async def receive() -> dict:
        await asyncio.Event().wait()
        raise AssertionError("unreachable")
    return receive


START = json.dumps({"website": SITE}).encode()


@pytest.fixture
def public_app(settings, serve):
    """A public server whose scouts hold their run slot until they are cancelled (no engine runs)."""
    def build(**over) -> TestClient:
        return serve(public_config(**over), settings_=settings, engine_factory=held())
    return build


# ── 1. at most four state-changing requests per address inside the app ──────


def test_a_fifth_state_changing_request_from_one_address_is_refused_at_once_without_waiting_for_its_body(
        public_app, monkeypatch):
    monkeypatch.setattr(middleware, "PUBLIC_JSON_BODY_IDLE_S", 30.0)       # the four below stay inside the app
    monkeypatch.setattr(middleware, "PUBLIC_JSON_BODY_DEADLINE_S", 30.0)
    client = public_app()
    app = client.app

    async def scenario() -> None:
        stalled = [asyncio.create_task(drive(app, scope_of("POST", "/api/public/runs", body_length=40),
                                             body(b'{"website": "nord', then="never")))
                   for _ in range(middleware.IN_FLIGHT_PER_ADDRESS)]
        await asyncio.sleep(0.2)
        assert not any(task.done() for task in stalled), "each is inside the app, reading its body"
        started = time.monotonic()
        status, answer, headers = await drive(app, scope_of("POST", "/api/public/runs", body_length=40),
                                              body(b'{"website": "nord', then="never"), timeout_s=2.0)
        assert time.monotonic() - started < 1.0, "refused at once, without waiting for its body"
        assert (status, answer["code"]) == (429, "rate_limited") and answer["detail"], answer
        assert headers["connection"] == "close" and int(headers["retry-after"]) >= 1
        assert headers["x-content-type-options"] == "nosniff", "a refusal carries the security headers"
        # the same /64 is the same address; another address, and a safe request from this one, are not counted
        ipv6 = [asyncio.create_task(drive(app, scope_of("POST", "/api/public/runs", body_length=40,
                                                        client=f"2001:db8:0:1::{n}"),
                                          body(b'{"website": "nord', then="never")))
                for n in range(1, middleware.IN_FLIGHT_PER_ADDRESS + 1)]
        await asyncio.sleep(0.2)
        refused = await drive(app, scope_of("POST", "/api/public/runs", body_length=40, client="2001:db8:0:1::ff"),
                              body(b"{}"), timeout_s=2.0)
        assert refused[0] == 429, "one /64 is one address"
        other = await drive(app, scope_of("POST", "/api/public/runs", body_length=len(START), client=NEIGHBOUR),
                            body(START))
        assert other[0] == 201, other
        assert (await drive(app, scope_of("GET", "/api/health"), no_body()))[0] == 200
        for task in stalled + ipv6:
            task.cancel()
        await asyncio.gather(*stalled, *ipv6, return_exceptions=True)
        # given back in a finally, whatever way the request ended: the address may send again
        again = await drive(app, scope_of("POST", "/api/public/runs", body_length=7), body(b'{"a": 1'))
        assert again[0] == 422, again

    client.portal.call(scenario)


def test_the_per_address_cap_holds_in_every_mode(serve, settings, monkeypatch):
    monkeypatch.setattr(middleware, "JSON_BODY_IDLE_S", 30.0)
    monkeypatch.setattr(middleware, "JSON_BODY_DEADLINE_S", 30.0)
    client = serve(hosted_config(), settings_=settings)

    async def scenario() -> None:
        stalled = [asyncio.create_task(drive(client.app, scope_of("POST", "/api/auth/login", body_length=80),
                                             body(b'{"email": "', then="never")))
                   for _ in range(middleware.IN_FLIGHT_PER_ADDRESS)]
        await asyncio.sleep(0.2)
        status, _answer, headers = await drive(client.app, scope_of("POST", "/api/auth/login", body_length=80),
                                               body(b"{}"), timeout_s=2.0)
        assert status == 429 and headers["connection"] == "close"
        for task in stalled:
            task.cancel()
        await asyncio.gather(*stalled, return_exceptions=True)

    client.portal.call(scenario)


# ── 2. the service-wide cap lives in Guards, and the health probe keeps answering ─


def _hold_route(client: TestClient) -> asyncio.Event:
    """A test route that holds its request inside the app until the returned event is set (on the app's loop)."""
    release = client.portal.call(_event)

    async def hold(request: Request) -> dict:
        await release.wait()
        return {"held": True}

    client.app.add_api_route("/api/test-hold", hold, methods=["GET"])
    return release


async def _event() -> asyncio.Event:
    return asyncio.Event()


def test_past_the_service_cap_every_request_is_refused_503_at_once_but_the_health_probe_answers(public_app):
    client = public_app(limit_concurrency=3)
    release = _hold_route(client)
    app = client.app

    async def scenario() -> None:
        holding = [asyncio.create_task(drive(app, scope_of("GET", "/api/test-hold", client=f"198.51.100.{n}"),
                                             no_body()))
                   for n in range(3)]
        await asyncio.sleep(0.2)
        for method, path, length, chunks in (("GET", "/api/health", None, ()), ("GET", "/api/test-hold", None, ()),
                                             ("POST", "/api/public/runs", len(START), (START,))):
            started = time.monotonic()
            status, answer, headers = await drive(app, scope_of(method, path, client=OTHER, body_length=length),
                                                  body(*chunks) if chunks else no_body(), timeout_s=2.0)
            assert time.monotonic() - started < 1.0, path
            assert (status, answer["code"]) == (503, "server_busy") and answer["detail"], (path, answer)
            assert headers["connection"] == "close" and int(headers["retry-after"]) >= 1, path
        health = await drive(app, scope_of("GET", "/healthz", host="10.0.0.7"), no_body(), timeout_s=2.0)
        assert health[:2] == (200, {"ok": True}), "the platform's probe is never refused for the service being busy"
        release.set()
        assert [(await task)[0] for task in holding] == [200, 200, 200]
        assert (await drive(app, scope_of("GET", "/api/health"), no_body()))[0] == 200, "the slots came back"

    client.portal.call(scenario)


def test_the_health_probe_has_a_bounded_headroom_of_its_own(public_app):
    """Exempt from the service cap, but not unbounded: a flood of /healthz (Caddy proxies it from the internet too)
    holds at most ``HEALTH_HEADROOM`` places past the cap."""
    client = public_app(limit_concurrency=3)
    release, gate = _hold_route(client), threading.Event()
    app = client.app

    def slow_ping() -> bool:
        gate.wait(CLIENT_TIMEOUT_S)
        return True

    app.state.control.ping = slow_ping

    async def scenario() -> None:
        holding = [asyncio.create_task(drive(app, scope_of("GET", "/api/test-hold", client=f"198.51.100.{n}"),
                                             no_body())) for n in range(3)]
        probes = [asyncio.create_task(drive(app, scope_of("GET", "/healthz", host="10.0.0.7"), no_body()))
                  for _ in range(middleware.HEALTH_HEADROOM)]
        await asyncio.sleep(0.3)
        status, answer, _headers = await drive(app, scope_of("GET", "/healthz", host="10.0.0.7"), no_body(),
                                               timeout_s=2.0)
        assert (status, answer["code"]) == (503, "server_busy")
        gate.set()
        release.set()
        assert {(await task)[0] for task in probes + holding} == {200}

    client.portal.call(scenario)


def test_the_reverse_proxy_cuts_a_request_body_that_has_not_arrived_in_ten_seconds():
    """The first line of G1's fix sits in front of the app: Caddy ends a body-carrying request whose body has not
    arrived whole 10 s after the request did — on every route but the hosted document upload, and never on a GET (a
    deadline there cuts the event stream over HTTP/1.1). Measured against the pinned image (the Caddyfile's comment);
    this pins the configuration that was measured."""
    import re

    from phiuto.config import BACKEND_DIR

    text = (BACKEND_DIR / "deploy" / "Caddyfile").read_text(encoding="utf-8")
    code = "\n".join(line.split("#", 1)[0] for line in text.splitlines())
    matcher = re.search(r"@request_bodies\s*\{([^}]*)\}", code)
    assert matcher, "the body-carrying requests are named"
    assert matcher.group(1).split() == ["method", "POST", "PUT", "PATCH", "DELETE", "not", "path", "/api/documents"]
    assert re.search(r"request_body\s+@request_bodies\s*\{\s*read_timeout\s+10s\s*\}", code)
    timeouts = re.search(r"timeouts\s*\{([^}]*)\}", code)
    assert timeouts and "read_body" not in timeouts.group(1), "not server-wide: that would cut the upload too"


def test_uvicorn_is_no_longer_what_caps_concurrency():
    """uvicorn's own cap answered 503 before any code of ours ran — to the health probe as well — and logged a
    WARNING per refused request. It is Guards' now (``Hosting.limit_concurrency``); __main__ passes none."""
    import inspect

    import phiuto.__main__ as cli

    assert "limit_concurrency=" not in inspect.getsource(cli._serve)


# ── 3. the body clocks: shorter in public mode ───────────────────────────────


def test_public_bodies_have_three_seconds_idle_and_eight_in_all_and_the_other_modes_keep_ten_and_thirty():
    assert (middleware.PUBLIC_JSON_BODY_IDLE_S, middleware.PUBLIC_JSON_BODY_DEADLINE_S) == (3.0, 8.0)
    assert (middleware.JSON_BODY_IDLE_S, middleware.JSON_BODY_DEADLINE_S) == (10.0, 30.0)


@pytest.mark.parametrize("mode", ["public", "hosted"])
def test_each_mode_reads_its_own_body_clock(serve, settings, monkeypatch, mode):
    monkeypatch.setattr(middleware, "PUBLIC_JSON_BODY_IDLE_S", 0.2 if mode == "public" else 30.0)
    monkeypatch.setattr(middleware, "JSON_BODY_IDLE_S", 0.2 if mode == "hosted" else 30.0)
    hosting = public_config() if mode == "public" else hosted_config()
    client = serve(hosting, settings_=settings, engine_factory=held())
    path = "/api/public/runs" if mode == "public" else "/api/auth/login"

    async def stalls():
        return await drive(client.app, scope_of("POST", path, body_length=40), body(b'{"website": "', then="never"),
                           timeout_s=5.0)

    status, answer, headers = client.portal.call(stalls)
    assert (status, answer["code"]) == (408, "request_timeout") and headers["connection"] == "close"


# ── 4. a response that starts before its body was read whole closes the connection (G2, T-01) ─


def test_a_response_that_starts_before_its_request_body_was_read_whole_closes_the_connection(public_app,
                                                                                             monkeypatch):
    """uvicorn keeps a connection open after its answer while the client is still SENDING the request's body, and
    every byte it receives restarts the keep-alive timer: an answer that did not read the body (a 404, a DELETE, a
    refusal) otherwise left a socket a byte every few seconds could hold for ever — past the 408, past
    ``timeout_keep_alive`` and past every clock (review G2, T-01). ``Connection: close`` makes uvicorn close it."""
    monkeypatch.setattr(middleware, "PUBLIC_JSON_BODY_IDLE_S", 0.2)
    client = public_app()
    app = client.app

    async def scenario() -> list[tuple[str, int, str | None]]:
        seen = []
        cases = [
            ("408: the body stopped arriving", scope_of("POST", "/api/public/runs", body_length=40),
             body(b'{"website": "nord', then="never")),
            ("413: the body grew past the cap", scope_of("POST", "/api/public/runs", chunked=True),
             body(b"x" * (server.MAX_JSON_BODY + 1), then="never")),
            ("404: no route read it", scope_of("POST", "/api/nowhere", body_length=40),
             body(b'{"website": "nord', then="never")),
            ("404: a public route that reads no body", scope_of("DELETE", f"/api/public/runs/{'a' * 32}",
                                                                body_length=40),
             body(b'{"website": "nord', then="never")),
            ("413: declared too large, refused before the app", scope_of("POST", "/api/public/runs",
                                                                         body_length=server.MAX_JSON_BODY + 1),
             body(b"{", then="never")),
            ("421: a host this server does not serve", scope_of("POST", "/api/public/runs", body_length=40,
                                                                host="evil.example"),
             body(b"{", then="never")),
            ("GET with a body nobody reads", scope_of("GET", "/api/health", body_length=40), body(b"{", then="never")),
            ("a whole body, read", scope_of("POST", "/api/public/runs", body_length=7), body(b'{"a": 1')),
            ("no body at all", scope_of("GET", "/api/health"), no_body()),
        ]
        for name, scope, receive in cases:
            status, _answer, headers = await drive(app, scope, receive, timeout_s=5.0)
            seen.append((name, status, headers.get("connection")))
        return seen

    seen = client.portal.call(scenario)
    assert seen == [
        ("408: the body stopped arriving", 408, "close"),
        ("413: the body grew past the cap", 413, "close"),
        ("404: no route read it", 404, "close"),
        ("404: a public route that reads no body", 404, "close"),
        ("413: declared too large, refused before the app", 413, "close"),
        ("421: a host this server does not serve", 421, "close"),
        ("GET with a body nobody reads", 200, "close"),
        ("a whole body, read", 422, None),
        ("no body at all", 200, None),
    ]


def test_every_refusal_before_the_app_closes_the_connection(serve, settings):
    """Guards' own refusals — even of a request that sent no body — say ``Connection: close``: the socket of a
    client that is refused has nothing more to wait for."""
    client = serve(hosted_config(), settings_=settings, limiter=RateLimiter())

    async def scenario() -> list[tuple[int, str | None]]:
        answers = []
        for scope in (scope_of("GET", "/api/runs", host="evil.example"),
                      {**scope_of("POST", "/api/auth/logout"), "headers": [(b"host", b"127.0.0.1:8000")]}):
            status, _answer, headers = await drive(client.app, scope, no_body())
            answers.append((status, headers.get("connection")))
        return answers

    assert client.portal.call(scenario) == [(421, "close"), (403, "close")]


# ── 5. non-HTTP scopes (G6) ──────────────────────────────────────────────────


def test_guards_and_the_public_vocabulary_say_the_one_body_too_large_sentence():
    """K1f: one home for the sentence — ``booking.REFUSALS`` — that Guards refuses a too-large body with."""
    from phiuto import booking

    assert middleware._BODY_TOO_LARGE is booking.REFUSALS["body_too_large"]


def _guards(**state) -> tuple[middleware.Guards, list[dict]]:
    reached: list[dict] = []

    async def inner(scope, receive, send) -> None:
        reached.append(scope)
        if scope["type"] == "http":
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b"{}"})

    guards = middleware.Guards(inner, **state)
    return guards, reached


def _stub_app(hosting) -> SimpleNamespace:
    return SimpleNamespace(state=SimpleNamespace(hosting=hosting, limiter=RateLimiter(), client_ip_header="",
                                                 allow_lan=False))


def test_a_websocket_is_closed_with_policy_violation_and_the_lifespan_passes_through():
    """No WebSocket library is installed today, so uvicorn never hands one over — but Guards passed every non-http
    scope through unguarded, and a library added later would have been reachable with no host check, no CSRF and no
    limit. It is refused here, 1008, whatever the path."""
    guards, reached = _guards()
    sent: list[dict] = []

    async def send(message: dict) -> None:
        sent.append(message)

    async def receive() -> dict:
        return {"type": "websocket.connect"}

    ws = {"type": "websocket", "path": "/api/public/runs", "headers": [], "app": _stub_app(public_config())}
    asyncio.run(guards(ws, receive, send))
    assert sent == [{"type": "websocket.close", "code": 1008}] and reached == []
    asyncio.run(guards({"type": "lifespan"}, receive, send))
    assert [s["type"] for s in reached] == ["lifespan"]


def test_a_slow_reader_of_a_large_answer_has_minutes_and_a_visitor_one():
    """A third of the four megabytes a connection may hold, at 5 kB a second, is four and a half minutes. What a visitor
    is sent is small, and every second an unread answer may take is a second it holds a place."""
    assert middleware._send_idle(hosted_config()) >= 4 * 1024 * 1024 / 3 / 5_000 > middleware._send_idle(public_config())


def test_an_answer_nobody_reads_gives_its_place_back(monkeypatch, caplog):
    """A client that sends requests and never reads fills the connection's buffer, and the next write waits for good: a
    few hundred such connections once held every place inside the app, the health probe's too."""
    monkeypatch.setattr(middleware, "SEND_IDLE_S", 0.05)
    guards, reached = _guards()
    scope = {**scope_of("GET", "/api/health"), "app": _stub_app(hosted_config())}
    held: list[int] = []

    async def send(message: dict) -> None:
        held.append(guards._in_flight)
        if message["type"] == "http.response.body":
            await asyncio.Event().wait()

    async def ask(one: dict) -> None:
        await asyncio.wait_for(guards(one, no_body(), send), 5)

    with caplog.at_level(logging.WARNING):
        asyncio.run(ask(scope))
    assert len(reached) == 1 and held == [1, 1] and guards._in_flight == 0
    assert "answer_not_read" in caplog.text and "unhandled" not in caplog.text
    asyncio.run(ask({**scope, "headers": [(b"host", b"evil.example")]}))        # a refusal nobody reads ends as well
    assert len(reached) == 1 and guards._in_flight == 0


# ── 6. refusals cannot flood the log (G7) ────────────────────────────────────


def test_five_thousand_refusals_write_a_bounded_number_of_log_lines(caplog):
    """The operator's scout ledger is the container log, which the platform rotates by size: a flood of refusals,
    each its own WARNING, rotated it away. One line when refusing starts, then at most one a minute with the counts —
    and never an address."""
    now = [1_000.0]
    guards, _reached = _guards(refusals=middleware._RefusalLog(lambda: now[0]))
    app = _stub_app(public_config())

    async def refuse(times: int) -> None:
        for n in range(times):
            scope = {**scope_of("GET", "/api/health", host="evil.example", client=f"198.51.{n % 250}.{n % 200}"),
                     "app": app}
            await drive(guards, scope, no_body())

    with caplog.at_level(logging.DEBUG):
        asyncio.run(refuse(5000))
    lines = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
    assert len(lines) == 1 and lines[0].startswith("guards refused 1 request"), lines
    now[0] += 61.0
    with caplog.at_level(logging.DEBUG):
        asyncio.run(refuse(1))
    lines = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
    assert len(lines) == 2 and lines[1].startswith("guards refused 5000 request"), lines
    assert "host_refused" in lines[1], "counted by why, so the operator can tell a flood from a misconfiguration"
    assert not any("198.51." in line for line in lines), "no address in the log"


def _warnings(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]


def test_counts_left_when_a_flood_stops_are_written_by_the_tick_and_say_when(caplog):
    """B1d review M-2: the counts were written only when a later refusal came — a flood that stopped was reported
    days later, perhaps, as "N since the previous count" with no time. ``flush`` (the server's tick, and its shutdown)
    writes them within the one-line-a-minute rule, and every line says how long ago its first and latest refusal
    were."""
    now = [1_000.0]
    refusals = middleware._RefusalLog(lambda: now[0])
    with caplog.at_level(logging.DEBUG):
        for n in range(5000):
            now[0] = 1_000.0 + n * 0.004                    # a flood of 20 s
            refusals.note("host_refused")
        assert len(_warnings(caplog)) == 1, "the first refusal's line"
        now[0] = 1_040.0
        refusals.flush()
        assert len(_warnings(caplog)) == 1, "a tick inside the minute writes nothing"
        now[0] = 1_061.0
        refusals.flush()
        refusals.flush()
    lines = _warnings(caplog)
    assert len(lines) == 2, lines
    assert lines[1].startswith("guards refused 4999 request(s), the first 61 s and the latest 41 s before this line: "
                               "host_refused 4999"), lines[1]
    now[0] = 1_062.0
    with caplog.at_level(logging.DEBUG):
        refusals.note("in_flight")
        refusals.flush()
        assert len(_warnings(caplog)) == 2, "inside the minute: counted, not written"
        refusals.flush(final=True)
    assert _warnings(caplog)[2].startswith("guards refused 1 request(s)") and "in_flight 1" in _warnings(caplog)[2]


def test_the_server_flushes_refusal_counts_on_its_tick_and_at_shutdown(settings, monkeypatch, caplog):
    """The wiring of M-2: Guards counts into ``app.state.refusals``, which the lifespan's tick flushes once a
    REFUSAL_LOG_EVERY_S and the shutdown flushes whole."""
    refused = {"host": "evil.example"}

    def counted() -> int:
        return sum(int(m.group(1)) for line in _warnings(caplog)
                   for m in [re.match(r"guards refused (\d+) request", line)] if m)

    monkeypatch.setattr(middleware, "REFUSAL_LOG_EVERY_S", 3600.0)
    with caplog.at_level(logging.DEBUG):
        with TestClient(create_app(settings, public_config())) as client:
            for _ in range(3):
                assert client.get("/api/health", headers=refused).status_code == 421
            assert counted() == 1, "the first line; two refusals still counted"
    assert counted() == 3, "the shutdown wrote what was still counted"

    caplog.clear()
    monkeypatch.setattr(middleware, "REFUSAL_LOG_EVERY_S", 0.2)
    with caplog.at_level(logging.DEBUG):
        with TestClient(create_app(settings, public_config())) as client:
            for _ in range(3):
                assert client.get("/api/health", headers=refused).status_code == 421
            deadline = time.monotonic() + 5.0
            while counted() < 3 and time.monotonic() < deadline:
                time.sleep(0.05)
            assert counted() == 3, "the tick wrote them while the server ran"


# ── 7. the real server, raw sockets, a byte at a time (G1; T-06) ─────────────


class _Raw:
    """One raw HTTP/1.1 connection to the real server, as a dripping client makes it."""

    def __init__(self, port: int, address: str) -> None:
        self.port, self.address = port, address

    async def open(self, method: str, path: str, *, declared: int | None, first: bytes = b"") -> None:
        self.reader, self.writer = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", self.port), 5)
        length = f"Content-Length: {declared}\r\n" if declared is not None else ""
        head = (f"{method} {path} HTTP/1.1\r\nHost: 127.0.0.1:8000\r\nX-Forwarded-For: {self.address}\r\n"
                f"X-Phiuto-Request: 1\r\nContent-Type: application/json\r\n{length}\r\n")
        self.writer.write(head.encode() + first)
        await self.writer.drain()

    async def drip(self, every_s: float) -> None:
        """One byte every ``every_s`` until the server stops reading — which it must."""
        try:
            while True:
                await asyncio.sleep(every_s)
                self.writer.write(b" ")
                await self.writer.drain()
        except (ConnectionError, OSError):
            return

    async def answer(self, timeout_s: float) -> tuple[int, dict[str, str], dict]:
        head = await asyncio.wait_for(self.reader.readuntil(b"\r\n\r\n"), timeout_s)
        lines = head.decode("latin-1").split("\r\n")
        status = int(lines[0].split()[1])
        headers = {k.strip().lower(): v.strip() for k, _, v in (line.partition(":") for line in lines[1:] if line)}
        raw = await asyncio.wait_for(self.reader.readexactly(int(headers.get("content-length", "0"))), timeout_s)
        return status, headers, json.loads(raw) if raw else {}

    async def closed_by_server(self, timeout_s: float) -> bool:
        """Whether the server closed the socket (EOF) within ``timeout_s`` — while this client may still be dripping."""
        try:
            return await asyncio.wait_for(self.reader.read(1), timeout_s) == b""
        except (ConnectionError, OSError):
            return True

    def close(self) -> None:
        self.writer.close()


async def _request(port: int, address: str, method: str, path: str, payload: bytes = b"") -> tuple[int, dict]:
    raw = _Raw(port, address)
    await raw.open(method, path, declared=len(payload) if method != "GET" else None, first=payload)
    try:
        status, _headers, answer = await raw.answer(5.0)
    finally:
        raw.close()
    return status, answer


def test_dripping_sockets_on_the_real_server_cannot_take_the_service_or_its_health_probe_down(settings, monkeypatch,
                                                                                             caplog):
    """The review's reproduction, against uvicorn itself on an ephemeral port, the client address carried the way
    Caddy carries it (``X-Forwarded-For`` from a trusted peer). One address opens the per-address cap + 5 connections
    and drips each body a byte at a time: four get in and are cut by the body clock — answered 408 and CLOSED while
    still dripping — and the other five are refused 429 at once and closed. Meanwhile another address's start is
    served and the health probe answers. Then ten addresses fill the service cap: the eleventh is refused 503 at once,
    the health probe still answers, and once the clocks have cut the ten the eleventh gets in."""
    import uvicorn

    monkeypatch.setattr(middleware, "PUBLIC_JSON_BODY_IDLE_S", 0.6)
    monkeypatch.setattr(middleware, "PUBLIC_JSON_BODY_DEADLINE_S", 1.5)
    app = create_app(settings, public_config(limit_concurrency=10))
    app.state.client_ip_header, app.state.engine_factory = "", held()
    cap, extra = middleware.IN_FLIGHT_PER_ADDRESS, 5

    async def scenario() -> None:
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        config = uvicorn.Config(app, log_config=None, proxy_headers=True, forwarded_allow_ips="127.0.0.1",
                                timeout_keep_alive=5, access_log=False, lifespan="on", workers=1)
        served = uvicorn.Server(config)
        serving = asyncio.create_task(served.serve(sockets=[listener]))
        await until(lambda: served.started, "the server listening")
        drips: list[asyncio.Task[None]] = []
        try:
            # one address: the cap gets in, the rest are refused at once
            admitted = [_Raw(port, VISITOR) for _ in range(cap)]
            for raw in admitted:
                await raw.open("POST", "/api/public/runs", declared=200, first=b'{"website": "')
                drips.append(asyncio.create_task(raw.drip(0.2)))
            await asyncio.sleep(0.3)
            opened = time.monotonic()
            for _ in range(extra):
                raw = _Raw(port, VISITOR)
                await raw.open("POST", "/api/public/runs", declared=200, first=b'{"website": "')
                drips.append(asyncio.create_task(raw.drip(0.2)))
                status, headers, answer = await raw.answer(2.0)
                assert (status, answer["code"], headers["connection"]) == (429, "rate_limited", "close")
                assert await raw.closed_by_server(2.0), "refused, and the socket closed under the dripping client"
            assert time.monotonic() - opened < 1.2, "each refused at once, never after its body"
            # meanwhile: another address is served, and so is the health probe
            assert (await _request(port, NEIGHBOUR, "POST", "/api/public/runs", START))[0] == 201
            assert await _request(port, OTHER, "GET", "/healthz") == (200, {"ok": True})
            for raw in admitted:
                status, headers, answer = await raw.answer(5.0)
                assert (status, answer["code"], headers["connection"]) == (408, "request_timeout", "close")
                assert await raw.closed_by_server(2.0), "the body clock closed the dripping socket"

            # ten addresses fill the service cap; the eleventh is refused fast, the probe still answers
            filling = [_Raw(port, f"198.51.100.{n}") for n in range(10)]
            for raw in filling:
                await raw.open("POST", "/api/public/runs", declared=200, first=b'{"website": "')
                drips.append(asyncio.create_task(raw.drip(0.2)))
            await asyncio.sleep(0.3)
            started = time.monotonic()
            status, answer = await _request(port, OTHER, "POST", "/api/public/runs", START)
            assert (status, answer["code"]) == (503, "server_busy") and time.monotonic() - started < 1.0
            assert await _request(port, OTHER, "GET", "/healthz") == (200, {"ok": True})
            for raw in filling:
                assert (await raw.answer(5.0))[0] == 408 and await raw.closed_by_server(2.0)
            assert (await _request(port, OTHER, "POST", "/api/public/runs", START))[0] == 201, "the slots came back"
        finally:
            for task in drips:
                task.cancel()
            await asyncio.gather(*drips, return_exceptions=True)
            served.should_exit = True
            await asyncio.wait_for(serving, 30)

    with caplog.at_level(logging.WARNING):
        asyncio.run(scenario())
    messages = [r.getMessage() for r in caplog.records]
    assert not any("Exceeded concurrency limit" in m for m in messages), "uvicorn no longer caps, nor logs per request"
    counted = [m for m in messages if m.startswith("guards refused")]
    # one line when refusing started, saying why; every later refusal counted and written once, at the server's
    # shutdown (B1d review M-2: the test ends inside the minute, before the tick)
    assert len(counted) == 2 and counted[0].startswith("guards refused 1 request(s)") and "in_flight 1" in counted[0]
    assert "guards refused 5 request(s)" in counted[1] and "in_flight 4, server_busy 1" in counted[1], counted
