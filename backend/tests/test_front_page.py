"""A company's front page at the address it really has (``gateway.front_page``): what settles the question, and what is only
nobody there.

The real curl tier, robots.txt reader and egress proxy; the network behind the proxy is a table: a name resolves to a
made-up public address, and an address and port lead to a server on loopback or to nothing."""

from __future__ import annotations

import asyncio
import socket
from typing import Any, Awaitable, Callable

import pytest

from phiuto.config import Settings
from phiuto.gateway import FetchResult, Gateway, front_page
from phiuto.store import Store

_connect = asyncio.open_connection
Answer = Callable[[str, asyncio.StreamWriter], Awaitable[None]]


def says(status: int, body: bytes = b"", *, length: int | None = None, robots: bool = True, **headers: str) -> Answer:
    """A server that answers every page with this, and has no robots.txt — or hangs up when asked for one."""
    async def answer(path: str, writer: asyncio.StreamWriter) -> None:
        if path == "/robots.txt":
            writer.write(b"HTTP/1.1 404 No\r\nContent-Length: 0\r\nConnection: close\r\n\r\n" if robots else b"")
            return
        more = "".join(f"{name.replace('_', '-')}: {value}\r\n" for name, value in headers.items())
        writer.write(f"HTTP/1.1 {status} X\r\nContent-Type: text/html\r\nConnection: close\r\n{more}"
                     f"Content-Length: {len(body) if length is None else length}\r\n\r\n".encode() + body)
    return answer


PAGE = says(200, b"<html><body>" + b"<p>We build docks and piers for marinas.</p>" * 10 + b"</body></html>")


async def _no_tls(path: str, writer: asyncio.StreamWriter) -> None:
    writer.write(b"HTTP/1.1 400 Bad Request\r\n\r\n")


class Net:
    """``servers`` maps "host:port" to an answer; ``names`` are hosts that resolve though nothing listens there."""

    def __init__(self, servers: dict[str, Answer], *names: str) -> None:
        self.servers, self.asked = servers, []
        hosts = dict.fromkeys([key.partition(":")[0] for key in servers] + list(names))
        self.addresses = {host: f"93.184.216.{n}" for n, host in enumerate(hosts, 10)}

    async def _serve(self, host: str, answer: Answer, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            asked = (await reader.read(8192)).split(b"\r\n")[0].split(b" ")
            path = asked[1].decode("latin-1") if asked[0] == b"GET" else ""             # or the first bytes of TLS
            self.asked.append(host + path)
            await answer(path, writer)
            await writer.drain()
        finally:
            writer.close()

    async def front_page(self, tmp_path, monkeypatch, url: str, told: list[dict[str, Any]] | None = None,
                         busy: bool = False) -> FetchResult:
        ports: dict[tuple[str, int], int] = {}
        running = []
        for key, answer in self.servers.items():
            host, _, port = key.partition(":")
            server = await asyncio.start_server(
                lambda r, w, host=host, answer=answer: self._serve(host, answer, r, w), "127.0.0.1", 0)
            running.append(server)
            ports[self.addresses[host], int(port)] = server.sockets[0].getsockname()[1]

        async def connect(address: str, port: int, **kw: Any):
            if address not in self.addresses.values():
                return await _connect(address, port, **kw)                      # the client's own way to the proxy
            if (address, port) not in ports:
                raise ConnectionRefusedError
            return await _connect("127.0.0.1", ports[address, port], **kw)

        async def lookup(host: str, port: int | None):
            if host not in self.addresses:
                raise socket.gaierror(socket.EAI_NONAME, "no such name")
            return [(2, 1, 6, "", (self.addresses[host], port or 0))]

        settings = Settings(data_dir=tmp_path, per_domain_interval_s=0.0, render=False)
        gw = Gateway(settings, Store(settings.db_path))
        gw.on_fetch = (told if told is not None else []).append
        monkeypatch.setattr(asyncio, "open_connection", connect)
        gw.resolver._lookup = lookup                                                    # type: ignore[assignment]
        if busy:
            await gw.scraper.egress_proxy_url()                                         # type: ignore[union-attr]
            gw.scraper._egress._max = 0                                                 # type: ignore[union-attr]
        try:
            return await front_page(gw, url)
        finally:
            await gw.aclose()
            for server in running:
                server.close()


@pytest.mark.parametrize("answer", [
    says(403, b"Access denied"),
    says(403, b"Access denied", length=5000),                               # a refusal cut short is a refusal
    says(403, b"not gzip at all", Content_Encoding="gzip"),
    says(200, b"<p>x</p>", length=5000),                                    # half a page is still their server's word
    says(301, Location="http://moved-to-a-name-that-is-gone.test/"),
    says(301, Location="http://[bad"),
    says(403, b"Access denied", robots=False),                              # a bot filter that hangs up on robots.txt
], ids=["refused", "refusal cut short", "refusal garbled", "page cut short", "moved to nowhere", "moved to nonsense",
        "robots dropped"])
def test_whoever_answers_first_settles_it_however_the_answer_ends(tmp_path, monkeypatch, answer):
    """These were taken for "nobody there", and the site's other name was asked: a refusal gone around."""
    net = Net({"acme.test:80": answer, "www.acme.test:80": PAGE})
    page = asyncio.run(net.front_page(tmp_path, monkeypatch, "http://acme.test/"))
    assert not page.ok and not page.unreached
    assert net.asked and not any(path.startswith("www.") for path in net.asked)


@pytest.mark.parametrize("asked,servers,names,lands", [
    ("https://acme.test/", {"acme.test:80": PAGE}, ("www.acme.test",), "http://acme.test/"),            # no https at all
    ("https://acme.test/", {"acme.test:443": _no_tls, "www.acme.test:80": PAGE}, (), "http://www.acme.test/"),
    ("https://acme.test/", {"www.acme.test:80": PAGE}, (), "http://www.acme.test/"),                    # no such name
    ("http://www.acme.test/", {"www.acme.test:80": says(301, Location="https://www.acme.test/"), "acme.test:80": PAGE}, (),
     "http://acme.test/"),                                              # it leads to its own https address, which is dead
], ids=["closed port", "no tls", "no such name", "redirect to a dead https"])
def test_where_nobody_answers_the_sites_other_address_is_asked(tmp_path, monkeypatch, asked, servers, names, lands):
    page = asyncio.run(Net(servers, *names).front_page(tmp_path, monkeypatch, asked))
    assert page.ok and page.final_url == lands


def test_a_name_that_does_not_exist_is_looked_up_once_and_told_as_one_failure(tmp_path, monkeypatch):
    """Guessed domains are mostly nobody's: four rows and four failed pages for each made a run look broken."""
    told: list[dict[str, Any]] = []
    page = asyncio.run(Net({}).front_page(tmp_path, monkeypatch, "https://guessed.test/", told))
    assert page.unreached and page.url == "https://guessed.test/" and "(DNS)" in page.detail
    assert [(row["url"], row["meta"]) for row in told] == [("https://guessed.test/", {}),
                                                           ("https://www.guessed.test/", {"repeat": True})]


@pytest.mark.parametrize("url", ["https://acme.test/", "http://acme.test/"])
def test_our_own_proxy_being_busy_says_nothing_about_the_site(tmp_path, monkeypatch, url):
    told: list[dict[str, Any]] = []
    page = asyncio.run(Net({"acme.test:80": PAGE}, "www.acme.test").front_page(tmp_path, monkeypatch, url, told, busy=True))
    assert not page.ok and page.transient and not page.unreached and len(told) == 1


WORDS = "".join(f"<p>We build docks and piers for marina number {n}.</p>" for n in range(10))


@pytest.mark.parametrize("splash", [
    '<a href="/sv/">Svenska</a> <a href="/en/">English</a>',
    '<a href="/">Acme</a> <a href="https://partner.test/">Partner</a> <a href="/empty">x</a> <a href="/sv/">Enter</a>',
    '<head><meta http-equiv="Refresh" content="0; URL=\'/sv/\'"></head>',
    '<a href="/cookies">Cookies</a> <a href="/om/integritet">Så behandlar vi uppgifter</a> <a href="/sv/">Till sidan</a>',
], ids=["a choice of language", "a splash", "sent on by the page", "its legal notices first"])
def test_a_front_page_that_says_nothing_is_read_one_page_further(splash):
    """These companies were turned away as "Website fetched but unreadable"."""
    pages = {"https://acme.test/": splash, "https://acme.test/sv/": WORDS, "https://acme.test/en/": WORDS,
             "https://acme.test/cookies": WORDS, "https://acme.test/om/integritet": WORDS}
    asked: list[str] = []

    class Site:
        async def fetch(self, url: str, *, again: bool = False) -> FetchResult:
            asked.append(url)
            return FetchResult(url=url, final_url=url, status=200, html=f"<html><body>{pages.get(url, '')}</body></html>")

    page = asyncio.run(front_page(Site(), "https://acme.test/"))
    assert page.final_url == "https://acme.test/sv/" and not [url for url in asked if "partner" in url]
    pages.update({"https://acme.test/": "".join(f'<a href="/{n}">{n}</a>' for n in range(9))})
    asked.clear()
    page = asyncio.run(front_page(Site(), "https://acme.test/"))
    assert page.final_url == "https://acme.test/" and len(asked) == 3, "two pages further, then it is what it is"
    asked.clear()
    pages["https://acme.test/"] = splash + WORDS
    assert asyncio.run(front_page(Site(), "https://acme.test/")).final_url == "https://acme.test/" and len(asked) == 1
