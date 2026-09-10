# 04 — Market & Business Model

**v2.1 — rewritten 2026-09-08 for the sales pivot; coherence pass same day.**
**Market sizes:** this doc deliberately carries no TAM/SAM/SOM figures. The previous evidence base (`09`) was built for a different wedge and is superseded; a new research pass is the first item in `06-roadmap-and-open-questions.md`. Until it lands, no market number goes on a slide.

## The problem we sell against

A B2B seller at a small company spends most of the week not selling. The work before the conversation — deciding who to target, building the list, finding the actual person, checking they're relevant, reading enough to open well — is done by hand, badly, or with tools that assume the seller already knows the answer.

> Sellers spend their time finding people instead of talking to them.

The tools that exist fall into three shapes, and each leaves the thinking to the seller:

1. **Databases with filters** — huge, generic, stale on people, weak on Nordic SMEs, priced for enterprise.
2. **Workflow builders** — powerful if you can wire up enrichment steps yourself; most small teams can't and won't.
3. **Outreach automation** — sends more messages to the same bad list, faster.

**The buying trigger** is usually one of three moments, and knowing which one you're in changes the sales conversation:
1. A founder or small team has to start outbound and has no one to do the research.
2. A team is paying for a database subscription and still building lists by hand because the data doesn't fit their market.
3. Outbound results have collapsed — reply rates down, and the team suspects the list, not the message.

## Why customers pay

**Today:** decide target → search database → export → check each company → hunt for the person → read their page → guess an angle → send → forget to follow up
**With Phiuto:** brief the scout → approve the plan → work the pipeline

The value shows up as:

- **More conversations per week** — the only number a seller ultimately cares about
- **Less research time** — hours per week, measurable against the seller's own baseline
- **Fewer wasted conversations** — leads that fit, with the right person, opened with something true
- **A pipeline that learns** — the second search is better than the first because the outcomes feed back

> Sellers don't need another database. They need the right people to talk to, and the reason to call.

**The honest version of the value prop:** we are competing against the seller's own time, a database subscription, and a cheap AI-SDR tool that promises to do everything. To win, a Phiuto pipeline has to be *more relevant than the database*, *less work than the workflow builder*, and *trustworthy enough that the seller acts on it without re-checking*. The third is the hard one. Fit and accuracy are the product; speed is the feature.

## The wedge

The initial wedge should be a seller type whose *targets'* information is:

**Fragmented · Frequently needed · Poorly served · Verifiable from public sources**

All four matter. Fragmented and poorly served means we solve a real problem; frequently needed means repeat runs over overlapping sources, which is what makes the graph and the seller models compound; verifiable means we can be honest without being useless.

**Decision (2026-09-08): small B2B sales teams in Sweden, any sector.** One to ten people doing sales, at companies selling to other companies — software, services, industrial equipment, materials, consulting. Founder-led sales counts.

**Why this wedge:**
- The target companies are overwhelmingly Swedish and Nordic, so the company universe, registers and source behaviour overlap across customers even when their products differ. That is what lets the graph compound at low volume.
- Swedish public company data is unusually complete and legally clear (register data, filed accounts, organisationsnummer on every website), and professional roles are unusually visible. The *company* half of a lead can be verified; the *person* half is the honest challenge — and experiment E2 measures it before we commit code.
- Small teams have no researcher, no ops person to run a workflow builder, and no enterprise data budget. The gap between what they need and what they can operate is widest here.
- Sales cycles for the tool itself are short: a founder can decide in a week.

**What we give up with it:** small teams pay less, churn more, and are less forgiving of a bad week. The revisit trigger is in `08-north-star.md`.

**Sector-agnostic, on purpose.** The seller model carries the sector; the engine does not. Restricting to one sector would make the first customers easier to find but would hide whether the scouting interview actually generalises — which is the central product bet. So Phase 0 runs one canonical goal shape with briefs from at least two sectors from the start; if the interview fails to generalise, we learn that before design partners, not after a rebuild.

## Candidate applications — one engine, many uses

The same goal-driven engine can, later, power:

| Application | The goal a customer states |
|---|---|
| **Sales scouting** (the wedge) | "Find and qualify the people I should be selling to, and help me follow up" |
| **Account intelligence** | "Before this meeting, tell me what's changed at this account and who's involved" |
| **Partner and channel discovery** | "Find resellers, integrators or distributors that fit this profile" |
| **Recruiting research** | "Find people with this profile at these kinds of companies" — legally distinct, out of scope until designed |
| **Market mapping** | "Map who sells what to whom in this niche" |

**Strategic caution:** "one engine, many applications" is true and is also the classic way early-stage companies dilute themselves. The engine being general is a *technical* fact; the go-to-market must be singular. Pick one wedge, win it, and let the generality be a surprise upside rather than a launch promise.

## Business model

Four layers, sequenced rather than launched at once (phase numbers as locked in `08`):

**1. SaaS per seller** (Phase 1+) — the pipeline, the seller model, follow-up and tracking. Predictable subscription; anchors the relationship.

**2. Usage per completed goal** (Phase 1+) — pay for searches, priced on the plan the seller approved. Aligns revenue with cost and with delivered value.

**3. CRM connection, then the team tier** — CRM push and pull (HubSpot, Pipedrive) arrives in Phase 2 as part of the seller-connected tier; the team tier — shared seller models, team-level "what's working" — is Phase 4.

**4. API** (Phase 4) — applications and AI agents call Phiuto for goal-driven B2B scouting. Only once goals complete unattended.

> Land with the seller. Expand to the team. Then to the stack.

### Pricing design notes

- **Subscription plus per-goal usage.** The subscription covers the pipeline and small searches from public sources; larger searches are priced per goal on the approved plan. Pure per-record pricing is the wrong unit: it rewards padding the list, which is exactly what we refuse to do.
- **Plan Mode is the pricing mechanism.** Estimated leads, cost and coverage before execution is what makes usage pricing acceptable to a founder watching the card.
- **Pass-through vs. absorbed data cost** for the commercial tier (Phase 3) is unresolved; a hybrid — subscription covers public-source goals, paid data billed at cost plus margin — is probably right. `[UNVALIDATED]`
- **Know the reference price.** A small team's mental anchors are: a database seat, an AI-SDR tool, a part-time SDR, or "free, I do it myself." Find out which before quoting. `[UNVALIDATED — E4]`
- **Never price on messages sent.** It is the industry norm and it is the wrong incentive.

## Unit economics thesis

Optimise for **cost per qualified lead delivered**, and behind it **cost per completed goal**.

- Early goals are expensive — unknown sources, wasted attempts, heavy verification, a seller model that is still thin.
- As the source graph fills in and the seller model sharpens, strategy selection improves: fewer wasted calls, more reuse of resolved companies, cheaper re-checks of people already known to that seller.
- Cost per qualified lead falls with volume *within a market*; it resets when we enter a new one.

**Optimise:** cost × fit × accuracy × speed.

**The risk to name out loud:** if cost per qualified lead does *not* fall — because person data decays too fast to reuse, or verification stays human-assisted — this is a services business with software framing. Instrumenting cost per lead from the first customer is the central experiment of the company.

## Competitive landscape

We will be compared to five things, and should have an answer for each. (Named vendors below are from general knowledge as of the pivot; the refreshed competitive memo `11` must verify each before anything goes to an investor.)

| They'll say | Our answer |
|---|---|
| "This is ZoomInfo / Apollo / Cognism / Lusha" (contact databases) | They sell a pre-built list with a search box, strongest on US enterprise, weakest on the Nordic SME market our customers actually sell into. We start from the seller's goal, find the person from public evidence, and show the evidence. |
| "This is Clay" (enrichment workflow builder) | Clay is a superb tool for a sales-ops person who can build the workflow. Our customers don't have that person. The scouting agent builds the plan; the seller edits it. Goal-driven, not workflow-driven. |
| "This is an AI SDR" (11x, Artisan, AiSDR and the like) | They automate the sending. We refuse to send without the seller, and we compete on whether the list was right in the first place. When reply rates fall, the list is usually the problem — that's our product. |
| "This is Vainu / Goava / Dun & Bradstreet (ex-Bisnode)" (Nordic company-data providers) | The closest local comparison and a likely *source* rather than a competitor. They provide company data and triggers; they don't find the person, plan the search, or learn the seller. Partner where possible. |
| "The foundation labs / LinkedIn will do this" | Models improve reasoning, not access, licensing, source knowledge, verification or the seller's outcome history. LinkedIn owns the biggest professional graph and its terms are the wall everyone else respects — our design finds people from public evidence, uses profiles only to confirm within terms, and (from Phase 2) uses the seller's own consented account; that is the only durable posture. This is the question that will decide the round. See `05-moat-and-strategy.md`. |