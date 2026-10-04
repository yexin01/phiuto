/**
 * continuous.ts
 *
 * Core data contracts for continuous signal monitoring, bi-directional CRM
 * webhooks, Nordic enterprise group hierarchies (Koncernstruktur), and
 * European CSRD Scope 3 sustainability compliance.
 *
 * Strict immutability, zero external dependencies, pure TypeScript.
 */

export type SignalSource = "bolagsverket" | "platsbanken" | "technographic" | "web_notice";
export type DecayStatus = "fresh" | "active" | "cooling";
export type CsrdScope =
  | "Scope_Phase_1_Mandatory"
  | "Scope_Phase_2_Large_Enterprise"
  | "Scope_Phase_3_Listed_SME"
  | "Out_Of_Scope";
export type EntityRoleInGroup = "Moderbolag" | "Dotterbolag" | "Intressebolag" | "Standalone";
export type NordicCountryCode = "SE" | "FI" | "DK" | "NO";

/** A verified corporate entity in an enterprise ownership tree. */
export interface CorporateGroupNode {
  readonly orgNr: string;
  readonly name: string;
  readonly country: NordicCountryCode;
  readonly role: EntityRoleInGroup;
  readonly parentOrgNr: string | null;
  readonly ownershipPercent: number | null;
  readonly annualTurnoverEur: number;
  readonly employeeCount: number;
  readonly isCsrdSubject: boolean;
}

/** CSRD & Green Telemetry ESG Assessment. */
export interface CsrdAssessment {
  readonly scope: CsrdScope;
  readonly statutoryFilingDeadline: string | null;
  readonly primaryReportingStandard: "ESRS_E1_Climate" | "Exempt_Small";
  readonly greenHostingRegion: boolean;
  readonly datacenterLocation: string;
  readonly cloudEmissionsWedge: string;
  readonly estimatedAnnualCarbonTonnesAvoided: number;
}

/** A detected delta event in corporate status, hiring, or technographics. */
export interface SignalDelta {
  readonly id: string;
  readonly accountOrgNr: string;
  readonly timestamp: string;
  readonly source: SignalSource;
  readonly title: string;
  readonly previousValue: string | null;
  readonly newValue: string;
  readonly confidence: number;
  readonly verbatimQuote: string;
  readonly sourceUrl: string;
  readonly hash: string;
}

/** An account under continuous watchlist monitoring. */
export interface WatchlistAccount {
  readonly orgNr: string;
  readonly companyName: string;
  readonly domain: string;
  readonly addedAt: string;
  readonly checkCadence: "daily" | "weekly";
  readonly lastEvaluatedAt: string;
  readonly currentUrgencyScore: number; // 0.0 - 1.0
  readonly decayStatus: DecayStatus;
  readonly signalsCount: number;
  readonly isDisplaced: boolean;
  readonly deltas: readonly SignalDelta[];
}

/** Supported CRM Adapter targets. */
export type CrmAdapterType = "attio" | "hubspot" | "salesforce" | "generic_webhook";

/** Configuration for Webhook / CRM writeback. */
export interface WebhookConfig {
  readonly enabled: boolean;
  readonly url: string;
  readonly secretKey: string;
  readonly adapterType: CrmAdapterType;
  readonly maxRetries: number;
}

/** Status record for a webhook dispatch attempt. */
export interface WebhookDeliveryAttempt {
  readonly id: string;
  readonly timestamp: string;
  readonly eventId: string;
  readonly idempotencyKey: string;
  readonly targetUrl: string;
  readonly adapterType: CrmAdapterType;
  readonly statusCode: number | null;
  readonly success: boolean;
  readonly latencyMs: number;
  readonly error?: string | undefined;
}

/** Standardized Webhook Outbound Event payload. */
export interface WebhookOutboundEvent {
  readonly specVersion: "1.0";
  readonly eventId: string;
  readonly timestamp: string;
  readonly eventType: "lead.qualified" | "lead.signal_escalated" | "lead.disqualified";
  readonly idempotencyKey: string;
  readonly payload: {
    readonly account: {
      readonly orgNr: string;
      readonly companyName: string;
      readonly domain: string;
      readonly fitScore: number;
      readonly decayStatus: DecayStatus;
      readonly groupHierarchy?: readonly CorporateGroupNode[] | undefined;
      readonly csrdAssessment?: CsrdAssessment | undefined;
    };
    readonly displacement: {
      readonly incumbent: string;
      readonly friction: "" | "low" | "medium" | "high";
      readonly wedge: string;
    };
    readonly buyingCommittee: readonly {
      readonly role: string;
      readonly title: string;
      readonly kpi: string;
      readonly objection: string;
      readonly counterNarrative: string;
    }[];
    readonly citations: readonly {
      readonly claim: string;
      readonly sourceUrl: string;
    }[];
  };
}
