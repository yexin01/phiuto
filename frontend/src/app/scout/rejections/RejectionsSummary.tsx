"use client";

import type { CSSProperties } from "react";
import type { RejectReason, Rejected } from "../types";
import { DATA_FONT, MICRO, buttonClass } from "../ui";

const SUMMARY_BOX: CSSProperties = {
  background: "var(--color-surface)",
  border: "1px solid var(--color-hairline)",
  borderRadius: "var(--radius-md)",
  padding: "clamp(14px, 2vw, 20px)",
  marginBottom: "var(--space-4)",
  display: "grid",
  gap: "var(--space-2)",
};

const REJECTION_CATEGORIES: readonly { key: RejectReason | "other"; label: string }[] = [
  { key: "failed_hard_criterion", label: "Missed a must-have" },
  { key: "unresolvable_entity", label: "Couldn't verify domain" },
  { key: "excluded_by_seller", label: "Excluded on purpose" },
  { key: "not_attempted", label: "Limit reached" },
  { key: "duplicate", label: "Already on list" },
  { key: "other", label: "Other criteria" },
];

function groupOf(code: unknown): RejectReason | "other" {
  if (
    code === "failed_hard_criterion" ||
    code === "unresolvable_entity" ||
    code === "excluded_by_seller" ||
    code === "not_attempted" ||
    code === "duplicate"
  ) {
    return code;
  }
  return "other";
}

export function RejectionsSummary({
  rejected,
  onSelectGroup,
}: {
  rejected: Rejected[];
  onSelectGroup?: (reasonKey: string) => void;
}) {
  const total = rejected.length;
  if (!total) return null;

  // Breakdown by reason code (canonicalized with groupOf)
  const counts: Record<string, number> = {};
  for (const r of rejected) {
    const group = groupOf(r.reason_code);
    counts[group] = (counts[group] ?? 0) + 1;
  }

  const chips = REJECTION_CATEGORIES.map((cat) => ({
    key: cat.key,
    label: cat.label,
    count: counts[cat.key] ?? 0,
  })).filter((c) => c.count > 0);

  return (
    <div style={SUMMARY_BOX}>
      <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "baseline", gap: "var(--space-2)" }}>
        <span style={{ ...MICRO, color: "var(--color-graphite)", fontWeight: 700 }}>
          HONEST FILTRATION • TIME SAVED
        </span>
        <span style={{ fontFamily: "var(--font-sans)", fontSize: "var(--text-micro)", color: "var(--color-graphite)" }}>
          <strong data-num style={{ fontFamily: DATA_FONT, color: "var(--color-text)" }}>{total}</strong> accounts filtered
        </span>
      </div>

      <p style={{ fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", color: "var(--color-ink-2)", margin: 0 }}>
        Every rejected company protects your team&apos;s time and domain reputation. We screened public filings and websites to eliminate accounts that didn&apos;t meet your strict ICP.
      </p>

      {chips.length ? (
        <div style={{ display: "flex", flexWrap: "wrap", gap: "var(--space-2)", marginTop: "var(--space-2)" }}>
          {chips.map((chip) => (
            <button
              key={chip.key}
              type="button"
              className={buttonClass("outline")}
              onClick={() => onSelectGroup?.(chip.key)}
              style={{
                fontSize: "var(--text-micro)",
                padding: "3px 10px",
                minHeight: 28,
                display: "inline-flex",
                alignItems: "center",
                gap: 6,
                cursor: "pointer",
              }}
            >
              <span>{chip.label}</span>
              <strong data-num style={{ fontFamily: DATA_FONT, color: "var(--color-text)" }}>
                {chip.count}
              </strong>
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}
