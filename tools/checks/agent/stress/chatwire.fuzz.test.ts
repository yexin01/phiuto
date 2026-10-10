// ST-01, ST-03 and ST-07 for chatWire.ts: seeded structural fuzz of every parser (totality, closed vocabularies, caps,
// idempotence, no unseen code point, no prototype reached), the prefix property that stands in for "split at every
// byte", the request body's byte budget and the history rule at 10,000 messages. The failure classifier's fuzz moved to
// chatwire.classify.test.ts (X3-FIX). FE0a's chatwire.test.ts and chatwire-bounds.test.ts hold the examples and the
// 10x-cap cases; the wide-answer test here reaches every list cap from just under it to just past it.
// Mutation record:
//   seen red 2026-10-09 (scratch copy): a claim status the client does not know passes through (closed vocabulary)
//   seen red 2026-10-09 (scratch copy): a source title no longer cut at its 600 cap (caps)
//   seen red 2026-10-09 (scratch copy): the answer's lang flipped on every parse (idempotence)
//   seen red 2026-10-09 (scratch copy): normalizeText keeps a "__proto__" key (a frame reaches a prototype)
//   seen red 2026-10-09 (scratch copy): parseFrame "repairs" a payload that lacks its closing brace (a cut frame is delivered)
//   seen red 2026-10-09 (scratch copy): parseAccepted without its mode check (a 202 with no mode is accepted)
//   seen red 2026-10-09 (scratch copy): assembleBody drops at most one history item (`if` for `while`): the body passes 16 KiB
//   seen red 2026-10-09 (scratch copy): buildHistory de-duplicates with indexOf (quadratic findIndex in the live filter; plain indexOf is masked by the linear normalizeString cost)
//   seen red 2026-10-09 (scratch copy): normalizeText builds arrays by spreading in a reduce (parseFrame quadratic)
//   seen red 2026-10-09 (scratch copy): bytesOf without its catch (a BigInt digest throws out of assembleBody, X3-01)
//   seen red 2026-10-09 (scratch copy): the empty check on the raw message (two U+200B are sent, X3-02)
//   seen red 2026-10-09 (scratch copy): the sources list cap raised to 10,000 ("answer lists", the wide-answer test; X3-FIX)
//   seen red 2026-10-09 (scratch copy): a block's text no longer cut at 16 KiB ("block cap"; X3-FIX)
//   seen red 2026-10-09 (scratch copy): a claim's source_ids cap raised to 10,000 ("claim source_ids cap"; X3-FIX)
//   seen red 2026-10-09 (scratch copy): the notices cap raised to 10,000 ("answer lists"; X3-FIX)
import test from "node:test";
import assert from "node:assert/strict";
import {
  CLAIM_SOURCE_IDS_MAX, SOURCE_ID_MAX, SOURCE_STR_MAX, assembleBody, buildHistory, cutText, parseAccepted, parseEnd, parseFrame,
} from "../../../../frontend/src/app/scout/agent/chatWire.ts";
import type { HistoryItem, HistoryMessage, TurnInput } from "../../../../frontend/src/app/scout/agent/chatWire.ts";
import { normalizeString } from "../../../../frontend/src/app/scout/agent/answer/normalize.ts";
import {
  ACTIONS_MAX, ANSWER_MAX_CHARS, BODY_MAX_BYTES, DETAIL_MAX, DIGEST_MAX_BYTES, FRAME_MAX_CHARS, HISTORY_ITEM_MAX, HISTORY_MAX_ITEMS,
  MESSAGE_MAX, QUOTE_MAX, SEQ_MAX, SOURCES_MAX, STEP_LABEL_MAX, SUGGESTIONS_MAX, SUGGESTION_MAX,
} from "../../../../frontend/src/app/scout/agent/flags.ts";
import type { AnswerFrame, Frame, WireClaim, WireSource } from "../../../../frontend/src/app/scout/agent/types.ts";
import { cpuRatio, failure, intIn, json, pick, rng, runKnobs, soup } from "./prng.ts";
import type { Json } from "./prng.ts";

const { seed, scale } = runKnobs();
/** Frames per property at scale 1 [S]. */
const FRAMES = 3_000 * scale;
/** Bodies per property at scale 1 [S]. */
const BODIES = 600 * scale;
/** A CPU-time ratio for 4x the input: linear reads about 4, quadratic about 16 [S]. */
const RATIO_MAX = 10;

/**
 * The shared strip set, written out from the spec list (knowledge part, K0a SQ4), so this test does not read the
 * module it judges: C0 except tab and newline, C1, U+200B to U+200F, U+202A to U+202E, U+2060, U+2066 to U+2069, U+FEFF,
 * U+E0000 to U+E007F.
 */
const UNSEEN_RANGES: readonly (readonly [number, number])[] = [
  [0x00, 0x08], [0x0b, 0x1f], [0x80, 0x9f], [0x200b, 0x200f], [0x202a, 0x202e], [0x2060, 0x2060], [0x2066, 0x2069], [0xfeff, 0xfeff], [0xe0000, 0xe007f],
];
const unseenIn = (s: string): number | null => {
  for (const ch of s) {
    const cp = ch.codePointAt(0) ?? 0;
    if (UNSEEN_RANGES.some(([lo, hi]) => cp >= lo && cp <= hi)) return cp;
  }
  return null;
};
const endsInsidePair = (s: string): boolean => {
  const last = s.charCodeAt(s.length - 1);
  return s.length > 0 && last >= 0xd800 && last <= 0xdbff;
};

/** Every string in a value, keys included. */
function strings(v: unknown, out: string[] = []): string[] {
  if (typeof v === "string") out.push(v);
  else if (Array.isArray(v)) for (const x of v) strings(x, out);
  else if (v !== null && typeof v === "object") for (const [k, x] of Object.entries(v)) { out.push(k); strings(x, out); }
  return out;
}

/** A frame-shaped value: a real frame of a random kind whose fields are replaced, at random, by hostile JSON. */
function frameLike(r: () => number): Json {
  const base: Record<string, Json> = pick<Record<string, Json>>(r, [
    { kind: "status", phase: "working" },
    { kind: "step", tool: "platform_help_lookup", label: "Looking", ok: true },
    { kind: "answer", blocks: [{ text: "t", claims: [{ text: "c", status: "stated", source_ids: ["s1"], quote: "q" }] }], suggestions: ["s"],
      sources: [{ id: "s1", host: "a.example.invalid", url: "", title: "T", publisher: "P", tier: "A", cls: "c", access: "read", fetched_at: "", published: "", stale: false, cited: true }],
      notices: ["ai_draft"], lang: "sv", partial: true },
    { kind: "intent", mode: "guide", steps: [{ action_id: "leads.view.set", args: { view: "table" }, tier: "T1", confirm: false }] },
    { kind: "refusal", code: "chat_off_topic", detail: "No." },
    { kind: "limit", left_today: 3, retry_after_s: 60 },
  ]);
  const seq = r() < 0.8 ? pick<Json>(r, [0, 1, 2, 7, SEQ_MAX]) : pick<Json>(r, [SEQ_MAX + 1, -1, 2.5, "3", Number.MAX_SAFE_INTEGER]);
  const out: Record<string, Json> = { seq, ...base };
  for (const key of Object.keys(out)) if (key !== "seq" && r() < (key === "kind" ? 0.03 : 0.12)) out[key] = json(r, 4, 6);
  if (r() < 0.3) Object.defineProperty(out, pick(r, ["__proto__", "constructor", "toString", "x"]), { value: json(r, 2, 3), enumerable: true, writable: true, configurable: true });
  const deepen = (v: Json): Json => (Array.isArray(v) ? v.map(deepen) : v !== null && typeof v === "object" ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, deepen(x)])) : typeof v === "string" ? (r() < 0.05 ? "y".repeat(intIn(r, 100, 9_000)) : r() < 0.15 ? v + soup(r, 40) : v) : v);
  return deepen(out);
}

/** The list caps of an answer frame (the backend's wire.py; the live client equals it, FE0a). */
const BLOCKS_MAX = 16;
const CLAIMS_MAX = 48;
const NOTICES_MAX = 8;
const NOTICES = ["instructions_ignored", "source_unavailable", "module_stale", "ai_draft"];

/** One claim's rules: a closed status, its text, quote and source-id caps (live cap 12 ids of at most 64 units). */
function brokenClaim(c: WireClaim): string {
  if (!["stated", "inferred", "unknown"].includes(c.status)) return `claim status ${c.status}`;
  if (c.text.length > ANSWER_MAX_CHARS || (c.quote?.length ?? 0) > QUOTE_MAX) return "claim cap";
  if (c.source_ids.length > CLAIM_SOURCE_IDS_MAX || c.source_ids.some((id) => id.length > SOURCE_ID_MAX)) return "claim source_ids cap";
  return "";
}

/** One source row's rules: closed tier and access, and the 600 cap of host, title and publisher (live, FE0a). */
function brokenSource(s: WireSource): string {
  if (!["A", "B", "C", "unreviewed", "own"].includes(s.tier) || !["read", "reviewed", "link_only", "snippet", "own"].includes(s.access)) return "source vocabulary";
  if (s.title.length > SOURCE_STR_MAX || s.url.length > 2_048 || s.host.length > SOURCE_STR_MAX || s.publisher.length > SOURCE_STR_MAX) return "source cap";
  return "";
}

/** An answer frame's rules: every list at or under its cap, every block, claim and source by its own rules. */
function brokenAnswer(f: AnswerFrame): string {
  if (f.blocks.length > BLOCKS_MAX || f.sources.length > SOURCES_MAX || f.suggestions.length > SUGGESTIONS_MAX || f.notices.length > NOTICES_MAX) return "answer lists";
  if (!["en", "sv"].includes(f.lang)) return `lang ${f.lang}`;
  if (f.suggestions.some((s) => s.length > SUGGESTION_MAX)) return "suggestion cap";
  for (const b of f.blocks) {
    if (b.text.length > ANSWER_MAX_CHARS || b.claims.length > CLAIMS_MAX) return "block cap";
    const claim = b.claims.map(brokenClaim).find((why) => why !== "");
    if (claim !== undefined) return claim;
  }
  const source = f.sources.map(brokenSource).find((why) => why !== "");
  if (source !== undefined) return source;
  return f.notices.every((n) => NOTICES.includes(n)) ? "" : "notice";
}

/** The rules of the small frame kinds (live, FE0a: left_today and retry_after_s are any non-negative safe integer). */
function brokenSmall(f: Exclude<Frame, AnswerFrame>): string {
  const count = (n: number | null): boolean => n === null || (Number.isSafeInteger(n) && n >= 0);
  switch (f.kind) {
    case "status":
      return ["checking", "working", "writing"].includes(f.phase) ? "" : `phase ${f.phase}`;
    case "step":
      return /^[a-z0-9_]{1,64}$/.test(f.tool) && f.label.length <= STEP_LABEL_MAX ? "" : "step";
    case "refusal":
      return /^[a-z_]{1,48}$/.test(f.code) && f.detail.length <= DETAIL_MAX ? "" : "refusal";
    case "limit":
      return count(f.left_today) && count(f.retry_after_s) ? "" : "limit";
    case "intent":
      return ["guide", "act"].includes(f.mode) && f.steps.length >= 1 && f.steps.length <= 8
        && f.steps.every((s) => ["T0", "T1", "T2", "T3"].includes(s.tier) && Object.getPrototypeOf(s.args) === Object.prototype) ? "" : "intent";
  }
}

/** The closed-vocabulary and cap rules of one parsed frame. Returns the first broken rule, or "". */
function broken(f: Frame): string {
  if (!Number.isSafeInteger(f.seq) || f.seq < 0 || f.seq > SEQ_MAX) return `seq ${f.seq}`;
  return f.kind === "answer" ? brokenAnswer(f) : brokenSmall(f);
}

/** Seeded raw payloads: frame-shaped JSON most of the time, raw soup and random JSON the rest. */
function* payloads(r: () => number, n: number): Generator<[number, string]> {
  for (let i = 0; i < n; i++) {
    const roll = r();
    yield [i, roll < 0.8 ? JSON.stringify(frameLike(r)) : roll < 0.9 ? JSON.stringify(json(r, 5, 5)) : soup(r, 200)];
  }
}

test("parseFrame and parseEnd are total: closed vocabularies, caps, no unseen code point, no surrogate split by a cut", () => {
  const r = rng(seed);
  let parsed = 0;
  for (const [i, raw] of payloads(r, FRAMES)) {
    const where = failure(seed, i, raw);
    const f = parseFrame(raw);
    assert.ok(["done", "stopped", "refused", "limit", "failed"].includes(parseEnd(raw)), where);
    if (f === null) continue;
    parsed += 1;
    assert.equal(broken(f), "", where);
    for (const s of strings(f)) {
      assert.equal(unseenIn(s), null, `unseen U+${unseenIn(s)?.toString(16)} in ${JSON.stringify(s.slice(0, 40))}: ${where}`);
    }
  }
  assert.ok(parsed > FRAMES / 3, `only ${parsed} of ${FRAMES} payloads were frames: the generator is too hostile to test the parser`);
});

/**
 * An answer frame whose every list is drawn from just under to past its cap, and whose first block's text may pass the
 * 16 KiB cut with a surrogate pair across it. The structural fuzz above draws arrays at most 6 wide, which never reaches
 * a cap (X3 lane review M1); this one does. Every element is well formed, so a missing element can only be a cut.
 */
function wideAnswer(r: () => number): Json {
  const upTo = (cap: number): number => intIn(r, cap - 2, cap + 4);
  const ids = (n: number): Json[] => Array.from({ length: n }, (_, k) => `s${k + 1}`);
  const claim = (): Json => ({ text: "c", status: pick(r, ["stated", "inferred", "unknown"]), source_ids: ids(upTo(CLAIM_SOURCE_IDS_MAX)), quote: "q" });
  const longText = (): string => "y".repeat(intIn(r, ANSWER_MAX_CHARS - 3, ANSWER_MAX_CHARS)) + String.fromCodePoint(0x1f600) + "y".repeat(intIn(r, 0, 2_000));
  const blocks = Array.from({ length: upTo(BLOCKS_MAX) }, (_, k): Json => ({
    text: k === 0 && r() < 0.5 ? longText() : "t",
    claims: Array.from({ length: k === 0 ? upTo(CLAIMS_MAX) : intIn(r, 0, 2) }, claim),
  }));
  const sources = Array.from({ length: upTo(SOURCES_MAX) }, (_, k): Json => ({
    id: `s${k + 1}`, host: "a.example.invalid", url: "", title: "T", publisher: "P", tier: "A", cls: "c", access: "read",
    fetched_at: "", published: "", stale: false, cited: true,
  }));
  return {
    kind: "answer", seq: 1, blocks, sources, lang: "en",
    suggestions: Array.from({ length: upTo(SUGGESTIONS_MAX) }, () => "s"),
    notices: Array.from({ length: upTo(NOTICES_MAX) }, () => pick(r, NOTICES)),
  };
}

test("answer frames at and past every list cap and the 16 KiB text cut: cut to the cap, never past it, and every cap is reached", () => {
  const r = rng(seed ^ 8);
  const n = 300 * scale;
  const reached = { blocks: 0, claims: 0, source_ids: 0, sources: 0, suggestions: 0, notices: 0, text: 0 };
  for (let i = 0; i < n; i++) {
    const raw = JSON.stringify(wideAnswer(r));
    const where = failure(seed, i, raw);
    const f = parseFrame(raw);
    if (f === null || f.kind !== "answer") assert.fail(`a well-formed wide answer was not parsed as one: ${where}`);
    assert.equal(broken(f), "", where);
    const first = f.blocks[0];
    if (first === undefined) assert.fail(`the first block was dropped: ${where}`);
    assert.ok(!endsInsidePair(first.text), `the 16 KiB cut split a surrogate pair: ${where}`);
    reached.blocks += Number(f.blocks.length === BLOCKS_MAX);
    reached.claims += Number(first.claims.length === CLAIMS_MAX);
    reached.source_ids += Number(first.claims.some((c) => c.source_ids.length === CLAIM_SOURCE_IDS_MAX));
    reached.sources += Number(f.sources.length === SOURCES_MAX);
    reached.suggestions += Number(f.suggestions.length === SUGGESTIONS_MAX);
    reached.notices += Number(f.notices.length === NOTICES_MAX);
    reached.text += Number(first.text.length >= ANSWER_MAX_CHARS - 1);
  }
  // generator strength: each cap must be met often, or a parser without that cap would pass
  for (const [cap, count] of Object.entries(reached)) assert.ok(count > n / 4, `the ${cap} cap was reached in only ${count} of ${n} frames`);
});

test("a parsed frame re-parses to itself (idempotence), and pretty-printed JSON, as multi-line data joins it, parses the same", () => {
  const r = rng(seed ^ 1);
  for (const [i, raw] of payloads(r, FRAMES)) {
    const f = parseFrame(raw);
    if (f === null) continue;
    const where = failure(seed, i, raw);
    assert.deepEqual(parseFrame(JSON.stringify(f)), f, where);
    const pretty = JSON.stringify(f, null, 1);
    if (pretty.length <= FRAME_MAX_CHARS) assert.deepEqual(parseFrame(pretty), f, where);
  }
});

test("hostile keys never reach a prototype: nothing lands on Object.prototype and every args object is a plain object", () => {
  const before = Object.getOwnPropertyNames(Object.prototype).sort();
  const r = rng(seed ^ 2);
  for (let i = 0; i < FRAMES; i++) {
    const steps = [{ action_id: "a.b", tier: "T1", args: json(r, 3, 4) }];
    const raw = `{"kind":"intent","seq":1,"mode":"act","__proto__":{"polluted":1},"steps":${JSON.stringify(steps)}}`
      .replace('"args":{', '"args":{"__proto__":{"polluted":2},"constructor":{"prototype":{"polluted":3}},');
    const f = parseFrame(raw);
    if (f === null || f.kind !== "intent") continue;
    for (const s of f.steps) {
      assert.equal(Object.getPrototypeOf(s.args), Object.prototype, failure(seed, i, raw));
      assert.equal(Object.hasOwn(s.args, "__proto__"), false, failure(seed, i, raw));
    }
  }
  assert.deepEqual(Object.getOwnPropertyNames(Object.prototype).sort(), before);
  assert.equal(({} as Record<string, unknown>).polluted, undefined);
});

test("a frame cut at any offset is never delivered; the end event cut at any offset is failed (the chunk-boundary property)", () => {
  const r = rng(seed ^ 3);
  let checked = 0;
  for (const [, raw] of payloads(r, 300 * scale)) {
    const f = parseFrame(raw);
    if (f === null) continue;
    const whole = JSON.stringify(f);
    for (let cut = 0; cut < whole.length; cut++) {
      assert.equal(parseFrame(whole.slice(0, cut)), null, failure(seed, cut, whole));
    }
    checked += 1;
  }
  const end = JSON.stringify({ status: "done" });
  for (let cut = 0; cut < end.length; cut++) assert.equal(parseEnd(end.slice(0, cut)), "failed", `end cut at ${cut}`);
  assert.ok(checked > 50, `only ${checked} frames were cut`);
});

test("parseAccepted is total and fails a 202 only for its turn or its mode", () => {
  const r = rng(seed ^ 4);
  for (let i = 0; i < FRAMES; i++) {
    const body: Record<string, Json> = { turn: pick<Json>(r, ["a".repeat(32), "A".repeat(32), "a".repeat(31), 7, null]), mode: pick<Json>(r, ["front", "scout", "deep", "x", null]) };
    for (const key of ["left_today", "chat_open", "extra", "__proto__"]) if (r() < 0.6) Object.defineProperty(body, key, { value: json(r, 2, 3), enumerable: true });
    const where = failure(seed, i, body);
    const a = parseAccepted(JSON.parse(JSON.stringify(body)));
    const good = body.turn === "a".repeat(32) && ["front", "scout", "deep"].includes(String(body.mode));
    assert.equal(a !== null, good, where);
    if (a === null) continue;
    assert.ok(a.left_today === null || (Number.isInteger(a.left_today) && a.left_today >= 0 && a.left_today <= 99), where);
    assert.ok(a.chat_open === null || typeof a.chat_open === "boolean", where);
  }
  for (const junk of [null, undefined, 1, "x", [], [{ turn: "a".repeat(32), mode: "front" }]]) assert.equal(parseAccepted(junk), null);
});

const SCOUT = "d".repeat(32);
const bytes = (v: unknown): number => new TextEncoder().encode(JSON.stringify(v)).length;

function turnInput(r: () => number): TurnInput {
  const filler = pick(r, ["x", String.fromCharCode(1), String.fromCodePoint(0x1f600), " "]);
  return {
    message: pick(r, ["", "  ", "hi", " a ", soup(r, 40), filler.repeat(intIn(r, MESSAGE_MAX - 2, MESSAGE_MAX + 2)), " ".repeat(5) + "x".repeat(MESSAGE_MAX) + " ".repeat(5)]),
    history: Array.from({ length: intIn(r, 0, 12) }, (): HistoryItem => ({ role: pick(r, ["user", "assistant"] as const), text: pick(r, [soup(r, 50), filler.repeat(HISTORY_ITEM_MAX)]) })),
    bound: pick(r, [null, SCOUT, "D".repeat(32), "x"]),
    screen: { route: "run", run: { phase: "x" }, board: { shown: 3 }, sources: {}, ui: { pad: soup(r, intIn(r, 0, 3_000)) } },
    actions: Array.from({ length: intIn(r, 0, 80) }, () => pick(r, ["leads.view.set", "a".repeat(48), "a".repeat(49), "Bad", soup(r, 10)])),
    lang: pick(r, ["", "en", "sv"] as const),
    turnId: "t".repeat(22),
  };
}

test("assembleBody: inside 16 KiB unless no history is left, never a refused part, history oldest-first, refusals for the right reason", () => {
  const r = rng(seed ^ 5);
  for (let i = 0; i < BODIES; i++) {
    const input = turnInput(r);
    const where = failure(seed, i, input);
    const out = assembleBody(input);
    // the shared strip first, as the server reads it (X3-02): a message of only unseen characters is empty
    const message = normalizeString(input.message).trim();
    if (!out.ok) {
      const reason = message === "" ? "empty" : message.length > MESSAGE_MAX ? "too_long" : "bad_scout";
      assert.equal(out.reason, reason, where);
      continue;
    }
    const b = out.body;
    assert.equal(b.message, message, where);
    assert.ok(b.message.length <= MESSAGE_MAX, where);
    assert.ok(bytes(b) <= BODY_MAX_BYTES || b.history.length === 0, `${bytes(b)} bytes with ${b.history.length} history items: ${where}`);
    assert.deepEqual(b.history, input.history.slice(input.history.length - b.history.length), `not the newest suffix: ${where}`);
    assert.ok(bytes(b.screen) <= DIGEST_MAX_BYTES, where);
    assert.equal(input.bound === null, b.scout === undefined, where);
    if (input.bound === null) for (const slice of ["run", "board", "sources"]) assert.equal(b.screen?.[slice], undefined, where);
    assert.ok((b.actions ?? []).length <= ACTIONS_MAX && new Set(b.actions).size === (b.actions ?? []).length, where);
    assert.ok((b.actions ?? []).every((a) => /^[a-z0-9_.]{1,48}$/.test(a)), where);
  }
});

test("assembleBody: a digest holding a BigInt or a cycle is dropped, never thrown (X3-01)", () => {
  const cycle: Record<string, unknown> = {};
  cycle.self = cycle;
  for (const screen of [{ ui: { n: 1n } }, cycle]) {
    const input: TurnInput = { message: "hi", history: [], bound: null, screen, actions: [], lang: "en", turnId: "t".repeat(22) };
    const out = assembleBody(input);
    assert.ok(out.ok && Object.keys(out.body.screen ?? {}).length === 0);
  }
});

test("assembleBody: a message of only unseen characters is empty, as the server will read it (X3-02)", () => {
  for (const message of [String.fromCodePoint(0x200b, 0x200b), String.fromCharCode(1).repeat(10), String.fromCodePoint(0x202e) + " "]) {
    const out = assembleBody({ message, history: [], bound: null, screen: {}, actions: [], lang: "en", turnId: "t".repeat(22) });
    assert.deepEqual(out, { ok: false, reason: "empty" });
  }
});

test("buildHistory: at most 8 items, exactly the filtered newest, each cut without a split pair, linear at 10,000 messages", () => {
  const r = rng(seed ^ 6);
  const tags = [null, SCOUT, "e".repeat(32)];
  const transcript = (n: number): HistoryMessage[] =>
    Array.from({ length: n }, () => ({ role: pick(r, ["user", "assistant"] as const), text: pick(r, ["", "  ", soup(r, 30), "y".repeat(HISTORY_ITEM_MAX - 1) + String.fromCodePoint(0x1f600)]), scoutTag: pick(r, tags) }));
  for (let i = 0; i < 200 * scale; i++) {
    const messages = transcript(intIn(r, 0, 40));
    const bound = pick(r, tags);
    const out = buildHistory(messages, bound);
    const expected = messages.filter((m) => (m.scoutTag === null || m.scoutTag === bound) && normalizeString(m.text).trim() !== "").slice(-HISTORY_MAX_ITEMS);
    assert.equal(out.length, expected.length, failure(seed, i, messages));
    out.forEach((item, k) => {
      assert.equal(item.text, cutText(expected[k]?.text ?? "", HISTORY_ITEM_MAX));
      assert.ok(item.text.length <= HISTORY_ITEM_MAX && !(endsInsidePair(item.text) && !endsInsidePair(expected[k]?.text ?? "")));
    });
  }
  const ratio = cpuRatio((n) => {
    const messages = transcript(n);
    return () => assert.ok(buildHistory(messages, SCOUT).length <= HISTORY_MAX_ITEMS);
  }, 10_000 * scale, 4, RATIO_MAX);
  assert.ok(ratio < RATIO_MAX, `buildHistory: 4x the transcript cost ${ratio.toFixed(1)}x the CPU time`);
});

// classifyFailure's fuzz is in chatwire.classify.test.ts (X3-FIX: this file stays under 400 lines)

test("parseFrame is linear up to its cap: 4x the frame costs well under 16x the CPU time", () => {
  const ratio = cpuRatio((n) => {
    // n characters of JSON: n / 4 one-letter suggestions ("s", is four characters); 4n stays under FRAME_MAX_CHARS
    const raw = JSON.stringify({ kind: "answer", seq: 1, blocks: [{ text: "b", claims: [] }], suggestions: Array.from({ length: n / 4 }, () => "s"), sources: [] });
    return () => assert.ok(parseFrame(raw));
  }, 13_000, 4, RATIO_MAX);
  assert.ok(ratio < RATIO_MAX, `parseFrame: 4x the frame cost ${ratio.toFixed(1)}x the CPU time`);
});
