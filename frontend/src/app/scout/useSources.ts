"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { getSources } from "./engineClient";
import {
  LANES,
  isLane,
  type FetchOutcome,
  type Lane,
  type ScoutId,
  type SourceItem,
  type SourceMeta,
  type SourceOutcome,
} from "./types";

/**
 * Every source row of one scout, read from `GET /api/public/runs/{token}/sources` a page at a time.
 *
 * - While the run is live the rows are re-read every 4 s from the last seq seen, skipped while the
 *   tab is hidden and caught up at once when it is shown again.
 * - When the run stops being live, one last drain reads until the cursor stops moving, so the list
 *   ends complete (`complete` says when it has); a transient failure there is retried with a backoff.
 * - A 429 (public reads are rate-limited per address) holds every read for its Retry-After.
 * - Any 404 means the scout is gone (every public 404 has one shape; the hook never asks why) and
 *   stops everything. A `not_public` answer is an engine not serving the scout: not connected.
 *
 * Rows are kept in a Map by seq, so a page read twice never doubles a row. Mount under the run's
 * `key`: the rows belong to one scout. Read it once per screen and hand the result to everything
 * that shows the rows (the explorer lists them, the process view counts them: `heldCounts`), so the
 * rate-limited feed is polled once. Call it once the run's state is known, or pass `live` true until
 * then: `live` false says the run has ended, and only a read after the end may call the list complete.
 */

export type SourcesError = "gone" | "not_configured" | "unavailable";

export type LaneCounts = Record<Lane, { query: number; hit: number; fetch: number }>;

export type Sources = {
  /** In seq order. */
  items: SourceItem[];
  /** Per lane and kind, counted from `items`: what the tabs say is exactly what the lists hold. */
  counts: LaneCounts;
  /**
   * The largest count per lane and kind the server has reported (its `counts`), zero before. With
   * `counts` it keeps a lane that had rows from being called unused when they did not load.
   */
  reported: LaneCounts;
  /**
   * True only once the run has ended and a read made after that ended because the cursor stopped
   * moving: every row is here. Never after an error, a 429 hold or an abort, and never while live.
   * Only then may a lane with no rows be called "Not used in this scout." (Ruling 8).
   */
  complete: boolean;
  /** Until the first read has answered. */
  loading: boolean;
  error: SourcesError | null;
  /** When the last read answered (ms since epoch), 0 before: the "now" that dates a row as old. */
  checkedAt: number;
  /** Read again after an `unavailable` error. */
  retry: () => void;
};

const POLL_MS = 4_000;
const PAGE_LIMIT = 200;
/** A server that keeps answering full pages is read in bursts of this many, then again on the next tick. */
const MAX_PAGES_PER_DRAIN = 50;
const RETRY_MIN_MS = 4_000;
const RETRY_MAX_MS = 60_000;
/** After the run has ended, a failing read is tried this many times before the page offers "Try again". */
const MAX_FINAL_RETRIES = 5;

// ── counts ───────────────────────────────────────────────────────────────────

export function emptyCounts(): LaneCounts {
  return Object.fromEntries(LANES.map((lane) => [lane, { query: 0, hit: 0, fetch: 0 }])) as LaneCounts;
}

export function countItems(items: readonly SourceItem[]): LaneCounts {
  const counts = emptyCounts();
  for (const item of items) counts[item.lane][item.kind] += 1;
  return counts;
}

export function laneTotal(counts: LaneCounts, lane: Lane): number {
  const c = counts[lane];
  return c.query + c.hit + c.fetch;
}

function copyCounts(counts: LaneCounts): LaneCounts {
  return Object.fromEntries(LANES.map((lane) => [lane, { ...counts[lane] }])) as LaneCounts;
}

/**
 * The rows the feed holds, per lane and kind: the larger of the rows loaded (`counts`) and the rows
 * the server reported (`reported`). For a figure that counts the rows without listing them (the
 * process view's source map and counts by source), so a lane's rows count as soon as the server
 * reports them, even before every page of them has loaded.
 */
export function heldCounts(counts: LaneCounts, reported: LaneCounts): LaneCounts {
  return Object.fromEntries(
    LANES.map((lane) => [
      lane,
      {
        query: Math.max(counts[lane].query, reported[lane].query),
        hit: Math.max(counts[lane].hit, reported[lane].hit),
        fetch: Math.max(counts[lane].fetch, reported[lane].fetch),
      },
    ]),
  ) as LaneCounts;
}

// ── one row, checked ─────────────────────────────────────────────────────────

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

const text = (value: unknown): string => (typeof value === "string" ? value : "");
const count = (value: unknown): number | undefined =>
  typeof value === "number" && Number.isFinite(value) && value >= 0 ? value : undefined;

const FETCH_OUTCOMES: readonly FetchOutcome[] = [
  "ok",
  "cache_hit",
  "blocked",
  "robots_refused",
  "gateway_refused",
  "too_large",
  "not_html",
  "timeout",
  "error",
];

function outcomeOf(kind: SourceItem["kind"], value: unknown): SourceOutcome {
  const raw = text(value);
  if (kind === "fetch") return FETCH_OUTCOMES.find((o) => o === raw) ?? (raw ? "error" : "");
  return raw === "capped" ? "capped" : "";
}

/** Only the meta keys the public view keeps and the explorer shows (Ruling 22); anything else is dropped. */
function metaOf(value: unknown): SourceMeta {
  if (!isRecord(value)) return {};
  const meta: SourceMeta = {};
  if (value.redacted === true) meta.redacted = true;
  if (value.cited === true) meta.cited = true;
  if (text(value.final_url)) meta.final_url = text(value.final_url);
  if (text(value.seam)) meta.seam = text(value.seam);
  if (text(value.published)) meta.published = text(value.published);
  if (text(value.subreddit)) meta.subreddit = text(value.subreddit);
  const score = typeof value.score === "number" && Number.isFinite(value.score) ? value.score : undefined;
  if (score !== undefined) meta.score = score;
  const comments = count(value.num_comments);
  if (comments !== undefined) meta.num_comments = comments;
  const created = count(value.created_utc);
  if (created !== undefined) meta.created_utc = created;
  return meta;
}

/**
 * A row as the explorer may render it, or null. The engine's serializer is trusted for content, not
 * for shape: a row with no safe seq, an unknown kind or a lane the explorer has no tab for is
 * dropped rather than crash the list, and every text field is a string.
 */
function cleanItem(raw: unknown): SourceItem | null {
  if (!isRecord(raw)) return null;
  const { seq, kind, lane } = raw;
  if (typeof seq !== "number" || !Number.isSafeInteger(seq) || seq < 0) return null;
  if (kind !== "query" && kind !== "hit" && kind !== "fetch") return null;
  if (!isLane(lane)) return null;
  return {
    seq,
    ts: text(raw.ts),
    kind,
    lane,
    engine: text(raw.engine),
    tier: text(raw.tier),
    query: text(raw.query),
    url: text(raw.url),
    title: text(raw.title),
    snippet: text(raw.snippet),
    outcome: outcomeOf(kind, raw.outcome),
    bytes: count(raw.bytes) ?? 0,
    meta: metaOf(raw.meta),
  };
}

const KINDS = ["query", "hit", "fetch"] as const;

/**
 * Raises `into` to the server's `counts` wherever they are higher; true when any count grew. The
 * maximum, not the latest: a page that answers with no counts (or with counts per page rather than
 * per run) never lowers what an earlier page reported.
 */
function raiseReported(into: LaneCounts, reported: unknown): boolean {
  if (!isRecord(reported)) return false;
  let grew = false;
  for (const lane of LANES) {
    const c = Object.hasOwn(reported, lane) ? reported[lane] : undefined;
    if (!isRecord(c)) continue;
    for (const kind of KINDS) {
      const n = count(c[kind]);
      if (n !== undefined && n > into[lane][kind]) {
        into[lane][kind] = n;
        grew = true;
      }
    }
  }
  return grew;
}

// ── the hook ─────────────────────────────────────────────────────────────────

type Snapshot = Omit<Sources, "retry">;

const INITIAL: Snapshot = {
  items: [],
  counts: emptyCounts(),
  reported: emptyCounts(),
  complete: false,
  loading: true,
  error: null,
  checkedAt: 0,
};

export function useSources(id: ScoutId, live: boolean): Sources {
  const [snapshot, setSnapshot] = useState<Snapshot>(INITIAL);
  const liveRef = useRef(live);
  const drainRef = useRef<() => void>(() => {});
  const retryRef = useRef<() => void>(() => {});
  const liveAgainRef = useRef<() => void>(() => {});

  useEffect(() => {
    liveRef.current = live;
  }, [live]);

  useEffect(() => {
    const rows = new Map<number, SourceItem>();
    const controller = new AbortController();
    let disposed = false;
    let stopped = false;
    let cursor = 0;
    let inFlight = false;
    let again = false;
    let held = false;
    let holdTimer: ReturnType<typeof setTimeout> | undefined;
    let retryTimer: ReturnType<typeof setTimeout> | undefined;
    let retryWait = RETRY_MIN_MS;
    let retries = 0;
    let error: SourcesError | null = null;
    let answered = false;
    let complete = false;
    const reported = emptyCounts();
    let reportedGrew = false;
    let shown: string | null = null;

    /** A quiet poll (no new row, nothing else changed) renders nothing. */
    const publish = (changed: boolean) => {
      if (disposed) return;
      const state = `${error}|${answered}|${complete}`;
      if (!changed && !reportedGrew && shown === state) return;
      shown = state;
      // the state as it is now, not as it is when React applies the update
      const status = { complete, loading: !answered, error, checkedAt: Date.now() };
      const grown = reportedGrew ? copyCounts(reported) : null;
      reportedGrew = false;
      setSnapshot((prev) => {
        const items = changed ? [...rows.values()].sort((a, b) => a.seq - b.seq) : prev.items;
        return { ...status, items, counts: changed ? countItems(items) : prev.counts, reported: grown ?? prev.reported };
      });
    };

    /** After the run has ended nothing else will ask again: a failed read schedules its own retry. */
    const retryLater = () => {
      clearTimeout(retryTimer);
      if (liveRef.current || retries >= MAX_FINAL_RETRIES) return;
      retries += 1;
      const wait = retryWait;
      retryWait = Math.min(RETRY_MAX_MS, retryWait * 2);
      retryTimer = setTimeout(() => void drain(), wait);
    };

    const drain = async (): Promise<void> => {
      if (disposed || stopped || held) return;
      if (inFlight) {
        again = true;
        return;
      }
      inFlight = true;
      let changed = false;
      let failed = false;
      let atEnd = false;
      try {
        for (let page = 0; page < MAX_PAGES_PER_DRAIN; page++) {
          // asked after the run had ended: only such a read can find the true end of the rows
          const afterRun = !liveRef.current;
          const res = await getSources(id, { after: cursor, limit: PAGE_LIMIT }, { signal: controller.signal });
          if (disposed) return;
          if (!res.ok) {
            if (res.code === "aborted") return;
            if (res.code === "not_configured" || res.code === "not_public") {
              stopped = true;
              error = "not_configured";
            } else if (res.status === 404) {
              stopped = true;
              error = "gone";
            } else if (res.status === 429) {
              // engineClient gives every 429 a Retry-After: nothing is read until it has passed
              held = true;
              clearTimeout(holdTimer);
              holdTimer = setTimeout(() => {
                held = false;
                void drain();
              }, (res.retryAfter ?? 0) * 1000);
            } else {
              failed = true;
              error = "unavailable";
            }
            break;
          }
          answered = true;
          if (error === "unavailable") error = null;
          retries = 0;
          retryWait = RETRY_MIN_MS;
          if (raiseReported(reported, res.data.counts)) reportedGrew = true;
          let last = cursor;
          for (const raw of res.data.items) {
            const item = cleanItem(raw);
            if (item === null) continue;
            if (!rows.has(item.seq)) changed = true;
            rows.set(item.seq, item);
            last = Math.max(last, item.seq);
          }
          const next = Math.max(cursor, last, Number.isSafeInteger(res.data.next_after) ? res.data.next_after : 0);
          const moved = next > cursor;
          cursor = next;
          // the end of the rows: the cursor stopped moving. While live, a short page is the end for
          // now (the next tick reads on); after the run, read until the cursor really stands still.
          if (!moved || res.data.items.length === 0) {
            atEnd = afterRun;
            break;
          }
          if (liveRef.current && res.data.items.length < PAGE_LIMIT) break;
          if (page === MAX_PAGES_PER_DRAIN - 1) again = true;
        }
      } finally {
        inFlight = false;
      }
      if (atEnd && !liveRef.current) complete = true;
      publish(changed);
      if (failed) retryLater();
      if (again && !stopped) {
        again = false;
        void drain();
      }
    };

    drainRef.current = () => void drain();
    // a run that is live again (a link opened before its state was known) may write more rows
    liveAgainRef.current = () => {
      if (!complete) return;
      complete = false;
      publish(false);
    };
    retryRef.current = () => {
      if (stopped || error !== "unavailable") return;
      retries = 0;
      retryWait = RETRY_MIN_MS;
      clearTimeout(retryTimer);
      void drain();
    };
    void drain();

    return () => {
      disposed = true;
      controller.abort();
      clearTimeout(holdTimer);
      clearTimeout(retryTimer);
      drainRef.current = () => {};
      retryRef.current = () => {};
      liveAgainRef.current = () => {};
    };
  }, [id]);

  // live: poll, paused in a hidden tab; the moment it stops being live, one last full drain
  const wasLive = useRef(live);
  useEffect(() => {
    if (!live) {
      if (wasLive.current) drainRef.current();
      wasLive.current = false;
      return;
    }
    wasLive.current = true;
    liveAgainRef.current();
    const readIfVisible = () => {
      if (!document.hidden) drainRef.current();
    };
    const timer = setInterval(readIfVisible, POLL_MS);
    document.addEventListener("visibilitychange", readIfVisible);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", readIfVisible);
    };
  }, [live]);

  const retry = useCallback(() => retryRef.current(), []);
  // the render in which the run turns live comes before the effect that withdraws `complete`
  return { ...snapshot, complete: snapshot.complete && !live, retry };
}
