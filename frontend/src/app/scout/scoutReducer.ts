import type { Connection } from "./engineClient";
import {
  COMPANY_DATA_LANES,
  LANES,
  LOOKUP_LANES,
  STAGES,
  TERMINAL_STATUSES,
  WEB_SEARCH_ENGINES,
  isLane,
  isStage,
  type EndStatus,
  type ErrorHelp,
  type FetchTotals,
  type FunnelStep,
  type GapReport,
  type GoalSpec,
  type GtmStrategy,
  type Lane,
  type Lead,
  type LeadStatus,
  type LedgerEvent,
  type Plan,
  type PlanPreview,
  type ProductModel,
  type PublicRun,
  type Rejected,
  type RejectReason,
  type Rung,
  type RunResult,
  type ScoutId,
  type StageId,
} from "./types";
import { formatDuration, plural, type Tone } from "./ui";
import { gateStopOf, type GateStop } from "./words.ts";

/**
 * The scout's whole client state, driven by two feeds: the ledger's events (SSE, in order, each
 * once) and snapshots of the run (`GET /runs/{token}`). Events move the instrument — stage,
 * tallies, lanes, the ticker; snapshots carry the substance — model, plan, playbook, leads.
 * Pure: no I/O, no clock.
 */

export type Phase = "idle" | "starting" | "live" | "done" | "failed" | "refused" | "gone";

export type LaneState = {
  queries: number;
  hits: number;
  /** Lookups reported in this lane: its `study` events. */
  studies: number;
  /**
   * What those lookups read straight from their source (`study.n_hits`): register entries, job ads,
   * posts from Reddit's API. Never a web search's results, which its own `search` events count in
   * `hits`: a study on a web-search engine (the news, LinkedIn company pages, Reddit by search) adds
   * nothing here, so no result is counted twice.
   */
  records: number;
  /**
   * The records the sources feed holds for a lookup lane (`LOOKUP_LANES`): its result rows, beyond
   * any search result counted in `hits`. 0 until `withSourceRows` merges the feed in; a lane shows
   * the larger of this and `records` (`laneRecords`). It counts the lookups that report no study of
   * their own too.
   */
  listed: number;
  /** Cumulative for the run: REPLACED by each `fetch` event, never added to. */
  fetch: FetchTotals;
  /** Anything happened in this lane. A lane never active is "Not used in this scout." */
  active: boolean;
  /** The seq of the last event that touched this lane — a key for a mark to draw on. */
  lastSeq: number;
};

/**
 * One line of the live ticker: a fixed sentence the reducer composed, never the engine's words.
 * `domain`: the company the line is about, as plain data (Ruling 64): a checked host name
 * (`hostName`), and only on lines of the company-data lanes (`COMPANY_DATA_LANES`) and a company set
 * aside; absent otherwise.
 */
export type TickerLine = { seq: number; ts: string; kind: string; text: string; tone: Tone; lane?: Lane; domain?: string };

/**
 * What the run has done so far, as counted. Leads and rejections are counted twice, apart: from the
 * ledger's events and from the latest snapshot's lists. A reload reads a snapshot and then replays
 * the ledger from its start, so adding one to the other would count every company twice; the count
 * to show is the larger of the two, taken at read time by `countersOf` and never stored back.
 */
export type Tally = {
  queries: number;
  hits: number;
  fetch: FetchTotals;
  studies: number;
  /** Every study's records (`LaneState.records`), a lane this page does not know included. */
  records: number;
  /** `lead` events seen for a company that fits (`FITS`). */
  eventLeads: number;
  /** `rejected` events seen. */
  eventRejected: number;
  /** The leads in the latest snapshot's `result.leads` for a company that fits (`FITS`). */
  snapshotLeads: number;
  /** `result.rejected.length` in the latest snapshot. */
  snapshotRejected: number;
};

/** The counts a screen shows. Read them with `countersOf(state)`. */
export type Counters = {
  queries: number;
  hits: number;
  fetch: FetchTotals;
  /** Companies that fit, not every lead: an undecidable or disqualified lead is not counted. */
  leads: number;
  rejected: number;
  studies: number;
  /** What the lookups read straight from their source, the sources feed's lookup rows included. */
  records: number;
};

export type ScoutError = { code: string; message: string };

export type ScoutState = {
  phase: Phase;
  runId: ScoutId | null;
  website: string;
  stage: StageId | null;
  /** In the order they began. */
  stagesSeen: StageId[];
  /** The last TICKER_MAX lines, oldest first. */
  ticker: TickerLine[];
  /** Raw counts; a screen reads `countersOf(state)`. */
  tally: Tally;
  lanes: Record<Lane, LaneState>;
  lastSeq: number;
  run: PublicRun | null;
  /** Set when the understanding gate stopped the scout before any search (the `done` event, the result). */
  gate: GateStop | null;
  error: ScoutError | null;
  /** Seconds, from a refusal's Retry-After. */
  retryAfter: number | null;
  connection: Connection;
};

export type ScoutAction =
  | { type: "START"; website: string }
  | { type: "STARTED"; runId: ScoutId }
  | { type: "REFUSED"; code: string; message: string; retryAfter?: number }
  | { type: "EVENT"; event: LedgerEvent }
  | { type: "SNAPSHOT"; run: PublicRun }
  | { type: "END"; status: EndStatus }
  | { type: "CONNECTION"; state: Connection }
  | { type: "GONE" };

export const TICKER_MAX = 60;

/**
 * The words that mark an engine sentence as written for the key holder, not a visitor: the
 * server's STRICT set (ledger Ruling 20, extended by Ruling 45) — money, the model provider, keys,
 * the key holder's own ceilings ("Stopped at the budget ceiling you authorised."), paid or metered
 * search and the operator's settings ("paid search is switched off (PHIUTO_PAID_SEARCH=never)",
 * discover.py). The provider is matched as a prefix too — the engine's identifiers read
 * "openai_web_search" — but not inside "open air"; the currency is matched as a word, so "Europe"
 * and "European" pass.
 */
const NOT_FOR_VISITORS =
  /€|\bEUR\b|\beuros?\b|budget|ceiling|\bcost|\bprice|\bspend|cheaper|authoris|\bopen[\s_-]?ai(?![a-z])|\bapi[\s_-]?keys?\b|\byour key\b|\bpaid\b|metered|\busd\b|\$\d|PHIUTO_/i;

/**
 * What a filter that cuts amounts OUT of a sentence leaves behind: "(one search, ~)." from
 * deliver.py, "for roughly . The binding…" or "for roughly The binding…" from plan.py. The server
 * now withholds such sentences whole (Ruling 20); this stays as the net for a cut that slips
 * through. The engine writes `~`/`≈` only before a number and "roughly" only before an amount or a
 * size, so either one with no number after it is a hole, and a sentence with a hole is not shown.
 * Case-sensitive on purpose: "roughly" before a capital is a cut sentence.
 */
const CUT_AMOUNT = /[~≈](?!\s*\d)|\broughly\s*(?:[.,;:)]|$)|\broughly\s+(?=[A-Z])/;

/**
 * An ENGINE-AUTHORED sentence as a visitor may read it, or null when it must not be shown: it
 * names the provider, a key, money or the key holder's ceilings, or is what is left of a sentence
 * after its amount was cut. Withheld whole, never cut around. Whitespace is collapsed.
 *
 * The one guard for free text the engine writes about itself in the snapshot (the fields marked
 * ENGINE TEXT in `types.ts`, which `publicRun` passes through it). Ledger messages never reach the
 * screen at all (Ruling 45). Not for data about companies or the seller: a company or its offer
 * may legitimately be named after anything, and hiding it would be a false gap.
 */
export function visitorText(text: string): string | null {
  const flat = text.replace(/\s+/g, " ").trim();
  return flat && !NOT_FOR_VISITORS.test(flat) && !CUT_AMOUNT.test(flat) ? flat : null;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** The objects in a list the wire says is a list of objects: anything else (null, a string) is dropped. */
function records<T>(value: unknown): T[] {
  return Array.isArray(value) ? (value.filter(isRecord) as T[]) : [];
}

/** An object the wire says is an object, or null. */
function record<T>(value: unknown): T | null {
  return isRecord(value) ? (value as T) : null;
}

/** One ENGINE TEXT string, or "" when a visitor may not read it (or it is not a string at all). */
function visitorLine(value: unknown): string {
  return typeof value === "string" ? (visitorText(value) ?? "") : "";
}

/** An ENGINE TEXT list, without the entries a visitor may not read. */
function visitorLines(value: unknown): string[] {
  return Array.isArray(value) ? value.flatMap((entry) => (typeof entry === "string" ? (visitorText(entry) ?? []) : [])) : [];
}

function withVisitorNotes(steps: unknown): FunnelStep[] {
  return records<FunnelStep>(steps).map((step) => ({ ...step, note: visitorLine(step.note) }));
}

/**
 * The run as a visitor may read it: every ENGINE TEXT field through `visitorText` — a withheld
 * sentence becomes "", a withheld list entry is dropped — and `error_help` down to its code. The
 * server withholds the same sentences whole (Ruling 20); this is the net under it, applied where a
 * snapshot enters the state, so no component has to remember to. Data about the seller and the
 * companies is left as served. A new object: the argument is not changed.
 *
 * It is also where the payload's shape is made safe to render: a part that should be an object
 * and is not becomes null, and a list keeps only its objects (a lead also needs its company), so a
 * `null` inside `result.leads` cannot crash a component into the error page.
 */
export function publicRun(run: PublicRun): PublicRun {
  const plan = record<Plan>(run.plan);
  const preview = plan && record<PlanPreview>(plan.preview);
  const strategy = record<GtmStrategy>(run.strategy);
  const result = record<RunResult>(run.result);
  const gaps = result && record<GapReport>(result.gap_report);
  const help = record<ErrorHelp>(run.error_help);
  return {
    ...run,
    error: typeof run.error === "string" ? visitorText(run.error) : null,
    error_help: help && typeof help.code === "string" ? { code: help.code } : null,
    model: record<ProductModel>(run.model),
    goal: record<GoalSpec>(run.goal),
    plan: plan && {
      ...plan,
      sentence: visitorLine(plan.sentence),
      rungs: records<Rung>(plan.rungs).map((rung) => ({
        ...rung,
        purpose: visitorLine(rung.purpose),
        sources: visitorLines(rung.sources),
      })),
      wont_attempt: visitorLines(plan.wont_attempt),
      stop_conditions: visitorLines(plan.stop_conditions),
      preview: preview && {
        ...preview,
        binding_constraint: visitorLine(preview.binding_constraint),
        narrative: visitorLine(preview.narrative),
      },
    },
    strategy: strategy && { ...strategy, flags: visitorLines(strategy.flags) },
    result: result && {
      ...result,
      leads: records<Lead>(result.leads)
        .filter((lead) => isRecord(lead.company))
        .map((lead) => ({ ...lead, raise_confidence: visitorLines(lead.raise_confidence) })),
      rejected: records<Rejected>(result.rejected),
      hidden_rejected: Math.max(0, Math.floor(Number(result.hidden_rejected) || 0)),
      gap_report: gaps && {
        ...gaps,
        narrative: visitorLine(gaps.narrative),
        next_steps: visitorLines(gaps.next_steps),
        funnel: withVisitorNotes(gaps.funnel),
        source_yield: withVisitorNotes(gaps.source_yield),
      },
    },
  };
}

/** Where a search looked, as it reads inside the ticker's sentence ("Searched job ads: 12 results."). */
const SEARCHED: Record<Lane, string> = {
  website: "company websites",
  registers: "the company registers",
  job_ads: "job ads",
  web_search: "the open web",
  news: "the news",
  linkedin: "for LinkedIn company pages",
  reddit: "Reddit",
  tech: "for tech stacks",
  filings: "filings",
  hackernews: "Hacker News",
  visibility: "AI answers",
  statistics: "public statistics",
  archive: "the web archive",
};

/** What a study read, as it reads inside the ticker's sentence ("Studied Reddit: 12 results."). */
const STUDIED: Record<Lane, string> = {
  website: "company websites",
  registers: "the company registers",
  job_ads: "job ads",
  web_search: "the open web",
  news: "the news",
  linkedin: "LinkedIn company pages",
  reddit: "Reddit",
  tech: "tech stacks",
  filings: "filings",
  hackernews: "Hacker News",
  visibility: "AI answers",
  statistics: "public statistics",
  archive: "the web archive",
};

function results(hits: number): string {
  return hits ? plural(hits, "result") : "no results";
}

function searchedLine(lane: Lane, hits: number): string {
  return `Searched ${SEARCHED[lane]}: ${results(hits)}.`;
}

/** `records`: what the study read came straight from its source, so it is said as records, as the counts by source say it. */
function studiedLine(lane: Lane, hits: number, records: boolean): string {
  const found = records ? (hits ? plural(hits, "record") : "no records") : results(hits);
  return `Studied ${STUDIED[lane]}: ${found}.`;
}

/**
 * A `stage` event as a sentence, like every other ticker line. The rail's labels ("Reading your
 * site") name a state, not something that happened.
 */
const STAGE_LINE: Record<StageId, string> = {
  understand: "Started reading your site.",
  plan: "Started planning the search.",
  find: "Started scouting companies.",
  deliver: "Started writing it up.",
};

/**
 * The statuses of a company that fits: all that "Companies that fit" counts. The engine also
 * delivers `undecidable` and `disqualified` leads (engine.py `_process_company`), and the ticker
 * says those don't fit or weren't settled, so the count must not include them.
 */
const FITS: ReadonlySet<string> = new Set<LeadStatus>(["qualifying", "company_only", "unreachable"]);

function fits(status: unknown): boolean {
  return typeof status === "string" && FITS.has(status);
}

/** A `lead` event by the lead's status. A public scout's fitting companies are all `company_only`. */
const LEAD_LINE: Record<LeadStatus, { text: string; tone: Tone }> = {
  qualifying: { text: "Found a company that fits.", tone: "ink" },
  company_only: { text: "Found a company that fits.", tone: "ink" },
  unreachable: { text: "Found a company that fits.", tone: "ink" },
  undecidable: { text: "Found a company, but its sources didn't settle whether it fits.", tone: "graphite" },
  disqualified: { text: "Checked a company that doesn't fit.", tone: "graphite" },
};

/**
 * A `rejected` event's reason code, as the end of "Set aside one company: …". A closed map: a code
 * not listed here gives the sentence without a reason. `person_not_publicly_identifiable` is left
 * out on purpose: a public scout does not look for people, and its ticker never talks about them.
 */
const REJECTED_BECAUSE: Partial<Record<RejectReason, string>> = {
  failed_hard_criterion: "it misses a must-have",
  excluded_by_seller: "it is on the list to leave out",
  unresolvable_entity: "we couldn't confirm which company it is",
  not_attempted: "it wasn't checked in this scout",
  duplicate: "it was already on the list",
};

function rejectedLine(reason: unknown): string {
  const because = typeof reason === "string" && Object.hasOwn(REJECTED_BECAUSE, reason) ? REJECTED_BECAUSE[reason as RejectReason] : undefined;
  return because ? `Set aside one company: ${because}.` : "Set aside one company.";
}

const zeroFetch = (): FetchTotals => ({ ok: 0, blocked: 0, refused: 0, cache_hit: 0, failed: 0 });

const idleLane = (): LaneState => ({ queries: 0, hits: 0, studies: 0, records: 0, listed: 0, fetch: zeroFetch(), active: false, lastSeq: 0 });

function idleLanes(): Record<Lane, LaneState> {
  return Object.fromEntries(LANES.map((lane) => [lane, idleLane()])) as Record<Lane, LaneState>;
}

export const initialScoutState: ScoutState = {
  phase: "idle",
  runId: null,
  website: "",
  stage: null,
  stagesSeen: [],
  ticker: [],
  tally: {
    queries: 0,
    hits: 0,
    fetch: zeroFetch(),
    studies: 0,
    records: 0,
    eventLeads: 0,
    eventRejected: 0,
    snapshotLeads: 0,
    snapshotRejected: 0,
  },
  lanes: idleLanes(),
  lastSeq: 0,
  run: null,
  gate: null,
  error: null,
  retryAfter: null,
  connection: "closed",
};

/**
 * The counts to show. Leads and rejections: whichever feed has seen more — the ledger runs ahead of
 * the snapshots while a scout is live, and a reload's first snapshot runs ahead of the replay.
 */
export function countersOf(state: ScoutState): Counters {
  const { tally } = state;
  return {
    queries: tally.queries,
    hits: tally.hits,
    fetch: tally.fetch,
    leads: Math.max(tally.eventLeads, tally.snapshotLeads),
    rejected: Math.max(tally.eventRejected, tally.snapshotRejected),
    studies: tally.studies,
    // every study's records, and what the sources feed holds beyond them lane by lane
    records: LANES.reduce((sum, lane) => sum + laneRecords(state.lanes[lane]) - state.lanes[lane].records, tally.records),
  };
}

/** A lane's records as shown: the larger of what its studies said and what the sources feed holds. */
export function laneRecords(lane: LaneState): number {
  return Math.max(lane.records, lane.listed);
}

/**
 * Lookups the run counted (`tally.studies`) in no lane this page shows: a study naming a lane it does
 * not know is counted in the total but by no lane.
 */
export function lookupsUnplaced(state: ScoutState): number {
  return Math.max(0, state.tally.studies - LANES.reduce((sum, lane) => sum + state.lanes[lane].studies, 0));
}

/** Per lane, the result rows the sources feed holds (`useSources`: loaded or reported, the larger). */
export type SourceRows = Readonly<Record<Lane, { readonly hit: number }>>;

/**
 * The state with the sources feed's rows merged in (F2 review I-2): a lookup lane's result rows
 * (`LOOKUP_LANES`) are records, so the source map and the counts by source show every register entry
 * and job ad the feed holds, even one whose lookup reports no study of its own or whose study this
 * page has not received yet. Rows that search results already count (`hits`) are not added again. A
 * lane the feed alone shows records for is in use. The same state when nothing changes, so a figure
 * that remembers what it drew by identity (`useLaneMarks`) sees growth only. Pure.
 */
export function withSourceRows(state: ScoutState, rows: SourceRows | null): ScoutState {
  if (!rows) return state;
  let lanes = state.lanes;
  for (const lane of LOOKUP_LANES) {
    const current = lanes[lane];
    const listed = Math.max(0, count(rows[lane].hit) - current.hits);
    if (listed === current.listed) continue;
    lanes = { ...lanes, [lane]: { ...current, listed, active: current.active || listed > 0 } };
  }
  return lanes === state.lanes ? state : { ...state, lanes };
}

// ── helpers ──────────────────────────────────────────────────────────────────

/** A non-negative whole count, or 0 for anything else the wire might carry. */
function count(value: unknown): number {
  return typeof value === "number" && Number.isFinite(value) && value > 0 ? Math.floor(value) : 0;
}

/** A host name: dot-separated labels of letters, digits and hyphens, ending in a letter (or punycode) TLD. */
const HOST = /^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+(?:[a-z]{2,63}|xn--[a-z0-9-]{1,59})$/i;

/**
 * `value` as a lower-case host name, or null for anything else: an e-mail address, a URL with a path,
 * a sentence. The one check a domain from event data passes before the ticker shows it, so no engine
 * text can ride in on it (Ruling 45) and nothing but a host is ever shown.
 */
export function hostName(value: unknown): string | null {
  return typeof value === "string" && HOST.test(value) ? value.toLowerCase() : null;
}

function fetchTotals(value: unknown): FetchTotals | null {
  if (!isRecord(value)) return null;
  return {
    ok: count(value.ok),
    blocked: count(value.blocked),
    refused: count(value.refused),
    cache_hit: count(value.cache_hit),
    failed: count(value.failed),
  };
}

function sumFetch(lanes: Record<Lane, LaneState>): FetchTotals {
  const total = zeroFetch();
  for (const lane of LANES) {
    const f = lanes[lane].fetch;
    total.ok += f.ok;
    total.blocked += f.blocked;
    total.refused += f.refused;
    total.cache_hit += f.cache_hit;
    total.failed += f.failed;
  }
  return total;
}

/** A stage's place on the rail; -1 before the first. */
function stageIndex(stage: StageId | null): number {
  return stage === null ? -1 : STAGES.findIndex((s) => s.id === stage);
}

function withLine(ticker: TickerLine[], line: TickerLine | null): TickerLine[] {
  if (!line) return ticker;
  const next = [...ticker, line];
  return next.length > TICKER_MAX ? next.slice(next.length - TICKER_MAX) : next;
}

function touch(lanes: Record<Lane, LaneState>, lane: Lane, seq: number, patch: Partial<LaneState>): Record<Lane, LaneState> {
  return { ...lanes, [lane]: { ...lanes[lane], ...patch, active: true, lastSeq: seq } };
}

function phaseFor(status: string): Phase | null {
  if (status === "done") return "done";
  return (TERMINAL_STATUSES as readonly string[]).includes(status) ? "failed" : null;
}

// ── events ───────────────────────────────────────────────────────────────────

/**
 * One ledger event into the state. The ticker line is a FIXED sentence chosen by `kind` and filled
 * only from structured `data` — counts, a lane, a stage, a status or reason code from a closed set
 * — and never from the event's `message` (ledger Ruling 45): the engine writes the scouted site's
 * own words into its messages ("Product Model derived for {seller}: {offer}"), and a hostile site
 * must not get to speak in Phiuto's voice. A kind with no sentence of its own adds no line.
 */
function applyEvent(state: ScoutState, event: LedgerEvent): ScoutState {
  // The engine sends each seq once, in order, and a reconnect resumes after the
  // last id — but a replay must never count twice.
  if (event.seq <= state.lastSeq) return state;
  const base: ScoutState = {
    ...state,
    lastSeq: event.seq,
    phase: state.phase === "idle" || state.phase === "starting" ? "live" : state.phase,
  };
  // `domain`: a value from the event's data, kept only when it is a host name
  const line = (text: string, tone: Tone = "ink", lane?: Lane, domain?: unknown): TickerLine => {
    const host = hostName(domain);
    return {
      seq: event.seq,
      ts: event.ts,
      kind: event.kind,
      text,
      tone,
      ...(lane === undefined ? {} : { lane }),
      ...(host === null ? {} : { domain: host }),
    };
  };
  const say = (text: string, tone?: Tone, lane?: Lane, domain?: unknown): ScoutState => ({
    ...base,
    ticker: withLine(base.ticker, line(text, tone, lane, domain)),
  });
  const d = event.data;
  const tally = base.tally;

  switch (event.kind) {
    case "stage": {
      if (!isStage(d.stage)) return base;
      const stage = d.stage;
      return {
        ...say(STAGE_LINE[stage]),
        stage,
        stagesSeen: base.stagesSeen.includes(stage) ? base.stagesSeen : [...base.stagesSeen, stage],
      };
    }
    case "search": {
      // Ruling 8: a search with no lane is a web search
      const lane: Lane = isLane(d.lane) ? d.lane : "web_search";
      const hits = count(d.n_hits);
      const current = base.lanes[lane];
      return {
        ...say(searchedLine(lane, hits), "ink", lane),
        lanes: touch(base.lanes, lane, event.seq, { queries: current.queries + 1, hits: current.hits + hits }),
        tally: { ...tally, queries: tally.queries + 1, hits: tally.hits + hits },
      };
    }
    case "fetch": {
      // cumulative per-lane totals: replace, never add; lanes absent from this event keep theirs
      if (!isRecord(d.lanes)) return base;
      let lanes = base.lanes;
      for (const [key, value] of Object.entries(d.lanes)) {
        const totals = fetchTotals(value);
        if (!isLane(key) || !totals) continue;
        const any = totals.ok + totals.blocked + totals.refused + totals.cache_hit + totals.failed > 0;
        lanes = any ? touch(lanes, key, event.seq, { fetch: totals }) : { ...lanes, [key]: { ...lanes[key], fetch: totals } };
      }
      return { ...base, lanes, tally: { ...tally, fetch: sumFetch(lanes) } };
    }
    case "study": {
      const lane = isLane(d.study) ? d.study : null;
      const hits = count(d.n_hits);
      // a lookup on a web-search engine read search results that its own `search` events counted;
      // any other engine (a register, the job-ads service, Reddit's API) read records
      const searched = typeof d.engine === "string" && WEB_SEARCH_ENGINES.has(d.engine);
      const records = searched ? 0 : hits;
      const counted = { ...base, tally: { ...tally, studies: tally.studies + 1, records: tally.records + records } };
      if (!lane) return counted;
      const current = base.lanes[lane];
      // `company` is the domain of the company looked up ("" for a lookup of the market), said only in
      // the lanes that read company data; the engine sends company-scoped studies only for a candidate
      // past the one-person-business check (Ruling 61, engine.py `_process_company`), never before it
      const domain = COMPANY_DATA_LANES.has(lane) ? d.company : undefined;
      return {
        ...counted,
        lanes: touch(base.lanes, lane, event.seq, { studies: current.studies + 1, records: current.records + records }),
        // Hacker News answers a search: its stories are results, though no `search` event counted them
        ticker: withLine(base.ticker, line(studiedLine(lane, hits, !searched && lane !== "hackernews"), "ink", lane, domain)),
      };
    }
    case "lead": {
      const status = typeof d.status === "string" && Object.hasOwn(LEAD_LINE, d.status) ? (d.status as LeadStatus) : null;
      const { text, tone } = status ? LEAD_LINE[status] : { text: "Checked a company.", tone: "graphite" as const };
      return { ...say(text, tone), tally: fits(status) ? { ...tally, eventLeads: tally.eventLeads + 1 } : tally };
    }
    case "rejected":
      // the company's own site: the engine says `rejected` only for a candidate past the
      // one-person-business check (Ruling 61, engine.py `_process_wave`), never for one it left out
      return { ...say(rejectedLine(d.reason), "graphite", undefined, d.domain), tally: { ...tally, eventRejected: tally.eventRejected + 1 } };
    case "done": {
      // the gate's stop sends `seconds` too, so it is told apart first: nothing was searched for
      const gate = gateStopOf(d);
      if (gate) return { ...say("Stopped before searching.", "graphite"), gate };
      // Only delivery sends the run's `seconds` (engine.py `_execute`). A cancel, whether by the
      // visitor, the watchdog (Ruling 19) or the supervisor's net (tenancy `_close_row`), also
      // ends with `done`, but with no data: that scout stopped, it did not finish. A delivered
      // `done` carries the gap report's narrative as its message; the results say what was found.
      if (typeof d.seconds !== "number" || !Number.isFinite(d.seconds)) return say("Stopped before it finished.", "graphite");
      const seconds = count(d.seconds);
      return say(seconds ? `Finished in ${formatDuration(seconds)}.` : "Finished.");
    }
    case "model":
      return say("Finished reading your site.");
    case "strategy":
      return say("Worked out which kinds of companies to look for.");
    case "plan":
      return say("Planned the search.");
    case "replan":
      // a new wave of searching; a replan about one company (only in runs that look for people) says nothing
      return d.wave === undefined ? base : say("Started another round, looking in new places.");
    case "warn":
      return say("One step didn't go through; the scout carried on.", "graphite");
    case "error":
      return say("The scout ran into a problem it couldn't get past.", "cut");
    default:
      // info, await and any kind this client does not know: nothing to say in fixed words
      return base;
  }
}

// ── snapshots ────────────────────────────────────────────────────────────────

function applySnapshot(state: ScoutState, served: PublicRun): ScoutState {
  if (state.phase === "gone") return state;
  let run: PublicRun;
  try {
    run = publicRun(served);
  } catch {
    // a payload no pass can make safe to render is dropped like any bad answer: the next read asks again
    return state;
  }
  const terminal = phaseFor(run.status);
  // a stale snapshot never reopens a run the stream has already closed
  const settled = state.phase === "done" || state.phase === "failed";
  const phase: Phase = terminal ?? (settled ? state.phase : "live");
  // a read that began before a `stage` event can answer after it (the engine writes the
  // run's stage just before it emits the event): the rail only ever moves forward
  const stage = isStage(run.stage) && stageIndex(run.stage) >= stageIndex(state.stage) ? run.stage : state.stage;
  const stagesSeen = stage && !state.stagesSeen.includes(stage) ? [...state.stagesSeen, stage] : state.stagesSeen;
  const result = run.result;
  return {
    ...state,
    gate: gateStopOf(result) ?? state.gate,
    phase,
    run,
    runId: run.id,
    website: run.website || state.website,
    stage,
    stagesSeen,
    tally: {
      ...state.tally,
      snapshotLeads: result ? result.leads.filter((lead) => fits(lead.status)).length : 0,
      snapshotRejected: result ? result.rejected.length + (result.hidden_rejected ?? 0) : 0,
    },
  };
}

// ── the reducer ──────────────────────────────────────────────────────────────

export function scoutReducer(state: ScoutState, action: ScoutAction): ScoutState {
  switch (action.type) {
    case "START":
      return { ...initialScoutState, phase: "starting", website: action.website };
    case "STARTED":
      return { ...state, phase: "live", runId: action.runId, error: null, retryAfter: null, connection: "connecting" };
    case "REFUSED":
      return {
        ...state,
        phase: "refused",
        error: { code: action.code, message: action.message },
        retryAfter: action.retryAfter ?? null,
      };
    case "EVENT":
      return applyEvent(state, action.event);
    case "SNAPSHOT":
      return applySnapshot(state, action.run);
    case "END": {
      if (action.status === "gone" || state.phase === "gone") return { ...state, phase: "gone", connection: "closed" };
      return { ...state, phase: action.status === "done" ? "done" : "failed", connection: "closed" };
    }
    case "CONNECTION":
      return state.connection === action.state ? state : { ...state, connection: action.state };
    case "GONE":
      return { ...state, phase: "gone", connection: "closed" };
  }
}
