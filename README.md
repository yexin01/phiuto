# Phiuto

Goal-driven data acquisition. You define the goal; the agents find, acquire and
verify the data — and return it structured, with provenance.

This repository holds the web frontend. A Python backend will live beside it in
`backend/`.

```
phiuto/
├── frontend/      Next.js 15 (App Router) + TypeScript — the marketing site
├── design-demo/   Claude Design handoff bundle — the visual source of truth
├── backend/       (not yet) Python API
├── .env.example   template; copy to frontend/.env.local and fill in
└── .gitignore
```

## After cloning

```bash
git config core.hooksPath .githooks   # required - arms the commit guard
```

Hooks live in `.git/config`, which is not part of the repository, so a fresh
clone is unguarded until that line is run. CI re-runs the identical checks, so
an unwired clone loses fast feedback, not coverage.

## Running the frontend

```bash
cd frontend
npm ci --ignore-scripts   # NOT `npm install` - see docs/SUPPLY-CHAIN.md
npm run dev               # http://localhost:3000
```

`npm ci` installs exactly the versions in `package-lock.json` and fails if the
lockfile and `package.json` disagree. `npm install` re-resolves the `^` ranges
against the live registry and rewrites the lockfile. `--ignore-scripts` blocks
install-time code execution; verified safe here, because every native binary in
this tree is a plain `optionalDependency` with no install script.

Other scripts:

```bash
npm run build        # production build
npm run start        # serve the production build
npm run typecheck    # tsc --noEmit
npm run lint         # eslint
```

## Routes

| Route      | Prototype it implements  |
| ---------- | ------------------------ |
| `/`        | `phiuto-home.dc.html`    |
| `/product` | `phiuto-product.dc.html` |

Two public pages: the home page is the pitch, the product page is the detail
for whoever wants it. `/company`, `/investors`, `/waitlist` and `/identity`
were removed and are permanently redirected to `/` in `next.config.ts`; their
content is in git history if it is ever wanted back.

Contact is the founder's LinkedIn (`LINKEDIN_URL` in `src/lib/site.ts`) — the
only call to action on the site, in the nav, the mobile menu, both red poster
fields, the footer and the 404.

## The design system

Archivo only · `#f3f2f2` ground · `#201e1d` ink · `#ec3013` accent used as a
poster field, never as decoration · 2px rules and 1px hairlines · zero radius ·
flush left · numbers over adjectives.

The mark is `PhiutoMark` — a pixel "gather" glyph on the design's 7px grid,
with every presentation the identity board locked: the red tile, the dark badge
circle, and the naked ink mark. The full spec used to live at `/identity`; that
page is gone, so `PhiutoMark` itself is now the reference. The previous stroke
mark survives as `LogoMark`, used only on the accent poster band where a red
tile cannot sit.

All of it lives as tokens and interaction classes in
[`frontend/src/app/globals.css`](frontend/src/app/globals.css), ported from
`design-demo/phiuto-pitch-deck/project/modernist.css`. Change a value there
rather than in a component.

Pages are server components. Motion is isolated into a few client components:

| Component            | What it does                                                       |
| -------------------- | ------------------------------------------------------------------ |
| `RevealController`   | staged scroll reveals for every `[data-reveal]` element, site-wide  |
| `Nav`                | read-progress rule, scroll shadow, full-screen menu under 1024px    |
| `PlanModeDemo`       | the hero's looping goal → plan → run → re-plan → deliver sequence   |
| `ResultStats`        | the four headline numbers, counted up on first view                 |
| `OutputViews`        | the same dataset as a pipeline, as an export, as a gap report       |
| `LeadInspector`      | one lead opened up — evidence, provenance, confidence               |
| `SourceGraph`        | the live source-intelligence graph — 130 nodes, six crawling agents |
| `SellingTimeCalculator` | home `#calculator` — the visitor's own hours and costs, run through visible arithmetic (`lib/roi.ts`); publishes no number of ours |
| `BriefBuilder`       | product `#brief` — the first half of the scouting interview: a brief in, a stated / inferred / unknown seller model, questions and plan out (`lib/brief.ts`) |

Two more are server components with no state: `ParityBand` (home `#difference`, the filter-versus-goal
table with the table stakes conceded first) and `Faq` (product `#faq`, plain `<details>`).
`ToolParts` holds the pieces the two tools share.

The two tools run entirely in the browser and send nothing anywhere — the site still collects nothing
from anyone. Their state lives in the component, in `localStorage` on the visitor's own device, and,
only when the visitor presses *Copy share link*, in the URL fragment (`#calc=…`, `#brief=…`), which a
server never receives. A link is applied once and then removed from the address bar
(`consumeShareHash` in `lib/browser.ts`), so it cannot outrank the visitor's later edits. *Print* works
through `data-print-area` and the `@media print` block in `globals.css`.

Under `prefers-reduced-motion: reduce` all of them settle straight to their end
state, with one deliberate exception: `SourceGraph` slows its crawling agents to
35% rather than freezing, because a graph stopped dead reads as broken rather
than as still. `SourcesMarquee` (not a table entry — it has no state) swaps its
scrolling track for the static list; the track's `display` lives in
`.marquee-track` in `globals.css`, not inline, because an inline value would
outrank the media query and render both copies at once.

## Responsive behaviour

Verified with no horizontal overflow on every route from **320px to 1920px**.

| Breakpoint | What changes |
| ---------- | ------------ |
| `≤ 1023px` | `[data-cols]` grids collapse to one column; nav links become the full-screen menu |
| `≤ 719px`  | `[data-stack-sm]` label/description rows stack, so the text keeps a full measure instead of being squeezed into a narrow column |
| `≤ 559px`  | the footer drops to a single column |

Three conventions keep it that way, and they are worth knowing before adding a
section:

- **`repeat(auto-fit, minmax(min(Npx, 100%), 1fr))`**, never a bare
  `minmax(Npx, 1fr)`. A bare floor is a hard minimum and overflows once the
  container is narrower than `N`.
- **`minWidth: "min(Npx, 100%)"`** on flex items, for the same reason. The hard
  `minWidth` values inside `overflow-x: auto` regions are deliberate — that is
  how the wide tables and diagrams stay scrollable instead of shrinking.
- **`data-stack-sm`** on any grid pairing a fixed label column with a
  description.

Hover styling sits behind `@media (hover: hover) and (pointer: fine)` so it does
not stick to the last-tapped element on a touchscreen, and `.btn` gets a 44px
minimum height under `pointer: coarse`.

Known limit: below 320px (a Galaxy Fold cover screen) the hero heading still
pushes about 20px past the viewport. 320px is the supported floor.

## Error pages

| File | When it shows |
| ---- | ------------- |
| `src/app/not-found.tsx` | any unknown URL — returns a real 404 and lists every page the site has |
| `src/app/error.tsx` | a render failure under the root layout; keeps the nav and offers "Try again" |
| `src/app/global-error.tsx` | a failure in the root layout itself; renders its own `<html>`/`<body>` |

## Accessibility

- `header` / `main` / `footer` landmarks and a skip link to `#main`.
- The mobile menu is a `role="dialog" aria-modal="true"` with a focus trap;
  Escape closes it and returns focus to the burger.
- The results table is a CSS grid, so it carries `table` / `row` /
  `columnheader` / `cell` roles explicitly — otherwise the headers are not
  associated with their cells.
- All three output panels stay mounted (inactive ones `hidden`) so each tab's
  `aria-controls` points at an element that exists.
- Horizontally scrollable regions are tab stops, so `[data-scroll-x]` gives them
  a visible focus ring.

**Known, and a design decision rather than a bug:** the brand palette does not
meet WCAG AA for normal-size text. White on the `#ec3013` accent measures
3.76:1, and the muted greys run down to 2.10:1 — both inherited verbatim from
the design prototypes. Large text still clears the 3:1 bar. Fixing it means
changing the brand colours, so it is left as-is deliberately.

## Deploying to Vercel

The app lives in `frontend/`, not at the repository root, so when importing the
repo set **Root Directory → `frontend`**. Everything else is detected: Next.js
framework preset, `npm run build`, Node from `.nvmrc`. No environment variables
are required for the first deploy.

The build is fully static — all 9 routes prerender, plus `robots.txt` and
`sitemap.xml`. `siteUrl` in `src/lib/site.ts` derives the absolute origin from
`VERCEL_PROJECT_PRODUCTION_URL` automatically, so metadata, robots and the
sitemap are correct on Vercel with no configuration. Once a custom domain is
attached, set `NEXT_PUBLIC_SITE_URL` to it.

Security headers (`nosniff`, `Referrer-Policy`, `X-Frame-Options`,
`Permissions-Policy`, HSTS) are set in `next.config.ts`. A strict
Content-Security-Policy is deliberately absent — the reveal bootstrap is an
inline script, so a real CSP needs per-request nonces, which would make every
page dynamic and give up static prerendering.

## Working from the design

`design-demo/` is the exported Claude Design bundle. The `.dc.html` files are
prototypes, not production code: they run on a small client runtime
(`support.js`) that compiles `style-hover` attributes into pseudo-class rules
and `<sc-if>` / `<sc-for>` into control flow. Read them for the *visual*
contract — px values, colours, copy — and implement in React. They are reference
material; nothing in `frontend/` imports from them.

## What is committed and what is not

Committed: application source, configuration, the design bundle, this README, and
the shared agent harness under `.claude/`.

Never committed (see [`.gitignore`](.gitignore)): `.env` files and any real
credentials, `node_modules/`, `.next/` and other build output, Python virtualenvs
and caches, coverage and test artefacts, `.vercel/`, editor and OS files, and
local assistant state (`.remember/`, `CLAUDE.local.md`).

`.claude/` is **partly committed** (ADR-0007). Shared, so every developer gets the
same setup: `CLAUDE.md`, `hooks/`, `agents/`, `commands/`, `skills/`,
`hard-stop-paths.json`, `statusline.sh`. Machine-local, and ignored: `logs/`,
`agent-sessions/`, `worktrees/`, `.audit.log`, and every `.*-approved` flag - each
one a four-hour HARD STOP bypass that must never reach a clone.

`.claude/settings.json` can never be committed: `tools/guard/guard.sh` refuses it
by name, and `allowlist.txt` cannot exempt it. After cloning:

```bash
cp .claude/settings.example.json .claude/settings.json
git config core.hooksPath .githooks
```

Adding a file under `.claude/`? `.gitignore` is deny-by-default there, so add the
matching `!` re-include line in the same commit or it silently will not ship.

Secrets go in `frontend/.env.local`, which is ignored. Add the *name* of any new
variable to `.env.example` so the next person knows it exists.
