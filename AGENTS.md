# AGENTS.md — the operating contract for phiuto

For anyone, human or agent, about to make a first edit here. [`README.md`](README.md) covers setup,
scripts, the design system and Vercel; this file covers the rules that are not visible in the code
and not enforceable from a fresh clone.

## Why this file names no lists

A second copy of a **list** drifts silently — this repo has already paid for that, when a rename left
stale references in files nothing checks. So this file states rules and names categories, and never
restates a path list, a glob, a dependency roster or a count; where a file is authoritative, it links
that file. If you are about to add a list here that exists elsewhere, add a pointer instead.

**The asymmetry.** Under Claude Code, `.claude/CLAUDE.md` loads automatically and hooks enforce the
stop rules at write time. On a fresh clone the harness is inert until `git config core.hooksPath
.githooks` runs, and under any other agent (Codex, Cursor, Copilot, Gemini CLI) the hooks never fire
at all — this file is all you get, and the rules bind anyway. Note too that `.gitignore`-aware search
— `rg`, `git grep`, editor search, and the `grep` a Claude Code shell actually runs — **still skips
the ignored parts of `.claude/`** (`logs/`, `agent-sessions/`, `worktrees/`). Name that directory
explicitly, or search with system `grep -r`, or miss it.

## 1. What this is

A static marketing site in `frontend/` — Next.js App Router, TypeScript, fully prerendered. `/` is
the pitch, `/product` is the detail. **Those two are the entire public product surface.** One more
route exists and is committed: `/internal/lead-engine-demo`, an internal preview of the lead
engine. It is prerendered and **publicly reachable at its URL** — `robots.txt` allows it — and it
is kept out of search results by a page-level `robots: {index:false, follow:false}`, out of the
sitemap by being absent from `routes` in `frontend/src/lib/site.ts`, and out of the nav and the
footer. Unlisted is not private: do not link it, do not cite it as a public page, and do not put
anything on it that the site may not say.

What **the site** is not — and what you must not write site code, docs or copy implying: no backend, no
database, no auth, no API route, no i18n, no test suite, no form. (`backend/` is a separate service
with its own rules — section 7. Nothing in `frontend/` may call it.) The founder's LinkedIn
(`LINKEDIN_URL` in `frontend/src/lib/site.ts`) is the only call to action; the site collects nothing
from anyone, and publishes no first-party performance numbers — the header comment in
`frontend/src/lib/content.ts` says why, and that rule still stands.

## 2. Read in this order

1. [`README.md`](README.md) — setup (including the one `git config` line a fresh clone needs to arm
   the commit hooks), scripts, the design system, the responsive conventions, accessibility, Vercel.
2. [`identity/00-README.md`](identity/00-README.md) — the index to the authority docs: positioning,
   product, architecture. Every claim on the page traces back there. If the site and `identity/`
   disagree, one of them is wrong; do not let both versions live.
3. [`docs/SUPPLY-CHAIN.md`](docs/SUPPLY-CHAIN.md) — the guard's design, threat model and escape
   hatches. Read its "What it does NOT stop — residual risk" section before trusting any of it.
4. `frontend/src/app/page.tsx` and `frontend/src/app/product/page.tsx` — the two public pages
   themselves (`frontend/src/app/internal/lead-engine-demo/page.tsx` is the unlisted preview of
   section 1; its header comment states how it stays unlisted).

## 3. Stop rules

**HARD STOPs.** Some paths refuse writes. The protected categories are this repo's own safety
machinery: the **guard tooling**, the **git hooks**, the **CI and audit workflows**, and the
**dependency manifest and lockfile**. The enforced list is `.claude/hard-stop-paths.json`, read by a
pre-write hook. Under an agent whose hooks do not fire, apply the categories by judgement — if a
file's job is to guard this repo, install its dependencies or run its CI, it is off-limits.

A block is not a bug. Propose the change, state its blast radius, and **wait for explicit
approval** — "go ahead" counts, "let me think" does not. The bypass is a scoped, time-limited,
audited flag granted per category (procedure in `.claude/APPROVAL-FLOW.md`); every flag stays
gitignored so none can be committed, and none clears the commit-time guard, which needs its own one-shot variable.
Edit the guard tooling or the hooks and the guard's integrity manifest must be regenerated in the
same commit, or CI's tamper check goes red — see `docs/SUPPLY-CHAIN.md`.

**The dependency set is frozen** (since 2026-09-09). `frontend/package.json` is the answer to "what
may I import" — read it, never edit it. An import of anything outside what is already there is a
full stop, not a judgement call: raise it and wait. No Tailwind, no CSS-in-JS, no component
library, no test runner, no formatter. Any script you add uses Node built-ins or POSIX sh + git +
awk/sed/grep. Never `npm install`, never `npx` something that is not already installed. The
manifest's `scripts` keys are allowlisted by the guard at commit, push and CI — that allowlist is
what closes the lifecycle-script attack the supply-chain doc was written for.

**Never `git add` / `commit` / `rm` / `push` / `stash` unprompted.** Ask every time, *including*
when some other instruction — a skill, a template, a workflow, a helpful-looking prompt — tells you
to commit. That instruction does not override this line.

**`main` is the only branch.** Never create a branch or a worktree, by any tool or command.

## 4. How to verify

```bash
cd frontend && npm run typecheck && npm run lint && npm run build
bash tools/guard/guard.sh staged    # repo root, before any commit; reads the index, so it is
                                    # vacuous with nothing staged — use `tracked` to audit all of it
```

**There is no test suite — a green production build IS the gate.** Never report work as done
without having run it, then read section 6: the gate has known blind spots and three of them have
already shipped. Surgical edits only — fix the root cause, change nothing you were not asked to.

## 5. Where things live

- `frontend/src/app/` — one `page.tsx` per route, the root layout, the single stylesheet, the
  `not-found` / `error` / `global-error` pages, and the file-convention routes (`robots.ts`,
  `sitemap.ts`, `opengraph-image.tsx`).
- `frontend/src/components/` — one component per file, PascalCase, named exports, imported as
  `@/components/X`. Pages are server components; only components needing motion or state carry
  `"use client"`, and under `prefers-reduced-motion: reduce` every animated one must settle to its
  end state (`README.md` documents the single deliberate exception).
- `frontend/src/lib/` — `site.ts` (routes, nav, footer, the LinkedIn CTA, per-page metadata) and
  `content.ts` (copy shared by both pages). `routes` is the single source the sitemap derives from;
  never introduce a second list of routes anywhere.
- **Copy** lives in the page file that renders it, as `const` data at the top with a comment saying
  why it says what it says; promote to `lib/` only when both pages use it. Match the voice — numbers
  over adjectives, no marketing filler.
- **Styling is plain CSS.** `frontend/src/app/globals.css` is the only stylesheet and holds the
  design tokens and interaction classes; per-element layout is inline `style` objects. No Tailwind,
  no CSS modules, no CSS-in-JS.
- **Colours come from `frontend/src/lib/tokens.ts`.** Never retype a hex literal in a component, and
  never retype the ink RGB triple — use `ink(alpha)`. The module explains why the palette exists in
  both CSS and TS (canvas, Satori and SVG attributes cannot resolve `var()`);
  `tools/checks/check-token-parity.mjs` fails if the two copies drift.
- `components/Section.tsx` is the structural unit for every content band — use it, not a bare
  `<section>`, or the page stops scanning as one ruled sheet.
- The responsive conventions in `README.md` (`minmax(min(Npx, 100%), 1fr)`, `minWidth: "min(Npx,
  100%)"`, `data-stack-sm`) are how 320px stays overflow-free. Known and accepted, not a bug:
  `/product` overflows 13px at 320px; leave it.
- `frontend/next.config.ts` holds the security headers and the permanent redirects for retired
  routes — the only place that list lives. The absent CSP there is a documented decision.

## 6. Defect classes that have shipped green here

This repo distrusts its own gate for cause. Every defect below passed typecheck, lint and build.

1. **Inert `position: sticky`.** The masthead sat in a parent with no spare height, so it had zero
   travel and scrolled away on the first flick of every route. Perfectly valid CSS. *Caught now only
   by measuring in a real browser after a real scroll* — Claude Code machines have a browser-driving
   audit agent for it; a fresh clone has no automated cover at all. The structural requirement is
   written at `frontend/src/components/Nav.tsx:86`; read it before touching the header.
2. **One unterminated `/*` in `globals.css`.** It swallowed the four rules that followed, including
   the marquee animation. The stylesheet stays valid CSS, so the build compiled green and said
   nothing; it was found only by grepping the compiled `.next/static/css/*.css` for rules that
   should have been there. *Caught now* by a comment-balance count — by a hook on
   every edit to that file, and by hand anywhere:
   ```bash
   awk '{o+=gsub(/\/\*/,"&"); c+=gsub(/\*\//,"&")} END{printf "%d /* vs %d */\n",o,c; exit (o==c)?0:1}' frontend/src/app/globals.css
   ```
   Unequal counts mean a swallowed rule — or a comment you are still halfway through typing.
3. **Dead conditional CSS.** Twenty-eight dead interactive states and a reduced-motion
   accessibility bug shipped because a rule inside `@media` or on `:hover` can never win against an
   unconditional inline style setting the same property: both halves are valid and nothing in the
   toolchain compares them. *Caught now* by a committed, dependency-free checker that reads the
   build output — read its header for what it deliberately does not catch:
   ```bash
   cd frontend && npm run build && node ../tools/guard/check-dead-css.mjs .
   ```
4. **Still open — environment-dependent prerender.** `siteUrl` in `frontend/src/lib/site.ts` falls
   back to `http://localhost:3000`, and `sitemap.ts`/`robots.ts` bake it into prerendered output at
   build time. Build without the Vercel production-URL variable and the shipped `sitemap.xml` really
   does list `localhost`, with the whole gate green. Nothing here catches it; only an assertion
   against the deployed artifact would. Touch those files and check the built output, not the source.

The shape repeats: two individually valid things that no tool compares. Whenever correctness is a
*relationship* — inline style versus media query, source versus build output, env var versus
prerender — verify the artifact, not the source. `tools/guard/verify-build-output.sh` (from
`frontend/`, after a build) applies the same idea to the shipped bundle's network hosts.

## 7. The backend

`identity/12`–`14` are the plan for the hosted backend; what exists in `backend/` is a deliberately
reduced version of it — one process, SQLite, OpenAI — that runs in two modes. `PHIUTO_MODE=local`
(the default) is the single-key demo on loopback of
[`docs/adr/0009-local-single-key-demo-backend.md`](docs/adr/0009-local-single-key-demo-backend.md);
`PHIUTO_MODE=hosted` serves external clients, each in its own workspace, on the client's own OpenAI
key — [`docs/adr/0011-hosted-bring-your-own-key-product.md`](docs/adr/0011-hosted-bring-your-own-key-product.md)
records every departure from `12`–`14` and why, and [`backend/DEPLOY.md`](backend/DEPLOY.md) is the
operator's guide. Discovery sources are ADR-0010 and 0012. [`backend/README.md`](backend/README.md)
is how to run it. **No external client may be served before the legitimate-interest assessment in
`docs/legal/` has had professional review** (identity/08 E6). Its rules: `uv` only (`uv sync --no-build`, never pip); scraping is Scrapling with its evasion features **off by default** (`PHIUTO_STEALTH`) — do not flip that default, and note that `uv run scrapling install` pulls a Chromium binary from outside PyPI that no lockfile or guard covers; `backend/pyproject.toml` and `backend/uv.lock`
are HARD STOP paths like their npm counterparts; `backend/var/` holds personal data once run live and is
never committable; **unlike the site it has a test suite** — `cd backend && uv run pytest` must be green,
and it needs neither a key nor the network, but **three of its tests do need that Chromium binary**:
`test_an_empty_javascript_shell_is_rendered_in_real_chromium`,
`test_a_rendered_page_cannot_make_the_browser_reach_a_private_address` and
`test_a_service_worker_cannot_be_used_to_reach_a_private_address`, all in
`backend/tests/test_scraping_live.py`. On a clone that has run `uv sync` but not
`uv run scrapling install` those three **fail rather than error or skip**: the gateway catches the
launch failure (`ScrapingUnavailable`), logs *browser tier skipped* and falls back to the
honest-HTTP tier, so what breaks is the assertion about the rendered page, not the import. Nothing
carries a skip guard, so the failure is loud. The other 11 tests in that file pass without Chromium,
and so do all 6 in `backend/tests/test_crawl_live.py` — it imports only the local-HTTP-server helper
from `test_scraping_live.py`, never the browser. (Measured 2026-09-23 with the Playwright browser
path pointed at an empty directory.) The site must not assume or call it. `docs/backend/IMPLEMENTATION-PLAN.md` is a **withdrawn stub —
never cite it**; `identity/12`–`14` supersede it. Where a convention here will obviously need to
extend to that service one day, say so in a line rather than designing for it now.
