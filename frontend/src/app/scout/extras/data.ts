import type { CompetitorView, Evidence, Signal } from "../types";
import { arr, count, countryCodes, hostOf, record, str } from "./read";
import type {
  CorporateGroup,
  DnsStack,
  HiringView,
  LeadExtras,
  MarketContextLine,
  MarketSizeFact,
  ModerationFact,
  NewsroomFact,
  RunExtras,
  SiteFacts,
  SiteTimelineEvent,
  SiteVendor,
} from "./types";

/**
 * Reading the extras off a lead and a result without waiting for `../types.ts` to declare them.
 * Both readers never throw and never return `undefined`: an absent or malformed field is `null` or
 * `[]`, so a panel's props are always an object-or-null and a list.
 */

/** The extras a lead carries: `hiring`, `dns`, `site`, `site_timeline`, `newsroom`, `stack` and `company.group`. */
export function leadExtras(lead: unknown): LeadExtras {
  const l = record<Record<string, unknown>>(lead) ?? {};
  const company = record<Record<string, unknown>>(l.company);
  return {
    hiring: record<HiringView>(l.hiring),
    dns: record<DnsStack>(l.dns),
    site: record<SiteFacts>(l.site),
    timeline: siteTimelineOf(l.site_timeline),
    newsroom: record<NewsroomFact>(l.newsroom),
    group: record<CorporateGroup>(company?.group),
    pageVendors: arr<SiteVendor>(l.stack),
  };
}

/**
 * What a result carries besides the leads: the market study (`market_size`, `market_context`, and what
 * says how far it reaches: `market_omitted`, `market_context_for`, `market_scout`) and the content
 * check's tally (`moderation`, present only when more than 0 lines were held back).
 */
export function runExtras(result: unknown): RunExtras {
  const r = record<Record<string, unknown>>(result) ?? {};
  return {
    marketSize: arr<MarketSizeFact>(r.market_size),
    marketContext: arr<MarketContextLine>(r.market_context),
    marketOmitted: countryCodes(r.market_omitted),
    marketContextFor: countryCodes(r.market_context_for),
    marketScout: str(r.market_scout, 400),
    moderationWithheld: withheldOf(r.moderation),
  };
}

/** How many lines the automatic content check held back: a whole number above 0, else 0. Also reads a bare `{ withheld }`. */
export function withheldOf(value: unknown): number {
  const n = count(record<ModerationFact>(value)?.withheld);
  return n !== null && n > 0 ? n : 0;
}

/** The site's dated events, from the bare list the lead proposes or the `{ events }` object the module's own JSON shows. */
export function siteTimelineOf(value: unknown): SiteTimelineEvent[] {
  if (Array.isArray(value)) return arr<SiteTimelineEvent>(value);
  return arr<SiteTimelineEvent>(record<{ events?: unknown }>(value)?.events);
}

/**
 * Phiuto's fixed newsroom sentences all read "… by the company on 2026-09-17 (their newsroom on
 * Mynewsdesk)." (newsroom.py `_SUMMARY`): a signal that reads so came from the company's own
 * newsroom, and only such a signal is a newsroom event. Matched on the fixed template, never on the
 * headline.
 */
const NEWSROOM_SUMMARY = /\bby the company on \d{4}-\d{2}-\d{2} \(/;

/** The signals that are the company's own newsroom events, in the order given. */
export function newsroomSignalsOf(signals: unknown): Signal[] {
  return arr<Signal>(signals).filter((s) => NEWSROOM_SUMMARY.test(str(s.summary, 400)));
}

/**
 * The competitor views a DNS record made or strengthened (the engine merges a DNS hit into the view of
 * the same vendor, and lifts its basis to "DNS record (SPF include)" or "(MX)"). A view is one of
 * these when its basis says so or one of its evidence pages is Google's DNS answer.
 */
export function dnsHitsOf(views: unknown): CompetitorView[] {
  return arr<CompetitorView>(views).filter(
    (v) => /^DNS record/i.test(str(v.basis, 120)) || arr<Evidence>(v.evidence).some((e) => hostOf(e.url) === "dns.google"),
  );
}
