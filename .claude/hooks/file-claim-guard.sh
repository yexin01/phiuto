#!/usr/bin/env bash
# PreToolUse hook: advisory multi-agent file conflict warning.
#
# Before Write/Edit/MultiEdit, checks whether another active session has recently
# claimed the target file. Prints a warning to stderr but never blocks (exit 0).
# Also records the target file in this session's files_claimed list.
#
# Always exits 0 — advisory only, never blocks a tool call.

set -uo pipefail
trap 'exit 0' ERR

PROJECT_ROOT="${CLAUDE_PROJECT_DIR:-$(pwd)}"
SESSIONS_DIR="$PROJECT_ROOT/.claude/agent-sessions"
STALE_SECONDS=1800  # 30 minutes

command -v jq >/dev/null 2>&1 || exit 0
[[ -d "$SESSIONS_DIR" ]] || exit 0

payload="$(cat)"
tool_name="$(printf '%s' "$payload" | jq -r '.tool_name // empty' 2>/dev/null)"

case "$tool_name" in
  Write|Edit|MultiEdit) ;;
  *) exit 0 ;;
esac

file_path="$(printf '%s' "$payload" | jq -r '.tool_input.file_path // empty' 2>/dev/null)"
[[ -z "$file_path" ]] && exit 0

# Get current session ID
current_session="${CLAUDE_SESSION_ID:-}"
if [[ -z "$current_session" ]]; then
  current_session="$(printf '%s' "$payload" | jq -r '.session_id // empty' 2>/dev/null)"
fi

now_epoch="$(date +%s)"

# Scan other active sessions for the same file
conflict_found=0
conflict_info=""

for f in "$SESSIONS_DIR"/*.json; do
  [[ -f "$f" ]] || continue

  other_session="$(jq -r '.session_id // empty' "$f" 2>/dev/null)" || continue
  [[ "$other_session" == "$current_session" ]] && continue

  # Skip stale sessions
  last_active_str="$(jq -r '.last_active // empty' "$f" 2>/dev/null)" || continue
  [[ -z "$last_active_str" ]] && continue
  last_epoch="$(date -u -j -f "%Y-%m-%dT%H:%M:%SZ" "$last_active_str" +%s 2>/dev/null)" \
    || last_epoch="$(date -d "$last_active_str" +%s 2>/dev/null)" \
    || last_epoch=0
  age=$(( now_epoch - last_epoch ))
  (( age > STALE_SECONDS )) && continue

  # Check if the target file is in this session's claimed list
  claimed="$(jq -r --arg fp "$file_path" '.files_claimed[] | select(. == $fp)' "$f" 2>/dev/null)"
  if [[ -n "$claimed" ]]; then
    short_id="${other_session:0:8}"
    task="$(jq -r '.task_summary // "unknown task"' "$f" 2>/dev/null)"
    conflict_found=1
    conflict_info="⚠️  MULTI-AGENT: '$file_path' was recently edited by session ${short_id} (\"${task}\")"
    break
  fi
done

if (( conflict_found )); then
  printf '%s\n' "$conflict_info" >&2
  printf 'Coordinate with the other session or confirm you intend to edit this file concurrently.\n' >&2
fi

# Update current session's files_claimed (add file if not already present)
if [[ -n "$current_session" ]]; then
  session_file="$SESSIONS_DIR/${current_session}.json"
  if [[ -f "$session_file" ]]; then
    # Add file_path to files_claimed if not already there
    updated="$(jq --arg fp "$file_path" '
      if (.files_claimed | map(select(. == $fp)) | length) == 0
      then .files_claimed += [$fp]
      else .
      end
    ' "$session_file" 2>/dev/null)"
    # atomic write (tmp + mv) so a concurrent reader never sees a half-written file
    [[ -n "$updated" ]] && printf '%s' "$updated" > "${session_file}.tmp.$$" \
      && mv -f "${session_file}.tmp.$$" "$session_file" \
      || rm -f "${session_file}.tmp.$$" 2>/dev/null
  fi
fi

exit 0
