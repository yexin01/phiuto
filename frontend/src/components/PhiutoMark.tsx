/**
 * The Phiuto mark — a "gather" glyph on a solid accent tile: scattered sources
 * at the edges converging into a single stream. Drawn on the design system's
 * 7px grid, so every cell is a multiple of it and the shape stays crisp at any
 * size. Coordinates are the design's own, in a 4 4 112 112 viewBox.
 *
 * This is THE Phiuto logo, unchanged. The tile is deep seaglass (`BRAND`), the
 * one place that colour appears; the intro (`components/Intro.tsx`) assembles
 * exactly these cells, so `SOLID` / `MID` / `FAR` are exported.
 */

import { BG, BRAND } from "@/lib/tokens";

/** The body of the glyph — 6px cells, full strength. */
export const SOLID: [number, number][] = [
  [42,30], [49,30], [56,30], [63,30], [70,30], [35,37], [42,37], [49,37], [56,37],
  [63,37], [70,37], [77,37], [35,44], [42,44], [49,44], [56,44], [63,44], [70,44],
  [77,44], [28,51], [35,51], [42,51], [56,51], [70,51], [77,51], [84,51], [28,58],
  [35,58], [56,58], [77,58], [84,58], [56,65], [56,72], [56,79]
];

/** Nearer scatter — 4px cells at 60%. */
export const MID: [number, number][] = [
  [21,47], [93,42], [24,62], [90,60], [49,68], [65,70]
];

/** Far scatter — 3px cells at 30%. */
export const FAR: [number, number][] = [
  [16,54], [99,50], [30,70], [86,68], [50,86], [64,84]
];

export function PhiutoMark({
  size = 42,
  tile = BRAND,
  ink = BG,
  shape = "square",
  /** "inset" crops to the glyph's own bounds; "full" keeps the 120-unit canvas. */
  frame = "inset",
  tileBleed = false,
  midOpacity = 0.6,
  farOpacity = 0.3,
  far = true,
}: {
  size?: number;
  /** Ground behind the glyph. Pass "none" to draw the glyph alone. */
  tile?: string;
  /** Glyph colour. */
  ink?: string;
  /** The badge presentation swaps the square ground for a circle. */
  shape?: "square" | "circle";
  frame?: "inset" | "full";
  /** Square ground runs to the canvas edge instead of sitting 4 units inside. */
  tileBleed?: boolean;
  midOpacity?: number;
  farOpacity?: number;
  /** The faintest scatter ring is dropped at very small sizes. */
  far?: boolean;
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox={frame === "full" ? "0 0 120 120" : "4 4 112 112"}
      style={{ flex: "none" }}
      aria-hidden="true"
      focusable="false"
    >
      {tile !== "none" &&
        (shape === "circle" ? (
          <circle cx="60" cy="60" r="58" fill={tile} />
        ) : tileBleed ? (
          <rect width="120" height="120" fill={tile} />
        ) : (
          <rect x="4" y="4" width="112" height="112" fill={tile} />
        ))}
      <g fill={ink}>
        {SOLID.map(([x, y]) => (
          <rect key={`s${x}-${y}`} x={x} y={y} width="6" height="6" />
        ))}
      </g>
      <g fill={ink} opacity={midOpacity}>
        {MID.map(([x, y]) => (
          <rect key={`m${x}-${y}`} x={x} y={y} width="4" height="4" />
        ))}
      </g>
      {far && (
        <g fill={ink} opacity={farOpacity}>
          {FAR.map(([x, y]) => (
            <rect key={`f${x}-${y}`} x={x} y={y} width="3" height="3" />
          ))}
        </g>
      )}
    </svg>
  );
}
