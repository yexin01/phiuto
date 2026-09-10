# ADR-0007 — the `.claude/` harness is partly committed; runtime state stays machine-local

**Status:** Accepted
**Date:** 2026-09-10
**Supersedes:** [ADR-0005](0005-claude-harness-gitignored.md)

## Context

[ADR-0005](0005-claude-harness-gitignored.md) — accepted earlier the same day — ignored `.claude/`
in full and named the cost in its own consequences: *"A stranger gets almost nothing … not the
dependency freeze, not 'never commit unprompted', not 'never create a branch', not the HARD STOP
list, not the skills, not the three agents."* It called that **"the most dangerous consequence in
this log,"** and mitigated it with a hand-maintained second copy of intent in
[`../../AGENTS.md`](../../AGENTS.md), while conceding *"nothing detects that drift."*

The trigger for revisiting is a team: more than one developer working in `frontend/` and needing the
same guards, review agents and standing constraints on their own machine.

ADR-0005 explicitly weighed committing a curated subset and rejected it — *"this is the closest call
in this ADR; a reasonable person still chooses it."* It sank on two objections. One of them rested
on a reading of the guard that turns out to be wrong.

## What changed

**The allowlist hole is not permanent.** ADR-0005's objection *(d)* was that getting `.claude/` past
the new-dotfile gate needs an `tools/guard/allowlist.txt` entry that *"would simultaneously blind the
secret scan and the blob-size check over the one directory an agent writes to most."* That is true
only while the entry exists. The gate in [`../../tools/guard/guard.sh`](../../tools/guard/guard.sh) is:

```sh
if ! git cat-file -e "HEAD:$f" 2>/dev/null && ! path_allowed "$f"; then
```

It fires only for a path **not already in `HEAD`**. So the allowlist entry is needed for exactly one
commit. Landing the files and then deleting the entries leaves the gate satisfied by `HEAD` and
restores the secret scan and the blob-size check permanently. This ADR is landed that way, in two
commits, and the entries are gone by the second. Before landing, `secretscan.sh` was run over all 36
paths and exited 0 — so the window blinds a scan that had nothing to find.

**Objections (a), (b) and (c) were about specific files, not the directory.** They are answered by
ignoring by default and re-including a named list, rather than by ignoring everything:

- *(a) runtime write target* — `logs/`, `agent-sessions/`, `worktrees/` and `.audit.log` are never
  re-included, so no session state can reach history.
- *(b) approval flags are a security control* — every `.*-approved` flag stays ignored. A stale
  four-hour HARD STOP exemption still cannot arrive in a fresh clone.
- *(c) `settings.json` must never reach git* — it stays ignored, **and** it is independently refused
  by `guard.sh`'s `FORBID_RE`, which `allowlist.txt` cannot exempt because that check consults
  `ALLOW_RE` only. Wiring ships as `.claude/settings.example.json`, a filename that deliberately does
  not match the pattern. Belt and braces: the ignore rule could be deleted and the guard would still
  refuse the file.

Each of the thirteen sensitive paths was verified with `git check-ignore` before landing, and each of
the twelve harness paths verified trackable.

## Decision

`.claude/` is ignored by default (`.claude/*`) with an explicit re-include list: `CLAUDE.md`,
`APPROVAL-FLOW.md`, `hard-stop-paths.json`, `settings.example.json`, `statusline.sh`, and the
`agents/`, `commands/`, `hooks/`, `output-styles/` and `skills/` directories.
[`../../.gitignore`](../../.gitignore) is the enforced list and states the reasoning at the lines
themselves.

`.claude/skills/graphify/` is excluded by name: a third-party skill, measured as a net token loss on
a 26-file repo, and the only skill that fails `check-skills.py`.

The pattern is `.claude/*`, not `.claude/`, because git cannot re-include a file inside an excluded
directory.

## Consequences

**Good:**

- The asymmetry ADR-0005 called its most dangerous consequence is gone. A clone now carries the
  standing constraints, the HARD STOP list, the skills, the agents and the hooks.
- The harness is versioned: there is history to bisect when a hook misbehaves, and a diff to review
  when a control is narrowed. ADR-0005 listed the absence of all three as a cost.
- `AGENTS.md` is still the entry point for a non-Claude agent, but it is no longer the *only* copy of
  the rules, so its drift is now a documentation bug rather than a safety hole.

**Bad / watch out for:**

- **The subset is still a judgement re-made on every new file, and the default now fails quiet.**
  ADR-0005's sharpest objection survives intact. `.claude/*` is deny-by-default, so a new hook or
  skill is ignored until someone adds a `!` line — it silently does not ship. That is the safe
  direction for secrets and the unsafe direction for the stated goal, and it is exactly the failure
  mode ADR-0005 predicted: *"a new control that quietly lands on the ignored side."* Nothing detects
  it today. Anyone adding a file under `.claude/` must add the re-include line in the same commit.
- **`.claude/**` now goes through the guard's staged pass** on every commit that touches it. That is
  the point, but it means a harness edit can now be *blocked* by the guard, which was previously
  impossible.
- **A dirty working tree is still normal.** `.audit.log` and `agent-sessions/*.json` change during
  every session. They are ignored, so they no longer dirty `git status` — but a stray agent worktree
  under `.claude/worktrees/` is ignored rather than absent, and a 425 MB one appeared again on
  2026-09-10. Ignoring it is not the same as preventing it.
- **`rg` and `grep` still skip the ignored parts of `.claude/`.** The rename that left 19 stale
  references alive is only half-fixed: tracked harness files are now searchable, `logs/` and
  `agent-sessions/` are not. [`../../tools/checks/check-doc-links.mjs`](../../tools/checks/check-doc-links.mjs)
  must keep naming `.claude/` as an explicit root.

## Key files

- [`../../.gitignore`](../../.gitignore) — the enforced re-include list, with the reasoning inline
- [`../../tools/guard/guard.sh`](../../tools/guard/guard.sh) — `FORBID_RE`, and the `HEAD`-aware dotfile gate this ADR turns on
- [`../../tools/guard/allowlist.txt`](../../tools/guard/allowlist.txt) — must **not** contain `.claude/` paths; if it does, the second commit was skipped
- [`0005-claude-harness-gitignored.md`](0005-claude-harness-gitignored.md) — the superseded decision, still worth reading for the alternatives
- [`../../AGENTS.md`](../../AGENTS.md) — the operating contract for an agent without the harness
