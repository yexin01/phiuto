# Ask Phiuto, W0 and W1: Implementation Plan Index

> **For agentic workers:** REQUIRED: read the [execution protocol](2026-10-06-phiuto-superagent-execution-protocol.md) and the [engineering standards](2026-10-06-phiuto-superagent-engineering-standards.md) first. Execute the plans with superpowers:subagent-driven-development **as the protocol adapts it for this repository**: no commits, no worktrees, no branches (the founder lands history), one implementer at a time, snapshot-and-package reviews instead of commit ranges. Where the protocol differs from the skill it wins; where either differs from `CLAUDE.md` or `.claude/CLAUDE.md`, those win. Steps use checkbox (`- [ ]`) syntax. Every task ends in a Checkpoint, not a commit.

**Goal:** Land the dark foundations of "Ask Phiuto" in the live scout: the decisions and documents of wave W0, then wave W1 (knowledge core, backend pure modules, knowledge front door, frontend pure modules and client, frontend dock and browser gate), with automated standards checks, cross-language parity checks and stress suites. After W1 nothing a visitor can see has changed: there is no route, no wiring and no model call, and the build flag is off.

**Architecture:** Three lanes that meet at one wire contract. The backend package `phiuto.agent` (wire, hygiene, actions, answer, chat output net, prompts) consumes the knowledge leaf package `phiuto.knowledge` (sources, claims, handbook, closed answers, retrieval); the frontend `app/scout/agent/` (pure modules and client, then the dock) speaks the same frames. Plan X1 pins both sides to one golden fixture so a change on one side turns a test red on the other; plan S0 enforces the engineering standards mechanically; plans X2 and X3 push the new code to its limits with seeded fuzz, ratio, memory, concurrency and soak tests.

**Tech Stack:** Python 3.13 standard library, pydantic and pytest (already pinned); Next 15.5.25, React 19, TypeScript strict, Node's built-in `node --test`; Python Playwright (already in `backend/uv.lock`). No new dependency, of any kind.

**Spec:** `docs/superpowers/specs/2026-10-06-phiuto-superagent-design.md` (the master; sections 5, 7, 8, 9, 10 and 12), with the backend, knowledge and frontend parts beside it and `2026-10-06-phiuto-superagent-grounding.md` as the evidence record. The recommended defaults F0 to F19 were approved on 2026-10-06 (F19 = no: no confirm gate and no Ctrl/Cmd+K in v1). That approval does NOT cover the launch gates L1 to L13 of master section 6, which stay open.

## The document set

Start here, then read in this order. Each document has one job; nothing is duplicated between them (a second copy drifts).

| Document | Job | Read by |
|---|---|---|
| This index | Entry point: constraints, order, contracts, gates, risks, the exit gate | everyone |
| [Execution protocol](2026-10-06-phiuto-superagent-execution-protocol.md) | How the plans are run: roles, preflight, the task loop, dispatch templates, evidence, escalation, rollback; replaces the skill's commit and worktree steps | the controller; every implementer and reviewer reads the parts that name them |
| [Engineering standards](2026-10-06-phiuto-superagent-engineering-standards.md) | The rules every task obeys and the check that enforces each; the Definition of Done | every implementer and reviewer |
| [Traceability matrix](2026-10-06-phiuto-superagent-traceability-matrix.md) | Every spec requirement row, its wave, its plan task and its pinning test; the W1 gaps; what later waves inherit | the controller, the lane reviewers, the founder |
| [W0 plan](2026-10-06-phiuto-superagent-w0-decisions-and-documents.md) | ADR 0021, the ADR-0003 block, the identity line, proposals and messages | the controller (founder-gated) |
| [K0a plan](2026-10-06-phiuto-superagent-w1a-knowledge-core-k0a.md), [BE0 plan](2026-10-06-phiuto-superagent-w1b-backend-pure-modules-be0.md), [K0 plan](2026-10-06-phiuto-superagent-w1c-knowledge-front-door-k0.md) | The backend lane: knowledge leaf, agent pure modules, knowledge front door | implementers |
| [FE0a plan](2026-10-06-phiuto-superagent-w1d-frontend-pure-and-client-fe0a.md), [FE0b plan](2026-10-06-phiuto-superagent-w1e-frontend-dock-and-browser-fe0b.md) | The frontend lane: pure modules and client, then the dock and the browser gate | implementers |
| [S0 plan](2026-10-06-phiuto-superagent-s0-standards-fitness.md) | The automated standards checks (Python and TypeScript); runs from the first task on | implementers |
| [X1 plan](2026-10-06-phiuto-superagent-x1-wire-and-corpus-parity.md) | Cross-language wire and corpus parity | implementers |
| [X2 plan](2026-10-06-phiuto-superagent-x2-backend-stress.md), [X3 plan](2026-10-06-phiuto-superagent-x3-frontend-stress.md) | Stress, fuzz, resilience and the offline proof for the backend and the frontend | implementers |
| `2026-10-06-phiuto-superagent-PLAN-LOCK.sha256` | SHA-256 of every document above; the controller verifies it before and after the run | the controller |

Plan ids and file names differ because of how the plans were drafted: K0a is `w1a`, BE0 is `w1b`, K0 is `w1c`, FE0a is `w1d`, FE0b is `w1e`. Task ids are written `<plan id>-T<n>` (`K0a-T3`).

## Global Constraints

Exact values from the spec and the repo's rules; every task in every plan includes them.

- **Dependencies.** No new npm or Python dependency (frozen since 2026-09-09; the site's runtime dependencies are exactly `next`, `react` and `react-dom`): no Markdown library, AI SDK, CAPTCHA widget, sanitiser, linter or test plugin.
- **Protected paths.** No task edits a path of `.claude/hard-stop-paths.json` (guard tooling, git hooks, CI workflows, the dependency manifests and lockfiles); this index restates none of them, because a second copy of that list drifts. Never create or touch a `.claude/.*-approved` flag. If a pre-write hook refuses an edit, stop and report BLOCKED; only the controller, after the founder's explicit go-ahead, follows `.claude/APPROVAL-FLOW.md`.
- **Git is read-only.** Allowed: `status`, `diff`, `log`, `show`, `ls-files`, `check-ignore`, `rev-parse`, `grep`, `blame`, `hash-object` (without `-w`). Forbidden, whatever a skill or template says: `add`, `commit`, `rm`, `mv`, `push`, `stash`, `checkout`, `switch`, `restore`, `reset`, `clean`, `apply`, `merge`, `rebase`, `cherry-pick`, `revert`, `tag`, `branch`, `worktree`. The hooks stop only some of these (`restore` and `checkout <path>` pass and would erase a peer's uncommitted edit). No plan step deletes a file: a half-built file is quarantined with `mv x x.wip`.
- **Roles only.** Public scouts are roles-only: no tool takes a person, and every output is screened for names and contacts.
- **The product sends nothing** to anybody: the assistant "never contacts anyone for you".
- **No first-party performance numbers** in any user-facing sentence. Every euro and cap in the specs is [A] (arithmetic from the repo price table) or [S] (starting value); nothing is [M] (measured), because no live run has happened.
- **Bundle and CSP.** No new CSP origin; no URL scheme literal under `frontend/src/app/scout/agent/**`; the guard's recorded bundle-host baseline must not change.
- **Untrusted text** never reaches `innerHTML`; no `localStorage`, `sessionStorage`, IndexedDB or cookie is written under `frontend/src/app/scout/agent/**`.
- **Fixtures and secrets.** Fixtures hold invented private persons only, with `example.invalid` hosts; dummy secrets are built at run time (`"dummy-" + "x" * 40`), never a quoted literal of 20 or more characters assigned to a name containing key, secret, token or password.
- **Invisible and look-alike characters.** Write an invisible, format, combining or look-alike character only as an escape the editing tools leave alone: Python `\U0000200b`, TypeScript and JavaScript `\u{200b}`. JSON has no such spelling: a JSON fixture holds such text as a code-point array, `{"id": "bidi", "class": "unicode", "cp": [97, 98, 99, 8238]}`, expanded by the loaders (Python `"".join(map(chr, case["cp"]))`, TypeScript `String.fromCodePoint(...case.cp)`). The four-digit form (backslash, lowercase u, four hex digits) is allowed only for C0 and C1 controls, DEL and lone surrogates: the editing tools decode every other code point into the raw character (probed 2026-10-06). A detector test (BE0 Task 1) fails when an owned file holds a raw invisible character.
- **Stub first.** Never leave a collection error, an import error or a type error in a shared tree. For a new module: create the file first with the names of the Interfaces block, each body `raise NotImplementedError` (TypeScript: exports that throw); then write the test; run it and see it RED on the stub (a RED for the claimed reason); then implement.
- **Mutation procedure.** Every safety row is mutation-checked by hand: apply the mutant with an exact-string `Edit` to a file this task itself created, run only the named test, see it RED for the stated reason, restore with the inverse `Edit`, run it again and see it GREEN, and record `seen red <your date>: <mutation>` in the test docstring (node tests: a header comment). A SHARED file (`live.ts`, `engineClient.ts`, an `__init__.py` another plan created) is never mutated in place: copy `tools/checks/agent/` and the `frontend/src/app/scout` files it imports under the controller's scratch workspace with the same relative layout and run the test there. A test never seen red is not evidence.
- **Never provoke an identifier block:** W1 calls no model and no network.
- **Chat ships dark:** the server flag `PHIUTO_CHAT` and the build flag `NEXT_PUBLIC_AGENT` are both off by default and nothing in W1 sets either.
- **Existing files.** W1 edits exactly three existing files: `frontend/src/app/scout/live.ts` and `frontend/src/app/scout/engineClient.ts` (FE0a Tasks 2 and 3, announced first) and `tools/checks/README.md` (FE0a Task 14 Step 6, an exact-string Edit), plus one appended lazy `__getattr__` block (about 20 lines) in `backend/phiuto/knowledge/__init__.py`, a file K0a creates (K0 Task 4). A shared file is edited only after an announcement (master section 9; order: structure, then style, then anchors). W0 edits documents only (its own plan lists them).
- **Environment and commands.** Every Bash command runs with `PYTHONDONTWRITEBYTECODE=1 UV_FROZEN=1 UV_OFFLINE=1` set (the controller's dispatch preamble provides it; prefix any command you run by hand). Never `uv add`, `uv pip`, `pip install`, `uv run --with`, `npx`. Use `grep -rnE`, never `rg`. Begin each command with `cd "$(git rev-parse --show-toplevel)"` or use absolute paths (the shell's working directory drifts). Backend: `cd backend && uv run pytest <file>::<test> -o addopts="" -p no:warnings -v` (the repo's `addopts = "-q"` hides the summary otherwise); the full suite `cd backend && uv run pytest -p no:warnings`. Node tests from the repo root as `node --test "tools/checks/agent/*.test.ts"` (quote the glob; the bare directory form fails on Node 25.8.2). Frontend gates through npm scripts only; never run `npm run build` in `frontend/` while a peer may serve `.next` (FE0a Task 1 and FE0b Task 0 build in a private copy).
- **Standards and protocol.** The engineering standards bind every task: at most 20 decision points per function (McCabe: 1 + if/elif, for, while, except, ternary, each comprehension for/if, each extra and/or operand, match case), functions at most 60 lines, modules at most 400 lines, every public function annotated, frozen value objects, typed errors with closed codes, no import-time side effects.

## Review Focus

Seven failure modes the specs imply and no single plan's tests would catch, most likely first. Each names the condition, the behaviour a reasonable person expects, and the test or procedure that pins it.

1. **The two languages disagree about one field, one cap or one closed list of the wire.** The backend renames a frame field, adds a notice code, or a cap differs; the client sends a body key the server refuses. Expect a test to go red on the other side at once, not a silent blank dock or a 400 on every turn. Pinned by plan X1 (golden frames, request bodies, caps, closed vocabularies, the browser stub's differential test).
2. **The shared hostile corpus or the strip set expands to different text in Python and in Node.** A 1 MB line, an escape or a lone surrogate decodes differently, so a safety net passes on one side only. Expect both loaders to give the same code points. Pinned by plan X1 (UTF-16 digests of every untemplated case) and by K0a's boundary corpus read by FE0a.
3. **An editing tool turns an escape into a raw invisible character**, so a hostile fixture or a test source holds text a reviewer cannot see. Expect the fixtures to use code-point arrays and eight-digit escapes, and a detector test to go red on a raw invisible character. Pinned by BE0 Task 1 (detector with its own negative control).
4. **A peer edits `live.ts`, `engineClient.ts` or a module a plan imports between planning and execution** (the security session holds uncommitted edits in `engineClient.ts`; the onboarding session rewrites the scout UI). Expect an exact-string edit to fail loudly, never overwrite their work, and a drifted handbook anchor to be reported, not to turn the shared suite red. Pinned by the preflight (P6), FE0a Task 1, and K0's report-only anchor check.
5. **A visitor-visible string is plan-authored draft wording** (the 28 handbook entries, the closed sentences of `CHAT_VOCAB`, the static system prefix, the client strings). Until the founder approves it, expect "I can't answer that yet" and a flag that is off. Pinned by K0's draft test and FE0b's flag-off build test.
6. **The shared tree is disturbed**: a red or half-built test file breaks a peer's `pytest` collection; the shared build is red or served by a peer; an iCloud conflict copy (`name 2.py`) is collected by pytest or tsc. Expect stub-first RED steps, a private-copy build, a gate that reads "no host beyond the recorded set", and a stray sweep before every gate. Pinned by the stub-first rule, FE0a Task 1, FE0b Task 0 and the protocol.
7. **An untrusted input is unbounded in time or memory.** A hostile page, quote, frame, query or transcript costs seconds of the shared event loop or grows without limit. Expect a cap checked first, linear algorithms, ratio tests and bounded caches. Pinned by the per-plan CPU and bound tests and by plans X2 and X3.

## Scope: what this covers and what it does not

**Covers:** W0 (decide and document), W1 as five plans, the cross-plan parity plan X1, the standards fitness plan S0 and the stress plans X2 and X3.

**Does not cover** W2 to W6: the inert plane (BE1), the pipeline and routes (BE2), the craft pack (K1), the guide ring (FE1), anchors and registry (FE2), the act runtime (FE3), the data and web tools (K2, K3), hardening, live calibration and the deep profile (BE3 to BE5). They need the security session's window for `hosting.py`, `tenancy.py` and `llm.py`, the onboarding session's structure freeze, the founder's answers (F2, F9 to F11, D-K1, D-OPS1) and the first live run's measurements. Plan them when those land; the specs hold their scope and exit gates, and the [traceability matrix](2026-10-06-phiuto-superagent-traceability-matrix.md) lists what each later wave inherits from W1.

**W1 may start before W0's decisions land.** W0 gates only what merges user-facing (W2 onward and any flag-on build). Everything in W1 is dark.

## Execution order (one controller, one task at a time)

The plans form a dependency graph, but they run **sequentially**: a peer's full test run must never meet two half-built lanes (protocol, rule 2).

```mermaid
flowchart LR
  W0F["W0 Task 1 (messages)"] --> K0a
  K0a --> S0py["S0 Python checks"]
  S0py --> BE0
  BE0 --> K0
  K0 --> FE0a
  FE0a --> S0ts["S0 TypeScript checks"]
  S0ts --> FE0b
  FE0b --> X1
  X1 --> X2
  X2 --> X3
  W0A["W0 Tasks 2 to 7: founder-gated, any time after Task 1"] -. gates merging user-facing code, not W1 .-> LATER["W2 and later: not planned here"]
```

| Seq | Plan | What | Needs | Gate before it |
|---|---|---|---|---|
| 1 | W0 Task 1 | Reserve the ADR number, warn the owners (controller messages) | nothing | none |
| 2 | K0a | Knowledge core | nothing | none |
| 3 | S0 Task 1 | Python standards fitness test | K0a Task 1 landed | none |
| 4 | BE0 | Backend pure modules | K0a, S0 Task 1 | none |
| 5 | K0 | Knowledge front door | K0a, BE0 | founder gate D-K1 only for Task 12 |
| 6 | FE0a | Frontend pure modules and client | BE0 (corpus), K0a (strip corpus), K0 (starters) | Task 1 announcement; ACK for Tasks 2 and 3 |
| 7 | S0 Task 2 | TypeScript standards check | FE0a Task 4 landed | none |
| 8 | FE0b | Dock, layout, browser gate | FE0a, BE0 (stub facade) | Task 0 announcement; ACK before Task 4 |
| 9 | X1 | Cross-language parity | K0a, BE0, K0, FE0a, FE0b | none |
| 10 | X2, X3 | Stress suites | the plans they test | none |
| any | W0 Tasks 2 to 7 | ADR, identity, proposals | G1 to G4 as each task says | founder |

S0 Tasks run immediately after the first file they can check exists, and every later task runs the checks that exist by then (protocol 12.1). The per-task model tiers and batching are in the dispatch table below.

## Dispatch table

Model tier per dispatch (the skill requires an explicit `model` on every dispatch). `sonnet` is the floor for any task with mutation steps: mutation procedures need several correct turns, and turn count beats token price. `opus` is for security-critical, design-heavy or browser-integration tasks. `controller` means the controller runs it itself (it messages peers, waits, or runs gates); `founder` means a founder gate: no implementer may do it. Reviewers use the same tier as the task, and the lane reviews and the cross-lane review use `opus`.

| Plan | Task | Tier | Mode | Note |
|---|---|---|---|---|
| W0 | 1 (W0-F) | controller | controller | messages; do first |
| W0 | 2 (W0-A) | sonnet | founder gate G1 | exact anchors; the controller states the acceptance date |
| W0 | 3 (W0-B) | sonnet | founder gate G1 | one exact-string edit |
| W0 | 4 (W0-C) | sonnet | founder gate G2 | locked baseline; G2 is the founder's written instruction to edit |
| W0 | 5, 6, 7 (W0-D, E, G) | controller | controller | proposals and raises; E needs G4 for its one edit |
| K0a | 1 | sonnet | impl | package, limits, layering net |
| K0a | 2 | sonnet | impl | `normalise_text`, `drop_surrogates`, strip corpus |
| K0a | 3 | sonnet | impl | largest task of the plan: `Source`, `SourceTable` |
| K0a | 4 | opus | impl | `fence`: the untrusted-text road |
| K0a | 5 | sonnet | impl | `grounds_in` and its differential test |
| K0a | 6 | opus | impl | `grade`: status is decided in code |
| K0a | 7 | sonnet | impl | unreviewed page cannot earn Checked |
| K0a | 8 | opus | impl | own text and the scout (rule 0) |
| K0a | 9 | sonnet | impl | suggestions, bookkeeping, K0a gate |
| S0 | 1 | sonnet | impl | run right after K0a Task 1 lands; every later task runs it |
| BE0 | 1 | sonnet | impl | fixtures, loader, detector tests |
| BE0 | 2, 3 | sonnet | impl | profiles, layering net; closed vocabulary |
| BE0 | 4 | opus | impl | `chatnet`: people and cost net |
| BE0 | 5 | sonnet | impl | input hygiene |
| BE0 | 6, 7, 8 | opus | impl | action table; wire contract; answer resolution (the largest task) |
| BE0 | 9, 10 | sonnet | impl | prompts; CPU bounds |
| BE0 | 11 | controller | gate | exit gate |
| K0 | 1, 2, 3, 4 | sonnet | impl | retrieval; loader; closed answers; facade |
| K0 | 5, 6, 7 | sonnet | impl | handbook content (all `draft`); anchors are drift-checked report-only |
| K0 | 8 | opus | impl | closed answers: trigger design against the negatives |
| K0 | 9 | opus | impl | hygiene scan reads the live tree; editorial judgment on a red |
| K0 | 10 | sonnet | impl | starters and the calibration of S |
| K0 | 11 | opus | impl | pins for the review findings: negatives, caps, loaders, wire, language |
| K0 | 12 | none | founder gate D-K1 | no implementer changes a status |
| K0 | 13 | controller | gate | final gate |
| FE0a | 1 | controller | controller | announce, baseline; hands ACK, DOOR, BASELINE to later briefs |
| FE0a | 2, 3 | sonnet | impl, needs ACK | shared files; overlay mutants |
| FE0a | 4, 5 | sonnet | impl | corpus loader; `normalize.ts` (reads K0a's strip corpus) |
| FE0a | 6, 7 | sonnet | impl | `types`, `copy`; `inline` |
| FE0a | 8 | opus | impl | `chatWire.ts`: the wire boundary |
| FE0a | 9, 10 | sonnet | impl | `turnStream`; `chatClient` |
| FE0a | 11 | opus | impl | `machine.ts` |
| FE0a | 12, 13 | sonnet | impl | the two check scripts |
| FE0a | 14 | sonnet | impl, then gate | static guard, README edit, private-copy gate |
| S0 | 2 | sonnet | impl | run after FE0a Task 4 lands |
| FE0b | 0 | controller | controller | announce, run script, record the host baseline |
| FE0b | 1, 2, 3 | sonnet | impl | `marks.ts`; `labels.ts`; browser harness and stub facade |
| FE0b | 4, 5, 6, 7, 8, 9 | opus | impl | layout and lazy mount; the dock; answer renderer; states; layout gates; modals |
| FE0b | 10 | controller | gate | private-copy build, every engine that launches |
| X1 | 1 | sonnet | impl | cross-language parity |
| X2 | 1 to 9 | sonnet | impl | harness and property files |
| X2 | 10 | opus | impl | the offline proof (nested pytest with an audit hook) |
| X2 | 11 | controller | gate | lane gate and the deep run |
| X3 | 1 to 7 | sonnet | impl | runner (outside the repo), kit, node properties, no-network proof |
| X3 | 8, 9 | opus | impl | browser soak; overlay harness and browser mutants |
| X3 | 10 | controller | gate | exit gate |
| S0 | 3 | controller | note | records the commands every task runs |

## Contracts that must agree

The auditor compared each pair by reading; the last column is what keeps it true afterwards.

| Contract | Producer | Consumers | Pinned by |
|---|---|---|---|
| Frames, the 202 body, end statuses, caps, closed vocabularies | BE0 `wire.py` (frame builders, `project_frame`, `parse_chat_body`, the cap and vocabulary constants) | FE0a `chatWire.ts` and `flags.ts`; FE0b's browser stub (a facade over `wire`) | plan X1 golden fixture |
| 202 producer | BE2 (not built) | FE0a `parseAccepted` | X1 pins the client's reading only; BE2's own test must assert the same keys |
| Request body keys and caps | FE0a `assembleBody` (the only builder; the dock calls it) | BE0 `parse_chat_body` | X1; the client is stricter on purpose (history item 1,024 against 3,000; actions 48 against 64; digest 2,048 against 4,096 bytes) |
| Hostile corpus | BE0 `hostile_corpus.json` (code-point arrays) and `tests/agent_fixtures.py` | K0a (extends its mini-corpus), FE0a `tools/checks/agent/corpus.ts` | X1 manifest (UTF-16 digests) |
| Strip-set boundary corpus | K0a `strip_corpus.json` (generated from `STRIPPED_RANGES`) | FE0a `normalize.ts` test | K0a generator test; FE0a Task 5 consumer test |
| `Source`, `SourceTable`, `grade(proposed, table, scout=None)`, `ProposedClaim`, `Claim`, `drop_surrogates` | K0a | BE0 `answer.resolve`, `hygiene` | BE0's `tests/agent_tables.py` is the one place that builds a `Source` |
| Unicode strip set (`normalise_text`) | K0a | BE0 `hygiene.strip_text`, K0 `is_action_request`, FE0a `answer/normalize.ts` | each side's own tests; DEL (U+007F) is kept by all three (open question 1) |
| `StaticAnswer.to_wire()` | K0 | BE0 `wire.project_frame` | X1 (`test_a_static_answer_frame_survives_the_wire_projection`) |
| Action ids, tiers, arguments | BE0 `agent_actions.json` | FE2 later (`actions.ts`, parity check) | FE0a's `check-agent-registry.mjs` prints the rules it does not yet enforce; it enforces them from FE2 |
| Screen digest keys | BE0 `wire.SCREEN_KEYS` | FE2 `registry.digest()` later | the same check script from FE2 |
| Closed and refusal sentences | BE0 `CHAT_VOCAB`; K0 `closed_answers.json` | FE0a `copy.ts` (a refusal's `detail` is always the server's) | no automated cross-check: the sentences are founder-approved copy (open question 4) |
| Starters | K0 `starters.json` | FE0a `copy.ts` | FE0a `check-agent-registry.mjs` check (f), per page and in order |
| Request body builder | FE0a `assembleBody` | FE0b dock | FE0a static test (`turn_id` appears as a key only in `chatWire.ts`) |
| `TURN_TTL_S = 300` | BE1 (not built yet) | K0 `data_sent` row | K0 tests use 300; BE1's own test must assert the same value |

## Task file and interface matrix (the skill's pre-flight scan, precomputed)

Files that more than one task touches, generated from the plans' `Files:` blocks. Cross-plan rows matter most: they are where one plan's output is another plan's input, so the later task must read the file as the earlier one left it.

| File | Tasks (in order) |
|---|---|
| `Composer.tsx` | FE0b-T5, FE0b-T7 |
| `Transcript.tsx` | FE0b-T5, FE0b-T8 |
| `answer/Answer.tsx` | FE0b-T5, FE0b-T8 |
| `backend/phiuto/data/closed_answers.json` | K0-T8, K0-T12 |
| `backend/phiuto/data/platform_handbook.json` | K0-T5, K0-T6, K0-T7, K0-T12 |
| `backend/phiuto/knowledge/__init__.py` | K0a-T1, K0-T4 |
| `backend/phiuto/knowledge/claims.py` | K0a-T5, K0a-T6, K0a-T7, K0a-T8, K0a-T9 |
| `backend/phiuto/knowledge/sources.py` | K0a-T3, K0a-T4 |
| `backend/tests/test_agent_browser.py` | FE0b-T3, FE0b-T4, FE0b-T5, FE0b-T6, FE0b-T7, FE0b-T8, FE0b-T9 |
| `backend/tests/test_agent_layers.py` | BE0-T2, BE0-T11 |
| `backend/tests/test_knowledge_claims.py` | K0a-T5, K0a-T6, K0a-T7, K0a-T8, K0a-T9 |
| `backend/tests/test_knowledge_closed.py` | K0-T3, K0-T8 |
| `backend/tests/test_knowledge_handbook.py` | K0-T2, K0-T5, K0-T9 |
| `backend/tests/test_knowledge_retrieval.py` | K0-T1, K0-T10 |
| `backend/tests/test_knowledge_sources.py` | K0a-T1, K0a-T2, K0a-T3, K0a-T4, K0a-T5 |
| `frontend/src/app/scout/agent/AgentDock.tsx` | FE0b-T4, FE0b-T5, FE0b-T7, FE0b-T9 |
| `frontend/src/app/scout/agent/dockShared.ts` | FE0b-T4, FE0b-T8 |
| `frontend/src/app/scout/engineClient.ts` | FE0a-T1, FE0a-T3 |
| `frontend/src/app/scout/live.ts` | FE0a-T1, FE0a-T2 |
| `tools/checks/agent/static.test.ts` | FE0a-T10, FE0a-T14 |
| `tools/checks/check-engine-door.mjs` | FE0a-T10, FE0a-T12 |

Cross-plan shared files: `backend/phiuto/knowledge/__init__.py` (K0a Task 1 creates it; K0 Task 4 appends one lazy `__getattr__`), `frontend/src/app/scout/live.ts` and `engineClient.ts` (FE0a Tasks 2 and 3 edit existing files; a peer holds uncommitted edits in the second), `tools/checks/README.md` (FE0a Task 14 edits an existing file). Contracts between plans are listed above; each task's `Interfaces` block says what it consumes and produces.

## Owned paths

The controller writes these, one extended regex per line, to `$WS/owned.txt` (protocol P5). Create or edit only paths that match; everything else a task changes is a stray or a peer's edit.

```
^backend/phiuto/agent/
^backend/phiuto/data/(agent_actions|platform_handbook|closed_answers)\.json$
^backend/phiuto/knowledge/
^backend/tests/agent_(fixtures|tables)\.py$
^backend/tests/fixtures/(agent|knowledge)/
^backend/tests/stress/
^backend/tests/test_(agent|knowledge)_[a-z_0-9]+\.py$
^backend/tests/test_agent_browser_stress\.py$
^docs/adr/(0021-[a-z0-9-]+|0003-[a-z0-9-]+|README)\.md$
^frontend/src/app/scout/(live|engineClient)\.ts$
^frontend/src/app/scout/agent/
^frontend/src/app/scout/layout\.tsx$
^identity/(00-README|01-identity)\.md$
^tools/checks/README\.md$
^tools/checks/agent/
^tools/checks/check-(engine-door|agent-registry)\.mjs$
```

## Founder, peer and reviewer gates

Gates never become rulings: a pending gate parks the tasks it blocks (protocol 6.3) and the controller continues with everything independent. "Unblock phrase" is what the founder writes in the conversation.

| Gate | What it blocks | Owner | Unblock phrase | Blocked tasks |
|---|---|---|---|---|
| G1: ADR 0021 accepted | W0 Tasks 2 and 3; any user-facing merge; the flag-on build | Founder | "ADR 0021 accepted" (with the date) | W0-2, W0-3 |
| G2: identity edit | the charter line and changelog edit | Founder | "edit the identity files" (acceptance of the ADR alone is not G2) | W0-4 |
| G3, G4: proposals | the privacy-notice proposal (G3); the `.claude/CLAUDE.md` verify-line edit (G4) | Founder, legal reviewer | G3 is never an agent edit; G4: "make the CLAUDE.md edit" | W0-5 (send only), W0-6 (edit only) |
| D-K1: the 28 handbook entries and 6 closed answers (all `draft`) | flipping any `draft` to approved; K0 Task 12 | Founder; legal reviewer for privacy and retention entries; the closed-stem and shared-word rules need the founder too | founder quotes the entry ids approved | K0-12 |
| Entries 19, 21 and 26 are `blocked` until the privacy notice, its chat section (C.8) and a contact address exist; `data_sent` stays a holding sentence until the sweep test passes and the notice states the same minutes | those entries | Founder, security session | | none in W1 |
| Copy approval for plan-authored wording (the `CHAT_VOCAB` sentences, the static system prefix, FE0a's client strings, FE0b's labels) | BE2 wiring; any flag-on build | Founder, legal reviewer | | none in W1 |
| Acknowledgement for the `engineClient.ts` export words and the `live.ts` flag line | FE0a Tasks 2 and 3, and what imports them (Tasks 10, 14) | Security session, or the founder's written word | "ACK, security" or the founder's wording | FE0a-2, -3, -10, -14 |
| Acknowledgement before the first file under `app/scout/` (the new `layout.tsx`) | FE0b Task 4 onward | Onboarding session, or the founder's written word | "ACK, onboarding" | FE0b-4 to -10 |
| Design peer confirms the blue "Checked" rule for the platform's own guide (D-FE5) | nothing in W1; visible only with the flag on | Design session | | none |
| Move the repository out of iCloud Drive (or accept the sweep protocol) | nothing; hardens every task | Founder | "keep it in iCloud, use the sweep" or "moved" | none |
| The one CI step that would run the new checks is an edit to a protected path and is NOT made | CI coverage of the new checks | Founder, with the approval flow | | none |
| Commit-time guard may want its new-package allowance for `phiuto/agent` [U] | the founder's commit | Founder | | none |
| `verify-build-output.sh` is red at HEAD from four hosts that are not ours | a literal green gate | Founder re-baselines `datacvr.virk.dk` (a protected file); the demo-data domains belong to whoever owns `internal/lead-engine-demo/data.ts` | | none (the gate reads "no host beyond the recorded set") |

## Questions the plans could not settle (defaults assumed)

The plans list their own spec questions; these are the ones that touch more than one plan or the founder. Each has the default the plans assume.

1. **DEL (U+007F) is not stripped** by `normalise_text`, `strip_text` or `normalize.ts` (the spec says "C0 and C1 controls", which is ambiguous about DEL). All three agree; K0a's boundary corpus pins it. Default: keep. Owner: the spec owner.
2. **The strip set misses seven invisible or order-changing format characters** that `htmltext` treats as invisible (U+061C, U+2061 to U+2064, U+206A to U+206F, U+FFF9 to U+FFFB; carriage return and the other whitespace-class controls are deleted rather than turned into a newline). Twin-wide decision (K0a, BE0, FE0a). Default: unchanged. Owner: the spec owner with the founder.
3. **Route digest shape.** The frontend and backend specs are ambiguous on scalar or `{route: ...}`; the backend's scalar form was chosen and the frontend aligned to it. Owner: the spec owner.
4. **Handbook and craft-pack claims are "stated" only with a verified quote of Phiuto's own text** (K0a: the spec reads "stated with source own, no quote rule"). It touches the blue-mark policy (D-FE5). Default: the strict reading. Owner: founder with the design peer.
5. **F19 is encoded** in `agent_actions.json` (the two export ids are guide-only; steps carry no `confirm` field). A "yes" changes that file, `validate_intent`, one BE0 test and FE0a's step parsing, and builds FE4 later.
6. **`agent_actions.json` spelling** (`guideOnly`, `gesture`, `atLeastOne`) and the argument names for `sources.filter.set`, `lead.queue.step` and `scout.export.server` are plan choices that FE2's `actions.ts` must mirror.
7. **Node 24 is the pinned runtime; the plans were run on 25.8.2.** FE0a Task 14 re-runs the node suite on the pinned major when one is available; this machine has only 25.8.2, so the gate then reads "verified on 25.8.2 only".
8. **Browsers.** Chromium, Firefox 153 and WebKit 26.5 launched in the review harness; the plans never install a browser, and an engine that does not launch is reported unrun. A manual screen-reader pass (VoiceOver, NVDA, TalkBack) is launch gate L12; nothing in W1 can stand in for it.
9. **The fence's order deviates from knowledge spec 7.3** (amended 2026-10-07): the instruction filter runs on the raw clipped body first, then the strip, because `untrusted` reads a zero-width or control character as the space it stands for. Security-positive; the spec text is amended.
10. **Number words fail closed** (K0a): a claim that spells a figure in words ("sixty-one percent") over a page that gives it in digits is graded `inferred`, never `stated`. Over-demotes a little, never over-claims. Founder decision.
11. **Swedish is never answered from the English handbook without a model** (K0): a Swedish question goes the model path. Spec 3.1 already says the handbook has no Swedish trigger set; closed answers keep bilingual triggers and serve English. Founder confirms at D-K1.
12. **Closed-intent stems and the single-shared-word rule** (K0, evidence: 32 of 43 realistic sales questions were wrongly closed before the tightening, 0 now; two known residuals). Founder at D-K1.
13. **A 502 with no detail reads "I can't help with that here."** (FE0a, pinned by the spec's own copy) although the state is an outage. Founder decision whether it should read the unreachable sentence.
14. **Third-party page titles and publishers on a source row are inside the people-free rule** and are withheld when they name a person (BE0).
15. **The privacy notice's storage sentence is untrue today** and the proposed replacement lists three storage items (delete code, lead tags, intro-animation flag). Wording is the legal reviewer's (W0 Task 5).
16. **W0-C: an agent edit or a proposal?** Planned as an agent edit after G2 (the founder's written instruction); master section 6 L1 says nobody in this set edits identity files without the founder.
17. **The stress suites' budgets are [S] starting values** (ratios first); the layout-shift bound is per turn, not a Core Web Vitals session window; X3's browser soak was proven in a React 19 + real CSS + real CSP review harness, not the real Next server, and must be run on the real flag-on build at execution.

## Risk register

Risks of **executing** these plans (the product's own risks are in the master design, section 11). Likelihood and impact are L, M or H. "Detect" is what turns the risk visible before it costs anything.

| # | Risk | L | I | Mitigation | Detect |
|---|---|---|---|---|---|
| 1 | A peer edits a shared file (`engineClient.ts`, `live.ts`) between planning and execution. | H | M | Exact-string `Edit`s fail loudly; announcement before the edit (FE0a Task 1); P6 preflight; one-line drift is a controller ruling, anything larger is a founder question. | Preflight symbol check; the `Edit` itself |
| 2 | A peer's full `pytest` run collects a red or half-built file of ours. | M | M | Protocol section 10: the red window is one task; never stop in RED; quarantine with `mv x x.wip`. | Peer message; the package's "outside the owned patterns" list |
| 3 | An implementer drifts from the plan text (a mis-copied 500-line block, a lost escape). | M | H | Reviewer compares the package to the brief; RED/GREEN and mutation evidence in the report; standards fitness checks; invisible characters only as eight-digit escapes. | Task reviewer; failing tests |
| 4 | A defect in a plan's code that scratch runs did not reveal (the real tree differs). | M | M | `NEEDS_CONTEXT` or a ruling; plan files are locked, so a defect is ledgered and reported, never silently edited. | First run in the real tree; plan lock |
| 5 | Flaky tests on a loaded shared machine (CPU bounds, loop-lag probe, browser waits). | M | M | Ratio-based and CPU-time checks (ST-04); flake policy TEST-10; no fixed sleeps in the browser plan. | Repeat runs at the lane gate |
| 6 | The two languages drift (wire, corpus expansion, strip set). | M | H | Task X1 golden fixture and the contracts table; parity tests on each side. | X1 at the exit gate; each side's tests |
| 7 | Visitor-visible wording reaches a visitor without founder approval. | L | H | Every handbook and closed-answer entry is `draft`; the flag is off; DATA-04; the copy-approval gate. | Gate table; K0 tests |
| 8 | The shared build is red or being served, so a "green" gate means nothing. | H | M | The gate is "no host beyond the four already in the baseline"; the browser plan builds in a private copy. | FE0a Task 1 baseline; FE0b Task 0 |
| 9 | The controller loses context in a long run and re-dispatches finished work. | M | M | The ledger; briefs, reports and packages as files; plan-boundary status lines; resume rule in protocol section 11. | Ledger |
| 10 | The shared usage limit runs out mid-run. | M | M | Sequential execution; model tiers; every task and lane boundary is a safe pause; the ledger resumes. | Dispatch error; ledger |
| 11 | Node 24 (pinned) behaves differently from Node 25.8.2 (the plans were run on it). | M | L | FE0a Task 14 re-runs the node suite on the pinned major; type-stripping rules TS-07. | That step |
| 12 | A secret or personal datum enters a file, a report or a message. | L | H | Protocol section 9; fixture-hygiene tests; secret scan by the founder's guard before landing. | Reviewer; `guard.sh staged` |
| 13 | A founder or peer gate stalls the tasks that depend on it. | H | L | `BLOCKED-ON-GATE`: run everything independent, report the open gates at each plan boundary (protocol 6.3). | Ledger |
| 14 | The standards fitness thresholds turn out too strict for a task. | M | L | Named waivers with a reason; a reviewer's ruling; never a silent loosening. | S0 `WAIVERS` table |
| 15 | A stress test is slow or flaky and gets disabled. | M | M | Small default scale; seeded; ratios first; deep scale only on request; a skipped stress test says why. | Lane gate timing |
| 16 | A requirement in the spec has no task or no test. | M | M | The traceability matrix lists every W1 row with its test and its status; gaps are tasks before execution starts. | The matrix |

## Operating rules for the controller

1. **Green means a set, not a count.** Backend: record the SET of passing test ids before Task 1 and at each gate (`cd backend && uv run pytest -p no:warnings -q -rA > "$WS/backend-baseline.txt"`); every PASSED id of the baseline is PASSED afterwards (a peer's new failure is ledgered, never fixed by us). Frontend: `npm run typecheck` and `npm run lint` outputs before and after, no new line; plus `node frontend/node_modules/typescript/bin/tsc -p tools/checks/agent/tsconfig.json` once FE0a Task 14 has created that file. Build gate: only in a private copy; the gate is "no host beyond the set a build without our files shows" (the recorded set), never an edit of the guard's host list. Browser: the counts the FE0b exit checklist states, on every engine that launches. Node: `# skipped 0`. pytest: exactly one skip (the X1 recorder).
2. **Done:** per task, protocol 12.1; per plan, its exit-gate checklist plus the lane review.
3. **Rollback:** a new file is quarantined (`mv f f.wip`; the founder deletes); a shared file gets the inverse Edit, then `cmp -s "$WS/before/<path>" <path>`; a W0 document gets the inverse Edit.
4. **Owners and escalation:** the owner table of master section 9; the controller asks the founder only for the cases of protocol 6.2, and a peer only with the message a plan prescribes.
5. **Resume:** the ledger; a task without a `complete` line is re-run from its snapshot after the owned-path status and `cmp` show what is partial.
6. **A peer's edit:** an exact-string Edit that finds 0 or 2 matches, or a hook line starting "MULTI-AGENT", stops the task: NEEDS_CONTEXT naming file, line and session.
7. **`graphify update .`** (root `CLAUDE.md`) is run by the controller once per lane gate (`/Users/xinye/.local/bin/graphify update .`), never by an implementer; `graphify-out/` is git-ignored.
8. **iCloud.** This repository lives in iCloud Drive. A file rewritten while its upload is in flight can grow a conflict copy named `name 2.ext`, which pytest and tsc collect, and iCloud may keep the older version. Before every gate and every review package run the sweep script of protocol Appendix A; a copy NEWER than its live file is reported INSPECT and stops the task. The founder may move the repository out of iCloud Drive (a founder gate below); until then the sweep is mandatory.
9. **Secret scan before the founder lands anything** (read-only dry run): one `git diff --no-index --no-color -U0 -- /dev/null <file>` per new owned file into a patch, then the repo's secret scanner over that patch; a synthetic key-shaped line must exit non-zero (the check's own control). Plus `bash tools/guard/guard.sh staged` by the founder at commit time.

## Verification: the W1 exit gate

Run from the repo root, with the environment of the Global Constraints; each phase gate runs only the checks that exist at that phase.

```bash
cd backend && uv run pytest tests/test_knowledge_*.py tests/test_agent_*.py -o addopts="" -p no:warnings -v
cd backend && uv run pytest tests/stress -o addopts="" -p no:warnings -v
cd backend && uv run pytest -p no:warnings
node --test "tools/checks/agent/*.test.ts"
node tools/checks/check-engine-door.mjs
node tools/checks/check-agent-registry.mjs
node frontend/node_modules/typescript/bin/tsc -p tools/checks/agent/tsconfig.json
cd frontend && npm run typecheck && npm run lint
```

- Backend: every PASSED id of the baseline is still PASSED; the new tests pass; exactly one skip (the X1 recorder). Node: `# skipped 0`.
- The production build and the browser gate run exactly as FE0b Task 10 says, in its private copy, on every engine that launches; the guard reads "no host beyond the recorded set".
- Standards: the S0 checks green; the layering nets green; the stress suites green at default scale, and once at deep scale (`PHIUTO_STRESS_SCALE=20`) before the founder lands anything.
- Plan lock: `shasum -a 256 -c docs/superpowers/plans/2026-10-06-phiuto-superagent-PLAN-LOCK.sha256` prints `OK` for every file (no plan changed during the run).
- Before the founder lands anything: the secret-scan dry run (operating rule 9), the stray sweep, and `bash tools/guard/guard.sh staged` from the repo root by the founder.

**What W1 does not prove.** No route exists, so nothing is wired and no model is called; every euro figure is arithmetic or a starting value; browser behaviour on iOS and with screen readers is untested (launch gate L12), and an engine that does not launch here is reported unrun; the plans' code ran only in the plan authors' scratch trees (see "Refinement history"); and nothing has been seen by a visitor.

## Refinement history (what changed in the engineering review of 2026-10-06 and 2026-10-07)

The first version of these plans was written and cross-audited by the plan authors. On 2026-10-06 the founder asked for an engineering review before an AI team starts. What was done, honestly:

1. **Six independent engineering reviews** (one per plan, one for the index, W0, X1 and the hand-off mechanics) against a written rubric (design and modularity, correctness, test quality, stress and performance, security and privacy, accessibility, executability, maintainability, operability), plus a requirements-traceability analysis of 138 spec rows. Each reviewer ran code: they re-extracted the plans, ran their tests and mutants, and probed suspect claims. Findings: 10 Blockers, 57 Majors and about 60 Minors, no finding refuted. The main classes: editing tools that turn four-digit escapes into raw invisible characters (31 plus 46 sites); red or half-built test files that break a peer's `pytest`; a run script that aborted on a guard baseline already red at HEAD; frontend and backend disagreeing in places (a body builder the dock never called, a stub that disagreed with the real parser on 11 of 30 bodies); tests that stayed green for the regression they named; unbounded time or memory on hostile input; plan steps an implementer could not run (messaging, waiting, shared-build baselines); an iCloud conflict-copy hazard no document mentioned.
2. **Every finding was ruled by the controller** (accepted, with two founder decisions recorded as open questions) and applied by the plan's author, each of whom re-ran the edited plan in a private scratch tree.
3. **New documents:** the execution protocol, the engineering standards, the traceability matrix, and the plans S0 (standards fitness), X2 and X3 (stress), each proved in scratch (21, 24 and 41 mutants red then green; 107, 103 and 30 tests). Their tests found 16 further defects in the other plans' code, which were fixed in those plans.
4. **Final audit:** a fresh auditor applied every plan mechanically, in the final order, in a scratch tree, and checked the documents for hygiene and consistency (see below for what it found and what was fixed).

**What this still does not prove.** Nothing has been run in the real repository tree, which holds other sessions' uncommitted edits; every "ran green" is a private scratch tree built from copies of the live modules. The browser results come from a React 19 + real CSS + real CSP harness on Chromium, Firefox and WebKit, not from the real Next server. Node 24 (the pinned major) is not installed here. No euro figure, threshold or calibration is measured: all are arithmetic or [S] starting values. The plan lock proves the documents did not change after hand-off, not that they are right.
