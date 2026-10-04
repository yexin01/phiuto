# Next-Generation Lead Intelligence & System One Cognitive Architecture: Technical Iteration Roadmap

**Date:** 2026-10-04  
**Status:** Strategic Iteration Blueprint  
**Authors:** AI Architecture & Core Systems  
**Target Systems:** `backend/phiuto/` & `frontend/src/`  
**Core Technologies:** TypeSafe Jev AI (System One), OpenAI (System Two), Next.js App Router, SQLite WAL, Scrapling  
**Governing Rules:** [`AGENTS.md`](file:///Users/xinye/Documents/GitHub/phiuto/AGENTS.md) (Zero unprompted git commits, frozen dependencies, strict offline test verification)

---

## 1. Executive Strategy: The 2026 B2B Lead Intelligence Landscape

### 1.1 The Collapse of the "AI SDR" and the Rise of Evidence-Bound Engines
Between 2024 and 2026, the B2B outbound market experienced acute fatigue with conventional "AI SDRs" (autonomous LLM bots sending high-volume, generic email sequences based on superficial LinkedIn scraping). Deliverability collapsed, spam filters tightened, and enterprise buyers developed immunity to conversational AI filler ("I saw that your company is growing...").

The market in 2026 demands **Evidence-Bound Lead Intelligence**:
1. **Verifiable Proof over Extrapolation:** Every sales angle must cite a public, verifiable fact (e.g. an exact sentence on a careers page, a regulatory filing in Bolagsverket, or an observed DNS MX record).
2. **Velocity over Volume:** Detecting commercial buying triggers (regulatory deadlines, executive turnover, tech stack migration) and routing calibrated action in minutes rather than weeks.
3. **Calibrated Confidence:** Discarding binary "pass/fail" qualification in favor of continuous probability distributions that prevent marginal leads from wasting human sales bandwidth.

### 1.2 Dual-Model Cognition Architecture
Traditional AI architectures rely on monolithic frontier models (GPT-4o, Claude 3.5 Sonnet) for every task—from parsing raw HTML to deciding boolean conditions. This creates unacceptable bottlenecks:
* High Latency: 1,500ms – 4,000ms per decision.
* High Cost: $2.50 – $15.00 per 1M tokens.
* Hallucination Vulnerability: Generative models invent citations when asked to justify verdicts.

Phiuto's **Dual-Model Cognition** solves this by pairing:
* **System One (TypeSafe Jev):** Sub-100ms, sub-cent ($0.042 / 1M tokens) bounded inference executing typed mathematical decisions (`choice`, `score`, `noul`) with calibrated probabilities.
* **System Two (OpenAI Frontier):** Strategic multi-step reasoning, consultative pitch formulation, and complex entity synthesis.

```
                               DUAL-MODEL COGNITION
 ┌────────────────────────────────────────────────────────────────────────────────────────┐
 │                                                                                        │
 │      UNSTRUCTURED WEB DATA (DOM, Registry, News, Careers, DNS)                         │
 │                                   │                                                    │
 │                                   ▼                                                    │
 │          ┌─────────────────────────────────────────────────┐                           │
 │          │   SYSTEM ONE: Jev AI Inference Engine (<100ms)  │                           │
 │          │   • Fast Entity Acceptance (p < 0.15 rejects)   │                           │
 │          │   • Verbatim Grounding Verification (noul)      │                           │
 │          │   • Continuous Urgency Rubric (0.0 to 2.0)      │                           │
 │          │   • Persona Categorical Matching (choice)       │                           │
 │          │   • Speculative Fan-out & Triage                │                           │
 │          └────────────────────────┬────────────────────────┘                           │
 │                                   │ Calibrated State + Confidences                     │
 │                                   ▼                                                    │
 │          ┌─────────────────────────────────────────────────┐                           │
 │          │   SYSTEM TWO: Frontier Generative LLM           │                           │
 │          │   • Evidence-Bound Consultative Briefing        │                           │
 │          │   • Strategic Pain-Point Synthesis              │                           │
 │          │   • Account Objection Modeling                  │                           │
 │          └─────────────────────────────────────────────────┘                           │
 │                                                                                        │
 └────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Four Technical Innovation Horizons

Based on online research into TypeSafe AI's architecture patterns (speculative fan-out, composite multi-question scoring, confidence-gated routing) and emerging enterprise sales workflows, we identify **four breakthrough horizons** for Phiuto.

---

### HORIZON 1: Multi-Hop Corporate Group & Entity Resolution

#### The Problem
In European markets (particularly Sweden, Germany, and the UK), B2B targets frequently operate as complex corporate webs:
- A holding entity (`Acme Holding AB`) holds the corporate registration and financial filings.
- A commercial operating subsidiary (`Acme Cloud Services AB`) employs the team and runs the marketing website (`acmecloud.com`).
- A parent foreign enterprise (`Acme Corp Inc.`, Delaware) owns the IP.
Traditional scrapers confuse these entities, associating legal compliance figures with the wrong website or discarding genuine operating businesses because the website name differs from the official register name.

#### Technical Solution
Implement a multi-hop entity resolution seam in [`backend/phiuto/resolve.py`](file:///Users/xinye/Documents/GitHub/phiuto/backend/phiuto/resolve.py):
1. **Parallel Questioning Payload:** Query Jev with a multi-question evaluation:
   ```json
   {
     "model": "jev-latest",
     "state": "SITE: acmecloud.com\nREGISTER: Acme Holding AB (556123-4567)\nGLEIF: Acme Group Inc",
     "questions": {
       "entity_relationship": {
         "type": "choice",
         "options": ["direct_operating_entity", "subsidiary_of_register", "unrelated_entity", "brand_name_of_register"]
       },
       "commercial_active": {
         "type": "noul",
         "instructions": "Is the website actively marketing commercial services under this brand?"
       }
     }
   }
   ```
2. **Deterministic Anchor:** If Jev indicates `subsidiary_of_register` ($p \ge 0.70$), link the official registry headcount and financial health to the operating domain while preserving the marketing brand.

---

### HORIZON 2: Regulatory & Technographic Trigger Radar

#### The Problem
Timing is the single greatest determinant of sales conversion. However, legacy B2B databases only track lagging indicators (funding announcements or self-reported headcount changes). The highest-converting European triggers in 2026 are **regulatory compliance deadlines** (e.g., EU Corporate Sustainability Due Diligence Directive, CSRD, NIS2, DORA) and **technographic displacement** (e.g., migrating away from legacy ERPs or compromised vendors).

#### Technical Solution
Implement a continuous trigger radar in [`backend/phiuto/signals.py`](file:///Users/xinye/Documents/GitHub/phiuto/backend/phiuto/signals.py):

1. **Regulatory Mandate Scoring (Jev Continuous Rubric):**
   ```python
   REGULATORY_RUBRIC = [
       "No observed mention or regulatory exposure",
       "Passive awareness: generic policy page or standard disclaimer",
       "Active compliance implementation: recruiting compliance officers, RFP for audit tools",
       "Immediate regulatory urgency: explicit impending deadline mandate stated on public record",
   ]
   ```
2. **Technographic Migration & Displacement Detection:**
   - Scan careers pages and DNS records for legacy systems vs modern stacks.
   - Use Jev proposition checks:
     `Does this job ad explicitly indicate migration away from or replacement of [Competitor/Legacy Tool]?`
   - Yields high-intent displacement signals that sellers can immediately weaponize in their consultative angle.

---

### HORIZON 3: Speculative Fan-Out & Composite Single-Pass Evaluation

#### The Problem
Currently, Phiuto evaluates different aspects of a company across sequential stages:
`qualify.py` (operating company) $\to$ `people.py` (persona matching) $\to$ `signals.py` (urgency scoring).
Each stage incurs its own HTTP round-trip latency to the inference provider, creating cumulative wall-clock delays.

#### Technical Solution: Composite Single-Pass Evaluation
TypeSafe Jev's architecture supports evaluating an arbitrary dictionary of heterogenous questions (`noul`, `choice`, `score`) simultaneously against a single shared state in **one single forward pass (~100ms total)**.

```python
async def composite_company_evaluation(
    ctx: Ctx,
    home_page: Page,
    goal: GoalSpec,
) -> CompositeEvaluationResult:
    """Evaluate operating status, target industry, company maturity, and primary buying center in one pass."""
    questions = {
        "is_operating": {
            "type": "noul",
            "instructions": "Is this entity an active operating commercial business?"
        },
        "industry_vertical": {
            "type": "choice",
            "options": ["saas_software", "manufacturing_industrial", "professional_services", "retail_ecommerce", "other"]
        },
        "enterprise_maturity": {
            "type": "score",
            "levels": [
                "Early startup / pre-commercial",
                "Mid-market operating firm with public references",
                "Enterprise / multinational organization"
            ]
        },
        "buying_center_priority": {
            "type": "choice",
            "options": [r.function for r in goal.persona] + ["other"]
        }
    }
    
    resp = await ctx.jev.evaluate(clip(home_page.main_text, 6000), questions, meter=ctx.llm.meter)
    return CompositeEvaluationResult.from_jev(resp)
```
* **Performance Gain:** Replaces 3 sequential network hops ($3 \times 120\text{ms} = 360\text{ms}$) with a single 95ms call, reducing total company assessment time by over 70%.

---

### HORIZON 4: Real-time Live Lead Cockpit & Decision Telemetry

#### The Problem
Sales executives using Phiuto's frontend (`/scout` or `/internal/lead-engine-demo`) currently wait for the entire multi-stage crawl to complete before viewing lead cards. They lack real-time visibility into the autonomous decision tree.

#### Technical Solution
1. **Server-Sent Events (SSE) Stream Integration:**
   - In [`backend/phiuto/api/streams.py`](file:///Users/xinye/Documents/GitHub/phiuto/backend/phiuto/api/streams.py), emit live `system_one.decision` events as they occur in memory.
2. **Next.js Real-time Confidence Gauges:**
   - In [`frontend/src/app/internal/lead-engine-demo/`](file:///Users/xinye/Documents/GitHub/phiuto/frontend/src/app/internal/lead-engine-demo/):
     - Render live sub-second telemetry badges:
       - `Fast-Screened: 84ms (Operating p = 0.96)`
       - `Signal Verified: 78ms (CSRD Urgent p = 0.91)`
       - `Route Calibrated: personal_priority (Confidence: 0.88)`
3. **Interactive Human-in-the-Loop Override:**
   - Provide an optional review slider for sales leaders to adjust probability thresholds ($0.65 \leftrightarrow 0.85$) dynamically, re-routing sequence candidates in real time.

---

## 3. Phased Iteration Roadmap

```
  ┌────────────────────────────────────────────────────────────────────────────────────────┐
  │ 2026 Q4 ROADMAP: NEXT-GENERATION LEAD INTELLIGENCE ITERATION                           │
  ├────────────────────────────────────────────────────────────────────────────────────────┤
  │                                                                                        │
  │  PHASE A: Grounding & Pipeline Hardening (Current Sprint)                             │
  │  • Criteria Evidence Grounding Recovery (qualify.py:302)                              │
  │  • Search Candidate Snippet Triage (discover.py:765)                                   │
  │  • Pitch Voice & Quality Auditing (deliver.py:672)                                     │
  │  • CLI Diagnostics Tool (phiuto test-jev)                                              │
  │  • Real-time Telemetry Ledger Events (context.py)                                      │
  │                                                                                        │
  │  PHASE B: Composite Single-Pass Inference & Latency Optimization                       │
  │  • Multi-question state payloads in qualify.py and signals.py                         │
  │  • Concurrency pooling with backpressure control                                      │
  │  • In-memory semantic cache for repeated domains                                       │
  │                                                                                        │
  │  PHASE C: Regulatory Radar & Competitor Displacement Triggers                          │
  │  • CSRD, NIS2, DORA compliance trigger scoring                                         │
  │  • Technographic displacement detection on careers pages                              │
  │  • European official register cross-referencing (Bolagsverket + GLEIF)                 │
  │                                                                                        │
  │  PHASE D: Live Lead Cockpit & Interactive Scout UX                                     │
  │  • SSE live stream subscriber in frontend lead demo                                    │
  │  • Real-time confidence dials & sub-100ms decision visualization                       │
  │  • Human-in-the-loop threshold calibration slider                                     │
  │                                                                                        │
  └────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 4. Verification & Defense-in-Depth Protocols

All iterations must strictly enforce:
1. **Zero-Egress Offline Testing:** Every new capability in `backend/phiuto/` must be accompanied by comprehensive offline tests in `backend/tests/` using `httpx.MockTransport`.
2. **Single-Sheet Evidence Guard:** No signal or claim is marked verified without exact character-level grounding in raw page HTML (`grounds_claim`).
3. **Budget Scope Isolation:** Every System One request must pass through `Meter.note_spend()` scoped by the active `cost_scope`.
4. **Supply-Chain Integrity:** No dependencies may be added to `pyproject.toml` or `package.json`; all changes must pass `bash tools/guard/guard.sh tracked`.
