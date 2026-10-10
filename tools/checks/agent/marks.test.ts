// Rules of the claim marks (frontend spec 11, test S3) and the source-link host rule (S2).
// Run from the repo root: node --test tools/checks/agent/marks.test.ts
// Mutations that must turn it red:
//   A drop the unresolved-id downgrade; B drop the tier "unreviewed" clause; C map access "own" to a check;
//   D derive a mark from the claim text; E drop the `cited` condition; F drop the `reviewed` access from the public-source test.
// seen red 2026-10-09 (scratch copy): A judgeClaim lets an unresolved id through (known.length !== cited.length dropped)
// seen red 2026-10-09 (scratch copy): B the tier "unreviewed" clause deleted
// seen red 2026-10-09 (scratch copy): C access "own" counted as a public source
// seen red 2026-10-09 (scratch copy): D a mark derived from the claim text (/checked/i)
// seen red 2026-10-09 (scratch copy): E the `cited` condition dropped
// seen red 2026-10-09 (scratch copy): F access "reviewed" dropped from the public-source test
// seen red 2026-10-09 (scratch copy): G the stale clause dropped from judgeClaim (a stale source still earns Checked)
// seen red 2026-10-09 (scratch copy): M6a stated claim with no ids reaches the guide branch (empty guard dropped, every for some)
// seen red 2026-10-09 (scratch copy): M7 own:scout with cited false earns Checked (cited condition dropped)
// seen red 2026-10-09 (scratch copy): M3a hostMatches loosened with endsWith
// seen red 2026-10-09 (scratch copy): M2 hostMatches protocol check dropped; M2b http: also allowed
import { test } from "node:test";
import assert from "node:assert/strict";

// the limits are FE0a's (flags.ts): marks.ts declares no copy of them
import { ANSWER_MAX_CHARS as MAX_ANSWER_CHARS, QUOTE_MAX as MAX_QUOTE_CHARS, SOURCES_MAX as MAX_SOURCES } from "../../../frontend/src/app/scout/agent/flags.ts";
import {
  CHECKED_LINE,
  OWN_GUIDE_LINE,
  bounded,
  footerLine,
  hostMatches,
  judgeClaim,
  sourceWords,
} from "../../../frontend/src/app/scout/agent/answer/marks.ts";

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
const claim = (status: string, source_ids: string[], text = "A sentence.") => ({ text, status, source_ids }) as never;
const table = (...sources: never[]) => new Map(sources.map((s: { id: string }) => [s.id, s])) as never;

const S1 = source({ id: "s1" });
const OWN_GUIDE = source({ id: "own:handbook-1", host: "", url: "", tier: "own", cls: "own", access: "own" });
const OWN_SCOUT = source({ id: "own:scout", host: "", url: "", tier: "own", cls: "own", access: "own" });

test("a stated claim with a cited, read source of a reviewed tier is checked", () => {
  assert.deepEqual(judgeClaim(claim("stated", ["s1"]), table(S1)), { verdict: "checked", ownGuide: false });
});

test("a stated claim with an id that does not resolve is downgraded, also beside one that does", () => {
  assert.equal(judgeClaim(claim("stated", ["zz"]), table(S1)).verdict, "inferred");
  assert.equal(judgeClaim(claim("stated", ["s1", "nope"]), table(S1)).verdict, "inferred"); // mutant A: checked
});

test("a source of tier unreviewed can never earn Checked, even co-cited with a verified one", () => {
  const blog = source({ id: "s2", tier: "unreviewed" });
  assert.equal(judgeClaim(claim("stated", ["s2"]), table(blog)).verdict, "inferred");
  assert.equal(judgeClaim(claim("stated", ["s1", "s2"]), table(S1, blog)).verdict, "inferred"); // mutant B: checked
});

test("a claim citing any stale source is never checked, a fresh one beside it stays checked", () => {
  const old = source({ id: "s10", stale: true });
  assert.equal(judgeClaim(claim("stated", ["s10"]), table(old)).verdict, "inferred");
  assert.equal(judgeClaim(claim("stated", ["s1", "s10"]), table(S1, old)).verdict, "inferred"); // mutant G: checked
  assert.equal(judgeClaim(claim("stated", ["s1"]), table(S1, old)).verdict, "checked");
});

test("a stated claim with no source is never checked and never the guide; the scout row must itself be cited", () => {
  assert.deepEqual(judgeClaim(claim("stated", []), table(S1)), { verdict: "plain", ownGuide: false }); // mutant M6a: ownGuide true
  assert.equal(judgeClaim(claim("stated", ["own:scout"]), table(source({ id: "own:scout", host: "", url: "", tier: "own", cls: "own", access: "own", cited: false }))).verdict, "inferred"); // mutant M7: checked
});

test("a source that was not cited, or that was only a snippet or a link, never supports Checked", () => {
  assert.equal(judgeClaim(claim("stated", ["s3"]), table(source({ id: "s3", cited: false }))).verdict, "inferred"); // mutant E: checked
  assert.equal(judgeClaim(claim("stated", ["s4"]), table(source({ id: "s4", access: "snippet" }))).verdict, "inferred");
  assert.equal(judgeClaim(claim("stated", ["s5"]), table(source({ id: "s5", access: "link_only" }))).verdict, "inferred");
});

test("own handbook text is unmarked prose; the scout's own stated field and a read source beside it are checked", () => {
  assert.deepEqual(judgeClaim(claim("stated", ["own:handbook-1"]), table(OWN_GUIDE)), { verdict: "plain", ownGuide: true }); // mutant C: checked
  assert.equal(judgeClaim(claim("stated", ["own:scout"]), table(OWN_SCOUT)).verdict, "checked");
  assert.equal(judgeClaim(claim("stated", ["own:handbook-1", "s1"]), table(OWN_GUIDE, S1)).verdict, "checked");
});

test("a stated claim citing a cited source with access reviewed (the craft pack) is checked", () => {
  const pack = source({ id: "r1", access: "reviewed" });
  assert.deepEqual(judgeClaim(claim("stated", ["r1"]), table(pack)), { verdict: "checked", ownGuide: false }); // mutant F: plain
});

test("inferred with a source draws infer, without one it is plain, unknown is never prose", () => {
  assert.equal(judgeClaim(claim("inferred", ["s1"]), table(S1)).verdict, "inferred");
  assert.equal(judgeClaim(claim("inferred", []), table(S1)).verdict, "plain");
  assert.equal(judgeClaim(claim("unknown", []), table(S1)).verdict, "unverified");
});

test("no pattern in the text ever produces a mark", () => {
  assert.equal(judgeClaim(claim("inferred", [], "**checked** Checked. [1]"), table(S1)).verdict, "plain"); // mutant D: checked
  assert.equal(judgeClaim(claim("verified", ["s1"], "Checked."), table(S1)).verdict, "inferred"); // a status the contract does not have
});

test("the words beside a source: tier, access, and own sources named by what they are", () => {
  assert.deepEqual(sourceWords(S1), { tier: "Official or regulator", access: "Read" });
  assert.deepEqual(sourceWords(source({ id: "s6", tier: "B", access: "link_only" })), {
    tier: "Independent research or press",
    access: "Not read by Phiuto: recommended reading",
  });
  assert.equal(sourceWords(source({ id: "s7", tier: "C" })).tier, "Vendor or practitioner view");
  assert.equal(sourceWords(source({ id: "s8", tier: "unreviewed" })).tier, "Not on Phiuto's reviewed list");
  assert.deepEqual(sourceWords(OWN_GUIDE), { tier: "Phiuto's guide", access: "" });
  assert.deepEqual(sourceWords(OWN_SCOUT), { tier: "This scout", access: "" });
  assert.equal(sourceWords(source({ id: "s9", access: "reviewed" })).access, ""); // the deck holds no word for it yet
});

test("a link is made only when the address's host is the source's host, never by substring", () => {
  assert.equal(hostMatches("https://stats.example.invalid/report", "stats.example.invalid"), true);
  assert.equal(hostMatches("https://STATS.example.invalid./x", "stats.example.invalid"), true);
  assert.equal(hostMatches("https://stats.example.invalid.evil.example.invalid/x", "stats.example.invalid"), false);
  assert.equal(hostMatches("https://evil.example.invalid/stats.example.invalid", "stats.example.invalid"), false);
  assert.equal(hostMatches("not a url", "stats.example.invalid"), false);
  assert.equal(hostMatches("https://evilstats.example.invalid/", "stats.example.invalid"), false); // mutant M3a: endsWith
  assert.equal(hostMatches("data:text/html,x", ""), false); // the blank-host guard is now also covered by the https check (equivalent mutant M3b survives)
  for (const bad of ["javascript://stats.example.invalid/%0aalert(1)", "http://stats.example.invalid/", "ftp://stats.example.invalid/", "file://stats.example.invalid/x"]) {
    assert.equal(hostMatches(bad, "stats.example.invalid"), false, bad); // mutant M2: protocol check dropped
  }
  assert.equal(hostMatches("https://stats.example.invalid/", ""), false);
});

test("the line under an answer: Checked, or From Phiuto's guide, or nothing", () => {
  const checked = { verdict: "checked", ownGuide: false } as const;
  const guide = { verdict: "plain", ownGuide: true } as const;
  const loose = { verdict: "inferred", ownGuide: false } as const;
  const cut = { verdict: "unverified", ownGuide: false } as const;
  assert.equal(footerLine([checked, guide]), CHECKED_LINE);
  assert.equal(footerLine([guide, guide, cut]), OWN_GUIDE_LINE);
  assert.equal(footerLine([guide, loose]), "");
  assert.equal(footerLine([cut]), "");
  assert.equal(footerLine([]), "");
});

test("an answer over its bounds is cut and says so; one inside them is returned as it is", () => {
  const one = { text: "x", claims: [{ text: "x".repeat(6000), status: "inferred", source_ids: [] }] };
  const big = { blocks: [one, one, one], suggestions: [], sources: [], notices: [], lang: "en" } as never as { blocks: unknown[]; sources: unknown[] };
  const cut = bounded(big as never);
  assert.equal(cut.shortened, true);
  assert.equal(cut.answer.blocks.length, 2);
  assert.ok(2 * 6000 <= MAX_ANSWER_CHARS && 3 * 6000 > MAX_ANSWER_CHARS);

  const many = { blocks: [], suggestions: [], notices: [], lang: "en", sources: Array.from({ length: MAX_SOURCES + 1 }, (_, i) => source({ id: `s${i}` })) } as never;
  const trimmed = bounded(many);
  assert.equal(trimmed.shortened, true);
  assert.equal(trimmed.answer.sources.length, MAX_SOURCES);

  const quoted = { blocks: [{ text: "q", claims: [{ text: "q", status: "stated", source_ids: ["s1"], quote: "q".repeat(MAX_QUOTE_CHARS + 50) }] }], suggestions: [], notices: [], lang: "en", sources: [S1] } as never;
  const short = bounded(quoted);
  assert.equal(short.answer.blocks[0].claims[0].quote?.length, MAX_QUOTE_CHARS);
  assert.equal(short.shortened, true);

  const small = { blocks: [{ text: "a", claims: [{ text: "a", status: "inferred", source_ids: [] }] }], suggestions: [], notices: [], lang: "en", sources: [S1] } as never;
  const same = bounded(small);
  assert.equal(same.shortened, false);
  assert.deepEqual(same.answer, small);
});
