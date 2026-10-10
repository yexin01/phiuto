# Phiuto onboarding and navigation: diagnosis, evidence and plan

**Version 0.3 · 2026-10-05 · BUILT (phases P0 to P2 mostly landed, see §14); reviewed once by three independent agents.** Nothing under `frontend/` or `backend/` has been changed. This file is the only artefact. Nothing is staged or committed.

**Scope.** How a visitor finds, understands, tries and returns to Phiuto: the site's information architecture, global navigation, the route and naming model, the first-run and waiting experience of the live scout, what happens after results, and how we measure any of it.
**Out of scope.** Swedish-language UI (not assessed, see §12), visual language, tokens and component styling (owned by the design-rebuild session, see §11), the in-app agent (owned by the superagent session), backend changes beyond what is named as a dependency, legal text.

---

## 0. How we iterate on this

1. Read §1 (one screen). Answer the decisions in §10 with a line such as `D1 a, D2 fold, D4 b`.
2. I record answers in §13, revise the affected sections, bump the version and list what changed.
3. Nothing is built until D1, D2 and D3 are answered, and then one phase at a time (§9). Each phase ends at a gate you can check yourself.
4. If a finding is wrong or missing, add it under "Corrections" in §13 and I will re-verify it against the code.

IDs are stable: **F** findings (§3), **R** research findings (appendix A; §4 cites them), **D** decisions (§10), **P** phases (§9). Cite them when you reply.

---

## 1. The verdict on one screen

**What is wrong.** The product's front door is hidden, one word names five different things, and the trial dead-ends.

- The live scout is not in the header, the mobile menu or the footer. The home hero offers LinkedIn and a *mock* demo; the real scout first appears in a band near the bottom of the page (F01, F02).
- "Scout" means the live tool, the mock run, the explainer page, the brand idea and the engine's own UI. "Lead engine" means four things (F08). Sample and live are separated only by small print (F23).
- After results there is no next step, no history and no way back except one link shown once in the starting tab (F03). During the run there is no time expectation and no cancel (F10).
- The repo's own instruction files, README and PRODUCT.md still describe a two-page, LinkedIn-only site that no longer exists, so reviewers and agents push back on legitimate scout work (F21).

**What I recommend (§6).** A *try-first front door*: one primary action everywhere, "Try the scout"; LinkedIn becomes the clearly secondary "talk to the founder". Three rooms with one name each: **Product** (what it is), **Examples** (sample run, workspace preview, always labelled *Sample*), **Scout** (the live tool, always labelled *Live*). No auto-tour: one input first, teach in context, make the multi-minute wait the proof, and make the secret link a first-class, honest "account". Measure first with engine-side counters and five-person sessions, not A/B tests.

**What I will not do without you.** Add a form, an email capture, accounts, a pricing page or any claim with a number (D1, D5, D6 are yours). Touch visual styling, which belongs to the design session.

**Biggest unknowns.** I have not yet run the site in a browser this round (§12), so the mobile-menu defect (F09) is a code-level hypothesis. Nobody has measured a real run's duration or the funnel (there is no analytics), so no performance claim in this plan is first-party.

---

## 2. Brief: what I understood

| You said | I assumed |
|---|---|
| Improve the overall onboarding and navigation of the platform; improve or re-construct; research online; plan in a markdown doc to iterate | "The platform" is everything a seller meets: marketing site, sample demos, the live scout, and the workspace preview. Not the backend. |
| (not said) who onboarding is for | Primary user is the seller or founder at a small Swedish B2B team (PRODUCT.md). Investors and hosted clients are secondary journeys (§5). |
| (not said) how far "re-construct" may go | Open to restructuring routes and nav, but every departure from an ADR or hard rule is named as a decision, not slipped in. |

Correct anything here first; it changes the rest.

---

## 3. The platform today (verified against the working tree, 2026-10-05)

### 3.1 What exists

```mermaid
flowchart LR
  subgraph nav[Header today: Home, Product, Demos, LinkedIn]
  end
  H["/ home"] --> P["/product"]
  H -->|hero secondary| DS["/demos/scout (mock)"]
  H -->|BetaBand, deep scroll| S["/scout (LIVE)"]
  P -->|bands, bottom| S
  PS["/product/scout"] -->|Run Scout| S
  D["/demos hub"] --> DS
  D --> DL["/demos/lead-engine (workspace)"]
  DS --> DSR["/demos/scout/run"]
  DSR -->|small link| PS
  S -->|router.push| SR["/scout/run#token"]
  IL["/internal/lead-engine-demo"] -.same component, 0 inbound.- DL
  nav -.no link.-> S
```

Eleven page routes (counted from `page.tsx` files). Header: Home, Product, Demos, plus LinkedIn. Footer: Site, Product, Contact; "Scout" there goes to the *explainer*. Full table in appendix B.

### 3.2 Journeys today

| Journey | Today | Clicks to value |
|---|---|---|
| First-time visitor to first value | Intro plays ~3 to 4 s, hero offers LinkedIn or a mock, scroll to BetaBand, "Try the scout", chip, "Review the brief", "Confirm and scout", wait with no ETA | 3 clicks after a deep scroll, plus an unmeasured wait. Unreachable from the nav. |
| Returning visitor | Reopen the saved link, or land on a blank `/scout` form | 1 with the link, otherwise unrecoverable |
| Evaluator wanting proof first | Mock run (fixed result, chosen sample ignored), then 3 hops to the real scout | 2 to the mock result, 3 hops to the real tool |
| Invited or hosted client | CLI invite, vanilla engine UI; its key gate calls a removed endpoint; not deployed | Not demonstrable end to end |
| Investor or curious visitor | LinkedIn or `/product`; cannot run a scout without a website | 1 to LinkedIn |

### 3.3 Findings register

Severity is the audit's. "Verified" means a second reader or I re-read the cited code; others are single-analyst code reads (line numbers may shift: a peer is editing `Nav.tsx`, `page.tsx` and `globals.css` right now).

| ID | Sev | Finding | Evidence | Verified |
|---|---|---|---|---|
| **F01** | blocker | Live scout absent from header, mobile menu and footer; reached only via bands deep on `/`, `/product` and a button on `/product/scout` | `lib/site.ts:46-52,64-90`, `BetaBand.tsx:107`, `ContactBand.tsx:75-81` | yes |
| **F02** | blocker | Hero and header CTAs lead to LinkedIn or a mock, never the real scout | `app/page.tsx:186-197`, `Nav.tsx:161-170,273-282` | single reader; hero is being rewritten by the design peer |
| **F03** | blocker | No path after results: no next step, no history; the full link is shown once, in the starting tab only; the delete token sits in localStorage but nothing lists it | `ScoutRun.tsx:296-309,333,419-431`, `engineClient.ts:193-205` | single reader |
| **F04** | blocker | The scout cannot open: it needs `NEXT_PUBLIC_PRIVACY_URL`, no `/privacy` route exists, the notice is an unreviewed draft | `app/scout/live.ts:76,128`, `docs/security/FOUNDER-ACTIONS.md:12,27` | single reader; legal gate |
| F05 | major | Footer "The source graph" is a bare `#graph`; the id exists only on `/product` | `lib/site.ts:83`, `product/page.tsx:1045` | yes |
| F06 | major | Public Lead Engine page says "Internal preview. Not linked from the site"; same component as the unlisted route | `LeadEngineDemo.tsx:832-836` | yes |
| F07 | major | No bridge from demos to the real scout; chosen mock sample is ignored | `DemoNav.tsx:4-9`, `MockScoutRun.tsx:45` | single reader |
| F08 | major | Naming collisions: one label, many destinations; many labels, one destination | `lib/site.ts:81-82`, `DemoNav.tsx:7-8`, `DemoHub.tsx:56` | single reader |
| F09 | major | Mobile menu: fixed full-screen sheet nested inside a `backdrop-filter` ancestor, which becomes its containing block (may clip it). Focus is trapped and returned to the burger and Escape closes it, but the page behind is not `inert` and the bar burger keeps its two-line icon (the X is on the sheet's own close button) | `Nav.tsx:107-111,196-215,58-96` | structure yes (two readers); rendering **not browser-verified** |
| F10 | major | No time expectation or cancel on the run; documented engine ceiling is 20 min and EUR 4 (plan doc, not re-confirmed in code); "pause" only freezes the display | `ProcessView.tsx:176-185`, `backend/phiuto/api/public.py:37-173` | single reader |
| F11 | major | Intro overlay makes the page inert for ~3 to 4 s on first visit to `/` and `/product`; skip is small; no focus move | `Intro.tsx:29-33,195-201`, `lib/intro.ts:29-35` | single reader |
| F12 | major | "Review the brief" is easy to miss (appears below folded context, no focus move). "Adjust the brief" closes the read-back and keeps typed fields but needs a second Review click. The audit read the backend echo as the visitor's own typed fields rather than a reading of their site (`backend/phiuto/api/public.py:37-42`); one reviewer could not confirm that, so treat it as unverified and settle it in D13 | `ScoutEntry.tsx:280,324-344,352-363` | partly confirmed |
| F13 | major | No honest path for a visitor without a website or for a capacity-refused visitor; sample chips fill the field with real third-party domains (planhat.com, hallstaverkstad.se, einride.tech) and two more clicks start a real run on that site | `ScoutEntry.tsx:58-73,290-321`, `RunStatusBanner.tsx:36-47` | single reader |
| F14 | major | `/product` has no CTA until the bottom and does not link to its children; `/product/lead-engine` has no next step | `product/page.tsx:191-195,1075-1077` | single reader |
| F15 | major | Lead Engine workspace is a linear gated story: all `useState`, no URL state, refresh resets, six modals without focus management, a webhook test sends a real signed POST under a "nothing sent" banner | `LeadEngineDemo.tsx:689-723,910-1221`, `webhookDispatcher.ts:123-160` | single reader |
| F16 | major | Results first screen is dense; the top lead appears three times; the evidence drawer is wired only to the sources list | `Results.tsx:105-138`, `LeadViews.tsx:135-173` | single reader |
| F17 | major | Unsupported figures ("~N hours saved", 0.35 h per account), Sweden-only stage wording shown for every seller, emoji and caps labels | `dashboard/ExecutiveSummary.tsx:30-31,65-67`, `run/statusDerivation.ts:3-8,35-44` | single reader |
| F18 | minor | Sitemap lists `/demos/scout` and `/demos/lead-engine`, both `noindex`; `/scout` is in the sitemap and indexable whenever the engine URL is set (`SCOUT_LIVE`), before the privacy URL exists (`SCOUT_OPEN`); layout description says the scout is open unconditionally | `sitemap.ts:15-22`, `layout.tsx:36-37` | single reader |
| F19 | minor | No place indicator on `/scout` or `/scout/run`; `isCurrent` is a bare `startsWith`; DemoNav duplicates the global Demos item | `Nav.tsx:98-101`, `DemoNav.tsx:5-9` | yes |
| F20 | minor | 404 says "every page" and lists two; no scout, demos or contact | `not-found.tsx:9-22,105-109` | single reader |
| F21 | major | Documentation drift: README, AGENTS.md, PRODUCT.md, `.claude/CLAUDE.md`, the site-patterns skill and two agents say two pages and LinkedIn-only; ADR-0002's amendment says `/scout` is in the nav and footer (false) and omits `/demos/*`, `/product/*`; "ADR-0013" is cited for the scout but is the people-data ADR; no ADR records public mode | `ADR-0002:120-132`, `README.md:56-79`, `PRODUCT.md:33-40` | single reader; I confirmed the nav and README facts |
| F22 | major | Privacy notice Part C says "no local or session storage"; code stores a delete token in localStorage (under a hash of the share token) and uses sessionStorage (intro, dispositions) | `docs/legal/privacy-notice.DRAFT.md:382` (Part C), `engineClient.ts:193-215` | single reader |
| F23 | minor | Mock-versus-real is small print; four step vocabularies; mock reuses real domains as `/scout` chips; Conversations and Outreach panels carry no marker | `DemoHub.tsx:11-15,59`, `MockScoutDemo.tsx:10-14` | single reader |
| F24 | major | First-visit questions unanswered above the fold: audience, cost, owner, data handling; privacy appears only beside the scout button; footer has no privacy link | `ContactBand.tsx:62-92`, `ScoutEntry.tsx:230-241` | single reader |
| F25 | nit | Dead code (HeroGalley, InstantScoutSandbox, ScoutEngineBento and others unreferenced), Finder-style " 2" directories, peer overlap hazards | `docs/PRODUCT-DESIGN-REBUILD-PLAN.md:413-421` | single reader |

### 3.4 What is already planned or built elsewhere (so we do not duplicate)

- `docs/UX-USER-FRIENDLY-PROGRESSIVE-DISCLOSURE-PLAN.md` (in-product progressive disclosure: sample chips, calm progress, executive summary, 4-tab dossier). Largely implemented. **Adopt as is** for the run and dossier internals; **do not copy** its invented "hours saved" metric (F17).
- `docs/PRODUCT-DESIGN-REBUILD-PLAN.md` v0.2 (design peer): look, tokens, components. Decisions D1 a, D2 P3, D3 B, D4 seaglass are answered there. It explicitly leaves flow, step order, nav structure and route consolidation to this plan.
- The superagent session is spec-ing an in-app agent for `/scout` (see §11). Its spec file does not exist yet.
- Roadmap docs (`NEXT-GEN-ROADMAP-...`, `SALES-WORKFLOW-AND-EXPORT-...`, `docs/superpowers/specs/2026-10-04-*`) commit to future surfaces (continuous scout and watchlists, CRM integration, exports, sequences). The nav must leave room for them; most need accounts the repo does not have.

### 3.5 Constraints this plan must respect

**Hard.** No new npm dependencies (ADR-0001). No site route handlers, forms, accounts or email capture without an ADR superseding ADR-0002 decision 4. Roles-only public scout: never a named person (PRODUCT.md). No first-party performance numbers; anything illustrative is labelled so. The logo is binding. CSP allows `self` plus the engine origin only, so no third-party embeds. WCAG AA, skip link, focus rings, reduced motion, 44px touch targets. The scout shows as open only when engine URL and privacy URL are both set (`app/scout/live.ts:128`). Never commit, stage, branch; hard-stop paths need explicit approval. Backend public mode: no email, webhooks or accounts; documented limits of 5 starts per hour and 20 per day per address, one live scout per visitor, 3 global slots, 30-day retention, EUR 4 and 20 minutes (`docs/superpowers/plans/2026-09-28-phiuto-v1-public-scout.md:42`; code defaults in `backend/phiuto/hosting.py:71,138,308,446-448`; the 20 minute and per-address daily figures are documented but a reviewer could not confirm them in code); duration unmeasured.

**Soft.** DESIGN.md navigation rules (current page underlined, ink primary button, two-stroke menu icon) stay law until the design peer's Phase 0 amends them.

**Open or contradictory.** PRODUCT.md "LinkedIn-only CTA" versus the ADR-0002 amendment "two CTAs" versus code (D1). `/scout` indexing versus the founder's recommendation to stay `noindex` until privacy review. Fate of `/internal/lead-engine-demo` (D2).

---

## 4. What the research says

Eight angles were searched and every angle's top claims were re-fetched by a second agent. Full table in appendix A. Grades: **V** verified at the source, **P** partially (claim corrected below), **U** unchecked (lead only). Evidence quality is stated honestly: most conversion numbers come from vendors of the tools being sold, so **no percentage here is a target or a forecast**.

1. **Start with one input and avoid a mandatory tutorial.** One NN/g test (mobile apps, 70 participants) found no task-success benefit from tutorials (91% with, 94% without, n=35 per group) and tasks rated harder (R2-7, V). NN/g advises skipping up-front onboarding when possible (R2-8, U, lead only). Appcues, a vendor that sells tours, says almost none of the biggest 2025 to 2026 onboarding experiences use them (R1-6, V, opinion). None of this was tested on a product like this one.
2. **If guidance exists, make it opt-in and short.** Chameleon 2024 (about 300M interactions, vendor data): tours launched from a checklist show 64% completion against 33.5% across all tours; five-step tours 21.6% (R2-1, P). Completion is not defined on the page and is not comprehension; the sample is customers who chose to build tours.
3. **The wait will be most of the first-run experience, so design it.** (Whether it is the aha moment is a hypothesis for §8.) Showing the work during a wait raised perceived value in experiments (R2-14, U, 2011). Past 10 seconds users need to be told when it will finish, and NN/g pairs a percent-done indicator with a clear way to interrupt (R4-1, V), which is exactly the cancel gap in F10 and D9. Use stages and real counts, never a fake percent bar (R4-2 V, R4-14 U). Durations can be wrong: one user reported Perplexity Deep Research taking 5 to 20 minutes against the advertised 2 to 4, in the first day after launch (R4-10, V, anecdote, no run count). So state no fixed promise.
4. **Plan-before-run is the genre norm.** Gemini Deep Research drafts a plan the user edits or approves before a minutes-long run (R4-4, V). Smashing's agentic patterns name Intent Preview, in-run rationale, and an escalation path (R4-5, V; its numeric targets are proposals, not measurements).
5. **Leave-and-return needs a durable key.** The secret run URL is Phiuto's only account. It is a capability URL: high entropy, noindex, no-referrer, no third-party scripts on that page, stated expiry, visible delete (R5-1, R5-2 V). OWASP says never to store credentials in localStorage or sessionStorage (R5-4, V; written about session tokens, and a run link or delete token is analogous), so an opt-in does not remove the exposure. Without email, notification options are the tab title and an opt-in browser notification, not "we'll email you" (R4-9).
6. **Notice before input.** GDPR Art. 13 requires information when data is obtained (R5-6, U). ICO endorses a short layered notice with just-in-time notices (R5-7, V; UK guidance is persuasive, not binding in Sweden, and the Swedish position was not verified).
7. **Citations are not trust.** Reference links raised trust in AI answers even when invalid (R5-10, P, preprint, n=4,927). Show checkable snippets with retrieval date, not link chips. Verification is rare and costly in practice (R5-9, V), so surface the strongest evidence inline.
8. **Keep desktop nav visible; collapse only on phones; keep the CTA outside the menu.** NN/g (2016, 179 users, six content sites): hidden navigation cut discoverability by more than 20% and was used far less on desktop (27% against 48 to 50% for visible or combo); on phones hidden nav was used 57% of the time and combo 86% (R6-1, R6-2, V; content sites, not B2B tools). Peers run 6 to 9 items plus two CTAs (R1-7, U); Phiuto can run 2 to 3.
9. **Name things by what the visitor gets.** NN/g menu guidance: avoid jargon and cute labels (R6-4, U). Validate labels with a first-click test: a screenshot is enough for static headers (R6-10, R6-11 V); the effect size varies by study.
10. **Sample versus live must be a named state, not a footnote.** Stripe separates test and live and warns that a missing indicator should be read as live (R3-6, R3-7). We found no study of whether banners are noticed, so this rests on design reasoning.
11. **Ungated is a reasonable default here.** Navattic's own data: ungated demos show 6 points higher engagement and 7 points higher completion (R3-1, V, vendor, interactive demos not scouting tools), and a gate would break the no-form rule anyway. If a save or email ask ever arrives, put it after value (R3-2).
12. **At pre-seed, watching real runs is the cheapest signal.** Superhuman found mandatory 1:1 onboarding gave nearly 2x the activation of self-serve and took about three further years to replace in-product (R2-12, V, one company, a different product). Watching the first 10 to 20 runs, offered via LinkedIn, also respects the no-email posture. This is a judgement, not a proven ranking.
13. **Measure with what you already have.** A 5-point lift on a 20% baseline needs about 1,100 visitors per arm (about 2,200 in total, two-sided, 80% power), which at roughly 1,000 visitors a month is over two months of all traffic (R10-12, P, own arithmetic). Peeking inflated false positives to 26.1% in one simulated stopping rule (R10-13, V). One user finds about 31% of problems and five about 85%, and a single set of five can miss many (R10-10, R10-11, V). Cookieless analytics can fit the CNIL exemption only under listed conditions (R10-1, V), and the Swedish position was not verified (R10-8).
14. **Platform primitives cover most of it with zero dependencies.** `scroll-padding-top` for sticky headers (R8-2 V), native `<dialog>.showModal()` for modal overlays (R8-10 V), `inert`, disclosure navigation rather than `role=menu` (R8-6 V), `aria-current` from `usePathname` (R8-5 P), a polite live region for milestones and a pause control for moving content (R8-17), and the rule that `backdrop-filter` creates a containing block for fixed descendants, which likely explains F09 (R8-14: stated in the CSS Filter Effects Level 2 draft and listed by MDN; Chrome and Safari behaviour for `backdrop-filter` specifically is untested). Next.js's route announcer reads title, h1, then path but does not move focus (R8-3 V), so in-page step changes need their own announcement.

**Caveats that matter.** No benchmark exists for a no-login AI scouting tool, so activation numbers from accounts-based SaaS do not transfer (R2-4, R1 caveats). Peer homepage facts came through a summarising model and are leads to re-check in a browser. Two dropped or corrected items: R5-11 (Elicit accuracy, quote absent from page) is dropped; R1-1 overstated "free list before signup" (Explee's page only says each campaign shows its list before outreach; a card unlocks $30 credit).

---

## 5. Design principles (each traced to findings and evidence)

| # | Principle | Because |
|---|---|---|
| 1 | **One primary action everywhere: "Try the scout".** LinkedIn is secondary and always labelled as the founder. | F01, F02; R1-12, R6-2 |
| 2 | **One name per thing.** Scout (live), Sample run (mock), How Scout works (explainer), Workspace preview. | F08; R6-4 |
| 3 | **Sample and Live are named states in a fixed place.** | F06, F23; R3-6, R3-7 |
| 4 | **One input first. Teach in context. No auto-tour.** Any help is opt-in and at most three steps. | R2-1, R2-7, R2-8, R1-6 |
| 5 | **The wait is the proof.** Honest range, real counts, no fake percent, safe to leave. | F10; R4-1, R4-2, R2-14, R4-10 |
| 6 | **The link is the account.** Say so, make it keepable, make deletion visible, never promise email. | F03; R5-1, R5-2, R4-8, R4-9 |
| 7 | **Notice and limits before input.** | F04, F24; R5-6, R5-7, R5-8 |
| 8 | **Every dead end gets a next step** (404, refusal, closed scout, finished run, mock end). | F07, F13, F14, F20 |
| 9 | **Visible nav on desktop, CTA outside the phone menu.** | F09; R6-1, R6-2 |
| 10 | **Honest claims only.** No invented figures, no outcome promises, no named people. | F17; PRODUCT.md |
| 11 | **Learn from five real sellers before building more.** | R2-12, R10-10 |

---

## 6. Options considered

| | **A. Fix the front door** | **B. Try-first front door, three named rooms** (recommended) | **C. Home is the product** | **D. Audience-segmented entry** |
|---|---|---|---|---|
| Idea | Smallest change: add Scout to nav, repair links, relabel | A plus a route/naming model, Sample/Live states, run and results onboarding, returning-visitor path | The home hero *is* the scout entry; marketing below | Separate paths for sellers, evaluators, investors, hosted clients |
| Fixes | F01, F02, F05, F06, F19, F20 | All of F01 to F24 in phases | F01, F02, F07 | F13, F21 partly |
| Leaves | F03, F08, F10, F12, F13, F23 | F15 (workspace) deferred to P3; F04 stays a founder/legal gate | Risk: scout may be closed (F04), so hero shows a dead input; trust questions F24 unanswered | Over-engineered for current traffic; four doors for a product with one action |
| Effort | S | M, in three phases | M, but high coupling with the design peer's hero | L |
| Risk | Low; rework later | Low to medium; touches shared files, so sequencing matters (§11) | Medium to high; depends on D4/F04 | Medium; adds nav items we cannot defend |
| Evidence | Weak on its own: treats symptoms | R1-1, R1-6, R2-7, R4-4, R6-1, R3-6 | R1-1 supports the single input; R3-1 supports ungated | None specific |

**Why B.** A is a subset of B's first phase, so nothing is lost by starting there. C is attractive but the scout is currently gated by a privacy route that does not exist; a hero whose only control is disabled is worse than a clear "Try the scout" link. C becomes cheap later: if B lands, moving the single field into the hero is a small step. D answers a problem we cannot yet see (no analytics, no traffic data).

---

## 7. The recommended design

### 7.1 Information architecture

```mermaid
flowchart TD
  H["/ Home: the pitch + Try the scout"]
  P["/product: Product (what it is, how it works, the Scout and Workspace sections)"]
  E["/demos: Examples (Sample run, Workspace preview)"]
  ES["/demos/scout: Sample run"]
  EL["/demos/lead-engine: Workspace preview"]
  S["/scout: Scout, LIVE (or Opening soon)"]
  R["/scout/run#token: Your live run"]
  PR["/privacy (founder + legal)"]
  H --> S
  H --> P
  H --> E
  P --> S
  E --> ES --> S
  E --> EL --> S
  S --> R
  R --> S
```

**Routes (`routes` in `lib/site.ts` becomes the single source of truth).** Each entry carries `path`, `label`, `mode` (`marketing`, `sample`, `live`), `nav`, `footer`, `index`. Nav, footer, sitemap, 404 and the Sample/Live strip all derive from it, so F05, F18, F19 and F20 cannot recur.

| Route | Change | Why |
|---|---|---|
| `/` | Hero: primary "Try the scout", secondary "See a sample run"; one line under the CTA for no account, free beta, link is the key | F02, F24 |
| `/product` | Absorbs `/product/scout` and `/product/lead-engine` as sections; adds an early CTA; sub-routes become permanent redirects | F14, F08; D2 |
| `/demos` | Relabelled "Examples"; two cards named *Sample run* and *Workspace preview*, each tagged Sample | F08, F23 |
| `/demos/scout`, `/demos/scout/run` | Sample strip; honour the chosen sample; end-of-run CTA "Run it on your own site" | F07, F23 |
| `/demos/lead-engine` | Customer-facing sample strip replaces the internal banner; becomes the only copy; `/internal/lead-engine-demo` redirects here | F06 |
| `/scout` | First-class states: open, opening soon, at capacity, refused; each with an alternative action | F04, F13 |
| `/scout/run` | "Live run" strip, keep-link row, way back to `/scout` | F03, F19 |
| `/privacy` | New route, content owned by founder and legal | F04, F22 |

### 7.2 Global navigation

| Element | Spec |
|---|---|
| Items (desktop) | Logo (home), Product, Examples, the quiet founder link, and the primary button Try the scout, in that order. No "Home" item. Order identical on every page (WCAG 3.2.3). Labels are plain words: no arrows, no middle dots. |
| Primary CTA | Ink button to `/scout`. When the scout is not open the label is **See how the scout works** and the page says "Opening soon" plainly (derives from `SCOUT_OPEN`). |
| LinkedIn | A quiet text link "Talk to the founder" stays in the header (desktop), in the phone menu and on the 404, as ADR-0002 decision 3 requires; it is a text link, not a button, so the primary action stays single (D1b). Same place on every page (WCAG 3.2.3 Consistent Navigation; and 3.2.6 Consistent Help, which applies to help mechanisms repeated across pages and concerns relative order), repeated in the footer and on the `/scout/run` closing block. External links carry a new-tab cue. |
| Active state | `usePathname` with segment-aware matching; `aria-current="page"`; the current page is underlined, not recoloured (DESIGN.md). On `/scout` and `/scout/run` no text item is current; the mode strip carries the state. |
| Phone | Visible logo and the CTA button stay in the bar; only Product and Examples fold into a menu labelled "Menu". The sheet is a native `<dialog>` opened with `showModal()` (top layer escapes the `backdrop-filter` ancestor, gives inert background, Escape, focus). This departs from DESIGN.md's "full-screen sheet with the tagline at its foot" (the CTA stays in the bar); the DESIGN.md Navigation section needs amending and nobody owns that yet (D14). Do not build this until the P0 browser pass confirms F09. |
| Sticky | Slim sticky header with `scroll-padding-top` so anchors and focus never hide behind it (WCAG 2.4.11). On `/scout/run` the header does not compete with the run view. |
| Mode strip | One fixed-position strip under the header on sample pages ("Sample data, not a live run") and on `/scout/run` ("Live run"). Sentence case, no capitals (only `Stamp` may use them). Wording and styling are the design peer's; position and rule are ours. |
| Footer | Site (Product, Examples, Try the scout) · Product anchors (How it works, The pipeline, The system, The source graph with its real path) · Contact (Talk to the founder) · Privacy. One label per destination. |
| Labels | "Examples" is a hypothesis; test against "Demos" with a first-click test before shipping (§8). |

### 7.3 Onboarding flows

**A. First-time visitor → first value.** Home states the offer; the primary button leads to `/scout` in one click from anywhere. No tour, no modal, no required slides. The entrance animation must never block the page (design peer owns the look; the rule is: interactive underneath, Skip visible at once, focus not trapped).

**B. `/scout` entry.**
1. One field first. The notice stays before the button and in tab order (exists today). Add two lines of expectation under the field: what the scout does (reads your site, searches Nordic registers, job ads and the open web), how long (*"no fixed duration; it stops at a time and cost limit; safe to close the tab, your link brings you back"*; no minutes quoted until the founder signs off a number or one is measured), and what it will not do (no named people).
2. Brief step: after "Review the brief", move focus to the read-back and label it "Your brief as entered" (it is the visitor's own input, not a reading of their site, F12). One primary "Start the scout". "Adjust" edits in place instead of discarding.
3. Samples: replace the chips that start real runs on third-party sites with "See a finished example" (static result) next to "Run it on your site" (D4). This also gives a visitor with no website an honest path.
4. Not open, at capacity, refused, rate-limited: each state shows what happened, when to retry, and one alternative (sample run or the founder).

**C. The run page.**
- Top: "Live run" strip and a **keep-this-link row** (copy, "anyone with this link can see the run", "kept N days" where N is read from `RETENTION_DAYS` in `app/scout/live.ts`, never typed, and "Delete this run"). Shown on first arrival and always reachable.
- Default view: the approved brief becomes the run's checklist; stages with real counts ("Reading your site", "Checking registers", "Reading job ads", "Verifying evidence"); inspector on demand (exists: calm progress and inspector). No percent bar. Keep DESIGN.md's required label "Pause the scout's feed" but add the line "Display only; the scout keeps working" (F10). Any rename goes through the design peer.
- Tab title shows state; optional, opt-in browser notification on completion (Notification API, no dependency). We do not promise email.
- A polite live region announces milestones, not every event; the freeze control satisfies WCAG 2.2.2.
- Cancel needs a backend route that does not exist (D9). Until then, say so plainly.

**D. Results → next step.**
- First screen: best-first lead with its company, role, reason to call and one checkable evidence snippet; filters and board appear when the list warrants (F16). Remove the unsourced "hours saved" and any invented default fit (F17).
- Closing block: **Scout another site** · **Keep this link** · **Talk to the founder about a search built with you** (LinkedIn). That last line is the legitimate bridge to founder-assisted work.

**E. Returning visitor.** Phase 2: the keep-link row. Phase 3 (D5): an opt-in "Remember my scouts on this device" list on `/scout` (label, status, age; local only; one-click forget). Today the code deliberately stores only a *delete* token under a hash of the share token, so storage never holds the share token (`engineClient.ts:193-215`). A recent-scouts list must store share tokens, which reverses that design, and the CSP allows `script-src 'unsafe-inline'` (`next.config.ts`), so an XSS could read them (R5-4). It also needs the privacy notice's storage section corrected first (F22). This is a founder decision (D5), not a default.

**F. Hosted or invited client.** Not designed here. Today's invite flow depends on a vanilla UI whose key gate calls a removed endpoint, and it is not deployed. Until the founder decides the hosted-mode future (D8), the only supported route is "talk to the founder" → a search built with them.

**G. Examples and the workspace preview.** Naming: "Sample run" and "Workspace preview" are the visitor-facing names; "Lead Engine" survives only as the product name inside the Product page. Sample strip on every sample page; the sample run honours the chosen sample; the end of every sample ends with "Run it on your own site". For the workspace (F15), do not build a tour. If it stays as a preview, give it a persistent section shell with URL-per-section only when the roadmap's real sections are decided (D7); until then, fix the banner and add the sample strip.

### 7.4 What stays as is

The existing sample-chip mechanics, the privacy-notice-before-button, the calm progress and inspector split, the secret-link-in-fragment design, roles-only copy, `SCOUT_OPEN` gating, and the progressive-disclosure dossier plan.

### 7.5 Edges, risks and rollback

- **Redirects and SEO.** Folding `/product/scout` and `/product/lead-engine`, and retiring `/internal/lead-engine-demo`, uses the existing `removedRoutes` pattern in `next.config.ts` (not a hard-stop path). Ship them as **307 first**, switch to permanent only after a browser and crawler check, because browsers cache permanent redirects. The retired product routes are indexable today and have their own metadata; their content moves into `/product` sections with anchors, and `/product` keeps its canonical. A redirect from the unlisted internal route exposes that URL to crawlers; it is `noindex` and has no inbound links, so say so in the ADR. `/demos/*` stay `noindex`; drop them from the sitemap (F18).
- **Link previews.** One shared `opengraph-image` exists. `/scout` gets its own preview text derived from `SCOUT_OPEN`. `/scout/run` must never preview results; the token lives in the URL fragment, which is not sent to servers, and the route already sets `no-referrer` and `noindex`. Keep it that way.
- **`SCOUT_OPEN` is a build-time constant** (`app/scout/live.ts`). Flipping it needs a rebuild and deploy; the header label, `/scout` copy, sitemap entry and robots tag flip together. There is no kill switch short of redeploying: say so in the runbook, and make indexing follow `SCOUT_OPEN` plus founder review (D12), not the engine URL alone.
- **States the plan must cover on `/scout` and `/scout/run`:** engine unreachable, connection lost mid-run (SSE reconnect), link expired or deleted (30-day retention), stale tab after an engine restart (in-memory limiter), at capacity, refused, rate-limited, not open. Each gets plain words, what is kept, and one next step.
- **Keyboard and screen reader.** Next's route announcer does not move focus (R8-3). Explicitly manage focus when the brief read-back appears, when results arrive, and when an error replaces content; offer a visible "skip to results" on the run page; announce milestones in one polite live region.
- **Mobile run page.** Specify the run page at 390 and 320 px (inspector, lane meters, dossier), not just the header. Part of the P2 gate.
- **Rollback.** Each phase is independently revertible by file. Nav and routes changes land behind the single `routes` table so a revert is one file plus `next.config.ts`.
- **Verification without a test suite (ADR-0003: the build is the gate).** Add one in-pattern check, a route-table check script under tools/checks, asserting every route's nav, footer, sitemap and robots state is consistent with its `mode`, plus the redirect map. Never place it under `tools/guard`; wiring it into CI touches `.github/workflows`, a hard-stop path, so that is a separate approval.
- **ADRs.** One new ADR records the real route table, the CTA pair, public mode, and what it supersedes: ADR-0002 decisions 1 and 3 and the amendment's "unlisted and unlinked" line for the workspace preview. It also corrects the "ADR-0013" citations for the scout (that number is the people-data ADR).

---

## 8. Measurement and validation

**Plain summary.** There is no funnel today, only what the engine already counts as runs. Visit and contact clicks are not countable without a client script (D6). **Principle.** Count server-side first; keep third-party scripts off `/scout/run` where the URL is the credential (R5-1).

| Stage | Event | Where counted |
|---|---|---|
| Visit | Home or `/scout` viewed | Engine-side request count, or none until D6 |
| Setup | Brief previewed; run started (the denominator) | Engine (already sees both) |
| Aha | First lead opened with evidence visible | Needs a client event or an engine-visible fetch; decide in P3 |
| Completion | Run finished; time to first lead; time to finish | Engine |
| Habit | Same link reopened, or a second run, within 14 days | Engine |
| Contact | Click to LinkedIn | Not countable without client script; use "how did you hear / what were you trying to do" in the DM instead |

Activation benchmarks from accounts-based SaaS (23% to 34%) have a signup denominator and do not apply (R2-4). Define activation as *opened a verified lead's evidence*, and test it against return visits only once data exists (R2-5, R2-15).

**Qualitative loop (do this first, it is free).** Watch the first 10 to 20 runs with the founder present or by recorded call (R2-12). Run three rounds of five moderated sessions with real sellers, fixing between rounds; recruit round two from a different channel (R10-10, R10-11). First-click test on header screenshots: "where would you click to see an example? to try it on your own site?" with 5 to 8 sellers; use it to choose between "Examples" and "Demos" (R6-10, R6-11).

**Do not** A/B test copy or labels at this traffic (R10-12), stop a test when it looks significant (R10-13), run fake-door tests that promise unbuilt features (R10-16), or quote any vendor percentage as a target.

**Analytics decision (D6).** If you want pageview and CTA data on the marketing pages, a no-cookie tool with a plain script tag fits the no-dependency rule (Plausible, self-hosted Umami), but it needs an ADR, a CSP allow-list entry (nonce-based CSP would force dynamic rendering, R10-9), a privacy-note line, and a read of Swedish IMY/PTS guidance that this research could not obtain (R10-8). Vercel Web Analytics custom events are paid and its EU residency is unconfirmed (R10-5).

---

## 9. Phased roadmap

Each phase ends at a gate: `cd frontend && npm run typecheck && npm run lint && npm run build`, `bash tools/guard/guard.sh staged` before any commit (which you do), a live browser pass at 1440, 390 and 320 px, and `backend` tests only if `backend/` changed. Effort: S under a day, M a few days, L a week or more.

| Phase | Scope | Fixes | Files (proposed, after approval) | Effort | Gate in addition |
|---|---|---|---|---|---|
| **P0 Truth and quick fixes** (gated by your approval like every phase; needs the ADR but none of D1 to D3) | Live walkthrough to confirm F09; footer `#graph`; segment-aware `aria-current`; 404 derives from nav; Lead Engine banner copy; remove unsourced "hours saved"; `scroll-padding-top`; new ADR for the real route table and CTA pair, then one doc sweep | F05, F06, F09 (if confirmed), F17, F19, F20, F21, F22 (notice corrected before P2) | `lib/site.ts`, `Nav.tsx`, `Footer.tsx`, `not-found.tsx`, `LeadEngineDemo.tsx`, `scout/dashboard/*`, `globals.css` (one rule), docs | S | ADR written; docs no longer say two pages |
| **P1 Front door and naming** | Routes as single source of truth; nav and footer from it; Scout CTA gated by `SCOUT_OPEN`; vocabulary; Sample/Live strip; fold product sub-pages with redirects; retire the internal route; early CTA on `/product`; sitemap and meta derive from `mode` and `SCOUT_OPEN` | F01, F02, F07, F08, F14, F18, F23, F24 | `lib/site.ts`, `next.config.ts`, `Nav.tsx`, `Footer.tsx`, `app/page.tsx` (with the design peer), `app/product/*`, `app/demos/*`, `sitemap.ts`, `layout.tsx` | M to L (shared files with two peers) | First-click test passes on "Examples"; no route in `routes` unreachable in two clicks |
| **P2 Scout first run and wait** | Entry expectation lines; brief step focus and wording; samples replaced; first-class closed and refused states; run page keep-link row, tab title, live region, "Freeze"; results first screen; closing block | F03 (partly), F10, F11 (rule), F12, F13, F16 | `app/scout/page.tsx`, `ScoutEntry.tsx`, `ScoutRun.tsx`, `RunStatusBanner.tsx`, `Results.tsx`, `ProcessView.tsx` | M to L (depends on D9 backend) | Five-seller session round; wait copy contains no unsourced number |
| **P3 Return, workspace, measurement** | Opt-in recent scouts; engine-side counters; workspace shell if D7 says so; hosted onboarding if D8 says so; agent guide integration if D10 says so | F03, F15 | `ScoutEntry.tsx`, new local-store module, engine counters, `app/demos/lead-engine/*` | M to L | Privacy notice corrected first |

**Traceability.** F04: a `/privacy` page shell and footer link are built in P1 once the founder supplies the text; the opening itself is D12. F11: only a rule (§7.3 A) plus a check in the P2 gate; the look belongs to the design peer. F15: P3 and D7. F22: notice corrected in P0 before any P2 storage or notification work. F25: not ours (the design peer is removing dead code). F03: the keep-link row (P2) fixes the first half; the residual (a returning list) is D5b and is off by default.

**Dependencies outside our control.** `/privacy` route and legal review (F04) gate the scout opening at all. A public cancel route needs backend work (F10). Duration, cost per run and funnel are unmeasured, so P2 copy states only the documented ceiling.

---

## 10. Decisions required

Reply with letters. "Rec" is my recommendation.

| ID | Decision | Options | Rec |
|---|---|---|---|
| **D1a** | Primary CTA. ADR-0002's amendment says two CTAs; PRODUCT.md says LinkedIn-only; code shows LinkedIn first | **a** Try the scout primary, LinkedIn secondary (needs the new ADR and PRODUCT.md approval) · **b** keep LinkedIn primary · **c** equal weight | **a** |
| **D1b** | Where LinkedIn lives. ADR-0002 decision 3 puts it in the nav, mobile menu, contact bands, footer and 404 | **a** quiet text link in header, phone menu, 404, footer and closing block · **b** footer and closing block only (a second change beyond D1a) | **a** |
| **D2** | `/product/scout` and `/product/lead-engine` stubs | **fold** into `/product` with permanent redirects · **keep** and link them properly | **fold** |
| **D3** | Header labels (URLs stay `/demos`; only the label changes, and the page title and OG title follow the label) | **a** Product, Examples, Try the scout · **b** Product, Demos, Try the scout · **c** decide after a first-click test | **c**, default **a** |
| **D4** | Sample chips that start real runs on third-party sites | **a** keep · **b** replace with a static finished example plus "Run it on your site" | **b** |
| **D5** | Returning visitors. May the site store share tokens on the device? | **a** keep-link row only, never store share tokens · **b** opt-in device-local recent scouts in P3 (reverses the hashed-key design, widens XSS exposure, needs notice update) | **a** |
| **D6** | Analytics | **a** none, engine counters plus founder observation · **b** privacy-friendly script on marketing pages only (needs ADR, CSP entry, notice, IMY check) | **a** |
| **D7** | Lead Engine workspace future | **a** relabel and mark Sample only · **b** persistent shell with URL per section after roadmap decision · **c** retire from the public site | **a** now, **b** after roadmap |
| **D8** | Hosted and invited client onboarding | **a** out of scope, route through the founder · **b** plan a web onboarding after the hosted-mode decision | **a** |
| **D9** | Public cancel route for a run | **a** request backend work · **b** accept and say so | **a**, as a backend ticket |
| **D10** | Shared anchor and spotlight with the superagent session | **a** no tour; if the agent guides, it owns the primitive and we adopt it · **b** build one shared `data-agent-anchor` + Spotlight now | **a** (evidence says no auto-tour, R2-1, R2-7) |
| **D11** | Entrance animation | Design peer owns the look; confirm the non-blocking rule in §7.3 A | confirm |
| **D12** | Founder actions that gate launch | `/privacy` route and reviewed notice; index `/scout` only when `SCOUT_OPEN` and reviewed (FOUNDER-ACTIONS #9 says noindex until then); whether hosted mode is deployed | yours |
| **D13** | Is a real brief read-back wanted? PRODUCT.md says the scout interviews until assumptions are resolved; today's step echoes typed fields | **a** relabel honestly now ("Your brief as entered") · **b** build a real reading of the site first (backend work) | **a** now |
| **D14** | Who amends DESIGN.md Navigation (phone bar with CTA, active-state rule, mode strip)? The rebuild plan leaves nav structure to this plan | **a** design peer amends in its Phase 0 after our structure is approved · **b** this plan proposes the text | **a** |

---

## 11. Coordination with peer sessions

Messaged and agreed 2026-10-05: the superagent session (`phiuto-9e`) will touch nothing shared before both specs are approved, will not put CSS or tokens in `globals.css` until then, and will land `data-agent-anchor` edits *after* our scout-component changes (or in one agreed atomic window). It expects to own `frontend/src/app/scout/agent/*`, possibly a scout layout file, and a new backend `agent/` package.

| Area | Design-rebuild session | This plan | Superagent session |
|---|---|---|---|
| Look, tokens, components, signature moments, entrance look | **owns** | input only (placement of strips, states) | consumes `.sheet`, `.chip`, `.btn-*` |
| Flow, step order, first-run, copy of steps | input | **owns** | agent guide copy only |
| Nav structure, route model, redirects, sitemap | none | **owns** | none |
| `components/Nav.tsx`, `lib/site.ts`, `app/page.tsx`, `app/scout/*` | restyle **after** structure lands | structure first | anchors **after** our changes |
| the scout agent folder and a scout layout file | none | must not clash with the layout | **owns** |

Rule: shared files change in the order structure, then style, then anchors, each announced by message before the edit.

---

## 12. Honest limits of this draft

- **No live browser pass this round.** F09 (mobile sheet), 320px reflow, intro timing and real run durations are unverified. The walkthrough was deferred because it builds into the shared `frontend/.next` while peers edit and may run a dev server. It is the first task of P0.
- The working tree is mid-edit by two peers; line numbers may shift and the hero in F02 is being rewritten.
- Most findings are single-analyst code reads; the table marks which a second reader confirmed.
- Research: no benchmark exists for no-login AI scouting; vendor statistics are directional; peer-site facts came through a summarising model; the Swedish position on analytics (IMY/PTS) and EDPB's technical-scope guideline text could not be read; the workspace-IA and Nordic-localisation angles were dropped to stay within budget. Swedish-language UI for Swedish sellers is therefore **not** assessed (Goava, a Swedish peer, ships a Swedish interface: R1-10).
- Nothing here has been seen by a seller.

---

## 13. Decision log, corrections, iteration log

**Decisions:** none answered yet.

**Corrections:** none yet.

**Iteration log**

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-10-05 | First draft from audit (8 analysts plus synthesizer), research (8 angles, verified) and peer coordination. |
| 0.2 | 2026-10-05 | Independent review applied: D1 split (D1a/D1b) and LinkedIn kept as a quiet header link; wait copy carries no number; share-token storage made a founder decision (D5); D13 and D14 added; §7.5 edges, redirects (307 first), rollback and route-table check; citations calibrated (Superhuman nearly 2x, Perplexity anecdote, NN/g 31% per user, A/B arithmetic ~1,100 per arm, backdrop-filter source); code claims corrected (privacy notice path, F09 focus handling, chips fill the field, Adjust keeps fields). |

---

## Appendix A. Evidence table (curated; V verified, P partial with the corrected claim, U lead only)

| ID | G | Claim as it should be cited | Source |
|---|---|---|---|
| R1-1 | P | Explee's homepage names the website URL as the only input; a card is needed for $30 of credit; each campaign shows its lead list before outreach (not "free list before signup") | https://www.explee.com |
| R1-3 | V | Pancake frames its flow as Brief, Leads, Outreach, Slack | https://pancake.ai |
| R1-6 | V | Appcues (vendor): almost none of the biggest 2025 to 2026 onboarding experiences use traditional tours | https://www.appcues.com/blog/the-10-best-user-onboarding-experiences |
| R1-10 | V | Goava (Swedish peer) offers "Boka demo" and "Testa gratis" with a 7-day test and a Swedish interface | https://www.goava.com |
| R1-14 | P | Chameleon benchmark: self-serve tours complete far more than prompted ones; vendor data, undisclosed method | https://www.chameleon.io/blog/product-tour-benchmarks-highlights |
| R2-1 | P | Chameleon 2024 (about 300M interactions, vendor data): checklist-launched tours 64% completion vs 33.5% across all tours; five-step tours 21.6%; completion undefined on the page | https://www.chameleon.io/benchmark-report-24 |
| R2-4 | V | Lenny's survey (500+): mean activation 34%, median 25%, B2B enterprise 23%; denominator is users who finished signup | https://www.lennysnewsletter.com/p/what-is-a-good-activation-rate |
| R2-7 | V | NN/g (mobile apps, n=70): task success 91% with tutorials vs 94% without; ease 4.92 vs 5.49 (p=0.047) | https://www.nngroup.com/articles/mobile-tutorials/ |
| R2-12 | V | Superhuman: mandatory 1:1 onboarding; over 65% fully transitioned; nearly 2x activation vs self-serve; about 3 further years to build in-product onboarding | https://review.firstround.com/superhuman-onboarding-playbook/ |
| R3-1 | V | Navattic 2026: ungated 58% vs 52% engagement and 49% vs 42% completion (6 and 7 points); 66% of top demos have no form gate | https://navattic.com/report/state-of-the-interactive-product-demo-2026 |
| R3-6 | V | Stripe test mode separates simulated from live data | https://docs.stripe.com/test-mode |
| R3-7 | P | Stripe: absence of a test-data banner means assume live; banner colour not stated | https://docs.stripe.com/test-mode |
| R3-12 | P | NN/g cites a Nebraska study: willingness to wait about 3 times longer with a moving bar; secondary, sample not stated | https://www.nngroup.com/articles/progress-indicators/ |
| R4-1 | V | NN/g response-time limits: beyond 10 s users need to be told when it will finish | https://nngroup.com/articles/response-times-3-important-limits |
| R4-2 | V | NN/g: show an indicator for anything over about 1 s; percent-done for 10 s or more | https://www.nngroup.com/articles/progress-indicators/ |
| R4-4 | V | Gemini Deep Research drafts a plan the user revises or approves before the run | https://techcrunch.com/2024/12/11/gemini-can-now-research-deeper/ |
| R4-5 | V | Smashing 2026: Intent Preview, rationale, escalation; numeric targets are proposals | https://smashingmagazine.com/2026/02/designing-agentic-ai-practical-ux-patterns/ |
| R4-10 | V | One user reported Perplexity Deep Research taking 5 to 20 min against the advertised 2 to 4, in the first day after launch (anecdote, no run count) | https://uzyn.com/2025/thoughts-on-perplexity-deep-research-after-24-hours/ |
| R4-13 | V | Anthropic: agent runs are stateful, errors compound; resumption built in | https://www.anthropic.com/engineering/multi-agent-research-system |
| R5-1 | V | W3C TAG: capability URLs leak via Referer, logs, history, third-party scripts | https://www.w3.org/2001/tag/doc/capability-urls/ |
| R5-2 | V | TAG: at least 120 bits entropy, expiry, revocation, robots exclusion; fragment placement | https://www.w3.org/2001/tag/doc/capability-urls/ |
| R5-3 | P | Fragment placement avoids some Referer leakage; scripts can still read it | https://developer.mozilla.org/en-US/docs/Web/Security/Referer_header:_privacy_and_security_concerns |
| R5-4 | V | OWASP: URL-carried identifiers leak; "do not store ... any credential in localStorage or sessionStorage" (about session tokens; a single XSS exposes every token) | https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html |
| R5-7 | V | ICO: layered short notice plus just-in-time notices | https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/individual-rights/the-right-to-be-informed/what-methods-can-we-use-to-provide-privacy-information/ |
| R5-9 | V | NN/g diary study: verification of AI answers was rare and costly | https://www.nngroup.com/articles/generative-ai-diary/ |
| R5-10 | P | Reference links raised trust whether valid or invalid (n=4,927, preprint); do not claim differences by occupation | https://arxiv.org/html/2504.06435v1 |
| R6-1 | V | NN/g: hidden navigation reduced discoverability (179 users, 6 sites, 2016) | https://www.nngroup.com/articles/hamburger-menus/ |
| R6-2 | V | Mobile: hidden use 57%, combo 86%; desktop: hidden 27% vs 48% visible and 50% combo; hidden nav cut discoverability by over 20% | https://www.nngroup.com/articles/hamburger-menus/ |
| R6-9 | V | WCAG 2.4.5 needs more than one way to locate a page, except steps in a process | https://www.w3.org/WAI/WCAG22/Understanding/multiple-ways.html |
| R6-10/11 | V | First-click tests differed from live clicks by about 6 points on simple homepages (a best case); not comparable for hover menus; effect size varies by study | https://measuringu.com/do-click-tests-predict-live-site-clicks/ |
| R6-12 | V | Tree tests: median success 62% over 98 studies; 50+ participants to compare quantitatively | https://nngroup.com/articles/interpreting-tree-test-results/ |
| R8-2 | V | Next.js skips sticky elements when scrolling to a target; use scroll-padding-top or scroll-margin-top | https://nextjs.org/docs/app/api-reference/components/link |
| R8-3 | V | Next.js route announcer reads title, then h1, then path; does not move focus | https://nextjs.org/docs/architecture/accessibility |
| R8-6 | V | APG: disclosure pattern, not `role=menu`, for site navigation | https://www.w3.org/WAI/ARIA/apg/patterns/disclosure/examples/disclosure-navigation/ |
| R8-10 | V | Native `<dialog>` `showModal()`: top layer, inert background, Escape, Baseline since 2022 | https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/dialog |
| R8-14 | P | MDN lists filter, backdrop-filter and transform ancestors as containing blocks for fixed descendants; the Filter Effects Level 2 draft states it for backdrop-filter. Chrome and Safari behaviour for backdrop-filter untested here | https://developer.mozilla.org/en-US/docs/Web/CSS/CSS_display/Containing_block and https://drafts.csswg.org/filter-effects-2/ |
| R10-1 | V | CNIL audience-measurement exemption (per the section fetched) is conditional: audience measurement and A/B testing only, no cross-checking, last IP byte truncated, tracker lifetime 13 months | https://www.cnil.fr/en/sheet-ndeg16-use-analytics-your-websites-and-applications |
| R10-10 | V | Nielsen: one user finds about 31% of problems, five about 85%; three rounds of five beat one of fifteen | https://nngroup.com/articles/why-you-only-need-to-test-with-5-users/ |
| R10-12 | P | Own arithmetic, two-sided alpha 0.05, power 0.8: about 1,100 per arm (about 2,200 total) for 20% to 25%; the cited page did not show this scenario | https://www.evanmiller.org/ab-testing/sample-size.html |
| R10-13 | V | In Miller's simulated stopping rule (no real effect, tested after every observation) false positives reached 26.1%; not a general rate | https://www.evanmiller.org/how-not-to-run-an-ab-test.html |

Dropped: R5-11 (quote absent from the cited page). Unchecked items are in the working digest, not cited here.

## Appendix B. Route inventory

| Route | Purpose | Indexable | In nav | In footer | Inbound | Notes |
|---|---|---|---|---|---|---|
| `/` | Pitch | yes | Home | Site, How it works | many | Intro plays on first visit |
| `/product` | Detail | yes | Product | Site, anchors | 6+ | No CTA until the bands |
| `/product/scout` | Scout explainer | yes | no | Product | 2 | Button "Run Scout" to `/scout` |
| `/product/lead-engine` | Workspace explainer | yes | no | Product | 1 | Thin; no scout CTA |
| `/scout` | Live entry | only if `SCOUT_LIVE` | no | no | about 4 | Disabled unless privacy URL set |
| `/scout/run#token` | Run and results | noindex, no-referrer | no | no | 1 programmatic | Recovery links to `/scout` |
| `/demos` | Demo hub | yes | Demos | Site | 4 | Two cards |
| `/demos/scout` | Mock scout | noindex, but in sitemap | no | no | 4 | Chosen sample ignored |
| `/demos/scout/run` | Mock run | noindex | no | no | 1 | Fixed result |
| `/demos/lead-engine` | Workspace demo | noindex, but in sitemap | no | no | 3 | Same component as internal |
| `/internal/lead-engine-demo` | Unlisted preview | noindex | no | no | 0 | Duplicate |
| `robots`, `sitemap`, `opengraph-image`, 404, errors | Conventions | n/a | n/a | n/a | n/a | 404 lists only Home and Product |

Redirects: `/company`, `/investors`, `/identity`, `/waitlist` to `/` (`next.config.ts:98-103`). Missing: `/privacy`.

## Appendix C. Method

Audit: eight read-only analysts (routes and links, nav components, marketing CTAs, scout first run, demos and workspace, backend modes, authority and constraints, prior plans) merged by a synthesizer that re-read the code behind disputed or single-source findings. Research: eight angles (peer teardown, activation evidence, try-before-signup, long-running AI jobs, trust and no-account access, navigation and IA, accessibility primitives, measurement), each re-checked by a second agent that re-fetched the top claims. An earlier attempt of both workflows was lost to a session limit and rerun leaner. No live browser pass (§12).

---

## 14. Build status (2026-10-05, after "go")

Built under the recommendations in §10, because the founder said to do everything suggested. Nothing is committed or staged. Gate on the default build: typecheck, lint and production build green (14 static pages). Browser-checked on a production build at 320, 390 and 1440 px, in both the closed state and an open state with the engine stubbed.

**Built**
- Route model: `routeTable`, `navItems`, `footerColumns`, `scoutActionLabel` in `lib/site.ts`; sitemap and 404 derive from it; footer `#graph` fixed (F05, F19, F20).
- Header: Product, Examples, quiet "Talk to the founder", primary scout button (label follows `SCOUT_OPEN`); segment-aware `aria-current`; the phone sheet moved out of the `backdrop-filter` element (now fills the viewport, measured), page behind is `inert`, focus returns to the menu button (F01, F02, F09).
- `/product` holds the scout and workspace sections with an early CTA; the three stub routes were deleted (F14, F08).
- Sample and Live strip on every `/demos/*` page and on the run page (F23); the Lead Engine banner no longer says "Internal preview" and is honest about the one real request, the webhook test (F06). The sample run honours the chosen seller and uses fictional companies (F07); its timer stall (the run never finished for normal users) is fixed.
- `/scout`: expectation lines with no number, read-back with focus and honest wording, chips that started real runs replaced by a sample-run link, alternatives when closed or refused (F10, F12, F13). Indexing and the root description follow `SCOUT_OPEN` (F18).
- Run page: retention line from `RETENTION_DAYS`, tab title shows state, "What next?" block after a finished run (F03 partly). "Hours saved", "TOP PRIORITY THIS WEEK" and the default 90% fit removed (F17).
- Home hero: primary "Try the scout", secondary "See a sample run", no-account line and a founder link (F02, F24 partly).
- ADR-0020 written; README route table and ADR-0002 pointer updated (F21 partly).

**Not done, and why**
- **Redirects** (307) for `/product/scout`, `/product/lead-engine` and `/internal/lead-engine-demo` are in `next.config.ts` and verified; switch to permanent only after a pass over the live site.
- `/privacy` route (founder and legal text), PRODUCT.md, `.claude/CLAUDE.md`, the site-patterns skill and two agents (still say two pages): need the founder's approval.
- Backend items: cancel route (D9), engine-side counters (D6), real brief read-back (D13). Remembered scouts (D5b), workspace shell (D7b), DESIGN.md Navigation amendment (D14), route-table check script, CI wiring: left open.
- Two repo checks fail for reasons outside this work: `check-token-parity` (the design peer's token changes) and `check-ux-progressive-disclosure` (its first test fails on the status derivation, which was not touched).
