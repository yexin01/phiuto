# Phiuto

Goal-driven data acquisition. You define the goal; the agents find, acquire and
verify the data — and return it structured, with provenance.

This repository holds the web frontend, and beside it in `backend/` the **lead engine** — a
seller's website in (documents optional), a go-to-market playbook and worked leads out, on an OpenAI key from the
server's own environment. The site is static; only its scout pages call the engine, from the visitor's
browser, and only when it is built with `NEXT_PUBLIC_ENGINE_URL`. The engine also serves a UI of its own.
It runs as a local single-key demo on loopback, or in hosted mode for external clients, every run
on the operator's own key. [`backend/README.md`](backend/README.md) is how to run it,
[`docs/adr/0009-local-single-key-demo-backend.md`](docs/adr/0009-local-single-key-demo-backend.md)
and [`docs/adr/0011-hosted-bring-your-own-key-product.md`](docs/adr/0011-hosted-bring-your-own-key-product.md)
are where it deliberately departs from `identity/12`–`14`, and why.

```
phiuto/
├── frontend/      Next.js 15 (App Router) + TypeScript — the marketing site
├── backend/       Python — the lead engine: local demo or hosted product (see backend/README.md)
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

| Route                | What it is                                      | Listed?                         |
| -------------------- | ----------------------------------------------- | ------------------------------- |
| `/`                  | The pitch                                       | yes                             |
| `/product`           | The detail, with the scout and workspace sections | yes                           |
| `/demos`             | Examples: a sample run and a workspace preview, on fictional data | yes (the sub-pages are `noindex`) |
| `/scout`, `/scout/run` | The live scout and a run (reachable by its link) | `/scout` only when `SCOUT_OPEN` |

The home page is the pitch, the product page is the detail for whoever wants
it, Examples shows the product on fictional data, and the scout is the real
thing (a no-login public beta). See `docs/adr/0020-public-route-table-and-call-to-action-pair.md`.
`routeTable` in `src/lib/site.ts` is the single source for the nav, the footer,
the sitemap and the 404. `/company`, `/investors`, `/waitlist` and `/identity`
were removed and are permanently redirected to `/` in `next.config.ts`; their
content is in git history if it is ever wanted back.

The primary call to action is the scout ("Try the scout"). Contact is the founder's
LinkedIn (`LINKEDIN_URL` in `src/lib/site.ts`), a quiet "Talk to the founder" link in
the nav, the mobile menu, the contact band, the footer and the 404.

## The design system

**The Checked Proof.** Every surface is a fact-checked galley proof: claims are
set in type, and the checking is drawn on them in an editor's pencil. The full
system is [`DESIGN.md`](DESIGN.md) (tokens, rules, do's and don'ts, in the
DESIGN.md format) with a machine-readable sidecar at
[`.impeccable/design.json`](.impeccable/design.json); product truth is
[`PRODUCT.md`](PRODUCT.md). Read `DESIGN.md` before styling anything.

The short version:

- **Two voices.** Literata sets every claim (headlines, prose, a lead as a
  proof). Schibsted Grotesk is the checker (margin notes, interface, tables,
  buttons). Mono only for real data. Both load through `next/font/google`.
- **One colour, one meaning.** Pencil blue `#2152cc` means *checked against a
  public source* and nothing else, and is never a plain button colour (primary
  buttons are ink `#1b1b1b`). Graphite `#66665f` is inferred, red `#b8291a` is
  could-not-verify / gap / error, the highlighter `#ffe357` is the one reason to
  call. Paper is white; product figures sit on the pale `.board` as `.sheet`s.
- **Sentence case, no kickers.** No uppercase eyebrow above a heading, no
  arrow glyphs, no middle-dot captions. The one capitalised element is the
  `.stamp`.
- **Nearly square.** 2px radius on controls, hairline rules, almost no cards.
- **One motion grammar.** Content never fades or slides in. The pencil marks
  draw themselves once when their proof (`data-proof="scroll"`) scrolls into
  view; anything that loops carries a Pause control.

The logo is `PhiutoMark`: the pixel "gather" glyph on its red tile, unchanged (brand
red `#ec3013` exists only in the logo). `Logo.tsx` keeps `LogoMark` and `Wordmark` on
top of it.

**The entrance.** On the first visit of a browser session to `/` or `/product`, pixels
gather into the logo, the red tile floods in, "Phiuto" rises letter by letter and the
logo flies into the nav (`components/Intro.tsx`). An inline script in `<head>`
(`lib/intro.ts`) decides before first paint, so there is no flash; it is skipped for
returning visitors (`sessionStorage`), deep links (`#hash`), `prefers-reduced-motion` and
no-JS, and by click / Escape / the Skip button. `?intro=replay` plays it again. While it
runs the page is `inert`, paused and scroll-locked; a 7s failsafe removes the overlay if
the client never takes over.

Tokens live in [`frontend/src/app/globals.css`](frontend/src/app/globals.css) and
are mirrored in [`frontend/src/lib/tokens.ts`](frontend/src/lib/tokens.ts) for the
three surfaces that cannot read `var()` (the canvases, the OG image, SVG
attributes); `node tools/checks/check-token-parity.mjs` fails if the two drift.
The pencil-mark SVG data URIs in `globals.css` and the favicon in `lib/site.ts`
are a third copy of three colours; change them together.

Pages are server components. Motion is isolated into a few client components:

| Component            | What it does                                                        |
| -------------------- | ------------------------------------------------------------------- |
| `RevealController`   | draws the pencil marks of every `data-proof="scroll"` proof in view  |
| `Nav`                | scroll hairline, full-screen menu under 1024px                       |
| `PlanModeDemo`       | goal → plan → approval stamp → run; pausable                         |
| `OutputViews`        | the same dataset as a pipeline, an export, a gap report; arrow-key tabs |
| `LeadInspector`      | one lead opened up, set as a checked galley                          |
| `SystemArchitecture` | the checking desk: two runs traced down the rows; pausable           |
| `SourceGraph`        | the source-intelligence graph, 130 nodes, six agents; pausable       |
| `ProcessFlow`        | the three steps as a pixel stream: brief, approval gate, checks; pausable |
| `Intro`              | the once-per-session entrance (see above)                            |

`components/Proof.tsx` holds the primitives (`Mark`, `Claim`, `SideNote`,
`Endnotes`, `Galley`, `Stamp`, `Tick`). Under `prefers-reduced-motion: reduce`
every proof renders fully drawn and every figure settles to its end state; the
`SourceGraph` and the desk keep a settled frame rather than an empty one.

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
not stick to the last-tapped element on a touchscreen, and `.btn`, `.chip`, `.tab` and the
nav CTA get a 44px minimum height under `pointer: coarse`.

320px is the supported floor.

## Error pages

| File | When it shows |
| ---- | ------------- |
| `src/app/not-found.tsx` | any unknown URL — returns a real 404 and lists every page the site has |
| `src/app/error.tsx` | a render failure under the root layout; keeps the nav and offers "Try again" |
| `src/app/global-error.tsx` | a failure in the root layout itself; renders its own `<html>`/`<body>` |

## Accessibility

- `header` / `main` / `footer` landmarks and a skip link to `#main`.
- The mobile menu is a `role="dialog" aria-modal="true"` with a focus trap;
  Escape closes it and returns focus to the menu button.
- The output panels are a real `tablist` with roving focus and arrow keys, and
  all three stay mounted (inactive ones `hidden`) so each tab's `aria-controls`
  points at an element that exists.
- Margin notes are `aria-hidden` and the same notes are read as an ordered list
  of endnotes, so a screen reader gets them in reading order.
- Anything that loops (`PlanModeDemo`, `SystemArchitecture`, `SourceGraph`) has
  a visible Pause / Play control (WCAG 2.2.2) and pauses offscreen and in a
  hidden tab. Under `prefers-reduced-motion` nothing loops.
- Horizontally scrollable regions are tab stops, so `[data-scroll-x]` gives them
  a visible focus ring.

**Contrast.** Body text is AA everywhere: ink 17.2:1, secondary ink 9.6:1,
graphite 5.8:1, pencil 6.7:1, red 6.2:1 on paper. Ink at partial alpha is for
rules and fills, never for text. A mark that must be seen but is not a verdict
(an unvisited source, a path taken) is ink at half strength (3.3:1); non-photo
blue is the board's grid only.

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

Security headers (a Content-Security-Policy, `Cross-Origin-Opener-Policy`,
`nosniff`, `Referrer-Policy`, `X-Frame-Options`, `Permissions-Policy`, HSTS)
are set in `next.config.ts`. The CSP loads scripts, styles, fonts and images
only from the site, and lets a page connect only to the site and the scout's
engine (`NEXT_PUBLIC_ENGINE_URL`). It still allows inline scripts: Next inlines
its RSC payload, and a nonce policy would make every page dynamic and give up
static prerendering.

## Working from the design

**The design bundle is not in this repository, and no longer sets the look:
`DESIGN.md` does.** It is the exported Claude
Design handoff (`phiuto-home.dc.html`, `phiuto-product.dc.html`, the pitch
deck's `modernist.css`), it has never been tracked in git and it is not present
in a clone — ask the founder for it. Earlier versions of this README listed a
`design-demo/` directory at the repository root and called it "the visual source
of truth"; no such directory exists here.

What the bundle holds, when you have it: the `.dc.html` files are prototypes,
not production code — they run on a small client runtime (`support.js`) that
compiles `style-hover` attributes into pseudo-class rules and `<sc-if>` /
`<sc-for>` into control flow. Read them for the *visual* contract — px values,
colours, copy — and implement in React. Nothing in `frontend/` imports from
them, which is why the site builds without them.

## What is committed and what is not

Committed: application source, configuration, this README, and the shared agent
harness under `.claude/`. **Not** the design bundle — it has never been in this
repository (see "Working from the design").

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
