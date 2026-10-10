// The scout id comes from the URL fragment in ONE module only (controller ruling 2026-10-09):
// scoutId.ts. No other file under agent/ (nor layout.tsx) may read the fragment or the full URL,
// and the one reader accepts only 32 lowercase hex, else null. Sources are scanned as text
// (scoutId.ts imports next/navigation, which node cannot load).
// Run from the repo root: node --test tools/checks/agent/scoutId.test.ts
// Mutations that must turn it red:
//   C `location.hash` added to another agent file; D scoutId.ts returns the raw fragment.
//   seen red 2026-10-09 (scratch copy): C (window.location.hash appended to chatClient.ts)
//   seen red 2026-10-09 (scratch copy): D
//   F (FE0b-FIX), each appended alone to a scratch copy of chatClient.ts:
//   seen red 2026-10-09 (scratch copy): F1 `location["hash"]`
//   seen red 2026-10-09 (scratch copy): F2 `String(location)`
//   seen red 2026-10-09 (scratch copy): F3 `document.baseURI`
//   seen red 2026-10-09 (scratch copy): F4 `window.top.location`; F4b `window.top?.location`
//   seen red 2026-10-09 (scratch copy): F5 `window.parent.location`
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const SCOUT = fileURLToPath(new URL("../../../frontend/src/app/scout/", import.meta.url));
const AGENT = join(SCOUT, "agent");
const strip = (s: string): string => s.replace(/\/\*[\s\S]*?\*\//g, (m) => m.replace(/[^\n]/g, " ")).replace(/^[ \t]*\/\/.*$/gm, "");

function* walk(dir: string): Generator<string> {
  for (const e of readdirSync(dir, { withFileTypes: true })) {
    const path = join(dir, e.name);
    if (e.isDirectory()) yield* walk(path);
    else if (/\.(ts|tsx)$/.test(e.name)) yield path;
  }
}
const all = [...walk(AGENT), ...(existsSync(join(SCOUT, "layout.tsx")) ? [join(SCOUT, "layout.tsx")] : [])];
// A HEURISTIC over source text, not a proof: it names the ways to read the URL that a reviewer would expect (FE0b lane
// review, Minor 5 added the bracket read, String(location), document.baseURI/documentURI, and another frame's location).
const READS_URL = new RegExp(
  [
    /\blocation\s*\??\.\s*(hash|href|toString)\b/, // `?.` too
    /\blocation\s*(\?\.\s*)?\[/, // location["hash"]
    /\bString\s*\(\s*(window\s*\??\.\s*)?location\b/, // String(location)
    /\bdocument\s*\??\.\s*(URL|baseURI|documentURI)\b/,
    /\bwindow\s*\??\.\s*location\b/,
    /\b(top|parent|opener|frames|self|globalThis)\s*\??\.\s*location\b/, // window.top.location, window.parent?.location
    /\buseSearchParams\b/,
  ]
    .map((r) => r.source)
    .join("|"),
);

test("only scoutId.ts reads the fragment or the full URL", () => {
  assert.ok(all.length >= 5);
  for (const path of all) {
    const rel = relative(SCOUT, path);
    if (rel === join("agent", "scoutId.ts")) continue;
    assert.doesNotMatch(strip(readFileSync(path, "utf8")), READS_URL, `${rel} reads the URL`); // mutant C
  }
});

test("scoutId.ts reads the fragment, accepts only a checked id and otherwise gives null", () => {
  const src = strip(readFileSync(join(AGENT, "scoutId.ts"), "utf8"));
  assert.match(src, /isScoutId\(hash\) \? hash : null/); // mutant D: the raw fragment
  assert.doesNotMatch(src, /console\.|localStorage|sessionStorage|document\.cookie/);
});

test("the shared checker is exactly 32 lowercase hex", () => {
  const text = readFileSync(join(SCOUT, "types.ts"), "utf8");
  const m = /SCOUT_ID = (\/\^[^\n]*\$\/);/.exec(text);
  assert.ok(m, "SCOUT_ID not found");
  const re = new RegExp((m[1] as string).slice(1, -1));
  const good = "0123456789abcdef".repeat(2);
  assert.ok(re.test(good));
  for (const bad of ["", good.slice(1), `${good}0`, good.toUpperCase(), `${good.slice(1)}g`, ` ${good}`, `${good}\n`, `${good}&x=1`]) {
    assert.ok(!re.test(bad), JSON.stringify(bad));
  }
});
