// The two edits to engineClient.ts: four `export` words and a header comment, no deletions. The file
// carries the security session's uncommitted edits, so this reads the text and does not diff it.
// Mutation record:
//   seen red 2026-10-09 (scratch copy): `export` removed from `call` in engineClient.ts
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const text = readFileSync(fileURLToPath(new URL("../../../frontend/src/app/scout/engineClient.ts", import.meta.url)), "utf8");

test("call, writeInit, failure and isRecord are exported for agent/chatClient.ts", () => {
  for (const name of ["call", "writeInit", "failure", "isRecord"]) {
    assert.match(text, new RegExp(`^export (async )?function ${name}\\b`, "m"), name);
  }
});

test("the header names the one door and its one other user", () => {
  assert.match(text, /One door: every engine request goes through the primitives exported below/);
  assert.match(text, /agent\/chatClient\.ts` is the only other module that may import them/);
});

test("nothing it exported before was removed", () => {
  const before = [
    "probeCapacity", "readBrief", "startRun", "getRun", "getSources", "exportUrl", "deleteRun", "openEvents", "parseRetryAfter",
    "parseLedgerEvent", "cleanWire", "forgetDeleteToken", "hasDeleteToken", "startedInThisTab",
  ];
  for (const name of before) assert.match(text, new RegExp(`^export (async )?function ${name}\\b`, "m"), name);
});
