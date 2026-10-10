import { useCallback, useEffect, useReducer, useRef } from "react";

import { forgetDeleteToken, getRun, openEvents } from "./engineClient";
import { initialScoutState, scoutReducer, type ScoutState } from "./scoutReducer";
import { TERMINAL_STATUSES, type ScoutId } from "./types";

/** Events after which the run's substance has changed: fetch a fresh snapshot. */
const REFETCH_KINDS = new Set(["lead", "rejected", "model", "strategy", "plan", "done", "error"]);
/** Coalesces a burst of leads into one snapshot request. */
const DEBOUNCE_MS = 600;
/**
 * The fallback when the stream is quiet or down: a live run is re-read at least this often — and
 * so is an ended one until its terminal snapshot has landed.
 */
const POLL_MS = 6_000;
/** Failed snapshot reads in a row after which the page says it cannot reach the scout. */
const MISSES_BEFORE_SAYING_SO = 3;

export type ScoutRun = {
  state: ScoutState;
  /** Fetch a snapshot now (coalesced with one already in flight). */
  refresh: () => void;
  /** The run was deleted from this page: stop listening and show it as gone. */
  forget: () => void;
};

/**
 * One public run, live: its ledger over SSE, a snapshot on open, a debounced snapshot after every
 * event that changes the substance, a final snapshot on `end`, and a slow poll that pauses in a
 * hidden tab — while live, and after `end` until a snapshot with a terminal status has landed.
 * A 404 means the run was deleted or has expired (every public 404 has one shape; the hook never
 * asks why); an engine not serving the public scout stops the stream; a 429 is waited out for as
 * long as its Retry-After asks. Everything is torn down on unmount.
 *
 * Mount it under a `key={id}`: the state belongs to one run.
 */
export function useScoutRun(id: ScoutId): ScoutRun {
  const [state, dispatch] = useReducer(scoutReducer, initialScoutState);
  const loadRef = useRef<() => void>(() => {});
  const eventsRef = useRef<{ close(): void } | null>(null);

  useEffect(() => {
    let disposed = false;
    let inFlight = false;
    let again = false;
    // a 429 (public reads are rate-limited per address): no read until its Retry-After has passed
    let held = false;
    // snapshot reads in a row that failed for a reason other than gone/refused/rate-limited: an engine that answers
    // 200 with a body that is not a run (or a 5xx) while the stream looks fine would leave the page on "Opening…"
    let misses = 0;
    let release: ReturnType<typeof setTimeout> | undefined;
    let debounce: ReturnType<typeof setTimeout> | undefined;
    const controller = new AbortController();

    dispatch({ type: "STARTED", runId: id });

    const gone = () => {
      // the token opens nothing any more: nor does this browser's delete token for it
      forgetDeleteToken(id);
      dispatch({ type: "GONE" });
    };

    const load = async (): Promise<void> => {
      if (disposed || held) return;
      if (inFlight) {
        again = true;
        return;
      }
      inFlight = true;
      const res = await getRun(id, { signal: controller.signal });
      inFlight = false;
      if (disposed) return;
      if (res.ok) {
        misses = 0;
        dispatch({ type: "SNAPSHOT", run: res.data });
      }
      // an engine that is not in public mode answers 404 "not_public" for every run: not connected, not deleted
      else if (res.code === "not_configured" || res.code === "not_public")
        dispatch({ type: "REFUSED", code: "not_configured", message: res.message });
      else if (res.status === 404) gone();
      else if (res.status === 429) {
        held = true;
        clearTimeout(release);
        // engineClient gives every 429 a Retry-After, the engine's own or its 60 s default
        release = setTimeout(() => {
          held = false;
        }, (res.retryAfter ?? 0) * 1000);
      }
      // anything else is transient: the next event or poll asks again (after `end`, the poll alone); three in a row
      // say so rather than wait in silence
      else if (++misses >= MISSES_BEFORE_SAYING_SO) dispatch({ type: "CONNECTION", state: "retrying" });
      if (again) {
        again = false;
        void load();
      }
    };
    const soon = () => {
      clearTimeout(debounce);
      debounce = setTimeout(() => void load(), DEBOUNCE_MS);
    };

    const events = openEvents(id, {
      onEvent: (event) => {
        if (disposed) return;
        dispatch({ type: "EVENT", event });
        if (REFETCH_KINDS.has(event.kind)) soon();
      },
      onEnd: (status) => {
        if (disposed) return;
        clearTimeout(debounce);
        if (status === "gone") {
          gone();
          return;
        }
        dispatch({ type: "END", status });
        void load();
      },
      onConnection: (connection) => {
        if (!disposed) dispatch({ type: "CONNECTION", state: connection });
      },
    });
    eventsRef.current = events;
    loadRef.current = () => void load();
    void load();

    return () => {
      disposed = true;
      clearTimeout(debounce);
      clearTimeout(release);
      controller.abort();
      events.close();
      eventsRef.current = null;
      loadRef.current = () => {};
    };
  }, [id]);

  // a run that no longer exists, or an engine not serving the public scout (every
  // attempt a 404, reopened with backoff for as long as the tab stays open), has nothing to stream
  const stopStream = state.phase === "gone" || state.phase === "refused";
  useEffect(() => {
    if (stopStream) eventsRef.current?.close();
  }, [stopStream]);

  // After `end` the stream is closed and no event will come, so the one read `end` asks for is
  // not the last word: a blip, a 502 or a 429 would leave the page on the snapshot taken
  // before the deliver stage — no approach, no routing, no ranks, no gap report. Keep polling
  // until a snapshot whose own status is terminal is in hand.
  const settled = state.phase === "done" || state.phase === "failed";
  const finalLanded = state.run !== null && TERMINAL_STATUSES.includes(state.run.status);
  const polling = state.phase === "live" || (settled && !finalLanded);
  useEffect(() => {
    if (!polling) return;
    const readIfVisible = () => {
      if (!document.hidden) loadRef.current();
    };
    const timer = setInterval(readIfVisible, POLL_MS);
    // back in view after a while: catch up at once instead of waiting for the next tick
    document.addEventListener("visibilitychange", readIfVisible);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", readIfVisible);
    };
  }, [polling]);

  const refresh = useCallback(() => loadRef.current(), []);
  const forget = useCallback(() => dispatch({ type: "GONE" }), []);

  return { state, refresh, forget };
}
