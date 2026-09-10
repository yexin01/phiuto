'use strict';
/* tools/guard/triage.js - stage 2 of the secret scan.
 * stdin:  rule \t path \t lineno \t rawline
 * stdout: survivors, with the VALUE MASKED (this output lands in agent
 *         transcripts and CI logs, so it must never print the secret).
 * exit 1 if anything survives.
 *
 * Fixes over the naive version: provider rules are tested FIRST and never
 * suppressed by a placeholder word elsewhere on the line, and EVERY candidate
 * token on the line is evaluated, not just the longest one - otherwise a
 * trailing comment ("// rotate-in-the-vercel-dashboard-quarterly") next to a
 * real key silently swallows it.
 */
let buf = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', d => (buf += d)).on('end', () => {
  const HARD = new Set(['aws-akid', 'private-key-pem', 'github-token', 'google-api-key',
                        'stripe-live', 'slack-token', 'jwt', 'npm-authtoken',
                        'anthropic-key', 'openai-key', 'vercel-token', 'next-public-secret']);
  const PLACEHOLDER = /(example|sample|placeholder|changeme|change[_-]?me|your[_-]?|yours|dummy|redacted|fake|insert[_-]?|replace[_-]?|todo|fixme|notasecret|xxxx|\.\.\.|<|>|\$\{|\{\{)/i;
  const CAND = /[A-Za-z0-9+/=_.~!@#%^&*()?-]{16,}/g;
  const SLUG = /^[a-z][a-z0-9]*([._-][a-z0-9]+)+$/;

  const ent = s => {
    const m = {};
    for (const c of s) m[c] = (m[c] || 0) + 1;
    return -Object.values(m).reduce((a, n) => a + (n / s.length) * Math.log2(n / s.length), 0);
  };
  const mask = v => (!v ? '(literal marker)'
    : v.length > 8 ? v.slice(0, 4) + '*'.repeat(Math.min(v.length - 4, 24))
    : '*'.repeat(v.length));

  let out = 0;
  const seen = new Set();

  for (const line of buf.split('\n')) {
    if (!line.trim()) continue;
    const parts = line.split('\t');
    const rule = parts[0], path = parts[1], ln = parts[2];
    const raw = parts.slice(3).join('\t');
    const key = path + ':' + ln;
    if (seen.has(key)) continue;               // one report per line, not per rule

    const tokens = raw.match(CAND) || [];

    // Provider patterns are exact by construction. Report immediately; never
    // let a comment elsewhere on the line suppress them.
    if (HARD.has(rule)) {
      seen.add(key);
      console.log(`  ${path}:${ln}  [${rule}]  ${mask(tokens.sort((a, b) => b.length - a.length)[0] || '')}`);
      out++;
      continue;
    }

    // Generic rule: any single token that survives all three gates is enough.
    for (const v of tokens) {
      if (PLACEHOLDER.test(v)) continue;
      if (new Set(v).size < 8) continue;                            // aaaa..., all-zero UUIDs
      if (SLUG.test(v) && !/^[0-9a-f-]{32,}$/.test(v)) continue;    // kebab/snake slugs
      if (ent(v) < 3.0) continue;                                   // Shannon bits/char
      seen.add(key);
      console.log(`  ${path}:${ln}  [${rule}]  ${mask(v)}`);
      out++;
      break;
    }
  }
  process.exit(out ? 1 : 0);
});
