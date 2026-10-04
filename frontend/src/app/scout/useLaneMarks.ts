import { useState } from "react";

import { laneRecords, type LaneState, type ScoutState } from "./scoutReducer";
import { LANES, type Lane } from "./types";

/**
 * The process view's marks, derived from the GROWTH of the reducer's per-lane counters between
 * successive states, never from events directly (DESIGN.md, "The live scout": each real event
 * draws one mark). The counters already ignore a replayed seq and hold cumulative fetch totals
 * (scoutReducer.ts), and each count here keeps a high-water mark, so a reconnect, a reload's replay,
 * a snapshot or a read of the sources feed cannot draw anything twice: a mark exists because a
 * count went past every value it had before.
 *
 * Two figures are made from the same growth:
 * - a lane's TRACE, one mark per thing the scout did there: a search, a lookup (a study: a register,
 *   the job-ads service, Reddit…), a page read, a page that could not be read, a page refused;
 * - the SOURCE MAP, one node per source the lane turned up: a search result seen, a record a lookup
 *   read straight from its source (a register entry, a job ad: `laneRecords`, the sources feed's rows
 *   included), a page read, a page refused.
 *
 * Each mark remembers whether it arrived while the view was live (`useDrawNow`): only those draw
 * in; the rest are shown drawn.
 */

export type TraceKind = "search" | "lookup" | "read" | "unread" | "refused";
export type NodeKind = "result" | "record" | "read" | "refused";

export type Drawn<K extends string> = {
  /** The mark's place in its lane, from 0: stable, so a drawn mark never draws again. */
  key: number;
  kind: K;
  /** When its stroke starts after insertion, in ms: a batch is staggered over 0 to 120 ms. */
  delay: number;
  /** It arrived while the view was live, so it draws in; otherwise it is shown drawn. */
  live: boolean;
};

/** The counts marks were made for, as high-water marks. */
export type Seen = { queries: number; hits: number; lookups: number; records: number; read: number; unread: number; refused: number };

export type LaneDrawing = {
  seen: Seen;
  /** In the order they arrived; at most TRACE_MARKS. */
  trace: Drawn<TraceKind>[];
  /** Counted beyond the cap, not drawn. */
  traceMore: number;
  /** At most MAP_NODES. */
  nodes: Drawn<NodeKind>[];
  nodesMore: number;
  /**
   * The ledger seq of the state in which this lane's counts last grew, when that growth was news
   * (the view was live); 0 = never, or the growth was history (at mount, or a replay before the view
   * caught up).
   */
  grewAt: number;
};

export type Drawing = { lanes: Record<Lane, LaneDrawing> };

/** Drawn marks per lane's trace; the rest are counted as "+N more". */
export const TRACE_MARKS = 60;
/** Drawn nodes per lane on the source map. */
export const MAP_NODES = 48;

/** A batch that lands in one state is spread over at most this long, one mark after another. */
const BATCH_SPREAD_MS = 120;
const BATCH_STEP_MS = 24;

/** A lane is "in use now" when it did something within this many ledger events of the latest. */
const RECENT_EVENTS = 12;

const NO_COUNTS: Seen = { queries: 0, hits: 0, lookups: 0, records: 0, read: 0, unread: 0, refused: 0 };

function emptyLane(): LaneDrawing {
  return { seen: NO_COUNTS, trace: [], traceMore: 0, nodes: [], nodesMore: 0, grewAt: 0 };
}

function emptyDrawing(): Drawing {
  return { lanes: Object.fromEntries(LANES.map((lane) => [lane, emptyLane()])) as Record<Lane, LaneDrawing> };
}

/** Appends one lane's growth to a list of marks, up to `cap`, staggered when several land together. */
function append<K extends string>(
  marks: Drawn<K>[],
  more: number,
  grown: readonly [K, number][],
  cap: number,
  live: boolean,
): { marks: Drawn<K>[]; more: number } {
  const total = grown.reduce((sum, [, n]) => sum + n, 0);
  if (!total) return { marks, more };
  const room = Math.max(0, cap - marks.length);
  const kinds: K[] = [];
  for (const [kind, n] of grown) for (let i = 0; i < n && kinds.length < room; i++) kinds.push(kind);
  const step = live && kinds.length > 1 ? Math.min(BATCH_STEP_MS, BATCH_SPREAD_MS / (kinds.length - 1)) : 0;
  const start = marks.length;
  return {
    marks: [...marks, ...kinds.map((kind, i) => ({ key: start + i, kind, delay: Math.round(i * step), live }))],
    more: more + total - kinds.length,
  };
}

/** `grewAt`: what the lane's `grewAt` becomes if its counts grew. */
function advanceLane(track: LaneDrawing, state: LaneState, grewAt: number, live: boolean): LaneDrawing {
  const now: Seen = {
    queries: state.queries,
    hits: state.hits,
    lookups: state.studies,
    records: laneRecords(state),
    read: state.fetch.ok + state.fetch.cache_hit,
    unread: state.fetch.failed,
    refused: state.fetch.blocked + state.fetch.refused,
  };
  const grow = (key: keyof Seen) => Math.max(0, now[key] - track.seen[key]);
  if (!(Object.keys(now) as (keyof Seen)[]).some((key) => grow(key) > 0)) return track;
  const trace = append<TraceKind>(
    track.trace,
    track.traceMore,
    [
      ["search", grow("queries")],
      ["lookup", grow("lookups")],
      ["read", grow("read")],
      ["unread", grow("unread")],
      ["refused", grow("refused")],
    ],
    TRACE_MARKS,
    live,
  );
  const nodes = append<NodeKind>(
    track.nodes,
    track.nodesMore,
    [
      ["result", grow("hits")],
      ["record", grow("records")],
      ["read", grow("read")],
      ["refused", grow("refused")],
    ],
    MAP_NODES,
    live,
  );
  const seen = Object.fromEntries((Object.keys(now) as (keyof Seen)[]).map((key) => [key, Math.max(track.seen[key], now[key])])) as Seen;
  return { seen, trace: trace.marks, traceMore: trace.more, nodes: nodes.marks, nodesMore: nodes.more, grewAt };
}

/**
 * `live`: this growth is news, seen as it happened. Its marks draw in, and a lane that grew is marked
 * with the state's seq, so `recentLanes` can call it busy. History is neither: the state a view mounts
 * on, and the replay a reopened page receives AFTER mounting (useScoutRun dispatches STARTED, then the
 * snapshot, then the ledger from its first event), which arrives before the view has caught up.
 */
function advance(drawing: Drawing, state: ScoutState, live: boolean): Drawing {
  const grewAt = live ? state.lastSeq : 0;
  let lanes = drawing.lanes;
  for (const lane of LANES) {
    const track = advanceLane(drawing.lanes[lane], state.lanes[lane], grewAt, live);
    if (track !== drawing.lanes[lane]) lanes = { ...lanes, [lane]: track };
  }
  return lanes === drawing.lanes ? drawing : { lanes };
}

/**
 * The marks for the state shown. Remembers what it has drawn across renders (React's "adjust state
 * when a prop changes" pattern), so give it the state that is on screen: a paused view passes its
 * frozen state, and the growth lands as one batch on resume. `live`: whether what arrives now is news
 * (`useDrawNow`): its marks draw in and its lanes are in use now. Everything present at mount, and
 * every growth while not live, is shown drawn and says nothing about what the scout is doing now.
 * Mount under the run's `key`: its memory belongs to one run.
 */
export function useLaneMarks(state: ScoutState, live: boolean): Drawing {
  const [memo, setMemo] = useState(() => ({ lanes: state.lanes, drawing: advance(emptyDrawing(), state, false) }));
  if (memo.lanes === state.lanes) return memo.drawing;
  const drawing = advance(memo.drawing, state, live);
  setMemo({ lanes: state.lanes, drawing });
  return drawing;
}

/**
 * The lanes in use right now, in display order: their counts grew as news (`grewAt`), or a search
 * or a study was reported in them, within the last few ledger events. Every lane with any fetch
 * history is touched by each (cumulative) `fetch` event, so `LaneState.lastSeq` alone would call them
 * all busy; and the history a late view mounts on, or receives as a replay, is not "now".
 */
export function recentLanes(state: ScoutState, drawing: Drawing): Lane[] {
  const since = state.lastSeq - RECENT_EVENTS;
  const reported = new Set<Lane>();
  for (const line of state.ticker) if (line.lane !== undefined && line.seq > since) reported.add(line.lane);
  return LANES.filter((lane) => (drawing.lanes[lane].grewAt > 0 && drawing.lanes[lane].grewAt > since) || reported.has(lane));
}
