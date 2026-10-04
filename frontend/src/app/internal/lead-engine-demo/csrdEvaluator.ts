/**
 * csrdEvaluator.ts
 *
 * Statutory evaluation engine for European Corporate Sustainability
 * Reporting Directive (EU Directive 2022/2464 - CSRD) Scope 3 mandates
 * and green cloud telemetry carbon efficiency indexing.
 *
 * Pure TypeScript, zero external dependencies.
 */

import type { CsrdAssessment, CsrdScope } from "./types/continuous";

export interface CompanyFinancialCriteria {
  readonly employeeCount: number;
  readonly netTurnoverEur: number;
  readonly balanceSheetTotalEur: number;
  readonly isPubliclyListed: boolean;
  readonly cloudHostingRegion?: string;
}

/**
 * Evaluates whether an enterprise meets the statutory CSRD threshold.
 *
 * Statutory Criteria (Article 1 of Directive (EU) 2022/2464):
 * An entity is considered a "Large Enterprise" if it exceeds at least 2 of the 3 criteria:
 * 1. Balance sheet total: > €25,000,000 (updated from €20M per Delegated Directive 2023/2775)
 * 2. Net turnover: > €50,000,000 (updated from €40M)
 * 3. Average number of employees during financial year: > 250
 */
export function evaluateCsrdScope(criteria: CompanyFinancialCriteria): CsrdScope {
  const employees = nonNegative(criteria.employeeCount);
  const turnover = nonNegative(criteria.netTurnoverEur);
  const balance = nonNegative(criteria.balanceSheetTotalEur);

  // Phase 1: Large public-interest entities (>500 employees already under NFRD)
  if (criteria.isPubliclyListed && employees > 500) {
    return "Scope_Phase_1_Mandatory";
  }

  let criteriaCount = 0;
  if (balance > 25_000_000) criteriaCount++;
  if (turnover > 50_000_000) criteriaCount++;
  if (employees > 250) criteriaCount++;

  if (criteriaCount >= 2) {
    return "Scope_Phase_2_Large_Enterprise";
  }

  if (criteria.isPubliclyListed && employees >= 10) {
    return "Scope_Phase_3_Listed_SME";
  }

  return "Out_Of_Scope";
}

function nonNegative(value: number): number {
  if (!Number.isFinite(value) || value < 0) return 0;
  return value;
}

const GREEN_REGION_TOKENS = new Set([
  "eu-north-1",
  "stockholm",
  "finland",
  "helsinki",
]);

function regionIsGreen(region: string): boolean {
  const tokens = region.toLowerCase().split(/[^a-z0-9-]+/).filter(Boolean);
  if (tokens.includes("not")) return false;
  return tokens.some((token) => GREEN_REGION_TOKENS.has(token));
}

/**
 * Synthesizes an authoritative ESG & Green Telemetry Assessment for a lead.
 */
export function assessCompanySustainability(
  criteria: CompanyFinancialCriteria,
  companyName?: string
): CsrdAssessment {
  const scope = evaluateCsrdScope(criteria);
  const employees = nonNegative(criteria.employeeCount);
  const region = criteria.cloudHostingRegion?.trim() || "";
  const isGreen = region.length > 0 && regionIsGreen(region);

  let deadline: string | null = null;
  let standard: "ESRS_E1_Climate" | "Exempt_Small" = "Exempt_Small";

  switch (scope) {
    case "Scope_Phase_1_Mandatory":
      deadline = "FY2025 Reporting (Filing in 2026)";
      standard = "ESRS_E1_Climate";
      break;
    case "Scope_Phase_2_Large_Enterprise":
      deadline = "FY2026 Reporting (Mandatory Scope 3 value-chain audit in 2027)";
      standard = "ESRS_E1_Climate";
      break;
    case "Scope_Phase_3_Listed_SME":
      deadline = "FY2027 Reporting (Proportional standard in 2028)";
      standard = "ESRS_E1_Climate";
      break;
    case "Out_Of_Scope":
      deadline = null;
      standard = "Exempt_Small";
      break;
    default: {
      const unreachable: never = scope;
      deadline = null;
      standard = "Exempt_Small";
      void unreachable;
      break;
    }
  }

  const estimatedAvoidedTonnes = Number(((employees * 12 * 0.045) / 10).toFixed(1));

  const prefix = companyName ? `${companyName}: ` : "";
  const location = region || "unknown";
  const emissionsWedge =
    scope === "Out_Of_Scope"
      ? `${prefix}Outside the size tests above. No carbon figure is filed from headcount alone.`
      : `${prefix}Estimate only, not a filing: about ${estimatedAvoidedTonnes} tonnes if headcount is used as a stand-in. Hosting region: ${location}.`;

  return {
    scope,
    statutoryFilingDeadline: deadline,
    primaryReportingStandard: standard,
    greenHostingRegion: isGreen,
    datacenterLocation: location,
    cloudEmissionsWedge: emissionsWedge,
    estimatedAnnualCarbonTonnesAvoided: estimatedAvoidedTonnes,
  };
}
