"use client";

import { BG, GRAPHITE, INK, INK_2, OK, PENCIL, PENCIL_WASH, ink } from "@/lib/tokens";

import type { DisplacementPlaybook } from "../data";
import { CAPS, CARD, HAIRLINE } from "../ui";

export interface DisplacementPlaybookViewProps {
  playbook: DisplacementPlaybook;
  company: string;
}

export function DisplacementPlaybookView({ playbook, company }: DisplacementPlaybookViewProps) {
  const isHighFriction = playbook.frictionLevel === "high";
  const frictionBadgeColor = isHighFriction ? ink(0.6) : OK;

  return (
    <div style={{ ...CARD, padding: "clamp(16px, 2.5vw, 24px)", display: "flex", flexDirection: "column", gap: 14 }}>
      {/* Header */}
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "baseline", justifyContent: "space-between", gap: 8 }}>
        <div>
          <span style={{ ...CAPS, color: PENCIL, textTransform: "uppercase", letterSpacing: "0.06em", display: "block" }}>
            Incumbent Displacement & Wedge Playbook
          </span>
          <p style={{ margin: "4px 0 0", fontSize: 13, color: GRAPHITE, lineHeight: 1.4 }}>
            Do not propose rip-and-replace against {playbook.incumbentVendor} at {company}. Land with a non-disruptive coexistence wedge.
          </p>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <span
            style={{
              padding: "3px 8px",
              borderRadius: 2,
              fontSize: 11.5,
              fontWeight: 600,
              background: PENCIL_WASH,
              color: INK,
              border: `1px solid ${HAIRLINE}`,
              fontFamily: "var(--font-sans)",
            }}
          >
            {playbook.incumbentCategory}
          </span>
          <span
            style={{
              padding: "3px 8px",
              borderRadius: 2,
              fontSize: 11.5,
              fontWeight: 650,
              background: ink(0.04),
              color: frictionBadgeColor,
              border: `1px solid ${HAIRLINE}`,
              fontFamily: "var(--font-sans)",
            }}
          >
            {playbook.frictionLevel.toUpperCase()} FRICTION
          </span>
        </div>
      </div>

      {/* Grid: Vulnerability & Wedge Strategy */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))",
          gap: 12,
        }}
      >
        {/* Card 1: Detected Incumbent & Vulnerability */}
        <div
          style={{
            padding: "12px 16px",
            background: BG,
            border: `1px solid ${HAIRLINE}`,
            borderRadius: 2,
            display: "flex",
            flexDirection: "column",
            gap: 6,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <span style={{ ...CAPS, fontSize: 11, color: GRAPHITE }}>Incumbent Footprint</span>
            <span style={{ fontSize: 11.5, fontFamily: "var(--font-mono)", fontWeight: 600, color: INK_2 }}>
              Renewal: {playbook.estimatedRenewalQuarter}
            </span>
          </div>
          <h4 style={{ margin: 0, fontSize: 15, fontWeight: 650, color: INK }}>{playbook.incumbentVendor}</h4>
          <p style={{ margin: 0, fontSize: 12.5, lineHeight: 1.45, color: INK_2 }}>
            <strong style={{ color: INK, fontWeight: 600 }}>Contract Vulnerability:</strong> {playbook.contractVulnerability}
          </p>
        </div>

        {/* Card 2: Low-Risk Wedge Strategy */}
        <div
          style={{
            padding: "12px 16px",
            background: PENCIL_WASH,
            border: `1px solid ${ink(0.18)}`,
            borderLeft: `3px solid ${OK}`,
            borderRadius: 2,
            display: "flex",
            flexDirection: "column",
            gap: 6,
          }}
        >
          <span style={{ ...CAPS, fontSize: 11, color: PENCIL }}>Recommended Land & Expand Wedge</span>
          <p style={{ margin: 0, fontSize: 13, lineHeight: 1.45, color: INK, fontWeight: 550 }}>
            {playbook.wedgeStrategy}
          </p>
        </div>
      </div>

      {/* Coexistence & Technical Payoff */}
      <div
        style={{
          padding: "12px 16px",
          background: ink(0.02),
          border: `1px solid ${HAIRLINE}`,
          borderRadius: 2,
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))",
          gap: "10px 20px",
        }}
      >
        <div>
          <span style={{ ...CAPS, fontSize: 11, color: GRAPHITE }}>Parallel Coexistence Architecture</span>
          <p style={{ margin: "2px 0 0", fontSize: 12.5, lineHeight: 1.4, color: INK_2 }}>
            {playbook.coExistencePath}
          </p>
        </div>
        <div>
          <span style={{ ...CAPS, fontSize: 11, color: PENCIL }}>Quantified Technical Payoff</span>
          <p style={{ margin: "2px 0 0", fontSize: 12.5, lineHeight: 1.4, color: INK, fontWeight: 600 }}>
            {playbook.technicalPayoff}
          </p>
        </div>
      </div>
    </div>
  );
}
