"""What a page rendered in Chromium can do to the server that renders it — the resources, not the addresses.

The addresses are tests/test_security_egress.py. These are the rest of what three independent reviewers found by
running hostile pages through the production path (Scraper.browser, real Chromium, loopback only, 2026-09-29):
a page that writes gigabytes to the shared /tmp, builds a DOM that costs the Python process gigabytes, spins after
it has loaded so nothing ever returns, or asks for a host on the deny-list in a spelling the browser's own blocklist
does not match.
"""

import asyncio
import os
import pathlib
import socket
import tempfile
import threading
import http.server
import socketserver
from typing import Any

import pytest

from phiuto import gateway as gateway_module
from phiuto import scraping
from phiuto.config import Settings
from phiuto.gateway import Gateway
from phiuto.scraping import Fetched, Scraper, ScrapingUnavailable, _tree_size, is_public_address
from phiuto.store import Store
from tests.test_security_egress import _resolver

BODY = "<p>" + "Vi tillverkar saker i var egen fabrik. " * 12 + "</p>"


class Origin:
    """A page server on loopback: every path is a canned (content type, body) or a callable that streams."""

    def __init__(self, pages: dict[str, object]) -> None:
        self.seen: list[str] = []
        self.pages = pages                                   # a test may fill it in once it knows the port
        origin = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"

            def log_message(self, *args):
                pass

            def do_GET(self):  # noqa: N802
                origin.seen.append(self.path)
                page = origin.pages.get(self.path)
                if callable(page):
                    page(self)
                    return
                ctype, body = page if page else ("text/plain", "not found")
                data = body.encode() if isinstance(body, str) else body
                self.send_response(200 if page else 404)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                try:
                    self.wfile.write(data)
                except OSError:
                    pass

        socketserver.TCPServer.allow_reuse_address = True
        self.server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


def _shell(script: str) -> tuple[str, str]:
    """A JavaScript shell: content only a browser produces, so the gateway would escalate to this tier."""
    return ("text/html", f"<html><body><div id=app></div><script>document.getElementById('app').innerHTML={BODY!r};"
                         f"{script}</script></body></html>")


def _scraper(tmp_path, origin: Origin, names: dict[str, list[str]] | None = None, **settings) -> Scraper:
    """A scraper whose proxy connects only to the test origin (the one address of it the policy names) and resolves
    the names a page uses to loopback; the guard the route asks is permissive, as for a public host."""
    async def guard(url: str) -> bool:
        return True
    scraper = Scraper(Settings(data_dir=tmp_path, per_domain_interval_s=0.0, **settings), guard)

    async def only_the_origin(address: str, port: int) -> bool:
        return address == "127.0.0.1" and port == origin.port
    scraper._address_allowed = only_the_origin          # type: ignore[method-assign]
    scraper._egress_resolver = _resolver({"ok.test": ["127.0.0.1"], "deny.test": ["127.0.0.1"], **(names or {})}, [])
    return scraper


def _run(scraper: Scraper, url: str):
    async def go():
        try:
            return await scraper.browser(url)
        finally:
            await scraper.aclose()
    return asyncio.run(go())


@pytest.fixture
def scratch(tmp_path, monkeypatch):
    """The directory Chromium's driver, and this process, put temporary files in — one that can be measured."""
    directory = tmp_path / "tmp"
    directory.mkdir()
    monkeypatch.setenv("TMPDIR", str(directory))
    monkeypatch.setattr(tempfile, "tempdir", str(directory))
    return directory


# ── disk ─────────────────────────────────────────────────────────────────────

def _endless_attachment(handler) -> None:
    handler.send_response(200)
    handler.send_header("Content-Type", "application/octet-stream")
    handler.send_header("Content-Disposition", "attachment; filename=x.bin")
    handler.end_headers()
    chunk = os.urandom(1 << 20)
    try:
        for _ in range(48):                                  # 48 MB on offer: a stand-in for as much as it likes
            handler.wfile.write(chunk)
    except OSError:
        pass


def test_a_page_cannot_make_the_browser_download_to_the_servers_disk(tmp_path, scratch):
    origin = Origin({"/": _shell("const f=document.createElement('iframe');f.src='/big.bin';document.body.appendChild(f);"),
                     "/big.bin": _endless_attachment})

    async def go():
        scraper = _scraper(tmp_path, origin, render_timeout_s=8.0)
        try:
            got = await scraper.browser(f"http://ok.test:{origin.port}/")
            await asyncio.sleep(1.0)
            # measured with the browser still open: Playwright deletes what it kept when it closes. The profile is
            # not counted here (a browser's own files); what a download leaves is in playwright-artifacts-*.
            return got.status, sum(_tree_size(str(path)) for path in scratch.glob("playwright-artifacts-*"))
        finally:
            await scraper.aclose()
    try:
        status, on_disk = asyncio.run(go())
        assert status == 200 and "/big.bin" in origin.seen                       # the page really asked for it
        assert on_disk < 4 * 1024 * 1024                                          # and nothing of it was kept (48 MB written before)
    finally:
        origin.close()


def _slow(handler) -> None:
    """Answers after 15 s: one fetch of it keeps a render from reaching network idle."""
    threading.Event().wait(15)
    try:
        handler.send_response(200)
        handler.send_header("Content-Length", "2")
        handler.end_headers()
        handler.wfile.write(b"ok")
    except OSError:
        pass


def test_a_page_that_fills_the_browsers_profile_is_stopped_within_its_render(tmp_path, scratch, monkeypatch):
    """Within ONE render: a page that writes 1 MB of IndexedDB every 100 ms (60 MB if nothing stops it) while a fetch
    keeps the render going. The watcher kills the browser under it, so the render fails, early, with the profile near
    the bound. (Review 2026-10-07: the old test read the bookkeeping by a key it no longer has, and stayed green with
    the watcher switched off.)"""
    monkeypatch.setattr(scraping, "_PROFILE_MAX_BYTES", 12 * 1024 * 1024)
    monkeypatch.setattr(scraping, "_PROFILE_POLL_S", 0.3)
    fill = ("fetch('/slow').catch(()=>{});(async()=>{const req=indexedDB.open('x',1);"
            "req.onupgradeneeded=()=>req.result.createObjectStore('s');"
            "const db=await new Promise(r=>req.onsuccess=()=>r(req.result));const buf=new Uint8Array(1<<20);"
            "for(let i=0;i<60;i++){for(let j=0;j<buf.length;j+=65536)crypto.getRandomValues(buf.subarray(j,j+65536));"
            "await new Promise((res,rej)=>{const tx=db.transaction('s','readwrite');tx.objectStore('s').put(buf.slice(),'k'+i);"
            "tx.oncomplete=res;tx.onerror=()=>rej(tx.error)}).catch(()=>{});await new Promise(r=>setTimeout(r,100));}})()")
    origin = Origin({"/": _shell(fill), "/slow": _slow, "/plain": ("text/html", "<html><body>" + BODY + "</body></html>")})
    peak = [0]

    async def go():
        scraper = _scraper(tmp_path, origin, render_timeout_s=10.0)
        done = asyncio.Event()

        async def measure():                                  # the profile, from outside, all through the render
            while not done.is_set():
                for path in scratch.iterdir():
                    if path.name.startswith("phiuto-chromium-"):
                        peak[0] = max(peak[0], await asyncio.to_thread(_tree_size, str(path)))
                await asyncio.sleep(0.1)
        measuring = asyncio.create_task(measure())
        try:
            started = asyncio.get_running_loop().time()
            try:
                await scraper.browser(f"http://ok.test:{origin.port}/")
                outcome = "returned"
            except Exception as exc:                          # TargetClosedError, or the scraper's own on a closed tab
                outcome = type(exc).__name__
            took = asyncio.get_running_loop().time() - started
            done.set()
            await measuring
            again = await scraper.browser(f"http://ok.test:{origin.port}/plain")      # a fresh browser, a fresh profile
            return outcome, took, again.status
        finally:
            done.set()
            await scraper.aclose()
    try:
        outcome, took, status = asyncio.run(asyncio.wait_for(go(), 120))
        assert outcome != "returned" and took < 8, (outcome, took)                     # killed under the render
        assert peak[0] < 24 * 1024 * 1024, f"the profile reached {peak[0] >> 20} MB"    # 12 MB bound, polled every 0.3 s
        assert status == 200
        assert not [p for p in scratch.iterdir() if p.name.startswith("phiuto-chromium-")]      # nothing left after aclose
    finally:
        origin.close()


# ── memory and time ──────────────────────────────────────────────────────────

def test_a_dom_larger_than_any_page_we_read_is_emptied_and_reported_not_read():
    bomb = _shell("document.body.insertAdjacentHTML('beforeend','<p>x</p>'.repeat(%d));" % (scraping._DOM_NODES_MAX + 20_000))
    origin = Origin({"/": bomb})
    try:
        got = _run(_scraper(pathlib.Path(tempfile.mkdtemp()), origin, render_timeout_s=20.0), f"http://ok.test:{origin.port}/")
        assert got.truncated and got.html == "" and got.status == 200
    finally:
        origin.close()


_UNSEEN_BULK = {        # where a page can keep bulk that is markup, not text: all of it in what page.content() reads
    "comment": "document.body.appendChild(document.createComment(big))",
    "attribute": "document.body.setAttribute('data-a', big)",
    "root_attribute": "document.documentElement.setAttribute('data-a', big)",
    "template": "var t = document.createElement('template'); t.innerHTML = '<p>' + big + '</p>'; document.body.appendChild(t)",
    "doctype": "var t = document.implementation.createDocumentType('html', big, ''); "
               "document.doctype ? document.replaceChild(t, document.doctype) : document.insertBefore(t, document.documentElement)",
}


@pytest.mark.parametrize("where", sorted(_UNSEEN_BULK))
def test_bulk_a_text_measure_cannot_see_is_measured_and_never_read_into_the_server(tmp_path, monkeypatch, where):
    """The guard measured elements and ``textContent``; Scrapling then reads ``page.content()``, the markup, where
    comments, attribute values, ``<template>`` contents and the doctype are and text is not (review 2026-10-06: 48 MB
    read into this process, 1.9 GB of it). What crosses into the server is counted at Scrapling's own read."""
    from scrapling.engines.toolbelt.convertor import ResponseFactory
    read: list[int] = []
    real = ResponseFactory._get_async_page_content.__func__

    async def counted(cls, page, max_retries=20):
        content = await real(cls, page, max_retries)
        read.append(len(content))
        return content
    monkeypatch.setattr(ResponseFactory, "_get_async_page_content", classmethod(counted))
    origin = Origin({"/": _shell(f"var big = 'x'.repeat({1 << 20}); {_UNSEEN_BULK[where]};")})
    try:
        got = _run(_scraper(tmp_path, origin, fetch_max_bytes=50_000), f"http://ok.test:{origin.port}/")
        assert got.truncated and got.html == ""
        assert read and max(read) < 100_000, read            # 1 MB on offer, less than twice the cap read
    finally:
        origin.close()


def test_the_gateway_keeps_the_honest_result_when_the_browser_reports_a_dom_bomb(tmp_path):
    settings = Settings(data_dir=tmp_path, per_domain_interval_s=0.0)
    gw = Gateway(settings, Store(settings.db_path))

    async def bomb(url, *, stealth=False):
        return Fetched(status=200, final_url=url, html="", truncated=True, tier="render")

    async def go():
        gw.scraper.browser = bomb                                         # type: ignore[union-attr, method-assign]
        base = gateway_module.FetchResult(url="https://shell.example/", final_url="https://shell.example/", status=200,
                                          html="<html><body><div id=app></div></body></html>")
        try:
            return await gw._via_browser(base, stealth=False)
        finally:
            await gw.aclose()
    assert asyncio.run(go()) is None


def test_a_page_that_spins_after_it_loads_cannot_hold_the_run(tmp_path, scratch, monkeypatch):
    monkeypatch.setattr(scraping, "_RENDER_GRACE_S", 1.5)
    spin = _shell("addEventListener('load',()=>setTimeout(()=>{for(;;){}},10))")
    origin = Origin({"/": spin, "/plain": ("text/html", "<html><body>" + BODY + "</body></html>")})

    async def go():
        scraper = _scraper(tmp_path, origin, render_timeout_s=3.0)
        try:
            started = asyncio.get_running_loop().time()
            with pytest.raises(asyncio.TimeoutError):
                await scraper.browser(f"http://ok.test:{origin.port}/")
            took = asyncio.get_running_loop().time() - started
            killed = scraper._dynamic is None                                  # the spinning browser is gone
            again = await scraper.browser(f"http://ok.test:{origin.port}/plain")   # the next render starts a fresh one
            return took, killed, again.status
        finally:
            await scraper.aclose()
    try:
        took, killed, status = asyncio.run(asyncio.wait_for(go(), 120))
        assert took < 40 and killed and status == 200                         # it was: never
    finally:
        origin.close()


def _hang(handler) -> None:
    """Answers the request line and headers, then never sends the body (a server that stalls, not a page that spins)."""
    handler.send_response(200)
    handler.send_header("Content-Type", "text/plain")
    handler.send_header("Content-Length", "100000")
    handler.end_headers()
    try:
        handler.wfile.flush()
        threading.Event().wait(60)
    except OSError:
        pass


def test_a_page_that_stalls_on_a_body_after_it_loads_cannot_hold_the_run(tmp_path, scratch, monkeypatch):
    """After load the page asks synchronously for a body that never comes: its renderer is held, and nothing Playwright
    times out is waiting on it — the render deadline (render_timeout_s + _RENDER_GRACE_S) is what ends the render, and the
    next one, on a browser of its own, works. (The version before 2026-10-07 stalled the document itself, which
    Playwright's own navigation timeout ends first: a deadline of +600 s passed it. Measured here: 6.8 s, and 31 s with it.)"""
    monkeypatch.setattr(scraping, "_RENDER_GRACE_S", 1.5)
    stall = _shell("addEventListener('load',()=>setTimeout(()=>{const x=new XMLHttpRequest();x.open('GET','/hang',false);"
                   "try{x.send()}catch(e){}},10))")
    origin = Origin({"/": stall, "/hang": _hang, "/plain": ("text/html", "<html><body>" + BODY + "</body></html>")})

    async def go():
        scraper = _scraper(tmp_path, origin, render_timeout_s=3.0)
        try:
            started = asyncio.get_running_loop().time()
            with pytest.raises(asyncio.TimeoutError):
                await scraper.browser(f"http://ok.test:{origin.port}/")
            took = asyncio.get_running_loop().time() - started
            again = await scraper.browser(f"http://ok.test:{origin.port}/plain")
            return took, again.status
        finally:
            await scraper.aclose()
    try:
        took, status = asyncio.run(asyncio.wait_for(go(), 120))
        # the browser's start and the close of the stuck one around the 4.5 s deadline: never the 60 s the body stalls
        assert took < 3.0 + 1.5 + scraping._CLOSE_TIMEOUT_S and status == 200, took
    finally:
        origin.close()


def test_a_page_that_keeps_navigating_after_it_loads_is_read_and_does_not_hold_the_run(tmp_path, scratch, monkeypatch):
    """Each load starts the next navigation. What ends this render is NOT the render deadline: Playwright's network-idle
    wait (render_timeout_s) runs out, and once the page is judged the route guard refuses its next navigation (measured
    2026-10-07: 3.7-5.4 s with the grace raised to 600 s, with or without that refusal). So this test bounds the render
    by render_timeout_s, and the deadline itself is proved by the stalled-body test above."""
    monkeypatch.setattr(scraping, "_RENDER_GRACE_S", 1.5)
    loop = ("text/html", "<html><body>" + BODY + "<script>addEventListener('load',()=>setTimeout(()=>"
                         "{location.href='/loop?'+Math.random()},50))</script></body></html>")

    class Loop(dict):                       # any /loop?x path serves the loop page
        def get(self, key, default=None):
            return super().get(key.split("?")[0], default)
    origin = Origin(Loop({"/": loop, "/loop": loop, "/plain": ("text/html", "<html><body>" + BODY + "</body></html>")}))

    async def go():
        scraper = _scraper(tmp_path, origin, render_timeout_s=3.0)
        try:
            started = asyncio.get_running_loop().time()
            got = await scraper.browser(f"http://ok.test:{origin.port}/")
            took = asyncio.get_running_loop().time() - started
            again = await scraper.browser(f"http://ok.test:{origin.port}/plain")
            return took, got, again.status
        finally:
            await scraper.aclose()
    try:
        took, got, status = asyncio.run(asyncio.wait_for(go(), 120))
        assert got.status == 200 and "tillverkar" in got.html and status == 200
        assert took < 3.0 + 1.5 + 5, took
    finally:
        origin.close()


@pytest.mark.parametrize("refused", [0, 1, scraping._STOP_TRIES - 1, scraping._STOP_TRIES])
def test_a_page_caught_between_two_documents_is_stopped_a_moment_later(refused, monkeypatch):
    """Chromium answers "Not attached to an active page" while one document gives way to the next. The page was given up
    there and then, and its render lost: now and then in the test above, whenever the machine was busy."""
    monkeypatch.setattr(scraping, "_STOP_AGAIN_S", 0)
    opened: list[Any] = []

    class Session:
        detached = False

        async def send(self, method):
            assert method == "Page.stopLoading"
            if len(opened) <= refused:
                raise RuntimeError("Protocol error (Page.stopLoading): Not attached to an active page")

        async def detach(self):
            self.detached = True

    class Page:                                                  # and its own browser context
        async def new_cdp_session(self, page):
            opened.append(Session())
            return opened[-1]
        context = property(lambda self: self)

    if refused < scraping._STOP_TRIES:
        asyncio.run(scraping._stop_loading(Page()))
    else:                                                        # never stopped, never judged: it is not read
        with pytest.raises(RuntimeError, match="Not attached"):
            asyncio.run(scraping._stop_loading(Page()))
    assert len(opened) == min(refused + 1, scraping._STOP_TRIES) and all(session.detached for session in opened)


# ── the guard ────────────────────────────────────────────────────────────────

def test_a_tab_without_the_route_guard_is_not_used(tmp_path):
    """Scrapling logs a failed page_setup and navigates anyway: the page would have been fetched unguarded and read."""
    origin = Origin({"/": _shell("")})

    async def go():
        scraper = _scraper(tmp_path, origin)

        async def broken(page):
            raise RuntimeError("the tab was already closed")
        scraper._install_route_guard = broken                                # type: ignore[method-assign]
        try:
            await scraper.browser(f"http://ok.test:{origin.port}/")
        finally:
            await scraper.aclose()
    try:
        with pytest.raises(ScrapingUnavailable, match="route guard"):
            asyncio.run(go())
    finally:
        origin.close()


def test_a_deny_listed_host_is_refused_by_the_name_a_browser_will_say(tmp_path, monkeypatch):
    """Scrapling's blocked_domains compares the hostname as a string: 'deny.test.' (a trailing dot is the same host
    to a browser) did not match, and the request went out from the operator's address."""
    monkeypatch.setattr(gateway_module, "DENY_HOSTS", {*gateway_module.DENY_HOSTS, "deny.test"})
    origin = Origin({})
    port = origin.port
    reach = ("for (const u of ['http://deny.test:{p}/a','http://deny.test.:{p}/b','http://www.deny.test.:{p}/c',"
             "'http://sub.deny.test.:{p}/d','http://ok.test:{p}/control']) fetch(u).catch(()=>{{}});").format(p=port)
    origin.pages.update({"/": _shell(reach)})
    for name in ("a", "b", "c", "d", "control"):
        origin.pages[f"/{name}"] = ("text/plain", name)
    scraper = _scraper(tmp_path, origin, names={"www.deny.test": ["127.0.0.1"], "sub.deny.test": ["127.0.0.1"]},
                       render_timeout_s=10.0)
    try:
        _run(scraper, f"http://ok.test:{port}/")
        reached = {path.lstrip("/") for path in origin.seen}
        assert "control" in reached                                           # the page ran and fetched
        assert not reached & {"a", "b", "c", "d"}, reached                    # and no deny-listed spelling got through
    finally:
        origin.close()


# ── the unit-sized ones ──────────────────────────────────────────────────────

def test_the_deny_list_is_applied_by_the_route_guard_to_every_spelling_of_a_host(tmp_path, monkeypatch):
    monkeypatch.setattr(gateway_module, "DENY_HOSTS", {*gateway_module.DENY_HOSTS, "deny.test"})

    class Route:
        def __init__(self, url):
            self.request = type("Request", (), {"url": url})()
            self.verdict = ""

        async def fallback(self):
            self.verdict = "allowed"

        async def abort(self):
            self.verdict = "aborted"

    class Page:
        handler = None

        async def route(self, pattern, handler):
            self.handler = handler

        async def route_web_socket(self, *args):
            pass

        async def add_init_script(self, *args):
            pass

    async def go():
        async def guard(url: str) -> bool:
            return True
        scraper = Scraper(Settings(data_dir=tmp_path), guard)
        page = Page()
        await scraper._install_route_guard(page)
        out = {}
        for url in ("http://deny.test/x", "http://deny.test./x", "http://WWW.Deny.Test./x", "http://sub.deny.test:80/x",
                    "http://ok.test/x", "data:text/plain,hi"):
            route = Route(url)
            await page.handler(route)
            out[url] = route.verdict
        return out
    verdicts = asyncio.run(go())
    assert [u for u, v in verdicts.items() if v == "aborted"] == ["http://deny.test/x", "http://deny.test./x",
                                                                 "http://WWW.Deny.Test./x", "http://sub.deny.test:80/x"]
    assert verdicts["http://ok.test/x"] == verdicts["data:text/plain,hi"] == "allowed"


def test_the_browser_is_launched_with_the_flags_that_do_not_depend_on_the_environment(tmp_path):
    scraper = Scraper(Settings(data_dir=tmp_path), lambda url: asyncio.sleep(0, True))       # type: ignore[arg-type]
    kwargs = scraper._browser_kwargs(stealth=False, egress="http://127.0.0.1:1")
    assert "--proxy-bypass-list=<-loopback>" in kwargs["extra_flags"]                # not left to Playwright and its env
    assert set(scraping._WEBRTC_OFF) <= set(kwargs["extra_flags"])
    assert "--js-flags=--max-old-space-size=512" in kwargs["extra_flags"]            # V8's heap only: not typed arrays, not the DOM
    assert kwargs["additional_args"]["accept_downloads"] is False
    assert kwargs["proxy"] == "http://127.0.0.1:1"
    with pytest.raises(ScrapingUnavailable, match="no egress proxy"):                # a browser nothing pins is never built
        scraper._browser_kwargs(stealth=False)


def test_curl_and_chromium_do_not_share_one_budget_of_connections(tmp_path):
    scraper = Scraper(Settings(data_dir=tmp_path), lambda url: asyncio.sleep(0, True))       # type: ignore[arg-type]

    async def go():
        http = await scraper.egress_proxy_url()
        browser = await scraper.egress_proxy_url("browser")
        same = await scraper.egress_proxy_url("browser")
        caps = (scraper._egress._max, scraper._egress_browser._max)
        await scraper.aclose()
        return http, browser, same, caps
    http, browser, same, caps = asyncio.run(go())
    assert http != browser and browser == same
    assert caps == (scraping._HTTP_TIER_CONNECTIONS, scraping._BROWSER_TIER_CONNECTIONS)
    assert caps[1] > caps[0] >= 32


def test_a_teardown_cancelled_while_the_browser_closes_still_shuts_the_proxies(tmp_path):
    """The watchdog cancels a run a second time when its browser will not close. Whatever the teardown was waiting for,
    what listens must already be closed."""
    class Stuck:
        async def close(self):
            await asyncio.sleep(3600)

    async def go():
        async def guard(url: str) -> bool:
            return True
        scraper = Scraper(Settings(data_dir=tmp_path), guard)
        url = await scraper.egress_proxy_url("browser")
        await scraper.egress_proxy_url()
        scraper._dynamic = Stuck()
        with pytest.raises(asyncio.TimeoutError):
            await asyncio.wait_for(scraper.aclose(), 0.3)                    # cancelled inside session.close()
        port = int(url.rsplit(":", 1)[1])
        try:
            await asyncio.wait_for(asyncio.open_connection("127.0.0.1", port), 2)
            return True
        except OSError:
            return False
    assert asyncio.run(go()) is False


def test_a_browser_that_died_is_replaced_by_the_next_render_not_reused(tmp_path):
    class TargetClosedError(Exception):
        pass

    class Dead:
        closed = False

        async def fetch(self, url, **kw):
            raise TargetClosedError("the browser has been closed")

        async def close(self):
            Dead.closed = True

    async def go():
        async def guard(url: str) -> bool:
            return True
        scraper = Scraper(Settings(data_dir=tmp_path), guard)
        scraper._dynamic = Dead()
        scraper._profiles[id(scraper._dynamic)] = tempfile.mkdtemp(prefix="phiuto-chromium-")
        profile = scraper._profiles[id(scraper._dynamic)]

        async def session(*, stealth):
            return scraper._dynamic
        scraper._session = session                              # type: ignore[method-assign]
        with pytest.raises(TargetClosedError):
            await scraper.browser("http://ok.test/")
        return scraper._dynamic, Dead.closed, pathlib.Path(profile).exists()
    assert asyncio.run(go()) == (None, True, False)


def test_the_addresses_of_a_cloud_hosts_own_services_are_not_public():
    assert not is_public_address("168.63.129.16")                            # Azure's WireServer: a public address, on the host
    assert is_public_address("93.184.216.34") and is_public_address("168.63.129.17")


def test_the_gateway_closes_the_proxies_before_it_waits_for_anything(tmp_path):
    settings = Settings(data_dir=tmp_path, per_domain_interval_s=0.0)
    gw = Gateway(settings, Store(settings.db_path))

    async def go():
        await gw.scraper.egress_proxy_url()                                   # type: ignore[union-attr]

        async def failing():
            raise RuntimeError("the client will not close")
        gw._client.aclose = failing                                           # type: ignore[method-assign]
        with pytest.raises(RuntimeError):
            await gw.aclose()
        return gw.scraper._closed, gw.scraper._egress                        # type: ignore[union-attr]
    assert asyncio.run(go()) == (True, None)                                  # the failed client did not skip the scraper


def test_the_sandbox_a_public_server_requires_reaches_the_browser_the_scraper_builds(tmp_path):
    """Public mode refuses to boot without PHIUTO_CHROMIUM_SANDBOX=1 (decision D2); this is the other half: that the
    one on-switch actually arrives in the options of the browser the gateway's Scraper launches, and that no
    configuration without it does (Playwright's default is --no-sandbox). Read on the path production takes."""
    def launch_options(extra):
        scraper = Scraper(Settings(data_dir=tmp_path, extra=extra), lambda url: asyncio.sleep(0, True))   # type: ignore[arg-type]
        return scraper._browser_kwargs(stealth=False, egress="http://127.0.0.1:1")["additional_args"]

    assert launch_options({"chromium_sandbox": "1"}).get("chromium_sandbox") is True
    for off in (None, {}, {"chromium_sandbox": "0"}):
        assert "chromium_sandbox" not in launch_options(off), off
    # and from the server's decision to the run: Hosting.chromium_sandbox -> run_settings -> the browser's options
    from phiuto import tenancy
    from phiuto.hosting import Hosting
    for decided, expected in ((True, True), (False, False)):
        run = tenancy.run_settings(Settings(data_dir=tmp_path), Hosting(mode="public", chromium_sandbox=decided), tmp_path)
        assert (launch_options(run.extra).get("chromium_sandbox") is True) is expected


def test_a_rendered_page_cannot_post_to_another_site_nor_flood_one_host(tmp_path):
    """egress-03: the page's script runs on Phiuto's address. It may post to its own site (a SPA's data calls) but not to a
    third party, and what it may send is bounded per render, in all and to one host."""
    class Request:
        def __init__(self, url, method, navigation):
            self.url, self.method, self._nav = url, method, navigation

        def is_navigation_request(self):
            return self._nav

    class Route:
        def __init__(self, url, method="GET", navigation=False):
            self.request = Request(url, method, navigation)
            self.verdict = ""

        async def fallback(self):
            self.verdict = "allowed"

        async def abort(self):
            self.verdict = "aborted"

    class Page:
        handler = None

        async def route(self, pattern, handler):
            self.handler = handler

        async def route_web_socket(self, *args):
            pass

        async def add_init_script(self, *args):
            pass

    async def go():
        async def guard(url: str) -> bool:
            return True
        scraper = Scraper(Settings(data_dir=tmp_path), guard)
        page = Page()
        await scraper._install_route_guard(page)

        async def ask(url, method="GET", navigation=False):
            route = Route(url, method, navigation)
            await page.handler(route)
            return route.verdict
        out = {"document": await ask("https://www.seller.test/", navigation=True)}
        out["get_to_a_cdn"] = await ask("https://cdn.other.test/app.js")
        out["post_to_own_site"] = await ask("https://api.seller.test/graphql", "POST")
        out["post_to_a_third_party"] = await ask("https://victim.test/login", "POST")
        out["put_to_a_third_party"] = await ask("https://victim.test/x", "put")
        out["options_preflight"] = await ask("https://cdn.other.test/x", "OPTIONS")
        flood = [await ask(f"https://victim.test/p{i}") for i in range(scraping._RENDER_REQUESTS_PER_HOST_MAX + 5)]
        out["flood_blocked_past_the_limit"] = flood[-1]
        out["flood_allowed_before_it"] = flood[0]
        return out
    out = asyncio.run(go())
    assert out["document"] == out["get_to_a_cdn"] == out["post_to_own_site"] == out["options_preflight"] == "allowed"
    assert out["post_to_a_third_party"] == out["put_to_a_third_party"] == "aborted"
    assert out["flood_allowed_before_it"] == "allowed" and out["flood_blocked_past_the_limit"] == "aborted"


def test_a_render_is_bounded_in_all_not_only_per_host(tmp_path):
    """``_RENDER_REQUESTS_MAX``: requests spread over hosts, none of them past its own cap, stop at the total."""
    class Route:
        def __init__(self, url):
            self.request = type("Request", (), {"url": url, "method": "GET"})()
            self.verdict = ""

        async def fallback(self):
            self.verdict = "allowed"

        async def abort(self):
            self.verdict = "aborted"

    class Page:
        handler = None

        async def route(self, pattern, handler):
            self.handler = handler

        async def route_web_socket(self, *args):
            pass

        async def add_init_script(self, *args):
            pass

    async def go():
        async def guard(url: str) -> bool:
            return True
        page = Page()
        await Scraper(Settings(data_dir=tmp_path), guard)._install_route_guard(page)
        hosts = 4
        per_host = scraping._RENDER_REQUESTS_MAX // hosts + 10                       # under the per-host cap, over the total
        assert per_host < scraping._RENDER_REQUESTS_PER_HOST_MAX
        verdicts = []
        for i in range(per_host):
            for h in range(hosts):
                route = Route(f"https://h{h}.spread.test/{i}")
                await page.handler(route)
                verdicts.append(route.verdict)
        return verdicts
    verdicts = asyncio.run(go())
    assert verdicts[:scraping._RENDER_REQUESTS_MAX] == ["allowed"] * scraping._RENDER_REQUESTS_MAX
    assert set(verdicts[scraping._RENDER_REQUESTS_MAX:]) == {"aborted"}


class _Pages(dict):
    """An origin's pages, where every ``/i/<n>.png`` is an image and every ``/x/<n>`` a small JSON answer."""

    def get(self, key, default=None):
        if key.startswith("/i/"):
            return ("image/png", b"\x89PNG\r\n\x1a\n")
        if key.startswith("/x/"):
            return ("application/json", "{}")
        return super().get(key, default)


def test_resources_the_browser_never_sends_do_not_take_a_pages_own_data_call_s_place(tmp_path):
    """Review 2026-10-07: images that ``disable_resources`` drops were counted by the route guard first, so a page with 199
    images on its own host lost its own data fetch to the per-host cap ('Failed to fetch') — none of them reached it."""
    images = "".join(f"<img src='/i/{i}.png' width=10 height=10>" for i in range(250))
    load = ("fetch('/data.json').then(r=>r.json()).then(j=>{const p=document.createElement('p');p.textContent=j.t;"
            "document.body.appendChild(p)}).catch(e=>{const p=document.createElement('p');p.textContent='FAILED '+e;"
            "document.body.appendChild(p)})")
    origin = Origin(_Pages({"/": ("text/html", f"<html><body>{BODY}{images}<script>{load}</script></body></html>"),
                            "/data.json": ("application/json", '{"t": "PRODUCT CATALOGUE LOADED"}')}))
    try:
        got = _run(_scraper(tmp_path, origin), f"http://ok.test:{origin.port}/")
        assert "<p>PRODUCT CATALOGUE LOADED</p>" in got.html and "<p>FAILED" not in got.html
        assert not [path for path in origin.seen if path.startswith("/i/")]          # dropped, as before: never sent
    finally:
        origin.close()


def test_a_flood_of_data_calls_to_one_host_is_still_stopped_at_the_cap_in_a_real_browser(tmp_path):
    """The other half: what IS sent — fetch and XHR — still counts. The unit test above cannot tell, its requests have no
    resource type."""
    origin = Origin(_Pages({"/": _shell("for (let i = 0; i < 250; i++) fetch('/x/' + i).catch(()=>{});")}))
    try:
        _run(_scraper(tmp_path, origin, render_timeout_s=15.0), f"http://ok.test:{origin.port}/")
        sent = [path for path in origin.seen if path.startswith("/x/")]
        assert len(sent) == scraping._RENDER_REQUESTS_PER_HOST_MAX - 1, len(sent)     # the document was the first
    finally:
        origin.close()


def test_two_runs_of_one_process_are_spaced_on_one_domain_not_each_on_its_own(tmp_path):
    """egress-04: the politeness interval used to live on each run's Gateway, so N concurrent scouts of one prospect asked
    it N times a second."""
    import time as _time
    from phiuto import gateway as gateway_module
    from phiuto.gateway import Gateway
    from phiuto.store import Store

    gateway_module._DOMAIN_NEXT_SLOT.clear()
    settings = Settings(data_dir=tmp_path, per_domain_interval_s=0.2)

    async def go():
        runs = [Gateway(settings, Store(tmp_path / f"{i}.sqlite3")) for i in range(3)]
        started = _time.monotonic()
        stamps: list[float] = []

        async def one(gw):
            await gw._politeness("https://www.prospect.test/a")
            stamps.append(_time.monotonic() - started)
        await asyncio.gather(*(one(g) for g in runs))
        await asyncio.sleep(0)
        for g in runs:
            await g.aclose() if hasattr(g, "aclose") else None
        return sorted(stamps)
    stamps = asyncio.run(go())
    assert stamps[1] - stamps[0] >= 0.15 and stamps[2] - stamps[1] >= 0.15, stamps


def test_every_render_gets_a_browser_of_its_own_so_one_page_cannot_hand_state_to_the_next(tmp_path):
    origin = Origin({"/": _shell("localStorage.setItem('seen','1');document.cookie='t=1'"),
                     "/probe": ("text/html", "<html><body><div id=o></div><script>document.getElementById('o').textContent="
                                              "'ls=' + localStorage.getItem('seen') + ' ck=' + document.cookie</script>" + BODY + "</body></html>")})

    async def go():
        scraper = _scraper(tmp_path, origin)
        try:
            await scraper.browser(f"http://ok.test:{origin.port}/")
            first = scraper._dynamic                                      # ended after the render, not kept for the next
            probe = await scraper.browser(f"http://ok.test:{origin.port}/probe")
            return first, probe.html
        finally:
            await scraper.aclose()
    try:
        first, html = asyncio.run(asyncio.wait_for(go(), 120))
        assert first is None and "ls=null" in html and "t=1" not in html
    finally:
        origin.close()


# ── which browser a render's bookkeeping belongs to ──────────────────────────


def _fake_browsers(monkeypatch, gates: dict[str, asyncio.Event], *, fail: tuple[str, ...] = (),
                   hang_close: bool = False) -> tuple[list[Any], dict[str, Any]]:
    """Scrapling's browser session, replaced: a render of ``/<key>`` waits for ``gates[key]``, a key in ``fail`` fails as
    a page that navigates its tab away does, and a render on a browser closed meanwhile fails as Playwright's does. Every
    browser started, in order, and which one each key rendered on."""
    made: list[Any] = []
    used: dict[str, Any] = {}

    class Page:
        async def route(self, *args):
            pass

        async def route_web_socket(self, *args):
            pass

        async def add_init_script(self, *args):
            pass

        def on(self, *args):                                # the render's response listener (``guard_page``)
            pass

        def remove_listener(self, *args):
            pass

    class Browser:
        def __init__(self, **kwargs):
            self.closed = False
            made.append(self)

        async def start(self):
            pass

        async def close(self):
            if hang_close:
                await asyncio.sleep(3600)                    # a browser that will not close
            self.closed = True

        async def fetch(self, url, page_setup=None, page_action=None):
            await page_setup(Page())
            key = url.rsplit("/", 1)[-1]
            used[key] = self
            await gates[key].wait()
            if self.closed:
                raise RuntimeError("Target page, context or browser has been closed")
            if key in fail:
                raise RuntimeError("navigation interrupted by another navigation")
            return type("Response", (), {"status": 200, "url": url, "html_content": "<html>ok</html>", "headers": {}})()

    import scrapling.fetchers as fetchers
    monkeypatch.setattr(fetchers, "AsyncDynamicSession", Browser)
    return made, used


def _unit_scraper(tmp_path) -> Scraper:
    async def guard(url: str) -> bool:
        return True
    scraper = Scraper(Settings(data_dir=tmp_path), guard)

    async def egress(kind: str = "http") -> str:
        return "http://127.0.0.1:9"
    scraper.egress_proxy_url = egress                                   # type: ignore[method-assign]
    return scraper


async def _render(scraper: Scraper, key: str) -> str:
    try:
        await scraper.browser(f"http://site.test/{key}")
        return "ok"
    except Exception as exc:
        return type(exc).__name__


def test_a_late_discard_of_a_replaced_browser_leaves_its_successors_profile_and_watcher_alone(
        tmp_path, scratch, monkeypatch):
    """Review 2026-10-06: the bookkeeping was keyed by tier, so the second failure on a browser already replaced popped
    the NEW browser's profile and watcher, and removed the profile directory of a browser still rendering."""
    gates = {key: asyncio.Event() for key in "ABC"}
    made, _ = _fake_browsers(monkeypatch, gates, fail=("A",))

    async def go():
        scraper = _unit_scraper(tmp_path)
        try:
            a, b = asyncio.create_task(_render(scraper, "A")), asyncio.create_task(_render(scraper, "B"))
            await asyncio.sleep(0.05)                                   # A and B in flight on the first browser
            gates["A"].set()
            assert await a == "RuntimeError"                            # A fails: the first browser is ended
            c = asyncio.create_task(_render(scraper, "C"))
            await asyncio.sleep(0.05)                                   # C renders on a second browser
            second = scraper._dynamic
            assert len(scraper._profiles) == len(scraper._watchers) == 1           # the first browser's are gone
            profile, watcher = next(iter(scraper._profiles.values())), next(iter(scraper._watchers.values()))
            gates["B"].set()
            assert await b == "RuntimeError"                            # B fails on the ended browser, and ends it again
            await asyncio.sleep(0.05)
            intact = (scraper._dynamic is second, not second.closed, pathlib.Path(profile).is_dir(), not watcher.done())
            gates["C"].set()
            return intact, await c, len(made)
        finally:
            await scraper.aclose()
    assert asyncio.run(asyncio.wait_for(go(), 30)) == ((True, True, True, True), "ok", 2)
    assert not [p for p in scratch.iterdir() if p.name.startswith("phiuto-chromium-")]


def test_a_render_still_running_on_a_replaced_browser_does_not_keep_the_next_one_for_another_company(
        tmp_path, scratch, monkeypatch):
    """The count of renders in flight was the tier's: a slow render on a browser already replaced kept it above zero when
    the new browser's only render ended, so that browser was kept, and the next company's render was handed it."""
    gates = {key: asyncio.Event() for key in "ABCD"}
    made, used = _fake_browsers(monkeypatch, gates, fail=("A",))

    async def go():
        scraper = _unit_scraper(tmp_path)
        try:
            a, b = asyncio.create_task(_render(scraper, "A")), asyncio.create_task(_render(scraper, "B"))
            await asyncio.sleep(0.05)
            gates["A"].set()
            await a                                                     # the first browser ended; B still on it
            gates["C"].set()
            assert await _render(scraper, "C") == "ok"                  # the second browser's only render
            d = asyncio.create_task(_render(scraper, "D"))
            await asyncio.sleep(0.05)
            gates["B"].set()
            gates["D"].set()
            await asyncio.gather(b, d)
            return used["C"] is not used["D"], used["C"].closed, len(made)
        finally:
            await scraper.aclose()
    assert asyncio.run(asyncio.wait_for(go(), 30)) == (True, True, 3)


def test_a_render_cancelled_while_its_browser_closes_still_removes_the_profile(tmp_path, scratch, monkeypatch):
    """The profile was popped from the bookkeeping before ``close()`` was awaited: the watchdog cancels exactly the runs
    whose browser will not close, and then nothing removed the directory — not the render, not ``aclose``."""
    gates = {"A": asyncio.Event()}
    gates["A"].set()
    _fake_browsers(monkeypatch, gates, hang_close=True)

    async def go():
        scraper = _unit_scraper(tmp_path)
        task = asyncio.create_task(scraper.browser("http://site.test/A"))
        await asyncio.sleep(0.2)                                        # rendered; now waiting on a browser that will not close
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        left = [p.name for p in scratch.iterdir() if p.name.startswith("phiuto-chromium-")]
        scraper.shutdown()
        return left
    assert asyncio.run(asyncio.wait_for(go(), 30)) == []
