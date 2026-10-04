# Supply-chain controls

Written 2026-09-09, after an npm supply-chain incident. Read the residual-risk
list at the bottom before trusting any of this.

## The layering principle

| Layer | Bypassable by you? | What it is for |
|---|---|---|
| `pre-commit` / `pre-merge-commit` | **Yes** — the no-verify flag, unsetting `core.hooksPath`, a GitHub web edit | Catching honest mistakes in the second before they become history |
| `pre-push` | **Yes** — the same flag on push | Second net: catches commits made by rebase/cherry-pick/revert/merge, none of which run `pre-commit` |
| **CI** (GitHub Actions) | **No** | The authoritative re-run of the identical checks |
| **`vercel.json`** | Only by editing it | The only true *prevention*: it pins how the deploy installs |

**Important:** this repo is **private on a Free plan**, so required status checks
are unavailable, and Vercel deploys on push regardless of CI status. **CI here is
authoritative _detection_, not _prevention_.** A red run means "go and look",
not "the bad thing was stopped".

## Files

```
.githooks/pre-commit          -> tools/guard/guard.sh staged
.githooks/pre-merge-commit    -> same (git does NOT run pre-commit for merges)
.githooks/pre-push            -> tools/guard/guard.sh range <base> <head>
tools/guard/guard.sh          the whole guard, 4 modes: staged|range|tracked|history
tools/guard/lockscan.js       lockfile + package.json audit
tools/guard/secretscan.sh     staged-diff credential scan  (+ triage.js, secret-patterns.txt)
tools/guard/lock-cooldown.mjs blocks versions published in the last 14 days
tools/guard/lock-signatures.mjs cross-checks lockfile hashes against npm's signatures
tools/guard/verify-installed-tree.js  proves node_modules matches what npm shipped
tools/guard/verify-build-output.sh    shipped bundle gained no new network host
tools/guard/check-action-pins.sh      every GitHub Action pinned to a commit SHA
tools/guard/SHA256SUMS        the guard's own integrity manifest, verified in CI
.github/workflows/ci.yml      push + PR: guard, cooldown, npm ci, typecheck, lint, build, audit
.github/workflows/audit.yml   weekly re-audit of the unchanged lockfile
```

## Setup (after any fresh clone)

```bash
git config core.hooksPath .githooks
```

`core.hooksPath` lives in `.git/config`, which is **not** part of the repo, so a
fresh clone is unguarded until that runs. Do **not** work around this with a
global `init.templateDir` shim — that would turn every future clone of any
untrusted repo into remote code execution on your first commit in it.

## Checks on demand

```bash
bash tools/guard/guard.sh tracked              # audit every tracked file
bash tools/guard/guard.sh history              # every added line, ever
node tools/guard/verify-installed-tree.js frontend   # is node_modules untampered?
node tools/guard/lock-signatures.mjs frontend/package-lock.json
```

## Escape hatches

One-shot environment variables. There is deliberately **no** flag that skips
everything. **They are terminal-only** — a GUI commit box cannot set them.

| Situation | Command |
|---|---|
| Add a dependency | `cd frontend && npm install --package-lock-only --ignore-scripts zod && cd .. && GUARD_ALLOW_NEW="zod" GUARD_ALLOW_LOCK=1 git commit -am "add zod"` |
| Accept a lockfile refresh | read the printed delta first, then `GUARD_ALLOW_LOCK=1 git commit -am "..."` |
| Accept a `package.json` script key | `GUARD_ALLOW_SCRIPT="format" git commit -m "..."` |
| Accept an npm alias | `GUARD_ALLOW_ALIAS=1 git commit -m "..."` |
| Accept one forbidden path | `GUARD_ALLOW_FILE="path" git commit -m "..."` |
| A new package with an install script | inspect via `npm view <pkg>@<ver> scripts`, then add the exact `name@version` to `tools/guard/allow-install-scripts.txt` and regenerate `SHA256SUMS` |
| A false-positive secret hit | append `guard:allow-secret` on that line, or add the exact path to `tools/guard/allowlist.txt` |
| Patch younger than the 14-day cooldown | add the exact `name@version` to `tools/guard/cooldown-ack.txt` in the same commit |

**Whenever you change a guard file, regenerate the manifest in the same commit:**

```bash
shasum -a 256 tools/guard/guard.sh tools/guard/lockscan.js tools/guard/secretscan.sh \
  tools/guard/secret-patterns.txt tools/guard/triage.js tools/guard/check-action-pins.sh \
  tools/guard/lock-cooldown.mjs tools/guard/lock-signatures.mjs tools/guard/verify-build-output.sh \
  tools/guard/allow-install-scripts.txt tools/guard/allowlist.txt \
  .githooks/pre-commit .githooks/pre-merge-commit .githooks/pre-push > tools/guard/SHA256SUMS
```

---

# What this genuinely stops

- **Vercel running an unpinned, script-enabled `npm install` on every push.**
  This was live on every commit, including markdown-only ones, on a machine you
  never see. `installCommand: npm ci --ignore-scripts` closes it. Largest single
  change here, and it is one line.
- **A package with a `postinstall` entering the tree unnoticed.** One qualifies
  today (`unrs-resolver@1.12.2`, dev-only), allowlisted by exact `name@version` —
  so a republished malicious version of that same package still blocks.
- **A poisoned lockfile:** off-registry `resolved` URLs, missing or malformed
  integrity hashes, aliases, name/URL mismatches, an emptied `packages` map, and
  non-registry dependency specifiers.
- **A dependency arriving without you deciding it.** Any new direct dependency
  must be named; any lockfile delta needs an explicit ack after you read it.
- **A version published in the last 14 days reaching main** — the only control
  covering the actual zero-day window, since advisories lag by days.
- **A `preinstall`/`postbuild` added to `frontend/package.json`.** Only
  `{dev, build, start, lint, typecheck}` are permitted. npm runs `pre*`/`post*`
  automatically, and Vercel runs `npm run build` — so this is code execution on
  the builder with env vars in scope.
- **Secrets pasted into tracked source**, plus `node_modules/`, `.env`, key
  material, `.npmrc`, `.claude/settings.json`, `.vscode/tasks.json`, alternate
  lockfiles, and force-added ignored files reaching git.
- **A GitHub Action tag being repointed** at malicious code (SHA pins), and a
  compromised step reading a writable token (`permissions: {}`).
- **The guard being silently disabled** — `SHA256SUMS` is verified in CI.

# What it does NOT stop — residual risk

1. **CI does not gate anything here.** Private + Free plan → no required status
   checks; Vercel deploys on push regardless. **The biggest structural gap, with
   no free fix except making the repo public** — which would also unlock GitHub's
   secret scanning and push protection at no cost. Worth weighing for a two-page
   marketing site with no secrets in the tree.
   **Superseded 2026-09-29: do not make this repository public.** The tree now holds
   the backend, its deployment files, draft legal documents and an internal audit
   register (`docs/security/internal/`) that lists unfixed vulnerabilities. The
   "no secrets in the tree" premise was about the site alone. If the site is ever
   to be open source, split it into its own repository first. Also missing from this
   document's scope: the Python side has no advisory feed and the backend suite is
   not in CI (`docs/security/PROPOSALS-hard-stop.md` #1, #2).
2. **Every control lives in the commit it guards.** `vercel.json`, `tools/guard/*`,
   `.github/workflows/*` and `SHA256SUMS` can all be edited in one push. The
   manifest catches a *silent* edit of one file; a commit that updates the guard
   and the manifest together passes. Without branch protection, whoever can push
   can turn all of this off.
3. **Local hooks are trivially bypassed** — the no-verify flag, unsetting
   `core.hooksPath`, a github.com web edit, or an agent using a git library.
   A web edit reaches Vercel without touching a hook.
4. **`--ignore-scripts` does not make the deploy inert.** `next build` still
   imports and executes your whole devDependency tree on Vercel's builder, with
   network access. A package that does its work at `require()` time is
   unaffected by everything here — **no lockfile check can ever see that.**
5. **npm-signed does not mean safe.** A malicious release from a compromised
   maintainer account is correctly signed and passes the signature check.
   Cooldown and the delta ack cover that, and both depend on you reading the list.
6. **`hasInstallScript` is a hint, not truth.** A hand-edited lockfile can omit
   it, and npm auto-detects `binding.gyp` on disk and synthesises an install
   script the lockfile never mentions.
7. **The secret scanner is precision-tuned, so it has known misses:** a bare
   40-char AWS secret with no variable name; a secret split across lines;
   anything in `package-lock.json`, `*.lock`, `*.min.js`, `*.map`, `*.svg`
   (skipped unconditionally — including an auth token in a lockfile `resolved`
   URL); and secrets in **commit messages, tags and branch names**, which
   nothing here reads.
8. **`.env.example` real-value checking was deliberately dropped** as too
   false-positive-prone. If you fill in the committed `.env.example` instead of
   the gitignored `.env.local`, obvious shapes are caught; a bare hex string is not.
9. **Bundle host checking matches literals only.** Concatenation, base64 or
   charCode arithmetic defeats it. It is a tripwire for lazy payloads.
10. **The Content-Security-Policy is partial.** `frontend/next.config.ts` sends
    one: scripts, styles, fonts and images load only from the site, and
    `connect-src` names only the site and the scout's engine, which blunts
    exfiltration by `fetch` or `EventSource` from an injected payload. But
    static prerendering forces `script-src 'unsafe-inline'`, so an injected
    inline script still runs, and top-level navigation, WebRTC and
    `window.open` are not covered by any CSP directive.
11. **Scheduled workflows auto-disable after 60 days of repo inactivity** — the
    exact quiet period the weekly audit exists for. GitHub emails you once. The
    same audit also runs on every push, but if you go quiet in both, nothing watches.
12. **Nothing here rotates a credential, and rotation is the only step that
    matters** once a secret is out. There is now a runbook —
    [`docs/INCIDENT-RESPONSE.md`](INCIDENT-RESPONSE.md): freeze and pin the
    evidence, contain (Vercel *and* GitHub), rotate data-plane before
    service-plane, restore with `--force-with-lease=<ref>:<sha>`, harden. What
    remains true is that **a runbook is not a control.** Nothing in it fires by
    itself, every step is manual, and it is worth exactly as much as the person
    following it at 3am. It also goes stale silently: its credential table is a
    point-in-time reading of one laptop and its click paths are whatever GitHub
    and Vercel called those menus that week.
13. **`~/.npmrc` on your machine is invisible to every control here** — and a
    stolen auth token, a swapped registry, or `strict-ssl=false` sitting there is
    exactly what a compromised postinstall would read. **Go look at it by hand.**
    Read this with 14: the same file is where the one local control you can set
    lives, and today it holds the permissive value.
14. **The laptop is still the weak point.** `README.md` now documents
    `npm ci --ignore-scripts`, but nothing *enforces* that: a bare `npm install`
    typed out of habit still runs lifecycle scripts as your user, with your SSH
    keys, keychain and browser profiles in reach. `~/.npmrc` now exists for this
    purpose — but as read on 2026-09-10 it holds exactly one line,
    `ignore-scripts=false`, and `npm config get ignore-scripts` confirms `false`.
    **The control is one word away and it is not on.** `npm config set
    ignore-scripts true` turns it on and `npm config get ignore-scripts` is the
    only proof. What it changes locally: an install that legitimately needs a
    build step stops silently doing it, and you opt in per install with
    `npm install --no-ignore-scripts` — nothing in this tree needs that today,
    since every native binary here is a plain `optionalDependency` with no
    install script. And it covers **this laptop only**: not CI, not Vercel's
    builder, and a fresh clone on a new machine has none of it.
15. **Two of the guard's policy data files sit outside its own integrity
    manifest.** As read 2026-09-10, `SHA256SUMS` covers 15 files, three of them
    data (`secret-patterns.txt`, `allowlist.txt`, `allow-install-scripts.txt`) —
    so hashing the data the scripts read is plainly the intent, and this is an
    omission rather than a design decision. Three files in `tools/guard/` are
    absent from it, and two of those decide pass/fail:
    `tools/guard/build-output-hosts.txt`, the allowlist of network hosts
    permitted in the shipped bundle that `verify-build-output.sh` diffs against —
    append one host and the bundle check is defeated with a **green** CI; and
    `tools/guard/cooldown-ack.txt`, the exemption list for the 14-day
    minimum-release-age gate, passed as the fourth argument to
    `lock-cooldown.mjs` in `.github/workflows/ci.yml` — append one `name@version`
    and the zero-day window is off for that package, also green.
    (`verify-installed-tree.js` is unhashed too, but it is a forensic tool run on
    demand rather than a gate: a tampered copy lies to you, it does not pass a
    bad commit.) This is item 2 at one remove — the manifest catches a silent
    edit of a *script*, and nothing catches a one-line append to a *list*. Note
    also that the regeneration command above names 14 files while the manifest
    holds 15, so running it verbatim silently drops `check-dead-css.mjs`.
    `tools/checks/check-guard-manifest.mjs` detects this class by comparing the
    files present under `tools/guard/` and `.githooks/` against the manifest's
    coverage. The fix — adding those files to `SHA256SUMS`, and naming them in
    the command above — is awaiting approval: `SHA256SUMS` is a **HARD STOP**
    path under `.claude/hard-stop-paths.json`, which is machine-local, so a
    fresh clone has neither that list nor the hook that reads it. The command
    block here is not protected. Until then,
    `git log -p tools/guard/build-output-hosts.txt tools/guard/cooldown-ack.txt`
    is the only review those two files get.
16. **The Vercel GitHub App is a credential in the deploy path that nothing here
    can see.** Its installation holds org-wide read/write on **code** and
    **administration** — enough to force-push `main` itself, which is exactly the
    attack in [`docs/INCIDENT-RESPONSE.md`](INCIDENT-RESPONSE.md). It is not a
    file, so no hook, no `SHA256SUMS` entry and no CI job in this repo observes
    it; it is granted in GitHub's UI and can only be revoked there. Narrow it
    from "All repositories" to a named list, and treat "it deploys us" as no
    evidence about whose side it is on. Related, and counter-intuitive enough to
    be worth stating here: **pausing the Vercel project stops serving, not
    building** — a push to a paused project still clones the repo and runs the
    install command on the builder. Stopping a build means suspending the app.
    Runbook, Phase 1.

17. **The Python lockfile gets no signature check, because PyPI has none to
    give.** `lock-signatures.mjs` verifies npm's ECDSA signature over
    `name@version:integrity`; PyPI retired PGP signing in 2023 and PEP 740
    attestations cover only projects published through Trusted Publishing. So
    `uvlockscan.mjs` pins sha256 for every artifact — which detects a **tampered
    lockfile** — but nothing here proves a PyPI artifact came from the
    maintainer it claims. A compromised maintainer account publishing a
    correctly-formed release is invisible to every check in this repo. The
    14-day cooldown is what covers that window, and it is a delay, not a proof.
18. **`uvlockscan.mjs`'s cooldown trusts a timestamp inside the file it is
    auditing**, and the scanner has no test coverage in this repo. `upload-time`
    is read straight from `uv.lock`, so an attacker who can edit the lockfile can
    also age it — the offline check is a first line, not a proof, and CI should
    cross-check against PyPI's JSON API (`upload_time_iso_8601`) before that
    claim is load-bearing. Separately, ADR-0003 records that this repo has no
    test suite: the scanner's own TOML parser was exercised against a real
    51-package lockfile and ~25 adversarial cases at the time it was written
    (2026-09-10), but **none of that runs in CI**, so a later edit that breaks
    the parser would fail open — a mis-parsed package is a package not checked.

**Honest summary:** this takes the deploy path from *uncontrolled* to *pinned and
script-free*, makes dependency changes a deliberate act rather than a side
effect, and gives a repeatable way to prove the tree on disk is what npm shipped.
It does not make you un-attackable, it cannot refuse a commit you are determined
to make, and on this repo's plan it cannot stop a bad push from deploying. It
raises the cost of the cheapest attacks and makes the expensive ones visible.
