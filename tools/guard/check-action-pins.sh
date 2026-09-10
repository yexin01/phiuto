#!/bin/bash
# tools/guard/check-action-pins.sh
# Every `uses:` in every workflow AND every composite action must name a full
# 40-character commit SHA plus its "# vX" version comment (Dependabot parses
# that comment; without it the pin silently stops being maintained).
#
# Network-free on purpose: it asserts FORM only, so nobody else's release can
# turn this red. Freshness is Dependabot's job.
set -u
bad=0

PINS="$(mktemp "${TMPDIR:-/tmp}/pins.XXXXXX")" || exit 1
trap 'rm -f "$PINS"' EXIT

# Iterate the globs directly. Do NOT accumulate into a string and re-split it:
# a filename containing a space or a glob character would split into paths that
# do not exist, every grep below would silently fail, and this script would
# report OK while leaving that workflow entirely unchecked.
seen=0
shopt -s nullglob
for f in .github/workflows/*.yml .github/workflows/*.yaml \
         .github/actions/*/action.yml .github/actions/*/action.yaml; do
  [ -e "$f" ] || continue
  seen=$((seen + 1))
  # strip comment-only lines first: a commented-out "uses:" is not a pin.
  grep -n 'uses:' "$f" | grep -v ':[[:space:]]*#' > "$PINS" 2>/dev/null || true
  while IFS= read -r hit; do
    ref="$(printf '%s' "$hit" | sed -n 's/.*uses:[[:space:]]*\([^[:space:]]*\).*/\1/p')"
    case "$ref" in ./*|docker://*|"") continue ;; esac
    sha="${ref#*@}"
    if ! printf '%s' "$sha" | grep -Eq '^[0-9a-f]{40}$'; then
      echo "FAIL $f:$hit" >&2
      echo "     '$ref' is not pinned to a full commit SHA." >&2
      echo "     Resolve with: git ls-remote https://github.com/${ref%@*} 'refs/tags/<tag>^{}' refs/tags/<tag> | awk 'END{print \$1}'" >&2
      echo "     (awk END, not NR==1: for an ANNOTATED tag, NR==1 is the tag object, which Actions rejects.)" >&2
      bad=1
    elif ! printf '%s' "$hit" | grep -Eq '#[[:space:]]*v'; then
      echo "FAIL $f:$hit" >&2
      echo "     pinned, but missing the '# vX.Y.Z' comment Dependabot needs." >&2
      bad=1
    fi
  done < "$PINS"

  # A node_modules cache restores extracted, executable files with NO
  # verification and is normally paired with skipping npm ci on a hit. One
  # poisoned default-branch run then poisons every later build. Caching npm's
  # tarball store is fine; caching node_modules never is.
  if grep -q 'actions/cache' "$f" && grep -q 'node_modules' "$f"; then
    echo "FAIL $f: a node_modules cache is forbidden. Use setup-node's 'cache: npm' or no cache." >&2
    bad=1
  fi

  # A workflow that grants itself write, or runs on pull_request_target, is a
  # different security posture and must be a deliberate, visible decision.
  if grep -Eq '^[[:space:]]*permissions:[[:space:]]*write-all' "$f"; then
    echo "FAIL $f: permissions: write-all" >&2; bad=1
  fi
  if grep -Eq '^[[:space:]]*pull_request_target:' "$f"; then
    echo "FAIL $f: pull_request_target runs untrusted code with a writable token." >&2; bad=1
  fi
done

[ "$seen" -gt 0 ] || { echo "OK: no workflow files."; exit 0; }
[ "$bad" -eq 0 ] || exit 1
echo "OK: every action is pinned to a commit SHA with a version comment."
