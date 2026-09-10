# Skill review rubric

100 points over six dimensions, weighted by what actually goes wrong here. Score with
evidence — `file:line` and the offending text — or don't score it. Findings map to
High / Medium / Low at the bottom.

Run `python3 .claude/skills/_meta/scripts/check-skills.py` first. It settles dimensions 2
and 4 mechanically; spend the reading time on 1, 3 and 5.

## 1. Routing contract — the description (30)

The description is the whole API. It is loaded in every session, and it is the only thing
that decides whether the body is ever read.

- [ ] Opens by saying what the skill **governs**, in a clause a matcher can hit (6)
- [ ] Literal trigger phrases in quotes — what a user types, plus error strings and paths (8)
- [ ] Two or more negatives that **name the sibling** they redirect to (8)
- [ ] The nearest neighbour's description carries the reciprocal negative (4)
- [ ] 500–1000 bytes, one paragraph, quoted if it contains a colon and a space (4)

Then run the routing test — in a fresh session, *"when would you use the `<name>` skill?"* A
missed trigger, or a paraphrase that reaches past the boundary, is a High finding here
whatever the checklist says.

## 2. Truth (25)

The most common defect in this directory by a wide margin: text adapted from a much larger
repo, describing machinery phiuto does not have.

- [ ] Every path, command, file and skill it names exists (the checker settles this) (8)
- [ ] Nothing implies a backend, a database, tests, i18n, multi-tenancy, a second app, or a
      branch other than `main` — none of those exist here (7)
- [ ] Commands are quoted exactly as they run, from the right directory (5)
- [ ] Authority stays where it lives — `identity/` for product and architecture,
      `docs/SUPPLY-CHAIN.md` for the guard's rationale, `README.md` for setup. A skill that
      points at the authority beats a skill that paraphrases it (5)

## 3. Token efficiency (20)

- [ ] Description within budget, and dense — no filler clause that matches nothing (6)
- [ ] Body says nothing Claude already knows about Next.js, React, git or bash (5)
- [ ] No table that restates the paragraph above it, and no heading with one line under it (4)
- [ ] Deterministic, repeatable checks are a script that gets run, not prose that gets read (3)
- [ ] Nothing duplicated from another skill, a command, or `CLAUDE.md` — reference it (2)

## 4. Structure (10)

- [ ] Frontmatter is exactly `name` plus `description`; `name` equals the directory (4)
- [ ] SKILL.md under ~250 lines; past that, split into `references/` (3)
- [ ] References one level deep, linked from SKILL.md, no orphans (2)
- [ ] No dated or "as of" phrasing that will quietly go stale (1)

## 5. Boundaries (10)

- [ ] No other skill's description overlaps enough that a person could not say which one
      should fire (5)
- [ ] Where two skills legitimately meet, both say where the seam is (3)
- [ ] It does not restate a plugin skill's generic content — only what is local (2)

## 6. Guardrails (5)

Only if the skill touches a risk surface. Full marks and a note if it does not.

- [ ] Edits under `tools/guard/`, `.githooks/` or `.github/workflows/` say that
      `tools/guard/SHA256SUMS` must be regenerated, or CI's tamper check goes red (2)
- [ ] Anything near `frontend/package.json` defers to `pipeline-dependency-freeze` rather
      than deciding for itself (1)
- [ ] Anything near git says staging and committing are the user's call, and never
      branches (1)
- [ ] It points at `.claude/hard-stop-paths.json` rather than restating a path list that
      will drift out of sync (1)

## Score, grade, priority

| Score | Read as |
|---|---|
| 90+ | Fine. Leave it alone |
| 75–89 | Works; fix the Medium items next time you are in the file |
| 60–74 | Do not trust its routing yet |
| < 60 | The contract or the facts are broken — fix before relying on it |

**High** — anything in dimension 1 or 2, or a guardrail stated wrongly rather than merely
omitted. These misroute work or teach something false.
**Medium** — token bloat, a missing structural piece, a soft boundary overlap.
**Low** — wording, ordering, an optional cross-reference.

Report worst-first, each finding with `file:line`, the current text and the replacement.
Apply on approval, then re-run the checker.
