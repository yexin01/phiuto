#!/usr/bin/env bash
# UserPromptSubmit hook: register/refresh this session in the multi-agent registry.
#
# Creates/updates .claude/agent-sessions/<session_id>.json on every user message.
# Preserves task_summary from the first message; subsequent turns only update last_active.
# Prunes sessions idle for > 30 minutes.
#
# Always exits 0 — never blocks a user message.

set -uo pipefail
trap 'exit 0' ERR

PROJECT_ROOT="${CLAUDE_PROJECT_DIR:-$(pwd)}"
SESSIONS_DIR="$PROJECT_ROOT/.claude/agent-sessions"
STALE_SECONDS=1800  # 30 minutes

command -v jq >/dev/null 2>&1 || exit 0

# Read payload; UserPromptSubmit provides: { session_id, prompt, cwd, transcript_path, ... }
payload="$(cat)"

session_id="$(printf '%s' "$payload" | jq -r '.session_id // empty' 2>/dev/null)"
[[ -z "$session_id" ]] && session_id="${CLAUDE_SESSION_ID:-}"
[[ -z "$session_id" ]] && session_id="$(hostname -s 2>/dev/null || hostname)-$$"

message="$(printf '%s' "$payload" | jq -r '.prompt // empty' 2>/dev/null | head -c 120)"

mkdir -p "$SESSIONS_DIR"

NOW="$(date -u +"%Y-%m-%dT%H:%M:%SZ")"
SESSION_FILE="$SESSIONS_DIR/${session_id}.json"

if [[ -f "$SESSION_FILE" ]]; then
  STARTED_AT="$(jq -r '.started_at // empty' "$SESSION_FILE" 2>/dev/null || echo "$NOW")"
  TASK_SUMMARY="$(jq -r '.task_summary // empty' "$SESSION_FILE" 2>/dev/null || echo "${message:-unknown task}")"
  FILES_CLAIMED="$(jq -c '.files_claimed // []' "$SESSION_FILE" 2>/dev/null || echo '[]')"
else
  STARTED_AT="$NOW"
  TASK_SUMMARY="${message:-unknown task}"
  FILES_CLAIMED="[]"
fi

jq -n \
  --arg session_id "$session_id" \
  --arg started_at "$STARTED_AT" \
  --arg last_active "$NOW" \
  --arg task_summary "$TASK_SUMMARY" \
  --argjson files_claimed "$FILES_CLAIMED" \
  --arg host "$(hostname -s 2>/dev/null || hostname)" \
  '{
    session_id: $session_id,
    started_at: $started_at,
    last_active: $last_active,
    task_summary: $task_summary,
    files_claimed: $files_claimed,
    host: $host
  }' > "${SESSION_FILE}.tmp.$$" 2>/dev/null \
    && mv -f "${SESSION_FILE}.tmp.$$" "$SESSION_FILE" 2>/dev/null \
    || rm -f "${SESSION_FILE}.tmp.$$" 2>/dev/null || true   # atomic write: never expose a half-written registry to a concurrent reader

# Prune stale sessions (> 30 min since last heartbeat)
now_epoch="$(date +%s)"
for f in "$SESSIONS_DIR"/*.json; do
  [[ -f "$f" ]] || continue
  [[ "$f" == "$SESSION_FILE" ]] && continue
  last_active_str="$(jq -r '.last_active // empty' "$f" 2>/dev/null)" || continue
  [[ -z "$last_active_str" ]] && continue
  # Parse ISO8601 UTC — macOS `date -u -j` (without -u it parses the stamp as LOCAL
  # time, adding a phantom TZ-offset age that prunes every fresh session), then Linux date -d
  last_epoch="$(date -u -j -f "%Y-%m-%dT%H:%M:%SZ" "$last_active_str" +%s 2>/dev/null)" \
    || last_epoch="$(date -d "$last_active_str" +%s 2>/dev/null)" \
    || last_epoch=0
  age=$(( now_epoch - last_epoch ))
  (( age > STALE_SECONDS )) && rm -f "$f"
done

exit 0
