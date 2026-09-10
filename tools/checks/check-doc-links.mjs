#!/usr/bin/env node
// tools/checks/check-doc-links.mjs - does the prose still point at files that exist?
//
// WHY THIS EXISTS. On 2026-09-10 the authority directory was renamed
// identify/ -> identity/. Nineteen references across .claude/** and docs/ kept
// saying identify/, so every doc that cited the authority pointed at nothing.
// Nothing in this repo noticed, and nothing could have:
//   - there is no test suite, and `next build` never opens a markdown file;
//   - the one habit that would have caught it - a repo-wide grep - SILENTLY
//     SKIPS .claude/, because the search tools honour .gitignore and .claude/
//     is gitignored in full. That is why the rename survived a day of edits.
// So .claude/ is named below as an EXPLICIT root. A gitignore-aware sweep is
// structurally unable to do this job in this repo.
//
// WHAT IT CHECKS
//   md-link      a relative [text](path) or ![alt](path); #anchor and ?query
//                stripped before the existence test.
//   md-link-def  a link reference definition, [label]: path.
//   code-path    a bare backticked `identity/13-architecture-phase-1-goals.md`
//                in prose. Not a link at all - and it is how the identify/
//                break was written, in every one of the 19 places.
//
// HOW A REFERENCE IS RESOLVED. It passes if the target exists relative to ANY
// of: the linking file's own directory, every directory above it up to the repo
// root, and `frontend/` and `frontend/src/`. Not laxity - this is how the repo
// actually writes paths, and each base earns its place:
//   file's dir    `.claude/agents/copy-auditor.md` -> `_shared/severity-format.md`
//   an ancestor   `.claude/commands/orchestrate.md` -> `hooks/agent-heartbeat.sh`
//                 (meaning .claude/hooks/), and a skill's `references/x.md`
//                 cited from inside its own references/ directory
//   repo root     README.md, docs/SUPPLY-CHAIN.md -> `tools/guard/guard.sh`
//   frontend/     the site docs -> `src/lib/site.ts`
//   frontend/src/ the skills -> `lib/site.ts`, `app/sitemap.ts`
// The cost, stated plainly: a reference correct from one base but written for
// another still passes. That buys not flagging ~40 correct references, and
// these docs are read as source text rather than rendered as a linked site, so
// it costs nothing real. What it does NOT excuse is a target that exists under
// no base at all - `identify/13-...md` resolves from none of them, which is
// exactly why this catches the incident above.
//
// THE code-path HEURISTIC, and why it under-reports on purpose. A backticked
// string is treated as a repo path only when ALL of these hold:
//   - it is not inside a markdown link's label. `[`x/y.md`](../a/x/y.md)` is
//     one reference, not two: the label is decoration for a target this script
//     already resolved, and the label alone almost never resolves.
//   - it contains a "/" and ends in a known file extension;
//   - it is built only from [A-Za-z0-9._/-];
//   - it does not start with "-" or "/", and contains no "..".
// The character-class line is the whole precision budget. It rejects globs
// (`tools/guard/*.mjs`), schemes (`https://...`, `mailto:...`), env vars and
// shell sigils (`${CLAUDE_PROJECT_DIR}/x`), file:line citations
// (`.github/workflows/ci.yml:104`), commands with arguments
// (`tools/guard/guard.sh staged`), TS aliases (`@/components/Nav`), bare module
// specifiers (`next/font/local`) and typographic shorthand (`identity/00-14.md`
// written with an en dash). Leading "/" rejects `/product`, a site route rather
// than a file. Requiring an extension rejects this repo's numeric shorthand for
// its own authority docs - `identity/01`, `06`/`08`, `12`.
//
// DIRECTORY REFERENCES ARE NOT CHECKED AT ALL. `backend/`, `design-demo/`,
// `docs/ops/runbooks/`, `.aws/`, `.ssh/`, `graphify-out/` - in this repo a
// trailing-slash reference is almost always conceptual (backend/ does not exist
// and must not; .aws/ is a thing the guard refuses to let into git; the rest are
// runtime output or another repo). Checking them was ~15 false positives and
// zero true ones, so the rule is: a code-path must name a FILE.
// The consequence of all of the above is deliberate: this MISSES a real broken
// reference written in any of those forms. A checker that cries wolf gets muted,
// and a muted checker is worth less than none.
//
// WHAT IT DOES NOT COVER
//   - Fenced code blocks, skipped entirely. They are full of shell one-liners
//     whose arguments look like paths. The identify/ class was in prose, so the
//     fences cost nothing and buy all the precision.
//   - Paths named in .ts/.tsx/.css/.json/.yml source. Only *.md is read.
//   - #anchor validity. The anchor is stripped, never resolved: a link to a
//     real file and a dead heading is clean here.
//   - External links. No network, ever - any scheme is ignored, never fetched.
//   - Whether a reference is CORRECT, only whether the target EXISTS. A doc
//     citing the withdrawn stub docs/backend/IMPLEMENTATION-PLAN.md passes;
//     that rule lives in CLAUDE.md and needs a human.
//   - Case-only mistakes. The filesystem here is case-insensitive, so
//     `identity/01-IDENTITY.md` resolves locally and would break on Linux CI.
//
// usage:  node tools/checks/check-doc-links.mjs [--quiet]     # from repo root
// exit:   0 clean, 1 one or more findings. Zero dependencies, Node builtins only.

import { existsSync, readFileSync, readdirSync } from "node:fs";
import { dirname, join, relative, resolve } from "node:path";

const ROOT = process.cwd();
const QUIET = process.argv.includes("--quiet");

// Roots. .claude/ is here on purpose - see the header.
const DOC_DIRS = ["identity", "docs", ".claude"];
const DOC_FILES = ["README.md", "AGENTS.md", "CLAUDE.md"];

// Never walked, at any depth.
const SKIP_NAMES = new Set([".git", "node_modules", ".next", "repo-example"]);

// NOT WALKED, by repo-relative path. Each is a file nobody may usefully fix, so
// a finding in one can never be acted on - and a check that fails forever on an
// unfixable file is a check people mute.
const EXCLUDED = new Map([
  [".claude/logs", "session transcripts - deliberate snapshots, stale by design"],
  ["docs/backend/archive", "the withdrawn pre-pivot backend spec, preserved verbatim; ~50 of its paths describe a DBOS/Bedrock stack that was never built"],
  [".claude/skills/graphify", "a vendored plugin skill, not authored here; its paths name the graphify-out/ artifacts it creates at runtime"],
]);

// ACCEPTED - reached, resolved, and knowingly allowed to miss. Add a line only
// with a reason you could say out loud; the alternative to a reason is fixing
// the doc. An entry that stops matching anything is reported as stale, so this
// list cannot quietly rot into a list of suppressions nobody remembers.
const ACCEPTED = [
  {
    file: "docs/superpowers/specs/2026-09-07-waitlist-capture-design.md",
    target: "frontend/src/components/WaitlistForm.tsx",
    why: "the spec's own status is 'approved, not yet implemented'; the pivot deleted the form and the site now has no forms at all. There is no correct target to repoint at.",
  },
  {
    file: "docs/superpowers/specs/2026-09-07-waitlist-capture-design.md",
    target: "frontend/src/app/api/waitlist/route.ts",
    why: "same spec, same reason - and this repo has no API routes by design.",
  },
  {
    file: "docs/adr/0002-two-page-site-linkedin-only-cta.md",
    target: "app/api/waitlist/route.ts",
    why: "an ADR records that commit fdc873e DELETED this file. The reference is correct as history; repointing it would falsify the record, and this repo has no API routes by design.",
  },
  {
    file: "docs/adr/0002-two-page-site-linkedin-only-cta.md",
    target: "components/WaitlistForm.tsx",
    why: "same ADR, same deletion. The site has no forms at all now.",
  },
  {
    file: "README.md",
    target: "design-demo/phiuto-pitch-deck/project/modernist.css",
    why: "provenance for the design tokens. The design bundle is deliberately NOT in this repo, so the path names where the values came from, not a file to open.",
  },
];

const rel = (abs) => relative(ROOT, abs).split("\\").join("/");
const used = new Set();
function isAccepted(file, target) {
  const i = ACCEPTED.findIndex((a) => a.file === file && a.target === target);
  if (i < 0) return false;
  used.add(i);
  return true;
}

function walk(dir, out = []) {
  let entries;
  try { entries = readdirSync(dir, { withFileTypes: true }); } catch { return out; }
  for (const e of entries.sort((a, b) => a.name.localeCompare(b.name))) {
    if (SKIP_NAMES.has(e.name)) continue;
    const abs = join(dir, e.name);
    if (EXCLUDED.has(rel(abs))) continue;
    if (e.isDirectory()) walk(abs, out);
    else if (e.isFile() && e.name.endsWith(".md")) out.push(abs);
  }
  return out;
}

const files = [];
const roots = DOC_DIRS.filter((d) => existsSync(join(ROOT, d)));
for (const d of roots) walk(join(ROOT, d), files);
for (const f of DOC_FILES) { const abs = join(ROOT, f); if (existsSync(abs)) files.push(abs); }

// GREEN-WHEN-BLIND IS THE ONE FAILURE THIS MUST NOT HAVE. Every root here is
// resolved against process.cwd(), so run from frontend/ - which is exactly where
// /checks' earlier blocks leave you - this used to scan nothing, print
// "OK - every relative reference resolves" and exit 0. A checker that passes
// because it looked at no files is worse than no checker. So: no roots, or no
// markdown at all, is a failure about the invocation, not a clean tree.
if (!roots.length || !files.length) {
  console.log(`FAIL  found no documentation to scan under ${ROOT}`);
  console.log(`      Expected some of ${DOC_DIRS.join(", ")} - run this from the repo root.`);
  console.log("      If you are already there, the docs are gone, which is itself the finding.");
  process.exit(1);
}

// The linking file's directory, every ancestor up to the repo root, then the two
// app roots the docs quote from. See header.
function basesFor(dir) {
  const out = [];
  for (let d = dir; ; d = dirname(d)) {
    out.push(d);
    if (d === ROOT || dirname(d) === d) break;
  }
  out.push(join(ROOT, "frontend"), join(ROOT, "frontend", "src"));
  return out;
}

// ---------- the code-path heuristic ----------
const EXTS = new Set([
  "md", "mjs", "js", "cjs", "ts", "tsx", "jsx", "json", "sh", "bash", "txt",
  "css", "yml", "yaml", "html", "svg", "png", "ico", "webmanifest", "example",
]);

// ABSENT BY DESIGN. Quoted in blocklists and gitignore prose - the guard exists
// precisely to keep node_modules/, frontend/.env and .vscode/tasks.json OUT of
// git - so their absence is the correct state, not a broken reference.
// .env.example is tracked, so it stays checked.
function absentByDesign(seg, base) {
  if (seg.includes("node_modules") || seg.includes(".next") || seg[0] === ".vscode") return true;
  return /^\.env(\..*)?$/.test(base) && base !== ".env.example";
}

function codePathCandidate(s) {
  if (!s.includes("/")) return null;              // one segment: not a path claim
  if (s.endsWith("/")) return null;               // a directory - see header
  if (!/^[A-Za-z0-9._/-]+$/.test(s)) return null; // the whole precision budget
  if (s.startsWith("-") || s.startsWith("/")) return null; // a flag; a site route
  if (s.includes("..")) return null;              // base-dependent, so unjudgeable
  const seg = s.split("/");
  const base = seg[seg.length - 1];
  if (absentByDesign(seg, base)) return null;
  const dot = base.lastIndexOf(".");
  if (dot < 1 || !EXTS.has(base.slice(dot + 1).toLowerCase())) return null;
  return s;
}

// ---------- extraction ----------
const MD_LINK = /(?:!?\[[^\]\n]*\])\(\s*<?([^)>\s]+)>?(?:\s+(?:"[^"]*"|'[^']*'))?\s*\)/g;
const MD_DEF = /^\s{0,3}\[[^\]\n]+\]:\s*<?([^\s>]+)>?/;
const CODE_SPAN = /`([^`\n]+)`/g;
const FENCE = /^\s{0,3}(```+|~~~+)/;

const isExternal = (t) => /^[A-Za-z][A-Za-z0-9+.-]*:/.test(t) || t.startsWith("//");

function strip(t) {
  const cut = t.split("#")[0].split("?")[0];
  try { return decodeURIComponent(cut); } catch { return cut; }
}

const findings = [];
let nLinks = 0, nPaths = 0, nAccepted = 0;

for (const abs of files) {
  const bases = basesFor(dirname(abs));
  const name = rel(abs);
  const lines = readFileSync(abs, "utf8").split("\n");
  const mine = [];
  const seen = new Set();
  let links = 0, paths = 0, fence = null;

  lines.forEach((line, i) => {
    const f = FENCE.exec(line);
    if (f) { if (!fence) fence = f[1][0]; else if (f[1][0] === fence) fence = null; return; }
    if (fence) return;

    const add = (target, kind) => {
      const key = `${i}|${target}|${kind}`;
      if (seen.has(key)) return;
      seen.add(key);
      if (bases.some((b) => existsSync(resolve(b, target)))) return;
      if (isAccepted(name, target)) { nAccepted++; return; }
      mine.push({ line: i + 1, target, kind });
    };

    for (const m of line.matchAll(MD_LINK)) {
      const raw = m[1];
      if (isExternal(raw) || raw.startsWith("#")) continue;
      const t = strip(raw);
      if (!t) continue;
      links++; add(t, "md-link");
    }
    const def = MD_DEF.exec(line);
    if (def && !isExternal(def[1]) && !def[1].startsWith("#")) {
      const t = strip(def[1]);
      if (t) { links++; add(t, "md-link-def"); }
    }
    // Link constructs removed first: a backticked label is decoration for a
    // target already checked above.
    for (const m of line.replace(MD_LINK, " ").matchAll(CODE_SPAN)) {
      const c = codePathCandidate(m[1].trim());
      if (!c) continue;
      paths++; add(c, "code-path");
    }
  });

  nLinks += links; nPaths += paths;
  if (mine.length) for (const f2 of mine) console.log(`  ${name}:${f2.line}  ->  ${f2.target}  (${f2.kind})`);
  else if (!QUIET) console.log(`  ok  ${name}  (${links} link(s), ${paths} code path(s))`);
  findings.push(...mine);
}

// A suppression that no longer suppresses anything is a lie about the tree.
ACCEPTED.forEach((a, i) => {
  if (used.has(i)) return;
  console.log(`[info] stale acceptance: ${a.file} -> ${a.target} no longer misses. Delete the entry.`);
});

const tally = `${files.length} markdown file(s), ${nLinks} relative link(s), ${nPaths} code path(s)`
  + `; ${EXCLUDED.size} excluded root(s), ${nAccepted} accepted miss(es)`;
if (!findings.length) { console.log(`OK - every relative reference resolves. Scanned ${tally}.`); process.exit(0); }
console.log(`\n${findings.length} broken reference(s). Scanned ${tally}.`);
console.log("Fix the reference, not the prose - and never by repointing at a HARD STOP path.");
process.exit(1);
