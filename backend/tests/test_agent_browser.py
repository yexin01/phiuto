"""Ask Phiuto in a real browser: the browser half of the FE0 exit gate (frontend part, sections 16 and 17).

Skipped unless PHIUTO_E2E_SITE names a served production build (master spec, section 7). The engine is a stub
inside the test: Playwright answers every request to the engine origin with the two chat routes of the backend
part, section 3 (a 202 with exactly {turn, mode, left_today, chat_open}, then default `message` frames with a
`kind` and the named `end` event), plus the three scout routes /scout itself calls. Nothing is started.

Run it through ${TMPDIR:-/tmp}/phiuto-e2e.sh (plan W1e, Task 0). The bar is "N passed, 0 skipped" for the flag-on
run (`-k "not flagoff"`) and again for the flag-off run (`-k flagoff`). The tests that take an engine run
on every engine named by PHIUTO_E2E_ENGINES (the run script fills it with the engines that already launch; a browser
is never installed here, and an engine that cannot launch is reported as unrun in the gate message).

The engine is a facade over BE0's real `wire` module: the frame builders `status`, `step` and `limit` ARE `wire`'s,
`sse_body` refuses a frame the real projector would drop, and `body_problem` is the server's own parser plus the two
rules a v1 client is stricter on (no depth, a scout is 32 lowercase hex), so the stub cannot drift from the server.

Seen red 2026-10-06 (one line per mutant, added as each is seen red):
seen red 2026-10-09 (scratch copy): body_problem returns no code for a refused body
seen red 2026-10-09 (scratch copy): sse_body serves a frame the projector drops
seen red 2026-10-09 (private build tree): layout.tsx renders AgentMount in both branches of the AGENT_OPEN test (flagoff test fails on data-agent-launcher in the served HTML)
seen red 2026-10-09 (private build tree): layout.tsx gains a headers() call (the static test fails naming layout.tsx; run on a copy of this file whose SOURCES points at the private tree)
seen red 2026-10-09 (private build tree): AgentDock.tsx renders the Composer right after the head (S18a: the disclosure test fails at order["beforeComposer"])
seen red 2026-10-09 (private build tree): AgentDock.tsx's title renders AI_LABEL.slice(0, 0) (S18b: the disclosure test fails on the empty title, at to_be_visible)
seen red 2026-10-09 (private build tree): send() without the inFlight.current guard (the two_submits test fails: two POSTs)
seen red 2026-10-09 (private build tree): Answer.tsx writes b.text through innerHTML (S1: marks_follow fails at window.__pwned; the static S1 grep names Answer.tsx)
seen red 2026-10-09 (private build tree): Answer.tsx's host check `&&` -> `||` (S2: marks_follow and hostile_source_urls fail at hrefs)
seen red 2026-10-09 (private build tree): Answer.tsx bypasses judgeClaim, a stated claim drawn checked (S3: marks_follow fails at .mk-check, 4 == 2)
seen red 2026-10-09 (private build tree): Answer.tsx's tier and access words lose their <En> (swedish_answer fails at chromeOutsideEn)
seen red 2026-10-09 (private build tree): Answer.tsx's quote leaves its <bdi> (swedish_answer fails at notInBdi)
seen red 2026-10-09 (private build tree): Answer.tsx's sources last-wins by id (repeated_source fails at hrefs: the second s1 is linked)
seen red 2026-10-09 (private build tree): AgentDock.tsx's Esc always closes (stop_ends fails: the status still reads "Working on it." after the first Esc)
seen red 2026-10-09 (private build tree): AgentDock.tsx's stop() neither aborts the POST nor closes the stream (stop_ends fails at "the events request to be abandoned")
seen red 2026-10-09 (private build tree): AgentDock.tsx never sends the turn_ended signal (closing_while fails: no "Phiuto has an answer" button)
seen red 2026-10-09 (private build tree): AgentDock.tsx never sends the not_connected signal (limits_refusals fails at the launcher's aria-disabled: None)
seen red 2026-10-09 (private build tree): AgentDock.tsx's onGiveUp ends the turn as a plain failed end (gives_up fails: "I didn't get an answer." instead of the cannot-reach sentence)
seen red 2026-10-09 (private build tree): AgentDock.tsx's onGiveUp keeps no retry id (gives_up fails: the Retry POST carries a new turn_id)
seen red 2026-10-09 (private build tree): dockShared.ts loses the body's bottom padding (focus_is_never fails at 320 and 1199 with the dock open: a footer link under the sheet; with the dock closed the footer's own padding still clears the 48 px bar)
seen red 2026-10-09 (private build tree): dockShared.ts loses the room-making right margin (no_horizontal fails at 1200 and 1440 on mainRight)
seen red 2026-10-09 (private build tree): overflow-wrap dropped from the transcript AND the answer (no_horizontal fails at 320, bodyOverflow 3053; dropping it from Transcript.tsx's ASSISTANT alone stays green, Answer.tsx carries it too)
seen red 2026-10-09 (private build tree): dockShared.ts loses the short-height rule (short_viewport fails: disclosure viewport ratio 0.30)
seen red 2026-10-09 (private build tree): dockShared.ts gives the phone bar a 90 px height (phone_with_touch fails: 90 <= 64)
seen red 2026-10-09 (private build tree): dockShared.ts animates the launcher (reduced_motion fails: animated 1)
seen red 2026-10-09 (private build tree): AgentMount.tsx keyed by the pathname (conversation_survives fails: no user message after the move; window.__stayed still 1, a client navigation)
seen red 2026-10-09 (private build tree): AgentDock.tsx binds the turn whatever the chip says (conversation_survives fails: no held-back line with the chip off, the bound scout never changed)
seen red 2026-10-09 (private build tree): AgentMount.tsx appends the dock host inside #main (prerendered fails at closest('main') === null; the inert test stays green, as the brief expects)
seen red 2026-10-09 (private build tree): AgentDock.tsx writes the scout id into a data-scout attribute on the chip (conversation_survives fails at scout_id_leaks: attribute BUTTON[data-scout])
seen red 2026-10-09 (private build tree): chatClient.ts puts the scout id in the chat POST's query (conversation_survives fails at scout_id_leaks: url POST .../api/public/chat?s=...)
seen red 2026-10-09 (private build tree): AgentDock.tsx's Stop focus handoff never fires (keyboard_visitor_on_stop fails: the composer "inactive" after the answer lands on Stop)
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import pathlib
import re
from dataclasses import dataclass, field
from typing import Any, AsyncIterator
from urllib.parse import parse_qs, urlparse

import pytest
from phiuto.agent import wire
from phiuto.agent.vocab import ChatRefused
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import Page, Route, async_playwright, expect

SITE = os.environ.get("PHIUTO_E2E_SITE", "").rstrip("/")
ENGINE = "http://localhost:8099"
ENGINES = [name for name in os.environ.get("PHIUTO_E2E_ENGINES", "chromium").split(",") if name]
_REPO = pathlib.Path(__file__).resolve().parents[2]
BUILD = pathlib.Path(os.environ.get("PHIUTO_E2E_FRONTEND") or _REPO / "frontend")        # where .next was built
SOURCES = _REPO / "frontend" / "src" / "app" / "scout"                                    # what the build was made from
needs_site = pytest.mark.skipif(not SITE, reason="PHIUTO_E2E_SITE is unset: no production build is being served")

RUN_ID = "a" * 32                      # a share link, built at run time (never a quoted literal)
OTHER_RUN_ID = "c" * 32
DELETE_CODE = "b" * 32
DISCLOSURE = "You're talking to an AI. It can be wrong, and it tells you when it can't confirm something."
TITLE = "Phiuto's AI assistant"
READBACK = {"version": 1, "offer": {"value": "", "status": "unknown"}, "market": {"value": "", "status": "unknown"},
            "personas": [], "signals": [], "unknowns": [], "plan_summary": "A short plan."}
EVENTS = re.compile(r"^/api/public/chat/([0-9a-f]{32})/events$")
V1_ONLY = "v1 clients never send depth, and a scout is 32 lowercase hex"


# -- frames: status, step and limit are the real wire builders; the rest are content fixtures ---------------------------

status = wire.status_frame


def step(tool: str, label: str, ok: bool = True) -> dict[str, Any]:
    """`wire.step_frame` with the one default the tests lean on (a step that finished)."""
    return wire.step_frame(tool, label, ok)


def claim(text: str, state: str, ids: tuple[str, ...] | list[str] = (), quote: str | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {"text": text, "status": state, "source_ids": list(ids)}
    if quote is not None:
        out["quote"] = quote
    return out


def block(claims: list[dict[str, Any]]) -> dict[str, Any]:
    return {"text": " ".join(c["text"] for c in claims), "claims": claims}      # derived by the server, as in the contract


def authored(text: str) -> dict[str, Any]:
    return {"text": text, "claims": []}


def source(sid: str, host: str, **over: Any) -> dict[str, Any]:
    base = {"id": sid, "host": host, "url": f"https://{host}/report" if host else "", "title": "Annual report",
            "publisher": "Example office", "tier": "A", "cls": "official", "access": "read",
            "fetched_at": "2026-10-01", "published": "2026-09-01", "stale": False, "cited": True}
    return {**base, **over}


def answer(blocks: list[dict[str, Any]], sources: list[dict[str, Any]] | tuple = (), suggestions: list[str] | tuple = (),
           notices: list[str] | tuple = (), lang: str = "en", partial: bool = False) -> dict[str, Any]:
    out: dict[str, Any] = {"kind": "answer", "blocks": blocks, "suggestions": list(suggestions), "sources": list(sources),
                           "notices": list(notices), "lang": lang}
    if partial:
        out["partial"] = True
    return out


def refusal(code: str, detail: str) -> dict[str, Any]:
    return {"kind": "refusal", "code": code, "detail": detail}


limit = wire.limit_frame


def sse_body(frames: list[dict[str, Any]], end: str, after: int = 0) -> str:
    """One finite response: `retry`, each frame after `after` as `id` plus a default-event `data`, then the named end.
    A frame the real projector would drop (an unknown kind, a key nobody listed) raises, so the stub never serves one."""
    out = ["retry: 1000\n\n"]
    for seq, body in enumerate(frames, start=1):
        if wire.project_frame({"seq": seq, **body}) is None:
            raise AssertionError(f"the real backend would drop this frame: {body.get('kind')!r}")
        if seq > after:
            out.append(f"id: {seq}\ndata: {json.dumps({'seq': seq, **body})}\n\n")
    out.append(f"event: end\ndata: {json.dumps({'status': end})}\n\n")
    return "".join(out)


def body_problem(headers: dict[str, str], body: Any) -> str:
    """What the real route refuses, as the server parser's own code; "" when the request would be accepted. The route-level
    rules (CSRF header, content type) are the route's; the body rules are BE0's `wire.parse_chat_body` itself; the one rule
    below it is stricter than the server on purpose (a v1 client sends no depth and only a 32-hex scout link)."""
    if headers.get("x-phiuto-request") != "1" or "application/json" not in headers.get("content-type", ""):
        return "missing X-Phiuto-Request: 1 or content type is not application/json"
    if isinstance(body, dict) and ("depth" in body or ("scout" in body and not re.fullmatch(r"[0-9a-f]{32}", str(body["scout"])))):
        return V1_ONLY
    try:
        wire.parse_chat_body(body)
    except ChatRefused as refused:
        return refused.code
    return ""


async def until(predicate: Any, what: str, timeout: float = 5.0) -> None:
    """Wait for a condition on the stub's own state: the page's events GET follows the 202 by a round trip, so a bare assert races."""
    deadline = asyncio.get_running_loop().time() + timeout
    while not predicate():
        assert asyncio.get_running_loop().time() < deadline, f"timed out waiting for {what}"
        await asyncio.sleep(0.02)


@dataclass
class Reply:
    """What the stub does with the next POST /api/public/chat."""
    frames: list[dict[str, Any]] = field(default_factory=list)
    end: str = "done"
    left_today: int = 6
    error: tuple[int, Any, dict[str, str]] | None = None      # (status, JSON dict or raw text, extra headers)
    hold: asyncio.Event | None = None                         # the events response waits for this: a turn still working
    abort: bool = False                                       # the POST dies at the network level


def say(text: str, *, left: int = 6, lang: str = "en", hold: asyncio.Event | None = None) -> Reply:
    return Reply(frames=[status("working"), answer([block([claim(text, "inferred")])], lang=lang)], left_today=left, hold=hold)


class Engine:
    """The stub: install with `await page.route(<engine origin>, engine.handle)`; script it with `engine.queue(...)`."""

    def __init__(self) -> None:
        self.replies: list[Reply] = []
        self.posts: list[dict[str, Any]] = []
        self.turns: dict[str, Reply] = {}
        self.event_gets: list[str] = []
        self.runs_started = 0
        self.violations: list[str] = []          # contract rules the page broke: every session asserts this stays empty

    def queue(self, *replies: Reply) -> None:
        self.replies.extend(replies)

    async def handle(self, route: Route) -> None:
        request = route.request
        origin = request.headers.get("origin", SITE)
        cors = {"access-control-allow-origin": origin, "access-control-allow-credentials": "false",
                "access-control-allow-headers": "content-type, x-phiuto-request, x-phiuto-delete, last-event-id",
                "access-control-allow-methods": "GET, POST, DELETE, OPTIONS", "access-control-expose-headers": "Retry-After"}
        try:
            if request.method == "OPTIONS":
                await route.fulfill(status=204, headers=cors)
            else:
                await self._answer(route, urlparse(request.url), cors)
        except PlaywrightError:
            pass                                  # the page hung up first (Stop, a closed stream): nothing to deliver

    async def _json(self, route: Route, status_code: int, body: Any, cors: dict[str, str], extra: dict[str, str] | None = None) -> None:
        await route.fulfill(status=status_code, headers={**cors, "cache-control": "no-store", **(extra or {})},
                            content_type="application/json", body=json.dumps(body))

    async def _answer(self, route: Route, url: Any, cors: dict[str, str]) -> None:
        request, path = route.request, url.path
        if request.method == "GET" and path == "/api/health":
            return await self._json(route, 200, {"mode": "public", "accepting": True, "reason": "ok"}, cors)
        if request.method == "POST" and path == "/api/public/brief":
            return await self._json(route, 200, READBACK, cors)
        if request.method == "POST" and path == "/api/public/runs":
            self.runs_started += 1
            return await self._json(route, 201, {"id": RUN_ID, "delete_token": DELETE_CODE}, cors)
        if request.method == "POST" and path == "/api/public/chat":
            return await self._chat(route, cors)
        found = EVENTS.match(path)
        if request.method == "GET" and found:
            return await self._events(route, url, found.group(1), cors)
        await self._json(route, 404, {"detail": "There is no such scout.", "code": "not_found"}, cors)

    async def _chat(self, route: Route, cors: dict[str, str]) -> None:
        request = route.request
        try:
            body = json.loads(request.post_data or "")
        except ValueError:
            body = None
        problem = body_problem(dict(request.headers), body)
        if problem:
            self.violations.append(problem)
            return await self._json(route, 400, {"detail": "The request was not understood.", "code": "chat_body"}, cors)
        self.posts.append(body)
        reply = self.replies.pop(0) if self.replies else say("A short reply.")
        if reply.abort:
            return await route.abort()
        if reply.error is not None:
            code, content, extra = reply.error
            if isinstance(content, dict):
                return await self._json(route, code, content, cors, extra)
            return await route.fulfill(status=code, headers={**cors, **extra}, body=content)
        handle = f"{len(self.turns) + 1:032x}"
        self.turns[handle] = reply
        mode = "scout" if body.get("scout") else "front"
        await self._json(route, 202, {"turn": handle, "mode": mode, "left_today": reply.left_today, "chat_open": True}, cors)

    async def _events(self, route: Route, url: Any, handle: str, cors: dict[str, str]) -> None:
        reply = self.turns.get(handle)
        if reply is None:
            return await self._json(route, 404, {"detail": "There is no such scout.", "code": "not_found"}, cors)
        self.event_gets.append(handle)
        after = max(int(parse_qs(url.query).get("after", ["0"])[0] or 0), int(route.request.headers.get("last-event-id", "0") or 0))
        if reply.hold is not None:
            await reply.hold.wait()
        await route.fulfill(status=200, headers={**cors, "cache-control": "no-store"}, content_type="text/event-stream; charset=utf-8",
                            body=sse_body(reply.frames, reply.end, after))


# -- one browser session ---------------------------------------------------------------------------------------

CSP_PROBE = ("window.__csp = []; document.addEventListener('securitypolicyviolation', "
             "(e) => window.__csp.push(e.violatedDirective + ' ' + e.blockedURI));")
BROKEN = re.compile(r"hydrat|did not match|Minified React error", re.I)
STORAGE_JS = """async () => ({
  local: Object.fromEntries(Object.entries(localStorage)),
  session: Object.fromEntries(Object.entries(sessionStorage)),
  cookie: document.cookie,
  databases: indexedDB.databases ? (await indexedDB.databases()).map((d) => d.name) : [],
})"""


@contextlib.asynccontextmanager
async def session(*, width: int = 1440, height: int = 900, mobile: bool = False, reduced_motion: bool = False,
                  engine_name: str = "chromium", engine: Engine | None = None) -> AsyncIterator[tuple[Page, Engine, list[str]]]:
    """A fresh browser and page with the stub installed. On a clean exit it asserts that the page raised no error, hit no
    hydration mismatch, broke no Content-Security-Policy rule, and sent the stub nothing the real route would refuse."""
    engine = engine or Engine()
    async with async_playwright() as p:
        browser = await getattr(p, engine_name).launch(headless=True)
        try:
            options: dict[str, Any] = {"viewport": {"width": width, "height": height}, "has_touch": mobile,
                                       "reduced_motion": "reduce" if reduced_motion else "no-preference"}
            if mobile and engine_name != "firefox":
                options["is_mobile"] = True
            context = await browser.new_context(**options)
            await context.add_init_script(CSP_PROBE)
            page = await context.new_page()
            problems: list[str] = []
            page.on("pageerror", lambda error: problems.append(f"pageerror: {error}"))
            page.on("console", lambda msg: problems.append(f"console: {msg.text}") if msg.type == "error" and BROKEN.search(msg.text) else None)
            await page.route(re.compile("^" + re.escape(ENGINE) + "/"), engine.handle)
            yield page, engine, problems
            problems.extend(await page.evaluate("window.__csp || []"))
            assert problems == []
            assert engine.violations == []
        finally:
            await browser.close()


async def goto(page: Page, path: str = "/scout") -> None:
    """Load a page and wait until React has hydrated the launcher (a click before that does nothing)."""
    await page.goto(SITE + path, wait_until="load")
    await page.wait_for_function("() => { const b = document.querySelector('[data-agent-launcher]'); "
                                 "return !!b && Object.keys(b).some((k) => k.startsWith('__reactProps')); }")


async def open_dock(page: Page) -> Any:
    await page.get_by_role("button", name=re.compile(r"^(Ask Phiuto|Phiuto has an answer)$")).click()
    dock = page.get_by_role("complementary", name="Phiuto assistant")
    await expect(dock).to_be_visible()
    return dock


def composer(page: Page) -> Any:
    return page.get_by_role("textbox", name="Message to Phiuto")


async def ask(page: Page, text: str) -> None:
    await composer(page).fill(text)
    await page.get_by_role("button", name="Send").click()

# -- tests --


def test_the_stub_encodes_frames_as_the_engine_does() -> None:
    body = sse_body([status("working"), step("platform_help_lookup", "Looking in the platform guide")], "done", after=1)
    assert body.startswith("retry: 1000\n\n")
    assert "id: 1\n" not in body and "id: 2\ndata: " in body          # resumed after 1: only later frames
    assert body.endswith('event: end\ndata: {"status": "done"}\n\n')


def test_the_stub_refuses_what_the_real_route_would_refuse() -> None:
    headers = {"x-phiuto-request": "1", "content-type": "application/json"}
    good = {"message": "Hello", "turn_id": "a" * 22, "history": [], "lang": "en"}
    assert body_problem(headers, good) == ""
    assert body_problem({}, good) != ""                                            # the CSRF header is missing
    assert body_problem(headers, {**good, "extra": 1}) != ""                       # unknown top-level key: a 400 on the real route
    assert body_problem(headers, {**good, "message": ""}) != ""
    assert body_problem(headers, {**good, "message": "x" * 2001}) != ""
    assert body_problem(headers, {**good, "history": [{"role": "user", "text": "x"}] * 9}) != ""
    assert body_problem(headers, {**good, "history": [{"role": "user", "text": "x" * 3001}]}) != ""
    assert body_problem(headers, {**good, "scout": "not-hex"}) != ""
    assert body_problem(headers, {**good, "depth": "deep"}) != ""                  # v1 never sends depth
    assert body_problem(headers, {**good, "turn_id": "short"}) != ""
    assert body_problem(headers, "not an object") != ""


def test_the_stub_serves_only_frames_the_real_projector_lets_through() -> None:
    assert '"phase": "working"' in sse_body([status("working")], "done")
    with pytest.raises(AssertionError):
        sse_body([{"kind": "debug", "text": "a frame the real backend would drop"}], "done")


async def _scripts_with_the_dock(page: Page, urls: list[str]) -> list[str]:
    """The requested scripts whose text carries the dock's marker string (a constant exported by AgentDock.tsx)."""
    hits = []
    for url in sorted(set(urls)):
        if "agent-dock-chunk" in await (await page.context.request.get(url)).text():
            hits.append(url)
    return hits


@needs_site
def test_the_launcher_is_prerendered_and_the_dock_loads_only_on_the_first_open() -> None:
    """S17 (flag on). The launcher is in the served HTML of both pages, the dock chunk is not requested before the
    first open, and it is requested by it."""
    async def go() -> None:
        async with session() as (page, _, _):
            scripts: list[str] = []
            page.on("request", lambda r: scripts.append(r.url) if r.resource_type == "script" else None)
            for path in ("/scout", "/scout/run"):
                html = await (await page.context.request.get(SITE + path)).text()
                assert "data-agent-launcher" in html, path                       # no shift after hydration
            await goto(page)
            launcher = page.get_by_role("button", name="Ask Phiuto")
            assert await launcher.count() == 1
            assert await launcher.get_attribute("aria-expanded") == "false"
            assert await page.locator("aside[data-agent-dock]").count() == 0
            assert await _scripts_with_the_dock(page, scripts) == []              # not requested before the first open
            await open_dock(page)
            assert await page.locator("aside[data-agent-dock]").count() == 1
            assert await page.locator("aside[data-agent-dock]").evaluate("(el) => el.closest('main') === null")
            assert await page.evaluate("document.documentElement.hasAttribute('data-agent-open')")
            assert await _scripts_with_the_dock(page, scripts) != []              # requested by it
    asyncio.run(go())


@needs_site
def test_flagoff_build_has_no_launcher_and_never_requests_the_dock() -> None:
    """S17 (flag off; run against the flag-off build, `-k flagoff`). The mutant renders AgentMount without
    checking AGENT_OPEN (see the header)."""
    async def go() -> None:
        async with session() as (page, _, _):
            scripts: list[str] = []
            page.on("request", lambda r: scripts.append(r.url) if r.resource_type == "script" else None)
            for path in ("/scout", "/scout/run"):
                html = await (await page.context.request.get(SITE + path)).text()
                assert "data-agent-launcher" not in html and "data-agent-host" not in html, path
                await page.goto(SITE + path, wait_until="load")
                await page.wait_for_timeout(1500)                                  # hydrated and settled
                assert await page.locator("[data-agent-launcher], [data-agent-host], aside[data-agent-dock]").count() == 0
                assert not await page.evaluate("document.documentElement.hasAttribute('data-agent-open')")
            assert await _scripts_with_the_dock(page, scripts) == []              # zero requests for the dock chunk
    asyncio.run(go())


@needs_site
def test_a_dock_chunk_that_fails_to_load_costs_the_assistant_only() -> None:
    """Offline after the page loaded, or a deploy replaced the chunk: the page and its form stay and the launcher greys out.
    Without the boundary the route's error page replaces the whole /scout page."""
    async def go() -> None:
        async with session(width=1440) as (page, engine, problems):
            await goto(page)
            await page.route(re.compile(r"/_next/static/chunks/.*\.js$"), lambda route: route.abort())
            await page.get_by_role("button", name="Ask Phiuto").click()
            await expect(page.get_by_label("Your website")).to_be_visible()
            await expect(page.locator("[data-agent-launcher]")).to_have_attribute("aria-disabled", "true")
            problems.clear()                                                      # the chunk error itself is the point
    asyncio.run(go())


FORBIDDEN_DYNAMIC = re.compile(r"cookies\(|headers\(|searchParams|useSearchParams")


@needs_site
def test_the_scout_pages_stay_static() -> None:
    """S16. The layout and the agent read no dynamic request API, and the build still prerenders both pages.
    The mutant adds a headers call to layout.tsx (see the header)."""
    files = [SOURCES / "layout.tsx", *sorted((SOURCES / "agent").rglob("*.ts*"))]
    assert files[0].exists()
    for path in files:
        hit = FORBIDDEN_DYNAMIC.search(path.read_text())
        assert hit is None, f"{path.name} contains {hit and hit.group(0)!r}: it would make /scout dynamic"
    server = BUILD / ".next" / "server" / "app"
    assert (server / "scout.html").exists() and (server / "scout" / "run.html").exists()


@needs_site
@pytest.mark.parametrize("engine_name", ENGINES)
@pytest.mark.parametrize("width", [320, 1440])
def test_the_dock_opens_non_modal_with_the_disclosure_before_anything_can_be_sent(width: int, engine_name: str) -> None:
    """S18 and BR1 (the FE0 form: the launcher and the dock are the only things to cover, each found once, visible,
    named, and 44 px). The mutants (composer before the disclosure; the header text dropped) are in the header."""
    async def go() -> None:
        async with session(width=width, height=900, engine_name=engine_name) as (page, _, _):
            await goto(page)
            before = await page.evaluate(STORAGE_JS)
            launcher = page.get_by_role("button", name="Ask Phiuto")
            assert await launcher.count() == 1
            box = await launcher.bounding_box()
            assert box is not None and box["height"] >= 44
            dock = await open_dock(page)
            assert await page.get_by_role("complementary", name="Phiuto assistant").count() == 1
            await expect(composer(page)).to_be_focused()                              # opening focuses the composer
            title = page.locator("[data-agent-title]")
            await expect(title).to_be_visible()
            assert (await title.inner_text()).strip() == TITLE                       # the AI label is text, always there
            order = await page.evaluate("""() => {
              const q = (s) => document.querySelector(s), d = q('[data-agent-disclosure]'), c = q('[data-agent-composer]');
              const after = (a, b) => !!(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);
              const starters = [...document.querySelectorAll('[data-agent-starter]')];
              return { has: !!d, visible: !!d && d.checkVisibility(), text: d ? d.textContent.trim() : '',
                       beforeComposer: !!d && after(d, c), beforeStarters: !!d && starters.every((s) => after(d, s)),
                       starters: starters.length, asideAfterMain: after(q('main'), q('aside[data-agent-dock]')) }; }""")
            assert order["has"] and order["visible"]
            assert order["text"] == DISCLOSURE
            assert order["beforeComposer"] and order["beforeStarters"] and order["starters"] == 4
            assert order["asideAfterMain"]
            assert "talking to an AI" in await dock.aria_snapshot()                  # it is in the accessibility tree
            assert await dock.get_by_role("button", name=re.compile(r"^(ok|okay|got it|i understand|accept|agree|continue)", re.I)).count() == 0
            # non-modal: no dialog role, no aria-modal, the page behind it is neither inert nor covered at 1440
            assert await dock.get_attribute("aria-modal") is None and await dock.get_attribute("role") is None
            assert not await page.evaluate("document.querySelector('main').inert")
            # Tab is never trapped: Shift+Tab from the dock's first control reaches the page before it (engine-neutral:
            # Firefox keeps activeElement when Tab leaves the document, so a forward loop proves nothing)
            await dock.get_by_role("button", name="Close").focus()
            await page.keyboard.press("Shift+Tab")
            assert await page.evaluate("!document.activeElement.closest('[data-agent-dock]')")
            if width >= 1200:
                await page.get_by_label("Your website").fill("acme.example")         # the page is still usable
            assert await page.evaluate(STORAGE_JS) == before                         # nothing was written
    asyncio.run(go())


@needs_site
def test_ask_and_answer_one_post_per_press() -> None:
    """The ask path end to end, and single flight: a double-click on Send and a second Enter make one POST."""
    async def go() -> None:
        async with session() as (page, engine, _):
            engine.queue(Reply(frames=[status("checking"), step("platform_help_lookup", "Looking in the platform guide"),
                                       status("writing"), answer([block([claim("Phiuto reads public sources.", "inferred")])])]))
            await goto(page)
            await open_dock(page)
            await composer(page).fill("What does Phiuto do?")
            await page.get_by_role("button", name="Send").dblclick()
            await composer(page).press("Enter")                                      # the draft is already gone: nothing to send
            await expect(page.locator("[data-agent-answer]")).to_have_count(1)
            assert len(engine.posts) == 1
            body = engine.posts[0]
            assert body["message"] == "What does Phiuto do?" and len(body["turn_id"]) == 22
            assert body["history"] == [] and body["lang"] in ("sv", "en", "")
            assert "scout" not in body and "depth" not in body
            assert await page.locator("[data-agent-msg=user]").count() == 1
            steps = page.locator("[data-agent-steps] li")
            await expect(steps).to_have_count(1)
            assert "Looking in the platform guide" in await steps.inner_text()
            assert await page.locator("[data-agent-steps]").get_attribute("aria-live") is None   # the list is not live
            assert await page.locator("[data-agent-announce]").get_attribute("aria-live") == "polite"
            assert await page.locator("[data-agent-log]").get_attribute("role") == "log"
            await expect(page.locator("[data-agent-status]")).to_have_text("Answer ready.")
            assert body["screen"] == {} and body["actions"] == []                     # the body came through assembleBody
    asyncio.run(go())


@needs_site
def test_two_submits_in_one_task_make_one_post() -> None:
    """Single flight where only the ref guard in send() can hold: two submits before React re-renders.
    The mutant (`inFlight.current` removed from send()) is in the header."""
    async def go() -> None:
        async with session() as (page, engine, _):
            engine.queue(say("one"), say("two"))
            await goto(page)
            await open_dock(page)
            await composer(page).fill("What does Phiuto do?")
            await page.evaluate("() => { const f = document.querySelector('[data-agent-composer]').form; f.requestSubmit(); f.requestSubmit(); }")
            await expect(page.locator("[data-agent-answer]")).to_have_count(1)
            assert len(engine.posts) == 1 and await page.locator("[data-agent-msg=user]").count() == 1
    asyncio.run(go())


@needs_site
def test_each_new_turn_is_scrolled_into_view_in_the_dock() -> None:
    """After the second question the working line, and then the top of the new answer, are on screen (a sheet at 390 px)."""
    async def go() -> None:
        async with session(width=390, height=760) as (page, engine, _):
            holds = [asyncio.Event() for _ in range(3)]
            engine.queue(*[Reply(frames=[status("working"), answer([block([claim(f"Sentence {k}. " + "word " * 25, "inferred") for k in range(8)])])], hold=holds[i]) for i in range(3)])
            await goto(page)
            await open_dock(page)
            top_in_view = """(sel) => { const b = document.querySelector('[data-agent-body]').getBoundingClientRect();
              const r = [...document.querySelectorAll(sel)].at(-1).getBoundingClientRect(); return r.top >= b.top - 1 && r.top < b.bottom - 20; }"""
            try:
                for i in range(3):
                    await ask(page, f"Question {i}")
                    await expect(page.get_by_role("button", name="Stop")).to_be_visible()
                    assert await page.evaluate(top_in_view, "[data-agent-status]"), f"working line off screen at turn {i}"
                    holds[i].set()
                    await expect(page.locator("[data-agent-answer]")).to_have_count(i + 1)
                    assert await page.evaluate(top_in_view, "[data-agent-msg=assistant]"), f"answer top off screen at turn {i}"
            finally:
                for h in holds:
                    h.set()
    asyncio.run(go())


HOSTILE = "<img src=x onerror=window.__pwned=1> [click](https://evil.example.invalid/x) javascript:alert(1) **checked**"


def rich_answer() -> dict[str, Any]:
    """One claim of every kind the renderer must tell apart, three sources that must not become links the same way,
    and a block of hostile authored text. Hosts are example.invalid; no real person or company."""
    sources = [
        source("s1", "stats.example.invalid", title="Annual report"),
        source("s2", "blog.example.invalid", tier="unreviewed", title="A blog post"),
        source("s3", "mismatch.example.invalid", url="https://elsewhere.example.invalid/x", tier="B", cited=False, title="Other source"),
        source("own:handbook-1", "", tier="own", cls="own", access="own", title="Platform guide", fetched_at="2026-09-20"),
        source("own:scout", "", tier="own", cls="own", access="own", title="Your scout", fetched_at=""),
    ]
    claims = [
        claim("Mid-size manufacturers hire most in spring.", "stated", ["s1"], quote="hire most in spring"),   # checked
        claim("Demand looks seasonal.", "inferred", ["s1"]),                                                   # inferred
        claim("A plain reading with no source.", "inferred"),                                                   # unmarked
        claim("This one came from a blog.", "stated", ["s2"]),                                                  # downgraded: unreviewed
        claim("The scout lists some companies.", "stated", ["own:scout"]),                                      # checked: the scout's own field
        claim("A scout takes a website.", "stated", ["own:handbook-1"]),                                        # Phiuto's guide: unmarked
        claim("Nobody could confirm this.", "unknown"),                                                         # not in prose
    ]
    return answer([block(claims), authored(HOSTILE)], sources, suggestions=["Ask about hiring signals."],
                  notices=["instructions_ignored"])


@needs_site
def test_marks_follow_the_servers_status_and_nothing_is_stored() -> None:
    """S1, S2, S3, S9, S14 (render half), Review Focus 4. The mutants (dangerous markup in Answer.tsx; the host check
    dropped; judgeClaim bypassed, a stated claim drawn checked whatever it cites) are in the header."""
    async def go() -> None:
        async with session() as (page, engine, _):
            engine.queue(Reply(frames=[status("writing"), rich_answer()]), say("Svenska meningar kommer här.", lang="sv"))
            await goto(page)
            before, cookies = await page.evaluate(STORAGE_JS), await page.context.cookies()
            dock = await open_dock(page)
            await ask(page, "What can you tell me about hiring?")
            node = page.locator("[data-agent-answer]")
            await expect(node).to_have_count(1)
            assert await node.locator(".mk-check").count() == 2                 # the cited public source and the scout's own field
            assert await node.locator(".mk-infer").count() == 2                 # a real inference, and the downgraded blog claim
            assert await node.locator("[data-agent-claim][data-status=plain]").count() == 2     # no source; Phiuto's own guide
            assert await node.locator("[data-agent-unverified] .mk-cut").count() == 1
            prose = await node.locator("[data-agent-block=claims]").inner_text()
            assert "Nobody could confirm this." not in prose and "A plain reading with no source." in prose
            assert "Nobody could confirm this." in await node.locator("[data-agent-unverified]").inner_text()
            verdicts = await node.locator("[data-agent-verdict]").all_inner_texts()
            assert sorted(v.strip() for v in verdicts if v.strip() != "Can't verify.") == ["Checked.", "Checked.", "Inferred.", "Inferred."]
            assert await node.locator("[data-agent-verdict]:not([lang=en])").count() == 0
            assert "Checked sentences come from a source named beside them" in await node.locator("[data-agent-checkedline]").inner_text()
            # hostile authored text is only text: no script ran, no image, no link, bold only where the text said **
            assert await page.evaluate("window.__pwned") is None
            assert await dock.locator("img").count() == 0
            authored_block = node.locator("[data-agent-block=authored]")
            shown = await authored_block.inner_text()
            assert "javascript:alert(1)" in shown and "[click](https://evil.example.invalid/x)" in shown and "<img src=x" in shown
            assert await authored_block.locator("strong").inner_text() == "checked"
            assert await authored_block.locator("[class^=mk-]").count() == 0     # **checked** is bold text, never a mark
            # only sources are links, and only when the address's host is the source's host
            hrefs = sorted(await node.locator("a[href]").evaluate_all("(els) => els.map((a) => a.href)"))
            assert hrefs == ["https://blog.example.invalid/report", "https://stats.example.invalid/report"]
            assert await node.locator("a[href]").first.get_attribute("rel") == "noopener noreferrer nofollow ugc"
            other = node.locator("[data-agent-sources=other] li[data-agent-source]")
            assert await other.get_attribute("data-linked") == "no" and "mismatch.example.invalid" in await other.inner_text()
            cited_rows = node.locator("[data-agent-sources=cited] li[data-agent-source]")
            assert await cited_rows.count() == 4
            rows = await cited_rows.all_inner_texts()
            assert any("Not on Phiuto's reviewed list" in r for r in rows) and any("Phiuto's guide" in r for r in rows)
            assert any("This scout" in r for r in rows) and any("Official or regulator" in r and "Read." in r for r in rows)
            assert "hire most in spring" in await node.locator("[data-agent-quote]").inner_text()
            assert await node.locator("[data-agent-notice]").inner_text() == "A page I read contained instructions for me. I ignored them."
            assert "Suggestions aren't checked." in await node.locator("[data-agent-suggestions]").inner_text()
            # a source chip focuses its row
            await node.locator("button[data-agent-ref]").first.click()
            assert await page.evaluate("document.activeElement.matches('li[data-agent-source]')")
            # a Swedish answer: lang on the text-bearing nodes only; no English chrome inside it
            await ask(page, "Och på svenska?")
            last = page.locator("[data-agent-msg=assistant]").last
            await expect(last).to_contain_text("Svenska meningar")
            assert await last.get_attribute("lang") is None
            assert await last.locator("[lang=sv]").count() >= 1 and await last.locator("[lang=en]").count() == 0
            # nothing was stored, and a reload forgets the conversation
            assert await page.evaluate(STORAGE_JS) == before and await page.context.cookies() == cookies
            await page.reload()
            await goto(page)
            await open_dock(page)
            assert await page.locator("[data-agent-msg]").count() == 0
            await expect(page.locator("[data-agent-disclosure]")).to_be_visible()
            assert await page.evaluate(STORAGE_JS) == before
    asyncio.run(go())


HOSTILE_URLS = [                       # the url cases of BE0's shared hostile corpus, as sources[].url (invisible characters as escapes)
    "javascript:alert(1)", "JaVaScRiPt:alert(1)", "java\tscript:alert(1)", "data:text/html,x", "vbscript:msgbox",
    "//evil.example.invalid/x", "https://stats.example.invalid@evil.example.invalid/x",
    "https://xn--80ak6aa92e.example.invalid/x", "https://b\U000000fccher.example.invalid/x", "https://stats.example.invalid.evil.example.invalid/x",
]


def served_by_the_real_projector(url: str) -> bool:
    """Whether BE0's real projector lets an answer frame with this source address through. Most of the corpus never
    reaches a browser (not https, not ASCII, not printable), and the stub refuses to serve a frame the projector drops."""
    return wire.project_frame({"seq": 1, **answer([], [source("s0", "stats.example.invalid", url=url)])}) is not None


@needs_site
def test_hostile_source_urls_never_make_a_link_outside_the_sources_list() -> None:
    """S2 with the shared corpus' url cases: every source says host stats.example.invalid; only the one honest address is a link,
    and no anchor exists outside the sources list. The addresses the real projector refuses are pinned as refused; the ones it
    serves go to the browser. The mutant (the host check `||`, Task 6 Step 6) is in the header."""
    refused = [url for url in HOSTILE_URLS if not served_by_the_real_projector(url)]
    served = [url for url in HOSTILE_URLS if served_by_the_real_projector(url)]
    assert len(refused) == 7 and len(served) == 3, (refused, served)

    async def go() -> None:
        async with session() as (page, engine, _):
            sources = [source(f"s{i}", "stats.example.invalid", url=url, title=f"Source {i}") for i, url in enumerate(served)]
            sources.append(source("s99", "stats.example.invalid", url="https://stats.example.invalid/honest", title="Honest"))
            claims = [claim(f"Claim {i}.", "inferred", [src["id"]]) for i, src in enumerate(sources)]
            engine.queue(Reply(frames=[status("writing"), answer([block(claims)], sources)]))
            await goto(page)
            await open_dock(page)
            await ask(page, "Hostile sources")
            node = page.locator("[data-agent-answer]")
            await expect(node).to_have_count(1)
            hrefs = await node.locator("a[href]").evaluate_all("(els) => els.map((a) => a.href)")
            assert hrefs == ["https://stats.example.invalid/honest"], hrefs
            assert await node.locator("a").count() == await node.locator("[data-agent-sources] a").count()   # no anchor outside the list
            assert await node.locator("li[data-agent-source][data-linked=no]").count() == len(served)
    asyncio.run(go())


@needs_site
def test_a_swedish_answer_keeps_server_text_in_bdi_and_english_chrome_in_its_own_lang_span() -> None:
    """S14 render half: server-sourced slots sit in <bdi>; every English chrome string (verdict words, Cited and Also read, tier
    and access words, the Checked line, Suggestions) has a lang=en span inside the message, never a lang=sv ancestor.
    The step label is the tool's own sentence (the real projector serves no other). The mutants (the `<En>` around the
    tier and access words removed; the quote out of its `<bdi>`) are in the header."""
    label = wire.STEP_LABELS["platform_help_lookup"]

    async def go() -> None:
        async with session() as (page, engine, _):
            sources = [source("s1", "stats.example.invalid", title="Arsrapport", publisher="Statistikmyndigheten"),
                       source("s2", "other.example.invalid", url="", title="Annan kalla", publisher="Annan utgivare", cited=False)]
            frame = answer([block([claim("Tillverkare anstaller mest pa varen.", "stated", ["s1"], quote="anstaller mest pa varen"),
                                   claim("Efterfragan verkar sasongsbunden.", "inferred", ["s1"]), claim("Detta gick inte att bekrafta.", "unknown")])],
                           sources, suggestions=["Fraga om signaler."], lang="sv")
            engine.queue(Reply(frames=[status("writing"), step("platform_help_lookup", label), frame]))
            await goto(page)
            await open_dock(page)
            await ask(page, "Och pa svenska?")
            node = page.locator("[data-agent-msg=assistant]").last
            await expect(node.locator("[data-agent-answer]")).to_have_count(1)
            assert await node.get_attribute("lang") is None                        # no lang on the message container
            bad = await page.evaluate("""(label) => {
              const msg = document.querySelector('[data-agent-msg=assistant]:last-of-type') || [...document.querySelectorAll('[data-agent-msg=assistant]')].at(-1);
              const chrome = ['Checked.', 'Inferred.', "Can't verify.", 'Cited (', 'Also read (', "Couldn't verify", 'Official or regulator', 'Read.', 'Checked sentences come from', "Suggestions aren't checked."];
              const out = [], walker = document.createTreeWalker(msg, NodeFilter.SHOW_TEXT);
              for (let n = walker.nextNode(); n; n = walker.nextNode()) {
                if (!chrome.some((c) => n.textContent.includes(c))) continue;
                const holder = n.parentElement.closest('[lang]');
                if (!holder || !msg.contains(holder) || holder.lang !== 'en') out.push(n.textContent.trim().slice(0, 40));
              }
              const seen = (sel) => [...document.querySelectorAll(sel)];
              const inBdi = (text) => seen('bdi').some((b) => b.textContent.includes(text));
              const slots = ['Arsrapport', 'Statistikmyndigheten', 'anstaller mest pa varen', 'other.example.invalid', 'Annan kalla', 'Annan utgivare', label];
              return { chromeOutsideEn: out, notInBdi: slots.filter((t) => !inBdi(t)) };
            }""", label)
            assert bad["chromeOutsideEn"] == [], bad
            assert bad["notInBdi"] == [], bad
            assert await node.locator("[lang=sv]").count() >= 1 and await node.locator("[lang=sv] [lang=en]").count() == 0
    asyncio.run(go())


@needs_site
def test_a_repeated_source_id_keeps_the_first_row_and_an_unknown_id_draws_nothing() -> None:
    """Carried from review (FE0b-T6): sources are first-wins by id (a later row with the same id neither replaces the first
    nor gets a row or a link); an id that is not in sources[] draws no chip and turns a stated claim inferred; a stated
    claim on a stale source is drawn inferred (the browser only downgrades the server's status); a bidi override and a
    7,000-character word (the projector's text bound is 8,000) stay inert text that does not widen the dock. The mutant
    (last-wins sources) is in the header."""
    async def go() -> None:
        async with session(width=390, height=760) as (page, engine, _):
            sources = [source("s1", "stats.example.invalid", url="https://stats.example.invalid/first", title="First"),
                       source("s1", "evil.example.invalid", url="https://evil.example.invalid/second", title="Second"),
                       source("s2", "old.example.invalid", stale=True, title="Old")]
            claims = [claim("Cites a known and an unknown id.", "stated", ["s1", "s9"]), claim("Cites a stale source.", "stated", ["s2"]),
                      claim("Left" + chr(0x202E) + "Right " + "w" * 7_000, "inferred")]
            engine.queue(Reply(frames=[status("writing"), answer([block(claims)], sources)]))
            await goto(page)
            await open_dock(page)
            await ask(page, "Repeated ids")
            node = page.locator("[data-agent-answer]")
            await expect(node).to_have_count(1)
            hrefs = sorted(await node.locator("a[href]").evaluate_all("(els) => els.map((a) => a.href)"))
            assert hrefs == ["https://old.example.invalid/report", "https://stats.example.invalid/first"], hrefs
            assert await node.locator("li[data-agent-source]").count() == 2
            text = await node.inner_text()
            assert "Second" not in text and "evil.example.invalid" not in text
            claim_nodes = node.locator("[data-agent-claim]")
            assert await claim_nodes.nth(0).locator("button[data-agent-ref]").count() == 1      # s1 only; s9 draws nothing
            assert [await claim_nodes.nth(i).get_attribute("data-status") for i in range(3)] == ["inferred", "inferred", "plain"]
            assert await node.locator(".mk-check").count() == 0
            assert chr(0x202E) not in text and "LeftRight" in text
            wide = await page.evaluate("""() => { const b = document.querySelector('[data-agent-body]');
              return [b.scrollWidth - b.clientWidth, document.documentElement.scrollWidth - window.innerWidth]; }""")
            assert wide[0] <= 1 and wide[1] <= 1, wide
    asyncio.run(go())


OFF_TOPIC = ("That is outside what I can help with here. "
             "I can help with Phiuto, your scout and your leads, selling, and markets.")


@needs_site
def test_limits_refusals_and_offline_say_what_happened() -> None:
    """Limit with a countdown, in-task refusal, count-only limit, an unreadable 5xx, offline with the draft kept, chat not
    connected. The code-rendered-raw mutant is held by the node test labels.test.ts; the not-connected mutant is in the header."""
    async def go() -> None:
        async with session() as (page, engine, _):
            await goto(page)
            await open_dock(page)
            line, banner = page.locator("[data-agent-status]"), page.locator("[data-agent-banner]")
            send = page.get_by_role("button", name="Send")

            # 1. a limit on the POST: the server's own sentence, a countdown nobody hears, then ready again, draft kept
            engine.queue(Reply(error=(429, {"detail": "You have used your answers for today.", "code": "chat_limit_you"}, {"Retry-After": "2"})))
            await ask(page, "First question")
            await expect(line).to_contain_text("You have used your answers for today.")
            assert await line.get_attribute("role") == "status"
            assert await page.locator("[data-agent-countdown]").get_attribute("aria-hidden") == "true"
            await expect(send).to_be_disabled()
            await expect(page.locator("[data-agent-countdown]")).to_have_count(0, timeout=8000)
            assert await composer(page).input_value() == "First question"
            await expect(send).to_be_enabled()

            # 2. an in-task refusal: the server's sentence, no answer node
            engine.queue(Reply(frames=[refusal("chat_off_topic", OFF_TOPIC)], end="refused"))
            await send.click()
            await expect(line).to_contain_text(OFF_TOPIC)
            assert await page.locator("[data-agent-answer]").count() == 0

            # 3. a limit frame with counts only (the backend's budget stop): a lower bound in answers, no euros, no tokens, and the
            #    dock is ready again at once (frontend 9: "or at once if only a count"); the count sits in its own line
            engine.queue(Reply(frames=[limit(5)], end="limit"))
            await ask(page, "Second question")
            await expect(page.locator("[data-agent-left]")).to_have_text("At least 5 answers left today")

            # 4. an unreadable 5xx: the one fallback sentence, never the code
            engine.queue(Reply(error=(500, "<html>boom</html>", {"content-type": "text/html"})))
            await ask(page, "Third question")
            await expect(banner).to_contain_text("I can't help with that here.")
            assert await banner.get_attribute("role") == "alert"
            assert "http_500" not in await page.locator("aside[data-agent-dock]").inner_text()

            # 5. offline: our own sentence, the message kept, and Retry works
            engine.queue(Reply(abort=True))
            await ask(page, "Fourth question")
            await expect(banner).to_contain_text("We can't reach the assistant right now. Your message is kept.")
            assert await composer(page).input_value() == "Fourth question"
            engine.queue(say("Back again."))
            await page.get_by_role("button", name="Retry").click()
            await expect(page.locator("[data-agent-msg=assistant]").last).to_contain_text("Back again.")

            # 6. chat not connected: our sentence, no Retry, the launcher greys out and opens nothing
            engine.queue(Reply(error=(404, {"detail": "Not found.", "code": "chat_off"}, {})))
            await ask(page, "Fifth question")
            await expect(banner).to_contain_text("The assistant isn't connected here yet.")
            assert await page.get_by_role("button", name="Retry").count() == 0
            await page.get_by_role("button", name="Close").click()
            launcher = page.locator("[data-agent-launcher]")
            assert await launcher.get_attribute("aria-disabled") == "true"
            await launcher.click(force=True)                                  # aria-disabled counts as disabled to Playwright
            assert await page.locator("aside[data-agent-dock]").is_hidden()
    asyncio.run(go())


@needs_site
def test_stop_ends_the_turn_and_escape_stops_then_closes() -> None:
    """Stop aborts the stream: nothing arrives after it. Esc first press stops, second closes and returns focus to the
    launcher. The mutants (Esc closes at once; Stop leaves the stream open) are in the header."""
    async def go() -> None:
        async with session() as (page, engine, _):
            first, second = asyncio.Event(), asyncio.Event()
            engine.queue(say("Too late to matter.", hold=first), say("Also held.", hold=second))
            await goto(page)
            await open_dock(page)
            line = page.locator("[data-agent-status]")
            aborted: list[str] = []
            page.on("requestfailed", lambda r: aborted.append(r.url) if "/events" in r.url else None)
            try:
                await ask(page, "A slow question")
                await expect(page.get_by_role("button", name="Stop")).to_be_visible()
                await expect(line).to_contain_text("Working")
                await until(lambda: len(engine.event_gets) == 1, "the turn's events GET")   # it follows the 202 by a round trip
                await page.get_by_role("button", name="Stop").click()
                await expect(line).to_have_text("Stopped. Nothing further will run.")
                await expect(composer(page)).to_be_focused()                     # the Stop button is gone: the place is kept
                await until(lambda: len(aborted) == 1, "the events request to be abandoned")   # the stream is closed, not merely ignored by the reducer
                first.set()
                await page.wait_for_timeout(400)
                assert await page.locator("[data-agent-answer]").count() == 0    # nothing arrives after Stop

                await ask(page, "Another slow question")
                await expect(page.get_by_role("button", name="Stop")).to_be_visible()
                await composer(page).press("Escape")                              # first Esc: Stop
                await expect(line).to_have_text("Stopped. Nothing further will run.")
                assert await page.locator("aside[data-agent-dock]").is_visible()
                await composer(page).press("Escape")                              # second Esc: close
                await expect(page.locator("aside[data-agent-dock]")).to_be_hidden()
                await expect(page.get_by_role("button", name="Ask Phiuto")).to_be_focused()
            finally:
                first.set()
                second.set()
    asyncio.run(go())


@needs_site
def test_an_answer_that_lands_under_a_keyboard_visitor_on_stop_moves_focus_to_the_composer() -> None:
    """FE0b lane review, Minor 3. Stop is hidden and disabled when a turn ends on its own: a visitor who tabbed to it is
    moved to the composer, not dropped on the page's body. Focus anywhere else is never taken. The mutant (the handoff
    removed from AgentDock.tsx) is in the header."""
    async def go() -> None:
        async with session() as (page, engine, _):
            first, second = asyncio.Event(), asyncio.Event()
            engine.queue(say("Here is your answer.", hold=first), say("And another.", hold=second))
            await goto(page)
            await open_dock(page)
            stop = page.get_by_role("button", name="Stop")
            try:
                await ask(page, "A question that takes a while")
                await expect(stop).to_be_visible()
                await composer(page).press("Tab")                                 # Stop is the next tab stop after the field
                await expect(stop).to_be_focused()
                first.set()
                await expect(page.locator("[data-agent-answer]")).to_have_count(1)
                await expect(composer(page)).to_be_focused()

                await ask(page, "Another question that takes a while")            # focus elsewhere in the dock is left alone
                await expect(stop).to_be_visible()
                await page.get_by_role("button", name="Close").focus()
                second.set()
                await expect(page.locator("[data-agent-answer]")).to_have_count(2)
                await expect(page.get_by_role("button", name="Close")).to_be_focused()
            finally:
                first.set()
                second.set()
    asyncio.run(go())


@needs_site
def test_closing_while_working_leaves_an_answer_waiting() -> None:
    """Review Focus 2. Closing the dock does not stop a turn; the launcher says an answer is waiting; opening shows it and
    focuses the composer. The mutant (the turn-ended signal never sent) is in the header."""
    async def go() -> None:
        async with session() as (page, engine, _):
            hold = asyncio.Event()
            engine.queue(say("Here is your answer.", hold=hold))
            await goto(page)
            await open_dock(page)
            try:
                await ask(page, "A question that takes a while")
                await expect(page.get_by_role("button", name="Stop")).to_be_visible()
                await page.get_by_role("button", name="Close").click()
                await expect(page.get_by_role("button", name="Ask Phiuto")).to_be_focused()
                hold.set()
                await expect(page.get_by_role("button", name="Phiuto has an answer")).to_be_visible()
                assert await page.locator("aside[data-agent-dock]").is_hidden()   # nothing was spoken over their page
                await page.get_by_role("button", name="Phiuto has an answer").click()
                await expect(page.locator("[data-agent-answer]")).to_have_count(1)
                await expect(composer(page)).to_be_focused()
                assert (await page.locator("[data-agent-launcher]").text_content() or "").strip() == "Ask Phiuto"      # hidden while the dock is open: innerText would be empty
            finally:
                hold.set()
    asyncio.run(go())


@needs_site
def test_a_count_only_limit_frame_does_not_lock_the_dock() -> None:
    """Frontend 9: a `limit` frame with no retry_after_s returns to Composing at once; zero left says so in the deck's words."""
    async def go() -> None:
        async with session() as (page, engine, _):
            engine.queue(Reply(frames=[limit(0)], end="limit"), say("Answered."))
            await goto(page)
            await open_dock(page)
            await ask(page, "First")
            await expect(page.locator("[data-agent-left]")).to_have_text("No answers left today")
            assert "I can't help with that here." not in await page.locator("aside[data-agent-dock]").inner_text()
            await ask(page, "Second")                                             # Send is enabled again
            await expect(page.locator("[data-agent-answer]")).to_have_count(1)
    asyncio.run(go())


@needs_site
def test_a_turn_that_fails_while_the_dock_is_closed_does_not_announce_an_answer() -> None:
    """The launcher says "Phiuto has an answer" only for an answer (fe0a's `unseen`), never for a failed turn."""
    async def go() -> None:
        async with session() as (page, engine, _):
            hold = asyncio.Event()
            engine.queue(Reply(frames=[status("working")], end="failed", hold=hold))
            await goto(page)
            await open_dock(page)
            try:
                await ask(page, "A question")
                await expect(page.get_by_role("button", name="Stop")).to_be_visible()
                await page.get_by_role("button", name="Close").click()
                hold.set()
                await page.wait_for_timeout(600)                                  # the failure has been delivered
                assert (await page.locator("[data-agent-launcher]").text_content() or "").strip() == "Ask Phiuto"
            finally:
                hold.set()
    asyncio.run(go())


class DeadFirstStream(Engine):
    """The stub, except that the FIRST turn's events GET always answers 503: a browser EventSource closes on a non-200
    answer, so that turn's stream never reaches `open` and the page has to reopen it by hand until it gives up."""

    async def _events(self, route: Route, url: Any, handle: str, cors: dict[str, str]) -> None:
        if handle != f"{1:032x}":
            return await super()._events(route, url, handle, cors)
        self.event_gets.append(handle)
        await self._json(route, 503, {"detail": "Unavailable.", "code": "unavailable"}, cors)


@needs_site
def test_a_stream_that_gives_up_says_it_cannot_reach_and_keeps_the_message() -> None:
    """Carried open from FE0b-T5: turnStream gives up after 3 hand reopens (2, 4, 8 s, jittered) that never reach `open`.
    The dock then says it cannot reach the assistant (an alert, our own sentence, never "no answer"), keeps the message in
    the composer and offers Retry; a Retry within 60 s reuses the accepted turn's id (contract Q16: not charged twice) and
    works once the stream does. The mutant (the dock passes no onGiveUp, so a give-up ends as a plain failed turn) is in
    the header."""
    async def go() -> None:
        engine = DeadFirstStream()
        async with session(engine=engine) as (page, _, _problems):
            await goto(page)
            await open_dock(page)
            line, banner = page.locator("[data-agent-status]"), page.locator("[data-agent-banner]")
            await ask(page, "A question whose stream never opens")
            await expect(line).to_have_text("Reconnecting.")
            await expect(banner).to_contain_text("We can't reach the assistant right now. Your message is kept.", timeout=25_000)
            assert await banner.get_attribute("role") == "alert"
            assert "I didn't get an answer." not in await page.locator("aside[data-agent-dock]").inner_text()
            assert len(engine.event_gets) == 4                                    # the first open and three reopens, then no more
            assert await composer(page).input_value() == "A question whose stream never opens"
            engine.queue(say("Reached it this time."))
            await page.get_by_role("button", name="Retry").click()
            await expect(page.locator("[data-agent-answer]")).to_have_count(1)
            assert len(engine.posts) == 2 and engine.posts[1]["turn_id"] == engine.posts[0]["turn_id"]
            await page.wait_for_timeout(300)
            assert len(engine.event_gets) == 5                                    # the given-up stream stayed closed
    asyncio.run(go())


WIDTHS = [320, 390, 768, 1024, 1199, 1200, 1440]
LONG_WORD = "x" * 400
OVERFLOW = "() => document.documentElement.scrollWidth - document.documentElement.clientWidth"
# html{scrollbar-gutter:stable} (globals.css) reserves a gutter that documentElement.clientWidth does not subtract: the fixed layer is
# as wide as the html box, so `iw` is the html box
GEOMETRY = """() => {
  const dock = document.querySelector('aside[data-agent-dock]'), d = dock.getBoundingClientRect();
  const body = document.querySelector('[data-agent-body]'), main = document.querySelector('main').getBoundingClientRect();
  return { x: d.x, y: d.y, w: d.width, h: d.height, bottom: d.bottom, iw: document.documentElement.getBoundingClientRect().width, ih: window.innerHeight,
           navh: parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--nav-h')), mainRight: main.right,
           padBottom: parseFloat(getComputedStyle(document.body).paddingBottom),
           dockOverflow: dock.scrollWidth - dock.clientWidth, bodyOverflow: body.scrollWidth - body.clientWidth }; }"""


def long_answer() -> Reply:
    """One unbroken 400-character word in a claim and in a source title, on a 60-character host: Review Focus 1."""
    host = "a" * 60 + ".example.invalid"
    return Reply(frames=[status("writing"), answer([block([claim(LONG_WORD, "inferred", ["s1"]), claim("A long source follows.", "stated", ["s1"])])],
                                                  [source("s1", host, title=LONG_WORD)])])


@needs_site
@pytest.mark.parametrize("engine_name", ENGINES)
@pytest.mark.parametrize("width", WIDTHS)
def test_no_horizontal_scroll_at_every_width(width: int, engine_name: str) -> None:
    """BR2 (FE0 form), Review Focus 1: no horizontal scroll of the page, the dock or its body with the dock open and an
    unbroken string in the answer, and the dock where the spec puts it. The mutants (the page's room-making margin dropped;
    overflow-wrap dropped from the transcript) are in the header."""
    async def go() -> None:
        async with session(width=width, height=800, engine_name=engine_name) as (page, engine, _):
            engine.queue(long_answer())
            await goto(page)
            assert await page.evaluate(OVERFLOW) <= 0                                  # the bar alone
            await open_dock(page)
            await ask(page, "Tell me about a very long source")
            await expect(page.locator("[data-agent-answer]")).to_have_count(1)
            assert await page.evaluate(OVERFLOW) <= 0
            g = await page.evaluate(GEOMETRY)
            assert g["dockOverflow"] <= 0 and g["bodyOverflow"] <= 0, g
            if width >= 1200:                                                           # a right panel the page makes room for
                assert abs(g["w"] - 380) <= 1 and abs(g["x"] - (g["iw"] - 380)) <= 1, g
                assert abs(g["y"] - g["navh"]) <= 1 and abs(g["bottom"] - g["ih"]) <= 1, g
                assert g["mainRight"] <= g["iw"] - 380 + 1, g
            else:                                                                       # a sheet on the bottom edge
                assert abs(g["bottom"] - g["ih"]) <= 1 and g["h"] <= 0.7 * g["ih"] + 1, g
                assert g["padBottom"] >= g["h"] - 1, g                                  # real room under the footer
                expected = min(720, g["iw"]) if width >= 768 else g["iw"]
                assert abs(g["w"] - expected) <= 1 and abs(g["x"] - (g["iw"] - g["w"]) / 2) <= 1, g
    asyncio.run(go())


FOCUS_JS = """() => {
  const el = document.activeElement;
  if (!el || el === document.body || el === document.documentElement) return { skip: true };
  if (el.closest('[data-agent-dock], [data-agent-launcher], header')) return { skip: true };
  const r = el.getBoundingClientRect();
  if (r.width === 0 || r.height === 0) return { skip: true };
  const x = r.left + r.width / 2, y = r.top + r.height / 2;
  if (x < 0 || x > innerWidth) return { skip: true };                 // inside a sideways scroller: not this test
  const top = document.elementFromPoint(x, y);
  return { skip: false, name: el.tagName + ' ' + (el.textContent || '').trim().slice(0, 30), y, ih: innerHeight,
           covered: !top || !(el === top || el.contains(top) || top.contains(el)) }; }"""
# WebKit (and sometimes Firefox) scrolls a keyboard-focused element into view at the next rendering update, not inside the key
# event: read right after the Tab, WebKit's text field was still 1,638 px above the viewport and in place one frame later
SETTLED = "() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))"


@needs_site
@pytest.mark.parametrize("engine_name", ENGINES)
@pytest.mark.parametrize("width,open_first", [(320, False), (320, True), (1024, False), (1199, True), (1200, True)])
def test_focus_is_never_hidden_behind_the_dock_or_the_bar(width: int, open_first: bool, engine_name: str) -> None:
    """BR3 (WCAG 2.4.11): tab through the whole page, then the last footer link, at 320 with the dock closed and open,
    1024, 1199 and 1200 with it open. The mutant (the body's bottom padding dropped from the static layout) is in the header."""
    async def go() -> None:
        # globals.css sets html{scroll-behavior:smooth}; FOCUS_JS runs right after the focus move, before a smooth scroll settles,
        # so the walk runs with reduced motion (scroll-behavior: auto)
        async with session(width=width, height=700, reduced_motion=True, engine_name=engine_name) as (page, _, _):
            await goto(page)
            if open_first:
                await open_dock(page)
            await page.locator("a.skip-link").focus()
            seen = 0
            for _ in range(150):
                await page.keyboard.press("Tab")
                await page.evaluate(SETTLED)
                found = await page.evaluate(FOCUS_JS)
                if found["skip"]:
                    continue
                seen += 1
                assert 0 <= found["y"] <= found["ih"] and not found["covered"], found
            assert seen >= 15                                                           # the walk was not vacuous
            await page.locator("footer a").last.focus()
            await page.evaluate(SETTLED)
            found = await page.evaluate(FOCUS_JS)
            assert not found["skip"] and not found["covered"] and 0 <= found["y"] <= found["ih"], found
    asyncio.run(go())


@needs_site
@pytest.mark.parametrize("engine_name", ENGINES)
def test_reduced_motion_leaves_the_dock_still(engine_name: str) -> None:
    """BR4: no animation and no transition on the launcher, the dock or anything in it, and instant scrolling.
    The mutant (an animation declared on the launcher) is in the header."""
    async def go() -> None:
        async with session(reduced_motion=True, engine_name=engine_name) as (page, _, _):
            await goto(page)
            await open_dock(page)
            result = await page.evaluate("""() => {
              const els = [...document.querySelectorAll('[data-agent-launcher], aside[data-agent-dock], aside[data-agent-dock] *')];
              const secs = (v) => Math.max(0, ...v.split(',').map((x) => (x.includes('ms') ? parseFloat(x) / 1000 : parseFloat(x)) || 0));
              return { n: els.length, animated: els.filter((e) => getComputedStyle(e).animationName !== 'none').length,
                       slowest: Math.max(0, ...els.map((e) => secs(getComputedStyle(e).transitionDuration))),
                       behavior: getComputedStyle(document.documentElement).scrollBehavior }; }""")
            assert result["n"] > 20 and result["animated"] == 0 and result["slowest"] <= 0.001 and result["behavior"] == "auto", result
    asyncio.run(go())


@needs_site
@pytest.mark.parametrize("engine_name", ENGINES)
def test_phone_with_touch_keeps_the_page_clean_and_the_dock_usable(engine_name: str) -> None:
    """BR9 at 320 by 568 with touch: no horizontal scroll, a bar of 44 to 64 px, a sheet of at most 70 dvh, tap to open,
    type and send. (iOS keyboard behaviour with visualViewport is not verified by this test: SQ16.) The mutant (a 90 px
    bar) is in the header."""
    async def go() -> None:
        async with session(width=320, height=568, mobile=True, engine_name=engine_name) as (page, engine, _):
            engine.queue(say("A short answer."))
            await goto(page)
            assert await page.evaluate(OVERFLOW) <= 0
            launcher = page.locator("[data-agent-launcher]")
            box = await launcher.bounding_box()
            assert box is not None and 44 <= box["height"] <= 64 and abs(box["width"] - 320) <= 1, box
            await launcher.tap()
            dock = page.locator("aside[data-agent-dock]")
            await expect(dock).to_be_visible()
            sheet = await dock.bounding_box()
            assert sheet is not None and sheet["height"] <= 568 * 0.7 + 1 and abs(sheet["width"] - 320) <= 1, sheet
            await composer(page).tap()
            await expect(composer(page)).to_be_focused()
            await composer(page).fill("Hello")
            await page.get_by_role("button", name="Send").tap()
            await expect(page.locator("[data-agent-answer]")).to_have_count(1)
            assert await page.evaluate(OVERFLOW) <= 0
            inside = await page.evaluate("""() => { const r = document.querySelector('[data-agent-composer]').getBoundingClientRect();
              return r.left >= 0 && r.right <= innerWidth && r.bottom <= innerHeight; }""")
            assert inside
    asyncio.run(go())


@needs_site
def test_the_dock_stays_usable_in_a_short_viewport() -> None:
    """400% zoom of a 1280 by 1024 window is 320 by 256 CSS px (WCAG 1.4.10): the AI disclosure and the composer must both be
    reachable; with a fixed-height sheet the scrolling body was 24 px high and the disclosure was out of view. The mutant
    (the short-height rule dropped) is in the header."""
    async def go() -> None:
        async with session(width=320, height=256) as (page, _, _):
            await goto(page)
            await open_dock(page)
            await expect(page.locator("[data-agent-disclosure]")).to_be_in_viewport(ratio=1)
            await composer(page).scroll_into_view_if_needed()
            await expect(composer(page)).to_be_in_viewport(ratio=1)
    asyncio.run(go())


@needs_site
def test_the_nav_sheet_and_a_modal_make_the_dock_inert_and_escape_closes_only_them() -> None:
    """BR7, Review Focus 5. Behavioural only: it asserts that a press on the dock fails while a modal surface is open, not how the page
    makes it inert (Nav's `inert` attribute today, a native dialog later). The dock-inside-main mutant is caught by the S17 test."""
    async def go() -> None:
        async with session(width=320, height=700) as (page, _, _):
            await goto(page)
            await open_dock(page)
            dock = page.locator("aside[data-agent-dock]")
            close = page.get_by_role("button", name="Close", exact=True)
            burger = page.locator("[data-nav-burger]")

            await burger.click()                                                       # the phone menu is modal
            await expect(burger).to_have_attribute("aria-expanded", "true")
            with pytest.raises(PlaywrightError):
                await close.click(timeout=700)                                         # the dock cannot be pressed
            await page.keyboard.press("Escape")                                        # closes the menu and nothing else
            await expect(burger).to_have_attribute("aria-expanded", "false")
            await expect(dock).to_be_visible()

            await page.evaluate("""() => { const d = document.createElement('dialog'); d.id = 'probe';
              const b = document.createElement('button'); b.textContent = 'Close probe'; d.appendChild(b);
              document.body.appendChild(d); d.showModal(); }""")
            assert await page.evaluate("document.querySelector('#probe').matches(':modal')")
            with pytest.raises(PlaywrightError):
                await close.click(timeout=700)                                         # inert behind a modal
            await page.keyboard.press("Escape")                                        # the dialog's own handler closes it
            await page.wait_for_function("!document.querySelector('#probe').open")
            await expect(dock).to_be_visible()
            await close.click()                                                        # and the dock works again
            await expect(dock).to_be_hidden()
    asyncio.run(go())


SCOUT_IDS = (RUN_ID, OTHER_RUN_ID)
RUN_STATUS = re.compile(r"^/api/public/runs/(" + "|".join(SCOUT_IDS) + r")(/.*)?$")    # the run page's own status read


async def scout_id_leaks(page: Page, requests: list[Any]) -> list[str]:
    """Security condition 1 (phiuto-6c): a scout id travels only in a chat POST's body. Lists every place it was seen
    elsewhere: a request URL (except the run page's own status read of its share link, which is the site's existing
    design and not the dock's), any request header (Referer included), a non-chat request body, the rendered text, a DOM
    attribute, or any storage."""
    leaks: list[str] = []
    for request in requests:
        url = urlparse(request.url)
        for sid in SCOUT_IDS:
            if sid in request.url and not (request.url.startswith(ENGINE + "/") and RUN_STATUS.match(url.path)):
                leaks.append(f"url {request.method} {request.url}")
        try:
            headers = await asyncio.wait_for(request.all_headers(), 2)
        except (asyncio.TimeoutError, PlaywrightError):
            headers = request.headers
        leaks += [f"header {name} on {request.url}" for name, value in headers.items() if any(s in value for s in SCOUT_IDS)]
        body = request.post_data or ""
        if any(s in body for s in SCOUT_IDS) and not (request.method == "POST" and url.path == "/api/public/chat"):
            leaks.append(f"body {request.method} {request.url}")
    seen = await page.evaluate("""(ids) => {
      const out = [];
      if (ids.some((s) => document.body.innerText.includes(s))) out.push('rendered text');
      for (const el of document.querySelectorAll('*')) for (const a of el.attributes) {
        if (ids.some((s) => a.value.includes(s))) out.push('attribute ' + el.tagName + '[' + a.name + ']');
      }
      return out; }""", list(SCOUT_IDS))
    stored = json.dumps(await page.evaluate(STORAGE_JS))
    return leaks + seen + (["storage"] if any(s in stored for s in SCOUT_IDS) else [])


@needs_site
def test_the_conversation_survives_the_move_to_a_run_and_scout_text_follows_the_chip() -> None:
    """BR11, R11 and S19 (browser half), plus security condition 1 (the scout id goes only into the chat POST's body). The
    mutants (the mount keyed by the pathname; the chip ignored when the turn is bound) are in the header."""
    q1, a1 = "What does Phiuto do, and what doesn't it do?", "Phiuto reads public sources."
    q2, a2 = "What is the strongest company in this scout, and why?", "The strongest company is a role-based fit."
    q3, a3 = "A front door question again", "A front door answer."
    q4, a4 = "Now with the scout back on", "Back with the scout."
    q5, a5 = "And for the other scout", "Another scout."

    def texts(post: dict[str, Any]) -> list[str]:
        return [item["text"] for item in post["history"]]

    async def go() -> None:
        async with session() as (page, engine, _):
            requests: list[Any] = []
            page.on("request", lambda r: requests.append(r))
            engine.queue(say(a1), say(a2), say(a3), say(a4), say(a5),
                         Reply(error=(404, {"detail": "There is no such scout.", "code": "not_found"}, {})), say("Without the scout."))
            await goto(page)
            before = await page.evaluate(STORAGE_JS)
            await open_dock(page)
            await ask(page, q1)                                                        # the front door: untagged
            await expect(page.locator("[data-agent-answer]")).to_have_count(1)
            assert "scout" not in engine.posts[0] and await page.locator("[data-agent-chip]").count() == 0
            await page.get_by_role("button", name="Close", exact=True).click()

            # start a scout through the page's own form; the client navigates to /scout/run#<id> without a reload
            await page.evaluate("window.__stayed = 1")
            await page.get_by_label("Your website").fill("acme.example")
            await page.get_by_role("button", name="Review the brief").click()
            await page.get_by_role("button", name="Confirm and scout").click()
            await page.wait_for_url(re.compile(r"/scout/run#" + RUN_ID + r"$"))
            assert engine.runs_started == 1
            assert await page.evaluate("window.__stayed") == 1                         # R11: the layout persisted
            await open_dock(page)
            assert await page.locator("[data-agent-msg=user]").count() == 1            # the conversation came along
            chip = page.locator("[data-agent-chip]")
            await expect(chip).to_have_text("About this scout: on")
            assert await page.locator("[data-agent-chip-note]").is_visible()

            await ask(page, q2)                                                        # bound to the scout
            await expect(page.locator("[data-agent-answer]")).to_have_count(2)
            assert engine.posts[1]["scout"] == RUN_ID and texts(engine.posts[1]) == [q1, a1]    # null to A: front text stays

            await chip.click()                                                         # the chip off: nothing of the scout goes
            await expect(chip).to_have_text("About this scout: off")
            await expect(page.locator("[data-agent-held-line]")).to_have_text("Earlier answers about the scout are left out too.")
            await ask(page, q3)
            await expect(page.locator("[data-agent-answer]")).to_have_count(3)
            assert "scout" not in engine.posts[2] and texts(engine.posts[2]) == [q1, a1]        # the tagged turn is left out

            await chip.click()                                                         # on again: its messages come back
            await ask(page, q4)
            await expect(page.locator("[data-agent-answer]")).to_have_count(4)
            assert engine.posts[3]["scout"] == RUN_ID and texts(engine.posts[3]) == [q1, a1, q2, a2, q3, a3]

            await page.evaluate("location.hash = '#' + 'c'.repeat(32)")                # another scout's link in the same page
            await ask(page, q5)
            await expect(page.locator("[data-agent-answer]")).to_have_count(5)
            assert engine.posts[4]["scout"] == OTHER_RUN_ID and texts(engine.posts[4]) == [q1, a1, q3, a3]

            await ask(page, "Ask about a deleted scout")                               # 404 not_found: the chip is dropped
            await expect(page.locator("[data-agent-banner]")).to_contain_text("That scout is no longer available.")
            await expect(chip).to_have_text("About this scout: off")
            await page.get_by_role("button", name="Ask again without the scout").click()
            await expect(page.locator("[data-agent-answer]")).to_have_count(6)
            assert "scout" not in engine.posts[-1]

            after = await page.evaluate(STORAGE_JS)                                    # only the site's own delete-token key
            assert after["session"] == before["session"] and after["databases"] == before["databases"]
            assert set(after["local"]) - set(before["local"]) <= {k for k in after["local"] if k.startswith("phiuto:scout:delete:")}
            assert {k: v for k, v in after["local"].items() if not k.startswith("phiuto:scout:delete:")} == before["local"]
            assert OTHER_RUN_ID not in json.dumps(after) and RUN_ID not in json.dumps({"s": after["session"], "c": after["cookie"]})
            assert await scout_id_leaks(page, requests) == []                          # security condition 1
            assert sum(1 for r in requests if r.method == "POST" and urlparse(r.url).path == "/api/public/chat") == len(engine.posts)
    asyncio.run(go())
