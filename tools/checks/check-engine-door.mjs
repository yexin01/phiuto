#!/usr/bin/env node
// tools/checks/check-engine-door.mjs - does every request to the lead engine still go through one door?
//
// WHY THIS EXISTS. engineClient.ts was "the scout's one door to the lead engine" (ADR-0013): the
// site stays static, and everything that talks to a backend is in one file. Ask Phiuto needs a POST
// and a second stream, so the door became two files: engineClient.ts, and agent/chatClient.ts,
// which may use the primitives engineClient.ts exports (call, writeInit, failure, isRecord) and is
// the only other module allowed to open a stream. A third place that calls fetch or opens an
// EventSource under app/scout/ is a second, unreviewed way to reach the engine (the wallet, the
// CSRF header, cleanWire and the 15 s deadline all live in the first door).
//
// WHAT IT CHECKS. Every .ts, .tsx, .js and .mjs file under frontend/src/app/scout/ (agent/** too):
//   1. `fetch(` and `EventSource` appear only in engineClient.ts and agent/chatClient.ts.
//   2. No string with a scheme (`://`) appears under agent/: verify-build-output.sh reads hostnames
//      out of the shipped bundle against tools/guard/build-output-hosts.txt (a HARD STOP file), so
//      a literal that slips in turns that gate red.
//      A quoted `mailto:`, `tel:`, `sms:`, `javascript:`, `data:` or `vbscript:` (any case) is refused
//      under agent/ for the same reason: no link of the agent's own is ever built from text.
//   3. `XMLHttpRequest`, `WebSocket` and `sendBeacon` appear only in those two files either.
//   4. The four primitives engineClient.ts exports for the door (call, writeInit, failure, isRecord) are
//      imported only by agent/chatClient.ts, in any static form: `import {..}`, `import * as x`,
//      `export {..} from`, `export * from` (a re-export is an import), with a .ts/.tsx/.js/.mjs or no extension.
// Residual, by design: this is a lexical check. NOT SEEN: an aliased `const f = fetch`, computed property
// access (`window["fetch"]`, `globalThis[name]`), a dynamic `import("./engineClient")`, `require`, a
// handler passed by name, and a specifier that reaches engineClient through another barrel file; a string literal that contains `/*` can hide the lines up to the next `*/`.
// Block comments and whole-line `//` comments are stripped first, so prose that names `new
// EventSource` (live.ts) does not trip it; a trailing `// ...` comment is NOT stripped, so a false
// positive fails closed. Files outside app/scout (opengraph-image.tsx's build-time font fetch) are
// not looked at.
//
// usage:  node tools/checks/check-engine-door.mjs [--root <repo>]    # from the repo root
// exit:   0 clean, 1 findings, 2 not run from a repo root. Node builtins only.
// It lives in tools/checks/, not tools/guard/ (a HARD STOP path about the supply chain).

import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join, relative, sep } from "node:path";

const at = process.argv.indexOf("--root");
const ROOT = at > 0 && process.argv[at + 1] ? process.argv[at + 1] : process.cwd();
const SCOUT = join(ROOT, "frontend", "src", "app", "scout");
const DOOR = new Set(["engineClient.ts", "agent/chatClient.ts"]);
const PRIMITIVES = new Set(["call", "writeInit", "failure", "isRecord"]);
/** A quoted literal on one line: "...", '...' or `...` (linear: the alternatives never overlap). */
const STRING_LITERAL = /"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*'|`(?:[^`\\\n]|\\.)*`/g;
/** A link-scheme word inside a literal (an object key such as `data:` is not inside one). */
const SCHEME_WORDS = /\b(?:mailto|tel|sms|javascript|data|vbscript):/i;
const OTHER_TRANSPORTS = /\b(?:XMLHttpRequest|WebSocket|sendBeacon)\b/;
/** `import`/`export` of `{ a, b as c }`, `* as x` or `*` from "<anything>engineClient" (extensionless, .ts, .tsx, .js or .mjs; several lines allowed). */
const ENGINE_IMPORT = /\b(?:import|export)\s+(?:type\s+)?(?:\{([^}]*)\}|\*(?:\s+as\s+\w+)?)\s*from\s*["'][^"']*\bengineClient(?:\.(?:ts|tsx|js|mjs))?["']/g;

if (!existsSync(SCOUT)) {
  console.error("check-engine-door: frontend/src/app/scout not found; run from the repo root (or pass --root)");
  process.exit(2);
}

/** Comments blanked, line numbers kept. */
function code(src) {
  return src.replace(/\/\*[\s\S]*?\*\//g, (m) => m.replace(/[^\n]/g, " ")).replace(/^[ \t]*\/\/.*$/gm, "");
}

function* files(dir) {
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) yield* files(path);
    else if (/\.(ts|tsx|js|mjs)$/.test(entry.name)) yield path;
  }
}

/** Findings for the door's primitives imported by a file that is not the door. */
function importFindings(rel, src) {
  if (rel === "agent/chatClient.ts" || rel === "engineClient.ts") return [];
  const out = [];
  for (const m of src.matchAll(ENGINE_IMPORT)) {
    const names = m[1] === undefined ? ["*"] : m[1].split(",").map((n) => (n.trim().split(/\s+as\s+/)[0] ?? "").replace(/^type\s+/, "")).filter(Boolean);
    const hit = names.filter((n) => n === "*" || PRIMITIVES.has(n));
    if (hit.length) out.push(`${rel}:${src.slice(0, m.index).split("\n").length}  ->  imports ${hit.join(", ")} from engineClient  (only agent/chatClient.ts may use the door's primitives)`);
  }
  return out;
}

/** Findings for one code line (comments already blanked). */
function lineFindings(rel, line, where) {
  const out = [];
  if (!DOOR.has(rel)) {
    if (OTHER_TRANSPORTS.test(line)) out.push(`${where}  ->  XMLHttpRequest, WebSocket or sendBeacon  (only engineClient.ts and agent/chatClient.ts may reach the engine)`);
    if (/\bfetch\s*\(/.test(line)) out.push(`${where}  ->  fetch(  (only engineClient.ts and agent/chatClient.ts may call the engine)`);
    if (/\bEventSource\b/.test(line)) out.push(`${where}  ->  EventSource  (only engineClient.ts and agent/chatClient.ts may open a stream)`);
  }
  if (rel.startsWith("agent/") && line.includes("://")) out.push(`${where}  ->  a scheme literal  (verify-build-output.sh reads hosts out of the bundle)`);
  if (rel.startsWith("agent/") && [...line.matchAll(STRING_LITERAL)].some((m) => SCHEME_WORDS.test(m[0]))) out.push(`${where}  ->  a mailto:, tel:, sms:, javascript:, data: or vbscript: literal  (a link scheme the agent must never write)`);
  return out;
}

const findings = [];
let scanned = 0;
for (const path of files(SCOUT)) {
  const rel = relative(SCOUT, path).split(sep).join("/");
  scanned += 1;
  const src = code(readFileSync(path, "utf8"));
  findings.push(...importFindings(rel, src));
  src.split("\n").forEach((line, i) => findings.push(...lineFindings(rel, line, `${rel}:${i + 1}`)));
}

for (const f of findings) console.log(f);
console.log(findings.length ? `check-engine-door: ${findings.length} finding(s) in ${scanned} files` : `check-engine-door: ok (${scanned} files under app/scout)`);
process.exit(findings.length ? 1 : 0);
