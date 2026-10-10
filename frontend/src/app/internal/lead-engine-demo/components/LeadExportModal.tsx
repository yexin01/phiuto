"use client";

import { useDialogFocus } from "@/lib/useDialogFocus";
import { useState } from "react";

import { BG, GRAPHITE, INK, INK_2, PENCIL, PENCIL_WASH, PENCIL_WASH_STRONG, ink } from "@/lib/tokens";

import type { Lead } from "../data";
import { CAPS, CARD, HAIRLINE } from "../ui";

export interface LeadExportModalProps {
  leads: readonly Lead[];
  selectedLead?: Lead | undefined;
  onClose: () => void;
}

import { generateLeadsCsv, formatMarkdownDossier } from "../exportUtils";

export { generateLeadsCsv, formatMarkdownDossier };

export function LeadExportModal({ leads, selectedLead, onClose }: LeadExportModalProps) {
  const dialogRef = useDialogFocus<HTMLDivElement>(true, onClose);
  const [copied, setCopied] = useState(false);
  const targetLead = selectedLead ?? leads[0];

  function handleDownloadCsv() {
    const csvData = generateLeadsCsv(leads);
    const blob = new Blob([csvData], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.setAttribute("download", `phiuto_qualified_leads_${new Date().toISOString().split("T")[0]}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  }

  function handleDownloadJson() {
    const jsonData = JSON.stringify(leads, null, 2);
    const blob = new Blob([jsonData], { type: "application/json;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.setAttribute("download", `phiuto_leads_export_${new Date().toISOString().split("T")[0]}.json`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  }

  async function handleCopyMarkdown() {
    if (!targetLead) return;
    const md = formatMarkdownDossier(targetLead);
    try {
      await navigator.clipboard.writeText(md);
      setCopied(true);
      setTimeout(() => setCopied(false), 2500);
    } catch {
      // Fallback
    }
  }

  return (
    <div
      ref={dialogRef}
      role="dialog"
      aria-modal="true"
      aria-labelledby="export-dialog-title"
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 9999,
        background: ink(0.45),
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: "16px",
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        style={{
          ...CARD,
          width: "100%",
          maxWidth: 620,
          padding: "clamp(20px, 3.5vw, 32px)",
          display: "flex",
          flexDirection: "column",
          gap: 20,
          maxHeight: "90vh",
          overflowY: "auto",
        }}
      >
        {/* Modal Header */}
        <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: 16 }}>
          <div>
            <span style={{ ...CAPS, color: PENCIL, letterSpacing: "0.06em", display: "block" }}>
              Export Intelligence & Enablement Package
            </span>
            <h3 id="export-dialog-title" style={{ margin: "4px 0 0", fontSize: 20, fontWeight: 650, color: INK }}>
              Sync {leads.length} Qualified Leads to Your Pipeline
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close export dialog"
            style={{
              background: "transparent",
              border: 0,
              fontSize: 20,
              cursor: "pointer",
              color: GRAPHITE,
              padding: "4px 8px",
            }}
          >
            ✕
          </button>
        </div>

        {/* Option 1: CSV Export */}
        <div
          style={{
            padding: "16px",
            background: BG,
            border: `1px solid ${HAIRLINE}`,
            borderRadius: 2,
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            flexWrap: "wrap",
            gap: 16,
          }}
        >
          <div style={{ flex: "1 1 200px", minWidth: 0 }}>
            <h4 style={{ margin: 0, fontSize: 14.5, fontWeight: 650, color: INK }}>RFC 4180 CSV Export</h4>
            <p style={{ margin: "3px 0 0", fontSize: 12.5, color: GRAPHITE, lineHeight: 1.4 }}>
              Includes verified corporate registry numbers, contact channels, tech stacks, and economic ROI calculations.
            </p>
          </div>
          <button
            type="button"
            className="btn btn-ink"
            onClick={handleDownloadCsv}
            style={{ flexShrink: 0, padding: "8px 16px", fontSize: 13, cursor: "pointer" }}
          >
            Download .CSV
          </button>
        </div>

        {/* Option 2: Copy Markdown Dossier */}
        {targetLead && (
          <div
            style={{
              padding: "16px",
              background: PENCIL_WASH,
              border: `1px solid ${ink(0.18)}`,
              borderRadius: 2,
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 16,
            }}
          >
            <div style={{ flex: "1 1 200px", minWidth: 0 }}>
              <h4 style={{ margin: 0, fontSize: 14.5, fontWeight: 650, color: INK }}>
                Copy Rep Briefing for {targetLead.company}
              </h4>
              <p style={{ margin: "3px 0 0", fontSize: 12.5, color: INK_2, lineHeight: 1.4 }}>
                Instant Markdown briefing formatted for HubSpot/Salesforce activity notes, Slack channels, or outreach prep.
              </p>
            </div>
            <button
              type="button"
              className="btn row-hover"
              onClick={handleCopyMarkdown}
              style={{
                flexShrink: 0,
                padding: "8px 16px",
                fontSize: 13,
                fontWeight: 650,
                background: PENCIL_WASH_STRONG,
                color: INK,
                border: `1px solid ${PENCIL}`,
                borderRadius: 2,
                cursor: "pointer",
              }}
            >
              {copied ? "✓ Copied!" : "Copy Markdown"}
            </button>
          </div>
        )}

        {/* Option 3: Raw JSON */}
        <div
          style={{
            padding: "16px",
            background: ink(0.02),
            border: `1px solid ${HAIRLINE}`,
            borderRadius: 2,
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            flexWrap: "wrap",
            gap: 16,
          }}
        >
          <div style={{ flex: "1 1 200px", minWidth: 0 }}>
            <h4 style={{ margin: 0, fontSize: 14.5, fontWeight: 650, color: INK }}>Raw JSON Pipeline Feed</h4>
            <p style={{ margin: "3px 0 0", fontSize: 12.5, color: GRAPHITE, lineHeight: 1.4 }}>
              Complete typed object hierarchy for automated RevOps ingestion or programmatic webhook integration.
            </p>
          </div>
          <button
            type="button"
            className="btn"
            onClick={handleDownloadJson}
            style={{
              flexShrink: 0,
              padding: "8px 16px",
              fontSize: 13,
              background: "transparent",
              border: `1px solid ${HAIRLINE}`,
              color: INK,
              cursor: "pointer",
            }}
          >
            Download .JSON
          </button>
        </div>

        {/* Modal Footer Note */}
        <p style={{ margin: 0, fontSize: 12, color: GRAPHITE, lineHeight: 1.4 }}>
          All exported records strictly respect the zero-hallucination principle: claims are grounded in public Nordic registries and verifiable digital artefacts.
        </p>
      </div>
    </div>
  );
}
