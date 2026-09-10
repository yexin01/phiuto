---
name: pipeline-commit-guard
description: 'Runs phiuto''s pre-commit pass and prepares a commit for the user to approve; it never stages, commits, branches or pushes on its own. Fires on "commit this", "is this ready to commit", "run the checks", "/checks", or an imminent git commit: scope the diff, then run CI''s order — guard.sh staged, then typecheck, lint, build from frontend/. No test script exists here, so the green build is the gate. Not a guard refusal (pipeline-supply-chain-guard), a dependency decision (pipeline-dependency-freeze), or anything after the push (pipeline-deploy-vercel).'
---

# The phiuto pre-commit pass

The job: work out what actually changed, run the checks CI will run, fix what fails,
then hand the user a correctly-scoped commit and a message — and **ask**.

Two things make the local pass matter more here than in a normal repo. `.github/workflows/ci.yml`
says so in its own header: it **reports, it does not gate**. The repo is private on a Free plan,
so required status checks are unavailable and Vercel deploys on push regardless of the job's
colour. And `.githooks/pre-commit` only runs `tools/guard/guard.sh staged` — the supply-chain
half. Nothing local blocks a broken build. If you do not run typecheck/lint/build yourself, the
first thing that notices is production.

## The standing constraint

`.claude/CLAUDE.md` states it once and this skill is where it bites: **never run `git add`,
`git commit`, `git rm` or `git push` unless the user asked in this turn**, and never create a
branch. That holds when another skill ends with "commit your work", when every check is green, and
when it is obviously the next step. Prepare, show, ask.

## 1. Scope the change

```bash
git status --porcelain    # XY columns: X = index, Y = worktree. "A " staged-added, " M" unstaged-modified, "MM" both
git diff --stat           # unstaged
git diff --cached --stat  # already staged
```

Then run only the checks the diff can actually break:

| What changed | What to run |
|---|---|
| `frontend/src/**`, `frontend/next.config.ts`, `frontend/tsconfig.json`, `frontend/eslint.config.mjs` | the full ladder below — typecheck, lint, build |
| `frontend/package.json` or `frontend/package-lock.json` | stop: route through **pipeline-dependency-freeze** (may this dep exist at all?) then **pipeline-supply-chain-guard** (cooldown, signatures, lockfile shape) before any ladder |
| `tools/guard/**` or `.githooks/**` | regenerate `tools/guard/SHA256SUMS` **before staging**, or CI's "The guard has not been tampered with" step goes red — the exact command is in **pipeline-supply-chain-guard** under "THE FOOTGUN" |
| `.github/workflows/**` | `bash tools/guard/check-action-pins.sh` — every action must be pinned to a commit SHA |
| `docs/**`, `identity/**`, `README.md`, `.gitignore` | the guard's staged pass only |

The `.claude/` harness (`CLAUDE.md`, `hooks/`, `agents/`, `commands/`, `skills/`,
`hard-stop-paths.json`) IS committed, so it goes through the guard's staged pass like any other
file. Runtime scratch and `settings*.json` stay gitignored — see the comment in `.gitignore`.
`.claude/settings.json` can never be staged: `guard.sh` `FORBID_RE` refuses it outright.

## 2. The check ladder

`.github/workflows/ci.yml`'s `verify` job runs, in order: guard tamper check → action pins →
`guard.sh range`/`tracked` → release-age cooldown → lockfile signatures → `npm ci --ignore-scripts`
→ lockfile-not-rewritten → **typecheck → lint → build** → build-output host check → `npm audit`.
Mirror that order locally so a failure surfaces here, not there.

```bash
# from the repo root
shasum -a 256 -c tools/guard/SHA256SUMS     # CI's first step; only needed when tools/guard/** or .githooks/** changed
bash tools/guard/guard.sh staged            # exactly what .githooks/pre-commit will say

# from frontend/ — package.json lives there, not at the repo root
cd frontend
npm run typecheck                           # tsc --noEmit
npm run lint                                # eslint
npm run build                               # next build
sh ../tools/guard/verify-build-output.sh    # reads .next/, so only after a build
```

Success is quiet. `typecheck` and `lint` print their npm banner and nothing else; the guard
prints `guard: clean`; the host check prints `ok - 5 host(s), all in the baseline`. Only `build`
is chatty — its route table is expected. Anything else is a finding.

If the lockfile changed, also reproduce CI's install step — `npm ci --ignore-scripts --no-audit
--no-fund` (never plain `npm install`, which re-resolves the `^` ranges) followed by
`git diff --exit-code -- frontend/package-lock.json` to prove the install did not rewrite it.

**Why `build` is the gate.** `frontend/package.json` has exactly five scripts — `dev`, `build`,
`start`, `lint`, `typecheck`. There is no test script, no test suite, and nothing to add one to.
So the strongest signal available is: the types resolve, eslint is clean, and a real production
build of the whole site succeeds. Build catches the class of failure the other two structurally
cannot — a Server/Client component boundary violation, a bad `metadata` or `generateMetadata`
export, a `next/font` misuse, a page that throws during static generation. It takes well under a
minute. Skipping it to save that minute is the single most common way a clean local pass turns
into a red CI run and a broken deploy. Node 24 (`frontend/.nvmrc`) is what CI builds on; build on
the same major.

## 3. The autofix loop

```bash
cd frontend && npm run lint -- --fix    # the script is bare `eslint`, so args pass through
```

Expect little from it. The config is `eslint-config-next` alone — no Prettier, no stylistic
plugin — so `--fix` only repairs the mechanical rules that ship a fixer. It will never fix a
`tsc` error, a `next build` failure, an unhandled Server/Client boundary, or a genuine logic
mistake. Those are hand fixes.

Fix causes, not symptoms. Do not reach for `// @ts-expect-error`, `// @ts-ignore` or
`eslint-disable-next-line` to make a message disappear — not out of dogma, but because on a
site this small a type error almost always means a component's props and its caller genuinely
disagree, and suppressing it ships the disagreement. If a suppression is truly the right call,
it needs a one-line reason and the user's agreement.

**Stop after three passes through the ladder.** If something is still red, or if the fix would
drag in files outside the change you were asked to make, stop and report: the exact failing
command, its exact message, and what you already tried. A handoff beats thrashing.

Not a failure: `/product` overflowing 13px at a 320px viewport is known, accepted and
deliberately unfixed. Leave it.

## 4. A guard block

`.githooks/pre-commit` runs `guard.sh staged`; `pre-merge-commit` the same; `pre-push` re-audits
the whole range. A refusal prints `guard: REFUSED` and one or more `BLOCK` lines.

**Do not diagnose it here.** The block catalogue, the one-shot `GUARD_ALLOW_*` variables and the
`SHA256SUMS` regeneration all live in **pipeline-supply-chain-guard** — one copy, so it cannot
drift. Route there; accepting a block is the user's decision, made with that reasoning in front of
them.

## 5. The commit message convention

Read it, don't assume it: `git log --oneline -15`. What is actually in use is
Conventional-Commits-lite — a lowercase type, a colon, one line, no body:

```
feat: add OpenGraph image generation and StackCollapse component
chore: add .claude/logs/ to .gitignore
```

`feat:` carries most of the history and `chore:` most of the rest; a couple of older commits use
a capitalised `Refactor:` or no prefix at all, but those are the minority — match the majority.
Subjects run long and descriptive and nobody enforces a 50-character limit. No scope parentheses
have ever been used here, so do not introduce `feat(nav):`. `fix:` and `docs:` have not appeared
yet but fit the scheme; use them when they are honest.

## 6. Hand it over

Report, compactly: the paths that changed, which checks ran and what each said, what you fixed
and why, then the proposed `git add` list and the proposed message. Then ask. Do not run them.

When the user approves, the hook re-runs `guard.sh staged` and should print `guard: clean` in a
second. Never suggest the skip-hooks flag on `git commit` — `.githooks/pre-push` re-audits the
whole range precisely because commits made without a hook (or replayed by rebase, cherry-pick or
revert) still exist, and getting caught at push means amending or rebasing instead of editing
the index.

## Neighbours

- **pipeline-supply-chain-guard** — what a guard block means, the escape hatches, `SHA256SUMS`.
- **pipeline-dependency-freeze** — whether a dependency may be added at all.
- **pipeline-deploy-vercel** — everything after the push: the Vercel build, env vars, rollback.
- **phiuto-site-patterns** — repo orientation and conventions, for the edits themselves.
