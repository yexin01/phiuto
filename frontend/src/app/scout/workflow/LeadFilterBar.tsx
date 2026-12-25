"use client";

import { useId, type Dispatch, type SetStateAction } from "react";
import { STRONG_FIT } from "../words.ts";
import type { LeadDisposition, LeadFilterCriteria } from "./workflowTypes";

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

  const searchId = useId();

  return (
    <div className="op-filter">
      <div className="op-filter-row">
        {/* Search input */}
        <div style={{ flex: "1 1 240px", minWidth: "min(100%, 240px)", display: "flex", alignItems: "center", gap: 8 }}>
          <label htmlFor={searchId} className="sr-only">
            Search the companies
          </label>
          <input
            id={searchId}
            type="search"
            className="input"
            value={criteria.searchQuery}
            onChange={(e) => notifyChange({ ...criteria, searchQuery: e.target.value })}
            placeholder="Search name, sector, city or signal"
            style={{ flex: "1 1 auto", width: "100%" }}
          />
          {criteria.searchQuery && (
            <button type="button" className="op-link" onClick={() => notifyChange({ ...criteria, searchQuery: "" })} title="Clear search" aria-label="Clear search">
              Clear
            </button>
          )}
        </div>

        {/* Counter & Reset */}
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <span>
            Showing <strong data-num style={{ color: "var(--color-text)" }}>{after}</strong> of <span data-num>{before}</span>
          </span>
          {isFiltering && (
            <button
              type="button"
              className="op-link"
              onClick={() =>
                notifyChange({
                  searchQuery: "",
                  minFitScore: null,
                  hasTimingTriggersOnly: false,
                  hasPhoneRouteOnly: false,
                  disposition: "all",
                })
              }
            >
              Reset filters
            </button>
          )}
        </div>
      </div>

      {/* Quick filter chips */}
      <div className="op-chips" role="group" aria-label="Filters">
        <button
          type="button"
          className="chip"
          aria-pressed={criteria.minFitScore === STRONG_FIT}
          onClick={() => notifyChange({ ...criteria, minFitScore: criteria.minFitScore === STRONG_FIT ? null : STRONG_FIT })}
        >
          Strong fit
        </button>

        <button
          type="button"
          className="chip"
          aria-pressed={criteria.hasTimingTriggersOnly}
          onClick={() => notifyChange({ ...criteria, hasTimingTriggersOnly: !criteria.hasTimingTriggersOnly })}
        >
          Timing triggers
        </button>

        <button
          type="button"
          className="chip"
          aria-pressed={criteria.hasPhoneRouteOnly}
          onClick={() => notifyChange({ ...criteria, hasPhoneRouteOnly: !criteria.hasPhoneRouteOnly })}
        >
          Phone available
        </button>

        <span className="op-chips-rule" aria-hidden="true" />

        {(["starred", "to_contact", "contacted"] as LeadDisposition[]).map((d) => {
          const labels: Record<LeadDisposition, string> = {
            starred: "Starred",
            to_contact: "In queue",
            contacted: "Contacted",
            disqualified: "Disqualified",
          };
          const isActive = criteria.disposition === d;
          return (
            <button
              key={d}
              type="button"
              className="chip"
              aria-pressed={isActive}
              onClick={() => notifyChange({ ...criteria, disposition: isActive ? "all" : d })}
            >
              {labels[d]}
            </button>
          );
        })}
      </div>
    </div>
  );
}
