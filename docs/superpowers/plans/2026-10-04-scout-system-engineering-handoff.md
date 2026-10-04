# Scout system engineering implementation plan

**Document date:** 2026-10-04
**Status:** Ready for implementation review
**Audience:** Phiuto frontend, backend, QA, security, and deployment engineers
**Scope:** Public Scout, the shared Scout domain model, the live run UI, provenance/evidence delivery, and the mock Scout demo
**Owner:** Phiuto engineering
**Dependency policy:** No new frontend or backend dependencies. Do not modify dependency manifests or lockfiles as part of this plan.

This document is an implementation handoff, not a product brainstorm. Engineers must follow the sequence, contracts, gates, and non-goals below. Any change to public data exposure, retention, authentication, source policy, or CTA behavior is a product/security decision and must stop for explicit approval.

## 1. Executive decision

Scout should be implemented as an **evidence-backed territory briefing**:

> A seller gives Scout a website and a lightweight market brief. Scout searches permitted public sources, adapts its search when needed, and returns companies worth reviewing, the role to reach, the current reason to care, and the evidence and gaps behind each recommendation.

Scout is not an autonomous outreach sender, a contact-data broker, a CRM replacement, or a source of performance guarantees.

The implementation must optimize for:

1. Correct public data boundaries.
2. Evidence that is inspectable at the lead level.
3. A first result that is understandable without reading the run trace.
4. Deterministic state recovery after reloads, reconnects, duplicate events, and partial failures.
5. Small, typed, modular changes that can be rolled back independently.

## 2. Existing system and constraints

### 2.1 Current flow

```text
Public entry
  -> POST /api/public/runs
  -> public plane / Engine
  -> SSE ledger + GET snapshot
  -> public projection / public redaction
  -> ScoutRun state reducer
  -> shortlist, evidence, gaps, sources, export
```

Primary implementation surfaces:

- Frontend entry: `frontend/src/app/scout/ScoutEntry.tsx`
- Frontend live run: `frontend/src/app/scout/ScoutRun.tsx`
- Frontend state: `frontend/src/app/scout/scoutReducer.ts`
- Frontend wire contract: `frontend/src/app/scout/types.ts`
- Frontend transport: `frontend/src/app/scout/engineClient.ts`
- Frontend lifecycle hook: `frontend/src/app/scout/useScoutRun.ts`
- Frontend result composition: `frontend/src/app/scout/Results.tsx`
- Frontend evidence detail: `frontend/src/app/scout/EvidenceDrawer.tsx`
- Frontend lead dossier: `frontend/src/app/scout/LeadDossier.tsx`
- Backend public routes: `backend/phiuto/api/public.py`
- Backend public projections: `backend/phiuto/publicview.py`
- Backend public plane: `backend/phiuto/publicplane.py`
- Backend orchestration: `backend/phiuto/engine.py`
- Backend models: `backend/phiuto/models.py`
- Public API request bodies: `backend/phiuto/api/bodies.py`
- Existing public Scout plan: `docs/superpowers/plans/2026-09-28-phiuto-v1-public-scout.md`
- Existing progressive-disclosure plan: `docs/UX-USER-FRIENDLY-PROGRESSIVE-DISCLOSURE-PLAN.md`

### 2.2 Hard constraints

- The public Scout remains people-free: companies and roles only. Do not expose named people, personal profile links, personal contact routes, guessed emails, or private data.
- Public output remains filtered through one backend minimizer. Frontend types must not declare fields the public serializer does not guarantee.
- Public links use the fragment token format. Do not move tokens into query strings.
- The public engine reads only permitted public sources. Robots rules, denied hosts, egress controls, and LinkedIn/Reddit policies are unchanged unless separately approved.
- Provider names, keys, budgets, euros, internal model details, and operator settings never reach public UI text or public JSON.
- No automated outreach or send action is added.
- No new npm or Python dependency is added.
- The frontend remains a static Next.js site. Do not make the marketing site depend on a backend at build time.
- No public performance claim is added. Illustrative data must be labeled next to the figure.
- No commit, branch, push, staging, or destructive cleanup is part of implementation.

## 3. Decisions required before coding

These are blockers, not implementation details. Record each decision in the issue or ADR before the corresponding work package starts.

| Decision | Default recommendation | Why it matters |
|---|---|---|
| Public entry scope | Website required; market, offer, personas, signals optional | Preserves one-field compatibility while improving relevance |
| Public brief fields | `website`, `market`, `offer`, `personas`, `signals` | Gives the engine useful intent without collecting CRM data |
| Exclusions | Defer from anonymous public mode | Exclusions may contain customer or personal data |
| Interpretation checkpoint | Show a compact read-back before execution | Prevents silent assumptions and wasted runs |
| Public demo status | Public acquisition surface, explicitly fictional | Aligns current `/demos/*` routes with user direction |
| Canonical real Scout route | Decide whether `/scout` remains canonical or redirects to `/demos/scout` | Existing compatibility redirects and metadata must not drift |
| Public strategy visibility | Plain-language milestones only | Exposes value without leaking provider or cost details |
| Analytics | Privacy-minimal aggregate activation events only | Needed to evaluate activation without creating a tracking profile |
| First external-client posture | No hosted external client before legal review | Required by `identity/08` and `backend/README.md` |

If any default is rejected, update this document and the relevant authority/ADR before implementation.

## 4. Target architecture

### 4.1 Layering

Keep these boundaries explicit:

```text
Transport
  engineClient.ts / api/public.py

Wire contracts
  frontend scout/types.ts / backend models + publicview

State transition
  scoutReducer.ts

Derived view models
  pure selectors and formatters

Presentation
  entry, run shell, summary, lead cards, evidence, source explorer, gap report

Persistence and orchestration
  publicplane, projections, Store, Engine
```

Presentation components must not parse raw API responses, perform network calls, or implement redaction. Hooks must own effects; reducers must remain pure; selectors must be deterministic.

### 4.2 Public brief contract

Add a versioned, optional public brief without breaking website-only callers:

```text
PublicStartBody:
  website: string
  market?: string
  offer?: string
  personas?: string[]
  signals?: SignalType[]
```

Rules:

- Validate maximum lengths, item counts, and allowed enum values at the API boundary.
- Normalize whitespace and URLs once in the backend.
- Reject credentials, private addresses, unsupported schemes, control characters, and oversized payloads.
- Never accept arbitrary strategy, model, budget, provider, source, or prompt fields from public input.
- Preserve the original website-only request behavior.
- Version the response/read-back shape before adding fields to the existing run snapshot.

The exact schema must be represented in:

- Pydantic request/response types in the backend.
- TypeScript types in `frontend/src/app/scout/types.ts`.
- Contract parity tests.
- Public redaction tests.

### 4.3 Public interpreted brief

Expose a public-safe read-back object, either as a start response or a dedicated preflight endpoint, only after the product decision in section 3:

```text
PublicBriefReadback:
  offer: { value: string; status: "stated" | "inferred" | "unknown" }
  market: { value: string; status: "stated" | "inferred" | "unknown" }
  personas: Array<{ value: string; status: ... }>
  signals: Array<{ value: string; status: ... }>
  unknowns: string[]
  plan_summary: string
```

The public serializer must construct this object from the same approved model used by the engine. Do not duplicate inference logic in the frontend.

## 5. Work packages and sequencing

Work packages are ordered. A package may be implemented in parallel only where its dependency column says so. Each package must land with its own tests and a short change note.

### WP0 — Baseline and contract freeze

**Owner:** Tech lead + product/security reviewer
**Dependencies:** None
**Deliverables:**

- Confirm route canonicalization and public/demo/hosted boundaries.
- Record public fields and forbidden fields.
- Capture baseline typecheck, lint, frontend build, backend tests, and browser checks.
- Generate a current public JSON fixture with synthetic data only.
- Record current response schemas and event kinds.

**Exit criteria:**

- Baseline is green.
- No real URLs, keys, IPs, customer names, or personal data are copied into fixtures.
- The public contract decision table is approved.

### WP1 — Shared public contract and validation

**Owner:** Backend + frontend contract owner
**Dependencies:** WP0
**Deliverables:**

- Add optional brief fields with strict validation.
- Add stable error codes mapped to visitor-readable text.
- Update TypeScript wire types.
- Add contract parity fixtures.
- Keep public redaction centralized in `publicview.py`.

**Tests:**

- Valid website-only request.
- Valid full brief.
- Missing website.
- Oversized offer/market/persona/signal input.
- Invalid enum.
- Private address and malformed URL.
- Credentials and unsupported scheme.
- Unknown JSON fields rejected or ignored according to the selected API policy.

**Exit criteria:**

- Existing website-only clients behave identically.
- Every newly accepted field has a backend type, frontend type, serializer decision, and test.

### WP2 — Interpreted brief and preflight checkpoint

**Owner:** Backend + frontend
**Dependencies:** WP1
**Deliverables:**

- Public-safe read-back projection.
- Confirmation/edit/cancel UI.
- Explicit stated/inferred/unknown rendering.
- No run charge or run start before confirmation, if the chosen product flow requires it.

**Tests:**

- State labels survive serialization.
- Inferred values cannot be rendered as stated.
- Unknown values do not silently become defaults.
- Cancel leaves no run.
- Repeated confirmation cannot create duplicate runs.
- Back/forward navigation does not submit stale state.

**Exit criteria:**

- A user can see what Scout thinks they asked for before spending the run.
- The engine remains authoritative for interpretation.

### WP3 — Result view model and outcome-first shell

**Owner:** Frontend
**Dependencies:** WP0; UI scaffolding may begin during WP1
**Deliverables:**

- Create pure selectors for run summary, top leads, evidence summary, uncertainty/gaps, and technical trace.
- Refactor `Results.tsx` into focused modules.
- Keep `ScoutRun.tsx` as orchestration, not a data transformation monolith.
- Preserve existing source, export, rejection, and gap components behind progressive disclosure.

**Suggested modules:**

```text
scout/results/
  selectors.ts
  ResultSummary.tsx
  PriorityLead.tsx
  LeadEvidenceSummary.tsx
  LeadUncertainty.tsx
  TechnicalTraceDisclosure.tsx
  index.ts
```

Do not create a second lead schema. Selectors consume `PublicRun` and return typed view models.

**Tests:**

- Empty result.
- One fitting company.
- Mixed fitting and unsettled companies.
- Rejected-only result.
- Partial/interrupted result.
- Missing evidence.
- Stale evidence.
- Duplicate lead IDs.
- Snapshot updates do not reorder stable rows unexpectedly.

**Exit criteria:**

- First result viewport answers what was found, why it matters, and what to inspect next.
- Technical details remain available without dominating the result.

### WP4 — Evidence-first lead dossier

**Owner:** Frontend + backend provenance owner
**Dependencies:** WP1, WP3
**Deliverables:**

- Lead-level evidence summary with claim, evidence status, source type, source URL, quote, fetched date, and independence/corroboration state.
- Preserve full `EvidenceDrawer` for deep inspection.
- Distinguish source text from Phiuto interpretation.
- Use freshness language rather than unexplained confidence as the primary signal.

**Backend checks:**

- Every displayed material claim maps to an evidence item or an explicit unknown.
- No evidence URL is emitted unless it passes public URL safety rules.
- Quote length and content remain bounded.
- Untrusted source text is never rendered as markup.

**Tests:**

- Grounded evidence.
- Ungrounded/inferred evidence.
- Multiple independent source groups.
- Same-source duplicate evidence.
- Invalid URL.
- Empty quote.
- Stale timestamp.
- HTML/script payload in quote.
- Redacted people/contact fields.

**Exit criteria:**

- A visitor can inspect a lead’s strongest proof in one interaction.
- Unsupported claims cannot appear as verified.

### WP5 — Live lifecycle and strategy adaptation

**Owner:** Backend orchestration + frontend run-state owner
**Dependencies:** WP1, WP3
**Deliverables:**

- Define stable public-safe event vocabulary for brief accepted, source lane started, signal found, strategy changed, evidence checked, partial completion, and terminal state.
- Map internal engine events to public events in one serializer.
- Show strategy adaptation in plain language without provider, cost, key, or internal agent details.
- Preserve SSE resume semantics and snapshot reconciliation.

**Tests:**

- Duplicate event sequence.
- Out-of-order event sequence.
- Missing event followed by snapshot.
- SSE disconnect/reconnect with `Last-Event-ID`.
- Polling fallback.
- Terminal event before final snapshot.
- Strategy event containing forbidden terms.
- Stream deadline and bounded bytes.

**Exit criteria:**

- Reloading or reconnecting produces the same final state as an uninterrupted run.
- Every terminal state has a specific public explanation.

### WP6 — Mock demo alignment

**Owner:** Frontend
**Dependencies:** WP3, WP4
**Deliverables:**

- Rework the mock demo to teach the same model as real Scout: brief, understood, search lanes, evidence, shortlist, next action.
- Label fictional data and non-live behavior at every relevant result surface.
- Use the same conceptual states and vocabulary as the real run.
- Keep reduced-motion users at settled states.

**Tests:**

- Each demo route prerenders.
- Each page has one primary action.
- No fictional score is described as measured performance.
- Reduced-motion bypasses timers.
- Keyboard navigation and focus order.
- Mobile 320px, 768px, and desktop layout.

**Exit criteria:**

- A visitor understands the Scout loop in two minutes or less without reading technical trace text.
- Mock and real terminology do not contradict each other.

### WP7 — Evidence-rich exports

**Owner:** Backend exports + frontend export panel
**Dependencies:** WP4
**Deliverables:**

- Align CSV/JSON/HTML semantics.
- Include evidence URL, quote, source kind, fetched date, evidence state, and gaps.
- Preserve unknown values as unknown.
- Keep public redaction identical across UI and export.

**Tests:**

- CSV/JSON parity fixture.
- Unicode and delimiter escaping.
- Newline and quote escaping.
- Invalid or hostile source text.
- Export after partial run.
- Export after deletion returns the documented response.
- No private fields in serialized bytes.

**Exit criteria:**

- An exported lead can be audited without opening the web UI.

### WP8 — Privacy-minimal activation instrumentation

**Owner:** Product engineering + privacy reviewer
**Dependencies:** WP3, WP5
**Deliverables:**

- Define aggregate events: entry viewed, brief completed, run started, first result, evidence opened, export requested, run deleted, and CTA clicked.
- Do not log raw website input, share tokens, quotes, IP addresses, or source URLs into analytics.
- Define retention and access controls before enabling collection.

**Exit criteria:**

- Instrumentation can answer activation questions without creating a user tracking profile.
- Privacy review approves event payloads.

## 6. Testing strategy

### 6.1 Required test layers

#### Backend unit tests

Cover pure validation, public serialization, URL safety, source policy, redaction, evidence classification, terminal status mapping, and export formatting.

#### Backend integration tests

Use offline fixture web and deterministic fake LLM/gateway components. Do not call real websites, real search providers, OpenAI, Chromium downloads, or external APIs in normal CI.

Cover public start → run → snapshot, SSE event stream, sources pagination, export, delete and retention, capacity/refusal behavior, concurrent public starts, projection caching, and repeated reads.

#### Frontend unit tests

There is currently no frontend test runner. Before introducing one, stop for explicit approval because the dependency set is frozen. Until then:

- Keep reducers and selectors pure and directly executable with existing tooling.
- Add deterministic fixture scripts using Node built-ins only if a test command can be added without a dependency change.
- Treat `typecheck`, `lint`, and production build as mandatory gates.

Do not claim frontend unit-test coverage that the repository cannot run.

#### Contract tests

Maintain synthetic JSON fixtures shared conceptually by backend and frontend. Validate backend serialized fields match TypeScript declarations, forbidden fields are absent recursively, event kinds are known, enum values are synchronized, and export fields are public-safe.

#### Browser tests

Use the repository’s available browser tooling against the offline fixture backend and the frontend production build. Cover entry, brief checkpoint, run start, live progress, first result, evidence drawer, source explorer, export, delete, invalid/expired run, reconnect after stream interruption, keyboard-only path, reduced-motion path, and 320px/768px/1280px viewports.

### 6.2 Property and invariant tests

Add property-style checks where practical, even if implemented as deterministic generated cases:

- Applying the same event twice does not double-count.
- Replaying an event prefix then a snapshot converges to the same state as snapshot then replay.
- Counters never become negative.
- Terminal state is monotonic.
- A deleted run never becomes readable again.
- Public serializer never emits forbidden recursive keys.
- Every lead claim is either evidenced or explicitly unknown.
- Export and UI selectors agree on lead identity and status.

### 6.3 Stress and soak testing

Stress tests must use synthetic data and local fixtures only.

#### API concurrency

Test many simultaneous starts; multiple readers of one share token; multiple SSE subscribers; repeated source pagination; repeated exports; and concurrent delete/read races.

Verify the global concurrency cap, per-IP admission, run/token isolation, absence of silent SQLite locking errors, and no duplicate starts from retries.

#### Event stream stress

Test long event sequences, reconnects, duplicate `Last-Event-ID`, slow consumers, and bounded stream deadlines. Verify memory remains bounded and streams close cleanly.

#### Run soak

Run the offline engine repeatedly for a fixed duration with deterministic fixtures. Monitor process RSS, SQLite growth, open file descriptors, active asyncio tasks, SSE connection count, projection cache size, and run-handle cleanup. Define pass thresholds before execution; do not turn these measurements into public performance claims.

#### Frontend render stress

Feed reducers and result selectors 0, 1, 10, 100, and maximum supported lead counts; 0, 100, 1,000, and maximum source rows; long quotes and long hostnames; and rapid snapshots during live streaming. Verify no unbounded ticker DOM growth, render loop, horizontal overflow, or keyboard trap.

## 7. Security and privacy gates

Every work package touching public data must pass these gates:

1. No new public field without a minimizer decision.
2. No source URL without URL safety validation.
3. No user-controlled source text rendered as HTML.
4. No named person, personal URL, email, phone number, or inferred contact route in public output.
5. No provider, key, budget, euro amount, or internal setting in public output or logs.
6. Public share tokens remain fragments and are never logged in URLs.
7. Public reads, streams, sources, exports, and deletes retain their authorization and rate limits.
8. Robots, denied-host, SSRF, egress, and Chromium sandbox tests remain green.
9. Synthetic fixtures contain no real customer, credential, IP, or private URL.
10. Legal review remains a release blocker for external clients.

Run the security review before enabling any new public field, source type, export field, or instrumentation event.

## 8. Observability and operational readiness

Add only privacy-safe operational telemetry:

- Run lifecycle counts by status.
- Duration buckets.
- Source-lane counts.
- Error codes.
- SSE reconnect counts.
- Projection cache hit/miss counts.
- Export counts.
- Capacity refusal counts.

Do not log raw websites, share tokens, quotes, source URLs, request bodies, or IP addresses unless an approved security incident path explicitly requires a protected, access-controlled record.

Define alerts for public-start refusal spikes, run-failure spikes, SSE disconnect spikes, projection errors, SQLite lock/busy errors, memory growth during soak, and unexpected forbidden-field serializer output.

## 9. Rollout and rollback

### Rollout order

1. Contract and serializer changes behind compatibility behavior.
2. Backend fixture/integration tests.
3. Frontend selectors and result hierarchy using existing snapshots.
4. Evidence previews.
5. Brief fields and interpreted checkpoint behind a feature flag or environment gate.
6. Strategy events.
7. Mock demo alignment.
8. Exports and instrumentation.

Do not activate a new public brief or public event kind until the corresponding backend and frontend versions are deployed together.

### Rollback requirements

- Existing website-only POST requests remain valid.
- Unknown new event kinds are ignored safely by older clients.
- New snapshot fields are optional.
- Public serializers can disable new fields without deleting stored runs.
- Feature gates can return the previous entry flow.
- Database/schema changes must be additive and reversible.
- A rollback must not expose data that the previous version would have hidden.

## 10. Definition of done

The Scout improvement is complete only when all applicable items are true:

- [ ] Product, route, and public-data decisions are recorded.
- [ ] Public brief schema is typed and validated.
- [ ] Public serializer and forbidden-field tests pass.
- [ ] Website-only backward compatibility passes.
- [ ] Interpreted brief distinguishes stated, inferred, and unknown.
- [ ] Result first viewport is outcome-first.
- [ ] Lead evidence is visible without opening raw technical trace.
- [ ] Full evidence drawer remains available and safe.
- [ ] Strategy adaptation is understandable and public-safe.
- [ ] Partial, failed, refused, deleted, and expired states are distinguishable.
- [ ] SSE reconnect and snapshot reconciliation converge deterministically.
- [ ] Exports match UI semantics and remain redacted.
- [ ] Mock demo teaches the same product model as the real system.
- [ ] Reduced-motion, keyboard, mobile, and screen-reader checks pass.
- [ ] Backend unit, integration, contract, property/invariant, stress, and soak checks pass.
- [ ] Frontend typecheck, lint, production build, dead CSS, token parity, and diff checks pass.
- [ ] Browser pass covers live/offline fixture behavior.
- [ ] Security/privacy review approves the changed public surface.
- [ ] No real secrets or sensitive data entered fixtures, logs, screenshots, or reports.

## 11. Explicit non-goals

Do not implement these as part of this plan:

- Automated email, LinkedIn, or other outreach sending.
- Guessed email addresses or personal contact enrichment.
- CRM integrations.
- Anonymous persistent user profiles.
- New authentication or billing.
- New source providers or robots-policy exceptions.
- A new frontend test framework without dependency approval.
- A new state-management library.
- A full conversational agent UI.
- Public performance claims.
- A redesign of unrelated landing/product pages.

## 12. Handoff checklist for each pull request

Every implementation PR must include:

1. Work package IDs covered.
2. Public contract changes, including fields added and fields explicitly rejected.
3. Test commands and exact results.
4. Synthetic fixture description.
5. Security/privacy impact statement.
6. Responsive and reduced-motion evidence for UI changes.
7. Migration/rollback behavior.
8. Any unresolved product decision, clearly marked as blocked.

No PR is ready for merge if it relies on “the build passed” while skipping backend tests, public redaction tests, browser behavior, or stress testing relevant to its work package.

## 13. Research basis

The plan incorporates the following current guidance reviewed on 2026-10-04:

- [SaaS Hero — B2B SaaS landing page best practices](https://www.saashero.net/design/saas-landing-page-best-practices/): outcome-first value proposition, one primary action, visible product demonstration, and trust near the first action.
- [HubSpot — SaaS landing page examples](https://blog.hubspot.com/marketing/saas-landing-page): concise product explanation, focused conversion path, and proof placed where uncertainty is highest.
- [Apexure — B2B landing page examples](https://www.apexure.com/blog/b2b-landing-page-examples): workflow-oriented benefits and skimmable information hierarchy.
- [Userpilot — Progressive disclosure examples and best practices](https://userpilot.com/blog/progressive-disclosure-examples/): reveal complexity when it becomes useful instead of presenting every capability at once.
- [Chameleon — Interactive demos and product-led growth](https://www.chameleon.io/blog/interactive-demos-product-led-growth): realistic data, short time-to-value, clear progress, and a meaningful aha moment.
- [Trellus — AI for sales prospecting workflows](https://www.trellus.ai/post/ai-for-sales-prospecting-workflows): human checkpoints, evidence-linked recommendations, and AI as research assistance rather than autonomous outreach.
- [TOPO — AI sales prospecting playbooks](https://www.topo.io/blog/ai-for-sales-prospecting-llm-playbooks): signal-based research, verification, and feedback loops.
- [Smartlead — AI prospecting best practices](https://www.smartlead.ai/blog/best-practices-ai-prospecting): data quality, human review, and operational safeguards.

These sources inform UX and workflow priorities only. They do not justify performance claims, source-policy changes, or new data collection in Phiuto.
