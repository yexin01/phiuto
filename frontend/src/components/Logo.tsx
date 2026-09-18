import { ACCENT, INK } from "@/lib/tokens";

import { PhiutoMark } from "./PhiutoMark";

/**
 * The previous mark — a red counter square crossed by two ink strokes. Still
 * the one used on the accent poster band, where a solid red tile cannot sit.
 * Built from three positioned blocks (no SVG), exactly as the design
 * system defines it, so it scales with `size` and inherits nothing.
 */
export function LogoMark({
  size = 22,
  ink = INK,
  accent = ACCENT,
}: {
  size?: number;
  ink?: string;
  accent?: string;
}) {
  return (
    <span
      aria-hidden="true"
      style={{
        position: "relative",
        display: "inline-block",
        width: size,
        height: size,
        flex: "none",
      }}
    >
      <span
        style={{
          position: "absolute",
          left: "62%",
          top: "34%",
          width: "18%",
          height: "18%",
          background: accent,
        }}
      />
      <span
        style={{
          position: "absolute",
          left: "4%",
          top: "6%",
          width: "60%",
          height: "8%",
          background: ink,
          transform: "rotate(28.6deg)",
          transformOrigin: "left center",
        }}
      />
      <span
        style={{
          position: "absolute",
          left: "10%",
          top: "92%",
          width: "64%",
          height: "10%",
          background: ink,
          transform: "rotate(-39.8deg)",
          transformOrigin: "left center",
        }}
      />
    </span>
  );
}

/** Mark + wordmark, the lockup used in the nav, mobile menu and footer. */
export function Wordmark({
  size = 42,
  fontSize = 20,
  color,
  letterSpacing = "0.02em",
}: {
  size?: number;
  fontSize?: number;
  color?: string;
  letterSpacing?: string;
}) {
  return (
    <>
      <PhiutoMark size={size} />
      <span style={{ fontSize, fontWeight: 800, letterSpacing, color }}>
        PHIUTO
      </span>
    </>
  );
}
