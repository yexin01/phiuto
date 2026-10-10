// ST-07 for the turn stream: seeded interleavings of open, message (next, replayed, duplicate, garbage, oversized),
// end, error (reconnecting or closed), clock advances and Stop, on a fake clock and fake sources. The rules hold for
// ANY order, so an order nobody wrote down is still covered. During a turn only the CURRENT source dispatches (the
// browser never fires a closed EventSource); after the turn ends, every source, closed or not, is made to fire again,
// which is the hostile case: nothing may reach the dock then.
// There is no byte-level parser on the client (the browser's EventSource splits the stream into `data` strings), so
// ST-07's "split at every byte" is the prefix property of chatwire.fuzz.test.ts.
// Mutation record:
//   seen red 2026-10-09 (scratch copy): onEnd without its stopped guard (a second end reaches the dock)
//   seen red 2026-10-09 (scratch copy): stop() no longer clears the deadline timer (a timer outlives the turn)
//   seen red 2026-10-09 (scratch copy): the give-up threshold raised to MAX_REOPENS * 100 (an error storm reopens without bound)
//   seen red 2026-10-09 (scratch copy): a frame at the last seq is delivered (`frame.seq < st.lastSeq`)
//   seen red 2026-10-09 (scratch copy): abandon() no longer closes the source it gives up (two live sources)
//   seen red 2026-10-09 (scratch copy): the turn deadline is ten times TURN_DEADLINE_MS
//   seen red 2026-10-09 (scratch copy): abandon() gives up with "deadline" instead of "reopens" (the storm's reason; X3-FIX)
import test from "node:test";
import assert from "node:assert/strict";
import { runTurnStream } from "../../../../frontend/src/app/scout/agent/turnStream.ts";
import type { LiveSource, StreamEnv } from "../../../../frontend/src/app/scout/agent/turnStream.ts";
import { FRAME_MAX_CHARS, MAX_REOPENS, TURN_DEADLINE_MS } from "../../../../frontend/src/app/scout/agent/flags.ts";
import { failure, intIn, pick, rng, runKnobs } from "./prng.ts";

const { seed, scale } = runKnobs();
/** Interleavings per run at scale 1 [S]: about 1.5 s on the plan author's machine. */
const SEQUENCES = 5_000 * scale;
/** Events per interleaving [S]. */
const STEPS = 60;
/** The three timers the policy may hold at once: reopen, stale, deadline. */
const TIMERS_MAX = 3;

class Source implements LiveSource {
  readyState = 0;
  onopen: (() => void) | null = null;
  onmessage: ((e: { data: string }) => void) | null = null;
  onerror: (() => void) | null = null;
  ends: ((e: { data: string }) => void)[] = [];
  closed = false;
  addEventListener(_type: "end", listener: (e: { data: string }) => void): void {
    this.ends.push(listener);
  }
  close(): void {
    this.closed = true;
    this.readyState = 2;
  }
}

type Rig = {
  sources: Source[]; timers: Map<number, { at: number; fn: () => void }>; now: number; log: string[];
  seqs: number[]; terminal: number; closedByUs: boolean; opensSinceOpen: number; maxOpensSinceOpen: number;
};

function rig(r: () => number, throwRate: number): { rg: Rig; env: StreamEnv } {
  const rg: Rig = { sources: [], timers: new Map(), now: 0, log: [], seqs: [], terminal: 0, closedByUs: false, opensSinceOpen: 0, maxOpensSinceOpen: 0 };
  let next = 1;
  const env: StreamEnv = {
    url: (after) => `/e?after=${after}`,
    open: () => {
      if (r() < throwRate) throw new Error("no stream");
      const s = new Source();
      rg.sources.push(s);
      rg.opensSinceOpen += 1;
      rg.maxOpensSinceOpen = Math.max(rg.maxOpensSinceOpen, rg.opensSinceOpen);
      return s;
    },
    setTimer: (fn, ms) => {
      const id = next++;
      rg.timers.set(id, { at: rg.now + ms, fn });
      return id;
    },
    clearTimer: (h) => {
      if (typeof h === "number") rg.timers.delete(h);
    },
    random: r,
  };
  return { rg, env };
}

function advance(rg: Rig, ms: number): void {
  const to = rg.now + ms;
  for (;;) {
    let due: [number, { at: number; fn: () => void }] | undefined;
    for (const entry of rg.timers) if (entry[1].at <= to && (due === undefined || entry[1].at < due[1].at)) due = entry;
    if (due === undefined) break;
    rg.timers.delete(due[0]);
    rg.now = due[1].at;
    due[1].fn();
  }
  rg.now = to;
}

const live = (rg: Rig): Source[] => rg.sources.filter((s) => !s.closed);

/** One message payload: the next frame, a replay, a duplicate, garbage, an oversized frame or an unknown kind. */
function payload(r: () => number, last: number): string {
  const seq = pick(r, [last + 1, last + 1, last + 2, last, Math.max(0, last - 1), 0]);
  return pick(r, [
    JSON.stringify({ kind: "status", seq, phase: "working" }),
    JSON.stringify({ kind: "step", seq, tool: "t", label: "l", ok: true }),
    JSON.stringify({ kind: "nope", seq }),
    "{not json",
    JSON.stringify({ kind: "status", seq, phase: "working", pad: "x".repeat(FRAME_MAX_CHARS) }),
  ]);
}

/** Fires one event at the current (newest, unclosed) source, advances the clock, or presses Stop. */
function act(r: () => number, rg: Rig, stream: { close(): void }): string {
  const current = live(rg).at(-1);
  const roll = r();
  if (roll < 0.04) {
    rg.closedByUs = true;
    stream.close();
    return "stop";
  }
  if (roll < 0.3) {
    const ms = pick(r, [10, 1_000, 2_500, 5_000, 31_000, 61_000]);
    advance(rg, ms);
    return `advance ${ms}`;
  }
  if (current === undefined) return "no source";
  if (roll < 0.45) {
    current.readyState = 1;
    rg.opensSinceOpen = 0;
    current.onopen?.();
    return "open";
  }
  if (roll < 0.75) {
    const data = payload(r, rg.seqs.at(-1) ?? 0);
    current.onmessage?.({ data });
    return `message ${data.slice(0, 40)}`;
  }
  if (roll < 0.8) {
    const data = pick(r, ['{"status":"done"}', '{"status":"weird"}', "junk"]);
    for (const l of current.ends) l({ data });
    return `end ${data}`;
  }
  current.readyState = r() < 0.3 ? 2 : 0;
  current.onerror?.();
  return `error ${current.readyState}`;
}

/** After the turn is over: every source, closed or not, fires everything it can, and the clock runs far ahead. */
function afterTheEnd(rg: Rig): void {
  for (const s of rg.sources) {
    s.onopen?.();
    s.onmessage?.({ data: JSON.stringify({ kind: "status", seq: 9_999, phase: "working" }) });
    for (const l of s.ends) l({ data: '{"status":"done"}' });
    s.onerror?.();
  }
  advance(rg, 10 * TURN_DEADLINE_MS);
}

test("event-order fuzz: one terminal callback, increasing seq, nothing after the end, timers bounded and cleared", () => {
  const r = rng(seed);
  for (let i = 0; i < SEQUENCES; i++) {
    const { rg, env } = rig(r, i % 50 === 0 ? 0.5 : 0);
    const trace: string[] = [];
    const where = (): string => failure(seed, i, trace.slice(-12).join(" | "));
    const over = (): boolean => rg.terminal > 0 || rg.closedByUs;
    const stream = runTurnStream(env, {
      onFrame: (f) => {
        assert.ok(!over(), `a frame after the end: ${where()}`);
        rg.seqs.push(f.seq);
      },
      onEnd: (status) => {
        assert.ok(!over(), `an end after the end: ${where()}`);
        rg.terminal += 1;
        rg.log.push(`end:${status}`);
      },
      onGiveUp: (reason) => {
        assert.ok(!over(), `a give-up after the end: ${where()}`);
        rg.terminal += 1;
        rg.log.push(`giveup:${reason}`);
      },
    });
    for (let step = 0; step < STEPS && !over(); step++) {
      trace.push(act(r, rg, stream));
      assert.ok(rg.timers.size <= TIMERS_MAX, `${rg.timers.size} timers pending: ${where()}`);
      assert.ok(live(rg).length <= 1, `${live(rg).length} live sources: ${where()}`);
      assert.ok(rg.maxOpensSinceOpen <= MAX_REOPENS + 1, `${rg.maxOpensSinceOpen} sources opened with no open between: ${where()}`);
      assert.ok(over() || rg.now < TURN_DEADLINE_MS, `the turn outlived its deadline: ${where()}`);
    }
    if (!over()) advance(rg, TURN_DEADLINE_MS);
    assert.ok(over(), `the turn never ended: ${where()}`);
    assert.ok(rg.terminal <= 1, `${rg.terminal} terminal callbacks: ${where()}`);
    assert.equal(rg.timers.size, 0, `timers left after the end: ${where()}`);
    assert.equal(live(rg).length, 0, `a source left open after the end: ${where()}`);
    for (let k = 1; k < rg.seqs.length; k++) assert.ok((rg.seqs[k] ?? 0) > (rg.seqs[k - 1] ?? 0), `seq not increasing ${rg.seqs.join(",")}: ${where()}`);
    afterTheEnd(rg);
    assert.ok(rg.terminal <= 1, `a terminal callback after the end: ${where()}`);
  }
});

test("an error storm of 10,000 consecutive errors opens at most MAX_REOPENS + 1 sources and gives up once", () => {
  const r = rng(seed ^ 0x5a5a);
  const { rg, env } = rig(r, 0);
  let gaveUp = 0;
  const reasons: string[] = [];
  runTurnStream(env, {
    onFrame: () => assert.fail("no frame was sent"), onEnd: () => assert.fail("no end was sent"),
    onGiveUp: (reason) => {
      gaveUp += 1;
      reasons.push(`${reason} ${rg.now < TURN_DEADLINE_MS ? "before" : "after"} the deadline`);
    },
  });
  for (let i = 0; i < 10_000 * scale; i++) {
    const current = live(rg).at(-1);
    if (current !== undefined) {
      current.readyState = intIn(r, 0, 1) === 0 ? 0 : 2;
      current.onerror?.();
    } else {
      advance(rg, 31_000);
    }
  }
  assert.ok(rg.sources.length <= MAX_REOPENS + 1, `${rg.sources.length} sources opened`);
  assert.equal(gaveUp, 1);
  // the storm ends by its own rule, long before the turn's deadline (X3 lane review M7)
  assert.deepEqual(reasons, ["reopens before the deadline"]);
  assert.equal(rg.timers.size, 0);
  assert.equal(live(rg).length, 0);
});
