// check-engine-door.mjs against fixture trees: each rule is seen to fail on a bad tree.
// Mutation record:
//   seen red 2026-10-09 (scratch copy): the fetch( rule disabled in check-engine-door.mjs (the Answer.tsx case fails the run)
//   seen red 2026-10-09 (scratch copy): the scheme rule disabled (the agent/x.ts case)
//   seen red 2026-10-09 (scratch copy): the import rule disabled (a third module that imports `call`)
//   seen red 2026-10-09 (scratch copy): the link-scheme word rule disabled (an agent/ file with a quoted mailto:)
//   seen red 2026-10-09 (scratch copy): ENGINE_IMPORT matches `import` only (the re-export test)
//   seen red 2026-10-09 (scratch copy): the specifier extension list drops js and mjs (the re-export/.js test)
//   seen red 2026-10-09 (scratch copy): the `*` form dropped (the import-forms and re-export tests)
import test from "node:test";
import assert from "node:assert/strict";
import { GOOD, SC, run, tree } from "./tree.ts";

const door = (extra: Record<string, string>) => run("check-engine-door.mjs", tree({ ...GOOD, ...extra }));

test("a good tree passes: comments that name fetch( or EventSource are not code", () => {
  const r = door({});
  assert.equal(r.code, 0, r.out);
});

test("fetch( in Answer.tsx fails and names the file and line", () => {
  const r = door({ [`${SC}agent/answer/Answer.tsx`]: "export const x = () => fetch('/a');\n" });
  assert.equal(r.code, 1);
  assert.match(r.out, /agent\/answer\/Answer\.tsx:1/);
});

test("an EventSource outside the two door files fails", () => {
  assert.equal(door({ [`${SC}ScoutRun.tsx`]: "const s = new EventSource(u);\n" }).code, 1);
});

test("a scheme literal under agent/ fails; the same literal elsewhere under scout/ does not", () => {
  assert.equal(door({ [`${SC}agent/x.ts`]: "export const u = \"https://evil.example\";\n" }).code, 1);
  assert.equal(door({ [`${SC}ui.tsx`]: "export const u = \"https://ok.example\";\n" }).code, 0);
});

test("run from somewhere that is not a repo root, it exits 2 instead of passing an empty scan", () => {
  assert.equal(run("check-engine-door.mjs", tree({ "README.md": "x" })).code, 2);
});

test("a module other than chatClient.ts that imports the door's primitives fails, in every import form", () => {
  for (const text of [
    "import { call } from '../engineClient';\n",
    "import { startRun, writeInit as w } from './engineClient';\n",
    "import {\n  failure,\n} from \"./engineClient.ts\";\n",
    "import * as engine from './engineClient';\n",
  ]) {
    const r = door({ [`${SC}Third.tsx`]: text });
    assert.equal(r.code, 1, text);
    assert.match(r.out, /Third\.tsx:\d+ +-> +imports .*engineClient/, text);
  }
  assert.equal(door({ [`${SC}Third.tsx`]: "import { startRun, probeCapacity } from './engineClient';\n" }).code, 0, "the existing API is not the primitives");
  assert.equal(door({ [`${SC}agent/chatClient.ts`]: "import { call, writeInit } from '../engineClient';\nexport const open = () => new EventSource('x');\n" }).code, 0, "chatClient.ts is the one allowed importer");
});

test("XMLHttpRequest, sendBeacon and WebSocket outside the door fail", () => {
  for (const text of ["new XMLHttpRequest();\n", "navigator.sendBeacon('/a');\n", "new WebSocket(u);\n"]) {
    const r = door({ [`${SC}Third.tsx`]: text });
    assert.equal(r.code, 1, text);
    assert.match(r.out, /Third\.tsx:1/, text);
  }
});

test("a quoted link-scheme word under agent/ fails in any case; the same words as object keys do not", () => {
  for (const literal of ['"mailto:a@example.invalid"', "'tel:+46000'", "`sms:1`", '"JaVaScRiPt:alert(1)"', '"data:text/html,x"', '"vbscript:x"']) {
    const r = door({ [`${SC}agent/x.ts`]: `export const u = ${literal};\n` });
    assert.equal(r.code, 1, literal);
    assert.match(r.out, /agent\/x\.ts:1/, literal);
  }
  assert.equal(door({ [`${SC}agent/x.ts`]: "export const o = { data: 1, tel: 2 };\nexport type T = { data: string };\n" }).code, 0, "keys are not literals");
  assert.equal(door({ [`${SC}ui.tsx`]: 'export const u = "mailto:ok@example.invalid";\n' }).code, 0, "only agent/ is held to it");
});

test("a re-export of the door, and a .js specifier, fail like an import (export {..} from, export * from, export * as)", () => {
  for (const text of [
    "export { call } from \"../engineClient\";\n",
    "export { writeInit as w, startRun } from './engineClient.ts';\n",
    "export * from \"../engineClient\";\n",
    "export * as door from './engineClient';\n",
    "import { isRecord } from './engineClient.js';\n",
    "import { failure } from \"./engineClient.mjs\";\n",
  ]) {
    const r = door({ [`${SC}Third.tsx`]: text });
    assert.equal(r.code, 1, text);
    assert.match(r.out, /Third\.tsx:1 +-> +imports .*engineClient/, text);
  }
  assert.equal(door({ [`${SC}Third.tsx`]: "export { startRun } from './engineClient.js';\n" }).code, 0, "re-exporting the existing API is not the primitives");
});

test("negative control: agent/chatClient.ts may import and re-export the primitives", () => {
  const text = "import { call } from '../engineClient.js';\nexport { failure } from '../engineClient';\nexport const open = () => new EventSource('x');\n";
  assert.equal(door({ [`${SC}agent/chatClient.ts`]: text }).code, 0);
});
