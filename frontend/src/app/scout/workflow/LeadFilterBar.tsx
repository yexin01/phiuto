"use client";

import type { CSSProperties, Dispatch, SetStateAction } from "react";
import type { LeadDisposition, LeadFilterCriteria } from "./workflowTypes";
import { DEEP_SEAGLASS, ink } from "@/lib/tokens";

interface LeadFilterBarProps {
  criteria: LeadFilterCriteria;
  onChange?: (criteria: LeadFilterCriteria) => void;
  onCriteriaChange?: Dispatch<SetStateAction<LeadFilterCriteria>> | ((criteria: LeadFilterCriteria) => void);
  totalBefore?: number;
  totalAfter?: number;
  result?: { totalBeforeFilter: number; totalAfterFilter: number } | undefined;
  dispositions?: Record<string, LeadDisposition> | undefined;
}

export function LeadFilterBar({
  criteria,
  onChange,
  onCriteriaChange,
  totalBefore,
  totalAfter,
  result,
}: LeadFilterBarProps) {
  const notifyChange = onChange ?? onCriteriaChange ?? (() => {});
  const before = totalBefore ?? result?.totalBeforeFilter ?? 0;
  const after = totalAfter ?? result?.totalAfterFilter ?? 0;

  const isFiltering =
    criteria.searchQuery.trim().length > 0 ||
    criteria.minFitScore !== null ||
    criteria.hasTimingTriggersOnly ||
    criteria.hasPhoneRouteOnly ||
    criteria.disposition !== "all";

  const chipStyle = (active: boolean): CSSProperties => ({
    display: "inline-flex",
    alignItems: "center",
    gap: 4,
    padding: "4px 10px",
    fontSize: 12,
    fontWeight: active ? 600 : 500,
    borderRadius: 999,
    border: `1px solid ${active ? DEEP_SEAGLASS : ink(0.14)}`,
    background: active ? DEEP_SEAGLASS : "transparent",
    color: active ? "#ffffff" : "var(--color-ink-2)",
    cursor: "pointer",
    transition: "all 0.15s ease",
  });

  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        gap: 10,
        padding: "12px 16px",
        background: "rgba(26, 80, 72, 0.03)",
        borderRadius: "var(--radius-sm)",
        border: `1px solid ${ink(0.08)}`,
      }}
    >
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 10 }}>
        {/* Search input */}
        <div style={{ position: "relative", minWidth: "min(100%, 260px)", flex: "1 1 240px" }}>
          <input
            type="search"
            value={criteria.searchQuery}
            onChange={(e) => notifyChange({ ...criteria, searchQuery: e.target.value })}
            placeholder="Search company, sector, role, city..."
            style={{
              width: "100%",
              padding: "6px 12px",
              paddingRight: 28,
              fontSize: 13,
              fontFamily: "var(--font-sans)",
              borderRadius: 6,
              border: `1px solid ${ink(0.18)}`,
              background: "rgba(255, 255, 255, 0.8)",
              outline: "none",
            }}
          />
          {criteria.searchQuery && (
            <button
              type="button"
              onClick={() => notifyChange({ ...criteria, searchQuery: "" })}
              style={{
                position: "absolute",
                right: 6,
                top: "50%",
                transform: "translateY(-50%)",
                background: "transparent",
                border: "none",
                cursor: "pointer",
                color: "var(--color-graphite)",
                fontSize: 12,
              }}
              title="Clear search"
            >
              ✕
            </button>
          )}
        </div>

        {/* Counter & Reset */}
        <div style={{ display: "flex", alignItems: "center", gap: 12, fontSize: 12, color: "var(--color-graphite)" }}>
          <span>
            Showing <strong style={{ color: "var(--color-text)" }}>{after}</strong> of {before}
          </span>
          {isFiltering && (
            <button
              type="button"
              onClick={() =>
                notifyChange({
                  searchQuery: "",
                  minFitScore: null,
                  hasTimingTriggersOnly: false,
                  hasPhoneRouteOnly: false,
                  disposition: "all",
                })
              }
              style={{
                background: "transparent",
                border: "none",
                color: DEEP_SEAGLASS,
                fontWeight: 600,
                cursor: "pointer",
                textDecoration: "underline",
                padding: 0,
              }}
            >
              Reset filters
            </button>
          )}
        </div>
      </div>

      {/* Quick filter chips */}
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 6 }}>
        <button
          type="button"
          style={chipStyle(criteria.minFitScore === 0.8)}
          onClick={() => notifyChange({ ...criteria, minFitScore: criteria.minFitScore === 0.8 ? null : 0.8 })}
        >
          <span>Fit ≥ 80%</span>
        </button>

        <button
          type="button"
          style={chipStyle(criteria.hasTimingTriggersOnly)}
          onClick={() => notifyChange({ ...criteria, hasTimingTriggersOnly: !criteria.hasTimingTriggersOnly })}
        >
          <span>Timing Triggers</span>
        </button>

        <button
          type="button"
          style={chipStyle(criteria.hasPhoneRouteOnly)}
          onClick={() => notifyChange({ ...criteria, hasPhoneRouteOnly: !criteria.hasPhoneRouteOnly })}
        >
          <span>Phone Available</span>
        </button>

        <span style={{ width: 1, height: 16, background: ink(0.12), margin: "0 4px" }} />

        {(["starred", "to_contact", "contacted"] as LeadDisposition[]).map((d) => {
          const labels: Record<LeadDisposition, string> = {
            starred: "★ Starred",
            to_contact: "➔ In Queue",
            contacted: "✓ Contacted",
            disqualified: "✕ Disqualified",
          };
          const isActive = criteria.disposition === d;
          return (
            <button
              key={d}
              type="button"
              style={chipStyle(isActive)}
              onClick={() => notifyChange({ ...criteria, disposition: isActive ? "all" : d })}
            >
              <span>{labels[d]}</span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
