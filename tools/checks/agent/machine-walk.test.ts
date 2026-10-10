// A seeded random walk over every event of the reducer. The structural rules below hold for ANY sequence, so a new
// event or a new transition that breaks one is caught without anyone writing the sequence by hand.
// Mutation record:
//   seen red 2026-10-09 (scratch copy): unsend removes the sent message from the transcript even when the composer holds a new draft (walk 35: "the sent text was dropped")
//   seen red 2026-10-09 (scratch copy): unsend restores the sent text even when the composer holds a new draft (walk 35: "the new draft was overwritten")
//   seen red 2026-10-09 (scratch copy): unsend writes the sent text into a busy composer (`draft: mine !== undefined ? ...`; walk 35: "the new draft was overwritten")
import test from "node:test";
import assert from "node:assert/strict";
import { INITIAL_STATE, displayState, reduce } from "../../../frontend/src/app/scout/agent/machine.ts";
import type { DockEvent, DockState } from "../../../frontend/src/app/scout/agent/machine.ts";
import { STATE_NAMES } from "../../../frontend/src/app/scout/agent/copy.ts";
import type { TurnFailure } from "../../../frontend/src/app/scout/agent/chatWire.ts";
import type { AnswerFrame, Frame } from "../../../frontend/src/app/scout/agent/types.ts";

function prng(seed: number): () => number {
  let s = seed >>> 0;
  return () => {
    s = (s + 0x6d2b79f5) >>> 0;
    let t = s;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const answer: AnswerFrame = {
  kind: "answer", seq: 3, suggestions: [], sources: [], notices: [], lang: "en",
  blocks: [{ text: "x", claims: [{ text: "Fit is high.", status: "inferred", source_ids: [] }] }],
};
const failure = (kind: TurnFailure["kind"]): TurnFailure => ({ kind, code: "c", text: "sentence", retryAfterS: null });
const PLAN = ["guiding", "acting"];
const LIVE = ["working", "reconnecting"];

/** The rules that must hold after every event; the message names the walk and its last 12 events. */
function check(before: DockState, event: DockEvent, s: DockState, where: string): void {
  assert.ok(displayState(s) in STATE_NAMES, `${where}: unnamed state`);
  assert.ok(s.visibility !== "collapsed" || PLAN.includes(s.phase), `${where}: collapsed outside a plan`);
  assert.equal(LIVE.includes(s.phase), s.pending !== null, `${where}: a pending message exactly while a turn is live`);
  assert.ok(!PLAN.includes(s.phase) || s.intent !== null, `${where}: a plan phase without an intent`);
  assert.ok(!s.paused || PLAN.includes(s.phase), `${where}: paused outside a plan`);
  assert.ok(s.steps.length <= 40, `${where}: work log unbounded`);
  assert.ok(s.messages.length <= 200, `${where}: transcript unbounded`);
  assert.ok(s.messages.every((m) => m.text.trim() !== ""), `${where}: blank message`);
  // a failure that ends a turn must leave the visitor's text somewhere they can see it: in the composer or in the transcript
  if (before.pending !== null && !LIVE.includes(s.phase) && ["failed", "refused", "limited"].includes(s.phase)) {
    const sent = before.messages.find((m) => m.id === before.pending?.id);
    if (sent !== undefined) assert.ok(s.draft === sent.text || s.messages.some((m) => m.text === sent.text), `${where}: the sent text "${sent.text}" was dropped`);
  }
  // only the visitor (draft), a send or clear may change a draft they typed: a failure never overwrites it
  if (before.draft !== "" && !["draft", "send", "clear"].includes(event.type)) assert.equal(s.draft, before.draft, `${where}: the new draft was overwritten`);
}

test("random walk: structural rules hold after every event, and no sent text is dropped by a failure", () => {
  const rnd = prng(20261006);
  const pick = <T,>(list: readonly T[]): T => list[Math.floor(rnd() * list.length)] as T;
  let nextId = 0;
  for (let walk = 0; walk < 400; walk++) {
    let s: DockState = INITIAL_STATE;
    const trace: string[] = [];
    for (let step = 0; step < 60; step++) {
      const events: DockEvent[] = [
        { type: "open" }, { type: "close" }, { type: "draft", text: pick(["", "typed"]) }, { type: "clear" },
        { type: "send", id: `m${nextId++}`, text: pick(["hi", "   ", "q"]), scoutTag: pick([null, "a".repeat(32)]) },
        { type: "accepted", turn: "t".repeat(32), leftToday: pick([null, 3]) },
        { type: "frame", frame: { kind: "status", seq: 1, phase: "working" } },
        { type: "frame", frame: { kind: "step", seq: 2, tool: "t", label: "l", ok: true } },
        { type: "frame", frame: answer },
        { type: "frame", frame: { kind: "intent", seq: 4, mode: pick(["guide", "act"] as const), steps: [{ action_id: "a.b", args: {}, tier: "T1", confirm: null }] } as Frame },
        { type: "frame", frame: { kind: "refusal", seq: 5, code: "chat_off_topic", detail: "no" } },
        { type: "frame", frame: { kind: "limit", seq: 6, left_today: 0, retry_after_s: 60 } },
        { type: "end", status: pick(["done", "stopped", "refused", "limit", "failed"] as const) },
        { type: "stale" }, { type: "reconnected" }, { type: "give_up" },
        { type: "post_failed", failure: failure(pick(["not_connected", "scout_gone", "limited", "refused", "unreachable", "aborted", "failed"] as const)) },
        { type: "stop" }, { type: "show_me" }, { type: "do_it" }, { type: "autostart" }, { type: "handover" },
        { type: "pause" }, { type: "resume" }, { type: "plan_done" }, { type: "plan_failed", ran: 1 },
        { type: "limit_over" }, { type: "set_act_allowed", on: pick([true, false]) },
      ];
      const event = pick(events);
      trace.push(event.type);
      const before = s;
      s = reduce(s, event);
      check(before, event, s, `walk ${walk}: ${trace.slice(-12).join(",")}`);
    }
  }
});
