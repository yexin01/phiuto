// The sentence a visitor reads for a refusal, a limit or an error (frontend spec 10): the server's
// own detail when there is one, ours only for states the client creates, and never a raw code.
// Run from the repo root: node --test tools/checks/agent/labels.test.ts
// Mutations that must turn it red:
//   A render the code when no detail arrived; B drop the not-connected branch.
//   seen red 2026-10-09 (scratch copy): A
//   seen red 2026-10-09 (scratch copy): B
import { test } from "node:test";
import assert from "node:assert/strict";

import { COPY } from "../../../frontend/src/app/scout/agent/copy.ts";
import { LABELS, cited, alsoRead, explain, isNotConnected, noticeText, stepKind } from "../../../frontend/src/app/scout/agent/labels.ts";

test("the server's sentence is shown as it came", () => {
  const detail = "That is outside what I can help with here.";
  assert.deepEqual(explain("chat_off_topic", detail), { text: detail, tone: "ink" });
  assert.equal(explain("chat_limit_you", `  ${detail} `).text, detail);
});

test("no code ever renders raw: without a detail the fallback sentence is shown", () => {
  for (const code of ["chat_limit_day", "http_500", "some_new_code", "rate_limited"]) {
    const said = explain(code, "   ");
    assert.equal(said.text, COPY.unknownCode); // mutant A: the code itself
    assert.ok(!said.text.includes(code));
  }
});

test("the states the client creates itself use the deck, whatever the server said", () => {
  for (const code of ["chat_off", "not_public", "not_configured"]) {
    assert.deepEqual(explain(code, "A server sentence."), { text: COPY.notConnected, tone: "cut" }); // mutant B: the server sentence
    assert.equal(isNotConnected(code), true);
  }
  assert.deepEqual(explain("network", ""), { text: COPY.cannotReach, tone: "cut" });
  assert.deepEqual(explain("bad_response", "x"), { text: COPY.cannotReach, tone: "cut" });
  assert.equal(isNotConnected("network"), false);
});

test("a tool selects a verb from a closed map and an unknown tool is generic", () => {
  assert.equal(stepKind("platform_help_lookup"), "Platform guide");
  assert.equal(stepKind("get_lead"), "Your scout");
  assert.equal(stepKind("market_size"), "Official figures");
  assert.equal(stepKind("totally_new_tool"), "Step");
  assert.equal(stepKind("constructor"), "Step");
});

test("notices come from a closed map; an unknown one says nothing", () => {
  assert.equal(noticeText("ai_draft"), COPY.notices.ai_draft);
  assert.equal(noticeText("not_a_notice"), "");
  assert.equal(noticeText("constructor"), "");
});

test("no chrome string names money, a token, a model or a vendor, or ends in an exclamation mark", () => {
  const strings = [...Object.values(LABELS).flatMap((v) => (typeof v === "string" ? [v] : Object.values(v))), cited(2), alsoRead(3)];
  assert.ok(strings.length > 20);
  for (const s of strings) assert.doesNotMatch(s, /€|\bEUR\b|\beuros?\b|\btokens?\b|openai|gpt|!/i, s);
});
