// The stress kit's own tests: a generator that is not deterministic, knobs that accept junk, a soup without lone
// surrogates or a ratio that cannot tell linear from quadratic would make every other stress file a hope (TEST-06).
// Mutation record:
//   seen red 2026-10-09 (scratch copy): knobs() accepts a seed above 2^32 - 1 ("4294967296")
//   seen red 2026-10-09 (scratch copy): failure() shows the whole input instead of SHOWN_CHARS units
//   seen red 2026-10-09 (scratch copy): cpuRatio() divides by the large run (the quadratic negative control reads about 0.06)
import test from "node:test";
import assert from "node:assert/strict";
import { DEFAULT_SEED, HOSTILE_KEYS, SHOWN_CHARS, cpuRatio, failure, json, knobs, rng, soup } from "./prng.ts";
import type { Json } from "./prng.ts";

test("the generator is deterministic per seed and differs between seeds", () => {
  const a = rng(7), b = rng(7), c = rng(8);
  const xs = Array.from({ length: 1_000 }, () => a());
  assert.deepEqual(Array.from({ length: 1_000 }, () => b()), xs);
  assert.notDeepEqual(Array.from({ length: 1_000 }, () => c()), xs);
  assert.ok(xs.every((x) => x >= 0 && x < 1));
  const mean = xs.reduce((s, x) => s + x, 0) / xs.length;
  assert.ok(Math.abs(mean - 0.5) < 0.05, `mean ${mean}`);
});

test("the knobs take a whole number in range and fall back to the defaults on anything else", () => {
  assert.deepEqual(knobs({}), { seed: DEFAULT_SEED, scale: 1 });
  assert.deepEqual(knobs({ PHIUTO_STRESS_SEED: "42", PHIUTO_STRESS_SCALE: "20" }), { seed: 42, scale: 20 });
  for (const junk of ["-1", "1.5", "1e3", "0x10", "", " ", "4294967296", "seed"]) {
    assert.equal(knobs({ PHIUTO_STRESS_SEED: junk }).seed, DEFAULT_SEED, `seed ${JSON.stringify(junk)}`);
  }
  for (const junk of ["0", "-3", "1001", "2.0", "x"]) assert.equal(knobs({ PHIUTO_STRESS_SCALE: junk }).scale, 1, `scale ${JSON.stringify(junk)}`);
});

test("the soup reaches lone surrogates, strip-set characters and the maximum length", () => {
  const r = rng(1);
  const all = Array.from({ length: 2_000 }, () => soup(r, 64)).join("");
  assert.ok(/[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/.test(all), "a lone surrogate");
  assert.ok(all.includes(String.fromCodePoint(0x202e)) && all.includes(String.fromCharCode(0)), "bidi and NUL");
  const r2 = rng(2);
  assert.ok(Array.from({ length: 500 }, () => soup(r2, 10)).every((s) => s.length <= 10));
});

test("json values respect depth and width and carry hostile keys as own properties", () => {
  const depthOf = (v: Json): number => (v !== null && typeof v === "object" ? 1 + Math.max(0, ...Object.values(v).map(depthOf)) : 0);
  const r = rng(3);
  const seen = new Set<string>();
  for (let i = 0; i < 2_000; i++) {
    const v = json(r, 4, 5);
    assert.ok(depthOf(v) <= 4, `depth ${depthOf(v)}`);
    const walk = (x: Json): void => {
      if (x === null || typeof x !== "object") return;
      const keys = Object.keys(x);
      assert.ok(keys.length <= 5);
      for (const k of keys) seen.add(k);
      Object.values(x).forEach(walk);
    };
    walk(v);
  }
  for (const k of ["__proto__", "constructor", "toString"]) assert.ok(seen.has(k), k);
  assert.ok(HOSTILE_KEYS.includes("__proto__"));
  assert.equal(Object.getPrototypeOf({}), Object.prototype, "generating never touched Object.prototype");
});

test("the failure line names the seed and iteration and shows at most 200 escaped units", () => {
  const line = failure(9, 41, "x".repeat(1_000) + String.fromCharCode(0xd800));
  assert.match(line, /^seed=9 iteration=41 input="x{200}" \(\+801 more\) \(rerun: PHIUTO_STRESS_SEED=9\)$/);
  assert.ok(line.length < SHOWN_CHARS + 120);
  assert.match(failure(1, 2, String.fromCharCode(0xd800, 0x202e)), /\\ud800/, "a lone surrogate is escaped, never raw");
  assert.match(failure(1, 2, { big: 10n }), /10n/, "a BigInt does not make the failure line throw");
});

test("the CPU-time ratio tells linear work from quadratic work (negative control)", () => {
  const linear = cpuRatio((n) => {
    const xs = Array.from({ length: n }, (_, i) => i);
    return () => { let s = 0; for (let k = 0; k < 20; k++) for (const x of xs) s += x; assert.ok(s >= 0); };
  }, 50_000, 4);
  const quadratic = cpuRatio((n) => {
    const xs = Array.from({ length: n }, (_, i) => i);
    return () => { let s = 0; for (const x of xs) for (const y of xs) s += x ^ y; assert.ok(s >= 0); };
  }, 1_500, 4);
  assert.ok(linear < 8, `linear work read ${linear.toFixed(1)}`);
  assert.ok(quadratic > 10, `quadratic work read ${quadratic.toFixed(1)}`);
});
