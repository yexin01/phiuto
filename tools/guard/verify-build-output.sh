#!/bin/sh
# tools/guard/verify-build-output.sh   [--write-baseline]
#
# Run from frontend/, AFTER `next build`. Fails if the JS/CSS/HTML about to be
# served to browsers gained a network destination it did not have before.
#
# Signal-to-noise is good because the surface is tiny: five hosts today, all
# framework strings plus the LinkedIn CTA, and none of them churn.
#
# LIMIT, stated so it does not create false confidence: it matches hostname
# LITERALS. A payload that builds its destination by concatenation, base64 or
# charCode arithmetic walks straight past it. The CSP is what handles those.
set -u

BASELINE="../tools/guard/build-output-hosts.txt"
MODE="${1:-check}"

ACTUAL="$(mktemp -t phiuto-hosts.XXXXXX)"
NEW="$(mktemp -t phiuto-new.XXXXXX)"
trap 'rm -f "$ACTUAL" "$NEW"' EXIT

[ -d ".next/static" ] || { echo "verify-build-output: .next/static missing - did next build run?"; exit 1; }

# .next/static is what browsers download; .next/server/**/*.html is what they
# are SERVED, including the 25 inline flight-data <script> blocks. Both matter.
# .next/server/*.js is deliberately excluded: it is full of framework doc URLs
# that drown the signal.
{
  find .next/static -type f \( -name '*.js' -o -name '*.css' \) -print0
  find .next/server -type f -name '*.html' -print0
} | xargs -0 grep -hoE '(https?://[a-zA-Z0-9]([a-zA-Z0-9.-]*[a-zA-Z0-9])?\.[a-zA-Z]{2,}|https?://[0-9]{1,3}(\.[0-9]{1,3}){3})' 2>/dev/null \
  | sed -E 's|https?://||' \
  | LC_ALL=C sort -u > "$ACTUAL"

if [ "$MODE" = "--write-baseline" ]; then
  mkdir -p ../tools/guard && cp "$ACTUAL" "$BASELINE"
  echo "verify-build-output: wrote $BASELINE"
  sed 's/^/  /' "$BASELINE"
  echo "READ this list, then commit it: git add tools/guard/build-output-hosts.txt"
  exit 0
fi

[ -f "$BASELINE" ] || { echo "verify-build-output: $BASELINE missing - run: sh ../tools/guard/verify-build-output.sh --write-baseline"; exit 1; }

LC_ALL=C comm -13 "$BASELINE" "$ACTUAL" > "$NEW"
if [ -s "$NEW" ]; then
  echo "verify-build-output: FAIL - the shipped output gained network destination(s):"
  sed 's/^/  + /' "$NEW"
  echo ""
  echo "A raw IP address here is an immediate stop-and-investigate."
  echo "If you made this change on purpose, re-baseline deliberately and READ the diff:"
  echo "  sh ../tools/guard/verify-build-output.sh --write-baseline"
  echo "  git diff -- tools/guard/build-output-hosts.txt"
  exit 1
fi

echo "verify-build-output: ok - $(wc -l < "$ACTUAL" | tr -d ' ') host(s), all in the baseline"
