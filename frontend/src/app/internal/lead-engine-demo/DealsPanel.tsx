"use client";

import { useMemo } from "react";

import { ACCENT, BG, INK, SURFACE, ink } from "@/lib/tokens";

import type { Lead } from "./data";
import { buildDealBoard, DEAL_STATS } from "./pipelineData";
import { HAIRLINE, MONO } from "./ui";

/** A kanban across the funnel's four stages \u2014 every card still carries the
 * squad and signal that found it, so a deal is never divorced from why it
 * exists. */
export function DealsPanel({ leads, onOpenLead }: { leads: Lead[]; onOpenLead: (leadId: string) => void }) {
  const board = useMemo(() => buildDealBoard(leads), [leads]);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div style={{ display: "flex", gap: "clamp(18px,3vw,40px)", flexWrap: "wrap", border: `2px solid ${INK}`, background: BG, padding: "18px 20px" }}>
        {DEAL_STATS.map((d) => (
          <div key={d.label}>
            <div style={{ fontFamily: MONO, fontSize: 24, fontWeight: 700, letterSpacing: "-0.02em" }}>{d.value}</div>
            <div style={{ fontSize: 11, fontWeight: 800, letterSpacing: "0.07em", textTransform: "uppercase", color: ink(0.65), marginTop: 6 }}>{d.label}</div>
          </div>
        ))}
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(220px,1fr))", gap: 8, alignItems: "start" }}>
        {board.map((col) => (
          <div key={col.stage} style={{ background: SURFACE, border: `1px solid ${ink(0.2)}` }}>
            <div style={{ padding: "11px 13px", borderBottom: `1px solid ${ink(0.2)}`, display: "flex", alignItems: "center", gap: 8 }}>
              <span style={{ fontSize: 12, fontWeight: 800, letterSpacing: "-0.005em" }}>{col.stage}</span>
              <span style={{ marginLeft: "auto", fontSize: 11.5, fontWeight: 800, color: ink(0.65) }}>{col.deals.length}</span>
            </div>
            <div style={{ padding: 10, display: "flex", flexDirection: "column", gap: 9 }}>
              {col.deals.map((d, i) => (
                <button
                  key={`${col.stage}-${d.leadId}-${i}`}
                  type="button"
                  onClick={() => onOpenLead(d.leadId)}
                  className="row-hover"
                  style={{ textAlign: "left", background: BG, border: `1px solid ${ink(0.25)}`, padding: 12, cursor: "pointer", display: "flex", flexDirection: "column", gap: 6 }}
                >
                  <span style={{ display: "flex", alignItems: "baseline", gap: 8 }}>
                    <span style={{ fontSize: 13, fontWeight: 800 }}>{d.company}</span>
                    <span style={{ marginLeft: "auto", fontSize: 12.5, fontWeight: 800, fontFamily: MONO }}>{d.value}</span>
                  </span>
                  <span style={{ fontSize: 11, fontWeight: 600, color: ink(0.65) }}>{d.who}</span>
                  <span style={{ fontSize: 11, lineHeight: 1.45, color: ink(0.7), borderTop: `1px solid ${HAIRLINE}`, paddingTop: 7 }}>
                    Found by {d.foundBy} · {d.signal}
                  </span>
                  <span style={{ fontSize: 11.5, fontWeight: 800, color: d.nextIsWon ? ACCENT : ink(0.75) }}>{d.next}</span>
                </button>
              ))}
              {col.deals.length === 0 && <div style={{ fontSize: 12, color: ink(0.5), padding: "8px 2px" }}>No deals yet.</div>}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
