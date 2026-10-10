import type { BuyingRole, GoalSpec } from "./types";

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

/**
 * The headline confidence in words. The bands are the engine's own routing bars (deliver.py:
 * 0.7 with a fresh signal is "this week", 0.6 is "the right kind of company"), so the words and the
 * route never disagree about the same number.
 */
export function fitWords(value: number): string {
  if (!Number.isFinite(value)) return "Fit not scored";
  if (value >= 0.7) return "Strong fit";
  if (value >= 0.6) return "Good fit";
  return "Weak fit";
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
