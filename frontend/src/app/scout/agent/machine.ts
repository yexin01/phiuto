/**
 * The dock's states as a pure reducer (frontend part, section 9), with the in-memory transcript the
 * history rule needs (section 12). The spec's table is split in two so each half stays simple:
 * `visibility` (closed, open, collapsed to the step bar) and `phase` (what the conversation is
 * doing). Closed is a visibility, because Close while a turn is only Working does not stop it, and
 * an `intent` that arrives while the dock is closed waits. `displayState` gives back the table's
 * one name for the pair. Reconnecting is a phase entered from Working by `stale`.
 *
 * NOT here, on purpose (F19 = no, the default): AwaitingApproval, the Confirm events and the Esc
 * "deny" branch. If the founder answers yes, FE4 adds a phase "awaiting", the events
 * `approval_needed`, `approve`, `deny` and `self_do`, and one branch in `escapeAction`; nothing
 * below has to change except one entry in `HANDLERS`, which TypeScript demands for every event.
 * `machine.test.ts` pins that no such phase exists in FE0.
 *
 * The reducer never reads the clock, the DOM or the network: the dock and the runtime send events.
 * An event that does not apply in the current phase returns the same object (React bails out).
 * Nothing here is stored anywhere: the transcript is state in the open page (its last
 * `TRANSCRIPT_MAX` messages) and is gone on reload. One handler per event keeps every function small.
 */
import type { AnswerAst, EndStatus, Frame, IntentFrame } from "./types.ts";
import type { TurnFailure } from "./chatWire.ts";
import { flattenAnswer } from "./chatWire.ts";
import { FAILED_PLAN, LAUNCHER_ANSWER, LAUNCHER_ANSWER_STEPS, LAUNCHER_LABEL, NO_ANSWER, UNREACHABLE, sentenceFor } from "./copy.ts";
import type { StateName } from "./copy.ts";
import { TRANSCRIPT_MAX } from "./flags.ts";

export type Visibility = "closed" | "open" | "collapsed";
export type Phase =
  | "empty" | "composing" | "working" | "reconnecting" | "answer" | "guiding" | "acting"
  | "stopped" | "refused" | "limited" | "failed";
export type StepRow = { readonly tool: string; readonly label: string; readonly ok: boolean };
/** `scoutTag` is the share link sent with the turn that produced the message; it never goes on the wire. */
export type Message = {
  readonly id: string; readonly role: "user" | "assistant"; readonly text: string; readonly answer: AnswerAst | null; readonly scoutTag: string | null;
};

export type DockState = {
  readonly visibility: Visibility;
  readonly phase: Phase;
  /** The composer's text. */
  readonly draft: string;
  /** Something finished while the dock was closed: the launcher says so. */
  readonly unseen: "none" | "answer" | "answer_steps";
  /** "Phiuto may act on this page": while false an `act` intent runs as `guide`. */
  readonly actAllowed: boolean;
  readonly paused: boolean;
  readonly messages: Message[];
  readonly steps: StepRow[];
  readonly working: "checking" | "working" | "writing" | null;
  readonly answer: AnswerAst | null;
  readonly intent: IntentFrame | null;
  readonly refusal: { code: string; text: string } | null;
  readonly limit: { leftToday: number | null; retryAfterS: number | null } | null;
  readonly failure: TurnFailure | null;
  readonly leftToday: number | null;
  readonly planRan: number;
  readonly turn: string | null;
  /** The user message of the turn in flight. */
  readonly pending: { id: string; tag: string | null } | null;
};

export type DockEvent =
  | { type: "open" } | { type: "close" } | { type: "draft"; text: string } | { type: "clear" }
  | { type: "send"; id: string; text: string; scoutTag: string | null }
  | { type: "accepted"; turn: string; leftToday: number | null }
  | { type: "frame"; frame: Frame }
  | { type: "end"; status: EndStatus }
  | { type: "stale" } | { type: "reconnected" } | { type: "give_up" }
  | { type: "post_failed"; failure: TurnFailure }
  | { type: "stop" }
  | { type: "show_me" } | { type: "do_it" } | { type: "autostart" } | { type: "handover" }
  | { type: "pause" } | { type: "resume" }
  | { type: "plan_done" } | { type: "plan_failed"; ran: number }
  | { type: "limit_over" }
  | { type: "set_act_allowed"; on: boolean };

const STEP_ROWS_MAX = 40;

export const INITIAL_STATE: DockState = {
  visibility: "closed", phase: "empty", draft: "", unseen: "none", actAllowed: true, paused: false, messages: [], steps: [],
  working: null, answer: null, intent: null, refusal: null, limit: null, failure: null, leftToday: null, planRan: 0,
  turn: null, pending: null,
};

const SENDABLE: readonly Phase[] = ["empty", "composing", "answer", "stopped", "refused", "failed"];
const LIVE: readonly Phase[] = ["working", "reconnecting"];
const RUNNING: readonly Phase[] = ["working", "reconnecting", "guiding", "acting"];
const CLEARABLE: readonly Phase[] = ["answer", "stopped", "refused", "failed"];
const PLAN: readonly Phase[] = ["guiding", "acting"];

/**
 * The compile-time exhaustiveness check of the program's closed unions: a union member without a
 * case lands here as a type error. At run time it returns `fallback`, so an unknown value (an event
 * or frame from a newer build) changes nothing instead of throwing.
 */
function assertNever<T>(_value: never, fallback: T): T {
  return fallback;
}

/** A phase change that also leaves the collapsed step bar for the open dock. */
const to = (s: DockState, phase: Phase, extra: Partial<DockState> = {}): DockState => ({
  ...s, ...extra, phase, paused: false, visibility: s.visibility === "collapsed" ? "open" : s.visibility,
});
const settle = (s: DockState): Phase => (s.draft === "" ? "empty" : "composing");
/** The transcript keeps its last `TRANSCRIPT_MAX` messages; the history rule reads only the last 8. */
const append = (messages: Message[], message: Message): Message[] => [...messages, message].slice(-TRANSCRIPT_MAX);

/** The turn never started or never finished: the message goes back to the composer, "your message is kept". */
function unsend(s: DockState): Pick<DockState, "messages" | "draft" | "pending" | "intent"> {
  const mine = s.pending === null ? undefined : s.messages.find((m) => m.id === s.pending?.id);
  // back to the composer only when the composer is free; else it stays in the transcript, so "kept" is true
  const restore = mine !== undefined && s.draft === "";
  return {
    messages: restore ? s.messages.filter((m) => m !== mine) : s.messages,
    draft: restore ? mine.text : s.draft,
    pending: null,
    // Guiding and Acting are entered from Answer only: an intent of a turn that never reached it is void
    intent: null,
  };
}
const failed = (s: DockState, failure: TurnFailure): DockState => to(s, "failed", { ...unsend(s), failure });

/** The assistant's message for a finished turn: the answer as plain claim text, or the refusal sentence. */
function reply(s: DockState, text: string, answer: AnswerAst | null): Message[] {
  if (text.trim() === "") return s.messages;
  return append(s.messages, { id: `${s.pending?.id ?? "x"}:a`, role: "assistant", text, answer, scoutTag: s.pending?.tag ?? null });
}

function onFrame(s: DockState, frame: Frame): DockState {
  if (!LIVE.includes(s.phase)) return s;
  const live: DockState = s.phase === "reconnecting" ? { ...s, phase: "working" } : s;
  switch (frame.kind) {
    case "status":
      return { ...live, working: frame.phase };
    case "step":
      return { ...live, steps: [...live.steps, { tool: frame.tool, label: frame.label, ok: frame.ok }].slice(-STEP_ROWS_MAX) };
    case "answer":
      return { ...live, answer: frame };
    case "intent":
      return live.intent === null && frame.steps.length > 0 ? { ...live, intent: frame } : live;
    case "refusal":
      return { ...live, refusal: { code: frame.code, text: frame.detail !== "" ? frame.detail : sentenceFor(frame.code, "") } };
    case "limit":
      return { ...live, limit: { leftToday: frame.left_today, retryAfterS: frame.retry_after_s }, leftToday: frame.left_today ?? live.leftToday };
    default:
      return assertNever(frame, live);
  }
}

function onDone(s: DockState): DockState {
  if (s.answer === null) return failed(s, { kind: "failed", code: "no_answer", text: NO_ANSWER, retryAfterS: null });
  const unseen = s.visibility !== "closed" ? "none" : s.intent !== null && s.intent.steps.length > 0 ? "answer_steps" : "answer";
  return to(s, "answer", { unseen, pending: null, messages: reply(s, flattenAnswer(s.answer), s.answer) });
}

function onEnd(s: DockState, status: EndStatus): DockState {
  if (!LIVE.includes(s.phase)) return s;
  switch (status) {
    case "done":
      return onDone(s);
    case "refused": {
      const refusal = s.refusal ?? { code: "unknown", text: sentenceFor("unknown", "") };
      return to(s, "refused", { refusal, pending: null, intent: null, messages: reply(s, refusal.text, null) });
    }
    case "limit":
      return to(s, "limited", {
        limit: s.limit ?? { leftToday: null, retryAfterS: null }, pending: null, intent: null,
        messages: s.answer === null ? s.messages : reply(s, flattenAnswer(s.answer), s.answer),
      });
    case "stopped":
      return to(s, "stopped", { intent: null, pending: null });
    case "failed":
      return failed(s, { kind: "failed", code: s.refusal?.code ?? "chat_failed", text: s.refusal?.text ?? NO_ANSWER, retryAfterS: null });
    default:
      return assertNever(status, s);
  }
}

// ── one handler per event ────────────────────────────────────────────────────

function onDraft(s: DockState, e: { text: string }): DockState {
  if (s.phase === "empty" && e.text !== "") return { ...s, draft: e.text, phase: "composing" };
  if (s.phase === "composing" && e.text === "") return { ...s, draft: "", phase: "empty" };
  if (e.text !== "" && CLEARABLE.includes(s.phase)) return { ...s, draft: e.text, phase: "composing" };
  return e.text === s.draft ? s : { ...s, draft: e.text };
}

function onSend(s: DockState, e: { id: string; text: string; scoutTag: string | null }): DockState {
  if (s.visibility !== "open" || !SENDABLE.includes(s.phase) || e.text.trim() === "") return s;
  return {
    ...s, phase: "working", draft: "", paused: false, steps: [], working: null, answer: null, intent: null, refusal: null,
    limit: null, failure: null, planRan: 0, turn: null, pending: { id: e.id, tag: e.scoutTag },
    messages: append(s.messages, { id: e.id, role: "user", text: e.text, answer: null, scoutTag: e.scoutTag }),
  };
}

function onPostFailed(s: DockState, e: { failure: TurnFailure }): DockState {
  const f = e.failure;
  if (s.phase !== "working" || f.kind === "aborted") return s;
  // `failure` rides along so the dock can show the server's own sentence (`f.text`); a limit FRAME has none
  if (f.kind === "limited") return to(s, "limited", { ...unsend(s), failure: f, limit: { leftToday: null, retryAfterS: f.retryAfterS } });
  if (f.kind === "refused") return to(s, "refused", { ...unsend(s), refusal: { code: f.code, text: f.text } });
  return failed(s, f);
}

const canPlan = (s: DockState): boolean => s.visibility !== "closed" && s.intent !== null && (s.phase === "answer" || s.phase === "composing");

function onSetActAllowed(s: DockState, e: { on: boolean }): DockState {
  if (s.actAllowed === e.on) return s;
  return s.phase === "acting" && !e.on ? { ...s, actAllowed: false, phase: "guiding", paused: false } : { ...s, actAllowed: e.on };
}

type Handlers = { [K in DockEvent["type"]]: (s: DockState, e: Extract<DockEvent, { type: K }>) => DockState };

/** Adding a `DockEvent` without an entry here is a type error. */
const HANDLERS: Handlers = {
  open: (s) => (s.visibility === "open" ? s : { ...s, visibility: "open", unseen: "none" }),
  close: (s) => (s.visibility === "closed" ? s : { ...s, visibility: PLAN.includes(s.phase) ? "collapsed" : "closed" }),
  draft: onDraft,
  clear: (s) => (RUNNING.includes(s.phase) ? s : { ...INITIAL_STATE, visibility: s.visibility, actAllowed: s.actAllowed, leftToday: s.leftToday }),
  send: onSend,
  accepted: (s, e) => (s.phase === "working" ? { ...s, turn: e.turn, leftToday: e.leftToday ?? s.leftToday } : s),
  frame: (s, e) => onFrame(s, e.frame),
  end: (s, e) => onEnd(s, e.status),
  stale: (s) => (s.phase === "working" ? { ...s, phase: "reconnecting" } : s),
  reconnected: (s) => (s.phase === "reconnecting" ? { ...s, phase: "working" } : s),
  give_up: (s) => (LIVE.includes(s.phase) ? failed(s, { kind: "unreachable", code: "network", text: UNREACHABLE, retryAfterS: null }) : s),
  post_failed: onPostFailed,
  stop: (s) => (RUNNING.includes(s.phase) ? to(s, "stopped", { intent: null, pending: null }) : s),
  show_me: (s) => (canPlan(s) ? to(s, "guiding") : s),
  do_it: (s) => (s.actAllowed && canPlan(s) ? to(s, "acting") : s),
  autostart: (s) => (s.phase === "answer" && s.visibility !== "closed" && s.actAllowed && s.intent?.mode === "act" ? to(s, "acting") : s),
  handover: (s) => (s.phase === "acting" ? { ...s, phase: "guiding", paused: false } : s),
  pause: (s) => (PLAN.includes(s.phase) && !s.paused ? { ...s, paused: true } : s),
  resume: (s) => (PLAN.includes(s.phase) && s.paused ? { ...s, paused: false } : s),
  plan_done: (s) => (PLAN.includes(s.phase) ? to(s, "answer", { unseen: "none" }) : s),
  plan_failed: (s, e) =>
    PLAN.includes(s.phase) ? to(s, "failed", { planRan: e.ran, failure: { kind: "failed", code: "plan_failed", text: FAILED_PLAN, retryAfterS: null } }) : s,
  limit_over: (s) => (s.phase === "limited" ? { ...s, phase: settle(s), limit: null } : s),
  set_act_allowed: onSetActAllowed,
};

export function reduce(s: DockState, e: DockEvent): DockState {
  // an event this build does not know (the F19 approval events, if they ever land) changes nothing
  if (!Object.hasOwn(HANDLERS, e.type)) return s;
  // the table is keyed by `e.type`, so the handler found takes exactly this event; TypeScript cannot correlate the two
  const handle = HANDLERS[e.type] as (state: DockState, event: DockEvent) => DockState;
  return handle(s, e);
}

// ── what the dock reads ──────────────────────────────────────────────────────

/** "act" only while the switch is on: otherwise an `act` intent is a `guide` intent. null without an intent. */
export function effectiveMode(s: DockState): "guide" | "act" | null {
  return s.intent === null ? null : s.intent.mode === "act" && s.actAllowed ? "act" : "guide";
}

/** The table's one name for the (visibility, phase) pair. Closed wins while the dock is shut. */
export function displayState(s: DockState): StateName {
  return s.visibility === "closed" ? "closed" : s.phase;
}

export function launcherLabel(s: DockState): string {
  if (s.visibility !== "closed" || s.unseen === "none") return LAUNCHER_LABEL;
  return s.unseen === "answer_steps" ? LAUNCHER_ANSWER_STEPS : LAUNCHER_ANSWER;
}

export type EscContext = { modalOpen: boolean; navOpen: boolean; defaultPrevented: boolean };

/**
 * Esc, in the spec's order: a modal (or the phone nav sheet, or an already-handled event) owns it;
 * else a running turn or plan is stopped; else the open dock closes. Esc is never a takeover pause.
 */
export function escapeAction(s: DockState, ctx: EscContext): "ignore" | "stop" | "close" {
  if (ctx.modalOpen || ctx.navOpen || ctx.defaultPrevented) return "ignore";
  // with the dock shut, nothing of it is on screen and Esc belongs to the page: it must not stop a turn working behind it
  if (s.visibility === "closed") return "ignore";
  return RUNNING.includes(s.phase) ? "stop" : "close";
}
