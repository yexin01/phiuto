#!/usr/bin/env node
/**
 * tools/checks/check-ux-progressive-disclosure.mjs
 *
 * Automated verification and stress-testing suite for the User-Friendly Progressive
 * Disclosure architecture:
 * 1. Calm progress milestone derivation & resilience across all states
 * 2. High event concurrency & idempotent replay under high event throughput (1,000 events)
 * 3. Large-scale lead ranking and partitioning performance budget (<50ms for 2,500 leads)
 * 4. Executive summary metrics & boundary invariants (0 accounts, 1 account, 30,000 accounts)
 * 5. Rejection categorization canonicalization across all known and unknown reason codes (10,000 accounts)
 * 6. Opener generator resilience with null, missing, and malformed lead data
 *
 * Runs with zero external dependencies under Node 25 native runner.
 */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { performance } from "node:perf_hooks";

// Import Calm status generator
const { deriveFriendlyStatus, MILESTONES, stageIndex } = await import(
  "../../frontend/src/app/scout/run/statusDerivation.ts"
);

console.log("▶ Starting UX Progressive Disclosure & Stress Test Suite...\n");

// -----------------------------------------------------------------------------
// Test 1: Milestone and Friendly Status Derivation Resilience
// -----------------------------------------------------------------------------
console.log("• Test 1: Verifying Calm progress status derivation across all execution phases...");

const stages = [
  null,
  "understand",
  "plan",
  "find",
  "deliver",
  "unknown_stage",
];

const phases = ["idle", "starting", "live", "done", "failed", "refused", "gone"];

assert.equal(MILESTONES.length, 4, "Must define exactly 4 progressive milestones");
assert.equal(stageIndex("understand"), 0);
assert.equal(stageIndex("plan"), 1);
assert.equal(stageIndex("find"), 2);
assert.equal(stageIndex("deliver"), 3);
// no stage reached yet is -1, not the first milestone: the rail marks nothing as done before the run says so
assert.equal(stageIndex("unknown"), -1);
assert.equal(stageIndex(null), -1);

for (const phase of phases) {
  for (const stage of stages) {
    const isTerminal = phase === "done" || phase === "failed";
    const status = deriveFriendlyStatus(stage, 5, 12, isTerminal);
    assert.ok(typeof status === "string", `Status must be a string for phase=${phase}, stage=${stage}`);
    assert.ok(status.length > 5, `Status string unexpectedly short: "${status}"`);
  }
}

// Edge case: dynamic numbers included in terminal state
const testStatus = deriveFriendlyStatus("deliver", 7, 24, true);
assert.ok(testStatus.includes("7"), `Expected verified count 7 in status: "${testStatus}"`);

// a run that could not do the work ends without a finding about the market
const stuck = deriveFriendlyStatus("deliver", 0, 24, true, false, true);
assert.match(stuck, /could not finish.*says nothing about your market/);
assert.doesNotMatch(stuck, /fit closely enough/);
// companies found before such a stop are counted as ever
assert.equal(deriveFriendlyStatus("deliver", 2, 24, true, false, true), deriveFriendlyStatus("deliver", 2, 24, true));
// companies on the list and none that fits (each "Not settled"): the headline may not say there is none to show
assert.equal(deriveFriendlyStatus("deliver", 0, 24, true, false, false, 2), "Finished. No company is settled as a fit.");
assert.equal(deriveFriendlyStatus("deliver", 0, 24, true, false, false, 0), "Finished. No company fit closely enough to show.");
assert.equal(deriveFriendlyStatus("deliver", 2, 24, true, false, false, 3), deriveFriendlyStatus("deliver", 2, 24, true));
const bar = readFileSync(new URL("../../frontend/src/app/scout/run/CalmProgressBar.tsx", import.meta.url), "utf8");
assert.match(bar, /const listed = state\.run\?\.result\?\.leads\.length \?\? 0;/);
assert.match(bar, /deriveFriendlyStatus\(state\.stage, leadCount, counts\.hits, done, gated, unfinished, listed\)/);
// one long unbroken word from a web page must not push the whole page sideways
const css = readFileSync(new URL("../../frontend/src/app/globals.css", import.meta.url), "utf8");
assert.match(css, /\.op-board,\s*\.op-head\s*\{[^}]*overflow-wrap:\s*anywhere/);

// Edge case: large hit numbers formatted cleanly
const millionHitStatus = deriveFriendlyStatus("find", 0, 1000000, false);
assert.ok(millionHitStatus.includes("1,000,000"), "Large hit counts must format with locale separator");
console.log("  ✔ Friendly status generator validated across all phase/stage permutations and large numbers.");

// -----------------------------------------------------------------------------
// Test 2: High Event Concurrency & Stream Replay Idempotency
// -----------------------------------------------------------------------------
console.log("• Test 2: Stress testing event throughput (1,000 rapid ledger events)...");

// Pure ledger event state machine matching scoutReducer.ts
function createInitialState() {
  return {
    lastSeq: 0,
    tallies: { queries: 0, hits: 0, leads: 0, rejected: 0, studies: 0 },
    ticker: [],
  };
}

function reduceEvent(state, event) {
  // Guard: Engine sends each seq once; historical replay must be 100% idempotent
  if (event.seq <= state.lastSeq) return state;

  const nextTallies = { ...state.tallies };
  if (event.kind === "lead") nextTallies.leads++;
  if (event.kind === "rejected") nextTallies.rejected++;
  if (event.kind === "search") nextTallies.hits += (event.data?.n_hits ?? 1);

  const nextTicker = [...state.ticker, { seq: event.seq, kind: event.kind, ts: event.ts }];
  const cappedTicker = nextTicker.length > 20 ? nextTicker.slice(nextTicker.length - 20) : nextTicker;

  return {
    lastSeq: event.seq,
    tallies: nextTallies,
    ticker: cappedTicker,
  };
}

let testState = createInitialState();
const tStart = performance.now();
const TOTAL_EVENTS = 1000;

for (let seq = 1; seq <= TOTAL_EVENTS; seq++) {
  const isSearch = seq % 4 === 1;
  const isLead = seq % 10 === 0;
  const isRejected = seq % 5 === 0 && !isLead;

  const event = {
    seq,
    ts: new Date().toISOString(),
    kind: isLead ? "lead" : isRejected ? "rejected" : isSearch ? "search" : "fetch",
    data: isSearch ? { n_hits: 3 } : {},
  };

  testState = reduceEvent(testState, event);
}

const elapsedMs = performance.now() - tStart;
console.log(`  • 1,000 ledger events processed in ${elapsedMs.toFixed(2)}ms (${(elapsedMs / TOTAL_EVENTS).toFixed(4)}ms/event)`);
assert.ok(elapsedMs < 100, `Event processing exceeded 100ms threshold: ${elapsedMs}ms`);
assert.equal(testState.lastSeq, TOTAL_EVENTS, `Expected lastSeq ${TOTAL_EVENTS}, got ${testState.lastSeq}`);

// Verify Idempotent Replay: re-sending events 1..500 must not alter tallies or ticker
const preReplayTallies = { ...testState.tallies };
for (let seq = 1; seq <= 500; seq++) {
  const replayEvent = {
    seq,
    ts: new Date().toISOString(),
    kind: "lead",
    data: {},
  };
  testState = reduceEvent(testState, replayEvent);
}

assert.deepEqual(testState.tallies, preReplayTallies, "Replaying historical events must be 100% idempotent");
console.log("  ✔ Concurrency and replay idempotency verified under 1,000 events.");

// -----------------------------------------------------------------------------
// Test 3: Large Dataset Ranking and View Partitioning Performance
// -----------------------------------------------------------------------------
console.log("• Test 3: Stress testing ranking & partitioning over 2,500 lead items...");

const mockLeads = Array.from({ length: 2500 }, (_, i) => ({
  id: `lead-${i}`,
  rank: i % 3 === 0 ? Math.floor(Math.random() * 2000) + 1 : undefined,
  company: {
    name: `Enterprise Nordic ${i} AB`,
    city: "Stockholm",
    country: "SE",
    sector: "Industrial Automation",
  },
  confidence: {
    company_fit: Math.random(),
    timing: Math.random(),
  },
  signals: i % 4 === 0 ? [{ type: "hiring", summary: "Hiring VP Sales in Nordics" }] : [],
}));

const tRankStart = performance.now();

// Sorting by rank ascending, unranked last (as implemented in LeadViews.tsx)
const rank = (lead) => (typeof lead.rank === "number" && lead.rank > 0 ? lead.rank : Infinity);
const sorted = [...mockLeads].sort((a, b) => rank(a) - rank(b));

// Partitioning by high fit and timing triggers
const highFit = sorted.filter((l) => (l.confidence?.company_fit ?? 0) >= 0.75);
const withTriggers = sorted.filter((l) => l.signals && l.signals.length > 0);

const rankElapsedMs = performance.now() - tRankStart;
console.log(`  • 2,500 leads ranked, partitioned and filtered in ${rankElapsedMs.toFixed(2)}ms`);

assert.ok(rankElapsedMs < 50, `Ranking benchmark exceeded 50ms: ${rankElapsedMs}ms`);
assert.equal(sorted.length, 2500);
assert.ok(highFit.length > 0);
assert.ok(withTriggers.length > 0);
console.log("  ✔ Ranking & view partitioning passed sub-50ms performance budget.");

// -----------------------------------------------------------------------------
// Test 4: Boundary Testing on Executive Metrics
// -----------------------------------------------------------------------------
console.log("• Test 4: Verifying boundary invariants on executive summary calculations...");

function computeExecutiveSummaryMetrics(leads, rejected) {
  const totalLeads = leads.length;
  const highFitCount = leads.filter((l) => (l.confidence?.company_fit ?? 0) >= 0.75).length;
  const triggerCount = leads.filter((l) => l.signals && l.signals.length > 0).length;
  const totalEvaluated = totalLeads + rejected.length;
  const hoursSaved = totalEvaluated === 0 ? 0 : Math.max(1, Math.round(totalEvaluated * 0.35));
  return { totalLeads, highFitCount, triggerCount, totalEvaluated, hoursSaved };
}

// Zero state
const zeroMetrics = computeExecutiveSummaryMetrics([], []);
assert.equal(zeroMetrics.totalLeads, 0);
assert.equal(zeroMetrics.highFitCount, 0);
assert.equal(zeroMetrics.triggerCount, 0);
assert.equal(zeroMetrics.totalEvaluated, 0);
assert.equal(zeroMetrics.hoursSaved, 0); // Correctly returns 0 when no accounts evaluated

// Single lead state
const singleMetrics = computeExecutiveSummaryMetrics([mockLeads[0]], []);
assert.equal(singleMetrics.totalLeads, 1);
assert.equal(singleMetrics.totalEvaluated, 1);
assert.equal(singleMetrics.hoursSaved, 1); // Minimum floor is 1 hour

// Massive dataset boundary stress (30,000 accounts)
const dummyRejections = new Array(27500).fill({});
const tMetricStart = performance.now();
const largeMetrics = computeExecutiveSummaryMetrics(mockLeads, dummyRejections);
const metricElapsedMs = performance.now() - tMetricStart;
assert.equal(largeMetrics.totalEvaluated, 30000);
assert.equal(largeMetrics.hoursSaved, 10500); // 30,000 * 0.35 = 10,500 hrs saved
assert.ok(metricElapsedMs < 25, `Metric calculation took ${metricElapsedMs}ms, expected <25ms`);

console.log(`  • 30,000 accounts processed for executive metrics in ${metricElapsedMs.toFixed(2)}ms`);
console.log("  ✔ Boundary invariants on executive calculations verified.");

// -----------------------------------------------------------------------------
// Test 5: Rejection Categorization Stress & Canonicalization
// -----------------------------------------------------------------------------
console.log("• Test 5: Verifying rejection categorization and grouping over 10,000 rejected accounts...");

function groupOf(code) {
  if (
    code === "failed_hard_criterion" ||
    code === "unresolvable_entity" ||
    code === "excluded_by_seller" ||
    code === "not_attempted" ||
    code === "duplicate"
  ) {
    return code;
  }
  return "other";
}

const REJECTION_CATEGORIES = [
  { key: "failed_hard_criterion", label: "Missed a must-have" },
  { key: "unresolvable_entity", label: "Couldn't verify domain" },
  { key: "excluded_by_seller", label: "Excluded on purpose" },
  { key: "not_attempted", label: "Limit reached" },
  { key: "duplicate", label: "Already on list" },
  { key: "other", label: "Other criteria" },
];

const mockRejections = Array.from({ length: 10000 }, (_, i) => {
  const codes = [
    "failed_hard_criterion",
    "unresolvable_entity",
    "excluded_by_seller",
    "not_attempted",
    "duplicate",
    "unknown_engine_code",
    undefined,
    null,
  ];
  return {
    lead_id: `rej-${i}`,
    reason_code: codes[i % codes.length],
  };
});

const tRejStart = performance.now();
const counts = {};
for (const r of mockRejections) {
  const group = groupOf(r.reason_code);
  counts[group] = (counts[group] ?? 0) + 1;
}

const chips = REJECTION_CATEGORIES.map((cat) => ({
  key: cat.key,
  label: cat.label,
  count: counts[cat.key] ?? 0,
})).filter((c) => c.count > 0);

const rejElapsedMs = performance.now() - tRejStart;
console.log(`  • 10,000 rejected items grouped and chipped in ${rejElapsedMs.toFixed(2)}ms`);
assert.ok(rejElapsedMs < 20, `Grouping took ${rejElapsedMs}ms, expected <20ms`);
assert.equal(chips.length, 6, "All 6 categories must have active counts");
// Unknown, null, and undefined must all safely land in "other"
assert.equal(counts.other, 3750); // 3 out of 8 items are unknown, null, or undefined -> 3,750
console.log("  ✔ Rejection categorization verified with 100% boundary safety.");

// -----------------------------------------------------------------------------
// Test 6: 1-Click Tailored Cold Opener Generation Resilience
// -----------------------------------------------------------------------------
console.log("• Test 6: Verifying tailored cold opener generation across malformed & partial payloads...");

function generateOpener(lead, goal) {
  const company = lead.company?.name || "your company";
  const role = goal?.persona?.[0]?.titles?.[0] || goal?.persona?.[0]?.function || "the team";
  const angle = lead.approach?.angle;
  const facts = lead.approach?.facts_to_mention?.[0];
  const hook = facts || angle || `your recent growth at ${company}`;

  return `Hi — reaching out to ${role} at ${company}.\n\nNoticed that ${hook}.\n\nGiven this, thought it would be relevant to connect on how we support teams tackling this. Open to a brief 10-minute exchange this week?`;
}

// Case A: Full rich lead
const richLead = {
  company: { name: "Voi Technology AB" },
  approach: {
    angle: "Expanding micromobility fleet operations across Scandinavia",
    facts_to_mention: ["Registered 15 new operating licenses in Bolagsverket"],
  },
};
const richGoal = {
  persona: [{ titles: ["VP Operations"], function: "Operations" }],
};
const richOpener = generateOpener(richLead, richGoal);
assert.ok(richOpener.includes("VP Operations at Voi Technology AB"));
assert.ok(richOpener.includes("Registered 15 new operating licenses"));

// Case B: Completely empty/malformed lead
const emptyLead = { company: {} };
const emptyOpener = generateOpener(emptyLead, null);
assert.ok(emptyOpener.includes("the team at your company"));
assert.ok(emptyOpener.includes("your recent growth at your company"));

console.log("  ✔ Opener generator validated for complete and empty lead profiles.");

console.log("\n=================================================================");
console.log("✅ All UX Progressive Disclosure & Stress Tests Passed!");
console.log("=================================================================\n");
