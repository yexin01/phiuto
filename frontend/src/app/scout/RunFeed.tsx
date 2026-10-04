"use client";

import { useState, type CSSProperties } from "react";

import { Tick } from "@/components/Proof";

import { SourceMark } from "./HonestyLabel";
import { TICKER_MAX, type TickerLine } from "./scoutReducer";
import { DATA_FONT, Digits, VISUALLY_HIDDEN, formatDuration, plural, toneColor, useInterval } from "./ui";
import { drawIn, useDrawnLive } from "./useLiveDrawing";

/**
 * The live record, newest first: the time into the scout, the reducer's fixed sentence (never an
 * engine message, ledger Ruling 45) and a small mark by kind. A line that arrives while the view is
 * live is written in, its mark drawn after it; history is shown as it stands.
 *
 * The visible list is not a live region (a screen reader would hear every line), so one hidden
 * polite region says the newest line at most every two seconds, and says when the feed is paused
 * and how many lines came in meanwhile once it plays again. The control that pauses it is the
 * process view's one "Pause the scout's feed" (WCAG 2.2.2); history replayed when the page opens
 * is not read out.
 */

/** Lines shown. */
const VISIBLE = 12;
/** The live region speaks at most this often. */
const ANNOUNCE_MS = 2000;
/** A batch of lines that land together is spread over at most this long. */
const BATCH_SPREAD_MS = 120;
const BATCH_STEP_MS = 24;
/** The mark is drawn once the line has been written in. */
const MARK_LAG_MS = 120;

/**
 * The mark beside a line, in the lanes' grammar: an ink tick for a step reported or a lookup made;
 * the pencil tick only where a company was checked against its sources and fits; the dotted graphite
 * ring for a search (its results are links left unopened), a company set aside or left unsettled, a
 * warning, a stop; the red cut for an error.
 */
function LineMark({ line, delay }: { line: TickerLine; delay: number }) {
  switch (line.kind) {
    case "lead":
      // the reducer sets ink only for a company that fits; an unsettled or disqualified one is graphite
      return line.tone === "ink" ? <Tick kind="check" size={14} delay={delay} /> : <SourceMark kind="failed" size={14} delay={delay} />;
    case "study":
    case "stage":
    case "model":
    case "strategy":
    case "plan":
    case "replan":
      return <Tick kind="ink" size={14} delay={delay} />;
    case "done":
      // "Stopped before it finished." is graphite: nothing was confirmed
      return line.tone === "ink" ? <Tick kind="ink" size={14} delay={delay} /> : <SourceMark kind="failed" size={14} delay={delay} />;
    case "error":
      return <Tick kind="cut" size={14} delay={delay} />;
    default:
      return <SourceMark kind="failed" size={14} delay={delay} />;
  }
}

/** Time into the scout in seconds, or null when either end is unknown. */
function sinceStart(ts: string, origin: number): number | null {
  const at = Date.parse(ts);
  return Number.isNaN(at) || Number.isNaN(origin) ? null : Math.max(0, Math.round((at - origin) / 1000));
}

function clock(seconds: number): string {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

/**
 * A delay for each line as it first appears, kept for as long as it is shown: one line on its own
 * draws at once; several that land in one render are staggered, oldest first. A changed delay would
 * restart a finished stroke, so a line's delay never changes.
 */
function stagger(previous: ReadonlyMap<number, number>, seqs: readonly number[]): Map<number, number> {
  const fresh = seqs.filter((seq) => !previous.has(seq)).sort((a, b) => a - b);
  const step = fresh.length > 1 ? Math.min(BATCH_STEP_MS, BATCH_SPREAD_MS / (fresh.length - 1)) : 0;
  const next = new Map<number, number>();
  for (const seq of seqs) next.set(seq, previous.get(seq) ?? Math.round(fresh.indexOf(seq) * step));
  return next;
}

function useArrivalDelays(seqs: readonly number[]): ReadonlyMap<number, number> {
  const key = seqs.join(",");
  const [memo, setMemo] = useState(() => ({ key, delays: stagger(new Map(), seqs) }));
  if (memo.key === key) return memo.delays;
  const next = { key, delays: stagger(memo.delays, seqs) };
  setMemo(next);
  return next.delays;
}

/**
 * What the live region says for `fresh` new lines ending in `last`, never the same words twice in a
 * row: a region whose text does not change says nothing, so a second "Found a company that fits." in
 * a row is said in the counted form.
 */
function announcement(fresh: number, last: TickerLine, before: string): string {
  const plain = last.text;
  const counted = `${plural(fresh, "new line")}. The latest: ${last.text}`;
  const text = fresh > 1 ? counted : plain;
  return text !== before ? text : text === plain ? counted : plain;
}

const LINE_TEXT: CSSProperties = {
  fontFamily: "var(--font-sans)",
  fontSize: "var(--text-note)",
  lineHeight: 1.45,
  overflowWrap: "anywhere",
};

export type RunFeedProps = {
  /** The ticker as shown: the frozen one while paused. */
  lines: readonly TickerLine[];
  /** The run's start (`run.created_at`), for each line's time; "" when not known yet. */
  startedAt: string;
  paused: boolean;
  /** New lines are news (`useDrawNow`): they are written in and read out. Otherwise they are passed over. */
  live: boolean;
  /** The scout has ended: an empty feed says nothing was reported. */
  settled: boolean;
};

export function RunFeed({ lines, startedAt, paused, live, settled }: RunFeedProps) {
  const shown = lines.slice(-VISIBLE).reverse();
  const delays = useArrivalDelays(shown.map((line) => line.seq));
  const drawnLive = useDrawnLive(
    shown.map((line) => String(line.seq)),
    live && !paused,
  );
  const origin = Date.parse(startedAt);
  const newest = lines.at(-1)?.seq ?? 0;
  // `seq`: the newest line said or passed over; `paused`: the pause the region last spoke about
  const [said, setSaid] = useState(() => ({ seq: newest, text: "", paused }));

  // a pause or a play is said at once (what was on screen at the pause is not news after it);
  // history that arrives before the view caught up is passed over
  if (paused !== said.paused) {
    if (paused) setSaid({ seq: newest, text: "The feed is paused.", paused });
    else {
      const fresh = lines.filter((line) => line.seq > said.seq).length;
      const count = lines.length >= TICKER_MAX && (lines[0]?.seq ?? 0) > said.seq ? `At least ${plural(fresh, "new line")}` : plural(fresh, "new line");
      setSaid({ seq: newest, text: `The feed is playing again. ${fresh ? `${count} since the pause.` : "Nothing new since the pause."}`, paused });
    }
  } else if (!live && newest > said.seq) setSaid({ seq: newest, text: said.text, paused });

  const behind = live && !paused && newest > said.seq;
  useInterval(
    () => {
      const last = lines.at(-1);
      if (!last || last.seq <= said.seq) return;
      const fresh = lines.filter((line) => line.seq > said.seq).length;
      setSaid({ seq: last.seq, text: announcement(fresh, last, said.text), paused });
    },
    behind ? ANNOUNCE_MS : null,
  );

  return (
    <div style={{ display: "grid", gap: "var(--space-2)", minWidth: 0 }}>
      <p aria-live="polite" aria-atomic="true" style={VISUALLY_HIDDEN}>
        {said.text}
      </p>
      {shown.length ? (
        <ol aria-label="What the scout did, newest first" style={{ listStyle: "none", margin: 0, padding: 0, borderTop: "1px solid var(--color-divider)" }}>
          {shown.map((line) => {
            const writeIn = drawnLive.has(String(line.seq));
            const delay = delays.get(line.seq) ?? 0;
            const seconds = sinceStart(line.ts, origin);
            return (
              <li key={line.seq} data-proof={drawIn(writeIn)} style={{ borderBottom: "1px solid var(--color-hairline)" }}>
                <div
                  className={writeIn ? "mk-note" : undefined}
                  style={
                    {
                      display: "grid",
                      gridTemplateColumns: "3.4em 14px minmax(0, 1fr)",
                      columnGap: "var(--space-2)",
                      alignItems: "start",
                      padding: "6px 0",
                      ["--mk-delay" as string]: `${delay}ms`,
                    } as CSSProperties
                  }
                >
                  <span aria-hidden="true" style={{ ...LINE_TEXT, color: "var(--color-graphite)", textAlign: "right" }}>
                    {seconds === null ? null : <Digits text={clock(seconds)} />}
                  </span>
                  <span aria-hidden="true" style={{ display: "flex", paddingTop: 2 }}>
                    <LineMark line={line} delay={delay + MARK_LAG_MS} />
                  </span>
                  <span style={{ ...LINE_TEXT, color: toneColor(line.tone) }}>
                    {seconds === null ? null : <span style={VISUALLY_HIDDEN}>At {formatDuration(seconds)}: </span>}
                    {line.text}
                    {/* the company the line is about, as plain data: text only, never a link, never fetched (Ruling 64); a host name the reducer checked */}
                    {line.domain ? <span style={{ fontFamily: DATA_FONT, fontSize: "0.92em", color: "var(--color-graphite)" }}> {line.domain}</span> : null}
                  </span>
                </div>
              </li>
            );
          })}
        </ol>
      ) : (
        <p className="hint" style={{ margin: 0 }}>
          {settled ? "No steps were reported." : "Waiting for the engine."}
        </p>
      )}
    </div>
  );
}
