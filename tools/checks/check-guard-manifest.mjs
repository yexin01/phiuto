#!/usr/bin/env node
// tools/checks/check-guard-manifest.mjs - is every guard file actually covered
// by the guard's own integrity manifest?
//
// WHY THIS EXISTS. tools/guard/SHA256SUMS is the control that makes every other
// control trustworthy: CI runs `shasum -a 256 -c` against it, so a silent edit
// to guard.sh or a git hook turns the pipeline red. On 2026-09-10 three files
// under tools/guard/ had no entry in it at all. Those three:
//
//   tools/guard/build-output-hosts.txt   the ALLOWLIST of network hosts that may
//     appear in the shipped bundle, read by verify-build-output.sh, which CI runs.
//     Append one hostname and the bundle check passes a payload, with a GREEN CI.
//   tools/guard/cooldown-ack.txt         the exemption list for the 14-day
//     minimum-release-age gate, passed as an argument to lock-cooldown.mjs in
//     .github/workflows/ci.yml. Append one name@version and the only control
//     covering the actual zero-day window is off for that package.
//   tools/guard/verify-installed-tree.js the forensic tool that proves
//     node_modules is what npm shipped. Weaker than the other two - it is run on
//     demand, so a tampered copy lies to you rather than passing a bad commit -
//     but it is still a script the manifest claims to cover and does not.
//
// WHY A DATA FILE MATTERS AS MUCH AS A SCRIPT. Every SCRIPT in tools/guard/ was
// hash-protected. Some of the POLICY DATA was too - secret-patterns.txt,
// allowlist.txt and allow-install-scripts.txt are all in the manifest - so the
// principle was never in dispute; coverage was just incomplete, which is worse,
// because the manifest reads as exhaustive. The two files it missed are the ones
// whose contents decide a CI gate's verdict. A one-line append to a list is
// smaller, quieter and more deniable in review than an edit to control flow, and
// it produces exactly the same outcome: the check runs, reports success, and
// enforces nothing. A policy input that decides pass/fail IS the check. Hashing
// the reader and not the rules it reads protects the honest case and none of the
// interesting ones.
//
// So this script asserts a CLASS, not those three files: every file under
// tools/guard/ and .githooks/ is either in the manifest or in the QUARANTINE
// list below with a stated reason. Adding a fourth data file without a hash
// fails the same way.
//
// WHAT IT DOES NOT DO
//   - It does not verify a single hash. `shasum -a 256 -c tools/guard/SHA256SUMS`
//     does that, and CI already runs it. This is the complementary direction:
//     shasum -c fails on a file the manifest LISTS but disk lacks; this fails on
//     a file disk HAS but the manifest omits. Neither sees the other's class.
//   - It cannot make the manifest honest. Residual risk #2 in
//     docs/SUPPLY-CHAIN.md still stands: one push can update a guard file and
//     the manifest together, and the whole scheme consents.
//   - It says nothing about .github/workflows/**, frontend/vercel.json or
//     .gitignore, which are load-bearing and unhashed by design (the workflows
//     are the thing that runs the manifest check).
//   - It reads the manifest's PATHS only. A malformed line, a duplicate entry
//     or a truncated hash is shasum's business, not this script's.
//
// usage:  node tools/checks/check-guard-manifest.mjs      # from repo root
// exit:   0 clean, 1 one or more unprotected files. Node builtins only.
//
// FIXING A FINDING IS A HARD STOP. tools/guard/** is protected by
// .claude/hard-stop-paths.json: propose the SHA256SUMS addition, state the blast
// radius, wait for approval, then follow .claude/APPROVAL-FLOW.md. Regenerating
// the manifest is the fix; adding the file to QUARANTINE to silence this is not.

import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join, relative } from "node:path";

const ROOT = process.cwd();
const MANIFEST = "tools/guard/SHA256SUMS";
const GUARDED_DIRS = ["tools/guard", ".githooks"];

// QUARANTINE - files that legitimately have no hash of their own.
//
// SHA256SUMS is the only honest entry there can be: a manifest cannot contain
// its own hash, because writing the hash into the file changes the file. Its
// integrity is external - `git log -p tools/guard/SHA256SUMS`, and the fact that
// CI reads it from the same commit it is checking.
//
// Nothing else belongs here. A stray OS file (.DS_Store) should be deleted, not
// quarantined; a new guard data file should be hashed, not quarantined.
const QUARANTINE = [
  { path: MANIFEST, why: "a manifest cannot hash itself - writing the hash in would change the file" },
];

const rel = (abs) => relative(ROOT, abs).split("\\").join("/");

function walk(dir, out = []) {
  let entries;
  try { entries = readdirSync(dir, { withFileTypes: true }); } catch { return out; }
  for (const e of entries.sort((a, b) => a.name.localeCompare(b.name))) {
    const abs = join(dir, e.name);
    if (e.isDirectory()) walk(abs, out);
    else if (e.isFile()) out.push(rel(abs));
  }
  return out;
}

if (!existsSync(join(ROOT, MANIFEST))) {
  console.log(`FAIL  ${MANIFEST} is missing. Run this from the repo root; if you are already there,`);
  console.log("      the guard's integrity manifest is gone, which is itself the finding.");
  process.exit(1);
}

// shasum output is "<64 hex>  <path>" - two spaces, or " *" for binary mode.
const listed = new Set();
let malformed = 0;
for (const line of readFileSync(join(ROOT, MANIFEST), "utf8").split("\n")) {
  if (!line.trim()) continue;
  const m = /^[0-9a-fA-F]{64}\s[\s*](.+)$/.exec(line);
  if (!m) { malformed++; continue; }
  listed.add(m[1].trim().split("\\").join("/"));
}

const quarantined = new Map(QUARANTINE.map((q) => [q.path, q.why]));
const present = [];
for (const d of GUARDED_DIRS) walk(join(ROOT, d), present);

const unprotected = present.filter((p) => !listed.has(p) && !quarantined.has(p));
const stale = [...listed].filter((p) => !existsSync(join(ROOT, p)));

console.log(`${present.length} file(s) under ${GUARDED_DIRS.join(" and ")}; ${listed.size} listed in ${MANIFEST}; ${quarantined.size} quarantined.`);
if (malformed) console.log(`[info] ${malformed} line(s) in the manifest are not "<sha256>  <path>". shasum -c owns that; ignored here.`);
for (const p of stale) {
  console.log(`[info] listed but not on disk: ${p}`);
  console.log("       Not this script's finding - `shasum -a 256 -c` already fails on it. Noted so the two never disagree.");
}

if (!unprotected.length) {
  console.log("OK - every guard file is hashed or explicitly quarantined.");
  process.exit(0);
}

console.log(`\nUNPROTECTED - present on disk, absent from the manifest, so an edit is silent:\n`);
for (const p of unprotected) console.log(`  [FAIL] ${p}`);
console.log(`\n${unprotected.length} unprotected file(s). A data file the guard READS is as load-bearing`);
console.log("as the script that reads it: append one line to an unhashed allowlist and the check");
console.log("still runs, still reports success, and enforces nothing.");
console.log(`\nFix: add each to ${MANIFEST} (and to the regeneration command in docs/SUPPLY-CHAIN.md,`);
console.log("which must name every file the manifest holds). Both are HARD STOP paths - propose the");
console.log("diff, state the blast radius, wait for approval, then .claude/APPROVAL-FLOW.md.");
process.exit(1);
