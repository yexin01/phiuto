// The descriptor loader for the shared hostile corpus and K0a's boundary corpus. These tests build their
// own JSON, so they test the loaders themselves; the corpus-driven tests of the other files read the real files.
import test from "node:test";
import assert from "node:assert/strict";
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { collectCases, expandCase, loadCorpus, loadStripCorpus } from "./corpus.ts";
import { tempDir } from "./tempdir.ts";

test("a text case and a repeat descriptor expand; prefix and suffix are kept", () => {
  assert.equal(expandCase({ id: "a", text: "x\u{200b}y" }), "x\u{200b}y");
  assert.equal(expandCase({ id: "b", repeat: "ab", count: 3 }), "ababab");
  assert.equal(expandCase({ id: "c", repeat: "*", count: 2, prefix: "<", suffix: ">" }), "<**>");
  assert.equal(expandCase({ id: "d", repeat: "a", count: -1 }), null);
});

test("a code-point array expands to the characters; anything else in `cp` is not a case", () => {
  assert.equal(expandCase({ id: "a", cp: [97, 0x200b, 98, 0x1f600] }), "a\u{200b}b\u{1f600}");
  for (const cp of [[-1], [0x110000], [1.5], ["a"], "x", {}]) assert.equal(expandCase({ id: "b", cp }), null, JSON.stringify(cp));
  const [one] = collectCases([{ id: "c", cp: [97, 0x200b], normalised: [97] }]);
  assert.deepEqual([one?.text, one?.normalised], ["a\u{200b}", "a"]);
});

test("a descriptor that would expand past the cap is refused, not allocated", () => {
  assert.throws(() => expandCase({ id: "big", repeat: "aaaa", count: 2_000_000 }), /expands past/);
});

test("the walk finds cases wherever they sit and ignores everything else", () => {
  const json = { version: 1, groups: { links: [{ id: "l1", text: "javascript:x" }], bombs: [{ id: "b1", repeat: "a", count: 5 }] }, note: "n" };
  assert.deepEqual(collectCases(json).map((c) => [c.id, c.text]), [["l1", "javascript:x"], ["b1", "aaaaa"]]);
  assert.equal(collectCases([{ id: "n", text: "t", normalised: "T" }])[0]?.normalised, "T");
});

test("loadCorpus reads a file, FAILS for a missing one and refuses a file with no case in it", () => {
  const dir = tempDir("corpus-");
  const path = join(dir, "c.json");
  writeFileSync(path, JSON.stringify([{ id: "x", text: "y" }]));
  assert.equal(loadCorpus(path).length, 1);
  assert.throws(() => loadCorpus(join(dir, "absent.json")), /not written yet/);
  const empty = join(dir, "empty.json");
  writeFileSync(empty, "{}");
  assert.throws(() => loadCorpus(empty), /holds no case/);
});

test("loadStripCorpus needs at least 30 rows, each with its expected output, and FAILS for a missing file", () => {
  const dir = tempDir("strip-");
  const rows = Array.from({ length: 30 }, (_, i) => ({ id: `r${i}`, cp: [97, i, 98], normalised: [97, 98] }));
  const good = join(dir, "good.json");
  writeFileSync(good, JSON.stringify(rows));
  assert.equal(loadStripCorpus(good).length, 30);
  assert.equal(loadStripCorpus(good)[0]?.normalised, "ab");
  const short = join(dir, "short.json");
  writeFileSync(short, JSON.stringify(rows.slice(0, 29)));
  assert.throws(() => loadStripCorpus(short), /at least 30 rows/);
  assert.throws(() => loadStripCorpus(join(dir, "absent.json")), /not written yet/);
});
