"use client";

import { useState, type CSSProperties } from "react";

import { CUT, GRAPHITE, INK, OK, PENCIL, PENCIL_WASH, ink } from "@/lib/tokens";

import { CAPS, HAIRLINE, MONO } from "../ui";

export interface SystemOneDecision {
  seam: string;
  target: string;
  latency_ms: number;
  verdict: string;
  confidence: number;
  cost_eur?: number;
}

export interface SystemOneBadgeProps {
  decision?: SystemOneDecision;
  compact?: boolean;
  showControls?: boolean;
  threshold?: number;
  onThresholdChange?: (val: number) => void;
}

const DEFAULT_DECISION: SystemOneDecision = {
  seam: "qualify.fast_screen",
  target: "nordlysenergy.se",
  latency_ms: 82,
  verdict: "operating_company",
  confidence: 0.94,
  cost_eur: 0.000006,
};

export function SystemOneBadge({
  decision = DEFAULT_DECISION,
  compact = false,
  showControls = false,
  threshold: controlledThreshold,
  onThresholdChange,
}: SystemOneBadgeProps) {
  const [internalThreshold, setInternalThreshold] = useState<number>(0.75);
  const threshold = controlledThreshold !== undefined ? controlledThreshold : internalThreshold;

  const meetsThreshold = decision.confidence >= threshold;
  const toneColor = meetsThreshold ? OK : CUT;
  const washBg = meetsThreshold ? PENCIL_WASH : ink(0.03);

  if (compact) {
    return (
      <span
        role="status"
        title={`Jev System One: ${decision.seam} on ${decision.target} — ${decision.verdict} (${decision.latency_ms.toFixed(0)}ms, conf: ${decision.confidence.toFixed(2)})`}
        style={{
          display: "inline-flex",
          alignItems: "center",
          gap: 6,
          padding: "2px 8px",
          borderRadius: 2,
          fontSize: 11,
          fontFamily: MONO,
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
            width: 5,
            height: 5,
            borderRadius: "50%",
            background: toneColor,
          }}
        />
        <span>⚡ {decision.latency_ms.toFixed(0)}ms</span>
        <span style={{ color: GRAPHITE }}>•</span>
        <span>{(decision.confidence * 100).toFixed(0)}% conf</span>
      </span>
    );
  }

  const containerStyle: CSSProperties = {
    display: "flex",
    flexDirection: "column",
    gap: 8,
    padding: "10px 14px",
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
              width: 7,
              height: 7,
              borderRadius: "50%",
              background: toneColor,
            }}
          />
          <span style={{ ...CAPS, color: PENCIL }}>Jev System One • Sub-100ms Inference</span>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <span
            style={{
              fontSize: 10.5,
              fontFamily: MONO,
              fontWeight: 700,
              padding: "2px 6px",
              borderRadius: 2,
              background: meetsThreshold ? OK : CUT,
              color: "#ffffff",
              textTransform: "uppercase",
            }}
          >
            {decision.verdict}
          </span>
          <span
            style={{
              fontSize: 12,
              fontFamily: MONO,
              color: INK,
              fontWeight: 600,
              fontVariantNumeric: "tabular-nums",
            }}
          >
            {decision.latency_ms.toFixed(0)}ms
          </span>
        </div>
      </div>

      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", fontSize: 11, color: GRAPHITE }}>
        <span>Seam: <strong style={{ color: INK, fontFamily: MONO }}>{decision.seam}</strong></span>
        <span>Target: <strong style={{ color: INK }}>{decision.target}</strong></span>
        <span>Confidence: <strong style={{ color: toneColor, fontFamily: MONO }}>{(decision.confidence * 100).toFixed(1)}%</strong></span>
      </div>

      {showControls && (
        <div
          style={{
            marginTop: 4,
            paddingTop: 8,
            borderTop: `1px dashed ${ink(0.12)}`,
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 12,
          }}
        >
          <label
            htmlFor="system-one-slider"
            style={{
              fontSize: 11,
              color: GRAPHITE,
              fontFamily: MONO,
              display: "flex",
              alignItems: "center",
              gap: 6,
            }}
          >
            <span>Confidence Gate:</span>
            <strong style={{ color: INK }}>{(threshold * 100).toFixed(0)}%</strong>
          </label>
          <input
            id="system-one-slider"
            type="range"
            min="0.65"
            max="0.85"
            step="0.01"
            value={threshold}
            onChange={(e) => {
              const val = parseFloat(e.target.value);
              setInternalThreshold(val);
              onThresholdChange?.(val);
            }}
            style={{ flex: 1, maxWidth: 160, cursor: "pointer" }}
          />
          <span style={{ fontSize: 10, fontFamily: MONO, color: meetsThreshold ? OK : CUT }}>
            {meetsThreshold ? "PASSING" : "FILTERED"}
          </span>
        </div>
      )}
    </div>
  );
}
