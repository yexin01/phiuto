---
name: phiuto-site-patterns
description: 'Repo orientation for phiuto — load at the START of any coding task, before reading or editing anything under frontend/. Covers the stack (Next 15 App Router, React 19, three runtime deps, no Tailwind), app/ vs components/ vs lib/, the lib/tokens.ts + globals.css colour convention and the Checked Proof design system (DESIGN.md), where copy lives, and the route table rule. Triggers: "add a section to the home page", "where does X live", "how does this repo do Y", "add a component", "change the copy", "add a page". Not guard mechanics (pipeline-supply-chain-guard), dependency decisions (pipeline-dependency-freeze), or deploys (pipeline-deploy-vercel).'
---

# phiuto — repo orientation

phiuto's product surface today is a **static marketing site with a small public route table**. `/` is the
pitch, `/product` the detail, then `/demos`, `/scout` and `/scout/run` — see *The route table rule*. The site has no backend, no database, no auth, no API routes, no test
suite. If you are looking for one of those *in the site*, it is not here — see *Where authority
lives*. (`backend/` is the separate lead engine — a local demo by default, a hosted product for
external clients in `PHIUTO_MODE=hosted`; this skill does not cover it — read `backend/README.md`,
`docs/adr/0009-local-single-key-demo-backend.md` and `docs/adr/0011-hosted-bring-your-own-key-product.md`.)

## The stack, exactly

- **Next.js 15.5.31 App Router**, **React 19.1.10** / react-dom 19.1.10 — those three are the
  *entire* runtime dependency list in `frontend/package.json`.
- **TypeScript ^5.8**, `strict: true`, `noEmit`. Path alias `@/*` → `frontend/src/*`
  (`frontend/tsconfig.json`).
- **Node 24.x** (`engines` in `package.json`, `frontend/.nvmrc`).
- ESLint 9 flat config extending `next/core-web-vitals` + `next/typescript`
  (`frontend/eslint.config.mjs`). No Prettier.
- Deployed on **Vercel** with Root Directory `frontend`; `frontend/vercel.json` pins the install
  to `npm ci --ignore-scripts --no-audit --no-fund`. Security headers and the four permanent
  redirects for deleted routes live in `frontend/next.config.ts`. Deploy mechanics and build
  triage are **`pipeline-deploy-vercel`**.

**No Tailwind, no CSS-in-JS, no CSS modules, no component library.** Do not reach for one.

## How styling actually works

**Read `DESIGN.md` (repo root) first** (the logo is fixed; everything else below is the system) — the visual system is *The Checked Proof*, and its rules are
enforced by review, not by a linter. The ones that trip people: pencil blue means "checked against a
public source" and nothing else (never a plain button — primary buttons are ink, `.btn-ink`); no
kicker or eyebrow above a heading; sentence case (uppercase only on `.stamp`); no arrow glyphs or
middle-dot captions; Literata sets claims, Schibsted Grotesk is the interface, mono is for real data
only; tabular figures only on an element that holds nothing but a number (this face widens commas
and periods under `tnum`); content never animates in — only `data-proof="scroll"` marks draw.

Four layers, and only four:

0. **The palette in TypeScript**, `frontend/src/lib/tokens.ts` — `INK`, `INK_2`, `GRAPHITE`,
   `PENCIL`, `CUT`, `HIGHLIGHT`, `BG`, the washes (`ACCENT*` are legacy aliases of the pencil), and
   the alpha helpers `ink()` / `bg()` / `accent()` / `cut()`. **Import these; never retype a
   hex literal or an `rgba()` triple in a component.** It exists because three surfaces cannot
   resolve `var()`: the `SourceGraph` canvas, the Satori-rendered `opengraph-image`, and SVG
   presentation attributes. `node tools/checks/check-token-parity.mjs` fails if it and
   `globals.css` disagree, so a colour change means editing both files in the same commit.
1. **CSS custom properties** in `frontend/src/app/globals.css` — `--color-bg`, `--color-text`,
   `--color-pencil`, `--color-cut`, `--color-graphite`, `--font-serif` / `--font-sans`, the `--text-*`
   role scale, `--space-*`, `--page-max`, `--section-pad`. This file is the design system. Change a token here, never a hard-coded value in a component.
2. **A small set of global classes**, also in `globals.css`, applied via `className`: `.btn` plus
   `.btn-ink` (primary; `.btn-accent*` are aliases) / `.btn-paper` / `.btn-outline` / `.btn-quiet`,
   `.chip`, `.tabs` / `.tab`, `.input` / `.label` / `.hint`, `.proof-table`, `.board` / `.sheet`,
   `.galley` / `.sidenote` / `.note`, `.stamp`, the `.mk-*` marks, `.link-accent-hover`,
   `.row-hover`, `.table-row`, `.next-page`, `.skip-link`. They exist because hover, press, focus
   and pseudo-element states cannot be expressed inline. The marks and notes are components in
   `components/Proof.tsx` (`Mark`, `Claim`, `SideNote`, `Endnotes`, `Galley`, `Stamp`, `Tick`).
3. **Everything else is an inline `style={{ … }}` object** in the component. That is the
   convention, ported from the design prototypes — a new section is inline styles referencing
   the tokens, not a new stylesheet.

Responsive behaviour is driven by **data-attribute hooks** that `globals.css` targets at
breakpoints: `data-cols` (collapses a grid to one column ≤1023px), `data-stack-sm` (≤719px),
`data-foot-cols`, `data-nav-links` / `data-nav-cta` / `data-nav-burger`, `data-scroll-x`
(scrollable + focus ring), `data-fluid-h` (≤359px), `data-margin` (galley margin folds ≤1023px).
Pencil marks draw when a container carrying `data-proof="scroll"` scrolls into view, driven by
`frontend/src/components/RevealController.tsx`; `data-reveal` is a no-op. Use the existing hooks rather than
adding a media query. README's *Responsive behaviour* section gives the three grid conventions
that keep the site from overflowing — read it before adding a grid.

## Folder geometry

```
frontend/src/
  app/         routes + Next conventions only: layout.tsx, page.tsx, product/page.tsx,
               globals.css, error.tsx, global-error.tsx, not-found.tsx,
               robots.ts, sitemap.ts, opengraph-image.tsx
               internal/lead-engine-demo/  ← components and data for the workspace preview, now
               served at /demos/lead-engine (the old route redirects); this folder keeps its own
               components and data files beside it instead of in components/
  components/  FLAT — no subdirectories. PascalCase.tsx, named exports.
  lib/         site.ts (routes, nav, footer, LinkedIn, per-page metadata), content.ts
```

- Pages are **server components** with a `default` export. Motion and interactivity are isolated
  into `"use client"` components: `Nav`, `RevealController`, `PlanModeDemo`, `ResultStats`,
  `OutputViews`, `LeadInspector`, `SourceGraph`, `SystemArchitecture`. Keep it that way — a
  `"use client"` on a page would drag the whole tree client-side.
- `Section.tsx` exports `Section` (the hairline-ruled full-bleed band every content block uses)
  and a **deprecated** `Kicker` — do not use it (no eyebrows above headings). A new section is a
  `<Section>`, not a bare `<section>`.
- `Logo.tsx` exports `LogoMark` and `Wordmark`; the mark is `PhiutoMark.tsx`, the pixel "gather" glyph on its red tile. **It is the logo and is never
  redrawn, recoloured or replaced** (a tick was tried once by mistake). Brand red (`BRAND`) is for the logo only.
  `SourceGraph.tsx` exports `ProductSourceGraph` — filename and export name differ, so grep for
  the export, not the file.

## Where copy lives

Mostly **inline in the component or page that renders it**. `frontend/src/lib/content.ts` holds
only `MARQUEE_SOURCES` (the sources sentence). `frontend/src/lib/site.ts` holds the structural strings: `routes`,
`navItems`, `footerColumns`, `LINKEDIN_URL`, `CONTACT_LABEL`, `TAGLINE_A` / `TAGLINE_B`,
`siteUrl`, `FAVICON`, and the `pageMetadata()` helper.

So: **changing nav, footer or the CTA means editing `lib/site.ts`; changing body copy means
editing the page or component itself.** There is no i18n and no CMS — one language, one copy of
each string. Grep for the sentence before assuming where it lives.

One standing content rule: the site publishes **no first-party performance numbers**. Figures on
the page are illustrative demo data inside the visual components. If a real metric is proposed,
it ships with its source or it does not ship (`content.ts` records why).

## The route table rule

**The public surface is the route table** (`routeTable` in `lib/site.ts`, ADR-0020): `/` (pitch),
`/product` (detail, with the scout and workspace sections), `/demos` (labelled Examples), `/scout`
(the live scout) and `/scout/run` (a run, by its link only). Sample pages under `/demos/*` are
`noindex`, absent from the sitemap and carry a "Sample data" strip. `/internal/lead-engine-demo`,
`/product/scout` and `/product/lead-engine` are retired and redirect (307) in
`frontend/next.config.ts`. Indexing of `/scout` follows `SCOUT_OPEN` (engine URL and privacy URL both
set). A new route goes into `routeTable` so the sitemap and the 404 derive from it.

`/company`, `/investors`, `/identity` and `/waitlist` were deleted and permanently redirect to `/`.
The waitlist form and its API route are gone. **The primary call to action is the scout; LinkedIn is
a quiet "Talk to the founder" text link. There are no forms on the marketing pages, no accounts and
no email capture** (the scout entry on `/scout` is the one input surface, and it posts only to the
engine).

"Add a signup form", "add a pricing page", "add an email capture", "put a contact form in the
footer" — these are **product decisions for the user, not coding tasks to just do**. Say what it
would cost (a new route, a form, likely a dependency, a server surface where there is none) and
ask. The same goes for moving depth onto the home page: home stays hero → problem → how →
what you get → CTA; product stays pipeline → system → source graph → CTA.

## Where authority lives

- `identity/*.md` is the **product and architecture authority**. `identity/00-README.md` routes
  between them; `identity/01-identity.md` is the positioning and the voice,
  `identity/02-product.md` the loop. The backend plan is
  `identity/12-engineering-architecture.md`, `identity/13-architecture-phase-1-goals.md` and
  `identity/14-search-engine-design.md`. `backend/` holds a deliberately reduced version of that
  plan — a local demo (ADR-0009) with a hosted mode for external clients (ADR-0011) — which only
  the scout pages call, through `frontend/src/app/scout/engineClient.ts`.
- Anything under `docs/backend/` is **withdrawn** — a dead DBOS + Bedrock stack from the
  pre-pivot procurement product, kept only as archive. Do not build from it or cite it.
- `docs/SUPPLY-CHAIN.md` is the rationale and residual-risk inventory for the guard.
- `README.md` owns the operational detail this skill deliberately does not repeat: *Running the
  frontend*, *Routes*, *The design system* values, *Responsive behaviour*, *Error pages*,
  *Accessibility*, *Deploying to Vercel*, *What is committed and what is not*. Read the relevant
  section rather than reconstructing it.
- README's *Working from the design* section points at a `design-demo/` bundle that is **not in
  this repo**. Do not go looking for it, and do not restore its look: `DESIGN.md`, `globals.css`
  and `Proof.tsx` are the live reference.

## Known state — do not "fix" these

- **The site is 320px-clean** (`scrollWidth` equals the viewport on `/`, `/product` and the demo at
  every stage). The old ~13px `/product` overflow is fixed; a regression there is a bug.
- **The palette meets AA for body text** (README's *Accessibility*). Keep it that way: muted text is
  `INK_2` or `GRAPHITE`, never `ink(0.4–0.6)`.
- `tools/guard/check-dead-css.mjs` reads the **production build** (`frontend/.next`): run it after
  `npm run build`, and never while `next dev` is serving the same `.next`.
- **The SEO/metadata surface breaks silently**: `app/sitemap.ts`, `app/robots.ts`,
  `app/opengraph-image.tsx`, and `pageMetadata()` in `lib/site.ts`. Adding or renaming a route
  means updating `routes` in `lib/site.ts` (the sitemap derives from it) and giving the page its
  own `pageMetadata()` — a page that declares `openGraph` replaces the parent's wholesale, so
  without it the link preview silently degrades. Nothing fails the build when you forget.
  Sample pages under `/demos/*` are absent from the sitemap on purpose.
- `siteUrl` derives from `NEXT_PUBLIC_SITE_URL`, else `VERCEL_PROJECT_PRODUCTION_URL`, else
  localhost. Add the *name* of any new env var to `.env.example`.

## Verify every change

No test suite, so the local build is the gate. CI runs the same three steps but **reports rather
than gates** (private repo, Free plan; Vercel deploys on push regardless):

```bash
cd frontend
npm run typecheck   # tsc --noEmit
npm run lint        # eslint
npm run build       # next build — must prerender every route
```

`build` is not optional: a prerender failure (a client hook in a server component, a bad metadata
shape) surfaces only there. Installing is `npm ci --ignore-scripts` — never `npm install`, which
re-resolves the `^` ranges and rewrites the lockfile.

## Standing constraints

The three non-negotiables — **no new npm dependencies**, **never commit/stage/push unprompted**,
**never create a branch** — are stated once in `.claude/CLAUDE.md` and are not repeated here.
Their owning skills: `pipeline-dependency-freeze`, `pipeline-commit-guard`. If `guard.sh` refuses,
or you touched anything under `tools/guard/`, go to `pipeline-supply-chain-guard` — never improvise
around a block.
