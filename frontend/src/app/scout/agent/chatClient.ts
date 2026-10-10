/**
 * The chat transport: the one module besides `engineClient.ts` that may use its primitives and the
 * only one that opens the chat stream (`tools/checks/check-engine-door.mjs` enforces both). It is
 * a shell: the body, frame and failure logic is in `chatWire.ts` and the reconnect policy in
 * `turnStream.ts`, both pure and unit-tested. Nothing is stored: no storage API, no cookie.
 *
 *   POST /api/public/chat              202 {turn, mode, left_today, chat_open}
 *   GET  /api/public/chat/{turn}/events?after=N   default `message` events with a JSON `kind`,
 *                                      plus the named `end` event; one EventSource per turn
 */
import { call, writeInit } from "../engineClient";
import type { EngineResult } from "../engineClient";
import { ENGINE_URL } from "../live";
import type { Accepted } from "./types.ts";
import { langOf, parseAccepted } from "./chatWire.ts";
import type { ChatBody } from "./chatWire.ts";
import { giveUpOf, runTurnStream, turnEventsUrl } from "./turnStream.ts";
import type { LiveSource, StreamHandlers } from "./turnStream.ts";

export { buildHistory, flattenAnswer, assembleBody, newTurnId, classifyFailure } from "./chatWire.ts";
export type { ChatBody, HistoryMessage, TurnBody, TurnFailure } from "./chatWire.ts";

/** `navigator.language` as the request's hint ("sv", "en" or ""): the one place under `agent/` that reads `navigator`. */
export function langHint(): "sv" | "en" | "" {
  return langOf(typeof navigator === "undefined" ? undefined : navigator.language);
}

/**
 * Sends one turn. `call` supplies the 15 s deadline, `cors` without credentials, `cleanWire`, and
 * the failure shape (`status`, `code`, the server's `detail` as `message`, `retryAfter`). A 202
 * missing `turn` or `mode` is `bad_response`; any other missing or extra key is fine.
 */
export function postTurn(body: ChatBody, { signal }: { signal?: AbortSignal } = {}): Promise<EngineResult<Accepted>> {
  return call("/api/public/chat", { ...writeInit("POST", body), ...(signal === undefined ? {} : { signal }) }, parseAccepted);
}

/** `EventSource` as the slice `LiveSource` names: handlers are forwarded and the event objects narrowed to what is read. */
function adapt(es: EventSource): LiveSource {
  const live: LiveSource = {
    get readyState() {
      return es.readyState;
    },
    onopen: null,
    onmessage: null,
    onerror: null,
    addEventListener: (_type, listener) => es.addEventListener("end", (e) => listener({ data: e instanceof MessageEvent ? String(e.data) : "" })),
    close: () => es.close(),
  };
  es.onopen = () => live.onopen?.();
  es.onmessage = (e) => live.onmessage?.({ data: String(e.data) });
  es.onerror = () => live.onerror?.();
  return live;
}

/**
 * The turn's ledger over the native EventSource (GET, no credentials). Stop closes it and never
 * reopens it. With no engine, no `EventSource` or a malformed handle, it reports `unavailable`.
 */
export function openTurnEvents(turn: string, handlers: StreamHandlers, { after = 0 }: { after?: number } = {}): { close(): void } {
  const first = turnEventsUrl(ENGINE_URL, turn, after);
  if (first === null || typeof EventSource === "undefined") {
    handlers.onConnection?.("closed");
    giveUpOf(handlers, "unavailable");
    return { close() {} };
  }
  return runTurnStream(
    {
      url: (seq) => turnEventsUrl(ENGINE_URL, turn, seq) ?? first,
      open: (url) => adapt(new EventSource(url)),
      setTimer: (fn, ms) => setTimeout(fn, ms),
      // the handle is whatever `setTimer` returned, which is a `setTimeout` handle here; the policy only passes it back
      clearTimer: (handle) => clearTimeout(handle as ReturnType<typeof setTimeout>),
      random: () => Math.random(),
    },
    handlers,
    after,
  );
}
