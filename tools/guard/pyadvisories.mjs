#!/usr/bin/env node
/* tools/guard/pyadvisories.mjs - known-vulnerability check for the PyPI packages a uv.lock pins.
 *
 *   node pyadvisories.mjs <uv.lock> [advisory-ack.txt]     check a lockfile
 *   node pyadvisories.mjs --selftest                        prove the logic, no network
 *
 * Why it exists: `npm audit` covers the site; nothing covered the backend, whose lxml, curl-cffi,
 * starlette, h11, uvicorn and pinned Chromium parse pages an anonymous visitor chose. The lock is
 * frozen on purpose (pyproject.toml `exclude-newer`), so a disclosure published after the freeze
 * would otherwise never surface.
 *
 * What it sends: ONE request to https://api.osv.dev/v1/querybatch carrying package NAMES and
 * VERSIONS from the lockfile (public open-source packages), nothing else - no code, no repo path,
 * no token. Node built-ins only; no dependency; runs no code from the packages it reads.
 *
 * Exit codes (callers treat them differently, see the workflows):
 *   0  no advisory, or every advisory has a live entry in advisory-ack.txt
 *   1  at least one advisory is not acknowledged (or an acknowledgement has expired)
 *   2  a LOCAL fault: unreadable input, an ack line it cannot parse, a lock with no registry packages.
 *      Retrying will not help; a person must fix the file. Always a failure.
 *   3  could not ask OSV (network, HTTP status, timeout, malformed answer) - NOTHING was checked.
 *      ci.yml warns on this (a third party's outage must not redden every push); audit.yml fails.
 *
 * advisory-ack.txt, one per line:   <ADVISORY-ID> <YYYY-MM-DD expiry> <reason, said out loud>
 * An acknowledgement is valid THROUGH its expiry date (UTC) and gone the day after: an accepted risk
 * is revisited, not forgotten.
 * The file is in SHA256SUMS - acknowledging a vulnerability is a reviewed change.
 */
import fs from 'node:fs';
import { fileURLToPath } from 'node:url';

const OSV = 'https://api.osv.dev/v1/querybatch';
const BATCH = 500;
const TIMEOUT_MS = 20000;

/* ------------------------------------------------------------------ lock -- */
/** [{name, version}] for every registry package in a uv.lock. The project itself
 *  (`source = { virtual = "." }`) and path/git sources are not on PyPI and are skipped. */
export function parseLock(text) {
  const pkgs = [];
  let cur = null;
  for (const raw of String(text).split('\n')) {
    const line = raw.trim();
    if (line === '[[package]]') { cur = {}; pkgs.push(cur); continue; }
    if (line.startsWith('[')) { cur = null; continue; }     // [package.metadata], [[package.wheels]]...: not top-level keys
    if (!cur) continue;
    let m;
    if ((m = line.match(/^name = "([^"]+)"$/))) cur.name = m[1];
    else if ((m = line.match(/^version = "([^"]+)"$/))) cur.version = m[1];
    else if (line.startsWith('source =')) cur.registry = /\bregistry\s*=/.test(line);
  }
  return pkgs.filter(p => p.name && p.version && p.registry).map(({ name, version }) => ({ name, version }));
}

/* ------------------------------------------------------------------ acks -- */
/** Map id -> {until: 'YYYY-MM-DD', reason}. Throws on a line it cannot read: an unreadable
 *  acknowledgement must never silently become "acknowledged". */
export function parseAcks(text) {
  const acks = new Map();
  String(text || '').split('\n').forEach((raw, i) => {
    const line = raw.replace(/#.*/, '').trim();
    if (!line) return;
    const m = line.match(/^([A-Za-z0-9._-]+)\s+(\d{4}-\d{2}-\d{2})\s+(\S.*)$/);
    if (!m || Number.isNaN(Date.parse(m[2] + 'T00:00:00Z')))
      throw new Error(`advisory-ack.txt line ${i + 1}: expected "<ID> <YYYY-MM-DD> <reason>", got "${raw.slice(0, 60)}"`);
    acks.set(m[1], { until: m[2], reason: m[3] });
  });
  return acks;
}

/* ------------------------------------------------------------------ osv --- */
/** One POST with a deadline that covers the BODY as well as the headers (a server that sends headers and
 *  then stalls must not hang the job), and one retry with a short backoff for what is transient:
 *  a network error, a 429 or a 5xx. Anything else is final. Throws on failure. */
async function post(body, fetchImpl, sleep) {
  let lastErr;
  for (let attempt = 0; attempt < 2; attempt++) {
    if (attempt) await sleep(2000);
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), TIMEOUT_MS);
    try {
      const res = await fetchImpl(OSV, { method: 'POST', headers: { 'content-type': 'application/json' }, body, signal: ctl.signal });
      if (!res) throw new Error('OSV gave no response');
      if (res.ok) return await res.json();                       // the body is read INSIDE the deadline
      const err = new Error(`OSV answered HTTP ${res.status}`);
      if (res.status !== 429 && res.status < 500) { err.final = true; throw err; }   // another 4xx: retrying changes nothing
      lastErr = err;
    } catch (e) {
      if (e.final) throw e;
      lastErr = e;
    } finally { clearTimeout(timer); }
  }
  throw lastErr;
}

/** [{name, version, ids: []}] for every queried package, in order. Throws on any transport or shape problem. */
export async function query(pkgs, fetchImpl = fetch, sleep = (ms) => new Promise(r => setTimeout(r, ms))) {
  const out = [];
  for (let i = 0; i < pkgs.length; i += BATCH) {
    const slice = pkgs.slice(i, i + BATCH);
    const body = JSON.stringify({ queries: slice.map(p => ({ package: { name: p.name, ecosystem: 'PyPI' }, version: p.version })) });
    const json = await post(body, fetchImpl, sleep);
    if (!json || !Array.isArray(json.results) || json.results.length !== slice.length)
      throw new Error('OSV answer has the wrong shape (results missing or not one per query)');
    slice.forEach((p, k) => {
      const vulns = json.results[k] && Array.isArray(json.results[k].vulns) ? json.results[k].vulns : [];
      out.push({ name: p.name, version: p.version, ids: vulns.map(v => String(v.id)).filter(Boolean) });
    });
  }
  return out;
}

/* -------------------------------------------------------------- evaluate -- */
export function evaluate(findings, acks, today) {
  const open = [], acked = [], expired = [];
  for (const f of findings) for (const id of f.ids) {
    const a = acks.get(id);
    if (!a) open.push({ ...f, id });
    else if (a.until < today) expired.push({ ...f, id, until: a.until, reason: a.reason });
    else acked.push({ ...f, id, until: a.until, reason: a.reason });
  }
  return { open, acked, expired };
}

/** The whole command, with its inputs injected so the self-test needs no network and no files. */
export async function run({ lockText, ackText, fetchImpl, today, sleep, log = (s) => process.stderr.write(s + '\n') }) {
  let acks, pkgs, findings;
  try {
    acks = parseAcks(ackText);
    pkgs = parseLock(lockText);
  } catch (e) {
    log(`pyadvisories: cannot read an input (${e.message}). A person must fix it; nothing was checked.`);
    return 2;
  }
  if (!pkgs.length) { log('pyadvisories: no registry packages found in the lockfile - nothing to check is not a pass.'); return 2; }
  try {
    findings = await query(pkgs, fetchImpl, sleep);
  } catch (e) {
    log(`pyadvisories: could not ask OSV (${e.message}). Nothing was verified.`);
    return 3;
  }
  const { open, acked, expired } = evaluate(findings, acks, today);
  for (const f of acked) log(`  acked  ${f.id}  ${f.name}@${f.version}  until ${f.until}  ${f.reason}`);
  for (const f of expired) log(`  BLOCK  ${f.id}  ${f.name}@${f.version}  acknowledgement EXPIRED ${f.until}  https://osv.dev/vulnerability/${f.id}`);
  for (const f of open) log(`  BLOCK  ${f.id}  ${f.name}@${f.version}  https://osv.dev/vulnerability/${f.id}`);
  if (open.length || expired.length) {
    log(`pyadvisories: ${open.length + expired.length} unacknowledged advisory(ies) across ${pkgs.length} pinned packages.`);
    log('  Fix: bump the pin (a reviewed lockfile change), or add "<ID> <YYYY-MM-DD> <reason>" to tools/guard/advisory-ack.txt and regenerate SHA256SUMS.');
    return 1;
  }
  log(`pyadvisories: ${pkgs.length} pinned packages, no unacknowledged advisory${acked.length ? ` (${acked.length} acknowledged)` : ''}.`);
  return 0;
}

/* -------------------------------------------------------------- selftest -- */
async function selftest() {
  const assert = (c, m) => { if (!c) { process.stderr.write(`selftest FAILED: ${m}\n`); process.exit(1); } };
  const LOCK = [
    'version = 1', '', '[[package]]', 'name = "phiuto"', 'version = "0.0.0"', 'source = { virtual = "." }', '',
    '[[package]]', 'name = "lxml"', 'version = "5.3.0"', 'source = { registry = "https://pypi.org/simple" }',
    'wheels = [', '  { url = "https://files.pythonhosted.org/x.whl", hash = "sha256:abc" },', ']', '',
    '[package.metadata]', 'requires-dist = []', '',
    '[[package]]', 'name = "h11"', 'version = "0.14.0"', 'source = { registry = "https://pypi.org/simple" }', '',
  ].join('\n');
  const pkgs = parseLock(LOCK);
  assert(pkgs.length === 2 && pkgs[0].name === 'lxml' && pkgs[1].version === '0.14.0', 'lock parse: project and metadata must be skipped');

  const fake = (vulnsByName) => async (_url, opt) => {
    const qs = JSON.parse(opt.body).queries;
    return { ok: true, status: 200, json: async () => ({ results: qs.map(q => (vulnsByName[q.package.name] ? { vulns: vulnsByName[q.package.name].map(id => ({ id })) } : {})) }) };
  };
  const quiet = () => {};
  const noSleep = async () => {};
  const T = '2026-09-29';
  assert(await run({ lockText: LOCK, ackText: '', fetchImpl: fake({}), today: T, sleep: noSleep, log: quiet }) === 0, 'clean lock must pass');
  assert(await run({ lockText: LOCK, ackText: '', fetchImpl: fake({ lxml: ['GHSA-aaaa-bbbb-cccc'] }), today: T, sleep: noSleep, log: quiet }) === 1, 'an advisory must fail');
  const ack = 'GHSA-aaaa-bbbb-cccc 2026-12-31 fixed only in a release newer than the freeze; input is size-capped  # reviewed';
  assert(await run({ lockText: LOCK, ackText: ack, fetchImpl: fake({ lxml: ['GHSA-aaaa-bbbb-cccc'] }), today: T, sleep: noSleep, log: quiet }) === 0, 'a live ack must pass');
  assert(await run({ lockText: LOCK, ackText: ack, fetchImpl: fake({ lxml: ['GHSA-aaaa-bbbb-cccc'] }), today: '2027-01-01', sleep: noSleep, log: quiet }) === 1, 'an expired ack must fail');
  assert(await run({ lockText: LOCK, ackText: ack, fetchImpl: fake({ lxml: ['GHSA-aaaa-bbbb-cccc', 'PYSEC-2099-1'] }), today: T, sleep: noSleep, log: quiet }) === 1, 'one un-acked advisory beside an acked one must fail');
  assert(await run({ lockText: LOCK, ackText: 'GHSA-x nonsense', fetchImpl: fake({}), today: T, sleep: noSleep, log: quiet }) === 2, 'an unreadable ack is a LOCAL fault (2), not a pass');
  assert(await run({ lockText: LOCK, ackText: '', fetchImpl: async () => ({ ok: false, status: 503 }), today: T, sleep: noSleep, log: quiet }) === 3, 'a persistent 503 is exit 3, not a pass');
  assert(await run({ lockText: LOCK, ackText: '', fetchImpl: async () => { throw new Error('offline'); }, today: T, sleep: noSleep, log: quiet }) === 3, 'network error is exit 3');
  assert(await run({ lockText: LOCK, ackText: '', fetchImpl: async () => ({ ok: true, status: 200, json: async () => ({ results: [] }) }), today: T, sleep: noSleep, log: quiet }) === 3, 'wrong-shaped answer is exit 3');
  assert(await run({ lockText: 'version = 1\n', ackText: '', fetchImpl: fake({}), today: T, sleep: noSleep, log: quiet }) === 2, 'an empty lock is a LOCAL fault (2), not a pass');
  let tries = 0;
  const flaky = async (u, o) => { tries++; return tries === 1 ? { ok: false, status: 503 } : fake({})(u, o); };
  assert(await run({ lockText: LOCK, ackText: '', fetchImpl: flaky, today: T, sleep: noSleep, log: quiet }) === 0 && tries === 2, 'one transient 503 is retried once and then passes');
  tries = 0;
  const forbidden = async () => { tries++; return { ok: false, status: 400 }; };
  assert(await run({ lockText: LOCK, ackText: '', fetchImpl: forbidden, today: T, sleep: noSleep, log: quiet }) === 3 && tries === 1, 'a 400 is not retried');
  const ackToday = 'GHSA-aaaa-bbbb-cccc 2026-09-29 reason';
  assert(await run({ lockText: LOCK, ackText: ackToday, fetchImpl: fake({ lxml: ['GHSA-aaaa-bbbb-cccc'] }), today: '2026-09-29', sleep: noSleep, log: quiet }) === 0, 'an ack is valid THROUGH its expiry date');
  assert(await run({ lockText: LOCK, ackText: ackToday, fetchImpl: fake({ lxml: ['GHSA-aaaa-bbbb-cccc'] }), today: '2026-09-30', sleep: noSleep, log: quiet }) === 1, 'and gone the day after');
  assert(await run({ lockText: LOCK.replace(/\n/g, '\r\n'), ackText: '\uFEFF' + ack.replace(/\n/g, '\r\n'), fetchImpl: fake({ lxml: ['GHSA-aaaa-bbbb-cccc'] }), today: T, sleep: noSleep, log: quiet }) === 0, 'CRLF lock and a BOM+CRLF ack file parse');
  let calls = 0;
  const many = Array.from({ length: 1201 }, (_, i) => ({ name: `p${i}`, version: '1.0' }));
  await query(many, async (u, o) => { calls++; return fake({})(u, o); });
  assert(calls === 3, `1201 packages must take 3 batches of at most ${BATCH}, took ${calls}`);
  process.stderr.write('pyadvisories selftest: ok (17 checks)\n');
}

/* ------------------------------------------------------------------ main -- */
const realOf = (p) => { try { return fs.realpathSync(p); } catch { return p; } };
const isMain = Boolean(process.argv[1]) && realOf(process.argv[1]) === realOf(fileURLToPath(import.meta.url));
if (isMain) {
  const [a, b] = process.argv.slice(2);
  if (a === '--selftest') { await selftest(); process.exit(0); }
  if (!a) { process.stderr.write('usage: pyadvisories.mjs <uv.lock> [advisory-ack.txt] | --selftest\n'); process.exit(2); }
  let lockText, ackText = '';
  try {
    lockText = fs.readFileSync(a, 'utf8');
    if (b && fs.existsSync(b)) ackText = fs.readFileSync(b, 'utf8');
  } catch (e) { process.stderr.write(`pyadvisories: cannot read input (${e.message})\n`); process.exit(2); }
  process.exit(await run({ lockText, ackText, fetchImpl: fetch, today: new Date().toISOString().slice(0, 10) }));
}
