// The turn stream's policy with a fake event stream and a fake clock: frames in order, no replays,
// the first `end` closes, a stale stream says retrying, hand reopens back off, three failed reopens
// or 120 s end the turn, and Stop closes without reopening.
// Mutation record:
//   seen red 2026-10-09 (scratch copy): frames at or below the last seq are no longer dropped (a replay reaches the dock)
//   seen red 2026-10-09 (scratch copy): stop() no longer clears the reopen timer (a closed turn reopens its stream)
//   seen red 2026-10-09 (scratch copy): turnEventsUrl without its handle test (a 31-hex or uppercase handle makes an address)
//   seen red 2026-10-09 (scratch copy): onMessage without its stopped guard (a frame sent to a closed source is delivered)
//   seen red 2026-10-09 (scratch copy): onOpen without its stopped guard (a late open after Stop or end says open)
//   seen red 2026-10-09 (scratch copy): jitter drawn from 0.5+random instead of 0.5+random/2 (a wait above the backoff)
//   seen red 2026-10-09 (scratch copy): jitter drawn from random/2 (a wait below half the backoff)
//   seen red 2026-10-09 (scratch copy): the backoff no longer doubles
//   seen red 2026-10-09 (scratch copy): a successful open no longer resets the backoff
//   seen red 2026-10-09 (scratch copy): a successful open no longer resets the abandonment count
//   seen red 2026-10-09 (scratch copy): stop() no longer clears the stale timer (end leaves a live timer)
//   seen red 2026-10-09 (scratch copy): onError without the stale-source guard (a late error on an old source reopens)
//   seen red 2026-10-09 (scratch copy): a gap in seq dropped (seq must be exactly last+1)
import test from "node:test";
import assert from "node:assert/strict";
import { runTurnStream, turnEventsUrl } from "../../../frontend/src/app/scout/agent/turnStream.ts";
import type { LiveSource, StreamEnv } from "../../../frontend/src/app/scout/agent/turnStream.ts";
import type { EndStatus, Frame } from "../../../frontend/src/app/scout/agent/types.ts";

class Fake implements LiveSource {
  readyState = 0;
  onopen: (() => void) | null = null;
  onmessage: ((e: { data: string }) => void) | null = null;
  onerror: (() => void) | null = null;
  ends: ((e: { data: string }) => void)[] = [];
  closed = false;
  url: string;
  constructor(url: string) { this.url = url; }
  addEventListener(_type: "end", listener: (e: { data: string }) => void): void { this.ends.push(listener); }
  close(): void { this.closed = true; this.readyState = 2; }
  send(frame: object): void { this.onmessage?.({ data: JSON.stringify(frame) }); }
  end(status: string): void { for (const l of this.ends) l({ data: JSON.stringify({ status }) }); }
}

function rig(options: { throwOnOpen?: boolean; bare?: boolean; random?: number } = {}) {
  let now = 0;
  const timers: { id: number; at: number; fn: () => void }[] = [];
  let next = 1;
  const sources: Fake[] = [];
  const env: StreamEnv = {
    url: (after) => `https://engine.example.invalid/e?after=${after}`,
    open: (url) => {
      if (options.throwOnOpen) throw new Error("no stream");
      const s = new Fake(url);
      sources.push(s);
      return s;
    },
    setTimer: (fn, ms) => { const id = next++; timers.push({ id, at: now + ms, fn }); return id; },
    clearTimer: (h) => { const i = timers.findIndex((t) => t.id === h); if (i >= 0) timers.splice(i, 1); },
    random: () => options.random ?? 0,
  };
  const log: string[] = [];
  const frames: Frame[] = [];
  const ends: EndStatus[] = [];
  const stream = runTurnStream(env, {
    onFrame: (f) => frames.push(f), onEnd: (s) => ends.push(s), onConnection: (s) => log.push(s),
    ...(options.bare ? {} : { onGiveUp: (r: string) => log.push(`giveup:${r}`) }),
  });
  const advance = (ms: number): void => {
    const to = now + ms;
    for (;;) {
      timers.sort((a, b) => a.at - b.at);
      const t = timers[0];
      if (t === undefined || t.at > to) break;
      timers.shift();
      now = t.at;
      t.fn();
    }
    now = to;
  };
  return { sources, frames, ends, log, stream, advance, timers };
}
const status = (seq: number) => ({ kind: "status", seq, phase: "working" });

test("frames arrive in order and a replayed seq is dropped", () => {
  const r = rig();
  r.sources[0]?.send(status(1));
  r.sources[0]?.send(status(2));
  r.sources[0]?.send(status(2));
  r.sources[0]?.send({ kind: "debug", seq: 3 });
  assert.deepEqual(r.frames.map((f) => f.seq), [1, 2]);
});

test("the first end closes the stream; a repeated end is ignored; an unknown status is failed", () => {
  const r = rig();
  r.sources[0]?.end("done");
  r.sources[0]?.end("done");
  assert.deepEqual(r.ends, ["done"]);
  assert.equal(r.sources[0]?.closed, true);
  const r2 = rig();
  r2.sources[0]?.end("exploded");
  assert.deepEqual(r2.ends, ["failed"]);
});

test("a routine reconnect says retrying only after 5 s, and open clears it", () => {
  const r = rig();
  r.sources[0]?.onopen?.();
  r.sources[0]?.onerror?.();
  r.advance(4_000);
  assert.equal(r.log.includes("retrying"), false);
  r.advance(1_500);
  assert.equal(r.log.at(-1), "retrying");
  r.sources[0]?.onopen?.();
  assert.equal(r.log.at(-1), "open");
});

test("an abandoned stream is reopened by hand from the last seq, backing off 2 s then 4 s", () => {
  const r = rig();
  r.sources[0]?.send(status(1));
  r.sources[0]?.close();
  r.sources[0]?.onerror?.();
  r.advance(900);
  assert.equal(r.sources.length, 1);
  r.advance(200);
  assert.equal(r.sources.length, 2);
  assert.match(r.sources[1]?.url ?? "", /after=1$/);
  r.sources[1]?.close();
  r.sources[1]?.onerror?.();
  r.advance(1_900);
  assert.equal(r.sources.length, 2);
  r.advance(200);
  assert.equal(r.sources.length, 3);
});

test("three failed reopens end the turn", () => {
  const r = rig();
  for (let i = 0; i < 4; i++) {
    const s = r.sources.at(-1);
    s?.close();
    s?.onerror?.();
    r.advance(31_000);
  }
  assert.equal(r.log.at(-1), "giveup:reopens");
  assert.equal(r.sources.length, 4);
});

test("the 120 s wall clock ends the turn", () => {
  const r = rig();
  r.advance(119_000);
  assert.equal(r.log.includes("giveup:deadline"), false);
  r.advance(2_000);
  assert.equal(r.log.at(-1), "giveup:deadline");
});

test("Stop closes the stream, cancels every timer and never reopens", () => {
  const r = rig();
  r.sources[0]?.close();
  r.sources[0]?.onerror?.();
  assert.ok(r.timers.length > 0);
  r.stream.close();
  r.stream.close();
  assert.equal(r.timers.length, 0);
  r.advance(200_000);
  assert.equal(r.sources.length, 1);
  assert.equal(r.log.filter((s) => s === "closed").length, 1);
});

test("a stream that cannot be opened is unavailable", () => {
  const r = rig({ throwOnOpen: true });
  assert.equal(r.log.at(-1), "giveup:unavailable");
});

test("without an onGiveUp handler the turn simply ends failed", () => {
  const r = rig({ throwOnOpen: true, bare: true });
  assert.deepEqual(r.ends, ["failed"]);
});

test("a frame sent to a source after Stop is not delivered", () => {
  const r = rig();
  r.stream.close();
  r.sources[0]?.send(status(1));
  r.sources[0]?.end("done");
  assert.deepEqual([r.frames.length, r.ends.length], [0, 0]);
});

test("the events address: only a 32-hex handle, a whole-number cursor and an engine make one", () => {
  const base = "https://engine.example.invalid";
  const turn = "a".repeat(32);
  assert.equal(turnEventsUrl(base, turn, 3), `${base}/api/public/chat/${turn}/events?after=3`);
  for (const bad of ["a".repeat(31), "a".repeat(33), "A".repeat(32), `../${"a".repeat(29)}`, `${turn}\n`, ""]) assert.equal(turnEventsUrl(base, bad, 0), null, JSON.stringify(bad));
  for (const after of [-1, 1.5, Number.NaN, Number.POSITIVE_INFINITY, 2 ** 53]) assert.equal(turnEventsUrl(base, turn, after), null, String(after));
  assert.equal(turnEventsUrl("", turn, 0), null, "no engine");
});

/** Where the next hand reopen lands: asserts nothing opens 1 ms early and one opens 1 ms late. */
function reopenAfter(r: ReturnType<typeof rig>, wait: number): void {
  const before = r.sources.length;
  const s = r.sources.at(-1);
  s?.close();
  s?.onerror?.();
  r.advance(wait - 1);
  assert.equal(r.sources.length, before, `not before ${wait} ms`);
  r.advance(2);
  assert.equal(r.sources.length, before + 1, `at ${wait} ms`);
}

test("jitter stays within the upper half of the backoff", () => {
  reopenAfter(rig({ random: 1 }), 2_000);
  reopenAfter(rig({ random: 0.5 }), 1_500);
  reopenAfter(rig({ random: 0 }), 1_000);
});

test("hand reopens back off 2 s, 4 s, 8 s and the fourth abandonment gives up", () => {
  const r = rig({ random: 1 });
  for (const wait of [2_000, 4_000, 8_000]) reopenAfter(r, wait);
  r.sources.at(-1)?.close();
  r.sources.at(-1)?.onerror?.();
  assert.equal(r.log.at(-1), "giveup:reopens");
});

test("a successful open resets the backoff and the abandonment count", () => {
  const r = rig({ random: 1 });
  reopenAfter(r, 2_000);
  r.sources.at(-1)?.onopen?.();
  reopenAfter(r, 2_000);
  r.sources.at(-1)?.onopen?.();
  for (let i = 0; i < 3; i++) { r.sources.at(-1)?.close(); r.sources.at(-1)?.onerror?.(); r.advance(9_000); }
  assert.equal(r.log.includes("giveup:reopens"), false);
  assert.equal(r.sources.length, 6);
});

test("end leaves no live timer, even with the stale timer armed", () => {
  const r = rig();
  r.sources[0]?.onerror?.();
  assert.ok(r.timers.length >= 2);
  r.sources[0]?.end("done");
  assert.equal(r.timers.length, 0);
});

test("a late error on an old source after a reopen opens nothing", () => {
  const r = rig();
  const old = r.sources[0];
  old?.close();
  old?.onerror?.();
  r.advance(1_100);
  assert.equal(r.sources.length, 2);
  old?.onerror?.();
  assert.equal(r.timers.length, 1, "only the deadline remains");
  r.advance(60_000);
  assert.equal(r.sources.length, 2);
});

test("a late onopen after Stop or after end emits nothing", () => {
  const r = rig();
  r.stream.close();
  r.sources[0]?.onopen?.();
  assert.equal(r.log.at(-1), "closed");
  const r2 = rig();
  r2.sources[0]?.end("done");
  r2.sources[0]?.onopen?.();
  assert.equal(r2.log.includes("open"), false);
});

test("a gap in seq is delivered and an older seq after it is dropped", () => {
  const r = rig();
  for (const n of [1, 3, 2, 3, 5, 4, 6]) r.sources[0]?.send(status(n));
  assert.deepEqual(r.frames.map((f) => f.seq), [1, 3, 5, 6]);
});
