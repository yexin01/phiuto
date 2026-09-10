# ADR-0001 — No new npm dependencies; the runtime tree is frozen at `next`, `react`, `react-dom`

**Status:** Accepted
**Date:** 2026-09-10 (documents a decision taken 2026-09-09)

## Context

On **2026-09-09** a sister repository on the same account was hit by an npm-vector attack: a
force-push replaced its history with a single commit whose only additions were one large file and a
`"preinstall"` entry in `package.json` that fetched a remote script and `eval`'d it. That is
arbitrary code execution on *every* `npm install` — every dev machine, every CI runner, every
Vercel build, with that environment's variables in scope. Nothing about it required a malicious
*dependency*; it required an install to happen at all.

phiuto is a two-page static marketing site, and on that day its tree was already small: three
runtime dependencies (`next`, `react`, `react-dom`), six dev dependencies, one `overrides` entry,
`engines.node` 24.x — see [`../../frontend/package.json`](../../frontend/package.json). The freeze
records that smallness as a decision instead of an accident, because each entry is a **permanent**
surface, not a one-time cost:

- every lockfile row is re-checked forever by `tools/guard/lock-cooldown.mjs` (14-day minimum
  release age) and `tools/guard/lock-signatures.mjs` (registry signature) — ADR-0004;
- every *production* dependency is a future advisory that can turn CI's
  `Audit production dependencies (blocking)` step red on an unrelated copy fix;
- every install script is a decision recorded by exact `name@version` in
  [`../../tools/guard/allow-install-scripts.txt`](../../tools/guard/allow-install-scripts.txt) —
  one package qualifies today (`unrs-resolver@1.12.2`, dev-only, reviewed 2026-09-09);
- npm cannot be *eliminated* here. This is a Next.js site and Next comes from npm. So the policy is
  not "npm is banned"; it is **the dependency count does not grow without a decision, and the
  decision is the user's**.

## Decision

**The default answer to a new npm dependency is no**, for runtime and dev alike, and a version bump
of something already present is not exempt (it moves the lockfile and faces the same cooldown and
signature checks, often against dozens of newly introduced transitive versions at once).

Before proposing a package, work the ladder: plain CSS in `frontend/src/app/globals.css` → the web
platform → Next and Node built-ins already in the tree → ~30 lines in `frontend/src/lib/` → only
then a dependency. The ladder, the pricing commands (`npm view <pkg> dependencies`,
`npm view <pkg>@<ver> scripts`) and the approval procedure live in the
`pipeline-dependency-freeze` skill — machine-local, so ADR-0005 explains why you may not be able to
read it.

Two mechanisms make the freeze more than an intention:

1. **`overrides` is the sanctioned way to move a *transitive* package.**
   `frontend/package.json` carries `"overrides": { "postcss": "^8.5.23" }`; `next` pins `postcss` at
   `8.4.31` in its own manifest, and the override lifts the whole tree **without postcss becoming a
   direct dependency**. No new name in the manifest, no new API surface. This is the right tool for
   a production advisory whose parent has not shipped a bump yet.
2. **Dependabot's npm ecosystem stays disabled.** `.github/dependabot.yml` enables
   `github-actions` only, weekly — because an unrefreshed SHA pin is a standing decision to decline
   that action's own security fixes. The npm block is present but commented `# NOT YET:`, with the
   reason stated in the file: dependency churn is the last thing this repo wants, and every npm PR
   would demand a judgement call on a tree being deliberately held still.

When a dependency is genuinely unavoidable: propose it with its transitive tail, install with
`npm install --package-lock-only --ignore-scripts <pkg>`, stage manifest and lockfile **together**,
and let the user commit it with `GUARD_ALLOW_NEW="<pkg>" GUARD_ALLOW_LOCK=1`. Reading the printed
lockfile delta *is* the control.

## Alternatives considered

**Renovate or Dependabot for npm, keeping the tree current automatically.** Rejected. It optimises
for the opposite property: freshness. This repo wants stillness — a version that has survived two
weeks of community scrutiny beats a version published this morning, and the 14-day cooldown would
block most Renovate PRs on arrival anyway. There is also a deploy hazard specific to this setup,
already written into `.github/dependabot.yml`: **a merged Dependabot PR is a push to `main`, which
triggers a Vercel production deploy.** Automation that both bumps and deploys is not a safe default
on a repo with no required status checks. The scheduled audit already covers the case that matters —
an advisory against what is already pinned.

**A lockfile-only policy: pin everything, allow additions freely.** Rejected — it solves a problem
already solved. `npm ci` plus `--ignore-scripts` in CI, in `../../frontend/vercel.json` and in the
documented local install already means installs are reproducible and script-free. What the freeze
controls is not version *drift*, it is the **number of surfaces** that cooldown, signatures, audit
and review must cover forever. Pinning does not reduce that count.

**Allow dev dependencies freely, since they never ship to the browser.** Rejected, and this is the
most tempting one. `--ignore-scripts` prevents *install-time* execution; it does nothing about
*build-time* execution. `next build` imports and executes the whole devDependency tree on Vercel's
builder, with network access — residual risk 4 in [`../SUPPLY-CHAIN.md`](../SUPPLY-CHAIN.md). A
package that does its work at `require()` time is unaffected by every control in this repo, and no
lockfile check can ever see it. "It is only a devDependency" is not a smaller decision.

**Tailwind.** Rejected. `frontend/src/app/globals.css` is the site's only stylesheet — tokens on
`:root`, four `@keyframes`, the `.btn` / `.row-hover` interaction classes, a
`prefers-reduced-motion` block, hover behind `@media (hover: hover)`. It is a rung-1 solution that
already works at this size. Worse, two of the three defect classes in ADR-0003 were found by reading
the **compiled** CSS; inserting a generator between the source and the artifact makes exactly that
inspection harder, in the repo where it has twice been the only thing that worked.

**Prettier.** Rejected. A formatter is a dependency, a lockfile surface, and a rewrite of every file
it touches — a large mechanical diff in a repo whose only review signal is the diff. `eslint --fix`
— eslint is already in the dev tree — stays the sole autofixer, invoked as
`npx --no-install eslint --fix` so that a bare `npx <pkg>` never becomes a registry-fetch vector.
It is honest about its reach: it fixes neither a `tsc` error nor a `next build` failure.

**A test runner (Vitest / Jest / Playwright).** Rejected here as a dependency question, and again on
its own merits in ADR-0003. Note the second lock: only `{dev, build, start, lint, typecheck}` are
permitted script keys in `frontend/package.json`, enforced at pre-commit, pre-push and CI, so adding
a `test` script is itself a guarded change (ADR-0004). "It's only a devDependency" was the argument
for adding it, and the paragraph above is the answer.

## Consequences

**Good:**

- Three runtime dependencies is a small enough audit, cooldown and signature surface that the guard's
  checks run in seconds and a lockfile delta is short enough to actually read.
- The constraint is **demonstrably livable**, and the proof is in the tree: `RevealController.tsx`
  (111 lines, `IntersectionObserver` + `matchMedia` + `requestAnimationFrame`) does AOS's job,
  `SourceGraph.tsx` (358 lines, raw `<canvas>`, union-find, `devicePixelRatio`) does d3's,
  `SystemArchitecture.tsx` (444 lines, inline SVG) does lucide + a diagram library's, `Nav.tsx`
  (304 lines, `role="dialog" aria-modal="true"` with its own focus trap) does Radix's, and
  `ResultStats.tsx` (121 lines) does react-countup's.
- Every dependency change is a deliberate, logged act with a named acknowledgement, not a side
  effect of some other task.

**Bad / watch out for:**

- **No test runner, no formatter, no visual-diff tool.** ADR-0003 is the standing consequence of this
  one and is the larger risk of the two.
- Those ~1,300 hand-written lines are **ours to maintain forever**, including a focus trap and a
  canvas simulation — both easy to get subtly wrong, neither covered by a test.
- A security fix in a transitive dependency can be blocked by the 14-day cooldown at the moment it is
  most wanted. The right move is to pick an older patched version, **not** to add a line to
  `tools/guard/cooldown-ack.txt`; see the integrity note in ADR-0004 before touching that file at all.
- `next` and `react` still arrive from npm on every install and build. This decision reduces how fast
  the surface grows; it does not remove the vector, and reading it as "we are safe from npm" would be
  a straightforward misreading.
- When the backend in `identity/12`–`14` is built it will bring a Python dependency tree with none of
  this machinery — no cooldown, no signature check, no script allowlist. This ADR governs the npm
  tree only; pip/uv will need its own decision, and it should be made before the first `requirements`
  file exists rather than after.

## Key files

- [`../../frontend/package.json`](../../frontend/package.json) — 3 runtime, 6 dev, one `overrides`,
  five permitted script keys (a HARD STOP path)
- [`../../frontend/vercel.json`](../../frontend/vercel.json) — `installCommand: npm ci --ignore-scripts --no-audit --no-fund`
- [`../../tools/guard/allow-install-scripts.txt`](../../tools/guard/allow-install-scripts.txt) — the only install-script allowlist, by exact `name@version`
- `.github/dependabot.yml` — actions enabled, npm deliberately disabled (a HARD STOP path)
- [`../SUPPLY-CHAIN.md`](../SUPPLY-CHAIN.md) — the escape-hatch table and the residual-risk list
- `.claude/skills/pipeline-dependency-freeze/SKILL.md` — the ladder and the procedure (machine-local; ADR-0005)
