"use client";

import { memo, useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";

import { Tick } from "@/components/Proof";
import { CUT, GRAPHITE, INK, INK_2, ink } from "@/lib/tokens";

/**
 * Plan mode, set as a proof.
 *
 * One sheet, read top to bottom: the goal the scout read from the seller's
 * website, in set type, the plan it builds (each line confirmed with a drawn
 * tick), then the run. A public run has no client budget and no approval
 * step: it runs on public sources only, inside the operator's limits.
 *
 * The sheet never changes height. Every region reserves the room its
 * fullest state needs (a hidden copy in the same grid cell), and the parts
 * that have not happened yet are hidden rather than removed, so the page
 * never jumps while the run plays.
 *
 * The server renders the settled end of a run, so the sheet is complete
 * without JavaScript and under reduced motion. The script starts only when
 * the sheet approaches the viewport, and pauses offscreen and in a hidden
 * tab. Each 40ms tick touches a ref; React only hears about a change the
 * reader can see, and only the part of the sheet that shows it re-renders.
 *
 * Place it on a `.board`. Do not put it inside a `data-proof` container: it
 * sets `data-proof="play"` on itself once a run is live, so the marks draw
 * as they are made.
 */

type Phase =
  | "typing"
  | "planning"
  | "executing"
  | "evaluating"
  | "replan"
  | "verifying"
  | "done";

type LogLine = { actor: string; text: string; mark?: "check" | "cut" };

/** `d` is the dwell in 40ms ticks. The other fields change what the sheet shows. */
type Step = {
  d: number;
  ph?: Phase;
  plan?: number;
  cov?: number;
  attempt?: number;
  log?: LogLine;
};

/** The goal, as the scout set it from the seller's website. Cycles once a run completes. */
const GOALS = [
  "Find 50 Swedish companies in CSRD scope and, at each, the role that owns sustainability reporting — with evidence, one buying signal, none of your current customers.",
  "Find 50 Swedish manufacturers hiring a maintenance lead, and the role that owns maintenance spend at each.",
  "Find 50 Nordic SaaS companies that raised this year, and the role that owns the sales stack there.",
];

/** The plan the scout builds from the goal. */
const PLAN: { label: string; value: string }[] = [
  { label: "Criteria", value: "6 testable: company fit, one dated signal, your exclusions" },
  { label: "Sources", value: "Bolagsverket, company websites, press, filings, job posts" },
  { label: "Expected yield", value: "Estimated 38–46 of 50" },
];

/**
 * One full run: the goal is compiled into testable criteria and a plan, the
 * swarm executes on public sources only, the evaluator refuses the first
 * attempt, and the re-plan closes the gap inside the same €0 ceiling, ending
 * on an honest account of what it could not complete.
 */
const SCRIPT: Step[] = [
  { d: 8, ph: "planning" },
  { d: 14, plan: 1 },
  { d: 14, plan: 2 },
  // The finished plan holds a moment before the run starts.
  { d: 40, plan: 3 },
  { d: 12, ph: "executing", log: { actor: "Orchestrator", text: "Plan dispatched to the scouting swarm." } },
  {
    d: 17,
    cov: 34,
    log: { actor: "Universe", text: "Bolagsverket: 412 companies match the hard filters, 6 of yours excluded." },
  },
  {
    d: 17,
    cov: 48,
    log: { actor: "Fit", text: "Company websites and filings: 63 tested against your criteria." },
  },
  {
    d: 17,
    cov: 58,
    log: { actor: "Entity", text: "Each company resolved to one record by org.nr, every claim dated and sourced.", mark: "check" },
  },
  {
    d: 19,
    cov: 68,
    log: { actor: "Confirm", text: "Company pages only. No team page is read for names, no personal profile is opened." },
  },
  {
    d: 32,
    ph: "evaluating",
    log: {
      actor: "Evaluator",
      text: "34 of 50 qualifying, 16 without a dated signal. Not satisfied.",
      mark: "cut",
    },
  },
  {
    d: 26,
    ph: "replan",
    attempt: 2,
    log: { actor: "Re-plan", text: "Attempt 2, inside the €0 ceiling: add filings, job posts and news. No paid sources." },
  },
  {
    d: 18,
    ph: "executing",
    cov: 82,
    log: { actor: "Acquisition", text: "Annual reports and job posts: 7 more companies, 22 buying signals." },
  },
  {
    d: 20,
    ph: "verifying",
    log: { actor: "Verification", text: "Every signal corroborated from a second, independent source.", mark: "check" },
  },
  {
    d: 28,
    ph: "done",
    log: {
      actor: "Evaluator",
      text: "41 of 50 at €0. 9 could not be tested from public pages. Closing them: a longer search. Your call.",
    },
  },
  { d: 180 },
];

const LAST = SCRIPT.length - 1;

/** What the sheet shows once step `i` has been applied. */
type Derived = { phase: Phase; plan: number; logs: number; cov: number; attempt: number };

const BEFORE: Derived = { phase: "typing", plan: 0, logs: 0, cov: 0, attempt: 1 };

const AT: Derived[] = SCRIPT.reduce<Derived[]>((acc, st) => {
  const p = acc.length ? acc[acc.length - 1] : BEFORE;
  acc.push({
    phase: st.ph ?? p.phase,
    plan: st.plan ?? p.plan,
    logs: p.logs + (st.log ? 1 : 0),
    cov: st.cov ?? p.cov,
    attempt: st.attempt ?? p.attempt,
  });
  return acc;
}, []);

const LOG: LogLine[] = SCRIPT.flatMap((s) => (s.log ? [s.log] : []));

/** The run lines the window shows three at a time; the last line is the report, not the window. */
const WINDOW = 3;
/** The three longest window lines, laid out invisibly so the window keeps its height at any width. */
const LOG_SIZER = LOG.slice(0, -1)
  .sort((a, b) => b.text.length - a.text.length)
  .slice(0, WINDOW);

/** Coarse order of the phases, for "has the sheet reached this part yet". */
const ORDER: Record<Phase, number> = {
  typing: 0,
  planning: 1,
  executing: 2,
  evaluating: 2,
  replan: 2,
  verifying: 2,
  done: 3,
};

const STATUS: Record<Phase, string> = {
  typing: "Not started",
  planning: "Not started",
  executing: "Running",
  evaluating: "Evaluating",
  replan: "Re-planning",
  verifying: "Verifying",
  done: "Delivered, gap reported",
};

/** The three things a finished run hands back. */
const DELIVERED: { label: string; body: string; gap?: true }[] = [
  { label: "Pipeline", body: "41 companies with the role to reach" },
  { label: "Export sheet", body: "CSV, JSON and an HTML report" },
  { label: "Gap report", body: "9 that could not be tested, and why", gap: true },
];

/** The visible state. Everything else is derived from `si`. */
type Snap = { gi: number; chars: number; si: number; cov: number };

/** The settled end of a run: what the server renders and what reduced motion keeps. */
const RESTING: Snap = { gi: 0, chars: GOALS[0].length, si: LAST, cov: AT[LAST].cov };

const fresh = (gi: number): Snap => ({ gi, chars: 0, si: -1, cov: 0 });

/* ── styles ──────────────────────────────────────────────────────────────── */

const PAD = "clamp(18px, 3.2vw, 32px)";
/** Every key on the sheet (plan labels, the scout, run actors, deliverables) hangs in one column. */
const KEY: CSSProperties = { flex: "0 0 118px" };
const KEY_GAP = 16;
const HAIR = `1px solid ${ink(0.12)}`;
/** Children of a stacking grid all take its one cell; the cell is as tall as the tallest. */
const CELL: CSSProperties = { gridArea: "1 / 1" };
const shown = (on: boolean): CSSProperties => ({ visibility: on ? "visible" : "hidden" });

/* ── parts ───────────────────────────────────────────────────────────────── */

/** A section of the sheet: its place in the sequence, then its name. Ink once the run has reached it. */
function Label({ n, reached, children }: { n: number; reached: boolean; children: ReactNode }) {
  return (
    <div
      style={{
        display: "flex",
        alignItems: "baseline",
        fontSize: "var(--text-micro)",
        fontWeight: 650,
        lineHeight: 1.3,
        color: reached ? INK : GRAPHITE,
        transition: "color 220ms ease",
      }}
    >
      <span style={{ minWidth: "1.6em", color: GRAPHITE, fontVariantNumeric: "tabular-nums" }}>{n}</span>
      {children}
    </div>
  );
}

function Caret() {
  return (
    <span
      aria-hidden="true"
      style={{
        display: "inline-block",
        width: 1.5,
        height: "1.05em",
        marginLeft: 1,
        verticalAlign: "-0.17em",
        background: INK,
        animation: "phiuto-caret 1s step-end infinite",
      }}
    />
  );
}

const GoalPart = memo(function GoalPart({
  gi,
  chars,
  typing,
}: {
  gi: number;
  chars: number;
  typing: boolean;
}) {
  return (
    <div style={{ padding: `24px ${PAD} 0` }}>
      <Label n={1} reached>
        The goal, read from your website
      </Label>
      {/* The goal is set, not typed into a box: Literata, a hanging open quote, and room kept for the longest goal. */}
      <p
        style={{
          display: "grid",
          margin: "10px 0 0",
          fontFamily: "var(--font-serif)",
          fontSize: "clamp(17px, 1.45vw, 20px)",
          fontWeight: 440,
          lineHeight: 1.48,
          letterSpacing: "-0.004em",
          textIndent: "-0.42em",
          color: INK,
        }}
      >
        {GOALS.map((g) => (
          <span key={g} aria-hidden="true" style={{ ...CELL, visibility: "hidden" }}>
            “{g}”
          </span>
        ))}
        <span style={CELL}>
          “{GOALS[gi].slice(0, chars)}
          {typing ? <Caret /> : "”"}
        </span>
      </p>
    </div>
  );
});

/** A line of the plan: printed label, the scout's value, and the checker's tick once it is confirmed. */
function PlanRow({
  label,
  filled,
  confirmed,
  children,
}: {
  label: string;
  filled: boolean;
  confirmed: boolean;
  children: ReactNode;
}) {
  return (
    <li
      style={{
        display: "grid",
        gridTemplateColumns: "minmax(0, 1fr) 18px",
        columnGap: 12,
        alignItems: "start",
        padding: "10px 0",
        borderBottom: HAIR,
      }}
    >
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "baseline", gap: `2px ${KEY_GAP}px` }}>
        <span
          style={{
            ...KEY,
            fontSize: 14,
            fontWeight: 550,
            lineHeight: 1.45,
            color: filled ? INK : GRAPHITE,
            transition: "color 220ms ease",
          }}
        >
          {label}
        </span>
        <span
          className={filled ? "mk-note" : undefined}
          style={{
            flex: "1 1 15em",
            minWidth: 0,
            fontSize: 14.5,
            lineHeight: 1.45,
            color: INK,
            ...shown(filled),
          }}
        >
          {children}
        </span>
      </div>
      <span style={{ display: "block", width: 18, height: 18, paddingTop: 2 }}>
        {confirmed ? <Tick size={16} kind="ink" delay={340} label="Confirmed" /> : null}
      </span>
    </li>
  );
}

const PlanPart = memo(function PlanPart({ count, reached }: { count: number; reached: boolean }) {
  return (
    <div style={{ padding: `28px ${PAD} 0` }}>
      <Label n={2} reached={reached}>
        The scout’s plan
      </Label>
      <ul style={{ listStyle: "none", margin: "10px 0 0", padding: 0, borderTop: `1px solid ${ink(0.28)}` }}>
        {PLAN.map((row, i) => (
          <PlanRow key={row.label} label={row.label} filled={i < count} confirmed={i < count}>
            {row.value}
          </PlanRow>
        ))}
      </ul>
    </div>
  );
});

function LogRow({ line, live, sizer }: { line: LogLine; live?: boolean; sizer?: boolean }) {
  return (
    <div
      className={live ? "mk-note" : undefined}
      style={{
        display: "grid",
        gridTemplateColumns: "minmax(0, 1fr) 16px",
        columnGap: 12,
        alignItems: "start",
        fontSize: 14,
        lineHeight: 1.45,
      }}
    >
      <span style={{ display: "flex", flexWrap: "wrap", columnGap: KEY_GAP }}>
        <span style={{ ...KEY, fontWeight: 650, color: line.mark === "cut" ? CUT : INK }}>
          {line.actor}
        </span>
        <span style={{ flex: "1 1 15em", minWidth: 0, color: INK_2 }}>{line.text}</span>
      </span>
      <span style={{ display: "block", width: 16, height: 16, paddingTop: 2 }}>
        {line.mark && !sizer ? (
          <Tick
            size={15}
            kind={line.mark}
            delay={360}
            label={line.mark === "cut" ? "Not satisfied" : "Checked"}
          />
        ) : null}
      </span>
    </div>
  );
}

function Report() {
  const verdict = LOG[LOG.length - 1];
  return (
    <>
      <p
        style={{
          margin: 0,
          fontFamily: "var(--font-serif)",
          fontSize: "clamp(16.5px, 1.3vw, 17.5px)",
          fontWeight: 450,
          lineHeight: 1.45,
          color: INK,
        }}
      >
        {verdict.text}
      </p>
      <ul style={{ listStyle: "none", margin: "12px 0 0", padding: 0 }}>
        {DELIVERED.map((d, i) => (
          <li
            key={d.label}
            style={{
              display: "flex",
              flexWrap: "wrap",
              columnGap: KEY_GAP,
              padding: "7px 0",
              borderTop: `1px solid ${ink(i === 0 ? 0.28 : 0.12)}`,
              fontSize: 14,
              lineHeight: 1.45,
            }}
          >
            <span style={{ ...KEY, fontWeight: 650, color: d.gap ? CUT : INK }}>{d.label}</span>
            <span style={{ flex: "1 1 14em", minWidth: 0, color: INK_2 }}>{d.body}</span>
          </li>
        ))}
      </ul>
    </>
  );
}

/** Coverage against the goal: a thin ink rule filling left to right, and the figure beside it. */
function Coverage({ cov }: { cov: number }) {
  return (
    <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: `6px ${KEY_GAP}px`, marginTop: 22 }}>
      <span style={{ ...KEY, fontSize: "var(--text-note)", color: INK_2 }}>Coverage</span>
      {/* Bar and figure travel together: on a narrow sheet they wrap under the label as one. */}
      <span style={{ flex: "1 1 180px", display: "flex", alignItems: "center", gap: 14, minWidth: 0 }}>
        <span
          aria-hidden="true"
          style={{ position: "relative", flex: 1, height: 3, background: ink(0.12), overflow: "hidden" }}
        >
          <span
            style={{
              position: "absolute",
              inset: 0,
              background: INK,
              transform: `scaleX(${cov / 100})`,
              transformOrigin: "left",
              transition: "transform 240ms linear",
            }}
          />
        </span>
        <span
          style={{
            minWidth: "3.1em",
            textAlign: "right",
            fontSize: 15,
            fontWeight: 650,
            fontVariantNumeric: "tabular-nums",
          }}
        >
          {cov}%
        </span>
      </span>
    </div>
  );
}

const RunPart = memo(function RunPart({
  logs,
  cov,
  attempt,
  phase,
}: {
  logs: number;
  cov: number;
  attempt: number;
  phase: Phase;
}) {
  const order = ORDER[phase];
  const pre = order < 2;
  const done = phase === "done";
  const running = !pre && !done;
  const from = Math.max(0, logs - WINDOW);

  return (
    <div style={{ padding: `24px ${PAD} 26px` }}>
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "space-between",
          alignItems: "baseline",
          gap: "4px 16px",
        }}
      >
        <Label n={3} reached={!pre}>
          The run
        </Label>
        <span style={{ fontSize: "var(--text-note)", fontWeight: 550, color: pre ? GRAPHITE : INK }}>
          {STATUS[phase]}
        </span>
      </div>

      <div style={{ display: "grid", marginTop: 14 }}>
        <div aria-hidden="true" style={{ ...CELL, visibility: "hidden", display: "flex", flexDirection: "column", gap: 8 }}>
          {LOG_SIZER.map((line) => (
            <LogRow key={line.text} line={line} sizer />
          ))}
        </div>

        <p style={{ ...CELL, margin: 0, fontSize: 14, color: GRAPHITE, ...shown(pre) }}>
          Nothing has run, and nothing has been spent.
        </p>

        <div
          style={{
            ...CELL,
            alignSelf: "start",
            display: "flex",
            flexDirection: "column",
            gap: 8,
            ...shown(running),
          }}
        >
          {LOG.slice(from, logs).map((line, k) => (
            <LogRow key={from + k} line={line} live />
          ))}
        </div>

        <div className={done ? "mk-note" : undefined} style={{ ...CELL, alignSelf: "start", ...shown(done) }}>
          <Report />
        </div>
      </div>

      <Coverage cov={cov} />

      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          gap: "4px 20px",
          marginTop: 10,
          fontSize: "var(--text-note)",
          lineHeight: 1.45,
        }}
      >
        <span style={{ fontVariantNumeric: "tabular-nums" }}>Attempt {attempt} of 2</span>
        <span style={{ fontVariantNumeric: "tabular-nums" }}>€0 spent</span>
        <span style={{ color: GRAPHITE }}>Public sources only, enforced in code</span>
      </div>
    </div>
  );
});

/* ── the sheet ───────────────────────────────────────────────────────────── */

export function PlanModeDemo() {
  const [snap, setSnap] = useState<Snap>(RESTING);
  /** True once a run has started from its goal: from then on, marks draw as they are made. */
  const [live, setLive] = useState(false);
  const [paused, setPaused] = useState(false);
  /** False in server HTML and under reduced motion: nothing moves, so no pause control. */
  const [motion, setMotion] = useState(false);
  const rootRef = useRef<HTMLElement>(null);
  /**
   * Read inside the effect below without adding `paused` to its deps: this
   * effect keeps the run's whole state in the local `cur` variable for cheap
   * 40ms ticks, so re-running it on every pause toggle would snap `cur` back
   * to RESTING and visibly rewind whatever was mid-run. The toggle handler
   * sets this ref and calls the effect's own `sync` (via `syncRef`) directly.
   */
  const pausedRef = useRef(false);
  const syncRef = useRef<() => void>(() => {});

  const togglePaused = () => {
    const next = !pausedRef.current;
    pausedRef.current = next;
    setPaused(next);
    syncRef.current();
  };

  useEffect(() => {
    // Reduced motion keeps the settled sheet: every part of the run, already done.
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    setMotion(true);

    let cur: Snap = RESTING;
    let wait = 0;
    let id: ReturnType<typeof setInterval> | undefined;

    const commit = (next: Snap) => {
      cur = next;
      setSnap(next);
    };
    const restart = (gi: number) => {
      wait = 0;
      commit(fresh(gi));
      setLive(true);
    };

    /** One 40ms tick. Most ticks only count down a dwell and render nothing. */
    const step = () => {
      const { gi, chars, si, cov } = cur;
      if (si < 0) {
        const len = GOALS[gi].length;
        if (chars < len) commit({ ...cur, chars: Math.min(len, chars + 2) });
        else {
          wait = 0;
          commit({ ...cur, si: 0 });
        }
        return;
      }
      const target = AT[si].cov;
      const nextCov = cov < target ? Math.min(target, cov + 2) : cov;
      wait += 1;
      if (wait >= SCRIPT[si].d) {
        wait = 0;
        if (si < LAST) commit({ ...cur, si: si + 1, cov: nextCov });
        else restart((gi + 1) % GOALS.length);
        return;
      }
      if (nextCov !== cov) commit({ ...cur, cov: nextCov });
    };

    const start = () => {
      if (id === undefined) id = setInterval(step, 40);
    };
    const stop = () => {
      if (id !== undefined) {
        clearInterval(id);
        id = undefined;
      }
    };

    const node = rootRef.current;
    // No observer (or no element to observe): dwell on the settled sheet, then run.
    if (typeof IntersectionObserver === "undefined" || !node) {
      start();
      return stop;
    }

    let onScreen = false;
    let seen = false;
    const sync = () => {
      if (onScreen && document.visibilityState !== "hidden" && !pausedRef.current) start();
      else stop();
    };
    syncRef.current = sync;

    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          onScreen = e.isIntersecting;
          if (!onScreen || seen) continue;
          seen = true;
          // Still below the fold, inside the look-ahead margin: begin from the goal, unseen, so the
          // reader watches the whole run. Already on screen: keep the settled sheet and let it dwell.
          if (e.boundingClientRect.top >= window.innerHeight) restart(0);
        }
        sync();
      },
      { rootMargin: "0px 0px 20% 0px" },
    );
    io.observe(node);
    document.addEventListener("visibilitychange", sync);

    return () => {
      io.disconnect();
      document.removeEventListener("visibilitychange", sync);
      stop();
      syncRef.current = () => {};
    };
  }, []);

  const d = snap.si < 0 ? BEFORE : AT[snap.si];
  const order = ORDER[d.phase];

  return (
    <figure
      ref={rootRef}
      className="sheet"
      data-proof={live ? "play" : undefined}
      aria-label="Plan mode, an illustrated run"
      style={{
        width: "100%",
        maxWidth: 780,
        margin: "0 auto",
        borderRadius: "var(--radius-sm)",
        color: INK,
        fontFamily: "var(--font-sans)",
      }}
    >
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: "4px 16px",
          padding: `13px ${PAD} 12px`,
          borderBottom: HAIR,
        }}
      >
        <span style={{ fontSize: 14, fontWeight: 650 }}>Plan mode</span>
        <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
          <span style={{ fontSize: "var(--text-micro)", color: GRAPHITE }}>Illustrative</span>
          {motion ? (
            <button
              type="button"
              className="btn btn-quiet"
              onClick={togglePaused}
              style={{ fontSize: "var(--text-note)", fontWeight: 550 }}
            >
              {paused ? "Play the run" : "Pause the run"}
            </button>
          ) : null}
        </div>
      </div>

      <GoalPart gi={snap.gi} chars={snap.chars} typing={snap.si < 0} />
      <PlanPart count={d.plan} reached={order >= 1} />
      <RunPart logs={d.logs} cov={snap.cov} attempt={d.attempt} phase={d.phase} />
    </figure>
  );
}
