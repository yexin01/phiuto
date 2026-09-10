#!/usr/bin/env bash
# PostToolUse hook (matcher: Write|Edit|MultiEdit): balance /* against */ in
# frontend/src/app/globals.css, in the same turn that edited it.
#
# THE PROBLEM IT CLOSES
# This repo has no test suite, so "a green `next build`" IS the gate. For one
# class of defect that gate is blind, and this is it: an unterminated /* in
# globals.css swallows every rule up to the NEXT */ — and the stylesheet is
# still valid CSS, so `next build` compiles green and says nothing. It has
# already happened here once: a single unterminated comment ate four rules
# including the marquee animation, and the only way it was ever found was by
# grepping the COMPILED .next/static/css/*.css for rules that should have been
# there. Nothing in typecheck, lint or build can see it. So the feedback has to
# arrive at the moment of the edit, from something that is not the build.
#
# WHY IT WARNS AND NEVER BLOCKS
# A lone /* is a normal intermediate state: you type the opener, then the body,
# then the closer. A PreToolUse-style block would fire on the author's own
# keystrokes and fight them mid-sentence — the hook would be wrong more often
# than the code. Exit is therefore ALWAYS 0. The message is the whole product:
# the author decides whether it is a half-written comment or a swallowed rule.
# (Same reason every failure path below exits 0 too — a PostToolUse hook that
# errors must not wedge the session.)
#
# WHY THE BALANCED CASE STILL SPEAKS
# One line, only ever on globals.css, which is edited rarely. A hook that is
# silent when it passes is indistinguishable from a hook that is not wired —
# and this one shipped unwired once already (absent from settings.json's
# PostToolUse block, so it never fired). The confirmation is the wiring's only
# receipt. Every OTHER path stays silent; see SCOPE.
#
# SCOPE — silent no-op for every path but frontend/src/app/globals.css. It is
# the site's only stylesheet (no Tailwind, no CSS modules), so one path is the
# whole surface. Counting is deliberately the same naive open-vs-close count
# that /checks runs on the full-run path, so the hook and the command can never
# disagree about what "balanced" means. The count is deliberately NOT pinned here: it moves
# with every comment added to globals.css, and a number in a comment that nobody updates is
# the same silent-drift defect this hook exists to catch. The script prints the live count.

set -u

trap 'echo "⚠️  site-sanity.sh errored — skipping. Check by hand: grep -c \"/\\*\" frontend/src/app/globals.css" >&2; exit 0' ERR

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

CSS="frontend/src/app/globals.css"

# Repo-relative path (Claude passes absolute; tolerate relative too).
rel="${file_path#"$PROJECT_ROOT"/}"
case "$rel" in /*) exit 0 ;; esac   # outside the project — not ours

[ "$rel" = "$CSS" ] || exit 0
[ -f "$CSS" ] || exit 0

# One pass, two counters. gsub returns the number of substitutions; replacing
# each match with "&" leaves the line byte-identical, so this only counts.
counts="$(awk '{o+=gsub(/\/\*/,"&"); c+=gsub(/\*\//,"&")} END{print o+0, c+0}' "$CSS" 2>/dev/null || true)"
open="${counts%% *}"
close="${counts##* }"

# awk unavailable, or output not two numbers — say nothing rather than cry wolf.
case "$open$close" in ''|*[!0-9]*) exit 0 ;; esac

if [ "$open" = "$close" ]; then
  echo "✅ site-sanity: $CSS balanced — $open '/*' vs $close '*/'." >&2
  exit 0
fi

# Unbalanced. Point at the last delimiter of the surplus kind — for the common
# case (one missing closer) that IS the line that opened the swallowing comment.
if [ "$open" -gt "$close" ]; then
  hint="$(grep -n '/\*' "$CSS" 2>/dev/null | tail -1 || true)"
  cat >&2 <<EOF
⚠️  site-sanity: $CSS has $open '/*' but $close '*/' — $((open - close)) comment(s) left open.

If you are mid-edit this is fine, ignore it. If you are not: everything from the
last '/*' to the next '*/' is now commented out, and \`next build\` will STILL
compile green — this is the one defect class the build gate cannot see.
Last '/*' at ${hint:-<line unknown>}
EOF
else
  hint="$(grep -n '\*/' "$CSS" 2>/dev/null | tail -1 || true)"
  cat >&2 <<EOF
⚠️  site-sanity: $CSS has $open '/*' but $close '*/' — $((close - open)) stray closer(s).

A '*/' with no opener is a CSS parse error at that point; the build may survive it
by dropping the rest of the block. Last '*/' at ${hint:-<line unknown>}
EOF
fi

exit 0
