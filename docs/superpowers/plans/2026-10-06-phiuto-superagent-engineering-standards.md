# Ask Phiuto, W0 and W1: Engineering Standards

> **Audience:** every implementer, reviewer and controller of the Ask Phiuto plans. **Status:** binding on every task of the [implementation index](2026-10-06-phiuto-superagent-implementation-index.md) and of the plans it lists, as if it were part of each task's Global Constraints. Read with the [execution protocol](2026-10-06-phiuto-superagent-execution-protocol.md).

Standards are real only if something checks them. Each rule below has an id (cite it in review findings), one sentence of why, and its **check**: an automated check that goes red (S0 = the standards fitness checks of plan S0; the layering nets and static guards of K0a, BE0 and FE0a; the stress suites X2 and X3), or a named reviewer duty. A rule with no automated check is marked `R` (reviewer) and the task reviewer verifies it by reading.

**What exists in this repo, so no rule asks for more:** Python 3.13 with pytest only (no ruff, mypy, hypothesis or coverage plugin); Node built-ins only (`node --test`, TypeScript by type stripping); Next 15, React 19 and TypeScript strict in `frontend/`. No new dependency is ever added (`.claude/CLAUDE.md`, standing constraint 1), so the checks below are written with `ast`, `re`, `random`, `tracemalloc`, `threading`, `node:test` and the Playwright already in the lockfile.

**Waivers.** A rule is waived only by a named entry in the S0 fitness test's `WAIVERS` table, with a one-line reason, a `[date]`, and a ledger line. A reviewer never accepts "the plan did it that way" as a waiver; if the plan's text violates a rule, that is a `plan-mandated` finding for the controller to rule on.

## 1. Principles

1. **Fail closed.** An unknown flag, config, id, status or frame kind means "no", never "yes". Defaults are OFF and refuse.
2. **Untrusted by default.** Everything from a visitor, a page, a model, a snippet or the network is hostile until a closed parser has accepted it.
3. **Pure core, thin shell.** Logic is a function of its arguments. I/O, clocks, randomness and the DOM sit in named shell modules that are injected into the core.
4. **Closed vocabularies.** Status words, refusal codes, frame kinds, end statuses, action ids and tiers are closed sets defined once and tested against every producer and consumer.
5. **Small units with one reason to change.** A reader holds one module in their head.
6. **Determinism.** Same input, same output, on any machine, in any order, under any hash seed.
7. **Evidence over assertion.** A claim is a test seen red then green, a mutation seen red, or a measured number with its source. Everything else is a hope.
8. **Smallest blast radius.** New code goes in new files; shared files take the smallest exact edit; nothing a peer owns is touched.

## 2. Python (`backend/phiuto/agent/**`, `backend/phiuto/knowledge/**`)

| Id | Rule | Check |
|---|---|---|
| PY-01 | Every module opens with a docstring that states its contract: what goes in, what comes out, what it raises, what it never does. | S0 |
| PY-02 | `from __future__ import annotations`; every function and method annotates all parameters and its return. | S0 |
| PY-03 | Value objects are `@dataclass(frozen=True)` (or `NamedTuple`); public functions return tuples, not lists; no function mutates an argument. | S0 (frozen); R |
| PY-04 | **No import-time side effects:** importing a module reads no file or environment variable, opens no socket, starts no thread, reads no clock, draws no random number, configures no logger. Constants only. | layering net; S0 (calls at import); offline run (X2) |
| PY-05 | **Pure core.** A function takes what it needs as parameters, including the time (`now`), the random source and any path. File reads live in named `load_*` functions of loader modules only. | layering net; S0 |
| PY-06 | **Typed errors, closed codes.** Each package raises its own error types carrying a code from a closed vocabulary. `except Exception` appears only at a documented boundary that converts to a closed refusal; no `except:`; no handler whose body is `pass`, `...` or `continue`; the text of an exception never reaches a frame, a log line or a visitor. | S0; stress (totality) |
| PY-07 | **Size and complexity.** Module at most 400 lines; function at most 60 lines; at most **20 decision points** per function (McCabe: 1, plus each `if` and `elif`, `for`, `while`, `except` handler, conditional expression, comprehension `for` and `if`, extra operand of `and` or `or`, and `match` case). Aim for 12; a reviewer flags 13 to 20 as Minor. Above 20 the function is split at its natural seam (one helper per field, per rule or per stage), or waived by name. | S0 |
| PY-08 | No mutable default argument; no `global`; no module-level mutable state that code mutates at run time. | S0 |
| PY-09 | No `print`, `breakpoint`, `eval`, `exec`, `compile`, `pickle`, `marshal`, `subprocess`, `os.system`, `socket`, `urllib` or `http` import in W1 packages. | S0 |
| PY-10 | **Money is never a binary float.** Euro amounts are integer micro-euro or `Decimal`; equality and ordering are exact. Time is an injected `now` in seconds; durations carry the unit in the name (`_S`). | R; S0 (float literals compared with `==` or `<` in profile modules) |
| PY-11 | **One text normaliser.** Visitor text, page text and quotes pass through the single `normalise_text`, then NFC; compare with `casefold`, never `lower`. The strip set is defined once and pinned by the shared corpus on every side. | corpus parity (X1); R |
| PY-12 | **Linear regexes only.** Patterns are compiled once at import as module constants; no nested quantifier over an overlapping class; no unbounded `.*` with `DOTALL` over user text; every pattern that sees untrusted text is listed in the ReDoS test and has a 4N-over-N ratio test (ST-04). | BE0 ReDoS test; X2 |
| PY-13 | **Determinism.** Sort before iterating anything derived from a set or from input order; nothing depends on hash order or `PYTHONHASHSEED`; ties break on a stable key. | stress (hash-seed runs) |
| PY-14 | **No unbounded cache or growth.** A cache keyed on user text does not exist; a `functools.lru_cache` has a `maxsize` and a key from a bounded, non-user set. A list that grows with input has a cap checked first. | stress (growth test); R |
| PY-15 | **Caps first.** Every untrusted input has a named cap (a constant with its source marked `[A]`, `[S]` or `[M]`) that is checked before any other work. | stress (10x cap) |
| PY-16 | Names state behaviour (`validate_intent`, not `process`); constants are `UPPER_SNAKE`; a boolean reads as a question (`is_`, `has_`). No abbreviation that is not in the domain's own vocabulary. | R |
| PY-17 | A package `__init__` re-exports only its public API, explicitly; nothing imports a leading-underscore name from another module. | S0 |
| PY-18 | Duplicated knowledge across files or languages is pinned by a parity test (golden fixture, shared corpus, import of the one definition). Copy-pasted logic without a parity test is a defect. | X1; R |

## 3. TypeScript and React (`frontend/src/app/scout/agent/**`, `app/scout/layout.tsx`, `tools/checks/**`)

| Id | Rule | Check |
|---|---|---|
| TS-01 | Strict TypeScript. No `any`, no `@ts-ignore`, no `@ts-expect-error`, no `as unknown as`, no non-null `!`. A cast is a comment explaining why the type system cannot know. | S0-ts; `npm run typecheck` |
| TS-02 | **Parse, do not validate.** Untrusted input becomes a typed value through a function that returns `{ ok: true, value } | { ok: false, reason }` and never throws. | stress (totality); R |
| TS-03 | States, frames and actions are discriminated unions; every `switch` over them is exhaustive with an `assertNever` default. | typecheck; R |
| TS-04 | **Pure modules touch no environment:** no `window`, `document`, `navigator`, `localStorage`, `Date.now`, `Math.random`, `setTimeout` or `fetch`. The clock, the random source, the timers and the transport are parameters. The one place that draws randomness uses `crypto.getRandomValues`. | S0-ts; static guard (FE0a Task 14) |
| TS-05 | Immutability: `readonly`, `as const`, reducers return new values and never mutate their arguments. | R; stress (reducer purity) |
| TS-06 | Module at most 400 lines (S0-ts enforces the file size; a reviewer holds the function rules: at most 60 lines and 20 decision points, aim for 12). | S0-ts (file size); R |
| TS-07 | **Type-stripping compatible:** no `enum`, `namespace`, parameter properties or decorators in files run by `node --test`; `import type` for types. | node tests |
| TS-08 | **One door to the engine:** `fetch` and `EventSource` appear only in the two door files; no URL scheme literal under `agent/`; no new CSP origin. | `check-engine-door.mjs` |
| TS-09 | **React:** the client boundary is explicit (`"use client"`); every effect cleans up (timers, listeners, streams); no state update after unmount; no `dangerouslySetInnerHTML`; stable keys; no `window` or `document` access during render or at import (SSR-safe); the dock chunk loads lazily and only when the flag is on. | browser gate; R |
| TS-10 | Visitor-visible text lives in `copy.ts` or `labels.ts`; components contain no prose literals except through them. | S0-ts; R |
| TS-11 | No storage: `localStorage`, `sessionStorage`, `indexedDB`, cookies are never written under `agent/`. | static guard |

## 4. Data files and fixtures

| Id | Rule | Check |
|---|---|---|
| DATA-01 | Every JSON data file has a strict loader that rejects unknown keys, missing keys, wrong types, duplicate ids and values outside the closed vocabularies, and a test that proves each rejection. | per-plan loader tests |
| DATA-02 | Fixtures are ASCII (an invisible, format or look-alike character only as a code-point array in JSON, `\U0000xxxx` in Python, `\u{...}` in TypeScript: the editing tools decode every four-digit `\uXXXX` form except for controls and lone surrogates), smaller than 100 KB each, invented private persons only, hosts under `example.invalid`, no national-id-shaped digit run, no key-shaped string. | BE0 fixture-hygiene tests |
| DATA-03 | A golden file carries, in its header or its test docstring, the one command that regenerates it, and changes only on purpose in the same sitting as every side that reads it. | X1 |
| DATA-04 | Visitor-facing wording and every handbook or closed-answer entry carries the status the spec defines (`draft` or `approved`; a handbook entry may also be `blocked`) and is served only if the code's approval ledger (`APPROVED_ENTRY_IDS`, `APPROVED_INTENT_IDS`) lists it; implementers never change a status or the ledger. | K0 tests; R |

## 5. Tests

| Id | Rule | Check |
|---|---|---|
| TEST-01 | **Pyramid.** Many fast unit tests (each well under 50 ms), fewer contract and parity tests, very few browser tests. A unit test never starts a server, a browser or a subprocess. | R |
| TEST-02 | One behaviour per test; the name states it (`test_a_quote_longer_than_the_cap_is_graded_inferred`); arrange, act, assert; no logic or loops that hide which case failed (parametrise with ids). | R |
| TEST-03 | **Hermetic.** No network, no real clock, no sleep, no unseeded randomness, no dependence on the working directory or the environment, no writes outside a temporary directory. | offline run (X2); `no-network` guard (X3); R |
| TEST-04 | **Order independent.** Each test passes alone and with the rest in any order; no test relies on state a sibling left. | S0 (collect and run each file alone in the gate); R |
| TEST-05 | Every boundary has the triple: cap minus one, cap, cap plus one; plus empty, whitespace-only, wrong type, and the Unicode set (lone surrogate, NUL, bidi override, zero-width, emoji ZWJ sequence, combining marks, mixed scripts). | R; stress |
| TEST-06 | **Negative controls.** Every detector test has a case proving the detector can fail (a leak it must see, a violation it must flag), so a green result cannot mean "the detector is blind". | R |
| TEST-07 | **Mutation rows.** Every safety row is mutation-checked by hand as the Global Constraints say (exact-string mutant, only the named test, RED, inverse edit, GREEN) and the result is recorded in the test docstring. | task reviewer |
| TEST-08 | No assertion-free test, no `assert True`, no test that only restates the implementation, no test that mocks the unit under test. | R; S0 (assertion-free) |
| TEST-09 | Output is pristine: no warning, no stack trace, no stray print. | task reviewer |
| TEST-11 | **Stub first.** A new module is created with its interface names (bodies `raise NotImplementedError`) before its test is written, so a RED step fails on the stub for the claimed reason and never as a collection or import error in the shared tree. | task reviewer |
| TEST-12 | **Mutants live for seconds, on files the task created.** Shared files are mutated only in an overlay copy; a mutant is never left in place when a task stops. | task reviewer |
| TEST-10 | **Flake policy.** A test that fails once without a code change is quarantined (`mv x x.wip`) and reported to the controller the same hour; it is never retried until green. Wall-clock assertions exist only as ST-04 allows. | controller |

## 6. Stress and resilience (the stress suites X2 and X3; defaults small, deep on request)

| Id | Rule | Check |
|---|---|---|
| ST-01 | Every function that accepts untrusted input has: a cap checked first (PY-15), a linear-time argument in its docstring, an adversarial test at 10x the cap, and a ratio test. | X2 / X3 |
| ST-02 | **Seeded fuzz.** Generators use `random.Random(seed)` or a seeded PRNG; the default seed is fixed; `PHIUTO_STRESS_SEED` and `PHIUTO_STRESS_SCALE` override them; a failure prints the seed, the iteration and the first 200 characters of the input, escaped. | X2 / X3 |
| ST-03 | **Properties, not examples:** totality (never raises anything but the documented error), idempotence, closed-vocabulary outputs, bounds (length, count, depth), round trip, parity across languages. | X2 / X3 |
| ST-04 | **Budgets are machine-independent first.** Prefer ratios (time for 4N over time for N stays under a named factor, best of three after a warm-up), operation counts and structural bounds. An absolute CPU-time ceiling is allowed only as a named constant at least twenty times the measured median, measured with `process_time`, marked `[S]`. | X2 / X3 |
| ST-05 | **Memory is bounded:** peak allocation for a capped input stays under a named multiple of the input; 1,000 repeated calls on distinct inputs do not grow the heap beyond a named slack. | X2 |
| ST-06 | **Concurrency:** many threads calling the same pure function return exactly what one thread returns; there is no shared mutable state to race on. | X2 |
| ST-07 | **Streams:** a stream split at every byte boundary parses to the same frames; duplicate, reordered, missing and oversized frames and an absent `end` end in a typed failure, never a hang; abort and retry storms run on fake timers and leave no timer or listener behind. | X3 |
| ST-08 | **UI soak (browser):** hundreds of messages, rapid open and close, resize storms, a slow stream, an abort mid-stream: no console error, no uncaught rejection, bounded DOM nodes, no layout shift beyond a named threshold. | X3 (browser) |
| ST-09 | **Scale knobs:** the default scale finishes in seconds and runs at every lane gate; `PHIUTO_STRESS_SCALE=20` is the deep run for the exit gate and on request. Stress files skip nothing silently: a skipped stress test prints why. | gates |
| ST-10 | **A stress property is itself mutation-checked:** each has a named mutant (for example a quadratic loop, an unbounded cache, a dropped cap) that turns it red. | X2 / X3 |

## 7. Security and sensitive data

| Id | Rule | Check |
|---|---|---|
| SEC-01 | No secret, token, key-shaped string, `.env*` read or environment dump in any file, report, message or log, by anyone. Dummies are assembled at run time. | protocol; secret scan before the founder lands anything |
| SEC-02 | No real personal data anywhere; roles only; invented persons with `example.invalid` hosts. | fixture-hygiene tests |
| SEC-03 | Identifiers and tokens come from a cryptographic source; comparisons of secrets are constant-time. | R; S0-ts (`Math.random`) |
| SEC-04 | Nothing an attacker controls reaches `innerHTML`, a URL, a CSV cell, a shell, a regex source or a path without passing a closed parser; links come only from `sources[].url` through one component. | static guard; hostile corpus |
| SEC-05 | Error and refusal text is a closed sentence; no exception text, stack, path or internal name reaches a visitor. | wire tests; R |
| SEC-06 | No new dependency; no protected path edited; no new CSP origin; no network or model call in W1. | S0; offline run; guard |
| SEC-07 | Flags default OFF and fail closed; nothing in W1 sets either flag. | flag-off build test (FE0b) |

## 8. Accessibility (WCAG 2.2 AA), for every visible component

| Id | Rule | Check |
|---|---|---|
| A11Y-01 | Every control is keyboard operable; there is no focus trap other than a modal's own, which returns focus on close; Esc closes in a defined order. | browser gate |
| A11Y-02 | Focus is always visible and never hidden behind sticky UI (2.4.7, 2.4.11); targets are at least 44 px; reflow holds at 320 px and at 400% zoom without horizontal scroll (1.4.10). | browser gate |
| A11Y-03 | Streamed answers are announced through one polite live region without repeating; state changes (limit, offline, refusal) are announced once. | browser gate; R |
| A11Y-04 | Meaning is never colour alone: each claim mark has a text label; marks survive forced-colors and dark scheme. | browser gate; R |
| A11Y-05 | Semantics are correct: the dock is a labelled region or dialog as the spec says; the page behind a modal is `inert`; Swedish text carries `lang="sv"`; names, roles and values are exposed (4.1.2). | browser gate; R |
| A11Y-06 | Reduced motion is honoured everywhere, including inline animation. | browser gate |
| A11Y-07 | A manual screen-reader pass (VoiceOver, NVDA, TalkBack) is launch gate L12; W1 cannot stand in for it, and no report says it does. | founder gate |

## 9. Documentation and comments

| Id | Rule | Check |
|---|---|---|
| DOC-01 | Comments say **why** (a constraint, a spec section, a measured fact, a trap), never what the line does. | R |
| DOC-02 | Every constant that is a number carries its provenance in a comment: `[A]` arithmetic from the repo price table, `[S]` starting value, `[M]` measured with date and source. Nothing is `[M]` in W1. | R; S0 (naked numeric constants in `limits`) |
| DOC-03 | Every new package states its purpose and how to extend it (add an action, a tool, a source, a handbook entry, a locale) in its `__init__` docstring or README, with the list of files such an extension touches. | R |
| DOC-04 | The plan's file map, Interfaces blocks and contracts table match the code after the task; a reviewer checks them. | task reviewer |

## 10. Definition of Done

**Task:** see the execution protocol, section 12.1. **Plan (lane):** every task done; the plan's exit-gate checklist green; the stress suite of the lane green at default scale; the lane review clean or its findings ruled. **Program:** the index's exit gate in full, deep-scale stress green once, the cross-lane review clean, the plan lock unchanged, the founder's hand-off report delivered.

## 11. Enforcement map

| Check | Where it lives | Runs |
|---|---|---|
| S0-py: structural fitness tests over `phiuto/agent` and `phiuto/knowledge` (PY-01, 02, 03, 05, 06, 07, 08, 09, 17, DOC-02) | `backend/tests/test_agent_standards.py` (plan S0) | every task from the first K0a task on |
| S0-ts: scan of `agent/` and the checks (TS-01, 04, 06, 10) | `tools/checks/agent/standards.test.ts` (plan S0) | every FE task from FE0a Task 4 on |
| Layering nets, ReDoS and CPU bounds, fixture hygiene | K0a, BE0 | with their tasks |
| Static guard, engine-door and registry checks | FE0a | with their tasks |
| Offline proof (no socket, subprocess or environment read in the W1 test suites) | X2 | lane gates |
| Stress suites (X2 backend, X3 frontend and browser) | plans X2 and X3 | default scale at lane gates, deep scale at the exit gate |
| Cross-language parity | X1 | exit gate |
| Reviewer duties (`R` rules) | task and lane reviewers | every task |
