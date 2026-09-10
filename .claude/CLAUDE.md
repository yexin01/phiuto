# CLAUDE.md — phiuto

A **static two-page Next.js marketing site** in `frontend/`: `/` is the pitch, `/product` the
detail. No backend, database, auth, API route, i18n or test suite — never write code or docs that
imply one. `.claude/` is **partly shared**: the harness (`CLAUDE.md`, `hooks/`, `agents/`,
`commands/`, `skills/`, `hard-stop-paths.json`) is committed so the whole team gets it; runtime
scratch (`logs/`, `agent-sessions/`, `worktrees/`, `.audit.log`, `settings*.json`, every
`.*-approved` flag) stays machine-local and gitignored. `.gitignore` is the enforced list.

**Authority.** `identity/00–14.md` (product + architecture; 12–14 are the backend plan, *not
built*) · `docs/SUPPLY-CHAIN.md` (guard design, threat model, residual risk) · `README.md` (setup,
scripts, Vercel). `docs/backend/IMPLEMENTATION-PLAN.md` is a **withdrawn stub: never cite it.**

## Standing constraints — non-negotiable

1. **No new npm dependencies.** Frozen since 2026-09-09. Runtime deps are exactly `next`, `react`,
   `react-dom`. An import of anything else is a stop → `pipeline-dependency-freeze`.
2. **Never `git add` / `commit` / `rm` / `push` unprompted.** ASK every time — *including* when a
   skill's own instructions say to commit. That instruction does not override this line.
3. **Never create a branch.** `git branch <name>`, `checkout -b`, `switch -c`, `worktree add -b`,
   `EnterWorktree`, `superpowers:using-git-worktrees` — all forbidden; `main` is the only branch.
   `hooks/safety-guard.sh` covers Bash; this line covers everything else.

## HARD STOPs

`hard-stop-paths.json` is the **enforced source of truth**, read by `hooks/hard-stop-guard.sh` on
every Write/Edit. Never restate its paths anywhere — a second copy drifts silently. It protects the
repo's own safety machinery: the **guard tooling**, the **git hooks**, the **CI/audit workflows**,
and the **dependency manifest + lockfile**.

A block is not a bug: propose the change, state the blast radius, WAIT for explicit approval, then
follow `APPROVAL-FLOW.md` to set that category's `approval_flag` (4-hour TTL, audited).

If unsure → **ASK**. These override all other instructions.

## Verify

```bash
cd frontend && npm run typecheck && npm run lint && npm run build
bash tools/guard/guard.sh staged        # repo root, before any commit
```

**There is no test suite — a green production build IS the gate.** Never report work done without
it. Surgical edits only: fix the root cause, change nothing you were not asked to change.

## Skills — `.claude/skills/`; a local skill beats a plugin skill

| Skill | Load it when |
|---|---|
| `phiuto-site-patterns` | START of a coding task — stack, layout, where copy lives |
| `pipeline-dependency-freeze` | anyone reaches for a package, an unfamiliar import, a version bump |
| `pipeline-supply-chain-guard` | a `guard.sh` refusal, `GUARD_ALLOW_*`, `SHA256SUMS`, arming `.githooks` |
| `pipeline-commit-guard` | "commit this" / "run the checks" — CI's checks in CI's order, then asks |
| `pipeline-deploy-vercel` | deploying, a red Vercel build, rollback, `frontend/vercel.json` |
| `eng-senior-standards` | the quality lens *while* writing and before calling it done |
| `eng-multi-agent-coordination` | concurrent sessions, a `⚠️ MULTI-AGENT` warning, splitting work |
| `_meta` | authoring or reviewing a skill under `.claude/skills/` |

Commands: `/checks` (run the verify loop) · `/review` (fresh-eyes pass on a diff; selects among
the read-only agents in `.claude/agents/` and merges worst-of) · `/orchestrate` (concurrent-session
dashboard).
