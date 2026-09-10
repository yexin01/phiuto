#!/usr/bin/env bash
# SessionStart hook: print a summary of other active agent sessions on startup.
# Silent if no other active sessions. Never blocks (always exits 0).

set -uo pipefail
trap 'exit 0' ERR

PROJECT_ROOT="${CLAUDE_PROJECT_DIR:-$(pwd)}"
SESSIONS_DIR="$PROJECT_ROOT/.claude/agent-sessions"
STALE_SECONDS=1800  # 30 minutes

command -v jq >/dev/null 2>&1 || exit 0
[[ -d "$SESSIONS_DIR" ]] || exit 0

payload="$(cat 2>/dev/null || true)"
current_session="$(printf '%s' "$payload" | jq -r '.session_id // empty' 2>/dev/null)"
[[ -z "$current_session" ]] && current_session="${CLAUDE_SESSION_ID:-}"

now_epoch="$(date +%s)"
active_lines=()

for f in "$SESSIONS_DIR"/*.json; do
  [[ -f "$f" ]] || continue

  other_session="$(jq -r '.session_id // empty' "$f" 2>/dev/null)" || continue
  [[ -z "$other_session" ]] && continue
  [[ "$other_session" == "$current_session" ]] && continue

  last_active_str="$(jq -r '.last_active // empty' "$f" 2>/dev/null)" || continue
  [[ -z "$last_active_str" ]] && continue

  last_epoch="$(date -u -j -f "%Y-%m-%dT%H:%M:%SZ" "$last_active_str" +%s 2>/dev/null)" \
    || last_epoch="$(date -d "$last_active_str" +%s 2>/dev/null)" \
    || last_epoch=0
  age=$(( now_epoch - last_epoch ))
  (( age > STALE_SECONDS )) && continue

  short_id="${other_session:0:8}"
  task="$(jq -r '.task_summary // "unknown task"' "$f" 2>/dev/null)"
  age_min=$(( age / 60 ))
  active_lines+=("  [${short_id}] ${task} (active ${age_min}m ago)")
done

if (( ${#active_lines[@]} > 0 )); then
  printf '\n\033[36m=== OTHER ACTIVE AGENTS (%d) ===\033[0m\n' "${#active_lines[@]}"
  for line in "${active_lines[@]}"; do
    printf '%s\n' "$line"
  done
  printf 'Run /orchestrate for full details + file conflicts.\n\n'
fi

exit 0
