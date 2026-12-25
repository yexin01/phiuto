/**
 * The public scout's data contract, hand-mirrored from `backend/phiuto/models.py` and
 * `strategy.py` (field names exactly), as the engine serves it in `PHIUTO_MODE=public`.
 *
 * What the public view removes is ABSENT here by design, not by omission, so a component cannot
 * render a field the type does not have:
 * - Money (ledger Ruling 20): the public view drops an exact set of money keys at any depth —
 *   `Lead.cost_eur`, `RunResult.costs` and `total_cost_eur`, `Rung.est_cost_eur`,
 *   `PlanPreview.est_cost_eur`, `GtmStrategy.cost_eur`, `RunOptions.budget_eur` — and none is
 *   declared. The visitor sees counts, never euros.
 * - People (Ruling 15): a public scout collects companies and the ROLE to reach, never a person.
 *   `Lead.person`, `Lead.buying_group`, `Approach.opener`, profile links and personal contact
 *   routes are not declared; neither is the person-identification dial, which is "not collected".
 *
 * Free text the ENGINE writes about itself is another matter: several of those sentences were
 * written for a key holder and name the model provider, the budget or a euro amount. Every such
 * field below is marked "ENGINE TEXT"; `publicRun()` (scoutReducer.ts) passes each through
 * `visitorText()` when a snapshot arrives, so the state components read is already clean.
 */

import { RETENTION_DAYS } from "./live";

// ── lanes and stages ─────────────────────────────────────────────────────────

/** Where a search, a hit or a fetch came from (ledger Ruling 8). */
export type Lane =
  | "website"
  | "registers"
  | "job_ads"
  | "web_search"
  | "news"
  | "linkedin"
  | "reddit"
  | "tech"
  | "filings"
  | "hackernews"
  | "visibility"
  | "statistics"
  | "archive";

/** Display order: the seller's own site first, then open data, then the open web. */
export const LANES: readonly Lane[] = [
  "website",
  "registers",
  "statistics",
  "job_ads",
  "web_search",
  "news",
  "linkedin",
  "reddit",
  "hackernews",
  "visibility",
  "tech",
  "filings",
  "archive",
];

/** "website" covers the seller's own site AND the companies' sites: both are pages we read. */
export const LANE_LABEL: Record<Lane, string> = {
  website: "Websites",
  registers: "Registers",
  job_ads: "Job ads",
  web_search: "Web search",
  news: "News",
  linkedin: "LinkedIn",
  reddit: "Reddit",
  tech: "Tech stack",
  filings: "Filings",
  hackernews: "Hacker News",
  visibility: "AI answers",
  statistics: "Public statistics",
  archive: "Web archive",
};

export function isLane(value: unknown): value is Lane {
  return typeof value === "string" && (LANES as readonly string[]).includes(value);
}

/**
 * The lanes that read company data (ledger Ruling 22): a register's entry, a job ad, a detected
 * technology, a company's own pages. The public view serves their snippets, and the ticker shows
 * the domain of the company their lines are about as plain data (Ruling 64). The other lanes read
 * other people's words.
 */
export const COMPANY_DATA_LANES: ReadonlySet<Lane> = new Set<Lane>(["registers", "job_ads", "tech", "website"]);

/**
 * The lanes whose results are records a lookup read straight from its source (a register's entry, a
 * job ad, a detected technology, a filing), never a web search's results: no search seam files a row
 * in them (the free and the paid search file theirs under the study's lane, and none runs inside
 * these), so a result row the sources feed counts in one of them is a record.
 */
export const LOOKUP_LANES: ReadonlySet<Lane> = new Set<Lane>(["registers", "job_ads", "tech", "filings", "statistics", "archive"]);

/**
 * The engines of the scout's two web-search tiers: the only engines a `search` event names
 * (`context.py`). A study on one of them read search results its own `search` events counted.
 */
export const WEB_SEARCH_ENGINES: ReadonlySet<string> = new Set(["searxng", "provider_search"]);

/** The engine's four real stages (`engine.py`) — no invented agents. */
export type StageId = "understand" | "plan" | "find" | "deliver";

export const STAGES: readonly { id: StageId; label: string }[] = [
  { id: "understand", label: "Reading your site" },
  { id: "plan", label: "Planning the search" },
  { id: "find", label: "Scouting companies" },
  { id: "deliver", label: "Writing it up" },
];

export function isStage(value: unknown): value is StageId {
  return value === "understand" || value === "plan" || value === "find" || value === "deliver";
}

// ── the handle (ledger Ruling 16, revised) ───────────────────────────────────

/**
 * A scout's share token: 128 random bits as 32 lowercase hex, the only credential a public run has
 * for reading. The engine's own run id never leaves the server. Branded, so a string that was not
 * checked cannot be passed where a token is expected.
 */
export type ScoutId = string & { readonly __brand: "ScoutId" };

export const SCOUT_ID = /^[a-f0-9]{32}$/;

export function isScoutId(value: unknown): value is ScoutId {
  return typeof value === "string" && SCOUT_ID.test(value);
}

/**
 * `POST /api/public/runs` → 201. `delete_token` is a second, separate credential of the same
 * shape, returned once: it stays in the browser that started the scout (engineClient.ts).
 */
export type StartedRun = { id: ScoutId; delete_token: string };

export const SCOUT_PATH = "/scout";

/**
 * The share link — the only way back to a run: no account, no cookie. The token rides in the
 * FRAGMENT, which a browser never sends to a server, never puts in a Referer header and never
 * writes to an access log; it must never travel in a query string.
 */
export function scoutRunHref(id: ScoutId): string {
  return `${SCOUT_PATH}/run#${id}`;
}

/**
 * Said wherever the delete control is not offered (frontend contract, Addenda 3 and 4): only the
 * browser holding the delete token can delete, and the engine deletes every scout after its
 * retention period anyway. The days come from configuration (`live.ts`), never from this file.
 */
export const DELETION_NOTE = `A scout can be deleted only from the browser that started it; it is removed automatically after ${
  RETENTION_DAYS === 1 ? "1 day" : `${RETENTION_DAYS} days`
}.`;

// ── locked vocabularies (identity/02, models.py) ─────────────────────────────

export type FieldStatus = "stated" | "inferred" | "unknown";
/** A fitting company in a public scout is `company_only` — "a company that fits", never a failure. */
export type LeadStatus = "qualifying" | "unreachable" | "company_only" | "disqualified" | "undecidable";
export type Verdict = "pass" | "fail" | "undecidable";
export type SignalType =
  | "hiring_relevant_role"
  | "regulatory_obligation"
  | "funding"
  | "leadership_change"
  | "expansion"
  | "product_launch"
  | "news_mention"
  | "competitor_footprint";
/** What "not for" may say (`backend/phiuto/scoutbrief.py`: each code becomes a fixed sentence in the engine). */
export type NotFor = "public_sector" | "non_profit" | "consultancies" | "resellers" | "consumer_businesses";
export type SizeBand = "1-9" | "10-49" | "50-249" | "250+";
export type LeadCount = 3 | 5 | 10;
export type PublicBrief = {
  /** Up to five places, comma separated, in the engine's own names (the engine refuses any it does not know). */
  market?: string;
  offer?: string;
  personas?: string[];
  signals?: SignalType[];
  /** Up to 20 companies to leave out, each a bare domain. */
  exclude?: string[];
  not_for?: NotFor[];
  size_band?: SizeBand;
  /** A target; the engine never aims above its operator's own count. */
  n_leads?: LeadCount;
};

/** The owner's mark on one company of their scout (`api/bodies.PublicFeedbackBody`); "clear" takes it back. */
export type MarkKind = "good_fit" | "bad_fit";
export type NotFitReason = "wrong_sector" | "too_small" | "too_big" | "wrong_geo" | "competitor" | "already_customer" | "other";
export type LeadMarkState = { mark: MarkKind; reason: NotFitReason | "" };
export type BriefField = { value: string; status: FieldStatus };
export type BriefReadback = {
  version: 1;
  offer: BriefField;
  market: BriefField;
  personas: BriefField[];
  signals: BriefField[];
  unknowns: string[];
  plan_summary: string;
  /** Present only for what the visitor chose; `n_leads` is the target the scout will really use. */
  exclude?: string[];
  not_for?: NotFor[];
  size_band?: SizeBand;
  n_leads?: number;
};
export type Relation = "decision_maker" | "influencer" | "blocker" | "sponsor" | "other";
export type Route = "personal_priority" | "personal_standard" | "sequence_candidate" | "hold_for_signal" | "skip";
export type SourceKind =
  | "seller_site"
  | "company_site"
  | "press"
  | "job_post"
  | "directory"
  | "search_hit"
  | "register"
  | "other"
  | "seller_document"
  | "seller_document_transcript"
  | "market_page"
  | "seller_edit"
  // a licensed people-data provider's report of a person: provider-reported, never read from a page (docs/adr/0013)
  | "broker"
  // LinkedIn company pages read from search results (plan workstream E) — never fetched
  | "search";
export type RejectReason =
  | "failed_hard_criterion"
  | "excluded_by_seller"
  | "person_not_publicly_identifiable"
  | "unresolvable_entity"
  | "not_attempted"
  | "duplicate";
export type Termination =
  | "goal_satisfied"
  | "diminishing_returns"
  | "budget_ceiling"
  | "wall_clock_ceiling"
  | "unattainable_within_constraints"
  | "cancelled"
  | "error";

// ── evidence ─────────────────────────────────────────────────────────────────

export type Evidence = {
  url: string;
  quote: string;
  grounded: boolean;
  fetched_at: string;
  source_kind: SourceKind;
  independence_group: string;
};

// ── loop 1: the seller ───────────────────────────────────────────────────────

export type ModelField = { value: string; status: FieldStatus; evidence: Evidence[] };
export type ValueProp = { claim: string; proof: string; status: FieldStatus; evidence: Evidence[] };
/** A role, never a person: a function and the titles it goes by. */
export type BuyingRole = { function: string; relation: Relation; titles: string[]; status: FieldStatus };
export type Competitor = { name: string; angle: string; status: FieldStatus };
export type Icp = {
  sectors: string[];
  size_min: number | null;
  size_max: number | null;
  geographies: string[];
  company_types: string[];
  status: FieldStatus;
};

export type ProductModel = {
  seller_name: string;
  seller_domain: string;
  seller_country: string;
  language: string;
  offer: ModelField;
  category: ModelField;
  value_props: ValueProp[];
  qualifying_attributes: ModelField[];
  disqualifiers: ModelField[];
  icp: Icp;
  /**
   * Roles, but the public view drops every key named `buying_group` at any depth (the name it
   * shares with `Lead.buying_group`), so expect it absent: the role to reach is `GoalSpec.persona`.
   */
  buying_group?: BuyingRole[];
  competitors: Competitor[];
  timing_signals: ModelField[];
  price_band: ModelField | null;
  named_customers: string[];
  tone: string;
  pages_read: string[];
  gaps_flagged: string[];
};

export type Criterion = { id: string; text: string; kind: "hard" | "soft"; test_hint: string; status: FieldStatus };

export type GoalSpec = {
  statement: string;
  n_leads: number;
  geographies: string[];
  criteria: Criterion[];
  /** The role to reach, first one first: "The role to reach: Head of sustainability". */
  persona: BuyingRole[];
  exclusions: string[];
  competitors: string[];
  signal_focus: string[];
  capacity_per_week: number;
  language: string;
  target_list: string[];
  assumptions: string[];
};

// ── the plan (est_cost_eur dropped) ──────────────────────────────────────────

export type Rung = {
  id: string;
  title: string;
  /** ENGINE TEXT — may name its own spend: through `visitorText` (done by `publicRun`). */
  purpose: string;
  capabilities: string[];
  /** ENGINE TEXT — names the provider ("web search (OpenAI), localised…", plan.py/discover.py). */
  sources: string[];
  est_minutes: number;
};

export type PlanPreview = {
  sampled: number;
  usable_site: number;
  people_page: number;
  est_universe: number;
  est_qualifying: number;
  est_company_only: number;
  est_minutes: number;
  /** ENGINE TEXT. */
  binding_constraint: string;
  /** ENGINE TEXT — ends "…for roughly €x.xx." (plan.py). */
  narrative: string;
};

/**
 * `personal_data` is deliberately not declared: it is the key holder's disclosure ("…sent to your
 * OpenAI account…", plan.py), and the public view drops it. The entry page links the operator's
 * privacy notice instead.
 */
export type Plan = {
  archetypes: string[];
  /** ENGINE TEXT. */
  sentence: string;
  rungs: Rung[];
  /** ENGINE TEXT. */
  wont_attempt: string[];
  /** ENGINE TEXT — "budget ceiling", "wall-clock ceiling" (plan.py). */
  stop_conditions: string[];
  seed_queries: string[];
  preview: PlanPreview | null;
};

// ── the go-to-market playbook (strategy.py GtmStrategy; cost_eur dropped) ────

export type AlternativeKind = "competitor" | "status_quo" | "in_house" | "adjacent_tool";
export type Archetype = "AR1" | "AR2" | "AR3" | "AR4" | "AR5";
export type RecipeSourceType =
  | "open_web"
  | "association_list"
  | "exhibitor_list"
  | "award_list"
  | "competitor_customers"
  | "job_posts"
  | "press"
  | "lookalike";

export type Claim = { text: string; status: FieldStatus; evidence: Evidence[] };
export type SegmentCriterion = {
  id: string;
  text: string;
  kind: "hard" | "soft";
  test_hint: string;
  status: FieldStatus;
  evidence: Evidence[];
};
export type SegmentRole = BuyingRole & { evidence: Evidence[] };
export type Trigger = {
  signal_type: SignalType;
  description: string;
  where_observable: string;
  status: FieldStatus;
  evidence: Evidence[];
};
export type Alternative = {
  name: string;
  kind: AlternativeKind;
  angle: string;
  status: FieldStatus;
  evidence: Evidence[];
};
export type Message = { pillar: string; proof: string; status: FieldStatus; evidence: Evidence[] };
export type SearchRecipe = {
  id: string;
  archetype: Archetype;
  source_type: RecipeSourceType;
  query: string;
  qualify_with: string[];
  rationale: string;
  source_url: string;
  verified: boolean;
  origin: "baseline" | "research";
};

export type Segment = {
  id: string;
  name: string;
  rationale: string;
  status: FieldStatus;
  evidence: Evidence[];
  tier_rule: string;
  sectors: string[];
  seed_customers: string[];
  criteria: SegmentCriterion[];
  disqualifiers: Claim[];
  /** Roles; dropped by the public view with every other `buying_group` key (see ProductModel). */
  buying_group?: SegmentRole[];
  triggers: Trigger[];
  alternatives: Alternative[];
  messaging: Message[];
  recipes: SearchRecipe[];
  evidence_count: number;
  order_facts: string[];
};

export type Assumption = { text: string; falsifier: string; status: FieldStatus };
/** `cost_of_default` is a sentence about the seller, not money: the public view keeps it (Ruling 20). */
export type OpenQuestion = { question: string; default: string; cost_of_default: string };
export type PlanStep = { day: 30 | 60 | 90; segment_id: string; action: string; target: string; basis: string };

/** The go-to-market playbook the run searched from. */
export type GtmStrategy = {
  version: number;
  mode: "full" | "lite";
  created_at: string;
  content_key: string;
  summary: string;
  segments: Segment[];
  assumptions: Assumption[];
  open_questions: OpenQuestion[];
  plan_30_60_90: PlanStep[];
  /** ENGINE TEXT — what code refused or could not settle, in the engine's words. */
  flags: string[];
  sources_read: string[];
  skipped: string[];
};

// ── loop 2: what was found (money and people dropped) ────────────────────────

export type Company = {
  id: string;
  name: string;
  domain: string;
  website: string;
  orgnr: string;
  country: string;
  city: string;
  sector: string;
  employees: string;
  description: string;
  origin: "search" | "lookalike" | "signal_first" | "seller_list" | "register" | "directory";
  origin_note: string;
  register_name: string;
  register_url: string;
  register_country: string;
  /** Where an open dataset's company came from, set only beside its licence: shown wherever the company is. */
  source_name?: string;
  source_url?: string;
  licence?: string;
  evidence: Evidence[];
  /** The LinkedIn company page as a search result showed it (grounded=false) — LinkedIn is never opened. */
  profiles?: Evidence[];
};

export type CriterionResult = {
  criterion_id: string;
  text: string;
  kind: "hard" | "soft";
  verdict: Verdict;
  reason: string;
  evidence: Evidence[];
};

/** A published company route; the public view drops every route whose scope is `personal_work`. */
export type ContactRoute = {
  kind: "email" | "phone" | "contact_page";
  value: string;
  scope: "personal_work" | "generic";
  evidence: Evidence | null;
};

export type Signal = {
  type: SignalType;
  summary: string;
  date: string;
  age_days: number | null;
  strength: number;
  strength_label: "strong" | "moderate" | "weak";
  verified: boolean;
  evidence: Evidence[];
};

export type CompetitorView = {
  competitor: string;
  present: boolean;
  confidence: "high" | "moderate" | "low";
  basis: string;
  angle: string;
  evidence: Evidence[];
};

/**
 * Three dials, never one blended number (identity/14 §8.2); in a public scout the person dial is
 * "not collected", so only company fit and timing are declared. The headline is the company fit.
 */
export type Confidence = {
  company_fit: number;
  timing: number;
  headline: number;
  limited_by: string;
  basis: string[];
};

export type Routing = { route: Route; reason: string; automation_allowed: boolean };

/** No `opener`: a public scout drafts no words addressed to a person (Ruling 15). */
export type Approach = {
  channel: string;
  angle: string;
  facts_to_mention: string[];
  avoid: string[];
  success_factors: string[];
  risk_factors: string[];
};

export type Lead = {
  id: string;
  status: LeadStatus;
  company: Company;
  /** How to reach the company itself, where it published a generic route. */
  company_route: ContactRoute | null;
  criteria: CriterionResult[];
  signals: Signal[];
  competitor_view: CompetitorView[];
  why: string[];
  why_not: string[];
  confidence: Confidence;
  routing: Routing | null;
  approach: Approach | null;
  /** ENGINE TEXT — one step prices itself ("one search, ~€0.05", deliver.py). */
  raise_confidence: string[];
  /** May hold `names_not_collected`: not a gap in a public scout, so not shown as one. */
  gaps: string[];
  rank: number;
};

export type Rejected = {
  company_name: string;
  domain: string;
  reason_code: RejectReason;
  reason: string;
  stage: string;
  evidence: Evidence[];
};

export type FunnelStep = {
  label: string;
  count: number;
  /** ENGINE TEXT. */
  note: string;
};

export type GapReport = {
  requested: number;
  qualifying: number;
  unreachable: number;
  company_only: number;
  disqualified: number;
  undecidable: number;
  termination: Termination;
  /**
   * ENGINE TEXT, written for the key holder. It also says things no filter catches ("Stopped at the
   * budget ceiling you authorised." — a visitor authorised nothing), so a public headline is
   * composed from `termination` and the counts, never from this (Ruling 25).
   */
  narrative: string;
  /** ENGINE TEXT, written for the key holder ("Raise the budget…"): never shown (Ruling 25). */
  next_steps: string[];
  funnel: FunnelStep[];
  source_yield: FunnelStep[];
};

// ── studies (ledger Rulings 9 and 13) ────────────────────────────────────────

export type StudyPost = {
  title: string;
  url: string;
  subreddit?: string;
  score?: number;
  num_comments?: number;
  created_utc?: number;
  snippet?: string;
};

/** `posts` are indexes into the study's `top`; an index ≥ top.length is ignored. */
export type StudyTheme = { theme: string; posts: number[] };

export type Study = {
  study: "reddit" | "linkedin" | "hackernews";
  source: "api" | "search";
  n_queries: number;
  n_hits: number;
  themes: StudyTheme[];
  top: StudyPost[];
};

export type Studies = { reddit?: Study; linkedin?: Study; hackernews?: Study };

/** One vendor the leads' own pages load, and how many of those companies load it (engine `_stack_summary`). */
export type StackSummaryRow = { vendor: string; category: string; n_companies: number };

export type RunResult = {
  leads: Lead[];
  rejected: Rejected[];
  /** How many rows `rejected` does not list (companies the visitor left out): a count, never which. Absent: none. */
  hidden_rejected?: number;
  gap_report: GapReport | null;
  elapsed_seconds: number;
  fetches: number;
  cache_hits: number;
  renders: number;
  blocked: number;
  stealth_used: number;
  /** `false` in a public scout: no person was looked for (Ruling 15). Absent on older results. */
  people?: boolean;
  /** Absent on a result stored before studies existed. */
  studies?: Studies;
  /** The gate's code when the scout stopped before searching ("nothing_to_sell" or "consumer_facing"), else "". */
  stop_reason?: string;
  /** Absent on a result stored before stack detections existed. */
  stack_summary?: StackSummaryRow[];
};

// ── the public run ───────────────────────────────────────────────────────────

export type RunStatus = "queued" | "running" | "awaiting_user" | "done" | "failed" | "cancelled" | "interrupted";

export const TERMINAL_STATUSES: readonly RunStatus[] = ["done", "failed", "cancelled", "interrupted"];

/** What `event: end` reports. "gone" = the run no longer exists (deleted or expired). */
export type EndStatus = "done" | "failed" | "cancelled" | "interrupted" | "gone";

/** The server fixes every option of a public run (ledger Ruling 12); `budget_eur` is dropped. */
export type PublicRunOptions = {
  n_leads?: number | null;
  geographies?: string[];
  exclusions?: string[];
  competitors?: string[];
  persona_titles?: string[];
  target_list?: string[];
  capacity_per_week?: number | null;
  brief?: string;
  language?: string;
  review?: boolean;
  thorough?: boolean;
  max_minutes?: number | null;
};

/**
 * The public view keeps the code only (Ruling 25): the engine's own sentences are written for a key
 * holder. The screen maps the code, and the run's status, to its own words.
 */
export type ErrorHelp = { code: string };

export type PublicRun = {
  /** The share token: a public payload never carries the engine's own run id. */
  id: ScoutId;
  created_at: string;
  updated_at: string;
  status: RunStatus;
  stage: string;
  website: string;
  /** `website` is cut to its host, its path reading as a name: it is not the address the seller gave. Absent: whole. */
  website_cut?: boolean;
  /** ENGINE TEXT, from a closed vocabulary (Ruling 30); the screen says its own words instead. */
  error: string | null;
  error_help: ErrorHelp | null;
  options: PublicRunOptions;
  /** The places the visitor asked for, as the engine read them; [] when none was given. */
  market?: string[];
  model: ProductModel | null;
  goal: GoalSpec | null;
  plan: Plan | null;
  strategy: GtmStrategy | null;
  result: RunResult | null;
};

// ── health and refusals ──────────────────────────────────────────────────────

/**
 * Why `GET /api/health` says a new scout would be refused right now: the engine's
 * `publicplane.AdmissionReason`, word for word, never a sum. `visitor_busy` and `visitor_share` are
 * the asking visitor's own caps; `misconfigured` means no visitor could be admitted on the engine's
 * configuration at all; `storage` means the engine holds as many scouts as it may keep.
 */
export type CapacityReason =
  | "ok"
  | "daily_cap"
  | "concurrency"
  | "closing"
  | "visitor_busy"
  | "visitor_share"
  | "misconfigured"
  | "storage";

/**
 * A capacity reason in the page's words (`engineClient.parseHealth`): `misconfigured` is said as the
 * scout not being connected, which is all a visitor can do anything with; `storage` as every scout
 * being out, the sentence a start refused for it (`at_capacity`) gets.
 */
export type HealthReason = Exclude<CapacityReason, "misconfigured" | "storage"> | "not_configured";

/** The part of `GET /api/health` the scout reads. Never money. */
export type Health = {
  /** "public" when the engine serves the scout; any other mode cannot take a visitor's run. */
  mode: string;
  accepting: boolean;
  reason: HealthReason;
};

/**
 * Why `POST /api/public/runs` said no (HTTP 429, always with Retry-After). A 404 is never among
 * them: every public 404 has one shape, whatever its cause, and is never told apart.
 */
export type RefusalCode = "rate_limited" | "budget_paused" | "at_capacity" | "visitor_busy" | "visitor_share";

export const REFUSAL_CODES: readonly RefusalCode[] = [
  "rate_limited",
  "budget_paused",
  "at_capacity",
  "visitor_busy",
  "visitor_share",
];

// ── the ledger (SSE) ─────────────────────────────────────────────────────────

/**
 * One ledger row: identifiers, counts and messages only — never a person's field values
 * (identity/12 R6). `message` is ENGINE TEXT that can carry words from the scouted site itself
 * ("Product Model derived for {seller}: {offer}"), so it is never rendered (ledger Ruling 45): the
 * reducer composes each ticker line from `kind` and structured `data` with fixed sentences. The
 * type keeps `message` only because the wire carries it. `data.engine` (on `search` and `study`) is
 * an identifier, never shown.
 */
export type LedgerEvent = {
  seq: number;
  ts: string;
  kind: string;
  message: string;
  data: Record<string, unknown>;
};

/** Cumulative per-lane fetch totals, as the aggregate `fetch` event carries them. */
export type FetchTotals = { ok: number; blocked: number; refused: number; cache_hit: number; failed: number };

// ── sources (the provenance record) ──────────────────────────────────────────

export type SourceRowKind = "query" | "hit" | "fetch";

export type FetchOutcome =
  | "ok"
  | "cache_hit"
  | "blocked"
  | "robots_refused"
  | "gateway_refused"
  | "too_large"
  | "not_html"
  | "timeout"
  | "error";

/** A query's outcome is "capped" when the run's free-search allowance was used up. */
export type SourceOutcome = FetchOutcome | "capped" | "";

/** What the public view keeps of a source row's meta (Ruling 22); the provider is never named. */
export type SourceMeta = {
  redacted?: boolean;
  /** The step a page was kept from, on a page its site asks AI systems not to read. */
  seam?: string;
  final_url?: string;
  cited?: boolean;
  published?: string;
  subreddit?: string;
  score?: number;
  num_comments?: number;
  created_utc?: number;
};

export type SourceItem = {
  seq: number;
  ts: string;
  kind: SourceRowKind;
  lane: Lane;
  /**
   * An identifier, not copy: "searxng", "jobtech", a register's id … and "provider_search" for the
   * paid tier (Ruling 22). Never rendered verbatim: map it to a visitor label.
   */
  engine: string;
  tier: string;
  query: string;
  url: string;
  title: string;
  /** "" in the lanes whose snippets the public view withholds: news, web_search, linkedin, reddit (Ruling 22). */
  snippet: string;
  outcome: SourceOutcome;
  bytes: number;
  meta: SourceMeta;
};

export type LaneSourceCounts = { query?: number; hit?: number; fetch?: number };

export type SourcesPage = {
  items: SourceItem[];
  next_after: number;
  counts: Partial<Record<Lane, LaneSourceCounts>>;
};

export type ExportFormat = "json" | "csv" | "html";
