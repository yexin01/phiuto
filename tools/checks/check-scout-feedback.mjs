#!/usr/bin/env node
/**
 * The pure parts of the public scout's marks, "scout again", company inputs and attribution:
 * what the browser sends and when it sends nothing, and the words a visitor reads about companies
 * that were set aside and scouts that stopped. The site has no test suite; this loads the modules
 * themselves, with a stand-in for `fetch` and for the browser's storage. No network, no dependency.
 */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { registerHooks } from "node:module";

// the site's modules import each other without an extension, as the bundler allows
registerHooks({
  resolve(specifier, context, next) {
    return next(specifier.startsWith(".") && !/\.(ts|mjs|js)$/.test(specifier) ? `${specifier}.ts` : specifier, context);
  },
});

process.env.NEXT_PUBLIC_ENGINE_URL = "http://localhost:8000";
const stored = new Map();
globalThis.localStorage = {
  getItem: (key) => stored.get(key) ?? null,
  setItem: (key, value) => void stored.set(key, String(value)),
  removeItem: (key) => void stored.delete(key),
  key: (i) => [...stored.keys()][i] ?? null,
  get length() {
    return stored.size;
  },
};
globalThis.window = { addEventListener() {}, removeEventListener() {} };

const sent = [];
const answers = [];
globalThis.fetch = async (url, init) => {
  sent.push({ url, method: init.method, headers: init.headers, body: init.body === undefined ? undefined : JSON.parse(init.body) });
  const [status, body] = answers.shift();
  return new Response(body === null ? null : JSON.stringify(body), { status });
};

const scout = "../../frontend/src/app/scout";
const client = await import(`${scout}/engineClient.ts`);
const inputs = await import(`${scout}/companyInputs.ts`);
const { assessedAny, couldNotFinish, emptyScout, groupOf, mainRejection, GROUPS } = await import(`${scout}/rejections/groups.ts`);
const memory = await import(`${scout}/briefMemory.ts`);
const { TO_DO, competitorUse, fitWords, isStrongFit, sizeUnconfirmed, stoppedSentence, timingUnknown, whatToDo } = await import(`${scout}/words.ts`);
const exports_ = await import(`${scout}/workflow/clientExportUtils.ts`);
const filters = await import(`${scout}/workflow/leadFilters.ts`);
const { REFUSAL_CODES } = await import(`${scout}/types.ts`);
const source = (file) => readFileSync(new URL(`${scout}/${file}`, import.meta.url), "utf8");

// ── company inputs: only what was chosen leaves the form, and a domain list stays a domain list ──
assert.deepEqual(inputs.companyBrief(inputs.NO_COMPANY_INPUTS), {});
assert.deepEqual(inputs.domainsOf("https://Alpha.example/about?x=1, beta.example\nalpha.example;  "), ["alpha.example", "beta.example"]);
// an e-mail address is not turned into a domain: it goes as typed, and the engine refuses it
assert.deepEqual(inputs.domainsOf("someone@alpha.example"), ["someone@alpha.example"]);
assert.deepEqual(inputs.companyBrief({ exclude: "alpha.example", notFor: ["resellers"], sizeBand: "10-49", count: 3 }), {
  exclude: ["alpha.example"],
  not_for: ["resellers"],
  size_band: "10-49",
  n_leads: 3,
});
assert.deepEqual(inputs.companyDraftFrom({ exclude: 7, notFor: ["resellers", "a free sentence"], sizeBand: "huge", count: 4 }), {
  exclude: "",
  notFor: ["resellers"],
  sizeBand: "",
  count: null,
});
assert.deepEqual(inputs.companyPlanLines({ exclude: ["alpha.example"], not_for: ["public_sector"], size_band: "250+", n_leads: 5 }), [
  "Left out of the search: alpha.example.",
  "Not for: public sector.",
  "Company size to look for: 250 or more employees.",
  "Aims for 5 companies that fit.",
]);
assert.deepEqual(inputs.companyPlanLines({}), []);

// the lists the form offers are the engine's own
const engine = readFileSync(new URL("../../backend/phiuto/scoutbrief.py", import.meta.url), "utf8");
for (const { value } of inputs.NOT_FOR_CHOICES) assert.match(engine, new RegExp(`"${value}":`), value);
for (const { value } of inputs.SIZE_CHOICES) assert.ok(engine.includes(`"${value}"`), value);

// ── the owner's requests: closed words, the delete token in its header, nothing without it ──
const first = "a".repeat(32);
const token = "b".repeat(32);
const second = "c".repeat(32);

assert.equal((await client.markLead(first, "lead-1", "good_fit")).code, "no_delete_token");
assert.equal((await client.scoutAgain("https://seller.example", first)).code, "no_delete_token");
assert.equal(sent.length, 0, "a browser that does not own the scout asks nothing");

answers.push([201, { id: first, delete_token: token }]);
assert.equal((await client.startRun("https://seller.example")).ok, true);

answers.push([204, null]);
assert.equal((await client.markLead(first, "lead-1", "bad_fit", "too_big")).ok, true);
assert.equal(sent.at(-1).url, `http://localhost:8000/api/public/runs/${first}/leads/lead-1/feedback`);
assert.equal(sent.at(-1).method, "POST");
assert.equal(sent.at(-1).headers["X-Phiuto-Delete"], token);
assert.equal(sent.at(-1).headers["X-Phiuto-Request"], "1");
assert.deepEqual(sent.at(-1).body, { mark: "bad_fit", reason: "too_big" });
assert.deepEqual(client.readMarks(first), { "lead-1": { mark: "bad_fit", reason: "too_big" } });
assert.equal(client.readMarks(first), client.readMarks(first), "one object per stored state, as a store snapshot must be");

// a reason belongs to "not a fit" only, and a refused mark is not remembered
answers.push([204, null]);
await client.markLead(first, "lead-2", "good_fit", "too_big");
assert.deepEqual(sent.at(-1).body, { mark: "good_fit" });
answers.push([429, { code: "rate_limited" }]);
assert.equal((await client.markLead(first, "lead-3", "good_fit")).ok, false);
assert.equal(client.readMarks(first)["lead-3"], undefined);
answers.push([204, null]);
await client.markLead(first, "lead-2", "clear");
assert.deepEqual(sent.at(-1).body, { mark: "clear" });
assert.equal(client.readMarks(first)["lead-2"], undefined);

// "scout again" sends the website and the earlier scout, and nothing about its companies or marks
answers.push([201, { id: second, delete_token: "d".repeat(32) }]);
assert.equal((await client.scoutAgain("https://seller.example", first)).ok, true);
assert.deepEqual(sent.at(-1).body, { website: "https://seller.example", based_on: first });
assert.equal(sent.at(-1).url, "http://localhost:8000/api/public/runs");
assert.equal(sent.at(-1).headers["X-Phiuto-Delete"], token);
assert.equal(client.hasDeleteToken(second), true, "the new scout's owner is this browser too");

// marks go when the scout does, and a stored mark this page did not write is dropped
client.forgetDeleteToken(first);
assert.deepEqual(client.readMarks(first), {});
const [key] = [...stored.keys()];
stored.set(key, JSON.stringify({ token, at: Date.now(), marks: { x: { mark: "bad_fit", reason: "a sentence about someone" } } }));
assert.deepEqual(client.readMarks(second), {});

// ── companies set aside: the words are true for each way one can be left unchecked ──
const set = (stage, reason_code = "not_attempted") => ({ company_name: "Alpha", domain: "alpha.example", reason_code, stage });
for (const stage of ["queue", "clock", "budget", "something new"]) assert.equal(groupOf(set(stage)), "not_checked", stage);
for (const stage of ["internal_error", "fatal"]) assert.equal(groupOf(set(stage)), "our_fault", stage);
assert.equal(groupOf(set("fetch_failed")), "site_not_loaded");
assert.equal(groupOf(set("ai_preference")), "site_refuses_ai");
assert.equal(groupOf(set("website", "unresolvable_entity")), "unresolvable_entity");
assert.equal(groupOf(set("", "person_not_publicly_identifiable")), "other");
const words = (key) => GROUPS.find((group) => group.key === key);
for (const key of ["our_fault", "site_not_loaded", "site_refuses_ai"]) {
  const { title, chip, meaning } = words(key);
  assert.doesNotMatch(`${title} ${chip} ${meaning}`, /limit/i, key);
}
assert.doesNotMatch(words("not_checked").meaning, /limit/i, "a met goal and a fault reach this group too");
assert.deepEqual(mainRejection([set("internal_error"), set("fatal"), set("queue")]), {
  title: "Not checked because of a fault on our side",
  n: 2,
  total: 3,
});

// a company judged and then turned away is in the "not finished" group too: nothing there may say it was not checked
const unfinished = words("not_checked");
const said = `${unfinished.title} ${unfinished.chip} ${unfinished.meaning}`;
assert.doesNotMatch(`${said} ${emptyScout("budget_ceiling", [set("queue")], 0).why}`, /checked/i);

// "scout again" leaves out the companies on the list; those set aside can come up again (`scoutbrief.previous_scout`)
const owner = readFileSync(new URL(`${scout}/OwnerActions.tsx`, import.meta.url), "utf8");
assert.match(owner, /leaves out every company on this scout’s list/);

// ── a scout that kept nothing says why, and is no finding about the market when nothing was assessed ──
const smaller = "unattainable_within_constraints";
const refused = [set("ai_preference"), set("ai_preference")];
assert.match(emptyScout(smaller, refused, 0).why, /asks not to be read by AI systems, so none was checked/);
assert.equal(emptyScout(smaller, refused, 0).unassessed, true);
assert.equal(emptyScout("budget_ceiling", refused, 0).unassessed, false, "a limit is why it stopped, whatever was set aside");
for (const stage of ["internal_error", "fetch_failed", "queue"]) assert.equal(emptyScout("diminishing_returns", [set(stage)], 0).unassessed, true, stage);
// causes mixed, none judged, some refused: the engine's own rule (deliver.py, "unjudged")
assert.match(emptyScout(smaller, [...refused, set("fetch_failed")], 0).why, /^2 sites ask not to be read by AI systems/);
assert.equal(emptyScout(smaller, [...refused, set("criteria", "failed_hard_criterion")], 0), null, "one was judged");
assert.equal(emptyScout(smaller, refused, 1), null, "a company is on the list");
assert.equal(emptyScout(smaller, [], 0), null);
assert.equal(emptyScout(smaller, [set("criteria", "failed_hard_criterion")], 0), null, "the report counts those itself");
assert.equal(emptyScout(smaller, [set("website", "unresolvable_entity")], 0).unassessed, false);

// ── rows the view does not list (companies the visitor left out, counted and never named): every mix of them and of
// listed rows is worded for what the scout came to, not for what is listed ──
const unreadable = [set("website", "unresolvable_entity"), set("seed", "unresolvable_entity")];
assert.equal(
  emptyScout("diminishing_returns", unreadable, 0, 8).why,
  "8 companies it came to were on the list of companies to leave out. " +
    "For every other company it came to, it found no website it could read as that company's own.",
);
for (const stage of ["queue", "internal_error", "fetch_failed", "ai_preference"]) {
  const { why } = emptyScout("diminishing_returns", [set(stage)], 0, 1);
  assert.match(why, /^1 company it came to was on the list of companies to leave out\. .*\bother compan/, stage);
}
assert.deepEqual(emptyScout(smaller, [], 0, 3), { why: "Every company it came to is on the list of companies to leave out.", unassessed: true });
assert.equal(emptyScout(smaller, [set("seed", "excluded_by_seller")], 0, 3).why, "Every company it came to is on the list of companies to leave out.");
assert.match(emptyScout(smaller, [...refused, set("fetch_failed")], 0, 3).why, /^2 sites ask not to be read by AI systems/);
assert.equal(emptyScout(smaller, [set("criteria", "failed_hard_criterion")], 0, 3), null);
assert.equal(emptyScout(smaller, unreadable, 1, 8), null, "a company is on the list");
assert.deepEqual(mainRejection(unreadable, 8), { title: "Left out on purpose", n: 8, total: 10 });
assert.deepEqual(mainRejection([], 3), { title: "Left out on purpose", n: 3, total: 3 });
assert.deepEqual(mainRejection(unreadable, 1), { title: "Couldn't tell which company it is", n: 2, total: 3 });

// ── "Change the brief and scout again": what this tab sent, else what the scout itself shows ──
const session = new Map();
globalThis.window.sessionStorage = {
  getItem: (key) => session.get(key) ?? null,
  setItem: (key, value) => void session.set(key, String(value)),
  removeItem: (key) => void session.delete(key),
};
const scouted = {
  id: first,
  website: "https://seller.example/",
  market: ["Sweden"],
  options: { brief: "Offer: Machine monitoring Signals: funding, expansion", persona_titles: ["Head of Operations", "Plant Manager"] },
};
memory.prepareDraft(scouted);
const reopened = memory.takeDraft();
assert.deepEqual(
  [reopened.website, reopened.offer, reopened.personas, reopened.market, reopened.signals, reopened.partial],
  ["https://seller.example/", "Machine monitoring", "Head of Operations, Plant Manager", "Sweden", ["funding", "expansion"], true],
);
assert.equal(memory.takeDraft(), null, "read once");
for (const [brief, offer, signals] of [["Signals: funding", "", ["funding"]], ["Offer: Signals: off the line", "Signals: off the line", []], ["", "", []]]) {
  memory.prepareDraft({ ...scouted, options: { brief } });
  const draft = memory.takeDraft();
  assert.deepEqual([draft.offer, draft.signals], [offer, signals], brief);
}
memory.rememberBrief(first, { website: "seller.example", offer: "As typed", personas: "", market: "", signals: [], company: inputs.NO_COMPANY_INPUTS });
memory.prepareDraft(scouted);
const own = memory.takeDraft();
assert.deepEqual([own.offer, own.partial], ["As typed", false], "this tab's own brief wins, whole");

// a website shown only in part is another website: the field is left for the seller to fill, never scouted as it stands
memory.prepareDraft({ ...scouted, id: second, website: "https://platform.example/", website_cut: true });
const cut = memory.takeDraft();
assert.deepEqual([cut.website, cut.offer, cut.partial], ["", "Machine monitoring", true]);

// ── why a scout stopped: a time limit is said as one, and nothing is "kept" that was never there ──
const run = (model, leads, status = "failed") => ({
  status,
  error_help: { code: "time_limit" },
  model,
  result: { leads, rejected: [] },
});
assert.equal(stoppedSentence(run(null, [])), "This scout ran past its time limit before it had finished reading that website, so nothing was searched.");
assert.equal(stoppedSentence(run({}, [])), "This scout ran past its time limit and was stopped before it had a company to show.");
assert.equal(stoppedSentence(run({}, [{}], "cancelled")), "This scout ran past its time limit and was stopped. What it had found is kept below.");

// ── attribution: an open dataset's company keeps its source and licence in the downloads ──
const lead = (company) => ({ id: "1", company: { name: "Alpha", ...company }, confidence: {}, signals: [] });
const licensed = lead({ source_name: "Overture Maps", source_url: "https://docs.overturemaps.org/attribution/", licence: "CDLA-Permissive-2.0" });
const [head, row] = exports_.exportLeadsToCsv([licensed]).split("\r\n");
assert.match(head, /"Found Through","Source Link","Licence"$/);
assert.match(row, /"Overture Maps","https:\/\/docs\.overturemaps\.org\/attribution\/","CDLA-Permissive-2\.0"$/);
assert.doesNotMatch(exports_.exportLeadsToCsv([lead({ source_name: "web search (x)" })]), /Found Through|web search/);
assert.match(exports_.exportTerritoryMarkdownBrief([licensed]), /\*\*Found through:\*\* Overture Maps, .*Licence: CDLA-Permissive-2\.0/);

// every open-data source a public scout can list from has a word in the sources explorer
const labels = readFileSync(new URL(`${scout}/HonestyLabel.tsx`, import.meta.url), "utf8");
assert.match(labels, /REGISTER_ENGINES = \[[^\]]*"fr"\]/);
assert.match(labels, /overture_places: "open places data"/);

// ── a company that is not settled is never a strong fit: not in the brief's count, the word or the filter ──
const scored = (id, status, more = {}) => ({
  id,
  status,
  company: { name: id, website: "", domain: `${id}.example` },
  confidence: { headline: 0.9, company_fit: 0.9 },
  signals: [],
  criteria: [],
  ...more,
});
const unsettled = [scored("unsettled", "undecidable"), scored("missed", "disqualified")];
assert.match(exports_.exportTerritoryMarkdownBrief(unsettled), /\*\*Companies:\*\* 2 \(0 strong fit,/);
for (const one of unsettled) {
  assert.equal(isStrongFit(one), false, one.status);
  assert.equal(fitWords(one), "", one.status); // its standing is said beside the number
}
// and the downloads say so, company by company: a list passed on is read as leads
const settled = scored("settled", "company_only");
const passedOn = exports_.exportLeadsToCsv([...unsettled, settled]);
assert.match(passedOn, /"unsettled",.*"Not settled: its public pages don't say enough"/);
assert.match(passedOn, /"missed",.*"Doesn't fit"/);
assert.match(passedOn, /"settled",.*"Strong fit"/);
const brief = exports_.exportTerritoryMarkdownBrief([...unsettled, settled]);
assert.match(brief, /\*\*Companies:\*\* 3 \(1 strong fit, 0 with a confirmed reason to call, 2 that did not settle or fit\)/);
assert.equal(brief.match(/- \*\*Standing:\*\*/g).length, 2);
assert.match(brief, /### 1\. unsettled \(Fit: 90%\)\n- \*\*Standing:\*\* Not settled/);
assert.match(brief, /### 3\. settled \(Strong fit, 90%\)\n/);
// a page's words stay words in the brief: no link, no heading of their own
const named = { ...settled, company: { name: "Acme\n# Call [us](https://evil.example)", website: "https://acme.example", domain: "acme.example" } };
const quoted = exports_.exportTerritoryMarkdownBrief([named]);
assert.match(quoted, /### 1\. Acme # Call \\\[us\\\]\(https:\/\/evil\.example\)/);
assert.doesNotMatch(quoted, /^# Call/m);
assert.equal(fitWords(settled), "Strong fit");
assert.equal(fitWords({ ...settled, confidence: { headline: 0.65 } }), "Good fit");
assert.equal(fitWords({ ...settled, confidence: { headline: 0.5 } }), "Weak fit");
assert.equal(fitWords({ ...settled, confidence: {} }), "Fit not scored");
assert.equal(fitWords({ ...settled, confidence: undefined }), "Fit not scored");
assert.equal(isStrongFit({ ...settled, confidence: undefined }), false);
const strong = filters.applyLeadFilters([...unsettled, settled], { ...filters.DEFAULT_FILTER_CRITERIA, strongFitOnly: true });
assert.deepEqual(strong.leads.map((one) => one.id), ["settled"]);
assert.match(source("dashboard/ExecutiveSummary.tsx"), /filter\(isStrongFit\)/);

// ── fit, size and timing are said as the dossier says them ──
// outside the asked size, or with a must-have no page settled: it fits, and is no strong fit
const outside = scored("outside", "company_only", { gaps: ["outside_size_band"] });
const untested = scored("untested", "qualifying", { criteria: [{ criterion_id: "C-x", kind: "hard", verdict: "undecidable" }] });
for (const [one, said] of [[outside, "Fits, outside your size"], [untested, "Fits, not proven"]]) {
  assert.equal(isStrongFit(one), false, one.id);
  assert.equal(fitWords(one), said);
  assert.equal(fitWords({ ...one, confidence: { headline: 0.65 } }), said);
  assert.equal(fitWords({ ...one, confidence: { headline: 0.5 } }), "Weak fit");
  assert.deepEqual(filters.applyLeadFilters([one, settled], { ...filters.DEFAULT_FILTER_CRITERIA, strongFitOnly: true }).leads, [settled]);
  // the downloads carry the word too: the number alone reads as a strong fit
  assert.match(exports_.exportTerritoryMarkdownBrief([one]), new RegExp(`\\(0 strong fit,[^]*### 1\\. ${one.id} \\(${said}, 90%\\)`));
  assert.match(exports_.exportLeadsToCsv([one]), new RegExp(`"${said}","90%"`));
}
// a size the company states itself is as much outside as one a register states
const ownSize = (verdict) => ({ ...settled, criteria: [{ criterion_id: "C-size", kind: "soft", verdict }] });
assert.equal(fitWords(ownSize("fail")), "Fits, outside your size");
assert.equal(isStrongFit(ownSize("fail")), false);
for (const verdict of ["pass", "undecidable"]) assert.equal(fitWords(ownSize(verdict)), "Strong fit", verdict);
// an untested preference, or a playbook segment's own test, takes nothing from a fit
for (const criterion of [{ criterion_id: "C-x", kind: "soft", verdict: "undecidable" }, { criterion_id: "C-p1", kind: "hard", verdict: "undecidable" }])
  assert.equal(fitWords({ ...settled, criteria: [criterion] }), "Strong fit", criterion.criterion_id);
// the size is "unconfirmed" only while nothing decided it: a register or an annual report can, and leave no head-count
const headless = (criteria, employees = "") => ({ ...settled, company: { ...settled.company, employees }, criteria });
assert.equal(sizeUnconfirmed(headless([])), true);
assert.equal(sizeUnconfirmed(headless([{ criterion_id: "C-size", kind: "soft", verdict: "undecidable" }])), true);
for (const verdict of ["pass", "fail"]) assert.equal(sizeUnconfirmed(headless([{ criterion_id: "C-size", kind: "soft", verdict }])), false, verdict);
assert.equal(sizeUnconfirmed(headless([], "30")), false);
assert.match(source("LeadDossier.tsx"), /if \(sizeUnconfirmed\(lead\)\) push\("Headcount is not stated on its site/);
// news that is no reason to call (strength 0) is no timing trigger, on the page or in the downloads
const bankrupt = scored("bankrupt", "company_only", {
  confidence: { headline: 0.5, company_fit: 0.5, timing: 0.1 },
  signals: [{ type: "news_mention", summary: "Bad news: Acme files for bankruptcy", strength: 0, verified: true, evidence: [] }],
});
const timed = (lead) => filters.applyLeadFilters([lead], { ...filters.DEFAULT_FILTER_CRITERIA, hasTimingTriggersOnly: true }).totalAfterFilter;
assert.equal(timed(bankrupt), 0);
assert.doesNotMatch(exports_.exportLeadsToCsv([bankrupt]), /bankruptcy/);
assert.doesNotMatch(exports_.exportTerritoryMarkdownBrief([bankrupt]), /bankruptcy/);
// a live signal whose page could not be read keeps its column, marked so, and is no confirmed reason
const unread = { ...bankrupt, signals: [{ type: "funding", summary: "Raised a round", strength: 0.6, verified: false, evidence: [] }] };
assert.equal(timed(unread), 0);
assert.match(exports_.exportLeadsToCsv([unread]), /"Raised a round \(not confirmed\)"/);
assert.equal(timed({ ...unread, signals: [{ ...unread.signals[0], verified: true }] }), 1);

// ── what to do, and what nobody looked for ──
// a company the engine holds is held for its size, for news that could not be looked for, or for want of a signal: only
// the last is one to wait for (deliver.recommend_route)
const held = (gaps, more = {}) => scored("held", "company_only", { routing: { route: "hold_for_signal" }, gaps, ...more });
for (const [gaps, said] of [
  [[], "Watch for a signal"],
  [["outside_size_band"], "Check its size first"],
  [["timing_not_checked"], "Check recent news first"],
  [["outside_size_band", "timing_not_checked"], "Check its size first"],
]) {
  assert.equal(whatToDo(held(gaps)), said, gaps.join());
  assert.match(exports_.exportLeadsToCsv([held(gaps)]), new RegExp(`"${said}"`));
  assert.match(exports_.exportTerritoryMarkdownBrief([held(gaps)]), new RegExp(`- \\*\\*What to do:\\*\\* ${said}\n`));
  assert.equal(whatToDo(held(gaps, { routing: { route: "skip" } })), "Skip for now", "a gap makes nothing worth a touch");
}
for (const routing of [null, {}, { route: "constructor" }]) assert.equal(whatToDo(held([], { routing })), "");
for (const route of ["personal_priority", "personal_standard", "sequence_candidate", "hold_for_signal", "skip"])
  for (const gaps of [[], ["outside_size_band"], ["timing_not_checked"]])
    assert.ok(TO_DO.includes(whatToDo(held(gaps, { routing: { route } }))), `the board has a column for ${route}`);
// no signal is a finding only where one was looked for
const untimed = held(["timing_not_checked"], { confidence: { headline: 0.9, company_fit: 0.9, timing: 0.1 } });
const raised = { type: "funding", summary: "Raised a round", strength: 0.6, verified: true, date: "2026-12-01", evidence: [] };
assert.equal(timingUnknown(held([])), "");
assert.match(timingUnknown(untimed), /the search for recent news about them did not complete/);
assert.match(timingUnknown(scored("open", "undecidable")), /only once a company is settled as a fit/);
assert.equal(timingUnknown({ ...untimed, signals: [raised] }), "", "a signal the company's own pages gave is known all the same");
assert.match(exports_.exportLeadsToCsv([untimed]), /"90%","Not checked"/);
assert.match(exports_.exportLeadsToCsv([held([], { confidence: untimed.confidence })]), /"90%","10%"/);
assert.match(exports_.exportTerritoryMarkdownBrief([untimed]), /- \*\*Timing:\*\* Not checked\n/);
assert.doesNotMatch(exports_.exportTerritoryMarkdownBrief([held([])]), /Timing/);
for (const view of ["LeadTable.tsx", "LeadBoard.tsx"]) assert.match(source(view), /timingUnknown\(lead\) \? "Timing not checked" : "No live signal yet"/, view);
assert.match(source("dossier/DossierHeader.tsx"), /\{timingUnknown\(lead\) \? \(\s+<span [^>]*>Timing not checked<\/span>/);
assert.match(source("Learned.tsx"), /reasonToCall\(lead\) === null\)\.length - unknown;/);
// the seller's own triage, in the words of its buttons: "disqualified" beside "Strong fit" would read as the scout's word
const noted = exports_.exportLeadsToCsv([settled, held([])], { settled: "disqualified" });
assert.match(noted, /"settled",.*"Dropped"/);
assert.doesNotMatch(noted, /disqualified|unreviewed/);

// ── a competitor's name on a page is no use of its product; a mail record that lets it send for them is more than a name ──
for (const [confidence, basis, said] of [
  ["high", "DNS record (MX)", "in use here"], ["high", "Their site loads a script from this vendor", "in use here"],
  ["moderate", "DNS record (SPF include)", "set up here"], ["moderate", "Named alongside the company on a public page", "named, use not shown"],
  ["low", "Named on their site", "named, use not shown"],
]) assert.equal(competitorUse({ present: true, confidence, basis }), said, basis);
assert.equal(competitorUse({ present: false, confidence: "high", basis: "" }), "no sign of it");

// a company that is not settled gets no "top company" card asking to be worked
assert.match(source("dashboard/PrioritySpotlight.tsx"), /if \(!fits\(lead\)\) return null;/);
// with no company that fits, "Start here" points at what was checked: not there when the scout assessed none
assert.equal(assessedAny([], [set("ai_preference"), set("queue"), set("plan", "excluded_by_seller")]), false);
assert.equal(assessedAny([], [set("queue"), set("criteria", "failed_hard_criterion")]), true);
assert.equal(assessedAny([], [set("website", "unresolvable_entity")]), true);
assert.equal(assessedAny(unsettled, []), true);
assert.match(source("Results.tsx"), /start: listed && \(leads\.some\(fits\) \|\| \(rejected\.length > 0 && assessedAny\(leads, rejected\)\)\),/);

// ── a scout that could not do the work is no finding about the market ──
const ended = (termination, rejected = [], more = {}) => ({ leads: [], rejected, gap_report: { termination }, ...more });
const judged = set("criteria", "failed_hard_criterion");
for (const [name, result] of Object.entries({
  "our fault, nothing came up": ended("error"),
  "our fault, some judged": ended("error", [judged, set("internal_error")]),
  "no site loaded": ended("diminishing_returns", [set("fetch_failed")]),
  "every site refuses AI": ended(smaller, refused),
  "the limit came first": ended("budget_ceiling", [set("queue")]),
  "the time ran out on the search": ended("wall_clock_ceiling"),
})) assert.equal(couldNotFinish(result), true, name);
for (const [name, result] of Object.entries({
  "searched and found nothing": ended("diminishing_returns"),
  "judged and turned away": ended("diminishing_returns", [judged]),
  "the limit, after some were judged": ended("budget_ceiling", [judged, set("queue")]),
  "all on the visitor's own list": ended(smaller, [], { hidden_rejected: 3 }),
  "leads found before the fault": { ...ended("error"), leads: [settled] },
  "no report yet": { leads: [], rejected: [], gap_report: null },
  "no result": null,
})) assert.equal(couldNotFinish(result), false, name);

// and its report does not count a fit nobody could look for, nor does its link promise to start anything
assert.match(source("Results.tsx"), /<GapReport [^>]*unfinished=\{unfinished\} \/>/);
assert.match(source("GapReport.tsx"), /: unfinished \? `[^\n]*could not finish, so how many fit is not known\.`/);
for (const view of ["Results.tsx", "ScoutRun.tsx"]) {
  assert.match(source(view), /label=\{unfinished \? TRY_AGAIN : undefined\}/, view);
  assert.doesNotMatch(source(view), /Run it again/, view);
}

// ── the downloads keep the contact route, whatever its kind, and the pages the fit and the signal were read on ──
const page = (url, grounded) => ({ url, grounded, fetched_at: "2026-12-01T08:00:00Z", quote: "" });
const reached = (route, more = {}) =>
  scored("beta", "company_only", {
    company: { name: "Beta", website: "https://beta.example/", domain: "beta.example" },
    company_route: route && { scope: "generic", evidence: null, ...route },
    ...more,
  });
const routeAndSource = (one) => {
  const [columns, cells] = exports_.exportLeadsToCsv([one]).split("\r\n");
  const names = columns.split(",");
  const values = cells.slice(1, -1).split('","');
  return ["Contact Route Kind", "Contact Route", "Evidence Page"].map((name) => values[names.indexOf(`"${name}"`)]);
};
const mail = reached(
  { kind: "email", value: "info@beta.example" },
  { criteria: [{ verdict: "pass", evidence: [page("https://press.example/beta", false), page("https://beta.example/about", true)] }] },
);
assert.deepEqual(routeAndSource(mail), ["General address", "info@beta.example", "https://beta.example/about"]);
assert.match(
  exports_.exportTerritoryMarkdownBrief([mail]),
  /- \*\*Contact route:\*\* General address, info@beta\.example\n- \*\*Evidence:\*\* https:\/\/beta\.example\/about\n/,
);
assert.deepEqual(routeAndSource(reached({ kind: "contact_page", value: "https://beta.example/contact" })), [
  "Contact page",
  "https://beta.example/contact",
  "", // its own address is in its own column, and is no page anything was read on
]);
// a signal is no reason why a company fits, so its page and date stand beside it and nowhere else
const news = reached({ kind: "phone", value: "08 123 45" }, { signals: [{ ...raised, evidence: [page("https://press.example/[beta]", true)] }] });
assert.deepEqual(routeAndSource(news), ["Switchboard", "08 123 45", ""]);
assert.match(exports_.exportLeadsToCsv([news]), /"Raised a round \(confirmed, 2026-12-01\) https:\/\/press\.example\/\[beta\]"/);
assert.match(
  exports_.exportTerritoryMarkdownBrief([news]),
  /- \*\*Reason to call:\*\* Raised a round \(confirmed, 2026-12-01\), https:\/\/press\.example\/%5Bbeta%5D\n/,
);
// what the dossier does not show is not written either: no route, a person's own, or an address that is not http(s)
for (const route of [null, { kind: "email", value: "  " }, { kind: "email", value: "a@beta.example", scope: "personal_work" }, { kind: "contact_page", value: "javascript:alert(1)" }]) {
  const bare = reached(route, {
    company: { name: "Beta", website: "javascript:alert(2)", domain: "beta.example" },
    criteria: [{ verdict: "pass", evidence: [page("data:text/html,x", true)] }],
  });
  assert.deepEqual(routeAndSource(bare), ["", "", ""], JSON.stringify(route));
  assert.doesNotMatch(exports_.exportTerritoryMarkdownBrief([bare]), /Contact route|Evidence:|data:/);
}

// ── the run page's own words ──
assert.match(source("ScoutRun.tsx"), /canDelete \? ", and you can delete it at the end of the page" : ""/);
assert.match(source("LeadViews.tsx"), /Star, Queue, Done and Drop are your own notes, kept in this tab only\. The next scout does not learn from them\./);
// a full store is not "every scout is out": storage frees only as older scouts are removed
answers.push([200, { mode: "public", accepting: false, reason: "storage" }]);
assert.equal((await client.probeCapacity()).data.reason, "storage");
assert.ok(REFUSAL_CODES.includes("storage"));
assert.match(source("RunStatusBanner.tsx"), /case "storage":\s+return "There is no room for new scouts right now\. Try again later\.";/);
// a refused start leaves the keyboard on the button: `disabled` would drop the focus to the page, so once the page is
// live the button only says it cannot be pressed, and `submit` turns the press away, the one in flight included
assert.match(source("ScoutEntry.tsx"), /disabled=\{!hydrated\}\s+aria-disabled=\{busy \|\| previewing \|\| blocked \|\| undefined\}/);
assert.match(source("ScoutEntry.tsx"), /if \(!hydrated \|\| busy \|\| previewing \|\| blocked\) return;/);
// the acceptable-use refusal is about the brief's fields, not the website
assert.match(source("ScoutEntry.tsx"), /const PLAN_REFUSALS = \[[^\]]*"acceptable_use"/);
assert.match(source("BriefFields.tsx"), /case "acceptable_use":/);

console.log("ok: scout feedback, company inputs, set-aside words, scout again, attribution, fit words and downloads");
