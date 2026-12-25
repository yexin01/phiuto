"use client";

import { useId, type CSSProperties, type ReactNode } from "react";

import { Tick } from "@/components/Proof";

import { toneColor, type Tone } from "./ui";
import { COMPANY_DATA_LANES, WEB_SEARCH_ENGINES, type Lane, type SourceItem, type SourceOutcome } from "./types";

/**
 * What the sources explorer says about where a row came from and what happened to it, in the
 * visitor's words. The honesty sentences are the frontend contract's exact copy; everything the
 * engine sends as an identifier (an engine id, a tier, an outcome code) is turned into words here,
 * so no raw internal id and no provider's name ever reaches the screen (ledger Ruling 22).
 */

// ── the exact copy (frontend contract, "Honesty labels"; brief Revision 6) ────

export const HONESTY = {
  linkedin: "Read from search results — LinkedIn itself is never opened.",
  redditApi: "Via Reddit's official API.",
  redditSearch: "From search results — Reddit's own pages are not opened.",
  hackernews: "From Hacker News's public search — Hacker News itself is never opened.",
  unused: "Not used in this scout.",
  robotsRefused: "The site asked robots not to read this page, so we didn't.",
  gatewayRefused: "Not a page we read (a private, social, blocked or broken address, or one that kept redirecting).",
  keptFromAi: "The site asks not to be read by AI systems, so this page's text was not given to one.",
  blocked: "The site refused automated readers; we don't get around that.",
  redacted: "A search about a named person — the wording is not kept.",
  /** Only for a row the retention sweep blanked: its title and snippet are kept for two days. */
  expired: "Details are kept for two days.",
  /** Any other blank title or snippet: the public view or the name filter withheld it. */
  withheld: "Details withheld.",
} as const;

/**
 * The backend's `payload_retention_days` default: after it the sweep blanks a source row's title and
 * snippet and keeps its address, query and outcome (plan, "New table sources").
 */
export const DETAILS_KEPT_MS = 2 * 24 * 60 * 60 * 1000;

/**
 * Why a row's title or snippet is blank, for the one sentence that says so: a redacted row or a row
 * still inside the retention window was withheld; an older row was blanked by the retention sweep.
 */
export function blankReason(item: SourceItem, now: number): "withheld" | "expired" {
  if (item.meta.redacted) return "withheld";
  const at = Date.parse(item.ts);
  return !Number.isNaN(at) && now > 0 && now - at > DETAILS_KEPT_MS ? "expired" : "withheld";
}

/**
 * Why a row with a title has no snippet, or null when it never had one to withhold. The public view
 * serves snippets only in the company-data lanes (Ruling 22, `COMPANY_DATA_LANES`) and blanks every
 * other lane's; in those lanes the seams record none (a register's company name, a job ad's headline,
 * a detected vendor), so saying "withheld" there would claim a withholding that never happened.
 */
export function snippetBlankReason(item: SourceItem, now: number): "withheld" | "expired" | null {
  return item.meta.redacted || !COMPANY_DATA_LANES.has(item.lane) ? blankReason(item, now) : null;
}

// ── engine and tier identifiers, as words ────────────────────────────────────

/**
 * Register ids across the discovery ladder (registers.py, registers_se.py, the plan's `scb_bulk`) and
 * the French company directory the registers_fr extra reads (`recherche_entreprises`, built on SIRENE).
 */
const REGISTER_ENGINES = ["scb_se", "scb_bulk", "brreg", "prh", "bolagsverket", "cvr", "companies_house", "recherche_entreprises", "fr"];

/**
 * The publishers of official statistics the marketsize extra records rows under (marketsize.py
 * `_PUBLISHERS`). "scb" is Statistics Sweden's statistics; its company register is `scb_se`.
 */
const STATISTICS_ENGINES = ["eurostat", "scb", "ssb"];

const ENGINE_LABEL: Record<string, string> = {
  provider_search: "extended web search",
  searxng: "open web search",
  jobtech: "job ads",
  // Wikidata sits in the registers tier but is not a register: said as what it is
  wikidata: "open company data",
  techdetect: "a technology check of the site",
  reddit_api: "Reddit's official API",
  filings_se: "annual filings",
  // the open places dataset is a lead list, not a register (places_overture.py)
  overture_places: "open places data",
  ...Object.fromEntries(REGISTER_ENGINES.map((id) => [id, "company register"])),
  // the 2026-09-29 extras (backend/phiuto/{gleif,newsroom,dnsfacts,ats,timeline,marketsize}.py; X1 wires
  // them): a label is also what keeps their rows from being filed under an open web search (`mayBeResultOf`)
  gleif: "the global legal entity register",
  newsroom: "the company's newsroom",
  dns_over_https: "a public DNS lookup",
  ats: "the company's job board",
  sitemap: "the site's sitemap",
  wayback_cdx: "a web archive",
  ...Object.fromEntries(STATISTICS_ENGINES.map((id) => [id, "official statistics"])),
  hn_algolia: "Hacker News search",
};

/** True when the explorer has a visitor's word for this engine id (own keys only: never `__proto__`). */
export function isKnownEngine(engine: string): boolean {
  return Object.hasOwn(ENGINE_LABEL, engine);
}

/**
 * The visitor's name for the engine that produced a row, or "another source" for any id outside the
 * map: never the raw id, and never a guess from the row's tier. A tier says nothing about the engine:
 * the extras record every row with tier "free" (an ATS board, GLEIF, a DNS lookup), so naming an
 * unknown id by its tier would call each of them "open web search". The free search tier's hits carry
 * the upstream engines it merged ("duckduckgo+brave"); the drawer names them through the search they
 * follow.
 */
export function engineLabel(engine: string): string {
  return isKnownEngine(engine) ? ENGINE_LABEL[engine] : "another source";
}

/**
 * Whether a result row can be a result of a search, judged by their engines: rows carry no link to
 * the search that found them, so a result that does not repeat a search's wording is filed under the
 * search before it in its lane only when the engines agree (SourceLane's `filedUnder`). They agree
 * when they are the same; when the result names no engine; or when the search is the open web
 * search, whose results name the upstream engines it merged ("duckduckgo+brave") instead of
 * "searxng", so any id outside the map may be one of them. Any other pair is two sources (a register
 * entry after a GLEIF lookup, a job board after a job-ads search), and the result is not credited to
 * that search. What this cannot tell: an id outside the map after an open web search is still filed
 * under it, so every engine the scout records rows for needs an entry in ENGINE_LABEL.
 */
export function mayBeResultOf(resultEngine: string, searchEngine: string): boolean {
  if (resultEngine === searchEngine || resultEngine === "") return true;
  return searchEngine === "searxng" && !isKnownEngine(resultEngine);
}

/** The engines whose results are search results: their words were read from the result, not at its address. */
const SEARCH_RESULT_ENGINES: ReadonlySet<string> = new Set([...WEB_SEARCH_ENGINES, "reddit_api", "hn_algolia"]);

type Origin = { title: string; caption: string; host: string };

/**
 * Sources whose words were not read at the row's address, so the caption names the source and never
 * the host: a register's company name is the register's, not the company site's; a detected vendor
 * comes from the site's DNS records through a public resolver; a newsroom headline from the company's
 * feed or newsroom page (the item may link elsewhere); a statistic from its publisher; and a site
 * timeline row carries Phiuto's own label for a page, dated by the sitemap or by the archive.
 */
const RECORD_ORIGIN: Record<string, Omit<Origin, "host">> = {
  ...Object.fromEntries(REGISTER_ENGINES.map((id) => [id, { title: "A register entry", caption: "From the company register" }])),
  gleif: { title: "A register entry", caption: "From the global legal entity register" },
  // open company data and annual filings are records about the company, like a register's
  wikidata: { title: "A result", caption: "From open company data" },
  overture_places: { title: "A result", caption: "From open places data" },
  filings_se: { title: "A result", caption: "From annual filings" },
  ...Object.fromEntries(STATISTICS_ENGINES.map((id) => [id, { title: "A published statistic", caption: "From official statistics" }])),
  dns_over_https: { title: "A detected technology", caption: "Found in the site's public DNS records" },
  newsroom: { title: "A news item", caption: "Read from the company's newsroom" },
  ats: { title: "A result", caption: "From the company's job board" },
  sitemap: { title: "A page on the site", caption: "From the site's sitemap" },
  wayback_cdx: { title: "A page on the site", caption: "From a web archive's records" },
};

/** Where a LinkedIn or Reddit result was found, as the drawer captions it: nothing was read at its address. */
export const FOUND_IN_SEARCH_RESULTS = "Found in search results";

/**
 * The lanes whose sites are never opened (common.md: the scout never fetches linkedin.com or
 * reddit.com, and the Hacker News study asks only its public search): a row in them was found in
 * search results, or through Reddit's official API.
 */
export function neverOpened(lane: Lane): boolean {
  return lane === "linkedin" || lane === "reddit" || lane === "hackernews";
}

/**
 * How the evidence drawer names a result, and the caption of the frame that holds what it said: by
 * its lane first, then by the engine that produced it. A LinkedIn or Reddit page is never opened
 * (`neverOpened`), so no caption in those lanes names the result's host: "Read from www.linkedin.com"
 * under a label that says LinkedIn is never opened would be false every time (F3 review R2-1). They
 * say "Found in search results", or Reddit's API label for a post the official API returned, and the
 * drawer shows the title only as the text of its link. Elsewhere, web searches, Reddit's API and
 * Hacker News search give "a search result"; a register entry, a job ad or a detected technology says
 * what it is (`RECORD_ORIGIN`). `caption` is the words before `host`, or the whole caption when `host`
 * is "" (no address, a source not read at the row's address, or a lane whose site is never opened).
 */
export function resultOrigin(engine: string, host: string, lane: Lane): Origin {
  if (neverOpened(lane)) {
    return { title: "A search result", caption: lane === "reddit" && engine === "reddit_api" ? HONESTY.redditApi : FOUND_IN_SEARCH_RESULTS, host: "" };
  }
  if (SEARCH_RESULT_ENGINES.has(engine)) {
    return { title: "A search result", caption: host ? "Read from a search result for" : "Read from a search result", host };
  }
  if (Object.hasOwn(RECORD_ORIGIN, engine)) return { ...RECORD_ORIGIN[engine], host: "" };
  if (engine === "jobtech") return { title: "A job ad", caption: host ? "Read from" : "Read from a job ad", host };
  if (engine === "techdetect") {
    return { title: "A detected technology", caption: host ? "Found on" : "Found by a technology check of the site", host };
  }
  return { title: "A result", caption: host ? "Read from" : "From another source", host };
}

/**
 * A web search's tier in words, or "" when there is none to tell: a register, an ATS board or
 * Reddit's API is not a search tier, whatever tier its row records.
 */
export function searchTierLabel(engine: string, tier: string): string {
  if (!WEB_SEARCH_ENGINES.has(engine)) return "";
  if (tier === "free") return "Open";
  if (tier === "paid") return "Extended";
  return "";
}

/** How a page was fetched, in words, or "" for a tier with nothing to say. */
export function readHowLabel(tier: string): string {
  if (tier === "http") return "Directly";
  if (tier === "render") return "In a browser, to see the page as a visitor does";
  if (tier === "cache") return "From a copy the scout had already fetched";
  return "";
}

// ── outcomes ─────────────────────────────────────────────────────────────────

/** The outcome filter's buckets: read, refused (the site or a rule said no), failed (anything else). */
export type OutcomeBucket = "read" | "refused" | "failed";

type OutcomeCopy = { bucket: OutcomeBucket; words: string; explanation: string };

const FETCH_OUTCOME: Record<string, OutcomeCopy> = {
  ok: { bucket: "read", words: "Read", explanation: "The scout read this page." },
  cache_hit: {
    bucket: "read",
    words: "Read from a kept copy",
    explanation: "The scout read this page from a copy it had already fetched.",
  },
  blocked: { bucket: "refused", words: "Refused by the site", explanation: HONESTY.blocked },
  robots_refused: { bucket: "refused", words: "Refused by robots.txt", explanation: HONESTY.robotsRefused },
  gateway_refused: { bucket: "refused", words: "Skipped by rule", explanation: HONESTY.gatewayRefused },
  too_large: { bucket: "failed", words: "Too large", explanation: "The page was too large to read." },
  not_html: {
    bucket: "failed",
    words: "Not a web page",
    explanation: "This address isn't a web page the scout reads, such as a file or an image.",
  },
  timeout: { bucket: "failed", words: "Timed out", explanation: "The site took too long to answer." },
  error: { bucket: "failed", words: "Couldn't load", explanation: "The page couldn't be loaded." },
};

const UNKNOWN_FETCH: OutcomeCopy = { bucket: "failed", words: "Not read", explanation: "The scout couldn't read this page." };

// a page the scout read and then kept from a model, because its site refuses AI use of it: the one
// refused page that names the step it was kept from (`politeness._kept_back`)
const KEPT_FROM_AI: OutcomeCopy = { bucket: "refused", words: "Kept from AI", explanation: HONESTY.keptFromAi };

/** A page row's outcome in words, its bucket and its plain explanation. `seam`: the row's `meta.seam`. */
export function fetchOutcome(outcome: SourceOutcome, seam?: string): OutcomeCopy {
  if (outcome === "gateway_refused" && seam) return KEPT_FROM_AI;
  return Object.hasOwn(FETCH_OUTCOME, outcome) ? FETCH_OUTCOME[outcome] : UNKNOWN_FETCH;
}

/** A query row whose outcome is "capped" was never sent: the run had used every search it may make. */
export const CAPPED_SEARCH = "This scout had already used all the searches it may make, so the ones marked “Not searched” were never sent.";

/** What the run's own search-limit marker says (the F7 brief's exact copy), in place of an empty wording. */
export const SEARCH_LIMIT = "Search limit reached — no more searches this run";

/**
 * The run's own marker that its free searches ran out (B3: the search tier records one capped query
 * row with no wording where the allowance ran out): a capped query with no words. A redacted row is
 * not one: it was a search about a named person, and keeps that wording (`HONESTY.redacted`).
 */
export function isSearchLimit(item: SourceItem): boolean {
  return item.kind === "query" && item.outcome === "capped" && !item.query && !item.meta.redacted;
}

const BUCKET_TONE: Record<OutcomeBucket, Tone> = { read: "ink", refused: "cut", failed: "graphite" };

export function bucketTone(bucket: OutcomeBucket): Tone {
  return BUCKET_TONE[bucket];
}

// ── marks ────────────────────────────────────────────────────────────────────

export type SourceMarkKind = "read" | "refused" | "failed" | "action";

const DOTTED_RING = "M10 3.4a6.6 6.6 0 1 1 -0.01 0";

/**
 * A row's drawn mark, by the palette law: a blue pencil tick for a page the scout read (checked
 * against a public source), a red cut for one it was refused, an ink tick for an action taken (a
 * search run), and a dotted graphite ring for anything consulted but not read. The ring draws the
 * way the ticks do: a mask stroked with `.mk-stroke` uncovers the dots along the path, so it follows
 * the `data-proof` grammar (drawn on insertion, shown drawn under reduced motion) without new CSS.
 * Decorative: the words beside it say the same thing.
 */
export function SourceMark({ kind, size = 14, delay }: { kind: SourceMarkKind; size?: number; delay?: number }) {
  const maskId = `scout-ring-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  if (kind === "read") return <Tick kind="check" size={size} delay={delay} />;
  if (kind === "refused") return <Tick kind="cut" size={size} delay={delay} />;
  if (kind === "action") return <Tick kind="ink" size={size} delay={delay} />;
  const timing = {
    ["--mk-len" as string]: 44,
    ...(delay === undefined ? null : { ["--mk-delay" as string]: `${delay}ms` }),
  } as CSSProperties;
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" aria-hidden="true" style={{ flex: "none", overflow: "visible" }}>
      <mask id={maskId} maskUnits="userSpaceOnUse" x="0" y="0" width="20" height="20">
        <path className="mk-stroke" d={DOTTED_RING} style={{ ...timing, stroke: "var(--color-bg)", strokeWidth: 5 }} />
      </mask>
      <path
        d={DOTTED_RING}
        mask={`url(#${maskId})`}
        style={{
          fill: "none",
          stroke: "var(--color-graphite)",
          strokeWidth: 2.2,
          strokeLinecap: "round",
          strokeDasharray: "0.1 3.6",
        }}
      />
    </svg>
  );
}

// ── the label itself ─────────────────────────────────────────────────────────

export type HonestyKind =
  | { kind: "lane"; lane: Lane; redditSource?: "api" | "search" }
  | { kind: "outcome"; outcome: SourceOutcome; seam?: string | undefined }
  | { kind: "redacted" }
  | { kind: "withheld" }
  | { kind: "expired" }
  | { kind: "unused" };

type Resolved = { text: string; mark: SourceMarkKind | null; tone: Tone };

function resolve(label: HonestyKind): Resolved | null {
  switch (label.kind) {
    case "lane":
      if (label.lane === "linkedin") return { text: HONESTY.linkedin, mark: "failed", tone: "graphite" };
      if (label.lane === "hackernews") return { text: HONESTY.hackernews, mark: "failed", tone: "graphite" };
      if (label.lane === "reddit" && label.redditSource === "api") return { text: HONESTY.redditApi, mark: "read", tone: "graphite" };
      if (label.lane === "reddit" && label.redditSource === "search")
        return { text: HONESTY.redditSearch, mark: "failed", tone: "graphite" };
      return null;
    case "outcome": {
      const copy = fetchOutcome(label.outcome, label.seam);
      return copy.bucket === "refused" ? { text: copy.explanation, mark: "refused", tone: "cut" } : null;
    }
    case "redacted":
      return { text: HONESTY.redacted, mark: null, tone: "graphite" };
    case "withheld":
      return { text: HONESTY.withheld, mark: null, tone: "graphite" };
    case "expired":
      return { text: HONESTY.expired, mark: null, tone: "graphite" };
    case "unused":
      return { text: HONESTY.unused, mark: null, tone: "graphite" };
  }
}

/**
 * One honesty sentence in the note voice (`.hint`), with its mark where the palette law gives it
 * one: a lane read only through search results (LinkedIn, Reddit by search) gets the graphite ring,
 * Reddit's official API the pencil tick, a refused page the red cut. `lead` is set before the
 * sentence in its tone ("Refused by the site."). Renders nothing for a lane or an outcome that needs
 * no label.
 */
export function HonestyLabel({ label, lead, style }: { label: HonestyKind; lead?: ReactNode; style?: CSSProperties }) {
  const resolved = resolve(label);
  if (!resolved) return null;
  return (
    <p
      className="hint"
      style={{
        margin: 0,
        display: "flex",
        alignItems: "baseline",
        gap: "var(--space-2)",
        color: toneColor(resolved.tone),
        ...style,
      }}
    >
      {resolved.mark ? (
        <span style={{ display: "inline-flex", alignSelf: "center" }}>
          <SourceMark kind={resolved.mark} size={13} />
        </span>
      ) : null}
      <span style={{ minWidth: 0 }}>
        {lead ? <span style={{ fontWeight: 650 }}>{lead} </span> : null}
        {resolved.text}
      </span>
    </p>
  );
}
