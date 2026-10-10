// FE0b lane review, Minor 1: a snippet or a link is never a public reading, even beside Phiuto's own guide.
// marks.ts decides "checked against a public source" from access read or reviewed ONLY; an `own:<entry>` source
// makes the claim Phiuto's guide (plain), and a tier-A snippet beside it must not lift it to Checked.
// Run from the repo root: node --test tools/checks/agent/marks.own.test.ts
// Mutation that must turn it red:
//   M3b the public-source test widened from `access === "read" || access === "reviewed"` to `access !== "own"`.
// seen red 2026-10-09 (scratch copy): M3b `access !== "own"` (own:pricing + a tier-A snippet drew Checked)
import { test } from "node:test";
import assert from "node:assert/strict";

import { judgeClaim } from "../../../frontend/src/app/scout/agent/answer/marks.ts";

const source = (over: Record<string, unknown> & { id: string }) =>
  ({
    host: "stats.example.invalid",
    url: "https://stats.example.invalid/report",
    title: "Annual report",
    publisher: "Example office",
    tier: "A",
    cls: "official",
    access: "read",
    fetched_at: "2026-10-01",
    published: "2026-09-01",
    stale: false,
    cited: true,
    ...over,
  }) as never;
const claim = (source_ids: string[]) => ({ text: "A sentence.", status: "stated", source_ids }) as never;
const table = (...sources: never[]) => new Map(sources.map((s: { id: string }) => [s.id, s])) as never;

const PRICING = source({ id: "own:pricing", host: "", url: "", tier: "own", cls: "own", access: "own" });

test("a stated claim citing own:pricing and a tier-A snippet stays Phiuto's guide, never Checked", () => {
  for (const access of ["snippet", "link_only"]) {
    const other = source({ id: "s1", access });
    assert.deepEqual(judgeClaim(claim(["own:pricing", "s1"]), table(PRICING, other)), { verdict: "plain", ownGuide: true }, access); // M3b: checked
  }
});

test("the same pair with a read source is Checked (the pin is on the access, not on the pair)", () => {
  assert.equal(judgeClaim(claim(["own:pricing", "s1"]), table(PRICING, source({ id: "s1" }))).verdict, "checked");
});
