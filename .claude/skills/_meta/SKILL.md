---
name: _meta
description: 'Authoring and reviewing phiuto''s own Claude skills. Fires on "add a skill for X", "create a new skill", "review this skill", "audit the <name> skill", "why does this skill never fire", and on deciding whether guidance belongs in a skill, a command, an agent, a hook or CLAUDE.md. Carries the local contract (one directory per skill, frontmatter is exactly name plus description, .claude/skills/ is committed and shared with the team), the description house style, references/skill-rubric.md, and scripts/check-skills.py, which verifies it. Not another repo''s or a plugin''s skills, and not reviewing site code (eng-senior-standards).'
---

# Authoring and reviewing phiuto's skills

Writing a skill and reviewing one are the same job at two moments, so they live in one
place. Everything below is the local contract — the general shape of a skill is
`superpowers:writing-skills`, and is not repeated here.

## The contract

- One directory per skill, `.claude/skills/<name>/SKILL.md`. Claude Code discovers it by
  walking the tree. There is no registry to wire and no manifest to update.
- **Frontmatter is exactly two keys, `name` and `description`.** No version, no metadata,
  no tool list. A third key is a defect, not a preference.
- **`name` must equal the directory name.** The directory is the identity.
- **`.claude/skills/` IS committed.** These skills ship to the whole team, so write for a
  teammate reading them on another machine: no absolute paths, no assumption that the
  reader is the person who wrote them. Runtime scratch (`logs/`, `agent-sessions/`,
  `.audit.log`, `settings*.json`, `.*-approved`) stays machine-local — `.gitignore` is the
  enforced list. `.claude/skills/graphify/` is deliberately excluded.
- **The description is the only part that is always loaded.** It sits in every session
  whether the skill fires or not; the body loads only on invoke. Optimise the description
  for routing and for bytes; put everything else in the body, where it is free until needed.
- Optional `references/<topic>.md`, exactly one level deep, linked from SKILL.md. Optional
  `scripts/` for something deterministic and re-runnable.

## The namespace

Eight skills. A new one has to earn a slot that none of these already own:

- `phiuto-site-patterns` — repo orientation, read before touching `frontend/`
- `eng-senior-standards` — the quality lens, while writing and before calling it done
- `eng-multi-agent-coordination` — concurrent Claude sessions on the same working tree
- `pipeline-commit-guard` — the pre-commit pass, prepares a commit and asks
- `pipeline-supply-chain-guard` — operating `tools/guard/`, reading a block
- `pipeline-dependency-freeze` — whether phiuto may gain an npm dependency
- `pipeline-deploy-vercel` — deploy and build-failure triage
- `_meta` — this one

Alongside them: the read-only review agents in `.claude/agents/` (see that directory's
`README.md` for which one owns which surface), three commands (`/checks`, `/review`,
`/orchestrate`), and the hooks in `.claude/hooks/`.

## Skill, command, agent, hook, or CLAUDE.md

Cheapest thing that works, and only one of them:

- **Skill** — procedural knowledge Claude should apply when a situation arises, without
  being asked. The default.
- **Command** (`.claude/commands/<name>.md`) — a fixed sequence the user wants to trigger by
  name. Keep it thin; if it needs judgement it is a skill the command dispatches.
- **Agent** (`.claude/agents/<name>.md`) — a read-only pass over a finished diff that wants
  its own context window, uncontaminated by the work that produced the diff.
- **Hook** (`.claude/hooks/*.sh`) — a rule that must hold whether or not Claude cooperates.
  Anything a session could talk itself out of belongs here, not in prose.
- **CLAUDE.md** — the handful of lines that must be true in *every* session. It is loaded
  always and in full, so the bar is much higher than for a skill description.

A skill that only ever gets used when the user types its name should have been a command. A
rule that matters even when it is inconvenient should have been a hook.

## Writing the description

The house style here is one dense paragraph, roughly 500 to 1000 bytes, in this order:

1. **What the skill governs**, in a clause — not "this skill should be used when".
2. **Literal trigger phrases in quotes** — the words the user actually types, plus the
   error strings and file paths that should pull it in.
3. **Negatives that name the sibling** — "Not for X (`other-skill`)". Two or more. This is
   what stops neighbours from firing on each other.

Worked example, from `pipeline-dependency-freeze`:

> Governs whether phiuto gains an npm dependency, and fires the moment someone reaches for a
> library — "let's use framer-motion", "npm i clsx", "add tailwind" … Not for the mechanics of
> the guard or a commit it already blocked — that is `pipeline-supply-chain-guard`.

It works because a matcher can hit it three ways (topic, verbatim phrase, package name) and
because the one skill it could be confused with is named in the exclusion.

The weak version of the same skill would be *"Use this when working with dependencies."* No
phrases to match, no boundary, so it either never fires or fires on everything.

**Quote the value if it contains a colon followed by a space** — `description: Run the checks: fast`
is ambiguous YAML. Single-quote it (and double the apostrophes) or reword.

**The one honest routing test:** in a fresh session ask *"when would you use the `<name>`
skill?"* The paraphrase you get back is what the matcher sees. If it misses a trigger, add
the words. If it generalises past the boundary, add a negative. Two or three rounds.

## Adding a skill

1. Confirm no existing skill owns the slot, and that it is a skill rather than a command,
   an agent, or a hook.
2. `mkdir .claude/skills/<name>` and write `SKILL.md` — frontmatter, then the body.
3. Body first, description last. You cannot write good triggers for content you have not
   written yet.
4. Add the reciprocal negative to the neighbouring skill's description. Boundaries are
   two-sided; a one-sided exclusion still misroutes half the time.
5. Run the checker, then the routing test above.

## Reviewing a skill

Read `SKILL.md` and everything it links, score it against
[references/skill-rubric.md](references/skill-rubric.md), then report findings worst-first,
each with a `file:line`, the current text, and the replacement. Fix in place on approval —
there is no plan file and no separate executor; one person maintains this and the round trip
cost more than it caught.

Two failures are worth looking for before the rubric:

- **Imported text.** Most of these skills were adapted from a much larger repo. Anything
  describing a backend, a database, tests, i18n, a `dev` branch or a second app is residue.
  The checker catches the paths and the skill names; the prose around them needs eyes.
- **Narration.** A skill that describes a procedure the harness could just run is a skill
  that will be skipped. Prefer the exact command over the paragraph explaining it.

## The checker

```bash
python3 .claude/skills/_meta/scripts/check-skills.py
```

Stdlib only, no network, no model call. Errors (exit 1) — frontmatter that is not exactly
`name` plus `description`, a name that does not match its directory, a dead relative link, a
path under `backend/`, `supabase/`, `src/` or another tree that does not exist here, a
citation of the withdrawn `docs/backend/IMPLEMENTATION-PLAN.md`, or a reference to a deleted
skill. Warnings — an over-budget or ambiguously quoted description, a reference nested more
than one level deep, a repo path in prose that does not resolve. It also prints the running
total of always-loaded description bytes, which is the number to keep an eye on.

Run it after any edit under `.claude/skills/`. It is the only automated check on this
directory — CI does not yet run it, so running it by hand before a commit is the gate.

## What this repo deliberately does not do

- **No eval fixtures.** The per-skill `evals/*.json` harness was deleted: it only ever
  checked JSON shape, never routing, and at eight skills the fixtures cost
  more to maintain than they caught. The routing test above is the real one.
- **No version field in frontmatter.** Two keys, that is all.
- **No skill index to keep in sync.** Skills are discovered from the directory tree.
