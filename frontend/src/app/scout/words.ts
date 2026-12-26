import type { BuyingRole, CompetitorView, ContactRoute, CriterionResult, Evidence, GoalSpec, Lead, LeadStatus, PublicRun, Route, Signal } from "./types";

/**
 * The pure helpers the result views and the export utilities share. No React, no DOM: the node checks
 * under tools/checks load this file directly, so it must stay free of both. `LeadDossier.tsx` re-exports
 * everything here, so the views keep importing from there.
 */

/** The objects in a list the wire says is a list of objects; anything else is dropped. */
export function items<T>(value: unknown): T[] {
  return Array.isArray(value) ? (value.filter((x) => typeof x === "object" && x !== null && !Array.isArray(x)) as T[]) : [];
}

/** The non-empty strings in a list of strings, trimmed. */
export function lines(value: unknown): string[] {
  return Array.isArray(value) ? value.flatMap((x) => (typeof x === "string" && x.trim() ? [x.trim()] : [])) : [];
}

/** A string field, trimmed, or "". */
export function text(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

// ── links and sources ────────────────────────────────────────────────────────

/**
 * An address as an http(s) URL, or "" — anything else (javascript:, data:, a bare word) is never
 * made a link (ledger Ruling 34). Credentials are dropped: in "https://bank.example@evil.example"
 * the host is evil.example, and `ExternalLink` prints that host.
 */
export function safeHttpUrl(value: unknown): string {
  if (typeof value !== "string" || !value.trim()) return "";
  try {
    const url = new URL(value.trim());
    if (url.protocol !== "https:" && url.protocol !== "http:") return "";
    url.username = "";
    url.password = "";
    return url.href;
  } catch {
    return "";
  }
}

/** The host a visitor would land on, without "www.", or "" for anything that is not http(s). */
export function hostOf(url: string): string {
  const safe = safeHttpUrl(url);
  return safe ? new URL(safe).hostname.replace(/^www\./, "") : "";
}

const DAY = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });

/** A retrieval time as a date a person reads ("14 Jun 2026"), or "". */
export function dateOf(iso: string): string {
  const t = typeof iso === "string" ? Date.parse(iso) : NaN;
  return Number.isNaN(t) ? "" : DAY.format(t);
}

/**
 * Evidence that lets a claim wear the blue pencil: a page the scout opened itself (the quote was
 * found there verbatim), with an address and a retrieval date to put in the margin.
 */
export function checkedSource(evidence: unknown): Evidence | null {
  return items<Evidence>(evidence).find((e) => e.grounded === true && hostOf(e.url) !== "" && dateOf(e.fetched_at) !== "") ?? null;
}

/** Any evidence with an address a visitor can follow. */
export function anySource(evidence: unknown): Evidence | null {
  return items<Evidence>(evidence).find((e) => hostOf(e.url) !== "") ?? null;
}

/** The address behind a claim, for a line in a download: a page the scout read, else any page, else "". */
export function sourceUrl(evidence: unknown): string {
  return safeHttpUrl((checkedSource(evidence) ?? anySource(evidence))?.url);
}

/** What the scout saw of a competitor's product at a company: their mail or their pages run on it, their mail records let it
 * send for them, or somebody only names it. */
export function competitorUse(view: CompetitorView): string {
  if (!view.present) return "no sign of it";
  if (view.confidence === "low" || /^named\b/i.test(text(view.basis))) return "named, use not shown";
  return view.confidence === "high" ? "in use here" : "set up here";
}

/** The one page that says most for a company: from the criteria it passed, then its description, or "". Never a signal's. */
export function evidencePage(lead: Lead): string {
  return sourceUrl([
    ...items<CriterionResult>(lead.criteria).filter((c) => c.verdict === "pass").flatMap((c) => items<Evidence>(c.evidence)),
    ...items<Evidence>(lead.company.evidence),
  ]);
}

/**
 * The company's published contact route as the results show it, or null. Never a person's own
 * (people-free), and a contact page only as a link: a bare path would print as text (Addendum 5).
 */
export function shownRoute(route: ContactRoute | null): { kind: ContactRoute["kind"]; label: string; value: string } | null {
  const value = text(route?.value);
  if (!route || !value || route.scope === "personal_work") return null;
  if (route.kind === "contact_page") {
    const url = safeHttpUrl(value);
    return url ? { kind: route.kind, label: "Contact page", value: url } : null;
  }
  return { kind: route.kind, label: route.kind === "phone" ? "Switchboard" : "General address", value };
}

// ── fit ──────────────────────────────────────────────────────────────────────

/** The companies that count as found: the rest were checked and did not settle, or did not fit. */
export function fits(lead: Lead): boolean {
  return lead.status === "qualifying" || lead.status === "unreachable" || lead.status === "company_only";
}

/**
 * Where a company stands, in the seller's terms. Every fitting company in a public scout is
 * `company_only` because no name was looked for: that is "a company that fits", never a failure
 * (Ruling 15).
 */
const STANDING: Record<LeadStatus, string> = {
  qualifying: "A company that fits",
  unreachable: "A company that fits",
  company_only: "A company that fits",
  undecidable: "Not settled: its public pages don't say enough",
  disqualified: "Doesn't fit",
};

export function standingOf(lead: Lead): string {
  return Object.hasOwn(STANDING, lead.status) ? STANDING[lead.status] : "A company the scout checked";
}

/**
 * A playbook segment's own test ("C-p…", strategy.is_segment_criterion): it says which play a
 * company belongs to, not whether it fits, so the engine leaves it out of the fit and out of the
 * reasons (deliver._scored), and so do the results.
 */
export function isSegmentTest(criterion: CriterionResult): boolean {
  return typeof criterion.criterion_id === "string" && criterion.criterion_id.startsWith("C-p");
}

/** The criteria the scout could not settle either way from public pages (segment tests aside). */
export function undecided(lead: Lead): CriterionResult[] {
  return items<CriterionResult>(lead.criteria).filter((c) => c.verdict === "undecidable" && !isSegmentTest(c));
}

/**
 * Whether the size is still open: the company's site states no head-count, and no size criterion was
 * settled either (a register or an annual report can settle one and leave the head-count empty).
 */
export function sizeUnconfirmed(lead: Lead): boolean {
  const employees = lead.company.employees;
  if (typeof employees !== "string" || employees.trim()) return false;
  return !items<CriterionResult>(lead.criteria).some((c) => c.criterion_id === "C-size" && (c.verdict === "pass" || c.verdict === "fail"));
}

/** The headline confidence from which a company that fits is called a strong fit. */
const STRONG_FIT = 0.7;

/** The gap the engine gives a company a register puts outside the size asked for (deliver.OUTSIDE_SIZE_BAND). */
const OUTSIDE_SIZE_BAND = "outside_size_band";

/** What keeps a company that fits from being a strong fit whatever its number, as the words say it, or "". */
function caveatOf(lead: Lead): string {
  // a register's word, or the company's own: a failed size is a preference it does not meet, never a small one
  const wrongSize = items<CriterionResult>(lead.criteria).some((c) => c.criterion_id === "C-size" && c.verdict === "fail");
  if (wrongSize || lines(lead.gaps).includes(OUTSIDE_SIZE_BAND)) return "outside your size";
  return undecided(lead).some((c) => c.kind === "hard") ? "not proven" : "";
}

/** The status decides first: a company the scout could not settle can score as high as one that fits. */
export function isStrongFit(lead: Lead): boolean {
  return fits(lead) && (lead.confidence?.headline ?? 0) >= STRONG_FIT && !caveatOf(lead);
}

/**
 * The headline confidence in words, or "" for a company that does not fit, whose standing is said
 * beside the number. The bands are the engine's own routing bars (deliver.py: 0.7 with a fresh
 * signal is "this week", 0.6 is "the right kind of company"), so the words and the route never
 * disagree about the same number.
 */
export function fitWords(lead: Lead): string {
  const value = lead.confidence?.headline;
  if (typeof value !== "number" || !Number.isFinite(value)) return "Fit not scored";
  if (!fits(lead)) return "";
  if (isStrongFit(lead)) return "Strong fit";
  if (value < 0.6) return "Weak fit";
  const caveat = caveatOf(lead);
  return caveat ? `Fits, ${caveat}` : "Good fit";
}

/** The engine's bar for a live signal (deliver.py: the funnel's "With a live signal", the routes). */
const LIVE_SIGNAL = 0.3;

/**
 * The strongest live signal, or null: a verified one before an unverified one of the same strength,
 * then the most recent. `confirmedOnly` leaves out the signals whose page could not be read.
 */
export function strongestSignal(lead: Lead, confirmedOnly = false): Signal | null {
  let best: Signal | null = null;
  for (const signal of items<Signal>(lead.signals)) {
    if (!(signal.strength >= LIVE_SIGNAL) || (confirmedOnly && !signal.verified)) continue;
    if (best === null || outranks(signal, best)) best = signal;
  }
  return best;
}

/**
 * The one reason to get in touch now, or null: the strongest live signal the scout confirmed. It
 * alone takes the highlighter. A signal whose page could not be read is shown struck, never
 * highlighted: yellow and red never mark the same claim (DESIGN.md palette law).
 */
export function reasonToCall(lead: Lead): Signal | null {
  return strongestSignal(lead, true);
}

function outranks(a: Signal, b: Signal): boolean {
  if (a.strength !== b.strength) return a.strength > b.strength;
  if (a.verified !== b.verified) return a.verified;
  return (a.age_days ?? Infinity) < (b.age_days ?? Infinity);
}

/**
 * Why nothing is known of a company's timing, or "" when something is or was looked for. The engine's number
 * is then its default, and "no signal" would be a finding nobody made: the search for its news did not complete
 * (deliver.TIMING_NOT_CHECKED), or there was none, because the scout looks only once a company is settled as a fit.
 */
export function timingUnknown(lead: Lead): string {
  if (strongestSignal(lead)) return "";
  if (lines(lead.gaps).includes("timing_not_checked")) return "Timing was not checked: the search for recent news about them did not complete.";
  return lead.status === "undecidable" ? "Timing was not checked: the scout looks for news only once a company is settled as a fit." : "";
}

// ── what to do ───────────────────────────────────────────────────────────────

const CHECK_SIZE = "Check its size first";
const CHECK_NEWS = "Check recent news first";

/** The engine's routes in the seller's terms (frontend contract, "People-free results"). */
const ROUTE_WORDS: Record<Route, string> = {
  personal_priority: "Work it this week",
  personal_standard: "Work it when there is room",
  sequence_candidate: "Keep warm",
  hold_for_signal: "Watch for a signal",
  skip: "Skip for now",
};

/** Everything `whatToDo` can say, most urgent first: the order of the board's columns. */
export const TO_DO: readonly string[] = [
  ROUTE_WORDS.personal_priority,
  ROUTE_WORDS.personal_standard,
  ROUTE_WORDS.sequence_candidate,
  CHECK_SIZE,
  CHECK_NEWS,
  ROUTE_WORDS.hold_for_signal,
  ROUTE_WORDS.skip,
];

/**
 * What to do with a company, or "" when the engine gave it no route. The engine holds a company for its size, for news
 * that could not be looked for, or for want of a signal (deliver.recommend_route): only the last is one to wait for.
 */
export function whatToDo(lead: Lead): string {
  const route = lead.routing?.route;
  if (typeof route !== "string" || !Object.hasOwn(ROUTE_WORDS, route)) return "";
  if (route === "hold_for_signal" && lines(lead.gaps).includes(OUTSIDE_SIZE_BAND)) return CHECK_SIZE;
  if (route === "hold_for_signal" && timingUnknown(lead)) return CHECK_NEWS;
  return ROUTE_WORDS[route];
}

/**
 * The understanding gate's codes (`result.stop_reason`): the scout stopped after reading the seller's
 * site and searched for nothing, which is never to be told as a search that found nothing.
 */
export type GateStop = "nothing_to_sell" | "consumer_facing";

export const GATE_STOP_WORDS: Record<GateStop, string> = {
  nothing_to_sell: "The scout could not find what this site sells to other businesses, so it stopped before searching.",
  consumer_facing: "This site reads as selling to consumers. The scout looks for business buyers, so it stopped before searching.",
};

export function gateStopOf(result: { stop_reason?: unknown } | null | undefined): GateStop | null {
  const code = result?.stop_reason;
  return code === "nothing_to_sell" || code === "consumer_facing" ? code : null;
}

/**
 * The first role to reach, from the compiled goal: the first persona with a title or a function to
 * name it by. A nameless one is skipped, so the role the sentence names is never dropped from view.
 */
export function roleToReach(goal: GoalSpec | null): BuyingRole | null {
  return items<BuyingRole>(goal?.persona).find((role) => roleName(role) !== "") ?? null;
}

/** A role as a person would say it: its first title, else its function. */
export function roleName(role: BuyingRole | null): string {
  if (!role) return "";
  const title = lines(role.titles)[0];
  return title || (typeof role.function === "string" ? role.function.trim() : "");
}

/**
 * Why a run stopped, in the screen's own words (ledger Rulings 25 and 30): the code and the status
 * are mapped here, and no sentence the engine wrote is shown — those were written for a key holder.
 */
export function stoppedSentence(run: Pick<PublicRun, "status" | "error_help" | "model" | "result"> | null): string {
  const code = run?.error_help?.code ?? "";
  if (code === "site_unreadable")
    return "We couldn't read that website, so there was nothing to search from. Check the address, and that the site opens in an ordinary browser without a login. A site that refuses automated readers is reported as blocked, not worked around.";
  // "kept below" only when there is something below: a scout stopped early has no companies to keep
  const kept = run?.result?.leads.length || run?.result?.rejected.length ? " What it had found is kept below." : "";
  if (code === "interrupted" || run?.status === "interrupted") return `The scout was restarted before it finished.${kept}`;
  if (code === "time_limit") {
    // no seller model: the time went on the seller's own website, so nothing was searched and nothing was found
    if (!run?.model) return "This scout ran past its time limit before it had finished reading that website, so nothing was searched.";
    return kept ? `This scout ran past its time limit and was stopped.${kept}` : "This scout ran past its time limit and was stopped before it had a company to show.";
  }
  if (run?.status === "cancelled") return `This scout was stopped before it finished.${kept}`;
  return "The scout stopped on a problem on our side.";
}
