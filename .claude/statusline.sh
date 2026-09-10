#!/usr/bin/env bash
# phiuto statusline for Claude Code — wired in settings.json → statusLine.command.
# Reads the JSON payload on stdin, prints ONE line, and ALWAYS exits 0.
# Renders on every prompt: no network, no npm, at most two git calls, bash 3.2 safe.
#
#   phiuto main* Opus 4.6  SHA256SUMS!  GUARD-OK
#
# Approval badges are DATA-DRIVEN: any .claude/.<name>-approved flag inside its TTL
# renders as <NAME>-OK. Nothing here hardcodes a category, so it cannot drift out of
# sync with .claude/hard-stop-paths.json.

input=$(cat 2>/dev/null)

# Read one field from the payload. Silent (and empty) if jq is missing or input is junk.
payload_get() {
  command -v jq >/dev/null 2>&1 || return 0
  printf '%s' "$input" | jq -r "$1 // empty" 2>/dev/null
}

# --- 1. Project root + repo name ---------------------------------------------
# project_dir first: flags live in <root>/.claude, and current_dir may be frontend/.
root=$(payload_get '.workspace.project_dir')
[ -n "$root" ] || root="${CLAUDE_PROJECT_DIR:-}"
[ -n "$root" ] || root=$(payload_get '.workspace.current_dir')
[ -n "$root" ] || root=$(payload_get '.cwd')
[ -n "$root" ] || root="$PWD"
repo="${root##*/}"   # builtin; basename would be one more process per render

# --- 2. Model ----------------------------------------------------------------
model=$(payload_get '.model.display_name')

# --- 3. Git branch, dirty marker, and two cheap phiuto signals ----------------
# Both signals are derived from the SAME `git status` output — no extra process.
#   SHA256SUMS!  tools/guard/ edited without regenerating tools/guard/SHA256SUMS,
#                which makes CI's "guard has not been tampered with" step fail.
#   LOCK!        frontend/package.json changed without frontend/package-lock.json;
#                tools/guard/guard.sh refuses that pairing at commit time.
branch=""
dirty=""
guard_signal=""
if command -v git >/dev/null 2>&1; then
  branch=$(git -C "$root" branch --show-current 2>/dev/null)
  if [ -n "$branch" ]; then
    # -uno skips the untracked scan; that is the slow part.
    status=$(git -C "$root" status --porcelain -uno 2>/dev/null)
    [ -n "$status" ] && dirty="*"
    if printf '%s\n' "$status" | grep -q 'tools/guard/'; then
      printf '%s\n' "$status" | grep -q 'tools/guard/SHA256SUMS' \
        || guard_signal="${guard_signal} SHA256SUMS!"
    fi
    if printf '%s\n' "$status" | grep -q 'frontend/package\.json'; then
      printf '%s\n' "$status" | grep -q 'frontend/package-lock\.json' \
        || guard_signal="${guard_signal} LOCK!"
    fi
  fi
fi

# --- 4. Session approval flags (discovered, never hardcoded) ------------------
# Any <root>/.claude/.<name>-approved whose mtime is inside the TTL becomes <NAME>-OK.
approval_signal=""
APPROVAL_TTL=14400   # 4h, matches .claude/APPROVAL-FLOW.md
now=""
for flag in "$root"/.claude/.*-approved; do
  [ -f "$flag" ] || continue
  if [ -z "$now" ]; then          # only pay for `date` when a flag actually exists
    now=$(date +%s 2>/dev/null)
    [ -n "$now" ] || now=0
  fi
  mtime=$(stat -f %m "$flag" 2>/dev/null || stat -c %Y "$flag" 2>/dev/null || echo 0)
  case "$mtime" in ''|*[!0-9]*) mtime=0 ;; esac
  [ $(( now - mtime )) -lt "$APPROVAL_TTL" ] || continue
  name="${flag##*/}"
  name=${name#.}
  name=${name%-approved}
  [ -n "$name" ] || continue
  # ${name^^} is bash 4+; macOS ships bash 3.2, so uppercase with tr.
  name=$(printf '%s' "$name" | tr '[:lower:]' '[:upper:]')
  approval_signal="${approval_signal} ${name}-OK"
done

# --- 5. Assemble -------------------------------------------------------------
RESET="\033[0m"; BOLD="\033[1m"; DIM="\033[2m"
YELLOW="\033[33m"; RED="\033[31m"; CYAN="\033[36m"

line=""
[ -n "$repo" ] && line="${DIM}${repo}${RESET}"
if [ -n "$branch" ]; then
  [ -n "$line" ] && line="${line} "
  line="${line}${BOLD}${YELLOW}${branch}${dirty}${RESET}"
fi
if [ -n "$model" ]; then
  [ -n "$line" ] && line="${line} "
  line="${line}${DIM}${model}${RESET}"
fi
[ -n "$guard_signal" ] && line="${line}${BOLD}${RED}${guard_signal}${RESET}"
[ -n "$approval_signal" ] && line="${line}${CYAN}${approval_signal}${RESET}"

printf "%b\n" "$line"
exit 0
