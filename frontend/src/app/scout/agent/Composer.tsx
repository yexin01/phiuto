"use client";

import type { CSSProperties, FormEvent, KeyboardEvent, Ref } from "react";

import { buttonClass } from "../ui";
import { LABELS } from "./labels.ts";

const FORM: CSSProperties = {
  display: "flex",
  flexWrap: "wrap",
  gap: "var(--space-2)",
  alignItems: "flex-end",
  padding: "var(--space-3)",
  borderTop: "1px solid var(--color-divider)",
  background: "var(--color-bg)",
};
const HIDDEN_SLOT: CSSProperties = { visibility: "hidden" };

export type ComposerProps = {
  value: string;
  /** A turn is in flight: Send waits, Stop shows. */
  working: boolean;
  /** Send waits for another reason (a limit countdown). */
  blocked: boolean;
  onChange(value: string): void;
  onSend(): void;
  onStop(): void;
  inputRef: Ref<HTMLTextAreaElement>;
  /** The Stop button, so the dock can tell when keyboard focus sits on it as a turn ends. */
  stopRef?: Ref<HTMLButtonElement>;
};

/**
 * The input row. 2,000 characters is the server's cap. Enter sends, Shift+Enter is a new line (not while
 * an input method is composing). Stop is the next tab stop after the field and is only shown, focusable and
 * announced while a turn is working (its slot keeps its place otherwise); Send is disabled then, so a second press cannot
 * start a second turn.
 */
export function Composer({ value, working, blocked, onChange, onSend, onStop, inputRef, stopRef }: ComposerProps) {
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!working && !blocked) onSend();
  };
  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      if (!working && !blocked) onSend();
    }
  };
  return (
    <form onSubmit={submit} style={FORM}>
      <textarea
        ref={inputRef}
        className="input"
        data-agent-composer
        aria-label={LABELS.composer}
        placeholder={LABELS.placeholder}
        rows={2}
        maxLength={2000}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={onKeyDown}
        style={{ flex: "1 1 200px", minWidth: 0, resize: "none" }}
      />
      {/* the Stop slot is always laid out, so the row never wraps or unwraps when a turn starts or ends (X3-T8-F1);
          idle, it is hidden (out of the tab order and the accessibility tree), disabled and inert to a click */}
      <button
        ref={stopRef}
        type="button"
        data-agent-stop={working ? "" : undefined}
        className={buttonClass("outline")}
        onClick={working ? onStop : undefined}
        disabled={!working}
        tabIndex={working ? undefined : -1}
        aria-hidden={working ? undefined : true}
        style={working ? undefined : HIDDEN_SLOT}
      >
        {LABELS.stop}
      </button>
      <button type="submit" data-agent-send className={buttonClass("ink")} disabled={working || blocked || value.trim() === ""}>
        {LABELS.send}
      </button>
    </form>
  );
}
