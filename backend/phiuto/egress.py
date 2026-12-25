"""The fetchers' egress: a local proxy that connects only to the address it vetted.

Why it exists. The gateway checks a URL by resolving its host (``Gateway._check_url``) and the browser's
route guard does the same (``scraping.is_public_network_target``). Then curl_cffi and Chromium resolve the
name AGAIN, on their own, and connect to whatever that second answer says. A host whose DNS answers a
public address to the check and ``169.254.169.254`` (or ``10.0.0.5``, or ``::1``) to the connection — DNS
rebinding — walks past both checks. Neither library can be handed the address we checked: Scrapling builds
its own curl session, and Chromium resolves inside the browser. Both speak to an HTTP proxy, though, and an
HTTP proxy receives the host NAME. So this module is that proxy: it resolves once, requires every answer to
pass the policy, and opens the TCP connection to exactly the address it vetted. The lookup that decides and
the lookup that connects are the same lookup. (It also closes the door a parser difference would open: the
host it connects to is the host the client's own parser found, not the one ``urlparse`` did.)

What it carries (one proxy per ``Scraper``, so per run; 127.0.0.1, an ephemeral port, started on first use):

* ``CONNECT host:port`` — https, and anything else a client tunnels: policy, then a raw two-way pipe. TLS stays
  end to end, so certificates are still checked against the host name, not the address.
* absolute-form plain HTTP (``GET http://host/path HTTP/1.1``): policy, then the request is re-sent in origin
  form with a ``Host`` of the proxy's own making and ``Connection: close``, and every response head is rewritten
  to ``Connection: close`` so a client never reuses a connection that is already piped to one host for a request
  to another. Heads are parsed strictly and written back canonically: a line ending the client's parser would see
  and this one would not is refused, not guessed at.

The policy is the caller's (``policy(ip, port) -> bool``), asked for EVERY resolved address: a name with one
private answer among public ones is refused, like the gateway does. Everything the proxy itself says — a refusal,
"busy", any error — carries ``X-Phiuto-Egress: <nonce> <kind>``, where the nonce is a secret of this proxy: an
origin cannot forge it, in a head it writes or inside a tunnel, and :meth:`EgressProxy.verdict` reads it. A refusal
is also counted per host and port (:meth:`EgressProxy.refusals`), so a caller can report ``gateway_refused`` for an
https connection that failed rather than a network error. Nothing here knows about URLs beyond host and port, logs
more than the first refusal of a host, or keeps a byte of what it carries.
"""

from __future__ import annotations

import asyncio
import contextlib
import hmac
import ipaddress
import logging
import re
import secrets
from collections.abc import Awaitable, Callable
from urllib.parse import urlsplit

from .resolve import Resolver

log = logging.getLogger("phiuto.egress")

Resolve = Callable[[str, int], Awaitable[list[str]]]
AddressPolicy = Callable[[str, int], Awaitable[bool]]

REFUSED_HEADER = "X-Phiuto-Egress"
_HEAD_MAX = 16 * 1024            # a request head longer than this is not one we carry
_RESPONSE_HEAD_MAX = 64 * 1024
_HEAD_TIMEOUT_S = 10.0           # a client that has not sent its head by now is not a browser mid-page
_RESOLVE_TIMEOUT_S = 8.0
_OPEN_TIMEOUT_S = 12.0           # resolving and connecting, together: a name with many dead addresses cannot pin a slot
_CONNECT_TIMEOUT_S = 5.0         # one address
_CONNECT_ATTEMPTS = 3
_IDLE_TIMEOUT_S = 30.0           # no byte either way, for this long, ends the connection
_CLIENT_GONE_GRACE_S = 5.0       # …and once the client has stopped sending, the other side may go silent this long
_LIFETIME_S = 180.0              # nothing a page needs takes longer than this
_MAX_CONNECTIONS = 64            # one run's browser and fetcher; a page that opens more waits for a retry
_REFUSALS_MAX = 1024             # hosts remembered as refused: a page can name as many as it likes
_MAX_DOWNSTREAM_BYTES = 128 * 1024 * 1024   # what one connection may bring back: a page's resources are text and images
_CLOSE_WAIT_S = 3.0              # ``aclose`` waits this long for the last transports to go
_CHUNK = 64 * 1024
_TOKEN = re.compile(rb"[!#$%&'*+.^_`|~0-9A-Za-z-]+")
_HOSTNAME = re.compile(r"[a-z0-9._-]+|[0-9a-f:.]+")       # a name (after IDNA), or an address literal
_STATUS_LINE = re.compile(rb"HTTP/1\.[01] [0-9]{3}(?: [^\x00]*)?")
# Hop-by-hop headers (RFC 9110 §7.6.1) and the proxy's own: never forwarded. ``upgrade`` too — a WebSocket or
# h2c upgrade over plain HTTP would turn a checked request into an unchecked tunnel. ``host`` is not the client's
# to say: the proxy writes the one the request's target names, so a Host that disagrees with the target — or a
# second one — cannot steer a shared front end to another site.
_DROPPED_FROM_REQUEST = frozenset({"connection", "keep-alive", "proxy-connection", "proxy-authorization", "te",
                                   "trailer", "upgrade", "host"})
# A response keeps its framing untouched (Transfer-Encoding, Trailer): the body is piped as the server sent it.
# The refusal marker is the proxy's own word, so an origin's copy of it is dropped as well.
_DROPPED_FROM_RESPONSE = frozenset({"connection", "keep-alive", "proxy-connection", "proxy-authenticate",
                                    REFUSED_HEADER.lower()})


class _Refused(Exception):
    """An answer the proxy gives itself. ``kind`` is what the marker says: refused (the policy), busy, bad (the
    request is not one it carries), unreachable (nobody took the connection), error (it could not carry it)."""

    def __init__(self, status: int, reason: str, *, policy: bool = False, unreachable: bool = False) -> None:
        super().__init__(reason)
        self.status, self.reason, self.policy, self.unreachable = status, reason, policy, unreachable

    @property
    def kind(self) -> str:
        if self.policy or self.unreachable:
            return "refused" if self.policy else "unreachable"
        return "busy" if self.status == 503 else "bad" if self.status < 500 else "error"


def _canonical_host(host: str) -> str:
    """One spelling of a host for keys: lower case, no brackets or trailing dot, IDNA (A-labels)."""
    host = host.strip().lower().rstrip(".").strip("[]")
    try:
        return host.encode("idna").decode("ascii")
    except UnicodeError:
        return host


def _host_port(target: str, *, default_port: int | None) -> tuple[str, int]:
    """``host:port`` or ``[v6]:port`` from a request target; the port is required unless a default is given."""
    if target.startswith("["):
        end = target.find("]")
        if end < 0:
            raise _Refused(400, "malformed host")
        host, rest = target[1:end], target[end + 1:]
        port_text = rest[1:] if rest.startswith(":") else ""
        if rest and not rest.startswith(":"):
            raise _Refused(400, "malformed host")
    else:
        host, sep, port_text = target.rpartition(":")
        if not sep:
            host, port_text = target, ""
    if not port_text:
        if default_port is None:
            raise _Refused(400, "no port")
        return _valid_host(host), default_port
    if not (port_text.isascii() and port_text.isdecimal() and len(port_text) <= 5) or not 0 < int(port_text) < 65536:
        raise _Refused(400, "bad port")
    return _valid_host(host), int(port_text)


def _valid_host(host: str) -> str:
    host = host.strip().lower().rstrip(".")
    if not host or len(host) > 253 or any(c.isspace() or c in "/\\@?#%" for c in host):
        raise _Refused(400, "malformed host")
    try:
        ascii_host = host.encode("idna").decode("ascii")
    except UnicodeError as exc:                 # a label of 64 characters or more, an empty label
        raise _Refused(400, "malformed host") from exc
    if not _HOSTNAME.fullmatch(ascii_host):     # no control character reaches a log line, whatever else a name may be
        raise _Refused(400, "malformed host")
    return ascii_host


def _split_head(head: bytes, *, bad: int) -> tuple[bytes, list[tuple[str, bytes]]]:
    """The first line and ``(lower-cased name, raw line)`` of each header of a head read up to CRLF CRLF. The line
    ending a client's parser accepts is the one this one does: a bare LF or CR inside a line — how a header is
    smuggled past a filter that saw one line — a NUL, folding, or a name that is not a token is refused (``bad`` is
    the status: 400 for a request, 502 for a response)."""
    lines = head[:-4].split(b"\r\n") if head.endswith(b"\r\n\r\n") else head.split(b"\r\n")
    for line in lines:
        if b"\n" in line or b"\r" in line or b"\x00" in line:
            raise _Refused(bad, "malformed head")
    first, headers = lines[0], []
    for line in lines[1:]:
        if line[:1] in (b" ", b"\t"):           # obsolete line folding (RFC 9112 §5.2): refused rather than guessed at
            raise _Refused(bad, "folded header")
        name, colon, _value = line.partition(b":")
        if not colon or not _TOKEN.fullmatch(name):
            raise _Refused(bad, "malformed header")
        headers.append((name.decode("ascii").lower(), line))
    return first, headers


def _rewrite(first: bytes, headers: list[tuple[str, bytes]], drop: frozenset[str], extra: tuple[bytes, ...] = ()) -> bytes:
    kept = [line for name, line in headers if name not in drop]
    return b"\r\n".join([first, *kept, *extra, b"Connection: close"]) + b"\r\n\r\n"


def _drop(writer: asyncio.StreamWriter) -> None:
    """End a connection. ``close()`` waits for what is still unsent, and an origin that stopped reading never lets it
    go: the socket stays ESTABLISHED, in this long-lived process, for as long as the origin likes. What is unsent when
    a connection ends is unwanted, so it is aborted."""
    with contextlib.suppress(Exception):
        transport = writer.transport
        if transport.get_write_buffer_size():
            transport.abort()
        else:
            writer.close()


class _Activity:
    """When a connection last moved a byte either way, and whether a response head has gone out."""

    def __init__(self) -> None:
        self.last = asyncio.get_running_loop().time()
        self.wrote_head = False

    def touch(self) -> None:
        self.last = asyncio.get_running_loop().time()


class EgressProxy:
    """One run's pinning proxy. :meth:`start` returns its URL; :meth:`aclose` ends it and every connection."""

    def __init__(self, policy: AddressPolicy, *, resolver: Resolve | None = None,
                 max_connections: int = _MAX_CONNECTIONS) -> None:
        self._policy = policy
        self._resolver: Resolve = resolver or Resolver().addresses
        self._max = max_connections
        self._server: asyncio.AbstractServer | None = None
        self._tasks: set[asyncio.Task[None]] = set()
        self._writers: set[asyncio.StreamWriter] = set()      # every connection it holds, either side: aclose ends them
        self._refusals: dict[tuple[str, int], int] = {}
        self._nonce = secrets.token_hex(16)
        self._url = ""
        self._closed = False
        self._start_lock = asyncio.Lock()
        self._busy = 0

    @property
    def url(self) -> str:
        """``http://127.0.0.1:<port>`` once started, ``""`` before."""
        return self._url

    def verdict(self, marker: str) -> str:
        """What the proxy itself said in a response's ``X-Phiuto-Egress`` value — a :class:`_Refused` ``kind`` — or
        ``""`` when the value is not this proxy's (an origin's, or absent)."""
        nonce, _, kind = (marker or "").strip().partition(" ")
        return kind if hmac.compare_digest(nonce.encode("utf-8", "replace"), self._nonce.encode()) else ""

    def refusals(self, host: str, port: int) -> int:
        """How many connections to ``host:port`` the policy has refused during this run."""
        return self._refusals.get((_canonical_host(host), port), 0)

    def refused(self, host: str, port: int) -> bool:
        return self.refusals(host, port) > 0

    def _mark(self, kind: str) -> bytes:
        return f"{REFUSED_HEADER}: {self._nonce} {kind}\r\n".encode()

    def _response(self, exc: _Refused) -> bytes:
        body = f"{exc.reason}\n".encode()
        return (f"HTTP/1.1 {exc.status} {exc.reason}\r\n".encode() + self._mark(exc.kind)
                + b"Content-Type: text/plain; charset=utf-8\r\n" + f"Content-Length: {len(body)}\r\n".encode()
                + b"Connection: close\r\n\r\n" + body)

    async def start(self) -> str:
        async with self._start_lock:
            if self._closed:
                raise RuntimeError("this proxy is closed")
            if self._server is None:
                self._server = await asyncio.start_server(self._accept, "127.0.0.1", 0, limit=_HEAD_MAX)
                port = self._server.sockets[0].getsockname()[1]  # type: ignore[attr-defined]
                self._url = f"http://127.0.0.1:{port}"
            return self._url

    def shutdown(self) -> None:
        """Stop listening and end every connection NOW. Synchronous on purpose: nothing in it can be cancelled half
        way, so a teardown that is itself cancelled — or stuck behind a browser that will not close — still leaves no
        listener and no socket behind."""
        self._closed = True
        server, self._server = self._server, None
        if server is not None:
            server.close()
        for task in list(self._tasks):
            task.cancel()
        for writer in list(self._writers):
            with contextlib.suppress(Exception):
                writer.transport.abort()
        self._writers.clear()
        self._url = ""

    async def aclose(self) -> None:
        server = self._server
        self.shutdown()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        if server is not None:
            with contextlib.suppress(Exception):
                await asyncio.wait_for(server.wait_closed(), _CLOSE_WAIT_S)

    # ── one client connection ────────────────────────────────────────────────

    async def _accept(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        assert task is not None
        self._tasks.add(task)
        self._writers.add(writer)
        try:
            if len(self._tasks) > self._max:
                self._busy += 1
                if self._busy == 1:
                    log.warning("egress: at its %d-connection cap; further connections are answered busy", self._max)
                # read the request first: closing with it unread makes the client see a reset, not this answer
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 2.0)
                await self._say(writer, self._response(_Refused(503, "egress busy")))
                return
            await self._serve(reader, writer)
        except _Refused as exc:
            await self._say(writer, self._response(exc))
        except (asyncio.TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, ConnectionError,
                OSError):
            pass                        # a client or server that went away: nothing to tell anyone
        except asyncio.CancelledError:
            raise
        except Exception as exc:        # never let one connection's surprise reach the event loop's handler
            log.warning("egress: a connection failed (%s)", type(exc).__name__)
            log.debug("egress: connection failure", exc_info=True)
            await self._say(writer, self._response(_Refused(502, "egress error")))
        finally:
            self._tasks.discard(task)
            self._writers.discard(writer)
            _drop(writer)

    @staticmethod
    async def _say(writer: asyncio.StreamWriter, data: bytes) -> None:
        with contextlib.suppress(Exception):
            writer.write(data)
            await asyncio.wait_for(writer.drain(), _HEAD_TIMEOUT_S)

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), _HEAD_TIMEOUT_S)
        except asyncio.LimitOverrunError as exc:
            raise _Refused(431, "request head too large") from exc
        first, headers = _split_head(head, bad=400)
        parts = first.decode("latin-1").split(" ")
        if len(parts) != 3 or parts[2] not in {"HTTP/1.0", "HTTP/1.1"} or not _TOKEN.fullmatch(parts[0].encode("latin-1")):
            raise _Refused(400, "malformed request line")
        method, target, _version = parts
        if method.upper() == "CONNECT":
            host, port = _host_port(target, default_port=None)
            upstream_reader, upstream_writer = await self._open(host, port)
            try:
                writer.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
                await writer.drain()
                activity = _Activity()
                await self._supervise(
                    asyncio.create_task(self._pump(reader, upstream_writer, activity, half_close=True)),
                    asyncio.create_task(self._pump(upstream_reader, writer, activity, half_close=False,
                                                   budget=_MAX_DOWNSTREAM_BYTES)), activity)
            finally:
                self._writers.discard(upstream_writer)
                _drop(upstream_writer)
            return
        try:
            split = urlsplit(target)
        except ValueError as exc:
            raise _Refused(400, "malformed target") from exc
        if split.scheme.lower() != "http" or not split.netloc or split.username or split.password:
            raise _Refused(400, "only absolute http:// targets are proxied without CONNECT")
        host, port = _host_port(split.netloc, default_port=80)
        origin = (split.path or "/") + (f"?{split.query}" if split.query else "")
        named = f"[{host}]" if ":" in host else host
        outgoing = _rewrite(f"{method} {origin} HTTP/1.1".encode("latin-1"), headers, _DROPPED_FROM_REQUEST,
                            (f"Host: {named}{'' if port == 80 else f':{port}'}".encode("latin-1"),))
        upstream_reader, upstream_writer = await self._open(host, port)
        try:
            upstream_writer.write(outgoing)
            await upstream_writer.drain()
            activity = _Activity()
            answer = asyncio.create_task(self._respond(upstream_reader, writer, activity))
            try:
                await self._supervise(asyncio.create_task(self._pump(reader, upstream_writer, activity, half_close=True)),
                                      answer, activity)
                if answer.done() and not answer.cancelled() and isinstance(answer.exception(), _Refused):
                    if not activity.wrote_head:         # after a head has gone out there is no room for another answer
                        raise answer.exception()  # type: ignore[misc]
            finally:
                answer.cancel()
        finally:
            self._writers.discard(upstream_writer)
            _drop(upstream_writer)

    async def _respond(self, upstream: asyncio.StreamReader, client: asyncio.StreamWriter, activity: _Activity) -> None:
        """The origin's response to the client: each head rewritten (interim 1xx ones too, up to the final one),
        then the body as it comes."""
        while True:
            try:
                head = await upstream.readuntil(b"\r\n\r\n")
            except asyncio.LimitOverrunError as exc:
                raise _Refused(502, "response head too large") from exc
            except asyncio.IncompleteReadError as exc:
                raise _Refused(502, "no response") from exc
            first, headers = _split_head(head, bad=502)
            if not _STATUS_LINE.fullmatch(first):
                raise _Refused(502, "malformed response")
            code = int(first[9:12])
            client.write(_rewrite(first, headers, _DROPPED_FROM_RESPONSE))
            await client.drain()
            activity.wrote_head = True
            activity.touch()
            if not 100 <= code < 200 or code == 101:
                break
        await self._pump(upstream, client, activity, half_close=False, budget=_MAX_DOWNSTREAM_BYTES)

    async def _open(self, host: str, port: int) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        try:
            return await asyncio.wait_for(self._open_vetted(host, port), _OPEN_TIMEOUT_S)
        except asyncio.TimeoutError as exc:
            raise _Refused(502, "cannot connect", unreachable=True) from exc

    async def _open_vetted(self, host: str, port: int) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        """Resolve ``host`` ONCE, require every answer to pass the policy, connect to one of those answers. An
        address literal is its own answer: nothing to look up, and nothing a resolver could change."""
        try:
            literal = ipaddress.ip_address(host)
        except ValueError:
            try:
                addresses = await asyncio.wait_for(self._resolver(host, port), _RESOLVE_TIMEOUT_S)
            except (OSError, UnicodeError, ValueError, asyncio.TimeoutError) as exc:
                raise _Refused(502, "cannot resolve", unreachable=True) from exc
        else:
            if getattr(literal, "scope_id", None):
                raise _Refused(400, "malformed host")
            addresses = [str(literal)]
        if not addresses:
            raise _Refused(502, "cannot resolve", unreachable=True)
        for address in addresses:
            try:
                ipaddress.ip_address(address)
            except ValueError as exc:
                raise _Refused(502, "resolver returned a non-address") from exc
            if not await self._policy(address, port):
                self._refuse(host, port)
                raise _Refused(403, "refused by policy", policy=True)
        loop = asyncio.get_running_loop()
        deadline = loop.time() + _OPEN_TIMEOUT_S
        last: Exception | None = None
        for address in addresses[:_CONNECT_ATTEMPTS]:
            try:
                connected = await asyncio.wait_for(asyncio.open_connection(address, port, limit=_RESPONSE_HEAD_MAX),
                                                   max(0.1, min(_CONNECT_TIMEOUT_S, deadline - loop.time())))
            except (OSError, asyncio.TimeoutError) as exc:
                last = exc
                continue
            self._writers.add(connected[1])
            return connected
        raise _Refused(502, "cannot connect", unreachable=True) from last

    def _refuse(self, host: str, port: int) -> None:
        key = (_canonical_host(host), port)
        if key not in self._refusals:
            if len(self._refusals) >= _REFUSALS_MAX:
                self._refusals.pop(next(iter(self._refusals)))
            log.warning("egress: refused %s:%d (an answer is not a public address)", key[0][:120], port)
        self._refusals[key] = self._refusals.get(key, 0) + 1

    # ── moving bytes ─────────────────────────────────────────────────────────

    @staticmethod
    async def _pump(source: asyncio.StreamReader, sink: asyncio.StreamWriter, activity: _Activity, *,
                    half_close: bool, budget: int | None = None) -> None:
        try:
            while True:
                chunk = await source.read(_CHUNK)
                if not chunk:
                    if half_close and sink.can_write_eof():
                        with contextlib.suppress(Exception):
                            sink.write_eof()
                    return
                if budget is not None:
                    budget -= len(chunk)
                    if budget < 0:              # more than a page has any use for: the connection ends, not the process
                        return
                activity.touch()
                sink.write(chunk)
                await sink.drain()
                activity.touch()
        except (ConnectionError, OSError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
            return                      # the other end went away: this direction is over

    @staticmethod
    async def _supervise(up: asyncio.Task[None], down: asyncio.Task[None], activity: _Activity) -> None:
        """Until the connection is over — and one connection is ONE thing, not two halves that may outlive each
        other: the origin has finished (``down``), or neither direction has moved a byte for the idle limit, or it has
        lived as long as any page needs. When the client stops sending first, the other side may still be answering,
        but only while it is: a client that hung up does not keep a slot for a silent origin. Ends both tasks."""
        loop = asyncio.get_running_loop()
        started = loop.time()
        try:
            while True:
                now = loop.time()
                left = min(_IDLE_TIMEOUT_S - (now - activity.last), _LIFETIME_S - (now - started))
                if left <= 0:
                    return
                done, _ = await asyncio.wait({up, down}, timeout=left, return_when=asyncio.FIRST_COMPLETED)
                if down in done:
                    return
                if up in done:
                    while not down.done():
                        now = loop.time()
                        left = min(_CLIENT_GONE_GRACE_S - (now - activity.last), _LIFETIME_S - (now - started))
                        if left <= 0:
                            return
                        await asyncio.wait({down}, timeout=left)
                    return
        finally:
            for task in (up, down):
                task.cancel()
            await asyncio.gather(up, down, return_exceptions=True)      # cancelled from outside, that still propagates
