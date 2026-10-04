"use client";

import type { CSSProperties } from "react";

import { GRAPHITE, INK, OK, PENCIL, PENCIL_WASH, ink } from "@/lib/tokens";

import type { CompositeIntent } from "../gtmIntelligence";
import { CAPS, HAIRLINE, MONO } from "../ui";

export interface CompositeIntentBadgeProps {
  intent: CompositeIntent;
  compact?: boolean;
}

export function CompositeIntentBadge({ intent, compact = false }: CompositeIntentBadgeProps) {
  const isPrime = intent.tier === "Prime In-Market";
  const isElevated = intent.tier === "Elevated Intent";

  const toneColor = isPrime ? OK : isElevated ? INK : PENCIL;
  const washBg = isPrime ? PENCIL_WASH : isElevated ? ink(0.04) : ink(0.02);

  if (compact) {
    return (
      <span
        role="status"
        title={`Composite Intent: ${intent.score}/100 (${intent.tier}) • ${intent.activeSignalsCount} active signals • ${intent.primaryTrigger}`}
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
        <span>{intent.score}</span>
        <span style={{ fontSize: 10, color: GRAPHITE, textTransform: "uppercase", letterSpacing: 0.3 }}>
          {intent.tier === "Prime In-Market" ? "Prime" : intent.tier === "Elevated Intent" ? "Elevated" : "Passive"}
        </span>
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
          <span style={{ ...CAPS, color: PENCIL }}>Multi-Signal Intent Engine</span>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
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
            {intent.tier.toUpperCase()}
          </span>
          <span
            style={{
              fontSize: 14,
              fontFamily: MONO,
              fontWeight: 700,
              color: INK,
            }}
          >
            {intent.score}/100
          </span>
        </div>
      </div>

      <div style={{ fontSize: 12.5, color: INK, lineHeight: 1.45 }}>
        <strong>Primary Trigger:</strong> {intent.primaryTrigger}
      </div>

      <div style={{ fontSize: 12, color: GRAPHITE, lineHeight: 1.4 }}>
        {intent.correlationRationale}
      </div>

      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          fontSize: 11.5,
          color: GRAPHITE,
          borderTop: `1px solid ${ink(0.08)}`,
          paddingTop: 6,
          fontFamily: MONO,
        }}
      >
        <span>
          Active Signals: <strong style={{ color: INK }}>{intent.activeSignalsCount}</strong>
        </span>
        <span>
          Confidence Retention: <strong style={{ color: INK }}>{Math.round(intent.confidenceRetention * 100)}%</strong>
        </span>
      </div>
    </div>
  );
}
