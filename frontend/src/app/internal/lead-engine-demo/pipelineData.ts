/**
 * Data for the post-outreach funnel: sequencing/approval, tracking, the
 * reply inbox and the deal board. Ported from the same prototype's
 * `seqPlan`/`queue`/`track`/`CONV`/`dealBoard` logic (see `data.ts`'s header
 * for the source path). All derived from the same seeded `Lead[]` the run
 * produced — no new network call, no new randomness source.
 */

import type { Lead, SignalType } from "./data";

/** Reads leads with a named contact, most-urgent first — the pool every
 * downstream screen below draws from, same as the prototype's `named`. */
export function namedLeads(leads: Lead[]): Lead[] {
  return leads.filter((l) => l.namedContact).sort((a, b) => b.urgScore - a.urgScore);
}

/** Deterministic PRNG, mirroring `data.ts`'s `rngOf` — kept local so this
 * module has no need to reach back into that file's private helpers. */
function rngOf(seed: number): () => number {
  let t = seed + 0x6d2b79f5;
  return function rng() {
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Cycles through `arr` starting at `start`, wrapping around — so every
 * screen below produces a full-looking list even when the run returned
 * fewer named leads than the prototype's larger sample assumed. */
function wrapSlice<T>(arr: T[], start: number, count: number): T[] {
  if (arr.length === 0) return [];
  return Array.from({ length: count }, (_, k) => arr[(start + k) % arr.length] as T);
}

/* ── the cadence ──────────────────────────────────────────────────────── */

/** `rate` is an illustrative benchmark, never a measured result; empty when a touch has none. */
export type CadenceStep = { day: string; channel: string; action: string; rate: string };

export const SEQUENCE_PLAN: CadenceStep[] = [
  { day: "Day 0", channel: "Email", action: "The signal note — one specific thing we found", rate: "31% open" },
  { day: "Day 2", channel: "LinkedIn", action: "Connect, no message", rate: "" },
  { day: "Day 4", channel: "LinkedIn DM", action: "One line, same signal, no pitch", rate: "19% reply" },
  { day: "Day 7", channel: "Email", action: "One new piece of evidence", rate: "12% reply" },
  { day: "Day 12", channel: "Call", action: "Script, 15-second opener", rate: "9% connect" },
  { day: "Day 18", channel: "Warm intro", action: "Via the economic buyer path", rate: "34% reply" },
  { day: "Day 25", channel: "Email", action: "Close the loop and stop", rate: "7% reply" },
];

export type QueueRow = {
  leadId: string;
  company: string;
  contact: string;
  role: string;
  city: string;
  channel: string;
  slot: string;
  score: number;
};

const SEND_SLOTS = [
  "Tue 08:10", "Tue 08:25", "Tue 08:40", "Tue 09:05", "Tue 09:20", "Wed 08:10",
  "Wed 08:25", "Wed 08:40", "Wed 09:05", "Thu 08:10", "Thu 08:25", "Thu 08:40",
];

export function buildQueue(leads: Lead[]): QueueRow[] {
  const named = namedLeads(leads);
  return wrapSlice(named, 0, Math.min(12, Math.max(named.length, 1))).map((l, i) => ({
    leadId: l.id,
    company: l.company,
    contact: l.contactName,
    role: l.contactRole,
    city: l.city,
    channel: i % 4 === 3 ? "Warm intro" : "Email, then LinkedIn",
    slot: SEND_SLOTS[i % SEND_SLOTS.length] as string,
    score: l.score,
  }));
}

export function heldBackCount(leads: Lead[]): number {
  return leads.filter((l) => !l.namedContact).length;
}

/* ── tracking ─────────────────────────────────────────────────────────── */

export type ThreadState = "sent" | "opened" | "replied" | "meeting";

export type TrackRow = {
  leadId: string;
  company: string;
  contact: string;
  signal: SignalType;
  state: ThreadState;
  label: string;
  detail: string;
};

const REPLY_LINES = [
  "\u201cInteresting \u2014 but not this quarter.\u201d",
  "\u201cSend me pricing and I will look.\u201d",
  "\u201cWrong person, try our Head of SRE.\u201d",
  "\u201cHow is this different from what we built?\u201d",
];

export function buildTrack(leads: Lead[]): TrackRow[] {
  const named = namedLeads(leads);
  const rows = wrapSlice(named, 0, Math.min(12, Math.max(named.length, 1)));
  return rows.map((l, i) => {
    const r = rngOf(i * 31 + 7);
    const roll = r();
    const state: ThreadState =
      i === 1 || i === 4 || i === 7 || i === 10 ? "meeting" : roll > 0.62 ? "replied" : roll > 0.28 ? "opened" : "sent";
    const label =
      state === "meeting"
        ? "Meeting booked"
        : state === "replied"
          ? "Replied"
          : state === "opened"
            ? `Opened ${2 + Math.floor(r() * 5)}×`
            : "Delivered";
    const detail =
      state === "meeting"
        ? `Thu ${10 + (i % 6)}:00, 30 minutes with ${l.contactName}`
        : state === "replied"
          ? (REPLY_LINES[i % REPLY_LINES.length] as string)
          : state === "opened"
            ? `Opened but no reply \u2014 day ${3 + (i % 8)}`
            : `No engagement yet \u2014 day ${1 + (i % 3)}`;
    return { leadId: l.id, company: l.company, contact: l.contactName, signal: l.top.type, state, label, detail };
  });
}

export const TRACK_METRICS: { label: string; value: string; note: string }[] = [
  { label: "Sent", value: "41", note: "over 3 weeks" },
  { label: "Delivered", value: "40", note: "1 hard bounce" },
  { label: "Opened", value: "27", note: "66% of delivered" },
  { label: "Replied", value: "9", note: "22% of delivered" },
  { label: "Meetings", value: "4", note: "10% of delivered" },
];

export const REPLY_MIX: { label: string; count: number; pct: number }[] = [
  { label: "Interested", count: 4, pct: 44 },
  { label: "Not this quarter", count: 3, pct: 33 },
  { label: "Wrong person", count: 2, pct: 23 },
];

export const LOOP_INSIGHTS: { title: string; body: string }[] = [
  {
    title: "Reliability signals reply best",
    body: "Companies found via status-page incidents replied at 31% against 22% overall \u2014 from the smallest source in the run. Worth weighting up.",
  },
  {
    title: "Funding alone underperforms",
    body: "Funding-only leads replied at 12%. Paired with a hiring signal they hit 29%. Treat funding as a multiplier, not a trigger.",
  },
  {
    title: "Two \u201cwrong person\u201d replies",
    body: "Both were VP Engineering at 200+ headcount, where the real owner is Head of SRE. We have adjusted the seniority rule for that band.",
  },
  {
    title: "Your GTM-hiring hunch",
    body: "7 leads, 1 open, 0 replies. It did not hold. We will drop it from the next graph unless you want it kept.",
  },
];

export const NEXT_ACTIONS: { do: string; why: string }[] = [
  { do: "Reply to the 4 interested threads", why: "Two are 3 days old \u2014 median time-to-cold in your data is 5." },
  { do: "Re-route 2 leads to Head of SRE", why: "Wrong-person replies, contact path already corrected." },
  { do: "Re-run with reliability weighted 1.5\u00d7", why: "Best-performing signal, smallest pool. 31 companies unscanned." },
];

/* ── conversations ────────────────────────────────────────────────────── */

export type ConvThread = {
  leadId: string;
  company: string;
  contact: string;
  city: string;
  signal: SignalType;
  state: string;
  message: string;
  meta: string;
  suggestion: string;
  by: string;
  actLabel: string;
};

const CONV_TEMPLATES: { s: string; m: string; sug: string; by: string; act: string }[] = [
  { s: "Meeting booked", m: "Thursday 10:00 works. Send an invite and I will bring our platform lead.", sug: "Send the invite with one line of context, nothing attached. Bring the trace of their own stack shape.", by: "Opener Writer (SDR)", act: "Send invite" },
  { s: "Interested", m: "Interesting timing \u2014 we just lost a night to a p99 spike. What does onboarding look like?", sug: "They named the pain themselves. Answer onboarding in two sentences and ask for 20 minutes, not a demo.", by: "Opener Writer (SDR)", act: "Use this reply" },
  { s: "Not this quarter", m: "Budget is locked until January. Ping me then?", sug: "Set a January reminder and mute them from the sequence. I will re-check their signals before you write again.", by: "Brief Writer (AE Support)", act: "Snooze to January" },
  { s: "Wrong person", m: "Not me \u2014 talk to our Head of SRE.", sug: "Their Head of SRE is already in your backups. I have corrected the seniority rule for 200+ headcount.", by: "Entity Matcher (RevOps)", act: "Route to backup" },
  { s: "Interested", m: "How is this different from what we built on OpenTelemetry?", sug: "This is a buy-versus-build question. Lead with the maintenance cost of their own collector, not features.", by: "Brief Writer (AE Support)", act: "Use this reply" },
  { s: "Meeting booked", m: "Booked for Tuesday. Can you show it on a stack like ours?", sug: "Yes \u2014 and their tracing commits tell you exactly which services to mirror in the demo.", by: "Incident Watcher (SDR)", act: "Prep the demo" },
  { s: "Interested", m: "Send pricing and I will take it to our CTO.", sug: "Their CTO owns the budget and is in your backups. Send pricing and offer to join that conversation.", by: "Opener Writer (SDR)", act: "Use this reply" },
  { s: "Not this quarter", m: "We just signed with someone else six weeks ago.", sug: "Mark as closed-lost with the reason. I will watch for renewal timing in eleven months.", by: "Brief Writer (AE Support)", act: "Log as lost" },
  { s: "Interested", m: "Curious. Who else like us uses it?", sug: "Two of your customers match their shape. Name them, then ask for the 20 minutes.", by: "Opener Writer (SDR)", act: "Use this reply" },
];

export function buildThreads(leads: Lead[]): ConvThread[] {
  const named = namedLeads(leads);
  const count = Math.max(4, Math.min(9, named.length || 1));
  return wrapSlice(named, 0, count).map((l, i) => {
    const c = CONV_TEMPLATES[i % CONV_TEMPLATES.length] as (typeof CONV_TEMPLATES)[number];
    return {
      leadId: l.id,
      company: l.company,
      contact: l.contactName,
      city: l.city,
      signal: l.top.type,
      state: c.s,
      message: c.m,
      meta: `Replied ${1 + (i % 5) === 1 ? "yesterday" : `${1 + (i % 5)} days ago`}. The sequence stopped automatically.`,
      suggestion: c.sug,
      by: c.by,
      actLabel: c.act,
    };
  });
}

/* ── deals ────────────────────────────────────────────────────────────── */

export const DEAL_STAGES = ["Meeting booked", "Evaluating", "Proposal", "Won"] as const;
const DEAL_SPREAD = [2, 2, 1, 2];
const SQUADS = ["Job-Post Watcher (SDR)", "Registry Crawler (Research Analyst)", "Entity Matcher (RevOps)", "Stack Detector (Sales Engineer)"];

export type DealCard = {
  leadId: string;
  company: string;
  value: string;
  who: string;
  foundBy: string;
  signal: string;
  next: string;
  /** The deal is in the last stage: won. */
  nextIsWon: boolean;
  /** The next move is the one to make now (the highlighter's, one on the board). */
  nudge: boolean;
};

export function buildDealBoard(leads: Lead[]): { stage: string; deals: DealCard[] }[] {
  const named = namedLeads(leads);
  if (named.length === 0) return DEAL_STAGES.map((stage) => ({ stage, deals: [] }));
  let di = 0;
  return DEAL_STAGES.map((stage, i) => {
    const count = DEAL_SPREAD[i] ?? 1;
    const deals: DealCard[] = [];
    for (let k = 0; k < count; k++) {
      const l = named[di % named.length] as Lead;
      di++;
      const dealValue = l.deal.split("\u2013")[1] ?? l.deal;
      const next =
        i === DEAL_STAGES.length - 1
          ? "Onboarding starts Monday"
          : i === 0
            ? `Meeting ${["Tue 10:00", "Thu 14:00"][k % 2]}`
            : i === 1
              ? `Security review, day ${4 + k * 3}`
              : `Proposal sent ${8 + k * 3} days ago \u2014 I would nudge via the warm path`;
      deals.push({
        leadId: l.id,
        company: l.company,
        value: dealValue,
        who: `${l.contactName}, ${l.contactRole}`,
        foundBy: SQUADS[(di + i) % SQUADS.length] as string,
        signal: `${l.top.type} signal, ${l.top.ago}`,
        next,
        nextIsWon: i === DEAL_STAGES.length - 1,
        nudge: i === 2,
      });
    }
    return { stage, deals };
  });
}

export const DEAL_STATS: { label: string; value: string }[] = [
  { label: "Open pipeline", value: "\u20ac214k" },
  { label: "Weighted", value: "\u20ac96k" },
  { label: "Won this quarter", value: "\u20ac62k" },
  { label: "Median cycle", value: "38 days" },
];
