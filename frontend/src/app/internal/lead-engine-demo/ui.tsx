"use client";

import type { CSSProperties, ReactNode } from "react";

import { ACCENT, BG, INK, ink } from "@/lib/tokens";

/** Shared visual constants for the Lead Engine demo — kept in one place so
 * every section reads from the same scale instead of retyping values. */
export const DIVIDER = ink(0.4);
export const HAIRLINE = ink(0.25);
export const MONO = "var(--font-mono)";

export const CAPS: CSSProperties = {
  fontSize: 12,
  fontWeight: 800,
  letterSpacing: "0.12em",
  textTransform: "uppercase",
  color: ink(0.55),
};

export const CARD: CSSProperties = {
  border: `2px solid ${INK}`,
  background: BG,
  padding: "clamp(20px,3vw,32px)",
};

export function ChipToggle({
  options,
  selected,
  onToggle,
}: {
  options: string[];
  selected: string[];
  onToggle: (value: string) => void;
}) {
  return (
    <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
      {options.map((label) => {
        const on = selected.includes(label);
        return (
          <button
            key={label}
            type="button"
            onClick={() => onToggle(label)}
            aria-pressed={on}
            style={{
              cursor: "pointer",
              fontFamily: "var(--font-heading)",
              fontSize: 12.5,
              fontWeight: 700,
              border: `1px solid ${on ? INK : ink(0.3)}`,
              background: on ? INK : "transparent",
              color: on ? BG : INK,
              padding: "6px 12px",
            }}
          >
            {label}
          </button>
        );
      })}
    </div>
  );
}

export function FieldLabel({ children }: { children: ReactNode }) {
  return <div style={{ ...CAPS, marginBottom: 8 }}>{children}</div>;
}

export function TextField({
  value,
  onChange,
  rows = 3,
  placeholder,
}: {
  value: string;
  onChange: (value: string) => void;
  rows?: number;
  placeholder?: string;
}) {
  return (
    <textarea
      value={value}
      onChange={(e) => onChange(e.target.value)}
      rows={rows}
      placeholder={placeholder}
      style={{
        width: "100%",
        border: `1px solid ${ink(0.3)}`,
        background: BG,
        color: INK,
        fontFamily: "var(--font-body)",
        fontSize: 14,
        lineHeight: 1.55,
        padding: "11px 12px",
        resize: "vertical",
      }}
    />
  );
}

export function SliderField({
  value,
  onChange,
  min = 0,
  max = 100,
  lo,
  hi,
  valueLabel,
}: {
  value: number;
  onChange: (value: number) => void;
  min?: number;
  max?: number;
  lo: string;
  hi: string;
  valueLabel: string;
}) {
  return (
    <div>
      <input
        type="range"
        min={min}
        max={max}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        style={{ width: "100%", accentColor: ACCENT }}
      />
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          fontSize: 11.5,
          fontWeight: 700,
          color: ink(0.55),
          marginTop: 3,
        }}
      >
        <span>{lo}</span>
        <span style={{ color: ACCENT }}>{valueLabel}</span>
        <span>{hi}</span>
      </div>
    </div>
  );
}

export function StatTile({ label, value, tone = "ink" }: { label: string; value: string; tone?: "ink" | "accent" }) {
  return (
    <div>
      <div
        style={{
          fontFamily: MONO,
          fontSize: 24,
          fontWeight: 700,
          letterSpacing: "-0.02em",
          color: tone === "accent" ? ACCENT : INK,
        }}
      >
        {value}
      </div>
      <div style={{ ...CAPS, fontSize: 11, marginTop: 5 }}>{label}</div>
    </div>
  );
}
