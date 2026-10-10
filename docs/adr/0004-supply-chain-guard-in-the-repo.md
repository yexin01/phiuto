# ADR-0004 — The supply-chain guard lives in this repo, runs in three places, and hashes itself

**Status:** Accepted
**Date:** 2026-09-10 (documents a decision taken and built 2026-09-09)

> **RESOLVED 2026-10-07:** the manifest now holds 23 files, including every file named below, and `check-guard-manifest.mjs` exits 0 (`../SUPPLY-CHAIN.md`, residual risk 15). The text that follows is the record of the gap as found.
>
> **Update 2026-09-10 — a known open gap in the guard's own integrity.**
> `tools/guard/SHA256SUMS` covers 15 files, every one of them a script or a pattern list. Three
> files under `tools/guard/` are absent from it, and **two of those are the policy data that decides
> pass/fail**: `build-output-hosts.txt`, the allowlist of network hosts permitted in the shipped
> bundle that `verify-build-output.sh` diffs against — append one host and the bundle check is
> defeated with a **green** CI; and `cooldown-ack.txt`, the exemption list for the 14-day
> minimum-release-age gate, passed as `lock-cooldown.mjs`'s fourth argument in CI — append one
> `name@version` and the zero-day window is off for that package, also green.
> `verify-installed-tree.js` is unhashed too; it is a forensic tool run on demand, so a tampered copy
> lies to you rather than passing a bad commit. Separately, the regeneration command in
> [`../SUPPLY-CHAIN.md`](../SUPPLY-CHAIN.md) names **14** paths while the manifest holds **15**, so
> running it verbatim silently drops `check-dead-css.mjs` from the manifest.
> This is residual risk 2 at one remove: the manifest catches a silent edit of a *script*, and
> nothing catches a one-line append to a *list*. It is now recorded as residual risk 15 in
> `../SUPPLY-CHAIN.md`, and
> [`../../tools/checks/check-guard-manifest.mjs`](../../tools/checks/check-guard-manifest.mjs)
> detects the class by diffing the files present under `tools/guard/` and `.githooks/` against the
> manifest's coverage — it is the opposite direction from `shasum -c`, which only fails on a file the
> manifest lists and disk lacks. **It exits 1 today, by design**, naming exactly those three files. **The fix itself — adding
> those files to `SHA256SUMS` and to the documented command — is a HARD STOP edit and is awaiting
> approval.** Until it lands, `git log -p tools/guard/build-output-hosts.txt tools/guard/cooldown-ack.txt`
> is the only review those two files get. What *is* covered: the write side for an agent, since
> `hard-stop-paths.json` names the data files and the PreToolUse hook blocks writes anywhere under
> `tools/guard/**`.
>
> **Update 2026-09-10 — residual risk 12 partially closed.** An incident runbook now exists at
> [`../INCIDENT-RESPONSE.md`](../INCIDENT-RESPONSE.md): freeze and pin the evidence, contain on both
> Vercel and GitHub, rotate data-plane credentials before service-plane, restore with
> `--force-with-lease=<ref>:<sha>`. A runbook is not a control — nothing in it fires by itself and
> every step is manual — but the gap named in the original *Consequences* is no longer empty.

## Context

**2026-09-09.** A sister repository on the same account was taken over through npm's install path:
a force-push replaced its history with a single rootless commit whose only additions were one large
file and a `"preinstall"` script that fetched a remote payload and `eval`'d it. Every
`npm install`/`npm ci` after that point — every dev machine, every CI runner, every Vercel build —
executed attacker code with that environment's variables in scope. Git author and committer fields
were spoofed, so the commit metadata identified nobody.

phiuto's exposure to the identical attack was live and unmonitored. Vercel's default install for
this project was a bare, script-enabled `npm install`, and it ran **on every push, including
markdown-only ones**, on a machine nobody watches. Nothing in the repo inspected the lockfile,
nothing checked `package.json`'s script keys, and nothing would have noticed a new file appearing at
the root.

The response was built the same day, and its design, threat model and residual risks are documented
in [`../SUPPLY-CHAIN.md`](../SUPPLY-CHAIN.md). This ADR records *why the guard has the shape it
has*, which that document deliberately does not argue.

## Decision

**The guard is first-party code, checked into this repository, with zero dependencies** — bash 3.2,
git, BSD `grep`/`sed`/`awk`, and `node` running only its own runtime. It executes no third-party
code and makes no network call except the explicit registry lookups in the cooldown and signature
checks.

**It runs at four layers, and only one of them is genuine prevention** (the table in
`../SUPPLY-CHAIN.md`): `pre-commit` / `pre-merge-commit` and `pre-push` catch honest mistakes and are
trivially bypassable; **CI** is the authoritative re-run and, on this repo's plan, is *detection*;
[`../../frontend/vercel.json`](../../frontend/vercel.json)'s
`installCommand: npm ci --ignore-scripts --no-audit --no-fund` is the only true prevention — and it
was the largest single improvement here, at one line.

The controls that matter, and the reasoning specific to each:

- **An allowlist of permitted `package.json` script keys** — `{dev, build, start, lint, typecheck}`,
  value must be unchanged — rather than a blocklist of `preinstall`/`postinstall`/`prepare`. A
  blocklist misses `postbuild`, and **Vercel runs `npm run build`**, so a `postbuild` key is code
  execution on the builder with env vars in scope. An allowlist has no such hole by construction.
- **`npm ci --ignore-scripts` everywhere** — `vercel.json`, CI, and the documented local install in
  [`../../README.md`](../../README.md). Per-package exceptions are pinned by exact `name@version` in
  `allow-install-scripts.txt`, so a *republished* malicious version of an allowlisted package still
  blocks.
- **A 14-day minimum release age** (`lock-cooldown.mjs`) — the only control that covers the real
  zero-day window. Advisories lag by days; a compromised release is usually detected and unpublished
  within hours, so a version still standing after two weeks has survived the community's detection
  window.
- **Registry signature verification** (`lock-signatures.mjs`), stated with its honest limit: a
  malicious release from a compromised maintainer account is correctly signed and passes.
- **A shipped-bundle network-host diff** (`verify-build-output.sh`) — a tripwire for a lazy payload,
  literal-matching only.
- **Actions pinned to commit SHAs**, `permissions: {}` at the top level, `persist-credentials: false`.
- **`SHA256SUMS`, verified in CI**, so the guard cannot be silently disabled — see the Update above
  for what that manifest does and does not cover.
- **One escape hatch per situation, terminal-only, with deliberately no blanket skip.** A GUI commit
  box cannot set an environment variable, which is the point.

The guard's own tooling, the git hooks, the pipeline definitions and the dependency manifest are
HARD STOP paths for an agent. The categories, the globs and the approval flags live in
`.claude/hard-stop-paths.json` and **only** there — a second copy in prose drifts silently, so this
ADR names the categories and never the list.

## Alternatives considered

**`npm audit` alone.** Rejected — it answers a different question. `npm audit` reports published
advisories against versions you already have. Every property of the 2026-09-09 attack was invisible
to it: a force-pushed history, a new file at the root, a `preinstall` key added to `package.json`,
and code fetched at install time from a package that was never in any registry. And an advisory
arrives *after* the window that matters. It is kept as CI's blocking production audit — a floor,
never the control.

**Socket, Snyk or an equivalent SaaS.** Rejected twice over. It is a dependency, which ADR-0001
refuses; and it is a *service* — another third-party app with read access to the repository in the
commit path. The lesson of the incident cuts directly against this: the Vercel GitHub App already
installed here holds org-wide read/write on **code** and **administration**, which is itself a
credential capable of performing exactly that force-push (residual risk 16). Answering a
compromised-integration threat by installing another integration is the wrong direction.

**Dependabot only.** Rejected — see ADR-0001. Churn is what the freeze exists to prevent, and a
merged Dependabot PR is a push to `main`, which triggers a production deploy.

**Trust the registry: `npm ci` with integrity hashes is enough.** Rejected. Hashes prove the tarball
matches the lockfile; they say nothing about whether that tarball is malicious, and the lockfile
itself is a file an attacker who can push can rewrite. `lockscan.js` exists because off-registry
`resolved` URLs, missing integrity, aliases and an emptied `packages` map are all things a poisoned
lockfile actually does.

**Install the guard globally via `git config init.templateDir`, so every clone is armed.** Rejected,
and `../SUPPLY-CHAIN.md` says why in one line: that shim would turn every future clone of any
untrusted repository into remote code execution on your first commit in it. The accepted cost is the
opposite — a fresh clone is unguarded until `git config core.hooksPath .githooks` is run by hand, and
`README.md` documents that as the first step after cloning.

## Consequences

**Good:**

- The deploy path went from *uncontrolled* to *pinned and script-free*, and every dependency change
  became a deliberate act with a named acknowledgement rather than a side effect.
- The guard is inspectable in the same review as the code it guards, has no vendor, no subscription
  and no telemetry, and cannot itself become a supply-chain vector — it runs no third-party code.
- It **fails closed on a missing `node`**: GUI git clients launch hooks with the launchd PATH, which
  has no Homebrew, and without that check the entire lockfile and secret audit would silently not
  run and print "clean".
- `verify-installed-tree.js` gives a repeatable way to prove the tree on disk is what npm shipped —
  the question you actually want answered after a scare.

**Bad / watch out for.** These are the documented residual risks, and an ADR that omitted them would
be advertising:

- **CI reports; it does not gate** (residual risk 1). Private repo on a Free plan means no required
  status checks are available, and **Vercel deploys on push regardless of CI status**. A red run
  means "go and look", not "the bad thing was stopped". This is the biggest structural gap and it has
  no free fix except making the repository public — which would also unlock GitHub's secret scanning
  and push protection, and is genuinely worth weighing for a two-page site with no secrets in the
  tree (ADR-0002).
- **Every control lives in the commit it guards** (residual risk 2). `vercel.json`, `tools/guard/*`,
  `.github/workflows/*` and `SHA256SUMS` can all be edited in a single push; the manifest catches a
  *silent* edit of one file, but a commit that updates the guard and the manifest together passes.
  Quoted exactly, because it is the sentence to remember: *"Without branch protection, whoever can
  push can turn all of this off."*
- **`--ignore-scripts` does not make the deploy inert** (residual risk 4). `next build` still imports
  and executes the whole devDependency tree on Vercel's builder, with network access. A package that
  does its work at `require()` time is untouched by everything here, and no lockfile check can ever
  see it.
- **`~/.npmrc` is invisible to every control here** (residual risks 13 and 14), and as read on
  2026-09-10 the one local control that would close the "bare `npm install` typed out of habit" hole
  is present but set to `ignore-scripts=false`.
- Local hooks are trivially bypassed, the secret scanner has enumerated known misses, no CSP is
  deployed, and scheduled workflows auto-disable after 60 days of repo inactivity — the exact quiet
  period the weekly audit exists for. **Read the whole residual-risk list in `../SUPPLY-CHAIN.md`
  before citing this ADR as evidence that the repo is safe.**

## Key files

- [`../SUPPLY-CHAIN.md`](../SUPPLY-CHAIN.md) — layering, files, escape hatches, what it stops, and the residual-risk list
- [`../INCIDENT-RESPONSE.md`](../INCIDENT-RESPONSE.md) — the runbook (added 2026-09-10)
- [`../../frontend/vercel.json`](../../frontend/vercel.json) — the one line that is real prevention
- `tools/guard/guard.sh` — the whole local + CI guard, four modes, zero dependencies (a HARD STOP path)
- `tools/guard/SHA256SUMS` — the guard's integrity manifest, verified by CI's *"The guard has not been tampered with"* step
- `.github/workflows/ci.yml` — the authoritative re-run, in order (a HARD STOP path)
- `.claude/hard-stop-paths.json` — the only enforced HARD STOP list; machine-local (ADR-0005)
