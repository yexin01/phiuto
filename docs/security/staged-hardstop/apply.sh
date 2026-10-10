#!/bin/bash
# Run BY A PERSON, from anywhere inside the repository:   bash docs/security/staged-hardstop/apply.sh
#
# Applies the staged supply-chain changes the founder approved on 2026-09-29
# (docs/security/PROPOSALS-hard-stop.md #1 Python advisory feed, #2 backend suite in CI, #3 guard hardening) and the
# two items added 2026-10-06 (the unquoted KEY=value secret rule; the patch lane: npm security updates in
# dependabot.yml, tools/guard/patchage.mjs + patch-ack.txt and their audit.yml step).
# Claude Code cannot write these paths without an approval flag it is not allowed to create for itself,
# so a person runs this. It never commits, stages, deletes or pushes anything.
set -eu
cd "$(git rev-parse --show-toplevel)"
S=docs/security/staged-hardstop
[ -f "$S/BASE.sha256" ] || { echo "apply: $S/BASE.sha256 is missing"; exit 1; }

echo "1/5 drift check: the files about to be replaced are the ones these changes were made from"
if ! shasum -a 256 -c "$S/BASE.sha256" --quiet; then
  echo "apply: a target file changed since staging. Nothing was touched. Ask for a re-stage instead of overwriting."
  exit 1
fi

echo "2/5 copying (existing files keep their mode)"
for f in tools/guard/guard.sh tools/guard/allowlist.txt tools/guard/secret-patterns.txt tools/guard/uvlockscan.mjs \
         .github/workflows/ci.yml .github/workflows/audit.yml .github/dependabot.yml; do
  cat "$S/$f" > "$f"
done
for f in tools/guard/pyadvisories.mjs tools/guard/advisory-ack.txt tools/guard/patchage.mjs tools/guard/patch-ack.txt; do
  cp "$S/$f" "$f"
done

echo "3/5 regenerating the guard's integrity manifest (existing entries in order, plus the four new files and the four that were never hashed)"
{ awk '{print $2}' tools/guard/SHA256SUMS; echo tools/guard/pyadvisories.mjs; echo tools/guard/advisory-ack.txt; echo tools/guard/patchage.mjs; echo tools/guard/patch-ack.txt; \
  echo tools/guard/build-output-hosts.txt; echo tools/guard/cooldown-ack.txt; echo tools/guard/check-dead-css.mjs; echo tools/guard/verify-installed-tree.js; } | awk '!seen[$0]++' > /tmp/phiuto-sums.list
xargs shasum -a 256 < /tmp/phiuto-sums.list > /tmp/phiuto-SHA256SUMS
cat /tmp/phiuto-SHA256SUMS > tools/guard/SHA256SUMS
rm -f /tmp/phiuto-sums.list /tmp/phiuto-SHA256SUMS

echo "4/5 verifying what CI will verify"
shasum -a 256 -c tools/guard/SHA256SUMS >/dev/null && echo "  manifest ok"
node tools/guard/pyadvisories.mjs --selftest
node tools/guard/patchage.mjs --selftest
node tools/checks/check-guard-manifest.mjs
bash tools/guard/check-action-pins.sh
bash tools/guard/guard.sh tracked

echo "5/5 done. Review with: git diff --stat -- tools .github   (nothing is committed; you commit)"
echo "     Optional: node tools/guard/pyadvisories.mjs backend/uv.lock tools/guard/advisory-ack.txt   (one request to api.osv.dev)
     Optional: node tools/guard/patchage.mjs frontend/package-lock.json tools/guard/patch-ack.txt   (three reads of registry.npmjs.org;
               exit 1 today for react and react-dom: see docs/security/PATCH-LANE.md before the first weekly run)"
echo "     When you are satisfied: rm -rf $S"
