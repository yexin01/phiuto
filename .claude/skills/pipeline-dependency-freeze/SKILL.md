---
name: pipeline-dependency-freeze
description: 'Decides whether phiuto gains an npm dependency; fires the moment someone reaches for a library — "let''s use framer-motion", "npm i clsx", "add tailwind", "install shadcn", "we need a date library", "npm install", "add a dependency", "bump next", "upgrade react". A standing freeze has applied since 2026-09-09 and runtime deps are exactly next, react, react-dom, so the default answer is no; carries the alternative ladder, the overrides route for a transitive pin, and the approval-plus-guard procedure when a dependency is unavoidable. Not the mechanics of a guard block it caused (pipeline-supply-chain-guard).'
---

# pipeline-dependency-freeze — deciding whether phiuto gains a dependency

## When this fires

At the *idea* of a library, not at the commit that installs one. Any of: "we need X for this",
`npm i`, `npm install <pkg>`, an import of a package that is not in `frontend/package.json`, a
code sample pasted from docs that assumes a helper library, or a version bump of something
already there.

## The standing constraint

The freeze has been in force since **2026-09-09**, after an npm registry malware incident.

npm can be *constrained* but not *eliminated* — this is a Next.js site and Next itself comes from
npm. So the policy is not "npm is banned". It is: **the dependency count does not grow without a
decision, and the decision is the user's.**

What that buys, and what you are protecting:

- `frontend/package.json` — 3 runtime deps (`next`, `react`, `react-dom`), 6 dev deps, one
  `overrides` entry, `engines.node` 24.x. Every one of those is a lockfile surface that
  `tools/guard/lock-cooldown.mjs` and `tools/guard/lock-signatures.mjs` must re-check forever.
- Every install here passes `--ignore-scripts` — `frontend/vercel.json`
  (`npm ci --ignore-scripts --no-audit --no-fund`), CI, and the local `npm ci --ignore-scripts` in
  `README.md`. A package that delivers its value through a `postinstall` **never gets to run it**,
  and no allowlist changes that: `tools/guard/allow-install-scripts.txt` only decides whether the
  guard lets such a package into the lockfile at all, by exact `name@version` — and editing that
  file means regenerating `tools/guard/SHA256SUMS`.
- CI (`.github/workflows/ci.yml`) fails its `Audit production dependencies (blocking)` step. Every
  prod dep you add is a future advisory that can turn that run red on a copy fix — and CI reports
  rather than gates, so a red run stops nothing on its own.

**Default answer: no.** Say so plainly, then work the ladder below. Do not silently install and
mention it after.

## The ladder — stop at the first rung that works

**1. Plain CSS in `frontend/src/app/globals.css`.** Tokens live on `:root`; `@keyframes
phiuto-rise / phiuto-caret` and the `mk-draw` / `mk-write` / `mk-stroke` / `mk-stamp` pencil-mark
keyframes, plus the `.btn` / `.btn-ink` / `.chip` / `.tab` / `.row-hover` interaction classes, are already there, with a `@media (prefers-reduced-motion:
reduce)` block and hover behind `@media (hover: hover) and (pointer: fine)`. This is the rung
Tailwind, a CSS-in-JS runtime, or an animation library would otherwise occupy.

**2. The Web Platform.** The site's most "library-shaped" behaviour is already hand-written:

| File | Lines | What it does without a package |
| --- | --- | --- |
| `frontend/src/components/RevealController.tsx` | 111 | Draws the pencil marks of each `data-proof="scroll"` proof when it scrolls into view: `IntersectionObserver` + `MutationObserver` + `matchMedia`. This is AOS / framer-motion's job. |
| `frontend/src/components/SourceGraph.tsx` | 358 | 130-node graph simulation on a raw `<canvas>`, union-find to keep one component, `devicePixelRatio` scaling, an `IntersectionObserver` that pauses it offscreen. This is d3 / three.js's job. |
| `frontend/src/components/SystemArchitecture.tsx` | 444 | A stepped trace state machine plus inline `<svg>` icons authored in place. This is lucide-react + a state-machine library + a diagram library's job. |
| `frontend/src/components/Nav.tsx` | 305 | `role="dialog" aria-modal="true"` menu with its own focus trap and Escape handling. This is Radix / Headless UI's job. |
| `frontend/src/components/Proof.tsx` | 230 | The checker's marks (underline, strike, highlighter, stamp, tick) as CSS background paths and SVG stroke-dash draw-on. This is an annotation / animation library's job. |
| `frontend/src/components/Intro.tsx`, `ProcessFlow.tsx` | 340 / 420 | The entrance and the process stream: deterministic canvas particle systems (fixed-step sim, offscreen/hidden pause, settled frame for reduced motion) plus WAAPI for the logo flight. This is tsparticles / lottie / GSAP's job. |

Number formatting is `toLocaleString("en-US")`, not a formatter package. `SourcesMarquee.tsx` is a
static sentence — no carousel library. **The constraint is demonstrably livable; this table is the proof.**

**3. Next and Node built-ins already in the tree.** `next/font/google` loads Literata and Schibsted Grotesk (no font
package), `next/og`'s `ImageResponse` renders `frontend/src/app/opengraph-image.tsx` (no image
library), `MetadataRoute` types `frontend/src/app/robots.ts` and `frontend/src/app/sitemap.ts` (no
sitemap generator), `next/link` and `usePathname` cover routing.

**4. Write the ~30 lines yourself in `frontend/src/lib/`** — `site.ts` and `content.ts` live there
today. If the honest cost is under ~100 lines you fully understand, that beats a package plus its
transitive tail plus a permanent cooldown, signature and audit surface.

**5. Only now, propose a dependency.**

## When `overrides` is the right answer

`frontend/package.json` already carries `"overrides": { "postcss": "^8.5.23" }`. `next` pins
`postcss` at `8.4.31` in its own manifest; the override lifts the whole tree to 8.5.28 **without
postcss becoming a direct dependency** — nothing in the app ever imports it.

Reach for this when a *transitive* package needs to move: a prod advisory that CI's
`npm audit --omit=dev --audit-level=high --package-lock-only` will fail on, and the parent has not
shipped a bump yet. It adds no API surface and no new name to the manifest. It still rewrites the
lockfile, so it still faces the cooldown and signature checks below.

## If a dependency is genuinely unavoidable

**Price it before you propose it.** From `frontend/`:

```
$ npm view framer-motion dependencies
{ tslib: '^2.4.0', 'motion-dom': '^13.2.0', 'motion-utils': '^13.0.0' }

$ npm view clsx dependencies        # empty output = no runtime deps; the only good result
$ npm view <pkg>@<version> scripts  # any install script = allow-install-scripts.txt territory
```

Then, in order:

1. **Propose to the user** — which rung (1–4) failed and why, the package, the exact version, its
   transitive tail from the command above, whether it has an install script, and prod vs dev.
   Wait for explicit approval. Approval is per package, never blanket.
2. **Regenerate the lockfile without touching `node_modules` and without running scripts:**
   `cd frontend && npm install --package-lock-only --ignore-scripts <pkg>`
3. **Stage `package.json` and `package-lock.json` together.** The guard refuses a manifest staged
   without its lockfile, and it is right to: the two disagreeing is what `npm ci did not rewrite
   the lockfile` catches in CI.
4. **Commit only when the user asks**, naming what you accept:
   `GUARD_ALLOW_NEW="<pkg>" GUARD_ALLOW_LOCK=1 git commit ...`
   Read the printed lockfile delta before acknowledging it. Reading it *is* the control.
5. **Expect CI to check, in this order:** `Minimum release age (the zero-day window)` →
   `Lockfile integrity matches an npm-signed registry manifest` → `Install exactly the lockfile, no
   lifecycle scripts` → `npm ci did not rewrite the lockfile` → `Audit production dependencies
   (blocking)`.

**The release-age cooldown, and what acknowledging costs.** `tools/guard/lock-cooldown.mjs` refuses
any *newly introduced* package version published less than **14 days** ago. It is the only control
covering the real zero-day window: advisories lag by days, but a compromised release is usually
detected and unpublished within hours, so a version still standing after two weeks has survived the
community's detection window. If your pick is too young, **choose an older version** — do not reach
for `tools/guard/cooldown-ack.txt`. A line there is a permanent, auditable decision
(`git log -p tools/guard/cooldown-ack.txt`), reserved for an urgent security patch. As the file
itself says: "the build was red and I wanted to ship" is not a reason.

**Signatures.** `tools/guard/lock-signatures.mjs` asserts your lockfile's integrity hash is
byte-identical to the registry's `dist.integrity` and verifies npm's ECDSA signature over it. A
package not on registry.npmjs.org fails outright. Note the honest limit: **signed does not mean
safe** — a malicious release from a compromised maintainer account signs correctly. The cooldown
and your reading of the delta are what cover that, not this check.

## Upgrades of existing deps are not exempt

Bumping `next`, `react`, `eslint` or `typescript` moves the lockfile, so it needs the same
`GUARD_ALLOW_LOCK` acknowledgement and faces the same 14-day cooldown and signature checks — often
against dozens of newly introduced transitive versions at once. A bump attempted in the week of a
release *will* be blocked. Wait it out; do not ack your way through.

Equally: never let a bare `npm install` (no arguments) drift the lockfile as a side effect of some
other task. That produces a delta nobody decided, which is exactly what this freeze exists to stop.
Local installs use `npm ci --ignore-scripts`, as `README.md` documents.

## Never

- Install without approval. `npm install <pkg>` also runs lifecycle scripts locally, as your user,
  with your SSH keys and keychain in reach.
- Add a script key to `frontend/package.json`. Only `dev`, `build`, `start`, `lint`, `typecheck`
  are permitted; a `pre*`/`post*` key is code execution on Vercel's builder with env vars in scope.
- Propose a test runner "because it's only a devDependency" — there is no test script here, and
  adding one is a dependency decision like any other.
- Edit anything under `tools/guard/` to make a check pass.

## Boundaries

Guard mechanics, the full escape-hatch list, `tools/guard/SHA256SUMS` regeneration, secret
scanning, and recovering a commit the guard already blocked belong to **pipeline-supply-chain-guard**
— cross-reference it rather than duplicating it. The written rationale and the residual-risk list
live in `docs/SUPPLY-CHAIN.md`; read it before claiming any of this makes the repo safe.
