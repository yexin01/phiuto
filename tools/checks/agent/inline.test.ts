// S1, S2, S15: text becomes a closed AST. No link syntax, no autolinking, no markup, linear, bounded.
// Mutation record:
//   seen red 2026-10-09 (scratch copy): autolinking added to addText in inline.ts (a run containing :// becomes a link node)
//   seen red 2026-10-09 (scratch copy): the character cap of newBudget() raised to 100,000,000 (the 1 MB line is not cut)
//   seen red 2026-10-09 (scratch copy): the node cap of newBudget() raised to 1,000,000 (5000 list lines are not cut)
// No wall-clock ceiling here: linearity is checked as a CPU-time ratio in inline-scale.test.ts.
import test from "node:test";
import assert from "node:assert/strict";
import { newBudget, parseBody, parseInline, take } from "../../../frontend/src/app/scout/agent/answer/inline.ts";
import type { BodyBlock, BodyInline } from "../../../frontend/src/app/scout/agent/answer/inline.ts";
import { loadCorpus } from "./corpus.ts";

const INLINE_T = new Set(["text", "br", "code", "strong", "em"]);

/** Counts every node, throwing on any kind outside the closed set or a list nested deeper than 2. */
function count(blocks: BodyBlock[], depth = 1): number {
  let n = 0;
  const inline = (list: BodyInline[]): void => {
    for (const node of list) {
      assert.ok(INLINE_T.has(node.t), `inline node ${node.t}`);
      n += 1;
      if (node.t === "strong" || node.t === "em") inline(node.c);
    }
  };
  for (const b of blocks) {
    assert.ok(b.t === "p" || b.t === "code" || b.t === "list", `block node ${b.t}`);
    n += 1;
    if (b.t === "p") inline(b.c);
    if (b.t === "list") {
      assert.ok(depth <= 2, "list depth");
      for (const item of b.items) n += count(item, depth + 1);
    }
  }
  return n;
}
const plain = (list: BodyInline[]): string => list.map((x) => (x.t === "text" || x.t === "code" ? x.v : x.t === "br" ? "\n" : plain(x.c))).join("");
const parse = (text: string): BodyBlock[] => parseBody(text).blocks;

const HOSTILE = [
  "[x](https://evil.example)", "see https://evil.example/x now", "javascript:alert(1)", "JaVaScRiPt:alert(1)", "java\tscript:alert(1)",
  "data:text/html,<script>1</script>", "vbscript:msgbox", "//evil.example/x", "https://bank.example@evil.example", "http://xn--80ak6aa92e.example",
  "[a][1]\n\n[1]: https://evil.example", "<img src=x onerror=alert(1)>", "<a href=\"https://evil.example\">x</a>", "![i](https://evil.example/p.png)",
  "<https://evil.example>", "| a | b |\n|---|---|\n| https://evil.example | x |", "---", "> quote",
];

test("no hostile input makes a node outside the closed set, and a single line stays literal text", () => {
  for (const text of HOSTILE) {
    const blocks = parse(text);
    count(blocks);
    assert.doesNotMatch(JSON.stringify(blocks), /"(href|src|url|link)"/, text);
    if (!text.includes("\n")) assert.equal(blocks.map((b) => (b.t === "p" ? plain(b.c) : "")).join(""), text, text);
  }
});

test("emphasis is markup only as strong or em; **checked** is bold text, never a mark", () => {
  assert.deepEqual(parseInline("a **checked** b *c*", newBudget()), [
    { t: "text", v: "a " }, { t: "strong", c: [{ t: "text", v: "checked" }] }, { t: "text", v: " b " }, { t: "em", c: [{ t: "text", v: "c" }] },
  ]);
  assert.deepEqual(parseInline("2 * 3 * 4 and **open", newBudget()), [{ t: "text", v: "2 * 3 * 4 and **open" }]);
  assert.deepEqual(parseInline("`a<b>` and `open", newBudget()), [{ t: "code", v: "a<b>" }, { t: "text", v: " and `open" }]);
});

test("blocks: a leading # is a bold paragraph, #tag is literal, fences are text, lists stop at depth 2", () => {
  assert.deepEqual(parse("## Heading *x*")[0], { t: "p", c: [{ t: "strong", c: [{ t: "text", v: "Heading " }, { t: "em", c: [{ t: "text", v: "x" }] }] }] });
  assert.deepEqual(parse("#tag")[0], { t: "p", c: [{ t: "text", v: "#tag" }] });
  assert.deepEqual(parse("```\n<b>x</b>\n```\nafter"), [{ t: "code", v: "<b>x</b>" }, { t: "p", c: [{ t: "text", v: "after" }] }]);
  assert.deepEqual(parse("```\nnever closed"), [{ t: "code", v: "never closed" }]);
  const list = parse("- a\n  - b\n    - c\n- d")[0];
  assert.ok(list?.t === "list" && list.items.length === 2);
  if (list?.t === "list") {
    const sub = list.items[0]?.[1];
    assert.ok(sub?.t === "list" && sub.items.length === 2, "b and c share the one nested list");
    assert.equal(list.items[1]?.length, 1);
  }
  assert.equal(parse("1. one\n2) two")[0]?.t, "list");
});

test("a cut never ends inside a surrogate pair", () => {
  const b = newBudget(3);
  assert.equal(take(b, "ab\u{1f600}"), "ab");
  assert.equal(b.shortened, true);
});

test("S15: a 1 MB line, 100k asterisks, 100k backticks and 5000 nested list lines are cut and bounded", () => {
  const cases: [string, string][] = [
    ["line", "a".repeat(1_000_000)], ["stars", "*".repeat(100_000)], ["ticks", "`".repeat(100_000)],
    ["open", "**a ".repeat(50_000)], ["lists", Array.from({ length: 5_000 }, (_, i) => `${" ".repeat(i % 7)}- item ${i}`).join("\n")],
  ];
  for (const [name, text] of cases) {
    const out = parseBody(text);
    assert.ok(count(out.blocks) <= 520, `${name} nodes`);
    assert.equal(out.shortened, true, `${name} says Shortened`);
  }
  assert.equal(parseBody("short").shortened, false);
});

test("the shared corpus: nothing outside the closed set, no link node, under the bounds (linearity: inline-scale.test.ts)", () => {
  for (const c of loadCorpus()) {
    const out = parse(c.text);
    count(out);
    assert.doesNotMatch(JSON.stringify(out), /"(href|src|url|link)"/, c.id);
  }
});
