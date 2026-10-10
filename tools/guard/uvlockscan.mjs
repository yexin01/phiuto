/* tools/guard/uvlockscan.mjs
 *
 * Offline audit of a uv.lock + pyproject.toml pair, read as git BLOBS (the
 * bytes actually being committed), never from the working tree. Node built-ins
 * only - no import of any package, no network, no site-packages.
 *
 * The Python counterpart to lockscan.js. Two deliberate differences:
 *   - PyPI has no "scripts" field. The install-time code-execution risk is an
 *     SDIST, whose setup.py / PEP 517 build hooks run on install. So the
 *     INSTALL_SCRIPT analogue is SDIST_ONLY, and `uv sync --no-build` is the
 *     `--ignore-scripts` analogue.
 *   - uv.lock embeds `upload-time` per artifact, so the release-age cooldown
 *     runs OFFLINE here. lock-cooldown.mjs must fetch it from the registry.
 *     The timestamp is self-reported by the file under audit, so CI should
 *     still cross-check against PyPI's JSON API - see docs/SUPPLY-CHAIN.md.
 *
 * argv: oldLock newLock oldManifest newManifest cooldownAck sdistAllow label mode
 *       ("-" means "no baseline available")
 *
 * Two ack files, deliberately, mirroring an asymmetry the npm side already has:
 * acking a young version costs a DELAY, so cooldown-ack.txt stays outside
 * SHA256SUMS; permitting an sdist costs CODE EXECUTION at install time, so that
 * lives in allow-install-scripts.txt, which is hashed - appending to it is a
 * manifest change someone has to declare.
 * exit 0 = clean, 1 = refuse.
 */
import fs from 'node:fs';

const [oldLockP, newLockP, oldPyP, newPyP, ackP, sdistP, LABEL, MODE] = process.argv.slice(2);
const REGISTRY = 'https://pypi.org/simple';
const SHA256 = /^sha256:[0-9a-f]{64}$/;
const COOLDOWN_DAYS = 14;
const KNOWN_LOCK_VERSIONS = [1];

let failed = 0;
const fail = (code, msg) => { failed = 1; console.error(`  BLOCK  [${code}] ${LABEL}: ${msg}`); };
const warn = (code, msg) => console.error(`  warn   [${code}] ${LABEL}: ${msg}`);
const info = (msg) => console.error(`  info   ${LABEL}: ${msg}`);

/* ------------------------------------------------------------------ TOML --
 * Node has no built-in TOML parser and the guard takes no dependencies, so
 * this parses the subset uv emits: [[array-of-tables]], [tables], scalars,
 * inline tables and (possibly multi-line) arrays. It is string-aware, so a
 * bracket, brace or # inside a quoted value cannot end a construct early.
 * Anything it does not recognise is a parse error, never a silent skip -
 * a lockfile this cannot read must block, not pass.
 */
function stripComment(line) {
  let q = null, esc = false;
  for (let i = 0; i < line.length; i++) {
    const c = line[i];
    if (esc) { esc = false; continue; }
    if (c === '\\' && q === '"') { esc = true; continue; }
    if (q) { if (c === q) q = null; continue; }
    if (c === '"' || c === "'") { q = c; continue; }
    if (c === '#') return line.slice(0, i);
  }
  return line;
}

// Is every bracket/brace opened on this accumulated text also closed?
function balanced(s) {
  let q = null, esc = false, depth = 0;
  for (const c of s) {
    if (esc) { esc = false; continue; }
    if (c === '\\' && q === '"') { esc = true; continue; }
    if (q) { if (c === q) q = null; continue; }
    if (c === '"' || c === "'") { q = c; continue; }
    if (c === '[' || c === '{') depth++;
    else if (c === ']' || c === '}') depth--;
  }
  return q === null && depth <= 0;
}

// Split "a = 1, b = 2" on top-level commas only.
function splitTop(s) {
  const out = []; let buf = '', q = null, esc = false, depth = 0;
  for (const c of s) {
    if (esc) { buf += c; esc = false; continue; }
    if (c === '\\' && q === '"') { buf += c; esc = true; continue; }
    if (q) { buf += c; if (c === q) q = null; continue; }
    if (c === '"' || c === "'") { q = c; buf += c; continue; }
    if (c === '[' || c === '{') depth++;
    if (c === ']' || c === '}') depth--;
    if (c === ',' && depth === 0) { out.push(buf); buf = ''; continue; }
    buf += c;
  }
  if (buf.trim()) out.push(buf);
  return out;
}

function unquote(s) {
  if (s.length >= 2 && s[0] === '"' && s[s.length - 1] === '"') {
    return s.slice(1, -1).replace(/\\(["\\nrt])/g, (_, c) =>
      ({ '"': '"', '\\': '\\', n: '\n', r: '\r', t: '\t' }[c]));
  }
  if (s.length >= 2 && s[0] === "'" && s[s.length - 1] === "'") return s.slice(1, -1);
  return s;
}

function parseValue(raw) {
  const s = raw.trim();
  if (!s) return null;
  if (s[0] === '{') return parseInline(s.slice(1, s.lastIndexOf('}')));
  if (s[0] === '[') return splitTop(s.slice(1, s.lastIndexOf(']'))).map(parseValue);
  if (s[0] === '"' || s[0] === "'") return unquote(s);
  if (s === 'true') return true;
  if (s === 'false') return false;
  if (/^-?\d+$/.test(s)) return parseInt(s, 10);
  return s;
}

function parseInline(body) {
  const o = {};
  for (const part of splitTop(body)) {
    const eq = topEq(part);
    if (eq < 0) continue;
    o[unquote(part.slice(0, eq).trim())] = parseValue(part.slice(eq + 1));
  }
  return o;
}

// Index of the first `=` not inside a string/bracket.
function topEq(s) {
  let q = null, esc = false, depth = 0;
  for (let i = 0; i < s.length; i++) {
    const c = s[i];
    if (esc) { esc = false; continue; }
    if (c === '\\' && q === '"') { esc = true; continue; }
    if (q) { if (c === q) q = null; continue; }
    if (c === '"' || c === "'") { q = c; continue; }
    if (c === '[' || c === '{') depth++;
    else if (c === ']' || c === '}') depth--;
    else if (c === '=' && depth === 0) return i;
  }
  return -1;
}

function parseTOML(text) {
  const root = {};
  let cur = root;
  const lines = text.split(/\r?\n/);
  for (let i = 0; i < lines.length; i++) {
    let line = stripComment(lines[i]).trim();
    if (!line) continue;

    if (line.startsWith('[[') && line.endsWith(']]')) {
      const key = line.slice(2, -2).trim();
      const t = {};
      (root[key] ||= []).push(t);
      cur = t;
      continue;
    }
    if (line.startsWith('[') && line.endsWith(']')) {
      const key = line.slice(1, -1).trim();
      // Nested tables ([package.metadata]) attach to the last array entry so
      // their keys never leak into the package object and look like fields.
      const owner = root[key.split('.')[0]];
      cur = (Array.isArray(owner) && owner.length) ? (owner[owner.length - 1][key] ||= {})
                                                   : (root[key] ||= {});
      continue;
    }

    // A value may span lines (wheels = [ ... ]); accumulate until balanced.
    let guard = 0;
    while (!balanced(line) && i + 1 < lines.length) {
      line += '\n' + stripComment(lines[++i]).trim();
      if (++guard > 100000) throw new Error('runaway multi-line value');
    }
    if (!balanced(line)) throw new Error(`unterminated value near line ${i + 1}`);

    const eq = topEq(line);
    if (eq < 0) throw new Error(`unparseable line ${i + 1}: ${line.slice(0, 60)}`);
    cur[unquote(line.slice(0, eq).trim())] = parseValue(line.slice(eq + 1));
  }
  return root;
}

/* ------------------------------------------------------------------ read -- */
function readTOML(p, what) {
  if (!p || p === '-') return null;
  let text;
  try { text = fs.readFileSync(p, 'utf8'); } catch { return null; }
  if (!text.trim()) return null;
  try { return parseTOML(text); }
  catch (e) {
    fail('UVLOCK_PARSE', `${what} is not parseable TOML (${e.message}). A lockfile this cannot read is not a lockfile it can vouch for.`);
    return undefined;              // distinct from null: parsed-and-failed
  }
}

const readAcks = (p) => new Set(
  (p && p !== '-' && fs.existsSync(p) ? fs.readFileSync(p, 'utf8') : '')
    .split('\n').map(l => l.replace(/#.*/, '').trim()).filter(Boolean));
const acks = readAcks(ackP);        // cooldown-ack.txt   - hashed (SHA256SUMS), costs a delay
const sdistAcks = readAcks(sdistP); // allow-install-scripts.txt - hashed, costs execution

const newLock = readTOML(newLockP, 'uv.lock');
const oldLock = readTOML(oldLockP, 'the baseline uv.lock');
const newPy   = readTOML(newPyP, 'pyproject.toml');
const oldPy   = readTOML(oldPyP, 'the baseline pyproject.toml');
if (newLock === undefined || oldLock === undefined) process.exit(1);
if (!newLock) process.exit(0);      // no uv.lock here - nothing to audit

/* ----------------------------------------------------------------- shape -- */
const pkgs = Array.isArray(newLock.package) ? newLock.package : [];
if (!KNOWN_LOCK_VERSIONS.includes(newLock.version))
  fail('UVLOCK_VERSION', `lock format version ${JSON.stringify(newLock.version)} is not one this guard knows (${KNOWN_LOCK_VERSIONS.join(', ')}). Re-read the checks below before trusting them.`);
if (!pkgs.length)
  fail('UVLOCK_EMPTY', 'no [[package]] entries. An empty lockfile pins nothing.');

const oldPkgs = new Map();
if (oldLock && Array.isArray(oldLock.package))
  for (const p of oldLock.package) oldPkgs.set(p.name, p);
if (oldPkgs.size && pkgs.length < oldPkgs.size * 0.5)
  fail('UVLOCK_SHRANK', `${oldPkgs.size} packages -> ${pkgs.length}. A lockfile that halves was probably regenerated against the wrong index.`);

const artifactsOf = (p) => [
  ...(p.sdist ? [{ ...p.sdist, kind: 'sdist' }] : []),
  ...(Array.isArray(p.wheels) ? p.wheels.map(w => ({ ...w, kind: 'wheel' })) : []),
];

const now = Date.now();
for (const p of pkgs) {
  const id = `${p.name}@${p.version}`;

  // 1. registry provenance - a git/directory/url source routes around every
  //    check below, exactly as a `git+`/`file:` npm specifier does.
  const src = p.source || {};
  if (src.registry === undefined) {
    if (src.virtual !== undefined || src.editable !== undefined) continue;   // the project itself
    fail('BAD_SOURCE', `${id} resolves from ${JSON.stringify(src)}, not a registry. A git, directory or URL source is fetched with no hash pinning and no release history.`);
    continue;
  }
  if (src.registry !== REGISTRY)
    fail('BAD_SOURCE', `${id} resolves from ${src.registry}, not ${REGISTRY}. One redirected index re-points every future install.`);

  const arts = artifactsOf(p);
  if (!arts.length) { fail('NO_ARTIFACT', `${id} pins no sdist and no wheel.`); continue; }

  // 2. every artifact hash-pinned with sha256
  for (const a of arts) {
    if (!a.hash) fail('NO_HASH', `${id} has a ${a.kind} with no hash. Nothing verifies what gets downloaded.`);
    else if (!SHA256.test(a.hash)) fail('WEAK_HASH', `${id} ${a.kind} hash is ${String(a.hash).slice(0, 24)}..., not sha256:<64 hex>.`);
  }

  // 3. sdist-only => pip/uv builds from source => setup.py and PEP 517 hooks
  //    execute on install. This is lockscan.js's INSTALL_SCRIPT, in Python form.
  const hasWheel = arts.some(a => a.kind === 'wheel');
  if (!hasWheel) {
    if (sdistAcks.has(`sdist:${id}`))
      warn('SDIST_ONLY', `${id} builds from source (allowed in ${sdistP}).`);
    else
      fail('SDIST_ONLY', `${id} ships no wheel, so installing it runs its setup.py / PEP 517 build hooks. Inspect it WITHOUT installing (uv pip download --no-deps --no-binary :all: ${p.name}==${p.version}), then add the exact line  sdist:${id}  to ${sdistP} - which is inside SHA256SUMS, so the manifest must be regenerated in the same commit - or pin a version that publishes a wheel.`);
  }

  // 4. release-age cooldown - offline, from the lockfile's own upload-time.
  //    Only for versions this change INTRODUCES; an existing pin is not re-aged.
  const prior = oldPkgs.get(p.name);
  const isNewVersion = !prior || prior.version !== p.version;
  // No baseline in `staged` mode means this commit INTRODUCES the lockfile, so
  // every pin in it is newly introduced and every one must be aged. Without
  // this, the first backend commit - the one that lands the whole tree at once
  // - would be the only commit that never gets a cooldown check, which is
  // precisely the commit that most needs one. CI reaches the same commit in `range` mode, with
  // no baseline lock because the base commit had none — it must be aged there too (2026-09-29;
  // before, only the local hook did). In `tracked` mode with no baseline, skip: re-aging an established tree on every run would block for
  // ever on a package that is merely young, not suspect.
  if (isNewVersion && (oldLock || MODE !== 'tracked')) {
    let youngest = null;
    for (const a of arts) {
      const t = Date.parse(a['upload-time'] || '');
      if (!Number.isNaN(t)) youngest = youngest === null ? t : Math.max(youngest, t);
    }
    if (youngest === null) {
      if (acks.has(`pypi:${id}`)) warn('NO_UPLOAD_TIME', `${id} carries no upload-time (acked in ${ackP}).`);
      else fail('NO_UPLOAD_TIME', `${id} is new in this change and carries no upload-time, so its age cannot be checked offline. Pin a version whose lock entry has one, or - if the index simply omits it - add  pypi:${id}  to ${ackP} after checking its release date by hand.`);
    } else {
      const ageDays = (now - youngest) / 86400000;
      if (ageDays < COOLDOWN_DAYS) {
        if (acks.has(`pypi:${id}`))
          warn('COOLDOWN', `${id} is ${ageDays.toFixed(1)}d old (acked in ${ackP}).`);
        else
          fail('COOLDOWN', `${id} was published ${ageDays.toFixed(1)} days ago (minimum ${COOLDOWN_DAYS}). A compromised release is usually caught within hours; two weeks is the detection window. Pin an older version, or - only for an urgent security fix - add  pypi:${id}  to ${ackP}.`);
      }
    }
  }

  // 5. same version, different bytes: an unpublish-republish or local tampering.
  if (prior && prior.version === p.version) {
    const h = (x) => artifactsOf(x).map(a => a.hash).filter(Boolean).sort().join(',');
    if (h(prior) && h(p) && h(prior) !== h(p))
      fail('UVLOCK_REHASH', `${id} is the SAME VERSION but its artifact hashes changed. PyPI does not permit re-uploading a file, so this is a republish after a delete, or an edited lockfile. Do not ack this - investigate it.`);
  }
}

/* ------------------------------------------------- manifest vs lock, deltas */
const directOf = (py) => {
  const d = py?.project?.dependencies;
  if (!Array.isArray(d)) return new Set();
  // "httpx>=0.28,<1" -> "httpx"; extras and markers stripped.
  return new Set(d.map(s => String(s).split(/[<>=!~\[;\s]/)[0].trim().toLowerCase()).filter(Boolean));
};
const newDirect = directOf(newPy);
const oldDirect = directOf(oldPy);
const locked = new Set(pkgs.map(p => String(p.name).toLowerCase()));

for (const name of newDirect) {
  const norm = [...locked].some(l => l.replace(/[-_.]+/g, '-') === name.replace(/[-_.]+/g, '-'));
  if (!norm)
    fail('UVLOCK_DESYNC', `pyproject.toml requires "${name}" but uv.lock has no such package. Regenerate:  uv lock`);
}

if (oldPy && newDirect.size) {
  const added = [...newDirect].filter(n => !oldDirect.has(n));
  const allow = (process.env.GUARD_ALLOW_NEW || '').split(/[\s,]+/).filter(Boolean);
  for (const n of added) {
    if (allow.includes(n)) warn('NEW_DIRECT_DEP', `${n} accepted via GUARD_ALLOW_NEW.`);
    else fail('NEW_DIRECT_DEP', `${n} is a new direct dependency. The freeze is a decision, not a formality - get the user's yes, then:  GUARD_ALLOW_NEW="${n}" git commit ...`);
  }
}

if (oldLock) {
  const added = [], moved = [];
  for (const p of pkgs) {
    const prior = oldPkgs.get(p.name);
    if (!prior) added.push(`+ ${p.name}@${p.version}`);
    else if (prior.version !== p.version) moved.push(`~ ${p.name} ${prior.version} -> ${p.version}`);
  }
  const removed = [...oldPkgs.keys()].filter(n => !pkgs.some(p => p.name === n)).map(n => `- ${n}`);
  const delta = [...added, ...moved, ...removed];
  if (delta.length) {
    const line = `${delta.length} package(s) changed:\n         ${delta.join('\n         ')}`;
    if (MODE !== 'staged') info(`UVLOCK_DELTA ${line}`);
    else if (process.env.GUARD_ALLOW_LOCK) warn('UVLOCK_DELTA', `${line}\n         accepted via GUARD_ALLOW_LOCK.`);
    else fail('UVLOCK_DELTA', `${line}\n         Read every line above - a poisoned new version of an existing transitive package looks exactly like a routine bump. Then:  GUARD_ALLOW_LOCK=1 git commit ...`);
  }
}

process.exit(failed ? 1 : 0);
