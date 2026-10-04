"use client";

import { useState } from "react";
import type { GoalSpec, Lead } from "../types";
import type { LeadDisposition } from "./workflowTypes";
import { exportLeadsToCsv, exportTerritoryMarkdownBrief, triggerBlobDownload } from "./clientExportUtils";
import { DEEP_SEAGLASS, ink } from "@/lib/tokens";

interface ExportToolbarProps {
  leads: Lead[];
  goal?: GoalSpec | null | undefined;
  dispositions?: Record<string, LeadDisposition> | undefined;
}

export function ExportToolbar({ leads, goal, dispositions }: ExportToolbarProps) {
  const [copiedMd, setCopiedMd] = useState(false);
  const [downloadingCsv, setDownloadingCsv] = useState(false);

  const handleDownloadCsv = () => {
    setDownloadingCsv(true);
    try {
      const csv = exportLeadsToCsv(leads, dispositions);
      const dateStr = new Date().toISOString().slice(0, 10);
      triggerBlobDownload(csv, `phiuto-qualified-leads-${dateStr}.csv`, "text/csv");
    } finally {
      setTimeout(() => setDownloadingCsv(false), 800);
    }
  };

  const handleCopyMarkdown = async () => {
    const md = exportTerritoryMarkdownBrief(leads, goal, dispositions);
    try {
      await navigator.clipboard.writeText(md);
      setCopiedMd(true);
      setTimeout(() => setCopiedMd(false), 2500);
    } catch {
      // Clipboard restricted
    }
  };

  const btnStyle = {
    display: "inline-flex",
    alignItems: "center",
    gap: 6,
    padding: "6px 12px",
    fontSize: 12.5,
    fontFamily: "var(--font-sans)",
    fontWeight: 600,
    borderRadius: 6,
    border: `1px solid ${ink(0.16)}`,
    background: "rgba(255, 255, 255, 0.7)",
    color: DEEP_SEAGLASS,
    cursor: "pointer",
    transition: "all 0.15s ease",
  };

  return (
    <div
      role="toolbar"
      aria-label="Export actions"
      style={{
        display: "flex",
        alignItems: "center",
        flexWrap: "wrap",
        gap: 8,
      }}
    >
      <button
        type="button"
        style={btnStyle}
        onClick={handleDownloadCsv}
        disabled={leads.length === 0 || downloadingCsv}
        title="Download CSV for CRM import (RFC 4180 compliant with DDE protection)"
      >
        <span aria-hidden="true">📥</span>
        <span>{downloadingCsv ? "Exporting..." : "Download CSV"}</span>
      </button>

      <button
        type="button"
        style={btnStyle}
        onClick={handleCopyMarkdown}
        disabled={leads.length === 0}
        title="Copy territory intelligence brief formatted for Slack/CRM"
      >
        <span aria-hidden="true">{copiedMd ? "✓" : "📋"}</span>
        <span>{copiedMd ? "Brief Copied!" : "Copy Brief (MD)"}</span>
      </button>
    </div>
  );
}
