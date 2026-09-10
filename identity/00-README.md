# Phiuto — Company Identity Docs

**Version: 2.5 — pivot to sales scouting (2.0), coherence pass (2.1), architecture kickoff brief (2.2), engineering review (2.3), search-engine design (2.4), all 2026-09-08; set-wide coherence pass and Phase 0 = AP1 reconciliation (2.5), 2026-09-09. The v2 core set is the baseline.**
**Status:** Pre-seed / concept. Nothing here is validated with paying customers yet — treat claims as hypotheses unless marked otherwise.

This set of documents is the canonical source of truth for what Phiuto is, why it exists, and how we talk about it. If a deck, a landing page, a pitch or a spec contradicts these docs, either the artifact is wrong or these docs need updating — don't let both versions live.

## The docs

| File | What it holds | Use it when |
|---|---|---|
| `01-identity.md` | Positioning, one-liners, mission, the sentence to leave behind, principles, what we are *not* | Writing anything customer- or investor-facing |
| `02-product.md` | The goal-driven loop, the scouting interview, Plan Mode, evaluation, re-planning, lead context, the follow-up suite by phase | Building or specifying product |
| `03-architecture.md` | Multi-agent system, seller model, source intelligence graph, engineering constraints incl. personal data | Engineering decisions, technical due diligence |
| `04-market-and-business-model.md` | Wedge, why sellers pay, pricing, unit economics, competitive answers | Go-to-market, pricing, sales conversations |
| `05-moat-and-strategy.md` | The seven assets, compounding loop, defensibility, seller → team → API | Strategy debates, investor "why won't you get crushed" questions |
| `06-roadmap-and-open-questions.md` | Phases, **the canonical metrics list**, core bets → experiments, risks, open questions (legal now central) | Planning, prioritisation, honest self-assessment |
| `07-pitch-deck.md` | The 12-slide main deck + 7 annexes + presentation notes | Fundraising |
| `08-north-star.md` | **Start here when building.** Locked decisions (incl. phase numbers for access tiers), Phase 0 MVP spec, experiments E1–E6 | Every working session on the product |
| `09-market-research.md` | **Superseded stub + research brief.** Must be rebuilt before any market figure is used | Any slide, memo or claim involving a market figure |
| `10-memo-market-opportunity.md` | **Superseded stub.** Regenerated from `09` once rebuilt | Diligence packs — not before rebuild |
| `11-memo-competitive-landscape.md` | **Superseded stub + research brief.** Vendor claims in `04` and the deck must be verified here | Diligence packs; quarterly competitor review |
| `12-engineering-architecture.md` | **The spec engineers build from.** Data contracts, execution model, state machines, fetch gateway and security floor, personal-data machinery, seams, build slices | Any implementation decision |
| `13-architecture-phase-1-goals.md` | **The build brief.** Decisions, goals G1–G12, AP1 shape, milestones, risks, open items | Planning the build; sprint scoping; onboarding an engineer |
| `14-search-engine-design.md` | **What the engine actually does.** The three loops, input surfaces and the Product Model, the tool catalogue, the seven pipeline archetypes, the plan lifecycle with preview, the interaction model, the Lead Dossier (confidence, why/why-not, routing), watch goals and time series | Designing or building any part of the search, the plan UI, or the lead presentation |

## Locked vs. living

- **Locked (00–05, 07):** the identity. Change only on evidence — an experiment result, a customer conversation, a source discovery, a legal finding — and record the change in the changelog below.
- **Living (06, 08, 09, 12, 13, 14):** the working surface. Update freely as experiments land; bump the version and date.
- **External-facing (10, 11):** derived artifacts for investors. They must never contradict `09` — regenerate them when `09` changes; never edit a number in a memo directly. **Both are currently withdrawn.**

One rule for market numbers: **every figure used anywhere traces to `09-market-research.md`**, with its source link and verification tier. `09` is currently a stub, so **no market figure goes on a slide** until it is rebuilt. Worked lead counts in examples are labelled *illustrative* until measured.

**Phase naming:** `06`/`08` use docs Phase 0–4. `13` and `14` call the first build "AP1" = docs Phase 0 plus the fundraising demo. Don't mix the two numberings.

## How to use this set

- **One idea lives in one place.** Positioning, mission and the sentence to leave behind live in `01`; the canonical metrics list lives in `06`; phase numbers live in `08`'s locked table; build decisions live in `13`; the tool catalogue and pipeline archetypes live in `14`; data contracts live in `12`. Copy from there rather than inventing a variant.
- **Mark hypotheses as hypotheses.** Anything flagged `[UNVALIDATED]` is a belief we intend to test, not a fact.
- **Update `06` first.** When reality contradicts a plan, change the open-questions doc before changing the pitch. The pitch should trail the truth, not lead it.

## The one thing to remember

> A database executes a filter. Phiuto pursues a goal.

Everything else in these documents is an elaboration of that sentence.

## Key decisions in v2

- **What Phiuto is:** a goal-driven multi-agent system for B2B sales — a scouting agent that understands the seller, proposes an editable plan, searches public data with a swarm of agents until the goal is met, and delivers leads with context and provenance; then a pipeline that tracks outcomes and, from Phase 1, follow-up — and learns what works.
- **Wedge: small B2B sales teams (1–10 people selling) in Sweden, any sector.** Sweden first because the company half of every lead is verifiable from public data; any sector because the customers all target the same Swedish and Nordic companies, so source knowledge compounds — and the scouting interview is exercised with briefs from more than one sector from Phase 0.
- **People are found from public evidence** (company websites, press, filings, registers); professional profiles are read, within platform terms, only to confirm and date a role. The seller's own connected tools arrive in Phase 2; commercial data in Phase 3.
- **Unit of execution: the completed goal**; economics north star: cost per qualified lead delivered.
- **Personal data is designed in, not avoided:** Phiuto collects only public professional information itself, on a lawful basis recorded per field; person data a seller uploads from their own records is processed *as processor* under the seller's basis, tenant-isolated and never used for shared learning. Both flows: retention and erasure in code, nothing from behind Phiuto's own logins or in breach of terms, person data isolated per tenant, nothing sent without the seller.
- **Honesty posture:** declared uncertainty over confident fabrication, always — including `company_only` leads when the person can't be found, and a visible rejected set.
- **The engine (`14`):** three loops — understand the seller from their own material, find the leads, learn from outcomes; a capability registry the planner composes into one of seven pipeline archetypes plus a shared per-company qualification spine; a plan preview that gives real numbers before commitment; leads delivered as dossiers with three-component confidence, why/why-not, and an automation-versus-human routing recommendation.
- **First build (`13`):** 2–3 engineers, ~18–20 weeks; Python, Postgres single store, custom orchestration with a single-leader scheduler and worker-claimed tasks, one fetch gateway for all egress, Claude primary with swappable providers, multi-tenant EU SaaS; done = a live fundraising demo on Scopes' CSRD goal in under ~10 minutes and a few euros on a disclosed warm cache.

## Changelog

| Date | Version | Change |
|---|---|---|
| 2026-08-11 | 1.0 | Initial set locked. Wedge: procurement / supplier discovery in Sweden. |
| 2026-08-12 | 1.1 | Evidence base added (`09`–`11`, procurement market). |
| 2026-08-16 | 1.2 | `12-engineering-architecture.md` added (procurement Phase 0 design). |
| 2026-09-08 | **2.0** | **Pivot.** Phiuto re-founded as a goal-driven sales scouting and pipeline tool. Docs `01`–`08` and `12` rewritten; the goal-driven loop, Plan Mode, evaluation, provenance and the engineering spine carried forward unchanged in principle; procurement removed entirely. Wedge locked: small B2B sales teams in Sweden, any sector. `09`–`11` superseded. Positioning lines replaced ("Google + Bloomberg" retired; "A scouting team for every seller"). |
| 2026-09-08 | 2.1 | Coherence pass after an adversarial review of all 13 docs (36 findings). Decisions: profiles confirm, never discover, in Phase 0; Phase 0 suite = outcome marks + opener; connected tools Phase 2, commercial data Phase 3. Verify before Evaluate; field vs lead statuses separated; canonical metrics list centralised in `06`; illustrative labels; `12` made self-contained. |
| 2026-09-08 | 2.2 | Added `13-architecture-phase-1-goals.md` from the architecture kickoff Q&A. |
| 2026-09-08 | 2.3 | Product review (`13` v0.2): co-curated search with a two-layer registry, seed modes, seller material and opinions-as-hypotheses; tailored analytics; the product → leads → customer-success arc as data-model doors. Then an independent engineering review (29 findings, 6 blockers) applied in `12` v1.3 and `13` v0.3: no values in the ledger, a fetch gateway for all egress, cross-process rate limiting, single-leader state-derived orchestration, per-company flow to meet the envelope, synthetic CI fixtures, RLS, grounding checks against prompt injection, seven seams. Decisions: non-EU model endpoints under a DPA; seller lists may include people (Phiuto as processor); warm cache disclosed in the demo; audits off-path; horizon ~18–20 weeks with nothing cut. |
| 2026-09-08 | 2.4 | Added `14-search-engine-design.md`: the engine's own design — three loops, Product Model from the seller's material, the tool catalogue, seven pipeline archetypes plus the qualification spine, plan preview, the interaction model, the Lead Dossier with routing, watch goals and time series. Deltas to `02`, `03`, `12`, `13` listed in `14` §12, not yet applied. |
| 2026-09-09 | **2.5** | **Set-wide coherence pass** (adversarial audit of all 15 docs plus the backend spec; 121 findings confirmed of 152 raised, then a second pass on `14`). **Decisions taken:** (1) *Phase 0 **is** AP1.* `08`'s Phase 0 spec rewritten to the scope `13`/`14` actually build — material ingestion and the Product Model reflection, two-layer registry with tenant sources, plan preview, bounded exploration on deficit, lead dossiers with routing and a visible rejected set, one tailored analytics view, four surfaces — with `02` and `06` following, and the out-of-scope list rewritten. Two reconciliations recorded openly in `08` rather than hidden: `13` still names one sector, and the accuracy bar is now pooled and post-hoc because audits are off-path. (2) *Personal data has two flows, and only two:* Phiuto as controller over public professional data, and Phiuto as **processor** over person data a seller supplies from their own records — amended in `08`'s locked row, `03` constraint 8 and `07` A6, with `00`/`01` following. (3) *The pre-pivot backend spec is withdrawn* — `docs/backend/IMPLEMENTATION-PLAN.md` archived (it defined a supplier-only `goal_type`, had no person or lead tables, and claimed no earlier document was normative); its six non-negotiables now live in `13` §13 as a constraint→mechanism table, with an ADR register discipline. (4) *Files renamed* to the long names every doc already cited, so all ~48 cross-references resolve. **Fixed:** `06`→`12` §6.5 (was §6.3); `12` §3.3→§6.3 (was §6.1); `12`'s dangling `13` §4.1; duplicate `budget_authorised` in the ledger enum; `failed_retryable` reworded to `12` §5's actual states; `08`'s living-doc list; `06`'s team-slide status; blocker count 5→6; `14` §7 heading level; `14`'s archetypes renumbered `AR1`–`AR7` to stop colliding with `02`/`12`'s rungs A–D; `12` and `14` given distinct roles as the *implemented* and *design* capability vocabularies; changelog added to `10`. |
