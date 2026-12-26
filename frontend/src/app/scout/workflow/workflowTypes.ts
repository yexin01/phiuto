import type { Lead } from "../types";

export type LeadDisposition = "starred" | "to_contact" | "contacted" | "disqualified";

export interface LeadFilterCriteria {
  searchQuery: string;
  strongFitOnly: boolean;
  hasTimingTriggersOnly: boolean;
  hasPhoneRouteOnly: boolean;
  disposition: LeadDisposition | "all";
}

export interface FilterResult {
  leads: Lead[];
  totalBeforeFilter: number;
  totalAfterFilter: number;
  matchRatio: number; // 0.0 to 1.0
}

export type TargetPersonaRole = "sales_cro" | "cs_revops" | "engineering_cto" | "operations_coo";
