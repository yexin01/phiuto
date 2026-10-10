#!/usr/bin/env node
/* tools/guard/patchage.mjs - how long has a newer PATCH of a runtime dependency been waiting?
 *
 *   node patchage.mjs <package-lock.json> [patch-ack.txt] [--stale-days N]   check next, react and react-dom
 *   node patchage.mjs --selftest                                              prove the logic, no network
 *
 * Why it exists: the repo holds its npm tree still on purpose (a 14-day release-age cooldown, no
 * dependency churn), and Dependabot's npm entry is security-only. Nothing told the founder that the
 * pinned `next` had fallen two patch releases behind (15.5.25 vs 15.5.27, 2026-09-30). This is the
 * written exception path of decision D5 made visible: docs/security/PATCH-LANE.md.
 *
 * It looks only at STABLE releases of the SAME major.minor as the lockfile pins (15.5.25 -> 15.5.26,
 * 15.5.27; never 15.6.0 or a canary) and prints ONE line per package. A patch younger than the
 * cooldown (14 days) is "wait": waiting for it is the policy, not a finding. A newer patch past the
 * cooldown is a WARNING (a bump candidate). The oldest newer patch out longer than --stale-days is STALE.
 *
 * patch-ack.txt, one per line:   <name>@<pinned version> <YYYY-MM-DD expiry> <reason, said out loud>
 * An acknowledgement silences STALE for exactly that pin, THROUGH its expiry date (UTC); it is gone the
 * day after, and it stops matching the moment the pin changes. The file is in SHA256SUMS: accepting a
 * known-old runtime dependency is a reviewed change, never a flag on a command line.
 *
 * What it sends: three GETs to https://registry.npmjs.org/<name> (package names only, the same host
 * `npm audit` already asks). Node built-ins only; it installs and runs nothing from those packages.
 *
 * Exit codes:
 *   0  nothing newer, or every newer patch is younger than --stale-days (default 28 = the 14-day
 *      cooldown plus 14 days to review and bump). Newer patches are still printed, as warnings.
 *   1  a newer patch has been out longer than --stale-days and the pin has no live acknowledgement:
 *      bump it, or write the exception down in patch-ack.txt.
 *   2  a LOCAL fault: unreadable lockfile or ack file, an ack line it cannot parse, a runtime package
 *      missing from the lock. A person must fix it.
 *   3  could not ask the registry (network, HTTP status, malformed answer) - NOTHING was checked.
 *      audit.yml fails on it: a silent skip here would be the whole failure.
 */
import fs from 'node:fs';
import { fileURLToPath } from 'node:url';

const PACKAGES = ['next', 'react', 'react-dom'];
const COOLDOWN_DAYS = 14;
const DEFAULT_STALE_DAYS = 28;
const DAY_MS = 86_400_000;

/** "15.5.25" -> [15, 5, 25]; anything with a prerelease or build tag, or not three numbers, -> null. */
export function parseStable(version) {
  const m = /^(\d{1,4})\.(\d{1,4})\.(\d{1,6})$/.exec(String(version));
  return m ? [Number(m[1]), Number(m[2]), Number(m[3])] : null;
}

/** Newer same-minor stable patches of `pinned`, with their age in whole days at `now`, newest first. */
export function newerPatches(pinned, time, now) {
  const cur = parseStable(pinned);
  if (!cur) return [];
  const found = [];
  for (const [version, stamp] of Object.entries(time || {})) {
    const v = parseStable(version);
    if (!v || v[0] !== cur[0] || v[1] !== cur[1] || v[2] <= cur[2]) continue;
    const at = Date.parse(stamp);
    if (Number.isNaN(at)) continue;
    found.push({ version, patch: v[2], days: Math.floor((now - at) / DAY_MS) });
  }
  return found.sort((a, b) => b.patch - a.patch);
}

/** One package's verdict: {state: ok|wait|warn|stale, line}. The oldest newer patch decides STALE. */
export function judge(name, pinned, time, now, staleDays) {
  const newer = newerPatches(pinned, time, now);
  if (newer.length === 0) {
    return { state: 'ok', line: `ok       ${name}@${pinned} is the newest stable patch of its minor` };
  }
  const behind = `${newer.length} patch${newer.length === 1 ? '' : 'es'} behind ${name}@${newer[0].version}`;
  const oldest = newer[newer.length - 1];
  if (oldest.days >= staleDays) {
    return { state: 'stale', line: `STALE    ${name}@${pinned} is ${behind}; ${oldest.version}, the first of them, has been out ${oldest.days} days (limit ${staleDays}). Bump it, or write the exception into patch-ack.txt` };
  }
  const candidate = newer.find((n) => n.days >= COOLDOWN_DAYS);
  if (candidate) {
    return { state: 'warn', line: `WARNING  ${name}@${pinned} is ${behind}; ${candidate.version} (${candidate.days} days old) is past the ${COOLDOWN_DAYS}-day cooldown and is the newest that is. Bump it (hard stop: frontend/package*.json)` };
  }
  return { state: 'wait', line: `wait     ${name}@${pinned} is ${behind}, which is ${newer[0].days} day(s) old: inside the ${COOLDOWN_DAYS}-day cooldown` };
}

/** Parse patch-ack.txt. Throws on a line it cannot read: a typo must not silently un-acknowledge, or acknowledge everything. */
export function parseAck(text) {
  const acks = new Map();
  text.split('\n').forEach((raw, i) => {
    const line = raw.trim();
    if (!line || line.startsWith('#')) return;
    const m = /^([a-z0-9@._/-]+@\d{1,4}\.\d{1,4}\.\d{1,6})\s+(\d{4}-\d{2}-\d{2})\s+(\S.*)$/.exec(line);
    if (!m || Number.isNaN(Date.parse(`${m[2]}T00:00:00Z`))) {
      throw new Error(`patch-ack line ${i + 1} is not "<name>@<x.y.z> <YYYY-MM-DD> <reason>": ${line.slice(0, 80)}`);
    }
    acks.set(m[1], { until: Date.parse(`${m[2]}T23:59:59Z`), date: m[2], reason: m[3] });
  });
  return acks;
}

/** 'none' | 'live' | 'expired' for one exact pin. */
export function ackStatus(acks, name, version, now) {
  const ack = acks.get(`${name}@${version}`);
  if (!ack) return { status: 'none' };
  return { status: ack.until >= now ? 'live' : 'expired', ack };
}

function pinnedVersion(lock, name) {
  const entry = lock && lock.packages && lock.packages[`node_modules/${name}`];
  return entry && typeof entry.version === 'string' ? entry.version : null;
}

async function fetchTimes(name, pinned) {
  const res = await fetch(`https://registry.npmjs.org/${name}`, { signal: AbortSignal.timeout(30_000) });
  if (!res.ok) throw new Error(`registry answered ${res.status} for ${name}`);
  const doc = await res.json();
  // null, an array or a map that omits the pinned version would read as "no newer patch" and pass: all are "could not ask"
  if (!doc || typeof doc.time !== 'object' || doc.time === null || Array.isArray(doc.time)) {
    throw new Error(`registry answer for ${name} has no release times`);
  }
  if (typeof doc.time[pinned] !== 'string') throw new Error(`registry answer for ${name} omits the pinned version ${pinned}`);
  return doc.time;
}

async function run(lockPath, ackPath, staleDays) {
  let lock;
  let acks = new Map();
  try {
    lock = JSON.parse(fs.readFileSync(lockPath, 'utf8'));
  } catch (err) {
    console.error(`patchage: cannot read ${lockPath}: ${err.message}`);
    return 2;
  }
  if (ackPath) {
    try {
      acks = parseAck(fs.readFileSync(ackPath, 'utf8'));
    } catch (err) {
      console.error(`patchage: ${err.message}`);
      return 2;
    }
  }
  const pins = [];
  for (const name of PACKAGES) {
    const version = pinnedVersion(lock, name);
    if (!version) {
      console.error(`patchage: ${name} is not in ${lockPath}`);
      return 2;
    }
    if (parseStable(version) === null) {
      // a canary or a prerelease pin has no "newer patch" to compare: that is a person's call, not a pass
      console.error(`patchage: ${name}@${version} is not a plain x.y.z version; nothing can be compared`);
      return 2;
    }
    pins.push([name, version]);
  }
  const now = Date.now();
  let stale = false;
  for (const [name, version] of pins) {
    let time;
    try {
      time = await fetchTimes(name, version);
    } catch (err) {
      console.error(`patchage: could not ask the registry: ${err.message}`);
      return 3;
    }
    const verdict = judge(name, version, time, now, staleDays);
    const { status, ack } = ackStatus(acks, name, version, now);
    if (verdict.state === 'stale' && status === 'live') {
      console.log(`acked    ${name}@${version} until ${ack.date}: ${ack.reason}`);
      console.log(`         (${verdict.line.slice(9).split('. ')[0]})`);
      continue;
    }
    if (verdict.state === 'stale' && status === 'expired') console.log(`expired  the acknowledgement of ${name}@${version} ran out on ${ack.date}`);
    console.log(verdict.line);
    stale = stale || verdict.state === 'stale';
  }
  return stale ? 1 : 0;
}

/* -------------------------------------------------------------- selftest -- */
function selftest() {
  const assert = (cond, msg) => {
    if (!cond) { console.error(`selftest FAILED: ${msg}`); process.exit(1); }
  };
  const now = Date.parse('2026-10-07T00:00:00Z');
  const time = {
    '15.5.25': '2026-08-31T19:59:49Z',
    '15.5.26': '2026-09-22T17:03:27Z',
    '15.5.27': '2026-09-30T16:19:50Z',
    '15.6.0': '2026-09-01T00:00:00Z',
    '16.0.0': '2026-09-01T00:00:00Z',
    '15.5.28-canary.1': '2026-10-05T00:00:00Z',
    '15.5.9': '2025-01-01T00:00:00Z',
    'created': '2020-01-01T00:00:00Z',
    'modified': 'not a date',
  };
  assert(parseStable('15.5.25')?.join() === '15,5,25', 'parse a stable version');
  assert(parseStable('15.5.28-canary.1') === null, 'a prerelease is not stable');
  assert(parseStable('15.5') === null && parseStable('x.y.z') === null && parseStable(undefined) === null, 'junk is not a version');

  const newer = newerPatches('15.5.25', time, now);
  assert(newer.map((n) => n.version).join() === '15.5.27,15.5.26', `only same-minor stable patches, newest first (got ${newer.map((n) => n.version)})`);
  assert(newer[0].days === 6 && newer[1].days === 14, `ages in whole days (got ${newer.map((n) => n.days)})`);
  assert(newerPatches('15.5.27', time, now).length === 0, 'nothing is newer than the newest');
  assert(newerPatches('15.5.30', time, now).length === 0, 'a pin newer than the registry knows is not behind');
  assert(newerPatches('not-a-version', time, now).length === 0, 'an unparseable pin reports nothing rather than everything');
  assert(newerPatches('15.5.25', null, now).length === 0, 'a missing time map reports nothing');

  assert(judge('next', '15.5.27', time, now, 28).state === 'ok', 'the newest patch is ok');
  assert(judge('next', '15.5.26', time, now, 28).state === 'wait', 'a 6-day-old patch only waits');
  let v = judge('next', '15.5.25', time, now, 28);
  assert(v.state === 'warn' && v.line.includes('15.5.26 (14 days old)'), `past the cooldown warns and names the candidate (got ${v.line})`);
  assert(v.line.includes('2 patches behind next@15.5.27'), 'the line says how far behind');
  v = judge('next', '15.5.25', time, now, 14);
  assert(v.state === 'stale', 'the oldest newer patch at the limit is stale');
  assert(judge('next', '15.5.25', time, now + 30 * DAY_MS, 28).state === 'stale', 'thirty days later it is stale at 28');
  assert(judge('next', '15.5.26', time, now + 30 * DAY_MS, 28).state === 'stale', 'and so is the pin one patch behind');

  const acks = parseAck('# a comment\n\nreact@19.1.1 2026-12-31 static site, no RSC server, reviewed 2026-10-06\n');
  assert(acks.size === 1 && acks.get('react@19.1.1').date === '2026-12-31', 'an ack line parses');
  assert(acks.get('react@19.1.1').until >= Date.parse('2026-12-31T12:00:00Z'), 'an ack is valid through its whole expiry day');
  assert(!acks.has('react@19.1.2'), 'an ack names one exact pin');
  const at2 = Date.parse('2026-12-31T12:00:00Z');
  assert(ackStatus(acks, 'react', '19.1.1', at2).status === 'live', 'an ack is live on its expiry day');
  assert(ackStatus(acks, 'react', '19.1.1', Date.parse('2027-01-01T00:00:01Z')).status === 'expired', 'an ack is expired the day after');
  assert(ackStatus(acks, 'react', '19.1.2', at2).status === 'none', 'an ack for one pin does not cover another version of it');
  assert(ackStatus(acks, 'react-dom', '19.1.1', at2).status === 'none', 'nor another package whose name starts the same');
  for (const bad of ['react@19.1.1', 'react 2026-12-31 why', 'react@19.1.1 2026-13-45 why', 'react@19.1.1 2026-12-31', 'react@19.1.1 soon why']) {
    let threw = false;
    try { parseAck(bad); } catch { threw = true; }
    assert(threw, `a malformed ack line must be an error, not an ack or a silent skip: ${bad}`);
  }
  console.log('patchage selftest ok');
  return 0;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === fs.realpathSync(process.argv[1])) {
  const args = process.argv.slice(2);
  if (args[0] === '--selftest') {
    process.exit(selftest());
  }
  const at = args.indexOf('--stale-days');
  let staleDays = DEFAULT_STALE_DAYS;
  if (at !== -1) staleDays = Number(args[at + 1]);
  const rest = args.filter((a, i) => a !== '--stale-days' && !(at !== -1 && i === at + 1));
  const [lockPath, ackPath] = rest;
  if (!lockPath || rest.length > 2 || !Number.isFinite(staleDays) || staleDays < COOLDOWN_DAYS) {
    console.error('usage: node patchage.mjs <package-lock.json> [patch-ack.txt] [--stale-days N>=14] | --selftest');
    process.exit(2);
  }
  run(lockPath, ackPath, staleDays).then((code) => process.exit(code));
}
