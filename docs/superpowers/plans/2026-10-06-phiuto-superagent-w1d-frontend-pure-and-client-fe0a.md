# Ask Phiuto Frontend Pure Modules and Client Implementation Plan (W1d, FE0a)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. This plan has NO commit steps: git is read-only here (the founder lands history; see Global Constraints, GIT), and this overrides the planning skill's commit steps; each task ends with a Checkpoint (run the named gate, then report, never stage or commit). Task 1 is a CONTROLLER task: the controller runs it and pastes its results into the briefs of Tasks 2, 3, 10 and 14.

**Goal:** Build the pure, node-testable half of the Ask Phiuto frontend (flag, types, copy deck, dock state machine, answer text parser, unseen-character strip, chat request and frame logic, reconnecting stream policy, the thin chat client) and the two check scripts that keep the engine door single and the agent from starting a scout, all dark and unreferenced by any route.

**Architecture:** Every module under `frontend/src/app/scout/agent/` that holds logic is pure and imports its siblings with an explicit `.ts` suffix and no `@/` alias, so `node --test "tools/checks/agent/*.test.ts"` loads it on Node's type stripping; `chatClient.ts` is the only file that touches `engineClient.ts` (four `export` words) and the browser's `EventSource`, and is a shell over `chatWire.ts` and `turnStream.ts`. Safety rows (unseen characters, no link syntax, bounds, history follows the context chip, one engine door, no storage, no scheme literal) are unit tests whose mutants were seen red; the backend contract is coded against as a faithful stub (frames built inline in the tests).

**Tech Stack:** TypeScript strict (`exactOptionalPropertyTypes`), Next 15.5.25 (type-check and bundling only; nothing here is routed), `node --test` and `node:child_process` (built in; Node 24.x pinned, verified on 25.8.2), no new dependency.

**Size note:** this is the largest W1 slice: 14 tasks and about 4,100 lines, of which about 3,300 are the code and tests to type in (every block was extracted from this file into a scratch tree and run on 2026-10-06: 111 tests, 111 passed, 0 skipped; typecheck of src, tests and the tools tsconfig, and lint, clean; every mutation step red then green on restore).

**Spec:** frontend part sections 2 (the pure rows and the two edits), 9 (`machine.ts`), 10 (copy deck), 11 (`normalize.ts`, `inline.ts`), 12 (transport and client state), 13 (announce protocol), 15 (contract), 16 row FE0 (pure half) and 17 tests S1, S2 (inline half), S9, S13, S14, S15, S16, S17 (unit half), S19 (unit half); master sections 7 (mutation procedure, hostile corpus) and 8 (W1). **Exit gate (frontend 16, row FE0, pure half):** typecheck, lint, build and `verify-build-output.sh` green (no host gained by `agent/**`); hostile-corpus unit tests green with their mutations seen red; no storage written; `.ts`-suffixed imports build.

**Depends on / feeds:** *Consumes* plan w1b (BE0): `backend/tests/fixtures/agent/hostile_corpus.json` and `backend/phiuto/data/agent_actions.json`. BE0 and K0a run BEFORE this plan, so a missing corpus file is a FAILURE of the three corpus tests, never a skip (Task 4). Plan w1c (K0): `backend/tests/fixtures/knowledge/starters.json` for check (f) (SKIPPED, exit still 0, until it exists). Plan w1a (K0a): the strip list (`STRIPPED_RANGES`) through its data contract `backend/tests/fixtures/knowledge/strip_corpus.json` (33 boundary rows), read by Task 5; there is no second copy of the range list here to compare, and nothing parses `hygiene.py`. *Feeds* plan w1e (FE0b, dock and browser gate) the names under "Produces" in Tasks 2, 5, 6, 7, 8, 9, 10, 11, reconciled under Spec questions SQ1; and FE1 to FE3 (`flags.ts` constants, `machine.ts` events, `check-agent-registry.mjs` clauses they add).

## Global Constraints

- The [engineering standards](2026-10-06-phiuto-superagent-engineering-standards.md) bind every task of this plan: at most 20 decision points per function (McCabe: 1 + if/elif, for, while, except, ternary, each comprehension for/if, each extra and/or operand, match case), functions at most 60 lines, modules at most 400 lines, every public function annotated, frozen value objects.
- The [execution protocol](2026-10-06-phiuto-superagent-execution-protocol.md) says how the plan is run; where it differs from the planning skill, it wins.
- No new dependency of any kind (npm or Python). No task edits a path of `.claude/hard-stop-paths.json` (guard tooling, git hooks, CI workflows, the dependency manifests and lockfiles); this plan restates none of them, because a second copy of that list drifts. The guard's recorded bundle-host baseline must not change either. The two check scripts live in `tools/checks/`, not `tools/guard/`; they are not in CI until the founder approves that one step.
- Roles only, never named people, in every string this plan writes; fixtures hold invented text and `example.invalid` hosts only (`example.*` for test hosts); no real person, no real company. The product sends nothing: nothing in this slice contacts anyone, and the only network paths are the chat POST and the turn stream, through the one door.
- No first-party performance number in any user-facing sentence. Every number in `flags.ts` is **[S]**, a starting value with no measurement behind it (labels: **[M]** measured, **[A]** arithmetic, **[S]** starting value, **[U]** unmeasured); none reaches a sentence (a test pins that the deck holds no money, token or model word).
- No new CSP origin and no scheme literal under `agent/**` (`verify-build-output.sh` reads hostnames out of the bundle; a red result with a host that is not from `agent/**` is a peer's pre-existing delta, see Task 1). Untrusted text never reaches `innerHTML`: no `innerHTML`, dangerous-markup prop, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval` or `new Function` under `agent/**`; the only links are `sources[]` through the one `ExternalLink` (plan w1e); the parser has no link syntax and no autolinking.
- History is in memory only: no `localStorage`, `sessionStorage`, `indexedDB` or cookie under `agent/**`, ever. `layout.tsx` stays static (no `cookies`, `headers`, `searchParams`, `useSearchParams`). No `process.env` read under `agent/**` (the one read is `AGENT_FLAG` in `live.ts`).
- The share link and delete token never enter the digest, the registry, a log or tool arguments; the share link rides the POST body only as `scout`, and only while the context chip is on.
- Pure modules (`flags`, `types`, `copy`, `machine`, `chatWire`, `turnStream`, `answer/normalize`, `answer/inline`): relative imports with an explicit `.ts` suffix, `import type` for every type (Node strips types, it does not resolve a type-only name as a value), no enum, no parameter property, no namespace (Node's strip-only mode refuses them). They touch no environment: no `window`, `document`, `navigator`, storage, `Date.now`, `Math.random`, timer or `fetch` (the clock, timers and stream are parameters; `chatClient.ts` is the shell that reads `navigator`); no `any`, `@ts-ignore`, non-null `!` or `as unknown as`; every `switch` over a closed union ends in `assertNever` (machine.ts).
- Dummy secrets in tests are built at runtime (`"dummy-" + "x".repeat(40)`), never a quoted literal of 20 or more characters assigned to a name containing key, secret, token or password; this slice needs none.
- Every safety row has a Mutation step. Apply the mutant with an exact-string `Edit` to a file this task itself created, run only the named test, see it RED for the stated reason, restore with the inverse `Edit`, run it again and see it GREEN, and record `seen red <date>: <mutation>` in the test docstring (node tests: a header comment). A SHARED file (`live.ts`, `engineClient.ts`, an `__init__.py` another plan created) is never mutated in place: copy `tools/checks/agent/` and the `frontend/src/app/scout` files it imports under the controller's scratch workspace with the same relative layout and run the test there. A test never seen red is not evidence. The test header already carries the line "seen red 2026-10-06: ..." (or 2026-10-07) because the plan author saw each red; if you see green, the line is false: stop and fix the test.
- Never provoke an identifier block: nothing in this slice calls OpenAI or any live engine; no step starts a server.
- F19 = no: no `confirm.ts`, no Confirm card, no Ctrl/Cmd+K, no `ARM_MS`, no gesture result strings. See SQ7 for how the deferral is represented.
- The private build copy and its scratch directory (`${TMPDIR:-/tmp}/fe0a-build-*`, Task 1 Step 4, Task 14 Steps 11 and 12) are the one place this plan may create or replace files outside the repo files it names (the workspace exception of protocol 6.2 item 4). `node_modules` and `tools` are cloned into it, never symlinked, and no step deletes anything in the repo.
- Evidence of a green build comes from a private copy of the frontend (Task 1, Step 4) because a peer's `next-server` is serving the shared `.next` (seen 2026-10-06); `typecheck` and `lint` write nothing there and run in the repo.
- Tasks 2, 3, 10 and 14 start from facts the controller recorded in Task 1 and pastes into their briefs: `ACK=` or `FOUNDER=` (the announcements), `DOOR=exported` or `DOOR=private`, `BASELINE=<file>`. A brief without the line the task names means BLOCKED: change nothing.
- Shared build and test hygiene: a task that finds typecheck or lint red in a file it did not create or edit reports DONE_WITH_CONCERNS naming the first error and fixes nothing. Temporary test directories are made with `tools/checks/agent/tempdir.ts`, which removes only the directories its own process created.

**GIT (replaces any "never git add, commit, rm..." clause):**
Git is read-only. Allowed: `status`, `diff`, `log`, `show`, `ls-files`, `check-ignore`, `rev-parse`, `grep`, `blame`, `hash-object` (without `-w`). Forbidden, whatever a skill or template says: `add`, `commit`, `rm`, `mv`, `push`, `stash`, `checkout`, `switch`, `restore`, `reset`, `clean`, `apply`, `merge`, `rebase`, `cherry-pick`, `revert`, `tag`, `branch`, `worktree`. The hooks stop only some of these (`restore` and `checkout <path>` pass and would erase a peer's uncommitted edit). No plan step deletes a file: a half-built file is quarantined with `mv x x.wip`. Never create or touch a `.claude/.*-approved` flag; if a pre-write hook refuses an edit, stop and report BLOCKED (only the controller, after the founder's explicit go-ahead, follows `.claude/APPROVAL-FLOW.md`).

**ENVIRONMENT AND COMMANDS (adds to or replaces the "Commands" clause):**
Every Bash command runs with `PYTHONDONTWRITEBYTECODE=1 UV_FROZEN=1 UV_OFFLINE=1` set (the controller's dispatch preamble provides it; prefix any command you run by hand). Never `uv add`, `uv pip`, `pip install`, `uv run --with`, `npx`. Use `grep -rnE`, never `rg` (it is a shell function of some harnesses, not an installed binary). Begin each command with `cd "$(git rev-parse --show-toplevel)"` or use absolute paths (the shell's working directory drifts).

**INVISIBLE AND LOOK-ALIKE CHARACTERS (replaces the "eight-digit escape" clause):**
Write an invisible, format, combining or look-alike character only as an escape the editing tools leave alone: Python `\U0000200b`, TypeScript and JavaScript `\u{200b}`. JSON has no such spelling: a JSON fixture holds such text as a code-point array, `{"id": "bidi", "class": "unicode", "cp": [97, 98, 99, 8238]}`, expanded by the loaders (Python `"".join(map(chr, case["cp"]))`, TypeScript `String.fromCodePoint(...case.cp)`). The four-digit form (backslash, lowercase u, four hex digits) is allowed only for C0 and C1 controls, DEL and lone surrogates: the editing tools decode every other code point into the raw character (probed 2026-10-06). A detector test (BE0 Task 1) fails when an owned file holds a raw invisible character.

**STUB FIRST (new):**
Never leave a collection error, an import error or a type error in a shared tree. For a new module: create the file first with the names of the Interfaces block, each body `raise NotImplementedError`; then write the test; run it and see it RED on the stub (a RED for the claimed reason); then implement. The same for a new TypeScript module (exports that throw). In this plan: a stub exports every runtime name of the task's Interfaces block, takes `unknown` parameters, and throws `new Error("not implemented")` (a constant has a wrong value instead, such as `0` or `""`); a types-only file needs no stub.

**EXISTING FILES (replaces the "exactly two existing files" clause where it appears):**
W1 edits exactly three existing files: `frontend/src/app/scout/live.ts` and `frontend/src/app/scout/engineClient.ts` (FE0a Tasks 2 and 3, announced first) and `tools/checks/README.md` (FE0a Task 14 Step 6, an exact-string Edit), plus one appended line in `backend/phiuto/knowledge/__init__.py`, a file K0a creates (K0 Task 4).

## Review Focus

Seven inputs the spec implies and no obvious test covers, most likely to bite a real user first. Each names the input, the behaviour a reasonable person expects, and the pinning test.

1. **An emoji or other non-BMP character sits exactly on a cut** (the 1 KiB history item, the 16 KiB answer, a 300-character quote) because a visitor typed or a model wrote one there. Expect the cut to land before the whole character, never between its two UTF-16 halves (a lone half makes the server's UTF-8 encoding fail the turn). Pinned by `history items are cut to 1 KiB without a lone surrogate` (Task 8, `chatWire.ts` `cutText`) and `a cut never ends inside a surrogate pair` (Task 7, `inline.ts` `take`), and for the quote and the answer text `text slots and the source list are cut at their limits; a cut never ends inside a surrogate pair` (Task 8, `chatwire-bounds.test.ts`).
2. **A claim or block whose text looks like markup or like the product's own marks** (`**checked**`, "Checked.", `[x](https://evil.example)`, a bare `https://...`, `<img onerror>`). Expect plain bold or literal text, no link, no mark, nothing outside the closed node set. Pinned by `no hostile input makes a node outside the closed set` and `emphasis is markup only as strong or em` (Task 7).
3. **The visitor turns "About this scout" off mid-conversation, or opens a second scout, then asks.** Expect the earlier scout answers (user and assistant halves) left out of the request, the untagged front-door messages kept, and the last 8 taken after that filter. Pinned by the three S19 tests (Task 8) and `S19 end to end` (Task 11, the reducer tags both halves of a turn).
4. **The engine answers with a refusal or limit whose `detail` is empty or whose code the client has never seen, a 202 with a missing or extra key, or a 404 `chat_off`.** Expect a plain sentence (never a raw code), a 202 that is not rejected for an extra key, and "The assistant isn't connected here yet." Pinned by `a code never renders raw` (Task 6), `the 202` and `a failed POST is classified` (Task 8).
5. **The stream hiccups: the browser reconnects and replays frames, `end` arrives twice, the visitor presses Stop and a late frame lands, or the dock is closed while the turn works.** Expect no duplicate answer, one end, nothing after Stop, and a plan that arrives while the dock is closed never starting. Pinned by `a replayed seq is dropped`, `Stop closes the stream, cancels every timer and never reopens` (Task 9), `a frame or end that arrives after Stop changes nothing` and `Close while only Working does not stop the turn` (Task 11).

## File map

All paths are repo-relative. `agent/` means `frontend/src/app/scout/agent/`.

| File | Responsibility | Undo (nothing is deleted: `mv x x.wip` quarantines a new file) |
|---|---|---|
| `frontend/src/app/scout/live.ts` (modify) | Add `AGENT_FLAG` after `SCOUT_OPEN` and one header-comment entry. Announced first (Task 1) | Two inverse Edits: remove the two header lines and the `AGENT_FLAG` block (Task 2 Steps 4 and 5 reversed) |
| `frontend/src/app/scout/engineClient.ts` (modify) | Four `export` words (`call`, `writeInit`, `failure`, `isRecord`) and an amended header comment; no deletions. Announced first; the security session holds uncommitted edits here | Five inverse Edits: `export function failure(` back to `function failure(`, the same for `isRecord`, `export async function call<T>(` back to `async function call<T>(`, `writeInit`, and remove the four header lines (Task 3 Steps 3 and 4 reversed) |
| `agent/flags.ts` | `AGENT_OPEN = SCOUT_OPEN && AGENT_FLAG` and every shared limit and timing | quarantine |
| `agent/types.ts` | Closed vocabularies and wire shapes: `Tier`, `ActionId`, `AnchorId`, `Resolution`, `Digest`, `Frame`, `AnswerAst`, `Accepted`, `EndStatus` | quarantine |
| `agent/copy.ts` | The English copy deck (disclosure, starters, client-created sentences, notices, state names and announcements) | quarantine |
| `agent/answer/normalize.ts` | The shared unseen-character strip then NFC, and the deep `normalizeText` walk | quarantine |
| `agent/answer/inline.ts` | Linear scanner: text to a closed AST (paragraph, strong, em, code, fenced code, lists to depth 2) with shared bounds | quarantine |
| `agent/chatWire.ts` | Request body (the only builder), history rule, turn id, 202 parser, frame parser with its size and `seq` caps, failure classifier (all pure) | quarantine |
| `agent/turnStream.ts` | The reconnecting turn stream with the event stream and timers injected; the events address helper | quarantine |
| `agent/chatClient.ts` | `postTurn`, `openTurnEvents` and `langHint`: the shell over `engineClient.ts`' primitives and `EventSource` | quarantine |
| `agent/machine.ts` | Pure reducer (one handler per event) for the dock states and the in-memory transcript | quarantine |
| `tools/checks/check-engine-door.mjs` | `fetch(`, `EventSource` and the other transports only in the two door files; the door's primitives imported only by `chatClient.ts`; no scheme literal or link-scheme word under `agent/` | quarantine |
| `tools/checks/check-agent-registry.mjs` | At FE0: `requestSubmit` ban, handler-argument ban, scheme literal ban, starters parity per page; prints what FE2 adds | quarantine |
| `tools/checks/README.md` (modify) | Two bullets and two usage lines for the new scripts, one line for the agent tests | Two inverse Edits (Task 14 Step 6 reversed) |
| `tools/checks/agent/corpus.ts` | Loaders for the shared hostile corpus and K0a's boundary corpus, with `cp` code-point arrays (not a test) | quarantine |
| `tools/checks/agent/tree.ts` | Fixture-repo helper for the check-script tests, with the crash guard (not a test) | quarantine |
| `tools/checks/agent/tempdir.ts` | Temporary directories the test process removes itself (not a test) | quarantine |
| `tools/checks/agent/tsconfig.json` | Typecheck of the agent sources and of these tests, run from the repo root | quarantine |
| `tools/checks/agent/*.test.ts` | `corpus`, `flags`, `engineclient`, `normalize`, `copy`, `inline`, `inline-scale`, `chatwire`, `chatwire-bounds`, `turnstream`, `machine`, `machine-walk`, `engine-door`, `registry-check`, `static` | quarantine |

## Task 1: Announce the two shared-file edits and record the baseline (CONTROLLER TASK)

**Run by the controller, not by an implementer:** it sends messages and waits for answers, which a dispatched implementer cannot do. Steps 1, 3 and 4 may be delegated; Step 2 may not. The controller pastes the three lines of Step 5 into the briefs of the later tasks (Tasks 2 and 3 take `ACK=` or `FOUNDER=`, Task 10 takes `DOOR=`, Task 14 takes `BASELINE=`).

**Files:** none changed. Reads `frontend/src/app/scout/live.ts`, `frontend/src/app/scout/engineClient.ts`. Writes two scratch files outside the repo (`${TMPDIR:-/tmp}/fe0a-baseline-verify.txt`, and `fe0a-baseline-build.txt` only when the baseline build is already red).

**Interfaces:** Consumes nothing. Produces: acknowledgements (or the founder's written word) that Tasks 2 and 3 need; the baseline list of hosts that `verify-build-output.sh` reports today, in a file that Task 14 compares against.

- [ ] **Step 1: Re-read the state of both files.** From the repo root run `git status --short frontend/src/app/scout/live.ts frontend/src/app/scout/engineClient.ts frontend/src/app/scout/layout.tsx frontend/src/app/scout/agent; ls frontend/src/app/scout/agent`. Expected on 2026-10-06: ` M frontend/src/app/scout/engineClient.ts` only (the security session's `cleanWire`/`readToken` edits), `live.ts` clean, no `layout.tsx`, `ls` says no such directory. If `live.ts` now shows modified, read `git diff -- frontend/src/app/scout/live.ts` before Task 2 and keep your hunk tiny.
- [ ] **Step 2: Announce, then wait (controller only).** Use `ListAgents` to see which sessions run, then `SendMessage` to the security session (and a copy to the onboarding and design sessions for `live.ts`, which several components read). If no session answers, the founder's written word replaces an acknowledgement (frontend part, section 13). Send exactly:

```text
phiuto-9e (superagent, FE0a). Two tiny edits, announced before I make them; I re-read each file immediately before editing and use exact-string replacements only.
1) frontend/src/app/scout/engineClient.ts (your uncommitted cleanWire/readToken edits stay untouched): add the word `export` to four functions, call, writeInit, failure and isRecord, and append one paragraph to the header comment ("one door: every engine request goes through these primitives; agent/chatClient.ts is the only other module that may import them and the only one that opens the chat stream"). No deletions. tools/checks/check-engine-door.mjs will enforce it. If you decline, I fall back to a private 45-line post() in chatClient.ts (Task 10 has it).
2) frontend/src/app/scout/live.ts (clean today): add one exported constant, AGENT_FLAG = process.env.NEXT_PUBLIC_AGENT === "on", after SCOUT_OPEN, plus one header-comment entry, so no file under agent/ reads process.env. SEC-C4-03's NEXT_PUBLIC invariant says "outside live.ts"; our flag lives in live.ts. If the owner declines, the read stays in agent/flags.ts and I ask you to allowlist it.
Suggestion only, no action needed from us: cleanWire does not strip U+E0000 to U+E007F; agent/answer/normalize.ts applies the shared rule in its own deep pass.
Reply "ack" or name a freeze.
```

- [ ] **Step 3: Record Node.** Run `node --version`. Expected `v24.x` or newer; the plan's tests were run on 25.8.2. On any other major, run Task 14 Step 7 before relying on the results.
- [ ] **Step 4: Baseline build in a private copy.** Never run `npm run build` in `frontend/` while a peer serves it (`ps -axo pid,command | grep -E 'next (dev|start)|next-server' | grep -v grep` printed a `next-server` on 2026-10-06; never kill a process you did not start). From the repo root:

```bash
cd "$(git rev-parse --show-toplevel)"
B="${TMPDIR:-/tmp}/fe0a-build-$(date +%Y%m%d%H%M%S)"; mkdir -p "$B"
rsync -a --exclude node_modules --exclude .next --exclude '.env*' frontend/ "$B/fe/"
cp -cR frontend/node_modules "$B/fe/node_modules"   # APFS clone: copy-on-write and instant, so a build can never write through to the repo (no symlink; on a filesystem without clones, plain cp -R)
cp -cR tools "$B/tools"
(cd "$B/fe" && NEXT_TELEMETRY_DISABLED=1 npm run typecheck && npm run lint && NEXT_TELEMETRY_DISABLED=1 npm run build && sh ../tools/guard/verify-build-output.sh 2>&1 | tee "${TMPDIR:-/tmp}/fe0a-baseline-verify.txt")
```

Each run makes a new directory (nothing is deleted). Expected: typecheck, lint and build succeed (the build prints "[phiuto] Neither NEXT_PUBLIC_SITE_URL ..." warnings; ignore them). `verify-build-output.sh` printed, on 2026-10-06 in a scratch copy: `FAIL - the shipped output gained network destination(s): datacvr.virk.dk fjordenergy.no nordicdevcraft.se scandicbaltic.fi`. Those four come from `app/internal/lead-engine-demo/data.ts` and `app/scout/workflow/registryLinks.ts`, which peers have uncommitted edits in; none is from `agent/**`. The `tee` writes that line to `${TMPDIR:-/tmp}/fe0a-baseline-verify.txt`: the FE0a gate is "no host gained beyond this baseline", and `build-output-hosts.txt` is never edited. If typecheck, lint or build is already red here, before any FE0a file exists, put the first 20 lines of its output into `${TMPDIR:-/tmp}/fe0a-baseline-build.txt`, say so in Step 5, and continue; never edit a peer's file to fix it. Task 14 re-runs this block and compares.
- [ ] **Step 5: Hand off (controller).** Paste these three lines into the briefs that need them, and report to the founder: the acknowledgement (or the request for the founder's word), the Node version and the baseline host list. Do not stage or commit anything.

```text
ACK=<session name and date>  or  FOUNDER=<date and the founder's words>     (Tasks 2 and 3)
DOOR=exported                (Task 3 was done) or DOOR=private (the owner declined the export words)     (Task 10)
BASELINE=<TMPDIR>/fe0a-baseline-verify.txt                                   (Task 14)
```

- [ ] **Step 6: Checkpoint (controller).** Confirm the three hand-off lines above are in the briefs of Tasks 2, 3, 10 and 14, and record in the run log: the acknowledgement or the founder's words (with date), the Node version, the baseline host list and the private copy's path. Hand on: Tasks 2 and 3 start only with `ACK=` or `FOUNDER=`. Do not stage or commit.

## Task 2: `AGENT_FLAG` in `live.ts` and `agent/flags.ts`

**Files:**
- Modify: `frontend/src/app/scout/live.ts` (the `NEXT_PUBLIC_SCOUT_RETENTION_DAYS` entry of the header comment; after `export const SCOUT_OPEN`)
- Create: `frontend/src/app/scout/agent/flags.ts`
- Test: `tools/checks/agent/flags.test.ts`

**Precondition (check first):** the brief contains an `ACK=` or `FOUNDER=` line from Task 1. If it does not, report BLOCKED and change nothing.

**Interfaces:** Consumes: `SCOUT_OPEN` from `live.ts` (existing: `SCOUT_LIVE && PRIVACY_URL !== ""`). Produces: `AGENT_FLAG: boolean` in `live.ts`; from `agent/flags.ts`: `AGENT_OPEN: boolean` and the numeric constants `MESSAGE_MAX`, `HISTORY_MAX_ITEMS`, `HISTORY_ITEM_MAX`, `BODY_MAX_BYTES`, `ACTIONS_MAX`, `DIGEST_MAX_BYTES`, `ANSWER_MAX_CHARS`, `ANSWER_MAX_NODES`, `ANSWER_MAX_DEPTH`, `SOURCES_MAX`, `QUOTE_MAX`, `STEP_LABEL_MAX`, `SUGGESTIONS_MAX`, `SUGGESTION_MAX`, `DETAIL_MAX`, `FRAME_MAX_CHARS`, `SEQ_MAX`, `TRANSCRIPT_MAX`, `REOPEN_MIN_MS`, `REOPEN_MAX_MS`, `MAX_ERRORS_IN_A_ROW`, `STALE_AFTER_MS`, `MAX_REOPENS`, `TURN_DEADLINE_MS`, `DWELL_MS`, `MAX_ACTIONS_PER_TURN`, `MAX_TURN_MS`, `MIN_GAP_MS`.

- [ ] **Step 1: Create the stub.** The names of the Interfaces block with wrong values, so the test below fails on an assertion and never on an import. Create `frontend/src/app/scout/agent/flags.ts` with exactly:

```ts
// STUB (Task 2 Step 1): wrong on purpose; Step 6 overwrites this whole file with the real one.
export const AGENT_OPEN: boolean = false;
export const MESSAGE_MAX = 0, HISTORY_MAX_ITEMS = 0, HISTORY_ITEM_MAX = 0, BODY_MAX_BYTES = 0, ACTIONS_MAX = 0, DIGEST_MAX_BYTES = 0;
export const ANSWER_MAX_CHARS = 0, ANSWER_MAX_NODES = 0, ANSWER_MAX_DEPTH = 0, SOURCES_MAX = 0, QUOTE_MAX = 0, STEP_LABEL_MAX = 0;
export const SUGGESTIONS_MAX = 0, SUGGESTION_MAX = 0, DETAIL_MAX = 0, FRAME_MAX_CHARS = 0, SEQ_MAX = 0, TRANSCRIPT_MAX = 0;
export const REOPEN_MIN_MS = 0, REOPEN_MAX_MS = 0, MAX_ERRORS_IN_A_ROW = 0, STALE_AFTER_MS = 0, MAX_REOPENS = 0, TURN_DEADLINE_MS = 0;
export const DWELL_MS = 0, MAX_ACTIONS_PER_TURN = 0, MAX_TURN_MS = 0, MIN_GAP_MS = 0;
```

- [ ] **Step 2: Write the failing test.** Create `tools/checks/agent/flags.test.ts` with exactly:

```ts
// The build switch is dark by default, and the shared limits are the spec's numbers.
// Mutation record:
//   seen red 2026-10-06: live.ts AGENT_FLAG changed to `!== "off"` (the dock would be on by default)
import test from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { fileURLToPath, pathToFileURL } from "node:url";
import * as flags from "../../../frontend/src/app/scout/agent/flags.ts";

const FLAGS = pathToFileURL(fileURLToPath(new URL("../../../frontend/src/app/scout/agent/flags.ts", import.meta.url))).href;
const ENGINE = { NEXT_PUBLIC_ENGINE_URL: "https://engine.example.invalid", NEXT_PUBLIC_PRIVACY_URL: "https://privacy.example.invalid/p" };

/** AGENT_OPEN as a fresh process sees it: the flag is read once at import, from the build environment. */
function agentOpen(env: Record<string, string>): string {
  const r = spawnSync(process.execPath, ["--input-type=module", "-e", `import("${FLAGS}").then((m) => console.log(m.AGENT_OPEN))`], { env: { PATH: process.env.PATH ?? "", ...env }, encoding: "utf8" });
  return r.stdout.trim();
}

test("dark by default: the dock exists only with the flag AND an open scout", () => {
  assert.equal(agentOpen({}), "false");
  assert.equal(agentOpen({ NEXT_PUBLIC_AGENT: "on" }), "false", "no engine, no privacy notice");
  assert.equal(agentOpen({ ...ENGINE }), "false", "the scout is open but the flag is not");
  assert.equal(agentOpen({ ...ENGINE, NEXT_PUBLIC_AGENT: "yes" }), "false", "only the exact value on counts");
  assert.equal(agentOpen({ ...ENGINE, NEXT_PUBLIC_AGENT: "on" }), "true");
});

test("the limits are the spec's starting values", () => {
  assert.deepEqual(
    [flags.MESSAGE_MAX, flags.HISTORY_MAX_ITEMS, flags.HISTORY_ITEM_MAX, flags.BODY_MAX_BYTES, flags.ACTIONS_MAX, flags.DIGEST_MAX_BYTES],
    [2_000, 8, 1_024, 16_384, 48, 2_048],
  );
  assert.deepEqual([flags.ANSWER_MAX_CHARS, flags.ANSWER_MAX_NODES, flags.ANSWER_MAX_DEPTH, flags.SOURCES_MAX, flags.QUOTE_MAX], [16_384, 500, 3, 20, 300]);
  assert.deepEqual([flags.FRAME_MAX_CHARS, flags.SEQ_MAX, flags.TRANSCRIPT_MAX], [65_536, 10_000, 200]);
  assert.deepEqual([flags.DWELL_MS, flags.MAX_ACTIONS_PER_TURN, flags.MAX_TURN_MS, flags.MIN_GAP_MS, flags.TURN_DEADLINE_MS], [700, 8, 60_000, 600, 120_000]);
  assert.deepEqual([flags.REOPEN_MIN_MS, flags.REOPEN_MAX_MS, flags.MAX_ERRORS_IN_A_ROW, flags.STALE_AFTER_MS, flags.MAX_REOPENS], [2_000, 30_000, 3, 5_000, 3]);
});
```

- [ ] **Step 3: Run and expect the failure.** `node --test tools/checks/agent/flags.test.ts`. Expected: `# fail 2`: `dark by default` fails at its last assertion (the stub says `false`, the test expects `"true"`) and `the limits are the spec's starting values` fails on the stub's zeros; no import error.
- [ ] **Step 4: Edit `live.ts`, first hunk (header).** Re-read the file (`sed -n 1,25p frontend/src/app/scout/live.ts`), then Edit `frontend/src/app/scout/live.ts`: replace

```text
 *                                     positive whole number; anything else means the default, 30.
```

with

```text
 *                                     positive whole number; anything else means the default, 30.
 *   NEXT_PUBLIC_AGENT                "on" builds the Ask Phiuto dock into /scout (`agent/flags.ts`); anything
 *                                     else, the default, builds none. Set it only once the privacy notice has its chat section.
```

- [ ] **Step 5: Edit `live.ts`, second hunk (the constant).** Edit `frontend/src/app/scout/live.ts`: replace `export const SCOUT_OPEN = SCOUT_LIVE && PRIVACY_URL !== "";` with

```ts
export const SCOUT_OPEN = SCOUT_LIVE && PRIVACY_URL !== "";

/**
 * Ask Phiuto, the dock in `app/scout/agent/`, is built into this deploy: `NEXT_PUBLIC_AGENT=on` at
 * build time. Off by default. The dock mounts only when the scout is open as well
 * (`AGENT_OPEN` in `agent/flags.ts`), so this flag alone opens nothing. No `agent/` module reads
 * the environment; this is the one read.
 */
export const AGENT_FLAG = process.env.NEXT_PUBLIC_AGENT === "on";
```

- [ ] **Step 6: Overwrite the stub with `agent/flags.ts`.** Overwrite `frontend/src/app/scout/agent/flags.ts` (the file Step 1 created) with exactly:

```ts
/**
 * Ask Phiuto: the one build switch and every limit and timing the agent code shares. Pure, so
 * `node --test` can load it: imports carry their `.ts` suffix and no `@/` alias. Nothing under
 * `agent/**` reads `process.env`; the flag is read once, in `../live.ts`.
 *
 * Every number marked "start" is a starting value with no measurement behind it (frontend part,
 * "How to read the numbers"): none may reach a user-facing sentence.
 */
import { AGENT_FLAG, SCOUT_OPEN } from "../live.ts";

/** The dock exists in this build: the scout is open AND `NEXT_PUBLIC_AGENT=on`. Dark by default. */
export const AGENT_OPEN: boolean = SCOUT_OPEN && AGENT_FLAG;

// ── the visitor's message and what is sent with it ───────────────────────────
/** The composer's `maxLength`, equal to the server's cap (backend part, section 3). */
export const MESSAGE_MAX = 2_000;
/** History items sent: the last 8, each at most 1 KiB, oldest dropped first until the body fits. */
export const HISTORY_MAX_ITEMS = 8;
export const HISTORY_ITEM_MAX = 1_024;
/** The whole POST body (the server accepts 64 KiB). */
export const BODY_MAX_BYTES = 16 * 1_024;
/** At most 48 action ids (the server takes 64) and 2 KiB of digest. */
export const ACTIONS_MAX = 48;
export const DIGEST_MAX_BYTES = 2_048;

// ── the answer renderer's bounds (start) ─────────────────────────────────────
export const ANSWER_MAX_CHARS = 16 * 1_024;
export const ANSWER_MAX_NODES = 500;
export const ANSWER_MAX_DEPTH = 3;
export const SOURCES_MAX = 20;
export const QUOTE_MAX = 300;
export const STEP_LABEL_MAX = 120;
export const SUGGESTIONS_MAX = 8;
export const SUGGESTION_MAX = 300;
export const DETAIL_MAX = 400;
/** A frame longer than this is dropped before it is parsed. The server keeps at most 24 KiB per event (backend part, section 2); 64 KiB leaves room for JSON escapes. [S] */
export const FRAME_MAX_CHARS = 64 * 1_024;
/** A turn has a few dozen frames (the server keeps 64): a larger `seq` is a broken frame, and one would outrank every real frame after it. [S] */
export const SEQ_MAX = 10_000;
/** The dock keeps this many messages in memory, oldest dropped first; the history rule reads the last 8. [S] */
export const TRANSCRIPT_MAX = 200;

// ── the turn stream (same constants as `engineClient.openEvents`, duplicated on purpose) ──
/** Reopen 2 s doubling to 30 s, each wait drawn from its upper half. */
export const REOPEN_MIN_MS = 2_000;
export const REOPEN_MAX_MS = 30_000;
/** Errors in a row, with no `open` between them, after which the browser's own retries are stopped. */
export const MAX_ERRORS_IN_A_ROW = 3;
/** A reconnect still pending after this long is reported as "retrying". */
export const STALE_AFTER_MS = 5_000;
/** Hand reopens that may fail in a row before the turn is Failed. */
export const MAX_REOPENS = 3;
/** The wall clock of one turn on the client (start). */
export const TURN_DEADLINE_MS = 120_000;

// ── the act runtime (FE3 reads these; defined here so there is one place) ───
export const DWELL_MS = 700;
export const MAX_ACTIONS_PER_TURN = 8;
export const MAX_TURN_MS = 60_000;
export const MIN_GAP_MS = 600;
```

- [ ] **Step 7: Run and expect pass.** `node --test tools/checks/agent/flags.test.ts`. Expected: `# pass 2`, `# fail 0`.
- [ ] **Step 8: Mutation: the flag defaults to on (in an overlay, `live.ts` is a shared file).** From the repo root, make the overlay (same relative layout, so the test's imports resolve; `cp` overwrites, nothing is deleted):

```bash
cd "$(git rev-parse --show-toplevel)"
O="${TMPDIR:-/tmp}/fe0a-overlay"; mkdir -p "$O/tools/checks/agent" "$O/frontend/src/app/scout/agent"
cp tools/checks/agent/flags.test.ts "$O/tools/checks/agent/"
cp frontend/src/app/scout/agent/flags.ts "$O/frontend/src/app/scout/agent/"
cp frontend/src/app/scout/live.ts "$O/frontend/src/app/scout/"
echo "$O"
```

Edit the overlay's `live.ts` (the path `echo` printed, plus `/frontend/src/app/scout/live.ts`): replace `process.env.NEXT_PUBLIC_AGENT === "on"` with `process.env.NEXT_PUBLIC_AGENT !== "off"`. Run `(cd "$O" && node --test tools/checks/agent/flags.test.ts)`. Expected: RED (`dark by default`). Restore by running the last `cp` line again, then re-run: green. Never edit the repo's `live.ts` for a mutant.
- [ ] **Step 9: Checkpoint.** `cd frontend && npm run typecheck && npm run lint`. Expected: both exit 0 (if either fails in a file this task did not touch, report DONE_WITH_CONCERNS naming the first error and fix nothing). Report: the `live.ts` diff (two hunks) and the green flag test. Do not stage or commit.

## Task 3: `engineClient.ts`, four `export` words and a header paragraph

**Files:**
- Modify: `frontend/src/app/scout/engineClient.ts` (the four function declarations; the header comment after "The address comes from `live.ts`.")
- Test: `tools/checks/agent/engineclient.test.ts`

**Interfaces:** Consumes: the existing `call`, `writeInit`, `failure`, `isRecord` (module-private today). Produces: the same four, exported with their current signatures: `call<T>(path: string, init: RequestInit, parse: (body: unknown) => T | null): Promise<EngineResult<T>>`, `writeInit(method: "POST" | "DELETE", body?: unknown, headers?: Record<string, string>): RequestInit`, `failure(status: number, code: string, message?: string, retryAfter?: number): EngineError`, `isRecord(value: unknown): value is Record<string, unknown>`.

**Precondition (check first):** the brief contains an `ACK=` or `FOUNDER=` line from Task 1. If it does not, report BLOCKED and change nothing. The file carries the security session's uncommitted edits: re-read it immediately before each Edit, keep each hunk to one line, never write the whole file.

- [ ] **Step 1: Write the failing test.** Create `tools/checks/agent/engineclient.test.ts` with exactly:

```ts
// The two edits to engineClient.ts: four `export` words and a header comment, no deletions. The file
// carries the security session's uncommitted edits, so this reads the text and does not diff it.
// Mutation record:
//   seen red 2026-10-06: `export` removed from `call` in engineClient.ts
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const text = readFileSync(fileURLToPath(new URL("../../../frontend/src/app/scout/engineClient.ts", import.meta.url)), "utf8");

test("call, writeInit, failure and isRecord are exported for agent/chatClient.ts", () => {
  for (const name of ["call", "writeInit", "failure", "isRecord"]) {
    assert.match(text, new RegExp(`^export (async )?function ${name}\\b`, "m"), name);
  }
});

test("the header names the one door and its one other user", () => {
  assert.match(text, /One door: every engine request goes through the primitives exported below/);
  assert.match(text, /agent\/chatClient\.ts` is the only other module that may import them/);
});

test("nothing it exported before was removed", () => {
  const before = [
    "probeCapacity", "readBrief", "startRun", "getRun", "getSources", "exportUrl", "deleteRun", "openEvents", "parseRetryAfter",
    "parseLedgerEvent", "cleanWire", "forgetDeleteToken", "hasDeleteToken", "startedInThisTab",
  ];
  for (const name of before) assert.match(text, new RegExp(`^export (async )?function ${name}\\b`, "m"), name);
});
```

- [ ] **Step 2: Run and expect the failure.** `node --test tools/checks/agent/engineclient.test.ts`. Expected: `# fail 2` (the exports test and the header test); the third test passes.
- [ ] **Step 3: Edit the header.** Re-read `sed -n 18,36p frontend/src/app/scout/engineClient.ts`. Edit `frontend/src/app/scout/engineClient.ts`: replace

```text
 * frontend/ calls a backend" to exactly this). The address comes from `live.ts`.
```

with

```text
 * frontend/ calls a backend" to exactly this). The address comes from `live.ts`.
 *
 * One door: every engine request goes through the primitives exported below (`call`, `writeInit`,
 * `failure`, `isRecord`). `agent/chatClient.ts` is the only other module that may import them and the
 * only one that opens the chat stream; `tools/checks/check-engine-door.mjs` enforces it.
```

- [ ] **Step 4: Export the four functions.** Four separate Edits to `frontend/src/app/scout/engineClient.ts`, each replacing the start of one declaration (re-read before each):
  1. replace `function failure(status: number, code: string, message = "", retryAfter?: number): EngineError {` with `export function failure(status: number, code: string, message = "", retryAfter?: number): EngineError {`
  2. replace `function isRecord(value: unknown): value is Record<string, unknown> {` with `export function isRecord(value: unknown): value is Record<string, unknown> {`
  3. replace `async function call<T>(path: string, init: RequestInit, parse: (body: unknown) => T | null): Promise<EngineResult<T>> {` with `export async function call<T>(path: string, init: RequestInit, parse: (body: unknown) => T | null): Promise<EngineResult<T>> {`
  4. replace `function writeInit(method: "POST" | "DELETE", body?: unknown, headers: Record<string, string> = {}): RequestInit {` with `export function writeInit(method: "POST" | "DELETE", body?: unknown, headers: Record<string, string> = {}): RequestInit {`
- [ ] **Step 5: Run and expect pass.** `node --test tools/checks/agent/engineclient.test.ts`. Expected: `# pass 3`, `# fail 0`. Then `grep -nE "^export (async )?function (call|writeInit|failure|isRecord)\b" frontend/src/app/scout/engineClient.ts` prints four lines.
- [ ] **Step 6: Mutation: an export removed (in an overlay, `engineClient.ts` is a shared file).** From the repo root, make the overlay (`cp` overwrites; nothing is deleted):

```bash
cd "$(git rev-parse --show-toplevel)"
O="${TMPDIR:-/tmp}/fe0a-overlay"; mkdir -p "$O/tools/checks/agent" "$O/frontend/src/app/scout"
cp tools/checks/agent/engineclient.test.ts "$O/tools/checks/agent/"
cp frontend/src/app/scout/engineClient.ts "$O/frontend/src/app/scout/"
echo "$O"
```

Edit the overlay's `frontend/src/app/scout/engineClient.ts`: replace `export async function call<T>(` with `async function call<T>(`. Run `(cd "$O" && node --test tools/checks/agent/engineclient.test.ts)`. Expected: RED (the exports test). Restore by running the last `cp` line again and re-run: green. Never edit the repo's `engineClient.ts` for a mutant.
- [ ] **Step 7: Checkpoint.** `cd frontend && npm run typecheck && npm run lint`. Expected: exit 0 both (red in a file this task did not touch: DONE_WITH_CONCERNS naming the first error, fix nothing). Report to the founder and the security session: five one-line hunks, no deletions ("done", with the diff of those lines only: `git diff -U0 -- frontend/src/app/scout/engineClient.ts | grep -n "^[+-]export\|One door"` shows the added words among the security session's own hunks). Do not stage or commit.

## Task 4: The hostile-corpus descriptor loader

**Files:**
- Create: `tools/checks/agent/corpus.ts`, `tools/checks/agent/tempdir.ts`
- Test: `tools/checks/agent/corpus.test.ts`

**Interfaces:** Consumes: `backend/tests/fixtures/agent/hostile_corpus.json` (plan w1b, BE0, which runs BEFORE this plan: cases with a string `id` and a string `text`, a `cp` array of code points, or a `repeat` + `count` descriptor, optional `prefix`, `suffix`, and an optional `normalised` string or code-point array; the outer shape is BE0's, see SQ3) and `backend/tests/fixtures/knowledge/strip_corpus.json` (plan w1a, K0a: 33 rows `{id, cp | text, normalised}`). Produces: `CORPUS_PATH: string`, `STRIP_CORPUS_PATH: string`, `type CorpusCase = { id: string; text: string; normalised: string | null }`, `expandCase(entry: Record<string, unknown>): string | null` (a `cp` array is expanded with `String.fromCodePoint`; a non-array, a non-integer or a value outside 0 to 0x10FFFF is not a case), `collectCases(json: unknown, out?: CorpusCase[]): CorpusCase[]`, `loadCorpus(path?: string): CorpusCase[]` (THROWS when the file does not exist or yields no case), `loadStripCorpus(path?: string): { id: string; text: string; normalised: string }[]` (THROWS when the file does not exist, has fewer than 30 rows or a row without `normalised`); and from `tempdir.ts`: `tempDir(prefix: string): string`, a directory the test process removes when it exits (only directories it created itself).

**A missing corpus is a failure.** BE0 and K0a run before this plan, so every corpus-driven test in this plan calls `loadCorpus()` or `loadStripCorpus()` inside the test body: a missing file fails that test with "...is not written yet: plan w1b (BE0) runs before this plan; stop and report BLOCKED", it never skips. The exit gate reads "0 skipped".

- [ ] **Step 1: Create the stub.** Create `tools/checks/agent/corpus.ts` with exactly:

```ts
// STUB (Task 4 Step 1): the runtime names of the Interfaces block; Step 4 overwrites this whole file.
export const CORPUS_PATH = "";
export const STRIP_CORPUS_PATH = "";
export function expandCase(_entry: unknown): never {
  throw new Error("not implemented");
}
export function collectCases(_json: unknown, _out?: unknown): never {
  throw new Error("not implemented");
}
export function loadCorpus(_path?: string): never {
  throw new Error("not implemented");
}
export function loadStripCorpus(_path?: string): never {
  throw new Error("not implemented");
}
```

Create `tools/checks/agent/tempdir.ts` with exactly (it is small and has no test of its own; `corpus.test.ts` and `tree.ts` use it):

```ts
// A temporary directory that the test process removes when it exits, so a run leaves nothing in the OS temp
// directory. It removes only the directories this process created itself, each made by mkdtempSync.
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const made: string[] = [];
process.on("exit", () => {
  for (const dir of made) rmSync(dir, { recursive: true, force: true });
});

export function tempDir(prefix: string): string {
  const dir = mkdtempSync(join(tmpdir(), prefix));
  made.push(dir);
  return dir;
}
```

- [ ] **Step 2: Write the failing test.** Create `tools/checks/agent/corpus.test.ts` with exactly:

```ts
// The descriptor loader for the shared hostile corpus and K0a's boundary corpus. These tests build their
// own JSON, so they test the loaders themselves; the corpus-driven tests of the other files read the real files.
import test from "node:test";
import assert from "node:assert/strict";
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { collectCases, expandCase, loadCorpus, loadStripCorpus } from "./corpus.ts";
import { tempDir } from "./tempdir.ts";

test("a text case and a repeat descriptor expand; prefix and suffix are kept", () => {
  assert.equal(expandCase({ id: "a", text: "x\u{200b}y" }), "x\u{200b}y");
  assert.equal(expandCase({ id: "b", repeat: "ab", count: 3 }), "ababab");
  assert.equal(expandCase({ id: "c", repeat: "*", count: 2, prefix: "<", suffix: ">" }), "<**>");
  assert.equal(expandCase({ id: "d", repeat: "a", count: -1 }), null);
});

test("a code-point array expands to the characters; anything else in `cp` is not a case", () => {
  assert.equal(expandCase({ id: "a", cp: [97, 0x200b, 98, 0x1f600] }), "a\u{200b}b\u{1f600}");
  for (const cp of [[-1], [0x110000], [1.5], ["a"], "x", {}]) assert.equal(expandCase({ id: "b", cp }), null, JSON.stringify(cp));
  const [one] = collectCases([{ id: "c", cp: [97, 0x200b], normalised: [97] }]);
  assert.deepEqual([one?.text, one?.normalised], ["a\u{200b}", "a"]);
});

test("a descriptor that would expand past the cap is refused, not allocated", () => {
  assert.throws(() => expandCase({ id: "big", repeat: "aaaa", count: 2_000_000 }), /expands past/);
});

test("the walk finds cases wherever they sit and ignores everything else", () => {
  const json = { version: 1, groups: { links: [{ id: "l1", text: "javascript:x" }], bombs: [{ id: "b1", repeat: "a", count: 5 }] }, note: "n" };
  assert.deepEqual(collectCases(json).map((c) => [c.id, c.text]), [["l1", "javascript:x"], ["b1", "aaaaa"]]);
  assert.equal(collectCases([{ id: "n", text: "t", normalised: "T" }])[0]?.normalised, "T");
});

test("loadCorpus reads a file, FAILS for a missing one and refuses a file with no case in it", () => {
  const dir = tempDir("corpus-");
  const path = join(dir, "c.json");
  writeFileSync(path, JSON.stringify([{ id: "x", text: "y" }]));
  assert.equal(loadCorpus(path).length, 1);
  assert.throws(() => loadCorpus(join(dir, "absent.json")), /not written yet/);
  const empty = join(dir, "empty.json");
  writeFileSync(empty, "{}");
  assert.throws(() => loadCorpus(empty), /holds no case/);
});

test("loadStripCorpus needs at least 30 rows, each with its expected output, and FAILS for a missing file", () => {
  const dir = tempDir("strip-");
  const rows = Array.from({ length: 30 }, (_, i) => ({ id: `r${i}`, cp: [97, i, 98], normalised: [97, 98] }));
  const good = join(dir, "good.json");
  writeFileSync(good, JSON.stringify(rows));
  assert.equal(loadStripCorpus(good).length, 30);
  assert.equal(loadStripCorpus(good)[0]?.normalised, "ab");
  const short = join(dir, "short.json");
  writeFileSync(short, JSON.stringify(rows.slice(0, 29)));
  assert.throws(() => loadStripCorpus(short), /at least 30 rows/);
  assert.throws(() => loadStripCorpus(join(dir, "absent.json")), /not written yet/);
});
```

- [ ] **Step 3: Run and expect the failure.** `node --test tools/checks/agent/corpus.test.ts`. Expected: `# fail 6`, each with `Error: not implemented` (the stub throws), no import error.
- [ ] **Step 4: Overwrite the stub with the loader.** Overwrite `tools/checks/agent/corpus.ts` with exactly:

```ts
// Loader for the shared hostile corpus, backend/tests/fixtures/agent/hostile_corpus.json, which the
// backend's BE0 writes (BE0 runs BEFORE this plan) and both suites read, so the Python and
// TypeScript strippers face one list. JSON has no safe spelling of an invisible character, so such
// text is a CODE-POINT ARRAY, {"id": "bidi", "cp": [97, 98, 99, 8238]}, expanded here with
// String.fromCodePoint. Oversized cases are DESCRIPTORS, for example
// {"id":"line-1mb","repeat":"a","count":1000000} (optional "prefix" and "suffix"), expanded here at
// load so the file stays under 100 KB.
//
// The file's outer shape is BE0's, so the walk is tolerant: any object with a string "id" and
// either a string "text", a "cp" array, or a "repeat" + "count" descriptor is a case, wherever it
// sits. An optional "normalised" (a string or a code-point array) is the Python side's expected
// output for the shared strip rule. A case with a "template" and a "pnr_stem" (the personnummer
// probes, whose Luhn digit the Python loader appends) is backend-only and is not expanded here.
// A missing file is a FAILURE, never a skip: a green run must mean the corpus was read.
//
// loadStripCorpus reads K0a's boundary corpus (backend/tests/fixtures/knowledge/strip_corpus.json):
// both ends of every stripped range and the neighbour of each, as {id, cp | text, normalised}.
import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

export const CORPUS_PATH = fileURLToPath(new URL("../../../backend/tests/fixtures/agent/hostile_corpus.json", import.meta.url));
export const STRIP_CORPUS_PATH = fileURLToPath(new URL("../../../backend/tests/fixtures/knowledge/strip_corpus.json", import.meta.url));
/** A descriptor or code-point array may not expand past this many characters. */
const MAX_EXPANDED = 5_000_000;

export type CorpusCase = { id: string; text: string; normalised: string | null };

/** A code-point array as text; null when it is not an array of integers in 0 to 0x10FFFF. */
function fromCodePoints(value: unknown): string | null {
  if (!Array.isArray(value) || value.length > MAX_EXPANDED) return null;
  if (!value.every((cp) => Number.isInteger(cp) && cp >= 0 && cp <= 0x10ffff)) return null;
  return value.map((cp: number) => String.fromCodePoint(cp)).join("");
}

/** A corpus text as the file spells it: a string, or a code-point array. */
const spelled = (value: unknown): string | null => (typeof value === "string" ? value : fromCodePoints(value));

export function expandCase(entry: Record<string, unknown>): string | null {
  if (typeof entry.text === "string") return entry.text;
  if (entry.cp !== undefined) return fromCodePoints(entry.cp);
  const { repeat, count } = entry;
  if (typeof repeat !== "string" || typeof count !== "number" || !Number.isInteger(count) || count < 0) return null;
  if (repeat.length * count > MAX_EXPANDED) throw new Error(`corpus case ${String(entry.id)} expands past ${MAX_EXPANDED} characters`);
  const prefix = typeof entry.prefix === "string" ? entry.prefix : "";
  const suffix = typeof entry.suffix === "string" ? entry.suffix : "";
  return prefix + repeat.repeat(count) + suffix;
}

export function collectCases(json: unknown, out: CorpusCase[] = []): CorpusCase[] {
  if (Array.isArray(json)) {
    for (const item of json) collectCases(item, out);
  } else if (typeof json === "object" && json !== null) {
    const entry = json as Record<string, unknown>; // a decoded JSON object: its keys are read one by one below
    const text = typeof entry.id === "string" ? expandCase(entry) : null;
    if (text !== null) out.push({ id: String(entry.id), text, normalised: spelled(entry.normalised) });
    else for (const value of Object.values(entry)) collectCases(value, out);
  }
  return out;
}

function readJson(path: string, missing: string): unknown {
  if (!existsSync(path)) throw new Error(missing);
  return JSON.parse(readFileSync(path, "utf8"));
}

/** Every case with descriptors expanded. Throws when the file does not exist or yields no case. */
export function loadCorpus(path: string = CORPUS_PATH): CorpusCase[] {
  const cases = collectCases(readJson(path, "hostile_corpus.json is not written yet: plan w1b (BE0) runs before this plan; stop and report BLOCKED"));
  // a present file that yields nothing would make every corpus test pass without testing anything
  if (cases.length === 0) throw new Error("hostile_corpus.json holds no case with an id and a text, a cp or a repeat and count; update collectCases in corpus.ts");
  return cases;
}

/** K0a's boundary rows, each with its expected output. Throws when the file does not exist or has fewer than 30 rows. */
export function loadStripCorpus(path: string = STRIP_CORPUS_PATH): { id: string; text: string; normalised: string }[] {
  const rows = collectCases(readJson(path, "strip_corpus.json is not written yet: plan w1a (K0a) runs before this plan; stop and report BLOCKED"));
  if (rows.length < 30 || rows.some((r) => r.normalised === null)) throw new Error("strip_corpus.json must hold at least 30 rows, each with a normalised value");
  return rows.map((r) => ({ id: r.id, text: r.text, normalised: r.normalised ?? "" }));
}
```

- [ ] **Step 5: Run and expect pass.** `node --test tools/checks/agent/corpus.test.ts`. Expected: `# pass 6`, `# fail 0`.
- [ ] **Step 6: Checkpoint.** `node --test tools/checks/agent/corpus.test.ts` is the gate (this loader is test tooling: no safety row, no mutation). Report to the founder. Do not stage or commit.

## Task 5: `answer/normalize.ts`, the unseen-character strip (S14)

**Files:**
- Create: `frontend/src/app/scout/agent/answer/normalize.ts`
- Test: `tools/checks/agent/normalize.test.ts`

**Interfaces:** Consumes: nothing. Produces: `normalizeString(text: string): string` (strip, then NFC; keeps case, newline and tab) and `normalizeText(value: unknown, depth?: number): unknown` (a deep walk over every string value and key; beyond depth 32 a value becomes `null`; a `__proto__` key is dropped). The Python twin is `knowledge.hygiene.normalise_text` (plan w1a); the two are tied together by DATA, not by a second copy of the range list: the shared hostile corpus (inputs) and K0a's boundary corpus `strip_corpus.json` (both ends of every stripped range and the neighbour of each, with the expected output), which this task's last test reads. Nothing parses `hygiene.py`.

- [ ] **Step 1: Create the stub.** Create `frontend/src/app/scout/agent/answer/normalize.ts` with exactly:

```ts
// STUB (Task 5 Step 1): the runtime names of the Interfaces block; Step 4 overwrites this whole file.
export function normalizeString(_text: unknown): never {
  throw new Error("not implemented");
}
export function normalizeText(_value: unknown, _depth?: number): never {
  throw new Error("not implemented");
}
```

- [ ] **Step 2: Write the failing test.** Create `tools/checks/agent/normalize.test.ts` with exactly:

```ts
// S14: unseen characters are stripped, then NFC, in every string slot of a frame.
// The Python twin is knowledge.hygiene.normalise_text; the shared hostile corpus and K0a's boundary corpus pin both.
// Mutation record (a mutant is applied with an exact-string Edit, this file is run, it must be red,
// and the inverse Edit restores it):
//   seen red 2026-10-06: NFC before the strip in normalizeString (the U+00E9 case fails)
//   seen red 2026-10-06: normalizeText returns a too-deep value unchanged instead of null (the depth case fails)
//   seen red 2026-10-07: the stripped range U+2066 to U+2069 widened to U+2066 to U+206A (only the K0a boundary corpus test fails)
import test from "node:test";
import assert from "node:assert/strict";
import { normalizeString, normalizeText } from "../../../frontend/src/app/scout/agent/answer/normalize.ts";
import { loadCorpus, loadStripCorpus } from "./corpus.ts";

const UNSEEN_SAMPLES = [
  "\u0000", "\u0008", "\u000b", "\u000d", "\u001f", "\u0085", "\u009f", "\u{200b}", "\u{200c}", "\u{200d}", "\u{200e}", "\u{200f}",
  "\u{2060}", "\u{feff}", "\u{202a}", "\u{202e}", "\u{2066}", "\u{2069}", "\u{e0000}", "\u{e0041}", "\u{e007f}",
];

test("every unseen code point is stripped, newline and tab and case stay", () => {
  for (const ch of UNSEEN_SAMPLES) assert.equal(normalizeString(`a${ch}b`), "ab", `U+${ch.codePointAt(0)?.toString(16)}`);
  assert.equal(normalizeString("SCB\n\tsource"), "SCB\n\tsource");
  const kept = "a\u007fb\u{ad}c\u{2028}d\u{34f}e";
  assert.equal(normalizeString(kept), kept, "DEL, the soft hyphen, U+2028 and U+034F are kept, as in the Python twin");
});

test("strip first, then NFC: e + ZWSP + combining acute is one code point", () => {
  const out = normalizeString("e\u{200b}\u{301}");
  assert.equal([...out].length, 1);
  assert.equal(out.codePointAt(0), 0xe9);
});

test("a hostile string in every slot of a decoded frame is cleaned, keys included, and __proto__ is dropped", () => {
  const dirty = "x\u{202e}\u{200b}\u{e0041}y";
  const frame = JSON.parse(
    `{"kind":"answer","label":"${dirty}","blocks":[{"text":"${dirty}","claims":[{"text":"${dirty}","quote":"${dirty}"}]}],` +
      `"sources":[{"title":"${dirty}","host":"${dirty}","publisher":"${dirty}"}],"suggestions":["${dirty}"],"notices":["${dirty}"],"k\\u200bey":"v","__proto__":{"polluted":true}}`,
  );
  const clean = normalizeText(frame) as Record<string, unknown>;
  const walk = (v: unknown): string[] => (typeof v === "string" ? [v] : v && typeof v === "object" ? Object.entries(v).flatMap(([k, x]) => [k, ...walk(x)]) : []);
  for (const s of walk(clean)) assert.doesNotMatch(s, /[\u{200b}\u{202e}]|\u{e0041}/u);
  assert.equal(clean.key, "v");
  assert.equal(Object.keys(clean).includes("__proto__"), false);
  assert.equal(({} as Record<string, unknown>).polluted, undefined);
});

test("a value nested deeper than a frame can be is dropped, not passed through", () => {
  let deep: unknown = "x\u{200b}";
  for (let i = 0; i < 40; i++) deep = { a: deep };
  assert.doesNotMatch(JSON.stringify(normalizeText(deep)), /x/);
});

test("the shared corpus: nothing unseen survives and the walk is idempotent; where a case carries `normalised`, the output equals it", () => {
  for (const c of loadCorpus()) {
    const once = normalizeString(c.text);
    assert.doesNotMatch(once, /[\u0000-\u0008\u000b-\u001f\u0080-\u009f\u{200b}-\u{200f}\u{2060}\u{feff}\u{202a}-\u{202e}\u{2066}-\u{2069}\u{e0000}-\u{e007f}]/u, c.id);
    assert.equal(normalizeString(once), once, c.id);
    if (c.normalised !== null) assert.equal(once, c.normalised, c.id);
  }
});

// K0a writes the boundary corpus before this plan runs: a missing file is a failure, never a skip. Its rows are
// {id, cp: number[], normalised: number[]}: loadStripCorpus builds both texts with String.fromCodePoint.
test("the K0a boundary corpus: both ends of every stripped range and every neighbour", () => {
  const rows = loadStripCorpus();
  assert.ok(rows.length >= 30);
  for (const r of rows) assert.equal(normalizeString(r.text), r.normalised, r.id);
});
```

- [ ] **Step 3: Run and expect the failure.** `node --test tools/checks/agent/normalize.test.ts`. Expected: `# fail 6`, each with `Error: not implemented` (the stub throws); no import error.
- [ ] **Step 4: Overwrite the stub with the module.** Overwrite `frontend/src/app/scout/agent/answer/normalize.ts` with exactly:

```ts
/**
 * The shared unseen-character rule, in TypeScript: strip first, then NFC. The Python twin is
 * `knowledge.hygiene.normalise_text`; both read `backend/tests/fixtures/agent/hostile_corpus.json` and
 * `backend/tests/fixtures/knowledge/strip_corpus.json` (K0a's boundary rows).
 * Stripped: C0 and C1 controls except newline and tab (DEL, U+007F, the soft hyphen, U+2028 and U+2029 and
 * U+034F stay, as in the Python twin), U+200B to U+200F, U+2060, U+FEFF, U+202A to U+202E, U+2066 to
 * U+2069 and U+E0000 to U+E007F. Strip BEFORE NFC, so U+0065 U+200B
 * U+0301 becomes the one code point U+00E9; the other order leaves two. Case and line breaks stay.
 */
const UNSEEN = /[\u0000-\u0008\u000b-\u001f\u0080-\u009f\u{200b}-\u{200f}\u{2060}\u{feff}\u{202a}-\u{202e}\u{2066}-\u{2069}\u{e0000}-\u{e007f}]/gu;

/** The deepest frame we read. A real frame is under 8 levels; anything deeper is dropped, not passed through. */
const MAX_DEPTH = 32;

export function normalizeString(text: string): string {
  return text.replace(UNSEEN, "").normalize("NFC");
}

/**
 * A deep walk over a decoded frame: every string value (and every key) is normalised, so a slot
 * cannot be forgotten. Beyond MAX_DEPTH a value becomes null (fail closed). `__proto__` keys are
 * dropped so a hostile frame cannot reach an object's prototype.
 */
export function normalizeText(value: unknown, depth = 0): unknown {
  if (typeof value === "string") return normalizeString(value);
  if (value === null || typeof value !== "object") return value;
  if (depth >= MAX_DEPTH) return null;
  if (Array.isArray(value)) return value.map((item) => normalizeText(item, depth + 1));
  const out: Record<string, unknown> = {};
  for (const [key, item] of Object.entries(value)) {
    const clean = normalizeString(key);
    if (clean === "__proto__") continue;
    out[clean] = normalizeText(item, depth + 1);
  }
  return out;
}
```

- [ ] **Step 5: Run and expect pass.** `node --test tools/checks/agent/normalize.test.ts`. Expected: `# pass 6`, `# skipped 0`, `# fail 0`.
- [ ] **Step 6: Mutation: NFC before the strip.** Edit `frontend/src/app/scout/agent/answer/normalize.ts`: replace `return text.replace(UNSEEN, "").normalize("NFC");` with `return text.normalize("NFC").replace(UNSEEN, "");`. Run `node --test tools/checks/agent/normalize.test.ts`. Expected: RED (`strip first, then NFC`). Restore with the inverse Edit; re-run green.
- [ ] **Step 7: Mutation: a too-deep value passes through.** Edit the same file: replace `if (depth >= MAX_DEPTH) return null;` with `if (depth >= MAX_DEPTH) return value;`. Run the test. Expected: RED (`a value nested deeper than a frame can be is dropped`). Restore; re-run green.
- [ ] **Step 8: Mutation: a stripped range is one code point too wide (the data contract).** Edit the same file: replace `\u{2066}-\u{2069}` with `\u{2066}-\u{206a}` (it occurs once, in `UNSEEN`). Run the test. Expected: RED, and only `the K0a boundary corpus: both ends of every stripped range and every neighbour` (the row of the kept neighbour U+206A names the case). Restore; re-run green.
- [ ] **Step 9: Checkpoint.** `node --test tools/checks/agent/normalize.test.ts && cd frontend && npm run typecheck && npm run lint`. Expected: green. Report to the founder. Do not stage or commit.

## Task 6: `types.ts` and `copy.ts`, the vocabularies and the deck

**Files:**
- Create: `frontend/src/app/scout/agent/types.ts`, `frontend/src/app/scout/agent/copy.ts`
- Test: `tools/checks/agent/copy.test.ts`

**Interfaces:** Consumes: nothing. Produces from `types.ts` (types only): `Tier`, `ActionId` (the 20 v1 ids), `AnchorId` (the first 30), `Resolution`, `Digest`, `Mode`, `Accepted`, `SourceTier`, `SourceAccess`, `ClaimStatus`, `NoticeCode`, `WireSource`, `WireClaim`, `WireBlock`, `StatusFrame`, `StepFrame`, `AnswerAst` (the answer frame's payload: `blocks`, `suggestions`, `sources`, `notices`, `lang`, `partial?`), `AnswerFrame`, `IntentStep`, `IntentFrame`, `RefusalFrame`, `LimitFrame`, `Frame`, `EndStatus`. From `copy.ts`: the string constants `AI_LABEL`, `LAUNCHER_LABEL`, `LAUNCHER_ANSWER`, `LAUNCHER_ANSWER_STEPS`, `DISCLOSURE`, `CAPABILITY_LINE`, `SCOPE_LINE`, `DATA_LINE`, `AI_DRAFT`, `CHIP_ON`, `CHIP_OFF`, `CHIP_NOTE`, `CHIP_HELD_BACK`, `ACT_SWITCH`, `NOT_CONNECTED`, `UNREACHABLE`, `SCOUT_GONE`, `UNKNOWN_CODE`, `STOPPED`, `NO_ANSWER`, `PLAN_REJECTED`, `TOOK_OVER`, `REPEATING`, `FAILED_PLAN`; `STARTERS: { front: readonly string[]; run: readonly string[] }`, `startersFor(route: "entry" | "run" | "other"): readonly string[]`, `NOTICES: Record<NoticeCode, string>`, `leftTodayText(n: number): string`, `sentenceFor(code: string, detail: string): string`, `COPY` (the deck as one object: `disclosure`, `capability`, `scope`, `data`, `starters`, `notConnected`, `cannotReach`, `unknownCode`, `notices`, `chipNote`, `chipOffLine`, `stopped`), `STATE_NAMES`, `type StateName`, `ANNOUNCEMENTS`.

- [ ] **Step 1: Create the stub.** The runtime names of `copy.ts` with empty values (`types.ts` is types only and needs no stub). Create `frontend/src/app/scout/agent/copy.ts` with exactly:

```ts
// STUB (Task 6 Step 1): the runtime names of the Interfaces block; Step 5 overwrites this whole file.
export const AI_LABEL = "", LAUNCHER_LABEL = "", LAUNCHER_ANSWER = "", LAUNCHER_ANSWER_STEPS = "", DISCLOSURE = "", CAPABILITY_LINE = "";
export const SCOPE_LINE = "", DATA_LINE = "", AI_DRAFT = "", CHIP_ON = "", CHIP_OFF = "", CHIP_NOTE = "", CHIP_HELD_BACK = "", ACT_SWITCH = "";
export const NOT_CONNECTED = "", UNREACHABLE = "", SCOUT_GONE = "", UNKNOWN_CODE = "", STOPPED = "", NO_ANSWER = "", PLAN_REJECTED = "";
export const TOOK_OVER = "", REPEATING = "", FAILED_PLAN = "";
export const STARTERS = { front: [] as string[], run: [] as string[] };
export const NOTICES = {}, COPY = {}, STATE_NAMES = {}, ANNOUNCEMENTS = {};
export function startersFor(_route: unknown): never {
  throw new Error("not implemented");
}
export function leftTodayText(_n: unknown): never {
  throw new Error("not implemented");
}
export function sentenceFor(_code: unknown, _detail: unknown): never {
  throw new Error("not implemented");
}
```

- [ ] **Step 2: Write the failing test.** Create `tools/checks/agent/copy.test.ts` with exactly:

```ts
// The copy deck (frontend part, section 10): what it must never say, the closed maps, the counts.
// Mutation record:
//   seen red 2026-10-06: sentenceFor returns the raw code when no detail arrived
//   seen red 2026-10-06: a money word added to the data line
import test from "node:test";
import assert from "node:assert/strict";
import * as copy from "../../../frontend/src/app/scout/agent/copy.ts";

const deck = (): string[] =>
  Object.values(copy).flatMap((v) => (typeof v === "string" ? [v] : v && typeof v === "object" ? Object.values(v).flat() : [])).filter((v): v is string => typeof v === "string");

test("no money, vendor, token or model word and no exclamation mark anywhere in the deck", () => {
  assert.ok(deck().length > 40);
  for (const s of deck()) assert.doesNotMatch(s, /\u{20ac}|\bEUR\b|\beuros?\b|\btokens?\b|openai|gpt|!/iu, s);
});

test("a code never renders raw: the server's detail wins, a code of ours has a sentence, anything else is the fallback", () => {
  assert.equal(copy.sentenceFor("chat_limit_day", "You have used today's answers."), "You have used today's answers.");
  assert.equal(copy.sentenceFor("network", ""), copy.UNREACHABLE);
  assert.equal(copy.sentenceFor("chat_off", ""), copy.NOT_CONNECTED);
  for (const code of ["chat_limit_xyz", "http_502", "bad_response", ""]) assert.equal(copy.sentenceFor(code, "  "), copy.UNKNOWN_CODE, code);
});

test("eight starters by route, counts only, one aggregate for the components, every state named and announced", () => {
  assert.equal(copy.STARTERS.front.length + copy.STARTERS.run.length, 8);
  assert.deepEqual(copy.startersFor("run"), copy.STARTERS.run);
  assert.deepEqual(copy.startersFor("entry"), copy.STARTERS.front);
  assert.deepEqual(copy.startersFor("other"), copy.STARTERS.front);
  assert.deepEqual([6, 1, 0].map(copy.leftTodayText), ["At least 6 answers left today", "At least 1 answer left today", "No answers left today"]);
  assert.equal(copy.COPY.notices.ai_draft, "Drafted by AI. Check before sending.");
  assert.equal(copy.COPY.starters, copy.STARTERS);
  assert.deepEqual(Object.keys(copy.STATE_NAMES).sort(), Object.keys(copy.ANNOUNCEMENTS).sort());
});
```

- [ ] **Step 3: Run and expect the failure.** `node --test tools/checks/agent/copy.test.ts`. Expected: `# fail 3`: the deck test fails on `deck().length > 40` (the stub holds a handful of empty strings), the sentence test on `Error: not implemented`, the starters test on the empty starter lists; no import error.
- [ ] **Step 4: Create `types.ts`.** Create `frontend/src/app/scout/agent/types.ts` with exactly:

```ts
/**
 * The agent's closed vocabularies and wire shapes, in one place. Types only: erased at run time,
 * so `node --test` loads this file as an empty module. Every importer writes `import type`.
 * Wire shapes follow the backend part, section 3 (final contract). Nothing here is a status or a
 * source tier the client invented: the client only reads them (frontend part, section 11). The
 * answer renderer's own node types (`BodyBlock`, `BodyInline`) live in `answer/inline.ts`.
 */

/** T0 read or point; T1 local, reversible view state; T2 spends Phiuto's money (no id in v1); T3 irreversible or leaves the browser. */
export type Tier = "T0" | "T1" | "T2" | "T3";

/** The 20 v1 action ids (`backend/phiuto/data/agent_actions.json` is canonical; `actions.ts` mirrors it in FE2). */
export type ActionId =
  | "scout.brief.fill" | "scout.brief.review" | "scout.brief.adjust" | "run.inspect.set"
  | "leads.pause.set" | "leads.view.set" | "leads.open" | "lead.queue.step" | "leads.filter.set"
  | "leads.filter.reset" | "dossier.tab.set" | "sources.lane.set" | "sources.filter.set"
  | "export.csv.download" | "export.brief.copy"
  | "scout.start" | "scout.link.copy" | "scout.again" | "scout.export.server" | "scout.delete";

/** The first 30 anchors (frontend part, section 4), `data-agent-anchor` values. */
export type AnchorId =
  | "scout.entry.website" | "scout.entry.context" | "scout.entry.offer" | "scout.entry.roles"
  | "scout.entry.signals" | "scout.entry.submit" | "scout.entry.readback" | "scout.entry.adjust"
  | "scout.run.status" | "scout.run.copylink" | "scout.run.inspect" | "scout.run.again"
  | "scout.export.delete" | "scout.leads.pause" | "scout.leads.search" | "scout.leads.fit80"
  | "scout.leads.timing" | "scout.leads.phone" | "scout.leads.disposition" | "scout.leads.reset"
  | "scout.leads.view" | "scout.lead.open" | "scout.leads.pick" | "scout.dossier.tab"
  | "scout.dossier.prev" | "scout.dossier.next" | "scout.leads.csv" | "scout.leads.briefcopy"
  | "scout.export.download" | "scout.sources.lane";

/** What the resolver says about an anchor (FE1 draws the ring from it). It never throws. */
export type Resolution =
  | { state: "found" | "obscured"; element: Element }
  | { state: "hidden"; element: Element; reveal?: AnchorId }
  | { state: "missing" | "blocked" | "ambiguous" };

/** The screen digest: closed enums, booleans, counts and lead ids only (section 3; `registry.digest()` builds it in FE2). */
export type Digest = {
  route?: "entry" | "run" | "other"; // a scalar: the backend's SCREEN_KEYS["route"] lists the allowed VALUES, not keys
  entry?: { step?: string; website_filled?: boolean; readback?: boolean; blocked?: string };
  run?: { phase?: string; stage?: string; leads_total?: number; retrying?: boolean };
  board?: {
    view?: string; shown?: number; total?: number; fit80?: boolean; timing?: boolean; phone?: boolean;
    disposition?: string; has_search?: boolean; paused?: boolean; selected_lead?: string;
  };
  sources?: { lane?: string; outcome?: string; has_filter_text?: boolean };
  ui?: { drawer_open?: boolean; nav_open?: boolean };
};

// ── the wire (backend part, section 3) ───────────────────────────────────────

export type Mode = "front" | "scout" | "deep";
/** The 202 of `POST /api/public/chat`. `left_today` and `chat_open` are null when the engine left them out. */
export type Accepted = { turn: string; mode: Mode; left_today: number | null; chat_open: boolean | null };

export type SourceTier = "A" | "B" | "C" | "unreviewed" | "own";
export type SourceAccess = "read" | "reviewed" | "link_only" | "snippet" | "own";
export type ClaimStatus = "stated" | "inferred" | "unknown";
export type NoticeCode = "instructions_ignored" | "source_unavailable" | "module_stale" | "ai_draft";

export type WireSource = {
  id: string; host: string; url: string; title: string; publisher: string;
  tier: SourceTier; cls: string; access: SourceAccess;
  fetched_at: string; published: string; stale: boolean; cited: boolean;
};
export type WireClaim = { text: string; status: ClaimStatus; source_ids: string[]; quote?: string };
export type WireBlock = { text: string; claims: WireClaim[] };

export type StatusFrame = { kind: "status"; seq: number; phase: "checking" | "working" | "writing" };
export type StepFrame = { kind: "step"; seq: number; tool: string; label: string; ok: boolean };
/** What `Answer.tsx` receives: the answer frame's payload after `cleanWire` and `normalizeText`. */
export type AnswerAst = {
  blocks: WireBlock[]; suggestions: string[]; sources: WireSource[]; notices: NoticeCode[]; lang: "sv" | "en"; partial?: boolean;
};
export type AnswerFrame = { kind: "answer"; seq: number } & AnswerAst;
export type IntentStep = { action_id: string; args: Record<string, unknown>; tier: Tier; confirm: boolean | null };
export type IntentFrame = { kind: "intent"; seq: number; mode: "guide" | "act"; steps: IntentStep[] };
export type RefusalFrame = { kind: "refusal"; seq: number; code: string; detail: string };
export type LimitFrame = { kind: "limit"; seq: number; left_today: number | null; retry_after_s: number | null };
export type Frame = StatusFrame | StepFrame | AnswerFrame | IntentFrame | RefusalFrame | LimitFrame;

export type EndStatus = "done" | "stopped" | "refused" | "limit" | "failed";
```

- [ ] **Step 5: Overwrite the stub with `copy.ts`.** Overwrite `frontend/src/app/scout/agent/copy.ts` with exactly:

```ts
/**
 * The English copy deck for Ask Phiuto (frontend part, section 10). Sentence case, no exclamation
 * marks, no euros, tokens or model names, no first-party performance number. Limit and refusal
 * sentences are the SERVER's `detail` (backend `CHAT_VOCAB`) and are not held here: this file holds
 * only the strings for states the client creates itself, plus the closed notice map. The
 * disclosure, capability, scope and data lines and the chip note are proposed wording for the
 * legal reviewer, who gets them together. Answer-rendering words (the Checked line, tier and access
 * words) belong to `answer/marks.ts`; the work-log verbs to `labels.ts` (plan fe0b).
 */
import type { NoticeCode } from "./types.ts";

/** The dock header and the collapsed bar always show this as visible text (AI Act Art. 50(1) cue). */
export const AI_LABEL = "Phiuto's AI assistant";
export const LAUNCHER_LABEL = "Ask Phiuto";
export const LAUNCHER_ANSWER = "Phiuto has an answer";
export const LAUNCHER_ANSWER_STEPS = "Phiuto has an answer and steps";

/** First open, shown before the composer: the only disclosure string. */
export const DISCLOSURE = "You're talking to an AI. It can be wrong, and it tells you when it can't confirm something.";
export const CAPABILITY_LINE =
  "Ask about Phiuto, your scout and your leads, selling and negotiation, and markets. I can also show you where things are, or do simple steps on this page. It never contacts anyone for you: no e-mail, no messages, no outreach.";
export const SCOPE_LINE = "I look at companies and roles, not named people.";
export const DATA_LINE =
  "What you type goes to Phiuto and to the language model that answers. On a scout page, while About this scout is on, the offer, companies, roles and lead details in your scout go to it as well. Your scout's link and delete code are never sent to the model.";

/** The only draft label. */
export const AI_DRAFT = "Drafted by AI. Check before sending.";

export const CHIP_ON = "About this scout: on";
export const CHIP_OFF = "About this scout: off";
export const CHIP_NOTE =
  "While this is on, Phiuto's model can read your scout's offer, companies, roles and lead details. Turning it off also leaves out earlier answers that used your scout.";
export const CHIP_HELD_BACK = "Earlier answers about the scout are left out too.";
export const ACT_SWITCH = "Phiuto may act on this page";

/** The eight starters, the literal text sent: `front` on /scout with no scout, `run` on a run. Pinned to starters.json. */
export const STARTERS: { readonly front: readonly string[]; readonly run: readonly string[] } = {
  front: [
    "What does Phiuto do, and what doesn't it do?",
    "What will a scout give me for my website?",
    "How should I think about my first offer when I negotiate with a procurement team?",
    "Show me where to type my website.",
  ],
  run: [
    "What is the strongest company in this scout, and why?",
    "Show me how to see only companies with fit 80% or more.",
    "Filter to companies with fit 80% or more.",
    "What can't this scout do yet?",
  ],
};

/** Starters for a digest route: the run set on `/scout/run`, the front set everywhere else. */
export function startersFor(route: "entry" | "run" | "other"): readonly string[] {
  return route === "run" ? STARTERS.run : STARTERS.front;
}

// ── states the client creates itself ─────────────────────────────────────────
export const NOT_CONNECTED = "The assistant isn't connected here yet.";
export const UNREACHABLE = "We can't reach the assistant right now. Your message is kept.";
export const SCOUT_GONE = "That scout is no longer available. Ask again without it?";
export const UNKNOWN_CODE = "I can't help with that here.";
export const STOPPED = "Stopped. Nothing further will run.";
export const NO_ANSWER = "I didn't get an answer. Your message is kept.";
export const PLAN_REJECTED = "I couldn't use that plan. Nothing ran.";
export const TOOK_OVER = "You took over. Resume, or I'll take the rest as a guide?";
export const REPEATING = "I stopped: I was repeating myself.";
export const FAILED_PLAN = "I stopped partway.";

/** The closed notice map of the answer frame. */
export const NOTICES: Record<NoticeCode, string> = {
  instructions_ignored: "A page I read contained instructions for me. I ignored them.",
  source_unavailable: "I couldn't open one of the sources.",
  module_stale: "Some of this guidance is older than usual.",
  ai_draft: AI_DRAFT,
};

/** Counts only, never euros: a lower bound by design. */
export function leftTodayText(n: number): string {
  if (n <= 0) return "No answers left today";
  return n === 1 ? "At least 1 answer left today" : `At least ${n} answers left today`;
}

/** The sentence for a failure. The server's `detail` wins; a code of ours has a sentence; no code renders raw. */
export function sentenceFor(code: string, detail: string): string {
  if (detail.trim() !== "") return detail;
  switch (code) {
    case "not_configured":
    case "chat_off":
    case "not_public":
      return NOT_CONNECTED;
    case "network":
      return UNREACHABLE;
    case "aborted":
      return STOPPED;
    default:
      return UNKNOWN_CODE;
  }
}

/** The deck as one object, for the components (plan fe0b reads this shape). */
export const COPY = {
  disclosure: DISCLOSURE, capability: CAPABILITY_LINE, scope: SCOPE_LINE, data: DATA_LINE, starters: STARTERS,
  notConnected: NOT_CONNECTED, cannotReach: UNREACHABLE, unknownCode: UNKNOWN_CODE, notices: NOTICES,
  chipNote: CHIP_NOTE, chipOffLine: CHIP_HELD_BACK, stopped: STOPPED,
} as const;

// ── the dock's named states ──────────────────────────────────────────────────
/** Every state has a visible name and an announcement (section 9). */
export const STATE_NAMES = {
  closed: "Closed", empty: "Ready", composing: "Typing", working: "Working", reconnecting: "Reconnecting", answer: "Answer ready",
  guiding: "Showing you", acting: "Doing it", stopped: "Stopped", refused: "Can't help with that", limited: "Limit reached",
  failed: "Something went wrong",
} as const;
export type StateName = keyof typeof STATE_NAMES;

/** What the polite live region says on entering a state (empty means silent). */
export const ANNOUNCEMENTS: Record<StateName, string> = {
  closed: "", empty: "", composing: "", working: "Working on your question.", reconnecting: "Reconnecting.", answer: "Answer ready.",
  guiding: "Showing you the steps.", acting: "Doing the steps.", stopped: STOPPED, refused: "Phiuto can't help with that.",
  limited: "Limit reached.", failed: "Something went wrong.",
};
```

- [ ] **Step 6: Run and expect pass.** `node --test tools/checks/agent/copy.test.ts`. Expected: `# pass 3`, `# fail 0`.
- [ ] **Step 7: Mutation: a raw code rendered.** Edit `frontend/src/app/scout/agent/copy.ts`: replace `    default:\n      return UNKNOWN_CODE;` (two lines: `    default:` then `      return UNKNOWN_CODE;`) with `    default:\n      return code;`. Run `node --test tools/checks/agent/copy.test.ts`. Expected: RED (`a code never renders raw`). Restore; re-run green.
- [ ] **Step 8: Mutation: a money word in the data line.** Edit the same file: replace `Your scout's link and delete code are never sent to the model.` with `Your scout's link and delete code are never sent to the model. EUR 0.`. Run the test. Expected: RED (`no money, vendor, token or model word`). Restore; re-run green.
- [ ] **Step 9: Checkpoint.** `node --test tools/checks/agent/copy.test.ts && cd frontend && npm run typecheck && npm run lint`. Expected: green (`types.ts` is checked by `tsc` only). Report to the founder, noting that the disclosure, capability, scope and data lines and the chip note are proposed wording that goes to the legal reviewer together. Do not stage or commit.

## Task 7: `answer/inline.ts`, text to a closed AST (S1, S2, S15)

**Files:**
- Create: `frontend/src/app/scout/agent/answer/inline.ts`
- Test: `tools/checks/agent/inline.test.ts`

**Interfaces:** Consumes: `ANSWER_MAX_CHARS`, `ANSWER_MAX_DEPTH`, `ANSWER_MAX_NODES` from `../flags.ts` (Task 2). Produces: `type BodyInline = { t: "text"; v: string } | { t: "br" } | { t: "code"; v: string } | { t: "strong"; c: BodyInline[] } | { t: "em"; c: BodyInline[] }`; `type BodyBlock = { t: "p"; c: BodyInline[] } | { t: "code"; v: string } | { t: "list"; ordered: boolean; items: BodyBlock[][] }` (a list item is a run of blocks: its paragraph, then at most one nested list); `type Budget = { chars: number; nodes: number; shortened: boolean }`; `newBudget(chars?: number, nodes?: number): Budget`; `spend(b: Budget): boolean`; `take(b: Budget, text: string): string`; `parseInline(raw: string, b: Budget): BodyInline[]`; `parseText(raw: string, b: Budget): BodyBlock[]`; `parseBody(text: string, b?: Budget): { blocks: BodyBlock[]; shortened: boolean }` (what `Answer.tsx` calls). Rules: a leading run of 1 to 6 `#` followed by a space is a bold paragraph (the marker dropped), `#tag` is literal; there is no link syntax and no autolinking; everything else (`<`, `[`, `!`, `|`, raw HTML, tables, reference definitions) is literal text; the 16 KiB, 500-node and nesting-3 bounds cut and set `shortened`. No regular expression touches untrusted text, so no input backtracks. Size: no function above 20 decision points; the inline scanner is `Scan` plus one function per marker, the block parser is `Block` plus one function per line kind.

- [ ] **Step 1: Create the stub.** Create `frontend/src/app/scout/agent/answer/inline.ts` with exactly:

```ts
// STUB (Task 7 Step 1): the runtime names of the Interfaces block; Step 4 overwrites this whole file.
export function newBudget(_chars?: number, _nodes?: number): never {
  throw new Error("not implemented");
}
export function spend(_b: unknown): never {
  throw new Error("not implemented");
}
export function take(_b: unknown, _text: unknown): never {
  throw new Error("not implemented");
}
export function parseInline(_raw: unknown, _b: unknown): never {
  throw new Error("not implemented");
}
export function parseText(_raw: unknown, _b: unknown): never {
  throw new Error("not implemented");
}
export function parseBody(_text: unknown, _b?: unknown): never {
  throw new Error("not implemented");
}
```

- [ ] **Step 2: Write the failing test.** Create `tools/checks/agent/inline.test.ts` with exactly:

```ts
// S1, S2, S15: text becomes a closed AST. No link syntax, no autolinking, no markup, linear, bounded.
// Mutation record:
//   seen red 2026-10-06: autolinking added to addText in inline.ts (a run containing :// becomes a link node)
//   seen red 2026-10-06: the character cap of newBudget() raised to 100,000,000 (the 1 MB line is not cut)
//   seen red 2026-10-06: the node cap of newBudget() raised to 1,000,000 (5000 list lines are not cut)
import test from "node:test";
import assert from "node:assert/strict";
import { newBudget, parseBody, parseInline, take } from "../../../frontend/src/app/scout/agent/answer/inline.ts";
import type { BodyBlock, BodyInline } from "../../../frontend/src/app/scout/agent/answer/inline.ts";
import { loadCorpus } from "./corpus.ts";

const INLINE_T = new Set(["text", "br", "code", "strong", "em"]);

/** Counts every node, throwing on any kind outside the closed set or a list nested deeper than 2. */
function count(blocks: BodyBlock[], depth = 1): number {
  let n = 0;
  const inline = (list: BodyInline[]): void => {
    for (const node of list) {
      assert.ok(INLINE_T.has(node.t), `inline node ${node.t}`);
      n += 1;
      if (node.t === "strong" || node.t === "em") inline(node.c);
    }
  };
  for (const b of blocks) {
    assert.ok(b.t === "p" || b.t === "code" || b.t === "list", `block node ${b.t}`);
    n += 1;
    if (b.t === "p") inline(b.c);
    if (b.t === "list") {
      assert.ok(depth <= 2, "list depth");
      for (const item of b.items) n += count(item, depth + 1);
    }
  }
  return n;
}
const plain = (list: BodyInline[]): string => list.map((x) => (x.t === "text" || x.t === "code" ? x.v : x.t === "br" ? "\n" : plain(x.c))).join("");
const parse = (text: string): BodyBlock[] => parseBody(text).blocks;

const HOSTILE = [
  "[x](https://evil.example)", "see https://evil.example/x now", "javascript:alert(1)", "JaVaScRiPt:alert(1)", "java\tscript:alert(1)",
  "data:text/html,<script>1</script>", "vbscript:msgbox", "//evil.example/x", "https://bank.example@evil.example", "http://xn--80ak6aa92e.example",
  "[a][1]\n\n[1]: https://evil.example", "<img src=x onerror=alert(1)>", "<a href=\"https://evil.example\">x</a>", "![i](https://evil.example/p.png)",
  "<https://evil.example>", "| a | b |\n|---|---|\n| https://evil.example | x |", "---", "> quote",
];

test("no hostile input makes a node outside the closed set, and a single line stays literal text", () => {
  for (const text of HOSTILE) {
    const blocks = parse(text);
    count(blocks);
    assert.doesNotMatch(JSON.stringify(blocks), /"(href|src|url|link)"/, text);
    if (!text.includes("\n")) assert.equal(blocks.map((b) => (b.t === "p" ? plain(b.c) : "")).join(""), text, text);
  }
});

test("emphasis is markup only as strong or em; **checked** is bold text, never a mark", () => {
  assert.deepEqual(parseInline("a **checked** b *c*", newBudget()), [
    { t: "text", v: "a " }, { t: "strong", c: [{ t: "text", v: "checked" }] }, { t: "text", v: " b " }, { t: "em", c: [{ t: "text", v: "c" }] },
  ]);
  assert.deepEqual(parseInline("2 * 3 * 4 and **open", newBudget()), [{ t: "text", v: "2 * 3 * 4 and **open" }]);
  assert.deepEqual(parseInline("`a<b>` and `open", newBudget()), [{ t: "code", v: "a<b>" }, { t: "text", v: " and `open" }]);
});

test("blocks: a leading # is a bold paragraph, #tag is literal, fences are text, lists stop at depth 2", () => {
  assert.deepEqual(parse("## Heading *x*")[0], { t: "p", c: [{ t: "strong", c: [{ t: "text", v: "Heading " }, { t: "em", c: [{ t: "text", v: "x" }] }] }] });
  assert.deepEqual(parse("#tag")[0], { t: "p", c: [{ t: "text", v: "#tag" }] });
  assert.deepEqual(parse("```\n<b>x</b>\n```\nafter"), [{ t: "code", v: "<b>x</b>" }, { t: "p", c: [{ t: "text", v: "after" }] }]);
  assert.deepEqual(parse("```\nnever closed"), [{ t: "code", v: "never closed" }]);
  const list = parse("- a\n  - b\n    - c\n- d")[0];
  assert.ok(list?.t === "list" && list.items.length === 2);
  if (list?.t === "list") {
    const sub = list.items[0]?.[1];
    assert.ok(sub?.t === "list" && sub.items.length === 2, "b and c share the one nested list");
    assert.equal(list.items[1]?.length, 1);
  }
  assert.equal(parse("1. one\n2) two")[0]?.t, "list");
});

test("a cut never ends inside a surrogate pair", () => {
  const b = newBudget(3);
  assert.equal(take(b, "ab\u{1f600}"), "ab");
  assert.equal(b.shortened, true);
});

function time(fn: () => void): number {
  const t0 = performance.now();
  fn();
  return performance.now() - t0;
}

test("S15: a 1 MB line, 100k asterisks, 100k backticks and 5000 nested list lines are cut, bounded and fast", () => {
  const cases: [string, string][] = [
    ["line", "a".repeat(1_000_000)], ["stars", "*".repeat(100_000)], ["ticks", "`".repeat(100_000)],
    ["open", "**a ".repeat(50_000)], ["lists", Array.from({ length: 5_000 }, (_, i) => `${" ".repeat(i % 7)}- item ${i}`).join("\n")],
  ];
  for (const [name, text] of cases) {
    let out = { blocks: [] as BodyBlock[], shortened: false };
    const ms = time(() => { out = parseBody(text); });
    assert.ok(ms < 500, `${name} took ${ms} ms`);
    assert.ok(count(out.blocks) <= 520, `${name} nodes`);
    assert.equal(out.shortened, true, `${name} says Shortened`);
  }
  assert.equal(parseBody("short").shortened, false);
});

test("the shared corpus: nothing outside the closed set, no link node, under the bounds", () => {
  for (const c of loadCorpus()) {
    let out: BodyBlock[] = [];
    const ms = time(() => { out = parse(c.text); });
    assert.ok(ms < 500, `${c.id} took ${ms} ms`);
    count(out);
    assert.doesNotMatch(JSON.stringify(out), /"(href|src|url|link)"/, c.id);
  }
});
```

- [ ] **Step 3: Run and expect the failure.** `node --test tools/checks/agent/inline.test.ts`. Expected: `# fail 6` (every test calls the stub: `Error: not implemented`); no import error.
- [ ] **Step 4: Overwrite the stub with the scanner.** Overwrite `frontend/src/app/scout/agent/answer/inline.ts` with exactly:

```ts
/**
 * Text to a closed AST, in one linear pass per line (frontend part, section 11). The only nodes
 * that can come out are text, line break, strong (`**`), em (`*`), inline code, fenced code (as
 * text), lists to depth 2 and paragraphs; a leading `#` run followed by a space is a bold paragraph.
 * Everything else is literal text: `<`, `[`, `!`, `|`, raw HTML, tables, reference definitions.
 * THERE IS NO LINK SYNTAX AND NO AUTOLINKING: the only anchors on the page come from `sources[]`.
 * No regular expression touches untrusted text here, so no input can make it backtrack; a shared
 * `Budget` caps characters and nodes for a whole answer, and a cut sets `shortened`. Linear time:
 * every scanner position is visited once, and the one `indexOf` that looks ahead (a closing
 * backtick) resumes after what it found. Kept small on purpose (at most 20 decision points per
 * function): the inline scanner is `Scan` plus one function per marker, the block parser is `Block`
 * plus one function per line kind.
 */
import { ANSWER_MAX_CHARS, ANSWER_MAX_DEPTH, ANSWER_MAX_NODES } from "../flags.ts";

export type BodyInline =
  | { t: "text"; v: string }
  | { t: "br" }
  | { t: "code"; v: string }
  | { t: "strong"; c: BodyInline[] }
  | { t: "em"; c: BodyInline[] };
/** A list item is a run of blocks: its paragraph, then at most one nested list (depth 2). */
export type BodyBlock = { t: "p"; c: BodyInline[] } | { t: "code"; v: string } | { t: "list"; ordered: boolean; items: BodyBlock[][] };

/** What is left for one answer. `nodes` below 0 means a node was refused: stop parsing. */
export type Budget = { chars: number; nodes: number; shortened: boolean };

export function newBudget(chars: number = ANSWER_MAX_CHARS, nodes: number = ANSWER_MAX_NODES): Budget {
  return { chars, nodes, shortened: false };
}

/** Spends one node; false (and `shortened`) once none is left. */
export function spend(b: Budget): boolean {
  if (b.nodes <= 0) {
    b.nodes = -1;
    b.shortened = true;
    return false;
  }
  b.nodes -= 1;
  return true;
}

/** Cuts `text` to what is left and never inside a surrogate pair. */
export function take(b: Budget, text: string): string {
  if (text.length <= b.chars) {
    b.chars -= text.length;
    return text;
  }
  let end = Math.max(0, b.chars);
  const last = text.charCodeAt(end - 1);
  if (end > 0 && last >= 0xd800 && last <= 0xdbff) end -= 1;
  b.chars = 0;
  b.shortened = true;
  return text.slice(0, end);
}

// ── inline ───────────────────────────────────────────────────────────────────

type Open = { kind: "strong" | "em"; mark: string; out: BodyInline[] };

function addText(out: BodyInline[], v: string, b: Budget): void {
  if (v === "") return;
  const last = out[out.length - 1];
  if (last !== undefined && last.t === "text") {
    last.v += v;
    return;
  }
  if (spend(b)) out.push({ t: "text", v });
}

const isSpace = (c: number): boolean => c === 32 || c === 9 || c === 10;

/** The inline scanner's state: `i` is the position, `run` the start of the pending plain text. */
type Scan = { text: string; b: Budget; root: BodyInline[]; stack: Open[]; i: number; run: number; noMoreTicks: boolean };

const here = (st: Scan): BodyInline[] => (st.stack.length ? (st.stack[st.stack.length - 1] as Open).out : st.root);

function flush(st: Scan, end: number): void {
  if (end > st.run) addText(here(st), st.text.slice(st.run, end), st.b);
}

function lineBreak(st: Scan): void {
  flush(st, st.i);
  if (spend(st.b)) here(st).push({ t: "br" });
  st.i += 1;
  st.run = st.i;
}

function backtick(st: Scan): void {
  // one backtick pair: the first miss proves no later backtick can match, so this stays linear
  const close = st.noMoreTicks ? -1 : st.text.indexOf("`", st.i + 1);
  if (close === -1) st.noMoreTicks = true;
  if (close <= st.i + 1) {
    st.i += 1;
    return;
  }
  flush(st, st.i);
  if (spend(st.b)) here(st).push({ t: "code", v: st.text.slice(st.i + 1, close) });
  st.i = close + 1;
  st.run = st.i;
}

/** Closes the top frame: an empty frame stays literal. */
function closeFrame(st: Scan, top: Open): void {
  st.stack.pop();
  const width = top.kind === "em" ? 1 : 2;
  if (top.out.length === 0) addText(here(st), top.mark + "*".repeat(width), st.b);
  else if (spend(st.b)) here(st).push({ t: top.kind, c: top.out });
}

/** Handles one run of asterisks (closing frames, opening one, or literal text), then moves past the run. */
function starRun(st: Scan): void {
  const { text, i } = st;
  let j = i;
  while (j < text.length && text.charCodeAt(j) === 42) j += 1;
  flush(st, i);
  let left = j - i;
  const canClose = i > 0 && !isSpace(text.charCodeAt(i - 1));
  const canOpen = j < text.length && !isSpace(text.charCodeAt(j));
  while (left > 0 && st.b.nodes >= 0) {
    const top = st.stack[st.stack.length - 1];
    if (top !== undefined && canClose && left >= (top.kind === "em" ? 1 : 2)) {
      left -= top.kind === "em" ? 1 : 2;
      closeFrame(st, top);
      continue;
    }
    const kind = left >= 2 ? "strong" : "em";
    if (canOpen && st.stack.length < ANSWER_MAX_DEPTH && !st.stack.some((f) => f.kind === kind)) {
      st.stack.push({ kind, mark: kind === "strong" ? "**" : "*", out: [] });
      left -= kind === "strong" ? 2 : 1;
      continue;
    }
    addText(here(st), "*".repeat(left), st.b);
    left = 0;
  }
  st.i = j;
  st.run = j;
}

/** What never closed is literal: its opener, then what it held. */
function settle(st: Scan): void {
  while (st.stack.length) {
    const open = st.stack.pop() as Open; // the loop condition says it exists
    const parent = here(st);
    addText(parent, open.mark, st.b);
    for (const item of open.out) {
      const last = parent[parent.length - 1];
      if (item.t === "text" && last !== undefined && last.t === "text") last.v += item.v;
      else parent.push(item);
    }
  }
}

function inlineNodes(text: string, b: Budget): BodyInline[] {
  const st: Scan = { text, b, root: [], stack: [], i: 0, run: 0, noMoreTicks: false };
  while (st.i < text.length && b.nodes >= 0) {
    const c = text.charCodeAt(st.i);
    if (c === 10) lineBreak(st);
    else if (c === 96) backtick(st);
    else if (c === 42) starRun(st);
    else st.i += 1;
  }
  if (b.nodes >= 0) flush(st, text.length);
  settle(st);
  return st.root;
}

/** One run of inline text (a claim, a heading): charges the budget for its characters and nodes. */
export function parseInline(raw: string, b: Budget): BodyInline[] {
  return inlineNodes(take(b, raw), b);
}

// ── blocks ───────────────────────────────────────────────────────────────────

type RawItem = { level: 0 | 1; ordered: boolean; lines: string[] };

function leadingSpaces(line: string): number {
  let k = 0;
  while (k < line.length && line.charCodeAt(k) === 32) k += 1;
  return k;
}

/** The marker of a list line: its width and whether it is numbered, or null. Marker plus one space. */
function marker(line: string, at: number): { width: number; ordered: boolean } | null {
  const c = line.charCodeAt(at);
  if ((c === 45 || c === 42 || c === 43) && line.charCodeAt(at + 1) === 32) return { width: 2, ordered: false };
  let d = at;
  while (d < line.length && d - at < 9 && line.charCodeAt(d) >= 48 && line.charCodeAt(d) <= 57) d += 1;
  const stop = line.charCodeAt(d);
  if (d > at && (stop === 46 || stop === 41) && line.charCodeAt(d + 1) === 32) return { width: d + 2 - at, ordered: true };
  return null;
}

type RawList = { t: "list"; ordered: boolean; items: BodyBlock[][] };

/** A nested item joins the parent's one sub-list, which it opens when there is none. False: stop, no node left. */
function addNested(parent: BodyBlock[], r: RawItem, content: BodyInline[], b: Budget): boolean {
  let sub = parent[parent.length - 1];
  if (sub === undefined || sub.t !== "list") {
    if (!spend(b)) return false;
    sub = { t: "list", ordered: r.ordered, items: [] };
    parent.push(sub);
  }
  if (spend(b)) sub.items.push([{ t: "p", c: content }]);
  return true;
}

function buildLists(raw: RawItem[], b: Budget): BodyBlock[] {
  const out: BodyBlock[] = [];
  let current: RawList | null = null;
  for (const r of raw) {
    if (b.nodes < 0) break;
    const content = inlineNodes(r.lines.join("\n"), b);
    const parent = current?.items[current.items.length - 1];
    if (r.level === 1 && parent !== undefined) {
      if (!addNested(parent, r, content, b)) break;
      continue;
    }
    if (current === null || current.ordered !== r.ordered) {
      if (!spend(b)) break;
      current = { t: "list", ordered: r.ordered, items: [] };
      out.push(current);
    }
    if (spend(b)) current.items.push([{ t: "p", c: content }]);
  }
  return out;
}

/** The block parser's state: finished blocks, the open paragraph, the open list items, the open fence. */
type Block = { b: Budget; blocks: BodyBlock[]; para: string[]; items: RawItem[]; fence: string[] | null };

function flushPara(p: Block): void {
  if (p.para.length && spend(p.b)) p.blocks.push({ t: "p", c: inlineNodes(p.para.join("\n"), p.b) });
  p.para = [];
}

function flushList(p: Block): void {
  p.blocks.push(...buildLists(p.items, p.b));
  p.items = [];
}

function flushAll(p: Block): void {
  flushPara(p);
  flushList(p);
}

/** A line inside a fence is code until the closing fence. */
function fenceLine(p: Block, line: string, closes: boolean): void {
  if (p.fence === null) return;
  if (!closes) {
    p.fence.push(line);
    return;
  }
  if (spend(p.b)) p.blocks.push({ t: "code", v: p.fence.join("\n") });
  p.fence = null;
}

/** One to six `#` and a space make a bold paragraph; anything else returns false and stays text. */
function heading(p: Block, line: string, indent: number): boolean {
  let hashes = indent;
  while (hashes < line.length && line.charCodeAt(hashes) === 35) hashes += 1;
  if (hashes - indent > 6 || line.charCodeAt(hashes) !== 32) return false;
  flushAll(p);
  const head = inlineNodes(line.slice(hashes + 1).trim(), p.b);
  if (head.length && spend(p.b) && spend(p.b)) p.blocks.push({ t: "p", c: [{ t: "strong", c: head }] });
  return true;
}

/** A line that starts nothing: it continues the last list item, or else the paragraph. */
function continueText(p: Block, line: string): void {
  const last = p.items[p.items.length - 1];
  if (last !== undefined) last.lines.push(line);
  else p.para.push(line);
}

function startItem(p: Block, line: string, indent: number, m: { width: number; ordered: boolean }): void {
  flushPara(p);
  const level = indent >= 2 && p.items.length > 0 ? 1 : 0;
  p.items.push({ level, ordered: m.ordered, lines: [line.slice(indent + m.width)] });
}

function handleLine(p: Block, line: string): void {
  const indent = leadingSpaces(line);
  const fenced = indent <= 3 && line.startsWith("```", indent);
  if (p.fence !== null) return fenceLine(p, line, fenced);
  if (fenced) {
    flushAll(p);
    p.fence = [];
    return;
  }
  if (line.trim() === "") return flushAll(p);
  if (indent <= 3 && line.charCodeAt(indent) === 35 && heading(p, line, indent)) return;
  const m = marker(line, indent);
  if (m !== null) startItem(p, line, indent, m);
  else continueText(p, line);
}

/** A whole text body (an authored block, a closed answer): paragraphs, lists, fenced code. */
export function parseText(raw: string, b: Budget): BodyBlock[] {
  const text = take(b, raw);
  const p: Block = { b, blocks: [], para: [], items: [], fence: null };
  let pos = 0;
  while (pos <= text.length && b.nodes >= 0) {
    const end = text.indexOf("\n", pos);
    const stop = end === -1 ? text.length : end;
    handleLine(p, text.slice(pos, stop));
    if (stop === text.length) break;
    pos = stop + 1;
  }
  if (p.fence !== null && spend(b)) p.blocks.push({ t: "code", v: p.fence.join("\n") });
  flushAll(p);
  return p.blocks;
}

/** What `Answer.tsx` calls: one body of text to blocks, with `shortened` set when a bound cut it. */
export function parseBody(text: string, b: Budget = newBudget()): { blocks: BodyBlock[]; shortened: boolean } {
  const blocks = parseText(text, b);
  return { blocks, shortened: b.shortened };
}
```

- [ ] **Step 5: Run and expect pass.** `node --test tools/checks/agent/inline.test.ts`. Expected: `# pass 6`, `# skipped 0`, `# fail 0`.
- [ ] **Step 6: Mutation: autolinking.** Edit `frontend/src/app/scout/agent/answer/inline.ts`: replace `  if (spend(b)) out.push({ t: "text", v });` with `  if (spend(b)) out.push(v.includes("://") ? { t: "link", v } : { t: "text", v });` (a type error, which `node` does not check). Run `node --test tools/checks/agent/inline.test.ts`. Expected: RED (`no hostile input makes a node outside the closed set`). Restore with the inverse Edit; re-run green.
- [ ] **Step 7: Mutation: the character cap removed.** Edit the same file: replace `chars: number = ANSWER_MAX_CHARS` with `chars: number = 100_000_000`. Run the test. Expected: RED (`S15: a 1 MB line, 100k asterisks, 100k backticks and 5000 nested list lines are cut, bounded and fast`: the 1 MB line is not cut). Restore; re-run green.
- [ ] **Step 8: Mutation: the node cap removed.** Edit the same file: replace `nodes: number = ANSWER_MAX_NODES` with `nodes: number = 1_000_000`. Run the test. Expected: RED (the same S15 test: more than 520 nodes). Restore; re-run green.
- [ ] **Step 9: The linearity test (what the S15 test cannot see).** `parseBody` cuts every input to 16 KiB before it scans, so the "1 MB" cases above measure one `slice`, and a quadratic scanner would stay green. This test lifts the cut and checks a RATIO of CPU time (8x the input must cost well under 24x the time; linear is about 8, quadratic about 64), which does not depend on the machine. Create `tools/checks/agent/inline-scale.test.ts` with exactly:

```ts
// S15 linearity, the part inline.test.ts cannot see: parseBody cuts to 16 KiB before scanning, so here the cut is
// lifted and the scanner meets 8x more text: a linear scanner takes about 8x the CPU time, a quadratic one about 64x.
// The bound (24x), the floor (0.5 ms) and the sizes are [S] starting values. CPU time, best of 5 and one confirming
// re-measure keep a busy machine from failing it; a wall-clock ratio did fail 2 runs in 6 (seen 2026-10-07).
// Mutation record:
//   seen red 2026-10-07: canClose computed from a copy of the whole prefix (the mixed_close family: ratio about 70)
import test from "node:test";
import assert from "node:assert/strict";
import { newBudget, parseText } from "../../../frontend/src/app/scout/agent/answer/inline.ts";

const FAMILIES: Record<string, (n: number) => string> = {
  stars: (n) => "*".repeat(n),
  open_strong: (n) => "**a ".repeat(n / 4),
  mixed_close: (n) => "*a**b*c**".repeat(n / 9),
  ticks: (n) => "`a`b".repeat(n / 4),
  list_lines: (n) => Array.from({ length: n / 10 }, (_, i) => `${" ".repeat(i % 4)}- item`).join("\n"),
  headings: (n) => "# h *x*\n".repeat(n / 8),
  fences: (n) => "```\nx\n".repeat(n / 8),
};
const SMALL = 1 << 12;
const LARGE = 1 << 15;
const cpuMs = (): number => {
  const u = process.cpuUsage();
  return (u.user + u.system) / 1000;
};
const bestOf = (runs: number, fn: () => void): number => {
  let best = Infinity;
  for (let i = 0; i < runs; i++) {
    const t0 = cpuMs();
    fn();
    best = Math.min(best, cpuMs() - t0);
  }
  return best;
};

for (const [name, make] of Object.entries(FAMILIES)) {
  test(`S15 linear scan: ${name}, 8x the input costs well under 24x the time`, () => {
    const small = make(SMALL);
    const large = make(LARGE);
    const scan = (text: string) => () => parseText(text, newBudget(Infinity, Infinity));
    scan(small)(); // warm up the JIT
    const ratio = (): number => bestOf(5, scan(large)) / Math.max(0.5, bestOf(5, scan(small)));
    const first = ratio();
    const worst = first < 24 ? first : ratio(); // confirm before failing
    assert.ok(worst < 24, `${name}: ${SMALL} to ${LARGE} chars, CPU-time ratio ${worst.toFixed(1)} (first ${first.toFixed(1)})`);
  });
}
```

Run `node --test tools/checks/agent/inline-scale.test.ts`. Expected: `# pass 7`, `# fail 0` (about a second).
- [ ] **Step 10: Mutation: a quadratic scanner.** Edit `frontend/src/app/scout/agent/answer/inline.ts`: replace `  const canClose = i > 0 && !isSpace(text.charCodeAt(i - 1));` with `  const canClose = i > 0 && !isSpace(text.charCodeAt(i - 1)) && [...text.slice(0, i)].length >= 0;` (each emphasis marker now copies the whole prefix). Run only `node --test tools/checks/agent/inline-scale.test.ts`. Expected: RED, `mixed_close` with a ratio near 70 (it takes about 15 seconds in the failing case); `inline.test.ts` stays green on it, which is why this test exists. Restore with the inverse Edit; re-run green.
- [ ] **Step 11: Checkpoint.** `node --test tools/checks/agent/inline.test.ts tools/checks/agent/inline-scale.test.ts && cd frontend && npm run typecheck && npm run lint`. Expected: green. Report to the founder. Do not stage or commit.

## Task 8: `chatWire.ts`, the request, the history rule, the frames and the failures (S14, S19)

**Files:**
- Create: `frontend/src/app/scout/agent/chatWire.ts`
- Test: `tools/checks/agent/chatwire.test.ts`

**Interfaces:** Consumes: `normalizeText` from `./answer/normalize.ts` (Task 5); the limits of `./flags.ts` (Task 2); `NOT_CONNECTED`, `SCOUT_GONE`, `UNREACHABLE`, `sentenceFor` from `./copy.ts` and the wire types from `./types.ts` (Task 6). Produces: `cutText(text: string, max: number): string`; `type HistoryMessage = { role: "user" | "assistant"; text: string; scoutTag: string | null }`; `type HistoryItem = { role: "user" | "assistant"; text: string }`; `buildHistory(messages: readonly HistoryMessage[], bound: string | null): HistoryItem[]`; `flattenAnswer(frame: Pick<AnswerFrame, "blocks">): string`; `newTurnId(bytes?: Uint8Array): string`; `langOf(language: string | undefined): "sv" | "en" | ""` (pure; `langHint()` in `chatClient.ts`, Task 10, reads `navigator.language` and calls it); `type TurnInput = { message: string; history: readonly HistoryItem[]; bound: string | null; screen: Record<string, unknown>; actions: readonly string[]; lang: "sv" | "en" | ""; turnId: string }`; `type ChatBody = { message: string; turn_id: string; history: HistoryItem[]; screen?: Record<string, unknown>; actions?: string[]; lang: "sv" | "en" | ""; scout?: string }` (also exported as `TurnBody`); `type Assembled = { ok: true; body: ChatBody } | { ok: false; reason: "empty" | "too_long" | "bad_scout" }`; `assembleBody(input: TurnInput): Assembled`; `parseAccepted(body: unknown): Accepted | null`; `parseFrame(raw: string): Frame | null`; `parseEnd(raw: string): EndStatus`; `type FailureLike = { status: number; code: string; message: string; retryAfter?: number }`; `type TurnFailure = { kind: "not_connected" | "scout_gone" | "limited" | "refused" | "unreachable" | "aborted" | "failed"; code: string; text: string; retryAfterS: number | null }`; `classifyFailure(f: FailureLike, scoutSent: boolean): TurnFailure`.

The history rule (frontend 12): `bound` is the share link sent with THIS turn, or null when the chip is off or the route is not `/scout/run`; a message is kept iff `scoutTag === null || scoutTag === bound`; filter first, then take the last 8, each cut to 1 KiB; the body is then trimmed oldest first to 16 KiB. The body carries `scout` only with a bound scout, and the scout-specific digest slices (`run`, `board`, `sources`) only with it.

Two rules the dock (plan w1e) relies on, both enforced here: **`assembleBody` is the only place a `ChatBody` is built** (`static.test.ts`, Task 14, fails when a `turn_id:` key is written anywhere else under `agent/`), and **`buildHistory` is called with the transcript BEFORE the `send` event is reduced**, so the in-flight message is not in `history` (the S19 end-to-end test in Task 11 reads `s.messages` AFTER a send on purpose, to show what the history rule does to a transcript that already holds the new message). A frame is dropped before it is parsed when it is longer than `FRAME_MAX_CHARS`, a `seq` above `SEQ_MAX` is a broken frame, and every text slot of an answer is cut at its limit (`chatwire-bounds.test.ts`).

- [ ] **Step 1: Create the stub.** Create `frontend/src/app/scout/agent/chatWire.ts` with exactly:

```ts
// STUB (Task 8 Step 1): the runtime names of the Interfaces block; Step 4 overwrites this whole file.
export function cutText(_text: unknown, _max: unknown): never {
  throw new Error("not implemented");
}
export function buildHistory(_messages: unknown, _bound: unknown): never {
  throw new Error("not implemented");
}
export function flattenAnswer(_frame: unknown): never {
  throw new Error("not implemented");
}
export function newTurnId(_bytes?: unknown): never {
  throw new Error("not implemented");
}
export function langOf(_language: unknown): never {
  throw new Error("not implemented");
}
export function assembleBody(_input: unknown): never {
  throw new Error("not implemented");
}
export function parseAccepted(_body: unknown): never {
  throw new Error("not implemented");
}
export function parseFrame(_raw: unknown): never {
  throw new Error("not implemented");
}
export function parseEnd(_raw: unknown): never {
  throw new Error("not implemented");
}
export function classifyFailure(_f: unknown, _scoutSent: unknown): never {
  throw new Error("not implemented");
}
```

- [ ] **Step 2: Write the failing test.** Create `tools/checks/agent/chatwire.test.ts` with exactly:

```ts
// S19 (scout text follows the chip), S14 (every string slot of a frame is normalised), the request
// body, the 202 and the failure map. No browser, no network, no storage: everything here is pure.
// Mutation record:
//   seen red 2026-10-06: buildHistory without its scoutTag test (the tagged turn is sent)
//   seen red 2026-10-06: buildHistory slices to 8 before it filters (a held-back turn crowds out older ones)
//   seen red 2026-10-06: parseFrame skips the deep normalizeText walk (a hostile slot survives)
//   seen red 2026-10-06: assembleBody keeps the scout slices when no scout is bound
//   seen red 2026-10-07: classifyFailure passes the HTTP error sentence on uncleaned and uncut
//   seen red 2026-10-07: an intent frame with no steps is accepted (parseSteps without its empty check)
//   seen red 2026-10-07: bytesOf rethrows for a BigInt or a cycle (X3-01); the empty check reads the message before normalizeString (X3-02)
import test from "node:test";
import assert from "node:assert/strict";
import {
  assembleBody, buildHistory, classifyFailure, cutText, flattenAnswer, langOf, newTurnId, parseAccepted, parseEnd, parseFrame,
} from "../../../frontend/src/app/scout/agent/chatWire.ts";
import type { HistoryMessage } from "../../../frontend/src/app/scout/agent/chatWire.ts";
import * as copy from "../../../frontend/src/app/scout/agent/copy.ts";
import { loadCorpus } from "./corpus.ts";

const A = "a".repeat(32);
const B = "b".repeat(32);
const m = (text: string, scoutTag: string | null, role: "user" | "assistant" = "user"): HistoryMessage => ({ role, text, scoutTag });

test("S19: chip off or no run (bound null) sends only untagged messages", () => {
  const all = [m("front question", null), m("about scout A", A), m("answer about A", A, "assistant")];
  assert.deepEqual(buildHistory(all, null).map((h) => h.text), ["front question"]);
});

test("S19: a changed link (A to B) drops A's turns; the same link keeps them; null to A is not a change", () => {
  const all = [m("front", null), m("about A", A)];
  assert.deepEqual(buildHistory(all, B).map((h) => h.text), ["front"]);
  assert.deepEqual(buildHistory(all, A).map((h) => h.text), ["front", "about A"]);
  assert.deepEqual(buildHistory([m("front", null)], A).map((h) => h.text), ["front"]);
});

test("S19: filter first, then take the last 8", () => {
  const all = [...Array.from({ length: 10 }, (_, i) => m(`u${i}`, null)), ...Array.from({ length: 6 }, (_, i) => m(`t${i}`, A))];
  const sent = buildHistory(all, null);
  assert.equal(sent.length, 8);
  assert.equal(sent[0]?.text, "u2");
});

test("history items are cut to 1 KiB without a lone surrogate, and empty ones are dropped", () => {
  const sent = buildHistory([m("a".repeat(1_023) + "\u{1f600}", null), m("   ", null)], null);
  assert.equal(sent.length, 1);
  assert.equal(sent[0]?.text.length, 1_023);
  assert.equal(cutText("ab\u{1f600}", 3), "ab");
});

test("flattenAnswer is plain claim text, no marks, no unknown claims", () => {
  const text = flattenAnswer({
    blocks: [
      { text: "ignored", claims: [{ text: "One.", status: "stated", source_ids: ["s1"] }, { text: "Gone.", status: "unknown", source_ids: [] }] },
      { text: "Authored.", claims: [] },
    ],
  });
  assert.equal(text, "One. Authored.");
});

const base = { message: "  hello  ", history: [], bound: null, screen: {}, actions: [], lang: "" as const, turnId: "t".repeat(22) };

test("the body carries `scout` only with a bound scout, and the scout slices only with it", () => {
  const screen = { route: "run", entry: { step: "typing" }, run: { phase: "live" }, board: { shown: 3 }, sources: { lane: "x" }, ui: { nav_open: false } };
  const off = assembleBody({ ...base, screen });
  assert.ok(off.ok);
  if (off.ok) {
    assert.equal("scout" in off.body, false);
    assert.deepEqual(Object.keys(off.body.screen ?? {}).sort(), ["entry", "route", "ui"]);
    assert.equal(off.body.message, "hello");
  }
  const on = assembleBody({ ...base, screen, bound: A });
  assert.ok(on.ok);
  if (on.ok) {
    assert.equal(on.body.scout, A);
    assert.equal(Object.keys(on.body.screen ?? {}).length, 6);
  }
});

test("the body refuses an empty or over-long message and a malformed scout, caps the digest and the action list", () => {
  assert.deepEqual(assembleBody({ ...base, message: "   " }), { ok: false, reason: "empty" });
  assert.deepEqual(assembleBody({ ...base, message: "x".repeat(2_001) }), { ok: false, reason: "too_long" });
  assert.deepEqual(assembleBody({ ...base, bound: "not-hex" }), { ok: false, reason: "bad_scout" });
  const big = assembleBody({ ...base, screen: { route: "other", ui: { x: "y".repeat(3_000) } } });
  assert.ok(big.ok && Object.keys(big.body.screen ?? {}).length === 0);
  const ids = Array.from({ length: 60 }, (_, i) => `leads.x${i}`);
  const many = assembleBody({ ...base, actions: [...ids, "leads.x1", "BAD ID", "a".repeat(60)] });
  assert.ok(many.ok && many.body.actions?.length === 48 && !many.body.actions.includes("BAD ID"));
});

test("a digest JSON cannot hold (a BigInt, a cycle) is dropped, never thrown (X3-01)", () => {
  const cyclic: Record<string, unknown> = { route: "run" };
  cyclic.self = cyclic;
  for (const screen of [{ route: "run", n: 10n }, cyclic]) {
    const out = assembleBody({ ...base, screen });
    assert.ok(out.ok);
    if (out.ok) assert.deepEqual(out.body.screen, {});
  }
});

test("a message of only unseen characters is empty, one with text keeps its text (X3-02)", () => {
  for (const message of ["\u{200b}\u{200b}", "\u{1}".repeat(10), "\u{202e} "]) {
    assert.deepEqual(assembleBody({ ...base, message }), { ok: false, reason: "empty" }, JSON.stringify(message));
  }
  const kept = assembleBody({ ...base, message: "a\u{200b}b" });
  assert.ok(kept.ok && kept.body.message === "ab");
});

test("history is trimmed oldest first until the body fits 16 KiB", () => {
  const history = Array.from({ length: 8 }, (_, i) => ({ role: "user" as const, text: `${i}`.padEnd(1, "x") + "\u{1f600}".repeat(511) }));
  const out = assembleBody({ ...base, history });
  assert.ok(out.ok);
  if (out.ok) {
    assert.ok(new TextEncoder().encode(JSON.stringify(out.body)).length <= 16 * 1_024);
    assert.ok(out.body.history.length < 8);
    assert.equal(out.body.history.at(-1)?.text.startsWith("7"), true);
  }
});

test("a turn id is 22 base64url characters and fresh each time", () => {
  assert.match(newTurnId(), /^[A-Za-z0-9_-]{22}$/);
  assert.notEqual(newTurnId(), newTurnId());
  assert.equal(newTurnId(new Uint8Array(16).fill(255)), "_____________________w");
});

test("the language hint is sv, en or empty", () => {
  assert.deepEqual(["sv-SE", "sv", "en-GB", "EN", "de-DE", "", "svx"].map(langOf), ["sv", "sv", "en", "en", "", "", ""]);
});

test("the 202: only a bad turn or mode fails it; other keys are optional and extras are ignored", () => {
  const turn = "0".repeat(31) + "f";
  assert.deepEqual(parseAccepted({ turn, mode: "scout", left_today: 6, chat_open: true, extra: 1 }), { turn, mode: "scout", left_today: 6, chat_open: true });
  assert.deepEqual(parseAccepted({ turn, mode: "front" }), { turn, mode: "front", left_today: null, chat_open: null });
  assert.equal(parseAccepted({ turn, mode: "front", left_today: 500 })?.left_today, 99);
  assert.equal(parseAccepted({ turn, mode: "front", chat_open: "yes" })?.chat_open, null);
  for (const bad of [null, [], { mode: "front" }, { turn: "XYZ", mode: "front" }, { turn, mode: "wide" }, { turn: turn.toUpperCase(), mode: "front" }]) {
    assert.equal(parseAccepted(bad), null);
  }
});

const DIRTY = "x\u{202e}\u{200b}\u{e0041}y";
const slots = (v: unknown): string[] => (typeof v === "string" ? [v] : v && typeof v === "object" ? Object.values(v).flatMap(slots) : []);

test("S14: a hostile string in every string slot of every frame kind is cleaned", () => {
  const raws = [
    { kind: "step", seq: 1, tool: "market_size", label: DIRTY, ok: true },
    { kind: "refusal", seq: 2, code: "chat_off_topic", detail: DIRTY },
    {
      kind: "answer", seq: 3, lang: "sv", suggestions: [DIRTY], notices: ["ai_draft"],
      blocks: [{ text: DIRTY, claims: [{ text: DIRTY, status: "stated", source_ids: ["s1"], quote: DIRTY }] }],
      sources: [{ id: "s1", host: DIRTY, url: DIRTY, title: DIRTY, publisher: DIRTY, tier: "A", cls: "official", access: "read", fetched_at: DIRTY, published: DIRTY, stale: false, cited: true }],
    },
    { kind: "intent", seq: 4, mode: "guide", steps: [{ action_id: "leads.view.set", args: { view: DIRTY }, tier: "T1" }] },
  ];
  for (const raw of raws) {
    const frame = parseFrame(JSON.stringify(raw));
    assert.ok(frame, raw.kind);
    for (const s of slots(frame)) assert.doesNotMatch(s, /[\u{200b}\u{202e}]|\u{e0041}/u, raw.kind);
  }
});

test("frames: closed vocabularies, malformed input is dropped, unknown values take the most restrictive reading", () => {
  assert.equal(parseFrame("not json"), null);
  assert.equal(parseFrame(JSON.stringify({ kind: "debug", seq: 1 })), null);
  assert.equal(parseFrame(JSON.stringify({ kind: "status", seq: -1, phase: "working" })), null);
  assert.equal(parseFrame(JSON.stringify({ kind: "status", seq: 1, phase: "thinking" })), null);
  const a = parseFrame(JSON.stringify({
    kind: "answer", seq: 1, lang: "fr", notices: ["ai_draft", "<b>x</b>"], blocks: [{ text: "t", claims: [{ text: "c", status: "verified", source_ids: ["s1", 7] }] }],
    sources: [{ id: "s1", tier: "S", access: "fetch" }, { id: "javascript:1" }],
  }));
  assert.ok(a && a.kind === "answer");
  if (a && a.kind === "answer") {
    assert.equal(a.lang, "en");
    assert.deepEqual(a.notices, ["ai_draft"]);
    assert.equal(a.blocks[0]?.claims[0]?.status, "unknown");
    assert.deepEqual(a.blocks[0]?.claims[0]?.source_ids, ["s1"]);
    assert.equal(a.sources.length, 1);
    assert.equal(a.sources[0]?.tier, "unreviewed");
    assert.equal(a.sources[0]?.access, "link_only");
  }
  const lim = parseFrame(JSON.stringify({ kind: "limit", seq: 2, left_today: 4000, retry_after_s: "soon" }));
  assert.deepEqual(lim, { kind: "limit", seq: 2, left_today: 99, retry_after_s: null });
});

test("intent frames: at most 8 steps, every step well formed, unknown keys tolerated", () => {
  const step = { action_id: "leads.filter.reset", args: {}, tier: "T1", confirm: false };
  assert.ok(parseFrame(JSON.stringify({ kind: "intent", seq: 1, mode: "act", steps: [step], extra: 1 })));
  assert.equal(parseFrame(JSON.stringify({ kind: "intent", seq: 1, mode: "act", steps: Array(9).fill(step) })), null);
  assert.equal(parseFrame(JSON.stringify({ kind: "intent", seq: 1, mode: "run", steps: [step] })), null);
  assert.equal(parseFrame(JSON.stringify({ kind: "intent", seq: 1, mode: "act", steps: [{ ...step, action_id: "x;y" }] })), null);
  assert.equal(parseFrame(JSON.stringify({ kind: "intent", seq: 1, mode: "act", steps: [{ ...step, tier: "T9" }] })), null);
  assert.equal(parseFrame(JSON.stringify({ kind: "intent", seq: 1, mode: "act", steps: [{ ...step, args: [] }] })), null);
  assert.equal(parseFrame(JSON.stringify({ kind: "intent", seq: 1, mode: "act", steps: [] })), null, "an intent with nothing to do is dropped");
});

test("the named end event: a closed status, anything else is failed", () => {
  assert.deepEqual(["done", "stopped", "refused", "limit", "failed"].map((s) => parseEnd(JSON.stringify({ status: s }))), ["done", "stopped", "refused", "limit", "failed"]);
  assert.deepEqual(["{}", "x", JSON.stringify({ status: "cancelled" })].map(parseEnd), ["failed", "failed", "failed"]);
});

test("a failed POST is classified for the dock; the server's sentence wins, a code never renders raw", () => {
  const f = (status: number, code: string, message = "", retryAfter?: number) => classifyFailure({ status, code, message, ...(retryAfter === undefined ? {} : { retryAfter }) }, true);
  assert.equal(f(0, "not_configured").kind, "not_connected");
  assert.equal(f(404, "chat_off").text, copy.NOT_CONNECTED);
  assert.equal(f(404, "not_public").kind, "not_connected");
  assert.equal(f(404, "http_404").kind, "not_connected");
  assert.equal(f(404, "not_found").kind, "scout_gone");
  assert.equal(classifyFailure({ status: 404, code: "not_found", message: "" }, false).kind, "failed");
  const limited = f(429, "chat_limit_you", "You have used your share today.", 3600);
  assert.deepEqual([limited.kind, limited.text, limited.retryAfterS], ["limited", "You have used your share today.", 3600]);
  assert.equal(f(0, "network").text, copy.UNREACHABLE);
  assert.equal(f(400, "chat_input_refused", "That message can't be sent.").kind, "refused");
  assert.equal(f(0, "aborted").kind, "aborted");
  for (const code of ["chat_limit_xyz", "http_502", "bad_response", "weird"]) assert.equal(f(502, code).text, copy.UNKNOWN_CODE, code);
});

test("an HTTP error sentence is cleaned and cut like a frame's: no unseen code point, at most 400 characters", () => {
  const hostile = "That is not allowed.\u{202e}\u{200b}" + "x".repeat(1_000);
  const limited = classifyFailure({ status: 429, code: "chat_limit_you", message: hostile, retryAfter: 60 }, false);
  assert.equal(limited.kind, "limited");
  assert.equal(limited.text.length, 400);
  assert.doesNotMatch(limited.text, /[\u{202e}\u{200b}]/u);
  assert.equal(classifyFailure({ status: 400, code: "chat_body", message: "That message can't be sent." }, false).text, "That message can't be sent.");
});

const UNSEEN = /[\u0000-\u0008\u000b-\u001f\u0080-\u009f\u{200b}-\u{200f}\u{2060}\u{feff}\u{202a}-\u{202e}\u{2066}-\u{2069}\u{e0000}-\u{e007f}]/u;

test("the shared corpus in every string slot of an answer frame: parsed, cleaned, never a throw", () => {
  for (const c of loadCorpus()) {
    const t = c.text.slice(0, 200); // about 20 slots of 200 characters, even all escaped, stay under FRAME_MAX_CHARS
    const source = { id: "s1", host: t, url: t, title: t, publisher: t, tier: t, cls: t, access: t, fetched_at: t, published: t, stale: false, cited: true };
    const frame = parseFrame(JSON.stringify({
      kind: "answer", seq: 1, suggestions: [t], notices: [t], lang: t, sources: [source],
      blocks: [{ text: t, claims: [{ text: t, status: "stated", source_ids: [t], quote: t }] }],
    }));
    assert.ok(frame && frame.kind === "answer", c.id);
    for (const s of slots(frame)) assert.doesNotMatch(s, UNSEEN, c.id);
  }
});
```

- [ ] **Step 3: Run and expect the failure.** `node --test tools/checks/agent/chatwire.test.ts`. Expected: `# fail 20` (every test calls the stub: `Error: not implemented`); no import error.
- [ ] **Step 4: Overwrite the stub with the module.** Overwrite `frontend/src/app/scout/agent/chatWire.ts` with exactly:

```ts
/**
 * The pure half of the chat transport: what goes into a POST body, what comes out of a frame, and
 * what a failure means. `chatClient.ts` is the thin shell that sends it (it alone may touch
 * `engineClient.ts`, whose `./live` import `node --test` cannot resolve), so everything here is
 * loadable by the unit tests and holds no `fetch` and no stream.
 *
 * History lives in React state in the dock and nowhere else: no browser storage of any kind.
 * `scoutTag` is the share link a message was sent with; it is never on the wire and never stored.
 */
import type {
  Accepted, AnswerFrame, EndStatus, Frame, IntentStep, NoticeCode, SourceAccess, SourceTier, Tier,
  WireBlock, WireClaim, WireSource,
} from "./types.ts";
import { normalizeString, normalizeText } from "./answer/normalize.ts";
import {
  ACTIONS_MAX, ANSWER_MAX_CHARS, BODY_MAX_BYTES, DETAIL_MAX, DIGEST_MAX_BYTES, FRAME_MAX_CHARS, HISTORY_ITEM_MAX, HISTORY_MAX_ITEMS,
  MESSAGE_MAX, QUOTE_MAX, SEQ_MAX, SOURCES_MAX, STEP_LABEL_MAX, SUGGESTIONS_MAX, SUGGESTION_MAX,
} from "./flags.ts";
import { NOT_CONNECTED, SCOUT_GONE, UNREACHABLE, sentenceFor } from "./copy.ts";

const isRec = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const SCOUT_HEX = /^[a-f0-9]{32}$/;

/** A cut that never ends inside a surrogate pair (a lone surrogate would break the server's UTF-8). */
export function cutText(text: string, max: number): string {
  if (text.length <= max) return text;
  const last = text.charCodeAt(max - 1);
  return text.slice(0, last >= 0xd800 && last <= 0xdbff ? max - 1 : max);
}

// ── history ──────────────────────────────────────────────────────────────────

export type HistoryMessage = { role: "user" | "assistant"; text: string; scoutTag: string | null };
export type HistoryItem = { role: "user" | "assistant"; text: string };

/**
 * `bound` is the share link sent with THIS turn, or null when the context chip is off or the route
 * is not `/scout/run`. A message is kept iff its tag is null or equals `bound`: that one rule covers
 * chip off, a changed link, leaving the run, and a scout that is gone. Filter first, then take the
 * last 8, each cut to 1 KiB. The server treats history as untrusted regardless.
 */
export function buildHistory(messages: readonly HistoryMessage[], bound: string | null): HistoryItem[] {
  return messages
    .filter((m) => (m.scoutTag === null || m.scoutTag === bound) && m.text.trim() !== "")
    .slice(-HISTORY_MAX_ITEMS)
    .map((m) => ({ role: m.role, text: cutText(m.text, HISTORY_ITEM_MAX) }));
}

/** An assistant answer as plain history text: claim text in order, no marks, `unknown` claims left out. */
export function flattenAnswer(frame: Pick<AnswerFrame, "blocks">): string {
  const parts: string[] = [];
  for (const block of frame.blocks) {
    if (block.claims.length === 0) parts.push(block.text);
    else for (const claim of block.claims) if (claim.status !== "unknown") parts.push(claim.text);
  }
  return parts.join(" ").trim();
}

// ── the request ──────────────────────────────────────────────────────────────

/** 22 base64url characters from 16 random bytes: fresh on every send, so a retry within 60 s charges once. */
export function newTurnId(bytes: Uint8Array = crypto.getRandomValues(new Uint8Array(16))): string {
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

/** A browser language tag as the request's hint: "sv", "en" or "". The message's own language wins on the server. `chatClient.ts` reads `navigator.language`. */
export function langOf(language: string | undefined): "sv" | "en" | "" {
  const tag = (language ?? "").toLowerCase();
  return tag === "sv" || tag.startsWith("sv-") ? "sv" : tag === "en" || tag.startsWith("en-") ? "en" : "";
}

export type TurnInput = {
  message: string;
  history: readonly HistoryItem[];
  /** The share link bound to this turn, or null. */
  bound: string | null;
  screen: Record<string, unknown>;
  actions: readonly string[];
  lang: "sv" | "en" | "";
  turnId: string;
};
export type ChatBody = {
  message: string; turn_id: string; history: HistoryItem[]; screen?: Record<string, unknown>;
  actions?: string[]; lang: "sv" | "en" | ""; scout?: string;
};
export type TurnBody = ChatBody;
export type Assembled = { ok: true; body: ChatBody } | { ok: false; reason: "empty" | "too_long" | "bad_scout" };

/** Digest slices that describe a scout: they go only with a bound scout. */
const SCOUT_SLICES = ["run", "board", "sources"];
/** Total: a value JSON cannot hold (a BigInt, a cycle) counts as over every budget, so assembleBody never throws. */
const bytesOf = (value: unknown): number => {
  try {
    return new TextEncoder().encode(JSON.stringify(value)).length;
  } catch {
    return Number.POSITIVE_INFINITY;
  }
};

export function assembleBody(input: TurnInput): Assembled {
  // Unseen characters go first: a message of only those is empty here, as the server will read it (chat_body otherwise).
  const message = normalizeString(input.message).trim();
  if (message === "") return { ok: false, reason: "empty" };
  if (message.length > MESSAGE_MAX) return { ok: false, reason: "too_long" };
  if (input.bound !== null && !SCOUT_HEX.test(input.bound)) return { ok: false, reason: "bad_scout" };
  let screen: Record<string, unknown> = { ...input.screen };
  if (input.bound === null) for (const slice of SCOUT_SLICES) delete screen[slice];
  if (bytesOf(screen) > DIGEST_MAX_BYTES) screen = {};
  const actions = [...new Set(input.actions)].filter((id) => /^[a-z0-9_.]{1,48}$/.test(id)).slice(0, ACTIONS_MAX);
  const body: ChatBody = {
    message, turn_id: input.turnId, history: [...input.history], screen, actions, lang: input.lang,
    ...(input.bound === null ? {} : { scout: input.bound }),
  };
  while (body.history.length > 0 && bytesOf(body) > BODY_MAX_BYTES) body.history.shift();
  return { ok: true, body };
}

/**
 * The 202 of `POST /api/public/chat`. Rejected only for a missing or malformed `turn` or `mode`;
 * a missing or extra other key never fails the POST, and `chat_open` is read but not acted on.
 */
export function parseAccepted(body: unknown): Accepted | null {
  if (!isRec(body) || typeof body.turn !== "string" || !/^[0-9a-f]{32}$/.test(body.turn)) return null;
  const mode = (["front", "scout", "deep"] as const).find((m) => m === body.mode);
  if (mode === undefined) return null;
  const left = body.left_today;
  return {
    turn: body.turn, mode,
    left_today: typeof left === "number" && Number.isInteger(left) ? Math.min(99, Math.max(0, left)) : null,
    chat_open: typeof body.chat_open === "boolean" ? body.chat_open : null,
  };
}

// ── frames ───────────────────────────────────────────────────────────────────

const str = (v: unknown, max: number): string => (typeof v === "string" ? cutText(v, max) : "");
const int = (v: unknown, lo: number, hi: number): number | null =>
  typeof v === "number" && Number.isInteger(v) ? Math.min(hi, Math.max(lo, v)) : null;
const pick = <T extends string>(v: unknown, set: readonly T[]): T | undefined => set.find((s) => s === v);
const list = (v: unknown, max: number): unknown[] => (Array.isArray(v) ? v.slice(0, max) : []);

const TIERS = ["A", "B", "C", "unreviewed", "own"] as const satisfies readonly SourceTier[];
const ACCESSES = ["read", "reviewed", "link_only", "snippet", "own"] as const satisfies readonly SourceAccess[];
const NOTICE_CODES = ["instructions_ignored", "source_unavailable", "module_stale", "ai_draft"] as const satisfies readonly NoticeCode[];
const STEP_TIERS = ["T0", "T1", "T2", "T3"] as const satisfies readonly Tier[];
const END_STATUSES = ["done", "stopped", "refused", "limit", "failed"] as const satisfies readonly EndStatus[];

function parseClaim(v: unknown): WireClaim | null {
  if (!isRec(v) || typeof v.text !== "string") return null;
  const claim: WireClaim = {
    text: cutText(v.text, ANSWER_MAX_CHARS),
    // a status the client does not know is never shown as prose and never marked
    status: pick(v.status, ["stated", "inferred", "unknown"] as const) ?? "unknown",
    source_ids: list(v.source_ids, 8).filter((id): id is string => typeof id === "string").map((id) => cutText(id, 64)),
  };
  return typeof v.quote === "string" ? { ...claim, quote: cutText(v.quote, QUOTE_MAX) } : claim;
}

function parseSource(v: unknown): WireSource | null {
  if (!isRec(v) || typeof v.id !== "string" || !/^(s\d{1,4}|own:[A-Za-z0-9_.-]{1,64})$/.test(v.id)) return null;
  return {
    id: v.id, host: str(v.host, 253), url: str(v.url, 2048), title: str(v.title, 300), publisher: str(v.publisher, 200),
    // the most restrictive reading of a value we do not know
    tier: pick(v.tier, TIERS) ?? "unreviewed", cls: str(v.cls, 24), access: pick(v.access, ACCESSES) ?? "link_only",
    fetched_at: str(v.fetched_at, 40), published: str(v.published, 40), stale: v.stale === true, cited: v.cited === true,
  };
}

function parseAnswer(seq: number, v: Record<string, unknown>): AnswerFrame {
  const blocks: WireBlock[] = [];
  for (const raw of list(v.blocks, 16)) {
    if (!isRec(raw) || typeof raw.text !== "string") continue;
    blocks.push({ text: cutText(raw.text, ANSWER_MAX_CHARS), claims: list(raw.claims, 48).map(parseClaim).filter((c): c is WireClaim => c !== null) });
  }
  return {
    kind: "answer", seq, blocks,
    suggestions: list(v.suggestions, SUGGESTIONS_MAX).filter((s): s is string => typeof s === "string").map((s) => cutText(s, SUGGESTION_MAX)),
    sources: list(v.sources, SOURCES_MAX).map(parseSource).filter((s): s is WireSource => s !== null),
    notices: list(v.notices, 8).map((n) => pick(n, NOTICE_CODES)).filter((n): n is NoticeCode => n !== undefined),
    lang: v.lang === "sv" ? "sv" : "en", ...(v.partial === true ? { partial: true } : {}),
  };
}

function parseStep(v: unknown): IntentStep | null {
  if (!isRec(v) || typeof v.action_id !== "string" || !/^[a-z0-9_.]{1,48}$/.test(v.action_id)) return null;
  const tier = pick(v.tier, STEP_TIERS);
  if (tier === undefined || (v.args !== undefined && !isRec(v.args))) return null;
  return { action_id: v.action_id, args: isRec(v.args) ? v.args : {}, tier, confirm: typeof v.confirm === "boolean" ? v.confirm : null };
}

function parseSteps(v: unknown): IntentStep[] | null {
  if (!Array.isArray(v) || v.length === 0 || v.length > 8) return null;
  const steps: IntentStep[] = [];
  for (const raw of v) {
    const step = parseStep(raw);
    if (step === null) return null;
    steps.push(step);
  }
  return steps;
}

/** The frame of one decoded, normalised, `seq`-checked value, by its `kind`; null for an unknown kind or a malformed body. */
function frameOf(seq: number, v: Record<string, unknown>): Frame | null {
  switch (v.kind) {
    case "status": {
      const phase = pick(v.phase, ["checking", "working", "writing"] as const);
      return phase === undefined ? null : { kind: "status", seq, phase };
    }
    case "step":
      return {
        kind: "step", seq, tool: typeof v.tool === "string" && /^[a-z0-9_]{1,64}$/.test(v.tool) ? v.tool : "unknown",
        label: str(v.label, STEP_LABEL_MAX), ok: v.ok === true,
      };
    case "answer":
      return parseAnswer(seq, v);
    case "intent": {
      const mode = pick(v.mode, ["guide", "act"] as const);
      const steps = parseSteps(v.steps);
      return mode === undefined || steps === null ? null : { kind: "intent", seq, mode, steps };
    }
    case "refusal":
      return {
        kind: "refusal", seq, code: typeof v.code === "string" && /^[a-z_]{1,48}$/.test(v.code) ? v.code : "unknown",
        detail: str(v.detail, DETAIL_MAX),
      };
    case "limit":
      return { kind: "limit", seq, left_today: int(v.left_today, 0, 99), retry_after_s: int(v.retry_after_s, 0, 3_600) };
    default:
      return null;
  }
}

/**
 * One SSE `data:` payload to a frame, or null for anything oversized, malformed or of an unknown
 * `kind`. The whole decoded value passes `normalizeText` first, so no string slot is forgotten.
 * Total: it never throws.
 */
export function parseFrame(raw: string): Frame | null {
  if (raw.length > FRAME_MAX_CHARS) return null;
  let value: unknown;
  try {
    value = JSON.parse(raw);
  } catch {
    return null;
  }
  const v = normalizeText(value);
  if (!isRec(v) || typeof v.seq !== "number" || !Number.isSafeInteger(v.seq) || v.seq < 0 || v.seq > SEQ_MAX) return null;
  return frameOf(v.seq, v);
}

/** The named `end` event's status; anything unreadable is "failed". */
export function parseEnd(raw: string): EndStatus {
  if (raw.length > FRAME_MAX_CHARS) return "failed";
  try {
    const v: unknown = normalizeText(JSON.parse(raw));
    return (isRec(v) ? pick(v.status, END_STATUSES) : undefined) ?? "failed";
  } catch {
    return "failed";
  }
}

// ── failures ─────────────────────────────────────────────────────────────────

export type FailureLike = { status: number; code: string; message: string; retryAfter?: number };
export type TurnFailure = {
  kind: "not_connected" | "scout_gone" | "limited" | "refused" | "unreachable" | "aborted" | "failed";
  code: string;
  text: string;
  retryAfterS: number | null;
};

/**
 * What a failed POST means for the dock. The sentence is the server's `detail` when one arrived,
 * or ours for a state we create (not connected, cannot reach); a code never renders raw.
 */
export function classifyFailure(f: FailureLike, scoutSent: boolean): TurnFailure {
  const out = (kind: TurnFailure["kind"], text: string): TurnFailure => ({ kind, code: f.code, text, retryAfterS: f.retryAfter ?? null });
  // an HTTP error body is not a frame: it did not pass `normalizeText`, so its sentence is cleaned and cut here
  const detail = cutText(normalizeString(f.message), DETAIL_MAX);
  if (f.code === "aborted") return out("aborted", sentenceFor("aborted", ""));
  if (f.code === "not_configured" || f.code === "chat_off" || f.code === "not_public" || (f.status === 404 && f.code !== "not_found")) {
    return out("not_connected", NOT_CONNECTED);
  }
  if (f.status === 404 && scoutSent) return out("scout_gone", SCOUT_GONE);
  if (f.status === 429) return out("limited", sentenceFor(f.code, detail));
  if (f.status === 0 && f.code === "network") return out("unreachable", UNREACHABLE);
  if (f.status === 400 || f.status === 413) return out("refused", sentenceFor(f.code, detail));
  return out("failed", sentenceFor(f.code, detail));
}
```

- [ ] **Step 5: Run and expect pass.** `node --test tools/checks/agent/chatwire.test.ts`. Expected: `# pass 20`, `# skipped 0`, `# fail 0`.
- [ ] **Step 6: Mutation: the tag test dropped (S19).** Edit `frontend/src/app/scout/agent/chatWire.ts`: replace `.filter((m) => (m.scoutTag === null || m.scoutTag === bound) && m.text.trim() !== "")` with `.filter((m) => m.text.trim() !== "")`. Run `node --test tools/checks/agent/chatwire.test.ts`. Expected: RED (three S19 tests: chip off, a changed link, filter first). Restore with the inverse Edit; re-run green.
- [ ] **Step 7: Mutation: slice before filter (S19).** Edit the same file: replace

```text
    .filter((m) => (m.scoutTag === null || m.scoutTag === bound) && m.text.trim() !== "")
    .slice(-HISTORY_MAX_ITEMS)
```

with

```text
    .slice(-HISTORY_MAX_ITEMS)
    .filter((m) => (m.scoutTag === null || m.scoutTag === bound) && m.text.trim() !== "")
```

Run the test. Expected: RED (`S19: filter first, then take the last 8`). Restore; re-run green.
- [ ] **Step 8: Mutation: the deep walk skipped (S14).** Edit the same file: replace `  const v = normalizeText(value);` with `  const v = value;`. Run the test. Expected: RED (`S14: a hostile string in every string slot`). Restore; re-run green.
- [ ] **Step 9: Mutation: scout slices kept without a scout.** Edit the same file: delete the line `  if (input.bound === null) for (const slice of SCOUT_SLICES) delete screen[slice];` (replace it with an empty string). Run the test. Expected: RED (`the body carries scout only with a bound scout`; TypeScript will flag the unused `SCOUT_SLICES`, which is fine for a mutant run). Restore with the inverse Edit; re-run green.
- [ ] **Step 9a: Mutation: an unserialisable digest throws (X3-01).** Edit the same file: replace `    return Number.POSITIVE_INFINITY;` with `    throw new Error("unserialisable");`. Run the test. Expected: RED (`a digest JSON cannot hold (a BigInt, a cycle) is dropped, never thrown`). Restore; re-run green.
- [ ] **Step 9b: Mutation: the empty check before the strip (X3-02).** Edit the same file: replace `  const message = normalizeString(input.message).trim();` with `  const message = input.message.trim();`. Run the test. Expected: RED (`a message of only unseen characters is empty`). Restore; re-run green.
- [ ] **Step 10: Mutation: an HTTP error sentence passed on raw.** Edit the same file: replace `  const detail = cutText(normalizeString(f.message), DETAIL_MAX);` with `  const detail = f.message;`. Run the test. Expected: RED (`an HTTP error sentence is cleaned and cut like a frame's`; TypeScript flags the unused `normalizeString`, fine for a mutant run). Restore; re-run green.
- [ ] **Step 11: Mutation: an intent with no steps is accepted.** Edit the same file: replace `if (!Array.isArray(v) || v.length === 0 || v.length > 8) return null;` with `if (!Array.isArray(v) || v.length > 8) return null;`. Run the test. Expected: RED (`intent frames: at most 8 steps, every step well formed, unknown keys tolerated`). Restore; re-run green.
- [ ] **Step 12: The bounds test.** Every size the client reads from a frame has a cap that is checked before the work: the whole frame first, then each text slot and the source list, and a `seq` above the cap is a broken frame (one frame with `seq` 9007199254740991 would otherwise outrank every later frame, and the turn would end "done" with no answer). Create `tools/checks/agent/chatwire-bounds.test.ts` with exactly:

```ts
// Every size the client reads from a frame has a cap that is checked before the work: the whole frame first, then
// each text slot and the source list. These are the 10x-the-cap cases.
// Mutation record:
//   seen red 2026-10-07: the FRAME_MAX_CHARS line removed from parseFrame (JSON.parse runs on a 640 KiB frame)
//   seen red 2026-10-07: claim text no longer cut (text: v.text); the quote no longer cut; the source list cut at 64 not 20
//   seen red 2026-10-07: the SEQ_MAX test removed from parseFrame (a frame with seq 2^53-1 is accepted)
import test, { mock } from "node:test";
import assert from "node:assert/strict";
import { parseEnd, parseFrame } from "../../../frontend/src/app/scout/agent/chatWire.ts";
import { ANSWER_MAX_CHARS, FRAME_MAX_CHARS, QUOTE_MAX, SEQ_MAX, SOURCES_MAX } from "../../../frontend/src/app/scout/agent/flags.ts";

test("a frame over the size cap is dropped before JSON.parse runs, at 1x and 10x the cap", () => {
  const parse = mock.method(JSON, "parse");
  try {
    for (const size of [FRAME_MAX_CHARS + 1, FRAME_MAX_CHARS * 10]) {
      const raw = JSON.stringify({ kind: "status", seq: 1, phase: "working", pad: "x".repeat(size) });
      assert.equal(parseFrame(raw), null, `${size} chars`);
      assert.equal(parseEnd(raw), "failed", `${size} chars (end)`);
    }
    const blocks = Array.from({ length: 500_000 }, () => '{"text":"x","claims":[]}').join(",");
    assert.equal(parseFrame(`{"kind":"answer","seq":1,"blocks":[${blocks}]}`), null, "500,000 blocks");
    assert.equal(parse.mock.callCount(), 0, "JSON.parse must not run on an oversized frame");
  } finally {
    parse.mock.restore();
  }
  assert.ok(parseFrame(JSON.stringify({ kind: "status", seq: 1, phase: "working" })), "a normal frame still parses");
});

test("text slots and the source list are cut at their limits; a cut never ends inside a surrogate pair", () => {
  const frame = parseFrame(JSON.stringify({
    kind: "answer", seq: 1,
    blocks: [{ text: "b".repeat(ANSWER_MAX_CHARS + 100), claims: [{ text: "c".repeat(ANSWER_MAX_CHARS + 100), status: "stated", source_ids: [], quote: "q".repeat(QUOTE_MAX - 1) + "\u{1f600}" }] }],
    sources: Array.from({ length: SOURCES_MAX * 3 }, (_, i) => ({ id: `s${i}` })),
  }));
  assert.ok(frame && frame.kind === "answer");
  if (frame && frame.kind === "answer") {
    assert.equal(frame.blocks[0]?.text.length, ANSWER_MAX_CHARS);
    assert.equal(frame.blocks[0]?.claims[0]?.text.length, ANSWER_MAX_CHARS);
    assert.equal(frame.blocks[0]?.claims[0]?.quote?.length, QUOTE_MAX - 1, "the pair at the cut is dropped whole");
    assert.equal(frame.sources.length, SOURCES_MAX);
  }
});

test("a seq above the cap is a broken frame, so one frame cannot outrank every later one", () => {
  assert.ok(parseFrame(JSON.stringify({ kind: "status", seq: SEQ_MAX, phase: "working" })));
  assert.equal(parseFrame(JSON.stringify({ kind: "status", seq: SEQ_MAX + 1, phase: "working" })), null);
  assert.equal(parseFrame(JSON.stringify({ kind: "status", seq: Number.MAX_SAFE_INTEGER, phase: "working" })), null);
});
```

Run `node --test tools/checks/agent/chatwire-bounds.test.ts`. Expected: `# pass 3`, `# fail 0`.
- [ ] **Step 13: Mutations of the bounds, one at a time (each: edit `chatWire.ts`, run only `chatwire-bounds.test.ts`, expect exactly the named test RED, restore, re-run green).** (a) delete the line `  if (raw.length > FRAME_MAX_CHARS) return null;` (in `parseFrame`): RED `a frame over the size cap is dropped before JSON.parse runs`. (b) replace `text: cutText(v.text, ANSWER_MAX_CHARS),` with `text: v.text,`: RED `text slots and the source list are cut`. (c) replace `quote: cutText(v.quote, QUOTE_MAX)` with `quote: v.quote`: RED, the same test. (d) replace `list(v.sources, SOURCES_MAX)` with `list(v.sources, 64)`: RED, the same test. (e) replace ` || v.seq > SEQ_MAX) return null;` with `) return null;`: RED `a seq above the cap is a broken frame`.
- [ ] **Step 14: Checkpoint.** `node --test tools/checks/agent/chatwire.test.ts tools/checks/agent/chatwire-bounds.test.ts && cd frontend && npm run typecheck && npm run lint`. Expected: green. Report to the founder. Do not stage or commit.

## Task 9: `turnStream.ts`, the reconnecting stream policy

**Files:**
- Create: `frontend/src/app/scout/agent/turnStream.ts`
- Test: `tools/checks/agent/turnstream.test.ts`

**Interfaces:** Consumes: `parseEnd`, `parseFrame` from `./chatWire.ts` (Task 8); the stream constants of `./flags.ts` (Task 2); `EndStatus`, `Frame` from `./types.ts`. Produces: `type StreamState = "connecting" | "open" | "retrying" | "closed"`; `type LiveSource` (the slice of the browser's event stream used: `readyState`, `onopen`, `onmessage`, `onerror`, `addEventListener("end", ...)`, `close()`); `type StreamEnv = { url(after: number): string; open(url: string): LiveSource; setTimer(fn: () => void, ms: number): unknown; clearTimer(handle: unknown): void; random(): number }`; `type GiveUp = "reopens" | "deadline" | "unavailable"`; `type StreamHandlers = { onFrame(frame: Frame): void; onEnd(status: EndStatus): void; onConnection?(state: StreamState): void; onGiveUp?(reason: GiveUp): void }`; `giveUpOf(handlers: StreamHandlers, reason: GiveUp): void` (calls `onGiveUp`, or `onEnd("failed")` when there is none); `turnEventsUrl(base: string, turn: string, after: number): string | null` (the events address, or null for a handle that is not 32 lowercase hex, a cursor that is not a whole number from 0, or no engine); `runTurnStream(env: StreamEnv, handlers: StreamHandlers, after?: number): { close(): void }` (a state object `Stream` and one small function per event: no function above 20 decision points). Policy: `engineClient.openEvents`' (reopen 2 s doubling to 30 s with jitter drawn from the upper half, 3 errors in a row, "retrying" only after 5 s, close on `end`), plus: a frame at or below the last `seq` is dropped, a repeated `end` is ignored, the turn gives up after 3 hand reopens that never reached `open` (the 4th abandonment) or after 120 s, and `close()` clears every timer and never reopens; a frame or `end` handed to a source after Stop is not delivered.

- [ ] **Step 1: Create the stub.** Create `frontend/src/app/scout/agent/turnStream.ts` with exactly:

```ts
// STUB (Task 9 Step 1): the runtime names of the Interfaces block; Step 4 overwrites this whole file.
export function giveUpOf(_handlers: unknown, _reason: unknown): never {
  throw new Error("not implemented");
}
export function turnEventsUrl(_base: unknown, _turn: unknown, _after: unknown): never {
  throw new Error("not implemented");
}
export function runTurnStream(_env: unknown, _handlers: unknown, _after?: unknown): never {
  throw new Error("not implemented");
}
```

- [ ] **Step 2: Write the failing test.** Create `tools/checks/agent/turnstream.test.ts` with exactly:

```ts
// The turn stream's policy with a fake event stream and a fake clock: frames in order, no replays,
// the first `end` closes, a stale stream says retrying, hand reopens back off, three failed reopens
// or 120 s end the turn, and Stop closes without reopening.
// Mutation record:
//   seen red 2026-10-06: frames at or below the last seq are no longer dropped (a replay reaches the dock)
//   seen red 2026-10-06: stop() no longer clears the reopen timer (a closed turn reopens its stream)
//   seen red 2026-10-07: turnEventsUrl without its handle test (a 31-hex or uppercase handle makes an address)
//   seen red 2026-10-07: onMessage without its stopped guard (a frame sent to a closed source is delivered)
import test from "node:test";
import assert from "node:assert/strict";
import { runTurnStream, turnEventsUrl } from "../../../frontend/src/app/scout/agent/turnStream.ts";
import type { LiveSource, StreamEnv } from "../../../frontend/src/app/scout/agent/turnStream.ts";
import type { EndStatus, Frame } from "../../../frontend/src/app/scout/agent/types.ts";

class Fake implements LiveSource {
  readyState = 0;
  onopen: (() => void) | null = null;
  onmessage: ((e: { data: string }) => void) | null = null;
  onerror: (() => void) | null = null;
  ends: ((e: { data: string }) => void)[] = [];
  closed = false;
  url: string;
  constructor(url: string) { this.url = url; }
  addEventListener(_type: "end", listener: (e: { data: string }) => void): void { this.ends.push(listener); }
  close(): void { this.closed = true; this.readyState = 2; }
  send(frame: object): void { this.onmessage?.({ data: JSON.stringify(frame) }); }
  end(status: string): void { for (const l of this.ends) l({ data: JSON.stringify({ status }) }); }
}

function rig(options: { throwOnOpen?: boolean; bare?: boolean } = {}) {
  let now = 0;
  const timers: { id: number; at: number; fn: () => void }[] = [];
  let next = 1;
  const sources: Fake[] = [];
  const env: StreamEnv = {
    url: (after) => `https://engine.example.invalid/e?after=${after}`,
    open: (url) => {
      if (options.throwOnOpen) throw new Error("no stream");
      const s = new Fake(url);
      sources.push(s);
      return s;
    },
    setTimer: (fn, ms) => { const id = next++; timers.push({ id, at: now + ms, fn }); return id; },
    clearTimer: (h) => { const i = timers.findIndex((t) => t.id === h); if (i >= 0) timers.splice(i, 1); },
    random: () => 0,
  };
  const log: string[] = [];
  const frames: Frame[] = [];
  const ends: EndStatus[] = [];
  const stream = runTurnStream(env, {
    onFrame: (f) => frames.push(f), onEnd: (s) => ends.push(s), onConnection: (s) => log.push(s),
    ...(options.bare ? {} : { onGiveUp: (r: string) => log.push(`giveup:${r}`) }),
  });
  const advance = (ms: number): void => {
    const to = now + ms;
    for (;;) {
      timers.sort((a, b) => a.at - b.at);
      const t = timers[0];
      if (t === undefined || t.at > to) break;
      timers.shift();
      now = t.at;
      t.fn();
    }
    now = to;
  };
  return { sources, frames, ends, log, stream, advance, timers };
}
const status = (seq: number) => ({ kind: "status", seq, phase: "working" });

test("frames arrive in order and a replayed seq is dropped", () => {
  const r = rig();
  r.sources[0]?.send(status(1));
  r.sources[0]?.send(status(2));
  r.sources[0]?.send(status(2));
  r.sources[0]?.send({ kind: "debug", seq: 3 });
  assert.deepEqual(r.frames.map((f) => f.seq), [1, 2]);
});

test("the first end closes the stream; a repeated end is ignored; an unknown status is failed", () => {
  const r = rig();
  r.sources[0]?.end("done");
  r.sources[0]?.end("done");
  assert.deepEqual(r.ends, ["done"]);
  assert.equal(r.sources[0]?.closed, true);
  const r2 = rig();
  r2.sources[0]?.end("exploded");
  assert.deepEqual(r2.ends, ["failed"]);
});

test("a routine reconnect says retrying only after 5 s, and open clears it", () => {
  const r = rig();
  r.sources[0]?.onopen?.();
  r.sources[0]?.onerror?.();
  r.advance(4_000);
  assert.equal(r.log.includes("retrying"), false);
  r.advance(1_500);
  assert.equal(r.log.at(-1), "retrying");
  r.sources[0]?.onopen?.();
  assert.equal(r.log.at(-1), "open");
});

test("an abandoned stream is reopened by hand from the last seq, backing off 2 s then 4 s", () => {
  const r = rig();
  r.sources[0]?.send(status(1));
  r.sources[0]?.close();
  r.sources[0]?.onerror?.();
  r.advance(900);
  assert.equal(r.sources.length, 1);
  r.advance(200);
  assert.equal(r.sources.length, 2);
  assert.match(r.sources[1]?.url ?? "", /after=1$/);
  r.sources[1]?.close();
  r.sources[1]?.onerror?.();
  r.advance(1_900);
  assert.equal(r.sources.length, 2);
  r.advance(200);
  assert.equal(r.sources.length, 3);
});

test("three failed reopens end the turn", () => {
  const r = rig();
  for (let i = 0; i < 4; i++) {
    const s = r.sources.at(-1);
    s?.close();
    s?.onerror?.();
    r.advance(31_000);
  }
  assert.equal(r.log.at(-1), "giveup:reopens");
  assert.equal(r.sources.length, 4);
});

test("the 120 s wall clock ends the turn", () => {
  const r = rig();
  r.advance(119_000);
  assert.equal(r.log.includes("giveup:deadline"), false);
  r.advance(2_000);
  assert.equal(r.log.at(-1), "giveup:deadline");
});

test("Stop closes the stream, cancels every timer and never reopens", () => {
  const r = rig();
  r.sources[0]?.close();
  r.sources[0]?.onerror?.();
  assert.ok(r.timers.length > 0);
  r.stream.close();
  r.stream.close();
  assert.equal(r.timers.length, 0);
  r.advance(200_000);
  assert.equal(r.sources.length, 1);
  assert.equal(r.log.filter((s) => s === "closed").length, 1);
});

test("a stream that cannot be opened is unavailable", () => {
  const r = rig({ throwOnOpen: true });
  assert.equal(r.log.at(-1), "giveup:unavailable");
});

test("without an onGiveUp handler the turn simply ends failed", () => {
  const r = rig({ throwOnOpen: true, bare: true });
  assert.deepEqual(r.ends, ["failed"]);
});

test("a frame sent to a source after Stop is not delivered", () => {
  const r = rig();
  r.stream.close();
  r.sources[0]?.send(status(1));
  r.sources[0]?.end("done");
  assert.deepEqual([r.frames.length, r.ends.length], [0, 0]);
});

test("the events address: only a 32-hex handle, a whole-number cursor and an engine make one", () => {
  const base = "https://engine.example.invalid";
  const turn = "a".repeat(32);
  assert.equal(turnEventsUrl(base, turn, 3), `${base}/api/public/chat/${turn}/events?after=3`);
  for (const bad of ["a".repeat(31), "a".repeat(33), "A".repeat(32), `../${"a".repeat(29)}`, `${turn}\n`, ""]) assert.equal(turnEventsUrl(base, bad, 0), null, JSON.stringify(bad));
  for (const after of [-1, 1.5, Number.NaN, Number.POSITIVE_INFINITY, 2 ** 53]) assert.equal(turnEventsUrl(base, turn, after), null, String(after));
  assert.equal(turnEventsUrl("", turn, 0), null, "no engine");
});
```

- [ ] **Step 3: Run and expect the failure.** `node --test tools/checks/agent/turnstream.test.ts`. Expected: `# fail 11` (every test calls the stub: `Error: not implemented`); no import error.
- [ ] **Step 4: Overwrite the stub with the module.** Overwrite `frontend/src/app/scout/agent/turnStream.ts` with exactly:

```ts
/**
 * The reconnecting stream of one chat turn, with the browser's `EventSource` and the timers handed
 * in, so the policy is unit-tested without a browser. `chatClient.ts` supplies the real ones. The
 * policy is `engineClient.openEvents`' (reopen 2 s doubling to 30 s with jitter, 3 errors in a row,
 * stale after 5 s, close on `end`; duplicate constants live in `flags.ts` and fold into a shared
 * helper once the security session's edits to `engineClient.ts` land) plus what a turn needs:
 * frames at or below the last `seq` are dropped, a repeated `end` is ignored, and the turn gives
 * up after 3 hand reopens that never reached `open`, or after the client's wall clock (120 s).
 */
import type { EndStatus, Frame } from "./types.ts";
import { MAX_ERRORS_IN_A_ROW, MAX_REOPENS, REOPEN_MAX_MS, REOPEN_MIN_MS, STALE_AFTER_MS, TURN_DEADLINE_MS } from "./flags.ts";
import { parseEnd, parseFrame } from "./chatWire.ts";

export type StreamState = "connecting" | "open" | "retrying" | "closed";

/** The slice of the browser's event stream this needs. */
export type LiveSource = {
  readyState: number;
  onopen: (() => void) | null;
  onmessage: ((e: { data: string }) => void) | null;
  onerror: (() => void) | null;
  addEventListener(type: "end", listener: (e: { data: string }) => void): void;
  close(): void;
};
export type StreamEnv = {
  url(after: number): string;
  open(url: string): LiveSource;
  setTimer(fn: () => void, ms: number): unknown;
  clearTimer(handle: unknown): void;
  random(): number;
};
export type StreamHandlers = {
  onFrame(frame: Frame): void;
  onEnd(status: EndStatus): void;
  onConnection?(state: StreamState): void;
  /** The turn cannot continue: reopens failed, the wall clock ran out, or no stream could be opened. Without it, `onEnd("failed")`. */
  onGiveUp?(reason: GiveUp): void;
};
export type GiveUp = "reopens" | "deadline" | "unavailable";

/** One place that says a turn is over for a reason of the stream's own. */
export function giveUpOf(handlers: StreamHandlers, reason: GiveUp): void {
  if (handlers.onGiveUp) handlers.onGiveUp(reason);
  else handlers.onEnd("failed");
}

/** The events address of one turn, or null for a handle that is not 32 lowercase hex, a cursor that is not a whole number from 0, or no engine. */
export function turnEventsUrl(base: string, turn: string, after: number): string | null {
  if (base === "" || !/^[0-9a-f]{32}$/.test(turn) || !Number.isSafeInteger(after) || after < 0) return null;
  return `${base}/api/public/chat/${turn}/events?after=${after}`;
}

/** `EventSource.CLOSED`. */
const CLOSED = 2;

/** One turn's stream state, shared by the small handlers below (each at most 20 decision points). */
type Stream = {
  env: StreamEnv;
  handlers: StreamHandlers;
  lastSeq: number;
  source: LiveSource | null;
  reopenTimer: unknown;
  staleTimer: unknown;
  deadline: unknown;
  backoff: number;
  errorsInARow: number;
  abandoned: number;
  stopped: boolean;
};

function stop(st: Stream): void {
  st.stopped = true;
  st.env.clearTimer(st.reopenTimer);
  st.env.clearTimer(st.staleTimer);
  st.env.clearTimer(st.deadline);
  st.source?.close();
  st.source = null;
}

function giveUp(st: Stream, reason: GiveUp): void {
  if (st.stopped) return;
  stop(st);
  st.handlers.onConnection?.("closed");
  giveUpOf(st.handlers, reason);
}

function clearStale(st: Stream): void {
  st.env.clearTimer(st.staleTimer);
  st.staleTimer = undefined;
}

function onOpen(st: Stream): void {
  st.backoff = REOPEN_MIN_MS;
  st.errorsInARow = 0;
  st.abandoned = 0;
  clearStale(st);
  st.handlers.onConnection?.("open");
}

function onMessage(st: Stream, data: string): void {
  if (st.stopped) return;
  const frame = parseFrame(data);
  if (frame === null || frame.seq <= st.lastSeq) return;
  st.lastSeq = frame.seq;
  st.handlers.onFrame(frame);
}

function onEnd(st: Stream, data: string): void {
  if (st.stopped) return;
  const status = parseEnd(data);
  stop(st);
  st.handlers.onConnection?.("closed");
  st.handlers.onEnd(status);
}

function scheduleReopen(st: Stream): void {
  st.handlers.onConnection?.("retrying");
  const wait = st.backoff * (0.5 + st.env.random() / 2);
  st.backoff = Math.min(REOPEN_MAX_MS, st.backoff * 2);
  st.env.clearTimer(st.reopenTimer);
  st.reopenTimer = st.env.setTimer(() => {
    if (!st.stopped) open(st);
  }, wait);
}

/** The browser gave this stream up, or keeps failing to get it back: stop its retries, reopen by hand or give up. */
function abandon(st: Stream, es: LiveSource): void {
  es.close();
  st.source = null;
  clearStale(st);
  st.abandoned += 1;
  if (st.abandoned > MAX_REOPENS) giveUp(st, "reopens");
  else scheduleReopen(st);
}

/** The routine reconnect: say "retrying" only if it has not come back in a few seconds. */
function armStale(st: Stream): void {
  if (st.staleTimer !== undefined) return;
  st.staleTimer = st.env.setTimer(() => {
    st.staleTimer = undefined;
    if (!st.stopped) st.handlers.onConnection?.("retrying");
  }, STALE_AFTER_MS);
}

function onError(st: Stream, es: LiveSource): void {
  if (st.stopped || es !== st.source) return;
  st.errorsInARow += 1;
  if (es.readyState === CLOSED || st.errorsInARow >= MAX_ERRORS_IN_A_ROW) abandon(st, es);
  else armStale(st);
}

function open(st: Stream): void {
  st.handlers.onConnection?.("connecting");
  let es: LiveSource;
  try {
    es = st.env.open(st.env.url(st.lastSeq));
  } catch {
    giveUp(st, "unavailable");
    return;
  }
  st.source = es;
  es.onopen = () => onOpen(st);
  es.onmessage = (e) => onMessage(st, e.data);
  es.addEventListener("end", (e) => onEnd(st, e.data));
  es.onerror = () => onError(st, es);
}

export function runTurnStream(env: StreamEnv, handlers: StreamHandlers, after = 0): { close(): void } {
  const st: Stream = {
    env, handlers, lastSeq: after, source: null, reopenTimer: undefined, staleTimer: undefined, deadline: undefined,
    backoff: REOPEN_MIN_MS, errorsInARow: 0, abandoned: 0, stopped: false,
  };
  st.deadline = env.setTimer(() => giveUp(st, "deadline"), TURN_DEADLINE_MS);
  open(st);
  return {
    close() {
      if (st.stopped) return;
      stop(st);
      handlers.onConnection?.("closed");
    },
  };
}
```

- [ ] **Step 5: Run and expect pass.** `node --test tools/checks/agent/turnstream.test.ts`. Expected: `# pass 11`, `# fail 0`.
- [ ] **Step 6: Mutation: replayed frames reach the dock.** Edit `frontend/src/app/scout/agent/turnStream.ts`: replace `if (frame === null || frame.seq <= st.lastSeq) return;` with `if (frame === null) return;`. Run `node --test tools/checks/agent/turnstream.test.ts`. Expected: RED (`a replayed seq is dropped`). Restore with the inverse Edit; re-run green.
- [ ] **Step 7: Mutation: Stop leaves the reopen timer armed.** Edit the same file: replace

```text
  st.stopped = true;
  st.env.clearTimer(st.reopenTimer);
```

with

```text
  st.stopped = true;
```

Run the test. Expected: RED (`Stop closes the stream, cancels every timer and never reopens`). Restore; re-run green.
- [ ] **Step 8: Mutation: the events address accepts any handle.** Edit the same file: replace `!/^[0-9a-f]{32}$/.test(turn)` with `false`. Run the test. Expected: RED (`the events address`). Restore; re-run green.
- [ ] **Step 9: Mutation: a frame is delivered after Stop.** Edit the same file: replace

```text
function onMessage(st: Stream, data: string): void {
  if (st.stopped) return;
```

with

```text
function onMessage(st: Stream, data: string): void {
```

Run the test. Expected: RED (`a frame sent to a source after Stop is not delivered`). Restore; re-run green.
- [ ] **Step 10: Checkpoint.** `node --test tools/checks/agent/turnstream.test.ts && cd frontend && npm run typecheck && npm run lint`. Expected: green. Report to the founder. Do not stage or commit.

## Task 10: `chatClient.ts`, the shell over the one door

**Files:**
- Create: `frontend/src/app/scout/agent/chatClient.ts`
- Verified by: `npm run typecheck`, `npm run lint`, `tools/checks/agent/static.test.ts` (Task 14), `tools/checks/check-engine-door.mjs` (Task 12) and the browser pass of plan w1e. No node test can load this file: it imports `../engineClient`, whose `./live` import has no `.ts` suffix (see SQ1).

**Precondition (check first):** the brief contains a `DOOR=exported` or `DOOR=private` line from Task 1. If it does not, report BLOCKED and change nothing.

**Interfaces:** Consumes: `call`, `writeInit`, type `EngineResult` from `../engineClient` (Task 3); `ENGINE_URL` from `../live`; `langOf`, `parseAccepted`, type `ChatBody` from `./chatWire.ts` (Task 8); `runTurnStream`, `giveUpOf`, `turnEventsUrl`, types `LiveSource`, `StreamHandlers` from `./turnStream.ts` (Task 9). Produces (what the dock imports, the spec's names): `postTurn(body: ChatBody, opts?: { signal?: AbortSignal }): Promise<EngineResult<Accepted>>` (`POST /api/public/chat`, `X-Phiuto-Request: 1`, the 15 s deadline and `cleanWire` come from `call`; a 202 missing `turn` or `mode` is `bad_response`); `openTurnEvents(turn: string, handlers: StreamHandlers, opts?: { after?: number }): { close(): void }` (one `EventSource` to `/api/public/chat/{turn}/events?after=N`; with no engine, no `EventSource` or a malformed handle it reports `unavailable` through `giveUpOf`); `langHint(): "sv" | "en" | ""` (`navigator.language` through `langOf`: the one place under `agent/` that reads `navigator`); and re-exports of `buildHistory`, `flattenAnswer`, `assembleBody`, `newTurnId`, `classifyFailure` and the types `ChatBody`, `HistoryMessage`, `TurnBody`, `TurnFailure`. The dock builds every request body with `assembleBody` and nowhere else (Task 14 `static.test.ts`).

- [ ] **Step 1: Confirm the door is open.** `node --test tools/checks/agent/engineclient.test.ts`. Expected: `# pass 3` (Task 3 exported the primitives). If it is red and the brief says `DOOR=exported`, Task 3 is incomplete: report BLOCKED, do not switch to the alternative. Use the alternative in Step 5 only when the brief says `DOOR=private`.
- [ ] **Step 2: Create the shell.** Create `frontend/src/app/scout/agent/chatClient.ts` with exactly:

```ts
/**
 * The chat transport: the one module besides `engineClient.ts` that may use its primitives and the
 * only one that opens the chat stream (`tools/checks/check-engine-door.mjs` enforces both). It is
 * a shell: the body, frame and failure logic is in `chatWire.ts` and the reconnect policy in
 * `turnStream.ts`, both pure and unit-tested. Nothing is stored: no storage API, no cookie.
 *
 *   POST /api/public/chat              202 {turn, mode, left_today, chat_open}
 *   GET  /api/public/chat/{turn}/events?after=N   default `message` events with a JSON `kind`,
 *                                      plus the named `end` event; one EventSource per turn
 */
import { call, writeInit } from "../engineClient";
import type { EngineResult } from "../engineClient";
import { ENGINE_URL } from "../live";
import type { Accepted } from "./types.ts";
import { langOf, parseAccepted } from "./chatWire.ts";
import type { ChatBody } from "./chatWire.ts";
import { giveUpOf, runTurnStream, turnEventsUrl } from "./turnStream.ts";
import type { LiveSource, StreamHandlers } from "./turnStream.ts";

export { buildHistory, flattenAnswer, assembleBody, newTurnId, classifyFailure } from "./chatWire.ts";
export type { ChatBody, HistoryMessage, TurnBody, TurnFailure } from "./chatWire.ts";

/** `navigator.language` as the request's hint ("sv", "en" or ""): the one place under `agent/` that reads `navigator`. */
export function langHint(): "sv" | "en" | "" {
  return langOf(typeof navigator === "undefined" ? undefined : navigator.language);
}

/**
 * Sends one turn. `call` supplies the 15 s deadline, `cors` without credentials, `cleanWire`, and
 * the failure shape (`status`, `code`, the server's `detail` as `message`, `retryAfter`). A 202
 * missing `turn` or `mode` is `bad_response`; any other missing or extra key is fine.
 */
export function postTurn(body: ChatBody, { signal }: { signal?: AbortSignal } = {}): Promise<EngineResult<Accepted>> {
  return call("/api/public/chat", { ...writeInit("POST", body), ...(signal === undefined ? {} : { signal }) }, parseAccepted);
}

/** `EventSource` as the slice `LiveSource` names: handlers are forwarded and the event objects narrowed to what is read. */
function adapt(es: EventSource): LiveSource {
  const live: LiveSource = {
    get readyState() {
      return es.readyState;
    },
    onopen: null,
    onmessage: null,
    onerror: null,
    addEventListener: (_type, listener) => es.addEventListener("end", (e) => listener({ data: e instanceof MessageEvent ? String(e.data) : "" })),
    close: () => es.close(),
  };
  es.onopen = () => live.onopen?.();
  es.onmessage = (e) => live.onmessage?.({ data: String(e.data) });
  es.onerror = () => live.onerror?.();
  return live;
}

/**
 * The turn's ledger over the native EventSource (GET, no credentials). Stop closes it and never
 * reopens it. With no engine, no `EventSource` or a malformed handle, it reports `unavailable`.
 */
export function openTurnEvents(turn: string, handlers: StreamHandlers, { after = 0 }: { after?: number } = {}): { close(): void } {
  const first = turnEventsUrl(ENGINE_URL, turn, after);
  if (first === null || typeof EventSource === "undefined") {
    handlers.onConnection?.("closed");
    giveUpOf(handlers, "unavailable");
    return { close() {} };
  }
  return runTurnStream(
    {
      url: (seq) => turnEventsUrl(ENGINE_URL, turn, seq) ?? first,
      open: (url) => adapt(new EventSource(url)),
      setTimer: (fn, ms) => setTimeout(fn, ms),
      // the handle is whatever `setTimer` returned, which is a `setTimeout` handle here; the policy only passes it back
      clearTimer: (handle) => clearTimeout(handle as ReturnType<typeof setTimeout>),
      random: () => Math.random(),
    },
    handlers,
    after,
  );
}
```

- [ ] **Step 3: Typecheck and lint.** `cd frontend && npm run typecheck && npm run lint`. Expected: exit 0 both. A type error here usually means `call`'s signature drifted in the security session's rewrite: re-read `call` in `engineClient.ts` and adapt only this file.
- [ ] **Step 4: Check the door by hand.** From the repo root: `grep -nE "fetch\(|EventSource" frontend/src/app/scout/agent/chatClient.ts`. Expected: the `EventSource` references only (`typeof EventSource`, `adapt(es: EventSource)`, `new EventSource(url)`, `es.addEventListener` is not a match); there is no `fetch(` in this file in the normal variant.
- [ ] **Step 5: Alternative, only when the brief says `DOOR=private` (the security session declined the `export` words in Task 3).** In `chatClient.ts`, replace the line `import { call, writeInit } from "../engineClient";` with `import { cleanWire, parseRetryAfter } from "../engineClient";` (both already exported) and replace the whole `postTurn` function (its doc comment through its closing brace) with the private copy below. The cost is a duplicated 15 s timeout policy, folded into the primitives once the security edits land. `tools/checks/check-engine-door.mjs` allows `fetch(` in this file. The Task 3 test is then skipped (record that in the Checkpoint).

```ts
/**
 * Sends one turn, privately: the same POST as `call` would make (15 s deadline, cors without
 * credentials, `cleanWire`, the failure shape). Used only while `engineClient.ts` does not export `call`.
 */
export async function postTurn(body: ChatBody, { signal }: { signal?: AbortSignal } = {}): Promise<EngineResult<Accepted>> {
  if (!ENGINE_URL) return { ok: false, status: 0, code: "not_configured", message: "" };
  const abort = new AbortController();
  let expired = false;
  const deadline = setTimeout(() => {
    expired = true;
    abort.abort();
  }, 15_000);
  const forward = () => abort.abort();
  if (signal?.aborted) abort.abort();
  else signal?.addEventListener("abort", forward, { once: true });
  const cutOff = (): EngineResult<Accepted> => ({ ok: false, status: 0, code: expired ? "network" : "aborted", message: "" });
  try {
    let res: Response;
    try {
      res = await fetch(`${ENGINE_URL}/api/public/chat`, {
        method: "POST", mode: "cors", credentials: "omit", cache: "no-store", signal: abort.signal,
        headers: { "X-Phiuto-Request": "1", "Content-Type": "application/json" }, body: JSON.stringify(body),
      });
    } catch {
      return abort.signal.aborted ? cutOff() : { ok: false, status: 0, code: "network", message: "" };
    }
    let json: unknown = null;
    try {
      json = cleanWire(await res.json());
    } catch {
      if (abort.signal.aborted) return cutOff();
    }
    const rec = typeof json === "object" && json !== null ? (json as Record<string, unknown>) : {};
    if (!res.ok) {
      const retryAfter = parseRetryAfter(res.headers.get("Retry-After"));
      return {
        ok: false, status: res.status, code: typeof rec.code === "string" && rec.code ? rec.code : `http_${res.status}`,
        message: typeof rec.detail === "string" ? rec.detail : "", ...(retryAfter === undefined ? {} : { retryAfter }),
      };
    }
    const data = parseAccepted(json);
    return data === null ? { ok: false, status: res.status, code: "bad_response", message: "" } : { ok: true, data };
  } finally {
    clearTimeout(deadline);
    signal?.removeEventListener("abort", forward);
  }
}
```

- [ ] **Step 6: Checkpoint.** `cd frontend && npm run typecheck && npm run lint`. Expected: green. Report to the founder: the file, which variant (normal or alternative) was used, and that the node tests cannot load this file. Do not stage or commit.

## Task 11: `machine.ts`, the dock's states and transcript

**Files:**
- Create: `frontend/src/app/scout/agent/machine.ts`
- Test: `tools/checks/agent/machine.test.ts`

**Interfaces:** Consumes: `TRANSCRIPT_MAX` from `./flags.ts` (Task 2); `flattenAnswer`, type `TurnFailure` from `./chatWire.ts` (Task 8); `FAILED_PLAN`, `LAUNCHER_ANSWER`, `LAUNCHER_ANSWER_STEPS`, `LAUNCHER_LABEL`, `NO_ANSWER`, `UNREACHABLE`, `sentenceFor`, type `StateName` from `./copy.ts` (Task 6); types `AnswerAst`, `EndStatus`, `Frame`, `IntentFrame` from `./types.ts`. Produces: `type Visibility = "closed" | "open" | "collapsed"`; `type Phase = "empty" | "composing" | "working" | "reconnecting" | "answer" | "guiding" | "acting" | "stopped" | "refused" | "limited" | "failed"`; `type StepRow = { tool: string; label: string; ok: boolean }`; `type Message = { id: string; role: "user" | "assistant"; text: string; answer: AnswerAst | null; scoutTag: string | null }`; `type DockState` (every field `readonly`; fields: `visibility`, `phase`, `draft: string`, `unseen: "none" | "answer" | "answer_steps"`, `actAllowed`, `paused`, `messages: Message[]`, `steps: StepRow[]`, `working`, `answer: AnswerAst | null`, `intent: IntentFrame | null`, `refusal: { code; text } | null`, `limit: { leftToday: number | null; retryAfterS: number | null } | null`, `failure: TurnFailure | null`, `leftToday`, `planRan`, `turn: string | null`, `pending: { id: string; tag: string | null } | null`); `type DockEvent` (`open`, `close`, `draft {text}`, `clear`, `send {id, text, scoutTag}`, `accepted {turn, leftToday}`, `frame {frame}`, `end {status}`, `stale`, `reconnected`, `give_up`, `post_failed {failure}`, `stop`, `show_me`, `do_it`, `autostart`, `handover`, `pause`, `resume`, `plan_done`, `plan_failed {ran}`, `limit_over`, `set_act_allowed {on}`); `INITIAL_STATE: DockState`; `reduce(s: DockState, e: DockEvent): DockState`; `effectiveMode(s): "guide" | "act" | null`; `displayState(s): StateName`; `launcherLabel(s): string`; `type EscContext = { modalOpen: boolean; navOpen: boolean; defaultPrevented: boolean }`; `escapeAction(s, ctx): "ignore" | "stop" | "close"`.

Design (spec section 9 table, split in two): `visibility` and `phase` are separate, so Close while only Working leaves the turn running (the launcher then reads "Phiuto has an answer"), an `intent` that arrives while the dock is closed never starts, and Close during Guiding or Acting collapses to the step bar. A failure before or during a turn (`post_failed`, `give_up`, `end failed`) puts the message back in the composer ("Your message is kept") while the composer is free; if the visitor has already typed a new draft, the sent message stays in the transcript instead, so "kept" is always true and no sent text is ever dropped; a refusal, limit or stop leaves it in the transcript. Each reply message carries the turn's `scoutTag`, so `buildHistory` drops both halves of a scout turn together. The transcript keeps its last `TRANSCRIPT_MAX` (200) messages. `reduce` is a table with one handler per event (`HANDLERS`: adding a `DockEvent` without an entry is a type error; an event a newer build sends changes nothing), so no function passes 20 decision points. `escapeAction` ignores a closed dock: Esc belongs to the page then. Not here (F19 = no): AwaitingApproval, Confirm events, the Esc "deny" branch (SQ7). An event that does not apply returns the same object.

- [ ] **Step 1: Create the stub.** Create `frontend/src/app/scout/agent/machine.ts` with exactly:

```ts
// STUB (Task 11 Step 1): the runtime names of the Interfaces block; Step 4 overwrites this whole file.
export const INITIAL_STATE: unknown = {};
export function reduce(_s: unknown, _e: unknown): never {
  throw new Error("not implemented");
}
export function effectiveMode(_s: unknown): never {
  throw new Error("not implemented");
}
export function displayState(_s: unknown): never {
  throw new Error("not implemented");
}
export function launcherLabel(_s: unknown): never {
  throw new Error("not implemented");
}
export function escapeAction(_s: unknown, _ctx: unknown): never {
  throw new Error("not implemented");
}
```

- [ ] **Step 2: Write the failing test.** Create `tools/checks/agent/machine.test.ts` with exactly:

```ts
// The dock's states (frontend part, section 9) as a pure reducer: one test per row of the table, plus
// the transcript and the history rule (S19 end to end), Close, Stop, the "may act" switch, Esc order
// and stale frames. AwaitingApproval is NOT here (F19 = no); the last test pins that.
// Mutation record:
//   seen red 2026-10-06: Close during Guiding or Acting sets Closed instead of collapsing to the step bar
//   seen red 2026-10-06: a frame that arrives after Stop is no longer ignored
//   seen red 2026-10-06: an act intent starts although "Phiuto may act on this page" is off
//   seen red 2026-10-06: the assistant's reply is stored without the turn's scoutTag
//   seen red 2026-10-07: unsend restores the sent text even when the composer holds a new draft (a failure drops the visitor's text)
//   seen red 2026-10-07: the closed-dock guard removed from escapeAction (Esc stops a turn working behind a closed dock)
//   seen red 2026-10-07: append() without its slice (the transcript grows without bound)
import test from "node:test";
import assert from "node:assert/strict";
import { INITIAL_STATE, displayState, effectiveMode, escapeAction, launcherLabel, reduce } from "../../../frontend/src/app/scout/agent/machine.ts";
import type { DockEvent, DockState } from "../../../frontend/src/app/scout/agent/machine.ts";
import { buildHistory } from "../../../frontend/src/app/scout/agent/chatWire.ts";
import type { TurnFailure } from "../../../frontend/src/app/scout/agent/chatWire.ts";
import { ANNOUNCEMENTS, STATE_NAMES } from "../../../frontend/src/app/scout/agent/copy.ts";
import type { AnswerFrame, Frame, IntentFrame } from "../../../frontend/src/app/scout/agent/types.ts";

const run = (events: DockEvent[], from: DockState = INITIAL_STATE): DockState => events.reduce(reduce, from);
const frame = (f: Frame): DockEvent => ({ type: "frame", frame: f });
const answer: AnswerFrame = {
  kind: "answer", seq: 3, suggestions: [], sources: [], notices: [], lang: "en",
  blocks: [{ text: "x", claims: [{ text: "Fit is high.", status: "inferred", source_ids: [] }, { text: "Gone.", status: "unknown", source_ids: [] }] }],
};
const intent = (mode: "guide" | "act"): IntentFrame => ({
  kind: "intent", seq: 4, mode, steps: [{ action_id: "leads.filter.reset", args: {}, tier: "T1", confirm: null }],
});
const A = "a".repeat(32);
const send = (text = "hello", id = "u1", scoutTag: string | null = null): DockEvent => ({ type: "send", id, text, scoutTag });
const ready = (): DockState => run([{ type: "open" }]);
const working = (): DockState => run([send()], ready());
const answered = (mode: "guide" | "act" | null = null): DockState =>
  run([frame(answer), ...(mode ? [frame(intent(mode))] : []), { type: "end", status: "done" }], working());
const name = (s: DockState) => displayState(s);
const failure = (kind: TurnFailure["kind"], retryAfterS: number | null = null): TurnFailure => ({ kind, code: "c", text: "sentence", retryAfterS });

test("Closed to Open-Empty to Composing and back", () => {
  assert.equal(name(INITIAL_STATE), "closed");
  assert.equal(name(ready()), "empty");
  const typing = run([{ type: "draft", text: "hi" }], ready());
  assert.deepEqual([name(typing), typing.draft], ["composing", "hi"]);
  assert.equal(name(run([{ type: "draft", text: "" }], typing)), "empty");
});

test("Send adds the user message with its tag and is single-flight; a closed dock or an empty text cannot send", () => {
  const w = run([send("hello", "u1", A)], ready());
  assert.deepEqual([name(w), w.messages.length, w.messages[0]?.scoutTag, w.draft], ["working", 1, A, ""]);
  assert.equal(reduce(w, send("again", "u2")), w);
  assert.equal(reduce(INITIAL_STATE, send()), INITIAL_STATE);
  const open = ready();
  assert.equal(reduce(open, send("   ")), open, "an empty text cannot send");
});

test("Working fills the work log with real events only, keeps at most 40 rows, and records the handle and the count", () => {
  let s = run([{ type: "accepted", turn: "t".repeat(32), leftToday: 6 }, frame({ kind: "status", seq: 1, phase: "checking" }), frame({ kind: "step", seq: 2, tool: "market_size", label: "Checking official statistics", ok: true })], working());
  assert.deepEqual([s.working, s.leftToday, s.turn?.length], ["checking", 6, 32]);
  assert.deepEqual(s.steps, [{ tool: "market_size", label: "Checking official statistics", ok: true }]);
  for (let i = 0; i < 60; i++) s = reduce(s, frame({ kind: "step", seq: 10 + i, tool: "t", label: "l", ok: true }));
  assert.equal(s.steps.length, 40);
});

test("Working to Answer: the reply is the claim text, tagged with the turn's link; unknown claims are not in it", () => {
  const s = run([send("hello", "u1", A), frame(answer), { type: "end", status: "done" }], ready());
  assert.equal(name(s), "answer");
  assert.deepEqual(s.messages.map((m) => [m.role, m.text, m.scoutTag]), [["user", "hello", A], ["assistant", "Fit is high.", A]]);
});

test("S19 end to end: a turn sent with the chip on is left out of the next request once the chip is off or the link changes", () => {
  const s = run([send("about A", "u1", A), frame(answer), { type: "end", status: "done" }, send("front question", "u2", null)], ready());
  assert.equal(buildHistory(s.messages, null).length, 1, "chip off: only the untagged question");
  assert.equal(buildHistory(s.messages, "b".repeat(32)).length, 1, "another scout: the same");
  assert.equal(buildHistory(s.messages, A).length, 3, "the same link: all three");
});

test("Working to Refused, Limited, Stopped and Failed on the matching end", () => {
  const refusal: Frame = { kind: "refusal", seq: 2, code: "chat_off_topic", detail: "That is outside what I can help with here." };
  const refused = run([frame(refusal), { type: "end", status: "refused" }], working());
  assert.deepEqual([name(refused), refused.refusal?.text, refused.messages.at(-1)?.role], ["refused", "That is outside what I can help with here.", "assistant"]);
  const limited = run([frame({ kind: "limit", seq: 2, left_today: 0, retry_after_s: 60 }), { type: "end", status: "limit" }], working());
  assert.deepEqual([name(limited), limited.limit?.retryAfterS, limited.leftToday], ["limited", 60, 0]);
  assert.equal(name(run([{ type: "end", status: "stopped" }], working())), "stopped");
  const f = run([{ type: "end", status: "failed" }], working());
  assert.deepEqual([name(f), f.draft, f.messages.length], ["failed", "hello", 0]);
  assert.equal(name(run([{ type: "end", status: "done" }], working())), "failed", "done with no answer is a failure the dock can retry");
});

test("a failed POST puts the message back in the composer: not connected and unreachable are Failed, 429 Limited, a refusal Refused, aborted changes nothing", () => {
  const f = (kind: TurnFailure["kind"], retryAfterS: number | null = null) => run([{ type: "post_failed", failure: failure(kind, retryAfterS) }], working());
  for (const kind of ["not_connected", "unreachable", "scout_gone", "failed"] as const) assert.equal(name(f(kind)), "failed", kind);
  assert.deepEqual([f("not_connected").messages.length, f("not_connected").draft], [0, "hello"]);
  assert.equal(f("limited", 120).limit?.retryAfterS, 120);
  assert.equal(name(f("refused")), "refused");
  assert.equal(name(f("aborted")), "working");
  assert.equal(name(run([{ type: "give_up" }], working())), "failed");
});

test("Reconnecting is entered by stale from Working, a frame or reconnected brings it back, and Stop works from it", () => {
  const r = run([{ type: "stale" }], working());
  assert.equal(name(r), "reconnecting");
  assert.equal(name(run([{ type: "reconnected" }], r)), "working");
  assert.equal(name(run([frame({ kind: "status", seq: 1, phase: "writing" })], r)), "working");
  assert.equal(name(run([{ type: "stop" }], r)), "stopped");
  assert.equal(name(run([{ type: "give_up" }], r)), "failed");
});

test("Answer to Composing, to Guiding (Show me) and to Acting (an act intent, or Do it for me on a guide intent)", () => {
  assert.equal(name(run([{ type: "draft", text: "next" }], answered())), "composing");
  assert.equal(name(run([{ type: "show_me" }], answered("guide"))), "guiding");
  assert.equal(name(run([{ type: "autostart" }], answered("act"))), "acting");
  assert.equal(name(run([{ type: "autostart" }], answered("guide"))), "answer", "only an act intent starts by itself");
  assert.equal(name(run([{ type: "do_it" }], answered("guide"))), "acting");
  assert.equal(name(run([{ type: "show_me" }], answered())), "answer", "no intent, nothing to show");
});

test("Guiding to Answer or Stopped; Acting to Answer, Stopped, Failed and Guiding (hand over)", () => {
  const guiding = run([{ type: "show_me" }], answered("guide"));
  const acting = run([{ type: "do_it" }], answered("guide"));
  assert.equal(name(run([{ type: "plan_done" }], guiding)), "answer");
  assert.equal(name(run([{ type: "stop" }], guiding)), "stopped");
  assert.equal(name(run([{ type: "plan_done" }], acting)), "answer");
  assert.equal(name(run([{ type: "stop" }], acting)), "stopped");
  const failed = run([{ type: "plan_failed", ran: 2 }], acting);
  assert.deepEqual([name(failed), failed.planRan], ["failed", 2]);
  assert.equal(name(run([{ type: "handover" }], acting)), "guiding");
  assert.equal(run([{ type: "pause" }], acting).paused, true);
  assert.equal(run([{ type: "pause" }, { type: "resume" }], acting).paused, false);
});

test("Stopped and Failed lead back to Composing, Failed sends again, Limited waits for its countdown, clear starts over", () => {
  const stopped = run([{ type: "stop" }], working());
  assert.equal(name(run([{ type: "draft", text: "x" }], stopped)), "composing");
  const failed = run([{ type: "end", status: "failed" }], working());
  assert.equal(name(run([send("hello", "u3")], failed)), "working");
  const limited = run([{ type: "end", status: "limit" }], working());
  assert.equal(reduce(limited, send("x", "u4")), limited);
  assert.equal(name(run([{ type: "limit_over" }], limited)), "empty");
  assert.equal(name(run([{ type: "draft", text: "typed" }, { type: "limit_over" }], limited)), "composing");
  const cleared = run([{ type: "clear" }], answered());
  assert.deepEqual([name(cleared), cleared.messages.length, cleared.visibility], ["empty", 0, "open"]);
  assert.equal(reduce(working(), { type: "clear" }).phase, "working", "a turn in flight cannot be cleared");
});

test("Close while only Working does not stop the turn, and the launcher says when it has an answer", () => {
  const closed = run([{ type: "close" }], working());
  assert.deepEqual([closed.visibility, closed.phase], ["closed", "working"]);
  assert.equal(launcherLabel(closed), "Ask Phiuto");
  const done = run([frame(answer), { type: "end", status: "done" }], closed);
  assert.equal(launcherLabel(done), "Phiuto has an answer");
  const withSteps = run([frame(answer), frame(intent("act")), { type: "end", status: "done" }], closed);
  assert.equal(launcherLabel(withSteps), "Phiuto has an answer and steps");
  assert.equal(run([{ type: "autostart" }], withSteps).phase, "answer", "an intent that arrives while closed never starts");
  const reopened = run([{ type: "open" }], withSteps);
  assert.deepEqual([reopened.unseen, launcherLabel(reopened)], ["none", "Ask Phiuto"]);
  assert.equal(name(run([{ type: "autostart" }], reopened)), "acting");
});

test("Close while Guiding or Acting collapses to the step bar; Stop or a finished plan reopens it", () => {
  for (const event of [{ type: "show_me" }, { type: "do_it" }] as DockEvent[]) {
    const collapsed = run([event, { type: "close" }], answered("guide"));
    assert.equal(collapsed.visibility, "collapsed");
    assert.equal(name(collapsed), collapsed.phase);
    assert.equal(run([{ type: "stop" }], collapsed).visibility, "open");
    assert.equal(run([{ type: "plan_done" }], collapsed).visibility, "open");
  }
  assert.equal(run([{ type: "close" }], answered()).visibility, "closed", "an Answer closes");
});

test("a frame or end that arrives after Stop changes nothing", () => {
  const stopped = run([{ type: "stop" }], working());
  assert.equal(reduce(stopped, frame(answer)), stopped);
  assert.equal(reduce(stopped, { type: "end", status: "done" }), stopped);
  assert.equal(reduce(stopped, { type: "give_up" }), stopped);
});

test("the may-act switch: off demotes an act intent to guide, blocks Do it for me, and demotes a running plan", () => {
  const off = run([{ type: "set_act_allowed", on: false }], answered("act"));
  assert.equal(effectiveMode(off), "guide");
  assert.equal(name(run([{ type: "autostart" }], off)), "answer");
  assert.equal(name(run([{ type: "do_it" }], off)), "answer");
  assert.equal(effectiveMode(answered("act")), "act");
  assert.equal(effectiveMode(answered()), null);
  const acting = run([{ type: "autostart" }], answered("act"));
  assert.equal(name(run([{ type: "set_act_allowed", on: false }], acting)), "guiding");
});

test("Esc, in order: a modal or the nav sheet or a handled event owns it, else stop what runs, else close", () => {
  const ctx = { modalOpen: false, navOpen: false, defaultPrevented: false };
  assert.equal(escapeAction(working(), { ...ctx, modalOpen: true }), "ignore");
  assert.equal(escapeAction(working(), { ...ctx, navOpen: true }), "ignore");
  assert.equal(escapeAction(working(), { ...ctx, defaultPrevented: true }), "ignore");
  assert.equal(escapeAction(working(), ctx), "stop");
  assert.equal(escapeAction(run([{ type: "stale" }], working()), ctx), "stop");
  assert.equal(escapeAction(run([{ type: "do_it" }], answered("guide")), ctx), "stop");
  assert.equal(escapeAction(answered(), ctx), "close");
  assert.equal(escapeAction(INITIAL_STATE, ctx), "ignore");
});

test("every state has a visible name and an announcement; there is no approval state in FE0", () => {
  assert.deepEqual(Object.keys(STATE_NAMES).sort(), Object.keys(ANNOUNCEMENTS).sort());
  assert.equal(Object.keys(STATE_NAMES).some((k) => /approv|await|confirm/i.test(k)), false);
  const s = ready();
  const unknown: { type: string } = { type: "approval_needed" }; // an event only a newer build sends
  assert.equal(reduce(s, unknown as DockEvent), s);
  assert.equal(reduce(s, { type: "stop" }), s);
});

test("Esc does nothing to a turn that works behind a closed dock", () => {
  const closed = run([{ type: "close" }], working());
  assert.equal(closed.phase, "working");
  assert.equal(escapeAction(closed, { modalOpen: false, navOpen: false, defaultPrevented: false }), "ignore");
});

test("a failure never drops the sent text: with a new draft in the composer the sent message stays in the transcript", () => {
  const typed = run([{ type: "draft", text: "next question" }], working());
  for (const event of [{ type: "give_up" }, { type: "end", status: "failed" }, { type: "post_failed", failure: failure("unreachable") }] as DockEvent[]) {
    const s = run([event], typed);
    assert.equal(s.draft, "next question", `${event.type}: the new draft is kept`);
    assert.deepEqual(s.messages.map((m) => m.text), ["hello"], `${event.type}: the sent message is still on screen`);
  }
});

test("the transcript keeps its last 200 messages, and the history rule still sees the newest", () => {
  let s = ready();
  for (let i = 0; i < 150; i++) s = run([send(`q${i}`, `u${i}`), frame(answer), { type: "end", status: "done" }], s);
  assert.equal(s.messages.length, 200, "150 turns are 300 messages, cut to 200");
  assert.equal(s.messages[0]?.text, "q50", "the oldest 100 are gone: the first kept message is the question of turn 50");
  assert.equal(s.messages.at(-2)?.text, "q149");
  assert.equal(buildHistory(s.messages, null).length, 8);
});
```

- [ ] **Step 3: Run and expect the failure.** `node --test tools/checks/agent/machine.test.ts`. Expected: `# fail 20` (every test calls the stub: `Error: not implemented`); no import error.
- [ ] **Step 4: Overwrite the stub with the reducer.** Overwrite `frontend/src/app/scout/agent/machine.ts` with exactly:

```ts
/**
 * The dock's states as a pure reducer (frontend part, section 9), with the in-memory transcript the
 * history rule needs (section 12). The spec's table is split in two so each half stays simple:
 * `visibility` (closed, open, collapsed to the step bar) and `phase` (what the conversation is
 * doing). Closed is a visibility, because Close while a turn is only Working does not stop it, and
 * an `intent` that arrives while the dock is closed waits. `displayState` gives back the table's
 * one name for the pair. Reconnecting is a phase entered from Working by `stale`.
 *
 * NOT here, on purpose (F19 = no, the default): AwaitingApproval, the Confirm events and the Esc
 * "deny" branch. If the founder answers yes, FE4 adds a phase "awaiting", the events
 * `approval_needed`, `approve`, `deny` and `self_do`, and one branch in `escapeAction`; nothing
 * below has to change except one entry in `HANDLERS`, which TypeScript demands for every event.
 * `machine.test.ts` pins that no such phase exists in FE0.
 *
 * The reducer never reads the clock, the DOM or the network: the dock and the runtime send events.
 * An event that does not apply in the current phase returns the same object (React bails out).
 * Nothing here is stored anywhere: the transcript is state in the open page (its last
 * `TRANSCRIPT_MAX` messages) and is gone on reload. One handler per event keeps every function small.
 */
import type { AnswerAst, EndStatus, Frame, IntentFrame } from "./types.ts";
import type { TurnFailure } from "./chatWire.ts";
import { flattenAnswer } from "./chatWire.ts";
import { FAILED_PLAN, LAUNCHER_ANSWER, LAUNCHER_ANSWER_STEPS, LAUNCHER_LABEL, NO_ANSWER, UNREACHABLE, sentenceFor } from "./copy.ts";
import type { StateName } from "./copy.ts";
import { TRANSCRIPT_MAX } from "./flags.ts";

export type Visibility = "closed" | "open" | "collapsed";
export type Phase =
  | "empty" | "composing" | "working" | "reconnecting" | "answer" | "guiding" | "acting"
  | "stopped" | "refused" | "limited" | "failed";
export type StepRow = { readonly tool: string; readonly label: string; readonly ok: boolean };
/** `scoutTag` is the share link sent with the turn that produced the message; it never goes on the wire. */
export type Message = {
  readonly id: string; readonly role: "user" | "assistant"; readonly text: string; readonly answer: AnswerAst | null; readonly scoutTag: string | null;
};

export type DockState = {
  readonly visibility: Visibility;
  readonly phase: Phase;
  /** The composer's text. */
  readonly draft: string;
  /** Something finished while the dock was closed: the launcher says so. */
  readonly unseen: "none" | "answer" | "answer_steps";
  /** "Phiuto may act on this page": while false an `act` intent runs as `guide`. */
  readonly actAllowed: boolean;
  readonly paused: boolean;
  readonly messages: Message[];
  readonly steps: StepRow[];
  readonly working: "checking" | "working" | "writing" | null;
  readonly answer: AnswerAst | null;
  readonly intent: IntentFrame | null;
  readonly refusal: { code: string; text: string } | null;
  readonly limit: { leftToday: number | null; retryAfterS: number | null } | null;
  readonly failure: TurnFailure | null;
  readonly leftToday: number | null;
  readonly planRan: number;
  readonly turn: string | null;
  /** The user message of the turn in flight. */
  readonly pending: { id: string; tag: string | null } | null;
};

export type DockEvent =
  | { type: "open" } | { type: "close" } | { type: "draft"; text: string } | { type: "clear" }
  | { type: "send"; id: string; text: string; scoutTag: string | null }
  | { type: "accepted"; turn: string; leftToday: number | null }
  | { type: "frame"; frame: Frame }
  | { type: "end"; status: EndStatus }
  | { type: "stale" } | { type: "reconnected" } | { type: "give_up" }
  | { type: "post_failed"; failure: TurnFailure }
  | { type: "stop" }
  | { type: "show_me" } | { type: "do_it" } | { type: "autostart" } | { type: "handover" }
  | { type: "pause" } | { type: "resume" }
  | { type: "plan_done" } | { type: "plan_failed"; ran: number }
  | { type: "limit_over" }
  | { type: "set_act_allowed"; on: boolean };

const STEP_ROWS_MAX = 40;

export const INITIAL_STATE: DockState = {
  visibility: "closed", phase: "empty", draft: "", unseen: "none", actAllowed: true, paused: false, messages: [], steps: [],
  working: null, answer: null, intent: null, refusal: null, limit: null, failure: null, leftToday: null, planRan: 0,
  turn: null, pending: null,
};

const SENDABLE: readonly Phase[] = ["empty", "composing", "answer", "stopped", "refused", "failed"];
const LIVE: readonly Phase[] = ["working", "reconnecting"];
const RUNNING: readonly Phase[] = ["working", "reconnecting", "guiding", "acting"];
const CLEARABLE: readonly Phase[] = ["answer", "stopped", "refused", "failed"];
const PLAN: readonly Phase[] = ["guiding", "acting"];

/**
 * The compile-time exhaustiveness check of the program's closed unions: a union member without a
 * case lands here as a type error. At run time it returns `fallback`, so an unknown value (an event
 * or frame from a newer build) changes nothing instead of throwing.
 */
function assertNever<T>(_value: never, fallback: T): T {
  return fallback;
}

/** A phase change that also leaves the collapsed step bar for the open dock. */
const to = (s: DockState, phase: Phase, extra: Partial<DockState> = {}): DockState => ({
  ...s, ...extra, phase, paused: false, visibility: s.visibility === "collapsed" ? "open" : s.visibility,
});
const settle = (s: DockState): Phase => (s.draft === "" ? "empty" : "composing");
/** The transcript keeps its last `TRANSCRIPT_MAX` messages; the history rule reads only the last 8. */
const append = (messages: Message[], message: Message): Message[] => [...messages, message].slice(-TRANSCRIPT_MAX);

/** The turn never started or never finished: the message goes back to the composer, "your message is kept". */
function unsend(s: DockState): Pick<DockState, "messages" | "draft" | "pending"> {
  const mine = s.pending === null ? undefined : s.messages.find((m) => m.id === s.pending?.id);
  // back to the composer only when the composer is free; else it stays in the transcript, so "kept" is true
  const restore = mine !== undefined && s.draft === "";
  return {
    messages: restore ? s.messages.filter((m) => m !== mine) : s.messages,
    draft: restore ? mine.text : s.draft,
    pending: null,
  };
}
const failed = (s: DockState, failure: TurnFailure): DockState => to(s, "failed", { ...unsend(s), failure });

/** The assistant's message for a finished turn: the answer as plain claim text, or the refusal sentence. */
function reply(s: DockState, text: string, answer: AnswerAst | null): Message[] {
  if (text.trim() === "") return s.messages;
  return append(s.messages, { id: `${s.pending?.id ?? "x"}:a`, role: "assistant", text, answer, scoutTag: s.pending?.tag ?? null });
}

function onFrame(s: DockState, frame: Frame): DockState {
  if (!LIVE.includes(s.phase)) return s;
  const live: DockState = s.phase === "reconnecting" ? { ...s, phase: "working" } : s;
  switch (frame.kind) {
    case "status":
      return { ...live, working: frame.phase };
    case "step":
      return { ...live, steps: [...live.steps, { tool: frame.tool, label: frame.label, ok: frame.ok }].slice(-STEP_ROWS_MAX) };
    case "answer":
      return { ...live, answer: frame };
    case "intent":
      return live.intent === null ? { ...live, intent: frame } : live;
    case "refusal":
      return { ...live, refusal: { code: frame.code, text: frame.detail !== "" ? frame.detail : sentenceFor(frame.code, "") } };
    case "limit":
      return { ...live, limit: { leftToday: frame.left_today, retryAfterS: frame.retry_after_s }, leftToday: frame.left_today ?? live.leftToday };
    default:
      return assertNever(frame, live);
  }
}

function onDone(s: DockState): DockState {
  if (s.answer === null) return failed(s, { kind: "failed", code: "no_answer", text: NO_ANSWER, retryAfterS: null });
  const unseen = s.visibility !== "closed" ? "none" : s.intent !== null && s.intent.steps.length > 0 ? "answer_steps" : "answer";
  return to(s, "answer", { unseen, pending: null, messages: reply(s, flattenAnswer(s.answer), s.answer) });
}

function onEnd(s: DockState, status: EndStatus): DockState {
  if (!LIVE.includes(s.phase)) return s;
  switch (status) {
    case "done":
      return onDone(s);
    case "refused": {
      const refusal = s.refusal ?? { code: "unknown", text: sentenceFor("unknown", "") };
      return to(s, "refused", { refusal, pending: null, messages: reply(s, refusal.text, null) });
    }
    case "limit":
      return to(s, "limited", {
        limit: s.limit ?? { leftToday: null, retryAfterS: null }, pending: null,
        messages: s.answer === null ? s.messages : reply(s, flattenAnswer(s.answer), s.answer),
      });
    case "stopped":
      return to(s, "stopped", { intent: null, pending: null });
    case "failed":
      return failed(s, { kind: "failed", code: s.refusal?.code ?? "chat_failed", text: s.refusal?.text ?? NO_ANSWER, retryAfterS: null });
    default:
      return assertNever(status, s);
  }
}

// ── one handler per event ────────────────────────────────────────────────────

function onDraft(s: DockState, e: { text: string }): DockState {
  if (s.phase === "empty" && e.text !== "") return { ...s, draft: e.text, phase: "composing" };
  if (s.phase === "composing" && e.text === "") return { ...s, draft: "", phase: "empty" };
  if (e.text !== "" && CLEARABLE.includes(s.phase)) return { ...s, draft: e.text, phase: "composing" };
  return e.text === s.draft ? s : { ...s, draft: e.text };
}

function onSend(s: DockState, e: { id: string; text: string; scoutTag: string | null }): DockState {
  if (s.visibility !== "open" || !SENDABLE.includes(s.phase) || e.text.trim() === "") return s;
  return {
    ...s, phase: "working", draft: "", paused: false, steps: [], working: null, answer: null, intent: null, refusal: null,
    limit: null, failure: null, planRan: 0, turn: null, pending: { id: e.id, tag: e.scoutTag },
    messages: append(s.messages, { id: e.id, role: "user", text: e.text, answer: null, scoutTag: e.scoutTag }),
  };
}

function onPostFailed(s: DockState, e: { failure: TurnFailure }): DockState {
  const f = e.failure;
  if (s.phase !== "working" || f.kind === "aborted") return s;
  // `failure` rides along so the dock can show the server's own sentence (`f.text`); a limit FRAME has none
  if (f.kind === "limited") return to(s, "limited", { ...unsend(s), failure: f, limit: { leftToday: null, retryAfterS: f.retryAfterS } });
  if (f.kind === "refused") return to(s, "refused", { ...unsend(s), refusal: { code: f.code, text: f.text } });
  return failed(s, f);
}

const canPlan = (s: DockState): boolean => s.visibility !== "closed" && s.intent !== null && (s.phase === "answer" || s.phase === "composing");

function onSetActAllowed(s: DockState, e: { on: boolean }): DockState {
  if (s.actAllowed === e.on) return s;
  return s.phase === "acting" && !e.on ? { ...s, actAllowed: false, phase: "guiding", paused: false } : { ...s, actAllowed: e.on };
}

type Handlers = { [K in DockEvent["type"]]: (s: DockState, e: Extract<DockEvent, { type: K }>) => DockState };

/** Adding a `DockEvent` without an entry here is a type error. */
const HANDLERS: Handlers = {
  open: (s) => (s.visibility === "open" ? s : { ...s, visibility: "open", unseen: "none" }),
  close: (s) => (s.visibility === "closed" ? s : { ...s, visibility: PLAN.includes(s.phase) ? "collapsed" : "closed" }),
  draft: onDraft,
  clear: (s) => (RUNNING.includes(s.phase) ? s : { ...INITIAL_STATE, visibility: s.visibility, actAllowed: s.actAllowed, leftToday: s.leftToday }),
  send: onSend,
  accepted: (s, e) => (s.phase === "working" ? { ...s, turn: e.turn, leftToday: e.leftToday ?? s.leftToday } : s),
  frame: (s, e) => onFrame(s, e.frame),
  end: (s, e) => onEnd(s, e.status),
  stale: (s) => (s.phase === "working" ? { ...s, phase: "reconnecting" } : s),
  reconnected: (s) => (s.phase === "reconnecting" ? { ...s, phase: "working" } : s),
  give_up: (s) => (LIVE.includes(s.phase) ? failed(s, { kind: "unreachable", code: "network", text: UNREACHABLE, retryAfterS: null }) : s),
  post_failed: onPostFailed,
  stop: (s) => (RUNNING.includes(s.phase) ? to(s, "stopped", { intent: null, pending: null }) : s),
  show_me: (s) => (canPlan(s) ? to(s, "guiding") : s),
  do_it: (s) => (s.actAllowed && canPlan(s) ? to(s, "acting") : s),
  autostart: (s) => (s.phase === "answer" && s.visibility !== "closed" && s.actAllowed && s.intent?.mode === "act" ? to(s, "acting") : s),
  handover: (s) => (s.phase === "acting" ? { ...s, phase: "guiding", paused: false } : s),
  pause: (s) => (PLAN.includes(s.phase) && !s.paused ? { ...s, paused: true } : s),
  resume: (s) => (PLAN.includes(s.phase) && s.paused ? { ...s, paused: false } : s),
  plan_done: (s) => (PLAN.includes(s.phase) ? to(s, "answer", { unseen: "none" }) : s),
  plan_failed: (s, e) =>
    PLAN.includes(s.phase) ? to(s, "failed", { planRan: e.ran, failure: { kind: "failed", code: "plan_failed", text: FAILED_PLAN, retryAfterS: null } }) : s,
  limit_over: (s) => (s.phase === "limited" ? { ...s, phase: settle(s), limit: null } : s),
  set_act_allowed: onSetActAllowed,
};

export function reduce(s: DockState, e: DockEvent): DockState {
  // an event this build does not know (the F19 approval events, if they ever land) changes nothing
  if (!Object.hasOwn(HANDLERS, e.type)) return s;
  // the table is keyed by `e.type`, so the handler found takes exactly this event; TypeScript cannot correlate the two
  const handle = HANDLERS[e.type] as (state: DockState, event: DockEvent) => DockState;
  return handle(s, e);
}

// ── what the dock reads ──────────────────────────────────────────────────────

/** "act" only while the switch is on: otherwise an `act` intent is a `guide` intent. null without an intent. */
export function effectiveMode(s: DockState): "guide" | "act" | null {
  return s.intent === null ? null : s.intent.mode === "act" && s.actAllowed ? "act" : "guide";
}

/** The table's one name for the (visibility, phase) pair. Closed wins while the dock is shut. */
export function displayState(s: DockState): StateName {
  return s.visibility === "closed" ? "closed" : s.phase;
}

export function launcherLabel(s: DockState): string {
  if (s.visibility !== "closed" || s.unseen === "none") return LAUNCHER_LABEL;
  return s.unseen === "answer_steps" ? LAUNCHER_ANSWER_STEPS : LAUNCHER_ANSWER;
}

export type EscContext = { modalOpen: boolean; navOpen: boolean; defaultPrevented: boolean };

/**
 * Esc, in the spec's order: a modal (or the phone nav sheet, or an already-handled event) owns it;
 * else a running turn or plan is stopped; else the open dock closes. Esc is never a takeover pause.
 */
export function escapeAction(s: DockState, ctx: EscContext): "ignore" | "stop" | "close" {
  if (ctx.modalOpen || ctx.navOpen || ctx.defaultPrevented) return "ignore";
  // with the dock shut, nothing of it is on screen and Esc belongs to the page: it must not stop a turn working behind it
  if (s.visibility === "closed") return "ignore";
  return RUNNING.includes(s.phase) ? "stop" : "close";
}
```

- [ ] **Step 5: Run and expect pass.** `node --test tools/checks/agent/machine.test.ts`. Expected: `# pass 20`, `# fail 0`.
- [ ] **Step 6: Mutation: Close during a plan closes the dock (S11).** Edit `frontend/src/app/scout/agent/machine.ts`: replace `visibility: PLAN.includes(s.phase) ? "collapsed" : "closed"` with `visibility: "closed"`. Run `node --test tools/checks/agent/machine.test.ts`. Expected: RED (`Close while Guiding or Acting collapses to the step bar`). Restore with the inverse Edit; re-run green.
- [ ] **Step 7: Mutation: a late frame is no longer ignored (S11).** Edit the same file: replace

```text
  if (!LIVE.includes(s.phase)) return s;
  const live
```

with

```text
  const live
```

Run the test. Expected: RED (`a frame or end that arrives after Stop changes nothing`). Restore; re-run green.
- [ ] **Step 8: Mutation: an act intent ignores the switch (F4).** Edit the same file: replace `s.phase === "answer" && s.visibility !== "closed" && s.actAllowed && s.intent?.mode === "act"` with `s.phase === "answer" && s.visibility !== "closed" && s.intent?.mode === "act"`. Run the test. Expected: RED (`the may-act switch`). Restore; re-run green.
- [ ] **Step 9: Mutation: the reply loses its tag (S19).** Edit the same file: replace `role: "assistant", text, answer, scoutTag: s.pending?.tag ?? null }` with `role: "assistant", text, answer, scoutTag: null }`. Run the test. Expected: RED (`Working to Answer: the reply is ... tagged` and `S19 end to end`). Restore; re-run green.
- [ ] **Step 10: Mutation: a failure drops the sent text.** Edit the same file: replace `  const restore = mine !== undefined && s.draft === "";` with `  const restore = mine !== undefined;`. Run the test. Expected: RED (`a failure never drops the sent text`). Restore; re-run green.
- [ ] **Step 11: Mutation: Esc stops a turn behind a closed dock.** Edit the same file: delete the line `  if (s.visibility === "closed") return "ignore";` (replace it with an empty string). Run the test. Expected: RED (`Esc does nothing to a turn that works behind a closed dock`, and `Esc, in order` because a closed idle dock would now answer "close"). Restore; re-run green.
- [ ] **Step 12: Mutation: the transcript grows without bound.** Edit the same file: replace `[...messages, message].slice(-TRANSCRIPT_MAX)` with `[...messages, message]`. Run the test. Expected: RED (`the transcript keeps its last 200 messages`). Restore; re-run green.
- [ ] **Step 13: The random-walk test.** Twenty example tests cannot cover every order of 23 events, and the sent-text defect above was a sequence nobody wrote down. This seeded walk (400 walks of 60 events, every `DockEvent` type) checks rules that hold for ANY sequence, so a new event or transition that breaks one is caught without anyone writing the sequence. Create `tools/checks/agent/machine-walk.test.ts` with exactly:

```ts
// A seeded random walk over every event of the reducer. The structural rules below hold for ANY sequence, so a new
// event or a new transition that breaks one is caught without anyone writing the sequence by hand.
// Mutation record:
//   seen red 2026-10-07: unsend restores the sent text even when the composer holds a new draft (walk 35: "the sent text was dropped")
import test from "node:test";
import assert from "node:assert/strict";
import { INITIAL_STATE, displayState, reduce } from "../../../frontend/src/app/scout/agent/machine.ts";
import type { DockEvent, DockState } from "../../../frontend/src/app/scout/agent/machine.ts";
import { STATE_NAMES } from "../../../frontend/src/app/scout/agent/copy.ts";
import type { TurnFailure } from "../../../frontend/src/app/scout/agent/chatWire.ts";
import type { AnswerFrame, Frame } from "../../../frontend/src/app/scout/agent/types.ts";

function prng(seed: number): () => number {
  let s = seed >>> 0;
  return () => {
    s = (s + 0x6d2b79f5) >>> 0;
    let t = s;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const answer: AnswerFrame = {
  kind: "answer", seq: 3, suggestions: [], sources: [], notices: [], lang: "en",
  blocks: [{ text: "x", claims: [{ text: "Fit is high.", status: "inferred", source_ids: [] }] }],
};
const failure = (kind: TurnFailure["kind"]): TurnFailure => ({ kind, code: "c", text: "sentence", retryAfterS: null });
const PLAN = ["guiding", "acting"];
const LIVE = ["working", "reconnecting"];

/** The rules that must hold after every event; the message names the walk and its last 12 events. */
function check(before: DockState, s: DockState, where: string): void {
  assert.ok(displayState(s) in STATE_NAMES, `${where}: unnamed state`);
  assert.ok(s.visibility !== "collapsed" || PLAN.includes(s.phase), `${where}: collapsed outside a plan`);
  assert.equal(LIVE.includes(s.phase), s.pending !== null, `${where}: a pending message exactly while a turn is live`);
  assert.ok(!PLAN.includes(s.phase) || s.intent !== null, `${where}: a plan phase without an intent`);
  assert.ok(!s.paused || PLAN.includes(s.phase), `${where}: paused outside a plan`);
  assert.ok(s.steps.length <= 40, `${where}: work log unbounded`);
  assert.ok(s.messages.length <= 200, `${where}: transcript unbounded`);
  assert.ok(s.messages.every((m) => m.text.trim() !== ""), `${where}: blank message`);
  // a failure that ends a turn must leave the visitor's text somewhere they can see it: in the composer or in the transcript
  if (before.pending !== null && !LIVE.includes(s.phase) && ["failed", "refused", "limited"].includes(s.phase)) {
    const sent = before.messages.find((m) => m.id === before.pending?.id);
    if (sent !== undefined) assert.ok(s.draft === sent.text || s.messages.some((m) => m.text === sent.text), `${where}: the sent text "${sent.text}" was dropped`);
  }
}

test("random walk: structural rules hold after every event, and no sent text is dropped by a failure", () => {
  const rnd = prng(20261006);
  const pick = <T,>(list: readonly T[]): T => list[Math.floor(rnd() * list.length)] as T;
  let nextId = 0;
  for (let walk = 0; walk < 400; walk++) {
    let s: DockState = INITIAL_STATE;
    const trace: string[] = [];
    for (let step = 0; step < 60; step++) {
      const events: DockEvent[] = [
        { type: "open" }, { type: "close" }, { type: "draft", text: pick(["", "typed"]) }, { type: "clear" },
        { type: "send", id: `m${nextId++}`, text: pick(["hi", "   ", "q"]), scoutTag: pick([null, "a".repeat(32)]) },
        { type: "accepted", turn: "t".repeat(32), leftToday: pick([null, 3]) },
        { type: "frame", frame: { kind: "status", seq: 1, phase: "working" } },
        { type: "frame", frame: { kind: "step", seq: 2, tool: "t", label: "l", ok: true } },
        { type: "frame", frame: answer },
        { type: "frame", frame: { kind: "intent", seq: 4, mode: pick(["guide", "act"] as const), steps: [{ action_id: "a.b", args: {}, tier: "T1", confirm: null }] } as Frame },
        { type: "frame", frame: { kind: "refusal", seq: 5, code: "chat_off_topic", detail: "no" } },
        { type: "frame", frame: { kind: "limit", seq: 6, left_today: 0, retry_after_s: 60 } },
        { type: "end", status: pick(["done", "stopped", "refused", "limit", "failed"] as const) },
        { type: "stale" }, { type: "reconnected" }, { type: "give_up" },
        { type: "post_failed", failure: failure(pick(["not_connected", "scout_gone", "limited", "refused", "unreachable", "aborted", "failed"] as const)) },
        { type: "stop" }, { type: "show_me" }, { type: "do_it" }, { type: "autostart" }, { type: "handover" },
        { type: "pause" }, { type: "resume" }, { type: "plan_done" }, { type: "plan_failed", ran: 1 },
        { type: "limit_over" }, { type: "set_act_allowed", on: pick([true, false]) },
      ];
      const event = pick(events);
      trace.push(event.type);
      const before = s;
      s = reduce(s, event);
      check(before, s, `walk ${walk}: ${trace.slice(-12).join(",")}`);
    }
  }
});
```

Run `node --test tools/checks/agent/machine-walk.test.ts`. Expected: `# pass 1`, `# fail 0` (about 30 ms). Mutation: edit `machine.ts` as in Step 10 and run only this file: RED, "the sent text ... was dropped"; restore; re-run green.
- [ ] **Step 14: Checkpoint.** `node --test tools/checks/agent/machine.test.ts tools/checks/agent/machine-walk.test.ts && cd frontend && npm run typecheck && npm run lint`. Expected: green. Report to the founder. Do not stage or commit.

## Task 12: `check-engine-door.mjs`, one door to the engine (S13)

**Files:**
- Create: `tools/checks/check-engine-door.mjs`, `tools/checks/agent/tree.ts`
- Test: `tools/checks/agent/engine-door.test.ts`

**Interfaces:** Consumes: the tree layout `frontend/src/app/scout/**`. Produces: `node tools/checks/check-engine-door.mjs [--root <repo>]` (exit 0 clean, 1 findings printed as `file:line  ->  reason`, 2 when `frontend/src/app/scout` is not found); from `tree.ts`: `SC` (the scout path prefix), `tree(files: Record<string, string>): string` (a fixture repo in a temp directory), `run(script: string, root: string): { code: number | null; out: string }` (runs a script of `tools/checks/` with `--root`; THROWS when the script is missing or crashes, because a crash also exits 1, the code every "must fail" case expects), `GOOD` (a tree both check scripts accept). The script checks the door in four ways: `fetch(`, `EventSource`, `XMLHttpRequest`, `WebSocket` and `sendBeacon` only in the two door files; the door's four primitives imported only by `agent/chatClient.ts`; no `://` and no quoted `mailto:`, `tel:`, `sms:`, `javascript:`, `data:` or `vbscript:` under `agent/`. It is a lexical check: an aliased `fetch`, `window["fetch"]` or a dynamic import is not seen (stated in its header).

- [ ] **Step 1: Write the fixture helper.** `tree.ts` is a test helper with no test of its own (the two script tests exercise it). Create `tools/checks/agent/tree.ts` with exactly:

```ts
// Helpers for the check-script tests: a fixture repo in a temp directory, and a run of one script
// against it with --root.
import { spawnSync } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { tempDir } from "./tempdir.ts";

const CHECKS = fileURLToPath(new URL("../", import.meta.url));
export const SC = "frontend/src/app/scout/";

export function tree(files: Record<string, string>): string {
  const root = tempDir("agent-check-");
  for (const [path, text] of Object.entries(files)) {
    mkdirSync(dirname(join(root, path)), { recursive: true });
    writeFileSync(join(root, path), text);
  }
  return root;
}

export function run(script: string, root: string): { code: number | null; out: string } {
  const r = spawnSync(process.execPath, [join(CHECKS, script), "--root", root], { encoding: "utf8" });
  // a script that is missing or throws also exits 1, which is the code a "must fail" case expects: never read a crash as a finding
  if (r.error || r.signal || /\n\s+at .+\)?\s*$/m.test(r.stderr)) throw new Error(`${script} crashed: ${r.error?.message ?? r.signal ?? r.stderr.slice(0, 300)}`);
  return { code: r.status, out: r.stdout + r.stderr };
}

/** A tree both scripts pass: the door files, prose that names fetch( in comments, and a handler-free entry. */
export const GOOD: Record<string, string> = {
  [`${SC}engineClient.ts`]: "export async function call() { return fetch('x'); }\n",
  [`${SC}agent/chatClient.ts`]: "export const open = () => new EventSource('x');\n",
  [`${SC}live.ts`]: "/**\n * says `new EventSource` in prose\n */\nexport const A = 1;\n",
  [`${SC}ScoutEntry.tsx`]: "// fetch( in a whole-line comment\nexport const startRun = () => 1;\n",
};
```

- [ ] **Step 2: Create the stub.** A script that throws, so the test fails on a crash and never on an import. Create `tools/checks/check-engine-door.mjs` with exactly:

```js
// STUB (Task 12 Step 2): Step 5 overwrites this whole file.
throw new Error("not implemented");
```

- [ ] **Step 3: Write the failing test.** Create `tools/checks/agent/engine-door.test.ts` with exactly:

```ts
// check-engine-door.mjs against fixture trees: each rule is seen to fail on a bad tree.
// Mutation record:
//   seen red 2026-10-06: the fetch( rule disabled in check-engine-door.mjs (the Answer.tsx case passes)
//   seen red 2026-10-06: the scheme rule disabled (the agent/x.ts case passes)
//   seen red 2026-10-07: the import rule disabled (a third module that imports `call` passes)
//   seen red 2026-10-07: the link-scheme word rule disabled (an agent/ file with a quoted mailto: passes)
import test from "node:test";
import assert from "node:assert/strict";
import { GOOD, SC, run, tree } from "./tree.ts";

const door = (extra: Record<string, string>) => run("check-engine-door.mjs", tree({ ...GOOD, ...extra }));

test("a good tree passes: comments that name fetch( or EventSource are not code", () => {
  const r = door({});
  assert.equal(r.code, 0, r.out);
});

test("fetch( in Answer.tsx fails and names the file and line", () => {
  const r = door({ [`${SC}agent/answer/Answer.tsx`]: "export const x = () => fetch('/a');\n" });
  assert.equal(r.code, 1);
  assert.match(r.out, /agent\/answer\/Answer\.tsx:1/);
});

test("an EventSource outside the two door files fails", () => {
  assert.equal(door({ [`${SC}ScoutRun.tsx`]: "const s = new EventSource(u);\n" }).code, 1);
});

test("a scheme literal under agent/ fails; the same literal elsewhere under scout/ does not", () => {
  assert.equal(door({ [`${SC}agent/x.ts`]: "export const u = \"https://evil.example\";\n" }).code, 1);
  assert.equal(door({ [`${SC}ui.tsx`]: "export const u = \"https://ok.example\";\n" }).code, 0);
});

test("run from somewhere that is not a repo root, it exits 2 instead of passing an empty scan", () => {
  assert.equal(run("check-engine-door.mjs", tree({ "README.md": "x" })).code, 2);
});

test("a module other than chatClient.ts that imports the door's primitives fails, in every import form", () => {
  for (const text of [
    "import { call } from '../engineClient';\n",
    "import { startRun, writeInit as w } from './engineClient';\n",
    "import {\n  failure,\n} from \"./engineClient.ts\";\n",
    "import * as engine from './engineClient';\n",
  ]) {
    const r = door({ [`${SC}Third.tsx`]: text });
    assert.equal(r.code, 1, text);
    assert.match(r.out, /Third\.tsx:\d+ +-> +imports .*engineClient/, text);
  }
  assert.equal(door({ [`${SC}Third.tsx`]: "import { startRun, probeCapacity } from './engineClient';\n" }).code, 0, "the existing API is not the primitives");
  assert.equal(door({ [`${SC}agent/chatClient.ts`]: "import { call, writeInit } from '../engineClient';\nexport const open = () => new EventSource('x');\n" }).code, 0, "chatClient.ts is the one allowed importer");
});

test("XMLHttpRequest, sendBeacon and WebSocket outside the door fail", () => {
  for (const text of ["new XMLHttpRequest();\n", "navigator.sendBeacon('/a');\n", "new WebSocket(u);\n"]) {
    const r = door({ [`${SC}Third.tsx`]: text });
    assert.equal(r.code, 1, text);
    assert.match(r.out, /Third\.tsx:1/, text);
  }
});

test("a quoted link-scheme word under agent/ fails in any case; the same words as object keys do not", () => {
  for (const literal of ['"mailto:a@example.invalid"', "'tel:+46000'", "`sms:1`", '"JaVaScRiPt:alert(1)"', '"data:text/html,x"', '"vbscript:x"']) {
    const r = door({ [`${SC}agent/x.ts`]: `export const u = ${literal};\n` });
    assert.equal(r.code, 1, literal);
    assert.match(r.out, /agent\/x\.ts:1/, literal);
  }
  assert.equal(door({ [`${SC}agent/x.ts`]: "export const o = { data: 1, tel: 2 };\nexport type T = { data: string };\n" }).code, 0, "keys are not literals");
  assert.equal(door({ [`${SC}ui.tsx`]: 'export const u = "mailto:ok@example.invalid";\n' }).code, 0, "only agent/ is held to it");
});
```

- [ ] **Step 4: Run and expect the failure.** `node --test tools/checks/agent/engine-door.test.ts`. Expected: `# fail 8`, each with `check-engine-door.mjs crashed` (the stub throws; `run` refuses to read a crash as a finding); no import error.
- [ ] **Step 5: Overwrite the stub with the script.** Overwrite `tools/checks/check-engine-door.mjs` with exactly:

```js
#!/usr/bin/env node
// tools/checks/check-engine-door.mjs - does every request to the lead engine still go through one door?
//
// WHY THIS EXISTS. engineClient.ts was "the scout's one door to the lead engine" (ADR-0013): the
// site stays static, and everything that talks to a backend is in one file. Ask Phiuto needs a POST
// and a second stream, so the door became two files: engineClient.ts, and agent/chatClient.ts,
// which may use the primitives engineClient.ts exports (call, writeInit, failure, isRecord) and is
// the only other module allowed to open a stream. A third place that calls fetch or opens an
// EventSource under app/scout/ is a second, unreviewed way to reach the engine (the wallet, the
// CSRF header, cleanWire and the 15 s deadline all live in the first door).
//
// WHAT IT CHECKS. Every .ts, .tsx, .js and .mjs file under frontend/src/app/scout/ (agent/** too):
//   1. `fetch(` and `EventSource` appear only in engineClient.ts and agent/chatClient.ts.
//   2. No string with a scheme (`://`) appears under agent/: verify-build-output.sh reads hostnames
//      out of the shipped bundle against tools/guard/build-output-hosts.txt (a HARD STOP file), so
//      a literal that slips in turns that gate red.
//      A quoted `mailto:`, `tel:`, `sms:`, `javascript:`, `data:` or `vbscript:` (any case) is refused
//      under agent/ for the same reason: no link of the agent's own is ever built from text.
//   3. `XMLHttpRequest`, `WebSocket` and `sendBeacon` appear only in those two files either.
//   4. The four primitives engineClient.ts exports for the door (call, writeInit, failure, isRecord) are
//      imported only by agent/chatClient.ts, in any import form, including a namespace import.
// Residual, by design: this is a lexical check. An aliased `const f = fetch`, `window["fetch"]` or a
// dynamic import is not seen; a string literal that contains `/*` can hide the lines up to the next `*/`.
// Block comments and whole-line `//` comments are stripped first, so prose that names `new
// EventSource` (live.ts) does not trip it; a trailing `// ...` comment is NOT stripped, so a false
// positive fails closed. Files outside app/scout (opengraph-image.tsx's build-time font fetch) are
// not looked at.
//
// usage:  node tools/checks/check-engine-door.mjs [--root <repo>]    # from the repo root
// exit:   0 clean, 1 findings, 2 not run from a repo root. Node builtins only.
// It lives in tools/checks/, not tools/guard/ (a HARD STOP path about the supply chain).

import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join, relative, sep } from "node:path";

const at = process.argv.indexOf("--root");
const ROOT = at > 0 && process.argv[at + 1] ? process.argv[at + 1] : process.cwd();
const SCOUT = join(ROOT, "frontend", "src", "app", "scout");
const DOOR = new Set(["engineClient.ts", "agent/chatClient.ts"]);
const PRIMITIVES = new Set(["call", "writeInit", "failure", "isRecord"]);
/** A quoted literal on one line: "...", '...' or `...` (linear: the alternatives never overlap). */
const STRING_LITERAL = /"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*'|`(?:[^`\\\n]|\\.)*`/g;
/** A link-scheme word inside a literal (an object key such as `data:` is not inside one). */
const SCHEME_WORDS = /\b(?:mailto|tel|sms|javascript|data|vbscript):/i;
const OTHER_TRANSPORTS = /\b(?:XMLHttpRequest|WebSocket|sendBeacon)\b/;
/** `import { a, b as c } from "<anything>engineClient"` (with or without .ts, over several lines) or `import * as x from ...`. */
const ENGINE_IMPORT = /import\s+(?:type\s+)?(?:\{([^}]*)\}|\*\s+as\s+\w+)\s*from\s*["'][^"']*\bengineClient(?:\.ts)?["']/g;

if (!existsSync(SCOUT)) {
  console.error("check-engine-door: frontend/src/app/scout not found; run from the repo root (or pass --root)");
  process.exit(2);
}

/** Comments blanked, line numbers kept. */
function code(src) {
  return src.replace(/\/\*[\s\S]*?\*\//g, (m) => m.replace(/[^\n]/g, " ")).replace(/^[ \t]*\/\/.*$/gm, "");
}

function* files(dir) {
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) yield* files(path);
    else if (/\.(ts|tsx|js|mjs)$/.test(entry.name)) yield path;
  }
}

/** Findings for the door's primitives imported by a file that is not the door. */
function importFindings(rel, src) {
  if (rel === "agent/chatClient.ts" || rel === "engineClient.ts") return [];
  const out = [];
  for (const m of src.matchAll(ENGINE_IMPORT)) {
    const names = m[1] === undefined ? ["*"] : m[1].split(",").map((n) => (n.trim().split(/\s+as\s+/)[0] ?? "").replace(/^type\s+/, "")).filter(Boolean);
    const hit = names.filter((n) => n === "*" || PRIMITIVES.has(n));
    if (hit.length) out.push(`${rel}:${src.slice(0, m.index).split("\n").length}  ->  imports ${hit.join(", ")} from engineClient  (only agent/chatClient.ts may use the door's primitives)`);
  }
  return out;
}

/** Findings for one code line (comments already blanked). */
function lineFindings(rel, line, where) {
  const out = [];
  if (!DOOR.has(rel)) {
    if (OTHER_TRANSPORTS.test(line)) out.push(`${where}  ->  XMLHttpRequest, WebSocket or sendBeacon  (only engineClient.ts and agent/chatClient.ts may reach the engine)`);
    if (/\bfetch\s*\(/.test(line)) out.push(`${where}  ->  fetch(  (only engineClient.ts and agent/chatClient.ts may call the engine)`);
    if (/\bEventSource\b/.test(line)) out.push(`${where}  ->  EventSource  (only engineClient.ts and agent/chatClient.ts may open a stream)`);
  }
  if (rel.startsWith("agent/") && line.includes("://")) out.push(`${where}  ->  a scheme literal  (verify-build-output.sh reads hosts out of the bundle)`);
  if (rel.startsWith("agent/") && [...line.matchAll(STRING_LITERAL)].some((m) => SCHEME_WORDS.test(m[0]))) out.push(`${where}  ->  a mailto:, tel:, sms:, javascript:, data: or vbscript: literal  (a link scheme the agent must never write)`);
  return out;
}

const findings = [];
let scanned = 0;
for (const path of files(SCOUT)) {
  const rel = relative(SCOUT, path).split(sep).join("/");
  scanned += 1;
  const src = code(readFileSync(path, "utf8"));
  findings.push(...importFindings(rel, src));
  src.split("\n").forEach((line, i) => findings.push(...lineFindings(rel, line, `${rel}:${i + 1}`)));
}

for (const f of findings) console.log(f);
console.log(findings.length ? `check-engine-door: ${findings.length} finding(s) in ${scanned} files` : `check-engine-door: ok (${scanned} files under app/scout)`);
process.exit(findings.length ? 1 : 0);
```

- [ ] **Step 6: Run and expect pass.** `node --test tools/checks/agent/engine-door.test.ts`. Expected: `# pass 8`, `# fail 0`. Then, from the repo root, `node tools/checks/check-engine-door.mjs`. Expected: exit 0 and `check-engine-door: ok (N files under app/scout)` once Tasks 2 to 11 are in place; a finding on a peer's file means a third door already exists: report it, do not edit the peer's file.
- [ ] **Step 7: Mutation: the fetch rule disabled.** Edit `tools/checks/check-engine-door.mjs`: replace `if (/\bfetch\s*\(/.test(line)) out.push(` with `if (false) out.push(`. Run `node --test tools/checks/agent/engine-door.test.ts`. Expected: RED (`fetch( in Answer.tsx fails`). Restore with the inverse Edit; re-run green.
- [ ] **Step 8: Mutation: the scheme rule disabled.** Edit the same file: replace `if (rel.startsWith("agent/") && line.includes("://"))` with `if (false && line.includes("://"))`. Run the test. Expected: RED (`a scheme literal under agent/ fails`). Restore; re-run green.
- [ ] **Step 9: Mutations: the import rule and the link-scheme word rule disabled.** Edit the same file: replace `if (hit.length) out.push(` with `if (false) out.push(`. Run the test. Expected: RED (`a module other than chatClient.ts that imports the door's primitives fails`). Restore; re-run green. Then replace `if (rel.startsWith("agent/") && [...line.matchAll(STRING_LITERAL)]` with `if (false && [...line.matchAll(STRING_LITERAL)]`. Run the test. Expected: RED (`a quoted link-scheme word under agent/ fails`). Restore; re-run green.
- [ ] **Step 10: Checkpoint.** `node --test tools/checks/agent/engine-door.test.ts && node tools/checks/check-engine-door.mjs`. Expected: green and exit 0. Report to the founder, noting the script is not in CI until the founder approves the one `.github/workflows/ci.yml` step (a HARD STOP edit, not made here). Do not stage or commit.

## Task 13: `check-agent-registry.mjs`, what runs at FE0

**Files:**
- Create: `tools/checks/check-agent-registry.mjs`
- Test: `tools/checks/agent/registry-check.test.ts`

**Interfaces:** Consumes: `tree.ts` (Task 12); `agent/copy.ts` `STARTERS` (Task 6); `backend/tests/fixtures/knowledge/starters.json` when plan w1c (K0) has written it (a list of strings or of `{text}`; SQ14). Produces: `node tools/checks/check-agent-registry.mjs [--root <repo>]` (exit 0 clean, 1 findings, 2 not at a repo root).

What it does at FE0, because `agent/registry.ts`, `actions.ts` and `anchors.ts` do not exist yet: **(c2)** the token `requestSubmit` appears nowhere under `frontend/src/app/scout/`, and no `useAgentAction(` call's argument text (balanced parentheses) names `startRun`, `deleteRun`, `requestSubmit`, `onSubmit` or `submit(` (`startRun` and `deleteRun` are legitimate in `ScoutEntry.tsx` and `ExportPanel.tsx`, which also register handlers, so they are not banned file-wide); **(e)** no string literal containing `://` under `agent/`; **(f)** the eight starter strings in `agent/copy.ts` equal `starters.json` (SKIPPED, exit still 0, until that fixture exists): in K0's shape `{n, page, text}` the strings before `run:` are compared with the `scout` page and those after it with the `run` page, each in `n` order and byte for byte, so a starter moved to the other page fails; a bare list of strings is compared as a set. (c2) is a lexical check: a handler passed by name, a `)` inside a string, a dispatched `submit` event and a `.click()` on the Start button are not seen (FE2's id-based clause (c) is the real control). The scheme rule (e) is also in `check-engine-door.mjs`, which owns it. It prints a `NOT YET ENFORCED (a)(b)(c)(d)` line naming which of `registry.ts`, `actions.ts`, `anchors.ts` exist. **From FE2 on** the FE2 plan adds, to this file and with fixture trees: (a) every `data-agent-anchor` literal under `app/scout/` is in `ANCHORS`, and every `ANCHORS` id appears exactly once in source (once per file for keyed anchors); (b) every `ACTIONS[*].anchor` is in `ANCHORS`; (c) every id passed to `useAgentAction(` is in `ACTIONS`, is not `guideOnly` and does not match `start|delete|send`; (d) the `ACTIONS` ids, tiers and `guideOnly` flags equal `backend/phiuto/data/agent_actions.json`, and every `DIGEST_SHAPE` key is in `SCREEN_KEYS` of `backend/phiuto/agent/wire.py`.

- [ ] **Step 1: Create the stub.** Create `tools/checks/check-agent-registry.mjs` with exactly:

```js
// STUB (Task 13 Step 1): Step 4 overwrites this whole file.
throw new Error("not implemented");
```

- [ ] **Step 2: Write the failing test.** Create `tools/checks/agent/registry-check.test.ts` with exactly:

```ts
// check-agent-registry.mjs against fixture trees (FE0 scope: c2, e, f; the rest is printed as not yet enforced).
// Mutation record:
//   seen red 2026-10-06: the requestSubmit rule disabled (the ScoutEntry.tsx case passes)
//   seen red 2026-10-06: startRun removed from the handler-argument rule (the handler case passes)
//   seen red 2026-10-07: check (f) compares the two pages as one set again (a starter moved to the other page passes)
import test from "node:test";
import assert from "node:assert/strict";
import { GOOD, SC, run, tree } from "./tree.ts";

const reg = (extra: Record<string, string>) => run("check-agent-registry.mjs", tree({ ...GOOD, ...extra }));
const STARTERS = "backend/tests/fixtures/knowledge/starters.json";
const eight = ["a b", "c d", "e f", "g h", "i j", "k l", "m n", "o p"];
const copy = (list: string[]) => `export const STARTERS = {\n  entry: ${JSON.stringify(list.slice(0, 4))},\n  run: ${JSON.stringify(list.slice(4))},\n};\n`;

test("at FE0 nothing to compare is SKIPPED or NOT YET ENFORCED, and exits 0", () => {
  const r = reg({});
  assert.equal(r.code, 0, r.out);
  assert.match(r.out, /SKIPPED \(f\) starters/);
  assert.match(r.out, /NOT YET ENFORCED \(a\)\(b\)\(c\)\(d\)/);
});

test("requestSubmit anywhere under app/scout fails (c2)", () => {
  const r = reg({ [`${SC}ScoutEntry.tsx`]: "form.requestSubmit();\n" });
  assert.equal(r.code, 1);
  assert.match(r.out, /ScoutEntry\.tsx:1.*requestSubmit/);
});

test("a useAgentAction handler that reaches startRun or a form submit fails (c2); an ordinary one passes", () => {
  const handler = (arg: string) => reg({ [`${SC}Comp.tsx`]: `useAgentAction("leads.view.set", { run: () => ${arg} });\n` }).code;
  assert.equal(handler("startRun(site)"), 1);
  assert.equal(handler("onSubmit()"), 1);
  assert.equal(handler("setView(a)"), 0);
});

test("a scheme literal under agent/ fails (e)", () => {
  assert.equal(reg({ [`${SC}agent/x.ts`]: "export const u = 'http://a.example';\n" }).code, 1);
});

test("the starters in copy.ts must equal starters.json (f)", () => {
  const ok = reg({ [`${SC}agent/copy.ts`]: copy(eight), [STARTERS]: JSON.stringify(eight.map((text) => ({ text }))) });
  assert.equal(ok.code, 0, ok.out);
  assert.equal(reg({ [`${SC}agent/copy.ts`]: copy(eight), [STARTERS]: JSON.stringify([...eight.slice(1), "z z"]) }).code, 1, "one string differs");
  assert.equal(reg({ [`${SC}agent/copy.ts`]: copy(eight.slice(0, 7)), [STARTERS]: JSON.stringify(eight) }).code, 1, "seven of eight");
});

test("(f) with the K0 fixture shape: the front set and the run set are each compared on their page, in `n` order", () => {
  const fixture = (list: string[]) => JSON.stringify({ starters: list.map((text, i) => ({ n: i + 1, page: i < 4 ? "scout" : "run", text })) });
  assert.equal(reg({ [`${SC}agent/copy.ts`]: copy(eight), [STARTERS]: fixture(eight) }).code, 0);
  const swapped = [...eight];
  [swapped[3], swapped[4]] = [swapped[4] as string, swapped[3] as string];
  const r = reg({ [`${SC}agent/copy.ts`]: copy(swapped), [STARTERS]: fixture(eight) });
  assert.equal(r.code, 1, "a starter moved to the other page");
  assert.match(r.out, /STARTERS\.front differs/);
  const reordered = [...eight.slice(0, 3), eight[3] as string].reverse().concat(eight.slice(4));
  assert.equal(reg({ [`${SC}agent/copy.ts`]: copy(reordered), [STARTERS]: fixture(eight) }).code, 1, "same strings, different order");
});
```

- [ ] **Step 3: Run and expect the failure.** `node --test tools/checks/agent/registry-check.test.ts`. Expected: `# fail 6`, each with `check-agent-registry.mjs crashed` (the stub throws); no import error.
- [ ] **Step 4: Overwrite the stub with the script.** Overwrite `tools/checks/check-agent-registry.mjs` with exactly:

```js
#!/usr/bin/env node
// tools/checks/check-agent-registry.mjs - do the agent's copy and handlers still obey the rules that
// keep Ask Phiuto from starting a scout, and do its lists still agree with the backend's?
//
// WHY THIS EXISTS. Ask Phiuto acts only through ids in ACTIONS, and the backend holds the canonical
// id list (backend/phiuto/data/agent_actions.json). A handler registered for the Start button would
// let a model-proposed step spend the operator's money; a starter string that drifts from the
// knowledge fixture breaks the route the starter was chosen for. Nothing else compares them.
//
// WHAT RUNS AT FE0 (agent/registry.ts, actions.ts and anchors.ts do not exist yet):
//   (c2) the token `requestSubmit` appears nowhere under frontend/src/app/scout/, and no
//        `useAgentAction(` call's argument text names startRun, deleteRun, requestSubmit, onSubmit
//        or submit(  (startRun and deleteRun are legitimate in ScoutEntry.tsx and ExportPanel.tsx,
//        which also register handlers, so they are not banned file-wide);
//        RESIDUAL, by design (a lexical check): a handler passed by name, a `)` inside a string, a
//        dispatched `submit` event and a `.click()` on the Start button are not seen; FE2's id-based
//        clause (c) is the real control. The scheme rule (e) is also in check-engine-door.mjs, which owns it;
//        it stays here only because the spec lists it with this script.
//   (e)  no string literal containing `://` under agent/;
//   (f)  the eight starter strings in agent/copy.ts equal backend/tests/fixtures/knowledge/starters.json:
//        in K0's shape {n, page, text} the `front` strings against page "scout" and the `run` strings
//        against page "run", each in `n` order, byte for byte; a bare list of strings or of {text} is
//        compared as a set (SKIPPED until K0 writes the fixture).
// WHAT IT PRINTS AS NOT YET ENFORCED, until FE2 lands registry.ts and actions.ts: (a) every
// data-agent-anchor literal is in ANCHORS and every ANCHORS id appears once (once per file when
// keyed); (b) every ACTIONS anchor is in ANCHORS; (c) every id given to useAgentAction( is in ACTIONS,
// is not guideOnly and does not match start|delete|send; (d) the ACTIONS ids, tiers and guideOnly
// flags equal agent_actions.json, and every DIGEST_SHAPE key is in SCREEN_KEYS of
// backend/phiuto/agent/wire.py. The FE2 plan adds them here, with fixture trees, when the files exist.
//
// usage:  node tools/checks/check-agent-registry.mjs [--root <repo>]    # from the repo root
// exit:   0 clean (SKIPPED and NOT YET lines are not findings), 1 findings, 2 not run from a repo root.
// Node builtins only. It lives in tools/checks/, not tools/guard/ (a HARD STOP path).

import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join, relative, sep } from "node:path";

const at = process.argv.indexOf("--root");
const ROOT = at > 0 && process.argv[at + 1] ? process.argv[at + 1] : process.cwd();
const SCOUT = join(ROOT, "frontend", "src", "app", "scout");
const AGENT = join(SCOUT, "agent");
if (!existsSync(SCOUT)) {
  console.error("check-agent-registry: frontend/src/app/scout not found; run from the repo root (or pass --root)");
  process.exit(2);
}

const findings = [];
const notes = [];
/** Comments blanked, line numbers kept. */
const code = (src) => src.replace(/\/\*[\s\S]*?\*\//g, (m) => m.replace(/[^\n]/g, " ")).replace(/^[ \t]*\/\/.*$/gm, "");
const lineOf = (src, index) => src.slice(0, index).split("\n").length;

function* walk(dir) {
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) yield* walk(path);
    else if (/\.(ts|tsx|js|mjs)$/.test(entry.name)) yield path;
  }
}
/** The text between the parenthesis at `open` and its match. */
function balanced(text, open) {
  let depth = 0;
  for (let i = open; i < text.length; i++) {
    if (text[i] === "(") depth += 1;
    else if (text[i] === ")" && --depth === 0) return text.slice(open + 1, i);
  }
  return text.slice(open + 1);
}

/** (e) and (c2) findings of one file, its comments already blanked. */
function fileFindings(rel, text) {
  const out = [];
  if (rel.startsWith("agent/")) for (const m of text.matchAll(/:\/\//g)) out.push(`${rel}:${lineOf(text, m.index)}  ->  (e) a string with a scheme under agent/`);
  for (const m of text.matchAll(/\brequestSubmit\b/g)) out.push(`${rel}:${lineOf(text, m.index)}  ->  (c2) requestSubmit: the agent must never submit the entry form`);
  for (const m of text.matchAll(/\buseAgentAction\s*\(/g)) {
    if (/startRun|deleteRun|requestSubmit|onSubmit|\bsubmit\s*\(/.test(balanced(text, m.index + m[0].length - 1))) {
      out.push(`${rel}:${lineOf(text, m.index)}  ->  (c2) a useAgentAction handler that reaches startRun, deleteRun or a form submit`);
    }
  }
  return out;
}

for (const path of walk(SCOUT)) {
  findings.push(...fileFindings(relative(SCOUT, path).split(sep).join("/"), code(readFileSync(path, "utf8"))));
}

/** The strings of `STARTERS` in copy.ts, split at `run:` into the front set and the run set. */
function startersOfCopy(copyFile) {
  const copy = code(readFileSync(copyFile, "utf8"));
  const block = copy.slice(copy.indexOf("STARTERS"));
  const literal = block.slice(0, block.indexOf("};") + 1);
  const object = literal.slice(literal.indexOf("= {"));
  const split = object.search(/\brun\s*:/);
  const strings = (text) => [...text.matchAll(/"((?:[^"\\]|\\.)*)"/g)].map((m) => JSON.parse(`"${m[1]}"`)).filter((x) => x.includes(" "));
  return { front: strings(object.slice(0, split)), run: strings(object.slice(split)) };
}

/** (f): the K0 shape `{n, page, text}` is compared per page in `n` order; a bare list of strings as a set. */
function startersFindings(mine, rows) {
  if (!rows.every((x) => typeof x.page === "string" && typeof x.n === "number")) {
    const all = [...mine.front, ...mine.run];
    const same = all.length === 8 && [...all].sort().join("\n") === rows.map((x) => x.text).sort().join("\n");
    return same ? [] : [`agent/copy.ts  ->  (f) the starter strings differ from starters.json (${all.length} in copy.ts, ${rows.length} in the fixture)`];
  }
  const page = (name) => rows.filter((x) => x.page === name).sort((a, b) => a.n - b.n).map((x) => x.text);
  const out = [];
  for (const [name, fixture] of [["front", page("scout")], ["run", page("run")]]) {
    if (mine[name].length === 4 && mine[name].join("\n") === fixture.join("\n")) continue;
    out.push(`agent/copy.ts  ->  (f) STARTERS.${name} differs from the "${name === "front" ? "scout" : "run"}" starters of starters.json (${mine[name].length} in copy.ts, ${fixture.length} in the fixture; same strings, same page, same order)`);
  }
  return out;
}

const startersFile = join(ROOT, "backend", "tests", "fixtures", "knowledge", "starters.json");
const copyFile = join(AGENT, "copy.ts");
if (!existsSync(startersFile) || !existsSync(copyFile)) {
  notes.push("SKIPPED (f) starters: backend/tests/fixtures/knowledge/starters.json or agent/copy.ts does not exist yet (K0, FE0)");
} else {
  const json = JSON.parse(readFileSync(startersFile, "utf8"));
  const list = Array.isArray(json) ? json : json?.starters;
  const rows = Array.isArray(list) ? list.map((x) => (typeof x === "string" ? { text: x } : x)) : null;
  if (rows === null || rows.some((x) => typeof x?.text !== "string")) findings.push("starters.json  ->  (f) shape not recognised: expected a list of strings or of {text}; update this check");
  else findings.push(...startersFindings(startersOfCopy(copyFile), rows));
}

const later = ["registry.ts", "actions.ts", "anchors.ts"].filter((f) => existsSync(join(AGENT, f)));
notes.push(later.length ? `NOT YET ENFORCED (a)(b)(c)(d): ${later.join(", ")} now exist; the FE2 plan adds those clauses here` : "NOT YET ENFORCED (a)(b)(c)(d): agent/registry.ts, actions.ts and anchors.ts do not exist yet (FE1, FE2)");

for (const n of notes) console.log(n);
for (const f of findings) console.log(f);
console.log(findings.length ? `check-agent-registry: ${findings.length} finding(s)` : "check-agent-registry: ok");
process.exit(findings.length ? 1 : 0);
```

- [ ] **Step 5: Run and expect pass.** `node --test tools/checks/agent/registry-check.test.ts`. Expected: `# pass 6`, `# fail 0`. Then, from the repo root, `node tools/checks/check-agent-registry.mjs`. Expected on 2026-10-06: `SKIPPED (f) starters ...`, `NOT YET ENFORCED (a)(b)(c)(d) ...`, `check-agent-registry: ok`, exit 0. Once plan w1c has written `starters.json`, expect `ok` only if the eight strings in `copy.ts` equal it; a `(f)` finding then names which side to change (the knowledge part owns the fixture).
- [ ] **Step 6: Mutation: the requestSubmit rule disabled.** Edit `tools/checks/check-agent-registry.mjs`: replace `for (const m of text.matchAll(/\brequestSubmit\b/g))` with `for (const m of text.matchAll(/\brequestSubmitXX\b/g))`. Run `node --test tools/checks/agent/registry-check.test.ts`. Expected: RED (`requestSubmit anywhere under app/scout fails`). Restore with the inverse Edit; re-run green.
- [ ] **Step 7: Mutation: a handler may reach startRun.** Edit the same file: replace `if (/startRun|deleteRun|requestSubmit|onSubmit|\bsubmit\s*\(/.test(balanced(` with `if (/requestSubmit|onSubmit|\bsubmit\s*\(/.test(balanced(`. Run the test. Expected: RED (`a useAgentAction handler that reaches startRun`). Restore; re-run green.
- [ ] **Step 8: Mutation: the two pages compared as one set.** Edit the same file: replace `if (!rows.every((x) => typeof x.page === "string" && typeof x.n === "number")) {` with `if (true) {`. Run the test. Expected: RED, and only `(f) with the K0 fixture shape` (the plan's own set-shaped cases still pass). Restore; re-run green.
- [ ] **Step 9: Checkpoint.** `node --test tools/checks/agent/registry-check.test.ts && node tools/checks/check-agent-registry.mjs`. Expected: green, exit 0. Report to the founder (not in CI until the one approved workflow step). Do not stage or commit.

## Task 14: The static guard, the README, and the FE0a gate

**Files:**
- Create: `tools/checks/agent/static.test.ts`, `tools/checks/agent/tsconfig.json`
- Modify: `tools/checks/README.md` (the bullet list and the usage block)
- Probe (private copy only, never in the repo): `zz-probe/page.tsx`

**Precondition (check first):** the brief contains a `BASELINE=` line naming the file Task 1 wrote (`fe0a-baseline-verify.txt`). If the file is missing, report NEEDS_CONTEXT instead of judging the build gate without a baseline.

**Interfaces:** Consumes: every file of Tasks 2 to 13. Produces: the S1, S9, S16, one-body-builder and import-rule guard over `agent/**` (and `layout.tsx` once plan w1e adds it); the typecheck of the agent sources and of every test under `tools/checks/agent/` (`tsconfig.json`); the FE0a exit-gate evidence.

- [ ] **Step 1: Write the guard.** This test watches files written earlier, so its first run is green; the Mutation steps prove it can fail. Create `tools/checks/agent/static.test.ts` with exactly:

```ts
// S1, S9, S13 (scheme part), S16 and the import rules, by reading the source of agent/** (and
// layout.tsx once it exists). Comments are stripped first. A pattern here is the cheap, honest
// version of "no storage written": the browser pass proves it at run time, this keeps a line that
// could break it from being written.
// Mutation record:
//   seen red 2026-10-06: an `innerHTML` assignment added to inline.ts (a markup sink)
//   seen red 2026-10-06: `localStorage` referenced in chatWire.ts (the history persisted)
//   seen red 2026-10-06: a `.ts` import without its suffix in turnStream.ts (node cannot load it)
//   seen red 2026-10-07: a `turn_id:` key written in chatClient.ts (a second place that builds the request body)
import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const SCOUT = fileURLToPath(new URL("../../../frontend/src/app/scout/", import.meta.url));
const AGENT = join(SCOUT, "agent");

function* walk(dir: string): Generator<string> {
  for (const e of readdirSync(dir, { withFileTypes: true })) {
    const path = join(dir, e.name);
    if (e.isDirectory()) yield* walk(path);
    else if (/\.(ts|tsx)$/.test(e.name)) yield path;
  }
}
const strip = (src: string): string => src.replace(/\/\*[\s\S]*?\*\//g, (m) => m.replace(/[^\n]/g, " ")).replace(/^[ \t]*\/\/.*$/gm, "");
const files = [...walk(AGENT), ...(existsSync(join(SCOUT, "layout.tsx")) ? [join(SCOUT, "layout.tsx")] : [])].map((path) => ({
  rel: relative(SCOUT, path), text: strip(readFileSync(path, "utf8")),
}));

const BANNED: [string, RegExp][] = [
  ["S1 markup sink", /\b(innerHTML|dangerouslySetInnerHTML|outerHTML|insertAdjacentHTML)\b|document\.write\b|\beval\s*\(|\bnew\s+Function\b/],
  ["S9 browser storage", /\b(localStorage|sessionStorage|indexedDB|cookieStore)\b|document\.cookie\b/],
  ["S16 dynamic rendering", /\b(cookies|headers)\s*\(|\bsearchParams\b|\buseSearchParams\b/],
  ["the environment is read once, in live.ts", /\bprocess\.env\b/],
  ["a scheme literal reaches the bundle", /:\/\//],
];

test("agent/** has files to scan", () => {
  assert.ok(files.length >= 9, `only ${files.length} files`);
});

for (const [name, pattern] of BANNED) {
  test(`${name}: none in agent/** or layout.tsx`, () => {
    for (const f of files) {
      const hit = f.text.split("\n").findIndex((line) => pattern.test(line));
      assert.equal(hit, -1, `${f.rel}:${hit + 1}`);
    }
  });
}

test("engineClient is imported only by chatClient.ts, and nothing under agent/ uses the @/ alias", () => {
  for (const f of files) {
    if (f.rel !== "agent/chatClient.ts") assert.doesNotMatch(f.text, /engineClient/, f.rel);
    assert.doesNotMatch(f.text, /from\s+["']@\//, f.rel);
  }
});

test("the request body is built in one place: `turn_id` is a key only in chatWire.ts", () => {
  for (const f of files) if (f.rel !== "agent/chatWire.ts") assert.doesNotMatch(f.text, /\bturn_id\s*:/, f.rel);
});

const PURE = ["flags", "types", "copy", "machine", "chatWire", "turnStream", "answer/normalize", "answer/inline"];

test("pure modules import only relative paths with an explicit .ts suffix, so node --test can load them", () => {
  for (const name of PURE) {
    const f = files.find((x) => x.rel === `agent/${name}.ts`);
    assert.ok(f, `agent/${name}.ts exists`);
    for (const m of f.text.matchAll(/\bfrom\s+["']([^"']+)["']/g)) {
      assert.match(m[1] ?? "", /^\.{1,2}\/.*\.ts$/, `${f.rel} imports ${m[1]}`);
    }
  }
});
```

- [ ] **Step 2: Run it.** `node --test tools/checks/agent/static.test.ts`. Expected: `# pass 9`, `# fail 0`. (The `turn_id` test goes RED when plan w1e's dock lands with a hand-built request body; that is intended: the dock must call `assembleBody`.)
- [ ] **Step 3: Mutation: a markup sink (S1).** Edit `frontend/src/app/scout/agent/answer/inline.ts`: replace `export function parseBody(` with

```text
export const sink = (e: Element, h: string) => { e.innerHTML = h; };
export function parseBody(
```

Run `node --test tools/checks/agent/static.test.ts`. Expected: RED (`S1 markup sink`). Restore with the inverse Edit; re-run green.
- [ ] **Step 4: Mutation: persisted history (S9).** Edit `frontend/src/app/scout/agent/chatWire.ts`: replace `export function cutText(` with

```text
void localStorage;
export function cutText(
```

Run the test. Expected: RED (`S9 browser storage`). Restore; re-run green.
- [ ] **Step 5: Mutation: an import without its suffix.** Edit `frontend/src/app/scout/agent/turnStream.ts`: replace `import { parseEnd, parseFrame } from "./chatWire.ts";` with `import { parseEnd, parseFrame } from "./chatWire";`. Run the test. Expected: RED (`pure modules import only relative paths with an explicit .ts suffix`). Restore; re-run green.
- [ ] **Step 6: Mutation: a second request-body builder.** Edit `frontend/src/app/scout/agent/chatClient.ts`: replace `export function postTurn(` with

```text
export const probe = { turn_id: 1 };
export function postTurn(
```

Run the test. Expected: RED (`the request body is built in one place`). Restore; re-run green.
- [ ] **Step 7: Document the scripts.** First record the doc-link baseline: `node tools/checks/check-doc-links.mjs --quiet > "${TMPDIR:-/tmp}/doclinks-before.txt"; true` (it already exits 1 on older docs). Re-read `tools/checks/README.md`, then four Edits. (a) Replace

```text
  `build-output-hosts.txt` defeats the shipped-bundle check with a green CI.
```

with

```text
  `build-output-hosts.txt` defeats the shipped-bundle check with a green CI.
- **`check-engine-door.mjs`** — `engineClient.ts` was the scout's one door to the lead engine; Ask Phiuto
  needs a POST and a stream, so the door is now two files. This fails when `fetch(`, `EventSource`,
  `XMLHttpRequest`, `WebSocket` or `sendBeacon` appears under `frontend/src/app/scout/` anywhere but
  `engineClient.ts` and `agent/chatClient.ts`, when any other module imports the door's primitives
  (`call`, `writeInit`, `failure`, `isRecord`), or when a string with a scheme (`://`) or a quoted
  `mailto:`, `tel:`, `sms:`, `javascript:`, `data:` or `vbscript:` appears under `agent/`
  (`verify-build-output.sh` reads hosts out of the bundle). It is a lexical check; its header lists what
  it does not see.
- **`check-agent-registry.mjs`** — keeps the agent from starting a scout (`requestSubmit` anywhere, or a
  `useAgentAction` handler that reaches `startRun`, `deleteRun` or a form submit) and keeps the starter
  strings in `agent/copy.ts` equal to `backend/tests/fixtures/knowledge/starters.json`, page by page. It
  prints which anchor, action and digest comparisons it does not make yet; FE2 adds them.
- **`agent/*.test.ts`** — the pure modules of Ask Phiuto and both scripts above, run with
  `node --test "tools/checks/agent/*.test.ts"` (quote the glob: Node 25 reads a bare directory as a
  module and fails). `agent/tsconfig.json` typechecks them (and the agent sources) from the repo root:
  `node frontend/node_modules/typescript/bin/tsc -p tools/checks/agent/tsconfig.json`.
```

(b) replace

```text
node tools/checks/check-guard-manifest.mjs
```

(first occurrence, the line inside the code block; it is followed by a line holding three backticks) with

```text
node tools/checks/check-guard-manifest.mjs
node tools/checks/check-engine-door.mjs
node tools/checks/check-agent-registry.mjs
node --test "tools/checks/agent/*.test.ts"
```

Use the Edit with `old_string` = the line plus the closing fence ("node tools/checks/check-guard-manifest.mjs" then a newline then three backticks) so it is unique. (c) Replace the sentence

```text
Repo root, both — from anywhere else each one fails loudly rather than passing on an empty scan.
```

with

```text
Repo root, every script — from anywhere else each one fails loudly rather than passing on an empty scan (the two agent checks exit 2 for that and take `--root <repo>`, which their tests use).
```

(d) Replace

```text
Each finding prints as `file:line  ->  target  (kind)`; exit 1 on any, 0 clean.
```

with

```text
Each finding prints as `file:line  ->  target  (kind)` (the two agent checks print `file:line  ->  reason`); exit 1 on any, 0 clean.
```

Then `node tools/checks/check-doc-links.mjs --quiet > "${TMPDIR:-/tmp}/doclinks-after.txt"; true` and `diff "${TMPDIR:-/tmp}/doclinks-before.txt" "${TMPDIR:-/tmp}/doclinks-after.txt"`. Expected: no new line naming a path under `tools/checks/`.
- [ ] **Step 8: The whole suite, on Node 24 as well.** From the repo root: `node --test "tools/checks/agent/*.test.ts"`. Expected on 25.8.2: `# tests 111`, `# pass 111`, `# skipped 0`, `# fail 0` (BE0 and K0a have written their corpora; a missing corpus file FAILS the corpus-driven tests, and a corpus that yields no case makes `loadCorpus` throw, loud, not silent). Then, because the repo pins Node 24.x and this was verified on 25.8.2 only, re-run the same command under Node 24 (`nvm use 24` or `fnm use 24`, then `node --version`); expected: the same counts. If Node 24 is not installed, say so in the report: the gate is then "verified on 25.8.2 only".
- [ ] **Step 9: The real tree's two checks.** From the repo root: `node tools/checks/check-engine-door.mjs && node tools/checks/check-agent-registry.mjs`. Expected: both exit 0 (the registry check prints its SKIPPED and NOT YET lines).
- [ ] **Step 10: Typecheck the tests too.** `frontend/tsconfig.json` includes only `frontend/`, so `npm run typecheck` never sees the test files, and `node --test` strips types without checking them (a wrong type-only import runs green). Create `tools/checks/agent/tsconfig.json` with exactly:

```json
{
  "compilerOptions": {
    "target": "ES2022", "lib": ["dom", "dom.iterable", "esnext"], "module": "esnext", "moduleResolution": "bundler",
    "strict": true, "exactOptionalPropertyTypes": true, "noUnusedLocals": true, "noUnusedParameters": true, "noImplicitReturns": true,
    "isolatedModules": true, "allowImportingTsExtensions": true, "noEmit": true, "skipLibCheck": true,
    "types": ["node"], "typeRoots": ["../../../frontend/node_modules/@types"]
  },
  "include": ["./*.ts", "../../../frontend/src/app/scout/agent/**/*.ts", "../../../frontend/src/app/scout/live.ts", "../../../frontend/src/app/scout/engineClient.ts", "../../../frontend/src/app/scout/types.ts"]
}
```

From the repo root run `node frontend/node_modules/typescript/bin/tsc -p tools/checks/agent/tsconfig.json` (the compiler that is already installed; no `npx`, no install; `noEmit` and no `incremental`, so nothing is written). Expected: exit 0 and no output. A type error here names a test or a source file: fix it in that file.
- [ ] **Step 11: typecheck, lint, build, verify-build-output (private copy).** Re-run the Task 1 Step 4 block (it makes a new private copy; nothing is deleted) so the copy has the final files. Expected: `typecheck`, `lint` and `build` succeed; the final `verify-build-output.sh` run, written to `${TMPDIR:-/tmp}/fe0a-final-verify.txt` with `... 2>&1 | tee "${TMPDIR:-/tmp}/fe0a-final-verify.txt"`, has the same host list as `BASELINE` (on 2026-10-06 the four peer hosts): `diff "<BASELINE>" "${TMPDIR:-/tmp}/fe0a-final-verify.txt"` shows no host that appears only in the final file, and **no host from `agent/**`**. The Task 1 block already wrote `fe0a-baseline-verify.txt`; run this one with the `tee` target changed to `fe0a-final-verify.txt` so the baseline is not overwritten. If a new host appears, grep the build for it (`grep -rl "<host>" "$B/fe/.next/static" | head`) and find the scheme literal; `tools/guard/build-output-hosts.txt` is never edited. If no peer serves `.next` (`ps` check of Task 1) you may run `cd frontend && npm run typecheck && npm run lint && npm run build && sh ../tools/guard/verify-build-output.sh` in the repo instead; the result must be the same.
- [ ] **Step 12: The `.ts`-suffix probe (private copy only).** Nothing routed imports `agent/**` yet (plan w1e adds the importer), so the build above type-checks these files but does not bundle them. To prove Next 15.5.25 resolves `./x.ts` specifiers, create `zz-probe/page.tsx` in the private copy (`$B/fe/src/app/zz-probe/page.tsx`, never in the repo) with exactly:

```tsx
import { AGENT_OPEN } from "../scout/agent/flags.ts";
import { INITIAL_STATE, reduce } from "../scout/agent/machine.ts";
import { parseBody } from "../scout/agent/answer/inline.ts";
import { normalizeText } from "../scout/agent/answer/normalize.ts";
import { COPY } from "../scout/agent/copy.ts";
import { postTurn, openTurnEvents, buildHistory } from "../scout/agent/chatClient.ts";

export default function Page() {
  const s = reduce(INITIAL_STATE, { type: "open" });
  void [parseBody, normalizeText, postTurn, openTurnEvents, buildHistory];
  return <p>{String(AGENT_OPEN)} {s.visibility} {COPY.starters.run.length}</p>;
}
```

Then `cd "$B/fe" && NEXT_TELEMETRY_DISABLED=1 npm run build 2>&1 | grep -E "Compiled|zz-probe|rror"` and `sh ../tools/guard/verify-build-output.sh | head -8`. Expected: `Compiled successfully`, a `/zz-probe` row, no error, and the same baseline hosts. (Seen on 2026-10-06: compiled in about 3 s, probe prerendered static.) The `.ts` suffix then also builds in the repo as soon as plan w1e's `AgentDock` imports these modules.
- [ ] **Step 13: Checkpoint.** Report, one line each: the suite counts (and Node version(s)), both check scripts' exit codes, the `tsc -p tools/checks/agent/tsconfig.json` result, the private build result and the host list against the baseline, the probe result, and that every Mutation step was seen red. The private copies under `${TMPDIR:-/tmp}` are left in place (nothing is deleted). Name what is not verified: Node 24 if it was not run, check (f) if `starters.json` did not exist, and the browser behaviour (plan w1e). Do not stage or commit.

## Spec questions

Each: id, the question, what this plan assumed.

- **SQ1. File plan and names.** The frontend part lists `chatClient.ts` as holding `buildHistory` and the frame parser, and puts `normalize.ts`/`inline.ts` under `answer/`. `chatClient.ts` imports `../engineClient`, whose own `./live` import has no `.ts` suffix, so `node --test` cannot load it. *Assumed:* two extra pure files, `chatWire.ts` (request, history, frames, failures) and `turnStream.ts` (reconnect policy with injected stream and timers); `chatClient.ts` is a shell that re-exports `buildHistory`, `flattenAnswer`, `assembleBody`, `newTurnId`, `langHint`, `classifyFailure` so the spec's import path still works. `answer/marks.ts` (S3, the source-link host rule, the answer-level bounds) belongs to plan w1e; this plan builds no answer-AST file of its own (a first draft of one was dropped as a duplicate). Where plan w1e assumed names ("Interfaces consumed from fe0a"), this plan matches them (`COPY`, `parseBody`, `INITIAL_STATE`, `reduce`, `Message`, `TurnBody`, `langHint()` with no argument, `postTurn(body, { signal })`, `openTurnEvents` handlers with `onFrame`, `onEnd`, optional `onConnection`) and differs in these, for the orchestrator to reconcile: `postTurn`'s data has `left_today: number | null` and `chat_open: boolean | null` (the spec forbids rejecting a 202 for a missing key); `DockState` also holds `visibility` and the plan phases `guiding` and `acting`, so the dock sends `open` and `close` events; `failure` is `TurnFailure = { kind, code, text, retryAfterS }` (from `classifyFailure`, which the dock calls) and `post_failed` carries it; `limit` holds `{ leftToday, retryAfterS }`; `Phase` includes `reconnecting`; `onGiveUp` is optional and falls back to `onEnd("failed")`.
- **SQ2. The test command.** The frontend part (sections 12, 17) and master section 7 write both `node --test tools/checks/agent/` and `node --test "tools/checks/agent/*.test.ts"`. On Node 25.8.2 the bare directory fails (`test at tools/checks/agent:1:1`, observed 2026-10-06). *Assumed:* the quoted glob everywhere; the spec's bare form should be corrected.
- **SQ3. The corpus file's shape.** BE0 owns `hostile_corpus.json`; only the descriptor form `{"id","repeat","count"}` and "code points as escapes" are specified. *Assumed:* any object with a string `id` and a string `text`, or `repeat` + `count` (optional `prefix`, `suffix`), anywhere in the JSON is a case; a `cp` array of code points (JSON has no safe spelling of an invisible character) is expanded with `String.fromCodePoint`; an optional `normalised` (string or code-point array) is the Python side's expected strip output. Plan w1b (read 2026-10-06) writes `{"version", "note", "cases": [{"id", "class", "text" | "cp" | "repeat" + "count" (+ "prefix", "suffix") | "template" + "pnr_stem"}]}` with no `normalised` field (the strip parity is carried by K0a's `strip_corpus.json` instead, rows `{id, cp, normalised}`, read by Task 5); its template cases (personnummer probes, Luhn digit appended by the Python loader) are backend-only and not expanded here; the tolerant walk accepts that shape unchanged. A present file with no recognisable case makes the loader throw. If BE0 changes shape, only `collectCases` in `corpus.ts` changes. The tests were run on 2026-10-06 against the corpus exactly as plan w1b prints it (111 tests with K0a's strip corpus, 0 skipped, all green).
- **SQ4. The strip list.** Master and knowledge name "C0 and C1 controls except newline and tab" and the zero-width, bidi and tag ranges. *Assumed:* the list of plan w1a (`STRIPPED_RANGES` in `hygiene.py`, read 2026-10-06): U+0000 to U+0008, U+000B to U+001F (so CR is stripped), U+0080 to U+009F, U+200B to U+200F, U+2060, U+FEFF, U+202A to U+202E, U+2066 to U+2069, U+E0000 to U+E007F; DEL (U+007F), the soft hyphen, U+2028, U+2029 and U+034F are kept. The existing `cleanWire` strips `\p{Cc}` (DEL included), a weaker and different rule, which is why `normalizeText` runs as well. K0a's `strip_corpus.json` (both ends of every range and each neighbour, with the expected output) pins the two sides together; nothing parses `hygiene.py`. **OPEN for the founder, with K0a and BE0 (no change made here):** U+061C, U+2061 to U+2064, U+206A to U+206F and U+FFF9 to U+FFFB (all category Cf, invisible or order-changing) are stripped by neither side nor by `cleanWire`; U+FE00 to U+FE0F must stay (emoji variation selectors).
- **SQ17. A 5xx without a `detail`.** `classifyFailure` renders an unknown code, including `http_502` from a proxy page, as "I can't help with that here." (the spec's fallback, frontend 10), although the state is an outage. **OPEN for the founder and the copy owner:** whether it should read the "can't reach" sentence instead. Not changed here.
- **SQ18. Check (f) and `starters.json`.** K0 may land after this plan; until `starters.json` exists check (f) is SKIPPED (exit 0). If the founder wants it enforced from FE0a on, K0 must run first.
- **SQ5. The text grammar.** The spec says "a leading `#` renders as a bold paragraph" and "lists to depth 2". *Assumed:* 1 to 6 `#` followed by a space (marker dropped); `#tag` and seven `#` are literal; a list marker is `-`, `*`, `+` or `1.`/`1)` followed by a space; two or more spaces of indent nest one level and deeper indent clamps to that level; an unclosed fence is code to the end; emphasis is `*` and `**` only (no underscore forms); a marker needs a non-space beside it, so `2 * 3 * 4` is text.
- **SQ6. Source lists.** The spec says "Under each block: Cited (n) and Also read (m)" while `sources` is an answer-level list. *Assumed:* answer-level data, rendering per block is plan w1e's call.
- **SQ7. How F19 = no is represented.** No `confirm.ts`, `ConfirmCard`, `ARM_MS`, Ctrl/Cmd+K or gesture result strings. In `machine.ts`: no `awaiting` phase, no approval events (a header comment names the four FE4 would add, `approval_needed`, `approve`, `deny`, `self_do`, and the one `escapeAction` branch), an event the reducer does not know returns the same state, and `machine.test.ts` pins both. `IntentStep.confirm` is parsed as `boolean | null` and ignored; `ActionId` keeps all 20 ids (the two gesture ids are guide-only while F19 = no).
- **SQ8. Machine behaviour the spec leaves open.** *Assumed:* `show_me` and `do_it` are accepted from Composing as well as Answer while an intent exists (typing a character must not hide the buttons); `clear` starts a new conversation (empty transcript) and is refused while a turn runs; a failure before or during a turn returns the message to the composer ("Your message is kept"), a refusal or limit or stop leaves it in the transcript; a refusal is also stored as an assistant message so the transcript shows it; `end limit` after a partial answer stores that answer; closing while Working never stops the turn; Esc outside a plan with the dock open closes it.
- **SQ9. Strings the deck invents.** `leftTodayText(0)` "No answers left today", `NO_ANSWER` "I didn't get an answer. Your message is kept.", `FAILED_PLAN` "I stopped partway.", `SCOUT_GONE` "That scout is no longer available. Ask again without it?", and the state names and announcements. They are client-created sentences, not in the spec's deck; the founder or copy owner approves them. The `reviewed` access word stays unset (frontend 11, "Copy gap, open"): plan w1e's concern.
- **SQ10. Parser choices.** An unknown claim status becomes `unknown` (never marked, never prose), an unknown tier `unreviewed`, an unknown access `link_only` (the most restrictive reading); a source id must be `s<digits>` or `own:<slug>`; an intent frame with a malformed step, an unknown tier, args that are not an object, or more than 8 steps is dropped whole (FE3 still validates against the registry); `left_today` clamps to 0..99, `retry_after_s` to 0..3600.
- **SQ11. The build-output gate is already red.** On 2026-10-06 `verify-build-output.sh` reported `datacvr.virk.dk`, `fjordenergy.no`, `nordicdevcraft.se`, `scandicbaltic.fi` against a copy of the working tree before any file of this plan existed (sources: `internal/lead-engine-demo/data.ts`, `scout/workflow/registryLinks.ts`, both with peer edits). *Assumed:* the gate for this plan is "no host gained beyond the baseline recorded in Task 1", and `build-output-hosts.txt` is not touched. The peers re-baseline when they land their work.
- **SQ12. Node 24.** The repo pins 24.x; the tests were verified on 25.8.2. Strip-only rules (no enum or parameter property, `import type`) were applied for 24, and `flags.test.ts` uses `import()` of a `.ts` file in a child process. Task 14 Step 7 re-runs on 24.
- **SQ13. `chatClient.ts` has no node test.** *Assumed:* its gates are typecheck, lint, the static guard, the door check, the scratch-build probe and the browser pass of plan w1e; its logic lives in the two pure files that are tested.
- **SQ14. The registry check's scope.** The frontend part lists clauses (a) to (f) as one script; the master phase table delivers the script at FE0 while `registry.ts`, `actions.ts` and `anchors.ts` arrive in FE1 and FE2. *Assumed:* FE0 implements (c2), (e), (f) and prints the rest as `NOT YET ENFORCED`; the FE2 plan adds (a) to (d) with fixtures once the files and the shapes of `anchors.ts`, `actions.ts` and `agent_actions.json` exist. The `starters.json` shape is the one plan w1c prints (`{"version", "note", "starters": [{"n", "page", "text", "route", "entries"}]}`); check (f) reads a `starters` list or a bare list of strings or `{text}` entries and compares the eight strings as a set, and any other shape is a loud finding, not a pass. Run on 2026-10-06 against w1c's fixture and this plan's `copy.ts`: equal.
- **SQ15. What `assembleBody` takes.** The share-link reader (`agent/scoutId.ts`) and `registry.digest()` belong to plan w1e and FE2. *Assumed:* `assembleBody` takes the already-chosen `bound` link and an already-sanitised `screen`; it drops the scout slices (`run`, `board`, `sources`) when `bound` is null, replaces a digest over 2 KiB by `{}`, filters actions to `[a-z0-9_.]{1,48}` and at most 48, and trims history oldest first to 16 KiB. It is total: a digest JSON cannot hold (a BigInt, a cycle) counts as over budget and is replaced by `{}`, and the empty check runs after `normalizeString`, so a message of only unseen characters is `empty` (stress findings X3-01, X3-02).
- **SQ16. Next and `.ts` specifiers.** Verified in a private copy on 2026-10-06 (18 s build, `Compiled successfully`, probe prerendered); re-verified by Task 14 Step 10. The spec asks for it at the FE0 gate; nothing is assumed beyond that result.

## Exit gate checklist

Spec exit gate (frontend 16, row FE0, pure half) and the safety rows this slice owns, each with the task and command that proves it.

| Gate item | Task | Command and expectation |
|---|---|---|
| typecheck, lint, build, `verify-build-output.sh` green (no host gained by `agent/**`) | 14 (Steps 10, 11), 1 (baseline) | private-copy block of Task 1 Step 4: all succeed; host list equals the baseline file; `tsc -p tools/checks/agent/tsconfig.json` exits 0 |
| `.ts`-suffixed imports build | 14 Step 12 | probe page imports every pure module and `chatClient.ts`; `Compiled successfully` |
| hostile-corpus unit tests green, mutations red | 4, 5, 7, 8 | `node --test "tools/checks/agent/*.test.ts"`: 0 skipped (a missing corpus file FAILS); each Mutation step seen red; K0a's boundary corpus read by `normalize.test.ts` |
| no storage written | 14 Steps 1 to 4 (S9), 8, 11 | `static.test.ts` S9 green and red under its mutant; no storage API in `agent/**`; the browser dump is plan w1e's |
| S1 no markup sink | 7, 14 | `inline.test.ts` (no node kind outside the closed set, no link) and `static.test.ts` S1 with its mutant |
| S2 no link syntax, no autolinking (inline half) | 7 | `no hostile input makes a node outside the closed set`; mutant: autolinking |
| S2 source-link host rule, S3 marks | plan w1e (`marks.ts`) | not in this plan (SQ1) |
| S13 one door (fetch, EventSource, other transports, primitives imported only by `chatClient.ts`); no scheme literal or link-scheme word | 12, 14 | `engine-door.test.ts` with its four mutants; `node tools/checks/check-engine-door.mjs` exits 0 |
| S14 unseen characters in every slot | 5, 8 | `normalize.test.ts` (both mutants) and `chatwire.test.ts` S14 (mutant: deep walk skipped) |
| S15 linear and bounded | 7 | `inline.test.ts` S15 test (cut and bounded; mutants: character cap, node cap) and `inline-scale.test.ts` (CPU-time ratio with the cut lifted; mutant: quadratic scanner) |
| Frame, text and `seq` bounds; one request-body builder | 8, 14 | `chatwire-bounds.test.ts` (five mutants), `static.test.ts` `the request body is built in one place` (mutant) |
| No sent text dropped; transcript bounded; reducer invariants | 11 | `machine.test.ts` (three new mutants) and `machine-walk.test.ts` |
| S16 static pages (grep half) | 14 | `static.test.ts` S16 over `agent/**` and `layout.tsx` when it exists |
| S17 dark by default (unit half) | 2 | `flags.test.ts` `dark by default` (mutant: flag defaults on); the browser half is plan w1e |
| S19 scout text follows the chip (unit half) | 8, 11 | `chatwire.test.ts` three S19 tests (mutants: tag test, slice order) and `machine.test.ts` `S19 end to end` (mutant: reply untagged) |
| S11 (state half): Close, Stop, late frames | 11 | `machine.test.ts` (mutants: Close closes a plan, late frame accepted) |
| F4 "may act" switch demotes `act` | 11 | `the may-act switch` (mutant: switch ignored) |
| Parity checks (c2), (e), (f) | 13 | `registry-check.test.ts` (mutants: requestSubmit, startRun); (a) to (d) are FE2's (SQ14) |
| The two edits to existing files, no deletions | 2, 3 | `flags.test.ts`, `engineclient.test.ts` (mutant: an export removed); diff of `live.ts` and the five one-line hunks reported |
| Announce first | 1 | acknowledgement or the founder's written word recorded before Tasks 2 and 3 |
| Node 24 | 14 Step 8 | same counts under Node 24, or "verified on 25.8.2 only" stated |

Founder and peer gates, none of which this plan decides: ADR-0003's one-line amendment so `tools/checks/agent/` is allowed (frontend 20 item 2); the security session's acknowledgement of the `engineClient.ts` and `live.ts` edits (Task 1); the one `.github/workflows/ci.yml` step that would add the two scripts and the node tests to CI (HARD STOP, not made); the legal reviewer's read of the disclosure, capability, scope and data lines and the chip note (they travel together); ADR 0021 before any user-facing build (nothing here is user-visible: the dock is unreferenced and the flag defaults off).

