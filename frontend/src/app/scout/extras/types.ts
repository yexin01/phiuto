/**
 * The public facts of the scout's extras, hand-mirrored from the backend modules' own serialisers
 * (field names exactly): `marketsize.SegmentSize.to_dict` / `ContextLine.to_dict`, `ats.HiringFacts`,
 * `dnsfacts.DnsFacts.to_public`, `timeline.TimelineEvent`, `newsroom` (`NewsroomFact`),
 * `sitefacts.SiteFacts`, `gleif.GroupResult.fact` and `moderation` (`extras.public_moderation`). Each
 * shape is the JSON in the matching `.superpowers/sdd/2026-09-28-phiuto-v1-public-scout/extras/INTEGRATION-*.md`;
 * where a module note and the facade differ, `INTEGRATION-extras.md` section 11 is the source of truth
 * (the facade's own contract test compares this file's top-level keys with what `extras.public_*` sends).
 *
 * What is absent is absent on purpose, exactly as in `../types.ts`:
 * - Money (ledger Ruling 20): no extra carries a cost field and none is declared. A price a company
 *   shows on its own site (`sitefacts` currencies) is company data, not Phiuto's spend.
 * - People (ledger Ruling 15): every module drops person-shaped fields at its source, so there is no
 *   author, recruiter, officer, contact address or profile link here. `same_as`, `vat_id`, `duns`,
 *   `lei_code`, `iso6523` and `wikidata` are declared as the wire has them but no component renders them
 *   (the facade sends `same_as` as `[]` and drops the four identifiers).
 *
 * These are NOT on `Lead`, `Company` or `RunResult` in `../types.ts` yet: phiuto-7d's X1 adds them
 * (see `LeadWire`, `CompanyWire` and `RunResultWire` at the foot of this file, which say exactly
 * where each one lives on the wire; `RunResultWire` lives here, so no result type outside this
 * directory is needed). Until then `leadExtras()` / `runExtras()` (data.ts) read them off a lead or a
 * result without a type change and hand back normalised, never-throwing values.
 *
 * The wire is untrusted at the edges: every string below is read through `str()` / `arr()` /
 * `num()` (shared.tsx) before it is rendered, so a field that is missing or the wrong kind is
 * dropped, never shown as "undefined".
 */

// ── market size (marketsize.py) ──────────────────────────────────────────────

/** Norway counts establishments (sites), Sweden and Eurostat enterprises: never one read as the other. */
export type MarketUnit = "enterprises" | "establishments";

/** One size class the segment count was added up from. `upper` null: open-ended ("500+"). */
export type MarketBand = { code: string; lower: number; upper: number | null; count: number; employees: number | null };

/** How many units official statistics count in one country, one NACE division and one size band. */
export type MarketSizeFact = {
  /** ISO 3166-1 alpha-2. */
  country: string;
  /** NACE Rev. 2 division, "62". */
  nace: string;
  /** From Phiuto's own table, never from the publisher's response. */
  nace_label: string;
  /** "10-49 employees", "10+ persons employed", "all sizes". */
  size_band: string;
  min_employees: number;
  max_employees: number | null;
  count: number;
  unit: MarketUnit;
  /** Persons employed in those units, where the dataset has the measure. */
  employees: number | null;
  /** "e" estimated, "p" provisional, on the persons-employed cells behind `employees`. */
  employee_flags: string[];
  year: number;
  /** "TAB5166", "07091", "sbs_sc_ovw". */
  dataset: string;
  /** "Statistics Sweden (SCB)", "Statistics Norway (SSB)", "Eurostat". */
  publisher: string;
  /** A public page a visitor can open. */
  source_url: string;
  /** The facade drops it from the public view (`source_url` is the link): never sent, never read. */
  data_url?: string;
  licence: string;
  /** The credit line the licence asks for, next to the figure. */
  attribution: string;
  /** The dataset's own "updated" date, YYYY-MM-DD, or "". */
  updated: string;
  /** NACE Rev. 2.1 moved some classes in or out of this division. */
  approximate: boolean;
  /** What the dataset counts, in one fixed sentence. */
  population: string;
  /** The publisher designates the table official statistics (SCB TAB5166 does not). */
  official: boolean;
  bands: MarketBand[];
  /** "b" break in series, "e" estimated, "p" provisional. */
  flags: string[];
  /** The module's own sentence, from the fields above. The panel composes its own from the fields instead. */
  text: string;
  enterprises?: number | null;
  establishments?: number | null;
};

/** One sourced why-now sentence about a MARKET: a national or sector figure, never about a company. */
export type MarketContextLine = {
  /** A fixed template filled from the fields below. */
  text: string;
  value: number;
  unit: string;
  dataset: string;
  year: number;
  source_url: string;
  indicator: string;
  country: string;
  /** Which population the figure describes: shown beside the line. */
  scope: string;
  updated: string;
  data_url?: string;
  licence: string;
  attribution: string;
  flags: string[];
};

// ── hiring by team (ats.py) ──────────────────────────────────────────────────

/** `department` "" is filed under no department (or a name the screen withheld). */
export type DepartmentHiring = { department: string; n: number; newest: string };

export type MatchingPosting = { title: string; department: string; date: string; url: string };

/**
 * `ats.HiringFacts.to_dict()`; the model is named `HiringView` in models.py. `n_open`, `n_matching` and
 * every department count are POSTINGS, not distinct roles: a job listed once per region is several.
 */
export type HiringView = {
  /** greenhouse | lever | ashby | workable | recruitee | teamtailor | personio | smartrecruiters */
  vendor: string;
  vendor_label: string;
  board_url: string;
  /** false: only the board is known (detect-only vendor, failed read, budget spent). Never a count then. */
  postings_read: boolean;
  n_open: number | null;
  /** The board may list more than `n_open` (a cap, Lever's page, the parse deadline): show "n+". */
  n_open_at_least: boolean;
  n_matching: number;
  /** Not every posting was screened: `n_matching` is a floor, and 0 says nothing. */
  n_matching_at_least: boolean;
  titles_withheld: number;
  by_department: DepartmentHiring[];
  locations: string[];
  matching: MatchingPosting[];
  /** YYYY-MM-DD or "". */
  newest: string;
  fetched_at: string;
  /** Phiuto's own sentence; the panel composes its own from `vendor_label`, `only_linked` and `fetched_at`. */
  basis: string;
  /**
   * Nothing but a link on their own site ties this board to them (its token does not name the company
   * and the board states none). Then it is "a job board their site links (not confirmed as theirs)",
   * never "their job board", and the facts read from it are not checked against anything of theirs.
   */
  only_linked: boolean;
};

// ── what they run (dnsfacts.py, techdetect.py) ───────────────────────────────

export type DnsBasis = "MX" | "SPF include" | "TXT verification";

/** A vendor named in the company's own DNS records. `record_hint` is the rule table's host, never record text. */
export type DnsVendor = {
  vendor: string;
  category: string;
  basis: DnsBasis;
  record_hint: string;
  /** vendor-doc: the vendor documents the record; observed: seen in live DNS only. */
  mapping: "vendor-doc" | "observed";
  /** Google's DNS answer for the name: opens the full public answer, so it is linked only on a finding. */
  source_url: string;
};

/** `dnsfacts.DnsFacts.to_public()`. No `competitor_hits`: they are merged into `Lead.competitor_view`. */
export type DnsStack = {
  domain: string;
  checked_at: string;
  /** Everything was read whole. ONLY then may a page say something is absent. */
  complete: boolean;
  email_provider: DnsVendor | null;
  vendors: DnsVendor[];
  /** The SPF record was not read to its end (the lookup limit). */
  spf_truncated: boolean;
};

/**
 * A vendor the company's own pages load, from `techdetect.Detection` (C2's `Lead.stack`). NOT on the
 * wire yet: the shape mirrors the backend dataclass, so treat every field as optional.
 */
export type SiteVendor = {
  vendor: string;
  category: string;
  /** script_host | generator | script_path | link_host */
  kind?: string;
  /** What was seen, in words: "script from js.hs-scripts.com". */
  basis?: string;
  /** The page it was seen on. */
  url?: string;
};

// ── company timeline (timeline.py, newsroom.py) ──────────────────────────────

/** `timeline.TimelineEvent`; the proposed model is `SiteTimelineEvent`. */
export type SiteTimelineEvent = {
  /** YYYY-MM-DD. A last-modified date or a first-capture date, never "the day it went up". */
  date: string;
  page_class: string;
  /** market | pricing | integrations | … */
  kind: string;
  /** Phiuto's READING of a locale directory ("/de/" gives DE): never "they entered Germany". */
  market: string;
  /** Phiuto's own words: "Norwegian section", "pricing page". */
  label: string;
  /** The evidence: the page, or the archive capture. */
  url: string;
  page_url: string;
  source: "sitemap" | "archive";
  basis: string;
  /** What the date is and is not: small print. */
  detail: string;
  is_new: boolean;
  pages: number;
  age_days: number | null;
  observed_at: string;
};

/** The company's own newsroom as this run read it: company-level and visitor-safe. */
export type NewsroomFact = {
  /** The newsroom page: the company's own site or its Mynewsdesk room. "" when withheld. */
  url: string;
  host: "own_site" | "mynewsdesk";
  format: "rss" | "atom" | "rdf" | "html";
  items_read: number;
  events_kept: number;
  /** YYYY-MM-DD of the newest item that could have been a signal. */
  latest: string;
  checked_at: string;
  /** One of four fixed sentences. */
  basis: string;
};

// ── what their site says (sitefacts.py) ──────────────────────────────────────

export type SiteBasis =
  | "hreflang"
  | "html_lang"
  | "og_locale"
  | "tld"
  | "jsonld_price_currency"
  | "jsonld_offer"
  | "price_on_page"
  | "pricing_page";

export type FactEvidence = { url: string; basis: SiteBasis; value: string; detail: string; fetched_at: string };

/**
 * A market (ISO 3166-1 alpha-2) or a language (ISO 639-1) the site declares. In `SiteFacts.markets`
 * every entry has `hreflang` (a language version of the site) in `bases`; an entry of `page_locales`
 * never does. Its `tld` basis (evidence value ".se") is a country read off the domain name itself.
 */
export type LocaleFact = { code: string; bases: SiteBasis[]; evidence: FactEvidence[] };

/** `code` may be "" when a public net withheld it: hide such a currency. */
export type CurrencyFact = { code: string; count: number; on_pricing_page: boolean; bases: SiteBasis[]; evidence: FactEvidence[] };

export type MotionKind = "self_serve" | "sales_led";
export type Motion = MotionKind | "mixed" | "unknown";

/** `phrase` is Phiuto's own table phrase, never the button text on the page. */
export type MotionEvidence = { kind: MotionKind; phrase: string; lang: string; url: string };

export type Headcount = { value: number | null; min: number | null; max: number | null; label: "self_declared" };

/** The Wikidata item a site points at: unverified (it can be the founder's, a person). Never printed. */
export type WikidataRef = { qid: string; label: string };

/** What the site says about itself (schema.org markup): never a register, never a check. */
export type OrgDecl = {
  name: string;
  legal_name: string;
  url: string;
  same_as: string[];
  /** Absent or null when the site names none. Not printed. */
  wikidata?: WikidataRef | null;
  founding_date: string;
  number_of_employees: Headcount | null;
  country: string;
  locality: string;
  vat_id?: string;
  lei_code?: string;
  duns?: string;
  iso6523?: string;
  schema_types: string[];
  source_url: string;
  fetched_at: string;
  label: "site_says";
};

export type SiteFacts = {
  company_domain: string;
  pages_read: number;
  pages_ignored: number;
  org: OrgDecl | null;
  /** Markets the site has a language version for (hreflang): every entry is "declared". */
  markets: LocaleFact[];
  /** Markets named ONLY by the page's own language tags or by the domain's country code: weak, often a default. */
  page_locales: LocaleFact[];
  languages: LocaleFact[];
  currencies: CurrencyFact[];
  motion: Motion;
  motion_evidence: MotionEvidence[];
  /** true: amounts on a pricing page or an offer in markup; false: a pricing page was read and shows none; null: not checked. */
  has_public_pricing: boolean | null;
  pricing_url: string;
  pricing_page_read: boolean;
  pricing_evidence: FactEvidence[];
  basis: string;
};

// ── corporate group (gleif.py) ───────────────────────────────────────────────

export type GroupParent = {
  relation: "ultimate";
  /** "" when the record's name was withheld: the record is then not linked either. */
  lei: string;
  /** "" when withheld by the name net. */
  name: string;
  /** ISO 3166-1 alpha-2, the legal address. */
  country: string;
  /** ISSUED | LAPSED | PENDING_* */
  lei_status: string;
  /** FULLY_CORROBORATED | PARTIALLY_CORROBORATED | ENTITY_SUPPLIED_ONLY | "" */
  corroboration: string;
  record_url: string;
};

/** `gleif.GroupResult.fact()`; `Company.group`. `parent_known` false means UNKNOWN, never "has no parent". */
export type CorporateGroup = {
  source: "GLEIF";
  licence: string;
  lei: string;
  legal_name: string;
  lei_status: string;
  record_url: string;
  group_key: string;
  parent_known: boolean;
  parent: GroupParent | null;
  /** "site": the organisation number was read off the company's own website (self-declared). */
  number_source?: "register" | "site";
  basis: string;
  coverage: string;
  /** Sister companies merged into this lead at delivery. */
  merged: number;
};

// ── where they live on the wire ──────────────────────────────────────────────

/** Intersect into `Lead`: `export type Lead = { … } & LeadWire`. Every key may be absent (extra off, or nothing found). */
export type LeadWire = {
  hiring?: HiringView | null;
  dns?: DnsStack | null;
  /** `Lead.site`: the whole `SiteFacts`. */
  site?: SiteFacts | null;
  /** `Lead.site_timeline`: a bare list (timeline's JSON example wraps it as `{ events }`; both are read). */
  site_timeline?: SiteTimelineEvent[] | { events: SiteTimelineEvent[] };
  newsroom?: NewsroomFact | null;
  /** C2's page detections, when they land; also read from `stack`. */
  stack?: SiteVendor[];
};

/** Intersect into `Company`. */
export type CompanyWire = { group?: CorporateGroup | null };

/** `RunResult.moderation`, as the visitor sees it: only how many lines were held back, and only when more than 0. */
export type ModerationFact = { withheld: number };

/**
 * Intersect into `RunResult`: `extras.public_market(...)` and `extras.public_moderation(...)` spread into
 * the result. Both lists are per target market, in the order asked. Every key may be absent.
 */
export type RunResultWire = {
  market_size?: MarketSizeFact[];
  market_context?: MarketContextLine[];
  /** ISO codes asked for and NOT counted (past five markets, or outside the statistics): "not shown: IS". */
  market_omitted?: string[];
  /** The markets that were asked for why-now figures: "why-now figures for: SE, NO". */
  market_context_for?: string[];
  /** ONE run-wide sentence about the scout's own work, worded by the backend: shown verbatim, once, under the card. "" when withheld. */
  market_scout?: string;
  /** Only when more than 0 lines were held back by the automatic content check. */
  moderation?: ModerationFact | null;
};

/** What `leadExtras()` hands back: normalised, so a panel gets an object or null, a list or []. */
export type LeadExtras = {
  hiring: HiringView | null;
  dns: DnsStack | null;
  site: SiteFacts | null;
  timeline: SiteTimelineEvent[];
  newsroom: NewsroomFact | null;
  group: CorporateGroup | null;
  pageVendors: SiteVendor[];
};

export type RunExtras = {
  marketSize: MarketSizeFact[];
  marketContext: MarketContextLine[];
  /** ISO 3166-1 alpha-2 codes, upper case. */
  marketOmitted: string[];
  marketContextFor: string[];
  /** "" when there is none (absent, or withheld by the name net). */
  marketScout: string;
  /** How many lines the content check held back: a whole number, 0 when none or absent. */
  moderationWithheld: number;
};
