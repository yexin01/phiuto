"use client";

import { useEffect, useState } from "react";

const ACCENT = "#ec3013";
const INK = "#201e1d";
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

const GOALS = [
  "Find 500 European manufacturers of industrial pumps with ISO 9001, €20M+ revenue and a facility within 50 km of a major port.",
  "Qualify every certified food-grade packaging supplier in the Nordics, with capacity and financial health.",
  "Map all Swedish component suppliers to the automotive industry, with certifications and delivery records.",
];

/**
 * One full run of the product: goal → plan → budget ceiling → approval →
 * multi-agent execution → an evaluation that fails the completeness bar →
 * a re-plan inside the same ceiling → delivery with the gap reported.
 *
 * `d` is the dwell in 40ms ticks.
 */
const SCRIPT: Step[] = [
  { d: 8, ph: "planning" },
  { d: 14, log: { a: "Requirements", m: "7 measurable criteria — identity · certification · revenue · location", g: "✓", gc: INK } },
  { d: 14, log: { a: "Sources", m: "Bolagsverket · open certification registers · company websites · filings", g: "✓", gc: INK } },
  { d: 14, log: { a: "Strategy", m: "cheapest reliable path first — paid access only if you allow it", g: "✓", gc: INK } },
  { d: 24, ph: "budget" },
  { d: 18, ph: "budgetPicked", log: { a: "Budget", m: "ceiling set to €0 — public sources only, enforced in code", g: "✓", gc: ACCENT } },
  { d: 24, ph: "approval" },
  { d: 14, ph: "approved" },
  { d: 12, ph: "executing", log: { a: "Orchestrator", m: "plan dispatched to the multi-agent system", g: "✓", gc: ACCENT } },
  { d: 17, cov: 42, log: { a: "Acquisition", m: "Bolagsverket — 412 companies match the hard filters", g: "…", gc: ACCENT } },
  { d: 17, cov: 58, log: { a: "Extraction", m: "company websites — capability & facility data parsed", g: "…", gc: ACCENT } },
  { d: 17, cov: 68, log: { a: "Entity", m: "397 resolved to one record each (org.nr)", g: "✓", gc: INK } },
  { d: 19, cov: 82, log: { a: "Verification", m: "certification evidence found for 341", g: "…", gc: ACCENT } },
  { d: 30, ph: "evaluating", log: { a: "Evaluator", m: "82% coverage · below the 95% completeness criterion — not satisfied", g: "!", gc: "#ae1800" } },
  { d: 26, ph: "replan", attempt: 2, log: { a: "Re-plan", m: "attempt 2, inside the €0 ceiling — add open registers + filings, no paid sources", g: "↺", gc: ACCENT } },
  { d: 18, ph: "executing", cov: 89, log: { a: "Acquisition", m: "open certification registers + filings — 61 records added", g: "…", gc: ACCENT } },
  { d: 20, ph: "verifying", log: { a: "Verification", m: "independent corroboration on all critical fields", g: "✓", gc: INK } },
  { d: 28, ph: "done", log: { a: "Evaluator", m: "89% at €0 — gap report attached; closing to ~96% needs €120. Your call.", g: "✓", gc: ACCENT } },
  { d: 180 },
];

const PHASE_LABEL: Record<Phase, string> = {
  typing: "Define goal",
  planning: "Planning",
  budget: "Set budget ceiling",
  budgetPicked: "Budget set — €0",
  approval: "Awaiting approval",
  approved: "Approving",
  executing: "Executing",
  evaluating: "Evaluating",
  replan: "Re-planning",
  verifying: "Verifying",
  done: "✓ Delivered · gap reported",
};

/** Which of the five header pips are lit for a given phase. */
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
  cov: 89,
  covT: 89,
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
  const next: State = { ...s };
  if (s.cov < s.covT) next.cov = Math.min(s.covT, s.cov + 2);
  if (s.wait + 1 >= SCRIPT[s.si].d) {
    if (s.si + 1 < SCRIPT.length) return applyStep(next, s.si + 1);
    return { ...INITIAL, gi: (s.gi + 1) % GOALS.length };
  }
  next.wait = s.wait + 1;
  return next;
}

const CAPS: React.CSSProperties = {
  fontSize: 12,
  fontWeight: 800,
  letterSpacing: "0.14em",
  textTransform: "uppercase",
};

const CHIP: React.CSSProperties = {
  border: "1px solid rgba(32,30,29,0.4)",
  padding: "8px 14px",
  fontFamily: MONO,
  fontSize: 13,
  fontWeight: 700,
};

export function PlanModeDemo() {
  const [s, setS] = useState<State>(INITIAL);

  useEffect(() => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setS(RESTING);
      return;
    }
    const id = setInterval(() => setS(tick), 40);
    return () => clearInterval(id);
  }, []);

  const preRun =
    s.phase === "typing" ||
    s.phase === "planning" ||
    s.phase === "budget" ||
    s.phase === "budgetPicked" ||
    s.phase === "approval" ||
    s.phase === "approved";

  const stageIdx = STAGE_INDEX[s.phase] ?? 0;
  const phaseLabel =
    s.phase === "executing" ? `Executing · attempt ${s.attempt}` : PHASE_LABEL[s.phase];
  const logLines = s.phase === "done" ? s.log.slice(-3) : s.log.slice(-5);

  return (
    <div
      data-reveal="2"
      style={{
        border: `2px solid ${INK}`,
        background: "#eae9e9",
        display: "flex",
        flexDirection: "column",
        boxShadow: "0 12px 32px rgba(45,43,43,0.16)",
      }}
    >
      {/* header — mode, stage pips, phase */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          padding: "14px 20px",
          borderBottom: "1px solid rgba(32,30,29,0.4)",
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
                  background: i <= stageIdx ? ACCENT : "rgba(32,30,29,0.25)",
                  transition: "background 0.3s",
                }}
              />
            ))}
          </span>
          <span
            style={{
              ...CAPS,
              letterSpacing: "0.12em",
              color: preRun ? "rgba(32,30,29,0.55)" : ACCENT,
            }}
          >
            {phaseLabel}
          </span>
        </span>
      </div>

      {/* goal — typed in, with a blinking caret */}
      <div style={{ padding: 20, borderBottom: "1px solid rgba(32,30,29,0.25)" }}>
        <div style={{ ...CAPS, color: "rgba(32,30,29,0.55)", margin: "0 0 10px" }}>Goal</div>
        <div
          data-fluid-h
          style={{
            fontSize: 17,
            fontWeight: 600,
            lineHeight: 1.45,
            height: 100,
            overflow: "hidden",
          }}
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

      {/* the run itself */}
      <div
        style={{
          padding: "18px 20px",
          display: "flex",
          flexDirection: "column",
          gap: 9,
          height: 302,
        }}
      >
        <div style={{ ...CAPS, color: "rgba(32,30,29,0.55)" }}>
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
                color: "rgba(32,30,29,0.8)",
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

        {s.phase === "budget" && (
          <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
            <span
              style={{ ...CAPS, letterSpacing: "0.1em", color: "rgba(32,30,29,0.55)" }}
            >
              Budget ceiling
            </span>
            <span style={CHIP}>€0 — public only</span>
            <span style={{ ...CHIP, color: "rgba(32,30,29,0.55)" }}>€150</span>
            <span style={{ ...CHIP, color: "rgba(32,30,29,0.55)" }}>€300</span>
          </div>
        )}

        {s.phase === "budgetPicked" && (
          <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
            <span
              style={{ ...CAPS, letterSpacing: "0.1em", color: "rgba(32,30,29,0.55)" }}
            >
              Budget ceiling
            </span>
            <span
              style={{ ...CHIP, border: `1px solid ${ACCENT}`, background: ACCENT, color: "#f3f2f2" }}
            >
              ✓ €0 — public only
            </span>
            <span style={{ ...CHIP, color: "rgba(32,30,29,0.35)" }}>€150</span>
            <span style={{ ...CHIP, color: "rgba(32,30,29,0.35)" }}>€300</span>
          </div>
        )}

        {s.phase === "approval" && (
          <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
            <span
              style={{
                display: "inline-flex",
                background: ACCENT,
                color: "#f3f2f2",
                fontFamily: "var(--font-heading)",
                fontWeight: 800,
                fontSize: 14,
                padding: "11px 18px",
              }}
            >
              Approve plan — €0 ceiling · exp. 89%
            </span>
            <span style={{ fontSize: 12.5, color: "rgba(32,30,29,0.55)" }}>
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
                color: "#f3f2f2",
                fontFamily: "var(--font-heading)",
                fontWeight: 800,
                fontSize: 14,
                padding: "11px 18px",
              }}
            >
              ✓ Plan approved
            </span>
            <span style={{ fontSize: 12.5, color: "rgba(32,30,29,0.55)" }}>
              feeding the multi-agent system…
            </span>
          </div>
        )}

        {s.phase === "done" && (
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1.2fr", gap: 8 }}>
            {[
              { t: "Humans", d: "table + gap report", delay: "0s", accent: false },
              { t: "Companies", d: "exports · workflows", delay: "0.12s", accent: false },
              { t: "AI agents", d: "API · JSON with provenance", delay: "0.24s", accent: true },
            ].map((c) => (
              <div
                key={c.t}
                style={{
                  border: c.accent ? `2px solid ${ACCENT}` : "1px solid rgba(32,30,29,0.4)",
                  padding: "10px 12px",
                  animation: "phiuto-rise 0.45s ease both",
                  animationDelay: c.delay,
                }}
              >
                <div
                  style={{
                    ...CAPS,
                    letterSpacing: "0.08em",
                    ...(c.accent ? { color: ACCENT } : null),
                  }}
                >
                  {c.t}
                </div>
                <div style={{ fontSize: 12.5, color: "rgba(32,30,29,0.62)", marginTop: 4 }}>
                  {c.d}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* coverage against the ceiling */}
      <div
        style={{
          padding: "16px 20px",
          borderTop: "2px solid rgba(32,30,29,0.4)",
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
              color: "rgba(32,30,29,0.55)",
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
        <div style={{ height: 6, background: "rgba(32,30,29,0.15)" }}>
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
            color: "rgba(32,30,29,0.55)",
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
