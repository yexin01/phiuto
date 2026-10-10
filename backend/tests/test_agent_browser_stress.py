"""Ask Phiuto's dock under a soak, in a real browser (engineering standards ST-07, ST-08; plan X3, the browser half).

Same harness as plan w1e's `test_agent_browser.py`, used by import (its stub engine, its session with the page-error,
hydration, CSP and contract checks, and its helpers), so the stub cannot drift. Skipped, with the reason printed (`-rs`),
unless PHIUTO_E2E_SITE names a served flag-on production build, exactly like the w1e tests: serve it with
`${TMPDIR:-/tmp}/phiuto-e2e.sh on` (plan w1e, Task 0) and run this file with the command of plan X3, Task 8, which fills
PHIUTO_E2E_ENGINES with the engines that already launch. Chromium is required; Firefox and WebKit run the parametrised
subset only if they launch (never installed here).

No fixed sleep: every wait is an `expect`, the stub's own state (`B.until`), or a page-side wait on animation frames.
The seed and the scale are the stress knobs of the node half: PHIUTO_STRESS_SEED (default 20261007), PHIUTO_STRESS_SCALE.

Mutants (plan X3 Task 9; chromium, on the overlay harness AND the private build tree unless named, RED then restored by
cmp against the repo file then GREEN; never a repo file). Rows and RED lines (overlay / build where they differ):
seen red 2026-10-09 (overlay + build): B1 transcript cap removed (build: `* 100`) -> three_hundred_messages: `Expected count '200' Actual value: 300`
seen red 2026-10-09 (overlay; build on X3-T9's anchor): B2 a document listener on every open -> two_hundred_open_close: 328 -> 518 / 493 -> 683
seen red 2026-10-09 (overlay + build): B3X overflowWrap off Transcript + Answer.tsx P, ROW, root -> resize_storm: `body: 2294` / 2640 (B3 alone: redundant)
seen red 2026-10-09 (overlay; build on X3-T9's anchor): B4 useTurn.ts stop() aborts but no longer closes the stream -> fifty_stops: fetched again
seen red 2026-10-09 (overlay + build): B5 dockShared.ts: an animation on the launcher -> reduced_motion_holds_through_a_soak: `'animated': 1`
seen red 2026-10-09 (overlay + build): B6 Transcript.tsx: the user bubble 400 px wide at least -> 400_percent_zoom: `body: 107` at 320 by 256
seen red 2026-10-09 (overlay + build): B7 the starters shown again once an answer is ready -> layout_shift[390]: 0.2737 / 0.2785 > 0.1
seen red 2026-10-09 (overlay + build): B8 marks.ts linkFor() without its host check (build: B8t) -> hostile[1440]: elsewhere.example.invalid linked
seen red 2026-10-09 (build): Composer.tsx's Stop rendered only while working (pre X3-T8-F1-FIX) -> layout_shift[390]: 0.1993 > 0.1
seen red 2026-10-09 (build, a test copy): the M4 control's box moved by a transform -> layout_shift[390, 1440]: `assert 0 >= 0.005`
seen red 2026-10-09 (overlay, under B4): the fifty_stops failure carries `fifty_stops: seed 20261006 (rerun: PHIUTO_STRESS_SEED=20261007)`
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import random
import re
from typing import Any, AsyncIterator

import pytest
from playwright.async_api import Page, Route, expect

from tests import test_agent_browser as B

needs_site = B.needs_site


def _whole(raw: str | None, lo: int, hi: int) -> int | None:
    """The knob rule of `tools/checks/agent/stress/prng.ts`: a whole number in range, else None."""
    if raw is None or not re.fullmatch(r"[0-9]{1,10}", raw.strip()):
        return None
    value = int(raw.strip())
    return value if lo <= value <= hi else None


_SEED = _whole(os.environ.get("PHIUTO_STRESS_SEED"), 0, 0xFFFFFFFF)
SEED = 20261007 if _SEED is None else _SEED               # a seed of 0 is a seed: no `or` here
SCALE = _whole(os.environ.get("PHIUTO_STRESS_SCALE"), 1, 1000) or 1

TURNS = 150 * SCALE                 # 300 messages: the transcript cap (200) is reached at turn 100
CYCLES = 200 * SCALE                # open and close
STOPS = 50 * SCALE                  # aborts mid-stream
RESIZES = 50 * SCALE
DOM_NODES_MAX = 6_000               # [S] the whole page after 300 messages: about 3x what the plan author measured
NODE_GROWTH_MAX = 1.05              # [S] nodes after turn 150 over nodes after turn 100, once the transcript is capped
LISTENER_SLACK = 4                  # [S] JS event listeners that may differ between open/close cycle 10 and cycle 200
LAYOUT_SHIFT_MAX = 0.1              # [A] Core Web Vitals' "good" CLS, applied to each turn's own shifts (WATCH_JS)
DRIP_RETRY_MS = 50                  # frames 50 ms apart: each events response carries one frame and asks for a 50 ms retry
# the projector's step labels are a closed list (one sentence per tool): any other label drops the frame on the real server
STEP_LABEL = B.wire.STEP_LABELS["platform_help_lookup"]

# Unhandled rejections, and layout shift per turn: the shifts no input excused (hadRecentInput false), summed from one key
# press or pointer press to the next, and the worst such sum kept. Core Web Vitals' CLS is the largest 5 s session window;
# a soak sends its turns back to back with no reading time, which chains windows a visitor never makes, so the bound
# here is per turn (seen 2026-10-07: about 0.04 per answer at 1440 px, 0.32 summed over 10 back-to-back turns).
WATCH_JS = """(() => {
  const x3 = window.__x3 = { rejections: [], turn: 0, worst: 0, total: 0, supported: true };
  addEventListener('unhandledrejection', (e) => x3.rejections.push(String(e.reason).slice(0, 200)));
  const close = () => { x3.worst = Math.max(x3.worst, x3.turn); x3.turn = 0; };
  addEventListener('keydown', close, true);
  addEventListener('pointerdown', close, true);
  try {
    new PerformanceObserver((list) => { for (const e of list.getEntries()) if (!e.hadRecentInput) { x3.turn += e.value; x3.total += e.value; } })
      .observe({ type: 'layout-shift', buffered: true });
  } catch (e) { x3.supported = false; }   // Firefox and WebKit have no layout-shift entries
})();"""

TWO_FRAMES = "() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(() => done(true))))"
# The layout-shift positive control (lane review M4): a fixed 400 px box moved 200 px by `top` (a layout move, not a
# transform), 0.6 s after the last input (an input excuses 0.5 s), must reach WATCH_JS's total. About 0.03 at 1440 px.
SHIFT_SEEN_MIN = 0.005              # [S]
SHIFT_JS = """async () => { const frame = () => new Promise((done) => requestAnimationFrame(done)), x3 = window.__x3, box = document.createElement('div');
  for (const until = performance.now() + 600; performance.now() < until;) await frame();
  box.style.cssText = 'position:fixed;left:0;top:0;width:400px;height:400px;background:gray;z-index:2147483647';
  document.body.append(box); await frame(); await frame(); const before = x3.total; box.style.top = '200px';
  for (const until = performance.now() + 2000; x3.total === before && performance.now() < until;) await frame();
  box.remove(); return x3.total - before; }"""
DOCK_GEOMETRY = """() => {
  const dock = document.querySelector('aside[data-agent-dock]'), body = document.querySelector('[data-agent-body]');
  const d = dock.getBoundingClientRect(), iw = document.documentElement.getBoundingClientRect().width;
  return { page: document.documentElement.scrollWidth - document.documentElement.clientWidth, dock: dock.scrollWidth - dock.clientWidth,
           body: body.scrollWidth - body.clientWidth, left: d.left, right: d.right, iw }; }"""
# fully in the viewport and not under the dock's sticky composer, to a pixel (IntersectionObserver ratios round to 0.98 here)
UNCOVERED = """(el) => { const r = el.getBoundingClientRect(), form = document.querySelector('aside[data-agent-dock] form').getBoundingClientRect();
  return r.top >= -1 && r.bottom <= Math.min(innerHeight, form.top) + 1 && r.height > 0; }"""
MOTION_JS = """() => {
  const els = [...document.querySelectorAll('[data-agent-launcher], aside[data-agent-dock], aside[data-agent-dock] *')];
  const secs = (v) => Math.max(0, ...v.split(',').map((x) => (x.includes('ms') ? parseFloat(x) / 1000 : parseFloat(x)) || 0));
  return { n: els.length, animated: els.filter((e) => getComputedStyle(e).animationName !== 'none').length,
           slowest: Math.max(0, ...els.map((e) => secs(getComputedStyle(e).transitionDuration))),
           behavior: getComputedStyle(document.documentElement).scrollBehavior }; }"""


class DripEngine(B.Engine):
    """w1e's stub, with a slow stream: each events GET returns ONE frame (or the end) and a 50 ms retry, so the browser's
    own reconnect fetches the next one. `hold_at[handle] = k` holds the k-th GET of that turn until `release` is set:
    the page is then mid-stream with a request in flight."""

    def __init__(self) -> None:
        super().__init__()
        self.hold_at: dict[str, int] = {}
        self.release = asyncio.Event()
        self.gets: dict[str, int] = {}

    async def _events(self, route: Route, url: Any, handle: str, cors: dict[str, str]) -> None:
        reply = self.turns.get(handle)
        if reply is None:
            return await self._json(route, 404, {"detail": "There is no such scout.", "code": "not_found"}, cors)
        self.event_gets.append(handle)
        self.gets[handle] = self.gets.get(handle, 0) + 1
        if self.gets[handle] == self.hold_at.get(handle):
            await self.release.wait()
        # the cursor is the stub's own: the k-th GET of a turn serves frame k. The browser's native reconnect sends the
        # first URL again (after=0), and Playwright's intercepted request does not show a Last-Event-ID (seen 2026-10-07)
        after = max(int(B.parse_qs(url.query).get("after", ["0"])[0] or 0), self.gets[handle] - 1)
        body = f"retry: {DRIP_RETRY_MS}\n\n"
        if after < len(reply.frames):
            seq = after + 1
            frame = {"seq": seq, **reply.frames[after]}
            assert B.wire.project_frame(frame) is not None, f"the real backend would drop this frame: {frame.get('kind')!r}"
            body += f"id: {seq}\ndata: {json.dumps(frame)}\n\n"
        else:
            body += f"event: end\ndata: {json.dumps({'status': reply.end})}\n\n"
        await route.fulfill(status=200, headers={**cors, "cache-control": "no-store"}, content_type="text/event-stream; charset=utf-8", body=body)


@contextlib.asynccontextmanager
async def soak(**options: Any) -> AsyncIterator[tuple[Page, B.Engine]]:
    """w1e's session (page errors, hydration, CSP and contract violations fail it on exit), plus unhandled rejections."""
    async with B.session(**options) as (page, engine, _problems):
        await page.add_init_script(WATCH_JS)
        yield page, engine
        assert await page.evaluate("window.__x3 ? window.__x3.rejections : []") == []


# Turns typed and sent from inside the page: React's own value setter, an input event, Enter on the composer, then a wait
# (animation frames, at most 10 s a turn) until the newest message holds the reply. Not Playwright locators: in Chromium
# every locator action or assertion keeps about two DOM nodes alive (measured 2026-10-07: +100 nodes over 50 turns driven
# with locators, +0 driven from the page), which would read as a leak the page does not have.
TALK_JS = """async ({ first, last, word }) => {
  const setValue = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set;
  const frame = () => new Promise((done) => requestAnimationFrame(done));
  for (let n = first; n <= last; n++) {
    const box = document.querySelector('aside[data-agent-dock] textarea[data-agent-composer]');
    setValue.call(box, 'Question ' + n);
    box.dispatchEvent(new Event('input', { bubbles: true }));
    await frame();
    box.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true }));
    const want = word + ' ' + n + '.', until = performance.now() + 10000;
    while (![...document.querySelectorAll('[data-agent-msg=assistant]')].at(-1)?.textContent.includes(want)) {
      if (performance.now() > until) throw new Error('no reply ' + want);
      await frame();
    }
  }
  return true; }"""


async def converse(page: Page, engine: B.Engine, first: int, last: int, word: str = "Reply") -> None:
    """Turns `first` to `last`, each answered `<word> <n>.` by the stub; the page types, sends and waits (TALK_JS)."""
    engine.queue(*[B.say(f"{word} {n}.") for n in range(first, last + 1)])
    assert await page.evaluate(TALK_JS, {"first": first, "last": last, "word": word})


async def counters(page: Page) -> dict[str, int]:
    """Chromium's DOM counters after a forced garbage collection (CDP)."""
    cdp = await page.context.new_cdp_session(page)
    await cdp.send("HeapProfiler.collectGarbage")
    found = await cdp.send("Memory.getDOMCounters")
    await cdp.detach()
    return {"nodes": found["nodes"], "listeners": found["jsEventListeners"], "documents": found["documents"]}


@needs_site
def test_three_hundred_messages_keep_the_transcript_and_the_dom_bounded() -> None:
    """ST-08: 150 turns (300 messages) through the stub. The transcript holds its last 200 messages, the DOM stops
    growing once it is capped, and no page error, rejection or contract violation happens on the way."""
    async def go() -> None:
        async with soak() as (page, engine):
            await B.goto(page)
            await B.open_dock(page)
            capped = TURNS * 2 // 3
            await converse(page, engine, 1, capped)
            await expect(page.locator("[data-agent-msg]")).to_have_count(200)
            at_cap = await counters(page)
            await converse(page, engine, capped + 1, TURNS)
            at_end = await counters(page)
            await expect(page.locator("[data-agent-msg]")).to_have_count(200)
            await expect(page.locator("[data-agent-msg=user]").first).to_contain_text(f"Question {TURNS - 99}")
            assert at_end["nodes"] <= at_cap["nodes"] * NODE_GROWTH_MAX, (at_cap, at_end)
            assert at_end["nodes"] <= DOM_NODES_MAX, at_end
            assert at_end["listeners"] <= at_cap["listeners"] + LISTENER_SLACK, (at_cap, at_end)
    asyncio.run(go())


@needs_site
def test_two_hundred_open_close_cycles_leave_nothing_behind() -> None:
    """ST-08 rapid open and close: focus lands on the composer on every open and on the launcher on every close; one dock
    host, no leftover `data-agent-open`; listeners and nodes the same at cycle 200 as at cycle 10."""
    async def go() -> None:
        async with soak() as (page, engine):
            await B.goto(page)
            await B.open_dock(page)
            await converse(page, engine, 1, 1)
            launcher = page.locator("[data-agent-launcher]")
            seen: dict[int, dict[str, int]] = {}
            for cycle in range(1, CYCLES + 1):
                await B.composer(page).press("Escape")                       # closes the idle dock (frontend 8)
                await expect(launcher).to_be_focused()
                assert await page.evaluate("document.documentElement.hasAttribute('data-agent-open')") is False
                await launcher.click()
                await expect(B.composer(page)).to_be_focused()
                if cycle in (10, CYCLES):
                    seen[cycle] = await counters(page)
            assert await page.locator("[data-agent-host]").count() == 1
            assert await page.locator("aside[data-agent-dock]").count() == 1
            assert seen[CYCLES]["listeners"] <= seen[10]["listeners"] + LISTENER_SLACK, seen
            assert seen[CYCLES]["nodes"] <= seen[10]["nodes"] * NODE_GROWTH_MAX, seen
    asyncio.run(go())


@needs_site
@pytest.mark.parametrize("engine_name", B.ENGINES)
def test_a_resize_storm_never_scrolls_the_page_sideways(engine_name: str) -> None:
    """ST-08 resize storm: 50 seeded widths from 320 to 1440 with the dock open over a 400-character word. After each
    resize settles (two animation frames), neither the page, the dock nor its body scrolls sideways, and the dock is
    inside the viewport."""
    async def go() -> None:
        rnd = random.Random(SEED)
        async with soak(engine_name=engine_name) as (page, engine):
            engine.queue(B.long_answer())
            await B.goto(page)
            await B.open_dock(page)
            await B.ask(page, "Tell me about a very long source")
            await expect(page.locator("[data-agent-answer]")).to_have_count(1)
            for i in range(RESIZES):
                size = {"width": rnd.randint(320, 1440), "height": rnd.randint(500, 900)}
                await page.set_viewport_size(size)
                await page.evaluate(TWO_FRAMES)
                g = await page.evaluate(DOCK_GEOMETRY)
                where = f"resize {i} to {size} (seed {SEED}): {g}"
                assert g["page"] <= 0 and g["dock"] <= 0 and g["body"] <= 0, where
                assert g["left"] >= -1 and g["right"] <= g["iw"] + 1, where
    asyncio.run(go())


@needs_site
@pytest.mark.parametrize("engine_name", B.ENGINES)
def test_fifty_stops_mid_stream_deliver_nothing_late(engine_name: str) -> None:
    """ST-07 and ST-08 in the browser: a slow stream (one frame per response, 50 ms apart) stopped mid-stream 50 times,
    each time with a request in flight. After Stop the turn's stream is never fetched again and its answer never
    appears; the next turn is the barrier that proves time has passed. Mutant B4 (the dock's Stop no longer closes the
    stream: the held request completes, the browser reconnects, and the stopped turn's `end` finishes the next turn)."""
    async def go() -> None:
        rnd = random.Random(SEED ^ 1)
        engine = DripEngine()
        async with soak(engine_name=engine_name, engine=engine) as (page, _):
            await B.goto(page)
            await B.open_dock(page)
            line = page.locator("[data-agent-status]")
            stopped: dict[str, int] = {}
            for n in range(1, STOPS + 1):
                hold = rnd.randint(2, 6)
                engine.release = asyncio.Event()
                engine.queue(B.Reply(frames=[B.status("working"), *[B.step("platform_help_lookup", STEP_LABEL) for _ in range(5)],
                                             B.answer([B.block([B.claim(f"LATE {n}", "inferred")])])]))
                # the hold is armed BEFORE the press: the stub serves the POST and the first GETs while `ask` is still
                # awaiting its click, so a hold armed after it can miss its GET (seen 2026-10-09, firefox, seed 777, turn 37)
                handle = f"{len(engine.turns) + 1:032x}"                        # the stub's next handle (B.Engine._chat)
                engine.hold_at[handle] = hold
                await B.ask(page, f"Slow question {n}")
                await B.until(lambda h=handle, k=hold: engine.gets.get(h, 0) >= k, f"GET {hold} of turn {n}")
                # a short timeout: when a stopped stream leaks, its late `end` finishes THIS turn and Stop never appears
                await page.get_by_role("button", name="Stop").click(timeout=10_000)
                await expect(line).to_have_text("Stopped. Nothing further will run.")
                stopped[handle] = hold
                engine.release.set()                                            # the held response arrives after Stop
            engine.queue(B.say("Barrier."))
            await B.ask(page, "The last question")
            await expect(page.locator("[data-agent-msg=assistant]").last).to_contain_text("Barrier.")
            assert {h: engine.gets.get(h, 0) for h in stopped} == stopped, "a stopped turn's stream was fetched again"
            assert "LATE" not in await page.locator("aside[data-agent-dock]").inner_text()
    try:
        asyncio.run(go())
    except BaseException as error:                  # ST-02 (lane review M6): any failure, a timeout included, names its seed
        error.add_note(f"fifty_stops: seed {SEED ^ 1} (rerun: PHIUTO_STRESS_SEED={SEED})")
        raise


@needs_site
@pytest.mark.parametrize("engine_name", B.ENGINES)
@pytest.mark.parametrize("width", [320, 1440])
def test_a_long_word_and_a_hostile_answer_after_a_soak(width: int, engine_name: str) -> None:
    """After 30 turns, a 400-character word and w1e's hostile answer: no sideways scroll, no script, no image, and the
    only links are the three whose host is the source's own (the long answer's source and w1e's two)."""
    async def go() -> None:
        async with soak(width=width, height=800, engine_name=engine_name) as (page, engine):
            await B.goto(page)
            dock = await B.open_dock(page)
            await converse(page, engine, 1, 30)
            engine.queue(B.long_answer(), B.Reply(frames=[B.status("writing"), B.rich_answer()]))
            await B.ask(page, "A very long word")
            await expect(page.locator("[data-agent-answer]")).to_have_count(31)
            await B.ask(page, "Something hostile")
            await expect(page.locator("[data-agent-answer]")).to_have_count(32)
            g = await page.evaluate(DOCK_GEOMETRY)
            assert g["page"] <= 0 and g["dock"] <= 0 and g["body"] <= 0, g
            assert await page.evaluate("window.__pwned") is None
            assert await dock.locator("img").count() == 0
            hrefs = sorted(set(await dock.locator("a[href]").evaluate_all("(els) => els.map((a) => a.href)")))
            assert hrefs == sorted(f"https://{host}/report" for host in ("a" * 60 + ".example.invalid", "blog.example.invalid", "stats.example.invalid")), hrefs
    asyncio.run(go())


@needs_site
@pytest.mark.parametrize("engine_name", B.ENGINES)
def test_reduced_motion_holds_through_a_soak(engine_name: str) -> None:
    """A11Y-06 after 20 turns and 5 open and close cycles with reduced motion: no animation, no transition and instant
    scrolling on the launcher, the dock and everything in it."""
    async def go() -> None:
        async with soak(reduced_motion=True, engine_name=engine_name) as (page, engine):
            await B.goto(page)
            await B.open_dock(page)
            await converse(page, engine, 1, 20)
            for _ in range(5):
                await B.composer(page).press("Escape")
                await expect(page.locator("[data-agent-launcher]")).to_be_focused()
                await page.locator("[data-agent-launcher]").click()
                await expect(B.composer(page)).to_be_focused()
            result = await page.evaluate(MOTION_JS)
            assert result["n"] > 20 and result["animated"] == 0 and result["slowest"] <= 0.001 and result["behavior"] == "auto", result
    asyncio.run(go())


@needs_site
@pytest.mark.parametrize("engine_name", B.ENGINES)
def test_400_percent_zoom_reflow_after_a_soak(engine_name: str) -> None:
    """WCAG 1.4.10 after 20 turns: 400% zoom of a 1280 by 1024 window is 320 by 256 CSS px. Nothing scrolls sideways, and
    both the newest answer and the composer can be brought fully into view."""
    async def go() -> None:
        async with soak(width=320, height=256, engine_name=engine_name) as (page, engine):
            await B.goto(page)
            await B.open_dock(page)
            await converse(page, engine, 1, 20)
            g = await page.evaluate(DOCK_GEOMETRY)
            assert g["page"] <= 0 and g["dock"] <= 0 and g["body"] <= 0, g
            newest = page.locator("[data-agent-msg=assistant]").last
            await newest.scroll_into_view_if_needed()
            assert await newest.evaluate(UNCOVERED), "the newest answer cannot be brought fully into view"
            await B.composer(page).scroll_into_view_if_needed()
            await expect(B.composer(page)).to_be_in_viewport(ratio=1)
    asyncio.run(go())


# FINDING X3-T8-F1 (2026-10-09, fixed by X3-T8-F1-FIX): at 390 px the composer form dropped from two rows to one when Stop went
# (h 144 -> 92), moving the step card 42 px (0.10 to 0.20 a turn). Composer.tsx now keeps the Stop slot laid out (hidden, inert).


@needs_site
@pytest.mark.parametrize("width", [390, 1440])
def test_layout_shift_stays_under_the_threshold(width: int) -> None:
    """ST-08: 10 slow turns (16 frames 50 ms apart, so each answer lands long after the press) and an open and close:
    the layout shift no input excused stays under 0.1 within every turn. Chromium only: the other engines have no
    layout-shift entries. Mutant B7 (the starters shown again above the transcript once an answer is ready)."""
    async def go() -> None:
        async with soak(width=width, height=800, engine=DripEngine()) as (page, engine):
            await B.goto(page)
            await B.open_dock(page)
            for n in range(1, 11):
                # 16 frames 50 ms apart: the answer lands about 0.8 s after the press, past the 0.5 s an input excuses
                engine.queue(B.Reply(frames=[B.status("working"), *[B.step("platform_help_lookup", STEP_LABEL) for _ in range(14)],
                                             B.answer([B.block([B.claim(f"Slow reply {n}.", "inferred")])])]))
                await B.ask(page, f"Slow question {n}")
                await expect(page.locator("[data-agent-msg=assistant]", has_text=f"Slow reply {n}.")).to_have_count(1)
            await B.composer(page).press("Escape")
            await page.locator("[data-agent-launcher]").click()
            await expect(B.composer(page)).to_be_focused()
            await page.evaluate(TWO_FRAMES)
            x3 = await page.evaluate("({ ...window.__x3, worst: Math.max(window.__x3.worst, window.__x3.turn) })")
            assert x3["supported"] and x3["worst"] <= LAYOUT_SHIFT_MAX, x3
            # positive control, after the reading: a known shift is measured, so a dock that never shifts cannot pass vacuously
            assert await page.evaluate(SHIFT_JS) >= SHIFT_SEEN_MIN, "the observer did not measure a known 200 px shift"
    asyncio.run(go())
