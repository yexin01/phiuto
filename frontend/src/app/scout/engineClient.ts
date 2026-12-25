import { ENGINE_URL, RETENTION_DAYS } from "./live";
import {
  SCOUT_ID,
  isScoutId,
  type CapacityReason,
  type EndStatus,
  type ExportFormat,
  type Health,
  type HealthReason,
  type Lane,
  type LedgerEvent,
  type PublicRun,
  type ScoutId,
  type SourcesPage,
  type StartedRun,
  type PublicBrief,
  type BriefReadback,
  type LeadMarkState,
  type MarkKind,
  type NotFitReason,
} from "./types";

/**
 * The scout's one door to the lead engine (`PHIUTO_MODE=public`, its own origin), so the site stays
 * static and everything that talks to a backend is in one file (ADR-0013 amends "nothing in
 * frontend/ calls a backend" to exactly this). The address comes from `live.ts`.
 *
 * One door: every engine request goes through the primitives exported below (`call`, `writeInit`,
 * `failure`, `isRecord`). `agent/chatClient.ts` is the only other module that may import them and the
 * only one that opens the chat stream; `tools/checks/check-engine-door.mjs` enforces it.
 *
 * Nothing here throws into React: every call resolves to a discriminated result, and an engine that
 * is not configured is a typed `not_configured` answer the UI says in words. Requests are CORS
 * without credentials — the API sets no cookie. The share token is the credential for reading and
 * travels only in the path, never in a query string; deleting, marking a company and scouting again
 * take a second token, which only the browser that started the scout holds.
 */

/**
 * When a 429 arrives without a Retry-After the page can read (the engine must list it in CORS
 * `expose_headers`), wait what the engine's own refusals ask for (`server.py`: Retry-After 60)
 * rather than hammer it.
 */
const DEFAULT_RETRY_AFTER_S = 60;

/** The engine's CSRF header on every state-changing request (`auth.CSRF_HEADER`). */
const CSRF_HEADER = "X-Phiuto-Request";

/** Carries the delete token on the owner's requests (listed in the engine's CORS `allow_headers`). */
const DELETE_HEADER = "X-Phiuto-Delete";

/**
 * fetch has no deadline of its own. One request stalled after a laptop sleeps or the network
 * switches would hold the hook's single-flight snapshot read — and every debounced read, poll and
 * final read queued behind it — until the connection died, freezing the results while the ticker
 * moves. Past this, the request is given up and answered as `network`.
 */
const REQUEST_DEADLINE_MS = 15_000;

// ── results ──────────────────────────────────────────────────────────────────

export type EngineError = {
  ok: false;
  /** HTTP status; 0 when no response arrived (not configured, network, aborted, no delete token). */
  status: number;
  /** The engine's `code`, or one of ours: not_configured, network, aborted, bad_response, no_delete_token. */
  code: string;
  /** The engine's sentence (`detail`), or "" — the UI owns the words for our own codes. */
  message: string;
  /** Seconds to wait, from Retry-After (429 always carries one). */
  retryAfter?: number;
};

export type EngineResult<T> = { ok: true; data: T } | EngineError;

export type Connection = "connecting" | "open" | "retrying" | "closed";

export function failure(status: number, code: string, message = "", retryAfter?: number): EngineError {
  return retryAfter === undefined ? { ok: false, status, code, message } : { ok: false, status, code, message, retryAfter };
}

const NOT_CONFIGURED = failure(0, "not_configured");

// ── parsing ──────────────────────────────────────────────────────────────────

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/**
 * The longest wait a Retry-After is taken at. A timer longer than about 24.8 days overflows and
 * fires at once, so an absurd header would lift a hold instead of keeping it; no refusal of the
 * scout's (the engine's longest is a day's share) is worth keeping a tab waiting past an hour.
 */
const MAX_RETRY_AFTER_S = 3_600;

/** Retry-After is delta-seconds or an HTTP date (RFC 9110 §10.2.3), in seconds up to an hour. */
export function parseRetryAfter(header: string | null, now: number = Date.now()): number | undefined {
  if (!header) return undefined;
  const value = header.trim();
  if (/^\d+$/.test(value)) return Math.min(MAX_RETRY_AFTER_S, Number(value));
  const at = Date.parse(value);
  return Number.isNaN(at) ? undefined : Math.min(MAX_RETRY_AFTER_S, Math.max(0, Math.ceil((at - now) / 1000)));
}

const CAPACITY_REASONS: readonly CapacityReason[] = [
  "ok",
  "daily_cap",
  "concurrency",
  "closing",
  "visitor_busy",
  "visitor_share",
  "misconfigured",
  "storage",
];

/**
 * The engine's reason in the page's words. `misconfigured` reads as not connected; `storage` as every
 * scout being out, which is what the engine answers a start it refuses for that reason (`at_capacity`).
 * A word this page does not know is never taken for "ok": it gets the page's generic "try again in a
 * minute" answer, the one the entry already gives an engine that is not accepting and names no reason.
 * An engine that sends no reason at all has not said no.
 */
function healthReason(raw: unknown): HealthReason {
  if (raw === undefined) return "ok";
  const known = CAPACITY_REASONS.find((r) => r === raw);
  if (known === undefined || known === "storage") return "concurrency";
  return known === "misconfigured" ? "not_configured" : known;
}

function parseBriefReadback(body: unknown): BriefReadback | null {
  if (!isRecord(body) || body.version !== 1 || !isRecord(body.offer) || !isRecord(body.market)) return null;
  if (!Array.isArray(body.personas) || !Array.isArray(body.signals) || !Array.isArray(body.unknowns) || typeof body.plan_summary !== "string") return null;
  const field = (value: unknown): value is { value: string; status: string } =>
    isRecord(value) && typeof value.value === "string" && (value.status === "stated" || value.status === "inferred" || value.status === "unknown");
  if (!field(body.offer) || !field(body.market) || !body.personas.every(field) || !body.signals.every(field) || !body.unknowns.every((value) => typeof value === "string")) return null;
  return body as BriefReadback;
}

function parseHealth(body: unknown): Health | null {
  if (!isRecord(body)) return null;
  const reason = healthReason(body.reason);
  return {
    mode: typeof body.mode === "string" ? body.mode : "",
    // a public engine that leaves `accepting` out has not said no unless its reason does: the start request decides
    accepting: typeof body.accepting === "boolean" ? body.accepting : reason === "ok",
    reason,
  };
}

/** Both tokens have the share token's shape: 32 lowercase hex. */
function parseStarted(body: unknown): StartedRun | null {
  if (!isRecord(body) || !isScoutId(body.id)) return null;
  const deleteToken = body.delete_token;
  return typeof deleteToken === "string" && SCOUT_ID.test(deleteToken) ? { id: body.id, delete_token: deleteToken } : null;
}

/**
 * The run as served. Only the envelope is checked — a token for `id`, a status, a website — and
 * the rest is trusted to the engine's own serializer; components read nested fields defensively
 * (`?.`, `?? []`). A payload carrying anything but a token as its id is not a public run.
 */
function parseRun(body: unknown): PublicRun | null {
  if (!isRecord(body) || !isScoutId(body.id)) return null;
  if (typeof body.status !== "string" || typeof body.website !== "string") return null;
  return body as unknown as PublicRun;
}

function parseSources(body: unknown): SourcesPage | null {
  if (!isRecord(body) || !Array.isArray(body.items)) return null;
  return {
    items: body.items as SourcesPage["items"],
    next_after: typeof body.next_after === "number" ? body.next_after : 0,
    counts: isRecord(body.counts) ? (body.counts as SourcesPage["counts"]) : {},
  };
}

/** One SSE `data:` payload → a ledger event, or null for anything malformed. */
export function parseLedgerEvent(raw: string): LedgerEvent | null {
  let body: unknown;
  try {
    body = cleanWire(JSON.parse(raw));
  } catch {
    return null;
  }
  if (!isRecord(body) || typeof body.kind !== "string") return null;
  // a seq is a row number: `1e999` parses to Infinity, which would put every later event "before" it
  const seq = body.seq;
  if (typeof seq !== "number" || !Number.isSafeInteger(seq) || seq < 0) return null;
  return {
    seq,
    ts: typeof body.ts === "string" ? body.ts : "",
    kind: body.kind,
    message: typeof body.message === "string" ? body.message : "",
    data: isRecord(body.data) ? body.data : {},
  };
}

// ── the delete token, kept by the browser that started the scout ─────────────

/**
 * localStorage, not sessionStorage: a scout outlives the tab that started it, and its owner must
 * still be able to delete it from the same browser tomorrow (Ruling 16, revised). A private window
 * or blocked site data can refuse storage outright — every access is guarded, and without storage
 * the scout still runs; this browser just cannot delete it.
 *
 * The key is a hash of the share token, not the token: storage is readable by anything that runs on
 * the site's origin and lies on disk for weeks, and the share token alone opens the scout. The
 * value is `{"token": <delete token>, "at": <ms since epoch>}`, so entries the engine has already
 * swept can be pruned.
 */
const DELETE_TOKEN_KEY = "phiuto:scout:delete:";

/** A stored delete token outlives its scout by this much at most: the retention period plus five days. */
const DELETE_TOKEN_TTL_MS = (RETENTION_DAYS + 5) * 24 * 60 * 60 * 1000;

/**
 * FNV-1a, 32 bits, as 8 hex: a storage key that names a scout without spelling out its share token.
 * Two of one browser's scouts share a key with odds of about n²/2³³; the cost of that is that this
 * browser can no longer delete them, never that it deletes the wrong one (the engine checks the
 * delete token against the scout's own).
 */
function tokenHash(id: ScoutId): string {
  let hash = 0x811c9dc5;
  for (let i = 0; i < id.length; i++) {
    hash ^= id.charCodeAt(i);
    hash = Math.imul(hash, 0x01000193);
  }
  return (hash >>> 0).toString(16).padStart(8, "0");
}

function keyFor(id: ScoutId): string {
  return DELETE_TOKEN_KEY + tokenHash(id);
}

type Marks = Readonly<Record<string, LeadMarkState>>;

/** `marks`: what this browser told the engine about the scout's companies, kept beside the token and gone with it. */
type StoredDeleteToken = { token: string; at: number; marks?: Marks };

const NOT_FIT: readonly string[] = ["", "wrong_sector", "too_small", "too_big", "wrong_geo", "competitor", "already_customer", "other"];

function parseMarks(value: unknown): Marks {
  if (!isRecord(value)) return {};
  const out: Record<string, LeadMarkState> = {};
  for (const [lead, state] of Object.entries(value)) {
    if (!isRecord(state) || (state.mark !== "good_fit" && state.mark !== "bad_fit")) continue;
    if (typeof state.reason === "string" && NOT_FIT.includes(state.reason)) out[lead] = { mark: state.mark, reason: state.reason as NotFitReason | "" };
  }
  return out;
}

function parseStored(raw: string | null): StoredDeleteToken | null {
  if (raw === null) return null;
  try {
    const value: unknown = JSON.parse(raw);
    return isRecord(value) && typeof value.token === "string" && SCOUT_ID.test(value.token) && Number.isFinite(value.at)
      ? { token: value.token, at: value.at as number, marks: parseMarks(value.marks) }
      : null;
  } catch {
    return null;
  }
}

let pruned = false;

/** Drops every stored delete token that is unreadable or older than its scout can be. Once per page load. */
function prune(store: Storage): void {
  pruned = true;
  const now = Date.now();
  try {
    const stale: string[] = [];
    for (let i = 0; i < store.length; i++) {
      const key = store.key(i);
      if (key === null || !key.startsWith(DELETE_TOKEN_KEY)) continue;
      const entry = parseStored(store.getItem(key));
      if (entry === null || now - entry.at > DELETE_TOKEN_TTL_MS) stale.push(key);
    }
    for (const key of stale) store.removeItem(key);
  } catch {
    // a store that refuses access part-way: the next page load tries again
  }
}

function storage(): Storage | null {
  let store: Storage | null;
  try {
    store = typeof localStorage === "undefined" || typeof localStorage?.getItem !== "function" ? null : localStorage;
  } catch {
    return null;
  }
  if (store !== null && !pruned) prune(store);
  return store;
}

function readDeleteToken(id: ScoutId): string | null {
  try {
    return parseStored(storage()?.getItem(keyFor(id)) ?? null)?.token ?? null;
  } catch {
    return null;
  }
}

function rememberDeleteToken(id: ScoutId, token: string): void {
  try {
    storage()?.setItem(keyFor(id), JSON.stringify({ token, at: Date.now() } satisfies StoredDeleteToken));
  } catch {
    // a full or refused store: the scout runs; it can be deleted only by the retention sweep
  }
}

/** Drops the token once it can open nothing: the scout was deleted or has expired. */
export function forgetDeleteToken(id: ScoutId): void {
  try {
    storage()?.removeItem(keyFor(id));
  } catch {
    // nothing to clean in a store that refuses access
  }
  tokenChanged();
}

// the views that show what this browser holds for a scout: told when it changes here or in another tab
const tokenListeners = new Set<() => void>();

function tokenChanged(): void {
  for (const listener of tokenListeners) listener();
}

export function subscribeToTokens(listener: () => void): () => void {
  tokenListeners.add(listener);
  window.addEventListener("storage", listener);
  return () => {
    tokenListeners.delete(listener);
    window.removeEventListener("storage", listener);
  };
}

const NO_MARKS: Marks = {};
let lastMarks: { raw: string; marks: Marks } | null = null;

/** The same object until the stored entry changes, as `useSyncExternalStore` asks of a snapshot. */
export function readMarks(id: ScoutId): Marks {
  let raw: string | null;
  try {
    raw = storage()?.getItem(keyFor(id)) ?? null;
  } catch {
    return NO_MARKS;
  }
  if (raw === null) return NO_MARKS;
  if (lastMarks?.raw !== raw) lastMarks = { raw, marks: parseStored(raw)?.marks ?? NO_MARKS };
  return lastMarks.marks;
}

function rememberMark(id: ScoutId, lead: string, state: LeadMarkState | null): void {
  try {
    const store = storage();
    const entry = parseStored(store?.getItem(keyFor(id)) ?? null);
    if (!entry) return;
    const marks: Record<string, LeadMarkState> = { ...entry.marks };
    if (state) marks[lead] = state;
    else delete marks[lead];
    store?.setItem(keyFor(id), JSON.stringify({ ...entry, marks } satisfies StoredDeleteToken));
  } catch {
    // a full or refused store: the engine has the mark, this browser just will not show it pressed
  }
  tokenChanged();
}

/** This browser started the scout and can delete it: the only case a delete control is shown. */
export function hasDeleteToken(id: ScoutId): boolean {
  return readDeleteToken(id) !== null;
}

/**
 * The scout this tab started last, so its run page can hand the visitor the link once. Module
 * state on purpose: a reload forgets it, and a link opened any other way never shows the note.
 */
let startedHere: ScoutId | null = null;

export function startedInThisTab(id: ScoutId): boolean {
  return startedHere === id;
}

// ── transport ────────────────────────────────────────────────────────────────

type Options = { signal?: AbortSignal };

/**
 * Characters a reader cannot see and a word can hide behind: control characters (the line break and tab stay), the
 * bidirectional overrides and isolates that reorder what is shown, and the zero-width space, word joiner and byte-order
 * mark. The joiners (ZWNJ, ZWJ) and the direction marks (LRM, RLM) stay: Persian and Indic names and emoji sequences
 * need them to render correctly. A company name, a title or an evidence quote comes from a stranger's page, and every
 * string of an engine answer or ledger event passes here once, before any parser reads it, so no component has to
 * remember to (security plan fe-06). The server withholds what it can see; this is the second line for what it could not.
 */
const UNSEEN_IN_WIRE = /[\p{Cc}\u202a-\u202e\u2066-\u2069\u200b\u2060\ufeff]/gu;
const KEEP = new Set(["\n", "\t"]);
const MAX_WIRE_DEPTH = 32;

export function cleanWire(value: unknown, depth = 0): unknown {
  if (typeof value === "string") return value.replace(UNSEEN_IN_WIRE, (ch) => (KEEP.has(ch) ? ch : ""));
  if (value === null || typeof value !== "object") return value;
  // too deep to walk is too deep to trust: drop it rather than hand a parser an unstripped subtree
  if (depth > MAX_WIRE_DEPTH) return null;
  if (Array.isArray(value)) return value.map((item) => cleanWire(item, depth + 1));
  const out: Record<string, unknown> = {};
  for (const [key, item] of Object.entries(value)) {
    // JSON.parse keeps "__proto__" as an own key; assigning it here would set the prototype instead
    if (key === "__proto__") continue;
    out[key] = cleanWire(item, depth + 1);
  }
  return out;
}

export async function call<T>(path: string, init: RequestInit, parse: (body: unknown) => T | null): Promise<EngineResult<T>> {
  if (!ENGINE_URL) return NOT_CONFIGURED;

  // one signal for fetch and the body read: the caller's abort, or the deadline
  const abort = new AbortController();
  let expired = false;
  const deadline = setTimeout(() => {
    expired = true;
    abort.abort();
  }, REQUEST_DEADLINE_MS);
  const caller = init.signal;
  const forward = () => abort.abort();
  if (caller?.aborted) abort.abort();
  else caller?.addEventListener("abort", forward, { once: true });
  // an expired deadline is the network's fault; the caller's own abort is not a failure to show
  const cutOff = () => failure(0, expired ? "network" : "aborted");

  let res: Response;
  let body: unknown = null;
  try {
    try {
      res = await fetch(`${ENGINE_URL}${path}`, {
        ...init,
        signal: abort.signal,
        mode: "cors",
        credentials: "omit",
        cache: "no-store",
      });
    } catch {
      return abort.signal.aborted ? cutOff() : failure(0, "network");
    }
    if (res.status !== 204) {
      try {
        body = await res.json();
      } catch {
        if (abort.signal.aborted) return cutOff();
        body = null;
      }
    }
  } finally {
    clearTimeout(deadline);
    caller?.removeEventListener("abort", forward);
  }

  body = cleanWire(body);
  if (!res.ok) {
    const code = isRecord(body) && typeof body.code === "string" && body.code ? body.code : `http_${res.status}`;
    const message = isRecord(body) && typeof body.detail === "string" ? body.detail : "";
    const retryAfter = parseRetryAfter(res.headers.get("Retry-After")) ?? (res.status === 429 ? DEFAULT_RETRY_AFTER_S : undefined);
    return failure(res.status, code, message, retryAfter);
  }

  const data = parse(body);
  return data === null ? failure(res.status, "bad_response") : { ok: true, data };
}

export function writeInit(method: "POST" | "DELETE", body?: unknown, headers: Record<string, string> = {}): RequestInit {
  return {
    method,
    headers: { [CSRF_HEADER]: "1", "Content-Type": "application/json", ...headers },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  };
}

function runPath(id: ScoutId): string {
  return `/api/public/runs/${encodeURIComponent(id)}`;
}

// ── the API ──────────────────────────────────────────────────────────────────

/** `GET /api/health`: does the engine serve the scout, and is it taking runs right now. */
export function probeCapacity(options: Options = {}): Promise<EngineResult<Health>> {
  return call("/api/health", { ...options }, parseHealth);
}

/**
 * `POST /api/public/runs` with the website only — the engine fixes every other option. On success
 * the delete token is kept in this browser before the caller sees the answer, so a visitor who
 * navigates away at once can still delete the scout later.
 */
export async function readBrief(website: string, brief: PublicBrief = {}, options: Options = {}): Promise<EngineResult<BriefReadback>> {
  return call("/api/public/brief", { ...writeInit("POST", { website, ...brief }), ...options }, parseBriefReadback);
}

export async function startRun(website: string, brief: PublicBrief = {}, options: Options = {}): Promise<EngineResult<StartedRun>> {
  return keepStarted(await call("/api/public/runs", { ...writeInit("POST", { website, ...brief }), ...options }, parseStarted));
}

function keepStarted(res: EngineResult<StartedRun>): EngineResult<StartedRun> {
  if (res.ok) {
    rememberDeleteToken(res.data.id, res.data.delete_token);
    startedHere = res.data.id;
  }
  return res;
}

/**
 * "Scout again": new companies for the same website. Only the website and the earlier scout's token are
 * sent; the engine reads for itself what that scout showed, what it was told to leave out and how its
 * companies were marked, and does so only for the holder of its delete token. Without one the call is
 * not made (`no_delete_token`).
 */
export async function scoutAgain(website: string, basedOn: ScoutId, options: Options = {}): Promise<EngineResult<StartedRun>> {
  const token = readDeleteToken(basedOn);
  if (token === null) return failure(0, "no_delete_token");
  const init = writeInit("POST", { website, based_on: basedOn }, { [DELETE_HEADER]: token });
  return keepStarted(await call("/api/public/runs", { ...init, ...options }, parseStarted));
}

/**
 * The owner's mark on one company of their scout, "clear" to take it back. Closed words only, sent with
 * the delete token, and remembered here once the engine has it.
 */
export async function markLead(
  id: ScoutId,
  lead: string,
  mark: MarkKind | "clear",
  reason: NotFitReason | "" = "",
  options: Options = {},
): Promise<EngineResult<true>> {
  const token = readDeleteToken(id);
  if (token === null) return failure(0, "no_delete_token");
  const body = mark === "bad_fit" && reason ? { mark, reason } : { mark };
  const init = writeInit("POST", body, { [DELETE_HEADER]: token });
  const res = await call(`${runPath(id)}/leads/${encodeURIComponent(lead)}/feedback`, { ...init, ...options }, () => true as const);
  if (res.ok) rememberMark(id, lead, mark === "clear" ? null : { mark, reason: mark === "bad_fit" ? reason : "" });
  return res;
}

export function getRun(id: ScoutId, options: Options = {}): Promise<EngineResult<PublicRun>> {
  return call(runPath(id), { ...options }, parseRun);
}

export function getSources(
  id: ScoutId,
  { lane, after = 0, limit = 200 }: { lane?: Lane; after?: number; limit?: number } = {},
  options: Options = {},
): Promise<EngineResult<SourcesPage>> {
  const query = new URLSearchParams({
    after: String(Math.max(0, Math.floor(after))),
    limit: String(Math.min(200, Math.max(1, Math.floor(limit)))),
  });
  if (lane) query.set("lane", lane);
  return call(`${runPath(id)}/sources?${query.toString()}`, { ...options }, parseSources);
}

/**
 * A download's address, or null when the engine is not configured. Link it with `target="_blank"
 * rel="noopener noreferrer"`, never by relying on `download`: browsers ignore that attribute on a
 * cross-origin link, and the engine's `Content-Disposition: attachment` is what makes it a file.
 */
export function exportUrl(id: ScoutId, fmt: ExportFormat): string | null {
  return ENGINE_URL ? `${ENGINE_URL}${runPath(id)}/export/${fmt}` : null;
}

/**
 * `DELETE`, with the token this browser was given when it started the scout — without one the call
 * is not made (`no_delete_token`). Afterwards every route for the scout answers 404, and so does a
 * wrong or stale token: either way the stored token opens nothing any more and is dropped.
 */
export async function deleteRun(id: ScoutId, options: Options = {}): Promise<EngineResult<true>> {
  const token = readDeleteToken(id);
  if (token === null) return failure(0, "no_delete_token");
  const res = await call(runPath(id), { ...writeInit("DELETE", undefined, { [DELETE_HEADER]: token }), ...options }, () => true as const);
  if (res.ok || (res.status === 404 && res.code !== "not_public")) forgetDeleteToken(id);
  return res;
}

// ── the live ledger ──────────────────────────────────────────────────────────

export type EventHandlers = {
  onEvent: (event: LedgerEvent) => void;
  /** The stream's `event: end`: the run reached a terminal status, or no longer exists ("gone"). */
  onEnd: (status: EndStatus) => void;
  onConnection?: (state: Connection) => void;
};

const END_STATUSES: readonly EndStatus[] = ["done", "failed", "cancelled", "interrupted", "gone"];

/**
 * Backoff before a stream is reopened by hand: 2 s doubling to 30 s, each wait drawn at random from
 * its upper half so that tabs cut off by the same outage do not all come back in the same second.
 */
const REOPEN_MIN_MS = 2_000;
const REOPEN_MAX_MS = 30_000;
/**
 * Errors in a row, with no `open` between them, after which the browser's own reconnects are
 * stopped. The routine end of a response costs one error and is followed by an `open`; an outage
 * keeps the stream CONNECTING and the browser retrying every second, from every open tab, forever.
 */
const MAX_ERRORS_IN_A_ROW = 3;
/**
 * The engine ends every response after ~15 s and the browser reconnects about a second later —
 * routine, not news. Only a reconnect still pending after this long is reported as "retrying", so
 * the page does not flicker every 15 s.
 */
const STALE_AFTER_MS = 5_000;

/**
 * The run's ledger over the native EventSource (no credentials).
 *
 * The engine closes each response after ~15 s WITHOUT an `end` frame; the browser reconnects on its
 * own and resends Last-Event-ID, so nothing is replayed twice. After `end` the stream is closed here
 * — otherwise the browser would reconnect forever. When the browser abandons a stream (readyState
 * CLOSED after an error), or its own reconnects fail MAX_ERRORS_IN_A_ROW times without an `open`, a
 * new one is opened with `?after=<last seq>`, backing off with jitter, until `close()`.
 */
export function openEvents(id: ScoutId, handlers: EventHandlers, { after = 0 }: { after?: number } = {}): { close(): void } {
  if (!ENGINE_URL || typeof EventSource === "undefined") {
    handlers.onConnection?.("closed");
    return { close() {} };
  }

  let lastSeq = after;
  let source: EventSource | null = null;
  let reopenTimer: ReturnType<typeof setTimeout> | undefined;
  let staleTimer: ReturnType<typeof setTimeout> | undefined;
  let backoff = REOPEN_MIN_MS;
  /** Since the last `open`, across reopens: after an outage every failed attempt backs off at once. */
  let errorsInARow = 0;
  let stopped = false;

  const stop = () => {
    stopped = true;
    clearTimeout(reopenTimer);
    clearTimeout(staleTimer);
    source?.close();
    source = null;
  };

  const open = () => {
    handlers.onConnection?.("connecting");
    let es: EventSource;
    try {
      es = new EventSource(`${ENGINE_URL}${runPath(id)}/events?after=${lastSeq}`);
    } catch {
      // an address the browser will not open (ENGINE_URL passed the parse in live.ts, so this is
      // rare): say the stream is closed rather than throw into React
      stop();
      handlers.onConnection?.("closed");
      return;
    }
    source = es;

    es.onopen = () => {
      backoff = REOPEN_MIN_MS;
      errorsInARow = 0;
      clearTimeout(staleTimer);
      staleTimer = undefined;
      handlers.onConnection?.("open");
    };
    es.onmessage = (e: MessageEvent<string>) => {
      const event = parseLedgerEvent(e.data);
      if (!event) return;
      lastSeq = Math.max(lastSeq, event.seq);
      handlers.onEvent(event);
    };
    es.addEventListener("end", (e) => {
      let status: EndStatus;
      try {
        const body: unknown = JSON.parse((e as MessageEvent<string>).data);
        const said = isRecord(body) ? body.status : undefined;
        status = END_STATUSES.find((s) => s === said) ?? "failed";
      } catch {
        status = "failed";
      }
      stop();
      handlers.onConnection?.("closed");
      handlers.onEnd(status);
    });
    es.onerror = () => {
      // a stream already given up (closed here, a new one pending or open) has nothing more to say
      if (stopped || es !== source) return;
      errorsInARow += 1;
      if (es.readyState === EventSource.CLOSED || errorsInARow >= MAX_ERRORS_IN_A_ROW) {
        // the browser gave this stream up, or keeps failing to get it back: stop its retries and
        // open a new one after the backoff
        es.close();
        source = null;
        clearTimeout(staleTimer);
        staleTimer = undefined;
        handlers.onConnection?.("retrying");
        const wait = backoff * (0.5 + Math.random() / 2);
        backoff = Math.min(REOPEN_MAX_MS, backoff * 2);
        clearTimeout(reopenTimer);
        reopenTimer = setTimeout(() => {
          if (!stopped) open();
        }, wait);
      } else if (staleTimer === undefined) {
        // the routine reconnect: say so only if it has not come back in a few seconds
        staleTimer = setTimeout(() => {
          staleTimer = undefined;
          if (!stopped) handlers.onConnection?.("retrying");
        }, STALE_AFTER_MS);
      }
    };
  };

  open();
  return {
    close() {
      if (stopped) return;
      stop();
      handlers.onConnection?.("closed");
    },
  };
}
