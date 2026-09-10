# Shared: HARD STOPs

[`.claude/hard-stop-paths.json`](../../hard-stop-paths.json) is the **enforced source of truth**, read at runtime by `.claude/hooks/hard-stop-guard.sh` on every Write/Edit. Read it on dispatch. Never restate its globs here or in an agent — a second copy drifts silently.

It protects phiuto's own safety machinery, by category: the **supply-chain guard tooling** (`tools/guard/`), the **git hooks** (`.githooks/`), the **CI and audit workflows** (`.github/workflows/`), and the **dependency manifest and lockfile** (`frontend/`). Each category in the JSON carries its globs, its `approval_flag`, and the skill that owns the approved procedure.

Reviewing a diff:

```bash
PATTERN=$(jq -r '.categories | to_entries[] | .value.paths[]' .claude/hard-stop-paths.json \
  | sed 's#\*\*#@@G@@#g; s#\*#[^/]*#g; s#@@G@@#.*#g' | paste -sd'|' -)
git diff --name-only HEAD | grep -E "^($PATTERN)" || echo "no HARD STOP touches"
```

Any match without explicit approval in the conversation (or a live `approval_flag` file — see [APPROVAL-FLOW.md](../../APPROVAL-FLOW.md), 4-hour TTL) is 🛑, naming the category and its skill. Do not soften one because the change is small, and do not assume prior approval.

Adjacent footgun the hook cannot catch: editing anything under `tools/guard/` without regenerating `tools/guard/SHA256SUMS` in the same commit makes CI's *"The guard has not been tampered with"* step fail. Flag it; the regeneration command lives in `docs/SUPPLY-CHAIN.md`.
