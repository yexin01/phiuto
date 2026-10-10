"use client";

import { useCallback, useEffect, useRef, type Dispatch, type RefObject } from "react";

import { assembleBody, buildHistory, classifyFailure, langHint, newTurnId, openTurnEvents, postTurn } from "./chatClient.ts";
import type { DockEvent, Message } from "./machine.ts";
import type { StreamHandlers } from "./turnStream.ts";

/** One turn in flight: its POST's abort switch and, once accepted, its event stream. */
type LiveTurn = { abort: AbortController; events: { close(): void } | null };
/** The last send that may be retried with the same turn id. */
type Retry = { text: string; id: string; at: number };
type Posted = Awaited<ReturnType<typeof postTurn>>;

/** A Retry of the same text within this window reuses the turn id (spec 12, contract Q16). */
const RETRY_WINDOW_MS = 60_000;

export type TurnOptions = {
  dispatch: Dispatch<DockEvent>;
  messages: readonly Message[];
  /** The scout the next turn is bound to, or null. */
  bound: string | null;
  /** The dock's clock (the shell that reads Date.now is the dock). */
  now(): number;
  /** A bound turn came back 404: that scout is gone, the dock turns the chip off for it. */
  onScoutGone(scout: string): void;
  /** The composer, where Stop leaves the visitor's focus. */
  input: RefObject<HTMLTextAreaElement | null>;
};

/** Everything one turn's callbacks need; `isLive` is the guard every one of them checks first. */
type Flight = {
  turn: LiveTurn;
  text: string;
  id: string;
  bound: string | null;
  dispatch: Dispatch<DockEvent>;
  isLive(): boolean;
  finish(): void;
  setRetry(retry: Retry | null): void;
  now(): number;
  onScoutGone(scout: string): void;
};

function streamHandlers(f: Flight): StreamHandlers {
  return {
    onFrame: (frame) => {
      if (f.isLive()) f.dispatch({ type: "frame", frame });
    },
    onEnd: (status) => {
      if (!f.isLive()) return;
      f.dispatch({ type: "end", status });
      f.finish();
    },
    onConnection: (c) => {
      if (!f.isLive()) return;
      if (c === "retrying") f.dispatch({ type: "stale" });
      else if (c === "open") f.dispatch({ type: "reconnected" });
    },
    // the stream gave up (its reopens failed, the turn's wall clock ran out, or none could be opened): the assistant could
    // not be reached, the message goes back to the composer, and a Retry within 60 s reuses this accepted turn's id
    onGiveUp: () => {
      if (!f.isLive()) return;
      f.setRetry({ text: f.text, id: f.id, at: f.now() });
      f.dispatch({ type: "give_up" });
      f.finish();
    },
  };
}

function onPosted(f: Flight, res: Posted): void {
  if (f.turn.abort.signal.aborted || !f.isLive()) return f.finish();
  f.setRetry(!res.ok && res.code === "network" ? { text: f.text, id: f.id, at: f.now() } : null);
  if (!res.ok) {
    f.dispatch({ type: "post_failed", failure: classifyFailure(res, f.bound !== null) });
    if (res.code === "not_found" && f.bound !== null) f.onScoutGone(f.bound); // the scout is gone: ask again without it
    return f.finish();
  }
  f.dispatch({ type: "accepted", turn: res.data.turn, leftToday: res.data.left_today });
  f.turn.events = openTurnEvents(res.data.turn, streamHandlers(f));
}

/**
 * The ONLY place a body is built is fe0a's assembleBody, from the transcript as it stands BEFORE this message is dispatched;
 * a message it refuses (empty, over-long, a malformed scout) is never sent. A retry of the same text within 60 s reuses its
 * turn id, so a send the server already accepted is not charged twice (spec 12, contract Q16).
 */
function bodyFor(text: string, last: Retry | null, at: number, messages: readonly Message[], bound: string | null): ReturnType<typeof assembleBody> {
  const again = last !== null && last.text === text && at - last.at < RETRY_WINDOW_MS ? last.id : null;
  return assembleBody({
    message: text,
    history: buildHistory(messages, bound),
    bound,
    screen: {},
    actions: [],
    lang: langHint(),
    turnId: again ?? newTurnId(),
  });
}

function retire(turn: LiveTurn | null): void {
  turn?.abort.abort();
  turn?.events?.close();
}

/**
 * The dock's one turn in flight: `send` builds the body, posts it and follows its stream; `stop` retires it. Single flight,
 * and every callback of a turn acts only while it is still the live one (a Stop, a newer turn or an unmount retires it).
 */
export function useTurn({ dispatch, messages, bound, now, onScoutGone, input }: TurnOptions): { send(raw: string): void; stop(): void } {
  const retry = useRef<Retry | null>(null);
  const history = useRef(messages);
  const live = useRef<LiveTurn | null>(null);
  const inFlight = useRef(false);
  const counter = useRef(0);

  useEffect(() => {
    history.current = messages;
  });

  useEffect(
    () => () => {
      retire(live.current);
      live.current = null;
    },
    [],
  );

  const send = useCallback(
    (raw: string) => {
      const text = raw.trim();
      if (text === "" || inFlight.current) return;
      const built = bodyFor(text, retry.current, now(), history.current, bound);
      if (!built.ok) return;
      // the previous turn's request and stream end here, before anything of the new turn starts: nothing of it can land later
      retire(live.current);
      inFlight.current = true;
      const turn: LiveTurn = { abort: new AbortController(), events: null };
      live.current = turn;
      counter.current += 1;
      dispatch({ type: "send", id: `m${counter.current}`, text, scoutTag: bound });
      const isLive = () => live.current === turn;
      const finish = () => {
        if (!isLive()) return;
        inFlight.current = false;
        turn.events = null;
      };
      const setRetry = (r: Retry | null) => {
        retry.current = r;
      };
      const flight: Flight = { turn, text, id: built.body.turn_id, bound, dispatch, isLive, finish, setRetry, now, onScoutGone };
      void postTurn(built.body, { signal: turn.abort.signal }).then((res) => onPosted(flight, res));
    },
    [bound, dispatch, now, onScoutGone],
  );

  const stop = useCallback(() => {
    const turn = live.current;
    if (turn === null) return;
    retire(turn);
    live.current = null;
    inFlight.current = false;
    dispatch({ type: "stop" });
    requestAnimationFrame(() => input.current?.focus()); // the Stop button is gone: keep the visitor's place
  }, [dispatch, input]);

  return { send, stop };
}
