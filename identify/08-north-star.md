# 08 — North Star

**v2.1 — rewritten 2026-09-08 for the sales pivot; coherence pass same day.** Every worked lead count in this doc is *illustrative*.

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
| Suite scope | Phase 0: pipeline table with outcome marks and a fact-based opener draft. Phase 1: stages, notes, follow-up drafts, re-checks, "what's working" | E4 shows sellers won't work leads inside Phiuto |
| Access tiers | Phase 0–1: public sources only. **Phase 2: seller-connected tools** — CRM push/pull, inbox, own network account, all as consented, scoped connections. **Phase 3: commercial data.** Phase 4: team tier and API | — |
| Expansion path (geo) | Sweden → Nordics → DACH/Benelux → wider Europe | — |
| Sequencing | Seller → team → API; no API until goals complete unattended | — |
| Economics north-star metric | Cost per qualified lead delivered, trending down | — |
| Personal data | **Two flows, and only two.** (1) *Phiuto as controller:* public professional information only, on a recorded lawful basis per field (legitimate interest, per the E6 assessment). (2) *Phiuto as processor:* person data the seller supplies from their own records, under the seller's basis and a processor agreement signed at onboarding — tenant-isolated, never used for shared learning, erasable by the same primitive. Both flows: retention and erasure in code; nothing from behind Phiuto's own logins or in breach of terms; the seller's connected accounts only as consented connections (Phase 2); person data isolated per tenant; nothing sent without the seller | Never for the controller stance. The processor flow was added 2026-09-08 (`13` §2); widening it again needs a legal finding |
| Honesty posture | Declared uncertainty over confident fabrication, always — including `company_only` leads when no person is publicly identifiable | Never |

## Phase 0 — the MVP

**The canonical goal type** (build for exactly this shape, nothing wider; run it for briefs from at least two sectors from the start):

> "Find N Swedish companies matching [sector, size, situation] and, at each, the person most likely to own [the problem my product solves] — with evidence, at least one buying signal where available, and no companies from my exclusion list."

**The MVP is the loop, minimal but complete:**

1. **Understand** — the scouting interview, template-assisted. Fixed slots: offer, target, persona, signals, competitors, exclusions, N. Every slot marked stated / inferred / unknown; unknowns that change the plan become questions. Silent guessing is not allowed.
2. **Plan** — a 3–4 rung ladder over a *hand-curated* set of Swedish sources: register data → company websites, press and filings to find people, with profiles read within terms to confirm roles → job posts and news for signals → a verify rung for critical fields. The seller can remove a source, add a list, or cap the budget. No open-web discovery yet.
3. **Execute** — acquire and extract from those sources.
4. **Resolve** — one company = one record, keyed on organisationsnummer. One person = one record, linked to a dated role at a company with a source. Ambiguous people stay ambiguous — reported, never guessed.
5. **Signals and context** — two or three signal types from the fixed vocabulary (`hiring_relevant_role`, `regulatory_obligation`, `news_mention`), plus `competitor_footprint` against the seller's named competitors. Each with evidence.
6. **Verify** — corroborate critical fields (company fit, current role) and compute confidence.
7. **Evaluate** — fit, person identified, signal present, confidence per field, against the criteria from step 1; leads classified qualifying / company_only / disqualified / undecidable.
8. **Re-plan** — at minimum: try the next source when the person is missing.
9. **Deliver** — re-check each qualifying person's role; then a pipeline table plus a sheet/JSON export: per lead, company, person, why-this-lead, evidence, confidence, gaps, and a fact-based opener the seller rewrites. An explicit gap report ("found 41 of 50; 9 fit the company profile but no owner of the problem is publicly identifiable; here's what it would take").
10. **Capture outcomes** — the seller marks each lead *contact* or *skip*, and later *replied*, *meeting*, *opportunity*, *won* or *lost*. That's the whole suite in Phase 0.

**Explicitly out of scope for Phase 0:** connected CRMs, inboxes and network accounts (Phase 2); commercial data (Phase 3); open-web source discovery; seller-defined stages, notes, follow-up drafts, re-checks before contact and "what's working" (Phase 1); any second goal type; any UI beyond what's needed to brief, approve, read and mark.

**MVP is done when:** a goal of the canonical shape runs end to end without human rescue for briefs from two sectors, the output survives a manual audit at or above the accuracy bar, and a real seller marks most leads as ones they'd contact.

## First experiments

Run these in order; each has a kill/continue signal.

**E1 — Can the brief be compiled?**
Take 10 real seller briefs from at least two sectors (start with your own — Phiuto selling Phiuto, and a sustainability-reporting software product selling to sustainability teams — then replace with design-partner briefs as soon as they exist). Run the scouting interview by hand. Hand-compile each into measurable criteria.
*Signal:* if criteria can't be written unambiguously for most of them after a short interview, the interview needs stronger templates — fine, learn it now. If sellers find the interview annoying rather than clarifying, that's a product problem to solve before code.

**E2 — Can the person be found from public evidence, with profiles only confirming?**
For one target profile, take 30 Swedish companies and manually identify the owner of the problem from company websites, press, filings and registers, then confirm the role from a public profile read within terms. Record which source found them, how long it took, how confident you are, whether the role could be dated, and how often the profile was needed to confirm.
*Signal:* if a named decision-maker is publicly identifiable for fewer than ~50% of target companies, the wedge's typical targets need rethinking, or the seller's connected account moves forward from Phase 2. This is the experiment most likely to change the plan.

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
Write the legitimate-interest assessment for the Phase 0 data flows; have someone who does this professionally read it.
*Signal:* if the assessment cannot justify the person-level fields in the canonical goal, the fields change — before the first external run, not after.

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