"use client";

import {
  useCallback,
  useEffect,
  useId,
  useLayoutEffect,
  useReducer,
  useRef,
  useState,
  type CSSProperties,
  type Dispatch,
  type FocusEvent,
  type KeyboardEvent,
  type RefObject,
} from "react";

import { buttonClass, formatDuration, useInterval } from "../ui";
import { Composer } from "./Composer";
import { AI_LABEL, CHIP_OFF, CHIP_ON, COPY, leftTodayText } from "./copy.ts";
import { DOCK_ID, chipIsOn, type ChipState, type DockProps, type DockSignal } from "./dockShared.ts";
import { LABELS, explain } from "./labels.ts";
import { INITIAL_STATE, reduce, type DockEvent, type DockState, type Message } from "./machine.ts";
import { useScoutRoute } from "./scoutId";
import { StepCard } from "./StepCard";
import { Transcript } from "./Transcript";
import { useTurn } from "./useTurn.ts";

/** Rendered as an attribute so the string survives tree-shaking: the S17 test looks for it in the scripts a page requests. */
export const DOCK_MARKER = "agent-dock-chunk";

const HEAD: CSSProperties = {
  display: "flex",
  alignItems: "center",
  justifyContent: "space-between",
  gap: "var(--space-2)",
  padding: "0 var(--space-3)",
  minHeight: 48,
  borderBottom: "1px solid var(--color-divider)",
};
const TITLE: CSSProperties = { margin: 0, fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", fontWeight: 650 };
const BODY: CSSProperties = { flex: "1 1 auto", minHeight: 0, overflowY: "auto", padding: "var(--space-3)", display: "grid", gap: "var(--space-3)", alignContent: "start" };
const LINE: CSSProperties = { margin: 0, fontFamily: "var(--font-sans)", fontSize: "var(--text-note)", lineHeight: 1.5, color: "var(--color-ink-2)" };
const NOTE: CSSProperties = { ...LINE, color: "var(--color-graphite)" };

/** The dock's clock: this shell is the one that reads it (the retry window); useTurn takes it as a parameter. */
const clock = (): number => Date.now();

/**
 * The largest count the dock shows. The wire keeps any non-negative safe integer (a limit frame's `left_today`); what a
 * visitor reads is a lower bound, so a count above this shows as this one (still true), and anything below 0 shows as 0.
 */
const LEFT_SHOWN_MAX = 99;
const shownLeft = (n: number): number => (Number.isFinite(n) ? Math.min(LEFT_SHOWN_MAX, Math.max(0, Math.floor(n))) : 0);

function working(state: DockState): boolean {
  return state.phase === "working" || state.phase === "reconnecting";
}

/**
 * The failed phase's, refused phase's and limited phase's one steady sentence, from the server's detail when it sent one.
 * fe0a's machine keeps a refusal in `refusal` ({ code, text }), a limit in `limit` ({ leftToday, retryAfterS }) and a failed
 * POST in `failure` (a `TurnFailure`: its `text` is already the sentence to show); a limited phase reached by a 429 carries
 * the failure too, a limited phase reached by a `limit` frame does not, and then the count line is the sentence.
 */
function said(state: DockState): string {
  if (state.phase === "refused") return state.refusal === null ? COPY.unknownCode : explain(state.refusal.code, state.refusal.text).text;
  if (state.phase === "limited") {
    const detail = state.failure === null ? "" : state.failure.text.trim();
    const left = state.limit === null ? state.leftToday : state.limit.leftToday;
    return detail !== "" ? detail : left !== null ? leftTodayText(shownLeft(left)) : COPY.unknownCode;
  }
  return state.failure === null ? "" : explain(state.failure.code, state.failure.text).text;
}

function statusLine(state: DockState): string {
  switch (state.phase) {
    case "working":
      return state.working ? LABELS.phases[state.working] : LABELS.working;
    case "reconnecting":
      return LABELS.reconnecting;
    case "answer":
      return LABELS.answerReady;
    case "stopped":
      return COPY.stopped;
    case "refused":
    case "limited":
      return said(state);
    default:
      return "";
  }
}

/** The limit's sentence with a countdown beside it that no screen reader reads; at zero the dock is ready again. */
function LimitNote({ text, seconds, onOver }: { text: string; seconds: number | null; onOver(): void }) {
  const [deadline] = useState(() => (seconds === null ? 0 : Date.now() + seconds * 1000));
  const [now, setNow] = useState(() => Date.now());
  useInterval(() => setNow(Date.now()), seconds === null ? null : 1000);
  const left = seconds === null ? null : Math.max(0, Math.ceil((deadline - now) / 1000));
  // a count with no countdown (a `limit` frame without retry_after_s, the backend's budget stop) ends the limited phase at once;
  // a countdown ends it at zero
  useEffect(() => {
    if (seconds === null || left === 0) onOver();
  }, [seconds, left, onOver]);
  return (
    <>
      <span>{text}</span>
      {left === null || left === 0 ? null : (
        <span aria-hidden="true" data-agent-countdown style={{ color: "var(--color-graphite)" }}>
          {" "}
          {formatDuration(left)}
        </span>
      )}
    </>
  );
}

function Intro({ run, onPick }: { run: boolean; onPick(text: string): void }) {
  const starters = run ? COPY.starters.run : COPY.starters.front;
  return (
    <section data-agent-empty style={{ display: "grid", gap: "var(--space-3)" }}>
      <p data-agent-disclosure style={{ ...LINE, color: "var(--color-text)", fontWeight: 650 }}>
        {COPY.disclosure}
      </p>
      <p style={LINE}>{COPY.capability}</p>
      <p style={LINE}>{COPY.scope}</p>
      <p style={LINE}>{COPY.data}</p>
      <ul role="list" aria-label={LABELS.startersLabel} style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gap: "var(--space-2)" }}>
        {starters.map((text) => (
          <li key={text}>
            <button
              type="button"
              className="chip"
              data-agent-starter
              onClick={() => onPick(text)}
              style={{ minHeight: 44, height: "auto", padding: "var(--space-2) var(--space-3)", whiteSpace: "normal", textAlign: "left" }}
            >
              {text}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

function DockHead({ onClose }: { onClose(): void }) {
  return (
    <div style={HEAD}>
      <p data-agent-title style={TITLE}>
        {AI_LABEL}
      </p>
      <button type="button" data-agent-close className={buttonClass("quiet")} onClick={onClose}>
        {LABELS.close}
      </button>
    </div>
  );
}

/** "About this scout": shown only on a run whose link holds a scout; the held-back line once earlier answers are left out. */
function ScoutChip({ on, heldBack, onToggle }: { on: boolean; heldBack: boolean; onToggle(): void }) {
  const chipNote = useId();
  return (
    <div style={{ display: "grid", gap: "var(--space-2)" }}>
      <button type="button" data-agent-chip className={buttonClass("outline")} aria-describedby={chipNote} onClick={onToggle} style={{ justifySelf: "start" }}>
        {on ? CHIP_ON : CHIP_OFF}
      </button>
      <p id={chipNote} data-agent-chip-note style={NOTE}>
        {COPY.chipNote}
      </p>
      {heldBack ? (
        <p data-agent-held-line style={NOTE}>
          {COPY.chipOffLine}
        </p>
      ) : null}
    </div>
  );
}

/** The polite status line, the count left today, and the failure banner with its Retry. */
function DockStatus({ state, onOver, onRetry }: { state: DockState; onOver(): void; onRetry(): void }) {
  const phase = state.phase;
  const failed = phase === "failed" && state.failure !== null ? explain(state.failure.code, state.failure.text) : null;
  const retryLabel = state.failure?.code === "not_found" ? LABELS.retryWithoutScout : LABELS.retry;
  return (
    <>
      <div role="status" data-agent-status data-phase={phase} style={{ ...LINE, color: "var(--color-text)", minHeight: "1.5em" }}>
        {phase === "limited" ? (
          <LimitNote key="limit" text={said(state)} seconds={state.limit === null ? null : state.limit.retryAfterS} onOver={onOver} />
        ) : (
          statusLine(state)
        )}
      </div>
      {state.leftToday !== null && phase !== "limited" ? (
        <p data-agent-left style={NOTE}>
          {leftTodayText(shownLeft(state.leftToday))}
        </p>
      ) : null}
      {failed !== null ? (
        <div role="alert" data-agent-banner style={{ ...LINE, color: failed.tone === "cut" ? "var(--color-cut)" : "var(--color-text)", display: "grid", gap: "var(--space-2)", justifyItems: "start" }}>
          <p style={{ margin: 0 }}>{failed.text}</p>
          {state.failure !== null && state.failure.kind === "not_connected" ? null : (
            <button type="button" data-agent-retry className={buttonClass("outline")} onClick={onRetry}>
              {retryLabel}
            </button>
          )}
        </div>
      ) : null}
    </>
  );
}

/**
 * What the dock tells the mount: an answer that finishes while the dock is closed (the reducer's own `unseen`: a failed,
 * refused or stopped turn is not an answer), that the dock has loaded, and that chat is not connected (greys the launcher).
 */
function useDockSignals(state: DockState, onSignal: (signal: DockSignal) => void): void {
  const unseenNow = state.unseen !== "none";
  useEffect(() => {
    if (unseenNow) onSignal("turn_ended");
  }, [unseenNow, onSignal]);
  useEffect(() => {
    onSignal("ready");
  }, [onSignal]);
  const phase = state.phase;
  useEffect(() => {
    if (phase === "failed" && state.failure !== null && state.failure.kind === "not_connected") onSignal("not_connected");
  }, [phase, state.failure, onSignal]);
}

/** Keep the turn in view: the visitor's message and the working line after a send, the top of the answer once it lands. */
function useKeepInView(body: RefObject<HTMLDivElement | null>, messages: readonly Message[]): void {
  const shown = useRef(0);
  const count = messages.length;
  const lastRole = messages.at(-1)?.role;
  useEffect(() => {
    const el = body.current;
    const grew = count > shown.current;
    shown.current = count;
    if (el === null || !grew) return;
    if (lastRole === "user") {
      el.scrollTop = el.scrollHeight;
      return;
    }
    const nodes = el.querySelectorAll<HTMLElement>("[data-agent-msg]");
    const last = nodes.item(nodes.length - 1);
    el.scrollTop += last.getBoundingClientRect().top - el.getBoundingClientRect().top;
  }, [body, count, lastRole]);
}

/**
 * fe0a's reducer only accepts `send` while `visibility` is "open" and keeps the finished-while-closed marker, so the dock
 * tells it about every open and close (the dock stays mounted and `hidden` while closed); opening it focuses the composer
 * (the dock is a landmark and never a trap).
 */
function useOpenState(open: boolean, dispatch: Dispatch<DockEvent>, input: RefObject<HTMLTextAreaElement | null>): void {
  useEffect(() => {
    dispatch({ type: open ? "open" : "close" });
  }, [open, dispatch]);
  useEffect(() => {
    if (open) input.current?.focus();
  }, [open, input]);
}

/**
 * A turn that ends on its own (an answer, a refusal, a failure) hides and disables Stop under a keyboard visitor sitting on
 * it, and their focus would fall to the page's body: it moves to the composer instead, and only then. Focus is never taken
 * from anywhere else: a move off Stop while it still works (a Tab, a click on the page) clears the claim. Stop's own path
 * focuses the composer itself.
 */
function useStopHandoff(isWorking: boolean, input: RefObject<HTMLTextAreaElement | null>) {
  const stopButton = useRef<HTMLButtonElement>(null);
  const onStop = useRef(false);
  const was = useRef(isWorking);
  useLayoutEffect(() => {
    const ended = was.current && !isWorking;
    was.current = isWorking;
    const active = document.activeElement;
    const fell = active === stopButton.current || active === null || active === document.body;
    if (ended && onStop.current && fell) input.current?.focus();
    if (!isWorking) onStop.current = false;
  }, [isWorking, input]);
  const onFocus = (e: FocusEvent<HTMLElement>) => {
    onStop.current = e.target === stopButton.current;
  };
  const onBlur = (e: FocusEvent<HTMLElement>) => {
    if (e.target === stopButton.current && stopButton.current !== null && !stopButton.current.disabled) onStop.current = false;
  };
  return { stopButton, onFocus, onBlur };
}

export default function AgentDock({ open, onClose, onSignal }: DockProps) {
  const [state, dispatch] = useReducer(reduce, INITIAL_STATE);
  const { route, scoutId } = useScoutRoute();
  const [chip, setChip] = useState<ChipState>({ on: true, goneFor: null });
  const chipOn = chipIsOn(chip, scoutId);
  const input = useRef<HTMLTextAreaElement>(null);
  const body = useRef<HTMLDivElement>(null);
  // the scout the next turn is bound to: only on a run whose link holds a scout, and only while the chip is on. The id
  // goes nowhere but the chat request's `scout` field (assembleBody) and the in-memory tag of this turn's messages.
  const bound = route === "run" && chipOn ? scoutId : null;
  const onScoutGone = useCallback((gone: string) => setChip({ on: false, goneFor: gone }), []);
  const { send, stop } = useTurn({ dispatch, messages: state.messages, bound, now: clock, onScoutGone, input });
  const handoff = useStopHandoff(working(state), input);
  useOpenState(open, dispatch, input);
  useDockSignals(state, onSignal);
  useKeepInView(body, state.messages);

  // Esc inside the dock: first press stops a working turn, otherwise it closes (frontend 8)
  const onKeyDown = (e: KeyboardEvent<HTMLElement>) => {
    if (e.key !== "Escape" || e.defaultPrevented || e.nativeEvent.isComposing) return; // Esc cancels an IME composition first
    e.preventDefault();
    if (working(state)) stop();
    else onClose();
  };
  const onOver = useCallback(() => dispatch({ type: "limit_over" }), []);
  const heldBack = state.messages.some((m) => m.scoutTag !== null && m.scoutTag !== bound);

  return (
    <aside id={DOCK_ID} aria-label={LABELS.landmark} data-agent-dock data-agent-dock-chunk={DOCK_MARKER} hidden={!open} onKeyDown={onKeyDown} onFocus={handoff.onFocus} onBlur={handoff.onBlur}>
      <DockHead onClose={onClose} />
      <div ref={body} data-agent-body style={BODY}>
        {route === "run" && scoutId !== null ? <ScoutChip on={chipOn} heldBack={heldBack} onToggle={() => setChip({ on: !chipOn, goneFor: null })} /> : null}
        {state.messages.length === 0 ? <Intro run={route === "run"} onPick={send} /> : null}
        <Transcript messages={state.messages} />
        <StepCard steps={state.steps} />
        <DockStatus state={state} onOver={onOver} onRetry={() => send(state.draft)} />
      </div>
      <Composer
        value={state.draft}
        working={working(state)}
        blocked={state.phase === "limited"}
        onChange={(text) => dispatch({ type: "draft", text })}
        onSend={() => send(state.draft)}
        onStop={stop}
        inputRef={input}
        stopRef={handoff.stopButton}
      />
    </aside>
  );
}
