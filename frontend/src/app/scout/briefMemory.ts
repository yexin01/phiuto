import { companyDraftFrom, type CompanyDraft } from "./companyInputs.ts";
import type { PublicRun } from "./types";

/**
 * The brief behind "Change the brief and scout again". It stays in this tab (sessionStorage): the
 * entry page remembers what it sent when a scout starts, and a run's page hands that, or what the
 * run itself shows, back to the form. Nothing here is sent or stored anywhere else.
 */
export type BriefDraft = { website: string; offer: string; personas: string; market: string; signals: string[]; company: CompanyDraft };

/** The brief of the last scout this tab started, with its run. */
const LAST = "phiuto.scout.brief";
/** A brief waiting for the entry page: written by the link, read once. */
const DRAFT = "phiuto.scout.draft";

function read(key: string): Record<string, unknown> | null {
  try {
    const value: unknown = JSON.parse(window.sessionStorage.getItem(key) ?? "null");
    return typeof value === "object" && value !== null && !Array.isArray(value) ? (value as Record<string, unknown>) : null;
  } catch {
    // storage refused (a privacy mode) or a value this page did not write
    return null;
  }
}

function write(key: string, value: object): void {
  try {
    window.sessionStorage.setItem(key, JSON.stringify(value));
  } catch {
    // without storage the form simply opens empty
  }
}

const word = (value: unknown, max: number): string => (typeof value === "string" ? value.slice(0, max) : "");

function draftFrom(value: Record<string, unknown>): BriefDraft {
  return {
    website: word(value.website, 2000),
    offer: word(value.offer, 500),
    personas: word(value.personas, 2500),
    market: word(value.market, 200),
    signals: Array.isArray(value.signals) ? value.signals.filter((s): s is string => typeof s === "string") : [],
    company: companyDraftFrom(value.company),
  };
}

export function rememberBrief(run: string, draft: BriefDraft): void {
  write(LAST, { run, ...draft });
}

/** Lines up the brief for `run`: what this tab sent for it, else the website and places the run shows. */
export function prepareDraft(run: PublicRun): void {
  const last = read(LAST);
  write(DRAFT, last && last.run === run.id ? draftFrom(last) : draftFrom({ website: run.website, market: (run.market ?? []).join(", ") }));
}

/** The waiting brief, once: a later visit to the entry page starts empty. */
export function takeDraft(): BriefDraft | null {
  const value = read(DRAFT);
  if (!value) return null;
  try {
    window.sessionStorage.removeItem(DRAFT);
  } catch {
    // unreadable storage could not have been read above
  }
  return draftFrom(value);
}
