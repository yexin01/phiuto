// ST-03 for answer/inline.ts over 100,000 seeded inputs from the grammar's own alphabet (letters, space, `*`, `**`,
// backtick, newline, `# `, `- `, `1. `, a fence, indentation). FE0a's inline.test.ts holds the examples and the hostile
// corpus, inline-scale.test.ts the CPU-time ratios; this file adds the properties that hold for every input: the AST is
// closed, emphasis nests at most ANSWER_MAX_DEPTH deep and lists at most 2, the node count stays within
// ANSWER_MAX_NODES, the same input gives the same AST, and no letter is lost or invented (conservation: every `a` and
// `b` of the input is in the AST, except on a fence line, whose info string the grammar drops on purpose, SQ5).
// Mutation record:
//   seen red 2026-10-09 (scratch copy): a heading drops the first character after `# ` (conservation)
//   seen red 2026-10-09 (scratch copy): spend() allows one node past the budget (`b.nodes < 0`): 501 nodes
import test from "node:test";
import assert from "node:assert/strict";
import { newBudget, parseBody } from "../../../../frontend/src/app/scout/agent/answer/inline.ts";
import type { BodyBlock, BodyInline } from "../../../../frontend/src/app/scout/agent/answer/inline.ts";
import { ANSWER_MAX_CHARS, ANSWER_MAX_DEPTH, ANSWER_MAX_NODES } from "../../../../frontend/src/app/scout/agent/flags.ts";
import { failure, intIn, pick, rng, runKnobs } from "./prng.ts";

const { seed, scale } = runKnobs();
/** Short inputs per run at scale 1 [S]: the spec's 100,000. */
const INPUTS = 100_000 * scale;
/** Long inputs (up to 20,000 units, past the 16 KiB cut) per run at scale 1 [S]. */
const LONG_INPUTS = 200 * scale;
const ALPHABET: readonly string[] = ["a", "b", " ", "*", "**", "`", "\n", "\n\n", "# ", "## ", "- ", "  - ", "1. ", "`".repeat(3), "    "];

type Census = { nodes: number; emDepth: number; listDepth: number; letters: string; unknown: string[] };

function inlineCensus(nodes: readonly BodyInline[], depth: number, c: Census): void {
  for (const n of nodes) {
    c.nodes += 1;
    if (n.t === "text" || n.t === "code") c.letters += n.v;
    else if (n.t === "strong" || n.t === "em") {
      c.emDepth = Math.max(c.emDepth, depth + 1);
      inlineCensus(n.c, depth + 1, c);
    } else if (n.t !== "br") c.unknown.push(JSON.stringify(n).slice(0, 40));
  }
}

function blockCensus(blocks: readonly BodyBlock[], listDepth: number, c: Census): void {
  for (const b of blocks) {
    c.nodes += 1;
    if (b.t === "p") inlineCensus(b.c, 0, c);
    else if (b.t === "code") c.letters += b.v;
    else if (b.t === "list") {
      c.listDepth = Math.max(c.listDepth, listDepth + 1);
      for (const item of b.items) blockCensus(item, listDepth + 1, c);
    } else c.unknown.push(JSON.stringify(b).slice(0, 40));
  }
}

const census = (blocks: readonly BodyBlock[]): Census => {
  const c: Census = { nodes: 0, emDepth: 0, listDepth: 0, letters: "", unknown: [] };
  blockCensus(blocks, 0, c);
  return c;
};

/** The letters the grammar must keep: every `a` and `b`, except on a fence line (its info string is dropped). */
const keptLetters = (text: string): string =>
  text.split("\n").filter((line) => !/^ {0,3}`{3}/.test(line)).join("").replace(/[^ab]/g, "");

function check(text: string, i: number, s: number): void {
  const where = failure(s, i, text);
  const out = parseBody(text, newBudget());
  const c = census(out.blocks);
  assert.deepEqual(c.unknown, [], where);
  assert.ok(c.emDepth <= ANSWER_MAX_DEPTH, `emphasis ${c.emDepth} deep: ${where}`);
  assert.ok(c.listDepth <= 2, `lists ${c.listDepth} deep: ${where}`);
  assert.ok(c.nodes <= ANSWER_MAX_NODES, `${c.nodes} nodes: ${where}`);
  assert.deepEqual(parseBody(text, newBudget()), out, `not deterministic: ${where}`);
  if (!out.shortened) assert.equal(c.letters.replace(/[^ab]/g, "").length, keptLetters(text).length, `a letter was lost or invented: ${where}`);
}

test("100,000 seeded inputs: a closed AST, bounded depth and nodes, deterministic, no letter lost or invented", () => {
  const r = rng(seed);
  for (let i = 0; i < INPUTS; i++) {
    let text = "";
    const length = intIn(r, 0, 60);
    while (text.length < length) text += pick(r, ALPHABET);
    check(text, i, seed);
  }
});

test("long inputs past the 16 KiB cut: the same properties, and the cut is reported", () => {
  const r = rng(seed ^ 1);
  for (let i = 0; i < LONG_INPUTS; i++) {
    let text = "";
    const length = intIn(r, 1_000, 20_000);
    const family = pick(r, [ALPHABET, ["a", "\n\n"], ["- a\n", "  - b\n"], ["*a", "**", " "], ["`a", "b`"], ["# a\n"]]);
    while (text.length < length) text += pick(r, family);
    check(text, i, seed);
    if (text.length > ANSWER_MAX_CHARS) assert.equal(parseBody(text, newBudget()).shortened, true, failure(seed, i, text));
  }
});
