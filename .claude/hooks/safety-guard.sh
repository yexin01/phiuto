#!/usr/bin/env bash
# PreToolUse hook (matcher: Bash) — phiuto safety floor for destructive commands.
#
# One pass over the command's segments blocks:
#   1. catastrophic rm — sudo rm -r/-f, recursive rm on / ~ $HOME /root, the cwd, a bare glob
#   2. chmod world-writable
#   3. git — force / --no-verify push, reset --hard, commit|merge --no-verify,
#      branch creation, filter-branch/filter-repo, core.hooksPath tampering
#   4. dependency mutation — npm install/add/update/uninstall/link/dedupe/pkg set/publish,
#      npm ci carrying resolution- or registry-affecting args, npx / npm exec that would
#      FETCH a package, yarn/pnpm/bun installs
#   5. shell writes to frontend/package.json or frontend/package-lock.json
#
# Groups 4 and 5 are the teeth behind the standing dependency freeze
# (docs/SUPPLY-CHAIN.md, skill `pipeline-dependency-freeze`). Everything that only
# READS npm state stays allowed and must keep working: npm run dev|build|start|lint|
# typecheck, a plain `npm ci` (what Vercel and CI run), npm ls / view / audit /
# outdated / test, npx on a binary already in frontend/node_modules/.bin.
#
# Layers this deliberately does NOT duplicate:
#   .claude/hooks/hard-stop-guard.sh    Write/Edit target paths (incl. tools/guard, lockfile)
#   .claude/hooks/secret-leak-guard.sh  secrets in new file content
#   tools/guard/* via .githooks/        what actually reaches a commit
#
# Exit 0 = allow. Exit 2 = block; stderr is shown to Claude as the deny reason.
#
# FAIL OPEN on unexpected error or missing jq. A wedged PreToolUse(Bash) hook blocks
# every command including the one that would repair it. The floor does not vanish when
# it fails open: settings.json deny rules still prefix-block the headline commands, and
# .githooks/ + CI still guard everything that reaches the repo.

set -uf   # -f (noglob) so `for t in $rest` can never expand a stray * or ?

trap 'echo "⚠️  safety-guard.sh errored — allowing this command (fail open). Fix .claude/hooks/safety-guard.sh." >&2; exit 0' ERR

command -v jq >/dev/null 2>&1 || {
  echo "⚠️  safety-guard.sh: jq not found — Bash commands are unguarded by this hook until it is installed." >&2
  exit 0
}

payload="$(cat)"
tool_name="$(printf '%s' "$payload" | jq -r '.tool_name // empty')"
cmd="$(printf '%s' "$payload" | jq -r '.tool_input.command // empty')"

[ "$tool_name" = "Bash" ] || exit 0
[ -n "$cmd" ]             || exit 0

PROJECT_ROOT="${CLAUDE_PROJECT_DIR:-$(pwd)}"

block() { printf '%s\n' "$1" >&2; exit 2; }

# has <extended-regex> <string> — the string is padded with spaces so a pattern can
# anchor on [[:space:]] at either end without special-casing start/end of line.
has() { printf '%s' " $2 " | grep -qE "$1"; }

# ── token helpers ────────────────────────────────────────────────────────────
# FIRST_ARG = first non-flag token of a token list (the subcommand), skipping the
# VALUE of a space-form flag so `npm --prefix frontend run build` reads as `run`.
# FIRST_REST = the tokens after it, so a caller can recurse (`npm ci <positional>`).
FIRST_ARG=""; FIRST_REST=""
first_arg() {
  local skip=0 found=0 t
  FIRST_ARG=""; FIRST_REST=""
  for t in $1; do
    if [ "$found" = 1 ]; then FIRST_REST="$FIRST_REST $t"; continue; fi
    if [ "$skip" = 1 ]; then skip=0; continue; fi
    case "$t" in
      --prefix|-C|--workspace|-w|--loglevel|--registry|--cache|--omit|--include|--userconfig|--globalconfig|--depth|--tag)
        skip=1 ;;
      -*) : ;;
      *)  FIRST_ARG="$t"; found=1 ;;
    esac
  done
  return 0
}

REASON=""; REASON_ARG=""

# ── npx / npm exec ───────────────────────────────────────────────────────────
# npx SILENTLY DOWNLOADS a package that isn't already installed — the exact hole the
# dependency freeze exists to close. Precision matters more here than anywhere else,
# so a fetch is only assumed when it genuinely could happen:
#   --no-install / --offline / --prefer-offline  → cannot fetch, allow
#   -y/--yes/-p/--package                        → explicitly asks to fetch, block
#   binary present in frontend/node_modules/.bin → already installed, allow
#   next|tsc|eslint|typescript                   → this repo's own devDeps, allow even
#                                                  before a first `npm ci`
check_npx() {
  local rest="$1" pkg
  if has '[[:space:]](--no-install|--offline|--prefer-offline)([[:space:]]|$)' "$rest"; then return 0; fi
  if has '[[:space:]](-y|--yes|-p|--package)([[:space:]=]|$)' "$rest"; then
    REASON="npx-fetch"; REASON_ARG="(explicit --package/--yes)"; return 0
  fi
  first_arg "$rest"; pkg="$FIRST_ARG"
  [ -n "$pkg" ] || return 0
  case "$pkg" in next|tsc|eslint|typescript) return 0 ;; esac
  if [ -x "$PROJECT_ROOT/frontend/node_modules/.bin/$pkg" ]; then return 0; fi
  REASON="npx-fetch"; REASON_ARG="$pkg"
  return 0
}

# ── npm ──────────────────────────────────────────────────────────────────────
check_npm() {
  local rest="$1" sub tail sub2
  first_arg "$rest"; sub="$FIRST_ARG"; tail="$FIRST_REST"
  case "$sub" in
    # every npm alias that writes package.json, package-lock.json or node_modules
    install|i|in|ins|inst|insta|instal|isntall|add|update|up|upgrade|install-test|it|\
install-ci-test|cit|uninstall|un|unlink|remove|rm|r|link|ln|dedupe|ddp)
      REASON="dep-mutate"; return 0 ;;
    ci)
      # `npm ci` itself is sanctioned — CI and frontend/vercel.json both run
      #   npm ci --ignore-scripts --no-audit --no-fund
      # so an allowlist of flags would block legitimate variants. Deny only the args
      # that change WHAT is resolved/installed or WHERE it comes from, plus any
      # positional (invalid for ci, and almost always a mistyped `npm install <pkg>`).
      if has '[[:space:]](--package-lock-only|--no-package-lock|--save(-dev|-prod|-optional|-peer|-exact)?|--legacy-peer-deps|--force|-f|--install-links|--registry)([[:space:]=]|$)' "$rest"; then
        REASON="npm-ci-args"; return 0
      fi
      first_arg "$tail"
      if [ -n "$FIRST_ARG" ]; then REASON="npm-ci-args"; return 0; fi
      return 0 ;;
    pkg)
      first_arg "$tail"; sub2="$FIRST_ARG"
      case "$sub2" in set|delete|fix) REASON="dep-mutate"; return 0 ;; esac
      return 0 ;;
    publish) REASON="npm-publish"; return 0 ;;
    exec|x)  check_npx "$tail"; return 0 ;;
  esac
  return 0
}

# ── yarn / pnpm / bun ────────────────────────────────────────────────────────
# phiuto is npm-only: any of these that installs also mints an alternate lockfile,
# which tools/guard/guard.sh blocks at commit time anyway. Stop it earlier and louder.
check_altpm() {
  local bin="$1" rest="$2" sub
  first_arg "$rest"; sub="$FIRST_ARG"
  case "$bin" in
    yarn)
      case "$sub" in
        add|install|up|upgrade|global|dlx|create|import) REASON="dep-mutate" ;;
        "") # bare `yarn` installs; `yarn --version` / `--help` do not
            if ! has '[[:space:]](-v|-V|--version|-h|--help)([[:space:]]|$)' "$rest"; then REASON="dep-mutate"; fi ;;
      esac ;;
    pnpm)
      case "$sub" in add|install|i|up|update|dlx|create|import|link) REASON="dep-mutate" ;; esac ;;
    bun|bunx)
      case "$sub" in add|install|i|x|create|link) REASON="dep-mutate" ;; esac
      [ "$bin" = "bunx" ] && REASON="dep-mutate" ;;
  esac
  return 0
}

# ── git ──────────────────────────────────────────────────────────────────────
# $1 = everything after the `git` token, BEFORE global options are stripped (the
# core.hooksPath check has to see `git -c core.hooksPath=...`).
check_git() {
  local rest="$1" sub

  # core.hooksPath is what arms .githooks/{pre-commit,pre-merge-commit,pre-push}.
  # Repointing or unsetting it turns the whole commit-time guard off in one command.
  # Allowed: arming it to .githooks, and pure reads.
  if printf '%s' "$rest" | grep -qi 'core\.hookspath'; then
    if has '[[:space:]](--unset|--unset-all|--remove-section|--replace-all)([[:space:]=]|$)' "$rest"; then
      REASON="hooks-path"; return 0
    elif has 'core\.hooksPath[[:space:]]+\.githooks([[:space:]]|$)' "$rest"; then :
    elif has 'core\.hooksPath[[:space:]]*$' "$rest"; then :
    elif has '[[:space:]](--get|--get-all|--list|--show-origin)([[:space:]=]|$)' "$rest"; then :
    else
      REASON="hooks-path"; return 0
    fi
  fi

  # strip git's own global options so $sub really is the subcommand
  while [[ "$rest" =~ ^(-C[[:space:]]+[^[:space:]]+[[:space:]]+|-c[[:space:]]+[^[:space:]]+[[:space:]]+|--[A-Za-z][A-Za-z0-9=._/-]*[[:space:]]+|-[A-Za-z][[:space:]]+) ]]; do
    rest="${rest#"${BASH_REMATCH[0]}"}"
  done
  sub="${rest%%[[:space:]]*}"

  case "$sub" in
    push)
      if has '[[:space:]](-[A-Za-z]*f[A-Za-z]*|--force|--force-with-lease|--no-verify|--mirror)([[:space:]=]|$)|[[:space:]]\+[^[:space:]/]' "$rest"; then
        REASON="force-push"
      fi ;;
    reset)
      if has '[[:space:]]--hard([[:space:]]|$)' "$rest"; then REASON="reset-hard"; fi ;;
    commit)
      # -n means --no-verify for commit (it means --dry-run for push and --no-stat
      # for merge, so it is only tested here)
      if has '[[:space:]](--no-verify|-[A-Za-z]*n[A-Za-z]*)([[:space:]=]|$)' "$rest"; then REASON="no-verify"; fi ;;
    merge)
      if has '[[:space:]]--no-verify([[:space:]]|$)' "$rest"; then REASON="no-verify"; fi ;;
    checkout)
      if has '[[:space:]](-[A-Za-z]*[bB][A-Za-z]*|--orphan)([[:space:]=]|$)' "$rest"; then REASON="branch-create"; fi ;;
    switch)
      if has '[[:space:]](-[A-Za-z]*[cC][A-Za-z]*|--create|--orphan)([[:space:]=]|$)' "$rest"; then REASON="branch-create"; fi ;;
    worktree)
      # without -b too: `git worktree add <path>` makes a branch named after the path
      if has '[[:space:]]add([[:space:]]|$)' "$rest"; then REASON="branch-create"; fi ;;
    branch)
      # `git branch <name>` creates; `git branch` / -a / -d <name> / --list <pat> do not.
      # -m/-M/-c/-C (rename/copy) mint a new branch name, so they stay blocked too.
      if has '[[:space:]][^-[:space:]]' "${rest#branch}" \
         && ! has '[[:space:]](--list|--contains|--no-contains|--merged|--no-merged|--points-at|--show-current|--delete|-[A-Za-z]*[dD][A-Za-z]*)([[:space:]=]|$)' "$rest"; then
        REASON="branch-create"
      fi ;;
    filter-branch|filter-repo)
      REASON="history-rewrite" ;;
  esac
  return 0
}

# ── rm ───────────────────────────────────────────────────────────────────────
check_rm() {
  local rest="$1"
  # the recursive flag is the catastrophe trigger (-r, -rf, -fr, --recursive); -f alone is not
  has '[[:space:]]-[A-Za-z]*[rR]|[[:space:]]--recursive([[:space:]]|$)' "$rest" || return 0
  if has '[[:space:]]["'"'"']?(/|~|/root|\$\{?HOME\}?)([/[:space:]"'"'"'}]|$)' "$rest"; then
    REASON="rm-root"; return 0
  fi
  if has '[[:space:]]["'"'"']?(\./*|(\./+)?\*)([[:space:]"'"'"']|$)' "$rest"; then
    REASON="rm-cwd"; return 0
  fi
  return 0
}

# ── the single segment scan ──────────────────────────────────────────────────
# Splits on ; | & ( ) then peels env assignments (VAR=val), wrappers (sudo, command,
# env, xargs, timeout 30 …), a leading option and a bare number off the front, so
# `FOO=1 sudo /usr/bin/npm install x` still resolves to base=npm. Package RUNNERS
# (npx/yarn/pnpm/bun) are deliberately NOT treated as wrappers — they are targets.
scan() {
  local segs seg first base rest
  segs="$(printf '%s' "$1" | tr ';|&()' '\n')"
  while IFS= read -r seg; do
    seg="${seg#"${seg%%[![:space:]]*}"}"
    while [[ "$seg" =~ ^([A-Za-z_][A-Za-z0-9_]*=[^[:space:]]*[[:space:]]+|(command|sudo|env|builtin|exec|nohup|time|timeout|nice|stdbuf|xargs)[[:space:]]+|-[^[:space:]]*[[:space:]]+|[0-9]+[.0-9smhd]*[[:space:]]+) ]]; do
      seg="${seg#"${BASH_REMATCH[0]}"}"
    done
    first="${seg%%[[:space:]]*}"
    base="${first#\\}"; base="${base##*/}"
    rest="${seg#"$first"}"; rest="${rest#"${rest%%[![:space:]]*}"}"
    case "$base" in
      git)            check_git "$rest" ;;
      npm)            check_npm "$rest" ;;
      npx)            check_npx "$rest" ;;
      yarn|pnpm|bun|bunx) check_altpm "$base" "$rest" ;;
      rm)             check_rm  "$rest" ;;
    esac
    [ -n "$REASON" ] && return 0
  done <<< "$segs"
  return 0
}

# ── standalone patterns (no segment parsing needed) ──────────────────────────

# sudo rm with -r or -f: sudo grants root, and nothing here needs root-level deletion.
if has '(^|[;&|])[[:space:]]*sudo[[:space:]]+rm[[:space:]]+(-[a-zA-Z]*[rf])' "$cmd"; then
  block "🛑 SAFETY GUARD — sudo rm blocked: $cmd

sudo gives root; nothing in a two-page Next.js site needs root-level deletion.
Use a scoped path without sudo:  rm -rf frontend/.next"
fi

if has '(^|[;&|])[[:space:]]*chmod[[:space:]]+([-R]+[[:space:]]+)?(0*777|[uga]*[oa]\+rwx|\+rwx)' "$cmd"; then
  block "🛑 SAFETY GUARD — chmod world-writable blocked: $cmd

Use the minimum instead: 644 (file), 755 (executable, e.g. a hook), 600 (key material)."
fi

# Direct shell writes to the dependency manifest / lockfile. The lockfile is the
# supply-chain source of truth (integrity hashes, resolved URLs); hand-editing it
# defeats tools/guard/lockscan.js, lock-signatures.mjs and lock-cooldown.mjs at once.
# Write/Edit tool calls on the same files are covered by hard-stop-guard.sh, not here.
#
# LOCKTAIL is what keeps this precise: the path must END its token. Without that
# terminator, merely QUOTING a redirection inside a longer command — a test case, a
# doc snippet, an echo — got blocked, which is exactly the false positive that
# teaches an agent to route around the guard. Known residual: a target written with
# the closing quote glued on (> "frontend/package.json") is not matched here;
# hard-stop-guard.sh covers the Write/Edit path and tools/guard/lockscan.js catches
# a mangled lockfile at commit time.
LOCKTAIL='package(-lock)?\.json([[:space:]]|[;|&)]|$)'
if has "(>>?|&>)[[:space:]]*[^[:space:];|&\"']*$LOCKTAIL" "$cmd" \
   || has "\\btee\\b[^;|&]*$LOCKTAIL" "$cmd" \
   || has "\\b(sed|perl|ruby)\\b[^;|&]*[[:space:]]-i[^;|&]*$LOCKTAIL" "$cmd" \
   || has "\\btruncate\\b[^;|&]*$LOCKTAIL" "$cmd" \
   || has "\\b(cp|mv)\\b[^;|&]*[[:space:]][^[:space:];|&]*$LOCKTAIL *\$" "$cmd"; then
  block "🛑 SAFETY GUARD — direct write to package.json / package-lock.json blocked: $cmd

The lockfile carries the integrity hashes the whole supply-chain guard verifies;
hand-editing it defeats tools/guard/lockscan.js, lock-signatures.mjs and lock-cooldown.mjs.

NEXT STEP: take the change through the \`pipeline-dependency-freeze\` skill. If it is
approved, the USER runs the npm command that regenerates the lockfile."
fi

# ── segment-based patterns ───────────────────────────────────────────────────
scan "$cmd"

case "$REASON" in
  rm-root)
    block "🛑 SAFETY GUARD — catastrophic rm blocked: $cmd

This recursive rm targets /, ~, \$HOME or /root. Name a scoped path instead:
  rm -rf frontend/.next    rm -rf /tmp/scratch-dir" ;;
  rm-cwd)
    block "🛑 SAFETY GUARD — rm on the current directory blocked: $cmd

'rm -r .', 'rm -rf ./', 'rm -rf *' and 'rm -rf ./*' target the whole working tree.
Name the artifact explicitly:  rm -rf frontend/.next" ;;
  force-push)
    block "🛑 SAFETY GUARD — force / --no-verify push blocked: $cmd

Force-pushing rewrites main's shared history; --no-verify skips .githooks/pre-push,
which is the supply-chain guard's last local checkpoint.

NEXT STEP: hand the exact command to the user and let them decide." ;;
  reset-hard)
    block "🛑 SAFETY GUARD — git reset --hard blocked: $cmd

It discards uncommitted work irreversibly, and git stash is denied here too.
Use a scoped, reversible restore (git restore <path>) and confirm with the user first." ;;
  no-verify)
    block "🛑 SAFETY GUARD — --no-verify blocked: $cmd

--no-verify skips .githooks/{pre-commit,pre-merge-commit}, i.e. tools/guard/guard.sh:
forbidden paths, key material, new dotfiles, lockfile shape, secrets in added lines.

NEXT STEP: read the refusal and fix its cause — \`pipeline-supply-chain-guard\`.
Each guard rule has a one-shot GUARD_ALLOW_* hatch; there is no blanket skip." ;;
  branch-create)
    block "🛑 SAFETY GUARD — branch creation blocked: $cmd

Standing constraint: main is the only branch and the USER creates any other.
Blocked: git branch <name>, checkout -b/-B/--orphan, switch -c/-C, worktree add.
Reading is fine: git branch, git branch -a, git checkout <existing>.

NEXT STEP: work on main. If a branch is genuinely needed, hand the user the command." ;;
  history-rewrite)
    block "🛑 SAFETY GUARD — history rewrite blocked: $cmd

filter-branch / filter-repo rewrite every commit and invalidate every existing clone.
NEXT STEP: describe what you need removed and let the user run it." ;;
  hooks-path)
    block "🛑 SAFETY GUARD — core.hooksPath change blocked: $cmd

core.hooksPath is what arms .githooks/{pre-commit,pre-merge-commit,pre-push}. Unsetting
or repointing it disables the entire commit-time supply-chain guard in one command.

Allowed: \`git config core.hooksPath .githooks\` (arming it, after a fresh clone) and
reads (--get / --list). See \`pipeline-supply-chain-guard\`." ;;
  dep-mutate)
    block "🛑 SAFETY GUARD — dependency mutation blocked: $cmd

phiuto has run under a standing npm dependency freeze since 2026-09-09. Runtime deps
are exactly next, react and react-dom; nothing may be added, removed or upgraded —
and yarn/pnpm/bun would also mint an alternate lockfile the guard rejects.

NEXT STEP: run the \`pipeline-dependency-freeze\` skill and get the user's decision.
If it is approved, the USER runs the install and the GUARD_ALLOW_NEW/GUARD_ALLOW_LOCK commit." ;;
  npm-ci-args)
    block "🛑 SAFETY GUARD — npm ci with dependency-affecting args blocked: $cmd

Plain \`npm ci\` is sanctioned — CI and frontend/vercel.json both run
\`npm ci --ignore-scripts --no-audit --no-fund\`. Args that re-resolve the tree, save to
package.json, or point at another registry are not.

NEXT STEP: drop the flag, or take the change through \`pipeline-dependency-freeze\`." ;;
  npx-fetch)
    block "🛑 SAFETY GUARD — npx would fetch '$REASON_ARG' from the registry: $cmd

npx silently downloads and executes a package that is not already in
frontend/node_modules — the exact path the dependency freeze exists to close.

NEXT STEP: \`npx --no-install <tool>\` if it is genuinely already installed, use one of
the five npm scripts, or ask the user to run the one-off tool themselves." ;;
  npm-publish)
    block "🛑 SAFETY GUARD — npm publish blocked: $cmd

phiuto is a private marketing site (\"private\": true), not a package. This would push
the source to the public registry.

To deploy: push to main — Vercel builds it. See \`pipeline-deploy-vercel\`." ;;
esac

exit 0
