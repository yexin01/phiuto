#!/bin/bash
# tools/guard/secretscan.sh - stage 1 of the secret scan.
#
#   secretscan.sh <staged|range|tracked> <nul-separated-file-list> [oldref] [newref]
#   secretscan.sh patch <patchfile> <label>
#
# Extracts ADDED lines only (with real destination line numbers from the -U0
# hunk headers), applies the regex set, and hands survivors to triage.js.
set -u

GD="$(cd "$(dirname "$0")" && pwd)"
PAT="$GD/secret-patterns.txt"
TRI="$GD/triage.js"
MODE="$1"

TMP="$(mktemp -d "${TMPDIR:-/tmp}/secscan.XXXXXX")" || exit 1
trap 'rm -rf "$TMP"' EXIT
CAND="$TMP/cand"
: > "$CAND"
TABC="$(printf '\t')"

# stdin = "lineno<TAB>content"; $1 = path label
run_patterns() {
  # An inline `guard:allow-secret` comment on the line is the per-line pragma.
  grep -v 'guard:allow-secret' > "$TMP/src" || true
  [ -s "$TMP/src" ] || return 0
  while IFS="$TABC" read -r rule re; do
    case "${rule:-}" in ''|'#'*) continue ;; esac     # <- skip comments AND blanks
    [ -n "${re:-}" ] || continue                       # <- never run an empty regex
    grep -E -e "$re" "$TMP/src" 2>/dev/null \
      | awk -F"$TABC" -v r="$rule" -v p="$1" \
          '{ln=$1; $1=""; sub(/^\t/,""); print r"\t"p"\t"ln"\t"$0}' >> "$CAND"
  done < "$PAT"
}

patch_to_numbered_lines() {
  awk '/^\+\+\+/{next} /^@@/{split($3,h,","); ln=substr(h[1],2)+0; next}
       /^\+/{print ln"\t"substr($0,2); ln++}'
}

if [ "$MODE" = patch ]; then
  PATCHFILE="$2"; LABEL="${3:-patch}"
  # Per-commit patch: keep the real file path from each +++ header.
  awk -v lbl="$LABEL" '
    /^\+\+\+ /{ p=$2; sub(/^b\//,"",p); next }
    /^@@/{ split($3,h,","); ln=substr(h[1],2)+0; next }
    /^\+/{ print p "\t" ln "\t" substr($0,2); ln++ }
  ' "$PATCHFILE" > "$TMP/flat" || true
  [ -s "$TMP/flat" ] || exit 0
  while IFS="$TABC" read -r p ln content; do
    printf '%s\t%s\n' "$ln" "$content"
  done < "$TMP/flat" > "$TMP/numbered"
  # Report with commit label + path so a hit is actionable.
  cut -f1 "$TMP/flat" | sort -u > "$TMP/paths"
  while IFS= read -r p; do
    awk -F"$TABC" -v want="$p" '$1==want{print $2"\t"$3}' "$TMP/flat" \
      | run_patterns "${LABEL:0:12}:$p"
  done < "$TMP/paths"
else
  LISTZ="$2"; OLDREF="${3:-}"; NEWREF="${4:-}"
  while IFS= read -r -d '' -u 3 f; do
    [ -n "$f" ] || continue
    # a tracked file deleted from the work tree has nothing to scan
    [ "$MODE" != tracked ] || [ -f "$f" ] || continue
    case "$MODE" in
      staged)  git diff --cached -U0 --diff-filter=ACMR -- "$f" 2>/dev/null ;;
      range)   git diff -U0 --diff-filter=ACMR "$OLDREF" "$NEWREF" -- "$f" 2>/dev/null ;;
      tracked) awk '{print "@@ -0,0 +"NR" @@\n+"$0}' < "$f" 2>/dev/null ;;
    esac > "$TMP/d"
    grep -q 'Binary files' "$TMP/d" 2>/dev/null && continue
    patch_to_numbered_lines < "$TMP/d" > "$TMP/n"
    [ -s "$TMP/n" ] || continue
    run_patterns "$f" < "$TMP/n"
  done 3< "$LISTZ"
fi

[ -s "$CAND" ] || exit 0

if sort -u "$CAND" | node "$TRI"; then
  exit 0
fi

cat >&2 <<'MSG'

  Values above are MASKED on purpose - this output lands in CI logs and agent transcripts.

  Real secret?  Unstage it, put the value in .env.local (gitignored), and ROTATE the
                credential. It is already in your shell history and possibly your reflog.
  False alarm?  Append  guard:allow-secret  as a comment on that line, or add the exact
                path to tools/guard/allowlist.txt.
MSG
exit 1
