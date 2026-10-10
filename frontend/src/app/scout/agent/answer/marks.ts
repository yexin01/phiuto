/**
 * What a claim in an answer is drawn as, decided from the server's own status and the sources of
 * this answer and from nothing else (frontend spec 11). Pure: no React, no DOM, so `node --test`
 * loads it; a type-only import keeps `types.ts` out of that load.
 *
 * The status is read from the frame, never from text. A `stated` claim is downgraded to
 * `inferred` and never upgraded: when an id does not resolve to a source of this answer, when no
 * source was cited with access read, reviewed or own, when any source is of tier `unreviewed`
 * (a page off Phiuto's reviewed list earns no Checked however exact its quote), or when any source is stale. Pencil blue means
 * "checked against a public source" (DESIGN.md, One Meaning Rule), so after that only a source
 * with access read or reviewed, or the scout's own stated field, draws it; a claim whose sources
 * are all `own:<entry>` is Phiuto's own reviewed text and renders as unmarked prose.
 */
import { cutText } from "../chatWire.ts";
import { ANSWER_MAX_CHARS, QUOTE_MAX, SOURCES_MAX } from "../flags.ts";
import type { AnswerAst } from "../types.ts";

export type AnswerClaim = AnswerAst["blocks"][number]["claims"][number];
export type AnswerSource = AnswerAst["sources"][number];

/** `plain` is a sentence with no mark: a connective reading, or Phiuto's own guide. */
export type Verdict = "checked" | "inferred" | "plain" | "unverified";
export type Judged = { verdict: Verdict; ownGuide: boolean };

export const CHECKED_LINE =
  "Checked sentences come from a source named beside them: a page or dataset Phiuto read, or a page its reviewers read and dated.";
export const OWN_GUIDE_LINE = "From Phiuto's guide.";

// The bounds (16 KiB of text, 20 sources, a quote's length) are fe0a's `flags.ts`; there is no copy here.

const READ_ACCESS = new Set(["read", "reviewed", "own"]);

export function judgeClaim(claim: AnswerClaim, byId: ReadonlyMap<string, AnswerSource>): Judged {
  if (claim.status === "unknown") return { verdict: "unverified", ownGuide: false };
  const inferred: Judged = { verdict: claim.source_ids.length > 0 ? "inferred" : "plain", ownGuide: false };
  if (claim.status !== "stated") return inferred;
  const cited = claim.source_ids.map((id) => byId.get(id));
  const known = cited.filter((s): s is AnswerSource => s !== undefined);
  if (known.length === 0 || known.length !== cited.length) return inferred;
  if (known.some((s) => s.tier === "unreviewed" || s.stale)) return inferred;
  if (!known.some((s) => s.cited && READ_ACCESS.has(s.access))) return inferred;
  const publicly = known.some((s) => s.access === "read" || s.access === "reviewed");
  if (publicly || known.some((s) => s.id === "own:scout")) return { verdict: "checked", ownGuide: false };
  return { verdict: "plain", ownGuide: true };
}

const TIER_WORDS: Readonly<Record<string, string>> = {
  A: "Official or regulator",
  B: "Independent research or press",
  C: "Vendor or practitioner view",
  unreviewed: "Not on Phiuto's reviewed list",
};

/** Tier and access words for a source row. `reviewed` has no access word yet (frontend 11, copy gap). */
export function sourceWords(source: AnswerSource): { tier: string; access: string } {
  if (source.tier === "own" || source.access === "own") {
    return { tier: source.id === "own:scout" ? "This scout" : "Phiuto's guide", access: "" };
  }
  const access =
    source.access === "read"
      ? "Read"
      : source.access === "link_only" || source.access === "snippet"
        ? "Not read by Phiuto: recommended reading"
        : "";
  return { tier: TIER_WORDS[source.tier] ?? "", access };
}

/**
 * A link is made only from an https address on the default port whose host IS the source's host: equal, never a
 * substring. Userinfo is `linkFor`'s to strip.
 */
export function hostMatches(url: string, host: string): boolean {
  try {
    const parsed = new URL(url);
    if (parsed.protocol !== "https:" || parsed.port !== "") return false;
    return parsed.hostname.toLowerCase().replace(/\.$/, "") === host.trim().toLowerCase().replace(/\.$/, "") && host.trim() !== "";
  } catch {
    return false;
  }
}

/**
 * A control, format (bidi, zero-width, tag) or space character anywhere in an address or a host. The URL parser drops a
 * tab or a newline silently, so such an address could open a host other than the one a reader sees: it is never linked.
 */
const LAUNDERED = /[\p{Cc}\p{Cf}\p{Z}]/u;

/** The address to link for a source row, or "": https only, nothing laundered, the host IS the source's host, userinfo stripped. */
export function linkFor(source: Pick<AnswerSource, "url" | "host">): string {
  if (LAUNDERED.test(source.url) || LAUNDERED.test(source.host) || !hostMatches(source.url, source.host)) return "";
  const parsed = new URL(source.url);
  parsed.username = "";
  parsed.password = "";
  return parsed.href;
}

/** The one line under an answer: what Checked means, or that the text is Phiuto's own guide, or nothing to explain. */
export function footerLine(judged: readonly Judged[]): string {
  if (judged.some((j) => j.verdict === "checked")) return CHECKED_LINE;
  const prose = judged.filter((j) => j.verdict !== "unverified");
  return prose.length > 0 && prose.every((j) => j.ownGuide) ? OWN_GUIDE_LINE : "";
}

/** Cuts an answer at its bounds (the caller says "Shortened."). Nothing is rewritten inside the bounds. */
export function bounded(answer: AnswerAst): { answer: AnswerAst; shortened: boolean } {
  let shortened = false;
  let used = 0;
  const blocks: AnswerAst["blocks"] = [];
  for (const block of answer.blocks) {
    const size = block.claims.length > 0 ? block.claims.reduce((n, c) => n + c.text.length, 0) : block.text.length;
    if (used + size > ANSWER_MAX_CHARS) {
      shortened = true;
      break;
    }
    used += size;
    const claims = block.claims.map((c) => {
      if (c.quote === undefined || c.quote.length <= QUOTE_MAX) return c;
      shortened = true;
      return { ...c, quote: cutText(c.quote, QUOTE_MAX) };
    });
    blocks.push({ ...block, claims });
  }
  const sources = answer.sources.length > SOURCES_MAX ? answer.sources.slice(0, SOURCES_MAX) : answer.sources;
  if (sources !== answer.sources) shortened = true;
  return { answer: { ...answer, blocks, sources }, shortened };
}
