"use client";

import { useMemo } from "react";

import { Tick } from "@/components/Proof";

import { buildCustomers, LOOP_BACK } from "./growthData";
import { Illustrative } from "./ui";

const SANS = "var(--font-sans)";
const SERIF = "var(--font-serif)";
const HAIR = "1px solid var(--color-hairline)";
const RULE = "1px solid var(--color-divider)";

/**
 * The accounts already won: health, expansion and churn risk, each traced back
 * to the squad and signal watching it. A risk is set in the red pencil; the
 * rest is ink. Then the loop back into the next run.
 */
export function CustomerSuccessPanel({ onNextRun }: { onNextRun: () => void }) {
  const customers = useMemo(() => buildCustomers(), []);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "clamp(48px, 6vw, 80px)" }}>
      <div>
        <div style={{ display: "flex", alignItems: "baseline", flexWrap: "wrap", gap: "2px 12px", paddingBottom: 12, borderBottom: RULE }}>
          <h3 style={{ fontFamily: SANS, fontSize: 15, fontWeight: 650, letterSpacing: 0, margin: 0 }}>
            Customers
          </h3>
          <span style={{ marginLeft: "auto" }}>
            <Illustrative>Illustrative customers and usage</Illustrative>
          </span>
        </div>

        <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
          {customers.map((c) => {
            const risk = c.health !== "Healthy";
            const tone = risk ? "var(--color-cut)" : "var(--color-text)";
            return (
              <li
                key={c.company}
                style={{
                  display: "flex",
                  flexWrap: "wrap",
                  gap: "18px clamp(24px, 4vw, 56px)",
                  padding: "clamp(22px, 2.6vw, 30px) 0",
                  borderBottom: HAIR,
                }}
              >
                {/* The account and its health. */}
                <div style={{ flex: "1 1 260px", minWidth: 0 }}>
                  <div style={{ display: "flex", alignItems: "baseline", gap: 12, marginBottom: 4 }}>
                    <span style={{ fontFamily: SERIF, fontSize: 24, fontWeight: 540, letterSpacing: "-0.012em", lineHeight: 1.15 }}>
                      {c.company}
                    </span>
                    <span
                      style={{
                        marginLeft: "auto",
                        display: "inline-flex",
                        alignItems: "center",
                        gap: 6,
                        fontSize: 13.5,
                        fontWeight: 650,
                        color: tone,
                        whiteSpace: "nowrap",
                      }}
                    >
                      {risk ? <Tick kind="cut" size={12} /> : null}
                      {c.health}
                    </span>
                  </div>
                  <p style={{ margin: "0 0 14px", fontSize: 13.5, color: "var(--color-graphite)" }}>
                    {c.plan}, live {c.since}
                  </p>
                  <span aria-hidden="true" style={{ display: "block", height: 5, background: "var(--color-hairline)", marginBottom: 7 }}>
                    <span style={{ display: "block", height: "100%", width: `${c.pct}%`, background: tone }} />
                  </span>
                  <p style={{ margin: 0, fontSize: 13.5, color: "var(--color-ink-2)" }}>{c.usage}</p>
                </div>

                {/* What the squad watching it saw. */}
                <div style={{ flex: "1.5 1 300px", minWidth: 0 }}>
                  <p style={{ margin: "0 0 4px", fontSize: 13.5, fontWeight: 650, color: risk ? "var(--color-cut)" : "var(--color-ink-2)" }}>
                    {c.signalKind}
                  </p>
                  <p style={{ margin: "0 0 8px", fontFamily: SERIF, fontSize: 17, lineHeight: 1.55, maxWidth: "58ch" }}>{c.signal}</p>
                  <p style={{ margin: 0, fontSize: 13, color: "var(--color-graphite)" }}>
                    Spotted by {c.by}, {c.ago}
                  </p>
                </div>
              </li>
            );
          })}
        </ul>
      </div>

      {/* The loop back into the next run. */}
      <div
        data-cols
        style={{ display: "grid", gridTemplateColumns: "minmax(0, 1fr) minmax(0, 1.25fr)", gap: "clamp(28px, 5vw, 72px)", alignItems: "start" }}
      >
        <div style={{ minWidth: 0 }}>
          <h3 style={{ fontSize: "var(--text-h3)", fontWeight: 540, lineHeight: 1.15, margin: "0 0 12px" }}>The loop closes here</h3>
          <p style={{ fontFamily: SERIF, fontSize: 17, lineHeight: 1.6, color: "var(--color-ink-2)", margin: "0 0 24px", maxWidth: "52ch" }}>
            Every customer teaches the squads what a good lead actually looked like. That is why run two is cheaper than run one — and
            why it stops asking you the same questions.
          </p>
          <button type="button" className="btn btn-ink" onClick={onNextRun}>
            Start run two with what we learned
          </button>
        </div>
        <ul style={{ listStyle: "none", margin: 0, padding: 0, borderTop: RULE }}>
          {LOOP_BACK.map((l) => (
            <li key={l.title} style={{ padding: "16px 0", borderBottom: HAIR }}>
              <span style={{ display: "block", fontSize: 15, fontWeight: 650, lineHeight: 1.35 }}>{l.title}</span>
              <span style={{ display: "block", fontSize: 14.5, lineHeight: 1.55, color: "var(--color-ink-2)", marginTop: 4 }}>{l.body}</span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
