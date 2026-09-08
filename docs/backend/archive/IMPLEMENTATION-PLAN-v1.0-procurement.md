# Phiuto backend — implementation plan

**Version 1.0 · 2026-09-08 · for the development team**

This is the whole specification for the Phiuto Python backend. It is standalone: no earlier document is
normative, and a team with no other context can execute it. The marketing site at phiuto.com is live and
already makes the promises this backend has to keep; §1 states them and names the mechanism that enforces
each one.

**How this document was produced.** An architecture was designed from four independent proposals scored by
three judges, then attacked in two adversarial rounds — twelve reviewer lenses, then eight — with every
finding independently verified by three refuters before it was allowed to change the plan. 213 raw findings
became 69 verified ones; 61 were applied. A technical editor then reconciled the sections against each
other. §15 lists what remains genuinely uncertain and what would settle it. Claims that rest on a vendor
fact nobody could verify from the outside are marked, each with the test that settles it in week 1.

**Reading order.** Engineers building the engine: §1, §3, §4, §6. Building sources: §1, §5, §9. Building the
API and product surface: §1, §7, §8. Setting up infrastructure: §10, §11. Planning the work: §13. The
founder: §1, §2, §13, §15.

## Contents

1. [What we are building and why it is shaped this way](#1-what-we-are-building-and-why-it-is-shaped-this-way)
2. [Decision register](#2-decision-register)
3. [System architecture and module map](#3-system-architecture-and-module-map)
4. [Data model — part 1: platform, accounts, goals, engine](#4-data-model-part-1-platform-accounts-goals-engine)
5. [Data model — part 2: sources, evidence, records, memory, privacy; indexes and invariants](#5-data-model-part-2-sources-evidence-records-memory-privacy-indexes-and-invariants)
6. [The run engine, with the algorithms written out](#6-the-run-engine-with-the-algorithms-written-out)
7. [LLM and agent layer](#7-llm-and-agent-layer)
8. [API surface and frontend integration](#8-api-surface-and-frontend-integration)
9. [Sources and acquisition rules](#9-sources-and-acquisition-rules)
10. [Infrastructure, environments and operations](#10-infrastructure-environments-and-operations)
11. [Security, privacy and legal](#11-security-privacy-and-legal)
12. [Observability, the six metrics, testing and quality gates](#12-observability-the-six-metrics-testing-and-quality-gates)
13. [Delivery plan](#13-delivery-plan)
14. [Deferred, with triggers](#14-deferred-with-triggers)
15. [Risks and open questions](#15-risks-and-open-questions)

---

# 1. What we are building and why it is shaped this way

Phiuto is goal-driven data acquisition. A user states a data objective in natural language and a budget ceiling; the system compiles the objective into measurable completion criteria, plans an acquisition strategy across sources, executes it with agents, resolves entities, verifies values against genuinely independent sources, evaluates coverage against the criteria, re-plans when short, and delivers a structured dataset with per-field provenance plus a gap report. The marketing site is live and already makes these promises publicly; the backend does not exist. This plan is the whole specification for building it — no earlier document is normative.

**The product contract.** The site lists seven capabilities, and each becomes a concrete part of the backend rather than a slogan.

1. **Understands** — a natural-language statement compiles to `criterion` rows (hard filter, target field, completeness, count) with materiality. Ambiguity is surfaced as a `clarification` checkpoint; a trigger blocks the move to `planned` while any answer is null. Ask, don't assume, is a database constraint.
2. **Plans** — Plan Mode discovers candidate sources and produces `plan_strategy` rows scored on coverage, quality, freshness, cost, speed, access and licensing, with `est_cost_eur`, `est_coverage` and `expected_verification_rate` shown *before* execution. The user picks a ceiling (EUR 0 public-only, EUR 150, EUR 300) and approves. Nothing runs before approval: a `run` row cannot be inserted without an `approval` row (ADR-003). All seven scores are computed by pure code in `engine/strategy/scoring.py`, never by a model.
3. **Executes** — acquisition tasks fan out over partitioned queues to registry APIs, bulk files, company websites and filings; extraction agents turn artifacts into typed values.
4. **Evaluates** — the goal evaluator compares records against the criteria and reports progress, quality, coverage and cost.
5. **Re-plans** — when short, a new attempt runs inside the *same* ceiling.
6. **Verifies** — cross-checks against independent sources, with circular corroboration detected structurally through `source_edge` derivation, not by a label.
7. **Delivers** — one contract, three readers: table, JSON and an agent-shaped response, against a stable `supplier.v1` schema, with per-field provenance and a gap report. The agent reader ships with `/acquire` in Phase 1, so the Phase 0 equivalence gate is two-way (§8.5).

The nine components named on `/product` exist as real modules under `src/phiuto/engine/`: Orchestrator (the only component that may stop a run), Requirements, Source intelligence, Strategy, Acquisition and extraction, Entity resolution, Verification, Goal evaluator and Memory. The source graph — every source ever touched as a node, with derivation edges, costs, reliability and recorded dead ends — is the `source*` family of tables plus the memory write-back, and it is the asset that makes run two cheaper than run one.

**The six non-negotiables, and what enforces each.**

1. *Provenance is part of the record, not a log.* A deferred constraint trigger requires every `record_field` with `status='obtained'` to have at least one `record_field_evidence` row and a non-null confidence; the generated `contracts/supplier.v1.json` makes `evidence` structurally required; a deterministic grounding check re-reads the stored artifact at the returned locator before any value becomes a claim. Specified in §5 and §6.
2. *Confidence is computed from corroboration, never asserted by a model.* A pure `trust.confidence.compute` kernel, a `ConfidenceWriter` port importable only by `engine.verification`, an FK to a registry of code-registered methods, and `set_confidence()` as the sole database write path with UPDATE on the column revoked. Specified in §5 and §7 (ADR-006).
3. *Licence terms are attributes of each source, checked at acquisition and at delivery.* Versioned `source_licence` cited on every claim; `SourceGate.check_acquire` inside every fetch step; at delivery the serialiser re-evaluates each claim at both acquisition-time and current licence versions, withholds fields and **recomputes the confidence basis with the withheld roots excluded** — `confidence.recompute_for_delivery(field, withheld_roots)` re-runs `corroboration.v1` without those roots and writes the result through `set_confidence()`, with an empty remaining root set delivering the field as `withheld` plus a `licence_blocked` gap. Specified in §9 and §6.
4. *Budgets are hard ceilings.* Two ledger scopes per run, reserve-before-spend under a row lock, a `run_budget` CHECK as the database backstop, a `Reservation` required by every paid `SourceClient.fetch` and by every LLM model request through `MeteredModel`, with no exempt caller. Plan Mode's own steps reserve against `plan.planning_allowance_eur` rather than a run ledger, since no run exists before approval (§6.1a, ADR-003). Specified in §6 and §7 (ADR-004).
5. *Every run is replayable and auditable end to end.* Append-only `run_event`, fenced `step_result`, `llm_call`, content-addressed `artifact`, the delivery snapshot and its manifest, and `delivery.replayable_until` so the system never promises a replay whose evidence has expired. Specified in §5, §6 and §12.
6. *"Could not obtain X because Y" is an output type.* `Obtained[T] | Unobtainable(reason_code, reason_detail, close_cost_eur, exc_type, trace_hash)` in the domain, typed `gap` rows in the database, and terminal states that distinguish `unattainable` and `cancelled` from `failed`. Those exact field names are frozen in W1 alongside the event enum, in `src/phiuto/engine/domain/errors.py`; §13.2 is the authority for the shape and no section constructs it otherwise. Specified in §4, §6 and §8.

**The shape in one paragraph.** One Python package `phiuto`, one Docker image, two deployables on Fly.io `arn`: `phiuto-api` (FastAPI) persists intent and reads state; `phiuto-worker` executes. Postgres on Supabase Pro eu-north-1 is the only stateful system — product tables in `public`, DBOS state in `dbos`, and a narrow `edge` schema as the only thing the Supabase Data API exposes. The centre of the design is that a run is *rows*, not a process: `run_event` is the audit log, `step_result` is the exactly-once authority under a fenced claim token, `checkpoint` rows are the human waits, `budget_ledger` is the money, and the orchestrator is a pure `next_phase(state, events)` advancing the run in short idempotent ticks. No Python frame ever spans a human wait, which is why a deploy, a crash or a fourteen-day approval delay costs nothing. Inference is Anthropic Claude on AWS Bedrock called from eu-north-1 through EU inference profiles with account-level zero retention.

# 2. Decision register

The register lives in the repository as `docs/adr/NNNN-*.md`, one file per entry, each carrying **Status / Decided / Review trigger**. ADR numbers are allocated in `docs/adr/README.md` before a file is written, and a duplicate number fails the docs lint (§13.8); the two numbers allocated after the baseline set are `0016-pooler-settings.md` (§10.3) and `0017-source-lead-times.md` (§13.1). Recording the W1 pre-flight outcomes (workhorse model, deploy interpreter, ADR-002 verdict, Bedrock Mantle availability, measured rate limits) as ADR amendments is an explicit W1 deliverable, so the register does not go stale before M2.

| id | Decision | Why | Rejected | Reversibility | What would reverse it |
|---|---|---|---|---|---|
| ADR-001 | Claude on Bedrock, `bedrock-runtime`, called from eu-north-1 via EU geo inference profiles; AWS Organization with a dedicated member account, `data_retention_mode=none` plus an SCP denying any other mode, invocation logging off, `get-inference-profile` destinations committed as a fixture. Workhorse chosen by the W1 pre-flight, not here; model ids are per-agent config in `config/models.yaml`. | The only self-serve path pinning Claude inference to EU member states with zero retention and AWS as processor. Note the honest claim (§11): EU *location* under Art. 28 and SCCs, not EU jurisdiction. | Anthropic first-party (no EU geo), Azure OpenAI / OpenAI EU (abuse retention), self-hosted weights | Adapter swap cheap; processed data not reversible | Bedrock EU outage or model gap → the untested Vertex `region="eu"` fallback, whose preconditions are named in §7 |
| ADR-002 | Orchestrator is pure `next_phase(state, events)` over a closed row set; DBOS Transact 2.31 executes short units behind a `RunEngine` port (`start_tick`, `enqueue_task`, `cancel`, `status`). `step_result` is the sole exactly-once and audit authority; DBOS memoisation is recovery-only. | Recovery, partitioned queues and scheduled workflows without a second service; leases, batch join and politeness stay Phiuto-owned so the fallback reuses them. | `DBOS.recv` held for days, approval inside the run workflow, Temporal/Hatchet now, Celery/Redis | Medium-low, bounded by the port | Either W1 gate failing (crash adoption within 90 s; two workers plus API load under 45 direct backends, run against the W0 second Supabase project with §10.3 pool settings) → the tick engine on `FOR UPDATE SKIP LOCKED`, +~3 weeks |
| ADR-003 | Nothing runs before approval: separate plan and run workflows; a trigger blocks `run` insert without an `approval` row on a plan with `status='approved'`. The plan workflow's own steps, states and allowance are specified in §6. | The site's central promise, made structural. | Approval as a checkpoint inside the run workflow | None needed | — |
| ADR-004 | Two ledger scopes per run (`external`, `internal`); `reserve_budget()` under a row lock; spend FKs an open reservation; `run_budget` CHECK. Plan Mode reserves through the same function's plan branch, which locks the `plan` row and debits `plan.planning_allowance_eur` instead of `run_budget` — specified once in §6.1a. Internal allowance = estimated cost × margin (default 1.5). Org daily and monthly internal caps enforced inside `reserve_budget()`; **a NULL cap denies**, baseline seeds EUR 25/day and EUR 200/month from the pre-flight; caps read an append-only `budget_rollup` for closed hours plus `budget_ledger` for the current hour. **No LLM caller is exempt**: every model request goes through `MeteredModel` and must present an open `Reservation`, and §7.2 raises `NoReservation` when the context is absent. The W1 Bedrock pre-flight is not an exception to this rule — it runs outside the application against the raw `bedrock-runtime` client and writes no `llm_call` row (§7.4). | A EUR 0 ceiling must still run extraction agents while making paid sources unreachable by construction; the rollup keeps reservation latency flat under fan-out; a single exempt caller would put unmetered Bedrock spend outside the ledger. | LLM spend inside the customer ceiling; unlocked statement-level trigger; a maintained hot `org_budget` row; a token-capped exempt pre-flight caller | None needed | — |
| ADR-005 | Subject-keyed `claim` as the atomic provenance unit, independent of any record; `record_field_evidence(role, independence_root)`; field-scoped `source_edge.field_keys`; website roots are registrable domains; `self_reported` is a role and never a root. Delivered payloads are snapshots. | The one data-model decision that becomes a rewrite once thousands of records exist; circular-corroboration detection needs a graph, not a label. | Evidence hanging off field values with an `independence_group` string; provenance as JSON blob | Low, by design taken now | — |
| ADR-006 | Confidence computed by a pure kernel; `ConfidenceWriter` restricted by import-linter; method registry FK; `set_confidence()` the only write path, `SECURITY DEFINER SET search_path`, owned by `phiuto_migrator`, asserting `org_id = current_setting('app.org_id')`. Plan Mode scores held to the same rule. The delivery-time licence recompute writes through the same function (§6). | Non-negotiable 2 must survive a careless PR, not just a code review. | `SET LOCAL app.writer` trigger (spoofable) | None needed | — |
| ADR-007 | Supabase Auth ES256 JWTs verified locally from JWKS; active org from a `Phiuto-Org` header validated against `org_membership`; role from the row. **Four declared table classes (tenant, global, mixed, system) with `FORCE ROW LEVEL SECURITY`**; every role RLS-bound, `phiuto_admin` included — and `phiuto_admin` receives an `admin_all` policy only on the tables enumerated in `ADMIN_TABLES` (§4.2), which is empty in Phase 0a, so there is no blanket cross-tenant SELECT. | Roles in tokens go stale; subqueries in policies do not scale; five tables (`waitlist_application`, `user_account`, `llm_price`, `residency_preflight`, `worker_heartbeat`) are neither tenant, global nor mixed, and the metadata-driven CI test fails any table without a class. | Custom Access Token Hook claims, Clerk; three classes with five unclassifiable tables | Low | — |
| ADR-008 | OpenAPI generated from FastAPI and snapshot-committed, `oasdiff breaking` in CI; `contracts/supplier.v1.json` generated from `DeliveredRecord.model_json_schema()`; one hand-authored field dictionary generates the field-key enum; money serialised as a JSON number. | One engineer cannot maintain a hand-written contract for ~40 operations. | Hand-authored OpenAPI; hand-authored supplier schema | None needed | — |
| ADR-009 | Fly.io `arn`, one image, two process groups from day one (`api` and `worker`, and no third); dedicated egress IPv4 for the worker, published on `/bot`; Supabase Pro eu-north-1 the only stateful system; nightly EU backup mirror, whose `pg_dump` runs from GitHub Actions and whose artifact sync runs in the worker (§10.5); staging before the first partner run; migrations from the GitHub Actions deploy job. | Horizontal scale without redesign; the connection budget assumes a separated worker; Fly secrets are app-wide, so a backup DSN on any machine is a DSN on every machine. | Single machine for API and worker; a third `backup` process group; Vercel Functions; Hetzner now | Low (OCI image, S3 protocol, OTel) | Sustained backends above 45, or a third worker → compute upgrade |
| ADR-010 | Phase 0a = **two evidence-bearing source operators (Bolagsverket, VDM plus its weekly bulk file; company websites, including `se.website.discovery`) plus two free support sources (`eu.ecb.fx` for FX provenance, `eu.vies` as the optional second non-self-reported root)** — six registry rows in total, enumerated in §9.3, which is the authority. EUR 0 ceilings, one goal type, ~48 tables. Phase 0b splits: **0b-1** is the partner-visible slice (action tokens and `/act`, SES, `phiuto ops`, staging, restore drill, first partner run at EUR 0 with typed gaps for revenue and certification); **0b-2** is the rest. Phase 1 = developer API, keys, MCP/SDK, webhooks, uploads, paid sources. | The partner-visible minimum already exists shortly after the first internal run; putting it behind all of 0b delays external signal by months. Without `se.website.discovery` no domain is ever bound, and without `eu.vies` §6 reports `verified_fields = 0`. | Nine sources in six weeks; platform surface first; a single "8-10 weeks" figure | High | — |
| ADR-011 | SSE reads `run_event` by `seq` — the wire format is specified once, in §8.4. The API never constructs DBOS; hand-off is `run.tick_requested_at` set in the same transaction, drained by a worker loop. Browser uses a fetch/ReadableStream client. | `EventSource` cannot set headers; a ticket parameter would be a second credential kind; LISTEN does not work through the transaction pooler. | LISTEN/NOTIFY now; API-side enqueue | High | Latency visible in traces → LISTEN/NOTIFY |
| ADR-012 | Source registry as PR-reviewed YAML loaded by migration, licence changes as new versioned rows. Money `numeric(14,6)` EUR; prices per million tokens as `numeric(12,6)` with a price kind and validity window; business FX via `eu.ecb.fx` registered as an ordinary source. | `numeric(12,4)` rounded per-token prices to zero; a converted value with no rate claim behind it is unprovenanced. | Registry in the database; FX as a config constant | Medium | First non-EUR-priced source → dated FX table |
| ADR-013 | The Supabase Data API exposes only the `edge` schema, whose single object is the `waitlist_application` insert path; `public`, `dbos` and `graphql_public` are never exposed, and the `artifacts` bucket and its mirror are private with zero Storage policies. The revoke/grant discipline, the one-object allow-list and the CI privilege scan that enforce this are specified in §11.1, with the six literal deploy checks in §10.4. | PostgREST exposes new `public` tables by default and Postgres grants EXECUTE to PUBLIC; one careless migration would publish the tenant database. | Relying on RLS alone | None needed | — |
| ADR-014 | Global memory holds public-source facts and value-free structure only: criteria shapes with literals stripped, no `*_run_id` on global rows — `promote_global` nulls `run_id` as part of promotion, for `claim` exactly as for `artifact` (§4.2) — and `org.memory_sharing` defaulting to `identifiers_only`. Agents receive typed rows, never another org's free text. | Closes the cross-tenant prompt-injection and disclosure channel while the tables are still being created. | Storing partner criteria literally; run ids on shared rows; a response-shape test as the only control | Low | — |
| ADR-015 | Design partners do not log in during Phase 0. Signed one-time links to `GET /act/{token}` (GET never resolves), an HTML page rendered by FastAPI; the token rules themselves are specified in §8.7. A `phiuto ops` CLI so the founder never touches psql, with its verb list in PRD-04; the logged-in app is a Phase 1 track of 4-6 frontend weeks. Mail is treated as infrastructure: verified sending domain, DKIM/SPF/DMARC, SES production access, and a run does not expire while no notification has been delivered. | The fastest route to a partner-visible slice without frontend work. | Building the product app first | High — the page and the app read the same API | A partner refusing email-only operation → pull the frontend track forward, adding its weeks to M3 |

ADR-007 carries a recorded amendment — **Status: amended; Decided: W1** — in `docs/adr/0007-tenancy.md`, adding the `system` class and the `ADMIN_TABLES` restriction; §4.2 is the implementing authority for both.

**Where the risk actually sits.** Four of these are hard to walk back.

*ADR-001, the LLM region.* The adapter swap is a day's work; the data already sent is not recoverable. Everything downstream — the residency claim on `/product`, the buyer compliance pack, the `residency_preflight` fixture — assumes EU-pinned inference with zero retention. Two facts in it rest on vendor behaviour we have not yet observed: whether the workhorse model is served by the in-Region `bedrock-mantle` eu-north-1 endpoint, and which Bedrock client Pydantic AI 2.40 actually constructs. The W1 pre-flight settles both and is a precondition for the first extraction run; it runs outside the application, so it needs no org, run or reservation to exist first. The claim we make publicly must stay the honest one: EU location under Art. 28 terms and SCCs, with most processors US-controlled, so CLOUD Act exposure is reduced, not eliminated.

*ADR-005, the evidence model.* This is the decision that becomes a migration nightmare rather than a refactor. Claims exist independently of records, so a claim can be reused, re-verified or withheld without touching delivered rows. The known weakness is the opposite of circularity: two claims that trace back to one authority through undeclared paths would read as corroboration. The mitigations are the 0a CI lint over the registry YAML (§5.1) asserting the `derives_from` graph is acyclic and that every aggregator declares an edge, and the honest admission that Phase 0a has essentially one root family — website plus registry — so early "verified" counts must be reported against that limitation rather than presented as independent confirmation. The field-scoped half of the lint (`source_edge.field_keys`, at most one edge per `(source_id, field_key)`, transitive root resolution) lands in 0b with the first `derives_from` edge, per §5.1.

*ADR-002, the executor.* Contested, and deliberately gated. DBOS gives recovery, partitioned queues and scheduled workflows; it does not give us the lease, the batch join or per-source politeness, which are ours either way. That is why the fallback is priced at roughly three weeks rather than a rewrite: the tick engine reuses the same tables and the same `next_phase`. Both gates run in W1 on a throwaway app against a second Supabase project created in W0, with the production pool settings (§10.3), before the adapter is written. The one place this could still bite is the connection budget, which depends on an unverified Supavisor prepared-statement caveat; the gate measures `pg_stat_activity` directly rather than trusting the documentation, and the verdict is recorded in `docs/adr/0016-pooler-settings.md`.

*ADR-007 and ADR-013, tenancy.* Low reversibility because the composite-FK denormalisation of `org_id` onto every tenant child table and the four table classes are baked into the baseline migration. The compensating strength is that the tests are metadata-driven: a table added without a declared class fails CI, so the rule cannot rot quietly. Two deliberate holes are documented rather than hidden — a `provision_org()` SECURITY DEFINER function is needed because no one can insert the first org under a policy comparing to a GUC that does not yet exist, and a dedicated `phiuto_backup` role holds BYPASSRLS solely for the nightly dump, since `pg_dump` cannot read FORCE-RLS tables as an RLS-bound role. Both are named exceptions with a single caller each, not general escape hatches; the full definer-function register, all seven of them, is §11.2.

# 3. System architecture and module map

**Two deployables, one image, one package.** `phiuto-api` runs FastAPI 0.141 on uvicorn 0.52 and may: authenticate a principal, read state, persist intent (goals, clarification answers, approvals, checkpoint resolutions, cancellations), set `run.tick_requested_at`, stream `run_event` over SSE, and issue presigned export URLs. It may not import `dbos`, may not write terminal run status, money or confidence, and holds only transaction-pooler connections. `phiuto-worker` calls `DBOS.launch`, owns the queues `q.orchestrate`, `q.registry_api`, `q.web`, `q.filings` and `q.llm_extract`, runs the drain loop, the reconciliation sweep, the run watchdog and the scheduled jobs, and is the only process that spends money, fetches from the internet, calls Bedrock or writes confidence. It uses session-mode connections and carries `executor_id = FLY_MACHINE_ID`. There is no third process group: the nightly `pg_dump` runs from GitHub Actions (§10.5).

**Request path.** `POST /v1/plans/{id}/approve` → JWT verified locally against JWKS, `Phiuto-Org` resolved against `org_membership`, `budget:approve` scope checked → one transaction that opens with `SET LOCAL app.org_id`, inserts `approval`, inserts `run` (the approval trigger permits it), inserts the `idempotency_key` row, appends `run.created` to `run_event`, and sets `run.tick_requested_at` → commit → 201 with the run id. The API enqueues nothing and blocks on nothing.

**Run path.** The worker drain loop (every 1-2 s) sees `tick_requested_at` and enqueues `tick:{run_id}` on `q.orchestrate` with `deduplication_id` and `return-existing`. The tick locks the `run` row, loads events after `last_tick_seq`, calls the pure `next_phase`, and in one transaction writes events, inserts `acquisition_task` rows in a single multi-row INSERT with an `acquisition_batch(total = n)`, updates `run.phase`, clears `tick_requested_at` and exits. Each task becomes a child workflow on a partitioned queue keyed by `source_id` or registrable domain; every side effect runs inside `StepRecorder`, which claims `(run_id, step_key)` with a claim token, executes once, and writes output, `llm_call`/`artifact` rows, the ledger settlement and the describing event in one transaction fenced on that token. Every terminal outcome commits through one guarded UPDATE that also sets `run.tick_requested_at`; the drain loop closes the batch on the derived predicate (§6.4). When the run needs a human, the orchestrator inserts a `checkpoint`, sends a notification, sets `run.status='waiting'` and schedules nothing.

**Repository layout.**

```
backend/
  pyproject.toml  uv.lock  Dockerfile  compose.yaml  fly.toml  alembic.ini  .importlinter  justfile
  config/
    models.yaml                    per-agent model ids and roles (§7.4)
  contracts/
    openapi.snapshot.json  supplier.v1.json  supplier.v1.csv.json  site_payload.json
    checkpoint.v1.json  step_result.schema.json
    problems.yaml                  problem code → HTTP status registry (§8.2)
    field_dictionary/supplier.yaml
  migrations/
    bootstrap/roles.sql            phiuto_migrator | phiuto_api | phiuto_worker
                                   | phiuto_admin | phiuto_backup, applied once per environment
    versions/                      Alembic, hand-reviewed, single head asserted in CI
  registry/                        one YAML file per source, loaded by migration
    schema/source.schema.json      registry schema, frozen in W1 (§13.2)
    taxonomies/<year>/             pinned iXBRL taxonomy cache (§9.7)
  src/phiuto/
    trust/                         pure kernel: claim, evidence, confidence, licence, gap,
                                   normalise, budget (Reservation), ids (OrgNr)
    platform/                      settings, db (engine, UnitOfWork, tenant context),
                                   http (EgressPolicy, the UA constant), objectstore, email,
                                   clock (BUSINESS_TZ), otel,
                                   logging (redaction processors), residency
    accounts/  applications/  goals/  sources/  records/  memory/
    notifications/  privacy/
    engine/
      domain/                      Run, Attempt, RunEvent (closed kind enum), StepKey,
                                   Checkpoint, Decision, Obtained/Unobtainable
      orchestrator/                next_phase; sole importer of BudgetReservePort
                                   and RunTerminatorPort
      requirements/  strategy/     strategy/scoring.py is pure, no LLM input
      acquisition/  resolution/  verification/  evaluation/  delivery/  memory_writer/
      ports.py                     RunEngine, StepRecorder, ObjectStore, SourceClient,
                                   ConfidenceWriter
      adapters/                    dbos_engine.py  tick_engine.py  replay_engine.py
                                   sql_event_store.py
    llm/                           agent_factory.py  metered.py (MeteredModel)  prompts/
                                   bedrock_anthropic.py  vertex_anthropic.py  price_table.py
    entrypoints/
      api/                         app factory, composition root, routers, /act pages,
                                   /healthz /readyz
      worker/                      DBOS.launch, queues, drain loop, heartbeat, sweeps
      cli/                         phiuto ops, phiuto seed, phiuto dev, replay
  tests/  unit/ integration/ contract/ cassettes/ replay/ evals/ fixtures/preflight/
docs/
  adr/README.md                    ADR number allocation, checked by the docs lint (§13.8)
  adr/0001-llm-region.md … 0015-partner-mode.md  0016-pooler-settings.md
    0017-source-lead-times.md                    Status / Decided / Review trigger
  privacy/  lia-<source>.md  dpia.md  ropa.md  roles.md
  ops/  runbooks/  secrets.md
  onboarding.md
```

Each context carries `domain/`, `application/`, `adapters/`, `api/` and a public facade in `__init__.py`.

**Two placement decisions this map settles, because other sections depend on them.**

*Entity resolution has exactly one home: `engine/resolution/`.* It holds blocking, candidate ranking, the å/ä/ö-folded recall key, merge decisions and the authority trigger's application side, with the `entity` and `entity_alias` repositories in its `adapters/`. There is no top-level `entities/` context; §6, §7.5 and §13.6 TRU-07 all name `engine/resolution`, and a stray `phiuto.entities` import fails the import-linter's independence contract because the package does not exist.

*Normalisation lives in the pure kernel as `trust.normalise`.* It is created by TRU-03, read by `corroboration.v1`, used by the grounding check and hashed into `step_key`, so it must be deterministic, versioned and free of I/O. It is inside `trust/`, therefore inside import-linter contract 3's scope: stdlib and pydantic only, no httpx, no SQLAlchemy, no model client. Its version string is part of `transform_chain`, so a change to it changes `step_key` and forces re-derivation rather than silently altering stored values.

**Import-linter 2.15 contracts, all CI-blocking.**

1. Layers within each context: `adapters > application > domain`.
2. Contexts are independent except through each other's facades.
3. `trust` — including `trust.normalise` — imports only stdlib and pydantic; `platform` imports no context; any `domain` package never imports sqlalchemy, fastapi, httpx, dbos, anthropic, pydantic_ai or boto3.
4. `RunTerminatorPort` — the only way to write a terminal `run.status` — is importable only by `engine.orchestrator`.
5. `BudgetReservePort` is importable only by `engine.orchestrator`.
6. `ConfidenceWriter` is importable only by `engine.verification`.
7. `entrypoints.api` and `entrypoints.worker` never import each other.
8. Only `engine.adapters` may import `dbos`.
9. `entrypoints.api`, and everything it imports, may not import `dbos` or `engine.adapters.dbos_engine`; a unit test asserts `'dbos' not in sys.modules` after the app factory runs.
10. Only `platform.http` may import `httpx`.
11. `pydantic_ai.models.*`, `anthropic` and boto3 Bedrock clients are importable only inside `llm/`, and `pydantic_ai.Agent` may only be constructed by `llm.agent_factory`.

**Technology stack.**

| Component | Version | Why | Behind |
|---|---|---|---|
| Python | 3.14 image, `requires-python >= 3.13` | W1 gate: `uv lock --python 3.14` over the full 0a+0b set; a missing wheel makes 3.13 the deploy interpreter | — |
| uv | 0.12 | single project, PEP 735 groups | — |
| Ruff / pyright / prek | 0.16 / strict on `trust`,`domain`,`application` | lint and types as CI gates | — |
| FastAPI / uvicorn | 0.141 / 0.52 | thin routers, OpenAPI is generated (ADR-008) | — |
| Pydantic / pydantic-settings | 2.13 / 2.15 | typed contracts, schema introspection tests | — |
| SQLAlchemy (async) / psycopg | 2.0.52 (`<2.1`) / 3.3 | one mapping for API and worker | `platform.db` |
| Alembic | 1.19 | expand/contract migrations, `include_name` ignores `dbos` | — |
| DBOS Transact | 2.31 | recovery, partitioned queues, scheduled workflows | `RunEngine` port |
| Pydantic AI | 2.40 | agents with typed outputs; metering at the `Model` boundary | `llm.agent_factory`, `MeteredModel` |
| boto3 `bedrock-runtime` | current | EU inference profiles from eu-north-1 | `llm/bedrock_anthropic.py` |
| httpx | 0.28 (`<1.0`) | all outbound HTTP, egress-guarded | `platform.http` |
| stamina / tldextract / trafilatura | current | retries; registrable-domain partition keys; HTML to text | — |
| structlog / OpenTelemetry | 26 / SDK 1.44, instrumentors 0.65b0 | redacting logs, traces to Logfire EU and Sentry EU | `platform.otel`, `platform.logging` |
| pytest, pytest-asyncio, Hypothesis, Schemathesis, respx, vcrpy, testcontainers | 1.4 / 4.26 / postgres:17 | unit, property, contract, cassette and integration layers | — |
| import-linter / oasdiff / gitleaks / pip-audit / pip-licenses | 2.15 / current | boundary, contract, secret, CVE and licence gates (GPL/AGPL blocked) | — |
| pypdfium2 (0b), lxml with entity resolution and network loading disabled (0b) | current | BSD-licensed PDF text layer; safe iXBRL parsing | `sources` adapters |

# 4. Data model — part 1: platform, accounts, goals, engine

This section and §5 together are the whole schema. Where Plan v1 and Plan v2 disagree, v2 wins and the merged result is printed here; where v2 changed only some columns of a table, the full column list appears below so that the Alembic baseline can be written from this text alone. Sources, evidence, records, memory and privacy tables, plus the consolidated index and partitioning notes, are in §5.

### 4.1 Conventions

**Keys.** Every table's surrogate key is `id uuid` (PostgreSQL `uuid`), minted in Python as a UUID v7 by `trust.ids.new_id()` — `uuid.uuid7()` on the 3.14 deploy interpreter, the `uuid6` backport on 3.13, behind that one function so the choice is a single edit. Ids are never generated by the database (no `gen_random_uuid()` defaults on product tables), so the application always holds the id before the insert and can write children in the same statement batch. Time-ordered ids are also what makes the deferred partitioning in §5 a copy-and-swap rather than a key change.

**Public ids.** This paragraph is the document's single definition of the public-id format; §8.2's API conventions point here and add no second form. Anything a human or a URL names carries `public_id text not null unique` with a typed prefix and a per-table sequence: `org_`, `g_` (goal), `plan_`, `run_`, `cp_` (checkpoint), `rec_` (record), `ent_` (entity); `src_` does not exist because `source.id` is already a readable text key (`se.bolagsverket.vdm`). The format is `{prefix}_{sequence}` — never a base32 or hex encoding of the uuid. The default is literal, e.g. `DEFAULT ('g_' || nextval('goal_public_seq'))`, which reproduces the `g_2481` shown on the marketing site; `rec_` and `ent_` are carried by the `record.public_id` and `entity.public_id` columns declared in §5.2, so every prefix in this list is backed by a real column. Sequences are global, not per-org, so a public id discloses a global count; that is accepted for Phase 0 and recorded here because it is a deliberate trade, and no authorisation decision anywhere reads a public id — routers resolve `public_id` to `id` and then apply RLS as normal.

**Money and numbers.** Money is `numeric(14,6)` EUR. This supersedes v1's `numeric(12,4)`, which rounded per-token prices to zero (ADR-012); the API rounds at serialisation and serialises money as a JSON number with `multipleOf 0.0001`. Token prices are stored per million tokens as `numeric(12,6)` with an explicit `price_kind`. Scores, coverage and confidence are `numeric(4,3)` constrained to `[0,1]`; materiality weights are `numeric(5,4)`. FX rates are `numeric(18,8)`. No column that carries money, confidence or a rate is ever `float`/`double precision`.

**Hashes and time.** All content hashes are `bytea` holding the 32 raw sha256 bytes, never hex text; `manifest_hash` is sha256 of `manifest.json`. This paragraph is the document's single statement of the day-boundary rule: §10.1 and §13.8 carry a pointer to it and no restatement. All timestamps are `timestamptz` stored in UTC. Every *business* day or month boundary — `org.daily_internal_cap_eur` and `monthly_internal_cap_eur`, `budget_rollup` day aggregation, the nightly sweeper, `metric_daily` (0b), retention-class arithmetic, the ECB rate date — is computed as `(ts AT TIME ZONE 'Europe/Stockholm')::date` through one `BUSINESS_TZ` constant in `platform/clock.py`. No business boundary anywhere in this document is UTC. Durations (the 14-day checkpoint expiry, 24 h idempotency, 90-day website retention) are plain intervals and never touch the calendar boundary. `budget_rollup` buckets by UTC hour, and because the Stockholm offset is a whole number of hours, whole Stockholm days compose exactly from UTC hour buckets. One integration test asserts a daily cap resets at Stockholm midnight across the March DST transition.

**Naming.** Tables are singular snake_case; the primary key is `id` except on tables whose natural key is composite (`org_membership`, `run_event`, `run_budget`). FK columns are `<parent>_id`; timestamps end `_at`; booleans start `is_`/`has_`/`contains_`. Enumerations are `text` plus a CHECK named `ck_<table>_<column>`, mirrored by a Python `StrEnum` in the owning context's `domain/`; a CI test reads `pg_constraint` and asserts the allowed set equals the StrEnum members, which is both cheaper than a native enum under expand/contract migrations (§10) and directly testable. Other objects: `uq_`, `ix_`, `fk_`, `trg_`, and a shared `set_updated_at()` trigger function for every table carrying `updated_at`.

### 4.2 The four table classes and their exact policies

**There are four table classes — tenant, global, mixed and system — and this subsection is the document's authority on them and on the SQL of their policies.** ADR-007 (§2), §5's preamble and §11.3 all point here; none of them restates the templates. Plan v2 declared three classes; four are declared here, because the metadata-driven CI test ("a table without a declared class fails CI") otherwise has nowhere to put `worker_heartbeat`, `llm_price`, `residency_preflight`, `waitlist_application` and `user_account`. Class membership lives in `src/phiuto/platform/db/table_class.py` as `TABLE_CLASS: dict[str, TableClass]`; migrations call the helper for the class (`enable_tenant_rls('run')`); `tests/integration/test_table_classes.py` asserts that every table in `public` appears in the map, that live `pg_policies` text matches the class template exactly, that grants match, and that append-only tables carry both their REVOKE and their trigger.

**Tenant.** `org_id uuid not null` as the first indexed column, `ENABLE` plus `FORCE ROW LEVEL SECURITY`, and exactly one policy:

```sql
CREATE POLICY tenant_isolation ON <t> FOR ALL TO phiuto_api, phiuto_worker
  USING      (org_id = nullif(current_setting('app.org_id', true), '')::uuid)
  WITH CHECK (org_id = nullif(current_setting('app.org_id', true), '')::uuid);
```

`nullif(current_setting('app.org_id', true), '')` makes an unset GUC deny rather than error. No policy contains a subquery. `org` itself is tenant class with `id` in place of `org_id`.

There is no blanket `admin_read` policy on tenant tables. `phiuto_admin` receives an `admin_all` policy only on the tables named in `ADMIN_TABLES` in `table_class.py`; `tests/integration/test_table_classes.py` asserts no `phiuto_admin` policy exists on any table outside that set. In Phase 0a `ADMIN_TABLES` is empty, because the admin router is 0b — so in 0a `phiuto_admin` reads no tenant table at all, which matters because the `api` process group holds the `phiuto_admin` DSN (§11.1).

**Global.** No org column, RLS not enabled, `GRANT SELECT` to `phiuto_api`, `phiuto_worker`, `phiuto_admin` and `GRANT INSERT, UPDATE` to `phiuto_worker` only; content is restricted by CHECKs (ADR-014's value-free-structure rule). Members are named explicitly, never by glob: `source`, `source_licence`, `source_field`, `source_edge`, `source_change_watch`, `entity`, `entity_identifier`, `entity_alias`, `entity_merge` (0b), `opt_out_check`, `domain_policy`, `confidence_method`, `subprocessor`, and the 0b memory templates `criteria_template`, `strategy_template`, `strategy_outcome`. These rows are cross-tenant readable by design; that is what makes them memory.

**Mixed.** `org_id uuid null`, `ENABLE` plus `FORCE ROW LEVEL SECURITY`, and an asymmetric policy — reads span the shared pool, writes are always tenant-scoped:

```sql
CREATE POLICY mixed_isolation ON <t> FOR ALL TO phiuto_api, phiuto_worker
  USING      (org_id IS NULL OR org_id = nullif(current_setting('app.org_id', true), '')::uuid)
  WITH CHECK (org_id = nullif(current_setting('app.org_id', true), '')::uuid);
```

Members: `claim`, `extraction`, `artifact`, `source_stat`, `source_query_outcome`, `retention_policy`. `extraction` is mixed, not tenant, because a NULL-org claim cites an `extraction_id` that every org must be able to read. `source_query_outcome` is mixed, not global, because ADR-014 makes it org-scoped whenever the fingerprint carries free text. Because the WITH CHECK is tenant-scoped, no ordinary statement can create a NULL-org row: promotion to the shared pool happens only inside `promote_global(<table>, id)`, a SECURITY DEFINER function under the ADR-006 contract, EXECUTE granted to `phiuto_worker`, called from a recorded StepRecorder step. `promote_global` re-asserts the global-by-CHECK conditions (§5) and appends the describing `run_event` **before** it nulls the row's `run_id` and its `org_id`, so the promotion is recorded against the run that paid for it while the promoted row itself carries no run id. The two global-by-CHECK rules are identical in shape: an `artifact` and a `claim` may go NULL-org only when they carry no personal data, no `run_id`, and a licence class in the open set (§4.6, §5.2). In Phase 0a nothing calls it — the shared pool arrives with ClaimCache in 0b — so every 0a `claim`, `artifact` and `extraction` row is org-scoped.

**System.** No org dimension and no tenant product content: `waitlist_application`, `user_account`, `llm_price`, `residency_preflight`, `worker_heartbeat`, `alembic_version`, plus the whole `dbos` schema and the single object in `edge` (ADR-013). RLS is enabled with an explicit named policy per role (`system_read`, `system_write`) so that "RLS on, no policy" never happens by accident; `user_account` additionally carries `self_read` (below).

**How children carry `org_id`.** Every tenant table also carries `UNIQUE (id, org_id)` — stated once here rather than repeated per table — and every *tenant child of a tenant parent* denormalises `org_id uuid not null` with a composite FK `(parent_id, org_id) REFERENCES parent(id, org_id)`, so the value cannot drift and policies stay subquery-free. This applies to `criterion`, `clarification`, `plan`, `plan_strategy`, `approval`, `run`, `run_attempt`, `run_event`, `step_result`, `acquisition_task`, `acquisition_batch`, `run_budget`, `budget_ledger`, `llm_call`, `record`, `record_field` and `gap`. Three of those — `step_result`, `budget_ledger` and `llm_call` — are polymorphic over run XOR plan and therefore carry *two* composite FKs, `(run_id, org_id)` and `(plan_id, org_id)`, with a CHECK that exactly one of the two keys is non-NULL (§4.6); the rule is otherwise unchanged, because whichever key is set still carries the same `org_id`. **The composite-FK rule does not extend to children of mixed-class parents.** `record_field_evidence -> claim`, `claim -> artifact` and `extraction -> artifact` carry plain single-column FKs and inherit `org_id` from their own tenant parent, because a `not null` child key can never match a NULL-org parent and the primary provenance link would otherwise be structurally unable to cite a shared-pool claim.

### 4.3 Platform and system tables

**`waitlist_application` [0a], system.** The live table, unchanged: `id uuid pk`, `created_at timestamptz not null default now()`, `name`, `company`, `email`, `problem` (all `text`). Those six columns are the whole table — there is no `source` column, and §11.1's `edge` view selects and grants exactly these and no other. Deliberately no unique index on `email` (membership disclosure). In Phase 0 the only writer is the existing Next.js route through the `edge` schema; the backend holds a read-only repository reading under the system class's `system_read` policy. It gains an `admin_all` policy only if and when it is added to `ADMIN_TABLES` with the 0b admin router (§4.2). Its retention row lives in `retention_policy` (§5).

**`llm_price` [0a], system.** The versioned price table every cost figure cites. `id uuid pk`; `provider text not null` (`bedrock|vertex|openai_compat`); `model_id text not null`; `price_kind text not null` CHECK in `input, output, cache_write_5m, cache_write_1h, cache_read, batch_input, batch_output`; `price_per_million numeric(12,6) not null CHECK >= 0`; `currency text not null default 'USD'`; `eur_rate numeric(18,8) not null`; `rate_date date not null`; `valid_from timestamptz not null`; `valid_to timestamptz null`; `source_url text not null`; `recorded_by text not null`. `UNIQUE (provider, model_id, price_kind, valid_from)` plus a btree_gist exclusion constraint forbidding overlapping `[valid_from, valid_to)` ranges per `(provider, model_id, price_kind)` — the invariant that exactly one price is ever in force, which is what makes a recompute replay reproduce the same cost.

**`residency_preflight` [0a], system.** This is the single column list for the table; §7.3 cites it rather than repeating it. `id uuid pk`; `provider text not null`; `checked_at timestamptz not null`; `data_retention_mode text not null` CHECK in `none, aws_review`; `profile_destinations jsonb not null`; `fixture_hash bytea not null`; `verdict text not null` CHECK in `pass, drift, fail`; `checked_by text not null`. Index `(provider, checked_at DESC)`. `llm_call` FKs the row that was current when the call was made; a non-`pass` row makes `MeteredModel` fail closed (§7).

**`worker_heartbeat` [0a], system.** `executor_id text pk` (`FLY_MACHINE_ID`); `process_group text not null`; `app_version text not null` (= `engine_version`); `region text not null`; `started_at timestamptz not null`; `seen_at timestamptz not null default now()`; `pid int null`. Upserted every 10 s; the watchdog treats an executor stale beyond 90 s as dead and deletes the row after recovery; P1 alerts at 10 minutes stale (§10.7).

### 4.4 Accounts

**`org` [0a], tenant (policy on `id`).** `id uuid pk`; `public_id text not null unique default ('org_' || nextval('org_public_seq'))`; `slug text not null unique` CHECK `~ '^[a-z0-9][a-z0-9-]{1,38}[a-z0-9]$'`; `name text not null`; `plan text not null default 'design_partner'` CHECK in `design_partner, starter, team`; `data_region text not null default 'eu-north-1'`; `max_concurrent_runs smallint not null default 2 CHECK > 0`; `memory_sharing text not null default 'identifiers_only'` CHECK in `none, identifiers_only, full` (ADR-014); `daily_internal_cap_eur numeric(14,6) null`; `monthly_internal_cap_eur numeric(14,6) null`; `status text not null default 'active'` CHECK in `active, closing, closed`; `closed_at timestamptz null`; `created_at`, `updated_at`. Constraints: `UNIQUE (id, org_id)` is met by `UNIQUE (id)`; `CHECK ((status = 'closed') = (closed_at IS NOT NULL))`. A NULL cap **denies** reservation inside `reserve_budget()` rather than meaning "unlimited"; the baseline migration seeds €25/day and €200/month, which the founder confirms or changes (§15 Q3). `max_concurrent_runs` is enforced at plan approval (§8.3). Triggers: `trg_org_updated_at`.

Nothing in the API creates the first org. `provision_org(name, owner_email, role)` is a SECURITY DEFINER function under the ADR-006 contract, owned by `phiuto_migrator`, EXECUTE to `phiuto_admin` only; it is one of the seven definer functions registered in §11.2. This paragraph is the single description of the bootstrap; §8.1 cites it. It mints the org id, issues `SET LOCAL app.org_id = <new id>` and only then inserts `org`, `user_account` and `org_membership`, which is what lets a FORCE-RLS `WITH CHECK (id = app.org_id)` be satisfied at creation time. `phiuto ops org create` and `ops member add` are its callers (§8, §13).

**`user_account` [0a], system.** `id uuid pk`; `auth_subject uuid null unique` (plain column — no FK to `auth.users`, ever); `email text not null` with `UNIQUE (lower(email))`; `name text null`; `is_staff bool not null default false`; `created_at`, `updated_at`, `last_seen_at timestamptz null`, `disabled_at timestamptz null`. Policy `self_read FOR SELECT TO phiuto_api USING (id = nullif(current_setting('app.user_id', true), '')::uuid)`, so `/me` works without a subquery in a policy; the org member list is served by `list_org_members(org_id)`, a definer function asserting `org_id = app.org_id`. `auth_subject` is bound just-in-time on the first verified JWT by `bind_auth_subject(email, subject)` (definer, EXECUTE to `phiuto_api`), which refuses to rebind a non-null subject. Both functions are in §11.2's register of seven.

**`org_membership` [0a], tenant.** `org_id uuid not null` FK `org(id)` ON DELETE CASCADE; `user_id uuid not null` FK `user_account(id)` ON DELETE RESTRICT; `role text not null` CHECK in `owner, admin, member, viewer`; `invited_by_user_id uuid null`; `created_at`. `PRIMARY KEY (org_id, user_id)`, index `(user_id)`. Trigger `trg_org_membership_last_owner` (AFTER DELETE OR UPDATE) refuses any change that would leave an `active` org with zero `owner` rows — the invariant that no org can become unadministrable, which matters because `budget:approve` is owner/admin-only (§8).

**`idempotency_key` [0a], tenant.** `id uuid pk`; `org_id not null`; `key text not null`; `actor_kind text not null` CHECK in `user, api_key`; `actor_id uuid null`; `endpoint text not null` (method plus path template); `request_hash bytea not null`; `status text not null default 'in_progress'` CHECK in `in_progress, completed`; `response_status smallint null`; `response_body jsonb null`; `created_at`; `completed_at timestamptz null`; `expires_at timestamptz not null default now() + interval '24 hours'`. `UNIQUE (org_id, key)`; `CHECK ((status = 'completed') = (completed_at IS NOT NULL))`; index `(expires_at)` for the sweep. The row is inserted in the same transaction as the domain write, so a crash rolls it away entirely; a concurrent duplicate blocks on the unique index and the second request sets `lock_timeout` and maps SQLSTATE 55P03 to `409 idempotency_in_progress` with `Retry-After`.

Deferred in this context: `invitation` → **[0b]**, trigger "second user in an org"; `api_key(id, org_id, prefix, key_hash, scopes text[], rate_class, max_ceiling_eur, expires_at, revoked_at)`, `usage_event`, `rate_limit_bucket` → **[0b]**, trigger "first external API key"; `audit_log` → **[0b]**, trigger "admin router"; `source_credential`, `tenant_entity_overlay` → **[1]**, trigger "first customer-connected source".

### 4.5 Goals

**`goal` [0a], tenant.** `id uuid pk`; `public_id text not null unique default ('g_' || nextval('goal_public_seq'))`; `org_id not null`; `created_by_user_id uuid null` FK `user_account(id)`; `goal_type text not null default 'supplier'` CHECK in `supplier`; `schema_version text not null` CHECK in `v1` (ADR-008 keeps these two separate everywhere); `statement text not null CHECK (length(statement) <= 4000)`; `status text not null default 'draft'` CHECK in `draft, clarifying, planned, approved, running, delivered, unattainable, cancelled`; `max_attempts smallint not null default 2 CHECK BETWEEN 1 AND 5`; `criteria_signature text null`; `created_at`, `updated_at`, `delivered_at timestamptz null`. Trigger `trg_goal_requires_answers` (BEFORE UPDATE) refuses the transition to `planned` while any `clarification` for the goal has a null `answer` — the database half of "ask, don't assume".

**`criterion` [0a], tenant.** `id uuid pk`; `org_id not null`; `goal_id not null` with composite FK; `key text not null` constrained by `ck_criterion_key`, a CHECK regenerated by migration from `contracts/field_dictionary/supplier.yaml` so no free-text key escapes; `kind text not null` CHECK in `hard_filter, target_field, completeness, count`; `predicate jsonb not null CHECK (jsonb_typeof(predicate) = 'object')`; `materiality text not null` CHECK in `critical, material, informational`; `materiality_weight numeric(5,4) not null CHECK >= 0`; `threshold numeric(14,6) null`; `created_at`. `UNIQUE (goal_id, kind, key)`. `materiality_weight` is the denominator input to the coverage formula (§6): the weight is always read from this column, never from a table in code, and it is seeded from the materiality class by the field dictionary at 3 for `critical`, 1 for `material` and 0 for `informational`. Zero is therefore a legal, expected value — an `informational` criterion carries it — which is why the constraint is `>= 0` and not `> 0`; §6 states what a wholly zero-weighted goal does to coverage.

**`clarification` [0a], tenant.** `id uuid pk`; `org_id`; `goal_id` composite FK; `checkpoint_id uuid null` FK `checkpoint(id)`; `question text not null`; `options jsonb null`; `answer text null`; `answered_by_user_id uuid null`; `asked_at timestamptz not null default now()`; `answered_at timestamptz null`. `CHECK ((answer IS NULL) = (answered_at IS NULL))`. The `checkpoint_id` link is what lets `POST /goals/{id}/clarifications/{cid}` close its checkpoint in the same transaction (§8).

**`plan` [0a], tenant.** `id uuid pk`; `public_id ('plan_' || nextval('plan_public_seq'))`; `org_id`; `goal_id` composite FK; `version int not null default 1`; `status text not null default 'draft'` CHECK in `draft, awaiting_clarification, awaiting_approval, approved, superseded`; `requirements jsonb not null default '{}'`; `candidate_sources jsonb not null default '[]'`; `planning_allowance_eur numeric(14,6) not null`; `blocked_reason text null` CHECK in `planning_allowance_exhausted` (NULL on every plan that is not blocked; the plan workflow writes it when planning spend exhausts the allowance and the plan stays in `draft`, §6.1a); `created_at`, `updated_at`, `approved_at timestamptz null`. `UNIQUE (goal_id, version)` and a partial unique index `(goal_id) WHERE status = 'approved'` — at most one approved plan per goal, which is the constraint ADR-003 leans on. `planning_allowance_eur` is the plan workflow's ceiling in the way `run_budget.ceiling_eur` is a run's: there is no `run_budget` row for a plan, and `reserve_budget()`'s plan branch locks this row and debits this column (§4.6 `budget_ledger`, §6.5).

**`plan_strategy` [0a], tenant.** `id uuid pk`; `org_id`; `plan_id` composite FK; `name text not null`; `rank smallint not null`; `path jsonb not null` (source ids and step kinds only, never query values — ADR-014); the seven scores `score_coverage, score_quality, score_freshness, score_cost, score_speed, score_access, score_licensing numeric(4,3) not null` each CHECK in `[0,1]`; `est_cost_eur numeric(14,6) not null`; `est_internal_cost_eur numeric(14,6) not null`; `est_coverage numeric(4,3) not null`; `expected_verification_rate numeric(4,3) not null` (v1's `est_confidence`, renamed by v2 because the old name invited exactly the confusion ADR-006 forbids); `estimate_basis jsonb not null` holding `{prior_kind, n_runs, window, method_version}`; `required_checkpoints jsonb not null default '[]'`; `evidence_run_count int not null default 0` (ADR-014 replaces v1's `evidence_runs uuid[]`); `created_at`. `UNIQUE (plan_id, name)`, `UNIQUE (plan_id, rank)`, and `UNIQUE (id, plan_id)` so `approval` can bind a strategy to its own plan by composite FK. There is no trigger guarding the scores: ADR-006's enforcement is import-linter plus the "no LLM input to `scoring.py`" test.

**`approval` [0a], tenant.** `id uuid pk`; `org_id`; `plan_id not null` composite FK; `strategy_id not null` with composite FK `(strategy_id, plan_id) REFERENCES plan_strategy(id, plan_id)`; `ceiling_eur numeric(14,6) not null CHECK >= 0`; `internal_ceiling_eur numeric(14,6) not null CHECK >= 0` (ADR-004's `est_internal_cost_eur × margin`); `policy text not null` CHECK in `manual, auto_within_ceiling`; `internal_cost_billed bool not null default false`; `approved_by_user_id uuid null`; `approved_via text not null` CHECK in `user, action_link, api_key, operator`; `approved_at timestamptz not null default now()`. `UNIQUE (plan_id)`; `CHECK (approved_via <> 'user' OR approved_by_user_id IS NOT NULL)`.

### 4.6 Engine

**`run` [0a], tenant.** `id uuid pk`; `public_id ('run_' || nextval('run_public_seq'))`; `org_id not null`; `goal_id`, `plan_id`, `approval_id` all `not null` with composite FKs; `status text not null default 'queued'` CHECK in `queued, running, waiting, evaluating, replanning, delivered, unattainable, failed, cancelled`; `phase text not null default 'acquire'` CHECK in `acquire, resolve, verify, evaluate, replan, deliver, done`; `attempt_count smallint not null default 1`; `max_attempts smallint not null`; `engine_version text not null`; `next_seq bigint not null default 1`; `last_tick_seq bigint not null default 0`; `tick_requested_at timestamptz null`; `tick_attempt int not null default 0`; `consecutive_tick_errors smallint not null default 0`; `cancel_requested_at timestamptz null`; `started_at timestamptz null`; `finished_at timestamptz null`; `terminal_reason text null` CHECK in `satisfied, unattainable_gaps, checkpoint_declined, checkpoint_expired, cancelled, budget_exhausted, engine_error`; `created_at`, `updated_at`. Constraints: `CHECK (attempt_count <= max_attempts)`; `CHECK ((status IN ('delivered','unattainable','failed','cancelled')) = (finished_at IS NOT NULL))`. Indexes: `(org_id, status)`, partial `(tick_requested_at) WHERE tick_requested_at IS NOT NULL`, partial `(status) WHERE status IN ('queued','running','waiting','evaluating','replanning')` for the watchdog — those five values are exactly the non-terminal `run.status` set (the other four, `delivered, unattainable, failed, cancelled`, are the terminal set the `finished_at` CHECK names), and they are the set §8.3's concurrency check counts. `next_seq`, `last_tick_seq`, `tick_requested_at` and `cancel_requested_at` are the four columns §6's algorithms read and write; `tick_requested_at` is cleared conditionally so a request that arrived mid-tick is not lost.

Triggers and privileges: `trg_run_requires_approved_plan` (BEFORE INSERT) asserts `plan.status = 'approved'` and that `approval.plan_id = NEW.plan_id` (ADR-003). `UPDATE (status, finished_at, terminal_reason)` is revoked from `phiuto_api` and `phiuto_worker`; every status write goes through `transition_run(run_id, new_status, terminal_reason)` (SECURITY DEFINER, ADR-006 contract), which appends the matching `run_event` in the same transaction, so a stray UPDATE from the worker role fails rather than producing an unlogged terminal state.

**`run_attempt` [0a], tenant.** `id uuid pk`; `org_id`; `run_id` composite FK; `attempt_no smallint not null`; `strategy_id uuid not null` composite FK to `plan_strategy(id, org_id)`; `started_at not null default now()`; `ended_at timestamptz null`; `verdict text null` CHECK in `satisfied, short, unattainable, aborted`; `coverage numeric(4,3) null`; `evaluation jsonb null`. `UNIQUE (run_id, attempt_no)`; `CHECK ((ended_at IS NULL) = (verdict IS NULL))`.

**`run_event` [0a], tenant, append-only.** `run_id not null` composite FK; `org_id not null`; `seq bigint not null`; `attempt_no smallint null`; `kind text not null` (closed enum in `engine/domain/events.py`, CHECK generated from it; the kinds are enumerated in §6.2); `component text not null` CHECK in `api, orchestrator, acquisition, verification, evaluation, delivery, sweeper, watchdog, ops`; `step_key text null`; `payload jsonb not null default '{}'`; `actor text not null` CHECK in `system, user, api_key, operator, action_link`; `actor_id uuid null`; `trace_id text null`; `occurred_at timestamptz not null default now()`. `PRIMARY KEY (run_id, seq)`; `seq` is allocated from `run.next_seq` under the run-row lock (§6). `REVOKE UPDATE, DELETE ON run_event FROM phiuto_api, phiuto_worker, phiuto_admin` plus `trg_run_event_append_only` (BEFORE UPDATE OR DELETE, RAISE) as defence in depth against a definer function. The invariant the trigger protects is the one erasure cannot repair: this log is never rewritten, which is why the payload base class per event kind admits only ids, hashes, counts and closed enum codes and rejects unconstrained `str` fields.

**`step_result` [0a], tenant.** The sole exactly-once and audit authority, for the plan workflow as much as for the run loop: the row is polymorphic over run XOR plan (§6.1a), never a synthetic run, because ADR-003 forbids a run without an approval. `id uuid pk`; `org_id not null`; `run_id uuid null` composite FK `(run_id, org_id)`; `plan_id uuid null` composite FK `(plan_id, org_id)`; `run_attempt_no smallint null`; `attempt_no smallint not null default 1`; `step_key text not null`; `state text not null` CHECK in `claimed, done, failed`; `claimed_by text not null` (executor id); `claim_token uuid not null`; `claim_until timestamptz not null`; `kind text not null` CHECK in `llm, fetch, parse, resolve, verify, evaluate, email, memory, deliver`; `input_hash bytea not null`; `output jsonb null`; `output_hash bytea null`; `artifact_ids uuid[] not null default '{}'`; `cost_eur numeric(14,6) not null default 0 CHECK >= 0`; `started_at not null default now()`; `ended_at timestamptz null`; `error jsonb null`. The two attempt columns are deliberately distinct and this merge separates what v1 overloaded: `run_attempt_no` is the run attempt (and is an input to `step_key`), NULL on a plan step because a plan has no attempts, while `attempt_no` is the *claim* attempt that the re-claim predicate fences on and is `not null` on both branches. `UNIQUE (run_id, plan_id, step_key) NULLS NOT DISTINCT`; `CHECK (num_nonnulls(run_id, plan_id) = 1)`; `CHECK ((run_attempt_no IS NULL) = (run_id IS NULL))`; `CHECK ((state IN ('done','failed')) = (ended_at IS NOT NULL))`; `CHECK ((state = 'done') = (output_hash IS NOT NULL))`. `NULLS NOT DISTINCT` is what keeps the memo key exact on both branches: two run steps still collide on `(run_id, NULL, step_key)` and two plan steps on `(NULL, plan_id, step_key)`, which the default NULL-distinct semantics would silently allow to duplicate. Indexes: partial `(claim_until) WHERE state = 'claimed'`, partial `(run_id) WHERE state = 'claimed'` for cancellation's live-claim probe, partial `(plan_id) WHERE plan_id IS NOT NULL` for the plan workflow's memo pre-read. Trigger `trg_step_result_transition` (BEFORE UPDATE) enforces the state machine the claim protocol depends on: no transition out of `done`; `claimed → done|failed`; `claimed → claimed` only with a new `claim_token` and an expired lease; `failed → claimed` only when `NEW.attempt_no > OLD.attempt_no`. Without that last branch a failed step can never be retried, which is the defect §6's claim predicate also fixes in SQL.

**`llm_call` [0a], tenant.** One row per *model request*, not per step, and — like the `step_result` it hangs off — polymorphic over run XOR plan, so a planning model request is recorded here with no run in sight (§6.1a). `id uuid pk`; `org_id`; `run_id uuid null` composite FK `(run_id, org_id)`; `plan_id uuid null` composite FK `(plan_id, org_id)` with `CHECK (num_nonnulls(run_id, plan_id) = 1)`; `step_result_id uuid not null` composite FK; `attempt_no smallint not null`; `request_ordinal int not null`; `provider text not null` CHECK in `bedrock, vertex, openai_compat, fake`; `model_id text not null`; `inference_profile_id text null`; `source_region text not null` (the region actually called — observable, unlike v1's `region_served`); `residency_preflight_id uuid not null` FK; `request_id text null`; `input_tokens`, `output_tokens`, `cache_write_5m_tokens`, `cache_write_1h_tokens`, `cache_read_tokens` all `int not null default 0 CHECK >= 0`; `usage_raw jsonb not null`; `price_snapshot jsonb not null` (each `price_kind`, per-million price, currency and FX rate actually applied); `cost_usd numeric(14,6) null`; `fx_rate_used numeric(18,8) null`; `cost_eur numeric(14,6) not null CHECK >= 0`; `latency_ms int not null`; `prompt_hash bytea not null`; `response_hash bytea not null`; `prompt_version text not null`; `output_schema text not null`; `request_key text null`; `response_key text null` (object keys; erasure deletes the objects, never the row). `UNIQUE (step_result_id, attempt_no, request_ordinal)`. `attempt_no` mirrors `step_result.attempt_no` — the *claim* attempt, not `run_attempt_no` — because §6.3's re-claim branch UPDATEs the same `step_result` row in place, so `step_result_id` alone carries no attempt dimension; without the extra column a step that fails after `request_ordinal` 1 and is re-claimed could not record its second, genuinely incurred charge. `request_ordinal` is monotonic within one (step, claim attempt) and restarts at 1 on re-claim (§7.1). Trigger `trg_llm_call_rollup_step_cost` (AFTER INSERT) adds `cost_eur` into `step_result.cost_eur`, protecting the invariant that a tool-looping step reports its true cost.

**`acquisition_task` [0a], tenant.** `id uuid pk`; `org_id`; `run_id` composite FK; `run_attempt_no smallint not null`; `batch_id uuid not null` FK `acquisition_batch(id)`; `source_id text not null` FK `source(id)`; `entity_id uuid null` FK `entity(id)`; `subject_scheme text null`; `subject_value text null`; `query jsonb not null` (listed in the erasure runbook as redactable); `query_fingerprint text not null`; `idempotency_key text not null`; `status text not null default 'queued'` CHECK in `queued, running, done, dead_end, blocked, failed, cancelled`; `reservation_id uuid null` FK `budget_ledger(id)`; `records_produced int not null default 0`; `pages_fetched smallint not null default 0`; `gap_reason_code text null`; `error jsonb null`; `enqueued_at`, `started_at timestamptz null`, `ended_at timestamptz null`. `UNIQUE (idempotency_key)` (the database guard behind `workflow_id = task:{idempotency_key}`); index `(run_id, batch_id, status)`; `CHECK ((status IN ('done','dead_end','blocked','failed','cancelled')) = (ended_at IS NOT NULL))`. `entity_id` is load-bearing for §9's rule that a website claim's subject is the entity of the fetch task, never an identifier parsed out of the page body. Trigger `trg_acquisition_task_terminal` fires only on a genuine transition out of `queued`/`running` into a terminal status; it bumps `acquisition_batch.terminal_count` **and sets `run.tick_requested_at = now()` on every such transition, not only on the one that closes the batch**. The terminal transaction enqueues nothing: the drain loop closes the batch on its derived open-batch predicate (§6.4), and `terminal_count` is an observability counter. Being a row-level trigger on a real transition, the counter cannot double-bump on a recovered task or a sweep replay — which is precisely the failure it had when application code bumped it unconditionally.

**`acquisition_batch` [0a], tenant.** `id uuid pk` (this is v2's `batch_id`); `org_id`; `run_id` composite FK; `run_attempt_no smallint not null`; `phase text not null`; `total int not null CHECK > 0`; `terminal_count int not null default 0`; `tick_enqueued_at timestamptz null`; `created_at`. `CHECK (terminal_count >= 0 AND terminal_count <= total)`, and a violation of that CHECK is on the P1 alert list. In 0a the batch join is the tick-request loop's open-batch predicate (§6), and `terminal_count` is an observability counter; it becomes load-bearing only at the trigger recorded as §15 R12 (per-run serialisation).

**`checkpoint` [0a], tenant.** `id uuid pk`; `public_id ('cp_' || nextval('checkpoint_public_seq'))`; `org_id not null`; `run_id uuid null` composite FK; `plan_id uuid null` composite FK; `kind text not null` CHECK in `clarification, plan_approval, budget_increase, credential, licence, paid_access` (closed in 0a, only the first two implemented); `status text not null default 'open'` CHECK in `open, resolved, expired, cancelled`; `question jsonb not null` and `resolution jsonb null` (typed discriminated unions per kind in `contracts/checkpoint.v1.json`, §13.2; credentials by secret handle only); `options jsonb null`; `requested_at not null default now()`; `expires_at timestamptz not null`; `resolved_at timestamptz null`; `resolved_by_user_id uuid null`; `resolved_via text null` CHECK in `user, api_key, policy, action_link, operator`; `notification_id uuid null`. Constraints: `CHECK (num_nonnulls(run_id, plan_id) = 1)`; `CHECK ((status <> 'open') = (resolved_at IS NOT NULL))`; partial uniques `(run_id, kind) WHERE status = 'open'` and `(plan_id, kind) WHERE status = 'open'`, which is the invariant that stops a re-tick from opening a second checkpoint and sending a second partner email; index `(status, expires_at) WHERE status = 'open'` for the expiry sweep.

**`run_budget` [0a], tenant.** `run_id not null` composite FK; `org_id not null`; `scope text not null` CHECK in `external, internal`; `ceiling_eur numeric(14,6) not null CHECK >= 0`; `reserved_eur numeric(14,6) not null default 0 CHECK >= 0`; `spent_eur numeric(14,6) not null default 0 CHECK >= 0`; `updated_at`. `PRIMARY KEY (run_id, scope)`; `CHECK (reserved_eur + spent_eur <= ceiling_eur)` — the database backstop for non-negotiable 4. There is no plan analogue of this table: a plan's ceiling is `plan.planning_allowance_eur` (§4.5) and `reserve_budget()`'s plan branch enforces it against `budget_ledger` directly, as that table's trigger paragraph below records. `UPDATE (reserved_eur, spent_eur)` is revoked from both app roles; the only writer is `trg_budget_ledger_apply`.

**`budget_ledger` [0a], tenant, append-only.** `id uuid pk`; `org_id`; `run_id uuid null` composite FK `(run_id, org_id)`; `plan_id uuid null` composite FK `(plan_id, org_id)`; `scope` (same CHECK); `run_attempt_no smallint null`; `entry text not null` CHECK in `reserve, spend, release`; `amount_eur numeric(14,6) not null CHECK >= 0`; `currency text not null default 'EUR'`; `amount_native numeric(14,6) null`; `fx_rate numeric(18,8) null`; `reservation_id uuid null` self-FK to the `reserve` row; `source_id text null` FK `source(id)`; `step_result_id uuid null`; `attempt_no smallint null`; `llm_call_id uuid null`; `request_ordinal int null`; `created_at not null default now()`. Constraints: `CHECK (amount_eur >= 0)` together with `CHECK (entry <> 'spend' OR amount_eur > 0)` — a `reserve` or `release` may be zero, a zero-value `spend` stays impossible; `CHECK ((entry = 'reserve') = (reservation_id IS NULL))`; `CHECK (num_nonnulls(run_id, plan_id) = 1)`; `CHECK ((run_attempt_no IS NULL) = (run_id IS NULL))`; `CHECK (plan_id IS NULL OR scope = 'internal')` — a plan-scoped row is always internal scope, which is the mechanical form of "the plan workflow never touches paid sources" (§6.1a); `CHECK ((currency <> 'EUR') = (amount_native IS NOT NULL AND fx_rate IS NOT NULL))`; and the settlement idempotency key, `UNIQUE (step_result_id, attempt_no, request_ordinal) WHERE entry = 'spend'`, which is what makes per-model-request settlement exactly-once independently of the step claim, and which carries the claim-attempt dimension for the same reason `llm_call` does (§6.5, §7.2). A €0 reservation — every free source, and every fetch under the Phase 0a EUR 0 external ceiling — is a **real ledger row, not a sentinel**: `reserve_budget()` takes the same path for free and paid sources, so `budget_ledger` remains the complete record of every fetch authorisation the system has ever issued. Append-only by REVOKE plus `trg_budget_ledger_append_only`. Trigger `trg_budget_ledger_apply` (AFTER INSERT) is the sole maintainer of `run_budget`: `reserve` adds to `reserved_eur`; `spend` moves from `reserved_eur` to `spent_eur`; `release` subtracts from `reserved_eur`. It fires on run-scoped rows only: a `plan_id` row has no `run_budget` row to maintain, because plan-scope money is held on `plan.planning_allowance_eur` (§4.5). `reserve_budget()`'s plan branch therefore takes the `plan` row `FOR UPDATE` in place of the `run_budget` row and admits a reservation only while `sum(amount_eur) FILTER (WHERE entry = 'reserve') - sum(amount_eur) FILTER (WHERE entry = 'release')` over that plan's ledger rows stays within `planning_allowance_eur` — the same quantity `run_budget`'s `reserved_eur + spent_eur` holds for a run. §6.5 owns `reserve_budget()` and states that rule once; this sentence is the schema-side pointer to it.

**`budget_rollup` [0a], tenant, append-only.** Added by finding G21 so that the org daily and monthly caps do not degrade to an O(n²) daily `SUM`. `org_id not null`; `scope text not null`; `hour timestamptz not null` (UTC hour bucket); `amount_eur numeric(14,6) not null`; `entry_count int not null`; `PRIMARY KEY (org_id, scope, hour)`. Written by the hourly scheduled sweep; `reserve_budget()` sums closed hours from here plus the current hour from `budget_ledger` using the covering index `(org_id, scope, created_at) INCLUDE (amount_eur, entry)`. Rows are per-hour and never updated after their hour closes, so no row is hot. Day and month aggregation over these buckets uses the Stockholm boundary of §4.1.

**`artifact` [0a], mixed.** `id uuid pk`; `org_id uuid null`; `run_id uuid null`; `source_id text not null` FK `source(id)`; `url text not null`; `url_hash bytea not null`; `request_hash bytea not null`; `sha256 bytea not null`; `content_type text not null`; `bytes int not null`; `storage_key text not null`; `mirror_key text null`; `http_status smallint not null`; `fetched_at timestamptz not null`; `opt_out_check_id uuid not null` FK `opt_out_check(id)`; `contains_personal_data bool not null default true`; `retention_class text not null` CHECK in `website_raw, filing, llm_body, bulk, delivery_snapshot` (the durations and semantics of these classes are §5.4's table); `retention_until timestamptz not null`; `citation_count int not null default 0`; `tombstoned_at`, `redacted_at`, `deleted_at timestamptz null`. `UNIQUE NULLS NOT DISTINCT (org_id, source_id, sha256)` gives content-addressed dedupe that also works for the shared pool; partial index `(retention_until) WHERE deleted_at IS NULL`. Global-by-CHECK, extended per finding G02: `CHECK (org_id IS NOT NULL OR (contains_personal_data = false AND run_id IS NULL))` — a promoted artifact carries neither personal data nor a tenant run id, and its licence class is re-asserted inside `promote_global`, which nulls `run_id` as part of the promotion (§4.2); `claim`'s rule in §5.2 is deliberately identical in shape. Trigger `trg_artifact_personal_data` sets `contains_personal_data` true when the source's licence `personal_data <> 'none'`, when the URL path matches the contact heuristic (`/kontakt`, `/om-oss`, `/team`, `/contact`, `/about`), or when the body redaction scan hits; the invariant it protects is that the erasure search set is complete by construction rather than by an extractor remembering to set a flag. `retention_until` is recomputed as the maximum over the retention classes of all citing runs whenever a citation is written (the trigger lives on `record_field_evidence`, §5), so one tenant's 90-day website clock cannot delete evidence under another tenant's live delivery.

**`opt_out_check` [0a], global.** `id uuid pk`; `url_hash bytea not null`; `url text not null`; `host text not null`; `robots_result text not null` CHECK in `allow, disallow, no_robots, error`; `tdmrep_result`, `meta_result`, `x_robots_result text not null` CHECK in `allow, reserved, absent, error`; `verdict text not null` CHECK in `allowed, reserved, blocked`; `user_agent text not null`; `checked_at timestamptz not null`; `expires_at timestamptz not null`. Append-only with index `(url_hash, checked_at DESC)`: rows are never updated, because each `artifact` cites the exact check row that authorised its fetch, which is what makes the licence half of non-negotiable 3 auditable after the fact.

Deferred in this context: `checkpoint_action_token(id, checkpoint_id, org_id, token_hash bytea, max_authority text, expires_at, used_at, attempts smallint)` → **[0b]**, trigger "concierge partner mode / first partner-facing checkpoint email" (ADR-015, with the entropy, expiry and authority rules in §11); `metric_daily` → **[0b]**, trigger "nightly materialisation of the six metrics"; `audit_sample` is **[0a]** but lives with records in §5.

# 5. Data model — part 2: sources, evidence, records, memory, privacy; indexes and invariants

This section completes the schema begun in §4. Same conventions: everything in `public`, uuid v7 primary keys minted in Python, public ids per §4.1, all timestamps `timestamptz` in UTC with business day and month boundaries computed through the single `BUSINESS_TZ` constant defined in §4.1, money `numeric(14,6)` EUR. Every table below carries its declared class — tenant, global, mixed or system — because §4.2's metadata-driven RLS, privilege and append-only tests fail CI on any table without one. No table in this section is system class; the five system tables all live in §4.

**The class policies themselves are stated once, in §4.2**, and are not repeated here: the tenant policy and its `org_id` denormalisation, the global no-policy rule, the mixed `USING (org_id IS NULL OR org_id = current org) WITH CHECK (org_id = current org)` policy, and the system template. Two corrections to those rules are §5's own, forced by G02:

1. **Children of mixed-class parents carry plain FKs.** The composite-FK rule (`org_id uuid not null` denormalised onto tenant children with a composite FK `(org_id, parent_id)` against `unique(id, org_id)` on the parent) applies **only where the parent is itself tenant class**. A NOT NULL child can never match a NULL-org parent, so the children of mixed-class parents — `record_field_evidence -> claim`, `claim -> artifact`, `extraction -> artifact` — carry a plain single-column FK and inherit `org_id` from their tenant grandparent (`record_field`) or from the global-by-CHECK rule. Without this, the primary provenance link structurally could not cite the cross-tenant claim pool that ADR-005 and ADR-014 exist to create.
2. **`extraction` moves from tenant to mixed**, under the same global-by-CHECK rule as `claim`, because a NULL-org claim cites an `extraction_id` and an unreadable extraction makes the claim unreplayable for every other org.

The global class is enumerated by name, never by a glob: `source`, `source_licence`, `source_field`, `source_edge`, `source_change_watch`, `domain_policy`, `entity`, `entity_identifier`, `entity_alias`, `entity_merge`, `opt_out_check`, `confidence_method`, `subprocessor`, and the three memory templates. Reads span the shared pool; writes are always tenant-scoped. Promotion of a row to NULL org happens only through `promote_global` (§4.2) inside a recorded `phiuto_worker` step, which nulls `run_id` and appends the describing `run_event` before it promotes.

## 5.1 Sources — the graph the product calls its moat

`source` (global): `id text` primary key in reverse-dns form (`se.bolagsverket.vdm`, `se.bolagsverket.bulk`, `se.website`, `eu.ecb.fx`), `name`, `operator_name`, `operator_orgnr`, `operator_country`, `kind` (`registry|statistical|filing|certifier|accreditation|website|commercial_api|validator`), `access_mode` (`api|bulk|html|pdf`), `auth` (`none|oauth2_cc|cert|api_key|contract`), `base_url`, `schema_version`, `identifier_schemes text[]`, `authority_for text[]`, `independence_root text`, `reliability_class text not null CHECK (reliability_class IN ('authority','official','attested','derived','self'))`, `ledger_scope text not null CHECK (ledger_scope IN ('external','internal'))`, `status` (`active|deprecated|blocked`), `adapter_key`.

`reliability_class` is the column corroboration.v1 reads for its per-source weight `w` (§6: `authority` 1.00, `official` 0.95, `attested` 0.95, `derived` 0.85, `self` 0.80) — the kernel of non-negotiable 2 is unimplementable without it. `ledger_scope` tells the budget ledger whether a fetch spends the partner's external budget or Phiuto's internal allowance (§6.5, §9.1 item 5). Both keys, and `source_field.prior_hit_rate` below, are required by `registry/schema/source.schema.json` and are frozen with it in §13.2; §9.2's worked `se.website.yaml` carries `reliability_class: self` and `ledger_scope: internal`.

`authority_for` lists the identifier schemes and field keys for which this source may act as the naming authority. A trigger on `entity_identifier` rejects any row whose originating claim comes from a source without that scheme in `authority_for`, which is what stops a number scraped off a page body from minting an identity. `independence_root` is a **cached default only**; the live root is computed in the trust kernel as `(root_source_id, field_key)` (§6). Applying G14: the default is the source's `operator_orgnr`, falling back to `source_id` when the operator has no org.nr, so `se.bolagsverket.vdm` and `se.bolagsverket.bulk` — one authority read twice — collapse to one root and cannot manufacture corroboration. For `kind=website` the root is the registrable domain of the fetched URL (tldextract), so two suppliers' sites are two roots. The `self_reported` role and the `(root_source_id, field_key)` computation stay in 0a because both are free and both are what make the 0a delivery honest.

**Two lints, not one.** In 0a, over the registry YAML only: the `derives_from` graph is acyclic, and every `commercial_api`/aggregator source declares an edge. This is the lint SRC-01 ships in W1 and the one §2 leans on as a live ADR mitigation. Deferred to 0b, with the explicit trigger of the first source declaring a `derives_from` edge (iXBRL or the first commercial source): `source_edge.field_keys` scoping, the at-most-one-`derives_from`-edge-per-`(source_id, field_key)` rule — a null-`field_keys` edge conflicting with any scoped edge on the same source — and transitive root resolution with `field_keys` intersected along the chain, with the three-node unit test. §14's deferral row names only this second half.

`source_licence` (global): `id`, `source_id`, `version`, `licence_class` (`open_gov|open_attribution|cc0|contractual|site_tos|prohibited`), `attribution_text`, `redistribution` (`deliver_allowed|verify_only|internal_only|share_alike`), `retention_days`, `raw_artifact_retention_days`, `rate_limit jsonb`, `polite_delay_ms`, `cost_model` (`free|per_call|monthly_quota|subscription`), `cost_per_call_eur`, `requires_checkpoint`, `personal_data` (`none|business_contact|officer|sole_trader_pnr`), `legal_basis`, `art14_handling` (`notice|art14_5b_documented`), `marketing_block_source`, `opt_out_signal_required`, `jurisdiction`, `data_residency`, `terms_url`, `terms_version`, `terms_reviewed_at`, `licence_verified_by`, `valid_from`, `valid_to`. Licence changes are new versioned rows, never updates (ADR-012), so a claim's `source_licence_id` pins the exact terms in force when it was retrieved.

`source_field` (global): `(source_id, field_key)` primary key, `value_type` (`exact|size_class|claim`), `freshness_cadence interval`, `personal_data`, `prior_hit_rate numeric(4,3) null CHECK (prior_hit_rate BETWEEN 0 AND 1)`. `freshness_cadence` is the per-field cadence the 0b ClaimCache reuse predicate reads; `prior_hit_rate` is the declared per-(source, field) prior the §6 strategy scorer reads, and the registry schema rejects a `prior_hit_rate` without its justifying comment, so a number cannot be invented silently.

`source_edge` (global): `(from_source_id, to_source_id, kind)` with `kind` in `opens|corroborates|derives_from`, `via_scheme`, `field_keys text[]` (null = all fields; 0b), `learned bool`, `hits`, `misses`, `last_hit_at`, plus ADR-014's `first_seen_at`, `last_seen_at`, `evidence_run_count` in place of `learned_in_run_id`. Which half of the edge lint runs in 0a and which is deferred to 0b is stated above.

`source_query_outcome` (**mixed**, moved from global by G02): `source_id`, `query_fingerprint`, `fingerprint_kind` (`identifier|free_text`), `fingerprint_key_version smallint not null default 1`, `org_id` nullable, `outcome` (`hit|empty|blocked|error`), `count`, `expires_at`, plus `first_seen_at`, `last_seen_at`, `evidence_run_count`. CHECK: `org_id IS NULL only when fingerprint_kind = 'identifier'`, the identifier fingerprint being an HMAC of org.nr/LEI/VAT (ADR-014); the HMAC key's storage, ownership and rotation behaviour are specified with the other key material in §11.5, and `fingerprint_key_version` records which key version produced the fingerprint, so a rotation writes new rows beside the old ones instead of colliding with fingerprints the previous key computed — §11.5's rotation procedure needs no schema change beyond this column, which the baseline migration already carries. This is the dead-end registry the site sells as "no agent repeats a failure", and it is consulted only through a recorded `kind='memory'` step (§6).

`source_stat` (mixed): `source_id`, `org_id` nullable, `window_start`, `calls`, `errors`, `blocks`, `p50_ms`, `p95_ms`, `cost_eur`, `hit_rate`, `last_success_at`. `source_change_watch` (global): `id`, `source_id`, `note`, `due_on`, `resolved_at` — the SCB September 2026 auth change and the Haiku Bedrock EOL live here. `domain_policy` (global): `domain`, `verdict` (`allow|deny|conditional`), `basis` (`robots|tdmrep|tos|owner_request|legal`), `evidence_url`, `recorded_by`, `recorded_at`, `valid_from`; written only through `phiuto ops domain-policy set`, never ad-hoc SQL. `source_credential` (tenant, Phase 1): `org_id`, `source_id`, `ciphertext`, `key_version`, `granted_by`, `created_at`, `revoked_at`.

## 5.2 Evidence and records

`extraction` (mixed): `id`, `org_id` nullable, `artifact_id`, `extractor` (`ixbrl|api_json|html_llm|pdf_llm`), `extractor_version`, `llm_call_id`, `output_hash`, `grounded bool`, `grounding_kind` (`literal|transform|absence`, per §6's grounding rules), `started_at`, `finished_at`.

`claim` (mixed) is the atomic provenance unit and exists independently of any record: `id`, `org_id` nullable, `run_id`, `source_id`, `source_licence_id`, `licence_class`, `artifact_id`, `extraction_id`, `subject_scheme`, `subject_value`, `field_key`, `value jsonb`, `value_type` (`exact|size_class|claim|absence`), `observed_at`, `retrieved_at`, `transform_chain jsonb`, `personal_data`, `erased_at`. `licence_class` is denormalised from the cited `source_licence` version by trigger on insert precisely so the tenancy rule can be a row constraint rather than a subquery:

```
CHECK (org_id IS NOT NULL
       OR (personal_data = 'none'
           AND run_id IS NULL
           AND licence_class IN ('open_gov','open_attribution','cc0')))
```

This is now identical in shape to `artifact`'s rule in §4.6: a promoted, cross-tenant-readable claim carries no run id at all, which is what ADR-014 requires, rather than relying on a response-shape contract test to keep the run id from leaking. `contractual` and `site_tos` claims are always org-scoped, so a verify-only commercial source can never land in a cross-tenant row. Extending the same rule to `artifact` (defined in §4): `artifact.org_id` may be NULL only when `contains_personal_data = false`, `run_id IS NULL` and the cited licence class is public — which keeps every `/kontakt` page tenant-scoped. `promote_global` (§4.2) is the only writer that may null `run_id` and `org_id` together. ADR-014's contract test, asserting that no response outside `/runs/*` and `/goals/*` carries a run id, is retained as defence in depth.

`entity` (global): `id`, `public_id text not null unique default ('ent_' || nextval('entity_public_seq'))`, `kind` (`company|establishment` — `person_role` is dropped in Phase 0; officers are claims on the company subject with `field_key='officer'`), `canonical_name`, `canonical_lang`, `legal_form text null`, `country`, `merged_into_id`, `first_seen_at`, `last_seen_at`, `evidence_run_count`. `legal_form` holds the form stripped from the name against a closed list (AB, HB, KB, …) and is a ranking input to candidate matching in §6, never a merge key.

`entity_identifier` (global): `entity_id`, `scheme` (`orgnr|lei|vat|cfar|eori|domain`), `value`, `value_norm` generated, `claim_id`, `first_seen_at`, with a unique partial index on `(scheme, value_norm)` for the strong schemes only — exactly `orgnr, lei, vat` (country-qualified), `cfar, eori`. `domain` is not strong; a domain row is written only by the `domain_binding` step (§9). `entity_alias` (global): `entity_id`, `name`, `name_norm text not null`, `name_norm_folded text not null`, `lang`, `script`, `kind`, `claim_id`. `name_norm` is the case-folded, punctuation- and legal-form-stripped name; `name_norm_folded` additionally folds å/ä/ö and is the second recall key. Both are computed by `trust.normalise` (§6) and neither is ever a merge key.

`entity_merge` (global, 0b, trigger: first non-org.nr match): `id`, `survivor_id`, `merged_id`, `compressed_from_id`, `reason`, `merged_at`, `reverted_at`, `first_seen_at`, `evidence_run_count`. Rows never move; resolution reads through `coalesce(entity.merged_into_id, entity.id)` and a trigger compresses chains to depth 1 on write. G23 fixes revert: `compressed_from_id` records the pointer value this merge replaced, and revert is defined as clearing the reverted merge's pointer **and then restoring every entity whose pointer this merge rewrote to its `compressed_from_id`**, in one transaction. Without it, A→B then B→C leaves A pointing at C after the B→C revert, silently disagreeing with `entity_merge(survivor=B, merged=A)` — and because `record.entity_id` is never rewritten, the damage would surface only in the next run, across tenants. A constraint trigger asserts that after any merge or revert no `merged_into_id` points at a row that itself has one. `tenant_entity_overlay` (tenant, Phase 1): `org_id`, `entity_id`, `attrs jsonb`, `updated_at`.

`record` (tenant): `id`, `public_id text not null unique default ('rec_' || nextval('record_public_seq'))`, `org_id`, `run_id`, `entity_id`, `schema_version`, `status` (`complete|partial`), `created_at`. `record.public_id` and `entity.public_id` are what §8's `/records/{id}` and `/v1/records` route on, in the `{prefix}_{sequence}` form §4.1 defines. `record_field` (tenant): `id`, `org_id`, `record_id`, `field_key`, `value jsonb`, `status` (`obtained|gap|conflict|withheld`), `confidence numeric(4,3)`, `confidence_method` FK to `confidence_method(name)`, `confidence_basis jsonb {method_version, independent_roots[], n_agree, n_contradict, absence_used}`, `verification_status` (`unverified|single_source|corroborated|conflicting`), `limitations text[]`, `model_generated bool`, `licence_scrubbed bool`, `personal_data`, `erased_at`. **These two enums are the authority for the whole document.** `verification_status` has no `verified` value: "verified" in the product sense is `corroborated`, defined in §6 as two or more independent, non-self-reported roots agreeing. In 0a, with one non-self-reported operator registered, material fields ship as `unverified` or `single_source` with single-root confidence, and the delivery says so rather than implying otherwise (G14).

`record_field_evidence` (tenant, plain FK to `claim`): `record_field_id`, `claim_id` as the primary key, `org_id`, `role` (`primary|corroborating|contradicting|self_reported`), `independence_root`. `confidence_method` (global): `name` primary key, `version`, `description`, `formula_ref`, `valid_from` — `corroboration.v1` is one row, and recalibration is a new row plus a delivery version n+1, never an in-place edit.

`gap` (tenant): `id`, `org_id`, `run_id`, `record_id` nullable, `field_key`, `count`, `reason_code` (`not_found|source_unavailable|licence_blocked|opt_out_reserved|budget_exceeded|checkpoint_declined|conflict_unresolved|erased_on_request|personal_data_excluded|unattainable|domain_unverified|ungrounded|js_required|needs_ocr|paper_filing`), `reason_detail`, `model_generated`, `close_cost_eur`, `close_strategy jsonb`. The closed enum is the machine-readable contract; `reason_detail` is the human sentence and is length-capped. Note for §6 and TRU-08: `erased_on_request` and `personal_data_excluded` are **reason codes on `gap`, not statuses on `record_field`**, so any rule that excludes them from coverage must join `record_field` with `status='gap'` to `gap.reason_code`.

`delivery` (tenant): `id`, `org_id`, `run_id`, `version`, `schema_version`, `coverage`, `spend_eur`, `internal_cost_eur`, `entity_count`, `verified_fields`, `manifest_hash` (sha256 of `manifest.json`), `jsonl_artifact_id`, `csv_artifact_id`, `manifest_artifact_id`, `replayable_until`, `licence_check jsonb`, `llm_cost_avoided_eur`, `fetches_avoided`, `delivered_at`, plus G13's `superseded_by_delivery_id`, `erased_at`, `superseded_manifest_hash`, `snapshot_deleted_at`. The three snapshot artifacts are content-addressed under `org/{org}/run/{run}/delivery/{version}/` and take the `delivery_snapshot` retention class in §5.4.

**Erasure versus the snapshot (G13).** Erasure never rewrites a delivered snapshot — rewriting a content-addressed manifest that asserts per-record and per-field hashes would corrupt the audit record and break the manifest hash-stability gate. Instead erasure writes `record_field.erased_at`, nulls the value, tombstones the affected evidence artifacts, and enqueues delivery version n+1 whose records carry `erased_on_request` gaps; the superseded snapshot object is hard-deleted from primary and mirror while its `delivery` row is retained with `erased_at`, `snapshot_deleted_at` and `superseded_manifest_hash` recording the hash it used to have. Live readers (`/result`, `/records`) validate on `ETag: W/"{manifest_hash}.{erasure_epoch}"`, where `erasure_epoch` is `max(erased_at)` over the run's `record_field` rows, with `Cache-Control: no-store` on `/records` (§8). This weak, erasure-sensitive validator is the authoritative form for every live reader, because a bare `manifest_hash` does not change when erasure nulls a value and a cached reader would keep serving erased data; only `/export`, which serves an immutable snapshot object, keeps the strong bare `manifest_hash` ETag.

**Shared-artifact retention (G13).** `artifact.retention_until` is the **maximum** over the retention class of every citing run, not the first fetch's clock. A trigger on `claim` and `record_field_evidence` insert does `UPDATE artifact SET retention_until = greatest(retention_until, :class_until)`, which is monotone and costs one row update. The nightly sweeper deletes only artifacts with zero live citations past that date, and `delivery.replayable_until = min(artifact.retention_until)` over artifacts cited through `record_field_evidence -> claim -> artifact` is recomputed on that trigger and surfaced on `/result`. The 0b ClaimCache reuse predicate is: a cached claim is reusable only when `now() < claim.observed_at + source_field.freshness_cadence` **and** `artifact.retention_until > now() + min_replay_window` (default 30 days), so a reused 85-day-old website claim cannot yield a delivery replayable for five days.

`audit_sample` (tenant; **0a**, moved in by G07's fix, since accuracy is one of the six metrics): `id`, `org_id`, `delivery_id`, `record_field_id`, `confidence_bucket`, `auditor`, `verdict` (`correct|incorrect|unverifiable`), `correct_value`, `method_version`, `audited_at`, written through `phiuto ops audit`. The table ships in the baseline migration and simply returns zero rows until the founder enters the first sample; §12.2's accuracy view reads it from 0a.

## 5.3 Memory (0b; trigger: memory write-back and re-planning)

ADR-014's rule is that global memory holds public-source facts and **value-free structure only**. `criteria_template`: `(goal_type, schema_version, criteria_signature)` primary key, `shape jsonb` holding `(kind, key, operator)` triples with every literal stripped, `uses`, `first_seen_at`, `last_seen_at`. v1's `criteria jsonb` — which would have held a partner's literal predicates in a cross-tenant table — is dropped. `strategy_template`: `(goal_type, criteria_signature)`, `path jsonb` of source ids and step kinds only, `observed_coverage`, `observed_cost_eur`, `uses`, `first_seen_at`, `last_seen_at`, `evidence_run_count`. `strategy_outcome`: `id`, `goal_type`, `source_id`, `strategy_key` (source ids and step kinds, never query values or names), `coverage`, `cost_eur`, `duration_s`, `failure_class`, plus the same three provenance columns in place of `run_id`. All three are global with INSERT/UPDATE granted only to `phiuto_worker`, and agents receive typed rows — signatures, source ids, scores — never stored free text from another org, which is what closes the cross-tenant prompt-injection channel.

## 5.4 Privacy, notifications and platform records

`data_subject_mention` (mixed, 0b): `id`, `claim_id`, `org_id` nullable, `subject_hash`, `role`, `first_seen_at`, `notified_at` — the Art. 14 notification queue, Phase 1. `erasure_log` (mixed, 0b): `id`, `org_id` nullable, `request_received_at`, `subject_hash`, `scope`, `stores_visited jsonb`, `records_affected`, `deliveries_superseded uuid[]`, `completed_at`, `operator`; `stores_visited` is the machine-checkable form of §11's erasure runbook. `subprocessor` (global): `id`, `name`, `purpose`, `region`, `entity_country`, `transfer_mechanism`, `dpa_ref`, `dpa_accepted_at`, `data_categories`, `added_at`, `removed_at`; Vercel, Supabase, Fly, AWS, Resend/SES, Sentry, Logfire, GitHub and the backup mirror are all rows (§11).

**`retention_policy` (mixed): `id`, `org_id` nullable, `class`, `days`, `applies_to`, `valid_from`.** The table below, seeded by the baseline migration, is the single source of the retention numbers for the whole document; §10.6, §11.8 and TRU-14 cite it rather than restating values. The nightly sweeper reads `class` → `days`, and `artifact.retention_until` is the maximum over the classes of all citing runs (§5.2).

| class | applies_to | days | note |
| --- | --- | --- | --- |
| `raw_website` | `artifact` rows fetched by `kind=website` sources, including every `contains_personal_data=true` page | 90 | shortened from 180; the DSM Art. 4(2) purpose question is §15 Q10. One `raw_artifact_retention_days` edit either way |
| `raw_filing` | `artifact` rows from registry, filing and bulk sources (VDM responses, weekly bulk extracts, iXBRL) | 1825 | five years, matching the statutory filing window; the class that makes recompute replay possible |
| `claim` | `claim` rows, `extraction`, `record_field_evidence` | 730 | the default `source_licence.retention_days`; a licence may set a shorter value and the shorter one wins |
| `llm_body` | `llm_call` prompt and completion bodies | 90 | hashes, token counts and costs are retained beyond it; only the bodies are swept |
| `delivery_snapshot` | the three content-addressed artifacts under `org/{org}/run/{run}/delivery/{version}/` | 1825 | the longest class, and the one that bounds `delivery.replayable_until` |
| `waitlist_application` | `waitlist_application` | 730 | or immediately on withdrawal, whichever comes first |
| `usage_event` | `usage_event` | 400 | thirteen months, so a year-on-year comparison survives one sweep |
| `notification` | `notification` rows and their provider metadata | 180 | delivery evidence for the checkpoint expiry rule (§8, §13) |
| `dbos_workflow` | `dbos.*` workflow and operation-output rows | 90 | matched to `llm_body`, because operation outputs can carry extracted values |
| `observability` | Logfire traces and Sentry events | 30 | the vendor-side windows are configured to the same number, and both are `subprocessor` rows |

`notification` (tenant): `id`, `org_id`, `user_id`, `kind`, `run_id`, `checkpoint_id`, `channel`, `status` (`queued|sent|delivered|bounced|complained|failed`), `provider_message_id`, `sent_at`, `failed_at`, `failure_reason`, fed by the provider webhook. A suppression check runs before send, and a run does not expire while no notification has been delivered (§8, §13). `audit_log` (tenant, 0b, append-only): `id`, `org_id`, `actor_kind`, `actor_id`, `action`, `target_table`, `target_id`, `before jsonb`, `after jsonb`, `occurred_at`. `metric_daily` (mixed, 0b): `day`, `org_id` nullable, `metric`, `value`, `computed_at` — in 0a the six metrics are SQL views computed live (§12).

## 5.5 Indexes and invariants

**Unique constraints.** `record_field(record_id, field_key)`; `record(run_id, entity_id)`; `record(public_id)` and `entity(public_id)`; `delivery(run_id, version)`; `record_field_evidence(record_field_id, claim_id)` as the primary key; `source_field(source_id, field_key)`; `source_licence(source_id, version)`; a unique index on `source_query_outcome(source_id, query_fingerprint, fingerprint_key_version, coalesce(org_id, '00000000-0000-0000-0000-000000000000'::uuid))` — the plain two-column unique from v2 is wrong once the table is mixed, because one fingerprint may legitimately exist globally and per org, and `fingerprint_key_version` (§5.1) belongs in the key so that rows written under a rotated HMAC key are distinct from the rows the previous key wrote rather than conflicting with them; a unique partial index on `entity_identifier(scheme, value_norm) WHERE scheme IN ('orgnr','lei','vat','cfar','eori')`; `confidence_method(name)`; `domain_policy(domain, valid_from)`. §4 owns `step_result(run_id, plan_id, step_key)` — `NULLS NOT DISTINCT`, because a step row is keyed to a run XOR a plan under §4.6's `CHECK (num_nonnulls(run_id, plan_id) = 1)` — `approval(plan_id)` and `acquisition_task.idempotency_key`.

**Indexes.** Postgres does not index foreign-key columns for you, and every one of these is on a read path the run engine takes per record: `record_field(record_id)`; `record_field_evidence(record_field_id)` and `(claim_id)`; `claim(subject_scheme, subject_value, field_key)` and `claim(artifact_id)` (the retention trigger and the erasure search set); `claim(org_id, run_id)`; `entity_identifier(entity_id)`; `entity_alias(entity_id)`; `entity_alias(name_norm)` and `entity_alias(name_norm_folded)` — the two candidate-recall keys §6's matcher probes; `gap(run_id, field_key)`; `delivery(org_id, run_id, version DESC)`; `source_stat(source_id, window_start DESC)`; `source_query_outcome(source_id, expires_at)` for the sweeper; `artifact(retention_until)` partial on undeleted rows; `notification(status, sent_at)` partial on unsettled rows. This list is a starting point to be re-derived from EXPLAIN after the first real run; the M2 exit checklist includes running `EXPLAIN (ANALYZE, BUFFERS)` over the delivery projection and the erasure search and committing the plans as fixtures.

**Pagination and list access paths.** Every list endpoint is keyset, never OFFSET: `/records` orders on `(record.id DESC)` with the cursor being the last uuid v7 seen, which is time-ordered by construction; `/runs` on `(org_id, id DESC)`; `/runs/{id}/gaps` on `(run_id, field_key, id)`. The tenant policy puts `org_id` first in each index so RLS is satisfied by the index, not by a filter after the scan.

**Partition-later policy.** Partitioning is not done in the baseline. The exit is RANGE on the existing uuid v7 primary key (or `run_id` for `run_event`), because today's PKs already lead with that column, making it a copy-and-swap rather than a key change that would break the FKs from `record_field_evidence`, `entity_identifier`, `entity_alias` and `data_subject_mention`. The trigger is mechanical and checked by a monthly job against `pg_class.reltuples`: any of `claim`, `run_event`, `record_field_evidence` or `artifact` exceeding **50 million rows**, or a single table plus indexes exceeding **100 GB**, or the delivery projection's p95 exceeding **2 s**, opens the partitioning ticket with the measured numbers attached (§15 R11).

**Schema-level invariants**, each naming what enforces it and which non-negotiable it carries:

1. **Provenance is in the record.** A deferred constraint trigger asserts every `record_field` with `status='obtained'` has at least one `record_field_evidence` row with `role='primary'`, and that `claim.source_licence_id` and `claim.artifact_id` are NOT NULL. (NN1.)
2. **Confidence is computed, never asserted.** `CHECK (confidence IS NULL OR (confidence_method IS NOT NULL AND confidence_basis ? 'method_version'))`, plus a trigger asserting `confidence_basis->'independent_roots'` matches the distinct roots on the field's evidence rows. Model output schemas may carry no confidence-like field, asserted by the §7 introspection test. (NN2, ADR-006.)
3. **Corroboration is real.** `verification_status='corroborated'` only when the evidence rows contain two or more distinct `independence_root` values, none with `role='self_reported'`; the trigger recomputes from the rows rather than trusting the writer, so one authority read twice cannot verify itself. There is no `verified` value in the enum — §5.2's four values are the authority for §6 and for TRU-04. (NN2, G14.)
4. **Licence checked at acquisition and at delivery.** A trigger asserts `claim.retrieved_at` falls within the cited licence version's `[valid_from, valid_to)`; delivery re-evaluates once and stores the result in `delivery.licence_check`, with `record_field.licence_scrubbed` recording withheld fields. Withholding is not the end of it: the delivery step calls `confidence.recompute_for_delivery(field, withheld_roots)` (§6), which re-runs `corroboration.v1` with the withheld roots removed and writes the new `confidence` and `confidence_basis` through `set_confidence()`, so a licence withdrawal cannot leave an inflated confidence on the delivered record; a field left with no remaining roots is delivered `status='withheld'` with a `licence_blocked` gap. (NN3.)
5. **Cross-tenant rows are provably public.** The global-by-CHECK constraints on `claim` and `artifact` — each requiring `run_id IS NULL`, a public licence class and no personal data — plus `extraction` and `source_query_outcome`, whose NULL-org rows are constrained by their cited claim's rule and by `fingerprint_kind='identifier'` respectively, plus the mixed policy's WITH CHECK and `promote_global` as the only writer that may null `org_id`. (Tenancy, ADR-007, ADR-014.)
6. **Personal data cannot enter through an unlabelled door.** `claim.personal_data <> 'none'` requires the cited licence to declare a `legal_basis`; CI forbids any source row with `art14_handling='notice'` in Phase 0a; the `OrgNr` classifier rejects sole-trader numbers at parse time with a `personal_data_excluded` gap. (§11.)
7. **The audit record is append-only.** UPDATE and DELETE are revoked from all application roles on `run_event` (§4) and `audit_log`, backed by a trigger, so the audit record cannot be quietly rewritten. (NN5.)
8. **Budgets are hard ceilings.** The `run_budget` CHECK and the reserve-before-spend ledger in §4 and §6. (NN4.)
9. **Replay promises are bounded by evidence that still exists.** The monotone `artifact.retention_until` trigger, the zero-live-citation deletion rule, and `delivery.replayable_until` recomputed on the same trigger, against the classes in §5.4. (NN5, G13.)
10. **"Could not obtain X because Y" is an output type.** A deferred trigger at delivery asserts that for every material criterion field, each record has either a `record_field` with `status='obtained'` or a `gap` row with a closed `reason_code`. (NN6.)
11. **Merge is reversible.** No `merged_into_id` points at a row that itself has one, asserted after every merge and every revert. (G23.)
12. **Erasure is complete and non-destructive of the audit trail.** `CHECK (erased_at IS NULL OR value IS NULL)` on `record_field` and `claim`; a delivered snapshot is superseded and hard-deleted, never rewritten. (§11, G13.)

# 6. The run engine, with the algorithms written out

The engine is the part of Phiuto that turns an approved plan into rows. It is deliberately small: a pure decision function, a recorder that makes side effects exactly-once, a queue adapter, and three sweeps. Everything durable lives in Postgres (§4); DBOS Transact 2.31 is only the thing that gets a Python function to run again after a crash, behind the `RunEngine` port (`start_tick`, `enqueue_task`, `cancel`, `status`). If the ADR-002 gates fail, the tick engine on `FOR UPDATE SKIP LOCKED` replaces the adapter and nothing in this section changes.

### 6.1 Lifecycle, and who may move each edge

Planning and running are separate workflows (ADR-003). A `run` row cannot be inserted without an `approval` row, and an insert trigger asserts `plan.status='approved'`.

| From | To | Trigger | Who |
|---|---|---|---|
| `plan.draft` | `awaiting_clarification` | plan workflow emits open questions | worker |
| `awaiting_clarification` | `awaiting_approval` | last `clarification.answer` written | API (`goals:write`), `/act` link or `phiuto ops` writes the answer and sets the plan wake flag; the **plan workflow** writes the status (§6.1a) |
| `awaiting_approval` | `approved` + `run.queued` | `POST /plans/{id}/approve` | API principal with `budget:approve`, or `/act/{token}` |
| `run.queued` | `running` | first tick claims the run | worker |
| `running` | `waiting` | tick returns `Checkpoint(blocking=True)` | worker only |
| `waiting` | `running` | checkpoint resolved / expired / cancelled | API, `/act`, expiry sweep, operator |
| `running` | `evaluating` | batch closed and phase reached `evaluate` | worker |
| `evaluating` | `replanning` | verdict `short` and `attempt_count < max_attempts` | worker |
| `evaluating` | `delivered` \| `unattainable` | verdict `satisfied` \| `unattainable` | worker, via `transition_run()` |
| any live | `cancelled` | `cancel_requested_at` set, then a tick with no live claim | API sets the flag; only the tick terminates |
| any live | `failed` | three consecutive `tick.errored` on one run | reconciliation sweep, then P1 |

Terminal status changes go only through the `SECURITY DEFINER transition_run()` (ADR-006 definer contract), so a stray `UPDATE` from `phiuto_worker` fails. Attempts are `run_attempt` rows inside one ceiling: re-planning increments `attempt_count`, writes a new `run_attempt` with a new strategy, and never opens a new budget. `max_attempts` defaults to 2 for `supplier.v1`.

### 6.1a The plan workflow (nothing here is a run)

ADR-003 makes planning a separate workflow, so it has its own specification. No `run` row, no `run_event` row and no external socket exists anywhere in it. ENG-20 is its ticket (§13.6, Track A); it lands with the run loop in W4.

**Trigger and identity.** `POST /goals/{id}/plans` inserts `plan(status='draft')` and sets the plan's wake flag in the same transaction; the API never enqueues (ADR-011). The 1–2 s worker loop (§6.9) picks up plans in `draft` and enqueues `plan_workflow(plan_id)` on `q.orchestrate` with `deduplication_id = f"plan:{plan_id}"` and `duplication_policy="return-existing"`, workflow id `plan:{plan_id}:{attempt}`. `retries_allowed` stays False here as everywhere.

**Three steps, in order, each a `StepRecorder` step.** Steps run on the same `step_result` table with the plan as subject (`plan_id` set, `run_id` null — `step_result`, `budget_ledger` and `llm_call` are polymorphic over run XOR plan: each carries `plan_id uuid null` with composite FK `(plan_id, org_id)`, each has `run_id` and `run_attempt_no` nullable under `CHECK (num_nonnulls(run_id, plan_id) = 1)`, and `step_result`'s unique is `UNIQUE (run_id, plan_id, step_key) NULLS NOT DISTINCT`, §4.6), so the memo, the claim fence of §6.3 and the PII-locality rule of §11 apply unchanged.

| # | Step | `kind` | What it writes |
|---|---|---|---|
| 1 | Requirements | `llm` | `RequirementsAgent` turns the goal text plus `contracts/field_dictionary/supplier.yaml` into `criterion` rows (`kind`, `field_key`, `operator`, `materiality_weight` seeded from the field's class, `min_verification`) and a list of open questions. Any open question becomes a `clarification` row and a `clarification` checkpoint; the plan moves to `awaiting_clarification` and the workflow ends. The answer path (API, `/act/{token}`, `phiuto ops`) writes `clarification.answer` and sets the plan wake flag; the loop re-enqueues the workflow, which re-runs step 1 under a new `step_key` (the answers hash into it) and continues. |
| 2 | Source intelligence | `memory` | Resolves, for every criterion field key, the candidate `source_field` paths in the registry; applies the plan-time half of `SourceGate` (licence class, `auth`, `status`, `domain_policy`) and records each excluded source with a reason code. Consults `source_query_outcome` and `source_stat` as a recorded memory read, so the same memo rule as §6.2 holds and a replayed plan resolves the same candidate set. |
| 3 | Strategy | `evaluate` | `engine.strategy.scoring` computes the seven scores and the estimates purely (see "Strategy scoring" below) and writes one `plan_strategy` row per ranked path with `est_cost_eur`, `est_coverage`, `expected_verification_rate`, `estimate_basis` and `required_checkpoints`. `StrategyExplainer` orders and explains in prose only; its output model carries no numeric field at all (ADR-006). |

**Who writes `awaiting_approval`.** The plan workflow's final transaction does, together with the `plan_approval` checkpoint insert, the `checkpoint.requested` notification and, from 0b, the `/act` token mint (`checkpoint_action_token` and `/act` are 0b — §4.6, §8.3, ADR-015; in 0a the plan is approved through the API). The API never sets that status.

**Approval.** `POST /plans/{id}/approve` (or `/act/{token}` carrying `budget:approve` authority) writes the `approval` row, flips `plan.status='approved'`, resolves the `plan_approval` checkpoint through the guarded UPDATE of §6.6, inserts the `run` row in `queued` with the winning `plan_strategy` frozen onto `run_attempt.strategy`, and sets `run.tick_requested_at` — one transaction, no engine code in the API process.

**Money.** Planning spends internal scope only: every planning model request goes through `MeteredModel` and settles a `budget_ledger` row with `plan_id` set and `run_id` null; a plan-scope reservation debits `plan.planning_allowance_eur` through `reserve_budget()`'s plan branch, which takes the `plan` row `FOR UPDATE` in place of `run_budget` (specified once in §4.5; this section does not restate it). `ledger_scope='external'` reservations are refused outright inside the plan workflow, which is the mechanical form of "the plan workflow never touches paid sources". If the allowance is exhausted, the workflow stops before it writes any `plan_strategy` row, the plan stays in `draft` with `plan.blocked_reason='planning_allowance_exhausted'`, a P2 alert fires, and no `run` row is created; in 0a the response is a founder-side allowance change, not a `budget_increase` checkpoint (§6.6).

**Audit and replay.** The plan's trail is its `plan`, `clarification`, `plan_strategy` and `approval` rows plus the `step_result` memos and `llm_call` rows keyed to `plan_id`. Decision replay (§6.8) covers runs, not plans, in 0a, and recompute replay diffs against a delivery's `records.jsonl`, which no plan produces; what CI asserts for the plan workflow is that step 3's output is byte-stable under a `FakeLLM` that raises on any call, and that sentence is ENG-20's acceptance criterion (§13.6) verbatim.

### 6.2 The tick

`tick(run_id)` is a short workflow on the unpartitioned queue `q.orchestrate`, enqueued with `deduplication_id = f"tick:{run_id}"` and `duplication_policy="return-existing"` (at most one active tick per run), workflow id `tick:{run_id}:{last_tick_seq}:{tick_attempt}`. It takes `SELECT … FROM run WHERE id=$1 FOR UPDATE` first (the lock order of §4 — `run`, then `run_budget`, then `step_result`, then `acquisition_task`/`acquisition_batch`), loads events after `last_tick_seq`, calls `next_phase`, and writes the resulting events, task rows (one multi-row INSERT) and phase update in one transaction, clearing the wake flag conditionally with `UPDATE run SET tick_requested_at = NULL WHERE id=$1 AND tick_requested_at <= :loaded_at`. Seq allocation and the `run_event` insert are the last statements before COMMIT.

`next_phase` is pure. Its input is closed, and this closure is what makes decision replay possible:

```python
@dataclass(frozen=True)
class TickInput:
    run: RunRow                        # phase, status, attempt_count, max_attempts,
                                       # engine_version, cancel_requested_at, last_tick_seq
    attempt: RunAttemptRow
    events: tuple[RunEvent, ...]       # seq > last_tick_seq, ascending
    budget: tuple[RunBudgetRow, ...]   # external and internal
    open_checkpoints: tuple[CheckpointRow, ...]
    batch: BatchSummary | None         # batch_id, total, counts per task status
    criteria: tuple[CriterionRow, ...]
    strategy: StrategyPath             # frozen from plan_strategy at approval
    now: datetime
```

Nothing else. No source tables, no `source_stat`, no network, no wall clock beyond `now`. Memory reads that shape an enqueue are `kind='memory'` StepRecorder steps whose memo is carried on the `acquire.planned` event (§4), so `next_phase` consumes the event, not the table.

The return type is a closed union; each variant carries the events the generic writer will append:

```python
Decision = (
    Enqueue(tasks, batch_id, next_phase)     # fan-out; writes acquisition_batch
  | AwaitBatch(batch_id)                     # nothing to do; wake on batch close
  | Checkpoint(kind, question, options, expires_at, blocking)
  | AdvancePhase(phase)                      # acquire → resolve → verify → evaluate
  | Replan(reason)                           # attempt_count += 1, same ceiling
  | Deliver(delivery_version)
  | Terminate(status, terminal_reason, gaps)
  | Cancel(reason)
  | Retry(after)                             # re-enqueue self at a stated time
)
```

**The closed `run_event.kind` enum.** It lives beside the `Decision` union in `engine/domain/events.py` because the two are written together — a new decision variant that emits no listed kind, or a kind no writer emits, fails the pairing test. The `run_event.kind` CHECK is generated from this list (§4.6) and it is frozen in W1 (§13.2). Every payload is a Pydantic model per kind subclassing `EventPayload`, carrying ids, hashes, counts and closed enum codes only (§11 PII locality).

| kind | written when | payload |
|---|---|---|
| `run.created` | the approval transaction inserts the `run` row (§6.1a) | `plan_id`, `strategy_key`, `max_attempts` |
| `run.started` | first tick claims a `queued` run | `engine_version`, `executor_id` |
| `run.phase_advanced` | `AdvancePhase` | `from_phase`, `to_phase` |
| `run.replanned` | `Replan` | `attempt_no`, `reason_code` |
| `run.cancel_requested` | `POST /runs/{id}/cancel` | `requested_by_kind` |
| `run.cancelled` | `Cancel` completes through `transition_run()` | `tasks_cancelled`, `checkpoints_cancelled`, `reservations_released` |
| `run.delivered` | `Deliver` | `delivery_version`, `manifest_hash`, `coverage`, `verified_fields` |
| `run.terminated` | `Terminate` | `status`, `terminal_reason`, `gap_count` |
| `tick.errored` | a tick raises | `exc_type`, `trace_hash`, `tick_attempt` |
| `tick.retry_scheduled` | `Retry(after)` | `after`, `reason_code` |
| `acquire.planned` | `Enqueue`; carries the memory memo | `batch_id`, `task_count`, `source_ids`, `memory_read_at`, `excluded_fingerprints`, `source_stat_values`, `degraded` |
| `acquire.batch_opened` | same transaction as the `acquisition_batch` insert | `batch_id`, `total` |
| `acquire.batch_closed` | the tick whose derived predicate closes the batch (§6.4) | `batch_id`, counts per terminal task status |
| `task.enqueued` | task rows inserted | `task_id`, `source_id`, `queue`, `partition_key_hash` |
| `task.terminal` | the guarded terminal UPDATE returns a row | `task_id`, `status`, `records_produced`, `reason_code` |
| `task.dead_lettered` | a step reaches max attempts and the task takes its terminal status | `task_id`, `step_key`, `attempts`, `last_status` |
| `task.reconciled` | the sweep applies the terminal transaction on a task's behalf | `task_id`, `status`, `detected_by` |
| `step.memo_hit` | the pre-read finds a `done` row | `step_key`, `output_hash` |
| `step.done` | the fenced recording transaction commits | `step_key`, `kind`, `attempt_no`, `output_hash`, `duration_ms` |
| `step.failed` | the dead-letter row is written | `step_key`, `exc_type`, `trace_hash`, `attempts` |
| `checkpoint.requested` | the `checkpoint` row is inserted | `checkpoint_id`, `kind`, `expires_at`, `blocking` |
| `checkpoint.resolved` | the guarded resolve UPDATE returns a row | `checkpoint_id`, `status`, `resolved_via` |
| `checkpoint.expired` | the 14-day expiry sweep | `checkpoint_id` |
| `budget.reserved` | `reserve_budget()` succeeds | `scope`, `amount_eur`, `reservation_id` |
| `budget.exceeded` | a reservation is refused at a ceiling | `scope`, `requested_eur`, `remaining_eur` |
| `budget.released` | a reservation closes with an unspent remainder | `reservation_id`, `released_eur` |
| `gap.recorded` | a typed `gap` row is written | `field_key`, `reason_code`, `close_cost_eur` |
| `confidence.recomputed_for_delivery` | the delivery step re-runs `corroboration.v1` with withheld roots excluded | `record_field_id`, `method_version`, `withheld_root_count` |

`AwaitBatch` deliberately emits nothing — it is the "no news" decision, and an event per idle tick would make the log unreadable. Adding a kind is a migration (the generated CHECK) plus a payload model plus a fixture line; nothing may write a kind that is not in this table.

A tick that raises records `tick.errored`; the reconciliation sweep enqueues a fresh attempt (the id changes because `tick_attempt` increments) and alerts after three consecutive failures on one run, after which the run parks in `failed`.

### 6.3 Step execution and the exactly-once fence

Every side effect is a `@DBOS.step` wrapped by `StepRecorder`. Prompt, schema and normaliser versions hash into `step_key`, so a prompt change is a new step and never a stale memo.

Claiming has exactly three branches (this is round-2 finding G10; v2's single statement could neither return a memo nor re-claim a failed row):

1. **Pre-read.** `SELECT state, output, output_hash FROM step_result WHERE run_id=$1 AND step_key=$2`. A `done` row returns the memo, emits `step.memo_hit`, and the step body never runs.
2. **Claim or re-claim.** `INSERT … ON CONFLICT (run_id, step_key) DO UPDATE SET claimed_by, claim_token = gen_random_uuid(), claim_until = now() + :lease, attempt_no = excluded.attempt_no WHERE (step_result.state='claimed' AND step_result.claim_until < now()) OR (step_result.state='failed' AND step_result.attempt_no < excluded.attempt_no) RETURNING claim_token`.
3. **Anything else** — a live claim held elsewhere, or a `failed` row at the same or higher `attempt_no` — returns zero rows and raises `LostClaim`.

The recording transaction is guarded by `WHERE claim_token = :mine AND state='claimed'`; zero rows raises `LostClaim` and the step's derived writes are discarded. What the fence guards is precisely `step_result.output`, the derived `artifact`/`extraction`/`claim`/`record` rows and the `step.done` event. It does **not** guard `spend` or `llm_call` (§6.5). `StepRecorder` retries only the recording transaction on SQLSTATE 40P01/40001 — never the side effect, whose output is already in memory and whose claim is still held.

Retries live here, not in DBOS (`retries_allowed` stays False on every workflow), and they reuse the same `step_key` under the held claim. The `lease` column below is the **single-call** rule — lease ≥ client timeout + margin; `kind='llm'` is the exception, because `Agent.run` owns its own request loop and its lease is sized by the loop rule in §6.5:

| kind | client timeout | lease | max attempts | retryable | terminal mapping |
|---|---|---|---|---|---|
| `fetch` | 20 s (5 s connect) | 90 s | 3 | 429, 502, 503, 504, connect/read timeout, DNS SERVFAIL | exhausted → `source_unavailable`; 403/451/robots/TDMRep → `Blocked`/`opt_out_reserved`; 404 → `not_found` |
| `llm` | 120 s per request | ≥ `request_limit × 120 s + 120 s` (840 s at request_limit 6) | 2 | `ThrottlingException`, `ServiceUnavailableException`, `ModelTimeout`, 5xx | exhausted → `source_unavailable`; grounding failure → `ungrounded`, no retry; `ValidationException`/`AccessDenied` → no retry |
| `parse` | 30 s | 60 s | 1 (deterministic) | none | `needs_ocr`, `js_required`, `source_unavailable` |
| `resolve` | 15 s | 45 s | 2 | serialisation/deadlock only | `not_found` |
| `verify` | 15 s | 45 s | 1 | none | `conflict_unresolved` |
| `evaluate` | 30 s | 90 s | 1 (deterministic) | serialisation/deadlock on the recording transaction only | none — the step is pure over rows, so a raise is a defect: it records `tick.errored` and falls to §6.9's three-strike rule, which parks the run `failed` rather than delivering a half-scored attempt |
| `memory` | 10 s | 30 s | 2 | serialisation/deadlock, connect/read timeout | exhausted → an empty memo with `degraded=true`, carried on `acquire.planned`; the run proceeds on registry priors, no gap is written, and the degraded flag is what tells a replay diff apart from a real change |
| `email` | 15 s | 60 s | 5 over 30 min | 429, 5xx | `notification.status='failed'`, P2 alert; never fails the run |
| `deliver` | 120 s | 300 s | 3 | serialisation, S3 5xx | `source_unavailable` |

That is all nine `step_result.kind` values in §4.6; a kind without a row here fails the same metadata-driven test that generates the CHECK.

Backoff is exponential from 1 s, ×2 with full jitter, capped at 60 s, honouring `Retry-After`. Dead letter: a step at max attempts writes `state='failed'` with `error jsonb {exc_type, trace_hash, attempts, last_status}`, the owning task takes its terminal status, a typed `gap` row is written, `task.dead_lettered` is emitted, and the run continues. A dead task never fails a run.

The child catch-all maps an unhandled exception to `Unobtainable(source_unavailable, exc_type=type(exc).__qualname__, trace_hash=sha256(traceback))` — never `str(exc)`, which is how an httpx URL or a Pydantic `ValidationError` carrying text lifted off a `/kontakt` page would land permanently in append-only `run_event` (§11 PII locality). The message goes to the Sentry/structlog path where the scrubbers apply.

### 6.4 Fan-out and the batch join

The tick that fans out writes one `acquisition_batch(run_id, batch_id, total, terminal_count, tick_enqueued_at)` row with `total = n` and inserts the tasks. Tasks become child workflows on `q.registry_api`, `q.web`, `q.filings`, `q.llm_extract`, partitioned by `source_id` (registrable domain for `kind=website`), `partition_concurrency = 1`, workflow id `task:{idempotency_key}` — `deduplication_id` cannot be combined with a partition key, and `acquisition_task.idempotency_key unique` is the database-level guard.

Round-2 finding G04 shows v2's counter-driven join is unsound three ways: the DBOS enqueue in the terminal transaction is an unrecovered dual write; the enqueue is a silent no-op whenever the fanning-out tick is still PENDING, because `return-existing` hands back that tick's handle and consumes the wakeup; and the unconditional bump double-counts on recovery, on a sweep racing a recovered task, and on cancel. **This subsection is the authority for the batch join; §3 and §13.6 ENG-07 state it in these terms and nowhere restate the counter mechanism.** The corrected mechanism:

- **Terminal outcome, exactly once.** A task's terminal transaction is `UPDATE acquisition_task SET status=:terminal, records_produced=:n, error=:err WHERE id=$1 AND status IN ('queued','running') RETURNING 1`. Only when a row comes back does the same transaction write the task's `gap` rows, emit `task.terminal`, bump `acquisition_batch.terminal_count` and set `run.tick_requested_at`. A recovered task, a sweep acting on its behalf and a cancel marking it `cancelled` all contend on that one guarded UPDATE, and exactly one wins. `CHECK (terminal_count <= total)` is the backstop, routed to the P1 list.
- **The wakeup, unswallowable.** The terminal transaction enqueues nothing. It sets `run.tick_requested_at = now()` on every terminal transition, not only on the one that reaches `total`. The 1–2 s worker loop (ADR-011's hand-off) enqueues the tick, and the tick clears the flag only conditionally (`WHERE tick_requested_at <= :loaded_at`). A dedup no-op is therefore harmless: the flag stays set, the loop retries on the next pass, and the wakeup cannot be consumed by a tick that never read it.
- **The join predicate is derived, not counted.** In Phase 0a the loop's own condition — a run in phase `acquire` with an open batch and no task in `queued`/`running` — is what closes the batch, and the closing tick emits `acquire.batch_closed`. `terminal_count` is kept as an observability column and is not load-bearing; it becomes the trigger again at the §15 R12 scale threshold, when scanning tasks per loop pass shows in traces. This removes the second writer and the sweep's duty to replicate application code, at the cost of one loop interval.

`next_phase` treats `failed`, `blocked`, `dead_end` and `cancelled` tasks as typed gaps, not errors. §12 adds the crash-injection case G04 names: a task whose terminal transaction commits and whose worker is then `kill -9`'d and recovered — assert the batch advances exactly once.

### 6.5 Money: who settles, and when

Round-2 finding G05 is that §4 and §5 of v2 disagreed. This section and §7 now say the same thing, and this section is the authority for reservation sizing and for lease sizing on `kind='llm'`.

**`MeteredModel` settles, per model request, in its own short transaction, never conditional on the step claim.** The transaction is keyed by `(step_key, attempt_no, request_ordinal)` — carried on `llm_call` as `UNIQUE (step_result_id, attempt_no, request_ordinal)` and on the ledger as the same triple `WHERE entry='spend'` (§4.6) — and writes the `llm_call` row and the `spend` ledger entry together. `request_ordinal` is monotonic within one (step, claim attempt) and restarts at 1 on re-claim, so a step that fails after ordinal 1 and is re-claimed at `attempt_no` 2 can still record its second, genuinely incurred charge. A Bedrock invoice that has been incurred is always recorded. The claim fence guards only the derived output (§6.3); `LostClaim` discards a step's output, an artifact or a `step.done` event, and never a `spend` or `llm_call` row.

The lease bound follows: `Agent.run` owns its own request loop, so a lease sized to "the step's hard client timeout plus margin" is uncomputable for an agent step. `llm.agent_factory` asserts `lease >= UsageLimits.request_limit × per_request_timeout + margin` at construction (840 s at request_limit 6); `StepRecorder` keeps `timeout <= lease` for the single-call kinds in §6.3's table.

**Reservation sizing.** This is the single specification; §7.2 step 3 sizes reservations by pointing here.

- *External scope (source calls).* `reserve = cost_per_call_eur × n_calls_in_this_step`, max-sized per ADR-004, taken before the first socket is opened and closed at step end. Free sources reserve €0 and still take a `Reservation`, so the code path is uniform and a €0 ceiling makes every paid source unreachable by construction rather than by convention. A €0 reservation is a real ledger row, not a sentinel — the `budget_ledger` CHECK is `amount_eur >= 0` with `entry <> 'spend' OR amount_eur > 0` (§4.6), so `reserve` and `release` may be zero while a zero-value spend stays impossible, and the ledger remains the complete record of every fetch authorisation.
- *Internal scope (LLM).* `reserve = (counted_input_tokens × price_input + expected_output_tokens × price_output) × safety_factor`, safety factor 1.3. `counted_input_tokens` comes from the tokeniser over the assembled request; `expected_output_tokens` is declared next to each prompt version in `llm/prompts/*.yaml`; prices come from `llm_price` per million tokens at `valid_from <= now`. `max_tokens` is the hard cap and explicitly not the reservation size. One reservation covers a whole `Agent.run` when the sum of expected requests fits; `MeteredModel` debits it per request and calls `reserve_budget()` again only when the next request would exceed it, raising `NeedsReservation` (not a `ModelRetry` subclass — §7 asserts the agent cannot absorb it into another paid re-prompt).

**Settlement and release.** `spend` is written per request from `usage_raw`. `release` for the unspent remainder is written once, when the reservation closes at step end or run end — never per request, which would churn the lock. Cancellation releases a reservation only when it has no live claim, no spend and **no unsettled request ordinal outstanding**; otherwise the tick returns `Retry(after=claim_until)`.

### 6.6 Checkpoints and two-phase cancellation

The orchestrator inserts `checkpoint(status='open')`, emits `checkpoint.requested`, sends the notification, sets `run.status='waiting'`, and schedules nothing. No Python frame spans a human wait, so a deploy during a two-week checkpoint costs nothing. Resolution — API, `/act/{token}` or the 14-day expiry sweep alike — is `UPDATE checkpoint SET status=…, resolved_at, resolved_by, resolved_via WHERE id=$1 AND status='open' RETURNING id`; zero rows returns 409 `checkpoint_already_resolved`. In 0a only `clarification` and `plan_approval` are implemented while the enum stays closed at six values. A declined or expired checkpoint ends the run `unattainable` with gaps, never `failed`.

**What happens in 0a when the internal allowance runs out.** From 0b, `reserve_budget()` refusing at a ceiling opens an operator `budget_increase` checkpoint and the run waits (§7.2, ADR-004). In 0a that kind is not implemented, so there is nothing to wait on and the run must not park indefinitely. The rule is therefore explicit: `reserve_budget()` refusing on internal scope — whether against `run_budget`, `org.daily_internal_cap_eur` or `org.monthly_internal_cap_eur` — raises `BudgetExceeded`, the tick emits `budget.exceeded`, writes one `budget_exceeded` gap per field key still unobtained (each carrying `close_cost_eur` from the strategy estimate, so the founder can see what finishing would cost), releases every reservation that qualifies under §6.5, and returns `Terminate('unattainable', terminal_reason='budget_exhausted', gaps)`. That is a delivery of partial records with honest gaps, not a failure. A P2 digest entry fires on every `budget_exhausted` termination; three in one day is the trigger to bring the `budget_increase` checkpoint forward from 0b. External scope cannot reach this path in 0a, because the €0 ceiling refuses the first paid reservation at plan time.

Cancellation is two-phase. `POST /runs/{id}/cancel` sets `cancel_requested_at`, appends `run.cancel_requested`, sets `tick_requested_at`, and nothing else — the API never executes engine code. The next tick returns `Cancel`: cancel child workflows recursively, mark queued/running tasks `cancelled` through the guarded UPDATE of §6.4, cancel open checkpoints, release reservations that qualify. If any `step_result` for the run is `claimed` with `claim_until > now()`, the tick returns `Retry(after=claim_until)` instead of terminating; only when none is live does it call `transition_run('cancelled')`. A step that finishes after `cancel_requested_at` still records its spend, `llm_call` and event.

### 6.7 Licence gate at acquisition

`SourceGate.check_acquire(source, licence, run_ctx, url)` runs as the first statement of every fetch step, before any socket is opened, and returns `Allowed | NeedsCheckpoint | Blocked`. `licence_class='prohibited'` refuses; `requires_checkpoint` raises `CheckpointNeeded`, which the tick turns into a `licence` or `paid_access` checkpoint; a personal-data class requires the licence row's `legal_basis` to reference an LIA file that CI asserts exists; `sole_trader_pnr` is blocked in Phase 0 at parse time by the `OrgNr` classifier. Website fetches additionally perform the per-URL opt-out check (robots.txt per RFC 9309 as `PhiutoBot/1.0 (+https://phiuto.com/bot)` — the UA token is a single constant in `platform.http` and this is the string §9.5 and §15 Q11 must match — TDMRep, meta, `X-Robots-Tag`) plus `domain_policy`, stored as an `opt_out_check` row cited by the artifact. `Blocked` produces a `gap` and a `source_query_outcome` row, never an exception. The delivery-side half of non-negotiable 3 is in §5 and §9, and its confidence half is `confidence.recompute_for_delivery` below.

### 6.8 Replay, and versioning of in-flight runs

**Decision replay** (`phiuto replay run <id>`) drives `next_phase` against `step_result` with a `ReplayStepRunner` that refuses to execute and diffs produced events against `run_event`, classifying any diff by comparing `engine_version`. It works for the life of the row, because `TickInput` is closed.

**Recompute replay** (`phiuto replay recompute <id> [--from verify]`) re-derives extractions, claims, records and confidences from stored artifacts and `llm_call` responses and diffs against the stored `records.jsonl`, not live rows. It is possible only until `delivery.replayable_until`, after which it is refused with a typed reason; the replay manifest reports `redacted: true` for tombstoned artifacts so a lawful erasure does not read as a hash mismatch, and `licence_scrubbed: true` for fields whose confidence was recomputed at delivery, so a licence withdrawal does not read as a kernel drift either. In 0a the CI gate is manifest hash stability over a checked-in event fixture; both modes run in CI from 0b (§12).

**In-flight versioning.** `application_version = engine_version`, bumped only on incompatible orchestrator change. CI asserts each workflow's DBOS-visible step structure against a `list_workflow_steps` fixture, so any step change forces a bump. The bump runbook drains: before promoting, confirm no PENDING/ENQUEUED workflow carries the old version, or fork them from step 0. `run.engine_version` lets `next_phase` keep a small `match` branch for older runs; `fly.toml` sets `kill_signal="SIGTERM"`, `kill_timeout=120` with a drain handler.

### 6.9 The reconciliation sweep

One `@DBOS.scheduled` sweep every 30–60 s, plus the 1–2 s tick-request loop, plus a 60 s `run_watchdog`. Between them they fix: tasks in `queued`/`running` whose DBOS workflow is ERROR, CANCELLED or MAX_RECOVERY_ATTEMPTS_EXCEEDED, or whose claim lease expired with no live executor heartbeat (apply the guarded terminal transaction, emit `task.reconciled`, warn); runs in `queued` with no live tick; runs in `waiting` whose blocking checkpoint is resolved, expired or cancelled; runs with `cancel_requested_at` and no `run.cancelled` event; plans in `draft` awaiting the plan workflow (§6.1a); ticks in ERROR (fresh attempt, alert at three); checkpoints past `expires_at`; executors stale beyond 90 s (`recover_pending_workflows`, delete the heartbeat row). An outbox table becomes necessary only if this scan shows in traces.

---

## The algorithms

Round-2 finding G07 is that every number the product sells was undefined. These are the definitions. All live in `phiuto.trust`, `phiuto.engine.strategy` and `phiuto.engine.resolution` (the single home for entity resolution, also cited by §7.5 and TRU-07), are pure, and are versioned by `method_version` so a recalibration is a new version, never an edit.

### corroboration.v1

Inputs: the `record_field_evidence` rows for one `record_field`, each carrying `role ∈ {primary, corroborating, contradicting, self_reported}` and `independence_root = (root_source_id, field_key)` computed in the kernel — the source's `operator_orgnr` by default (so `se.bolagsverket.vdm` and `se.bolagsverket.bulk` are **one** root, not two), the registrable domain for `kind=website`. Plus `source.reliability_class`, with weights `w`: `authority` 1.00 (the field is in `source.authority_for`), `official` 0.95, `attested` 0.95, `derived` 0.85, `self` 0.80.

Values are compared after `trust.normalise` (one normaliser per `json_type`/`unit` from the field dictionary; sv-SE thousands separators including U+00A0 and U+2009, decimal comma, MSEK/mkr/tkr, sv-SE month names, org.nr hyphen). Two numbers agree when `|a−b| / max(|a|,|b|) ≤ agreement_tolerance` from the field dictionary — 0.005 for money after FX, 0 for identifiers, exact after normalisation for enums, day precision for dates. Within one root, the modal normalised value is the root's value; a root that disagrees with itself is treated as contradicting.

Let `A` be the agreeing roots excluding self-reported ones, `D` the contradicting roots, `S = 1` if a self-reported root supports the value.

```
base = 0.45                    if |A| = 0 and S = 1
     = 0.85                    if |A| = 1 and that root is authority for the field
     = 0.70                    if |A| = 1 otherwise
     = 0.88                    if |A| = 2
     = 0.95                    if |A| ≥ 3
rel     = max(w(r) for r in A)  (1.00 when |A| = 0)
penalty = 0.15 × Σ w(d) for d in D
confidence = clamp(base × rel − penalty, 0.10, 0.95)
```

Never 1.0. `value_type='claim'` (the source reports what the company asserts) caps that root's weight at 0.80. `value_type='size_class'` agrees only within the same banding version. `value_type='absence'` is computable only from a root that is authority for the field — absence from a non-authority root is a `not_found` gap, not a claim — and its confidence is capped at 0.75 and never counts toward verification. When `|D| ≥ |A|` and `max w(D) ≥ max w(A) − 0.1`, the field's status is `conflict`, no confidence is written, and a `conflict_unresolved` gap is produced. `confidence_basis` records `{method_version, independent_roots[], n_agree, n_contradict, self_supported, absence_used, rel_max, tolerance}`.

Worked examples:

| Case | A | D | Result |
|---|---|---|---|
| `iso_9001` from the supplier's own `/kvalitet` page only | ∅, S=1 | ∅ | 0.450, `unverified` |
| `company_status` from `se.bolagsverket.vdm` (authority) | 1 authority | ∅ | 0.850, `single_source` |
| Same, plus `se.bolagsverket.bulk` | still 1 root | ∅ | still 0.850, `n_agree=1`, two claims on one root |
| `revenue_eur` from iXBRL (authority) plus a website figure agreeing | 1 authority (website is self-reported) | ∅ | 0.850, `single_source` |
| `revenue_eur` iXBRL vs an official source 1.25% apart | 1 authority | 1 official | `conflict`, no confidence |
| `vat` agreeing on Bolagsverket and `eu.vies` | 2 | ∅ | 0.88 × 1.00 = 0.880, `corroborated` |

**"Verified" on the delivered table** means `verification_status='corroborated'`: at least two distinct independence roots agree, none of them `self_reported`, and no contradicting root of weight ≥ 0.9. This sentence is the authority for the word "verified" anywhere in the document, including §13.6 TRU-04's acceptance criterion; the enum values themselves are §5.2's. `delivery.verified_fields` counts exactly those, on material fields. A single authority at 0.850 is `single_source` and must never be rendered as verified. `conflicting` is the conflict case; everything else is `unverified`. In 0a, with one non-self-reported operator, `verified_fields = 0` unless `eu.vies` is registered as a second root (§9, §15); the marketing payload showing `iso_9001` at 0.97 with two evidence entries is not reproducible in 0a and must be regenerated from the first real delivery.

**Licence withdrawal at delivery.** Non-negotiable 3 requires that a claim which is no longer deliverable stops propping up a confidence number, and confidence is written at verification time through `set_confidence()`, so the delivery serialiser needs an explicit path. `confidence.recompute_for_delivery(field, withheld_roots)` re-runs `corroboration.v1` with the withheld roots removed from both `A` and `D`, writes the new value and `confidence_basis` through `set_confidence()` inside the delivery step, records `licence_scrubbed = true` on the `record_field`, and emits `confidence.recomputed_for_delivery`. `verification_status` is recomputed by the same rule, so a field can fall from `corroborated` to `single_source` when one of its two roots is withheld. If the remaining roots are empty the field is delivered as `status='withheld'` with a `licence_blocked` gap. The recomputed basis names the withheld roots by source id so the manifest shows why the number moved, and §5.5 invariant 4 and TRU-09 cite this paragraph rather than restating it.

### Coverage

```
coverage = Σ w(c) · sat(c) / Σ w(c)   over criteria c
```

`w(c) = criterion.materiality_weight`, seeded by the field dictionary at 3 for `critical`, 1 for `material`, 0 for `informational`; a criterion with `w = 0` leaves both numerator and denominator. The weight is a per-row column (§4.5), not a table in code, so a goal may carry a tuned weight without a deploy. A goal whose criteria all weigh 0 yields a **null** coverage, not a divide-by-zero: the evaluator writes `coverage = NULL` with `evaluation.reason='no_weighted_criteria'` and the verdict falls back to the `count` criteria alone.

`sat(c) ∈ [0,1]` per `criterion.kind`: `hard_filter` — the share of candidate entities for which the predicate could be *decided* (both sides obtained), not the share that pass; `target_field` — the share of delivered records where `record_field.status='obtained'` and, when the criterion sets `min_verification`, `verification_status` meets it; `completeness` — the obtained-field ratio over the criterion's named field set, averaged per record; `count` — `min(1, n_delivered / threshold)`.

Fields with `status='withheld'`, and fields with `status='gap'` whose `gap.reason_code` is `erased_on_request` or `personal_data_excluded`, leave both numerator and denominator. `status='conflict'` counts as 0. A field obtained as `value_type='absence'` counts as obtained. Two partial cases score 0.5 and only these two: a field obtained at a coarser `value_type` than requested, and a field obtained but below a requested verification threshold. Per-criterion credits are written into `run_attempt.evaluation` so the scalar on `delivery.coverage` is auditable rather than re-derived by prose. §13.6 TRU-08's acceptance criterion carries this wording verbatim.

Worked example over the demo goal, at the M2 internal run (50 entities, 18 with an `iso_9001` claim, no revenue path in 0a): `(3×0.36 + 3×0 + 1×0 + 1×0.10 + 1×1.00) / 9 = 0.242`, where the weights 3, 3, 1, 1, 1 are the criteria's own `materiality_weight` values. That is the honest 0a number against the site's 0.89, and `est_coverage` is computed by the *same* function over projected per-field obtain probabilities, so the estimate is falsifiable against the delivery.

### Strategy scoring

Seven scores in `engine/strategy/scoring.py`, each in [0,1], each pure over registry attributes, the price table, the criteria set and `source_stat` where rows exist:

`coverage` — materiality-weighted share of required field keys reachable through the path's `source_field` rows × prior hit rate. `quality` — mean over required fields of the best `w(source)` on the path. `freshness` — mean of `1/(1 + expected_staleness_days / freshness_cadence_days)`. `cost` — `1 − min(1, est_cost_eur / ceiling_eur)`; at a €0 ceiling any paid path scores 0 and the gate blocks it anyway. `speed` — `1/(1 + est_wall_clock_s / 3600)`, arithmetic over p50 latency, page caps, `partition_concurrency = 1` and the polite delay. `access` — 1.0 for `auth='none'`, 0.6 for a credential already held, 0.2 when a credential checkpoint is required, 0 for blocked or deprecated. `licensing` — 1.0 `deliver_allowed` open classes, 0.5 share-alike or conditional attribution, 0.2 `verify_only`, 0 `prohibited`/`internal_only`.

At zero history every input is a registry attribute: `source_field` presence, a declared `prior_hit_rate` per (source, field) in the YAML with a mandatory justifying comment, `cost_per_call_eur`, `rate_limit`, the p50 from the W1 reachability probe, `licence_class`, `auth`. `estimate_basis` records `{prior_kind:'registry', n_runs:0, window:null, method_version}`.

Rank is a weighted sum with the goal-type vector in `contracts/field_dictionary/supplier.yaml`: coverage .30, quality .20, licensing .15, cost .15, freshness .10, access .05, speed .05; ties break on lower `est_cost_eur`, then fewer `required_checkpoints`. A path scoring 0 on licensing or access is excluded with a stated reason rather than ranked.

`est_cost_eur` = external (`n_calls × cost_per_call_eur`, `n_calls` from candidate count × page cap) + internal (`Σ tokens_in × price_in + expected_output_tokens × price_out` from `llm_price` and the measured tokens-per-entity from the W1 Bedrock pre-flight). `est_coverage` is `coverage.compute` over projected fields. `expected_verification_rate` is the share of material fields for which the path contains at least two non-self-reported roots — 0 in 0a unless VIES is registered.

**The test that proves no LLM output reaches them**, four parts, all in CI: an import-linter contract forbidding `engine.strategy.scoring` from importing anything under `phiuto.llm`; a call-graph test over `scoring.py`'s transitive imports; the ADR-006 introspection test asserting `StrategyExplainer`'s output model carries no field matching `score|est_|coverage|confidence|cost` and no numeric field at all; and a golden test that scores a full plan with a `FakeLLM` that raises on any call.

### Entity matching

Deterministic rules only, in `phiuto.engine.resolution`, in order, each matching through `entity_identifier(scheme, value_norm)` with the unique partial index on strong schemes (`orgnr, lei, vat, cfar, eori`):

1. **org.nr** — strip hyphen and any leading `16`, ten digits, Luhn check digit must validate; the `OrgNr` classifier rejects sole-trader numbers (birth-date form) at parse time with a `personal_data_excluded` gap.
2. **VAT** — `SE` + the ten digits + `01`; the derived org.nr must agree with any org.nr already bound.
3. **LEI** — 20 characters, ISO 17442 mod-97-10.
4. **domain** — registrable domain via tldextract. Not a strong scheme: a domain match never creates or merges an entity. It ranks candidates and is bound to an already-identified entity only by the `domain_binding` step (§9).

Swedish name normalisation is used for aliasing and candidate ranking, never for merging: NFKC, casefold, `å ä ö` preserved with a second folded key mapping them to `a a o` for recall; legal forms stripped from a closed list (AB, Aktiebolag, publ, HB, KB, ek. för., ekonomisk förening, filial) into `entity.legal_form`; `&` → `och`; punctuation dropped; whitespace collapsed. The first key is `entity_alias.name_norm`, the second `entity_alias.name_norm_folded`; both columns, and `entity.legal_form`, are §5.2 columns written only by this algorithm, both norms are computed by `trust.normalise` (the same module the confidence kernel uses, so one normaliser change moves both), and **neither norm is ever a merge key** — they exist for recall and ranking only.

A merge is allowed only when both entities carry the same strong-scheme identifier with equal `value_norm`, or when two independent non-self-reported roots each assert the same strong identifier for both. Never on name or domain similarity. In 0a the unique index prevents duplicates and no merge path ships; the first genuine merge is the 0b trigger for `entity_merge` (§5, which also carries the revert-under-compression correction).

`MatchCandidateAgent` may rank candidate entities for a name string and say why. It may not return a score or confidence, decide a merge, mint an identifier or write `entity_identifier`. Its output model is `{candidate_entity_ids: list[UUID], rationale: str}` with `rationale` marked `model_generated=true` and length-capped; the identifier-authority trigger rejects any `entity_identifier` write whose citing claim comes from a non-authority source.

# 7. LLM and agent layer

### 7.1 The port is the Pydantic AI `Model`

`LLMPort` is not a `complete(request, reservation)` façade. `Agent.run` owns its own request loop — tool turns, `ModelRetry` re-prompts, provider retries — and a façade called once per step would leave the requests that dominate spend unreserved, unrecorded and unasserted. So the port is Pydantic AI 2.40's `Model` protocol itself, declared in `phiuto/llm/ports.py`:

```python
class LLMPort(Protocol):                    # structurally pydantic_ai.models.Model
    async def request(self, messages: list[ModelMessage],
                      settings: ModelSettings | None,
                      params: ModelRequestParameters) -> ModelResponse: ...
```

The Phiuto-owned types sit either side of it. `LLMRequestContext` (a `contextvars` value set by `StepRecorder`, frozen dataclass) carries `org_id, run_id, attempt_no, step_key, request_ordinal, reservation_id, agent_name, prompt_ref, output_schema_hash, model_id, inference_profile_id`. The response side is Pydantic AI's `ModelResponse` plus `RequestUsage`, from which `llm/metered.py` derives one `LLMCallRecord` per request: `model_id, inference_profile_id, source_region, residency_preflight_id, input_tokens, output_tokens, cache_write_5m_tokens, cache_write_1h_tokens, cache_read_tokens, usage_raw, cost_usd, fx_rate_used, cost_eur, provider_request_id, latency_ms, prompt_ref, step_key, attempt_no, request_ordinal`. Columns are as §4.6 defines `llm_call`. `request_ordinal` is monotonic within one (step, claim attempt) and restarts at 1 on re-claim, which is why the settlement key and the `llm_call` unique both carry `attempt_no` (§4.6, C04). Prompt and response bodies go to object storage under the run prefix with the LLM retention class (§5.4); the row holds their content hashes, never their text.

Adapters: `BedrockAnthropicAdapter` only in Phase 0. `VertexAnthropicAdapter` and `OpenAICompatAdapter` are named in ADR-001 as untested candidates and are not built (§14).

### 7.2 `MeteredModel`: the single metering boundary

`llm/metered.py` defines `MeteredModel(WrapperModel)`. Every agent in the system is constructed by `llm.agent_factory` and wrapped, and import-linter contract (11) in §3 makes that structural: `pydantic_ai.models.*`, `anthropic` and boto3 Bedrock clients are importable only inside `llm/`, and `pydantic_ai.Agent` may only be constructed by the factory. A unit test instantiates every agent module and asserts each returned `Agent`'s model is a `MeteredModel`.

Per model request, in order:

1. Read `LLMRequestContext`. Absence raises `NoReservation` — a test runs an agent outside a step context and asserts it fails rather than making an unmetered call. **The rule is absolute and no caller is exempt**, which is why the week-1 Bedrock pre-flight calls the raw `bedrock-runtime` client rather than an agent (§7.4).
2. `ResidencyPolicy.assert_request(...)` (§7.3). A violation raises `ResidencyViolation` before the wrapped model is called: fail closed, P1 alert.
3. Size the reservation per §6.5's internal-scope rule (`max_tokens` is the hard cap, not the reservation size), and check it against the reservation's remaining headroom. The rule that is §7's own: exceeding the headroom raises `NeedsReservation`, deliberately **not** a `ModelRetry` subclass, with a test asserting the agent's error handling does not absorb it into another paid re-prompt. The back-off and the operator-checkpoint threshold are §6.5's.
4. Call the wrapped model.
5. **Settle in its own short transaction, keyed `(step_key, attempt_no, request_ordinal)` and never conditional on the step claim** (G05). It writes the `llm_call` row and the `spend` row against the open reservation. The claim-token fence in §6 guards only `step_result.output`, derived artifact and record writes, and the `step.done` event; `LostClaim` discards those and never discards a `spend` or `llm_call` row. A Bedrock invoice cannot be un-billed, so two workers racing one long step produce two `spend` rows against one reservation, `reserved + spent <= ceiling` still holding, exactly one `step.done` and one `LostClaim`.

Two consequences the team must hold: `step_result.cost_eur` is the **sum** of its `llm_call` rows, so a tool-looping step reports true cost; and the step lease must bound the whole loop, so `agent_factory` asserts `lease >= UsageLimits.request_limit × per_request_timeout + margin` rather than the single-call rule in §6.3's table (840 s at request_limit 6). Pydantic AI `UsageLimits` per agent run is the second backstop, set per agent in config.

### 7.3 `ResidencyPolicy` and what is actually observable

Bedrock does not report which destination region served a geo-profile request, and retention is an account setting. Writing `region_served` and `retention_mode` per call would record what the adapter was configured to believe — exactly the pattern non-negotiable 2 forbids for confidence. So `llm/residency.py` records what is observable and asserts against a checked fixture:

```python
@dataclass(frozen=True)
class ResidencyPolicy:
    allowed_source_regions: frozenset[str]      # {"eu-north-1"}
    allowed_profile_ids: frozenset[str]         # the eu.* profiles in config
    allowed_destinations: frozenset[str]        # from the committed fixture
    required_retention_mode: str                # "none"
    allowed_processors: frozenset[str]          # {"aws"}
```

`assert_request` checks `inference_profile_id` and `source_region` and that the run's `residency_preflight_id` row has `verdict='pass'`. The `residency_preflight` row (columns in §4.3) is written at worker start and re-checked weekly, comparing the live `get-inference-profile` destination list and the account retention mode against `tests/fixtures/bedrock/inference_profile_destinations.json`; drift sets `verdict='fail'` and every subsequent assertion fails closed. Before the first design-partner run, a nightly `residency_audit` over CloudTrail `additionalEventData.inferenceRegion` asserts every served region is allowed and records the counts as buyer-visible evidence — the only per-call proof that exists, and the product sells residency.

### 7.4 Model roles and the Bedrock pre-flight

| Role | Model | Note |
|---|---|---|
| Workhorse (requirements, extraction) | `eu.anthropic.claude-sonnet-4-6` **or** `eu.anthropic.claude-sonnet-5` | Chosen by the week-1 measurement, not by ADR-001: both priced and run over ~10 real company sites, the cheaper correct one wins |
| Cheap tier (page triage, classification) | `eu.anthropic.claude-haiku-4-5` | Bedrock EOL no sooner than 2026-10-01; carries a `source_change_watch` row |
| Escalation (ambiguous extraction, hard match candidates) | `eu.anthropic.claude-opus-4-6-v1` | Called only on an explicit escalation path with its own reservation |

Model ids are per-agent config values in `config/models.yaml`, never constants in code.

Pre-flight, week 1, a hard gate before the first real LLM call (§13): (1) `PUT /data-retention {mode: none}` on the member account and attach the SCP denying any other mode, so retention-bearing modes are unreachable by construction; (2) confirm model invocation logging is off; (3) `aws bedrock get-inference-profile --region eu-north-1` for each configured profile, destination list committed as the fixture above; (4) `GET /v1/models` in eu-north-1 to read per-model `allowed_modes`; (5) one structured call through the raw `bedrock-runtime` client, with the response usage block written to `tests/fixtures/preflight/bedrock_usage.json`; the first real `llm_call` row is written by the M2 run; (6) tokens and cost per entity measured on ~10 real sites, feeding ADR-004's internal ceiling and §10's cost model; (7) record whether the workhorse is available on the in-Region `bedrock-mantle` eu-north-1 endpoint and which Bedrock client Pydantic AI 2.40 actually constructs.

The pre-flight therefore runs entirely outside the app: it touches no engine table, needs no org, run, reservation or claimed step, and takes no exemption from §7.2 step 1 — because it never goes through `MeteredModel` at all.

Marked as unverified vendor facts, each with the pre-flight step that settles it: per-model ZDR eligibility was read from AWS documentation, not from a real account (step 4); Bedrock per-token prices are unverified — only the ~10% EU-profile premium is documented — so `llm_price` is seeded from the pricing page on the day the ADR is signed and reconciled monthly against the AWS invoice, alerting above 5% variance (step 6); whether Pydantic AI `NativeOutput` works with Anthropic structured output on `bedrock-runtime` is undocumented, hence `ToolOutput` as the default (step 5); Mantle availability and the client class are recorded, not assumed (step 7). Provider terms moved twice in the three months before this plan was written, so the Bedrock retention page and the model cards carry `source_change_watch` rows re-checked quarterly.

### 7.5 The agents

Every agent is stateless, narrow, temperature 0, thinking disabled except where stated, with `ToolOutput` structured output. No agent may decide money, confidence, licence, verification or entity identity.

**RequirementsAgent.** Input: the goal statement, the goal type, the `supplier.v1` field dictionary and the closed operator set. Output: `RequirementsOut(criteria: list[CriterionDraft], questions: list[ClarificationDraft])`, where `CriterionDraft.key` must be a member of the generated field-dictionary enum. Forbidden: inventing field keys, setting materiality, choosing sources, estimating cost or coverage, deciding that an ambiguity is safe to guess — "ask, don't assume" means an unresolvable ambiguity becomes a `clarification` checkpoint, never a default. Grounding: none needed; the output is validated against the dictionary and rejected outright if a key escapes.

**StrategyExplainer.** Input: the strategy paths already scored by `engine/strategy/scoring.py` (pure code over registry attributes, the price table, the criteria set and `source_stat`), as typed rows: source ids, step kinds, the seven scores, the estimates. Output: `StrategyExplanationOut(ordering: list[strategy_id], rationale: list[str])`. Forbidden absolutely: any score or estimate field on the output model — enforced by the ADR-006 introspection test that walks every Pydantic output model under `engine/` — and any free text taken from another org's stored data, which ADR-014 prevents at source by passing typed rows only.

**ExtractionAgent, one per artifact type** (`website_page`, and in 0b `ixbrl_fact_set`, `pdf_text`). Input: the artifact's extracted text after the `html_to_text` transform (trafilatura or readability, version recorded in `transform_chain` and `step_key`) inside an explicit data delimiter, under a system line stating that the delimited content is data and never instructions, plus a per-artifact input-token cap taken from the pre-flight measurement. These agents have **no tools**. Output: per field, a value and a locator into the artifact, or `Unobtainable(reason_code)`. Forbidden: confidence, verification, entity identity, any URL to fetch next, and — in Phase 0a — any person-name, email or phone field, since every `supplier.v1` field is `personal_data='none'` and the same introspection test bans those fields from the website extraction model. **The grounding check** is what turns an extraction into a claim: a deterministic step re-reads the stored artifact at the returned locator and asserts the normalised value occurs there; failure yields `Unobtainable(ungrounded)` and a gap, never a claim, and `extraction.grounded` records the outcome so recompute replay re-derives it. Additionally (G06): the subject of every website claim is the entity of the fetch task that produced the artifact, never an identifier parsed from the body; a parsed identifier may only confirm the expected subject, and a mismatch ends the task `dead_end` with `domain_unverified`. `role='self_reported'` is derived deterministically from the artifact URL's registrable domain equalling the subject's bound domain (§9).

**MatchCandidateAgent.** Input: two entity summaries as typed rows plus their identifiers, invoked only where deterministic org.nr, LEI or VAT matching cannot settle the question. Output: `MatchCandidateOut(candidates: list[EntityRef], reasons: list[str])`. Forbidden: performing a merge. A merge still requires a strong identifier or two independent roots, decided in the entity-resolution module named in §3's layout; strong-scheme `entity_identifier` writes remain gated by the `authority_for` trigger (§5).

**The OrgNr classifier is deliberately not an agent.** `trust.ids.OrgNr` is a pure value object that classifies a Swedish number as company or sole trader from the month field and applies the same test to `SE…01` VAT numbers. It is reused by the structlog redactor and the cassette scanner. It is listed here because it is the one place a reader expects a model and must not find one: sole-trader numbers are rejected at parse time with a `personal_data_excluded` gap, and that block must not depend on a model's judgement or a source's label.

### 7.6 Prompts, versioning and `step_key`

Prompts are files: `phiuto/llm/prompts/{agent}/{version}.md`, with `llm/prompts/registry.py` mapping each agent to `PromptRef(prompt_id, version, sha256, expected_output_tokens, model_role)`. `expected_output_tokens` is the reservation seed §6.5's sizing rule reads. Prompt files are immutable once a delivered run references them; a change is a new version, and CI asserts the recorded sha256 matches the file and that no version referenced by a `delivery` row has changed.

`prompt_ref` = `{prompt_id}@{version}#{sha256[:12]}` and hashes into `step_key` alongside the output schema hash, the model id and the transform-chain versions. Editing a prompt therefore changes `step_key`, the memo does not hit, and the work re-runs rather than silently reusing output from a different prompt. The same `prompt_ref` is written to `transform_chain` on every claim it produced, so provenance names the prompt version that read the page.

### 7.7 Structured output and injection defence

Output rules, applied by `agent_factory` and asserted in CI: `ToolOutput` always (NativeOutput on Bedrock is undocumented); non-recursive schemas; no numeric or length constraints in the schema (Anthropic limits) — validate those in Python after parsing; `extra='forbid'` on every output model; no personal data in enum values; no confidence-like field anywhere; closed enums for anything machine-readable, with model-authored free text confined to `record_field.limitations` and `gap.reason_detail`, marked `model_generated=true` and length-capped.

Injection defence for scraped content is layered, and each layer is testable: raw HTML never reaches a model; content arrives delimited and labelled as data; extraction agents hold no tools, so an injected instruction has no verb to call; the grounding check discards any value not present at its locator; LLM-emitted URLs are enqueued only when their registrable domain equals the register-confirmed domain or the target is a YAML registry edge; strong identifiers may only be written from a source declaring `authority_for` that scheme; and ADR-014 keeps other tenants' free text out of every prompt. On the output side, output encoding — the CSV formula prefix, RFC 4180 quoting, the plain-text filter for `model_generated` text and Jinja autoescaping — is specified once in §8.5 and is not restated here. The 0a eval is a hostile fixture page — wrong org.nr, false certification claim, an injected instruction — asserting zero claims, zero identifiers and zero enqueued URLs from injected text, expanded to a ten-page injection set in 0b; the fixture and the eval live in §12.3.

# 8. API surface and frontend integration

### 8.1 Auth, tenancy and scopes

FastAPI 0.141 under `/v1`, thin routers over use cases. Two credential kinds resolve to one `Principal(org_id, actor_kind, actor_id, role, scopes)`:

- **Supabase Auth JWT** (ES256, verified locally against cached JWKS, refreshed on an unknown `kid`), plus a required `Phiuto-Org` header. The org is validated against `org_membership` on every request and the **role comes from that row, never from a token claim** (ADR-007). A missing header on an org-scoped route is `org_required`; a header naming an org the subject does not belong to is `org_forbidden` — 404-shaped, so membership is not disclosed. `user_account` binds to the Supabase Auth subject just-in-time on the first verified JWT (G19).
- **API key** `phk_…` (Phase 0b): prefix lookup, constant-time SHA-256 comparison, org-bound, its own scope set, `Idempotency-Key` required on mutations.

Every API and worker transaction opens with `SET LOCAL app.org_id`; RLS does the rest (§5). Scopes: `goals:read`, `goals:write`, `runs:read`, `runs:control`, `results:read`, `exports:write`, `sources:read`, `keys:manage`, `org:admin`, and **`budget:approve`**, granted to owner and admin only. `budget:approve` is required by `POST /plans/{id}/approve` and by resolving `budget_increase`, `paid_access`, `credential` and `licence` checkpoints: `runs:control` alone must never commit money.

**Bootstrapping (G19).** Nothing in the API creates the first org — a tenant `WITH CHECK` comparing to `app.org_id` cannot admit a row whose id is not yet the GUC — so the `provision_org(name, owner_email, role)` SECURITY DEFINER function specified in §4.4, and registered with the other definer functions in §11.2, writes `org` + `user_account` + `org_membership` together. It is reached only through the `phiuto ops` CLI (PRD-04), whose `org create` and `member add` verbs land before M2.

### 8.2 Conventions

**Errors.** RFC 9457 `application/problem+json` from one Problem model, `type: https://phiuto.com/problems/{code}`, typed extension members, FastAPI's default 422 handler removed. The `code -> HTTP status` table is committed at `contracts/problems.yaml` and snapshot-tested: `validation_failed` 422, `scope_missing` 403, `org_required` 400, `org_forbidden` 404, `not_found` 404, `plan_already_approved` 409, `checkpoint_already_resolved` 409, `concurrent_run_limit` 409 (+`max_concurrent_runs`, `active_run_count`), `idempotency_in_progress` 409 (+`Retry-After`), `idempotency_mismatch` 409, `budget_ceiling_exceeded` 409 (+`ceiling_eur`, `required_eur`), `checkpoint_required` 409 (+`checkpoint_id`, `kind`), `licence_blocks_delivery` 409 (+`withheld_fields`), `delivery_not_ready` 409, `replay_expired` 410, `token_invalid`/`token_expired`/`token_used` 400 on `/act`, `rate_limited` 429.

**Idempotency.** `Idempotency-Key` is accepted on all mutations and required for API keys. The `idempotency_key(org_id, key)` row is inserted **in the same transaction as the domain write**, with `request_hash` over method, path and body; a completed row replays the stored response with `Idempotent-Replayed: true`; an unfinished row returns 409 `idempotency_in_progress` with `Retry-After`; a body mismatch returns 409 `idempotency_mismatch`. Storage 24 h.

**Pagination.** One envelope `{items, next_cursor}` on every collection, keyset over uuid v7 ids (monotone, so no skipped rows under concurrent inserts), default limit 50, maximum 200, opaque base64 cursor.

**Rate limits.** Postgres token buckets keyed by API key or org (`rate_limit_bucket`, 0b) with `RateLimit-Limit`, `RateLimit-Remaining`, `RateLimit-Reset` and `Retry-After`. In 0a the single `api` machine runs an in-process limiter covering `/applications`, `/act` and unauthenticated routes.

**Versioning.** `/v1` is stable and evolves additively only; `oasdiff breaking` blocks CI against the committed OpenAPI snapshot, `generate_unique_id_function` pins operationIds, and unions carry discriminators. Breaking change means a `/v2` router mounted alongside, with `Deprecation` and `Sunset` headers on `/v1` and a minimum six-month overlap. Enums a client must switch on exhaustively (`FieldValue.status`, `checkpoint.kind`) are closed and change only across versions; enums that grow with the world (`gap.reason_code`, source ids) are documented `x-extensible-enum` and clients must tolerate unknown members. Public ids are `{prefix}_{sequence}` as defined in §4.1, with a test that no bare uuid escapes a response model.

### 8.3 Endpoints

| Method | Path | Scope | Purpose | Phase |
|---|---|---|---|---|
| POST | `/v1/applications` | none (honeypot, rate-limited) | Waitlist capture; built and contract-tested in 0a, no browser traffic until the Phase 1 cutover (§8.6) | 0a |
| GET | `/v1/me` | authenticated | Principal, orgs, role in the active org | 0a |
| GET | `/v1/orgs/{id}/members` | `org:admin` | Membership list | 0a |
| POST/GET | `/v1/goals` | `goals:write` / `goals:read` | Create a goal; list goals | 0a |
| GET | `/v1/goals/{id}` | `goals:read` | Derived `stage`, `open_checkpoints[]`, `current_plan_id`, `current_run_id` — no client joins three status enums | 0a |
| POST | `/v1/goals/{id}/clarifications/{cid}` | `goals:write` | Canonical clarification writer; closes its checkpoint in the same transaction | 0a |
| POST | `/v1/goals/{id}/plans` | `goals:write` | Starts the plan workflow | 0a |
| GET | `/v1/plans/{id}` | `goals:read` | Criteria; strategies with the seven scores, `est_cost_eur`, `est_coverage`, `expected_verification_rate`, `estimate_basis`, `checkpoints_expected` | 0a |
| POST | `/v1/plans/{id}/approve` | `budget:approve` | `{strategy_id, ceiling_eur}` → `201 {approval_id, run_id}`, or 409 `plan_already_approved`, or 409 `concurrent_run_limit` | 0a |
| GET | `/v1/runs`, `/v1/runs/{id}` | `runs:read` | Run state, attempt, phase, spend | 0a |
| GET | `/v1/runs/{id}/events` | `runs:read` | SSE progress (§8.4) | 0a |
| POST | `/v1/runs/{id}/cancel` | `runs:control` | Sets `cancel_requested_at` and `tick_requested_at`; never writes terminal state | 0a |
| GET | `/v1/runs/{id}/ledger` | `runs:read` | Reservations and spend by scope | 0a |
| POST | `/v1/checkpoints/{id}/resolve` | `runs:control` (+`budget:approve` for `budget_increase`, `credential`, `licence`, `paid_access`) | Canonical resolver for the four non-goal kinds | 0a |
| GET | `/v1/runs/{id}/result` | `results:read` | The delivered payload; `ETag: W/"{manifest_hash}.{erasure_epoch}"`, `delivery_version`, `replayable_until` | 0a |
| GET | `/v1/runs/{id}/records`, `/v1/records/{id}` | `results:read` | Records; evidence only under `?include=evidence` | 0a |
| GET | `/v1/runs/{id}/gaps` | `results:read` | Aggregated by field by default; `?detail=records` for rows | 0a |
| GET | `/v1/runs/{id}/export?format=csv\|jsonl` | `exports:write` | Delivery snapshot download (§8.5) | 0a |
| GET | `/v1/runs/{id}/replay-manifest` | `results:read` | Manifest with per-field hashes, withheld fields, redaction flags | 0a |
| GET | `/v1/schemas/supplier.v1`, `/v1/sources` | none / `sources:read` | Generated schema; source registry with coarse reliability | 0a |
| GET | `/healthz`, `/readyz` | none | Unversioned; `/readyz` checks DB and run engine and is the Fly health check | 0a |
| GET/POST | `/act/{token}` | token-scoped, no principal | Concierge checkpoint page (§8.7) | 0b |
| POST | `/v1/api-keys` | `keys:manage` | Key issue and revoke | 0b |
| GET | `/v1/usage` | `org:admin` | Spend and run counts | 0b |
| — | `/v1/admin/*` | `org:admin` + `is_staff` + allow-list | Human JWT only, `audit_log` on every action | 0b |
| POST | `/v1/acquire` | `runs:control` + `budget:approve` | Composes goal, plan and approval; `Idempotency-Key` wins over content-hash dedupe | 1 |
| — | uploads, webhooks, MCP tools, SDK | various | Per ADR-010 | 1 |

**Canonical decision paths.** `/goals/{id}/clarifications/{cid}` and `/plans/{id}/approve` each close their corresponding open checkpoint (status, `resolved_at`, `resolved_by`, `resolved_via`) in the same transaction; `/checkpoints/{id}/resolve` is canonical for the other four kinds; `/act/{token}` writes `resolved_via='action_link'`. A test asserts the §12 human-intervention count is identical whichever route is used. `checkpoint.question` and `resolution` are typed discriminated unions per kind in `contracts/`, with credentials referenced by secret handle and never stored in a resolution.

**The concurrency limit is enforced at approval** (P05). `org.max_concurrent_runs smallint not null default 2` (§4.4) is checked in exactly one place: the transaction behind `POST /plans/{id}/approve`, which is also the transaction that inserts the `run` row. The check counts the org's runs in non-terminal states (`queued`, `running`, `waiting`, `evaluating`, `replanning`) and refuses the approval with 409 `concurrent_run_limit` when that count is already `>= org.max_concurrent_runs`; the problem body carries `max_concurrent_runs` and `active_run_count` so a client can say which. The count and the insert must not race: the transaction takes `SELECT … FROM org WHERE id = $1 FOR UPDATE` before counting, so two approvals arriving together serialise and the second sees the first's run. Nothing else enforces the limit — a run leaving a non-terminal state frees its slot immediately with no sweeper involved, cancellation frees it as soon as the terminal transition commits, and the plan stays `awaiting_approval` so the same approval can simply be retried. `POST /v1/acquire` (Phase 1) composes the same approval use case and is therefore subject to the identical check; the limit is a per-org guard on concurrent spend, not a rate limit, and is not expressed in `rate_limit_bucket`.

### 8.4 SSE

`GET /v1/runs/{id}/events` reads `run_event` by `seq`, polling at 500 ms; LISTEN/NOTIFY is adopted only if latency shows in traces. This section owns the wire format; ADR-011 and API-08 cite it rather than restating it. Wire format: `id:` = `run_event.seq`, `event:` = the event kind, `retry: 2000`, `: keepalive` every 15 s (Fly's proxy drops idle connections at ~60 s and a waiting run emits nothing for longer), `Cache-Control: no-store`, `X-Accel-Buffering: no`, and a terminal `event: end` so clients stop reconnecting. `Last-Event-ID` on reconnect is the `seq` to resume after; this is also the deploy contract for the single `api` machine (§10).

The browser mechanism is **not** `EventSource`: it cannot set `Authorization` or `Phiuto-Org`, and a ticket query parameter would be a second credential kind. `frontend/src/lib/sse.ts` is a fetch/`ReadableStream` client that sends both headers, tracks `Last-Event-ID` itself, backs off on reconnect, and on 401 acquires a fresh access token and resumes from the same id. The SSE route is excluded from the Schemathesis run and covered by its own test (§12).

### 8.5 Exports, the delivery snapshot, and the three readers

The deliver step materialises `records.jsonl`, `records.csv` and `manifest.json` once as content-addressed artifacts (§6); licence re-evaluation happens there, not per request. `GET /runs/{id}/export` resolves the latest `delivery` row and returns `302` to a presigned URL valid for five minutes, with `X-Phiuto-Delivery-Version` and the strong `ETag: manifest_hash` — strong because the object it points at is immutable. With `Accept: application/json` it returns `{url, expires_at, delivery_version, manifest_hash, withheld_fields}` for pipelines. This replaces a streamed GET, which could not carry a Bearer header from `<a download>`, held a pooled connection for minutes and pinned no version.

`/result` and `/records` read live rows so a lawful erasure shows, and therefore carry the **weak** validator `ETag: W/"{manifest_hash}.{erasure_epoch}"` (§5.2) alongside `delivery_version` and `replayable_until`, where `erasure_epoch` is `max(erased_at)` over the run's `record_field` rows (zero when none has been erased). The second component is what makes erasure visible to a cache: `manifest_hash` alone does not change when a value is nulled, so a conditional GET would keep serving erased data.

**Output encoding is a delivery concern, not only an ingestion one** (G17), and this paragraph is the single specification of it; §7.7, §11.5 and TRU-10 cross-reference here. The CSV projection prefixes any cell beginning `=`, `+`, `-`, `@`, tab or CR with a single quote and quotes all fields per RFC 4180, so a scraped field cannot execute in Excel or Sheets. `model_generated` text — `record_field.limitations`, `gap.reason_detail` and `StrategyExplainer` prose — renders to humans only through a plain-text filter that strips markup and URLs, in the JSON reader, the rendered page and the notification email alike. Every Jinja `Environment` in the codebase is constructed with `autoescape=True` (Jinja's default is off), asserted by the test in §8.7. §12.3's hostile-fixture eval is the test that holds all of this: it asserts that `=cmd|…`, `<script>` and a markdown link survive to neither the CSV nor a rendered page unescaped.

Three readers, one contract: `records/readers.py` builds one `DeliveredRecord` list, and the table (CSV, per `contracts/supplier.v1.csv.json`), JSON (`/result`) and agent (`{entities, coverage, verified_fields, schema, provenance:"per-field", gaps}`) readers are projections of it. The equivalence test asserts field-for-field equality of value, confidence, verification_status, evidence count and gap set across readers over the fixture run. Plan v2 placed the agent reader in 0b in one section and Phase 1 in another; **this section is the authority and it takes Phase 1, with `/acquire`**. The consequence, which §12.5's M3 exit and §14's Phase 1 row both follow: **through 0a and 0b the equivalence gate is the two-way JSON/CSV test, and it becomes three-way only when the agent reader ships with `/acquire` in Phase 1**. No milestone before Phase 1 may require a three-reader test.

### 8.6 Frontend integration

The marketing site stays as it is: `frontend/`, Next.js 15.5, static, on Vercel, with `regions: ["arn1"]` added in week 1 so the one live endpoint stops running in a US region (§11). The logged-in product app is a named Phase 1 track (4-6 frontend weeks, starting once the OpenAPI snapshot is tagged) and lives in the same project under a route group `frontend/src/app/(app)/`, against a TypeScript client generated in CI from the committed snapshot into `frontend/src/lib/api/`.

A session becomes an API call as follows: the Supabase Auth browser client holds the session; the app sends `Authorization: Bearer <access_token>` and `Phiuto-Org: <org public id>` **directly to `https://api.phiuto.com` on Fly**, never proxied through Vercel — Vercel's function limits cap a stream at 300-800 s, which the run stream exceeds. CORS on the API allows origins `https://phiuto.com`, `https://www.phiuto.com` and the staging origin only; allowed headers `Authorization, Phiuto-Org, Idempotency-Key, Last-Event-ID, Content-Type`; exposed headers `ETag, Idempotent-Replayed, RateLimit-*, Retry-After`; `Access-Control-Allow-Credentials: false` (bearer tokens, not cookies); `max-age 600`.

**`/privacy` and `/bot` are Next.js routes on the marketing site** (P15). Both are static pages under `frontend/src/app/` — `frontend/src/app/privacy/page.tsx` and `frontend/src/app/bot/page.tsx` — served from `https://phiuto.com` by Vercel, not from FastAPI. They must be there rather than on the API because the crawler user-agent string published in `platform.http` is `PhiutoBot/1.0 (+https://phiuto.com/bot)` and §9.5's CI check fetches that literal URL and asserts it returns 200 with the current UA token and the current egress IPv4; an API-hosted page at `api.phiuto.com/bot` would make the published URL a lie. PRD-01 therefore does **not** depend on INF-04 (the Fly image) and can ship in W0-W1 before any backend exists; its only dependencies are the content itself and the Vercel deploy. The founder owns the copy and the two pages deploy with the marketing site through the existing Vercel pipeline, so the `/bot` update that §15 Q11 requires in the same PR as a UA change is a frontend PR.

**The waitlist seam.** `frontend/src/app/api/waitlist/route.ts` keeps working unchanged through Phase 0: it emails the founder via Resend and inserts into the `edge` schema with the secret key. `/v1/applications` exists and is tested from 0a but takes no browser traffic. The Phase 1 cutover flips `NEXT_PUBLIC_API_URL`, makes the Next.js route a same-origin proxy, and is gated by a contract test asserting the browser-visible request and response payloads are byte-identical before and after.

### 8.7 Design-partner flows in Phase 0b, and the `/act` surface

Partners do not log in during Phase 0 (ADR-015). `clarification` and `plan_approval` notifications carry a one-time signed link to `GET /act/{token}`, a Jinja page rendered by FastAPI itself — no JavaScript, no Next.js work, no external assets — showing the checkpoint payload, and for `plan_approval` the strategies with their seven scores, estimates and ceiling choices. `GET` never resolves, because link scanners follow links; `POST /act/{token}` does. Deliveries arrive as presigned export links plus the gap report.

Because that URL is the authority, it is constrained (G17). **This subsection is the specification of the action-token rules**; §11.5 states only why they are a security control and points here, and PRD-05's acceptance criteria keep only the assertions a test can fail on.

- The token is 32 random bytes, URL-safe, stored as SHA-256 in `checkpoint_action_token(id, checkpoint_id, org_id, token_hash, max_authority, expires_at, used_at, attempts)` and compared in constant time. `attempts` (§4.6) is the persisted per-token counter, incremented on every `POST /act/{token}` verification attempt; it is what the per-token attempt limit below is enforced on, and PRD-05's attempt-limit acceptance criterion asserts against it.
- `max_authority` is the maximum ceiling the token may commit. **Action links may resolve only checkpoints whose ceiling delta is zero** — which in Phase 0b means the page offers a €0 external ceiling and nothing else. `budget_increase`, `paid_access`, `credential` and `licence` require the API with `budget:approve`, or an operator resolution recorded as `resolved_via='operator'` and excluded from the human-intervention metric.
- Action-link expiry is 72 h, independent of the checkpoint's 14 days, with `phiuto ops resend-action-link` as the remedy.
- `/act` responses set `Referrer-Policy: no-referrer`, `Cache-Control: no-store`, `X-Robots-Tag: noindex`, and carry per-IP and per-token attempt limits in-process, before `rate_limit_bucket` exists.
- The Jinja `Environment` for `/act` and for email templates is constructed with `autoescape=True`, asserted by a test — the default is off, and this page renders `checkpoint.question` and `StrategyExplainer` prose derived from scraped text. The wider output-encoding rules this test belongs to are in §8.5.

**Email deliverability has an owner and a state machine** (G19). The founder owns two week-0 items with real lead time: verifying `phiuto.com` as a sending domain (DKIM, SPF, DMARC `p=none` moving to `quarantine`) and opening the SES eu-north-1 production-access request, since the only sender configured today is Resend's shared `onboarding@resend.dev`, which delivers solely to the account owner. `notification` gains `status, provider_message_id, failed_at, failure_reason`, fed by the provider webhook, with a suppression check before send and a P2 alert "checkpoint notification bounced or unsent for >1 h". A token whose mail bounced is re-sendable, and **a run does not expire while no notification has been delivered** — otherwise a spam-filed email silently ends a partner's run as `unattainable` fourteen days later.

# 9. Sources and acquisition rules

## 9.1 The registry is code

Every source Phiuto has ever touched is a row, and every row is generated from a file in `registry/` — one YAML file per source, named for its `source_id` (`registry/se.bolagsverket.vdm.yaml`). Nothing reaches the database by hand: an Alembic data migration loads the directory, upserts `source`, appends `source_licence`, `source_field`, `source_edge` and `source_change_watch` rows, and fails if a file has drifted from the row it created. A licence never mutates. A changed term is a new `source_licence` row with a new `version` and `valid_from`; the previous row keeps its `valid_to`, because `claim.source_licence_id` points at the exact version in force at acquisition and the delivery serialiser re-evaluates against both that version and the current one (§5, §6).

The PR checklist for a registry change, enforced partly by CI and partly by review:

1. `terms_url`, `terms_version`, `terms_reviewed_at` are filled, and for `contractual` or `site_tos` classes `licence_verified_by` names a human who read the terms.
2. The `derives_from` declaration is argued in the PR body. Any `commercial_api` or aggregator source defaults to deriving from the primary registry; asserting independence requires a sentence saying why.
3. `personal_data <> 'none'` requires `legal_basis` pointing at an existing file under `docs/privacy/`; CI fails on a dangling reference. `art14_handling: notice` is rejected outright in Phase 0a (no notification mechanism exists, §11), and `sole_trader_pnr` is blocked in Phase 0 at both the registry gate and the `OrgNr` classifier.
4. `rate_limit`, `polite_delay_ms` and `cost_per_call_eur` are present; Plan Mode scoring and reservation sizing read them directly (§6), so a missing value is a silent estimate error, not a cosmetic gap.
5. `ledger_scope` is declared: `external` (customer ceiling) or `internal` (LLM and infrastructure allowance). Discovery probes and FX lookups are `internal`; paid registry calls are `external`.
6. `reliability_class` is declared on the source (`authority | official | attested | derived | self`) and `prior_hit_rate` is declared per field. Both are read by code, not by humans: the confidence kernel weights corroborating roots by `reliability_class` and the strategy scorer ranks candidate sources by `prior_hit_rate` (§6). `prior_hit_rate` carries a mandatory one-line justifying comment — either an observed rate cited from `source_stat` or a stated prior with its basis — and `registry/schema/source.schema.json` (frozen in §13.2) rejects the file if any of the three keys is missing.

## 9.2 Worked example: `registry/se.website.yaml`

The company-website source carries every licence attribute the schema has, so it is the reference file.

```yaml
source:
  id: se.website
  name: Company websites (supplier-operated)
  operator_name: null            # per-site; root is the registrable domain (ADR-005)
  operator_orgnr: null
  operator_country: SE
  kind: website
  access_mode: html
  auth: none
  base_url: null
  schema_version: null
  identifier_schemes: [domain]
  authority_for: []              # a site is authoritative for nothing
  independence_root: null        # computed per artifact: registrable domain
  reliability_class: self        # weight 0.80 in corroboration.v1 (§6)
  status: active
  adapter_key: website_html_v1
  ledger_scope: internal         # fetch is compute; extraction LLM cost is internal

licence:
  - version: 1
    valid_from: 2026-09-15
    valid_to: null
    licence_class: site_tos
    attribution_text: null
    redistribution: deliver_allowed
    retention_days: 730                 # claims
    raw_artifact_retention_days: 90     # shortened from 180; DSM Art. 4(2) purpose question in §15 Q10
    rate_limit: {calls: 1, window_s: 1, concurrency: 1, daily_cap: 2000}
    polite_delay_ms: 1000
    cost_model: free
    cost_per_call_eur: 0.0000
    requires_checkpoint: false
    personal_data: business_contact     # /kontakt pages, even though no 0a field extracts it
    legal_basis: docs/privacy/lia-company-websites.md
    art14_handling: art14_5b_documented
    marketing_block_source: null
    opt_out_signal_required: true       # robots + TDMRep + meta + X-Robots-Tag, per URL
    jurisdiction: SE
    data_residency: eu
    terms_url: null                     # per-site; domain_policy carries exceptions
    terms_version: per-site
    terms_reviewed_at: 2026-09-12
    licence_verified_by: founder

fields:
  - {field_key: iso_9001,         value_type: claim, freshness_cadence: unknown, personal_data: none, prior_hit_rate: 0.350}  # prior: ~1 in 3 certified SMEs state it on the site; re-measure from source_stat after M2
  - {field_key: iso_14001,        value_type: claim, freshness_cadence: unknown, personal_data: none, prior_hit_rate: 0.250}  # prior: lower disclosure rate than 9001 in the 50-company audit set
  - {field_key: products,         value_type: claim, freshness_cadence: unknown, personal_data: none, prior_hit_rate: 0.700}  # prior: nearly every trading site lists products; degraded for js_required sites
  - {field_key: facility_address, value_type: claim, freshness_cadence: unknown, personal_data: none, prior_hit_rate: 0.550}  # prior: /kontakt carries an address on roughly half of sampled sites

edges: []                        # independent for certification and product fields
change_watch:
  - {note: "Re-read the LIA and /bot page against EDPB Guidelines 03/2026 when final", due_on: 2026-11-30}
```

`se.website.discovery` is a separate file with the same shape, `kind: website`, `access_mode: html`, `reliability_class: self`, `ledger_scope: internal` and `licence_class: site_tos`, so DNS and homepage probes that never become evidence are still governed, metered and rate-limited.

## 9.3 The Phase 0a and 0b source list

This table is the authoritative Phase 0a and 0b source set; ADR-010 (§2) and §13.5's M2 entry criterion are written to match it, not the other way round.

| id | For | Mode | Auth | Licence class | Redistribution | Cost | Personal data | Independence root | What breaks first |
|---|---|---|---|---|---|---|---|---|---|
| **0a** | | | | | | | | | |
| `se.bolagsverket.vdm` | org.nr, name, SNI, status, address | api (JSON) | oauth2-cc | open_gov | deliver_allowed | €0 | none | Bolagsverket | Rate limit (60/min *unverified*); WAF on the token endpoint |
| `se.bolagsverket.bulk` | Weekly full-org file; candidate enumeration by SNI and status | bulk (zip) | oauth2-cc | open_gov | deliver_allowed | €0 | none | Bolagsverket (same root as vdm) | File layout change between weeks; unpack limits |
| `se.website.discovery` | Name → registrable domain | html (HEAD/GET) | none | site_tos | internal_only | €0 | none | per-domain | Hit rate below 70%; parked-domain false positives |
| `se.website` | `iso_9001`, products, facility claims | html | none | site_tos | deliver_allowed | €0 (+ internal LLM) | business_contact | per-domain (always `self_reported`) | JS-only sites (`js_required`); TDM reservations |
| `eu.ecb.fx` | Euro reference rates for SEK→EUR | api (XML) | none | open_gov | deliver_allowed | €0 | none | ECB | Feed URL change; missing rate for a period-end date |
| `eu.vies` | VAT validity + registered name (second non-self-reported root) | api (REST) | none | open_gov | deliver_allowed | €0 | none | EU Commission | `MS_UNAVAILABLE`; per-member-state concurrency caps |
| **0b** | | | | | | | | | |
| `se.scb.fer` | Size class, turnover class, export class, CFAR workplaces with coordinates | api | cert → api-key | open_gov (terms text *unverified*) | deliver_allowed | €0 | none | SCB | The September 2026 auth migration; `reklamspärr` handling |
| `se.bolagsverket.ixbrl` | `revenue_sek`, employees, tag-level provenance | bulk (weekly zips) + api | oauth2-cc | open_gov | deliver_allowed | €0 | none | Bolagsverket | Taxonomy year change; paper filings (`paper_filing`) |
| `se.swedac.psi` | Accredited certification bodies and their scopes | api | none | open_attribution ("Källa: Swedac") | deliver_allowed | €0 | none | Swedac | Attribution omission at delivery; scope-code changes |
| `se.cb.rise`, `se.cb.sbsc`, … | Per-CB certificate lookup — the actual root for `iso_9001` | html | none | site_tos | deliver_allowed | €0 | none | per-CB | Fragmentation across ~10 sites; markup churn |
| `eu.gleif` | LEI, legal name, address | api + bulk | none | cc0 | deliver_allowed | €0 | none | GLEIF | Low SME coverage, not breakage |

`eu.vies` is listed under 0a because it is the cheapest way to give the W4 run one non-self-reported root and stop the first delivery being uniformly `verification_status='unverified'` (§5, G14); if the founder declines the half-day, it moves to 0b and the 0a delivery reports single-root confidence honestly.

**Prohibited, with the reason on the row.** These are registered as `source` rows with `status='blocked'` and `licence_class='prohibited'`, not merely omitted, so `SourceGate.check_acquire` refuses with a typed `licence_blocked` gap if a strategy or a learned edge ever proposes them: `se.allabolag`, `se.proff` (ToS bans systematic collection, storage and indexing; robots.txt blocks AI crawlers including ClaudeBot; utgivningsbevis), `se.ratsit`, `se.hitta` (no computer-to-computer use, no commercial use, no copying regardless of technique; utgivningsbevis), `int.opencorporates` (ODbL share-alike unless a paid key, which would infect delivered records). Three more are registered `requires_checkpoint: true` rather than blocked, and are Phase 1: the fee-based Bolagsverket company-information API (`contractual`, price table unread), `int.iafcertsearch` (`contractual`, third-country SaaS, terms unread — assume no redistribution), and `se.roaring` (`contractual`, `redistribution: internal_only`, from ~1 495 SEK/month).

Vendor facts that are not verified and the test that settles each: VDM's 60 calls/min, its free field list and the absence of funktionärer — the **W1 reachability probe** from a Fly `arn` machine, one token exchange and one call per source, results written to `source_stat` and the licence row's `rate_limit` corrected before W3; SCB's API terms text (redistribution and `reklamspärr` clauses) — the licence row is not committed until a human has read the terms and set `licence_verified_by`, which blocks the 0b SCB adapter, not 0a; IAF CertSearch and Roaring terms — Phase 1, gated on the `licence` checkpoint.

## 9.4 Discovery, candidate enumeration and domain binding

This is the whole of the 0a evidence path, so it is specified rather than named.

**Candidate enumeration.** The weekly bulk file is ingested once per week by a `kind='parse'` step into `entity` plus `entity_identifier(scheme='orgnr')` and `claim` rows attributed to `se.bolagsverket.bulk`. A run's candidate set is a `kind='resolve'` step that selects entities whose bulk claims match the plan's structural criteria (SNI prefix, `status='active'`, county), orders them deterministically by normalised org.nr, truncates at the plan's entity target, and writes the ordered list into one `acquisition_batch` with one `acquisition_task` per entity. The ordering is deterministic so replay reproduces the same set; the dead-end registry (`source_query_outcome`) is consulted through a recorded `kind='memory'` step before enqueue, never read ad hoc (§6). A hand-seeded org.nr list exists only as a test fixture and is never the run path.

**Domain candidates.** Per entity, at most four candidate hosts are tried, in this order: any homepage URL present in the register record; `{normalised_name}.se`; `{normalised_name}.com`; `{normalised_name_without_company_form}.se`. Normalisation strips the company form (`AB`, `Aktiebolag`, `Handelsbolag`), punctuation and diacritics, and lowercases. At most two pages per host (`/` and one of `/om-oss`, `/kontakt`, `/about`) are fetched, inside the per-run per-domain page cap of 8. The 4×2 cap is what `plan_strategy.est_cost_eur` is computed from, so an estimate and the ledger cannot disagree.

**The binding rule.** A candidate host becomes bound to the entity only if a `domain_binding` step finds, in the fetched page text, either the register-confirmed org.nr (normalised to ten digits, hyphen optional) or the register-confirmed legal name after the same normalisation. Success writes `entity_identifier(scheme='domain', value_norm=<registrable domain>, claim_id)` — `domain` is a weak scheme, so there is no cross-entity unique index and two entities may legitimately share a group domain. Failure means no further fetch of that host.

**The subject rule (the one that stops cross-contamination).** The subject of every claim extracted from a website artifact is the entity of the `acquisition_task` that produced the artifact — never an identifier parsed out of the page body. A parsed identifier may only *confirm* the expected subject; a parsed org.nr that differs ends the task `dead_end` with reason `domain_unverified` and writes a `source_query_outcome` row. `record_field_evidence.role='self_reported'` is then derived deterministically: the registrable domain of the artifact URL equals the subject's bound domain. Nothing about this is a model judgement.

**Unobtainable reason codes on this path.** `domain_unverified` (no candidate host bound, or a body identifier contradicted the subject), `not_found` (bound host reachable, field absent — a genuine `value_type='absence'` claim when the source is authoritative, otherwise a gap), `js_required` (the deterministic page classifier saw a shell document), `source_unavailable` (DNS failure, 5xx, timeout, egress rejection), `opt_out_reserved` (a machine-readable reservation, §9.6), `licence_blocked`, `budget_exceeded`, `ungrounded` (the grounding check failed, §7). Every one becomes a `gap` row with a `close_cost_eur`; none is an exception.

**The measurement, and the remedy that is already approved.** The W1 probe measures the name→domain hit rate over 20 sample suppliers and records it in `source_stat`. Below 70%, the remedy is bought rather than redesigned in W4: register an EU-hosted search API as a source with `ledger_scope: internal`, its own licence row and a `subprocessor` entry. The founder picks the vendor by the end of W2; the engineering shape does not change, because discovery is already a source.

## 9.5 Politeness, and where pacing lives

There is exactly one owner of per-source pacing in Phase 0a: DBOS partitioned queues (§6), with `partition_concurrency = 1` and the partition key being `source_id` for registry and filing sources and the registrable domain (via `tldextract`) for `kind=website`. Inside a `q.web` fetch step, the polite delay is `max(robots Crawl-delay, source_licence.polite_delay_ms, 1000 ms)`; `rate_limit` from the licence row sets the queue's per-partition limit and the fleet-wide `global_concurrency`. robots.txt is cached in-process per host for 24 hours. Every request carries `User-Agent: PhiutoBot/1.0 (+https://phiuto.com/bot)` and a `From:` header with the published mailbox; the UA token is a single constant in `platform.http` — `PhiutoBot/1.0` is the shipped value everywhere in this document, because it is matched literally against robots.txt per RFC 9309 and is published on `/bot`, so changing it after publication requires a `/bot` update in the same PR (§15 Q11). A CI check asserts the URL literal inside the UA constant returns 200. Conditional revalidation (`If-None-Match`) is deliberately deferred to 0b with the ClaimCache, because a 304 interacts with erasure and the delivery snapshot (§5).

## 9.6 Opt-out, `domain_policy` and the check order

Four gates run in a fixed order at the start of every fetch step, and the order matters because each is cheaper and more categorical than the next:

1. **`domain_policy`** — a table of human-recorded verdicts (`basis` ∈ `robots | tdmrep | tos | owner_request | legal`) that gives an owner's emailed objection somewhere to live mechanically. A `deny` verdict short-circuits everything.
2. **`SourceGate.check_acquire(source, licence, run_ctx, url)`** — `prohibited` refuses; `requires_checkpoint` raises `CheckpointNeeded`; personal-data classes require a live `legal_basis`; `sole_trader_pnr` is blocked.
3. **The egress guard**, at the httpx transport (§11.4).
4. **The per-URL opt-out check**, for any source with `opt_out_signal_required: true`. It evaluates robots.txt per RFC 9309 against the exact UA token and `*`, `/.well-known/tdmrep.json` plus the `tdm-reservation` meta and header, the `<meta name="robots">` content, and the `X-Robots-Tag` response header. The most restrictive signal wins. Per RFC 9309, a 4xx robots response means allow-all and a 5xx or unreachable robots means treat as disallowed for the cache window. The result is one `opt_out_check(url_hash, url, robots_result, tdmrep_result, meta_result, x_robots_result, verdict, checked_at, user_agent)` row, cited by `artifact.opt_out_check_id`, so the legal posture is evidenced per URL rather than asserted. A reservation yields an `opt_out_reserved` gap and the body is never stored.

Sweden's 15 a § TDM exception is what makes website extraction lawful absent a machine-readable reservation; that is exactly why the check is a stored row and not a runtime boolean.

## 9.7 The guard has to reach past HTTP

The transport-level egress policy is specified in §11.4. Two 0a/0b ingest paths do not go through that transport at all and are guarded inside the parser instead; the numbers below are the ones the parser enforces.

**Archives** (the Bolagsverket weekly zip, the iXBRL zips). Expansion is streamed member by member into a per-task temp directory with a disk quota, under four caps: 10 000 members, 64 MB per member uncompressed, 2 GB total uncompressed, and a 100:1 compression-ratio ceiling. Member names are normalised and rejected if absolute, containing `..`, or naming a symlink or device entry. Any breach ends the step `Unobtainable(source_unavailable)` with a `source_change_watch` row, never a partial extraction.

**XML and iXBRL.** All parsing uses lxml configured `resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False` (or defusedxml equivalents). `schemaRef` and every taxonomy reference resolve only from a pinned local cache under `registry/taxonomies/<year>/`; a reference that misses the cache is `Unobtainable(source_unavailable)` plus a change-watch row, never a fetch. PDF rendering and any future headless renderer run with remote resource loading disabled.

The hostile-input fixtures that exercise these caps — the entity-expansion bomb, the network-DTD reference, the zip bomb, the `../` member, and the existing rebinding and gzip-bomb cases — are enumerated once, in §12.3.

## 9.8 Parsing rules per artifact type

**`api_json`** — each adapter declares a strict Pydantic envelope with `extra='forbid'`; values are typed to `source_field.value_type` (`exact | size_class | claim`), and a size class is never widened into a number.

**`html_llm`** — `html_to_text` first, then a tool-less extraction agent, then the deterministic grounding check (§7). The locator recorded in `transform_chain` is a text offset plus the normalised value.

**`ixbrl`** — facts are read from `ix:nonFraction` and `ix:nonNumeric` elements, and the arithmetic is explicit: apply the `format` transform (`ixt:num-dot-decimal` and siblings) to the raw lexical value, then `value = (-1 if @sign == '-' else 1) * transformed * 10 ** int(@scale or 0)`. The `@contextRef` must resolve to a `duration` context matching the reporting period for flow facts (revenue) and to an `instant` for stock facts (employees at year end); a mismatched period is a parse failure, not a silently mis-dated claim. `@unitRef` must resolve to `iso4217:SEK`. Tag identity is keyed on `(taxonomy namespace, local name)` from the pinned cache, so the K2/K3 and taxonomy-year differences are data, not code branches; the element id and `contextRef` are the locator, which is what makes the provenance tag-level. `claim.observed_at` is the period end, `retrieved_at` the fetch time.

**SEK → EUR** — never a config constant. `revenue_sek` is delivered as its own field; `revenue_eur` is produced by a `transform_chain` step that cites a rate claim from `eu.ecb.fx` for the last publication date on or before the fact's period end. No rate claim, no converted value: `revenue_eur` becomes a `source_unavailable` gap whose `reason_detail` names the missing date. `record_field_evidence` for `revenue_eur` cites both the filing claim and the rate claim, and the converted value inherits the source `value_type`.

## 9.9 Adapter tests, cassettes and drift

Every adapter sits behind a port and defaults to `SOURCE_CLIENT=cassette`, so a fresh clone runs green without credentials. Cassettes are recorded by a documented command (`phiuto sources record <source_id>`), which scrubs `Authorization`, cookies and API keys and applies the §12 redaction regexes before the file is written to `tests/cassettes/<source_id>/`. Schema-drift tests run each adapter's strict parser against its cassette in CI and against a live response in the weekly suite; an unknown field, a missing required field or a changed `schema_version` fails loudly and files a `source_change_watch` row rather than degrading into nulls. iXBRL ships golden files for K2 and K3 across three taxonomy years; the 50 hand-audited Swedish companies are the extraction eval set (§12).

## 9.10 The weekly live smoke suite

A DBOS scheduled workflow `sources.smoke` runs Mondays 06:00 Europe/Stockholm in the staging worker (`PHIUTO_ENV=staging`, €0 external ceilings, crawl restricted to test domains plus the registries themselves). Per source it performs one canonical request, parses it with the production parser, asserts the pinned schema and one stable known-value assertion (for example, that a fixed org.nr still returns its registered name), and records latency, status and cost into `source_stat`. Any failure opens a `source_change_watch(source_id, note, due_on)` row, raises a Sentry issue and appears in the founder's weekly digest.

`source_change_watch` also holds diarised events rather than only discovered ones: the SCB certificate-to-API-key migration (September 2026), Bolagsverket VDM major-version deprecations, the Global ACI transition of IAF CertSearch and its unread terms, the Haiku 4.5 Bedrock end-of-life, and the 1 July 2026 verklig-huvudman access change. Rows with `due_on` inside 30 days surface on the ops dashboard. This table plus the smoke suite are the concrete answer to source volatility (§15, risk 6): adapters behind ports, drift detected on a schedule rather than during a partner run, and rate limits measured in W1 rather than assumed.

# 10. Infrastructure, environments and operations

## 10.1 Four environments

| | local | CI | staging | production |
|---|---|---|---|---|
| Postgres | `compose.yaml` postgres:17 | testcontainers postgres:17, fresh per job | second Supabase project, eu-north-1 | Supabase Pro, eu-north-1 |
| Object store | MinIO | MinIO service container | staging bucket `artifacts` | `artifacts` + nightly EU mirror |
| Auth | JWKS stub container | JWKS stub | staging Supabase Auth | Supabase Auth (ES256, JWKS) |
| LLM | `LLM_PROVIDER=fake` | `fake` | Bedrock, internal ceiling €5/day | Bedrock EU profiles |
| Sources | `SOURCE_CLIENT=cassette` | cassette only | live, test domains only | live |
| Email | logged to stdout | off | `EMAIL_OUTBOUND=off` | Resend, then SES eu-north-1 |
| External ceilings | €0 | €0 | €0, enforced by `PHIUTO_ENV` | per `approval.ceiling_eur` |
| Roles | `migrations/bootstrap/roles.sql` | same file, same five roles | same | same |

`compose.yaml` plus `phiuto seed` (registry YAML, one org, two users with different roles, one recorded fixture run) is the W1 deliverable that lets a second engineer go from clone to green suite; `docs/onboarding.md` is its script. Defaults are offline, so a fresh clone needs no credentials. The second Supabase project exists from W0 and carries both ADR-002 gates in W1 (§10.3), against the real pool settings rather than a spike app's defaults; the Fly `phiuto-staging` app (in `arn`, pointed at that project) stands up by M2 exit, because the deploy rehearsal needs somewhere that is not production. `main` auto-deploys to staging; production is promoted by deploying the identical image digest. There are no per-PR backend previews. Memory tables (`criteria_template`, `strategy_template`, `strategy_outcome`, `source_query_outcome`) are never copied in either direction — they are learned state and copying them invalidates the reuse metric.

Timestamps are `timestamptz` in UTC; business day and month boundaries are Europe/Stockholm through `BUSINESS_TZ` in `platform/clock.py` (§4.1). Durations — the 14-day checkpoint expiry, 24 h idempotency, 90-day retention — are plain intervals and never touch a calendar boundary.

## 10.2 Fly topology

One image (`python:3.14-slim`, multi-stage uv, non-root, `--locked --no-dev --no-editable`), two console scripts, two process groups:

- **`api`** — shared-cpu-1x 1 GB, min 1, auto-stop off, `/readyz` as the Fly health check (checks Postgres and `RunEngine.status`).
- **`worker`** — shared-cpu-1x 2 GB, min 1, `executor_id = FLY_MACHINE_ID`, a **dedicated egress IPv4** published on `/bot` (this is also the shared-ASN WAF mitigation, §9 risk).

There is deliberately no `backup` process group. Fly secrets are app-wide (§10.6), so a dump credential reachable by one machine in this app is present in the environment of every `api` and `worker` machine — which would defeat the reason the `phiuto_backup` role exists. The nightly dump therefore runs from GitHub Actions instead (§10.5).

Region `arn`, with `ams`/`fra` declared as EU capacity fallback; `fly platform regions` is checked on deploy day given the August 2026 `arn` capacity incidents (an unverified search-summary fact — the check *is* the test). Bedrock credentials come from Fly machine OIDC via `AssumeRoleWithWebIdentity`, so no long-lived AWS key exists anywhere.

## 10.3 Connection budget and the Supabase pooler rules

Two rules, not one: **the API uses the transaction pooler only; DBOS and Alembic use session mode or the direct connection.** DBOS holds session state (advisory locks, `LISTEN`) that a transaction pooler discards.

| consumer | mode | direct backends |
|---|---|---|
| `api` machine | transaction pooler | 0 |
| `worker` machine ×2 | session | `sys_db_pool_size=5` + app engine `pool_size=5, max_overflow=2` + 1 `LISTEN` ≤ **13 each** |
| Alembic release job | session | 1, transient |
| `phiuto ops` CLI | session | 1 |
| nightly `pg_dump` job (GitHub Actions) | session | 1, transient |
| Supabase internal | — | ~10 reserved |

Supabase Micro/Pro compute allows 60 direct backends. Target: two workers plus API traffic below 45. `pg_stat_activity` count is exported as an OTel gauge with an alert at 80% of the tier limit; the compute-upgrade trigger is a third worker machine or sustained backends above 45. ADR-002 gate (b) is the pass criterion: two worker machines plus synthetic API load for 30 minutes holding below 45 with no pool waits. This subsection is the connection budget and pool settings the rest of the document cites.

**Unverified vendor fact.** The Supavisor prepared-statement caveat — that pooled connections need `prepare_threshold=None` on psycopg and that Alembic must use the direct URL — was not re-verified in the 2026-09-08 research pass. **Test that settles it:** `tests/integration/test_pooler_settings.py`, run in W1 against the real staging Supabase project (not testcontainers), opening a psycopg 3.3 connection through the transaction pooler at default `prepare_threshold`, executing one parameterised statement ten times across pooled checkouts, and asserting either clean success or the expected `DuplicatePreparedStatement`. Owner: the backend engineer who owns `platform.db`; the verdict is written into `docs/adr/0016-pooler-settings.md` — ADR 0016 is the pooler-settings ADR, and no other document claims that number — before the DB settings are frozen. The related DBOS session-mode requirement is an inference from DBOS's own FAQ; gate (b) settles that one.

## 10.4 Deploy, migration ordering, rollback

Ordered, and the order matters:

1. CI green on the merge commit (§12.4).
2. Build and push the image; capture the **digest**.
3. `alembic upgrade head` from the GitHub Actions deploy job over the session pooler, with the `phiuto_migrator` DSN held **only** in a GitHub environment secret. Fly secrets are app-wide, so a release-command migration would put the DDL credential into every `api` and `worker` machine's environment.
4. `dbos migrate --app-role phiuto_worker --schema dbos` under the same role.
5. `fly deploy --image <digest>`, worker group rolling, single `api` machine immediate.
6. Deploy checklist, six literal checks against the lockdown specified in §11.1: Supabase advisor lints 0028/0029; the ADR-013 privilege probe; the Data API's exposed schema list is exactly `edge`; `storage.buckets.public = false`; `select count(*) from storage.policies = 0`; an anonymous GET of a known object key returns 400/404.

Migrations are **expand/contract only**. `alembic downgrade` is never run against production. **Rollback is redeploying the previous image digest**; a bad migration is fixed forward with a new expand migration. SSE clients reconnect with `Last-Event-ID`, which is the deploy contract for the single `api` machine; a second `api` machine with a bluegreen strategy is deferred (§14) with the trigger "a partner is watching SSE during deploys".

## 10.5 Backups, restore, RPO/RTO

Baseline: Supabase Pro daily backups, **RPO 24 h / RTO 4 h**, stated to buyers as exactly that. Supabase's database backups exclude Storage objects and Storage has no bucket versioning, so without more the `artifacts` bucket is the single copy of every fetched page — and non-negotiable 5 fails after any loss.

Added in W3–W4:

- **Nightly dump**, 02:15 UTC, from a scheduled GitHub Actions job holding the `phiuto_backup` DSN as an environment secret, over the Supabase session pooler. The job runs `pg_dump` of `public` plus `dbos` as the dedicated **`phiuto_backup`** role — `BYPASSRLS`, `SELECT` only. No Fly machine holds that DSN, which is the point: Fly secrets are app-wide (§10.6), a GitHub environment secret is not. The role exists because every other role is RLS-bound with `FORCE ROW LEVEL SECURITY` on tenant tables: `pg_dump` sets `row_security=off` and errors for such a role, and `--enable-row-security` would dump only rows visible under an unset GUC, i.e. none. Post-dump the job asserts per-table row counts are within tolerance of `pg_class.reltuples`; **zero rows for a non-empty table is P1**, which is what stops an empty dump passing the "backup job failure" alert.
- **Artifact mirror**: an idempotent `rclone sync` of `artifacts` into one Phiuto-owned versioned EU bucket (S3 eu-north-1 or Hetzner HEL1 — founder decides, §15) with a 30-day lifecycle rule. Content-addressed keys make it trivially incremental. **The sync runs in the worker; it needs no database credential**, only the S3 credential the `worker` group already holds. The mirror provider gets a `subprocessor` row (§11.8).
- **Tombstoning is two-phase**: a metadata flag on `artifact`, then physical delete from **both** primary and mirror after the grace period. The erasure runbook deletes the mirror key.
- **One restore drill before the first partner run**, repeated whenever the sweeper or erasure runbook changes: restore the dump into a scratch database, point `ObjectStore` at the mirror, run `phiuto replay recompute` on the fixture run, assert zero diff.

PITR is not bought until its trigger fires: the first paid-source run, or the first partner contract with a retention clause.

## 10.6 Secrets, rotation, log retention

`docs/ops/secrets.md` inventories every secret as (name, owner, store, rotation trigger, blast radius) across four stores:

| store | contents | note |
|---|---|---|
| Fly secrets | worker DSN, S3 credential, `PHIUTO_STAFF_SUBJECTS`, `IDENTIFIER_FINGERPRINT_KEY` (+ `_VERSION`) | app-wide per app, so every process group sees every value |
| GitHub environment secrets | `phiuto_migrator` DSN, `phiuto_backup` DSN, deploy token | the two credentials no Fly machine may hold (§10.4 step 3, §10.5) |
| Vercel | the Supabase secret key for the waitlist route | stays there; it is the key the `edge` schema grants against (§11.1) |
| Supabase | JWT signing keys | JWKS refreshes on an unknown `kid` |

Rotations use `fly secrets set --stage` followed by a deliberate deploy, so a rotation is never an unplanned rolling restart. Rotation triggers: suspected compromise, a vendor incident, a person leaving, or twelve months. `IDENTIFIER_FINGERPRINT_KEY` is the one secret whose rotation has data consequences rather than only session consequences — its semantics are specified in §11.5 and its rotation is a named step in `key-compromise.md`.

Logs: Fly's 7-day buffer is not relied on. structlog records are exported through the OTel logs exporter to **Logfire EU** (Netherlands) and exceptions to **Sentry EU** (Frankfurt). Both windows are `retention_policy` rows whose class values live in §5.4's retention table and are published on `/privacy`. Logfire's free-tier retention is an approximate figure in the research digest — it is read off the plan page at signup in W0 and written into §5.4's table then.

## 10.7 Alerting and the on-call model

**P1 — email plus phone push to the founder.** Health-check failure sustained 5 minutes; stale `worker_heartbeat` beyond 10 minutes; `ResidencyViolation`; `run_budget` CHECK violation; backup or mirror job failure *or* an empty/short dump; Supabase connections or disk above 80%.

**P2 — daily digest.** Dead-letter rate; claim-lease expiries; over-ceiling frequency; per-source block rate; stuck runs (`running` with no `run_event` for N minutes); open checkpoints past `expires_at`; internal LLM allowance exhausted; Bedrock throttling; Logfire quota; email bounces and complaints.

This subsection is the alert trigger list the rest of the document cites. Routing is Sentry EU alert rules plus a Logfire alert, both to the founder's mailbox and one push channel. This is a **single-operator model with no rota and no external SLA in Phase 0**, and that is stated to design partners rather than papered over; a rota appears when there is a second engineer.

## 10.8 Runbooks

`docs/ops/runbooks/`, written as first exercised: `deploy-and-rollback.md`, `restore-and-verify.md`, `stuck-run-and-dead-letter.md` (all W4); then `erasure.md`, `dsar.md`, `key-compromise.md`, `pause-outbound.md`, `org-offboarding.md` (0b). `phiuto ops` is the operator surface, with its verb list owned by PRD-04 (§13.6); `fly scale count worker=0` is the kill switch until a `pause_outbound` flag earns its place. The first three in outline:

**deploy-and-rollback** — confirm CI green on the merge commit; note the current live digest; run the six ordered steps of §10.4; watch `/readyz`, the error rate and `pg_stat_activity` for ten minutes; on regression, `fly deploy --image <previous digest>` and open an incident note; never `alembic downgrade`.

**restore-and-verify** — take the latest dump and its row-count report; `createdb` a scratch database and restore as `phiuto_migrator`; apply `roles.sql`; point a local `ObjectStore` at the mirror bucket; `phiuto replay recompute <fixture run>` and diff against the committed expectation; record duration as the measured RTO; destroy the scratch database.

**stuck-run-and-dead-letter** — identify runs `running` with no `run_event` for N minutes; check `worker_heartbeat` and `step_result` rows in `claimed` with expired leases; if a worker is dead, confirm the reconciliation sweep has converted its tasks into `source_unavailable` gaps; if the tick was lost, `phiuto ops run tick <run_id>`; if the run is genuinely wedged, cancel it (which ends `cancelled`, never `failed`) and file the trace.

## 10.9 Cost

| item | monthly |
|---|---|
| Fly (`api` + `worker`, egress) | $17-25 |
| Supabase Pro eu-north-1 | $25 |
| Backup mirror bucket | ~€7 |
| Logfire EU, Sentry EU, GitHub Actions (incl. the nightly dump job) | free tiers |
| **Infrastructure subtotal** | **~$45-60** |
| Bedrock (LLM) | the real number — see below |

The LLM line is the variable one. The W1 pre-flight measures tokens and cost per entity on ~10 real company sites; the plan then carries an explicit **per-run cost model**: `internal_cost_per_run ≈ entities × (tokens_in/1e6 × price_in + tokens_out/1e6 × price_out) × (1 + retry_factor)`, from which the sized first internal run (~50 entities), a partner run, and expected monthly spend at N partner runs per week are all derived. The two dials that move it are `html_to_text` reduction and the per-artifact token cap; tiered model routing is deferred with the trigger "monthly LLM spend exceeds infra spend". Supabase's Spend Cap stays **ON** with a usage alert at 80%; a Storage 4xx at month-end is handled as a typed `source_unavailable` gap, not a crash. An AWS Budget alert (no deny action, which would hard-stop the product) covers Bedrock; its threshold is set from the measured figure in W1. `cost per completed goal` is defined over **all approved runs**, delivered and unattainable.

---

# 11. Security, privacy and legal

## 11.1 Role model and the grant lockdown

Five Postgres roles, created by `migrations/bootstrap/roles.sql` (Alembic cannot portably create cluster-level roles) and applied once per environment:

| role | privileges | where the DSN lives |
|---|---|---|
| `phiuto_migrator` | DDL, owner of the seven SECURITY DEFINER functions registered in §11.2 | GitHub environment secret only |
| `phiuto_api` | RLS-bound, no terminal status/money/confidence writes | Fly secret, `api` group |
| `phiuto_worker` | RLS-bound; ledger only via `reserve_budget`, confidence only via `set_confidence`, terminal status only via `transition_run` | Fly secret, `worker` group |
| `phiuto_admin` | RLS-bound with explicit `admin_all` policies on exactly the tables listed in `ADMIN_TABLES` (§11.6) | Fly secret, `api` group |
| `phiuto_backup` | `BYPASSRLS`, `SELECT` on `public` + `dbos`, nothing else | GitHub environment secret only |

`phiuto_backup` is the single BYPASSRLS role and it can only read. No Supabase service key exists in the backend.

**The lockdown (ADR-013, extended).** This subsection is the specification; §10.4's six checks are the deploy-time checklist and §12.3's integration job is the test. Supabase's PostgREST exposes every `public` table and function to `anon`/`authenticated` by default, and Postgres grants EXECUTE on new functions to PUBLIC. The W1 baseline migration sets the Data API's exposed schemas to the single `edge` schema; `public` and `dbos` are never exposed. `REVOKE ALL ON ALL TABLES/SEQUENCES/ROUTINES IN SCHEMA public FROM PUBLIC, anon, authenticated, service_role`; `REVOKE USAGE ON SCHEMA public` from anon/authenticated; `ALTER DEFAULT PRIVILEGES ... IN SCHEMA public, edge` — both schemas named explicitly, for both `postgres` and `phiuto_migrator`.

**The one object in `edge`, named.** The live Next.js route `frontend/src/app/api/waitlist/route.ts` POSTs to `/rest/v1/waitlist_application` with the Supabase secret key and sends no `Content-Profile` header, so PostgREST resolves the unqualified path against the *first* exposed schema. Three constraints follow, and the migration must satisfy all three for §8.6's "keeps working unchanged" to hold:

1. `edge` is the first — and only — entry in the Data API's exposed-schema list.
2. The single object is named exactly `waitlist_application`. It is a view, not the table: `create view edge.waitlist_application with (security_invoker = off) as select id, name, company, email, problem, created_at from public.waitlist_application;` owned by `phiuto_migrator`, which holds INSERT on the base table.
3. The single grantee is `service_role`, and its single privilege is a column-level insert on that view: `GRANT INSERT (name, company, email, problem) ON edge.waitlist_application TO service_role;` — exactly the four columns the live route posts. No SELECT, no UPDATE, no DELETE, and nothing granted to `anon` or `authenticated`. The route therefore must not ask for a representation back; it sends `Prefer: return=minimal`, and an integration test asserts that a SELECT through the view under `service_role` raises `insufficient_privilege`.

The CI privilege scan (`db-privileges`, blocking) enumerates `public`, `dbos` **and `edge`**, asserts `edge` holds exactly that one object with exactly that one grantee and that one privilege, and asserts `graphql_public` is not exposed — so the next migration that drops a helper into `edge` fails the build instead of silently reopening the Data API. Applying G15, **Storage is in scope too**: the `artifacts` bucket and its mirror are private, carry zero Storage RLS policies, and are reachable only through the S3 credential held by the `worker` group; the deploy checklist asserts `storage.buckets.public = false` and `count(storage.policies) = 0`, and the smoke probe asserts an anonymous GET of a known object key returns 400/404. That bucket holds every fetched page, including the `/kontakt` HTML flagged `contains_personal_data = true`.

**Owner.** The lockdown is owned by the engineer who owns `migrations/` (the founder in Phase 0a). It is a named blocking CI job, a named line on the deploy checklist, and a required review item on any PR touching grants, functions or the `edge` schema — three places, because an unowned invariant is not an invariant.

## 11.2 The SECURITY DEFINER contract

This subsection is the register of definer functions; nothing else in the document may introduce one without adding a row here. **Seven** functions are declared `SECURITY DEFINER SET search_path = pg_catalog, public`, owned by `phiuto_migrator` (never `postgres`, never a BYPASSRLS role):

| function | EXECUTE granted to | why it is definer |
|---|---|---|
| `reserve_budget` | `phiuto_worker` | sole ledger write path |
| `set_confidence` | `phiuto_worker` | sole confidence write path |
| `transition_run` | `phiuto_worker` | sole terminal-status write path |
| `promote_global` | `phiuto_worker` | writes NULL-`org_id` rows into the cross-tenant pool |
| `provision_org` | `phiuto_admin` | creates the first org row before any `app.org_id` exists |
| `list_org_members` | `phiuto_api` | reads membership across the caller's own org only |
| `bind_auth_subject` | `phiuto_api` | binds a Supabase subject to a `user_account` |

The first statement of each tenant-scoped function (`reserve_budget`, `set_confidence`, `transition_run`, `list_org_members`) resolves the target row's `org_id` — via `run_id`, or via `record_field → record → run` — asserts it equals `current_setting('app.org_id')::uuid`, and raises `insufficient_privilege` otherwise. `promote_global` asserts the caller's `org_id` owns the source row it is promoting *before* it nulls `org_id` and `run_id`. `provision_org` runs before any `app.org_id` exists and sets the GUC itself (§4.4). `bind_auth_subject` writes `user_account`, a system-class table with no `org_id`, and instead refuses to rebind a non-null subject. Each definition ends `REVOKE EXECUTE FROM PUBLIC; GRANT EXECUTE to exactly one role, named per function`. A CI lint asserts every migration creating a function ends with that revoke/grant pair; seven integration tests, one per function, each include a cross-tenant call that must raise (§12.3).

## 11.3 RLS and how the worker sets context

Four table classes — tenant, global, mixed, system — each with a stated policy and `FORCE ROW LEVEL SECURITY`; the classes, the policy SQL for each and the `table_class.py` map that CI checks them against are §4.2's. What only this section owns is how the GUC those policies read gets set.

There is no dual-mode unit of work: **every** transaction, API and worker alike, opens with `SET LOCAL app.org_id`, issued by the `UnitOfWork` in `platform.db` and by nothing else. The worker takes the value from `run.org_id`, read in the claiming transaction before any other statement. A public-source claim and tenant evidence written in one `StepRecorder` transaction are handled by §4.2's mixed-class policy, not by a mode flag. No worker code path runs with BYPASSRLS — `phiuto_backup` is the only role that has it and it never runs application code (§10.5). The pooled-connection cross-tenant test (org A then org B on the same connection, §12.3) is what proves `SET LOCAL` is not leaking across checkouts.

## 11.4 Egress guard: where it is enforced

Enforced at the httpx transport inside `platform.http`, the only module permitted to import httpx (import-linter contract 10), for every fetch of an untrusted URL — pages, robots.txt, TDMRep, PDFs, any future renderer. Rules: http/https on 80/443 only; resolve all A/AAAA records and reject loopback, RFC 1918, link-local, CGNAT, multicast, ULA (covering Fly's 6PN `fdaa::/16`), `*.internal`, `localhost` and the project's own Fly and Supabase hostnames; connect to the validated IP with `sni_hostname` and the original Host, so TLS still verifies and DNS rebinding cannot swap the target; `follow_redirects=False` with a manual 5-hop loop re-validating each hop; bodies streamed and capped at 10 MB raw and after decompression, 30 s total, permissive content-type allow-list. A rejection is a `Blocked` outcome and a gap, not an exception.

Two ingest paths bypass the transport and are guarded in the parser instead — archives and XML/iXBRL, along with PDF extraction — with the caps, the lxml settings and the pinned taxonomy cache specified in §9.7. The fixtures that exercise both the transport rules and the parser guards are enumerated once, in §12.3. Acquisition rules that sit above the guard (`domain_policy`, `SourceGate.check_acquire`, opt-out signals) are §9.

## 11.5 Keys, tokens and the human output path

Supabase Auth ES256 JWTs are verified locally from JWKS; the active org comes from a `Phiuto-Org` header validated against `org_membership`, with the role read from the row and never from the token. API keys (Phase 1) are a public `prefix` for lookup plus a hash of 32 random bytes, compared in constant time, with `scopes`, `rate_class` and `max_ceiling_eur`.

Action tokens are the Phase 0 spend authority and are treated as key material: 32 random bytes URL-safe, stored as SHA-256, compared in constant time. `checkpoint_action_token.max_authority` is what bounds that authority — action links are restricted to checkpoints whose ceiling delta is zero, so `budget_increase`, `paid_access`, `credential` and `licence` require the API with the `budget:approve` scope, or an operator resolution recorded as `resolved_via='operator'`. The token lifetime, the `/act` response headers, the attempt limits and the resend path are specified in §8.7, which owns that surface.

**The identifier fingerprint key.** ADR-014 makes an HMAC fingerprint the discriminator between a global `source_query_outcome` row and an org-scoped one — global only when the fingerprint is over identifiers (org.nr, LEI, VAT), org-scoped when the query carries free text — so the key behind that HMAC is the hinge of the cross-tenant boundary and is specified here rather than left implicit.

- **What.** `IDENTIFIER_FINGERPRINT_KEY`, 32 random bytes. `query_fingerprint = hmac_sha256(key, scheme || ':' || trust.normalise(value))`, truncated to 128 bits and hex-encoded, computed in `sources.memory` and nowhere else (an import-linter contract pins that).
- **Where.** A Fly secret, one distinct key per environment; local and CI use a fixed test key so fixtures are stable, and a startup assertion refuses the test key when `PHIUTO_ENV=production`. Fly secrets are app-wide, so the `api` process also carries it in its environment; the mitigations are that no API code path reads it, the redaction processors in `platform.logging` match it, and it never appears in a response model.
- **Who rotates.** The engineer who owns `platform` (the founder in Phase 0a). Triggers are §10.6's: suspected compromise, a vendor incident, a person leaving, or twelve months.
- **What happens to existing global rows.** Nothing can be re-keyed: the fingerprint is one-way and the identifiers behind it are deliberately not recoverable. Rotation is therefore a cache invalidation, not a migration. The column that carries it is §5.1's `source_query_outcome.fingerprint_key_version`. `IDENTIFIER_FINGERPRINT_KEY_VERSION` is set alongside the key; lookups match only on the current version, and rows at an older version are ignored on read and removed by the nightly sweeper at the end of their retention window. The visible consequence is a one-cycle step down in the source-reuse metric (§12.2), which `key-compromise.md` names in advance so it is not mistaken for a regression.
- **Blast radius.** With the key, the global outcome pool becomes dictionary-attackable over the Swedish org.nr space, which would turn value-free global rows into tenant-linkable ones. That is the whole reason the key is inventoried in §10.6 rather than treated as configuration.

Encoding of acquired or model-authored text at every boundary where it reaches a human — Jinja `autoescape`, the plain-text filter for `model_generated`, the CSV formula prefix and RFC 4180 quoting — is specified in §8.5 and tested by the hostile-fixture eval in §12.3. Two smaller measures are this section's own: auth responses are constant-shape, and `waitlist_application` keeps no unique email index, both against membership disclosure.

## 11.6 Admin path and `audit_log`

`phiuto_admin` is an ordinary RLS-bound role. Its grant is narrow and enumerated, never `USING (true)`: it receives an `admin_all` policy only on the tables named in `ADMIN_TABLES` in `table_class.py`, and `tests/integration/test_table_classes.py` asserts that no `phiuto_admin` policy exists on any table outside that set. In Phase 0a `ADMIN_TABLES` is empty, because the admin router is 0b — which matters because the `api` group holds the `phiuto_admin` DSN (§11.1), so a wide policy would make every tenant table readable from the API process.

Staff access additionally requires `user_account.is_staff` **and** membership of `PHIUTO_STAFF_SUBJECTS` in Fly secrets. Every admin read and write appends an `audit_log` row: actor subject, org, route, target ids, and a required free-text reason. There is **no ad-hoc SQL against production tenant tables** — the privilege model makes recovery a documented command, which is why the runbooks and `phiuto ops` exist. The `phiuto ops` verb list is owned by PRD-04 (§13.6), including the G18 additions this section depends on: `domain-policy set <domain> <verdict> <basis> <evidence-url>` (so an emailed objection has a supported way in — it was previously "populated by hand" with no mechanism), `dsar open|close`, and `org close`.

## 11.7 PII locality in payloads

`run_event` carries ids, hashes, counts and closed enum codes only; it is append-only and never rewritten, so anything personal landing there is permanently unerasable. Catch-all handlers therefore map exceptions to typed reason codes and never embed `str(exc)` (§6). Personal data is confined to stores that can be nulled or deleted: `claim.value`, `entity`/`entity_alias`, artifact bytes, `llm_call` bodies, `step_result.output`, `checkpoint.question`/`resolution`, clarification answers, `acquisition_task.query`, and the `dbos.*` workflow tables. That confinement is the precondition for §11.8's erasure mechanics.

## 11.8 GDPR posture

**Controller determination** (`docs/privacy/roles.md`, W3). Phiuto is **controller** for data it acquires from public sources on its own initiative and for waitlist and account data; **processor** for data a partner uploads or connects (Phase 1); the partner is an **independent controller** of the delivered dataset. Pre-incorporation there is no legal person to countersign a DPA, so vendor terms are accepted in the founder's own name and re-papered at incorporation — a stated exposure, with incorporation timing in §15.

**Legal basis by data class.**

| class | basis | notes |
|---|---|---|
| Waitlist applications | Art. 6(1)(b) pre-contract / (f) | live today; `/privacy` Art. 13 text ships in W1 |
| Account users | Art. 6(1)(b) | |
| Company data (non-personal) | outside GDPR | the bulk of acquired data |
| Business contact data on company sites | Art. 6(1)(f) | LIA `docs/privacy/lia-company-websites.md` |
| Officer/board data | Art. 6(1)(f) | LIA + DPIA; 0b |
| Sole-trader personnummer | none — **blocked** | rejected at parse time by the `OrgNr` classifier |
| Telemetry | Art. 6(1)(f) | content excluded by construction (§12.1) |

**LIA, DPIA, ROPA, DSAR — who writes them and when.** The founder authors the LIA and `docs/privacy/dpia.md` v0 as marked drafts in **W3**, so the plan's own CI gate does not block the work package in which it fires. Applying G18, W3 also produces `docs/privacy/ropa.md` — Phiuto's own Art. 30(1) record, one table per activity (waitlist, accounts, acquisition, delivery, telemetry, backups), which is a different artefact from the tenant-facing ROPA export deferred to Phase 1 — and `docs/ops/runbooks/dsar.md`, covering access, objection and erasure with the Art. 12(3) one-month clock (extendable by two), an identity check, and a named mailbox owner. The DPIA trigger is "before the first run that stores any artifact or claim with a non-`none` personal-data class", i.e. the **M2 internal run**, since raw `/kontakt` HTML is personal data from that run onward. **Counsel reviews the LIA, the DPIA and the vendor DPAs before M3 entry**; the founder books it, against the external lead time recorded in §15.2 Q5. Nothing here is legal advice.

**Art. 13 and Art. 14.** `/privacy` (Art. 13 for waitlist applicants and account users, plus an Art. 14 section for persons in acquired data) and `/bot` (exact UA string, purpose, opt-out via robots token and TDMRep, contact mailbox, published egress IP, "no third-party proxies in Phase 0") ship in W1, linked from the footer, with a CI check that the URL literal inside the UA constant returns 200. Every fetch carries a `From:` header. `art14_handling='notice'` is **CI-forbidden in 0a** because no notification mechanism exists, so fields that would acquire an email address are not acquirable in 0a; the notification path (a `data_subject_mention` row, 30 days) is Phase 1. Art. 14(5)(b) reliance is documented per source.

**Retention, the sweeper and the provenance constraint.** The retention classes and their values — website raw artifacts, filings, LLM bodies, delivery snapshots, DBOS workflow tables, the Logfire and Sentry windows, `waitlist_application`, `usage_event` and `notification` — are the table in §5.4, which is the single place they are stated and the place the registry and the sweeper read them from. One of those values carries a legal question rather than an engineering one and so is noted here: website raw artifacts were shortened to 90 days because whole pages retained for audit are arguably a different purpose from TDM under DSM Art. 4(2) — a counsel question in §15 Q10, and a one-config-value change either way.

The nightly sweeper tombstones then deletes in two phases across primary and mirror, on the Stockholm day boundary of §10.1. It purges *content* — artifact bytes, `claim.value` — while keeping rows, hashes and provenance edges, so `record_field_evidence` never dangles and the deferred provenance trigger continues to hold. That is the whole reason the trigger requires an evidence *row* rather than a readable value.

**Erasure, and what cannot be erased.** The erasure runbook names every store it visits: `claim.value`, `entity`/`entity_alias`, artifacts and their mirror copies, `llm_call` bodies, `step_result.output`, `checkpoint.question`/`resolution`, clarification answers, `acquisition_task.query`, and `dbos.*`. Values are nulled with `erased_at`, artifacts redacted, affected fields turned into `erased_on_request` gaps, and — because delivered payloads are content-addressed snapshots whose manifest asserts per-field hashes — erasure writes **delivery version n+1** rather than rewriting version n, which is also what moves `erasure_epoch` and therefore changes the `W/"{manifest_hash}.{erasure_epoch}"` validator, so a cached reader cannot keep serving erased data (§5.2, §8.5). What cannot be erased, and is said plainly on `/privacy`: `run_event` (ids, hashes and codes only, by design); one-way hashes, including the identifier fingerprints of §11.5; and backup snapshots inside their retention window, where erasure is replayed as a step in the restore runbook.

**Sub-processors, DPAs and the residency claim.** `subprocessor` carries `name, purpose, region, data_categories, entity_country, transfer_mechanism, dpa_ref, dpa_accepted_at` and is the published list.

| processor | purpose | data location | entity | mechanism |
|---|---|---|---|---|
| Supabase | Postgres, Auth, Storage | eu-north-1 | US | DPA + SCCs |
| Fly.io | compute | arn | US | DPA + SCCs |
| AWS (Bedrock, SES) | inference, partner mail | eu-north-1 | US | DPA + SCCs, `data_retention_mode=none` |
| Vercel | marketing site, waitlist route | arn1 | US | DPA + SCCs |
| Resend | founder mail (interim) | US metadata | US | DPA + SCCs |
| Sentry | errors | Frankfurt (account metadata US) | US | DPA + SCCs |
| Logfire | traces, logs | Netherlands | US | DPA + SCCs |
| GitHub Actions | CI, nightly `pg_dump` (tenant data in transit, not at rest) | US runners | US | DPA + SCCs |
| Backup mirror | artifact mirror | eu-north-1 or Hetzner HEL1 | US / DE | DPA (+SCCs if AWS) |

Applying G18, `frontend/vercel.json` gains `regions: ["arn1"]` in W1 — today it has no `regions` key, so the one endpoint processing real personal data runs in Vercel's default US region. And the buyer-facing sentence is corrected. It must **not** read "Resend's US metadata is the one known egress". It reads: *data is located in the EU under Art. 28 terms and standard contractual clauses; every processor except the mirror provider, if Hetzner is chosen, is US-controlled, so US CLOUD Act exposure is not eliminated; the sovereign path (Hetzner or Scaleway compute plus EU object storage) is available without code change because everything sits behind Docker, S3, OTel and SMTP ports.* The same text appears on `/privacy`.

**Org offboarding** (0b; trigger: first partner contract signed). `org.status ('active','closing','closed')` and `closed_at`; `phiuto ops org close` exports a final bundle through the delivery-snapshot writer, writes a `retention_policy` row with a grace period, then deletes tenant rows and artifacts across primary and mirror. What legitimately survives is the ADR-014 global material: value-free structure (`criteria_template` shapes, `strategy_template` paths, `source_edge`, identifier-fingerprinted `source_query_outcome`) and public-source claims and entities with null `org_id`. Runbook: `docs/ops/runbooks/org-offboarding.md`.

---

# 12. Observability, the six metrics, testing and quality gates

## 12.1 Structured logging and tracing

structlog 26 emits JSON to stdout in both processes. What is bound, and where: the API middleware binds `trace_id`, `request_id`, `org_id` and `principal_kind`; `StepRecorder` binds `run_id`, `attempt_no`, `step_key` and `claim_token` id at claim time; `MeteredModel` binds `model_id`, `prompt_version` and `reservation_id`; the process binds `phiuto_env`, `engine_version` and `executor_id` at start. Redaction processors live in `platform.logging`: an email pattern, the `OrgNr` classifier (which also matches personnummer shapes), a bearer/API-key pattern, a pattern matching `IDENTIFIER_FINGERPRINT_KEY` (§11.5), and a value-length truncation. The same regexes are reused by Sentry's `before_send`.

OTel SDK 1.44 spans run API request → tick → step → model request, via the explicit FastAPI, SQLAlchemy and httpx instrumentors (0.65b0). Content never leaves the process: production sets Pydantic AI `InstrumentationSettings(include_content=False, include_binary_content=False)` (content is on by default and prompts carry page text and contacts), Sentry `send_default_pii=False` with `max_request_body_size='never'`, an OTel span processor that drops `gen_ai.*` content attributes as a backstop, and DBOS OTLP export off. **One test** pushes a fixture LLM step and API request carrying a planted name, email and personnummer through the *configured* exporter and asserts no content attribute survives.

Logs are diagnostics. `run_event`, `step_result`, `llm_call` and `budget_ledger` in Postgres are the audit record — Fly's 7-day buffer is never relied upon.

## 12.2 The six metrics, defined at SQL level and pinned by the fixture run

All six are views in `records/adapters/metrics.sql`, emitted as OTel gauges, materialised nightly into `metric_daily` from 0b, and each pinned by a test in `tests/metrics/test_metrics_views.py` against the seeded fixture run from `phiuto seed`. A PR that changes a view must change its pinned number in the same PR.

| metric | numerator / denominator | pinning test |
|---|---|---|
| Goal completion rate | `count(distinct run) filter (where status='delivered')` / `count(distinct goal)` joined to `approval`, per `goal_type`, 30-day window on `run.finished_at` | fixture + one seeded `unattainable` run → exactly 0.5 |
| Accuracy | `count(*) filter (verdict='correct')` / `count(*) filter (verdict in ('correct','incorrect'))` over `audit_sample` joined to `record_field` where the field's materiality is `critical` or `material`, grouped by confidence bucket (0-0.5, 0.5-0.8, 0.8-0.95, 0.95-1.0) | 0a: view exists, returns zero rows, and the test asserts *that* plus correct stratification over a seeded `audit_sample` fixture (`audit_sample` ships in 0a per §5.2; the view returns zero rows until the founder enters the first sample) |
| Coverage | `avg(delivery.coverage)` over the latest `delivery` version per run; `delivery.coverage` = satisfied material criterion weight / total material criterion weight, written by the evaluator | test asserts the view's value equals the evaluator's recomputation on the fixture, so the metric and the delivered payload cannot drift |
| Cost per completed goal | `sum(amount_eur) filter (entry='spend' and scope='external')` and `... scope='internal'`, reported separately and summed, over `count(distinct run_id)` for **all approved runs that reached a terminal state**, delivered and unattainable | fixture at €0 external plus a seeded internal spend → external 0, internal > 0, sum equal to their addition |
| Human intervention rate | `count(checkpoint) filter (resolved_via in ('user','action_link') and kind <> 'plan_approval')` / `count(distinct run)`; `operator` resolutions excluded | fixture with one clarification and one plan_approval → 1.0 per run, not 2.0 |
| Source reuse rate | `claims_reused / claims_needed` — claims served from ClaimCache over claims the approved plan required — plus dead ends avoided (`source_query_outcome` consultations with outcome ≠ `hit`) and entities reused, with `llm_cost_avoided_eur` and `fetches_avoided` on `delivery` | run 1 over the fixture → 0; run 2 over the same entity set → > 0 with non-zero avoided counters. v1's definition saturated near 100% after run two and measured nothing |

A fingerprint-key rotation (§11.5) drops the reuse metric for one cycle by design; `key-compromise.md` records the expected step so it is not read as a regression.

## 12.3 The test pyramid

**Unit (Hypothesis).** `trust.confidence`: monotone in independent agreeing roots, invariant under duplicates from one root, bounded, absence asymmetry, and self-reported evidence never raises verification status. Ledger arithmetic: no interleaving exceeds a ceiling; live reservations at configured queue concurrency stay below a fixed fraction of the internal allowance. Entity merge idempotence, and merge-then-revert restoring pre-merge resolution for both tenants. Licence verdicts, gap generation, the `OrgNr` classifier.

**The single fixture list for the egress and parser guards** (§11.4 states the rules, §9.7 the parser numbers; this is the one place the fixtures are enumerated, and SRC-02's AC cites it rather than repeating it). Transport fixtures, respx-backed: DNS rebinding; redirect-to-6PN; redirect-to-localhost; redirect chain exceeding 5 hops; non-80/443 port; body exceeding 10 MB raw; gzip bomb exceeding 10 MB decompressed; disallowed content type. Parser fixtures: entity-expansion bomb; network DTD reference; unresolvable taxonomy reference outside the pinned cache; zip bomb by ratio; zip exceeding the member count; zip exceeding total uncompressed size; `../` archive member; absolute-path archive member; PDF with a remote resource reference.

**Integration (testcontainers postgres:17, against the real bootstrapped roles).** Metadata-driven RLS isolation per table class, including the assertion that no `phiuto_admin` policy exists outside `ADMIN_TABLES` (§11.6); a cross-tenant test running org A then org B on the same pooled connection; append-only, provenance, approval-required, clarification and global-claim triggers; the `run_budget` CHECK; **seven definer privilege tests, one per function in §11.2's register, each including a cross-tenant call that must raise**; the ADR-013 scan (§11.1) and PostgREST probe, which assert the `edge` schema holds only `edge.waitlist_application` with `INSERT` to `service_role`, that a SELECT through it raises, that `graphql_public` is not exposed, and that the Storage checks hold; the identifier-authority trigger; crash injection (kill a worker mid-task, restart); two workers racing one step past the lease (one `done`, one `LostClaim`, exactly one `spend`, one `step.done`); a child raising a non-retryable exception and a child force-cancelled, each reaching `evaluate` with a `source_unavailable` gap within one sweep; 50 concurrent settlements racing a tick with zero unrecovered deadlock aborts and contiguous `seq`; cancel during an injected 10 s LLM step; resolve a checkpoint with the worker stopped, then start it and assert the tick runs; deploy safety with an older `engine_version`; the two ADR-002 gates.

**Contract.** Schemathesis 4.26 **configured, not merely named**: `from_asgi` against the app factory with a `FakeRunEngine` in the composition root, an auth provider minting a fixture-org key, a `before_call` hook stamping a fresh `Idempotency-Key`, the SSE route excluded (covered by its own test), the Problem model registered as the default 4XX/5XX, and a CI assertion that **every operation reached at least one 2xx**, so the job cannot go green on 4xx shapes alone. Plus the OpenAPI snapshot, `oasdiff breaking`, generated `supplier.v1.json` validated against the real `site_payload.json`, and the CSV projection against `supplier.v1.csv.json`.

**Sources.** vcrpy cassettes with `filter_headers` on Authorization and source API keys; gitleaks plus the redaction regexes and the `OrgNr` classifier run over `tests/cassettes/` in pre-commit and CI; website fixtures are synthetic or drawn only from pages recorded `contains_personal_data=false`; adapter models are lenient at runtime with the strict unknown-field assertion living in a drift test that files `source_change_watch`. **Live suites move off US GitHub runners** onto a scheduled Fly machine in `arn` against staging with a dedicated fixture org; GitHub CI runs cassette-backed tests only.

**Replay.** Manifest hash stability in 0a; both replay modes plus the memory-mutation zero-diff test in 0b; the restore drill's `phiuto replay recompute` reuses the same fixture.

**Evals (pydantic-evals).** Requirements compilation over 30 statements; extraction per source against the 50 hand-audited Swedish companies; strategy scoring (cheapest path chosen at €0); and a **hostile fixture page in 0a** — wrong org.nr, false certification claim, an injected instruction, `=cmd|…`, `<script>` and a markdown link — asserting zero claims, zero identifiers and zero enqueued URLs from injected text, and that none of the hostile strings survive unescaped into the CSV or the rendered `/act` page. This is the test for §8.5's output-encoding mechanism. Expanded to a 10-page injection set in 0b.

**Supply chain.** A blocking `pip-audit`/OSV scan on the locked dependency set, a licence allow-list job denying AGPL/SSPL/GPL for anything linked into the image (which is why PDF text extraction uses **pypdfium2**, not PyMuPDF), a CycloneDX SBOM produced at image build and attached to the release, and a weekly base-image rebuild pinned by digest.

## 12.4 What CI blocks on

Job graph: lint (Ruff 0.16) → pyright strict → import-linter (eleven contracts) → unit → integration (testcontainers) → `alembic check` + single-head + up/down/up → `db-privileges` scan → Schemathesis (with the every-operation-2xx assertion) → contract snapshot + `oasdiff breaking` → replay fixture → metrics views → supply chain → docker build → deploy. **All of those block merge.** Non-blocking: the nightly eval suite (which becomes blocking on the golden set in 0b) and the weekly live source suite, whose failures file `source_change_watch` rows rather than red builds. Matrix 3.13/3.14 for lint and unit; the full suite runs on the deploy interpreter chosen by the W1 `uv lock --python 3.14` gate.

## 12.5 The test or artefact that demonstrates each milestone

§13.5's exit criteria are the contract; a milestone changes there and only there. This table names the test, fixture or artefact that demonstrates each of them, so an engineer can see what has to go green without a second, differently worded list of criteria.

**M1 — platform and engine tables.**

| exit criterion (§13.5) | demonstrated by |
|---|---|
| Roles exist and the privilege model holds against them | `roles.sql` applied to a fresh cluster in the testcontainers fixture, then the RLS suite and the seven definer privilege tests of §12.3 run against those real roles |
| The Data API and Storage are locked down | the `db-privileges` CI job and the PostgREST probe, covering `public`, `dbos`, `edge`, `graphql_public` and the Storage assertions (§11.1) |
| ADR-002 gate (a) — executor-scoped adoption | the adoption test: an orphaned task adopted within 90 s with exactly-once settlement |
| ADR-002 gate (b) — connection budget | two worker machines plus synthetic API load against the staging Supabase project for 30 minutes, `pg_stat_activity` below 45 with no pool waits (§10.3); the same staging pass runs `tests/integration/test_pooler_settings.py`, whose verdict is written into `docs/adr/0016-pooler-settings.md` before the DB settings are frozen |
| The app is deployable | `/healthz` and `/readyz` answering on Fly `arn` after a full §10.4 run |
| `uv lock --python 3.14` resolved (or 3.13 selected and recorded) | the committed `uv.lock` plus §12.4's matrix pinned to the interpreter it chose, with the reason recorded in the lock PR if 3.13 wins |
| W1 probe and Bedrock pre-flight JSON committed | the probe and pre-flight outputs under `tests/fixtures/preflight/` — reachability, robots posture, name→domain hit rate and on-site certificate/CB presence over the 20 sample sites, plus tokens and cost per entity over ~10 sites, which is what §10.9's per-run cost model is sized from |

**M2 — first internal end-to-end €0 run.**

| exit criterion (§13.5) | demonstrated by |
|---|---|
| A goal compiles and cannot run unapproved | the compilation fixture plus the approval-required trigger test (no `run` row without an `approval`) |
| The run reaches `delivered` at zero external spend | the seeded fixture run, asserted against `budget_ledger` `scope='external'` summing to 0 |
| Every obtained field is grounded and scored | the provenance trigger test (≥1 `record_field_evidence` per obtained field) plus a computed confidence on each |
| The six metrics are real | `tests/metrics/test_metrics_views.py` returning the pinned fixture numbers of §12.2 |
| Replay is exact | `phiuto replay recompute` over the fixture run producing a zero diff |
| ≥50 candidates materialised and ≥60% of their domains verified | the M2 run's own counts: the candidate set materialised from the bulk file by SNI + status, and the fraction of those domains org.nr- or name-verified by a `domain_binding` step |
| `contracts/site_payload.json` committed from the real delivery | the contract file generated from the M2 delivery, plus §12.3's assertion that the generated `supplier.v1.json` validates against it |
| Telemetry carries no content | the single redaction-exporter test of §12.1, run against production settings |

**M3 — 0b-1 complete, first design-partner run.**

| exit criterion (§13.5) | demonstrated by |
|---|---|
| The backup is restorable | the `restore-and-verify` runbook executed end to end before the first partner run, with the measured duration recorded as the RTO (§10.5, §10.8) |
| `phiuto ops` covers the operator verbs | a scripted pass over org create, goal create, plan start, checkpoint list/resolve and resend against staging, per PRD-04's verb list (§11.6, §13.6) |
| The readers agree | the **two-reader (JSON/CSV) equivalence test**; it becomes three-way when the agent reader ships with `/acquire` in Phase 1 (§8.5, §14) |
| Erasure works end to end | the `erasure.md` runbook exercised on the fixture run, producing delivery version n+1, a changed `W/"{manifest_hash}.{erasure_epoch}"` validator, `erased_on_request` gaps and no dangling evidence |
| The legal file is signed off | counsel sign-off recorded on the LIA, `dpia.md`, `ropa.md`, `dsar.md` and the vendor DPAs (§11.8) |
| A real partner can be served | one design-partner run completed through the action-link path with SES-delivered mail |
| The legal-ops one-pager is published | the published one-pager, linked from `/privacy`, covering the controller determination, the sub-processor list and the DSAR mailbox (§11.8) |
| Revenue and certification arrive as typed gaps, not silence | the partner delivery's gap manifest carrying a typed gap for every unobtained revenue and certification field, asserted by the two-reader equivalence test over the same delivery |

**M4 — partner-ready (0b-2).**

| exit criterion (§13.5) | demonstrated by |
|---|---|
| Both replay modes are exact | the 0b replay suite, including the memory-mutation zero-diff test |
| Extraction quality is defended | the golden-set evals meeting their thresholds as a blocking CI job (§12.4) |

# 13. Delivery plan

Phase 0a's internal headings are **work packages W0–W4, not calendar weeks**; W0 begins Monday 2026-09-14. The only calendar in the engineering plan is M0–M4 in §13.5, and every dated commitment elsewhere in this document is expressed relative to a milestone or a trigger. The single exception is §15.2's founder deadlines, which are dated because they buy external lead time that no milestone controls.

## 13.1 W0 — founder checklist

Nothing here is engineering work, and all of it has external lead time. Every source adapter has a cassette fallback and the LLM port has a `FakeLLM` (§9, §7), so a slow registration delays a *source*, never the engine.

| Item | Why it blocks | Lead time | Owner |
|---|---|---|---|
| Bolagsverket VDM *kundanmälan*, test **and** production keys | Only free structured company source in 0a; without it the bulk file and VDM adapter run on cassettes only and M2 cannot be a real run | Unverified; assume 2–4 weeks. Settled by the founder recording the actual reply date in `docs/adr/0017-source-lead-times.md` | Founder |
| SCB Företagsregistret registration under the new API-key scheme | 0b-2 source; registration is slow and the auth scheme migrated in 2026, so start it now | Unverified, assume 3–6 weeks | Founder |
| Swedac courtesy email (PSI re-use notice) | Politeness before the 0b-2 accredited-body lookup; also the paper trail for the compliance pack | 1 week, no response needed | Founder |
| AWS Organization + dedicated member account; Bedrock model access for the four `eu.anthropic.*` ids; `data_retention_mode=none`; SCP denying any other mode; eu-north-1 quota requests; Anthropic use-case form | ADR-001 is the irreversible decision; the W1 pre-flight cannot run and no LLM call is lawful until retention mode is confirmed on the real account | 3–10 days; quota increases can be longer | Founder |
| Supabase Pro, eu-north-1, **two projects** (`phiuto-prod`, `phiuto-gate` — the latter becomes `phiuto-staging`) | ADR-002 gate (b) must run against a real Supabase project with §10.3 pool settings in W1, not against production | Same day, $25/project/month | Founder |
| Fly.io account, `arn` capacity check, dedicated egress IPv4 for the `worker` app | ADR-009; the IP is published on `/bot` in W1 and the capacity claim is unverified. Test that settles it: provision two `worker` machines in `arn` in W0 and keep them | Same day; capacity answer immediate | Founder |
| Logfire EU and Sentry EU projects, EU data region selected at creation | Region cannot be changed later; §11's residency inventory names both | Same day | Founder |
| `phiuto.com` as a verified sending domain (DKIM, SPF, DMARC `p=none`), `/bot` mailbox, SES eu-north-1 **production access request** | Phase 0 partner interaction is entirely email (ADR-015); today's only sender is `onboarding@resend.dev`, which delivers to the founder alone. SES sandbox exit has review lead time (unverified; the request itself settles it) | DNS 1 day; SES review 1–5 days | Founder |
| Sample of 20 target supplier sites (real Swedish manufacturers, with org.nr) | Input to the W1 probe: reachability, robots posture, name→domain hit rate, and how many carry a certificate number or CB name on-site | 1 day | Founder |
| 2–3 partner goal statements, in the partner's own words | Feeds the 30 requirement statements (Track F) and decides which fields M2 must deliver | 1 week of calls | Founder |
| Legal drafts kicked off: counsel engaged, incorporation decision, vendor DPA inventory (Supabase, Fly, AWS, Resend, Sentry, Logfire, GitHub, Vercel, mirror) | LIA/DPIA land in W3 as founder-authored drafts; counsel review is booked before M3 and counsel has a diary | Engagement 1–2 weeks | Founder + counsel |
| Payment card on AWS, Fly, Supabase; AWS Budget alert threshold set | ADR-004's caps are meaningless without a cash backstop; §15 Q3 sets the number | Same day | Founder |
| `frontend/vercel.json` gains `regions: ["arn1"]` | The marketing site is in the residency inventory the compliance pack claims | 1 hour | Founder |

## 13.2 W1 — the interface freeze

Before any parallel work starts, one PR freezes the seams. Everything else can move behind them.

| Frozen artefact | Contents |
|---|---|
| `src/phiuto/engine/ports.py` | `RunEngine(start_tick, enqueue_task, cancel, status)`, `StepRecorder`, `LLMPort`, `ObjectStore`, `SourceClient`, `ConfidenceWriter`, `BudgetReservePort`, `RunTerminatorPort` |
| `src/phiuto/engine/domain/events.py` | The **closed `run_event.kind` enum** and one Pydantic payload class per kind, all deriving from a base that permits ids, hashes, counts and closed enum codes only (§6 PII locality). The enumeration itself is §6.2's table |
| `src/phiuto/engine/domain/errors.py` | The frozen `Unobtainable` shape, constructed identically everywhere: `Unobtainable(reason_code, reason_detail, close_cost_eur, exc_type, trace_hash)` — `reason_code` from the closed `gap.reason_code` enum (§13.6 TRU-13); `reason_detail` optional, `model_generated=true` and length-capped, never a raw exception message; `close_cost_eur` optional `numeric(14,6)`, the estimated cost of closing the gap and the value `gap.close_cost_eur` receives; `exc_type` the exception class name and `trace_hash` a hash of the traceback, both diagnostic-only and never delivered. No section constructs it with a positional third argument of any other meaning |
| `contracts/step_result.schema.json` | `StepKey` composition (including prompt, schema and normaliser versions), `claim_token`, the `claimed → done/failed` state machine and the re-claim predicate |
| `contracts/checkpoint.v1.json` | The typed discriminated unions `checkpoint.question` and `checkpoint.resolution`, discriminated on `kind`, closed at the six kinds ENG-12 fixes. Every payload carries `checkpoint_id`, `kind` and `schema_version`, permits ids, hashes, decimals and closed enum codes only, and length-caps any `model_generated` prose. **`clarification`** — question `{requirement_key, prompt, options[]?, free_text_allowed}`; resolution `{option_id \| answer_text, answered_by}`. **`plan_approval`** — question `{plan_id, est_external_cost_eur, est_internal_cost_eur, est_coverage, proposed_ceiling_eur}`; resolution `{approved, ceiling_eur, internal_cost_billed}`. **`budget_increase`** — question `{scope, current_ceiling_eur, requested_delta_eur, reason_code}`; resolution `{approved, new_ceiling_eur}`. **`credential`** — question `{source_id, credential_kind, instructions_url}`; resolution `{approved, credential_ref, declined_reason?}` — `credential_ref` is a secret-store handle and the secret itself never enters the payload. **`licence`** — question `{source_id, licence_class, terms_url, obligations[]}`; resolution `{accepted, accepted_by, accepted_at}`. **`paid_access`** — question `{source_id, unit_price_eur, expected_units, total_eur}`; resolution `{approved, ceiling_delta_eur}`. ENG-12, PRD-05 and the `/act` page all render from this file |
| `registry/schema/source.schema.json` | The source-registry YAML schema: `kind`, `licence_class`, `ledger_scope`, `reliability_class`, `rate_limit`, `personal_data`, `art14_handling`, `derives_from`, and per field `prior_hit_rate` with its mandatory justifying comment (§5.1) |
| `contracts/openapi.snapshot.json` | Stub routers returning typed empties; the RFC 9457 Problem model and the `code → HTTP status` table; `generate_unique_id_function` pinned |
| `contracts/supplier.v1.json`, `contracts/supplier.v1.csv.json`, `contracts/field_dictionary/supplier.yaml` | Generated from a stub `DeliveredRecord.model_json_schema()` with a fixed `$id`; the hand-authored field dictionary is the only hand-written file of the three |

**Reviewers.** With a team: the freeze PR requires sign-off from the Track A owner and the Track D owner, and no other PR merges until it lands. Solo: the founder reviews it against a written checklist 24 hours after writing it, then tags `freeze/interfaces-v1`. After the freeze, a change to any of these files requires an ADR amendment in `docs/adr/` plus a green `oasdiff breaking` and a JSON-schema diff attached to the PR.

## 13.3 The ADR-002 gates — a timeboxed spike

**When.** W1, 2–3 days, against the `phiuto-gate` Supabase project created in W0, using the §10.3 pool settings (`sys_db_pool_size=5`, app engine `pool_size=5, max_overflow=2`, one LISTEN session per worker) — not the DBOS quickstart defaults. Not testcontainers: gate (b)'s direct-backend count is unmeasurable there.

**Gate (a), executor-scoped recovery.** Two Fly `worker` machines with `executor_id = FLY_MACHINE_ID`; run 20 injected kills of a machine mid-task. *Pass*: every affected run reaches a terminal state within 3 minutes of the `run_watchdog`'s 90-second staleness threshold; zero duplicate `budget_ledger` spend rows; `run_event.seq` contiguous per run; no workflow left PENDING against a dead executor after `recover_pending_workflows`.

**Gate (b), connection budget.** Two workers plus synthetic API load for 30 minutes. *Pass*: `pg_stat_activity` stays below 45 backends with zero pool-wait events recorded.

**On failure.** Either gate failing selects `engine/adapters/tick_engine.py` — the `FOR UPDATE SKIP LOCKED` tick engine — which is already priced at ~3 weeks and slides M2 by that amount. Because step leases, the batch join and per-source politeness are Phiuto-owned (§6), the fallback reuses them unchanged; what is rewritten is enqueue, recovery and the scheduled sweeps. Either verdict is recorded the same day as an amendment to `docs/adr/0002-run-engine.md` with the measured numbers.

## 13.4 Tracks and the critical path

Track letters map one-to-one onto the backlog prefixes in §13.6: **A = ENG, B = TRU, C = SRC, D = API, E = PRD, F = the founder-owned tickets (PRD-06, PRD-08, PRD-09's copy half and the whole of §13.1), G = INF.** No ticket belongs to a track that is not in this table.

| Track | Scope | Skills needed | Owner (solo → team of 3) |
|---|---|---|---|
| **A — engine** (ENG) | Orchestrator `next_phase`, `StepRecorder`, DBOS adapter, queues, batch join, sweeps, cancel, recovery, replay | Senior Python, Postgres concurrency (row locks, SKIP LOCKED, isolation levels), distributed-systems failure reasoning | Founder → engineer 1 (lead) |
| **B — trust and records** (TRU) | Trust kernel, `trust.normalise`, `corroboration.v1`, evidence and entity tables, delivery snapshot, exports, metric views, audit sampling | Pure-functional Python, property-based testing (Hypothesis), data modelling, careful arithmetic | Founder → engineer 3 |
| **C — sources and LLM** (SRC) | Registry, VDM and bulk adapters, `website_discovery`, `SourceGate`, egress guard, artifact store, `MeteredModel`, residency pre-flight, extraction agents, grounding | HTTP/crawling, HTML parsing, Pydantic AI, security-minded network code, prompt discipline | Founder → engineer 2 |
| **D — API and contract** (API) | App factory, JWKS auth, routers, Problem model, idempotency, SSE, OpenAPI snapshot, Schemathesis | FastAPI, API design, contract testing | Founder → engineer 2, after C |
| **E — product surface** (PRD) | `/privacy`, `/bot`, `/act` pages, `phiuto ops`, notification plumbing, later the logged-in app | Jinja/HTML, CLI ergonomics, some Next.js | Founder → founder, with engineer 3 on `/act` |
| **F — founder** | Registrations, accounts, legal drafts, source-registry review, the 50-company golden set (from W2, ~10/week), 30 requirement statements (W1–W3), partner calls, `/product` copy | Domain knowledge, Swedish registers, GDPR literacy | Founder → founder |
| **G — platform** (INF) | Repo skeleton and dependency policy, CI, Docker image and Fly process groups, `roles.sql`, Alembic baseline and the ADR-013 lockdown, deploy pipeline, backups and the restore drill, staging, OTel/Sentry/structlog, alerting routes, supply-chain and cost guards, secrets inventory | Python packaging and `uv`, GitHub Actions, Postgres administration and privilege modelling, Fly and Supabase operations, security tooling | Founder → engineer 1, with the founder holding every account and payment credential |

**Critical path:** W0 accounts → INF repo/CI/image/Fly deploy (G) → engine tables, tick and `StepRecorder` (A) → registry, `SourceGate`, egress guard and the LLM port (C) → plan workflow and run loop (A+B integration) → delivery snapshot (B) → concierge partner mode (E). B and D run alongside A from W2 once the freeze holds. C is unblocked by cassettes and `FakeLLM` regardless of registrations. E and F never block the path. A second engineer takes C then D; a third takes B; G stays with the engineer who owns A, because every one of its tickets gates that track's CI.

## 13.5 Milestones

Assumptions, stated so the ranges can be argued with: **solo** assumes ~3.5 engineering days per week, Track F consuming the rest; **three engineers** means three senior backend engineers plus ~1 week of onboarding each, and does not compress work that is serial by nature. Re-baseline after M1.

The exit criteria below are the contract for milestone completion. §12.5 names only the tests and fixtures that demonstrate each one, so a change to a milestone is a one-place edit here.

| Milestone | Entry criteria | Exit criteria (testable) | Solo | Team of 3 |
|---|---|---|---|---|
| **M0 — accounts and lead times** | W0 starts | Every row of §13.1 either done or has a dated acknowledgement; both Supabase projects exist; two `arn` worker machines provisioned; the 20 sample sites and 2–3 goal statements are files in the repo | wk 0–1 | wk 0–1 |
| **M1 — platform and engine floor** | M0 done for AWS, Supabase, Fly; interface freeze tagged | Both ADR-002 gates passed and their verdicts — including the §10.3 pooler-settings verdict — written into `docs/adr/0002-run-engine.md` and `docs/adr/0016-pooler-settings.md`; `roles.sql` applies to a fresh cluster and the metadata-driven RLS + privilege suites are green against those real roles; `/healthz` and `/readyz` deployed to Fly `arn` from a digest-pinned image; ADR-013 PostgREST probe returns nothing; `uv lock --python 3.14` resolved (or 3.13 selected and recorded); W1 probe and Bedrock pre-flight JSON committed under `tests/fixtures/preflight/` | wk 2–3 | wk 1.5–2 |
| **M2 — first internal end-to-end €0 run, and the first partner-visible artefact** | M1 exit met; registry rows for VDM, bulk, `se.website.discovery`, `se.website` and `eu.ecb.fx` merged; `eu.vies` merged or its omission recorded against §15 R6; egress guard live | ≥50 candidate entities materialised from the bulk file by SNI + status; ≥60% of those domains org.nr- or name-verified by a `domain_binding` step; ≥1 grounded claim per verified entity; `manifest.json` hash stable across two replays; €0 external spend; internal LLM cost within the pre-flight estimate ×1.5; the six metric views return non-null against this run; `contracts/site_payload.json` committed from the real delivery. **Then, within 3 working days: the first partner-visible artefact** — `records.jsonl`, `records.csv` and the gap manifest for one real partner goal statement, emailed by the founder as a presigned link with the gap report as the headline | wk 6–8 | wk 4–5 |
| **M3 — 0b-1 complete, first design-partner run** | M2 artefact sent and partner feedback captured; counsel review of LIA, DPIA and DPAs complete; SES out of sandbox | A partner receives a `plan_approval` email, approves via `/act/{token}` with no login and no operator step, and receives a delivery; staging exists and production is promoted by digest; the restore drill passes (dump restored to a scratch DB, `ObjectStore` pointed at the mirror, `phiuto replay recompute` zero-diff); `phiuto ops` covers org create, goal create, plan start, checkpoint list/resolve, resend; legal-ops one-pager published; revenue and certification fields delivered as typed gaps, not silence | wk 10–13 | wk 7–9 |
| **M4 — partner-ready (0b-2)** | M3 done; ≥2 partner runs completed | SCB, iXBRL (K2/K3 golden files across three taxonomy years), PDF text layer, Swedac + CB registers as `corroborates` roots, GLEIF/VIES corroboration, learned `source_edge`, re-planning with `budget_increase`, memory write-back, ClaimCache, admin views + `audit_log`, API keys, both replay modes and the evals set green in CI | wk 24–28 | wk 12–16 |

A failed ADR-002 gate adds ~3 weeks to M2 and everything after it.

## 13.6 Ticket backlog

Format: **ID — goal.** Deps. AC. Tickets are backlog entries, not specs; the specification is §3–§12.

### Track INF (Track G) — platform, CI, operations

**INF-01** Create `backend/` skeleton, `pyproject.toml` with PEP 735 groups, `uv.lock`, Ruff/pyright/prek config. Deps: none. AC: fresh clone runs `uv sync` and a green empty suite; Ruff `select` list explicit; pyright strict on `trust/`, `domain/`, `application/`.
**INF-02** GitHub Actions CI: lint, unit, integration (testcontainers postgres:17), import-linter, single-Alembic-head, gitleaks. Deps: INF-01. AC: matrix 3.13/3.14; full suite only on the deploy interpreter; a broken import-linter contract fails the job.
**INF-03** `uv lock --python 3.14` against the full 0a+0b dependency set including `pypdfium2` and `lxml`. Deps: INF-01. AC: either lock resolves and 3.14 is the deploy interpreter, or 3.13 is selected and the reason is written into `docs/adr/`.
**INF-04** Dockerfile and Fly `fly.toml` with process groups `api` and `worker`, `kill_signal=SIGTERM`, `kill_timeout=120`. Deps: INF-01. AC: one image, two groups and no others; `arn` deploy of `/healthz` returns 200; worker has the dedicated egress IPv4.
**INF-05** `migrations/bootstrap/roles.sql` creating `phiuto_migrator`, `phiuto_api`, `phiuto_worker`, `phiuto_admin`, `phiuto_backup`. Deps: INF-02. AC: applies to a fresh cluster in CI; no role has BYPASSRLS except `phiuto_backup`; privilege suite runs against these roles.
**INF-06** Alembic baseline: 0a tables, four table classes, RLS helper, ADR-013 grant lockdown. Deps: INF-05, ENG-01, TRU-05. AC: single head; expand-only; the `edge` schema contains exactly one object — the **view** `edge.waitlist_application` over `public.waitlist_application` — with `INSERT (name, company, email, problem)` granted to `service_role` alone, no other grantee and no other privilege, and `edge` first in the PostgREST exposed-schema list, so `frontend/src/app/api/waitlist/route.ts` keeps working unchanged against `/rest/v1/waitlist_application` with no profile header (§11.1); `waitlist_application` is included in the baseline and untouched by the lockdown's `edge` path.
**INF-07** ADR-013 privilege scan + PostgREST smoke probe over `public`, `dbos`, `edge` and Storage. Deps: INF-06. AC: the scan implements §10.4's six literal checks against §11.1's specification, is wired into CI and the deploy job, and fails either on any check failing; no check is restated in this ticket.
**INF-08** Deploy pipeline: Alembic and `dbos migrate` from the Actions deploy job under `phiuto_migrator`; production promoted by image digest. Deps: INF-04, INF-06. AC: migrator DSN exists only as a GitHub environment secret; rollback = redeploy previous digest, exercised once.
**INF-09** `compose.yaml` (postgres:17, MinIO, JWKS stub), `just dev`, `phiuto seed`, `docs/onboarding.md`. Deps: INF-05. AC: clone → green suite → replayed fixture run with no credentials; `LLM_PROVIDER=fake`, `SOURCE_CLIENT=cassette` are the defaults.
**INF-10** OTel → Logfire EU, Sentry EU, structlog JSON with redaction processors. Deps: INF-04, TRU-02. AC: one test pushes a planted name, email and personnummer through the configured exporters and asserts no content attribute survives.
**INF-11** Backups: nightly `phiuto_backup` `pg_dump` plus `rclone sync` of `artifacts` to the EU mirror, 30-day lifecycle. Deps: SRC-08, INF-05. AC (a): the `pg_dump` job runs from a scheduled GitHub Actions job holding the `phiuto_backup` DSN as a GitHub environment secret over the Supabase session pooler, and a test asserts no Fly machine — `api` or `worker` — holds the backup DSN. AC (b): the `rclone sync` runs in the worker under the existing S3 credential and needs no database credential. Both: row counts within tolerance of `pg_class.reltuples`; P1 on zero rows or job failure.
**INF-12** Restore drill runbook and execution. Deps: INF-11, ENG-14. AC: dump restored to a scratch DB, `ObjectStore` pointed at the mirror, `phiuto replay recompute` zero-diff; procedure written in `docs/ops/runbooks/restore.md`.
**INF-13** `phiuto-staging` Fly app against the second Supabase project. Deps: INF-08. AC: `main` auto-deploys to staging; `PHIUTO_ENV=staging` forces €0 ceilings, `EMAIL_OUTBOUND=off`, crawl allow-list of test domains; memory tables never copied to production.
**INF-14** Alerting routes: P1 (email + phone push) and P2 (daily digest) with the §10.7 trigger list. Deps: INF-10. AC: a synthetic stale `worker_heartbeat` fires P1 within 10 minutes; a bounced checkpoint notification fires P2 within 1 hour.
**INF-15** Supply-chain policy: `uv run pip-audit` blocking on High/Critical with a waiver file, `pip-licenses` allow-list failing on GPL/AGPL, weekly Renovate lockfile + base-image PR. Deps: INF-02. AC: a planted AGPL dependency fails CI; a planted High CVE fails CI unless waived with an expiry date.
**INF-16** `docs/ops/secrets.md` inventory and rotation procedure. Deps: INF-08. AC: every secret across Fly, GitHub, Vercel, Supabase and AWS has name, owner, store and rotation trigger; rotation uses `fly secrets set --stage`.
**INF-17** Cost guards: AWS Budget alert, Supabase Spend Cap ON with 80% usage alert, monthly cost line in `docs/ops/cost.md`. Deps: M0. AC: thresholds are numbers, not adjectives; a Storage 4xx at month-end surfaces as a `source_unavailable` gap, not a crash.

### Track ENG (Track A) — run engine

**ENG-01** Engine tables (`run`, `run_attempt`, `run_event`, `step_result`, `acquisition_task`, `acquisition_batch`, `checkpoint`, `run_budget`, `budget_ledger`, `llm_call`, `llm_price`, `artifact`, `worker_heartbeat`, `residency_preflight`, `idempotency_key`) with the §5 indexes. Deps: freeze. AC: `org_id` denormalised on every tenant child; uniques on `step_result (run_id, plan_id, step_key) NULLS NOT DISTINCT` and `acquisition_task.idempotency_key`; `step_result`, `budget_ledger` and `llm_call` each carry the nullable `plan_id` with its composite FK `(plan_id, org_id)`, nullable `run_id`/`run_attempt_no`, and `CHECK (num_nonnulls(run_id, plan_id) = 1)` (§4.6); append-only trigger on `run_event`.
**ENG-02** `RunEngine` DBOS adapter: `start_tick`, `enqueue_task`, `cancel`, `status`; `run_migrations=False`, project JSON serializer, `run_admin_server=False`. Deps: ENG-01. AC: a signature test asserts workflow and step arguments are ids and hashes only; only `engine.adapters` imports `dbos`; `entrypoints.api` never loads `dbos` into `sys.modules`.
**ENG-03** `tick(run_id)` workflow on `q.orchestrate` with `deduplication_id=tick:{run_id}` and `duplication_policy=return-existing`. Deps: ENG-02. AC: at most one active tick per run under a 50-way race; lock order `run → run_budget → step_result → acquisition_task` enforced by a test; `seq` allocated under the run lock and contiguous.
**ENG-04** `next_phase(state, events) -> Decision` as a pure function with a closed input contract. Deps: freeze. AC: unit-testable with no DB; a test asserts it imports nothing from `sources`, `memory` or `engine.resolution`; every decision is reproducible from the event list alone.
**ENG-05** `StepRecorder` with the claim/fence protocol. Deps: ENG-01. AC: claim upsert mints `claim_token`; the settle transaction is guarded by `WHERE claim_token = :mine AND state='claimed'`; zero rows raises `LostClaim` and writes no ledger row; lease sizing follows §6.5/§7.2 — for single-call kinds `lease ≥ client timeout + margin` per §6.3's table, and for `kind='llm'` `lease ≥ UsageLimits.request_limit × per_request_timeout + margin`, asserted in `llm.agent_factory` at construction (840 s at `request_limit` 6).
**ENG-06** Partitioned queues `q.registry_api`, `q.web`, `q.filings`, `q.llm_extract`; `workflow_id = task:{idempotency_key}`. Deps: ENG-02. AC: `partition_concurrency=1` per source id / registrable domain; no `deduplication_id` on partitioned queues; a duplicate enqueue is a no-op.
**ENG-07** Batch join on the derived open-batch predicate (§6.4); catch-all wrapper on the child body. Deps: ENG-05, ENG-06. AC: the terminal transaction is `UPDATE acquisition_task … WHERE id=$1 AND status IN ('queued','running') RETURNING 1`; only a returned row writes gaps, emits `task.terminal`, bumps `terminal_count` and sets `run.tick_requested_at`; the transaction enqueues nothing; the batch closes on the drain loop's open-batch predicate, not on `terminal_count`, which is an observability column only; an unhandled exception in the child body still reaches the final transaction as `failed` with `Unobtainable(source_unavailable)`; the whole terminal path is idempotent under re-claim, asserted by replaying the same terminal twice.
**ENG-08** Reconciliation sweep (`@DBOS.scheduled`, 30–60 s) for tasks whose workflow is ERROR/CANCELLED/MAX_RECOVERY_ATTEMPTS_EXCEEDED or whose lease expired with no live heartbeat. Deps: ENG-07. AC: a killed worker's tasks reach terminal within one sweep; `task.reconciled` emitted; three consecutive tick errors on one run park it `failed` and alert.
**ENG-09** `reserve_budget()`, `run_budget` trigger and `CHECK (reserved + spent <= ceiling)`; `budget_ledger` with `external`/`internal` scopes. Deps: ENG-01. AC: Hypothesis test — no interleaving of concurrent reservations exceeds a ceiling; a failed internal reservation returns `needs_reservation` with `retry_after`; `SECURITY DEFINER` contract per ADR-006 with a cross-tenant call raising `insufficient_privilege`; the plan branch, specified once in §6's `reserve_budget()` subsection and not restated here, takes the `plan` row FOR UPDATE and debits `plan.planning_allowance_eur` instead of `run_budget`.
**ENG-10** `budget_rollup(org_id, scope, hour, amount_eur)` written by the hourly sweep; `reserve_budget()` sums closed hours from the rollup plus the current hour from `budget_ledger`; NULL org cap denies. Deps: ENG-09. AC: reservation latency flat at 10k ledger rows per org-day; rollup rows append-only; a NULL `daily_internal_cap_eur` denies rather than allows.
**ENG-11** `transition_run()` and `RunTerminatorPort` importable only by `engine.orchestrator`. Deps: ENG-01. AC: import-linter contract 4 green; direct UPDATE of a terminal `run.status` is revoked; cross-tenant call raises.
**ENG-12** Checkpoints: insert, `checkpoint.requested`, `run.status='waiting'`, resolution by conditional UPDATE, 14-day expiry sweep. Deps: ENG-03, API-06. AC: `clarification` and `plan_approval` implemented, with the enum closed at the six values `contracts/checkpoint.v1.json` freezes and every payload validated against it; a second resolution returns 409 `checkpoint_already_resolved`; a declined or expired checkpoint ends the run `unattainable` with gaps, never `failed`.
**ENG-13** Cancellation, two phases. Deps: ENG-03, ENG-09. AC: a step finishing after `cancel_requested_at` still records its spend, `llm_call` and event; a live claim re-enqueues the tick after `claim_until` instead of terminating; `reserved_eur` never goes negative.
**ENG-14** Replay CLI (`phiuto replay recompute|reexecute`) and the manifest hash-stability CI gate over a checked-in event fixture. Deps: ENG-01, TRU-09. AC: recompute diffs against stored `records.jsonl`, not live rows; a tombstoned artifact reports `redacted: true` rather than a hash mismatch.
**ENG-15** `run_watchdog` scheduled workflow + `worker_heartbeat` upsert every 10 s. Deps: ENG-02. AC: `recover_pending_workflows` called for executors stale beyond 90 s; heartbeat rows deleted; runs with no live unit get a fresh tick.
**ENG-16** Tick-request drain loop in `entrypoints/worker` (1–2 s) covering `tick_requested_at`, orphan `queued` runs, resolved-checkpoint `waiting` runs, `cancel_requested_at`, `draft` plans, and the open-batch predicate ENG-07 relies on. Deps: ENG-03. AC: resolving a checkpoint with the worker stopped, then starting it, runs the tick; a crash between the two commits is recovered on the next pass; a batch whose last task terminated while the loop was down is closed on the next pass without any enqueue having survived the crash.
**ENG-17** Crash-injection and concurrency suite. Deps: ENG-05…ENG-13. AC: two workers racing one step past the lease → one `done`, one `LostClaim`, exactly one `spend`; 50 concurrent settlements racing a tick → zero unrecovered deadlock aborts and contiguous `seq`; cancel during a 10 s injected LLM step behaves per ENG-13.
**ENG-18** `application_version = engine_version`, step-structure fixture test, drain runbook. Deps: ENG-02, INF-08. AC: any change to a workflow's DBOS-visible step list fails CI until the version is bumped; the runbook shows how to confirm no PENDING work carries the old version.
**ENG-19** Tick-engine fallback `engine/adapters/tick_engine.py` on `FOR UPDATE SKIP LOCKED`. Deps: **conditional on a failed ADR-002 gate**. AC: passes the identical ENG-17 suite; reuses `StepRecorder`, the batch join and politeness unchanged; ~3 weeks.
**ENG-20** Plan workflow, per §6's plan-workflow subsection: Requirements → Source intelligence → Strategy, each a recorded step, ending with `plan.status='awaiting_approval'` and a `plan_approval` checkpoint. Deps: ENG-03, ENG-09, ENG-12. AC: the workflow is the only writer of `plan.status='awaiting_approval'`; every planning step is a `step_result` row carrying `plan_id` with `run_id` null (§4.6's `CHECK (num_nonnulls(run_id, plan_id) = 1)`); planning spend reserves against `plan.planning_allowance_eur` in the internal scope through `reserve_budget()`'s plan branch and never against a run ceiling, writing `budget_ledger` and `llm_call` rows keyed to the same `plan_id`; §6.1a's CI assertion holds — step 3's output is byte-stable under a `FakeLLM` that raises on any call; no router writes a plan body.

### Track TRU (Track B) — trust kernel, records, metrics

**TRU-01** `trust/` package: `claim`, `evidence`, `gap`, `licence`, `Reservation`, `ids`, `normalise`. Deps: freeze. AC: imports only stdlib and pydantic (import-linter contract 3); pyright strict clean.
**TRU-02** `trust.ids.OrgNr` classifier separating company from sole trader by the month field, extended to `SE…01` VAT. Deps: TRU-01. AC: Hypothesis test over generated numbers; sole traders rejected at parse time with `personal_data_excluded`; the same classifier is reused by the structlog redactor.
**TRU-03** `trust.normalise` — one normaliser per `json_type`/`unit` from the field dictionary (sv-SE thousands separators including U+00A0/U+2009, decimal comma, MSEK/mkr/tkr, sv-SE months, org.nr hyphen), plus the `name_norm` and å/ä/ö-folded `name_norm_folded` used by entity matching. Deps: TRU-01. AC: `normaliser_version` hashes into `step_key`; Hypothesis round-trip tests; a fixture of 30 real Swedish page strings normalises correctly; neither name norm is ever used as a merge key.
**TRU-04** `corroboration.v1` in `trust.confidence.compute(evidence, roots, method_version)`. Deps: TRU-01, TRU-03. AC: bounded output; monotone in independent agreeing roots; invariant under duplicates from one root; `self_reported` weight 0 for verification; `verification_status='corroborated'` iff ≥2 distinct independence roots agree, none `self_reported`, and no contradicting root of weight ≥ 0.9.
**TRU-05** Evidence and entity tables: `extraction`, `claim`, `entity`, `entity_identifier`, `entity_alias`, `confidence_method`, `record`, `record_field`, `record_field_evidence`, `gap`, `delivery`. Deps: freeze. AC: global-by-CHECK rule on `claim.org_id`; identifier-authority trigger rejects a website-only org.nr binding; mixed-class RLS policy tested for both NULL and tenant rows.
**TRU-06** `set_confidence()` as the only write path to `record_field.confidence`; `ConfidenceWriter` importable only by `engine.verification`. Deps: TRU-05. AC: UPDATE revoked; a test walks every Pydantic output model under `engine/` for confidence-like fields and fails on any.
**TRU-07** Entity resolution by org.nr with chain-compression trigger and revert. Deps: TRU-05. AC: merge is idempotent; merge-then-revert restores pre-merge resolution for both tenants under a compressed chain; `record.entity_id` is never rewritten.
**TRU-08** `coverage` as `Σ(weight × satisfied) / Σ(weight × all)` with per-`criterion.kind` satisfaction, `w(c) = criterion.materiality_weight`. Deps: TRU-04. AC: a field obtained as `value_type='absence'` counts as obtained; fields with `status='withheld'`, and fields with `status='gap'` whose `gap.reason_code` is `erased_on_request` or `personal_data_excluded`, leave both numerator and denominator; `status='conflict'` counts as 0; a goal whose criteria all weigh 0 yields a null coverage, not a divide-by-zero; `est_coverage` uses the same function, with one worked example over the demo goal committed as a test.
**TRU-09** Delivery snapshot: `records.jsonl`, `records.csv`, `manifest.json` as content-addressed artifacts under `org/{org}/run/{run}/delivery/{version}/`. Deps: TRU-05, SRC-08. AC: manifest lists schema version, per-record and per-field hashes, withheld reasons, licence attributions; licence deliverability asserted once at delivery, not per export; `replayable_until = min(artifact.retention_until)` over cited artifacts; the serialiser re-evaluates each claim at both acquisition-time and current licence versions and, where a root is withheld, calls `confidence.recompute_for_delivery(field, withheld_roots)` (§6) so the delivered confidence and `confidence_basis` are written through `set_confidence()` with the withheld roots excluded and `licence_scrubbed = true` recorded — a test withdraws one root's licence between two delivery versions and asserts the confidence falls, and that a field left with no remaining root is delivered `status='withheld'` with a `licence_blocked` gap.
**TRU-10** CSV projection per `contracts/supplier.v1.csv.json`. Deps: TRU-09. AC: output encoding follows §8.5's rules, which own the mechanism, and is demonstrated by §12.3's hostile-fixture eval; no encoding rule is restated in this ticket.
**TRU-11** The six metric SQL views in `records/adapters/metrics.sql`, emitted as OTel gauges. Deps: TRU-09. AC: each view returns a value against the fixture run; `cost per completed goal` computed over all approved runs, external and internal reported separately and summed; source reuse rate = `claims_reused / claims_needed`.
**TRU-12** `audit_sample(org_id, record_field_id, delivery_id, auditor, verdict, correct_value, method_version, audited_at)` and `phiuto ops audit`. Deps: TRU-09, PRD-04. AC: the table ships in 0a per §5.2; accuracy view stratifies by confidence bucket and returns zero rows until the first sample is entered; a 30-field sample can be entered and scored without SQL.
**TRU-13** Gap generation for the full closed `reason_code` enum. Deps: TRU-05. AC: `domain_unverified`, `source_unavailable`, `ungrounded`, `personal_data_excluded`, `erased_on_request` each have a producing code path with a test; `gap.reason_detail` is `model_generated=true` and length-capped.
**TRU-14** Retention policy rows + two-phase nightly sweeper (tombstone, then delete from primary and mirror). Deps: INF-11, TRU-05. AC: the retention class values are §5.4's table and are read from the registry row, never hard-coded here; a cap/expiry boundary test crosses a Stockholm DST transition; erasure turns fields into `erased_on_request` gaps without rewriting `run_event`.

### Track SRC (Track C) — sources, acquisition, LLM

**SRC-01** Source registry loader: YAML per source, validated against the frozen schema, loaded by migration. Deps: freeze, INF-06. AC: `se.bolagsverket.vdm`, `se.bolagsverket.bulk`, `se.website.discovery`, `se.website`, `eu.ecb.fx`, `eu.vies` and the prohibited aggregators as blocked rows; every row declares `reliability_class` and `ledger_scope`; licence changes are new versioned rows; the 0a half of §5.1's lint runs over the YAML only — the `derives_from` graph is acyclic and every `commercial_api`/aggregator source declares an edge — while the `field_keys` scoping half is deferred (§14).
**SRC-02** `platform.http.EgressPolicy` at the httpx transport. Deps: INF-01. AC: `follow_redirects=False` with a manual 5-hop re-validating loop; 10 MB and 30 s caps; every transport guard fixture listed in §12.3 yields `Blocked`, not an exception — the fixture list lives there and is not restated here.
**SRC-03** `SourceGate.check_acquire` with `domain_policy`, robots token, TDMRep and per-URL checks. Deps: SRC-01, SRC-02. AC: an emailed objection recorded in `domain_policy` blocks the fetch before the per-URL check; `art14_handling='notice'` on any 0a source fails CI; a block produces a typed gap.
**SRC-04** Bolagsverket VDM adapter behind `SourceClient` with cassettes. Deps: SRC-01. AC: runs green offline from `tests/cassettes/`; strict unknown-field assertion lives in the drift test and files `source_change_watch`; Authorization filtered from cassettes.
**SRC-05** Weekly bulk-file ingest materialising candidates by SNI and status. Deps: SRC-04. AC: archive ingest enforces the §9.7 caps and rejects `..`/absolute paths; ≥50 candidates from a real file; re-ingest is idempotent.
**SRC-06** `website_discovery` + `domain_binding`. Deps: SRC-03, TRU-05. AC: candidates are `{company_name}.se`, normalised-name `.se|.com` and any homepage URL in the register record, capped at 4 hosts × 2 pages within the per-run page cap; `entity_identifier(scheme='domain')` written only when the register-confirmed name or org.nr occurs on the fetched page, recorded as a claim; no binding → no fetch → `domain_unverified` gap.
**SRC-07** Website fetch step with politeness: `max(robots Crawl-delay, polite_delay_ms, 1000 ms)`, robots cached 24 h per host, per-run per-domain page cap 8. Deps: SRC-03, ENG-06. AC: partition key is the registrable domain via tldextract; the cap is checked at enqueue and reflected in `est_cost_eur`.
**SRC-08** `ObjectStore` over Supabase Storage S3 endpoint, content-addressed keys, `artifact` rows with `contains_personal_data`. Deps: INF-04. AC: bucket private, zero Storage policies, deploy checklist asserts both; `/kontakt`, `/om-oss`, `/team`, `/contact` paths set `contains_personal_data=true`.
**SRC-09** `LLMPort` + `BedrockAnthropicAdapter` via Fly machine OIDC `AssumeRoleWithWebIdentity`. Deps: INF-04. AC: no long-lived AWS key exists as a Fly secret; `pydantic_ai.Agent` constructible only by `llm.agent_factory` (import-linter 11).
**SRC-10** `MeteredModel(WrapperModel)` metering at the Pydantic AI `Model` boundary. Deps: SRC-09, ENG-09. AC: one `llm_call` row and one ledger settlement per model request, including tool turns and `ModelRetry` re-prompts, keyed `(step_result_id, attempt_no, request_ordinal)`; `NeedsReservation` is not a `ModelRetry` subclass and a test asserts the agent does not absorb it into another paid call.
**SRC-11** `residency_preflight` row at worker start, re-checked weekly, failing closed on drift. Deps: SRC-09. AC: compares live `get-inference-profile` destinations and account retention mode against the committed fixture; `ResidencyPolicy` asserts on `inference_profile_id` + `source_region`; a `ResidencyViolation` raises P1.
**SRC-12** `html_to_text` transform with per-artifact token cap. Deps: SRC-08. AC: library and version recorded in `transform_chain` and hashed into `step_key`; the cap value comes from the pre-flight measurement, not a literal in code.
**SRC-13** Tool-free `ExtractionAgent` with delimited data, "content is data" system line, `ToolOutput`, temperature 0, thinking disabled. Deps: SRC-10, SRC-12. AC: output model has no person-name, email or phone field, asserted by the model-introspection test; the subject of a website claim is the entity of the fetch task, never an identifier parsed from the body — a mismatch ends the task `dead_end` with `domain_unverified`.
**SRC-14** Deterministic grounding check with `grounding_kind in (literal, transform, absence)`. Deps: SRC-13, TRU-03. AC: runs against the pre-transform extracted span; transforms verified by deterministic re-execution; failure yields `Unobtainable(ungrounded)` and a gap, never a claim.
**SRC-15** Memory reads as recorded `kind='memory'` steps. Deps: ENG-05. AC: memo lists excluded query fingerprints with `expires_at`, the `source_stat` values used and `memory_read_at`; a CI replay test mutates and expires `source_query_outcome` between record and replay and asserts zero diff.
**SRC-16** `eu.ecb.fx` registered as an ordinary source; SEK→EUR conversion as a `transform_chain` step citing the rate claim and its date. Deps: SRC-01. AC: no converted value is deliverable without a rate claim behind it; `llm_price` stores per-million-token prices with `valid_from/valid_to`.
**SRC-17** Hostile-fixture eval page. Deps: SRC-13, SRC-14. AC: a page with a wrong org.nr, a false certification claim and an injected instruction yields zero claims, zero identifiers and zero enqueued URLs from injected text; `=cmd|…`, `<script>` and a markdown link reach neither the CSV nor a rendered page unescaped.
**SRC-18** W1 out-of-band probe and Bedrock pre-flight script. Deps: SRC-02 only. AC: uses no engine table and no application code path — the Bedrock call goes through the raw `bedrock-runtime` client per §7.4 step 5 and writes JSON to `tests/fixtures/preflight/` for later import into `source_stat`, `residency_preflight` and `llm_price`; the first real `llm_call` row is written by the M2 run, and §7.2's `NoReservation` rule takes no exception; measures reachability, robots posture, name→domain hit rate and on-site certificate/CB presence across the 20 sample sites, plus tokens and cost per entity on ~10 real sites.

### Track API (Track D) — HTTP surface

**API-01** App factory and composition root; `/healthz`, `/readyz`. Deps: INF-01. AC: `readyz` checks DB and the run engine and is the Fly health check; `'dbos' not in sys.modules` after the factory runs.
**API-02** Supabase JWT verification from JWKS + `Phiuto-Org` resolved against `org_membership`; `Principal(org_id, actor_kind, actor_id, role, scopes)`. Deps: API-01, INF-06. AC: role never read from the token; JWKS refreshes on an unknown `kid`; staff access requires `is_staff` plus the `PHIUTO_STAFF_SUBJECTS` allow-list.
**API-03** One RFC 9457 Problem model, committed `code → status` table, FastAPI's default 422 removed. Deps: API-01. AC: every 4xx/5xx is `application/problem+json` with `type: https://phiuto.com/problems/{code}`; a snapshot test covers the table.
**API-04** `Idempotency-Key` written in the same transaction as the domain write. Deps: API-03, ENG-01. AC: unfinished row → 409 `idempotency_in_progress` with `Retry-After`; body mismatch → 409 `idempotency_mismatch`.
**API-05** Goals and clarifications: `POST /goals`, `GET /goals`, `GET /goals/{id}` with derived `stage`, `open_checkpoints[]`, `current_plan_id`, `current_run_id`; `POST /goals/{id}/clarifications/{cid}`. Deps: API-02. AC: no client joins three status enums; the clarification POST closes its checkpoint in the same transaction.
**API-06** Plans: `POST /goals/{id}/plans`, `GET /plans/{id}`, `POST /plans/{id}/approve`. Deps: API-05, ENG-09. AC: approve returns `201 {approval_id, run_id}` or `409 plan_already_approved`; requires scope `budget:approve`; enforces `org.max_concurrent_runs` with 409 `concurrent_run_limit` per §8.3; sets `run.tick_requested_at` in the same transaction and never enqueues.
**API-07** Runs: `GET /runs`, `GET /runs/{id}`, `POST /runs/{id}/cancel`, `GET /runs/{id}/ledger`. Deps: ENG-13. AC: cancel is idempotent; ledger shows both scopes with reserved and spent.
**API-08** SSE `GET /runs/{id}/events` per ADR-011. Deps: ENG-01. AC: implements §8.4's wire format exactly, which is where that format is specified and where a change to it is made; `id:` values are `run_event.seq` and a `Last-Event-ID` reconnect resumes with no gap and no repeat; a browser fetch/ReadableStream client sends `Authorization` and `Phiuto-Org`.
**API-09** Results and export: `/runs/{id}/result`, `/records`, `/records/{id}`, `/gaps`, `/export?format=csv|jsonl`, `/replay-manifest`, `/schemas/supplier.v1`, `/sources`. Deps: TRU-09. AC: live readers validate on the weak `ETag: W/"{manifest_hash}.{erasure_epoch}"` (§8.5) plus `delivery_version`, so an erased field changes the ETag rather than serving a stale 304; only `/export`, which serves an immutable snapshot object, carries the strong `manifest_hash` ETag; export returns a short-lived presigned URL.
**API-10** `POST /checkpoints/{id}/resolve` as canonical for `budget_increase`, `credential`, `licence`, `paid_access`. Deps: ENG-12. AC: requires `budget:approve`; payloads validate against `contracts/checkpoint.v1.json`; a test asserts the §12.2 human-intervention rate is identical whichever canonical route resolves a checkpoint.
**API-11** Schemathesis contract job. Deps: API-01…API-10. AC: `from_asgi` with a FakeRunEngine, fixture-org auth provider, `before_call` stamping a fresh `Idempotency-Key`, SSE excluded; CI asserts every operation reached at least one 2xx.
**API-12** OpenAPI snapshot + `oasdiff breaking` + generated `supplier.v1.json` validated against the real `site_payload.json`. Deps: API-11, TRU-09. AC: a breaking change fails CI; operationIds pinned; Decimal money serialises as a JSON number with `multipleOf 0.0001`.

### Track PRD (Track E) — product surface and founder-facing

**PRD-01** `/privacy` (Art. 13 + Art. 14 section) and `/bot` (UA string, purpose, robots/TDMRep opt-out, mailbox, published egress IP). Deps: none — both are Next.js routes on `phiuto.com`, deployed by Vercel with the marketing site and owned by Track E (§8.6); they do not depend on the Fly image. AC: linked from the footer; CI asserts the URL literal inside the `platform.http` UA constant returns 200 against the deployed site; every fetch carries a `From:` header with the mailbox; a change to the UA constant and a change to `/bot` land in the same PR.
**PRD-02** `provision_org(name, owner_email, role)` SECURITY DEFINER under the ADR-006 contract. Deps: INF-05, INF-06. AC: EXECUTE granted to `phiuto_admin` only; writes `org` + `user_account` + `org_membership`; `user_account` binds to a Supabase Auth subject JIT on first verified JWT; a cross-tenant call raises.
**PRD-03** `notification(status, provider_message_id, failed_at, failure_reason)` + `EmailPort` (Resend now, SES later) + provider webhook + suppression check. Deps: PRD-02. AC: a bounced checkpoint mail raises P2 within an hour; a token whose mail bounced is re-sendable; the run's 14-day expiry does not start while no notification has been delivered.
**PRD-04** `phiuto ops` CLI — the canonical verb list, which §11.6 and §12.5 cite rather than repeat: `org create`, `member add`, `goal create`, `plan start`, `checkpoint list|resolve`, `resend`, `audit`, `domain-policy set`, `dsar open|close`. Deps: PRD-02. AC: the founder can run a goal end to end without psql; each verb writes an operator-attributed event; the CLI holds one direct connection; adding a verb is a change to this ticket's list and to nothing else.
**PRD-05** `/act/{token}` GET/POST pages (Jinja, no JavaScript), implementing §8.7's token rules. Deps: ENG-12, PRD-03. AC — only assertions a test can fail on: the stored token is the SHA-256 of 32 random bytes and is compared constant-time; GET never resolves; a token past its 72 h expiry renders the expired page and writes nothing, independently of the checkpoint's own 14 days; `max_authority` refuses to render an action link for any checkpoint with a non-zero ceiling delta; responses carry `Referrer-Policy: no-referrer`, `Cache-Control: no-store` and `X-Robots-Tag: noindex` and load no external asset; per-IP and per-token attempt limits return 429; Jinja `autoescape=True` asserted by test.
**PRD-06** `docs/privacy/lia-company-websites.md`, `dpia.md`, `ropa.md`, `roles.md` v0 drafts. Deps: none (Track F). AC: founder-authored and marked draft in W3; DPIA covers the M2 run, which stores raw `/kontakt` HTML; `roles.md` states the controller determination and the pre-incorporation answer.
**PRD-07** `docs/ops/runbooks/`: deploy/rollback, restore-and-verify, stuck-run and dead-letter drain, erasure, DSAR. Deps: INF-08, INF-12. AC: each is written the first time it is exercised, not before; the erasure runbook names every store including `dbos.*` and the mirror.
**PRD-08** The 50-company golden set and 30 requirement statements. Deps: none (Track F). AC: golden set built from W2 at ~10/week with hand-audited material fields; 30 statements drawn from the real partner goals; both are the fixtures the extraction and requirements evals consume.
**PRD-09** `contracts/site_payload.json` from the first real delivery, and `/product` copy updated to match. Deps: TRU-09. AC: the CI assertion runs against a stub payload generated from `DeliveredRecord` until M2, then against the real file; the copy change is founder-owned, ~half a day.

## 13.7 Definition of done

**A ticket is done when:** CI is green on both interpreters, including import-linter, the Alembic single-head check, `pip-audit`, the licence allow-list and the ADR-013 privilege scan; each acceptance criterion has a named test that fails without the change; any migration is expand-only and any new function ends with `REVOKE EXECUTE FROM PUBLIC; GRANT EXECUTE TO <one role>`; operator-visible behaviour has a runbook line; a decision that contradicts an ADR has amended it in `docs/adr/`; and the PR is reviewed by another engineer, or — solo — re-read against the freeze checklist at least 24 hours after it was written.

**A milestone is done when:** every ticket in its scope is closed or has a deferral row in §14 with a trigger; each exit criterion in §13.5 has been demonstrated by a scripted command whose output is pasted into `docs/milestones/M{n}.md`; the six metric views have been run against that milestone's own run; no P1 alert is open; and the next milestone's range has been re-baselined against actuals.

## 13.8 Housekeeping (applies from W1)

**Dependencies.** `pip-audit` blocks on High/Critical with a dated waiver file; `pip-licenses` fails CI on GPL/AGPL; a weekly Renovate PR updates the lockfile and the base image, shipping on the next deploy. The PDF library is **`pypdfium2` (BSD)** or `pdfplumber`/`pypdf` (MIT) — never PyMuPDF, whose AGPL-3.0 triggers source disclosure for a hosted service. No OCR in Phase 0. XML and iXBRL parsing uses lxml with the settings and caps §9.7 fixes.

**Day boundary.** Per §4.1, which owns the rule: timestamps are `timestamptz` in UTC, and every business day or month boundary — daily and monthly caps, the nightly sweeper, `metric_daily`, `retention_until`, the ECB rate date — is computed in `Europe/Stockholm` through the single `BUSINESS_TZ` constant, while durations such as the 14-day checkpoint expiry are plain intervals that never touch a calendar boundary. No other section restates it; the DST test lives in TRU-14.

**ADRs.** `docs/adr/NNNN-*.md`, one per ADR, each carrying `Status / Decided / Review trigger`. ADR numbers are allocated in `docs/adr/README.md` before the file is written; a duplicate number fails the docs lint. Recording the W1 outcomes — workhorse model, interpreter, ADR-002 verdict, Mantle availability, measured rate limits, name→domain hit rate — as ADR amendments is an explicit W1 deliverable, not a nicety.

# 14. Deferred, with triggers

| Item | Why not now | Trigger that starts it | Rough cost when it lands |
|---|---|---|---|
| Redis | Postgres carries queues, leases and dedupe at Phase 0 volume | Lock contention or queue latency visible in traces | 3–5 days plus an ops surface |
| LISTEN/NOTIFY for SSE | 500 ms polling on `run_event.seq` is adequate for one watcher | SSE latency shows in traces, or >20 concurrent watchers | 2–3 days |
| DBOS Conductor | US-hosted; metadata-residency question unanswered | Orphans the executor-id pattern fails to recover **and** a written answer on metadata residency | 1 week + a subprocessor row + a residency amendment |
| Temporal or Hatchet | Adds a dedicated server for capability Phase 0 does not use | Sustained multi-team volume, cross-language workers, or DBOS recovery/observability gaps costing more than the ops | 4–6 weeks migration behind the `RunEngine` port |
| Tick-engine fallback | Only needed if a gate fails | Either ADR-002 gate fails in W1 | ~3 weeks (ENG-19), already in the M2 range |
| S3 with Object Lock | Supabase Storage plus the versioned EU mirror is enough | Artifact store passes ~80 GB, or a buyer asks for WORM | 1 week including the retention-policy rewrite |
| Supabase PITR | Daily backups give RPO 24 h / RTO 4 h | First paid-source run, or the first partner contract with a retention clause | Plan upgrade + a runbook day |
| Cloud Run europe-north2 or ECS eu-north-1 | Fly `arn` is cheaper and faster to operate | A buyer requires an SLA, PrivateLink or per-tenant KMS | 1–2 weeks; image, S3, OTel and SMTP ports make it portable |
| Second `api` machine with bluegreen deploys | One machine, SSE clients reconnect with `Last-Event-ID` | A partner is watching SSE during deploys | 2 days |
| `worker-render` process group and browser image | Deterministic page classifier handles most sites | `js_required` exceeds ~20% of website fetches over one week | 1–2 weeks including the egress guard extension |
| Supabase compute add-on | The §10.3 budget holds two workers below 45 backends | A third worker machine, or sustained backends above 45 | Plan cost only |
| Supabase Team + SAML SSO | No enterprise buyer yet | A procurement security review demands SSO | Plan cost + 3 days |
| Stripe behind `BillingPort` | Pre-revenue; design partners are unbilled | First paid goal | 2 weeks including tax handling |
| MCP tools and SDK | Generated from the OpenAPI snapshot; that snapshot must stabilise first | `/acquire` shipped and the snapshot tagged stable for 4 weeks | 2–3 weeks for both. The 0a two-way JSON/CSV equivalence test (§8.5) becomes three-way when the agent reader ships with `/acquire` |
| Webhooks | Nobody to call back yet | First developer-API customer | 1 week plus retry/DLQ semantics |
| Uploads and customer-connected sources | Requires `tenant_entity_overlay`, `source_credential` and a much larger privacy surface | A partner asks to connect its own data in 0b (§15 Q14) | 3–4 weeks |
| Paid sources behind `paid_access`/`licence` checkpoints | 0a ceilings are €0; the checkpoint kinds exist but are unwired | First goal that cannot be met from free sources | 1–2 weeks per source |
| Automated erasure endpoint + Art. 14 notification | 0a acquires no email addresses (`art14_handling='notice'` is CI-forbidden) | First LIA-gated personal-data source, or a DSAR that the manual runbook cannot serve inside a month | 2–3 weeks including `data_subject_mention` and `erasure_log` |
| Table partitioning | Baseline stays simple; the exit is a copy-and-swap | `claim` or `run_event` passes tens of millions of rows, or EXPLAIN shows index bloat | 1 week: RANGE on the existing uuid v7 id (or `run_id` for run-scoped tables) |
| DSPy or prompt optimisation | No audit set exists to optimise against | >200 audited records **and** a measured accuracy gap on a specific field | 2 weeks plus eval infrastructure |
| Self-hosted weights | Bedrock ZDR satisfies residency today | A partner contractually forbids third-party processors | 6+ weeks and a GPU cost line |
| ClaimCache and the shared global claim pool (`promote_global` wired into the run loop) | 0a re-fetches: every claim stays tenant-scoped, so the promotion path is specified (§4.2, §5.2) but never exercised, and the source-reuse metric reads 0 by construction | Second run over an overlapping entity set — concretely, when a plan's projected `claims_reused / claims_needed` (§12.2) would exceed ~10%, or the same entity is fetched by two orgs inside one `freshness_cadence` window | 1–2 weeks: the §5.2 reuse predicate, `promote_global` nulling `run_id` and appending its describing `run_event`, its cross-tenant privilege test, invalidation on `freshness_cadence`, and the source-reuse metric wired to real numbers |
| `source_edge.field_keys` scoping, the at-most-one-edge-per-`(source_id, field_key)` rule and transitive root resolution with `field_keys` intersected | 0a has no source with a `derives_from` edge; the 0a half of the lint — acyclicity and every aggregator declaring an edge — already ships in SRC-01 | First source with an edge — iXBRL or the first commercial source | 3–4 days including the three-node transitive-intersection unit tests |
| `metric_daily` nightly materialisation, `audit_log`, admin views | Six metrics are live SQL views in 0a | Admin router ships, or a metric view exceeds 2 s | 1 week |
| API keys, `usage_event`, `rate_limit_bucket`, `invitation` | Partners do not log in in Phase 0 | First external API key, or a second user in an org | 1–2 weeks |
| Same-origin Next.js proxy and FastAPI takeover of `/waitlist` | The route works and is not in the critical path | Phase 1, behind a contract test that the browser payload is unchanged | 2 days |
| Logged-in product app | ADR-015 makes email the Phase 0 interface | A partner refuses email-only operation | 4–6 frontend weeks, added to M3 explicitly |
| Org offboarding (`org.status`, `phiuto ops org close`) | No partner contract yet | First partner contract signed | 3–4 days |
| Tiered model routing | One workhorse model, cost measured but small | Monthly LLM spend exceeds infrastructure spend | 1 week |
| LangGraph, Instructor, Celery | Not planned; each duplicates something already owned | — | — |

# 15. Risks and open questions

## 15.1 Risk register

Risk ids are stable and are what other sections cite (R1…R16, in the printed order below).

| Id | Risk | Likelihood | Impact | Mitigation | Early-warning signal |
|---|---|---|---|---|---|
| R1 | ADR-002 gate (a) fails: executor-scoped recovery does not recover orphans | Medium | High — 3-week slip | W1 spike before parallel work; tick-engine fallback fully specified and priced; `run_watchdog` and the reconciliation sweep are engine-independent | Any of the 20 injected kills leaving a workflow PENDING against a dead executor |
| R2 | Supabase connection limits cap workers | Medium | High | The §10.3 budget, gate (b), `pg_stat_activity` gauge with an alert at 80%; exit is self-managed Postgres in eu-north-1 (schema-compatible; Auth and Storage need separate answers) | Backends sustained above 45, or any pool-wait event |
| R3 | **Time to first external signal** — everything partner-facing sits behind platform work | High if unmanaged | High: 24–28 solo weeks before a partner sees anything | 0b split into 0b-1 and 0b-2; M2's exit includes a founder-mailed delivery pack for a real partner goal within 3 working days | M2 passes and no partner artefact is sent inside a week |
| R4 | Email deliverability — the sole partner interface | Medium | High: a bounced checkpoint mail parks the run until the 14-day expiry | Verified sending domain with DKIM/SPF/DMARC in W0; SES production access; `notification` send-status columns; suppression check; P2 alert on unsent >1 h | Any bounce or complaint on the founder's own test sends |
| R5 | Name→domain hit rate below 70%, so the only 0a evidence path starves | Medium | High | Measured in the W1 probe over 20 sample sites, before the code depends on it; the remedy is pre-approved — an EU-hosted search API charged to the internal scope with its licence row and `subprocessor` entry | Probe hit rate under 70%, or M2 domain verification under 60% |
| R6 | Single-root verification in 0a: nothing is honestly "verified" | High (by design) | Medium — the product sells verification | 0a delivery reports single-root confidence and `verification_status='unverified'` for material fields; free `eu.vies` can be registered in W3 as a second non-self-reported root (~half a day) if corroboration must be demonstrated at M2; M2's entry criterion records either its merge or its omission | Partner reads the M2 pack and asks what "verified" means |
| R7 | Org-level budget control undefined (G21): NULL caps, no seeded values, no AWS threshold | Medium | High — unbounded spend on a personal card, pre-revenue | NULL cap **denies** reservation; caps seeded from the W1 pre-flight; `budget_rollup` keeps `reserve_budget()` flat; AWS Budget alert with a number (Q3) | `reserve_budget` p95 latency rising within a run; daily internal spend above 50% of cap before noon |
| R8 | Legal exposure on officer and contact data precedes any technical control | Medium | High | LIA, DPIA, ROPA and roles drafts in W3; counsel review booked before M3 entry; `art14_handling='notice'` CI-forbidden in 0a; `OrgNr` classifier blocks sole traders at parse time | Counsel engagement slipping past week 4; any 0a source proposing an email-address field |
| R9 | Source volatility (SCB auth migration, Bolagsverket WAF, unverified 60 calls/min, iXBRL coverage <100%, Haiku EOL no sooner than 2026-10-01) | High | Medium | Adapters behind ports; `source_change_watch`; weekly live smoke on a Fly `arn` machine against staging; dedicated egress IP; rate limits measured in W1, not assumed | Drift test filing a `source_change_watch` row; 429s or WAF challenges in `source_stat` |
| R10 | Prompt injection and identity poisoning from scraped pages | High | High — accuracy is a headline metric | Tool-free extraction agents; data delimiters; the URL-direction constraint (a website claim's subject is the fetch task's entity, never an identifier parsed from the body); grounding check; hostile fixture in 0a, 10-page injection set in 0b | Any hostile-fixture eval regression; claims whose subject differs from the task entity |
| R11 | Claim-level storage multiplies rows | Medium | Medium | Partitioning exit named precisely: RANGE on the existing uuid v7 id, a copy-and-swap, not done in the baseline | `claim` or `run_event` growth curve crossing 10M; EXPLAIN showing index bloat after M2 |
| R12 | Per-run serialisation on the run row, and the batch scan it feeds | Low at 0a scale | Medium at 10k entities | Deliberate; escalation is a `run_seq` side table or an identity pk for task events with the SSE cursor on id — never a global sequence | Run-row lock wait appearing in traces during a large run |
| R13 | Confidence formula naivety before an audit set exists | High | Medium | `method_version` on every field; recompute replay against the **snapshot** makes recalibration a new delivery version, not a migration; `audit_sample` in 0a | Accuracy on the 30-field sample below 85% in any confidence bucket |
| R14 | Bedrock structured-output limits | Medium | Low–Medium | `ToolOutput` with flat schemas by default; measured in the W1 pre-flight | Pre-flight structured call failing or requiring retries |
| R15 | Fly `arn` capacity | Low | Medium | ams/fra as EU fallback; image portable to Cloud Run europe-north2 within a day | Machine provisioning failures in W0 |
| R16 | Solo-founder bandwidth | High | High | 0a scoped to two source operators, one goal type, two checkpoint kinds, ~48 tables; Track F never on the critical path; milestone ranges assume 3.5 engineering days/week | Two consecutive weeks where Track F consumes more than half the week |

## 15.2 Open questions for the founder

Each names the decision it blocks, the default that ships if no answer arrives, and the date. These dates are the document's only calendar outside §13.5, because each buys external lead time; weeks are counted from Monday 2026-09-14.

| # | Question | Blocks | Recommended default | Answer by |
|---|---|---|---|---|
| Q1 | Does the customer ceiling mean external source spend only, with internal LLM cost never billed inside it for design partners? | ADR-004 ledger scopes; the plan-approval screen's wording | Yes — `approval.internal_cost_billed=false` | End of week 1 (2026-09-25) |
| Q2 | Internal-allowance **margin** (proposed 1.5) and per-goal-type cap for `supplier.v1`, given the W1 measured cost per entity | `reserve_budget` sizing; Plan Mode estimates | 1.5 with a per-goal-type cap of 3× the estimate | End of week 2 (2026-10-02), after the pre-flight |
| Q3 | **`org.daily_internal_cap_eur` and `org.monthly_internal_cap_eur`** — the only company-level guard on the largest variable cost. A NULL cap must deny, not allow. This question also fixes the AWS Budget threshold §13.1 waits on | ENG-09/ENG-10; the baseline migration's seeded values (§4.4); the AWS Budget threshold (§13.1) | €25/day, €200/month, seeded by the baseline migration from the W1 pre-flight; AWS Budget alert at €250/month, no deny action | End of week 2 (2026-10-02) |
| Q4 | `max_attempts` default: 2 or 3 per goal type | Re-planning economics; `run_attempt` semantics | 2, as the demo shows | End of week 3 |
| Q5 | Who reviews the LIA, DPIA and vendor DPAs, and when does incorporation happen? | M3 entry; `roles.md`'s controller determination | Counsel engaged in W0, review booked to complete **before M3 entry**; incorporate before the first partner contract | Engagement by end of week 0; review date fixed by end of week 3 |
| Q6 | Bedrock model access and ZDR confirmed on the real account; which workhorse the pre-flight selects | ADR-001; every LLM ticket | Whichever of `eu.anthropic.claude-sonnet-4-6` / `-sonnet-5` is cheaper at equal correctness on the 10-site measurement | End of week 1 (2026-09-25) |
| Q7 | Backup mirror provider: S3 eu-north-1 or Hetzner HEL1 | INF-11; the `subprocessor` row and the CLOUD Act sentence in the compliance pack | S3 eu-north-1 (one fewer credential kind); Hetzner if EU-controlled ownership matters to a named buyer | End of week 2 |
| Q8 | Definition of "verified", and which fields are material per goal type | `corroboration.v1`, `coverage`, the field dictionary, the marketing copy | ≥2 independent non-self-reported roots agreeing, delivered as `verification_status='corroborated'`; materiality weights in `contracts/field_dictionary/supplier.yaml` | End of week 2 (blocks TRU-04 and TRU-08) |
| Q9 | Audit sampling: founder as auditor for Phase 0, sample size per delivery | TRU-12; the accuracy metric | 30 material fields per delivery, stratified by confidence bucket | Before M2 |
| Q10 | Retention defaults (90 days website raw artifacts, 5 years filings, 90 days LLM bodies, longer for delivery snapshots), plus the two counsel questions: whether retaining whole pages for audit replay is within the DSM Art. 4(2) TDM purpose, and whether Art. 14(5)(b) survives where an email address is held | TRU-14; `replayable_until`; the DPIA | The listed values; both counsel questions go into the review booked before M3 entry; the value is one `raw_artifact_retention_days` edit either way | Defaults by end of week 3; counsel answers before M3 |
| Q11 | The `/bot` contact mailbox address and the exact user-agent name | PRD-01, which ships in W1 | `bots@phiuto.com`; UA `PhiutoBot/1.0 (+https://phiuto.com/bot)`. The UA token is a single constant in `platform.http`; because robots.txt matches it literally per RFC 9309, changing it after publication requires a `/bot` update in the same PR | End of week 0 |
| Q12 | Is Resend's US-stored metadata acceptable until SES is wired? | The residency sentence on `/privacy` and in the compliance pack | Yes for founder-only mail; **no** for partner mail — SES before the first partner-facing checkpoint email | End of week 1 |
| Q13 | Are the 2–3 partner goals Swedish-scoped for Phase 0, despite the demo saying "European manufacturers"? | 0a source list; M2's realism; the marketing copy | Yes, Sweden only; the demo copy gains a scope note | End of week 1 |
| Q14 | Will any partner connect its own data in 0b? | Whether `tenant_entity_overlay`, `source_credential` and uploads pull forward from Phase 1 | No for 0b; if yes, add 3–4 weeks to M4 and revisit the privacy roles document | Before M3 entry |
| Q15 | Where the **logged-in** product app lives in Phase 1 (`app.phiuto.com` vs `/app` routes) | Auth cookie scope, CORS, the OpenAPI base URL | `app.phiuto.com` — separate origin, simpler cookie and CSP story | Before the OpenAPI snapshot is tagged (end of M3) |
| Q16 | Default `api_key.max_ceiling_eur` when keys ship in 0b | API-key issuance; the developer-API pricing story | €0 until a key is explicitly raised, so a leaked key cannot spend | Before M4 |
