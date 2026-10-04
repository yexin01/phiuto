"use client";

import { useState, useEffect, useRef, type KeyboardEvent } from "react";
import { TELEMETRY_STAGES } from "@/lib/telemetryData";
import { DEEP_SEAGLASS, SEAGLASS, PALE_MINT, AQUA_GREEN, ink, bg } from "@/lib/tokens";

export interface VerificationTraceScrubberProps {
  className?: string;
  autoPlayIntervalMs?: number;
}

export function VerificationTraceScrubber({
  className = "",
  autoPlayIntervalMs = 4500,
}: VerificationTraceScrubberProps) {
  const [activeStep, setActiveStep] = useState<number>(1);
  const [isPaused, setIsPaused] = useState<boolean>(false);
  const stepButtonRefs = useRef<(HTMLButtonElement | null)[]>([]);

  const activeStage = TELEMETRY_STAGES.find((s) => s.step === activeStep) ?? TELEMETRY_STAGES[0];

  useEffect(() => {
    // If reduced motion is requested or user explicitly clicked, do not auto-advance
    if (isPaused || window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      return;
    }

    const timer = setInterval(() => {
      setActiveStep((prev) => (prev % TELEMETRY_STAGES.length) + 1);
    }, autoPlayIntervalMs);

    return () => clearInterval(timer);
  }, [isPaused, autoPlayIntervalMs]);

  const handleSelectStep = (step: number) => {
    setActiveStep(step);
    setIsPaused(true); // User interaction pauses autoplay
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLButtonElement>, index: number) => {
    let nextIndex = index;
    if (e.key === "ArrowRight") {
      nextIndex = (index + 1) % TELEMETRY_STAGES.length;
    } else if (e.key === "ArrowLeft") {
      nextIndex = (index - 1 + TELEMETRY_STAGES.length) % TELEMETRY_STAGES.length;
    } else {
      return;
    }

    e.preventDefault();
    const nextStep = TELEMETRY_STAGES[nextIndex]?.step ?? 1;
    handleSelectStep(nextStep);
    stepButtonRefs.current[nextIndex]?.focus();
  };

  return (
    <div
      className={className}
      style={{
        display: "grid",
        gap: "var(--space-3)",
        padding: "var(--space-4)",
        background: "rgba(251, 251, 249, 0.9)",
        backdropFilter: "blur(20px)",
        borderRadius: "var(--radius-sm)",
        border: `1px solid ${ink(0.12)}`,
        margin: "var(--space-4) 0",
      }}
    >
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: "var(--space-2)" }}>
        <span
          style={{
            fontFamily: "var(--font-mono)",
            fontSize: "var(--text-note)",
            textTransform: "uppercase",
            letterSpacing: "0.06em",
            color: DEEP_SEAGLASS,
            fontWeight: 600,
          }}
        >
          Autonomous Verification Pipeline · Live Telemetry Scrubber
        </span>
        <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
          <span
            style={{
              display: "inline-block",
              width: "7px",
              height: "7px",
              borderRadius: "50%",
              background: isPaused ? "var(--color-graphite)" : AQUA_GREEN,
              boxShadow: isPaused ? "none" : `0 0 8px ${AQUA_GREEN}`,
            }}
          />
          <span
            style={{
              fontFamily: "var(--font-mono)",
              fontSize: "11px",
              color: "var(--color-graphite)",
            }}
          >
            {isPaused ? "Manual Inspection" : "Live Simulation Active"}
          </span>
        </div>
      </div>

      {/* Horizontal Stage Stepper */}
      <div
        role="tablist"
        aria-label="Verification pipeline stages"
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(min(180px, 100%), 1fr))",
          gap: "8px",
        }}
      >
        {TELEMETRY_STAGES.map((stage, idx) => {
          const isActive = stage.step === activeStep;
          const isCompleted = stage.step < activeStep;

          return (
            <button
              key={stage.id}
              ref={(el) => {
                stepButtonRefs.current[idx] = el;
              }}
              role="tab"
              aria-selected={isActive}
              tabIndex={isActive ? 0 : -1}
              onClick={() => handleSelectStep(stage.step)}
              onKeyDown={(e) => handleKeyDown(e, idx)}
              style={{
                display: "grid",
                textAlign: "left",
                padding: "8px 12px",
                borderRadius: "var(--radius-sm)",
                border: `1px solid ${isActive ? DEEP_SEAGLASS : isCompleted ? PALE_MINT : ink(0.12)}`,
                background: isActive ? DEEP_SEAGLASS : isCompleted ? "rgba(160, 216, 204, 0.12)" : "transparent",
                color: isActive ? bg(1) : "var(--color-text)",
                cursor: "pointer",
                transition: "all 0.15s ease",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                <span style={{ fontFamily: "var(--font-mono)", fontSize: "11px", opacity: isActive ? 0.9 : 0.7 }}>
                  Stage {stage.step} of 4
                </span>
                {isCompleted && <span style={{ color: SEAGLASS, fontSize: "11px" }}>✓</span>}
              </div>
              <strong style={{ fontSize: "13px", marginTop: "2px" }}>{stage.label.split(". ")[1]}</strong>
              <span
                style={{
                  fontSize: "11px",
                  fontFamily: "var(--font-mono)",
                  opacity: isActive ? 0.8 : 0.6,
                  marginTop: "2px",
                }}
              >
                {stage.sublabel}
              </span>
            </button>
          );
        })}
      </div>

      {/* Inspectable Telemetry Drawer */}
      <div
        role="tabpanel"
        style={{
          display: "grid",
          gap: "var(--space-2)",
          padding: "var(--space-3)",
          background: "#102420",
          borderRadius: "var(--radius-sm)",
          color: "#d8f0ec",
          fontFamily: "var(--font-mono)",
          fontSize: "12px",
          overflowX: "auto",
        }}
      >
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: "8px", borderBottom: "1px solid rgba(216, 240, 236, 0.15)", paddingBottom: "8px" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
            <span
              style={{
                background: AQUA_GREEN,
                color: "#102420",
                padding: "1px 6px",
                borderRadius: "3px",
                fontWeight: 600,
                fontSize: "11px",
              }}
            >
              HTTP {activeStage.simulatedPayload.status} OK
            </span>
            <span style={{ color: "#a0d8cc" }}>{activeStage.simulatedPayload.protocol}</span>
          </div>
          <span style={{ color: "rgba(216, 240, 236, 0.6)", fontSize: "11px" }}>
            Endpoint: <span style={{ color: "#ffffff" }}>{activeStage.simulatedPayload.endpoint}</span>
          </span>
        </div>

        {/* Verification SHA256 Fingerprint */}
        <div style={{ display: "flex", alignItems: "baseline", gap: "8px", fontSize: "11px", color: "rgba(216, 240, 236, 0.7)" }}>
          <span style={{ color: AQUA_GREEN }}>FINGERPRINT:</span>
          <span style={{ wordBreak: "break-all" }}>{activeStage.simulatedPayload.verificationHash}</span>
        </div>

        {/* Extracted Verified Facts */}
        <div style={{ display: "grid", gap: "4px", paddingTop: "4px" }}>
          <span style={{ color: PALE_MINT, fontSize: "11px", textTransform: "uppercase", letterSpacing: "0.05em" }}>
            Verified Provenance Claims:
          </span>
          {activeStage.simulatedPayload.extractedFacts.map((fact, fIdx) => (
            <div key={fIdx} style={{ display: "flex", alignItems: "baseline", gap: "6px" }}>
              <span style={{ color: AQUA_GREEN }}>✓</span>
              <span style={{ color: "#ffffff" }}>{fact}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
