#!/usr/bin/env bash
# Append a single JSON line to .claude/.audit.log for forensic review.
#
# Usage:
#   audit-log.sh <event> <path> <flag-or-pattern> <scope-or-secret-type> <tool>
#
# Example:
#   audit-log.sh hard-stop-bypass tools/guard/guard.sh .claude/.guard-approved guard Edit
#   audit-log.sh secret-leak-blocked frontend/src/lib/site.ts next-public-secret secret Write
#
# Designed to be best-effort: any error is swallowed so the calling hook
# continues without disruption. Audit gaps are visible in the log (line count
# vs hook fires) — they should not be visible to the user mid-workflow.

set -u

PROJECT_ROOT="${CLAUDE_PROJECT_DIR:-$(pwd)}"
LOG_FILE="$PROJECT_ROOT/.claude/.audit.log"

# Fail silent: any error here must not block the parent hook.
trap 'exit 0' ERR

event="${1:-unknown}"
path="${2:-}"
flag_or_pattern="${3:-}"
scope="${4:-}"
tool="${5:-}"

ts="$(date -u +"%Y-%m-%dT%H:%M:%SZ")"
host="$(hostname 2>/dev/null || echo unknown)"

# Build one-line JSON; jq if available for safe escaping, else fall back.
if command -v jq >/dev/null 2>&1; then
  jq -n -c \
    --arg ts "$ts" \
    --arg event "$event" \
    --arg path "$path" \
    --arg flag "$flag_or_pattern" \
    --arg scope "$scope" \
    --arg tool "$tool" \
    --arg host "$host" \
    --arg actor "claude" \
    '{ts:$ts, event:$event, path:$path, flag_or_pattern:$flag, scope:$scope, tool:$tool, host:$host, actor:$actor}' \
    >> "$LOG_FILE" 2>/dev/null
else
  # Fallback: best-effort plain JSON (no escaping of special chars in $path)
  printf '{"ts":"%s","event":"%s","path":"%s","flag_or_pattern":"%s","scope":"%s","tool":"%s","host":"%s","actor":"claude"}\n' \
    "$ts" "$event" "$path" "$flag_or_pattern" "$scope" "$tool" "$host" >> "$LOG_FILE" 2>/dev/null
fi

exit 0
