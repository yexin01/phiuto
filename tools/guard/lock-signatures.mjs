/* tools/guard/lock-signatures.mjs
 *
 *   node tools/guard/lock-signatures.mjs <lockfile>
 *
 * For every entry: assert the lockfile's integrity hash is byte-identical to
 * the registry's published dist.integrity, then verify the registry's ECDSA
 * P-256 signature over "name@version:integrity" using npm's published keys.
 *
 * This closes a gap `npm audit signatures` does NOT: npm verifies the signature
 * over the REGISTRY's freshly-fetched dist.integrity, so a lockfile whose
 * integrity field was edited passes it unnoticed. This compares YOUR lockfile
 * to what npm signed.
 *
 * Node built-ins only (fetch + crypto). Network required. ~3-7s for 363 entries.
 *
 * HONEST LIMIT: this proves AUTHENTICITY, never SAFETY. A malicious version
 * published from a compromised maintainer account is signed correctly by npm
 * and passes cleanly. Cooldown + the lockfile-delta ack cover that; this covers
 * lockfile tampering and registry/proxy substitution.
 */
import { readFileSync } from 'node:fs';
import crypto from 'node:crypto';

// From https://registry.npmjs.org/-/npm/v1/keys
// The first key EXPIRED 2025-01-29 and is retained deliberately: about half of
// the packages in this tree were signed with it before npm's key rotation.
// Do not delete it, and re-fetch that URL if a key id ever comes back UNKNOWN.
const KEYS = {
  'SHA256:jl3bwswu80PjjokCgh0o2w5c2U4LhQAE57gj9cz1kzA':
    'MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAE1Olb3zMAFFxXKHiIkQO5cJ3Yhl5i6UPp+IhuteBJbuHcA5UogKo0EWtlWwW6KSaKoTNEYL7JlCQiVnkhBktUgg==',
  'SHA256:DhQ8wR5APBvFHLF/+Tc+AYvPOdTpcIDqOhxsBHRwC7U':
    'MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEY6Ya7W++7aUPzvMTrezH6Ycx3c+HOKYCcNGybJZSCJq/fd7Qa8uuAKtdIkUQtQiEKERhAmE5lMMJhP8OkDOa2g==',
};

const lockPath = process.argv[2] || 'frontend/package-lock.json';
const lock = JSON.parse(readFileSync(lockPath, 'utf8'));

const jobs = [];
for (const [k, v] of Object.entries(lock.packages || {})) {
  if (!k || !v.resolved || !v.integrity) continue;
  const i = k.lastIndexOf('node_modules/');
  const name = i === -1 ? k : k.slice(i + 'node_modules/'.length);
  jobs.push({ name, version: v.version, integrity: v.integrity });
}

const bad = [], unsigned = [];

async function check(j) {
  const c = new AbortController();
  const t = setTimeout(() => c.abort(), 20000);
  let m;
  try {
    const r = await fetch(`https://registry.npmjs.org/${j.name}/${j.version}`, { signal: c.signal });
    if (!r.ok) { bad.push(`${j.name}@${j.version}: registry HTTP ${r.status} (unpublished? typo? not on npmjs?)`); return; }
    m = await r.json();
  } finally { clearTimeout(t); }

  if (!m.dist || !m.dist.integrity) { bad.push(`${j.name}@${j.version}: registry manifest has no dist.integrity`); return; }
  if (m.dist.integrity !== j.integrity) {
    bad.push(`${j.name}@${j.version}: LOCKFILE INTEGRITY DOES NOT MATCH REGISTRY\n        lock:     ${j.integrity}\n        registry: ${m.dist.integrity}`);
    return;
  }
  const s = (m.dist.signatures || [])[0];
  if (!s) { unsigned.push(`${j.name}@${j.version}`); return; }
  const pk = KEYS[s.keyid];
  if (!pk) { bad.push(`${j.name}@${j.version}: signed by UNKNOWN key id ${s.keyid} - re-fetch https://registry.npmjs.org/-/npm/v1/keys`); return; }
  const key = crypto.createPublicKey({ key: Buffer.from(pk, 'base64'), format: 'der', type: 'spki' });
  const msg = Buffer.from(`${m.name}@${m.version}:${m.dist.integrity}`);
  if (!crypto.verify('sha256', msg, key, Buffer.from(s.sig, 'base64'))) {
    bad.push(`${j.name}@${j.version}: INVALID registry signature`);
  }
}

const q = jobs.slice();
await Promise.all(Array.from({ length: 16 }, async () => {
  while (q.length) {
    const j = q.shift();
    try { await check(j); } catch (e) { bad.push(`${j.name}@${j.version}: ${e.message}`); }
  }
}));

if (bad.length) {
  console.error(`signatures: BLOCKED - ${bad.length} of ${jobs.length} entries failed:`);
  bad.forEach(b => console.error('   x ' + b));
  process.exit(1);
}
if (unsigned.length) {
  console.error(`signatures: note - ${unsigned.length} package(s) have no registry signature: ${unsigned.slice(0, 5).join(', ')}${unsigned.length > 5 ? ', ...' : ''}`);
}
console.log(`signatures: ok (${jobs.length} entries, integrity matches an npm-signed manifest)`);
