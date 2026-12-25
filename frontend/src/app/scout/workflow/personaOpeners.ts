import type { BuyingRole, GoalSpec, Lead } from "../types";
import { items, lines, reasonToCall, roleName } from "../words.ts";
import type { PersonaOpener, TargetPersonaRole } from "./workflowTypes";

export const PERSONA_DEFINITIONS: {
  id: TargetPersonaRole;
  label: string;
  department: string;
  desc: string;
}[] = [
  {
    id: "sales_cro",
    label: "Head of sales",
    department: "Sales and revenue",
    desc: "Timing, conversion, how fast a lead is followed up",
  },
  {
    id: "cs_revops",
    label: "Head of customer success or revenue operations",
    department: "Customer operations",
    desc: "Retention, time to value, clean account data",
  },
  {
    id: "engineering_cto",
    label: "Head of engineering",
    department: "Engineering",
    desc: "How it fits the existing stack, developer time",
  },
  {
    id: "operations_coo",
    label: "Head of operations",
    department: "Operations and compliance",
    desc: "Regulatory filings, audit trail, scale",
  },
];

export const PERSONA_PROFILES: Record<TargetPersonaRole, (typeof PERSONA_DEFINITIONS)[number]> = {
  sales_cro: PERSONA_DEFINITIONS[0],
  cs_revops: PERSONA_DEFINITIONS[1],
  engineering_cto: PERSONA_DEFINITIONS[2],
  operations_coo: PERSONA_DEFINITIONS[3],
};

export function getAvailablePersonas() {
  return PERSONA_DEFINITIONS;
}

/**
 * The one line that says what was seen, for an opening message: the confirmed reason to call, as the
 * scout read it, else a bracketed prompt for the seller to fill. A signal the scout could not confirm
 * and the scout's pitch angle are never put here: neither is something seen in a source.
 */
export function openerObservation(lead: Lead): string {
  const comp = lead.company?.name || "the company";
  const summary = reasonToCall(lead)?.summary?.trim();
  return summary ? `I saw this in public sources: ${summary.replace(/[.\s]+$/, "")}.` : `[Something specific you saw about ${comp}.]`;
}

/** Who an opening message is written to: the label on its chip, the words after "writing to", the subject. */
export type OpenerRole = { id: string; label: string; addressee: string; topic: string };

/** The four roles offered when the run's goal names none. */
const GENERIC_ROLES: Record<TargetPersonaRole, { addressee: string; topic: string }> = {
  sales_cro: { addressee: "the head of sales", topic: "a question about timing" },
  cs_revops: { addressee: "customer success or revenue operations", topic: "a question about your customer data" },
  engineering_cto: { addressee: "engineering leadership", topic: "a question about your stack" },
  operations_coo: { addressee: "operations", topic: "a question about operations" },
};

/** The roles a message can be written to: the run's own, so it matches the role to reach shown everywhere. */
export function openerRoles(goal: GoalSpec | null): OpenerRole[] {
  const own = new Map<string, OpenerRole>();
  for (const role of items<BuyingRole>(goal?.persona)) {
    const label = roleName(role);
    if (!label || own.has(label)) continue;
    const titled = lines(role.titles).length > 0;
    own.set(label, { id: label, label, addressee: titled ? `the ${label}` : `whoever leads ${label}`, topic: "a question" });
  }
  if (own.size) return [...own.values()].slice(0, 4);
  return PERSONA_DEFINITIONS.map((p) => ({ id: p.id, label: p.label, ...GENERIC_ROLES[p.id] }));
}

/**
 * The one opening message. Written for the seller to send: it says only what the public record says
 * about the company; the line about the seller's own offer is theirs to write (the scout does not put
 * numbers or claims about any product in it). No person is named.
 */
export function openingMessage(lead: Lead, role: Pick<OpenerRole, "addressee" | "topic">): { subject: string; body: string } {
  const comp = lead.company?.name || "Company";
  const close = "[One line on what you sell and why it matters here.]\n\nWould a short call this week make sense?";
  return {
    subject: `${comp}: ${role.topic}`,
    body: `Hi, I'm writing to ${role.addressee} at ${comp}.\n\n${openerObservation(lead)}\n\n${close}`,
  };
}

export function generatePersonaOpener(lead: Lead, personaId: TargetPersonaRole): PersonaOpener {
  const def = PERSONA_DEFINITIONS.find((p) => p.id === personaId) || PERSONA_DEFINITIONS[0];
  const { subject, body } = openingMessage(lead, GENERIC_ROLES[def.id]);
  return {
    personaId,
    personaLabel: def.label,
    department: def.department,
    emailSubject: subject,
    openerBody: body,
  };
}
