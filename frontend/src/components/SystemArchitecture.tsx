"use client";

import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";

import { Tick } from "./Proof";

type Key =
  | "orchestrator"
  | "requirements"
  | "sourceintel"
  | "strategy"
  | "acquisition"
  | "entity"
  | "verification"
  | "evaluator"
  | "memory";

/** Where a row sits on the desk: the owner, a specialist under it, the verdict, the ledger carried forward. */
type Tier = "owner" | "specialist" | "verdict" | "memory";

/** An identifier from the delivered record: the one place mono belongs. */
function Ident({ children }: { children: ReactNode }) {
  return <span style={{ fontFamily: "var(--font-mono)", fontSize: "0.92em" }}>{children}</span>;
}

const DESK: { k: Key; tier: Tier; name: string; job: ReactNode }[] = [
  {
    k: "orchestrator",
    tier: "owner",
    name: "Orchestrator",
    job: "Owns the sales objective, the budget and the stopping rules. The only component that can decide to stop.",
  },
  {
    k: "requirements",
    tier: "specialist",
    name: "Seller model",
    job: "Reads your website into a seller model and testable lead criteria. Every assumption is surfaced, never guessed.",
  },
  {
    k: "sourceintel",
    tier: "specialist",
    name: "Source intelligence",
    job: "What each source holds, how it’s accessed, on what legal basis, what it costs, when it breaks.",
  },
  {
    k: "strategy",
    tier: "specialist",
    name: "Strategy",
    job: "Scores search paths on yield, fit quality, freshness, cost, access and compliance.",
  },
  {
    k: "acquisition",
    tier: "specialist",
    name: "Acquisition & extraction",
    job: "Registers, company websites, press, filings and job posts, turned into structured claims.",
  },
  {
    k: "entity",
    tier: "specialist",
    name: "Company resolution",
    job: "One company is one record (org.nr), with the evidence attached.",
  },
  {
    k: "verification",
    tier: "specialist",
    name: "Verification",
    job: "Cross-checks the company fit and the signals against independent sources. Circular corroboration is detected.",
  },
  {
    k: "evaluator",
    tier: "verdict",
    name: "Goal evaluator",
    job: (
      <>
        Sorts every lead into qualifying, <Ident>company_only</Ident>, disqualified or undecidable,
        and says “unattainable within constraints” out loud.
      </>
    ),
  },
  {
    k: "memory",
    tier: "memory",
    name: "Memory",
    job: "Every run writes back: the seller model, strategies, failures, costs, source behaviour, resolved companies. Learning from the outcomes you mark is planned.",
  },
];

/** One status the trace writes into a row's margin. */
type Line = {
  t: string;
  /** The criterion was not met: a red cut, never the pencil. */
  cut?: boolean;
  /** The checker's red note under a cut line. */
  note?: string;
  /** The component was not called on this run. */
  skip?: boolean;
};
type Step = { k: Key; line: Line };
type Run = { title: string; sub: string; end: string; steps: Step[] };

/**
 * Two consecutive runs for the same seller. The first has to re-plan to close
 * the gap: the evaluator cuts its first pass and the specialists go round a
 * second time. The second starts from memory and is satisfied on the first
 * attempt. That difference is the whole argument of the section, so the two
 * runs sit side by side in the margin and the settled desk shows both.
 */
const RUNS: Run[] = [
  {
    title: "Run 1",
    sub: "Your first search",
    end: "Complete, memory updated.",
    steps: [
      { k: "orchestrator", line: { t: "Goal accepted, ceiling €0" } },
      { k: "requirements", line: { t: "6 criteria compiled from your website" } },
      { k: "sourceintel", line: { t: "34 candidate sources" } },
      { k: "strategy", line: { t: "Rung A: register and websites" } },
      { k: "acquisition", line: { t: "412 companies, 63 tested" } },
      { k: "entity", line: { t: "397 companies resolved" } },
      { k: "verification", line: { t: "34 corroborated" } },
      {
        k: "evaluator",
        line: { t: "34 of 50, not satisfied", cut: true, note: "Criterion unmet, re-plan." },
      },
      { k: "strategy", line: { t: "Re-plan to rung B: filings, job posts" } },
      { k: "acquisition", line: { t: "+7 companies, 22 signals" } },
      { k: "verification", line: { t: "Corroborated" } },
      { k: "evaluator", line: { t: "41 of 50, deliver and gap report" } },
      { k: "memory", line: { t: "+6 sources, +397 companies, seller model v3" } },
    ],
  },
  {
    title: "Run 2",
    sub: "Same seller, sharper model",
    end: "Complete. Fewer steps, lower cost per qualified lead.",
    steps: [
      { k: "orchestrator", line: { t: "Goal accepted, ceiling €0" } },
      { k: "requirements", line: { t: "Seller model reused" } },
      { k: "sourceintel", line: { t: "Skipped", skip: true } },
      { k: "strategy", line: { t: "Starts at rung B, from memory" } },
      { k: "acquisition", line: { t: "473 companies, 96 tested" } },
      { k: "entity", line: { t: "84% of companies reused" } },
      { k: "verification", line: { t: "Corroborated" } },
      { k: "evaluator", line: { t: "48 of 50, satisfied first attempt" } },
      { k: "memory", line: { t: "Reuse up, cost per qualified lead down" } },
    ],
  },
];

/**
 * The trace as a timeline of beats. Each run takes a start beat, one beat per
 * step and an end beat; the desk then holds, settled, before starting over.
 * Everything on screen derives from the beat alone, so a tick is one integer
 * update, never a walk over accumulated state.
 */
const OFFSET = [0, RUNS[0].steps.length + 2];
/** The beat at which both runs are written and ended: the settled desk. */
const SETTLED = OFFSET[1] + RUNS[1].steps.length + 1;
/** Beats the settled desk holds before the trace starts over. */
const HOLD = 5;
const TOTAL = SETTLED + 1 + HOLD;
/** Slow enough to read a status before the next one is written. */
const TICK_MS = 820;

function progress(beat: number, r: number) {
  const n = RUNS[r].steps.length;
  const b = Math.min(beat, SETTLED) - OFFSET[r];
  if (b < 0) return { written: 0, running: false, ended: false };
  return { written: Math.min(b, n), running: b <= n, ended: b > n };
}

/* ── type roles ─────────────────────────────────────────────────────────── */

const SANS = "var(--font-sans)";
const SERIF = "var(--font-serif)";

/** Text on the left, the checker's margin on the right; the margin folds under its row below 1024px. */
const ROW_GRID: CSSProperties = {
  display: "grid",
  gridTemplateColumns: "minmax(0, 1.08fr) minmax(0, 1fr)",
  columnGap: "clamp(24px, 3.6vw, 56px)",
  rowGap: 14,
};

/** The margin: one column per run. */
const RUN_GRID: CSSProperties = {
  display: "grid",
  gridTemplateColumns: "minmax(0, 1fr) minmax(0, 1fr)",
  columnGap: "clamp(14px, 2vw, 28px)",
  alignItems: "start",
};

const RULE: Record<"first" | "group" | "row" | "carry", string> = {
  first: "0",
  group: "1px solid var(--color-divider)",
  row: "1px solid var(--color-hairline)",
  // A total line in a ledger: memory is what the run carries forward.
  carry: "3px double var(--color-divider)",
};

function ruleFor(i: number): string {
  const tier = DESK[i].tier;
  if (i === 0) return RULE.first;
  if (tier === "memory") return RULE.carry;
  if (tier === "verdict" || DESK[i - 1].tier !== "specialist") return RULE.group;
  return RULE.row;
}

function StatusLine({ line, on, delay }: { line: Line; on: boolean; delay: number }) {
  const colour = line.cut
    ? "var(--color-cut)"
    : line.skip
      ? "var(--color-graphite)"
      : "var(--color-text)";
  return (
    <div
      className={on ? "mk-note" : undefined}
      aria-hidden={on ? undefined : true}
      style={
        {
          display: "grid",
          gridTemplateColumns: "14px minmax(0, 1fr)",
          columnGap: 8,
          alignItems: "start",
          // Unwritten lines hold their space, so the desk never reflows as the
          // trace runs and the page below it never jumps.
          visibility: on ? "visible" : "hidden",
          ["--mk-delay" as string]: `${delay}ms`,
        } as CSSProperties
      }
    >
      <span style={{ display: "flex", paddingTop: 2.5 }}>
        {line.skip ? null : <Tick size={14} kind={line.cut ? "cut" : "ink"} delay={delay + 120} />}
      </span>
      <span
        style={{
          fontFamily: SANS,
          fontSize: "var(--text-note)",
          fontWeight: line.cut ? 550 : 400,
          lineHeight: 1.4,
          color: colour,
          overflowWrap: "anywhere",
        }}
      >
        {line.t}
        {line.note ? (
          <span style={{ display: "block", marginTop: 2, fontWeight: 650, color: "var(--color-cut)" }}>
            {line.note}
          </span>
        ) : null}
      </span>
    </div>
  );
}

/**
 * The checking desk: how a search is worked, as a ruled sequence rather than a
 * diagram of boxes. The orchestrator owns the line; six specialists sit under
 * it; the evaluator gives the verdict; memory carries the run forward. Each row
 * sets its name in type and its job in the checker's voice, and the right
 * margin holds what the row reported on each of two runs.
 *
 * The trace runs down the rows: the row in hand takes the board's surface and
 * a pencil underline, each status is written into its margin with a tick, and
 * run 1's unmet criterion is cut in red before a second pass ticks through.
 *
 * The desk renders settled, both runs written, in server HTML, and that is
 * what reduced motion keeps. Otherwise, once on screen, it holds settled for a
 * few beats, then clears and replays; it pauses offscreen, in a hidden tab,
 * and on request. Rows are proofs (`data-proof="scroll"`), so on first view
 * their statuses are written in as each row scrolls into place.
 *
 * Export name and zero props are a contract: another route reuses this. It
 * observes its own root, so it no longer depends on an ancestor `#system`.
 */
export function SystemArchitecture() {
  const root = useRef<HTMLDivElement>(null);
  const [clock, setClock] = useState({ beat: SETTLED, cycle: 0 });
  const [paused, setPaused] = useState(false);
  /** False in server HTML and under reduced motion: nothing moves, so no pause control. */
  const [motion, setMotion] = useState(false);

  useEffect(() => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    setMotion(true);
    const el = root.current;
    if (!el) return;

    let timer: ReturnType<typeof setInterval> | undefined;
    let visible = false;

    const advance = () =>
      setClock((p) => {
        const beat = (p.beat + 1) % TOTAL;
        return { beat, cycle: beat === 0 ? p.cycle + 1 : p.cycle };
      });

    const sync = () => {
      const go = visible && !document.hidden && !paused;
      if (go && timer === undefined) timer = setInterval(advance, TICK_MS);
      else if (!go && timer !== undefined) {
        clearInterval(timer);
        timer = undefined;
      }
    };

    const io = new IntersectionObserver(
      (entries) => {
        // Several entries can be queued; the last one is the current state.
        visible = entries[entries.length - 1].isIntersecting;
        sync();
      },
      // Runs only while the desk is in the reading band of the viewport, not
      // while a sliver of it shows at the edge.
      { threshold: 0, rootMargin: "-15% 0px -15% 0px" },
    );
    io.observe(el);
    document.addEventListener("visibilitychange", sync);

    return () => {
      io.disconnect();
      document.removeEventListener("visibilitychange", sync);
      clearInterval(timer);
    };
  }, [paused]);

  // Once the trace replays, every row must draw its marks as they are written,
  // including a row that was on screen at a hard load (RevealController leaves
  // those static) or one armed offscreen and not yet reached.
  useEffect(() => {
    if (clock.cycle === 0) return;
    root.current
      ?.querySelectorAll<HTMLElement>("[data-proof]")
      .forEach((el) => el.setAttribute("data-proof", "play"));
  }, [clock.cycle]);

  const { beat, cycle } = clock;
  const runs = RUNS.map((_, r) => progress(beat, r));
  /** The row the trace is on, if any: the last step written by the running run. */
  let activeKey: Key | null = null;
  for (let r = 0; r < RUNS.length; r++) {
    const p = runs[r];
    if (p.running && p.written > 0) activeKey = RUNS[r].steps[p.written - 1].k;
  }
  /** On first view the settled statuses are written in row by row; later lines land as they come. */
  const first = cycle === 0;

  return (
    <div ref={root} role="group" aria-label="The system, with a simulated trace of two runs">
      {/* Header: the caption, the pause control, and the two runs over the margin. */}
      <div
        data-margin
        style={{ ...ROW_GRID, padding: "0 12px", borderBottom: "1px solid var(--color-text)" }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            flexWrap: "wrap",
            gap: "4px 16px",
            minHeight: 44,
            alignSelf: "end",
            paddingBottom: 6,
          }}
        >
          <span
            style={{
              fontFamily: SANS,
              fontSize: "var(--text-micro)",
              lineHeight: 1.45,
              color: "var(--color-graphite)",
            }}
          >
            Simulated trace. Illustrative figures.
          </span>
          {motion ? (
            <button
              type="button"
              className="btn btn-quiet"
              onClick={() => setPaused((p) => !p)}
              style={{ fontSize: "var(--text-note)", fontWeight: 550 }}
            >
              {paused ? "Play the trace" : "Pause the trace"}
            </button>
          ) : null}
        </div>
        <div style={{ ...RUN_GRID, alignItems: "end" }}>
          {RUNS.map((run, r) => (
            <div key={run.title} style={{ position: "relative", padding: "0 0 11px" }}>
              <span
                style={{
                  display: "block",
                  fontFamily: SANS,
                  fontSize: 14.5,
                  fontWeight: 650,
                  lineHeight: 1.3,
                }}
              >
                {run.title}
              </span>
              <span
                style={{
                  display: "block",
                  fontFamily: SANS,
                  fontSize: "var(--text-micro)",
                  lineHeight: 1.4,
                  color: "var(--color-graphite)",
                }}
              >
                {run.sub}
              </span>
              {/* The run in progress is underlined in ink, the way a tab marks the sheet in hand. */}
              <span
                aria-hidden="true"
                style={{
                  position: "absolute",
                  left: 0,
                  right: 0,
                  bottom: -1,
                  height: 2,
                  background: "var(--color-text)",
                  transform: `scaleX(${runs[r].running ? 1 : 0})`,
                  transformOrigin: "left",
                  transition: "transform 260ms var(--ease-out)",
                }}
              />
            </div>
          ))}
        </div>
      </div>

      <ol style={{ listStyle: "none", margin: 0, padding: 0 }}>
        {DESK.map((row, i) => {
          const active = row.k === activeKey;
          const big = row.tier !== "specialist";
          return (
            <li
              key={row.k}
              data-margin
              data-proof="scroll"
              style={{
                ...ROW_GRID,
                padding: "18px 12px 19px",
                borderTop: ruleFor(i),
                background: active ? "var(--color-surface)" : "transparent",
                transition: "background-color 240ms var(--ease-out)",
              }}
            >
              <div
                style={{
                  minWidth: 0,
                  // The specialists sit under the orchestrator: indented, not boxed.
                  paddingLeft: big ? 0 : "clamp(0px, 2.4vw, 28px)",
                }}
              >
                <p
                  style={{
                    margin: "0 0 5px",
                    fontFamily: SERIF,
                    fontSize: big ? 21 : 18.5,
                    fontWeight: big ? 520 : 500,
                    lineHeight: 1.22,
                    letterSpacing: "-0.01em",
                    color: "var(--color-text)",
                  }}
                >
                  <span
                    key={active ? `on-${beat}` : "off"}
                    className={active ? "mk-check" : undefined}
                    style={active ? ({ ["--mk-dur" as string]: "520ms" } as CSSProperties) : undefined}
                  >
                    {row.name}
                  </span>
                </p>
                <p
                  style={{
                    margin: 0,
                    maxWidth: "62ch",
                    fontFamily: SANS,
                    fontSize: 14.5,
                    lineHeight: 1.5,
                    color: "var(--color-ink-2)",
                  }}
                >
                  {row.job}
                </p>
              </div>

              <div style={RUN_GRID}>
                {RUNS.map((run, r) => {
                  const mine = run.steps
                    .map((s, idx) => ({ s, idx }))
                    .filter(({ s }) => s.k === row.k);
                  return (
                    <div key={run.title} style={{ display: "grid", rowGap: 7, alignContent: "start", minWidth: 0 }}>
                      {mine.map(({ s, idx }, j) => {
                        const on = idx < runs[r].written;
                        return (
                          <StatusLine
                            // A new key when a line is written, so it mounts, and draws, afresh.
                            key={`${idx}-${on ? `w${cycle}` : "h"}`}
                            line={s.line}
                            on={on}
                            delay={first ? 120 + j * 160 + r * 260 : 0}
                          />
                        );
                      })}
                    </div>
                  );
                })}
              </div>
            </li>
          );
        })}
      </ol>

      {/* Foot: how each run ended. */}
      <div
        data-margin
        data-proof="scroll"
        style={{
          ...ROW_GRID,
          rowGap: 0,
          padding: "14px 12px 16px",
          borderTop: "1px solid var(--color-hairline)",
          borderBottom: "1px solid var(--color-text)",
        }}
      >
        <div />
        <div style={RUN_GRID}>
          {RUNS.map((run, r) => {
            const on = runs[r].ended;
            return (
              <p
                key={`${run.title}-${on ? `w${cycle}` : "h"}`}
                className={on ? "mk-note" : undefined}
                aria-hidden={on ? undefined : true}
                style={
                  {
                    margin: 0,
                    visibility: on ? "visible" : "hidden",
                    fontFamily: SANS,
                    fontSize: "var(--text-note)",
                    fontWeight: 550,
                    lineHeight: 1.4,
                    color: "var(--color-text)",
                    overflowWrap: "anywhere",
                    ["--mk-delay" as string]: first ? `${520 + r * 260}ms` : "0ms",
                  } as CSSProperties
                }
              >
                {run.end}
              </p>
            );
          })}
        </div>
      </div>
    </div>
  );
}
