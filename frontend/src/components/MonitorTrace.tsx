"use client";

import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";

const ACCENT = "#ec3013";
const INK = "#201e1d";
const DEEP = "#ae1800";

type Key =
  | "brief"
  | "universe"
  | "resolve"
  | "contact"
  | "verify"
  | "signals"
  | "send"
  | "queue"
  | "monitor";

type Tone = "run" | "ok" | "warn";
type Step = { k: Key; t: string; tone: Tone; arrow?: number };
type Run = { label: string; endLabel: string; steps: Step[] };

const TONES: Record<Tone, string> = { run: ACCENT, ok: INK, warn: DEEP };

/**
 * Two runs of the same brief, nineteen weeks apart. Run one builds the list.
 * Run two is a diff — two new companies, one employment edge changed, and a
 * person who now works somewhere else arriving back at the top of the queue
 * with her history attached. The second run is the product; the first is what
 * everyone else sells.
 */
const RUNS: Run[] = [
  {
    label: "week 1 · a new brief — simulated trace",
    endLabel: "week 1 complete — 211 people on the brief",
    steps: [
      { k: "brief", t: "4 criteria · editable", tone: "ok" },
      { k: "universe", t: "EDGAR · registries · ATS boards", tone: "run", arrow: 0 },
      { k: "universe", t: "184 companies, each with its evidence", tone: "ok" },
      { k: "resolve", t: "211 people — owner or practice manager", tone: "ok" },
      { k: "contact", t: "waterfall · charged on match only", tone: "run" },
      { k: "verify", t: "148 valid · 27 role_based · 21 catch_all · 15 unknown", tone: "warn" },
      { k: "signals", t: "31 dated events, each source-linked", tone: "ok" },
      { k: "queue", t: "ordered by fit × recency × contactability", tone: "ok", arrow: 1 },
      { k: "send", t: "SPF · DKIM · DMARC · PTR pass — 40/day", tone: "ok" },
      { k: "monitor", t: "211 people on the brief · per-field cadence", tone: "run", arrow: 2 },
    ],
  },
  {
    label: "week 19 · the same brief, running itself",
    endLabel: "week 19 — a diff, not a re-render · simulated",
    steps: [
      { k: "monitor", t: "the brief re-runs on its own schedule", tone: "run" },
      { k: "universe", t: "+2 companies entered the brief", tone: "ok", arrow: 0 },
      { k: "resolve", t: "1 employment edge changed", tone: "warn" },
      { k: "signals", t: "job_change — Maya Ortiz → Cedar Dental", tone: "warn" },
      { k: "contact", t: "address re-resolved at the new employer", tone: "ok" },
      { k: "verify", t: "valid · re-checked, not assumed", tone: "ok" },
      { k: "queue", t: "back at the top, with week 2 attached", tone: "run", arrow: 1 },
      { k: "monitor", t: "nothing was re-sent and nothing was dropped", tone: "ok", arrow: 2 },
    ],
  },
];

const IDLE_LABEL = "live trace — simulated";

type Status = { t: string; tone: Tone; on: boolean };

type TraceState = {
  runIdx: number;
  /** -2 idles a beat, -1 clears and titles the run, then one tick per step. */
  i: number;
  /** False until the first tick, while the reveal animation still owns opacity. */
  started: boolean;
  label: string;
  active: Key | null;
  arrow: number | null;
  statuses: Partial<Record<Key, Status>>;
};

const INITIAL: TraceState = {
  runIdx: 0,
  i: -2,
  started: false,
  label: IDLE_LABEL,
  active: null,
  arrow: null,
  statuses: {},
};

function tick(s: TraceState): TraceState {
  const run = RUNS[s.runIdx];
  const i = s.i + 1;

  if (i === -1) {
    // Fade the previous run's readouts out, keeping their text so they dissolve.
    const statuses: Partial<Record<Key, Status>> = {};
    (Object.keys(s.statuses) as Key[]).forEach((k) => {
      const st = s.statuses[k];
      if (st) statuses[k] = { ...st, on: false };
    });
    return { ...s, i, started: true, label: run.label, active: null, arrow: null, statuses };
  }

  if (i < run.steps.length) {
    const st = run.steps[i];
    return {
      ...s,
      i,
      started: true,
      active: st.k,
      arrow: st.arrow ?? null,
      statuses: { ...s.statuses, [st.k]: { t: st.t, tone: st.tone, on: true } },
    };
  }

  // The run has landed: drop the highlight, keep every readout on screen.
  if (i === run.steps.length) return { ...s, i, active: null, arrow: null, label: run.endLabel };

  // Three beats to read it, then hand over to the other run.
  if (i >= run.steps.length + 3) {
    return { ...s, i: -2, runIdx: (s.runIdx + 1) % RUNS.length };
  }
  return { ...s, i };
}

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
    <svg aria-hidden="true" focusable="false"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke={stroke}
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      style={{ display: "block", flex: "none" }}
    >
      {children}
    </svg>
  );
}

const CELLS: { k: Key; icon: ReactNode; title: string; desc: string }[] = [
  {
    k: "universe",
    icon: (
      <Icon>
        <circle cx="11" cy="11" r="8" />
        <path d="m21 21-4.3-4.3" />
      </Icon>
    ),
    title: "Company universe",
    desc: "registries, company sites, public ATS boards and press — read logged out, every one timestamped",
  },
  {
    k: "resolve",
    icon: (
      <Icon>
        <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
        <circle cx="9" cy="7" r="4" />
        <path d="M22 21v-2a4 4 0 0 0-3-3.87" />
      </Icon>
    ),
    title: "Who decides",
    desc: "the role that actually signs at this size of company — not a title filter that returns a VP who does not exist there",
  },
  {
    k: "contact",
    icon: (
      <Icon>
        <rect width="20" height="16" x="2" y="4" rx="2" />
        <path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7" />
      </Icon>
    ),
    title: "Address",
    desc: "a waterfall across several providers, charged only when one matches — never per lookup",
  },
  {
    k: "verify",
    icon: (
      <Icon>
        <path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1 1 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z" />
        <path d="m9 12 2 2 4-4" />
      </Icon>
    ),
    title: "Verification",
    desc: "a state, never a boolean — valid, catch-all, role, disposable, unknown — with a projected bounce before you export",
  },
  {
    k: "signals",
    icon: (
      <Icon>
        <path d="M2 12h4l3 8 4-16 3 8h6" />
      </Icon>
    ),
    title: "A reason to write",
    desc: "events with a date, a source URL and an expiry — a hire, a round, a new executive. If there is none, we say so",
  },
  {
    k: "send",
    icon: (
      <Icon>
        <path d="M14.536 21.686a.5.5 0 0 0 .937-.024l6.5-19a.496.496 0 0 0-.635-.635l-19 6.5a.5.5 0 0 0-.024.937l7.93 3.18a2 2 0 0 1 1.112 1.11z" />
        <path d="m21.854 2.147-10.94 10.939" />
      </Icon>
    ),
    title: "Sending",
    desc: "your mailbox, not a pool. Refuses to start until SPF, DKIM, DMARC and PTR resolve, and paces to the published limits",
  },
];

const BOX: CSSProperties = {
  border: `2px solid ${INK}`,
  padding: "16px 22px",
  display: "flex",
  alignItems: "baseline",
  gap: "12px 24px",
  flexWrap: "wrap",
  transition: "background 0.4s, opacity 0.4s",
};

const BOX_TITLE: CSSProperties = {
  fontSize: 16,
  fontWeight: 800,
  letterSpacing: "0.08em",
  textTransform: "uppercase",
};

const LEDE: CSSProperties = { display: "inline-flex", alignItems: "center", gap: 10 };

/**
 * The system, run as a trace. A step lights one component, dims the
 * rest and prints that component's readout; the readouts accumulate so the
 * finished frame is the whole run at a glance. Driven while the section is
 * in view, paused when it is not — and left at rest for reduced motion.
 */
export function MonitorTrace() {
  const [s, setS] = useState<TraceState>(INITIAL);
  const grid = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const sys = document.getElementById("system");
    if (!sys) return;

    /**
     * The scroll-reveal writes its own `opacity 0.65s … , transform 0.65s …`
     * curve plus a 0/110/220ms stagger onto every `data-reveal` node — which
     * on these boxes clobbers the `background 0.4s, opacity 0.4s` the trace
     * needs, so the highlight would snap on and the dimming would lag a third
     * of a beat behind the 640ms step. The prototype strips it in
     * `startArchLoop()`; this does the same, per step, so a reveal that lands
     * after the loop has started cannot re-stamp its delay.
     */
    const claim = () =>
      grid.current?.querySelectorAll<HTMLElement>("[data-arch],[data-arch-cell]").forEach((el) => {
        el.style.transitionDelay = "0ms";
        el.style.transition = "background 0.4s, opacity 0.4s";
      });

    const step = () => {
      claim();
      setS(tick);
    };

    let id: ReturnType<typeof setInterval> | undefined;
    const io = new IntersectionObserver(
      (entries) => {
        entries.forEach((e) => {
          if (e.isIntersecting) {
            if (id == null) {
              claim();
              id = setInterval(step, 640);
            }
          } else {
            clearInterval(id);
            id = undefined;
          }
        });
      },
      { threshold: 0.2 },
    );
    io.observe(sys);
    return () => {
      io.disconnect();
      clearInterval(id);
    };
  }, []);

  const opacityOf = (k: Key) =>
    !s.started ? undefined : s.active ? (k === s.active ? 1 : 0.45) : 1;

  const bgOf = (k: Key) =>
    s.active === k
      ? k === "monitor"
        ? "#ffe0d9"
        : "#fff2ef"
      : k === "monitor"
        ? "#fff2ef"
        : undefined;

  const statusOf = (k: Key, style: CSSProperties, block = false) => {
    const st = s.statuses[k];
    const Tag = block ? "div" : "span";
    return (
      <Tag
        data-arch-status
        style={{
          fontFamily: "var(--font-mono)",
          opacity: st?.on ? 1 : 0,
          transition: "opacity 0.4s, color 0.4s",
          ...(st ? { color: TONES[st.tone] } : null),
          ...style,
        }}
      >
        {st?.t ?? ""}
      </Tag>
    );
  };

  const arrowOf = (n: number, reveal: string) => (
    <div
      data-reveal={reveal}
      data-arch-arrow={n}
      style={{
        fontSize: 15,
        color: s.arrow === n ? ACCENT : "rgba(32,30,29,0.45)",
        ...(s.arrow === n ? { fontWeight: 700 } : null),
        padding: "5px 0 5px 22px",
        transition: "color 0.3s",
      }}
    >
      ↓
    </div>
  );

  const BOX_STATUS: CSSProperties = { fontSize: 12.5, whiteSpace: "nowrap" };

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
        <span
          data-arch="tracelabel"
          style={{ fontFamily: "var(--font-mono)", fontSize: 13, color: "rgba(32,30,29,0.6)" }}
        >
          {s.label}
        </span>
      </div>

      <div ref={grid} style={{ display: "grid", gridTemplateColumns: "1fr", maxWidth: 1080 }}>
        <div
          data-reveal="0"
          data-arch="brief"
          style={{ ...BOX, background: bgOf("brief"), opacity: opacityOf("brief") }}
        >
          <span style={LEDE}>
            <Icon size={19}>
              <path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z" />
              <path d="M14 2v4a2 2 0 0 0 2 2h4" />
              <path d="M16 13H8" />
              <path d="M16 17H8" />
            </Icon>
            <span style={BOX_TITLE}>The brief</span>
          </span>
          <span style={{ fontSize: 15, color: "rgba(32,30,29,0.7)", flex: 1, minWidth: "min(240px,100%)" }}>
            the saved object everything else hangs off — who you sell to, in plain English, edited
            by you and re-run on its own schedule
          </span>
          {statusOf("brief", BOX_STATUS)}
        </div>

        {arrowOf(0, "0")}

        <div
          data-reveal="1"
          style={{
            borderTop: "1px solid rgba(32,30,29,0.4)",
            borderLeft: "1px solid rgba(32,30,29,0.4)",
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit,minmax(min(280px,100%),1fr))",
          }}
        >
          {CELLS.map((c) => (
            <div
              key={c.k}
              data-arch-cell
              style={{
                padding: "18px 20px",
                borderRight: "1px solid rgba(32,30,29,0.4)",
                borderBottom: "1px solid rgba(32,30,29,0.4)",
                transition: "background 0.4s, opacity 0.4s",
                background: bgOf(c.k),
                opacity: opacityOf(c.k),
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
              <div style={{ fontSize: 14.5, lineHeight: 1.5, color: "rgba(32,30,29,0.65)" }}>
                {c.desc}
              </div>
              {statusOf(c.k, { fontSize: 12, marginTop: 8, minHeight: 15 }, true)}
            </div>
          ))}
        </div>

        {arrowOf(1, "1")}

        <div
          data-reveal="2"
          data-arch="queue"
          style={{ ...BOX, background: bgOf("queue"), opacity: opacityOf("queue") }}
        >
          <span style={LEDE}>
            <Icon size={19}>
              <path d="m12 14 4-4" />
              <path d="M3.34 19a10 10 0 1 1 17.32 0" />
            </Icon>
            <span style={BOX_TITLE}>Priority queue</span>
          </span>
          <span style={{ fontSize: 15, color: "rgba(32,30,29,0.7)", flex: 1, minWidth: "min(240px,100%)" }}>
            fit × recency-weighted signal × contactability — and it decays on its own, because a
            queue that does not decay is just a list again
          </span>
          {statusOf("queue", BOX_STATUS)}
        </div>

        {arrowOf(2, "2")}

        <div
          data-reveal="2"
          data-arch="monitor"
          style={{
            ...BOX,
            border: `2px solid ${ACCENT}`,
            justifyContent: "space-between",
            background: bgOf("monitor"),
            opacity: opacityOf("monitor"),
          }}
        >
          <span style={LEDE}>
            <Icon size={19} stroke={DEEP}>
              <ellipse cx="12" cy="5" rx="9" ry="3" />
              <path d="M3 5V19A9 3 0 0 0 21 19V5" />
              <path d="M3 12A9 3 0 0 0 21 12" />
            </Icon>
            <span style={{ ...BOX_TITLE, color: DEEP }}>The monitor</span>
          </span>
          <span style={{ fontSize: 15, color: "rgba(32,30,29,0.75)", flex: 1, minWidth: "min(260px,100%)" }}>
            the brief keeps running. Every field has its own refresh cadence, and every run returns
            a diff — what moved, what entered, what expired — never the same rows again.
          </span>
          {statusOf("monitor", BOX_STATUS)}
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
