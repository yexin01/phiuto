"use client";

import type { GoalSpec, Lead } from "../types";
import { buttonClass } from "../ui";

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
  const targetRole = goal?.persona?.[0]?.titles?.[0] ?? goal?.persona?.[0]?.function ?? "Role not settled";
  const hook =
    lead.signals?.[0]?.summary ||
    lead.approach?.facts_to_mention?.[0] ||
    lead.approach?.angle ||
    "No angle found yet. Open the company for the evidence.";

  const fitPercent =
    typeof lead.confidence?.company_fit === "number" ? Math.round(lead.confidence.company_fit * 100) : null;

  return (
    <div className="op-spot" role="region" aria-label="The top company in this list">
      <div className="op-spot-head">
        <span>The top company in this list</span>
        {fitPercent === null ? null : (
          <span>
            Fit: <strong data-num style={{ color: "var(--color-text)" }}>{fitPercent}%</strong>
          </span>
        )}
      </div>

      <div className="op-spot-body">
        <div>
          <h3>{company.name}</h3>
          <p>
            Target role: <strong style={{ color: "var(--color-text)" }}>{targetRole}</strong>
            {company.city ? `, ${[company.city, company.country].filter(Boolean).join(", ")}` : ""}
          </p>
        </div>

        <button type="button" className={buttonClass("ink")} onClick={() => onWorkLead(lead.id)}>
          Work this lead
        </button>
      </div>

      <p style={{ fontFamily: "var(--font-sans)", fontSize: "var(--text-note)", color: "var(--color-text)", margin: 0 }}>
        <strong style={{ color: "var(--color-ink-2)" }}>Angle to lead with:</strong> <span className="mk-signal">{hook}</span>
      </p>
    </div>
  );
}
