import type { Rejected } from "../types";

/**
 * Why companies were set aside, in the visitor's words: one group per reason, and for "not attempted"
 * one per cause, because the engine uses that code whether the scout ran out of room, something broke
 * on our side, or the company's site did not let itself be read. The `stage` says which. No React, no
 * DOM: the node checks under tools/checks load this file directly.
 */

export type GroupKey =
  | "failed_hard_criterion"
  | "excluded_by_seller"
  | "unresolvable_entity"
  | "not_checked"
  | "our_fault"
  | "site_not_loaded"
  | "site_refuses_ai"
  | "duplicate"
  | "other";

export type Group = { key: GroupKey; title: string; chip: string; meaning: string };

export const GROUPS: readonly Group[] = [
  {
    key: "failed_hard_criterion",
    title: "Missed a must-have",
    chip: "Missed a must-have",
    meaning: "Each misses at least one thing a buyer of yours must have, going by its own public pages.",
  },
  { key: "excluded_by_seller", title: "Left out on purpose", chip: "Excluded on purpose", meaning: "Each is on the list of companies to leave out." },
  {
    key: "unresolvable_entity",
    title: "Couldn't tell which company it is",
    chip: "Couldn't verify domain",
    meaning: "The scout couldn't match the name to one company with a website of its own.",
  },
  {
    // the goal was met, or the time or the limit ran out: true of a company never started, of one cut mid-way and of
    // one judged and then not researched further
    key: "not_checked",
    title: "Not finished in this scout",
    chip: "Not finished",
    meaning: "Found, but the scout stopped before it had finished with them.",
  },
  {
    key: "our_fault",
    title: "Not checked because of a fault on our side",
    chip: "Fault on our side",
    meaning: "A fault on our side stopped the scout from checking these. It says nothing about the companies.",
  },
  {
    key: "site_not_loaded",
    title: "Website could not be loaded",
    chip: "Website not loaded",
    meaning: "The scout could not load these websites, so the companies were not checked. It says nothing about them.",
  },
  {
    key: "site_refuses_ai",
    title: "Website asks AI not to read it",
    chip: "Asks AI not to read",
    meaning: "These websites ask not to be read by AI systems, so they were not given to one and the companies were not checked.",
  },
  { key: "duplicate", title: "Already on the list", chip: "Already on list", meaning: "The same company, found more than once." },
  { key: "other", title: "Set aside for another reason", chip: "Other criteria", meaning: "Set aside before the scout wrote them up." },
];

const BY_STAGE: Readonly<Record<string, GroupKey>> = {
  internal_error: "our_fault",
  fatal: "our_fault",
  fetch_failed: "site_not_loaded",
  ai_preference: "site_refuses_ai",
};

export function groupOf(rejected: { reason_code?: unknown; stage?: unknown }): GroupKey {
  const code = rejected.reason_code;
  if (code === "not_attempted") {
    const stage = typeof rejected.stage === "string" ? rejected.stage : "";
    return Object.hasOwn(BY_STAGE, stage) ? (BY_STAGE[stage] as GroupKey) : "not_checked";
  }
  return code === "failed_hard_criterion" || code === "excluded_by_seller" || code === "unresolvable_entity" || code === "duplicate"
    ? code
    : "other";
}

/**
 * The commonest reason with words of its own for setting companies aside, and how many it covers, or null.
 * `unlisted`: rows the view does not list, each a company the visitor left out, so counted with those.
 */
export function mainRejection(rejected: readonly Rejected[], unlisted = 0): { title: string; n: number; total: number } | null {
  let best: { title: string; n: number; total: number } | null = null;
  for (const group of GROUPS) {
    const listed = group.key === "other" ? 0 : rejected.filter((r) => groupOf(r) === group.key).length;
    const n = group.key === "excluded_by_seller" ? listed + unlisted : listed;
    if (n > 0 && (best === null || n > best.n)) best = { title: group.title, n, total: rejected.length + unlisted };
  }
  return best;
}

/** Endings the page words as a finding about the market. With no company assessed they are none. */
const MARKET_ENDINGS: ReadonlySet<string> = new Set(["diminishing_returns", "unattainable_within_constraints"]);

const NO_FINDING = "That says nothing about how large the market is.";

const ALL_LEFT_OUT = "Every company it came to is on the list of companies to leave out.";

/**
 * One cause for every company set aside. A missed must-have is already counted in the report's own words.
 * `other` is "other " when companies on the list to leave out are spoken of first.
 */
const ONE_CAUSE: Readonly<Partial<Record<GroupKey, (other: string) => string>>> = {
  excluded_by_seller: () => ALL_LEFT_OUT,
  unresolvable_entity: (other) => `For every ${other}company it came to, it found no website it could read as that company's own.`,
  not_checked: (other) => `It stopped before it had finished with any of the ${other}companies it found.`,
  our_fault: (other) => `A fault on our side stopped it from checking any ${other}company it came to. ${NO_FINDING}`,
  site_not_loaded: (other) => `It could not load the website of any ${other}company it came to, so none was checked. ${NO_FINDING}`,
  site_refuses_ai: (other) =>
    `Every ${other}company it came to has a website that asks not to be read by AI systems, so none was checked. ${NO_FINDING}`,
};

/** A company the scout came as far as assessing. */
const judged = (rejected: Rejected) => rejected.stage === "website" || rejected.stage === "criteria";

/** Whether the scout came as far as assessing any company: a listed one was, and a set-aside one may have been. */
export function assessedAny(leads: readonly unknown[], rejected: readonly Rejected[]): boolean {
  return leads.length > 0 || rejected.some(judged);
}

/**
 * Why a scout that kept no company kept none, where the ending's own words would not say it: one cause
 * for every company set aside, or sites that ask not to be read by AI among companies none of which was
 * judged (the engine's own rule, `deliver.py`). `unassessed`: the ending must not be worded as a finding.
 * `unlisted`: companies the visitor left out, which the view does not list; the words cover them too.
 */
export function emptyScout(
  termination: string,
  rejected: readonly Rejected[],
  kept: number,
  unlisted = 0,
): { why: string; unassessed: boolean } | null {
  const [first, ...rest] = rejected.map(groupOf);
  if (kept) return null;
  if (first === undefined) return unlisted ? { why: ALL_LEFT_OUT, unassessed: MARKET_ENDINGS.has(termination) } : null;
  const anyJudged = rejected.some(judged);
  const refused = rejected.filter((r) => groupOf(r) === "site_refuses_ai").length;
  let why = rest.every((key) => key === first) ? ONE_CAUSE[first]?.(unlisted ? "other " : "") : undefined;
  if (why && unlisted && first !== "excluded_by_seller") {
    why = `${unlisted} ${unlisted === 1 ? "company it came to was" : "companies it came to were"} on the list of companies to leave out. ${why}`;
  }
  if (!why && refused && !anyJudged) {
    why = `${refused} ${refused === 1 ? "site asks" : "sites ask"} not to be read by AI systems. ${NO_FINDING}`;
  }
  return why ? { why, unassessed: !anyJudged && MARKET_ENDINGS.has(termination) } : null;
}

/**
 * A scout that kept no company because it could not do the work: it stopped on a problem on our side,
 * ran into its limit before judging any company, or could assess none. Its ending is no finding about
 * the market, and running it again is the next step.
 */
export function couldNotFinish(
  result: { leads: readonly unknown[]; rejected: readonly Rejected[]; hidden_rejected?: number; gap_report: { termination: string } | null } | null | undefined,
): boolean {
  const termination = result?.gap_report?.termination;
  if (!result || !termination || result.leads.length) return false;
  if (termination === "error") return true;
  if (result.rejected.some(judged)) return false;
  if (termination === "budget_ceiling" || termination === "wall_clock_ceiling") return true;
  const empty = emptyScout(termination, result.rejected, 0, result.hidden_rejected ?? 0);
  // every company on the visitor's own list to leave out: nothing went wrong, and a second run would end the same
  return Boolean(empty?.unassessed) && empty?.why !== ALL_LEFT_OUT;
}
