# 12 — Engineering Architecture

**v1.4 — living doc. Rewritten 2026-09-08 for the sales pivot; two coherence passes and one engineering review the same day (changelog at the end); v1.4 2026-09-09, set-wide coherence pass.** This is the buildable counterpart to `03-architecture.md`. `03` says what the system *is*; this doc says how the pipeline is *organised in code* — modules, data contracts, state machines, execution model — concretely for the first build (AP1, per `13`), with the growth path to the target system. It must never contradict `03`; where it refines `03`, it says so. Backend language is Python; store is Postgres. Every worked lead count in this doc is *illustrative*.

**Vocabulary:** `03`'s *scouting agent* is the **scout** (or *compiler*) here; `03`'s *acquisition swarm* is the **connectors + task runner**. Phases are as locked in `08`: Phase 0–1 public sources only; Phase 2 seller-connected tools; Phase 3 commercial data. The build brief `13` calls the first build **AP1** = docs Phase 0 + the fundraising demo.

**How to read it:** §1 ground rules. §2 the map and execution model. §3 the data model — read it before §4. §4 the pipeline stage by stage. §5 state machines. §6 storage, security, compliance. §7–§8 execution and budget. §9 model seams. §10 observability. §11 failures. §12 growth path. §13 decisions and open questions. §14 build order and testing.

---

## 1. Design stance

Seven rules shape every decision below.

**R1 — Modular monolith, three processes.** One Python codebase, one image, run as `api`, `orchestrator` and N `worker` processes plus a separate `browser` service. Package boundaries mirror `03`'s component map so a package can become a service later without a rewrite.

**R2 — The pipeline is a state machine over durable state, not a call chain.** A goal pauses for the seller (interview, plan approval, checkpoints) and survives restarts. No stage passes output to the next as a return value: every stage reads from the store, works, writes to the store, emits events. Work is *derived from state* (what exists without a successor), never from a stream cursor. The orchestrator advances state; it never holds it.

**R3 — Acquire first, interpret later.** Every fetch attempt writes a Retrieval; every successful one stores the raw payload immutably *before* parsing. Parsing, normalisation, resolution and signal detection are recomputable projections over stored payloads — subject to R7.

**R4 — Facts are immutable; conclusions are recomputed.** Retrievals, payloads and Observations are append-only (the deliberate exception: licence-, retention- and erasure-driven redaction, §6, which tombstones values while preserving structure). Field values, entity links, signals, confidence and evaluations are versioned computations over them.

**R5 — Deterministic by default; models at declared seams only.** LLM calls are allowed at exactly **seven** seams in AP1 (§9): five single-shot seams (brief parsing, unstructured extraction, resolution adjudication, competitor angle, opener), one structured compiler (analytics questions → typed queries), and one bounded tool-using loop (exploration). Everything else — scoring, budgets, evaluation, confidence — is deterministic, versioned code. A model never produces a confidence score. **All fetched text is untrusted input**: extraction output is accepted only when grounded in the visible text of the payload (§4.4).

**R6 — The ledger is the spine, and it holds no values.** Every state transition, task attempt, model call, cost item, verdict and seller action appends an event keyed by goal. Event payloads carry identifiers, hashes and counts — never field values, never model inputs or outputs, never personal data. Model I/O lives in the payload store under the retention class of its input (§3.3). The ledger table is append-only by *grant* (`UPDATE`/`DELETE` revoked from the application role), partitioned by month.

**R7 — Personal data is a typed, gated, expiring thing.** Any field about a natural person is a `PersonalField` with a recorded lawful basis, purpose, source class and retention class. Collected only from public professional sources on the allowlist or supplied by the seller under the seller's own basis (Phiuto as processor); never from behind Phiuto's own logins, never in breach of a source's terms; blocklisted fields are never written; retention is enforced by the sweep; erasure is one primitive that tombstones every value about a person across every store and blocks re-collection. Person data is isolated per tenant. R3 is bounded by R7: payloads and model I/O containing personal data carry short retention classes.

**Non-functional envelope (AP1, honest numbers):** goals/day: 1–10. Companies per goal: 10²–10³; people per goal: 10¹–10². Retrievals per goal: 10³–10⁴, mostly small HTML pages and API responses; rendered fetches capped per goal. **Wall-clock per goal: target under ~10 minutes for ~50 leads on a warm company universe (`13` §5); minutes to an hour cold.** Availability: business-hours, restart-tolerant. Infra cost near zero; dominant costs are model calls and (Phase 3) paid sources, both metered per goal.

---

## 2. The system at a glance

```
                ┌──────────────────────────────────────────────────┐
                │                 INTERFACE LAYER (api)             │
                │  auth · brief · interview · plan editor · tenant  │
                │  sources & lists · checkpoints · leads · outcomes │
                │  · analytics questions & saved views · progress   │
                │  (SSE from ledger)  · export sheet/JSON           │
                └─────────────────────┬────────────────────────────┘
                                      │
  CONTROL PLANE (orchestrator, single leader)                       
  ┌──────────────────────────────────────────────────────────────┐
  │  SELLER MODEL SERVICE · GOAL SERVICE · SCOUT (COMPILER)       │
  │  PLANNER · ORCHESTRATOR (derives tasks from state, advances   │
  │  goals by compare-and-set) · EVALUATOR · BUDGET METER         │
  └───────────┬──────────────────────────────────────────────────┘
              │ inserts tasks                         ▲ verdicts
              ▼                                        │
  DATA PLANE (N workers claim tasks directly: SKIP LOCKED + lease)
  ┌──────────────────────────────────────────────────────────────┐
  │  ACQUISITION   connectors → FETCH GATEWAY (SSRF/egress rules, │
  │                shared per-domain rate limits, robots cache)   │
  │                → Retrievals + Payloads; BROWSER SERVICE for   │
  │                rendered fetches (own container, own egress)   │
  │  EXTRACTION    Payload → Observations; keyed by payload hash; │
  │                personal-field gate + grounding check          │
  │  NORMALISATION · RESOLUTION (Companies; People ↔ Roles)       │
  │  SIGNALS & CONTEXT · COMBINE / VERIFY · DELIVERY (gates)      │
  │  ANALYTICS EXECUTOR (typed queries, tenant filter in code)    │
  └──────────────────────────────────────────────────────────────┘
              │ everything reads/writes through RLS
              ▼
  ┌──────────────────────────────────────────────────────────────┐
  │  POSTGRES: control-plane schema · data-plane schema · ledger  │
  │  (partitioned, append-only by grant) · task table (the queue) │
  │  · rate_limits · tenant registry · entity store · personal-   │
  │  data index · erasure index    OBJECT STORE: payloads, model  │
  │  I/O, uploads (content-addressed, versioned bucket, PITR)     │
  └──────────────────────────────────────────────────────────────┘
```

**Execution model.** The **orchestrator** is a single leader (a `pg_try_advisory_lock` held for its lifetime; a second instance idles) that wakes on `LISTEN/NOTIFY` or a tick and, per runnable goal, computes what is missing — retrievals without an extraction, mentions without a resolution, deficits in the worklist, rungs whose budget gate is open — inserts the corresponding tasks, and moves goal state only by compare-and-set (`UPDATE goals SET status=$new WHERE id=$id AND status=$expected`). It never claims tasks and never runs domain code. **Workers** claim tasks directly (`SELECT … WHERE state='pending' AND available_at<=now() ORDER BY priority, available_at FOR UPDATE SKIP LOCKED LIMIT 1`), hold a heartbeat-extended lease, and apply results in a lease-checked transaction. Combine, verify, signal detection and team-map projection are tasks too, so a bug in one stalls one goal, not the system. Liveness is a `heartbeats(process_id, kind, seen_at)` table.

**One run of the canonical goal, end to end:** the seller writes a brief and uploads material → the scout produces a `GoalSpec` draft with every slot marked stated/inferred/unknown and asks only the questions whose answers change the plan → the planner proposes a ladder from both registry layers, seeded from the seller's list where one exists, with yield and cost estimates; the seller edits and approves, which authorises the budget → the orchestrator opens a run and inserts rung-A tasks: list ingestion and register enumeration build the company universe; every fetch records a Retrieval; payloads are stored; extractors emit company observations; resolution collapses them into orgnr-keyed Companies; exclusions and `TenantAccountRelation`s are applied → **companies flow individually** into rung B: website, press and filing fetches find people; person observations pass the personal-field gate and the grounding check; resolution links People to Roles with dates; the moment a Role resolves and the company is otherwise qualifying, a profile-confirm task is queued (rate-limited across all workers) → rung C per company: event fetches become Signals, the competitor footprint and team map are computed → combine and verify compute per-field values, confidence and status; targeted verify fetches for critical single-group fields → the evaluator classifies every candidate Lead and checks the criteria on ticks → not satisfied: the orchestrator advances the worklist or raises a checkpoint → satisfied or unattainable: delivery re-checks only roles not confirmed within this run, materialises evidence through the licence and personal-data gates, builds the Leads and the gap report, opens the Pipeline → the seller marks outcomes and asks analytics questions; each mark is an Outcome that writes back to the seller model and to hypothesis support. Every step appended events to the ledger — identifiers and hashes only.

---

## 3. Core data model

Logical schemas: field lists and invariants, not DDL. Everything carries `created_at` and, where tenant-scoped, `tenant_id`; immutable objects have no `updated_at`.

### 3.1 The seller and their material

**SellerModel** — per tenant seller, persistent, versioned per field.
`seller_id · tenant_id · fields { offer, target, persona, signals[], competitors[], exclusions[], material_refs[], preferred_sources[], definition_of_done_defaults } · per field: value · status (stated | inferred | unknown) · provenance (interview answer id | list import | connected-tool import [Phase 2] | outcome learning, with date) · version`
*Invariants:* an `inferred` field is never silently upgraded to `stated`; only a seller's answer does that. The seller can read, correct and delete any field.

**Hypothesis** — a seller's stated opinion as a testable predicate.
`hypothesis_id · seller_id · text_as_stated · predicate { dimension, operator, value } · expected_direction (higher | lower) on measure (reply_rate | meeting_rate) · status (stated | supported | unsupported | insufficient_data) · support { n, observed, updated_at } · computation_version`
Planners may use a hypothesis to *order* rungs and weight signals; never to exclude.

**SellerList** — uploaded material. `list_id · seller_id · kind (customers | lost_deals | targets | other) · file_ref (object store, upload retention class) · row_count · ingest_state · basis (processor: seller's lawful basis, recorded) · created_at`
**SellerListRow** — `list_id · row_no · raw (jsonb) · company_resolution { company_id | ambiguous candidates | unresolved } · person_resolution { person_id, role_id | none } · relation (from list kind)`
Rows may contain people (name, title, company, work email). Person fields from a list are `PersonalField`s with `lawful_basis_ref = seller_basis:<list_id>`, tenant-isolated, never used for lookalike features or shared learning, and included in erasure. `list.ingest` hardening: size caps, streaming CSV/XLSX parsing (no zip bombs), encoding sniffing, formula-injection prefixing on any re-export, and a review queue for ambiguous rows (§4.3).

**TenantAccountRelation** — `tenant_id · company_id · relation (prospect | customer | lost | partner | excluded) · since · source (list_id | manual | outcome)` — written by ingestion and by won/lost outcomes; read by exclusions, lookalike seeding and (later) account-watch goals.

**InterviewQuestion** — `goal_id · spec_version · slot · question · proposed_default · why_it_matters · answer | open · answered_at`

**Settings** — per tenant feature flags and limits: `exploration_enabled · profile_confirm_enabled · render_cap_per_goal · budget_defaults · analytics_min_n`.

### 3.2 Control-plane objects

**Goal** — `id · tenant_id · seller_id · template (find_leads — the only value accepted in AP1) · raw_brief · status (§5) · active_spec_version · active_plan_version`

**GoalSpec** — immutable per version. `goal_id · version · seller_model_snapshot · universe { jurisdiction="SE", legal_forms (legal persons only), sector descriptors + SNI codes + version, size band, situation criteria } · persona { role descriptors, title vocabulary SV/EN, seniority band } · competitors[] · criteria[] · signals_requested[] · exclusions { company ids, list refs } · seed_mode (follow_list | propose | both) · target_count N · thresholds { confidence_min_company_fit, confidence_min_role, freshness_role, freshness_company } · evidence_policy · personal_data_scope · budget_ceiling · deadline · questions[]`

**Criterion** — `field · operator · value · kind (hard | soft) · critical · evidence_required · freshness · as_of · applies_to (company | person | lead)`. *Invariant:* untestable criteria fail compilation.

**SourceDescriptor (shared layer)** — versioned config in the repo, validated at boot, credentials by reference.
`source_id · name · publisher · jurisdiction · kind (data | reference | search | manual | connected) · scope (single | domain_class) · access { method (api | bulk_file | html | html_rendered | manual_upload | connected_oauth), endpoint_pattern, auth_ref, rate_limit, politeness_delay } · provides[] { entity_kind, field, expected_quality, expected_coverage, independence_group_override } · cost_model · licence { retainable, redistributable, excerpt_for_evidence, attribution_required, terms_url, reviewed_on } · personal_data { holds_personal_data, public_basis (published_by_employer | self_published_professional | press | register | none), allowed_person_fields[], retention_class, terms_permit_read (bool, reviewed_on), role (discover | confirm) } · independence_group · freshness · extractor_id · status`
A professional network is admitted only as a public-page source with `role: confirm`, `terms_permit_read` reviewed and dated — read page by page for people already found elsewhere, never as a bulk crawl, never through any Phiuto login, never for discovery in AP1 — or (Phase 2) as `kind: connected`. Profile hosts are on the fetch gateway's deny-list for every task kind except `read_profile`.

**TenantSource (tenant layer)** — immutable versions in a table. `tenant_source_id · version · tenant_id · created_by · descriptor (same shape as above, restricted: kind ∈ {data, manual}, no credentials) · checks { robots_ok, terms_lookup, licence_flags (conservative defaults), personal_data_class (sample-based, via seam 2 on a bounded sample), fetched_at } · state (pending_checks | active | blocked(reason)) · supersedes`
Precedence: a tenant source naming a domain already covered by a shared `domain_class` descriptor inherits the shared licence stance and adds only its `provides` and priority. Tenant sources and anything found through them never enter shared memory.

**Capability ↔ task ↔ source map** (the registry's index. This table is the **implemented** vocabulary — what AP1 binds to a task kind and a source. The **design** catalogue, including capabilities not yet bound here, is `14` §3; `14` §12 lists the gap. `13` §4 points here for what is built.):

| Capability | Task kind | Backing |
|---|---|---|
| `register.enumerate`, `register.lookup` | `fetch` | shared register source |
| `list.ingest` | `list_ingest` | SellerList |
| `lookalike.expand` | `lookalike` | entity store + register |
| `web.search(provider)` | `fetch` | shared search sources incl. LLM-provider search (fetch leads only) |
| `web.fetch(rendered?)` | `fetch` | fetch gateway; browser service when rendered |
| `page.find_people` | `find_people` | domain_class websites |
| `profile.confirm(source)` | `read_profile` | one reviewed `role: confirm` source |
| `jobs.search`, `news.search` | `signal_fetch` | shared sources |
| `doc.extract(schema)` | `extract` | extractor registry |
| `entity.resolve_company`, `entity.resolve_person` | `resolve`, `adjudicate` | entity store |
| `signal.detect(type)`, team map, combine, verify | `compute` | pure code, versioned |
| `verify.corroborate(field)` | `verify_fetch` | shared sources, other independence group |
| exploration | `explore` | seam 7, read-only tools |
| `analytics.query` | request path (not a task) | analytics executor |

**Plan** — `goal_id · version · seed_mode · rungs[] Strategy · estimated { cost, duration, qualifying_leads, company_only } · approval { approved_by, approved_at, authorised_budget } · supersedes · origin (proposed | seller_edit | replan | checkpoint_delta)`

**Strategy** (one rung) — `strategy_id · purpose (seed | find_people | confirm_roles | signals | verify | explore) · source_refs[] (shared ids or tenant_source versions) · target_fields[] · expected { yield, cost, duration } · gate (budget projection; checkpoint flag) · crosses_checkpoint · excluded_by_user`
**Rungs are budget and checkpoint gates, not barriers**: a company that clears rung B's criteria enters rung C immediately; the rung "starts" when its budget projection passes. Strategy family for loop detection: `(purpose, source_ref, target_field)`.

**Run** — one per approved plan version. `run_id · goal_id · plan_version · opened_at · closed_at · pinned { registry_git_sha, tenant_source_version_ids[], overlay_snapshot_id, reference_versions, computation_versions, model_config_version } · totals`
Dispatch reads the *live* health overlay; the pin exists for replay only.

**Task** — the unit of schedulable work; the task table is the queue.
`task_id (idempotency key = hash(run_id, kind, source_ref, params, epoch)) · run_id · goal_id · tenant_id · strategy_id · kind (fetch | list_ingest | lookalike | find_people | read_profile | signal_fetch | extract | resolve | adjudicate | compute | verify_fetch | explore | recheck | manual_upload | deliver) · params · priority · state (§5) · attempts · max_attempts · available_at · lease { worker_id, expires_at } · cost { estimated, actual } · failure`
Indexes: partial on `(priority, available_at) WHERE state='pending'`; `(run_id, state)`; unique on the idempotency key.

**TaskAttempt** — `task_id · attempt · worker_id · started_at · finished_at · outcome · cost_actual · error_ref` — written **unconditionally** on every attempt, even when the task-level apply is rejected by a lease check; this is what makes "cost per goal" true.

**BudgetAccount** — one per goal, created with the goal, with a pre-approval allowance for the interview. `goal_id · ceiling · reserved · spent · currency`. Reservation is **per rung** (the projection) for free-cost attempts and **per attempt** only for `cost_model ≠ free` (paid APIs, model calls, rendered fetches). Lock order everywhere: task → budget. Run close releases reservations of pending/cancelled tasks.

**RateLimit** — `key (domain | source_id) · next_allowed_at · interval · retry_after_until` — the cross-process token bucket (§4.3). **RobotsCache** — `domain · rules · fetched_at · ttl`.

**RunEvent** — the ledger. Append-only by grant; partitioned by month; `seq bigserial`; indexed `(goal_id, seq)`.
`seq · goal_id · run_id (nullable) · tenant_id · at · actor · type · payload (ids, hashes, counts only)`
Closed enum: `goal_state_changed · spec_compiled · interview_question_raised · interview_answered · seller_model_updated · list_ingested · plan_proposed · plan_edited_by_seller · plan_approved · budget_authorised · checkpoint_raised · checkpoint_answered · rung_gate_opened · task_inserted · task_attempt_finished · task_succeeded · task_failed · task_cancelled · task_resurrected · retrieval_recorded · observations_written {retrieval_id, count, gated_count} · observation_reused · entity_resolved · entity_unresolved · signals_detected {company_id, count} · field_values_computed {entity_ref, count} · verification_completed · model_called {seam, template_version, inputs_hash, output_hash, io_blob_ref, tokens, cost, post_check} · budget_reserved · budget_spent · budget_released · evaluation_issued · verdict_issued · manual_intervention · lead_materialised · delivery_produced · pipeline_opened · draft_proposed · draft_approved · outcome_recorded · hypothesis_updated · analytics_query_compiled · retention_swept · redaction_applied · erasure_applied · internal_error` — plus Phase 1: `lead_stage_changed · note_added · recheck_scheduled · recheck_completed`; Phase 2: `consent_recorded`.
Budget events are emitted only for non-free reservations. **No event carries a value, a name, a title, or model text.**

### 3.3 Data-plane objects

**Retrieval** — `retrieval_id · task_id · attempt · source_ref (and domain) · request { url, params } · fetched_at · outcome (ok | http_error | timeout | robots_refused | licence_refused | terms_refused | gateway_refused | render_cap_reached) · payload_hash · licence_at_fetch`

**Payload** — content-addressed. `payload_hash · media_type · size · blob_ref · personal_data_class (none | may_contain | person_page) · retention_class · first_seen_at`. Deduplicated globally; tenant-supplied material and `person_page` payloads are stored under tenant-prefixed keys and are never deduplicated across tenants. Reference-counted from Retrievals (columns now; sweep in Slice 5).

**ModelIO** — `io_ref (content-addressed) · seam · template_version · inputs_hash · output_hash · retention_class (inherits the strictest input payload's class) · blob_ref` — the model call's inputs and validated output, in the object store, not the ledger. Erasure and the sweep tombstone these blobs; replay degrades to structural afterwards.

**Observation** — one claim from one payload. `observation_id · payload_hash · retrieval_id (originating) · source_ref · entity_kind (company | person | event) · kind (assertion | absence) · subject_hint · field · value_raw · value_norm · validity · asserted_at · extractor { id, version, method (deterministic | llm), io_ref } · grounded (bool: value_raw is a substring of the payload's visible text) · personal + lawful_basis_ref + retention_class · valid + validation_errors`
**Extraction is keyed by `(payload_hash, extractor_id, extractor_version)`**: a later retrieval of an identical payload reuses the observations (`observation_reused`), subject to the licence and freshness check (§6.3) and to the tenant rule (tenant-source payloads are tenant-keyed). *Gate:* person observations are written only if `field` is on the allowlist ∧ in `personal_data_scope` ∧ in the source's `allowed_person_fields`, the subject is not in the erasure index, and `grounded` is true. Anything else is dropped and counted.

**Company** — shared (`tenant_id NULL`). `company_id · orgnr (unique) · canonical_name · secondary_names[] · aliases[] · registry_status + as_of · sector { SNI codes + version } · size_band + as_of · registered_municipality · website (with acceptance evidence: orgnr or VAT on the site) · in_scope_flags { … }`

**Person** — tenant-scoped. `person_id · tenant_id · display_name · name_variants[] · public_profile_refs[] · origin (found | seller_list) · erasure_state · retention_due (derived)`

**Role** — `role_id · tenant_id · person_id · company_id · title_raw · title_norm · function · seniority · valid_from · valid_to | null · status (current | ended | unknown) · supporting_observation_ids[] · confidence · last_confirmed_at · last_confirmed_run_id`
*Invariant:* never `current` without an observation dated within `freshness_role`.

**Mention / ResolutionDecision** — as before, with `resolution_key = (payload_hash, ladder_version)` so resolution of an identical payload is reused; `method` adds `list_row_match`.

**Signal** — per Company, per goal. `signal_id · goal_id · company_id · type (hiring_relevant_role | regulatory_obligation | funding | leadership_change | expansion | product_launch | news_mention | competitor_footprint) · strength · evidence_observation_ids[] · detected_at · valid_until · computation_version`

**CandidateValue** — combine's output. `goal_id · entity_ref · field · period · value · supporting[] · contradicting[] · reason_if_missing`
**FieldValue** — verification's output, the only one the evaluator reads. Goal-scoped, versioned, append-only. `… · status (complete | missing | uncertain | contradictory | unverified) · confidence · licence_taint · computation_version`

**Lead** — `lead_id · goal_id · company_id · origin (seller_list | lookalike | register) · primary_role_id (nullable) · team_map[] · signals[] · competitor_view[] · why_this_lead[] · opener_draft · field_value_refs[] · status (qualifying | company_only | disqualified | undecidable) · confidence_summary · gaps[]`

**Evaluation**, **Deliverable**, **AuditRecord** — as before; `Deliverable.personal_data_notice` lists sources and bases per lead including `seller_basis` rows.

### 3.4 Pipeline and analytics objects

**Pipeline**, **Outcome** (contacted | skipped | replied | meeting | opportunity | won | lost), **Draft** (opener now; follow_up Phase 1; no `sent` state), **LeadState / Note / Recheck** (Phase 1) — as before. A `won` or `lost` outcome writes `TenantAccountRelation`.

**AnalyticQuery** — the analytics compiler's typed output. `query_id · seller_id · question_text · dimensions[] (from the fixed vocabulary: sector, size_band, function, seniority, signal_type, origin, competitor_footprint, hypothesis_id) · measures[] (leads, contacted, replied, meetings, opportunities, won, lost, cost) · filters[] (bound values only) · min_n · compiled_explanation (plain words) · version`
**SavedView** — `view_id · seller_id · query_id · name · pinned`
The executor injects `tenant_id`/`seller_id` in code; the query object cannot express a tenant; all values are bound parameters; there is no free SQL anywhere in the path.

---

## 4. The pipeline, stage by stage

### 4.1 Understand — the scout

**Contract:** `raw_brief` + `SellerModel` + material → `GoalSpec` versions + questions + seller-model updates.

Template-assisted: slots offer, target, persona, signals, competitors, exclusions, **material**, **preferred sources**, **opinions**, N. Steps: parse (seam 1) → formalise (deterministic: SNI, bilingual title table, signal types, footprint targets, hypotheses as predicates) → detect ambiguity (checklist per slot; ask only when the answer changes the plan) → state the testable and identifiable sub-universe (from registry metadata and E2's rates) → write back (answers → `stated`; accepted defaults → `inferred`). Uploaded lists trigger `list_ingest` immediately so the interview can say "we resolved 37 of 40 companies; 3 need your help." Failure modes: template mismatch → structured rejection; parse invalid → retry once, then a form; recruiting-shaped persona → refused.

### 4.2 Plan — the ladder, editable, per-company flow

**Contract:** approved `GoalSpec` + both registry layers → `Plan`; seller edits → new versions.

Static planning in AP1. Rungs by purpose — **A (seed)**: `list_ingest` and/or `register.enumerate`, exclusions, `lookalike.expand` from customers when `seed_mode ∈ {follow_list, both}`; **B (find_people + confirm_roles)**: websites, press, filings; profile confirmation queued per Role as soon as it resolves and the company is otherwise qualifying; **C (signals)**; **D (verify)**; **explore** rung only when both layers leave a deficit and `exploration_enabled`; later rungs flagged `crosses_checkpoint` (connected Phase 2, paid Phase 3). **Companies flow through B→C→D individually**; rung gates govern budget projection and checkpoints, not ordering. The plan states seed mode, marks tenant elements, quotes E2's identifiable rate, the render cap, and the personal-data classes to be collected on what basis. Seller edits (remove/add/reorder sources, add a list, cap budget or time) produce plan versions; approval freezes one and emits `budget_authorised`.

### 4.3 Execute — acquisition through the fetch gateway

**Contract:** `Strategy` → `Task`s → `Retrieval`s + `Payload`s.

**Fetch gateway — every outbound request from every connector, including the browser service, the exploration loop and `list.ingest` URL columns, goes through it:**
- http(s) only; resolve DNS first and reject loopback, link-local, private, ULA and cloud-metadata ranges; re-validate on **every** redirect hop; response size and time caps; content-type allowlist.
- Deny-list: profile hosts for every task kind except `read_profile`; internal hosts; anything on the terms-blocked list.
- **Shared rate limiting**: before a fetch, reserve a slot — `UPDATE rate_limits SET next_allowed_at = GREATEST(now(), next_allowed_at) + interval WHERE key=$1 RETURNING next_allowed_at` — and sleep until it; key = domain for `domain_class`, `source_id` for single-host sources; `Retry-After` bumps the row. Robots rules from `RobotsCache` (TTL), per domain, honoured at dispatch.
- The **browser service** runs in its own container and network namespace whose only egress is the gateway's proxy; pool size ≥16, per-fetch timeout, memory recycling; a per-goal **render cap** (Settings) and a rule: render only when the plain fetch shows SPA markers and no people links. Render share is a metric.

Task shapes: `fetch` (seed/search/signal), `list_ingest` (streaming parse → rows → company resolution → person rows through the personal-field gate under the seller's basis → review queue for ambiguous rows), `lookalike` (deterministic: same SNI family, size band, region, signal profile of the customer set; explainable per candidate), `discover_website` (accept only on orgnr/VAT evidence; register-provided URLs skip this when the register supplies them), `find_people`, `read_profile` (only for a Role from an employer/filing/press source, only on a `role: confirm` source, only when `profile_confirm_enabled`, subject not erased), `signal_fetch`, `verify_fetch`, `explore` (§9), `recheck` (Phase 1), `manual_upload`, `deliver`.

Connector rules: every attempt writes a Retrieval; connectors never write domain state; costs reserved before dispatch for non-free attempts and reconciled per attempt including failures (§8).

### 4.4 Extract — grounded, gated, keyed by payload

**Contract:** `Payload` → `Observation[]` keyed by `(payload_hash, extractor_id, extractor_version)`.

Order of operations per payload: (1) **pre-processing** (versioned): visible-text extraction, main-content trimming, hard token cap, structured-data harvest (schema.org/Person, headings, mailto/tel stripped); (2) **deterministic extractors first** (API JSON, registers, structured markup, known site classes); (3) **LLM extraction (seam 2)** only for payloads the heuristic flags as people/press pages and only on the trimmed text; schema-validated, one retry, then `extraction_failed`; (4) **grounding check**: every `value_raw` must be a verbatim substring of the visible text, titles must normalise through the versioned title table or the observation is `uncertain`, dates must parse — this is the prompt-injection defence, and it applies equally to `kind: search` results and exploration finds; (5) **personal-field gate**: allowlist ∧ goal scope ∧ source `allowed_person_fields`, erasure-index check, blocklist as a negative schema after the model; gated fields counted by name, never logged by value; (6) absence observations for pages that name no one in the function.

### 4.5 Normalise

Versioned pure functions over pinned reference data: orgnr checksum and personnummer rejection; legal forms; company and person name normalisation (never "corrected"); the bilingual **title → function → seniority table** with a curation UI (it is the most-edited asset); ISO dates; SNI vintage translation. Similarity uses `pg_trgm`; no embeddings in the ladder.

### 4.6 Resolve — companies and people

**Companies:** exact id → id scan → registry lookup (incl. secondary names) → `pg_trgm` fuzzy scoring → LLM adjudication (seam 3) → `ambiguous` kept. Resolution of an identical payload is reused by `resolution_key`.

**People**, resolving to `(person, role)`: (1) employer-page match; (2) press/filing match; (3) `list_row_match` — a seller-list person row matched to a Company and, if evidence permits, to a public Role (the list row alone yields a Role with `status: unknown` and `origin: seller_list`); (4) **profile confirm** — corroborates and dates an existing Role; a profile observation with no Role to attach to is discarded and counted; (5) fuzzy scoring; (6) LLM adjudication (seam 3), hard-evidence vetoes; still ambiguous → `ambiguous`.
*Invariants:* no person→company link without a dated observation (a seller-list row counts as dated on upload, under the seller's basis); homonyms stay distinct; stale roles go `unknown`.

### 4.7 Signals and context

Deterministic signal rules per type over dated event observations, per Company; AP1 implements `hiring_relevant_role`, `regulatory_obligation`, `news_mention`, `competitor_footprint`. Team map as a projection with the deterministic relation table (decision_maker | influencer | blocker | sponsor). Competitor angle (seam 4) and opener (seam 5): evidence-bound, post-checked, proposals only.

### 4.8 Combine and verify

Combine emits `CandidateValue`s (survivorship per `(entity_ref, field, period)`, contradictions kept). Verification — a `compute` task and the sole writer of `FieldValue` — first emits capped `verify_fetch` tasks for critical single-group fields, then computes confidence with the v0 formula (base by strongest group — illustrative priors: register 0.90, employer page 0.75, press 0.70, self-published profile 0.65, seller list 0.60, directory 0.50; independence bonus 0.10 per distinct group, cap 0.20; freshness: undated or stale roles are `unknown`, not scored; LLM-only support −0.10; cross-group same-period contradiction −0.20; clamp to 0.99) and assigns status. Calibration from pooled audits (§10) bumps `computation_version`.

### 4.9 Evaluate

Per lead candidate → `qualifying | company_only | disqualified | undecidable`; aggregates; denominators (company universe, testable subset, person-identifiable subset from E2); verdict ∈ {`satisfied`, `not_yet`, `unattainable_within_constraints`} with enumerated causes. Runs on ticks and on rung-gate events.

### 4.10 Re-plan

Same-rung completion → ladder advance → targeted micro-strategy (auto-approved within the envelope) → checkpoint (goal parks; approved → new plan version and run; declined → strategies excluded, honest delivery) → give up honestly. Guardrails: budget ceiling, wall-clock ceiling, diminishing returns on qualified leads per unit cost, loop detection by strategy family + failure reason.

### 4.11 Deliver

1. **Role re-check only where needed:** for `qualifying` leads whose `last_confirmed_run_id ≠ this run`, one cheap confirmation fetch (rate-limited); a role that no longer confirms flips the lead to `unverified` on the person field.
2. Materialise Leads pinned to FieldValue and Signal versions, with `origin`, why-this-lead, team map, competitor view, opener draft, confidence summary, gaps.
3. Evidence excerpts through the licence gate and the personal-data gate.
4. Structured gap report with reason codes (`… · person_not_publicly_identifiable · terms_blocked · render_cap_reached · not_attempted_budget · not_attempted_checkpoint_declined · excluded_by_seller_edit`), denominators, spend, the priced next step.
5. Licence gate per cell and per derivation (`licence_taint`).
6. Open the Pipeline; export sheet/JSON with personal fields tagged by basis and retention. **No human is in the delivery path**; audits are off-path programme QA (§10).

### 4.12 Follow-up, learn, analytics

- **AP1:** `Outcome` rows; hypothesis support recomputed on each outcome (`hypothesis_updated`); the analytics path: question → compiler (seam 6) → `AnalyticQuery` validated against the vocabulary → executor (tenant filter injected in code, bound parameters, `min_n` rule → "insufficient data") → table/chart with the compiled explanation in plain words; `SavedView`s re-run on new outcomes. Questions outside the vocabulary are refused with the nearest expressible alternative.
- **Phase 1:** stages, notes, follow-up drafts, rechecks, "what's working" as default saved views, seller-model inference proposing `inferred` fields.
- **Nothing sends.**

---

## 5. State machines

**Goal lifecycle** — `draft → interviewing → compiled → plan_proposed → running → {delivering → delivered → pipeline_open} | awaiting_user | cancelled`. Every transition is a compare-and-set on the expected prior status and emits `goal_state_changed`; evaluation is an activity within `running`; `awaiting_user` is parked; `pipeline_open` accrues post-delivery events.

**Task lifecycle:**
```
pending ──claim (SKIP LOCKED; lease_expires_at = now()+3×heartbeat)──▶ running
running ──heartbeat──▶ running (lease extended)
running ──apply (txn: lease valid → write results, state=succeeded)──▶ succeeded
running ──apply rejected (lease invalid) ──▶ TaskAttempt still recorded with cost; task state untouched
running ──failed (retryable)──▶ pending with available_at = now()+backoff(attempts)   [attempts < max]
running ──failed (permanent)──▶ failed_permanent → FailureRecord
lease expired ──▶ pending (worker presumed dead; late apply fails the lease check)
pending | running ──cancel (run drain / goal cancel)──▶ cancelled (reservation released)
failed_permanent ──resurrect (orchestrator only; new task with epoch+1; condition verifiably changed)──▶ pending
```

**Task generation (orchestrator, derived from state):** goal in `running` with an open rung gate → seed/find_people/signal tasks per company from the worklist; Retrieval `ok` without an extraction for its `(payload_hash, extractor)` → `extract` (or reuse); observations without resolution → `resolve`; ambiguous band → `adjudicate`; Role resolved + company qualifying + `profile_confirm_enabled` → `read_profile`; resolved company with new observations → `compute` (combine/verify/signals/team map); critical single-group field → `verify_fetch` (verifier); deficit with no untried source, `exploration_enabled` → `explore`; verdict → `deliver`; Phase 1 recheck triggers → `recheck`. `LISTEN/NOTIFY` on task and retrieval inserts wakes the loop; a tick (seconds) is the fallback.

**Fixture mode vs replay.** *Fixture mode* (AP1, from M0): a cassette layer at the HTTP-client boundary and a model gateway that answers from canned outputs keyed by `inputs_hash`; a first-class connector mode used by CI's golden run and by local dev. *Ledger replay* (post-demo): re-execution from stored retrievals, `ModelIO` blobs, resolution events and pinned versions; degrades to structural after tombstoning.

---

## 6. Storage, security and compliance

| Store | Requirement | AP1 shape |
|---|---|---|
| **Domain store** | Postgres; control-plane and data-plane schemas; RLS on tenant-scoped tables; `pg_trgm` | One instance; WAL archiving with point-in-time recovery |
| **Ledger** | Append-only by grant; partitioned by month; `(goal_id, seq)` | Same instance |
| **Task table, rate_limits, robots cache, heartbeats** | Hot, small, indexed | Same instance |
| **Object store** | Content-addressed; versioned bucket, no deletes except the sweep and erasure; tenant-prefixed keys for tenant material and person pages | EU provider |
| **Registry** | Shared layer: versioned config in repo (git sha pinned per run); tenant layer: immutable versions in tables; health overlay table | — |
| **Personal-data index + erasure index** | Every location of a person's values; hashed identities of erased people | Same instance; pepper in the secrets store |

**Backups and restore:** PITR for Postgres; bucket versioning; a restore drill in M5 that restores both and runs the golden run against them.

### 6.1 Tenancy and isolation

Row-level security on every tenant-scoped table (`tenant_id = current_setting('app.tenant_id')`), set with `SET LOCAL` at the start of every request and every task transaction (the task carries `tenant_id`). Shared tables (`Company`, shared observations and field values from shared sources, registry, rate limits) have `tenant_id NULL`; person-bearing tables have `tenant_id NOT NULL` by constraint. A `BYPASSRLS` role is used only by the orchestrator's state derivation, the sweep and erasure. The analytics executor and every API handler run under RLS *and* inject the tenant filter in code. The golden run executes under two tenants with a zero-cross-read assertion.

### 6.2 Egress, inputs and secrets

The fetch gateway (§4.3) is the only network path for connectors, the browser service and the exploration loop. Uploads are size-capped, streamed, sniffed, and never executed. Secrets by reference from the environment/secret store; tenant sources cannot carry credentials in AP1. Model calls and their I/O are logged as `ModelIO` blobs with the input's retention class.

### 6.3 Licence enforcement

As before: reuse only where `retainable` and freshness permit (`observation_reused`); the retention sweep deletes payload blobs by reference count and tombstones observation values; derived-data `licence_taint` flows to FieldValues, Leads and exports; restrictive admission for shared company sources. Tenant sources inherit shared stances where domains overlap and default conservative otherwise.

### 6.4 Personal data — designed in

1. **Allowlist and blocklist at extraction**, negative schema after every extractor; **grounding** required.
2. **Lawful basis per observation** — public professional data: legitimate interest under the E6 assessment (`lawful_basis_ref` → assessment version); seller-supplied person rows: `seller_basis:<list_id>`, Phiuto as processor under a processor agreement signed at onboarding; the E6 assessment covers both flows.
3. **Sources**: public professional pages within terms; profiles confirm only; nothing from behind Phiuto's own logins; seller accounts only as consented connections (Phase 2).
4. **Model providers as processors**: non-EU endpoints are permitted under a data-processing agreement with standard contractual clauses (decision 2026-09-08, `13` §2); the processor list, per-seam endpoint and DPA reference are recorded in `model_config_version`; every model call's I/O carries the input's retention class and is erasable. Revisit if a customer's legal function requires EU-only.
5. **Retention classes** — `person_page` payloads and their `ModelIO`: days; person observations, roles, seller-list person rows: months per class; company data: long. One sweep; `retention_due` derived.
6. **Erasure as one primitive** — tombstone every value in the personal-data index (observations, roles, leads, drafts, list rows, exports, `ModelIO` blobs, `person_page` payloads; `may_contain` team-page payloads rely on their short retention class, documented in E6); add a peppered hash of (normaliser-version-pinned name, orgnr) to the erasure index; block at dispatch (`read_profile`) **and at the extraction gate** (a team page is fetched before we know who is on it); emit `erasure_applied`. Normaliser bump → re-hash the index. Target: one working day, verifiable from the ledger.
7. **Transparency** — hook: `personal_data_notice` per lead.
8. **Cross-tenant isolation** — all person data tenant-scoped; shared memory holds company and source facts only; absence observations are shared only when they come from shared sources.
9. **Recruiting-shaped goals refused** at compilation.

### 6.5 What is shared, what is isolated

| Data | Scope |
|---|---|
| Shared registry, source health, absence observations from shared sources | Shared |
| Companies, company observations and field values from shared sources | Shared (subject to licence) |
| Tenant sources, seller lists, anything found through them | Tenant-isolated |
| People, Roles, person observations and field values | Tenant-isolated (shared *resolution links* are §13.2 item 3 — legal answer first) |
| Seller models, hypotheses, drafts, outcomes, analytics queries and views, exports | Tenant-isolated; never in cross-tenant aggregates at person level |
| Strategy outcomes (source yield per company type) | Shared, company-level only |
| **Erasure index** | Shared, peppered hashes only, no values, no tenant attribution |

---

## 7. Execution model (summary; detail in §2 and §5)

Single-leader orchestrator (advisory lock), state-derived task insertion, compare-and-set goal transitions, `LISTEN/NOTIFY` wake with a tick fallback; N workers claiming with `SKIP LOCKED`, heartbeat-extended leases, lease-checked apply, unconditional `TaskAttempt` records; cross-process rate limiting and robots in tables; the browser service as a separate container; `api` serves the web app and the analytics path and streams progress from the ledger over SSE. Restart of any process is safe by construction; a stale leader is detected by heartbeat and the lock's session ending.

---

## 8. Budget and metering

Rung-level reservation from the projection for free-cost work; per-attempt reservation only for `cost_model ≠ free` (paid APIs, model calls at per-seam token ceilings, rendered fetches at the render cost model); reconciliation per attempt via `TaskAttempt` even when the task-level apply is rejected; lock order task → budget; run close releases pending/cancelled reservations; ceiling moves only via `budget_authorised`. Provider throughput (tokens per minute) is a first-class limit: the model gateway keeps a per-provider `RateLimit` row and the plan's duration estimate uses it.

---

## 9. LLM integration seams

Seven in AP1, all logged as `model_called` + `ModelIO`, with a defined fallback and a deterministic post-check; prompt templates versioned; all fetched text treated as untrusted.

| # | Seam | Shape | Built in | Fallback | Post-check |
|---|---|---|---|---|---|
| 1 | Brief → slots + questions | single-shot | M2 | structured form | slots formalise; questions carry `why_it_matters` |
| 2 | Unstructured extraction (incl. tenant-source sample classification) | single-shot | M2 | `extraction_failed` | schema; **grounding**; dated fields dated; allowlist after the model |
| 3 | Resolution adjudication | single-shot | M3 | `ambiguous` kept | hard-evidence veto |
| 4 | Competitor angle | single-shot | M4 | evidence only | every claim cites a signal |
| 5 | Opener draft | single-shot | M4 | why-this-lead only | every sentence traces to evidence; allowlist |
| 6 | Analytics question → `AnalyticQuery` | structured compiler | M4 | templated questions | validates against the vocabulary; bound values; tenant not expressible |
| 7 | Exploration loop | bounded tool loop | M4 | none (rung skipped) | tool surface = `web.search`, `web.fetch` via gateway, `registry.lookup`; loop-enforced caps on calls/tokens/seconds/euros; typed outputs only (`FetchLead`, `CandidateSource`, `ProposedCapability`); no code execution; profile hosts denied; every find re-enters the normal path |

Models are barred from: confidence scores, budgets, stopping, editing values, marking anything verified, deciding what personal data to keep, creating a Role from a profile, writing domain state, and sending anything.

---

## 10. Observability and metrics

**Seller-facing and canonical metrics** (`06`) are ledger queries as before, with `Lead.origin` as a dimension. **Operational telemetry** is *not* the ledger: OpenTelemetry/Prometheus counters and structured logs keyed by `goal_id/run_id/task_id` for queue depth, claim latency, lease expiries, attempts by outcome, provider 429s and tokens/minute, gateway refusals, render share and browser-pool saturation, process heartbeats. Four alerts from day one: unclaimed pending tasks > X min; lease expiries/min above threshold; orchestrator heartbeat missing; provider error rate.

**Accuracy, honestly:** audits are **off the delivery path**. Pooled `AuditRecord`s across deliveries govern the ≥95% bar and the calibration loop; a per-delivery sample is drawn for QA after delivery. Audit tooling (cell, evidence, fresh independent lookup) is part of the MVP.

---

## 11. Failure taxonomy

As before, plus: `gateway_refused` (SSRF/deny-list/size/time — never retried), `render_cap_reached` (gap reason), `provider_throttled` (backoff via the provider `RateLimit` row; usually invisible), and **`internal_error`** (an unhandled exception in any task: recorded as a FailureRecord with `error_ref`, retried (back to `pending` with `available_at`) up to `max_attempts`, then `failed_permanent` and an alert — nothing vanishes). Absence and `person_field_gated` remain non-failures.

---

## 12. Growth path: AP1 → target architecture

As in v1.2, with: **Seller model** gains hypotheses now, connected-tool import in Phase 2; **Registry** already two-layer — shared proposals from exploration go to a review queue, tenant proposals to the seller; **Acquisition** — Phase 2 `kind: connected`, Phase 3 commercial behind the taint gate, distributed queue only when the task table saturates; **Analytics** — compiler and vocabulary exist; scheduling and delivery make it a goal type; **Account watch / customer success** — `TenantAccountRelation`, per-company signals and `Goal.template` are the doors; **Pipeline** — Phase 1 working surface, Phase 2 CRM sync. Service extraction order when forced: browser/fetch → workers → extraction → entity resolution → pipeline API → SIG-as-service.

---

## 13. Decisions, trade-offs, open questions

### 13.1 Decisions made here (additions from the engineering review, 2026-09-08)

| Decision | Chosen for | Cost accepted | Revisit trigger |
|---|---|---|---|
| Workers claim directly; orchestrator derives work from state; single leader by advisory lock | No dropped events, no dispatch bottleneck, safe restarts | Slightly more query logic per tick | Multi-region |
| Heartbeat leases, `available_at`, `cancelled`, unconditional `TaskAttempt` | Honest cost, no leaked reservations, sane backoff | More columns | Never |
| Rung-level reservation for free work; per-attempt for paid | No hot-row serialisation under fan-out | Coarser accounting of free work (it costs nothing) | Paid-source share grows |
| Ledger holds no values; `ModelIO` blobs with retention | R7 holds; replay still possible until tombstoning | Two writes per model call | Never |
| Fetch gateway + browser isolation + shared rate limits | SSRF, bans and envelope | A component to own from M0 | Never |
| Extraction and resolution keyed by payload hash | Second run cheap; E5 measurable | Reuse checks per licence/tenant | Never |
| Companies flow per-company; rungs are gates | Envelope | Harder progress semantics (per-company state) | Never |
| Grounding check on every extracted value | Prompt injection defence that is deterministic | Some true values lost when text is mangled | A better grounding method with the same guarantee |
| RLS + code-level tenant filter | Defence in depth for person data | Per-transaction `SET LOCAL` discipline | Never |
| Fixture mode from M0; ledger replay after the demo | CI and local dev on day one without personal data in git | Two mechanisms | Never |
| Non-EU model endpoints with DPA/SCCs | Model choice, latency, cost | Weaker answer to EU-only buyers | A customer's legal function requires EU-only |
| Seller lists may contain people; Phiuto as processor | Real seller material from day one | Processor agreement, E6 scope, tenant-keyed storage | Never |
| Audits off-path | Unattended runs | Errors reach sellers before audit | Pooled accuracy below bar |
| `pg_trgm`, no embeddings in AP1 | Deterministic, versioned ladder | Weaker fuzzy matching on odd names | A measured resolution gap |
| SSE, not WebSockets | Simplicity | One-way only | A UI need for bidirectional streams |

### 13.2 Open engineering questions

1. **Person-identifiable rate** (E2) — with profiles confirm-only; decides the ladder and Phase 2's urgency.
2. **Register source** — which API, licence for retention, whether it supplies website URLs (≈ €4/goal of search avoided). M0.
3. **Shared person resolution links** — legal answer first.
4. **Title table** — size, curation, who owns it.
5. **Signal priors and decay** — calibrate from outcomes.
6. **Render share and browser pool sizing** — measure in E2 on the demo universe.
7. **Provider TPM tier** — confirm before M3; the envelope depends on it.
8. **Analytics vocabulary v0 and `min_n`.**
9. **Tenant-source check rules** — the concrete tests and conservative defaults.
10. **Exploration budgets** — defaults per rung.
11. **Auth/identity provider** for the web app.
12. **Confidence calibration, coverage denominators, registry entry cost** — carried.

---

## 14. Build order and testing

The rule: **every slice ends in a delivered pipeline**, however small, visible in the UI skeleton the same week.

**Slice 1 — foundations and walking skeleton** (M0–M1): Postgres schemas incl. RLS, ledger (partitioned, grant-enforced), task table with leases/heartbeats/`available_at`, single-leader orchestrator with state-derived insertion, workers with `SKIP LOCKED`, `TaskAttempt`, fetch gateway with SSRF rules and shared rate limits, robots cache, browser service container with render cap, model gateway with fixture mode, registry loader (both layers), register + `list_ingest` connectors, deterministic `find_people`, company and person ladder level 1, Lead table with `origin`, printed gap report, outcome marks, UI skeleton, synthetic fixture corpus + golden run in CI under two tenants.
**Slice 2 — loop and interview** (M2): scout (seam 1) with material/sources/opinions, plan editor with seed mode and tenant sources, tenant-source checks, worklist and per-company flow, budget metering (rung/paid split), press/filings + LLM extraction (seam 2) with grounding, profile confirm on one reviewed source, freshness rule, `lookalike.expand` v0, list review queue.
**Slice 3 — honesty layer** (M3): combine/`CandidateValue`, verify/`FieldValue`, statuses, verdicts incl. `company_only`, checkpoints, structured gap report, evidence gates, conditional role re-check, two signal rules, adjudication (seam 3), erasure primitive v0 (dispatch + extraction gate).
**Slice 4 — context, analytics, exploration** (M4): remaining Phase 0 signals, team map, competitor angle (seam 4), opener (seam 5), analytics compiler (seam 6) + executor + saved views + hypothesis support, exploration loop (seam 7) under its contract with seller-side approval, seller-model learning from outcomes.
**Slice 5 — discipline and demo hardening** (M5): retention sweep + reference counting, `ModelIO` tombstoning, audit tooling and pooled accuracy, calibration plumbing, PITR restore drill, envelope tuning, three clean demo runs. Ledger replay after the demo.

**Testing:** synthetic fixture corpus (fake companies, fake team pages, fake press) for the golden run — **no real personal data in git or CI**; real recorded payloads only in an access-controlled bucket with their retention class, for E-series evaluation. Contract tests per boundary (extractors incl. negative allowlist tests and grounding tests with injected pages; normalisers property-tested; both ladders incl. must-stay-ambiguous and must-discard-profile cases; signal rules; combine/verify arithmetic; analytics compiler against the vocabulary incl. tenant-escape attempts). Invariant tests on the store: budget concurrency, lease races and heartbeat expiry, idempotency, append-only grants, RLS cross-tenant zero-read, erasure completeness incl. `ModelIO` and blocking at both gates, gateway refusal of private ranges and redirect tricks, rate-limit correctness across processes. LLM *quality* is measured by the E-series and audits, not asserted by unit tests.

---

### Changelog

**v1.3 — 2026-09-08.** Engineering review (29 findings) applied. Blockers: ledger no longer carries values — model I/O moved to `ModelIO` blobs with retention (R6); fetch gateway with SSRF/egress rules, deny-list and isolated browser service (§4.3, §6.2); cross-process rate limiting and robots cache in tables; single-leader orchestrator deriving work from state with compare-and-set transitions (no sequence-cursor polling); per-company flow with rungs as gates, profile confirmation on Role resolution, conditional delivery re-check, render cap, deterministic-first extraction with token caps (envelope); synthetic fixtures for CI. Significant: heartbeat leases, `available_at`, `cancelled`, unconditional `TaskAttempt`; rung-level budget reservation for free work; batched ledger events, partitioning, grant-enforced append-only; erasure at the extraction gate, peppered normaliser-pinned hashes, payload and `ModelIO` erasure; RLS design and analytics executor rules; grounding check as prompt-injection defence; seven seams incl. the exploration loop's enforceable contract; fixture mode vs ledger replay; browser service ownership; extraction keyed by payload hash; ops telemetry and alerts; PITR and restore drill; provider TPM as a limit; `CandidateValue`/`FieldValue` split; registry pinning incl. tenant source versions and the capability map; absence sharing from shared sources only; audits off-path; `pg_trgm` instead of pgvector; `list.ingest` hardening; `internal_error`. Data-model additions from `13` v0.2 folded in (`SellerList`/rows incl. people under the seller's basis, `TenantSource`, `TenantAccountRelation`, `Hypothesis`, `AnalyticQuery`, `SavedView`, `Lead.origin`, `Goal.template`, `Settings`). Decisions recorded: non-EU model endpoints with DPA; seller lists may contain people (Phiuto as processor); audits off-path; SSE.

**v1.2 / v1.1 — 2026-09-08.** Coherence passes. **v1.0 — 2026-09-08.** Rewritten for the sales pivot.

---

*Changes to this doc: bump the version, date it, and if a change contradicts `03`, resolve the conflict explicitly — never let both live.*
