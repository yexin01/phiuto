"""The fetchers' egress: every connection goes to the address that was vetted when it was made.

Three layers of tests. The proxy on its own (phiuto.egress), with a real upstream socket. DNS rebinding through
the two production tiers — curl (Scraper.http) and Chromium (Scraper.browser) — where a name passes the check and
then resolves to a denied address at connection time. And WebRTC, which never touched the route guard at all.

"Denied" in these tests is a port: every fixture lives on 127.0.0.1, so the guard used here allows host names
(the route guard's view) and refuses one address:port (the proxy's view, after its own lookup). That is exactly
the rebinding shape — the name looked fine, the connection would not have been.
"""

import asyncio
import socket
import threading
from urllib.parse import urlparse

import pytest
from playwright.async_api import async_playwright

from phiuto.config import Settings
from phiuto import egress
from phiuto.egress import REFUSED_HEADER, EgressProxy
from phiuto.gateway import GatewayRefused
from phiuto.scraping import Scraper, is_public_network_target
from tests.test_scraping_live import Site, _gateway


# ── the proxy on its own ─────────────────────────────────────────────────────

class Upstream:
    """An asyncio TCP server that records what arrives and answers a canned reply (or echoes)."""

    def __init__(self, reply: bytes | None = None) -> None:
        self.received = bytearray()
        self.accepted = 0
        self.reply = reply

    async def start(self) -> int:
        async def handle(reader, writer):
            self.accepted += 1
            try:
                if self.reply is None:                         # echo, for tunnels
                    while chunk := await reader.read(65536):
                        self.received += chunk
                        writer.write(chunk)
                        await writer.drain()
                else:
                    self.received += await reader.readuntil(b"\r\n\r\n")
                    writer.write(self.reply)
                    await writer.drain()
            except (asyncio.IncompleteReadError, ConnectionError):
                pass
            finally:
                writer.close()
        self.server = await asyncio.start_server(handle, "127.0.0.1", 0)
        return self.server.sockets[0].getsockname()[1]


def _resolver(table: dict[str, list[str]], calls: list[str]):
    async def resolve(host: str, port: int) -> list[str]:
        calls.append(host)
        if host not in table:
            raise OSError("no such host")
        return table[host]
    return resolve


def proxy_says(proxy: EgressProxy, response: bytes) -> str:
    """What the proxy's own marker in a response says (``refused``, ``busy``, ``bad``, ``error``), '' when there is none."""
    for line in response.split(b"\r\n\r\n", 1)[0].decode("latin-1").split("\r\n"):
        name, _, value = line.partition(":")
        if name.lower() == REFUSED_HEADER.lower():
            return proxy.verdict(value)
    return ""


async def _exchange(proxy_url: str, data: bytes, *, read_until_close: bool = True) -> bytes:
    port = int(proxy_url.rsplit(":", 1)[1])
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(data)
    await writer.drain()
    out = await asyncio.wait_for(reader.read(-1) if read_until_close else reader.readuntil(b"\r\n\r\n"), 5)
    writer.close()
    return out


def test_a_tunnel_goes_to_the_one_address_that_was_vetted():
    async def go():
        upstream = Upstream()
        port = await upstream.start()
        asked, looked_up = [], []

        async def policy(ip, p):
            asked.append((ip, p))
            return True
        proxy = EgressProxy(policy, resolver=_resolver({"shop.test": ["127.0.0.1"]}, looked_up))
        url = await proxy.start()
        reader, writer = await asyncio.open_connection("127.0.0.1", int(url.rsplit(":", 1)[1]))
        writer.write(f"CONNECT shop.test:{port} HTTP/1.1\r\nHost: shop.test:{port}\r\n\r\n".encode())
        await writer.drain()
        head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 5)
        writer.write(b"hello through the tunnel")
        await writer.drain()
        echoed = await asyncio.wait_for(reader.readexactly(len(b"hello through the tunnel")), 5)
        writer.close()
        await proxy.aclose()
        upstream.server.close()
        return head, echoed, asked, looked_up
    head, echoed, asked, looked_up = asyncio.run(go())
    assert head.startswith(b"HTTP/1.1 200")
    assert echoed == b"hello through the tunnel"
    assert looked_up == ["shop.test"]                  # ONE lookup decides and connects
    assert [a for a, _ in asked] == ["127.0.0.1"]      # and the policy saw the address it connected to


@pytest.mark.parametrize("answers", [["127.0.0.1"], ["93.184.216.34", "127.0.0.1"]])
def test_a_name_with_any_denied_answer_is_refused_before_anything_connects(answers):
    async def go():
        upstream = Upstream()
        port = await upstream.start()

        async def policy(ip, p):
            return ip != "127.0.0.1"
        proxy = EgressProxy(policy, resolver=_resolver({"rebind.test": answers}, []))
        url = await proxy.start()
        out = await _exchange(url, f"CONNECT rebind.test:{port} HTTP/1.1\r\n\r\n".encode())
        refused = proxy.refused("REBIND.test.", port) and not proxy.refused("rebind.test", port + 1)
        await proxy.aclose()
        upstream.server.close()
        return out, refused, upstream.accepted, proxy
    out, refused, accepted, proxy = asyncio.run(go())
    assert out.startswith(b"HTTP/1.1 403") and proxy_says(proxy, out) == "refused"
    assert refused and accepted == 0


def test_plain_http_is_resent_in_origin_form_and_never_kept_alive():
    async def go():
        upstream = Upstream(reply=b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: keep-alive\r\n"
                                  b"Keep-Alive: timeout=5\r\n\r\nok")
        port = await upstream.start()

        async def policy(ip, p):
            return True
        proxy = EgressProxy(policy, resolver=_resolver({"shop.test": ["127.0.0.1"]}, []))
        url = await proxy.start()
        out = await _exchange(url, (f"GET http://shop.test:{port}/path?q=1 HTTP/1.1\r\nHost: shop.test:{port}\r\n"
                                    "Proxy-Connection: keep-alive\r\nProxy-Authorization: Basic eA==\r\n"
                                    "Upgrade: websocket\r\nConnection: Upgrade\r\nUser-Agent: PhiutoTest\r\n\r\n").encode())
        await proxy.aclose()
        upstream.server.close()
        return out, bytes(upstream.received)
    out, sent = asyncio.run(go())
    request = sent.decode("latin-1").lower()
    assert sent.startswith(b"GET /path?q=1 HTTP/1.1\r\n")
    assert "host: shop.test" in request and "user-agent: phiutotest" in request
    for dropped in ("proxy-connection", "proxy-authorization", "upgrade", "connection: upgrade"):
        assert dropped not in request, dropped
    assert "connection: close" in request
    response = out.decode("latin-1").lower()
    assert out.startswith(b"HTTP/1.1 200") and out.endswith(b"ok")
    assert "connection: close" in response and "keep-alive" not in response


@pytest.mark.parametrize("request_bytes, status", [
    (b"NONSENSE\r\n\r\n", b"400"),
    (b"GET https://shop.test/ HTTP/1.1\r\n\r\n", b"400"),          # https must be tunnelled, not forwarded
    (b"GET /relative HTTP/1.1\r\n\r\n", b"400"),                   # not a proxy request at all
    (b"GET http://user:pw@shop.test/ HTTP/1.1\r\n\r\n", b"400"),   # credentials in the target
    (b"CONNECT shop.test HTTP/1.1\r\n\r\n", b"400"),               # CONNECT needs a port
    (b"CONNECT shop.test:99999 HTTP/1.1\r\n\r\n", b"400"),
    (b"GET http://shop.test/ HTTP/1.1\r\nX: a\r\n folded\r\n\r\n", b"400"),
    (b"GET http://nowhere.test/ HTTP/1.1\r\n\r\n", b"502"),        # the name does not resolve
    (b"GET http://" + b"a" * 20000 + b"/ HTTP/1.1\r\n\r\n", b"431"),
])
def test_what_the_proxy_will_not_carry(request_bytes, status):
    async def go():
        async def policy(ip, p):
            return True
        proxy = EgressProxy(policy, resolver=_resolver({"shop.test": ["127.0.0.1"]}, []))
        url = await proxy.start()
        out = await _exchange(url, request_bytes)
        await proxy.aclose()
        return out
    assert asyncio.run(go()).split(b" ")[1] == status


def test_a_resolver_that_answers_a_name_instead_of_an_address_is_not_believed():
    async def go():
        async def policy(ip, p):
            return True
        proxy = EgressProxy(policy, resolver=_resolver({"shop.test": ["evil.example"]}, []))
        out = await _exchange(await proxy.start(), b"CONNECT shop.test:443 HTTP/1.1\r\n\r\n")
        await proxy.aclose()
        return out
    assert asyncio.run(go()).startswith(b"HTTP/1.1 502")


def test_the_proxy_refuses_connections_past_its_cap_and_closes_live_tunnels_on_close():
    async def go():
        upstream = Upstream()
        port = await upstream.start()

        async def policy(ip, p):
            return True
        proxy = EgressProxy(policy, resolver=_resolver({"shop.test": ["127.0.0.1"]}, []), max_connections=1)
        url = await proxy.start()
        proxy_port = int(url.rsplit(":", 1)[1])
        r1, w1 = await asyncio.open_connection("127.0.0.1", proxy_port)
        w1.write(f"CONNECT shop.test:{port} HTTP/1.1\r\n\r\n".encode())
        await w1.drain()
        assert (await asyncio.wait_for(r1.readuntil(b"\r\n\r\n"), 5)).startswith(b"HTTP/1.1 200")
        second = await _exchange(url, f"CONNECT shop.test:{port} HTTP/1.1\r\n\r\n".encode())
        await proxy.aclose()
        closed = await asyncio.wait_for(r1.read(), 5)        # the live tunnel ends with the proxy
        upstream.server.close()
        return second, closed
    second, closed = asyncio.run(go())
    assert second.startswith(b"HTTP/1.1 503") and closed == b""


# ── the proxy's own word, strict heads, and one connection being one thing ───

async def _via(proxy: EgressProxy, request: bytes, *, upstream: "Upstream | None" = None) -> bytes:
    return await _exchange(await proxy.start(), request)


def _open_proxy(**kw) -> EgressProxy:
    async def allow(ip, p):
        return True
    return EgressProxy(allow, resolver=_resolver({"shop.test": ["127.0.0.1"]}, []), **kw)


def test_only_this_proxys_own_marker_counts_and_an_origins_copy_never_reaches_the_client():
    async def go():
        proxy = _open_proxy()
        forged = [proxy.verdict("refused"), proxy.verdict(""), proxy.verdict(f"{'0' * 32} refused"),
                  proxy.verdict("é ü"), proxy.verdict(None)]                  # type: ignore[arg-type]
        genuine = proxy.verdict(f"{proxy._nonce} refused")
        # an origin that writes the marker in every way a head can carry it
        upstream = Upstream(b"HTTP/1.1 200 OK\r\nX-Phiuto-Egress: refused\r\nx-phiuto-egress : refused\r\n"
                            b"Content-Length: 2\r\n\r\nok")
        port = await upstream.start()
        out = await _via(proxy, f"GET http://shop.test:{port}/ HTTP/1.1\r\n\r\n".encode())
        await proxy.aclose()
        return forged, genuine, out
    forged, genuine, out = asyncio.run(go())
    assert forged == ["", "", "", "", ""] and genuine == "refused"
    assert out.startswith(b"HTTP/1.1 502")        # "x-phiuto-egress :" (a space before the colon) is not a header: refused whole


@pytest.mark.parametrize("reply, why", [
    (b"HTTP/1.1 200 OK\r\nX-A: 1\nX-Phiuto-Egress: refused\r\nContent-Length: 2\r\n\r\nok", "a bare LF hides a header"),
    (b"HTTP/1.1 200 OK\nContent-Length: 2\n\nok", "a head ended by LF LF"),
    (b"HTTP/1.1 200 OK\r\nX: a\rb: c\r\n\r\nok", "a bare CR inside a line"),
    (b"HTTP/1.1 200 OK\r\nX: a\x00b\r\n\r\nok", "a NUL"),
    (b"HTTP/1.1 200 OK\r\nX: 1\r\n folded\r\n\r\nok", "line folding"),
    (b"HTTP/1.1 200 OK\r\nBad Name: 1\r\n\r\nok", "a header name that is not a token"),
    (b"HTTP/1.1 200 OK\r\nNo colon here\r\n\r\nok", "a line with no colon"),
    (b"GARBAGE\r\nContent-Length: 2\r\n\r\nok", "a status line that is not one"),
    (b"HTTP/2 200\r\n\r\nok", "a version this proxy does not speak"),
])
def test_a_response_head_is_read_the_way_the_client_reads_it_or_refused(reply, why):
    async def go():
        proxy = _open_proxy()
        upstream = Upstream(reply)
        port = await upstream.start()
        out = await _via(proxy, f"GET http://shop.test:{port}/ HTTP/1.1\r\n\r\n".encode())
        await proxy.aclose()
        return out, proxy
    out, proxy = asyncio.run(go())
    assert out.startswith(b"HTTP/1.1 502"), why
    assert proxy_says(proxy, out) == "error" and b"ok" not in out.split(b"\r\n\r\n", 1)[1]


@pytest.mark.parametrize("request_bytes, why", [
    (b"GET http://shop.test/ HTTP/1.1\r\nX-A: 1\nUpgrade: websocket\r\n\r\n", "a bare LF hides a header"),
    (b"GET\nX-Injected:1 http://shop.test/ HTTP/1.1\r\n\r\n", "a bare LF in the method"),
    (b"GE T http://shop.test/ HTTP/1.1\r\n\r\n", "a method that is not a token"),
    (b"GET http://shop.test/ HTTP/2.0\r\n\r\n", "a version this proxy does not speak"),
    (b"GET http://shop.test/ HTTP/1.1\r\nBad Name: 1\r\n\r\n", "a header name that is not a token"),
    (b"GET http://shop.test/ HTTP/1.1\r\nX: a\x00b\r\n\r\n", "a NUL"),
    (b"CONNECT a.example:\xb2 HTTP/1.1\r\n\r\n", "a superscript two is not a digit"),
    (b"CONNECT a.example:" + b"9" * 5000 + b" HTTP/1.1\r\n\r\n", "a port of 5000 digits"),
    (b"GET http://[::1/ HTTP/1.1\r\n\r\n", "an unterminated address"),
    (b"CONNECT " + b"a" * 64 + b".example:443 HTTP/1.1\r\n\r\n", "a label of 64 characters"),
    (b"CONNECT a..example:443 HTTP/1.1\r\n\r\n", "an empty label"),
    (b"CONNECT evil\x1b[2J\x1b[1;31mFAKE-LOG-LINE\x07.example:443 HTTP/1.1\r\n\r\n", "control characters in a host"),
    (b"CONNECT a\x7f.example:443 HTTP/1.1\r\n\r\n", "DEL in a host"),
    (b"CONNECT [fe80::1%25en0]:80 HTTP/1.1\r\n\r\n", "a scoped address"),
    (b"CONNECT [::ffff:1.1.1.1%251.evil.com]:80 HTTP/1.1\r\n\r\n", "a scope that carries text"),
])
def test_what_a_client_sends_that_no_browser_or_curl_would_is_a_400_and_a_quiet_log(request_bytes, why, caplog):
    async def go():
        proxy = _open_proxy()
        upstream = Upstream(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok")
        await upstream.start()
        out = await _via(proxy, request_bytes)
        await proxy.aclose()
        return out, upstream.accepted
    with caplog.at_level("DEBUG", logger="phiuto.egress"):
        out, accepted = asyncio.run(go())
    assert out.startswith(b"HTTP/1.1 400"), (why, out[:40])
    assert accepted == 0 and not [r for r in caplog.records if r.levelname in ("WARNING", "ERROR")]


def test_the_proxy_speaks_for_the_request_the_host_header_is_its_own_and_only_one():
    async def go():
        proxy = _open_proxy()
        upstream = Upstream(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok")
        port = await upstream.start()
        await _via(proxy, (f"GET http://shop.test:{port}/x HTTP/1.1\r\nHost: admin.internal.corp\r\n"
                           "Host: other.tenant.example\r\nX-Keep: yes\r\n\r\n").encode())
        await proxy.aclose()
        return bytes(upstream.received), port
    sent, port = asyncio.run(go())
    lines = sent.decode("latin-1").split("\r\n")
    assert [line for line in lines if line.lower().startswith("host:")] == [f"Host: shop.test:{port}"]
    assert "X-Keep: yes" in lines and "internal.corp" not in sent.decode() and "tenant" not in sent.decode()


def test_an_interim_response_is_rewritten_like_the_final_one():
    """A 100 Continue or 103 Early Hints first, then a final head that asks to keep the connection: both leave
    the proxy saying Connection: close, so the client cannot reuse a connection piped to one host for another."""
    async def go():
        proxy = _open_proxy()
        upstream = Upstream(b"HTTP/1.1 103 Early Hints\r\nLink: </a.css>\r\nConnection: keep-alive\r\n\r\n"
                            b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: keep-alive\r\n\r\nok")
        port = await upstream.start()
        out = await _via(proxy, f"GET http://shop.test:{port}/ HTTP/1.1\r\n\r\n".encode())
        await proxy.aclose()
        return out
    out = asyncio.run(go()).decode("latin-1")
    assert out.count("Connection: close") == 2 and "keep-alive" not in out and out.endswith("ok")
    assert out.startswith("HTTP/1.1 103") and "\r\n\r\nHTTP/1.1 200 OK" in out


def test_every_answer_the_proxy_gives_itself_says_who_gave_it():
    async def go():
        proxy = _open_proxy(max_connections=0)
        busy = await _via(proxy, b"GET http://shop.test/ HTTP/1.1\r\n\r\n")
        await proxy.aclose()
        bad = _open_proxy()
        malformed = await _via(bad, b"NONSENSE\r\n\r\n")
        unresolved = await _via(bad, b"GET http://nowhere.test/ HTTP/1.1\r\n\r\n")
        await bad.aclose()
        return proxy_says(proxy, busy), proxy_says(bad, malformed), proxy_says(bad, unresolved)
    assert asyncio.run(go()) == ("busy", "bad", "error")


# ── one connection is one thing ──────────────────────────────────────────────

def test_a_client_that_hangs_up_does_not_keep_the_origins_connection_or_a_slot(monkeypatch):
    monkeypatch.setattr(egress, "_CLIENT_GONE_GRACE_S", 0.4)

    async def go():
        proxy = _open_proxy()
        held: list[asyncio.StreamWriter] = []

        async def say_nothing(reader, writer):                 # an origin that accepts and says nothing, ever
            held.append(writer)
            await reader.read()
        silent = await asyncio.start_server(say_nothing, "127.0.0.1", 0)
        port = silent.sockets[0].getsockname()[1]
        url = await proxy.start()
        reader, writer = await asyncio.open_connection("127.0.0.1", int(url.rsplit(":", 1)[1]))
        writer.write(f"GET http://shop.test:{port}/ HTTP/1.1\r\n\r\n".encode())
        await writer.drain()
        await asyncio.sleep(0.2)
        assert len(proxy._tasks) == 1
        writer.close()                                         # the client gives up
        started = asyncio.get_running_loop().time()
        while proxy._tasks and asyncio.get_running_loop().time() - started < 5:
            await asyncio.sleep(0.05)
        left, took = len(proxy._tasks), asyncio.get_running_loop().time() - started
        await proxy.aclose()
        silent.close()
        return left, took
    left, took = asyncio.run(go())
    assert left == 0 and took < 2.0                            # it was 30 s (the idle limit) before


def test_a_tunnel_lives_while_either_side_speaks_and_ends_when_both_are_silent(monkeypatch):
    monkeypatch.setattr(egress, "_IDLE_TIMEOUT_S", 0.6)

    async def go():
        proxy = _open_proxy()
        upstream = Upstream()                                  # echoes
        port = await upstream.start()
        url = await proxy.start()
        reader, writer = await asyncio.open_connection("127.0.0.1", int(url.rsplit(":", 1)[1]))
        writer.write(f"CONNECT shop.test:{port} HTTP/1.1\r\n\r\n".encode())
        await writer.drain()
        await reader.readuntil(b"\r\n\r\n")
        # talking for longer than the idle limit, each message inside it: never torn down
        for i in range(5):
            writer.write(b"ping")
            await writer.drain()
            assert await asyncio.wait_for(reader.readexactly(4), 2) == b"ping"
            await asyncio.sleep(0.25)
        alive = len(proxy._tasks) == 1
        # then both sides silent: the tunnel ends, and the client sees the end
        ended = await asyncio.wait_for(reader.read(), 5)
        await proxy.aclose()
        upstream.server.close()
        return alive, ended
    assert asyncio.run(go()) == (True, b"")


def test_a_silent_client_does_not_lose_the_answer_of_a_talking_origin(monkeypatch):
    """The two halves used to have separate idle timers: the client-to-origin half died on its own while the origin
    streamed, and the client's later bytes went nowhere."""
    monkeypatch.setattr(egress, "_IDLE_TIMEOUT_S", 0.8)

    async def go():
        proxy = _open_proxy()
        seen = bytearray()

        async def handle(reader, writer):
            async def speak():
                for _ in range(8):
                    writer.write(b"tick")
                    await writer.drain()
                    await asyncio.sleep(0.2)
            asyncio.ensure_future(speak())
            try:
                while chunk := await reader.read(100):
                    seen.extend(chunk)
            except ConnectionError:
                pass
        server = await asyncio.start_server(handle, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        url = await proxy.start()
        reader, writer = await asyncio.open_connection("127.0.0.1", int(url.rsplit(":", 1)[1]))
        writer.write(f"CONNECT shop.test:{port} HTTP/1.1\r\n\r\n".encode())
        await writer.drain()
        await reader.readuntil(b"\r\n\r\n")
        await asyncio.sleep(1.2)                               # the client says nothing, longer than the idle limit
        writer.write(b"late")                                  # …and then does
        await writer.drain()
        await asyncio.sleep(0.3)
        await proxy.aclose()
        server.close()
        return bytes(seen)
    assert asyncio.run(go()) == b"late"


def test_no_connection_lives_longer_than_a_page_needs_however_busy_it_is(monkeypatch):
    monkeypatch.setattr(egress, "_LIFETIME_S", 0.8)

    async def go():
        proxy = _open_proxy()
        upstream = Upstream()                                  # echoes
        port = await upstream.start()
        url = await proxy.start()
        reader, writer = await asyncio.open_connection("127.0.0.1", int(url.rsplit(":", 1)[1]))
        writer.write(f"CONNECT shop.test:{port} HTTP/1.1\r\n\r\n".encode())
        await writer.drain()
        await reader.readuntil(b"\r\n\r\n")
        started = asyncio.get_running_loop().time()
        try:
            while asyncio.get_running_loop().time() - started < 4:      # never idle: a byte every 50 ms
                writer.write(b"x")
                await writer.drain()
                await asyncio.sleep(0.05)
        except ConnectionError:
            pass
        ended = asyncio.get_running_loop().time() - started
        await proxy.aclose()
        upstream.server.close()
        return ended
    assert asyncio.run(go()) < 2.5


def test_an_origin_that_stops_reading_does_not_keep_its_socket_after_the_tunnel_ends(monkeypatch):
    """close() waits for the unsent bytes, and this origin never lets them go: the socket used to stay ESTABLISHED in
    the API process for as long as the origin liked, and each render could leave dozens (measured: 20 after aclose)."""
    monkeypatch.setattr(egress, "_IDLE_TIMEOUT_S", 0.6)
    opened: list[asyncio.StreamWriter] = []
    real = asyncio.open_connection

    async def recording(address, port, **kw):
        connected = await real(address, port, **kw)
        if address == "127.0.0.1" and port == origin_port[0]:
            opened.append(connected[1])                       # the proxy's connection to the origin
        return connected
    origin_port = [0]

    async def go():
        class Deaf(asyncio.Protocol):                         # accepts and never reads
            def connection_made(self, transport):
                transport.pause_reading()
        server = await asyncio.get_running_loop().create_server(Deaf, "127.0.0.1", 0)
        origin_port[0] = server.sockets[0].getsockname()[1]
        monkeypatch.setattr(egress.asyncio, "open_connection", recording)
        proxy = _open_proxy()
        url = await proxy.start()
        reader, writer = await real("127.0.0.1", int(url.rsplit(":", 1)[1]))
        writer.write(f"CONNECT shop.test:{origin_port[0]} HTTP/1.1\r\n\r\n".encode())
        await writer.drain()
        await reader.readuntil(b"\r\n\r\n")
        writer.write(b"x" * (24 * 1024 * 1024))              # far more than the socket buffers hold
        drained = asyncio.ensure_future(writer.drain())
        (upstream,) = opened
        started, stuck = asyncio.get_running_loop().time(), 0
        while not stuck and asyncio.get_running_loop().time() - started < 6:         # how long that takes is the machine's
            await asyncio.sleep(0.01)
            stuck = upstream.transport.get_write_buffer_size()                       # what a plain close() would wait for
        writer.transport.abort()                              # the client is gone; the origin still is not reading
        started = asyncio.get_running_loop().time()
        while proxy._tasks and asyncio.get_running_loop().time() - started < 6:
            await asyncio.sleep(0.05)
        await asyncio.sleep(0.1)
        state = (stuck > 0, upstream.transport.get_write_buffer_size(), upstream.get_extra_info("socket").fileno())
        drained.cancel()
        await proxy.aclose()
        server.close()
        return state
    had_stuck, buffered_after, fileno = asyncio.run(go())
    assert had_stuck                                          # the scenario is real: bytes were waiting
    assert buffered_after == 0 and fileno == -1               # and the connection is aborted and its descriptor is gone


def test_shutdown_leaves_nothing_behind_even_if_nothing_after_it_ever_runs():
    """``Scraper.aclose`` calls it first and synchronously: a teardown cancelled while it waits for a browser that will
    not close (the watchdog does exactly that) used to leave the listener, its tunnels and sockets until process exit."""
    async def go():
        proxy = _open_proxy()
        upstream = Upstream()
        port = await upstream.start()
        url = await proxy.start()
        proxy_port = int(url.rsplit(":", 1)[1])
        reader, writer = await asyncio.open_connection("127.0.0.1", proxy_port)
        writer.write(f"CONNECT shop.test:{port} HTTP/1.1\r\n\r\n".encode())
        await writer.drain()
        await reader.readuntil(b"\r\n\r\n")
        proxy.shutdown()                                      # no await: nothing here can be cancelled half way
        ended = await asyncio.wait_for(reader.read(), 5)     # the live tunnel is over
        try:
            await asyncio.wait_for(asyncio.open_connection("127.0.0.1", proxy_port), 2)
            listening = True
        except OSError:
            listening = False
        with pytest.raises(RuntimeError, match="closed"):
            await proxy.start()
        upstream.server.close()
        return ended, listening
    assert asyncio.run(go()) == (b"", False)


def test_aclose_is_not_held_by_a_client_that_stopped_reading(monkeypatch):
    monkeypatch.setattr(egress, "_CLOSE_WAIT_S", 0.5)

    async def go():
        async def flood(reader, writer):
            try:
                while True:
                    writer.write(b"y" * 65536)
                    await writer.drain()
            except ConnectionError:
                pass
        origin = await asyncio.start_server(flood, "127.0.0.1", 0)
        port = origin.sockets[0].getsockname()[1]
        proxy = _open_proxy()
        url = await proxy.start()
        reader, writer = await asyncio.open_connection("127.0.0.1", int(url.rsplit(":", 1)[1]))
        writer.write(f"CONNECT shop.test:{port} HTTP/1.1\r\n\r\n".encode())
        await writer.drain()
        await reader.readuntil(b"\r\n\r\n")
        writer.transport.pause_reading()                      # a live client that reads nothing, with the origin flooding
        await asyncio.sleep(0.4)
        started = asyncio.get_running_loop().time()
        await proxy.aclose()
        took = asyncio.get_running_loop().time() - started
        origin.close()
        return took
    assert asyncio.run(go()) < 2.0                            # it was blocked past 8 s on Python 3.12 and later


def test_one_connection_may_bring_back_only_so_much(monkeypatch):
    monkeypatch.setattr(egress, "_MAX_DOWNSTREAM_BYTES", 200_000)

    async def go():
        async def flood(reader, writer):
            try:
                for _ in range(200):                          # 13 MB on offer
                    writer.write(b"z" * 65536)
                    await writer.drain()
            except ConnectionError:
                pass
            finally:
                writer.close()
        origin = await asyncio.start_server(flood, "127.0.0.1", 0)
        port = origin.sockets[0].getsockname()[1]
        proxy = _open_proxy()
        url = await proxy.start()
        reader, writer = await asyncio.open_connection("127.0.0.1", int(url.rsplit(":", 1)[1]))
        writer.write(f"CONNECT shop.test:{port} HTTP/1.1\r\n\r\n".encode())
        await writer.drain()
        await reader.readuntil(b"\r\n\r\n")
        got = len(await asyncio.wait_for(reader.read(), 10))
        await proxy.aclose()
        origin.close()
        return got
    assert asyncio.run(go()) <= 200_000 + egress._CHUNK


def test_a_proxy_starts_once_however_many_ask_at_once():
    async def go():
        proxy = _open_proxy()
        urls = await asyncio.gather(*(proxy.start() for _ in range(5)))
        await proxy.aclose()
        return set(urls)
    assert len(asyncio.run(go())) == 1


def test_a_name_with_many_dead_addresses_costs_three_attempts_and_a_deadline(monkeypatch):
    calls: list[str] = []
    real = asyncio.open_connection

    async def refuse(address, port, **kw):
        if address == "127.0.0.1":                             # the test's own connection to the proxy
            return await real(address, port, **kw)
        calls.append(address)
        raise ConnectionRefusedError()

    async def go():
        async def allow(ip, p):
            return True
        many = [f"93.184.216.{n}" for n in range(1, 9)]
        proxy = EgressProxy(allow, resolver=_resolver({"shop.test": many}, []))
        monkeypatch.setattr(egress.asyncio, "open_connection", refuse)
        out = await _via(proxy, b"CONNECT shop.test:443 HTTP/1.1\r\n\r\n")
        await proxy.aclose()
        return out
    assert asyncio.run(go()).startswith(b"HTTP/1.1 502") and len(calls) == egress._CONNECT_ATTEMPTS


# ── who was refused, when, and under which spelling ──────────────────────────

def test_a_refusal_is_counted_per_host_and_port_under_every_spelling_of_the_host():
    async def go():
        async def deny(ip, p):
            return False
        proxy = EgressProxy(deny, resolver=_resolver({"xn--bcher-kva.example": ["127.0.0.1"]}, []))
        await _via(proxy, b"CONNECT xn--bcher-kva.example:443 HTTP/1.1\r\n\r\n")
        await _via(proxy, b"CONNECT xn--bcher-kva.example:443 HTTP/1.1\r\n\r\n")
        await proxy.aclose()
        return proxy
    proxy = asyncio.run(go())
    assert proxy.refusals("b\u00fccher.example", 443) == 2 == proxy.refusals("XN--BCHER-KVA.example.", 443)
    assert proxy.refusals("b\u00fccher.example", 80) == 0 and not proxy.refused("other.example", 443)


def test_a_refusal_belongs_to_the_request_that_met_it_not_to_the_run(tmp_path):
    scraper = Scraper(Settings(data_dir=tmp_path), _rebinding_guard(1))

    async def go():
        await scraper.egress_proxy_url()
        scraper._egress._refuse("shop.test", 443)             # an earlier request of this run was refused
        earlier = scraper.refusal_mark("https://shop.test/")
        assert earlier == 1
        assert not scraper.refused_by_egress("https://shop.test/", since=earlier)  # a later failure of that host is its own
        assert scraper.refused_by_egress("https://shop.test/", since=0)
        scraper._egress._refuse("shop.test", 443)             # …unless the proxy refuses it again meanwhile
        assert scraper.refused_by_egress("https://shop.test/", since=earlier)
        assert not scraper.refused_by_egress("https://shop.test:8443/", since=0)        # another port is another host
        await scraper.aclose()
    asyncio.run(go())


def test_the_marker_needs_this_runs_secret_at_the_http_tier_too(tmp_path):
    """The origin writes the marker in a form the head parser cannot see through — inside a chunked trailer — and the
    client's own parser reads it as a header. Without the run's secret in it, it is only a header."""
    body = b"2\r\nok\r\n0\r\n" + f"{REFUSED_HEADER}: refused\r\n\r\n".encode()
    origin = Upstream(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nTransfer-Encoding: chunked\r\nTrailer: "
                      + REFUSED_HEADER.encode() + b"\r\n\r\n" + body)
    scraper = Scraper(Settings(data_dir=tmp_path, per_domain_interval_s=0.0), _rebinding_guard(1))

    async def go():
        port = await origin.start()
        try:
            return await scraper.http(f"http://127.0.0.1:{port}/")
        finally:
            await scraper.aclose()
            origin.server.close()
    assert asyncio.run(go()).status == 200


def test_the_proxy_answering_busy_is_not_reported_as_the_site_refusing_us(tmp_path):
    """503 'egress busy' used to come back as the origin's own 503, which the gateway calls 'the site refuses
    automated clients' — a false statement about a third party, and (locally, with evasion on) a reason to escalate."""
    from phiuto.scraping import EgressUnavailable
    scraper = Scraper(Settings(data_dir=tmp_path, per_domain_interval_s=0.0), _rebinding_guard(1))

    async def go():
        await scraper.egress_proxy_url()
        scraper._egress._max = 0
        try:
            return await scraper.http("http://127.0.0.1:9/")
        finally:
            await scraper.aclose()
    with pytest.raises(EgressUnavailable, match="busy"):
        asyncio.run(go())


def test_a_scraper_that_is_closed_starts_nothing(tmp_path):
    from phiuto.scraping import ScrapingUnavailable
    scraper = Scraper(Settings(data_dir=tmp_path), _rebinding_guard(1))

    async def go():
        await scraper.aclose()
        for attempt in (scraper.egress_proxy_url(), scraper.http("http://shop.test/"), scraper.browser("http://shop.test/")):
            with pytest.raises(ScrapingUnavailable, match="closed"):
                await attempt
    asyncio.run(go())
    assert scraper._egress is None


# ── the guard the proxy asks ─────────────────────────────────────────────────

@pytest.mark.parametrize("url, expected", [
    ("https://1.1.1.1:443/", True), ("http://1.1.1.1/", True),
    ("http://1.1.1.1:8080/", False), ("https://1.1.1.1:22/", False),   # only the web's ports
    ("http://1.1.1.1:99999/", False), ("http://1.1.1.1:x/", False),    # malformed ports refuse, never raise
    ("http://[::1]:443/", False), ("http://127.0.0.1:443/", False),
])
def test_the_network_guard_allows_public_addresses_on_web_ports_only(url, expected):
    assert asyncio.run(is_public_network_target(url, {})) is expected


# ── rebinding through the production tiers ───────────────────────────────────

def _everything(site: Site) -> list[str]:
    """Every path the site was asked for — robots.txt and favicon included, which ``Site.paths()`` leaves out and a
    pinning test must not: the robots.txt hop was the one that leaked, and this filter is why no test saw it."""
    return [hit["path"] for hit in site.seen]


def _rebinding_guard(denied_port: int):
    """Host names pass (what the route guard sees); the proxy's resolved address on ``denied_port`` does not."""
    async def guard(url: str) -> bool:
        parsed = urlparse(url)
        is_address = parsed.hostname.replace(".", "").isdigit() or ":" in (parsed.hostname or "")
        return not (is_address and parsed.port == denied_port)
    return guard


def _scraper(tmp_path, denied_port: int, table: dict[str, list[str]]) -> Scraper:
    scraper = Scraper(Settings(data_dir=tmp_path, per_domain_interval_s=0.0), _rebinding_guard(denied_port))
    scraper._egress_resolver = _resolver(table, [])
    return scraper


@pytest.mark.parametrize("scheme", ["http", "https"])
def test_the_http_tier_cannot_be_rebound_to_a_denied_address(tmp_path, scheme):
    secret = Site({"/x": (200, "internal")})
    port = int(secret.base.rsplit(":", 1)[1])
    scraper = _scraper(tmp_path, port, {"rebind.test": ["127.0.0.1"]})

    async def go():
        try:
            await scraper.http(f"{scheme}://rebind.test:{port}/x")
        finally:
            await scraper.aclose()
    try:
        with pytest.raises(GatewayRefused, match="at connection time"):
            asyncio.run(go())
        assert _everything(secret) == []
    finally:
        secret.close()


def test_the_gateway_reports_a_connection_the_proxy_refused_as_gateway_refused(tmp_path):
    # the connection-time refusal travels the gateway's real error path (robots.txt is still read by the
    # gateway's own client, so the page is addressed by its literal: no name the test's DNS cannot answer)
    secret = Site({"/": (200, "internal"), "/robots.txt": (404, "")})
    port = int(secret.base.rsplit(":", 1)[1])
    gw = _gateway(tmp_path)                                  # its own address check is relaxed: the proxy decides
    gw.scraper._guard = _rebinding_guard(port)               # type: ignore[union-attr]

    async def go():
        try:
            return await gw.fetch(secret.base + "/", use_cache=False)
        finally:
            await gw.aclose()
    try:
        result = asyncio.run(go())
        assert result.outcome == "gateway_refused" and "connection time" in result.detail
        assert _everything(secret) == []                          # not even robots.txt reached it
    finally:
        secret.close()


def test_an_origin_cannot_pass_itself_off_as_a_refusal(tmp_path):
    """The refusal marker is the proxy's own word; an origin that sends the same header is not the proxy. Left in,
    it would turn any plain-http page into a 'resolves to a non-public address' refusal of the run's choosing."""
    body = b"<html><body><p>hello</p></body></html>"
    origin = Upstream(b"HTTP/1.1 200 OK\r\n" + f"{REFUSED_HEADER}: refused\r\n".encode() +
                      b"Content-Type: text/html\r\n" + f"Content-Length: {len(body)}\r\n".encode() +
                      b"Connection: close\r\n\r\n" + body)
    scraper = Scraper(Settings(data_dir=tmp_path, per_domain_interval_s=0.0), _rebinding_guard(1))

    async def go():
        port = await origin.start()
        try:
            return await scraper.http(f"http://127.0.0.1:{port}/")
        finally:
            await scraper.aclose()
            origin.server.close()
    got = asyncio.run(go())
    assert got.status == 200 and "hello" in got.html


def test_libcurl_skips_the_proxy_for_hosts_named_in_no_proxy(tmp_path, monkeypatch, caplog):
    """Why hosted and public mode refuse NO_PROXY at boot (tests/test_hosting.py): libcurl reads it by itself, and a
    host it names is connected to directly — past the proxy, so past the address check. If this ever fails, curl
    stopped doing that and the boot refusal can go."""
    asked: list[tuple[str, int]] = []
    site = Site({"/": (200, "<html><body>direct</body></html>"), "/robots.txt": (404, "")})
    port = int(site.base.rsplit(":", 1)[1])
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    scraper = Scraper(Settings(data_dir=tmp_path, per_domain_interval_s=0.0), _rebinding_guard(1))
    original = scraper._address_allowed

    async def spy(address, p):
        asked.append((address, p))
        return await original(address, p)
    scraper._address_allowed = spy          # type: ignore[method-assign]

    async def go():
        try:
            return await scraper.http(site.base + "/")
        finally:
            await scraper.aclose()
    try:
        with caplog.at_level("WARNING", logger="phiuto.scraping"):
            got = asyncio.run(go())
        assert got.status == 200 and "direct" in got.html
        assert asked == [], "the proxy was asked, so curl did not skip it"
        assert "NO_PROXY is set" in caplog.text        # local mode keeps it, and says what it costs
    finally:
        site.close()


def test_robots_txt_is_read_through_the_pinning_proxy_too(tmp_path):
    """The gateway reads robots.txt with its own HTTP client, after its own address check — the same gap as a page
    (a name that answered 'public' to the check and 'internal' to the connection) with a request to an internal
    address at the end of it. It goes through the proxy now, and a refusal there is a refusal of the origin — the
    same ``gateway_refused`` a page gets — not 'the site disallows us'."""
    site = Site({"/robots.txt": (200, "User-agent: *\nDisallow: /private\n"), "/": (200, "x")})
    port = int(site.base.rsplit(":", 1)[1])
    origin = f"http://localhost:{port}"

    def gateway(guard):
        gw = _gateway(tmp_path)                                    # its own address check is relaxed: the proxy decides
        gw.scraper._guard = guard                                  # type: ignore[union-attr]
        gw.scraper._egress_resolver = _resolver({"localhost": ["127.0.0.1"]}, [])   # type: ignore[union-attr]
        return gw

    async def allow(url: str) -> bool:
        return True

    async def read(gw, url=origin):
        try:
            return await gw._robots_allows(url + "/x")
        finally:
            await gw.aclose()
    try:
        # positive control: through the proxy, the rules arrive and are obeyed
        gw = gateway(allow)
        assert asyncio.run(read(gw, origin)) is True
        assert [hit["path"] for hit in site.seen] == ["/robots.txt"]
        # the connection-time check says no: nothing is sent, and the refusal is the gateway's, not robots'
        before = len(site.seen)
        gw = gateway(_rebinding_guard(port))
        with pytest.raises(GatewayRefused, match="at connection time"):
            asyncio.run(read(gw))
        assert len(site.seen) == before
        # and it is remembered for the run: the next page of that origin is refused without asking again
        async def twice():
            try:
                for _ in range(2):
                    with pytest.raises(GatewayRefused, match="at connection time"):
                        await gw._robots_allows(origin + "/y")
            finally:
                await gw.aclose()
        gw = gateway(_rebinding_guard(port))
        asyncio.run(twice())
        assert len(site.seen) == before
    finally:
        site.close()


def test_the_sellers_site_spider_connects_through_the_pinning_proxy_too(tmp_path):
    """crawl.py is a second fetcher (Scrapling's spider, its own curl session). A sub-domain of the seller's that
    answers 'public' to the gateway's check and 'internal' to the spider's connection used to be reached."""
    from phiuto.crawl import crawl_site
    site = Site({"/": (200, "<html><body><a href='/about'>About</a>" + "Vi tillverkar saker. " * 30 + "</body></html>"),
                 "/robots.txt": (404, "")})
    port = int(site.base.rsplit(":", 1)[1])

    def crawl(guard) -> list[dict]:
        scraper = Scraper(Settings(data_dir=tmp_path), guard)
        scraper._egress_resolver = _resolver({"rebind.test": ["127.0.0.1"]}, [])           # type: ignore[assignment]

        async def go():
            proxy = await scraper.egress_proxy_url()
            try:
                return await crawl_site(f"http://rebind.test:{port}/", "rebind.test", user_agent="PhiutoTest/0",
                                        politeness_s=0.0, max_pages=3, proxy=proxy)
            finally:
                await scraper.aclose()
        return asyncio.run(go())
    try:
        async def allow(url: str) -> bool:
            return True
        assert [p["url"] for p in crawl(allow)][:1] == [f"http://rebind.test:{port}/"]      # positive control
        before = len(site.seen)
        assert crawl(_rebinding_guard(port)) == []                                          # the connection-time check says no
        assert len(site.seen) == before                                                     # not even robots.txt reached it
    finally:
        site.close()


def _hostile_page(secret_port: int, attacker_port: int) -> str:
    return ("<html><head></head><body><div id=app></div><script>"
            "document.getElementById('app').innerHTML='<p>'+'Vi tillverkar saker. '.repeat(12)+'</p>';"
            f"fetch('http://rebind.test:{secret_port}/steal').catch(()=>{{}});"
            f"fetch('http://ok.test:{attacker_port}/ok.js').catch(()=>{{}});"
            "</script></body></html>")


async def _bare_visit(url: str, args: list[str]) -> None:
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=args)
        try:
            page = await browser.new_page()
            await page.goto(url)
            await page.wait_for_timeout(1500)
        finally:
            await browser.close()


def test_a_rendered_page_cannot_be_rebound_to_a_denied_address(tmp_path):
    secret = Site({"/steal": (200, "internal")})
    secret_port = int(secret.base.rsplit(":", 1)[1])
    helper = Site({"/ok.js": (200, "")})                     # an allowed host, reached by a name only DNS can answer
    helper_port = int(helper.base.rsplit(":", 1)[1])
    page = Site({"/": (200, _hostile_page(secret_port, helper_port)), "/robots.txt": (404, "")})
    try:
        # 1. the attack is real: a browser that resolves the names itself reaches the denied address
        rules = "--host-resolver-rules=MAP rebind.test 127.0.0.1, MAP ok.test 127.0.0.1"
        asyncio.run(_bare_visit(page.base + "/", [rules]))
        assert _everything(secret) == ["/steal"] and _everything(helper) == ["/ok.js"], "the fixture cannot see the attack"
        secret.seen.clear()
        helper.seen.clear()

        # 2. the production render tier: every name is resolved by the proxy, once, and judged there
        scraper = _scraper(tmp_path, secret_port, {"rebind.test": ["127.0.0.1"], "ok.test": ["127.0.0.1"]})

        async def render():
            try:
                return await scraper.browser(page.base + "/")
            finally:
                await scraper.aclose()
        got = asyncio.run(render())
        assert "Vi tillverkar saker" in got.html               # the page rendered
        assert _everything(secret) == []                            # the rebound name never connected
        assert _everything(helper) == ["/ok.js"]                    # a name the proxy resolved and allowed did
    finally:
        for site in (secret, helper, page):
            site.close()


def test_a_rendered_navigation_to_a_rebound_name_is_refused(tmp_path):
    secret = Site({"/": (200, "<html><body>internal</body></html>")})
    port = int(secret.base.rsplit(":", 1)[1])
    scraper = _scraper(tmp_path, port, {"rebind.test": ["127.0.0.1"]})

    async def go():
        try:
            await scraper.browser(f"http://rebind.test:{port}/")
        finally:
            await scraper.aclose()
    try:
        with pytest.raises(GatewayRefused, match="at connection time"):
            asyncio.run(go())
        assert _everything(secret) == []
    finally:
        secret.close()


# ── WebRTC ───────────────────────────────────────────────────────────────────

def _listeners():
    udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    udp.bind(("127.0.0.1", 0))
    udp.settimeout(0.2)
    tcp = socket.socket()
    tcp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    tcp.bind(("127.0.0.1", 0))
    tcp.listen(8)
    tcp.settimeout(0.2)
    got = {"udp": 0, "tcp": 0}
    stop = threading.Event()

    def loop():
        while not stop.is_set():
            try:
                udp.recv(2048)
                got["udp"] += 1
            except OSError:
                pass
            try:
                conn, _ = tcp.accept()
                got["tcp"] += 1
                conn.close()
            except OSError:
                pass
    threading.Thread(target=loop, daemon=True).start()
    return udp.getsockname()[1], tcp.getsockname()[1], got, stop, (udp, tcp)


def _webrtc_page(udp_port: int, tcp_port: int) -> str:
    return ("<html><body><p>" + "Vi tillverkar saker. " * 12 + "</p><script>"
            "try{const pc=new RTCPeerConnection({iceServers:["
            f"{{urls:'stun:127.0.0.1:{udp_port}'}},"
            f"{{urls:'turn:127.0.0.1:{tcp_port}?transport=tcp',username:'u',credential:'p'}}"
            "]});pc.createDataChannel('x');pc.createOffer().then(o=>pc.setLocalDescription(o));}catch(e){}"
            "</script></body></html>")


def test_a_rendered_page_cannot_send_webrtc_traffic_anywhere(tmp_path):
    def attempt(visit) -> dict[str, int]:
        # fresh listeners per attempt: STUN retransmits outlive the browser that sent them, and a datagram still
        # queued from one attempt must not be counted against the next
        udp_port, tcp_port, got, stop, sockets = _listeners()
        site = Site({"/": (200, _webrtc_page(udp_port, tcp_port))})
        try:
            visit(site.base + "/", tcp_port)
            return dict(got)
        finally:
            stop.set()
            for sock in sockets:
                sock.close()
            site.close()

    # 1. the attack is real: a bare browser sends STUN over UDP and opens TURN over TCP
    bare = attempt(lambda url, _tcp: asyncio.run(_bare_visit(url, [])))
    assert bare["udp"] > 0 and bare["tcp"] > 0, "the fixture cannot see WebRTC traffic"

    # 2. the production render tier: no UDP at all; TURN-over-TCP only through the proxy, which refuses it
    def production(url: str, tcp_port: int) -> None:
        scraper = _scraper(tmp_path, tcp_port, {})

        async def render():
            try:
                await scraper.browser(url)
                await asyncio.sleep(1.5)
            finally:
                await scraper.aclose()
        asyncio.run(render())
    assert attempt(production) == {"udp": 0, "tcp": 0}


# ── a reused tab is still guarded ────────────────────────────────────────────

def test_a_reused_tab_still_asks_the_guard_about_every_request(tmp_path):
    # Scrapling clears a pooled tab's routes each time it hands the tab out, so the guard is registered on every
    # fetch. A "register once per tab" optimisation (tried 2026-09-29) left every reused tab unguarded.
    site = Site({"/p": (200, "<html><body><p>" + "Hej. " * 50 + "</p><script src='/a.js'></script></body></html>"),
                 "/a.js": (200, "")})
    calls: list[str] = []

    async def guard(url: str) -> bool:
        if urlparse(url).path not in ("", "/"):              # the route guard's calls; the proxy asks about "/"
            calls.append(urlparse(url).path)
        return True
    scraper = Scraper(Settings(data_dir=tmp_path, render_tabs=1), guard)

    async def twice():
        try:
            await scraper.browser(site.base + "/p")
            first = len(calls)
            await scraper.browser(site.base + "/p")
            return first, len(calls) - first
        finally:
            await scraper.aclose()
    try:
        first, second = asyncio.run(twice())
        assert first > 0 and second == first
    finally:
        site.close()
