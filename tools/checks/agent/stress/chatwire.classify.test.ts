// ST-01 for chatWire.ts's classifyFailure on hostile input (moved out of chatwire.fuzz.test.ts by X3-FIX, which keeps that
// file under 400 lines): the kind follows the frontend spec's table (X3 lane review M2: the old "never the raw code" line
// was implied by the line above it and checked nothing; the kind mapping was not checked at all), the sentence is ours or
// the server's cleaned and cut, and no unseen code point reaches the dock.
// Mutation record:
//   seen red 2026-10-09 (scratch copy): classifyFailure no longer cuts the server's sentence (a 1 MB detail reaches the dock)
//   seen red 2026-10-09 (scratch copy): classifyFailure maps 429 to refused (kind refused, expected limited)
//   seen red 2026-10-09 (scratch copy): classifyFailure maps every 404 to scout_gone (404 not_found, no scout: failed)
import test from "node:test";
import assert from "node:assert/strict";
import { classifyFailure, cutText } from "../../../../frontend/src/app/scout/agent/chatWire.ts";
import { normalizeString } from "../../../../frontend/src/app/scout/agent/answer/normalize.ts";
import { NOT_CONNECTED, SCOUT_GONE, STOPPED, UNKNOWN_CODE, UNREACHABLE } from "../../../../frontend/src/app/scout/agent/copy.ts";
import { DETAIL_MAX } from "../../../../frontend/src/app/scout/agent/flags.ts";
import { failure, intIn, pick, rng, runKnobs, soup } from "./prng.ts";

const { seed, scale } = runKnobs();
/** Failures per run at scale 1 [S]. */
const FAILURES = 3_000 * scale;
const OURS = [NOT_CONNECTED, SCOUT_GONE, STOPPED, UNKNOWN_CODE, UNREACHABLE];

/** The shared strip set, written out from the spec list (as chatwire.fuzz.test.ts does), so the module is not its own judge. */
const UNSEEN = /[\u{0}-\u{8}\u{b}-\u{1f}\u{80}-\u{9f}\u{200b}-\u{200f}\u{202a}-\u{202e}\u{2060}\u{2066}-\u{2069}\u{feff}\u{e0000}-\u{e007f}]/u;

/**
 * The failure kinds as the frontend spec's table lists them, first match wins (written out here, not read from
 * chatWire.ts): aborted; a code that means the chat is not there, or a 404 that is not `not_found`; a 404 with a scout
 * sent; 429; status 0 with `network`; 400 or 413; everything else failed.
 */
function kindOf(f: { status: number; code: string }, scoutSent: boolean): string {
  if (f.code === "aborted") return "aborted";
  if (["not_configured", "chat_off", "not_public"].includes(f.code) || (f.status === 404 && f.code !== "not_found")) return "not_connected";
  if (f.status === 404) return scoutSent ? "scout_gone" : "failed";
  if (f.status === 429) return "limited";
  if (f.status === 0 && f.code === "network") return "unreachable";
  return f.status === 400 || f.status === 413 ? "refused" : "failed";
}

test("classifyFailure on hostile messages: the spec's kind, our sentence or the server's cleaned and cut, never the raw code", () => {
  const r = rng(seed ^ 7);
  const big = String.fromCodePoint(0x202e) + "x".repeat(1_000_000);
  const kinds = new Set<string>();
  for (let i = 0; i < FAILURES; i++) {
    const f = {
      status: pick(r, [0, 400, 404, 413, 429, 500, 502, intIn(r, -1, 999)]),
      code: pick(r, ["aborted", "network", "not_found", "chat_off", "not_configured", "chat_limit_you", "http_502", soup(r, 20), "x".repeat(5_000)]),
      message: i % 500 === 0 ? big : pick(r, ["", "  ", soup(r, 600), "Fine."]),
    };
    const scoutSent = r() < 0.5;
    const where = failure(seed, i, { ...f, scoutSent, message: f.message.slice(0, 60) });
    const out = classifyFailure(f, scoutSent);
    assert.equal(out.kind, kindOf(f, scoutSent), where);
    kinds.add(out.kind);
    const detail = cutText(normalizeString(f.message), DETAIL_MAX);
    // our sentence or the server's: so a raw code reaches the dock only if the server's own sentence was that code
    assert.ok(OURS.includes(out.text) || out.text === detail, where);
    assert.ok(out.text.length <= DETAIL_MAX && !UNSEEN.test(out.text), where);
  }
  // generator strength: every row of the table is taken
  assert.equal(kinds.size, 7, `only the kinds ${[...kinds].join(", ")} were reached`);
});
