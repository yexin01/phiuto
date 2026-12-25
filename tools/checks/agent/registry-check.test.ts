// check-agent-registry.mjs against fixture trees (FE0 scope: c2, e, f; the rest is printed as not yet enforced).
// Mutation record:
//   seen red 2026-10-09 (scratch copy): the requestSubmit rule disabled (the ScoutEntry.tsx case)
//   seen red 2026-10-09 (scratch copy): startRun removed from the handler-argument rule (the handler case)
//   seen red 2026-10-09 (scratch copy): check (f) compares the two pages as one set again (only the K0-shape case goes red)
import test from "node:test";
import assert from "node:assert/strict";
import { GOOD, SC, run, tree } from "./tree.ts";

const reg = (extra: Record<string, string>) => run("check-agent-registry.mjs", tree({ ...GOOD, ...extra }));
const STARTERS = "backend/tests/fixtures/knowledge/starters.json";
const eight = ["a b", "c d", "e f", "g h", "i j", "k l", "m n", "o p"];
const copy = (list: string[]) => `export const STARTERS = {\n  entry: ${JSON.stringify(list.slice(0, 4))},\n  run: ${JSON.stringify(list.slice(4))},\n};\n`;

test("at FE0 nothing to compare is SKIPPED or NOT YET ENFORCED, and exits 0", () => {
  const r = reg({});
  assert.equal(r.code, 0, r.out);
  assert.match(r.out, /SKIPPED \(f\) starters/);
  assert.match(r.out, /NOT YET ENFORCED \(a\)\(b\)\(c\)\(d\)/);
});

test("requestSubmit anywhere under app/scout fails (c2)", () => {
  const r = reg({ [`${SC}ScoutEntry.tsx`]: "form.requestSubmit();\n" });
  assert.equal(r.code, 1);
  assert.match(r.out, /ScoutEntry\.tsx:1.*requestSubmit/);
});

test("a useAgentAction handler that reaches startRun or a form submit fails (c2); an ordinary one passes", () => {
  const handler = (arg: string) => reg({ [`${SC}Comp.tsx`]: `useAgentAction("leads.view.set", { run: () => ${arg} });\n` }).code;
  assert.equal(handler("startRun(site)"), 1);
  assert.equal(handler("scoutAgain(site, id)"), 1);
  assert.equal(handler("onSubmit()"), 1);
  assert.equal(handler("setView(a)"), 0);
});

test("a scheme literal under agent/ fails (e)", () => {
  assert.equal(reg({ [`${SC}agent/x.ts`]: "export const u = 'http://a.example';\n" }).code, 1);
});

test("the starters in copy.ts must equal starters.json (f)", () => {
  const ok = reg({ [`${SC}agent/copy.ts`]: copy(eight), [STARTERS]: JSON.stringify(eight.map((text) => ({ text }))) });
  assert.equal(ok.code, 0, ok.out);
  assert.equal(reg({ [`${SC}agent/copy.ts`]: copy(eight), [STARTERS]: JSON.stringify([...eight.slice(1), "z z"]) }).code, 1, "one string differs");
  assert.equal(reg({ [`${SC}agent/copy.ts`]: copy(eight.slice(0, 7)), [STARTERS]: JSON.stringify(eight) }).code, 1, "seven of eight");
});

test("(f) with the K0 fixture shape: the front set and the run set are each compared on their page, in `n` order", () => {
  const fixture = (list: string[]) => JSON.stringify({ starters: list.map((text, i) => ({ n: i + 1, page: i < 4 ? "scout" : "run", text })) });
  assert.equal(reg({ [`${SC}agent/copy.ts`]: copy(eight), [STARTERS]: fixture(eight) }).code, 0);
  const swapped = [...eight];
  [swapped[3], swapped[4]] = [swapped[4] as string, swapped[3] as string];
  const r = reg({ [`${SC}agent/copy.ts`]: copy(swapped), [STARTERS]: fixture(eight) });
  assert.equal(r.code, 1, "a starter moved to the other page");
  assert.match(r.out, /STARTERS\.front differs/);
  const reordered = [...eight.slice(0, 3), eight[3] as string].reverse().concat(eight.slice(4));
  assert.equal(reg({ [`${SC}agent/copy.ts`]: copy(reordered), [STARTERS]: fixture(eight) }).code, 1, "same strings, different order");
});
