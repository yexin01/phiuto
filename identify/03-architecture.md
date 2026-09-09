# 03 — Architecture

**v2.2 — 2026-09-09.** Rewritten 2026-09-08 for the sales pivot; coherence pass same day (v2.1). v2.2: constraint 8 amended for the seller-supplied (processor) flow.** This is the target architecture, not the build order — see "Build-order implication" at the end and the Phase 0 spec in `08-north-star.md`. The buildable counterpart is `12-engineering-architecture.md`.

> The agents are not the product. The product is the coordinated system that drives them toward a sales objective — and learns the seller along the way.

"Multi-agent" is a commodity phrase. What is not commodity is a system that understands the seller well enough to plan, measures its own completion, chooses between search paths on cost and reliability, respects the people it finds, and gets better at all of it over time.

## Component map

```
                          SELLER MODEL
      (offer · target · persona · signals · competitors · exclusions ·
       definition of done — stated / inferred / unknown; plus outcome history)
                               ▲
                               │ reads & writes
                        SCOUTING AGENT
        (interviews the seller, resolves assumptions, compiles
         the goal into completion criteria)
                               │
                          ORCHESTRATOR
              (owns the objective, coordinates execution,
               holds budget and stopping rules)
                               │
        ┌──────────────────────┼──────────────────────┐
        │                      │                      │
   DISCOVERY             SOURCE INTELLIGENCE       STRATEGY
  finds candidate        what a source holds,      scores search paths
  companies & sources    how it is accessed        vs constraints → PLAN
        │                      │                      │
        └──────────────────────┼──────────────────────┘
                               │  (seller edits & approves the plan)
                         ACQUISITION SWARM
     (registers · websites · news · job posts · filings ·
      professional profiles to confirm roles ·
      seller-connected tools [Phase 2] · paid data [Phase 3])
                               │
                          EXTRACTION
              (heterogeneous input → structured claims)
                               │
                            ENTITY
          (resolve companies AND people; link person→role→company)
                               │
                         SIGNAL & CONTEXT
   (buying signals · team map · competitor footprint · opener)
                               │
                          VERIFICATION
              (cross-check, corroborate, score confidence)
                               │
                         GOAL EVALUATOR
        (satisfied? → deliver | not satisfied? → re-plan)
                               │
                           DELIVERY
              (role re-check · leads · gap report · gates)
                               │
                       PIPELINE & FOLLOW-UP
     (outcome marks, opener [Phase 0] · stages, notes, drafts, re-checks [Phase 1+])
                               │
                            MEMORY
   (seller model updates · strategies that worked · source behaviour ·
    cost history · company graph · outcome attribution)
```

## Components in detail

**Seller model** — the persistent, per-customer representation of what they sell, to whom, against whom, what "done" means by default, and what has worked. Every field carries its status (stated / inferred / unknown) and provenance (the seller said it on date X; inferred from CRM wins; learned from outcomes). It is read by the scouting agent, the strategy agent and the evaluator, and written by the interview, connected tools (Phase 2) and the follow-up loop. It is the first compounding asset per customer.

**Scouting agent** — interviews the seller. Turns the brief plus the seller model into measurable lead criteria and a definition of done. Must detect and surface ambiguity rather than resolving it silently: *"mid-sized" — by headcount or by CSRD scope? "sustainability lead" — the title, or whoever owns the reporting?* Stops asking when nothing unknown would change the plan. In the engineering doc the same component is called the *scout* or *compiler*.

**Orchestrator** — owns the objective end to end. Holds the budget, the deadline and the stopping rules. The only component that can decide to stop.

**Discovery agents** — build the candidate company universe and find candidate sources for it (registers, industry lists, published reports, event attendee pages, association memberships).

**Source intelligence agent** — determines what a source contains, how it behaves, how it can be accessed and under what terms. Reads from and writes to the Source Intelligence Graph.

**Strategy agent** — evaluates candidate search paths against constraints and produces the plan the seller sees in Plan Mode. Learns from execution history which paths yield decision-makers for which kinds of target.

**Acquisition swarm** — the agents that interact with registers, websites, news, job boards, filings and documents; read publicly visible professional profiles, within platform terms, to *confirm* a person's role once they have been found elsewhere; and — from Phase 2, with consent — the seller's own tools. Rate limiting, robots and terms compliance, personal-data gating and cost accounting live here.

**Extraction agents** — convert heterogeneous information into structured claims: about companies, about people, about events.

**Entity agents** — resolve companies (organisationsnummer) and people (name + role + employer + public profile), and maintain the person→role→company link with evidence and dates. People change jobs; the link is a dated fact, not a property.

**Signal and context agents** — detect buying signals from a fixed vocabulary (`hiring_relevant_role · regulatory_obligation · funding · leadership_change · expansion · product_launch · news_mention · competitor_footprint`), build the team map, assemble the competitor view from footprint signals, and draft the suggested opener — each with evidence.

**Verification agents** — cross-check material fields against independent sources and score confidence before the evaluator runs. Must track source independence: a directory that copies a profile page is not a second source.

**Goal evaluator** — decides whether the objective is satisfied, and is empowered to declare it unattainable within constraints.

**Delivery** — re-checks each qualifying person's role cheaply, materialises leads with evidence through the licence and personal-data gates, writes the gap report, and opens the pipeline.

**Pipeline and follow-up** — the seller's working surface. Phase 0: outcome marks and the opener draft. Phase 1+: stages, notes, follow-up drafts the seller approves, scheduled re-checks of a lead before contact, "what's working." Phase 2: pushes to and pulls from external CRMs.

**Memory** — seller model updates, successful strategies, failed approaches, source behaviour, cost history, the resolved *company* graph, outcome attribution. This is where the compounding happens — per seller for everything about people and outcomes; across sellers, at company and source level only, for the market they share.

## The Source Intelligence Graph

A machine-readable map of where B2B information lives. For every source we record:

| Dimension | What we store |
|---|---|
| **What** | Which entities (companies, people, events), fields and coverage the source contains |
| **Who** | Publisher, controller, jurisdiction |
| **How** | Access method, auth, rate limits, pagination, formats |
| **Quality** | Reliability, completeness, freshness, observed error patterns |
| **Cost** | Price model, per-call cost, licence terms, redistribution rights |
| **Personal data** | Whether the source holds personal data; on what basis it is public; whether its terms permit reading; what we may retain and for how long |
| **Structure** | Schemas, fields, identifiers, join keys |
| **Relationships** | How it connects to other sources; which identifiers bridge them |
| **History** | What worked, what failed, when it broke, what it cost — per target type |

This graph, together with the per-seller models, is the asset. The models are rented; the graph is ours.

### The compounding loop

```
More searches
   → More source observations + more outcome data
      → Better source intelligence + sharper seller models
         → Better search strategies
            → Lower cost per qualified lead, higher fit, fewer surprises
               → More searches
```

**Honest caveat:** the loop only compounds if searches overlap in sources and targets. That is the argument for one market first: Swedish B2B sellers overwhelmingly target Swedish and Nordic companies, so the company universe, the registers and the source behaviour overlap heavily across customers even when their products differ. Person-level knowledge decays fast (job changes) and is isolated per seller; company-level and source-level knowledge decays slowly and is shared. Weight investment accordingly.

## Cost architecture

Optimise for **cost per qualified lead delivered**, and behind it **cost per completed goal** (the unit of execution and of pricing), not cost per LLM call.

Preference order, cheapest reliable path first:

```
Knowledge we already hold (resolved companies, seller model, prior runs)
   → Open registers and open datasets
      → Company websites and published documents
         → Search / news / job posts / filings, with profiles to confirm roles
            → Seller-connected tools (CRM, inbox, consented accounts)   [Phase 2]
               → Commercial B2B data                                     [Phase 3]
```

Escalate only when the criteria require it. Two levers improve margin over time: better source selection (fewer wasted calls), and reuse (a company resolved last week doesn't need re-resolving today; a person's role, re-checked cheaply rather than re-discovered).

**The counter-risk:** reuse across customers is exactly where both data licensing and personal-data law get restrictive. Some commercial licences forbid retention; personal data has purpose limitation and retention limits regardless of licence. The architecture must mark data as *non-retainable* or *purpose-bound* per source and per field, and honour it — or the compounding story collides with the legal one. See constraints 4 and 8.

## Non-negotiable engineering constraints

1. **Every claim carries provenance.** Provenance is not a log; it is part of the record.
2. **Confidence is computed, not asserted.** Scores derive from corroboration, source quality and recency — not from a model's self-report.
3. **Source independence is tracked.** Corroboration requires genuinely distinct origins.
4. **Licence terms are enforced in code.** Retention, redistribution and rate limits are attributes of the source, checked at acquisition and delivery.
5. **Budgets are hard ceilings.** No goal spends past its authorised limit without a seller checkpoint.
6. **Every run is replayable.** Given the same plan and cached inputs, we can reconstruct how a result was produced.
7. **Failure is structured.** "Could not identify a decision-maker because Y" is an output type, not an exception.
8. **Personal data is gated, minimised and erasable.** Phiuto collects only public professional information itself; separately, a seller may supply person data from their own records, which Phiuto processes *as processor* under the seller's lawful basis, tenant-isolated and never used for shared learning (`12` §6.4). For both flows: a recorded lawful basis and purpose per field; retention limits enforced by the same sweep machinery as licences; erasure on request through one primitive; nothing fetched from behind Phiuto's own logins or in breach of a platform's terms — the seller's own accounts only as explicitly consented, scoped connections (Phase 2). Person fields that are never collected (private contact details, protected characteristics, anything about private life) are a blocklist at extraction, not a policy document. Person data is isolated per seller.
9. **Nothing is sent without the seller.** Outreach drafts are proposals. The system may prepare; only the seller sends, or explicitly delegates sending under limits they set.

## Build-order implication

The architecture is described as a full system, but it should not be *built* as one. The realistic first version is: scouting interview (template-assisted) → strategy over a handful of well-understood Swedish sources → company then person resolution, with profiles confirming rather than discovering → signals from two or three signal types → verification → evaluation → delivery with provenance → a pipeline table that captures outcomes. It is built for one canonical goal *shape* and exercised from the start with briefs from at least two sectors, because whether the interview generalises across sectors is the central product bet. Broad open-web discovery, connected CRMs and accounts (Phase 2), commercial data (Phase 3) and learned strategy scoring come later. Getting that one shape to genuinely-verified, actually-used leads is worth more than a wide shallow version of every component.