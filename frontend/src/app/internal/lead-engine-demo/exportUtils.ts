/**
 * exportUtils.ts
 *
 * Pure data transformation and serialization utilities for lead intelligence
 * export formats (RFC 4180 CSV, Markdown CRM briefing, JSON payload).
 *
 * Decoupled from React / DOM rendering for testability and portability.
 */

import type { Lead } from "./data";

/**
 * Escapes a cell value according to RFC 4180:
 * Encloses the field in double quotes if it contains commas, double quotes,
 * or line breaks, and escapes double quotes by doubling them ("").
 */
export function escapeCsvCell(val: unknown): string {
  if (val === null || val === undefined) return "";
  let str = String(val);
  // CSV Formula Injection mitigation (OWASP): neutralize characters that spreadsheet engines interpret as formulas
  if (/^[\t\r\n ]*[=+\-@\t\r]/.test(str)) {
    str = `'${str}`;
  }
  if (str.includes(",") || str.includes('"') || str.includes("\n") || str.includes("\r")) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

/**
 * Serializes a list of qualified leads to an RFC 4180 compliant CSV string.
 */
export function generateLeadsCsv(leads: readonly Lead[]): string {
  const headers = [
    "ID",
    "Company",
    "Domain",
    "Fit Score",
    "Urgency",
    "Stage",
    "Employees",
    "City",
    "Decision Maker",
    "Decision Maker Title",
    "Decision Maker Email",
    "Composite Intent Score",
    "Composite Intent Tier",
    "Deliverability Score",
    "Bounce Risk",
    "Warm Path Count",
    "Swarm Touches",
    "Timing Window",
    "Decay Status",
    "Days Remaining",
    "Trigger Milestone",
    "Incumbent Vendor",
    "Displacement Friction",
    "Baseline APM Spend EUR",
    "Projected Savings EUR",
    "Payback Weeks",
    "Primary Signal Claim",
    "Primary Signal Source",
    "Opener Pull Line",
    "Official Registry Number",
    "Registry URL",
  ];

  const rows = leads.map((l) => [
    l.id,
    l.company,
    l.domain,
    l.score,
    l.urgency,
    l.stage,
    l.employees,
    l.city,
    l.contactName,
    l.contactRole,
    l.contactResources?.email ?? "",
    l.compositeIntent?.score ?? "",
    l.compositeIntent?.tier ?? "",
    l.deliverability?.bounceRiskCategory === "Unverified" ? "not-checked" : (l.deliverability?.deliverabilityScore ?? "not-checked"),
    l.deliverability?.bounceRiskCategory ?? "Unverified",
    l.warmPath?.length ?? 0,
    l.swarmCadence?.totalTouches ?? 0,
    l.timingWindow ? `${l.timingWindow.daysRemaining}d (${l.timingWindow.decayStatus})` : "",
    l.timingWindow?.decayStatus ?? "",
    l.timingWindow?.daysRemaining ?? "",
    l.timingWindow?.triggerMilestone ?? "",
    l.displacementPlaybook?.incumbentVendor ?? "",
    l.displacementPlaybook?.frictionLevel ?? "",
    l.economicImpact?.baselineAnnualApmSpendEur ?? 0,
    l.economicImpact?.projectedSavingsEur ?? 0,
    l.economicImpact?.paybackPeriodWeeks ?? 0,
    l.deal,
    l.dealBasis,
    l.opener,
    l.resources.registryOrgNr,
    l.resources.registryUrl,
  ]);

  const lines = [
    headers.map(escapeCsvCell).join(","),
    ...rows.map((row) => row.map(escapeCsvCell).join(",")),
  ];

  return lines.join("\r\n");
}

/**
 * Formats a single lead into an executive Markdown briefing dossier for
 * CRM insertion, Slack channel sharing, or AE meeting preparation.
 */
export function formatMarkdownDossier(lead: Lead): string {
  return `# Account Intelligence Dossier: ${lead.company} (${lead.domain})
**Generated**: 9 Sep 2026 | **Fit Score**: ${lead.score}/100 | **Urgency**: ${lead.urgency}
**Official Registry**: ${lead.resources.registryName} (${lead.resources.registryOrgNr}) - [View Registry](${lead.resources.registryUrl})

---

## 1. Timing Window & Urgency Decay
* **Active Window**: ${lead.timingWindow?.decayStatus ?? "active"} (${lead.timingWindow?.daysRemaining ?? 30} days remaining)
* **Decay Status**: ${(lead.timingWindow?.decayStatus ?? "active").toUpperCase()} (Confidence Retention: ${Math.round((lead.timingWindow?.confidenceRetention ?? 0.85) * 100)}%)
* **Trigger Milestone**: ${lead.timingWindow?.triggerMilestone ?? "Public Expansion Filing"}

---

## 2. Multi-Threaded Stakeholder Map
${(lead.buyingCommittee ?? [])
  .map(
    (m) => `### ${m.roleCategory.replace("_", " ").toUpperCase()}: ${m.name}
* **Title**: ${m.title}
* **Direct Channel**: [${m.directEmail ?? ""}](${m.directEmail ? `mailto:${m.directEmail}` : ""}) ${m.phone ? `| Tel: ${m.phone}` : ""}
* **Core KPI**: ${m.coreKpi}
* **Hook Angle**: ${m.personaHook}
* **Expected Objection**: ${m.primaryObjection}
* **Winning Counter-Narrative**: ${m.counterNarrative}`
  )
  .join("\n\n")}

---

## 3. Incumbent Displacement & Coexistence Wedge
* **Incumbent Vendor**: ${lead.displacementPlaybook?.incumbentVendor ?? "In-House"}
* **Renewal Horizon**: ${lead.displacementPlaybook?.estimatedRenewalQuarter ?? "Q4"}
* **Displacement Friction**: ${(lead.displacementPlaybook?.frictionLevel ?? "medium").toUpperCase()}
* **Vulnerability Angle**: ${lead.displacementPlaybook?.contractVulnerability ?? "Telemetry cost spikes"}
* **Coexistence Wedge**: ${lead.displacementPlaybook?.wedgeStrategy ?? "Sidecar agent"}
* **Technical Payoff**: ${lead.displacementPlaybook?.technicalPayoff ?? "Zero instrumentation overhead"}

---

## 4. Economic Impact & Financial ROI
* **Baseline Telemetry Spend**: €${(lead.economicImpact?.baselineAnnualApmSpendEur ?? 0).toLocaleString()}/yr
* **Projected Annual Savings**: €${(lead.economicImpact?.projectedSavingsEur ?? 0).toLocaleString()}/yr (${lead.economicImpact?.projectedSavingsPercent ?? 0}% net reduction)
* **Payback Horizon**: ${lead.economicImpact?.paybackPeriodWeeks ?? 0} weeks
* **Scale Context**: ${lead.economicImpact?.engineeringHeadcount ?? 0} engineers, ~${lead.economicImpact?.estimatedMicroserviceCount ?? 0} microservices

---

## 5. Multi-Signal Composite Intent & Deliverability
* **Composite Intent**: ${lead.compositeIntent ? `${lead.compositeIntent.score}/100 (${lead.compositeIntent.tier})` : "not scored"}
* **Primary Trigger**: ${lead.compositeIntent?.primaryTrigger ?? ""}
* **Confidence Retention**: ${lead.compositeIntent ? `${Math.round(lead.compositeIntent.confidenceRetention * 100)}%` : ""}
* **Deliverability**: ${lead.deliverability?.bounceRiskCategory ?? "Unverified"}
* **Email domain**: ${lead.deliverability?.mxDomain || lead.domain}

---

## 6. 2nd-Degree Warm Paths (${lead.warmPath?.length ?? 0} Connections)
${(lead.warmPath ?? [])
  .map(
    (w) => `* **${w.vector.toUpperCase()}**: ${w.connectorName} (${w.connectorTitle}, ${w.connectorCompany}) ➔ ${w.targetPersonaName} (${w.targetPersonaTitle}) [${w.strengthScore}% warmth]
  * *Context*: ${w.sharedContext}
  * *Intro Draft*: "${w.introTemplate}"`
  )
  .join("\n\n")}

---

## 7. 7-Day Swarm Cadence (${lead.swarmCadence?.totalTouches ?? 5} Touches)
* **Orchestration**: ${lead.swarmCadence?.orchestrationSummary ?? "Choreographed sequence"}
${(lead.swarmCadence?.steps ?? [])
  .map(
    (s) => `* **Day ${s.dayOffset}** [${s.channel}]: ${s.targetName} (${s.targetRoleId.toUpperCase()}) — *${s.subjectOrHeadline}* (CTA: ${s.callToAction})`
  )
  .join("\n")}

---

## 8. Tailored Approach & Opener
> "${lead.opener}"

**Battlecard Narrative**:
${lead.approach.map((a) => `- ${a}`).join("\n")}
`;
}
