"use client";

import { useState } from "react";
import type { Lead } from "../types";
import type { TargetPersonaRole } from "./workflowTypes";
import { PERSONA_DEFINITIONS, generatePersonaOpener } from "./personaOpeners";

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
    <div className="op-panel">
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
        <div>
          <h4 className="op-panel-title">Opening message by role</h4>
          <p className="op-panel-note">Pick the role you are writing to. The message uses this company&apos;s reason to call. Add your own line before you use it. Nothing is sent from here.</p>
        </div>

        <button type="button" onClick={handleCopy} className="btn btn-outline op-tool">
          {copied ? "Copied" : "Copy the message"}
        </button>
      </div>

      {/* Persona selector */}
      <div className="op-pick" role="group" aria-label="The role you are writing to">
        {PERSONA_DEFINITIONS.map((p) => (
          <button
            key={p.id}
            type="button"
            className="chip"
            aria-pressed={activePersona === p.id}
            onClick={() => setActivePersona(p.id)}
            style={{ height: "auto", padding: "6px 12px", textAlign: "left", maxWidth: "100%" }}
          >
            {p.label}
          </button>
        ))}
      </div>

      {/* Generated email preview */}
      <div className="op-letter">
        <div style={{ paddingBottom: 8, marginBottom: 10, borderBottom: "1px solid var(--color-hairline)", color: "var(--color-graphite)" }}>
          <strong style={{ color: "var(--color-text)" }}>Subject:</strong> {opener.emailSubject}
        </div>
        <pre style={{ margin: 0, whiteSpace: "pre-wrap", wordBreak: "break-word", fontFamily: "inherit" }}>{opener.openerBody}</pre>
      </div>
    </div>
  );
}
