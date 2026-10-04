# Phiuto Frontend Engineering Specification: Progressive Disclosure & UX Architecture

**Document Reference:** `docs/UX-USER-FRIENDLY-PROGRESSIVE-DISCLOSURE-PLAN.md`  
**Author:** Senior Software Engineering & Architecture  
**Status:** Approved for Implementation (Handoff Blueprint)  
**Target Environment:** `frontend/` (Next.js 15 App Router, TypeScript, React 19)  
**Dependency Policy:** **STRICT FROZEN DEPENDENCIES** (Zero npm packages, standard Node built-ins, standard React 19 / DOM APIs)  
**Security & Privacy Contract:** Public scout outputs remain **Roles-Only**; zero names, emails, or personal links; no API keys or secrets exposed; `main` branch only; no unprompted git commits.

---

## 1. Executive Engineering Summary

### 1.1 Objective & Architectural Mandate
Phiuto’s core product differentiator is **verifiable, public provenance**: every fact is grounded with a URL, timestamp, and verification status. However, the current UI suffers from **flat information hierarchy** and **high cognitive load**:
1. All data points (high-priority timing triggers, passed criteria, edge-case unverified cuts, crawler telemetry, and register details) are rendered with identical visual weight.
2. `LeadDossier.tsx` is an unwieldy, 964-line monolithic file that strains maintainability and renders an exhaustive vertical scroll.
3. The live run screen streams high-frequency crawler logs directly into the primary viewport, inducing user anxiety rather than clarity.

This specification provides the engineering blueprint to refactor the application into a **3-Tier Progressive Disclosure Architecture**:
- **Tier 1 (Focus Layer):** 5-second scan. Top-line recommendation, fit status, primary timing hook, and 1-click outreach script.
- **Tier 2 (Context Layer):** 30-second read. Core passed criteria checklist, specific trigger context, and high-level caveat summaries.
- **Tier 3 (Deep Evidence Layer):** On demand. Slide-over drawer and modular tabs containing verbatim quotes, timestamped Bolagsverket registry records, detected technical stack, and full audit logs.

### 1.2 Core Software Engineering Principles Applied
- **Single Responsibility Principle (SRP):** Decompose monolithic files into focused, testable, and reusable micro-components.
- **Unidirectional Data Flow & Immutability:** Strictly derive all UI states from `ScoutState` (pure reducer) and `PublicRun` without side-effects or duplicated states.
- **Performance Budget & Render Isolation:** Decouple high-frequency live streaming telemetry (SSE events at 10–20 Hz) from the static results view to prevent DOM churn and memory leaks.
- **Universal Accessibility (WCAG 2.2 AA):** Keyboard roving tabindex (`Home`, `End`, arrow keys), focus traps on modals (`<dialog>`), high-contrast colors meeting AA standards, and `prefers-reduced-motion` compliance.

---

## 2. Architecture & Data Flow

### 2.1 Unidirectional State Machine & UI Stream
```
┌────────────────────────────────────────────────────────────────────────┐
│                   BACKEND RUNTIME (SSE & Snapshots)                    │
│   • Server-Sent Events (SSE): /api/public/runs/{id}/events (10-20 Hz)  │
│   • Run Snapshots: GET /api/public/runs/{id}                           │
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │
                                   ▼
┌────────────────────────────────────────────────────────────────────────┐
│                  STATE LAYER: scoutReducer.ts (Pure)                   │
│   • Accumulates tallies, stage transitions, lane counters, ticker     │
│   • Sanitizes visitor text (publicRun)                                 │
│   • Guarantees deterministic state transitions                         │
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │
                                   ▼
┌────────────────────────────────────────────────────────────────────────┐
│                  CUSTOM HOOKS LAYER (Isolated Logic)                   │
│   • useScoutRun: SSE connection, backoff retry, snapshot polling       │
│   • useCalmProgress: Derives 4 milestone stages from ScoutState       │
│   • useLeadFilters: Pure memoized filtering (routes, triggers, search) │
│   • useDossierTabs: Accessible ARIA tablist state & hash navigation    │
│   • useEvidenceDrawer: Focus trapping, Esc handler, sheet lifecycle    │
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │
                                   ▼
┌────────────────────────────────────────────────────────────────────────┐
│                 PRESENTATION LAYER (Pure Components)                   │
│   • Calm Progress Bar / Telemetry Toggle                               │
│   • Executive Summary Dashboard (Impact Metrics)                       │
│   • 4-Tab Modular Dossier (Action, Proof, Intel, Caveats)              │
│   • Categorized Rejections & Gap Report                                │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Modular Component Decomposition Plan

### 3.1 Directory Tree Refactoring
The current monolithic `LeadDossier.tsx` and related flat components will be refactored into modular sub-packages under `frontend/src/app/scout/`:

```
frontend/src/app/scout/
├── page.tsx                           # Public entry point (enhanced with sample chips & timeline)
├── ScoutEntry.tsx                     # URL input + 1-click example chips
├── ScoutRun.tsx                       # Master run screen coordinator
├── types.ts                           # Strict data contracts (unchanged schema)
├── scoutReducer.ts                    # Pure state machine (unchanged logic)
├── ui.tsx                             # Shared primitives & design tokens
│
├── run/                               # [NEW] Live Run Presentation Components
│   ├── CalmProgressBar.tsx           # Plain-English milestone tracker (Tier 1)
│   ├── LiveStatusSummary.tsx         # Human-readable live activity string
│   └── TelemetryDrawer.tsx           # Collapsible technical inspector (Tier 3)
│
├── dashboard/                         # [NEW] Results Dashboard & Overview
│   ├── ExecutiveSummary.tsx          # 3 Top metric cards (High-fit, Triggers, Hours saved)
│   ├── PrioritySpotlight.tsx         # "Start Here: Top Priority for This Week" card
│   └── FilterPills.tsx               # Quick-filter pill group (Hiring, Leadership, Route)
│
├── dossier/                           # [NEW] Modular Dossier System (replaces monolithic LeadDossier.tsx)
│   ├── index.ts                      # Clean barrel exports
│   ├── DossierHeader.tsx             # Identity, fit score, role, 1-click copy CTA
│   ├── DossierTabs.tsx               # WAI-ARIA accessible 4-tab container
│   ├── ActionTab.tsx                 # Tier 1: Actionable angle, highlighter hook, outreach facts
│   ├── VerifiedProofTab.tsx          # Tier 2: Passed criteria checklist + quote inspection
│   ├── TechIntelTab.tsx              # Tier 3: Detected tech stack & Bolagsverket registry facts
│   └── CaveatsTab.tsx                # Tier 3: Unverified cuts & open caveats explained plainly
│
└── rejections/                        # [NEW] Rejections & Quality Audit
    ├── RejectionsSummary.tsx         # Value framing ("Time Saved") + category chips
    └── RejectionsFilterList.tsx      # Filtered lists by rejection category
```

---

## 4. Detailed Component & Hook Specifications

### 4.1 Surface A: Public Entry (`page.tsx` & `ScoutEntry.tsx`)

#### Functional Requirements
1. Allow immediate testing without requiring the user to think of a test domain.
2. Provide a 3-step visual expectation roadmap.
3. Keep the initial view clean while offering an expandable technical deep dive.

#### Component Contract: `ScoutEntry.tsx`
```typescript
export interface SampleTarget {
  readonly label: string;
  readonly domain: string;
  readonly category: "saas" | "industrial" | "cleantech";
  readonly hint: string;
}

export const SAMPLE_TARGETS: readonly SampleTarget[] = [
  {
    label: "🇸🇪 B2B SaaS",
    domain: "planhat.com",
    category: "saas",
    hint: "Customer success software • Identifies target RevOps and VP CS roles"
  },
  {
    label: "⚙️ Industrial / Engineering",
    domain: "hallstaverkstad.se",
    category: "industrial",
    hint: "Heavy machining & assembly • Searches Nordic manufacturing registries"
  },
  {
    label: "🌿 CleanTech / ESG",
    domain: "einride.tech",
    category: "cleantech",
    hint: "Freight mobility & CSRD reporting • Flags sustainability hiring triggers"
  }
];
```

---

### 4.2 Surface B: Live Run Screen (`CalmProgressBar.tsx` & `TelemetryDrawer.tsx`)

#### Problem Statement
Currently, `ProcessView.tsx` and `LaneMeters.tsx` occupy the primary view during a live run. The rapid DOM mutations and technical labels (`websearch`, `HTTP 429 backoff`, `records: 12`) create cognitive stress.

#### Architecture: The Two-Mode Live Monitor
```typescript
export type TelemetryMode = "calm" | "inspector";

export interface CalmProgressProps {
  readonly state: ScoutState;
  readonly onToggleInspector: () => void;
  readonly isInspectorOpen: boolean;
}
```

1. **`CalmProgressBar.tsx` (Default Mode):**
   - Renders a clean 4-stage milestone pipeline:
     1. `Reading Website` (Phase: `understand`)
     2. `Searching Registries & Web` (Phase: `plan` / early `find`)
     3. `Verifying Buying Criteria` (Phase: active `find`)
     4. `Compiling Actionable Leads` (Phase: `deliver`)
   - Computes a dynamic plain-English status line:
     ```typescript
     function deriveFriendlyStatus(state: ScoutState): string {
       const stage = state.run?.stage ?? "understand";
       const eventCount = state.tallies.hits;
       const leadCount = state.tallies.snapshotLeads || state.tallies.eventLeads;
       
       if (stage === "understand") return "Reading your website and learning what you sell...";
       if (stage === "plan") return "Formulating optimal search criteria and buyer personas...";
       if (stage === "find") {
         return leadCount > 0 
           ? `Evaluating candidates: ${leadCount} qualified companies identified so far...`
           : "Cross-referencing Swedish company registers (Bolagsverket) and live job ads...";
       }
       return "Finalizing dossiers and fact-checking all cited sources...";
     }
     ```
2. **`TelemetryDrawer.tsx` (Inspector Mode on Demand):**
   - Mounted inside an accessible `<dialog>` or expandable `<details>` section.
   - Contains the existing `ProcessView.tsx`, `LaneMeters.tsx`, and raw SSE ticker.
   - Isolated from the main component render tree to prevent layout recalculation during high-frequency streaming events.

---

### 4.3 Surface C: Executive Results Dashboard (`ExecutiveSummary.tsx`)

#### Component Contract
```typescript
export interface ExecutiveSummaryProps {
  readonly leads: readonly Lead[];
  readonly rejected: readonly Rejected[];
  readonly onSelectLead: (leadId: string) => void;
}
```

#### Metrics Calculation Logic
```typescript
export function computeImpactMetrics(leads: readonly Lead[], rejected: readonly Rejected[]) {
  const highFitCount = leads.filter(l => (l.confidence?.headline ?? 0) >= 0.7).length;
  const timingTriggerCount = leads.filter(l => Boolean(reasonToCall(l))).length;
  
  // Average B2B qualification takes 20 minutes per manual lead research
  const estimatedMinutesSaved = (leads.length + rejected.length) * 20;
  const hoursSaved = Math.round((estimatedMinutesSaved / 60) * 10) / 10;
  
  return {
    highFitCount,
    timingTriggerCount,
    rejectedCount: rejected.length,
    hoursSaved
  };
}
```

---

### 4.4 Surface D: Modular Dossier Architecture (`dossier/`)

#### The 4-Tab Specification
```typescript
export type DossierTabId = "action" | "proof" | "intel" | "caveats";

export interface DossierTabConfig {
  readonly id: DossierTabId;
  readonly label: string;
  readonly badge?: number | string;
}
```

#### Tab 1: Action & Angle (`ActionTab.tsx`)
- **Primary Focus:** Immediate sales enablement.
- **Components:**
  - `WhyNowCard`: Renders the single highlighter (`#ffe357`) trigger. If verified, includes blue pencil check.
  - `OutreachScriptCard`: Displays the tailored approach angle, key facts to mention, and a 1-click clipboard copy button with visual confirmation.
  - `RoleToReachCard`: Target buyer function and title recommendations.

#### Tab 2: Verified Proof (`VerifiedProofTab.tsx`)
- **Primary Focus:** Evidentiary grounding.
- **Components:**
  - `PassedCriteriaList`: Renders each passed criterion with its exact wording and blue pencil check.
  - `EvidenceTrigger`: Clicking a citation opens `EvidenceDrawer` with verbatim quotes and fetch timestamps.

#### Tab 3: Tech & Intelligence (`TechIntelTab.tsx`)
- **Primary Focus:** Strategic background.
- **Components:**
  - `DetectedStack`: Technologies detected on the prospect's site (CRM, marketing tools, web infra).
  - `HiringSignals`: Job openings parsed from Swedish job ads APIs.
  - `OfficialRegister`: Swedish Bolagsverket registration number, incorporation date, registered municipality.

#### Tab 4: Caveats & Limits (`CaveatsTab.tsx`)
- **Primary Focus:** Radical honesty.
- **Components:**
  - `UnverifiedItems`: Red-struck (`#b8291a`) claims that could not be verified from public sources.
  - Plain-English explanations (e.g. *"Headcount not stated on public website"*).

---

### 4.5 Surface E: Rejections Refactoring (`rejections/`)

#### Value-Oriented Framing
Instead of presenting a negative list of failures, reframe as **Quality Filtering**:
```typescript
export interface RejectionCategoryGroup {
  readonly reasonCode: string;
  readonly label: string;
  readonly count: number;
  readonly items: readonly Rejected[];
}

export function groupRejections(rejected: readonly Rejected[]): readonly RejectionCategoryGroup[] {
  // Groups by: Wrong Sector, No Team in Region, Competitor Installed, Inactive/Dormant
}
```

---

## 5. Performance Engineering & Stress Testing

### 5.1 Stress Testing Scenarios & Pass Criteria

| Stress Scenario | Test Condition | Target Performance Metric | Mitigation Strategy |
| :--- | :--- | :--- | :--- |
| **High Event Concurrency** | 500 SSE events delivered in 2 seconds (simulating heavy discovery bursts). | Main thread lock < 50ms; Reducer execution < 5ms per event; Zero dropped events. | Batch UI updates with `startTransition` or state throttling; memoize `withSourceRows`. |
| **Large Payload Volume** | Run with 250 leads and 600 rejections loaded in memory. | Initial render < 120ms; Smooth 60 FPS scrolling; DOM node count < 2,500. | Utilize CSS `content-visibility: auto` on inactive tab panels and table rows. |
| **Flaky Network / Reconnect Storm** | Drop connection 10 times in 30 seconds during active streaming. | Deterministic state recovery; Zero duplicate leads; No memory retention leaks. | `engineClient.ts` exponential backoff with idempotent event sequence tracking. |
| **Viewport & Responsive Churn** | Resize viewport dynamically from 1920px to 320px while Drawer is open. | Zero horizontal scrollbars; Drawer transforms to bottom sheet without focus loss. | CSS container queries and fluid clamping (`clamp()`); no JavaScript resize loops. |

### 5.2 Memory Leak Prevention
1. **Clean Listeners:** Every `matchMedia`, `hashchange`, `keydown`, and interval timer in hooks must return a deterministic teardown function.
2. **WeakRefs / GC Safety:** Ensure the SSE event history does not retain detached DOM nodes or unmounted component closures.

---

## 6. Testing & Quality Assurance Architecture

### 6.1 Zero-Dependency Automated Testing Strategy
Because `frontend/package.json` has a frozen dependency set (no Jest, Vitest, or Cypress allowed), we utilize **Node.js Native Test Runner** (`node:test` and `node:assert`), available natively in Node 20+:

```javascript
// tools/tests/ux-reducer-stress.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { scoutReducer, initialState } from '../../frontend/src/app/scout/scoutReducer.js';

test('scoutReducer handles 1000 sequential SSE events without state corruption', () => {
  let state = initialState();
  for (let i = 0; i < 1000; i++) {
    state = scoutReducer(state, {
      type: 'LEDGER_EVENT',
      event: { seq: i, ts: new Date().toISOString(), kind: 'hit', lane: 'registers', hits: 1 }
    });
  }
  assert.equal(state.tallies.hits, 1000);
});
```

### 6.2 The Static Gate (Mandatory Pre-Commit Verification)
Before any code handoff or deployment, the following commands must execute cleanly:
```bash
# 1. Typecheck gate
cd frontend && npm run typecheck

# 2. Linter gate
npm run lint

# 3. Production Prerender Gate
npm run build

# 4. Dead CSS & Parity Checks (from frontend/)
node ../tools/guard/check-dead-css.mjs .
node ../tools/checks/check-token-parity.mjs

# 5. Comment Balance Verification
awk '{o+=gsub(/\/\*/,"&"); c+=gsub(/\*\//,"&")} END{printf "%d /* vs %d */\n",o,c; exit (o==c)?0:1}' src/app/globals.css
```

---

## 7. Phased Implementation Roadmap & Dev Handoff

```mermaid
flowchart TD
    subgraph P1["Phase 1: Entry & Live Run Polish"]
        T1["T1: Sample Chips in ScoutEntry"]
        T2["T2: 3-Step Expectation Timeline"]
        T3["T3: CalmProgressBar & Telemetry Toggle"]
    end

    subgraph P2["Phase 2: Modular Dossier Architecture"]
        T4["T4: Extract dossier/ Sub-Package"]
        T5["T5: Build 4-Tab Navigation & Header"]
        T6["T6: Implement 1-Click Opener Clipboard Tool"]
    end

    subgraph P3["Phase 3: Executive Results Dashboard"]
        T7["T7: ExecutiveSummary Metrics Component"]
        T8["T8: Priority Spotlight Card"]
        T9["T9: Instant Filter Pills"]
    end

    subgraph P4["Phase 4: Rejections & Stress Testing"]
        T10["T10: Rejections Categorization & Framing"]
        T11["T11: Automated Stress Suite via node:test"]
        T12["T12: Static Gate & Browser Smoke Audit"]
    end

    P1 --> P2
    P2 --> P3
    P3 --> P4
```

### Detailed Task Cards for Engineering Team

#### Phase 1: Entry & Live Run Polish
- **Task 1.1:** Update `ScoutEntry.tsx` to include `SAMPLE_TARGETS` chips. When clicked, populate input and display preview hint.
- **Task 1.2:** Add the 3-step expectation timeline to `frontend/src/app/scout/page.tsx`.
- **Task 1.3:** Create `CalmProgressBar.tsx` and integrate into `ScoutRun.tsx`. Wrap `ProcessView.tsx` into collapsible `TelemetryDrawer.tsx`.

#### Phase 2: Modular Dossier Architecture
- **Task 2.1:** Create `frontend/src/app/scout/dossier/` directory.
- **Task 2.2:** Extract `DossierHeader.tsx` with high-contrast badge, headline fit, and 1-click opener copy button.
- **Task 2.3:** Implement `DossierTabs.tsx` with WAI-ARIA keyboard navigation (`ArrowLeft`, `ArrowRight`, `Home`, `End`).
- **Task 2.4:** Build `ActionTab.tsx`, `VerifiedProofTab.tsx`, `TechIntelTab.tsx`, and `CaveatsTab.tsx`.

#### Phase 3: Results Dashboard & Quick-Glance Views
- **Task 3.1:** Create `ExecutiveSummary.tsx` calculating high-fit leads, active triggers, and hours saved.
- **Task 3.2:** Add `PrioritySpotlight.tsx` rendering the single highest-scoring lead at the top of the results.
- **Task 3.3:** Add filter pill group to `LeadViews.tsx` for 1-click filtering by signal type and fit band.

#### Phase 4: Rejections Reframing & Stress Testing
- **Task 4.1:** Refactor `RejectedSet.tsx` into `rejections/RejectionsSummary.tsx` with categorized tag chips.
- **Task 4.2:** Author `tools/tests/ux-stress.test.mjs` verifying event throughput and reducer memory stability under Node native runner.
- **Task 4.3:** Run full gate verification (`npm run typecheck && npm run lint && npm run build`).

---

## 8. Summary of Hard Constraints
- **NEVER run `git commit`, `git add`, `git push` unprompted.**
- **NEVER install new npm dependencies.**
- **NEVER expose personal names, personal emails, or private API keys.**
- **Strictly adhere to the design token palette (Pencil, Graphite, Cut, Highlighter).**
