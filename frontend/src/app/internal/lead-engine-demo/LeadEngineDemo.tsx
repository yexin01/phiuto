"use client";

import { useEffect, useId, useMemo, useRef, useState, type CSSProperties, type ReactNode, type RefObject } from "react";

import { Section } from "@/components/Section";
import { CUT, GRAPHITE, INK, INK_2, PENCIL, ink } from "@/lib/tokens";

import { BriefTurnBody, briefSummary, INITIAL_BRIEF, TURN_LABELS, type BriefState } from "./BriefTurnBody";
import { ConversationsPanel } from "./ConversationsPanel";
import { CustomerSuccessPanel } from "./CustomerSuccessPanel";
import {
  FLEET,
  JOURNEY,
  PLANS,
  SAMPLE_URL,
  buildLeads,
  planByKey,
  runFindings,
  taskCompany,
  taskFor,
  type PlanDef,
  type PlanKey,
} from "./data";
import { DealsPanel } from "./DealsPanel";
import { HomePanel } from "./HomePanel";
import { LeadsPanel } from "./LeadsPanel";
import { OutreachPanel } from "./OutreachPanel";
import { SequencePanel } from "./SequencePanel";
import { TeamDetail } from "./TeamDetail";
import { ToolsPanel } from "./ToolsPanel";
import { TrackingPanel } from "./TrackingPanel";
import { CAPS, CARD, DIVIDER, FieldLabel, HAIRLINE, Illustrative, SR_ONLY, StateMark, StatTile, type StepState } from "./ui";
import { RUN_DURATION_MS, useRunTerritory } from "./useRunTerritory";

const LEAD_COUNT = 18;

/** The run's illustrative wall time, which the eight-second animation stands for. */
const WALL_SECONDS = 6 * 60 + 12;
/** A feed line lands every 700ms of run time; the list keeps the newest seven. */
const FEED_EVERY_MS = 700;
const FEED_MAX = 7;

/** An explicit `behavior` beats the CSS reduced-motion override, so read the preference here. */
function scrollTo(ref: RefObject<HTMLDivElement | null>) {
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const el = ref.current;
  if (!el) return;
  // Vertical only. `scrollIntoView` also scrolls sideways when the document is momentarily wider than the
  // screen (a stage being swapped), and at 320px that left the page 9px off to the left with the first
  // letters of every line cropped.
  const top = el.getBoundingClientRect().top + scrollY - (parseFloat(getComputedStyle(el).scrollMarginTop) || 0);
  window.scrollTo({ top: Math.max(0, top), left: 0, behavior: calm ? "auto" : "smooth" });
}

/* ── the page's type ──────────────────────────────────────────────────── */

/** Stage rhythm: tighter than the marketing pages. This is a tool, not a pitch. */
const STAGE_PAD = "clamp(64px, 8vw, 112px) var(--page-pad)";

const H2: CSSProperties = {
  fontSize: "clamp(28px, 3vw, 42px)",
  fontWeight: 540,
  lineHeight: 1.08,
  letterSpacing: "-0.022em",
  margin: 0,
  maxWidth: "26ch",
};

/** The stage number, set beside its heading in the margin: graphite, tabular, small. */
const NUMERAL: CSSProperties = {
  fontFamily: "var(--font-sans)",
  fontSize: 15,
  fontWeight: 650,
  color: GRAPHITE,
  fontVariantNumeric: "tabular-nums",
};

/** Set prose: the scout's proposals and findings are claims, so they are Literata. */
const PROSE: CSSProperties = {
  fontFamily: "var(--font-serif)",
  fontSize: "clamp(18px, 1.45vw, 20px)",
  lineHeight: 1.6,
  color: INK,
};

/** A small sans heading inside a panel. */
const PANEL_H3: CSSProperties = {
  fontFamily: "var(--font-sans)",
  fontSize: 15,
  fontWeight: 650,
  lineHeight: 1.3,
  letterSpacing: 0,
  margin: 0,
};

/** Lands a smooth scroll below the sticky slug line instead of under it. */
const ANCHOR: CSSProperties = { scrollMarginTop: "calc(var(--nav-h) + 20px)" };

const KIND_LABEL: Record<string, string> = {
  seed: "Seed",
  filter: "Filter",
  signal: "Signal",
  merge: "Merge",
  enrich: "Enrich",
  score: "Score",
  crosscheck: "Cross-check",
  verify: "Verify",
};

/**
 * One stage of the job. The heading carries a graphite numeral beside it
 * (the stages are a real sequence); nothing sits above the heading.
 */
function Stage({
  n,
  title,
  anchor,
  id,
  children,
}: {
  n?: number | undefined;
  title: ReactNode;
  anchor?: RefObject<HTMLDivElement | null> | undefined;
  id?: string | undefined;
  children: ReactNode;
}) {
  return (
    <Section {...(id ? { id } : {})} padding={STAGE_PAD}>
      <div ref={anchor} style={ANCHOR} />
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "2.4rem minmax(0, 1fr)",
          alignItems: "baseline",
          marginBottom: "clamp(26px, 3.2vw, 40px)",
        }}
      >
        <span aria-hidden="true" style={NUMERAL}>
          {n ?? ""}
        </span>
        <h2 style={H2}>{title}</h2>
      </div>
      {children}
    </Section>
  );
}

/* ── the journey ──────────────────────────────────────────────────────── */

/**
 * Where the job stands, in five steps. Not a control: nothing here is
 * clickable, it only reports. Done steps carry an ink tick, the step in hand
 * an ink ring, the rest wait in graphite.
 */
function Journey({ states }: { states: StepState[] }) {
  const id = useId();
  return (
    <div>
      <p id={id} style={{ ...CAPS, fontSize: 13.5, margin: "0 0 10px", maxWidth: "28ch" }}>
        First contact to a qualified pipeline, in one place
      </p>
      <ol aria-labelledby={id} style={{ listStyle: "none", margin: 0, padding: 0 }}>
        {JOURNEY.map((label, i) => {
          const s = states[i] ?? "queued";
          return (
            <li
              key={label}
              aria-current={s === "live" ? "step" : undefined}
              style={{
                display: "grid",
                gridTemplateColumns: "18px 1.3rem minmax(0, 1fr)",
                alignItems: "center",
                gap: 10,
                minHeight: 40,
                borderTop: i ? `1px solid ${HAIRLINE}` : undefined,
              }}
            >
              <StateMark state={s} />
              <span style={{ ...NUMERAL, fontSize: 13.5 }}>{i + 1}</span>
              <span style={{ fontSize: 15, fontWeight: s === "live" ? 650 : 450, color: s === "queued" ? GRAPHITE : INK }}>
                {label}
                {s === "done" ? <span style={SR_ONLY}>, done</span> : null}
              </span>
            </li>
          );
        })}
      </ol>
    </div>
  );
}

/* ── the fleet, compact ───────────────────────────────────────────────── */

function Leader() {
  return (
    <span
      aria-hidden="true"
      style={{ flex: 1, minWidth: 16, borderBottom: `1px dotted ${DIVIDER}`, transform: "translateY(-5px)" }}
    />
  );
}

/** The six functions as a ruled roster: name and headcount, what it does, the rule it keeps. */
function FleetRoster() {
  const total = FLEET.reduce((s, f) => s + f.n, 0);
  return (
    <div>
      <p style={{ ...CAPS, fontSize: 13.5, margin: "0 0 10px" }}>The fleet, {total} agents</p>
      <ul style={{ listStyle: "none", margin: 0, padding: 0, borderTop: `1px solid ${DIVIDER}` }}>
        {FLEET.map((f) => (
          <li
            key={f.key}
            data-stack-sm
            style={{
              display: "grid",
              gridTemplateColumns: "minmax(0, 15rem) minmax(0, 1fr) minmax(0, 1fr)",
              gap: "4px clamp(20px, 3vw, 44px)",
              alignItems: "baseline",
              padding: "15px 0",
              borderBottom: `1px solid ${HAIRLINE}`,
            }}
          >
            <div style={{ display: "flex", alignItems: "baseline", gap: 8, minWidth: 0 }}>
              <span style={{ fontFamily: "var(--font-serif)", fontSize: 18, fontWeight: 540, letterSpacing: "-0.01em" }}>{f.title}</span>
              <Leader />
              <span style={{ fontSize: 15, fontWeight: 650, fontVariantNumeric: "tabular-nums" }}>{f.n}</span>
            </div>
            <p style={{ fontSize: 15, lineHeight: 1.5, color: INK_2, margin: 0 }}>{f.blurb}</p>
            <p style={{ fontFamily: "var(--font-serif)", fontSize: 15.5, fontStyle: "italic", lineHeight: 1.5, color: INK, margin: 0 }}>
              &ldquo;{f.rule}&rdquo;
            </p>
          </li>
        ))}
      </ul>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          gap: 16,
          paddingTop: 12,
          borderTop: `1px solid ${DIVIDER}`,
          marginTop: -1,
          fontSize: 14.5,
          fontWeight: 650,
          fontVariantNumeric: "tabular-nums",
        }}
      >
        <span>In all</span>
        <span>{total}</span>
      </div>
    </div>
  );
}

/* ── the brief's index ────────────────────────────────────────────────── */

/**
 * The six turns of the brief, in order. A finished turn is a button that
 * reopens it; the turn in hand is marked; the rest wait.
 */
function BriefIndex({
  turn,
  brief,
  onReopen,
}: {
  turn: number;
  brief: BriefState;
  onReopen: (i: number) => void;
}) {
  return (
    <ol aria-label="The six turns of the brief" style={{ listStyle: "none", margin: 0, padding: 0, borderTop: `1px solid ${DIVIDER}` }}>
      {TURN_LABELS.map((label, i) => {
        const s: StepState = i < turn ? "done" : i === turn ? "live" : "queued";
        const row: CSSProperties = {
          display: "grid",
          gridTemplateColumns: "18px minmax(0, 1fr) auto",
          alignItems: "start",
          columnGap: 10,
          width: "100%",
          minHeight: 48,
          padding: "12px 6px 12px 2px",
          textAlign: "left",
          fontFamily: "var(--font-sans)",
          color: INK,
        };
        const body = (
          <>
            <span style={{ paddingTop: 2 }}>
              <StateMark state={s} />
            </span>
            <span style={{ minWidth: 0 }}>
              <span style={{ display: "block", fontSize: 14.5, fontWeight: s === "queued" ? 450 : 650, color: s === "queued" ? GRAPHITE : INK }}>
                {label}
              </span>
              {s === "done" ? (
                <span
                  style={{
                    display: "block",
                    fontSize: 13.5,
                    lineHeight: 1.45,
                    color: GRAPHITE,
                    marginTop: 2,
                    overflow: "hidden",
                    textOverflow: "ellipsis",
                    whiteSpace: "nowrap",
                  }}
                >
                  {briefSummary(i, brief)}
                </span>
              ) : null}
            </span>
            {s === "done" ? (
              <span
                style={{
                  fontSize: 13.5,
                  fontWeight: 550,
                  textDecoration: "underline",
                  textDecorationColor: DIVIDER,
                  textUnderlineOffset: "0.3em",
                }}
              >
                Change
              </span>
            ) : s === "live" ? (
              <span style={{ fontSize: 13.5, color: GRAPHITE }}>Now</span>
            ) : (
              <span />
            )}
          </>
        );
        return (
          <li key={label} aria-current={s === "live" ? "step" : undefined} style={{ borderBottom: `1px solid ${HAIRLINE}` }}>
            {s === "done" ? (
              <button type="button" className="row-hover" onClick={() => onReopen(i)} style={{ ...row, border: 0, cursor: "pointer" }}>
                {body}
              </button>
            ) : (
              <div style={row}>{body}</div>
            )}
          </li>
        );
      })}
    </ol>
  );
}

/* ── the run ──────────────────────────────────────────────────────────── */

type FeedLine = { i: number; time: string; text: string };

function clock(ms: number): string {
  const s = Math.round((ms / RUN_DURATION_MS) * WALL_SECONDS);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/**
 * The feed is derived from run time rather than kept by its own interval:
 * it pauses when the run pauses, and a reduced-motion run lands on its last
 * seven lines at once. Each line is seeded by its index, so it never changes
 * once written.
 */
function feedAt(plan: PlanDef, progress: number): FeedLine[] {
  const count = progress <= 0 ? 0 : Math.floor((progress * RUN_DURATION_MS) / FEED_EVERY_MS) + 1;
  const out: FeedLine[] = [];
  for (let i = count - 1; i >= Math.max(0, count - FEED_MAX); i--) {
    const node = plan.nodes[i % plan.nodes.length];
    if (!node) continue;
    const r = () => ((i * 7919 + 13) % 97) / 97;
    out.push({ i, time: clock(i * FEED_EVERY_MS), text: taskFor(node.kind, node.source, taskCompany(i), r) });
  }
  return out;
}

/** The canvas's key, drawn as the canvas draws it. */
function Key({ kind }: { kind: "probed" | "hit" | "dead" | "open" | "scout" }) {
  return (
    <svg width={12} height={12} viewBox="0 0 12 12" aria-hidden="true" style={{ flex: "none" }}>
      {kind === "probed" ? (
        <rect x={4} y={4} width={4} height={4} fill={INK} />
      ) : kind === "hit" ? (
        <rect x={2.5} y={2.5} width={7} height={7} fill={PENCIL} />
      ) : kind === "dead" ? (
        <path d="M3 3L9 9M9 3L3 9" stroke={CUT} strokeWidth={1.5} />
      ) : kind === "open" ? (
        <rect x={3.5} y={3.5} width={5} height={5} fill="none" stroke={ink(0.5)} strokeWidth={1} />
      ) : (
        <>
          <circle cx={6} cy={6} r={4.6} fill="none" stroke={INK} strokeWidth={1.5} />
          <circle cx={6} cy={6} r={1.4} fill={INK} />
        </>
      )}
    </svg>
  );
}

/**
 * The run, on the board: the territory on a sheet with its counters and key,
 * then the squad and the live feed as two sheets beside it. Stats reach this
 * component at ~10Hz and stop here; the stages above and below do not
 * re-render with them.
 */
function RunBoard({
  plan,
  running,
  runDone,
  minConf,
  onDone,
  onSeeLeads,
}: {
  plan: PlanDef;
  running: boolean;
  runDone: boolean;
  minConf: number;
  onDone: () => void;
  onSeeLeads: () => void;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const stats = useRunTerritory(canvasRef, running, LEAD_COUNT, onDone);
  const squadId = useId();
  const feedId = useId();
  const notesId = useId();

  const pct = Math.round(stats.progress * 100);
  const seen = Math.round(stats.probed * 20.3);
  const qualified = runDone ? LEAD_COUNT : Math.round(stats.progress * LEAD_COUNT * 0.7);
  const feed = useMemo(() => feedAt(plan, stats.progress), [plan, stats.progress]);
  const pad = "clamp(16px, 2vw, 24px)";
  const gap = "clamp(12px, 1.6vw, 20px)";

  const counters: { label: string; value: string; key?: "probed" | "hit" | "dead" }[] = [
    { label: "Companies seen", value: seen.toLocaleString("en-US"), key: "probed" },
    { label: "Live signals", value: String(stats.hits), key: "hit" },
    { label: "Dead ends", value: String(stats.dead), key: "dead" },
    { label: "Qualified", value: String(qualified) },
  ];

  return (
    <>
      <div className="board" style={{ padding: gap, borderRadius: 2 }}>
        <div className="sheet" style={{ borderRadius: 2, overflow: "hidden" }}>
          <div style={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: "6px 12px", padding: `14px ${pad}` }}>
            <StateMark state={runDone ? "done" : "live"} />
            <span style={{ fontSize: 15, fontWeight: 650 }}>{runDone ? "All 100 agents reported back" : "Live"}</span>
            {runDone ? null : <span style={{ fontSize: 15, color: INK_2 }}>5 scouts on 140 sources</span>}
            <span style={{ marginLeft: "auto", fontSize: 14, fontWeight: 650, fontVariantNumeric: "tabular-nums" }}>{pct}%</span>
          </div>
          <div aria-hidden="true" style={{ height: 2, background: HAIRLINE, overflow: "hidden" }}>
            <div
              style={{
                height: "100%",
                width: "100%",
                background: INK,
                transformOrigin: "0 50%",
                transform: `scaleX(${pct / 100})`,
                transition: "transform 120ms linear",
              }}
            />
          </div>
          <canvas
            ref={canvasRef}
            role="img"
            aria-label={`Simulated agent run: ${stats.hits} hits and ${stats.dead} dead ends across ${stats.probed} probed sources.`}
            style={{ display: "block", width: "100%", height: "min(46vh, 380px)" }}
          />
          <div style={{ display: "flex", flexWrap: "wrap", borderTop: `1px solid ${HAIRLINE}`, marginLeft: -1 }}>
            {counters.map((c) => (
              <div key={c.label} style={{ flex: "1 1 120px", borderLeft: `1px solid ${HAIRLINE}`, padding: `14px ${pad} 16px` }}>
                <div style={{ ...CAPS, display: "flex", alignItems: "center", gap: 7 }}>
                  {c.key ? <Key kind={c.key} /> : null}
                  {c.label}
                </div>
                <div
                  data-num
                  style={{
                    fontFamily: "var(--font-serif)",
                    fontSize: 28,
                    fontWeight: 480,
                    lineHeight: 1.15,
                    letterSpacing: "-0.012em",
                    fontVariantNumeric: "tabular-nums lining-nums",
                    marginTop: 4,
                  }}
                >
                  {c.value}
                </div>
              </div>
            ))}
          </div>
          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              alignItems: "center",
              gap: "6px 18px",
              padding: `10px ${pad}`,
              borderTop: `1px solid ${HAIRLINE}`,
              fontSize: 12.5,
              color: GRAPHITE,
            }}
          >
            <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
              <Key kind="open" /> Not probed yet
            </span>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
              <Key kind="scout" /> Scout
            </span>
            <span style={{ marginLeft: "auto" }}>
              <Illustrative />
            </span>
          </div>
        </div>

        <div style={{ display: "flex", flexWrap: "wrap", gap, marginTop: gap }}>
          <section aria-labelledby={squadId} className="sheet" style={{ flex: "1 1 320px", minWidth: 0, borderRadius: 2, padding: pad }}>
            <h3 id={squadId} style={{ ...PANEL_H3, marginBottom: 10 }}>
              The squad, in order
            </h3>
            <ol style={{ listStyle: "none", margin: 0, padding: 0, borderTop: `1px solid ${HAIRLINE}` }}>
              {plan.nodes.map((n, i) => {
                const len = plan.nodes.length;
                const local = Math.min(1, Math.max(0, (stats.progress - i / len) * len));
                const state: StepState = runDone || local >= 1 ? "done" : local > 0 ? "live" : "queued";
                return (
                  <li
                    key={n.title}
                    style={{
                      position: "relative",
                      display: "grid",
                      gridTemplateColumns: "1.3rem 18px minmax(0, 1fr) auto",
                      alignItems: "center",
                      columnGap: 10,
                      minHeight: 50,
                      padding: "8px 0",
                      borderBottom: `1px solid ${HAIRLINE}`,
                    }}
                  >
                    <span style={{ ...NUMERAL, fontSize: 13 }}>{i + 1}</span>
                    <StateMark state={state} />
                    <span style={{ minWidth: 0 }}>
                      <span style={{ display: "block", fontSize: 14.5, fontWeight: 600, lineHeight: 1.3, color: state === "queued" ? INK_2 : INK }}>
                        {n.title}
                      </span>
                      <span style={{ display: "block", fontSize: 12.5, lineHeight: 1.35, color: GRAPHITE, marginTop: 1 }}>{n.source}</span>
                    </span>
                    <span
                      style={{
                        fontSize: 13,
                        fontWeight: state === "live" ? 650 : 450,
                        color: state === "live" ? INK : state === "done" ? INK_2 : GRAPHITE,
                      }}
                    >
                      {state === "done" ? "Complete" : state === "live" ? "Working" : "Queued"}
                    </span>
                    {state === "live" ? (
                      <span
                        aria-hidden="true"
                        style={{
                          position: "absolute",
                          left: 0,
                          bottom: -1,
                          height: 2,
                          width: "100%",
                          background: INK,
                          transformOrigin: "0 50%",
                          transform: `scaleX(${local})`,
                          transition: "transform 120ms linear",
                        }}
                      />
                    ) : null}
                  </li>
                );
              })}
            </ol>
          </section>

          <section aria-labelledby={feedId} className="sheet" style={{ flex: "1.25 1 320px", minWidth: 0, borderRadius: 2, padding: pad }}>
            <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: 12, marginBottom: 10 }}>
              <h3 id={feedId} style={PANEL_H3}>
                Live feed
              </h3>
              <span style={CAPS}>Newest first</span>
            </div>
            <ol style={{ listStyle: "none", margin: 0, padding: 0, borderTop: `1px solid ${HAIRLINE}`, minHeight: FEED_MAX * 38 }}>
              {feed.length === 0 ? (
                <li style={{ padding: "11px 0", fontSize: 14, color: GRAPHITE }}>Waiting for deployment</li>
              ) : (
                feed.map((line, k) => (
                  <li
                    key={line.i}
                    style={{
                      display: "grid",
                      gridTemplateColumns: "2.8rem minmax(0, 1fr)",
                      alignItems: "baseline",
                      columnGap: 12,
                      padding: "8px 0",
                      borderBottom: `1px solid ${HAIRLINE}`,
                    }}
                  >
                    <span style={{ fontSize: 13, color: GRAPHITE, fontVariantNumeric: "tabular-nums" }}>{line.time}</span>
                    <span style={{ fontSize: 14, lineHeight: 1.45, color: k === 0 ? INK : INK_2 }}>{line.text}</span>
                  </li>
                ))
              )}
            </ol>
          </section>
        </div>
      </div>

      <p aria-live="polite" style={SR_ONLY}>
        {runDone ? `Run complete. ${LEAD_COUNT} leads qualified.` : ""}
      </p>

      {runDone && (
        <div
          data-margin
          data-proof="scroll"
          style={{
            display: "grid",
            gridTemplateColumns: "minmax(0, 1fr) minmax(260px, 380px)",
            gap: "40px clamp(28px, 4vw, 56px)",
            alignItems: "start",
            marginTop: "clamp(40px, 5vw, 64px)",
          }}
        >
          <div>
            <h3 style={{ ...PANEL_H3, color: INK_2, marginBottom: 10 }}>What the run found</h3>
            <p style={{ ...PROSE, fontSize: "clamp(19px, 1.6vw, 22px)", margin: "0 0 24px", maxWidth: "58ch" }}>
              Scanned roughly {seen.toLocaleString("en-US")} Nordic software companies and could stand behind {LEAD_COUNT} of
              them. Several are company-only because a human could not be confirmed above your {minConf}% floor.
            </p>
            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                alignItems: "flex-end",
                gap: "18px clamp(24px, 3.4vw, 44px)",
                padding: "16px 0 18px",
                borderTop: `1px solid ${HAIRLINE}`,
                borderBottom: `1px solid ${HAIRLINE}`,
                marginBottom: 28,
              }}
            >
              <StatTile label="Wall time" value="6m 12s" />
              <StatTile label="Cost" value="€94" />
              <StatTile label="Per qualified lead" value="€1.88" />
              <span style={{ marginLeft: "auto" }}>
                <Illustrative />
              </span>
            </div>
            <button type="button" className="btn btn-ink" onClick={onSeeLeads}>
              See the {LEAD_COUNT} leads
            </button>
          </div>

          <aside aria-labelledby={notesId} style={{ borderLeft: `1px solid ${HAIRLINE}`, paddingLeft: "clamp(20px, 2.4vw, 32px)" }}>
            <h3 id={notesId} style={{ ...PANEL_H3, color: INK_2, marginBottom: 12 }}>
              Honest notes
            </h3>
            <ol style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gap: 12 }}>
              {runFindings(LEAD_COUNT).map((f, i) => (
                <li
                  key={i}
                  className="note mk-note"
                  data-kind="infer"
                  style={{
                    display: "grid",
                    gridTemplateColumns: "1.7em minmax(0, 1fr)",
                    fontSize: 14,
                    ["--mk-delay" as string]: `${200 + i * 260}ms`,
                  } as CSSProperties}
                >
                  <span className="note-n">{i + 1}</span>
                  <span>{f}</span>
                </li>
              ))}
            </ol>
          </aside>
        </div>
      )}
    </>
  );
}

/* ── the demo ─────────────────────────────────────────────────────────── */

/**
 * The Lead Engine internal demo: intro, brief, plan, run, leads, outreach
 * and the loop after it, one client component per stage, orchestrated here.
 * Every stage is gated behind the previous one's own action, so the page
 * grows as the visitor works through it instead of loading fully assembled.
 */
/** The shape chips are titled ("Series A–C", "Runs microservices"); inside a sentence they are lower case. */
const lowerFirst = (t: string) => t.charAt(0).toLowerCase() + t.slice(1);

export function LeadEngineDemo() {
  const teamRef = useRef<HTMLDivElement>(null);
  const briefRef = useRef<HTMLDivElement>(null);
  const planRef = useRef<HTMLDivElement>(null);
  const runRef = useRef<HTMLDivElement>(null);
  const leadsRef = useRef<HTMLDivElement>(null);
  const outreachRef = useRef<HTMLDivElement>(null);
  const sequenceRef = useRef<HTMLDivElement>(null);
  const trackRef = useRef<HTMLDivElement>(null);
  const convRef = useRef<HTMLDivElement>(null);
  const dealsRef = useRef<HTMLDivElement>(null);
  const introRef = useRef<HTMLDivElement>(null);
  const planGroupId = useId();

  const [briefStarted, setBriefStarted] = useState(false);
  const [turn, setTurn] = useState(0);
  const [turnExpanded, setTurnExpanded] = useState(false);
  const [brief, setBrief] = useState<BriefState>(INITIAL_BRIEF);
  const [usedSample, setUsedSample] = useState(false);

  const [planKey, setPlanKey] = useState<PlanKey>("broad");
  const [planReady, setPlanReady] = useState(false);

  const [running, setRunning] = useState(false);
  const [runDone, setRunDone] = useState(false);

  const [leadsReady, setLeadsReady] = useState(false);
  const leads = useMemo(() => buildLeads(LEAD_COUNT), []);

  const [outreachLeadId, setOutreachLeadId] = useState<string | null>(null);
  const [focusLeadId, setFocusLeadId] = useState<string | null>(null);

  const [showTeam, setShowTeam] = useState(false);
  const [sequenceReady, setSequenceReady] = useState(false);
  const [sent, setSent] = useState(false);

  const plan = planByKey(planKey);
  const briefDone = turn >= 6;

  useEffect(() => {
    if (briefDone) setPlanReady(true);
  }, [briefDone]);

  const startBrief = () => {
    setBriefStarted(true);
    requestAnimationFrame(() => scrollTo(briefRef));
  };
  const fillSample = () => {
    setBrief((b) => ({ ...b, url: SAMPLE_URL }));
    setUsedSample(true);
  };
  const acceptTurn = () => {
    if (turn === 0 && !brief.url) fillSample();
    setTurnExpanded(false);
    setTurn((t) => Math.min(6, t + 1));
    if (turn === 5) requestAnimationFrame(() => scrollTo(planRef));
  };
  const decideRest = () => {
    if (!brief.url) fillSample();
    setTurn(6);
    setTurnExpanded(false);
    requestAnimationFrame(() => scrollTo(planRef));
  };
  const reopenTurn = (i: number) => {
    setTurn(i);
    setTurnExpanded(true);
  };
  const runIt = () => {
    setRunDone(false);
    setRunning(true);
    requestAnimationFrame(() => scrollTo(runRef));
  };
  const finishRun = () => {
    setRunning(false);
    setRunDone(true);
  };
  const seeLeads = () => {
    setLeadsReady(true);
    requestAnimationFrame(() => scrollTo(leadsRef));
  };
  const draftForLead = (leadId: string) => {
    setOutreachLeadId(leadId);
    requestAnimationFrame(() => scrollTo(outreachRef));
  };
  const openTeam = () => {
    setShowTeam(true);
    requestAnimationFrame(() => scrollTo(teamRef));
  };
  const reviewQueue = () => {
    setSequenceReady(true);
    requestAnimationFrame(() => scrollTo(sequenceRef));
  };
  const onSequenceSent = () => {
    setSent(true);
    requestAnimationFrame(() => scrollTo(trackRef));
  };
  const jumpToLead = (leadId: string) => {
    setLeadsReady(true);
    setFocusLeadId(leadId);
    requestAnimationFrame(() => scrollTo(leadsRef));
  };
  const jumpToConversations = () => {
    requestAnimationFrame(() => scrollTo(convRef));
  };
  const jumpToDeals = () => {
    requestAnimationFrame(() => scrollTo(dealsRef));
  };
  const jumpToTop = () => {
    requestAnimationFrame(() => scrollTo(introRef));
  };

  const namedFirst = leads.find((l) => l.namedContact)?.id ?? leads[0]?.id ?? "";

  // Where the job stands. There is always one step in hand until the sends go out.
  const journey: StepState[] = [
    briefDone ? "done" : "live",
    running || runDone ? "done" : planReady ? "live" : "queued",
    runDone ? "done" : running ? "live" : "queued",
    outreachLeadId !== null ? "done" : runDone ? "live" : "queued",
    sent ? "done" : outreachLeadId !== null ? "live" : "queued",
  ];

  const planTitle =
    plan.key === "lateral"
      ? "I would ignore the obvious signals and hunt public pain."
      : plan.key === "safe"
        ? "I would stay tight to the shape that already closed for you."
        : "I would run two signal branches in parallel, then check the stack.";

  const sources = 9 + brief.geos.length;

  return (
    <>
      {/* ── the notice ─────────────────────────────────────────────────── */}
      <div role="note" style={{ borderBottom: `1px solid ${HAIRLINE}` }}>
        <p
          style={{
            maxWidth: "var(--page-max)",
            margin: "0 auto",
            padding: "12px var(--page-pad)",
            fontSize: 13.5,
            lineHeight: 1.5,
            color: GRAPHITE,
          }}
        >
          <span style={{ color: INK, fontWeight: 650 }}>Workspace preview.</span> A preview of the workspace around the
          scout. Fictional data. No search runs here, and nothing is sent anywhere: the webhook test in the settings is a
          simulation. The sequence and named-contact screens show a concept, not the public scout: it returns companies and
          the roles to reach, and Phiuto sends no messages.
        </p>
      </div>

      {/* ── intro ──────────────────────────────────────────────────────── */}
      <Section rule={false} padding="clamp(44px, 6vw, 88px) var(--page-pad) clamp(64px, 8vw, 112px)">
        <div ref={introRef} style={ANCHOR} />
        <div
          data-margin
          style={{
            display: "grid",
            gridTemplateColumns: "minmax(0, 1fr) minmax(240px, 320px)",
            gap: "40px clamp(32px, 5vw, 72px)",
            alignItems: "start",
            marginBottom: "clamp(56px, 7vw, 88px)",
          }}
        >
          <div>
            <h1
              style={{
                fontSize: "var(--text-h1)",
                fontWeight: 540,
                lineHeight: 1.02,
                letterSpacing: "-0.028em",
                margin: "0 0 clamp(20px, 2.4vw, 28px)",
                maxWidth: "20ch",
              }}
            >
              A preview of where the workspace is heading.
            </h1>
            <p
              style={{
                fontFamily: "var(--font-serif)",
                fontSize: "var(--text-lede)",
                lineHeight: 1.55,
                color: INK_2,
                margin: 0,
                maxWidth: "60ch",
              }}
            >
              In this preview: a hundred sample agents in six functions. Research, SDR, sales engineering, RevOps, AE
              support, customer success. Fictional data throughout. The public scout finds the companies and shows you
              the page every claim came from.
            </p>
            {!briefStarted && (
              <div style={{ display: "flex", alignItems: "center", gap: "12px 20px", flexWrap: "wrap", marginTop: "clamp(28px, 3vw, 40px)" }}>
                <button type="button" className="btn btn-ink" style={{ minHeight: 50, padding: "0 26px", fontSize: 16 }} onClick={startBrief}>
                  Tell me your situation
                </button>
                <button type="button" className="btn btn-quiet" style={{ fontSize: 16 }} onClick={openTeam}>
                  Meet the whole team
                </button>
              </div>
            )}
          </div>
          <aside
            aria-label="Progress"
            style={{ borderLeft: `1px solid ${HAIRLINE}`, paddingLeft: "clamp(20px, 2.4vw, 32px)", paddingTop: 6 }}
          >
            <Journey states={journey} />
          </aside>
        </div>

        <FleetRoster />
      </Section>

      {/* ── the team, expanded ─────────────────────────────────────────── */}
      {showTeam && (
        <Section padding={STAGE_PAD}>
          <div ref={teamRef} style={ANCHOR} />
          <TeamDetail onClose={() => setShowTeam(false)} />
        </Section>
      )}

      {/* ── 1 the brief ────────────────────────────────────────────────── */}
      {briefStarted && (
        <Stage n={1} id="brief" anchor={briefRef} title="Six things I'd propose, and you accept, edit or argue with.">
          {!briefDone ? (
            <div
              data-margin
              style={{
                display: "grid",
                gridTemplateColumns: "minmax(0, 1fr) minmax(240px, 320px)",
                gap: "36px clamp(28px, 4vw, 56px)",
                alignItems: "start",
              }}
            >
              <div style={CARD}>
                <div
                  style={{
                    display: "flex",
                    alignItems: "baseline",
                    justifyContent: "space-between",
                    gap: 12,
                    marginBottom: 18,
                  }}
                >
                  <span style={CAPS}>{TURN_LABELS[turn]}</span>
                  <span style={{ ...CAPS, fontVariantNumeric: "tabular-nums" }}>{turn + 1} of 6</span>
                </div>
                <div key={turn} data-proof="scroll">
                  <BriefTurnBody turn={turn} brief={brief} setBrief={setBrief} expanded={turnExpanded} usedSample={usedSample} />
                </div>
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: "12px 16px",
                    flexWrap: "wrap",
                    marginTop: 28,
                    paddingTop: 20,
                    borderTop: `1px solid ${HAIRLINE}`,
                  }}
                >
                  <button type="button" className="btn btn-ink" onClick={acceptTurn}>
                    {turn === 0 ? (brief.url ? "That's it, read it" : "Read it") : "Accept and continue"}
                  </button>
                  {turn > 0 && (
                    <button type="button" className="btn btn-outline" aria-expanded={turnExpanded} onClick={() => setTurnExpanded((v) => !v)}>
                      {turnExpanded ? "Hide the details" : "Adjust"}
                    </button>
                  )}
                  {turn === 0 && (
                    <button type="button" className="btn btn-quiet" onClick={fillSample}>
                      Use the sample company
                    </button>
                  )}
                  <button type="button" className="btn btn-quiet" style={{ marginLeft: "auto" }} onClick={decideRest}>
                    Let Phiuto decide the rest
                  </button>
                </div>
              </div>
              <aside style={{ borderLeft: `1px solid ${HAIRLINE}`, paddingLeft: "clamp(20px, 2.4vw, 32px)" }}>
                <BriefIndex turn={turn} brief={brief} onReopen={reopenTurn} />
              </aside>
            </div>
          ) : (
            <div style={{ maxWidth: 820 }}>
              <BriefIndex turn={turn} brief={brief} onReopen={reopenTurn} />
              <p style={{ fontSize: 14.5, lineHeight: 1.5, color: GRAPHITE, margin: "16px 0 0" }}>
                Brief locked. Any of the six is still editable — click it above.
              </p>
            </div>
          )}
        </Stage>
      )}

      {/* ── 2 the plan ─────────────────────────────────────────────────── */}
      {planReady && (
        <Stage n={2} anchor={planRef} title={planTitle}>
          <p style={{ ...PROSE, margin: "0 0 clamp(36px, 4.4vw, 56px)", maxWidth: "64ch" }}>
            Start from the {brief.geos.length || 4} Nordic registries and keep the{" "}
            {brief.shapes.map(lowerFirst).join(", ") || "shape you described"}. I merge the branches, detect who already has a vendor,
            confirm a human at each survivor, and rank on {brief.balance > 60 ? "freshness" : "fit"}. Anyone I cannot name,
            you get as a company with a switchboard number — not as a guess.
          </p>

          <FieldLabel id={planGroupId}>Or take a different angle</FieldLabel>
          <div
            role="group"
            aria-labelledby={planGroupId}
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(min(240px, 100%), 1fr))",
              gap: "8px clamp(16px, 2.4vw, 32px)",
              margin: "4px 0 clamp(40px, 5vw, 56px)",
            }}
          >
            {PLANS.map((p) => {
              const on = p.key === planKey;
              return (
                <button
                  key={p.key}
                  type="button"
                  aria-pressed={on}
                  className="row-hover"
                  onClick={() => setPlanKey(p.key)}
                  style={{
                    display: "flex",
                    flexDirection: "column",
                    gap: 6,
                    padding: "14px 6px 18px",
                    textAlign: "left",
                    cursor: "pointer",
                    border: 0,
                    borderTop: `2px solid ${on ? INK : HAIRLINE}`,
                    fontFamily: "var(--font-sans)",
                    color: INK,
                    transition: "border-color 200ms var(--ease-out)",
                  }}
                >
                  <span style={{ ...CAPS, display: "flex", alignItems: "center", gap: 8 }}>
                    <span
                      aria-hidden="true"
                      style={{
                        width: 10,
                        height: 10,
                        flex: "none",
                        borderRadius: 1,
                        background: on ? INK : "transparent",
                        boxShadow: on ? undefined : `inset 0 0 0 1.2px ${GRAPHITE}`,
                      }}
                    />
                    {p.kicker}
                    <span style={{ marginLeft: "auto", fontVariantNumeric: "tabular-nums" }}>{p.est}</span>
                  </span>
                  <span style={{ fontFamily: "var(--font-serif)", fontSize: 21, fontWeight: on ? 560 : 480, letterSpacing: "-0.012em", lineHeight: 1.2 }}>
                    {p.name}
                  </span>
                  <span style={{ fontSize: 14, lineHeight: 1.5, color: INK_2 }}>{p.desc}</span>
                </button>
              );
            })}
          </div>

          <FieldLabel>This is the plan. In the real product it is an editable graph.</FieldLabel>
          <ol
            style={{
              listStyle: "none",
              margin: "4px 0 clamp(40px, 5vw, 56px)",
              padding: 0,
              columns: "20rem 2",
              columnGap: "clamp(24px, 4vw, 56px)",
              borderTop: `1px solid ${DIVIDER}`,
            }}
          >
            {plan.nodes.map((n, i) => (
              <li
                key={n.title}
                style={{
                  breakInside: "avoid",
                  display: "grid",
                  gridTemplateColumns: "1.8rem minmax(0, 1fr)",
                  columnGap: 8,
                  padding: "12px 0",
                  borderBottom: `1px solid ${HAIRLINE}`,
                }}
              >
                <span style={{ ...NUMERAL, fontSize: 13.5, paddingTop: 1 }}>{i + 1}</span>
                <span style={{ minWidth: 0 }}>
                  <span style={{ display: "block", fontSize: 15, fontWeight: 600, lineHeight: 1.35 }}>{n.title}</span>
                  <span style={{ display: "flex", flexWrap: "wrap", gap: "0 10px", fontSize: 13.5, lineHeight: 1.4, color: GRAPHITE, marginTop: 2 }}>
                    <span style={{ fontWeight: 650 }}>{KIND_LABEL[n.kind] ?? n.kind}</span>
                    <span>{n.source}</span>
                  </span>
                </span>
              </li>
            ))}
          </ol>

          {/* The approval slip: the one marked point where spend begins. */}
          <div className="board" style={{ padding: "clamp(12px, 1.6vw, 20px)", borderRadius: 2 }}>
            <div
              className="sheet"
              style={{
                borderRadius: 2,
                padding: "clamp(18px, 2.4vw, 28px)",
                display: "flex",
                flexWrap: "wrap",
                alignItems: "flex-end",
                gap: "24px clamp(24px, 4vw, 48px)",
              }}
            >
              <div style={{ display: "flex", flexWrap: "wrap", gap: "20px clamp(24px, 3.4vw, 44px)" }}>
                <StatTile label="Sources" value={String(sources)} />
                <StatTile label="Expected leads" value={plan.est.replace("~", "")} tone="accent" />
                <StatTile label="Run time" value="~6 min" />
                <StatTile label="Cost" value={`€${12 + sources * 7}`} />
              </div>
              <button
                type="button"
                className="btn btn-ink"
                style={{ marginLeft: "auto", minHeight: 50, padding: "0 28px", fontSize: 16 }}
                onClick={runIt}
                disabled={running}
              >
                Run it
              </button>
              <div style={{ flexBasis: "100%" }}>
                <Illustrative>Illustrative estimate</Illustrative>
              </div>
            </div>
          </div>
        </Stage>
      )}

      {/* ── 3 the run ──────────────────────────────────────────────────── */}
      {(running || runDone) && (
        <Stage n={3} anchor={runRef} title={runDone ? "Run complete." : "A hundred agents, working your graph."}>
          <RunBoard plan={plan} running={running} runDone={runDone} minConf={brief.minConf} onDone={finishRun} onSeeLeads={seeLeads} />
        </Stage>
      )}

      {/* ── 4 leads ────────────────────────────────────────────────────── */}
      {leadsReady && (
        <Stage n={4} anchor={leadsRef} title="Sliced however you need them right now.">
          <LeadsPanel
            key={focusLeadId ?? "default"}
            leads={leads}
            onDraft={draftForLead}
            {...(focusLeadId ? { initialSelectedId: focusLeadId } : {})}
          />
          <p style={{ fontSize: 13.5, lineHeight: 1.5, color: GRAPHITE, margin: "18px 0 0" }}>
            Illustrative leads with real structure: deterministic mock data, not a live search.
          </p>
        </Stage>
      )}

      {/* ── 5 outreach ─────────────────────────────────────────────────── */}
      {outreachLeadId !== null && (
        <Stage n={5} anchor={outreachRef} title="Drafted from the evidence, not from a template.">
          {/* Keyed by lead: a second "draft outreach" on another lead opens that lead, not the first. */}
          <OutreachPanel key={outreachLeadId} leads={leads} initialLeadId={outreachLeadId || namedFirst} />
          {!sequenceReady && (
            <button type="button" className="btn btn-ink" style={{ marginTop: 28 }} onClick={reviewQueue}>
              Review the sending queue
            </button>
          )}
        </Stage>
      )}

      {/* ── 6 the sequence ─────────────────────────────────────────────── */}
      {sequenceReady && (
        <Stage n={6} anchor={sequenceRef} title="Your sequence, your approval queue.">
          <SequencePanel leads={leads} onSend={onSequenceSent} />
        </Stage>
      )}

      {/* ── 7 win and keep ─────────────────────────────────────────────── */}
      {sent && (
        <Stage n={7} anchor={trackRef} title="What actually happened.">
          <TrackingPanel leads={leads} onOpenLead={jumpToLead} />
        </Stage>
      )}

      {/* ── 8 conversations ────────────────────────────────────────────── */}
      {sent && (
        <Stage n={8} anchor={convRef} title="The conversations you're in — each with the next move, and who suggested it.">
          <ConversationsPanel leads={leads} onOpenLead={jumpToLead} onDeals={jumpToDeals} />
        </Stage>
      )}

      {/* ── 9 deals ────────────────────────────────────────────────────── */}
      {sent && (
        <Stage n={9} anchor={dealsRef} title="Named with your stages, traced back to the signal.">
          <DealsPanel leads={leads} onOpenLead={jumpToLead} />
        </Stage>
      )}

      {/* ── 10 customer success ────────────────────────────────────────── */}
      {sent && (
        <Stage n={10} title="The same squads that found them now watch them.">
          <CustomerSuccessPanel onNextRun={jumpToTop} />
        </Stage>
      )}

      {/* ── 11 home ────────────────────────────────────────────────────── */}
      {sent && (
        <Stage n={11} title="What needs you today.">
          <HomePanel leads={leads} onOpenConversations={jumpToConversations} />
        </Stage>
      )}

      {/* ── tools: alongside the funnel, not a step in it ──────────────── */}
      {runDone && (
        <Stage title="The small tools that run alongside the funnel.">
          <ToolsPanel leads={leads} onOpenLead={jumpToLead} />
          <p
            style={{
              margin: "clamp(44px, 5vw, 64px) 0 0",
              paddingTop: 18,
              borderTop: `1px solid ${HAIRLINE}`,
              fontSize: 14,
              lineHeight: 1.6,
              color: GRAPHITE,
              maxWidth: "76ch",
            }}
          >
            End of the workspace preview. Everything above is scripted, on fictional data: it does not call the
            scout or any backend. To see a real result, run the scout on your own website.
          </p>
        </Stage>
      )}
    </>
  );
}
