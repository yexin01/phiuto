#!/usr/bin/env node
// tools/checks/check-token-parity.mjs - do the two copies of the palette agree?
//
// WHY THIS EXISTS. The palette is deliberately written twice:
//
//   frontend/src/app/globals.css   :root { --color-* }   the CSS custom properties
//   frontend/src/lib/tokens.ts     raw hex string constants
//
// The duplication is not an oversight and cannot be removed - tokens.ts states
// the reason in its own header, and that comment is the authority for this file:
// three of the site's rendering surfaces cannot resolve `var()`. A 2D canvas
// (`ctx.fillStyle = "var(--x)"` is an invalid colour and silently paints
// nothing), Satori in opengraph-image.tsx (a CSS subset with no custom
// properties), and SVG presentation attributes (`fill={ACCENT}` takes a colour
// value, not a declaration). So the hex has to exist in TS as well.
//
// The cost of that is drift, and drift here is invisible: change the red in one
// file and not the other and typecheck passes, lint passes, `next build` goes
// green, and the site ships two different reds - one in the CSS-styled sections,
// another in the canvas and the OG image. Nothing else in this repo can catch
// that. There is no test suite, and no compiler reads a CSS custom property.
// This script is the only thing standing between those two files.
//
// WHAT IT CHECKS
//   pair    each documented TS constant against its custom property, compared
//           case-insensitively and whitespace-trimmed, so "#EC3013" matches
//           "#ec3013". 3-digit hex is expanded before comparing.
//   ink()   the RGB triple baked into the ink() helper's template literal
//           (`rgba(32, 30, 29, ${alpha})`) against --color-text converted from
//           hex. ink() is how every rule, hairline and muted label on the site
//           is painted; if someone re-inks the body text they must move both.
//           The alpha is NOT checked - it is the caller's argument, and the
//           per-call alphas are authored values, not a scale.
//
// WHAT IT DOES NOT DO
//   - It does not check the ramps (--color-neutral-*, the accent steps TS does
//     not name), --color-divider or --color-hairline. Those live in CSS only;
//     nothing duplicates them, so nothing can drift.
//   - It does not judge the colours. Contrast ratios are documented in
//     tokens.ts and need a human.
//   - It does not find a component that hardcodes a hex instead of importing
//     the token. That is a grep, and a different check.
//
// GREEN-WHEN-BLIND IS THE FAILURE THIS MUST NOT HAVE. Both paths resolve
// against process.cwd(), and every parse step below is asserted to have matched
// something: a missing file, an unreadable one, a :root block that yields no
// custom properties, a tokens.ts that yields no constants, an ink() whose shape
// changed, or a pair whose either half is absent, is exit 1 with a message. A
// checker that passes because its regex matched nothing is worse than no
// checker at all.
//
// usage:  node tools/checks/check-token-parity.mjs      # from repo root
// exit:   0 the two copies agree, 1 anything disagrees or could not be read.
//         Node builtins only - this repo has a standing dependency freeze.

import { readFileSync } from "node:fs";
import { join } from "node:path";

const ROOT = process.cwd();
const CSS_PATH = "frontend/src/app/globals.css";
const TS_PATH = "frontend/src/lib/tokens.ts";

// The contract. Every entry must resolve on BOTH sides; one that does not is a
// finding, never a skip. Add a line here whenever a token is added to both files.
const PAIRS = [
  { ts: "BG", css: "--color-bg" },
  { ts: "SURFACE", css: "--color-surface" },
  { ts: "SURFACE_SOFT", css: "--color-surface-soft" },
  { ts: "INK", css: "--color-text" },
  { ts: "INK_2", css: "--color-ink-2" },
  { ts: "GRAPHITE", css: "--color-graphite" },
  { ts: "PENCIL", css: "--color-pencil" },
  { ts: "PENCIL_DEEP", css: "--color-pencil-deep" },
  { ts: "PENCIL_WASH", css: "--color-pencil-wash" },
  { ts: "PENCIL_WASH_STRONG", css: "--color-pencil-wash-strong" },
  { ts: "PENCIL_ON_INK", css: "--color-pencil-on-ink" },
  { ts: "OK", css: "--color-ok" },
  { ts: "CUT", css: "--color-cut" },
  { ts: "CUT_WASH", css: "--color-cut-wash" },
  { ts: "HIGHLIGHT", css: "--color-highlight" },
  { ts: "NONPHOTO", css: "--color-nonphoto" },
  { ts: "BRAND", css: "--color-brand" },
  // Legacy names: aliases of the pencil, kept so older call sites resolve.
  { ts: "ACCENT", css: "--color-accent" },
  { ts: "ACCENT_DEEP", css: "--color-pencil-deep" },
  { ts: "ACCENT_TINT", css: "--color-pencil-wash" },
  { ts: "ACCENT_TINT_STRONG", css: "--color-pencil-wash-strong" },
  { ts: "ACCENT_ON_INK", css: "--color-pencil-on-ink" },
  // Direct palette tokens
  { ts: "DEEP_SEAGLASS", css: "--color-deep-seaglass" },
  { ts: "SEAGLASS", css: "--color-seaglass" },
  { ts: "AQUA_GREEN", css: "--color-aqua" },
  { ts: "PALE_MINT", css: "--color-pale-mint" },
  { ts: "SEAFOAM", css: "--color-seafoam" },
  { ts: "CREAM", css: "--color-cream" },
  { ts: "CHROME_WARM", css: "--color-chrome-warm" },
  { ts: "CHROME_HIGHLIGHT", css: "--color-chrome-highlight" },
];

// The property ink() must agree with. Named once so the two uses cannot drift.
const INK_CSS = "--color-text";
const BG_CSS = "--color-bg";
const ACCENT_CSS = "--color-accent";

const fail = (lines) => {
  for (const l of lines) console.log(l);
  process.exit(1);
};

function read(relPath) {
  try {
    return readFileSync(join(ROOT, relPath), "utf8");
  } catch (err) {
    fail([
      `FAIL  cannot read ${relPath} (${err.code ?? err.message})`,
      "      Run this from the repo root. If you are already there, half the palette is",
      "      gone or unreadable, which is itself the finding - not a pass.",
    ]);
  }
}

const css = read(CSS_PATH);
const ts = read(TS_PATH);

// ---------- parse globals.css ----------
// One :root block, no nesting inside it, so the first "{" after ":root" and the
// first "}" after that bound it. Anything outside the block is ignored on
// purpose: a --color-* redeclared in a media query or a component scope is not
// the value tokens.ts is claiming to mirror.
const rootMatch = /:root\s*\{/.exec(css);
const openBrace = rootMatch ? rootMatch.index + rootMatch[0].length - 1 : -1;
const closeBrace = openBrace < 0 ? -1 : css.indexOf("}", openBrace);
if (closeBrace < 0) {
  fail([
    `FAIL  no \`:root { ... }\` block found in ${CSS_PATH}`,
    "      The custom properties are the CSS half of the palette. If the block moved or",
    "      was renamed, this parser needs updating - it must not silently check nothing.",
  ]);
}

const cssVars = new Map();
const DECL = /(--color-[A-Za-z0-9-]+)\s*:\s*([^;}]+)[;]?/g;
for (const m of css.slice(openBrace + 1, closeBrace).matchAll(DECL)) {
  cssVars.set(m[1], m[2].trim());
}
if (!cssVars.size) {
  fail([
    `FAIL  the \`:root\` block in ${CSS_PATH} declares no --color-* properties`,
    "      Either the naming convention changed or the block is empty. Both are findings.",
  ]);
}

// ---------- parse tokens.ts ----------
// Exported string constants only: `export const NAME = "value";` in single or
// double quotes. ink() is a function and is handled separately below.
const tsVals = new Map();
const EXPORTED = /export\s+const\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*(?::\s*[^=]+)?=\s*(["'])([^"']*)\2/g;
for (const m of ts.matchAll(EXPORTED)) {
  tsVals.set(m[1], m[3].trim());
}
if (!tsVals.size) {
  fail([
    `FAIL  found no exported string constants in ${TS_PATH}`,
    "      The TS half of the palette parsed as empty, so nothing could be compared.",
    "      If the module's shape changed, this parser must change with it.",
  ]);
}

// ---------- parse the ink() helper ----------
// `return `rgba(32, 30, 29, ${alpha})`;`  - the triple is what must match the
// hex; the interpolated alpha is the caller's business.
const inkMatch = /rgba\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*\$\{\s*alpha\s*\}\s*\)/.exec(ts);
if (!inkMatch) {
  fail([
    `FAIL  could not find the ink() RGB triple in ${TS_PATH}`,
    "      Expected a template literal of the form `rgba(R, G, B, ${alpha})`.",
    "      ink() paints every rule, hairline and muted label on the site; if its shape",
    "      changed, the triple is unchecked, so this is a failure rather than a skip.",
  ]);
}
const inkTriple = [Number(inkMatch[1]), Number(inkMatch[2]), Number(inkMatch[3])];

// `return `rgba(243, 242, 242, ${alpha})`;` - bg() is ink()’s counterpart for
// muted type ON the accent field, where ink would disappear.
const bgMatch = /rgba\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*\$\{\s*alpha\s*\}\s*\)/.exec(
  ts.slice(ts.indexOf("export function bg(")),
);
if (!bgMatch) {
  fail([
    `FAIL  could not find the bg() RGB triple in ${TS_PATH}`,
    "      Expected a template literal of the form `rgba(R, G, B, ${alpha})`.",
    "      bg() paints the muted type on the accent field; if its shape changed, the",
    "      triple is unchecked, so this is a failure rather than a skip.",
  ]);
}
const bgTriple = [Number(bgMatch[1]), Number(bgMatch[2]), Number(bgMatch[3])];

// accent() is ink()’s counterpart for the canvas traversal edges.
const accentMatch = /rgba\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*\$\{\s*alpha\s*\}\s*\)/.exec(
  ts.slice(ts.indexOf("export function accent(")),
);
if (!accentMatch) {
  fail([
    `FAIL  could not find the accent() RGB triple in ${TS_PATH}`,
    "      Expected a template literal of the form `rgba(R, G, B, ${alpha})`.",
    "      accent() paints the canvas traversal edges; if its shape changed the triple",
    "      is unchecked, so this is a failure rather than a skip.",
  ]);
}
const accentTriple = [Number(accentMatch[1]), Number(accentMatch[2]), Number(accentMatch[3])];

// ---------- comparison ----------
// Trim, lowercase, and expand #abc -> #aabbcc so only real differences show.
function normalise(value) {
  const v = value.trim().toLowerCase();
  const short = /^#([0-9a-f])([0-9a-f])([0-9a-f])$/.exec(v);
  return short ? `#${short[1]}${short[1]}${short[2]}${short[2]}${short[3]}${short[3]}` : v;
}

function hexToRgb(value) {
  const m = /^#([0-9a-f]{6})$/.exec(normalise(value));
  if (!m) return null;
  return [0, 2, 4].map((i) => parseInt(m[1].slice(i, i + 2), 16));
}

const findings = [];

for (const { ts: name, css: prop } of PAIRS) {
  const tsValue = tsVals.get(name);
  const cssValue = cssVars.get(prop);
  if (tsValue === undefined || cssValue === undefined) {
    const missing = [];
    if (tsValue === undefined) missing.push(`\`export const ${name}\` in ${TS_PATH}`);
    if (cssValue === undefined) missing.push(`\`${prop}\` in the :root block of ${CSS_PATH}`);
    findings.push({
      what: `${name} <-> ${prop}`,
      lines: [`  missing: ${missing.join(" and ")}`],
      hint: "A pair that cannot be found is unchecked, not clean. Restore it, or update PAIRS in this script.",
    });
    continue;
  }
  if (normalise(tsValue) !== normalise(cssValue)) {
    findings.push({
      what: `${name} <-> ${prop}`,
      lines: [
        `  ${TS_PATH}   ${name} = ${tsValue}`,
        `  ${CSS_PATH}  ${prop}: ${cssValue}`,
      ],
      hint: "The site would render both of these, on different surfaces.",
    });
  }
}

// ink() against --color-text.
const inkHex = cssVars.get(INK_CSS);
if (inkHex === undefined) {
  findings.push({
    what: `ink() <-> ${INK_CSS}`,
    lines: [`  missing: \`${INK_CSS}\` in the :root block of ${CSS_PATH}`],
    hint: "Without it the ink() triple cannot be checked at all.",
  });
} else {
  const rgb = hexToRgb(inkHex);
  if (!rgb) {
    findings.push({
      what: `ink() <-> ${INK_CSS}`,
      lines: [`  ${CSS_PATH}  ${INK_CSS}: ${inkHex}  (not a 3- or 6-digit hex, so it cannot be converted)`],
      hint: "ink() bakes in a literal RGB triple; comparing it needs a hex on the CSS side.",
    });
  } else if (rgb.join(",") !== inkTriple.join(",")) {
    findings.push({
      what: `ink() <-> ${INK_CSS}`,
      lines: [
        `  ${TS_PATH}   ink(alpha) -> rgba(${inkTriple.join(", ")}, \${alpha})`,
        `  ${CSS_PATH}  ${INK_CSS}: ${inkHex}  = rgb(${rgb.join(", ")})`,
      ],
      hint: "Re-inking the body text means editing BOTH files - ink() paints every rule and hairline.",
    });
  }
}

// bg() against --color-bg.
const bgHex = cssVars.get(BG_CSS);
if (bgHex === undefined) {
  findings.push({
    what: `bg() <-> ${BG_CSS}`,
    lines: [`  missing: \`${BG_CSS}\` in the :root block of ${CSS_PATH}`],
    hint: "Without it the bg() triple cannot be checked at all.",
  });
} else {
  const rgb = hexToRgb(bgHex);
  if (!rgb) {
    findings.push({
      what: `bg() <-> ${BG_CSS}`,
      lines: [`  ${CSS_PATH}  ${BG_CSS}: ${bgHex}  (not a 3- or 6-digit hex, so it cannot be converted)`],
      hint: "bg() bakes in a literal RGB triple; comparing it needs a hex on the CSS side.",
    });
  } else if (rgb.join(",") !== bgTriple.join(",")) {
    findings.push({
      what: `bg() <-> ${BG_CSS}`,
      lines: [
        `  ${TS_PATH}   bg(alpha) -> rgba(${bgTriple.join(", ")}, \${alpha})`,
        `  ${CSS_PATH}  ${BG_CSS}: ${bgHex}  = rgb(${rgb.join(", ")})`,
      ],
      hint: "Changing the paper means editing BOTH files - bg() paints type and rules on an ink field.",
    });
  }
}

// accent() against --color-accent.
const accentHex = cssVars.get(ACCENT_CSS);
if (accentHex === undefined) {
  findings.push({
    what: `accent() <-> ${ACCENT_CSS}`,
    lines: [`  missing: \`${ACCENT_CSS}\` in the :root block of ${CSS_PATH}`],
    hint: "Without it the accent() triple cannot be checked at all.",
  });
} else {
  const rgb = hexToRgb(accentHex);
  if (rgb && rgb.join(",") !== accentTriple.join(",")) {
    findings.push({
      what: `accent() <-> ${ACCENT_CSS}`,
      lines: [
        `  ${TS_PATH}   accent(alpha) -> rgba(${accentTriple.join(", ")}, \${alpha})`,
        `  ${CSS_PATH}  ${ACCENT_CSS}: ${accentHex}  = rgb(${rgb.join(", ")})`,
      ],
      hint: "Changing the pencil blue means editing BOTH files - accent() paints the canvas edges.",
    });
  }
}

console.log(
  `${PAIRS.length} documented pair(s) + ink() + bg() + accent(); ` +
    `${cssVars.size} --color-* propert(ies) in ${CSS_PATH}; ` +
    `${tsVals.size} exported constant(s) in ${TS_PATH}.`
);

// A token exported from TS with no entry in PAIRS is unchecked. Not a failure -
// not every constant is a mirrored colour - but it must be visible, or coverage
// rots the way an allowlist does.
for (const name of tsVals.keys()) {
  if (PAIRS.some((p) => p.ts === name)) continue;
  console.log(`[info] ${name} is exported from ${TS_PATH} but is in no documented pair, so it is unchecked.`);
  console.log("       If it mirrors a --color-* property, add it to PAIRS in this script.");
}

if (!findings.length) {
  console.log(`OK - the palette in ${CSS_PATH} and ${TS_PATH} agree, ink(), bg() and accent() included.`);
  process.exit(0);
}

console.log(`\nDRIFT - the two copies of the palette disagree:\n`);
for (const f of findings) {
  console.log(`  [FAIL] ${f.what}`);
  for (const l of f.lines) console.log(`  ${l}`);
  console.log(`         ${f.hint}`);
  console.log("");
}
console.log(`${findings.length} mismatch(es). The palette is written twice because canvas, Satori and SVG`);
console.log("attributes cannot resolve var() - see the header of tokens.ts. That is not licence for");
console.log("the two to differ: pick the intended value and put it in BOTH files.");
process.exit(1);
