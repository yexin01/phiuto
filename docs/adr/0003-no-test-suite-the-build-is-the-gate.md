# ADR-0003 — No test suite: the green production build is the gate, and it has been wrong three times

**Status:** Accepted
**Date:** 2026-09-10 (documents a decision pre-dating this ADR; the mitigations are dated below)

## Context

The verification loop for this repo is, in full:

```bash
cd frontend && npm run typecheck && npm run lint && npm run build
bash tools/guard/guard.sh staged        # repo root, before any commit
```

There is no `test` script in [`../../frontend/package.json`](../../frontend/package.json), no test
runner in either dependency list, and no test directory. **A green production build is the gate.**

The gate has shipped three distinct defect classes. All three passed `typecheck`, `lint` and
`build` with no warning:

1. **A sticky masthead with zero travel.** `layout.tsx` wrapped the sticky `Nav` in a `<header>`
   whose box was only as tall as the bar itself. A sticky child inside a parent with no spare
   height has nowhere to stick, so the masthead scrolled away after ~67px on every route. The
   defect is a *computed box height*; no source-text check can see it.
2. **One unterminated `/*` in `frontend/src/app/globals.css`** swallowed every rule up to the next
   `*/` — four rules, including the marquee animation. The stylesheet was still **valid CSS**, so
   the build compiled green and said nothing. It was found by grepping the *compiled*
   `.next/static/css/*.css` for a rule that should have been there.
3. **28 dead interactive states and one reduced-motion accessibility bug** (shipped 2026-09-09):
   conditional CSS rules inside `@media` blocks or on `:hover`/`:focus` that can never win, because
   the element carries an unconditional inline style setting the same property. `display: flex` in
   JSX and `display: none` in a media query are both perfectly valid, and nothing in the toolchain
   compares them.

The common shape is the point: **each defect is a property of the artifact, not of the source.**
`tsc` reads types, `eslint` reads source text, `next build` reports whether compilation succeeded.
None of the three measures the result. A conventional unit-test suite would have caught none of
these either — #2 lives in CSS, #1 in computed layout, #3 in cascade precedence — because the site
has almost no logic to unit-test. The only pure functions are `pageMetadata()` and the sitemap's
priority map.

## Decision

**No test suite.** The gate stays `typecheck` + `lint` + `build` + the guard, and it is explicitly
**not trusted on its own.** Instead each observed defect class gets a named mechanism that reads
the shipped artifact rather than the source, and each states what it does not cover:

| Defect class | Mechanism | Reads | Runs |
|---|---|---|---|
| unterminated `/*` in `globals.css` | `.claude/hooks/site-sanity.sh` — `awk` counts `/*` against `*/`, warns and never blocks | source, at the moment of the edit | PostToolUse hook, every edit to that one file |
| the same, full-run | `/checks` site sanity #1 — the identical `awk` count, so hook and command can never disagree | source | when someone runs `/checks` |
| dead conditional CSS | [`../../tools/guard/check-dead-css.mjs`](../../tools/guard/check-dead-css.mjs) — parses compiled CSS, matches conditional rules against inline styles | `.next/static/css/*.css` + `.next/server/app/*.html` | `/checks` #5, after a build |
| zero-travel sticky, real overflow, reduced motion, keyboard order | `.claude/agents/render-auditor.md` — builds, serves on port 3000, drives Playwright, reads computed styles | the rendered page | dispatched by `/review` when the diff touches `layout.tsx`, `globals.css`, `Nav.tsx`, or adds sticky/animation/overflow/dialog behaviour |
| copy that contradicts `identity/01`–`02`, or contradicts itself | `.claude/agents/copy-auditor.md` — grep counts, never impressions | prerendered `.next/server/app/*.html` | dispatched by `/review` on a copy-path diff or a stated pivot |
| orphaned components, dead internal links, sitemap drift | `/checks` site sanity #2, #3, #4 | source + `next.config.ts` | when someone runs `/checks` |
| prose pointing at files that no longer exist | [`../../tools/checks/check-doc-links.mjs`](../../tools/checks/check-doc-links.mjs) — added 2026-09-10 after the `identify/` → `identity/` rename broke 19 references | markdown and backticked paths, with `.claude/` named explicitly | on demand |

The rule this table encodes, and the one to apply to any defect that is not in it: **ask "would a
green build have caught this?" — if yes, it is the build's job; if no, it needs a mechanism that
reads the artifact.**

## Alternatives considered

**Vitest or Jest, plus Playwright for the browser class.** Rejected, and this is the alternative
that keeps coming back. Three independent costs. *(a)* It is a dependency decision, refused by
ADR-0001 — and not a small one: Playwright is an npm surface plus a browser binary per platform.
*(b)* It needs a `test` script key in `frontend/package.json`, and only
`{dev, build, start, lint, typecheck}` are permitted, enforced at pre-commit, pre-push and CI
(ADR-0004) — so the manifest edit is itself a guarded change. *(c)* It has to run somewhere to be
worth anything, and **CI here reports rather than gates**: private repo on a Free plan means no
required status checks, and Vercel deploys on push regardless of CI (residual risk 1 in
[`../SUPPLY-CHAIN.md`](../SUPPLY-CHAIN.md)). A red suite would stop nothing by itself. What such a
suite would genuinely add over the table above is *repeatability without a human* — which is real,
and is the argument that will eventually win. It has not won yet.

**Snapshot tests over the prerendered HTML.** Rejected. On a marketing site every copy edit changes
every snapshot, so review degrades to "accept all" within a week — and it would have caught none of
the three incidents, since all three are invisible in the HTML text.

**Type-only confidence: strict TypeScript plus `eslint-config-next` is enough.** Rejected by
evidence. All three defects type-checked and linted clean. `tsc` cannot express "this sticky element
has travel" or "this media query outranks that inline style".

**A hosted visual-regression service.** Rejected: a paid third party in the deploy path, a service
credential to manage, and a per-commit network dependency — for a two-page site whose visual
contract is a handful of px values. It is also the wrong shape for #2 and #3, which are best caught
by reading the compiled asset, not a screenshot of it.

## Consequences

**Good:**

- The gate is seconds long, needs no dependency, and every mechanism above is Node built-ins, `awk`
  or `grep` — `check-dead-css.mjs` runs in ~0.06s and is hash-protected in `tools/guard/SHA256SUMS`.
- The mechanisms read the *shipped artifact*, which is where all three defects were actually visible.
  That is a better fit for this repo than any amount of unit testing.
- Each mechanism states its own limits in its header (`check-dead-css.mjs`: *"Do not read a green
  run as 'the page is fine' — it means exactly one bug class is absent"*). Nothing here pretends to
  be a safety net.

**Bad / watch out for — this is the repo's largest standing risk, and the honest version is:**

- **Almost none of it is automatic.** CI runs `typecheck`, `lint`, `build`, the guard, the cooldown,
  the signature check, the bundle-host diff and the audits — it runs **neither** site sanity **nor**
  `check-dead-css.mjs`. The `globals.css` hook is the only mechanism that fires without being asked,
  and it covers one file and one defect class, and it deliberately warns rather than blocks.
  Everything else runs when a person remembers to type `/checks` or `/review`.
- **Most of the checkers only run under Claude Code.** `site-sanity.sh`, the `/checks` command and
  both auditor agents live under `.claude/`, which ships since ADR-0007 — but they are dispatched by
  hooks and slash commands, so any non-Claude agent still gets the build gate and nothing else.
  Before ADR-0007 they were not in the repository at all.
- Until 2026-09-10 the two auditor agents had **no entry point at all** — nothing dispatched them and
  neither appeared in the harness's own instructions. They were wired into `/review` that day. That
  is the failure mode to expect from a hand-built net: a mechanism that exists, works, and is never
  invoked is worth what a mechanism that does not exist is worth.
- **The next defect class will be a fourth thing nobody wrote a checker for**, and it will look
  exactly like these three: green typecheck, green lint, green build, visible only in the artifact.
  Two checkers were added in a single day this week (`check-dead-css.mjs`, `check-doc-links.mjs`),
  which is evidence about the rate at which this list is still growing, not evidence that it is done.
- This ADR is **not** an argument that tests are wrong. It is a statement that the first test costs a
  dependency and a manifest change, and that the cost has so far been judged higher than the benefit
  on a two-page static site. It **does not extend to the backend** in `identity/12`–`14`: that is a
  Python service with real logic, budgets and state machines, `identity/13` already defines
  acceptance tests per goal, and it will need a real suite. Do not cite this ADR there.

## Key files

- [`../../frontend/package.json`](../../frontend/package.json) — five script keys, no `test`
- [`../../tools/guard/check-dead-css.mjs`](../../tools/guard/check-dead-css.mjs) — the compiled-CSS checker, and the model for this repo's voice
- [`../../tools/checks/check-doc-links.mjs`](../../tools/checks/check-doc-links.mjs) — prose-to-file checker; names `.claude/` explicitly because a gitignore-aware grep cannot
- `.claude/hooks/site-sanity.sh` · `.claude/commands/checks.md` · `.claude/agents/render-auditor.md` · `.claude/agents/copy-auditor.md` — machine-local (ADR-0005)
- [`../SUPPLY-CHAIN.md`](../SUPPLY-CHAIN.md) — residual risk 1: why CI cannot be the gate here
