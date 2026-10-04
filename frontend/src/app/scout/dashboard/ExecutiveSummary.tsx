"use client";

import type { CSSProperties } from "react";
import type { Lead, Rejected } from "../types";
import { DATA_FONT, MICRO, plural } from "../ui";

const METRIC_CARD: CSSProperties = {
  background: "var(--color-surface)",
  border: "1px solid var(--color-hairline)",
  borderRadius: "var(--radius-md)",
  padding: "clamp(12px, 1.8vw, 18px)",
  display: "grid",
  gap: "var(--space-1)",
};

const NUMBER: CSSProperties = {
  fontFamily: DATA_FONT,
  fontSize: "clamp(26px, 2.5vw, 36px)",
  fontWeight: 700,
  lineHeight: 1,
  letterSpacing: "-0.02em",
  color: "var(--color-text)",
};

export function ExecutiveSummary({ leads, rejected }: { leads: Lead[]; rejected: Rejected[] }) {
  const totalLeads = leads.length;
  const highFitCount = leads.filter((l) => (l.confidence?.company_fit ?? 0) >= 0.75).length;
  const triggerCount = leads.filter((l) => l.signals && l.signals.length > 0).length;
  const totalEvaluated = totalLeads + rejected.length;
  // Conservative estimate: 20-25 mins saved per account compared to manual registry & website checks
  const hoursSaved = totalEvaluated === 0 ? 0 : Math.max(1, Math.round(totalEvaluated * 0.35));

  return (
    <div
      style={{
        display: "grid",
        gridTemplateColumns: "repeat(auto-fit, minmax(min(180px, 100%), 1fr))",
        gap: "var(--space-3)",
        marginBottom: "var(--space-4)",
      }}
      aria-label="Executive summary metrics"
    >
      <div style={METRIC_CARD}>
        <span style={{ ...MICRO, color: "var(--color-pencil)", fontWeight: 700 }}>HIGH-FIT TARGETS</span>
        <div style={NUMBER}>
          {highFitCount}
          <span style={{ fontSize: "var(--text-ui)", fontWeight: 500, color: "var(--color-graphite)", marginLeft: 6 }}>
            / {totalLeads} total
          </span>
        </div>
        <p style={{ ...MICRO, margin: 0, color: "var(--color-ink-2)" }}>
          Strictly verified against your product capabilities and ICP.
        </p>
      </div>

      <div style={METRIC_CARD}>
        <span style={{ ...MICRO, color: "var(--color-accent)", fontWeight: 700 }}>TIMING TRIGGERS</span>
        <div style={NUMBER}>{triggerCount}</div>
        <p style={{ ...MICRO, margin: 0, color: "var(--color-ink-2)" }}>
          {plural(triggerCount, "account has", "accounts have")} live hiring or organizational catalysts.
        </p>
      </div>

      <div style={METRIC_CARD}>
        <span style={{ ...MICRO, color: "var(--color-graphite)", fontWeight: 700 }}>HOURS SAVED</span>
        <div style={NUMBER}>
          ~{hoursSaved}
          <span style={{ fontSize: "var(--text-ui)", fontWeight: 500, color: "var(--color-graphite)", marginLeft: 4 }}>
            hrs
          </span>
        </div>
        <p style={{ ...MICRO, margin: 0, color: "var(--color-ink-2)" }}>
          Across {totalEvaluated} companies screened through Nordic registries and live pages.
        </p>
      </div>
    </div>
  );
}
