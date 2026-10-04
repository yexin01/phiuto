# Master Engineering Specification & Implementation Plan: Autonomous B2B Lead Intelligence (2026)

**Document Version:** 2.0.0 (Production Hand-off Ready)  
**Status:** Approved for Implementation  
**Target Systems:** Frontend Marketing & Scout Surface (`frontend/`) & Backend Intelligence Engine (`backend/`)  
**Design Principles:** Verifiable Evidence Grounding, Dual-Model Cognition (System 1 + System 2), Roles-Only Public Privacy, Zero-Drift Token Parity, Frozen Dependencies.

---

## 1. Executive Architecture & System Topology

The platform coordinates a **dual-model cognitive architecture** designed to achieve maximum precision, strict zero-hallucination factual grounding, sub-80ms evaluation latencies, and high sales velocity without ballooning API costs or compromising data privacy.

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                                1. DISCOVERY & SEARCH                                   │
│  - Swedish Registry (Bolagsverket / Allabolag)                                         │
│  - Job Postings (Arbetsförmedlingen Platsbanken)                                       │
│  - Web Search (Bing / Google Search API)                                               │
└──────────────────────────────────────────┬─────────────────────────────────────────────┘
                                           │ Candidates (WebResult[])
                                           ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        2. SYSTEM 1: HIGH-THROUGHPUT TRIAGE                             │
│                           (Jev AI / TypeSafe <80ms)                                    │
│  - SEAM 1: Search Snippet Triage (prunes aggregators/directories before scraping)     │
│  - SEAM 2: Parked Domain & Directory Pre-Screen (fast rejection)                       │
│  - SEAM 3: Proposition Grounding Evidence Recovery (rescues ungrounded true criteria)  │
│  - SEAM 4: Consultative Brand Voice Audit (anti-spam & consultative tone check)        │
│  - SEAM 5: Telemetry & Live SSE Stream (system_one.decision)                           │
└──────────────────────────────────────────┬─────────────────────────────────────────────┘
                                           │ Filtered Targets
                                           ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        3. RESILIENT EGRESS & STORAGE CORE                              │
│  - SSRF Filter (is_public_address: IPv4, IPv6, NAT64, Cloud Metadata)                 │
│  - HTTP Gateway (16-slot Concurrency Semaphore + Single-Flight DNS Coalescing)        │
│  - SQLite WAL Store (BEGIN IMMEDIATE, busy_timeout=5000, zero-lock concurrency)        │
└──────────────────────────────────────────┬─────────────────────────────────────────────┘
                                           │ Grounded Pages & Transcripts
                                           ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        4. SYSTEM 2: DEEP CONTEXTUAL REASONING                          │
│                               (OpenAI LLM Seam)                                        │
│  - Strict Qualification Rubric & Technology Footprint Extraction                       │
│  - Verifiable Timing Signals (grounds_claim enforced)                                  │
│  - Multi-Persona Consultative Outreach Generation (CFO, CTO, RevOps)                   │
└──────────────────────────────────────────┬─────────────────────────────────────────────┘
                                           │ Structured Prospect Dossier
                                           ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                     5. SALES WORKFLOW VELOCITY & EXPORT (UI)                           │
│  - Triage Toolbar: Instant ICP (≥75%), Timing Triggers, Switchboard Route filter       │
│  - Sequential Queue Stepper: Keyboard-driven linear traversal (Alt + ← / →)            │
│  - Zero-Latency RFC 4180 Client-Side CSV Export (Salesforce & HubSpot format)          │
│  - One-Click Executive Territory Briefing (Markdown clipboard synthesis)               │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Technical Specifications: Backend Dual-Model Seams (Phase 2)

### 2.1 Seam 1: Search Snippet Triage (`backend/phiuto/discover.py`)
- **Objective:** Filter out aggregators, job boards, business directories, and review portals from search engine results *before* issuing HTTP scrapers or browser launches.
- **Location:** In `backend/phiuto/discover.py`, integrate `triage_search_candidates`.
- **Signature:**
  ```python
  async def triage_search_candidates(
      ctx: Ctx,
      candidates: list[WebResult],
      *,
      concurrency_limit: int = 10,
  ) -> tuple[list[WebResult], list[Rejected]]:
      """Filter search candidates concurrently using Jev proposition evaluation.
      
      Evaluates candidates whose snippets contain >= 35 characters.
      Rejects entities with p < 0.20 as 'unresolvable_entity' at stage 'seed'.
      """
  ```
- **Proposition Prompt:**
  `"Is this entity an independent operating commercial business rather than an aggregator, directory, review site, job portal, or media post?"`
- **Defensive Safeguards:**
  - Bounded concurrency with `asyncio.Semaphore(concurrency_limit)`.
  - In-memory domain deduplication to avoid redundant evaluation.
  - If Jev call fails (timeout or 5xx), the candidate is **retained** (fail-open) to prevent dropping valid prospects.
- **Unit & Stress Testing:**
  - Test with 100 mixed search results (legitimate SaaS firms vs. Yelp, Clutch, LinkedIn company search, YellowPages).
  - Verify rejection accuracy $\ge 95\%$ on directories and zero false rejections on high-confidence corporate domains.

---

### 2.2 Seam 2: Criteria Evidence Grounding Recovery (`backend/phiuto/qualify.py`)
- **Objective:** Prevent false-negative `undecidable` verdicts when an LLM qualifies a criterion accurately but paraphrases or edits the quote.
- **Location:** In `backend/phiuto/qualify.py:302`, hook `recover_criterion_evidence`.
- **Signature:**
  ```python
  async def recover_criterion_evidence(
      ctx: Ctx,
      criterion: Criterion,
      reason: str,
      pages: list[FetchResult],
  ) -> tuple[str, list[Evidence]]:
      """Attempt to recover verbatim evidence for an ungrounded criterion using Jev proposition checking."""
  ```
- **Algorithm:**
  1. Trigger when `v.verdict != "undecidable"` and `not ev` and `ctx.jev and ctx.s.use_jev`.
  2. For candidate pages, evaluate `noul`:
     `"Does the text explicitly support this qualification criterion: '{criterion.text}'?"`
  3. If probability $p \ge 0.70$, call `_find_best_sentence(criterion.text + " " + reason, page.page.text)`.
  4. If a candidate sentence satisfies `grounds_claim(extracted, page.page.text)`:
     Reconstruct `Evidence(url=page.final_url, quote=extracted, grounded=True, fetched_at=page.fetched_at, source_kind="company_site")` and preserve `v.verdict`.
  5. Fallback: If $p < 0.70$ or sentence alignment fails, safely retain `undecidable`.

---

### 2.3 Seam 3: Consultative Brand Voice & Anti-Spam Rubric (`backend/phiuto/deliver.py`)
- **Objective:** Enforce consultative B2B communication standards ("numbers over adjectives, no marketing filler") across all generated outreach angles.
- **Location:** In `backend/phiuto/deliver.py:672`.
- **Data Contract:**
  ```python
  @dataclass(frozen=True)
  class VoiceAuditResult:
      score: float           # 0.0 to 2.0 scale
      confidence: float
      passed: bool           # score >= 0.80
      warning: str = ""
  ```
- **Scoring Rubric (Continuous 0.0 to 2.0 via `evaluate_score`):**
  - **Level 0 (Score < 0.80):** Buzzwords (*"synergy"*, *"game-changer"*, *"hope this email finds you well"*), aggressive hard selling, or unsubstantiated claims.
  - **Level 1 (0.80 - 1.40):** Standard professional B2B outreach, polite and clear.
  - **Level 2 (1.40 - 2.00):** Consultative problem framing, grounded in verified timing signals and specific business pain.
- **Action on Failure:** If `passed is False`, set `approach.automation_allowed = False` and append warning to `approach.risk_factors`.

---

### 2.4 Seam 4: Structured Telemetry & Live Event Stream (`backend/phiuto/context.py`)
- **Objective:** Real-time visibility into System 1 decisions without exposing personal data.
- **Signature:**
  ```python
  def emit_jev(
      self,
      seam: str,
      target: str,
      latency_ms: float,
      verdict: str,
      confidence: float | None = None,
      cost_eur: float = 0.0,
  ) -> None:
      """Emit a structured System One decision to the run ledger and live SSE event stream."""
  ```
- **Event Name:** `system_one.decision`
- **Privacy Standard (`identity/12` R6):** No individual personal names or email addresses may be emitted. Only company domains and aggregate criteria identifiers are permitted.

---

### 2.5 Seam 5: CLI Diagnostics Command (`backend/phiuto/__main__.py` & `jev.py`)
- **Command:** `uv run python -m phiuto test-jev`
- **Output:**
  - Connection & API key validation.
  - Latency benchmarks (p50, p95) for `noul`, `choice`, and `score`.
  - Batching throughput test.
  - Live budget metering and cost tally.

---

## 3. Technical Specifications: Frontend Sales Velocity & Export Suite

### 3.1 Pure Client-Side Filter Engine (`frontend/src/app/internal/lead-engine-demo/leadFilters.ts`)
- **Location:** `frontend/src/app/internal/lead-engine-demo/leadFilters.ts` (shared with `/scout/`).
- **Data Model:**
  ```typescript
  export interface LeadFilterState {
    query: string;
    minFit: number;              // 0 to 100
    onlyWithTriggers: boolean;   // Active hiring or organizational signals
    onlyWithPhone: boolean;      // Verified switchboard phone route
    disposition: "all" | "starred" | "to_contact" | "contacted" | "disqualified";
  }
  ```
- **Purity & Scalability Contract:** Pure synchronous function with zero allocations in the inner loop; executes in $<1\text{ms}$ over 5,000 accounts.

---

### 3.2 Sales Triage Toolbar (`LeadFilterBar.tsx`)
- **Location:** Directly above the Table, Board, and Dossier tablist.
- **Interactive Controls:**
  1. **Instant Search Input:** Matches company name, sector, city, keywords.
  2. **Filter Chips:**
     - `All (${N})`
     - `🎯 High Fit (≥75%)`
     - `⚡ Active Timing Triggers`
     - `📞 Switchboard Phone Route`
     - `★ Starred / To Contact`
  3. **Counter & Reset:** Displays `Showing X of Y companies • Clear filters`.

---

### 3.3 Sequential Dossier Traversal Queue (`DossierQueueNav.tsx`)
- **Location:** Integrated into `DossierHeader.tsx`.
- **Keyboard Shortcuts:**
  - `Alt + Left`: Navigate to previous account in filtered queue.
  - `Alt + Right`: Navigate to next account in filtered queue.
- **State Preservation:** Keeps the user's currently selected tab (*Action & Angle* vs *Verified Proof* vs *Timing Signals*) across company transitions.

---

### 3.4 Instant RFC 4180 Client-Side CSV & Markdown Export (`exportUtils.ts`)
- **RFC 4180 CSV Engine:**
  - Escapes double-quotes (`""`), wraps cells with commas, preserves CRLF (`\r\n`).
  - Standardized CRM headers:
    `Company Name, Website, Country, City, Sector, Headcount, Company Fit %, Timing Fit %, Target Buying Role, Top Reason to Call, Primary Timing Signal, Switchboard Route, Verification Status, Export Date`
  - Browser download executed via dynamic `Blob` creation with zero network egress.
- **Synthesized Markdown Briefing:**
  - Formats an executive summary of selected targets ready to paste into Slack, Notion, or CRM deal notes.
  - Copies to clipboard with visual toast confirmation.

---

### 3.5 Multi-Persona Outreach Angle Selector (`PersonaOpenerSelector.tsx`)
- **Personas Supported:**
  1. **Economic Buyer:** CFO / VP Finance (Focus: Cost reduction, ROI, headcount leverage).
  2. **Technical Champion:** CTO / VP Engineering (Focus: Architecture, security, tech stack fit).
  3. **Functional Leader:** Head of Sales / RevOps (Focus: Pipeline velocity, conversion rate, SDR productivity).
- **UI:** Segmented control button group with 1-click copy action.

---

## 4. Verification, Testing & Stress Testing Plan

### 4.1 Automated Stress Test Matrix

| ID | Test Suite Name | Target Module | Stress Condition & Assertion |
|:---|:---|:---|:---|
| **ST-06** | **Search Snippet Triage Saturation** | `backend/phiuto/discover.py` | 150 concurrent snippet classifications under artificial latency; verify bounded semaphore (`<=10`) and zero unhandled rejections. |
| **ST-07** | **Evidence Grounding Recovery Fuzzing** | `backend/phiuto/qualify.py` | 50 paraphrased/reordered sentences; assert that verbatim substring matching is recovered or safely falls back to `undecidable`. |
| **ST-08** | **Client-Side Filter & CSV Benchmark** | `frontend/src/app/internal/lead-engine-demo/` | 10,000 synthetic leads filtered, sorted, and converted to RFC 4180 CSV; execution time must stay under 25ms. |
| **ST-09** | **Chaos Fault Injection & Circuit Breakers** | `backend/phiuto/jev.py` & `deliver.py` | Inject continuous 429 ratelimits and 504 timeouts; assert that pipeline falls back cleanly to System 2 without hanging. |

### 4.2 Quality Gates & Operating Run Commands

```bash
# 1. Full Backend Verification & Regression Gate
cd backend && uv run pytest -k "not test_scraping_live"

# 2. Run All Stress & Concurrency Test Suites
cd backend && uv run pytest tests/test_store_concurrency.py tests/test_gateway_saturation.py tests/test_booking_concurrency_race.py tests/test_chaos_fault_injection.py tests/test_ssrf_matrix_deep.py -v

# 3. CLI Diagnostics Subcommand Benchmark
cd backend && uv run python -m phiuto test-jev

# 4. Frontend Typecheck, Lint, and Static Build
cd frontend && npm run typecheck && npm run lint && npm run build

# 5. Token Parity, Comment Balance, and Dead CSS Check
node tools/checks/check-token-parity.mjs
node tools/guard/check-dead-css.mjs frontend
awk '{o+=gsub(/\/\*/,"&"); c+=gsub(/\*\//,"&")} END{printf "%d /* vs %d */\n",o,c; exit (o==c)?0:1}' frontend/src/app/globals.css

# 6. Repo Guard Integrity Audit
bash tools/guard/guard.sh tracked
```

---

## 5. Non-Negotiable Operational Constraints

1. **Never Commit or Push Unprompted:** No `git add`, `git commit`, `git push`, or `git stash` without explicit user instruction.
2. **Frozen Dependencies:** Zero modifications to `frontend/package.json` or `backend/pyproject.toml`.
3. **Roles-Only Public Privacy:** No individual personal identities exposed on public prerendered surfaces (GDPR Art. 6(1)(f)).
4. **Verifiable Proof Only:** Every claim must satisfy strict `grounds_claim` against primary source HTML.
