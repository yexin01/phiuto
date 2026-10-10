// S19 (scout text follows the chip), S14 (every string slot of a frame is normalised), the request
// body, the 202 and the failure map. No browser, no network, no storage: everything here is pure.
// Mutation record:
//   seen red 2026-10-09 (scratch copy): buildHistory without its scoutTag test (the three S19 tests fail)
//   seen red 2026-10-09 (scratch copy): buildHistory slices to 8 before it filters (a held-back turn crowds out older ones)
//   seen red 2026-10-09 (scratch copy): parseFrame skips the deep normalizeText walk (a hostile slot survives; S14 and corpus tests)
//   seen red 2026-10-09 (scratch copy): assembleBody keeps the scout slices when no scout is bound
//   seen red 2026-10-09 (scratch copy): classifyFailure passes the HTTP error sentence on uncleaned and uncut
//   seen red 2026-10-09 (scratch copy): an intent frame with no steps is accepted (parseSteps without its empty check)
//   seen red 2026-10-09 (scratch copy): bytesOf rethrows for a BigInt or a cycle (X3-01); the empty check reads the message before normalizeString (X3-02)
// Fix round 2 (review survivors and minors), each red on its own named test only:
//   seen red 2026-10-09 (scratch copy): the 202 turn regex without `$`; SCOUT_HEX without `^`; SCOUT_HEX without `$`
//   seen red 2026-10-09 (scratch copy): any non-undefined confirm passed on; the action dedupe removed; the step tool regex removed
//   seen red 2026-10-09 (scratch copy): the limit floor dropped (-COUNT_MAX); parseEnd without normalizeText
//   seen red 2026-10-09 (scratch copy): the pair test `> 0xd800`; the pair test `< 0xdbff`
//   seen red 2026-10-09 (scratch copy): cutText keeps lone surrogates; buildHistory's emptiness without normalizeString; any Retry-After passed on
// Fix round 3: seen red 2026-10-09 (scratch copy): cutText without its NFC after the surrogate drop (the X3 846 re-parse test)
import test from "node:test";
import assert from "node:assert/strict";
import {
  assembleBody, buildHistory, classifyFailure, cutText, flattenAnswer, langOf, newTurnId, parseAccepted, parseEnd, parseFrame,
} from "../../../frontend/src/app/scout/agent/chatWire.ts";
import type { HistoryMessage } from "../../../frontend/src/app/scout/agent/chatWire.ts";
import * as copy from "../../../frontend/src/app/scout/agent/copy.ts";
import { loadCorpus } from "./corpus.ts";

const A = "a".repeat(32);
const B = "b".repeat(32);
const m = (text: string, scoutTag: string | null, role: "user" | "assistant" = "user"): HistoryMessage => ({ role, text, scoutTag });

test("S19: chip off or no run (bound null) sends only untagged messages", () => {
  const all = [m("front question", null), m("about scout A", A), m("answer about A", A, "assistant")];
  assert.deepEqual(buildHistory(all, null).map((h) => h.text), ["front question"]);
});

test("S19: a changed link (A to B) drops A's turns; the same link keeps them; null to A is not a change", () => {
  const all = [m("front", null), m("about A", A)];
  assert.deepEqual(buildHistory(all, B).map((h) => h.text), ["front"]);
  assert.deepEqual(buildHistory(all, A).map((h) => h.text), ["front", "about A"]);
  assert.deepEqual(buildHistory([m("front", null)], A).map((h) => h.text), ["front"]);
});

test("S19: filter first, then take the last 8", () => {
  const all = [...Array.from({ length: 10 }, (_, i) => m(`u${i}`, null)), ...Array.from({ length: 6 }, (_, i) => m(`t${i}`, A))];
  const sent = buildHistory(all, null);
  assert.equal(sent.length, 8);
  assert.equal(sent[0]?.text, "u2");
});

test("history items are cut to 1 KiB without a lone surrogate, and empty ones are dropped", () => {
  const sent = buildHistory([m("a".repeat(1_023) + "\u{1f600}", null), m("   ", null)], null);
  assert.equal(sent.length, 1);
  assert.equal(sent[0]?.text.length, 1_023);
  assert.equal(cutText("ab\u{1f600}", 3), "ab");
});

test("flattenAnswer is plain claim text, no marks, no unknown claims", () => {
  const text = flattenAnswer({
    blocks: [
      { text: "ignored", claims: [{ text: "One.", status: "stated", source_ids: ["s1"] }, { text: "Gone.", status: "unknown", source_ids: [] }] },
      { text: "Authored.", claims: [] },
    ],
  });
  assert.equal(text, "One. Authored.");
});

const base = { message: "  hello  ", history: [], bound: null, screen: {}, actions: [], lang: "" as const, turnId: "t".repeat(22) };

test("the body carries `scout` only with a bound scout, and the scout slices only with it", () => {
  const screen = { route: "run", entry: { step: "typing" }, run: { phase: "live" }, board: { shown: 3 }, sources: { lane: "x" }, ui: { nav_open: false } };
  const off = assembleBody({ ...base, screen });
  assert.ok(off.ok);
  if (off.ok) {
    assert.equal("scout" in off.body, false);
    assert.deepEqual(Object.keys(off.body.screen ?? {}).sort(), ["entry", "route", "ui"]);
    assert.equal(off.body.message, "hello");
  }
  const on = assembleBody({ ...base, screen, bound: A });
  assert.ok(on.ok);
  if (on.ok) {
    assert.equal(on.body.scout, A);
    assert.equal(Object.keys(on.body.screen ?? {}).length, 6);
  }
});

test("the body refuses an empty or over-long message and a malformed scout, caps the digest and the action list", () => {
  assert.deepEqual(assembleBody({ ...base, message: "   " }), { ok: false, reason: "empty" });
  assert.deepEqual(assembleBody({ ...base, message: "x".repeat(2_001) }), { ok: false, reason: "too_long" });
  assert.deepEqual(assembleBody({ ...base, bound: "not-hex" }), { ok: false, reason: "bad_scout" });
  const big = assembleBody({ ...base, screen: { route: "other", ui: { x: "y".repeat(3_000) } } });
  assert.ok(big.ok && Object.keys(big.body.screen ?? {}).length === 0);
  const ids = Array.from({ length: 60 }, (_, i) => `leads.x${i}`);
  const many = assembleBody({ ...base, actions: [...ids, "leads.x1", "BAD ID", "a".repeat(60)] });
  assert.ok(many.ok && many.body.actions?.length === 48 && !many.body.actions.includes("BAD ID"));
});

test("a digest JSON cannot hold (a BigInt, a cycle) is dropped, never thrown (X3-01)", () => {
  const cyclic: Record<string, unknown> = { route: "run" };
  cyclic.self = cyclic;
  for (const screen of [{ route: "run", n: 10n }, cyclic]) {
    const out = assembleBody({ ...base, screen });
    assert.ok(out.ok);
    if (out.ok) assert.deepEqual(out.body.screen, {});
  }
});

test("a message of only unseen characters is empty, one with text keeps its text (X3-02)", () => {
  for (const message of ["\u{200b}\u{200b}", "\u{1}".repeat(10), "\u{202e} "]) {
    assert.deepEqual(assembleBody({ ...base, message }), { ok: false, reason: "empty" }, JSON.stringify(message));
  }
  const kept = assembleBody({ ...base, message: "a\u{200b}b" });
  assert.ok(kept.ok && kept.body.message === "ab");
});

test("history is trimmed oldest first until the body fits 16 KiB", () => {
  const history = Array.from({ length: 8 }, (_, i) => ({ role: "user" as const, text: `${i}`.padEnd(1, "x") + "\u{1f600}".repeat(511) }));
  const out = assembleBody({ ...base, history });
  assert.ok(out.ok);
  if (out.ok) {
    assert.ok(new TextEncoder().encode(JSON.stringify(out.body)).length <= 16 * 1_024);
    assert.ok(out.body.history.length < 8);
    assert.equal(out.body.history.at(-1)?.text.startsWith("7"), true);
  }
});

test("a turn id is 22 base64url characters and fresh each time", () => {
  assert.match(newTurnId(), /^[A-Za-z0-9_-]{22}$/);
  assert.notEqual(newTurnId(), newTurnId());
  assert.equal(newTurnId(new Uint8Array(16).fill(255)), "_____________________w");
});

test("the language hint is sv, en or empty", () => {
  assert.deepEqual(["sv-SE", "sv", "en-GB", "EN", "de-DE", "", "svx"].map(langOf), ["sv", "sv", "en", "en", "", "", ""]);
});

test("the 202: only a bad turn or mode fails it; other keys are optional and extras are ignored", () => {
  const turn = "0".repeat(31) + "f";
  assert.deepEqual(parseAccepted({ turn, mode: "scout", left_today: 6, chat_open: true, extra: 1 }), { turn, mode: "scout", left_today: 6, chat_open: true });
  assert.deepEqual(parseAccepted({ turn, mode: "front" }), { turn, mode: "front", left_today: null, chat_open: null });
  assert.equal(parseAccepted({ turn, mode: "front", left_today: 500 })?.left_today, 99);
  assert.equal(parseAccepted({ turn, mode: "front", chat_open: "yes" })?.chat_open, null);
  for (const bad of [null, [], { mode: "front" }, { turn: "XYZ", mode: "front" }, { turn, mode: "wide" }, { turn: turn.toUpperCase(), mode: "front" }]) {
    assert.equal(parseAccepted(bad), null);
  }
});

const DIRTY = "x\u{202e}\u{200b}\u{e0041}y";
const slots = (v: unknown): string[] => (typeof v === "string" ? [v] : v && typeof v === "object" ? Object.values(v).flatMap(slots) : []);

test("S14: a hostile string in every string slot of every frame kind is cleaned", () => {
  const raws = [
    { kind: "step", seq: 1, tool: "market_size", label: DIRTY, ok: true },
    { kind: "refusal", seq: 2, code: "chat_off_topic", detail: DIRTY },
    {
      kind: "answer", seq: 3, lang: "sv", suggestions: [DIRTY], notices: ["ai_draft"],
      blocks: [{ text: DIRTY, claims: [{ text: DIRTY, status: "stated", source_ids: ["s1"], quote: DIRTY }] }],
      sources: [{ id: "s1", host: DIRTY, url: DIRTY, title: DIRTY, publisher: DIRTY, tier: "A", cls: "official", access: "read", fetched_at: DIRTY, published: DIRTY, stale: false, cited: true }],
    },
    { kind: "intent", seq: 4, mode: "guide", steps: [{ action_id: "leads.view.set", args: { view: DIRTY }, tier: "T1" }] },
  ];
  for (const raw of raws) {
    const frame = parseFrame(JSON.stringify(raw));
    assert.ok(frame, raw.kind);
    for (const s of slots(frame)) assert.doesNotMatch(s, /[\u{200b}\u{202e}]|\u{e0041}/u, raw.kind);
  }
});

test("frames: closed vocabularies, malformed input is dropped, unknown values take the most restrictive reading", () => {
  assert.equal(parseFrame("not json"), null);
  assert.equal(parseFrame(JSON.stringify({ kind: "debug", seq: 1 })), null);
  assert.equal(parseFrame(JSON.stringify({ kind: "status", seq: -1, phase: "working" })), null);
  assert.equal(parseFrame(JSON.stringify({ kind: "status", seq: 1, phase: "thinking" })), null);
  const a = parseFrame(JSON.stringify({
    kind: "answer", seq: 1, lang: "fr", notices: ["ai_draft", "<b>x</b>"], blocks: [{ text: "t", claims: [{ text: "c", status: "verified", source_ids: ["s1", 7] }] }],
    sources: [{ id: "s1", tier: "S", access: "fetch" }, { id: "javascript:1" }],
  }));
  assert.ok(a && a.kind === "answer");
  if (a && a.kind === "answer") {
    assert.equal(a.lang, "en");
    assert.deepEqual(a.notices, ["ai_draft"]);
    assert.equal(a.blocks[0]?.claims[0]?.status, "unknown");
    assert.deepEqual(a.blocks[0]?.claims[0]?.source_ids, ["s1"]);
    assert.equal(a.sources.length, 1);
    assert.equal(a.sources[0]?.tier, "unreviewed");
    assert.equal(a.sources[0]?.access, "link_only");
  }
  const lim = parseFrame(JSON.stringify({ kind: "limit", seq: 2, left_today: 4000, retry_after_s: "soon" }));
  assert.deepEqual(lim, { kind: "limit", seq: 2, left_today: 4000, retry_after_s: null }, "a legal count is kept whole (fix round 1)");
});

test("intent frames: at most 8 steps, every step well formed, unknown keys tolerated", () => {
  const step = { action_id: "leads.filter.reset", args: {}, tier: "T1", confirm: false };
  assert.ok(parseFrame(JSON.stringify({ kind: "intent", seq: 1, mode: "act", steps: [step], extra: 1 })));
  assert.equal(parseFrame(JSON.stringify({ kind: "intent", seq: 1, mode: "act", steps: Array(9).fill(step) })), null);
  assert.equal(parseFrame(JSON.stringify({ kind: "intent", seq: 1, mode: "run", steps: [step] })), null);
  assert.equal(parseFrame(JSON.stringify({ kind: "intent", seq: 1, mode: "act", steps: [{ ...step, action_id: "x;y" }] })), null);
  assert.equal(parseFrame(JSON.stringify({ kind: "intent", seq: 1, mode: "act", steps: [{ ...step, tier: "T9" }] })), null);
  assert.equal(parseFrame(JSON.stringify({ kind: "intent", seq: 1, mode: "act", steps: [{ ...step, args: [] }] })), null);
  assert.equal(parseFrame(JSON.stringify({ kind: "intent", seq: 1, mode: "act", steps: [] })), null, "an intent with nothing to do is dropped");
});

test("the named end event: a closed status, anything else is failed", () => {
  assert.deepEqual(["done", "stopped", "refused", "limit", "failed"].map((s) => parseEnd(JSON.stringify({ status: s }))), ["done", "stopped", "refused", "limit", "failed"]);
  assert.deepEqual(["{}", "x", JSON.stringify({ status: "cancelled" })].map(parseEnd), ["failed", "failed", "failed"]);
});

test("a failed POST is classified for the dock; the server's sentence wins, a code never renders raw", () => {
  const f = (status: number, code: string, message = "", retryAfter?: number) => classifyFailure({ status, code, message, ...(retryAfter === undefined ? {} : { retryAfter }) }, true);
  assert.equal(f(0, "not_configured").kind, "not_connected");
  assert.equal(f(404, "chat_off").text, copy.NOT_CONNECTED);
  assert.equal(f(404, "not_public").kind, "not_connected");
  assert.equal(f(404, "http_404").kind, "not_connected");
  assert.equal(f(404, "not_found").kind, "scout_gone");
  assert.equal(classifyFailure({ status: 404, code: "not_found", message: "" }, false).kind, "failed");
  const limited = f(429, "chat_limit_you", "You have used your share today.", 3600);
  assert.deepEqual([limited.kind, limited.text, limited.retryAfterS], ["limited", "You have used your share today.", 3600]);
  assert.equal(f(0, "network").text, copy.UNREACHABLE);
  assert.equal(f(400, "chat_input_refused", "That message can't be sent.").kind, "refused");
  assert.equal(f(0, "aborted").kind, "aborted");
  for (const code of ["chat_limit_xyz", "http_502", "bad_response", "weird"]) assert.equal(f(502, code).text, copy.UNKNOWN_CODE, code);
});

test("an HTTP error sentence is cleaned and cut like a frame's: no unseen code point, at most 400 characters", () => {
  const hostile = "That is not allowed.\u{202e}\u{200b}" + "x".repeat(1_000);
  const limited = classifyFailure({ status: 429, code: "chat_limit_you", message: hostile, retryAfter: 60 }, false);
  assert.equal(limited.kind, "limited");
  assert.equal(limited.text.length, 400);
  assert.doesNotMatch(limited.text, /[\u{202e}\u{200b}]/u);
  assert.equal(classifyFailure({ status: 400, code: "chat_body", message: "That message can't be sent." }, false).text, "That message can't be sent.");
});

const UNSEEN = /[\u0000-\u0008\u000b-\u001f\u0080-\u009f\u{200b}-\u{200f}\u{2060}\u{feff}\u{202a}-\u{202e}\u{2066}-\u{2069}\u{e0000}-\u{e007f}]/u;

test("the shared corpus in every string slot of an answer frame: parsed, cleaned, never a throw", () => {
  for (const c of loadCorpus()) {
    const t = c.text.slice(0, 200); // about 20 slots of 200 characters, even all escaped, stay under FRAME_MAX_CHARS
    const source = { id: "s1", host: t, url: t, title: t, publisher: t, tier: t, cls: t, access: t, fetched_at: t, published: t, stale: false, cited: true };
    const frame = parseFrame(JSON.stringify({
      kind: "answer", seq: 1, suggestions: [t], notices: [t], lang: t, sources: [source],
      blocks: [{ text: t, claims: [{ text: t, status: "stated", source_ids: [t], quote: t }] }],
    }));
    assert.ok(frame && frame.kind === "answer", c.id);
    for (const s of slots(frame)) assert.doesNotMatch(s, UNSEEN, c.id);
  }
});

// ── fix round 2: the review's survivors and minors ───────────────────────────

test("the 202's turn is exactly 32 hex: a path after it or junk before it is refused (it later builds the events URL)", () => {
  const turn = "0".repeat(31) + "f";
  for (const bad of [`${turn}/../x`, `x${turn}`, `${turn}0`]) assert.equal(parseAccepted({ turn: bad, mode: "front" }), null, bad);
});

test("a bound scout is exactly 32 lowercase hex: junk before or after it is refused", () => {
  for (const bound of [`z${A}`, `${A}z`, `${A}/x`, ` ${A}`, A.toUpperCase()]) {
    assert.deepEqual(assembleBody({ ...base, bound }), { ok: false, reason: "bad_scout" }, bound);
  }
});

test("an action id listed twice is sent once, also inside the first 48", () => {
  const out = assembleBody({ ...base, actions: ["leads.open", "leads.open", "leads.view.set", "leads.open"] });
  assert.ok(out.ok);
  if (out.ok) assert.deepEqual(out.body.actions, ["leads.open", "leads.view.set"]);
});

test("a step's confirm is a boolean or null, and a tool outside the closed shape reads as unknown", () => {
  const intent = (confirm: unknown) => parseFrame(JSON.stringify({ kind: "intent", seq: 1, mode: "guide", steps: [{ action_id: "leads.open", args: {}, tier: "T0", confirm }] }));
  for (const confirm of ["yes", 1, {}, null]) {
    const f = intent(confirm);
    assert.ok(f && f.kind === "intent");
    if (f && f.kind === "intent") assert.equal(f.steps[0]?.confirm, null, JSON.stringify(confirm));
  }
  const yes = intent(true);
  assert.ok(yes && yes.kind === "intent" && yes.steps[0]?.confirm === true);
  const tool = (t: string) => { const f = parseFrame(JSON.stringify({ kind: "step", seq: 1, tool: t, label: "x", ok: true })); return f && f.kind === "step" ? f.tool : null; };
  for (const bad of ["Market Size", "../x", "a".repeat(65), ""]) assert.equal(tool(bad), "unknown", bad);
  assert.equal(tool("market_size"), "market_size");
});

test("a negative count in a limit frame reads as 0, never below", () => {
  assert.deepEqual(parseFrame(JSON.stringify({ kind: "limit", seq: 1, left_today: -5, retry_after_s: -1 })), { kind: "limit", seq: 1, left_today: 0, retry_after_s: 0 });
});

test("the end payload is normalised like a frame: an unseen character does not hide its status or its key", () => {
  assert.equal(parseEnd(JSON.stringify({ status: "do\u{200b}ne" })), "done");
  assert.equal(parseEnd(JSON.stringify({ ["sta\u{200b}tus"]: "limit" })), "limit");
});

test("a cut never splits a pair at either end of the surrogate range (U+10000, U+10FFFF)", () => {
  assert.equal(cutText("ab\u{10000}", 3), "ab");
  assert.equal(cutText("ab\u{10ffff}", 3), "ab");
  assert.equal(cutText("ab\u{10ffff}", 4), "ab\u{10ffff}");
});

const LONE = /[\ud800-\udfff]/u;

test("a lone surrogate in a frame's text never reaches the next request body, so one bad answer cannot refuse every later turn", () => {
  const frame = parseFrame(JSON.stringify({
    kind: "answer", seq: 1,
    blocks: [{ text: "a\ud800b", claims: [{ text: "One\udc00 two.", status: "stated", source_ids: [] }] }, { text: "Lone \udbff end.", claims: [] }],
  }));
  assert.ok(frame && frame.kind === "answer");
  if (frame && frame.kind === "answer") {
    const answer = flattenAnswer(frame);
    assert.equal(answer, "One two. Lone  end.");
    const out = assembleBody({ ...base, history: buildHistory([m("ask\ud800", null), m(answer, null, "assistant")], null) });
    assert.ok(out.ok);
    if (out.ok) {
      assert.deepEqual(out.body.history.map((h) => h.text), ["ask", "One two. Lone  end."]);
      for (const h of out.body.history) assert.doesNotMatch(h.text, LONE);
    }
  }
});

test("a lone surrogate between a letter and its mark: the parsed slot is NFC and re-parses to itself (X3 seed 20261007, iteration 846)", () => {
  // built from parts: Node's type stripper refuses a lone "\ud800" escape directly followed by a "\u{...}" one
  const host0 = "a" + String.fromCharCode(0xd800) + "\u{308}";
  const raw = JSON.stringify({ kind: "answer", seq: 1, blocks: [], sources: [{ id: "s1", host: host0 }] });
  const once = parseFrame(raw);
  assert.ok(once && once.kind === "answer");
  const host = once.kind === "answer" ? once.sources[0]?.host ?? "" : "";
  assert.equal(host, "\u{e4}");
  assert.equal(host, host.normalize("NFC"));
  assert.deepEqual(parseFrame(JSON.stringify(once)), once);
});

test("a history item of only unseen characters is not sent: the same emptiness rule as the message", () => {
  assert.deepEqual(buildHistory([m("\u{200b}", null), m("\u{202e} ", null, "assistant"), m("kept", null)], null).map((h) => h.text), ["kept"]);
});

test("a Retry-After that is not a finite, non-negative number is never shown", () => {
  const wait = (retryAfter: number) => classifyFailure({ status: 429, code: "chat_limit_you", message: "", retryAfter }, false).retryAfterS;
  for (const bad of [Number.NaN, -1, Number.POSITIVE_INFINITY]) assert.equal(wait(bad), null, String(bad));
  assert.deepEqual([wait(0), wait(86_400)], [0, 86_400]);
});
