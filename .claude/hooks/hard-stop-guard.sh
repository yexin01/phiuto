#!/usr/bin/env bash
# PreToolUse hook: intercept Write/Edit on HARD STOP files and route Claude to
# the skill that owns that surface, with a clear next step.
#
# Every path, category, mode, flag and skill comes from
# .claude/hard-stop-paths.json (single source of truth). This script hardcodes
# none of them — add or retire a category THERE, never here.
#
# Per-category mode:
#   block  refuse the write (exit 2) and name the owning skill   [default]
#   ask    hand the decision to the user for this one write
#   warn   allow, print a notice, record it in .claude/.audit.log
#
# Exit codes:
#   0  = allow the tool call
#   2  = block the tool call; stderr is shown to Claude as the deny reason
#
# Deliberately FAIL-CLOSED (unlike the advisory hooks): missing jq, or an
# unreadable / malformed / empty hard-stop-paths.json, blocks instead of
# allowing. A safety floor that fails open can be switched off by deleting one
# file, silently. A block here is the deliberate outcome, not a wedged session —
# the fix is always to repair the JSON.
#
# .claude/** stays editable so an agent can maintain its own harness; the
# enforcement files are covered by a `warn` category, not a block.
#
# Runs on EVERY Write/Edit tool call, so keep it fast (<50ms).

set -u

# Fail-closed: any unhandled error blocks the tool call with a generic message.
trap 'echo "🛑 hard-stop-guard.sh errored unexpectedly — blocking tool call as a safety fallback. Fix .claude/hooks/hard-stop-guard.sh before proceeding." >&2; exit 2' ERR

command -v jq >/dev/null 2>&1 || {
  echo "🛑 hard-stop-guard.sh: jq not available — blocking tool call as a safety fallback. Install jq or fix the hook." >&2
  exit 2
}

PROJECT_ROOT="${CLAUDE_PROJECT_DIR:-$(pwd)}"
PATHS_FILE="$PROJECT_ROOT/.claude/hard-stop-paths.json"
AUDIT_LOG_HOOK="$PROJECT_ROOT/.claude/hooks/audit-log.sh"

[[ -r "$PATHS_FILE" ]] || {
  echo "🛑 hard-stop-guard.sh: $PATHS_FILE missing or unreadable — blocking tool call as a safety fallback." >&2
  exit 2
}

# Read the hook payload from stdin (JSON)
payload="$(cat)"
tool_name="$(printf '%s' "$payload" | jq -r '.tool_name // empty')"
file_path="$(printf '%s' "$payload" | jq -r '.tool_input.file_path // .tool_input.notebook_path // empty')"

case "$tool_name" in
  Write|Edit|MultiEdit|NotebookEdit) ;;
  *) exit 0 ;;
esac

# Collapse '.', '..' and duplicate slashes WITHOUT touching the filesystem: the
# file being written may not exist yet, so `realpath -e` is out, and shelling out
# to realpath/python3 would give this fail-closed hook a second prerequisite
# beyond jq. Pure parameter expansion, bash 3.2 compatible (macOS ships 3.2, so
# no `unset arr[-1]` and no `${arr[-1]}` here).
#
# This is load-bearing, not hygiene. Without it a plain prefix strip leaves any
# non-canonical path unmatchable, and `<root>/./frontend/package.json` sails past
# EVERY category - no block, no warning, and no .claude/.audit.log line, which is
# the sole compensating control for the `warn` categories.
canonicalize() {
  local p="$1" seg stack="" oldIFS="$IFS" had_f=""
  case "$p" in /*) ;; *) p="$PROJECT_ROOT/$p" ;; esac
  case "$-" in *f*) had_f=1 ;; esac
  set -f                       # a literal '*' in a path must not glob below
  IFS='/'
  # shellcheck disable=SC2086  # deliberate split on '/', globbing disabled above
  set -- $p
  IFS="$oldIFS"
  [ -n "$had_f" ] || set +f
  for seg in "$@"; do
    case "$seg" in
      ''|.) ;;                       # '//' and '/./' collapse away
      ..)   stack="${stack%/*}" ;;   # pop; clamps at root rather than escaping
      *)    stack="$stack/$seg" ;;
    esac
  done
  printf '%s' "${stack:-/}"
}

# Normalize to a repo-relative path. Strip the ACTUAL project root, never a
# fixed marker: a worktree path can repeat the repo name above its real root and
# a marker-based strip would leave an unmatchable rel - silently bypassing every
# HARD STOP. Both sides are canonicalized first, so the strip cannot be defeated
# by a '.' or '..' segment on either the payload path or CLAUDE_PROJECT_DIR.
ROOT_CANON="$(canonicalize "$PROJECT_ROOT")"
if [[ -n "$file_path" ]]; then
  FILE_CANON="$(canonicalize "$file_path")"
else
  FILE_CANON=""
fi
rel="${FILE_CANON#"$ROOT_CANON"/}"

# Belt and braces: canonicalize() cannot emit these, so if one survives, the
# assumption above is broken and the safe answer is to refuse, not to guess.
case "$rel" in
  ./*|../*|*/../*|*/./*)
    echo "hard-stop-guard.sh: could not canonicalize '$file_path' - blocking tool call as a safety fallback." >&2
    exit 2
    ;;
esac

# Glob match. Bash `case` is anchored to the whole string and its `*` crosses
# `/`, so `tools/guard/**` and `tools/guard/*` both mean "anything under it".
match_pattern() {
  local path="$1" pattern="$2" rc=1 saved
  # macOS volumes are case-insensitive: `Tools/Guard/guard.sh` is the guard file, so the match must be too
  saved=$(shopt -p nocasematch || true)
  shopt -s nocasematch
  # shellcheck disable=SC2254  # pattern is intentional glob
  case "$path" in
    $pattern) rc=0 ;;
  esac
  eval "$saved"
  return "$rc"
}

# ── Session-approval override ────────────────────────────────────────
APPROVAL_TTL_SECONDS=14400   # 4 hours
TTL_HOURS=$(( APPROVAL_TTL_SECONDS / 3600 ))

# Flag path is repo-relative, straight from the JSON — no name is rebuilt here.
check_session_approval() {
  local flag_file="$PROJECT_ROOT/$1"
  [[ -f "$flag_file" ]] || return 1
  local mtime
  mtime="$(stat -f %m "$flag_file" 2>/dev/null || stat -c %Y "$flag_file" 2>/dev/null || echo 0)"
  [[ "$mtime" -gt 0 ]] || return 1
  local now age
  now="$(date +%s)"
  age=$(( now - mtime ))
  (( age < APPROVAL_TTL_SECONDS ))
}

# Audit scope label, derived from the flag file: .claude/.guard-approved → guard.
scope_of() {
  local base="${1##*/}"
  base="${base#.}"
  printf '%s' "${base%-approved}"
}

audit_log() {
  # event path flag scope tool
  [[ -x "$AUDIT_LOG_HOOK" ]] || return 0
  "$AUDIT_LOG_HOOK" "$@" 2>/dev/null || true
}

allow_with_note() {
  local category="$1" path="$2" flag="$3"
  audit_log "hard-stop-bypass" "$path" "$flag" "$(scope_of "$flag")" "$tool_name"
  printf 'ℹ️  hard-stop-guard: %s edit allowed — session approval active at %s (< %sh). File: %s. Delete the flag file to re-arm the block.\n' \
    "$category" "$flag" "$TTL_HOURS" "$path" >&2
  exit 0
}

block() {
  local category="$1" path="$2" skill="$3" flag="$4"
  audit_log "hard-stop-blocked" "$path" "$flag" "$(scope_of "$flag")" "$tool_name"
  cat >&2 <<EOF
🛑 HARD STOP — $category: $path

NEXT STEP: invoke the \`$skill\` skill, propose the change with its blast radius, and WAIT for explicit user approval.

After approval: \`touch $flag\` (valid ${TTL_HOURS}h) then retry; \`rm $flag\` revokes.
Approval flow: see .claude/APPROVAL-FLOW.md.
EOF
  exit 2
}

# Escalate to the USER instead of hard-blocking. Emits a PreToolUse "ask"
# decision — which MUST be the only thing on stdout — so Claude Code prompts the
# user to confirm this specific write. No category ships with mode "ask" today;
# it is the middle setting for a surface that is risky but routinely edited.
ask() {
  local category="$1" path="$2" skill="$3" flag="$4"
  audit_log "hard-stop-ask" "$path" "$flag" "$(scope_of "$flag")" "$tool_name" >/dev/null
  jq -nc \
    --arg reason "🛑 $category HARD STOP — I need your explicit approval to write $path. Recommended: route the change through the '$skill' skill. (To skip this prompt for ${TTL_HOURS}h after approving: touch $flag — rm $flag re-arms it.)" \
    '{hookSpecificOutput:{hookEventName:"PreToolUse",permissionDecision:"ask",permissionDecisionReason:$reason}}'
  exit 0
}

# Allow, but leave a trace. Used for the agent's own harness: an agent must be
# able to repair the hooks it runs under, so the protection is visibility —
# a stderr notice plus an audit line — rather than a block it could not clear.
warn() {
  local category="$1" path="$2" flag="$3"
  audit_log "hard-stop-warn" "$path" "$flag" "$(scope_of "$flag")" "$tool_name"
  printf '⚠️  hard-stop-guard: %s — %s is part of the guardrails themselves. Allowed and logged to .claude/.audit.log; tell the user what you changed and why.\n' \
    "$category" "$path" >&2
  exit 0
}

# ── Match against every category in hard-stop-paths.json ─────────────
# Iterate categories. On first match, optionally bypass via approval flag; else
# act on the category's mode.
# Fail-closed: capture jq output AND its exit status BEFORE the loop. A process
# substitution (done < <(jq …)) runs jq in a subshell whose non-zero exit the parent
# never sees, so a malformed hard-stop-paths.json would yield zero rows and fall
# through to `exit 0`, silently disabling every HARD STOP. Capturing lets us block.
# `nz` matters: bash collapses runs of tab (an IFS whitespace char), so one empty
# field would shift every field after it — every column must be non-empty.
rows="$(
  jq -r '
    def nz: if . == null or . == "" then "-" else . end;
    .categories
    | to_entries[]
    | . as $cat
    | $cat.value.paths[]
    | [ $cat.key,
        ($cat.value.approval_flag | nz),
        ($cat.value.skill         | nz),
        ($cat.value.mode          | nz),
        . ]
    | @tsv
  ' "$PATHS_FILE"
)" || {
  echo "🛑 hard-stop-guard.sh: failed to parse $PATHS_FILE — blocking tool call as a safety fallback. Fix the JSON." >&2
  exit 2
}
[[ -n "$rows" ]] || {
  echo "🛑 hard-stop-guard.sh: $PATHS_FILE yielded no HARD STOP categories — blocking as a safety fallback (expected non-empty)." >&2
  exit 2
}

while IFS=$'\t' read -r category flag skill mode pattern; do
  match_pattern "$rel" "$pattern" || continue

  if [[ "$flag" != "-" ]] && check_session_approval "$flag"; then
    allow_with_note "$category" "$rel" "$flag"
  fi

  case "$mode" in
    warn) warn  "$category" "$rel" "$flag" ;;
    ask)  ask   "$category" "$rel" "$skill" "$flag" ;;
    *)    block "$category" "$rel" "$skill" "$flag" ;;   # unknown mode → block
  esac
done <<< "$rows"

exit 0
