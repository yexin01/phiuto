---
name: pipeline-deploy-vercel
description: 'Gets a phiuto change from main onto the live Vercel site and diagnoses the deploy or build when it misbehaves. Fires on "deploy", "push to prod", "ship the site", "the build is failing on Vercel", "why is the site not updating", "check the deploy", "roll it back", a red Vercel log, or a question about frontend/vercel.json, npm ci --ignore-scripts, or verify-build-output.sh. Covers pre-push checks, Next 15 build-failure triage, NEXT_PUBLIC_* variables and rollback; README.md owns first-time setup. Not the pre-commit pass (pipeline-commit-guard) or a guard.sh refusal (pipeline-supply-chain-guard).'
---

# Deploying phiuto to Vercel

First-time project setup — Root Directory `frontend`, framework preset, Node from
`frontend/.nvmrc`, no environment variables required — is in **README.md → "Deploying to
Vercel"**. This skill is what happens on every push after that.

## The path a change takes

```
edit
  → npm run typecheck / lint / build   your machine   type, lint and prerender errors
  → git commit → .githooks/pre-commit  guard.sh staged  secrets, forbidden paths,
                                                        lockfile shape, new dotfiles
  → git push   → .githooks/pre-push    guard.sh range   re-audits the WHOLE range, so a
                                                        bypassed or rebased/cherry-picked
                                                        commit is still caught
  → GitHub main → ci.yml job "verify"  REPORTS   guard tamper check, action pins, guard.sh
                                                 range, cooldown, signatures, npm ci + lockfile
                                                 unchanged, typecheck, lint, build, host
                                                 baseline, audit
             ↘  Vercel build           SHIPS     npm ci --ignore-scripts, next build
  → live
```

## CI reports; it does not gate

`.github/workflows/ci.yml` says so in its own header: the repo is private on a Free plan, so
required status checks are unavailable and **Vercel deploys on push regardless of the verify
job's result**. The same `push` to `main` triggers both; they run concurrently, and Vercel
never waits for the green check. Two consequences:

1. A red CI run means "go and look", not "the bad thing was stopped" — that commit is already
   building on Vercel.
2. The only layer that can actually *stop* a bad commit is the pre-push hook on the machine
   doing the pushing, and a hooks-bypassed push walks straight past it. After a fresh clone
   the hooks are not armed at all until `git config core.hooksPath .githooks` runs
   (`core.hooksPath` lives in `.git/config`, which is not part of the repo).

## Before you push, run what Vercel runs

```bash
cd frontend
npm ci --ignore-scripts --no-audit --no-fund    # only when package-lock.json changed
npm run typecheck
npm run lint
npm run build
sh ../tools/guard/verify-build-output.sh
```

That `npm ci` is character-for-character the `installCommand` in `frontend/vercel.json` —
the point is to reproduce the builder, not to approximate it. The whole pass costs about 15
seconds. A healthy build prints every route marked `○ (Static)` — `/`, `/product`, `/demos`,
`/demos/lead-engine`, `/demos/scout`, `/demos/scout/run`, `/scout`, `/scout/run`, `/_not-found`,
`/opengraph-image`, `/robots.txt`, `/sitemap.xml` (the route table is `routeTable` in `lib/site.ts`) — and the host
check then prints `verify-build-output: ok - 6 host(s), all in the baseline`. Anything marked
`ƒ (Dynamic)` means something reached for a request at prerender time.

There is **no test script** in `frontend/package.json` — only `dev`, `build`, `start`, `lint`,
`typecheck`. The production build is the test; do not invent `npm test`. **pipeline-commit-guard**
runs this same set before a commit, so start there if the change is not committed yet.

## Why `--ignore-scripts` is in the install command

- **`npm ci`** installs exactly the committed `frontend/package-lock.json` and fails if
  `package.json` and the lockfile disagree — the Vercel build resolves nothing on its own.
- **`--ignore-scripts`** means no `preinstall`/`install`/`postinstall` hook executes on the
  builder. Install-time script execution is the primary way a compromised npm release runs
  code, and this repo has been under a dependency freeze since a registry malware incident.

The consequence is real and accepted: **a dependency that genuinely needs a postinstall
script will not work here.** That is the intended outcome, not a bug to route around. The one
allowlist is `tools/guard/allow-install-scripts.txt` — exact `name@version`, so a version bump
re-triggers review — read by both CI and the pre-commit hook. Adding to it means adding or
changing a dependency: go to **pipeline-dependency-freeze** first.

## The shipped-bundle host check

`tools/guard/verify-build-output.sh` runs from `frontend/` after `next build`. It greps
hostname literals out of `.next/static/**/*.{js,css}` (what browsers download) and
`.next/server/**/*.html` (what they are served, inline flight-data scripts included), then
diffs them against `tools/guard/build-output-hosts.txt`. That baseline is six entries
today: `datacvr.virk.dk` (the Danish register link the scout shows), `github.com`, `nextjs.org`, `react.dev`, `www.linkedin.com`, `www.w3.org`. The file is hashed in `SHA256SUMS`, so re-baselining it also means regenerating the manifest in the same commit.

A small marketing site with no forms and no analytics has no business phoning anywhere, so
any *new* destination needs an answer — a tracker someone added, a public env var pointing
somewhere unexpected, or an exfiltration endpoint. A raw IP is a stop-and-investigate. If you
changed this on purpose, re-baseline deliberately and read the diff:

```bash
cd frontend && sh ../tools/guard/verify-build-output.sh --write-baseline
git diff -- tools/guard/build-output-hosts.txt
```

Two stated limits, so it does not create false confidence: it matches hostname *literals*, so
a destination assembled by concatenation or base64 walks past it; and `.next/server/**/*.js`
is deliberately not scanned at all — framework doc URLs there drown the signal.

## Build-failure triage, most likely first

Reproduce locally first, with the exact commands above. `next dev` is not evidence — dev and
the production build differ in precisely the ways that break builds.

1. **Server/client component boundary.** The App Router default is a server component. Using
   `useState`/`useEffect`/`onClick`/a browser global without `"use client"` at the top of the
   file fails the build. The ten files that legitimately carry the directive are the
   interactive ones: `frontend/src/app/error.tsx`, `frontend/src/app/global-error.tsx`, and the components
   `Nav`, `LeadInspector`, `OutputViews`, `PlanModeDemo`, `ResultStats`, `RevealController`,
   `SourceGraph`, `SystemArchitecture`.
2. **Works in dev, fails in the build.** Almost always prerender-time access to something
   that exists only in a browser (`window`, `document`, `localStorage`, `matchMedia`) from a
   module evaluated during static generation. Move it into an effect, or a client component.
3. **Metadata and route handlers.** `frontend/src/app/robots.ts`, `frontend/src/app/sitemap.ts` and
   `frontend/src/app/layout.tsx` read `siteUrl` from `frontend/src/lib/site.ts` at build time; a bad value
   throws in `new URL(siteUrl)` and fails everything. `frontend/src/app/opengraph-image.tsx` also runs
   at build time but does *not* touch `siteUrl` — it fetches Literata and Schibsted Grotesk (four
   font instances) from Google Fonts and returns `null` on failure by design, so a font outage degrades the card, not the build.
4. **Node version mismatch.** `frontend/.nvmrc` pins `24` (what CI's `setup-node` reads) and
   `engines.node` in `frontend/package.json` pins `24.x`. Your shell may be on a different
   major — check `node -v` before trusting a local reproduction. A failure that appears only
   on Vercel is often just this.
5. **Lockfile drift.** `npm ci` fails outright when `package.json` and `package-lock.json`
   disagree; CI has a dedicated `git diff --exit-code -- frontend/package-lock.json` step for
   the case where `npm ci` rewrote it.
6. **Guard tamper check.** If the red step is "The guard has not been tampered with", nothing
   is wrong with the site — `tools/guard/SHA256SUMS` was not regenerated after a guard edit.
   See **pipeline-supply-chain-guard**.

## Environment variables

`.env.example` at the repo root lists the only two the app knows about, both commented out
because neither is required:

- `NEXT_PUBLIC_SITE_URL` — set only once a custom domain is attached. Until then
  `frontend/src/lib/site.ts` derives the origin from Vercel's own `VERCEL_PROJECT_PRODUCTION_URL`,
  which is why production and previews both resolve correctly with zero configuration.
- `NEXT_PUBLIC_API_URL` — unused; the Python backend does not exist yet.

Real values go in `frontend/.env.local`, which `.gitignore` excludes (`.env.*`, with an
`!.env.example` exception). Add the **name** of any new variable to `.env.example` so the
next person knows it exists — never the value.

`NEXT_PUBLIC_*` variables are **inlined into the shipped JavaScript at build time** — public,
readable straight out of the bundle. That is the tie back to the host check: a `NEXT_PUBLIC_`
URL pointing at a new host surfaces as a new entry against `build-output-hosts.txt`. A value
that must stay secret cannot be `NEXT_PUBLIC_`, and a fully static site has nowhere else to
put it — that is a backend's job.

## "The site is not updating"

Walk it in this order; each step is cheap and rules out the ones below it.

1. **Was it actually pushed?** `git status`, then `git log origin/main..HEAD`. An unpushed
   commit is by far the most common answer.
2. **Did the guard block the push?** A blocked push prints `guard: push BLOCKED.` in red and
   exits non-zero — easy to miss in a busy terminal. Re-run `git push` and read the output.
3. **Did the Vercel build fail?** Open the deployment's build log in the Vercel dashboard.
   This is the only layer that decides whether the live site changed at all.
4. **Did CI fail?** GitHub → Actions → the `verify` job. Diagnostic only: it explains *what*
   is wrong, never why the site did not update, because it does not gate the deploy. (`gh` is
   not installed on this machine — use the browser.)
5. **Cache.** Hard-reload, then a private window. If the dashboard shows a successful
   production deployment at your commit SHA, you are looking at a cache artifact.

## Rollback

- **Fastest:** Vercel dashboard → Deployments → pick the last known-good deployment → promote
  it to production. This does not touch git, so `main` still contains the bad commit and the
  next push ships it again.
- **Durable:** `git revert <sha>` and push. That re-enters the pipeline from the top — hooks,
  CI, a fresh Vercel build — which is what you want for a fix that has to stick.

There is no `vercel` CLI dependency in this repo and none installed on this machine. Do not
reach for `vercel rollback` or `vercel deploy`; use the dashboard or git.

## Standing constraints

`.claude/CLAUDE.md` states them once: no new npm dependencies, never commit/stage/push unprompted,
never create a branch. **Deploying is pushing** — so this skill's flow ends at "ready to push, say
the word", never at a push.
