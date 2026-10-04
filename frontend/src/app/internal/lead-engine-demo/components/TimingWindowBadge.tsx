"use client";

import type { CSSProperties } from "react";

import { CUT, GRAPHITE, INK, OK, PENCIL, PENCIL_WASH, ink } from "@/lib/tokens";

import type { TimingWindow } from "../data";
import { CAPS, HAIRLINE } from "../ui";

export interface TimingWindowBadgeProps {
  timing: TimingWindow;
  compact?: boolean;
}

export function TimingWindowBadge({ timing, compact = false }: TimingWindowBadgeProps) {
  const isFresh = timing.decayStatus === "fresh";
  const isActive = timing.decayStatus === "active";
  const toneColor = isFresh ? OK : isActive ? PENCIL : CUT;
  const washBg = isFresh ? PENCIL_WASH : isActive ? ink(0.04) : ink(0.06);

  if (compact) {
    return (
      <span
        role="status"
        title={`${timing.triggerMilestone} (Detected ${timing.detectedAt})`}
        style={{
          display: "inline-flex",
          alignItems: "center",
          gap: 5,
          padding: "2px 7px",
          borderRadius: 2,
          fontSize: 11.5,
          fontFamily: "var(--font-sans)",
          fontWeight: 600,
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
        {timing.daysRemaining}d window
      </span>
    );
  }

  const containerStyle: CSSProperties = {
    display: "flex",
    flexDirection: "column",
    gap: 6,
    padding: "10px 14px",
    borderRadius: 2,
    background: washBg,
    border: `1px solid ${HAIRLINE}`,
    fontFamily: "var(--font-sans)",
  };

  return (
    <div role="status" style={containerStyle}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 7 }}>
          <span
            aria-hidden="true"
            style={{
              width: 8,
              height: 8,
              borderRadius: "50%",
              background: toneColor,
              boxShadow: isFresh ? `0 0 0 2px ${ink(0.1)}` : undefined,
            }}
          />
          <span style={{ ...CAPS, fontSize: 11, color: INK, textTransform: "uppercase", letterSpacing: "0.06em" }}>
            Signal Timing Clock · {timing.decayStatus}
          </span>
        </div>
        <span
          style={{
            fontSize: 12,
            fontFamily: "var(--font-mono)",
            fontWeight: 650,
            color: toneColor,
            fontVariantNumeric: "tabular-nums",
          }}
        >
          {timing.daysRemaining} days remaining in window ({Math.round(timing.confidenceRetention * 100)}% retention)
        </span>
      </div>
      <p style={{ margin: 0, fontSize: 12.5, lineHeight: 1.45, color: GRAPHITE }}>
        <strong style={{ color: INK, fontWeight: 600 }}>Urgency milestone:</strong> {timing.triggerMilestone}
      </p>
    </div>
  );
}
