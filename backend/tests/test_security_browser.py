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


def test_a_page_that_fills_the_browsers_profile_is_stopped_and_its_directory_removed(tmp_path, scratch, monkeypatch):
    monkeypatch.setattr(scraping, "_PROFILE_MAX_BYTES", 12 * 1024 * 1024)
    monkeypatch.setattr(scraping, "_PROFILE_POLL_S", 0.4)
    fill = ("(async()=>{const req=indexedDB.open('x',1);req.onupgradeneeded=()=>req.result.createObjectStore('s');"
            "const db=await new Promise(r=>req.onsuccess=()=>r(req.result));const buf=new Uint8Array(1<<20);"
            "for(let i=0;i<200;i++){for(let j=0;j<buf.length;j+=65536)crypto.getRandomValues(buf.subarray(j,j+65536));"
            "await new Promise((res,rej)=>{const tx=db.transaction('s','readwrite');tx.objectStore('s').put(buf.slice(),'k'+i);"
            "tx.oncomplete=res;tx.onerror=()=>rej(tx.error)}).catch(()=>{});}})()")
    origin = Origin({"/": _shell(fill), "/plain": ("text/html", "<html><body>" + BODY + "</body></html>")})

    async def go():
        scraper = _scraper(tmp_path, origin, render_timeout_s=6.0)
        try:
            try:
                await scraper.browser(f"http://ok.test:{origin.port}/")
            except Exception:                                # the page may fill it while the fetch is still under way,
                pass                                         # and then the fetch fails with its browser: either is right
            profile = scraper._profiles.get("_dynamic") or next(iter(scraper._profiles.values()), "")
            for _ in range(60):                              # the page keeps writing after browser() has returned
                if scraper._dynamic is None:
                    break
                await asyncio.sleep(0.5)
            stopped = scraper._dynamic is None
            gone = not profile or not pathlib.Path(profile).exists()
            again = await scraper.browser(f"http://ok.test:{origin.port}/plain")      # a fresh browser, a fresh profile
            return stopped, gone, again.status, scraper._profiles.get("_dynamic") != profile
        finally:
            await scraper.aclose()
    try:
        assert asyncio.run(go()) == (True, True, 200, True)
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
        scraper._profiles["_dynamic"] = tempfile.mkdtemp(prefix="phiuto-chromium-")
        profile = scraper._profiles["_dynamic"]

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
