"use client";

import { useMemo } from "react";
import { BG, GRAPHITE, INK, INK_2, OK, PENCIL, PENCIL_WASH, ink } from "@/lib/tokens";

import { buildMockCorporateGroup, getCrossEntityEngagementPlaybook } from "../groupGraph";
import type { NordicCountryCode } from "../types/continuous";
import { CAPS, CARD, HAIRLINE, MONO } from "../ui";

export interface CorporateHierarchyViewProps {
  companyName: string;
  orgNr: string;
  country?: NordicCountryCode;
}

export function CorporateHierarchyView({
  companyName,
  orgNr,
  country = "SE",
}: CorporateHierarchyViewProps) {
  const tree = useMemo(
    () => buildMockCorporateGroup(orgNr, companyName, country),
    [orgNr, companyName, country]
  );

  const playbook = useMemo(() => getCrossEntityEngagementPlaybook(tree), [tree]);

  return (
    <div
      style={{
        ...CARD,
        padding: "clamp(16px, 2.5vw, 24px)",
        display: "flex",
        flexDirection: "column",
        gap: 16,
      }}
    >
      {/* Header */}
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          alignItems: "baseline",
          justifyContent: "space-between",
          gap: 8,
        }}
      >
        <div>
          <span
            style={{
              ...CAPS,
              color: PENCIL,
              textTransform: "uppercase",
              letterSpacing: "0.06em",
              display: "block",
            }}
          >
            Nordic Enterprise Group Hierarchy (Koncernstruktur)
          </span>
          <p style={{ margin: "4px 0 0", fontSize: 13, color: GRAPHITE, lineHeight: 1.4 }}>
            Illustration of a group tree with placeholder headcount and turnover. It is not a
            registry extract. The point is where a group budget sits versus the operating company.
          </p>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
          <span
            style={{
              padding: "3px 8px",
              borderRadius: 2,
              fontSize: 11,
              fontWeight: 650,
              background: PENCIL_WASH,
              color: INK,
              border: `1px solid ${ink(0.18)}`,
              fontFamily: MONO,
            }}
          >
            ILLUSTRATION: {tree.totalGroupHeadcount} EMPLOYEES
          </span>
        </div>
      </div>

      {/* Visual Hierarchy Tree */}
      <div
        style={{
          background: BG,
          border: `1px solid ${HAIRLINE}`,
          borderRadius: 2,
          padding: 16,
          display: "flex",
          flexDirection: "column",
          gap: 12,
        }}
      >
        {/* Parent Node (Moderbolag) */}
        <div
          style={{
            padding: "12px 14px",
            background: PENCIL_WASH,
            border: `1px solid ${ink(0.16)}`,
            borderRadius: 2,
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 8,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <span
              style={{
                fontSize: 10.5,
                fontWeight: 700,
                padding: "2px 6px",
                borderRadius: 2,
                background: ink(0.12),
                color: INK,
                fontFamily: MONO,
              }}
            >
              MODERBOLAG (PARENT)
            </span>
            <span style={{ fontSize: 14, fontWeight: 650, color: INK }}>{tree.root.name}</span>
            <span style={{ fontSize: 12, color: GRAPHITE, fontFamily: MONO }}>
              {tree.root.orgNr}
            </span>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 10, fontSize: 12, color: GRAPHITE }}>
            <span>€{Math.round(tree.root.annualTurnoverEur / 1_000_000)}M Turnover</span>
            <span>•</span>
            <span>{tree.root.employeeCount} Empl</span>
            <span>•</span>
            <span style={{ color: OK, fontWeight: 600 }}>CSRD Subject</span>
          </div>
        </div>

        {/* Tree Branching Connector */}
        <div style={{ paddingLeft: 20, display: "flex", alignItems: "center", gap: 8 }}>
          <div
            style={{
              width: 2,
              height: 16,
              background: ink(0.2),
            }}
          />
          <span style={{ fontSize: 11, color: PENCIL, fontFamily: MONO, textTransform: "uppercase" }}>
            100% Owned Operating Subsidiaries (Dotterbolag)
          </span>
        </div>

        {/* Subsidiaries List */}
        <div style={{ paddingLeft: 20, display: "flex", flexDirection: "column", gap: 8 }}>
          {tree.subsidiaries.map((sub) => {
            const isTarget = sub.name === companyName || sub.orgNr === orgNr;
            return (
              <div
                key={sub.orgNr}
                style={{
                  padding: "10px 14px",
                  background: isTarget ? PENCIL_WASH : BG,
                  border: isTarget ? `1px solid ${ink(0.3)}` : `1px solid ${HAIRLINE}`,
                  borderRadius: 2,
                  display: "flex",
                  flexWrap: "wrap",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 8,
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <span
                    style={{
                      fontSize: 10,
                      fontWeight: 700,
                      padding: "2px 6px",
                      borderRadius: 2,
                      background: isTarget ? OK : ink(0.08),
                      color: isTarget ? "#fff" : INK_2,
                      fontFamily: MONO,
                    }}
                  >
                    {isTarget ? "CURRENT TARGET LEAD" : "SUBSIDIARY"}
                  </span>
                  <span style={{ fontSize: 13, fontWeight: 600, color: INK }}>{sub.name}</span>
                  <span style={{ fontSize: 11.5, color: GRAPHITE, fontFamily: MONO }}>
                    {sub.orgNr} ({sub.country})
                  </span>
                </div>
                <div style={{ fontSize: 12, color: GRAPHITE, display: "flex", gap: 8 }}>
                  <span>€{Math.round(sub.annualTurnoverEur / 1_000_000)}M</span>
                  <span>•</span>
                  <span>{sub.employeeCount} Empl</span>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Cross-Entity Buying Playbook Callout */}
      <div
        style={{
          padding: "12px 14px",
          background: PENCIL_WASH,
          border: `1px solid ${ink(0.12)}`,
          borderRadius: 2,
          display: "flex",
          flexDirection: "column",
          gap: 6,
        }}
      >
        <span
          style={{
            ...CAPS,
            color: INK,
            fontSize: 11,
            fontWeight: 700,
            letterSpacing: "0.05em",
          }}
        >
          Cross-Entity Outbound Routing Playbook
        </span>
        <div style={{ fontSize: 12.5, color: GRAPHITE, lineHeight: 1.5 }}>
          <p style={{ margin: "2px 0" }}>
            <strong>Economic Buyer:</strong> {playbook.economicBuyerLocation}
          </p>
          <p style={{ margin: "2px 0" }}>
            <strong>Technical Evaluator:</strong> {playbook.technicalBuyerLocation}
          </p>
          <p style={{ margin: "4px 0 0", color: INK_2 }}>
            <strong>Strategy:</strong> {playbook.executiveTalkingPoint}{" "}
            {playbook.procurementWedge}
          </p>
        </div>
      </div>
    </div>
  );
}
