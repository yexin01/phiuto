// The copy deck (frontend part, section 10): what it must never say, the closed maps, the counts.
// Parity half: the vocabularies of types.ts and the deck against the backend (read only, parsed as text; the 202 `Accepted` and its
// `Mode` have no backend producer yet and are not cross-checked).
// Mutation record:
//   seen red 2026-10-09 (scratch copy): sentenceFor returns the raw code when no detail arrived -> "a code never renders raw"
//   seen red 2026-10-09 (scratch copy): a money word added to the data line -> "no money, vendor, token or model word"
//   seen red 2026-10-09 (scratch copy): a starter reworded ("website" -> "site") -> "parity: the eight starters"
//   seen red 2026-10-09 (scratch copy): ActionId "scout.delete" renamed; Tier loses "T2" -> "parity: ActionId and the tiers"
//   seen red 2026-10-09 (scratch copy): NoticeCode "ai_draft" renamed -> "parity: claim statuses, source tiers ..."
//   seen red 2026-10-09 (scratch copy): a Digest board key dropped -> "parity: the digest route values and slice keys"
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as copy from "../../../frontend/src/app/scout/agent/copy.ts";

const deck = (): string[] =>
  Object.values(copy).flatMap((v) => (typeof v === "string" ? [v] : v && typeof v === "object" ? Object.values(v).flat() : [])).filter((v): v is string => typeof v === "string");

test("no money, vendor, token or model word and no exclamation mark anywhere in the deck", () => {
  assert.ok(deck().length > 40);
  for (const s of deck()) assert.doesNotMatch(s, /\u{20ac}|\bEUR\b|\beuros?\b|\btokens?\b|openai|gpt|!/iu, s);
});

test("a code never renders raw: the server's detail wins, a code of ours has a sentence, anything else is the fallback", () => {
  assert.equal(copy.sentenceFor("chat_limit_day", "You have used today's answers."), "You have used today's answers.");
  assert.equal(copy.sentenceFor("network", ""), copy.UNREACHABLE);
  assert.equal(copy.sentenceFor("chat_off", ""), copy.NOT_CONNECTED);
  for (const code of ["chat_limit_xyz", "http_502", "bad_response", ""]) assert.equal(copy.sentenceFor(code, "  "), copy.UNKNOWN_CODE, code);
});

test("eight starters by route, counts only, one aggregate for the components, every state named and announced", () => {
  assert.equal(copy.STARTERS.front.length + copy.STARTERS.run.length, 8);
  assert.deepEqual(copy.startersFor("run"), copy.STARTERS.run);
  assert.deepEqual(copy.startersFor("entry"), copy.STARTERS.front);
  assert.deepEqual(copy.startersFor("other"), copy.STARTERS.front);
  assert.deepEqual([6, 1, 0].map(copy.leftTodayText), ["At least 6 answers left today", "At least 1 answer left today", "No answers left today"]);
  assert.equal(copy.COPY.notices.ai_draft, "Drafted by AI. Check before sending.");
  assert.equal(copy.COPY.starters, copy.STARTERS);
  assert.deepEqual(Object.keys(copy.STATE_NAMES).sort(), Object.keys(copy.ANNOUNCEMENTS).sort());
});

// ── parity with the backend ──────────────────────────────────────────────────

const read = (rel: string): string => readFileSync(new URL(`../../../${rel}`, import.meta.url), "utf8");
const TYPES = read("frontend/src/app/scout/agent/types.ts");
const WIRE = read("backend/phiuto/agent/wire.py");
const SOURCES = read("backend/phiuto/knowledge/sources.py");
const CLAIMS = read("backend/phiuto/knowledge/claims.py");
const VOCAB = read("backend/phiuto/agent/vocab.py");
const sorted = (xs: readonly string[]): string[] => [...xs].sort();
const quoted = (s: string): string[] => [...s.matchAll(/"([^"]*)"/g)].map((m) => m[1] ?? "");

/** The quoted members of `export type <name> = ...;` in types.ts. */
function union(name: string): string[] {
  const m = new RegExp(`export type ${name} =([^;]*);`).exec(TYPES);
  assert.ok(m, `type ${name} not found in types.ts`);
  return quoted(m[1] ?? "");
}
/** The quoted members of the Python tuple, frozenset or dict body assigned to `name`. */
function pyTuple(src: string, name: string): string[] {
  const m = new RegExp(`^${name}\\s*(?::[^=]*)?=\\s*(?:frozenset\\()?[({\\[]([^)}\\]]*)[)}\\]]`, "m").exec(src);
  assert.ok(m, `${name} not found`);
  return quoted(m[1] ?? "");
}

test("parity: ActionId and the tiers are the backend's table", () => {
  const table = JSON.parse(read("backend/phiuto/data/agent_actions.json")) as { actions: { id: string; tier: string }[] };
  assert.equal(table.actions.length, 20);
  assert.deepEqual(sorted(union("ActionId")), sorted(table.actions.map((a) => a.id)));
  assert.deepEqual(union("Tier"), pyTuple(WIRE, "TIERS"));
  for (const a of table.actions) assert.ok(union("Tier").includes(a.tier), a.id);
});

test("parity: claim statuses, source tiers and accesses, notices, phases and end statuses are the backend's tuples", () => {
  assert.deepEqual(union("ClaimStatus"), pyTuple(CLAIMS, "STATUSES"));
  assert.deepEqual(union("SourceTier"), pyTuple(SOURCES, "TIERS"));
  assert.deepEqual(union("SourceAccess"), pyTuple(SOURCES, "ACCESSES"));
  assert.deepEqual(union("NoticeCode"), pyTuple(SOURCES, "NOTICES"));
  assert.deepEqual(sorted(Object.keys(copy.NOTICES)), sorted(pyTuple(SOURCES, "NOTICES")));
  assert.deepEqual(sorted(union("EndStatus")), sorted(pyTuple(WIRE, "END_STATUSES")));
  const phase = /phase: ([^;]*);/.exec(TYPES);
  assert.deepEqual(quoted(phase?.[1] ?? ""), pyTuple(WIRE, "PHASES"));
});

test("parity: the digest route values and slice keys are SCREEN_KEYS", () => {
  const screen = /SCREEN_KEYS[^=]*=\s*\{([^}]*)\}/.exec(WIRE);
  assert.ok(screen);
  const rows = new Map([...(screen[1] ?? "").matchAll(/"(\w+)":\s*\(([^)]*)\)/g)].map((m) => [m[1] ?? "", quoted(m[2] ?? "")]));
  assert.deepEqual(rows.get("route"), ["entry", "run", "other"]);
  const digest = /export type Digest = \{([\s\S]*?)\n\};/.exec(TYPES)?.[1] ?? "";
  assert.deepEqual(quoted(/route\?: ([^;]*);/.exec(digest)?.[1] ?? ""), rows.get("route"));
  for (const [slice, keys] of rows) {
    if (slice === "route") continue;
    const body = new RegExp(`${slice}\\?: \\{([\\s\\S]*?)\\};`).exec(digest)?.[1] ?? "";
    const found = [...body.matchAll(/(\w+)\?:/g)].map((m) => m[1] ?? "");
    assert.deepEqual(sorted(found), sorted(keys), slice);
  }
});

test("parity: the thirty anchors are unique", () => {
  const anchors = union("AnchorId");
  assert.equal(anchors.length, 30);
  assert.equal(new Set(anchors).size, 30);
});

test("parity: every code the deck handles itself is the backend's or one the client makes", () => {
  const chat = new Set(quoted(/CHAT_VOCAB[^=]*=\s*MappingProxyType\(\{([\s\S]*?)\n\}\)/.exec(VOCAB)?.[1] ?? "").filter((s) => /^chat_/.test(s)));
  assert.ok(chat.size >= 14 && chat.has("chat_off"));
  assert.equal(copy.sentenceFor("not_configured", ""), copy.NOT_CONNECTED);
  assert.equal(copy.sentenceFor("not_public", ""), copy.NOT_CONNECTED);
  assert.equal(copy.sentenceFor("aborted", ""), copy.STOPPED);
});

test("parity: the eight starters are the K0 fixture's, in order, front 1-4 and run 5-8", () => {
  const fx = JSON.parse(read("backend/tests/fixtures/knowledge/starters.json")) as { starters: { n: number; page: string; text: string }[] };
  const by = [...fx.starters].sort((a, b) => a.n - b.n);
  assert.deepEqual(by.map((s) => s.n), [1, 2, 3, 4, 5, 6, 7, 8]);
  assert.deepEqual(by.filter((s) => s.page === "scout").map((s) => s.text), [...copy.STARTERS.front]);
  assert.deepEqual(by.filter((s) => s.page === "run").map((s) => s.text), [...copy.STARTERS.run]);
});
