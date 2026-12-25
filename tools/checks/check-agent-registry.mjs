#!/usr/bin/env node
// tools/checks/check-agent-registry.mjs - do the agent's copy and handlers still obey the rules that
// keep Ask Phiuto from starting a scout, and do its lists still agree with the backend's?
//
// WHY THIS EXISTS. Ask Phiuto acts only through ids in ACTIONS, and the backend holds the canonical
// id list (backend/phiuto/data/agent_actions.json). A handler registered for the Start button would
// let a model-proposed step spend the operator's money; a starter string that drifts from the
// knowledge fixture breaks the route the starter was chosen for. Nothing else compares them.
//
// WHAT RUNS AT FE0 (agent/registry.ts, actions.ts and anchors.ts do not exist yet):
//   (c2) the token `requestSubmit` appears nowhere under frontend/src/app/scout/, and no
//        `useAgentAction(` call's argument text names startRun, scoutAgain, deleteRun, requestSubmit, onSubmit
//        or submit(  (startRun and deleteRun are legitimate in ScoutEntry.tsx and ExportPanel.tsx,
//        which also register handlers, so they are not banned file-wide);
//        RESIDUAL, by design (a lexical check): a handler passed by name, a `)` inside a string, a
//        dispatched `submit` event and a `.click()` on the Start button are not seen; FE2's id-based
//        clause (c) is the real control. The scheme rule (e) is also in check-engine-door.mjs, which owns it;
//        it stays here only because the spec lists it with this script.
//   (e)  no string literal containing `://` under agent/;
//   (f)  the eight starter strings in agent/copy.ts equal backend/tests/fixtures/knowledge/starters.json:
//        in K0's shape {n, page, text} the `front` strings against page "scout" and the `run` strings
//        against page "run", each in `n` order, byte for byte; a bare list of strings or of {text} is
//        compared as a set (SKIPPED until K0 writes the fixture).
// WHAT IT PRINTS AS NOT YET ENFORCED, until FE2 lands registry.ts and actions.ts: (a) every
// data-agent-anchor literal is in ANCHORS and every ANCHORS id appears once (once per file when
// keyed); (b) every ACTIONS anchor is in ANCHORS; (c) every id given to useAgentAction( is in ACTIONS,
// is not guideOnly and does not match start|delete|send; (d) the ACTIONS ids, tiers and guideOnly
// flags equal agent_actions.json, and every DIGEST_SHAPE key is in SCREEN_KEYS of
// backend/phiuto/agent/wire.py. The FE2 plan adds them here, with fixture trees, when the files exist.
//
// usage:  node tools/checks/check-agent-registry.mjs [--root <repo>]    # from the repo root
// exit:   0 clean (SKIPPED and NOT YET lines are not findings), 1 findings, 2 not run from a repo root.
// Node builtins only. It lives in tools/checks/, not tools/guard/ (a HARD STOP path).

import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join, relative, sep } from "node:path";

const at = process.argv.indexOf("--root");
const ROOT = at > 0 && process.argv[at + 1] ? process.argv[at + 1] : process.cwd();
const SCOUT = join(ROOT, "frontend", "src", "app", "scout");
const AGENT = join(SCOUT, "agent");
if (!existsSync(SCOUT)) {
  console.error("check-agent-registry: frontend/src/app/scout not found; run from the repo root (or pass --root)");
  process.exit(2);
}

const findings = [];
const notes = [];
/** Comments blanked, line numbers kept. */
const code = (src) => src.replace(/\/\*[\s\S]*?\*\//g, (m) => m.replace(/[^\n]/g, " ")).replace(/^[ \t]*\/\/.*$/gm, "");
const lineOf = (src, index) => src.slice(0, index).split("\n").length;

function* walk(dir) {
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) yield* walk(path);
    else if (/\.(ts|tsx|js|mjs)$/.test(entry.name)) yield path;
  }
}
/** The text between the parenthesis at `open` and its match. */
function balanced(text, open) {
  let depth = 0;
  for (let i = open; i < text.length; i++) {
    if (text[i] === "(") depth += 1;
    else if (text[i] === ")" && --depth === 0) return text.slice(open + 1, i);
  }
  return text.slice(open + 1);
}

/** (e) and (c2) findings of one file, its comments already blanked. */
function fileFindings(rel, text) {
  const out = [];
  if (rel.startsWith("agent/")) for (const m of text.matchAll(/:\/\//g)) out.push(`${rel}:${lineOf(text, m.index)}  ->  (e) a string with a scheme under agent/`);
  for (const m of text.matchAll(/\brequestSubmit\b/g)) out.push(`${rel}:${lineOf(text, m.index)}  ->  (c2) requestSubmit: the agent must never submit the entry form`);
  for (const m of text.matchAll(/\buseAgentAction\s*\(/g)) {
    if (/startRun|scoutAgain|deleteRun|requestSubmit|onSubmit|\bsubmit\s*\(/.test(balanced(text, m.index + m[0].length - 1))) {
      out.push(`${rel}:${lineOf(text, m.index)}  ->  (c2) a useAgentAction handler that reaches startRun, scoutAgain, deleteRun or a form submit`);
    }
  }
  return out;
}

for (const path of walk(SCOUT)) {
  findings.push(...fileFindings(relative(SCOUT, path).split(sep).join("/"), code(readFileSync(path, "utf8"))));
}

/** The strings of `STARTERS` in copy.ts, split at `run:` into the front set and the run set. */
function startersOfCopy(copyFile) {
  const copy = code(readFileSync(copyFile, "utf8"));
  const block = copy.slice(copy.indexOf("STARTERS"));
  const literal = block.slice(0, block.indexOf("};") + 1);
  const object = literal.slice(literal.indexOf("= {"));
  const split = object.search(/\brun\s*:/);
  const strings = (text) => [...text.matchAll(/"((?:[^"\\]|\\.)*)"/g)].map((m) => JSON.parse(`"${m[1]}"`)).filter((x) => x.includes(" "));
  return { front: strings(object.slice(0, split)), run: strings(object.slice(split)) };
}

/** (f): the K0 shape `{n, page, text}` is compared per page in `n` order; a bare list of strings as a set. */
function startersFindings(mine, rows) {
  if (!rows.every((x) => typeof x.page === "string" && typeof x.n === "number")) {
    const all = [...mine.front, ...mine.run];
    const same = all.length === 8 && [...all].sort().join("\n") === rows.map((x) => x.text).sort().join("\n");
    return same ? [] : [`agent/copy.ts  ->  (f) the starter strings differ from starters.json (${all.length} in copy.ts, ${rows.length} in the fixture)`];
  }
  const page = (name) => rows.filter((x) => x.page === name).sort((a, b) => a.n - b.n).map((x) => x.text);
  const out = [];
  for (const [name, fixture] of [["front", page("scout")], ["run", page("run")]]) {
    if (mine[name].length === 4 && mine[name].join("\n") === fixture.join("\n")) continue;
    out.push(`agent/copy.ts  ->  (f) STARTERS.${name} differs from the "${name === "front" ? "scout" : "run"}" starters of starters.json (${mine[name].length} in copy.ts, ${fixture.length} in the fixture; same strings, same page, same order)`);
  }
  return out;
}

const startersFile = join(ROOT, "backend", "tests", "fixtures", "knowledge", "starters.json");
const copyFile = join(AGENT, "copy.ts");
if (!existsSync(startersFile) || !existsSync(copyFile)) {
  notes.push("SKIPPED (f) starters: backend/tests/fixtures/knowledge/starters.json or agent/copy.ts does not exist yet (K0, FE0)");
} else {
  const json = JSON.parse(readFileSync(startersFile, "utf8"));
  const list = Array.isArray(json) ? json : json?.starters;
  const rows = Array.isArray(list) ? list.map((x) => (typeof x === "string" ? { text: x } : x)) : null;
  if (rows === null || rows.some((x) => typeof x?.text !== "string")) findings.push("starters.json  ->  (f) shape not recognised: expected a list of strings or of {text}; update this check");
  else findings.push(...startersFindings(startersOfCopy(copyFile), rows));
}

const later = ["registry.ts", "actions.ts", "anchors.ts"].filter((f) => existsSync(join(AGENT, f)));
notes.push(later.length ? `NOT YET ENFORCED (a)(b)(c)(d): ${later.join(", ")} now exist; the FE2 plan adds those clauses here` : "NOT YET ENFORCED (a)(b)(c)(d): agent/registry.ts, actions.ts and anchors.ts do not exist yet (FE1, FE2)");

for (const n of notes) console.log(n);
for (const f of findings) console.log(f);
console.log(findings.length ? `check-agent-registry: ${findings.length} finding(s)` : "check-agent-registry: ok");
process.exit(findings.length ? 1 : 0);
