// The composer after a send (X3 lane review M8, mutant R9): a send the reducer accepts empties the draft, so the text
// the visitor typed is in the transcript once and no longer in the composer. Seeded walks reach a send from every phase
// with a draft in the composer; a send the phase refuses (the reducer returns the same object) is counted, not judged.
// Mutation record:
//   seen red 2026-10-09 (scratch copy): send keeps the draft (`draft: ""` removed from onSend)
import test from "node:test";
import assert from "node:assert/strict";
import { INITIAL_STATE, reduce } from "../../../../frontend/src/app/scout/agent/machine.ts";
import type { DockEvent, DockState } from "../../../../frontend/src/app/scout/agent/machine.ts";
import type { TurnFailure } from "../../../../frontend/src/app/scout/agent/chatWire.ts";
import { failure, intIn, pick, rng, runKnobs, soup } from "./prng.ts";

const { seed, scale } = runKnobs();
/** Walks at scale 1 [S]. */
const WALKS = 2_000 * scale;

const failureOf = (kind: TurnFailure["kind"]): TurnFailure => ({ kind, code: "c", text: "sentence", retryAfterS: null });

/** An event that moves the conversation somewhere: the phase a send then meets is any of them. */
function before(r: () => number, id: string): DockEvent {
  return pick<DockEvent>(r, [
    { type: "open" }, { type: "close" }, { type: "send", id, text: "first", scoutTag: null },
    { type: "accepted", turn: "t".repeat(32), leftToday: null }, { type: "stale" }, { type: "reconnected" },
    { type: "end", status: pick(r, ["done", "stopped", "refused", "limit", "failed"] as const) }, { type: "stop" }, { type: "give_up" },
    { type: "post_failed", failure: failureOf(pick(r, ["not_connected", "limited", "refused", "unreachable", "failed"] as const)) },
    { type: "limit_over" }, { type: "clear" },
  ]);
}

test("a send the reducer accepts empties the draft, and the sent text is the newest message", () => {
  const r = rng(seed ^ 0xd4af7);
  let accepted = 0;
  for (let walk = 0; walk < WALKS; walk++) {
    let s: DockState = reduce(INITIAL_STATE, { type: "open" });
    const trace: string[] = [];
    for (let k = intIn(r, 0, 6); k > 0; k--) {
      const event = before(r, `p${walk}.${k}`);
      trace.push(event.type);
      s = reduce(s, event);
    }
    const typed = pick(r, ["hi", "x" + soup(r, 30), "y".repeat(intIn(r, 1, 2_000))]);
    s = reduce(s, { type: "draft", text: typed });
    const send: DockEvent = { type: "send", id: `m${walk}`, text: typed.trim() === "" ? "hi" : typed, scoutTag: null };
    const next = reduce(s, send);
    if (next === s) continue;
    accepted += 1;
    const where = failure(seed, walk, `${trace.join(",")} | draft ${JSON.stringify(typed.slice(0, 20))} | send in ${s.phase}`);
    assert.equal(next.draft, "", `the draft survived the send: ${where}`);
    assert.equal(next.messages.at(-1)?.id, send.id, `the sent message is not the newest: ${where}`);
  }
  // generator strength: most walks must end in a send the reducer takes, or the property is vacuous
  assert.ok(accepted > WALKS / 4, `only ${accepted} of ${WALKS} sends were accepted`);
});
