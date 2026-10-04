"use client";

import { useEffect, useId, useState } from "react";

import { BG, GRAPHITE, INK, OK, PENCIL, PENCIL_WASH, ink } from "@/lib/tokens";

import type { AccountSwarm, SwarmStep } from "../gtmIntelligence";
import { CAPS, CARD, HAIRLINE, MONO } from "../ui";

export interface SwarmCadenceModalProps {
  swarm: AccountSwarm;
  isOpen: boolean;
  onClose: () => void;
}

export function SwarmCadenceModal({ swarm, isOpen, onClose }: SwarmCadenceModalProps) {
  const modalTitleId = useId();
  const [copiedStepIndex, setCopiedStepIndex] = useState<number | null>(null);
  const [copiedAll, setCopiedAll] = useState(false);
  const [expandedIndex, setExpandedIndex] = useState<number>(0);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    if (isOpen) {
      window.addEventListener("keydown", handleKeyDown);
    }
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const handleCopyStep = async (step: SwarmStep, idx: number) => {
    const text = `Subject: ${step.subjectOrHeadline}\n\n${step.narrativeBody}\n\nCTA: ${step.callToAction}`;
    try {
      await navigator.clipboard.writeText(text);
      setCopiedStepIndex(idx);
      setTimeout(() => setCopiedStepIndex(null), 2000);
    } catch {
      // restricted
    }
  };

  const handleCopyFullCadence = async () => {
    let output = `# 7-DAY MULTI-THREADED SWARM CADENCE: ${swarm.companyName}\n\n`;
    output += `${swarm.orchestrationSummary}\n\n`;
    for (const step of swarm.steps) {
      output += `## Day ${step.dayOffset}: ${step.targetName} (${step.targetTitle} • ${step.targetRoleId.toUpperCase()})\n`;
      output += `Channel: ${step.channel} | Touch #${step.stepNumber}\n`;
      output += `Subject: ${step.subjectOrHeadline}\n\n`;
      output += `${step.narrativeBody}\n\nCTA: ${step.callToAction}\n\n---\n\n`;
    }
    try {
      await navigator.clipboard.writeText(output);
      setCopiedAll(true);
      setTimeout(() => setCopiedAll(false), 2500);
    } catch {
      // restricted
    }
  };

  const personaColor = (role: SwarmStep["targetRoleId"]): string => {
    switch (role) {
      case "economic_buyer":
        return "#1D6F42";
      case "champion":
        return "#2B5278";
      case "evaluator":
        return "#A15C03";
      case "governance_gate":
        return "#683B8C";
      default:
        return PENCIL;
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby={modalTitleId}
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 9999,
        background: "rgba(0, 0, 0, 0.45)",
        backdropFilter: "blur(2px)",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: 20,
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        style={{
          ...CARD,
          width: "100%",
          maxWidth: 820,
          maxHeight: "92vh",
          overflowY: "auto",
          background: BG,
          display: "flex",
          flexDirection: "column",
          gap: 16,
          boxShadow: "0 20px 45px rgba(0,0,0,0.2)",
        }}
      >
        {/* Header */}
        <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", borderBottom: `1px solid ${HAIRLINE}`, paddingBottom: 14 }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
              <span style={{ fontSize: 11, fontFamily: MONO, color: PENCIL, background: PENCIL_WASH, padding: "2px 6px", borderRadius: 2 }}>
                CHOREOGRAPHED SWARM
              </span>
              <span style={{ fontSize: 12, fontFamily: MONO, color: GRAPHITE }}>
                {swarm.totalTouches} Touches • {swarm.durationDays} Days Duration
              </span>
            </div>
            <h2 id={modalTitleId} style={{ margin: 0, fontSize: 18, fontFamily: "var(--font-sans)", fontWeight: 700, color: INK }}>
              Multi-Threaded Swarm Cadence • {swarm.companyName}
            </h2>
            <p style={{ margin: "4px 0 0", fontSize: 13, color: GRAPHITE }}>
              {swarm.orchestrationSummary}
            </p>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <button
              type="button"
              onClick={handleCopyFullCadence}
              style={{
                appearance: "none",
                border: `1px solid ${copiedAll ? OK : ink(0.18)}`,
                background: copiedAll ? PENCIL_WASH : INK,
                color: copiedAll ? OK : "#ffffff",
                borderRadius: 2,
                padding: "6px 12px",
                fontSize: 12.5,
                fontWeight: 650,
                cursor: "pointer",
              }}
            >
              {copiedAll ? "✓ Full Cadence Copied" : "Copy Full Swarm (Markdown)"}
            </button>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close dialog"
              style={{
                appearance: "none",
                border: "none",
                background: PENCIL_WASH,
                borderRadius: 2,
                padding: "6px 12px",
                fontSize: 13,
                fontWeight: 600,
                color: INK,
                cursor: "pointer",
              }}
            >
              ✕
            </button>
          </div>
        </div>

        {/* Swarm Sequence Steps */}
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          {swarm.steps.map((step, idx) => {
            const isExpanded = expandedIndex === idx;
            const isCopied = copiedStepIndex === idx;
            const roleColor = personaColor(step.targetRoleId);

            return (
              <div
                key={idx}
                style={{
                  border: `1px solid ${isExpanded ? INK : HAIRLINE}`,
                  borderRadius: 2,
                  background: isExpanded ? ink(0.015) : "#ffffff",
                  overflow: "hidden",
                }}
              >
                {/* Step Row Header */}
                <div
                  onClick={() => setExpandedIndex(isExpanded ? -1 : idx)}
                  style={{
                    padding: "10px 14px",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    cursor: "pointer",
                    userSelect: "none",
                    borderBottom: isExpanded ? `1px solid ${HAIRLINE}` : "none",
                  }}
                >
                  <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                    <span
                      style={{
                        fontSize: 11,
                        fontFamily: MONO,
                        fontWeight: 700,
                        padding: "2px 6px",
                        borderRadius: 2,
                        background: INK,
                        color: "#ffffff",
                      }}
                    >
                      Day {step.dayOffset}
                    </span>
                    <span
                      style={{
                        fontSize: 10.5,
                        fontFamily: MONO,
                        fontWeight: 700,
                        padding: "2px 6px",
                        borderRadius: 2,
                        background: roleColor,
                        color: "#ffffff",
                        textTransform: "uppercase",
                      }}
                    >
                      {step.targetRoleId.replace("_", " ")}
                    </span>
                    <strong style={{ fontSize: 13, color: INK }}>{step.targetName}</strong>
                    <span style={{ fontSize: 12, color: GRAPHITE }}>({step.targetTitle})</span>
                  </div>
                  <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <span style={{ fontSize: 11.5, color: GRAPHITE, fontFamily: MONO }}>
                      {step.channel} • Touch #{step.stepNumber}
                    </span>
                    <span style={{ fontSize: 11, color: PENCIL }}>{isExpanded ? "▲" : "▼"}</span>
                  </div>
                </div>

                {/* Expanded Content */}
                {isExpanded && (
                  <div style={{ padding: "14px 16px", display: "flex", flexDirection: "column", gap: 10 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <div style={{ fontSize: 12, fontFamily: MONO, color: GRAPHITE }}>
                        Channel: <strong style={{ color: INK }}>{step.channel.toUpperCase()}</strong>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleCopyStep(step, idx)}
                        style={{
                          appearance: "none",
                          border: `1px solid ${isCopied ? OK : ink(0.18)}`,
                          background: isCopied ? PENCIL_WASH : "#ffffff",
                          borderRadius: 2,
                          padding: "4px 10px",
                          fontSize: 11.5,
                          fontWeight: 650,
                          color: isCopied ? OK : INK,
                          cursor: "pointer",
                        }}
                      >
                        {isCopied ? "✓ Touch Copied" : "Copy Touch Email"}
                      </button>
                    </div>

                    <div style={{ fontSize: 12.5, color: INK, borderBottom: `1px solid ${HAIRLINE}`, paddingBottom: 6 }}>
                      <span style={{ ...CAPS, color: PENCIL, marginRight: 6 }}>Headline / Subject:</span>
                      <strong>{step.subjectOrHeadline}</strong>
                    </div>

                    <pre
                      style={{
                        margin: 0,
                        padding: "10px 12px",
                        background: "#fcfcfc",
                        border: `1px solid ${HAIRLINE}`,
                        borderRadius: 2,
                        fontSize: 12,
                        fontFamily: "var(--font-sans)",
                        color: INK,
                        lineHeight: 1.55,
                        whiteSpace: "pre-wrap",
                      }}
                    >
                      {step.narrativeBody}
                    </pre>

                    <div style={{ fontSize: 12, color: GRAPHITE, fontFamily: MONO }}>
                      CTA: <strong style={{ color: INK }}>{step.callToAction}</strong>
                      {step.assetDelivered && (
                        <span style={{ marginLeft: 12, color: OK }}>
                          Attached: {step.assetDelivered}
                        </span>
                      )}
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
