/**
 * The reconnecting stream of one chat turn, with the browser's `EventSource` and the timers handed
 * in, so the policy is unit-tested without a browser. `chatClient.ts` supplies the real ones. The
 * policy is `engineClient.openEvents`' (reopen 2 s doubling to 30 s with jitter, 3 errors in a row,
 * stale after 5 s, close on `end`; duplicate constants live in `flags.ts` and fold into a shared
 * helper once the security session's edits to `engineClient.ts` land) plus what a turn needs:
 * frames at or below the last `seq` are dropped, a repeated `end` is ignored, and the turn gives
 * up after 3 hand reopens that never reached `open`, or after the client's wall clock (120 s).
 */
import type { EndStatus, Frame } from "./types.ts";
import { MAX_ERRORS_IN_A_ROW, MAX_REOPENS, REOPEN_MAX_MS, REOPEN_MIN_MS, STALE_AFTER_MS, TURN_DEADLINE_MS } from "./flags.ts";
import { parseEnd, parseFrame } from "./chatWire.ts";

export type StreamState = "connecting" | "open" | "retrying" | "closed";

/** The slice of the browser's event stream this needs. */
export type LiveSource = {
  readyState: number;
  onopen: (() => void) | null;
  onmessage: ((e: { data: string }) => void) | null;
  onerror: (() => void) | null;
  addEventListener(type: "end", listener: (e: { data: string }) => void): void;
  close(): void;
};
export type StreamEnv = {
  url(after: number): string;
  open(url: string): LiveSource;
  setTimer(fn: () => void, ms: number): unknown;
  clearTimer(handle: unknown): void;
  random(): number;
};
export type StreamHandlers = {
  onFrame(frame: Frame): void;
  onEnd(status: EndStatus): void;
  onConnection?(state: StreamState): void;
  /** The turn cannot continue: reopens failed, the wall clock ran out, or no stream could be opened. Without it, `onEnd("failed")`. */
  onGiveUp?(reason: GiveUp): void;
};
export type GiveUp = "reopens" | "deadline" | "unavailable";

/** One place that says a turn is over for a reason of the stream's own. */
export function giveUpOf(handlers: StreamHandlers, reason: GiveUp): void {
  if (handlers.onGiveUp) handlers.onGiveUp(reason);
  else handlers.onEnd("failed");
}

/** The events address of one turn, or null for a handle that is not 32 lowercase hex, a cursor that is not a whole number from 0, or no engine. */
export function turnEventsUrl(base: string, turn: string, after: number): string | null {
  if (base === "" || !/^[0-9a-f]{32}$/.test(turn) || !Number.isSafeInteger(after) || after < 0) return null;
  return `${base}/api/public/chat/${turn}/events?after=${after}`;
}

/** `EventSource.CLOSED`. */
const CLOSED = 2;

/** One turn's stream state, shared by the small handlers below (each at most 20 decision points). */
type Stream = {
  env: StreamEnv;
  handlers: StreamHandlers;
  lastSeq: number;
  source: LiveSource | null;
  reopenTimer: unknown;
  staleTimer: unknown;
  deadline: unknown;
  backoff: number;
  errorsInARow: number;
  abandoned: number;
  stopped: boolean;
};

function stop(st: Stream): void {
  st.stopped = true;
  st.env.clearTimer(st.reopenTimer);
  st.env.clearTimer(st.staleTimer);
  st.env.clearTimer(st.deadline);
  st.source?.close();
  st.source = null;
}

function giveUp(st: Stream, reason: GiveUp): void {
  if (st.stopped) return;
  stop(st);
  st.handlers.onConnection?.("closed");
  giveUpOf(st.handlers, reason);
}

function clearStale(st: Stream): void {
  st.env.clearTimer(st.staleTimer);
  st.staleTimer = undefined;
}

function onOpen(st: Stream): void {
  if (st.stopped) return;
  st.backoff = REOPEN_MIN_MS;
  st.errorsInARow = 0;
  st.abandoned = 0;
  clearStale(st);
  st.handlers.onConnection?.("open");
}

/**
 * Any `seq` above the last one is delivered, even across a gap: the engine's stream is ordered per
 * connection and a resume asks for `after=lastSeq`, so a skipped `seq` is never replayed.
 */
function onMessage(st: Stream, data: string): void {
  if (st.stopped) return;
  const frame = parseFrame(data);
  if (frame === null || frame.seq <= st.lastSeq) return;
  st.lastSeq = frame.seq;
  st.handlers.onFrame(frame);
}

function onEnd(st: Stream, data: string): void {
  if (st.stopped) return;
  const status = parseEnd(data);
  stop(st);
  st.handlers.onConnection?.("closed");
  st.handlers.onEnd(status);
}

function scheduleReopen(st: Stream): void {
  st.handlers.onConnection?.("retrying");
  const wait = st.backoff * (0.5 + st.env.random() / 2);
  st.backoff = Math.min(REOPEN_MAX_MS, st.backoff * 2);
  st.env.clearTimer(st.reopenTimer);
  st.reopenTimer = st.env.setTimer(() => {
    if (!st.stopped) open(st);
  }, wait);
}

/** The browser gave this stream up, or keeps failing to get it back: stop its retries, reopen by hand or give up. */
function abandon(st: Stream, es: LiveSource): void {
  es.close();
  st.source = null;
  clearStale(st);
  st.abandoned += 1;
  if (st.abandoned > MAX_REOPENS) giveUp(st, "reopens");
  else scheduleReopen(st);
}

/** The routine reconnect: say "retrying" only if it has not come back in a few seconds. */
function armStale(st: Stream): void {
  if (st.staleTimer !== undefined) return;
  st.staleTimer = st.env.setTimer(() => {
    st.staleTimer = undefined;
    if (!st.stopped) st.handlers.onConnection?.("retrying");
  }, STALE_AFTER_MS);
}

function onError(st: Stream, es: LiveSource): void {
  if (st.stopped || es !== st.source) return;
  st.errorsInARow += 1;
  if (es.readyState === CLOSED || st.errorsInARow >= MAX_ERRORS_IN_A_ROW) abandon(st, es);
  else armStale(st);
}

function open(st: Stream): void {
  st.handlers.onConnection?.("connecting");
  let es: LiveSource;
  try {
    es = st.env.open(st.env.url(st.lastSeq));
  } catch {
    giveUp(st, "unavailable");
    return;
  }
  st.source = es;
  es.onopen = () => onOpen(st);
  es.onmessage = (e) => onMessage(st, e.data);
  es.addEventListener("end", (e) => onEnd(st, e.data));
  es.onerror = () => onError(st, es);
}

export function runTurnStream(env: StreamEnv, handlers: StreamHandlers, after = 0): { close(): void } {
  const st: Stream = {
    env, handlers, lastSeq: after, source: null, reopenTimer: undefined, staleTimer: undefined, deadline: undefined,
    backoff: REOPEN_MIN_MS, errorsInARow: 0, abandoned: 0, stopped: false,
  };
  st.deadline = env.setTimer(() => giveUp(st, "deadline"), TURN_DEADLINE_MS);
  open(st);
  return {
    close() {
      if (st.stopped) return;
      stop(st);
      handlers.onConnection?.("closed");
    },
  };
}
