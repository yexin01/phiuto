"use client";

import { memo, useEffect, useMemo, useRef, useState, type CSSProperties, type MouseEvent } from "react";

import {
  CAPPED_SEARCH,
  HONESTY,
  SEARCH_LIMIT,
  SourceMark,
  blankReason,
  bucketTone,
  engineLabel,
  fetchOutcome,
  isSearchLimit,
  mayBeResultOf,
  type OutcomeBucket,
} from "./HonestyLabel";
import { DATA_FONT, Digits, ExternalLink, buttonClass, domainOf, plural, safeHttpUrl, toneColor } from "./ui";
import { LOOKUP_LANES, type SourceItem } from "./types";

/**
 * One lane's source rows as a ruled list, in the order they happened: each search followed by the
 * results it returned ("query, then its results"), and every page the scout tried to read as a row
 * of its own: the site, the outcome in words with its mark, and the time. Addresses are shown
 * as their hostname only (the link carries the full address). A row opens its details on Enter or a
 * click. The list is capped at 300 rows, with "Show more".
 */

// ── filters ──────────────────────────────────────────────────────────────────

export type KindFilter = { query: boolean; hit: boolean; fetch: boolean };
export type OutcomeFilter = "all" | OutcomeBucket;
export type SourceFilters = { kinds: KindFilter; outcome: OutcomeFilter; text: string };

/** What the drawer opens on: the row, the search a result came from, and a search's results. */
export type DrawerEntry = { item: SourceItem; query: SourceItem | null; results: readonly SourceItem[] };

const ROW_CAP = 300;

// ── grouping: a search, then its results ─────────────────────────────────────

type Group = { key: string; query: SourceItem | null; engine: string; tier: string; hits: SourceItem[] };
type Entry = { type: "group"; group: Group } | { type: "page"; item: SourceItem };

/**
 * Whether a result belongs under a search. Rows carry no link to the search that found them, so:
 * never a search that was not sent (outcome "capped": it has no results); else the same wording when
 * both carry one; else engines that agree (`mayBeResultOf`): a row that merely follows a search is not
 * its result when another source wrote it. The drawer asks the same question, so it never credits a
 * search with a row the list files elsewhere.
 */
export function filedUnder(result: SourceItem, search: SourceItem): boolean {
  if (search.outcome === "capped") return false;
  if (result.query && search.query) return result.query === search.query;
  return mayBeResultOf(result.engine, search.engine);
}

/**
 * A lane's rows (seq order) as entries. A result joins the search with the same wording, else the
 * latest search in the lane when it is filed under it (`filedUnder`); any other result (a register
 * or job-ad row, found without a query, or another source's row after a search) joins one group per
 * engine, placed where its first result arrived. A search that was not sent takes no result: it is
 * never the wording's search, and as the latest search it closes the one before it (a row after it is
 * not that earlier search's either).
 */
export function buildEntries(items: readonly SourceItem[]): Entry[] {
  const entries: Entry[] = [];
  const byWording = new Map<string, Group>();
  const byEngine = new Map<string, Group>();
  let latest: Group | null = null;
  for (const item of items) {
    if (item.kind === "fetch") {
      entries.push({ type: "page", item });
    } else if (item.kind === "query") {
      const group: Group = { key: `q${item.seq}`, query: item, engine: item.engine, tier: item.tier, hits: [] };
      entries.push({ type: "group", group });
      if (item.query && item.outcome !== "capped") byWording.set(item.query, group);
      latest = group;
    } else {
      let group: Group | null | undefined = item.query ? byWording.get(item.query) : undefined;
      if (!group && latest?.query && filedUnder(item, latest.query)) group = latest;
      if (!group) {
        group = byEngine.get(item.engine);
        if (!group) {
          group = { key: `g${item.seq}`, query: null, engine: item.engine, tier: item.tier, hits: [] };
          byEngine.set(item.engine, group);
          entries.push({ type: "group", group });
        }
      }
      group.hits.push(item);
    }
  }
  return entries;
}

// ── rows after the filters ───────────────────────────────────────────────────

type Row =
  | { type: "query"; key: string; group: Group; item: SourceItem }
  | { type: "label"; key: string; group: Group }
  | { type: "hit"; key: string; group: Group; item: SourceItem }
  | { type: "page"; key: string; item: SourceItem };

/**
 * The host of an engine address for display and filtering: never its path, and spelt as the row's
 * link prints it ("www." included), so a caption, a row's name and the text filter all say what the
 * visitor sees. An address with any other scheme (mailto:, javascript:, data:) has no host to show
 * and gives "": its text could be a person's e-mail address or a script, and is never printed.
 */
export function hostOf(url: string): string {
  const safe = safeHttpUrl(url);
  if (safe) return new URL(safe).hostname;
  return /^[a-z][a-z0-9+.-]*:/i.test(url.trim()) ? "" : domainOf(url);
}

function has(needle: string, ...fields: string[]): boolean {
  return fields.some((field) => field.toLowerCase().includes(needle));
}

/** The filter text against a row's site: as printed, or with a leading "www." dropped on both sides. */
function siteMatches(needle: string, url: string): boolean {
  const host = hostOf(url).toLowerCase();
  if (!host) return false;
  if (host.includes(needle)) return true;
  const bare = needle.replace(/^www\./, "");
  return bare !== "" && bare !== needle && host.replace(/^www\./, "").includes(bare);
}

function pageMatches(item: SourceItem, filters: SourceFilters, needle: string): boolean {
  if (!filters.kinds.fetch) return false;
  if (filters.outcome !== "all" && fetchOutcome(item.outcome).bucket !== filters.outcome) return false;
  return !needle || siteMatches(needle, item.url) || siteMatches(needle, item.meta.final_url ?? "") || has(needle, item.title);
}

/**
 * Searches and results carry no read/refused/failed outcome, so an outcome filter other than "all"
 * shows pages only. The text filter keeps a search whose wording matches (with all its results) or
 * any result whose site or title matches (with its search, for context).
 */
function rowsOf(entries: readonly Entry[], filters: SourceFilters): Row[] {
  const needle = filters.text.trim().toLowerCase();
  const rows: Row[] = [];
  for (const entry of entries) {
    if (entry.type === "page") {
      if (pageMatches(entry.item, filters, needle)) rows.push({ type: "page", key: `p${entry.item.seq}`, item: entry.item });
      continue;
    }
    if (filters.outcome !== "all") continue;
    const { group } = entry;
    const wordingMatches = !needle || (group.query !== null && has(needle, group.query.query));
    const hits = filters.kinds.hit
      ? group.hits.filter((hit) => wordingMatches || siteMatches(needle, hit.url) || has(needle, hit.title))
      : [];
    const showQuery = filters.kinds.query && group.query !== null && (wordingMatches || hits.length > 0);
    if (showQuery && group.query) rows.push({ type: "query", key: group.key, group, item: group.query });
    else if (hits.length && group.query === null && filters.kinds.query) rows.push({ type: "label", key: group.key, group });
    for (const hit of hits) rows.push({ type: "hit", key: `h${hit.seq}`, group, item: hit });
  }
  return rows;
}

// ── formatting ───────────────────────────────────────────────────────────────

/** "14:03:12" in the visitor's own clock, or "" for a timestamp that does not parse. */
export function clockTime(ts: string): string {
  const at = Date.parse(ts);
  if (Number.isNaN(at)) return "";
  return new Date(at).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23" });
}

function capitalise(text: string): string {
  return text ? text[0].toUpperCase() + text.slice(1) : text;
}

/** Items that arrive together draw a beat apart (0 to 120 ms); the delay is a function of the row, so it never changes. */
function markDelay(seq: number): number {
  return (seq % 5) * 30;
}

// ── styles ───────────────────────────────────────────────────────────────────

const ROW: CSSProperties = { position: "relative", borderBottom: "1px solid var(--color-hairline)", minWidth: 0 };

/** The whole row is the button; its content sits above it and lets clicks through, except on the link. */
const STRETCHED: CSSProperties = {
  position: "absolute",
  inset: 0,
  width: "100%",
  margin: 0,
  padding: 0,
  border: 0,
  borderRadius: 0,
  cursor: "pointer",
  outlineOffset: -3,
};

const CONTENT: CSSProperties = {
  position: "relative",
  pointerEvents: "none",
  display: "flex",
  flexWrap: "wrap",
  alignItems: "center",
  gap: "var(--space-1) var(--space-3)",
  // 44px rows: the source link inside is a 44px target and borrows the row's padding (`.op-src-link`)
  padding: "var(--space-1) var(--space-2)",
  minHeight: 44,
  minWidth: 0,
};

const MARK_SLOT: CSSProperties = { flex: "none", width: 16, display: "inline-flex", justifyContent: "center" };
const INDENT = "calc(var(--space-2) + 16px + var(--space-3))";

const UI_TEXT: CSSProperties = { fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", lineHeight: 1.4, color: "var(--color-text)" };
const NOTE_TEXT: CSSProperties = {
  fontFamily: "var(--font-sans)",
  fontSize: "var(--text-note)",
  lineHeight: 1.45,
  color: "var(--color-graphite)",
};
/** A URL or a query is real data: mono (DESIGN.md). */
const DATA_TEXT: CSSProperties = { fontFamily: DATA_FONT, fontSize: "14px", lineHeight: 1.4, overflowWrap: "anywhere", minWidth: 0 };

const LINK_THROUGH: CSSProperties = { ...DATA_TEXT, pointerEvents: "auto" };

// ── pieces ───────────────────────────────────────────────────────────────────

/** The site as its hostname, linked through ExternalLink (Ruling 34); an address that is not http(s) is plain text. */
export function Site({ url, style, row = false }: { url: string; style?: CSSProperties; /** In a source row: the link is a 44px target (`.op-src-link`). */ row?: boolean }) {
  const safe = safeHttpUrl(url);
  if (!safe) {
    const host = hostOf(url);
    if (host) return <span style={{ ...DATA_TEXT, ...style }}>{host}</span>;
    return <span style={{ ...NOTE_TEXT, ...style }}>{url.trim() ? "Not a web address" : "No address"}</span>;
  }
  return <ExternalLink href={safe} style={{ ...LINK_THROUGH, ...style }} {...(row ? { className: "op-src-link" } : {})} />;
}

function Time({ ts }: { ts: string }) {
  const clock = clockTime(ts);
  if (!clock) return null;
  return (
    <time dateTime={ts} style={{ ...NOTE_TEXT, flex: "none", marginLeft: "auto" }}>
      <Digits text={clock} />
    </time>
  );
}

/** A blank title says why it is blank, never a placeholder that hints at what was there. */
function Title({ item, now }: { item: SourceItem; now: number }) {
  if (!item.title) return <span style={NOTE_TEXT}>{HONESTY[blankReason(item, now)]}</span>;
  return (
    <span
      style={{
        ...NOTE_TEXT,
        color: "var(--color-ink-2)",
        flex: "1 1 14em",
        minWidth: 0,
        overflowWrap: "anywhere",
        display: "-webkit-box",
        WebkitLineClamp: 2,
        WebkitBoxOrient: "vertical",
        overflow: "hidden",
      }}
    >
      {item.title}
    </span>
  );
}

/** A search's wording, or why there is none: a person's search keeps none, the run's search-limit marker says so. */
function QueryWording({ item }: { item: SourceItem }) {
  if (item.meta.redacted) return <span style={{ ...NOTE_TEXT, flex: "1 1 14em" }}>{HONESTY.redacted}</span>;
  if (isSearchLimit(item)) return <span style={{ ...UI_TEXT, flex: "1 1 14em" }}>{SEARCH_LIMIT}</span>;
  if (!item.query) return <span style={{ ...NOTE_TEXT, flex: "1 1 14em" }}>The wording of this search isn&apos;t reported.</span>;
  return <span style={{ ...DATA_TEXT, flex: "1 1 14em", color: "var(--color-text)" }}>{item.query}</span>;
}

// ── the lane ─────────────────────────────────────────────────────────────────

/**
 * Memoised: the explorer keeps each lane's `items` array while its rows are unchanged, so a poll
 * that adds a row to one lane re-renders that lane only, not all nine mounted panels.
 */
export const SourceLane = memo(function SourceLane({
  items,
  filters,
  live,
  now,
  onOpen,
}: {
  /** This lane's rows, in seq order. */
  items: readonly SourceItem[];
  filters: SourceFilters;
  /**
   * While the run is live the list is a live proof: each row's mark draws as it arrives. A finished
   * or reopened run renders fully drawn and still (DESIGN.md, "The live scout").
   */
  live: boolean;
  /** When the rows were last read: dates a blank row as withheld or past the two-day window. */
  now: number;
  onOpen: (entry: DrawerEntry, from: HTMLElement) => void;
}) {
  const [cap, setCap] = useState(ROW_CAP);
  const entries = useMemo(() => buildEntries(items), [items]);
  const rows = useMemo(() => rowsOf(entries, filters), [entries, filters]);

  // "Show more" goes away once every row is shown: focus moves to the first row it revealed, never to the page
  const listRef = useRef<HTMLUListElement>(null);
  const revealedFrom = useRef<number | null>(null);
  useEffect(() => {
    const from = revealedFrom.current;
    if (from === null) return;
    revealedFrom.current = null;
    // a group heading has no button: the first revealed row that has one takes focus
    for (const li of Array.from(listRef.current?.children ?? []).slice(from)) {
      const button = li.querySelector("button");
      if (button) {
        button.focus();
        return;
      }
    }
  }, [cap]);

  if (items.length > 0 && rows.length === 0) {
    return <p style={{ ...NOTE_TEXT, margin: 0, padding: "var(--space-3) 0" }}>Nothing here matches these filters.</p>;
  }

  const open = (entry: DrawerEntry) => (e: MouseEvent<HTMLButtonElement>) => onOpen(entry, e.currentTarget);
  const shown = rows.slice(0, cap);

  return (
    <div style={{ display: "grid", gap: "var(--space-3)", minWidth: 0 }}>
      {/* live: marks draw as rows arrive (keys are seqs, so a row never replays); after the run, still */}
      <ul ref={listRef} role="list" data-proof={live ? "play" : undefined} style={{ listStyle: "none", margin: 0, padding: 0, borderTop: "1px solid var(--color-divider)", minWidth: 0 }}>
        {shown.map((row) => {
          if (row.type === "label") {
            return (
              <li key={row.key} style={ROW}>
                <div style={{ ...CONTENT, pointerEvents: "auto" }}>
                  <span style={MARK_SLOT} />
                  <span style={{ ...UI_TEXT, fontWeight: 600, flex: "1 1 12em", minWidth: 0 }}>{capitalise(engineLabel(row.group.engine))}</span>
                  {/* rows a lookup read straight from its source are records, as the lane's summary and the counts by source say */}
                  <span style={NOTE_TEXT}>{plural(row.group.hits.length, row.group.hits.some((hit) => LOOKUP_LANES.has(hit.lane)) ? "record" : "result")}</span>
                </div>
              </li>
            );
          }
          if (row.type === "query") {
            const capped = row.item.outcome === "capped";
            // the run's own marker is no search: its wording says the limit, and it has no status of its own
            const limit = isSearchLimit(row.item);
            const what = row.item.query && !row.item.meta.redacted ? `Details of the search “${row.item.query}”` : "Details of this search";
            // the row's status sits outside the button: its name carries it, so a screen reader hears it too
            const label = limit ? `Details of the search limit: ${SEARCH_LIMIT}` : `${what}: ${capped ? "not searched" : plural(row.group.hits.length, "result")}`;
            return (
              <li key={row.key} style={ROW}>
                <button type="button" className="row-hover" style={STRETCHED} aria-label={label} onClick={open({ item: row.item, query: null, results: row.group.hits })} />
                <div style={CONTENT}>
                  <span style={MARK_SLOT}>
                    <SourceMark kind={capped ? "failed" : "action"} delay={markDelay(row.item.seq)} />
                  </span>
                  <QueryWording item={row.item} />
                  {limit ? null : <span style={NOTE_TEXT}>{capped ? "Not searched" : plural(row.group.hits.length, "result")}</span>}
                  <Time ts={row.item.ts} />
                </div>
              </li>
            );
          }
          if (row.type === "hit") {
            const host = hostOf(row.item.url);
            return (
              <li key={row.key} style={ROW}>
                <button
                  type="button"
                  className="row-hover"
                  style={STRETCHED}
                  aria-label={host ? `Details of the result from ${host}` : "Details of this result"}
                  onClick={open({ item: row.item, query: row.group.query, results: [] })}
                />
                <div style={{ ...CONTENT, paddingLeft: INDENT }}>
                  <Site row url={row.item.url} style={{ flex: "0 1 auto" }} />
                  <Title item={row.item} now={now} />
                </div>
              </li>
            );
          }
          const outcome = fetchOutcome(row.item.outcome, row.item.meta.seam);
          const host = hostOf(row.item.url);
          return (
            <li key={row.key} style={ROW}>
              <button
                type="button"
                className="row-hover"
                style={STRETCHED}
                aria-label={`${host ? `Details of the page on ${host}` : "Details of this page"}: ${outcome.words}`}
                onClick={open({ item: row.item, query: null, results: [] })}
              />
              <div style={CONTENT}>
                <span style={MARK_SLOT}>
                  <SourceMark kind={outcome.bucket} delay={markDelay(row.item.seq)} />
                </span>
                <Site row url={row.item.url} style={{ flex: "1 1 12em" }} />
                <span style={{ ...NOTE_TEXT, color: toneColor(bucketTone(outcome.bucket)) }}>{outcome.words}</span>
                <Time ts={row.item.ts} />
              </div>
            </li>
          );
        })}
      </ul>
      {rows.length > shown.length ? (
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "0 var(--space-4)" }}>
          <button
            type="button"
            className={buttonClass("quiet")}
            onClick={() => {
              revealedFrom.current = shown.length;
              setCap((c) => c + ROW_CAP);
            }}
          >
            Show more
          </button>
          <span style={NOTE_TEXT}>
            Showing <Digits text={`${shown.length} of ${rows.length}`} />.
          </span>
        </div>
      ) : null}
      {capNote(rows)}
    </div>
  );
});

/**
 * Said once under a lane with searches marked "Not searched": those rows alone would read as silence.
 * The run's search-limit marker says it in its own words, so on its own it needs no note.
 */
function capNote(rows: readonly Row[]) {
  return rows.some((row) => row.type === "query" && row.item.outcome === "capped" && !isSearchLimit(row.item)) ? (
    <p style={{ ...NOTE_TEXT, margin: 0 }}>{CAPPED_SEARCH}</p>
  ) : null;
}
