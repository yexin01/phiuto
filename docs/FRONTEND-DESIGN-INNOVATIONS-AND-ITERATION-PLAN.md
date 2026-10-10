> **SUPERSEDED 2026-10-06** by `docs/PRODUCT-DESIGN-REBUILD-PLAN.md`. The seaglass/liquid-glass/WebGL scope here was not built and its components were removed.

# Phiuto Frontend Engineering Specification: Visual Craft, Micro-Interactions & WebGL Innovations

**Document Reference:** `docs/FRONTEND-DESIGN-INNOVATIONS-AND-ITERATION-PLAN.md`  
**Author:** Principal Frontend Systems & Graphics Architecture  
**Status:** Approved for Implementation (AI Devs Handoff Blueprint)  
**Target Environment:** `frontend/` (Next.js 15 App Router, React 19, TypeScript 5.7)  
**Design Standard:** "The Checked Proof" + Modern Seaglass Luxury Palette  
**Quality Standards:** ISO/IEC 25010 Software Product Quality, WCAG 2.2 Level AA / AAA, Zero New Dependencies (`AGENTS.md`)  

---

## 1. Architectural Mandate & Non-Negotiable Invariants

This specification governs the engineering design, modular decomposition, mathematical foundations, performance budgets, and rigorous verification gates for the next-generation visual and interactive capabilities of the Phiuto frontend.

### 1.1 Hard System Invariants
1. **Strict Frozen Dependencies:** `frontend/package.json` is immutable. No external CSS-in-JS, Three.js, Framer Motion, Radix, Lucide, or math libraries. All shaders, physics springs, canvas contexts, and accessible dialogs must be hand-authored using vanilla WebGL/GLSL, HTML5 Canvas, modern CSS custom properties, standard DOM APIs, and React 19 hooks.
2. **Two-Page Surface Boundary:** The public surface remains exclusively `/` and `/product`. The single call-to-action is the founder's LinkedIn (`LINKEDIN_URL` in `src/lib/site.ts`). No forms, no backend APIs, no auth, no database connections.
3. **Deterministic Prerender Integrity:** Every route must prerender statically (`output: export`). Zero browser-only primitives (`window`, `document`, `navigator`) during server-side prerender.
4. **Supply-Chain Network Isolation:** Shipped bundles must never reference external hosts beyond the allowlisted 5 domains in `tools/guard/build-output-hosts.txt`. All external links must use protocol-relative URLs (`//domain/...`).
5. **Universal Accessibility (WCAG 2.2 AA):**
   - High-contrast text compliance (minimum 4.5:1 for body copy, 3:1 for large headers against `#FBFBF9`).
   - Full keyboard operability (roving `tabIndex`, visible focus rings, `Esc` dismissals, focus traps).
   - Strict `prefers-reduced-motion: reduce` compliance: all continuous loops freeze, spring physics settle immediately to their target state, and layout transitions are instant.
6. **Zero Memory & GPU Leakage:** All `requestAnimationFrame` loops must self-terminate when off-screen via `IntersectionObserver`. WebGL contexts, shaders, and buffers must be explicitly released (`gl.deleteProgram`, `gl.deleteShader`, `gl.deleteBuffer`) on component unmount.
7. **Git Safety Rule:** Under no circumstances run `git commit`, `git add`, `git rm`, `git push`, or `git stash` without explicit user instruction.

---

## 2. System Architecture & Module Decomposition

```mermaid
flowchart TD
    subgraph PresentationLayer ["Presentation Layer (React 19 / Server & Client Components)"]
        Hero["page.tsx (Hero Section)"]
        Contrast["page.tsx (Contrast Section)"]
        Bento["ScoutEngineBento.tsx"]
        Product["product/page.tsx"]
    end

    subgraph GraphicsAndPhysics ["Graphics & Physics Engines (Isolated Domain Logic)"]
        AFM["AmbientFluidMesh.tsx<br/>(vanilla WebGL / multi-octave fBm)"]
        LGC["LiquidGlassCard.tsx<br/>(Refractive Specular & Chromatic Borders)"]
        MC["useMagneticCursor.ts<br/>(Damped Spring Physics Engine)"]
        KC["KineticCounter.tsx<br/>(Deceleration Math & Rolling Ticker)"]
    end

    subgraph InteractionAndTelemetry ["Interaction & Progressive Disclosure Modules"]
        PLB["PersonaLensBar.tsx<br/>(WAI-ARIA Roving Tablist & Adaptive Copy)"]
        VTS["VerificationTraceScrubber.tsx<br/>(4-Stage Step Scrubber & JSON Inspector)"]
        PAD["ProofAuditDrawer.tsx<br/>(Focus-Trapped Modal & Nordic Register Proof)"]
    end

    subgraph InfrastructureAndGuards ["State, DOM & Safety Adapters"]
        IO["useIntersectionVisibility.ts (RAF GPU Throttle)"]
        FT["useFocusTrap.ts (Keyboard Modal Invariant)"]
        PRM["useReducedMotion.ts (A11y Preference Listener)"]
        TP["tokens.ts / globals.css (Design System Invariants)"]
    end

    Hero --> AFM
    Hero --> PLB
    Hero --> MC
    Contrast --> VTS
    Bento --> LGC
    Bento --> PAD
    Product --> VTS
    Product --> LGC

    AFM --> IO
    AFM --> PRM
    LGC --> TP
    MC --> PRM
    KC --> PRM
    PLB --> TP
    PAD --> FT
    PAD --> PRM
```

---

## 3. Deep Technical Specifications for the 6 Innovations

### 3.1 Innovation 1: Organic Ambient Fluid Mesh (`AmbientFluidMesh.tsx`)

#### 3.1.1 Architectural Purpose & Responsibility
Renders a living, low-frequency, multi-octave fluid gradient background behind the hero section. Emulates high-end shader gradients (`ruucm/shadergradient`) in pure vanilla WebGL/GLSL without any external bundle overhead.

#### 3.1.2 Mathematical Formulation & GLSL Fragment Kernel
The shader utilizes a 2D Simplex Noise kernel coupled with domain warping:
$$\vec{p}' = \vec{p} + \alpha \cdot \text{fBm}(\vec{p} + \vec{w}_1)$$
$$\text{Output Color} = \text{Mix}(\text{Color}_A, \text{Color}_B, \text{fBm}(\vec{p}'))$$

```glsl
precision highp float;
uniform vec2 u_resolution;
uniform float u_time;
uniform vec3 u_color_deep_seaglass; // #1A5048 -> rgb(0.102, 0.314, 0.282)
uniform vec3 u_color_seaglass;      // #3A8878 -> rgb(0.227, 0.533, 0.471)
uniform vec3 u_color_seafoam;       // #D8F0EC -> rgb(0.847, 0.941, 0.925)
uniform vec3 u_color_cream;         // #FBFBF9 -> rgb(0.984, 0.984, 0.976)

// Simplex 2D noise implementation (Stefan Gustavson & Ian McEwan)
vec3 mod289(vec3 x) { return x - floor(x * (1.0 / 289.0)) * 289.0; }
vec2 mod289(vec2 x) { return x - floor(x * (1.0 / 289.0)) * 289.0; }
vec3 permute(vec3 x) { return mod289(((x*34.0)+1.0)*x); }

float snoise(vec2 v) {
  const vec4 C = vec4(0.211324865405187, 0.366025403784439, -0.577350269189626, 0.024390243902439);
  vec2 i  = floor(v + dot(v, C.yy) );
  vec2 x0 = v -   i + dot(i, C.xx);
  vec2 i1 = (x0.x > x0.y) ? vec2(1.0, 0.0) : vec2(0.0, 1.0);
  vec4 x12 = x0.xyxy + C.xxzz;
  x12.xy -= i1;
  i = mod289(i);
  vec3 p = permute( permute( i.y + vec3(0.0, i1.y, 1.0 )) + i.x + vec3(0.0, i1.x, 1.0 ));
  vec3 m = max(0.5 - vec3(dot(x0,x0), dot(x12.xy,x12.xy), dot(x12.zw,x12.zw)), 0.0);
  m = m*m ;
  m = m*m ;
  vec3 x = 2.0 * fract(p * C.www) - 1.0;
  vec3 h = abs(x) - 0.5;
  vec3 ox = floor(x + 0.5);
  vec3 a0 = x - ox;
  m *= 1.79284291400159 - 0.85373472095314 * ( a0*a0 + h*h );
  vec3 g;
  g.x  = a0.x  * x0.x  + h.x  * x0.y;
  g.yz = a0.yz * x12.xz + h.yz * x12.yw;
  return 130.0 * dot(m, g);
}

float fbm(vec2 p) {
  float f = 0.0;
  float w = 0.5;
  for (int i = 0; i < 3; i++) {
    f += w * snoise(p);
    p *= 2.02;
    w *= 0.5;
  }
  return f;
}

void main() {
  vec2 uv = gl_FragCoord.xy / u_resolution.xy;
  float aspect = u_resolution.x / u_resolution.y;
  vec2 p = uv * vec2(aspect, 1.0) * 1.5;
  
  float t = u_time * 0.12;
  vec2 q = vec2(fbm(p + vec2(0.0, t)), fbm(p + vec2(5.2, 1.3 - t * 0.8)));
  vec2 r = vec2(fbm(p + 4.0 * q + vec2(1.7, 9.2 + t * 0.5)), fbm(p + 4.0 * q + vec2(8.3, 2.8 - t * 0.3)));
  
  float f = fbm(p + 3.0 * r);
  
  vec3 color = mix(u_color_cream, u_color_seafoam, clamp(f * 1.8, 0.0, 1.0));
  color = mix(color, u_color_seaglass, clamp(length(q) * 0.6, 0.0, 1.0));
  color = mix(color, u_color_deep_seaglass, clamp(r.x * r.y * 1.2, 0.0, 1.0));
  
  gl_FragColor = vec4(color, 0.18); // Subdued opacity for background elegance
}
```

#### 3.1.3 Component Contract & Performance Rules
```typescript
export interface AmbientFluidMeshProps {
  className?: string;
  opacity?: number; // Defaults to 0.18
  speedMultiplier?: number; // Defaults to 1.0
}
```
* **Performance Budget:** Render resolution clamped to `Math.min(window.devicePixelRatio, 1.5)` to prevent 4K fill-rate bottlenecks. Target GPU time: $<1.5\text{ms}$ per frame.
* **Lifecycle Teardown:**
  1. `IntersectionObserver` observing `<canvas>`: pauses `requestAnimationFrame` when off-screen.
  2. On component unmount: explicitly calls `gl.deleteProgram(program)`, `gl.deleteShader(vs)`, `gl.deleteShader(fs)`, `gl.deleteBuffer(buf)`.
  3. `webglcontextlost` handling: calls `event.preventDefault()` to allow clean recreation upon `webglcontextrestored`.

---

### 3.2 Innovation 2: "Liquid Glass" Refraction Cards (`LiquidGlassCard.tsx`)

#### 3.2.1 Architectural Purpose & Responsibility
Provides an institutional, layered tactile card container that emulates modern glassmorphism (`dashersw/liquid-glass-js`, Apple VisionOS) with dynamic light refraction and cursor-following specular edge highlights, while avoiding any third-party WebGL canvas bloat.

#### 3.2.2 Specular Refraction Physics Model
The card dynamically calculates the cursor's angle of incidence $\theta$ relative to the card's center $(x_c, y_c)$:
$$\Delta x = x_{\text{cursor}} - x_c, \quad \Delta y = y_{\text{cursor}} - y_c$$
$$\theta = \text{atan2}(\Delta y, \Delta x) \times \frac{180}{\pi} + 180^{\circ}$$
$$\text{Proximity Intensity} = \max\left(0, 1 - \frac{\sqrt{\Delta x^2 + \Delta y^2}}{R_{\text{max}}}\right)$$

This angle drives a dynamic CSS conic gradient that wraps the 1px card border:
`background: conic-gradient(from [theta]deg at 50% 50%, rgba(96, 192, 171, 0.8), rgba(232, 223, 200, 0.3) 25%, transparent 60%, rgba(96, 192, 171, 0.8))`

#### 3.2.3 Component Contract
```typescript
export interface LiquidGlassCardProps {
  children: React.ReactNode;
  variant?: "standard" | "elevated" | "hero";
  className?: string;
  style?: React.CSSProperties;
  enableRefraction?: boolean; // Defaults to true
  as?: "div" | "article" | "section";
}
```

#### 3.2.4 CSS Invariants (`globals.css`)
```css
.liquid-glass-card {
  position: relative;
  background: rgba(251, 251, 249, 0.72);
  backdrop-filter: blur(20px) saturate(160%);
  -webkit-backdrop-filter: blur(20px) saturate(160%);
  border-radius: var(--radius-sm);
  border: 1px solid var(--color-hairline);
  box-shadow: 0 4px 24px -1px rgba(26, 80, 72, 0.06), 0 1px 2px 0 rgba(26, 80, 72, 0.04);
  transition: transform 0.25s cubic-bezier(0.16, 1, 0.3, 1), box-shadow 0.25s ease;
  overflow: hidden;
}

.liquid-glass-card::before {
  content: "";
  position: absolute;
  inset: -1px;
  border-radius: inherit;
  padding: 1px;
  background: var(--card-border-gradient, linear-gradient(135deg, rgba(96, 192, 171, 0.4), transparent 60%));
  -webkit-mask: linear-gradient(#fff 0 0) content-box, linear-gradient(#fff 0 0);
  -webkit-mask-composite: xor;
  mask-composite: exclude;
  pointer-events: none;
}
```

---

### 3.3 Innovation 3: Dynamic Buying-Committee Persona Lens Switcher (`PersonaLensBar.tsx`)

#### 3.3.1 Architectural Purpose & Responsibility
Enterprise B2B buying cycles require multi-threaded consensus. This component provides an accessible, WAI-ARIA compliant segmented controller allowing visitors to inspect how Phiuto's verifiable provenance solves pain points for their exact organizational role (*VP Sales*, *Head of RevOps*, *CTO*, *Founder*).

#### 3.3.2 Domain Model & Typing
```typescript
// frontend/src/lib/personas.ts

export type PersonaId = "sales_cro" | "cs_revops" | "engineering_cto" | "founder_ceo";

export interface PersonaLens {
  id: PersonaId;
  roleTitle: string;
  department: string;
  strategicMetric: string;
  headlineClaim: string;
  corePainSolved: string;
  proofBadgeText: string;
  highlightedTarget: string; // Key Swedish/Nordic account example
}

export const PERSONA_LENSES: readonly PersonaLens[] = [
  {
    id: "sales_cro",
    roleTitle: "VP Sales / CRO",
    department: "Commercial & Revenue",
    strategicMetric: "3.4x Discovery Conversion",
    headlineClaim: "Never pitch a stale bought list again.",
    corePainSolved: "Reps waste 65% of outbound hours calling dead switchboards and gatekeepers. Every lead delivered carries a verified public timing trigger and active executive role.",
    proofBadgeText: "Verified Expansion Filing · Bolagsverket",
    highlightedTarget: "Nordlys Energi AB",
  },
  {
    id: "cs_revops",
    roleTitle: "Head of RevOps",
    department: "Revenue Operations",
    strategicMetric: "100% CRM Data Cleanliness",
    headlineClaim: "Eliminate phantom contacts and pipeline duplicate rot.",
    corePainSolved: "Dirty data destroys territory trust. Phiuto matches national registries directly, guaranteeing 100% genuine legal entities and eliminating manual research.",
    proofBadgeText: "Official Entity Status · Bolagsverket Active",
    highlightedTarget: "Hallsta Verkstad AB",
  },
  {
    id: "engineering_cto",
    roleTitle: "CTO / VP Engineering",
    department: "Engineering & Architecture",
    strategicMetric: "Zero Data Scraping Lock-in",
    headlineClaim: "Honest HTTP crawlers, zero credential scraping.",
    corePainSolved: "Unlike black-box SaaS vendors requiring full Google Workspace or CRM admin tokens, Phiuto operates purely on public records, RFC-compliant HTTP traces, and public filings.",
    proofBadgeText: "200 OK · ETag & TLS Provenance",
    highlightedTarget: "Krone Retail Solutions",
  },
  {
    id: "founder_ceo",
    roleTitle: "Founder / CEO",
    department: "Executive Strategy",
    strategicMetric: "22h Saved per Rep / Week",
    headlineClaim: "Turn outbound into an autonomous, verified engine.",
    corePainSolved: "Scale your revenue engine without hiring armies of SDRs to manually browse LinkedIn. Focus senior sellers exclusively on warm, verified buying signals.",
    proofBadgeText: "Verified Decision Committee",
    highlightedTarget: "Aura Biopharma Nordic",
  },
] as const;
```

#### 3.3.3 Component Contract & Accessibility Invariants
* **WAI-ARIA Pattern:** `role="tablist"` with `aria-label="Target persona perspective"`.
* **Keyboard Roving TabIndex:**
  - `ArrowLeft` / `ArrowRight`: Moves focus and activates the previous/next persona.
  - `Home` / `End`: Jumps focus to the first/last persona.
  - Only the selected tab has `tabIndex={0}`; all others have `tabIndex={-1}`.
* **Coordination:** Emits `onPersonaChange(persona: PersonaLens)` to trigger coordinated micro-transitions in the parent layout (`RiseText` for headline, `KineticCounter` for metrics).

---

### 3.4 Innovation 4: Autonomous Verification Telemetry Scrubber (`VerificationTraceScrubber.tsx`)

#### 3.4.1 Architectural Purpose & Responsibility
Visualizes the 4 distinct execution stages of Phiuto's autonomous discovery engine. Provides an interactive horizontal scrubber with an inspectable telemetry payload box showing real HTTP response headers, ETag validation, and national registry citation proofs.

#### 3.4.2 Pipeline State Machine & Invariant Stages
```typescript
export interface TelemetryStage {
  step: 1 | 2 | 3 | 4;
  id: "register" | "crawl" | "signal" | "dossier";
  label: string;
  sublabel: string;
  durationMs: number;
  simulatedPayload: {
    status: number;
    protocol: string;
    endpoint: string;
    headers: Record<string, string>;
    verificationHash: string;
    extractedFacts: string[];
  };
}
```

```mermaid
stateDiagram-v2
    [*] --> Stage1_Register: Query National Database
    Stage1_Register --> Stage2_Crawl: Verify Entity Exists (Org #)
    Stage2_Crawl --> Stage3_Signal: Extract Fresh Hiring & Growth
    Stage3_Signal --> Stage4_Dossier: Synthesize Verified Proof
    Stage4_Dossier --> [*]
```

#### 3.4.3 Edge-Case Handling
- **Reduced Motion:** If `prefers-reduced-motion: reduce` is enabled, the auto-stepping timer is disabled, and the component remains purely manual.
- **Payload Sanitization:** All mock URLs strictly adhere to protocol-relative syntax (`//...`) to comply with `tools/guard/verify-build-output.sh`.
- **Keyboard Navigation:** Stepper supports `ArrowLeft`/`ArrowRight` key traversal.

---

### 3.5 Innovation 5: Tactile Magnetic CTA & Kinetic Counter (`useMagneticCursor.ts`, `KineticCounter.tsx`)

#### 3.5.1 Mathematical Spring Physics Model (`useMagneticCursor.ts`)
The magnetic cursor attraction uses a critically damped spring model:
$$F = -k \cdot (x - x_{\text{target}}) - c \cdot v$$
Where $k$ is the spring stiffness constant ($0.12$), $c$ is the damping coefficient ($0.75$), and attraction is active only within a threshold radius $R_{\text{threshold}} = 60\text{px}$.

```typescript
// frontend/src/hooks/useMagneticCursor.ts
"use client";

import { useEffect, useRef, useState } from "react";

export function useMagneticCursor<T extends HTMLElement>(radius = 60, strength = 0.35) {
  const ref = useRef<T>(null);
  const [offset, setOffset] = useState({ x: 0, y: 0 });

  useEffect(() => {
    const el = ref.current;
    if (!el || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    const handleMouseMove = (e: MouseEvent) => {
      const rect = el.getBoundingClientRect();
      const centerX = rect.left + rect.width / 2;
      const centerY = rect.top + rect.height / 2;
      const dist = Math.hypot(e.clientX - centerX, e.clientY - centerY);

      if (dist < radius) {
        const dx = (e.clientX - centerX) * strength;
        const dy = (e.clientY - centerY) * strength;
        setOffset({ x: dx, y: dy });
      } else {
        setOffset({ x: 0, y: 0 });
      }
    };

    const handleMouseLeave = () => setOffset({ x: 0, y: 0 });

    window.addEventListener("mousemove", handleMouseMove, { passive: true });
    el.addEventListener("mouseleave", handleMouseLeave);
    return () => {
      window.removeEventListener("mousemove", handleMouseMove);
      el.removeEventListener("mouseleave", handleMouseLeave);
    };
  }, [radius, strength]);

  return { ref, style: { transform: `translate3d(${offset.x}px, ${offset.y}px, 0)` } };
}
```

#### 3.5.2 Kinetic Counter Engine (`KineticCounter.tsx`)
* **Easing Function:** Quintic deceleration $f(t) = 1 - (1 - t)^5$.
* **Frame Rate:** Clamped to 60fps via `requestAnimationFrame`.
* **Invariant:** Under `prefers-reduced-motion: reduce`, the counter renders the final formatted value instantly ($t = 1.0$) with zero animation.

---

### 3.6 Innovation 6: Slide-Over Proof Audit Drawer (`ProofAuditDrawer.tsx`)

#### 3.6.1 Architectural Purpose & Responsibility
Allows prospects clicking any verified badge (e.g. `[Bolagsverket ↗]`, `[CVR Virk]`, `[Job Ad: Head of Sales]`) to inspect the deep public provenance record in a slide-over modal drawer, without leaving the page.

#### 3.6.2 WAI-ARIA 1.2 Modal Dialog Requirements
1. **Focus Trap:** When opened, focus moves to the first focusable element inside the drawer (`useFocusTrap.ts`). Tab keys cycle strictly within the drawer.
2. **Keyboard Dismiss:** Pressing `Escape` closes the drawer and returns focus to the initiating trigger button.
3. **Screen Reader Semantics:** Renders `role="dialog"`, `aria-modal="true"`, `aria-labelledby="drawer-title"`.
4. **Body Scroll Lock:** Freezes `document.body.style.overflow = "hidden"` while preserving scrollbar width to prevent layout shift.

---

## 4. File-by-File Implementation Plan

```
frontend/src/
├── components/
│   ├── AmbientFluidMesh.tsx            <-- Innovation 1: Vanilla WebGL fBm canvas
│   ├── LiquidGlassCard.tsx             <-- Innovation 2: Refractive glassmorphism card
│   ├── PersonaLensBar.tsx              <-- Innovation 3: Dynamic buying-committee lens
│   ├── VerificationTraceScrubber.tsx   <-- Innovation 4: 4-stage pipeline telemetry
│   ├── KineticCounter.tsx              <-- Innovation 5: Decelerated rolling counter
│   ├── ProofAuditDrawer.tsx            <-- Innovation 6: Accessible proof inspection drawer
│   └── ProofBadge.tsx                  <-- Reusable trigger badge for registry inspection
├── hooks/
│   ├── useMagneticCursor.ts            <-- Damped spring CTA attraction physics
│   ├── useFocusTrap.ts                 <-- Modal keyboard focus trap invariant
│   ├── useIntersectionVisibility.ts    <-- GPU RAF throttling hook
│   └── useReducedMotion.ts             <-- Centralized prefers-reduced-motion hook
└── lib/
    ├── personas.ts                     <-- Immutable persona definitions & metrics
    └── telemetryData.ts                <-- Stage execution mocks & verified hashes
```

---

## 5. Comprehensive Verification, Stress-Testing & Edge-Case Suite

To ensure these features maintain zero regressions and production-grade stability, we author a standalone verification script: the removed innovations check script.

### 5.1 Stress-Testing Test Cases

```mermaid
flowchart LR
    T1["Test 1: WebGL Teardown & Context Recovery"]
    T2["Test 2: Magnetic Math Boundary & NaN Invariant"]
    T3["Test 3: Persona Data Contract & Non-Empty Matrix"]
    T4["Test 4: Telemetry Monotonic Timestamps & Payloads"]
    T5["Test 5: Reduced Motion Instant Settlement"]
    T6["Test 6: 320px Viewport Anti-Overflow Audit"]

    T1 --> T2 --> T3 --> T4 --> T5 --> T6
```

1. **Test 1: WebGL Context Creation & Rapid Remount Stress Test:**
   - Emulates 50 rapid mount/unmount cycles of `AmbientFluidMesh`.
   - Asserts that all shader programs and buffers are deleted without orphan WebGL contexts remaining.
2. **Test 2: Magnetic Spring Physics Boundary Limits:**
   - Feeds extreme coordinates ($-\infty, +\infty, \text{NaN}, 10^6\text{px}$) into `useMagneticCursor` math.
   - Asserts output offset remains strictly clamped within $[-\text{radius}, +\text{radius}]$ and never returns `NaN`.
3. **Test 3: Persona Definition Integrity:**
   - Validates that every persona in `PERSONA_LENSES` contains non-empty role titles, valid metrics, and sanitized text.
4. **Test 4: Telemetry Data Invariants:**
   - Validates that all mock endpoints use protocol-relative URLs (`//`).
   - Asserts monotonic stage durations ($T_{n+1} > T_n$).
5. **Test 5: Easing & Kinetic Counter Convergence:**
   - Validates that `KineticCounter` mathematical easing strictly converges to target within 800ms.
6. **Test 6: 320px Mobile Screen Constraint:**
   - Validates that no component declares fixed widths $>300\text{px}$ without `min(Npx, 100%)`.

---

## 6. AI Devs Handoff Checklist & Gate Invariants

Before reporting any milestone complete, the implementing engineer (human or AI) must verify:

- [ ] **Typecheck Clean:** `cd frontend && npm run typecheck` exits with code 0 (zero errors).
- [ ] **ESLint Clean:** `cd frontend && npm run lint` exits with code 0 (zero warnings).
- [ ] **Production Build Clean:** `cd frontend && npm run build` compiles 11/11 pages statically.
- [ ] **Dead CSS Gate Clean:** `node tools/guard/check-dead-css.mjs frontend` finds 0 inline/media collisions.
- [ ] **Token Parity Gate Clean:** `node tools/checks/check-token-parity.mjs` verifies 100% token sync.
- [ ] **Comment Balance Clean:** `awk '{o+=gsub(/\/\*/,"&"); c+=gsub(/\*\//,"&")} END{printf "%d /* vs %d */\n",o,c; exit (o==c)?0:1}' frontend/src/app/globals.css` outputs identical counts.
- [ ] **Egress Baseline Gate Clean:** `bash tools/guard/verify-build-output.sh` confirms exactly 5 baseline hosts.
- [ ] **Zero Git Actions:** No `git commit`, `git add`, `git rm`, `git push`, or `git stash` executed.
