# 14 — The Personalised Search Engine: Design

**v0.4 — 2026-09-12. Living doc.** (v0.1 2026-09-08; v0.2 2026-09-09 renumbered the archetypes `AR1`–`AR7` to stop colliding with `02`/`12`'s rungs A–D, fixed the §7 heading level, and split the capability vocabulary: `12` holds what is *implemented*, §3 here holds the *design*. v0.3 separated **observing** a published contact route from **deriving** one — see §3.4. v0.4 resolved three of §13's open decisions — self-serve timing, MCP timing, a held utility bundle — from the full product-capability pass following `11`.) `12` says how the machine is built; `13` says what gets built first. This doc says **what the machine actually does** — the tools it needs, the pipeline shapes it can compose, how it works *with* a sales team rather than for them, and how a lead is presented so a seller can act on it in thirty seconds. It is the design behind `02-product.md`'s loop, at the level an engineer or a designer can build from.

Everything here is per-tenant unless marked shared. Phase labels follow `08`/`13`: **AP1** = the first build; **P1/P2/P3** = docs Phases 1–3.

---

## 1. The three loops

Phiuto is not one loop. It is three, running at different speeds, feeding each other. Confusing them is how these products get built wrong.

| Loop | Speed | Question it answers | Output |
|---|---|---|---|
| **Understand** | Once at onboarding, then on drift | *What do you sell, to whom, against whom, and what does a good lead look like for you?* | The **Seller Model** (offer, ICP, personas, disqualifiers, proof points, opinions, capacity) |
| **Find** | Per goal, minutes to an hour | *Who should you talk to, why, and how sure are we?* | A **pipeline of Lead Dossiers** + a gap report |
| **Learn** | Continuous, weeks to months | *What actually worked, and what changed out there?* | Updated model weights, hypothesis support, **watch alerts**, time-series insight |

The first loop is what makes the second personal. The third is what makes the second better than last month. A competitor with the same tools and no first or third loop is a search box.

```
   material ──▶ UNDERSTAND ──▶ Seller Model ──▶ FIND ──▶ Dossiers ──▶ seller acts
                    ▲                              │                      │
                    └──────────── LEARN ◀──────────┴──── outcomes ◀───────┘
                                    │
                              watch alerts (time series on companies you care about)
```

---

## 2. Loop 1 — Understand: from product to model

The interview alone is a weak instrument: sellers under-describe their own product and over-describe their ICP. The strongest input is **their own material**, read by Phiuto and reflected back for correction. "From product to leads" starts here.

### 2.1 Input surfaces

| Surface | What we get from it | How it arrives | Notes |
|---|---|---|---|
| **Free-text brief** | The goal in the seller's words; vocabulary we should reuse | Chat | Never the only source |
| **The seller's website** | Offer, value propositions, proof points, named customers, pricing signals, positioning language, competitors mentioned | URL → bounded crawl | Highest ratio of signal to effort |
| **Internal documents** | Pitch decks, one-pagers, case studies, battle cards, ICP docs, pricing sheets, win/loss notes, RFP answers | Upload (PDF/DOCX/PPTX) | Battle cards are gold: they name competitors *and* the objections |
| **Lists** | Customers, lost deals, target lists, event attendees | Upload (CSV/XLSX) | Companies always; people under the seller's own basis (`12` §3.1) |
| **Stated opinions** | "CFOs never answer", "companies that just hired a sustainability lead convert" | Interview | Stored as testable **hypotheses**, never as filters |
| **Capacity** | How many conversations they can actually run per week | Interview, one question | Bounds N honestly and drives routing (§8.4) |
| **Public search on themselves** | How the market talks about them; review sites; comparison pages | `web.search` | Reveals competitor set the seller forgot to mention |
| **CRM / inbox** (P2) | Won/lost reality, who replied, deal cycles | Connector | Replaces self-report with evidence |

### 2.2 What Phiuto derives — the Product Model

A structured object under the Seller Model, every field marked `stated | inferred | unknown` with its evidence:

- **Offer** — what it does, in one sentence in their words; the job it replaces; category
- **Value propositions** — each with the proof point that supports it (a case study, a number, a customer name)
- **Qualifying attributes** — what must be true of a company for the product to be relevant *at all* (e.g. "in CSRD scope", "runs its own fleet", "manufactures in the EU")
- **Disqualifiers** — the negative ICP. Sellers rarely volunteer this and it is the single highest-yield thing to extract, because it removes noise from every future run
- **Buying group** — decision-maker, influencer, blocker, sponsor, each as a *function* plus a bilingual title vocabulary
- **Competitive set** — who they lose to, and the angle per competitor (from battle cards)
- **Price band and cycle** — determines whether a lead is worth a personal touch (§8.4)
- **Timing signals** — the events that make now the right moment
- **Language and tone** — how they write, what they would never say (feeds the opener)

**The reflection step is the product.** Phiuto shows the derived model and says: *"Here's what I read from your site and deck. I've marked what I inferred. Correct me."* Correcting a model beats answering twenty questions, and every correction is a `stated` fact that never has to be asked again.

**Drift:** the model is re-derived when the site changes materially or on a cadence (P1). A repositioned product with a stale model produces confidently wrong leads.

---

## 3. The tool catalogue

Every tool is a **capability** in the registry (`12` §3.2): typed inputs and outputs, a cost class, rate limits, licence and personal-data attributes, an independence group, and fixtures. Nothing calls the network except through the fetch gateway.

Cost classes: **F** free/near-free · **L** low (search API call) · **M** medium (rendered fetch, small model) · **H** high (strong model, paid data). PD = touches personal data.

### 3.1 Ingest and understand (loop 1)

| Capability | Does | In → Out | Cost | PD | Phase |
|---|---|---|---|---|---|
| `site.crawl` | Bounded crawl of the seller's own site | domain → payloads | M | — | AP1 |
| `doc.ingest` | Parse PDF/DOCX/PPTX, layout-aware, OCR fallback | file → text blocks | L | maybe | AP1 |
| `doc.extract_claims` | Value props, proof points, ICP statements, competitor mentions | text → typed claims | H | — | AP1 |
| `product.model` | Synthesize and diff the Product Model | claims → model fields with evidence | H | — | AP1 |
| `list.ingest` | Streamed CSV/XLSX → rows | file → rows | F | yes | AP1 |
| `list.resolve` | Rows → companies (and people, seller basis) | rows → entities + ambiguity queue | L | yes | AP1 |

### 3.2 Universe building — the seed layer

| Capability | Does | In → Out | Cost | PD | Phase |
|---|---|---|---|---|---|
| `register.enumerate` | Companies by SNI × size × region | filters → companies | F | — | AP1 |
| `register.lookup` | orgnr / name → company master data | id → company | F | — | AP1 |
| `lookalike.expand` | Similar companies from a seed set, explainably | companies → ranked candidates + reasons | F | — | AP1 |
| `directory.enumerate` | Member lists, exhibitor lists, award lists, portfolio pages | tenant source → companies | L | — | AP1 |
| `search.pattern` | Templated SERP queries from the persona/sector vocabulary | template + params → URLs | L | — | AP1 |
| `search.provider_grounded` | LLM-provider search; **fetch leads only, never facts** | question → URLs + what to look for | L | — | AP1 |
| `graph.walk` | From a company to related ones: partners, integrations, case-study subjects, suppliers, portfolio | company → related companies + relation type | M | — | P1 |
| `event.enumerate` | Companies from conference/webinar/award pages | source → companies | L | — | P1 |

### 3.3 Company enrichment

| Capability | Does | In → Out | Cost | PD | Phase |
|---|---|---|---|---|---|
| `web.fetch` / `render.fetch` | Fetch, plain or headless-rendered | URL → payload | L / M | maybe | AP1 |
| `site.map` | Find the pages that matter: about, team, careers, news, customers, sustainability, pricing | domain → typed page list | L | — | AP1 |
| `page.classify` | What kind of page is this, does it carry the field we need | payload → labels | L | — | AP1 |
| `filing.fetch` | Annual reports and filings | orgnr → documents | F/L | maybe | AP1 |
| `doc.extract(schema)` | Structured extraction against a declared schema, grounded | payload + schema → observations | M | maybe | AP1 |
| `tech.detect` | Technology and vendor footprint from markup, scripts, meta | payload → vendors + confidence | F | — | AP1 |
| `news.search` | Dated news mentions | company → dated items | L | — | AP1 |
| `jobs.search` | Job posts, function-matched and dated | company/function → posts | L | — | AP1 |
| `tender.search` | Public tender notices as buying signals | company/sector → notices | F/L | — | P1 |
| `financial.extract` | Revenue, growth, headcount trend from filings | documents → dated figures | M | — | P1 |

### 3.4 People

Every capability here is gated by the allowlist, the goal's personal-data scope, the source's permitted fields, and the erasure index (`12` §4.4, §6.4).

| Capability | Does | In → Out | Cost | PD | Phase |
|---|---|---|---|---|---|
| `page.find_people` | People in a function from team/management/contact pages | payload → person mentions | M | yes | AP1 |
| `press.find_people` | People named with a role in dated press | payload → person mentions | M | yes | AP1 |
| `filing.find_people` | Board and management from filings | document → person mentions | L | yes | AP1 |
| `profile.confirm` | Confirm and date a role already found elsewhere | (person, company) → dated confirmation | L | yes | AP1 |
| `team.map` | Buying group from resolved roles + the relation table | company → roles with relations | F | yes | AP1 |
| `person.recheck` | Is this role still current? | role → confirmation or `unknown` | L | yes | P1 |
| `page.find_contact` | Work contact route where the **employer published it** on a page the run already fetched — team, management, contact | payload → contact observation or `not_published` | F | yes | AP1 |

**Not built, deliberately:** email-pattern guessing or any other *derivation* of a contact route, purchased or appended contact data, mobile numbers, and anything from behind a login. These are the category's normal tools and they are exactly what our positioning refuses (`01`).

**The line is observed versus derived — not work versus private.** `page.find_contact` reads a route the employer chose to publish, on a page `page.find_people` already downloaded, and records it with provenance like any other extracted field; it costs nothing extra because the payload is already in hand. Guessing `firstname.lastname@` *fabricates* one, which is the precise failure the honesty posture exists to prevent — the two were previously bundled under one refusal, and only the second is refused. Where no route is published, the absence is itself a delivered fact (`unreachable` in `02`'s lead classes, `contact_route_not_published` in the gap report) — never a blank for inference to fill. Private contact details stay blocklisted at extraction (`03` constraint 8) whatever page they appear on, and collection under the controller flow **waits on E6 covering this field** (`08`).

### 3.5 Reasoning and derivation (deterministic unless noted)

| Capability | Does | Cost | Phase |
|---|---|---|---|
| `entity.resolve_company` / `entity.resolve_person` | The ladders in `12` §4.6; LLM only in the ambiguous band | F/M | AP1 |
| `criterion.evaluate` | Test one criterion against field values; returns pass/fail/undecidable + evidence | F | AP1 |
| `signal.detect(type)` | Rule per signal type over dated observations | F | AP1 |
| `competitor.footprint` | Vendor evidence → competitor presence + confidence | F | AP1 |
| `fit.explain` | Assemble why / why-not / what's uncertain from criterion results | F | AP1 |
| `confidence.compute` | The three-component score (§8.2) | F | AP1 |
| `angle.draft` | One-line competitive angle, evidence-bound (LLM) | M | AP1 |
| `opener.draft` | Fact-based opening in the seller's tone (LLM) | M | AP1 |
| `route.recommend` | Automation vs human, with reason (§8.4) | F | AP1 |

### 3.6 Verification

| Capability | Does | Cost | Phase |
|---|---|---|---|
| `verify.corroborate(field)` | Second independence group for a critical field | L | AP1 |
| `role.recheck_at_delivery` | Only where not confirmed this run | L | AP1 |
| `status.recheck` | Bankruptcy/liquidation check before delivery | F | AP1 |

### 3.7 Analysis and time

| Capability | Does | Cost | Phase |
|---|---|---|---|
| `analytics.compile` / `analytics.execute` | Question → typed query → view (`12` §3.4) | M / F | AP1 |
| `hypothesis.support` | Recompute an opinion's evidence from outcomes | F | AP1 |
| `watch.diff` | What changed since last run on a watched set | F | P1 |
| `timeseries.signal_response` | Signal → outcome relationship over time, with decay | F | P1 |
| `cohort.compare` | Segment performance over time | F | P1 |

---

## 4. Pipeline archetypes — what shapes we can actually build

A plan is not a fixed pipeline and not an improvising agent. It is **one or two seed archetypes plus a common qualification spine**, parameterised by the Seller Model. This is the honest answer to "what adaptable structures can we build": a small library of recognisable shapes a seller can understand and edit, composed per goal.

### 4.1 The seven seed archetypes

*Archetypes are numbered `AR1`–`AR7`, deliberately **not** lettered: `02` and `12` already use rungs **A–D** (seed / find people / signals / verify) for a different thing, and an archetype is not a rung. One archetype composes into several rungs; the qualification spine in §4.2 is what fills rungs B–D.*

| # | Archetype | Shape | Use when | Yield / risk |
|---|---|---|---|---|
| **AR1** | **Enumerate → Qualify** | Register enumeration → cheap structured filters → enrich survivors | The ICP is expressible in structured attributes (sector, size, region, legal scope) | High recall, low precision; cheapest seed; the default in Sweden |
| **AR2** | **Seed → Lookalike** | Customers/won deals → similarity on sector, size, region, signal profile → rank | The seller has traction but can't articulate the ICP | Precision follows the seed's quality; explainable, not a black box |
| **AR3** | **Signal-first** | Events (job posts, tenders, funding, regulation, launches) → resolve to companies → qualify | Timing matters more than fit; "who is in market now" | Small, hot sets; the highest reply rates; naturally recurring |
| **AR4** | **List → Enrich** | Seller's list → resolve → qualify → find people | The seller already has targets and wants them worked properly | Zero discovery cost; the fastest first value |
| **AR5** | **Graph walk** | Known customer/company → partners, integrations, case-study subjects, suppliers, portfolio → related companies | Ecosystem-shaped markets; "who else is in this orbit" | Great precision; depth-limited or it explodes; needs a stop rule |
| **AR6** | **Person-first** | People (speakers, authors, community members in a function) → their company → qualify | The persona is more findable than the company | **Legally the most delicate.** Gated: only from sources whose terms permit and where the person is professionally public in that capacity. Off by default |
| **AR7** | **Watch** | A standing universe → periodic diff → alert on change | Continuous coverage; customer success; competitive monitoring | Not a search; a subscription. P1 |

### 4.2 The qualification spine (shared by all archetypes)

Once a company is in the universe, the same per-company flow applies — and it runs **per company, not per rung**, so a fast company reaches the end while a slow one is still fetching:

```
company
  ├─ cheap structured filters (register fields)          ← kill early, kill cheap
  ├─ website acceptance (orgnr/VAT evidence) → site.map
  ├─ criterion enrichment (only fields still missing)     ← the worklist
  ├─ people: find → resolve → (confirm role, if qualifying)
  ├─ signals: only for companies that survive the filters ← never enrich the doomed
  ├─ combine → verify → criterion.evaluate → fit.explain
  └─ status: qualifying | company_only | disqualified | undecidable
```

Two ordering rules earn their place: **cheapest disqualifier first** (a size filter from register data costs nothing and removes half the universe), and **never spend on a company that has already failed a hard criterion**. Most of the envelope comes from these two, not from parallelism.

### 4.3 Composition

A plan declares: a **primary archetype**, optional **secondary** ones, the **spine configuration** (which criteria, which evidence policy), and the **stop conditions**. Examples the planner actually produces:

- *"Scopes, CSRD leads"* → **A** (register: SNI × size × in-scope) + **C** (hiring signal) as an ordering weight, spine with a sustainability-function persona.
- *"We have 40 targets, work them"* → **D** only, spine with full evidence policy.
- *"We closed 6 deals, find more like them"* → **B** seeded from customers + **A** to fill to N.
- *"Who's buying in our space right now"* → **C** primary, **A** as the qualification universe.
- *"Our partner's customers"* → **E** depth 1 from the partner, spine with the partner relation as a warm-path note.

The seller sees these as sentences, not graphs: *"Start from your customer list, find similar companies in the same sectors, and prioritise ones hiring for sustainability roles."* Editing the sentence edits the plan.

---

## 5. The plan lifecycle — built with the seller

### 5.1 Draft

From the Seller Model + the goal, the planner picks archetypes and sources across both registry layers (shared + tenant), orders the spine by cost, and estimates yield and cost per stage. Seller opinions **order and weight**; they never exclude.

### 5.2 Preview — real numbers before commitment

Before approval, Phiuto runs the **cheapest possible probe** — register counts, list resolution rate, a sample of ten companies through the spine — and reports:

> *"Your criteria match ~380 Swedish companies. Of the ten I sampled, 7 had a usable website, 5 had a named person in your function, 2 had an active hiring signal. Extrapolated: ~50 qualifying leads, ~110 company-only, est. €3.20 and 8 minutes. The binding constraint is finding the person, not finding the company."*

That paragraph is worth more than any plan diagram. It converts an abstract plan into a decision, it surfaces the real bottleneck before money is spent, and it is where a seller's "widen the size band" or "drop the ISO requirement" actually happens. Preview costs cents and prevents the two failure modes that kill trust: a run that returns 6 leads, and a run that burns budget on an impossible criterion.

### 5.3 Edit

The seller can: change the seed sentence (archetypes), add or remove a source (including their own), relax or tighten a criterion (with the preview re-estimating live), reorder the persona, cap budget or time, exclude companies, and set N. Each edit is a new plan version; approval authorises the budget.

### 5.4 Run, adapt, terminate

Per-company flow with a worklist; the evaluator runs continuously. When criteria aren't met the system re-plans in order: finish the current options → advance to the next stage → generate a **targeted micro-strategy** for the specific deficit ("9 companies have no person; try press and filings for those 9") → raise a **checkpoint** if the only remaining path crosses a cost, licence or personal-data boundary → stop honestly.

**Termination is explicit and always one of:** goal satisfied · diminishing returns (marginal qualified leads per euro below threshold) · budget ceiling · wall-clock ceiling · unattainable within constraints (with enumerated cause). Every one produces a delivery — there is no "failed run" that returns nothing.

### 5.5 After

The seller's accept/reject on each lead, and later outcomes, feed the model: criterion weights, source yield per target type, hypothesis support, and the routing thresholds.

---

## 6. How Phiuto interacts with the sales team

### 6.1 The economics of a question

Every question Phiuto asks must carry three things: **what it changes**, **the default if unanswered**, and **the cost of the default**. A question that cannot state all three is not asked — it is answered with the default and logged as `inferred`.

> *"Is 'mid-sized' by headcount or CSRD scope? If you don't answer I'll use CSRD scope, which includes ~180 companies your headcount definition would exclude."*

This is the difference between a system that feels like a colleague and one that feels like a form.

### 6.2 The moments

| Moment | Frequency | Blocking? | What happens |
|---|---|---|---|
| **Onboarding reflection** | Once | Yes, briefly | Phiuto shows the derived Product Model; the seller corrects. 10 minutes that improve every later run |
| **Goal brief** | Per search | Yes | Free text; existing model pre-fills |
| **Clarifying questions** | Per search, 2–4 max | Yes | Only plan-changing ambiguities, with defaults stated |
| **Plan preview and edit** | Per search | Yes | The real co-design moment (§5.2) |
| **Boundary checkpoint** | Rare | Parks the run | Cost, licence or personal-data boundary only, stated in outcome terms |
| **Ambiguity assist** | Optional, batched | **No** | "8 companies could be either of two entities — 30 seconds doubles the yield on them." The run continues regardless |
| **Delivery review** | Per search | No | The seller triages; accept/reject is training data |
| **Outcome capture** | Ongoing | No | One click per lead |
| **Calibration prompt** | Monthly-ish | No | "You rejected 9 of 11 leads with signal X. Stop weighting it?" |

A run **never stalls on a human** except at a real boundary. Everything else is offered, batched, and skippable.

## 7. What Phiuto must find out, and how

The information model behind the questions. Each item lists where it comes from *first* — asking is the last resort.

| Needed | Primary source | Fallback | Why it matters |
|---|---|---|---|
| What the product does | Website, deck | Ask | Everything downstream |
| Proof points | Case studies, site | Ask | The opener |
| Hard qualifying attributes | ICP doc, site, ask | Infer from customers | Criteria that can be tested |
| **Disqualifiers** | Lost-deal reasons, battle cards, ask | — | The highest-yield question nobody asks |
| Buying group functions | Deck, past deals, ask | Sector default | Person search targets |
| Title vocabulary (SV/EN) | Derived from the function + title table | Ask to confirm | Person matching accuracy |
| Competitors | Battle cards, site, search on themselves | Ask | Footprint checks and angle |
| Timing signals | Ask + sector defaults | Learn from outcomes | Prioritisation |
| Price band / cycle | Deck, pricing page, ask | — | Routing: is a lead worth a human hour? |
| **Weekly capacity** | Ask (one question) | Assume 20 | Bounds N; drives routing; prevents the 500-lead dump nobody works |
| Tone and no-go phrases | Their own writing | Ask | The opener sounds like them |
| Existing customers / open deals | Upload, later CRM | Ask | Exclusions — a lead they're already talking to destroys trust |
| Past outcomes | Marks in Phiuto, later CRM | — | The learning loop |

**Gaps Phiuto should proactively flag** rather than silently work around: no disqualifiers on file ("your rejection rate suggests I'm missing one"), a persona with no title vocabulary in the target language, a competitor set of one, no exclusion list, and capacity wildly below the N requested.

---

## 8. The Lead Dossier — how findings are shown

The unit of delivery is not a row. It is a card a seller can read in thirty seconds and act on, and open into full evidence when they doubt it.

### 8.1 Anatomy

1. **Header** — company, person, role (dated), overall match, routing recommendation, one-line reason, and the **contact route** where the employer published one — with *not published* shown as plainly as a found address, and never a guess.
2. **Why this lead** — each criterion met, with the evidence behind it, in the seller's own vocabulary. *"In CSRD scope (annual report 2025, p.4) · 240 employees (register) · no visible reporting tool (site scan)."*
3. **Why not / uncertain** — criteria failed or unverified, stated plainly. **This section is never empty and never hidden.** *"Could not confirm whether reporting is owned by finance or operations."*
4. **Timing** — signals with dates and strength. *"Posted 'Hållbarhetsansvarig' 11 days ago (strong) · Mentioned in trade press on CSRD readiness, 6 weeks ago (moderate)."*
5. **Buying group** — other identifiable roles with relation labels, and who is missing.
6. **Competitive position** — vendor evidence and confidence, plus the angle. *"Job post names a competitor's tool (moderate confidence) — lead with migration effort, per your battle card."*
7. **Recommended approach** — channel, angle, a fact-based opener draft in their tone, and the two or three facts to mention. Editable; never sent by Phiuto.
8. **What would raise confidence** — the priced next step for *this* lead. *"A press check (~€0.02) would date the role; without it the title is site-only."*
9. **Provenance** — every claim clickable to source and retrieval time.

### 8.2 Match confidence — three dials, not one number

A single blended score hides which part is weak, and the weak part is exactly what the seller needs to know. So: three components, each computed from corroboration, source quality and recency (never from a model's self-report), plus a headline.

| Component | Asks | Weak means |
|---|---|---|
| **Company fit** | Does this company meet the criteria? | The criteria weren't testable or the sources disagreed |
| **Person identification** | Is this the right person, in that role, now? | Site-only, undated, or stale |
| **Timing** | Is there a live reason to call now? | No signal, or a decayed one |

**The headline is the minimum of the components on critical dimensions, not the average.** A lead with perfect company fit and an unverified person is not a 75% lead — it is a lead with a person problem, and averaging hides that. The UI shows the headline with the limiting component named: *"62% — limited by person identification."*

### 8.3 The rejected set is visible

Everything excluded is shown, grouped by reason, one click away: failed a hard criterion (which one, with evidence), excluded by the seller's own list, no person publicly identifiable, unresolvable entity, not attempted (budget/checkpoint). Two reasons this matters: it is how a seller discovers their criteria are wrong ("why are all these excluded for size? my band is wrong"), and it is honest — a list of 41 from a universe of 380 invites the question *what happened to the other 339*, and the answer should be one click away, not a shrug.

### 8.4 Routing — automation or a human, and why

Phiuto never sends (`01` principle, `03` constraint 9). What it does is recommend **who should do what**, from lead value (size × fit × price band), confidence, signal strength and freshness, relationship warmth, and the seller's stated weekly capacity:

| Route | Meaning | Typical trigger |
|---|---|---|
| **Personal — priority** | Do this yourself this week | High fit, high confidence, fresh strong signal, senior person identified. Fills up to capacity, best-first |
| **Personal — standard** | Worth a personal note when there's room | Good fit and confidence, weaker timing |
| **Sequence candidate** | Suitable for the seller's own nurture sequence | Fit good, confidence adequate, no live signal |
| **Hold for signal** | Right company, wrong moment; watch it | Fit passes, no signal, person known |
| **Skip** | Not worth the effort, with the reason | Fails a soft criterion badly, or person unidentifiable and value low |

**One hard rule: nothing below the confidence floor is ever routed to automation.** A wrong personal detail in one human email is an awkward moment; the same error in a 200-message sequence is a reputation. The floor is per-tenant and visible.

Capacity turns this from advice into a plan: if the seller can work 15 conversations a week, "personal — priority" contains 15, not 50, and the rest are honestly labelled.

### 8.5 Views

The same dossiers, three ways: a **table** for triage and export, a **board** by routing recommendation (P1: by pipeline stage), and a **single dossier** view for the pre-call read. The analytics surface (§9) sits alongside, answering the seller's own questions rather than showing a fixed dashboard.

---

## 9. Loop 3 — Learn: outcomes, watch, time series

### 9.1 From outcomes (AP1)

Every accept/reject and every outcome updates: criterion weights (which criteria actually predict acceptance), source yield per target type, hypothesis support ("your CFO opinion: 3 replies from 14 CFOs vs 9 from 31 sustainability leads — insufficient data to confirm"), routing thresholds, and the opener patterns that got replies.

### 9.2 Watch goals (P1)

A standing goal over a set — your universe, your pipeline, your customers — that runs on a schedule and delivers **the diff, not the list**:

> *"3 companies entered your universe (new CSRD scope). 2 leads changed job — one to a company also in your universe. 1 customer posted a role your product touches. A competitor appeared on 1 account's job post."*

Mechanically this is rechecks on a schedule over existing machinery (`12` §12), which is why the arc to customer success is cheap: a customer is the same company with a different `TenantAccountRelation`, and churn risk is the same signal engine pointed at a different relation.

### 9.3 Time series (P1–P2)

Because signals are dated observations and outcomes are dated events, real questions become computable:

- **Signal response and decay** — *"Leads contacted within 14 days of a hiring signal reply at 2.3× your baseline; after 45 days the lift is gone (n=41)."* This directly changes when the seller calls, and it is the single most valuable thing the learn loop can produce.
- **Segment drift** — which sectors are heating up in your own data.
- **Universe dynamics** — how fast companies enter and leave your ICP.
- **Cycle timing** — from first touch to meeting, by segment and signal.

Honesty rules, enforced in the analytics layer: minimum-n before any claim, sample size always shown, "insufficient data" as a first-class result. With 50 leads and a dozen outcomes, most views will honestly say that — and saying it is what makes the view believable six months later when it doesn't.

---

## 10. What is personal, what is shared

The compounding story only works if this line is drawn in code (`12` §6.5).

| Per tenant, never shared | Shared, improves for everyone |
|---|---|
| Seller Model, Product Model, hypotheses, capacity, tone | Source intelligence: what a source holds, costs, breaks |
| People, roles, person observations | Company graph: identity, sector, size, website acceptance |
| Lists, uploads, tenant sources and what they yielded | Extractor quality per site class |
| Outcomes, routing thresholds, criterion weights | Signal rules and their calibration at company level |
| Analytics questions and views | Title → function → seniority vocabulary |

A seller's advantage compounds inside their tenant; the engine's competence compounds across all of them; nothing about a *person* crosses the line.

---

## 11. Phasing

**AP1 (the demo):** loop 1 with website + document ingestion and the reflection step; archetypes **AR1, AR2, AR4** plus **AR3** as an ordering weight; the qualification spine per company; plan preview; the full Lead Dossier with three-dial confidence, rejected set, and routing; outcome marks; the analytics compiler; hypothesis support.

**P1:** watch goals and diffs; archetypes **AR5** and **AR7**; `person.recheck`; signal-response time series; the working surface (stages, notes, follow-up drafts); tender and financial signals.

**P2:** connected tier — CRM and inbox replace uploads and self-report; account-intelligence template; archetype **AR6** only if a reviewed legal basis exists.

**P3:** commercial data behind the taint gate; customer-success template with health and renewal signals; cohort and benchmark analytics where the data honestly supports them.

---

## 12. Deltas to other docs

- **`12`** — add: `ProductModel` and its evidence links; capability entries for §3's tools not yet listed (`site.crawl`, `doc.ingest`, `doc.extract_claims`, `product.model`, `site.map`, `page.classify`, `tech.detect`, `directory.enumerate`, `search.pattern`, `graph.walk`, `filing.*`, `route.recommend`, `watch.diff`, `timeseries.*`, `page.find_contact`); `PlanPreview` as a first-class object with its own cheap-probe budget; `Archetype` on Plan; `Lead.routing` and `Lead.confidence_components`; `RejectedLead` as a delivered object, not a gap-report line; `SellerCapacity` on the Seller Model; a `LeadFeedback` object for accept/reject distinct from `Outcome`. **Also (v0.3):** a `contact_route` `PersonalField` on the controller flow with its own lawful-basis ref and retention class — distinct from the `work email` that already arrives on seller-uploaded lists under `seller_basis` (§6.4); the `contact_route_not_published` gap reason code alongside `person_not_publicly_identifiable`; and `unreachable` in the lead-class enum.
- **`02`** — the three loops as the product's shape; the reflection step; preview; dossier anatomy; routing. **Applied in `02` v2.3:** the delivered contact route and the `unreachable` class.
- **`13`** — M1 gains document ingestion and the reflection step; M2 gains plan preview; M4 gains routing and the rejected set. The demo script should show preview and the rejected set — both are trust moments. **Also (v0.3):** `page.find_contact` lands wherever `page.find_people` already does (no new fetch, no new rung); M4 renders the route and the *not published* state; the demo script should show one `unreachable` lead, because an honest gap is a trust moment too.
- **`03`** — Product Model and the ingestion pipeline as components; `route.recommend` under signal & context. **Also (v0.3):** constraint 8 reads "private contact details" in its extraction blocklist and stays correct as written — worth one clarifying clause that an *employer-published work route* is outside that blocklist and inside the controller flow, so the distinction is not left to inference.
- **`06`** (v0.3) — core bet 2 now has two halves (person identifiable, route observed), so its E2 instrument row needs the observed-route rate beside the person-identifiable rate; *cost per qualified lead* needs its denominator stated against the narrowed `qualifying` class; and the legal open-questions list should name the contact route as the field E6 assesses first.
- **`04`** (v0.3) — the free standalone preview (`08`) is a funnel step and belongs in the commercial section; and if E2's observed-route rate is low, the "replace your stack" framing weakens to "sits beside a data seat", which changes both the reference price and the competitive answers. Do not rewrite either until E2 has a number.

## 13. Open decisions (founder)

1. **Archetype AR6 (person-first)** — in the library at all, or excluded until a reviewed basis exists? Recommendation: excluded from AP1, designed for.
2. **Capacity as a required input** — ask every seller, or optional? It changes routing from advice into a weekly plan; recommendation: ask, one question, default 20.
3. **Does the seller act inside Phiuto or export?** Routing is more useful if the board is where they work; `13` defers integrations, so AP1 is board + export. Confirm that's the demo story.
4. **Confidence floor for automation** — a product default (recommendation: 0.8 on person identification) or per-tenant from the start?
5. **Preview budget** — how many cents/companies may the probe spend before approval? Recommendation: 10 companies, hard-capped, always free-tier sources.
6. **Reflection depth at onboarding** — is a 10-minute correction session acceptable to a small-team seller, or must it be under 3?

**Resolved since v0.3 (2026-09-12), from the product-definition pass following `11`:**

7. ~~**Self-serve onboarding timing.**~~ Split out of Phase 2 into Phase 1 on its own: a seller reaches the reflection step and an approved plan self-serve, ahead of any connected tool, rather than waiting on CRM/inbox integration. *Evidence:* every self-serve competitor in `11` has zero-friction entry; the free preview (§ above, `08`) narrows but doesn't close that gap, since running an actual goal still required us in the room. **Applied:** `06` v2.3 (Phase 1 and Phase 2 both rewritten).
8. ~~**Narrow, read-only MCP surface.**~~ Worth designing for once the free preview has usage data; not a current priority and explicitly not an early carve-out from the Phase 4 API gate — a preview-only surface (no execution, no write) neither claims nor needs to meet the "goals complete unattended" trust threshold that gate protects. *Evidence:* Rebel OS and GetLeads both distribute via MCP from day one with no application UI at all (`11` §3.4). **Applied:** `08` v2.4.
9. ~~**Meeting scheduling, Slack/Teams delivery, opener/angle A/B testing.**~~ Held — all three — until E4 shows whether sellers work leads inside Phiuto at all. None was promised in any doc, so nothing changes; recorded here so none gets quietly added before E4 lands. A/B testing is the one with existing machinery to extend (`hypothesis.support`, §9.1) whenever it is picked back up. **Applied:** nowhere — this is the record, not a doc change.

## Changelog

| Date | Version | Change |
|---|---|---|
| 2026-09-08 | 0.1 | Created: three loops; input surfaces and the Product Model; the tool catalogue (7 families, ~40 capabilities); seven pipeline archetypes plus the shared qualification spine; plan lifecycle with preview; the interaction model and question economics; the information model; the Lead Dossier with three-dial confidence, rejected set and routing; watch goals and time series; the personal/shared line; phasing; deltas and open decisions. |
| 2026-09-12 | 0.3 | **Observed versus derived contact routes** (§3.4). v0.2's single refusal line bundled email-pattern *guessing* with contact *observation* and so banned reading an address the employer had published on a page the run already fetched — leaving a delivered lead with no way to act on it, which `11` §2 shows is the one thing every competing product supplies. Added `page.find_contact` (AP1, free, PD yes); kept guessing, purchased data, mobiles and anything behind a login refused; made *not published* a delivered fact rather than a blank. Dossier header carries the route (§8.1). Deltas to `12` recorded in §12. Collection gated on E6 covering the field. |
| 2026-09-12 | 0.4 | **Full product-capability pass** — every capability a GTM/sales tool typically ships, checked against the v2 set and against `11`. Recorded five new permanent refusals (dialer, live-meeting agent, deliverability infrastructure, browser extension, contact-data resale — none previously written down) and resolved three of §13's open decisions: self-serve onboarding split into Phase 1 (applied `06` v2.3), a preview-only MCP surface deferred to post-usage-data and explicitly not an early exception to the Phase 4 API gate (applied `08` v2.4), and meeting scheduling / Slack delivery / opener A/B testing all held pending E4 (recorded only, nothing changed). Full capability sweep held in a workspace canvas, not this repo. |