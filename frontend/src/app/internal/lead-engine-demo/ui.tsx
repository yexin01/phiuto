"use client";

import { useState, type CSSProperties, type ReactNode } from "react";

import { BG, GRAPHITE, INK, INK_2, PENCIL, PENCIL_WASH_STRONG, ink } from "@/lib/tokens";

/**
 * The demo's shared primitives, set in the Checked Proof.
 *
 * Operate mode: the same world as the site, restrained. Labels are the
 * checker's voice (Schibsted Grotesk, sentence case, graphite); figures are
 * set type (Literata, tabular); controls are 2px-radius paper with hairline
 * rules. Colour is state, never decoration: blue only where something was
 * checked against a source.
 *
 * Other panels import these, so every export name and prop is stable. New
 * props are optional.
 */

/** The divider rule, `--color-divider`. */
export const DIVIDER = ink(0.28);
/** The standard hairline, `--color-hairline`. */
export const HAIRLINE = ink(0.12);
/** Mono is for real data only: code, identifiers, raw exports. */
export const MONO = "var(--font-mono)";

/**
 * The label voice. The name is historical: it no longer sets capitals. It is
 * the checker's sentence-case label (sans 650, graphite), the same role as
 * the global `.label` and table headers.
 */
export const CAPS: CSSProperties = {
  fontFamily: "var(--font-sans)",
  fontSize: 12.5,
  fontWeight: 650,
  lineHeight: 1.35,
  letterSpacing: 0,
  color: GRAPHITE,
};

/** A sheet of paper on the page: white, a hairline, a paper contact shadow. */
export const CARD: CSSProperties = {
  background: BG,
  border: `1px solid ${HAIRLINE}`,
  borderRadius: 2,
  boxShadow: "var(--shadow-sm)",
  padding: "clamp(20px,3vw,32px)",
};

/** Visually hidden, still read. For state words a mark already shows. */
export const SR_ONLY: CSSProperties = {
  position: "absolute",
  width: 1,
  height: 1,
  overflow: "hidden",
  clipPath: "inset(50%)",
  whiteSpace: "nowrap",
};

export function ChipToggle({
  options,
  selected,
  onToggle,
  label,
  labelledBy,
}: {
  options: string[];
  selected: string[];
  onToggle: (value: string) => void;
  /** Accessible name for the group, when no visible label points at it. */
  label?: string | undefined;
  /** Id of the visible label that names the group. */
  labelledBy?: string | undefined;
}) {
  return (
    <div
      role="group"
      aria-label={labelledBy ? undefined : label}
      aria-labelledby={labelledBy}
      style={{ display: "flex", flexWrap: "wrap", gap: 8 }}
    >
      {options.map((option) => (
        <button
          key={option}
          type="button"
          className="chip"
          aria-pressed={selected.includes(option)}
          onClick={() => onToggle(option)}
        >
          {option}
        </button>
      ))}
    </div>
  );
}

/**
 * A field's label. With `htmlFor` it is a real `<label>` bound to its
 * control; without, a label-styled span (for a group, name it via `id` and
 * the group's `labelledBy`).
 */
export function FieldLabel({
  children,
  htmlFor,
  id,
  style,
}: {
  children: ReactNode;
  htmlFor?: string | undefined;
  id?: string | undefined;
  style?: CSSProperties | undefined;
}) {
  if (htmlFor) {
    return (
      <label className="label" htmlFor={htmlFor} id={id} style={style}>
        {children}
      </label>
    );
  }
  return (
    <span className="label" id={id} style={style}>
      {children}
    </span>
  );
}

export function TextField({
  value,
  onChange,
  rows = 3,
  placeholder,
  id,
  ariaLabel,
  ariaDescribedBy,
}: {
  value: string;
  onChange: (value: string) => void;
  rows?: number;
  placeholder?: string;
  id?: string | undefined;
  ariaLabel?: string | undefined;
  ariaDescribedBy?: string | undefined;
}) {
  return (
    <textarea
      id={id}
      className="input"
      value={value}
      onChange={(e) => onChange(e.target.value)}
      rows={rows}
      placeholder={placeholder}
      aria-label={ariaLabel}
      aria-describedby={ariaDescribedBy}
      style={{ display: "block", lineHeight: 1.5, resize: "vertical" }}
    />
  );
}

/** The drawn thumb's width. The native thumb sits under it, invisible. */
const THUMB = 14;

/**
 * A range, drawn: a hairline track ruled like a pica rule, ink up to the
 * value, and a square paper thumb. The native input lies on top at full
 * size, transparent, so pointer, keyboard and assistive tech all use the
 * real control; its focus ring is redrawn on the thumb.
 */
export function SliderField({
  value,
  onChange,
  min = 0,
  max = 100,
  lo,
  hi,
  valueLabel,
  id,
  ariaLabel,
  ariaLabelledBy,
}: {
  value: number;
  onChange: (value: number) => void;
  min?: number;
  max?: number;
  lo: string;
  hi: string;
  valueLabel: string;
  id?: string | undefined;
  ariaLabel?: string | undefined;
  ariaLabelledBy?: string | undefined;
}) {
  const [ring, setRing] = useState(false);
  const f = max > min ? Math.min(1, Math.max(0, (value - min) / (max - min))) : 0;
  const at = (p: number) => `calc(${THUMB / 2}px + (100% - ${THUMB}px) * ${p})`;

  return (
    <div>
      <div style={{ position: "relative", height: 44 }}>
        <span
          aria-hidden="true"
          style={{ position: "absolute", left: 0, right: 0, top: 21, height: 2, background: HAIRLINE }}
        />
        <span
          aria-hidden="true"
          style={{ position: "absolute", left: 0, width: at(f), top: 21, height: 2, background: INK }}
        />
        {[0, 0.25, 0.5, 0.75, 1].map((p) => (
          <span
            key={p}
            aria-hidden="true"
            style={{ position: "absolute", left: at(p), top: 28, width: 1, height: p === 0.5 ? 7 : 5, background: DIVIDER }}
          />
        ))}
        <span
          aria-hidden="true"
          style={{
            position: "absolute",
            top: 12,
            left: `calc((100% - ${THUMB}px) * ${f})`,
            width: THUMB,
            height: 20,
            background: BG,
            border: `1.5px solid ${INK}`,
            borderRadius: 2,
            boxShadow: ring ? `0 0 0 3px ${PENCIL_WASH_STRONG}` : "var(--shadow-sm)",
            outline: ring ? `2px solid ${PENCIL}` : "none",
            outlineOffset: 3,
            pointerEvents: "none",
          }}
        />
        <input
          id={id}
          type="range"
          min={min}
          max={max}
          value={value}
          aria-label={ariaLabelledBy ? undefined : ariaLabel}
          aria-labelledby={ariaLabelledBy}
          aria-valuetext={valueLabel}
          onChange={(e) => onChange(Number(e.target.value))}
          onFocus={(e) => {
            let visible = true;
            try {
              visible = e.currentTarget.matches(":focus-visible");
            } catch {
              visible = true;
            }
            setRing(visible);
          }}
          onBlur={() => setRing(false)}
          style={{ position: "absolute", inset: 0, width: "100%", height: "100%", margin: 0, opacity: 0, cursor: "pointer" }}
        />
      </div>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          gap: 12,
          fontFamily: "var(--font-sans)",
          fontSize: 12.5,
          lineHeight: 1.3,
          color: GRAPHITE,
          fontVariantNumeric: "tabular-nums",
        }}
      >
        <span>{lo}</span>
        <span style={{ color: INK, fontWeight: 650 }}>{valueLabel}</span>
        <span>{hi}</span>
      </div>
    </div>
  );
}

/**
 * A quiet figure: the checker's label, then the value set in Literata with
 * tabular figures. No tile, no border. `tone="accent"` is kept for older call
 * sites and now means a firmer weight, not blue: blue is reserved for
 * "checked against a source".
 */
export function StatTile({ label, value, tone = "ink" }: { label: string; value: string; tone?: "ink" | "accent" }) {
  return (
    <div style={{ minWidth: 0 }}>
      <div style={{ ...CAPS, marginBottom: 4 }}>{label}</div>
      <div
        data-num
        style={{
          fontFamily: "var(--font-serif)",
          fontSize: 26,
          fontWeight: tone === "accent" ? 580 : 480,
          lineHeight: 1.1,
          letterSpacing: "-0.012em",
          fontVariantNumeric: "tabular-nums lining-nums",
          color: INK,
          whiteSpace: "nowrap",
        }}
      >
        {value}
      </div>
    </div>
  );
}

export type StepState = "done" | "live" | "queued";

/**
 * The state of a step, drawn: a pencil-weight tick in ink once done, an ink
 * ring while it is the one in hand, a graphite ring while it waits. Pair it
 * with text; the mark alone is decorative.
 */
export function StateMark({ state, size = 16 }: { state: StepState; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" aria-hidden="true" style={{ flex: "none", overflow: "visible" }}>
      {state === "done" ? (
        <path
          d="M3.2 11.2C4.8 12 6.3 13.6 7.7 16.2C10.2 10.6 13.3 6.4 17.2 3"
          fill="none"
          stroke={INK}
          strokeWidth={2.2}
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      ) : state === "live" ? (
        <>
          <circle cx={10} cy={10} r={6.5} fill="none" stroke={INK} strokeWidth={1.8} />
          <circle cx={10} cy={10} r={2.4} fill={INK} />
        </>
      ) : (
        <circle cx={10} cy={10} r={5.5} fill="none" stroke={GRAPHITE} strokeWidth={1.2} />
      )}
    </svg>
  );
}

/** The label under a figure that has no first-party source behind it. */
export function Illustrative({ children = "Illustrative" }: { children?: ReactNode }) {
  return (
    <span style={{ fontFamily: "var(--font-sans)", fontSize: 12.5, lineHeight: 1.4, color: GRAPHITE }}>{children}</span>
  );
}

/** Secondary sans text, for anything that steps back from the set type. */
export const QUIET_TEXT: CSSProperties = {
  fontFamily: "var(--font-sans)",
  fontSize: 14.5,
  lineHeight: 1.55,
  color: INK_2,
};
