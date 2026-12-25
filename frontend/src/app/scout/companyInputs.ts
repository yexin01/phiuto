import type { BriefReadback, LeadCount, NotFitReason, NotFor, PublicBrief, SizeBand } from "./types";

/**
 * The closed words a visitor may say about companies, and the small helpers around them. No React, no
 * DOM: the node checks under tools/checks load this file directly. The engine holds the same lists
 * (`backend/phiuto/scoutbrief.py`, `outcomes.py`) and is the authority on every one of them.
 */

export const NOT_FOR_CHOICES: readonly { value: NotFor; label: string }[] = [
  { value: "public_sector", label: "Public sector" },
  { value: "non_profit", label: "Non-profits" },
  { value: "consultancies", label: "Consultancies and agencies" },
  { value: "resellers", label: "Resellers and distributors" },
  { value: "consumer_businesses", label: "Consumer businesses" },
];

export const SIZE_CHOICES: readonly { value: SizeBand; label: string }[] = [
  { value: "1-9", label: "1 to 9" },
  { value: "10-49", label: "10 to 49" },
  { value: "50-249", label: "50 to 249" },
  { value: "250+", label: "250 or more" },
];

export const COUNT_CHOICES: readonly LeadCount[] = [3, 5, 10];

export const NOT_FIT_CHOICES: readonly { value: NotFitReason; label: string }[] = [
  { value: "wrong_sector", label: "Wrong sector" },
  { value: "too_small", label: "Too small" },
  { value: "too_big", label: "Too big" },
  { value: "wrong_geo", label: "Wrong place" },
  { value: "competitor", label: "A competitor" },
  { value: "already_customer", label: "Already a customer" },
  { value: "other", label: "Another reason" },
];

export const MARKS_NOTE = "Your marks stay with this scout and are deleted with it.";

/** The form's company inputs as typed and pressed; `exclude` is the text of the domain list. */
export type CompanyDraft = { exclude: string; notFor: NotFor[]; sizeBand: SizeBand | ""; count: LeadCount | null };

export const NO_COMPANY_INPUTS: CompanyDraft = { exclude: "", notFor: [], sizeBand: "", count: null };

/**
 * The websites typed, one each, separated by commas, spaces or new lines. A pasted address loses its
 * scheme and path and nothing else: an e-mail address stays one, so the engine refuses it and says so.
 */
export function domainsOf(raw: string): string[] {
  const domains = raw
    .split(/[\s,;]+/)
    .map((part) => part.replace(/^https?:\/\//i, "").replace(/[/?#].*$/, "").toLowerCase())
    .filter(Boolean);
  return [...new Set(domains)];
}

/** The part of the public brief these inputs make: only what the visitor chose. */
export function companyBrief(draft: CompanyDraft): Pick<PublicBrief, "exclude" | "not_for" | "size_band" | "n_leads"> {
  const exclude = domainsOf(draft.exclude);
  return {
    ...(exclude.length ? { exclude } : {}),
    ...(draft.notFor.length ? { not_for: draft.notFor } : {}),
    ...(draft.sizeBand ? { size_band: draft.sizeBand } : {}),
    ...(draft.count ? { n_leads: draft.count } : {}),
  };
}

export function hasCompanyInputs(draft: CompanyDraft): boolean {
  return Object.keys(companyBrief(draft)).length > 0;
}

/** A draft read back from the tab's storage: anything outside the closed lists is dropped. */
export function companyDraftFrom(value: unknown): CompanyDraft {
  if (typeof value !== "object" || value === null) return NO_COMPANY_INPUTS;
  const draft = value as Record<string, unknown>;
  const picked = Array.isArray(draft.notFor) ? draft.notFor : [];
  return {
    exclude: typeof draft.exclude === "string" ? draft.exclude.slice(0, 2000) : "",
    notFor: NOT_FOR_CHOICES.map((choice) => choice.value).filter((code) => picked.includes(code)),
    sizeBand: SIZE_CHOICES.find((choice) => choice.value === draft.sizeBand)?.value ?? "",
    count: COUNT_CHOICES.find((count) => count === draft.count) ?? null,
  };
}

/** What the engine says it understood of these inputs, as sentences for the plan. */
export function companyPlanLines(readback: Pick<BriefReadback, "exclude" | "not_for" | "size_band" | "n_leads">): string[] {
  const lines: string[] = [];
  if (readback.exclude?.length) lines.push(`Left out of the search: ${readback.exclude.join(", ")}.`);
  if (readback.not_for?.length) {
    const words = readback.not_for.map((code) => NOT_FOR_CHOICES.find((choice) => choice.value === code)?.label.toLowerCase() ?? code);
    lines.push(`Not for: ${words.join(", ")}.`);
  }
  const size = SIZE_CHOICES.find((choice) => choice.value === readback.size_band);
  if (size) lines.push(`Company size to look for: ${size.label} employees.`);
  if (readback.n_leads) lines.push(`Aims for ${readback.n_leads} companies that fit.`);
  return lines;
}

/** Why a mark was not saved, in fixed words: the engine's own sentence is not repeated. */
export function markProblem(status: number): string {
  if (status === 429) return "That's a lot of marks at once. Try again in a few minutes.";
  if (status === 404) return "The mark wasn't saved: this scout or company is no longer there.";
  return "The mark wasn't saved. Try again.";
}
