/**
 * crmAdapters.ts
 *
 * Payload transformers mapping Phiuto lead intelligence records into native
 * CRM schemas (Attio v2 API, HubSpot CRM v3 Timeline Events, Salesforce).
 *
 * Pure TypeScript, zero external dependencies.
 */

import type { Lead } from "./data";
import type { CrmAdapterType, WebhookOutboundEvent } from "./types/continuous";

/**
 * Builds the canonical WebhookOutboundEvent from a qualified Lead.
 */
export function buildWebhookEvent(
  lead: Lead,
  eventType: "lead.qualified" | "lead.signal_escalated" | "lead.disqualified" = "lead.qualified"
): WebhookOutboundEvent {
  const orgNr = lead.resources?.registryOrgNr?.trim() || "";
  const now = new Date().toISOString();
  const decayStatus = lead.timingWindow?.decayStatus || "cooling";
  const idempotencyKey = `idemp_${eventType}_${orgNr || lead.id}_${decayStatus}_${lead.score}`;

  const citations: { claim: string; sourceUrl: string }[] = [];
  if (orgNr && lead.resources?.registryUrl) {
    const where = lead.city ? ` (${lead.city})` : "";
    citations.push({
      claim: `Registry id ${orgNr}${where}.`,
      sourceUrl: lead.resources.registryUrl,
    });
  }
  if (lead.timingWindow?.triggerMilestone && lead.resources?.careersUrl) {
    citations.push({
      claim: lead.timingWindow.triggerMilestone,
      sourceUrl: lead.resources.careersUrl,
    });
  }

  return {
    specVersion: "1.0",
    eventId: `evt_${lead.id}_${Date.now()}`,
    timestamp: now,
    eventType,
    idempotencyKey,
    payload: {
      account: {
        orgNr,
        companyName: lead.company,
        domain: lead.domain,
        fitScore: lead.score,
        decayStatus,
      },
      displacement: {
        incumbent: lead.displacementPlaybook?.incumbentVendor || "",
        friction: lead.displacementPlaybook?.frictionLevel ?? "",
        wedge: lead.displacementPlaybook?.wedgeStrategy || "",
      },
      buyingCommittee: (lead.buyingCommittee || []).map((m) => ({
        role: m.roleCategory,
        title: m.title,
        kpi: m.coreKpi,
        objection: m.primaryObjection,
        counterNarrative: m.counterNarrative,
      })),
      citations,
    },
  };
}

/**
 * Transforms an outbound event into Attio Records v2 format.
 */
export function formatAttioPayload(event: WebhookOutboundEvent): Record<string, unknown> {
  const p = event.payload;
  return {
    data: {
      values: {
        name: [{ value: p.account.companyName }],
        domain: [{ value: p.account.domain }],
        registration_number: [{ value: p.account.orgNr }],
        phiuto_fit_score: [{ value: p.account.fitScore }],
        phiuto_decay_status: [{ value: p.account.decayStatus }],
        displacement_incumbent: [{ value: p.displacement.incumbent }],
        displacement_friction: [{ value: p.displacement.friction }],
        displacement_wedge: [{ value: p.displacement.wedge }],
        buying_committee_roles: p.buyingCommittee.map((c) => ({
          target_role: c.role,
          job_title: c.title,
          kpi: c.kpi,
        })),
        source_citations: p.citations.map((c) => ({
          claim: c.claim,
          url: c.sourceUrl,
        })),
      },
    },
  };
}

/**
 * Transforms an outbound event into HubSpot Company & Timeline Event format.
 */
export function formatHubSpotPayload(event: WebhookOutboundEvent): Record<string, unknown> {
  const p = event.payload;
  return {
    properties: {
      name: p.account.companyName,
      domain: p.account.domain,
      organization_number: p.account.orgNr,
      phiuto_fit_score: String(p.account.fitScore),
      phiuto_timing_decay: p.account.decayStatus,
      incumbent_technology: p.displacement.incumbent,
      displacement_strategy: p.displacement.wedge,
    },
    timelineEvent: {
      eventTemplateId: "phiuto_market_signal",
      extraData: {
        header: `Phiuto Signal: ${p.account.companyName} (${p.account.fitScore}% Fit)`,
        summary: `Qualified via official Nordic registry data. Incumbent: ${p.displacement.incumbent}. Timing status: ${p.account.decayStatus}.`,
        citations: p.citations.map((c) => c.claim).join(" | "),
      },
    },
  };
}

/**
 * Transforms an outbound event into Salesforce SObject payload format.
 */
export function formatSalesforcePayload(event: WebhookOutboundEvent): Record<string, unknown> {
  const p = event.payload;
  return {
    Company: p.account.companyName,
    Website: p.account.domain
      ? p.account.domain.startsWith("http://") || p.account.domain.startsWith("https://")
        ? p.account.domain
        : `https://${p.account.domain}`
      : "",
    Registration_Number__c: p.account.orgNr,
    Phiuto_Fit_Score__c: p.account.fitScore,
    Decay_Status__c: p.account.decayStatus,
    Incumbent_Solution__c: p.displacement.incumbent,
    Displacement_Wedge__c: p.displacement.wedge,
    Description: `Buying Committee:\n${p.buyingCommittee
      .map((c) => `• ${c.role} (${c.title}): ${c.counterNarrative}`)
      .join("\n")}`,
  };
}

/**
 * Transforms an event according to the requested adapter target.
 */
export function adaptPayload(
  event: WebhookOutboundEvent,
  adapter: CrmAdapterType
): Record<string, unknown> {
  switch (adapter) {
    case "attio":
      return formatAttioPayload(event);
    case "hubspot":
      return formatHubSpotPayload(event);
    case "salesforce":
      return formatSalesforcePayload(event);
    case "generic_webhook":
      return { ...event };
    default: {
      const unreachable: never = adapter;
      return unreachable;
    }
  }
}
