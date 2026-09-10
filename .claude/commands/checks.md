---
description: phiuto — run CI's checks on the working tree, autofix with eslint, report. Never commits.
---

# /checks

Run the ladder below, fix what fails, report. **Never stages, commits, branches or pushes** — that
is `pipeline-commit-guard`, and it asks first.

The procedure, the reasoning and the failure catalogue live in **`pipeline-commit-guard`**; load it
rather than re-deriving any of this. This file is the runnable shortcut.

## Run

```bash
git status --porcelain && git diff --stat && git diff --cached --stat

bash tools/guard/guard.sh staged          # what .githooks/pre-commit runs; vacuous if nothing staged
bash tools/guard/guard.sh tracked         # use instead when the index is empty (~4s)

# conditional on the diff:
shasum -a 256 -c tools/guard/SHA256SUMS   # tools/guard/** or .githooks/** changed
bash tools/guard/check-action-pins.sh     # .github/workflows/** changed

cd frontend
npm run typecheck && npm run lint && npm run build
sh ../tools/guard/verify-build-output.sh  # reads .next/, so only after a build
```

The `.claude/**` harness is committed but nothing *ships* from it, so a harness edit needs none
of *CI's* build checks — but it is not exempt from #6 below, and it now goes through the guard's
staged pass. A skill that points at a renamed file is still broken, and that is exactly the class
nobody caught for a day.

## Site sanity

Five deterministic checks the build gate is blind to. Run all five from `frontend/` (the block
above left you there) — milliseconds each, one right answer each, no npm and no npx.
`.claude/hooks/site-sanity.sh` already runs #1 on every edit to `globals.css`; this is the
full-run path plus the four it cannot cover.

```bash
# 1. globals.css comment balance — an unterminated /* silently swallows the rules that follow and
#    `next build` STILL compiles green. Has shipped once. Exit 1 = unbalanced.
awk '{o+=gsub(/\/\*/,"&"); c+=gsub(/\*\//,"&")} END{printf "globals.css %d /* vs %d */\n",o,c; exit (o==c)?0:1}' src/app/globals.css

# 2. Components nothing imports — 3 pivots in ~30 commits strand them; one cleanup was -5,263
#    lines. Matches BOTH import forms (@/components/X from pages, ./X between siblings).
for f in src/components/*.tsx; do n=$(basename "$f" .tsx); grep -rqE "from \"(@/components|\.)/$n\"" src --include='*.ts*' --exclude="$n.tsx" || echo "ORPHAN $f"; done

# 3. Internal link targets — every "/x" literal must resolve to a route. /company /investors
#    /identity /waitlist are REDIRECTED, not dead: if a src file links one it prints `redirect`,
#    never `DEAD`. Today none does, so they print nothing — absence here is also correct.
grep -rhoE '"/[^" ]*"' src/ | tr -d '"' | sort -u | while read -r p; do t="src/app${p%/}"; if [ -f "$t/page.tsx" ] || [ -f "$t.tsx" ] || [ -f "$t.ts" ]; then echo "ok       $p"; elif grep -q "source: \"$p\"" next.config.ts; then echo "redirect $p"; else echo "DEAD     $p"; fi; done

# 4. Sitemap vs disk — sitemap.ts already derives from `routes` in src/lib/site.ts, so assert it
#    still does (no second list to drift) AND that `routes` matches the page.tsx files on disk.
grep -q 'Object.values(routes)' src/app/sitemap.ts && diff <(sed -n '/^export const routes/,/as const/p' src/lib/site.ts | grep -oE '"/[^"]*"' | tr -d '"' | sort) <(find src/app -name page.tsx | sed -e 's|^src/app||' -e 's|/page.tsx$||' -e 's|^$|/|' | sort) && echo "sitemap: single-source, routes == pages on disk" || echo "SITEMAP DRIFT"

# 5. Dead CSS — a conditional rule (@media / :hover / :active) that an inline style outranks and
#    can therefore never win. Reads BUILD OUTPUT, so run it AFTER `npm run build`, from frontend/.
#    On 2026-09-09 this class shipped 28 dead interactive states + one reduced-motion a11y bug
#    past a green typecheck+lint+build. Exit 1 = dead rules found. ~0.06s.
node ../tools/guard/check-dead-css.mjs .
```

Clean tree today for #1–#4 — anything else is the finding:

```
globals.css 20 /* vs 20 */
(no ORPHAN lines)
ok       /
ok       /opengraph-image
ok       /product
sitemap: single-source, routes == pages on disk
```

#5 is not in that block because its output is build-dependent: it prints a `scanned …` count line
and then `OK - no conditional CSS rule is defeated by an inline style.` The count moves with the
build, so only the `OK -` is the assertion — same reading rule as #6 below.

Two things #3 and #4 do on purpose. #3 reads the redirect list out of `next.config.ts` instead of
hardcoding it, so retiring a route stays a one-file change and can never turn into a false `DEAD`;
and it accepts `$t.tsx` / `$t.ts` as well as `page.tsx` because `/opengraph-image` is a Next
file-convention route, not a page. #4 asserts the single source rather than re-listing the routes —
duplicating the list here would be the exact drift it is meant to catch.

## Repo correctness

Two checks about the *repository* rather than the site: its prose, and its own safety wiring. Both
run from the **repo root**, not `frontend/` — milliseconds each, no npm and no npx. They live in
`tools/checks/`, deliberately outside the HARD STOP `tools/guard/**`; `tools/checks/README.md`
says why.

```bash
cd "$(git rev-parse --show-toplevel)"   # the blocks above left you in frontend/; both of these
                                        # resolve their roots against the CWD, so this is not
                                        # tidiness — run from frontend/ and #7 fails with a
                                        # misleading "SHA256SUMS is missing".

# 6. Doc references — every relative markdown link and every bare backticked `path/to/file.ext`
#    in identity/, docs/, .claude/ and the root README.md / AGENTS.md / CLAUDE.md must resolve.
#    On 2026-09-10 the authority directory was renamed identify/ -> identity/ and 19 references
#    kept the old spelling; nothing caught it, and a repo-wide grep structurally could not —
#    grep honours .gitignore and .claude/ is only partly tracked, so this walks .claude/ by name.
#    Exit 1 = a dead reference. --quiet drops the per-file OK lines.
node tools/checks/check-doc-links.mjs --quiet

# 7. Guard manifest coverage — every file under tools/guard/ and .githooks/ must be hashed in
#    tools/guard/SHA256SUMS. The opposite direction from `shasum -c` in the Run block: that one
#    fails on a file the manifest LISTS and disk lacks, this one on a file disk HAS and the
#    manifest OMITS. Run it unconditionally — it catches an omission, so a diff that touches no
#    guard file is no reason to skip it. Exit 1 today, by design.
node tools/checks/check-guard-manifest.mjs
```

Clean tree today for #6:

```
OK - every relative reference resolves. Scanned <N> markdown file(s), <N> relative link(s), <N> code
path(s); 3 excluded root(s), 6 accepted miss(es).
```

`OK -` is the assertion; the three scan counts move with the tree and are deliberately not pinned
here, because a second copy of a number is one more thing to drift. The last two are worth a
glance: they are the suppressions, and either of them growing without a written reason in the
script is itself the finding.

**#7 is expected to exit 1** and to name `build-output-hosts.txt`, `cooldown-ack.txt` and
`verify-installed-tree.js`: two policy files and a forensic tool the manifest never covered, so an
edit to any of them is silent. Do not fix it from here — `tools/guard/**` is a HARD STOP, the
`SHA256SUMS` addition is a proposal that needs approval, and the regeneration command in
`docs/SUPPLY-CHAIN.md` has to grow the same three names in the same commit or it will keep
dropping files. Its non-zero exit is the receipt that the check works, not a broken tree.

One thing #6 does on purpose: it under-reports rather than crying wolf, because a check that cries
wolf gets muted. A backticked string counts as a path only if it names a file with a known
extension and contains nothing outside `[A-Za-z0-9._/-]` — which is what rejects globs, `${VAR}`
forms, `file.ts:104` citations and `tools/guard/guard.sh staged`; a directory reference such as
`backend/` is not checked at all, since in this repo those are conceptual. It resolves a reference
against the linking file's directory, every ancestor, the repo root and `frontend/` + `frontend/src/`,
because the docs genuinely quote from all of them. Its two suppression lists carry a written reason
per entry, and it reports an entry that has stopped matching — so the lists cannot rot in silence.

## Route out, do not improvise

- `frontend/package.json` / `package-lock.json` in the diff → **`pipeline-dependency-freeze`**
  first, then **`pipeline-supply-chain-guard`**. Stop the ladder until both have answered.
- `guard.sh` refuses → **`pipeline-supply-chain-guard`**. Never reach for a `GUARD_ALLOW_*` hatch
  from here; accepting a block is the user's call.

## Autofix

`cd frontend && npx --no-install eslint --fix` — the only autofixer installed (no Prettier; the
freeze means none may be added). `--no-install` is not decoration: bare `npx <pkg>` is a
registry-fetch vector, and `safety-guard.sh` lets `eslint` through only by an explicit name
exemption. Do not write the form that depends on that exemption.
**At most 2 autofix rounds and 3 full passes**, then stop and report whatever
colour it is. It never fixes a `tsc` error or a `next build` failure. Fix causes: no `@ts-ignore`,
`@ts-expect-error` or `eslint-disable` to silence a message.

Not a failure: `/product` overflows 13px at 320px — known, accepted, leave it. Nor is #7's
exit 1 — see **Repo correctness** above; it is a finding awaiting approval, not a regression.

## Report

Paths changed · each command and what it said · what `--fix` changed and any hand fixes ·
remaining failures with `file:line` and the exact message · final line `green` or
`blocked — N issue(s)`.
