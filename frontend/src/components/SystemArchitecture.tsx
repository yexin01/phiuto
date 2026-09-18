"use client";

import { useEffect, useState, type CSSProperties, type ReactNode } from "react";

import { ACCENT, ACCENT_DEEP, ACCENT_TINT, ACCENT_TINT_STRONG, INK, ink } from "@/lib/tokens";

const DEEP = ACCENT_DEEP;
const DIVIDER = ink(0.4);

type Tone = "run" | "ok" | "warn";
const TONES: Record<Tone, string> = { run: ACCENT, ok: INK, warn: DEEP };

/** One line of the trace: which component lit up, what it reported, and — when
 *  the baton moves down a level — which arrow travels with it. */
type Step = { k: string; t: string; tone: Tone; arrow?: number };
type Run = { label: string; endLabel: string; steps: Step[] };

/**
 * Two consecutive runs for the same seller. The first has to re-plan to close
 * the gap; the second starts from memory and is satisfied on the first attempt.
 * That difference is the whole argument of the section.
 */
const RUNS: Run[] = [
  {
    label: "run 1 · your first search — simulated trace",
    endLabel: "run 1 complete — memory updated",
    steps: [
      { k: "orchestrator", t: "goal accepted · ceiling €0", tone: "run" },
      { k: "requirements", t: "6 criteria compiled · 3 questions asked", tone: "ok", arrow: 0 },
      { k: "sourceintel", t: "34 candidate sources", tone: "ok" },
      { k: "strategy", t: "rung A — register + websites", tone: "ok" },
      { k: "acquisition", t: "412 companies · 63 named people", tone: "run" },
      { k: "entity", t: "397 companies · 58 dated roles", tone: "ok" },
      { k: "verification", t: "34 roles corroborated", tone: "run" },
      { k: "evaluator", t: "34 of 50 — not satisfied", tone: "warn", arrow: 1 },
      { k: "strategy", t: "re-plan → rung B (filings, job posts) ↺", tone: "warn" },
      { k: "acquisition", t: "+7 people · 22 signals", tone: "run" },
      { k: "verification", t: "corroborated ✓", tone: "ok" },
      { k: "evaluator", t: "41 of 50 — deliver + gap report", tone: "ok" },
      { k: "memory", t: "+6 sources · +397 companies · seller model v3", tone: "run", arrow: 2 },
    ],
  },
  {
    label: "run 2 · same seller, sharper model",
    endLabel: "run 2 complete — fewer steps, lower cost per qualified lead",
    steps: [
      { k: "orchestrator", t: "goal accepted · ceiling €0", tone: "run" },
      { k: "requirements", t: "seller model reused — 1 question", tone: "ok", arrow: 0 },
      { k: "strategy", t: "starts at rung B — from memory", tone: "ok" },
      { k: "acquisition", t: "473 companies · 96 people", tone: "run" },
      { k: "entity", t: "84% of companies reused", tone: "ok" },
      { k: "verification", t: "corroborated ✓", tone: "ok" },
      { k: "evaluator", t: "48 of 50 — satisfied first attempt", tone: "ok", arrow: 1 },
      { k: "memory", t: "reuse ↑ · cost per qualified lead ↓", tone: "run", arrow: 2 },
    ],
  },
];

const IDLE_LABEL = "live trace — simulated";
const TICK_MS = 640;
/** Beats the finished trace holds on its end label before the next run starts. */
const HOLD = 3;

function Icon({
  size = 18,
  stroke = INK,
  children,
}: {
  size?: number;
  stroke?: string;
  children: ReactNode;
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke={stroke}
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      style={{ display: "block", flex: "none" }}
      aria-hidden="true"
      focusable="false"
    >
      {children}
    </svg>
  );
}

/** The six specialised components between the objective and the verdict. */
const CELLS: { k: string; title: string; body: string; icon: ReactNode }[] = [
  {
    k: "requirements",
    title: "Scouting interview",
    body: "your brief → a seller model and testable lead criteria; every assumption is surfaced, never guessed",
    icon: (
      <Icon>
        <path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z" />
        <path d="M14 2v4a2 2 0 0 0 2 2h4" />
        <path d="M10 9H8" />
        <path d="M16 13H8" />
        <path d="M16 17H8" />
      </Icon>
    ),
  },
  {
    k: "sourceintel",
    title: "Source intelligence",
    body: "what each source holds, how it's accessed, on what legal basis, what it costs, when it breaks",
    icon: (
      <Icon>
        <circle cx="11" cy="11" r="8" />
        <path d="m21 21-4.3-4.3" />
      </Icon>
    ),
  },
  {
    k: "strategy",
    title: "Strategy",
    body: "scores search paths on yield, fit quality, freshness, cost, access and compliance",
    icon: (
      <Icon>
        <path d="M16 3h5v5" />
        <path d="M8 3H3v5" />
        <path d="M12 22v-8.3a4 4 0 0 0-1.172-2.872L3 3" />
        <path d="m15 9 6-6" />
      </Icon>
    ),
  },
  {
    k: "acquisition",
    title: "Acquisition & extraction",
    body: "registers, team pages, press, filings, job posts → structured claims",
    icon: (
      <Icon>
        <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
        <polyline points="7 10 12 15 17 10" />
        <line x1="12" x2="12" y1="15" y2="3" />
      </Icon>
    ),
  },
  {
    k: "entity",
    title: "Person & company resolution",
    body: "one company = one record (org.nr); one person = one dated role at one company, with the evidence attached",
    icon: (
      <Icon>
        <path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71" />
        <path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71" />
      </Icon>
    ),
  },
  {
    k: "verification",
    title: "Verification",
    body: "cross-checks the current role and the company fit against independent sources; circular corroboration is detected",
    icon: (
      <Icon>
        <path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1 1 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z" />
        <path d="m9 12 2 2 4-4" />
      </Icon>
    ),
  },
];

const MONO = "var(--font-mono)";

const BAND: CSSProperties = {
  border: `2px solid ${INK}`,
  padding: "16px 22px",
  display: "flex",
  alignItems: "baseline",
  gap: "12px 24px",
  flexWrap: "wrap",
  transition: "background 0.4s, opacity 0.4s",
};

const BAND_NAME: CSSProperties = {
  fontSize: 16,
  fontWeight: 800,
  letterSpacing: "0.08em",
  textTransform: "uppercase",
};

const BAND_GLOSS: CSSProperties = { fontSize: 15, color: ink(0.7), flex: 1 };

const ARROW: CSSProperties = {
  fontSize: 15,
  color: ink(0.45),
  padding: "5px 0 5px 22px",
  transition: "color 0.3s",
};

type Trace = {
  runIdx: number;
  /** The prototype's `archI`: -2 idles, -1 clears and titles the run, then steps. */
  i: number;
  label: string;
  statuses: Record<string, { t: string; tone: Tone }>;
  started: boolean;
};

const IDLE: Trace = { runIdx: 0, i: -2, label: IDLE_LABEL, statuses: {}, started: false };

/**
 * The architecture diagram with the trace running through it. A component lights
 * up as the run reaches it, everything else dims to 45%, the arrow it hands the
 * baton to turns accent, and the statuses accumulate down the page until the run
 * ends and the whole thing settles back for a few beats.
 *
 * Ported from the prototype's `archRuns` / `archTick`: 640ms a step, driven by an
 * observer on #system so it only runs while the section is on screen, and — like
 * `afterFx(false)` — never starts at all under reduced motion.
 */
export function SystemArchitecture() {
  const [trace, setTrace] = useState<Trace>(IDLE);

  useEffect(() => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const sys = document.getElementById("system");
    if (!sys) return;

    let timer: ReturnType<typeof setInterval> | undefined;
    const tick = () =>
      setTrace((p) => {
        const run = RUNS[p.runIdx];
        const i = p.i + 1;
        if (i === -1) return { ...p, i, label: run.label, statuses: {}, started: true };
        if (i < run.steps.length) {
          const st = run.steps[i];
          return { ...p, i, statuses: { ...p.statuses, [st.k]: { t: st.t, tone: st.tone } } };
        }
        if (i === run.steps.length) return { ...p, i, label: run.endLabel };
        if (i >= run.steps.length + HOLD)
          return { ...p, runIdx: (p.runIdx + 1) % RUNS.length, i: -2 };
        return { ...p, i };
      });

    const io = new IntersectionObserver(
      (entries) => {
        entries.forEach((e) => {
          if (e.isIntersecting) {
            if (!timer) timer = setInterval(tick, TICK_MS);
          } else {
            clearInterval(timer);
            timer = undefined;
          }
        });
      },
      { threshold: 0.2 },
    );
    io.observe(sys);

    return () => {
      io.disconnect();
      clearInterval(timer);
    };
  }, []);

  const run = RUNS[trace.runIdx];
  const step = trace.i >= 0 && trace.i < run.steps.length ? run.steps[trace.i] : null;
  const active = step?.k ?? null;
  const activeArrow = step?.arrow ?? null;

  /** Only the lit component keeps full opacity; before the loop ever runs the
   *  reveal controller owns opacity, so leave it alone. */
  const dim = (k: string) => (active ? (k === active ? 1 : 0.45) : trace.started ? 1 : undefined);
  const bg = (k: string) =>
    k === active
      ? k === "memory"
        ? ACCENT_TINT_STRONG
        : ACCENT_TINT
      : k === "memory"
        ? ACCENT_TINT
        : undefined;

  const status = (k: string, style: CSSProperties) => {
    const s = trace.statuses[k];
    return (
      <span
        style={{
          fontFamily: MONO,
          opacity: s ? 1 : 0,
          transition: "opacity 0.4s, color 0.4s",
          ...(s ? { color: TONES[s.tone] } : null),
          ...style,
        }}
      >
        {s?.t ?? ""}
      </span>
    );
  };

  const arrow = (n: number, reveal: string) => (
    <div
      data-reveal={reveal}
      style={{
        ...ARROW,
        ...(activeArrow === n ? { color: ACCENT, fontWeight: 700 } : null),
      }}
    >
      ↓
    </div>
  );

  return (
    <>
      <div
        data-reveal="3"
        style={{ display: "flex", gap: 10, alignItems: "center", margin: "0 0 14px" }}
      >
        <span
          style={{
            width: 8,
            height: 8,
            background: ACCENT,
            display: "inline-block",
            animation: "phiuto-caret 1.1s step-end infinite",
          }}
        />
        <span style={{ fontFamily: MONO, fontSize: 13, color: ink(0.6) }}>
          {trace.label}
        </span>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1fr", maxWidth: 1080 }}>
        <div
          data-reveal="0"
          style={{ ...BAND, background: bg("orchestrator"), opacity: dim("orchestrator") }}
        >
          <span style={{ display: "inline-flex", alignItems: "center", gap: 10 }}>
            <Icon size={19}>
              <circle cx="12" cy="12" r="10" />
              <circle cx="12" cy="12" r="6" />
              <circle cx="12" cy="12" r="2" />
            </Icon>
            <span style={BAND_NAME}>Orchestrator</span>
          </span>
          <span style={{ ...BAND_GLOSS, minWidth: 240 }}>
            owns the sales objective, the budget and the stopping rules — the only component that
            can decide to stop
          </span>
          {status("orchestrator", { fontSize: 12.5, whiteSpace: "nowrap" })}
        </div>

        {arrow(0, "0")}

        <div
          data-reveal="1"
          style={{
            borderTop: `1px solid ${DIVIDER}`,
            borderLeft: `1px solid ${DIVIDER}`,
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit,minmax(280px,1fr))",
          }}
        >
          {CELLS.map((c) => (
            <div
              key={c.k}
              style={{
                padding: "18px 20px",
                borderRight: `1px solid ${DIVIDER}`,
                borderBottom: `1px solid ${DIVIDER}`,
                transition: "background 0.4s, opacity 0.4s",
                background: bg(c.k),
                opacity: dim(c.k),
              }}
            >
              {c.icon}
              <div
                style={{
                  fontSize: 15,
                  fontWeight: 800,
                  letterSpacing: "0.06em",
                  textTransform: "uppercase",
                  margin: "10px 0 6px",
                }}
              >
                {c.title}
              </div>
              <div style={{ fontSize: 14.5, lineHeight: 1.5, color: ink(0.65) }}>
                {c.body}
              </div>
              {status(c.k, { display: "block", fontSize: 12, marginTop: 8, minHeight: 15 })}
            </div>
          ))}
        </div>

        {arrow(1, "1")}

        <div
          data-reveal="2"
          style={{ ...BAND, background: bg("evaluator"), opacity: dim("evaluator") }}
        >
          <span style={{ display: "inline-flex", alignItems: "center", gap: 10 }}>
            <Icon size={19}>
              <path d="m12 14 4-4" />
              <path d="M3.34 19a10 10 0 1 1 17.32 0" />
            </Icon>
            <span style={BAND_NAME}>Goal evaluator</span>
          </span>
          <span style={{ ...BAND_GLOSS, minWidth: 240 }}>
            qualifying · company_only · disqualified · undecidable — and “unattainable within
            constraints”, said out loud
          </span>
          {status("evaluator", { fontSize: 12.5, whiteSpace: "nowrap" })}
        </div>

        {arrow(2, "2")}

        <div
          data-reveal="2"
          style={{
            ...BAND,
            border: `2px solid ${ACCENT}`,
            justifyContent: "space-between",
            background: bg("memory"),
            opacity: dim("memory"),
          }}
        >
          <span style={{ display: "inline-flex", alignItems: "center", gap: 10 }}>
            <Icon size={19} stroke={DEEP}>
              <ellipse cx="12" cy="5" rx="9" ry="3" />
              <path d="M3 5V19A9 3 0 0 0 21 19V5" />
              <path d="M3 12A9 3 0 0 0 21 12" />
            </Icon>
            <span style={{ ...BAND_NAME, color: DEEP }}>Memory</span>
          </span>
          <span style={{ ...BAND_GLOSS, color: ink(0.75), minWidth: 260 }}>
            every run and every outcome you mark writes back — the seller model, strategies,
            failures, costs, source behaviour, resolved companies. Your second search starts smarter
            than your first.
          </span>
          {status("memory", { fontSize: 12.5, whiteSpace: "nowrap" })}
          <span
            style={{
              fontSize: 12,
              fontWeight: 800,
              letterSpacing: "0.1em",
              textTransform: "uppercase",
              color: ACCENT,
            }}
          >
            where it compounds
          </span>
        </div>
      </div>
    </>
  );
}
