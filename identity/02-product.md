# 02 — Product

**v2.3 — 2026-09-12.** Rewritten 2026-09-08 for the sales pivot; coherence pass same day (v2.1). v2.2 (2026-09-09): Phase 0 suite and access tiers reconciled with `08`/`13`/`14`. v2.3: the delivered **contact route** — observed where the employer published it, never derived — and `unreachable` as its own lead class; triggered by `11` §2 and recorded in `00-README.md`'s changelog. The loop and its guarantees below are the product's identity; the first implementation is specified in `08-north-star.md`. Every worked number in this doc is *illustrative* unless stated otherwise.

## The loop

```
BRIEF → UNDERSTAND → PLAN → EXECUTE → VERIFY → EVALUATE → RE-PLAN → DELIVER → FOLLOW-UP → LEARN
                       ↑                              |__________↑                          |
                       |____________________________________________________________________|
```

The first eight stages are the search engine. The last two are what turns a search engine into a sales tool: the seller acts on the leads inside Phiuto, and what happens next feeds the next search.

| Stage | What it does | The hard part |
|---|---|---|
| **Brief** | The seller enters offer, target, persona, signals, competitors, and anything else they know | Sellers know more than they can articulate; the brief is never complete |
| **Understand** | The scouting agent turns the brief into an explicit seller model and measurable lead criteria, asking questions until its assumptions are resolved | Knowing which assumptions matter enough to ask about, and when to stop asking |
| **Plan** | Proposes a search strategy — sources, agents, order, cost — that the seller edits and approves | Estimating yield before running; making a plan legible to a non-technical seller |
| **Execute** | A swarm of agents searches, reads, extracts, enriches and connects across public data | Heterogeneous sources: registers, websites, news, job posts, filings, professional profiles |
| **Verify** | Cross-checks material claims about each company and person and computes confidence | Corroboration without circular sources; people change jobs |
| **Evaluate** | Measures leads found against the criteria: fit, decision-maker identified, signals present, confidence, coverage | Distinguishing "no decision-maker is publicly visible" from "we haven't looked in the right place" |
| **Re-plan** | Changes strategy when criteria aren't met | Knowing when a different source helps vs. when the target is simply smaller than the seller thinks |
| **Deliver** | Re-checks each person's role, then returns the pipeline: leads with context, provenance, gap report — as a Phiuto pipeline, a sheet, a CRM push or JSON | Making uncertainty legible per lead, not hidden in a score |
| **Follow-up** | The seller works the leads: outcomes, next steps, drafts they approve, meeting results | Staying useful without becoming another CRM to maintain |
| **Learn** | Which leads became conversations, which didn't, why — written back into the seller model and the source knowledge | Attribution is noisy; a lost deal isn't always a bad lead |

Verification runs before evaluation so that the evaluator judges *verified* fields; a second, cheap verification — the role re-check — runs at delivery so the seller is never handed a stale job title. `03-architecture.md` shows both.

## The scouting interview (Understand)

This is the stage that distinguishes Phiuto from a database with filters, and it is where the pivot changed the product most.

The seller's brief is treated as *evidence about the seller*, not as a query. From it the scouting agent builds a **seller model**:

- **Offer** — what is sold, to whom, against what alternative, at what rough price point and sales motion
- **Target** — the company profile: sector, size, geography, stage, technology or regulatory situation
- **Persona** — who inside such a company decides, who influences, who blocks
- **Signals** — observable events that make a company more likely to buy now (hiring for a role, a new regulation, a funding round, a product launch, a change of leadership, an expansion)
- **Competitors** — who the seller loses to; Phiuto looks for their footprint at each lead
- **Exclusions** — existing customers, competitors, companies already in conversation
- **Definition of done** — how many leads, at what fit threshold, with what evidence attached

Every field the agent fills is marked **stated** (the seller said it), **inferred** (the agent concluded it from what was said), or **unknown**. Inferred and unknown fields that would change the plan become questions. The interview ends when nothing left unknown would change the plan — not when a form is full.

**Example brief:**
> "We sell a CSRD reporting tool to mid-sized companies in Sweden. I want sustainability leads."

**What the scouting agent asks back (illustrative):**
- "Mid-sized" — 50–250 employees, or the companies actually in CSRD scope (which is a different, legal definition)? *Assumption I'd otherwise make: CSRD scope.*
- Is the buyer the sustainability lead, the CFO, or both? Who usually blocks?
- Should I treat companies that have already published a sustainability report as warmer (they have the problem) or colder (they have a tool)?
- Which competitors do you lose to? I'll look for their footprint on each lead.
- Exclude your current customers — paste a list (connecting your CRM comes in Phase 2).

The output is a seller model the seller can read, correct and reuse. It is the first asset Phiuto accumulates for a customer, and it makes every later search cheaper.

## Plan Mode

Before execution, Phiuto proposes a search plan the seller can inspect, edit and approve.

**Plan for the example above (illustrative):**

**Lead criteria** — company in CSRD scope, Swedish, not a current customer · a named decision-maker (sustainability lead or CFO) with a dated, publicly evidenced role · at least one signal (reporting obligation this year, hiring in sustainability, no visible tool vendor)

**Strategy ladder**
- **A — Build the company universe.** Company register (size, sector, legal form), public sustainability reports, industry lists. *Expected: ~400 candidate companies. Source cost: near zero.*
- **B — Find the people.** Company websites (team, management, contact pages), press, filings; publicly visible professional profiles are then read, within platform terms, to *confirm* the role and date it — not to discover people. *Expected: decision-maker identified for a share to be measured (E2). Cost: search + model inference, metered.*
- **C — Signals and competitor view.** Job posts, news, report metadata, tool footprints. *Expected: lifts fit confidence; identifies a subset with an active signal.*
- **D — Verify.** Corroborate critical fields (company fit, current role) from a second independent source.
- **Later rungs** (Phase 2+, checkpoint): seller's connected tools — CRM for exclusions and wins, own network account with consent for warm paths; (Phase 3) paid B2B data.

**What won't be attempted** — anything behind Phiuto's own logins; any contact route that would have to be *derived* rather than read (no email-pattern guessing, no purchased or appended contact data, no mobile numbers); personal contact details not published professionally by the employer; paid data (unless the seller enables it at a checkpoint)

**Output** — a proposed plan: `Sources → Agents → Criteria → Verification → Goal`, with estimated leads, cost and time per rung.

The seller can reorder rungs, remove sources, add a list, tighten a criterion, or cap the budget. Approving the plan authorises the spend. The plan is a proposal, not a commitment: it changes during execution, and material changes come back to the seller.

Plan Mode matters commercially as much as technically: it is where the seller sees cost and expected yield before it is spent, which is what makes usage-based pricing tolerable, and it is our answer to "how do I trust an agent with my budget and my reputation."

## Goal Evaluation

A goal is only useful if the system can tell whether it has been met. Every objective is compiled into completion criteria.

**Goal:** 50 qualified leads.

**Required conditions:**
- 50 companies matching all hard filters, none excluded
- A named decision-maker or influencer identified for each, with a role dated by a public professional source
- A work contact route for each, read from where the employer published it — or an explicit statement that none is published
- ≥90% confidence on the critical attributes (company fit, person's current role)
- At least one signal, with evidence, for each lead marked "warm"
- Freshness: role confirmed within 6 months; company data within 12

**The evaluator continuously classifies every field as:**
`complete` · `missing` · `uncertain` · `contradictory` · `unverified`

**and every lead as:**
`qualifying` (company fits, person found, a published contact route read, criteria met) · `company_only` (company fits, no person publicly identifiable) · `unreachable` (company fits and the person is identified, but no work contact route is published) · `disqualified` (fails a hard filter or is excluded) · `undecidable` (blocked by an untestable or unverified criterion)

**Why `unreachable` is its own class and not a footnote.** `08`'s economic north star is *cost per qualified lead delivered*. A lead the seller cannot contact is not one they can act on, so counting it as `qualifying` would make the central metric measure the wrong thing and flatter every run. Reachability is a completeness question, not a confidence question — it does not belong as a fourth dial in `14` §8.2, because our confidence in what we found is unaffected by the employer's choice not to publish an address. So it splits the class instead, and the gap report carries `contact_route_not_published` next to `person_not_publicly_identifiable`. An `unreachable` lead is still delivered, still counted, and still often useful — a seller can reach a switchboard or a colleague — but it is counted honestly and separately.

Completion is a measurable state. Not *"the agents have finished"* but *"the objective has been satisfied."*

**Design note:** the evaluator must be able to conclude *"this goal cannot be reliably achieved within the stated constraints"* and say so. In sales this is common and valuable: the seller's target is often smaller than they think, or the decision-maker is not publicly identifiable in a segment. A system that can only succeed will pad the list with weak fits. Partial delivery — including `company_only` leads counted separately — with an explicit gap report is a valid, and often the correct, outcome.

## Re-planning

When a strategy underperforms, Phiuto changes strategy rather than failing. *(Illustrative numbers.)*

| Attempt | Strategy | Leads meeting criteria | Evaluation |
|---|---|---|---|
| A | Register + company websites | 22 / 50 | Insufficient — people missing |
| B | + press and filings, profiles to confirm | 38 / 50 | Insufficient — signals thin |
| C | + job posts + news + report metadata | 47 / 50 | Diminishing returns; 3 remaining would need the seller's own account or paid data → checkpoint |

Each attempt writes back into memory: what the source yielded for this kind of target, what it cost, where it failed. The next similar goal — for this seller or, at company and source level, for any seller targeting Swedish mid-sized companies — starts from strategy B or C rather than A.

**Guardrails re-planning needs:**
- A budget ceiling and a wall-clock ceiling per goal
- A stopping rule for diminishing returns (marginal qualified leads per unit cost below a threshold)
- Loop detection — don't re-try a strategy family that already failed for the same reason
- Seller checkpoints when a re-plan crosses a cost, licensing or personal-data boundary

## Strategy selection across access tiers

For every goal, Phiuto evaluates paths across three tiers:

**Public / free** (Phase 0–1) — company registers, company websites, news, job boards, published reports, filings, open datasets; publicly visible professional profiles read within platform terms to confirm roles. Alongside it, **the seller's own uploaded material** (site, documents, lists — which may name people, processed under the seller's basis) is available from Phase 0; *connected* tools are not
**Seller-connected** (Phase 2) — the seller's CRM, inbox and calendar (for exclusions, history and outcomes), and the seller's own accounts on professional networks with explicit consent and within those platforms' terms
**Commercial** (Phase 3) — licensed B2B contact and firmographic data, intent data

Each candidate strategy is scored on: **yield · fit quality · freshness · cost · speed · access · compliance**.

Phiuto picks the best strategy for the stated objective and constraints — not the most complete one available. A founder who wants 20 good conversations this month should not be sold a paid-data path.

**When paid access, personal data beyond the public professional baseline, or use of the seller's own accounts is required, Phiuto asks rather than assuming.**

The seller-connected tier is strategically underrated: the CRM tells us what a won deal looked like, the inbox tells us who replied, and both make the seller model sharper than any interview could. Prioritise it in Phase 2 — with consent flows a seller would be comfortable explaining to their own customers.

## Lead context — what "delivered" contains

A lead is not a row. For each lead Phiuto delivers:

- **Company** — identity (organisationsnummer), size, sector, what they do in their own words, recent events
- **Person** — name, current role, tenure, public professional profile link — the professional fields only, each dated and sourced
- **Contact route** — the work contact route *where the employer published one*, on a page the search already read, recorded with its source like any other field. Where none is published, the lead says so: *"no work contact route published"* is a delivered fact, not a blank. Phiuto never derives a route it could not read (`14` §3.4) — a guessed address is exactly the confident fabrication the rest of this doc exists to prevent. Without this field a delivered lead is research rather than a lead, and the seller has to buy the same person again from a contact database
- **Why this lead** — the criteria it meets, the signals found, the evidence for each
- **Team map** — other publicly visible people in the buying group (decision-maker, influencer, blocker, sponsor) where identifiable
- **Competitor view** — which of the seller's named competitors have a visible footprint at this company (case studies, integrations, job posts naming the tool, public statements, partner listings), each with confidence, and the angle that follows from it
- **Suggested opener** — a short, fact-based opening the seller rewrites; never sent by Phiuto
- **Confidence and gaps** — what is verified, what is inferred, what is unknown

The whole set is available as a Phiuto pipeline view, a spreadsheet or JSON (Phase 0), or a push to the seller's CRM (Phase 2).

## Follow-up and tracking — the sales suite

The search is the wedge; the suite is the retention. It arrives in two steps.

**Phase 0 — the dossier, outcome marks and the opener draft.** Leads sit in a pipeline table with their opener drafts; the seller marks each one *contact* or *skip*, and later *replied*, *meeting*, *opportunity*, *won* or *lost*. Every mark is an observation about *what a good lead looks like for this seller*. Alongside them the seller gets the rejected set, a routing recommendation per lead, and one tailored analytics view they ask for in their own words (`14` §8, §11). That is the whole suite in Phase 0, and it is enough to run experiment E4.

**Phase 1 onward — the working surface.**
- **Pipeline** — seller-defined stages (default: new → contacted → replied → meeting → opportunity → won / lost / skipped).
- **Follow-up** — a per-lead log, reminders, and follow-up drafts the seller approves. Phiuto re-checks a lead before a follow-up (role changed? company news?) so the seller isn't surprised.
- **What's working** — which segments, signals, personas and approaches convert to meetings, over time, for this seller. Reported plainly, with sample sizes, not as a vanity dashboard.
- **The seller's own pipeline** — the accumulated seller model, source preferences, exclusions and outcome history become the seller's personalised search engine. A second search should feel like briefing a colleague who already knows the business.
- **CRM sync** (Phase 2) — for a team with HubSpot or Pipedrive, Phiuto pushes and pulls; for a small team it can *be* the pipeline.

**Scope discipline:** Phiuto is not trying to be a full CRM for a 40-person sales org. Whether the wedge wants to work leads inside Phiuto at all is experiment E4 in `08-north-star.md`.

## Data quality pipeline

Getting the data is half the problem.

```
EXTRACT → NORMALIZE → RESOLVE → COMBINE → VERIFY → TRACK → DELIVER
```

- **Extract** — retrieve from registers, websites, documents, news, profiles
- **Normalize** — standardise names, roles, titles, company forms, dates, languages (Swedish and English titles for the same role)
- **Resolve** — one company = one record (organisationsnummer); one person = one record, linked to a dated role at a company with evidence. Person resolution is the hardest and most valuable step — homonyms, job changes, group vs. subsidiary
- **Combine** — merge complementary sources, with a rule for which wins on conflict
- **Verify** — cross-check material fields (current role, company fit) against independent sources
- **Track** — maintain provenance and transformation history
- **Deliver** — return structured, usable leads

Entity resolution — company *and* person — is where most of the accuracy is won or lost, and it is the part most worth investing in early. The company half compounds across sellers; the person half decays and is built as a cheap re-check capability rather than a shared store. See `05-moat-and-strategy.md`.

## Signals

Signal types are a fixed, versioned vocabulary shared with the architecture: `hiring_relevant_role` · `regulatory_obligation` · `funding` · `leadership_change` · `expansion` · `product_launch` · `news_mention` · `competitor_footprint`. Each has a deterministic strength rule and a decay period, and each cites its evidence. The competitor view is built from `competitor_footprint` signals; it is a signal subtype in the data model and a separate section in what the seller sees.

## Trust and provenance

For every material claim about a lead, Phiuto can expose:

- **Source** — where it originated
- **Retrieval** — when and how it was obtained
- **Transformation** — what was done to it
- **Verification** — what was cross-checked, against what
- **Confidence** — how reliable it appears, and on what basis
- **Limitations** — what remains uncertain or unobtainable

> The goal isn't to pretend data is perfect. The goal is to make data — and its uncertainty — transparent.

This is a product feature, not a disclaimer. A seller who opens a call with a wrong job title has lost the call. A seller who knows which claims are verified can lead with those.

## What must be true for the product to work

Written plainly, because these are the real bets:

1. A seller's brief can be turned, through a short interview, into criteria precise enough to evaluate against — without the seller feeling interrogated.
2. Public data in Sweden is rich enough to identify the *person*, not just the company, for a useful share of B2B targets — with profiles used only to confirm — **and, for a useful share of those, to read a work contact route the employer has published.** If the second half fails, the seller still needs a contact database alongside Phiuto and the pricing story changes; E2 measures both rates.
3. Source and seller knowledge accumulated across runs meaningfully improves later runs — cost per qualified lead falls.
4. Verification can be automated well enough that the seller doesn't re-check every lead — otherwise we've moved the work, not removed it.
5. Outcome data from follow-up is captured with low enough friction that the learning loop actually turns.

Each bet is mapped to an experiment and a metric in the "core bets" table in `06-roadmap-and-open-questions.md`.