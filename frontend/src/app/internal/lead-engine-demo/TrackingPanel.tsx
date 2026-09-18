"use client";

import { useMemo, useState } from "react";

import { ACCENT, BG, INK, SURFACE_SOFT, ink } from "@/lib/tokens";

import type { Lead } from "./data";
import { buildTrack, LOOP_INSIGHTS, NEXT_ACTIONS, REPLY_MIX, TRACK_METRICS, type ThreadState } from "./pipelineData";
import { DIVIDER, FieldLabel, HAIRLINE, MONO } from "./ui";

const TABS: { key: ThreadState | "all"; label: string }[] = [
  { key: "all", label: "Everything" },
  { key: "replied", label: "Answered" },
  { key: "opened", label: "Opened, silent" },
  { key: "sent", label: "No engagement" },
];

/** What happened after the sequence sent: metrics, a filterable thread
 * list, the reply-type breakdown and what the run taught the next one. */
export function TrackingPanel({ leads, onOpenLead }: { leads: Lead[]; onOpenLead: (leadId: string) => void }) {
  const rows = useMemo(() => buildTrack(leads), [leads]);
  const [filter, setFilter] = useState<ThreadState | "all">("all");
  const filtered = rows.filter((r) => filter === "all" || r.state === filter || (filter === "replied" && r.state === "meeting"));

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(140px,1fr))", gap: 8 }}>
        {TRACK_METRICS.map((m) => (
          <div key={m.label} style={{ border: `1px solid ${ink(0.3)}`, padding: 15 }}>
            <div style={{ fontFamily: MONO, fontSize: 27, fontWeight: 700 }}>{m.value}</div>
            <div style={{ fontSize: 12, fontWeight: 800, marginTop: 6 }}>{m.label}</div>
            <div style={{ fontSize: 11, color: ink(0.6), marginTop: 3 }}>{m.note}</div>
          </div>
        ))}
      </div>

      <div data-cols style={{ display: "grid", gridTemplateColumns: "1.5fr 1fr", gap: 18, alignItems: "start" }}>
        <div style={{ border: `2px solid ${INK}`, background: BG }}>
          <div style={{ padding: "12px 15px", borderBottom: `1px solid ${DIVIDER}`, display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
            {TABS.map((t) => (
              <button
                key={t.key}
                type="button"
                onClick={() => setFilter(t.key)}
                aria-pressed={filter === t.key}
                style={{ fontSize: 11.5, fontWeight: 800, background: filter === t.key ? INK : BG, color: filter === t.key ? BG : INK, border: `1px solid ${ink(0.3)}`, padding: "6px 10px", cursor: "pointer" }}
              >
                {t.label}
              </button>
            ))}
            <span style={{ marginLeft: "auto", fontSize: 11.5, fontWeight: 800, color: ink(0.65) }}>{filtered.length} threads</span>
          </div>
          {filtered.map((t) => (
            <button
              key={t.leadId}
              type="button"
              onClick={() => onOpenLead(t.leadId)}
              className="row-hover"
              style={{ width: "100%", textAlign: "left", cursor: "pointer", border: "none", display: "flex", alignItems: "flex-start", gap: 11, borderBottom: `1px solid ${HAIRLINE}`, borderLeft: `3px solid ${t.state === "meeting" || t.state === "replied" ? ACCENT : ink(0.2)}`, padding: "12px 15px", background: "transparent", fontFamily: "var(--font-heading)" }}
            >
              <span style={{ minWidth: 0, flex: 1 }}>
                <span style={{ display: "flex", alignItems: "baseline", gap: 8, flexWrap: "wrap" }}>
                  <span style={{ fontSize: 13, fontWeight: 800, color: INK }}>{t.company}</span>
                  <span style={{ fontSize: 11.5, color: ink(0.65) }}>{t.contact}</span>
                  <span style={{ fontSize: 9.5, fontWeight: 800, letterSpacing: "0.06em", textTransform: "uppercase", border: `1px solid ${ink(0.25)}`, padding: "2px 5px" }}>{t.signal}</span>
                </span>
                <span style={{ display: "block", fontSize: 12.5, lineHeight: 1.5, color: ink(0.65), marginTop: 4 }}>{t.detail}</span>
              </span>
              <span style={{ flex: "none", fontSize: 11, fontWeight: 800, color: t.state === "meeting" || t.state === "replied" ? ACCENT : ink(0.6), textAlign: "right" }}>{t.label}</span>
            </button>
          ))}
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: 14, minWidth: 0 }}>
          <div style={{ border: `1px solid ${ink(0.3)}`, padding: 15 }}>
            <FieldLabel>What the 9 replies said</FieldLabel>
            {REPLY_MIX.map((r) => (
              <div key={r.label} style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 9 }}>
                <span style={{ flex: "none", width: 120, fontSize: 12, fontWeight: 800 }}>{r.label}</span>
                <span style={{ flex: 1, height: 7, background: ink(0.1) }}>
                  <span style={{ display: "block", height: "100%", width: `${r.pct}%`, background: INK }} />
                </span>
                <span style={{ flex: "none", fontSize: 12, fontWeight: 800, fontFamily: MONO, width: 18, textAlign: "right" }}>{r.count}</span>
              </div>
            ))}
          </div>
          <div style={{ background: SURFACE_SOFT, border: `1px solid ${ink(0.2)}`, padding: 18 }}>
            <FieldLabel>Do these next</FieldLabel>
            {NEXT_ACTIONS.map((a) => (
              <div key={a.do} style={{ borderLeft: `3px solid ${ACCENT}`, padding: "2px 0 2px 11px", marginBottom: 12 }}>
                <div style={{ fontSize: 14, fontWeight: 800, lineHeight: 1.35 }}>{a.do}</div>
                <div style={{ fontSize: 12, lineHeight: 1.5, color: ink(0.75), marginTop: 3 }}>{a.why}</div>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div style={{ border: `1px solid ${ink(0.3)}`, padding: 18 }}>
        <FieldLabel>What this teaches the next run</FieldLabel>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(240px,1fr))", gap: 16 }}>
          {LOOP_INSIGHTS.map((i) => (
            <div key={i.title} style={{ borderTop: `2px solid ${INK}`, paddingTop: 10 }}>
              <div style={{ fontSize: 14, fontWeight: 800, lineHeight: 1.3, marginBottom: 6 }}>{i.title}</div>
              <div style={{ fontSize: 12.5, lineHeight: 1.55, color: ink(0.7) }}>{i.body}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}