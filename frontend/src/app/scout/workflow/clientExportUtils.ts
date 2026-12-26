import type { GoalSpec, Lead, Signal } from "../types";
import { evidencePage, fitWords, fits, isStrongFit, reasonToCall, roleName, roleToReach, safeHttpUrl, shownRoute, sourceUrl, standingOf, strongestSignal, text, timingUnknown, whatToDo } from "../words.ts";
import type { LeadDisposition } from "./workflowTypes";

/** The seller's triage in the words the buttons use. */
const DISPOSITION_WORDS: Record<LeadDisposition, string> = {
  starred: "Starred",
  to_contact: "In queue",
  contacted: "Done",
  disqualified: "Dropped",
};

/** A signal as a cell or a line says it, with whether the scout could read the page it came from, and its date. */
function signalWords(signal: Signal): string {
  const known = [signal.verified ? "confirmed" : "not confirmed", text(signal.date)].filter(Boolean).join(", ");
  return `${signal.summary || signal.type || "Signal"} (${known})`;
}

/** Where a company stands: how well it fits, with what keeps that from being sure, or why it does not count as a fit. */
function standingWords(lead: Lead): string {
  return fits(lead) ? fitWords(lead) : standingOf(lead);
}

/** "Strong fit, 85%"; for a company that is no fit the number alone, because its standing is a line of its own. */
function fitLine(lead: Lead): string {
  const fit = lead.confidence?.company_fit;
  const words = fitWords(lead);
  return typeof fit === "number" ? `${words ? `${words}, ` : "Fit: "}${Math.round(fit * 100)}%` : "Fit not scored";
}

/** The pitch the scout drafted: model-written, so every export names it as a draft, never as a reason. */
function draftedAngle(lead: Lead): string {
  return lead.approach?.angle || (lead.approach?.facts_to_mention?.[0] ?? "");
}

/**
 * Sanitizes a cell value for RFC 4180 compliance and mitigates
 * CSV Formula Injection (DDE) against Excel, Google Sheets, LibreOffice.
 * The same marks and the same places as the engine's `deliver.csv_safe`: change them together.
 */
export function sanitizeCsvCell(value: unknown): string {
  if (value == null) return '""';
  let str = String(value);
  // Spreadsheets also treat a formula marker after leading whitespace as a formula; full-width marks count too.
  if (/^[\t\r\n ]*[=+\-@\t\r\uff1d\uff0b\uff0d\uff20]|^\n/.test(str)) {
    str = `'${str}`;
  }
  // One that splits on ";" (a Swedish locale) or on a break starts a new cell inside the quotes: no formula opens one.
  str = str.replace(/([;\t\r\n])(?=[=+\-@\uff1d\uff0b\uff0d\uff20])/g, "$1'");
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
    "Standing",
    "Company Fit Score",
    "Timing Score",
    "Role To Reach",
    "What To Do",
    "Drafted Angle (model-written)",
    "Strongest Timing Signal",
    "Contact Route Kind",
    "Contact Route",
    "Evidence Page",
    "Your Note",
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
    const timing = typeof lead.confidence?.timing === "number" ? `${Math.round(lead.confidence.timing * 100)}%` : "";
    const route = shownRoute(lead.company_route);
    const note = dispositions?.[lead.id];
    const signal = strongestSignal(lead);

    return [
      sanitizeCsvCell(comp.name),
      sanitizeCsvCell(safeHttpUrl(comp.website)),
      sanitizeCsvCell(comp.country ?? ""),
      sanitizeCsvCell(comp.city ?? ""),
      sanitizeCsvCell(comp.sector ?? ""),
      sanitizeCsvCell(comp.employees ?? ""),
      sanitizeCsvCell(standingWords(lead)),
      sanitizeCsvCell(fit !== "" ? `${fit}%` : ""),
      sanitizeCsvCell(timingUnknown(lead) ? "Not checked" : timing),
      sanitizeCsvCell(role),
      sanitizeCsvCell(whatToDo(lead)),
      sanitizeCsvCell(draftedAngle(lead)),
      sanitizeCsvCell(signal ? `${signalWords(signal)} ${sourceUrl(signal.evidence)}`.trim() : ""),
      sanitizeCsvCell(route?.label ?? ""),
      sanitizeCsvCell(route?.value ?? ""),
      sanitizeCsvCell(evidencePage(lead)),
      sanitizeCsvCell(note ? DISPOSITION_WORDS[note] : ""),
      sanitizeCsvCell(now),
      ...(credited
        ? [comp.licence ? comp.source_name : "", comp.licence ? comp.source_url : "", comp.licence].map((v) => sanitizeCsvCell(v ?? ""))
        : []),
    ].join(",");
  });

  return [headers.map((h) => `"${h}"`).join(","), ...rows].join("\r\n");
}

/**
 * Words from a web page or a model as one line of Markdown: a line break cannot start a heading of its
 * own, and a bracket cannot make a link.
 */
function plain(value: unknown): string {
  return text(value).replace(/\s+/g, " ").replace(/[[\]<>`]/g, "\\$&");
}

/** An address as Markdown leaves it: a bracket in a path cannot make a link of its own either. */
function address(url: string): string {
  return url.replace(/\[/g, "%5B").replace(/\]/g, "%5D");
}

/**
 * Generates an executive Markdown briefing formatted for Slack or CRM notes.
 */
export function exportTerritoryMarkdownBrief(
  leads: Lead[],
  goalOrTerritory?: GoalSpec | string | null,
  dispositions?: Record<string, LeadDisposition> | undefined
): string {
  const highFitCount = leads.filter(isStrongFit).length;
  const callCount = leads.filter((l) => reasonToCall(l) !== null).length;
  const unsettled = leads.filter((l) => !fits(l)).length;
  const goal = typeof goalOrTerritory === "object" ? goalOrTerritory : null;
  const territoryTitle = plain(typeof goalOrTerritory === "string" ? goalOrTerritory : (goal?.statement ?? "Companies that fit"));

  let md = `# Lead brief: ${territoryTitle}\n\n`;
  md += `**Generated:** ${new Date().toLocaleDateString("en-US", { dateStyle: "medium" })}  \n`;
  md += `**Scope:** Companies and the role to reach, from public sources. No named people.  \n`;
  if (goal?.statement) md += `**Goal:** ${plain(goal.statement)}  \n`;
  md += `**Companies:** ${leads.length} (${highFitCount} strong fit, ${callCount} with a confirmed reason to call`;
  md += `${unsettled ? `, ${unsettled} that did not settle or fit` : ""})\n\n`;
  md += `## Companies\n\n`;

  for (let i = 0; i < leads.length; i++) {
    const lead = leads[i];
    const comp = lead.company;
    const role = goal ? roleName(roleToReach(goal)) : "";
    const angle = draftedAngle(lead);
    const call = reasonToCall(lead);
    const signal = call ?? strongestSignal(lead);
    const status = dispositions?.[lead.id] ? ` (${DISPOSITION_WORDS[dispositions[lead.id]]})` : "";
    const toDo = whatToDo(lead);

    md += `### ${i + 1}. ${plain(comp.name)}${status} (${fitLine(lead)})\n`;
    if (!fits(lead)) md += `- **Standing:** ${standingOf(lead)}\n`;
    if (toDo) md += `- **What to do:** ${toDo}\n`;
    if (safeHttpUrl(comp.website)) md += `- **Domain:** ${address(safeHttpUrl(comp.website))}\n`;
    if (comp.country || comp.city) md += `- **Based in:** ${plain([comp.city, comp.country].filter(Boolean).join(", "))}\n`;
    if (role) md += `- **Role to reach:** ${plain(role)}\n`;
    if (signal) {
      const page = sourceUrl(signal.evidence);
      md += `- **${call ? "Reason to call" : "Signal"}:** ${plain(signalWords(signal))}${page && `, ${address(page)}`}\n`;
    } else if (timingUnknown(lead)) md += `- **Timing:** Not checked\n`;
    if (angle) md += `- **Drafted angle (model-written):** ${plain(angle)}\n`;
    const route = shownRoute(lead.company_route);
    if (route) md += `- **Contact route:** ${route.label}, ${plain(route.value)}\n`;
    const source = evidencePage(lead);
    if (source) md += `- **Evidence:** ${address(source)}\n`;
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

