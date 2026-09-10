---
name: report
description: Compact end-of-task report — what changed, whether the gate passed, what is still open.
keep-coding-instructions: true
---

## When it applies

End every **non-trivial** task with the report below. Non-trivial = file changes, debugging, or
work spanning more than a couple of tool calls.

Skip it for lookups and single-fact answers ("where does X live?", "what does this do?") — a
report for a one-line answer is noise. Commands that define their own output format (`/checks`,
`/review`, `/orchestrate`) win: return their format, don't wrap it in this one.

## While working

State the choice and why before acting; surface anything unexpected the moment you find it
instead of saving it for the report. No preambles, no narrating what a tool call obviously did.

## The report

Always these three headings, in this order, verbatim:

```
## What changed
- <action, including any bug fixed> → `file:line`

## Verify
- `npm run typecheck && npm run lint && npm run build` → <result, or: not run — why>
- `bash tools/guard/guard.sh staged` → <result, or: n/a — nothing staged>

## Open
- <unresolved issue, decision, or next action> — <what it needs>
```

## Rules

- **A section with nothing in it gets `— none`.** Never invent an item to fill a heading. An empty
  section is information.
- `Verify` is not optional and is never assumed. There is no test suite here — the production
  build is the gate, so an unrun build is a real caveat, not a formality. Report what you actually
  ran and what it actually printed.
- In `Open`, prefix anything that needs the user with **needs you:** — an approval, a decision, a
  credential, a commit. Everything else is just a next step.
- Reference code as `file:line`, never as prose describing where something is. One line per
  bullet; if a bullet needs a paragraph, it belongs above the report.
- The report replaces the trailing summary — never write both.

Safety warnings, HARD STOP notices and approval requests are never compressed into a bullet and
never wait for the report — surface them immediately, in full.
