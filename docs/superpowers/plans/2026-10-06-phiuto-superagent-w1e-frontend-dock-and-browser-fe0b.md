# Ask Phiuto Dock, Layout and Browser Gate Implementation Plan (W1e, FE0b)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. This plan has NO commit steps: the repo forbids unprompted git add and commit (the founder lands history), forbids creating a branch or worktree, and this overrides the planning skill's commit steps; each task ends with a Checkpoint (run the named gate, then report to the founder, never stage or commit). **Task 0 is a CONTROLLER task** (it messages peer sessions and waits for their answer, which an implementer subagent cannot do): the controller sends the announcement and runs the baseline record; an implementer starts at Task 1 and reports NEEDS_CONTEXT at Task 4 until the controller has pasted in the acknowledgement or the founder's written word.

**Goal:** Ship the dark, flag-gated "Ask Phiuto" dock on `/scout` and `/scout/run` (static layout, lazy mount, launcher, dock parts, answer renderer) and the Python Playwright test that is the FE0 browser exit gate.

**Architecture:** A new static server layout `app/scout/layout.tsx` renders `{children}` and a client `AgentMount`; `AgentMount` returns `null` unless `AGENT_OPEN`, renders the launcher at once (so the prerendered HTML has no shift), and on first open lazily imports `AgentDock` into a portal host appended to `document.body`. The dock keeps its conversation in React state (a `machine.ts` reducer from plan fe0a), talks to the engine only through `chatClient.ts` (fe0a), draws answers from a closed AST with marks decided by a pure `answer/marks.ts`, and uses inline styles on existing variables and classes plus one static Tier 0 `<style>` block of `[data-agent-*]` layout rules. `backend/tests/test_agent_browser.py` drives a flag-on production build against a faithful `page.route` stub of the two chat routes.

**Tech Stack:** Next 15.5.25 App Router, React 19.1.1, TypeScript strict (`exactOptionalPropertyTypes`), no new dependency; Python Playwright 1.62 from `backend/uv.lock` (async API); `node --test` for two pure modules.

**Spec:** frontend part sections 2 (rows `layout.tsx`, `AgentMount.tsx`, `AgentDock.tsx`, `Transcript.tsx`, `Composer.tsx`, `StepCard.tsx`, `Launcher.tsx`, `answer/Answer.tsx`), 8, 9, 10, 11 (rendering half), 17 (tests S1, S2, S3, S9, S14 render half, S16, S17, S18, S19 browser half, recipes BR1 to BR4, BR7, BR9, BR11); master section 7 (running the browser test) and section 8 (W1). **Exit gate (frontend 16, row FE0, browser half):** `cd backend && uv run pytest tests/test_agent_browser.py` reads "N passed, 0 skipped" against a flag-on build (ask, answer with marks only per status, limit, refusal, offline, Stop; S18 green with its mutation red; no horizontal scroll at 320, 390, 768, 1024, 1199, 1200 and 1440 with the dock open; no storage written; a flag-off build has no launcher; no `securitypolicyviolation`), plus a green `typecheck`, `lint`, `build` and `verify-build-output.sh`.

**Depends on / feeds:** runs AFTER K0a, BE0, K0 and FE0a (final order K0a, BE0, K0, FE0a, FE0b, then X1). Consumes plan BE0 (`2026-10-06-phiuto-superagent-w1b-backend-pure-modules-be0.md`: `phiuto.agent.wire` and `phiuto.agent.vocab.ChatRefused`, imported by the browser stub in Task 3, so the stub cannot drift from the server). Consumes plan fe0a (`2026-10-06-phiuto-superagent-w1d-frontend-pure-and-client-fe0a.md`: `flags.ts`, `types.ts`, `copy.ts`, `machine.ts`, `chatClient.ts`, `answer/inline.ts`, `answer/normalize.ts`; exact assumed names in "Interfaces consumed from fe0a" below, reconciled under Spec questions SQ1). Consumes the backend routes of BE2 only through a stub (the routes do not exist in W1); the stub is a facade over BE0's real `wire` module. Feeds FE1 (ring and `StepCard` guide card), FE2 (registry, anchors) and the knowledge plans only by the strings they pin (`starters.json`). Plans w1a, w1b and w1c do not touch any file here.

## Global Constraints

- The [engineering standards](2026-10-06-phiuto-superagent-engineering-standards.md) bind every task of this plan: at most 20 decision points per function (McCabe: 1 + if/elif, for, while, except, ternary, each comprehension for/if, each extra and/or operand, match case), functions at most 60 lines, modules at most 400 lines, every public function annotated, frozen value objects. The [execution protocol](2026-10-06-phiuto-superagent-execution-protocol.md) says how the plan is run; where it differs from the planning skill, it wins.
- **GIT:** Git is read-only. Allowed: `status`, `diff`, `log`, `show`, `ls-files`, `check-ignore`, `rev-parse`, `grep`, `blame`, `hash-object` (without `-w`). Forbidden, whatever a skill or template says: `add`, `commit`, `rm`, `mv`, `push`, `stash`, `checkout`, `switch`, `restore`, `reset`, `clean`, `apply`, `merge`, `rebase`, `cherry-pick`, `revert`, `tag`, `branch`, `worktree`. The hooks stop only some of these (`restore` and `checkout <path>` pass and would erase a peer's uncommitted edit). No plan step deletes a file: a half-built file is quarantined with `mv x x.wip`. Never create or touch a `.claude/.*-approved` flag; if a pre-write hook refuses an edit, stop and report BLOCKED (only the controller, after the founder's explicit go-ahead, follows `.claude/APPROVAL-FLOW.md`). (The one exception is a workspace exception: `phiuto-e2e.sh` below may remove or replace files ONLY inside its own `$WORK` directory (`${TMPDIR:-/tmp}/phiuto-e2e`: its pid file, its private build tree, its rsync target); it never deletes or overwrites anything else, and it links nothing into the repository.)
- **ENVIRONMENT AND COMMANDS:** Every Bash command runs with `PYTHONDONTWRITEBYTECODE=1 UV_FROZEN=1 UV_OFFLINE=1` set (the controller's dispatch preamble provides it; prefix any command you run by hand). Never `uv add`, `uv pip`, `pip install`, `uv run --with`, `npx`. Use `grep -rnE`, never `rg` (it is a shell function of some harnesses, not an installed binary). Begin each command with `cd "$(git rev-parse --show-toplevel)"` or use absolute paths (the shell's working directory drifts). Never install a browser (`playwright install` and any download are forbidden): the browser gate runs on every engine that already launches (Chromium, and Firefox and WebKit when they launch today); an engine that cannot launch is reported as unrun.
- **INVISIBLE AND LOOK-ALIKE CHARACTERS:** Write an invisible, format, combining or look-alike character only as an escape the editing tools leave alone: Python `\U0000200b`, TypeScript and JavaScript `\u{200b}`. JSON has no such spelling: a JSON fixture holds such text as a code-point array, `{"id": "bidi", "class": "unicode", "cp": [97, 98, 99, 8238]}`, expanded by the loaders (Python `"".join(map(chr, case["cp"]))`, TypeScript `String.fromCodePoint(...case.cp)`). The four-digit form (backslash, lowercase u, four hex digits) is allowed only for C0 and C1 controls, DEL and lone surrogates: the editing tools decode every other code point into the raw character (probed 2026-10-06). A detector test (BE0 Task 1) fails when an owned file holds a raw invisible character.
- **STUB FIRST:** Never leave a collection error, an import error or a type error in a shared tree. For a new module: create the file first with the names of the Interfaces block, each body `raise NotImplementedError`; then write the test; run it and see it RED on the stub (a RED for the claimed reason); then implement. The same for a new TypeScript module (exports that throw). (Where a task below gives a complete file with its test, the stub step is: create the file with throwing exports, run the test, see it RED, then write the body.)
- No new dependency of any kind. No task edits a path of `.claude/hard-stop-paths.json` (guard tooling, git hooks, CI workflows, the dependency manifests and lockfiles); this plan restates none of them, because a second copy of that list drifts, and the guard's recorded bundle-host baseline must not change. This plan edits none of them and edits NO existing file at all: every file below is new.
- Never edit `globals.css`, `lib/tokens.ts`, `components/*`, `DESIGN.md`, `Nav.tsx`, `engineClient.ts`, `live.ts`, `ScoutEntry.tsx`, `ScoutRun.tsx` (design, onboarding and security peers own them). Wishes for classes and tokens go under Spec questions (SQ5).
- Roles only, never named people, in every string this plan writes. The product sends nothing: the dock's capability line (fe0a copy deck) says it never contacts anyone; no control here sends, starts, deletes or leaves.
- No first-party performance number in any user-facing sentence (no counts of leads from our own runs, no durations, no "fast"). Fixtures use invented text and `example.invalid` hosts only; no real person, no real company.
- No new CSP origin: the dock only calls `chatClient.ts`, which uses the engine origin already in `connect-src`; a `securitypolicyviolation` is a test failure. No string literal with a URL scheme anywhere under `app/scout/agent/**` (`verify-build-output.sh` reads hostnames out of the bundle).
- Untrusted text (answer text, claim text, source host, title, publisher, quote, step label, suggestions, notices) reaches the page only as a React text node; the words innerHTML-assign, dangerous-markup prop, eval and `new Function` do not appear in any file under `agent/**`, not even in a comment (the S1 grep is a plain text match). No `localStorage`, `sessionStorage`, `indexedDB` or `document.cookie` under `agent/**` (the dock's conversation is in memory and is gone on reload).
- `layout.tsx` and everything under `agent/**` stay static: none of the words cookies-call, headers-call, search-params-hook or searchParams appears in them (test `test_the_scout_pages_stay_static` greps and reads the build output).
- Evidence labels: **[M]** measured in the repo, **[A]** arithmetic, **[S]** starting value, **[U]** unmeasured. The pure logic of Tasks 1 and 2 and every fix marked "reviewed" was run in scratch trees on 2026-10-07 (see the reviewer's notes in the index); the browser gate has not run against the real Next server: every pixel value below is [S] until Task 8 measures it, and 700 ms, 2 s, 380 px, 48 px, 70 dvh are the spec's own starting values.
- Dummy secrets in tests are built at runtime (`"b" * 32`), never a quoted literal of 20 or more characters assigned to a name containing key, secret, token or password.
- Every safety row is mutation-checked by hand. **MUTATION PROCEDURE:** Apply the mutant with an exact-string `Edit` to a file this task itself created, run only the named test, see it RED for the stated reason, restore with the inverse `Edit`, run it again and see it GREEN, and record `seen red <date>: <mutation>` in the test docstring (node tests: a header comment). A SHARED file (`live.ts`, `engineClient.ts`, an `__init__.py` another plan created) is never mutated in place: copy `tools/checks/agent/` and the `frontend/src/app/scout` files it imports under the controller's scratch workspace with the same relative layout and run the test there. A test never seen red is not evidence. Every mutation row below targets a file FE0b itself creates, and a mutant must compile (`tsc` and `eslint` clean): a mutant that leaves an unused import or local fails the build instead of the named test, which is not a RED for the stated reason.
- **EXISTING FILES:** W1 edits exactly three existing files: `frontend/src/app/scout/live.ts` and `frontend/src/app/scout/engineClient.ts` (FE0a Tasks 2 and 3, announced first) and `tools/checks/README.md` (FE0a Task 14 Step 6, an exact-string Edit), plus one appended line in `backend/phiuto/knowledge/__init__.py`, a file K0a creates (K0 Task 4). FE0b edits no existing file at all (FE0a edits `live.ts`, `engineClient.ts` and `tools/checks/README.md`, K0 appends one line to a file K0a creates).
- Never provoke an identifier block (no live model is involved anywhere in this plan; the stub answers every request).
- Port and process hygiene: other sessions serve this repo's `.next` right now (`next dev -p 4123` and two `next-server` processes were running when this plan was written). Never kill a process you did not start (the run script verifies a pid is its own `npm run start` before it stops it), never use `lsof` to find a PID to kill (the shared browse daemon shares ports), never run `npm run build` in `frontend/` while a peer serves it. Task 0 builds in a private copy by default.
- The guard's bundle-host baseline is already red at HEAD for hosts that are not ours (`datacvr.virk.dk`, see index Review Focus 5). `tools/guard/build-output-hosts.txt` is NEVER edited here (the founder may re-baseline it later). The run script keeps its own record of the pre-existing hosts in `$WORK/known-hosts.txt`; our gate is "no host beyond that record".

## Interfaces consumed from fe0a (assumed names; the spec fixes only some of them, see SQ1)

From `agent/flags.ts`: `export const AGENT_OPEN: boolean` (spec section 2, row `flags.ts`).

From `agent/types.ts`: `export type AnswerAst` with fields `blocks: { text: string; claims: { text: string; status: "stated" | "inferred" | "unknown"; source_ids: string[]; quote?: string }[] }[]`, `suggestions: string[]`, `sources: { id: string; host: string; url: string; title: string; publisher: string; tier: "A" | "B" | "C" | "unreviewed" | "own"; cls: string; access: "read" | "reviewed" | "link_only" | "snippet" | "own"; fetched_at: string; published: string; stale: boolean; cited: boolean }[]`, `notices: string[]`, `lang: "sv" | "en"`, `partial?: boolean` (backend part section 3, answer frame; frontend 11). `export type Frame`: the union of the six frame kinds, each with `seq: number`.

From `agent/copy.ts` (spec section 10 strings): `export const COPY: { disclosure: string; capability: string; scope: string; data: string; starters: { front: readonly string[]; run: readonly string[] }; notConnected: string; cannotReach: string; unknownCode: string; notices: Readonly<Record<NoticeCode, string>>; chipNote: string; chipOffLine: string; stopped: string }` (`notices` is indexed by `NoticeCode`, not by `string`: index it with `code as NoticeCode` after an `Object.hasOwn` test). Also from `copy.ts`: `leftTodayText(n: number): string` ("At least N answers left today", and "No answers left today" at zero or below), `SCOUT_GONE` (the sentence `classifyFailure` returns for a 404 `not_found` with a scout sent) and `sentenceFor(code, detail)`. `starters.front` holds the four no-scout strings and `starters.run` the four run strings of frontend 10; `stopped` is "Stopped. Nothing further will run."; `chipNote` and `chipOffLine` are the two scout-context sentences of frontend 9 and 12.

From `agent/answer/inline.ts` (spec section 11, "linear scanner: text to closed AST"): `parseBody(text: string): { blocks: BodyBlock[]; shortened: boolean }` with `type BodyInline = { t: "text"; v: string } | { t: "br" } | { t: "strong"; c: BodyInline[] } | { t: "em"; c: BodyInline[] } | { t: "code"; v: string }` and `type BodyBlock = { t: "p"; c: BodyInline[] } | { t: "code"; v: string } | { t: "list"; ordered: boolean; items: BodyBlock[][] }`. It yields only those node kinds (no link, no image, no heading: a leading `#` becomes a bold paragraph), is linear, and sets `shortened` when it cut at its node or nesting bound. Everything else (`<`, `[`, `!`, `|`, raw HTML) comes back as `text`.

From `agent/chatClient.ts` (spec section 12): `postTurn(body: TurnBody, opts: { signal: AbortSignal }): Promise<EngineResult<Accepted>>` with `Accepted = { turn: string; mode: "front" | "scout" | "deep"; left_today: number | null; chat_open: boolean | null }` (fe0a's: a 202 missing a key is not rejected; `signal` is optional there), `classifyFailure(f: { status; code; message; retryAfter? }, scoutSent: boolean): TurnFailure` re-exported from `chatClient.ts` (`TurnFailure = { kind: "not_connected" | "scout_gone" | "limited" | "refused" | "unreachable" | "aborted" | "failed"; code: string; text: string; retryAfterS: number | null }`), (`EngineResult` and `EngineError` as in `engineClient.ts`: `{ ok: true; data }` or `{ ok: false; status; code; message; retryAfter? }`); `openTurnEvents(turn: string, handlers: { onFrame(frame: Frame): void; onEnd(status: "done" | "stopped" | "refused" | "limit" | "failed"): void; onConnection?(state: "connecting" | "open" | "retrying" | "closed"): void }, opts?: { after?: number }): { close(): void }` (same shape as `openEvents`; it reports `onEnd("failed")` itself after the 120 s wall clock or three failed reopens, and closes on the first `end`); `buildHistory(messages: readonly Message[], bound: string | null): { role: "user" | "assistant"; text: string }[]`; `newTurnId(): string` (22 base64url characters); `langHint(): "sv" | "en" | ""`; `assembleBody(input: TurnInput): Assembled` with `TurnInput = { message: string; history: readonly HistoryItem[]; bound: string | null; screen: Record<string, unknown>; actions: readonly string[]; lang: "sv" | "en" | ""; turnId: string }` and `Assembled = { ok: true; body: TurnBody } | { ok: false; reason: "empty" | "too_long" | "bad_scout" }` (the ONLY place a request body is built: the dock never writes a body by hand). `TurnBody = { message: string; turn_id: string; history: { role: "user" | "assistant"; text: string }[]; lang: "sv" | "en" | ""; scout?: string; screen?: Record<string, unknown>; actions?: string[] }`. From `agent/flags.ts`: `ANSWER_MAX_CHARS`, `SOURCES_MAX`, `QUOTE_MAX` (`marks.ts` imports these, it declares no copy), and from `agent/chatWire.ts`: `cutText(text, max)` (never ends inside a surrogate pair; `marks.ts` cuts quotes with it).

From `agent/machine.ts` (spec section 9 states; FE0 subset): `export type Phase = "empty" | "composing" | "working" | "reconnecting" | "answer" | "guiding" | "acting" | "stopped" | "refused" | "limited" | "failed"` (fe0a's; `guiding` and `acting` are not entered in FE0); `export type Message = { id: string; role: "user" | "assistant"; text: string; answer: AnswerAst | null; scoutTag: string | null }`; `export type StepRow = { tool: string; label: string; ok: boolean }`; `export type DockState = { visibility: "closed" | "open" | "collapsed"; phase: Phase; draft: string; unseen: "none" | "answer" | "answer_steps"; messages: Message[]; steps: StepRow[]; working: "checking" | "working" | "writing" | null; answer: AnswerAst | null; intent: IntentFrame | null; refusal: { code: string; text: string } | null; limit: { leftToday: number | null; retryAfterS: number | null } | null; failure: TurnFailure | null; leftToday: number | null; turn: string | null }` plus the act runtime's own fields (`actAllowed`, `paused`, `planRan`, `pending`), which this plan never reads; `export const INITIAL_STATE: DockState`; `export function reduce(state: DockState, event: DockEvent): DockState` with the `DockEvent` types this plan sends: `{ type: "open" }` | `{ type: "close" }` | `{ type: "send"; id: string; text: string; scoutTag: string | null }` | `{ type: "accepted"; turn: string; leftToday: number | null }` | `{ type: "frame"; frame: Frame }` | `{ type: "end"; status: EndStatus }` | `{ type: "post_failed"; failure: TurnFailure }` | `{ type: "stale" }` | `{ type: "reconnected" }` | `{ type: "stop" }` | `{ type: "draft"; text: string }` | `{ type: "limit_over" }`. `send` is ignored unless `visibility` is `"open"`, so the dock dispatches `open` and `close` as its `open` prop changes. Behaviour this plan relies on (pinned end to end by Tasks 5 to 7, not by a node test here): `send` appends the user message, clears `draft`, sets `phase: "working"`, clears `steps`/`failure`; a `status` frame sets `working`; a `step` frame appends a `StepRow`; an `answer` frame appends an assistant `Message` whose `text` is the claim texts joined by one space and whose `answer` is the frame; a `refusal` frame sets `refusal` ({ code, text }) and a `limit` frame sets `limit` ({ leftToday, retryAfterS }) and `leftToday`; `end` maps `done` to `answer`, `refused` to `refused`, `limit` to `limited`, `stopped` to `stopped`, `failed` to `failed` (a reply message is appended for `answer`, `refused` and a `limit` that followed an answer); `post_failed` returns the just-sent message to the composer only when the composer is empty (otherwise the message stays in the transcript; FE0a A4-03) and sets `phase` from `failure.kind`: `limited` (also keeps `failure`, so the server's sentence shows), `refused` (sets `refusal`), `aborted` (ignored), else `failed` with `failure`; `stop` sets `stopped`; `stale` sets `reconnecting`, `reconnected` returns to `working`; `draft` sets the draft and moves `refused`/`stopped`/`answer`/`failed` to `composing`; `limit_over` moves `limited` to `empty` (or `composing` with a draft).

## Review Focus

Five inputs the spec implies and no obvious test covers, most likely to bite a real user first. Each names the input, the behaviour a reasonable person expects, and the pinning test.

1. **A visitor on a 320 px phone pastes or receives one very long unbroken string** (a 400-character token-like word in an answer, a long source host). Expect the answer to wrap inside the sheet, no horizontal scroll of the page or the dock. Pinned in Task 8 by `test_no_horizontal_scroll_at_every_width` (the long-answer fixture is queued at every width).
2. **A visitor closes the dock while a turn is still working, then comes back.** Expect the turn to finish unseen, the launcher to read "Phiuto has an answer", the dock to open on the finished answer with focus in the composer, and nothing to have been announced over their page meanwhile. Pinned in Task 7 by `test_closing_while_working_leaves_an_answer_waiting`.
3. **A visitor double-clicks Send, or presses Enter twice, on a slow network.** Expect exactly one POST and one user message (single flight), and the draft not duplicated. Pinned in Task 5 by `test_ask_and_answer_one_post_per_press` (a double-click and a second Enter).
4. **A visitor reloads the page after a conversation, or checks what the page stored.** Expect an empty conversation with the disclosure shown again and no storage, cookie or IndexedDB written by the dock (the site's own delete-token key may exist only after a scout is started). Pinned in Task 6 by `test_marks_follow_the_servers_status_and_nothing_is_stored` (reload at its end) and in Task 9 by the storage comparison that tolerates only the site's own key.
5. **A visitor opens the phone menu (or any modal) while the dock is open, then presses Escape.** Expect the page behind a modal to be inert including the dock, Escape to close only the menu or dialog, and the dock to stay open and usable afterwards. Pinned in Task 9 by `test_the_nav_sheet_and_a_modal_make_the_dock_inert_and_escape_closes_only_them`.

## File map

New files only (nothing existing is edited). Paths under `frontend/src/app/scout/` unless stated.

| File | Responsibility |
|---|---|
| `layout.tsx` | Static server layout: `{children}` then `<AgentMount />`; no dynamic API |
| `agent/AgentMount.tsx` | Client: `AGENT_OPEN` check, launcher at once, lazy `import()` of the dock on first open, portal host in `document.body`, `data-agent-open` on `<html>`, focus return |
| `agent/Launcher.tsx` | The "Ask Phiuto" button plus the static Tier 0 layout `<style>` block |
| `agent/dockShared.ts` (P) | `DOCK_ID`, `LAYOUT_CSS` (no `>`, quote or ampersand characters), `DockProps`, `DockSignal` |
| `agent/AgentDock.tsx` | Task 4: a placeholder (landmark plus `DOCK_MARKER`); Task 5 replaces it with the panel: head, scout chip, empty state, transcript, work log, status, alert, composer; controller (send through `assembleBody`, stop, Esc, focus, signal, scroll); `DOCK_MARKER` |
| `agent/Transcript.tsx` | `role="log"` conversation; each message one node |
| `agent/Composer.tsx` | Form: textarea, Stop (while working), Send |
| `agent/StepCard.tsx` | The work log (real step frames, non-live list) and the throttled polite region |
| `agent/answer/Answer.tsx` | Closed-AST renderer: claims with `Mark`, "Couldn't verify", sources, suggestions, notices |
| `agent/answer/marks.ts` (P) | Pure: `judgeClaim`, `sourceWords`, `hostMatches`, `footerLine`, `bounded` (limits imported from `flags.ts`, quotes cut with `cutText`) |
| `agent/labels.ts` (P) | Pure: chrome strings the copy deck does not hold, `explain`, `isNotConnected`, `stepKind`, `noticeText` (the count sentence is `copy.ts`'s `leftTodayText`) |
| `agent/scoutId.ts` | Hook `useScoutRoute()`: route class and the share link's id from the fragment |
| `tools/checks/agent/marks.test.ts` | Node test for `marks.ts` (S3 logic, S2 host rule, bounds) |
| `tools/checks/agent/labels.test.ts` | Node test for `labels.ts` (no code renders raw, closed maps) |
| `backend/tests/test_agent_browser.py` | The FE0 browser gate: stub engine (a facade over BE0's `wire`), session helper, S16/S17/S18/S19 and BR1 to BR4, BR7, BR9, BR11, plus the corpus-URL and Swedish-answer renderer tests, the single-flight, Stop-closes-the-stream, count-only-limit, closed-dock, scroll, short-viewport and chunk-failure tests |
| `${TMPDIR:-/tmp}/phiuto-e2e.sh` (outside the repo) | Build, serve and test runner of Task 0 |

## Task 0: Preflight, announcement and the run script (a CONTROLLER task)

**Who runs it:** the controller, not an implementer subagent: Step 2 sends messages to peer sessions and waits for their answer, and Step 3a records the build baseline. The controller pastes the acknowledgement (or the founder's written word) and the recorded host list into the dispatch of Task 4.

**Files:** Create `${TMPDIR:-/tmp}/phiuto-e2e.sh` (outside the repo, not committed, not part of the product). Modify nothing in the repository. The script manages scratch of its own: it may `rm` and `rsync --delete` only inside its own `$WORK` directory (`${TMPDIR:-/tmp}/phiuto-e2e`), never a repository path.

**Interfaces:** Produces the commands every later task calls: `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" on | off | plain | down | clean | engines | pytest <pytest args>`.

- [ ] **Step 1: Preflight, read-only.** Run `ps -axo pid,command | grep -E "next (dev|start)|next-server" | grep -v grep` and `git status --short frontend/src/app/scout/layout.tsx frontend/src/app/scout/agent`. Run both from the repository root (`cd "$(git rev-parse --show-toplevel)"`). Expect the status command to print nothing (both paths are new). If the `ps` command prints a process, it is a peer's: do NOT build in `frontend/` (Task 0 Step 3 builds in a private copy, which is safe), do NOT kill anything. Check that fe0a's files exist: `ls frontend/src/app/scout/agent/` must list `flags.ts types.ts copy.ts machine.ts chatClient.ts` and `answer/inline.ts`; if not, stop and report: this plan builds on them.

- [ ] **Step 2: Announce before the first edit under `app/scout/`.** Send (SendMessage to the onboarding session, phiuto-83 / 60c24a37; if ListAgents shows it not running, the founder's written word replaces its acknowledgement, per the master section 9 protocol), with the security session (1f41149e) and design session (phiuto-df, 73896952) copied for information:

  > phiuto-9e (FE0b): we are adding ONE new file in your tree, `frontend/src/app/scout/layout.tsx` (a static server layout: `{children}` then `<AgentMount />`; no cookies, headers or searchParams), and a new directory `frontend/src/app/scout/agent/` (all new). We edit none of your files: `ScoutEntry.tsx`, `ScoutRun.tsx`, `page.tsx`, `run/page.tsx`, `ui.tsx`, `Nav.tsx` and `globals.css` are untouched. The dock is dark: it mounts only when `NEXT_PUBLIC_AGENT=on`. Effects you may notice with the flag on: a launcher button in the page, a footer-height body padding below 1200 px, and `html[data-agent-open]` plus a margin-right on `main` and `footer` at 1200 px and up while the dock is open. Tell us if a `layout.tsx` in `app/scout/` collides with anything you plan (for example a route-group move). We wait for your acknowledgement or the founder's word before the first file is written.

  Expected: an acknowledgement, a stated freeze, or the founder's written word. Without one, do not start Task 4 (Tasks 1 to 3 touch no file under `app/scout/` except `agent/answer/marks.ts`, `agent/labels.ts` and `agent/scoutId.ts`, which are inside the new `agent/` directory; they wait too).

- [ ] **Step 3: Write the run script** to `${TMPDIR:-/tmp}/phiuto-e2e.sh` (outside the repo). Why a private copy: `.next` is shared, `next build` rewrites it under a peer's running server, and the flag is inlined at build time, so a flag-on build must never replace what a peer serves. The default tree is a private copy of `frontend/` (sources synced with rsync, `node_modules` an APFS copy-on-write clone (`cp -cR`), never a symlink); `PHIUTO_E2E_TREE=inplace` builds in `frontend/` itself and is allowed only when the Step 1 `ps` printed nothing.

```sh
#!/bin/sh
# phiuto-e2e.sh on|off|plain|down|pytest <args>      (kept outside the repo)
#   on     build WITH NEXT_PUBLIC_AGENT=on, verify the build output, serve on $PORT
#   off    build WITHOUT the flag but with the same engine and privacy variables (so only the flag differs), serve
#   plain  build with no NEXT_PUBLIC_* at all (the normal build), no serve; RECORDS the guard's pre-existing hosts
#   down   stop the server this script started (and only that one)
#   pytest run backend/tests/test_agent_browser.py against what is served
# Run it from inside the repository (it asks git for the root). It deletes only inside its own $WORK directory.
set -eu
ROOT="$(git rev-parse --show-toplevel)"
WORK="${TMPDIR:-/tmp}/phiuto-e2e"
PORT="${PHIUTO_E2E_PORT:-3100}"
MODE="${PHIUTO_E2E_TREE:-copy}"
export NEXT_TELEMETRY_DISABLED=1
# localhost, not 127.0.0.1: verify-build-output.sh flags a raw IP in the bundle; the privacy host is one the baseline already lists
ENVV="NEXT_PUBLIC_ENGINE_URL=http://localhost:8099 NEXT_PUBLIC_PRIVACY_URL=https://github.com/site/privacy"
mkdir -p "$WORK"
if [ "$MODE" = inplace ]; then FRONT="$ROOT/frontend"; else FRONT="$WORK/tree/frontend"; fi

# verify-build-output.sh is already red at HEAD for hosts that are not ours (index Review Focus 5). tools/guard/build-output-hosts.txt
# is never edited; our gate is "no host beyond the set a build WITHOUT our files shows": `plain` records it once, every other run compares.
verify() {   # verify [record]; run from $FRONT right after a build
  known="$WORK/known-hosts.txt"
  if out="$(sh ../tools/guard/verify-build-output.sh 2>&1)"; then
    echo "$out"; [ "${1:-}" = record ] && : > "$known"; return 0
  fi
  new="$(printf '%s\n' "$out" | sed -n 's/^  + //p' | LC_ALL=C sort -u)"
  [ -n "$new" ] || { echo "$out"; return 1; }          # a failure that names no host (no .next/static) is not excusable
  if [ "${1:-}" = record ]; then printf '%s\n' "$new" > "$known"; echo "verify: recorded $(wc -l < "$known" | tr -d ' ') pre-existing host(s): $(echo $new)"; return 0; fi
  [ -f "$known" ] || { echo "verify: no recorded set: run 'phiuto-e2e.sh plain' once before any file of Task 4 exists"; return 1; }
  extra="$(printf '%s\n' "$new" | LC_ALL=C comm -13 "$known" -)"
  [ -z "$extra" ] || { echo "verify: FAIL - host(s) beyond the recorded set: $extra"; return 1; }
  echo "verify: ok beyond the recorded set"
}
sync_tree() {
  [ "$MODE" = inplace ] && return 0
  mkdir -p "$WORK/tree/tools/guard" "$FRONT"
  # --delete acts only inside $FRONT, under $WORK; .env files are not copied (a developer's .env.local must not flip a flag)
  rsync -a --delete --exclude .next --exclude node_modules --exclude '.env*' "$ROOT/frontend/" "$FRONT/"
  cp "$ROOT/tools/guard/verify-build-output.sh" "$ROOT/tools/guard/build-output-hosts.txt" "$WORK/tree/tools/guard/"
  # a copy-on-write clone (APFS), never a symlink: nothing can write through to the repository's node_modules
  [ -d "$FRONT/node_modules" ] || cp -cR "$ROOT/frontend/node_modules" "$FRONT/node_modules"
}
down() {
  [ -f "$WORK/site.pid" ] || return 0
  pid="$(cat "$WORK/site.pid")"
  # only a process that is an `npm run start` is ours; a stale pid file never kills a stranger
  if ps -p "$pid" -o command= 2>/dev/null | grep -q "npm run start"; then
    pkill -P "$pid" 2>/dev/null || true
    kill "$pid" 2>/dev/null || true
  fi
  rm -f "$WORK/site.pid"          # our own pid file, inside $WORK
}
up() {
  down
  # any answer on the port, even an error page, means it is not ours
  if nc -z 127.0.0.1 "$PORT" 2>/dev/null; then echo "port $PORT is busy: not ours, not touching it"; exit 1; fi
  sync_tree
  if [ "$1" = on ]; then FLAG="NEXT_PUBLIC_AGENT=on"; else FLAG="NEXT_PUBLIC_AGENT="; fi
  (cd "$FRONT" && env $ENVV $FLAG npm run build && verify)
  (cd "$FRONT" && nohup npm run start -- -p "$PORT" > "$WORK/site.log" 2>&1 & echo $! > "$WORK/site.pid")
  curl -sf --retry 60 --retry-connrefused --retry-delay 1 -o /dev/null "http://127.0.0.1:$PORT/scout"
}
case "${1:-}" in
  on|off) up "$1" ;;
  plain) sync_tree; (cd "$FRONT" && npm run build && verify record) ;;
  down) down ;;
  clean) down; rm -rf "$WORK/tree" ;;          # scratch of this script only, under $WORK
  engines) cd "$ROOT/backend" && uv run python -B -c 'import sys
from playwright.sync_api import sync_playwright
ok, down = [], []
with sync_playwright() as p:
    for name in ("chromium", "firefox", "webkit"):
        try:
            getattr(p, name).launch(headless=True).close(); ok.append(name)
        except Exception:
            down.append(name)
print(",".join(ok)); print("unrun (cannot launch, never installed here): " + (",".join(down) or "none"), file=sys.stderr)' ;;
  pytest) shift; ENG="${PHIUTO_E2E_ENGINES:-$(sh "$0" engines)}"; echo "browser engines under test: $ENG"
          (cd "$ROOT/backend" && PHIUTO_E2E_ENGINES="$ENG" PHIUTO_E2E_SITE="http://127.0.0.1:$PORT" PHIUTO_E2E_FRONTEND="$FRONT" \
            uv run pytest tests/test_agent_browser.py -o addopts="" -p no:warnings -v -rs "$@") ;;
  *) echo "usage: phiuto-e2e.sh on|off|plain|down|clean|engines|pytest <args>"; exit 2 ;;
esac
```

  Run `sh -n "${TMPDIR:-/tmp}/phiuto-e2e.sh"`. Expected: no output (syntax ok). Then `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" engines`: it prints the engines that launch today (checked 2026-10-07 with Playwright 1.62.0: `chromium,firefox,webkit`) on stdout and the ones that cannot launch on stderr. It never installs a browser; an engine that cannot launch is reported as unrun in the gate message (Task 10 Step 7).

- [ ] **Step 3a: Record the guard's pre-existing hosts, now, before any file of Task 4 exists.** `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" plain`. Expected: `verify: recorded N pre-existing host(s): ...` (or `verify-build-output: ok` if the founder has re-baselined). Write the list into the Checkpoint. Never edit `tools/guard/build-output-hosts.txt`.

- [ ] **Step 4: Checkpoint.** Report to the founder: which tree mode will be used (copy unless Step 1 printed nothing), that the announcement was sent and what came back, the recorded host list, the engines that launch, and that no repository file has been touched yet. Never stage or commit.

## Task 1: `answer/marks.ts`, the pure rules behind every mark (S3, S2 host rule, bounds)

**Files:**
- Create: `frontend/src/app/scout/agent/answer/marks.ts`
- Create (test): `tools/checks/agent/marks.test.ts`

**Interfaces:**
- Consumes: `type AnswerAst` from `../types.ts` (fe0a), type-only, erased at run time so `node --test` never loads `types.ts`.
- Produces (Answer.tsx and the node test use exactly these): `type AnswerClaim`, `type AnswerSource`, `type Verdict = "checked" | "inferred" | "plain" | "unverified"`, `type Judged = { verdict: Verdict; ownGuide: boolean }`, `judgeClaim(claim: AnswerClaim, byId: ReadonlyMap<string, AnswerSource>): Judged`, `sourceWords(source: AnswerSource): { tier: string; access: string }`, `hostMatches(url: string, host: string): boolean`, `footerLine(judged: readonly Judged[]): string`, `bounded(answer: AnswerAst): { answer: AnswerAst; shortened: boolean }`, constants `CHECKED_LINE`, `OWN_GUIDE_LINE`. Consumes `ANSWER_MAX_CHARS`, `SOURCES_MAX`, `QUOTE_MAX` from `../flags.ts` and `cutText` from `../chatWire.ts` (both fe0a; `marks.ts` imports with the explicit `.ts` suffix and declares no limit of its own).

The rule (frontend spec 11): the status comes from the frame only, never from text. A `stated` claim is downgraded to `inferred`, never upgraded, when any of its source ids does not resolve to a source of this answer, when none of its sources is `cited` with access `read`, `reviewed` or `own`, or when any of its sources has tier `unreviewed` (also when co-cited with a verified one). After that it draws `check` only when a source has access `read` or `reviewed`, or the id is `own:scout`; a claim whose sources are all `own:<entry>` is unmarked prose ("Phiuto's guide"). `inferred` with at least one source id draws `infer`; with none it is plain.

- [ ] **Step 1: Write the failing test** `tools/checks/agent/marks.test.ts`:

```ts
// Rules of the claim marks (frontend spec 11, test S3) and the source-link host rule (S2).
// Run from the repo root: node --test tools/checks/agent/marks.test.ts
// Mutations that must turn it red (record each as "// seen red 2026-10-06: <mutant>" below when seen):
//   A drop the unresolved-id downgrade; B drop the tier "unreviewed" clause; C map access "own" to a check;
//   D derive a mark from the claim text; E drop the `cited` condition; F drop the `reviewed` access from the public-source test.
import { test } from "node:test";
import assert from "node:assert/strict";

// the limits are FE0a's (flags.ts): marks.ts declares no copy of them
import { ANSWER_MAX_CHARS as MAX_ANSWER_CHARS, QUOTE_MAX as MAX_QUOTE_CHARS, SOURCES_MAX as MAX_SOURCES } from "../../../frontend/src/app/scout/agent/flags.ts";
import {
  CHECKED_LINE,
  OWN_GUIDE_LINE,
  bounded,
  footerLine,
  hostMatches,
  judgeClaim,
  sourceWords,
} from "../../../frontend/src/app/scout/agent/answer/marks.ts";

const source = (over: Record<string, unknown> & { id: string }) =>
  ({
    host: "stats.example.invalid",
    url: "https://stats.example.invalid/report",
    title: "Annual report",
    publisher: "Example office",
    tier: "A",
    cls: "official",
    access: "read",
    fetched_at: "2026-10-01",
    published: "2026-09-01",
    stale: false,
    cited: true,
    ...over,
  }) as never;
const claim = (status: string, source_ids: string[], text = "A sentence.") => ({ text, status, source_ids }) as never;
const table = (...sources: never[]) => new Map(sources.map((s: { id: string }) => [s.id, s])) as never;

const S1 = source({ id: "s1" });
const OWN_GUIDE = source({ id: "own:handbook-1", host: "", url: "", tier: "own", cls: "own", access: "own" });
const OWN_SCOUT = source({ id: "own:scout", host: "", url: "", tier: "own", cls: "own", access: "own" });

test("a stated claim with a cited, read source of a reviewed tier is checked", () => {
  assert.deepEqual(judgeClaim(claim("stated", ["s1"]), table(S1)), { verdict: "checked", ownGuide: false });
});

test("a stated claim with an id that does not resolve is downgraded, also beside one that does", () => {
  assert.equal(judgeClaim(claim("stated", ["zz"]), table(S1)).verdict, "inferred");
  assert.equal(judgeClaim(claim("stated", ["s1", "nope"]), table(S1)).verdict, "inferred"); // mutant A: checked
});

test("a source of tier unreviewed can never earn Checked, even co-cited with a verified one", () => {
  const blog = source({ id: "s2", tier: "unreviewed" });
  assert.equal(judgeClaim(claim("stated", ["s2"]), table(blog)).verdict, "inferred");
  assert.equal(judgeClaim(claim("stated", ["s1", "s2"]), table(S1, blog)).verdict, "inferred"); // mutant B: checked
});

test("a source that was not cited, or that was only a snippet or a link, never supports Checked", () => {
  assert.equal(judgeClaim(claim("stated", ["s3"]), table(source({ id: "s3", cited: false }))).verdict, "inferred"); // mutant E: checked
  assert.equal(judgeClaim(claim("stated", ["s4"]), table(source({ id: "s4", access: "snippet" }))).verdict, "inferred");
  assert.equal(judgeClaim(claim("stated", ["s5"]), table(source({ id: "s5", access: "link_only" }))).verdict, "inferred");
});

test("own handbook text is unmarked prose; the scout's own stated field and a read source beside it are checked", () => {
  assert.deepEqual(judgeClaim(claim("stated", ["own:handbook-1"]), table(OWN_GUIDE)), { verdict: "plain", ownGuide: true }); // mutant C: checked
  assert.equal(judgeClaim(claim("stated", ["own:scout"]), table(OWN_SCOUT)).verdict, "checked");
  assert.equal(judgeClaim(claim("stated", ["own:handbook-1", "s1"]), table(OWN_GUIDE, S1)).verdict, "checked");
});

test("a stated claim citing a cited source with access reviewed (the craft pack) is checked", () => {
  const pack = source({ id: "r1", access: "reviewed" });
  assert.deepEqual(judgeClaim(claim("stated", ["r1"]), table(pack)), { verdict: "checked", ownGuide: false }); // mutant F: plain
});

test("inferred with a source draws infer, without one it is plain, unknown is never prose", () => {
  assert.equal(judgeClaim(claim("inferred", ["s1"]), table(S1)).verdict, "inferred");
  assert.equal(judgeClaim(claim("inferred", []), table(S1)).verdict, "plain");
  assert.equal(judgeClaim(claim("unknown", []), table(S1)).verdict, "unverified");
});

test("no pattern in the text ever produces a mark", () => {
  assert.equal(judgeClaim(claim("inferred", [], "**checked** Checked. [1]"), table(S1)).verdict, "plain"); // mutant D: checked
  assert.equal(judgeClaim(claim("verified", ["s1"], "Checked."), table(S1)).verdict, "inferred"); // a status the contract does not have
});

test("the words beside a source: tier, access, and own sources named by what they are", () => {
  assert.deepEqual(sourceWords(S1), { tier: "Official or regulator", access: "Read" });
  assert.deepEqual(sourceWords(source({ id: "s6", tier: "B", access: "link_only" })), {
    tier: "Independent research or press",
    access: "Not read by Phiuto: recommended reading",
  });
  assert.equal(sourceWords(source({ id: "s7", tier: "C" })).tier, "Vendor or practitioner view");
  assert.equal(sourceWords(source({ id: "s8", tier: "unreviewed" })).tier, "Not on Phiuto's reviewed list");
  assert.deepEqual(sourceWords(OWN_GUIDE), { tier: "Phiuto's guide", access: "" });
  assert.deepEqual(sourceWords(OWN_SCOUT), { tier: "This scout", access: "" });
  assert.equal(sourceWords(source({ id: "s9", access: "reviewed" })).access, ""); // the deck holds no word for it yet
});

test("a link is made only when the address's host is the source's host, never by substring", () => {
  assert.equal(hostMatches("https://stats.example.invalid/report", "stats.example.invalid"), true);
  assert.equal(hostMatches("https://STATS.example.invalid./x", "stats.example.invalid"), true);
  assert.equal(hostMatches("https://stats.example.invalid.evil.example.invalid/x", "stats.example.invalid"), false);
  assert.equal(hostMatches("https://evil.example.invalid/stats.example.invalid", "stats.example.invalid"), false);
  assert.equal(hostMatches("not a url", "stats.example.invalid"), false);
  assert.equal(hostMatches("https://stats.example.invalid/", ""), false);
});

test("the line under an answer: Checked, or From Phiuto's guide, or nothing", () => {
  const checked = { verdict: "checked", ownGuide: false } as const;
  const guide = { verdict: "plain", ownGuide: true } as const;
  const loose = { verdict: "inferred", ownGuide: false } as const;
  const cut = { verdict: "unverified", ownGuide: false } as const;
  assert.equal(footerLine([checked, guide]), CHECKED_LINE);
  assert.equal(footerLine([guide, guide, cut]), OWN_GUIDE_LINE);
  assert.equal(footerLine([guide, loose]), "");
  assert.equal(footerLine([cut]), "");
  assert.equal(footerLine([]), "");
});

test("an answer over its bounds is cut and says so; one inside them is returned as it is", () => {
  const one = { text: "x", claims: [{ text: "x".repeat(6000), status: "inferred", source_ids: [] }] };
  const big = { blocks: [one, one, one], suggestions: [], sources: [], notices: [], lang: "en" } as never as { blocks: unknown[]; sources: unknown[] };
  const cut = bounded(big as never);
  assert.equal(cut.shortened, true);
  assert.equal(cut.answer.blocks.length, 2);
  assert.ok(2 * 6000 <= MAX_ANSWER_CHARS && 3 * 6000 > MAX_ANSWER_CHARS);

  const many = { blocks: [], suggestions: [], notices: [], lang: "en", sources: Array.from({ length: MAX_SOURCES + 1 }, (_, i) => source({ id: `s${i}` })) } as never;
  const trimmed = bounded(many);
  assert.equal(trimmed.shortened, true);
  assert.equal(trimmed.answer.sources.length, MAX_SOURCES);

  const quoted = { blocks: [{ text: "q", claims: [{ text: "q", status: "stated", source_ids: ["s1"], quote: "q".repeat(MAX_QUOTE_CHARS + 50) }] }], suggestions: [], notices: [], lang: "en", sources: [S1] } as never;
  const short = bounded(quoted);
  assert.equal(short.answer.blocks[0].claims[0].quote?.length, MAX_QUOTE_CHARS);
  assert.equal(short.shortened, true);

  const small = { blocks: [{ text: "a", claims: [{ text: "a", status: "inferred", source_ids: [] }] }], suggestions: [], notices: [], lang: "en", sources: [S1] } as never;
  const same = bounded(small);
  assert.equal(same.shortened, false);
  assert.deepEqual(same.answer, small);
});
```

- [ ] **Step 2: Stub, then see it fail.** Create `frontend/src/app/scout/agent/answer/marks.ts` first with the names of the Interfaces block, each body `throw new Error("not implemented")` (`import type { AnswerAst } from "../types.ts";` plus the exported types, `CHECKED_LINE` and `OWN_GUIDE_LINE` as empty strings). From the repo root: `node --test tools/checks/agent/marks.test.ts`. Expected: every test fails with `Error: not implemented` (the claimed reason: no logic yet, no import error). If node reports it cannot strip types, check `node --version` (24.x or 25.x needed; the repo pins 24.x, so this is also the FE0 check that `node --test file.ts` works on 24, spec 17).

- [ ] **Step 3: Implement** `frontend/src/app/scout/agent/answer/marks.ts`:

```ts
/**
 * What a claim in an answer is drawn as, decided from the server's own status and the sources of
 * this answer and from nothing else (frontend spec 11). Pure: no React, no DOM, so `node --test`
 * loads it; a type-only import keeps `types.ts` out of that load.
 *
 * The status is read from the frame, never from text. A `stated` claim is downgraded to
 * `inferred` and never upgraded: when an id does not resolve to a source of this answer, when no
 * source was cited with access read, reviewed or own, or when any source is of tier `unreviewed`
 * (a page off Phiuto's reviewed list earns no Checked however exact its quote). Pencil blue means
 * "checked against a public source" (DESIGN.md, One Meaning Rule), so after that only a source
 * with access read or reviewed, or the scout's own stated field, draws it; a claim whose sources
 * are all `own:<entry>` is Phiuto's own reviewed text and renders as unmarked prose.
 */
import { cutText } from "../chatWire.ts";
import { ANSWER_MAX_CHARS, QUOTE_MAX, SOURCES_MAX } from "../flags.ts";
import type { AnswerAst } from "../types.ts";

export type AnswerClaim = AnswerAst["blocks"][number]["claims"][number];
export type AnswerSource = AnswerAst["sources"][number];

/** `plain` is a sentence with no mark: a connective reading, or Phiuto's own guide. */
export type Verdict = "checked" | "inferred" | "plain" | "unverified";
export type Judged = { verdict: Verdict; ownGuide: boolean };

export const CHECKED_LINE =
  "Checked sentences come from a source named beside them: a page or dataset Phiuto read, or a page its reviewers read and dated.";
export const OWN_GUIDE_LINE = "From Phiuto's guide.";

// The bounds (16 KiB of text, 20 sources, 300 characters of a quote) are fe0a's `flags.ts`; there is no copy here.

const READ_ACCESS = new Set(["read", "reviewed", "own"]);

export function judgeClaim(claim: AnswerClaim, byId: ReadonlyMap<string, AnswerSource>): Judged {
  if (claim.status === "unknown") return { verdict: "unverified", ownGuide: false };
  const inferred: Judged = { verdict: claim.source_ids.length > 0 ? "inferred" : "plain", ownGuide: false };
  if (claim.status !== "stated") return inferred;
  const cited = claim.source_ids.map((id) => byId.get(id));
  const known = cited.filter((s): s is AnswerSource => s !== undefined);
  if (known.length === 0 || known.length !== cited.length) return inferred;
  if (known.some((s) => s.tier === "unreviewed")) return inferred;
  if (!known.some((s) => s.cited && READ_ACCESS.has(s.access))) return inferred;
  const publicly = known.some((s) => s.access === "read" || s.access === "reviewed");
  if (publicly || known.some((s) => s.id === "own:scout")) return { verdict: "checked", ownGuide: false };
  return { verdict: "plain", ownGuide: true };
}

const TIER_WORDS: Readonly<Record<string, string>> = {
  A: "Official or regulator",
  B: "Independent research or press",
  C: "Vendor or practitioner view",
  unreviewed: "Not on Phiuto's reviewed list",
};

/** Tier and access words for a source row. `reviewed` has no access word yet (frontend 11, copy gap). */
export function sourceWords(source: AnswerSource): { tier: string; access: string } {
  if (source.tier === "own" || source.access === "own") {
    return { tier: source.id === "own:scout" ? "This scout" : "Phiuto's guide", access: "" };
  }
  const access =
    source.access === "read"
      ? "Read"
      : source.access === "link_only" || source.access === "snippet"
        ? "Not read by Phiuto: recommended reading"
        : "";
  return { tier: TIER_WORDS[source.tier] ?? "", access };
}

/** A link is made only from an address whose host IS the source's host: equal, never a substring. */
export function hostMatches(url: string, host: string): boolean {
  try {
    return new URL(url).hostname.toLowerCase().replace(/\.$/, "") === host.trim().toLowerCase().replace(/\.$/, "") && host.trim() !== "";
  } catch {
    return false;
  }
}

/** The one line under an answer: what Checked means, or that the text is Phiuto's own guide, or nothing to explain. */
export function footerLine(judged: readonly Judged[]): string {
  if (judged.some((j) => j.verdict === "checked")) return CHECKED_LINE;
  const prose = judged.filter((j) => j.verdict !== "unverified");
  return prose.length > 0 && prose.every((j) => j.ownGuide) ? OWN_GUIDE_LINE : "";
}

/** Cuts an answer at its bounds (the caller says "Shortened."). Nothing is rewritten inside the bounds. */
export function bounded(answer: AnswerAst): { answer: AnswerAst; shortened: boolean } {
  let shortened = false;
  let used = 0;
  const blocks: AnswerAst["blocks"] = [];
  for (const block of answer.blocks) {
    const size = block.claims.length > 0 ? block.claims.reduce((n, c) => n + c.text.length, 0) : block.text.length;
    if (used + size > ANSWER_MAX_CHARS) {
      shortened = true;
      break;
    }
    used += size;
    const claims = block.claims.map((c) => {
      if (c.quote === undefined || c.quote.length <= QUOTE_MAX) return c;
      shortened = true;
      return { ...c, quote: cutText(c.quote, QUOTE_MAX) };
    });
    blocks.push({ ...block, claims });
  }
  const sources = answer.sources.length > SOURCES_MAX ? answer.sources.slice(0, SOURCES_MAX) : answer.sources;
  if (sources !== answer.sources) shortened = true;
  return { answer: { ...answer, blocks, sources }, shortened };
}
```

- [ ] **Step 4: Run and expect pass.** `node --test tools/checks/agent/marks.test.ts`. Expected: `# pass 12`, `# fail 0` (the stub is replaced by this implementation first). If `assert.deepEqual(same.answer, small)` fails, `bounded` rewrote something inside the bounds: fix `bounded`, not the test.

- [ ] **Step 5: Mutation A (unresolved id).** Edit `marks.ts`: replace `  if (known.length === 0 || known.length !== cited.length) return inferred;` with `  if (known.length === 0) return inferred;`. Run `node --test tools/checks/agent/marks.test.ts`; expect RED in "a stated claim with an id that does not resolve...". Restore with the inverse Edit.
- [ ] **Step 6: Mutation B (tier clause).** Replace `  if (known.some((s) => s.tier === "unreviewed")) return inferred;\n` with an empty string (delete the line). Expect RED in "a source of tier unreviewed...". Restore.
- [ ] **Step 7: Mutation C (own maps to a check).** Replace `known.some((s) => s.access === "read" || s.access === "reviewed")` with `known.some((s) => s.access === "read" || s.access === "reviewed" || s.access === "own")`. Expect RED in "own handbook text is unmarked prose...". Restore.
- [ ] **Step 8: Mutation D (mark from text).** Insert as the first line of `judgeClaim`'s body: `  if (/checked/i.test(claim.text)) return { verdict: "checked", ownGuide: false };`. Expect RED in "no pattern in the text ever produces a mark". Remove it with the inverse Edit.
- [ ] **Step 9: Mutation E (cited).** Replace `s.cited && READ_ACCESS.has(s.access)` with `READ_ACCESS.has(s.access)`. Expect RED in "a source that was not cited...". Restore. Then add the five lines `// seen red 2026-10-06: <mutant letter and one-line description>` to the header of `marks.test.ts`, and run the whole file once more: `# pass 12`. (Each mutation A to F: apply, see RED, restore, run again and see GREEN, per the MUTATION PROCEDURE.)
- [ ] **Step 9b: Mutation F (reviewed).** Replace `known.some((s) => s.access === "read" || s.access === "reviewed")` with `known.some((s) => s.access === "read")`. Expect RED in "a stated claim citing a cited source with access reviewed...". Restore, GREEN.
- [ ] **Step 9a: Property test.** Create `tools/checks/agent/marks.property.test.ts` (seeded, no clock, no randomness beyond the fixed seed; run by the reviewer 2026-10-07: 3 pass):

```ts
// Seeded property test for marks.ts: totality, bounds, idempotence, no mutation, the downgrade-only rule.
import { test } from "node:test";
import assert from "node:assert/strict";
import { ANSWER_MAX_CHARS, QUOTE_MAX, SOURCES_MAX } from "../../../frontend/src/app/scout/agent/flags.ts";
import { bounded, footerLine, hostMatches, judgeClaim } from "../../../frontend/src/app/scout/agent/answer/marks.ts";

let seed = 20261006;
const rnd = (): number => ((seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 2 ** 32);
const pick = <T,>(xs: readonly T[]): T => xs[Math.floor(rnd() * xs.length)] as T;
const text = (n: number): string => "x".repeat(Math.floor(rnd() * n));
const deepFreeze = <T,>(v: T): T => { if (v && typeof v === "object") { Object.values(v).forEach(deepFreeze); Object.freeze(v); } return v; };

const genSource = (i: number) => ({ id: pick([`s${i}`, `s${i}`, "own:scout", `own:h${i}`]), host: pick(["a.example.invalid", "", "B.EXAMPLE.invalid."]),
  url: pick(["https://a.example.invalid/x", "", "javascript:1", "not a url"]), title: text(30), publisher: text(10), tier: pick(["A", "B", "C", "unreviewed", "own", "weird"]),
  cls: "c", access: pick(["read", "reviewed", "link_only", "snippet", "own", "weird"]), fetched_at: "2026-10-01", published: "", stale: false, cited: rnd() < 0.7 });
const genClaim = (ids: string[]) => ({ text: text(rnd() < 0.05 ? 9000 : 200), status: pick(["stated", "inferred", "unknown", "verified", ""]),
  source_ids: Array.from({ length: Math.floor(rnd() * 4) }, () => pick([...ids, "nope"])), ...(rnd() < 0.3 ? { quote: text(rnd() < 0.2 ? 900 : 120) } : {}) });
const genAnswer = () => {
  const sources = Array.from({ length: Math.floor(rnd() * 40) }, (_, i) => genSource(i));
  const ids = sources.map((s) => s.id);
  const blocks = Array.from({ length: Math.floor(rnd() * 6) }, () => ({ text: text(rnd() < 0.05 ? 20000 : 300), claims: Array.from({ length: Math.floor(rnd() * 5) }, () => genClaim(ids)) }));
  return { blocks, suggestions: [], sources, notices: [], lang: "en" } as never as Parameters<typeof bounded>[0];
};
const charsOf = (a: ReturnType<typeof genAnswer>): number => a.blocks.reduce((n, b) => n + (b.claims.length ? b.claims.reduce((m, c) => m + c.text.length, 0) : b.text.length), 0);

test("bounded: total, bounded, idempotent, never mutates, 1,000 random answers", () => {
  for (let i = 0; i < 1000; i++) {
    const a = deepFreeze(genAnswer());
    const once = bounded(a);
    assert.ok(charsOf(once.answer) <= ANSWER_MAX_CHARS, "chars bound");
    assert.ok(once.answer.sources.length <= SOURCES_MAX, "sources bound");
    for (const b of once.answer.blocks) for (const c of b.claims) assert.ok((c.quote ?? "").length <= QUOTE_MAX, "quote bound");
    const twice = bounded(once.answer);
    assert.equal(twice.shortened, false, "second pass cuts nothing");
    assert.deepEqual(twice.answer, once.answer, "idempotent");
  }
});

test("judgeClaim never upgrades: a non-stated claim is never checked, and a checked claim has resolved ids, no unreviewed source and a cited readable source", () => {
  for (let i = 0; i < 20000; i++) {
    const a = genAnswer();
    const byId = new Map(a.sources.map((s) => [s.id, s]));
    for (const b of a.blocks) for (const c of b.claims) {
      const j = judgeClaim(c, byId);
      if (c.status !== "stated") assert.notEqual(j.verdict, "checked");
      if (c.status === "unknown") assert.equal(j.verdict, "unverified");
      if (j.verdict === "checked") {
        const known = c.source_ids.map((id) => byId.get(id));
        assert.ok(known.every((s) => s !== undefined), "all resolved");
        assert.ok(known.every((s) => s && s.tier !== "unreviewed"), "none unreviewed");
        assert.ok(known.some((s) => s && s.cited && ["read", "reviewed", "own"].includes(s.access)), "a cited readable source");
      }
    }
  }
});

test("footerLine and hostMatches are total", () => {
  for (let i = 0; i < 2000; i++) {
    const a = genAnswer();
    const byId = new Map(a.sources.map((s) => [s.id, s]));
    footerLine(a.blocks.flatMap((b) => b.claims.map((c) => judgeClaim(c, byId))));
    for (const s of a.sources) hostMatches(s.url, s.host);
  }
});
```

Run `node --test tools/checks/agent/marks.property.test.ts`: `# pass 3`. (A first block that alone exceeds the cap is dropped whole: 3 of 1,000 random answers end empty; the backend caps an answer at 8,000 characters, so a real frame cannot reach it.)

- [ ] **Step 10: Checkpoint.** Run `node --test tools/checks/agent/marks.test.ts tools/checks/agent/marks.property.test.ts` (`# pass 15`). Report to the founder that mutations A to E were seen red; never stage or commit.

## Task 2: `labels.ts` and `scoutId.ts`: the strings the deck lacks, and where the dock is

**Files:**
- Create: `frontend/src/app/scout/agent/labels.ts`, `frontend/src/app/scout/agent/scoutId.ts`
- Create (test): `tools/checks/agent/labels.test.ts`

**Interfaces:**
- Consumes: `COPY` from `./copy.ts` (fe0a): `notConnected`, `cannotReach`, `unknownCode`, `notices` (a `Record<NoticeCode, string>`; the lookup casts the code after `Object.hasOwn`), and the type `NoticeCode` from `./types.ts`; `isScoutId`, `SCOUT_PATH` from `../types` (existing `app/scout/types.ts`: `isScoutId(value: unknown): value is ScoutId`, `SCOUT_PATH = "/scout"`); `usePathname` from `next/navigation`.
- Produces: `LABELS` (object of strings, see code; the launcher, title and chip strings are NOT in it: they are `copy.ts`'s `LAUNCHER_LABEL`, `LAUNCHER_ANSWER`, `AI_LABEL`, `CHIP_ON`, `CHIP_OFF`, one owner each), `cited(n)`, `alsoRead(n)`, `type Explained = { text: string; tone: "cut" | "ink" }`, `explain(code: string, detail: string): Explained`, `isNotConnected(code: string): boolean`, `stepKind(tool: string): string`, `noticeText(code: string): string`; and `useScoutRoute(): { route: "entry" | "run" | "other"; scoutId: string | null }`.

Rule being pinned (frontend 10): the sentence for a refusal, a limit or an HTTP error is the server's `detail`; the client keeps a sentence only for states it creates itself (not configured, cannot reach, unknown code); the fallback applies only when no `detail` arrived, and no code ever renders raw.

- [ ] **Step 1: Write the failing test** `tools/checks/agent/labels.test.ts`:

```ts
// The sentence a visitor reads for a refusal, a limit or an error (frontend spec 10): the server's
// own detail when there is one, ours only for states the client creates, and never a raw code.
// Run from the repo root: node --test tools/checks/agent/labels.test.ts
// Mutations that must turn it red (record each as "// seen red 2026-10-06: <mutant>" below when seen):
//   A render the code when no detail arrived; B drop the not-connected branch.
import { test } from "node:test";
import assert from "node:assert/strict";

import { COPY } from "../../../frontend/src/app/scout/agent/copy.ts";
import { LABELS, cited, alsoRead, explain, isNotConnected, noticeText, stepKind } from "../../../frontend/src/app/scout/agent/labels.ts";

test("the server's sentence is shown as it came", () => {
  const detail = "That is outside what I can help with here.";
  assert.deepEqual(explain("chat_off_topic", detail), { text: detail, tone: "ink" });
  assert.equal(explain("chat_limit_you", `  ${detail} `).text, detail);
});

test("no code ever renders raw: without a detail the fallback sentence is shown", () => {
  for (const code of ["chat_limit_day", "http_500", "some_new_code", "rate_limited"]) {
    const said = explain(code, "   ");
    assert.equal(said.text, COPY.unknownCode); // mutant A: the code itself
    assert.ok(!said.text.includes(code));
  }
});

test("the states the client creates itself use the deck, whatever the server said", () => {
  for (const code of ["chat_off", "not_public", "not_configured"]) {
    assert.deepEqual(explain(code, "A server sentence."), { text: COPY.notConnected, tone: "cut" }); // mutant B: the server sentence
    assert.equal(isNotConnected(code), true);
  }
  assert.deepEqual(explain("network", ""), { text: COPY.cannotReach, tone: "cut" });
  assert.deepEqual(explain("bad_response", "x"), { text: COPY.cannotReach, tone: "cut" });
  assert.equal(isNotConnected("network"), false);
});

test("a tool selects a verb from a closed map and an unknown tool is generic", () => {
  assert.equal(stepKind("platform_help_lookup"), "Platform guide");
  assert.equal(stepKind("get_lead"), "Your scout");
  assert.equal(stepKind("market_size"), "Official figures");
  assert.equal(stepKind("totally_new_tool"), "Step");
  assert.equal(stepKind("constructor"), "Step");
});

test("notices come from a closed map; an unknown one says nothing", () => {
  assert.equal(noticeText("ai_draft"), COPY.notices.ai_draft);
  assert.equal(noticeText("not_a_notice"), "");
  assert.equal(noticeText("constructor"), "");
});

test("no chrome string names money, a token, a model or a vendor, or ends in an exclamation mark", () => {
  const strings = [...Object.values(LABELS).flatMap((v) => (typeof v === "string" ? [v] : Object.values(v))), cited(2), alsoRead(3)];
  assert.ok(strings.length > 20);
  for (const s of strings) assert.doesNotMatch(s, /€|\bEUR\b|\beuros?\b|\btokens?\b|openai|gpt|!/i, s);
});
```

- [ ] **Step 2: Stub, then see it fail.** Create `labels.ts` with the exports of the Interfaces block, each function body `throw new Error("not implemented")` and `LABELS` as `{}` cast to the final shape; run `node --test tools/checks/agent/labels.test.ts`. Expected: failures with `not implemented` (no import error).

- [ ] **Step 3: Implement** `frontend/src/app/scout/agent/labels.ts`:

```ts
/**
 * Chrome strings the copy deck (`copy.ts`) does not hold: labels, the status lines the dock
 * says for states it creates, and the small closed maps. Pure, so `node --test` loads it. English
 * until the native-speaker review (F14): every string of ours that sits inside an answer is
 * wrapped in `lang="en"` where it is drawn. No money, token or model word appears here, and no
 * first-party number: the only count is the server's own `left_today`, as a lower bound.
 */
import { COPY } from "./copy.ts";
import type { NoticeCode } from "./types.ts";

export const LABELS = {
  landmark: "Phiuto assistant",
  close: "Close",
  send: "Send",
  stop: "Stop",
  retry: "Retry",
  retryWithoutScout: "Ask again without the scout",
  composer: "Message to Phiuto",
  placeholder: "Ask a question",
  startersLabel: "Questions to start with",
  log: "Conversation with Phiuto",
  steps: "What Phiuto did",
  working: "Working on it.",
  reconnecting: "Reconnecting.",
  answerReady: "Answer ready.",
  checked: "Checked.",
  inferred: "Inferred.",
  cantVerify: "Can't verify.",
  couldntVerify: "Couldn't verify",
  suggestions: "Suggestions aren't checked.",
  shortened: "Shortened.",
  reviewed: "Reviewed",
  phases: { checking: "Checking your question.", working: "Working on it.", writing: "Writing the answer." },
} as const;

export const cited = (n: number): string => `Cited (${n})`;
export const alsoRead = (n: number): string => `Also read (${n})`;

export type Explained = { text: string; tone: "cut" | "ink" };

const NOT_CONNECTED = new Set(["chat_off", "not_public", "not_configured"]);

export function isNotConnected(code: string): boolean {
  return NOT_CONNECTED.has(code);
}

/**
 * The sentence for a refusal, a limit or an error. The server's `detail` is the one copy of its
 * own sentences, so it is shown as it came; the deck is used only for states the client creates
 * (not connected, cannot reach) and, when no detail arrived at all, one fixed fallback. A code is
 * never shown. Red is for "not connected" and "can't reach" only (frontend 10).
 */
export function explain(code: string, detail: string): Explained {
  if (NOT_CONNECTED.has(code)) return { text: COPY.notConnected, tone: "cut" };
  if (code === "network" || code === "bad_response") return { text: COPY.cannotReach, tone: "cut" };
  const said = detail.trim();
  return { text: said === "" ? COPY.unknownCode : said, tone: "ink" };
}

const STEP_KINDS: Readonly<Record<string, string>> = {
  scout_overview: "Your scout",
  list_leads: "Your scout",
  get_lead: "Your scout",
  list_rejected: "Your scout",
  get_gap_report: "Your scout",
  platform_help_lookup: "Platform guide",
  craft_pack_lookup: "Sales craft",
  market_size: "Official figures",
  companies_in_segment: "Official figures",
  hiring_demand: "Official figures",
  tech_chatter: "Discussion",
  search_open_web_free: "Web",
  search_trusted_web: "Web",
  read_source: "Web",
};

/** A work-log row's kind word, from the tool name; the row's sentence is the server's label. */
export function stepKind(tool: string): string {
  return Object.hasOwn(STEP_KINDS, tool) ? (STEP_KINDS[tool] ?? "Step") : "Step";
}

/** The closed notice list renders from the deck; a code the deck lacks says nothing. */
export function noticeText(code: string): string {
  return Object.hasOwn(COPY.notices, code) ? COPY.notices[code as NoticeCode] : "";
}
```

  And `frontend/src/app/scout/agent/scoutId.ts`:

```ts
"use client";

import { usePathname } from "next/navigation";
import { useSyncExternalStore } from "react";

import { SCOUT_PATH, isScoutId } from "../types";

function subscribe(onChange: () => void): () => void {
  window.addEventListener("hashchange", onChange);
  return () => window.removeEventListener("hashchange", onChange);
}

const fragment = (): string => window.location.hash.slice(1);
const onTheServer = (): string => "";

/**
 * Where the dock is, from the pathname and the fragment (the pattern of `ScoutRun.tsx`'s own
 * token read; static, no search-params hook). `route` is the digest's value set; `scoutId` is the
 * share link's 32 hex, only on `/scout/run`, and null until the fragment holds one. It is read
 * here and nowhere else in `agent/`; it goes to the engine only in the request body's `scout`.
 */
export function useScoutRoute(): { route: "entry" | "run" | "other"; scoutId: string | null } {
  const pathname = usePathname();
  const hash = useSyncExternalStore(subscribe, fragment, onTheServer);
  const route = pathname === SCOUT_PATH ? "entry" : pathname === `${SCOUT_PATH}/run` ? "run" : "other";
  return { route, scoutId: route === "run" && isScoutId(hash) ? hash : null };
}
```

- [ ] **Step 4: Run and expect pass.** `node --test tools/checks/agent/labels.test.ts` then, from `frontend/`, `npm run typecheck`. Expected: `# pass 6`, `# fail 0`; typecheck green (a reviewer ran this against fe0a's real `copy.ts` on 2026-10-07: indexing `COPY.notices` with a plain `string` is `TS7053`, hence the `NoticeCode` cast; it also compiles `labels.ts`, `scoutId.ts` and `marks.ts` against fe0a's `copy.ts` and `types.ts`; an error naming `AnswerAst` or `COPY` is a Spec question SQ1 mismatch: fix the import here, not fe0a).
- [ ] **Step 5: Mutation A.** Edit `labels.ts`: replace `return { text: said === "" ? COPY.unknownCode : said, tone: "ink" };` with `return { text: said === "" ? code : said, tone: "ink" };`. Run `node --test tools/checks/agent/labels.test.ts`; expect RED in "no code ever renders raw". Restore.
- [ ] **Step 6: Mutation B.** Replace `if (NOT_CONNECTED.has(code)) return { text: COPY.notConnected, tone: "cut" };` with an empty string (delete the line). Expect RED in "the states the client creates itself...". Restore. Add `// seen red 2026-10-06: A, B` lines to the test header; rerun: `# pass 6`. (Each: apply, RED, restore, run again GREEN.)
- [ ] **Step 7: Checkpoint.** `node --test "tools/checks/agent/labels.test.ts"` and `cd frontend && npm run typecheck && npm run lint`. Report; never stage or commit.

## Task 3: The browser test's harness: a faithful stub of the two chat routes

**Files:**
- Create (test): `backend/tests/test_agent_browser.py`

**Interfaces:**
- Consumes: BE0's `phiuto.agent.wire` (`status_frame`, `step_frame`, `limit_frame`, `project_frame`, `parse_chat_body`) and `phiuto.agent.vocab.ChatRefused` (`.code`); Python Playwright 1.62 async API (`async_playwright`, `Page`, `Route`, `expect`, `Error`), already in `backend/uv.lock` (precedent `backend/tests/test_security_websocket.py`: `asyncio.run`, `async_playwright`). Backend wire contract, section 3 of the backend part: `POST /api/public/chat` answers 202 `{turn, mode, left_today, chat_open}` (exactly four keys, `chat_open` always `true`) or `{detail, code}` errors; `GET /api/public/chat/{turn}/events?after=N` answers default `message` events `id: <seq>` plus `data: {"seq", "kind", ...}` and the named `event: end` `{"status": ...}`.
- Produces (all later tasks use these names): `SITE`, `ENGINE`, `ENGINES`, `BUILD`, `SOURCES`, `needs_site`, `RUN_ID`, `OTHER_RUN_ID`, `DISCLOSURE`, `TITLE`; frame builders `status`, `step`, `claim`, `block`, `authored`, `source`, `answer`, `refusal`, `limit`; `Reply`, `say`, `Engine` (`queue`, `posts`, `turns`, `event_gets`, `runs_started`, `violations`), `sse_body`, `body_problem`, `until`; `session(...)` async context manager yielding `(page, engine, problems)`; `goto`, `open_dock`, `composer`, `ask`, `STORAGE_JS`.

Why a stub inside the test and not a server: the spec's own recipe (frontend 17, master 7) answers `/api/public/**` with `page.route`; no engine is started. Two things the stub must keep honest or it proves nothing: it must refuse a request body the real route would refuse (so a client that sends an unknown key, a long history or a `depth` field fails here), and it must serve the CORS preflight and a finite `text/event-stream` ending in `event: end` the way the real engine does (Playwright may answer a preflight itself; the handler answers it too, so either works). The site's own engine variable is `http://localhost:8099` (see Task 0): the stub matches that origin.

- [ ] **Step 1: Write the failing tests.** Create `backend/tests/test_agent_browser.py` with exactly this content (the two marker lines are replaced in Step 3):

```python
"""Ask Phiuto in a real browser: the browser half of the FE0 exit gate (frontend part, sections 16 and 17).

Skipped unless PHIUTO_E2E_SITE names a served production build (master spec, section 7). The engine is a stub
inside the test: Playwright answers every request to the engine origin with the two chat routes of the backend
part, section 3 (a 202 with exactly {turn, mode, left_today, chat_open}, then default `message` frames with a
`kind` and the named `end` event), plus the three scout routes /scout itself calls. Nothing is started.

Run it through ${TMPDIR:-/tmp}/phiuto-e2e.sh (plan W1e, Task 0). The bar is "N passed, 0 skipped" for the flag-on
run (`-k "not flagoff"`) and again for the flag-off run (`-k flagoff`). The tests that take an engine run
on every engine named by PHIUTO_E2E_ENGINES (the run script fills it with the engines that already launch; a browser
is never installed here, and an engine that cannot launch is reported as unrun in the gate message).

The engine is a facade over BE0's real `wire` module: the frame builders `status`, `step` and `limit` ARE `wire`'s,
`sse_body` refuses a frame the real projector would drop, and `body_problem` is the server's own parser plus the two
rules a v1 client is stricter on (no depth, a scout is 32 lowercase hex), so the stub cannot drift from the server.

Seen red 2026-10-06 (one line per mutant, added as each is seen red):
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import pathlib
import re
from dataclasses import dataclass, field
from typing import Any, AsyncIterator
from urllib.parse import parse_qs, urlparse

import pytest
from phiuto.agent import wire
from phiuto.agent.vocab import ChatRefused
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import Page, Route, async_playwright, expect

# == harness ==

# == tests ==


def test_the_stub_encodes_frames_as_the_engine_does() -> None:
    body = sse_body([status("working"), step("platform_help_lookup", "Looking in the platform guide")], "done", after=1)
    assert body.startswith("retry: 1000\n\n")
    assert "id: 1\n" not in body and "id: 2\ndata: " in body          # resumed after 1: only later frames
    assert body.endswith('event: end\ndata: {"status": "done"}\n\n')


def test_the_stub_refuses_what_the_real_route_would_refuse() -> None:
    headers = {"x-phiuto-request": "1", "content-type": "application/json"}
    good = {"message": "Hello", "turn_id": "a" * 22, "history": [], "lang": "en"}
    assert body_problem(headers, good) == ""
    assert body_problem({}, good) != ""                                            # the CSRF header is missing
    assert body_problem(headers, {**good, "extra": 1}) != ""                       # unknown top-level key: a 400 on the real route
    assert body_problem(headers, {**good, "message": ""}) != ""
    assert body_problem(headers, {**good, "message": "x" * 2001}) != ""
    assert body_problem(headers, {**good, "history": [{"role": "user", "text": "x"}] * 9}) != ""
    assert body_problem(headers, {**good, "history": [{"role": "user", "text": "x" * 3001}]}) != ""
    assert body_problem(headers, {**good, "scout": "not-hex"}) != ""
    assert body_problem(headers, {**good, "depth": "deep"}) != ""                  # v1 never sends depth
    assert body_problem(headers, {**good, "turn_id": "short"}) != ""
    assert body_problem(headers, "not an object") != ""


def test_the_stub_serves_only_frames_the_real_projector_lets_through() -> None:
    assert '"phase": "working"' in sse_body([status("working")], "done")
    with pytest.raises(AssertionError):
        sse_body([{"kind": "debug", "text": "a frame the real backend would drop"}], "done")
```

- [ ] **Step 2: Run and see it fail.** `cd backend && uv run pytest tests/test_agent_browser.py -o addopts="" -p no:warnings -v`. Expected: 3 failed with `NameError` for `sse_body` and `body_problem` (the imports of `wire` and `ChatRefused` need BE0 landed: if they fail, stop and report, this plan runs after BE0).

- [ ] **Step 3: Implement the harness.** Replace the line `# == harness ==` in `backend/tests/test_agent_browser.py` with:

```python
SITE = os.environ.get("PHIUTO_E2E_SITE", "").rstrip("/")
ENGINE = "http://localhost:8099"
ENGINES = [name for name in os.environ.get("PHIUTO_E2E_ENGINES", "chromium").split(",") if name]
_REPO = pathlib.Path(__file__).resolve().parents[2]
BUILD = pathlib.Path(os.environ.get("PHIUTO_E2E_FRONTEND") or _REPO / "frontend")        # where .next was built
SOURCES = _REPO / "frontend" / "src" / "app" / "scout"                                    # what the build was made from
needs_site = pytest.mark.skipif(not SITE, reason="PHIUTO_E2E_SITE is unset: no production build is being served")

RUN_ID = "a" * 32                      # a share link, built at run time (never a quoted literal)
OTHER_RUN_ID = "c" * 32
DELETE_CODE = "b" * 32
DISCLOSURE = "You're talking to an AI. It can be wrong, and it tells you when it can't confirm something."
TITLE = "Phiuto's AI assistant"
READBACK = {"version": 1, "offer": {"value": "", "status": "unknown"}, "market": {"value": "", "status": "unknown"},
            "personas": [], "signals": [], "unknowns": [], "plan_summary": "A short plan."}
EVENTS = re.compile(r"^/api/public/chat/([0-9a-f]{32})/events$")
V1_ONLY = "v1 clients never send depth, and a scout is 32 lowercase hex"


# -- frames: status, step and limit are the real wire builders; the rest are content fixtures ---------------------------

status = wire.status_frame


def step(tool: str, label: str, ok: bool = True) -> dict[str, Any]:
    """`wire.step_frame` with the one default the tests lean on (a step that finished)."""
    return wire.step_frame(tool, label, ok)



def claim(text: str, state: str, ids: tuple[str, ...] | list[str] = (), quote: str | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {"text": text, "status": state, "source_ids": list(ids)}
    if quote is not None:
        out["quote"] = quote
    return out


def block(claims: list[dict[str, Any]]) -> dict[str, Any]:
    return {"text": " ".join(c["text"] for c in claims), "claims": claims}      # derived by the server, as in the contract


def authored(text: str) -> dict[str, Any]:
    return {"text": text, "claims": []}


def source(sid: str, host: str, **over: Any) -> dict[str, Any]:
    base = {"id": sid, "host": host, "url": f"https://{host}/report" if host else "", "title": "Annual report",
            "publisher": "Example office", "tier": "A", "cls": "official", "access": "read",
            "fetched_at": "2026-10-01", "published": "2026-09-01", "stale": False, "cited": True}
    return {**base, **over}


def answer(blocks: list[dict[str, Any]], sources: list[dict[str, Any]] | tuple = (), suggestions: list[str] | tuple = (),
           notices: list[str] | tuple = (), lang: str = "en", partial: bool = False) -> dict[str, Any]:
    out: dict[str, Any] = {"kind": "answer", "blocks": blocks, "suggestions": list(suggestions), "sources": list(sources),
                           "notices": list(notices), "lang": lang}
    if partial:
        out["partial"] = True
    return out


def refusal(code: str, detail: str) -> dict[str, Any]:
    return {"kind": "refusal", "code": code, "detail": detail}


limit = wire.limit_frame


def sse_body(frames: list[dict[str, Any]], end: str, after: int = 0) -> str:
    """One finite response: `retry`, each frame after `after` as `id` plus a default-event `data`, then the named end.
    A frame the real projector would drop (an unknown kind, a key nobody listed) raises, so the stub never serves one."""
    out = ["retry: 1000\n\n"]
    for seq, body in enumerate(frames, start=1):
        if wire.project_frame({"seq": seq, **body}) is None:
            raise AssertionError(f"the real backend would drop this frame: {body.get('kind')!r}")
        if seq > after:
            out.append(f"id: {seq}\ndata: {json.dumps({'seq': seq, **body})}\n\n")
    out.append(f"event: end\ndata: {json.dumps({'status': end})}\n\n")
    return "".join(out)


def body_problem(headers: dict[str, str], body: Any) -> str:
    """What the real route refuses, as the server parser's own code; "" when the request would be accepted. The route-level
    rules (CSRF header, content type) are the route's; the body rules are BE0's `wire.parse_chat_body` itself; the one rule
    below it is stricter than the server on purpose (a v1 client sends no depth and only a 32-hex scout link)."""
    if headers.get("x-phiuto-request") != "1" or "application/json" not in headers.get("content-type", ""):
        return "missing X-Phiuto-Request: 1 or content type is not application/json"
    if isinstance(body, dict) and ("depth" in body or ("scout" in body and not re.fullmatch(r"[0-9a-f]{32}", str(body["scout"])))):
        return V1_ONLY
    try:
        wire.parse_chat_body(body)
    except ChatRefused as refused:
        return refused.code
    return ""


async def until(predicate: Any, what: str, timeout: float = 5.0) -> None:
    """Wait for a condition on the stub's own state: the page's events GET follows the 202 by a round trip, so a bare assert races."""
    deadline = asyncio.get_running_loop().time() + timeout
    while not predicate():
        assert asyncio.get_running_loop().time() < deadline, f"timed out waiting for {what}"
        await asyncio.sleep(0.02)


@dataclass
class Reply:
    """What the stub does with the next POST /api/public/chat."""
    frames: list[dict[str, Any]] = field(default_factory=list)
    end: str = "done"
    left_today: int = 6
    error: tuple[int, Any, dict[str, str]] | None = None      # (status, JSON dict or raw text, extra headers)
    hold: asyncio.Event | None = None                         # the events response waits for this: a turn still working
    abort: bool = False                                       # the POST dies at the network level


def say(text: str, *, left: int = 6, lang: str = "en", hold: asyncio.Event | None = None) -> Reply:
    return Reply(frames=[status("working"), answer([block([claim(text, "inferred")])], lang=lang)], left_today=left, hold=hold)


class Engine:
    """The stub: install with `await page.route(<engine origin>, engine.handle)`; script it with `engine.queue(...)`."""

    def __init__(self) -> None:
        self.replies: list[Reply] = []
        self.posts: list[dict[str, Any]] = []
        self.turns: dict[str, Reply] = {}
        self.event_gets: list[str] = []
        self.runs_started = 0
        self.violations: list[str] = []          # contract rules the page broke: every session asserts this stays empty

    def queue(self, *replies: Reply) -> None:
        self.replies.extend(replies)

    async def handle(self, route: Route) -> None:
        request = route.request
        origin = request.headers.get("origin", SITE)
        cors = {"access-control-allow-origin": origin, "access-control-allow-credentials": "false",
                "access-control-allow-headers": "content-type, x-phiuto-request, x-phiuto-delete, last-event-id",
                "access-control-allow-methods": "GET, POST, DELETE, OPTIONS", "access-control-expose-headers": "Retry-After"}
        try:
            if request.method == "OPTIONS":
                await route.fulfill(status=204, headers=cors)
            else:
                await self._answer(route, urlparse(request.url), cors)
        except PlaywrightError:
            pass                                  # the page hung up first (Stop, a closed stream): nothing to deliver

    async def _json(self, route: Route, status_code: int, body: Any, cors: dict[str, str], extra: dict[str, str] | None = None) -> None:
        await route.fulfill(status=status_code, headers={**cors, "cache-control": "no-store", **(extra or {})},
                            content_type="application/json", body=json.dumps(body))

    async def _answer(self, route: Route, url: Any, cors: dict[str, str]) -> None:
        request, path = route.request, url.path
        if request.method == "GET" and path == "/api/health":
            return await self._json(route, 200, {"mode": "public", "accepting": True, "reason": "ok"}, cors)
        if request.method == "POST" and path == "/api/public/brief":
            return await self._json(route, 200, READBACK, cors)
        if request.method == "POST" and path == "/api/public/runs":
            self.runs_started += 1
            return await self._json(route, 201, {"id": RUN_ID, "delete_token": DELETE_CODE}, cors)
        if request.method == "POST" and path == "/api/public/chat":
            return await self._chat(route, cors)
        found = EVENTS.match(path)
        if request.method == "GET" and found:
            return await self._events(route, url, found.group(1), cors)
        await self._json(route, 404, {"detail": "There is no such scout.", "code": "not_found"}, cors)

    async def _chat(self, route: Route, cors: dict[str, str]) -> None:
        request = route.request
        try:
            body = json.loads(request.post_data or "")
        except ValueError:
            body = None
        problem = body_problem(dict(request.headers), body)
        if problem:
            self.violations.append(problem)
            return await self._json(route, 400, {"detail": "The request was not understood.", "code": "chat_body"}, cors)
        self.posts.append(body)
        reply = self.replies.pop(0) if self.replies else say("A short reply.")
        if reply.abort:
            return await route.abort()
        if reply.error is not None:
            code, content, extra = reply.error
            if isinstance(content, dict):
                return await self._json(route, code, content, cors, extra)
            return await route.fulfill(status=code, headers={**cors, **extra}, body=content)
        handle = f"{len(self.turns) + 1:032x}"
        self.turns[handle] = reply
        mode = "scout" if body.get("scout") else "front"
        await self._json(route, 202, {"turn": handle, "mode": mode, "left_today": reply.left_today, "chat_open": True}, cors)

    async def _events(self, route: Route, url: Any, handle: str, cors: dict[str, str]) -> None:
        reply = self.turns.get(handle)
        if reply is None:
            return await self._json(route, 404, {"detail": "There is no such scout.", "code": "not_found"}, cors)
        self.event_gets.append(handle)
        after = max(int(parse_qs(url.query).get("after", ["0"])[0] or 0), int(route.request.headers.get("last-event-id", "0") or 0))
        if reply.hold is not None:
            await reply.hold.wait()
        await route.fulfill(status=200, headers={**cors, "cache-control": "no-store"}, content_type="text/event-stream; charset=utf-8",
                            body=sse_body(reply.frames, reply.end, after))


# -- one browser session ---------------------------------------------------------------------------------------

CSP_PROBE = ("window.__csp = []; document.addEventListener('securitypolicyviolation', "
             "(e) => window.__csp.push(e.violatedDirective + ' ' + e.blockedURI));")
BROKEN = re.compile(r"hydrat|did not match|Minified React error", re.I)
STORAGE_JS = """async () => ({
  local: Object.fromEntries(Object.entries(localStorage)),
  session: Object.fromEntries(Object.entries(sessionStorage)),
  cookie: document.cookie,
  databases: indexedDB.databases ? (await indexedDB.databases()).map((d) => d.name) : [],
})"""


@contextlib.asynccontextmanager
async def session(*, width: int = 1440, height: int = 900, mobile: bool = False, reduced_motion: bool = False,
                  engine_name: str = "chromium", engine: Engine | None = None) -> AsyncIterator[tuple[Page, Engine, list[str]]]:
    """A fresh browser and page with the stub installed. On a clean exit it asserts that the page raised no error, hit no
    hydration mismatch, broke no Content-Security-Policy rule, and sent the stub nothing the real route would refuse."""
    engine = engine or Engine()
    async with async_playwright() as p:
        browser = await getattr(p, engine_name).launch(headless=True)
        try:
            options: dict[str, Any] = {"viewport": {"width": width, "height": height}, "has_touch": mobile,
                                       "reduced_motion": "reduce" if reduced_motion else "no-preference"}
            if mobile and engine_name != "firefox":
                options["is_mobile"] = True
            context = await browser.new_context(**options)
            await context.add_init_script(CSP_PROBE)
            page = await context.new_page()
            problems: list[str] = []
            page.on("pageerror", lambda error: problems.append(f"pageerror: {error}"))
            page.on("console", lambda msg: problems.append(f"console: {msg.text}") if msg.type == "error" and BROKEN.search(msg.text) else None)
            await page.route(re.compile("^" + re.escape(ENGINE) + "/"), engine.handle)
            yield page, engine, problems
            problems.extend(await page.evaluate("window.__csp || []"))
            assert problems == []
            assert engine.violations == []
        finally:
            await browser.close()


async def goto(page: Page, path: str = "/scout") -> None:
    """Load a page and wait until React has hydrated the launcher (a click before that does nothing)."""
    await page.goto(SITE + path, wait_until="load")
    await page.wait_for_function("() => { const b = document.querySelector('[data-agent-launcher]'); "
                                 "return !!b && Object.keys(b).some((k) => k.startsWith('__reactProps')); }")


async def open_dock(page: Page) -> Any:
    await page.get_by_role("button", name=re.compile(r"^(Ask Phiuto|Phiuto has an answer)$")).click()
    dock = page.get_by_role("complementary", name="Phiuto assistant")
    await expect(dock).to_be_visible()
    return dock


def composer(page: Page) -> Any:
    return page.get_by_role("textbox", name="Message to Phiuto")


async def ask(page: Page, text: str) -> None:
    await composer(page).fill(text)
    await page.get_by_role("button", name="Send").click()

```

  And replace the line `# == tests ==` with `# -- tests --` (a plain divider; later tasks append below the last test).

- [ ] **Step 4: Run and expect pass.** `cd backend && uv run pytest tests/test_agent_browser.py -o addopts="" -p no:warnings -v`. Expected: `3 passed`. Then `cd backend && uv run python -B -m py_compile tests/test_agent_browser.py` (exit 0; `-B` and `PYTHONDONTWRITEBYTECODE=1` keep bytecode out of the tree).
- [ ] **Step 5: Mutations (the stub must really refuse and really project).** (a) In `body_problem` replace `        return refused.code\n` with `        return ""\n`; run `uv run pytest tests/test_agent_browser.py::test_the_stub_refuses_what_the_real_route_would_refuse -o addopts="" -p no:warnings -v`; expect RED (a refused body reads as accepted). Restore with the inverse Edit, run again, GREEN. (b) In `sse_body` replace `        if wire.project_frame({"seq": seq, **body}) is None:` with `        if False:`; run `uv run pytest tests/test_agent_browser.py::test_the_stub_serves_only_frames_the_real_projector_lets_through -o addopts="" -p no:warnings -v` and expect RED; restore, GREEN. Add `seen red <date>: body_problem returns no code for a refused body; sse_body serves a frame the projector drops` to the module docstring, rerun: 3 passed.
- [ ] **Step 6: Checkpoint.** `cd backend && uv run pytest tests/test_agent_browser.py -o addopts="" -p no:warnings -v` shows `3 passed` (the browser tests added later skip when `PHIUTO_E2E_SITE` is unset, which is the intended skip of the default suite). Report; never stage or commit.

## Task 4: `layout.tsx`, `AgentMount`, `Launcher` and the flag (S16, S17)

**Files:**
- Create: `frontend/src/app/scout/layout.tsx`, `frontend/src/app/scout/agent/AgentMount.tsx`, `frontend/src/app/scout/agent/Launcher.tsx`, `frontend/src/app/scout/agent/dockShared.ts`, `frontend/src/app/scout/agent/AgentDock.tsx` (placeholder)
- Test: append to `backend/tests/test_agent_browser.py`

**Interfaces:**
- Consumes: `AGENT_OPEN` from `./flags.ts` (fe0a; read by the server layout), `COPY.notConnected`, `LAUNCHER_LABEL`, `LAUNCHER_ANSWER` from `./copy.ts` (fe0a), `VISUALLY_HIDDEN` from `../ui`; `default export AgentDock` and `DOCK_MARKER` from `./AgentDock` (imported lazily; this task creates a placeholder `AgentDock.tsx` so that it builds and is testable on its own, Task 5 replaces the whole file); the harness of Task 3.
- Produces: `layout.tsx` default export `ScoutLayout`; `AgentMount()`; `Launcher({ open, busy, unseen, disabled, onToggle, buttonRef })`; from `dockShared.ts`: `DOCK_ID = "agent-dock"`, `type DockSignal = "turn_ended" | "not_connected" | "ready"`, `type DockProps = { open: boolean; onClose(): void; onSignal(signal: DockSignal): void }`, `LAYOUT_CSS: string`. DOM contract for the tests: `button[data-agent-launcher]` (name "Ask Phiuto", or "Phiuto has an answer" while an answer waits), `div[data-agent-host]` appended to `document.body`, `html[data-agent-open]` while the dock is open.

Design decisions (each one a Spec question where it departs from the spec, SQ4 and SQ11): the launcher renders at once from the server layout (so the prerendered HTML carries it and nothing shifts after hydration); the dock is a portal in a host div appended to `document.body` (a landmark inside `<main>` would be nested, and `Nav.tsx` makes `main` and every body child except the header inert while its sheet is open, which is the behaviour we want); layout of both is one static `<style>` of `[data-agent-*]` attribute selectors, because inline styles cannot carry media queries and no class may be added to `globals.css`; the string holds no `>`, quote or ampersand character because React escapes those in a style element's text and a browser does not decode them back. While the dock is open the launcher is `visibility: hidden` (still in the DOM so `aria-controls` and focus return work).

- [ ] **Step 1: Write the failing tests.** Append to `backend/tests/test_agent_browser.py`:

```python
async def _scripts_with_the_dock(page: Page, urls: list[str]) -> list[str]:
    """The requested scripts whose text carries the dock's marker string (a constant exported by AgentDock.tsx)."""
    hits = []
    for url in sorted(set(urls)):
        if "agent-dock-chunk" in await (await page.context.request.get(url)).text():
            hits.append(url)
    return hits


@needs_site
def test_the_launcher_is_prerendered_and_the_dock_loads_only_on_the_first_open() -> None:
    """S17 (flag on). The launcher is in the served HTML of both pages, the dock chunk is not requested before the
    first open, and it is requested by it."""
    async def go() -> None:
        async with session() as (page, _, _):
            scripts: list[str] = []
            page.on("request", lambda r: scripts.append(r.url) if r.resource_type == "script" else None)
            for path in ("/scout", "/scout/run"):
                html = await (await page.context.request.get(SITE + path)).text()
                assert "data-agent-launcher" in html, path                       # no shift after hydration
            await goto(page)
            launcher = page.get_by_role("button", name="Ask Phiuto")
            assert await launcher.count() == 1
            assert await launcher.get_attribute("aria-expanded") == "false"
            assert await page.locator("aside[data-agent-dock]").count() == 0
            assert await _scripts_with_the_dock(page, scripts) == []              # not requested before the first open
            await open_dock(page)
            assert await page.locator("aside[data-agent-dock]").count() == 1
            assert await page.locator("aside[data-agent-dock]").evaluate("(el) => el.closest('main') === null")
            assert await page.evaluate("document.documentElement.hasAttribute('data-agent-open')")
            assert await _scripts_with_the_dock(page, scripts) != []              # requested by it
    asyncio.run(go())


@needs_site
def test_flagoff_build_has_no_launcher_and_never_requests_the_dock() -> None:
    """S17 (flag off; run against the flag-off build, `-k flagoff`). Seen red 2026-10-06: AgentMount renders without
    checking AGENT_OPEN."""
    async def go() -> None:
        async with session() as (page, _, _):
            scripts: list[str] = []
            page.on("request", lambda r: scripts.append(r.url) if r.resource_type == "script" else None)
            for path in ("/scout", "/scout/run"):
                html = await (await page.context.request.get(SITE + path)).text()
                assert "data-agent-launcher" not in html and "data-agent-host" not in html, path
                await page.goto(SITE + path, wait_until="load")
                await page.wait_for_timeout(1500)                                  # hydrated and settled
                assert await page.locator("[data-agent-launcher], [data-agent-host], aside[data-agent-dock]").count() == 0
                assert not await page.evaluate("document.documentElement.hasAttribute('data-agent-open')")
            assert await _scripts_with_the_dock(page, scripts) == []              # zero requests for the dock chunk
    asyncio.run(go())


@needs_site
def test_a_dock_chunk_that_fails_to_load_costs_the_assistant_only() -> None:
    """Offline after the page loaded, or a deploy replaced the chunk: the page and its form stay and the launcher greys out.
    Without the boundary the route's error page replaces the whole /scout page."""
    async def go() -> None:
        async with session(width=1440) as (page, engine, problems):
            await goto(page)
            await page.route(re.compile(r"/_next/static/chunks/.*\.js$"), lambda route: route.abort())
            await page.get_by_role("button", name="Ask Phiuto").click()
            await expect(page.get_by_label("Your website")).to_be_visible()
            await expect(page.locator("[data-agent-launcher]")).to_have_attribute("aria-disabled", "true")
            problems.clear()                                                      # the chunk error itself is the point
    asyncio.run(go())


FORBIDDEN_DYNAMIC = re.compile(r"cookies\(|headers\(|searchParams|useSearchParams")


@needs_site
def test_the_scout_pages_stay_static() -> None:
    """S16. The layout and the agent read no dynamic request API, and the build still prerenders both pages.
    Seen red 2026-10-06: a headers call added to layout.tsx."""
    files = [SOURCES / "layout.tsx", *sorted((SOURCES / "agent").rglob("*.ts*"))]
    assert files[0].exists()
    for path in files:
        hit = FORBIDDEN_DYNAMIC.search(path.read_text())
        assert hit is None, f"{path.name} contains {hit and hit.group(0)!r}: it would make /scout dynamic"
    server = BUILD / ".next" / "server" / "app"
    assert (server / "scout.html").exists() and (server / "scout" / "run.html").exists()
```

- [ ] **Step 2: Run and see them fail.** Build the flag-on site from the tree as it is (before any file of this task exists) and run: `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" on && sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" pytest -k "prerendered or static"`. Expected: `test_the_launcher_is_prerendered...` FAILS at `assert "data-agent-launcher" in html`; `test_the_scout_pages_stay_static` FAILS at `assert files[0].exists()`. Then `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" down`. Also confirm, read-only and before writing the layout, that a new `app/scout/layout.tsx` cannot break the current pages (read 2026-10-06, re-read before you rely on it): `ls frontend/src/app/scout/layout.tsx frontend/src/app/scout/run/layout.tsx` must say both do not exist; `app/layout.tsx` renders `<main id="main">{children}</main>` (so the new layout's children and the launcher are inside `main`, siblings of the page's own `<Section>`); `app/scout/page.tsx` is a server component whose default export returns one `<Section>` and which exports `metadata` (a layout may sit above a page that exports metadata); `app/scout/run/page.tsx` returns `<ScoutRun />` and exports `metadata` and `referrer` the same way; `grep -nE "last-child|last-of-type|main >|#main" frontend/src/app/globals.css` prints nothing (no rule depends on what the last child of `main` is); `grep -rnE "querySelector\(.main|getElementById\(.main" frontend/src` prints nothing. The route config in `next.config.ts` (`/scout/run` headers) is keyed by source path, not by layout, so the `no-referrer` and `noindex` headers are unaffected.

- [ ] **Step 3: Implement.** Create `frontend/src/app/scout/agent/dockShared.ts`:

```ts
/** What the launcher, the mount and the dock share. Pure. */

export const DOCK_ID = "agent-dock";

/** What the dock tells the mount: a turn ended (the launcher may say so while the dock is closed), or chat is not connected. */
export type DockSignal = "turn_ended" | "not_connected" | "ready";

export type DockProps = {
  open: boolean;
  onClose(): void;
  onSignal(signal: DockSignal): void;
};

/**
 * The Tier 0 layout (frontend 6 and 9), replaced by the design peer's agent-* classes. Inline styles
 * cannot carry a media query, so the one block of layout rules is this static string, written with
 * attribute selectors only (no class may be added to globals.css). It holds no greater-than sign, no
 * quote and no ampersand: React escapes those in a style element's text and a browser does not decode
 * them back. Below 1200 px the launcher is a bar at the bottom edge (full width on phones, centred up
 * to 720 px from 768) and the page keeps `--agent-dock-h` of real bottom padding for it, because
 * scroll-padding does not extend the scroll range at the end of a document; the open dock is a sheet
 * of at most 70 dvh in the same place. From 1200 px the launcher is a button at the bottom right and
 * the open dock a 380 px panel under the header, which the page makes room for with a right margin on
 * main and footer (the header stays full width). No filter, transform or blur anywhere: a containing
 * block trap for the modal drawer.
 */
export const LAYOUT_CSS = [
  "[data-agent-launcher]{position:fixed;z-index:50;margin:0;background:var(--color-text);color:var(--color-bg);border:1px solid var(--color-text);border-radius:var(--radius-md)}",
  "[data-agent-launcher][aria-expanded=true]:not([aria-busy=true]){visibility:hidden}",
  "[data-agent-dock]{position:fixed;z-index:50;display:flex;flex-direction:column;min-width:0;max-width:100vw;margin:0;background:var(--color-bg);color:var(--color-text);border:1px solid var(--color-divider)}",
  "[data-agent-dock][hidden]{display:none}",
  "@media (max-width: 1199px){",
  "html{--agent-dock-h:48px;scroll-padding-bottom:var(--agent-dock-h)}",
  "html[data-agent-open]{--agent-dock-h:min(70dvh,560px)}",
  "body{padding-bottom:calc(var(--agent-dock-h) + env(safe-area-inset-bottom))}",
  "[data-agent-launcher]{left:0;right:0;bottom:0;width:100%;height:calc(48px + env(safe-area-inset-bottom));padding-bottom:env(safe-area-inset-bottom);background:var(--color-bg);color:var(--color-text);border-color:var(--color-divider);border-width:1px 0 0;border-radius:0}",
  "[data-agent-dock]{left:0;right:0;bottom:0;width:100%;height:min(70dvh,560px);padding-bottom:env(safe-area-inset-bottom);border-width:1px 0 0}",
  "}",
  "@media (min-width: 768px) and (max-width: 1199px){",
  "[data-agent-launcher],[data-agent-dock]{width:min(720px,100%);margin-left:auto;margin-right:auto;border-width:1px 1px 0}",
  "}",
  "@media (min-width: 1200px){",
  "[data-agent-launcher]{right:16px;bottom:16px}",
  "[data-agent-dock]{top:var(--nav-h);right:0;bottom:0;width:380px;border-width:0 0 0 1px}",
  "html[data-agent-open]{--agent-dock-w:380px}",
  "html[data-agent-open] main,html[data-agent-open] footer{margin-right:var(--agent-dock-w)}",
  "}",
  "@media (max-height: 420px) and (max-width: 1199px){",
  "[data-agent-dock]{height:100dvh;overflow-y:auto}",
  "[data-agent-body]{flex:none;overflow:visible}",
  "[data-agent-dock] form{position:sticky;bottom:0}",
  "}",
].join("");
```

  `frontend/src/app/scout/agent/Launcher.tsx`:

```tsx
"use client";

import type { Ref } from "react";

import { VISUALLY_HIDDEN } from "../ui";
import { LAUNCHER_ANSWER, LAUNCHER_LABEL } from "./copy.ts";
import { DOCK_ID, LAYOUT_CSS } from "./dockShared.ts";

const WHY_ID = "agent-launcher-why";

export type LauncherProps = {
  open: boolean;
  /** The dock chunk is still loading: the launcher stays visible and says so. */
  busy?: boolean;
  /** A turn finished while the dock was closed. */
  unseen: boolean;
  /** Chat is not connected, or the dock could not load: grey, and it opens nothing. */
  disabled: boolean;
  /** Why it is grey, read by assistive technology (a visually hidden description); empty when enabled. */
  reason?: string;
  onToggle(): void;
  buttonRef: Ref<HTMLButtonElement>;
};

/**
 * The entry: a button with visible text, never opening itself (no tour, no first-visit modal). It
 * carries the static layout block so the prerendered page has no shift after hydration. Existing
 * `.btn` supplies the 44 px target, focus ring and the greyed `aria-disabled` look.
 */
export function Launcher({ open, busy = false, unseen, disabled, reason = "", onToggle, buttonRef }: LauncherProps) {
  return (
    <>
      <style>{LAYOUT_CSS}</style>
      <button
        ref={buttonRef}
        type="button"
        className="btn"
        data-agent-launcher
        aria-expanded={open}
        aria-busy={busy ? true : undefined}
        aria-controls={DOCK_ID}
        aria-disabled={disabled ? true : undefined}
        aria-describedby={disabled && reason !== "" ? WHY_ID : undefined}
        onClick={onToggle}
      >
        {unseen ? LAUNCHER_ANSWER : LAUNCHER_LABEL}
      </button>
      {disabled && reason !== "" ? (
        <span id={WHY_ID} style={VISUALLY_HIDDEN}>
          {reason}
        </span>
      ) : null}
    </>
  );
}
```

  `frontend/src/app/scout/agent/AgentMount.tsx`:

```tsx
"use client";

import { Component, Suspense, lazy, useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";

import { VISUALLY_HIDDEN } from "../ui";
import { COPY } from "./copy.ts";
import type { DockSignal } from "./dockShared.ts";
import { Launcher } from "./Launcher";

/**
 * A dock chunk that cannot load (offline, or a deploy replaced it) must cost the visitor the assistant and nothing else:
 * without a boundary here the error reaches app/error.tsx and replaces the whole /scout page.
 */
class DockBoundary extends Component<{ onFail(): void; children: ReactNode }, { failed: boolean }> {
  override state = { failed: false };
  static getDerivedStateFromError(): { failed: boolean } {
    return { failed: true };
  }
  override componentDidCatch(): void {
    this.props.onFail();
  }
  override render(): ReactNode {
    return this.state.failed ? null : this.props.children;
  }
}

/** Requested on the first open only: the registry stays in the main bundle, the dock does not. */
const Dock = lazy(() => import("./AgentDock"));

const COULD_NOT_LOAD = "The assistant could not load. Reload the page to try again.";

/**
 * Mounted by the scout layout, and only when the build flag is on: the layout (a server component) reads
 * `AGENT_OPEN`, so a flag-off build ships no client reference to this module at all.
 */
export function AgentMount() {
  const [open, setOpen] = useState(false);
  const [requested, setRequested] = useState(false);
  const [unseen, setUnseen] = useState(false);
  const [offline, setOffline] = useState(false);
  const [broken, setBroken] = useState(false);
  const [ready, setReady] = useState(false);
  const [host, setHost] = useState<HTMLElement | null>(null);
  const launcher = useRef<HTMLButtonElement>(null);
  const openNow = useRef(false);
  const focusBack = useRef(false);

  // the dock is a landmark of its own, after main: a node of the document body, never inside main
  useEffect(() => {
    const el = document.createElement("div");
    el.setAttribute("data-agent-host", "");
    document.body.appendChild(el);
    setHost(el);
    return () => el.remove();
  }, []);

  // the page reserves the panel's width while it is open (the static style block reads this attribute)
  useEffect(() => {
    openNow.current = open;
    const root = document.documentElement;
    if (open) {
      root.setAttribute("data-agent-open", "");
    } else {
      root.removeAttribute("data-agent-open");
      if (focusBack.current) {
        focusBack.current = false;
        launcher.current?.focus();
      }
    }
    return () => root.removeAttribute("data-agent-open");
  }, [open]);

  const show = useCallback(() => {
    setRequested(true);
    setUnseen(false);
    setOpen(true);
  }, []);
  const hide = useCallback(() => {
    focusBack.current = true;
    setOpen(false);
  }, []);
  const onFail = useCallback(() => {
    focusBack.current = true;
    setBroken(true);
    setOpen(false);
  }, []);
  const onSignal = useCallback((signal: DockSignal) => {
    if (signal === "ready") setReady(true);
    else if (signal === "not_connected") setOffline(true);
    else if (!openNow.current) setUnseen(true);
  }, []);
  const toggle = useCallback(() => {
    if (open) hide();
    else if (!offline && !broken) show();
  }, [open, offline, broken, hide, show]);

  return (
    <>
      <Launcher
        open={open}
        busy={open && !ready}
        unseen={unseen}
        disabled={offline || broken}
        reason={broken ? COULD_NOT_LOAD : offline ? COPY.notConnected : ""}
        onToggle={toggle}
        buttonRef={launcher}
      />
      {host && requested && !broken
        ? createPortal(
            <DockBoundary onFail={onFail}>
              <Suspense fallback={<p role="status" style={VISUALLY_HIDDEN}>Opening the assistant.</p>}>
                <Dock open={open} onClose={hide} onSignal={onSignal} />
              </Suspense>
            </DockBoundary>,
            host,
          )
        : null}
    </>
  );
}
```

  `frontend/src/app/scout/layout.tsx`:

```tsx
import type { ReactNode } from "react";

import { AgentMount } from "./agent/AgentMount";
import { AGENT_OPEN } from "./agent/flags.ts";

/**
 * The scout's layout. `/scout` and `/scout/run` share it, so it persists across the client navigation
 * between them and the dock keeps its conversation (test BR11 pins that on Next 15.5.25). It is
 * static on purpose: nothing dynamic is read here, so both pages stay prerendered. The build flag is
 * read HERE, on the server, so a flag-off build renders no `AgentMount` and sends the visitor none of its code.
 */
export default function ScoutLayout({ children }: { children: ReactNode }) {
  return (
    <>
      {children}
      {AGENT_OPEN ? <AgentMount /> : null}
    </>
  );
}
```

  And the placeholder `frontend/src/app/scout/agent/AgentDock.tsx` (Task 5 replaces the whole file, so this task builds and is testable on its own):

```tsx
"use client";

import { DOCK_ID, type DockProps } from "./dockShared.ts";

/** Rendered as an attribute so the string survives tree-shaking: the S17 test looks for it in the scripts a page requests. */
export const DOCK_MARKER = "agent-dock-chunk";

/** Task 4 placeholder: the landmark and the marker, nothing else. Task 5 replaces this whole file. */
export default function AgentDock({ open }: DockProps) {
  return <aside id={DOCK_ID} aria-label="Phiuto assistant" data-agent-dock data-agent-dock-chunk={DOCK_MARKER} hidden={!open} />;
}
```

- [ ] **Step 4: Run and expect pass:** `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" on && sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" pytest -k "prerendered or static or chunk"` then `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" off && sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" pytest -k flagoff`. Expected: `3 passed` and `1 passed`. If the first test fails at "not requested before the first open", something preloads the dock chunk: read the page's `<link rel="preload">` tags in the served HTML before changing code; the spec's reading (frontend 19) is that the chunk may exist in the build but is only requested on demand.
- [ ] **Step 5: Mutation S17.** In `layout.tsx` replace `      {AGENT_OPEN ? <AgentMount /> : null}` with `      {AGENT_OPEN ? <AgentMount /> : <AgentMount />}` (it compiles: `AGENT_OPEN` stays read). Build the flag-off site and run only the flag-off test: `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" off && sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" pytest -k flagoff`; expect RED (`data-agent-launcher` found in the served HTML). Restore with the inverse Edit, rebuild `off`, rerun: green.
- [ ] **Step 6: Mutation S16.** In `layout.tsx` replace `      {AGENT_OPEN ? <AgentMount /> : null}` with `      {AGENT_OPEN ? <AgentMount /> : null}{/* headers() */}`. Run only `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" pytest -k static` (no rebuild needed: the grep fires first); expect RED naming `layout.tsx`. Restore. (The build-output half of the same test is exercised by a real dynamic call in Task 10 Step 3.) Add the three `seen red 2026-10-06` facts to the docstring header of the file.
- [ ] **Step 7: Checkpoint.** `cd frontend && npm run typecheck && npm run lint` (green), then `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" down`. Report which of the three tests passed and that mutations S17 and S16 were seen red; never stage or commit.

## Task 5: The dock: head, scout chip, empty state with the disclosure, transcript, work log, composer (S18, BR1)

**Files:**
- Create: `frontend/src/app/scout/agent/AgentDock.tsx`, `Transcript.tsx`, `Composer.tsx`, `StepCard.tsx`, `answer/Answer.tsx` (first version, replaced whole in Task 6)
- Test: append to `backend/tests/test_agent_browser.py`

**Interfaces:**
- Consumes: everything under "Interfaces consumed from fe0a"; `LABELS`, `explain`, `isNotConnected`, `stepKind` (`labels.ts`); `AI_LABEL`, `CHIP_ON`, `CHIP_OFF`, `leftTodayText` (`copy.ts`); `assembleBody`, `buildHistory` (`chatClient.ts`, re-exported from `chatWire.ts`); `useScoutRoute` (`scoutId.ts`); `DOCK_ID`, `DockProps`, `DockSignal` (`dockShared.ts`); `buttonClass`, `formatDuration`, `useInterval`, `VISUALLY_HIDDEN` from `../ui` (existing, `"use client"`); `Tick` from `../../../components/Proof` (a RELATIVE import: fe0a's static guard forbids the `@/` alias under `agent/**`).
- Produces: `export default function AgentDock(props: DockProps)` and `export const DOCK_MARKER = "agent-dock-chunk"` (rendered as `data-agent-dock-chunk` so the string survives tree-shaking and the S17 test can find the chunk); `Transcript({ messages })`, `Composer(props)`, `StepCard({ steps })`, `Answer({ answer })`. DOM contract the tests use: `aside[data-agent-dock]` (landmark "Phiuto assistant"), `[data-agent-title]`, `button[data-agent-close]`, `[data-agent-empty]`, `[data-agent-disclosure]`, `button[data-agent-starter]`, `[data-agent-chip]`, `[data-agent-chip-note]`, `[data-agent-held-line]`, `[data-agent-log]` (`role="log"`), `[data-agent-msg=user|assistant]`, `[data-agent-steps] li`, `[data-agent-announce]`, `[data-agent-status]` (`role="status"`), `[data-agent-left]`, `[data-agent-banner]` (`role="alert"`), textbox "Message to Phiuto", buttons "Send", "Stop", "Retry", `[data-agent-answer]`.

Behaviour (frontend 8, 9, 10): the dock never traps Tab and sets no `inert` or `aria-modal`; opening focuses the composer; the empty state shows the disclosure (`COPY.disclosure`) first, then the capability, scope and data lines, then the starters, and the composer sits below all of it in DOM order; the head always shows the visible text "Phiuto's AI assistant"; Esc inside the dock is Stop while a turn is working and Close otherwise; the transcript is a `role="log"` that receives each message and each complete answer as one node; the work log is a separate non-live list; one visually hidden polite region speaks the newest step at most every two seconds; `role="status"` always mounted (live regions mount before content); `role="alert"` only for a blocking failure. This task builds the happy path (send, accepted, frames, end done) and the dock chrome; Task 7 tests and finishes the failure states in the same files (the rendering for them is already here, the tests are not).

- [ ] **Step 1: Write the failing tests.** Append to `backend/tests/test_agent_browser.py`:

```python
@needs_site
@pytest.mark.parametrize("engine_name", ENGINES)
@pytest.mark.parametrize("width", [320, 1440])
def test_the_dock_opens_non_modal_with_the_disclosure_before_anything_can_be_sent(width: int, engine_name: str) -> None:
    """S18 and BR1 (the FE0 form: the launcher and the dock are the only things to cover, each found once, visible,
    named, and 44 px). Seen red 2026-10-06: composer rendered before the disclosure; the header text dropped."""
    async def go() -> None:
        async with session(width=width, height=900, engine_name=engine_name) as (page, _, _):
            await goto(page)
            before = await page.evaluate(STORAGE_JS)
            launcher = page.get_by_role("button", name="Ask Phiuto")
            assert await launcher.count() == 1
            box = await launcher.bounding_box()
            assert box is not None and box["height"] >= 44
            dock = await open_dock(page)
            assert await page.get_by_role("complementary", name="Phiuto assistant").count() == 1
            await expect(composer(page)).to_be_focused()                              # opening focuses the composer
            title = page.locator("[data-agent-title]")
            await expect(title).to_be_visible()
            assert (await title.inner_text()).strip() == TITLE                       # the AI label is text, always there
            order = await page.evaluate("""() => {
              const q = (s) => document.querySelector(s), d = q('[data-agent-disclosure]'), c = q('[data-agent-composer]');
              const after = (a, b) => !!(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);
              const starters = [...document.querySelectorAll('[data-agent-starter]')];
              return { has: !!d, visible: !!d && d.checkVisibility(), text: d ? d.textContent.trim() : '',
                       beforeComposer: !!d && after(d, c), beforeStarters: !!d && starters.every((s) => after(d, s)),
                       starters: starters.length, asideAfterMain: after(q('main'), q('aside[data-agent-dock]')) }; }""")
            assert order["has"] and order["visible"]
            assert order["text"] == DISCLOSURE
            assert order["beforeComposer"] and order["beforeStarters"] and order["starters"] == 4
            assert order["asideAfterMain"]
            assert "talking to an AI" in await dock.aria_snapshot()                  # it is in the accessibility tree
            assert await dock.get_by_role("button", name=re.compile(r"^(ok|okay|got it|i understand|accept|agree|continue)", re.I)).count() == 0
            # non-modal: no dialog role, no aria-modal, the page behind it is neither inert nor covered at 1440
            assert await dock.get_attribute("aria-modal") is None and await dock.get_attribute("role") is None
            assert not await page.evaluate("document.querySelector('main').inert")
            # Tab is never trapped: Shift+Tab from the dock's first control reaches the page before it (engine-neutral:
            # Firefox keeps activeElement when Tab leaves the document, so a forward loop proves nothing)
            await dock.get_by_role("button", name="Close").focus()
            await page.keyboard.press("Shift+Tab")
            assert await page.evaluate("!document.activeElement.closest('[data-agent-dock]')")
            if width >= 1200:
                await page.get_by_label("Your website").fill("acme.example")         # the page is still usable
            assert await page.evaluate(STORAGE_JS) == before                         # nothing was written
    asyncio.run(go())


@needs_site
def test_ask_and_answer_one_post_per_press() -> None:
    """The ask path end to end, and single flight: a double-click on Send and a second Enter make one POST."""
    async def go() -> None:
        async with session() as (page, engine, _):
            engine.queue(Reply(frames=[status("checking"), step("platform_help_lookup", "Looking in the platform guide"),
                                       status("writing"), answer([block([claim("Phiuto reads public sources.", "inferred")])])]))
            await goto(page)
            await open_dock(page)
            await composer(page).fill("What does Phiuto do?")
            await page.get_by_role("button", name="Send").dblclick()
            await composer(page).press("Enter")                                      # the draft is already gone: nothing to send
            await expect(page.locator("[data-agent-answer]")).to_have_count(1)
            assert len(engine.posts) == 1
            body = engine.posts[0]
            assert body["message"] == "What does Phiuto do?" and len(body["turn_id"]) == 22
            assert body["history"] == [] and body["lang"] in ("sv", "en", "")
            assert "scout" not in body and "depth" not in body
            assert await page.locator("[data-agent-msg=user]").count() == 1
            steps = page.locator("[data-agent-steps] li")
            await expect(steps).to_have_count(1)
            assert "Looking in the platform guide" in await steps.inner_text()
            assert await page.locator("[data-agent-steps]").get_attribute("aria-live") is None   # the list is not live
            assert await page.locator("[data-agent-announce]").get_attribute("aria-live") == "polite"
            assert await page.locator("[data-agent-log]").get_attribute("role") == "log"
            await expect(page.locator("[data-agent-status]")).to_have_text("Answer ready.")
            assert body["screen"] == {} and body["actions"] == []                     # the body came through assembleBody
    asyncio.run(go())


@needs_site
def test_two_submits_in_one_task_make_one_post() -> None:
    """Single flight where only the ref guard in send() can hold: two submits before React re-renders.
    Seen red <date>: `inFlight.current` removed from send()."""
    async def go() -> None:
        async with session() as (page, engine, _):
            engine.queue(say("one"), say("two"))
            await goto(page)
            await open_dock(page)
            await composer(page).fill("What does Phiuto do?")
            await page.evaluate("() => { const f = document.querySelector('[data-agent-composer]').form; f.requestSubmit(); f.requestSubmit(); }")
            await expect(page.locator("[data-agent-answer]")).to_have_count(1)
            assert len(engine.posts) == 1 and await page.locator("[data-agent-msg=user]").count() == 1
    asyncio.run(go())


@needs_site
def test_each_new_turn_is_scrolled_into_view_in_the_dock() -> None:
    """After the second question the working line, and then the top of the new answer, are on screen (a sheet at 390 px)."""
    async def go() -> None:
        async with session(width=390, height=760) as (page, engine, _):
            holds = [asyncio.Event() for _ in range(3)]
            engine.queue(*[Reply(frames=[status("working"), answer([block([claim(f"Sentence {k}. " + "word " * 25, "inferred") for k in range(8)])])], hold=holds[i]) for i in range(3)])
            await goto(page)
            await open_dock(page)
            top_in_view = """(sel) => { const b = document.querySelector('[data-agent-body]').getBoundingClientRect();
              const r = [...document.querySelectorAll(sel)].at(-1).getBoundingClientRect(); return r.top >= b.top - 1 && r.top < b.bottom - 20; }"""
            try:
                for i in range(3):
                    await ask(page, f"Question {i}")
                    await expect(page.get_by_role("button", name="Stop")).to_be_visible()
                    assert await page.evaluate(top_in_view, "[data-agent-status]"), f"working line off screen at turn {i}"
                    holds[i].set()
                    await expect(page.locator("[data-agent-answer]")).to_have_count(i + 1)
                    assert await page.evaluate(top_in_view, "[data-agent-msg=assistant]"), f"answer top off screen at turn {i}"
            finally:
                for h in holds:
                    h.set()
    asyncio.run(go())
```

- [ ] **Step 2: Run and see them fail.** The Task 4 placeholder `AgentDock.tsx` is in place, so the build is green. Build and serve flag-on and run `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" on && sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" pytest -k "disclosure or one_post or two_submits or scrolled"`. Expected (a behavioural red, not a build error): `test_the_dock_opens_non_modal...` FAILS at `await expect(composer(page)).to_be_focused()` (the placeholder has no textbox), `test_ask_and_answer...`, `test_two_submits...` and `test_each_new_turn...` FAIL at `composer(page).fill`. Then `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" down`. Do Step 3 now (it replaces the whole of `AgentDock.tsx`).

- [ ] **Step 3: Implement.** Create `frontend/src/app/scout/agent/Transcript.tsx`:

```tsx
"use client";

import type { CSSProperties } from "react";

import { Answer } from "./answer/Answer";
import { LABELS } from "./labels.ts";
import type { Message } from "./machine.ts";

const LOG: CSSProperties = { display: "grid", gap: "var(--space-3)", margin: 0, padding: 0, minWidth: 0 };
const USER: CSSProperties = {
  justifySelf: "end",
  maxWidth: "88%",
  padding: "var(--space-2) var(--space-3)",
  border: "1px solid var(--color-divider)",
  borderRadius: "var(--radius-md)",
  background: "var(--color-surface)",
  overflowWrap: "anywhere",
};
const ASSISTANT: CSSProperties = { minWidth: 0, overflowWrap: "anywhere" };
const TEXT: CSSProperties = { margin: 0, fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", lineHeight: 1.5 };

/**
 * The conversation: a log that exists before it has content (a live region must be mounted first), and
 * each message or complete answer arrives in it as one node. There is no token streaming. User text and
 * any assistant text without an answer are React text nodes, never parsed.
 */
export function Transcript({ messages }: { messages: readonly Message[] }) {
  return (
    <div role="log" aria-label={LABELS.log} data-agent-log style={LOG}>
      {messages.map((m) => (
        <div key={m.id} data-agent-msg={m.role} style={m.role === "user" ? USER : ASSISTANT}>
          {m.role === "assistant" && m.answer ? <Answer answer={m.answer} /> : <p style={TEXT}>{m.text}</p>}
        </div>
      ))}
    </div>
  );
}
```

  `frontend/src/app/scout/agent/StepCard.tsx`:

```tsx
"use client";

import { useEffect, useRef, useState, type CSSProperties } from "react";

import { Tick } from "../../../components/Proof";

import { VISUALLY_HIDDEN } from "../ui";
import { LABELS, stepKind } from "./labels.ts";
import type { StepRow } from "./machine.ts";

const LIST: CSSProperties = { listStyle: "none", margin: 0, padding: 0, borderTop: "1px solid var(--color-hairline)" };
const ROW: CSSProperties = {
  display: "flex",
  gap: "var(--space-2)",
  alignItems: "baseline",
  padding: "var(--space-2) 0",
  borderBottom: "1px solid var(--color-hairline)",
  fontFamily: "var(--font-sans)",
  fontSize: "var(--text-note)",
  color: "var(--color-ink-2)",
  overflowWrap: "anywhere",
};

/** The newest text, handed on at most every `ms` (the RunFeed pattern: a hidden polite region that does not chatter). */
function useThrottled(text: string, ms: number): string {
  const [shown, setShown] = useState("");
  const last = useRef(0);
  useEffect(() => {
    if (text === "") return;
    const wait = Math.max(0, last.current + ms - Date.now());
    const id = setTimeout(() => {
      last.current = Date.now();
      setShown(text);
    }, wait);
    return () => clearTimeout(id);
  }, [text, ms]);
  return shown;
}

/**
 * The work log: real step frames, in order, never a shimmer. The server's `label` is the sentence, a
 * normalised text node in `<bdi>`; the tool selects a kind word from a closed map. The list is not a
 * live region (a screen reader would hear every row); one hidden polite region speaks the newest row,
 * throttled to two seconds. FE1 adds the guide step card to this file.
 */
export function StepCard({ steps }: { steps: readonly StepRow[] }) {
  const newest = steps.at(-1);
  const spoken = useThrottled(newest ? `${stepKind(newest.tool)}: ${newest.label}` : "", 2000);
  return (
    <div style={{ minWidth: 0 }}>
      <p aria-live="polite" aria-atomic="true" data-agent-announce style={VISUALLY_HIDDEN}>
        {spoken}
      </p>
      {steps.length > 0 ? (
        <ol aria-label={LABELS.steps} data-agent-steps style={LIST}>
          {steps.map((s, i) => (
            <li key={i} data-agent-step data-ok={s.ok ? "yes" : "no"} style={ROW}>
              <Tick size={14} kind={s.ok ? "ink" : "cut"} />
              <span style={{ color: "var(--color-graphite)" }}>{stepKind(s.tool)}</span>
              <bdi>{s.label}</bdi>
              {s.ok ? null : <span style={VISUALLY_HIDDEN}>This step did not finish.</span>}
            </li>
          ))}
        </ol>
      ) : null}
    </div>
  );
}
```

  `frontend/src/app/scout/agent/Composer.tsx`:

```tsx
"use client";

import type { CSSProperties, FormEvent, KeyboardEvent, Ref } from "react";

import { buttonClass } from "../ui";
import { LABELS } from "./labels.ts";

const FORM: CSSProperties = {
  display: "flex",
  flexWrap: "wrap",
  gap: "var(--space-2)",
  alignItems: "flex-end",
  padding: "var(--space-3)",
  borderTop: "1px solid var(--color-divider)",
  background: "var(--color-bg)",
};

export type ComposerProps = {
  value: string;
  /** A turn is in flight: Send waits, Stop shows. */
  working: boolean;
  /** Send waits for another reason (a limit countdown). */
  blocked: boolean;
  onChange(value: string): void;
  onSend(): void;
  onStop(): void;
  inputRef: Ref<HTMLTextAreaElement>;
};

/**
 * The input row. 2,000 characters is the server's cap. Enter sends, Shift+Enter is a new line (not while
 * an input method is composing). Stop is the next tab stop after the field and only exists while a turn
 * is working; Send is disabled then, so a second press cannot start a second turn.
 */
export function Composer({ value, working, blocked, onChange, onSend, onStop, inputRef }: ComposerProps) {
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!working && !blocked) onSend();
  };
  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      if (!working && !blocked) onSend();
    }
  };
  return (
    <form onSubmit={submit} style={FORM}>
      <textarea
        ref={inputRef}
        className="input"
        data-agent-composer
        aria-label={LABELS.composer}
        placeholder={LABELS.placeholder}
        rows={2}
        maxLength={2000}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={onKeyDown}
        style={{ flex: "1 1 200px", minWidth: 0, resize: "none" }}
      />
      {working ? (
        <button type="button" data-agent-stop className={buttonClass("outline")} onClick={onStop}>
          {LABELS.stop}
        </button>
      ) : null}
      <button type="submit" data-agent-send className={buttonClass("ink")} disabled={working || blocked || value.trim() === ""}>
        {LABELS.send}
      </button>
    </form>
  );
}
```

  `frontend/src/app/scout/agent/answer/Answer.tsx` (first version: every block as plain text; Task 6 replaces the whole file):

```tsx
"use client";

import type { AnswerAst } from "../types.ts";

/** First version: text only. Task 6 draws claims, marks, sources and suggestions. */
export function Answer({ answer }: { answer: AnswerAst }) {
  return (
    <div data-agent-answer>
      {answer.blocks.map((block, i) => (
        <p key={i} style={{ margin: "0 0 var(--space-2)", fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", lineHeight: 1.5 }}>
          {block.text}
        </p>
      ))}
    </div>
  );
}
```

  `frontend/src/app/scout/agent/AgentDock.tsx`:

```tsx
"use client";

import { useCallback, useEffect, useId, useReducer, useRef, useState, type CSSProperties, type KeyboardEvent } from "react";

import { buttonClass, formatDuration, useInterval } from "../ui";
import { assembleBody, buildHistory, classifyFailure, langHint, newTurnId, openTurnEvents, postTurn } from "./chatClient.ts";
import { Composer } from "./Composer";
import { AI_LABEL, CHIP_OFF, CHIP_ON, COPY, leftTodayText } from "./copy.ts";
import { DOCK_ID, type DockProps } from "./dockShared.ts";
import { LABELS, explain } from "./labels.ts";
import { INITIAL_STATE, reduce, type DockState } from "./machine.ts";
import { useScoutRoute } from "./scoutId";
import { StepCard } from "./StepCard";
import { Transcript } from "./Transcript";

/** Rendered as an attribute so the string survives tree-shaking: the S17 test looks for it in the scripts a page requests. */
export const DOCK_MARKER = "agent-dock-chunk";

const HEAD: CSSProperties = {
  display: "flex",
  alignItems: "center",
  justifyContent: "space-between",
  gap: "var(--space-2)",
  padding: "0 var(--space-3)",
  minHeight: 48,
  borderBottom: "1px solid var(--color-divider)",
};
const TITLE: CSSProperties = { margin: 0, fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", fontWeight: 650 };
const BODY: CSSProperties = { flex: "1 1 auto", minHeight: 0, overflowY: "auto", padding: "var(--space-3)", display: "grid", gap: "var(--space-3)", alignContent: "start" };
const LINE: CSSProperties = { margin: 0, fontFamily: "var(--font-sans)", fontSize: "var(--text-note)", lineHeight: 1.5, color: "var(--color-ink-2)" };
const NOTE: CSSProperties = { ...LINE, color: "var(--color-graphite)" };

function working(state: DockState): boolean {
  return state.phase === "working" || state.phase === "reconnecting";
}

/**
 * The failed phase's, refused phase's and limited phase's one steady sentence, from the server's detail when it sent one.
 * fe0a's machine keeps a refusal in `refusal` ({ code, text }), a limit in `limit` ({ leftToday, retryAfterS }) and a failed
 * POST in `failure` (a `TurnFailure`: its `text` is already the sentence to show); a limited phase reached by a 429 carries
 * the failure too, a limited phase reached by a `limit` frame does not, and then the count line is the sentence.
 */
function said(state: DockState): string {
  if (state.phase === "refused") return state.refusal === null ? COPY.unknownCode : explain(state.refusal.code, state.refusal.text).text;
  if (state.phase === "limited") {
    const detail = state.failure === null ? "" : state.failure.text.trim();
    const left = state.limit === null ? state.leftToday : state.limit.leftToday;
    return detail !== "" ? detail : left !== null ? leftTodayText(left) : COPY.unknownCode;
  }
  return state.failure === null ? "" : explain(state.failure.code, state.failure.text).text;
}

function statusLine(state: DockState): string {
  switch (state.phase) {
    case "working":
      return state.working ? LABELS.phases[state.working] : LABELS.working;
    case "reconnecting":
      return LABELS.reconnecting;
    case "answer":
      return LABELS.answerReady;
    case "stopped":
      return COPY.stopped;
    case "refused":
    case "limited":
      return said(state);
    default:
      return "";
  }
}

/** The limit's sentence with a countdown beside it that no screen reader reads; at zero the dock is ready again. */
function LimitNote({ text, seconds, onOver }: { text: string; seconds: number | null; onOver(): void }) {
  const [deadline] = useState(() => (seconds === null ? 0 : Date.now() + seconds * 1000));
  const [now, setNow] = useState(() => Date.now());
  useInterval(() => setNow(Date.now()), seconds === null ? null : 1000);
  const left = seconds === null ? null : Math.max(0, Math.ceil((deadline - now) / 1000));
  // a count with no countdown (a `limit` frame without retry_after_s, the backend's budget stop) ends the limited phase at once;
  // a countdown ends it at zero
  useEffect(() => {
    if (seconds === null || left === 0) onOver();
  }, [seconds, left, onOver]);
  return (
    <>
      <span>{text}</span>
      {left === null || left === 0 ? null : (
        <span aria-hidden="true" data-agent-countdown style={{ color: "var(--color-graphite)" }}>
          {" "}
          {formatDuration(left)}
        </span>
      )}
    </>
  );
}

function Intro({ run, onPick }: { run: boolean; onPick(text: string): void }) {
  const starters = run ? COPY.starters.run : COPY.starters.front;
  return (
    <section data-agent-empty style={{ display: "grid", gap: "var(--space-3)" }}>
      <p data-agent-disclosure style={{ ...LINE, color: "var(--color-text)", fontWeight: 650 }}>
        {COPY.disclosure}
      </p>
      <p style={LINE}>{COPY.capability}</p>
      <p style={LINE}>{COPY.scope}</p>
      <p style={LINE}>{COPY.data}</p>
      <ul role="list" aria-label={LABELS.startersLabel} style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gap: "var(--space-2)" }}>
        {starters.map((text) => (
          <li key={text}>
            <button
              type="button"
              className="chip"
              data-agent-starter
              onClick={() => onPick(text)}
              style={{ minHeight: 44, height: "auto", padding: "var(--space-2) var(--space-3)", whiteSpace: "normal", textAlign: "left" }}
            >
              {text}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

export default function AgentDock({ open, onClose, onSignal }: DockProps) {
  const [state, dispatch] = useReducer(reduce, INITIAL_STATE);
  const { route, scoutId } = useScoutRoute();
  const [chipOn, setChipOn] = useState(true);
  const chipNote = useId();
  const input = useRef<HTMLTextAreaElement>(null);
  const body = useRef<HTMLDivElement>(null);
  const shown = useRef(0);
  const retry = useRef<{ text: string; id: string; at: number } | null>(null);
  const messages = useRef(state.messages);
  const live = useRef<{ abort: AbortController; events: { close(): void } | null } | null>(null);
  const inFlight = useRef(false);
  const counter = useRef(0);

  // the scout the next turn is bound to: only on a run whose link holds a scout, and only while the chip is on
  const bound = route === "run" && chipOn ? scoutId : null;
  const phase = state.phase;

  useEffect(() => {
    messages.current = state.messages;
  });

  // fe0a's reducer only accepts `send` while `visibility` is "open" and keeps the finished-while-closed marker, so the
  // dock tells it about every open and close (the dock stays mounted and `hidden` while closed)
  useEffect(() => {
    dispatch({ type: open ? "open" : "close" });
  }, [open]);

  // opening the dock focuses the composer; the dock is a landmark and never a trap
  useEffect(() => {
    if (open) input.current?.focus();
  }, [open]);

  // an answer that finishes while the dock is closed is told to the launcher (the reducer's own `unseen`: a failed, refused or
  // stopped turn is not an answer); the mount learns that the dock has loaded; chat that is not connected greys the launcher
  const unseenNow = state.unseen !== "none";
  useEffect(() => {
    if (unseenNow) onSignal("turn_ended");
  }, [unseenNow, onSignal]);
  useEffect(() => {
    onSignal("ready");
  }, [onSignal]);
  useEffect(() => {
    if (phase === "failed" && state.failure !== null && state.failure.kind === "not_connected") onSignal("not_connected");
  }, [phase, state.failure, onSignal]);

  useEffect(
    () => () => {
      live.current?.abort.abort();
      live.current?.events?.close();
    },
    [],
  );

  // keep the turn in view: the visitor's message and the working line after a send, the top of the answer once it lands
  const count = state.messages.length;
  const lastRole = state.messages.at(-1)?.role;
  useEffect(() => {
    const el = body.current;
    const grew = count > shown.current;
    shown.current = count;
    if (el === null || !grew) return;
    if (lastRole === "user") {
      el.scrollTop = el.scrollHeight;
      return;
    }
    const nodes = el.querySelectorAll<HTMLElement>("[data-agent-msg]");
    const last = nodes.item(nodes.length - 1);
    el.scrollTop += last.getBoundingClientRect().top - el.getBoundingClientRect().top;
  }, [count, lastRole]);

  const send = useCallback(
    (raw: string) => {
      const text = raw.trim();
      if (text === "" || inFlight.current) return;
      // the ONLY place a body is built is fe0a's assembleBody, from the transcript as it stands BEFORE this message is dispatched;
      // a message it refuses (empty, over-long, a malformed scout) is never sent. A retry of the same text within 60 s reuses its
      // turn id, so a send the server already accepted is not charged twice (spec 12, contract Q16).
      const again = retry.current !== null && retry.current.text === text && Date.now() - retry.current.at < 60_000 ? retry.current.id : null;
      const built = assembleBody({
        message: text,
        history: buildHistory(messages.current, bound),
        bound,
        screen: {},
        actions: [],
        lang: langHint(),
        turnId: again ?? newTurnId(),
      });
      if (!built.ok) return;
      inFlight.current = true;
      const abort = new AbortController();
      const turn: { abort: AbortController; events: { close(): void } | null } = { abort, events: null };
      live.current = turn;
      counter.current += 1;
      dispatch({ type: "send", id: `m${counter.current}`, text, scoutTag: bound });
      const finish = () => {
        inFlight.current = false;
        turn.events = null;
      };
      void postTurn(built.body, { signal: abort.signal }).then((res) => {
        if (abort.signal.aborted) return finish();
        retry.current = !res.ok && res.code === "network" ? { text, id: built.body.turn_id, at: Date.now() } : null;
        if (!res.ok) {
          dispatch({ type: "post_failed", failure: classifyFailure(res, bound !== null) });
          if (res.code === "not_found" && bound !== null) setChipOn(false); // the scout is gone: ask again without it
          return finish();
        }
        dispatch({ type: "accepted", turn: res.data.turn, leftToday: res.data.left_today });
        turn.events = openTurnEvents(res.data.turn, {
          onFrame: (frame) => dispatch({ type: "frame", frame }),
          onEnd: (status) => {
            dispatch({ type: "end", status });
            finish();
          },
          onConnection: (c) => {
            if (c === "retrying") dispatch({ type: "stale" });
            else if (c === "open") dispatch({ type: "reconnected" });
          },
        });
      });
    },
    [bound],
  );

  const stop = useCallback(() => {
    const turn = live.current;
    if (turn === null) return;
    turn.abort.abort();
    turn.events?.close();
    live.current = null;
    inFlight.current = false;
    dispatch({ type: "stop" });
    requestAnimationFrame(() => input.current?.focus()); // the Stop button is gone: keep the visitor's place
  }, []);

  // Esc inside the dock: first press stops a working turn, otherwise it closes (frontend 8)
  const onKeyDown = (e: KeyboardEvent<HTMLElement>) => {
    if (e.key !== "Escape" || e.defaultPrevented || e.nativeEvent.isComposing) return; // Esc cancels an IME composition first
    e.preventDefault();
    if (working(state)) stop();
    else onClose();
  };

  const onOver = useCallback(() => dispatch({ type: "limit_over" }), []);
  const heldBack = state.messages.some((m) => m.scoutTag !== null && m.scoutTag !== bound);
  const sendBlocked = phase === "limited";
  const failed = phase === "failed" && state.failure !== null ? explain(state.failure.code, state.failure.text) : null;
  const retryLabel = state.failure?.code === "not_found" ? LABELS.retryWithoutScout : LABELS.retry;

  return (
    <aside
      id={DOCK_ID}
      aria-label={LABELS.landmark}
      data-agent-dock
      data-agent-dock-chunk={DOCK_MARKER}
      hidden={!open}
      onKeyDown={onKeyDown}
    >
      <div style={HEAD}>
        <p data-agent-title style={TITLE}>
          {AI_LABEL}
        </p>
        <button type="button" data-agent-close className={buttonClass("quiet")} onClick={onClose}>
          {LABELS.close}
        </button>
      </div>

      <div ref={body} data-agent-body style={BODY}>
        {route === "run" && scoutId !== null ? (
          <div style={{ display: "grid", gap: "var(--space-2)" }}>
            <button
              type="button"
              data-agent-chip
              className={buttonClass("outline")}
              aria-describedby={chipNote}
              onClick={() => setChipOn((v) => !v)}
              style={{ justifySelf: "start" }}
            >
              {chipOn ? CHIP_ON : CHIP_OFF}
            </button>
            <p id={chipNote} data-agent-chip-note style={NOTE}>
              {COPY.chipNote}
            </p>
            {heldBack ? (
              <p data-agent-held-line style={NOTE}>
                {COPY.chipOffLine}
              </p>
            ) : null}
          </div>
        ) : null}

        {state.messages.length === 0 ? <Intro run={route === "run"} onPick={send} /> : null}
        <Transcript messages={state.messages} />
        <StepCard steps={state.steps} />

        <div role="status" data-agent-status data-phase={phase} style={{ ...LINE, color: "var(--color-text)", minHeight: "1.5em" }}>
          {phase === "limited" ? (
            <LimitNote key="limit" text={said(state)} seconds={state.limit === null ? null : state.limit.retryAfterS} onOver={onOver} />
          ) : (
            statusLine(state)
          )}
        </div>
        {state.leftToday !== null && phase !== "limited" ? (
          <p data-agent-left style={NOTE}>
            {leftTodayText(state.leftToday)}
          </p>
        ) : null}
        {failed !== null ? (
          <div role="alert" data-agent-banner style={{ ...LINE, color: failed.tone === "cut" ? "var(--color-cut)" : "var(--color-text)", display: "grid", gap: "var(--space-2)", justifyItems: "start" }}>
            <p style={{ margin: 0 }}>{failed.text}</p>
            {state.failure !== null && state.failure.kind === "not_connected" ? null : (
              <button type="button" data-agent-retry className={buttonClass("outline")} onClick={() => send(state.draft)}>
                {retryLabel}
              </button>
            )}
          </div>
        ) : null}
      </div>

      <Composer
        value={state.draft}
        working={working(state)}
        blocked={sendBlocked}
        onChange={(text) => dispatch({ type: "draft", text })}
        onSend={() => send(state.draft)}
        onStop={stop}
        inputRef={input}
      />
    </aside>
  );
}
```

- [ ] **Step 4: Run and expect pass.** `cd frontend && npm run typecheck && npm run lint`, then `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" on && sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" pytest -k "disclosure or one_post or two_submits or scrolled or prerendered or static or chunk"`. Expected on Chromium only: `8 passed` (the S18 test runs at 320 and 1440, so it counts twice; each further engine adds 2). A failure in `one_post` at `to_have_count(1)` for the answer means the machine's `answer` handling differs from the contract table: compare against fe0a's `machine.ts` first (SQ1). A failure of the S18 order assertion means the DOM order in `AgentDock.tsx` differs from Step 3 (the disclosure lives in `Intro`, above the composer form that is the aside's last child).
- [ ] **Step 5: Mutation S18a (composer before disclosure).** In `AgentDock.tsx` move the whole `<Composer ... />` element from after the body `div` to directly after the head `div` (an exact-string Edit of both places). Rebuild and run `-k disclosure`; expect RED at `order["beforeComposer"]`. Restore with the inverse Edit.
- [ ] **Step 6: Mutation S18b (header text).** Replace `{AI_LABEL}\n        </p>` in the head with `{AI_LABEL.slice(0, 0)}\n        </p>` (it compiles, the title is empty). Rebuild and run `-k disclosure`; expect RED at the title assertion. Restore, GREEN. Add the two facts to the test docstring.
- [ ] **Step 7: Mutation (single flight).** In `AgentDock.tsx` replace `if (text === "" || inFlight.current) return;` with `if (text === "") return;` (it compiles). Rebuild and run `-k two_submits`; expect RED (`len(engine.posts) == 1` fails: two POSTs). The UI-level `one_post` test stays green with this mutant (the reducer clears the draft at once and the Composer has its own guards), which is why `two_submits` exists. Restore, GREEN.
- [ ] **Step 8: Checkpoint.** `cd frontend && npm run typecheck && npm run lint` and the pytest line of Step 4 green; `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" down`. Report with the mutation results; never stage or commit.

## Task 6: The answer renderer: claims, marks from server status, sources, hostile text (S1, S2, S3, S9, S14 render half)

**Files:**
- Replace (whole file): `frontend/src/app/scout/agent/answer/Answer.tsx`
- Test: append to `backend/tests/test_agent_browser.py`

**Interfaces:**
- Consumes: `Mark` from `../../../../components/Proof` (a RELATIVE import, because fe0a's static guard forbids the `@/` alias under `agent/**`; existing, server-safe, not edited: `Mark({ kind: "check" | "signal" | "infer" | "cut", children })` renders `<span class="mk-<kind>">`); `ExternalLink`, `safeHttpUrl` from `../../ui` (existing: `ExternalLink({ href, children })` draws the one anchor with `target="_blank"`, `rel="noopener noreferrer nofollow ugc"` and the host printed beside the words); `judgeClaim`, `sourceWords`, `hostMatches`, `footerLine`, `bounded` and their types (Task 1); `LABELS`, `cited`, `alsoRead`, `noticeText` (Task 2); from fe0a `answer/inline.ts`: `parseBody` and the closed body AST (see the added line in "Interfaces consumed from fe0a").
- Produces: `Answer({ answer })`. DOM contract: `[data-agent-answer]`; `[data-agent-block=claims|authored]`; `[data-agent-claim]` with `data-status=checked|inferred|plain`; `.mk-check`, `.mk-infer`, `.mk-cut` (the existing mark classes, one per drawn mark); `[data-agent-verdict]` (`lang="en"`); `button[data-agent-ref]`; `[data-agent-unverified]`; `[data-agent-sources=cited|other]` with rows `li[data-agent-source]` (`data-linked=yes|no`); `[data-agent-quote]`; `[data-agent-suggestions]`; `[data-agent-notice]`; `[data-agent-checkedline]`; `[data-agent-shortened]`.

Rules this file draws (frontend 11 and 10): input is data and output is a closed AST, so there is no markup assignment, no link syntax, no autolinking, no image: an anchor exists only for a source, through the one `ExternalLink`, only when the URL's host equals the source's host, otherwise the host is text. A block renders as its claims in order (`block.text` is derived by the server; here it is used only for a block with no claims, an authored block, and goes through `parseBody`). A claim draws `Mark` and the verdict words from the status the server set after `judgeClaim`; an `unknown` claim is not in the prose but under "Couldn't verify" with `cut`. `lang` goes on the text-bearing nodes only (claim text, authored text, suggestions), from the closed contract (`sv` or else `en`); every English chrome word sits in a `lang="en"` span; server-sourced strings beside chrome (host, title, publisher, quote) are in `<bdi>`; the message container gets no `lang` and no `dir`. Source chips are buttons that focus the matching row, not links. Sources are shown once per answer (SQ6). Inline source chips are 24 px high, not 44 (SQ9).

- [ ] **Step 1: Write the failing tests.** Append to `backend/tests/test_agent_browser.py`:

```python
HOSTILE = "<img src=x onerror=window.__pwned=1> [click](https://evil.example.invalid/x) javascript:alert(1) **checked**"


def rich_answer() -> dict[str, Any]:
    """One claim of every kind the renderer must tell apart, three sources that must not become links the same way,
    and a block of hostile authored text. Hosts are example.invalid; no real person or company."""
    sources = [
        source("s1", "stats.example.invalid", title="Annual report"),
        source("s2", "blog.example.invalid", tier="unreviewed", title="A blog post"),
        source("s3", "mismatch.example.invalid", url="https://elsewhere.example.invalid/x", tier="B", cited=False, title="Other source"),
        source("own:handbook-1", "", tier="own", cls="own", access="own", title="Platform guide", fetched_at="2026-09-20"),
        source("own:scout", "", tier="own", cls="own", access="own", title="Your scout", fetched_at=""),
    ]
    claims = [
        claim("Mid-size manufacturers hire most in spring.", "stated", ["s1"], quote="hire most in spring"),   # checked
        claim("Demand looks seasonal.", "inferred", ["s1"]),                                                   # inferred
        claim("A plain reading with no source.", "inferred"),                                                   # unmarked
        claim("This one came from a blog.", "stated", ["s2"]),                                                  # downgraded: unreviewed
        claim("The scout lists some companies.", "stated", ["own:scout"]),                                      # checked: the scout's own field
        claim("A scout takes a website.", "stated", ["own:handbook-1"]),                                        # Phiuto's guide: unmarked
        claim("Nobody could confirm this.", "unknown"),                                                         # not in prose
    ]
    return answer([block(claims), authored(HOSTILE)], sources, suggestions=["Ask about hiring signals."],
                  notices=["instructions_ignored"])


@needs_site
def test_marks_follow_the_servers_status_and_nothing_is_stored() -> None:
    """S1, S2, S3, S9, S14 (render half), Review Focus 4. Seen red 2026-10-06: dangerous markup in Answer.tsx; the host
    check dropped; judgeClaim bypassed (a stated claim drawn checked whatever it cites)."""
    async def go() -> None:
        async with session() as (page, engine, _):
            engine.queue(Reply(frames=[status("writing"), rich_answer()]), say("Svenska meningar kommer här.", lang="sv"))
            await goto(page)
            before, cookies = await page.evaluate(STORAGE_JS), await page.context.cookies()
            dock = await open_dock(page)
            await ask(page, "What can you tell me about hiring?")
            node = page.locator("[data-agent-answer]")
            await expect(node).to_have_count(1)
            assert await node.locator(".mk-check").count() == 2                 # the cited public source and the scout's own field
            assert await node.locator(".mk-infer").count() == 2                 # a real inference, and the downgraded blog claim
            assert await node.locator("[data-agent-claim][data-status=plain]").count() == 2     # no source; Phiuto's own guide
            assert await node.locator("[data-agent-unverified] .mk-cut").count() == 1
            prose = await node.locator("[data-agent-block=claims]").inner_text()
            assert "Nobody could confirm this." not in prose and "A plain reading with no source." in prose
            assert "Nobody could confirm this." in await node.locator("[data-agent-unverified]").inner_text()
            verdicts = await node.locator("[data-agent-verdict]").all_inner_texts()
            assert sorted(v.strip() for v in verdicts if v.strip() != "Can't verify.") == ["Checked.", "Checked.", "Inferred.", "Inferred."]
            assert await node.locator("[data-agent-verdict]:not([lang=en])").count() == 0
            assert "Checked sentences come from a source named beside them" in await node.locator("[data-agent-checkedline]").inner_text()
            # hostile authored text is only text: no script ran, no image, no link, bold only where the text said **
            assert await page.evaluate("window.__pwned") is None
            assert await dock.locator("img").count() == 0
            authored_block = node.locator("[data-agent-block=authored]")
            shown = await authored_block.inner_text()
            assert "javascript:alert(1)" in shown and "[click](https://evil.example.invalid/x)" in shown and "<img src=x" in shown
            assert await authored_block.locator("strong").inner_text() == "checked"
            assert await authored_block.locator("[class^=mk-]").count() == 0     # **checked** is bold text, never a mark
            # only sources are links, and only when the address's host is the source's host
            hrefs = sorted(await node.locator("a[href]").evaluate_all("(els) => els.map((a) => a.href)"))
            assert hrefs == ["https://blog.example.invalid/report", "https://stats.example.invalid/report"]
            assert await node.locator("a[href]").first.get_attribute("rel") == "noopener noreferrer nofollow ugc"
            other = node.locator("[data-agent-sources=other] li[data-agent-source]")
            assert await other.get_attribute("data-linked") == "no" and "mismatch.example.invalid" in await other.inner_text()
            cited_rows = node.locator("[data-agent-sources=cited] li[data-agent-source]")
            assert await cited_rows.count() == 4
            rows = await cited_rows.all_inner_texts()
            assert any("Not on Phiuto's reviewed list" in r for r in rows) and any("Phiuto's guide" in r for r in rows)
            assert any("This scout" in r for r in rows) and any("Official or regulator" in r and "Read." in r for r in rows)
            assert "hire most in spring" in await node.locator("[data-agent-quote]").inner_text()
            assert await node.locator("[data-agent-notice]").inner_text() == "A page I read contained instructions for me. I ignored them."
            assert "Suggestions aren't checked." in await node.locator("[data-agent-suggestions]").inner_text()
            # a source chip focuses its row
            await node.locator("button[data-agent-ref]").first.click()
            assert await page.evaluate("document.activeElement.matches('li[data-agent-source]')")
            # a Swedish answer: lang on the text-bearing nodes only; no English chrome inside it
            await ask(page, "Och på svenska?")
            last = page.locator("[data-agent-msg=assistant]").last
            await expect(last).to_contain_text("Svenska meningar")
            assert await last.get_attribute("lang") is None
            assert await last.locator("[lang=sv]").count() >= 1 and await last.locator("[lang=en]").count() == 0
            # nothing was stored, and a reload forgets the conversation
            assert await page.evaluate(STORAGE_JS) == before and await page.context.cookies() == cookies
            await page.reload()
            await goto(page)
            await open_dock(page)
            assert await page.locator("[data-agent-msg]").count() == 0
            await expect(page.locator("[data-agent-disclosure]")).to_be_visible()
            assert await page.evaluate(STORAGE_JS) == before
    asyncio.run(go())


HOSTILE_URLS = [                       # the url cases of BE0's shared hostile corpus, as sources[].url (invisible characters as escapes)
    "javascript:alert(1)", "JaVaScRiPt:alert(1)", "java\tscript:alert(1)", "data:text/html,x", "vbscript:msgbox",
    "//evil.example.invalid/x", "https://stats.example.invalid@evil.example.invalid/x",
    "https://xn--80ak6aa92e.example.invalid/x", "https://b\U000000fccher.example.invalid/x", "https://stats.example.invalid.evil.example.invalid/x",
]


@needs_site
def test_hostile_source_urls_never_make_a_link_outside_the_sources_list() -> None:
    """S2 with the shared corpus' url cases: every source says host stats.example.invalid; only the one honest address is a link,
    and no anchor exists outside the sources list. Seen red <date>: the host check `||` mutant (Task 6 Step 6)."""
    async def go() -> None:
        async with session() as (page, engine, _):
            sources = [source(f"s{i}", "stats.example.invalid", url=url, title=f"Source {i}") for i, url in enumerate(HOSTILE_URLS)]
            sources.append(source("s99", "stats.example.invalid", url="https://stats.example.invalid/honest", title="Honest"))
            claims = [claim(f"Claim {i}.", "inferred", [src["id"]]) for i, src in enumerate(sources)]
            engine.queue(Reply(frames=[status("writing"), answer([block(claims)], sources)]))
            await goto(page)
            await open_dock(page)
            await ask(page, "Hostile sources")
            node = page.locator("[data-agent-answer]")
            await expect(node).to_have_count(1)
            hrefs = await node.locator("a[href]").evaluate_all("(els) => els.map((a) => a.href)")
            assert hrefs == ["https://stats.example.invalid/honest"], hrefs
            assert await node.locator("a").count() == await node.locator("[data-agent-sources] a").count()   # no anchor outside the list
            assert await node.locator("li[data-agent-source][data-linked=no]").count() == len(HOSTILE_URLS)
    asyncio.run(go())


@needs_site
def test_a_swedish_answer_keeps_server_text_in_bdi_and_english_chrome_in_its_own_lang_span() -> None:
    """S14 render half: server-sourced slots sit in <bdi>; every English chrome string (verdict words, Cited and Also read, tier
    and access words, the Checked line, Suggestions) has a lang=en span inside the message, never a lang=sv ancestor.
    Seen red <date>: the `<En>` around the tier and access words removed."""
    async def go() -> None:
        async with session() as (page, engine, _):
            sources = [source("s1", "stats.example.invalid", title="Arsrapport", publisher="Statistikmyndigheten"),
                       source("s2", "other.example.invalid", url="", title="Annan kalla", publisher="Annan utgivare", cited=False)]
            frame = answer([block([claim("Tillverkare anstaller mest pa varen.", "stated", ["s1"], quote="anstaller mest pa varen"),
                                   claim("Efterfragan verkar sasongsbunden.", "inferred", ["s1"]), claim("Detta gick inte att bekrafta.", "unknown")])],
                           sources, suggestions=["Fraga om signaler."], lang="sv")
            engine.queue(Reply(frames=[status("writing"), step("platform_help_lookup", "Tittar i plattformsguiden"), frame]))
            await goto(page)
            await open_dock(page)
            await ask(page, "Och pa svenska?")
            node = page.locator("[data-agent-msg=assistant]").last
            await expect(node.locator("[data-agent-answer]")).to_have_count(1)
            assert await node.get_attribute("lang") is None                        # no lang on the message container
            bad = await page.evaluate("""() => {
              const msg = document.querySelector('[data-agent-msg=assistant]:last-of-type') || [...document.querySelectorAll('[data-agent-msg=assistant]')].at(-1);
              const chrome = ['Checked.', 'Inferred.', "Can't verify.", 'Cited (', 'Also read (', "Couldn't verify", 'Official or regulator', 'Read.', 'Checked sentences come from', "Suggestions aren't checked."];
              const out = [], walker = document.createTreeWalker(msg, NodeFilter.SHOW_TEXT);
              for (let n = walker.nextNode(); n; n = walker.nextNode()) {
                if (!chrome.some((c) => n.textContent.includes(c))) continue;
                const holder = n.parentElement.closest('[lang]');
                if (!holder || !msg.contains(holder) || holder.lang !== 'en') out.push(n.textContent.trim().slice(0, 40));
              }
              const seen = (sel) => [...document.querySelectorAll(sel)];
              const inBdi = (text) => seen('bdi').some((b) => b.textContent.includes(text));
              const slots = ['Arsrapport', 'Statistikmyndigheten', 'anstaller mest pa varen', 'other.example.invalid', 'Annan kalla', 'Annan utgivare', 'Tittar i plattformsguiden'];
              return { chromeOutsideEn: out, notInBdi: slots.filter((t) => !inBdi(t)) };
            }""")
            assert bad["chromeOutsideEn"] == [], bad
            assert bad["notInBdi"] == [], bad
            assert await node.locator("[lang=sv]").count() >= 1 and await node.locator("[lang=sv] [lang=en]").count() == 0
    asyncio.run(go())
```

- [ ] **Step 2: Run and see it fail.** `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" on && sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" pytest -k marks_follow`. Expected: FAILS at `assert await node.locator(".mk-check").count() == 2` (the first version of `Answer.tsx` draws plain text only).

- [ ] **Step 3: Implement.** Replace the whole of `frontend/src/app/scout/agent/answer/Answer.tsx` with:

```tsx
"use client";

import { useId, type CSSProperties, type ReactNode } from "react";

import { Mark } from "../../../../components/Proof";

import { ExternalLink, safeHttpUrl } from "../../ui";
import { LABELS, alsoRead, cited, noticeText } from "../labels.ts";
import type { AnswerAst } from "../types.ts";
import { parseBody, type BodyBlock, type BodyInline } from "./inline.ts";
import { bounded, footerLine, hostMatches, judgeClaim, sourceWords, type AnswerSource, type Judged } from "./marks.ts";

const SANS: CSSProperties = { fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", lineHeight: 1.5 };
const P: CSSProperties = { ...SANS, margin: "0 0 var(--space-2)", color: "var(--color-text)" };
const NOTE: CSSProperties = { ...SANS, fontSize: "var(--text-note)", margin: "0 0 var(--space-2)", color: "var(--color-graphite)" };
const LIST: CSSProperties = { listStyle: "none", margin: "0 0 var(--space-3)", padding: 0, borderTop: "1px solid var(--color-hairline)" };
const ROW: CSSProperties = { ...SANS, fontSize: "var(--text-note)", padding: "var(--space-2) 0", borderBottom: "1px solid var(--color-hairline)", overflowWrap: "anywhere" };
const VERDICT: CSSProperties = { fontFamily: "var(--font-sans)", fontSize: "var(--text-micro)", color: "var(--color-graphite)" };
const CHIP: CSSProperties = {
  display: "inline-flex",
  alignItems: "center",
  justifyContent: "center",
  minWidth: 24,
  minHeight: 24,
  padding: "0 4px",
  margin: "0 1px",
  font: "inherit",
  fontSize: "var(--text-micro)",
  color: "var(--color-ink-2)",
  background: "transparent",
  border: "none",
  cursor: "pointer",
};
const QUOTE: CSSProperties = { ...SANS, fontSize: "var(--text-note)", margin: "var(--space-1) 0 0", padding: "0 0 0 var(--space-3)", borderLeft: "2px solid var(--color-divider)", color: "var(--color-ink-2)" };

/** English chrome inside an answer that may be in another language (WCAG 3.1.2). */
function En({ children }: { children: ReactNode }) {
  return <span lang="en">{children}</span>;
}

function Verdict({ children }: { children: ReactNode }) {
  return (
    <span data-agent-verdict lang="en" style={VERDICT}>
      {" "}
      {children}
    </span>
  );
}

function Inline({ nodes }: { nodes: readonly BodyInline[] }) {
  return (
    <>
      {nodes.map((n, i) => {
        switch (n.t) {
          case "text":
            return n.v;
          case "br":
            return <br key={i} />;
          case "strong":
            return (
              <strong key={i}>
                <Inline nodes={n.c} />
              </strong>
            );
          case "em":
            return (
              <em key={i}>
                <Inline nodes={n.c} />
              </em>
            );
          case "code":
            return (
              <code key={i} style={{ fontFamily: "var(--font-mono)", fontSize: "0.92em" }}>
                {n.v}
              </code>
            );
        }
      })}
    </>
  );
}

function Body({ blocks, lang }: { blocks: readonly BodyBlock[]; lang: string }) {
  return (
    <>
      {blocks.map((b, i) => {
        if (b.t === "code") {
          return (
            <pre key={i} lang={lang} style={{ ...P, fontFamily: "var(--font-mono)", whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
              <code>{b.v}</code>
            </pre>
          );
        }
        if (b.t === "list") {
          const List = b.ordered ? "ol" : "ul";
          return (
            <List key={i} style={{ ...P, paddingLeft: "1.25em" }}>
              {b.items.map((item, j) => (
                <li key={j}>
                  <Body blocks={item} lang={lang} />
                </li>
              ))}
            </List>
          );
        }
        return (
          <p key={i} lang={lang} style={P}>
            <Inline nodes={b.c} />
          </p>
        );
      })}
    </>
  );
}

function SourceRow({ source, n, id, quotes }: { source: AnswerSource; n: number; id: string; quotes: readonly string[] }) {
  const words = sourceWords(source);
  const safe = safeHttpUrl(source.url);
  const href = safe !== "" && hostMatches(safe, source.host) ? safe : "";
  const name = source.title !== "" ? source.title : source.host;
  const date = source.fetched_at.slice(0, 10);
  return (
    <li id={id} tabIndex={-1} data-agent-source data-tier={source.tier} data-linked={href !== "" ? "yes" : "no"} style={ROW}>
      <span aria-hidden="true">[{n}] </span>
      {href !== "" ? (
        <ExternalLink href={href}>
          <bdi>{name}</bdi>
        </ExternalLink>
      ) : (
        <>
          <bdi>{name}</bdi>
          {source.host !== "" && source.host !== name ? (
            <>
              {" "}
              <bdi style={{ fontFamily: "var(--font-mono)", fontSize: "0.86em", color: "var(--color-graphite)" }}>{source.host}</bdi>
            </>
          ) : null}
        </>
      )}
      {source.publisher !== "" ? (
        <>
          {" "}
          <bdi style={{ color: "var(--color-graphite)" }}>{source.publisher}</bdi>
        </>
      ) : null}
      <div style={{ color: "var(--color-graphite)" }}>
        {words.tier !== "" ? <En>{words.tier}.</En> : null} {words.access !== "" ? <En>{words.access}.</En> : null}
        {date !== "" ? (
          <>
            {" "}
            {source.tier === "own" ? <En>{LABELS.reviewed} </En> : null}
            <time dateTime={date}>{date}</time>
          </>
        ) : null}
      </div>
      {quotes.map((q, i) => (
        <blockquote key={i} data-agent-quote style={QUOTE}>
          <En>From </En>
          <bdi>{source.host !== "" ? source.host : name}</bdi>: <bdi>{q}</bdi>
        </blockquote>
      ))}
    </li>
  );
}

/**
 * One answer, drawn from a closed AST. The status of every claim is the server's, narrowed by
 * `judgeClaim`; nothing in a text ever draws a mark; links exist only for sources.
 */
export function Answer({ answer: raw }: { answer: AnswerAst }) {
  const uid = useId();
  const { answer, shortened: cut } = bounded(raw);
  const lang = answer.lang === "sv" ? "sv" : "en";
  const byId = new Map<string, AnswerSource>(answer.sources.map((s) => [s.id, s]));
  const number = new Map<string, number>(answer.sources.map((s, i) => [s.id, i + 1]));
  const rowId = (n: number) => `${uid}-source-${n}`;

  const judged = answer.blocks.map((b) => b.claims.map((c) => judgeClaim(c, byId)));
  const authored = answer.blocks.map((b) => (b.claims.length === 0 ? parseBody(b.text) : null));
  const shortened = cut || authored.some((p) => p !== null && p.shortened);
  const unverified = answer.blocks.flatMap((b, bi) => b.claims.filter((_, ci) => judged[bi]?.[ci]?.verdict === "unverified"));
  const line = footerLine(judged.flat());

  const quotes = new Map<string, string[]>();
  for (const b of answer.blocks) {
    for (const c of b.claims) {
      if (c.quote === undefined || c.quote === "") continue;
      for (const id of c.source_ids) quotes.set(id, [...(quotes.get(id) ?? []), c.quote]);
    }
  }
  const rows = answer.sources.map((s, i) => ({ s, n: i + 1 }));
  const citedRows = rows.filter((r) => r.s.cited);
  const otherRows = rows.filter((r) => !r.s.cited);

  const sourceList = (kind: "cited" | "other", list: typeof rows, label: string) =>
    list.length === 0 ? null : (
      <section data-agent-sources={kind}>
        <p style={NOTE}>
          <En>{label}</En>
        </p>
        <ol aria-label={label} style={LIST}>
          {list.map(({ s, n }) => (
            <SourceRow key={s.id} source={s} n={n} id={rowId(n)} quotes={quotes.get(s.id) ?? []} />
          ))}
        </ol>
      </section>
    );

  return (
    <div data-agent-answer style={{ minWidth: 0 }}>
      {answer.blocks.map((b, bi) => {
        const parsed = authored[bi];
        if (b.claims.length === 0) {
          return (
            <div key={bi} data-agent-block="authored">
              {parsed ? <Body blocks={parsed.blocks} lang={lang} /> : null}
            </div>
          );
        }
        return (
          <p key={bi} data-agent-block="claims" style={P}>
            {b.claims.map((c, ci) => {
              const j: Judged | undefined = judged[bi]?.[ci];
              if (j === undefined || j.verdict === "unverified") return null;
              const text = <span lang={lang}>{c.text}</span>;
              const chips = c.source_ids.flatMap((id) => {
                const n = number.get(id);
                return n === undefined
                  ? []
                  : [
                      <button key={id} type="button" data-agent-ref aria-label={`Source ${n}`} style={CHIP} onClick={() => document.getElementById(rowId(n))?.focus()}>
                        [{n}]
                      </button>,
                    ];
              });
              return (
                <span key={ci} data-agent-claim data-status={j.verdict}>
                  {j.verdict === "checked" ? <Mark kind="check">{text}</Mark> : j.verdict === "inferred" ? <Mark kind="infer">{text}</Mark> : text}
                  {chips}
                  {j.verdict === "checked" ? <Verdict>{LABELS.checked}</Verdict> : j.verdict === "inferred" ? <Verdict>{LABELS.inferred}</Verdict> : null}{" "}
                </span>
              );
            })}
          </p>
        );
      })}
      {answer.notices.map((code, i) => {
        const text = noticeText(code);
        return text === "" ? null : (
          <p key={i} data-agent-notice style={NOTE}>
            <En>{text}</En>
          </p>
        );
      })}
      {line !== "" ? (
        <p data-agent-checkedline style={NOTE}>
          <En>{line}</En>
        </p>
      ) : null}
      {unverified.length > 0 ? (
        <section data-agent-unverified aria-label={LABELS.couldntVerify}>
          <p style={NOTE}>
            <En>{LABELS.couldntVerify}</En>
          </p>
          <ul style={{ ...LIST, borderTop: "none" }}>
            {unverified.map((c, i) => (
              <li key={i} style={ROW}>
                <Mark kind="cut">
                  <span lang={lang}>{c.text}</span>
                </Mark>
                <Verdict>{LABELS.cantVerify}</Verdict>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      {sourceList("cited", citedRows, cited(citedRows.length))}
      {sourceList("other", otherRows, alsoRead(otherRows.length))}
      {answer.suggestions.length > 0 ? (
        <section data-agent-suggestions>
          <p style={NOTE}>
            <En>{LABELS.suggestions}</En>
          </p>
          <ul style={{ ...LIST, borderTop: "none" }}>
            {answer.suggestions.map((s, i) => (
              <li key={i} lang={lang} style={ROW}>
                {s}
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      {shortened ? (
        <p data-agent-shortened style={NOTE}>
          <En>{LABELS.shortened}</En>
        </p>
      ) : null}
    </div>
  );
}
```

- [ ] **Step 4: Run and expect pass.** `cd frontend && npm run typecheck && npm run lint` then `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" on && sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" pytest -k "marks_follow or one_post"`. Expected: `2 passed` (`-k "marks_follow or one_post"`; also run `-k "hostile_source or swedish_answer"`: `2 passed`). If `hrefs` fails by an extra `.../report` for `s2` or a missing one, read `ExternalLink` and `safeHttpUrl` in `ui.tsx` first: the fixture's URLs are `https://<host>/report`. If `[class^=mk-]` finds a mark inside the authored block, `inline.ts` (fe0a) makes marks from text: that is S2/S3 and belongs to fe0a's plan, report it.
- [ ] **Step 5: Mutation S1 (markup from text).** In `Answer.tsx` replace `{parsed ? <Body blocks={parsed.blocks} lang={lang} /> : null}` with `{parsed ? <Body blocks={parsed.blocks} lang={lang} /> : null}<span ref={(el) => { if (el) el.innerHTML = b.text; }} />` (it compiles: `parsed` and `Body` stay used; an unused local would fail `tsc` and the build instead of the test). Rebuild and run `-k marks_follow`; expect RED at `window.__pwned is None` (the image's error handler runs). Note the S1 grep (fe0a's static guard) must also turn red on this edit: run `grep -rnE "innerHTML" frontend/src/app/scout/agent` while the mutant is in place and expect a hit. Restore with the inverse Edit, GREEN.
- [ ] **Step 6: Mutation S2 (host check).** Replace `safe !== "" && hostMatches(safe, source.host)` with `safe !== "" || hostMatches(safe, source.host)` (it compiles; a non-empty URL now links whatever its host). Rebuild and run `-k marks_follow`; expect RED at the `hrefs` assertion (`elsewhere.example.invalid` becomes a link). Restore, GREEN.
- [ ] **Step 7: Mutation S3 (status bypass).** Replace `b.claims.map((c) => judgeClaim(c, byId))` with `b.claims.map((c): Judged => (judgeClaim(c, byId).verdict === "unverified" ? { verdict: "unverified", ownGuide: false } : { verdict: c.status === "stated" ? "checked" : "inferred", ownGuide: false }))` (it compiles: `judgeClaim` and `byId` stay used). Rebuild and run `-k marks_follow`; expect RED at the `.mk-check` count (4, not 2). Restore, record the three facts in the test docstring, rebuild and rerun green.
- [ ] **Step 7a: Mutations for the corpus and Swedish tests.** (a) Re-apply the Step 6 mutant (`||`): `-k hostile_source_urls` goes RED (the evil addresses become links), restore, GREEN. (b) In `SourceRow` replace `{words.tier !== "" ? <En>{words.tier}.</En> : null} {words.access !== "" ? <En>{words.access}.</En> : null}` with `{words.tier !== "" ? <>{words.tier}.</> : null} {words.access !== "" ? <>{words.access}.</> : null}` (compiles); `-k swedish_answer` RED (`chromeOutsideEn`), restore, GREEN. (c) Replace `<bdi>{q}</bdi>` with `{q}`; `-k swedish_answer` RED (`notInBdi`), restore, GREEN. (The linked source's host is printed by the existing `ExternalLink`, outside this plan's files, so the test checks the host slot on the unlinked source.)
- [ ] **Step 8: Checkpoint.** typecheck, lint and `-k marks_follow` green; `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" down`. Report with mutation results; never stage or commit.

## Task 7: The states: limit, refusal, offline, not connected, Stop, Esc order, close while working (S11 FE0 form)

**Files:**
- Modify (only if a test below finds a defect): `frontend/src/app/scout/agent/AgentDock.tsx`, `Composer.tsx`
- Test: append to `backend/tests/test_agent_browser.py`

**Interfaces:**
- Consumes: the harness (Task 3), the dock (Task 5), `explain`, `isNotConnected` (Task 2), `leftTodayText` (copy.ts). From the backend contract: refusal sentences are the server's `detail` (`chat_off_topic`: "That is outside what I can help with here. I can help with Phiuto, your scout and your leads, selling, and markets."), 429 carries `Retry-After`, a `limit` frame carries counts only.
- Produces: nothing new; this task pins behaviour.

These behaviours are already built in Task 5, because the controller is one component and splitting its failure branches from its happy path would mean writing it twice. So Step 2 here is a characterization run: it is expected to PASS, a RED names a real defect in `AgentDock.tsx`, `Composer.tsx` or in fe0a's `machine.ts` (SQ1), and the evidence that each test can fail is the mutation steps. Frontend 10 rules pinned: the sentence is the server's `detail`; the client keeps a sentence only for states it creates; counts never euros; the code is never shown; red only for "not connected" and "can't reach". Frontend 7 and 8 rules pinned in their FE0 form: Esc first press stops a working turn and aborts the request and the stream, second closes with focus back on the launcher; close while only Working does not stop the turn and the launcher then says "Phiuto has an answer".

- [ ] **Step 1: Write the tests.** Append to `backend/tests/test_agent_browser.py`:

```python
OFF_TOPIC = ("That is outside what I can help with here. "
             "I can help with Phiuto, your scout and your leads, selling, and markets.")


@needs_site
def test_limits_refusals_and_offline_say_what_happened() -> None:
    """Limit with a countdown, in-task refusal, count-only limit, an unreadable 5xx, offline with the draft kept, chat not
    connected. Seen red 2026-10-06: a code rendered raw when no detail arrived (node test labels.test.ts holds the
    same mutant); the not-connected branch dropped."""
    async def go() -> None:
        async with session() as (page, engine, _):
            await goto(page)
            await open_dock(page)
            line, banner = page.locator("[data-agent-status]"), page.locator("[data-agent-banner]")
            send = page.get_by_role("button", name="Send")

            # 1. a limit on the POST: the server's own sentence, a countdown nobody hears, then ready again, draft kept
            engine.queue(Reply(error=(429, {"detail": "You have used your answers for today.", "code": "chat_limit_you"}, {"Retry-After": "2"})))
            await ask(page, "First question")
            await expect(line).to_contain_text("You have used your answers for today.")
            assert await line.get_attribute("role") == "status"
            assert await page.locator("[data-agent-countdown]").get_attribute("aria-hidden") == "true"
            await expect(send).to_be_disabled()
            await expect(page.locator("[data-agent-countdown]")).to_have_count(0, timeout=8000)
            assert await composer(page).input_value() == "First question"
            await expect(send).to_be_enabled()

            # 2. an in-task refusal: the server's sentence, no answer node
            engine.queue(Reply(frames=[refusal("chat_off_topic", OFF_TOPIC)], end="refused"))
            await send.click()
            await expect(line).to_contain_text(OFF_TOPIC)
            assert await page.locator("[data-agent-answer]").count() == 0

            # 3. a limit frame with counts only (the backend's budget stop): a lower bound in answers, no euros, no tokens, and the
            #    dock is ready again at once (frontend 9: "or at once if only a count"); the count sits in its own line
            engine.queue(Reply(frames=[limit(5)], end="limit"))
            await ask(page, "Second question")
            await expect(page.locator("[data-agent-left]")).to_have_text("At least 5 answers left today")

            # 4. an unreadable 5xx: the one fallback sentence, never the code
            engine.queue(Reply(error=(500, "<html>boom</html>", {"content-type": "text/html"})))
            await ask(page, "Third question")
            await expect(banner).to_contain_text("I can't help with that here.")
            assert await banner.get_attribute("role") == "alert"
            assert "http_500" not in await page.locator("aside[data-agent-dock]").inner_text()

            # 5. offline: our own sentence, the message kept, and Retry works
            engine.queue(Reply(abort=True))
            await ask(page, "Fourth question")
            await expect(banner).to_contain_text("We can't reach the assistant right now. Your message is kept.")
            assert await composer(page).input_value() == "Fourth question"
            engine.queue(say("Back again."))
            await page.get_by_role("button", name="Retry").click()
            await expect(page.locator("[data-agent-msg=assistant]").last).to_contain_text("Back again.")

            # 6. chat not connected: our sentence, no Retry, the launcher greys out and opens nothing
            engine.queue(Reply(error=(404, {"detail": "Not found.", "code": "chat_off"}, {})))
            await ask(page, "Fifth question")
            await expect(banner).to_contain_text("The assistant isn't connected here yet.")
            assert await page.get_by_role("button", name="Retry").count() == 0
            await page.get_by_role("button", name="Close").click()
            launcher = page.locator("[data-agent-launcher]")
            assert await launcher.get_attribute("aria-disabled") == "true"
            await launcher.click(force=True)                                  # aria-disabled counts as disabled to Playwright
            assert await page.locator("aside[data-agent-dock]").is_hidden()
    asyncio.run(go())


@needs_site
def test_stop_ends_the_turn_and_escape_stops_then_closes() -> None:
    """Stop aborts the stream: nothing arrives after it. Esc first press stops, second closes and returns focus to the
    launcher. Seen red 2026-10-06: Esc closes at once; Stop leaves the stream open."""
    async def go() -> None:
        async with session() as (page, engine, _):
            first, second = asyncio.Event(), asyncio.Event()
            engine.queue(say("Too late to matter.", hold=first), say("Also held.", hold=second))
            await goto(page)
            await open_dock(page)
            line = page.locator("[data-agent-status]")
            aborted: list[str] = []
            page.on("requestfailed", lambda r: aborted.append(r.url) if "/events" in r.url else None)
            try:
                await ask(page, "A slow question")
                await expect(page.get_by_role("button", name="Stop")).to_be_visible()
                await expect(line).to_contain_text("Working")
                await until(lambda: len(engine.event_gets) == 1, "the turn's events GET")   # it follows the 202 by a round trip
                await page.get_by_role("button", name="Stop").click()
                await expect(line).to_have_text("Stopped. Nothing further will run.")
                await expect(composer(page)).to_be_focused()                     # the Stop button is gone: the place is kept
                await until(lambda: len(aborted) == 1, "the events request to be abandoned")   # the stream is closed, not merely ignored by the reducer
                first.set()
                await page.wait_for_timeout(400)
                assert await page.locator("[data-agent-answer]").count() == 0    # nothing arrives after Stop

                await ask(page, "Another slow question")
                await expect(page.get_by_role("button", name="Stop")).to_be_visible()
                await composer(page).press("Escape")                              # first Esc: Stop
                await expect(line).to_have_text("Stopped. Nothing further will run.")
                assert await page.locator("aside[data-agent-dock]").is_visible()
                await composer(page).press("Escape")                              # second Esc: close
                await expect(page.locator("aside[data-agent-dock]")).to_be_hidden()
                await expect(page.get_by_role("button", name="Ask Phiuto")).to_be_focused()
            finally:
                first.set()
                second.set()
    asyncio.run(go())


@needs_site
def test_closing_while_working_leaves_an_answer_waiting() -> None:
    """Review Focus 2. Closing the dock does not stop a turn; the launcher says an answer is waiting; opening shows it and
    focuses the composer. Seen red 2026-10-06: the turn-ended signal never sent."""
    async def go() -> None:
        async with session() as (page, engine, _):
            hold = asyncio.Event()
            engine.queue(say("Here is your answer.", hold=hold))
            await goto(page)
            await open_dock(page)
            try:
                await ask(page, "A question that takes a while")
                await expect(page.get_by_role("button", name="Stop")).to_be_visible()
                await page.get_by_role("button", name="Close").click()
                await expect(page.get_by_role("button", name="Ask Phiuto")).to_be_focused()
                hold.set()
                await expect(page.get_by_role("button", name="Phiuto has an answer")).to_be_visible()
                assert await page.locator("aside[data-agent-dock]").is_hidden()   # nothing was spoken over their page
                await page.get_by_role("button", name="Phiuto has an answer").click()
                await expect(page.locator("[data-agent-answer]")).to_have_count(1)
                await expect(composer(page)).to_be_focused()
                assert (await page.locator("[data-agent-launcher]").text_content() or "").strip() == "Ask Phiuto"      # hidden while the dock is open: innerText would be empty
            finally:
                hold.set()
    asyncio.run(go())


@needs_site
def test_a_count_only_limit_frame_does_not_lock_the_dock() -> None:
    """Frontend 9: a `limit` frame with no retry_after_s returns to Composing at once; zero left says so in the deck's words."""
    async def go() -> None:
        async with session() as (page, engine, _):
            engine.queue(Reply(frames=[limit(0)], end="limit"), say("Answered."))
            await goto(page)
            await open_dock(page)
            await ask(page, "First")
            await expect(page.locator("[data-agent-left]")).to_have_text("No answers left today")
            assert "I can't help with that here." not in await page.locator("aside[data-agent-dock]").inner_text()
            await ask(page, "Second")                                             # Send is enabled again
            await expect(page.locator("[data-agent-answer]")).to_have_count(1)
    asyncio.run(go())


@needs_site
def test_a_turn_that_fails_while_the_dock_is_closed_does_not_announce_an_answer() -> None:
    """The launcher says "Phiuto has an answer" only for an answer (fe0a's `unseen`), never for a failed turn."""
    async def go() -> None:
        async with session() as (page, engine, _):
            hold = asyncio.Event()
            engine.queue(Reply(frames=[status("working")], end="failed", hold=hold))
            await goto(page)
            await open_dock(page)
            try:
                await ask(page, "A question")
                await expect(page.get_by_role("button", name="Stop")).to_be_visible()
                await page.get_by_role("button", name="Close").click()
                hold.set()
                await page.wait_for_timeout(600)                                  # the failure has been delivered
                assert (await page.locator("[data-agent-launcher]").text_content() or "").strip() == "Ask Phiuto"
            finally:
                hold.set()
    asyncio.run(go())
```

- [ ] **Step 2: Run (characterization).** `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" on && sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" pytest -k "limits_refusals or stop_ends or closing_while or count_only or fails_while"`. Expected on Chromium: `5 passed`. If one is red, use this table before changing anything: a `status` text that stays empty after the 429 means `machine.ts` does not set `phase: "limited"` for `chat_limit_you` (fe0a, SQ1); a draft that is empty after a failed POST means `post_failed` does not return the message to an empty composer (same); a Send that stays disabled after a count-only `limit` frame means `LimitNote` does not call `onOver` when `seconds === null` (this file); an answer node appearing after Stop means `stop()` did not close the stream (this file); focus lost after Stop means the `requestAnimationFrame` focus did not run (this file); the launcher saying "Phiuto has an answer" after a failed turn means the launcher signal is not driven by the reducer's `unseen` (this file).
- [ ] **Step 3: Mutation (Esc order).** In `AgentDock.tsx` replace `    if (working(state)) stop();\n    else onClose();` with `    onClose();`. Rebuild (`on`) and run `-k stop_ends`; expect RED (the status never reads "Stopped" on the first Esc). Restore, GREEN.
- [ ] **Step 4: Mutation (Stop closes nothing).** In `stop` replace `    turn.abort.abort();\n    turn.events?.close();\n` with an empty string (it compiles). Rebuild and run `-k stop_ends`; expect RED at `until(lambda: len(aborted) == 1 ...)` (the events request is never abandoned; the UI-only assertions alone stay green because fe0a's reducer ignores late frames). Restore, GREEN.
- [ ] **Step 5: Mutation (no signal).** Replace `    if (unseenNow) onSignal("turn_ended");\n` with an empty string. Rebuild and run `-k closing_while`; expect RED (the launcher never says "Phiuto has an answer"). Restore, GREEN.
- [ ] **Step 6: Mutation (not connected).** Replace `    if (phase === "failed" && state.failure !== null && state.failure.kind === "not_connected") onSignal("not_connected");` with an empty string. Rebuild and run `-k limits_refusals`; expect RED at the launcher's `aria-disabled`. Restore, rebuild, rerun the tests green, and record the four facts in the test docstrings.
- [ ] **Step 7: Checkpoint.** `-k "limits_refusals or stop_ends or closing_while or count_only or fails_while"` green; `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" down`. Report; never stage or commit.

## Task 8: Layout gates: widths, focus not obscured, reduced motion, phone (BR2 in its FE0 form, BR3, BR4, BR9)

**Files:**
- Modify (only if a test below finds a defect): `frontend/src/app/scout/agent/dockShared.ts` (the static layout), `AgentDock.tsx`, `Transcript.tsx`, `answer/Answer.tsx`
- Test: append to `backend/tests/test_agent_browser.py`

**Interfaces:**
- Consumes: the harness, the dock, the static layout block of Task 4 (`LAYOUT_CSS`), and the fixture `long_answer` defined here.
- Produces: nothing new.

What is pinned (frontend 6, 8, 9, 10; every number is [S] until this task measures it): at 320 and 390 the dock is a sheet of at most 70 dvh from the bottom edge, full width; from 768 to 1199 the same sheet centred at 720 px at most; from 1200 a 380 px panel from the header's bottom edge (`--nav-h`) to the bottom, and the page makes room (the content stays left of it: 820 px at 1200); no horizontal scroll of the page, the dock or its body at 320, 390, 768, 1024, 1199, 1200 and 1440 with the dock open (the fixed layer is as wide as the html box, which `scrollbar-gutter: stable` makes 15 px narrower than `clientWidth`); at 320 by 256 CSS px (400% zoom of a 1280 by 1024 window) the disclosure and the composer are both reachable; below 1200 the body keeps real bottom padding at least the sheet's height, so the last footer link is never under the bar (WCAG 2.4.11, C43; `scroll-padding` alone does not extend the scroll range); reduced motion means no animation and no transition on the launcher, the dock or anything in it; on a phone with touch the bar is 44 to 64 px and the sheet at most 70 dvh. BR2's ring half (ring alignment within 1 px under resize, nested scroll, layout shift, target removed) belongs to FE1: there is no ring in FE0, so BR2 here is the dock's own box in place (SQ20). BR9 runs on Chromium and, when named in `PHIUTO_E2E_ENGINES`, WebKit.

These tests are characterization tests of the layout written in Task 4 and the markup of Tasks 5 and 6: Step 2 is expected to PASS; a RED is a real defect, and the table in Step 2 lists the likely causes. The mutations are the evidence that each can fail.

- [ ] **Step 1: Write the tests.** Append to `backend/tests/test_agent_browser.py`:

```python
WIDTHS = [320, 390, 768, 1024, 1199, 1200, 1440]
LONG_WORD = "x" * 400
OVERFLOW = "() => document.documentElement.scrollWidth - document.documentElement.clientWidth"
# html{scrollbar-gutter:stable} (globals.css) reserves a gutter that documentElement.clientWidth does not subtract: the fixed layer is
# as wide as the html box, so `iw` is the html box
GEOMETRY = """() => {
  const dock = document.querySelector('aside[data-agent-dock]'), d = dock.getBoundingClientRect();
  const body = document.querySelector('[data-agent-body]'), main = document.querySelector('main').getBoundingClientRect();
  return { x: d.x, y: d.y, w: d.width, h: d.height, bottom: d.bottom, iw: document.documentElement.getBoundingClientRect().width, ih: window.innerHeight,
           navh: parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--nav-h')), mainRight: main.right,
           padBottom: parseFloat(getComputedStyle(document.body).paddingBottom),
           dockOverflow: dock.scrollWidth - dock.clientWidth, bodyOverflow: body.scrollWidth - body.clientWidth }; }"""


def long_answer() -> Reply:
    """One unbroken 400-character word in a claim and in a source title, on a 60-character host: Review Focus 1."""
    host = "a" * 60 + ".example.invalid"
    return Reply(frames=[status("writing"), answer([block([claim(LONG_WORD, "inferred", ["s1"]), claim("A long source follows.", "stated", ["s1"])])],
                                                  [source("s1", host, title=LONG_WORD)])])


@needs_site
@pytest.mark.parametrize("engine_name", ENGINES)
@pytest.mark.parametrize("width", WIDTHS)
def test_no_horizontal_scroll_at_every_width(width: int, engine_name: str) -> None:
    """BR2 (FE0 form), Review Focus 1: no horizontal scroll of the page, the dock or its body with the dock open and an
    unbroken string in the answer, and the dock where the spec puts it. Seen red 2026-10-06: the page's room-making
    margin dropped; overflow-wrap dropped from the transcript."""
    async def go() -> None:
        async with session(width=width, height=800, engine_name=engine_name) as (page, engine, _):
            engine.queue(long_answer())
            await goto(page)
            assert await page.evaluate(OVERFLOW) <= 0                                  # the bar alone
            await open_dock(page)
            await ask(page, "Tell me about a very long source")
            await expect(page.locator("[data-agent-answer]")).to_have_count(1)
            assert await page.evaluate(OVERFLOW) <= 0
            g = await page.evaluate(GEOMETRY)
            assert g["dockOverflow"] <= 0 and g["bodyOverflow"] <= 0, g
            if width >= 1200:                                                           # a right panel the page makes room for
                assert abs(g["w"] - 380) <= 1 and abs(g["x"] - (g["iw"] - 380)) <= 1, g
                assert abs(g["y"] - g["navh"]) <= 1 and abs(g["bottom"] - g["ih"]) <= 1, g
                assert g["mainRight"] <= g["iw"] - 380 + 1, g
            else:                                                                       # a sheet on the bottom edge
                assert abs(g["bottom"] - g["ih"]) <= 1 and g["h"] <= 0.7 * g["ih"] + 1, g
                assert g["padBottom"] >= g["h"] - 1, g                                  # real room under the footer
                expected = min(720, g["iw"]) if width >= 768 else g["iw"]
                assert abs(g["w"] - expected) <= 1 and abs(g["x"] - (g["iw"] - g["w"]) / 2) <= 1, g
    asyncio.run(go())


FOCUS_JS = """() => {
  const el = document.activeElement;
  if (!el || el === document.body || el === document.documentElement) return { skip: true };
  if (el.closest('[data-agent-dock], [data-agent-launcher], header')) return { skip: true };
  const r = el.getBoundingClientRect();
  if (r.width === 0 || r.height === 0) return { skip: true };
  const x = r.left + r.width / 2, y = r.top + r.height / 2;
  if (x < 0 || x > innerWidth) return { skip: true };                 // inside a sideways scroller: not this test
  const top = document.elementFromPoint(x, y);
  return { skip: false, name: el.tagName + ' ' + (el.textContent || '').trim().slice(0, 30), y, ih: innerHeight,
           covered: !top || !(el === top || el.contains(top) || top.contains(el)) }; }"""


@needs_site
@pytest.mark.parametrize("engine_name", ENGINES)
@pytest.mark.parametrize("width,open_first", [(320, False), (320, True), (1024, False), (1199, True), (1200, True)])
def test_focus_is_never_hidden_behind_the_dock_or_the_bar(width: int, open_first: bool, engine_name: str) -> None:
    """BR3 (WCAG 2.4.11): tab through the whole page, then the last footer link, at 320 with the dock closed and open,
    1024, 1199 and 1200 with it open. Seen red 2026-10-06: the body's bottom padding dropped from the static layout."""
    async def go() -> None:
        # globals.css sets html{scroll-behavior:smooth}; FOCUS_JS runs right after the focus move, before a smooth scroll settles,
        # so the walk runs with reduced motion (scroll-behavior: auto)
        async with session(width=width, height=700, reduced_motion=True, engine_name=engine_name) as (page, _, _):
            await goto(page)
            if open_first:
                await open_dock(page)
            await page.locator("a.skip-link").focus()
            seen = 0
            for _ in range(150):
                await page.keyboard.press("Tab")
                found = await page.evaluate(FOCUS_JS)
                if found["skip"]:
                    continue
                seen += 1
                assert 0 <= found["y"] <= found["ih"] and not found["covered"], found
            assert seen >= 15                                                           # the walk was not vacuous
            await page.locator("footer a").last.focus()
            found = await page.evaluate(FOCUS_JS)
            assert not found["skip"] and not found["covered"] and 0 <= found["y"] <= found["ih"], found
    asyncio.run(go())


@needs_site
@pytest.mark.parametrize("engine_name", ENGINES)
def test_reduced_motion_leaves_the_dock_still(engine_name: str) -> None:
    """BR4: no animation and no transition on the launcher, the dock or anything in it, and instant scrolling.
    Seen red 2026-10-06: an animation declared on the launcher."""
    async def go() -> None:
        async with session(reduced_motion=True, engine_name=engine_name) as (page, _, _):
            await goto(page)
            await open_dock(page)
            result = await page.evaluate("""() => {
              const els = [...document.querySelectorAll('[data-agent-launcher], aside[data-agent-dock], aside[data-agent-dock] *')];
              const secs = (v) => Math.max(0, ...v.split(',').map((x) => (x.includes('ms') ? parseFloat(x) / 1000 : parseFloat(x)) || 0));
              return { n: els.length, animated: els.filter((e) => getComputedStyle(e).animationName !== 'none').length,
                       slowest: Math.max(0, ...els.map((e) => secs(getComputedStyle(e).transitionDuration))),
                       behavior: getComputedStyle(document.documentElement).scrollBehavior }; }""")
            assert result["n"] > 20 and result["animated"] == 0 and result["slowest"] <= 0.001 and result["behavior"] == "auto", result
    asyncio.run(go())


@needs_site
@pytest.mark.parametrize("engine_name", ENGINES)
def test_phone_with_touch_keeps_the_page_clean_and_the_dock_usable(engine_name: str) -> None:
    """BR9 at 320 by 568 with touch: no horizontal scroll, a bar of 44 to 64 px, a sheet of at most 70 dvh, tap to open,
    type and send. (iOS keyboard behaviour with visualViewport is not verified by this test: SQ16.)"""
    async def go() -> None:
        async with session(width=320, height=568, mobile=True, engine_name=engine_name) as (page, engine, _):
            engine.queue(say("A short answer."))
            await goto(page)
            assert await page.evaluate(OVERFLOW) <= 0
            launcher = page.locator("[data-agent-launcher]")
            box = await launcher.bounding_box()
            assert box is not None and 44 <= box["height"] <= 64 and abs(box["width"] - 320) <= 1, box
            await launcher.tap()
            dock = page.locator("aside[data-agent-dock]")
            await expect(dock).to_be_visible()
            sheet = await dock.bounding_box()
            assert sheet is not None and sheet["height"] <= 568 * 0.7 + 1 and abs(sheet["width"] - 320) <= 1, sheet
            await composer(page).tap()
            await expect(composer(page)).to_be_focused()
            await composer(page).fill("Hello")
            await page.get_by_role("button", name="Send").tap()
            await expect(page.locator("[data-agent-answer]")).to_have_count(1)
            assert await page.evaluate(OVERFLOW) <= 0
            inside = await page.evaluate("""() => { const r = document.querySelector('[data-agent-composer]').getBoundingClientRect();
              return r.left >= 0 && r.right <= innerWidth && r.bottom <= innerHeight; }""")
            assert inside
    asyncio.run(go())


@needs_site
def test_the_dock_stays_usable_in_a_short_viewport() -> None:
    """400% zoom of a 1280 by 1024 window is 320 by 256 CSS px (WCAG 1.4.10): the AI disclosure and the composer must both be
    reachable; with a fixed-height sheet the scrolling body was 24 px high and the disclosure was out of view."""
    async def go() -> None:
        async with session(width=320, height=256) as (page, _, _):
            await goto(page)
            await open_dock(page)
            await expect(page.locator("[data-agent-disclosure]")).to_be_in_viewport(ratio=1)
            await composer(page).scroll_into_view_if_needed()
            await expect(composer(page)).to_be_in_viewport(ratio=1)
    asyncio.run(go())
```

- [ ] **Step 2: Run (characterization).** `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" on && sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" pytest -k "no_horizontal or focus_is_never or reduced_motion or phone_with_touch"`. Expected on Chromium: 7 + 5 + 1 + 1 + 1 = `15 passed` (every further engine adds the same 15 for the engine-parametrised tests; the phone test is one per engine). A reviewer ran these against the dock on 2026-10-07 and found two environment causes, now fixed in the code above: `scrollbar-gutter: stable` (the `iw` line) and `scroll-behavior: smooth` (the BR3 session). Likely causes of a RED, in the order to check them (do not guess a fix before reading the printed `g` or `found` dictionary):

  | Red assertion | Likely cause | Where to look |
  |---|---|---|
  | `dockOverflow` or `bodyOverflow` above 0 at 320 | an unbroken string without `overflow-wrap`; the answer `<pre>` or a source host | `Transcript.tsx` `ASSISTANT`, `Answer.tsx` `ROW` and `P` |
  | `mainRight` beyond `iw - 380` at 1200 or 1440 | the room-making rule did not apply: `html[data-agent-open]` missing, or `main` has its own `margin` shorthand with higher specificity | `AgentMount.tsx` attribute effect, `LAYOUT_CSS` |
  | `padBottom` below the sheet height | the `body{padding-bottom...}` rule inside the max-width 1199 query was dropped or overridden by a page rule | `dockShared.ts` |
  | `y` differs from `navh` | `--nav-h` is not 64 on this page or the header is taller than the variable says: report it, do not edit `Nav.tsx` | SQ5 |
  | `covered` true for a footer link at 320 | the bar covers it: the body padding is smaller than the bar's height plus the safe-area inset | `dockShared.ts` |
  | `covered` true for an element at 1200 with the dock open | `main` is not shifted, so a right-edge control sits under the panel | as the `mainRight` row |
  | `iw` differs from the fixed layer's width by about 15 px | `html{scrollbar-gutter:stable}`: use the html box, not `clientWidth` | `GEOMETRY` |
  | BR3 `y` outside the viewport and `covered` true, then green with reduced motion | `html{scroll-behavior:smooth}` still scrolling when `FOCUS_JS` runs | the BR3 session |
  | `viewport ratio` below 1 at 320 by 256 | the sheet's body is a few pixels high: the short-height rule in `LAYOUT_CSS` was dropped | `dockShared.ts` |
  | `animated` above 0 | an animation rule slipped into a style | `dockShared.ts`, inline styles |

- [ ] **Step 3: Mutation (bottom padding).** In `dockShared.ts` delete the string `  "body{padding-bottom:calc(var(--agent-dock-h) + env(safe-area-inset-bottom))}",` and its newline. Rebuild (`on`) and run `-k focus_is_never`; expect RED for `[320-False]` (the last footer link is under the bar). Restore.
- [ ] **Step 4: Mutation (room for the panel).** Delete the string `  "html[data-agent-open] main,html[data-agent-open] footer{margin-right:var(--agent-dock-w)}",` and its newline. Rebuild and run `-k "no_horizontal and (1200 or 1440)"`; expect RED at `mainRight`. Restore.
- [ ] **Step 5: Mutation (wrapping).** In `Transcript.tsx` replace `const ASSISTANT: CSSProperties = { minWidth: 0, overflowWrap: "anywhere" };` with `const ASSISTANT: CSSProperties = { minWidth: 0 };`. Rebuild and run `-k "no_horizontal and 320"`; expect RED at `bodyOverflow` or the page overflow. Restore.
- [ ] **Step 5a: Mutation (short viewport).** In `dockShared.ts` delete the string `  "[data-agent-dock]{height:100dvh;overflow-y:auto}",` and its newline. Rebuild and run `-k short_viewport`; expect RED (`viewport ratio` below 1). Restore, GREEN. (The short-height rule is a Tier 0 fallback in this file's own style block; the design peer owns the final CSS and is asked to keep the behaviour, SQ21.)
- [ ] **Step 5b: Mutation (phone bar height).** In `dockShared.ts` replace `height:calc(48px + env(safe-area-inset-bottom));padding-bottom` with `height:90px;padding-bottom` (30 px would be hidden by `.btn`'s 44 px `min-height`). Rebuild and run `-k phone_with_touch`; expect RED (`44 <= box["height"] <= 64` fails on every engine that runs it). Restore, GREEN.
- [ ] **Step 6: Mutation (motion).** In `dockShared.ts` replace `border-radius:var(--radius-md)}",\n  "[data-agent-launcher][aria-expanded=true]` with `border-radius:var(--radius-md);animation:agent-pulse 1s infinite}",\n  "[data-agent-launcher][aria-expanded=true]`. Rebuild and run `-k reduced_motion`; expect RED (`animated` is 1). Restore, rebuild, rerun the 15 tests green, and record the four facts in the docstrings.
- [ ] **Step 7: Checkpoint.** The Step 2 command green (`15 passed` on Chromium and the same per further launchable engine, `0 skipped` in the summary line); `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" down`. Say which engines ran; an engine that cannot launch is reported as unrun (the script never installs a browser). Never stage or commit.

## Task 9: Modals and the nav sheet (BR7), and the move from `/scout` to `/scout/run` with the scout chip (BR11, S19, R11)

**Files:**
- Modify (only if a test below finds a defect): `frontend/src/app/scout/agent/AgentDock.tsx`, `AgentMount.tsx`
- Test: append to `backend/tests/test_agent_browser.py`

**Interfaces:**
- Consumes: the harness (`RUN_ID`, `OTHER_RUN_ID`, `Engine.runs_started`, the stub's `/api/public/brief` and `/api/public/runs` answers), the dock's chip (`[data-agent-chip]`, `[data-agent-held-line]`), `useScoutRoute`, fe0a's `buildHistory(messages, bound)`; from the page under test (existing, unedited): the form's field "Your website" and buttons "Review the brief" then "Confirm and scout" (`ScoutEntry.tsx`), which calls `router.push` to `/scout/run#<id>`; `Nav.tsx`'s `[data-nav-burger]` and its `inert` handling (every body child except `HEADER` and `SCRIPT`).
- Produces: nothing new.

BR7 in its FE0 form (frontend 8, S12 without a ring): a modal dialog or the phone menu makes everything outside it inert, including the dock; Esc closes only that surface; the dock stays open and works afterwards. The agent opens no modal, and `EvidenceDrawer` needs a scout fixture, so the dialog is a probe the test injects (`showModal()` has the same inert effect by the HTML standard); the ring half of S12 (ring hidden and plan paused) belongs to FE1.

BR11 pins R11 (the layout persists across the client navigation on Next 15.5.25), the context chip (frontend 9 and 12) and S19's browser half: a `window` marker set before the form is submitted survives (a full reload would lose it), the transcript comes along, the chip defaults to on, the `scout` field and the history follow the chip and the share link exactly as `buildHistory` says, and a 404 `not_found` drops the chip. The site's own `localStorage` delete-token key may appear once a scout is started (`engineClient.ts`, key prefix `phiuto:scout:delete:`); the test tolerates only that key. If the `window` marker is lost, the layout did not persist: stop and report to the founder, the provider design (history in a layout-level state) then needs another home (SQ13).

- [ ] **Step 1: Write the tests.** Append to `backend/tests/test_agent_browser.py`:

```python
@needs_site
def test_the_nav_sheet_and_a_modal_make_the_dock_inert_and_escape_closes_only_them() -> None:
    """BR7, Review Focus 5. Behavioural only: it asserts that a press on the dock fails while a modal surface is open, not how the page
    makes it inert (Nav's `inert` attribute today, a native dialog later). The dock-inside-main mutant is caught by the S17 test."""
    async def go() -> None:
        async with session(width=320, height=700) as (page, _, _):
            await goto(page)
            await open_dock(page)
            dock = page.locator("aside[data-agent-dock]")
            close = page.get_by_role("button", name="Close", exact=True)
            burger = page.locator("[data-nav-burger]")

            await burger.click()                                                       # the phone menu is modal
            await expect(burger).to_have_attribute("aria-expanded", "true")
            with pytest.raises(PlaywrightError):
                await close.click(timeout=700)                                         # the dock cannot be pressed
            await page.keyboard.press("Escape")                                        # closes the menu and nothing else
            await expect(burger).to_have_attribute("aria-expanded", "false")
            await expect(dock).to_be_visible()

            await page.evaluate("""() => { const d = document.createElement('dialog'); d.id = 'probe';
              const b = document.createElement('button'); b.textContent = 'Close probe'; d.appendChild(b);
              document.body.appendChild(d); d.showModal(); }""")
            assert await page.evaluate("document.querySelector('#probe').matches(':modal')")
            with pytest.raises(PlaywrightError):
                await close.click(timeout=700)                                         # inert behind a modal
            await page.keyboard.press("Escape")                                        # the dialog's own handler closes it
            await page.wait_for_function("!document.querySelector('#probe').open")
            await expect(dock).to_be_visible()
            await close.click()                                                        # and the dock works again
            await expect(dock).to_be_hidden()
    asyncio.run(go())


@needs_site
def test_the_conversation_survives_the_move_to_a_run_and_scout_text_follows_the_chip() -> None:
    """BR11, R11 and S19 (browser half). Seen red 2026-10-06: the mount keyed by the pathname (state lost on navigation);
    the chip ignored when the turn is bound."""
    q1, a1 = "What does Phiuto do, and what doesn't it do?", "Phiuto reads public sources."
    q2, a2 = "What is the strongest company in this scout, and why?", "The strongest company is a role-based fit."
    q3, a3 = "A front door question again", "A front door answer."
    q4, a4 = "Now with the scout back on", "Back with the scout."
    q5, a5 = "And for the other scout", "Another scout."

    def texts(post: dict[str, Any]) -> list[str]:
        return [item["text"] for item in post["history"]]

    async def go() -> None:
        async with session() as (page, engine, _):
            engine.queue(say(a1), say(a2), say(a3), say(a4), say(a5),
                         Reply(error=(404, {"detail": "There is no such scout.", "code": "not_found"}, {})), say("Without the scout."))
            await goto(page)
            before = await page.evaluate(STORAGE_JS)
            await open_dock(page)
            await ask(page, q1)                                                        # the front door: untagged
            await expect(page.locator("[data-agent-answer]")).to_have_count(1)
            assert "scout" not in engine.posts[0] and await page.locator("[data-agent-chip]").count() == 0
            await page.get_by_role("button", name="Close", exact=True).click()

            # start a scout through the page's own form; the client navigates to /scout/run#<id> without a reload
            await page.evaluate("window.__stayed = 1")
            await page.get_by_label("Your website").fill("acme.example")
            await page.get_by_role("button", name="Review the brief").click()
            await page.get_by_role("button", name="Confirm and scout").click()
            await page.wait_for_url(re.compile(r"/scout/run#" + RUN_ID + r"$"))
            assert engine.runs_started == 1
            assert await page.evaluate("window.__stayed") == 1                         # R11: the layout persisted
            await open_dock(page)
            assert await page.locator("[data-agent-msg=user]").count() == 1            # the conversation came along
            chip = page.locator("[data-agent-chip]")
            await expect(chip).to_have_text("About this scout: on")
            assert await page.locator("[data-agent-chip-note]").is_visible()

            await ask(page, q2)                                                        # bound to the scout
            await expect(page.locator("[data-agent-answer]")).to_have_count(2)
            assert engine.posts[1]["scout"] == RUN_ID and texts(engine.posts[1]) == [q1, a1]    # null to A: front text stays

            await chip.click()                                                         # the chip off: nothing of the scout goes
            await expect(chip).to_have_text("About this scout: off")
            await expect(page.locator("[data-agent-held-line]")).to_have_text("Earlier answers about the scout are left out too.")
            await ask(page, q3)
            await expect(page.locator("[data-agent-answer]")).to_have_count(3)
            assert "scout" not in engine.posts[2] and texts(engine.posts[2]) == [q1, a1]        # the tagged turn is left out

            await chip.click()                                                         # on again: its messages come back
            await ask(page, q4)
            await expect(page.locator("[data-agent-answer]")).to_have_count(4)
            assert engine.posts[3]["scout"] == RUN_ID and texts(engine.posts[3]) == [q1, a1, q2, a2, q3, a3]

            await page.evaluate("location.hash = '#' + 'c' * 32")                      # another scout's link in the same page
            await ask(page, q5)
            await expect(page.locator("[data-agent-answer]")).to_have_count(5)
            assert engine.posts[4]["scout"] == OTHER_RUN_ID and texts(engine.posts[4]) == [q1, a1, q3, a3]

            await ask(page, "Ask about a deleted scout")                               # 404 not_found: the chip is dropped
            await expect(page.locator("[data-agent-banner]")).to_contain_text("That scout is no longer available.")
            await expect(chip).to_have_text("About this scout: off")
            await page.get_by_role("button", name="Ask again without the scout").click()
            await expect(page.locator("[data-agent-answer]")).to_have_count(6)
            assert "scout" not in engine.posts[-1]

            after = await page.evaluate(STORAGE_JS)                                    # only the site's own delete-token key
            assert after["session"] == before["session"] and after["databases"] == before["databases"]
            assert set(after["local"]) - set(before["local"]) <= {k for k in after["local"] if k.startswith("phiuto:scout:delete:")}
            assert {k: v for k, v in after["local"].items() if not k.startswith("phiuto:scout:delete:")} == before["local"]
            assert OTHER_RUN_ID not in json.dumps(after) and RUN_ID not in json.dumps({"s": after["session"], "c": after["cookie"]})
    asyncio.run(go())
```

- [ ] **Step 2: Run (characterization for BR7, first real run for BR11).** `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" on && sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" pytest -k "inert or conversation_survives"`. Expected: `2 passed`. Causes of a RED: `window.__stayed` is `None` after the navigation means the page was reloaded, so the layout did not persist (report to the founder, do not work around it); a `history` that differs by one entry means fe0a's `buildHistory` or `machine.ts` tagging differs from the contract table (SQ1); a chip that is missing on the run means `useScoutRoute` did not read the fragment (check `readToken` agreement in `scoutId.ts`); a click on the dock that succeeds while the menu is open means the host div is not a direct child of `body` (check `AgentMount.tsx`).
- [ ] **Step 3: Mutation (state lost on navigation).** In `AgentMount.tsx` add `import { usePathname } from "next/navigation";` after the `react-dom` import and replace `export function AgentMount() {` with `export function AgentMount() {\n  const where = usePathname();\n  return <AgentMountInner key={where} />;\n}\n\nfunction AgentMountInner() {` (it compiles). Rebuild (`on`) and run `-k conversation_survives`; expect RED at `window.__stayed` or the user-message count. Restore both Edits, GREEN.
- [ ] **Step 4: Mutation (chip ignored).** In `AgentDock.tsx` replace `const bound = route === "run" && chipOn ? scoutId : null;` with `const bound = route === "run" ? scoutId : null;`. Rebuild and run `-k conversation_survives`; expect RED at the third POST (`scout` present with the chip off). Restore.
- [ ] **Step 5: Mutation (dock inside `main`).** In `AgentMount.tsx` replace `    document.body.appendChild(el);` with `    (document.getElementById("main") ?? document.body).appendChild(el);` (it compiles). Rebuild and run `-k "prerendered or inert"`; expect RED in `test_the_launcher_is_prerendered...` at `closest('main') === null` (the dock would be nested in a landmark and inert only through `main`). Restore, rebuild, rerun both tests green, and record the facts in the docstrings.
- [ ] **Step 6: Checkpoint.** `-k "inert or conversation_survives"` green; `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" down`. Report, including the R11 result in one sentence (the layout persisted on Next 15.5.25: yes or no); never stage or commit.

## Task 10: Final gates, the flag-off build, and the exit checklist

**Files:** none created. This task runs the gates and reports.

**Interfaces:** consumes everything above.

- [ ] **Step 1: Source rules, by search (S1, S9, S13, scheme literals).** From the repo root run each and expect no output from the four that must be empty, and only the listed files from the last:
  - `grep -rnE "innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(|new Function|dangerouslySetInnerHTML" frontend/src/app/scout/agent frontend/src/app/scout/layout.tsx` (empty)
  - `grep -rnE "localStorage|sessionStorage|indexedDB|document\.cookie" frontend/src/app/scout/agent frontend/src/app/scout/layout.tsx` (empty)
  - `grep -rnE "https?://|wss?://" frontend/src/app/scout/agent` (empty: no scheme literal under `agent/**`, or `verify-build-output.sh` would flag the host)
  - `grep -rnE "fetch\(|EventSource" frontend/src/app/scout/agent --exclude=chatClient.ts` (empty: one door)
  - `grep -rnE "process\.env" frontend/src/app/scout/agent` (empty: the flag is read once in `live.ts`)
  Any hit is a defect in the file named: fix it there, rerun the task's own test.
- [ ] **Step 2: The repo gates.** `cd frontend && npm run typecheck && npm run lint` (green), `node --test tools/checks/agent/marks.test.ts tools/checks/agent/marks.property.test.ts tools/checks/agent/labels.test.ts` from the repo root (`# pass 21`: 12, 3 and 6), then the WHOLE agent suite, which includes fe0a's static guard: `node --test "tools/checks/agent/*.test.ts"` (expect `# fail 0`; fe0a's count plus these 21), `cd backend && uv run pytest tests/test_agent_browser.py -o addopts="" -p no:warnings -v` with `PHIUTO_E2E_SITE` unset (`3 passed` and the rest skipped, the default-suite shape), then the full backend suite is unaffected by this plan but must still be green: `cd backend && uv run pytest -p no:warnings` (it now also runs the two stub self-tests).
- [ ] **Step 3: The production build, with the dynamic-call mutant.** `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" plain` (the normal build, no `NEXT_PUBLIC_*`, then the guard: expect `verify: ok beyond the recorded set`, or `verify-build-output: ok` once the founder re-baselines; `plain` re-records the set, which must equal the Task 0 record). Then the S16 build-output half once with a real dynamic call: in `layout.tsx` add `export const dynamic = "force-dynamic";` under the imports, run `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" on && sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" pytest -k static`; expect RED at `(server / "scout.html").exists()` (the page is no longer prerendered). Remove the line (inverse Edit) and rebuild.
- [ ] **Step 4: The flag-on gate.** `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" on && sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" pytest -k "not flagoff"`. The summary line must read `N passed` with `0 skipped` and no `deselected` other than the flag-off test. Count to expect with Chromium only: 3 (stub) + 1 (prerendered) + 1 (static) + 1 (chunk failure) + 2 (S18, two widths) + 1 (ask) + 1 (two submits) + 1 (scrolled) + 1 (marks) + 1 (limits) + 1 (stop) + 1 (closing) + 1 (count-only limit) + 1 (failed while closed) + 7 (widths) + 5 (focus) + 1 (motion) + 1 (short viewport) + 1 (phone) + 1 (inert) + 1 (BR11) = `36 passed` once the two Task 6 tests (corpus URLs, Swedish) are counted; each further engine that launches adds 16 (S18 2, widths 7, focus 5, motion 1, phone 1), so Chromium, Firefox and WebKit read `68 passed`. The engines under test are printed by the script (`browser engines under test: ...`). Also read the server log for build warnings about `.ts` import specifiers: `tail -n 40 "${TMPDIR:-/tmp}/phiuto-e2e/site.log"` (the `.ts`-suffixed imports building is part of the FE0 gate, and the build in Step 3 already proved it).
- [ ] **Step 5: The flag-off gate.** `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" off && sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" pytest -k flagoff` expects `1 passed, 36 deselected` and `0 skipped` (Chromium only; the deselected count is the number of flag-on tests collected). Then `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" down`.
- [ ] **Step 6: Restore the shared build only if you used the in-place tree.** If `PHIUTO_E2E_TREE=inplace` was ever used, re-run the normal flag-off build there once more (`cd frontend && npm run build`) so the shared `.next` is not left holding a flag-on build; with the default private copy there is nothing to restore (`sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" clean` removes only the script's own `$WORK/tree`, never a repository path).
- [ ] **Step 7: Checkpoint (report to the founder; never stage or commit).** The report states: the two summary lines (flag-on `36 passed, 0 skipped` on Chromium, `68 passed` with Firefox and WebKit; flag-off `1 passed`) and the engines that ran, any engine that could not launch reported as UNRUN (never installed here), the recorded pre-existing host list and that the gate read "no host beyond it", that every mutation row in Tasks 1 to 9 was seen red (list them), the R11 result, the answers to the Spec questions that the run settled (SQ2: did the private copy build; SQ13: did the layout persist; SQ16 stays unverified), that the S1 and S13 greps (check scripts) belong to fe0a's plan and were run by hand in Step 1, and the founder gates below.

## Spec questions

| Id | Question | What the plan assumed |
|---|---|---|
| SQ1 | The spec fixes `AGENT_OPEN`, `postTurn(body, {signal})`, `openTurnEvents(turn, handlers, {after})`, `buildHistory(messages, bound)` and `normalizeText`, but not the names or shapes of `machine.ts`' state and events, `copy.ts`' keys, `inline.ts`' AST, `chatClient`'s `newTurnId`, `langHint`, `TurnBody` and result shape, or `types.ts`' sub-types. The plan files were written in parallel. | The names and shapes in "Interfaces consumed from fe0a", with the reducer behaviour listed there. If fe0a's plan differs, only the import lines and the event dispatches in `AgentDock.tsx`, the destructured fields in `Transcript.tsx`/`StepCard.tsx`, `parseBody` use in `Answer.tsx`, and the `AnswerAst` indexed types in `marks.ts` change; the browser tests pin the behaviour, not the names. **Reconciled by the 2026-10-06 audit against fe0a's real `machine.ts`, `chatWire.ts` and `chatClient.ts`:** the dock dispatches `open`/`close` (the reducer ignores `send` unless `visibility` is `"open"`), builds `post_failed` with `classifyFailure(res, bound !== null)`, reads `state.refusal`, `state.limit` and `state.failure.{kind,code,text}`, and `accepted.leftToday` may be null. |
| SQ2 | `.next` is shared and peers serve it now (a `next dev` and two `next-server` processes at the time of writing); the spec says only "never run while another session serves it, use a separate port". | A private copy of `frontend/` with `node_modules` an APFS copy-on-write clone (`cp -cR`), never a symlink (Task 0), port 3100, `PHIUTO_E2E_TREE=inplace` only when no peer serves. The copy tree is unverified here: a failure of the symlinked `node_modules` under `next build` falls back to `inplace` when allowed, else stop and ask. |
| SQ3 | Master section 7's recipe builds with `NEXT_PUBLIC_ENGINE_URL=http://127.0.0.1:8099` and an unspecified privacy URL, then runs `verify-build-output.sh`. That script flags a raw IP and any host not in `tools/guard/build-output-hosts.txt` (a HARD STOP file), and both values are inlined into the bundle. | `http://localhost:8099` (no dot-and-letters TLD, so the script's pattern ignores it; `engineBase` accepts it as loopback) and `https://github.com/site/privacy` (a host already in the baseline). The test site is still reached at `127.0.0.1:3100`. |
| SQ4 | Spec 9 and 6 describe the Tier 0 style block for body padding and `--agent-dock-h` only and say layout is "inline layout and existing classes". Inline styles cannot carry the sheet or panel media queries. | The one static `<style>` (`LAYOUT_CSS`) also carries the dock and launcher placement, in `[data-agent-*]` attribute selectors (no `.agent-*` class, so nothing collides with the design peer's classes later), plus the 1200 px room-making margin on `main` and `footer` through `html[data-agent-open]`. |
| SQ5 | Classes and tokens wished for, for the design peer (nothing was edited): `agent-launcher`, `agent-dock`, `agent-dock-head`, `agent-log`, `agent-msg-user`, `agent-msg-assistant`, `agent-steps`, `agent-step`, `agent-claim` (with `data-status`), `agent-sources`, `agent-source`, `agent-composer`, `agent-starters`, `agent-limit`, `agent-banner` as in frontend 10; a `.chip` with `min-height: 44px` at every pointer type (today only `pointer: coarse`); a `.btn` variant for a full-width bar; `--agent-dock-w` and `--agent-dock-h` as documented tokens; a modal-weight shadow decision for the panel (`--shadow-lg` exists, unused); a `--nav-h` that equals the real header height (the test reads `--nav-h`). Until they land the dock uses `.btn`, `.chip`, `.input`, the `Mark` classes and the variables above. | Inline styles on existing variables; no dead-css conflict because no class is added. |
| SQ6 | Frontend 11 says "Under each block: Cited (n) and Also read (m)", but `sources[]` is answer-wide in the wire contract. | Rendered once per answer, after the blocks; each source's own quote(s) from the claims that cite it appear in its row. |
| SQ7 | A `limit` frame carries counts only, while "every non-done ending is preceded by a frame carrying a sentence". | With no `detail` the dock says the lower-bound line ("At least N answers left today") as the steady sentence; with a 429 it shows the server's `detail`. The backend plan may prefer to send a `detail` with the frame. |
| SQ8 | Frontend 11: one line "under each answer" says what Checked means, and "From Phiuto's guide." replaces it when every claim is of the own-guide kind. | The Checked line is shown when at least one claim is drawn checked; the guide line when every claim that is in the prose is own-guide; otherwise no line (nothing to explain). |
| SQ9 | The house floor is 44 px targets, but a source chip `[1]` sits inside a sentence. | 24 px high (WCAG 2.5.8's own size, inline exception), buttons not links; every dock control is 44 px. |
| SQ10 | Files not in the spec's section 2 table: `agent/labels.ts`, `agent/dockShared.ts`, `agent/scoutId.ts`, `agent/answer/marks.ts`, and two node tests. | `scoutId.ts` is named in section 12 but in no row; owned here because the chip is a dock feature. Pure logic that decides what a mark means lives in `marks.ts` so its mutation checks are fast node runs, not builds. |
| SQ11 | The launcher is rendered inside `<main>` (the layout's child) and the dock in a body-level portal. Launcher while open is `visibility: hidden`, still in the DOM. | Keeps `aria-controls` valid and lets focus return; `aria-controls` points at an id that does not exist until the first open (harmless while `aria-expanded` is false). |
| SQ12 | Whether Playwright serves the CORS preflight and a finite `text/event-stream` to `EventSource` exactly like the real engine was unverified (spec 17). | Probed while writing this plan (2026-10-06, scratch script, Chromium from the 1.62 cache, a page served by `page.route` at `127.0.0.1:3100` calling the stub at `localhost:8099`): the cross-origin POST with `X-Phiuto-Request` and a JSON body, the 202 body, an `EventSource` receiving the `status` and `answer` frames and the named `end`, a network abort (`TypeError: Failed to fetch`), a 429 whose `Retry-After` is readable through `access-control-expose-headers`, and a held event response closed by `es.close()` all behaved as the real engine does. Firefox and WebKit were not probed. If a later engine differs, fall back to the loopback Python stub the spec names (the `Origin` class in `test_security_browser.py`) behind the same `Engine` interface; that rewrites `Engine.handle` only. |
| SQ13 | R11 (layout persistence on Next 15.5.25) is unverified. | It persists (App Router partial rendering); Task 9 proves it with a `window` marker and the transcript. |
| SQ14 | Firefox and WebKit. Master 7 said the local cache held older builds and launch failed; checked 2026-10-07 with Playwright 1.62.0: Chromium 151, Firefox 153 and WebKit 26.5 all launch. | The run script probes which engines launch (`phiuto-e2e.sh engines`) and the gate runs EVERY engine that launches (the engine-parametrised tests: S18, the widths, the focus walk, reduced motion, the phone test). A browser is never installed here; an engine that cannot launch is reported as unrun in the gate message. The "Tab is never trapped" check is a Shift+Tab from Close, because a forward Tab proves nothing on Firefox. |
| SQ15 | `StepCard.tsx` in the spec table is the guide step card (FE1). | In FE0 it is the work log of real step frames and the throttled polite region; FE1 adds the guide card to the same file. |
| SQ16 | iOS keyboard behaviour with `visualViewport` is unverified (R9); the sheet uses `dvh` only. | No `visualViewport` listener in FE0; the phone test checks layout and tap, not the keyboard. |
| SQ17 | Esc handling: the spec says a document-level listener while a plan is active; FE0 has no plan. | Esc is handled on the `aside` (events from inside the dock), first press Stop, second Close. The document-level listener, `defaultPrevented`/modal/nav-sheet ignore rules and the takeover exclusion arrive with FE3. Inside the dock, those surfaces make it inert anyway (Task 9). |
| SQ18 | A 404 `not_found` on a POST with `scout`: "drops the chip and offers to ask again without it". | The chip turns off, the banner shows fe0a's `SCOUT_GONE` sentence ("That scout is no longer available. Ask again without it?", the client's own sentence, spec 12 "the dock says so"; the server's `detail` is not shown), and Retry reads "Ask again without the scout". |
| SQ19 | `NEXT_PUBLIC_AGENT=` (empty) versus unset for the flag-off build. | The script passes the empty string; `AGENT_FLAG` is `=== "on"`, so both mean off. |
| SQ21 | A fixed-height sheet leaves the scrolling body 24 px high at 400% zoom (320 by 256 CSS px) and 83 px on a landscape phone, hiding the AI disclosure. | The Tier 0 style block carries a short-height fallback (below 420 px tall: the whole sheet scrolls, the composer is sticky), pinned by `test_the_dock_stays_usable_in_a_short_viewport`. OPEN for the design peer: keep the behaviour when the `agent-*` classes replace the block (no CSS file is touched here). |
| SQ20 | BR2's ring half and S12's ring half need the ring (FE1). | BR2 here is the dock's own box in place (Task 8); the ring halves are FE1's. BR5 (user path against agent path parity) is FE2's: no registry or handlers exist in FE0. |

## Founder gates

- No visitor can see anything from this plan until the flag is set, and the flag is not set in any deploy before the privacy notice with the chat section is published (master gate L2); ADR 0021 must be approved before user-facing code is merged (W0), although this plan's code is dark. Say so when handing over.
- ADR-0003 and `.claude/CLAUDE.md` still say the site has no test suite; `tools/checks/agent/*.test.ts` and `backend/tests/test_agent_browser.py` need the founder's one-line amendment (master section 0, item 7).
- The announcement to the onboarding session (Task 0 Step 2, sent by the controller) needs its acknowledgement or the founder's written word before Task 4.
- `tools/guard/build-output-hosts.txt` is red at HEAD for `datacvr.virk.dk` (a protected file): the founder may re-baseline it; until then the gate is "no host beyond the run script's record".
- The wording the dock shows from fe0a's `copy.ts` (disclosure, capability, scope, data, chip note, "Phiuto's AI assistant") goes to the legal reviewer together (frontend 10 and 20, item 7); this plan adds none of its own beyond labels.
- The design peer's confirmation of the Checked rule for `own:<entry>` claims (frontend 11, D-FE5): `marks.ts` implements the spec default (unmarked); if the answer flips, `judgeClaim` and its node test change in one place.

## Exit gate checklist (frontend 16, row FE0, browser half)

| Spec item | Task and command that proves it |
|---|---|
| `typecheck`, `lint`, `build`, `verify-build-output` green | Task 10 Steps 2 and 3: `cd frontend && npm run typecheck && npm run lint`; `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" plain` |
| Playwright: ask | Task 5 `test_ask_and_answer_one_post_per_press` |
| Answer with marks only per status | Task 6 `test_marks_follow_the_servers_status_and_nothing_is_stored`; Task 1 `marks.test.ts` (S3 rows, mutations A to E) |
| Limit, refusal, offline | Task 7 `test_limits_refusals_and_offline_say_what_happened` |
| Stop | Task 7 `test_stop_ends_the_turn_and_escape_stops_then_closes` |
| S18 green with its mutation red | Task 5 Steps 4 to 6 (`-k disclosure`; mutants "composer before disclosure" and "header text dropped") |
| No horizontal scroll at 320, 390, 768, 1024, 1199, 1200, 1440 (the last three with the dock open) | Task 8 `test_no_horizontal_scroll_at_every_width` (all seven with the dock open) |
| No storage written | Task 5 (S18 test storage equality), Task 6 (equality plus reload), Task 9 (only the site's own key) |
| A build without the flag has no launcher | Task 4 `test_flagoff_build_has_no_launcher_and_never_requests_the_dock`; Task 10 Step 5 |
| `.ts`-suffixed imports build | Task 10 Step 3 (the build imports `./x.ts` from components) |
| No `securitypolicyviolation`, no page error, no hydration mismatch | `session()` asserts it at the end of every browser test (Task 3) |
| Recipes BR1 to BR4, BR7, BR9, BR11 | BR1 Task 5; BR2 (FE0 form) and Review Focus 1 Task 8; BR3 Task 8; BR4 Task 8; BR7 Task 9; BR9 Task 8; BR11 Task 9 (BR5 is FE2's; the ring halves of BR2 and BR7 are FE1's) |
| S16 static pages | Task 4 `test_the_scout_pages_stay_static`; Task 10 Step 3 |
| S17 dark by default | Task 4 (both tests, mutation S17) |
| S19 browser half | Task 9 `test_the_conversation_survives_the_move_to_a_run_and_scout_text_follows_the_chip` |
| Bar | `N passed, 0 skipped`: Task 10 Step 4 (`36 passed` on Chromium, `68 passed` with Firefox and WebKit) and Step 5 (`1 passed`); engines that cannot launch are reported unrun |
| Browser stub is the real wire | Task 3 (`wire` facade, `3 passed`); X1 adds the differential acceptance test |

