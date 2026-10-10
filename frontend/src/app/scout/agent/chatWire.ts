/**
 * The pure half of the chat transport: what goes into a POST body, what comes out of a frame, and
 * what a failure means. `chatClient.ts` is the thin shell that sends it (it alone may touch
 * `engineClient.ts`, whose `./live` import `node --test` cannot resolve), so everything here is
 * loadable by the unit tests and holds no `fetch` and no stream.
 *
 * History lives in React state in the dock and nowhere else: no browser storage of any kind.
 * `scoutTag` is the share link a message was sent with; it is never on the wire and never stored.
 */
import type {
  Accepted, AnswerFrame, EndStatus, Frame, IntentStep, NoticeCode, SourceAccess, SourceTier, Tier,
  WireBlock, WireClaim, WireSource,
} from "./types.ts";
import { normalizeString, normalizeText } from "./answer/normalize.ts";
import {
  ACTIONS_MAX, ANSWER_MAX_CHARS, BODY_MAX_BYTES, DETAIL_MAX, DIGEST_MAX_BYTES, FRAME_MAX_CHARS, HISTORY_ITEM_MAX, HISTORY_MAX_ITEMS,
  MESSAGE_MAX, QUOTE_MAX, SEQ_MAX, SOURCES_MAX, STEP_LABEL_MAX, SUGGESTIONS_MAX, SUGGESTION_MAX,
} from "./flags.ts";
import { NOT_CONNECTED, SCOUT_GONE, UNREACHABLE, sentenceFor } from "./copy.ts";

const isRec = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const SCOUT_HEX = /^[a-f0-9]{32}$/;

/** A surrogate with no partner (the `u` flag reads a well-formed pair as one code point outside this range). */
const LONE_SURROGATE = /[\ud800-\udfff]/gu;

/**
 * A cut that holds no lone surrogate and never ends inside a pair: a lone surrogate would break the server's UTF-8,
 * and one in a frame's text would ride along in every later turn's history and get each of them refused.
 */
export function cutText(text: string, max: number): string {
  // NFC again after the drop: a surrogate between a letter and its combining mark hid the pair from normalizeText's NFC
  const whole = text.replace(LONE_SURROGATE, "").normalize("NFC");
  if (whole.length <= max) return whole;
  const last = whole.charCodeAt(max - 1);
  return whole.slice(0, last >= 0xd800 && last <= 0xdbff ? max - 1 : max);
}

// ── history ──────────────────────────────────────────────────────────────────

export type HistoryMessage = { role: "user" | "assistant"; text: string; scoutTag: string | null };
export type HistoryItem = { role: "user" | "assistant"; text: string };

/**
 * `bound` is the share link sent with THIS turn, or null when the context chip is off or the route
 * is not `/scout/run`. A message is kept iff its tag is null or equals `bound`: that one rule covers
 * chip off, a changed link, leaving the run, and a scout that is gone. Filter first, then take the
 * last 8, each cut to 1 KiB. The server treats history as untrusted regardless.
 */
export function buildHistory(messages: readonly HistoryMessage[], bound: string | null): HistoryItem[] {
  return messages
    .filter((m) => (m.scoutTag === null || m.scoutTag === bound) && normalizeString(m.text).trim() !== "")
    .slice(-HISTORY_MAX_ITEMS)
    .map((m) => ({ role: m.role, text: cutText(m.text, HISTORY_ITEM_MAX) }));
}

/** An assistant answer as plain history text: claim text in order, no marks, `unknown` claims left out. */
export function flattenAnswer(frame: Pick<AnswerFrame, "blocks">): string {
  const parts: string[] = [];
  for (const block of frame.blocks) {
    if (block.claims.length === 0) parts.push(block.text);
    else for (const claim of block.claims) if (claim.status !== "unknown") parts.push(claim.text);
  }
  return parts.join(" ").trim();
}

// ── the request ──────────────────────────────────────────────────────────────

/** 22 base64url characters from 16 random bytes: fresh on every send, so a retry within 60 s charges once. */
export function newTurnId(bytes: Uint8Array = crypto.getRandomValues(new Uint8Array(16))): string {
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

/** A browser language tag as the request's hint: "sv", "en" or "". The message's own language wins on the server. `chatClient.ts` reads `navigator.language`. */
export function langOf(language: string | undefined): "sv" | "en" | "" {
  const tag = (language ?? "").toLowerCase();
  return tag === "sv" || tag.startsWith("sv-") ? "sv" : tag === "en" || tag.startsWith("en-") ? "en" : "";
}

export type TurnInput = {
  message: string;
  history: readonly HistoryItem[];
  /** The share link bound to this turn, or null. */
  bound: string | null;
  screen: Record<string, unknown>;
  actions: readonly string[];
  lang: "sv" | "en" | "";
  turnId: string;
};
export type ChatBody = {
  message: string; turn_id: string; history: HistoryItem[]; screen?: Record<string, unknown>;
  actions?: string[]; lang: "sv" | "en" | ""; scout?: string;
};
export type TurnBody = ChatBody;
export type Assembled = { ok: true; body: ChatBody } | { ok: false; reason: "empty" | "too_long" | "bad_scout" };

/** Digest slices that describe a scout: they go only with a bound scout. */
const SCOUT_SLICES = ["run", "board", "sources"];
/** Total: a value JSON cannot hold (a BigInt, a cycle) counts as over every budget, so assembleBody never throws. */
const bytesOf = (value: unknown): number => {
  try {
    return new TextEncoder().encode(JSON.stringify(value)).length;
  } catch {
    return Number.POSITIVE_INFINITY;
  }
};

export function assembleBody(input: TurnInput): Assembled {
  // Unseen characters go first: a message of only those is empty here, as the server will read it (chat_body otherwise).
  const message = normalizeString(input.message).trim();
  if (message === "") return { ok: false, reason: "empty" };
  if (message.length > MESSAGE_MAX) return { ok: false, reason: "too_long" };
  if (input.bound !== null && !SCOUT_HEX.test(input.bound)) return { ok: false, reason: "bad_scout" };
  let screen: Record<string, unknown> = { ...input.screen };
  if (input.bound === null) for (const slice of SCOUT_SLICES) delete screen[slice];
  if (bytesOf(screen) > DIGEST_MAX_BYTES) screen = {};
  const actions = [...new Set(input.actions)].filter((id) => /^[a-z0-9_.]{1,48}$/.test(id)).slice(0, ACTIONS_MAX);
  const body: ChatBody = {
    message, turn_id: input.turnId, history: [...input.history], screen, actions, lang: input.lang,
    ...(input.bound === null ? {} : { scout: input.bound }),
  };
  while (body.history.length > 0 && bytesOf(body) > BODY_MAX_BYTES) body.history.shift();
  return { ok: true, body };
}

/**
 * The 202 of `POST /api/public/chat`. Rejected only for a missing or malformed `turn` or `mode`;
 * a missing or extra other key never fails the POST, and `chat_open` is read but not acted on.
 */
export function parseAccepted(body: unknown): Accepted | null {
  if (!isRec(body) || typeof body.turn !== "string" || !/^[0-9a-f]{32}$/.test(body.turn)) return null;
  const mode = (["front", "scout", "deep"] as const).find((m) => m === body.mode);
  if (mode === undefined) return null;
  const left = body.left_today;
  return {
    turn: body.turn, mode,
    left_today: typeof left === "number" && Number.isInteger(left) ? Math.min(99, Math.max(0, left)) : null,
    chat_open: typeof body.chat_open === "boolean" ? body.chat_open : null,
  };
}

// ── frames ───────────────────────────────────────────────────────────────────

const str = (v: unknown, max: number): string => (typeof v === "string" ? cutText(v, max) : "");
const int = (v: unknown, lo: number, hi: number): number | null =>
  typeof v === "number" && Number.isInteger(v) ? Math.min(hi, Math.max(lo, v)) : null;
const pick = <T extends string>(v: unknown, set: readonly T[]): T | undefined => set.find((s) => s === v);
const list = (v: unknown, max: number): unknown[] => (Array.isArray(v) ? v.slice(0, max) : []);

// The client never shortens a frame the projector accepts (controller ruling, FE0a-T8 fix round 1): these equal
// backend/phiuto/agent/wire.py, and a parity test reads that file so they cannot drift.
/** Source ids per claim (`wire._claim`). */
export const CLAIM_SOURCE_IDS_MAX = 12;
/** The longest source id (`wire.SOURCE_ID_MAX`). */
export const SOURCE_ID_MAX = 64;
/** `left_today` and `retry_after_s` (`wire._int`: any non-negative integer, e.g. a wait to UTC midnight): every safe integer is kept. */
export const COUNT_MAX = Number.MAX_SAFE_INTEGER;
/** A source row's host, title and publisher (`wire.SOURCE_STR_MAX`; fix round 2). */
export const SOURCE_STR_MAX = 600;

const TIERS = ["A", "B", "C", "unreviewed", "own"] as const satisfies readonly SourceTier[];
const ACCESSES = ["read", "reviewed", "link_only", "snippet", "own"] as const satisfies readonly SourceAccess[];
const NOTICE_CODES = ["instructions_ignored", "source_unavailable", "module_stale", "ai_draft"] as const satisfies readonly NoticeCode[];
const STEP_TIERS = ["T0", "T1", "T2", "T3"] as const satisfies readonly Tier[];
const END_STATUSES = ["done", "stopped", "refused", "limit", "failed"] as const satisfies readonly EndStatus[];

function parseClaim(v: unknown): WireClaim | null {
  if (!isRec(v) || typeof v.text !== "string") return null;
  const claim: WireClaim = {
    text: cutText(v.text, ANSWER_MAX_CHARS),
    // a status the client does not know is never shown as prose and never marked
    status: pick(v.status, ["stated", "inferred", "unknown"] as const) ?? "unknown",
    source_ids: list(v.source_ids, CLAIM_SOURCE_IDS_MAX).filter((id): id is string => typeof id === "string").map((id) => cutText(id, SOURCE_ID_MAX)),
  };
  return typeof v.quote === "string" ? { ...claim, quote: cutText(v.quote, QUOTE_MAX) } : claim;
}

function parseSource(v: unknown): WireSource | null {
  if (!isRec(v) || typeof v.id !== "string" || !/^(s\d{1,4}|own:[A-Za-z0-9_.-]{1,64})$/.test(v.id)) return null;
  return {
    id: v.id, host: str(v.host, SOURCE_STR_MAX), url: str(v.url, 2048), title: str(v.title, SOURCE_STR_MAX),
    publisher: str(v.publisher, SOURCE_STR_MAX),
    // the most restrictive reading of a value we do not know
    tier: pick(v.tier, TIERS) ?? "unreviewed", cls: str(v.cls, 24), access: pick(v.access, ACCESSES) ?? "link_only",
    fetched_at: str(v.fetched_at, 40), published: str(v.published, 40), stale: v.stale === true, cited: v.cited === true,
  };
}

function parseAnswer(seq: number, v: Record<string, unknown>): AnswerFrame {
  const blocks: WireBlock[] = [];
  for (const raw of list(v.blocks, 16)) {
    if (!isRec(raw) || typeof raw.text !== "string") continue;
    blocks.push({ text: cutText(raw.text, ANSWER_MAX_CHARS), claims: list(raw.claims, 48).map(parseClaim).filter((c): c is WireClaim => c !== null) });
  }
  return {
    kind: "answer", seq, blocks,
    suggestions: list(v.suggestions, SUGGESTIONS_MAX).filter((s): s is string => typeof s === "string").map((s) => cutText(s, SUGGESTION_MAX)),
    sources: list(v.sources, SOURCES_MAX).map(parseSource).filter((s): s is WireSource => s !== null),
    notices: list(v.notices, 8).map((n) => pick(n, NOTICE_CODES)).filter((n): n is NoticeCode => n !== undefined),
    lang: v.lang === "sv" ? "sv" : "en", ...(v.partial === true ? { partial: true } : {}),
  };
}

function parseStep(v: unknown): IntentStep | null {
  if (!isRec(v) || typeof v.action_id !== "string" || !/^[a-z0-9_.]{1,48}$/.test(v.action_id)) return null;
  const tier = pick(v.tier, STEP_TIERS);
  if (tier === undefined || (v.args !== undefined && !isRec(v.args))) return null;
  return { action_id: v.action_id, args: isRec(v.args) ? v.args : {}, tier, confirm: typeof v.confirm === "boolean" ? v.confirm : null };
}

function parseSteps(v: unknown): IntentStep[] | null {
  if (!Array.isArray(v) || v.length === 0 || v.length > 8) return null;
  const steps: IntentStep[] = [];
  for (const raw of v) {
    const step = parseStep(raw);
    if (step === null) return null;
    steps.push(step);
  }
  return steps;
}

/** The frame of one decoded, normalised, `seq`-checked value, by its `kind`; null for an unknown kind or a malformed body. */
function frameOf(seq: number, v: Record<string, unknown>): Frame | null {
  switch (v.kind) {
    case "status": {
      const phase = pick(v.phase, ["checking", "working", "writing"] as const);
      return phase === undefined ? null : { kind: "status", seq, phase };
    }
    case "step":
      return {
        kind: "step", seq, tool: typeof v.tool === "string" && /^[a-z0-9_]{1,64}$/.test(v.tool) ? v.tool : "unknown",
        label: str(v.label, STEP_LABEL_MAX), ok: v.ok === true,
      };
    case "answer":
      return parseAnswer(seq, v);
    case "intent": {
      const mode = pick(v.mode, ["guide", "act"] as const);
      const steps = parseSteps(v.steps);
      return mode === undefined || steps === null ? null : { kind: "intent", seq, mode, steps };
    }
    case "refusal":
      return {
        kind: "refusal", seq, code: typeof v.code === "string" && /^[a-z_]{1,48}$/.test(v.code) ? v.code : "unknown",
        detail: str(v.detail, DETAIL_MAX),
      };
    case "limit":
      return { kind: "limit", seq, left_today: int(v.left_today, 0, COUNT_MAX), retry_after_s: int(v.retry_after_s, 0, COUNT_MAX) };
    default:
      return null;
  }
}

/**
 * One SSE `data:` payload to a frame, or null for anything oversized, malformed or of an unknown
 * `kind`. The whole decoded value passes `normalizeText` first, so no string slot is forgotten.
 * Total: it never throws.
 */
export function parseFrame(raw: string): Frame | null {
  if (raw.length > FRAME_MAX_CHARS) return null;
  let value: unknown;
  try {
    value = JSON.parse(raw);
  } catch {
    return null;
  }
  const v = normalizeText(value);
  if (!isRec(v) || typeof v.seq !== "number" || !Number.isSafeInteger(v.seq) || v.seq < 0 || v.seq > SEQ_MAX) return null;
  return frameOf(v.seq, v);
}

/** The named `end` event's status; anything unreadable is "failed". */
export function parseEnd(raw: string): EndStatus {
  if (raw.length > FRAME_MAX_CHARS) return "failed";
  try {
    const v: unknown = normalizeText(JSON.parse(raw));
    return (isRec(v) ? pick(v.status, END_STATUSES) : undefined) ?? "failed";
  } catch {
    return "failed";
  }
}

// ── failures ─────────────────────────────────────────────────────────────────

export type FailureLike = { status: number; code: string; message: string; retryAfter?: number };
export type TurnFailure = {
  kind: "not_connected" | "scout_gone" | "limited" | "refused" | "unreachable" | "aborted" | "failed";
  code: string;
  text: string;
  retryAfterS: number | null;
};

/** A `Retry-After` the dock may show: a finite, non-negative number of seconds, else null (NaN, a negative, Infinity). */
const waitOf = (seconds: number | undefined): number | null =>
  seconds !== undefined && Number.isFinite(seconds) && seconds >= 0 ? seconds : null;

/**
 * What a failed POST means for the dock. The sentence is the server's `detail` when one arrived,
 * or ours for a state we create (not connected, cannot reach); a code never renders raw.
 */
export function classifyFailure(f: FailureLike, scoutSent: boolean): TurnFailure {
  const out = (kind: TurnFailure["kind"], text: string): TurnFailure => ({ kind, code: f.code, text, retryAfterS: waitOf(f.retryAfter) });
  // an HTTP error body is not a frame: it did not pass `normalizeText`, so its sentence is cleaned and cut here
  const detail = cutText(normalizeString(f.message), DETAIL_MAX);
  if (f.code === "aborted") return out("aborted", sentenceFor("aborted", ""));
  if (f.code === "not_configured" || f.code === "chat_off" || f.code === "not_public" || (f.status === 404 && f.code !== "not_found")) {
    return out("not_connected", NOT_CONNECTED);
  }
  if (f.status === 404 && scoutSent) return out("scout_gone", SCOUT_GONE);
  if (f.status === 429) return out("limited", sentenceFor(f.code, detail));
  if (f.status === 0 && f.code === "network") return out("unreachable", UNREACHABLE);
  if (f.status === 400 || f.status === 413) return out("refused", sentenceFor(f.code, detail));
  return out("failed", sentenceFor(f.code, detail));
}
