---
description: phiuto — read-only review of a diff. phiuto-reviewer always; copy-auditor and render-auditor when the diff touches their surface. Verdicts merge worst-of.
argument-hint: "[branch|<ref>] — omit for uncommitted + staged changes"
---

Input (optional):

```
$ARGUMENTS
```

## 1. Scope

- empty or `changes` → `git diff HEAD` (uncommitted + staged). **The default.**
- `branch` → `git diff main...HEAD`. `main` is the only branch, so if HEAD *is* main this is empty:
  fall back to `git diff HEAD` and say so.
- a ref or range (`feda90c`, `feda90c..HEAD`) → use as given.

Empty resolved diff → `No changes — nothing to review.` and stop. Do not dispatch anything.

## 2. Select the agents

Three exist — `phiuto-reviewer`, `copy-auditor`, `render-auditor`. Their lanes are stated in their
own frontmatter `description` and in `.claude/agents/README.md`; read those rather than guessing,
and **never invent a fourth**.

Compute the selection mechanically from the resolved scope:

```bash
RANGE=HEAD                                  # or the range resolved in §1 — all three greps read it
FILES=$(git diff --name-only "$RANGE")
printf '%s\n' "$FILES" | grep -E 'frontend/src/(lib/(site|content)\.ts|app/(page\.tsx|product/page\.tsx))' && echo '→ copy-auditor'
printf '%s\n' "$FILES" | grep -E 'frontend/src/(app/(layout\.tsx|globals\.css)|components/Nav\.tsx)' && echo '→ render-auditor'
git diff "$RANGE" -- frontend/src | grep -E '^\+[^+].*(sticky|@keyframes|animation|transition|overflow|data-proof|mk-|minmax\(|prefers-reduced-motion|aria-modal|role="dialog")' && echo '→ render-auditor (behaviour)'
```

`^\+[^+]` not `^\+`, so a `+++ b/<path>` header carrying one of those words in the filename cannot
select an agent on its own. Read the matched lines; the third grep's exit status is the signal, so
never pipe it into `head` — that reports `head`'s status, not `grep`'s.

| Agent | Selected when |
|---|---|
| `phiuto-reviewer` | **always.** It owns the build gate, HARD STOPs, the supply-chain surface, the route-table (ADR-0020) / scout-first CTA / no-forms product rules, SEO and secrets. |
| `copy-auditor` | the diff touches `frontend/src/lib/site.ts`, `lib/content.ts`, `app/page.tsx`, `app/product/page.tsx`, or a copy-heavy component — and after any positioning pivot, whether or not a path matched. |
| `render-auditor` | the diff touches `frontend/src/app/layout.tsx`, `app/globals.css`, `components/Nav.tsx`, or adds sticky / animation / overflow / dialog behaviour anywhere (the third grep). Also before a deploy. |

Two calls the greps cannot make, so make them explicitly and show your working:

- **"copy-heavy component"** — added or changed *prose in JSX text*, not props or identifiers. A
  `fontSize` tweak in a copy component such as `ProcessFlow.tsx` is not copy; a changed sentence in it is.
- **"a pivot"** — the user says the positioning moved. Path matching cannot see that.

**State the selection before dispatching**, one line per agent with the file or pattern that
selected it, plus the agents you skipped and why. A wrong selection is cheap to correct at that
moment and expensive afterwards; the whole point of printing it is that the user can say "also run
render-auditor" before the tokens are spent. An explicit request in `$ARGUMENTS` overrides the greps
in both directions.

## 3. Dispatch — two waves

One `frontend/.next/` and one port 3000 mean two agents cannot build at the same time. So:

**Wave 1 — `phiuto-reviewer` alone.** It runs `npm run typecheck && npm run lint && npm run build`
for real. A red build ends the run: return its 🛑 and dispatch nothing else, because every check the
auditors run reads `.next/`, which is now absent or stale.

**Wave 2 — every other selected agent, in parallel**, in a single message with one `Agent` call
each. Include in each dispatch prompt:

> `phiuto-reviewer` has already produced a green build in `frontend/.next`. Run the staleness check
> from `.claude/agents/_shared/build-and-serve.md` §2 and **skip the rebuild** if it is clean. Port
> 3000 is yours if you need it; tear it down before you report.

That instruction is what makes wave 2 safe to parallelise — without it `render-auditor` rebuilds
unconditionally while `copy-auditor` is reading `.next/server/app/*.html`, and the reader gets a
half-written file. If two agents' reports disagree about what shipped, that is the race: re-run
them one at a time before believing either.

Gates, tiers and verdict lines live in the agents and in
[`_shared/severity-format.md`](../agents/_shared/severity-format.md); evidence discipline lives in
[`_shared/verify-before-report.md`](../agents/_shared/verify-before-report.md).
**Do not restate any of them here** — a second copy of a rubric drifts, and the agents are what runs.

All three are **read-only**. They report and stop: no edit, no `git add`, no commit, no branch. A 🛑
that is a *product decision* — a third route, a form, a CTA that is not LinkedIn, a new tagline, a
first-party metric — is addressed to the human as a decision, never fixed by an agent and never
softened by this command.

## 4. Merge the verdicts — worst-of

Keep each agent's report intact, in wave order, with its own verdict line. Then add one run-level
line above them:

- **worst-of, never an average.** Precedence `🛑 BLOCKED` > `⚠️ FIX FIRST (N)` > `✅ READY`. One
  agent's 🛑 is the run's 🛑 even if the other two are green — the lanes are near-disjoint, so a
  clean report from one says almost nothing about another's surface.
- `N` in `⚠️ FIX FIRST (N)` is the **sum** of ⚠️ findings across agents.
- Name which agent produced the worst verdict, so the reader knows where to look.
- Do not collapse, re-tier, dedupe or re-summarise the per-agent findings. If two agents report the
  same thing, keep both and say so. One duplicate is expected by design — phiuto-reviewer's Gate 3
  and copy-auditor's Check 6 both police the route-table / no-forms / scout-first-CTA rules. Any *other*
  duplicate means a lane boundary drifted and is worth a line of its own.

## 5. Return

The run-level verdict line, then each agent's report verbatim. `eng-senior-standards` is the same
failure space at a different moment (while writing); this command is the fresh-eyes pass over a
finished diff.
