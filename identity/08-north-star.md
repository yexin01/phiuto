# 08 — North Star

**v2.4 — 2026-09-12.** Rewritten 2026-09-08 for the sales pivot; coherence pass same day (v2.1). v2.2 (2026-09-09) reconciles the Phase 0 spec with AP1 as built in `13`/`14`: Phase 0 **is** AP1's scope, and the two are maintained here rather than forked. v2.3 adds the **contact route** locked decision, the `unreachable` lead class, the free standalone **preview offer**, and the E2/E6 extensions that gate them. v2.4 records the **MCP-timing resolution**: a preview-only MCP surface is designed for once the preview has usage data, not carved out early from the Phase 4 API gate. Every worked lead count in this doc is *illustrative*.

This is the bridge from identity to building. Everything above this doc says what Phiuto *is*; this doc says what we do *next* and how we'll know it's working. When you sit down to work on the product, start here.

## Mission

> Give every seller a scout that understands their business, knows where to look, finds the right person, checks the facts, and remembers what worked.

(Verbatim from `01`; do not paraphrase.)

## The bet, in one paragraph

B2B prospecting is still a research problem dressed up as a data problem. Databases sell records; sellers need the right person and a reason to call. Whoever builds the system that can take a seller's goal, understand it well enough to plan, search the public world for the people who fit, verify what it found, honestly measure its own completion — and learn from what happened next — replaces the research half of selling. We earn the right to that position by first being the best in the world at it for one kind of seller in one market.

## Locked decisions (v2.1)

| Decision | Choice | Revisit trigger |
|---|---|---|
| Core concept | Goal-driven scouting; goal completion is the unit of execution; *"A database executes a filter. Phiuto pursues a goal."* | Never — this is the identity |
| Wedge | **Small B2B sales teams (1–10 people doing sales) in Sweden, any sector.** Phase 0 builds one canonical goal *shape* and exercises it with briefs from at least two sectors | No design partner runs a second search unprompted by end of Phase 1 |
| First market | **Sweden** (targets: Swedish and Nordic companies) | Public sources prove insufficient to identify the *person* for the wedge's typical targets (E2) |
| Person discovery | From public evidence — company websites, press, filings, registers, event pages; **professional profiles are read, within platform terms, only to confirm and date a role already found elsewhere** | E2 shows the identifiable rate is too low and terms permit more |
| Contact route | **Observed, never derived.** A work contact route is delivered where the employer published it on a page the run already read; *not published* is delivered as a fact. No email-pattern guessing, no purchased or appended contact data, no mobile numbers (`14` §3.4). Collection under the controller flow is **gated on E6 covering the field** | The observed rate proves too low to make a delivered lead actionable (E2), or a legal finding moves the line |
| Suite scope | Phase 0: pipeline table of lead dossiers (confidence, gaps, routing), the visible rejected set, outcome marks, a fact-based opener draft, and one tailored analytics view. Phase 1: stages, notes, follow-up drafts, re-checks, watch goals, "what's working" | E4 shows sellers won't work leads inside Phiuto |
| Access tiers | Phase 0–1: public sources, **plus material the seller uploads from their own records** (site, documents, lists — which may name people, processed under the seller's basis). No *connected* tools. **Phase 2: seller-connected tools** — CRM push/pull, inbox, own network account, all as consented, scoped connections. **Phase 3: commercial data.** Phase 4: team tier and API | — |
| Expansion path (geo) | Sweden → Nordics → DACH/Benelux → wider Europe | — |
| Sequencing | Seller → team → API; no API until goals complete unattended | — |
| Economics north-star metric | Cost per qualified lead delivered, trending down | — |
| Personal data | **Two flows, and only two.** (1) *Phiuto as controller:* public professional information only, on a recorded lawful basis per field (legitimate interest, per the E6 assessment). (2) *Phiuto as processor:* person data the seller supplies from their own records, under the seller's basis and a processor agreement signed at onboarding — tenant-isolated, never used for shared learning, erasable by the same primitive. Both flows: retention and erasure in code; nothing from behind Phiuto's own logins or in breach of terms; the seller's connected accounts only as consented connections (Phase 2); person data isolated per tenant; nothing sent without the seller | Never for the controller stance. The processor flow was added 2026-09-08 (`13` §2); widening it again needs a legal finding |
| Honesty posture | Declared uncertainty over confident fabrication, always — including `company_only` leads when no person is publicly identifiable | Never |

## Phase 0 — the MVP

**The canonical goal type** (build for exactly this shape, nothing wider; run it for briefs from at least two sectors from the start):

> "Find N Swedish companies matching [sector, size, situation] and, at each, the person most likely to own [the problem my product solves] — with evidence, at least one buying signal where available, and no companies from my exclusion list."

**The MVP is the loop, minimal but complete.** Phase 0 and **AP1** (`13`) are the same build: AP1 = this scope plus the fundraising demo. When they disagree, this table is wrong and gets fixed here — not forked in `13`.

1. **Understand** — the seller's own material first, then the interview for what the material didn't answer. Phiuto crawls the seller's site and ingests uploaded documents (`14` §3.1), derives a **Product Model** (value props, proof points, ICP statements, competitor mentions), and shows it back for correction — the reflection step. The interview then fills the remaining slots: offer, target, persona, signals, competitors, exclusions, curation preference, stated opinions, N. Every slot marked stated / inferred / unknown; unknowns that change the plan become questions. Silent guessing is not allowed.
2. **Plan** — a rung ladder composed by the planner from a **two-layer capability registry** (shared sources, plus the tenant's own), seeded per the seller's chosen seed mode from their uploaded list and/or the register: register data → company websites, press and filings to find people, with profiles read within terms to confirm roles → job posts and news for signals → a verify rung for critical fields. Registered search sources (including LLM-provider search) resolve website URLs and named deficits; they do not seed the universe (`13` §5). Where the curated layers leave a deficit and the tenant flag is on, a **read-only, budgeted exploration rung** (seam 7) may fetch any public URL through the fetch gateway, minus the deny-list — its finds re-enter the normal fetch → gate → extraction → grounding path, and anything it proposes as a *new source* is a proposal for review, never an unreviewed fetch path. The seller sees a **plan preview with real numbers** — company universe, identifiable-person share, cost and duration per rung, what won't be attempted and why, and which personal-data classes are collected on what basis — then edits: remove a source, add their own source or list, change seed mode, tighten a criterion, cap the budget. Approving authorises the spend.
3. **Execute** — acquire and extract from those sources, through the one fetch gateway. Companies flow individually, not in rung barriers.
4. **Resolve** — one company = one record, keyed on organisationsnummer. One person = one record, linked to a dated role at a company with a source. Ambiguous people stay ambiguous — reported, never guessed.
5. **Signals and context** — two or three signal types from the fixed vocabulary (`hiring_relevant_role`, `regulatory_obligation`, `news_mention`), plus `competitor_footprint` against the seller's named competitors. Each with evidence.
6. **Verify** — corroborate critical fields (company fit, current role) and compute confidence.
7. **Evaluate** — fit, person identified, contact route observed, signal present, confidence per field, against the criteria from step 1; leads classified qualifying / company_only / **unreachable** / disqualified / undecidable (`02`).
8. **Re-plan** — at minimum: try the next source when the person is missing.
9. **Deliver** — re-check the role of any qualifying person not already confirmed during this run; then a pipeline table plus a sheet/JSON export. Each lead is a **dossier**: company, person, the work contact route where the employer published one (or a plain statement that none is), why-this-lead, evidence, three-component confidence, gaps, a fact-based opener the seller rewrites, and an automation-versus-human **routing** recommendation (`14` §8). The **rejected set is visible**, not hidden in a count. An explicit gap report ("found 41 of 50; 6 fit the company profile but no owner of the problem is publicly identifiable; 3 name the owner but publish no work contact route; here's what it would take" — illustrative). Delivery is gated **mechanically only**: no human and no audit sits in the delivery path.
10. **Capture outcomes and learn** — the seller marks each lead *contact* or *skip*, and later *replied*, *meeting*, *opportunity*, *won* or *lost*. Marks feed the seller model, which proposes `inferred` updates the seller can accept, and support counts for their stated opinions. One **tailored analytics view**: the seller asks a question in their own words, gets a compiled view with its sample size and its query in plain words, or a refusal with an alternative.

**The four surfaces.** Phase 0 ships a web app with exactly four: chat interview, plan editor, pipeline table, analytics view. Nothing beyond what is needed to brief, approve, read, mark and ask.

**The preview is the free offer, and it stands alone.** The plan preview in step 2 already produces real numbers before any spend — company universe, identifiable-person share, observed-contact-route share, cost and duration per rung. A seller may stop there. That is the top-of-funnel offer and it needs no pricing decision to exist:

> *Tell me who you sell to. I'll tell you how many Swedish companies match, for how many I can name the person who owns the problem, and for how many of those a work contact route is published — before you pay anything.*

`11` §3.4 records why this matters competitively: free market sizing is the retention mechanic of at least one funded competitor, and none of them can produce the second or third number. The cost is bounded by the preview probe budget (`14` §13 decision 5), which is capped and uses free-tier sources only — so the offer cannot become an unbounded free run. **It is a funnel decision, not a new surface:** it reuses the interview and the plan editor, and nothing is built for it.

**A narrow, read-only MCP surface over this preview only** — no execution, no write, nothing beyond what the preview already answers standing alone — is worth designing for once the preview itself has usage data. Not a current priority, and explicitly not an early carve-out from the Phase 4 API gate below: that gate exists because goals completing unattended is the trust threshold, and a preview-only surface neither claims nor needs to meet it. Resolution and reasoning recorded in `14` §13.

**Explicitly out of scope for Phase 0:** connected CRMs, inboxes and network accounts (Phase 2); commercial data (Phase 3); *unbounded* open-web crawling, and any source entering the registry unreviewed; person-first search (archetype `AR6`) until a reviewed basis exists; seller-defined stages, notes, follow-up drafts, re-checks before contact and "what's working" (Phase 1); watch goals and time series (Phase 1); any second goal type; sending anything; ledger replay; team or multi-seller features; API/MCP; non-Swedish jurisdictions.

**MVP is done when:** a goal of the canonical shape runs end to end without human rescue **for briefs from at least two sectors**, pooled audit accuracy sits at or above the agreed bar, and a real seller marks most leads as ones they'd contact.

> **Two open reconciliations, recorded rather than hidden.** (1) `13`'s AP1 definition of done names one seller in one sector (Scopes, CSRD); the two-sector requirement above is the central product bet in `03` and `04` and is *not* waived — `13` must add a second brief, or this line changes deliberately. (2) Accuracy is now a **pooled, post-hoc** measure because audits are off the delivery path (`13` §2); the per-delivery refusal that used to live here is gone. What happens when pooled accuracy falls below the bar is still to be decided.

## First experiments

Run these in order; each has a kill/continue signal.

**E1 — Can the brief be compiled?**
Take 10 real seller briefs from at least two sectors (start with your own — Phiuto selling Phiuto, and a sustainability-reporting software product selling to sustainability teams — then replace with design-partner briefs as soon as they exist). Run the scouting interview by hand. Hand-compile each into measurable criteria.
*Signal:* if criteria can't be written unambiguously for most of them after a short interview, the interview needs stronger templates — fine, learn it now. If sellers find the interview annoying rather than clarifying, that's a product problem to solve before code.

**E2 — Can the person be found from public evidence, with profiles only confirming?**
For one target profile, take 30 Swedish companies and manually identify the owner of the problem from company websites, press, filings and registers, then confirm the role from a public profile read within terms. Record which source found them, how long it took, how confident you are, whether the role could be dated, and how often the profile was needed to confirm. **On the same 30, record whether the employer publishes a work contact route for that person** — and note that this costs nothing extra, because it is on the pages already being read.
*Signal:* if a named decision-maker is publicly identifiable for fewer than ~50% of target companies, the wedge's typical targets need rethinking, or the seller's connected account moves forward from Phase 2. This is the experiment most likely to change the plan. **Second signal:** if a contact route is published for only a small share of the people we *can* name, a delivered lead is not actionable on its own, the seller keeps a contact-database seat alongside us, and the pricing and positioning in `04` both change — decide that before building, not after.

**E3 — Does the loop beat the seller?**
Run the same canonical goal three ways: (a) Phiuto MVP, (b) a seller manually with a stopwatch, (c) a general LLM agent with browsing or a database export.
*Signal:* Phiuto must beat (c) clearly on fit, accuracy and provenance, and beat (b) clearly on time at comparable fit. If it can't beat (b), we've built the work-relocator, not the work-remover.

**E4 — Does anyone want the output, and will they work it here?**
Show the delivered pipeline to 5 people who sell for a living. Ask what they'd pay, what's missing before they'd act on it, and whether they'd work the leads in Phiuto or export them.
*Signal:* at least one says some version of "run this for me for real." That person is the design-partner lead. If all five export and never return, the suite is not the retention story we think it is — decide early.

**E5 — Does cost per qualified lead fall?**
Run the same goal type for 3+ sellers with overlapping targets. Measure cost per qualified lead, human intervention rate, and source/entity reuse rate from run one.
*Signal:* later runs must be cheaper than the first. If they aren't, find out why before scaling anything.

**E6 — Is the personal-data posture defensible?**
Write the legitimate-interest assessment for the Phase 0 data flows; have someone who does this professionally read it. **It must cover the observed contact route explicitly** — a work address published by the employer is a new `PersonalField` on the controller flow, and `14` §3.4 gates its collection on this assessment. Include the transparency question `06` raises: whether and when the person must be informed.
*Signal:* if the assessment cannot justify the person-level fields in the canonical goal, the fields change — before the first external run, not after. **The contact route is the field most likely to be challenged, and it is now the one the product depends on commercially** — so it is the field to assess first, not last.

## Metrics that matter from day one

The canonical list is in `06-roadmap-and-open-questions.md`; instrument all of it in the MVP itself, not in a spreadsheet later:

- **Goal completion rate** — finished without human rescue
- **Lead accuracy** — % of material fields correct on manual audit *(set the bar before the first run: propose ≥95% on the person's current role and company fit; refuse to deliver below an agreed floor)*
- **Fit acceptance** — % of leads the seller marks "contact"
- **Conversation rate** — replies and meetings per contacted lead, vs. the seller's baseline (lags; capture from day one anyway)
- **Cost per qualified lead** — must trend down across runs
- **Research time saved** — vs. the seller's stated hours/week
- **Human intervention rate** — must trend down
- **Source and entity reuse rate** — must trend up
- **Suite retention** — sellers still marking outcomes a week after delivery

The first three prove the demo. The rest prove the business.

## Operating cadence

- **Docs 00–05 and 07 are the v2 baseline.** Don't reopen identity, positioning or strategy while building — the point of locking was to stop re-litigating them. Re-read `01` when tempted to widen scope.
- **`06`, `08`, `09`, `12`, `13` and `14` are living.** Update them when an experiment lands. Bump the version, date the change.
- **One rule for scope:** if a task doesn't serve the canonical goal type, it waits. The engine's generality is an outcome of the wedge done well, not a parallel workstream.

## What "locked" means

v2 is the baseline we build against, not scripture. Any doc can change — but a change to 00–05 or 07 should be triggered by *evidence* (an experiment result, a customer conversation, a source discovery, a legal finding), not by mood, and should be recorded in the changelog in `00-README.md`. The identity survives contact with reality only if we let reality edit it deliberately — as the pivot itself did.