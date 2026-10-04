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
    label: "VP Sales / CRO",
    department: "Commercial & Revenue",
    desc: "Speed to lead, conversion rate, timing signals",
  },
  {
    id: "cs_revops",
    label: "Head of CS / RevOps",
    department: "Customer Operations",
    desc: "Retention, time-to-value, pipeline hygiene",
  },
  {
    id: "engineering_cto",
    label: "CTO / VP Engineering",
    department: "Engineering & Infra",
    desc: "Architecture coexistence, developer overhead, zero lock-in",
  },
  {
    id: "operations_coo",
    label: "VP Operations / COO",
    department: "Executive & Compliance",
    desc: "Cross-border regulatory filings, audit trail, operational scale",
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

export function generatePersonaOpener(lead: Lead, personaId: TargetPersonaRole): PersonaOpener {
  const comp = lead.company?.name || "Company";
  const hook = lead.approach?.angle || lead.signals?.[0]?.summary || `your expansion at ${comp}`;
  const def = PERSONA_DEFINITIONS.find((p) => p.id === personaId) || PERSONA_DEFINITIONS[0];

  let subject = "";
  let body = "";

  switch (personaId) {
    case "sales_cro":
      subject = `Question on ${comp}'s commercial timing around ${hook.slice(0, 30)}`;
      body = `Hi — reaching out to the commercial lead at ${comp}.

Noticed from public records that ${hook}.

Usually when this happens, commercial teams are looking to cut down the cycle from discovery to deal. We help teams prioritize verified outbound triggers without relying on stale bought contact lists.

Open to a brief 10-minute exchange on how you're steering this?`;
      break;

    case "cs_revops":
      subject = `RevOps telemetry & verified account data for ${comp}`;
      body = `Hi — reaching out to RevOps at ${comp}.

Saw that ${comp} is scaling: ${hook}.

We built Phiuto so revenue operations don't waste 40% of their reps' time scrubbing duplicate registrations and hallucinated contacts. Every account delivered includes verified registry provenance.

Worth a brief look at your current outbound data hygiene?`;
      break;

    case "engineering_cto":
      subject = `Architecture & verified feeds at ${comp}`;
      body = `Hi — contacting the engineering leadership at ${comp}.

Noticed your public tech footprints regarding ${hook}.

Rather than another black-box SaaS asking for admin credentials, Phiuto operates strictly on public ledger data and verified HTTP traces with clean REST/CSV exports. Zero lock-in.

Open to an engineer-to-engineer review of the telemetry?`;
      break;

    case "operations_coo":
      subject = `Operational provenance & Nordic register verification at ${comp}`;
      body = `Hi — reaching out to operations at ${comp}.

Reviewing ${comp}'s verified filings: ${hook}.

Our engine cross-references national company registries (Bolagsverket, Brønnøysund, CVR) to ensure all partner and target intelligence is 100% verified before outreach commences.

Open to a brief conversation on automating your account verification?`;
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
