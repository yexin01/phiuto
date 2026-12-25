import type { BuyingRole, GoalSpec, Lead, PublicRun, Signal } from "./types";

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

/** The headline confidence from which a company is called a strong fit, in the words and in the filter. */
export const STRONG_FIT = 0.7;

/**
 * The headline confidence in words. The bands are the engine's own routing bars (deliver.py:
 * 0.7 with a fresh signal is "this week", 0.6 is "the right kind of company"), so the words and the
 * route never disagree about the same number.
 */
export function fitWords(value: number): string {
  if (!Number.isFinite(value)) return "Fit not scored";
  if (value >= STRONG_FIT) return "Strong fit";
  if (value >= 0.6) return "Good fit";
  return "Weak fit";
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
