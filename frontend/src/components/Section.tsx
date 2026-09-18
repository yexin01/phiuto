import type { CSSProperties, ReactNode } from "react";

import { ACCENT, INK, ink } from "@/lib/tokens";

/**
 * The page's structural unit: a full-bleed band with a top rule, holding a
 * 1280px column with the standard vertical rhythm. Every content section on
 * every page is one of these, which is what makes the pages scan as one
 * continuous ruled sheet.
 */
export function Section({
  id,
  children,
  rule = true,
  background,
  color = INK,
  padding = "clamp(64px,9vw,110px) clamp(20px,4.5vw,32px)",
  style,
  innerStyle,
  label,
}: {
  id?: string;
  children: ReactNode;
  /** Draw the 2px divider along the top edge. */
  rule?: boolean;
  background?: string;
  color?: string;
  padding?: string;
  style?: CSSProperties;
  innerStyle?: CSSProperties;
  /** Accessible name, mirroring the prototype's `data-screen-label`. */
  label?: string;
}) {
  return (
    <section
      id={id}
      aria-label={label}
      style={{
        fontFamily: "var(--font-heading)",
        color,
        ...(rule ? { borderTop: `2px solid ${ink(0.4)}` } : null),
        ...(background ? { background } : null),
        ...style,
      }}
    >
      <div style={{ maxWidth: 1280, margin: "0 auto", padding, ...innerStyle }}>{children}</div>
    </section>
  );
}

/** The small uppercase accent label that opens a section. */
export function Kicker({
  children,
  reveal = "0",
  color = ACCENT,
  marginBottom = 24,
}: {
  children: ReactNode;
  reveal?: string | false;
  color?: string;
  marginBottom?: number;
}) {
  return (
    <div
      {...(reveal === false ? {} : { "data-reveal": reveal })}
      style={{
        fontSize: 14,
        fontWeight: 800,
        letterSpacing: "0.16em",
        textTransform: "uppercase",
        color,
        margin: `0 0 ${marginBottom}px`,
      }}
    >
      {children}
    </div>
  );
}
