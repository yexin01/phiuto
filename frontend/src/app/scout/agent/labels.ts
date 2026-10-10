/**
 * Chrome strings the copy deck (`copy.ts`) does not hold: labels, the status lines the dock
 * says for states it creates, and the small closed maps. Pure, so `node --test` loads it. English
 * until the native-speaker review (F14): every string of ours that sits inside an answer is
 * wrapped in `lang="en"` where it is drawn. No money, token or model word appears here, and no
 * first-party number: the only count is the server's own `left_today`, as a lower bound.
 */
import { COPY } from "./copy.ts";
import type { NoticeCode } from "./types.ts";

export const LABELS = {
  landmark: "Phiuto assistant",
  close: "Close",
  send: "Send",
  stop: "Stop",
  retry: "Retry",
  retryWithoutScout: "Ask again without the scout",
  composer: "Message to Phiuto",
  placeholder: "Ask a question",
  startersLabel: "Questions to start with",
  log: "Conversation with Phiuto",
  steps: "What Phiuto did",
  working: "Working on it.",
  reconnecting: "Reconnecting.",
  answerReady: "Answer ready.",
  checked: "Checked.",
  inferred: "Inferred.",
  cantVerify: "Can't verify.",
  couldntVerify: "Couldn't verify",
  suggestions: "Suggestions aren't checked.",
  shortened: "Shortened.",
  reviewed: "Reviewed",
  phases: { checking: "Checking your question.", working: "Working on it.", writing: "Writing the answer." },
} as const;

export const cited = (n: number): string => `Cited (${n})`;
export const alsoRead = (n: number): string => `Also read (${n})`;

export type Explained = { text: string; tone: "cut" | "ink" };

const NOT_CONNECTED = new Set(["chat_off", "not_public", "not_configured"]);

export function isNotConnected(code: string): boolean {
  return NOT_CONNECTED.has(code);
}

/**
 * The sentence for a refusal, a limit or an error. The server's `detail` is the one copy of its
 * own sentences, so it is shown as it came; the deck is used only for states the client creates
 * (not connected, cannot reach) and, when no detail arrived at all, one fixed fallback. A code is
 * never shown. Red is for "not connected" and "can't reach" only (frontend 10).
 */
export function explain(code: string, detail: string): Explained {
  if (NOT_CONNECTED.has(code)) return { text: COPY.notConnected, tone: "cut" };
  if (code === "network" || code === "bad_response") return { text: COPY.cannotReach, tone: "cut" };
  const said = detail.trim();
  return { text: said === "" ? COPY.unknownCode : said, tone: "ink" };
}

const STEP_KINDS: Readonly<Record<string, string>> = {
  scout_overview: "Your scout",
  list_leads: "Your scout",
  get_lead: "Your scout",
  list_rejected: "Your scout",
  get_gap_report: "Your scout",
  platform_help_lookup: "Platform guide",
  craft_pack_lookup: "Sales craft",
  market_size: "Official figures",
  companies_in_segment: "Official figures",
  hiring_demand: "Official figures",
  tech_chatter: "Discussion",
  search_open_web_free: "Web",
  search_trusted_web: "Web",
  read_source: "Web",
};

/** A work-log row's kind word, from the tool name; the row's sentence is the server's label. */
export function stepKind(tool: string): string {
  return Object.hasOwn(STEP_KINDS, tool) ? (STEP_KINDS[tool] ?? "Step") : "Step";
}

/** The closed notice list renders from the deck; a code the deck lacks says nothing. */
export function noticeText(code: string): string {
  return Object.hasOwn(COPY.notices, code) ? COPY.notices[code as NoticeCode] : "";
}
