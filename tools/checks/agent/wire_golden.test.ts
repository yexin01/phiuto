// Cross-language wire parity (plan X1, Task 1): the client parses the frames the backend builds, the bodies the client builds are
// the bodies the backend accepts, the client's caps never exceed the server's and both read the same closed lists.
// backend/tests/fixtures/agent/wire_golden.json is the shared contract; the Python twin is backend/tests/test_agent_wire_golden.py.
// Change the file only on purpose, in the same sitting as both sides.
//
// Mutation rows (record "seen red <date>: <mutation>" here when you have seen each one red; apply the ones that touch another
// plan's file in the overlay copy of the execution protocol, never in the shared tree):
//   M1  (Python twin) status_frame writes `stage` instead of `phase`
//   M2  parseFrame reads `stage` instead of `phase`
//   M3  a golden intent frame names a mode the closed list does not have
//   M4  a golden request body carries a key the server does not know
//   M5  one corpus manifest digest is altered
//   M6  the client's HISTORY_ITEM_MAX rises above the server's cap
//   M7  the client forgets the notice code `module_stale`
//   M8  (Python twin) the server's ACTIONS_MAX rises to 65
//   M9  the client stops reading `partial`
// seen red 2026-10-09 (scratch copy): M2, M3, M4, M5, M6, M7, M9. The Python twin saw M1, M8, M10, M11 red.
import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { assembleBody, parseAccepted, parseEnd, parseFrame } from "../../../frontend/src/app/scout/agent/chatWire.ts";
import type { TurnInput } from "../../../frontend/src/app/scout/agent/chatWire.ts";
import * as flags from "../../../frontend/src/app/scout/agent/flags.ts";
import { loadCorpus } from "./corpus.ts";

type Golden = {
  frames: { name: string; seq: number; wire: Record<string, unknown> }[];
  requests: { name: string; input: TurnInput; body: unknown }[];
  accepted: { name: string; body: unknown; expect: unknown }[];
  end_statuses: string[];
  caps: { server: Record<string, number> };
  vocab: Record<string, string[]>;
  corpus_sha256: Record<string, string>;
};

const golden = JSON.parse(readFileSync(new URL("../../../backend/tests/fixtures/agent/wire_golden.json", import.meta.url), "utf8")) as Golden;

/** What the client's parser makes of a frame the backend sent: the same fields, plus the two the client always carries. */
function expectedParse(wire: Record<string, unknown>): unknown {
  if (wire.kind === "intent") {
    return { ...wire, steps: (wire.steps as Record<string, unknown>[]).map((step) => ({ ...step, confirm: null })) };
  }
  if (wire.kind === "limit") return { retry_after_s: null, ...wire };
  return wire;
}

/** sha256 over the UTF-16LE code units as eight groups of eight hex digits joined by "_": the Python twin's `_digest`. */
function digest(text: string): string {
  const raw = createHash("sha256").update(Buffer.from(text, "utf16le")).digest("hex");
  return Array.from({ length: 8 }, (_unused, i) => raw.slice(i * 8, i * 8 + 8)).join("_");
}

for (const c of golden.frames) {
  test(`the client parses the frame the backend builds: ${c.name}`, () => {
    assert.deepEqual(parseFrame(JSON.stringify(c.wire)), expectedParse(c.wire));
  });
}

for (const c of golden.requests) {
  test(`the body the client builds is the body the backend accepts: ${c.name}`, () => {
    const built = assembleBody(c.input);
    assert.equal(built.ok, true);
    assert.deepEqual(built.ok ? built.body : null, c.body);
  });
}

for (const c of golden.accepted) {
  test(`the 202 is read as the backend sends it: ${c.name}`, () => {
    assert.deepEqual(parseAccepted(c.body), c.expect);
  });
}

test("every end status the backend sends is read as itself, and anything else is failed", () => {
  for (const status of golden.end_statuses) assert.equal(parseEnd(JSON.stringify({ status })), status);
  assert.equal(parseEnd(JSON.stringify({ status: "gone" })), "failed");
  assert.equal(parseEnd("not json"), "failed");
});

test("the client's caps never exceed the server's, and the message cap is the same number", () => {
  const s = golden.caps.server;
  assert.equal(flags.MESSAGE_MAX, s.message);
  assert.ok(flags.HISTORY_MAX_ITEMS <= s.history_items, "history items");
  assert.ok(flags.HISTORY_ITEM_MAX <= s.history_item, "history item length");
  assert.ok(flags.HISTORY_MAX_ITEMS * flags.HISTORY_ITEM_MAX <= s.history_total, "history total");
  assert.ok(flags.DIGEST_MAX_BYTES <= s.screen_bytes, "digest bytes");
  assert.ok(flags.ACTIONS_MAX <= s.actions, "actions");
});

test("every closed value the backend sends is read, and one it does not know is not", () => {
  const v = golden.vocab;
  const read = (kind: string, rest: Record<string, unknown>): Record<string, unknown> | null =>
    parseFrame(JSON.stringify({ seq: 1, kind, ...rest })) as Record<string, unknown> | null;
  const answer = (extra: Record<string, unknown>) => ({ blocks: [], suggestions: [], sources: [], notices: [], lang: "en", ...extra });
  for (const phase of v.phases) assert.equal(read("status", { phase })?.phase, phase, phase);
  assert.equal(read("status", { phase: "thinking" }), null);
  for (const notice of v.notices) assert.deepEqual(read("answer", answer({ notices: [notice] }))?.notices, [notice], notice);
  assert.deepEqual(read("answer", answer({ notices: ["not_a_notice"] }))?.notices, []);
  for (const status of v.claim_statuses) {
    const blocks = read("answer", answer({ blocks: [{ text: "t", claims: [{ text: "c", status, source_ids: [] }] }] }))?.blocks as { claims: { status: string }[] }[];
    assert.equal(blocks[0]?.claims[0]?.status, status, status);
  }
  const oneStep = [{ action_id: "leads.view.set", args: { view: "board" }, tier: "T1" }];
  for (const mode of v.intent_modes) assert.equal(read("intent", { mode, steps: oneStep })?.mode, mode, mode);
  assert.equal(read("intent", { mode: "show", steps: oneStep }), null);
  for (const tier of v.step_tiers) {
    const steps = read("intent", { mode: "guide", steps: [{ action_id: "leads.view.set", args: {}, tier }] })?.steps as { tier: string }[] | undefined;
    assert.equal(steps?.[0]?.tier, tier, tier);
  }
});

test("the hostile corpus expands to the same code units as the backend's loader", () => {
  const cases = loadCorpus();
  assert.notEqual(cases, null, "hostile_corpus.json is missing: plan X1 runs after BE0, so a missing corpus is a failure, never a skip");
  const recorded = Object.keys(golden.corpus_sha256).length;
  assert.ok(recorded > 0, "the manifest is not recorded: run the recording test once (plan X1, Task 1, Step 5)");
  let compared = 0;
  for (const c of cases ?? []) {
    const want = golden.corpus_sha256[c.id];
    if (want === undefined) continue; // a template case: only the backend expands those
    assert.equal(digest(c.text), want, c.id);
    compared += 1;
  }
  assert.equal(compared, recorded);
});
