import { INK } from "@/lib/tokens";
import { PhiutoMark } from "./PhiutoMark";

/** The logo alone: the pixel glyph on its red tile. */
export const LogoMark = PhiutoMark;

/**
 * The lockup: the logo, then the name. The logo is fixed (see `PhiutoMark`);
 * the name is set in Literata like every other claim on the page.
 */
export function Wordmark({
  size = 34,
  fontSize = 22,
  color = INK,
  letterSpacing = "-0.012em",
}: {
  size?: number;
  fontSize?: number;
  color?: string;
  letterSpacing?: string;
}) {
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 10, color }}>
      {/* The faintest scatter ring is dropped below ~30px, as the mark's own note says. */}
      <PhiutoMark size={size} far={size >= 30} />
      <span
        style={{
          fontFamily: "var(--font-serif)",
          fontSize,
          fontWeight: 620,
          letterSpacing,
          lineHeight: 1,
          transform: "translateY(1px)",
        }}
      >
        Phiuto
      </span>
    </span>
  );
}
