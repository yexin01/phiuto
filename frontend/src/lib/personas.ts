export type PersonaId = "sales_cro" | "cs_revops" | "engineering_cto" | "founder_ceo";

export interface PersonaLens {
  id: PersonaId;
  roleTitle: string;
  department: string;
  strategicMetric: string;
  headlineClaim: string;
  corePainSolved: string;
  proofBadgeText: string;
  highlightedTarget: string;
  sampleCitation: string;
}

export const PERSONA_LENSES: readonly PersonaLens[] = [
  {
    id: "sales_cro",
    roleTitle: "VP Sales / CRO",
    department: "Commercial & Revenue",
    strategicMetric: "3.4x Discovery Conversion",
    headlineClaim: "Never pitch a cold bought list again.",
    corePainSolved:
      "Reps waste 65% of outbound hours calling dead switchboards and gatekeepers. Every lead delivered carries a verified public timing trigger and active executive role.",
    proofBadgeText: "Verified Expansion Filing · Bolagsverket",
    highlightedTarget: "Nordlys Energi AB",
    sampleCitation: "Bolagsverket Registration #556703-1234 · Capital expansion active",
  },
  {
    id: "cs_revops",
    roleTitle: "Head of RevOps",
    department: "Revenue Operations",
    strategicMetric: "100% CRM Data Cleanliness",
    headlineClaim: "Eliminate phantom contacts and pipeline duplicate rot.",
    corePainSolved:
      "Dirty data destroys territory trust. Phiuto matches national registries directly, guaranteeing 100% genuine legal entities and eliminating manual research.",
    proofBadgeText: "Official Entity Status · Bolagsverket Active",
    highlightedTarget: "Hallsta Verkstad AB",
    sampleCitation: "Official Nordic Business Register · Status: Active Ongoing Concern",
  },
  {
    id: "engineering_cto",
    roleTitle: "CTO / VP Engineering",
    department: "Engineering & Architecture",
    strategicMetric: "Zero Data Scraping Lock-in",
    headlineClaim: "Honest HTTP crawlers, zero credential scraping.",
    corePainSolved:
      "Unlike black-box SaaS vendors requiring full Google Workspace or CRM admin tokens, Phiuto operates purely on public records, RFC-compliant HTTP traces, and public filings.",
    proofBadgeText: "200 OK · ETag & TLS Provenance",
    highlightedTarget: "Krone Retail Solutions",
    sampleCitation: "HTTP 200 OK · RFC 9110 ETag Verified · TLS 1.3 Audit Certificate",
  },
  {
    id: "founder_ceo",
    roleTitle: "Founder / CEO",
    department: "Executive Strategy",
    strategicMetric: "22h Saved per Rep / Week",
    headlineClaim: "Turn outbound into an autonomous, verified engine.",
    corePainSolved:
      "Scale your revenue engine without hiring armies of SDRs to manually browse LinkedIn. Focus senior sellers exclusively on warm, verified buying signals.",
    proofBadgeText: "Verified Decision Committee",
    highlightedTarget: "Aura Biopharma Nordic",
    sampleCitation: "Public Executive Board Records · C-Suite Appointments Verified",
  },
] as const;

export function getPersonaById(id: PersonaId): PersonaLens {
  return PERSONA_LENSES.find((p) => p.id === id) ?? PERSONA_LENSES[0];
}
