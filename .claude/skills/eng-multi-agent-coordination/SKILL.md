---
name: eng-multi-agent-coordination
description: 'Coordinating concurrent Claude Code sessions on this repo: one working tree, one branch, no worktrees, so every safeguard is advisory. Fires on a "⚠️ MULTI-AGENT" warning before a Write or Edit, "who else is working on this", "another session is running", "split this across two sessions", "hand this off", or a confusing entry under .claude/agent-sessions/. Covers what the session hooks record and where it misleads, the surfaces two sessions must never share (tools/guard plus SHA256SUMS, the lockfile), and how to hand over. Not subagents in one session (superpowers:dispatching-parallel-agents) or worktrees (superpowers:using-git-worktrees), which this repo forbids.'
---

# Concurrent sessions on one working tree

The realistic case here is one person with two or three Claude sessions open on the same
checkout of a two-page site. There is one branch and one working tree — branching is
forbidden, so worktree isolation is not on the table and every session is editing the same
files on disk. All coordination is advisory. Nothing is locked and nothing is blocked; the
only thing standing between two sessions and a silently clobbered edit is noticing.

## What the hooks actually record

One JSON file per session under `.claude/agent-sessions/`, gitignored like the rest of
`.claude/`, written by three hooks:

- `.claude/hooks/agent-heartbeat.sh` (UserPromptSubmit) creates or refreshes
  `<session_id>.json` on every user message — `session_id`, `started_at`, `last_active`,
  `task_summary`, `files_claimed`, `host` — and deletes *other* sessions' files that have
  been idle more than 30 minutes.
- `.claude/hooks/agent-startup-report.sh` (SessionStart) prints the other sessions active
  in the last 30 minutes, with their summaries.
- `.claude/hooks/file-claim-guard.sh` (PreToolUse on Write/Edit/MultiEdit) appends the
  target path to this session's `files_claimed`, and prints `⚠️ MULTI-AGENT` to stderr when
  another live session already claimed that exact path.

Four things about that record mislead if you trust it naively:

- **`task_summary` is frozen.** It is the first 120 characters of the session's *first user
  prompt*, preserved on every later turn. It never describes what a session is doing now.
- **A claim means "has written", not "is working on".** `files_claimed` only ever grows, and
  only on a Write or Edit. A session can be deep in a file it has never claimed, so no
  warning is not evidence that nobody else is there.
- **The match is exact string equality** on the absolute path the tool was given.
- **All three hooks need `jq`** and exit silently without it. No banner can mean no company
  or no `jq`.

## When a ⚠️ MULTI-AGENT warning appears

Say it out loud to the user — never dismiss it silently — then take one of three routes:

- **Defer** (the default). Finish everything that does not touch the file, come back after.
- **Move.** Do the same work somewhere that is not contended, if the task allows it.
- **Proceed**, only once the user says so, and say which file and which session you are
  overlapping with so the collision is on the record.

## What two sessions must never do at once

The app is about two dozen files, so partition by naming the exact files each session owns.
"Domains" are more scheme than this repo needs. Two surfaces are strictly serial:

- **`tools/guard/`, `.githooks/`, `.github/workflows/`** — every edit under `tools/guard/`
  requires regenerating `tools/guard/SHA256SUMS`. Two sessions regenerating it write over
  each other and CI's tamper check goes red. One session, start to finish.
- **`frontend/package.json` + `frontend/package-lock.json`** — never two lockfile writers.
  The guard also refuses a `package.json` staged without its lockfile, so a half-owned
  change cannot even be committed.

Beyond those, the collision most likely to catch you out is the site's shared spine:
`frontend/src/lib/site.ts`, `frontend/src/lib/content.ts` and
`frontend/src/app/globals.css` are used by both pages, so two sessions "on different pages"
are usually still in the same three files. Docs (`identity/`, `docs/`, `README.md`) and
`.claude/` itself parallelise cleanly.

Committing is serial by definition and needs the user's approval anyway. Two sessions must
never be staging at the same time — `git add` is repo-wide, so the other session's
half-finished work ends up in your commit.

`/orchestrate` prints who is active, what they have claimed and where the surfaces clash.
Run it before splitting work up, and when a warning fires.

## Handing off

Because `task_summary` never updates, the handoff has to go where the next session will
actually look:

1. **Tell the user.** What is done, what is next, which files are mid-flight. This is the
   channel that always works.
2. Leave a `// TODO(handoff):` comment in any file you left half-finished. The next session
   finds it while reading the file, without knowing the registry exists.
3. Optionally rewrite the summary so the startup banner and `/orchestrate` show something
   current:

```bash
f=$(ls -t .claude/agent-sessions/*.json | head -1)   # yours: the heartbeat just wrote it
jq --arg s 'DONE hero copy · NEXT wire NextPageLink' '.task_summary=$s' "$f" > "$f.tmp" && mv "$f.tmp" "$f"
```

Clearing stale state: `rm .claude/agent-sessions/<session_id>.json` for one,
`rm -f .claude/agent-sessions/*.json` for all. Both are safe — the files are local runtime
state and the next message rebuilds yours.

## What this does not do

It never blocks a write, it does not merge anything, and it knows nothing about git. Two
sessions editing one file still produce whatever the later write says, with no conflict
markers and no record other than the warning nobody read.

## Neighbours

- `superpowers:dispatching-parallel-agents` — subagents inside a single session, which share
  your context and your session file. This skill is about separate top-level sessions.
- `superpowers:using-git-worktrees` — does not apply here; creating a branch or a worktree
  is forbidden in this repo.
- `/orchestrate` reports the state; this skill decides what to do about it.
