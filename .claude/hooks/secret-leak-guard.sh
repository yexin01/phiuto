#!/usr/bin/env bash
# PreToolUse hook (matcher: Write|Edit|MultiEdit|NotebookEdit): refuse to write
# content that contains what looks like a real credential.
#
# ── DIVISION OF LABOUR — do not delete either half as "redundant" ─────────────
# tools/guard/secretscan.sh + tools/guard/secret-patterns.txt run at COMMIT time,
# from .githooks/pre-commit and in CI. They see every ADDED LINE of the index or a
# commit range, whoever wrote it — an agent, the user, an editor, a merge.
#
# THIS hook runs BEFORE the content ever reaches the disk, on an agent tool call
# only. That is the whole point: a secret blocked here was never written, never
# read back, never in a diff, never in the reflog, and nothing has to be rotated.
# The commit-time scan cannot offer that, and this hook cannot see anything the
# agent did not write. Neither is a superset of the other.
#
# They are kept from contradicting each other by construction:
#   • the pattern set is READ FROM tools/guard/secret-patterns.txt at run time —
#     one source of truth, so a pattern added there is enforced in both places
#     (a small built-in set is used only if that file is unreadable);
#   • the same per-line pragma applies — a line carrying `guard:allow-secret` is
#     exempt here exactly as it is in secretscan.sh, so a value the commit scan
#     was told to accept is not blocked on the way in.
#
# Matched values are MASKED in the output: this text lands in agent transcripts.
#
# Exit 0 = allow. Exit 2 = block; stderr is shown to Claude as the deny reason.
#
# FAILS OPEN on unexpected error (a wedged Write/Edit hook blocks the edit that
# would repair it) but NOT on a missing jq: without jq the raw hook payload is
# scanned instead, which is noisier but never less protective.

set -u

trap 'echo "⚠️  secret-leak-guard.sh errored — allowing this write (fail open). Fix .claude/hooks/secret-leak-guard.sh; .githooks/pre-commit still scans at commit time." >&2; exit 0' ERR

PROJECT_ROOT="${CLAUDE_PROJECT_DIR:-$(pwd)}"
AUDIT_LOG_HOOK="$PROJECT_ROOT/.claude/hooks/audit-log.sh"
PATTERNS_FILE="$PROJECT_ROOT/tools/guard/secret-patterns.txt"
TAB="$(printf '\t')"

payload="$(cat)"

if command -v jq >/dev/null 2>&1; then
  tool_name="$(printf '%s' "$payload" | jq -r '.tool_name // empty')"
  file_path="$(printf '%s' "$payload" | jq -r '.tool_input.file_path // .tool_input.notebook_path // empty')"

  case "$tool_name" in
    Write|Edit|MultiEdit|NotebookEdit) ;;
    *) exit 0 ;;
  esac

  # Files ALLOWED to hold credential-shaped literals.
  #   .env*                  templates and samples, gitignored
  #   fixtures / snapshots   test material
  #   docs and *.md          prose legitimately shows example keys; secretscan.sh
  #                          still scans them at commit time, so this is a delay,
  #                          not a hole
  #   secret-patterns.txt    the pattern file matches itself by definition
  case "$file_path" in
    */.env*|*/.env.example|*/.env.sample) exit 0 ;;
    */fixtures/*|*/__fixtures__/*|*/tests/snapshots/*|*/__snapshots__/*) exit 0 ;;
    */docs/*|*.md) exit 0 ;;
    */tools/guard/secret-patterns.txt) exit 0 ;;
  esac

  # New content by tool shape: Write=.content, Edit=.new_string,
  # MultiEdit=.edits[].new_string, NotebookEdit=.new_source
  new_content="$(printf '%s' "$payload" | jq -r '
    .tool_input as $i
    | ( $i.content // $i.new_string // $i.new_source
        // (try ($i.edits | map(.new_string) | join("\n")) catch null) // "" )
  ')"
else
  # No jq: scan the raw payload rather than exiting non-zero over a missing tool.
  # Path-based exemptions cannot be resolved, so this is strictly more eager.
  echo "⚠️  secret-leak-guard.sh: jq not found — scanning the raw payload instead (path exemptions do not apply)." >&2
  file_path="(unresolved — jq missing)"
  tool_name="unknown"
  new_content="$payload"
fi

[ -n "$new_content" ] || exit 0

# Drop lines explicitly marked safe. `guard:allow-secret` is the SHARED pragma —
# tools/guard/secretscan.sh honours the same comment, so one annotation satisfies
# both layers. grep -vE exits 1 when it filters everything out; `|| true` keeps
# that from tripping the ERR trap.
candidates="$(printf '%s\n' "$new_content" \
  | grep -vE 'guard:allow-secret|#[[:space:]]*test-only|//[[:space:]]*test-only|//[[:space:]]*example|#[[:space:]]*fixture|//[[:space:]]*fixture|<your[-_].*[-_]here>|<REPLACE_ME>' || true)"
[ -n "$candidates" ] || exit 0

# ── pattern set ──────────────────────────────────────────────────────────────
NAMES=(); RES=()
if [ -r "$PATTERNS_FILE" ]; then
  while IFS="$TAB" read -r rule re || [ -n "${rule:-}" ]; do
    case "${rule:-}" in ''|'#'*) continue ;; esac
    [ -n "${re:-}" ] || continue
    NAMES[${#NAMES[@]}]="$rule"
    RES[${#RES[@]}]="$re"
  done < "$PATTERNS_FILE"
fi
if [ "${#RES[@]}" -eq 0 ]; then
  # Fallback only — the highest-signal subset, kept in sync by hand. If this is
  # ever in use, tools/guard/secret-patterns.txt is missing and CI is already red.
  NAMES=(aws-akid private-key-pem github-token anthropic-key openai-key google-api-key vercel-token stripe-live jwt npm-authtoken)
  RES=(
    '\b(AKIA|ASIA|ABIA|ACCA)[0-9A-Z]{16}\b'
    '-----BEGIN[ A-Z0-9]{0,20}PRIVATE KEY( BLOCK)?-----'
    '\b(gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{60,})\b'
    '\bsk-ant-[A-Za-z0-9_-]{24,}'
    '\bsk-(proj-|svcacct-)?[A-Za-z0-9_-]{32,}'
    '\bAIza[0-9A-Za-z_-]{35}\b'
    '\bvercel_[A-Za-z0-9]{24,}\b'
    '\b(sk|rk)_live_[A-Za-z0-9]{16,}\b'
    '\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}'
    '_authToken[[:space:]]*=[[:space:]]*[A-Za-z0-9._-]{16,}'
  )
fi

# One combined grep on the clean path (the overwhelmingly common case); the
# per-rule loop only runs once something has already matched.
# -e is load-bearing: private-key-pem starts with "-----", which grep would
# otherwise parse as options and silently never match.
combined="$(IFS='|'; printf '%s' "${RES[*]}")"
printf '%s\n' "$candidates" | grep -qE -e "$combined" || exit 0

rule=""; hit=""
i=0
while [ "$i" -lt "${#RES[@]}" ]; do
  hit="$(printf '%s\n' "$candidates" | grep -Eo -e "${RES[$i]}" 2>/dev/null | head -1 || true)"
  if [ -n "$hit" ]; then rule="${NAMES[$i]}"; break; fi
  i=$((i + 1))
done
[ -n "$rule" ] || exit 0   # combined matched but no single rule did — do not guess

masked="$(printf '%s' "${hit:0:4}")…(${#hit} chars)"

# Best-effort, and `|| true` is load-bearing: without it a non-zero audit-log exit
# is the last command of an && list, which trips the ERR trap and fails OPEN one
# line before the deliberate block.
if [ -x "$AUDIT_LOG_HOOK" ]; then
  "$AUDIT_LOG_HOOK" "secret-leak-blocked" "$file_path" "$rule" "secret" "$tool_name" >/dev/null 2>&1 || true
fi

cat >&2 <<EOF
🛑 secret-leak-guard — refusing to write $file_path
    rule: $rule   value: $masked   (masked: this text lands in the transcript)

Nothing has been written, so nothing needs rotating — keep it that way.

  1. Real credential → read it from the environment (process.env.X) and put the
     value in .env.local, which is gitignored.
  2. Documentation placeholder → write <your-key-here> or <REPLACE_ME>.
  3. Genuine false positive → append \`guard:allow-secret\` as a comment on that
     line. The same pragma is what tools/guard/secretscan.sh honours at commit
     time, so one annotation clears both layers.

Logged to .claude/.audit.log.
EOF
exit 2
