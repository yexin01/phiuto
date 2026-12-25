"use client";

import type { Rejected } from "../types";
import { buttonClass } from "../ui";
import { GROUPS, groupOf } from "./groups.ts";

export function RejectionsSummary({
  rejected,
  unlisted,
  onSelectGroup,
}: {
  rejected: Rejected[];
  unlisted: number;
  onSelectGroup?: (reasonKey: string) => void;
}) {
  const total = rejected.length;
  if (!total) return null;

  // Breakdown by reason code (canonicalized with groupOf)
  const counts: Record<string, number> = {};
  for (const r of rejected) {
    const group = groupOf(r);
    counts[group] = (counts[group] ?? 0) + 1;
  }

  const chips = GROUPS.map((group) => ({ key: group.key, label: group.chip, count: counts[group.key] ?? 0 })).filter((c) => c.count > 0);

  return (
    <div className="op-panel" style={{ marginTop: 0, marginBottom: "var(--space-4)" }}>
      <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "baseline", gap: "var(--space-2)" }}>
        <h3 className="op-panel-title">Companies set aside</h3>
        <span className="op-panel-note" style={{ color: "var(--color-graphite)" }}>
          <strong data-num style={{ color: "var(--color-text)" }}>{total}</strong> {unlisted ? "listed" : "set aside"}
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
