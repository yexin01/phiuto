# Approval flow — clearing a HARD STOP

`hooks/hard-stop-guard.sh` matches every Write/Edit against
[`hard-stop-paths.json`](./hard-stop-paths.json), the only enforced list. A `block` category
refuses the write and names the skill that owns it; the `warn` category (the `.claude/`
enforcement files) allows the edit and logs it, so an agent can still repair its own harness.

Ask the JSON — paths are never restated outside it:

```bash
jq -r '.categories|to_entries[]|"\(.value.mode)\t\(.key)\t\(.value.approval_flag)\t\(.value.skill)"' \
  .claude/hard-stop-paths.json
```

Today: `.guard-approved` (guard tooling + git hooks) and `.ci-approved` (CI / audit workflows) →
`pipeline-supply-chain-guard`; `.deps-approved` (manifest + lockfile) → `pipeline-dependency-freeze`.
`.claude/` is now partly committed (the harness), but every `.*-approved` flag is explicitly
re-ignored in `.gitignore`, so no flag can be committed. Verify with
`git check-ignore -v .claude/.guard-approved` before trusting that.

## Lifecycle

1. **Blocked** → invoke the named skill, propose the change with its blast radius, stop.
2. **User approves explicitly** — "go ahead" counts, "let me think" does not.
3. **`touch .claude/.<scope>-approved`**, retry. Writes now print `ℹ️ … session approval active`
   and log a `hard-stop-bypass` line.
4. **`rm` it** when done; it expires by itself after 4 hours.

## Why mtime + TTL

The hook payload carries no stable session id, so the flag's mtime is the surrogate:
`APPROVAL_TTL_SECONDS=14400`, compared against `now - mtime`. A forgotten flag disarms itself within
the workday, `ls -l` shows when it was granted, re-`touch` extends it, and the constant is the one
dial: shorter window vs less friction on long work.

## A flag does NOT clear

- **`guard.sh` at commit/push time** — it is invisible to git; that needs a one-shot `GUARD_ALLOW_*`
  (`pipeline-supply-chain-guard`).
- **Regenerating `tools/guard/SHA256SUMS`** in the same commit after editing `tools/guard/` or
  `.githooks/`, or CI's tamper step goes red.
- `safety-guard.sh`, `secret-leak-guard.sh`, `settings.json` `permissions.deny` — separate gates.
- Reads: the hook only fires on Write/Edit/MultiEdit/NotebookEdit.

## Quick reference

```bash
touch .claude/.guard-approved                 # grant one category, 4h
ls -l .claude/.*-approved 2>/dev/null         # what is active, since when
rm -f .claude/.*-approved                     # revoke everything now
tail -20 .claude/.audit.log | jq -c '{ts,event,path,scope}'
```
