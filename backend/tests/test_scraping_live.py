"""The Scrapling tiers, for real: a local HTTP server, Scrapling's curl engine, and real Chromium.

No key and no internet — but nothing here is mocked. These are the tests that prove the two
postures differ on the wire, and that the browser tier cannot be turned against this machine.
"""

import asyncio
import http.server
import socket
import socketserver
import threading
import time
import zlib

import pytest

from phiuto.config import Settings
from phiuto.gateway import Gateway
from phiuto.scraping import Scraper, looks_blocked
from phiuto.store import Store

SPA = ("<html><head><title>SPA</title><script src='/a.js'></script><script src='/b.js'></script>"
       "<script src='/c.js'></script></head><body><div id=app></div><script>document.getElementById('app')"
       ".innerHTML='<h1>Renderad AB</h1><ul><li>Rendera Testsson — Hållbarhetschef</li></ul>'"
       "+'<p>'+'Vi tillverkar saker i vår egen fabrik. '.repeat(6)+'</p>';</script></body></html>")
WALL = "<html><head><title>Just a moment...</title></head><body>Checking your browser before accessing.</body></html>"


class Site:
    """A tiny site that records exactly what each client presented."""

    def __init__(self, pages: dict[str, tuple[int, str]]) -> None:
        self.seen: list[dict[str, str]] = []
        site = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):  # noqa: D102
                pass

            def do_GET(self):  # noqa: N802
                site.seen.append({"path": self.path, "ua": self.headers.get("User-Agent", ""),
                                  "referer": self.headers.get("Referer", "")})
                if self.path == "/redir":
                    self.send_response(302)
                    self.send_header("Location", "/plain")
                    self.end_headers()
                    return
                status, body = pages.get(self.path, (404, "not found"))
                data = body.encode()
                self.send_response(status)
                # Chromium refuses to install a Service Worker whose script is served as HTML, so
                # the type has to be right for the Service Worker test to be testing anything.
                ctype = ("text/plain" if self.path == "/robots.txt"
                         else "text/javascript" if self.path.endswith(".js")
                         else "text/html; charset=utf-8")
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        socketserver.TCPServer.allow_reuse_address = True
        self.server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def paths(self) -> list[str]:
        return [s["path"] for s in self.seen if s["path"] not in {"/robots.txt", "/favicon.ico"}]

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def site():
    s = Site({"/plain": (200, "<html><title>Plain</title><body><p>" + "Hej fran en vanlig sida. " * 10 + "</p></body></html>"),
              "/spa": (200, SPA), "/wall": (403, WALL), "/robots.txt": (200, "User-agent: *\nDisallow: /private\n"),
              "/a.js": (200, ""), "/b.js": (200, ""), "/c.js": (200, "")})
    yield s
    s.close()


def _gateway(tmp_path, **overrides) -> Gateway:
    settings = Settings(data_dir=tmp_path, per_domain_interval_s=0.0, **overrides)
    gw = Gateway(settings, Store(settings.db_path))

    async def allow_loopback(url: str) -> None:      # the ONLY policy relaxed: the test site lives on 127.0.0.1
        return None
    gw._check_url = allow_loopback                   # type: ignore[method-assign]
    gw.scraper._guard = lambda url: _true()          # type: ignore[union-attr]
    return gw


async def _true() -> bool:
    return True


def _run(gw: Gateway, url: str):
    async def go():
        try:
            return await gw.fetch(url, use_cache=False)
        finally:
            await gw.aclose()
    return asyncio.run(go())


def test_the_honest_tier_says_who_it_is_and_the_gateway_walks_the_redirect(site, tmp_path):
    gw = _gateway(tmp_path)
    result = _run(gw, site.base + "/redir")
    assert result.ok and result.tier == "http" and result.final_url.endswith("/plain")
    assert site.paths() == ["/redir", "/plain"] and gw.fetches == 2       # two hops, each one policy-checked
    for seen in site.seen:
        assert seen["ua"].startswith("PhiutoDemo/") and seen["referer"] == ""


def test_scraplings_own_defaults_are_evasive_which_is_why_the_honest_tier_overrides_them(site):
    from scrapling.fetchers import AsyncFetcher
    asyncio.run(AsyncFetcher.get(site.base + "/plain", timeout=10, retries=1))
    seen = site.seen[-1]
    assert seen["ua"].startswith("Mozilla/5.0") and "google.com" in seen["referer"]


def test_an_empty_javascript_shell_is_rendered_in_real_chromium(site, tmp_path):
    gw = _gateway(tmp_path)
    result = _run(gw, site.base + "/spa")
    assert result.ok and result.tier == "render" and gw.renders == 1
    assert "Rendera Testsson — Hållbarhetschef" in result.page.text       # exists only after the script ran
    browser = next(s for s in site.seen if s["path"] == "/spa" and "Chrome" in s["ua"])
    assert "compatible; PhiutoDemo/" in browser["ua"] and browser["referer"] == ""   # honest even when rendering


def test_rendering_is_capped_per_run(site, tmp_path):
    gw = _gateway(tmp_path, render_cap=0)
    result = _run(gw, site.base + "/spa")
    assert result.tier == "http" and gw.renders == 0 and "Rendera" not in result.page.text


def test_with_evasion_off_a_bot_wall_is_reported_not_climbed(site, tmp_path):
    gw = _gateway(tmp_path)
    result = _run(gw, site.base + "/wall")
    assert result.outcome == "blocked" and "not circumvented" in result.detail
    assert gw.blocked == 1 and gw.stealth_used == 0
    assert site.paths() == ["/wall"] and site.seen[-1]["ua"].startswith("PhiutoDemo/")   # asked once, honestly, and stopped


def test_with_evasion_on_the_same_wall_gets_the_impersonating_tiers(site, tmp_path):
    gw = _gateway(tmp_path, stealth=True)
    _run(gw, site.base + "/wall")
    assert gw.stealth_used == 1
    disguised = [s for s in site.seen if s["path"] == "/wall" and s["ua"].startswith("Mozilla/5.0") and "PhiutoDemo" not in s["ua"]]
    assert disguised and any("google.com" in s["referer"] for s in disguised)       # impersonation + spoofed referer


def test_robots_txt_holds_in_every_posture(site, tmp_path):
    for stealth in (False, True):
        gw = _gateway(tmp_path / str(stealth), stealth=stealth)
        assert _run(gw, site.base + "/private/page").outcome == "robots_refused"
    assert "/private/page" not in site.paths()


def test_a_rendered_page_cannot_make_the_browser_reach_a_private_address(site, tmp_path):
    """The browser engine has no SSRF rule of its own. The route guard installed through
    `page_setup` is what stops a hostile page using Chromium on this machine as a proxy."""
    secret = Site({"/steal.js": (200, "window.stolen=1")})
    hostile = ("<html><head><script src='/a.js'></script><script src='/b.js'></script><script src='/c.js'></script>"
               f"<script src='{secret.base}/steal.js'></script></head><body><div id=app></div></body></html>")
    attacker = Site({"/": (200, hostile), "/robots.txt": (404, ""), "/a.js": (200, ""), "/b.js": (200, ""), "/c.js": (200, "")})
    try:
        for guarded, expected in ((False, ["/steal.js"]), (True, [])):   # first prove the attack works unguarded
            secret.seen.clear()
            gw = _gateway(tmp_path / str(guarded))
            if guarded:
                async def guard(url: str) -> bool:
                    return not url.startswith(secret.base)
                gw.scraper._guard = guard            # type: ignore[union-attr]
            _run(gw, attacker.base + "/")
            assert secret.paths() == expected
    finally:
        secret.close()
        attacker.close()


def test_a_service_worker_cannot_be_used_to_reach_a_private_address(tmp_path):
    """The sibling of the test above, for the hole `page.route` cannot cover: Playwright
    documents that page-level routes do not see Service Worker traffic, and a worker outlives
    the page that registered it. Reproduced before the fix — the worker fetched the private
    fixture with neither the route guard nor the deny-list consulted."""
    secret = Site({"/steal.js": (200, "window.stolen=1")})
    worker = ("self.addEventListener('install', e => { e.waitUntil("
              f"fetch('{secret.base}/steal.js', {{mode: 'no-cors'}}).catch(() => {{}})"
              ".then(() => self.skipWaiting())); });")
    # A shell, so the gateway escalates to the browser tier at all; the script then registers the
    # worker and waits for it to activate, which only happens after the worker's own fetch settled.
    hostile = ("<html><head></head><body><div id=app></div><script>"
               "document.getElementById('app').innerHTML='<p>'+'Vi tillverkar saker. '.repeat(12)+'</p>';"
               "document.documentElement.setAttribute('data-sw', typeof navigator.serviceWorker);"
               "if (navigator.serviceWorker) navigator.serviceWorker.register('/sw.js')"
               ".then(() => navigator.serviceWorker.ready).then(() => fetch('/done'));"
               "</script></body></html>")
    attacker = Site({"/": (200, hostile), "/sw.js": (200, worker), "/done": (200, "ok"), "/robots.txt": (404, "")})
    try:
        gw = _gateway(tmp_path)

        async def guard(url: str) -> bool:
            return not url.startswith(secret.base)
        gw.scraper._guard = guard                # type: ignore[union-attr]
        result = _run(gw, attacker.base + "/")
        assert gw.renders == 1                   # the browser tier really ran
        assert 'data-sw="undefined"' in result.html    # registration was gone before page script ran
        assert secret.paths() == []
    finally:
        secret.close()
        attacker.close()


def test_the_render_tier_re_runs_robots_for_a_url_the_page_navigates_itself_to(tmp_path):
    """`_via_browser` re-checked the SSRF rules on the browser's own final URL but not robots.txt,
    so a page could walk itself into a disallowed path and have the body kept and stored."""
    shell = ("<html><head><title>Shell</title></head><body><div id=app></div>"
             "<script>location.replace('/private/secret');</script></body></html>")
    target = Site({"/": (200, shell),
                   "/private/secret": (200, "<html><body><p>" + "Hemlig adminsida. " * 30 + "</p></body></html>"),
                   "/robots.txt": (200, "User-agent: *\nDisallow: /private\n")})
    try:
        gw = _gateway(tmp_path)
        result = _run(gw, target.base + "/")
    finally:
        target.close()
    assert "Hemlig adminsida" not in result.html
    assert "/private/secret" not in result.final_url


def test_the_live_http_tier_stops_reading_at_the_size_cap(tmp_path):
    """`fetch_max_bytes` used to bite only on the httpx branch, which production never takes: a
    live Gateway holds a Scraper, so every hop went through curl_cffi, which buffered and decoded
    the whole body before anything here could object. Real socket, real curl engine."""
    huge = Site({"/huge": (200, "<html><body>" + "x" * 3_000_000 + "</body></html>"), "/robots.txt": (404, "")})
    try:
        scraper = Scraper(Settings(data_dir=tmp_path, fetch_max_bytes=50_000), lambda url: _true())
        got = asyncio.run(scraper.http(huge.base + "/huge"))
        assert got.status == 200 and got.truncated
        assert len(got.html) < 1_000_000          # cut off mid-flight, not buffered whole

        gw = _gateway(tmp_path / "gw", fetch_max_bytes=50_000)
        assert _run(gw, huge.base + "/huge").outcome == "too_large"
    finally:
        huge.close()


class Stream:
    """An origin that streams a body with no Content-Length — plain, or gzip that inflates far past what crosses the wire —
    and counts, per connection, the bytes it managed to send before the client went away."""

    def __init__(self, kind: str, offered_mb: int) -> None:
        self.sent: list[int] = []
        self.finished = threading.Event()
        self.server = socket.socket()
        self.server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server.bind(("127.0.0.1", 0))
        self.server.listen(8)
        self.base = f"http://127.0.0.1:{self.server.getsockname()[1]}"
        threading.Thread(target=self._serve, args=(kind, offered_mb), daemon=True).start()

    def _serve(self, kind: str, offered_mb: int) -> None:
        while True:
            try:
                conn, _ = self.server.accept()
            except OSError:
                return
            sent = 0
            try:
                if b"/robots.txt" in conn.recv(65536).split(b"\r\n", 1)[0]:
                    conn.sendall(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                    continue
                if kind == "plain":
                    conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nConnection: close\r\n\r\n<html><body>")
                    for _ in range(offered_mb * 16):
                        conn.sendall(b"x" * 65536)
                        sent += 65536
                else:
                    conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Encoding: gzip\r\n"
                                 b"Connection: close\r\n\r\n")
                    deflate = zlib.compressobj(9, zlib.DEFLATED, 31)
                    for _ in range(offered_mb):
                        data = deflate.compress(b"\0" * (1 << 20))
                        conn.sendall(data)
                        sent += len(data)
            except OSError:
                pass
            finally:
                conn.close()
            self.sent.append(sent)
            self.finished.set()

    def close(self) -> None:
        self.server.close()


async def _http_once(scraper: Scraper, url: str):
    try:
        return await scraper.http(url)
    finally:
        await scraper.aclose()


@pytest.mark.parametrize("kind", ["plain", "gzip"])
def test_the_size_cap_stops_the_transfer_itself_not_only_what_is_kept(tmp_path, kind):
    """curl_cffi 0.16 ignores a short return from the write callback — it warns and reads on — so the cap kept 50 KB while
    the origin sent all of a 100 MB body, and a gzip bomb inflated until the fetch timed out (review 2026-10-06). What
    the ORIGIN sent is counted at the origin, through the run's egress proxy as production fetches."""
    origin = Stream(kind, offered_mb=64 if kind == "plain" else 4000)
    try:
        scraper = Scraper(Settings(data_dir=tmp_path, fetch_max_bytes=50_000, fetch_timeout_s=6.0), lambda url: _true())
        started = time.perf_counter()
        got = asyncio.run(_http_once(scraper, origin.base + "/big"))
        took = time.perf_counter() - started
        assert got.status == 200 and got.truncated and len(got.html) < 1_000_000
        assert took < 3.0, took                                           # read on, the bomb inflates until the timeout
        assert origin.finished.wait(10)
        if kind == "plain":
            assert origin.sent[0] < 16 * 1024 * 1024, origin.sent          # 64 MB on offer; socket buffers aside, none sent
        gw = _gateway(tmp_path / "gw", fetch_max_bytes=50_000, fetch_timeout_s=6.0)
        assert _run(gw, origin.base + "/big").outcome == "too_large"
    finally:
        origin.close()


def test_the_network_guard_refuses_every_non_public_target():
    from phiuto.scraping import is_public_network_target
    cache: dict[str, bool] = {}
    for url in ("http://127.0.0.1/", "http://localhost:5432/", "http://169.254.169.254/latest/meta-data/",
                "http://10.0.0.8/", "http://192.168.1.1/admin", "http://[::1]/", "http://printer.local/"):
        assert asyncio.run(is_public_network_target(url, cache)) is False, url


def test_block_detection_does_not_mistake_a_normal_page_for_a_wall():
    assert looks_blocked(403, WALL) and looks_blocked(503, "<html>Attention Required! | Cloudflare</html>")
    assert looks_blocked(200, "<html><title>Just a moment...</title></html>")
    assert not looks_blocked(200, "<html><body>" + "We make access control systems. " * 300 + "access denied is a feature</body></html>")
    assert not looks_blocked(404, "<html><body>" + "Sidan finns inte. " * 200 + "</body></html>")


def test_a_scraper_without_a_browser_degrades_instead_of_failing(tmp_path, monkeypatch):
    import scrapling.fetchers as fetchers

    class Broken:
        def __init__(self, **kwargs):
            raise RuntimeError("Executable doesn't exist")
    monkeypatch.setattr(fetchers, "AsyncDynamicSession", Broken)
    scraper = Scraper(Settings(data_dir=tmp_path), _true)       # type: ignore[arg-type]
    from phiuto.scraping import ScrapingUnavailable
    with pytest.raises(ScrapingUnavailable, match="scrapling install"):
        asyncio.run(scraper.browser("http://example.com/"))


BOMB = ("<html><head><title>x</title></head><body><div id=app></div><script>"
        # the page lies to every script that measures it from inside the page: the getters it can redefine report a tiny DOM
        "Document.prototype.getElementsByTagName=function(){return {length:1}};"
        "Document.prototype.querySelectorAll=function(){return {length:1}};"
        "Object.defineProperty(Node.prototype,'textContent',{get:function(){return 'x'},configurable:true});"
        "var a=document.getElementById('app');"
        "for(var i=0;i<400;i++){var d=document.createElement('div');d.appendChild(document.createTextNode('Vi tillverkar saker '+i));a.appendChild(d)}"
        "</script></body></html>")


def test_a_page_that_lies_about_its_own_size_is_still_measured_and_emptied(tmp_path, monkeypatch):
    """egress-02: the size guard used to run in the PAGE's world, where the page can redefine ``getElementsByTagName`` and
    ``textContent``; a page that did so was never measured and was read whole. The guard now runs in an isolated world of
    its own, whose copies of those functions the page cannot reach. Real Chromium, the path production takes."""
    from phiuto import scraping
    monkeypatch.setattr(scraping, "_DOM_NODES_MAX", 100)
    bomb = Site({"/bomb": (200, BOMB), "/robots.txt": (404, "")})
    try:
        scraper = Scraper(Settings(data_dir=tmp_path), lambda url: _true())      # type: ignore[arg-type]
        got = asyncio.run(_render_once(scraper, bomb.base + "/bomb"))
        assert got.truncated is True and got.html == ""
    finally:
        bomb.close()


async def _render_once(scraper: Scraper, url: str):
    try:
        return await scraper.browser(url)
    finally:
        await scraper.aclose()


def test_a_page_whose_size_cannot_be_measured_is_not_read(tmp_path, monkeypatch):
    """egress-02: Scrapling logs and swallows an exception raised in ``page_action``, so a measurement that failed used to mean
    the guard was skipped and the page read whole. It now means the page is not used."""
    from phiuto import scraping

    async def broken(page, function, *, empty):
        raise RuntimeError("the measuring session died")
    monkeypatch.setattr(scraping, "_measure_dom", broken)
    plain = Site({"/plain": (200, "<html><body><p>" + "Hej fran en vanlig sida. " * 10 + "</p></body></html>"), "/robots.txt": (404, "")})
    try:
        scraper = Scraper(Settings(data_dir=tmp_path), lambda url: _true())      # type: ignore[arg-type]
        got = asyncio.run(_render_once(scraper, plain.base + "/plain"))
        assert got.truncated is True and got.html == ""
    finally:
        plain.close()


def test_an_ordinary_page_is_measured_in_the_isolated_world_and_read_whole(tmp_path):
    plain = Site({"/plain": (200, "<html><body><p>" + "Hej fran en vanlig sida. " * 10 + "</p></body></html>"), "/robots.txt": (404, "")})
    try:
        scraper = Scraper(Settings(data_dir=tmp_path), lambda url: _true())      # type: ignore[arg-type]
        got = asyncio.run(_render_once(scraper, plain.base + "/plain"))
        assert got.truncated is False and "Hej fran en vanlig sida" in got.html
    finally:
        plain.close()
