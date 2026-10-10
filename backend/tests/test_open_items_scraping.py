"""Open items on the browser tier found by the 2026-10-07 review, each through the path production takes (Scraper.browser,
real Chromium, loopback only).

What a rendered page's main frame ANSWERS — not only the DOM it builds — can reach this process: for any answer whose
Content-Type does not contain "html", Scrapling reads ``response.body()`` whole, where the DOM measure never looks. A 16 MB
text/plain answer cost this process 1 GB; so did a 16 MB comment ahead of the root element of an SVG, of a document with
no Content-Type, of one sent as "TEXT/HTML". And a render cancelled while its browser starts must not leave the driver
behind for the event loop's shutdown to hang on.
"""

import asyncio
import os
import pathlib
import subprocess
import tempfile
import threading
import time

import pytest

from phiuto import scraping
from phiuto.config import Settings
from phiuto.scraping import Scraper, ScrapingUnavailable
from tests.test_security_browser import BODY, Origin, _scraper, scratch  # noqa: F401 — a fixture

TEXT = "Vi tillverkar saker i var egen fabrik."
MB = 1 << 20


def _serve(ctype: str | None, body: bytes, status: int = 200):
    """A handler that answers ``body`` as ``ctype`` (no Content-Type header at all for None)."""
    def handler(h) -> None:
        h.send_response(status)
        if ctype:
            h.send_header("Content-Type", ctype)
        h.send_header("Content-Length", str(len(body)))
        h.end_headers()
        try:
            h.wfile.write(body)
        except OSError:
            pass
    return handler


def _render(origin: Origin, path: str, **settings):
    async def go():
        scraper = _scraper(pathlib.Path(tempfile.mkdtemp()), origin, **settings)
        try:
            return await scraper.browser(f"http://ok.test:{origin.port}{path}")
        finally:
            await scraper.aclose()
    return asyncio.run(asyncio.wait_for(go(), 120))


def _count_reads(monkeypatch) -> list[int]:
    """What crosses from the browser into this process at Scrapling's two reads: the DOM (``page.content()``) and a
    response's body (``Response.body()``)."""
    from playwright.async_api import Response
    from scrapling.engines.toolbelt.convertor import ResponseFactory
    read: list[int] = []
    real_content = ResponseFactory._get_async_page_content.__func__
    real_body = Response.body

    async def content(cls, page, max_retries=20):
        text = await real_content(cls, page, max_retries)
        read.append(len(text))
        return text

    async def body(self):
        data = await real_body(self)
        read.append(len(data))
        return data
    monkeypatch.setattr(ResponseFactory, "_get_async_page_content", classmethod(content))
    monkeypatch.setattr(Response, "body", body)
    return read


class _PeakRss:
    """This process's resident memory, polled from ``ps`` (macOS and Linux alike) while a render runs."""

    def __init__(self) -> None:
        self.start = self.peak = self._now()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._poll, daemon=True)
        self._thread.start()

    @staticmethod
    def _now() -> int:
        out = subprocess.run(["ps", "-o", "rss=", "-p", str(os.getpid())], capture_output=True, text=True).stdout
        return int(out.strip() or 0) * 1024

    def _poll(self) -> None:
        while not self._stop.is_set():
            self.peak = max(self.peak, self._now())
            time.sleep(0.05)

    def growth(self) -> int:
        self._stop.set()
        self._thread.join()
        return max(self.peak, self._now()) - self.start


# ── an answer that is not a page is never read into this process ─────────────────────────────────────────────────────


def test_a_16_mb_text_answer_is_not_read_into_this_process(monkeypatch):
    """The reviewer's case: 16 MB of text/plain as the page's answer. Measured 2026-10-07 on the code before the guard,
    with a cap under which a DOM that size is read: this process grew 1,070 MB and kept 16 MB as "the page". After: 20 MB
    (Chromium's driver and Scrapling's own work), and nothing of the body."""
    read = _count_reads(monkeypatch)
    origin = Origin({"/": _serve("text/plain", (TEXT + "\n").encode() * (16 * MB // (len(TEXT) + 1)))})
    try:
        rss = _PeakRss()
        got = _render(origin, "/", fetch_max_bytes=10_000_000, render_timeout_s=60.0)     # 5-30 s to load, with load
        grew = rss.growth()
        assert got.html == "" and got.content_type == "text/plain" and got.status == 200 and not got.truncated
        assert not [n for n in read if n > 100_000], read                      # the body never crossed
        assert grew < 300 * MB, f"this process grew {grew // MB} MB"           # generous: it was 1,070 MB
    finally:
        origin.close()


# Answers Scrapling reads the BODY of (no "html" in the raw Content-Type), with 1 MB the DOM measure cannot see, at a 50 KB
# cap; and answers that are not documents at all.
_BULK = b"<!--" + (TEXT + " ").encode() * (MB // (len(TEXT) + 1)) + b"-->"   # words: Chromium's XML parser is slow on one
_PAST_THE_DOM = {
    "no_content_type": (None, _BULK + f"<html><body>{BODY}</body></html>".encode(), True),
    "upper_case_html": ("TEXT/HTML", _BULK + f"<html><body>{BODY}</body></html>".encode(), True),
    "svg": ("image/svg+xml", _BULK + f"<svg xmlns='http://www.w3.org/2000/svg'><text>{TEXT}</text></svg>".encode(), True),
    "text": ("text/plain", b"x" * MB, False),
    "json": ("application/json", b'{"a": "' + b"x" * MB + b'"}', False),
}


@pytest.mark.parametrize("kind", sorted(_PAST_THE_DOM))
def test_an_answer_read_past_the_dom_measure_never_crosses_the_cap(monkeypatch, kind):
    read = _count_reads(monkeypatch)
    ctype, body, a_document = _PAST_THE_DOM[kind]
    origin = Origin({"/": _serve(ctype, body)})
    try:
        got = _render(origin, "/", fetch_max_bytes=50_000)
        assert got.html == "" and got.truncated is a_document                  # too large a document / not one at all
        assert not [n for n in read if n > 50_000], read                        # 1 MB on offer, none of it read
    finally:
        origin.close()


# ── and every document the tier is for is read as before ─────────────────────────────────────────────────────────────


_DOCUMENTS = {
    "html": ("text/html", f"<html><body>{BODY}</body></html>"),
    "no_content_type": (None, f"<html><body>{BODY}</body></html>"),
    "upper_case_html": ("TEXT/HTML", f"<html><body>{BODY}</body></html>"),
    "xml": ("application/xml", f"<?xml version='1.0'?><root><item>{TEXT}</item></root>"),
    "rss": ("application/rss+xml", f"<?xml version='1.0'?><rss><channel><title>{TEXT}</title></channel></rss>"),
    "svg": ("image/svg+xml", f"<svg xmlns='http://www.w3.org/2000/svg'><text x='0' y='15'>{TEXT}</text></svg>"),
    "xhtml": ("application/xhtml+xml", f"<?xml version='1.0'?><html xmlns='http://www.w3.org/1999/xhtml'><body><p>{TEXT}</p>"
                                       "</body></html>"),
    "error_page": ("text/html", f"<html><body>{BODY}</body></html>"),
}


def _documents_origin() -> Origin:
    pages: dict[str, object] = {f"/{kind}": _serve(ctype, body.encode(), 404 if kind == "error_page" else 200)
                                for kind, (ctype, body) in _DOCUMENTS.items()}

    def redirect(h) -> None:
        h.send_response(302)
        h.send_header("Location", "/html")
        h.send_header("Content-Length", "0")
        h.end_headers()
    pages["/redirect"] = redirect
    # not documents: an HTML shell served as text (a browser shows it as text) and the answer of a shell that moved there
    pages["/text_shell"] = _serve("text/plain", f"<html><body><script>document.write('{TEXT}')</script></body></html>".encode())
    pages["/moves_to_text"] = _serve("text/html", f"<html><body>{BODY}<script>location.href='/text_shell'</script>"
                                                  "</body></html>".encode())
    return Origin(pages)


@pytest.mark.parametrize("kind", [*_DOCUMENTS, "redirect"])
def test_every_document_the_tier_is_for_is_still_read(kind):
    origin = _documents_origin()
    try:
        got = _render(origin, f"/{kind}")
        assert TEXT in got.html and not got.truncated, (got.status, got.content_type, got.html[:200])
        assert got.status == (404 if kind == "error_page" else 200)
        assert got.final_url.endswith("/html" if kind == "redirect" else f"/{kind}")
    finally:
        origin.close()


@pytest.mark.parametrize("kind", ["text_shell", "moves_to_text"])
def test_a_shell_served_as_text_is_not_a_page(kind):
    origin = _documents_origin()
    try:
        got = _render(origin, f"/{kind}")
        assert (got.html, got.content_type, got.truncated, got.final_url.rsplit("/", 1)[-1]) == ("", "text/plain", False,
                                                                                                "text_shell")
    finally:
        origin.close()


def test_once_the_answer_is_judged_no_navigation_of_the_main_frame_may_replace_it(tmp_path):
    """The answer judged must be the answer read: after ``inspect_page`` the route guard refuses every navigation of the
    main frame (a frame's own, and any other request, still go through the guard as before)."""
    class Request:
        def __init__(self, url, navigation, frame, resource_type="document"):
            self.url, self._nav, self.frame, self.resource_type, self.method = url, navigation, frame, resource_type, "GET"

        def is_navigation_request(self):
            return self._nav

    class Route:
        def __init__(self, request):
            self.request, self.verdict = request, ""

        async def fallback(self):
            self.verdict = "allowed"

        async def abort(self, error_code=None):
            self.verdict = "aborted" if error_code in (None, "aborted") else error_code   # no error page for "aborted"

    class Page:
        handler = None
        main_frame = object()

        async def route(self, pattern, handler):
            self.handler = handler

        async def route_web_socket(self, *args):
            pass

        async def add_init_script(self, *args):
            pass

    async def go():
        async def guard(url: str) -> bool:
            return True
        sealed = {"now": False}
        page = Page()
        await Scraper(Settings(data_dir=tmp_path), guard)._install_route_guard(page, sealed=lambda: sealed["now"])
        out = []
        for seal, request in ((False, Request("https://seller.test/", True, page.main_frame)),
                              (True, Request("https://seller.test/big.txt", True, page.main_frame)),
                              (True, Request("https://seller.test/frame", True, object())),
                              (True, Request("https://seller.test/api", False, page.main_frame, "fetch"))):
            sealed["now"] = seal
            route = Route(request)
            await page.handler(route)
            out.append(route.verdict)
        return out
    assert asyncio.run(go()) == ["allowed", "aborted", "allowed", "allowed"]


def test_an_answer_that_cannot_be_judged_is_not_read(monkeypatch):
    """Fails closed, as the DOM measure does: Scrapling logs and swallows what ``page_action`` raises."""
    async def broken(response, cap):
        raise RuntimeError("the protocol did not answer")
    monkeypatch.setattr(scraping, "_judge_document", broken)
    read = _count_reads(monkeypatch)
    origin = Origin({"/": _serve("text/html", f"<html><body>{BODY}</body></html>".encode())})
    try:
        with pytest.raises(ScrapingUnavailable, match="could not be judged"):
            _render(origin, "/")
        assert read == []
    finally:
        origin.close()


# ── a render cancelled while its browser starts ──────────────────────────────────────────────────────────────────────

# Run in a process of its own: what failed was ``asyncio.run`` hanging in its shutdown, which in this process would hang
# the suite. The cancel lands where the start is, not after a guessed delay: once Playwright's driver exists (it is still
# initialising) and once Chromium does (it is still launching).
_CANCEL_DURING_START = r"""
import asyncio, json, os, subprocess, sys, tempfile, time
from phiuto.config import Settings
from phiuto.scraping import Scraper


def children():
    out = subprocess.run(["ps", "-axo", "pid=,ppid=,command="], capture_output=True, text=True).stdout
    rows = [line.split(None, 2) for line in out.splitlines() if len(line.split(None, 2)) == 3]
    mine, grew = {str(os.getpid())}, True
    while grew:
        grew = False
        for pid, ppid, _ in rows:
            if ppid in mine and pid not in mine:
                mine.add(pid)
                grew = True
    return [cmd for pid, _, cmd in rows if pid in mine and pid != str(os.getpid()) and not cmd.startswith("ps ")]


async def go(when):
    async def guard(url):
        return True
    scraper = Scraper(Settings(data_dir=sys.argv[1], per_domain_interval_s=0.0), guard)
    task = asyncio.create_task(scraper.browser("http://127.0.0.1:9/"))
    while not task.done():
        found = await asyncio.to_thread(children)
        if found if when == "driver" else any("chrom" in cmd.lower() for cmd in found):
            break
        await asyncio.sleep(0.02)
    landed = not task.done()
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    await scraper.aclose()
    return landed


started = time.monotonic()
landed = asyncio.run(go(sys.argv[2]))
took = time.monotonic() - started
time.sleep(1.0)
print(json.dumps({"landed": landed, "took": took, "children": children(),
                  "profiles": [p for p in os.listdir(tempfile.gettempdir()) if p.startswith("phiuto-chromium-")]}))
"""


@pytest.mark.parametrize("when", ["driver", "chromium"])
def test_a_render_cancelled_while_its_browser_starts_leaves_nothing_running(tmp_path, when):
    """Review 2026-10-07: cancelled at 0.6 s or 0.8 s (real Chromium), ``asyncio.run`` hung in ``_cancel_all_tasks``; at
    1.0 s and 1.5 s it returned with the Playwright driver and its Chromium still running, and a profile they had written
    again after it was removed."""
    import json
    import signal
    import sys
    scratch_dir = tmp_path / "tmp"
    scratch_dir.mkdir()
    backend = pathlib.Path(__file__).resolve().parents[1]
    env = {**os.environ, "TMPDIR": str(scratch_dir), "PYTHONPATH": str(backend), "PHIUTO_OFFLINE": "1"}
    child = subprocess.Popen([sys.executable, "-c", _CANCEL_DURING_START, str(tmp_path), when], cwd=backend, env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
    try:
        out, err = child.communicate(timeout=90)
    except subprocess.TimeoutExpired:
        os.killpg(child.pid, signal.SIGKILL)
        child.communicate()
        pytest.fail("asyncio.run did not return: a cancelled start left the driver's tasks behind")
    finally:
        try:
            os.killpg(child.pid, signal.SIGKILL)           # whatever it left behind, never this suite's
        except ProcessLookupError:
            pass
    assert child.returncode == 0, err[-2000:]
    result = json.loads(out.strip().splitlines()[-1])
    assert result["landed"], "the cancel must land while the browser starts"
    assert result["took"] < 40 and result["children"] == [] and result["profiles"] == [], result
