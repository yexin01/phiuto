"use client";

import { useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from "react";

import { Stamp } from "@/components/Proof";

import { LaneMarks } from "./LaneMarks";
import { LaneMeters } from "./LaneMeters";
import { PipelineTrace } from "./PipelineTrace";
import { RunFeed } from "./RunFeed";
import { TICKER_MAX, countersOf, withSourceRows, type ScoutState, type SourceRows } from "./scoutReducer";
import { SourceMap } from "./SourceMap";
import { MICRO, buttonClass, formatCount, plural } from "./ui";
import { recentLanes, useLaneMarks } from "./useLaneMarks";
import { drawIn, useCaughtUp, useDrawNow, useDrawnLive } from "./useLiveDrawing";

/**
 * The live process view: Phiuto checking the web while the visitor watches (DESIGN.md, "The live
 * scout"). A `.sheet` for the run screen's `.board`: the pipeline of stages and steps, the run's
 * counts, then where the scout looked (the source map), what it did step by step (the feed), each
 * lane's trace and the counts by lane.
 *
 * Every mark comes from the reducer's state, which comes from the engine's ledger: no timer and no
 * randomness makes one, and no number is shown that the run did not produce. While the run is live
 * and the view has caught up with the engine (`useCaughtUp`), each new mark draws in once, on
 * insertion, in every part of the figure alike (`useDrawNow`); a finished or reopened run, the
 * history a reopened page receives and a run that ended behind a pause are shown fully drawn and
 * still; under reduced motion everything is drawn and the counts simply change. When this view
 * watched the run finish, a stamp lands once.
 *
 * One control, "Pause the scout's feed", freezes the whole figure (WCAG 2.2.2): the feed, the marks,
 * the pipeline and the counts all change by themselves beside the rest of the page. While paused
 * the view shows the state as it was; on play the growth lands as one batch.
 *
 * `rows`: the sources feed's result rows per lane (the run screen reads the feed once for the whole
 * board), merged into the state (`withSourceRows`) so every register entry and job ad the feed holds
 * reaches the source map and the counts, not only a ticker line (F2 review I-2).
 */

const H2: CSSProperties = {
  fontSize: "var(--text-h3)",
  fontWeight: 520,
  lineHeight: 1.18,
  margin: 0,
};

const H3: CSSProperties = {
  fontSize: "var(--text-body)",
  lineHeight: 1.3,
  margin: "0 0 var(--space-3)",
};

function Part({ title, children }: { title: string; children: ReactNode }) {
  const id = useId();
  return (
    <section aria-labelledby={id} style={{ minWidth: 0 }}>
      <h3 id={id} style={H3}>
        {title}
      </h3>
      {children}
    </section>
  );
}

/** The run's totals: they step to each new value in tabular figures, never roll or count up by themselves. */
function Counters({ state }: { state: ScoutState }) {
  const c = countersOf(state);
  const refused = c.fetch.blocked + c.fetch.refused;
  const sought = state.run?.goal?.n_leads;
  const items: { label: string; value: number; cut?: boolean }[] = [
    { label: "Searches", value: c.queries },
    { label: "Search results", value: c.hits },
    { label: "Lookups", value: c.studies },
    { label: "Records", value: c.records },
    { label: "Pages read", value: c.fetch.ok + c.fetch.cache_hit },
    { label: "Pages refused", value: refused, cut: refused > 0 },
    {
      label: typeof sought === "number" && Number.isInteger(sought) && sought > 0 ? `Companies that fit, of ${sought} sought` : "Companies that fit",
      value: c.leads,
    },
  ];
  return (
    <dl
      style={{
        margin: 0,
        display: "grid",
        gridTemplateColumns: "repeat(auto-fit, minmax(min(6.5rem, 100%), 1fr))",
        gap: "var(--space-4)",
        paddingTop: "var(--space-4)",
        borderTop: "1px solid var(--color-hairline)",
      }}
    >
      {items.map((item) => (
        <div key={item.label} style={{ minWidth: 0, display: "flex", flexDirection: "column-reverse", justifyContent: "flex-end", gap: 6 }}>
          <dt style={MICRO}>{item.label}</dt>
          <dd
            data-num
            style={{
              margin: 0,
              fontFamily: "var(--font-sans)",
              fontSize: "clamp(22px, 2.2vw, 28px)",
              fontWeight: 600,
              lineHeight: 1.1,
              color: item.cut ? "var(--color-cut)" : "var(--color-text)",
            }}
          >
            {formatCount(item.value)}
          </dd>
        </div>
      ))}
    </dl>
  );
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** The day the scout finished, as the stamp dates it: its `done` line, else the run's last update. */
function finishedOn(state: ScoutState): string {
  const done = [...state.ticker].reverse().find((line) => line.kind === "done");
  const at = new Date(done?.ts ?? state.run?.updated_at ?? "");
  return Number.isNaN(at.getTime()) ? "" : `${at.getDate()} ${MONTHS[at.getMonth()]} ${at.getFullYear()}`;
}

export function ProcessView({
  state: engine,
  rows = null,
  focusOnOpen = false,
}: {
  state: ScoutState;
  rows?: SourceRows | null;
  /** Opened by a press: the figure's heading takes the focus once it is there. */
  focusOnOpen?: boolean;
}) {
  const headingId = useId();
  // the same object while neither feed moved, so the marks see growth only
  const state = useMemo(() => withSourceRows(engine, rows), [engine, rows]);
  const [frozen, setFrozen] = useState<ScoutState | null>(null);
  const paused = frozen !== null;
  const shown = frozen ?? state;

  const caughtUp = useCaughtUp(shown.ticker);
  // one answer for the whole figure: while live, and at an end this view watched
  const live = useDrawNow(shown.phase, paused, caughtUp);
  const drawing = useLaneMarks(shown, live);
  const recent = recentLanes(shown, drawing);
  const settled = shown.phase === "done" || shown.phase === "failed";
  // a scout the gate stopped earns no "Scouted" stamp: it searched nothing
  const done = shown.phase === "done" && !shown.gate;
  const stampLive = useDrawnLive(done ? ["stamp"] : [], live).has("stamp");

  // the control is offered while the run can still change by itself, and while paused
  const canPause = state.phase === "live" || paused;
  const lastShown = shown.ticker.at(-1)?.seq ?? 0;
  const waiting = paused ? state.ticker.filter((line) => line.seq > lastShown).length : 0;
  const dropped = paused && state.ticker.length >= TICKER_MAX && state.ticker[0].seq > lastShown;

  // When the control goes (the run ended, or it was played after the run ended) while it has focus,
  // focus moves to the figure's heading instead of falling to the page. The ref's cleanup runs while
  // the button is still in the document, so it can tell; the layout effect moves focus after the commit.
  const headingRef = useRef<HTMLHeadingElement>(null);
  const moveFocus = useRef(false);
  const controlRef = useCallback((node: HTMLButtonElement | null) => {
    if (!node) return;
    return () => {
      if (document.activeElement === node) moveFocus.current = true;
    };
  }, []);
  useEffect(() => {
    if (focusOnOpen) headingRef.current?.focus();
  }, [focusOnOpen]);
  useLayoutEffect(() => {
    if (!moveFocus.current) return;
    moveFocus.current = false;
    headingRef.current?.focus();
  });

  return (
    <section
      className="op-sheet"
      aria-labelledby={headingId}
      style={{ display: "grid", gap: "var(--space-8)" }}
    >
      <div style={{ display: "grid", gap: "var(--space-6)", minWidth: 0 }}>
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: "var(--space-2) var(--space-6)" }}>
          <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "var(--space-1) var(--space-6)", minWidth: 0 }}>
            <h2 id={headingId} ref={headingRef} tabIndex={-1} style={H2}>
              {settled ? "What the scout did" : "What the scout is doing"}
            </h2>
            {canPause ? (
              <span style={{ display: "inline-flex", flexWrap: "wrap", alignItems: "center", gap: "0 var(--space-4)" }}>
                <button
                  ref={controlRef}
                  type="button"
                  className={buttonClass("quiet")}
                  onClick={() => setFrozen(paused ? null : state)}
                  style={{ fontSize: "var(--text-note)", fontWeight: 550 }}
                >
                  {paused ? "Play the scout's feed" : "Pause the scout's feed"}
                </button>
                {paused && waiting ? (
                  <span className="hint">
                    {dropped ? `At least ${plural(waiting, "new line")}` : plural(waiting, "new line")} waiting.
                  </span>
                ) : null}
              </span>
            ) : null}
          </div>
          {done ? (
            <span className="seal" data-proof={drawIn(stampLive)}>
              <Stamp date={finishedOn(shown)} style={{ color: "var(--color-text)" }}>
                Scouted
              </Stamp>
            </span>
          ) : null}
        </div>
        <PipelineTrace state={shown} recent={recent} live={live} />
        <Counters state={shown} />
      </div>
      <div
        data-cols
        style={{
          display: "grid",
          gridTemplateColumns: "minmax(0, 1.2fr) minmax(0, 1fr)",
          gap: "var(--space-8)",
          alignItems: "start",
        }}
      >
        <Part title="Where it looked">
          <SourceMap state={shown} drawing={drawing} live={live} />
        </Part>
        <Part title="Step by step">
          <RunFeed lines={shown.ticker} startedAt={shown.run?.created_at ?? ""} paused={paused} live={live} settled={settled} />
        </Part>
        <Part title="Source by source">
          <LaneMarks state={shown} drawing={drawing} settled={settled} recent={recent} />
        </Part>
        <Part title="Counts by source">
          <LaneMeters state={shown} settled={settled} />
        </Part>
      </div>
    </section>
  );
}
