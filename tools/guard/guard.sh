#!/bin/bash
# tools/guard/guard.sh - the whole local+CI guard, in one script, three modes.
#
#   guard.sh staged                 pre-commit / pre-merge-commit (the index)
#   guard.sh range <old> <new>      pre-push / CI (a commit range)
#   guard.sh tracked                every tracked file (on demand / CI fallback)
#   guard.sh history                every added line in every commit, ever
#
# Zero dependencies: bash 3.2, git, BSD grep/sed/awk/sort/comm, and node's own
# runtime (node -e / node file.js). Executes no third-party code. No network.
#
# ESCAPE HATCHES (one-shot environment variables, they leave nothing behind):
#   GUARD_ALLOW_LOCK=1              accept this commit's lockfile delta
#   GUARD_ALLOW_NEW="pkg[,pkg]"     accept a new/changed direct dependency
#   GUARD_ALLOW_SCRIPT="key"        accept a new/changed package.json script key
#   GUARD_ALLOW_ALIAS=1             accept an npm alias / name-URL mismatch
#   GUARD_ALLOW_FILE="path"         accept one forbidden path
# There is deliberately NO blanket "skip everything" flag.
set -u

GUARD_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(git rev-parse --show-toplevel 2>/dev/null)" || { echo "guard: not a git repo" >&2; exit 1; }
cd "$ROOT" || exit 1

MODE="${1:-staged}"
OLDREF="${2:-}"
NEWREF="${3:-}"
EMPTY_TREE="4b825dc642cb6eb9a060e54bf8d69288fbee4904"

FAILED=0
red()  { printf '\033[31m%s\033[0m\n' "$*" >&2; }
ylw()  { printf '\033[33m%s\033[0m\n' "$*" >&2; }
say()  { printf '%s\n' "$*" >&2; }
note_fail() { red "  BLOCK  $*"; FAILED=1; }
note_warn() { ylw "  warn   $*"; }

# --- FAIL CLOSED on a missing node -------------------------------------------
# GUI git clients (GitHub Desktop, Tower, Fork, the VS Code/Cursor SCM panel)
# launch hooks with the launchd PATH, which has no Homebrew. Without this, the
# entire lockfile and secret audit would silently not run and print "clean".
if ! command -v node >/dev/null 2>&1; then
  red "guard: node is not on PATH - the lockfile and secret audits cannot run."
  say  "       Refusing rather than passing silently."
  say  "       (Committing from a GUI client? Its PATH has no Homebrew. Commit from a terminal,"
  say  "        or add node's directory to /etc/paths.d/.)"
  exit 1
fi

TMP="$(mktemp -d "${TMPDIR:-/tmp}/guard.XXXXXX")" || exit 1
trap 'rm -rf "$TMP"' EXIT

case "$MODE" in
  staged)  BASE_REF="HEAD"; git rev-parse --verify -q HEAD >/dev/null 2>&1 || BASE_REF="$EMPTY_TREE"; HEAD_REF="" ;;
  range)   BASE_REF="${OLDREF:-$EMPTY_TREE}"; HEAD_REF="${NEWREF:-HEAD}" ;;
  tracked) BASE_REF=""; HEAD_REF="" ;;
  history) : ;;
  *) echo "guard: unknown mode '$MODE'" >&2; exit 2 ;;
esac

# blob <ref-or-empty> <path>   (empty ref = read the git INDEX, not the worktree)
blob() {
  if [ -z "$1" ]; then git cat-file blob ":$2" 2>/dev/null
  else                 git cat-file blob "$1:$2" 2>/dev/null; fi
}

# NUL-separated changed-file list. -z output is never C-quoted, so non-ASCII
# and spaces in paths survive intact.
changed_files_z() {
  case "$MODE" in
    staged)  git diff --cached --name-only --diff-filter=ACMR -z ;;
    range)   git diff --name-only --diff-filter=ACMR -z "$BASE_REF" "$HEAD_REF" ;;
    tracked) git ls-files -z ;;
  esac
}

# ============================================================ history mode ===
if [ "$MODE" = history ]; then
  RC=0
  for sha in $(git rev-list --all); do
    git show --format="%H" --unified=0 --no-color "$sha" 2>/dev/null \
      > "$TMP/commit.patch" || continue
    bash "$GUARD_DIR/secretscan.sh" patch "$TMP/commit.patch" "$sha" || RC=1
  done
  if [ "$RC" = 0 ]; then say "guard: git history clean"; fi
  exit "$RC"
fi

changed_files_z > "$TMP/files.z"
if [ ! -s "$TMP/files.z" ]; then
  say "guard: nothing to scan"
  exit 0
fi

# path allowlist (globs, one per line). NEVER put tools/guard/* or .githooks/*
# in here - the guard must be able to scan itself.
ALLOWFILE="$GUARD_DIR/allowlist.txt"
path_allowed() {
  [ -f "$ALLOWFILE" ] || return 1
  while IFS= read -r g; do
    case "$g" in ''|'#'*) continue ;; esac
    case "$1" in $g) return 0 ;; esac
  done < "$ALLOWFILE"
  return 1
}

# ============================================== 1. forbidden paths & files ===
# .npmrc / .yarnrc / .pnpmfile.cjs: one `registry=` line silently repoints every
# future npm install, including Vercel's, at an attacker-controlled mirror.
# .claude/settings.json and .vscode/tasks.json are code-execution config - the
# same class of threat, and this repo has a .claude/ directory.
FORBID_RE='(^|/)node_modules/|(^|/)\.env($|\.)|(^|/)\.npmrc$|(^|/)\.yarnrc(\.yml)?$|(^|/)\.pnpmfile\.cjs$|(^|/)\.netrc$|(^|/)\.pypirc$|(^|/)\.htpasswd$|(^|/)\.aws/|(^|/)\.ssh/|(^|/)\.claude/settings(\.local)?\.json$|(^|/)\.vscode/tasks\.json$|(^|/)npm-shrinkwrap\.json$|(^|/)pnpm-lock\.yaml$|(^|/)yarn\.lock$|(^|/)bun\.lockb$|(^|/)poetry\.lock$|(^|/)Pipfile\.lock$|(^|/)pdm\.lock$|(^|/)[^/]*\.env(\.[^/]+)?$|(^|/)\.envrc$'
# Any file whose name CONTAINS .env, with or without an extension (backend/hosted.env, prod.env.local,
# hosted.env.bak, Hosted.ENV, .envrc): a filled-in deployment file carries PHIUTO_SECRET and the operator's
# OpenAI key. The rule before it only saw names STARTING .env. Matched case-insensitively (grep -i below);
# templates stay committable by suffix, see ALLOW_RE.
ALLOW_RE='(^|/)[^/]*\.env\.(example|sample|template|defaults)$|(^|/)\.env-example$'
# Credential/keystore material with no .pem/.key extension - .gitignore covers
# neither. .crt/.cer/.asc are deliberately ABSENT: they are public material.
CREDFILE_RE='\.(p12|pfx|jks|keystore|kdbx|ppk|der|gpg|p8|ovpn|mobileprovision|kubeconfig|sqlite|sqlite3|db|sql)$|(^|/)id_(rsa|dsa|ecdsa|ed25519)$|(^|/)credentials\.json$|(^|/)service-account[^/]*\.json$|[-_]sa\.json$|\.(sqlite3?|db)-(wal|shm|journal)$|(^|/)run-[^/]+/(leads\.(csv|json)|report\.html)$'
# The last two alternatives: a SQLite database's write-ahead sidecars hold committed rows even when the
# .sqlite3 file itself is absent, and `python -m phiuto` writes run-<id>/leads.csv|report.html — named contacts.
MAX_BLOB=2097152     # 2 MiB hard block (largest tracked file today: 335 KiB)
WARN_BLOB=524288     # 512 KiB warn

# Content types that must never be fed to the text scanners.
SKIP_SCAN_RE='package-lock\.json$|\.lock$|\.min\.(js|css)$|\.map$|\.svg$|\.(png|jpe?g|gif|ico|webp|avif|woff2?|ttf|otf|eot|pdf|zip|gz|tgz|mp4|webm)$'

while IFS= read -r -d '' f; do
  [ -n "$f" ] || continue

  # grep matches per line: a path holding a newline could match FORBID on one line and ALLOW on another and be waved through
  case "$f" in
    *$'\n'*) note_fail "newline in a file name: $(printf '%s' "$f" | tr '\n' '?')"; continue ;;
  esac

  if printf '%s\n' "$f" | grep -Eqi "$FORBID_RE" && ! printf '%s\n' "$f" | grep -Eqi "$ALLOW_RE"; then
    case " ${GUARD_ALLOW_FILE:-} " in
      *" $f "*) note_warn "allowing $f (GUARD_ALLOW_FILE)" ;;
      *) note_fail "must not be committed: $f"
         say "         unstage it:  git restore --staged \"$f\"" ;;
    esac
    continue
  fi
  if printf '%s\n' "$f" | grep -Eq "$CREDFILE_RE"; then
    case " ${GUARD_ALLOW_FILE:-} " in
      *" $f "*) note_warn "allowing $f (GUARD_ALLOW_FILE)" ;;
      *) note_fail "credential / keystore / database material: $f" ;;
    esac
    continue
  fi

  # blob size, read straight out of the index in staged mode
  if [ "$MODE" = staged ]; then
    oid="$(git rev-parse ":$f" 2>/dev/null)"
    SZ="$(git cat-file -s "$oid" 2>/dev/null)"
  else
    SZ="$({ wc -c < "$f"; } 2>/dev/null | tr -d ' ')"   # braces: the shell's own "No such file" for a deleted path goes to /dev/null too
  fi
  case "${SZ:-x}" in ''|*[!0-9]*) SZ="" ;; esac
  if [ -n "$SZ" ]; then
    if [ "$SZ" -gt "$MAX_BLOB" ] && ! path_allowed "$f"; then
      note_fail "$f is $((SZ/1024)) KiB (limit $((MAX_BLOB/1024)) KiB) - git history is forever."
      say "         Intentional? add the path to tools/guard/allowlist.txt"
    elif [ "$SZ" -gt "$WARN_BLOB" ]; then
      note_warn "$f is $((SZ/1024)) KiB"
    fi
  fi

  # new dotfile: agent-written config (.mcp.json, .cursorrules, .aider.conf.yml)
  # routinely carries API keys in an env block.
  case "$f" in
    .*|*/.*)
      if ! git cat-file -e "HEAD:$f" 2>/dev/null && ! path_allowed "$f"; then
        case "$f" in
          */.env.example|.env.example|*/.well-known/*|*/.gitkeep|.gitkeep|*/.python-version) ;;
          *) note_fail "new dotfile entering the repo: $f"
             say "         Read it. If it is safe to publish, add the EXACT path to tools/guard/allowlist.txt." ;;
        esac
      fi ;;
  esac
done < "$TMP/files.z"

# ================================== 2. force-added ignored files ===========
IGN="$(git ls-files --cached -i --exclude-standard 2>/dev/null)"
if [ -n "$IGN" ]; then
  note_fail "tracked paths that match a .gitignore rule (someone used 'git add -f'):"
  printf '%s\n' "$IGN" | sed 's/^/           /' >&2
  say "         Fix: git rm --cached <path>"
fi

# ================== 3. .gitignore EFFECT check (not a text diff) ============
# Tests what the ignore rules actually DO, so a negation line (!node_modules/**)
# cannot silently un-ignore everything while the words are still present.
for probe in node_modules/x frontend/.env .npmrc frontend/node_modules/x; do
  if ! git check-ignore -q "$probe" 2>/dev/null; then
    note_fail ".gitignore no longer ignores '$probe' - one 'git add .' from a disaster."
  fi
done

# ============================================ 4. lockfile / manifest audit ===
# NUL-delimited: a path containing whitespace must not split into fragments
# that name no file, which would silently skip the lockfile audit entirely.
git ls-files -z -- '*package-lock.json' 2>/dev/null > "$TMP/locks.z" || :
while IFS= read -r -d '' -u 3 lock; do
  dir="$(dirname "$lock")"; [ "$dir" = "." ] && dir=""
  pkg="${dir:+$dir/}package.json"

  if [ "$MODE" = tracked ]; then
    cp "$lock" "$TMP/new.lock.json" 2>/dev/null || continue
    cp "$pkg"  "$TMP/new.pkg.json"  2>/dev/null || true
    OLD_LOCK="-"; OLD_PKG="-"
  else
    blob "$HEAD_REF" "$lock" > "$TMP/new.lock.json" 2>/dev/null
    blob "$HEAD_REF" "$pkg"  > "$TMP/new.pkg.json"  2>/dev/null
    [ -s "$TMP/new.lock.json" ] || continue
    if blob "$BASE_REF" "$lock" > "$TMP/old.lock.json" 2>/dev/null && [ -s "$TMP/old.lock.json" ]; then
      OLD_LOCK="$TMP/old.lock.json"
    else OLD_LOCK="-"; fi
    if blob "$BASE_REF" "$pkg" > "$TMP/old.pkg.json" 2>/dev/null && [ -s "$TMP/old.pkg.json" ]; then
      OLD_PKG="$TMP/old.pkg.json"
    else OLD_PKG="-"; fi
  fi
  [ -s "$TMP/new.pkg.json" ] || cp /dev/null "$TMP/new.pkg.json"

  node "$GUARD_DIR/lockscan.js" \
       "$OLD_LOCK" "$TMP/new.lock.json" \
       "$OLD_PKG"  "$TMP/new.pkg.json" \
       "$GUARD_DIR/allow-install-scripts.txt" \
       "${dir:-.}" "$MODE" \
    || FAILED=1

  # sloppiness check: manifest staged without its lockfile
  if [ "$MODE" = staged ]; then
    if git diff --cached --name-only --diff-filter=ACMR | grep -qx "$pkg" \
    && ! git diff --cached --name-only --diff-filter=ACMR | grep -qx "$lock"; then
      note_fail "$pkg is staged but $lock is not."
      say "         Regenerate the lockfile WITHOUT touching node_modules and WITHOUT running scripts:"
      say "           (cd ${dir:-.} && npm install --package-lock-only --ignore-scripts) && git add $lock"
    fi
  fi
done 3< "$TMP/locks.z"

# ------------------------------------------ 4b. uv.lock / pyproject.toml ===
# The Python counterpart to the block above, same shape: enumerate every
# tracked uv.lock, read the BLOB being committed (never the working tree), and
# hand the pair to a scanner that imports nothing and makes no network call.
# PyPI has no install-script field - the install-time execution risk is an
# sdist, whose setup.py / PEP 517 hooks run on install, so uvlockscan.mjs
# blocks those by exact name@version instead. fd 4: fd 3 belongs to the loop
# above and reusing it here would truncate one of the two silently.
git ls-files -z -- '*uv.lock' 2>/dev/null > "$TMP/uvlocks.z" || :
while IFS= read -r -d '' -u 4 lock; do
  dir="$(dirname "$lock")"; [ "$dir" = "." ] && dir=""
  pyp="${dir:+$dir/}pyproject.toml"

  if [ "$MODE" = tracked ]; then
    cp "$lock" "$TMP/new.uv.lock" 2>/dev/null || continue
    cp "$pyp"  "$TMP/new.py.toml" 2>/dev/null || true
    OLD_LOCK="-"; OLD_PY="-"
  else
    blob "$HEAD_REF" "$lock" > "$TMP/new.uv.lock" 2>/dev/null
    blob "$HEAD_REF" "$pyp"  > "$TMP/new.py.toml" 2>/dev/null
    [ -s "$TMP/new.uv.lock" ] || continue
    if blob "$BASE_REF" "$lock" > "$TMP/old.uv.lock" 2>/dev/null && [ -s "$TMP/old.uv.lock" ]; then
      OLD_LOCK="$TMP/old.uv.lock"
    else OLD_LOCK="-"; fi
    if blob "$BASE_REF" "$pyp" > "$TMP/old.py.toml" 2>/dev/null && [ -s "$TMP/old.py.toml" ]; then
      OLD_PY="$TMP/old.py.toml"
    else OLD_PY="-"; fi
  fi
  [ -s "$TMP/new.py.toml" ] || cp /dev/null "$TMP/new.py.toml"

  node "$GUARD_DIR/uvlockscan.mjs" \
       "$OLD_LOCK" "$TMP/new.uv.lock" \
       "$OLD_PY"   "$TMP/new.py.toml" \
       "$GUARD_DIR/cooldown-ack.txt" \
       "$GUARD_DIR/allow-install-scripts.txt" \
       "${dir:-.}" "$MODE" \
    || FAILED=1

  # sloppiness check: manifest staged without its lockfile
  if [ "$MODE" = staged ]; then
    if git diff --cached --name-only --diff-filter=ACMR | grep -qx "$pyp" \
    && ! git diff --cached --name-only --diff-filter=ACMR | grep -qx "$lock"; then
      note_fail "$pyp is staged but $lock is not."
      say "         Regenerate the lockfile WITHOUT installing anything:"
      say "           (cd ${dir:-.} && uv lock) && git add $lock"
    fi
  fi
done 4< "$TMP/uvlocks.z"

# =========================================================== 5. secrets =====
: > "$TMP/scanlist.z"
while IFS= read -r -d '' f; do
  [ -n "$f" ] || continue
  case "$f" in
    .github/*|.githooks/*) ;;                 # CI and hook files are ALWAYS scanned, allowlisted or not
    *) path_allowed "$f" && continue ;;
  esac
  printf '%s\n' "$f" | grep -Eq "$SKIP_SCAN_RE" && continue
  printf '%s\0' "$f" >> "$TMP/scanlist.z"
done < "$TMP/files.z"

if [ -s "$TMP/scanlist.z" ]; then
  bash "$GUARD_DIR/secretscan.sh" "$MODE" "$TMP/scanlist.z" "$BASE_REF" "$HEAD_REF" || FAILED=1
fi

# =========================================================== verdict ========
if [ "$FAILED" -ne 0 ]; then
  say ""
  red "guard: REFUSED."
  say "  Escape hatches (one-shot, name what you are accepting):"
  say "    GUARD_ALLOW_LOCK=1      git commit ...   accept this lockfile delta"
  say "    GUARD_ALLOW_NEW=\"pkg\"   git commit ...   accept a new direct dependency"
  say "    GUARD_ALLOW_SCRIPT=key  git commit ...   accept a package.json script key"
  say "    GUARD_ALLOW_ALIAS=1     git commit ...   accept an npm alias"
  say "    GUARD_ALLOW_FILE=path   git commit ...   accept one forbidden path"
  say "  There is no flag that skips everything. That is deliberate."
  exit 1
fi
say "guard: clean"
exit 0
