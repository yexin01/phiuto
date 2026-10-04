import type { CSSProperties, ReactNode } from "react";

import { INK, ink } from "@/lib/tokens";

/**
 * The page's structural unit: a full-bleed band holding the page column at
 * the standard vertical rhythm. `rule` draws the galley's cut line — a single
 * hairline — along the top edge.
 */
export function Section({
  id,
  children,
  rule = true,
  background,
  color = INK,
  padding = "var(--section-pad) var(--page-pad)",
  style,
  innerStyle,
  label,
  className,
}: {
  id?: string;
  children: ReactNode;
  /** Draw the hairline cut line along the top edge. */
  rule?: boolean;
  background?: string;
  color?: string;
  padding?: string;
  style?: CSSProperties;
  innerStyle?: CSSProperties;
  /** Accessible name. */
  label?: string;
  /** e.g. "board" for the layout-board ground. */
  className?: string;
}) {
  return (
    <section
      id={id}
      aria-label={label}
      className={className}
      style={{
        color,
        ...(rule ? { borderTop: `1px solid ${ink(0.12)}` } : null),
        ...(background ? { background } : null),
        ...style,
      }}
    >
      <div style={{ maxWidth: "var(--page-max)", margin: "0 auto", padding, ...innerStyle }}>{children}</div>
    </section>
  );
}

/**
 * DEPRECATED — do not add new uses. A label above a heading is a template
 * tell this design system bans; the heading carries its own weight. Kept only
 * so call sites mid-migration still compile, and rendered as a quiet margin
 * figure rather than an eyebrow. Remove once nothing imports it.
 */
export function Kicker({
  children,
  marginBottom = 16,
}: {
  children: ReactNode;
  reveal?: string | false;
  color?: string;
  marginBottom?: number;
}) {
  return (
    <div
      style={{
        fontFamily: "var(--font-sans)",
        fontSize: "var(--text-micro)",
        fontWeight: 600,
        color: "var(--color-graphite)",
        margin: `0 0 ${marginBottom}px`,
      }}
    >
      {children}
    </div>
  );
}
