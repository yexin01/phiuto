// ST-01 and ST-03 for answer/normalize.ts, and the corpus parity fuzz. FE0a's normalize.test.ts holds the examples, the
// shared corpus and K0a's 33 boundary rows; this file adds seeded scale (20,000 strings), idempotence, a growth bound,
// a CPU-time ratio over an object with 100,000 keys, the key-collision rule, and two parity properties that use the
// Python side's own output as the oracle: K0a's strip_corpus.json (each row's `normalised` was generated in Python from
// STRIPPED_RANGES) and BE0's hostile_corpus.json (read only; its secret- and token-shaped cases are skipped, so no
// key-shaped string can reach a failure line).
// Mutation record:
//   seen red 2026-10-09 (scratch copy): NFC before the strip (idempotence: e, ZWSP, combining acute needs two passes)
//   seen red 2026-10-09 (scratch copy): normalizeText counts the output keys for every key (quadratic: ratio about 16 to 20)
//   seen red 2026-10-09 (scratch copy): the first of two colliding keys wins (`if (!Object.hasOwn(out, clean))`)
//   seen red 2026-10-09 (scratch copy): the stripped range U+2066 to U+2069 narrowed to U+2066 to U+2068 (parity with the Python rows)
import test from "node:test";
import assert from "node:assert/strict";
import { normalizeString, normalizeText } from "../../../../frontend/src/app/scout/agent/answer/normalize.ts";
import { loadCorpus, loadStripCorpus } from "../corpus.ts";
import { cpuRatio, failure, intIn, pick, rng, runKnobs, soup } from "./prng.ts";

const { seed, scale } = runKnobs();
/** Strings per property at scale 1 [S]. */
const STRINGS = 20_000 * scale;
/** The worst NFC growth of one UTF-16 unit is 3 (U+FB2C, measured over every code point on 2026-10-07 with Node 25.8.2). */
const NFC_GROWTH_MAX = 3;
/** A CPU-time ratio for 4x the keys: linear reads about 4, quadratic about 16 [S]. */
const RATIO_MAX = 10;

const UNSEEN = /[\u{0000}-\u{0008}\u{000b}-\u{001f}\u{0080}-\u{009f}\u{200b}-\u{200f}\u{2060}\u{feff}\u{202a}-\u{202e}\u{2066}-\u{2069}\u{e0000}-\u{e007f}]/u;

test("normalizeString over 20,000 seeded strings: idempotent, nothing unseen survives, at most 3x longer, NFC", () => {
  const r = rng(seed);
  for (let i = 0; i < STRINGS; i++) {
    const s = soup(r, 64);
    const once = normalizeString(s);
    const where = failure(seed, i, s);
    assert.equal(normalizeString(once), once, where);
    assert.doesNotMatch(once, UNSEEN, where);
    assert.ok(once.length <= NFC_GROWTH_MAX * s.length, where);
    assert.equal(once.normalize("NFC"), once, where);
  }
});

test("normalizeText is linear in the number of keys: 4x the keys well under 16x the CPU time, and 100,000 keys are all kept", () => {
  const wide = (n: number): Record<string, string> => {
    const out: Record<string, string> = {};
    for (let k = 0; k < n; k++) out[`k${k}${String.fromCodePoint(0x200b)}`] = `v${k}`;
    return out;
  };
  const ratio = cpuRatio((n) => {
    const value = wide(n);
    return () => assert.equal(Object.keys(normalizeText(value) as object).length, n);
  }, 2_500 * scale, 4, RATIO_MAX);
  assert.ok(ratio < RATIO_MAX, `normalizeText: 4x the keys cost ${ratio.toFixed(1)}x the CPU time`);
  assert.equal(Object.keys(normalizeText(wide(100_000)) as object).length, 100_000);
});

test("two keys that normalise to one: the later key wins, as JSON.parse's own duplicate rule does", () => {
  const zw = String.fromCodePoint(0x200b);
  assert.deepEqual(normalizeText({ a: 1, [`a${zw}`]: 2 }), { a: 2 });
  assert.deepEqual(normalizeText({ [`a${zw}`]: 2, a: 1 }), { a: 1 });
  assert.deepEqual(normalizeText(JSON.parse('{"a":1,"a":3}')), { a: 3 });
});

/** K0a's rows as code points: which ones the Python side strips, which it keeps. */
function stripTable(): { stripped: number[]; kept: number[] } {
  const stripped: number[] = [], kept: number[] = [];
  for (const row of loadStripCorpus()) {
    const middle = [...row.text][1]?.codePointAt(0);
    if (middle === undefined) continue;
    (row.normalised === row.text ? kept : stripped).push(middle);
  }
  return { stripped, kept };
}

/** BE0's corpus, short cases only, without the secret- and token-shaped ones. */
function shortCases(): { id: string; text: string }[] {
  return loadCorpus().filter((c) => c.text.length <= 4_096 && !/^(key|hex|secret|token)/.test(c.id));
}

test("parity with the Python rows: K0a's stripped code points vanish and its kept ones stay, wherever they are inserted", () => {
  const { stripped, kept } = stripTable();
  assert.ok(stripped.length >= 9 && kept.length >= 9 && stripped.length + kept.length >= 30, `${stripped.length} stripped and ${kept.length} kept rows`);
  const cases = shortCases();
  const r = rng(seed ^ 1);
  for (let i = 0; i < 2_000 * scale; i++) {
    const base = pick(r, cases);
    const chars = [...base.text];
    const inserted: number[] = [];
    for (let k = intIn(r, 1, 6); k > 0; k--) {
      const cp = pick(r, r() < 0.6 ? stripped : kept);
      chars.splice(intIn(r, 0, chars.length), 0, String.fromCodePoint(cp));
      inserted.push(cp);
    }
    const where = `case ${base.id}, inserted ${inserted.map((c) => c.toString(16)).join(" ")}, iteration ${i}, seed ${seed}`;
    const out = normalizeString(chars.join(""));
    // a stripped row vanishes: the result is the clean base with the kept insertions only
    assert.equal(out, normalizeString(chars.filter((ch) => !stripped.includes(ch.codePointAt(0) ?? -1)).join("")), where);
    // a kept row stays: each kept code point occurs as often as in the clean base plus the times it was inserted
    const count = (text: string, cp: number): number => [...text].filter((ch) => ch.codePointAt(0) === cp).length;
    const clean = normalizeString(base.text);
    for (const cp of new Set(inserted.filter((c) => kept.includes(c)))) {
      assert.equal(count(out, cp), count(clean, cp) + inserted.filter((c) => c === cp).length, where);
    }
  }
});

test("parity of concatenation over BE0's corpus: cleaning two texts then joining them is cleaning the join", () => {
  const cases = shortCases();
  const r = rng(seed ^ 2);
  for (let i = 0; i < 2_000 * scale; i++) {
    const a = pick(r, cases), b = pick(r, cases);
    const glue = pick(r, ["", String.fromCodePoint(0x0301), String.fromCodePoint(0x200b), soup(r, 4)]);
    assert.equal(normalizeString(a.text + glue + b.text), normalizeString(normalizeString(a.text) + normalizeString(glue) + normalizeString(b.text)),
      `cases ${a.id} + ${b.id}, iteration ${i}, seed ${seed}`);
  }
});
