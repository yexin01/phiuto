"use client";

import { useMemo } from "react";

import { BG, INK, ink } from "@/lib/tokens";

import type { Lead } from "./data";
import { buildHome } from "./growthData";
import { CAPS, HAIRLINE, MONO } from "./ui";

/** A "day two and beyond" dashboard \u2014 what needs the visitor today,
 * assembled from the work the fleet did overnight. */
export function HomePanel({ leads, onOpenConversations }: { leads: Lead[]; onOpenConversations: () => void }) {
  const home = useMemo(() => buildHome(leads), [leads]);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div style={{ border: `2px solid ${INK}`, background: BG, padding: "clamp(20px,3vw,30px)" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 14 }}>
          <span style={{ ...CAPS, fontSize: 11 }}>Start here</span>
          <span style={{ marginLeft: "auto", fontFamily: MONO, fontSize: 11.5, color: ink(0.7) }}>Tuesday, 9 September</span>
        </div>
        <h3 style={{ fontSize: "clamp(22px,3.4vw,34px)", fontWeight: 800, letterSpacing: "-0.01em", lineHeight: 1.15, margin: "0 0 14px", maxWidth: 760 }}>
          {home.heroTitle}
        </h3>
        <p style={{ fontSize: 15, lineHeight: 1.6, color: ink(0.85), margin: "0 0 8px", maxWidth: 600 }}>{home.heroWhy}</p>
        <div style={{ fontFamily: MONO, fontSize: 11, lineHeight: 1.5, color: ink(0.68), marginBottom: 20 }}>{home.heroSource}</div>
        <button type="button" className="btn btn-accent" style={{ fontSize: 14, padding: "13px 24px" }} onClick={onOpenConversations}>
          Read the drafted reply →
        </button>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(268px,1fr))", gap: 14 }}>
        {home.blocks.map((b) => (
          <div key={b.title} style={{ border: `2px solid ${INK}`, background: BG, padding: 18, display: "flex", flexDirection: "column" }}>
            <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 4 }}>
              <span style={{ fontSize: 13, fontWeight: 800 }}>{b.title}</span>
              <span style={{ marginLeft: "auto", fontFamily: MONO, fontSize: 20, fontWeight: 700, letterSpacing: "-0.02em" }}>{b.count}</span>
            </div>
            <div style={{ fontSize: 11.5, color: ink(0.65), marginBottom: 12 }}>{b.sub}</div>
            <div style={{ display: "flex", flexDirection: "column", marginBottom: 14 }}>
              {b.items.map((it, i) => (
                <div key={i} style={{ display: "flex", alignItems: "baseline", gap: 9, padding: "7px 0", borderBottom: `1px solid ${HAIRLINE}` }}>
                  <span style={{ flex: "none", fontSize: 12.5, fontWeight: 800 }}>{it.a}</span>
                  <span style={{ minWidth: 0, fontSize: 11.5, color: ink(0.65), overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{it.b}</span>
                  <span style={{ marginLeft: "auto", flex: "none", fontFamily: MONO, fontSize: 11.5, color: ink(0.7) }}>{it.c}</span>
                </div>
              ))}
            </div>
            <span style={{ marginTop: "auto", alignSelf: "flex-start", background: BG, border: `1px solid ${ink(0.3)}`, padding: "8px 15px", fontSize: 12, fontWeight: 800 }}>
              {b.goLabel}
            </span>
          </div>
        ))}
      </div>

      <div style={{ border: `1px solid ${ink(0.3)}`, padding: 20 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 14 }}>
          <span style={{ fontSize: 13, fontWeight: 800 }}>What the fleet did while you slept</span>
          <span style={{ marginLeft: "auto", fontSize: 11.5, color: ink(0.65) }}>23:00 — 07:00</span>
        </div>
        <div style={{ display: "flex", flexDirection: "column" }}>
          {home.night.map((n) => (
            <div key={n.agent + n.at} style={{ display: "flex", alignItems: "baseline", gap: 12, padding: "9px 0", borderBottom: `1px solid ${HAIRLINE}` }}>
              <span style={{ flex: "none", fontFamily: MONO, fontSize: 11, color: ink(0.62), width: 44 }}>{n.at}</span>
              <span style={{ flex: "none", fontSize: 12, fontWeight: 800, width: "min(34%,168px)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{n.agent}</span>
              <span style={{ minWidth: 0, fontSize: 12.5, color: ink(0.82) }}>{n.text}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}