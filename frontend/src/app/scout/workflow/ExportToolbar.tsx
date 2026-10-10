"use client";

import { useState } from "react";
import type { GoalSpec, Lead } from "../types";
import type { LeadDisposition } from "./workflowTypes";
import { exportLeadsToCsv, exportTerritoryMarkdownBrief, triggerBlobDownload } from "./clientExportUtils";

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
      const csv = exportLeadsToCsv(leads, dispositions, goal);
      const dateStr = new Date().toISOString().slice(0, 10);
      triggerBlobDownload(csv, `phiuto-leads-${dateStr}.csv`, "text/csv");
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

  return (
    <div role="toolbar" aria-label="Export actions" className="op-tools">
      <button
        type="button"
        className="btn btn-outline op-tool"
        onClick={handleDownloadCsv}
        disabled={leads.length === 0 || downloadingCsv}
        title="Download the companies as a CSV file, for a spreadsheet or a CRM import"
      >
        {downloadingCsv ? "Exporting…" : "Download CSV"}
      </button>

      <button
        type="button"
        className="btn btn-outline op-tool"
        onClick={handleCopyMarkdown}
        disabled={leads.length === 0}
        title="Copy the companies as a short Markdown brief"
      >
        {copiedMd ? "Brief copied" : "Copy brief (Markdown)"}
      </button>
    </div>
  );
}
