"use client";

import { useMemo } from "react";

import { ACCENT, BG, INK, SURFACE_SOFT, ink } from "@/lib/tokens";

import type { Lead } from "./data";
import { buildThreads } from "./pipelineData";
import { DIVIDER } from "./ui";

/** The reply inbox: one thread per row, with the suggested next move next
 * to it \u2014 nothing here re-sends anything, it only routes a click onward. */
export function ConversationsPanel({ leads, onOpenLead, onDeals }: { leads: Lead[]; onOpenLead: (leadId: string) => void; onDeals: () => void }) {
  const threads = useMemo(() => buildThreads(leads), [leads]);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      {threads.map((t) => (
        <div
          key={t.leadId}
          data-cols
          style={{ border: `2px solid ${INK}`, background: BG, display: "grid", gridTemplateColumns: "1.5fr 1fr", gap: 18, alignItems: "start", padding: "17px 19px" }}
        >
          <div style={{ minWidth: 0 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 9, flexWrap: "wrap", marginBottom: 9 }}>
              <span style={{ fontSize: 18, fontWeight: 800, letterSpacing: "-0.005em" }}>{t.company}</span>
              <span style={{ fontSize: 12, color: ink(0.65) }}>{t.contact}</span>
              <span style={{ fontSize: 10, fontWeight: 800, letterSpacing: "0.05em", textTransform: "uppercase", border: `1px solid ${ink(0.25)}`, padding: "2px 9px" }}>{t.signal}</span>
              <span style={{ marginLeft: "auto", fontSize: 11, fontWeight: 800, color: t.state === "Meeting booked" || t.state === "Interested" ? ACCENT : ink(0.6) }}>{t.state}</span>
            </div>
            <div style={{ borderLeft: `2px solid ${ink(0.2)}`, paddingLeft: 13, fontSize: 14, lineHeight: 1.6, fontStyle: "italic", color: ink(0.85), marginBottom: 9 }}>
              &ldquo;{t.message}&rdquo;
            </div>
            <div style={{ fontSize: 11.5, fontWeight: 600, color: ink(0.6) }}>{t.meta}</div>
          </div>
          <div style={{ background: SURFACE_SOFT, border: `1px solid ${DIVIDER}`, padding: 14 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 7, marginBottom: 8 }}>
              <span style={{ fontSize: 11, fontWeight: 800, color: ink(0.65) }}>{t.by}</span>
            </div>
            <div style={{ fontSize: 13, lineHeight: 1.55, marginBottom: 12 }}>{t.suggestion}</div>
            <div style={{ display: "flex", gap: 7, flexWrap: "wrap" }}>
              <button
                type="button"
                onClick={onDeals}
                style={{ background: INK, color: BG, border: 0, padding: "8px 14px", fontSize: 12, fontWeight: 800, cursor: "pointer" }}
              >
                {t.actLabel}
              </button>
              <button
                type="button"
                onClick={() => onOpenLead(t.leadId)}
                style={{ background: BG, border: `1px solid ${ink(0.3)}`, padding: "8px 13px", fontSize: 12, fontWeight: 800, cursor: "pointer" }}
              >
                Why this lead
              </button>
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}
