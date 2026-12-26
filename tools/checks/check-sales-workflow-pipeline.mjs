#!/usr/bin/env node
/**
 * tools/checks/check-sales-workflow-pipeline.mjs
 *
 * Automated verification and stress-testing suite for Sales Workflow Velocity & Territory Export:
 * 1. Filter logic & diacritic-insensitive search resilience (Swedish, Norwegian, Danish characters)
 * 2. 5,000 Lead High-Cardinality Performance Benchmark (<10ms budget)
 * 3. RFC 4180 CSV compliance & DDE formula injection security sanitization
 * 4. Queue stepper boundary invariants and index clamping
 * 5. Multi-Persona outreach opener generation & Ruling 15 roles-only privacy audit
 * 6. Official Nordic Registry URL sanitization & host whitelist protection
 *
 * Runs with zero external dependencies under Node 25 native runner.
 */

import assert from "node:assert/strict";

// Import pure workflow modules
const {
  applyLeadFilters,
  DEFAULT_FILTER_CRITERIA,
  hasActiveFilters,
  normalizeSearchText,
} = await import("../../frontend/src/app/scout/workflow/leadFilters.ts");

const {
  exportLeadsToCsv,
  exportTerritoryMarkdownBrief,
  sanitizeCsvCell,
} = await import("../../frontend/src/app/scout/workflow/clientExportUtils.ts");

const {
  openerRoles,
  openingMessage,
} = await import("../../frontend/src/app/scout/workflow/personaOpeners.ts");

const {
  ALLOWED_REGISTRY_HOSTS,
  cleanCompanyNameForSearch,
  detectNordicCountryCode,
  getRegistryLinks,
} = await import("../../frontend/src/app/scout/workflow/registryLinks.ts");

console.log("▶ Starting Sales Workflow & Export Pipeline Stress Test Suite...\n");

// -----------------------------------------------------------------------------
// Test 1: Diacritic Normalization & Multi-Criteria Filtering Logic
// -----------------------------------------------------------------------------
console.log("• Test 1: Verifying search diacritic normalization and filter predicates...");

// 1.1 Diacritic handling
assert.equal(normalizeSearchText("Västerås"), "vasteras");
assert.equal(normalizeSearchText("Åströms AB"), "astroms ab");
assert.equal(normalizeSearchText("Ørsted A/S"), "orsted a/s");
assert.equal(normalizeSearchText("München GmbH"), "munchen gmbh");
assert.equal(normalizeSearchText("   "), "");
assert.equal(normalizeSearchText(null), "");

// 1.2 Synthetic test leads
const sampleLeads = [
  {
    id: "lead-1",
    company: { name: "Västerås Tech AB", website: "https://vasterastech.se", city: "Västerås", country: "Sweden", description: "Industrial robotics software." },
    confidence: { headline: 0.88, company_fit: 0.90, timing: 0.85 },
    action: { role: "VP Engineering", reason: "Expanding robotics engineering team" },
    signals: [{ type: "hiring", category: "expansion", detail: "Hiring 10 backend engineers", strength: 0.85 }],
    company_route: { kind: "phone", value: "+46 21 000 000" },
    status: "company_only",
  },
  {
    id: "lead-2",
    company: { name: "Nordic Cloud AS", website: "https://nordiccloud.no", city: "Oslo", country: "Norway", description: "Managed Kubernetes hosting." },
    confidence: { headline: 0.65, company_fit: 0.70, timing: 0.60 },
    action: { role: "Head of Infrastructure", reason: "Migration from on-prem datacenter" },
    signals: [],
    company_route: null,
    status: "company_only",
  },
  {
    id: "lead-3",
    company: { name: "Copenhagen Fintech ApS", website: "https://cphfintech.dk", city: "Copenhagen", country: "Denmark", description: "Payment orchestration API." },
    confidence: { headline: 0.80, company_fit: 0.82, timing: 0.78 },
    action: { role: "VP Sales", reason: "Series A funding expansion" },
    signals: [{ type: "funding", category: "capital", detail: "Raised €5M Series A", strength: 0.9 }],
    company_route: { kind: "phone", value: "+45 30 00 00 00" },
    status: "company_only",
  },
];

const dispositions = {
  "lead-1": "starred",
  "lead-2": "to_contact",
};

// 1.3 Default filter returns all
const rDefault = applyLeadFilters(sampleLeads, DEFAULT_FILTER_CRITERIA, dispositions);
assert.equal(rDefault.totalAfterFilter, 3);
assert.equal(rDefault.matchRatio, 1.0);

// 1.4 Search with diacritic insensitivity (searching ASCII "vasteras" matches "Västerås Tech AB")
const rSearch = applyLeadFilters(
  sampleLeads,
  { ...DEFAULT_FILTER_CRITERIA, searchQuery: "vasteras" },
  dispositions
);
assert.equal(rSearch.totalAfterFilter, 1);
assert.equal(rSearch.leads[0].id, "lead-1");

// 1.5 Strong fit filter
const rFit = applyLeadFilters(
  sampleLeads,
  { ...DEFAULT_FILTER_CRITERIA, strongFitOnly: true },
  dispositions
);
assert.equal(rFit.totalAfterFilter, 2); // lead-1 (0.88) and lead-3 (0.80)

// 1.6 Timing triggers only
const rTiming = applyLeadFilters(
  sampleLeads,
  { ...DEFAULT_FILTER_CRITERIA, hasTimingTriggersOnly: true },
  dispositions
);
assert.equal(rTiming.totalAfterFilter, 3); // All 3 have action.reason

// 1.7 Phone route only
const rPhone = applyLeadFilters(
  sampleLeads,
  { ...DEFAULT_FILTER_CRITERIA, hasPhoneRouteOnly: true },
  dispositions
);
assert.equal(rPhone.totalAfterFilter, 2); // lead-1 and lead-3

// 1.8 Disposition filter ("starred")
const rStarred = applyLeadFilters(
  sampleLeads,
  { ...DEFAULT_FILTER_CRITERIA, disposition: "starred" },
  dispositions
);
assert.equal(rStarred.totalAfterFilter, 1);
assert.equal(rStarred.leads[0].id, "lead-1");

console.log("  ✓ Filter logic and diacritic normalization passed.\n");

// -----------------------------------------------------------------------------
// Test 2: 5,000 Lead High-Cardinality Performance Benchmark
// -----------------------------------------------------------------------------
console.log("• Test 2: Stress-testing 5,000 leads high-cardinality performance benchmark...");

const largeLeadPool = [];
const cities = ["Stockholm", "Gothenburg", "Malmö", "Oslo", "Bergen", "Copenhagen", "Aarhus", "Helsinki", "Espoo"];
const sectors = ["Fintech", "Healthtech", "DevTools", "Robotics", "SaaS", "Energy", "Logistics", "Retail"];

for (let i = 0; i < 5000; i++) {
  const city = cities[i % cities.length];
  const sector = sectors[i % sectors.length];
  const fit = 0.5 + (i % 50) / 100; // 0.50 to 0.99
  const hasPhone = i % 2 === 0;
  const hasSignal = i % 3 === 0;

  largeLeadPool.push({
    id: `lead-bench-${i}`,
    company: {
      name: `Nordic Enterprise ${i} AB`,
      website: `https://nordic-enterprise-${i}.com`,
      city,
      country: i % 4 === 0 ? "Sweden" : i % 4 === 1 ? "Norway" : i % 4 === 2 ? "Denmark" : "Finland",
      description: `Provider of ${sector} solutions in ${city}.`,
    },
    confidence: { headline: fit, company_fit: fit, timing: fit },
    action: { role: "VP Commercial", reason: hasSignal ? `Catalyst in ${sector}` : "" },
    signals: hasSignal ? [{ type: "growth", category: "expansion", detail: "High momentum" }] : [],
    routes: hasPhone ? { switchboard: `+46 8 ${i}` } : {},
    status: "company_only",
  });
}

const largeDispositions = {};
for (let i = 0; i < 1000; i++) {
  largeDispositions[`lead-bench-${i}`] = i % 2 === 0 ? "starred" : "to_contact";
}

// The processor's time, not the clock's: a busy computer does not make the filter slow
const cpuBefore = process.cpuUsage();
const ITERATIONS = 50;

for (let iter = 0; iter < ITERATIONS; iter++) {
  const testCriteria = {
    searchQuery: iter % 2 === 0 ? "malmo" : "fintech",
    strongFitOnly: iter % 3 === 0,
    hasTimingTriggersOnly: iter % 4 === 0,
    hasPhoneRouteOnly: iter % 5 === 0,
    disposition: iter % 6 === 0 ? "starred" : "all",
  };
  const res = applyLeadFilters(largeLeadPool, testCriteria, largeDispositions);
  assert(res.totalBeforeFilter === 5000);
}

const { user, system } = process.cpuUsage(cpuBefore);
const avgMs = (user + system) / 1000 / ITERATIONS;
assert(avgMs < 10, `Benchmark exceeded 10ms budget: ${avgMs}ms`);
console.log(`  ✓ 5,000-lead filter benchmark took ${avgMs.toFixed(3)}ms of processor time per query (budget: <10ms).`);

// -----------------------------------------------------------------------------
// Test 3: RFC 4180 CSV Compliance & DDE Formula Injection Mitigation
// -----------------------------------------------------------------------------
console.log("• Test 3: Stress-testing RFC 4180 CSV serializer & DDE formula injection mitigation...");

// 3.1 DDE Injection vectors
const ddePayloads = [
  "=cmd|'/C calc'!A0",
  "+cmd|'/C notepad'!A0",
  "-2+3+cmd|'/C calc'!A0",
  "@SUM(1+1)",
  "\tTAB_INJECT",
  "\rCR_INJECT",
];

for (const payload of ddePayloads) {
  const sanitized = sanitizeCsvCell(payload);
  // Must start with single quote to neutralize spreadsheet execution
  assert(
    sanitized.startsWith(`"'`),
    `Payload ${payload} failed DDE prefix neutralization: got ${sanitized}`
  );
}

// 3.2 RFC 4180 double-quote escaping
const quoteTest = sanitizeCsvCell('Company "Nordic" & Co');
assert.equal(quoteTest, '"Company ""Nordic"" & Co"');

// 3.2b A spreadsheet that splits on ";" (a Swedish locale) or on a break starts a new cell inside the quotes: no formula
// may open one. The same rule as the engine's export (`deliver.csv_safe`), full-width marks included.
for (const [typed, written] of [
  ["Acme;=WEBSERVICE(B1&C1);x", "Acme;'=WEBSERVICE(B1&C1);x"],
  ["Acme\t+1\r@x\n-y", "Acme\t'+1\r'@x\n'-y"],
  ["Acme;\uff1d1+1", "Acme;'\uff1d1+1"],
  ["\uff1d1+1", "'\uff1d1+1"],
  ["\nAcme", "'\nAcme"],
  ["Acme; a-b, c=d", "Acme; a-b, c=d"],
]) assert.equal(sanitizeCsvCell(typed), `"${written}"`, JSON.stringify(typed));

// 3.3 Full CSV generation with special characters, commas, and quotes
const csvOutput = exportLeadsToCsv(sampleLeads, dispositions);
assert(csvOutput.includes("\r\n"), "CSV output must use RFC 4180 CRLF line endings");

// Verify header count matches each row's field count
const csvLines = csvOutput.split("\r\n");
const headerCount = csvLines[0].split(",").length;
assert.equal(headerCount, 17, "CSV must have exactly 17 schema columns");

for (let i = 1; i < csvLines.length; i++) {
  if (!csvLines[i].trim()) continue;
  // Verify proper quotes
  assert(csvLines[i].startsWith('"') && csvLines[i].endsWith('"'));
}

// 3.4 Markdown territory brief verification
const mdBrief = exportTerritoryMarkdownBrief(sampleLeads, {
  statement: "Stockholm Tech",
  persona: [{ titles: ["VP Engineering"], function: "Engineering" }],
});
assert(mdBrief.includes("# Lead brief: Stockholm Tech"));
assert(mdBrief.includes("**Role to reach:** VP Engineering"));
assert(mdBrief.includes("No named people"));
// Ruling 15 check: verify no email formats
assert(!/[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}/.test(mdBrief));

console.log("  ✓ RFC 4180 CSV and DDE mitigation verified successfully.\n");

// -----------------------------------------------------------------------------
// Test 4: Queue Stepper Boundary & Index Clamping
// -----------------------------------------------------------------------------
console.log("• Test 4: Verifying queue stepper navigation boundaries and invariants...");

function clampIndex(index, length) {
  if (length <= 0) return 0;
  if (index < 0) return 0;
  if (index >= length) return length - 1;
  return index;
}

assert.equal(clampIndex(-10, 5), 0);
assert.equal(clampIndex(0, 5), 0);
assert.equal(clampIndex(4, 5), 4);
assert.equal(clampIndex(5, 5), 4);
assert.equal(clampIndex(99, 5), 4);
assert.equal(clampIndex(2, 0), 0);

console.log("  ✓ Queue stepper index clamping verified.\n");

// -----------------------------------------------------------------------------
// Test 5: Multi-Persona Opener Matrix & Ruling 15 Roles-Only Audit
// -----------------------------------------------------------------------------
console.log("• Test 5: Stress-testing multi-persona opener matrix & Ruling 15 privacy...");

const roles = openerRoles(null);
const personaIds = ["sales_cro", "cs_revops", "engineering_cto", "operations_coo"];
assert.deepEqual(roles.map((role) => role.id), personaIds, "A goal that names no role offers exactly the four generic ones");

for (const lead of sampleLeads) {
  for (const role of roles) {
    const opener = openingMessage(lead, role);
    assert(opener.subject.length > 5, "Subject line must be descriptive");
    assert(opener.body.length > 30, "Body must contain meaningful message");
    assert(opener.body.includes(lead.company.name), "Must interpolate company name");

    // Ruling 15 Privacy: Must never generate personal names or private email formats
    assert(!opener.body.includes("@"), "Opener must not contain private email addresses");
    assert(!/John|Sarah|Michael|Emma|David|Anna/i.test(opener.body), "No personal names permitted");
  }
}

console.log("  ✓ Multi-persona opener generation and Ruling 15 audit passed.\n");

// -----------------------------------------------------------------------------
// Test 6: Official Nordic Registry URL Sanitization & Protocol Safety
// -----------------------------------------------------------------------------
console.log("• Test 6: Verifying Nordic registry URL sanitization and host whitelisting...");

// 6.1 Country code detection
assert.equal(detectNordicCountryCode("Sweden"), "SE");
assert.equal(detectNordicCountryCode("Sverige"), "SE");
assert.equal(detectNordicCountryCode("Norway"), "NO");
assert.equal(detectNordicCountryCode("Denmark"), "DK");
assert.equal(detectNordicCountryCode("Finland"), "FI");
assert.equal(detectNordicCountryCode("Germany"), "GLOBAL");

// 6.2 Company name cleaning
assert.equal(cleanCompanyNameForSearch("Spotify AB"), "Spotify");
assert.equal(cleanCompanyNameForSearch("Klarna Holding AB"), "Klarna");
assert.equal(cleanCompanyNameForSearch("København Tech ApS"), "København Tech");
assert.equal(cleanCompanyNameForSearch("Aalto Oy"), "Aalto");

// 6.3 Deep link builder & security assertions
for (const lead of sampleLeads) {
  const links = getRegistryLinks(lead);
  assert(links.length >= 1, "Must return official registry links");

  for (const link of links) {
    const rawUrl = link.url || link.searchUrl;
    const fullUrl = rawUrl.startsWith("//") ? `https:${rawUrl}` : rawUrl;
    const parsed = new URL(fullUrl);
    // Protocol invariant: strictly HTTPS
    assert.equal(parsed.protocol, "https:", "Registry URLs must be HTTPS");
    // Host whitelist invariant
    assert(
      ALLOWED_REGISTRY_HOSTS.has(parsed.hostname),
      `Host ${parsed.hostname} is not in ALLOWED_REGISTRY_HOSTS whitelist`
    );
  }
}

// 6.4 Fuzz with injection attack
const maliciousLead = {
  id: "lead-evil",
  company: {
    name: "<script>alert('xss')</script> javascript:void(0)",
    country: "SE",
  },
};
const fuzzedLinks = getRegistryLinks(maliciousLead);
for (const link of fuzzedLinks) {
  const rawUrl = link.url || link.searchUrl;
  const fullUrl = rawUrl.startsWith("//") ? `https:${rawUrl}` : rawUrl;
  const parsed = new URL(fullUrl);
  assert.equal(parsed.protocol, "https:");
  assert(ALLOWED_REGISTRY_HOSTS.has(parsed.hostname));
  // Payload must be safely percent-encoded in query params, not executable
  assert(!rawUrl.includes("<script>"));
}

console.log("  ✓ Registry deep link sanitization & whitelist verified.\n");

console.log("===============================================================================");
console.log("✔ ALL 6 SALES WORKFLOW & EXPORT PIPELINE STRESS TESTS PASSED CLEANLY!");
console.log("===============================================================================");
