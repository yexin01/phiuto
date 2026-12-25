import type { GoalSpec, Lead, Signal } from "../types";
import { fitWords, items, reasonToCall, roleName, roleToReach, strongestSignal } from "../words.ts";
import type { LeadDisposition } from "./workflowTypes";

/** The seller's triage in the words the buttons use. */
const DISPOSITION_WORDS: Record<LeadDisposition, string> = {
  starred: "Starred",
  to_contact: "In queue",
  contacted: "Done",
  disqualified: "Dropped",
};

/** The signal worth a column: the strongest live one (a confirmed one first), else whatever came first. */
function leadingSignal(lead: Lead): Signal | null {
  return strongestSignal(lead) ?? items<Signal>(lead.signals)[0] ?? null;
}

/** A signal as a cell or a line says it, marked by whether the scout could read the page it came from. */
function signalWords(signal: Signal | null): string {
  if (!signal) return "";
  return `${signal.summary || signal.type || "Signal"} (${signal.verified ? "confirmed" : "not confirmed"})`;
}

/** The pitch the scout drafted: model-written, so every export names it as a draft, never as a reason. */
function draftedAngle(lead: Lead): string {
  return lead.approach?.angle || (lead.approach?.facts_to_mention?.[0] ?? "");
}

/**
 * Sanitizes a cell value for RFC 4180 compliance and mitigates
 * CSV Formula Injection (DDE) against Excel, Google Sheets, LibreOffice.
 */
export function sanitizeCsvCell(value: unknown): string {
  if (value == null) return '""';
  let str = String(value);
  // Spreadsheets also treat a formula marker after leading whitespace as a formula.
  if (/^[\t\r\n ]*[=+\-@\t\r]/.test(str)) {
    str = `'${str}`;
  }
  // Double-quote escape
  const escaped = str.replace(/"/g, '""');
  return `"${escaped}"`;
}

/**
 * Exports qualified leads to an RFC 4180 compliant CSV string.
 */
export function exportLeadsToCsv(
  leads: Lead[],
  dispositions?: Record<string, LeadDisposition> | undefined,
  goal?: GoalSpec | null,
): string {
  const role = roleName(roleToReach(goal ?? null));
  const headers = [
    "Company Name",
    "Website",
    "Country",
    "City",
    "Sector",
    "Headcount",
    "Company Fit Score",
    "Timing Score",
    "Target Buying Role",
    "Drafted Angle (model-written)",
    "Strongest Timing Signal",
    "Switchboard Phone Route",
    "Workflow Disposition",
    "Exported At UTC",
  ];
  // a company from an open dataset keeps its source's name, link and licence wherever it goes; a list
  // without one keeps the columns it always had
  const credited = leads.some((lead) => lead.company.licence);
  if (credited) headers.push("Found Through", "Source Link", "Licence");

  const now = new Date().toISOString();

  const rows = leads.map((lead) => {
    const comp = lead.company;
    const fit = typeof lead.confidence?.company_fit === "number" ? Math.round(lead.confidence.company_fit * 100) : "";
    const timing = typeof lead.confidence?.timing === "number" ? Math.round(lead.confidence.timing * 100) : "";
    const phone = lead.company_route?.kind === "phone" ? lead.company_route.value : "";
    const disposition = dispositions?.[lead.id] ?? "unreviewed";

    return [
      sanitizeCsvCell(comp.name),
      sanitizeCsvCell(comp.website ?? ""),
      sanitizeCsvCell(comp.country ?? ""),
      sanitizeCsvCell(comp.city ?? ""),
      sanitizeCsvCell(comp.sector ?? ""),
      sanitizeCsvCell(comp.employees ?? ""),
      sanitizeCsvCell(fit !== "" ? `${fit}%` : ""),
      sanitizeCsvCell(timing !== "" ? `${timing}%` : ""),
      sanitizeCsvCell(role),
      sanitizeCsvCell(draftedAngle(lead)),
      sanitizeCsvCell(signalWords(leadingSignal(lead))),
      sanitizeCsvCell(phone),
      sanitizeCsvCell(disposition),
      sanitizeCsvCell(now),
      ...(credited
        ? [comp.licence ? comp.source_name : "", comp.licence ? comp.source_url : "", comp.licence].map((v) => sanitizeCsvCell(v ?? ""))
        : []),
    ].join(",");
  });

  return [headers.map((h) => `"${h}"`).join(","), ...rows].join("\r\n");
}

/**
 * Generates an executive Markdown briefing formatted for Slack or CRM notes.
 */
export function exportTerritoryMarkdownBrief(
  leads: Lead[],
  goalOrTerritory?: GoalSpec | string | null,
  dispositions?: Record<string, LeadDisposition> | undefined
): string {
  const highFitCount = leads.filter((l) => typeof l.confidence?.headline === "number" && fitWords(l.confidence.headline) === "Strong fit").length;
  const callCount = leads.filter((l) => reasonToCall(l) !== null).length;
  const territoryTitle = typeof goalOrTerritory === "string" ? goalOrTerritory : (goalOrTerritory?.statement ?? "Companies that fit");

  let md = `# Lead brief: ${territoryTitle}\n\n`;
  md += `**Generated:** ${new Date().toLocaleDateString("en-US", { dateStyle: "medium" })}  \n`;
  md += `**Scope:** Companies and the role to reach, from public sources. No named people.  \n`;
  if (typeof goalOrTerritory === "object" && goalOrTerritory?.statement) {
    md += `**Goal:** ${goalOrTerritory.statement}  \n`;
  }
  md += `**Companies:** ${leads.length} (${highFitCount} strong fit, ${callCount} with a confirmed reason to call)\n\n`;
  md += `## Companies\n\n`;

  for (let i = 0; i < leads.length; i++) {
    const lead = leads[i];
    const comp = lead.company;
    const fit = typeof lead.confidence?.company_fit === "number" ? Math.round(lead.confidence.company_fit * 100) : null;
    const role = typeof goalOrTerritory === "object" && goalOrTerritory ? roleName(roleToReach(goalOrTerritory)) : "";
    const angle = draftedAngle(lead);
    const call = reasonToCall(lead);
    const signal = leadingSignal(lead);
    const status = dispositions?.[lead.id] ? `(${DISPOSITION_WORDS[dispositions[lead.id]]})` : "";

    md += `### ${i + 1}. ${comp.name} ${status} (Fit: ${fit !== null ? `${fit}%` : "unknown"})\n`;
    if (comp.website) md += `- **Domain:** ${comp.website}\n`;
    if (comp.country || comp.city) md += `- **Based in:** ${[comp.city, comp.country].filter(Boolean).join(", ")}\n`;
    if (role) md += `- **Role to reach:** ${role}\n`;
    if (call) md += `- **Reason to call (confirmed):** ${call.summary || call.type}\n`;
    else if (signal) md += `- **Signal:** ${signalWords(signal)}\n`;
    if (angle) md += `- **Drafted angle (model-written):** ${angle}\n`;
    if (comp.licence) md += `- **Found through:** ${[comp.source_name, comp.source_url].filter(Boolean).join(", ")}. Licence: ${comp.licence}\n`;
    md += `\n`;
  }

  md += `---\n*Written by Phiuto from public sources. It can be wrong: check the source before you rely on a line.*`;
  return md;
}

/** Triggers a clean browser blob download */
export function triggerBlobDownload(content: string, filename: string, mimeType: string): void {
  const blob = new Blob([content], { type: `${mimeType};charset=utf-8;` });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.setAttribute("download", filename);
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

export const generateClientLeadsCsv = exportLeadsToCsv;
export const generateMarkdownTerritoryBrief = exportTerritoryMarkdownBrief;
export const downloadCsvFile = (content: string, filename = "phiuto-leads-export.csv") =>
  triggerBlobDownload(content, filename, "text/csv");

