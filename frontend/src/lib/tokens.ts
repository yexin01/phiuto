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

/** Paper: warm cream ground. `--color-bg`. */
export const BG = "#fbfbf9";
/** The layout board behind product figures: pale seafoam. `--color-surface`. */
export const SURFACE = "#f2f7f5";
/** The barely-there panel for a framed figure. `--color-surface-soft`. */
export const SURFACE_SOFT = "#f7faf9";
/** Deep Seaglass ink / pine ink. 16.4:1 on BG. `--color-text`. */
export const INK = "#112824";
/** Secondary text: deep forest sage. 9.8:1 on BG. `--color-ink-2`. */
export const INK_2 = "#2d4842";
/** Inferred claims and metadata: muted sea-pine. 5.6:1 on BG. `--color-graphite`. */
export const GRAPHITE = "#54716b";

/** Deep Seaglass: checked against a source. `--color-pencil`. */
export const PENCIL = "#1a5048";
/** Deep Seaglass pressed hard. `--color-pencil-deep`. */
export const PENCIL_DEEP = "#10342e";
/** Seafoam wash behind a verified row or claim. `--color-pencil-wash`. */
export const PENCIL_WASH = "#e8f5f2";
/** Stronger seafoam wash for selected rows. `--color-pencil-wash-strong`. */
export const PENCIL_WASH_STRONG = "#d0ece6";
/** Pale mint that reads on dark ink. `--color-pencil-on-ink`. */
export const PENCIL_ON_INK = "#a0d8cc";
/** Seaglass: verified state. `--color-ok`. */
export const OK = "#3a8878";
/** Could not be verified / gap / error: warm vermilion. `--color-cut`. */
export const CUT = "#c83b2d";
/** Pale wash behind a gap. `--color-cut-wash`. */
export const CUT_WASH = "#fdf0ee";
/** Aqua Green: luminous highlight. `--color-highlight`. */
export const HIGHLIGHT = "#60c0ab";
/** Pale Mint: layout grid. `--color-nonphoto`. */
export const NONPHOTO = "#a0d8cc";
/** Brand primary: Deep Seaglass. `--color-brand`. */
export const BRAND = "#1a5048";

/** Direct palette names */
export const DEEP_SEAGLASS = "#1a5048";
export const SEAGLASS = "#3a8878";
export const AQUA_GREEN = "#60c0ab";
export const PALE_MINT = "#a0d8cc";
export const SEAFOAM = "#d8f0ec";
export const CREAM = "#fbfbf9";
export const CHROME_WARM = "#e8dfc8";
export const CHROME_HIGHLIGHT = "#fff9ee";

/**
 * Legacy aliases kept so older call sites resolve.
 */
/** `--color-accent`. Same as SEAGLASS. */
export const ACCENT = "#3a8878";
/** `--color-pencil-deep`. */
export const ACCENT_DEEP = "#10342e";
/** `--color-pencil-wash`. */
export const ACCENT_TINT = "#e8f5f2";
/** `--color-pencil-wash-strong`. */
export const ACCENT_TINT_STRONG = "#d0ece6";
/** `--color-pencil-on-ink`. */
export const ACCENT_ON_INK = "#a0d8cc";

/**
 * Ink at partial opacity — rules, hairlines and quiet marks.
 */
export function ink(alpha: number): string {
  return `rgba(17, 40, 36, ${alpha})`;
}

/** Paper at partial opacity — type and rules ON an ink field. */
export function bg(alpha: number): string {
  return `rgba(251, 251, 249, ${alpha})`;
}

/** Seaglass accent at partial opacity. */
export function accent(alpha: number): string {
  return `rgba(58, 136, 120, ${alpha})`;
}

/** Same as accent(). */
export const pencil = accent;

/** The warm vermilion cut pencil at partial opacity. */
export function cut(alpha: number): string {
  return `rgba(200, 59, 45, ${alpha})`;
}
