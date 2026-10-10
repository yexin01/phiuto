// Extends FE0a's machine-walk.test.ts (which holds the structural rules after every event) with what a long
// conversation needs: the reducer never mutates its arguments (TS-05: state and event are deep-frozen), the transcript
// stays at TRANSCRIPT_MAX with unique ids and the newest message last, its text stays inside a bound that follows from
// the parsers' caps, and the draft is kept exactly as typed (the composer's maxLength is the cap: a reducer that cut it
// would leave the textarea and the state disagreeing).
// A walk mixes whole turns (send, frames, end) with every other event as noise, so it reaches the transcript cap; the
// frames come from parseFrame over seeded payloads, so the walk sees what the real parser lets through.
// Mutation record:
//   seen red 2026-10-09 (scratch copy): the step reducer pushes onto the frozen work log (TypeError: object is not extensible)
//   seen red 2026-10-09 (scratch copy): the transcript keeps TRANSCRIPT_MAX + 1 messages
//   seen red 2026-10-09 (scratch copy): every assistant reply has the id "assistant" (duplicate ids)
//   seen red 2026-10-09 (scratch copy): onDraft cuts the draft to 2,000 characters
import test from "node:test";
import assert from "node:assert/strict";
import { INITIAL_STATE, reduce } from "../../../../frontend/src/app/scout/agent/machine.ts";
import type { DockEvent, DockState } from "../../../../frontend/src/app/scout/agent/machine.ts";
import { parseFrame } from "../../../../frontend/src/app/scout/agent/chatWire.ts";
import type { TurnFailure } from "../../../../frontend/src/app/scout/agent/chatWire.ts";
import { FRAME_MAX_CHARS, MESSAGE_MAX, TRANSCRIPT_MAX } from "../../../../frontend/src/app/scout/agent/flags.ts";
import { failure, intIn, pick, rng, runKnobs, soup } from "./prng.ts";

const { seed, scale } = runKnobs();
/** Walks and steps per walk at scale 1 [S]: 40 x 400 steps reach the transcript cap in most walks. */
const WALKS = 40 * scale;
const STEPS = 400;
/** What one message can hold: a sent text is at most MESSAGE_MAX (assembleBody refuses more), an answer at most one frame. */
const MESSAGE_TEXT_MAX = Math.max(MESSAGE_MAX, FRAME_MAX_CHARS);

function deepFreeze<T>(value: T): T {
  if (value !== null && typeof value === "object" && !Object.isFrozen(value)) {
    Object.freeze(value);
    for (const v of Object.values(value)) deepFreeze(v);
  }
  return value;
}

/** One frame event from the real parser; a payload it drops becomes a `stale` event. */
function frameEvent(r: () => number, kind: string): DockEvent {
  const seq = intIn(r, 1, 50);
  const raw: Record<string, unknown> = {
    status: { kind, seq, phase: "working" },
    step: { kind, seq, tool: "t", label: soup(r, 40), ok: true },
    answer: { kind, seq, blocks: [{ text: soup(r, 80), claims: [{ text: "x" + soup(r, 60), status: "inferred", source_ids: [] }] }], sources: [], suggestions: [], notices: [], lang: "en" },
    intent: { kind, seq, mode: pick(r, ["guide", "act"]), steps: [{ action_id: "a.b", tier: "T1", args: {} }] },
    refusal: { kind, seq, code: "chat_off_topic", detail: soup(r, 50) },
    limit: { kind, seq, left_today: intIn(r, 0, 5), retry_after_s: pick(r, [null, 60]) },
  };
  const frame = parseFrame(JSON.stringify(raw[kind]));
  return frame === null ? { type: "stale" } : { type: "frame", frame };
}

const failureOf = (kind: TurnFailure["kind"]): TurnFailure => ({ kind, code: "c", text: "sentence", retryAfterS: null });

/** A whole turn as the dock sends it, ending as most turns do. */
function turn(r: () => number, id: string): DockEvent[] {
  return [
    { type: "open" },
    { type: "send", id, text: pick(r, ["hi", "x".repeat(MESSAGE_MAX), soup(r, 30) + "q"]), scoutTag: pick(r, [null, "a".repeat(32)]) },
    { type: "accepted", turn: "t".repeat(32), leftToday: pick(r, [null, 3]) },
    frameEvent(r, "status"), frameEvent(r, "step"), frameEvent(r, pick(r, ["answer", "answer", "answer", "intent", "refusal", "limit"])),
    { type: "end", status: pick(r, ["done", "done", "done", "done", "stopped", "refused", "limit", "failed"] as const) },
    // the limited phase ends with its countdown in the dock; here at once, so the next turn can be sent
    { type: "limit_over" },
  ];
}

/** Every other event, as noise between turns. */
function noise(r: () => number, id: string): DockEvent {
  return pick<DockEvent>(r, [
    { type: "open" }, { type: "close" }, { type: "draft", text: pick(r, ["", "typed", soup(r, 20)]) },
    { type: "send", id, text: "again", scoutTag: null }, { type: "accepted", turn: "u".repeat(32), leftToday: null },
    frameEvent(r, pick(r, ["status", "step", "answer", "intent", "refusal", "limit"])),
    { type: "end", status: pick(r, ["done", "stopped", "refused", "limit", "failed"] as const) },
    { type: "stale" }, { type: "reconnected" }, { type: "give_up" },
    { type: "post_failed", failure: failureOf(pick(r, ["not_connected", "scout_gone", "limited", "refused", "unreachable", "aborted", "failed"] as const)) },
    { type: "stop" }, { type: "show_me" }, { type: "do_it" }, { type: "autostart" }, { type: "handover" }, { type: "pause" }, { type: "resume" },
    { type: "plan_done" }, { type: "plan_failed", ran: 1 }, { type: "limit_over" }, { type: "set_act_allowed", on: r() < 0.5 },
    // clear empties the transcript: rare, or no walk would reach the cap this file tests
    r() < 0.05 ? { type: "clear" } : { type: "stale" },
  ]);
}

test("long walks: the reducer never mutates its frozen arguments; the transcript stays bounded, newest last, ids unique", () => {
  const r = rng(seed);
  let n = 0;
  const nextId = (): string => `m${n++}`;
  let reachedCap = 0;
  for (let walk = 0; walk < WALKS; walk++) {
    let s: DockState = deepFreeze({ ...INITIAL_STATE });
    let atCap = false;
    const trace: string[] = [];
    for (let step = 0; step < STEPS; step++) {
      const events: DockEvent[] = r() < 0.7 ? turn(r, nextId()) : [noise(r, nextId())];
      for (const raw of events) {
        const event = deepFreeze(raw);
        trace.push(event.type);
        const where = (): string => failure(seed, walk, trace.slice(-10).join(","));
        let next: DockState;
        try {
          next = reduce(s, event);
        } catch (error) {
          assert.fail(`reduce threw ${String(error)}: ${where()}`);
        }
        assert.ok(next.messages.length <= TRANSCRIPT_MAX, `${next.messages.length} messages: ${where()}`);
        const ids = next.messages.map((m) => m.id);
        assert.equal(new Set(ids).size, ids.length, `duplicate message ids: ${where()}`);
        const chars = next.messages.reduce((sum, m) => sum + m.text.length, 0);
        assert.ok(chars <= TRANSCRIPT_MAX * MESSAGE_TEXT_MAX, `${chars} characters in the transcript: ${where()}`);
        if (event.type === "send" && next !== s) assert.equal(next.messages.at(-1)?.id, event.id, `the sent message is not last: ${where()}`);
        s = deepFreeze(next);
        atCap ||= s.messages.length === TRANSCRIPT_MAX;
      }
    }
    if (atCap) reachedCap += 1;
  }
  assert.ok(reachedCap > WALKS / 2, `only ${reachedCap} of ${WALKS} walks reached the transcript cap: the walk is too short to test it`);
});

test("the draft is kept exactly as typed, a 10 MB draft included, and typing never adds to the transcript", () => {
  const r = rng(seed ^ 1);
  for (let i = 0; i < 2_000 * scale; i++) {
    const text = pick(r, ["", soup(r, 50), "y".repeat(MESSAGE_MAX + intIn(r, 1, 50))]);
    const s = reduce(reduce(INITIAL_STATE, { type: "open" }), { type: "draft", text });
    assert.equal(s.draft, text, failure(seed, i, text));
    assert.equal(s.messages.length, 0, "typing never adds to the transcript");
  }
  const huge = "z".repeat(10_000_000);
  assert.equal(reduce(INITIAL_STATE, { type: "draft", text: huge }).draft.length, 10_000_000);
});
