"use client";

import type { CSSProperties } from "react";
import type { GoalSpec, Lead } from "../types";
import { DATA_FONT, MICRO, buttonClass } from "../ui";

const SPOTLIGHT_BOX: CSSProperties = {
  background: "linear-gradient(135deg, var(--color-surface) 0%, var(--color-surface-soft) 100%)",
  border: "1.5px solid var(--color-pencil)",
  borderRadius: "var(--radius-md)",
  padding: "clamp(16px, 2.2vw, 24px)",
  display: "grid",
  gap: "var(--space-2)",
  marginBottom: "var(--space-6)",
};

export function PrioritySpotlight({
  lead,
  goal,
  onWorkLead,
}: {
  lead: Lead;
  goal: GoalSpec | null;
  onWorkLead: (id: string) => void;
}) {
  const company = lead.company;
  const targetRole = goal?.persona?.[0]?.titles?.[0] ?? goal?.persona?.[0]?.function ?? "Decision Maker";
  const hook =
    lead.signals?.[0]?.summary ||
    lead.approach?.facts_to_mention?.[0] ||
    lead.approach?.angle ||
    "Strongest alignment with your ICP criteria and Nordic company filings.";

  const fitPercent =
    typeof lead.confidence?.company_fit === "number" ? Math.round(lead.confidence.company_fit * 100) : 90;

  return (
    <div style={SPOTLIGHT_BOX} role="region" aria-label="Top priority lead spotlight">
      <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "baseline", gap: "var(--space-2)" }}>
        <span
          style={{
            ...MICRO,
            color: "var(--color-pencil)",
            fontWeight: 700,
            letterSpacing: "0.04em",
          }}
        >
          ★ START HERE: TOP PRIORITY THIS WEEK
        </span>
        <span style={{ fontFamily: "var(--font-sans)", fontSize: "var(--text-micro)", color: "var(--color-graphite)" }}>
          Fit: <strong data-num style={{ fontFamily: DATA_FONT, color: "var(--color-text)" }}>{fitPercent}%</strong>
        </span>
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: "var(--space-3)" }}>
        <div>
          <h3
            style={{
              fontFamily: "var(--font-serif)",
              fontSize: "clamp(20px, 2vw, 24px)",
              fontWeight: 540,
              color: "var(--color-text)",
              margin: "2px 0 4px",
            }}
          >
            {company.name}
          </h3>
          <p style={{ fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", color: "var(--color-ink-2)", margin: 0 }}>
            Target role: <strong style={{ color: "var(--color-text)" }}>{targetRole}</strong>
            {company.city ? ` • ${company.city}, ${company.country ?? "SE"}` : ""}
          </p>
        </div>

        <button
          type="button"
          className={buttonClass("ink")}
          onClick={() => onWorkLead(lead.id)}
          style={{
            fontSize: "var(--text-ui)",
            padding: "8px 18px",
            minHeight: 40,
            cursor: "pointer",
          }}
        >
          Work this lead →
        </button>
      </div>

      <div
        style={{
          marginTop: "var(--space-2)",
          padding: "var(--space-2) var(--space-3)",
          background: "var(--color-bg)",
          borderRadius: "var(--radius-sm)",
          borderLeft: "3px solid var(--color-highlight)",
        }}
      >
        <p style={{ fontFamily: "var(--font-sans)", fontSize: "var(--text-note)", color: "var(--color-text)", margin: 0 }}>
          <strong style={{ color: "var(--color-ink-2)" }}>Angle to lead with:</strong> {hook}
        </p>
      </div>
    </div>
  );
}
