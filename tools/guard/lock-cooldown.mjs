/* tools/guard/lock-cooldown.mjs
 *
 *   node tools/guard/lock-cooldown.mjs <oldLock|-> <newLock> <days> <ackFile>
 *
 * Refuses any package VERSION newly introduced into the lockfile that was
 * published less than <days> ago. This is the only control in the whole plan
 * that covers the actual zero-day window: an advisory takes days to appear, but
 * a compromised release is usually detected and unpublished within hours. A
 * version that has been public for two weeks and is still up has survived the
 * community's detection window.
 *
 * Node built-ins only (global fetch). Network required.
 *
 * HONEST SCOPE: it fires at COMMIT/CI time, which is after `npm install`
 * already ran the bad version on your laptop. Its real protection is of the
 * Vercel build and of what lands in main.
 */
import { readFileSync } from 'node:fs';

const [oldP, newP, daysS, ackFile] = process.argv.slice(2);
const days = Number(daysS || 14);

function idx(p) {
  const m = new Map();
  if (!p || p === '-') return m;
  let l;
  try { l = JSON.parse(readFileSync(p, 'utf8')); } catch { return m; }
  for (const [k, v] of Object.entries(l.packages || {})) {
    if (!k || !v.version || !v.resolved) continue;
    const i = k.lastIndexOf('node_modules/');
    const name = i === -1 ? k : k.slice(i + 'node_modules/'.length);
    m.set(`${name}@${v.version}`, k);
  }
  return m;
}

const cur = idx(newP), old = idx(oldP);
let ack = new Set();
try {
  ack = new Set(readFileSync(ackFile, 'utf8').split('\n')
    .map(s => s.replace(/#.*/, '').trim()).filter(Boolean));
} catch { /* file may not exist yet */ }

const added = [...cur.keys()].filter(k => !old.has(k) && !ack.has(k));
if (!added.length) {
  console.log(`cooldown: ok (no newly introduced package versions)`);
  process.exit(0);
}
console.log(`cooldown: checking ${added.length} newly introduced version(s) against a ${days}-day floor`);

const byName = new Map();
for (const nv of added) {
  const i = nv.lastIndexOf('@');
  const n = nv.slice(0, i), v = nv.slice(i + 1);
  if (!byName.has(n)) byName.set(n, []);
  byName.get(n).push(v);
}

const young = [], unknown = [];
const q = [...byName.entries()];
await Promise.all(Array.from({ length: 8 }, async () => {
  while (q.length) {
    const [n, vs] = q.shift();
    try {
      const c = new AbortController();
      const t = setTimeout(() => c.abort(), 20000);
      const r = await fetch('https://registry.npmjs.org/' + n, { signal: c.signal });
      clearTimeout(t);
      if (!r.ok) { unknown.push(`${n}: registry HTTP ${r.status}`); continue; }
      const time = (await r.json()).time || {};
      for (const v of vs) {
        const ts = time[v];
        if (!ts) { unknown.push(`${n}@${v}: version not in the registry packument (unpublished?)`); continue; }
        const ageMs = Date.now() - Date.parse(ts);
        if (ageMs < days * 86400000) {
          young.push(`${n}@${v}  published ${ts.slice(0, 10)}  (${Math.floor(ageMs / 86400000)}d old, need ${days}d)`);
        }
      }
    } catch (e) { unknown.push(`${n}: ${e.message}`); }
  }
}));

if (young.length) {
  console.error(`cooldown: BLOCKED - ${young.length} newly introduced version(s) younger than ${days} days:`);
  young.forEach(y => console.error('   x ' + y));
  console.error(`   If this is a deliberate, urgent upgrade, add the exact name@version to ${ackFile}`);
  console.error(`   IN THE SAME COMMIT, so the decision is in git history.`);
  process.exit(1);
}
if (unknown.length) {
  console.error(`cooldown: BLOCKED - could not check ${unknown.length} package(s):`);
  unknown.slice(0, 15).forEach(u => console.error('   ? ' + u));
  process.exit(1);
}
console.log(`cooldown: ok (${added.length} new version(s), all at least ${days} days old)`);
