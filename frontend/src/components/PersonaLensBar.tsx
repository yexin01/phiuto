"use client";

import { useState, useRef, type KeyboardEvent } from "react";
import { PERSONA_LENSES, type PersonaId, type PersonaLens } from "@/lib/personas";
import { DEEP_SEAGLASS, SEAGLASS, PALE_MINT, ink, bg } from "@/lib/tokens";

export interface PersonaLensBarProps {
  onPersonaChange?: (persona: PersonaLens) => void;
  className?: string;
}

export function PersonaLensBar({ onPersonaChange, className = "" }: PersonaLensBarProps) {
  const [selectedId, setSelectedId] = useState<PersonaId>("sales_cro");
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);

  const activePersona = PERSONA_LENSES.find((p) => p.id === selectedId) ?? PERSONA_LENSES[0];

  const handleSelect = (persona: PersonaLens) => {
    setSelectedId(persona.id);
    onPersonaChange?.(persona);
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLButtonElement>, index: number) => {
    let nextIndex = index;
    if (e.key === "ArrowRight") {
      nextIndex = (index + 1) % PERSONA_LENSES.length;
    } else if (e.key === "ArrowLeft") {
      nextIndex = (index - 1 + PERSONA_LENSES.length) % PERSONA_LENSES.length;
    } else if (e.key === "Home") {
      nextIndex = 0;
    } else if (e.key === "End") {
      nextIndex = PERSONA_LENSES.length - 1;
    } else {
      return;
    }

    e.preventDefault();
    const targetPersona = PERSONA_LENSES[nextIndex];
    if (targetPersona) {
      handleSelect(targetPersona);
      tabRefs.current[nextIndex]?.focus();
    }
  };

  return (
    <div
      className={className}
      style={{
        display: "grid",
        gap: "var(--space-3)",
        padding: "var(--space-4)",
        background: "rgba(251, 251, 249, 0.8)",
        backdropFilter: "blur(16px)",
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
          Consensus Lens · View Impact by Buying Committee
        </span>
        <span
          style={{
            fontFamily: "var(--font-mono)",
            fontSize: "11px",
            color: "var(--color-graphite)",
          }}
        >
          {activePersona.department}
        </span>
      </div>

      {/* Roving Tablist */}
      <div
        role="tablist"
        aria-label="Target persona perspective"
        style={{
          display: "flex",
          flexWrap: "wrap",
          gap: "6px",
          borderBottom: `1px solid ${ink(0.08)}`,
          paddingBottom: "var(--space-3)",
        }}
      >
        {PERSONA_LENSES.map((persona, idx) => {
          const isSelected = persona.id === selectedId;
          return (
            <button
              key={persona.id}
              ref={(el) => {
                tabRefs.current[idx] = el;
              }}
              role="tab"
              aria-selected={isSelected}
              tabIndex={isSelected ? 0 : -1}
              onClick={() => handleSelect(persona)}
              onKeyDown={(e) => handleKeyDown(e, idx)}
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "8px",
                padding: "6px 14px",
                fontFamily: "var(--font-sans)",
                fontSize: "13px",
                fontWeight: isSelected ? 600 : 500,
                borderRadius: "var(--radius-sm)",
                border: `1px solid ${isSelected ? DEEP_SEAGLASS : ink(0.14)}`,
                background: isSelected ? DEEP_SEAGLASS : "transparent",
                color: isSelected ? bg(1) : "var(--color-text)",
                cursor: "pointer",
                transition: "all 0.15s ease",
              }}
            >
              <span>{persona.roleTitle}</span>
              {isSelected && (
                <span
                  style={{
                    fontSize: "11px",
                    fontFamily: "var(--font-mono)",
                    padding: "1px 6px",
                    borderRadius: "4px",
                    background: "rgba(255, 255, 255, 0.2)",
                    color: "#ffffff",
                  }}
                >
                  {persona.strategicMetric}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {/* Active Persona Impact Callout */}
      <div
        role="tabpanel"
        style={{
          display: "grid",
          gap: "var(--space-2)",
          paddingTop: "var(--space-1)",
        }}
      >
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "baseline", justifyContent: "space-between", gap: "var(--space-2)" }}>
          <h4
            style={{
              fontFamily: "var(--font-serif)",
              fontSize: "19px",
              fontWeight: 500,
              color: DEEP_SEAGLASS,
              margin: 0,
            }}
          >
            “{activePersona.headlineClaim}”
          </h4>
          <span
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: "4px",
              fontFamily: "var(--font-mono)",
              fontSize: "11px",
              color: SEAGLASS,
              background: "rgba(58, 136, 120, 0.08)",
              padding: "2px 8px",
              borderRadius: "4px",
              border: `1px solid ${PALE_MINT}`,
            }}
          >
            <span>✓</span> {activePersona.proofBadgeText}
          </span>
        </div>

        <p
          style={{
            fontFamily: "var(--font-sans)",
            fontSize: "13.5px",
            lineHeight: 1.5,
            color: "var(--color-ink-2)",
            margin: 0,
            maxWidth: "75ch",
          }}
        >
          {activePersona.corePainSolved}
        </p>

        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: "8px",
            fontSize: "12px",
            fontFamily: "var(--font-mono)",
            color: "var(--color-graphite)",
            paddingTop: "4px",
          }}
        >
          <span>Target Example: <strong style={{ color: "var(--color-text)" }}>{activePersona.highlightedTarget}</strong></span>
          <span>·</span>
          <span>{activePersona.sampleCitation}</span>
        </div>
      </div>
    </div>
  );
}
