/**
 * The scout's extras, as panels: one presentational component per extra, the readers that take the
 * facts off a lead or a result, the one fixed line for the content check (`HeldBackNote`), and the
 * wire types. See
 * `.superpowers/sdd/2026-09-28-phiuto-v1-public-scout/extras/INTEGRATION-frontend.md` for where each
 * panel goes and which API field feeds which prop.
 *
 * No `"use client"` here on purpose, and none needed: these are mounted from the run screen's client
 * tree (Results, LeadDossier), and they call ui.tsx's client helpers, so never render one from a
 * server component.
 */

export { CompanyFacts } from "./CompanyFacts";
export { CompanyTimeline } from "./CompanyTimeline";
export { GroupNote } from "./GroupNote";
export { HiringByTeam } from "./HiringByTeam";
export { MarketSize } from "./MarketSize";
export { StackFacts } from "./StackFacts";
export { StackSummary } from "./StackSummary";

export { dnsHitsOf, leadExtras, newsroomSignalsOf, runExtras, siteTimelineOf, withheldOf } from "./data";
export { HELD_BACK, HeldBackNote, NOT_USED, type HeadingLevel, type PanelProps } from "./shared";

export type {
  CompanyWire,
  CorporateGroup,
  CurrencyFact,
  DepartmentHiring,
  DnsBasis,
  DnsStack,
  DnsVendor,
  FactEvidence,
  GroupParent,
  Headcount,
  HiringView,
  LeadExtras,
  LeadWire,
  LocaleFact,
  MarketBand,
  MarketContextLine,
  MarketSizeFact,
  MarketUnit,
  MatchingPosting,
  ModerationFact,
  Motion,
  MotionEvidence,
  MotionKind,
  NewsroomFact,
  OrgDecl,
  RunExtras,
  RunResultWire,
  SiteBasis,
  SiteFacts,
  SiteTimelineEvent,
  SiteVendor,
  WikidataRef,
} from "./types";
