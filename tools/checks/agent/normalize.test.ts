// S14: unseen characters are stripped, then NFC, in every string slot of a frame.
// The Python twin is knowledge.hygiene.normalise_text; the shared hostile corpus and K0a's boundary corpus pin both.
// Mutation record (a mutant is applied with an exact-string Edit, this file is run, it must be red,
// and the inverse Edit restores it):
//   seen red 2026-10-09 (scratch copy): NFC before the strip in normalizeString (the U+00E9 case fails)
//   seen red 2026-10-09 (scratch copy): normalizeText returns a too-deep value unchanged instead of null (the depth case fails)
//   seen red 2026-10-09 (scratch copy): the stripped range U+2066 to U+2069 widened to U+2066 to U+206A (only the K0a boundary corpus test fails)
//   seen red 2026-10-09 (scratch copy): the `__proto__` drop removed (only the prototype test fails)
//   seen red 2026-10-09 (scratch copy): MAX_DEPTH 32 widened to 33 (only the depth boundary test fails)
import test from "node:test";
import assert from "node:assert/strict";
import { normalizeString, normalizeText } from "../../../frontend/src/app/scout/agent/answer/normalize.ts";
import { loadCorpus, loadStripCorpus } from "./corpus.ts";

const UNSEEN_SAMPLES = [
  "\u0000", "\u0008", "\u000b", "\u000d", "\u001f", "\u0085", "\u009f", "\u{200b}", "\u{200c}", "\u{200d}", "\u{200e}", "\u{200f}",
  "\u{2060}", "\u{feff}", "\u{202a}", "\u{202e}", "\u{2066}", "\u{2069}", "\u{e0000}", "\u{e0041}", "\u{e007f}",
];

test("every unseen code point is stripped, newline and tab and case stay", () => {
  for (const ch of UNSEEN_SAMPLES) assert.equal(normalizeString(`a${ch}b`), "ab", `U+${ch.codePointAt(0)?.toString(16)}`);
  assert.equal(normalizeString("SCB\n\tsource"), "SCB\n\tsource");
  const kept = "a\u007fb\u{ad}c\u{2028}d\u{34f}e";
  assert.equal(normalizeString(kept), kept, "DEL, the soft hyphen, U+2028 and U+034F are kept, as in the Python twin");
});

test("strip first, then NFC: e + ZWSP + combining acute is one code point", () => {
  const out = normalizeString("e\u{200b}\u{301}");
  assert.equal([...out].length, 1);
  assert.equal(out.codePointAt(0), 0xe9);
});

test("a hostile string in every slot of a decoded frame is cleaned, keys included, and __proto__ is dropped", () => {
  const dirty = "x\u{202e}\u{200b}\u{e0041}y";
  const frame = JSON.parse(
    `{"kind":"answer","label":"${dirty}","blocks":[{"text":"${dirty}","claims":[{"text":"${dirty}","quote":"${dirty}"}]}],` +
      `"sources":[{"title":"${dirty}","host":"${dirty}","publisher":"${dirty}"}],"suggestions":["${dirty}"],"notices":["${dirty}"],"k\\u200bey":"v","__proto__":{"polluted":true}}`,
  );
  const clean = normalizeText(frame) as Record<string, unknown>;
  const walk = (v: unknown): string[] => (typeof v === "string" ? [v] : v && typeof v === "object" ? Object.entries(v).flatMap(([k, x]) => [k, ...walk(x)]) : []);
  for (const s of walk(clean)) assert.doesNotMatch(s, /[\u{200b}\u{202e}]|\u{e0041}/u);
  assert.equal(clean.key, "v");
  assert.equal(Object.keys(clean).includes("__proto__"), false);
  assert.equal(({} as Record<string, unknown>).polluted, undefined);
});

test("a value nested deeper than a frame can be is dropped, not passed through", () => {
  let deep: unknown = "x\u{200b}";
  for (let i = 0; i < 40; i++) deep = { a: deep };
  assert.doesNotMatch(JSON.stringify(normalizeText(deep)), /x/);
});

test("a dropped __proto__ key does not set the result's prototype, with or without a hidden character in the key", () => {
  for (const key of ["__proto__", "__pro\u{200b}to__"]) {
    const frame = JSON.parse(`{"${key}":{"polluted":"yes"},"a":"b"}`);
    const out = normalizeText(frame) as Record<string, unknown>;
    assert.equal(Object.getPrototypeOf(out), Object.prototype, key);
    assert.equal(out.polluted, undefined, key);
    assert.equal(out.a, "b", key);
    assert.equal(({} as Record<string, unknown>).polluted, undefined, key);
  }
});

test("the depth boundary: 32 levels of objects survive, 33 end in null", () => {
  const nest = (levels: number): unknown => {
    let v: unknown = "x\u{200b}y";
    for (let i = 0; i < levels; i++) v = { a: v };
    return v;
  };
  const leaf = (v: unknown): unknown => {
    let cur = v;
    while (cur !== null && typeof cur === "object") cur = (cur as Record<string, unknown>).a;
    return cur;
  };
  assert.equal(leaf(normalizeText(nest(32))), "xy");
  assert.equal(leaf(normalizeText(nest(33))), null);
  assert.equal(normalizeText(nest(33)) !== null, true);
  let arr: unknown = "s";
  for (let i = 0; i < 33; i++) arr = [arr];
  assert.equal(JSON.stringify(normalizeText(arr)), "[".repeat(32) + "null" + "]".repeat(32));
});

test("the shared corpus: nothing unseen survives and the walk is idempotent; where a case carries `normalised`, the output equals it", () => {
  for (const c of loadCorpus()) {
    const once = normalizeString(c.text);
    assert.doesNotMatch(once, /[\u0000-\u0008\u000b-\u001f\u0080-\u009f\u{200b}-\u{200f}\u{2060}\u{feff}\u{202a}-\u{202e}\u{2066}-\u{2069}\u{e0000}-\u{e007f}]/u, c.id);
    assert.equal(normalizeString(once), once, c.id);
    if (c.normalised !== null) assert.equal(once, c.normalised, c.id);
  }
});

// K0a writes the boundary corpus before this plan runs: a missing file is a failure, never a skip. Its rows are
// {id, cp: number[], normalised: number[]}: loadStripCorpus builds both texts with String.fromCodePoint.
test("the K0a boundary corpus: both ends of every stripped range and every neighbour", () => {
  const rows = loadStripCorpus();
  assert.ok(rows.length >= 30);
  for (const r of rows) assert.equal(normalizeString(r.text), r.normalised, r.id);
});
