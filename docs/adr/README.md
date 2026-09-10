# Architecture decision records

**Started 2026-09-10.** Until this directory existed, phiuto's genuinely contested decisions
lived only as prose imperatives inside `.claude/CLAUDE.md` — *no new npm dependencies*, *there
is no test suite*, *never cite that plan*. That file was gitignored in full until ADR-0007, so those
decisions were **uncommitted, undated and uncitable**, and every alternative that was weighed
and rejected was lost. A rule with no recorded reasoning gets re-litigated by the next reader,
or — worse — quietly dropped by someone who could not tell a decision from a leftover.

These eight records are the decisions that were already in force. Nothing here is new policy.

| # | Title | Status | Date |
|---|---|---|---|
| [0001](0001-no-new-npm-dependencies.md) | No new npm dependencies; the runtime tree is frozen at `next`, `react`, `react-dom` | Accepted | 2026-09-10 (decided 2026-09-09) |
| [0002](0002-two-page-site-linkedin-only-cta.md) | Two pages, one CTA — LinkedIn — and no forms | Accepted | 2026-09-10 (decided 2026-09-09) |
| [0003](0003-no-test-suite-the-build-is-the-gate.md) | No test suite: the green production build is the gate, and it has been wrong three times | Accepted | 2026-09-10 (decided pre-dating this ADR) |
| [0004](0004-supply-chain-guard-in-the-repo.md) | The supply-chain guard lives in this repo, runs in three places, and hashes itself | Accepted | 2026-09-10 (decided 2026-09-09) |
| [0005](0005-claude-harness-gitignored.md) | `.claude/` is gitignored in full; the agent harness is machine-local | **Superseded by 0007** | 2026-09-10 (decided pre-dating this ADR) |
| [0006](0006-withdrawn-backend-implementation-plan.md) | The v1.0 backend implementation plan is withdrawn; `identity/12`–`14` is the authority | Accepted — records a withdrawal | 2026-09-10 (withdrawn 2026-09-09) |
| [0007](0007-claude-harness-partly-committed.md) | The `.claude/` harness is partly committed; runtime state stays machine-local | Accepted — supersedes 0005 | 2026-09-10 |
| [0008](0008-python-backend-toolchain-uv.md) | The Python backend uses `uv`; the interpreter is pinned at 3.13 and `uv.lock` is committed | Accepted | 2026-09-10 |

**Next free number: 0009.** Allocate it here, in the table, before writing the file.

## When an ADR is warranted

Write one when a decision is **contested, consequential and has a real rejected alternative** —
when a competent person could have chosen otherwise and the choice would be expensive to
reverse. If the interesting content is *how* to do something, it is a skill in `.claude/skills/`
(procedure). If it is *how a mechanism works*, it is a doc in `docs/` (mechanism, like
[`../SUPPLY-CHAIN.md`](../SUPPLY-CHAIN.md)). If it is *what the product is*, it belongs in
`identity/` (authority) and nowhere else. An ADR is none of those: it is the decision, its date,
and the alternatives that lost — with **why** each lost, which is the section that carries the
value and the one that is missing from every register that decays into a changelog.

Do not write one for a preference with no loser ("we wrap at 90 columns"), and do not write one
to restate an enforced control — `.claude/hard-stop-paths.json` is the only enforced HARD STOP
list, and a second copy in prose drifts silently.

## Status, and how corrections work

`Accepted` → `Superseded by ADR-NNNN`. **A superseded ADR is never deleted and never rewritten**:
the point of the log is that the reasoning behind a decision survives the decision. Corrections
and later facts go in a dated block at the top of the file, immediately under the date line:

```
> **Update 2026-09-10:** ADR-0004's manifest was found to omit three files. …
```

That way the original reasoning stays legible as what was believed at the time, and the record
shows what changed and when. Editing the body to make a past decision look better-informed than
it was is the one thing this format exists to prevent.

## Where this sits

| Directory | Holds | Authority |
|---|---|---|
| `identity/00`–`14` | product, positioning, architecture, the build brief | **the source of truth**; a page, deck or spec that contradicts it is the thing that is wrong |
| `docs/` | mechanism — guard design, threat model, residual risk | describes what the machinery does and does not stop |
| `docs/adr/` | the decision, its date, its rejected alternatives | why the repo is shaped the way it is |
| `.claude/skills/` | procedure — how to carry a change out safely | committed; see ADR-0007 |

## The backend build will need its own, and this is where they go

`identity/13-architecture-phase-1-goals.md` §13 already mandates this directory: *"Decisions live
in the repository as `docs/adr/NNNN-*.md`, one file per entry, each carrying **Status / Decided /
Review trigger**. Numbers are allocated in `docs/adr/README.md` before a file is written."* It also
records that the inline registers in `13` §2 and `12` §13.1 migrate here at M0. That has not
happened; the eight records above are site-level only.

Two things to get right when it does. First, backend ADRs carry a **review trigger** — the rule
`13` §13 states is that *"a decision without a review trigger is not recorded, it is merely
asserted"*; the site ADRs pre-date that convention and do not have one. Second, the withdrawn
pre-pivot plan preserved at `docs/backend/archive/` numbered its own decisions ADR-001…ADR-015 for
a stack that is dead (ADR-0006), and one of its open questions also reserves **0016** by name — a
pooler-settings file, in this directory, in this four-digit format. **Those numbers must never be
reused or carried into this sequence** — allocate fresh ones from the table above, or `ADR-003` will
mean two different things in one repository and 0016 will name a decision about a store this repo
does not use.

## What this log does not do

It records; it enforces nothing. No hook reads it, no CI step fails when a decision is violated,
and nothing detects an ADR that has gone stale against the code it describes — the freeze in 0001
is enforced by `tools/guard/`, not by 0001. Treat a date on a record as the day someone believed
it, and check the cited paths before acting on one.
