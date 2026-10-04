"use client";

import type { CSSProperties } from "react";
import type { LeadDisposition } from "./workflowTypes";
import { DEEP_SEAGLASS, SEAGLASS, ink } from "@/lib/tokens";

interface DispositionTaggerProps {
  leadId: string;
  currentStatus?: LeadDisposition | undefined;
  onStatusChange: (leadId: string, status: LeadDisposition | null) => void;
  compact?: boolean;
}

const TAGS: { id: LeadDisposition; label: string; icon: string; activeColor: string }[] = [
  { id: "starred", label: "Star", icon: "★", activeColor: "#D97706" },
  { id: "to_contact", label: "Queue", icon: "➔", activeColor: DEEP_SEAGLASS },
  { id: "contacted", label: "Done", icon: "✓", activeColor: SEAGLASS },
  { id: "disqualified", label: "Drop", icon: "✕", activeColor: "#DC2626" },
];

export function DispositionTagger({
  leadId,
  currentStatus,
  onStatusChange,
  compact = false,
}: DispositionTaggerProps) {
  return (
    <div
      role="group"
      aria-label="Lead workflow disposition"
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: compact ? 4 : 6,
      }}
    >
      {TAGS.map((tag) => {
        const isActive = currentStatus === tag.id;

        const buttonStyle: CSSProperties = {
          display: "inline-flex",
          alignItems: "center",
          gap: compact ? 2 : 4,
          padding: compact ? "2px 6px" : "4px 8px",
          fontSize: compact ? 11 : 12,
          fontWeight: isActive ? 600 : 500,
          fontFamily: "var(--font-sans)",
          borderRadius: 4,
          border: `1px solid ${isActive ? tag.activeColor : ink(0.12)}`,
          background: isActive ? `${tag.activeColor}15` : "transparent",
          color: isActive ? tag.activeColor : "var(--color-ink-2)",
          cursor: "pointer",
          transition: "all 0.15s ease",
          lineHeight: 1.2,
        };

        return (
          <button
            key={tag.id}
            type="button"
            style={buttonStyle}
            title={tag.label}
            aria-pressed={isActive}
            onClick={(e) => {
              e.stopPropagation();
              onStatusChange(leadId, isActive ? null : tag.id);
            }}
          >
            <span aria-hidden="true" style={{ fontSize: compact ? 11 : 12 }}>
              {tag.icon}
            </span>
            {!compact && <span>{tag.label}</span>}
          </button>
        );
      })}
    </div>
  );
}
