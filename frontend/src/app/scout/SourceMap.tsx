import type { CSSProperties } from "react";

import { Tick } from "@/components/Proof";

import type { ScoutState } from "./scoutReducer";
import { LANES, LANE_LABEL, type Evidence, type Lane, type PublicRun, type SourceKind } from "./types";
import { VISUALLY_HIDDEN, plural } from "./ui";
import type { Drawing, Drawn, LaneDrawing, NodeKind } from "./useLaneMarks";
import { MAP_NODES } from "./useLaneMarks";
import { drawIn, useDrawnLive } from "./useLiveDrawing";

/**
 * Where the scout looked: one cluster per lane that turned up sources, its hub in the middle and a
 * node for each source around it, joined to the hub by a drawn stroke (DESIGN.md, "The live
 * scout"). A node is drawn when its source arrives: a thin graphite ring for a search result seen
 * but not opened, an ink square for a record a lookup read straight from its source (a register
 * entry, a job ad; the sources feed's rows count too, `withSourceRows`), an ink ring for a page
 * read, a red cut for a page refused. Blue appears only once
 * a source has checked a claim: when the run's results cite pages from a lane, the lane's caption
 * gets a pencil tick and the count. The nodes are a tally, placed by arrival on a sunflower spiral
 * (no randomness), not a picture of which page is which.
 *
 * Decorative for assistive tech: each cluster says its counts in a sentence.
 */

/** The golden angle: each node turns this far from the one before, so the spiral never lines up. */
const GOLDEN = Math.PI * (3 - Math.sqrt(5));
const CENTRE = 60;
const HUB_R = 3.4;
/** Distance of node i from the hub: clear of the hub, then growing with √i so the density is even. */
const FIRST_R = 10;
const SPREAD = 6.8;

const NODE: Record<NodeKind, { r: number; width: number; len: number }> = {
  result: { r: 2.1, width: 1, len: 14 },
  record: { r: 2, width: 1.3, len: 17 },
  read: { r: 2.7, width: 1.7, len: 18 },
  refused: { r: 2.4, width: 1.6, len: 7 },
};

/** The node's stroke waits for the join to reach it. */
const NODE_LAG_MS = 90;

function position(i: number): { x: number; y: number; d: number } {
  const d = FIRST_R + SPREAD * Math.sqrt(i);
  const angle = i * GOLDEN;
  return { x: CENTRE + d * Math.cos(angle), y: CENTRE + d * Math.sin(angle), d };
}

const round = (n: number) => Math.round(n * 10) / 10;

function Node({ node }: { node: Drawn<NodeKind> }) {
  const { x, y, d } = position(node.key);
  const shape = NODE[node.kind];
  // the join runs from the hub's edge to just short of the node
  const ux = (x - CENTRE) / d;
  const uy = (y - CENTRE) / d;
  const from = HUB_R + 0.8;
  const to = d - shape.r - 1.2;
  const join = `M${round(CENTRE + ux * from)} ${round(CENTRE + uy * from)}L${round(CENTRE + ux * to)} ${round(CENTRE + uy * to)}`;
  const timing = (delay: number, len: number) => ({ ["--mk-delay" as string]: `${delay}ms`, ["--mk-len" as string]: len }) as CSSProperties;
  return (
    <g data-proof={drawIn(node.live)}>
      <path
        className="mk-stroke"
        d={join}
        style={{ ...timing(node.delay, Math.ceil(to - from) + 1), stroke: "var(--color-text)", strokeOpacity: 0.4, strokeWidth: 0.6 }}
      />
      {node.kind === "record" ? (
        <path
          className="mk-stroke"
          data-kind="ink"
          d={`M${round(x - shape.r)} ${round(y - shape.r)}H${round(x + shape.r)}V${round(y + shape.r)}H${round(x - shape.r)}Z`}
          style={{ ...timing(node.delay + NODE_LAG_MS, shape.len), strokeWidth: shape.width }}
        />
      ) : node.kind === "refused" ? (
        <path
          className="mk-stroke"
          data-kind="cut"
          d={`M${round(x - shape.r)} ${round(y - shape.r)}L${round(x + shape.r)} ${round(y + shape.r)}M${round(x + shape.r)} ${round(y - shape.r)}L${round(x - shape.r)} ${round(y + shape.r)}`}
          style={{ ...timing(node.delay + NODE_LAG_MS, shape.len), strokeWidth: shape.width }}
        />
      ) : (
        <circle
          className="mk-stroke"
          data-kind={node.kind === "read" ? "ink" : undefined}
          cx={round(x)}
          cy={round(y)}
          r={shape.r}
          style={{
            ...timing(node.delay + NODE_LAG_MS, shape.len),
            strokeWidth: shape.width,
            ...(node.kind === "result" ? { stroke: "var(--color-graphite)" } : null),
          }}
        />
      )}
    </g>
  );
}

// ── which sources checked a claim ────────────────────────────────────────────

/**
 * The lane a cited source was read in, by its kind: a company's own pages in the websites lane,
 * press in the news, job posts in job ads, register records in the registers. Other kinds (search
 * results, directories, LinkedIn pages seen in search) were not read as pages, so they are not
 * counted on the map.
 */
const CITED_LANE: Partial<Record<SourceKind, Lane>> = {
  company_site: "website",
  press: "news",
  job_post: "job_ads",
  register: "registers",
};

/**
 * Distinct sources the run's results cite, by lane: every grounded evidence item (its quote was
 * found in the page it names) on a lead's company, criteria, signals and competitor views. From the
 * latest snapshot, so it grows as the leads land.
 */
export function citedByLane(run: PublicRun | null): Partial<Record<Lane, number>> {
  const urls: Partial<Record<Lane, Set<string>>> = {};
  const add = (items: unknown) => {
    for (const item of objects<Evidence>(items)) {
      const lane = item.grounded === true && Object.hasOwn(CITED_LANE, item.source_kind) ? CITED_LANE[item.source_kind] : undefined;
      if (lane && typeof item.url === "string" && item.url) (urls[lane] ??= new Set()).add(item.url);
    }
  };
  // publicRun (the reducer) checked the leads and their companies; the lists inside are read defensively
  for (const lead of run?.result?.leads ?? []) {
    add(lead.company.evidence);
    for (const part of [lead.criteria, lead.signals, lead.competitor_view]) for (const entry of objects<{ evidence?: unknown }>(part)) add(entry.evidence);
  }
  return Object.fromEntries(Object.entries(urls).map(([lane, set]) => [lane, set.size]));
}

/** The objects in a value the wire says is a list of objects; anything else is dropped. */
function objects<T>(value: unknown): T[] {
  return Array.isArray(value) ? (value.filter((entry) => typeof entry === "object" && entry !== null) as T[]) : [];
}

// ── the figure ───────────────────────────────────────────────────────────────

const CAPTION: CSSProperties = {
  fontFamily: "var(--font-sans)",
  fontSize: "var(--text-note)",
  lineHeight: 1.45,
  color: "var(--color-graphite)",
};

/** The cluster's counts in words: the text equivalent of its nodes. */
function said(lane: Lane, track: LaneDrawing, cited: number): string {
  const { hits, records, read, refused } = track.seen;
  const parts = [
    hits ? `${plural(hits, "search result")} seen` : "",
    records ? `${plural(records, "record")} looked up` : "",
    read ? plural(read, "page read", "pages read") : "",
    refused ? plural(refused, "page refused", "pages refused") : "",
  ].filter(Boolean);
  const last = parts.pop() ?? "";
  const counts = parts.length ? `${parts.join(", ")} and ${last}` : last;
  return `${LANE_LABEL[lane]}: ${counts}.${cited ? ` ${plural(cited, "source")} backed a claim in the results.` : ""}`;
}

function Cluster({ lane, track, cited, citedLive }: { lane: Lane; track: LaneDrawing; cited: number; citedLive: boolean }) {
  return (
    <li style={{ minWidth: 0, display: "grid", gap: "var(--space-1)", alignContent: "start" }}>
      <span aria-hidden="true" style={{ fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", fontWeight: 600, lineHeight: 1.35 }}>
        {LANE_LABEL[lane]}
      </span>
      <svg viewBox="0 0 120 120" aria-hidden="true" style={{ display: "block", width: "100%", maxWidth: 200, overflow: "visible" }}>
        {track.nodes.map((node) => (
          <Node key={node.key} node={node} />
        ))}
        <circle cx={CENTRE} cy={CENTRE} r={HUB_R} style={{ fill: "var(--color-text)" }} />
      </svg>
      <span aria-hidden="true" style={CAPTION}>
        {track.nodesMore ? (
          <span style={{ display: "block" }}>
            The first {MAP_NODES} shown, <span data-num>{track.nodesMore}</span> more counted
          </span>
        ) : null}
        {cited ? (
          <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
            <span data-proof={drawIn(citedLive)} style={{ display: "inline-flex" }}>
              <Tick kind="check" size={13} />
            </span>
            <span>
              <span data-num>{cited}</span> backed a claim
            </span>
          </span>
        ) : null}
      </span>
      <span style={VISUALLY_HIDDEN}>{said(lane, track, cited)}</span>
    </li>
  );
}

/** What each node means, in the checker's voice. Decorative: every cluster says its counts in words. */
function Legend() {
  const item: CSSProperties = { display: "inline-flex", alignItems: "center", gap: 6, ...CAPTION };
  const glyph = (kind: NodeKind) => (
    <svg width={12} height={12} viewBox="0 0 12 12" style={{ flex: "none", overflow: "visible" }}>
      {kind === "refused" ? (
        <path d="M3.6 3.6L8.4 8.4M8.4 3.6L3.6 8.4" style={{ fill: "none", stroke: "var(--color-cut)", strokeWidth: 1.6, strokeLinecap: "round" }} />
      ) : kind === "record" ? (
        <path d="M3.6 3.6H8.4V8.4H3.6Z" style={{ fill: "none", stroke: "var(--color-text)", strokeWidth: NODE.record.width }} />
      ) : (
        <circle
          cx={6}
          cy={6}
          r={NODE[kind].r + 0.6}
          style={{ fill: "none", stroke: kind === "read" ? "var(--color-text)" : "var(--color-graphite)", strokeWidth: NODE[kind].width }}
        />
      )}
    </svg>
  );
  return (
    <p aria-hidden="true" style={{ margin: 0, display: "flex", flexWrap: "wrap", gap: "var(--space-1) var(--space-4)" }}>
      <span style={item}>{glyph("result")}Search result, not opened</span>
      <span style={item}>{glyph("record")}Record looked up</span>
      <span style={item}>{glyph("read")}Page read</span>
      <span style={item}>{glyph("refused")}Page refused</span>
      <span style={item}>
        <Tick kind="check" size={12} />
        Backed a claim
      </span>
    </p>
  );
}

/**
 * The map for the state shown. `drawing` comes from `useLaneMarks`; `live` says whether a pencil
 * tick that appears now draws in.
 */
export function SourceMap({ state, drawing, live }: { state: ScoutState; drawing: Drawing; live: boolean }) {
  const lanes = LANES.filter((lane) => drawing.lanes[lane].nodes.length > 0);
  const cited = citedByLane(state.run);
  const citedLive = useDrawnLive(
    lanes.filter((lane) => (cited[lane] ?? 0) > 0).map((lane) => `cited:${lane}`),
    live,
  );
  const settled = state.phase === "done" || state.phase === "failed";
  if (!lanes.length)
    return (
      <p className="hint" style={{ margin: 0 }}>
        {settled ? "The scout turned up no search results, records or pages." : "Sources appear here as the scout finds and reads them."}
      </p>
    );
  return (
    <div style={{ display: "grid", gap: "var(--space-3)", minWidth: 0 }}>
      <Legend />
      <ul
        role="list"
        style={{
          listStyle: "none",
          margin: 0,
          padding: 0,
          display: "grid",
          gridTemplateColumns: "repeat(auto-fill, minmax(min(7rem, 100%), 1fr))",
          gap: "var(--space-4)",
        }}
      >
        {lanes.map((lane) => (
          <Cluster key={lane} lane={lane} track={drawing.lanes[lane]} cited={cited[lane] ?? 0} citedLive={citedLive.has(`cited:${lane}`)} />
        ))}
      </ul>
    </div>
  );
}
