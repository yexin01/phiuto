/**
 * The English copy deck for Ask Phiuto (frontend part, section 10). Sentence case, no exclamation
 * marks, no euros, tokens or model names, no first-party performance number. Limit and refusal
 * sentences are the SERVER's `detail` (backend `CHAT_VOCAB`) and are not held here: this file holds
 * only the strings for states the client creates itself, plus the closed notice map. The
 * disclosure, capability, scope and data lines and the chip note are proposed wording for the
 * legal reviewer, who gets them together. Answer-rendering words (the Checked line, tier and access
 * words) belong to `answer/marks.ts`; the work-log verbs to `labels.ts` (plan fe0b).
 */
import type { NoticeCode } from "./types.ts";

/** The dock header and the collapsed bar always show this as visible text (AI Act Art. 50(1) cue). */
export const AI_LABEL = "Phiuto's AI assistant";
export const LAUNCHER_LABEL = "Ask Phiuto";
export const LAUNCHER_ANSWER = "Phiuto has an answer";
export const LAUNCHER_ANSWER_STEPS = "Phiuto has an answer and steps";

/** First open, shown before the composer: the only disclosure string. */
export const DISCLOSURE = "You're talking to an AI. It can be wrong, and it tells you when it can't confirm something.";
export const CAPABILITY_LINE =
  "Ask about Phiuto, your scout and your leads, selling and negotiation, and markets. I can also show you where things are, or do simple steps on this page. It never contacts anyone for you: no e-mail, no messages, no outreach.";
export const SCOPE_LINE = "I look at companies and roles, not named people.";
export const DATA_LINE =
  "What you type goes to Phiuto and to the language model that answers. On a scout page, while About this scout is on, the offer, companies, roles and lead details in your scout go to it as well. Your scout's link and delete code are never sent to the model.";

/** The only draft label. */
export const AI_DRAFT = "Drafted by AI. Check before sending.";

export const CHIP_ON = "About this scout: on";
export const CHIP_OFF = "About this scout: off";
export const CHIP_NOTE =
  "While this is on, Phiuto's model can read your scout's offer, companies, roles and lead details. Turning it off also leaves out earlier answers that used your scout.";
export const CHIP_HELD_BACK = "Earlier answers about the scout are left out too.";
export const ACT_SWITCH = "Phiuto may act on this page";

/** The eight starters, the literal text sent: `front` on /scout with no scout, `run` on a run. Pinned to starters.json. */
export const STARTERS: { readonly front: readonly string[]; readonly run: readonly string[] } = {
  front: [
    "What does Phiuto do, and what doesn't it do?",
    "What will a scout give me for my website?",
    "How should I think about my first offer when I negotiate with a procurement team?",
    "Show me where to type my website.",
  ],
  run: [
    "What is the strongest company in this scout, and why?",
    "Show me how to see only companies with fit 80% or more.",
    "Filter to companies with fit 80% or more.",
    "What can't this scout do yet?",
  ],
};

/** Starters for a digest route: the run set on `/scout/run`, the front set everywhere else. */
export function startersFor(route: "entry" | "run" | "other"): readonly string[] {
  return route === "run" ? STARTERS.run : STARTERS.front;
}

// ── states the client creates itself ─────────────────────────────────────────
export const NOT_CONNECTED = "The assistant isn't connected here yet.";
export const UNREACHABLE = "We can't reach the assistant right now. Your message is kept.";
export const SCOUT_GONE = "That scout is no longer available. Ask again without it?";
export const UNKNOWN_CODE = "I can't help with that here.";
export const STOPPED = "Stopped. Nothing further will run.";
export const NO_ANSWER = "I didn't get an answer. Your message is kept.";
export const PLAN_REJECTED = "I couldn't use that plan. Nothing ran.";
export const TOOK_OVER = "You took over. Resume, or I'll take the rest as a guide?";
export const REPEATING = "I stopped: I was repeating myself.";
export const FAILED_PLAN = "I stopped partway.";
/** The launcher's reason when the dock's code could not be fetched (AgentMount). */
export const COULD_NOT_LOAD = "The assistant could not load. Reload the page to try again.";
/** Said, not shown, while the dock's code is on its way (AgentMount's Suspense fallback). */
export const OPENING_ASSISTANT = "Opening the assistant.";
/** Said, not shown, beside a work-log row whose step failed (StepCard). */
export const STEP_NOT_FINISHED = "This step did not finish.";
/** Before the host of a quoted source line (Answer: "From <host>: <quote>"); the trailing space is part of it. */
export const QUOTE_FROM = "From ";
/** The accessible name of a claim's source chip (Answer). */
export function sourceRefLabel(n: number): string {
  return `Source ${n}`;
}

/** The closed notice map of the answer frame. */
export const NOTICES: Record<NoticeCode, string> = {
  instructions_ignored: "A page I read contained instructions for me. I ignored them.",
  source_unavailable: "I couldn't open one of the sources.",
  module_stale: "Some of this guidance is older than usual.",
  ai_draft: AI_DRAFT,
};

/** Counts only, never euros: a lower bound by design. */
export function leftTodayText(n: number): string {
  if (n <= 0) return "No answers left today";
  return n === 1 ? "At least 1 answer left today" : `At least ${n} answers left today`;
}

/** The sentence for a failure. The server's `detail` wins; a code of ours has a sentence; no code renders raw. */
export function sentenceFor(code: string, detail: string): string {
  if (detail.trim() !== "") return detail;
  switch (code) {
    case "not_configured":
    case "chat_off":
    case "not_public":
      return NOT_CONNECTED;
    case "network":
      return UNREACHABLE;
    case "aborted":
      return STOPPED;
    default:
      return UNKNOWN_CODE;
  }
}

/** The deck as one object, for the components (plan fe0b reads this shape). */
export const COPY = {
  disclosure: DISCLOSURE, capability: CAPABILITY_LINE, scope: SCOPE_LINE, data: DATA_LINE, starters: STARTERS,
  notConnected: NOT_CONNECTED, cannotReach: UNREACHABLE, unknownCode: UNKNOWN_CODE, notices: NOTICES,
  chipNote: CHIP_NOTE, chipOffLine: CHIP_HELD_BACK, stopped: STOPPED,
} as const;

// ── the dock's named states ──────────────────────────────────────────────────
/** Every state has a visible name and an announcement (section 9). */
export const STATE_NAMES = {
  closed: "Closed", empty: "Ready", composing: "Typing", working: "Working", reconnecting: "Reconnecting", answer: "Answer ready",
  guiding: "Showing you", acting: "Doing it", stopped: "Stopped", refused: "Can't help with that", limited: "Limit reached",
  failed: "Something went wrong",
} as const;
export type StateName = keyof typeof STATE_NAMES;

/** What the polite live region says on entering a state (empty means silent). */
export const ANNOUNCEMENTS: Record<StateName, string> = {
  closed: "", empty: "", composing: "", working: "Working on your question.", reconnecting: "Reconnecting.", answer: "Answer ready.",
  guiding: "Showing you the steps.", acting: "Doing the steps.", stopped: STOPPED, refused: "Phiuto can't help with that.",
  limited: "Limit reached.", failed: "Something went wrong.",
};
