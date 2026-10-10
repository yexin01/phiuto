---
name: pipeline-supply-chain-guard
description: 'Operate phiuto''s supply-chain guard: diagnose a block from tools/guard/guard.sh, fix the cause, keep the manifest intact. Fires on "guard: REFUSED", BLOCK [NEW_DIRECT_DEP], [INSTALL_SCRIPT], LOCK_DELTA, LOCK_DESYNC, "new dotfile entering the repo", a masked secret hit, "cooldown: BLOCKED", "signatures: BLOCKED", a red "The guard has not been tampered with" step, running guard.sh tracked/history by hand, weighing a GUARD_ALLOW_* hatch, or arming hooks via git config core.hooksPath .githooks. Not whether a dependency should be added at all (pipeline-dependency-freeze); rationale and residual risk live in docs/SUPPLY-CHAIN.md.'
---

# Operating the supply-chain guard

`tools/guard/guard.sh` is the whole local + CI guard in one script. Zero dependencies
(bash 3.2, git, BSD coreutils, the node runtime), no network, executes no third-party
code, and **fails closed if `node` is not on `PATH`** - so a GUI git client launched with
the launchd `PATH` gets a refusal, not a silent pass. Rationale, threat model and the full
residual-risk list live in [`docs/SUPPLY-CHAIN.md`](../../../docs/SUPPLY-CHAIN.md).

## The layering

| Layer | Runs on | Scans |
|---|---|---|
| `.githooks/pre-commit` | `git commit` | `guard.sh staged` - the index |
| `.githooks/pre-merge-commit` | `git merge` | `guard.sh staged` - git does *not* dispatch `pre-commit` for merges |
| `.githooks/pre-push` | `git push` | `guard.sh range <merge-base> <localsha>`, falling back to `guard.sh tracked` |
| `.github/workflows/ci.yml` job `verify` | push to `main`, PR, dispatch | `guard.sh range`/`tracked` plus cooldown, signatures, install, build, audit |
| `.github/workflows/audit.yml` | Mondays 06:17 UTC, dispatch | Re-asks the advisory DB about the *unchanged* lockfile |

**Why pre-push re-audits the range even though pre-commit ran.** `pre-commit` only ever
sees one index. Commits produced by `rebase`, `cherry-pick` or `revert` run no commit hook
at all, and the skip-hooks flag on `git commit` bypasses it outright - so history can hold
commits the staged scan never touched. `pre-push` derives its baseline from `git merge-base`
against `refs/remotes/<remote>/HEAD` or `.../main`, **preferring that merge-base over the
remote's reported sha so a force-push cannot shrink the audited range**, and re-scans every
commit in it. With no resolvable baseline it degrades to `tracked`: stricter on files, but
it loses the checks that need a baseline to mean anything (`NEW_DIRECT_DEP`, `LOCK_DELTA`,
`DEP_RANGE_CHANGED`). CI re-runs the same script, but is authoritative *detection*, not
prevention - `docs/SUPPLY-CHAIN.md` explains why.

## The four modes, and when to run one by hand

```bash
bash tools/guard/guard.sh staged             # what pre-commit will say, before you commit
bash tools/guard/guard.sh range <old> <new>  # what pre-push / CI will say about a range
bash tools/guard/guard.sh tracked            # every tracked file - after a big import or a merge
bash tools/guard/guard.sh history            # every added line in every commit ever - forensics
```

Run `staged` when you want the refusal message *before* committing; `tracked` when you
inherited a tree you did not watch land; `history` for one question only, slowly: *was a
credential ever committed here?* Three deeper checks sit outside `guard.sh`, run by hand:

```bash
node tools/guard/verify-installed-tree.js frontend        # is node_modules byte-identical to what npm shipped?
node tools/guard/lock-signatures.mjs frontend/package-lock.json
node tools/guard/lock-cooldown.mjs - frontend/package-lock.json 14 tools/guard/cooldown-ack.txt
node tools/guard/uvlockscan.mjs - backend/uv.lock - backend/pyproject.toml tools/guard/cooldown-ack.txt tools/guard/allow-install-scripts.txt backend staged
```

Do **not** run `npm cache verify` before `verify-installed-tree.js` - it garbage-collects
the cached tarballs that are the only remaining evidence.

## Reading a block

Every refusal prints `BLOCK` and, for lockfile findings, a bracketed code. Fix the cause.

### From `guard.sh` itself

| Block | What actually caused it | Fix |
|---|---|---|
| `must not be committed: X` | `node_modules/`, `.env`, `.npmrc`/`.yarnrc`/`.pnpmfile.cjs`, `.netrc`, `.aws/`, `.ssh/`, `.claude/settings*.json`, `.vscode/tasks.json`, or a non-npm lockfile got staged. One `registry=` line in `.npmrc` repoints every future install, including Vercel's. | `git restore --staged "X"`. `.env.example`/`.sample`/`.template`/`.defaults` are already exempt. |
| `credential / keystore / database material: X` | A `.p12/.jks/.kdbx/.p8/.kubeconfig/.sqlite/.db/.sql` file, `id_rsa`, `credentials.json`, `service-account*.json`. `.gitignore` covers none of these. | Unstage it. If it holds a live credential, **rotate it** - it is already in your shell history. |
| `X is N KiB (limit 2048 KiB)` | A binary or a data export slipped in. Git history is forever. | Shrink it. Only if it genuinely belongs: add the exact path to `tools/guard/allowlist.txt`. |
| `new dotfile entering the repo: X` | Agent-written config (`.mcp.json`, `.cursorrules`, `.aider.conf.yml`) routinely carries an API key in an env block. | Read the file. If it is safe to publish, add the **exact** path to `tools/guard/allowlist.txt`. |
| `tracked paths that match a .gitignore rule` | Someone ran `git add -f`. | `git rm --cached <path>` |
| `.gitignore no longer ignores '<probe>'` | A negation line un-ignored `node_modules/x`, `frontend/.env`, `.npmrc` or `frontend/node_modules/x`. The check tests *effect*, not text, so the words can still be present. | Restore the rule; re-run until all four probes pass. |
| `package.json is staged but the lockfile is not` | Manifest edited without regenerating the lockfile. | `(cd frontend && npm install --package-lock-only --ignore-scripts) && git add frontend/package-lock.json` |

### From `lockscan.js`

`NO_RESOLVED`, `BAD_REGISTRY`, `NO_INTEGRITY`, `WEAK_INTEGRITY`, `BAD_INTEGRITY`,
`LOCK_VERSION`, `LOCK_EMPTY`, `LOCK_SHRANK` and `FAKE_SKIP` mean the lockfile is
structurally wrong or tampered with, and **have no hatch**. Regenerate with
`npm install --package-lock-only --ignore-scripts`; if a block survives a clean
regeneration, stop and investigate rather than routing around it.

- `LOCK_DESYNC` - `package.json` and the lockfile root entry disagree. Regenerate.
- `BAD_SPEC` - a `git+`/`file:`/`github:`/`https:` specifier routes around every check
  above. Use a plain registry range.
- `INSTALL_SCRIPT` - a package runs `preinstall`/`install`/`postinstall`. Inspect it
  *without executing it* (`npm view <pkg>@<ver> scripts`), then add the exact
  `name@version` line to `tools/guard/allow-install-scripts.txt`. Version-pinned on
  purpose: a republished malicious release of an allowlisted package still blocks.
- `ROOT_SCRIPT_KEY` / `ROOT_SCRIPT_CHANGED` - only `{dev, build, start, lint, typecheck}`
  are permitted in `frontend/package.json`. npm runs `pre*`/`post*` automatically and
  Vercel runs `npm run build`, so a `postbuild` is code execution on the builder.
- `LOCK_DELTA`, `NEW_DIRECT_DEP`, `DEP_RANGE_CHANGED`, `OVERRIDE_DRIFT`, `ALIAS`,
  `URL_NAME_MISMATCH` are the hatch cases below. `LOCK_DELTA` blocks only in `staged` mode
  - in `range`/`tracked` it is `info`, since blocking there would refuse every legitimate
  dependency commit for ever.

### From `uvlockscan.mjs` (the Python lockfile)

Same shape as `lockscan.js`, different registry. `UVLOCK_PARSE`, `UVLOCK_VERSION`,
`UVLOCK_EMPTY`, `UVLOCK_SHRANK`, `NO_HASH`, `WEAK_HASH` and `NO_ARTIFACT` mean the lockfile is
structurally wrong or tampered with and have **no hatch** - regenerate with `uv lock`.

- `BAD_SOURCE` - a `git`/`directory`/`url` source routes around hash pinning and release
  history, exactly as a `git+`/`file:` npm specifier does. Use a plain registry requirement.
- `SDIST_ONLY` - the package ships no wheel, so installing it runs its `setup.py` / PEP 517
  build hooks. **This is the `INSTALL_SCRIPT` analogue**: PyPI has no scripts field, the sdist
  *is* the execution surface. Inspect it without installing
  (`uv pip download --no-deps --no-binary :all: <name>==<version>`), then add the exact line
  `sdist:<name>@<version>` to **`tools/guard/allow-install-scripts.txt`** - the hashed file, so
  the manifest must be regenerated in the same commit - or pin a version that ships a wheel.
  Both acks live in hashed files since 2026-10-07 (`cooldown-ack.txt` and `allow-install-scripts.txt`),
  so either edit needs the manifest regenerated; a `COOLDOWN` ack only costs a delay, an `SDIST_ONLY` ack costs code execution.
  The install-time defence is `uv sync --no-build`, the `--ignore-scripts` analogue.
- `COOLDOWN` - a version published inside the 14-day window. Unlike the npm cooldown this runs
  **offline**, from `upload-time` inside the lockfile itself, so it fires at commit time rather
  than only in CI. Because that timestamp is self-reported by the file under audit, it is a
  first line and not a proof - see `docs/SUPPLY-CHAIN.md`. Ack with `pypi:<name>@<version>`.
  On a **first** commit of a `uv.lock` every pin is aged, which is the point: that commit lands
  a whole tree at once and is the only one a baseline-diff would never examine.
- `UVLOCK_REHASH` - same version, different artifact hashes. PyPI does not permit re-uploading
  a file, so this is a delete-and-republish or an edited lockfile. **Do not ack it.**
- `UVLOCK_DESYNC` - `pyproject.toml` requires a package the lock does not have. Run `uv lock`.
- `NEW_DIRECT_DEP` and `UVLOCK_DELTA` reuse `GUARD_ALLOW_NEW` / `GUARD_ALLOW_LOCK`; as with npm,
  `UVLOCK_DELTA` blocks only in `staged` mode.

### From `secretscan.sh` + `triage.js`

Hits print with the value **masked** - the output lands in CI logs and agent transcripts.
Real secret: unstage it, move the value to `frontend/.env.local`, and **rotate it**. False
alarm: append `guard:allow-secret` as a comment on that exact line, or add the exact path
to `tools/guard/allowlist.txt`.

### CI-only steps

`cooldown: BLOCKED` (a lockfile version published in the last 14 days),
`signatures: BLOCKED` (your lockfile's integrity does not match npm's signed manifest),
`verify-build-output: FAIL` (the shipped bundle gained a network host - re-baseline only
deliberately, `sh ../tools/guard/verify-build-output.sh --write-baseline` from `frontend/`,
then read `git diff -- tools/guard/build-output-hosts.txt`; a raw IP there is an immediate
stop-and-investigate), `check-action-pins.sh FAIL` (an action is not pinned to a 40-char
SHA carrying its `# vX` comment), and `git diff --exit-code -- frontend/package-lock.json`
failing after `npm ci` (the lockfile was not reproducible).

## The five escape hatches

One-shot environment variables on a single command. **There is deliberately no blanket
skip**, and they are terminal-only - a GUI commit box cannot set them.

| Hatch | A legitimate use | What abusing it hides |
|---|---|---|
| `GUARD_ALLOW_LOCK=1` | You read the printed `+`/`~` delta line by line and checked ages with `lock-cooldown.mjs`. | A poisoned *new version of an existing transitive package* - invisible in a version-column skim - and `SAME VERSION, DIFFERENT TARBALL/HASH`, which means an unpublish-republish or local tampering. |
| `GUARD_ALLOW_NEW="pkg"` | A dependency the user explicitly approved (see Boundaries). | That the tree grew without anyone deciding, or that a `^` range quietly widened to pull whatever ships next. |
| `GUARD_ALLOW_SCRIPT="key"` | A script key the user asked for and whose body you read. | A `preinstall`/`postbuild` - remote code execution on Vercel's builder with env vars in scope. |
| `GUARD_ALLOW_ALIAS=1` | A genuine npm alias that you typed yourself. | An entry keyed `left-pad` that installs something else, or a tarball URL naming a different package: registry substitution. |
| `GUARD_ALLOW_FILE="path"` | Almost never. The forbidden list is short and every entry on it is a live threat. | An `.npmrc` repointing every future install, including Vercel's, at an attacker's mirror. |

Prefer the **file-based** hatches wherever one exists - `allowlist.txt`,
`allow-install-scripts.txt`, `cooldown-ack.txt`, the `guard:allow-secret` pragma. They put
the decision in `git log -p`, where someone can question it later. An env var is invisible
the moment the shell exits.

## THE FOOTGUN: SHA256SUMS

`tools/guard/SHA256SUMS` is the guard's own integrity manifest, verified by
`shasum -a 256 -c tools/guard/SHA256SUMS` as the first *check* in both `ci.yml` and
`audit.yml` - before anything is installed. Without it, editing `guard.sh` to `exit 0` would silently disable the local
hook *and* the workflow, with a green check.

**Edit any manifested file and CI goes red until you regenerate it, in the same commit.**
Run from the repo root:

```bash
shasum -a 256 tools/guard/guard.sh tools/guard/lockscan.js tools/guard/uvlockscan.mjs tools/guard/secretscan.sh \
  tools/guard/secret-patterns.txt tools/guard/triage.js tools/guard/check-action-pins.sh \
  tools/guard/lock-cooldown.mjs tools/guard/lock-signatures.mjs tools/guard/verify-build-output.sh \
  tools/guard/allow-install-scripts.txt tools/guard/allowlist.txt \
  .githooks/pre-commit .githooks/pre-merge-commit .githooks/pre-push \
  tools/guard/pyadvisories.mjs tools/guard/advisory-ack.txt tools/guard/patchage.mjs tools/guard/patch-ack.txt \
  tools/guard/build-output-hosts.txt tools/guard/cooldown-ack.txt tools/guard/check-dead-css.mjs \
  tools/guard/verify-installed-tree.js > tools/guard/SHA256SUMS
```

Then run `shasum -a 256 -c tools/guard/SHA256SUMS` - exactly what CI runs. All 23 lines
must say `OK`, and `node tools/checks/check-guard-manifest.mjs` must say every guard file is hashed.

That command list *is* the manifest - 23 files, complete; keep the order so the diff stays
readable. The last eight (`pyadvisories.mjs`, `advisory-ack.txt`, `patchage.mjs`, `patch-ack.txt`,
`build-output-hosts.txt`, `cooldown-ack.txt`, `check-dead-css.mjs`, `verify-installed-tree.js`)
joined it on 2026-10-07 when the staged hard-stop bundle was applied; before that, three of
them sat outside it and an appended line changed a CI gate silently. So **every** edit to a
guard file now needs the manifest regenerated in the same commit, including acking a young
version in `cooldown-ack.txt` and re-baselining `build-output-hosts.txt`.
`tools/guard/SHA256SUMS` itself is the one file the check quarantines (a manifest cannot hash
itself).

A commit changing a guard file *and* its manifest together passes by design: the manifest
catches a silent edit, not a declared one - residual-risk item 2 in `docs/SUPPLY-CHAIN.md`.

## After a fresh clone

```bash
git config core.hooksPath .githooks
```

`core.hooksPath` lives in `.git/config`, which is not part of the repo, so a fresh clone is
unguarded until that runs (`README.md`, "After cloning"). Do **not** work around it with a
global `init.templateDir` shim - that turns your first commit in any untrusted repo into
remote code execution. Verify with `git config --get core.hooksPath`.

## Boundaries

- **Whether to add a dependency at all** is `pipeline-dependency-freeze`, not this skill.
  A standing freeze applies and a green guard run is not approval; get the user's explicit
  yes there, then come back here for how to land it.
- **The 14 things the guard does not stop** are the residual-risk section of
  `docs/SUPPLY-CHAIN.md`. Read it before telling anyone the tree is safe: `next build`
  still executes the whole devDependency tree on Vercel's builder, no CSP is deployed, and
  CI does not gate the deploy.
- **Running the whole pre-commit pass** on a clean tree is `pipeline-commit-guard`; this
  skill starts at a refusal.
- **Never commit, stage or push unprompted**, and never create a branch. Fixing a guard
  block ends at "here is the fix - say the word."
