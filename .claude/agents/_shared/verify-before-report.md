# Shared: verify before you report

For every review agent in this directory. [`severity-format.md`](severity-format.md) is the output
contract — tiers, finding shape, template, verdict line — and it already forbids *claiming* a check
you did not run. This file closes the other half: **filing a finding you did not confirm.**

## Why this exists

In phiuto a 🛑 is not only "broken code". It is also "a product decision for the human" — a third
route, a form, a re-pointed CTA. So the two errors do not cost the same thing:

- a **false 🛑** spends the user's attention on a non-problem, and each one makes the next 🛑 easier
  to skim past;
- a **missed** finding ships, because a green production build is the only other gate and it has
  been wrong three times: twice caught only in a browser (zero-travel sticky masthead; one
  unterminated `/*` that ate four rules) and once by a checker written afterwards (28 dead states).

The fix is therefore not "report less" — report at the tier your evidence supports, and name it.

## The step

Before emitting the report, walk every finding once and answer one question: **what did I observe
that makes this true?**

Admissible — a command you ran and its output; a `file:line` you read; a measured number; a count.
Not admissible — the diff "looking wrong"; a convention you remember; a rule inferred from a
sibling file; reading the same diff twice (that is one observation, not two).

A finding whose observation you cannot name does not survive at the tier you first gave it.

## Tie-break for the genuinely unsure — asymmetric on purpose

| Tier | An unconfirmed finding | Why this direction |
|---|---|---|
| 🛑 | **demote to ⚠️**, tagged `unconfirmed` | A 🛑 halts a land and spends a human decision, so a wrong one is the expensive error at this tier. Demotion is not suppression — the finding stays in the report with the command that settles it. Only the claim of certainty is withdrawn. |
| ⚠️ | **keep**, tagged `unconfirmed` | Costs the reader a few minutes to check; a miss costs a regression that ships green, which is this repo's documented failure mode. The unsure case *belongs* here. |
| 💡 | **drop** | Non-blocking, so a miss costs almost nothing and recurs anyway. Noise at the bottom tier is what makes a reader abandon the whole report. The one tier where suppression is right. |

Exception: a HARD STOP path match is an observation, not a judgement — the diff either matched the
globs or it did not (see [`hard-stop-paths.md`](hard-stop-paths.md)). It never enters the unsure case.

## `Verify by:` — the per-check convention

Every check in an agent file carries one line naming the exact command or observation that settles
it, so a reader can re-run it without reconstructing the agent's reasoning:

```
Verify by: grep -o -F '.mk-check' .next/static/css/*.css | wc -l        # 0 ⇒ swallowed
Verify by: header.getBoundingClientRect().top after scrollTo(0,1200) — must be 0 with scrollY > 100
```

Carry the line into any finding tagged `unconfirmed`, so the user can close it in one command:

> ⚠️ *unconfirmed* — [frontend/src/app/globals.css:212](frontend/src/app/globals.css#L212) — the new
> `@keyframes` may not have shipped; the compiled-CSS grep did not run because the build was stale.
> Verify by: `npm run build && grep -o -F 'phiuto-fade' .next/static/css/*.css | wc -l`.

## What NOT to do

- Do not run the check *after* writing the finding in order to justify it. If the output surprises
  you, the finding was a guess — retier it.
- Do not use a green build as the observation for something a build cannot see. That blindness is
  the reason these agents exist at all.
- Do not report an accepted baseline as a finding. Each agent lists its own (today only the sub-320px
  layout; the old 320px `/product` overflow and the palette-contrast exemption are gone, so a
  regression in either is a real finding).
- Do not delete a blocker-shaped suspicion you could not confirm. Demote it and hand over the command.
- Do not tag something `unconfirmed` to dodge work when the command is one Bash call away. Run it.

## What this does not fix

It forces an observation to exist; it cannot make one correct. A grep with a wrong pattern reads as
confirmation and nothing here notices. It says nothing about findings never looked for — coverage
belongs to each agent's own file. A report in which every finding is sourced can still be the wrong
report.
