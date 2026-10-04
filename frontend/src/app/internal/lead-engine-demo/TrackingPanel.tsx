"use client";

import { useMemo, useState } from "react";

import type { Lead } from "./data";
import { buildTrack, LOOP_INSIGHTS, NEXT_ACTIONS, REPLY_MIX, TRACK_METRICS, type ThreadState } from "./pipelineData";
import { Illustrative, StatTile } from "./ui";

const FILTERS: { key: ThreadState | "all"; label: string }[] = [
  { key: "all", label: "Everything" },
  { key: "replied", label: "Answered" },
  { key: "opened", label: "Opened, silent" },
  { key: "sent", label: "No engagement" },
];

const SANS = "var(--font-sans)";
const SERIF = "var(--font-serif)";
const HAIR = "1px solid var(--color-hairline)";
const RULE = "1px solid var(--color-divider)";

const H3 = { fontFamily: SANS, fontSize: 15, fontWeight: 650, letterSpacing: 0, lineHeight: 1.3, margin: 0 } as const;

/**
 * What happened after the sequence sent: the tallies, a filterable thread
 * list, the reply mix and what the run taught the next one. Every figure is
 * scripted demo data and is labelled so.
 */
export function TrackingPanel({ leads, onOpenLead }: { leads: Lead[]; onOpenLead: (leadId: string) => void }) {
  const rows = useMemo(() => buildTrack(leads), [leads]);
  const [filter, setFilter] = useState<ThreadState | "all">("all");
  const filtered = rows.filter((r) => filter === "all" || r.state === filter || (filter === "replied" && r.state === "meeting"));
  const replies = REPLY_MIX.reduce((sum, r) => sum + r.count, 0);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "clamp(40px, 5vw, 64px)" }}>
      {/* The tallies. */}
      <div>
        <div style={{ display: "flex", justifyContent: "flex-end", paddingBottom: 10 }}>
          <Illustrative>Illustrative figures from a scripted run</Illustrative>
        </div>
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(min(7.5rem, 100%), 1fr))",
            gap: "20px clamp(20px, 3vw, 40px)",
            padding: "18px 0 20px",
            borderTop: RULE,
            borderBottom: HAIR,
          }}
        >
          {TRACK_METRICS.map((m) => (
            <div key={m.label} style={{ minWidth: 0 }}>
              <StatTile label={m.label} value={m.value} />
              <div style={{ fontSize: 13, color: "var(--color-graphite)", marginTop: 4 }}>{m.note}</div>
            </div>
          ))}
        </div>
      </div>

      <div
        data-cols
        style={{ display: "grid", gridTemplateColumns: "minmax(0, 1.55fr) minmax(0, 1fr)", gap: "clamp(32px, 4.5vw, 64px)", alignItems: "start" }}
      >
        {/* The threads. */}
        <div style={{ minWidth: 0 }}>
          <div style={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: "10px 16px", paddingBottom: 14, borderBottom: RULE }}>
            <span role="group" aria-label="Filter threads" style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
              {FILTERS.map((t) => (
                <button key={t.key} type="button" className="chip" aria-pressed={filter === t.key} onClick={() => setFilter(t.key)}>
                  {t.label}
                </button>
              ))}
            </span>
            <span aria-live="polite" style={{ marginLeft: "auto", fontSize: 13.5, color: "var(--color-ink-2)", fontVariantNumeric: "tabular-nums" }}>
              {filtered.length} {filtered.length === 1 ? "thread" : "threads"}
            </span>
          </div>
          <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
            {filtered.map((t) => {
              const live = t.state === "meeting" || t.state === "replied";
              return (
                <li key={t.leadId} className="row-hover" style={{ borderBottom: HAIR }}>
                  <button
                    type="button"
                    onClick={() => onOpenLead(t.leadId)}
                    style={{
                      width: "100%",
                      textAlign: "left",
                      cursor: "pointer",
                      border: 0,
                      background: "transparent",
                      color: "var(--color-text)",
                      fontFamily: SANS,
                      display: "grid",
                      gridTemplateColumns: "minmax(0, 1fr) auto",
                      gap: "4px 16px",
                      alignItems: "baseline",
                      padding: "14px 10px 14px 0",
                    }}
                  >
                    <span style={{ minWidth: 0, display: "flex", flexWrap: "wrap", alignItems: "baseline", gap: "0 12px" }}>
                      <span style={{ fontSize: 15, fontWeight: 650 }}>{t.company}</span>
                      <span style={{ fontSize: 13.5, color: "var(--color-ink-2)" }}>{t.contact}</span>
                      <span style={{ fontSize: 13, color: "var(--color-graphite)" }}>{t.signal} signal</span>
                    </span>
                    <span
                      style={{
                        fontSize: 13.5,
                        fontWeight: live ? 650 : 400,
                        color: live ? "var(--color-text)" : "var(--color-graphite)",
                        whiteSpace: "nowrap",
                        fontVariantNumeric: "tabular-nums",
                      }}
                    >
                      {t.label}
                    </span>
                    <span
                      style={{
                        gridColumn: "1 / -1",
                        fontFamily: t.state === "replied" ? SERIF : SANS,
                        fontSize: t.state === "replied" ? 16 : 13.5,
                        lineHeight: 1.5,
                        color: t.state === "replied" ? "var(--color-text)" : "var(--color-ink-2)",
                      }}
                    >
                      {t.detail}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        </div>

        <div style={{ minWidth: 0, display: "flex", flexDirection: "column", gap: 40 }}>
          {/* The reply mix: ink for the measured series, on a hairline track. */}
          <div>
            <div style={{ display: "flex", alignItems: "baseline", flexWrap: "wrap", gap: "2px 12px", paddingBottom: 12, borderBottom: RULE }}>
              <h3 style={H3}>What the {replies} replies said</h3>
              <span style={{ marginLeft: "auto" }}>
                <Illustrative />
              </span>
            </div>
            <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
              {REPLY_MIX.map((r) => (
                <li
                  key={r.label}
                  style={{
                    display: "grid",
                    gridTemplateColumns: "minmax(0, 8.5rem) minmax(0, 1fr) 2ch",
                    gap: 14,
                    alignItems: "center",
                    padding: "12px 0",
                    borderBottom: HAIR,
                  }}
                >
                  <span style={{ fontSize: 14, fontWeight: 550 }}>{r.label}</span>
                  <span aria-hidden="true" style={{ height: 6, background: "var(--color-hairline)" }}>
                    <span style={{ display: "block", height: "100%", width: `${r.pct}%`, background: "var(--color-text)" }} />
                  </span>
                  <span style={{ fontFamily: SERIF, fontSize: 17, textAlign: "right", fontVariantNumeric: "tabular-nums lining-nums" }}>
                    {r.count}
                  </span>
                </li>
              ))}
            </ul>
          </div>

          {/* What to do next. */}
          <div>
            <h3 style={{ ...H3, paddingBottom: 12, borderBottom: RULE }}>Do these next</h3>
            <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
              {NEXT_ACTIONS.map((a) => (
                <li key={a.do} style={{ padding: "14px 0", borderBottom: HAIR }}>
                  <span style={{ display: "block", fontSize: 15, fontWeight: 650, lineHeight: 1.35 }}>{a.do}</span>
                  <span style={{ display: "block", fontSize: 13.5, lineHeight: 1.5, color: "var(--color-ink-2)", marginTop: 4 }}>{a.why}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </div>

      {/* What the run taught the next one. */}
      <div>
        <div style={{ display: "flex", alignItems: "baseline", flexWrap: "wrap", gap: "2px 12px", paddingBottom: 12, borderBottom: RULE }}>
          <h3 style={H3}>What this teaches the next run</h3>
          <span style={{ marginLeft: "auto" }}>
            <Illustrative>Illustrative rates</Illustrative>
          </span>
        </div>
        <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
          {LOOP_INSIGHTS.map((i) => (
            <li
              key={i.title}
              data-stack-sm
              style={{
                display: "grid",
                gridTemplateColumns: "minmax(0, 19rem) minmax(0, 1fr)",
                gap: "6px clamp(20px, 4vw, 56px)",
                alignItems: "baseline",
                padding: "18px 0",
                borderBottom: HAIR,
              }}
            >
              <span style={{ fontFamily: SERIF, fontSize: 19, fontWeight: 500, lineHeight: 1.3, letterSpacing: "-0.006em" }}>{i.title}</span>
              <span style={{ fontSize: 14.5, lineHeight: 1.6, color: "var(--color-ink-2)", maxWidth: "68ch" }}>{i.body}</span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
