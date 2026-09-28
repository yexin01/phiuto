"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { CSSProperties, ReactNode, RefObject } from "react";

import { ACCENT, ACCENT_DEEP, ACCENT_TINT, BG, INK, ink } from "@/lib/tokens";

/**
 * The few pieces `SellingTimeCalculator` and `BriefBuilder` share, so the two
 * tools read as one family. Styling follows the site's own rules: inline
 * styles over the tokens, zero radius, 1px hairlines, the accent only where
 * something is selected or is the point.
 */

export const CAPS: CSSProperties = {
  fontSize: 12.5,
  fontWeight: 800,
  letterSpacing: "0.12em",
  textTransform: "uppercase",
  color: ink(0.62),
};

/** The raised, ruled panel both tools put their inputs and results in. */
export const CARD: CSSProperties = {
  border: `2px solid ${INK}`,
  background: BG,
  padding: "clamp(20px,3vw,32px)",
};

/** Text fields: 16px so iOS Safari does not zoom the page on focus. */
export const INPUT: CSSProperties = {
  width: "100%",
  border: `1px solid ${ink(0.4)}`,
  background: BG,
  color: INK,
  fontFamily: "var(--font-body)",
  fontSize: 16,
  lineHeight: 1.5,
  padding: "10px 12px",
  borderRadius: 0,
};

/** A toggle chip. `aria-pressed` carries the state; colour only reinforces it. */
export function Chip({
  label,
  on,
  onClick,
}: {
  label: string;
  on: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={on}
      className="chip"
      style={{
        cursor: "pointer",
        fontFamily: "var(--font-heading)",
        fontSize: 14,
        fontWeight: 700,
        border: `1px solid ${on ? INK : ink(0.4)}`,
        background: on ? INK : "transparent",
        color: on ? BG : INK,
        padding: "8px 13px",
        borderRadius: 0,
      }}
    >
      {label}
    </button>
  );
}

/** A secondary action. `.btn` supplies the hover, press and 44px touch target. */
export function ToolButton({
  children,
  onClick,
  kind = "outline",
}: {
  children: ReactNode;
  onClick: () => void;
  kind?: "outline" | "ink";
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`btn ${kind === "ink" ? "btn-ink" : "btn-outline"}`}
      style={{ fontSize: 14.5, padding: "11px 18px" }}
    >
      {children}
    </button>
  );
}

const PILL: CSSProperties = {
  display: "inline-block",
  fontSize: 11.5,
  fontWeight: 800,
  letterSpacing: "0.1em",
  textTransform: "uppercase",
  padding: "3px 8px",
  whiteSpace: "nowrap",
};

/** stated / inferred / unknown — the seller model's provenance tag. The word, not the colour, is the signal. */
export function StatusPill({ status }: { status: "stated" | "inferred" | "unknown" }) {
  if (status === "stated") {
    return <span style={{ ...PILL, background: INK, color: BG }}>stated</span>;
  }
  if (status === "inferred") {
    return (
      <span style={{ ...PILL, background: ACCENT_TINT, color: ACCENT_DEEP, border: `1px solid ${ACCENT}` }}>
        inferred
      </span>
    );
  }
  return (
    <span style={{ ...PILL, color: ink(0.62), border: `1px dashed ${ink(0.5)}` }}>unknown</span>
  );
}

/**
 * A transient status line ("Copied.") announced politely to screen readers.
 * `flash` replaces any message in flight, and the timer is cleared on unmount.
 */
export function useFlash(ms = 4000): [string, (msg: string) => void] {
  const [msg, setMsg] = useState("");
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const flash = useCallback(
    (m: string) => {
      clearTimeout(timer.current);
      setMsg(m);
      timer.current = setTimeout(() => setMsg(""), ms);
    },
    [ms],
  );
  useEffect(() => () => clearTimeout(timer.current), []);
  return [msg, flash];
}

/** The polite live region that pairs with `useFlash`. Always mounted, so the announcement lands. */
export function FlashLine({ message }: { message: string }) {
  return (
    <div
      role="status"
      aria-live="polite"
      style={{ minHeight: 22, fontSize: 14, fontWeight: 700, color: ACCENT_DEEP }}
    >
      {message}
    </div>
  );
}

/** Jump to a section after a shared link restores state — the URL fragment matches no element id. */
export function scrollToSection(id: string): void {
  requestAnimationFrame(() => document.getElementById(id)?.scrollIntoView());
}

/** The sticky masthead is ~66px tall; `html { scroll-padding-top }` in globals.css is 72px. */
const MASTHEAD_CLEARANCE = 72;

/**
 * Keep a keyboard-focused control out from under the sticky masthead.
 *
 * `scroll-padding` only applies when the browser has to scroll. A control that
 * is already inside the viewport — but behind the header — counts as visible, so
 * Shift+Tab through a long form left inputs and chips hidden under it. After a
 * keyboard focus lands (`:focus-visible`, so a click never nudges the page), if
 * the control's top edge is inside the masthead's strip, scroll it clear.
 */
export function useFocusClearance(ref: RefObject<HTMLElement | null>): void {
  useEffect(() => {
    const root = ref.current;
    if (!root) return;
    let frame = 0;
    const onFocusIn = (e: FocusEvent) => {
      const el = e.target;
      if (!(el instanceof HTMLElement) || !el.matches(":focus-visible")) return;
      // Wait for the browser's own scroll for this focus to finish — with
      // `scroll-behavior: smooth` it is animated, and an early correction would
      // be overwritten by it. Settled means the top edge held still for 4 frames
      // (or 800ms passed).
      cancelAnimationFrame(frame);
      const started = performance.now();
      let last = Number.NaN;
      let still = 0;
      const check = () => {
        const r = el.getBoundingClientRect();
        still = r.top === last ? still + 1 : 0;
        last = r.top;
        if (still < 4 && performance.now() - started < 800) {
          frame = requestAnimationFrame(check);
          return;
        }
        if (r.bottom > 0 && r.top < MASTHEAD_CLEARANCE) {
          window.scrollBy({ top: r.top - MASTHEAD_CLEARANCE - 12, behavior: "instant" });
        }
      };
      frame = requestAnimationFrame(check);
    };
    root.addEventListener("focusin", onFocusIn);
    return () => {
      cancelAnimationFrame(frame);
      root.removeEventListener("focusin", onFocusIn);
    };
  }, [ref]);
}
