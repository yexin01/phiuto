# Phiuto for Swedish tech sellers: free automation, an adaptable pipeline, and proof

**Date:** 2026-09-24 · **Status:** approved in conversation; Stage 0 in build ·
**Supersedes nothing.** It extends the 2026-09-23 spec (`2026-09-23-phiuto-key-zero-cost-client-design.md`, "plan A"), which another session is implementing now.
**Authority it answers to:** `identity/01`, `02`, `04`, `08`, `11`, `14`; `docs/adr/0009`–`0012`. Departures are listed in §10. They get an ADR only when their code lands, and that ADR is numbered after 0013, which belongs to plan A.

**How this was produced.** Nineteen agents worked in two rounds:
- **Round 1:** four read-only maps of the code and the authority documents, and four web research passes with live checks.
- **Round 2:** three roadmap designs, each through its own lens (unit economics, tech-seller value, proof). Six adversarial fact-checkers tried to refute the claims the roadmap rests on. A synthesiser merged the result, and a hostile critic reviewed the merge.

Everything the checkers refuted or corrected is listed in §9. **The engine has never run live.**

Every figure carries one of these labels:

| Label | Meaning |
|---|---|
| **[V]** | Observed by a verifier on 2026-09-24 |
| **[R]** | Observed live by the research round, not re-checked |
| **[C]** | Arithmetic from code constants or list prices |
| **[U]** | Unmeasured |

No figure about Phiuto's own cost, yield, latency or accuracy is measured.

## 1. The ask

The founder's words, 2026-09-24: *"how should we improve the product for tech sales? what can we automate? especially here in sweden? all that costs little for us. or architecture improvements? the most adaptable pipeline for their usage and need, optional of course. quality is best, but we need to prove it."*

### Decisions taken in the conversation

| Question | Decision |
|---|---|
| What happens after this spec | This spec first, then **Stage 0 only** (§5.1): offline code, on files plan A does not own. Everything else waits for plan A, for E2, or for a founder decision. |
| Tech sellers vs. the locked wedge | **A first cohort inside the any-sector wedge.** Tech-seller packs and tech-first design partners, with the generic pack always on and at least one non-tech brief kept in every experiment. `identity/04` and `08` are not amended. |
| What a spent free-search cap means | **Buy nothing more.** A run's own free-query cap being used up counts as *the free tier answered*, not *the free tier is unavailable*. The remaining companies keep only the €0 signals. This settles, for this case, how ADR-0010 decision 2 is read. `PHIUTO_PAID_SEARCH` still governs deployments that have no free tier configured at all. |
| E2 timing | **Code first.** The E2 preparation (pre-registration, labelling guide, register sample) comes after Stage 0. |

## 2. Constraints

These are unchanged, and nothing here relaxes them:
- no new Python or npm dependency (stdlib plus `httpx`, `lxml`, `pydantic`, `fastapi`, `scrapling`, `openai`);
- LinkedIn is never fetched;
- no email-pattern guessing, no purchased or appended contact data, no mobile numbers;
- evasion off and robots.txt obeyed;
- nothing is ever sent to a prospect;
- person data is tenant-isolated;
- confidence is computed by code;
- every extracted value is grounded;
- never commit and never branch.

Two constraints are added by the moment we are in:
- **Plan A's files are off limits** until it lands: `hosting`, `keycheck`, `tenancy`, `server`, `control`, `auth`, `engine`, `understand`, `store`, `discover`, `config`, `models`, `context`, `ui/*`, `docs/legal/*`, ADR-0013 and the operator documentation.
- **Shared test fixtures** (`tests/fixtures/web`, `tests/test_golden*.py`) are plan A's gate. Coordinate before changing them.

## 3. Evidence

### 3.1 Where Phiuto's money goes

Each point below was read from code [V code-read], and the costs are [C, U]:
- **A spent free-search cap silently buys metered search.**
  - There is one cap of 60 queries per run (`config.search_query_cap`), shared by the playbook (up to 12), website resolution (up to 30), discovery and per-company research.
  - Once it is used up, `Sources.free_search` returns `None`. `signals.research` (strong model plus `web_search`) and the explore agent (provider search, no `max_tool_calls`) then take over (`signals.py:257-278`, `people.py:391-414`).
  - `seed.seed_wave` and `llm.search` set no `max_tool_calls`. Only the opt-in `deep_seed` does.
- **The explore agent is the most expensive per-company seam.**
  - It runs on the strong tier and replays its whole transcript each round (`store=False`).
  - A round-5 transcript is about 40–50k input tokens, roughly €0.03–0.12 per explored company [C].
  - `plan._EST` has no line for it.
- **Spend goes to leads that cannot qualify.** `find_signals` runs for every fit or uncertain company whether or not an owner was found, so company_only leads pay for research (`engine.py:415`).
- **"Find more" may pay again** for `product.model` and the playbook. `content_key` hashes live-crawled text, and the seller site is re-crawled on every run.
- **Drafts are written for n+3 leads** on the strong tier.
- **The cost of a single lead is not measured correctly.** `Lead.cost_eur` is a meter delta taken while six companies run at once (`engine.py:392,436`) [V].
- **`plan._EST` is wrong in both directions.** For 25 leads it sums to €4.77 with a free seed search and €4.95 with a paid one, against a €4 ceiling [V arithmetic]. It must not be used as an economics claim.
- **Nothing caps total spend.** The only limits are a per-run ceiling, 20 runs per workspace per day and 3 concurrent runs. The worst case is about 20 × €4 per workspace per day [C].
- **No provider-side discount is used:**
  - Flex and Batch are 50% of Standard for GPT-5.6 and GPT-6 [V].
  - Cached input is 0.1× and cache writes 1.25× [V].
  - The backend sends no `service_tier` [V].

### 3.2 Model prices: the table is stale [V]

OpenAI released `gpt-6-sol` and `gpt-6-luna` on **2026-09-22**. Prices per 1M tokens (input / cached input / output):

| Model | Standard | Batch and Flex |
|---|---|---|
| gpt-6-sol | $2 / $0.20 / $10 | half of Standard |
| gpt-6-luna | $0.10 / $0.01 / $0.50 | half of Standard |

- Neither model is in `config.PRICES_USD`, so `price_for` falls back to `(10, 1, 50)`. That is 5× the real price for sol and 100× for luna. It errs safe, but would end runs early.
- OpenAI now places `gpt-5.6-terra` (our "strong" tier) at the *mini* tier.
- Web search costs **$10 per 1k calls at every tier**. No discount is documented under Flex or Batch, and nothing says `web_search` works inside Batch.
- For GPT-6, EU data residency is Standard-only and costs 10% more. Flex is beta and can return an unbilled 429.
- The `gpt-5` snapshots in our fallback chains shut down on 2026-12-11 [R].

### 3.3 Swedish free data: what exists, what it is worth

| Source | What it gives | Access | Caveat |
|---|---|---|---|
| **Annual-report iXBRL bulk**, `vardefulla-datamangder.bolagsverket.se/arsredovisningar-bulkfiler/arsredovisningar/{YYYY}/{WW}_{n}.zip` [V] | Revenue (`Nettoomsattning`); average employees (`MedelantaletAnstallda`) *when tagged*; fiscal year; a new filing as a dated event | Free, no key, weekly (published Monday 00:00 GMT). Parts are about 105 MB, 2–19 per week. There is no listing, so parts are found by probing until a 404. Weeks are zero-padded. Entries are nested: `<orgnr>_<FYE>.zip` holds one `.xhtml` | **Coverage: about 53% of AB reports filed digitally in 2024** (386,593), 60.5% in January 2025 [V, secondary sources], skewed to small firms. **Employees were tagged in only 3 of 7 sampled reports** (Wilson interval about [0.16, 0.75]). Revenue appears in 7 of 7 but is often 0 and tagged in several contexts. Signatory and auditor names appear in every report: personal data, never parsed. Reuse is under CC BY 4.0 and conditional on GDPR. The host's robots.txt serves a CAPTCHA |
| **Bolagsverket bulk file** (`…/bolagsverket/bolagsverket_bulkfil.zip`) [R] | `verksamhetsbeskrivning` (registered business description), deregistration, bankruptcy, liquidation and reconstruction under way | Free, no key, weekly, about 250 MB | The organisationsform distribution must be checked before ingestion, because sole traders may be present. Postal address is dropped |
| **JobTech JobSearch** [V] | Hiring by organisation number | Free, no key | The **X-Fields mask works**: the ad text and `application_contacts` are never received. Repeated `employer=` gives OR semantics (digits only). `total` is `{"value": N}`. `employer.url` may be null. **`qfields=skill` does nothing for product names and can return the whole corpus.** Staffing and consultancy firms post on behalf of clients: in a 10-ad sample for "Dynamics 365", about 6 of 10 [R] |
| JobTech Historical, `limit=0` [R] | Ad counts per organisation number, used as hiring velocity | Free | Counts only |
| **TED v3** [V] | Buyer and winner organisation numbers, CPV codes, contract end dates | Anonymous POST | Identifiers exist only on eForms-era notices. Empty fields are omitted. Identifiers come with and without dashes. **Winner name and identifier arrays are not index-aligned.** Names are objects keyed by language |
| DNS over HTTPS (Cloudflare, Google) [R] | MX (Microsoft 365 or Google Workspace), SPF, TXT verification tokens, subdomain CNAMEs | Free, via httpx | A new third-party recipient of target domains, so it needs an ADR and an E6 entry. A TXT token proves only that an account once existed |
| SCB PxWeb (e.g. TAB5166) [R] | Enterprise counts by SNI × size class | Free | Aggregates only, SNI 2007. In SNI 62, 61% of enterprises have 0 employees (sole traders included) |
| SCB Företagsregistret API [V] | Size class for every company, status codes, Reklam codes | Free since 2025-06-26, client certificate | **Terms of use are unpublished**, so prospecting use cannot be verified. Being replaced by an API-key API from September 2026. Förordning 1984:692 §20 and Reklam codes 21–23 (and phone blocks 12/13/22/23) apply. **On hold** |
| Kolada, Vinnova, CORDIS, Cision RSS [R] | Municipal digital-adoption KPIs; grants; EU R&D participation; press releases | Free | Niche. Name matching is needed except for CORDIS VAT numbers. Cision's terms are unreviewed |
| **Not sources** | PoIT (F5 challenge), MFN feeds (robots.txt disallows `*.rss/*.json`), bolagsverket.se info pages (CAPTCHA), allabolag, bolagsfakta, ratsit | — | Honest clients are refused, and we do not work around it |

**Swedish defects found in the current code [V code-read]:**
- **"AB …" names never ground.** `company.name.split()[0]` gives a 2-character anchor, and `is_grounded(min_len=3)` refuses it. Free research then returns an empty but non-`None` result, so the signals are lost silently. "Svenska …" over-matches.
- **Organisation numbers are not validated.** `find_orgnr` has no Luhn check and no third-digit rule, yet the number keys C-geo and the job-ad lookup.
- **A city or region switches the Swedish register off.** A goal geography of "Stockholm" or "Skåne" maps to no ISO code, so the register is never used.
- **Head-count provenance is mislabelled.** A site-read head-count on a Swedish register hit is labelled a register fact.
- **The SNI index is never used.** The `code LIKE ?` query scans the whole table.
- **The CSV has no orgnr column.**
- **The prefilter fires on "avdelning".** When a short title such as "VD" is a persona title, the substring test matches it.

### 3.4 The proof gap

Phiuto guarantees *provenance*: every value is a verbatim quote on a page it fetched. It does not measure *correctness*.

What is missing:
- **The tests prove refusals, not precision.** The golden tests run on invented companies with canned model answers.
- **Confidence is uncalibrated.** Every dial constant is a hand-set prior, and `CONFIDENCE_VERSION` is never stored.
- **Outcomes cannot be analysed.** Marks are last-write-wins, carry no reason and are joinable for only 180 days.
- **Past claims cannot be re-checked.** Evidence has no payload hash, and hosted page bodies are swept after 2 days.
- **The measurement machinery does not exist:** no AuditRecord, no golden set, no E-series harness, no economics view.

### 3.5 Competition, 2026-09-24

These are deltas to `identity/04` and `11`, recorded here and not yet applied.

- **Goava** (Swedish) sells nearly our loop [V]:
  - four agents (ICP, Prospecting, Research, Signal), an MCP server, and two-way sync with HubSpot, Pipedrive, SuperOffice, Salesforce, Dynamics, Upsales and Lime (upper tier only);
  - a visible pricing calculator: Discover Starter €560/month platform fee, Team €800/month, 25% off yearly, €1 per extra credit;
  - "roughly 7 credits per qualified prospect" for prospecting plus research, or 2–3 for prospecting alone. The €390/€590 plan cards remain only in hidden page markup;
  - Enento (owner of UC and allabolag) holds about 45.5% (2024-12-31), impaired in 2024 and Q4 2025. **No buyout happened.**

  `identity/04`'s row "Vainu/Goava/D&B … don't find the person, plan the search, or learn the seller" is **false for Goava**.
- **Spiich** (Stockholm, €3M seed on 2026-09-23) markets prospects it "set aside with a reason" [V]. **"We show a rejected set" is no longer unique.** The defensible claim is narrower: per-claim source, date and quote; a declared "could not verify"; and a measured hit rate.
- **The do-it-yourself substitute now ships from the incumbents.** Vainu launched its MCP server on 2026-03-17 [V], and Apollo has been in Claude since 2026-02-24 [R]. Independent research finds that deep-research agents still hallucinate [R, arXiv 2601.22984].
- **Price anchors, for comparison and never as proof:**
  - HubSpot Breeze: $1 per recommended lead (100 credits) since 2026-04-14, on a HubSpot subscription [V].
  - Vainu Prospecting: from €3,500 a year plus €200 onboarding [V].
  - Leadfeeder: €0–599+ a month [R].
  - Clay: $167–446 a month plus credits [R].
  - Cognism: about $15k platform fee plus per-seat fees [R, third party].
- **Regulation:**
  - Italy's Garante fined Lusha €2M (decision 542, 2026-07-14). The decision is under a Tribunale di Roma interim order of 2026-09-08 and is being challenged; it is *not* documented as suspended [V].
  - CJEU C-199/24 (2026-07-09): a Swedish publishing certificate does not exempt a database from GDPR [R].

## 4. What the answer is

**For tech sellers.** Evidence the seller can open, from sources the incumbents charge for or do not offer:
- stack fit and displacement angles from the company's own page scripts, and later DNS;
- dated tech and team-growth hiring;
- size and revenue *where filed*;
- CRM-ready CSV keyed by organisation number, with existing customers excluded;
- lookalikes of the seller's own customers built from the register;
- learning from their contact and skip marks.

**Not** contact data, **not** firmographic breadth, **not** LinkedIn signals. The handoff is an evidence-backed account and role that the seller acts on in their own CRM and Sales Navigator.

**The adaptable pipeline** (§6) is `identity/14`'s capability registry at its smallest: a list of detectors (cost class F, personal-data attributes, fixtures) plus versioned **packs**:
- Packs are chosen deterministically from the seller model the website already produces, so the client configures nothing.
- A pack may add columns and notes. It may reorder leads or weight timing **only once the seller can see and edit it** (A12).
- Only a criterion the seller has confirmed may reject.

**Architecture.**
- Close the leaks before swapping models.
- Put free deterministic facts in front of every model call.
- Attribute every euro to a company.
- Flex and GPT-6 only through a non-inferiority gate.

**Proof** (§7) is layered:
1. deterministic precision fixes;
2. label-free counters, and official ground truth where independent;
3. E2 recorded on at least 2 sectors;
4. a frozen, blind, double-labelled Swedish golden set;
5. E3 against "Claude or ChatGPT plus a Nordic data MCP";
6. pilots where the client chooses the sample.

Every figure carries n and a Wilson interval.

## 5. Roadmap

### 5.1 Stage 0: now, offline, on files plan A does not own

Each item lands with the full suite green in a single step, is announced to the plan-A session, and has tests that **fail with the fix switched off**.

**S0.1 Measure every euro**
- **What:**
  - `llm.py`: a ContextVar `cost_scope`, read by `Meter.add`, which fills `Meter.by_scope[scope][seam]`.
  - The scope is set in `qualify.assess_company` (later seams in the same task inherit it) and around `deliver.draft_approach`. Fixed run costs stay in scope `""`.
  - A new `gatestats.py` holds counts-only counters at the gate refusals.
- **Files:** `llm.py`, `qualify.py`, `deliver.py`, `people.py`, `signals.py`, new `gatestats.py`.
- **Not in Stage 0:** reserve-before-send. It ends batches earlier, so it is decided after E2.

**S0.2 Swedish precision fixes** (no recall risk)
- **What:**
  - `htmltext.valid_orgnr` (third digit at least 2, and a Luhn check), used by `find_orgnr`, `jobs.orgnr_digits` and the exclusions.
  - `htmltext.name_anchor_words` replaces `company.name.split()[0]` at every same-company check, and `profile_from_hits` requires every distinctive employer word (ADR-0012 d.6).
  - Head-count is kept only if its digits appear in its quote, and a site-read head-count is never labelled a register fact.
  - The VD prefilter matches on word boundaries.
  - Undecidable leads get their own funnel step.
  - The SNI query becomes a range predicate.
- **Files:** `htmltext.py`, `research.py`, `signals.py`, `people.py`, `qualify.py`, `deliver.py`, `registers_se.py`, `jobs.py`, `seed.py`.

**S0.3 A spent free cap buys nothing** (decision 3)
- **What:**
  - `RunSearch.capped`.
  - `free_research` returns an empty answer once the cap is spent.
  - Explore gets `paid=False` when the cap is spent, and a per-company search budget.
  - **`max_tool_calls` on every metered search**: `llm.search`, the agent loop, `seed.seed_wave`.
- **Files:** `websearch.py`, `research.py`, `people.py`, `llm.py`, `seed.py`, `offline.py`.

**S0.4 CRM-ready output** (pure functions)
- **What:**
  - `to_csv` appends `orgnr` and `domain`.
  - A pure `to_crm_csv(result, preset)` with presets `hubspot`, `pipedrive` and `nordic` (nordic headers unverified).
  - `Exclusions` accepts valid organisation numbers. `assess_company` checks them before its own first fetch.
  - **Not yet on the live Swedish path.** A register row has its website resolved in discovery (fetches and a free query) before it reaches `assess_company`. The check before resolution is a `discover.py` change, handed to plan A (§5.2).
- **Files:** `deliver.py`, `seed.py`, `qualify.py`.

**S0.5 JobTech at the source**
- **What:**
  - An X-Fields mask that keeps `employer.workplace` and `number_of_vacancies`.
  - `total["value"]`, and a tolerated null `employer.url`.
  - Batched `for_employers`.
  - No ordering change.
- **Files:** `jobs.py`, `signals.py`.

**S0.6 Technographics module**
- **What:**
  - `techdetect.py` and `data/vendors.json`, Phiuto-owned rules including Nordic vendors, matching `script_srcs` and the page generator.
  - **Module and tests only.** It reaches the CSV once A8 adds `Lead.stack`. It is never written to `competitor_view` or signals.
- **Files:** new `techdetect.py`, new `data/vendors.json`.

**S0.7 evalkit core**
- **What:**
  - `evalkit/stats.py`: Wilson, Clopper–Pearson, kappa, PPI mean, `n_required`, exact McNemar.
  - Replay by full URL.
  - A version manifest.
  - Read-only economics over stored runs.
  - **Recording against real sites is refused** until E6 covers evaluation.
- **Files:** new `evalkit/`.

**S0.8 Annual-report parser**
- **What:**
  - `filings_se.py`: central-directory reading by Range request, nested entries, and whitelisted `ix:nonFraction` facts only, with `Underskrift*` and auditor tags never parsed.
  - `ApiClient.get_bytes` under the same host allow-list.
  - Synthetic-zip tests. No sync and no wiring.
- **Files:** new `filings_se.py`, `apiclient.py`.

Handed to the plan-A session instead of edited here:
- the organisation-number exclusion in `Discovery._tier_register`, before website resolution (review finding 2026-09-24);
- **the service-wide and per-workspace spend cap (a launch blocker);**
- the two GPT-6 price rows;
- notice of the `llm.py` edits;
- any golden-fixture change;
- the evalkit hooks (`make_gateway`, `make_llm`, `Engine.sources_factory`, `Gateway(scraper=)`).

### 5.2 After plan A lands

| ID | What | Why |
|---|---|---|
| A1 | GPT-6 price rows (if not handed over earlier); a per-seam tier map (`PHIUTO_SEAM_TIERS`); lead the model chains with gpt-6 **only after the gate passes**; review the fallback chains before 2026-12-11 | §3.2 |
| A2 | "Find more" hygiene: a continue run reuses the approved model without a re-crawl unless the seller asks; memoise `plan.discovery` so `codes_hash` stays stable; a **keyset** register cursor carrying filter and ranking versions; companies rejected on a hard criterion join the delivered set | OFFSET over a changing order skips or repeats rows |
| A3 | Drafts for n leads, not n+3. Draft eagerly only for qualifying leads routed personal; the rest on demand | Drafts are the largest line in the illustrative LLM bill [C] |
| A4 | Swedish cities and regions map to SE plus a region filter; warn when a geography maps to nothing | "Stockholm" switches the register off [V] |
| A5 | `Lead.cost_eur` from `by_scope`; cost per qualifying and per named lead on RunResult; workspace and service spend caps in `_admit` (unless the plan-A session lands them first) | §3.1 |
| A6 | `Evidence.payload_hash` and `page_date`; `Lead.versions`; `Company.resolution_method`; the person dial separates "identity corroborated" from "role dated" | Auditability |
| A7 | Append-only `outcome_events` with reason codes; a de-personalised feature row that survives the sweep; `learn.py` (reorders, never excludes); a calibration prompt | Learning is the moat (`identity/05` asset 7) |
| A8 | `Lead.stack`; stack and size decided *before* `company.assess`, with evidence, only for criteria the seller has confirmed | Cost per lead |
| A9 | Universe ordered by lookalike score and description match, on the keyset cursor | Oldest-first works against scale-up sellers |
| A10 | JobTech `employer.url` becomes the first website candidate, still confirmed; the preference set built from Taxonomy concept IDs | Website resolution is the top of the funnel (12 of 32 [R]) |
| A11 | CRM export preset endpoint; CRM-export upload (company columns only, raw file never persisted) | Processor-flow decision |
| A12 | Packs shown as editable sentences on the confirmation screen | Conflicts with the 09-23 spec's "no playbook on this screen": founder decision |
| A13 | E6 gains a quality-evaluation purpose; the eval store gets a short fixed retention, deleted by default, purged by domain when an erasure touches it; commission the E6 professional review (it blocks every pilot) | Needed before any real-page recording |
| — | Register ingestion from the Bolagsverket bulk file (dead-company flag, FTS5 description) and annual-report facts, both built **by the sync sidecar as separate read-only files** with a stated request budget; filters and ordering switched on only with A2's versioned cursor | Tenant runs never write the shared index |

### 5.3 After E2

These are the person-level and quality-affecting cuts: the explore cascade (deterministic probes, then the fast tier, then the strong tier on a deterministic trigger), and lazy drafts on a cheaper model. Each needs E2 and the gate:
- N4: company_only leads skip paid research.
- The name-token prefilter.
- Minimum quote lengths.

**The failure branch is pre-registered here:**
- If E2 finds a named owner for fewer than about 50% of target companies, the product repositions: account lists with why-now evidence, handed to Sales Navigator; or the Phase 2 connected account is pulled forward.
- If the observed-route share is low, pricing and positioning change (`identity/04`).

In either case the locked free preview's numbers 2 and 3 (identifiable-person share, observed-route share) come from these measurements.

### 5.4 Later

| ID | What |
|---|---|
| L1 | Swedish golden set: 200–400 AB sampled from the register, stratified, with a published seed; a 70/30 dev/test split; the rubric frozen after a 20-company pilot; two blind annotators, kappa per field; company fields first, person fields only after A13 |
| L2 | A binary support judge from a different model than the extractor, never fed back into a lead, calibrated on at least 150–200 human labels; prediction-powered inference at volume |
| L3 | E3: the same briefs run by Phiuto, by a seller with a stopwatch, and by Claude or ChatGPT with a Nordic data MCP; contact fields stripped from the comparator's output; vendor terms checked |
| L4 | Pilots where the client chooses the sample (pre-registered, across at least 2 sectors, only after the E6 review) |
| L5 | A private methodology document; a public page only by founder decision |
| L6 | Embedding pre-rank (`text-embedding-3-small`, pure-Python cosine), certified by recall@K |
| L7 | Cross-tenant cache of public company facts, never person data |
| L8 | Public-sector pack: TED and Kolada |
| L9 | Account watch |
| L10 | NIS2 / EAA "possibly in scope — not legal advice" flags |
| L11 | SCB API: only once its terms are read and the new API exists |

## 6. The adaptable pipeline

- **Detector:** `Detector(id, cost_class="F", personal_data=False, licence, fixtures, fn)`. `find_signals` composes its deterministic sources from a list filtered by the active packs, instead of hard-coding them. Paid research stays governed by `paid_search`.
- **Pack:** versioned data holding an id, a one-line label, detector ids, ordering weights and a default export preset.
  - `select_packs(model, goal)` is deterministic keyword rules over the seller model, never a model call.
  - Packs v1: `generic-b2b` (always on), `crm-martech`, `security-msp`, `erp-finance`, `web-ecommerce`, `it-consultancy`, and **at least one non-tech pack** so the two-sector test does not compare a tuned pipeline with an untuned one.
- **What a pack may change:**
  - **Before A12:** columns and gap-report notes only.
  - **After A12:** ordering and timing weights, shown as editable sentences. Any timing effect bumps `CONFIDENCE_VERSION`.
  - **Never:** rejection. Only a criterion the seller has confirmed rejects.

## 7. How quality is proven

**Per figure:**
- Every figure carries n, a Wilson (or Clopper–Pearson) interval, a date window and a version stamp.
- Support rate is reported separately from grounding rate and gate-refusal rate.
- Precision is reported per field and per lead, split by provenance: register, site-grounded, model-judged.
- Reliability is reported per confidence bucket, instead of ECE.

**Sample sizes [C]:**
- About 139 items per field show a lower bound of 90% at an observed 95%.
- 25 of 25 correct proves only a lower bound of 86.7%.
- n = 30 at 50% gives the interval [0.33, 0.67].

**Gates:**
- **Every cost cut passes a pre-registered non-inferiority gate** (an exact McNemar test on the frozen dev split) before it becomes a default.
- **Official ground truth is used only where independent.** Filed head-count can score the engine's *site-read* head-count. It cannot score a size decided from the same filing.

**What convinces a tech sales leader:**
- a batch on their own ideal-customer profile, sample chosen by them;
- a blind side-by-side against their current tool, scored by their own account executive;
- the share of accounts new relative to their CRM;
- a clickable quote, URL and date on every claim;
- their own replies and meetings.

Bounce and connect rates do not apply, because Phiuto guesses no emails.

## 8. Do not do

- **Sources.**
  - Do not enable stealth, proxies or evasion.
  - Do not use a source that refuses honest clients (§3.3), nor the undocumented Nasdaq news endpoint without permission.
- **Contact data.** Do not fetch LinkedIn, promote a profile link to a contact route, guess emails, output mobile numbers, or buy or append contact data. Never ingest SCB Telefon or E-post.
- **Never parse or store:**
  - iXBRL signatory or auditor names;
  - JobTech ad text or `application_contacts` (mask them);
  - TED contact persons;
  - DMARC report local parts;
  - the person columns of a client's CRM export.
- **Dependencies.**
  - No new dependency: no numpy, pyarrow, duckdb, dnspython, Wappalyzer packages, RouteLLM or LOTUS.
  - Do not vendor GPL fingerprint data. If the open rule set is ever synced, pin a commit and checksum, review updates, guard against ReDoS without the `regex` package, and never commit rules translated from it.
- **What counts as a fact.**
  - `competitor_view` is only for `goal.competitors`. Other detections never become signals or draft facts.
  - A JobTech server-side match is `grounded=False` and never a draft fact.
  - JSON-LD people count only when the name and title also stand together in the visible text.
  - A developer hire is not `hiring_relevant_role` unless the vocabulary is amended with a version bump.
- **Shared state.** Tenant runs never write the shared register index. One tenant's fetches never change another's filter or ordering.
- **Confidence and judges.**
  - A model's self-reported confidence is never a score or a cascade trigger.
  - A judge's output never feeds a lead.
  - The judge never shares a model or prompt with the extractor.
- **Models.** Do not switch default models before the gate.
- **Numbers.**
  - Publish no cost, yield, latency or accuracy figure without n, an interval, a window and a version.
  - Do not quote vendor lift or accuracy figures, or a derived Goava per-prospect price, as evidence.
  - Do not use `plan._EST` or today's `Lead.cost_eur` in any economics claim.
- **Search.**
  - Do not buy metered search to double-check an empty free result, or once the free cap is spent.
  - Do not use the Batch API for an interactive click, or assume `web_search` works in Batch or is discounted under Flex.
  - Do not use JobTech `qfields=skill` for product names. Do not pair TED winner arrays by position.
- **Evaluation data.**
  - Do not copy client runs, pages or outcomes into the eval store.
  - Do not put real pages, labels or runs into git, CI, fixtures, docs or the site.
  - Do not tune on the frozen test split, or change the rubric after seeing engine output.
- **Scope.** Do not make the product tech-only.
- **Claims.**
  - Do not claim "we show a rejected set" as unique.
  - Do not cite Lusha's fine as suspended.

## 9. Corrections: claims from the research that did not survive

1. **Annual reports do not solve Swedish size.** Digital-filing coverage is about 53% of AB in 2024, and employees were tagged in only 3 of 7 sampled reports. A missing value is not zero, and unknown-size rows are kept.
2. **JobTech `qfields=skill` does not find tech hiring server-side.** "salesforce" is not a recognised skill, and the parameter can return the whole corpus (43,101 against 8,308).
3. **Goava's pricing.** The €390/€590 cards are hidden legacy markup. The visible prices are €560 and €800 platform fees plus €1 per credit. No per-prospect euro figure is quoted.
4. **Enento and Goava.** 45.5% (2024), not ≥44.1%. The buyout was refuted.
5. **Lusha.** Under an interim order and being challenged, not "suspended".
6. **TED.** Identifiers exist only on eForms-era notices, and the winner arrays are not aligned.
7. **SCB API.** Free, but its terms are unpublished and it is sunsetting. Not "a free size filter to wire".
8. **The VD prefilter leak.** It exists only in the persona-vocabulary half, and only when a short title is a persona title.
9. **Two locations.** `_REGIONS` and `target_countries` live in `discover.py`. The +0.2 corroboration is applied in `deliver.py:113-114`.
10. **Savings estimates.** "The free-cap leak saves €1–2+ per batch" and "Flex saves €0.5–2.2 per batch" both exceeded their own [C] bounds. Which leak is largest is **[U]**.
11. **"Quality-neutral".** The cost cuts are not all quality-neutral. On the thin SearXNG profile, stopping at the cap removes the only route to event signals; decision 3 accepts that trade and E2 measures it.

## 10. Departures (for the ADR that ships with the code)

| From | Departure | Why |
|---|---|---|
| ADR-0010 d.2 | A spent run-level free-query cap counts as "the free tier answered", so no metered fallback | Founder decision 3; Phiuto pays |
| ADR-0012 "deferred: annual reports" | Parser built (S0.8); ingestion and wiring later, from the sync sidecar | Free data [V]; coverage caveats in §3.3 |
| `identity/14` §3 capability registry | Built at its smallest: a detector list plus packs | "Config + fixtures" growth path |
| `identity/04`, `11` | Competition deltas (§3.5) recorded, not applied | Locked docs change on evidence through the changelog |

## 11. What this does not settle

The founder decisions below are named here and not taken:
- **Launch blocker: the spend caps**, and who implements them.
- LinkedIn search-title corroboration and the +0.2, tied to the open 0.8 automation floor.
- Company_only leads carrying deterministic signals only (N4).
- EU data residency versus Flex and Batch.
- Operator credentials: a Bolagsverket API key, an SCB certificate.
- A DNS-over-HTTPS resolver as a data recipient.
- GPL fingerprint data.
- Commissioning the E6 professional review, which blocks every pilot.
- An Article 14 "where we found your details" line.
- Plan Mode cost visibility versus "no euros on client screens". Unreconciled, an input to ADR-0013. The locked preview's *yield* numbers stay visible either way.
- Brave API priced against metered search.
- The SearXNG engine profile.
- The E2 briefs, cap and arms.
- The eval store's location and retention.
- Labellers and pass bars.
- What happens below the accuracy bar (`identity/08`:67).

**Nothing here is measured.** The first measured figures come from E2.

## 12. File map

| Area | Files |
|---|---|
| Measurement (S0.1) | `llm.py`, `qualify.py`, `deliver.py`, `people.py`, `signals.py`, new `gatestats.py` |
| Precision (S0.2) | `htmltext.py`, `research.py`, `signals.py`, `people.py`, `qualify.py`, `deliver.py`, `registers_se.py`, `jobs.py`, `seed.py` |
| Free-cap rule (S0.3) | `websearch.py`, `research.py`, `people.py`, `llm.py`, `seed.py`, `offline.py` |
| CRM output (S0.4) | `deliver.py`, `seed.py`, `qualify.py` |
| JobTech (S0.5) | `jobs.py`, `signals.py` |
| Technographics (S0.6) | new `techdetect.py`, new `data/vendors.json` |
| evalkit (S0.7) | new `evalkit/` |
| Filings (S0.8) | new `filings_se.py`, `apiclient.py` |
| Tests | new test modules per item; golden fixtures only after coordination |
