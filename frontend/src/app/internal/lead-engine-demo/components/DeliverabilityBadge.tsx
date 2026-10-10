"use client";

import type { CSSProperties } from "react";

import { CUT, GRAPHITE, INK, PENCIL, ink } from "@/lib/tokens";

import type { DeliverabilityAuditResult } from "../gtmIntelligence";
import { CAPS, HAIRLINE, MONO } from "../ui";

export interface DeliverabilityBadgeProps {
  deliverability: DeliverabilityAuditResult;
  compact?: boolean;
}

export function DeliverabilityBadge({ deliverability, compact = false }: DeliverabilityBadgeProps) {
  const unverified = deliverability.bounceRiskCategory === "Unverified";
  const toneColor = unverified ? INK : deliverability.bounceRiskCategory === "Medium Risk" ? GRAPHITE : CUT;
  const washBg = unverified ? ink(0.04) : ink(0.06);
  const label = unverified ? "Not checked" : deliverability.bounceRiskCategory === "Medium Risk" ? "Consumer mailbox" : "Flagged";

  if (compact) {
    return (
      <span
        role="status"
        title={`${label}. Email domain ${deliverability.mxDomain || "unknown"}. No mailbox lookup was run.`}
        style={{
          display: "inline-flex",
          alignItems: "center",
          gap: 5,
          padding: "2px 7px",
          borderRadius: 2,
          fontSize: 11.5,
          fontFamily: "var(--font-sans)",
          fontWeight: 650,
          background: washBg,
          color: toneColor,
          border: `1px solid ${ink(0.12)}`,
          fontVariantNumeric: "tabular-nums",
        }}
      >
        <span
          aria-hidden="true"
          style={{
            width: 6,
            height: 6,
            borderRadius: "50%",
            background: toneColor,
          }}
        />
        <span>{label}</span>
      </span>
    );
  }

  const containerStyle: CSSProperties = {
    display: "flex",
    flexDirection: "column",
    gap: 8,
    padding: "12px 14px",
    borderRadius: 2,
    border: `1px solid ${HAIRLINE}`,
    background: washBg,
  };

  return (
    <div style={containerStyle}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <span
            aria-hidden="true"
            style={{
              width: 8,
              height: 8,
              borderRadius: "50%",
              background: toneColor,
            }}
          />
          <span style={{ ...CAPS, color: PENCIL }}>Address check</span>
        </div>
        <span
          style={{
            fontSize: 11,
            fontFamily: MONO,
            fontWeight: 700,
            padding: "2px 6px",
            borderRadius: 2,
            background: toneColor,
            color: "#ffffff",
          }}
        >
          {label.toUpperCase()}
        </span>
      </div>

      <div style={{ fontSize: 12, fontFamily: MONO, color: INK, wordBreak: "break-all" }}>
        <strong>Target Route:</strong> {deliverability.email}
      </div>

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(min(130px, 100%), 1fr))",
          gap: 6,
          fontSize: 11.5,
          color: GRAPHITE,
          borderTop: `1px solid ${ink(0.08)}`,
          paddingTop: 8,
        }}
      >
        <div>
          Email domain: <strong style={{ color: INK }}>{deliverability.mxDomain || "unknown"}</strong>
        </div>
        <div>
          Mailbox lookup: <strong style={{ color: INK }}>not run</strong>
        </div>
        <div>
          Sending clearance: <strong style={{ color: INK }}>not granted</strong>
        </div>
      </div>
    </div>
  );
}
