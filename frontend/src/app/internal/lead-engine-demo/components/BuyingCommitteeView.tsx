"use client";

import { useState } from "react";

import { BG, GRAPHITE, INK, INK_2, OK, PENCIL, PENCIL_WASH, PENCIL_WASH_STRONG, ink } from "@/lib/tokens";

import type { BuyingCommitteeMember } from "../data";
import { CAPS, CARD, HAIRLINE, MONO } from "../ui";

export interface BuyingCommitteeViewProps {
  members: readonly BuyingCommitteeMember[];
  onDraftOutreach?: ((member: BuyingCommitteeMember) => void) | undefined;
}

export function BuyingCommitteeView({ members, onDraftOutreach }: BuyingCommitteeViewProps) {
  const [selectedId, setSelectedId] = useState<string>(members[0]?.id ?? "");

  const active = members.find((m) => m.id === selectedId) ?? members[0];
  if (!active) return null;

  return (
    <div style={{ ...CARD, padding: "clamp(16px, 2.5vw, 24px)", display: "flex", flexDirection: "column", gap: 16 }}>
      {/* Header & Explanation */}
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "baseline", justifyContent: "space-between", gap: 8 }}>
        <div>
          <span style={{ ...CAPS, color: PENCIL, letterSpacing: "0.06em", display: "block" }}>
            Multi-Threaded Decision Unit ({members.length} Stakeholders)
          </span>
          <p style={{ margin: "4px 0 0", fontSize: 13, color: GRAPHITE, lineHeight: 1.4 }}>
            75% of B2B infrastructure evaluations involve 4+ stakeholders. Multi-thread across economic and technical buyers simultaneously.
          </p>
        </div>
      </div>

      {/* Role Switcher Tabs */}
      <div
        role="tablist"
        aria-label="Buying committee roles"
        style={{
          display: "flex",
          flexWrap: "wrap",
          gap: 6,
          borderBottom: `1px solid ${HAIRLINE}`,
          paddingBottom: 10,
        }}
      >
        {members.map((member) => {
          const isSelected = member.id === active.id;
          return (
            <button
              key={member.id}
              role="tab"
              type="button"
              aria-selected={isSelected}
              onClick={() => setSelectedId(member.id)}
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 6,
                padding: "6px 12px",
                borderRadius: 2,
                fontSize: 12.5,
                fontFamily: "var(--font-sans)",
                fontWeight: isSelected ? 650 : 500,
                color: isSelected ? INK : GRAPHITE,
                background: isSelected ? PENCIL_WASH : "transparent",
                border: `1px solid ${isSelected ? PENCIL : HAIRLINE}`,
                cursor: "pointer",
                transition: "all 150ms var(--ease-out)",
              }}
            >
              <span
                aria-hidden="true"
                style={{
                  width: 6,
                  height: 6,
                  borderRadius: "50%",
                  background: isSelected ? OK : ink(0.2),
                }}
              />
              <span>{member.categoryLabel}</span>
            </button>
          );
        })}
      </div>

      {/* Active Member Dossier Details */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(min(260px, 100%), 1fr))",
          gap: "16px 24px",
          background: ink(0.02),
          border: `1px solid ${HAIRLINE}`,
          borderRadius: 2,
          padding: "16px 20px",
        }}
      >
        {/* Left Column: Persona Details & Contact Rails */}
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <div>
            <span style={{ ...CAPS, fontSize: 11, color: GRAPHITE }}>Assigned Persona</span>
            <div style={{ display: "flex", alignItems: "baseline", gap: 8, marginTop: 2 }}>
              <h4 style={{ margin: 0, fontSize: 16, fontWeight: 650, color: INK }}>{active.name}</h4>
              <span style={{ fontSize: 13, color: INK_2 }}>({active.title})</span>
            </div>
          </div>

          <div>
            <span style={{ ...CAPS, fontSize: 11, color: GRAPHITE }}>Core Evaluator KPI</span>
            <p style={{ margin: "2px 0 0", fontSize: 13, fontWeight: 550, color: INK, lineHeight: 1.4 }}>
              {active.coreKpi}
            </p>
          </div>

          {/* Direct channels */}
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginTop: 4 }}>
            {active.directEmail && (
              <a
                href={`mailto:${active.directEmail}`}
                className="chip row-hover"
                style={{ fontSize: 11.5, fontFamily: MONO, textDecoration: "none", color: INK }}
              >
                ✉️ {active.directEmail}
              </a>
            )}
            {active.linkedinUrl && (
              <a
                href={active.linkedinUrl}
                target="_blank"
                rel="noreferrer noopener"
                className="chip row-hover"
                style={{ fontSize: 11.5, textDecoration: "none", color: INK }}
              >
                LinkedIn
              </a>
            )}
            {active.githubUrl && (
              <a
                href={active.githubUrl}
                target="_blank"
                rel="noreferrer noopener"
                className="chip row-hover"
                style={{ fontSize: 11.5, textDecoration: "none", color: INK }}
              >
                GitHub
              </a>
            )}
          </div>
        </div>

        {/* Right Column: Tailored Pitch Angle & Objection Handling */}
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <div
            style={{
              padding: "10px 14px",
              background: PENCIL_WASH,
              borderRadius: 2,
              borderLeft: `3px solid ${OK}`,
            }}
          >
            <span style={{ ...CAPS, fontSize: 11, color: PENCIL }}>Tailored Persona Angle</span>
            <p style={{ margin: "4px 0 0", fontSize: 13, lineHeight: 1.45, color: INK, fontWeight: 520 }}>
              &ldquo;{active.personaHook}&rdquo;
            </p>
          </div>

          <div
            style={{
              padding: "10px 14px",
              background: BG,
              borderRadius: 2,
              border: `1px solid ${HAIRLINE}`,
            }}
          >
            <span style={{ ...CAPS, fontSize: 11, color: GRAPHITE }}>Expected Objection</span>
            <p style={{ margin: "2px 0 6px", fontSize: 12.5, color: INK_2, fontStyle: "italic", lineHeight: 1.4 }}>
              &ldquo;{active.primaryObjection}&rdquo;
            </p>
            <span style={{ ...CAPS, fontSize: 11, color: PENCIL }}>Prescribed Counter-Narrative</span>
            <p style={{ margin: "2px 0 0", fontSize: 12.5, color: INK, fontWeight: 550, lineHeight: 1.4 }}>
              {active.counterNarrative}
            </p>
          </div>

          {onDraftOutreach && (
            <button
              type="button"
              className="btn row-hover"
              onClick={() => onDraftOutreach(active)}
              style={{
                alignSelf: "flex-start",
                maxWidth: "100%",
                whiteSpace: "normal",
                textAlign: "left",
                lineHeight: 1.3,
                padding: "6px 14px",
                fontSize: 12.5,
                fontWeight: 600,
                background: PENCIL_WASH_STRONG,
                color: INK,
                border: `1px solid ${PENCIL}`,
                borderRadius: 2,
                cursor: "pointer",
              }}
            >
              Draft outreach tailored to {active.categoryLabel}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
