/**
 * The palette, in one place.
 *
 * Every value here MUST equal the matching custom property in
 * `app/globals.css`. `tools/checks/check-token-parity.mjs` asserts that on
 * demand and in CI — if the two drift, that check fails rather than the site
 * quietly rendering two different reds.
 *
 * Why the values are duplicated in TS at all, rather than every component
 * reading `var(--color-*)`: three of this site's rendering surfaces cannot
 * resolve a CSS custom property.
 *   - `SourceGraph` paints into a 2D canvas; `ctx.fillStyle = "var(--x)"` is
 *     an invalid colour and silently paints nothing.
 *   - `opengraph-image.tsx` renders through Satori, which implements a subset
 *     of CSS and does not include custom properties.
 *   - SVG presentation attributes (`fill={ACCENT}`) take a colour value, not a
 *     CSS declaration, so `var()` is not valid there either.
 * A component that only sets ordinary CSS may still use `var(--color-*)`; this
 * module is what the other three surfaces share with it.
 *
 * Before this existed, ACCENT and INK were re-declared in eleven component
 * files and the ink RGB triple was retyped 156 times.
 */

/** Page ground. `--color-bg`. */
export const BG = "#f3f2f2";
/** Raised panel. `--color-surface`. */
export const SURFACE = "#eae9e9";
/** The barely-there panel used for framed figures. `--color-surface-soft`. */
export const SURFACE_SOFT = "#f7f6f6";
/** Body ink. `--color-text`. */
export const INK = "#201e1d";

/**
 * The poster red. `--color-accent`.
 *
 * 3.76:1 on BG — that clears WCAG AA for large text (3:1) and FAILS it for
 * body text (4.5:1). Use it as a field, a rule or display type. For accent
 * text at body size use ACCENT_DEEP.
 */
export const ACCENT = "#ec3013";
/** Accent that is legible at body size: 6.41:1 on BG. `--color-accent-700`. */
export const ACCENT_DEEP = "#ae1800";
/** Faint accent wash for a highlighted row. `--color-accent-100`. */
export const ACCENT_TINT = "#fff2ef";
/** The stronger wash, for a selected row. `--color-accent-200`. */
export const ACCENT_TINT_STRONG = "#ffe0d9";
/**
 * Accent light enough to read ON ink, for the one reversed callout.
 * `--color-accent-400`. 7.9:1 on INK; do not use it on BG, where it is 1.9:1.
 */
export const ACCENT_ON_INK = "#ff9783";

/**
 * Ink at partial opacity — the site's rules, hairlines and muted type.
 *
 * The alpha values are deliberately NOT snapped to a scale: they were authored
 * per-site in the prototypes and rounding them would change what renders. What
 * this removes is the retyped RGB triple, not the designer's choice of alpha.
 */
export function ink(alpha: number): string {
  return `rgba(32, 30, 29, ${alpha})`;
}

/**
 * The page ground at partial opacity — used for muted type ON the accent field,
 * where ink would disappear. Same rule as ink(): the triple lives here once, the
 * alphas stay exactly as the prototypes authored them.
 */
export function bg(alpha: number): string {
  return `rgba(243, 242, 242, ${alpha})`;
}

/**
 * The poster red at partial opacity — the fading traversal edges SourceGraph
 * paints into its canvas, where var() is not a colour. Same rule as ink().
 */
export function accent(alpha: number): string {
  return `rgba(236, 48, 19, ${alpha})`;
}
