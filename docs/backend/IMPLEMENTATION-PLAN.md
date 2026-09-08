# Phiuto backend — implementation plan

**SUPERSEDED STUB. Do not build from this path.**

The previous contents (v1.0, 2026-09-08, ~335 KB) specified the backend for the **pre-pivot procurement / supplier-discovery product** and are withdrawn. They are preserved at
[`archive/IMPLEMENTATION-PLAN-v1.0-procurement.md`](archive/IMPLEMENTATION-PLAN-v1.0-procurement.md) for reference only.

**Why it was withdrawn.** It cannot build the current product, and its authority claim conflicts with the identity set:

- It defines Phiuto as *"goal-driven data acquisition"* and delivers against a `supplier.v1` record schema. Its `goal` table declares `goal_type text not null default 'supplier'` with a **single-value CHECK** — the schema cannot express a sales-lead goal.
- It has no company, person, role, signal or lead table. The person half of a lead — which the pivoted identity says *is* the product — has nowhere to live.
- The word "seller" does not appear in it; "supplier" appears 27 times.
- It carries the pre-v2.1 loop order (Evaluates before Verifies); the set fixed this to **Verify before Evaluate** on 2026-09-08.
- Its stack (DBOS on Supabase/Fly, Claude via Bedrock) contradicts the kickoff decisions in `identify/13-architecture-phase-1-goals.md` §2: **Postgres single store, custom single-leader scheduler with worker-claimed tasks, Claude primary with swappable providers.**
- It opened with *"no earlier document is normative"*. That is not true of this repository: `identify/00-README.md` is the source of truth, and a spec that contradicts it is the thing that is wrong.

**What is live instead:**

| For | Read |
|---|---|
| Data contracts, execution model, state machines, security and personal-data machinery, build slices | [`identify/12-engineering-architecture.md`](../../identify/12-engineering-architecture.md) |
| What gets built first, in what order, to what standard (AP1) | [`identify/13-architecture-phase-1-goals.md`](../../identify/13-architecture-phase-1-goals.md) |
| What the engine actually does — tools, pipeline archetypes, the Lead Dossier | [`identify/14-search-engine-design.md`](../../identify/14-search-engine-design.md) |

**Carried forward before archiving:** the six non-negotiables (as an enforcement table mapping each of `03`'s constraints to the mechanism that enforces it) and the ADR register discipline now live in `identify/13-architecture-phase-1-goals.md` §13.
