# ADR-0006 — The v1.0 backend implementation plan is withdrawn; `identity/12`–`14` is the authority

**Status:** Accepted — this ADR records a withdrawal. The plan it withdraws is **Superseded**.
**Date:** 2026-09-10 (documents a withdrawal made 2026-09-09)

## Context

`docs/backend/IMPLEMENTATION-PLAN.md` v1.0 (2026-09-08, ~335 KB) was a complete backend
specification, and a serious one: an architecture designed from four independent proposals scored by
three judges, then attacked in two adversarial review rounds, 213 raw findings reduced to 69 verified
and 61 applied, with a technical editor reconciling the sections afterwards. It opened by declaring
itself standalone — *"no earlier document is normative, and a team with no other context can execute
it."*

It was written for the **pre-pivot procurement / supplier-discovery product**. On 2026-09-08 the
identity set pivoted to sales scouting (`identity/01` and `identity/02` v2.x, *"Every seller deserves
a scout"*), and the kickoff and engineering-review decisions for the actual build landed in
`identity/13-architecture-phase-1-goals.md`. The plan could not build the new product, and the
mismatch was structural rather than editorial. Six specifics, each verifiable in the archived file:

- It defines Phiuto as *"goal-driven data acquisition"* and delivers against a `supplier.v1` record
  schema. Its `goal` table declares `goal_type text not null default 'supplier'` with a
  **single-value CHECK** — the schema cannot express a sales-lead goal at all.
- It has no company, person, role, signal or lead table. The *person* half of a lead — which the
  pivoted identity says **is** the product — has nowhere to live.
- The word "seller" does not appear in it. "Supplier" appears 33 times.
- It carries the pre-v2.1 loop order (Evaluate before Verify); the set fixed this to **Verify before
  Evaluate** on 2026-09-08, so that the evaluator judges verified fields.
- Its stack — DBOS on Supabase/Fly, Claude via AWS Bedrock — contradicts `identity/13` §2's kickoff
  decisions: **Postgres single store, a custom single-leader scheduler with worker-claimed tasks,
  Claude primary with providers swappable.**
- Its authority claim is false for this repository. `identity/00-README.md` is the source of truth;
  a spec that contradicts it is the thing that is wrong.

## Decision

1. **The plan is withdrawn.** `docs/backend/IMPLEMENTATION-PLAN.md` is now a short stub that says so
   and points at what is live. The full v1.0 body is preserved **verbatim** at
   [`../backend/archive/IMPLEMENTATION-PLAN-v1.0-procurement.md`](../backend/archive/IMPLEMENTATION-PLAN-v1.0-procurement.md),
   for reference only.
2. **Authority for the backend is the identity set**, and it is split by question:
   `identity/12-engineering-architecture.md` for data contracts, execution model, state machines,
   security and personal-data machinery; `identity/13-architecture-phase-1-goals.md` for what gets
   built first, in what order, to what standard (AP1); `identity/14-search-engine-design.md` for what
   the engine actually does — tools, pipeline archetypes, the Lead Dossier.
3. **Never cite the stub path.** `docs/backend/IMPLEMENTATION-PLAN.md` has a live-looking name, and a
   citation of it reads to any stranger as the plan of record. This is a standing rule in the
   harness's authority line; it is recorded here because that file is gitignored (ADR-0005) and the
   rule therefore had no committed home.
4. **Two things were carried forward before archiving**, and only two: the constraint → enforcement
   table (every non-negotiable names the mechanism that enforces it, and the mechanism goes in the
   acceptance test) and the ADR register discipline. Both now live in `identity/13` §13.
5. **DBOS + Supabase/Fly + Bedrock is a dead stack for this repo.** Do not resurrect a decision from
   the archive because it is argued more thoroughly than its replacement. Thoroughness is what made
   the document dangerous, not what makes it right.

## Alternatives considered

**Delete the plan.** Rejected. It holds real work, and — more usefully — it is the only place the
reasoning for the *rejected* stack survives. Deleting it loses the answer to "why not DBOS, why not
Bedrock, why not `supplier.v1`" for the next person who proposes one of them, which is exactly the
question a decision log exists to answer.

**Leave the file in place with a banner at the top and no stub.** Rejected, on retrieval behaviour
rather than principle. A 335 KB body remains the top hit for any grep or retrieval over `docs/` —
search for "budget", "goal" or "provenance" and it wins on sheer mass — and a reader (human or
agent) who lands on a matching section three hundred lines down never sees the banner. Replacing the
body with a stub is the only version that actually removes it from retrieval while keeping the path
answering the question at the place the question is asked.

**Rewrite it for the pivot.** Rejected. The contradictions are in the schema, the loop order and the
stack, not in the prose: the `goal_type` CHECK, the missing person/company/signal tables, Verify
before Evaluate, and three infrastructure choices are each a rewrite rather than an edit. By then
`identity/12`–`14` had already been written against the pivoted product, so a rewrite would have
produced **two normative specs** — the failure mode `identity/00-README.md` names in its own words:
*"either the artifact is wrong or these docs need updating — don't let both versions live."*

**Move it out of the repository entirely (a gist, a drive folder, a deleted branch).** Rejected. The
archive path is doing work as evidence, and a register that cannot show what it rejected is not a
record, it is an assertion. The cost of keeping it — a large document in `docs/` that must never be
mistaken for policy — is what item 3 above and this ADR exist to pay.

## Consequences

**Good:**

- One authority for the backend, split by question, with no second normative document.
- The rejected stack survives with its reasoning intact, so "why not DBOS?" is answerable from the
  repository rather than from memory.
- The stub answers the question at the path where somebody will look for it, instead of 404-ing and
  sending them to the archive by accident.

**Bad / watch out for:**

- **The stub still has a live-looking path, and the archive is still 335 KB of confident prose in
  `docs/`.** The only things standing between it and a confused reader are its *"for reference only"*
  line and this ADR. An untrusted retrieval over `docs/` will keep returning it.
- The archive numbers its own decisions **ADR-001…ADR-015** for that dead stack, and one of its
  open questions reserves **0016** by name — a pooler-settings file, in this directory, in this
  four-digit format. Those numbers are
  dead with it and **must never be carried into `docs/adr/`** — otherwise `ADR-003` means two
  different things in one repository. See this directory's [README](README.md).
- **`identity/13` §13 says the inline registers in `13` §2 and `12` §13.1 migrate to `docs/adr/` at
  M0. That has not happened.** This directory exists but holds only the six site-level decisions, so
  until M0 a backend decision has two homes — and the backend build (~18–20 weeks, 2–3 engineers, not
  started) is where the volume of decisions will come from.
- **Nothing enforces rule 3.** The prohibition on citing the stub lives in prose in the harness and
  in this file; no check greps `docs/` and `identity/` for a citation of that path. A one-line grep
  would close it. This ADR does not add it, and says so rather than implying coverage it lacks.
- Anything written today should assume the backend **does not exist** — no database, no API, no auth,
  no queue. Where a convention will obviously have to extend to it, say so in a line (as ADR-0001
  does about a Python dependency tree, and ADR-0003 about a real test suite) rather than designing
  for it now.

## Key files

- [`../backend/IMPLEMENTATION-PLAN.md`](../backend/IMPLEMENTATION-PLAN.md) — the stub: what was withdrawn, why, and what is live instead. **Never cite it as a plan.**
- [`../backend/archive/IMPLEMENTATION-PLAN-v1.0-procurement.md`](../backend/archive/IMPLEMENTATION-PLAN-v1.0-procurement.md) — the withdrawn v1.0, verbatim, reference only
- `identity/12-engineering-architecture.md` — data contracts, execution model, security floor
- `identity/13-architecture-phase-1-goals.md` — the build brief; §2 the kickoff decisions, §13 enforcement + the ADR register discipline
- `identity/14-search-engine-design.md` — what the engine does
- `identity/00-README.md` — the index, and the rule that it is the source of truth
