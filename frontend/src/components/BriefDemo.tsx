"use client";

import { useEffect, useState } from "react";

const ACCENT = "#ec3013";
const INK = "#201e1d";
const DEEP = "#ae1800";
const MONO = "var(--font-mono)";

type Phase =
  | "typing"
  | "reading"
  | "brief"
  | "briefOk"
  | "matching"
  | "people"
  | "contact"
  | "states"
  | "signal"
  | "approval"
  | "sending"
  | "quiet"
  | "changed"
  | "done";

type LogLine = { a: string; m: string; g: string; gc: string };
type Step = { d: number; ph?: Phase; watched?: number; week?: number; log?: LogLine };

/** The three shapes of the one input: a URL, a sentence, or your own customers. */
const INPUTS = [
  "https://our-scheduling-app.com",
  "We sell HIPAA-compliant scheduling to 5–30 provider dental groups in the US Midwest.",
  "Companies like our three best customers — list attached.",
];

/**
 * One full life of a list: input → an editable brief → companies with their
 * evidence → the person who decides → a contact with a state rather than a
 * checkmark → a dated reason to write → a gated send. And then the part that
 * is the whole product: it does not stop. Week 6 is quiet. In week 19 someone
 * changes employer and returns to the top of the queue with their history.
 *
 * `d` is the dwell in 40ms ticks.
 */
const SCRIPT: Step[] = [
  { d: 8, ph: "reading" },
  { d: 15, log: { a: "Read", m: "the site — what you sell, and who signs for it", g: "✓", gc: INK } },
  { d: 22, ph: "brief" },
  {
    d: 16,
    ph: "briefOk",
    log: { a: "Brief", m: "saved — editable in plain English, and it is what everything hangs off", g: "✓", gc: ACCENT },
  },
  {
    d: 20,
    ph: "matching",
    log: { a: "Match", m: "EDGAR · registries · ATS boards · company sites — logged out", g: "…", gc: ACCENT },
  },
  {
    d: 18,
    watched: 184,
    log: { a: "Companies", m: "184 — each carrying the sentence that matched it", g: "✓", gc: INK },
  },
  {
    d: 20,
    ph: "people",
    log: { a: "Person", m: "the owner or practice manager — not a VP of Marketing who isn't there", g: "✓", gc: INK },
  },
  {
    d: 18,
    ph: "contact",
    watched: 211,
    log: { a: "Contact", m: "waterfall across four providers — it stops at the first match", g: "…", gc: ACCENT },
  },
  { d: 30, ph: "states" },
  {
    d: 20,
    ph: "signal",
    log: { a: "Status", m: "projected bounce 2.1% — shown before it costs you anything", g: "✓", gc: INK },
  },
  {
    d: 22,
    log: { a: "Reason", m: "Cedar Dental posted for a front-desk lead 6 days ago — source linked", g: "✓", gc: ACCENT },
  },
  { d: 26, ph: "approval" },
  {
    d: 20,
    ph: "sending",
    log: { a: "Send", m: "SPF · DKIM · DMARC · PTR resolve — 40/day, no tracking pixel", g: "✓", gc: INK },
  },
  {
    d: 26,
    ph: "quiet",
    week: 6,
    log: { a: "Monitor", m: "week 6 — 112 did not reply. Nothing is dropped; the brief keeps running.", g: "◦", gc: "rgba(32,30,29,0.5)" },
  },
  {
    d: 30,
    ph: "changed",
    week: 19,
    watched: 211,
    log: { a: "Job change", m: "week 19 — Maya Ortiz is now VP Operations at Cedar Dental Group", g: "↺", gc: DEEP },
  },
  { d: 34, ph: "done" },
  { d: 150 },
];

const PHASE_LABEL: Record<Phase, string> = {
  typing: "Describe what you sell",
  reading: "Reading",
  brief: "Drafting the brief",
  briefOk: "Brief saved",
  matching: "Matching",
  people: "Resolving the buyer",
  contact: "Finding the address",
  states: "Verifying",
  signal: "Finding a reason to write",
  approval: "Awaiting your approval",
  sending: "Sending — paced",
  quiet: "The brief keeps running",
  changed: "Something changed",
  done: "↺ Back at the top of your queue",
};

/** Which of the five header pips are lit. */
const STAGE_INDEX: Record<Phase, number> = {
  typing: 0,
  reading: 0,
  brief: 0,
  briefOk: 0,
  matching: 1,
  people: 1,
  contact: 2,
  states: 2,
  signal: 2,
  approval: 3,
  sending: 3,
  quiet: 4,
  changed: 4,
  done: 4,
};

/** The brief, as the reviewable object the user edits — not a prompt. */
const BRIEF_CHIPS = [
  "dental groups",
  "5–30 providers",
  "US Midwest",
  "hiring front-desk or ops",
];

type State = {
  phase: Phase;
  gi: number;
  chars: number;
  si: number;
  wait: number;
  log: LogLine[];
  watched: number;
  week: number;
};

const INITIAL: State = {
  phase: "typing",
  gi: 0,
  chars: 0,
  si: -1,
  wait: 0,
  log: [],
  watched: 0,
  week: 1,
};

/** The end state, shown when the visitor has asked for reduced motion. */
const RESTING: State = {
  ...INITIAL,
  phase: "done",
  chars: INPUTS[0].length,
  si: SCRIPT.length - 1,
  log: SCRIPT.flatMap((s) => (s.log ? [s.log] : [])),
  watched: 211,
  week: 19,
};

function applyStep(s: State, i: number): State {
  const st = SCRIPT[i];
  return {
    ...s,
    si: i,
    wait: 0,
    ...(st.ph ? { phase: st.ph } : null),
    ...(st.watched != null ? { watched: st.watched } : null),
    ...(st.week != null ? { week: st.week } : null),
    ...(st.log ? { log: s.log.concat([st.log]) } : null),
  };
}

function tick(s: State): State {
  if (s.phase === "typing") {
    const input = INPUTS[s.gi];
    if (s.chars < input.length) return { ...s, chars: s.chars + 2 };
    return applyStep(s, 0);
  }
  if (s.wait + 1 >= SCRIPT[s.si].d) {
    if (s.si + 1 < SCRIPT.length) return applyStep(s, s.si + 1);
    return { ...INITIAL, gi: (s.gi + 1) % INPUTS.length };
  }
  return { ...s, wait: s.wait + 1 };
}

const CAPS: React.CSSProperties = {
  fontSize: 12,
  fontWeight: 800,
  letterSpacing: "0.14em",
  textTransform: "uppercase",
};

const CHIP: React.CSSProperties = {
  border: "1px solid rgba(32,30,29,0.4)",
  padding: "7px 12px",
  fontFamily: MONO,
  fontSize: 12.5,
  fontWeight: 700,
};

/** The verification states, as they read in the demo's own output. */
const STATE_CHIPS: { t: string; n: string; c: string }[] = [
  { t: "valid", n: "148", c: INK },
  { t: "catch_all", n: "21", c: DEEP },
  { t: "role_based", n: "27", c: DEEP },
  { t: "unknown", n: "15", c: "rgba(32,30,29,0.5)" },
];

export function BriefDemo() {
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
    s.phase === "typing" || s.phase === "reading" || s.phase === "brief" || s.phase === "briefOk";
  const watching = s.phase === "quiet" || s.phase === "changed" || s.phase === "done";

  const stageIdx = STAGE_INDEX[s.phase] ?? 0;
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
      {/* header — stage pips and the phase readout */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 12,
          padding: "14px 20px",
          borderBottom: "1px solid rgba(32,30,29,0.4)",
        }}
      >
        <span style={CAPS}>One input</span>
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
              textAlign: "right",
              color: preRun ? "rgba(32,30,29,0.55)" : ACCENT,
            }}
          >
            {PHASE_LABEL[s.phase]}
          </span>
        </span>
      </div>

      {/* the input — typed in, with a blinking caret */}
      <div style={{ padding: 20, borderBottom: "1px solid rgba(32,30,29,0.25)" }}>
        <div style={{ ...CAPS, color: "rgba(32,30,29,0.55)", margin: "0 0 10px" }}>
          A URL, a sentence, or your best customers
        </div>
        <div
          data-fluid-h
          style={{ fontSize: 17, fontWeight: 600, lineHeight: 1.45, height: 76, overflow: "hidden" }}
        >
          {INPUTS[s.gi].slice(0, s.chars)}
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
        <div style={{ ...CAPS, color: "rgba(32,30,29,0.55)" }}>
          {watching ? "The list, still running" : preRun ? "The brief" : "Building the list"}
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

        {(s.phase === "brief" || s.phase === "briefOk") && (
          <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
            {BRIEF_CHIPS.map((c) => (
              <span
                key={c}
                style={{
                  ...CHIP,
                  ...(s.phase === "briefOk"
                    ? { border: `1px solid ${ACCENT}`, background: ACCENT, color: "#f3f2f2" }
                    : null),
                }}
              >
                {c}
              </span>
            ))}
            <span style={{ fontSize: 12.5, color: "rgba(32,30,29,0.55)" }}>edit any of it</span>
          </div>
        )}

        {s.phase === "states" && (
          <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
            {STATE_CHIPS.map((c) => (
              <span key={c.t} style={{ ...CHIP, color: c.c }}>
                {c.n} {c.t}
              </span>
            ))}
            <span style={{ fontSize: 12.5, color: "rgba(32,30,29,0.55)" }}>
              a state, not a checkmark
            </span>
          </div>
        )}

        {s.phase === "approval" && (
          <div style={{ display: "flex", alignItems: "center", gap: 14, flexWrap: "wrap" }}>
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
              Approve — 184 companies · 211 people
            </span>
            <span style={{ fontSize: 12.5, color: "rgba(32,30,29,0.55)" }}>
              nothing sends before you say so
            </span>
          </div>
        )}

        {s.phase === "done" && (
          <div
            style={{
              border: `2px solid ${ACCENT}`,
              background: "#fff2ef",
              padding: "12px 14px",
              animation: "phiuto-rise 0.45s ease both",
            }}
          >
            <div style={{ ...CAPS, letterSpacing: "0.08em", color: ACCENT }}>
              Back at the top of your queue
            </div>
            <div style={{ fontSize: 13, color: "rgba(32,30,29,0.75)", marginTop: 5, lineHeight: 1.45 }}>
              With everything you already know about her attached — what you sent in week 2, what
              she said, and the new company&apos;s brief match.
            </div>
          </div>
        )}
      </div>

      {/* what is on the brief, and for how long */}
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
            On the brief
          </span>
          <span
            style={{
              fontSize: 16,
              fontWeight: 800,
              color: watching ? ACCENT : INK,
              transition: "color 0.3s",
            }}
          >
            {s.watched} people
          </span>
        </div>
        <div style={{ height: 6, background: "rgba(32,30,29,0.15)" }}>
          <div
            style={{
              height: 6,
              background: ACCENT,
              width: `${Math.min(100, (s.watched / 211) * 100)}%`,
              transition: "width 0.4s linear",
            }}
          />
        </div>
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            gap: 12,
            fontSize: 13,
            color: "rgba(32,30,29,0.55)",
          }}
        >
          <span>week {s.week}</span>
          <span>the brief never finishes — simulated run</span>
        </div>
      </div>
    </div>
  );
}
