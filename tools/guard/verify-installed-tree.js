'use strict';
/* tools/guard/verify-installed-tree.js
 *
 *   node tools/guard/verify-installed-tree.js frontend
 *
 * Proves the node_modules ALREADY ON DISK is byte-for-byte what npm downloaded,
 * WITHOUT reinstalling anything. npm's content-addressed cache (~/.npm/_cacache)
 * still holds the exact tarball for every installed package; this hashes each
 * cached tarball against the lockfile's sha512, extracts it with /usr/bin/tar,
 * and diffs every file against what is on disk.
 *
 * Node built-ins + /usr/bin/tar. No network. No reinstall. No dependencies.
 *
 * DO NOT run `npm cache verify` before this: it garbage-collects the cache and
 * can delete the very tarballs this check needs. They are the only remaining
 * copy of the evidence.
 */
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const os = require('os');
const { execFileSync } = require('child_process');

const ROOT = path.resolve(process.argv[2] || '.');
const CACHE = process.env.npm_config_cache || path.join(os.homedir(), '.npm/_cacache');
const lock = JSON.parse(fs.readFileSync(path.join(ROOT, 'package-lock.json'), 'utf8'));

const contentPath = i => {
  const [a, b] = i.split('-');
  const h = Buffer.from(b, 'base64').toString('hex');
  return path.join(CACHE, 'content-v2', a, h.slice(0, 2), h.slice(2, 4), h.slice(4));
};
const sha = f => crypto.createHash('sha256').update(fs.readFileSync(f)).digest('hex');

function walk(dir, base, out) {
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    if (e.name === 'node_modules') continue;
    const p = path.join(dir, e.name);
    const rel = base ? base + '/' + e.name : e.name;
    if (e.isSymbolicLink()) { out.set(rel, { p, link: true }); continue; }
    if (e.isDirectory()) walk(p, rel, out);
    else if (e.isFile()) out.set(rel, { p, link: false });
  }
  return out;
}

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'nmverify-'));
const problems = [], uncheckable = [], benign = [];
let checked = 0, notInstalled = 0;
const t0 = Date.now();

try {
  for (const [k, v] of Object.entries(lock.packages || {})) {
    if (!k || !v.integrity || !v.resolved) continue;
    // A lockfile key is attacker-controlled data. Confine it to ROOT before it
    // reaches any filesystem call: a key like "node_modules/../../../.ssh"
    // would otherwise be walked and hashed.
    const dir = path.resolve(ROOT, k);
    if (dir !== ROOT && !dir.startsWith(ROOT + path.sep)) {
      problems.push(`BAD-KEY  ${k} - lockfile key escapes the project root`);
      continue;
    }
    if (!fs.existsSync(dir)) { notInstalled++; continue; }

    const cp = contentPath(v.integrity);
    if (!fs.existsSync(cp)) { uncheckable.push(`${k}: tarball not in the npm cache (pruned or deleted)`); continue; }

    const [algo, b64] = v.integrity.split('-');
    const actual = crypto.createHash(algo).update(fs.readFileSync(cp)).digest('base64');
    if (actual !== b64) { problems.push(`CACHE-CORRUPT ${k}: cached tarball does not hash to the lockfile integrity`); continue; }

    const ex = path.join(tmp, 'x');
    fs.rmSync(ex, { recursive: true, force: true });
    fs.mkdirSync(ex, { recursive: true });
    try { execFileSync('tar', ['-xzf', cp, '-C', ex], { stdio: 'ignore' }); }
    catch (e) { uncheckable.push(`${k}: tar could not extract the cached tarball`); continue; }

    const tops = fs.readdirSync(ex);            // @types/* tarballs do NOT use package/
    const src = path.join(ex, tops.length === 1 ? tops[0] : 'package');
    if (!fs.existsSync(src)) { uncheckable.push(`${k}: unexpected tarball layout`); continue; }

    const want = walk(src, '', new Map());
    const have = walk(dir, '', new Map());
    for (const [rel, w] of want) {
      const h = have.get(rel);
      if (!h) { problems.push(`MISSING  ${k}/${rel}`); continue; }
      if (h.link !== w.link) { problems.push(`TYPE-CHANGED ${k}/${rel} (file <-> symlink)`); have.delete(rel); continue; }
      if (!w.link && sha(w.p) !== sha(h.p)) problems.push(`MODIFIED ${k}/${rel}`);
      have.delete(rel);
    }
    for (const rel of have.keys()) {
      // macOS Finder/iCloud copy artefacts: "package 2.json", "LICENSE 2".
      if (/(^| )\d+(\.[A-Za-z0-9]+)?$/.test(rel.split('/').pop()) && / \d+(\.|$)/.test(rel)) {
        benign.push(`${k}/${rel}`);
      } else {
        problems.push(`EXTRA    ${k}/${rel}`);
      }
    }
    checked++;
  }

  // Anything on disk that the lockfile does not list at all.
  const nm = path.join(ROOT, 'node_modules');
  if (fs.existsSync(nm)) {
    const scan = (d, prefix) => {
      for (const e of fs.readdirSync(d, { withFileTypes: true })) {
        if (!e.isDirectory() || e.name === '.bin') continue;
        const p = path.join(d, e.name);
        if (e.name.startsWith('@')) { scan(p, prefix + e.name + '/'); continue; }
        const key = path.relative(ROOT, p);
        if (fs.existsSync(path.join(p, 'package.json')) && !(key in (lock.packages || {}))) {
          problems.push(`UNLISTED ${key} - a package directory with no lockfile entry`);
        }
        const nested = path.join(p, 'node_modules');
        if (fs.existsSync(nested)) scan(nested, '');
      }
    };
    scan(nm, '');
  }
} finally {
  fs.rmSync(tmp, { recursive: true, force: true });
}

console.log(`installed-tree: ${checked} package(s) verified byte-for-byte against their cached tarballs in ${((Date.now() - t0) / 1000).toFixed(1)}s (${notInstalled} lockfile entries not installed on this platform)`);
if (benign.length) {
  console.log(`installed-tree: ${benign.length} benign macOS duplicate-name artefact(s) ("file 2.ext"), harmless - delete them to get a fully clean run:`);
  benign.slice(0, 20).forEach(b => console.log('   . ' + b));
}
if (uncheckable.length) {
  console.error(`installed-tree: FAILED COVERAGE - ${uncheckable.length} package(s) could NOT be checked.`);
  console.error(`  A missing cache entry is not a pass: deleting the cached tarball for a package you tampered with is the obvious way to defeat this check.`);
  uncheckable.slice(0, 20).forEach(u => console.error('   ? ' + u));
}
if (problems.length) {
  console.error(`installed-tree: ${problems.length} discrepancy(ies):`);
  problems.slice(0, 60).forEach(p => console.error('   x ' + p));
}
process.exit(problems.length ? 1 : (uncheckable.length ? 2 : 0));
