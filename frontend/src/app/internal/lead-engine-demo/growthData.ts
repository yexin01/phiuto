/**
 * Data for the screens the prototype puts behind the always-open "Today"
 * and "Win & keep" nav groups: the home dashboard, customer success, the
 * ICP tester, and the small reach-out tools (account brief, meeting prep,
 * battlecards, inbound triage). See `data.ts`'s header for the source path.
 */

import { namedLeads } from "./pipelineData";

import type { Lead, SignalType } from "./data";

function wrapAt<T>(arr: T[], i: number): T | undefined {
  return arr.length ? arr[((i % arr.length) + arr.length) % arr.length] : undefined;
}

/* ── customer success ────────────────────────────────────────────────── */

export type Customer = {
  company: string;
  plan: string;
  since: string;
  health: "Healthy" | "Needs attention";
  pct: number;
  usage: string;
  signalKind: string;
  signal: string;
  by: string;
  ago: string;
};

const CUSTOMER_TEMPLATE: Omit<Customer, "company">[] = [
  {
    plan: "Team \u00b7 40 seats", since: "4 months", health: "Healthy", pct: 78,
    usage: "Traces on 31 of 34 services \u00b7 9 daily users",
    signalKind: "Expansion signal",
    signal: "They opened a second site in Oslo and posted 4 platform roles there \u2014 same signal that found them.",
    by: "CS Manager \u00b7 Expansion Watcher", ago: "3 days ago",
  },
  {
    plan: "Team \u00b7 22 seats", since: "7 weeks", health: "Healthy", pct: 64,
    usage: "Traces on 12 of 18 services \u00b7 4 daily users",
    signalKind: "Expansion signal",
    signal: "Their new VP Engineering came from a company already on a bigger tier.",
    by: "CS Manager \u00b7 Health Monitor", ago: "last week",
  },
  {
    plan: "Starter \u00b7 12 seats", since: "5 months", health: "Needs attention", pct: 31,
    usage: "Traces on 3 of 15 services \u00b7 1 daily user",
    signalKind: "Churn risk",
    signal: "Usage flat for 6 weeks and their champion changed role. Worth a call this week.",
    by: "CS Manager \u00b7 Churn Sentinel", ago: "2 days ago",
  },
];

/** Three already-won accounts, deliberately separate from the run's found
 * leads \u2014 these are customers, not prospects, so they get their own small
 * fixed cast rather than borrowing from the lead pool. */
const CUSTOMER_COMPANIES = ["Saltö", "Klarhet", "Ilva"];

export function buildCustomers(): Customer[] {
  return CUSTOMER_TEMPLATE.map((t, i) => ({ company: CUSTOMER_COMPANIES[i] as string, ...t }));
}

export const LOOP_BACK: { title: string; body: string }[] = [
  { title: "Reliability beats funding", body: "Both customers came from status-page signals. Run two weights that squad 1.5\u00d7 and drops Crunchbase." },
  { title: "Your real ICP is narrower", body: "25\u201390 engineers, not 25\u2013200. Above 90 the cycle doubled and one deal stalled in procurement." },
  { title: "Research Analyst stops asking", body: "Seven of the questions from run one are answered permanently. Run two asks you one." },
];

/* ── home dashboard ──────────────────────────────────────────────────── */

export type HomeBlockItem = { a: string; b: string; c: string };
export type HomeBlock = { title: string; count: string; sub: string; items: HomeBlockItem[]; goLabel: string };
export type NightLine = { agent: string; text: string; at: string };

export type HomeData = {
  heroTitle: string;
  heroWhy: string;
  heroSource: string;
  blocks: HomeBlock[];
  night: NightLine[];
};

const NIGHT_LOG: NightLine[] = [
  { agent: "Registry Crawler \u00d76", text: "read 412 new filings across SE, NO, DK, FI", at: "02:14" },
  { agent: "Job-Post Watcher \u00d77", text: "7 companies posted platform roles \u2014 3 mention tracing", at: "04:02" },
  { agent: "Incident Watcher \u00d75", text: "Saltö had 4 latency incidents in 9 days", at: "05:37" },
  { agent: "Entity Matcher \u00d75", text: "confirmed 5 decision makers, withheld 2 below your floor", at: "06:10" },
  { agent: "Forecast Modeller \u00d73", text: "reforecast: 68% to plan, one deal short", at: "06:45" },
];

export function buildHome(leads: Lead[]): HomeData {
  const named = namedLeads(leads);
  const first = named[0];
  const customers = buildCustomers();
  const askTypes = ["pricing", "onboarding", "build-vs-buy"];
  return {
    heroTitle: first
      ? `${first.contactName.split(" ")[0]} at ${first.company} asked for pricing three days ago.`
      : "Nothing waiting.",
    heroWhy: "Your median time-to-cold is five days. RevOps has the deal band ready and AE Support has drafted the reply \u2014 you only have to read it.",
    heroSource: "reply received 3 days ago \u00b7 thread tracked by SDR \u00b7 deal band from your pricing PDF, p.2",
    blocks: [
      {
        title: "Waiting on you", count: "4", sub: "threads answered, unreplied",
        items: [0, 1, 2].map((i) => {
          const l = wrapAt(named, i);
          return { a: l?.company ?? "\u2014", b: `asked about ${askTypes[l ? l.id.length % 3 : 0]}`, c: `${1 + ((l?.score ?? 0) % 4)}d` };
        }),
        goLabel: "Open conversations",
      },
      {
        title: "Found overnight", count: "7", sub: "new leads, already scored",
        items: [3, 4, 5].map((i) => {
          const l = wrapAt(named, i);
          return { a: l?.company ?? "\u2014", b: `${l?.top.type ?? "\u2014"} signal`, c: String(l?.score ?? "\u2014") };
        }),
        goLabel: "Review them",
      },
      {
        title: "Customers moving", count: "3", sub: "two expansions, one risk",
        items: [
          { a: customers[0]?.company ?? "\u2014", b: "opened a second site", c: "grow" },
          { a: customers[1]?.company ?? "\u2014", b: "new VP Engineering", c: "grow" },
          { a: customers[2]?.company ?? "\u2014", b: "usage flat 6 weeks", c: "risk" },
        ],
        goLabel: "Open customers",
      },
      {
        title: "Quota", count: "68%", sub: "\u20ac122k of \u20ac180k \u00b7 21 days left",
        items: [
          { a: "Committed", b: "two deals in proposal", c: "\u20ac48k" },
          { a: "Best case", b: "if both meetings convert", c: "\u20ac96k" },
          { a: "Gap to plan", b: "needs one more deal", c: "\u20ac58k" },
        ],
        goLabel: "See the board",
      },
    ],
    night: NIGHT_LOG,
  };
}

/* ── ICP tester ───────────────────────────────────────────────────────── */

export type IcpResult = {
  name: string;
  score: number;
  verdict: string;
  headline: string;
  reasons: { k: string; v: string; s: string }[];
  counters: string[];
};

function rngOf(seed: number): () => number {
  let t = seed + 0x6d2b79f5;
  return function rng() {
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Runs a fake "live research" pass on a pasted company/domain/URL \u2014
 * deterministic per query string, same as the prototype's `runIcp`. */
export function runIcpQuery(query: string): IcpResult {
  const name = query.trim().replace(/^https?:\/\//, "").replace(/\/.*$/, "");
  const r = rngOf(name.length * 17 + (name.charCodeAt(0) || 1));
  const score = 44 + Math.floor(r() * 52);
  const verdict = score >= 78 ? "Strong fit" : score >= 60 ? "Partial fit" : "Not your shape";
  const headline =
    score >= 78
      ? "This is the shape that closes for you."
      : score >= 60
        ? "Half of your pattern is here, half is missing."
        : "I would not spend a week on this one.";
  return {
    name,
    score,
    verdict,
    headline,
    reasons: [
      {
        k: "Shape",
        v: `${28 + Math.floor(r() * 90)} engineers, Series ${["A", "B", "C"][Math.floor(r() * 3)]} \u2014 inside your band.`,
        s: "Research Analyst \u00b7 registry filing + team page",
      },
      {
        k: "Stack",
        v: r() > 0.5 ? "Self-hosted collector, no APM vendor detectable." : "Datadog headers on two subdomains \u2014 you lose these on price.",
        s: "Sales Engineer \u00b7 subdomain scan, live",
      },
      {
        k: "Trigger",
        v: r() > 0.45 ? "Two platform roles open, one mentions tracing." : "No live signal. Nothing says they are deciding now.",
        s: "SDR \u00b7 job boards checked live",
      },
      {
        k: "Owner",
        v: r() > 0.4 ? "A Head of Platform is named on the team page." : "No reliability owner found above your confidence floor.",
        s: "RevOps \u00b7 team page + LinkedIn",
      },
    ],
    counters: [
      score >= 60
        ? "They may already be mid-evaluation with someone else \u2014 nothing public says either way."
        : "Below your band the deal is too small to justify the cycle.",
      "This verdict is live research, not a stored record. Ask again in a month and it can change.",
    ],
  };
}

/* ── account brief ───────────────────────────────────────────────────── */

export type AccountBrief = {
  company: string;
  line: string;
  sections: { h: string; b: string; s: string }[];
};

export function buildAccountBrief(leads: Lead[]): AccountBrief | null {
  const l = namedLeads(leads)[0];
  if (!l) return null;
  const economic = l.org[2];
  return {
    company: l.company,
    line: `${l.stage} \u00b7 ${l.employees} people \u00b7 ${l.city}`,
    sections: [
      { h: "Why they are on your list", b: l.why, s: `${l.top.type} signal from ${l.top.source}, ${l.top.date}` },
      {
        h: "What they run today",
        b: "Hand-rolled OpenTelemetry collector, no vendor detectable on three subdomains. Two engineers appear in tracing commits.",
        s: "Sales Engineer \u00b7 Wappalyzer scan + 28 commits read, 6 Sep",
      },
      {
        h: "Who decides",
        b: `${l.contactName} owns it. ${economic ? economic.role.split(" ")[0] : "Executive"}-level sign-off for anything above the team tier.`,
        s: "RevOps \u00b7 team page and LinkedIn, both cited in the lead",
      },
      { h: "What will stop this", b: l.risk, s: "Diagnostics \u00b7 counter-case written before the score was published" },
      { h: "How to open", b: l.opener, s: "SDR \u00b7 drafted from the signal above, in your voice" },
    ],
  };
}

/* ── meeting prep ─────────────────────────────────────────────────────── */

export type MeetingPrep = {
  when: string;
  who: string;
  agenda: string[];
  facts: { k: string; v: string; s: string }[];
};

export function buildMeetingPrep(leads: Lead[]): MeetingPrep | null {
  const l = namedLeads(leads)[0];
  if (!l) return null;
  const warmPath = l.org[1];
  return {
    when: "Thursday 10:00 \u00b7 30 minutes \u00b7 video",
    who: `${l.contactName} \u00b7 ${l.contactRole} \u00b7 ${l.company}`,
    agenda: [
      "Two minutes on why you reached out \u2014 the job spec, not the product.",
      "Ask how a failing request gets found today. Let them describe the pain.",
      `Show one trace on a stack shaped like theirs (they run ${Math.max(4, Math.round(l.employees / 6))} services).`,
      "Price only if they name a number of engineers.",
      "Agree the next step before you leave the call.",
    ],
    facts: [
      { k: "Their stack", v: "Self-hosted collector, Grafana dashboards, no APM vendor", s: "Sales Engineer \u00b7 3 subdomains scanned" },
      { k: "Deal band", v: l.deal, s: `RevOps \u00b7 your per-seat tier at ${l.employees} engineers` },
      { k: "Landmine", v: "They evaluated Datadog last year and left on price", s: "AE Support \u00b7 found in your closed-lost notes" },
      { k: "Warm path", v: warmPath ? `${warmPath.name} worked with one of your customers` : "None identified yet", s: "RevOps \u00b7 second-degree LinkedIn path" },
    ],
  };
}

/* ── battlecards ──────────────────────────────────────────────────────── */

export type Battlecard = { name: string; kicker: string; win: string; lose: string; say: string; source: string };

export const BATTLECARDS: Battlecard[] = [
  {
    name: "Datadog", kicker: "Where you lose",
    win: "They are already instrumented and procurement is done.",
    lose: "Price per host at scale, and the bill surprises them in month four.",
    say: "Do not fight on features. Ask what their last invoice did versus forecast.",
    source: "both losses in your closed-lost notes cite price, not capability",
  },
  {
    name: "New Relic", kicker: "Winnable",
    win: "Consumption pricing confuses their finance team.",
    lose: "They have an enterprise agreement running.",
    say: "Lead with predictable per-seat and a service cap they can hold.",
    source: "your pricing PDF p.2 \u00b7 two comparison-page visits from their domain",
  },
  {
    name: "Built in-house", kicker: "Your best ground",
    win: "A collector nobody owns and one engineer maintaining it.",
    lose: "Their platform team has real budget and pride.",
    say: "Cost the maintenance, not the licence. Ask who is on call for the collector.",
    source: "Sales Engineer read 41 repos \u00b7 22 have hand-rolled span code",
  },
];

/* ── inbound triage ───────────────────────────────────────────────────── */

export type InboundRow = {
  leadId: string;
  company: string;
  who: string;
  ask: string;
  score: number;
  verdict: string;
  source: string;
  signal: SignalType;
};

const INBOUND_ASKS = ["asked for a trial", "downloaded the pricing PDF", "booked then cancelled", "asked about SOC 2", "replied to the newsletter", "requested a demo"];

export function buildInbound(leads: Lead[]): InboundRow[] {
  const named = namedLeads(leads);
  const count = Math.min(6, Math.max(named.length, 1));
  return Array.from({ length: count }, (_, i) => wrapAt(named, 6 + i)).map((l, i) => {
    const lead = l as Lead;
    return {
      leadId: lead.id,
      company: lead.company,
      who: lead.contactName,
      ask: INBOUND_ASKS[i % INBOUND_ASKS.length] as string,
      score: lead.score,
      verdict: lead.score >= 80 ? "Route to you now" : lead.score >= 66 ? "Qualify first" : "Nurture, not now",
      source: `scored on arrival by SDR \u00b7 ${lead.top.type} signal ${lead.top.ago}`,
      signal: lead.top.type,
    };
  });
}
