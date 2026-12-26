# Engineering Specification & Implementation Plan: Sales Workflow Velocity & Territory Export Integration

**Document Reference:** `docs/SALES-WORKFLOW-AND-EXPORT-INTEGRATION-PLAN.md`  
**Standard:** Enterprise Clean Architecture, ISO/IEC 25010 Software Quality Standards  
**Target Surface:** `/scout/run` & `/internal/lead-engine-demo`  
**Design System Reference:** "The Checked Proof" (`frontend/src/app/globals.css`, `frontend/src/lib/tokens.ts`)  
**Core Constraints:**
- **Zero New Dependencies:** Strictly frozen `package.json`. No external CSV, icon, or state management libraries.
- **Privacy Policy (Ruling 15):** Public views strictly render target companies and buying **ROLES** (e.g. `VP Sales`, `Head of CS`). No personal names, personal emails, or private phone numbers.
- **Git Safety Rule:** Under no circumstances run `git commit`, `git add`, `git rm`, `git push`, or `git stash` without explicit user instruction.

> **Update 2026-12-26:** the plan as it was written; the code is the reference. Among other things, the fit filter is
> `strongFitOnly` (only companies that fit), the opening message is `openingMessage` in `personaOpeners.ts`, and the
> downloads state each company's standing, contact route and source page.

---

## 1. System Architecture & Component Hierarchy

### 1.1 Architecture Decomposition

The system strictly adheres to Clean Architecture principles by decoupling:
1. **Domain Logic (Pure TypeScript):** Filter algorithms, sorting logic, RFC 4180 CSV serialization, DDE formula sanitization, and registry deep-link builders.
2. **Infrastructure / Persistence (Isomorphic Adapters):** Storage adapters with SSR hydration protection, native browser Blob downloads, and clipboard fallback handlers.
3. **Presentation / UI (React Server & Client Components):** Accessible WAI-ARIA 1.2 components adhering to the design system.

```mermaid
flowchart TD
    subgraph Presentation ["Presentation Layer (React 19 / Next.js)"]
        LV["LeadViews.tsx (Coordinator)"]
        LFB["LeadFilterBar.tsx (Search & Triage Chips)"]
        ETB["ExportToolbar.tsx (Instant CRM CSV & MD)"]
        DQN["DossierQueueNav.tsx (Linear Queue Traversal)"]
        DTAG["DispositionTagger.tsx (★, Work, Contact, Skip)"]
        POS["PersonaOpenerSelector.tsx (Multi-Persona Angle Matrix)"]
        RDL["RegistryDeepLinks.tsx (Nordic Public Verifier)"]
    end

    subgraph StateAdapters ["State & Persistence Adapters"]
        StorageAdapter["useSessionDisposition.ts (Isomorphic Storage Adapter)"]
        ClipboardAdapter["copyToClipboard.ts (Permissions & Textarea Fallback)"]
        DownloadAdapter["triggerBlobDownload.ts (RFC 4180 Blob Stream)"]
    end

    subgraph DomainCore ["Pure Domain Engine (Zero DOM / Zero React)"]
        FilterEngine["leadFilters.ts (Sub-ms Search & Predicate Pipeline)"]
        CSVSerializer["clientExportUtils.ts (RFC 4180 & DDE Sanitizer)"]
        PersonaMatrix["personaOpeners.ts (Angle & Proof Token Interpolator)"]
        RegistryEngine["registryLinks.ts (Sanitized Nordic Registry URL Builder)"]
    end

    LV --> LFB
    LV --> ETB
    LV --> DQN
    LV --> DTAG
    DQN --> POS
    DQN --> RDL

    LFB --> FilterEngine
    ETB --> CSVSerializer
    ETB --> DownloadAdapter
    ETB --> ClipboardAdapter
    DTAG --> StorageAdapter
    POS --> PersonaMatrix
    POS --> ClipboardAdapter
    RDL --> RegistryEngine
```

---

## 2. Core Modules & Detailed Specifications

### 2.1 Module 1: Pure Filter & Search Engine (`leadFilters.ts`)

#### Responsibilities
Executes multi-criteria client-side search and filtering across qualified leads with zero layout shift and sub-millisecond execution over 5,000 items.

#### Interface Contract
```typescript
// frontend/src/app/scout/workflow/workflowTypes.ts

import type { Lead, Route } from "../types";

export type LeadDisposition = "starred" | "to_contact" | "contacted" | "disqualified";

export interface LeadFilterCriteria {
  searchQuery: string;
  minFitScore: number | null; // e.g. 0.75 for >= 75%
  hasTimingTriggersOnly: boolean;
  hasPhoneRouteOnly: boolean;
  disposition: LeadDisposition | "all";
}

export interface FilterResult {
  leads: Lead[];
  totalBeforeFilter: number;
  totalAfterFilter: number;
  matchRatio: number; // 0.0 to 1.0
}
```

#### Algorithmic Invariants & Edge Cases
1. **Case-Insensitive & Diacritic-Insensitive Search:** Normalized with `String.prototype.normalize("NFKD")` so searches for `Astra` match `Åströms` or `Vasteras` matches `Västerås`.
2. **Search Target Fields:** Company name, domain, registered country, business description, target role, and signal category.
3. **Disposition Integration:** When `disposition !== "all"`, cross-references the lead ID with the disposition state map.
4. **Empty State & Performance Budget:** If no criteria are active, returns the input array immediately without allocation. Throughput benchmark: $\le 5\text{ms}$ over 5,000 leads.

---

### 2.2 Module 2: Instant Client-Side CRM CSV & Territory Brief (`clientExportUtils.ts`)

#### Responsibilities
Generates RFC 4180 compliant CSV streams and synthesized Markdown briefings client-side, with zero server dependencies and zero security vulnerabilities.

#### Security: CSV Formula Injection (DDE Mitigation)
Spreadsheet applications (Excel, Google Sheets, LibreOffice) automatically execute commands or formulas if a cell starts with `=`, `+`, `-`, `@`, `\t`, or `\r`.
- **Sanitization Invariant:** If the first character of any cell content matches `/^[=+\-@\t\r]/`, the serializer MUST prefix it with a tab or single quote `'` before wrapping it in RFC 4180 double quotes:
```typescript
export function sanitizeCsvCell(value: string | number | null | undefined): string {
  if (value == null) return '""';
  let str = String(value);
  // Mitigate CSV Formula Injection (DDE)
  if (/^[=+\-@\t\r]/.test(str)) {
    str = `'${str}`;
  }
  // RFC 4180 double-quote escaping
  const escaped = str.replace(/"/g, '""');
  return `"${escaped}"`;
}
```

#### CSV Schema Structure
The exported CSV provides clean ingestion for Salesforce, HubSpot, and Apollo:
1. `Company Name`
2. `Website`
3. `Country`
4. `City`
5. `Sector / Description`
6. `Headcount Estimate`
7. `Company Fit Score`
8. `Timing Fit Score`
9. `Target Buying Role`
10. `Top Reason to Call`
11. `Primary Timing Signal`
12. `Switchboard Route`
13. `Verification Status`
14. `Workflow Disposition`
15. `Exported At (UTC)`

#### Territory Intelligence Markdown Brief
Synthesizes a clean Markdown brief formatted for Slack or CRM deal notes:
- Executive summary metrics (High-fit target count, verified triggers, estimated hours saved).
- Bulleted account breakdown with verified proof citations.
- Strict compliance with Ruling 15: Zero personal names or personal contact info.

---

### 2.3 Module 3: Queue Traversal & Workflow Dispositions

#### Component: `DossierQueueNav.tsx`
- **Location:** Header of `LeadDossier.tsx` alongside `DossierHeader.tsx`.
- **UX Invariants:**
  - Shows queue position: `Account 3 of 14`.
  - Accessible previous/next buttons:
    - `[← Previous]` disabled on index 0.
    - `[Next →]` disabled on index `length - 1`.
  - Keyboard Accelerators: `Alt + ArrowLeft` (Prev), `Alt + ArrowRight` (Next).
  - Preserves active tab selection (*Action & Angle*, *Verified Proof*, etc.) when moving between accounts.
  - **Filter Desync Recovery:** If the currently viewed lead is filtered out by the active search criteria, renders a non-blocking recovery banner: *"This account is hidden by current filters. [Show all] or [Jump to first matched lead]"*.

#### Hook: `useSessionDisposition.ts`
- **Isomorphic Storage Adapter:**
  - Reads and writes to `window.sessionStorage` under key `phiuto_lead_dispositions_v1`.
  - **SSR Hydration Guard:** Initializes with empty state on SSR/first render, hydrates inside `useEffect` to prevent React hydration mismatch errors.
  - **Quota Exceeded Resilience:** Catches `QuotaExceededError` or private browsing exceptions and falls back gracefully to in-memory `Map`.

---

### 2.4 Module 4: Multi-Persona Outreach Angle Matrix (`personaOpeners.ts`)

#### Standardized Enterprise Personas
Enterprise sales cycles require multi-threaded outreach. The dossier must offer tailored value hooks across 4 key buying committee roles:

| Persona ID | Buying Role | Strategic Metric | Core Value Hook |
| :--- | :--- | :--- | :--- |
| `sales_cro` | VP Sales / CRO | Pipeline Velocity & Conversion | Leveraging verified timing signals to initiate high-converting discovery calls before competitors. |
| `cs_revops` | Head of CS / RevOps | Customer Retention & Onboarding | Eliminating post-sales telemetry blind spots and accelerating customer time-to-value. |
| `engineering_cto` | CTO / VP Engineering | Cloud Spend & Architecture | Zero-disruption coexistence via Prometheus remote_write without ripping out existing Grafana stacks. |
| `operations_coo` | VP Operations / COO | Operational Efficiency & Compliance | Verifying cross-border trade and compliance (CSRD/ESG) without manual data entry overhead. |

#### Opener Interpolation Contract
```typescript
export interface PersonaOpener {
  personaId: TargetPersonaRole;
  personaLabel: string;
  department: string;
  emailSubject: string;
  openerBody: string;
}

export function generatePersonaOpener(lead: Lead, personaId: TargetPersonaRole): PersonaOpener;
```

---

### 2.5 Module 5: Official Nordic Public Registry Verifier (`registryLinks.ts`)

#### Verification Deep-Link Matrix
Provides 1-click verification directly to official national registries:

| Country | Code | Primary Registry | Secondary / Trade Register |
| :--- | :---: | :--- | :--- |
| **Sweden** | `SE` | **Allabolag.se** (`https://www.allabolag.se/what/<query>`) | **Bolagsverket** Official Company Search |
| **Norway** | `NO` | **Proff.no** (`https://www.proff.no/bransjes%C3%B8k?q=<query>`) | **Brønnøysundregistrene** (`brreg.no`) |
| **Denmark** | `DK` | **CVR (Virk.dk)** (`https://datacvr.virk.dk/enhed/virksomhed/soeg?fritekst=<query>`) | **Proff.dk** |
| **Finland** | `FI` | **YTJ (Kaupparekisteri)** (`https://tietopalvelu.ytj.fi/yrityshaku.aspx?kielikoodi=1`) | **Asiakastieto.fi** |

#### Security & Link Sanitization Invariants
1. **Domain Whitelist:** URL base templates are hard-coded constants; user input is strictly confined to search query parameters.
2. **Encoding:** All query terms are processed with `encodeURIComponent()`.
3. **Link Attributes:** All external registry links MUST render `target="_blank" rel="noopener noreferrer"` to prevent tab-napping and window-hijacking.

---

## 3. Detailed Component File Plan

```
frontend/src/app/scout/
├── workflow/
│   ├── workflowTypes.ts             <-- Pure TypeScript interfaces and types
│   ├── leadFilters.ts               <-- Pure search & filter predicate pipeline
│   ├── clientExportUtils.ts         <-- RFC 4180 CSV serializer & Markdown brief generator
│   ├── personaOpeners.ts            <-- 4-persona angle matrix & email generator
│   ├── registryLinks.ts             <-- Nordic registry deep-link builders & validators
│   ├── useSessionDisposition.ts     <-- Isomorphic SSR-safe session storage hook
│   ├── LeadFilterBar.tsx            <-- Live search input + triage filter chips
│   ├── DossierQueueNav.tsx          <-- Linear queue traversal stepper (Prev/Next)
│   ├── DispositionTagger.tsx        <-- Star, Queue, Contacted, Disqualify status controls
│   ├── ExportToolbar.tsx            <-- 1-Click CSV Download & Copy Markdown actions
│   ├── PersonaOpenerSelector.tsx    <-- Interactive persona switcher in Tab 1
│   └── RegistryDeepLinks.tsx        <-- Official registry verifier badges in Tab 2
```

---

## 4. Rigorous Stress Testing & Invariant Verification Suite

We will author `tools/checks/check-sales-workflow-pipeline.mjs` using Node 25's native runner to stress test and verify every module before shipping:

### Test Suite Modules:
1. **Module 1: Filter Logic & Diacritic Resiliency**
   - Test search against Swedish characters (`Å`, `Ä`, `Ö`), Danish/Norwegian (`Æ`, `Ø`), and German (`Ü`, `ß`).
   - Test combinatorial filter constraints (e.g. `query="tech" + minFit=0.80 + hasTiming=true`).
   - Invariant: Zero unexpected drops; empty query returns all leads in original ranking order.
2. **Module 2: 5,000 Lead High-Cardinality Performance Benchmark**
   - Synthesize 5,000 randomized leads.
   - Run 100 filter iterations across randomized queries.
   - Invariant: Average execution time must stay under $10\text{ms}$ ($<0.002\text{ms}$ per lead).
3. **Module 3: RFC 4180 CSV Compliance & DDE Security Sanitization**
   - Fuzz CSV serializer with formula injection payloads: `=cmd|'/C calc'!A0`, `@SUM(1+1)`, `+cmd`, `-2+3`.
   - Invariant: All dangerous prefixes are escaped with `'` and enclosed in double quotes.
   - Fuzz with embedded commas, quotes (`"Hello "World"`), and multi-line breaks (`\r\n`).
   - Parse serialized CSV back into raw fields and assert 100% lossless roundtrip fidelity.
4. **Module 4: Queue Stepper Boundary & Index Clamping**
   - Test boundary inputs: `currentIndex = -1`, `0`, `length - 1`, `length`, `999`.
   - Invariant: Stepper clamps safely without out-of-bounds exceptions.
5. **Module 5: Multi-Persona Opener Completeness**
   - Test opener generation across all 4 personas for 500 fuzzed accounts.
   - Invariant: 100% of generated openers contain valid subjects, non-empty bodies, and zero unescaped `{tokens}`.
   - Invariant: Ruling 15 compliance: zero personal names or private email formats detected in generated text.
6. **Module 6: Registry URL Sanitization & Protocol Safety**
   - Fuzz registry link builder with XSS injection: `javascript:alert(1)`, `data:text/html,...`, `<script>`.
   - Invariant: Generated URLs strictly begin with `https://` and point only to whitelisted registry hostnames.

---

## 5. Dev Team Step-by-Step Implementation Guide

To ensure flawless execution, implementation must proceed in five isolated phases:

### Phase 1: Domain Core & Types
- Implement `frontend/src/app/scout/workflow/workflowTypes.ts`.
- Implement `frontend/src/app/scout/workflow/leadFilters.ts`.
- Implement `frontend/src/app/scout/workflow/clientExportUtils.ts`.
- Implement `frontend/src/app/scout/workflow/personaOpeners.ts`.
- Implement `frontend/src/app/scout/workflow/registryLinks.ts`.

### Phase 2: State Adapters & Storage Hooks
- Implement `frontend/src/app/scout/workflow/useSessionDisposition.ts`.

### Phase 3: UI Components
- Build `LeadFilterBar.tsx` and integrate above Table/Board/Dossier in `LeadViews.tsx`.
- Build `ExportToolbar.tsx` and mount directly below `LeadFilterBar.tsx`.
- Build `DossierQueueNav.tsx` and integrate into `LeadDossier.tsx` and `DossierHeader.tsx`.
- Build `DispositionTagger.tsx` and mount in `DossierHeader.tsx`, `LeadTable.tsx`, and `LeadBoard.tsx`.
- Build `PersonaOpenerSelector.tsx` and mount inside Tab 1 (*Action & Angle*) of `LeadDossier.tsx`.
- Build `RegistryDeepLinks.tsx` and mount inside Tab 2 (*Verified Proof*) of `LeadDossier.tsx`.

### Phase 4: Stress Testing & Verification
- Author `tools/checks/check-sales-workflow-pipeline.mjs`.
- Execute test runner: `node tools/checks/check-sales-workflow-pipeline.mjs`.

### Phase 5: Production Verification Gate
- `npm run typecheck` (`tsc --noEmit`).
- `npm run lint` (`eslint`).
- `npm run build` (`next build`).
- `node tools/guard/check-dead-css.mjs frontend`.
- `node tools/checks/check-token-parity.mjs`.
- `bash tools/guard/guard.sh tracked`.
- Ensure comment balance: exact balance of `/*` vs `*/`.
