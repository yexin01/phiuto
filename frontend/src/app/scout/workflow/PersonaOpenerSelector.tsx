"use client";

import { useState } from "react";
import type { Lead } from "../types";
import type { TargetPersonaRole } from "./workflowTypes";
import { PERSONA_DEFINITIONS, generatePersonaOpener } from "./personaOpeners";
import { DEEP_SEAGLASS, ink } from "@/lib/tokens";

interface PersonaOpenerSelectorProps {
  lead: Lead;
}

export function PersonaOpenerSelector({ lead }: PersonaOpenerSelectorProps) {
  const [activePersona, setActivePersona] = useState<TargetPersonaRole>("sales_cro");
  const [copied, setCopied] = useState(false);

  const opener = generatePersonaOpener(lead, activePersona);

  const handleCopy = async () => {
    const fullText = `Subject: ${opener.emailSubject}\n\n${opener.openerBody}`;
    try {
      await navigator.clipboard.writeText(fullText);
      setCopied(true);
      setTimeout(() => setCopied(false), 2500);
    } catch {
      // restricted
    }
  };

  return (
    <div
      style={{
        marginTop: 16,
        padding: "16px",
        background: "rgba(255, 255, 255, 0.65)",
        borderRadius: "var(--radius-sm)",
        border: `1px solid ${ink(0.1)}`,
      }}
    >
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 12, marginBottom: 14 }}>
        <div>
          <span style={{ fontSize: 11, fontWeight: 700, textTransform: "uppercase", letterSpacing: "0.06em", color: DEEP_SEAGLASS }}>
            Multi-Persona Angle Matrix
          </span>
          <p style={{ margin: "2px 0 0", fontSize: 13, color: "var(--color-ink-2)" }}>
            Select a buying committee role to generate a grounded, proof-backed outbound hook.
          </p>
        </div>

        <button
          type="button"
          onClick={handleCopy}
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 6,
            padding: "5px 12px",
            fontSize: 12,
            fontWeight: 600,
            borderRadius: 6,
            border: `1px solid ${DEEP_SEAGLASS}`,
            background: copied ? DEEP_SEAGLASS : "transparent",
            color: copied ? "#ffffff" : DEEP_SEAGLASS,
            cursor: "pointer",
            transition: "all 0.15s ease",
          }}
        >
          <span>{copied ? "✓ Copied to Clipboard!" : "Copy Full Opener"}</span>
        </button>
      </div>

      {/* Persona Selector Tabs */}
      <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginBottom: 16 }}>
        {PERSONA_DEFINITIONS.map((p) => {
          const isSelected = activePersona === p.id;
          return (
            <button
              key={p.id}
              type="button"
              onClick={() => setActivePersona(p.id)}
              style={{
                display: "inline-flex",
                flexDirection: "column",
                alignItems: "flex-start",
                padding: "6px 12px",
                borderRadius: 6,
                border: `1px solid ${isSelected ? DEEP_SEAGLASS : ink(0.12)}`,
                background: isSelected ? "rgba(26, 80, 72, 0.08)" : "transparent",
                cursor: "pointer",
                textAlign: "left",
                transition: "all 0.15s ease",
              }}
            >
              <span style={{ fontSize: 12, fontWeight: isSelected ? 700 : 500, color: isSelected ? DEEP_SEAGLASS : "var(--color-text)" }}>
                {p.label}
              </span>
              <span style={{ fontSize: 10.5, color: "var(--color-graphite)" }}>
                {p.department}
              </span>
            </button>
          );
        })}
      </div>

      {/* Generated Email Preview Box */}
      <div
        style={{
          background: "var(--color-bg)",
          borderRadius: 6,
          border: `1px solid ${ink(0.1)}`,
          padding: 14,
          fontFamily: "var(--font-mono)",
          fontSize: 12.5,
          lineHeight: 1.6,
          color: "var(--color-text)",
        }}
      >
        <div style={{ paddingBottom: 8, marginBottom: 10, borderBottom: `1px solid ${ink(0.08)}`, color: "var(--color-graphite)" }}>
          <strong style={{ color: DEEP_SEAGLASS }}>Subject:</strong> {opener.emailSubject}
        </div>
        <pre
          style={{
            margin: 0,
            whiteSpace: "pre-wrap",
            wordBreak: "break-word",
            fontFamily: "inherit",
          }}
        >
          {opener.openerBody}
        </pre>
      </div>
    </div>
  );
}
