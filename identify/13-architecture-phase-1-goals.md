# 13 — Architecture Phase 1: Goals, Decisions, Scope

**v0.4 — 2026-09-09. Living doc.** (v0.3 2026-09-08.) The brief for the first real build (AP1). It turns the target architecture (`03`) and the engineering spec (`12`) into a scoped, dated set of goals for a 2–3 engineer team, with the kickoff decisions recorded so they don't get re-argued. It does not replace `12` — engineers build from `12`; this doc says what gets built, in what order, to what standard, and why.

**v0.3** applies an independent engineering review (29 findings, 6 blockers — summarised in §0.2) and the founder's decisions on the six questions it raised. Horizon extended to ~18–20 weeks; nothing cut.

**Naming:** AP1 = docs Phase 0 (prove the loop) + the fundraising demo. Not docs Phase 1 (design partners).

---

## 0. Reviews applied

### 0.1 Product review (v0.2)

Co-curated search (two-layer registry, seed modes, seller material and opinions), tailored analytics, and the product → leads → customer-success arc. See §4, §6, §7.

### 0.2 Engineering review (v0.3)

What the reviewer would not sign off, and what changed in `12` v1.3:

| Finding | Fix |
|---|---|
| Personal data would flow into the never-deleted ledger via logged model I/O | Ledger carries ids/hashes/counts only; model I/O stored as retention-classed blobs, erasable |
| No egress control for URLs supplied by tenants, LLM-search providers or the exploration agent (SSRF into the VPC, metadata endpoints, the database) | One fetch gateway for every outbound request: DNS-then-reject private ranges, re-validate every redirect, size/time caps, deny-list; browser service in its own network namespace behind the gateway |
| Per-domain rate limiting only worked inside one process; N workers would multiply it and get the one profile host banned mid-demo | Shared `rate_limits` table with atomic slot reservation; robots cache in a table |
| Orchestrator polling the ledger by sequence would silently drop events; no single-leader guarantee | Work derived from state, compare-and-set transitions, advisory-lock leader, `LISTEN/NOTIFY` wake |
| The 10-minute envelope didn't add up: rungs as barriers, ~50 serial profile reads, a redundant delivery re-check, unbounded rendered fetches | Companies flow individually; profile confirmation queued on Role resolution; re-check only if not confirmed this run; render cap; deterministic-first extraction with token caps |
| Golden run on recorded pages = real people's data in git and CI | Synthetic fixture corpus; real payloads only in a retention-classed bucket |
| Lease/budget semantics leaked on failure paths; hot-row serialisation under fan-out | Heartbeat leases, `available_at`, `cancelled`, unconditional attempt records; rung-level reservation for free work |
| Prompt injection from fetched pages could become "evidence" | Grounding check: every extracted value must be a verbatim substring of the page's visible text |
| Extraction keyed by retrieval meant paying the model again on the second run | Keyed by payload hash; observations reused under licence/freshness rules |
| Tenancy asserted, not designed; analytics compiler as a leak path | Postgres RLS + tenant filter injected in code; typed queries with bound values; two-tenant zero-cross-read test |
| Seam count wrong (analytics and exploration unlisted); exploration "sandbox" unspecified | Seven seams; exploration = tool surface + gateway + loop caps + typed outputs, no code execution |
| Over-engineering for a demo: pgvector, WebSockets, per-run overlay snapshots on the dispatch path | `pg_trgm`; SSE; pins for replay only |
| Under-engineering: browser service unowned, no ops telemetry, nightly backups for an audit trail, no auth provider, no feature flags | Browser service from M0, OTel metrics and four alerts, PITR + restore drill, auth as an open item, `Settings` flags |

## 1. What AP1 must prove

**Done means:** one end-to-end, live-runnable demonstration of a real seller's goal — Scopes' CSRD/ESRS platform selling to Swedish sustainability leads — from brief to worked pipeline, honest enough that an investor who pokes at any lead finds evidence behind it, and fast enough to run a rung live in a meeting.

The demo run:

1. Starts from a real brief in Scopes' words **and Scopes' own material**: current customers and lost deals (companies, and people where Scopes has them — Phiuto acts as processor under Scopes' basis), a target list, the competitors they lose to, and two or three stated opinions. The seller model shows all of it, marked stated / inferred / unknown.
2. Shows the scouting interview asking two or three questions that change the plan — including a curation question — and stopping.
3. Renders an editable plan that states its seed mode, the company universe and identifiable-person share, rungs with sources and cost (tenant sources marked), the render cap, what won't be attempted and why, and which personal-data classes will be collected on what basis.
4. Executes to a pipeline of ~50 leads in **under ~10 minutes at a few euros**, **on a disclosed warm cache** of the company universe from a prior run, with the live rung doing real fetches for what is new. Progress is shown live.
5. Delivers each lead as company + dated role + why-this-lead + signals + competitor view + opener draft + confidence and gaps — every claim clickable to its source and retrieval time; seller-supplied leads marked with what Phiuto added.
6. Includes `company_only` leads and a gap report with the priced next step.
7. Lets the seller mark outcomes and shows the seller model and one stated opinion updating.
8. Shows one tailored analytic view the seller asked for in their own words, with sample sizes.
9. Survives "isn't this just scraping LinkedIn", "how do you know it's right", "isn't this just an AI SDR".

**Not done means:** a slide walkthrough, a run that only works on fixtures, a pipeline with no evidence behind the person, a plan the seller could not have shaped, or a cache the audience wasn't told about.

## 2. Decisions taken (kickoff and review, 2026-09-08)

| Area | Decision | Consequence |
|---|---|---|
| Team, horizon | 2–3 engineers, **~18–20 weeks** (extended from 16 after the review; nothing cut) | Blocker work lands in M0; exploration and analytics get their own milestone |
| Store | **Postgres single store** (`pg_trgm`, no embeddings), object storage for payloads, uploads and model I/O | Two schemas, partitioned ledger, task table as queue, RLS |
| Models | **Claude primary, providers swappable**; cheap tier for extraction, strong tier for interview/planning/analytics/context | Per-seam model config versioned; provider TPM is a first-class limit |
| EU residency | **Non-EU model endpoints acceptable under a DPA with SCCs, all seams**; EU hosting for data at rest | Processor list and DPA refs recorded per model config version; revisit if a buyer's legal function requires EU-only |
| Orchestration | **Custom scheduler; single leader; workers claim directly** | `12` §2/§7 as revised |
| Tenancy, hosting | **Multi-tenant SaaS, EU-hosted**, RLS + code filters | Person data tenant-scoped; companies shared |
| Dynamism | **Hybrid: planner over a two-layer registry + bounded exploration loop** | Shared and tenant layers; exploration is seam 7 under an enforceable contract |
| Seller material | **Lists may include people; Phiuto is processor under the seller's basis** | Processor agreement at onboarding; E6 covers uploaded people; tenant-keyed storage; erasure includes list rows |
| LLM-provider search tools | Registered `kind: search` sources; claims re-fetched before they become observations; grounded like everything else | — |
| Interface | **Web app: chat interview, plan editor, pipeline table, analytics view**; SSE progress | UI skeleton from M0 |
| Integrations | **Deferred** — no connected tools in AP1 | Material enters by upload; doors kept |
| Demo | **Scopes → Swedish sustainability leads**, seeded from Scopes' lists + the register; **warm cache allowed, disclosed** | The compounding story is part of the demo |
| Envelope | **<10 min, a few euros per ~50-lead goal on a warm universe** | §5 |
| Human in the path | **None. Audits are off-path programme QA** | Delivery gated mechanically only |
| Register source | **Evaluate in M0** | Plan assumes website URLs come from search until proven otherwise |

## 3. Goals for AP1, in priority order

Lower-numbered goals win conflicts. Each has an acceptance test.

**G1 — The honest loop runs end to end, unattended.** *Test:* golden run (synthetic corpus, two tenants, zero cross-read) passes in CI; a live run completes without a human.
**G2 — Every claim has provenance and computed confidence.** *Test:* any cell → observation → payload → source → timestamp → confidence derivation, including cells on seller-supplied leads.
**G3 — The four-surface web app is demo-grade and grows with the engine.** *Test:* an investor drives it for five minutes; the skeleton has rendered every milestone's output.
**G4 — The search is co-curated.** *Test:* a seller uploads a list (companies and people), names a source, sees both in the plan with the seed mode stated, removes a proposed source, caps the budget, approves, sees the effect.
**G5 — Personal data is gated in code.** *Test:* negative extractor and grounding tests pass; erasure of one person removes every value (observations, roles, leads, list rows, exports, model I/O, person-page payloads) and blocks re-collection at dispatch and extraction for every tenant; E6 exists and covers both public and seller-supplied flows.
**G6 — The registry is the product's memory, in two layers.** *Test:* adding a shared source is config + fixtures; a tenant source passes automated checks or is `blocked` with a reason; the plan reacts to the health overlay.
**G7 — The envelope holds.** *Test:* three consecutive demo runs under 10 minutes and under the euro cap on a warm universe, read from the ledger; a cold run completes within an hour.
**G8 — Security floor.** *Test:* gateway refuses private ranges, metadata endpoints and redirect tricks; browser egress only via the gateway; rate limits hold across N workers; RLS blocks cross-tenant reads; analytics cannot express a tenant.
**G9 — Bounded exploration works and is safe.** *Test:* on a thin target it proposes at least one useful source within budget; it never wrote domain state, ran code, read a profile of an unfound person, or bypassed the gateway.
**G10 — The seller model learns visibly, opinions included.** *Test:* outcomes produce a proposed `inferred` field and a hypothesis support view with n.
**G11 — Analytics are tailored, not fixed.** *Test:* three different questions → three correct views without code changes; out-of-vocabulary questions refused with an alternative; every view shows its compiled query in plain words and honours `min_n`.
**G12 — Operable.** *Test:* the four alerts fire in a drill; PITR restore of database and bucket runs the golden run clean; any process restarts without losing work.

**Explicit non-goals for AP1:** connected tools; commercial data; a second search template; customer-success features beyond the data-model doors; team/multi-seller features; API/MCP; non-Swedish jurisdictions; ledger replay (fixture mode suffices); sending anything.

## 4. The dynamic, co-curated pipeline

Unchanged in intent from v0.2; mechanics now in `12`: capabilities map to task kinds and sources (`12` §3.2 table); the two-layer registry with immutable tenant-source versions and automated checks; seed modes (follow their leads / propose / both) with `Lead.origin`; curation and opinion slots in the interview; hypotheses as predicates that order rungs but never exclude. **Companies flow individually** through find-people → confirm → signals → verify; rungs are budget and checkpoint gates.

**The exploration loop (seam 7), stated so it is enforceable:** tool surface = `web.search`, `web.fetch` through the gateway, `registry.lookup`; loop-enforced caps on tool calls, tokens, seconds and euros per rung; typed outputs only — `FetchLead` (re-enters the normal fetch → gate → extraction → grounding path), `CandidateSource`, `ProposedCapability`; no code execution; profile hosts denied; tenant-scoped proposals go to the seller for one-click approval, shared ones to us; hit rate is a metric; `exploration_enabled` is a per-tenant flag. "No non-registered endpoints" is replaced by "any public URL, through the gateway, minus the deny-list" — the honest version of the constraint.

## 5. Making the envelope hold — the critical path

The reviewer's arithmetic: rung barriers, ~50 serial profile reads on one polite host, a second serial re-check at delivery, and unbounded rendered fetches each alone break ten minutes. What holds it:

- **Warm universe, disclosed.** Company resolution, website acceptance and prior observations reused (licence and freshness permitting); the live rung fetches what is new. The cold run is the E5 baseline, not the demo.
- **Seed from the seller's list and the register**, never from search; register-supplied website URLs if the M0 evaluation finds a source that has them (≈ €4/goal otherwise).
- **Per-company flow**: a company that clears find-people enters signals immediately; profile confirmation is queued the moment its Role resolves and only for otherwise-qualifying leads, so the single-host queue drains across the whole run, not after it.
- **Delivery re-check only for roles not confirmed in this run.**
- **Rendered fetches capped per goal**, rendered only on SPA markers with no people links; browser pool ≥16; render share measured in E2.
- **Deterministic extraction first**, LLM only on flagged people/press pages, on trimmed main-content text with a hard token cap.
- **Provider throughput confirmed before M3**; the model gateway rate-limits per provider and the plan's duration estimate uses it.
- **Parallel, per-domain-limited fetching across all workers** via the shared rate-limit table.
- **Budget projection before each rung gate.**

If the envelope still fails: reduce N to 30 before touching profile confirmation or verification — and say so.

## 6. Tailored analytics

As v0.2 (question → compiler → typed `AnalyticQuery` over a fixed vocabulary → executor with `min_n` → view; saved views; hypothesis support views), with the executor rules from `12` §3.4: tenant filter injected in code, bound values only, tenant not expressible in the query, every view shows its compiled explanation. Analytics-as-goal-type and default "what's working" views follow in docs Phase 1.

## 7. The arc: product → leads → customer success

Doors only in AP1 (`TenantAccountRelation`, per-company signals, `Goal.template`, rechecks as scoped runs); account intelligence and customer-success templates follow the connected tier. Unchanged from v0.2.

## 8. Architecture shape for AP1

`api` (auth, SSE progress, analytics path) · `orchestrator` (single leader, state-derived tasks) · N `workers` (direct claims, heartbeat leases) · `browser` service (own container and egress) · **fetch gateway** module used by all connectors · **model gateway** (providers, per-seam config, token and TPM limits, fixture mode, `ModelIO` blobs) · Postgres (two schemas, partitioned append-only ledger, task table, rate limits, robots cache, heartbeats, registry tables, personal-data and erasure indexes; RLS; PITR) · object store (versioned, tenant-prefixed keys for tenant material and person pages) · web app (four surfaces) · OTel telemetry and alerts. Cross-cutting from day one: tenant scoping on every row, EU region, the golden run on synthetic fixtures, the UI skeleton.

## 9. Milestones (~18–20 weeks; adjust after M1)

| Milestone | Weeks | Delivers | `12` §14 |
|---|---|---|---|
| **M0 — Foundations and security floor** | 1–3 | Repo, schemas with RLS, partitioned grant-enforced ledger, task table with heartbeat leases/`available_at`/`cancelled`/`TaskAttempt`, single-leader orchestrator with state-derived insertion and CAS transitions, workers with `SKIP LOCKED`, **fetch gateway** (SSRF rules, deny-list, shared rate limits, robots cache), **browser service** container with render cap, model gateway with fixture mode and `ModelIO` blobs, registry loader (both layers), register + `list_ingest` connectors (companies and people rows under the seller's basis), auth provider wired, `Settings` flags, synthetic fixture corpus + golden run in CI under two tenants, OTel metrics + four alerts, UI skeleton. **Register-source evaluation and decision.** | Slice 1 (foundations) |
| **M1 — Walking skeleton** | 4–6 | Seed from seller list + register, lookalike v0, company resolution, deterministic `find_people`, person ladder level 1 incl. `list_row_match`, Lead table with `origin`, gap report, outcome marks, per-company flow, evidence panel v0; **E2 by hand on Scopes' universe, incl. render share and identifiable rate** | Slice 1 |
| **M2 — Loop and interview** | 7–9 | Scout (seam 1) with material/sources/opinions, plan editor (seed mode, tenant sources, budget cap), tenant-source checks, worklist, rung gates and budget metering (rung/paid split), press/filings + LLM extraction (seam 2) with grounding and token caps, profile confirm on one reviewed source queued on Role resolution, freshness rule, list review queue | Slice 2 |
| **M3 — Honesty layer** | 10–12 | `CandidateValue`/`FieldValue`, confidence v0, statuses, verdicts incl. `company_only`, checkpoints, structured gap report, evidence gates, conditional role re-check, two signal rules, adjudication (seam 3), erasure primitive v0 at both gates; **provider TPM confirmed; first envelope measurement on a warm universe** | Slice 3 |
| **M4 — Context, analytics, exploration** | 13–16 | Remaining Phase 0 signals, team map, competitor angle (seam 4), opener (seam 5), analytics compiler (seam 6) + executor + saved views + hypothesis support, exploration loop (seam 7) with seller-side approval, seller-model learning from outcomes, four-surface UI complete | Slice 4 |
| **M5 — Discipline and demo hardening** | 17–19 | Retention sweep + reference counting, `ModelIO` and payload tombstoning, audit tooling and pooled accuracy, calibration plumbing, PITR restore drill, alert drill, envelope tuning, three clean demo runs from Scopes' material on a disclosed warm cache, E6 reviewed incl. uploaded people, processor agreement template, demo script | Slice 5 |
| **Buffer** | 20 | Slack for M3/M4 slip | — |

Ledger replay follows the demo.

## 10. Doable expansions after AP1

As v0.2, ordered by cost: docs Phase 1 working surface → learned planning → registry growth via exploration review queues → analytics as a goal type → account-intelligence template → connected tier (docs Phase 2) → customer-success template → Nordic neighbours → team tier, API/MCP.

## 11. Risks and triggers

| Risk | Trigger | Response |
|---|---|---|
| Person-identifiable rate too low with profiles confirm-only | E2 (M1) < ~50% | Report `company_only` honestly; reduce N; escalate the connected-account decision |
| Seller lists messy (names, no orgnr) | `list_ingest` resolves < 80% of rows at M1 | Invest in name→orgnr resolution and the review queue before M2 |
| Provider throughput, not price, breaks the envelope | 429s or TPM ceiling in the M3 measurement | Deterministic-first extraction share up, token caps down, tier upgrade, N → 30 |
| Rendered-fetch share high on the demo universe | E2 render share > ~30% | Bigger pool, stricter render heuristic, cap; consider dropping rendering for the demo universe |
| Warm cache hides a cold-run problem | Cold run > 1 h at M3 | Fix before M4; the demo discloses warm anyway |
| Gateway or rate limits too strict | Fetch refusals or throttling stall a rung | Tune per-domain intervals from data; never widen the SSRF rules |
| Tenant-source checks too strict or too loose | Sources mostly `blocked`, or a bad source passes | Tune defaults with the E6 reviewer; show reasons |
| Analytics compiler plausible-wrong | A view fails `min_n` or misreads a dimension in M4 tests | Shrink vocabulary; refuse more |
| UI lags the engine | A milestone's output not visible the same week | One engineer paired to UI from M0 |
| Schedule | M3 not done by week 12 | Use the buffer; if that goes, the demo date moves — not the honesty layer |
| Scope creep toward customer success or integrations | Any AP1 ticket touches them beyond §7's doors | Reject; log in §10 |

## 12. Still open — decide during M0–M1

1. Register source: which API, licence for retention, website URLs. **M0.**
2. Search providers: one general web-search API plus which LLM-provider search tools; cost per call.
3. The one professional-network source reviewed for `role: confirm`, and what its terms permit for page-by-page reads.
4. Model choices per seam (Claude tiers, fallbacks); provider TPM tier.
5. Web app stack; auth/identity provider.
6. Object storage and hosting provider (EU); PITR configuration.
7. Exploration budget defaults per rung.
8. Demo N (50 or 30), CSRD-scope definition, persona titles, and which Scopes lists are used under which basis; processor agreement text.
9. Analytics vocabulary v0 and `min_n`.
10. Tenant-source check rules and conservative defaults.
11. Render heuristic and browser pool size (from E2).

## 13. Enforcement and the decision register

*Carried over from the withdrawn `docs/backend/IMPLEMENTATION-PLAN.md` (v1.0, procurement wedge) — the two things in it worth keeping. The constraints themselves are `03`'s nine; what follows is the rule that each must be enforced by a mechanism, not a convention.*

**Every non-negotiable names the thing that enforces it.** A constraint with no enforcing mechanism is a comment. For AP1, each of `03`'s constraints must land in the build as a named mechanism, and the mechanism goes in the acceptance test:

| `03` constraint | Enforced in AP1 by |
|---|---|
| 1. Provenance is part of the record | Deferred constraint trigger: no `FieldValue` with a delivered status without at least one supporting observation and a non-null confidence; G2's cell → observation → payload → source → timestamp chain |
| 2. Confidence is computed, not asserted | Confidence written only by the verification stage's versioned kernel; no model output may reach a confidence column (R5) |
| 3. Source independence is tracked | Independence groups on corroboration; a verify fetch is emitted only where a critical field has a single group |
| 4. Licence terms enforced in code | `SourceGate` check at acquisition **and** re-evaluated at delivery; `licence_taint` flows to FieldValues, Leads and exports (§6.3) |
| 5. Budgets are hard ceilings | Reserve-before-spend under a row lock, rung-level reservation for free work, per-attempt for paid, plus a database CHECK as backstop |
| 6. Every run is replayable | Append-only ledger by grant, content-addressed payloads, `ModelIO` blobs — with an honest `replayable_until`, since tombstoning degrades replay to structural (see the AP1 non-goal below) |
| 7. Failure is structured | `Obtained | Unobtainable(reason_code, reason_detail, close_cost_eur)` as a domain type, typed gap rows, and terminal states that distinguish `unattainable` from `cancelled` |
| 8. Personal data is gated | Allowlist/blocklist at extraction, grounding check, erasure at dispatch and extraction gates (G5) |
| 9. Nothing is sent without the seller | No `sent` state on `Draft` in AP1 (`12` §3.4) |

**Decision register.** Decisions live in the repository as `docs/adr/NNNN-*.md`, one file per entry, each carrying **Status / Decided / Review trigger**. Numbers are allocated in `docs/adr/README.md` before a file is written; a duplicate number fails the docs lint. §2 and `12` §13.1 are the current inline registers — migrate both to ADR files at M0 rather than letting the tables grow. The rule that makes this worth doing: a decision without a *review trigger* is not recorded, it is merely asserted.


## Doc deltas

Folded into `12` v1.3. Remaining: `02` (material/curation/opinion slots; seed modes; `origin`; analytics section; the arc), `03` (tenant registry layer; hypotheses; analytics compiler; fetch gateway as a component; `TenantAccountRelation`), `08` (interview slots; Phase 0 deliverable includes one analytic view; E2 uses the seller's lists; audits off-path; warm-cache note for the demo). Apply at their next revision.

## Changelog

| Date | Version | Change |
|---|---|---|
| 2026-09-08 | 0.1 | Created from the architecture kickoff Q&A. |
| 2026-09-08 | 0.2 | Product review: co-curated search, tailored analytics, product → leads → customer-success arc; web app raised in priority; risk register. |
| 2026-09-08 | 0.3 | Engineering review applied (§0.2) with `12` v1.3; decisions: non-EU model endpoints under DPA, seller lists may include people (Phiuto as processor), warm cache disclosed in the demo, audits off-path, register evaluated in M0, horizon ~18–20 weeks with nothing cut. Goals renumbered (G8 security floor, G12 operability added); envelope section rebuilt around the critical path; exploration contract made enforceable; milestones re-cut; risks updated. |
| 2026-09-09 | 0.4 | Set-wide coherence pass. Added §13 (constraint→enforcement table and the ADR register discipline), carried over from the withdrawn pre-pivot backend spec before archiving it. Blocker count corrected to six, per `12`'s enumerated changelog. `08` now states Phase 0 = AP1's scope; the two open reconciliations this doc still owes are recorded there — a second sector's brief, and what happens when pooled accuracy falls below the bar. |
