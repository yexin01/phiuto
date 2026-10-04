# NEXT-GEN PRODUCT & ENGINEERING SPECIFICATION
## CONTINUOUS SIGNAL WATCHERS, BI-DIRECTIONAL CRM WRITEBACK & NORDIC ENTERPRISE INTELLIGENCE

**Document Status:** Final Technical Implementation Specification & AI Dev Handoff Plan  
**Target Delivery:** Q4 2026 – Q1 2027  
**Target Systems:** `frontend/src/app/scout/`, `frontend/src/app/internal/lead-engine-demo/`, `backend/phiuto/`  
**Security Classification:** Strict Public Provenance / Zero Phantom PII / GDPR Legitimate Interest Compliant  
**Dependency Policy:** Strict Zero New Dependencies (Frontend frozen package.json & Backend locked pyproject.toml)

---

## Table of Contents
1. [Core Architectural Invariants & Engineering Standards](#1-core-architectural-invariants--engineering-standards)
2. [High-Level Hexagonal Architecture](#2-high-level-hexagonal-architecture)
3. [Pillar 1: Autonomous Continuous Signal Watchers (The Living Scout)](#3-pillar-1-autonomous-continuous-signal-watchers-the-living-scout)
4. [Pillar 2: Real-Time Webhook Engine & Bi-Directional CRM Writeback](#4-pillar-2-real-time-webhook-engine--bi-directional-crm-writeback)
5. [Pillar 3: Enterprise Group Hierarchy & UBO Mapping (Koncernstruktur)](#5-pillar-3-enterprise-group-hierarchy--ubo-mapping-koncernstruktur)
6. [Pillar 4: European CSRD Scope 3 & Green Telemetry Compliance Lens](#6-pillar-4-european-csrd-scope-3--green-telemetry-compliance-lens)
7. [Data Contracts, TypeScript Types & Schemas](#7-data-contracts-typescript-types--schemas)
8. [Comprehensive Testing & Chaos Engineering Plan](#8-comprehensive-testing--chaos-engineering-plan)
9. [Step-by-Step AI Dev Execution Checklist & Milestones](#9-step-by-step-ai-dev-execution-checklist--milestones)

---

## 1. Core Architectural Invariants & Engineering Standards

Every developer, human or autonomous AI agent, implementing code described in this specification must adhere to the non-negotiable engineering laws of this repository:

1. **Frozen Dependency Set:**
   - **Frontend:** Absolutely zero new npm packages. No Axios, no Lodash, no Zod, no Tailwind, no Radix, no React Query. Everything is built with modern ES2024+, native `fetch`, native `crypto.subtle`, plain CSS variables from [`frontend/src/lib/tokens.ts`](file:///Users/xinye/Documents/GitHub/phiuto/frontend/src/lib/tokens.ts), and React 19 built-ins (`useId`, `useMemo`, `useState`, `useRef`).
   - **Backend:** `uv sync --no-build` only. Strictly work within existing packages in `backend/pyproject.toml`.
2. **Clean Hexagonal Architecture (Ports & Adapters):**
   - Business logic (signal decay, ROI quantification, buying committee mapping, graph cycle detection) must be **pure, deterministic, and isolated** from React DOM rendering, HTTP I/O, and database drivers.
   - All pure logic modules must be runnable in both Node.js (for CLI tools/tests) and browser environments.
3. **Immutability & Exhaustive Type Safety:**
   - All TypeScript interfaces must utilize `readonly` modifier on properties and arrays (`readonly T[]`).
   - Zero `any` or loose `as` casting. Exhaustive type checking on discriminated unions using `never` asserting defaults.
4. **Memory Bounding & O(1) Space Guarantees:**
   - Real-time streams and ledgers must utilize bounded ring buffers (e.g., `MAX_LEDGER_ITEMS = 100`, `TICKER_MAX = 60`) to prevent client-side or daemon heap exhaustion over long execution sessions.
5. **Brand & Integrity Law:**
   - Never fabricate real client logos or testimonials ([`PRODUCT.md` line 52/59](file:///Users/xinye/Documents/GitHub/phiuto/PRODUCT.md)). Use established Swedish/Nordic fixtures (`Nordlys Energi AB`, `Hallsta Verkstad AB`, `Östgöta Gjuteri AB`, `Suomi Logistiikka Oy`).
   - The logo remains the sacred pixel 'gather' glyph on its brand red `#ec3013` tile (`PhiutoMark`).
6. **No Phantom PII & Egress Protection:**
   - No harvesting or storing private phone numbers or personal home data. Everything is grounded in official public records (Bolagsverket, Arbetsförmedlingen, company domains).
   - All backend fetching must traverse the strict DNS-pinning proxy (`backend/phiuto/security/egress.py`) with zero loopback or private subnet leaks.

---

## 2. High-Level Hexagonal Architecture

```mermaid
flowchart TB
    subgraph ExternalSources["External Public Adapters (Driving Ports)"]
        A1["Bolagsverket Registry API & Postings"]
        A2["Arbetsförmedlingen JobStream API"]
        A3["Public HTTP/DNS Header Crawler"]
        A4["User Action: Lead Engine & Scout Run"]
    end

    subgraph CoreDomain["Core Domain Logic (Pure / Zero-Dep)"]
        D1["Signal Urgency Decay Model (Half-Life Math)"]
        D2["Buying Committee & Persona Battlecards"]
        D3["Displacement Wedge & Coexistence Strategy"]
        D4["Corporate Group DAG (Tarjan Cycle Detection)"]
        D5["CSRD Scope 3 Regulatory Evaluator"]
        D6["Deterministic ROI & Telemetry Impact"]
    end

    subgraph InfrastructureAdapters["Infrastructure & Output Adapters (Driven Ports)"]
        O1["Watchlist SQLite Ledger (WAL Mode)"]
        O2["HMAC-SHA256 Webhook Dispatcher"]
        O3["Attio Relational Attributes Client"]
        O4["HubSpot Timeline Events Client"]
        O5["Salesforce Platform Event Client"]
        O6["RFC 4180 / Markdown Export Formatter"]
    end

    ExternalSources --> CoreDomain
    CoreDomain --> InfrastructureAdapters
```

---

## 3. Pillar 1: Autonomous Continuous Signal Watchers (The Living Scout)

### A. Architectural Problem
Traditional sales intelligence executes static, point-in-time web crawls. In reality, enterprise B2B sales opportunities open when **high-intent triggers occur in the wild**:
- A company files an annual report (*årsredovisning*) showing a 35% turnover increase.
- A Swedish tech firm lists 3 open roles for "Staff Site Reliability Engineer" or "Platform Lead" on Arbetsförmedlingen.
- An enterprise updates its public HTTP headers or DNS records, signaling a migration from Datadog to Prometheus/OpenTelemetry.

### B. Technical Design
1. **Persistent Watchlist Ledger (`WatchlistStore`):**
   - SQLite backed store using Write-Ahead Logging (`PRAGMA journal_mode=WAL;`), strict foreign keys, and indexed lookups.
   - Schema:
     ```sql
     CREATE TABLE IF NOT EXISTS watchlist_accounts (
         org_nr TEXT PRIMARY KEY,
         company_name TEXT NOT NULL,
         domain TEXT NOT NULL,
         check_cadence TEXT NOT NULL CHECK(check_cadence IN ('daily', 'weekly')),
         added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
         last_evaluated_at TIMESTAMP,
         current_urgency_score REAL NOT NULL,
         decay_status TEXT NOT NULL CHECK(decay_status IN ('fresh', 'active', 'cooling')),
         content_hash TEXT
     );

     CREATE TABLE IF NOT EXISTS signal_ledger (
         id TEXT PRIMARY KEY,
         org_nr TEXT NOT NULL REFERENCES watchlist_accounts(org_nr) ON DELETE CASCADE,
         source TEXT NOT NULL CHECK(source IN ('bolagsverket', 'platsbanken', 'technographic', 'web_notice')),
         timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
         title TEXT NOT NULL,
         previous_value TEXT,
         new_value TEXT NOT NULL,
         verbatim_quote TEXT NOT NULL,
         source_url TEXT NOT NULL,
         hash TEXT NOT NULL
     );
     CREATE INDEX IF NOT EXISTS idx_signal_ledger_org ON signal_ledger(org_nr, timestamp DESC);
     ```

2. **Polite Diffing & Content Hashing:**
   - Every fetch passes through a deterministic content normalizer: strips dynamic session tokens, computes `SHA-256(cleanedContent)`.
   - If `new_hash === stored_hash`, the signal evaluator exits in $O(1)$ without firing LLM token calls.

3. **Signal Confluence & Urgency Escalation:**
   - The engine monitors for **multi-signal confluence**:
     $$\text{Confluence Score} = S_{\text{financial}} \times 0.35 + S_{\text{hiring}} \times 0.40 + S_{\text{tech}} \times 0.25$$
   - When the Confluence Score crosses $0.75$, an account transitions from `cooling` to `fresh`, automatically notifying the sales team and triggering the Pillar 2 Webhook Dispatcher.

---

## 4. Pillar 2: Real-Time Webhook Engine & Bi-Directional CRM Writeback

### A. Architectural Problem
Sales teams refuse to work out of detached CSV spreadsheets. If intelligence does not appear inside their CRM (Attio, HubSpot, Salesforce) at the moment a signal heats up, the lead decays and the deal is lost.

### B. Technical Design
1. **Cryptographic HMAC-SHA256 Signing:**
   - Every outbound webhook request carries a cryptographic signature header to prove authenticity and protect against spoofing:
     $$\text{Signature} = \text{HMAC-SHA256}(\text{secret}, \text{timestamp} + "." + \text{payloadJson})$$
   - Request Headers:
     ```http
     POST /webhook/phiuto HTTP/1.1
     Host: crm-bridge.client.com
     Content-Type: application/json; charset=utf-8
     X-Phiuto-Signature-256: t=1728000000,v1=9b1c7a4...
     Idempotency-Key: lead_hallsta_verkstad_1728000000
     User-Agent: Phiuto-Egress-Dispatcher/1.0
     ```
   - Anti-Replay Window: Receivers reject any timestamp $|t_{\text{current}} - t_{\text{header}}| > 300\text{ seconds}$ (5 minutes).

2. **Deterministic Idempotency Key Standard:**
   - Formatted per RFC 7240 / IETF Idempotency draft:
     `Idempotency-Key: ${lead.registryOrgNr}_${lead.timingWindow.triggerMilestoneHash}`
   - Guarantees downstream CRMs never create duplicate accounts or spam SDR timelines with repeat tasks.

3. **Fault-Tolerant Exponential Jitter Backoff & DLQ:**
   - Retry delays calculated via Full Jitter:
     $$t_{\text{sleep}} = \text{random}(0, \min(t_{\max}, t_{\text{base}} \times 2^{\text{attempt}}))$$
     where $t_{\text{base}} = 2\text{s}$, $t_{\max} = 60\text{s}$, max attempts $= 5$.
   - Terminal failures are persisted to the local `dead_letter_queue` table with verbatim response headers and error messages for one-click manual retry.

4. **Target CRM Adapters (Ports):**
   - **Attio Adapter:** Maps to Attio Objects v2 API (`/v2/objects/companies/records`), setting attributes: `ai_fit_score`, `buying_committee_champion`, `displacement_wedge`, `urgency_decay`.
   - **HubSpot Adapter:** Uses HubSpot CRM v3 API (`/crm/v3/objects/companies`), writing engagement timeline notes containing full verbatim registry quotes and stakeholder objections.
   - **Generic Webhook Dispatcher:** For Make.com, Zapier, Slack incoming webhooks, or custom internal microservices.

---

## 5. Pillar 3: Enterprise Group Hierarchy & UBO Mapping (*Koncernstruktur*)

### A. Architectural Problem
In the Nordics, selling to an operating subsidiary (*Dotterbolag*) without understanding its corporate parent (*Moderbolag*) causes 80% of deals to stall in centralized procurement. For example, targeting an engineering plant in Västerås is futile if the IT budget is held by a holding company in Stockholm.

### B. Technical Design
1. **Directed Acyclic Graph (DAG) Representation:**
   - Models the official corporate relationship tree:
     ```
     [Parent: Nordlys Nordic Group AB (556000-1111)] (Holding / Central IT Budget)
       ├── [Sub 1: Nordlys Energi AB (556123-4567)] (Operating Grid - Target Lead)
       └── [Sub 2: Nordlys Tech Solutions OY (PRH 2839401)] (Software Subsidiary)
     ```
2. **Cycle Detection (Tarjan / Kahn Algorithm):**
   - In complex European cross-holding structures, circular ownership can exist across joint ventures.
   - The graph builder implements cycle detection to prevent infinite recursion during tree traversals:
     ```typescript
     export function detectCycles(nodes: Map<string, string[]>): boolean {
       const visited = new Set<string>();
       const inStack = new Set<string>();
       for (const node of nodes.keys()) {
         if (hasCycleDFS(node, nodes, visited, inStack)) return true;
       }
       return false;
     }
     ```
3. **Cross-Entity Persona Mapping:**
   - **Economic Buyer:** Automatically bound to the Group CFO / VP Procurement at the *Moderbolag*.
   - **Champion & Technical Evaluator:** Bound to the Head of Engineering / Platform Lead at the *Dotterbolag*.
   - The outbound playbook explicitly instructs the rep: *"Pitch the operational wedge to the plant in Västerås; pitch consolidated telemetry ROI to the holding company in Stockholm."*

---

## 6. Pillar 4: European CSRD Scope 3 & Green Telemetry Compliance Lens

### A. Architectural Problem
EU Directive 2022/2464 (CSRD) mandates that all large EU companies (>250 employees, >€50M turnover, or >€25M total assets) report on value-chain Scope 3 environmental impacts. Procurement teams in the Nordics are now legally obligated to audit software vendors' carbon efficiency.

### B. Technical Design
1. **CSRD Statutory Evaluation Engine:**
   - Evaluates official Bolagsverket annual balance sheets:
     ```typescript
     export function evaluateCsrdApplicability(financials: {
       headcount: number;
       turnoverEur: number;
       balanceSheetAssetsEur: number;
       isListed: boolean;
     }): CsrdClassification {
       const criteriaMet = 
         (financials.headcount >= 250 ? 1 : 0) +
         (financials.turnoverEur >= 50_000_000 ? 1 : 0) +
         (financials.balanceSheetAssetsEur >= 25_000_000 ? 1 : 0);
       
       if (financials.isListed && financials.headcount >= 500) return "Scope_Phase_1_Mandatory";
       if (criteriaMet >= 2) return "Scope_Phase_2_Large_Enterprise";
       if (financials.isListed && financials.headcount >= 10) return "Scope_Phase_3_Listed_SME";
       return "Out_Of_Scope";
     }
     ```
2. **Green Telemetry & Infrastructure Efficiency Scoring:**
   - Detects whether target infrastructure runs in fossil-free Nordic datacenter regions (e.g., AWS Stockholm `eu-north-1`, Google Hamina Finland, Microsoft Gävle Sweden) powered by hydro/wind vs fossil-heavy regions.
   - Computes an **Infrastructure Carbon Efficiency Index** that sales reps use as an unassailable procurement wedge: *"By replacing legacy high-churn APM agents with our unified collector, you reduce edge CPU compute cycles by 64%, satisfying your FY27 Scope 3 IT audit."*

---

## 7. Data Contracts, TypeScript Types & Schemas

All new modules must use these exact immutable data types. Create in `frontend/src/app/internal/lead-engine-demo/types/continuous.ts`:

```typescript
/**
 * continuous.ts - Core types for continuous signals, CRM webhooks,
 * corporate group hierarchies, and CSRD compliance.
 *
 * Strict immutability, zero-dependency, pure TypeScript.
 */

export type SignalSource = "bolagsverket" | "platsbanken" | "technographic" | "web_notice";
export type DecayStatus = "fresh" | "active" | "cooling";
export type CsrdScope = "Scope_Phase_1_Mandatory" | "Scope_Phase_2_Large_Enterprise" | "Scope_Phase_3_Listed_SME" | "Out_Of_Scope";
export type EntityRoleInGroup = "Moderbolag" | "Dotterbolag" | "Intressebolag" | "Standalone";

/** A verified corporate entity in an enterprise ownership tree. */
export interface CorporateGroupNode {
  readonly orgNr: string;
  readonly name: string;
  readonly country: "SE" | "FI" | "DK" | "NO";
  readonly role: EntityRoleInGroup;
  readonly parentOrgNr: string | null;
  readonly ownershipPercent: number | null;
  readonly annualTurnoverEur: number;
  readonly employeeCount: number;
  readonly isCsrdSubject: boolean;
}

/** CSRD & Green Telemetry ESG Assessment. */
export interface CsrdAssessment {
  readonly scope: CsrdScope;
  readonly statutoryFilingDeadline: string | null;
  readonly primaryReportingStandard: "ESRS_E1_Climate" | "Exempt_Small";
  readonly greenHostingRegion: boolean;
  readonly cloudEmissionsWedge: string;
}

/** Webhook Outbound Payload contract. */
export interface WebhookOutboundEvent {
  readonly specVersion: "1.0";
  readonly eventId: string;
  readonly timestamp: string;
  readonly eventType: "lead.qualified" | "lead.signal_escalated" | "lead.disqualified";
  readonly idempotencyKey: string;
  readonly payload: {
    readonly account: {
      readonly orgNr: string;
      readonly companyName: string;
      readonly domain: string;
      readonly fitScore: number;
      readonly decayStatus: DecayStatus;
      readonly groupHierarchy: readonly CorporateGroupNode[];
      readonly csrdAssessment: CsrdAssessment;
    };
    readonly displacement: {
      readonly incumbent: string;
      readonly friction: "low" | "medium" | "high";
      readonly wedge: string;
    };
    readonly buyingCommittee: readonly {
      readonly role: string;
      readonly title: string;
      readonly kpi: string;
      readonly objection: string;
      readonly counterNarrative: string;
    }[];
    readonly citations: readonly {
      readonly claim: string;
      readonly sourceUrl: string;
    }[];
  };
}
```

---

## 8. Comprehensive Testing & Chaos Engineering Plan

To guarantee system stability, the AI dev team must write and execute an automated test runner at [`tools/checks/check-continuous-engine.mjs`](file:///Users/xinye/Documents/GitHub/phiuto/tools/checks/check-continuous-engine.mjs) before merging any phase.

### A. Test Suite Modules
1. **Signal Math & Urgency Half-Life Stress Test:**
   - Fuzz 1,000 dates and confluence combinations.
   - Assert: Confluence score is strictly monotonic; decay status shifts deterministically without jitter.
2. **Corporate Group Graph Cycle Detection & Traversal:**
   - Construct random graphs with 500 nodes including circular parentage (`A -> B -> C -> A`).
   - Assert: Cycle detector identifies circularity in $<5\text{ms}$ and safely breaks infinite recursion without stack overflow.
3. **Webhook HMAC-SHA256 Cryptographic Verification:**
   - Sign 100 test payloads; verify signature matches test vectors generated with standard OpenSSL / Node `crypto`.
   - Assert: Tampered payload body fails validation 100% of the time.
4. **Idempotency & Concurrent Storm Simulation:**
   - Fire 2,000 simultaneous webhook invocations across 50 simulated endpoints.
   - Assert: Dead-letter queue captures 429 and 500 errors gracefully; zero memory leak; memory footprint remains constant ($\Delta < 5\text{MB}$).
5. **CSRD Statutory Boundary Verification:**
   - Test threshold edge cases: (€24,999,999 vs €25,000,001 assets; 249 vs 250 headcount).
   - Assert: Exact boundary compliance per EU Directive 2022/2464.

---

## 9. Step-by-Step AI Dev Execution Checklist & Milestones

The AI development team must execute this specification across **three discrete, verifiable phases**. Every phase must achieve clean gates (`typecheck`, `lint`, `build`, `guard.sh tracked`) before starting the next.

### Phase 1: Continuous Watchlist & Signal Ingestion
- [ ] **Step 1.1:** Create [`frontend/src/app/internal/lead-engine-demo/types/continuous.ts`](file:///Users/xinye/Documents/GitHub/phiuto/frontend/src/app/internal/lead-engine-demo/types/continuous.ts) defining all interfaces.
- [ ] **Step 1.2:** Implement `signalConfluence.ts` containing the pure mathematical confluence and delta hashing engine.
- [ ] **Step 1.3:** Build `WatchlistStore` in TypeScript with local browser `localStorage` fallback and backend SQLite schema.
- [ ] **Step 1.4:** Add **"Add to Continuous Watchlist"** interactive button to [`LeadsPanel.tsx`](file:///Users/xinye/Documents/GitHub/phiuto/frontend/src/app/internal/lead-engine-demo/LeadsPanel.tsx) with live badge feedback.
- [ ] **Verification:** Run `npm run typecheck && npm run lint` $\rightarrow$ must pass with 0 errors.

### Phase 2: Webhook Engine & Bi-Directional CRM Connectors
- [ ] **Step 2.1:** Implement `webhookSigner.ts` utilizing native `crypto.subtle` for zero-dependency HMAC-SHA256 generation.
- [ ] **Step 2.2:** Implement `webhookDispatcher.ts` featuring exponential jitter retry and idempotency key headers.
- [ ] **Step 2.3:** Build [`WebhookSettingsModal.tsx`](file:///Users/xinye/Documents/GitHub/phiuto/frontend/src/app/internal/lead-engine-demo/components/WebhookSettingsModal.tsx) in the Lead Engine Demo allowing the user to configure webhook URLs, test dispatch with live feedback, and view JSON payloads.
- [ ] **Step 2.4:** Implement Attio and HubSpot payload converters mapping leads into their native CRM schemas.
- [ ] **Verification:** Run `node tools/checks/check-lead-intelligence.mjs` $\rightarrow$ must pass 100%.

### Phase 3: Enterprise Hierarchy (*Koncernstruktur*) & CSRD ESG Scoring
- [ ] **Step 3.1:** Implement `groupGraph.ts` with cycle-safe tree traversal and cross-entity persona resolution.
- [ ] **Step 3.2:** Build `csrdEvaluator.ts` implementing official EU Directive 2022/2464 thresholds.
- [ ] **Step 3.3:** Create [`CorporateHierarchyView.tsx`](file:///Users/xinye/Documents/GitHub/phiuto/frontend/src/app/internal/lead-engine-demo/components/CorporateHierarchyView.tsx) displaying a clean, responsive parent/subsidiary tree on the lead card.
- [ ] **Step 3.4:** Add the **CSRD Scope 3 Sustainability Badge** to [`EconomicImpactCard.tsx`](file:///Users/xinye/Documents/GitHub/phiuto/frontend/src/app/internal/lead-engine-demo/components/EconomicImpactCard.tsx).
- [ ] **Verification:** Run `npm run build && node ../tools/guard/check-dead-css.mjs . && bash ../tools/guard/guard.sh tracked`.

---

## 10. Verification Invariants Before Any Handoff

When implementation of any milestone is completed, the developer must verify the complete repository gate:
```bash
# 1. Frontend verification
cd frontend
npm run typecheck      # Must exit 0
npm run lint           # Must exit 0
npm run build          # Must compile 11/11 routes successfully

# 2. Dead CSS & Token parity check
node ../tools/guard/check-dead-css.mjs .    # Must report OK
node ../tools/checks/check-token-parity.mjs # Must report OK

# 3. Supply chain & integrity guard
cd ..
bash tools/guard/guard.sh tracked          # Must output 'guard: clean'
```

**REMINDER:** Do not execute `git commit` or expose any sensitive data. Always seek user authorization before creating commits or pushing to remote.
