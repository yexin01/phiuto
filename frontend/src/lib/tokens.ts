/**
 * The palette, in one place.
 *
 * Every value here MUST equal the matching custom property in
 * `app/globals.css`. `tools/checks/check-token-parity.mjs` asserts that on
 * demand — if the two drift, that check fails rather than the site quietly
 * rendering two different blues.
 *
 * Why the values are duplicated in TS at all, rather than every component
 * reading `var(--color-*)`: three of this site's rendering surfaces cannot
 * resolve a CSS custom property.
 *   - `SourceGraph` and the demo's run territory paint into a 2D canvas;
 *     `ctx.fillStyle = "var(--x)"` is an invalid colour and paints nothing.
 *   - `opengraph-image.tsx` renders through Satori, which implements a subset
 *     of CSS and does not include custom properties.
 *   - SVG presentation attributes (`fill={PENCIL}`) take a colour value, not a
 *     CSS declaration, so `var()` is not valid there either.
 * A component that only sets ordinary CSS should use `var(--color-*)`.
 *
 * A third copy lives where neither can reach: the SVG data URIs of the pencil
 * marks in `globals.css` (`.mk-check` #2152cc, `.mk-cut` #b8291a, `.mk-signal`
 * #ffe357) and the favicon in `lib/site.ts`. Change those with these.
 *
 * Palette law — one colour, one meaning, on every surface:
 *   INK        set type; everything that is simply said
 *   PENCIL     checked against a public source
 *   GRAPHITE   inferred, not stated
 *   CUT        could not be verified; a gap; an error
 *   HIGHLIGHT  the one reason to call now (a fill, never text)
 *   NONPHOTO   the layout board's grid (decoration only)
 * Blue is never decoration and never a plain call to action.
 */

/** Paper: white. `--color-bg`. */
export const BG = "#ffffff";
/** The layout board behind product figures. `--color-surface`. */
export const SURFACE = "#f3f6f9";
/** The barely-there panel for a framed figure. `--color-surface-soft`. */
export const SURFACE_SOFT = "#f9fafb";
/** Pine ink: set type and the primary button. 15.5:1 on BG. `--color-text`. */
export const INK = "#112824";
/** Secondary text. 9.9:1 on BG. `--color-ink-2`. */
export const INK_2 = "#2d4842";
/** Inferred claims and metadata. 5.3:1 on BG. `--color-graphite`. */
export const GRAPHITE = "#54716b";

/** Pencil blue: checked against a public source. 6.7:1 on BG. `--color-pencil`. */
export const PENCIL = "#2152cc";
/** Pencil pressed hard: verified text on a wash. `--color-pencil-deep`. */
export const PENCIL_DEEP = "#173c9c";
/** Wash behind a verified row or claim. `--color-pencil-wash`. */
export const PENCIL_WASH = "#e8effb";
/** Stronger wash for selected rows. `--color-pencil-wash-strong`. Set INK or INK_2 on it: GRAPHITE is 4.0:1 here. */
export const PENCIL_WASH_STRONG = "#d3e1f8";
/** The only pencil that reads on the ink field. `--color-pencil-on-ink`. */
export const PENCIL_ON_INK = "#9fbef5";
/** A verified state. Same blue as PENCIL. `--color-ok`. */
export const OK = "#2152cc";
/** Could not be verified / a gap / an error. 6.2:1 on BG. `--color-cut`. */
export const CUT = "#b8291a";
/** Pale wash behind a gap. `--color-cut-wash`. The darkest fill GRAPHITE may sit on (4.6:1); CUT is 5.4:1. */
export const CUT_WASH = "#fbeae7";
/** The one reason to call now: a fill, never text. `--color-highlight`. Words on it are INK: GRAPHITE is 4.1:1. */
export const HIGHLIGHT = "#ffe357";
/** The layout board's grid lines: decoration only. `--color-nonphoto`. */
export const NONPHOTO = "#9fcdef";
/** The logo tile, and nothing else: deep seaglass. `--color-brand`. */
export const BRAND = "#1a5048";

/**
 * Legacy aliases kept so older call sites resolve. New code uses the names above.
 */
/** `--color-accent`. Same as PENCIL. */
export const ACCENT = "#2152cc";
/** `--color-pencil-deep`. */
export const ACCENT_DEEP = "#173c9c";
/** `--color-pencil-wash`. */
export const ACCENT_TINT = "#e8effb";
/** `--color-pencil-wash-strong`. */
export const ACCENT_TINT_STRONG = "#d3e1f8";
/** `--color-pencil-on-ink`. */
export const ACCENT_ON_INK = "#9fbef5";

/**
 * Ink at partial opacity: rules, hairlines and quiet marks.
 */
export function ink(alpha: number): string {
  return `rgba(17, 40, 36, ${alpha})`;
}

/** Paper at partial opacity: type and rules ON an ink field. */
export function bg(alpha: number): string {
  return `rgba(255, 255, 255, ${alpha})`;
}

/** Pencil blue at partial opacity. */
export function accent(alpha: number): string {
  return `rgba(33, 82, 204, ${alpha})`;
}

/** Same as accent(). */
export const pencil = accent;

/** The cut pencil at partial opacity. */
export function cut(alpha: number): string {
  return `rgba(184, 41, 26, ${alpha})`;
}
