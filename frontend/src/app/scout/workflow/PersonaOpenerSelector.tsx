"use client";

import { useState } from "react";
import type { GoalSpec, Lead } from "../types";
import { openerRoles, openingMessage } from "./personaOpeners";

interface PersonaOpenerSelectorProps {
  lead: Lead;
  goal: GoalSpec | null;
}

export function PersonaOpenerSelector({ lead, goal }: PersonaOpenerSelectorProps) {
  const roles = openerRoles(goal);
  const [picked, setPicked] = useState("");
  const [copied, setCopied] = useState(false);

  const active = roles.find((role) => role.id === picked) ?? roles[0];
  const opener = openingMessage(lead, active);

  const handleCopy = async () => {
    const fullText = `Subject: ${opener.subject}\n\n${opener.body}`;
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
          <p className="op-panel-note">Pick the role you are writing to. The message uses this company&apos;s confirmed reason to call, where there is one. Add your own line before you use it. Nothing is sent from here.</p>
        </div>

        <button type="button" onClick={handleCopy} className="btn btn-outline op-tool">
          {copied ? "Copied" : "Copy the message"}
        </button>
      </div>

      {/* Persona selector */}
      <div className="op-pick" role="group" aria-label="The role you are writing to">
        {roles.map((p) => (
          <button
            key={p.id}
            type="button"
            className="chip"
            aria-pressed={active.id === p.id}
            onClick={() => setPicked(p.id)}
            style={{ height: "auto", padding: "6px 12px", textAlign: "left", maxWidth: "100%" }}
          >
            {p.label}
          </button>
        ))}
      </div>

      {/* Generated email preview */}
      <div className="op-letter">
        <div style={{ paddingBottom: 8, marginBottom: 10, borderBottom: "1px solid var(--color-hairline)", color: "var(--color-graphite)" }}>
          <strong style={{ color: "var(--color-text)" }}>Subject:</strong> {opener.subject}
        </div>
        <pre style={{ margin: 0, whiteSpace: "pre-wrap", wordBreak: "break-word", fontFamily: "inherit" }}>{opener.body}</pre>
      </div>
    </div>
  );
}
