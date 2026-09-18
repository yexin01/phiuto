"use client";

import { useEffect, useRef, useState } from "react";

import { ACCENT, ACCENT_DEEP, BG, INK, SURFACE, ink } from "@/lib/tokens";

const DEEP = ACCENT_DEEP;
const MONO = "var(--font-mono)";

type Phase =
  | "typing"
  | "planning"
  | "budget"
  | "budgetPicked"
  | "approval"
  | "approved"
  | "executing"
  | "evaluating"
  | "replan"
  | "verifying"
  | "done";

type LogLine = { a: string; m: string; g: string; gc: string };
type Step = { d: number; ph?: Phase; cov?: number; attempt?: number; log?: LogLine };

/** The goal, in the seller's own words. Cycles once a run completes. */
const GOALS = [
  "Find 50 Swedish companies in CSRD scope and, at each, the person who owns sustainability reporting — with evidence, one buying signal, none of my current customers.",
  "Find 50 Swedish manufacturers hiring a maintenance lead, and the person who owns maintenance spend at each.",
  "Find 50 Nordic SaaS companies that raised this year, and whoever owns the sales stack there.",
];

/**
 * One full run of Plan Mode: the goal is interviewed into testable criteria, a
 * budget ceiling is set and the plan approved before anything is spent, a swarm
 * executes, the evaluator refuses the first attempt, and the re-plan closes the
 * gap inside the same €0 ceiling — ending on an honest account of what it could
 * not complete.
 *
 * `d` is the dwell in 40ms ticks.
 */
const SCRIPT: Step[] = [
  { d: 8, ph: "planning" },
  {
    d: 16,
    log: {
      a: "Scout",
      m: "“mid-sized” — by headcount, or actually in CSRD scope? Which competitors do you lose to?",
      g: "?",
      gc: DEEP,
    },
  },
  {
    d: 14,
    log: {
      a: "Criteria",
      m: "6 testable criteria — company fit · named decision-maker · dated role · one signal",
      g: "✓",
      gc: INK,
    },
  },
  {
    d: 14,
    log: {
      a: "Sources",
      m: "Bolagsverket · company websites · press · filings · job posts",
      g: "✓",
      gc: INK,
    },
  },
  { d: 24, ph: "budget" },
  {
    d: 18,
    ph: "budgetPicked",
    log: {
      a: "Budget",
      m: "ceiling set to €0 — public sources only, enforced in code",
      g: "✓",
      gc: ACCENT,
    },
  },
  { d: 24, ph: "approval" },
  { d: 14, ph: "approved" },
  {
    d: 12,
    ph: "executing",
    log: { a: "Orchestrator", m: "plan dispatched to the scouting swarm", g: "✓", gc: ACCENT },
  },
  {
    d: 17,
    cov: 34,
    log: {
      a: "Universe",
      m: "Bolagsverket — 412 companies match the hard filters, 6 of yours excluded",
      g: "…",
      gc: ACCENT,
    },
  },
  {
    d: 17,
    cov: 48,
    log: {
      a: "People",
      m: "team, management and press pages — 63 named candidates",
      g: "…",
      gc: ACCENT,
    },
  },
  {
    d: 17,
    cov: 58,
    log: { a: "Entity", m: "person → role → company, each link dated and sourced", g: "✓", gc: INK },
  },
  {
    d: 19,
    cov: 68,
    log: {
      a: "Confirm",
      m: "public profiles read within terms — to confirm a role, never to discover one",
      g: "…",
      gc: ACCENT,
    },
  },
  {
    d: 30,
    ph: "evaluating",
    log: {
      a: "Evaluator",
      m: "34 of 50 qualifying — signals thin, 16 without a named person — not satisfied",
      g: "!",
      gc: DEEP,
    },
  },
  {
    d: 26,
    ph: "replan",
    attempt: 2,
    log: {
      a: "Re-plan",
      m: "attempt 2, inside the €0 ceiling — add filings, job posts and news; no paid sources",
      g: "↺",
      gc: ACCENT,
    },
  },
  {
    d: 18,
    ph: "executing",
    cov: 82,
    log: {
      a: "Acquisition",
      m: "annual reports + job posts — 7 more people, 22 buying signals",
      g: "…",
      gc: ACCENT,
    },
  },
  {
    d: 20,
    ph: "verifying",
    log: {
      a: "Verification",
      m: "every current role corroborated from a second, independent source",
      g: "✓",
      gc: INK,
    },
  },
  {
    d: 28,
    ph: "done",
    log: {
      a: "Evaluator",
      m: "41 of 50 at €0 — 9 fit the company but no person is public. Closing them: ~€120. Your call.",
      g: "✓",
      gc: ACCENT,
    },
  },
  { d: 180 },
];

/** Which of the five header pips are lit. */
const STAGE_INDEX: Record<Phase, number> = {
  typing: 0,
  planning: 1,
  budget: 2,
  budgetPicked: 2,
  approval: 2,
  approved: 2,
  executing: 3,
  evaluating: 3,
  replan: 3,
  verifying: 3,
  done: 4,
};

type State = {
  phase: Phase;
  gi: number;
  chars: number;
  si: number;
  wait: number;
  log: LogLine[];
  cov: number;
  covT: number;
  cost: number;
  attempt: number;
};

const INITIAL: State = {
  phase: "typing",
  gi: 0,
  chars: 0,
  si: -1,
  wait: 0,
  log: [],
  cov: 0,
  covT: 0,
  cost: 0,
  attempt: 1,
};

/** The end state, shown when the visitor has asked for reduced motion. */
const RESTING: State = {
  ...INITIAL,
  phase: "done",
  chars: GOALS[0].length,
  si: SCRIPT.length - 1,
  log: SCRIPT.flatMap((s) => (s.log ? [s.log] : [])),
  cov: 82,
  covT: 82,
  attempt: 2,
};

function applyStep(s: State, i: number): State {
  const st = SCRIPT[i];
  return {
    ...s,
    si: i,
    wait: 0,
    ...(st.ph ? { phase: st.ph } : null),
    ...(st.cov != null ? { covT: st.cov } : null),
    ...(st.attempt != null ? { attempt: st.attempt } : null),
    ...(st.log ? { log: s.log.concat([st.log]) } : null),
  };
}

function tick(s: State): State {
  if (s.phase === "typing") {
    const goal = GOALS[s.gi];
    if (s.chars < goal.length) return { ...s, chars: s.chars + 2 };
    return applyStep(s, 0);
  }
  const cov = s.cov < s.covT ? Math.min(s.covT, s.cov + 2) : s.cov;
  if (s.wait + 1 >= SCRIPT[s.si].d) {
    if (s.si + 1 < SCRIPT.length) return applyStep({ ...s, cov }, s.si + 1);
    return { ...INITIAL, gi: (s.gi + 1) % GOALS.length };
  }
  return { ...s, cov, wait: s.wait + 1 };
}

const CAPS: React.CSSProperties = {
  fontSize: 12,
  fontWeight: 800,
  letterSpacing: "0.14em",
  textTransform: "uppercase",
};

const CHIP: React.CSSProperties = {
  border: `1px solid ${ink(0.4)}`,
  padding: "8px 14px",
  fontFamily: MONO,
  fontSize: 13,
  fontWeight: 700,
};

const ROW: React.CSSProperties = {
  display: "flex",
  alignItems: "center",
  gap: 10,
  flexWrap: "wrap",
};

const BUDGET_LABEL: React.CSSProperties = {
  fontSize: 12,
  fontWeight: 800,
  letterSpacing: "0.1em",
  textTransform: "uppercase",
  color: ink(0.55),
};

/** The three artefacts a finished run hands back. */
const DELIVERABLES: { title: string; body: string; accent?: boolean }[] = [
  { title: "Pipeline", body: "41 leads + opener drafts" },
  { title: "Export sheet", body: "CSV · JSON · CRM push" },
  { title: "Gap report", body: "9 company-only · ~€120 to close", accent: true },
];

export function PlanModeDemo() {
  const [s, setS] = useState<State>(INITIAL);
  const rootRef = useRef<HTMLDivElement>(null);

  /**
   * The run is a 25Hz state update over a large tree, so it is gated twice: it
   * never starts under reduced motion, and otherwise only ticks while the demo
   * is actually on screen and the tab is in the foreground.
   */
  useEffect(() => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setS(RESTING);
      return;
    }

    let id: ReturnType<typeof setInterval> | undefined;
    const start = () => {
      if (id === undefined) id = setInterval(() => setS(tick), 40);
    };
    const stop = () => {
      if (id !== undefined) {
        clearInterval(id);
        id = undefined;
      }
    };

    const node = rootRef.current;
    // No observer (or no element to observe) — fall back to running unconditionally.
    if (typeof IntersectionObserver === "undefined" || !node) {
      start();
      return stop;
    }

    let onScreen = false;
    const sync = () => {
      if (onScreen && document.visibilityState !== "hidden") start();
      else stop();
    };

    const io = new IntersectionObserver((entries) => {
      for (const e of entries) onScreen = e.isIntersecting;
      sync();
    });
    io.observe(node);
    document.addEventListener("visibilitychange", sync);

    return () => {
      io.disconnect();
      document.removeEventListener("visibilitychange", sync);
      stop();
    };
  }, []);

  const preRun =
    s.phase === "typing" ||
    s.phase === "planning" ||
    s.phase === "budget" ||
    s.phase === "budgetPicked" ||
    s.phase === "approval" ||
    s.phase === "approved";

  const stageIdx = STAGE_INDEX[s.phase] ?? 0;
  const logLines = s.phase === "done" ? s.log.slice(-3) : s.log.slice(-5);
  const phaseLabel =
    s.phase === "executing"
      ? `Executing · attempt ${s.attempt}`
      : {
          typing: "Define goal",
          planning: "Planning",
          budget: "Set budget ceiling",
          budgetPicked: "Budget set — €0",
          approval: "Awaiting approval",
          approved: "Approving",
          executing: "",
          evaluating: "Evaluating",
          replan: "Re-planning",
          verifying: "Verifying",
          done: "✓ Delivered · gap reported",
        }[s.phase];

  return (
    <div
      ref={rootRef}
      data-reveal="2"
      style={{
        border: `2px solid ${INK}`,
        background: SURFACE,
        display: "flex",
        flexDirection: "column",
        boxShadow: "0 12px 32px rgba(45,43,43,0.16)",
      }}
    >
      {/* header — stage pips and the phase readout */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          padding: "14px 20px",
          borderBottom: `1px solid ${ink(0.4)}`,
        }}
      >
        <span style={CAPS}>Plan mode</span>
        <span style={{ display: "inline-flex", alignItems: "center", gap: 10 }}>
          <span style={{ display: "inline-flex", gap: 4 }}>
            {[0, 1, 2, 3, 4].map((i) => (
              <span
                key={i}
                style={{
                  width: 8,
                  height: 8,
                  background: i <= stageIdx ? ACCENT : ink(0.25),
                  transition: "background 0.3s",
                }}
              />
            ))}
          </span>
          <span
            style={{
              ...CAPS,
              letterSpacing: "0.12em",
              textAlign: "right",
              color: preRun ? ink(0.55) : ACCENT,
            }}
          >
            {phaseLabel}
          </span>
        </span>
      </div>

      {/* the goal — typed in, with a blinking caret */}
      <div style={{ padding: 20, borderBottom: `1px solid ${ink(0.25)}` }}>
        <div style={{ ...CAPS, color: ink(0.55), margin: "0 0 10px" }}>Goal</div>
        <div
          data-fluid-h
          style={{ fontSize: 17, fontWeight: 600, lineHeight: 1.45, height: 100, overflow: "hidden" }}
        >
          {GOALS[s.gi].slice(0, s.chars)}
          <span
            style={{
              display: "inline-block",
              width: 9,
              height: 19,
              background: ACCENT,
              verticalAlign: -3,
              marginLeft: 3,
              animation: "phiuto-caret 1s step-end infinite",
            }}
          />
        </div>
      </div>

      {/* the run */}
      <div
        style={{
          padding: "18px 20px",
          display: "flex",
          flexDirection: "column",
          gap: 9,
          height: 302,
        }}
      >
        <div style={{ ...CAPS, color: ink(0.55) }}>
          {preRun ? "Acquisition plan" : "Multi-agent run"}
        </div>

        <div
          style={{
            flex: 1,
            minHeight: 0,
            overflow: "hidden",
            display: "flex",
            flexDirection: "column",
            justifyContent: "flex-end",
            gap: 9,
          }}
        >
          {logLines.map((line, i) => (
            <div
              key={`${line.a}-${i}`}
              style={{
                display: "flex",
                gap: 10,
                alignItems: "baseline",
                fontFamily: MONO,
                fontSize: 13,
                lineHeight: 1.45,
                color: ink(0.8),
              }}
            >
              <span style={{ color: ACCENT }}>▸</span>
              <span style={{ flex: 1 }}>
                <b style={{ fontWeight: 700 }}>{line.a}</b> — {line.m}
              </span>
              <span style={{ color: line.gc, fontWeight: 700 }}>{line.g}</span>
            </div>
          ))}
        </div>

        {/* the ceiling is offered, then taken — nothing runs on an open budget */}
        {s.phase === "budget" && (
          <div style={ROW}>
            <span style={BUDGET_LABEL}>Budget ceiling</span>
            <span style={CHIP}>€0 — public only</span>
            <span style={{ ...CHIP, color: ink(0.55) }}>€150</span>
            <span style={{ ...CHIP, color: ink(0.55) }}>€300</span>
          </div>
        )}

        {s.phase === "budgetPicked" && (
          <div style={ROW}>
            <span style={BUDGET_LABEL}>Budget ceiling</span>
            <span
              style={{
                ...CHIP,
                border: `1px solid ${ACCENT}`,
                background: ACCENT,
                color: BG,
              }}
            >
              ✓ €0 — public only
            </span>
            <span style={{ ...CHIP, color: ink(0.35) }}>€150</span>
            <span style={{ ...CHIP, color: ink(0.35) }}>€300</span>
          </div>
        )}

        {s.phase === "approval" && (
          <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
            <span
              style={{
                display: "inline-flex",
                background: ACCENT,
                color: BG,
                fontFamily: "var(--font-heading)",
                fontWeight: 800,
                fontSize: 14,
                padding: "11px 18px",
              }}
            >
              Approve plan — €0 ceiling · est. 38–46 of 50
            </span>
            <span style={{ fontSize: 12.5, color: ink(0.55) }}>
              nothing runs before approval
            </span>
          </div>
        )}

        {s.phase === "approved" && (
          <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
            <span
              style={{
                display: "inline-flex",
                background: INK,
                color: BG,
                fontFamily: "var(--font-heading)",
                fontWeight: 800,
                fontSize: 14,
                padding: "11px 18px",
              }}
            >
              ✓ Plan approved
            </span>
            <span style={{ fontSize: 12.5, color: ink(0.55) }}>
              dispatching the scouting swarm…
            </span>
          </div>
        )}

        {s.phase === "done" && (
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1.2fr", gap: 8 }}>
            {DELIVERABLES.map((d, i) => (
              <div
                key={d.title}
                style={{
                  border: d.accent
                    ? `2px solid ${ACCENT}`
                    : `1px solid ${ink(0.4)}`,
                  padding: "10px 12px",
                  animation: "phiuto-rise 0.45s ease both",
                  animationDelay: `${i * 0.12}s`,
                }}
              >
                <div
                  style={{
                    fontSize: 12,
                    fontWeight: 800,
                    letterSpacing: "0.08em",
                    textTransform: "uppercase",
                    ...(d.accent ? { color: ACCENT } : null),
                  }}
                >
                  {d.title}
                </div>
                <div style={{ fontSize: 12.5, color: ink(0.62), marginTop: 4 }}>
                  {d.body}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* coverage against the goal, and what it cost to get there */}
      <div
        style={{
          padding: "16px 20px",
          borderTop: `2px solid ${ink(0.4)}`,
          display: "flex",
          flexDirection: "column",
          gap: 10,
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
          <span
            style={{
              fontSize: 13,
              fontWeight: 800,
              letterSpacing: "0.1em",
              textTransform: "uppercase",
              color: ink(0.55),
            }}
          >
            Coverage
          </span>
          <span
            style={{
              fontSize: 16,
              fontWeight: 800,
              color: s.phase === "done" ? ACCENT : INK,
              transition: "color 0.3s",
            }}
          >
            {s.cov}%
          </span>
        </div>
        <div style={{ height: 6, background: ink(0.15) }}>
          <div
            style={{
              height: 6,
              background: ACCENT,
              width: `${s.cov}%`,
              transition: "width 0.2s linear",
            }}
          />
        </div>
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            fontSize: 13,
            color: ink(0.55),
          }}
        >
          <span>
            attempt {s.attempt} of 2 · €{s.cost} spent
          </span>
          <span>€0 ceiling — set by you, enforced in code</span>
        </div>
      </div>
    </div>
  );
}
