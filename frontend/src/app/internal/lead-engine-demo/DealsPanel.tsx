"use client";

import { useMemo } from "react";

import { Mark } from "@/components/Proof";

import type { Lead } from "./data";
import { buildDealBoard, DEAL_STATS } from "./pipelineData";
import { Illustrative, StatTile } from "./ui";

const SANS = "var(--font-sans)";
const SERIF = "var(--font-serif)";
const HAIR = "1px solid var(--color-hairline)";
const RULE = "1px solid var(--color-divider)";

/**
 * The deal board across the funnel's four stages, set as ruled columns. Every
 * deal still names the squad and the signal that found it, so a deal is never
 * divorced from why it exists. The one move to make today carries the
 * highlighter.
 */
export function DealsPanel({ leads, onOpenLead }: { leads: Lead[]; onOpenLead: (leadId: string) => void }) {
  const board = useMemo(() => buildDealBoard(leads), [leads]);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "clamp(36px, 4.5vw, 56px)" }}>
      {/* The tallies. */}
      <div>
        <div style={{ display: "flex", justifyContent: "flex-end", paddingBottom: 10 }}>
          <Illustrative />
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
          {DEAL_STATS.map((d) => (
            <StatTile key={d.label} label={d.label} value={d.value} />
          ))}
        </div>
      </div>

      {/* The board. */}
      <div
        data-proof="scroll"
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(min(15rem, 100%), 1fr))",
          gap: "36px clamp(20px, 2.4vw, 32px)",
          alignItems: "start",
        }}
      >
        {board.map((col) => (
          <section key={col.stage} style={{ minWidth: 0 }}>
            <header
              style={{
                display: "flex",
                alignItems: "baseline",
                gap: 10,
                paddingBottom: 10,
                borderBottom: "2px solid var(--color-text)",
              }}
            >
              <h3 style={{ fontFamily: SANS, fontSize: 15, fontWeight: 650, letterSpacing: 0, margin: 0 }}>{col.stage}</h3>
              <span style={{ marginLeft: "auto", fontSize: 13.5, color: "var(--color-graphite)", fontVariantNumeric: "tabular-nums" }}>
                {col.deals.length}
              </span>
            </header>

            {col.deals.length === 0 ? (
              <p className="hint" style={{ margin: 0, padding: "14px 0", borderBottom: HAIR }}>
                No deals yet.
              </p>
            ) : (
              <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
                {col.deals.map((d, i) => (
                  <li key={`${col.stage}-${d.leadId}-${i}`} className="row-hover" style={{ borderBottom: HAIR }}>
                    <button
                      type="button"
                      onClick={() => onOpenLead(d.leadId)}
                      style={{
                        width: "100%",
                        textAlign: "left",
                        cursor: "pointer",
                        border: 0,
                        background: "transparent",
                        color: "var(--color-text)",
                        fontFamily: SANS,
                        padding: "14px 6px 15px 0",
                        display: "flex",
                        flexDirection: "column",
                        gap: 3,
                      }}
                    >
                      <span style={{ display: "flex", alignItems: "baseline", gap: 10 }}>
                        <span style={{ minWidth: 0, fontSize: 15, fontWeight: 650 }}>{d.company}</span>
                        <span
                          style={{
                            marginLeft: "auto",
                            fontFamily: SERIF,
                            fontSize: 17,
                            fontWeight: 480,
                            fontVariantNumeric: "tabular-nums lining-nums",
                            whiteSpace: "nowrap",
                          }}
                        >
                          {d.value}
                        </span>
                      </span>
                      <span style={{ fontSize: 13.5, color: "var(--color-ink-2)" }}>{d.who}</span>
                      <span style={{ fontSize: 13, lineHeight: 1.45, color: "var(--color-graphite)", marginTop: 4 }}>
                        Found by {d.foundBy}
                        <span style={{ display: "block" }}>{d.signal}</span>
                      </span>
                      <span
                        style={{
                          marginTop: 8,
                          fontSize: 14,
                          lineHeight: 1.45,
                          fontWeight: d.nextIsWon || d.nudge ? 650 : 550,
                          color: d.nextIsWon || d.nudge ? "var(--color-text)" : "var(--color-ink-2)",
                        }}
                      >
                        {d.nudge ? <Mark kind="signal">{d.next}</Mark> : d.next}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>
        ))}
      </div>
    </div>
  );
}
