import type { Lead } from "../types";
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
 * The one line that says what was seen, for an opening message: the company's first signal, as the
 * scout read it, else a bracketed prompt for the seller to fill. The scout's pitch angle is never put here: it is
 * the seller's angle, not something seen in a source.
 */
export function openerObservation(lead: Lead): string {
  const comp = lead.company?.name || "the company";
  const signal = lead.signals?.find((s) => typeof s.summary === "string" && s.summary.trim() !== "");
  return signal ? `I saw this in public sources: ${signal.summary.trim().replace(/[.\s]+$/, "")}.` : `[Something specific you saw about ${comp}.]`;
}

export function generatePersonaOpener(lead: Lead, personaId: TargetPersonaRole): PersonaOpener {
  const comp = lead.company?.name || "Company";
  const seen = openerObservation(lead);
  const def = PERSONA_DEFINITIONS.find((p) => p.id === personaId) || PERSONA_DEFINITIONS[0];

  let subject = "";
  let body = "";

  // Written for the seller to send. It says only what the public record says about the company; the line about
  // the seller's own offer is theirs to write (the scout does not put numbers or claims about any product in it).
  const close = "[One line on what you sell and why it matters here.]\n\nWould a short call this week make sense?";

  switch (personaId) {
    case "sales_cro":
      subject = `${comp}: a question about timing`;
      body = `Hi, I'm writing to the head of sales at ${comp}.\n\n${seen}\n\n${close}`;
      break;

    case "cs_revops":
      subject = `${comp}: a question about your customer data`;
      body = `Hi, I'm writing to customer success or revenue operations at ${comp}.\n\n${seen}\n\n${close}`;
      break;

    case "engineering_cto":
      subject = `${comp}: a question about your stack`;
      body = `Hi, I'm writing to engineering leadership at ${comp}.\n\n${seen}\n\n${close}`;
      break;

    case "operations_coo":
      subject = `${comp}: a question about operations`;
      body = `Hi, I'm writing to operations at ${comp}.\n\n${seen}\n\n${close}`;
      break;
  }

  return {
    personaId,
    personaLabel: def.label,
    department: def.department,
    emailSubject: subject,
    openerBody: body,
  };
}
