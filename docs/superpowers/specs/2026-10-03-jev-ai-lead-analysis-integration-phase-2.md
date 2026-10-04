# Jev AI Phase 2 Integration Spec: Advanced Seams, Concurrency, Telemetry & Diagnostics

**Date:** 2026-10-03  
**Status:** Approved for Implementation  
**Target:** Phiuto Lead Engine (`backend/phiuto/`)  
**Scope:** Criteria Grounding Recovery, Search Snippet Triage, Pitch Quality Auditing, Live Event Telemetry, and CLI Diagnostics Tool.

---

## 1. Overview & System Alignment

Following the successful implementation and verification of Phase 1 (Foundation, Evidence Grounding, Operating Company Pre-screen, Signal Urgency, Persona Matching, Workflow Routing, and News Pre-Screening), Phase 2 expands the dual-model cognition architecture across 5 advanced seams.

```
       [ Web Search Results ] ──────────────► SEAM 1: Search Snippet Triage (Noul)
               │                                       (Prunes aggregators before Scrapling)
               ▼
     [ Qualification Criteria ] ────────────► SEAM 2: Grounding Evidence Recovery (Noul + Sentence)
               │                                       (Rescues ungrounded true criteria)
               ▼
      [ Approach Pitch Draft ] ─────────────► SEAM 3: Voice & Quality Rubric (Score)
               │                                       (Audits consultative tone vs spam)
               ▼
      [ Live Stream Engine ] ───────────────► SEAM 4: Real-time Telemetry (SSE Events)
               │                                       (Emits system_one.decision)
               ▼
      [ CLI Operator Tools ] ───────────────► SEAM 5: Diagnostics & Benchmark (CLI)
                                                       (phiuto test-jev command)
```

---

## 2. Technical Specifications & Concrete Signatures

### 2.1 Criteria Evidence Grounding Recovery (`backend/phiuto/qualify.py:302`)
* **Problem:** If OpenAI passes a criterion but paraphrases or edits the quote, strict substring matching (`grounds_claim`) fails and converts the verdict to `undecidable`.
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
* **Logic:**
  1. Trigger when `v.verdict != "undecidable"` and `not ev` and `ctx.jev and ctx.s.use_jev`.
  2. Evaluate `noul` over `page.page.main_text` with instruction:
     `Does the text explicitly support this qualification criterion: '{crit.text}'?`
  3. If $p \ge 0.70$, call `_find_best_sentence(crit.text + " " + v.reason, page.page.text)`.
  4. If a sentence is found and passes `grounds_claim(extracted, page.page.text)`:
     Reconstruct `ev = [Evidence(url=page.final_url, quote=extracted, grounded=True, fetched_at=page.fetched_at, source_kind="company_site")]` and retain `v.verdict`.
  5. Fallback: If $p < 0.70$ or no exact sentence matches, retain `undecidable`.

### 2.2 Search Snippet Triage (`backend/phiuto/discover.py:765`)
* **Problem:** Web search returns 50–200 domains per query; many are directories, review sites, or generic aggregators not caught by static deny-lists.
* **Interface:**
```python
async def triage_search_candidates(
    ctx: Ctx,
    candidates: list[WebResult],
    *,
    concurrency_limit: int = 10,
) -> tuple[list[WebResult], list[Rejected]]:
    """Filter search candidates concurrently using Jev proposition evaluation."""
```
* **Logic:**
  1. For each `WebResult` candidate, if `r.snippet` has $\ge 35$ characters:
  2. Bounded evaluation with `asyncio.Semaphore(concurrency_limit)` and in-memory deduplication.
  3. Evaluate `noul` on `f"Title: {r.title}\nSnippet: {r.snippet}"`:
     `Is this entity an independent operating commercial business rather than an aggregator, directory, review site, or media post?`
  4. If $p < 0.20$, record `Rejected(..., reason_code="unresolvable_entity", stage="seed")` and discard before queuing for Scrapling scraping.

### 2.3 Pitch Quality & Brand Voice Auditing (`backend/phiuto/deliver.py:672`)
* **Problem:** LLM drafts must adhere to `AGENTS.md` ("numbers over adjectives, no marketing filler").
* **Interface & Data Structure:**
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
* **Logic:**
  1. Evaluate `approach.angle` and `approach.opener` with `evaluate_score`:
     - Level 0: Generic sales spam, buzzwords, or unsubstantiated claims.
     - Level 1: Standard B2B pitch, polite but conventional.
     - Level 2: Highly consultative problem framing, strictly evidence-bound, numbers over adjectives.
  2. If score $< 0.80$:
     Append warning to `approach.risk_factors` and set `approach.automation_allowed = False`.

### 2.4 Live Event Telemetry (`backend/phiuto/context.py`)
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
* **Event:** Emits event name `system_one.decision` formatted as:
  `[System One] {seam} on {target}: {verdict} ({latency_ms:.0f}ms)`
* **Privacy Contract (`identity/12` R6):** No personal names or emails may ever be included in the telemetry event.

### 2.5 CLI Diagnostics Command (`backend/phiuto/__main__.py` & `backend/phiuto/jev.py`)
* **Interface:**
```python
async def run_diagnostics(settings: Settings) -> int:
    """Run an end-to-end benchmark of the Jev System One connection, reporting latency, accuracy, and cost."""
```
* **Subcommand:** `uv run python -m phiuto test-jev`
* **Execution:**
  1. Validates `settings.typesafe_api_key`.
  2. Executes parallel test queries covering `noul`, `choice`, and `score`.
  3. Displays latency benchmark, verification verdicts, and metered cost.
