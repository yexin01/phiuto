"use client";

import { useMemo } from "react";

import { ACCENT, BG, INK, SURFACE_SOFT, ink } from "@/lib/tokens";

import { buildCustomers, LOOP_BACK } from "./growthData";
import { CARD, FieldLabel } from "./ui";

/** The ones already won \u2014 health, expansion and churn risk, each traced
 * back to the squad and signal that is watching it. */
export function CustomerSuccessPanel({ onNextRun }: { onNextRun: () => void }) {
  const customers = useMemo(() => buildCustomers(), []);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(280px,1fr))", gap: 14 }}>
        {customers.map((c) => (
          <div key={c.company} style={{ border: `2px solid ${INK}`, background: BG, padding: 19 }}>
            <div style={{ display: "flex", alignItems: "baseline", gap: 9, marginBottom: 12 }}>
              <span style={{ fontSize: 20, fontWeight: 800, letterSpacing: "-0.008em" }}>{c.company}</span>
              <span style={{ marginLeft: "auto", fontSize: 10, fontWeight: 800, letterSpacing: "0.05em", textTransform: "uppercase", color: c.health === "Healthy" ? INK : ACCENT }}>
                {c.health}
              </span>
            </div>
            <div style={{ fontSize: 12.5, fontWeight: 600, color: ink(0.7), marginBottom: 12 }}>{c.plan} · live {c.since}</div>
            <div style={{ height: 6, background: ink(0.1), marginBottom: 6 }}>
              <div style={{ height: "100%", width: `${c.pct}%`, background: c.health === "Healthy" ? INK : ACCENT }} />
            </div>
            <div style={{ fontSize: 11.5, fontWeight: 600, color: ink(0.65), marginBottom: 13 }}>{c.usage}</div>
            <div style={{ background: SURFACE_SOFT, border: `1px solid ${ink(0.2)}`, padding: 13 }}>
              <div style={{ fontSize: 10.5, fontWeight: 800, letterSpacing: "0.07em", textTransform: "uppercase", color: ACCENT, marginBottom: 6 }}>{c.signalKind}</div>
              <div style={{ fontSize: 13, lineHeight: 1.55, marginBottom: 9 }}>{c.signal}</div>
              <div style={{ fontSize: 11.5, fontWeight: 600, color: ink(0.65) }}>Spotted by {c.by} · {c.ago}</div>
            </div>
          </div>
        ))}
      </div>

      <div style={CARD}>
        <FieldLabel>The loop closes here</FieldLabel>
        <p style={{ fontSize: 15, lineHeight: 1.6, margin: "0 0 16px", maxWidth: 680 }}>
          Every customer teaches the squads what a good lead actually looked like. That is why run two is cheaper than
          run one — and why it stops asking you the same questions.
        </p>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(230px,1fr))", gap: 14, marginBottom: 18 }}>
          {LOOP_BACK.map((l) => (
            <div key={l.title} style={{ borderLeft: `3px solid ${ACCENT}`, paddingLeft: 12 }}>
              <div style={{ fontSize: 13.5, fontWeight: 800, lineHeight: 1.35, marginBottom: 4 }}>{l.title}</div>
              <div style={{ fontSize: 12.5, lineHeight: 1.5, color: ink(0.85) }}>{l.body}</div>
            </div>
          ))}
        </div>
        <button type="button" className="btn btn-accent" style={{ fontSize: 13.5, padding: "12px 22px" }} onClick={onNextRun}>
          Start run two with what we learned →
        </button>
      </div>
    </div>
  );
}