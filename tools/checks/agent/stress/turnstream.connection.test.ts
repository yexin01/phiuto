// The connection states the turn stream reports (onConnection), which the event-order fuzz never asserted (X3 lane
// review M7, mutant R2): a routine reconnect arms a stale timer that says "retrying" only if the stream has not come
// back within STALE_AFTER_MS, so a stream that DID come back must never say "retrying" later. On a fake clock and fake
// sources, as turnstream.fuzz.test.ts; a deterministic case, its positive control, and a seeded property.
// Mutation record:
//   seen red 2026-10-09 (scratch copy): onOpen no longer clears the stale timer ("retrying" after a good reconnect)
import test from "node:test";
import assert from "node:assert/strict";
import { runTurnStream } from "../../../../frontend/src/app/scout/agent/turnStream.ts";
import type { LiveSource, StreamEnv, StreamState } from "../../../../frontend/src/app/scout/agent/turnStream.ts";
import { STALE_AFTER_MS } from "../../../../frontend/src/app/scout/agent/flags.ts";
import { failure, pick, rng, runKnobs } from "./prng.ts";

const { seed, scale } = runKnobs();
/** Interleavings at scale 1 [S]. */
const SEQUENCES = 2_000 * scale;
/** Events per interleaving [S]. */
const STEPS = 40;

class Source implements LiveSource {
  readyState = 0;
  onopen: (() => void) | null = null;
  onmessage: ((e: { data: string }) => void) | null = null;
  onerror: (() => void) | null = null;
  addEventListener(): void {}
  close(): void {
    this.readyState = 2;
  }
}

type Clock = { now: number; timers: Map<number, { at: number; fn: () => void }>; sources: Source[] };

function fakeEnv(clock: Clock): StreamEnv {
  let next = 1;
  return {
    url: (after) => `/e?after=${after}`,
    open: () => {
      const s = new Source();
      clock.sources.push(s);
      return s;
    },
    setTimer: (fn, ms) => {
      clock.timers.set(next, { at: clock.now + ms, fn });
      return next++;
    },
    clearTimer: (h) => {
      if (typeof h === "number") clock.timers.delete(h);
    },
    random: () => 0.5,
  };
}

function advance(clock: Clock, ms: number): void {
  const to = clock.now + ms;
  for (;;) {
    const due = [...clock.timers].filter(([, t]) => t.at <= to).sort((a, b) => a[1].at - b[1].at)[0];
    if (due === undefined) break;
    clock.timers.delete(due[0]);
    clock.now = due[1].at;
    due[1].fn();
  }
  clock.now = to;
}

/** A turn whose connection states are recorded; `current()` is the newest source. */
function start(): { clock: Clock; states: StreamState[]; current: () => Source; close: () => void } {
  const clock: Clock = { now: 0, timers: new Map(), sources: [] };
  const states: StreamState[] = [];
  const stream = runTurnStream(fakeEnv(clock), { onFrame: () => undefined, onEnd: () => undefined, onGiveUp: () => undefined, onConnection: (s) => states.push(s) });
  const current = (): Source => {
    const s = clock.sources.at(-1);
    if (s === undefined) assert.fail("no source was opened");
    return s;
  };
  return { clock, states, current, close: () => stream.close() };
}

/** One routine error: the browser keeps the source and reconnects by itself (readyState CONNECTING). */
function blip(s: Source): void {
  s.readyState = 0;
  s.onerror?.();
}

function open(s: Source): void {
  s.readyState = 1;
  s.onopen?.();
}

test("a reconnect that comes back in time never says 'retrying' later; one that does not, does (positive control)", () => {
  const good = start();
  open(good.current());
  blip(good.current());
  advance(good.clock, STALE_AFTER_MS / 2);
  open(good.current());
  advance(good.clock, STALE_AFTER_MS * 4);
  assert.deepEqual(good.states, ["connecting", "open", "open"], "the stale timer outlived the reconnect");
  good.close();

  const lost = start();
  open(lost.current());
  blip(lost.current());
  advance(lost.clock, STALE_AFTER_MS + 1);
  assert.deepEqual(lost.states, ["connecting", "open", "retrying"], "a reconnect that never came back must say so");
  lost.close();
});

test("seeded interleavings: 'retrying' is said only while an error is still unanswered by an open", () => {
  const r = rng(seed ^ 0x0c0c);
  let retrying = 0;
  for (let i = 0; i < SEQUENCES; i++) {
    const t = start();
    const trace: string[] = [];
    let erred = false;
    const where = (): string => failure(seed, i, trace.join(" | "));
    for (let step = 0; step < STEPS && t.states.at(-1) !== "closed"; step++) {
      const before = t.states.length;
      // a browser never fires on a source that was closed (abandoned, waiting for the hand reopen): only time passes then
      const drawn = pick(r, ["blip", "blip", "open", "wait", "long wait"]);
      const what = t.current().readyState === 2 ? "wait" : drawn;
      trace.push(what);
      if (what === "blip") blip(t.current());
      else if (what === "open") open(t.current());
      else advance(t.clock, what === "wait" ? STALE_AFTER_MS / 4 : STALE_AFTER_MS * 2);
      erred = what === "blip" ? true : what === "open" ? false : erred;
      for (const s of t.states.slice(before)) {
        if (s === "retrying") retrying += 1;
        assert.ok(s !== "retrying" || erred, `"retrying" with no unanswered error: ${where()}`);
      }
    }
    t.close();
  }
  // generator strength: the stale path must actually be taken, or the property is vacuous
  assert.ok(retrying > SEQUENCES / 4, `"retrying" was said only ${retrying} times in ${SEQUENCES} sequences`);
});
