import type { CSSProperties } from "react";

import { countersOf, laneRecords, lookupsUnplaced, type ScoutState } from "./scoutReducer";
import { shownLanes } from "./lanes";
import { LANES, LANE_LABEL, type FetchTotals } from "./types";
import { VISUALLY_HIDDEN, formatCount } from "./ui";

/**
 * The run's counts by lane as a ruled proof table (`.proof-table`, a real `<table>`, so its roles
 * are native), with the run's totals under them. Every figure is one the run produced: "search
 * results" are what searches returned, "records" what lookups read straight from their source (a
 * register entry, a job ad: `laneRecords`, the sources feed's rows included), never counted twice.
 * Only lanes that did something get a row — a row of zeros would read as "found nothing" — and the
 * rest are named once below. Red only where a page was actually refused.
 */

const CELL: CSSProperties = { padding: "8px 10px" };
const HEAD: CSSProperties = { ...CELL, whiteSpace: "normal", verticalAlign: "bottom" };
const ROW_HEAD: CSSProperties = {
  ...CELL,
  fontSize: "inherit",
  fontWeight: 550,
  color: "var(--color-text)",
  borderBottom: "1px solid var(--color-hairline)",
};
/** The totals row sits under a divider, the way a sum is ruled off. */
const TOTAL_RULE: CSSProperties = { borderTop: "1px solid var(--color-divider)", fontWeight: 650 };

const COLUMNS = ["Searches", "Search results", "Lookups", "Records", "Pages read", "Pages refused", "Couldn't be read"] as const;

function read(f: FetchTotals): number {
  return f.ok + f.cache_hit;
}

function refused(f: FetchTotals): number {
  return f.blocked + f.refused;
}

/** A count in its own cell, so its figures are tabular (globals.css: never on running text). */
function Count({ n, cut = false, style }: { n: number; cut?: boolean; style?: CSSProperties }) {
  return (
    <td data-num style={{ ...CELL, textAlign: "right", color: cut && n > 0 ? "var(--color-cut)" : "var(--color-text)", ...style }}>
      {formatCount(n)}
    </td>
  );
}

/**
 * `state`: the scout's state with the sources feed merged in (`withSourceRows`), so a lookup lane's
 * records count every row the feed holds for it.
 */
export function LaneMeters({ state, settled }: { state: ScoutState; settled: boolean }) {
  const used = LANES.filter((lane) => state.lanes[lane].active);
  const unused = shownLanes(() => false).filter((lane) => !state.lanes[lane].active);
  const total = countersOf(state);
  // the rows then add up to less than the total: a study named a lane this page does not know
  const partial = lookupsUnplaced(state) > 0;
  if (!used.length)
    return (
      <p className="hint" style={{ margin: 0 }}>
        {settled ? "The scout used no sources." : "Counts appear here as the scout searches and reads."}
      </p>
    );
  return (
    <div style={{ display: "grid", gap: "var(--space-2)", minWidth: 0 }}>
      <div data-scroll-x tabIndex={0} role="region" aria-label="Counts by source" style={{ minWidth: 0 }}>
        <table className="proof-table" style={{ fontSize: "var(--text-note)" }}>
          <caption style={VISUALLY_HIDDEN}>Counts by source</caption>
          <thead>
            <tr>
              <th scope="col" style={HEAD}>
                Source
              </th>
              {COLUMNS.map((label) => (
                <th key={label} scope="col" style={{ ...HEAD, textAlign: "right" }}>
                  {label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {used.map((lane) => {
              const l = state.lanes[lane];
              return (
                <tr key={lane}>
                  <th scope="row" style={ROW_HEAD}>
                    {LANE_LABEL[lane]}
                  </th>
                  <Count n={l.queries} />
                  <Count n={l.hits} />
                  <Count n={l.studies} />
                  <Count n={laneRecords(l)} />
                  <Count n={read(l.fetch)} />
                  <Count n={refused(l.fetch)} cut />
                  <Count n={l.fetch.failed} />
                </tr>
              );
            })}
            <tr>
              <th scope="row" style={{ ...ROW_HEAD, ...TOTAL_RULE }}>
                All sources
              </th>
              <Count n={total.queries} style={TOTAL_RULE} />
              <Count n={total.hits} style={TOTAL_RULE} />
              <Count n={total.studies} style={TOTAL_RULE} />
              <Count n={total.records} style={TOTAL_RULE} />
              <Count n={read(total.fetch)} style={TOTAL_RULE} />
              <Count n={refused(total.fetch)} cut style={TOTAL_RULE} />
              <Count n={total.fetch.failed} style={TOTAL_RULE} />
            </tr>
          </tbody>
        </table>
      </div>
      {partial ? (
        <p className="hint" style={{ margin: 0 }}>
          Some lookups could not be placed by source; the total is complete.
        </p>
      ) : null}
      {unused.length ? (
        <p className="hint" style={{ margin: 0 }}>
          {settled ? "Not used in this scout" : "Not used yet"}: {unused.map((lane) => LANE_LABEL[lane]).join(", ")}.
        </p>
      ) : null}
    </div>
  );
}
