# ADR-0005 — `.claude/` is gitignored in full; the agent harness is machine-local

**Status:** Superseded by [ADR-0007](0007-claude-harness-partly-committed.md) (2026-09-10)
**Date:** 2026-09-10 (documents a decision pre-dating this ADR; the AGENTS.md mitigation is dated 2026-09-10)

> **Superseded the same day.** ADR-0007 commits a re-included subset of `.claude/` and keeps the
> runtime directories ignored. It reverses this ADR on one point of fact: objection *(d)* below
> assumed the `allowlist.txt` entry needed to pass the dotfile gate would be permanent. The gate is
> `HEAD`-aware, so the entry is needed for one commit and then deleted. The rest of this document —
> especially the alternatives and the "a stranger gets almost nothing" consequence — is why ADR-0007
> exists, and is still worth reading.

## Context

Most of this repo's operating knowledge lives under `.claude/`: the safety floor and standing
constraints (`CLAUDE.md`), the registered skills, three review agents plus their shared output
contract, three commands, the lifecycle hooks that enforce HARD STOPs at write time, and
`hard-stop-paths.json` — the **only** enforced path list.

The same directory is also a runtime write target. It currently holds `.audit.log` (a growing
record of every hook decision), `agent-sessions/*.json` (a live registry that auto-expires after 30
minutes of inactivity), `logs/`, and the approval flags that bypass a HARD STOP category for four
hours. `settings.json` carries machine-local permission and hook wiring; three `*.local.md` hookify
rules are ignored twice over by pattern as well as by directory.

The whole directory is ignored, and [`../../.gitignore`](../../.gitignore) states both reasons at
the ignore line:

1. **It is agent scratch space.** Session registries, audit logs, approval flags and agent worktrees
   are written at runtime — *"one stray worktree once dragged 464 MB of an unrelated repo into this
   tree."*
2. **The supply-chain guard treats every new dotfile path as suspect** (ADR-0004), and the only way
   past that gate is an entry in `tools/guard/allowlist.txt` — which would **also** exempt
   `.claude/` from the secret scan and the blob-size check. Ignoring the directory keeps the guard
   strict over everything it can still see.

## Decision

**`.claude/` is gitignored in full**, along with `CLAUDE.local.md` and `*.local.md`. Nothing in the
harness ships, is reviewed, or is versioned.

The accepted corollary: **any instruction that must survive a fresh clone has to live in a committed
file.** That is `README.md` for setup and conventions, `docs/` for mechanism, `identity/` for
product authority, this log for decisions, and — since 2026-09-10 —
[`../../AGENTS.md`](../../AGENTS.md) for the operating contract itself.

## Alternatives considered

**Commit the harness.** Rejected on four counts, in descending order of how disqualifying they are.
*(a)* It is a **write target**: `.audit.log`, `agent-sessions/*.json`, `logs/` and the approval flags
change during every session, so every session would produce a dirty working tree and every commit
would risk carrying someone else's session state as history. *(b)* The approval flags are a
**security control** — committing one commits a bypass, and a stale flag arriving in a fresh clone is
a four-hour HARD STOP exemption nobody chose. *(c)* `settings.json` is on the guard's own list of
things that must never reach git (it sits beside `.env` and `.npmrc` in
[`../SUPPLY-CHAIN.md`](../SUPPLY-CHAIN.md)'s "what this genuinely stops"), because permission and
hook wiring is exactly what an attacker would want to edit. *(d)* The dotfile gate: getting the
directory past it needs an `allowlist.txt` entry that would simultaneously blind the secret scan and
the blob-size check over the one directory an agent writes to most. That is buying shareability by
making the guard blind where it is most needed.

**Commit a curated subset — `CLAUDE.md`, `skills/`, `agents/`, `commands/` — and keep ignoring the
runtime directories.** Rejected, and this is the closest call in this ADR; a reasonable person still
chooses it. Two things sank it here. The subset is a **permanent judgement that must be re-made on
every new file** under `.claude/`, by the same people who have already shipped one hook that was
never wired into `settings.json` and two agents that had no entry point for weeks — the failure mode
is a new control that quietly lands on the ignored side. And *(d)* above still applies: a
committed subset is still new dotfile paths facing the same gate and needing the same allowlist
entry. What the subset would actually buy — a stranger arriving with the constraints in hand — is
bought instead by one committed file at a fraction of the surface.

**A second repository for the harness.** Rejected. It desynchronises from the code it governs: a
skill that names `frontend/src/lib/site.ts` and quotes its line counts is only true at a given
commit, and nothing would pin the two together. It also adds a clone step to setup that a fresh
machine will skip, and the hooks resolve paths relative to `CLAUDE_PROJECT_DIR`.

## Consequences

**Good:**

- No runtime state, no audit log and no approval flag can ever enter history.
- The guard stays strict over every path it can see, with no allowlist hole at the root.
- Personal overrides (`CLAUDE.local.md`, `settings.local.json`) are free and invisible to everyone
  else — a real benefit on a repo with concurrent sessions.

**Bad / watch out for:**

- **A stranger gets almost nothing.** A fresh clone — or any non-Claude agent, Codex, Cursor,
  Copilot, Gemini CLI — sees `README.md`, `identity/`, `docs/`, `tools/` and `frontend/`, and **none
  of the standing constraints**: not the dependency freeze, not "never commit unprompted", not
  "never create a branch", not the HARD STOP list, not the skills, not the three agents, not
  the two checkers that live in `.claude/hooks/`. The rules bind anyway, which is the asymmetry that
  makes this the most dangerous consequence in this log.
- **Worse than invisible: a repo-wide `grep`/`rg` silently skips `.claude/`,** because the search
  tools honour `.gitignore`. That is precisely how the `identify/` → `identity/` rename of the
  authority directory left 19 stale references alive across `.claude/**` and `docs/` — the one habit
  that would have caught it structurally could not. **Any checker written for this repo must name
  `.claude/` as an explicit root**, as `tools/checks/check-doc-links.mjs` now does.
- **Nothing versions the harness.** There is no history to bisect when a hook starts misbehaving, no
  diff to review when a control is narrowed, and no way to tell an intentional change from an agent's
  self-repair. The compensating control is deliberately weak by design: HARD STOP category
  `agent_harness` is set to *warn*, not *block*, so an agent can repair its own harness while the
  stderr notice and the `.audit.log` entry make the edit visible instead of silent.
- **The mitigation is a second copy of intent, and second copies drift.**
  [`../../AGENTS.md`](../../AGENTS.md) was written on 2026-09-10, in the same session as this ADR, to
  give a fresh clone the rules that are not enforceable from a clone. It is deliberately written to
  state rules and name categories while never restating a path list, a glob, a dependency roster or
  a count — because a duplicated *list* is what this repo has already paid for twice. It still has
  to be edited by hand when a constraint changes, and **nothing detects that drift.** Treat that as
  the standing cost of this decision, not as a solved problem.
- This ADR log is itself part of the mitigation: the five decisions beside it were prose imperatives
  inside `.claude/CLAUDE.md` until today, which is the concrete cost of the harness being
  unshareable — see this directory's [README](README.md).

## Key files

- [`../../.gitignore`](../../.gitignore) — the ignore line and both reasons, at the line itself
- [`../../AGENTS.md`](../../AGENTS.md) — the committed operating contract for anyone without the harness
- [`../../README.md`](../../README.md) — "What is committed and what is not"
- [`../../tools/checks/check-doc-links.mjs`](../../tools/checks/check-doc-links.mjs) — names `.claude/` explicitly, because a gitignore-aware sweep structurally cannot
- `.claude/hard-stop-paths.json` · `.claude/CLAUDE.md` · `.claude/skills/` · `.claude/agents/` — the harness itself; present on this machine only
