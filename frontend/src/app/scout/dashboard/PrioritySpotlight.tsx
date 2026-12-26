"use client";

import type { CSSProperties } from "react";

import { FramedText, QuoteFrame, ReadFrom, anySource, checkedSource, fits, hostOf, reasonToCall, roleName, roleToReach, signalLabel, text, timingUnknown } from "../LeadDossier";
import type { GoalSpec, Lead } from "../types";
import { buttonClass } from "../ui";

const LINE: CSSProperties = { fontFamily: "var(--font-sans)", fontSize: "var(--text-note)", color: "var(--color-text)", margin: 0 };

export function PrioritySpotlight({
  lead,
  goal,
  onWorkLead,
}: {
  lead: Lead;
  goal: GoalSpec | null;
  onWorkLead: (id: string) => void;
}) {
  // the card names a company to work: one the scout could not settle is not that
  if (!fits(lead)) return null;
  const company = lead.company;
  const targetRole = roleName(roleToReach(goal)) || "Role not settled";
  const call = reasonToCall(lead);
  const source = call ? (checkedSource(call.evidence) ?? anySource(call.evidence)) : null;
  const drafted = text(lead.approach?.facts_to_mention?.[0]) || text(lead.approach?.angle);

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
          Open this company
        </button>
      </div>

      {/* the highlighter is for the one confirmed reason to call; a model's draft is framed and plain */}
      {call ? (
        <div style={{ minWidth: 0 }}>
          <p style={LINE}>
            <strong style={{ color: "var(--color-ink-2)" }}>Reason to call now:</strong> <span className="mk-signal">{signalLabel(call)}</span>
          </p>
          {text(call.summary) ? (
            <ReadFrom host={source ? hostOf(source.url) : ""}>
              <FramedText>{text(call.summary)}</FramedText>
            </ReadFrom>
          ) : null}
        </div>
      ) : (
        <div style={{ minWidth: 0 }}>
          <p style={LINE}>{timingUnknown(lead) || "No confirmed reason to call yet. Open the company for the evidence."}</p>
          {drafted ? (
            <QuoteFrame label="Angle drafted by the scout from what it read">
              <FramedText>{drafted}</FramedText>
            </QuoteFrame>
          ) : null}
        </div>
      )}
    </div>
  );
}
