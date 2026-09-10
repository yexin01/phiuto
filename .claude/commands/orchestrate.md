---
description: Dashboard over .claude/agent-sessions/ — active sessions, claimed files, conflicts. Run before parallel work. Read-only.
---

# /orchestrate — who else is working here

The registry is real: `hooks/agent-heartbeat.sh` writes
`.claude/agent-sessions/<session_id>.json` on every user message, and `hooks/file-claim-guard.sh`
appends to `files_claimed` on every Write/Edit. `eng-multi-agent-coordination` is the behavioural
runbook; this command only reports.

## 1. Read

```bash
ls -1 .claude/agent-sessions/*.json 2>/dev/null || echo NO_SESSIONS
```

For each file: `age = now − last_active`; keep only `age < 30 min` (the heartbeat prunes stale ones
on the *next* message, so an expired file can still be sitting there — count it as stale, not
active). `short_id` = first 8 chars of `session_id`. If nothing is active, say so and stop.

`files_claimed` holds **absolute** paths and only ever grows: a session that read a file but never
edited it claims nothing, so absence of a claim is not evidence of absence.

## 2. Conflicts

**File conflict** — the same path claimed by two active sessions. The more recently active session
has priority; the other pauses on that file.

**Surface conflict** — two active sessions on the same surface. `eng-multi-agent-coordination`
owns the full map; the two that are strictly serial and must be flagged here:

- **supply chain** — `tools/guard/**`, `.githooks/**`, `.github/workflows/**`: `SHA256SUMS` is one
  shared file both sessions would have to regenerate.
- **deps** — `frontend/package.json`, `frontend/package-lock.json`: never two lockfile writers.

Both are also HARD STOP territory (`.claude/hard-stop-paths.json` is the enforced list) — flag any
active session claiming them and check the user approved that work. `frontend/src/**` is risky
(two pages sharing `globals.css` and `lib/site.ts`); docs and `.claude/**` parallelise cleanly.

## 3. Output

```
=== active sessions (2) ===
[23fc0083]  adapt the imported claude setup        3m ago · Xins-MacBook-Air
            harness  ·  .claude/skills/pipeline-*/SKILL.md (4 files)
[a1b2c3d4]  tighten the product page hero         11m ago · Xins-MacBook-Air
            site     ·  frontend/src/app/product/page.tsx, frontend/src/app/globals.css

conflicts   file: none · surface: none
2 active · clean
```

On a conflict, replace that line with the specific clash and one concrete resolution — merge the
two tasks into one session, or sequence them (name which finishes first):

```
conflicts   file: frontend/src/app/globals.css → [23fc0083] + [a1b2c3d4]
            → [a1b2c3d4] is more recent; [23fc0083] pauses on that file or takes it after.
2 active · action needed
```

## Notes

- Read-only — never writes or edits.
- Clear one stale session: `rm .claude/agent-sessions/<session_id>.json`. All: `rm -f .claude/agent-sessions/*.json`.
- Session files are gitignored local runtime state, like the rest of `.claude/`.
