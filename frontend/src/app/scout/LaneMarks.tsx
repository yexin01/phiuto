import type { CSSProperties, ReactNode } from "react";

import { Tick } from "@/components/Proof";

import { HONESTY, SourceMark } from "./HonestyLabel";
import { laneRecords, type ScoutState } from "./scoutReducer";
import { shownLanes } from "./lanes";
import { LANE_LABEL, type Lane } from "./types";
import { VISUALLY_HIDDEN, plural } from "./ui";
import type { Drawing, Drawn, TraceKind } from "./useLaneMarks";
import { drawIn } from "./useLiveDrawing";

/**
 * Each lane's trace: one ruled row per lane, one mark per thing the scout did there, left to right
 * in the order they arrived (`useLaneMarks`). A mark that arrives while the view is live draws in on
 * insertion; everything else is shown drawn, and under reduced motion every mark simply is there.
 *
 * The palette law (DESIGN.md): an ink tick for an action that read something — a page read, a
 * lookup made (a study reads its records straight from the source); the dotted graphite ring for
 * what was not read — a search, whose results are links left unopened (in every lane: register and
 * job-ad lookups arrive as studies, not searches), and a page that could not be loaded; a red cut for
 * a page refused. Blue is not used here: nothing in a trace has checked a claim yet (the source map
 * says which sources did). The marks are decoration for sighted readers: each row says its counts in
 * a sentence.
 */

const NOTE_TEXT: CSSProperties = {
  fontFamily: "var(--font-sans)",
  fontSize: "var(--text-note)",
  lineHeight: 1.45,
  color: "var(--color-graphite)",
};

/**
 * The lane's honesty note (the frontend contract's exact copy). Reddit's says how the study read
 * it: the run's result says so once it exists; before that the lane's own record does — the search
 * fallback runs searches in the Reddit lane, the official API only reports its study.
 */
function laneNote(lane: Lane, state: ScoutState): string | null {
  if (lane === "linkedin") return HONESTY.linkedin;
  if (lane === "hackernews") return HONESTY.hackernews;
  if (lane !== "reddit") return null;
  const source = state.run?.result?.studies?.reddit?.source;
  if (source === "api") return HONESTY.redditApi;
  if (source === "search") return HONESTY.redditSearch;
  const l = state.lanes.reddit;
  if (l.queries > 0) return HONESTY.redditSearch;
  return l.active ? HONESTY.redditApi : null;
}

const MARK_SIZE = 12;

function Glyph({ kind, delay }: { kind: TraceKind; delay: number }) {
  switch (kind) {
    case "refused":
      return <Tick kind="cut" size={MARK_SIZE} delay={delay} />;
    case "unread":
    case "search":
      return <SourceMark kind="failed" size={MARK_SIZE} delay={delay} />;
    default:
      return <Tick kind="ink" size={MARK_SIZE} delay={delay} />;
  }
}

/** Joins "a", "a and b", "a, b and c", ending in a full stop. */
function sentence(parts: string[]): string {
  const last = parts.pop();
  return `${parts.length ? `${parts.join(", ")} and ${last}` : last}.`;
}

/** A lane's lookups and the records they read, in words: "1 lookup with 40 records", or the records alone. */
function lookedUp(studies: number, records: number): string {
  if (!studies) return records ? plural(records, "record") : "";
  return `${plural(studies, "lookup")}${records ? ` with ${plural(records, "record")}` : ""}`;
}

/** The lane's counts in words: the text equivalent of its trace, and its visible line when no mark is drawn. */
export function laneSaid(lane: Lane, state: ScoutState): string {
  const l = state.lanes[lane];
  const read = l.fetch.ok + l.fetch.cache_hit;
  const refused = l.fetch.blocked + l.fetch.refused;
  const parts = [
    l.queries ? `${plural(l.queries, "search", "searches")}${l.hits ? ` with ${plural(l.hits, "result")}` : ", no results"}` : "",
    lookedUp(l.studies, laneRecords(l)),
    read ? plural(read, "page read", "pages read") : "",
    refused ? plural(refused, "page refused", "pages refused") : "",
    l.fetch.failed ? plural(l.fetch.failed, "page that couldn't be read", "pages that couldn't be read") : "",
  ].filter(Boolean);
  // unreachable for an active lane (the reducer and the sources feed make a lane active only with a count): a net
  if (!parts.length) return "Used in this scout.";
  const text = sentence(parts);
  return text.charAt(0).toUpperCase() + text.slice(1);
}

function Row({ lane, state, drawing, settled, reading }: { lane: Lane; state: ScoutState; drawing: Drawing; settled: boolean; reading: boolean }) {
  const l = state.lanes[lane];
  const track = drawing.lanes[lane];
  const note = laneNote(lane, state);
  // a lane that did nothing was not used, never "nothing found" (ledger Ruling 8); while the scout
  // runs it may still be used, so it is "not used yet"
  const unused = settled ? HONESTY.unused : "Not used yet.";
  const words = l.active ? laneSaid(lane, state) : unused;
  let marks: ReactNode;
  // a lane with nothing drawn (only the sources feed counted its records) says its counts instead
  if (!l.active || !track.trace.length) marks = <span style={NOTE_TEXT}>{words}</span>;
  else
    marks = (
      <>
        {track.trace.map((mark: Drawn<TraceKind>) => (
          <span key={mark.key} data-proof={drawIn(mark.live)} style={{ display: "inline-flex" }}>
            <Glyph kind={mark.kind} delay={mark.delay} />
          </span>
        ))}
        {track.traceMore ? (
          <span style={{ ...NOTE_TEXT, marginLeft: "var(--space-1)" }}>
            <span data-num>+{track.traceMore}</span> more
          </span>
        ) : null}
      </>
    );
  return (
    <li
      className="lane-row"
      data-reading={reading ? "true" : undefined}
      data-stack-sm
      style={{
        display: "grid",
        gridTemplateColumns: "minmax(0, 9rem) minmax(0, 1fr)",
        gap: "var(--space-1) var(--space-4)",
        alignItems: "start",
        padding: "var(--space-3) 0",
        borderBottom: "1px solid var(--color-hairline)",
      }}
    >
      <div style={{ minWidth: 0 }}>
        <span
          style={{
            display: "block",
            fontFamily: "var(--font-sans)",
            fontSize: "var(--text-ui)",
            fontWeight: 600,
            lineHeight: 1.35,
            color: l.active ? "var(--color-text)" : "var(--color-graphite)",
          }}
        >
          {LANE_LABEL[lane]}
        </span>
        {note ? (
          <p className="hint" style={{ margin: "2px 0 0" }}>
            {note}
          </p>
        ) : null}
      </div>
      <div style={{ minWidth: 0 }}>
        <div aria-hidden="true" style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 2, minHeight: 20 }}>
          {marks}
        </div>
        <span style={VISUALLY_HIDDEN}>{words}</span>
      </div>
    </li>
  );
}

/** What each mark means, in the checker's voice. Decorative: every row says its counts in words. */
function Legend() {
  const item: CSSProperties = { display: "inline-flex", alignItems: "center", gap: 6, ...NOTE_TEXT };
  return (
    <p aria-hidden="true" style={{ margin: "0 0 var(--space-2)", display: "flex", flexWrap: "wrap", gap: "var(--space-1) var(--space-4)" }}>
      <span style={item}>
        <Tick kind="ink" size={MARK_SIZE} />
        Page read, or a lookup made
      </span>
      <span style={item}>
        <SourceMark kind="failed" size={MARK_SIZE} />
        A search (results not opened), or a page that couldn&apos;t be read
      </span>
      <span style={item}>
        <Tick kind="cut" size={MARK_SIZE} />
        Page refused
      </span>
    </p>
  );
}

export function LaneMarks({ state, drawing, settled, recent = [] }: { state: ScoutState; drawing: Drawing; settled: boolean; recent?: readonly Lane[] }) {
  return (
    <div style={{ minWidth: 0 }}>
      <Legend />
      <ul role="list" style={{ listStyle: "none", margin: 0, padding: 0, borderTop: "1px solid var(--color-divider)" }}>
        {shownLanes((lane) => state.lanes[lane].active).map((lane) => (
          <Row key={lane} lane={lane} state={state} drawing={drawing} settled={settled} reading={!settled && recent.includes(lane)} />
        ))}
      </ul>
    </div>
  );
}
