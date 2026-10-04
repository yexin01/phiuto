"use client";

import { useEffect, useId, useState } from "react";

import { BG, GRAPHITE, INK, OK, PENCIL, PENCIL_WASH, ink } from "@/lib/tokens";

import type { WarmPathConnection } from "../gtmIntelligence";
import { CAPS, CARD, HAIRLINE, MONO } from "../ui";

export interface WarmPathModalProps {
  company: string;
  domain: string;
  connections: readonly WarmPathConnection[];
  isOpen: boolean;
  onClose: () => void;
}

export function WarmPathModal({
  company,
  domain,
  connections,
  isOpen,
  onClose,
}: WarmPathModalProps) {
  const modalTitleId = useId();
  const [copiedId, setCopiedId] = useState<string | null>(null);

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

  const handleCopyIntro = async (conn: WarmPathConnection) => {
    try {
      await navigator.clipboard.writeText(conn.introTemplate);
      setCopiedId(conn.id);
      setTimeout(() => setCopiedId(null), 2000);
    } catch {
      // restricted clipboard
    }
  };

  const vectorBadge = (vector: WarmPathConnection["vector"]): { label: string; color: string } => {
    switch (vector) {
      case "alumni":
        return { label: "Alumni Circle", color: "#2B5278" };
      case "past_company":
        return { label: "Ex-Colleague Overlap", color: "#1D6F42" };
      case "investor_syndicate":
        return { label: "VC Syndicate Bridge", color: "#683B8C" };
      default:
        return { label: "Mutual Graph Node", color: PENCIL };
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
          maxWidth: 720,
          maxHeight: "90vh",
          overflowY: "auto",
          background: BG,
          display: "flex",
          flexDirection: "column",
          gap: 18,
          boxShadow: "0 20px 45px rgba(0,0,0,0.2)",
        }}
      >
        {/* Header */}
        <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", borderBottom: `1px solid ${HAIRLINE}`, paddingBottom: 14 }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
              <span style={{ fontSize: 11, fontFamily: MONO, color: PENCIL, background: PENCIL_WASH, padding: "2px 6px", borderRadius: 2 }}>
                GRAPH TRAVERSAL
              </span>
              <span style={{ fontSize: 12, fontFamily: MONO, color: GRAPHITE }}>{domain}</span>
            </div>
            <h2 id={modalTitleId} style={{ margin: 0, fontSize: 18, fontFamily: "var(--font-sans)", fontWeight: 700, color: INK }}>
              2nd-Degree Warm Paths • {company}
            </h2>
            <p style={{ margin: "4px 0 0", fontSize: 13, color: GRAPHITE }}>
              Warm mutual nodes are examples for the layout. They were not found for {company}.
            </p>
          </div>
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

        {/* Path List */}
        <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          {connections.map((conn) => {
            const badge = vectorBadge(conn.vector);
            const isCopied = copiedId === conn.id;

            return (
              <div
                key={conn.id}
                style={{
                  padding: "14px 16px",
                  borderRadius: 2,
                  border: `1px solid ${HAIRLINE}`,
                  background: ink(0.02),
                  display: "flex",
                  flexDirection: "column",
                  gap: 10,
                }}
              >
                {/* Connector Header */}
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <span
                      style={{
                        fontSize: 10.5,
                        fontFamily: MONO,
                        fontWeight: 700,
                        padding: "2px 6px",
                        borderRadius: 2,
                        background: badge.color,
                        color: "#ffffff",
                        textTransform: "uppercase",
                      }}
                    >
                      {badge.label}
                    </span>
                    <strong style={{ fontSize: 13.5, color: INK }}>{conn.connectorName}</strong>
                    <span style={{ fontSize: 12, color: GRAPHITE }}>
                      ({conn.connectorTitle}, {conn.connectorCompany})
                    </span>
                  </div>
                  <span
                    style={{
                      fontSize: 11.5,
                      fontFamily: MONO,
                      fontWeight: 650,
                      color: OK,
                      background: PENCIL_WASH,
                      padding: "2px 6px",
                      borderRadius: 2,
                    }}
                  >
                    {conn.strengthScore}% Warmth
                  </span>
                </div>

                {/* Target & Shared Context */}
                <div style={{ fontSize: 12.5, color: INK, lineHeight: 1.45 }}>
                  <span style={{ ...CAPS, color: PENCIL, display: "inline-block", marginRight: 6 }}>
                    Path to:
                  </span>
                  <strong>{conn.targetPersonaName}</strong> ({conn.targetPersonaTitle})
                  <div style={{ marginTop: 4, color: GRAPHITE, fontSize: 12 }}>
                    {conn.sharedContext}
                  </div>
                </div>

                {/* Intro Email Snippet */}
                <div
                  style={{
                    padding: "10px 12px",
                    background: "#ffffff",
                    border: `1px solid ${HAIRLINE}`,
                    borderRadius: 2,
                    fontSize: 12,
                    fontFamily: "var(--font-sans)",
                    color: INK,
                    lineHeight: 1.5,
                    fontStyle: "italic",
                    position: "relative",
                  }}
                >
                  &ldquo;{conn.introTemplate}&rdquo;
                </div>

                {/* Action Toolbar */}
                <div style={{ display: "flex", justifyContent: "flex-end" }}>
                  <button
                    type="button"
                    onClick={() => handleCopyIntro(conn)}
                    style={{
                      appearance: "none",
                      border: `1px solid ${isCopied ? OK : ink(0.18)}`,
                      background: isCopied ? PENCIL_WASH : "#ffffff",
                      borderRadius: 2,
                      padding: "6px 12px",
                      fontSize: 12,
                      fontWeight: 650,
                      color: isCopied ? OK : INK,
                      cursor: "pointer",
                      display: "inline-flex",
                      alignItems: "center",
                      gap: 6,
                    }}
                  >
                    <span>{isCopied ? "✓ Intro Draft Copied" : "Copy 2-Line Intro Request"}</span>
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
