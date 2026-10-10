"use client";

import type { RejectReason, Rejected } from "../types";
import { buttonClass } from "../ui";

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
    <div className="op-panel" style={{ marginTop: 0, marginBottom: "var(--space-4)" }}>
      <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "baseline", gap: "var(--space-2)" }}>
        <h3 className="op-panel-title">Companies set aside</h3>
        <span className="op-panel-note" style={{ color: "var(--color-graphite)" }}>
          <strong data-num style={{ color: "var(--color-text)" }}>{total}</strong> set aside
        </span>
      </div>

      <p className="op-panel-note">
        These companies came up in the search and the scout did not take them further. Each one keeps its reason.
      </p>

      {chips.length ? (
        <div className="op-pick">
          {chips.map((chip) => (
            <button key={chip.key} type="button" className={`${buttonClass("outline")} op-tool`} onClick={() => onSelectGroup?.(chip.key)}>
              <span>{chip.label}</span>
              <strong data-num>{chip.count}</strong>
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}
