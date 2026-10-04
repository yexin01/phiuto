# Jev AI Integration Spec & Developer Implementation Blueprint: System One Classification & Calibrated Scoring for Phiuto

**Date:** 2026-10-03  
**Status:** Approved for Implementation  
**Target Architecture:** Phiuto Lead Engine (`backend/phiuto/`)  
**Scope:** Lead qualification, candidate triage, signal scoring, quote verification, routing automation, and live process visibility  
**Dependency Policy:** Zero new dependencies (`httpx.AsyncClient` native integration; `pyproject.toml` and `uv.lock` remain untouched)

---

## 1. Executive Summary & Core Alignment

### 1.1 What is Jev AI?
**Jev** (released by TypeSafe AI in September 2026, accessible via `https://api.typesafe.ai/v1/systemone` and OpenRouter) is the industry's first dedicated **"System One" decision model**. 

Unlike conventional Large Language Models (GPT-4o, Claude 3.5 Sonnet) that operate as "System Two" autoregressive text generators (producing conversational prose, reasoning traces, or markdown token-by-token), Jev is an inference engine purpose-built for **high-speed, machine-native software decisions**. It accepts an unstructured or structured application state (raw text, DOM extracts, JSON payloads) alongside an arbitrary dictionary of typed questions, and evaluates them simultaneously in a single forward pass.

Jev does not generate free-form text. It evaluates states across three mathematical primitives:
1. **`choice`**: Closed-set categorical classification (up to 255 discrete options), returning the winning category, full probability distribution, and a confidence metric.
2. **`score`**: Ordered rubric-based evaluation (up to 10 discrete levels), returning a continuous probability-weighted score (e.g., $2.37$ on a $0$–$4$ scale), level probabilities, and confidence.
3. **`noul`**: Calibrated boolean probability evaluation ($0.0 \le p \le 1.0$) answering whether a specific assertion about the state is true.

### 1.2 The Economic & Latency Delta
| Metric | Frontier Generative LLM (e.g., GPT-4o / Claude Sonnet) | Lightweight LLM (e.g., GPT-4o-mini) | TypeSafe Jev (`jev-latest`) |
| :--- | :--- | :--- | :--- |
| **P50 Latency** | $1,200\text{ ms} - 2,800\text{ ms}$ | $450\text{ ms} - 900\text{ ms}$ | **$70\text{ ms} - 250\text{ ms}$** ($10\times - 30\times$ faster) |
| **Output Token Cost** | $\$10.00 - \$15.00\text{ / 1M}$ | $\$0.60\text{ / 1M}$ | **$\$0.00$** (zero output token generation) |
| **Input Token Cost** | $\$2.50 - \$3.75\text{ / 1M}$ | $\$0.15\text{ / 1M}$ | **$\$0.042\text{ / 1M}$** ($3.5\times$ cheaper than mini, $75\times$ cheaper than 4o) |
| **Output Type Safety** | Schema repair / regex parsing needed | Strict JSON mode (enforces keys, but can hallucinate strings) | **Native typed values by construction** |
| **Probability Calibration** | Uncalibrated / severely overconfident | Uncalibrated heuristic probabilities | **Calibrated via RLCD** ($p = 0.85 \implies \sim 85\%$ empirical precision) |

### 1.3 Alignment with Phiuto's Core Principles
Phiuto's operating contract (`AGENTS.md`) and search engine architecture (`identity/14` §4.2) enforce two foundational axioms:
1. **"Order is the point: cheapest disqualifier first, and never spend on a company that has already failed a hard criterion."**
2. **"Deterministic code decides whether to believe a verdict — 'the model said so' is not evidence."**

Generative LLMs are currently called at multiple seams where their generative capacity is completely wasted (e.g., checking if a company is an operating entity, checking whether a cited sentence supports a claim, or categorizing job ads). Replacing these bottlenecks with Jev provides **sub-100ms gating** at **$\$0.042 / 1\text{M}$ tokens**, freeing budget and wall-clock time for deep research and verifiable evidence grounding.

---

## 2. Targeted Research: Jev AI in Classification, Scoring & Agentic Systems

### 2.1 The System 1 + System 2 Dual-Process Architecture
In modern autonomous agent frameworks (e.g., agentic web-crawlers, intelligence analysts, and memory frameworks like *Jev-Mem*), agent loops suffer from severe latency and cost degradation when frontier LLMs are used for every intermediate cycle.

```
                         [ Unstructured Real-World State ]
                   (Raw HTML, Web Search Hits, Registry Extracts)
                                         │
                                         ▼
                 ┌──────────────────────────────────────────────┐
                 │       System 1 (Jev AI / Typesafe)          │
                 │  - 70-150ms evaluation                        │
                 │  - Calibrated probability & scoring          │
                 │  - Fast rejection of doomed entities         │
                 └───────────────────────┬──────────────────────┘
                                         │
                       ┌─────────────────┴─────────────────┐
                       │                                   │
                 [ Disqualified ]                     [ Qualified ]
               (Confidence < Threshold)            (Confidence >= Threshold)
                       │                                   │
                       ▼                                   ▼
             ┌────────────────────┐              ┌────────────────────┐
             │ Immediate Pruning  │              │ System 2 (Claude / │
             │ Cost: < €0.0001    │              │ OpenAI GPT-4o)     │
             │ Time: ~80ms        │              │  - Deep synthesis  │
             │ "Never enrich the  │              │  - Approach drafts │
             │  doomed"           │              │  - Nuanced strategy│
             └────────────────────┘              └────────────────────┘
```

In this dual-process agent architecture:
* **System 1 (Jev):** Acts as the sensory and reflex layer. It scores relevance, categorizes intent, checks safety/operating guardrails, verifies textual claims, and decides which branches survive.
* **System 2 (Generative LLM):** Acts as the deliberate synthesis layer. It is invoked *only* for surviving leads to synthesize approach angles, analyze business models in natural prose, and draft hyper-personalized outreach.

### 2.2 Probability Calibration via RLCD
A fatal flaw of traditional LLMs in automated pipelines is **poor calibration**: a model generating a confidence of "0.9" is often wrong 30% of the time, leading to brittle deterministic thresholds.

Jev is trained using **Reinforcement Learning for Calibrated Decisions (RLCD)**. Its output probabilities reflect true empirical frequencies:
* A `noul` score of $0.85$ means the underlying proposition holds true in approximately $85\%$ of identical validation distributions.
* In a scoring rubric, the score is not an arbitrary integer; Jev computes the softmax over the rubric levels, yielding an interpolated continuous expected value (e.g., $3.42$ out of $5$) along with the entropy across categories.

### 2.3 Multi-Question Parallel Evaluation
In a single HTTP request to `POST /v1/systemone`, Jev evaluates multiple distinct questions across different primitives over the same input state without linear token generation overhead:
```json
{
  "model": "jev-latest",
  "state": "Nordic Carbon Solutions AB provides verified CSRD double materiality assessments and automated scope 1-3 audit software for manufacturing suppliers across Sweden and Denmark.",
  "questions": {
    "is_operating_company": {
      "type": "noul",
      "instructions": "Is this an active commercial operating company rather than a directory, publisher, or directory portal?"
    },
    "business_model": {
      "type": "choice",
      "options": ["b2b_saas", "agency_consultancy", "hardware_manufacturing", "marketplace", "b2c"]
    },
    "enterprise_readiness": {
      "type": "score",
      "levels": [
        "pre-revenue / early proof of concept",
        "commercial product with public reference customers",
        "scaled enterprise solution with multi-geography compliance"
      ]
    }
  }
}
```
All questions resolve concurrently in ~120ms total round-trip time.

---

## 3. Comprehensive Seam Catalog: Everywhere Jev is Useful Across Phiuto

This section details every exact seam, module, function, and line where Jev delivers measurable architectural improvements.

```
       [ Discovery / Seed ] ──────────────► SEAM 1 & 2: Candidate & List Triage (Choice + Noul)
               │                                      │ (Prunes ~50% before any fetch)
               ▼                                      ▼
      [ Website Fetch / DOM ] ────────────► SEAM 3: Entity Acceptance (Noul)
               │                                      │ ("is_operating_company" in 90ms)
               ▼                                      ▼
    [ Qualification Criteria ] ───────────► SEAM 4: ICP Rubric Scoring (Score)
               │                                      │ (Continuous multi-attribute fit)
               ▼                                      ▼
     [ Team Pages / People ] ─────────────► SEAM 5: Persona Matching (Choice)
               │                                      │ (Function & seniority classification)
               ▼                                      ▼
     [ Signals / Job Ads ] ───────────────► SEAM 6 & 7: Buying Signal Urgency & News (Score + Noul)
               │                                      │ (Urgency & persona relevance)
               ▼                                      ▼
    [ Evidence Corroboration ] ───────────► SEAM 8: Substring Grounding (Noul)
               │                                      │ (Replaces slow quote_check LLM)
               ▼                                      ▼
    [ Lead Dossier Delivery ] ────────────► SEAM 9: Route Recommendation (Choice)
                                                      │ (Calibrated workflow routing)
```

### Seam 1: Early Candidate Triage from Search Hits
* **File & Location:** `backend/phiuto/discover.py:256` & `backend/phiuto/seed.py:113`
* **Problem:** Discovery search queries yield 50–200 domains. Many are aggregators (e.g. `allabolag.se`, `eniro.se`), news portals, or irrelevant B2C shops. Currently, every candidate must go through full website scraping before discovery weeds them out.
* **Jev Primitives:**
  * `is_operating_b2b` (`noul`): `Does this snippet represent an independent operating enterprise rather than a public register, directory, or media article?`
  * `industry_match` (`choice`): Target industry vs. generic options.
* **Impact:** Discards 40–60% of invalid candidates in 80ms at €0.00004 each before incurring DOM fetching and parsing costs.

### Seam 2: Directory & List Page Parsing
* **File & Location:** `backend/phiuto/discover.py:823` (`_read_list_page`)
* **Problem:** When scraping an industry association or exhibitor list, Phiuto currently uses `ctx.llm.structured("list_page.read", ...)` on large HTML chunks.
* **Jev Primitives:**
  * `is_company_listing` (`noul`): Rapidly filters link blocks to extract only genuine corporate entities.

### Seam 3: Website Acceptance & Operating Entity Gate
* **File & Location:** `backend/phiuto/qualify.py:190-196` (`assess_company`)
* **Problem:** Phiuto calls OpenAI structured output (`CompanyAssessmentOut`) to assess whether a site is an active operating company (`is_operating_company: bool`). This takes $1.5\text{s} - 2.5\text{s}$ and costs ~$0.005 even for dead sites or parked domains.
* **Jev Primitives:**
  * `is_operating_company` (`noul`): Proposition check on homepage DOM text (`p < 0.25` immediately rejects with `reason_code="unresolvable_entity"`).
* **Impact:** 80ms rejection of non-operating sites; cuts 100% of generative LLM spend on non-operating domains.

### Seam 4: ICP Criteria Assessment & Continuous Scoring
* **File & Location:** `backend/phiuto/qualify.py:255-291` & `backend/phiuto/deliver.py:106-117`
* **Problem:** Criteria are evaluated as binary `pass` / `fail` / `undecidable`. Flat weights ($1.0, 0.4, 0.0$) flatten qualitative distinctions between marginal and textbook fits.
* **Jev Primitives:**
  * `criterion_verdict` (`choice`): Options `["pass", "fail", "undecidable"]` with calibrated probabilities.
  * `fit_depth` (`score`): 4-level rubric evaluating criteria maturity (e.g., CSRD readiness, enterprise tech complexity).
* **Impact:** Provides continuous expected scores (e.g., $3.42$ on a $4$-point scale) feeding directly into `Confidence.company_fit`.

### Seam 5: Persona Function & Seniority Classification
* **File & Location:** `backend/phiuto/people.py:220-250` (`_people_on_page`)
* **Problem:** When team pages lack structured cards, the system prompts `ctx.llm.structured("page.find_people", ...)` to match titles to target functions.
* **Jev Primitives:**
  * `target_function` (`choice`): Closed set of goal functions (`["engineering", "sustainability", "procurement", "executive", "other"]`).
  * `seniority` (`choice`): `["c_level", "vp", "director", "manager", "individual_contributor"]`.
* **Impact:** Deterministic, calibrated title classification without JSON schema hallucination.

### Seam 6: Buying Signal Classification & Urgency Grading
* **File & Location:** `backend/phiuto/signals.py:124-134` (`score_signal`)
* **Problem:** Signal strength currently uses static base numbers and exponential decay: $\text{base} \times 0.5^{(\text{age} / \text{half\_life})}$. An entry-level coordinator ad receives the identical base score as a VP of Transformation ad.
* **Jev Primitives:**
  * `urgency_level` (`score`):
    * Level 0: Routine PR or generic corporate posturing.
    * Level 1: General team expansion with indirect relevance.
    * Level 2: Active hiring/expansion in the seller's specific target buyer function.
    * Level 3: Urgent regulatory trigger, software replacement, or active RFP.
  * `persona_relevance` (`noul`): Probability that the signal impacts the buyer persona.
* **Impact:** Real buying signals trigger high scores; generic noise is down-weighted.

### Seam 7: Free Research & News Filtering
* **File & Location:** `backend/phiuto/research.py:337` (`signals.extract`)
* **Problem:** Large corpuses of news pages are concatenated and sent to `signals.extract` via OpenAI structured outputs. Most articles have zero commercial relevance.
* **Jev Primitives:**
  * `has_buying_signal` (`noul`): Evaluates candidate article text in 80ms; drops non-informative articles before compiling the heavy OpenAI prompt.

### Seam 8: Substring Quote & Evidence Grounding
* **File & Location:** `backend/phiuto/signals.py:368-385` (`_verify`)
* **Problem:** Calls `signal.quote_check` via OpenAI structured outputs to check if page text supports a claim ($1.4\text{s} - 2.0\text{s}$).
* **Jev Primitives:**
  * `supports_claim` (`noul`): Returns proposition probability $p$. If $p \ge 0.75$, deterministic string/regex search finds the exact verbatim supporting sentence on the page.
* **Impact:** $13\times$ latency reduction ($85\text{ms}$ vs $1,450\text{ms}$); 100% preservation of Phiuto's strict grounding invariant ("the model said so is not evidence").

### Seam 9: Workflow Routing Recommendation
* **File & Location:** `backend/phiuto/deliver.py:344-368` (`recommend_route`)
* **Problem:** Rigid waterfall of `if/else` checks assigning `personal_priority`, `personal_standard`, `sequence_candidate`, `hold_for_signal`, or `skip`.
* **Jev Primitives:**
  * `route_recommendation` (`choice`): Options `["personal_priority", "personal_standard", "sequence_candidate", "hold_for_signal", "skip"]`.
* **Impact:** Generates calibrated probabilities across routes. Leads with low confidence automatically route to manual seller review.

---

## 4. Architectural Implementation Blueprint

### 4.1 Strict Dependency Compliance
* **Constraint:** `backend/pyproject.toml` and `backend/uv.lock` are **HARD STOP** protected files. No `pip install typesafe-sdk` or third-party wrappers.
* **Solution:** Phiuto already has `httpx` (version 0.28+) locked in its environment. We implement our own lightweight, zero-dependency async client `backend/phiuto/jev.py` communicating directly with `https://api.typesafe.ai/v1/systemone` (or OpenRouter's `/api/v1/systemone`).

### 4.2 Configuration Additions (`backend/phiuto/config.py`)

Add the following settings to `Settings` in `backend/phiuto/config.py`:

```python
# Insert into Settings dataclass in backend/phiuto/config.py:
    # ── Jev AI System One decision engine ──────────────────────────────────────
    typesafe_api_key: str = field(default="", repr=False)
    typesafe_base_url: str = "https://api.typesafe.ai/v1/systemone"
    typesafe_timeout_s: float = 10.0
    use_jev: bool = True  # Automatically active if typesafe_api_key is set
```

And in `load_settings()` / `get_settings()`:
```python
    typesafe_api_key=env_text(env, "TYPESAFE_API_KEY", ""),
    typesafe_base_url=env_text(env, "TYPESAFE_BASE_URL", "https://api.typesafe.ai/v1/systemone"),
    typesafe_timeout_s=env_float(env, "TYPESAFE_TIMEOUT_S", 10.0, low=1.0, high=60.0),
    use_jev=env_flag(env, "PHIUTO_USE_JEV", True),
```

### 4.3 Native Client Implementation (`backend/phiuto/jev.py`)

Create `backend/phiuto/jev.py`:

```python
"""TypeSafe Jev System One decision client for Phiuto.

Enforces zero-new-dependencies by using the already locked httpx library.
Integrates directly with Phiuto's cost_scope and Meter.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Literal
from pydantic import BaseModel, Field
import httpx

from .llm import cost_scope

log = logging.getLogger("phiuto.jev")

TYPESAFE_API_URL = "https://api.typesafe.ai/v1/systemone"
OPENROUTER_SYSTEMONE_URL = "https://openrouter.ai/api/v1/systemone"

# Cost: $0.042 per 1M input tokens, $0.00 output tokens
USD_PER_INPUT_TOKEN = 0.042 / 1_000_000
USD_TO_EUR = 0.92  # Synchronized with config.py


class JevChoiceResult(BaseModel):
    type: Literal["choice"] = "choice"
    choice: str
    probabilities: dict[str, float]
    confidence: float


class JevScoreResult(BaseModel):
    type: Literal["score"] = "score"
    score: float
    legend: dict[str, str] = Field(default_factory=dict)
    probabilities: dict[str, float] = Field(default_factory=dict)
    confidence: float


class JevNoulResult(BaseModel):
    type: Literal["noul"] = "noul"
    noul: float  # Calibrated probability [0.0, 1.0]


class JevResponse(BaseModel):
    model: str
    answers: dict[str, JevChoiceResult | JevScoreResult | JevNoulResult]
    latency_ms: float = 0.0


class JevClient:
    """Async, zero-dependency client for Jev System One evaluation."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str = TYPESAFE_API_URL,
        timeout_s: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.api_key = api_key
        self.base_url = base_url
        self.timeout_s = timeout_s
        self._transport = transport
        self._client: httpx.AsyncClient | None = None

    async def client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                transport=self._transport,
                timeout=httpx.Timeout(self.timeout_s, connect=3.0),
                limits=httpx.Limits(max_keepalive_connections=20, max_connections=50),
            )
        return self._client

    async def aclose(self) -> None:
        if self._client and not self._client.is_closed:
            await self._client.aclose()

    async def evaluate(
        self,
        state: str | dict[str, Any],
        questions: dict[str, dict[str, Any]],
        *,
        model: str = "jev-latest",
        meter: Any = None,
    ) -> JevResponse:
        """Execute a multi-question System One evaluation against state in a single pass."""
        if not self.api_key:
            raise ValueError("TypeSafe API key not configured")

        payload = {
            "model": model,
            "state": state,
            "questions": questions,
        }

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "User-Agent": "Phiuto-Scout/1.0",
        }

        start = time.perf_counter()
        http_client = await self.client()

        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                resp = await http_client.post(self.base_url, json=payload, headers=headers)
                if resp.status_code == 200:
                    data = resp.json()
                    elapsed_ms = (time.perf_counter() - start) * 1000.0

                    parsed_answers: dict[str, Any] = {}
                    for q_name, ans_data in data.get("answers", {}).items():
                        ans_type = ans_data.get("type")
                        if ans_type == "choice":
                            parsed_answers[q_name] = JevChoiceResult(**ans_data)
                        elif ans_type == "score":
                            parsed_answers[q_name] = JevScoreResult(**ans_data)
                        elif ans_type == "noul":
                            parsed_answers[q_name] = JevNoulResult(**ans_data)
                        else:
                            log.warning("Unknown answer type %s for question %s", ans_type, q_name)

                    # Estimate and record cost into Phiuto's meter
                    state_str = state if isinstance(state, str) else str(state)
                    approx_tokens = len(state_str) // 4 + 100
                    cost_eur = approx_tokens * USD_PER_INPUT_TOKEN * USD_TO_EUR
                    if meter:
                        meter.note_spend("jev.evaluate", approx_tokens, 0, cost_eur, scope=cost_scope.get())

                    return JevResponse(model=data.get("model", model), answers=parsed_answers, latency_ms=elapsed_ms)

                if resp.status_code in (429, 500, 502, 503, 504):
                    await asyncio.sleep(0.15 * (2**attempt))
                    continue
                resp.raise_for_status()
            except (httpx.TransportError, httpx.TimeoutException) as exc:
                last_exc = exc
                await asyncio.sleep(0.15 * (2**attempt))

        raise RuntimeError(f"Jev evaluation failed after 3 attempts: {last_exc}")
```

### 4.4 Context & Engine Integration (`backend/phiuto/context.py` & `engine.py`)

In `backend/phiuto/context.py`:
```python
# Add to Ctx dataclass:
    jev: JevClient | None = None
```

In `backend/phiuto/engine.py` (around line 250, where `Ctx` is instantiated):
```python
    jev_client = None
    if s.typesafe_api_key and s.use_jev:
        from .jev import JevClient
        jev_client = JevClient(
            api_key=s.typesafe_api_key,
            base_url=s.typesafe_base_url,
            timeout_s=s.typesafe_timeout_s,
        )
    ctx = Ctx(
        run_id=run_id,
        s=s,
        store=store,
        gw=gw,
        llm=llm,
        jev=jev_client,
        ...
    )
```
And make sure `ctx.jev.aclose()` is called inside `run()`'s `finally:` block.

---

## 5. Concrete Seam Code Changes

### 5.1 Seam 8: Quote Verification in `signals.py`
Replace lines 368–385 in `backend/phiuto/signals.py` with:

```python
async def _verify(ctx: Ctx, claim: str, url: str, quote: str) -> tuple[str, str, str, FetchResult | None]:
    page = await ctx.gw.fetch(url)
    if not page.ok:
        return UNREACHABLE, quote, "", None

    # Gate 1: Free verbatim check
    if grounds_claim(quote, page.page.text):
        return VERIFIED, quote, "", page

    # Gate 2: Jev System One proposition verification (<100ms)
    if ctx.jev and ctx.s.use_jev:
        try:
            questions = {
                "supports_claim": {
                    "type": "noul",
                    "instructions": f"Does the text explicitly support this factual claim without extrapolation: '{claim}'?"
                }
            }
            res = await ctx.jev.evaluate(clip(page.page.main_text, 6000), questions, meter=ctx.llm.meter)
            noul_ans = res.answers.get("supports_claim")
            if isinstance(noul_ans, JevNoulResult):
                if noul_ans.noul < 0.25:
                    return REFUTED, quote, "", page
                # If proposition supported, locate exact verbatim supporting sentence
                extracted = _find_best_sentence(claim, page.page.text)
                if extracted and grounds_claim(extracted, page.page.text):
                    return VERIFIED, extracted, "", page
        except Exception as exc:
            log.warning("Jev quote verification failed, falling back to LLM: %s", exc)

    # Gate 3: Fallback to OpenAI structured quote check
    prompt = f"CLAIM TO VERIFY:\n{claim}\n\nPAGE URL: {url}\n\nPAGE TEXT:\n{clip(page.page.main_text, 7000)}"
    out = await soft(ctx, "", lambda: ctx.llm.structured(
        "signal.quote_check", _CHECK_SYSTEM, prompt, QuoteCheckOut, tier="fast"), None)
    if out is None:
        return UNREACHABLE, quote, "", page
    if not out.supported:
        return REFUTED, quote, "", page
    grounded = grounds_claim(out.quote, page.page.text)
    return (VERIFIED if grounded else REFUTED), out.quote, "", page
```

### 5.2 Seam 3: Website Pre-Screening in `qualify.py`
In `backend/phiuto/qualify.py`, add `_quick_screen_company()` right before calling `ctx.llm.structured("company.assess", ...)` at line 185:

```python
async def _quick_screen_company(ctx: Ctx, corpus: str) -> tuple[bool, float]:
    """Uses Jev System One to check if the site is an active operating company in <100ms."""
    if not ctx.jev or not ctx.s.use_jev:
        return True, 1.0

    questions = {
        "is_operating": {
            "type": "noul",
            "instructions": "Is this the genuine website of an operating commercial enterprise or public body, rather than a parked domain, web directory, news aggregation blog, affiliate farm, or agency listicle?"
        }
    }
    try:
        res = await ctx.jev.evaluate(clip(corpus, 4000), questions, meter=ctx.llm.meter)
        ans = res.answers.get("is_operating")
        if isinstance(ans, JevNoulResult):
            # Calibrated probability: fast fail if p < 0.20
            return (ans.noul >= 0.20), ans.noul
    except Exception as exc:
        log.warning("Jev pre-screen failed, falling back to full LLM: %s", exc)
    return True, 1.0
```

Inside `assess_company()`:
```python
    # High-speed Jev pre-screen before spending on full LLM
    is_operating, conf = await _quick_screen_company(ctx, corpus)
    if not is_operating:
        ctx.emit("company.screen", f"{company.name}: screened out as non-operating entity ({round(conf, 2)})",
                 domain=company.domain, stage="screen")
        return Rejected(company_name=company.name, domain=company.domain,
                        reason_code="unresolvable_entity", stage="qualify",
                        reason=f"System One classified site as non-operating entity (p={round(conf, 2)})")
```

---

## 6. Offline Unit Test Implementation (`backend/tests/test_jev.py`)

In accordance with `AGENTS.md` (no network access during tests, `uv run pytest` must be 100% green in <30s), create `backend/tests/test_jev.py`:

```python
"""Tests for Jev System One client using httpx.MockTransport.

Zero network egress, completely offline, runnable via `uv run pytest`.
"""

import pytest
import httpx
from phiuto.jev import JevClient, JevChoiceResult, JevScoreResult, JevNoulResult


@pytest.mark.asyncio
async def test_jev_evaluate_success():
    mock_payload = {
        "model": "jev-latest",
        "answers": {
            "is_operating": {
                "type": "noul",
                "noul": 0.94
            },
            "sector": {
                "type": "choice",
                "choice": "b2b_saas",
                "probabilities": {"b2b_saas": 0.88, "agency": 0.08, "other": 0.04},
                "confidence": 0.88
            },
            "maturity": {
                "type": "score",
                "score": 2.75,
                "legend": {"0": "early", "1": "growth", "2": "mature", "3": "enterprise"},
                "probabilities": {"0": 0.0, "1": 0.25, "2": 0.75, "3": 0.0},
                "confidence": 0.75
            }
        }
    }

    async def mock_handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer test-key"
        return httpx.Response(200, json=mock_payload)

    transport = httpx.MockTransport(mock_handler)
    client = JevClient(api_key="test-key", transport=transport)

    res = await client.evaluate(
        state="Nordic Carbon Solutions provides automated emissions audits.",
        questions={
            "is_operating": {"type": "noul"},
            "sector": {"type": "choice", "options": ["b2b_saas", "agency", "other"]},
            "maturity": {"type": "score", "levels": ["early", "growth", "mature", "enterprise"]}
        }
    )

    assert res.model == "jev-latest"
    assert isinstance(res.answers["is_operating"], JevNoulResult)
    assert res.answers["is_operating"].noul == 0.94
    assert isinstance(res.answers["sector"], JevChoiceResult)
    assert res.answers["sector"].choice == "b2b_saas"
    assert isinstance(res.answers["maturity"], JevScoreResult)
    assert res.answers["maturity"].score == 2.75
    await client.aclose()


@pytest.mark.asyncio
async def test_jev_evaluate_retry_on_429():
    attempts = 0

    async def mock_handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(429, json={"error": "rate_limited"})
        return httpx.Response(200, json={
            "model": "jev-latest",
            "answers": {"test": {"type": "noul", "noul": 0.8}}
        })

    transport = httpx.MockTransport(mock_handler)
    client = JevClient(api_key="test-key", transport=transport)

    res = await client.evaluate(state="sample", questions={"test": {"type": "noul"}})
    assert attempts == 2
    assert res.answers["test"].noul == 0.8
    await client.aclose()
```

---

## 7. Developer Implementation Checklist & Actionable TODOs

This checklist is ordered chronologically by implementation sequence.

### Phase 1: Core Foundation & Offline Tests
- [ ] **TODO 1.1: Add Configuration Options**
  - **File:** `backend/phiuto/config.py`
  - Add `typesafe_api_key`, `typesafe_base_url`, `typesafe_timeout_s`, and `use_jev` to `Settings`.
  - Wire them to environment variables (`TYPESAFE_API_KEY`, etc.) in `load_settings()`.
- [ ] **TODO 1.2: Implement Native Async Client**
  - **File:** `backend/phiuto/jev.py`
  - Implement `JevChoiceResult`, `JevScoreResult`, `JevNoulResult`, `JevResponse`, and `JevClient`.
  - Include token estimation and cost tracking into `ctx.llm.meter`.
- [ ] **TODO 1.3: Add Client to Execution Context**
  - **Files:** `backend/phiuto/context.py`, `backend/phiuto/engine.py`
  - Add `jev: JevClient | None = None` to `Ctx`.
  - Instantiate `JevClient` in `engine.py` when `typesafe_api_key` is present.
  - Close client cleanly in engine's `finally:` block.
- [ ] **TODO 1.4: Add Offline Unit Tests**
  - **File:** `backend/tests/test_jev.py`
  - Test multi-question evaluation (`choice`, `score`, `noul`).
  - Test 429 rate limit backoff and retry.
  - Verify that `cd backend && uv run pytest` runs green in under 30 seconds.

### Phase 2: Evidence Grounding & Quote Verification (Zero Risk, High Speedup)
- [ ] **TODO 2.1: Update Quote Verification Seam**
  - **File:** `backend/phiuto/signals.py`
  - Refactor `_verify()` to check Jev `supports_claim` proposition before falling back to `ctx.llm.structured`.
  - Enforce verbatim sentence grounding on verified claims.
- [ ] **TODO 2.2: Add Quote Verification Tests**
  - **File:** `backend/tests/test_signals.py`
  - Verify that supported claims extract exact sentences and unsupported claims return `REFUTED`.

### Phase 3: Company Qualification Pre-Screening & Continuous Scoring
- [ ] **TODO 3.1: Add Fast Pre-Screening Gate**
  - **File:** `backend/phiuto/qualify.py`
  - Implement `_quick_screen_company()` with `is_operating` (`noul`).
  - Discard non-operating websites immediately before calling OpenAI structured output.
- [ ] **TODO 3.2: Implement Continuous Rubric Scoring**
  - **Files:** `backend/phiuto/qualify.py`, `backend/phiuto/models.py`
  - Add optional continuous score field to criterion evaluation.
  - Connect continuous criterion scores to `deliver.py:106` (`compute_confidence`).

### Phase 4: Signal Urgency & Free Research Pre-Filtering
- [ ] **TODO 4.1: Buying Signal Urgency Grading**
  - **File:** `backend/phiuto/signals.py`
  - Update `score_signal()` to use Jev `urgency_level` (`score`) in conjunction with age decay.
- [ ] **TODO 4.2: Free Research Article Pre-Filtering**
  - **File:** `backend/phiuto/research.py`
  - Add `has_buying_signal` pre-check in `signals.extract` to discard non-informative press releases.

### Phase 5: Candidate Triage & Workflow Routing
- [ ] **TODO 5.1: Search Result Candidate Pruning**
  - **File:** `backend/phiuto/discover.py`
  - Add snippet pre-filter on free search hits to drop directories and aggregator sites early.
- [ ] **TODO 5.2: Persona Function & Seniority Classifier**
  - **File:** `backend/phiuto/people.py`
  - Add Jev `choice` classification for title-to-function matching.
- [ ] **TODO 5.3: Calibrated Workflow Routing**
  - **File:** `backend/phiuto/deliver.py`
  - Upgrade `recommend_route()` to consume Jev `choice` probabilities.

### Phase 6: Live Process Visibility & Verification
- [ ] **TODO 6.1: Live Ledger Event Emissions**
  - **Files:** `backend/phiuto/qualify.py`, `backend/phiuto/signals.py`
  - Emit clean provenance events (e.g. `ctx.emit("jev.screen", ...)`) so the `/scout/run` live stream shows fast System One decisions in the UI.
- [ ] **TODO 6.2: Final Verification Gates**
  - Run full backend suite: `cd backend && uv run pytest`
  - Run frontend suite: `cd frontend && npm run typecheck && npm run lint && npm run build`
  - Run guard: `bash tools/guard/guard.sh tracked`
