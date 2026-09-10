#!/usr/bin/env bash
# PostToolUse hook (matcher: Write|Edit|MultiEdit): keep tools/guard/SHA256SUMS in
# step with the guard files it covers, in the same turn that changed one.
#
# THE PROBLEM IT CLOSES
# .github/workflows/ci.yml and audit.yml both verify the guard with
#     shasum -a 256 -c tools/guard/SHA256SUMS      (run from the repo root)
# under the step name "The guard has not been tampered with". Edit anything the
# manifest lists without regenerating it and that step goes red — minutes later,
# in a log nobody is watching, several turns after the edit that caused it. That
# slow loop is exactly what burns an agent's turns.
#
# WHY IT REGENERATES INSTEAD OF ONLY WARNING — the honest argument.
# Auto-regeneration does mean a malicious edit blesses itself. That costs nothing
# real here, because:
#   • The manifest never authorised anything. docs/SUPPLY-CHAIN.md, residual risk
#     #2, says it outright: "a commit that updates the guard and the manifest
#     together passes." Its job is catching a SILENT single-file edit; an edit an
#     agent just made, in an open session, is the opposite of silent.
#   • The edit already cleared hard-stop-guard.sh, which holds the guard tooling
#     as a HARD STOP category requiring explicit user approval first.
#   • git add / commit are ASK-gated and the human reads the diff. A regenerated
#     SHA256SUMS line IN that diff is louder than a stale manifest, which only
#     turns CI red without saying why.
#   • Nothing is blessed blindly: the rebuilt manifest is verified BEFORE it
#     replaces the old one, and the file list is read out of the EXISTING
#     manifest — so this can never enrol a new file into the guard's blessed set,
#     only refresh hashes for paths that were already there.
# What it buys is the feedback loop closed inside the turn that opened it.
#
# SCOPE — silent no-op unless the edited path is one the manifest already lists.
# That is the 11 tools/guard/* entries plus the 3 .githooks/* entries, and
# deliberately NOT tools/guard/{cooldown-ack.txt,build-output-hosts.txt,
# verify-installed-tree.js}, which the manifest does not cover. Editing those is
# not a staleness event, so this hook stays quiet about them.
#
# Exit 0 = nothing to do, or done and reported. Exit 2 ONLY when the manifest is
# stale and could NOT be rebuilt — the one case where the agent must act itself.
# Every other failure path exits 0: a PostToolUse hook that errors must not wedge
# the session, and CI is still there as the backstop.

set -u

trap 'echo "⚠️  guard-integrity.sh errored — skipping. Check tools/guard/SHA256SUMS by hand: shasum -a 256 -c tools/guard/SHA256SUMS" >&2; exit 0' ERR

command -v jq >/dev/null 2>&1 || exit 0

payload="$(cat)"
tool_name="$(printf '%s' "$payload" | jq -r '.tool_name // empty')"
file_path="$(printf '%s' "$payload" | jq -r '.tool_input.file_path // empty')"

case "$tool_name" in
  Write|Edit|MultiEdit) ;;
  *) exit 0 ;;
esac
[ -n "$file_path" ] || exit 0

PROJECT_ROOT="${CLAUDE_PROJECT_DIR:-$(pwd)}"
cd "$PROJECT_ROOT" 2>/dev/null || exit 0

MANIFEST="tools/guard/SHA256SUMS"
[ -f "$MANIFEST" ] || exit 0

# Repo-relative path (Claude passes absolute; tolerate relative too).
rel="${file_path#"$PROJECT_ROOT"/}"
case "$rel" in /*) exit 0 ;; esac   # outside the project — not ours

# The manifest is the scope: "hash<2 spaces>path", repo-relative, order matters.
FILES=(); listed=0
while IFS= read -r line || [ -n "${line:-}" ]; do
  p="${line#*  }"
  [ -n "$p" ] && [ "$p" != "$line" ] || continue
  FILES[${#FILES[@]}]="$p"
  [ "$p" = "$rel" ] && listed=1
done < "$MANIFEST"

[ "$listed" = 1 ] || exit 0
[ "${#FILES[@]}" -gt 0 ] || exit 0

# Same tool CI uses, in the same working directory, so the format is identical
# byte for byte. sha256sum is the Linux fallback; its output format matches.
if command -v shasum >/dev/null 2>&1; then
  HASH=(shasum -a 256)
elif command -v sha256sum >/dev/null 2>&1; then
  HASH=(sha256sum)
else
  echo "⚠️  guard-integrity: neither shasum nor sha256sum found — tools/guard/SHA256SUMS may now be stale." >&2
  exit 0
fi

# Already consistent (an edit that did not change the bytes, or a revert)? Done.
if "${HASH[@]}" -c "$MANIFEST" >/dev/null 2>&1; then exit 0; fi

# A listed file that no longer exists cannot be hashed — the agent must decide
# whether to restore it or drop its manifest line. This is the exit-2 case.
missing=""
for f in "${FILES[@]}"; do
  [ -f "$f" ] || { missing="$f"; break; }
done
if [ -n "$missing" ]; then
  cat >&2 <<EOF
🛑 guard-integrity: tools/guard/SHA256SUMS lists a file that no longer exists: $missing

CI's "The guard has not been tampered with" step will fail. Restore the file, or
remove its line from the manifest and regenerate it — see docs/SUPPLY-CHAIN.md and
the \`pipeline-supply-chain-guard\` skill.
EOF
  exit 2
fi

tmp="${TMPDIR:-/tmp}/guard-sha256sums.$$"
# Clean up only — an EXIT trap that called `exit 0` would swallow the exit-2 paths below.
trap 'rm -f "$tmp" 2>/dev/null || true' EXIT

if ! "${HASH[@]}" "${FILES[@]}" > "$tmp" 2>/dev/null; then
  echo "🛑 guard-integrity: could not rebuild the manifest. Run it yourself from the repo root:" >&2
  echo "   ${HASH[*]} \$(awk '{print \$2}' $MANIFEST) > $MANIFEST" >&2
  exit 2
fi

# Verify the REBUILD before trusting it — a truncated or wrong-format manifest is
# worse than a stale one, because it looks green locally and fails in CI.
if ! "${HASH[@]}" -c "$tmp" >/dev/null 2>&1; then
  echo "🛑 guard-integrity: the rebuilt manifest did not verify — leaving tools/guard/SHA256SUMS untouched." >&2
  echo "   Regenerate by hand (repo root) and check the output: shasum -a 256 -c $MANIFEST" >&2
  exit 2
fi

changed="$( (diff "$MANIFEST" "$tmp" 2>/dev/null || true) | grep '^> ' | sed 's/^> //' | awk '{print $2}' | tr '\n' ' ' || true)"
cat "$tmp" > "$MANIFEST"

printf '🔐 guard-integrity: regenerated %s after the edit to %s\n' "$MANIFEST" "$rel" >&2
[ -n "$changed" ] && printf '   entries refreshed: %s\n' "$changed" >&2
printf '   Verified with: %s -c %s. Stage it in the SAME commit as the guard change.\n' "${HASH[*]}" "$MANIFEST" >&2
exit 0
