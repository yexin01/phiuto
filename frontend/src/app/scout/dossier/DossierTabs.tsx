"use client";

import { useRef, type KeyboardEvent } from "react";
import { DATA_FONT } from "../ui";

export type DossierTabId = "action" | "proof" | "tech" | "caveats";

export type TabItem = {
  id: DossierTabId;
  label: string;
  badge?: number | null;
  badgeTone?: "pencil" | "cut" | "graphite";
};

export function DossierTabs({
  activeTab,
  onSelectTab,
  passedCount,
  signalsCount,
  unverifiedCount,
  tabBaseId,
}: {
  activeTab: DossierTabId;
  onSelectTab: (tab: DossierTabId) => void;
  passedCount: number;
  signalsCount: number;
  unverifiedCount: number;
  tabBaseId: string;
}) {
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);

  const tabs: readonly TabItem[] = [
    { id: "action", label: "1. Action & Angle" },
    { id: "proof", label: "2. Verified Proof", badge: passedCount, badgeTone: "pencil" },
    { id: "tech", label: "3. Tech & Signals", badge: signalsCount > 0 ? signalsCount : null, badgeTone: "graphite" },
    { id: "caveats", label: "4. Caveats & Cuts", badge: unverifiedCount > 0 ? unverifiedCount : null, badgeTone: "cut" },
  ];

  const onKeyDown = (e: KeyboardEvent<HTMLButtonElement>, index: number) => {
    const total = tabs.length;
    let next = index;
    if (e.key === "ArrowRight") next = (index + 1) % total;
    else if (e.key === "ArrowLeft") next = (index - 1 + total) % total;
    else if (e.key === "Home") next = 0;
    else if (e.key === "End") next = total - 1;
    else return;

    e.preventDefault();
    const nextTab = tabs[next];
    if (nextTab) {
      onSelectTab(nextTab.id);
      tabRefs.current[next]?.focus();
    }
  };

  return (
    <div
      role="tablist"
      aria-label="Dossier detail tabs"
      className="tabs"
      style={{
        marginBottom: "var(--space-4)",
        borderBottom: "1px solid var(--color-hairline)",
        gap: "var(--space-2)",
      }}
    >
      {tabs.map((tab, i) => {
        const isSelected = activeTab === tab.id;
        return (
          <button
            key={tab.id}
            ref={(el) => {
              tabRefs.current[i] = el;
            }}
            type="button"
            role="tab"
            id={`${tabBaseId}-tab-${tab.id}`}
            aria-selected={isSelected}
            aria-controls={`${tabBaseId}-panel-${tab.id}`}
            tabIndex={isSelected ? 0 : -1}
            className="tab"
            onClick={() => onSelectTab(tab.id)}
            onKeyDown={(e) => onKeyDown(e, i)}
            style={{
              padding: "8px 14px",
              cursor: "pointer",
              display: "inline-flex",
              alignItems: "center",
              gap: 6,
            }}
          >
            <span>{tab.label}</span>
            {tab.badge !== null && tab.badge !== undefined ? (
              <span
                data-num
                style={{
                  fontFamily: DATA_FONT,
                  fontSize: "var(--text-micro)",
                  padding: "1px 5px",
                  borderRadius: "var(--radius-sm)",
                  background:
                    tab.badgeTone === "cut"
                      ? "var(--color-cut-wash)"
                      : tab.badgeTone === "pencil"
                      ? "var(--color-pencil-wash)"
                      : "var(--wash-ink-1)",
                  color:
                    tab.badgeTone === "cut"
                      ? "var(--color-cut)"
                      : tab.badgeTone === "pencil"
                      ? "var(--color-pencil)"
                      : "var(--color-graphite)",
                  fontWeight: 650,
                }}
              >
                {tab.badge}
              </span>
            ) : null}
          </button>
        );
      })}
    </div>
  );
}
