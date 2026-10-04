"use client";

import { useMemo } from "react";

import type { Lead } from "./data";
import { buildThreads } from "./pipelineData";

const SANS = "var(--font-sans)";
const SERIF = "var(--font-serif)";
const HAIR = "1px solid var(--color-hairline)";
const RULE = "1px solid var(--color-divider)";

/** The replies that want a move: the rest are waiting on the other side. */
const LIVE = new Set(["Meeting booked", "Interested"]);

/**
 * The reply inbox: one thread per row, their words set as a pull line, and
 * the suggested next move beside it with the agent that suggested it. Nothing
 * here sends anything: the two actions only take you to the lead or to the
 * deal board below.
 */
export function ConversationsPanel({
  leads,
  onOpenLead,
  onDeals,
}: {
  leads: Lead[];
  onOpenLead: (leadId: string) => void;
  onDeals: () => void;
}) {
  const threads = useMemo(() => buildThreads(leads), [leads]);

  return (
    <ul style={{ listStyle: "none", margin: 0, padding: 0, borderTop: RULE }}>
      {threads.map((t, i) => {
        const live = LIVE.has(t.state);
        return (
          <li
            key={`${t.leadId}-${i}`}
            style={{
              display: "flex",
              flexWrap: "wrap",
              gap: "20px clamp(24px, 4vw, 56px)",
              alignItems: "flex-start",
              padding: "clamp(22px, 2.6vw, 30px) 0",
              borderBottom: HAIR,
            }}
          >
            {/* Their side. */}
            <div style={{ flex: "1.45 1 320px", minWidth: 0 }}>
              <div style={{ display: "flex", alignItems: "baseline", flexWrap: "wrap", gap: "2px 14px", marginBottom: 12 }}>
                <span style={{ fontSize: 16, fontWeight: 650 }}>{t.company}</span>
                <span style={{ fontSize: 13.5, color: "var(--color-ink-2)" }}>{t.contact}</span>
                <span style={{ fontSize: 13, color: "var(--color-graphite)" }}>{t.city}</span>
                <span style={{ fontSize: 13, color: "var(--color-graphite)" }}>{t.signal} signal</span>
                <span
                  style={{
                    marginLeft: "auto",
                    fontSize: 13.5,
                    fontWeight: live ? 650 : 400,
                    color: live ? "var(--color-text)" : "var(--color-graphite)",
                  }}
                >
                  {t.state}
                </span>
              </div>
              <p
                style={{
                  fontFamily: SERIF,
                  fontSize: "clamp(18px, 1.55vw, 21px)",
                  fontWeight: 450,
                  lineHeight: 1.42,
                  letterSpacing: "-0.006em",
                  textIndent: "-0.42em",
                  margin: "0 0 10px",
                  maxWidth: "46ch",
                }}
              >
                &ldquo;{t.message}&rdquo;
              </p>
              <p className="hint" style={{ margin: 0 }}>
                {t.meta}
              </p>
            </div>

            {/* The suggested move. */}
            <div style={{ flex: "1 1 240px", minWidth: 0, fontFamily: SANS }}>
              <p style={{ margin: "0 0 4px", fontSize: 15, fontWeight: 650 }}>{t.actLabel}</p>
              <p style={{ margin: "0 0 8px", fontSize: 14.5, lineHeight: 1.55, color: "var(--color-ink-2)" }}>{t.suggestion}</p>
              <p style={{ margin: "0 0 10px", fontSize: 13, color: "var(--color-graphite)" }}>Suggested by {t.by}</p>
              <div style={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: "4px 20px" }}>
                <button type="button" className="btn btn-quiet" onClick={() => onOpenLead(t.leadId)}>
                  Why this lead
                </button>
                <button type="button" className="btn btn-quiet" onClick={onDeals}>
                  See the deal board
                </button>
              </div>
            </div>
          </li>
        );
      })}
    </ul>
  );
}
