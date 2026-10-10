// FE0b lane review, Minor 7: "About this scout" after a 404. The engine said the bound scout is gone, so the chip turned
// itself off for THAT scout; when the link then holds another valid scout (a hash change) the chip is on again. A chip
// the visitor turned off stays off whatever the link holds.
// Run from the repo root: node --test tools/checks/agent/chip.test.ts
// Mutations that must turn it red:
//   K1 chipIsOn returns `chip.on` only (a 404-dropped chip never comes back); K2 the `scoutId !== chip.goneFor` clause
//   dropped (the gone scout itself turns the chip back on).
// seen red 2026-10-09 (scratch copy): K1 chipIsOn returns chip.on only
// seen red 2026-10-09 (scratch copy): K2 the goneFor comparison dropped
import { test } from "node:test";
import assert from "node:assert/strict";

import { chipIsOn } from "../../../frontend/src/app/scout/agent/dockShared.ts";

const A = "a".repeat(32);
const C = "c".repeat(32);

test("the chip is on or off as the visitor left it, whatever the link holds", () => {
  for (const scout of [A, C, null]) {
    assert.equal(chipIsOn({ on: true, goneFor: null }, scout), true);
    assert.equal(chipIsOn({ on: false, goneFor: null }, scout), false);
  }
});

test("after a 404 the chip stays off for the gone scout and is on again for another valid one", () => {
  const gone = { on: false, goneFor: A };
  assert.equal(chipIsOn(gone, A), false); // K2: true
  assert.equal(chipIsOn(gone, C), true); // K1: false
  assert.equal(chipIsOn(gone, null), false); // no scout in the link: nothing to bind
});
