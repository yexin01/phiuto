# Phiuto product design: rebuild plan

**Version 1.0 · 2026-10-07 · Phases 0 to 6 built and closed (see the close-out at the end).** Written at v0.2, when nothing under `frontend/` had been changed. Files added: this document, [`design-rebuild/baseline/`](design-rebuild/baseline/) (six "before" screenshots) and [`design-rebuild/comps/`](design-rebuild/comps/) (the hero comp and its fonts).

**Scope.** Visual language, signature moments, component system and surface design for the site (`/`, `/product`, `/demos`) and the scout app (`/scout`, `/scout/run`).
**Out of scope.** Onboarding flow and navigation structure (another session owns them, see §10), copy claims, the backend and its vanilla engine UI (being retired in favour of `/scout`), dependencies and CI.

**Authority.** [`PRODUCT.md`](../PRODUCT.md) and [`DESIGN.md`](../DESIGN.md) stay the law until a decision below changes them. This plan proposes edits to both; it does not override them.

---

## 0. How we iterate on this

1. Read §1 (one screen), then answer the decisions in §2. A reply like `D1 a, D2 P3, D3 B` is enough.
2. I record your answers in §11, revise the affected sections and bump the version.
3. Building starts only after D1 to D3 are answered, one phase at a time (§8). Every phase ends at a gate you can check yourself.
4. If something here is wrong or missing, put it under "Corrections" in §11 and I will revise.

---

## 1. The verdict on one screen

**What is wrong.** Less a taste problem than an authority problem. Three design worlds ship together and nothing says which one is law:

| Where | What it says the product looks like |
|---|---|
| `DESIGN.md` | "The Checked Proof": white paper, pencil-blue marks, no gradients, no glass |
| `lib/tokens.ts` header comments | The same Checked Proof, pencil blue |
| `lib/tokens.ts` values and `globals.css` | Deep seaglass green on warm cream `#fbfbf9` |
| `docs/FRONTEND-DESIGN-INNOVATIONS-AND-ITERATION-PLAN.md` and the home page | "Seaglass luxury": WebGL mesh, liquid-chrome logo, glass cards, a floating sandbox |

The result: the home hero is the category default (text left, object right, pill badge, tick list, arrow button), and the one idea that is Phiuto's own, evidence drawn as marks on claims, has been pushed to the second screen. The scout app looks like the marketing site. The newest components carry unlabelled "verified" demo data and a leaked implementation label ("3D LIQUID MOLTEN CHROME") visible in the hero.

**What I would do.** Direction B (§6): keep the Checked Proof as the spine, because it is the only idea in the repo that is both ownable and true to the product. Repair the palette so "checked" and "cut" are legible to everyone (P3, §7.2). Rebuild the hero as a lead being checked, in which a claim is cut. Give the scout app its own dense working treatment. Use the reference repos for three product-true moments rather than as a second identity. No new dependencies.

**What I will not do without you.** Touch the logo, add any call to action other than LinkedIn, or present a number as real.

---

## 2. Decisions

**Answered 2026-10-05:** D1 **a**, D2 **P3**, D3 **B**, D4 **seaglass**. **Still open:** D5, D6, D7. Until you answer them I proceed on my recommendation: D5 the canonical headline, in the comp only; D6 = 1 (Phases 0 to 2); D7 = no canvas on the hero.

| ID | Decision | Options | My recommendation |
|---|---|---|---|
| **D1** answered: **a** | The liquid effect from [liquid-logo](https://github.com/collidingScopes/liquid-logo). `PRODUCT.md` says the logo is binding and never restyled; the hero currently renders it as a 440px liquid-chrome object | **a** Logo stays flat everywhere; the plasma technique is reused only for the completion "seal" (optional, last). **b** Liquid logo stays as the hero object; I amend the Logo Rule in `PRODUCT.md` and `DESIGN.md`. **c** Drop the liquid effect entirely | **a**. The effect then lives where it means something (a verified seal) and the logo rule survives. If you want **b**, say so and I will write the rule amendment |
| **D2** answered: **P3** | Palette | **P1** restore pencil blue on white (as `DESIGN.md`). **P2** ratify seaglass as shipped. **P3** pine-black ink and white paper, pencil blue/cut red/yellow for meaning, seaglass retired as a meaning colour | **P3**, see the numbers in §7.2. P2 fails on colour-blind legibility and AA |
| **D3** answered: **B** | Direction | **A** restore only. **B** rebuild on the Checked Proof. **C** new dark "instrument" world built from the references | **B**, see §6 |
| **D4** answered: **seaglass** | Logo tile colour. `PRODUCT.md` and `PhiutoMark.tsx` say brand red `#ec3013`; the shipped tile is seaglass `#1a5048` | red (as documented) or seaglass (amend the docs) | Red. A binding rule broke silently; either restore it or change it on purpose. Your call, but it should be a decision. **Consequence of seaglass:** the docs get amended in Phase 0 (§8) |
| **D5** open | Hero headline. Shipped: "Find the companies and people worth calling." Canonical line (`PRODUCT.md`): "Every seller deserves a scout." The public product is roles-only, never a named person, so "people" over-promises | keep shipped / canonical / other | Hand to the copy pass (`copy-auditor`); design works with either |
| **D6** open | First build slice | **1** Phases 0 to 2 (reconcile, foundations, home). **2** Also the scout app (Phase 3) now | **1**. The scout app is being reworked by the onboarding session; wait for its spec |
| **D7** open | WebGL policy | At most one canvas per page, desktop only, never on first paint, static fallback. Or none outside the entrance animation | At most one, and only if D1 = a. Otherwise none |

---

## 3. Where the product is today (evidence)

### 3.1 Baseline screenshots (dev server, 2026-10-05)

| View | File |
|---|---|
| Home, first screen, 1440 | [home-fold.jpg](design-rebuild/baseline/home-fold.jpg) |
| Home, sandbox card | [home-y820.jpg](design-rebuild/baseline/home-y820.jpg) |
| Home, 390 | [home-m.jpg](design-rebuild/baseline/home-m.jpg) |
| Product, first screen | [product-fold.jpg](design-rebuild/baseline/product-fold.jpg) |
| Scout entry (engine not connected) | [scout-fold.jpg](design-rebuild/baseline/scout-fold.jpg) |
| Demo run at 6 s | [demo-run.jpg](design-rebuild/baseline/demo-run.jpg) |

### 3.2 Findings

| # | Severity | Finding | Evidence |
|---|---|---|---|
| F1 | Critical | No single source of truth for the look (the table in §1) | `DESIGN.md` frontmatter vs first `:root` block of `globals.css` vs `tokens.ts` header |
| F2 | High | The "one colour, one meaning" law is broken by the shipped palette. Deep seaglass "checked" is only ΔE 19 from the ink (indistinguishable as a mark) and ΔE 28 from "cut" red under protanopia (pencil blue: 73 and 98). The accent `#3a8878` is 4.08:1 on the page, below AA for text | §7.2 table; used as text in `app/scout/dashboard/ExecutiveSummary.tsx:57` |
| F3 | High | Logo rule broken twice: tile is no longer brand red, and the hero restyles the glyph as liquid chrome | `PRODUCT.md` Brand Commitments; `app/page.tsx:283`; `PhiutoMark.tsx:7` comment still says red; every screenshot |
| F4 | High | The hero is the category default and hides the signature. The check pass (`HeroGalley`) sits at `app/page.tsx:333`, below the sandbox | `app/page.tsx:166-293`; [home-fold.jpg](design-rebuild/baseline/home-fold.jpg) |
| F5 | High | Trust leaks in the newest components only. `InstantScoutSandbox`, `VerificationTraceScrubber` and `BetaBand` contain no "Illustrative" label while showing "Verified proof", an org number and "450+ Staff (+14% YoY)". The older components (`ResultStats`, `OutputViews`, `HeroGalley`) are labelled correctly. `PersonaLensBar` (unused) carries "3.4x Discovery Conversion" and "22h Saved per Rep / Week" | grep count of "illustrative" per file; [home-y820.jpg](design-rebuild/baseline/home-y820.jpg) |
| F6 | Medium | Patterns `DESIGN.md` bans are back: lines matching `uppercase` 44, ` · ` 29, `→` 10, `gradient(` 13, `backdrop-filter` 8 (counts include comments) | grep over `frontend/src` |
| F7 | Medium | Home stages eight product demonstrations saying one thing in different costumes: `HeroGalley`, `InstantScoutSandbox`, `VerificationTraceScrubber`, `ProcessFlow`, `ScoutEngineBento`, `ResultStats`, `OutputViews`, `SourcesMarquee` | imports in `app/page.tsx` |
| F8 | Medium | The scout app has no look of its own. Entry is the marketing layout with an empty right half. The unconnected state stacks "Opening soon", "privacy notice hasn't been published", a disabled button and a red error. The demo run at 6 s shows one active stage and an empty panel | [scout-fold.jpg](design-rebuild/baseline/scout-fold.jpg), [demo-run.jpg](design-rebuild/baseline/demo-run.jpg) |
| F9 | Medium | Styling makes any redesign cost "touch every file": 2,106 lines containing `style={{` across 124 TSX files; type roles re-declared per page (home `H2/LEDE/PULL/CAPTION`, scout `H1/LEDE/H2/NUMERAL/STEP`); colours kept in three places (CSS, TS, SVG data URIs) | greps; `tokens.ts` header |
| F10 | Medium | 2,933 lines of showpiece components were added on 2026-10-04. `LiquidGlassCard` (148) and `PersonaLensBar` (214) are unused; the rest appear only on `/` | usage map (§7.7) |
| F11 | Low | Docs drift: "two public pages" vs 11 page routes. `/demos/lead-engine` says "Internal preview. Not linked from the site" and the footer links it; its copy ("a hundred agents", "SDR", "Reach out") contradicts the positioning | route list; screenshot captured 2026-10-05 |
| F12 | Unverified | The hero WebGL (`AmbientFluidMesh`, `LiquidMetalLogo`) did not render in headless capture: the DOM held two canvases, neither the hero's, and the flat fallback showed. Its look, GPU cost and mobile cost are unmeasured | needs one headed-browser pass before D1 is final |

### 3.3 What is good and stays

- The two-voice type system: Literata sets claims, Schibsted Grotesk is the checker.
- The mark grammar and `components/Proof.tsx` (`Claim`, `SideNote`, `Endnotes`, `Stamp`, `Tick`).
- The bought-list-queried section: the clearest explanation of the problem anywhere on the site.
- `ProcessFlow`, the live-scout drawing rules, reduced-motion handling, skip link, focus rings, 44px touch targets.
- Strict CSP, zero new dependencies, static prerender.
- The voice: "A lead is not a row. If we can't verify it, we say so."
- **320px is clean.** Measured on `/`, `/product`, `/scout`, `/demos`: `scrollWidth` 305 against 320. The old note that `/product` overflows by 13px is stale.

---

## 4. Constraints that shape every option

- **No new npm dependencies** (frozen since 2026-09-09). Runtime deps stay `next`, `react`, `react-dom`. Anything from the reference list that needs three.js, framer-motion, gsap or Tailwind has to be re-implemented in raw WebGL, canvas, SVG, CSS or React hooks.
- **Strict CSP**: scripts, styles, fonts and images from the site's own origin only. Rules out CDN-loaded helpers (e.g. html2canvas in liquid-glass-js) and remote HDR maps (shadergradient).
- **LinkedIn is the only call to action.** No forms, no signup.
- **No first-party numbers.** Anything illustrative is labelled "Illustrative" beside the figure.
- **Logo**: the pixel "gather" glyph, never redrawn, restyled or animated as a material (D1 a). Its tile is deep seaglass `#1a5048` (D4), and that is the only seaglass left in the system.
- **Public scout is roles-only**: never a named person, a profile link or a personal email.
- **Accessibility floor**: body text AA, visible focus, reduced motion respected, 44px touch targets, content never depends on colour alone (WCAG 1.4.1).
- **Static site**: every route prerenders; no browser-only API during prerender.
- **Git**: I do not add, commit, push or branch. You land history.

---

## 5. Research

### 5.1 The reference repos you listed

Read from shallow clones (source, licence files and `package.json`), not from READMEs.

| Source | Licence (read from the repo) | What it really is | Usable here? | Take | Do not take |
|---|---|---|---|---|---|
| [react-three-fiber](https://github.com/pmndrs/react-three-fiber) | MIT | React renderer for three.js | **No.** Needs `three` and zustand (freeze) | The idea behind `frameloop="demand"`: run `requestAnimationFrame` only when something changed | Any three.js scene |
| [liquid-glass-js](https://github.com/dashersw/liquid-glass-js) | MIT | `html2canvas` snapshot of the body becomes a WebGL texture; a fragment shader refracts and blurs it behind a shape | **Not as-is.** html2canvas loads from a CDN (CSP), the snapshot goes stale, buttons are plain `div`s, no reduced-motion handling | The optics: `refraction = normal × (base + e^(−d·edge) + e^(−d·rim))`. Rebuilt as a CSS rim, no snapshot | The library |
| [shadergradient](https://github.com/ruucm/shadergradient) | MIT (`packages/*/package.json`, README; no root LICENSE file) | three.js `MeshPhysicalMaterial`, vertex noise displacement, three-colour mix; HDR maps fetched from github.io | **Not as-is** (three, R3F, remote HDR) | A 2D fbm-warped gradient and the four-sample seamless loop; the `useInView` gate | Use as a page background (§5.4) |
| [skiper-ui](https://github.com/nischayhq/skiper-ui) | **None.** README: "educational purposes… a clone" | Landing-page clone (Tailwind, motion) | **Do not copy code.** No licence means all rights reserved | Ideas only: View Transitions theme reveal, pointer-tracked light on a card | Any code |
| [VengeanceUI](https://github.com/Ashutoshx7/VengeanceUI) | MIT (some parts are ports; upstream licences unverified) | About 140 Tailwind, framer-motion, gsap, three components | **Per component.** `border-beam` (56 lines), `highlight-grid` and `glow-border` convert to plain CSS | A light travelling a border; a hover highlight that glides between cells | `liquid-ocean`, `liquid-text`, `wave-grid`, `scroll-dissolve` and others needing three or gsap |
| [liquid-logo](https://github.com/collidingScopes/liquid-logo) | MIT; the shader started from XorDev's "Plasma" tweet, whose own licence I could not verify | Vanilla WebGL1; a 16-iteration plasma fragment shader masked by a logo's alpha (310-line shader, 366-line `main.js`) | **Yes**, as vanilla GLSL. Needs what it lacks: DPR cap, offscreen pause, reduced motion. Strip dat.GUI, Font Awesome, Google Fonts, umami | The plasma, the edge-detect rim, half-resolution rendering | The logo-mask use, if D1 = a |
| [animmasterlib.dev](https://animmasterlib.dev) | Paid ($4.99 / $8); terms keep IP with the vendor | Zip of 300 showpiece components, unnamed video previews | **No.** Nothing to copy lawfully | Nothing | |
| [styles.refero.design](https://styles.refero.design) | No reuse licence found | Catalogue of 2,000+ design systems extracted from real sites | Reference only; fonts are commercial | The roles and restraint logic below | Hex values (Linear and Ramp both list `#e4f222`, which looks like an extraction error) |

You said to feel free to copy anything. For MIT code that is fine with the copyright notice kept; I will add a new third-party notices file under docs/ (not yet created) and a header comment in any ported file. For skiper-ui and animmasterlib the author has not granted that right, so I will re-implement ideas and copy nothing.

### 5.2 Refero entries worth learning from

Each was opened by the research pass; the lesson is the same across them.

| Style | What it does | Lesson for Phiuto |
|---|---|---|
| Ramp | Near-monochrome, one chartreuse "only where money moves", single weight, hairlines instead of shadows | Colour only where state changes. That is our palette law |
| Perplexity | Parchment `#faf8f5`, teal only on fills and selected states, 900px column, no gradients | Also the cream lane (see §5.4) |
| Slash | Near-black, 88px didone serif, one copper accent; the only gradient is a chart line | One accent, one gradient, both functional |
| Ventriloc | 95% achromatic; accent as underline or highlight; alternating bands instead of dividers | Highlight as a marker, which is our "reason to call" |
| Era | Parchment, headlines at weight 380, lining and tabular numerals forced for data | Figures need a typographic rule |
| Browserbase | Huge tight headlines plus tiny metadata labels | Good hierarchy; we cannot use its uppercase labels (`DESIGN.md` bans them) |
| Column, Intercom | Navy structure with mono data; cream with weight 300 and one violet | Restraint is the through-line |

### 5.3 The market (what the second research pass found)

`[V]` opened by the research pass; `[I]` inferred or from a secondary source. I re-checked the Unify, Origami and Hebbia first screens myself against its screenshots.

- **Heroes.** `[V]` Unify: heavy serif "Outbound agents for every rep" over a blurred photo with a prompt box. `[V]` Origami: serif H1, one "enter your website" field, "Approve with a click". `[V]` Hebbia: dark, all-caps serif over a 3D render. Attio (centred headline over a floating window) and Clay (3D clay) are the patterns to avoid. Claims the pass made about Origami's lead table and Hebbia's "WHO TO CALL / TIMING / THE RISK" output I have not re-checked.
- **Agent onboarding converges.** `[V]` Gemini and ChatGPT deep research show an editable plan with a start gate, then live progress you can interrupt ([Gemini](https://support.google.com/gemini/answer/15719111), [ChatGPT](https://help.openai.com/en/articles/10500283-deep-research-in-chatgpt)). `[I]` [agentic-ux intent preview](https://agentic-ux.com/patterns/intent-preview): plans readable in 30 seconds, with a "will not do" line.
- **Citations.** `[V]` Perplexity labels source quality ([help](https://www.perplexity.ai/help-center/en/articles/20260806-understanding-source-labels)); OpenAI admits "weakness in confidence calibration" ([deep research](https://openai.com/index/introducing-deep-research/)). `[I]` Attach citations to the claim, not the paragraph, and make unsourced text visibly unsourced ([multigrid](https://multigrid.ai/learn/citation-ux)). Prefer "two records match" to "82% confident" ([Mabellini, 2026-09-24](https://www.andreamabellini.com/2026/09/24/designing-for-ai-agents-ux-patterns-that-actually-work/)).
- **Trends.** `[V]` A Creative Boom April 2026 survey of exhausted trends lists glass, gradients, bento and motion for its own sake ([summary](https://en.grafisify.com/10-design-trends-creatives-are-exhausted-by-in-2026/)). `[I]` Bento is called "v0's default output"; WebGL and blob heroes rarely ship in B2B. `[V]` At least 6 of 21 trending Refero styles describe themselves as paper, parchment or cream.
- **Sweden.** `[I]` (consultancy sources) Understatement, defensible numbers, stated limits, case studies over claims; English is accepted but half-translated copy is worse than clean English; Fortnox lists "create trust and confidence" as a design principle.

### 5.4 What the research changes

1. **A serif no longer differentiates.** Unify, Origami and Hebbia all lead with serif headlines. `DESIGN.md`'s claim that Phiuto's serif is "a claim voice nothing else in the category uses" is stale. The ownable thing is the marks and the Swedish specifics (org.nr, SNI, Bolagsverket, SEK in tabular figures).
2. **The cream-and-serif lane is crowded.** The shipped `#fbfbf9` + Literata + deep green sits in it. `DESIGN.md` refused that lane on purpose; the code walked back into it.
3. **Glass, gradient, bento and WebGL heroes read as dated for trust-heavy B2B.** They also cost accessibility, GPU and CSP complexity.
4. **Nobody in the sample puts a claim it could not verify on the front page.** That is an opening, and it is the red strike.
5. **Plan approval, claim-level citations and plain statements over percentages** are converging patterns. They match "the seller stays in charge" and go to the onboarding session as input (§10).
6. I did **not** adopt the research pass's suggestion of tiny uppercase mono chips for STATED / INFERRED / UNKNOWN. It conflicts with the sentence-case rule in `DESIGN.md`. The proofreader's glyphs in §7.2 do the same job.

---

## 6. Three directions

| | **A. Restore** | **B. Rebuild on the Checked Proof (recommended)** | **C. New dark "instrument" world** |
|---|---|---|---|
| Idea | Make the code match `DESIGN.md` exactly; delete the drift | Keep the proof idea and its meanings; repair the palette; rebuild hero and app surfaces; add a proofing-room vocabulary and three signature moments | Dark, shader and glass console for the whole product, built from the references |
| Product truth | High | Highest | Medium: ornament competes with evidence |
| Distinctiveness | Medium (good system, flat in places) | High | Low to medium (the crowded "AI infrastructure" look) |
| Uses your references | No | Selectively (§7.3) | Heavily |
| Accessibility and performance risk | Low | Low to medium | High (contrast on dark, GPU, motion) |
| Fit with constraints | High | High | Strained: freeze, CSP and the `DESIGN.md` don't-list all get rewritten |
| Effort | S | M to L | L to XL |
| Reversible | Easy | Moderate | Hard |

**Why B.** A fixes the inconsistency but leaves the hero and the app flat. C answers "make it feel richer" by borrowing the look the research calls dated, and it fights the product's own claim: a tool that says "we show our work" should not hide the work behind a light show. B puts the richness in material that belongs to the product (proof marks, printers' furniture, evidence arriving) and keeps one or two borrowed techniques where they do a job.

**What would change my mind.** Evidence that the buyers respond to a futuristic look, or an investor-facing reason for visual spectacle. Then I would prototype C's hero only, behind the same primitives, rather than rebuild everything.

---

## 7. Direction B in detail

### 7.1 Thesis and principles

> Phiuto looks like what it does: a claim, checked.

1. **Marks are the content.** Colour appears only to say what happened to a claim.
2. **Two voices.** Claims are typeset in the serif; the checking is drawn on top of them in the grotesk's world.
3. **Show the cut.** Every hero and figure shows at least one claim being cut or flagged unknown. The red strike is the memorable thing; everything else stays quiet to protect it.
4. **The app is not the website.** Operating surfaces drop theatre for density. Their only motion is evidence arriving.
5. **Specifics over style.** Org numbers, SNI codes, Bolagsverket, SEK in tabular figures carry the personality. No ornament stands in for them.

### 7.2 Foundations

**Palette (D2).** Colour distance is CIE76 ΔE on colours simulated for deuteranopia and protanopia (Machado 2009, full severity). It is a rough guide, not a standard. Marks are also shape-coded (underline, dotted, strike, fill), which is what WCAG 1.4.1 actually requires.

| Pair | P2 seaglass (shipped) | P1 pencil (`DESIGN.md`) | P3 pine ink + pencil marks |
|---|---|---|---|
| "Checked" vs ink, normal / deut / prot | 19 / 16 / 17 | 79 / 77 / 73 | 82 / 75 / 72 |
| "Checked" vs "cut", normal / deut / prot | 87 / 52 / 28 | 114 / 118 / 98 | 114 / 118 / 98 |
| "Checked" as text on page | 8.87:1 (`#1a5048`) | 6.68:1 | 6.45:1 on `#fbfbf9`, 6.68:1 on white |
| Accent used as text | `#3a8878` is 4.08:1: fails AA | none | none |

P3 keeps what the founder evidently liked (a green-black ink, a calm Nordic feel) and restores a meaning colour that separates. Green becomes the ink's tint, never a verdict.

| Role | Token | Hex | On white | Means |
|---|---|---|---|---|
| Paper | `--color-bg` | `#ffffff` | | Page ground. White rather than warm cream, to stay out of the cream lane |
| Board | `--color-surface` | `#f3f6f9` | | Where product figures sit |
| Pine ink | `--color-text` | `#112824` | 15.5:1 | Set type; the primary button |
| Ink 2 | `--color-ink-2` | `#2d4842` | 9.9:1 | Secondary prose |
| Graphite | `--color-graphite` | `#54716b` | 5.3:1 | Inferred; captions |
| Pencil | `--color-pencil` | `#2152cc` | 6.7:1 | Checked against a public source |
| Pencil deep | `--color-pencil-deep` | `#173c9c` | 9.7:1 | Verified text on a wash |
| Pencil wash | `--color-pencil-wash` | `#e8effb` | | Verified rows (pencil text on it: 5.8:1) |
| Cut | `--color-cut` | `#b8291a` | 6.2:1 | Could not verify; a gap; an error |
| Highlight | `--color-highlight` | `#ffe357` | fill only | The one reason to call now (12.1:1 under ink) |
| Brand tile | `--color-brand` | `#1a5048` (D4) | | The logo tile, nothing else. The white glyph on it is 9.2:1 |

Under D4 the only seaglass left is the logo tile. Every other seaglass token (`--color-accent`, aqua, pale mint, seafoam, the two chrome tints) retires in Phase 1, and each of the 109 uses of the `SEAGLASS` constant gets mapped to a meaning (checked, inferred, ink) or removed. The mark images in `globals.css` (`.mk-check`, `.mk-cut`, `.mk-signal`) are SVG data URIs that cannot read variables; they carry their own copy of the colours and change with this table.

**Type.** Keep Literata and Schibsted Grotesk and the existing scale. Changes: clear all uppercase labels except the stamp; force lining tabular figures for SEK, counts and org numbers; keep mono for raw cells only; verify Literata's optical-size axis is actually enabled in the `next/font` call; hold body to 70 characters.

**Proofing-room furniture.** The metaphor has a real visual vocabulary that no competitor uses. Use it where it encodes something:
- *Slug line*: already the nav.
- *Crop marks* at the corners of the hero sheet and the dossier sheet only: they say "this is the extent of the proof".
- *Galley numbers* in the margin beside long passages.
- *Hand-drawn strokes*: each underline, tick and strike is an SVG path with slight width and wobble, three variants per mark type, chosen by a seed from the claim's id so no two look identical. This is where polish goes.

**Proofreader's glyphs (proposal).** For states that need an icon-size form (table cells, chips) and cannot carry an underline:

| State | Long form (in text) | Short form (cell, chip) | Colour |
|---|---|---|---|
| Checked | Underline + tick | Tick | Pencil |
| Inferred | Dotted underline | Caret ("our reading, inserted") | Graphite |
| Cut | Strike | The delete sign | Cut |
| Unknown | Dashed gap | Query mark | Graphite |
| Reason to call | Highlighter fill | None | Highlight |

All drawn as inline SVG strokes, never Unicode glyphs (existing rule).

**Space, shape, depth.** Unchanged from `DESIGN.md`: 1320px column, galley margin, 2px radii, hairlines over shadows, the Board-and-Sheet rule.

### 7.3 Signature moments

| Moment | What it is | Where | Technique | Source of the idea |
|---|---|---|---|---|
| **1. The check pass** | A lead is set as a proof paragraph; blue pencil draws under confirmed claims, a graphite note marks an inference, a highlighter lands on the reason to call, then **one claim is struck in red: "can't verify, cut"**. A CHECKED stamp lands last | Hero | Existing stroke-dash marks in `Proof.tsx`, about 4 s, text visible from the first frame | `DESIGN.md` / surface brief |
| **2. The source lens** | Below 1024px the margin folds into endnotes and the link between a claim and its source is lost. Tap a claim and a lens-shaped sheet opens at the claim with the source sentence, date and the matched words marked. On desktop the margin note lights instead | Every proof, mobile first | CSS only: rounded lens, refraction-style rim from gradients and inset shadows. The text stays real text. No `backdrop-filter` | liquid-glass-js optics, rebuilt |
| **3. The live run** | The running border travels the lane currently being read; counters step in tabular figures; a stamp lands once when the run completes | `/scout/run` | CSS `offset-path`: supported in Chrome 116, Firefox 122, Safari 18 (MDN data); no beam elsewhere | VengeanceUI `border-beam` |
| **4. The seal** (optional, last) | A foil seal that catches light once when a run completes or the hero pass ends | Run completion | First a CSS foil (conic gradient, one sweep, zero GPU). A plasma shader only if D1 = a and the budget below passes | liquid-logo |

Also kept: the once-per-session entrance (pixels gather into the logo), and a sliding hover highlight for source chips and tabs (VengeanceUI `highlight-grid` idea).

### 7.4 Surfaces

**Home (Persuade).** Five beats, down from eight demonstration blocks.

```
┌ slug line ───────────────────────────────────────────────────────────────┐
│ [logo] Phiuto                              Product   Demos   Get in touch│
├────────────────────────────────────────────────────┬─────────────────────┤
│                                                    │ margin              │
│  [Headline: D5]                                    │                     │
│  Phiuto finds the companies that need what you     │                     │
│  sell, the role to call and the evidence behind.   │                     │
│                                                    │                     │
│  ┌ board ───────────────────────────────────────┐  │ 1  Bolagsverket,    │
│  │ Illustrative lead                       ┌┐   │  │    fetched 3 Oct    │
│  │ Nordpump Industri AB is hiring a second       │  │ 2  Job ad, 28 Sep   │
│  │ ═══ maintenance engineer ═══ and moved ERP    │──│ 3  Inferred: from   │
│  │ vendor ▓▓▓ in Q3 ▓▓▓ (highlight)              │  │    the ad's wording │
│  │ ~~~ expanded to Norway ~~~   cut: nothing     │  │ 4  Cut: no dated    │
│  │ dated backs it                  [CHECKED]     │  │    source           │
│  └─ crop marks ─────────────────────────────────┘   │                     │
│  [Talk through your territory]   Watch a scout run  │                     │
└────────────────────────────────────────────────────┴─────────────────────┘
```

| Beat | Content | Source in the repo today |
|---|---|---|
| 1. Claim and proof | Headline, one-line standfirst, the checked lead | `HeroGalley` promoted from `app/page.tsx:333` to the hero |
| 2. The problem | The bought list, queried in red | Keep as is (`BOUGHT_LIST`) |
| 3. How | Brief, watch it work, work the pipeline | Keep `ProcessFlow` |
| 4. What you get | One lead dossier and the gap report, side by side | `OutputViews` + `ResultStats`, merged |
| 5. Close | LinkedIn band | `ContactBand`; fold `BetaBand` in |

Leaves the home page: the pill badge, tick strip and "→" button, the liquid logo, the mesh and orbs, `InstantScoutSandbox`, `MagneticCTAButton`. `VerificationTraceScrubber` and `ScoutEngineBento` move to `/product`, where the system is explained, after gaining "Illustrative" labels.

**Scout app (Operate).** Calm paper, dense table, no theatre. Stage names follow whatever the onboarding session settles; the structure is what this plan owns.

```
Brief ─ Plan ─ Run ─ Leads                                   [Copy link]
─────────────────────────────────────────────────────────────────────────
 Leads 41   Gaps 9   Sources 212                    Filter ▾    Export ▾
 Company            Role to reach       Reason to call         Evidence
 Nordpump Industri  Head of maintenance Hiring a 2nd engineer  ✓4 ^1 ⌀1
 …                                                              
                                         ┌ dossier sheet ──────────────┐
                                         │ claims set as proof, margin │
                                         │ notes beside their lines    │
                                         └─────────────────────────────┘
```

- **Evidence column**: the signature at table size, three counts in the proofreader's glyphs.
- **Dossier**: a side sheet at 1280px and up, a full page below. The gap report is a sibling tab with equal weight, never a footnote.
- **Plan**: the one marked point where spend begins; an editable card with sources named and a "will not do" line.
- **One status pattern** for every non-happy state: what is happening, why, what you can do. Today's unconnected entry shows four messages at once; it becomes one, e.g. "The scout is closed for now. It opens when its privacy notice is published. See a finished run." (example of structure; wording is for the copy pass).
- Keyboard first: row navigation, `Esc` closes the sheet, visible focus everywhere.

**Product (Read).** Keep the long read with the sticky contents. Receive `VerificationTraceScrubber` and `ScoutEngineBento`. Use the margin for notes.

**Demos.** Collapse to a short index; the sub-navigation that repeats "All demos / Scout demo / Lead Engine" on three pages is an IA matter for the other session (F11).

### 7.5 Motion and WebGL budget

| Moment | Trigger | Technique | Budget | Reduced motion |
|---|---|---|---|---|
| Entrance | First visit per session | Canvas 2D (exists) | At most 2.4 s, skippable | Skipped |
| Check pass | Hero load, once | CSS stroke-dash | About 4 s | Fully drawn |
| Scroll draw | A proof enters view, once | IntersectionObserver + CSS | Once each | Fully drawn |
| Source lens | Tap, hover, focus | CSS | 120 ms | No travel |
| Live run | Engine events only | CSS and SVG | Event-driven, no idle loop | Counters update |
| Seal | Run complete | CSS, optionally WebGL | One sweep | Static |

Everything else is still. No parallax, no scroll-jacking, no idle loops, no cursor-chasing buttons.

**WebGL rules, if any canvas ships (D7):** one per page; created after idle and only when in view; device pixel ratio capped at 1.5; half-resolution for plasma; stops when off-screen or the tab is hidden; frees its program, shaders and buffers on unmount; a still poster frame, never a blank box; no canvas at all when reduced motion is set, `saveData` is on, or the viewport is under 768px.

### 7.6 Component system

The cost problem (F9) is structural. Plan:

- Add `components/ui/` primitives styled with **CSS Modules** (`*.module.css`, built into Next, not a dependency): `Display`, `H1`, `H2`, `Lede`, `Pull`, `Caption`, `Button` (ink, paper, outline, quiet), `Chip`, `Tabs`, `Field`, `Board`, `Sheet`, `Table`, `StatusLine`, `EvidenceStrip`, `SourceChip`, `Glyph`.
- Migrate **by surface, not by sweep**. Rebuilt files target no more than five `style={{` lines, for genuinely dynamic values only.
- Keep `tokens.ts` and the parity check (`tools/checks/check-token-parity.mjs`); the CSS block stays the single place a value is written.
- Add a new design-rules script in `tools/checks/` (not yet created; that folder is outside the hard-stop paths): it fails on uppercase text outside `.stamp`, ` · ` joins, a glyph appended to a link or button, gradients, `backdrop-filter`, and any text colour below AA against its ground.
- Add a small node script for the colour-vision table above so P3 stays proven.

### 7.7 What gets deleted or retired

| Component | Lines | Today | Proposal |
|---|---|---|---|
| `LiquidGlassCard` | 148 | Unused | Delete (glass is banned; contrast risk) |
| `PersonaLensBar`, the removed personas module | 214+ | Unused; numbers are unsupported | Delete |
| `AmbientFluidMesh` | 291 | Hero background | Remove from hero; delete unless the seal or OG image needs it |
| `LiquidMetalLogo` | 592 | Hero object | Per D1 |
| `MagneticCTAButton` | 39 | Hero CTA | Retire: the one CTA should not move away from the pointer |
| `InstantScoutSandbox` | 570 | Hero | Replace with the checked lead |
| `ProofAuditDrawer` | 316 | Used by the sandbox | Reuse as the desktop "full source" drawer, or fold into the lens |
| `VerificationTraceScrubber` | 222 | Home | Move to `/product`; add label |
| `ScoutEngineBento` | 455 | Home | Move to `/product` |
| `KineticCounter` | 86 | Bento only | Keep for run counters; drop from marketing |

---

## 8. Roadmap, gates and success measures

Sizes: S is under a day, M a few days, L about a week or more.

| Phase | Deliverable | Touches | Gate | Size |
|---|---|---|---|---|
| **0 Reconcile** | Documents only, plus dead code. `DESIGN.md` and `PRODUCT.md` amended to match D1 to D4 (list below). The leaked "3D LIQUID MOLTEN CHROME" label and the unused `LiquidGlassCard` and `PersonaLensBar` removed. The palette swap itself waits for Phase 1, where each seaglass use is mapped to a meaning | `DESIGN.md`, `PRODUCT.md`, `lib/tokens.ts` header comment, `PhiutoMark.tsx` comment, 2 deleted components | `check-token-parity`, typecheck, lint, build | S |
| **0.5 Comp** | One static HTML comp of the new hero for approval, outside `frontend/` | `docs/design-rebuild/comps/` | Your sign-off | S |
| **1 Foundations** | Final tokens; `components/ui` primitives; design-rules and colour scripts | `components/ui/`, `globals.css`, `tools/checks/` | Build + both scripts green | M |
| **2 Home** | New hero, five beats, duplicates moved or cut | `app/page.tsx`, home components | `render-auditor`, `copy-auditor`, Lighthouse, 320px | M |
| **3 Scout app** | Entry, plan, run, results table, dossier sheet, status pattern | `app/scout/**` | Keyboard walk, reduced-motion, headed pass. **Waits for the onboarding session's spec** | L |
| **4 Product and demos** (done 2026-10-07) | Receive moved components; labels; trims | `app/product`, `app/demos` | 320px, copy pass | S to M |
| **5 Signature moments** (done 2026-10-07) | Source lens; live-run beam; seal (D1) | `components/` | Perf and reduced-motion checks | M |
| **6 Harden** (done 2026-10-07) | Lighthouse, accessibility, "after" screenshots, plan close-out | Docs | All gates | S |

**Phase 0 amendments** (the documents change; each edit is shown to you before it lands):
- `DESIGN.md`: ink `#1b1b1b` becomes pine ink `#112824` (ink 2 and graphite per §7.2). "Brand Red" becomes "Brand Seaglass `#1a5048`: the tile behind the logo, and only that"; the Logo Rule and the entrance description say seaglass tile, not red. The Logo Rule gains "never used as a material: no liquid, chrome or shader treatment" (D1 a). The line calling Literata "a serif claim voice nothing else in the category uses" goes (stale, §5.4); the pairing argument stays. Added: proofing-room furniture, proofreader's glyphs, source lens, seal and the WebGL rules (§7.2, §7.3, §7.5).
- `PRODUCT.md`: Brand Commitments name the seaglass tile and drop "brand red `#ec3013`"; the Logo paragraph gains the D1 rule.
- `lib/tokens.ts` header and `PhiutoMark.tsx` comment: "brand red" becomes "deep seaglass". Comment edits only.

**Gates every phase** (from `CLAUDE.md`): `cd frontend && npm run typecheck && npm run lint && npm run build`; `node tools/checks/check-token-parity.mjs`; `bash tools/guard/guard.sh staged` before you commit.

**Success measures** (targets are proposals; tell me if you want different ones):
- Zero hits from the design-rules script outside the stamp.
- Every text and ground pair at AA; "checked" vs "cut" ΔE at least 60 under deuteranopia and protanopia simulation.
- Lighthouse on `/` (mobile profile): Performance 90 or more, Accessibility 98 or more, CLS 0.
- No horizontal overflow at 320px on every route (passes today).
- The largest contentful element on `/` is text.
- No continuous animation outside the live run.
- Every figure that is not a live measurement carries "Illustrative".
- Inline `style={{` lines reported per phase; rebuilt files at five or fewer.

**Screenshot matrix** for the "after" set: `/`, `/product`, `/scout`, `/demos` at 1440, 1024, 768, 390 and 320; default, keyboard focus, reduced motion, no WebGL; saved next to the baseline.

---

## 9. Risks

| Risk | Likelihood | Mitigation |
|---|---|---|
| The founder prefers the liquid look and B feels austere | Medium | D1 and D7 keep one lit moment; C stays available as a time-boxed hero prototype |
| Hero WebGL costs more than expected on phones | Medium | Not rendered under 768px or with reduced motion; measure in a headed pass first (F12) |
| Safari or Firefox gaps (`offset-path` shapes, `@property`) | Low | Both ship the used features in current versions (MDN: Chrome 116, Firefox 122, Safari 18); the beam is decoration, absent elsewhere |
| Collision with the onboarding and navigation session | High | §10: Phases 0 to 2 only touch tokens and home; scout waits for their spec |
| Ported shader carries an unverified upstream licence (XorDev) | Low | Only if D1 = a; ask the author or write the plasma from the published technique |
| Scope creep into copy and IA | Medium | Copy goes to `copy-auditor`; IA goes to the other session |
| Decision latency leaves the drift in place | Medium | D1 to D4 are four short answers; Phase 0 is S |

---

## 10. Coordination

Another session is working on "product onboarding and navigation of the platform" (agent-session `60c24a37`, started 2026-10-05 16:06 UTC, no file claims recorded yet).

| Owns | This plan | The onboarding and navigation session |
|---|---|---|
| Look, tokens, components, signature moments | Yes | No |
| Flow, step order, first-run, copy of steps | Input only (§5.3, §5.4) | Yes |
| Navigation structure, route consolidation (F11) | No | Yes |

Shared files: `components/Nav.tsx`, `lib/site.ts`, `app/page.tsx`, `app/scout/*`. Before Phase 0 I will message that session with this list and check `docs/superpowers/specs/` for published file ownership. This plan restyles the nav only after their structure lands.

---

## 11. Decision log, corrections, iteration log

**Decisions** (fill in as you answer):

| ID | Answer | Date | Notes |
|---|---|---|---|
| D1 | **a**: logo flat everywhere; plasma technique only for the optional completion seal | 2026-10-05 | Logo Rule in `DESIGN.md` gains "never a material" (Phase 0) |
| D2 | **P3**: pine ink, white paper, pencil/cut/highlight for meaning | 2026-10-05 | Applied in the comp; code swap in Phase 1 |
| D3 | **B**: rebuild on the Checked Proof | 2026-10-05 | |
| D4 | **seaglass** tile `#1a5048` | 2026-10-05 | `PRODUCT.md` and `DESIGN.md` amended in Phase 0; code already uses it |
| D5 | decided 2026-10-06 | canonical line | "Every seller deserves a scout." The public scout returns roles, never people, so the shipped "people" line over-promises |
| D6 | decided 2026-10-06 | slice 1 | Phases 0 to 2 built; the scout app (Phase 3) waits for a separate pass |
| D7 | decided 2026-10-06 | no canvas | No WebGL on the hero; the optional completion seal stays a later, separate decision |

**Corrections** (anything in this document that is wrong):

-

**Iteration log**

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-10-05 | First draft: audit, research, three directions, recommended plan |
| 0.2 | 2026-10-05 | D1 to D4 recorded. §2 marks answered rows; brand tile fixed at `#1a5048` and the seaglass retirement path stated (§7.2); Phase 0 narrowed to documents plus dead code with an explicit amendment list (§8). Hero comp added under `design-rebuild/comps/` |
| 0.3 | 2026-10-06 | Phase 3 (scout app) built, style and markup only; see "Phase 3 built" at the end |
| 0.4 | 2026-10-06 | Phase 3 follow-up, behaviour changes authorised: dossier side sheet, row keyboard navigation, editable plan card, 44px targets, scout copy pass; see "Phase 3 follow-up" at the end |

---

## Appendix A. How this was produced, and what is not verified

**Done.** Read `PRODUCT.md`, `DESIGN.md`, `docs/FRONTEND-DESIGN-INNOVATIONS-AND-ITERATION-PLAN.md`, `app/page.tsx`, the scout entry page, `globals.css` and `tokens.ts` headers and the recent component set. Captured the site in a browser at 1440, 390 and 320 wide. Counted banned patterns with grep. Computed contrast and colour-vision numbers. Two research passes: one read the six repos from shallow clones, one browsed the two catalogues and eight competitor sites. I re-checked the licence files, the shader provenance, three competitor first screens and the MDN browser-support data myself.

**Not verified.**
- The hero WebGL look and cost (F12): needs a headed browser.
- Origami's lead table and Hebbia's output wording: reported by the research pass, not re-checked. One Origami screenshot was an access-denied page.
- Nordic buyer-culture points come from consultancy sources.
- `backdrop-filter: url(#svg)` being Chromium-only is the repo-research pass's statement; this plan avoids depending on it.
- Lighthouse and bundle numbers: not run (a dev server is not representative).
- The ΔE figures are a rough guide from a standard simulation matrix, not a conformance test.
- The reference-repo clones lived in a session scratch folder and will be gone; use the GitHub links above.

### Implementation log, 2026-10-06
Phases 0 to 2 built and gated (typecheck, lint, build, token parity, dead-css). `PRODUCT.md` and `DESIGN.md` amended (seaglass logo tile, flat-logo rule, ink values, proofing-room furniture). Copy audit: no defects; the headline matches the canonical line. After screenshots are in `docs/design-rebuild/after/`. Phase 3 (scout app) is deferred to a separate pass.

### Final pass, 2026-10-06
A browser pass over every page at 320, 390, 768, 1024, 1440 and 2560 found no horizontal overflow and no console errors. It found three real defects, now fixed: the rubber stamp stretched to its grid track and its tilt cut through the heading below (`width: fit-content` on `.stamp`); on `/scout` the galley's hairline ran through the margin notes because the paragraph's width cap anchored the floated notes to the paragraph instead of the galley (the cap now sits on the galley, in `ScoutExample.tsx`); and the "Sample lead" chip wrapped onto two lines. Not verified in a browser: `prefers-reduced-motion` (checked in the CSS only) and a screen reader.

- Reduced-motion verified in a real browser (2026-10-06): all marks drawn, notes and stamp visible, state "done" on load. Screenshot: docs/design-rebuild/after/home-reduced-motion.png.

### Phase 3 built, 2026-10-06
The user authorised the scout app ahead of the onboarding spec. Style and markup only: no change to behaviour, data flow, `engineClient.ts`, `live.ts`, the `SCOUT_OPEN` logic or the backend; every `data-agent-anchor`, `aria-*`, id and role is kept (a few `aria-pressed`/`aria-expanded`/`aria-label` added where a control had none). `app/scout/agent/**` untouched.

- **One operate layer** in `globals.css` (`op-*` classes, section "the scout app"): paper ground, hairline rules, no board grid or card shadow except the dossier, which lies on its own desk (`board op-desk` with a `sheet`).
- **Stage rail** (`components/StageRail.tsx`): Brief, Plan, Run, Leads. Entry shows Brief or Plan (from the existing read-back state); the run page shows Run, then Leads when done; the sample run follows the same. Ink, never blue. **Mode strip** (`ModeStrip`) gains `open` and `closed` for the entry's old "Open beta" / "Opening soon" line (same words).
- **One status block** (`.op-status`, `RunStatusBanner` now takes children): closed, refused, stopped, gone and unreachable say what is happening and what to do inside one ruled block. `not_configured` is now calm ink; only "can't reach" is red. A stopped run no longer repeats its sentence in the progress strip.
- **Results**: leads table moved above "What we understood" (order only; the AI disclosure follows the visible order). Dense table with a new **Evidence** column (tick checked, caret inferred, cross not verified, counts from the same readings the dossier sets out; `evidenceCounts` in `LeadDossier.tsx`). Stats strip instead of three cards; filter chips are real `.chip` toggles; triage buttons are 32px strokes (44px on touch); export buttons lose their emoji.
- **Palette clean-up** in the scout files: no uppercase labels, no Unicode glyph icons or arrows, no gradient, no blue for anything but a check, no mono for non-data, no orange or stray red in triage.
- **Sample run** (`/demos/scout`, `/demos/scout/run`): stamps and 10px-radius cards replaced by the rail, ruled steps and a three-row table.
- Fixes found on the way: boxed browser-button chrome on the table's company names (`button.btn-quiet:not(.btn)`); 321px page width on `/scout/run` at 320 (a nowrap button inside an unconstrained grid track).

Browser pass (production build, engine stubbed with a fictional local server, 320, 390, 768, 1440): no horizontal overflow, no console errors, keyboard walk of `/scout`, `/scout/run` and `/demos/scout` showed a 2px ring on every stop, reduced motion verified on the run and sample pages. Screenshots: `docs/design-rebuild/after/scout-*.png`.

**Not done or not verified.** The dossier as a side sheet at 1280px and up: it would mean showing the table and the dossier together, which changes the tab panels' visibility logic, so the dossier stays a tab, set as a sheet. Row keyboard navigation and `Esc` to close the sheet are not built (behaviour). The Plan stage is the existing brief read-back, not an editable plan card with a "will not do" line (data the engine does not send). Not seen with a real engine or real run data; the stub's results are invented. Still under 44px on touch, outside this pass: footer and nav links, and the source rows' links in "Every source the scout touched". `/scout/agent` was not in the tree and is not styled. No screen-reader pass. Some copy still reads as marketing or Sweden-only ("Honest filtration", "Scanning Nordic registries"): for the copy pass.

### Phase 3 follow-up, 2026-10-06
The user authorised the items "Phase 3 built" left undone, behaviour changes in the scout UI included. `app/scout/agent/**`, the backend, `engineClient.ts` behaviour and every hard-stop path are untouched.

**Changed.**
- **Dossier side sheet from 1280px** (`LeadViews.tsx`, `.op-split` in `globals.css`). State is now a list view (table or board) plus a separate `dossierOpen`. Below 1280px the dossier is still the third tab. From 1280px the tablist has two tabs, only one tabpanel is exposed, and the dossier is a labelled `region` ("Dossier", not a tabpanel, no `aria-controls`) beside the list: sticky under the header (`--nav-h` + 16px), its own scroll, closed until a company is opened. While it is open the table drops its description column and the galley inside folds its margin notes under the text (the galley folds on viewport width, not container width, so a 400px sheet had a 250px margin column). The DOM is the same on both sides of the breakpoint, so resizing does not remount the dossier.
- **Row keyboard navigation** (`LeadTable.tsx`). Roving tab stop on each row's company button: Up/Down, Home/End move between rows; Enter or Space opens (native button); the open row has `aria-current` and a rule; the row's triage buttons are reachable by Tab from the active row only (`DispositionTagger` takes a `focusable` prop). `Esc` anywhere in the list or the dossier closes it and returns focus to the row that opened it (the row of the company the dossier shows when it closed; the tab it was on when it was opened from the Dossier tab). Not while an evidence drawer (a `dialog`) or an input has the key. A polite `role="status"` line says "Dossier open for X. Escape closes it." and "Dossier closed." A "Close dossier" button shows beside the sheet.
- **Plan card** (`ScoutEntry.tsx`). After "Review the brief" the read-back is "The plan": editable "What you sell", "Roles to reach", "Region" and "Signals to look for" (chips), a read-only "Sources it will use" (the scout chooses them; not a setting) and a "Will not do" line. Every editable field is sent: `offer`, `personas` and `signals` were already sent; `market` is accepted by `PublicStartBody` and `market_or_400` but the client never sent it, so `PublicBrief` in `types.ts` gained `market?: string` and the brief step gained a "Where should it look?" field. An edit keeps the card on screen and turns the button into "Update the plan", which asks the engine to read it again (`/api/public/brief`) before "Confirm and scout" is offered. The engine's own refusals about the plan's fields (`brief_*`, `market_*`) show inside the card, not under the website field.
- **44px targets**: footer links (min 44 x 44, column gap removed), header links (`[data-nav-links] a`), source-row links (`.op-src-link`, borrowing the row's padding, rows stay about 45px).
- **Copy pass**: "Honest filtration, time saved", "Scanning Nordic registries", "Autonomous research in progress", the `/scout` "deep dive" (System 1/System 2, "never hallucinated", "ICP"), "qualified", "Executive summary metrics", the outreach openers (invented "40%" and "100% verified" claims, pitched Phiuto to the lead instead of the seller's offer), the markdown export's "Phiuto Ruling 15" and "Autonomous" footer, `PrioritySpotlight`'s default country "SE", "Strong fit" thresholds that disagreed (0.7, 0.75, 0.8; now one, `fitWords`), the CSV's always-empty role column. The copy-auditor then flagged 11 more; all fixed except those listed below.
- Defect found and fixed on the way: the leads table's `caption` took `display: block` from a spread style, so it sat between the header and the first row instead of under the table.

**Browser pass** (production build with a fictional stub engine outside the repo, Chromium; keyboard walk in Chromium, Firefox and WebKit at 1440; Chromium at 1280, 1100): side sheet at 1280 and 1440, sticky at the header line while scrolling, independent scroll, two tabs and one exposed tabpanel, no duplicate ids, every `aria-controls` resolves; Up/Down/Home/End/Enter/Space/Esc and focus return (table, board, Dossier tab); resize across 1280 with a dossier open; plan card edit, refusal, update and confirm, with the request bodies logged by the stub (market, offer, personas, signals all arrive); footer, header and source-link boxes measured at 44px high at 1440 and 320; no horizontal overflow at 320, 390, 768, 1280, 1440 on `/scout`, `/scout/run` (done and live), the sample run, `/` and `/product`; reduced motion at 390; no console errors; 2px focus rings on the new stops.

**Not verified or not done.**
- No screen-reader pass: the status line, `aria-current` and the region are by inspection only. WebKit and Firefox were driven only for the keyboard walk, not for layout.
- Not seen with a real engine; results are the stub's invented companies. Real long lists (20+ rows) not tried with the sheet open.
- The engine's `sources` are not an input, so "Sources it will use" is read-only and says so. The plan shows no result-count target (`n_leads` is not in `PublicStartBody`).
- The `evidence drawer`'s `dialog` has an `aria-labelledby` whose id is absent while it is closed (found by the id check; not changed).
- Decision for the founder: the opening-message openers (`DossierHeader.tsx`, `PersonaOpenerSelector.tsx`) are addressed to a role, but PRODUCT.md says the public product has no "opener addressed to a person" and `LeadDossier.tsx` comments say there is "no opener to render". Either amend PRODUCT.md or remove the two. Left as they were; only their wording changed.
- Copy-auditor suggestions not taken: CSV headers stay Title Case (a data contract); fit stays a bare percentage (a model score with no calibration run; it should be labelled an estimate), and "Companies that fit, of 10 sought" in `ProcessView.tsx` still shows the default target the buyer never set; "Dossier" stays as the word for a company's page; "Done"/"Scouting" against "Finished"/"The scout is running" still use two words for one state; the run's heading "Every source the scout touched" is now "The sources the scout used".

### Verification pass on the Phase 3 follow-up, 2026-10-06
Closes the gaps the follow-up listed. Edits: one line in `EvidenceDrawer.tsx`, one in `globals.css` (below). Backend, `engineClient.ts`, `live.ts`, `agent/**` and every hard-stop path untouched.

**Real engine.** `backend/` boots fully offline in `PHIUTO_MODE=public` with `PHIUTO_OFFLINE=1`, a key-shaped dummy `OPENAI_API_KEY`, a loopback `PHIUTO_PUBLIC_URL`, `PHIUTO_CLIENT_ORIGIN` set to the site's origin, `FORWARDED_ALLOW_IPS=172.28.0.0/24`, `PHIUTO_CHROMIUM_SANDBOX=1` and `PHIUTO_DATA_DIR` outside the repo; the only site it can read is the fixture `nordlys.example`. Site built with `NEXT_PUBLIC_ENGINE_URL` and `NEXT_PUBLIC_PRIVACY_URL`, driven in Chromium: brief, plan card, edit, "Update the plan", "Confirm and scout", run to results. The engine accepted every body, `market` included (validated: a bad `signals` value is refused with `validation`), returned 8 companies, and the run reads back with a `market` key. Table, Evidence column, dossier sheet, row keys, `Esc` and focus return all work on the engine's real shapes. No console errors.

**Long lists.** The engine yields at most 8 from the fixture, so 20, 40 and 100 rows are the engine's own run JSON with its leads cloned behind a replay proxy (outside the repo). At 1280 and 1440, sheet open: sticky at 80px (`--nav-h` + 16) all the way down, sheet scrolls on its own and does not move the page, Up/Down/Home/End keep the active row in view below the header (60 steps on 100 rows), `Esc` returns to the row, layout shift 0, no long task during navigation (only the 54 to 66ms hydration task at load), opening the next dossier 25 times on 100 rows 39ms median, no errors.

**Firefox and WebKit layout** (/, /product, /scout, /scout/run, /demos/scout, /demos/scout/run at 1280, 1440, 390, 320; reduced motion at 390): no horizontal overflow, no console errors, same fonts loaded, `position: sticky` supported, sheet sticky in all three, background-size marks agree within 1px, 2px focus ring on every stop, no running animation under reduced motion. Firefox and WebKit agree to within a few px; the only systematic gap is Chromium's 15px classic scrollbar in headless (`scrollbar-gutter: stable`), which narrows its columns and re-wraps some headings at 320 and 390. WebKit differences: native select chrome on the dossier's company picker, a few headings wrap one word differently. Safari's Tab skips links (Option+Tab reaches them): behaviour, not a defect.
- **Defect found and fixed.** In WebKit the sticky header did not stick on `/` and `/product` after a fresh load (header at minus scrollY; `/scout` was fine). `body { overflow-x: hidden }` was the trigger; `overflow-x: clip` after it (same cut-off, no scroll container) fixes all four pages, and the other engines are unchanged.
- **Defect found and fixed.** The closed evidence drawer's `dialog` pointed `aria-labelledby` at a heading that exists only while a row is shown. It is now set only then (verified closed: absent; open: resolves to the title; `Esc` returns focus to the row; all three engines).

**Screen reader substitute.** `aria_snapshot` of `/scout`, the plan card and `/scout/run` with the sheet open in Chromium, Firefox and WebKit: every button, link and field has a name; no duplicate ids; every `aria-controls`, `aria-labelledby` and `aria-describedby` resolves; one tabpanel for the list plus one for the open dossier action tab (wide: the dossier is a labelled `region`); `aria-selected` and `aria-current` set as designed; heading levels do not skip, one `h1`; the status line is `role="status"` (implicit polite) and its text changed "Dossier open for X. Escape closes it." then "Dossier closed." (MutationObserver); Tab from the open sheet reaches the footer in 117 steps, no trap. Not set: an explicit `aria-live="polite"` on that line (the role implies it).

**Still not verifiable.** A real screen reader: VoiceOver is installed but not running, and its AppleScript switch is unset; scripting it would mean starting it, enabling that switch in VoiceOver Utility and granting Accessibility permission, all system changes, so it was not touched. Only offline fixtures: no live scrape, no real company data, no real scores. The 20+ row lists are cloned rows. Plan card sections "Sources it will use" and "Will not do" are paragraphs, not headings. Chrome and Edge on Windows, real Safari and touch hardware were not available.

### Review fixes 2026-10-06
Fixes for `docs/REVIEW-2026-10-06-FRONTEND-AND-COPY.md` (per-item status is in that file). Frontend only; the backend, `agent/**`, `.claude/`, the instruction files, ADRs and every hard-stop path are untouched. Each item was reproduced in the current code before it was changed.

**Changed.**
- **Header** (A1): burger `flex: none`; below 480px the button reads "See the scout" (`scoutActionLabelShort`). The burger was 0 to 12px wide at 360 to 390 in Chromium, so Product and Examples could not be reached.
- **Workspace preview** (A2, A3, A4, A11, D-b): the webhook "test" is a simulation (no `fetch`); every auto-fit grid is `minmax(min(Npx,100%),1fr)`; `[data-cols]` is `minmax(0,1fr)`; overlay rows wrap; the preview scrolls vertically only (it moved the page 9px sideways at 320). A visible line says what the preview is and is not; "Send" became "Approve", nothing says "sent".
- **Sample run** (A5): the sample is read after mount. **Hero** (A6, A13): container queries for galley/narrow, the check plays only under the intro or a client navigation, replay button 44px on touch and hidden under reduced motion.
- **Overlays** (A7): `src/lib/useDialogFocus.ts`, one hook for the six `aria-modal` overlays. **A8, A9, A15, A17**: title restore, one-shot refocus, dossier-scoped Alt+Arrow, `h3`s and 24px dossier links.
- **Config** (A10, A12): `/demos/:path+` noindex (the hub is indexable and in the sitemap); the localhost warning only on the server.
- **Colour** (A14): unchecked figures in ink, ink-2 or graphite.
- **Copy** (B1 to B4, B6, D-a, D-c): job ads in Sweden only; labels and closed-build variants follow `SCOUT_OPEN`; "companies that fit" not "qualified"; reuse across runs is "planned, not built"; the fake `spend_eur`, the "€0" lines and the "Client Data Cost" tile are gone; "Free while it is in beta" cut to "No account and no email".

**Measured** (production build, plain env, Chromium; Firefox and WebKit where noted). CLS `/demos/scout/run` 0.43 to 0.008 at 1440 and 0.76 to 0.023 at 320; home 0.233 to 0.046 at 1024 and 0.151 to 0.009 at 1440. Overflow scan by element rectangles (not `scrollWidth`) on `/`, `/product`, `/demos`, `/demos/scout`, `/demos/scout/run`, `/demos/lead-engine` (a 68-control crawl), `/scout`, `/scout/run` and the 404 at 320, 390, 768, 1440, also with reduced motion and in Firefox and WebKit: nothing past the viewport. Focus walk of the six overlays in all three engines. No console errors. `/scout` and `/scout/run` were checked against a fictional stub engine outside the repo.

**Not done.**
- A16 dead code is listed, not removed: `PlanModeDemo.tsx`, `MARQUEE_SOURCES`, and now `webhookSigner.ts`.
- B5 (privacy notice) and D-d (CTA hierarchy) are the owner's and the founder's.
- The footer keeps "right people" (identity/01 locks it); the workspace preview's SDR, named-contact and sequence screens are reframed, not removed.
- `tools/guard/verify-build-output.sh` reports `datacvr.virk.dk` (known, the founder's baseline) and `fjordenergy.example`, `nordicdevcraft.example`, `scandicbaltic.example`: the demo data's reserved `.example` names, which the hostname regex matches. Re-baselining is a hard-stop path and not done.
- No screen reader, no touch hardware. Residual CLS 0.046 at 1024 on home (the margin notes find their line after fonts load).

### Phases 4 to 6 and close-out, 2026-10-07
The user asked for every remaining phase before a report. Frontend, `tools/checks/` and docs only; the backend, `engineClient.ts`, `live.ts`, `agent/**` and every hard-stop path are untouched.

**Phase 4 (product and demos).** `VerificationTraceScrubber`, `ScoutEngineBento` and `KineticCounter` were already deleted by the home rebuild, so there was nothing to move; `/product` carries "Illustrative" labels on every figure that is not a measurement. Copy audit (`copy-auditor`, no blockers) acted on: the workspace preview's headline and lede no longer claim a staffed team ("A preview of where the workspace is heading", "a hundred sample agents"); the SDR card and its rule say "Concept, not built" and that Phiuto sends no messages; the sample run's evidence cell reads "Checked against a public source (sample)". A 320px scan by element rectangles on all seven public routes found nothing past the viewport.
- Not taken from the audit: the footer's "right people" (identity/01 locks it; the roles-only rule is the scout's, not the footer's); `TITLE` in `layout.tsx` stays a literal because it differs from `TAGLINE_A` on purpose. Open for the owner: "sales goal" and "objective" on `/product` against "brief" in the scout; the "8x in 12 weeks" and "-11 h/week" figures stay hard-coded inside the labelled illustrative block.

**Phase 5 (signature moments).**
- **Source lens**: already built into the hero (`LeadProof.tsx`): below 900px sheet width a tap or Enter on a claim opens a lens beside it with the source excerpt, Esc and outside-click close it. Not extended to other proofs (they use the galley's margin notes or endnotes).
- **Live-run beam** (`globals.css`, `.lane-row`, `LaneMarks.tsx`): a 36px ink segment travels the rule of every source row the scout is reading now (`recentLanes`), CSS `offset-path: inset(0)`, twice per event, then gone (fill mode `backwards`, so nothing is left behind); no idle loop. Behind `@supports (offset-path)`; elsewhere the row's rule only darkens. Ink, not blue: blue stays "checked". Verified against a streaming stub engine: the attribute sets and clears with the events, the animation runs and ends, no console errors.
- **Seal** (`.seal`, `ProcessView.tsx`; `.lp-stamp-cell` in the hero): after the stamp lands, a bar of paper colour crosses it once and lifts the ink like glare on foil. No gradient, canvas or WebGL (D7 holds), once, and only where the stamp arrives as news. Reduced motion: removed. Checked by driving the animation's `currentTime`: opacity 0.6 at 600ms, 0.04 at 1000ms, 0 after, transform ends past the stamp.

**Phase 6 (harden).**
- **Design rules script** `tools/checks/check-design-rules.mjs` (the plan promised it in Phase 1 and it was never written): it found 15 uppercase labels, 4 `backdrop-filter` overlays, 10 appended arrow glyphs and 3 " · " joins in the workspace preview and `ResultStats`; all removed, the script is green and was mutation-tested (a planted rule trips three checks). " · " is not enforced by the script.
- **Colour vision script** `tools/checks/check-colour-vision.mjs`: checked/cut 114 (normal), 118 (deuteranopia), 98 (protanopia); minimum 60.
- **Lighthouse** (Chrome DevTools Lighthouse, mobile, localhost production build): Accessibility, Best Practices and SEO 100 on `/`, `/product`, `/scout`, `/demos` in snapshot mode. A navigation-mode run failed with `NO_FCP` twice (the audit browser is not foregrounded), so no Lighthouse Performance score exists. Substitute, Chromium at 390px with 4x CPU throttle and 1.6 Mbit/150 ms latency requested over CDP (a localhost server, so treat the network figures as soft): LCP is a paragraph of text on every page (home 668 ms, `/product` 512, `/scout` 504, `/demos` 496); CLS 0.000 on all four; total blocking time 136 ms on home, 24 on `/product`, 3 on the others. Targets in §8 (Performance 90 or more) are therefore met by that substitute, not proven by a Lighthouse score.
- **After screenshots**: `docs/design-rebuild/after/matrix-*` for `/`, `/product`, `/scout`, `/demos` at 1440, 1024, 768, 390 and 320; reduced motion at 390 and 320; keyboard focus at 1440. There is no WebGL, so no "no WebGL" set. The matrix's overflow scan and console check over seven routes (the four plus the three demo pages) at all five widths: no overflow, no errors.
- **Stale check fixed**: `check-continuous-engine.mjs` asserted the old "Mandatory" wording of the carbon wedge that the review fixes replaced ("Estimate only, not a filing"); it now asserts the new wording and passes.
- Gates at close: typecheck, lint, production build, token parity, dead-CSS, `verify-build-output.sh` (ok, 6 hosts in the baseline), design-rules, colour-vision and `check-continuous-engine` all pass.

**Open items decided 2026-10-07 (the user asked for the recommendations to be applied).**
- **D-d, CTA order:** the scout is the primary button everywhere (`ContactBand` swapped; the hero and nav already were); LinkedIn is a quiet text link. `TAGLINE_B` ("Stop building lists. Start booking meetings.") is removed: it promised an outcome and was used only in the phone menu.
- **B5, privacy notice:** the draft's C.1 now lists the plan fields the form sends and describes the one local-storage entry per scout instead of "no local or session storage". Marked `[COUNSEL]`; the notice is still a draft that counsel must review before it is published.
- **Footer "right people":** kept. It is the locked tagline (identity/01, PRODUCT.md); the roles-only rule limits what a scout returns, not the brand voice. Revisit only if the founder rewrites the tagline.
- **Wording rule:** "goal" is the product-level concept ("Phiuto pursues a goal"); "brief" is what the seller gives the scout. "Objective" is retired from `/product` and the architecture list.

**Still not done, and not Claude's to do.** A real screen reader, real Safari and touch hardware, live engine data, counsel's review of the privacy draft. Nothing is committed.
