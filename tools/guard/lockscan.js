'use strict';
/* tools/guard/lockscan.js
 *
 * Offline audit of a package-lock.json + package.json pair, read as git BLOBS
 * (the bytes actually being committed), never from the working tree. Node
 * built-ins only - no require of any package, no network, no node_modules.
 *
 * argv: oldLock newLock oldPkg newPkg allowFile label mode
 *       ("-" means "no baseline available")
 * exit 0 = clean, 1 = refuse.
 */
const fs = require('fs');

const [oldLockP, newLockP, oldPkgP, newPkgP, allowP, LABEL, MODE] = process.argv.slice(2);
const REGISTRY = 'https://registry.npmjs.org/';
const SHA512 = /^sha512-[A-Za-z0-9+/]{86}==$/;
const DEPKEYS = ['dependencies', 'devDependencies', 'optionalDependencies', 'peerDependencies'];
// Only these script keys may exist, and only with an unchanged value.
// npm runs `prebuild`/`postbuild` automatically around `npm run build`, and
// Vercel runs `npm run build` - so a `postbuild` is remote code execution on
// the builder with the project's env vars in scope. It is not in this list.
const ALLOWED_SCRIPT_KEYS = ['dev', 'build', 'start', 'lint', 'typecheck'];

let failed = 0;
const fail = (code, msg) => { failed = 1; console.error(`  BLOCK  [${code}] ${LABEL}: ${msg}`); };
const warn = (code, msg) => console.error(`  warn   [${code}] ${LABEL}: ${msg}`);
const info = (msg) => console.error(`  info   ${LABEL}: ${msg}`);

function readJSON(p) {
  if (!p || p === '-') return null;
  try { return JSON.parse(fs.readFileSync(p, 'utf8')); } catch (e) { return null; }
}
const newLock = readJSON(newLockP);
const oldLock = readJSON(oldLockP);
const newPkg  = readJSON(newPkgP);
const oldPkg  = readJSON(oldPkgP);

if (!newLock) { console.error(`  BLOCK  [LOCK_UNREADABLE] ${LABEL}: package-lock.json is missing or not valid JSON.`); process.exit(1); }

const P_NEW = newLock.packages || {};
const P_OLD = (oldLock && oldLock.packages) || {};
const hasOld = !!oldLock;

// --- one-shot acknowledgements ----------------------------------------------
const ackNew = new Set();
(process.env.GUARD_ALLOW_NEW || '').split(/[,\s]+/).forEach(t => {
  if (!t) return;
  ackNew.add(t);
  const at = t.lastIndexOf('@');
  if (at > 0) ackNew.add(t.slice(0, at));   // "foo@1.2.3" also acks "foo"
});
const ackScript = new Set((process.env.GUARD_ALLOW_SCRIPT || '').split(/[,\s]+/).filter(Boolean));
const ackLock   = process.env.GUARD_ALLOW_LOCK === '1';
const ackAlias  = process.env.GUARD_ALLOW_ALIAS === '1';

// --- install-script allowlist (name@version, ONE file, shared with CI) ------
let allowScripts = null;
try {
  allowScripts = new Set(
    fs.readFileSync(allowP, 'utf8').split('\n')
      .map(s => s.replace(/#.*/, '').trim()).filter(Boolean));
} catch (e) {
  console.error(`  BLOCK  [NO_ALLOWLIST] ${LABEL}: ${allowP} is missing. Create it (it may be empty).`);
  process.exit(1);
}

function nameOf(key) {
  const i = key.lastIndexOf('node_modules/');
  return i === -1 ? key : key.slice(i + 'node_modules/'.length);
}

// ==================== 1. lockfile-level sanity ==============================
if (typeof newLock.lockfileVersion !== 'number' || newLock.lockfileVersion < 3) {
  fail('LOCK_VERSION', `lockfileVersion is ${newLock.lockfileVersion}; v1/v2 lockfiles carry no reliable integrity or hasInstallScript data. Regenerate with npm 7+.`);
}
const newKeys = Object.keys(P_NEW).filter(k => k !== '');
const oldKeys = Object.keys(P_OLD).filter(k => k !== '');
if (newKeys.length < 2) {
  fail('LOCK_EMPTY', `the lockfile lists ${newKeys.length} package(s). Wholesale deletion of the packages map is not a clean tree, it is a destroyed audit surface.`);
}
if (hasOld && oldKeys.length > 20 && newKeys.length < oldKeys.length / 2) {
  fail('LOCK_SHRANK', `entry count fell from ${oldKeys.length} to ${newKeys.length}. That is not a normal dependency change.`);
}

// ==================== 2. per-entry structural audit =========================
for (const key of newKeys) {
  const e = P_NEW[key] || {};
  const name = nameOf(key);

  // npm NEVER writes link/inBundle alongside resolved/integrity/hasInstallScript.
  // Treating either as a free "continue" - as most lockfile scanners do - lets one
  // boolean skip every check below it. So: a claim plus a tarball is a lie.
  const claimsSkip = e.link === true || e.inBundle === true;
  if (claimsSkip) {
    if (e.resolved || e.integrity || e.hasInstallScript) {
      fail('FAKE_SKIP', `${key} claims ${e.link ? '"link"' : '"inBundle"'} but also carries resolved/integrity/hasInstallScript. npm does not write that combination.`);
    } else {
      warn('BUNDLED', `${key} is ${e.link ? 'a workspace/file link' : 'bundled inside its parent tarball'} and cannot be audited from the lockfile.`);
    }
    continue;
  }

  // -- source pinning
  if (typeof e.resolved !== 'string' || !e.resolved) {
    fail('NO_RESOLVED', `${key} has no "resolved" URL - its source is unpinned.`);
  } else if (e.resolved.indexOf(REGISTRY) !== 0) {
    fail('BAD_REGISTRY', `${key} resolves to ${e.resolved} - not ${REGISTRY}. Registry substitution or a non-registry source.`);
  } else {
    // the tarball path must name the same package as the entry key, so that a
    // name/URL mismatch is caught independently of whether the version moved.
    const tail = e.resolved.slice(REGISTRY.length);
    if (tail.indexOf(name + '/-/') !== 0) {
      if (ackAlias) warn('URL_NAME_ACK', `${key} resolves to ${e.resolved} (accepted via GUARD_ALLOW_ALIAS)`);
      else fail('URL_NAME_MISMATCH', `${key} resolves to ${e.resolved}, whose tarball path does not name "${name}". If this is a genuine npm alias, re-commit once with GUARD_ALLOW_ALIAS=1.`);
    }
  }

  // -- integrity
  if (typeof e.integrity !== 'string' || !e.integrity) {
    fail('NO_INTEGRITY', `${key} has no "integrity" hash - npm ci cannot verify what it downloads.`);
  } else if (e.integrity.indexOf('sha1-') === 0) {
    fail('WEAK_INTEGRITY', `${key} uses a sha1 integrity hash. sha1 is collision-broken and npm 7+ never emits it.`);
  } else if (!SHA512.test(e.integrity)) {
    fail('BAD_INTEGRITY', `${key} integrity is malformed or not sha512: ${String(e.integrity).slice(0, 24)}...`);
  }

  // -- alias smuggling: an entry keyed "left-pad" that really installs something else
  if (typeof e.name === 'string' && e.name !== name) {
    if (ackAlias) warn('ALIAS_ACK', `${key} is an alias for "${e.name}" (accepted via GUARD_ALLOW_ALIAS)`);
    else fail('ALIAS', `${key} declares itself as a different package, "${e.name}". Aliases hide the real dependency. GUARD_ALLOW_ALIAS=1 to accept.`);
  }

  // -- install scripts, bound to name@version so a republished malicious
  //    release of an allowlisted package still blocks
  if (e.hasInstallScript) {
    const nv = `${name}@${e.version}`;
    if (!allowScripts.has(nv)) {
      fail('INSTALL_SCRIPT', `${nv}${e.dev ? ' (dev)' : ' (PRODUCTION TREE)'} runs a preinstall/install/postinstall script and is not in ${allowP}. Inspect it WITHOUT executing it:\n             npm view ${nv} scripts\n           then add the exact line "${nv}" to that file.`);
    }
  }
}

// ==================== 3. what changed since the baseline ====================
if (hasOld) {
  const changed = [];
  const added = [];
  for (const key of newKeys) {
    const e = P_NEW[key] || {};
    if (!Object.prototype.hasOwnProperty.call(P_OLD, key)) {
      added.push(`${nameOf(key)}@${e.version}`);
      continue;
    }
    const o = P_OLD[key] || {};
    if (o.version !== e.version) {
      changed.push(`${nameOf(key)} ${o.version} -> ${e.version}`);
    } else if ((o.integrity && e.integrity && o.integrity !== e.integrity) ||
               (o.resolved && e.resolved && o.resolved !== e.resolved)) {
      // Same version, different bytes. npm publishes are immutable, so this is
      // an unpublish-and-republish, a registry serving different content, or
      // local tampering. Always worth stopping for.
      changed.push(`${nameOf(key)}@${e.version} SAME VERSION, DIFFERENT TARBALL/HASH`);
    }
  }
  const removed = oldKeys.filter(k => !Object.prototype.hasOwnProperty.call(P_NEW, k)).length;

  if (changed.length || added.length || removed) {
    const summary = `lockfile delta: ${added.length} added, ${changed.length} changed, ${removed} removed`;
    const detail = []
      .concat(changed.slice(0, 25).map(s => `           ~ ${s}`))
      .concat(added.slice(0, 25).map(s => `           + ${s}`))
      .join('\n');
    if (MODE === 'staged' && !ackLock) {
      // Local, interactive layer only. In range/tracked mode (pre-push, CI)
      // this is information: blocking there would refuse every legitimate
      // dependency commit for ever.
      fail('LOCK_DELTA', `${summary}\n${detail}${(changed.length + added.length) > 50 ? '\n           ...' : ''}\n         Read that list. A poisoned NEW VERSION of an existing transitive package is\n         exactly what an npm supply-chain incident looks like, and it is invisible in a\n         version-column skim. Check ages before you accept:\n           node tools/guard/lock-cooldown.mjs - ${newLockP} 14 tools/guard/cooldown-ack.txt\n         Then re-commit with GUARD_ALLOW_LOCK=1`);
    } else {
      info(summary);
      if (detail) console.error(detail);
    }
  }
}

// ==================== 4. package.json <-> lockfile sync =====================
function sameMap(a, b) {
  a = a || {}; b = b || {};
  const ka = Object.keys(a).sort(), kb = Object.keys(b).sort();
  if (ka.join(' ') !== kb.join(' ')) return false;
  for (const k of ka) if (JSON.stringify(a[k]) !== JSON.stringify(b[k])) return false;
  return true;
}
if (newPkg && Object.keys(newPkg).length) {
  const root = P_NEW[''] || {};
  for (const dk of DEPKEYS) {
    if (!sameMap(newPkg[dk], root[dk])) {
      fail('LOCK_DESYNC', `package.json "${dk}" does not match the lockfile root entry. The lockfile was not regenerated, or one of the two was hand-edited.\n         Fix: (cd ${LABEL} && npm install --package-lock-only --ignore-scripts)`);
    }
  }
}

// ==================== 5. non-registry dependency specifiers =================
// These route around every lockfile check above.
const BADSPEC = /^(git\+|git:|ssh:|https?:|file:|link:|npm:|github:|gitlab:|bitbucket:|portal:)|^[^@/][^/\s]*\/[^/\s]+$/;
if (newPkg) {
  for (const field of DEPKEYS.concat(['overrides', 'resolutions'])) {
    for (const [n, s] of Object.entries(newPkg[field] || {})) {
      if (typeof s !== 'string') continue;
      if (BADSPEC.test(s)) fail('BAD_SPEC', `package.json ${field}.${n} = ${JSON.stringify(s)} is not a plain registry range.`);
    }
  }
}

// ==================== 6. new / changed direct dependencies ==================
if (newPkg && oldPkg) {
  for (const dk of DEPKEYS) {
    const a = oldPkg[dk] || {}, b = newPkg[dk] || {};
    for (const nm of Object.keys(b)) {
      if (Object.prototype.hasOwnProperty.call(a, nm)) {
        if (a[nm] !== b[nm] && !ackNew.has(nm)) {
          fail('DEP_RANGE_CHANGED', `${dk}.${nm} changed ${JSON.stringify(a[nm])} -> ${JSON.stringify(b[nm])}. Re-commit with GUARD_ALLOW_NEW="${nm}" once you have checked it.`);
        }
      } else if (!ackNew.has(nm)) {
        fail('NEW_DIRECT_DEP', `NEW direct dependency ${dk}.${nm} = ${JSON.stringify(b[nm])}. Adding a dependency must be deliberate. Re-commit with GUARD_ALLOW_NEW="${nm}".`);
      } else {
        info(`accepting new/changed direct dependency ${nm} (${dk})`);
      }
    }
  }
  // overrides/resolutions are NOT mirrored into the lock root, so they need
  // their own check. An override silently repoints a transitive version.
  for (const k of ['overrides', 'resolutions']) {
    if (!sameMap(newPkg[k], oldPkg[k]) && !ackLock) {
      fail('OVERRIDE_DRIFT', `package.json "${k}" changed. Overrides silently repoint transitive versions. Regenerate the lockfile and re-commit with GUARD_ALLOW_LOCK=1.`);
    }
  }
}

// ==================== 7. the project's OWN scripts ==========================
// hasInstallScript structurally cannot cover this, and it is the highest-
// privilege script surface in the repo: Vercel runs `npm run build`, and npm
// runs prebuild/postbuild around it automatically.
if (newPkg) {
  const s = newPkg.scripts || {};
  const sOld = (oldPkg && oldPkg.scripts) || {};
  for (const k of Object.keys(s)) {
    if (ackScript.has(k)) { info(`accepting scripts."${k}" (GUARD_ALLOW_SCRIPT)`); continue; }
    if (ALLOWED_SCRIPT_KEYS.indexOf(k) === -1) {
      fail('ROOT_SCRIPT_KEY', `package.json defines scripts."${k}" = ${JSON.stringify(s[k])}. Only {${ALLOWED_SCRIPT_KEYS.join(', ')}} are permitted; pre*/post*/install hooks run automatically, including on Vercel with your env vars in scope. Re-commit with GUARD_ALLOW_SCRIPT="${k}" if this is deliberate.`);
    } else if (oldPkg && sOld[k] !== s[k]) {
      fail('ROOT_SCRIPT_CHANGED', `package.json scripts."${k}" changed to ${JSON.stringify(s[k])}. Re-commit with GUARD_ALLOW_SCRIPT="${k}".`);
    }
  }
}

process.exit(failed ? 1 : 0);
