"use client";

import type { ReactNode } from "react";
import type { LeadDisposition } from "./workflowTypes";

interface DispositionTaggerProps {
  leadId: string;
  currentStatus?: LeadDisposition | undefined;
  onStatusChange: (leadId: string, status: LeadDisposition | null) => void;
  compact?: boolean;
  /** False takes the buttons out of the tab order, for a row of a roving table that does not hold the tab stop. */
  focusable?: boolean;
}

/**
 * The seller's own triage of a company. Not a verdict on a source, so every state is ink: pressed
 * buttons invert, nothing here is blue or red. The icons are strokes, as the rest of the site's.
 */
const ICON: Record<LeadDisposition, ReactNode> = {
  starred: <path d="M10 2.8l2.1 4.5 4.9.6-3.6 3.4.9 4.9-4.3-2.4-4.3 2.4.9-4.9L3 7.9l4.9-.6z" />,
  to_contact: <path d="M3.5 10h12M11 5.5l4.5 4.5-4.5 4.5" />,
  contacted: <path d="M3.5 10.8l4.2 4.4L16.5 5" />,
  disqualified: <path d="M5 5l10 10M15 5L5 15" />,
};

const TAGS: { id: LeadDisposition; label: string }[] = [
  { id: "starred", label: "Star" },
  { id: "to_contact", label: "Queue" },
  { id: "contacted", label: "Done" },
  { id: "disqualified", label: "Drop" },
];

export function DispositionTagger({
  leadId,
  currentStatus,
  onStatusChange,
  compact = false,
  focusable = true,
}: DispositionTaggerProps) {
  return (
    <div role="group" aria-label="Lead workflow disposition" className="op-dispo" data-roomy={compact ? undefined : ""}>
      {TAGS.map((tag) => {
        const isActive = currentStatus === tag.id;
        return (
          <button
            key={tag.id}
            type="button"
            title={tag.label}
            aria-label={compact ? tag.label : undefined}
            aria-pressed={isActive}
            tabIndex={focusable ? undefined : -1}
            onClick={(e) => {
              e.stopPropagation();
              onStatusChange(leadId, isActive ? null : tag.id);
            }}
          >
            <svg viewBox="0 0 20 20" aria-hidden="true">
              {ICON[tag.id]}
            </svg>
            {compact ? null : <span>{tag.label}</span>}
          </button>
        );
      })}
    </div>
  );
}
