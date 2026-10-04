# Master Lead Intelligence & System One Cognitive Architecture: End-to-End Engineering Specification & Hand-Off Guide

**Document Version:** 2.0.0 (Production Blueprint)  
**Date:** 2026-10-04  
**Target Systems:** `backend/phiuto/` (Engine) & `frontend/` (Lead Cockpit)  
**Target Audience:** AI Engineering Team, Lead Engine Developers, Infrastructure & GTM  
**Core Stack:** Python 3.13, `uv`, SQLite WAL, Scrapling, TypeSafe Jev AI (System One), OpenAI (System Two), Next.js App Router, TypeScript  
**Operating Contract:** [`AGENTS.md`](file:///Users/xinye/Documents/GitHub/phiuto/AGENTS.md) (Zero unprompted git commits, frozen dependencies, 100% offline unit testing)

---

## 1. Executive Strategy & Architectural Principles

### 1.1 The Dual-Model Cognition Invariant
Phiuto decouples lead intelligence into two cognitive tiers:
1. **System One (TypeSafe Jev AI):** High-speed ($<100$ms), deterministic, bounded mathematical inference (`noul`, `choice`, `score`). Executes high-volume screening, proposition verification, rubric scoring, and triage at \$0.042 / 1M tokens.
2. **System Two (OpenAI Frontier):** Deliberate, open-ended reasoning, consultative problem synthesis, and strategic sales angle formulation.

```
+─────────────────────────────────────────────────────────────────────────────────────────────+
|                             DUAL-MODEL COGNITION ARCHITECTURE                               |
|                                                                                             |
|  [ Web DOM / Registry / Job Ads / DNS ]                                                     |
|                │                                                                            |
|                ▼                                                                            |
|  ┌───────────────────────────────────────────────────────────────────────────────────────┐  |
|  │ SYSTEM ONE INFERENCE (TypeSafe Jev, <100ms, $0.042/1M tokens)                         │  |
|  │  1. Search Snippet Triage (triage_search_candidates) ──► Prunes aggregators/blogs     │  |
|  │  2. Criteria Grounding Recovery (recover_criterion_evidence) ──► Rescues true facts   │  |
|  │  3. Pitch Voice Auditing (audit_approach_voice) ──► Enforces consultative standards   │  |
|  │  4. Entity Resolution (resolve_corporate_entity) ──► Resolves holding vs subsidiary   │  |
|  │  5. Regulatory Radar (score_regulatory_urgency) ──► CSRD / NIS2 / DORA trigger radar  │  |
|  │  6. Composite Evaluation (composite_company_evaluation) ──► 1 single-pass HTTP hop    │  |
|  └──────────────────────────────────────────┬────────────────────────────────────────────┘  |
|                                             │ Calibrated Confidences & State                |
|                                             ▼                                               |
|  ┌───────────────────────────────────────────────────────────────────────────────────────┐  |
|  │ SYSTEM TWO REASONING (OpenAI Frontier LLM)                                            │  |
|  │  • Evidence-Bound Consultative Briefing                                               │  |
|  │  • Sales Objection Anticipation                                                       │  |
|  │  • Complex Multi-Perspective Reasoning                                                │  |
|  └──────────────────────────────────────────┬────────────────────────────────────────────┘  |
|                                             │ Streamed Ledger Events                        |
|                                             ▼                                               |
|  ┌───────────────────────────────────────────────────────────────────────────────────────┐  |
|  │ LIVE LEAD COCKPIT (Next.js App Router / SSE)                                          │  |
|  │  • Real-time confidence dials & sub-100ms badges (/internal/lead-engine-demo)         │  |
|  │  • Dynamic probability threshold sliders (0.65 <-> 0.85)                              │  |
|  └───────────────────────────────────────────────────────────────────────────────────────┘  |
+─────────────────────────────────────────────────────────────────────────────────────────────+
```

### 1.2 Non-Negotiable System Invariants
- **Frozen Dependency Policy:** Zero edits to `backend/pyproject.toml`, `backend/uv.lock`, or `frontend/package.json`. No external libraries.
- **Offline Test Gate:** Every unit test must run completely offline using `httpx.MockTransport` in `< 3.0s`.
- **Single-Sheet Grounding:** Probability is NOT evidence. No claim or criterion can be marked `grounded=True` unless the verbatim extracted sentence satisfies `grounds_claim(sentence, page.page.text)` against raw HTML.
- **Privacy Invariant (`identity/12` R6):** No personal data (names, private emails, individual phone numbers) may appear in ledger telemetry events.
- **Circuit-Breaking Fault Tolerance:** Any Jev failure (429, 50x, timeout) must gracefully degrade to the baseline LLM or safe default without aborting the run.

---

## 2. Component Specifications & Interfaces

### Component 1: Criteria Evidence Grounding Recovery
* **Target File:** [`backend/phiuto/qualify.py`](file:///Users/xinye/Documents/GitHub/phiuto/backend/phiuto/qualify.py)
* **Interface:**
```python
async def recover_criterion_evidence(
    ctx: Ctx,
    criterion: Criterion,
    reason: str,
    pages: list[FetchResult],
) -> tuple[str, list[Evidence]]:
    """Attempt to recover verbatim evidence for an ungrounded criterion using Jev proposition checking."""
```
* **Algorithm:**
  1. Filter `pages` for keyword overlap with `criterion.text`.
  2. Clip candidate page text to 5,000 characters.
  3. Evaluate Jev `evaluate_noul`:
     - Instruction: `f"Does the text explicitly support this qualification criterion without speculation: '{ctx.untrusted.line(criterion.text, 300)}'?"`
  4. If $p \ge 0.70$:
     - Extract best sentence: `extracted = _find_best_sentence(criterion.text + " " + reason, page.page.text)`.
     - Invariant assertion: `if extracted and grounds_claim(extracted, page.page.text):`
       - Return `("pass", [Evidence(url=page.final_url, quote=extracted, grounded=True, fetched_at=page.fetched_at, source_kind="company_site")])`.
  5. Fallback: If $p < 0.70$ or sentence verification fails, return `("undecidable", [])`.

---

### Component 2: Search Candidate Snippet Triage
* **Target File:** [`backend/phiuto/discover.py`](file:///Users/xinye/Documents/GitHub/phiuto/backend/phiuto/discover.py)
* **Interface:**
```python
async def triage_search_candidates(
    ctx: Ctx,
    candidates: list[WebResult],
    *,
    concurrency_limit: int = 10,
) -> tuple[list[WebResult], list[Rejected]]:
    """Filter search candidates concurrently using bounded Jev proposition evaluation."""
```
* **Architecture & Scalability:**
  - Bounded concurrency via `asyncio.Semaphore(concurrency_limit)`.
  - In-memory domain deduplication via `registrable_domain()`.
  - Character gate: only evaluate candidates with snippets $\ge 35$ characters.
  - Proposition: `"Is this search result an independent operating commercial business or organization, rather than a web directory, listing site, generic blog, or aggregator?"`
  - If $p < 0.20$: Reject early with `reason_code="unresolvable_entity"`, `stage="seed"` before scheduling Scrapling fetches.

---

### Component 3: Pitch Quality & Brand Voice Auditing
* **Target File:** [`backend/phiuto/deliver.py`](file:///Users/xinye/Documents/GitHub/phiuto/backend/phiuto/deliver.py)
* **Schema & Interface:**
```python
@dataclass(frozen=True)
class VoiceAuditResult:
    score: float           # Continuous 0.0 to 2.0
    confidence: float
    passed: bool           # score >= 0.80
    warning: str = ""

async def audit_approach_voice(
    ctx: Ctx,
    angle: str,
    opener: str = "",
) -> VoiceAuditResult:
    """Evaluate drafted outreach against consultative B2B standards."""
```
* **Rubric Levels:**
  - Level 0: `"Generic sales spam: aggressive pitch, promotional buzzwords, unsubstantiated hype, or pressure tactics."`
  - Level 1: `"Standard B2B email: polite and professional, but conventional vendor-centric framing."`
  - Level 2: `"Consultative peer dialogue: strictly evidence-grounded, specific problem framing, numbers over adjectives, zero filler."`
* **Enforcement:** If `score < 0.80`, append structured warning to `approach.risk_factors` and set `approach.automation_allowed = False`.

---

### Component 4: Live Event Telemetry Stream
* **Target File:** [`backend/phiuto/context.py`](file:///Users/xinye/Documents/GitHub/phiuto/backend/phiuto/context.py)
* **Interface:**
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
* **Privacy Sanitation:** Never serialize individual names or personal emails into the telemetry payload. Only include `seam`, `target` (domain/URL), `latency_ms`, `verdict`, and `cost_eur`.

---

### Component 5: CLI Diagnostics Tool (`phiuto test-jev`)
* **Target File:** [`backend/phiuto/__main__.py`](file:///Users/xinye/Documents/GitHub/phiuto/backend/phiuto/__main__.py) & [`backend/phiuto/jev.py`](file:///Users/xinye/Documents/GitHub/phiuto/backend/phiuto/jev.py)
* **Command:** `uv run python -m phiuto test-jev`
* **Interface:**
```python
async def run_diagnostics(settings: Settings) -> int:
    """Benchmark Jev API connectivity, latency, primitive parsing, and spend accounting."""
```
* **Output:** Displays status, TLS round-trip latency, proposition verification, categorical classification, continuous rubric score, and total spend in EUR.

---

### Component 6: Corporate Entity Resolution (Horizon 1)
* **Target File:** `backend/phiuto/resolve.py`
* **Interface:**
```python
@dataclass(frozen=True)
class EntityResolutionResult:
    relationship: str  # "direct_operating_entity" | "subsidiary_of_register" | "unrelated_entity" | "brand_name_of_register"
    confidence: float
    is_commercially_active: bool
    canonical_name: str
    canonical_orgnr: str

async def resolve_corporate_entity(
    ctx: Ctx,
    domain: str,
    page_text: str,
    register_name: str,
    register_orgnr: str,
) -> EntityResolutionResult:
    """Disambiguate holding companies, operating subsidiaries, and brand names in <100ms."""
```

---

### Component 7: Regulatory & Technographic Trigger Radar (Horizon 2)
* **Target File:** `backend/phiuto/signals.py`
* **Rubric Definition:**
```python
REGULATORY_COMPLIANCE_LEVELS = [
    "No observed regulatory exposure or compliance mention",
    "Passive compliance awareness: standard disclaimer or generic policy page",
    "Active compliance deployment: recruiting compliance officers, RFP for audit tools",
    "Impending regulatory enforcement deadline explicitly stated on public record",
]

async def score_regulatory_urgency(
    ctx: Ctx,
    evidence_text: str,
    mandate_name: str = "CSRD / NIS2 / DORA",
) -> tuple[float, float]:
    """Score impending regulatory urgency (0.0 to 3.0 scale) and confidence."""
```

---

### Component 8: Composite Single-Pass Inference (Horizon 3)
* **Target File:** `backend/phiuto/qualify.py`
* **Interface:**
```python
async def composite_company_evaluation(
    ctx: Ctx,
    home_page_text: str,
    persona_functions: list[str],
) -> dict[str, Any]:
    """Execute entity acceptance, industry vertical, enterprise maturity, and buying center in 1 single pass (~95ms)."""
```
* **Payload Structure:**
```json
{
  "model": "jev-latest",
  "state": "...",
  "questions": {
    "is_operating": { "type": "noul", "instructions": "Is this an active commercial operating enterprise?" },
    "vertical": { "type": "choice", "options": ["saas", "industrial", "services", "ecommerce", "other"] },
    "maturity": { "type": "score", "levels": ["Early startup", "Established mid-market", "Enterprise"] },
    "primary_buyer": { "type": "choice", "options": ["engineering", "finance", "operations", "security", "other"] }
  }
}
```

---

### Component 9: Live Lead Cockpit & Real-Time UX (Horizon 4)
* **Target Files:**
  - `frontend/src/app/internal/lead-engine-demo/useRunTerritory.ts`
  - `frontend/src/app/internal/lead-engine-demo/components/SystemOneBadge.tsx`
* **Behavior:**
  - Connects to SSE event stream `/api/runs/{id}/stream`.
  - Parses `system_one.decision` events and renders live sub-second badges (`Fast-Screened: 82ms`, `Confidence: 0.94`).
  - Implements dynamic threshold slider ($0.65 \leftrightarrow 0.85$) enabling sales leaders to filter sequence candidates in real time.

---

## 3. Comprehensive Testing & Stress-Testing Matrix

The development team must implement the following 12 stress tests in `backend/tests/test_jev.py`:

| Test ID | Test Function | Scenario & Invariant Assertions |
| :--- | :--- | :--- |
| **ST-01** | `test_criteria_recovery_success` | Paraphrased quote where Jev $p=0.85$ and exact sentence exists $\to$ `verdict="pass"` and `Evidence` recovered. |
| **ST-02** | `test_criteria_recovery_unsupported` | Jev $p=0.15$ $\to$ `verdict="undecidable"` retained, no evidence attached. |
| **ST-03** | `test_criteria_recovery_hallucination_guard` | **Hallucination test:** Jev reports $p=0.95$, but no sentence on page matches $\to$ rejected, remains `undecidable`. |
| **ST-04** | `test_snippet_triage_drops_directory` | Search result for directory listing with $p=0.08$ $\to$ filtered out, recorded in `rejected`. |
| **ST-05** | `test_snippet_triage_keeps_operating_company` | Search result for real B2B software firm with $p=0.88$ $\to$ admitted to crawl list. |
| **ST-06** | `test_snippet_triage_concurrency` | **Concurrency stress test:** 50 candidate snippets processed concurrently $\to$ completes under 500ms without pool errors. |
| **ST-07** | `test_voice_audit_flags_spam` | Promotional email full of buzzwords with score $0.35$ $\to$ `passed=False`, risk warning added. |
| **ST-08** | `test_voice_audit_passes_consultative` | Evidence-based consultative email with score $1.85$ $\to$ `passed=True`, automation allowed. |
| **ST-09** | `test_emit_jev_telemetry_schema` | **Privacy audit:** Emits `system_one.decision` $\to$ verifies payload has no personal data and conforms to schema. |
| **ST-10** | `test_cli_diagnostics_mocked` | Tests `run_diagnostics()` with mock transport $\to$ returns 0 on success, 1 on 401 Unauthorized. |
| **ST-11** | `test_composite_single_pass_evaluation` | Verifies multi-question payload parsing across `noul`, `choice`, and `score` in one mock request. |
| **ST-12** | `test_entity_resolution_holding_vs_operating` | Disambiguates holding entity vs operating dotterbolag from simulated Bolagsverket record. |

---

## 4. Developer Hand-Off Sequence

The implementation team must execute in strict chronological order:

```
[ Step 1: Telemetry Helper ]  Ctx.emit_jev in context.py + unit test ST-09
           │
           ▼
[ Step 2: Criteria Recovery ] recover_criterion_evidence in qualify.py + tests ST-01, ST-02, ST-03
           │
           ▼
[ Step 3: Snippet Triage ]   triage_search_candidates in discover.py + tests ST-04, ST-05, ST-06
           │
           ▼
[ Step 4: Voice Auditing ]   audit_approach_voice in deliver.py + tests ST-07, ST-08
           │
           ▼
[ Step 5: CLI Diagnostics ]  run_diagnostics & test-jev in __main__.py + test ST-10
           │
           ▼
[ Step 6: Entity Resolution ] resolve_corporate_entity in resolve.py + test ST-12
           │
           ▼
[ Step 7: Regulatory Radar ]  score_regulatory_urgency in signals.py
           │
           ▼
[ Step 8: Composite Pass ]   composite_company_evaluation in qualify.py + test ST-11
           │
           ▼
[ Step 9: Frontend UI ]      SystemOneBadge & SSE stream in lead-engine-demo
           │
           ▼
[ Step 10: Final Audit ]     uv run pytest + npm run lint/typecheck + guard.sh tracked
```

---

## 5. Verification Commands

Before reporting completion, the developer must run:

```bash
# 1. Run all Jev tests (100% offline, ~3.0s)
cd backend && uv run pytest tests/test_jev.py -v

# 2. Run core regression suites
cd backend && uv run pytest tests/test_pipeline_fixes.py tests/test_deliver.py tests/test_people_off.py -v

# 3. Check frontend integrity
cd ../frontend && npm run typecheck && npm run lint

# 4. Verify supply-chain guard (from repo root)
cd .. && bash tools/guard/guard.sh tracked
```
