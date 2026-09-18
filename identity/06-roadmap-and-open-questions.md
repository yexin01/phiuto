# 06 — Roadmap, Validation & Open Questions

**v2.3 — 2026-09-12.** Rewritten 2026-09-08 for the sales pivot; coherence pass same day (v2.1). v2.2 (2026-09-09): Phase 0 restated as AP1's scope; team-slide status and the `12` §6.5 pointer corrected. v2.3: self-serve onboarding split out of Phase 2 into Phase 1 on its own — evidence in `11` §3 is that every self-serve competitor in the pass has zero-friction entry, and bundling it with CRM/inbox connections was holding it hostage to a later, unrelated tier; Phase 2 narrowed to the connected-tools tier alone. Resolution recorded in `14` §13. Living doc — update it freely and bump the version. When reality contradicts a plan, update this file *before* updating the pitch.

## Geographic sequencing: Sweden first

Start in a controlled market with an unusually good open-data environment and a seller base that targets that same market.

**Target Sweden source ecosystem** (the Phase 0 subset is the hand-curated set in `08-north-star.md`): company register (Bolagsverket) · filed annual reports · company websites (team, management, news, customer pages) · press and trade media · job boards and career pages · public sustainability and annual reports · industry associations and event pages · open datasets (SCB; public tender notices as buying signals) · publicly visible professional profiles, read within platform terms to confirm roles

Build the engine where company data is structured, accessible and legally clear, and where a Swedish limited company is legally required to put its organisationsnummer on its website. Then expand:

```
Sweden → Nordics → DACH / Benelux → wider Europe
```

The architecture stays the same; the source ecosystem and the person-finding playbook expand.

**Why this is a real advantage:** the company half of every lead can be resolved and verified from public sources in Sweden with unusual reliability, so early runs produce clean signal about whether the *person-finding and scouting* layers work — the parts that are actually hard.

**Why to be careful with it:** Swedish sellers also target Norway, Denmark and Finland early, and those registers differ. Plan one Nordic neighbour as a deliberate stress test in Phase 2 — do not discover the gap during expansion.

## Validation strategy

Start with real sellers running real searches and measure ruthlessly.

**The canonical metrics list** (defined once here; `08`, `07` A7 and `12` §10 mirror it):

| Metric | Why it matters | Proves | Target |
|---|---|---|---|
| **Goal completion rate** | Does the system finish what it's asked without human rescue? | Demo | `[TBD]` |
| **Lead accuracy** | % of material fields (company fit, person's current role) correct on audit | Demo | `[TBD]` — set before the first customer; propose ≥95% on current role |
| **Fit acceptance** | % of delivered leads the seller marks "contact" | Demo | `[TBD]` — the seller's own judgement is the ground truth |
| **Conversation rate** | Replies and meetings per contacted lead, vs. the seller's own baseline | Business | Must beat baseline |
| **Cost per qualified lead** | The central economic experiment | Business | Must trend down |
| **Research time saved** | The value story in the seller's own units | Business (value) | vs. hours/week baseline |
| **Human intervention rate** | Are we automating or relocating the work? | Business | Must trend down |
| **Source and entity reuse rate** | Is the flywheel turning? | Business | Must trend up |
| **Suite retention** | Do sellers keep working leads inside Phiuto after the search? | Business | `[TBD]` — decides whether the suite is real |

The first three prove the demo. The rest prove the *business*.

### Core bets → how each is tested

The five bets stated in `02-product.md`, each mapped to an experiment in `08` and to a canonical metric above or, where noted, an experiment-level instrument that is not a canonical metric:

| Bet | Experiment | Metric / instrument |
|---|---|---|
| 1. A short interview yields testable criteria without annoying the seller | E1 | Goal completion rate; *instrument:* interview length and abandonment |
| 2. Public Swedish sources identify the *person* for a useful share of targets, with profiles only confirming | E2 | *Instrument:* person-identifiable rate (the evaluator's denominator) and `company_only` share |
| 3. Accumulated source and seller knowledge lowers cost per qualified lead | E5 | Cost per qualified lead; source and entity reuse rate |
| 4. Verification is good enough that the seller doesn't re-check | E3, audits | Lead accuracy; fit acceptance; human intervention rate |
| 5. Outcomes are captured with low enough friction to turn the learning loop | E4 | Suite retention; *instrument:* outcome marks per delivered lead |

## Phased plan

**Phase 0 — Prove the loop (now)**
One canonical goal *shape* (defined in `08`; the same scope `13` calls AP1), in Sweden, over a two-layer source registry — shared sources plus the tenant's own — with bounded exploration only where the curated layers leave a deficit. Exercised with briefs from at least two sectors. End to end: seller material → derived Product Model → reflection → interview → plan with a real-numbers preview, editable → search → company and person resolution (profiles confirm, never discover) → signals → verification → evaluation → delivery with provenance and a conditional role re-check → a pipeline table of lead dossiers with confidence, gaps, routing and the visible rejected set, where the seller marks outcomes, with an opener draft per lead, plus one tailored analytics view. Sheet and JSON export. Success = the loop completes without human rescue, and a real seller marks most of the leads as ones they'd contact.

**Phase 1 — Design partners and the working surface**
3–5 small sales teams with a recurring outbound need, across at least two sectors, running searches repeatedly. **Self-serve onboarding and interview move here**, ahead of any connected tool — a seller reaches the reflection step and an approved plan without us in the room. The suite becomes a working surface: stages, notes, follow-up drafts the seller approves, re-checks before contact, "what's working." Instrument everything in the metrics table. Success = they self-serve to a second search unprompted, work the leads in Phiuto, and would pay.

**Phase 2 — Productise the wedge and connect the seller's tools**
CRM push and pull (HubSpot, Pipedrive); the seller's inbox and own professional-network account as consented, scoped connections; one Nordic neighbour as a stress test. Success = a seller's connected tools replace manual export, import and exclusion lists, without us in the room.

**Phase 3 — Expand sources and geography**
Nordics, then DACH/Benelux. Commercial B2B data behind the licence and taint machinery. Success = cost per qualified lead falls as volume rises within a market.

**Phase 4 — Team tier and API**
Shared seller models, team-level "what's working," then an API once goals complete unattended. Success = an external application depends on us in production.

*No dates attached deliberately. Attach them once Phase 0 has a real completion rate.*

## Open questions — decide these

**Product**
- What is the minimum viable seller brief — how short can the interview be and still produce criteria the evaluator can test?
- How much of the suite does the wedge actually need beyond outcome marks — the Phase 1 working surface, or just a CRM push? (E4)
- What does the seller see when a goal returns 34 of 50 — and is partial delivery billable?
- Where is the line on the opener: a fact-based opening the seller rewrites (current stance), or a full draft?
- How do we handle a seller whose target is genuinely too small or too private to find — is "your ICP is 40 companies and here they are" a product?

**Technical**
- Person resolution: how do we link a name on a team page to a dated role and, via a profile read within terms, confirm it — and detect job changes cheaply?
- Signal detection: which two or three signal types carry the most weight for Swedish SMEs, and can they be verified from public sources?
- Competitor footprint: how reliable is "this company uses competitor X" from public evidence, and how do we express the uncertainty?
- Which parts of memory are shared across customers (company graph, source graph) vs. isolated (seller model, outcomes, person data)? A legal question as much as a technical one — the working answer is in `12` §6.5 (the shared-vs-isolated table); the licence half is `12` §6.3.
- Build vs. buy for extraction, rendering and search infrastructure.

**Commercial**
- Pricing unit: subscription plus per-goal usage is the working assumption — validate the reference price with design partners.
- Is commercial data cost (Phase 3) passed through, absorbed, or marked up?
- Who buys inside a 5-person sales team — the founder, the sales lead, or the seller with a card?
- What is the churn profile of small teams, and does the seller model's switching cost show up in practice?

**Legal / compliance — now central, not peripheral**
- Lawful basis for processing public professional data about people for B2B prospecting (legitimate interest under GDPR is the working assumption for B2B roles) — needs a written assessment (LIA) before any external run. `[UNVALIDATED — top legal priority; E6]`
- Transparency obligations: whether and when a person whose data we hold must be informed, and how a seller's outreach satisfies or fails that.
- Retention limits per data class (company data vs. person data vs. outcome data) and the erasure path, in code.
- Platform terms: which professional networks' public pages may be read to confirm a role, at what rate, and under what conditions; the seller's own consented account (Phase 2) as the only route to anything more.
- Redistribution rights on derived data; what "push to your CRM" means legally when the data is ours vs. theirs.
- What we contractually promise about accuracy, and what we explicitly don't.
- Recruiting-shaped goals are a different legal regime — explicitly out of scope until designed.

**Company**
- Founding team shape — the deck's team slide (`07` slide 02) is still a [TO COMPLETE] placeholder, and at pre-seed the team *is* the investment. This is the largest gap in the material.
- Raise size, runway target, and what the round is supposed to prove (should be: the Phase 1 metrics).

## Known weaknesses — status as of v2.1

| Weakness | Status |
|---|---|
| No market research for the new wedge | **Open — first research task.** `09`, `10`, `11` are superseded stubs until it lands |
| No team slide | Placeholder — **content still needed** |
| No traction, design partners or demo | **Open — the top product priority.** A working demo of one seller's search is worth more than any annex |
| No ask | Placeholder — **amount, runway, milestones still needed** |
| Illustrative numbers read as real | Labelled "illustrative" in `01`, `02`, `07`, `08`, `12` — replace with measured results as soon as they exist |
| "AI SDR" category noise | Positioned against explicitly in `01` ("what we are not"), `04` and deck slide 09 — must be backed by a refreshed competitive memo |
| Personal-data posture asserted, not assessed | Design stance in `03` and `12`; the written assessment (E6) is a Phase 0 deliverable |
| Person-identifiable rate unknown | The number most likely to change the plan; E2 measures it before code depends on it |

## Priority order — what actually remains

1. **Research pass** — market sizing and competitive landscape for the sales wedge, rebuilding `09`–`11` with sources.
2. **Run E1 and E2 by hand** — they cost days and decide the Phase 0 ladder.
3. **Build Phase 0** — one canonical goal shape end to end (spec in `08-north-star.md`), with the personal-data assessment alongside the code.
4. **Get design partners** — 3–5 small teams, two sectors, even unpaid.
5. **Fill in Team and Ask** slides with real content.
6. **Replace illustrative numbers with measured ones** from Phase 0 runs.

Everything from item 2 down is evidence-gathering, not writing. The docs are done until reality produces updates.