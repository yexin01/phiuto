// The dock's states (frontend part, section 9) as a pure reducer: one test per row of the table, plus
// the transcript and the history rule (S19 end to end), Close, Stop, the "may act" switch, Esc order
// and stale frames. AwaitingApproval is NOT here (F19 = no); the last test pins that.
// Mutation record:
//   seen red 2026-10-09 (scratch copy): Close during Guiding or Acting sets Closed instead of collapsing to the step bar
//   seen red 2026-10-09 (scratch copy): a frame that arrives after Stop is no longer ignored
//   seen red 2026-10-09 (scratch copy): an act intent starts although "Phiuto may act on this page" is off
//   seen red 2026-10-09 (scratch copy): the assistant's reply is stored without the turn's scoutTag
//   seen red 2026-10-09 (scratch copy): unsend restores the sent text even when the composer holds a new draft (a failure drops the visitor's text)
//   seen red 2026-10-09 (scratch copy): the closed-dock guard removed from escapeAction (Esc stops a turn working behind a closed dock)
//   seen red 2026-10-09 (scratch copy): append() without its slice (the transcript grows without bound)
//   seen red 2026-10-09 (scratch copy): unsend keeps the intent (a failed turn's intent starts a plan from Composing)
//   seen red 2026-10-09 (scratch copy): the refused end keeps the intent
//   seen red 2026-10-09 (scratch copy): the limit end keeps the intent
//   seen red 2026-10-09 (scratch copy): effectiveMode returns "act" whenever the switch is on, whatever the intent's mode
//   seen red 2026-10-09 (scratch copy): an intent frame with no steps is stored
import test from "node:test";
import assert from "node:assert/strict";
import { INITIAL_STATE, displayState, effectiveMode, escapeAction, launcherLabel, reduce } from "../../../frontend/src/app/scout/agent/machine.ts";
import type { DockEvent, DockState } from "../../../frontend/src/app/scout/agent/machine.ts";
import { buildHistory } from "../../../frontend/src/app/scout/agent/chatWire.ts";
import type { TurnFailure } from "../../../frontend/src/app/scout/agent/chatWire.ts";
import { ANNOUNCEMENTS, STATE_NAMES } from "../../../frontend/src/app/scout/agent/copy.ts";
import type { AnswerFrame, Frame, IntentFrame } from "../../../frontend/src/app/scout/agent/types.ts";

const run = (events: DockEvent[], from: DockState = INITIAL_STATE): DockState => events.reduce(reduce, from);
const frame = (f: Frame): DockEvent => ({ type: "frame", frame: f });
const answer: AnswerFrame = {
  kind: "answer", seq: 3, suggestions: [], sources: [], notices: [], lang: "en",
  blocks: [{ text: "x", claims: [{ text: "Fit is high.", status: "inferred", source_ids: [] }, { text: "Gone.", status: "unknown", source_ids: [] }] }],
};
const intent = (mode: "guide" | "act"): IntentFrame => ({
  kind: "intent", seq: 4, mode, steps: [{ action_id: "leads.filter.reset", args: {}, tier: "T1", confirm: null }],
});
const A = "a".repeat(32);
const send = (text = "hello", id = "u1", scoutTag: string | null = null): DockEvent => ({ type: "send", id, text, scoutTag });
const ready = (): DockState => run([{ type: "open" }]);
const working = (): DockState => run([send()], ready());
const answered = (mode: "guide" | "act" | null = null): DockState =>
  run([frame(answer), ...(mode ? [frame(intent(mode))] : []), { type: "end", status: "done" }], working());
const name = (s: DockState) => displayState(s);
const failure = (kind: TurnFailure["kind"], retryAfterS: number | null = null): TurnFailure => ({ kind, code: "c", text: "sentence", retryAfterS });

test("Closed to Open-Empty to Composing and back", () => {
  assert.equal(name(INITIAL_STATE), "closed");
  assert.equal(name(ready()), "empty");
  const typing = run([{ type: "draft", text: "hi" }], ready());
  assert.deepEqual([name(typing), typing.draft], ["composing", "hi"]);
  assert.equal(name(run([{ type: "draft", text: "" }], typing)), "empty");
});

test("Send adds the user message with its tag and is single-flight; a closed dock or an empty text cannot send", () => {
  const w = run([send("hello", "u1", A)], ready());
  assert.deepEqual([name(w), w.messages.length, w.messages[0]?.scoutTag, w.draft], ["working", 1, A, ""]);
  assert.equal(reduce(w, send("again", "u2")), w);
  assert.equal(reduce(INITIAL_STATE, send()), INITIAL_STATE);
  const open = ready();
  assert.equal(reduce(open, send("   ")), open, "an empty text cannot send");
});

test("Working fills the work log with real events only, keeps at most 40 rows, and records the handle and the count", () => {
  let s = run([{ type: "accepted", turn: "t".repeat(32), leftToday: 6 }, frame({ kind: "status", seq: 1, phase: "checking" }), frame({ kind: "step", seq: 2, tool: "market_size", label: "Checking official statistics", ok: true })], working());
  assert.deepEqual([s.working, s.leftToday, s.turn?.length], ["checking", 6, 32]);
  assert.deepEqual(s.steps, [{ tool: "market_size", label: "Checking official statistics", ok: true }]);
  for (let i = 0; i < 60; i++) s = reduce(s, frame({ kind: "step", seq: 10 + i, tool: "t", label: "l", ok: true }));
  assert.equal(s.steps.length, 40);
});

test("Working to Answer: the reply is the claim text, tagged with the turn's link; unknown claims are not in it", () => {
  const s = run([send("hello", "u1", A), frame(answer), { type: "end", status: "done" }], ready());
  assert.equal(name(s), "answer");
  assert.deepEqual(s.messages.map((m) => [m.role, m.text, m.scoutTag]), [["user", "hello", A], ["assistant", "Fit is high.", A]]);
});

test("S19 end to end: a turn sent with the chip on is left out of the next request once the chip is off or the link changes", () => {
  const s = run([send("about A", "u1", A), frame(answer), { type: "end", status: "done" }, send("front question", "u2", null)], ready());
  assert.equal(buildHistory(s.messages, null).length, 1, "chip off: only the untagged question");
  assert.equal(buildHistory(s.messages, "b".repeat(32)).length, 1, "another scout: the same");
  assert.equal(buildHistory(s.messages, A).length, 3, "the same link: all three");
});

test("Working to Refused, Limited, Stopped and Failed on the matching end", () => {
  const refusal: Frame = { kind: "refusal", seq: 2, code: "chat_off_topic", detail: "That is outside what I can help with here." };
  const refused = run([frame(refusal), { type: "end", status: "refused" }], working());
  assert.deepEqual([name(refused), refused.refusal?.text, refused.messages.at(-1)?.role], ["refused", "That is outside what I can help with here.", "assistant"]);
  const limited = run([frame({ kind: "limit", seq: 2, left_today: 0, retry_after_s: 60 }), { type: "end", status: "limit" }], working());
  assert.deepEqual([name(limited), limited.limit?.retryAfterS, limited.leftToday], ["limited", 60, 0]);
  assert.equal(name(run([{ type: "end", status: "stopped" }], working())), "stopped");
  const f = run([{ type: "end", status: "failed" }], working());
  assert.deepEqual([name(f), f.draft, f.messages.length], ["failed", "hello", 0]);
  assert.equal(name(run([{ type: "end", status: "done" }], working())), "failed", "done with no answer is a failure the dock can retry");
});

test("a failed POST puts the message back in the composer: not connected and unreachable are Failed, 429 Limited, a refusal Refused, aborted changes nothing", () => {
  const f = (kind: TurnFailure["kind"], retryAfterS: number | null = null) => run([{ type: "post_failed", failure: failure(kind, retryAfterS) }], working());
  for (const kind of ["not_connected", "unreachable", "scout_gone", "failed"] as const) assert.equal(name(f(kind)), "failed", kind);
  assert.deepEqual([f("not_connected").messages.length, f("not_connected").draft], [0, "hello"]);
  assert.equal(f("limited", 120).limit?.retryAfterS, 120);
  assert.equal(name(f("refused")), "refused");
  assert.equal(name(f("aborted")), "working");
  assert.equal(name(run([{ type: "give_up" }], working())), "failed");
});

test("Reconnecting is entered by stale from Working, a frame or reconnected brings it back, and Stop works from it", () => {
  const r = run([{ type: "stale" }], working());
  assert.equal(name(r), "reconnecting");
  assert.equal(name(run([{ type: "reconnected" }], r)), "working");
  assert.equal(name(run([frame({ kind: "status", seq: 1, phase: "writing" })], r)), "working");
  assert.equal(name(run([{ type: "stop" }], r)), "stopped");
  assert.equal(name(run([{ type: "give_up" }], r)), "failed");
});

test("Answer to Composing, to Guiding (Show me) and to Acting (an act intent, or Do it for me on a guide intent)", () => {
  assert.equal(name(run([{ type: "draft", text: "next" }], answered())), "composing");
  assert.equal(name(run([{ type: "show_me" }], answered("guide"))), "guiding");
  assert.equal(name(run([{ type: "autostart" }], answered("act"))), "acting");
  assert.equal(name(run([{ type: "autostart" }], answered("guide"))), "answer", "only an act intent starts by itself");
  assert.equal(name(run([{ type: "do_it" }], answered("guide"))), "acting");
  assert.equal(name(run([{ type: "show_me" }], answered())), "answer", "no intent, nothing to show");
});

test("Guiding to Answer or Stopped; Acting to Answer, Stopped, Failed and Guiding (hand over)", () => {
  const guiding = run([{ type: "show_me" }], answered("guide"));
  const acting = run([{ type: "do_it" }], answered("guide"));
  assert.equal(name(run([{ type: "plan_done" }], guiding)), "answer");
  assert.equal(name(run([{ type: "stop" }], guiding)), "stopped");
  assert.equal(name(run([{ type: "plan_done" }], acting)), "answer");
  assert.equal(name(run([{ type: "stop" }], acting)), "stopped");
  const failed = run([{ type: "plan_failed", ran: 2 }], acting);
  assert.deepEqual([name(failed), failed.planRan], ["failed", 2]);
  assert.equal(name(run([{ type: "handover" }], acting)), "guiding");
  assert.equal(run([{ type: "pause" }], acting).paused, true);
  assert.equal(run([{ type: "pause" }, { type: "resume" }], acting).paused, false);
});

test("Stopped and Failed lead back to Composing, Failed sends again, Limited waits for its countdown, clear starts over", () => {
  const stopped = run([{ type: "stop" }], working());
  assert.equal(name(run([{ type: "draft", text: "x" }], stopped)), "composing");
  const failed = run([{ type: "end", status: "failed" }], working());
  assert.equal(name(run([send("hello", "u3")], failed)), "working");
  const limited = run([{ type: "end", status: "limit" }], working());
  assert.equal(reduce(limited, send("x", "u4")), limited);
  assert.equal(name(run([{ type: "limit_over" }], limited)), "empty");
  assert.equal(name(run([{ type: "draft", text: "typed" }, { type: "limit_over" }], limited)), "composing");
  const cleared = run([{ type: "clear" }], answered());
  assert.deepEqual([name(cleared), cleared.messages.length, cleared.visibility], ["empty", 0, "open"]);
  assert.equal(reduce(working(), { type: "clear" }).phase, "working", "a turn in flight cannot be cleared");
});

test("Close while only Working does not stop the turn, and the launcher says when it has an answer", () => {
  const closed = run([{ type: "close" }], working());
  assert.deepEqual([closed.visibility, closed.phase], ["closed", "working"]);
  assert.equal(launcherLabel(closed), "Ask Phiuto");
  const done = run([frame(answer), { type: "end", status: "done" }], closed);
  assert.equal(launcherLabel(done), "Phiuto has an answer");
  const withSteps = run([frame(answer), frame(intent("act")), { type: "end", status: "done" }], closed);
  assert.equal(launcherLabel(withSteps), "Phiuto has an answer and steps");
  assert.equal(run([{ type: "autostart" }], withSteps).phase, "answer", "an intent that arrives while closed never starts");
  const reopened = run([{ type: "open" }], withSteps);
  assert.deepEqual([reopened.unseen, launcherLabel(reopened)], ["none", "Ask Phiuto"]);
  assert.equal(name(run([{ type: "autostart" }], reopened)), "acting");
});

test("Close while Guiding or Acting collapses to the step bar; Stop or a finished plan reopens it", () => {
  for (const event of [{ type: "show_me" }, { type: "do_it" }] as DockEvent[]) {
    const collapsed = run([event, { type: "close" }], answered("guide"));
    assert.equal(collapsed.visibility, "collapsed");
    assert.equal(name(collapsed), collapsed.phase);
    assert.equal(run([{ type: "stop" }], collapsed).visibility, "open");
    assert.equal(run([{ type: "plan_done" }], collapsed).visibility, "open");
  }
  assert.equal(run([{ type: "close" }], answered()).visibility, "closed", "an Answer closes");
});

test("a frame or end that arrives after Stop changes nothing", () => {
  const stopped = run([{ type: "stop" }], working());
  assert.equal(reduce(stopped, frame(answer)), stopped);
  assert.equal(reduce(stopped, { type: "end", status: "done" }), stopped);
  assert.equal(reduce(stopped, { type: "give_up" }), stopped);
});

test("the may-act switch: off demotes an act intent to guide, blocks Do it for me, and demotes a running plan", () => {
  const off = run([{ type: "set_act_allowed", on: false }], answered("act"));
  assert.equal(effectiveMode(off), "guide");
  assert.equal(name(run([{ type: "autostart" }], off)), "answer");
  assert.equal(name(run([{ type: "do_it" }], off)), "answer");
  assert.equal(effectiveMode(answered("act")), "act");
  assert.equal(effectiveMode(answered("guide")), "guide", "switch on: a guide intent stays a guide");
  assert.equal(effectiveMode(run([{ type: "set_act_allowed", on: false }], answered("guide"))), "guide");
  assert.equal(effectiveMode(answered()), null);
  const acting = run([{ type: "autostart" }], answered("act"));
  assert.equal(name(run([{ type: "set_act_allowed", on: false }], acting)), "guiding");
});

test("Esc, in order: a modal or the nav sheet or a handled event owns it, else stop what runs, else close", () => {
  const ctx = { modalOpen: false, navOpen: false, defaultPrevented: false };
  assert.equal(escapeAction(working(), { ...ctx, modalOpen: true }), "ignore");
  assert.equal(escapeAction(working(), { ...ctx, navOpen: true }), "ignore");
  assert.equal(escapeAction(working(), { ...ctx, defaultPrevented: true }), "ignore");
  assert.equal(escapeAction(working(), ctx), "stop");
  assert.equal(escapeAction(run([{ type: "stale" }], working()), ctx), "stop");
  assert.equal(escapeAction(run([{ type: "do_it" }], answered("guide")), ctx), "stop");
  assert.equal(escapeAction(answered(), ctx), "close");
  assert.equal(escapeAction(INITIAL_STATE, ctx), "ignore");
});

test("every state has a visible name and an announcement; there is no approval state in FE0", () => {
  assert.deepEqual(Object.keys(STATE_NAMES).sort(), Object.keys(ANNOUNCEMENTS).sort());
  assert.equal(Object.keys(STATE_NAMES).some((k) => /approv|await|confirm/i.test(k)), false);
  const s = ready();
  const unknown: { type: string } = { type: "approval_needed" }; // an event only a newer build sends
  assert.equal(reduce(s, unknown as DockEvent), s);
  assert.equal(reduce(s, { type: "stop" }), s);
});

test("Esc does nothing to a turn that works behind a closed dock", () => {
  const closed = run([{ type: "close" }], working());
  assert.equal(closed.phase, "working");
  assert.equal(escapeAction(closed, { modalOpen: false, navOpen: false, defaultPrevented: false }), "ignore");
});

test("a failure never drops the sent text: with a new draft in the composer the sent message stays in the transcript", () => {
  const typed = run([{ type: "draft", text: "next question" }], working());
  for (const event of [{ type: "give_up" }, { type: "end", status: "failed" }, { type: "post_failed", failure: failure("unreachable") }] as DockEvent[]) {
    const s = run([event], typed);
    assert.equal(s.draft, "next question", `${event.type}: the new draft is kept`);
    assert.deepEqual(s.messages.map((m) => m.text), ["hello"], `${event.type}: the sent message is still on screen`);
  }
});

test("an intent from a turn that never reached Answer can never start a plan, even after the visitor types", () => {
  const refusal: Frame = { kind: "refusal", seq: 5, code: "chat_off_topic", detail: "no" };
  const ends: [string, DockEvent[]][] = [
    ["refused", [frame(refusal), { type: "end", status: "refused" }]],
    ["failed", [{ type: "end", status: "failed" }]],
    ["done without an answer", [{ type: "end", status: "done" }]],
    ["limit", [{ type: "end", status: "limit" }, { type: "limit_over" }]],
    ["give up", [{ type: "give_up" }]],
    ["post failed", [{ type: "post_failed", failure: failure("refused") }]],
  ];
  for (const [label, tail] of ends) {
    const typed = run([frame(intent("act")), ...tail, { type: "draft", text: "x" }], working());
    assert.deepEqual([name(typed), typed.intent], ["composing", null], label);
    assert.equal(name(reduce(typed, { type: "do_it" })), "composing", `${label}: Do it for me must not reach Acting`);
    assert.equal(name(reduce(typed, { type: "show_me" })), "composing", `${label}: Show me must not reach Guiding`);
  }
});

test("an intent frame without steps is not stored, so a later intent with steps still counts", () => {
  const empty: IntentFrame = { kind: "intent", seq: 4, mode: "act", steps: [] };
  const s = run([frame(empty), frame(answer), { type: "end", status: "done" }], working());
  assert.deepEqual([s.intent, effectiveMode(s), name(run([{ type: "autostart" }], s))], [null, null, "answer"]);
  assert.equal(run([frame(empty), frame(intent("guide"))], working()).intent?.mode, "guide");
});

test("the transcript keeps its last 200 messages, and the history rule still sees the newest", () => {
  let s = ready();
  for (let i = 0; i < 150; i++) s = run([send(`q${i}`, `u${i}`), frame(answer), { type: "end", status: "done" }], s);
  assert.equal(s.messages.length, 200, "150 turns are 300 messages, cut to 200");
  assert.equal(s.messages[0]?.text, "q50", "the oldest 100 are gone: the first kept message is the question of turn 50");
  assert.equal(s.messages.at(-2)?.text, "q149");
  assert.equal(buildHistory(s.messages, null).length, 8);
});
