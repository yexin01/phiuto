#!/usr/bin/env node
// Design rules from docs/PRODUCT-DESIGN-REBUILD-PLAN.md section 7.6, enforced on frontend/src:
//   - no uppercase text outside the rubber stamp (.stamp, .lp-stamp, the stamp in global-error.tsx)
//   - no backdrop-filter (glass is banned)
//   - no gradients (linear, radial, conic)
//   - no arrow glyph appended to a link or button label
// Not enforced here: " · " joins and text-vs-ground contrast (check-token-parity.mjs covers the palette).
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";

const ROOT = new URL("../../frontend/src", import.meta.url).pathname;
const STAMP_FILES = new Set(["app/global-error.tsx"]);
const hits = [];

function walk(dir) {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) walk(p);
    else if (/\.(tsx?|css)$/.test(name)) scan(p);
  }
}

function scan(file) {
  const rel = relative(ROOT, file);
  const lines = readFileSync(file, "utf8").split("\n");
  let selector = "";
  lines.forEach((line, i) => {
    const at = `${rel}:${i + 1}`;
    if (rel.endsWith(".css")) {
      if (/\{\s*$/.test(line) && !line.trim().startsWith("@keyframes")) selector = line;
    }
    const code = line.replace(/\/\*.*?\*\//g, "");
    if (/^\s*(\/\/|\*)/.test(code)) return;
    if (/text-transform:\s*uppercase|textTransform:\s*["']uppercase["']/.test(code)) {
      const stamp = STAMP_FILES.has(rel) || /stamp/.test(selector);
      if (!stamp) hits.push(`${at} uppercase text outside the stamp`);
    }
    if (/backdrop-?filter/i.test(code)) hits.push(`${at} backdrop-filter`);
    if (/(linear|radial|conic)-gradient\(/.test(code)) hits.push(`${at} gradient`);
    if (/[↗→]\s*(<|$)/.test(code) && !/replace\(|=>/.test(code)) hits.push(`${at} arrow glyph appended to a label`);
  });
}

walk(ROOT);
if (hits.length) {
  console.error(`design rules: ${hits.length} hit(s)\n` + hits.join("\n"));
  process.exit(1);
}
console.log("OK - no uppercase outside the stamp, no backdrop-filter, no gradient, no appended arrow glyph in frontend/src.");
