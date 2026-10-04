# Engineering Specification & Implementation Plan: Next-Gen Autonomous GTM Intelligence Engine

**Document ID:** `SPEC-2026-10-04-AUTONOMOUS-GTM-v2`  
**Target Systems:** `frontend/src/app/internal/lead-engine-demo/` & `backend/phiuto/`  
**Status:** Approved for Implementation — AI Devs Team Handoff  
**Standards:** Clean Architecture, Functional Core / Imperative Shell, Deterministic Seeding, Zero External Dependencies, WCAG 2.1 AA.

---

## 1. Architectural Blueprint & Software Engineering Principles

To maintain modularity, testability, and scalability as Phiuto expands, the GTM Intelligence subsystem adheres to the **Hexagonal / Clean Architecture** pattern:

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                        PRESENTATION LAYER (React 19)                            │
│  [LeadsPanel]  [SwarmModal]  [WarmPathView]  [IntentBadge]  [WhitespaceModal]   │
└────────────────────────────────────────┬────────────────────────────────────────┘
                                         │ Props & Events
                                         ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│                    ADAPTER & SERIALIZATION LAYER                                │
│  [exportUtils.ts] (RFC 4180 CSV, Markdown Dossier, CRM JSON Payload)            │
└────────────────────────────────────────┬────────────────────────────────────────┘
                                         │ Pure Data Ingestion
                                         ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│                CORE DOMAIN & ALGORITHMIC LAYER (Pure TypeScript)                │
│  [gtmIntelligence.ts]                                                           │
│    ├── calculateCompositeIntent()      (Multi-Signal Mathematical Fusion)       │
│    ├── buildWarmPathGraph()            (2nd-Degree Acyclic Graph Traversal)     │
│    ├── buildSwarmCadence()             (4-Persona Choreographed Cadences)       │
│    ├── auditDeliverability()           (Simulated MX & Catch-All Validation)    │
│    └── calculateTerritoryWhitespace()  (TAM/SAM/SOM Invariant Set Pipeline)     │
└────────────────────────────────────────┬────────────────────────────────────────┘
                                         │ Seeding & Registries
                                         ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│                    DATA GENERATION & INFRASTRUCTURE LAYER                       │
│  [data.ts] (Bolagsverket, Brønnøysund, CVR, PRH Registries & PRNG Anchors)      │
└─────────────────────────────────────────────────────────────────────────────────┘
```

### Core Design Rules:
1. **Separation of Concerns:** Pure calculations live in `gtmIntelligence.ts` (zero JSX, zero DOM imports). This allows our test runner to test algorithms directly under Node 25 `--experimental-strip-types` without React compilation overhead.
2. **Deterministic Time & PRNG Anchoring:** Calculations must use fixed reference anchors (`CHECKED_ON = "2026-10-03T22:00:00Z"`) and seeded mulberry32 PRNG so parallel test passes yield bitwise identical output (`JSON.stringify(pass1) === JSON.stringify(pass2)`).
3. **No External Dependencies:** Strict adherence to repository rules. No new npm packages. No heavy graph or math libraries.
4. **Token Parity & Dead CSS Compliance:** Every UI component strictly imports styling constants from `@/lib/tokens`. No inline styles may conflict with CSS pseudo-classes or media queries.

---

## 2. In-Depth Technical Specification of the 5 Capabilities

### Capability 1: Multi-Signal Composite Intent Correlation Engine
* **Mathematical Model:** Weak signals individually have high false-positive rates ($\sim 65\%$). Fusing multiple independent signal types across a temporal decay window yields high-conviction intent:
  $$S_{\text{raw}} = \sum_{i=1}^{k} w_i \cdot s_i \cdot e^{-\lambda_i \Delta t_i}$$
  $$S_{\text{composite}} = \text{clamp}\left(10, 100, \text{round}\left(S_{\text{raw}} \times \prod_{j} M_j\right)\right)$$
* **Parameters & Weights:**
  * Incidents ($w=0.35, t_{1/2}=7\text{d}, \lambda=0.0990$)
  * Hiring ($w=0.25, t_{1/2}=17.5\text{d}, \lambda=0.0396$)
  * Tech Stack / Otel ($w=0.25, t_{1/2}=10.5\text{d}, \lambda=0.0660$)
  * Funding ($w=0.15, t_{1/2}=30\text{d}, \lambda=0.0231$)
  * Multipliers: $M_{\text{Kafka}} = 1.15$, $M_{\text{Kubernetes}} = 1.10$.
* **Classification Tiers:**
  * $S_{\text{composite}} \ge 85$: `"Prime In-Market"` (Red-hot trigger, automated swarm activation)
  * $60 \le S_{\text{composite}} < 85$: `"Elevated Intent"` (Active monitoring, initiate champion touch)
  * $S_{\text{composite}} < 60$: `"Passive Monitoring"` (Low urgency, nurture tier)

---

### Capability 2: 2nd-Degree Warm-Path Relationship Graph
* **Graph Traversal & Matching Logic:**
  * Construct a bipartite graph $G = (V_{\text{target}}, V_{\text{network}}, E)$ where edges represent verified relationship vectors:
    1. **Alumni Network:** Universities in the Nordic/European ecosystem (KTH, Chalmers, NTNU, Aalto, DTU, Oxford, Cambridge). Overlap in graduation year window $\pm 3\text{ years}$ adds $+25\text{ pts}$ confidence.
    2. **Past Company Overlap:** Stakeholders who previously worked at current reference customers (e.g., Klarna, Spotify, King, Tink, Neo4j, iZettle). Co-tenure $>1\text{ year}$ adds $+40\text{ pts}$ confidence.
    3. **Investor Syndicate Network:** Shared venture backing (Creandum, EQT Ventures, Northzone, Norrsken, Industrifonden). Portfolio company synergy adds $+20\text{ pts}$ confidence.
* **Warm Intro Angle Generator:**
  Generates a high-converting, 2-line intro request email for the mutual connector with pre-filled context, removing all friction for the introducer.

---

### Capability 3: Multi-Threaded Swarm Cadences (Graph-Based Sequences)
* **Choreography Model:** Replaces linear cold cadences with a coordinated 4-persona account swarm across 7 business days:
  * **Touch 1 (Day 1 · Email): Economic Buyer (VP Eng)**
    * *Objective:* Cloud telemetry cost takeout & vendor consolidation.
    * *Hook:* Propose 58% net annual savings without requiring product roadmap distraction.
  * **Touch 2 (Day 2 · LinkedIn / InMail): Technical Champion (Head of SRE)**
    * *Objective:* MTTR reduction and latency tracing.
    * *Hook:* Sub-200ms trace querying across Kafka & Kubernetes without sampling or dropping spans.
  * **Touch 3 (Day 4 · Email): Technical Evaluator (Senior DevOps)**
    * *Objective:* Low-friction Helm deployment & zero-sidecar validation.
    * *Hook:* 1-line OTLP collector configuration with under 15MB daemonset footprint.
  * **Touch 4 (Day 6 · Enablement Share): Technical Champion**
    * *Objective:* Arm champion with internal justification memo.
    * *Attachment:* "Internal Telemetry Migration & ROI Justification Deck".
  * **Touch 5 (Day 7 · Email): Governance Gate (DPO / CISO)**
    * *Objective:* Eliminate compliance friction before enterprise procurement.
    * *Hook:* Stockholm/Frankfurt EU data residency with automated regex PII edge scrubbing.
* **Channel Blending Invariant:** $\ge 60\%$ Email, $\le 25\%$ LinkedIn, $\le 15\%$ Phone.

---

### Capability 4: Waterfall Deliverability & MX Verification Bridge
* **Validation Pipeline:**
  1. **Syntax Audit:** Strict RFC 5322 regex validation with Nordic ASCII sanitization.
  2. **Domain & MX Resolution:** Direct lookup verification against company domain.
  3. **Catch-All Analysis:** Heuristic classification of mail exchange policies.
  4. **Deliverability Score & Bounce Risk:**
     * $\text{Score} \ge 98.0\% \implies \text{"Ultra Low (<0.5%)"}$
     * $95.0\% \le \text{Score} < 98.0\% \implies \text{"Low (<1.5%)"}$
     * $\text{Score} < 95.0\% \implies \text{"High Risk"}$ (Outbound locked until verified)

---

### Capability 5: Territory Whitespace & TAM/SAM/SOM Revenue Sandbox
* **Set Theory & Invariant Model:**
  $$\text{SOM} \subseteq \text{SAM} \subseteq \text{TAM}$$
  * **TAM (Total Addressable Market):** Total registered B2B entities in specified geography.
  * **SAM (Serviceable Available Market):** Filtered for operating companies with modern cloud/container telemetry stacks ($N_{\text{eng}} \ge 8$).
  * **SOM (Serviceable Obtainable Market):** Accounts within active timing windows ($\le 45\text{ days}$) and composite intent score $S_{\text{composite}} \ge 65$.
* **Pipeline Valuation Formula:**
  $$\text{Pipeline ARR} = \sum_{a \in \text{SOM}} \text{Spend}_{\text{base}}(a) \times \text{SavingsPct} \times \text{WinRate}(a)$$
  Where $\text{WinRate}(a)$ scales dynamically ($22\%\text{--}38\%$) based on composite intent score and warm-path availability.

---

## 3. Concrete TypeScript Signatures (`gtmIntelligence.ts`)

```typescript
// =============================================================================
// DOMAIN TYPES & INTERFACES
// =============================================================================

export type IntentConvictionTier = "Prime In-Market" | "Elevated Intent" | "Passive Monitoring";

export type CompositeIntent = {
  score: number; // 10 to 100
  tier: IntentConvictionTier;
  activeSignalsCount: number;
  primaryTrigger: string;
  correlationRationale: string;
  confidenceRetention: number;
};

export type WarmPathVector = "alumni" | "past_company" | "investor_syndicate";

export type WarmPathConnection = {
  id: string;
  vector: WarmPathVector;
  connectorName: string;
  connectorTitle: string;
  connectorCompany: string;
  targetPersonaId: string;
  targetPersonaName: string;
  targetPersonaTitle: string;
  sharedContext: string;
  strengthScore: number; // 0 to 100
  introTemplate: string;
};

export type SwarmChannel = "Email" | "LinkedIn" | "Phone";

export type SwarmStep = {
  stepNumber: number;
  dayOffset: number;
  targetRoleId: "economic_buyer" | "champion" | "evaluator" | "governance_gate";
  targetName: string;
  targetTitle: string;
  channel: SwarmChannel;
  subjectOrHeadline: string;
  narrativeBody: string;
  callToAction: string;
  assetDelivered?: string | undefined;
};

export type AccountSwarm = {
  accountId: string;
  companyName: string;
  totalTouches: number;
  durationDays: number;
  orchestrationSummary: string;
  steps: SwarmStep[];
};

export type DeliverabilityAuditResult = {
  email: string;
  mxDomain: string;
  isCatchAll: boolean;
  deliverabilityScore: number; // 0.0 to 100.0%
  bounceRiskCategory: "Ultra Low (<0.5%)" | "Low (<1.5%)" | "High Risk";
  isClearedForOutbound: boolean;
};

export type TerritoryMarketSize = {
  territoryName: string;
  tamAccounts: number;
  samAccounts: number;
  somAccounts: number;
  samPenetrationRate: number;
  somConversionRate: number;
  pipelineValuationEur: number;
  incumbentBreakdown: { vendor: string; sharePercent: number; vulnerabilityFactor: string }[];
};

// =============================================================================
// FUNCTION CONTRACTS
// =============================================================================

export function calculateCompositeIntent(
  signals: readonly { type: string; days: number; text: string }[],
  techStack: readonly { name: string }[],
  urgencyScore: number
): CompositeIntent;

export function buildWarmPathGraph(
  company: string,
  domain: string,
  committee: readonly { id: string; name: string; title: string }[],
  prng: () => number
): WarmPathConnection[];

export function buildSwarmCadence(
  company: string,
  domain: string,
  committee: readonly { id: string; name: string; title: string; directEmail?: string }[],
  economicImpact: { projectedSavingsEur: number },
  displacementPlaybook: { incumbentVendor: string }
): AccountSwarm;

export function auditDeliverability(
  email: string,
  domain: string
): DeliverabilityAuditResult;

export function calculateTerritoryWhitespace(
  totalLeads: number,
  qualifiedLeads: readonly { economicImpact?: { projectedSavingsEur: number } }[]
): TerritoryMarketSize;
```

---

## 4. Subcomponent Architecture & UI Layout

```
frontend/src/app/internal/lead-engine-demo/
├── data.ts                                (Updated to reference gtmIntelligence)
├── gtmIntelligence.ts                     (NEW: Pure algorithmic & graph core)
├── exportUtils.ts                         (Updated with Swarm Cadence export schemas)
├── LeadsPanel.tsx                         (Updated to mount new views & triggers)
└── components/
    ├── TimingWindowBadge.tsx              (Existing)
    ├── BuyingCommitteeView.tsx            (Existing: Updated with warm-path indicator)
    ├── DisplacementPlaybookView.tsx       (Existing)
    ├── EconomicImpactCard.tsx             (Existing)
    ├── LeadExportModal.tsx                (Existing)
    ├── DisqualificationDrawer.tsx         (Existing)
    ├── CompositeIntentBadge.tsx           (NEW: Visual composite intent pill)
    ├── SwarmCadenceModal.tsx              (NEW: 4-persona choreographed step viewer)
    ├── WarmPathModal.tsx                  (NEW: 2nd-degree connection graph card)
    ├── DeliverabilityBadge.tsx            (NEW: MX & bounce protection indicator)
    └── TerritoryWhitespaceDrawer.tsx      (NEW: Interactive TAM/SAM/SOM sandbox)
```

### UI Interaction Contracts:
* **`CompositeIntentBadge.tsx`:**
  - Renders inline in the Lead Card and the Lead Header.
  - Colors: `"Prime In-Market"` $\rightarrow$ `var(--color-ok)` with pulse indicator; `"Elevated Intent"` $\rightarrow$ `var(--color-pencil)`; `"Passive Monitoring"` $\rightarrow$ `var(--color-graphite)`.
* **`SwarmCadenceModal.tsx`:**
  - Opens via **"View Swarm Cadence (5 Touches)"** button on the Buying Committee card.
  - Renders a responsive timeline of all 5 steps with target persona avatar, channel icon, day pill, and preview of copy. Includes 1-click **"Copy All Sequence Steps"**.
* **`WarmPathModal.tsx`:**
  - Renders the connection vector (Alumni / Ex-Colleague / Investor), mutual connector details, confidence badge, and pre-formatted intro request draft with 1-click copy.
* **`TerritoryWhitespaceDrawer.tsx`:**
  - Opens from the index toolbar via **"Territory Whitespace (TAM/SAM/SOM)"**.
  - Displays interactive visual funnel (TAM $\rightarrow$ SAM $\rightarrow$ SOM) with pipeline ARR valuation and incumbent share distribution.

---

## 5. Comprehensive QA, Testing & Stress-Testing Plan

### Module Test Matrix (`tools/checks/check-lead-intelligence.mjs`)

| Test Suite | Conditions & Invariants Tested | Pass Target |
| :--- | :--- | :--- |
| **Suite 1: Composite Intent** | Empty signal list, 10 signals simultaneously, extreme days ago ($t=300$), monotonicity check: adding corroborating signal must increase score | $S \in [10, 100]$, Monotonic |
| **Suite 2: Warm-Path Graph** | 500 fuzzed company domains, cycle detection, ensure $V_{\text{target}}$ matches active committee, no PII leakage | Zero cycles, 100% valid templates |
| **Suite 3: Swarm Cadences** | Strict day ordering ($t_1 < t_2 < t_3 < t_4 < t_5$), touch channel diversity, complete copy for all 4 roles | 100% complete touchpoints |
| **Suite 4: Deliverability Audit** | Malformed emails, Nordic diacritic local parts, catch-all heuristics, bounce score calibration | Bounce risk $<1.5\%$ on verified |
| **Suite 5: Territory Whitespace** | Invariant check: $\text{TAM} \ge \text{SAM} \ge \text{SOM}$, non-negative ARR pipeline valuation | Mathematical set inclusion valid |
| **Suite 6: High-Concurrency Benchmark** | Generate **2,000 full accounts** with complete Swarms, Warm Paths, and Whitespace metrics | **$< 350\text{ms}$ total ($<0.175\text{ms}$/lead)** |
| **Suite 7: Determinism Audit** | Two parallel 1,000-lead passes compared via deep bitwise equality | `JSON.stringify(pass1) === JSON.stringify(pass2)` |

---

## 6. Phased Implementation Roadmap for AI Devs

```mermaid
flowchart TD
    P1["Phase 1: Pure Domain Layer\n(gtmIntelligence.ts)"] --> P2["Phase 2: Data Integration\n(data.ts & Lead type)"]
    P2 --> P3["Phase 3: React Subcomponents\n(5 Focused Subcomponents)"]
    P3 --> P4["Phase 4: Workspace Assembly\n(LeadsPanel.tsx & Export)"]
    P4 --> P5["Phase 5: Stress Suite & Gate Verifications\n(tsc, eslint, build, dead-css, parity)"]
```

### Phase 1: Pure Domain Module (`gtmIntelligence.ts`)
- Implement all 5 mathematical algorithms with zero external dependencies.
- Ensure all types are strictly exported.

### Phase 2: Data Layer Integration (`data.ts`)
- Extend `Lead` type with `compositeIntent`, `warmPath`, `swarmCadence`, and `deliverability`.
- Update `buildLeads()` to attach computed models to every lead.

### Phase 3: Modular Subcomponents (`components/`)
- Implement `CompositeIntentBadge.tsx`, `SwarmCadenceModal.tsx`, `WarmPathModal.tsx`, `DeliverabilityBadge.tsx`, and `TerritoryWhitespaceDrawer.tsx`.
- Enforce token parity (`@/lib/tokens`) and accessible dialog/tab roles.

### Phase 4: Integration into `LeadsPanel.tsx`
- Mount badges in list row items and detail headers.
- Wire triggers for Swarm Cadence and Warm Path modals.
- Add "Territory Whitespace" button in index toolbar.

### Phase 5: Automated Verification & Stress Testing
- Update `tools/checks/check-lead-intelligence.mjs` with test suites 1 through 7.
- Execute full repository gates: `typecheck`, `lint`, `build`, `check-dead-css`, `check-token-parity`.

---

*Handoff Notice: Strictly follow all `AGENTS.md` rules during implementation. Never run `git commit`, never install npm dependencies, and never expose sensitive data.*
