"use client";

import { useState } from "react";
import { KineticCounter } from "@/components/KineticCounter";
import { PlanModeDemo } from "@/components/PlanModeDemo";
import {
  AQUA_GREEN,
  BG,
  DEEP_SEAGLASS,
  GRAPHITE,
  INK,
  INK_2,
  SEAFOAM,
  SEAGLASS,
  ink,
} from "@/lib/tokens";

export function ScoutEngineBento() {
  const [activeSeal, setActiveSeal] = useState<string>("se");

  return (
    <div
      style={{
        display: "grid",
        gridTemplateColumns: "repeat(12, 1fr)",
        gap: "clamp(16px, 2.4vw, 28px)",
        margin: "clamp(32px, 4vw, 56px) 0 0",
      }}
    >
      {/* ── CARD 1: Full Terminal (Spans 12 cols on mobile/tablet, 12 cols on desktop as primary stage) ── */}
      <div
        className="border-beam-box"
        style={{
          gridColumn: "1 / -1",
          border: `1px solid ${ink(0.12)}`,
          boxShadow: "var(--shadow-md)",
        }}
      >
        <div
          className="border-beam-content"
          style={{
            padding: "clamp(16px, 3vw, 36px)",
            background: "rgba(251, 251, 249, 0.95)",
            backdropFilter: "blur(20px)",
          }}
        >
          {/* Card Header */}
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              flexWrap: "wrap",
              gap: 16,
              marginBottom: 20,
              paddingBottom: 16,
              borderBottom: `1px solid ${ink(0.08)}`,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
              <span
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  justifyContent: "center",
                  width: 28,
                  height: 28,
                  borderRadius: "50%",
                  background: DEEP_SEAGLASS,
                  color: BG,
                  fontSize: 13,
                  fontWeight: 800,
                  fontFamily: "var(--font-mono)",
                }}
              >
                01
              </span>
              <div>
                <h3
                  style={{
                    fontFamily: "var(--font-serif)",
                    fontSize: "clamp(19px, 2vw, 24px)",
                    fontWeight: 600,
                    margin: 0,
                    color: INK,
                  }}
                >
                  Autonomous Plan & Discovery Swarm
                </h3>
                <p style={{ fontSize: 13, color: GRAPHITE, margin: "2px 0 0" }}>
                  Reads the brief, writes a multi-step search plan, and runs it across free public sources.
                </p>
              </div>
            </div>

            <div
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 8,
                padding: "4px 12px",
                borderRadius: 9999,
                background: "rgba(96, 192, 171, 0.12)",
                border: `1px solid ${AQUA_GREEN}`,
              }}
            >
              <span
                style={{
                  width: 6,
                  height: 6,
                  borderRadius: "50%",
                  background: AQUA_GREEN,
                  boxShadow: `0 0 6px ${AQUA_GREEN}`,
                }}
              />
              <span style={{ fontSize: 12, fontWeight: 700, color: DEEP_SEAGLASS, textTransform: "uppercase" }}>
                Live Execution Engine
              </span>
            </div>
          </div>

          {/* Embedded Terminal Run */}
          <div className="board" style={{ padding: "clamp(10px, 3.2vw, 40px)", borderRadius: "var(--radius-md)" }}>
            <div style={{ maxWidth: 1040, margin: "0 auto" }}>
              <PlanModeDemo />
            </div>
          </div>

          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              flexWrap: "wrap",
              gap: 12,
              marginTop: 14,
            }}
          >
            <span style={{ fontSize: 13, color: GRAPHITE }}>
              <strong style={{ color: INK }}>Illustrative run:</strong> From website brief to evidence-backed lead delivery.
            </span>
            <span style={{ fontSize: 12, color: SEAGLASS, fontWeight: 650 }}>
              Zero sidecars • Zero private network access required
            </span>
          </div>
        </div>
      </div>

      {/* ── CARD 2: Non-Hallucination Guard (6 cols on desktop) ── */}
      <div
        className="spotlight-card bento-col-half"
        style={{
          padding: "clamp(20px, 3vw, 32px)",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
        }}
      >
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 12 }}>
            <span
              style={{
                display: "inline-flex",
                alignItems: "center",
                justifyContent: "center",
                width: 24,
                height: 24,
                borderRadius: "50%",
                background: "rgba(235, 87, 87, 0.12)",
                color: "#EB5757",
                fontSize: 12,
                fontWeight: 800,
              }}
            >
              ✕
            </span>
            <span
              style={{
                fontSize: 11.5,
                fontWeight: 750,
                textTransform: "uppercase",
                letterSpacing: "0.08em",
                color: "#C53030",
              }}
            >
              Non-Hallucination Guard
            </span>
          </div>

          <h4
            style={{
              fontFamily: "var(--font-serif)",
              fontSize: "clamp(20px, 1.8vw, 24px)",
              fontWeight: 600,
              color: INK,
              margin: "0 0 10px",
            }}
          >
            If we can&#39;t verify the contact, we cut it.
          </h4>
          <p style={{ fontSize: 14.5, lineHeight: 1.55, color: INK_2, margin: 0 }}>
            Typical scraping databases guess email patterns and fabricate names when data is thin. Phiuto’s verification gate refuses unverified claims: if a person’s role cannot be cross-referenced against public filings or live company boards, it is flagged as uncompleted rather than guessed.
          </p>
        </div>

        <div
          style={{
            marginTop: 24,
            padding: "16px",
            background: "rgba(255, 255, 255, 0.8)",
            border: `1px solid ${ink(0.08)}`,
            borderRadius: "var(--radius-sm)",
            display: "grid",
            gridTemplateColumns: "1fr 1fr",
            gap: 16,
          }}
        >
          <div>
            <div style={{ fontSize: 24, fontWeight: 800, color: DEEP_SEAGLASS, fontFamily: "var(--font-mono)" }}>
              0
            </div>
            <div style={{ fontSize: 12, fontWeight: 650, color: GRAPHITE, marginTop: 2 }}>
              Fabricated emails or contacts
            </div>
          </div>
          <div>
            <div style={{ fontSize: 24, fontWeight: 800, color: SEAGLASS, fontFamily: "var(--font-mono)" }}>
              <KineticCounter value={100} suffix="%" durationMs={1000} />
            </div>
            <div style={{ fontSize: 12, fontWeight: 650, color: GRAPHITE, marginTop: 2 }}>
              Public source citations attached
            </div>
          </div>
        </div>
      </div>

      {/* ── CARD 3: Nordic Registry Seals (6 cols on desktop) ── */}
      <div
        className="spotlight-card bento-col-half"
        style={{
          padding: "clamp(20px, 3vw, 32px)",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
        }}
      >
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 12 }}>
            <span
              style={{
                display: "inline-flex",
                alignItems: "center",
                justifyContent: "center",
                width: 24,
                height: 24,
                borderRadius: "50%",
                background: SEAFOAM,
                color: DEEP_SEAGLASS,
                fontSize: 12,
                fontWeight: 800,
              }}
            >
              🏛
            </span>
            <span
              style={{
                fontSize: 11.5,
                fontWeight: 750,
                textTransform: "uppercase",
                letterSpacing: "0.08em",
                color: DEEP_SEAGLASS,
              }}
            >
              Government Register Authority
            </span>
          </div>

          <h4
            style={{
              fontFamily: "var(--font-serif)",
              fontSize: "clamp(20px, 1.8vw, 24px)",
              fontWeight: 600,
              color: INK,
              margin: "0 0 10px",
            }}
          >
            Direct verification against national company ledgers.
          </h4>
          <p style={{ fontSize: 14.5, lineHeight: 1.55, color: INK_2, margin: 0 }}>
            Every target is matched to its legal registration number, verified headcount filings, and corporate governance records across the Nordic region.
          </p>
        </div>

        {/* Interactive Seals */}
        <div style={{ marginTop: 20 }}>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(2, 1fr)", gap: 10 }}>
            {[
              { id: "se", flag: "🇸🇪", name: "Bolagsverket", country: "Sweden", desc: "Corporate register & filings" },
              { id: "no", flag: "🇳🇴", name: "Brønnøysund", country: "Norway", desc: "Central entity register" },
              { id: "dk", flag: "🇩🇰", name: "CVR Virk", country: "Denmark", desc: "Commercial business register" },
              { id: "fi", flag: "🇫🇮", name: "PRH YTJ", country: "Finland", desc: "Patents & corporate records" },
            ].map((reg) => {
              const active = activeSeal === reg.id;
              return (
                <button
                  key={reg.id}
                  type="button"
                  onClick={() => setActiveSeal(reg.id)}
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 10,
                    padding: "10px 14px",
                    borderRadius: 8,
                    textAlign: "left",
                    cursor: "pointer",
                    border: `1px solid ${active ? DEEP_SEAGLASS : ink(0.1)}`,
                    background: active ? "rgba(26, 80, 72, 0.08)" : "rgba(255, 255, 255, 0.6)",
                    transition: "all 0.2s ease",
                  }}
                >
                  <span style={{ fontSize: 20 }}>{reg.flag}</span>
                  <div>
                    <div style={{ fontSize: 13, fontWeight: 700, color: INK }}>{reg.name}</div>
                    <div style={{ fontSize: 11, color: GRAPHITE }}>{reg.country}</div>
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      </div>

      {/* ── CARD 4: Evidence-Backed Opener Engine (Spans 12 cols on desktop) ── */}
      <div
        className="spotlight-card"
        style={{
          gridColumn: "1 / -1",
          padding: "clamp(20px, 3.5vw, 36px)",
          background: "linear-gradient(135deg, rgba(251, 251, 249, 0.95) 0%, rgba(216, 240, 236, 0.35) 100%)",
        }}
      >
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))",
            gap: "clamp(20px, 3vw, 40px)",
            alignItems: "center",
          }}
        >
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 12 }}>
              <span
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  justifyContent: "center",
                  width: 24,
                  height: 24,
                  borderRadius: "50%",
                  background: DEEP_SEAGLASS,
                  color: BG,
                  fontSize: 12,
                  fontWeight: 800,
                }}
              >
                03
              </span>
              <span
                style={{
                  fontSize: 11.5,
                  fontWeight: 750,
                  textTransform: "uppercase",
                  letterSpacing: "0.08em",
                  color: DEEP_SEAGLASS,
                }}
              >
                Evidence-Backed Outreach
              </span>
            </div>

            <h4
              style={{
                fontFamily: "var(--font-serif)",
                fontSize: "clamp(22px, 2.2vw, 28px)",
                fontWeight: 600,
                color: INK,
                margin: "0 0 12px",
                lineHeight: 1.25,
              }}
            >
              No template spam. Every first line cites the public signal.
            </h4>
            <p style={{ fontSize: 15, lineHeight: 1.6, color: INK_2, margin: 0 }}>
              Sellers spend hours writing personalized cold emails. Phiuto composes first-touch openers that reference the exact engineering hiring spec, incident log, or annual report filing discovered by the swarm.
            </p>
          </div>

          {/* Real Preview Box */}
          <div
            style={{
              padding: "20px 24px",
              background: "rgba(255, 255, 255, 0.85)",
              border: `1px solid ${ink(0.12)}`,
              borderRadius: "var(--radius-md)",
              boxShadow: "0 4px 20px rgba(17, 40, 36, 0.06)",
            }}
          >
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                paddingBottom: 12,
                borderBottom: `1px solid ${ink(0.08)}`,
                marginBottom: 12,
              }}
            >
              <div style={{ fontSize: 12, fontWeight: 700, color: GRAPHITE, textTransform: "uppercase" }}>
                Draft for: Head of Platform Engineering
              </div>
              <span
                style={{
                  fontSize: 11,
                  fontWeight: 700,
                  color: DEEP_SEAGLASS,
                  background: SEAFOAM,
                  padding: "3px 8px",
                  borderRadius: 4,
                }}
              >
                InMail / Direct
              </span>
            </div>
            <div style={{ fontSize: 13, fontWeight: 650, color: DEEP_SEAGLASS, marginBottom: 8 }}>
              Subject: the tracing line in your Stockholm job spec
            </div>
            <p
              style={{
                fontFamily: "var(--font-serif)",
                fontSize: 15,
                lineHeight: 1.55,
                color: INK,
                fontStyle: "italic",
                margin: 0,
              }}
            >
              &ldquo;I noticed the open role for Distributed Tracing in Stockholm — teams expanding OTel clusters at your scale usually hit tracing latency spikes. Phiuto captures service gaps across clusters with zero sidecars. Worth 15 minutes to compare notes?&rdquo;
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
