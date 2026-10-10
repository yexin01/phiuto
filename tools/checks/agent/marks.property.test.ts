// Seeded property test for marks.ts: totality, bounds, idempotence, no mutation, the downgrade-only rule.
import { test } from "node:test";
import assert from "node:assert/strict";
import { ANSWER_MAX_CHARS, QUOTE_MAX, SOURCES_MAX } from "../../../frontend/src/app/scout/agent/flags.ts";
import { bounded, footerLine, hostMatches, judgeClaim } from "../../../frontend/src/app/scout/agent/answer/marks.ts";

let seed = 20261006;
const rnd = (): number => ((seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 2 ** 32);
const pick = <T,>(xs: readonly T[]): T => xs[Math.floor(rnd() * xs.length)] as T;
const text = (n: number): string => "x".repeat(Math.floor(rnd() * n));
const deepFreeze = <T,>(v: T): T => { if (v && typeof v === "object") { Object.values(v).forEach(deepFreeze); Object.freeze(v); } return v; };

const genSource = (i: number) => ({ id: pick([`s${i}`, `s${i}`, "own:scout", `own:h${i}`]), host: pick(["a.example.invalid", "", "B.EXAMPLE.invalid."]),
  url: pick(["https://a.example.invalid/x", "", "javascript:1", "not a url"]), title: text(30), publisher: text(10), tier: pick(["A", "B", "C", "unreviewed", "own", "weird"]),
  cls: "c", access: pick(["read", "reviewed", "link_only", "snippet", "own", "weird"]), fetched_at: "2026-10-01", published: "", stale: false, cited: rnd() < 0.7 });
const genClaim = (ids: string[]) => ({ text: text(rnd() < 0.05 ? 9000 : 200), status: pick(["stated", "inferred", "unknown", "verified", ""]),
  source_ids: Array.from({ length: Math.floor(rnd() * 4) }, () => pick([...ids, "nope"])), ...(rnd() < 0.3 ? { quote: text(rnd() < 0.2 ? 900 : 120) } : {}) });
const genAnswer = () => {
  const sources = Array.from({ length: Math.floor(rnd() * 40) }, (_, i) => genSource(i));
  const ids = sources.map((s) => s.id);
  const blocks = Array.from({ length: Math.floor(rnd() * 6) }, () => ({ text: text(rnd() < 0.05 ? 20000 : 300), claims: Array.from({ length: Math.floor(rnd() * 5) }, () => genClaim(ids)) }));
  return { blocks, suggestions: [], sources, notices: [], lang: "en" } as never as Parameters<typeof bounded>[0];
};
const charsOf = (a: ReturnType<typeof genAnswer>): number => a.blocks.reduce((n, b) => n + (b.claims.length ? b.claims.reduce((m, c) => m + c.text.length, 0) : b.text.length), 0);

test("bounded: total, bounded, idempotent, never mutates, 1,000 random answers", () => {
  for (let i = 0; i < 1000; i++) {
    const a = deepFreeze(genAnswer());
    const once = bounded(a);
    assert.ok(charsOf(once.answer) <= ANSWER_MAX_CHARS, "chars bound");
    assert.ok(once.answer.sources.length <= SOURCES_MAX, "sources bound");
    for (const b of once.answer.blocks) for (const c of b.claims) assert.ok((c.quote ?? "").length <= QUOTE_MAX, "quote bound");
    const twice = bounded(once.answer);
    assert.equal(twice.shortened, false, "second pass cuts nothing");
    assert.deepEqual(twice.answer, once.answer, "idempotent");
  }
});

test("judgeClaim never upgrades: a non-stated claim is never checked, and a checked claim has resolved ids, no unreviewed source and a cited readable source", () => {
  for (let i = 0; i < 20000; i++) {
    const a = genAnswer();
    const byId = new Map(a.sources.map((s) => [s.id, s]));
    for (const b of a.blocks) for (const c of b.claims) {
      const j = judgeClaim(c, byId);
      if (c.status !== "stated") assert.notEqual(j.verdict, "checked");
      if (c.status === "unknown") assert.equal(j.verdict, "unverified");
      if (j.verdict === "checked") {
        const known = c.source_ids.map((id) => byId.get(id));
        assert.ok(known.every((s) => s !== undefined), "all resolved");
        assert.ok(known.every((s) => s && s.tier !== "unreviewed"), "none unreviewed");
        assert.ok(known.some((s) => s && s.cited && ["read", "reviewed", "own"].includes(s.access)), "a cited readable source");
      }
    }
  }
});

test("footerLine and hostMatches are total", () => {
  for (let i = 0; i < 2000; i++) {
    const a = genAnswer();
    const byId = new Map(a.sources.map((s) => [s.id, s]));
    footerLine(a.blocks.flatMap((b) => b.claims.map((c) => judgeClaim(c, byId))));
    for (const s of a.sources) hostMatches(s.url, s.host);
  }
});
