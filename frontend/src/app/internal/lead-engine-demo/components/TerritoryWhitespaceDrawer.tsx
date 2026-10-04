"use client";

import { useEffect, useId, useState } from "react";

import { BG, GRAPHITE, INK, OK, PENCIL, PENCIL_WASH, ink } from "@/lib/tokens";

import type { TerritoryMarketSize } from "../gtmIntelligence";
import { CAPS, CARD, HAIRLINE, MONO } from "../ui";

export interface TerritoryWhitespaceDrawerProps {
  whitespace: TerritoryMarketSize;
  isOpen: boolean;
  onClose: () => void;
}

export function TerritoryWhitespaceDrawer({
  whitespace,
  isOpen,
  onClose,
}: TerritoryWhitespaceDrawerProps) {
  const titleId = useId();
  const [selectedVendor, setSelectedVendor] = useState<string | null>(null);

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

  const formatEurM = (val: number) => `€${(val / 1000000).toFixed(1)}M`;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby={titleId}
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 9999,
        background: "rgba(0, 0, 0, 0.45)",
        backdropFilter: "blur(2px)",
        display: "flex",
        justifyContent: "flex-end",
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        style={{
          ...CARD,
          width: "min(100vw, 760px)",
          height: "100%",
          maxHeight: "100vh",
          overflowY: "auto",
          background: BG,
          borderRadius: 0,
          borderLeft: `1px solid ${HAIRLINE}`,
          borderTop: "none",
          borderBottom: "none",
          borderRight: "none",
          display: "flex",
          flexDirection: "column",
          gap: 18,
          boxShadow: "-10px 0 35px rgba(0,0,0,0.18)",
          boxSizing: "border-box",
        }}
      >
        {/* Header */}
        <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", borderBottom: `1px solid ${HAIRLINE}`, paddingBottom: 14 }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
              <span style={{ fontSize: 11, fontFamily: MONO, color: PENCIL, background: PENCIL_WASH, padding: "2px 6px", borderRadius: 2 }}>
                TERRITORY DISCOVERY SANDBOX
              </span>
              <span style={{ fontSize: 12, fontFamily: MONO, color: GRAPHITE }}>
                TAM / SAM / SOM Whitespace Engine
              </span>
            </div>
            <h2 id={titleId} style={{ margin: 0, fontSize: 19, fontFamily: "var(--font-sans)", fontWeight: 700, color: INK }}>
              {whitespace.territoryName}
            </h2>
            <p style={{ margin: "4px 0 0", fontSize: 13, color: GRAPHITE }}>
              Full addressable territory is a fixed sandbox baseline. Vendor shares below are illustrations, not this run&apos;s market.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close drawer"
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

        {/* Funnel Metrics Grid */}
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(3, 1fr)",
            gap: 12,
          }}
        >
          {/* TAM */}
          <div style={{ padding: "12px 14px", border: `1px solid ${HAIRLINE}`, borderRadius: 2, background: ink(0.015) }}>
            <div style={{ ...CAPS, color: PENCIL, fontSize: 11 }}>1. TAM (Universe)</div>
            <div style={{ fontSize: 20, fontFamily: MONO, fontWeight: 700, color: INK, marginTop: 4 }}>
              {whitespace.tamAccounts.toLocaleString()}
            </div>
            <div style={{ fontSize: 12, color: GRAPHITE, fontFamily: MONO }}>
              Accounts in Region
            </div>
          </div>

          {/* SAM */}
          <div style={{ padding: "12px 14px", border: `1px solid ${HAIRLINE}`, borderRadius: 2, background: ink(0.02) }}>
            <div style={{ ...CAPS, color: PENCIL, fontSize: 11 }}>2. SAM (Serviceable)</div>
            <div style={{ fontSize: 20, fontFamily: MONO, fontWeight: 700, color: INK, marginTop: 4 }}>
              {whitespace.samAccounts.toLocaleString()}
            </div>
            <div style={{ fontSize: 12, color: GRAPHITE, fontFamily: MONO }}>
              Accounts ({Math.round(whitespace.samPenetrationRate * 100)}% of this sandbox universe)
            </div>
          </div>

          {/* SOM */}
          <div style={{ padding: "12px 14px", border: `1px solid ${OK}`, borderRadius: 2, background: PENCIL_WASH }}>
            <div style={{ ...CAPS, color: OK, fontSize: 11 }}>3. SOM (Pipeline Pipeline)</div>
            <div style={{ fontSize: 20, fontFamily: MONO, fontWeight: 700, color: INK, marginTop: 4 }}>
              {whitespace.somAccounts.toLocaleString()}
            </div>
            <div style={{ fontSize: 12, color: OK, fontFamily: MONO, fontWeight: 650 }}>
              Accounts ({formatEurM(whitespace.pipelineValuationEur)} ARR)
            </div>
          </div>
        </div>

        {/* Incumbent Market Share Breakdown */}
        <div>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 8 }}>
            <span style={{ ...CAPS, color: PENCIL }}>Displacement Target Pools by Vendor</span>
            {selectedVendor && (
              <button
                type="button"
                onClick={() => setSelectedVendor(null)}
                style={{
                  background: "transparent",
                  border: "none",
                  fontSize: 12,
                  color: INK,
                  textDecoration: "underline",
                  cursor: "pointer",
                  padding: 0,
                }}
              >
                Clear filter ({selectedVendor})
              </button>
            )}
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            {whitespace.incumbentBreakdown.map((item) => {
              const isSelected = selectedVendor === item.vendor;
              return (
                <div
                  key={item.vendor}
                  onClick={() => setSelectedVendor(isSelected ? null : item.vendor)}
                  style={{
                    padding: "10px 14px",
                    borderRadius: 2,
                    border: `1px solid ${isSelected ? INK : HAIRLINE}`,
                    background: isSelected ? ink(0.04) : "#ffffff",
                    cursor: "pointer",
                    display: "flex",
                    flexDirection: "column",
                    gap: 6,
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <strong style={{ fontSize: 13, color: INK }}>{item.vendor}</strong>
                      <span style={{ fontSize: 11, fontFamily: MONO, color: GRAPHITE }}>
                        ({item.vulnerabilityFactor})
                      </span>
                    </div>
                    <div style={{ fontSize: 12, fontFamily: MONO, color: INK, fontWeight: 700 }}>
                      {item.sharePercent}% share
                    </div>
                  </div>
                  {/* Progress bar */}
                  <div style={{ height: 5, width: "100%", background: ink(0.08), borderRadius: 2, overflow: "hidden" }}>
                    <div
                      style={{
                        height: "100%",
                        width: `${item.sharePercent}%`,
                        background: isSelected ? OK : INK,
                      }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
}
