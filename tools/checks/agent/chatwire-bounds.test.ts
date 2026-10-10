// Every size the client reads from a frame has a cap that is checked before the work: the whole frame first, then
// each text slot and the source list. These are the 10x-the-cap cases.
// Mutation record:
//   seen red 2026-10-09 (scratch copy): the FRAME_MAX_CHARS line removed from parseFrame (JSON.parse runs on a 640 KiB frame)
//   seen red 2026-10-09 (scratch copy): claim text no longer cut (text: v.text); the quote no longer cut; the source list cut at 64 not 20
//   seen red 2026-10-09 (scratch copy): the SEQ_MAX test removed from parseFrame (a frame with seq 2^53-1 is accepted)
// Fix round 1 (the client never shortens a legal frame):
//   seen red 2026-10-09 (scratch copy): QUOTE_MAX back to 300; CLAIM_SOURCE_IDS_MAX back to 8 (legal-claim and parity tests)
//   seen red 2026-10-09 (scratch copy): retry_after_s clamped to 3600; left_today clamped to 99 (legal-limit test)
//   seen red 2026-10-09 (scratch copy): wire.py copy's quote cap 400 -> 500; wire.py copy's _int gains "value > 86_400" (parity test)
// Fix round 2: seen red 2026-10-09 (scratch copy): the client title cut back to 300 (590-char test); wire.py copy SOURCE_STR_MAX 600 -> 700 (parity)
import test, { mock } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { CLAIM_SOURCE_IDS_MAX, SOURCE_ID_MAX, SOURCE_STR_MAX, parseEnd, parseFrame } from "../../../frontend/src/app/scout/agent/chatWire.ts";
import { ANSWER_MAX_CHARS, FRAME_MAX_CHARS, QUOTE_MAX, SEQ_MAX, SOURCES_MAX } from "../../../frontend/src/app/scout/agent/flags.ts";

test("a frame over the size cap is dropped before JSON.parse runs, at 1x and 10x the cap", () => {
  const parse = mock.method(JSON, "parse");
  try {
    for (const size of [FRAME_MAX_CHARS + 1, FRAME_MAX_CHARS * 10]) {
      const raw = JSON.stringify({ kind: "status", seq: 1, phase: "working", pad: "x".repeat(size) });
      assert.equal(parseFrame(raw), null, `${size} chars`);
      assert.equal(parseEnd(raw), "failed", `${size} chars (end)`);
    }
    const blocks = Array.from({ length: 500_000 }, () => '{"text":"x","claims":[]}').join(",");
    assert.equal(parseFrame(`{"kind":"answer","seq":1,"blocks":[${blocks}]}`), null, "500,000 blocks");
    assert.equal(parse.mock.callCount(), 0, "JSON.parse must not run on an oversized frame");
  } finally {
    parse.mock.restore();
  }
  assert.ok(parseFrame(JSON.stringify({ kind: "status", seq: 1, phase: "working" })), "a normal frame still parses");
});

test("text slots and the source list are cut at their limits; a cut never ends inside a surrogate pair", () => {
  const frame = parseFrame(JSON.stringify({
    kind: "answer", seq: 1,
    blocks: [{ text: "b".repeat(ANSWER_MAX_CHARS + 100), claims: [{ text: "c".repeat(ANSWER_MAX_CHARS + 100), status: "stated", source_ids: [], quote: "q".repeat(QUOTE_MAX - 1) + "\u{1f600}" }] }],
    sources: Array.from({ length: SOURCES_MAX * 3 }, (_, i) => ({ id: `s${i}` })),
  }));
  assert.ok(frame && frame.kind === "answer");
  if (frame && frame.kind === "answer") {
    assert.equal(frame.blocks[0]?.text.length, ANSWER_MAX_CHARS);
    assert.equal(frame.blocks[0]?.claims[0]?.text.length, ANSWER_MAX_CHARS);
    assert.equal(frame.blocks[0]?.claims[0]?.quote?.length, QUOTE_MAX - 1, "the pair at the cut is dropped whole");
    assert.equal(frame.sources.length, SOURCES_MAX);
  }
});

test("a seq above the cap is a broken frame, so one frame cannot outrank every later one", () => {
  assert.ok(parseFrame(JSON.stringify({ kind: "status", seq: SEQ_MAX, phase: "working" })));
  assert.equal(parseFrame(JSON.stringify({ kind: "status", seq: SEQ_MAX + 1, phase: "working" })), null);
  assert.equal(parseFrame(JSON.stringify({ kind: "status", seq: Number.MAX_SAFE_INTEGER, phase: "working" })), null);
});

// ── fix round 1: the client never shortens a frame the projector accepts (controller ruling) ──

test("a legal claim arrives whole: a verified 395-character quote, a 400-character quote, 12 source ids of 64 characters", () => {
  const ids = Array.from({ length: 12 }, (_, i) => `own:${String(i).padStart(60, "e")}`);
  const quotes = ["q".repeat(395), "q".repeat(400)];
  for (const quote of quotes) {
    const frame = parseFrame(JSON.stringify({ kind: "answer", seq: 1, blocks: [{ text: "t", claims: [{ text: "c", status: "stated", source_ids: ids, quote }] }] }));
    assert.ok(frame && frame.kind === "answer");
    if (frame && frame.kind === "answer") {
      assert.equal(frame.blocks[0]?.claims[0]?.quote, quote, `${quote.length} chars`);
      assert.deepEqual(frame.blocks[0]?.claims[0]?.source_ids, ids);
    }
  }
  const over = parseFrame(JSON.stringify({ kind: "answer", seq: 1, blocks: [{ text: "t", claims: [{ text: "c", status: "stated", source_ids: [...ids, "s99"], quote: "q".repeat(401) }] }] }));
  assert.ok(over && over.kind === "answer");
  if (over && over.kind === "answer") {
    assert.equal(over.blocks[0]?.claims[0]?.quote?.length, 400, "over the projector's cap is still cut");
    assert.equal(over.blocks[0]?.claims[0]?.source_ids.length, 12);
  }
});

test("a legal limit frame arrives whole: a wait to UTC midnight and any count", () => {
  for (const [left, wait] of [[0, 86_400], [150, 60], [1_000_000, 3_601]] as const) {
    assert.deepEqual(parseFrame(JSON.stringify({ kind: "limit", seq: 3, left_today: left, retry_after_s: wait })),
      { kind: "limit", seq: 3, left_today: left, retry_after_s: wait });
  }
});

test("a source row's 590-character host, title and publisher arrive whole; past the projector's cap they are cut (fix round 2)", () => {
  const row = (n: number) => {
    const f = parseFrame(JSON.stringify({ kind: "answer", seq: 1, blocks: [], sources: [{ id: "s1", host: "h".repeat(n), title: "t".repeat(n), publisher: "p".repeat(n) }] }));
    const s = f && f.kind === "answer" ? f.sources[0] : undefined;
    return [s?.host.length, s?.title.length, s?.publisher.length];
  };
  assert.deepEqual(row(590), [590, 590, 590]);
  assert.deepEqual(row(SOURCE_STR_MAX + 1), [SOURCE_STR_MAX, SOURCE_STR_MAX, SOURCE_STR_MAX]);
});

const WIRE = readFileSync(new URL("../../../backend/phiuto/agent/wire.py", import.meta.url), "utf8");
const pyInt = (re: RegExp): number => {
  const m = re.exec(WIRE);
  assert.ok(m, `${re} not found in wire.py`);
  return Number((m[1] ?? "").replace(/_/g, ""));
};

test("parity: the claim and limit bounds are wire.py's own (read as text)", () => {
  assert.equal(CLAIM_SOURCE_IDS_MAX, pyInt(/_items\(raw\["source_ids"\], ([0-9_]+)\)/));
  assert.equal(QUOTE_MAX, pyInt(/_str\(raw\["quote"\], ([0-9_]+)\)/));
  assert.equal(SOURCE_ID_MAX, pyInt(/^SOURCE_ID_MAX = ([0-9_]+)/m));
  assert.equal(SOURCE_STR_MAX, pyInt(/^SOURCE_STR_MAX = ([0-9_]+)/m));
  for (const key of ["host", "title", "publisher"]) assert.match(WIRE, new RegExp(`"${key}": _str\\(raw\\["${key}"\\], SOURCE_STR_MAX\\)`), key);
  // `left_today` and `retry_after_s` are read by `_int`, which has a floor and no ceiling: the client keeps every safe integer.
  assert.match(WIRE, /"left_today": _int\(e\["left_today"\]\)/);
  assert.match(WIRE, /"retry_after_s": _int\(e\["retry_after_s"\]\)/);
  const body = /\ndef _int\(value: Any\) -> int:\n([\s\S]*?)\n\n/.exec(WIRE)?.[1] ?? "";
  assert.match(body, /value < 0/);
  assert.doesNotMatch(body, /value >|min\(|max\(|_MAX/, "wire._int gained a ceiling: give the client the same one");
});
