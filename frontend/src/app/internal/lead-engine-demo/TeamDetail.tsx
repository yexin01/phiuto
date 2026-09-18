"use client";

import { ACCENT, BG, INK, ink } from "@/lib/tokens";

import { FLEET } from "./data";
import { HAIRLINE, MONO } from "./ui";

/** The expanded "Meet the whole team" view \u2014 same six functions as the
 * compact intro cards, with a role-by-role headcount bar and the tools
 * each function is allowed to use. */
export function TeamDetail({ onClose }: { onClose: () => void }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div style={{ display: "flex", alignItems: "flex-end", gap: 16, flexWrap: "wrap" }}>
        <div style={{ minWidth: 0 }}>
          <div style={{ fontSize: 11, fontWeight: 800, letterSpacing: "0.12em", textTransform: "uppercase", color: ACCENT, marginBottom: 8 }}>
            The fleet · 100 agents
          </div>
          <h2 style={{ fontSize: "clamp(24px,3.2vw,36px)", fontWeight: 800, letterSpacing: "-0.01em", lineHeight: 1.15, margin: 0, maxWidth: 680 }}>
            One hundred agents in six functions — each with its speciality, its tools and one rule it will not break.
          </h2>
        </div>
        <button
          type="button"
          onClick={onClose}
          style={{ marginLeft: "auto", background: BG, border: `1px solid ${ink(0.3)}`, padding: "10px 18px", fontSize: 13, fontWeight: 800, cursor: "pointer" }}
        >
          Back to work
        </button>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(330px,1fr))", gap: 8 }}>
        {FLEET.map((f) => {
          const maxRoleCount = Math.max(...f.roles.map((r) => r.n));
          return (
            <div key={f.key} style={{ border: `2px solid ${INK}`, background: BG, padding: 20 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 11, marginBottom: 13 }}>
                <span style={{ fontSize: 21, fontWeight: 800, letterSpacing: "-0.01em" }}>{f.title}</span>
                <span style={{ marginLeft: "auto", textAlign: "right" }}>
                  <span style={{ display: "block", fontFamily: MONO, fontSize: 19, fontWeight: 700, letterSpacing: "-0.02em", color: ACCENT }}>{f.n}</span>
                  <span style={{ display: "block", fontSize: 10, fontWeight: 800, letterSpacing: "0.07em", textTransform: "uppercase", color: ink(0.6) }}>agents</span>
                </span>
              </div>
              <div style={{ fontSize: 13.5, lineHeight: 1.55, color: ink(0.85), marginBottom: 15 }}>{f.blurb}</div>
              <div style={{ display: "flex", flexDirection: "column", gap: 7, marginBottom: 15 }}>
                {f.roles.map((r) => (
                  <div key={r.role} style={{ display: "flex", alignItems: "center", gap: 10 }}>
                    <span style={{ flex: "none", width: 118, fontSize: 12, fontWeight: 500 }}>{r.role}</span>
                    <span style={{ flex: 1, height: 5, background: ink(0.07), overflow: "hidden" }}>
                      <span style={{ display: "block", height: "100%", width: `${Math.round((r.n / maxRoleCount) * 100)}%`, background: ink(0.4) }} />
                    </span>
                    <span style={{ flex: "none", fontFamily: MONO, fontSize: 11.5, color: ink(0.72), width: 18, textAlign: "right" }}>{r.n}</span>
                  </div>
                ))}
              </div>
              <div style={{ fontSize: 11, fontWeight: 800, color: ink(0.72), marginBottom: 7 }}>Tools it can use</div>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginBottom: 14 }}>
                {f.tools.map((tool) => (
                  <span key={tool} style={{ fontSize: 11.5, fontWeight: 500, color: ink(0.8), background: ink(0.05), padding: "4px 10px" }}>
                    {tool}
                  </span>
                ))}
              </div>
              <div style={{ borderTop: `1px solid ${HAIRLINE}`, paddingTop: 11, fontSize: 11.5, lineHeight: 1.5, color: ink(0.75) }}>{f.rule}</div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
