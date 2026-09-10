#!/bin/sh
# tools/smoke/smoke.sh [ORIGIN]              default ORIGIN: http://localhost:3000
#
# The only check in this repo that looks at the site that is ACTUALLY SERVED.
# Everything else - typecheck, lint, `next build`, guard.sh, check-dead-css.mjs,
# verify-build-output.sh - reads the source tree, or the build output on the same
# machine that produced it. None of them can see a value that is decided by the
# BUILDER'S ENVIRONMENT and then baked into the response bytes.
#
# THE BUG IT EXISTS FOR (assertions 3 and 4). frontend/src/lib/site.ts:
#     siteUrl = NEXT_PUBLIC_SITE_URL
#            ?? (VERCEL_PROJECT_PRODUCTION_URL ? "https://" + that : "http://localhost:3000")
# frontend/src/app/sitemap.ts and frontend/src/app/robots.ts both PRERENDER that
# string into the shipped files. If neither env var is set on the builder - an
# unlinked project, a renamed variable, a build run outside the Vercel project -
# the deploy ships a sitemap.xml listing http://localhost:3000/ and a robots.txt
# pointing every crawler at a laptop. typecheck, lint and build are all GREEN,
# because "http://localhost:3000" is a perfectly good string, and the fallback is
# deliberate: it is what makes `npm run dev` work. Only an assertion against the
# served bytes can tell the two cases apart.
#
# Two bugs have already shipped green here - a sticky masthead with zero travel,
# and one unterminated /* in globals.css that silently ate four rules including
# the marquee animation, found only by grepping the compiled .next CSS. That is
# why "the build was green" is not accepted as evidence in this repo.
#
# WHAT IT DOES NOT COVER. A green run means assertions 1-6 below were each true
# for one request, from one network position, at one moment. Everything it
# still cannot see:
#   * It does not render. No JavaScript executes, no layout is computed, no font
#     loads. A page that returns 200 and paints nothing passes every assertion.
#   * It does not check content. Copy, prices, claims, the LinkedIn CTA target -
#     all unread beyond the host allowlist in assertion 5.
#   * It does not check a cached edge. curl gets whatever the CDN hands this
#     client; another region may hold a different, older artifact.
#   * Assertion 5 matches hostname LITERALS, exactly like its build-time twin
#     tools/guard/verify-build-output.sh. Concatenation, base64 or charCode
#     arithmetic walks straight past it. It is a tripwire for lazy payloads.
#   * Assertion 6 REPORTS and never fails. See its own comment.
#   * PASS ORIGIN AS THE CANONICAL DOMAIN, not a per-deployment URL. Assertions 3
#     and 4 compare the sitemap's declared host against the host you asked for,
#     and siteUrl is the PRODUCTION domain in every build - production and
#     preview alike. Point this at https://phiuto-abc123.vercel.app and it will
#     correctly report "sitemap does not contain phiuto-abc123.vercel.app" on a
#     perfectly healthy deploy. That is the assertion working, not a bug, and it
#     is why a preview deployment is the wrong thing to aim this at.
#   * Nothing runs this automatically. Wiring it to Vercel's deployment_status
#     needs a file under .github/workflows/, which is a HARD STOP path here - and
#     per docs/SUPPLY-CHAIN.md residual risk 1 this repo is private on a Free
#     plan, so CI cannot gate a deploy anyway. This is detection you run, or that
#     runs nowhere.
#
# When the backend of identity/12-14 exists it will add real health endpoints and
# this list of routes stops being the whole surface. It does not exist; there is
# nothing to poll today but the two pages.
#
# POSIX sh + curl + awk/grep/sed. No npm, no node, no dependency.

set -u

# ---------------------------------------------------------------- target ------
SELF_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)" || exit 1
REPO_ROOT="$(CDPATH= cd -- "$SELF_DIR/../.." && pwd)" || exit 1

TARGET="${1:-http://localhost:3000}"
case "$TARGET" in
  http://*|https://*) ;;
  -h|--help)
    echo "usage: sh tools/smoke/smoke.sh [ORIGIN]"
    echo "       sh tools/smoke/smoke.sh https://phiuto.com"
    echo "       sh tools/smoke/smoke.sh                 # http://localhost:3000"
    exit 0 ;;
  *) echo "smoke: ORIGIN must start with http:// or https:// - got '$TARGET'" >&2; exit 2 ;;
esac
TARGET="${TARGET%/}"                       # one canonical form; paths are appended

# authority = host[:port], host = no port. Pass an ORIGIN, not a deep link: a
# path here would be prepended to every route and nothing would be found.
TARGET_AUTH="${TARGET#*://}"; TARGET_AUTH="${TARGET_AUTH%%/*}"
TARGET_HOST="${TARGET_AUTH%%:*}"

# Is the target the developer's own machine? If it is, "the sitemap must not say
# localhost" is not a defect - it is the correct answer - so that one sub-check
# is reported as inapplicable instead of failing. This is the honest branch, and
# it is also the reason a localhost run proves nothing about the deploy.
LOCAL=0
case "$TARGET_HOST" in
  localhost|127.0.0.1|0.0.0.0|::1|\[::1\]|*.localhost) LOCAL=1 ;;
esac

TIMEOUT=15
WORK="$(mktemp -d -t phiuto-smoke.XXXXXX)" || exit 1
trap 'rm -rf "$WORK"' EXIT HUP INT TERM

FAILURES=0
PASSES=0
pass() { PASSES=$((PASSES + 1)); printf '[PASS] %-27s %s\n' "$1" "$2"; }
fail() { FAILURES=$((FAILURES + 1)); printf '[FAIL] %-27s %s\n' "$1" "$2"; }
info() { printf '[info] %-27s %s\n' "$1" "$2"; }
skip() { printf '[skip] %-27s %s\n' "$1" "$2"; }

# fetch <url> <body-file> <header-file>; sets CODE. Redirects are NOT followed:
# the point is to observe what this exact URL returns, so a 308 shows up as a
# 308 with its Location, rather than being silently resolved away.
CODE=000
fetch() {
  CODE="$(curl -sS -o "$2" -D "$3" -w '%{http_code}' --max-time "$TIMEOUT" "$1" 2>"$WORK/curl.err")"
  case "${CODE:-}" in ''|*[!0-9]*) CODE=000 ;; esac
}
# hdr <header-file> <name> -> value, or empty. HTTP/2 lowercases header names, so
# match case-insensitively; last occurrence wins.
hdr() {
  awk -v want="$2" '
    BEGIN { want = tolower(want) }
    { sub(/\r$/, ""); p = index($0, ":"); if (p == 0) next
      if (tolower(substr($0, 1, p - 1)) == want) { v = substr($0, p + 1); sub(/^[ \t]+/, "", v); last = v } }
    END { if (last != "") print last }
  ' "$1"
}

echo "phiuto post-deploy smoke - $TARGET"
[ "$LOCAL" = 1 ] && echo "  (local target: assertions 3 and 4 cannot prove anything here - see the summary)"
echo ""

# ------------------------------------------- 1. root answers at all -----------
# Poll up to 12 times, 5s apart, and succeed the instant a 2xx/3xx arrives.
# A fixed `sleep 10` is wrong in both directions: too short and it fails a deploy
# that was merely slow to warm; too long and it sits idle after the site was
# already healthy at second one. Shape lifted from scopes-app's deploy-smoke
# workflow, which had exactly this bug before it was a loop.
ATTEMPT=0
ROOT_OK=0
while [ "$ATTEMPT" -lt 12 ]; do
  ATTEMPT=$((ATTEMPT + 1))
  fetch "$TARGET/" "$WORK/root.html" "$WORK/root.head"
  if [ "$CODE" -ge 200 ] && [ "$CODE" -lt 400 ]; then ROOT_OK=1; break; fi
  [ "$ATTEMPT" -lt 12 ] && sleep 5
done

if [ "$ROOT_OK" = 1 ]; then
  pass "1 root reachable" "HTTP $CODE on attempt $ATTEMPT of 12"
else
  fail "1 root reachable" "HTTP $CODE after 12 attempts, 5s apart, ${TIMEOUT}s connect+read budget each (last curl error: $(tr -d '\n' < "$WORK/curl.err" | cut -c1-120))"
  # Every remaining assertion reads a response. With no response there is nothing
  # to read, and five derived FAILs would say the same thing five times while
  # burying the one that matters. Name what was skipped and stop.
  skip "2 routes"          "root never answered"
  skip "3 sitemap.xml"     "root never answered"
  skip "4 robots.txt"      "root never answered"
  skip "5 external hosts"  "root never answered"
  skip "6 headers"         "root never answered"
  echo ""
  echo "1 assertion, 1 failed. The origin is unreachable - nothing else was observable."
  exit 1
fi

# --------------------------------------------- 2. both pages exist ------------
# The route list is DERIVED from frontend/src/lib/site.ts, so adding a third
# route to `routes` extends this check without anyone remembering to. The site
# is two pages by decision (docs/adr/0002-two-page-site-linkedin-only-cta.md;
# NOT .claude/, which is gitignored in full and absent from a fresh clone);
# that rule is enforced by review, not here - this only asserts every route
# site.ts declares is live.
# If the shape of that object ever changes, the sed below yields nothing and we
# fall back to the two known routes loudly rather than silently checking none.
SITE_TS="$REPO_ROOT/frontend/src/lib/site.ts"
ROUTES=""
if [ -f "$SITE_TS" ]; then
  ROUTES="$(sed -n '/^export const routes = {/,/^}/p' "$SITE_TS" \
            | sed -n 's/^[[:space:]]*[A-Za-z_][A-Za-z0-9_]*:[[:space:]]*"\(\/[^"]*\)".*/\1/p')"
fi
if [ -z "$ROUTES" ]; then
  ROUTES="$(printf '/\n/product\n')"
  info "2 route source" "could not parse routes from site.ts - using the two known routes"
else
  info "2 route source" "frontend/src/lib/site.ts declares: $(printf '%s' "$ROUTES" | tr '\n' ' ')"
fi

for path in $ROUTES; do
  case "$path" in "/") url="$TARGET/" ;; *) url="$TARGET$path" ;; esac
  fetch "$url" "$WORK/body" "$WORK/head"
  if [ "$CODE" = 200 ]; then
    pass "2 GET $path" "HTTP 200, $(wc -c < "$WORK/body" | tr -d ' ') bytes"
  elif [ "$CODE" -ge 300 ] && [ "$CODE" -lt 400 ]; then
    fail "2 GET $path" "HTTP $CODE -> $(hdr "$WORK/head" Location) (redirects are not followed; re-run against the canonical origin)"
  else
    fail "2 GET $path" "HTTP $CODE, expected 200"
  fi
done
# Assertions 5 and 6 read $WORK/root.{html,head} - the copy the POLL saved, not
# anything this loop wrote. That is deliberate: it is the same response whose
# status assertion 1 reported, so all three assertions describe one request
# rather than three that could have hit different edge nodes.

# ------------------------------------------------- 3. sitemap.xml -------------
# THIS IS THE WHOLE REASON THE FILE EXISTS. frontend/src/lib/site.ts computes
# siteUrl from the build environment; frontend/src/app/sitemap.ts bakes it into
# prerendered XML. A build with neither NEXT_PUBLIC_SITE_URL nor
# VERCEL_PROJECT_PRODUCTION_URL ships "http://localhost:3000/" as the canonical
# URL of every page, and no local check can tell - the string is valid, the build
# is green, the file is well-formed XML. Four independent sub-checks so a
# well-formed sitemap listing the wrong origin cannot pass on the strength of
# being well-formed.
fetch "$TARGET/sitemap.xml" "$WORK/sitemap" "$WORK/sitemap.head"
if [ "$CODE" = 200 ]; then
  pass "3 sitemap.xml status" "HTTP 200"
else
  fail "3 sitemap.xml status" "HTTP $CODE, expected 200"
fi
SM_BYTES="$(wc -c < "$WORK/sitemap" | tr -d ' ')"
if [ "$SM_BYTES" -gt 0 ] && grep -q '<urlset' "$WORK/sitemap"; then
  pass "3 sitemap.xml body" "$SM_BYTES bytes, $(grep -o '<loc>' "$WORK/sitemap" | wc -l | tr -d ' ') <loc> entries"
else
  fail "3 sitemap.xml body" "$SM_BYTES bytes, no <urlset> - not a sitemap"
fi
if grep -Fq "$TARGET_AUTH" "$WORK/sitemap"; then
  pass "3 sitemap host" "contains $TARGET_AUTH"
else
  fail "3 sitemap host" "does NOT contain $TARGET_AUTH; found: $(grep -oE '<loc>[^<]*' "$WORK/sitemap" | sed 's|<loc>||' | tr '\n' ' ' | cut -c1-160)"
fi
if [ "$LOCAL" = 1 ]; then
  skip "3 sitemap not-localhost" "target IS local, so a localhost <loc> is correct here. Run against the deployed origin to make this mean something."
elif grep -qiE 'localhost|127\.0\.0\.1' "$WORK/sitemap"; then
  fail "3 sitemap not-localhost" "SHIPPED SITEMAP POINTS AT A DEV MACHINE: $(grep -oiE '(https?://)?(localhost|127\.0\.0\.1)(:[0-9]+)?' "$WORK/sitemap" | sort -u | tr '\n' ' ')  -> the builder had neither NEXT_PUBLIC_SITE_URL nor VERCEL_PROJECT_PRODUCTION_URL set"
else
  pass "3 sitemap not-localhost" "no localhost / 127.0.0.1 anywhere in the served XML"
fi

# -------------------------------------------------- 4. robots.txt -------------
# Same defect, different file: frontend/src/app/robots.ts emits
# "Sitemap: ${siteUrl}/sitemap.xml". Wrong here and crawlers are handed a URL
# they cannot fetch, which is a silent de-indexing rather than a visible error.
fetch "$TARGET/robots.txt" "$WORK/robots" "$WORK/robots.head"
if [ "$CODE" = 200 ]; then
  pass "4 robots.txt status" "HTTP 200"
else
  fail "4 robots.txt status" "HTTP $CODE, expected 200"
fi
SITEMAP_LINE="$(grep -i '^[[:space:]]*Sitemap:' "$WORK/robots" | head -1 | tr -d '\r')"
if [ -z "$SITEMAP_LINE" ]; then
  fail "4 robots sitemap line" "no 'Sitemap:' line in robots.txt"
elif [ "$LOCAL" = 1 ]; then
  skip "4 robots sitemap line" "$SITEMAP_LINE (target IS local - correct here, proves nothing about the deploy)"
elif printf '%s' "$SITEMAP_LINE" | grep -qiE 'localhost|127\.0\.0\.1'; then
  fail "4 robots sitemap line" "POINTS AT A DEV MACHINE: $SITEMAP_LINE"
elif printf '%s' "$SITEMAP_LINE" | grep -Fq "$TARGET_AUTH"; then
  pass "4 robots sitemap line" "$SITEMAP_LINE"
else
  fail "4 robots sitemap line" "does not name $TARGET_AUTH: $SITEMAP_LINE"
fi

# ---------------------------------------- 5. external hosts in the HTML -------
# The runtime twin of tools/guard/verify-build-output.sh, which reads .next on
# the machine that built it and therefore cannot see anything injected after the
# build - an edge middleware, a platform-injected toolbar script, a poisoned CDN
# response, a hand-edited deployment. Same allowlist file, deliberately: two
# copies of a host list drift, and a drifted allowlist is worse than none. The
# extraction regex below is, as of 2026-09-10, character-for-character the one in
# verify-build-output.sh, so the two agree today about what a host is. It is a
# COPY, not a shared definition: nothing in this repo fails if the two drift
# apart, so re-diff them by hand whenever either one is touched.
#
# TWO LIMITS, stated so this creates no false confidence:
#   (a) hostname LITERALS only. Concatenation, base64 or charCode arithmetic
#       defeats it, and a CSP is what would actually handle those - see
#       assertion 6. It is a tripwire, not a sandbox.
#   (b) it reads ONE document: the root HTML. Not the JS chunks that HTML loads,
#       not /product. The build-time twin reads every .next/static/*.{js,css}
#       plus every prerendered route, so it covers strictly MORE surface than
#       this does - expect this line to name fewer hosts than the baseline holds,
#       and do not read that as a shrinking attack surface.
#   (c) build-output-hosts.txt is NOT covered by tools/guard/SHA256SUMS -
#       verified 2026-09-10 and written up as residual risk 15 in
#       docs/SUPPLY-CHAIN.md, which owns the detail and the file list. No count
#       is repeated here: this comment must not be the copy that goes stale the
#       day the manifest is fixed. Every guard SCRIPT is hash-protected; the
#       POLICY DATA the scripts read is not. So appending one
#       host to that file silences the build-time check AND this one, with green
#       CI on both. Reusing the file is still right - two host lists would drift -
#       but this assertion is exactly as trustworthy as that file's git history.
HOSTS_ALLOW="$REPO_ROOT/tools/guard/build-output-hosts.txt"
HOST_RE='(https?://[a-zA-Z0-9]([a-zA-Z0-9.-]*[a-zA-Z0-9])?\.[a-zA-Z]{2,}|https?://[0-9]{1,3}(\.[0-9]{1,3}){3})'
if [ ! -f "$HOSTS_ALLOW" ]; then
  fail "5 external hosts" "allowlist missing: tools/guard/build-output-hosts.txt (that file IS the shared baseline; without it there is nothing to compare against)"
else
  { cat "$HOSTS_ALLOW"; printf '%s\n%s\n' "$TARGET_HOST" "$TARGET_AUTH"; } \
    | sed '/^[[:space:]]*$/d' | LC_ALL=C sort -u > "$WORK/allowed"
  grep -hoE "$HOST_RE" "$WORK/root.html" 2>/dev/null \
    | sed -E 's|https?://||' | LC_ALL=C sort -u > "$WORK/seen"
  LC_ALL=C comm -13 "$WORK/allowed" "$WORK/seen" > "$WORK/unexpected"
  SEEN_N="$(wc -l < "$WORK/seen" | tr -d ' ')"
  if [ -s "$WORK/unexpected" ]; then
    fail "5 external hosts" "$SEEN_N host literal(s) in the served HTML, NOT in tools/guard/build-output-hosts.txt: $(tr '\n' ' ' < "$WORK/unexpected")"
    info "5 external hosts" "a raw IP address here is an immediate stop-and-investigate. A platform toolbar host on a preview deploy is a real difference from the build output - read it, do not silence it."
  else
    pass "5 external hosts" "$SEEN_N host literal(s), all in the baseline: $(tr '\n' ' ' < "$WORK/seen")"
  fi
fi

# ----------------------------------------- 6. security headers, OBSERVED ------
# REPORTED, NEVER ENFORCED. docs/SUPPLY-CHAIN.md residual risk 10 records that
# NO Content-Security-Policy is deployed. frontend/next.config.ts carries the
# decision; do not carry its stated CAUSE over here, because reading the code
# contradicts it - RevealController.tsx is an ordinary "use client" component
# that ships as an external chunk, and layout.tsx has no inline <script> at all.
# The served HTML does carry inline scripts, but they are Next's RSC flight
# payload (self.__next_f.push), a property of App Router prerendering rather
# than of the reveal. The conclusion is unchanged and is the one
# docs/SUPPLY-CHAIN.md states: a real CSP needs per-request nonces, which makes
# every page dynamic and gives up static prerendering.
# Failing the run over a header the repo has consciously decided
# not to send would train everyone to ignore this script. So it prints the true
# state and moves on; the value of these lines is that a header SILENTLY
# DISAPPEARING from next.config.ts becomes visible.
# And a CSP here would be partial anyway: static prerendering forces
# script-src 'unsafe-inline', and top-level navigation, WebRTC and window.open
# are not covered by any CSP directive.
for h in Content-Security-Policy Strict-Transport-Security X-Content-Type-Options Referrer-Policy; do
  v="$(hdr "$WORK/root.head" "$h")"
  info "6 $h" "${v:-(absent)}"
done
case "$TARGET" in
  http://*) info "6 note" "plain http: any Strict-Transport-Security above is sent but ignored by browsers" ;;
esac

# ------------------------------------------------------------- summary --------
echo ""
echo "$((PASSES + FAILURES)) check(s): $PASSES passed, $FAILURES failed"
if [ "$LOCAL" = 1 ]; then
  echo ""
  echo "This was a LOCALHOST run. It proves the assertions work; it cannot prove"
  echo "anything about a deploy. The defect this file exists for is invisible from"
  echo "here by construction - locally, localhost IS the right answer. Run:"
  echo "    sh tools/smoke/smoke.sh https://<the-deployed-origin>"
fi
[ "$FAILURES" -eq 0 ] || exit 1
