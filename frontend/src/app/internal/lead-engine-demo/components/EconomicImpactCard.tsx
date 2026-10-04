"use client";

import { BG, GRAPHITE, INK, INK_2, OK, PENCIL, PENCIL_WASH, ink } from "@/lib/tokens";

import type { EconomicImpact } from "../data";
import { CAPS, CARD, HAIRLINE, MONO } from "../ui";

export interface EconomicImpactCardProps {
  impact: EconomicImpact;
  company: string;
}

export function EconomicImpactCard({ impact, company }: EconomicImpactCardProps) {
  return (
    <div style={{ ...CARD, padding: "clamp(16px, 2.5vw, 24px)", display: "flex", flexDirection: "column", gap: 14 }}>
      {/* Header */}
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "baseline", justifyContent: "space-between", gap: 8 }}>
        <div>
          <span style={{ ...CAPS, color: PENCIL, textTransform: "uppercase", letterSpacing: "0.06em", display: "block" }}>
            Financial ROI & Cost-of-Inaction Quantification
          </span>
          <p style={{ margin: "4px 0 0", fontSize: 13, color: GRAPHITE, lineHeight: 1.4 }}>
            Empower the sales rep with quantified financial leverage for the VP of Engineering / CFO conversation.
          </p>
        </div>
        <span
          style={{
            padding: "3px 8px",
            borderRadius: 2,
            fontSize: 11.5,
            fontWeight: 650,
            background: PENCIL_WASH,
            color: OK,
            border: `1px solid ${ink(0.18)}`,
            fontFamily: MONO,
          }}
        >
          {impact.projectedSavingsPercent}% INGEST REDUCTION
        </span>
      </div>

      {/* 3 Metric Tiles */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))",
          gap: 12,
        }}
      >
        {/* Baseline APM Spend */}
        <div
          style={{
            padding: "12px 14px",
            background: BG,
            border: `1px solid ${HAIRLINE}`,
            borderRadius: 2,
            display: "flex",
            flexDirection: "column",
            gap: 4,
          }}
        >
          <span style={{ ...CAPS, fontSize: 11, color: GRAPHITE }}>Current APM Baseline</span>
          <span
            style={{
              fontFamily: "var(--font-serif)",
              fontSize: 22,
              fontWeight: 600,
              color: INK,
              fontVariantNumeric: "tabular-nums",
            }}
          >
            €{(impact.baselineAnnualApmSpendEur / 1000).toFixed(0)}k<span style={{ fontSize: 13, color: GRAPHITE }}>/yr</span>
          </span>
          <span style={{ fontSize: 11.5, color: INK_2 }}>
            ~{impact.engineeringHeadcount} engs · ~{impact.estimatedMicroserviceCount} svcs
          </span>
        </div>

        {/* Projected Annual Savings */}
        <div
          style={{
            padding: "12px 14px",
            background: PENCIL_WASH,
            border: `1px solid ${ink(0.18)}`,
            borderLeft: `3px solid ${OK}`,
            borderRadius: 2,
            display: "flex",
            flexDirection: "column",
            gap: 4,
          }}
        >
          <span style={{ ...CAPS, fontSize: 11, color: PENCIL }}>Projected Annual Savings</span>
          <span
            style={{
              fontFamily: "var(--font-serif)",
              fontSize: 22,
              fontWeight: 600,
              color: OK,
              fontVariantNumeric: "tabular-nums",
            }}
          >
            €{(impact.projectedSavingsEur / 1000).toFixed(0)}k<span style={{ fontSize: 13, color: PENCIL }}>/yr</span>
          </span>
          <span style={{ fontSize: 11.5, color: INK_2, fontWeight: 550 }}>
            {impact.projectedSavingsPercent}% high-cardinality drop
          </span>
        </div>

        {/* Payback Period */}
        <div
          style={{
            padding: "12px 14px",
            background: BG,
            border: `1px solid ${HAIRLINE}`,
            borderRadius: 2,
            display: "flex",
            flexDirection: "column",
            gap: 4,
          }}
        >
          <span style={{ ...CAPS, fontSize: 11, color: GRAPHITE }}>Breakeven Payback</span>
          <span
            style={{
              fontFamily: "var(--font-serif)",
              fontSize: 22,
              fontWeight: 600,
              color: INK,
              fontVariantNumeric: "tabular-nums",
            }}
          >
            {impact.paybackPeriodWeeks} <span style={{ fontSize: 13, color: GRAPHITE }}>weeks</span>
          </span>
          <span style={{ fontSize: 11.5, color: INK_2 }}>
            Rapid OpenTelemetry setup
          </span>
        </div>
      </div>

      {/* Audit Basis Footer */}
      <div
        style={{
          padding: "10px 14px",
          background: ink(0.02),
          border: `1px solid ${HAIRLINE}`,
          borderRadius: 2,
          fontSize: 12,
          lineHeight: 1.45,
          color: GRAPHITE,
        }}
      >
        <strong style={{ color: INK, fontWeight: 600 }}>Economic modeling basis for {company}:</strong>{" "}
        {impact.calculationBasis}
      </div>

      {/* European CSRD Scope 3 & Green Cloud Telemetry Assessment */}
      <div
        style={{
          padding: "12px 14px",
          background: PENCIL_WASH,
          border: `1px solid ${ink(0.14)}`,
          borderRadius: 2,
          display: "flex",
          flexDirection: "column",
          gap: 6,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 6 }}>
          <span style={{ ...CAPS, color: OK, fontWeight: 700, fontSize: 11 }}>
            🌿 EU CSRD Directive 2022/2464 Scope 3 Compliance
          </span>
          <span style={{ fontSize: 11, fontFamily: MONO, color: GRAPHITE }}>
            AWS eu-north-1 (Stockholm Hydro/Wind)
          </span>
        </div>
        <p style={{ margin: 0, fontSize: 12, color: GRAPHITE, lineHeight: 1.4 }}>
          Mandatory value-chain audit ready. Migrating high-overhead APM agents to unified OpenTelemetry collectors saves{" "}
          <strong style={{ color: INK }}>
            ~{((impact.projectedSavingsEur * 0.00018)).toFixed(1)} tonnes CO2e/year
          </strong>{" "}
          of edge compute emissions, giving procurement an ESG-certified justification for vendor switch.
        </p>
      </div>
    </div>
  );
}
