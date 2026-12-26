# CLAUDE.md — phiuto

A **static Next.js marketing site** in `frontend/` with a **small public route table** (`routeTable` in `lib/site.ts`, ADR-0020): `/` the pitch,
`/product` the detail, `/demos` (Examples), `/scout` the live scout, `/scout/run` a run (by link only).
`/demos/*` samples are `noindex` and carry a "Sample data" strip; `/internal/lead-engine-demo` and the
old `/product/*` pages now redirect. The primary call to action is the scout; LinkedIn is a quiet text
link. The *site* has no backend, database,
auth, API route, i18n or test suite — never write site code or docs that imply one. Beside it, `backend/` is a separate **lead engine** (Python, `uv`,
SQLite, OpenAI). Only the scout pages call it, from the visitor's browser, through
`frontend/src/app/scout/engineClient.ts`. It is a local single-key demo by default (ADR-0009), the
engine of the public scout in `PHIUTO_MODE=public` and, in `PHIUTO_MODE=hosted`, a product for
external clients who bring their own OpenAI key (ADR-0011,
`docs/superpowers/specs/2026-09-21-hosted-byok-product-design.md`). `.claude/` is **partly shared**: the harness (`CLAUDE.md`, `hooks/`, `agents/`,
`commands/`, `skills/`, `hard-stop-paths.json`) is committed so the whole team gets it; runtime
scratch (`logs/`, `agent-sessions/`, `worktrees/`, `.audit.log`, `settings*.json`, every
`.*-approved` flag) stays machine-local and gitignored. `.gitignore` is the enforced list.

**Authority.** `identity/00–14.md` (product + architecture; 12–14 are the hosted-backend plan —
`backend/` is a deliberately reduced version of it, every departure recorded in `docs/adr/0009`
and `0011`) · `docs/SUPPLY-CHAIN.md` (guard design, threat model, residual risk) · `README.md` (setup,
scripts, Vercel). `docs/backend/IMPLEMENTATION-PLAN.md` is a **withdrawn stub: never cite it.**

## Standing constraints — non-negotiable

1. **No new npm dependencies.** Frozen since 2026-09-09. Runtime deps are exactly `next`, `react`,
   `react-dom`. An import of anything else is a stop → `pipeline-dependency-freeze`.
2. **Never `git add` / `commit` / `rm` / `push` unprompted.** ASK every time — *including* when a
   skill's own instructions say to commit. That instruction does not override this line.
3. **Never create a branch.** `git branch <name>`, `checkout -b`, `switch -c`, `worktree add`,
   `EnterWorktree`, `superpowers:using-git-worktrees` — all forbidden; `main` is the only branch.
   `hooks/safety-guard.sh` covers Bash; this line covers everything else.
4. **Commits carry only the owner's account** (owner, 2026-12-26). Author and committer are
   `Xin Ye <126525735+yexin01@users.noreply.github.com>`, with no `Co-Authored-By` or
   `Claude-Session` line and no signature by another account's key. This overrides the attribution a
   tool or session asks for. Where git is set up for another account, say it per command: `git -c user.name="Xin Ye" -c
   user.email=126525735+yexin01@users.noreply.github.com -c commit.gpgsign=false commit`.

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

```bash
cd backend && uv run pytest                  # only when backend/ changed — no key, no network
```

**The site has no test suite — a green production build IS its gate**; `backend/` does have one.
Never report work done without the gate for whatever you touched. Surgical edits only: fix the root cause, change nothing you were not asked to change.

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
