# Ask Phiuto, W0 and W1: Execution Protocol

> **Audience:** the controller (the session that runs the plans), the implementer and reviewer subagents it dispatches, and the founder who reads the result. **Read with** the [implementation index](2026-10-06-phiuto-superagent-implementation-index.md) and the [engineering standards](2026-10-06-phiuto-superagent-engineering-standards.md). Nothing in this document changes what a plan builds; it says how the plans are run, checked and reported.

This protocol adapts the `superpowers:subagent-driven-development` skill to this repository. Where the skill and this protocol differ, **this protocol wins**. Where this protocol and the repo's own rules (`CLAUDE.md`, `.claude/CLAUDE.md`) differ, **the repo's rules win**. The spec ([master design](../specs/2026-10-06-phiuto-superagent-design.md)) is the authority the plans argue from: when a plan contradicts the spec, the controller rules (section 6), records the ruling, and tells the founder at the end.

## 1. The ten rules (the short version)

1. **No commits, ever; git is read-only.** No `git add`, `commit`, `rm`, `mv`, `push`, `stash`, `checkout`, `switch`, `restore`, `reset`, `clean`, `apply`, `merge`, `rebase`, `cherry-pick`, `revert`, `tag`; no branch, no worktree. (The hooks stop only some of these: `git restore <path>` and `git checkout <path>` pass and would erase a peer's uncommitted edit.) No step deletes a file; a half-built file is quarantined with `mv x x.wip`. The founder lands history. Every task ends in a Checkpoint, not a commit. Read-only git (`status`, `diff`, `log`, `show`, `ls-files`, `hash-object`, `check-ignore`, `rev-parse`) is fine.
2. **One implementer at a time.** Tasks run in the order of the index. Each task is followed by its own fresh reviewer before the next task starts.
3. **The task text is the requirement.** An implementer builds exactly what its task says, with the exact values in the task, and nothing else. No improvements, no extra files, no "while I am here".
4. **If anything is unclear, stop and ask** (status `NEEDS_CONTEXT` or `BLOCKED`). A guess that passes a test is still a guess. Asking is never penalised; guessing is.
5. **A test never seen red is not evidence.** Every task shows RED before GREEN, and every mutation row is run (apply the mutant, see exactly the named test go RED, restore, see GREEN). Reports carry the output, not a claim.
6. **Nothing sensitive leaves the machine or enters a file.** No secrets, no key-shaped strings (not even dummies in a quoted literal), no real personal data, no `.env*` reads, no `env` dumps. Section 9.
7. **The tree is shared.** Other sessions hold uncommitted edits in the same working tree. Create new files in the owned paths only; edit shared files only by exact-string `Edit` after the announcement the plan prescribes; never leave a red test file where a peer's full test run will collect it (section 10).
8. **Evidence format is fixed** (section 8). A report without RED, GREEN, the mutation table and the footprint is not a report.
9. **Rulings are ledgered.** Any decision the controller takes on the founder's behalf is written in the ledger as `Ruling: ...` and repeated in the final report.
10. **Stop and ask the founder** only for the cases in section 6.2. Everything else is decided, recorded and continued.

## 2. What differs from the skill, and why

| The skill says | This program does | Why |
|---|---|---|
| Work in an isolated worktree; never start on `main` without consent | Work on `main` in the shared tree; no worktree, no branch | `.claude/CLAUDE.md` standing constraint 3 forbids both; the founder chose subagent-driven execution on 2026-10-06 knowing the tree is shared |
| The implementer commits; the reviewer reads `BASE..HEAD` | No commits. A **snapshot before** each task and a **package after** it (Appendix A) replace `BASE`, `HEAD` and `review-package` | `.claude/CLAUDE.md` standing constraint 2 |
| `review-package PLAN BASE HEAD` | `sdd-package.sh` (Appendix A): per-task diff of the owned files against the snapshot, plus a list of changed files outside the owned paths | Same |
| Never dispatch implementers in parallel | Same, and also no parallel reviewers while an implementer runs | A peer's full test run must never meet two half-built lanes |
| One ledger per plan file | **One program ledger** (the index's workspace); task ids carry the plan id (`K0a-T3`) | Seven plan files, one program |
| Final whole-branch review on the most capable model | One **lane review** after each plan's gate (most capable model), then one **cross-lane review** of the interface files and the exit gate | A single reviewer cannot hold tens of thousands of lines |
| Finish with `finishing-a-development-branch` (merge, PR) | Not used. The program ends with a hand-off report to the founder (section 12.4). The workspace is **kept** until the founder has landed the files | No merge, no PR, no push |
| Stop only for four classes | Those four plus the repo-specific cases in section 6.2 | Hard stops, shared files, founder-owned wording |
| Choose the least capable model that can do the task | The index lists a model tier per task; `haiku` is not used for any task that carries mutation steps | Mutation procedures need several correct turns; turn count beats token price |

## 3. Roles

| Role | Is | Does | Never |
|---|---|---|---|
| **Controller** | The session that runs this protocol | Preflight, snapshots, briefs, dispatch, packages, rulings, ledger, messages to peers and the founder, gate runs | Writes task content (code, tests, data, docs) itself; fixes a finding itself; pastes plan text or reports into its own context |
| **Implementer** | A fresh subagent per task (and per fix round 4 to 5) | Builds one task; runs its tests and mutations; writes the report file | Dispatches subagents; commits; touches a file the task does not name; messages peers; reads secrets |
| **Task reviewer** | A fresh subagent per task | Reads brief, report and package; returns a spec verdict and a quality verdict | Edits anything; re-runs the implementer's suite; dispatches subagents |
| **Lane reviewer** | A fresh most-capable-model agent after each plan | Reviews the lane as a whole against the standards, the contracts and the exit gate | Edits anything |
| **Founder** | The product owner | Grants the gates in the index; approves wording; lands history | |
| **Peers** | Other live sessions in the same tree (design, onboarding and navigation, security) | Own the files the index names as shared | Are messaged only by the controller, only with the messages the plans prescribe |

## 4. Preflight (once, before any task; the controller)

Run every step from the repo root (`cd "$(git rev-parse --show-toplevel)"`). Record each result in the ledger.

- [ ] **P1 Read** the index, this protocol and the standards completely. Read each plan's header, Global Constraints and Review Focus when its lane starts.
- [ ] **P2 Verify the plan lock.** `shasum -a 256 -c docs/superpowers/plans/2026-10-06-phiuto-superagent-PLAN-LOCK.sha256` must print `OK` for every plan file. Any other result means a plan changed after the hand-off: stop and ask the founder. Plan files are never edited during execution; a defect is a ruling, not an edit.
- [ ] **P3 Record the baseline.** `git rev-parse --abbrev-ref HEAD` must print `main`. Record `git rev-parse HEAD` and `git status --short | wc -l`. Peers' modified and untracked files are part of the baseline; they are not ours and not our concern, but they must not change because of us.
- [ ] **P4 Tools.** Record `backend/.venv/bin/python --version` (3.13.x), `node --version` (the repo pins Node 24 in `frontend/.nvmrc`; plans were run on 25.8.2), `uv --version`. Never install anything.
- [ ] **P5 Workspace.** Resolve the skill's scripts directory with `ls -d ~/.claude/plugins/cache/*/superpowers/*/skills/subagent-driven-development/scripts` (call it `$SDD`; it must print exactly one path, otherwise stop and ask). Run `WS=$(bash $SDD/sdd-workspace docs/superpowers/plans/2026-10-06-phiuto-superagent-implementation-index.md)`. The directory is git-ignored by design. Run `mkdir -p $WS/briefs $WS/reports $WS/packages $WS/tools $WS/strays`. Create the ledger `$WS/progress.md` with the first line `# SDD ledger — plan: docs/superpowers/plans/2026-10-06-phiuto-superagent-implementation-index.md`. With the `Write` tool, create `$WS/tools/sdd-snapshot.sh`, `$WS/tools/sdd-package.sh` and `$WS/tools/sdd-sweep.sh` from Appendix A, `$WS/tools/preflight.py` from Appendix C, `$WS/owned.txt` from Appendix B, and `$WS/constraints.md` (the index's "Global Constraints" section, copied verbatim, plus the "Dispatch preamble" line of section 7).
- [ ] **P6 Existing-code preflight.** Run the symbol checks of Appendix C. Every row must print `ok`. A `MISSING` row means a peer changed code the plans rely on: stop and ask the founder; do not adapt a plan on your own.
- [ ] **P7 Backend baseline.** `cd backend && uv run pytest -p no:warnings -q -rA > "$WS/backend-baseline.txt" 2>&1; tail -3 "$WS/backend-baseline.txt"`. Record the counts in the ledger; the file holds the per-test outcomes. Failures that exist now are not ours; the gate is "every test id that PASSED in the baseline PASSES afterwards, and every new test passes" (a count is not a baseline: peers add tests).
- [ ] **P8 Frontend baseline.** `cd frontend && npm run typecheck && npm run lint`. Record the result. Do not build (a peer may be serving `.next`).
- [ ] **P9 Peers.** Run `ListAgents` (load `SendMessage` with `ToolSearch` if it is deferred). Identify the onboarding and navigation session, the security session and the design session by what they hold (their `files_claimed` in `.claude/agent-sessions/`, not their frozen first-prompt summary). If neither tool is available, put each message text in the checkpoint report for the founder to relay and ledger `relay-pending`. The messages to send are written in W0 Task 1 and in the tasks that edit shared files; send nothing else. Messaging is a controller duty: implementers never message anyone.
- [ ] **P10 Pre-flight scan table (the skill requires it).** Copy the index's "Task file and interface matrix" into the ledger. For each row, spot-check one claim against the plan text; add a `Ruling:` line for any mismatch. A matrix you did not look at is not a scan you ran.
- [ ] **P11 Gate status.** Write the founder-gate table of the index into the ledger with `granted` or `pending` per gate. Pending gates block only the tasks the table names (section 6.3).
- [ ] **P12 Ownership check.** `git status --short` filtered by the owned patterns of Appendix B must show nothing before the first task (nothing of ours exists yet) except files a previous run of this program created.
- [ ] **P13 Consent line.** Append to the ledger: `Ruling: working on main in the shared tree, no worktree, no commits (.claude/CLAUDE.md standing constraints 2 and 3; the founder chose this execution method on 2026-10-06) — the skill's worktree step does not apply — cost if wrong: none, nothing is committed`.

## 5. The task loop

Tasks run in the order of the index, one at a time. For task `<PLAN>-T<N>` (for example `K0a-T3`):

1. **Snapshot.** `bash $WS/tools/sdd-snapshot.sh $WS`. It copies the owned files into `$WS/before/` and records the other changed files in `$WS/before.manifest`.
2. **Brief.** `bash $SDD/task-brief <plan file> <N> $WS/briefs/<PLAN>-T<N>-brief.md`. The brief is the task's full text; its last task also carries the plan's trailing sections, which is harmless. Pass the **file**, never paste the text.
3. **Dispatch the implementer** with the template of section 7.1 and the model from the index's dispatch table (always pass `model` explicitly). The dispatch names: where the task fits (one line), the brief path, the constraints path (`$WS/constraints.md`), the standards path, interfaces from earlier tasks the brief cannot know, your resolution of any ambiguity you noticed, and the report path `$WS/reports/<PLAN>-T<N>-report.md`. Record the agent identity: fix rounds 1 to 3 resume it with `SendMessage`.
4. **Handle the status.**
   - `DONE`: go to step 5.
   - `DONE_WITH_CONCERNS`: read the concerns; fix correctness or scope concerns before review; note the rest and proceed.
   - `NEEDS_CONTEXT`: answer from the plan, the spec and the standards; if they do not answer it, rule (section 6.1) or ask the founder (section 6.2); re-dispatch with the answer.
   - `BLOCKED`: assess: missing context (re-dispatch with it); too hard (re-dispatch on `opus`); too large (split the dispatch, not the plan); plan defect (rule, ledger, re-dispatch carrying the ruling). Never retry the same model with the same input.
5. **Evidence check (controller, thirty seconds).** The report file must contain every item of section 8. Missing evidence is `NEEDS_CONTEXT`, not a pass.
6. **Sweep, then package.** `bash $WS/tools/sdd-sweep.sh $WS` (iCloud conflict copies; exit 1 means INSPECT: stop and compare), then `bash $WS/tools/sdd-package.sh $WS $WS/packages/<PLAN>-T<N>.md`. Read only its two lists, not the diff: the footprint must match the files the task declares; **every file outside the owned patterns must be classified** as a peer's edit (ignore, note) or a stray (the implementer wrote it: send it back, and quarantine per section 11).
7. **Dispatch the task reviewer** (template 7.2; model per the table; paths: brief, report, package, constraints). One reviewer, read-only. Never tell it what not to flag.
8. **Fix loop** (the skill's rules): spec ❌, any Critical or Important finding, or a ⚠️ you confirm enters the loop; Minor findings are ledgered (`<id>: minor (deferred): ...`) and go to the lane review. Rounds 1 to 3 resume the implementer with the findings verbatim; rounds 4 to 5 use a fresh implementer on a more capable model and the framing "a prior implementer attempted this task N times; you own it now; read the report file". Each round: take a new snapshot is **not** needed (the package compares against the task's snapshot); the implementer appends a fix report with the covering tests, the command and the output; re-package; scoped re-review with the skill's re-review template. Five rounds at most; at the breaker adjudicate each open finding and ledger a ruling.
9. **Complete.** Append `<id>: complete (footprint <n> files; review clean | <k> parked)` to the ledger. Nothing is deleted: every Python command runs with `PYTHONDONTWRITEBYTECODE=1`, so no stale bytecode can hide a mutant and there is no cache to clear. Post one line of status to the founder at each plan boundary, not after each task.

**Batching.** Several tiny same-shape tasks (the three handbook-content tasks of K0, for example) may share one dispatch when the index's dispatch table marks them `batch`; the package and the review are then one unit.

## 6. Deciding versus asking

### 6.1 The controller rules, records and continues

Ambiguities, a plan that disagrees with itself, a count that is off by one, an anchor that moved by a line, a reviewer finding that conflicts with the plan text, a cap that a task would exceed. Weigh the spec (binding) against the plan (its argument), decide, and write `Ruling: <what> — <why> — <what it costs if wrong>` in the ledger. A silent discard of a finding is forbidden; every adjudication is a ledger line.

### 6.2 The controller stops and asks the founder

Stop the affected work, finish whatever does not depend on it, and ask (one question, with a recommendation) when:

1. **A protected path is involved.** Any step that edits a path of `.claude/hard-stop-paths.json`, or an approval flag, or `apply.sh`. A hook refusal is not a bug: stop and follow `.claude/APPROVAL-FLOW.md`. Never work around it, never restate the protected list in a document.
2. **A founder-owned gate** (G1 to G3 and the copy approvals of the index) is needed for the next step.
3. **Visitor-facing or legal wording** would change: any sentence a visitor can read, any handbook or closed-answer text, any privacy or legal text. Implementers never "improve" wording and never flip a `draft` status.
4. **A destructive or irreversible operation** beyond clearing git-ignored caches and the controller's own workspace: deleting any file other than a cache, overwriting a file the plan does not name.
5. **A security-sensitive action**: reading or handling a secret, touching credentials, a network call, anything that could emit an OpenAI-shaped identifier.
6. **An effect outside this tree**: a message to a peer that the plans do not prescribe, any push, merge or publish.
7. **Every path forward is a guess**: the plan is broken so badly that two reasonable implementers would build different, both defensible, behaviours that the founder would care about (security, privacy, cost, copy).
8. **A peer's uncommitted work blocks a task** (an anchor the plan edits has changed in a way that is not a one-line drift).

### 6.3 A gate that is pending

Mark the tasks it blocks `BLOCKED-ON-GATE <gate>` in the ledger (the index's gate table lists them), run every task that does not depend on them, and put the open gates at the top of the plan-boundary status line and of the final report. Do not skip ahead by assuming the gate will be granted.

## 7. Dispatch templates

**Dispatch preamble** (the first line of every implementer and reviewer prompt, and the last line of `$WS/constraints.md`): `Run every Bash command with PYTHONDONTWRITEBYTECODE=1 UV_FROZEN=1 UV_OFFLINE=1 NEXT_TELEMETRY_DISABLED=1 set, and start each command with cd "$(git rev-parse --show-toplevel)".`

The skill's `implementer-prompt.md` and `task-reviewer-prompt.md` supply the general structure; fill them in as below. These blocks are the repo-specific part and go into **every** implementer and reviewer dispatch.

### 7.1 Implementer: the blocks to include

```
You are implementing <PLAN>-T<N>: <task title>.
Read first, in this order: (1) <BRIEF_FILE> (your requirements, with the exact values to use verbatim),
(2) <WS>/constraints.md (the Global Constraints that bind every task), (3) the Definition of Done and the rules of
docs/superpowers/plans/2026-10-06-phiuto-superagent-engineering-standards.md. Work from the repo root.

Where this task fits: <one line>. Interfaces from earlier tasks the brief cannot know: <list or "none">.
My resolution of any ambiguity I noticed: <list or "none">.

HARD RULES
- NO git changes: no add, commit, rm, mv, push, stash, checkout, switch, restore, reset, clean, apply, merge, rebase, branch, worktree. Read-only git (status, diff, log, show, ls-files, check-ignore, rev-parse, grep, blame, hash-object) is fine. Never delete a file: quarantine with mv x x.wip.
- RUN ENV: every Bash command runs with PYTHONDONTWRITEBYTECODE=1 UV_FROZEN=1 UV_OFFLINE=1 (prefix it if you run a command by hand). Never uv add, uv pip, pip install, uv run --with, npx. Use grep -rnE, not rg.
- STUB FIRST: never leave a collection, import or type error in the shared tree (see the plan's Global Constraints).
- Scripts you write run only on copies inside scratch; never follow a symlink into the repository.
- Create or edit ONLY the files the task names. Shared files only by the exact-string Edit the task gives; if the anchor is
  absent or not unique, STOP and report NEEDS_CONTEXT. Never overwrite a file you were not told to.
- The tree is shared with other live sessions. Never leave a failing test file in place when you stop: if you cannot reach GREEN,
  report BLOCKED and say which files you created.
- No new dependency (no pip, uv add, uv run --with, npm install, npx). No network. No model call.
- Sensitive data: never open .env* files, never run env/printenv, never print or write a key-shaped string, never use real
  personal data. Build any dummy secret at run time as the Global Constraints say.
- Do not dispatch subagents. Do not message anyone.
- If anything is unclear, or the brief and the repo disagree, ASK NOW (NEEDS_CONTEXT). Do not guess. Do not weaken a test to pass it.
- Follow TDD exactly as the steps order it: write the failing test, run it, see it RED for the stated reason, implement, see GREEN.
  Run every mutation step: apply the mutant with an exact-string Edit, run ONLY the named test, see it RED, restore with the inverse Edit,
  see GREEN. Prefix every Python command with PYTHONDONTWRITEBYTECODE=1 (no stale bytecode, nothing to delete).

REPORT: write the full report to <REPORT_FILE> using the report skeleton of the protocol's section 8, then reply with at most
15 lines: Status (DONE | DONE_WITH_CONCERNS | BLOCKED | NEEDS_CONTEXT), a one-line test summary (counts and "output pristine"
or what was not), your concerns, the report path.
```

### 7.2 Task reviewer: the blocks to include

```
You are reviewing <PLAN>-T<N> (spec compliance, then quality). Read-only: change nothing, run no git command that writes.
Read: the brief <BRIEF_FILE>, the report <REPORT_FILE>, the package <PACKAGE_FILE> (the diff of the task: it has no commits),
and the constraints <WS>/constraints.md. Judge the code against the Definition of Done and the rules of the engineering standards.

Check in particular: (1) the footprint in the package equals the files the task names, nothing more, and every outside file is
accounted for; (2) the code in the package equals the code in the brief where the brief gives code (differences need a reason in
the report); (3) the report's RED, GREEN and mutation evidence is present, matches the steps, and is believable (a RED for the
wrong reason is a finding); (4) no secret-shaped string, no real personal data, no new dependency, no protected path, no commit
step or git change; (5) the task's tests would fail if the behaviour broke (name one plausible mutant that would survive, if any).
Do not trust the report. Do not re-run the whole suite; run one focused test only for a specific doubt and say why.
Output: Spec compliance (✅/❌/⚠️ cannot verify from the package), Strengths, Issues (Critical / Important / Minor, with file:line),
Task quality (Approved | Needs fixes).
```

### 7.3 Lane reviewer (most capable model)

Give it the lane's plan file, the lane's cumulative package (`sdd-package.sh` against the snapshot taken when the lane started), the standards, the index's contracts table, the ledger's deferred minors and rulings, and the lane's exit-gate checklist. It reviews the lane as a whole: contracts, naming consistency, duplicated logic, standards compliance, test-suite health (time, flakiness, order dependence), and the deferred minors.

## 8. Evidence standard (the report skeleton)

The implementer writes this to its report file. Command output is quoted, trimmed to the lines that matter, and contains no secret.

```
# <PLAN>-T<N> report
Status: <...>            Model: <...>            Date: <YYYY-MM-DD>
## What I built            (file list with line counts and `shasum -a 256` of each created file)
## RED / GREEN             (per test group: the command, the failing output with the reason it fails, then the passing output)
## Mutation table          | mutant (file, old -> new) | test run | RED line seen | restored | GREEN line seen |
## Standards               (which standards checks ran: S0 fitness tests, layering net, static guard; their output lines)
## Footprint               (git status --short of ONLY the owned paths you touched; nothing outside)
## Output hygiene          (warnings? stack traces? stray prints? "pristine" or what was not)
## Deviations and concerns (anything that differs from the brief, with the reason; open doubts)
## Questions asked and answers received
```

## 9. Sensitive data and secrets

- Never open `.env`, `.env.*`, key files, token stores, browser profiles or cloud credentials; never run `env`, `printenv`, `set` or anything that prints the environment; never `cat` a file you have not been told to read.
- Never write a string shaped like an API key, token or password into a file, a test, a report or a message, not even a dummy. Dummies are assembled at run time as the Global Constraints say. Never write an OpenAI-style identifier prefix.
- Test data holds invented private persons and `example.invalid` hosts only. No real names of customers, no real addresses, no real phone numbers.
- Reports and messages say "a key-shaped value at `file:line`" instead of quoting it. If a secret appears by accident (a log, a fixture, a diff), do not copy it, stop, and tell the controller, who tells the founder.
- Nothing from this program is sent anywhere: no network, no model call, no telemetry. W1 has none to send.
- The ledger, briefs, reports and packages live in the git-ignored workspace. They are scratch: never paste them into a document in the repo.

## 10. The shared tree

- **Owned paths** are in Appendix B. Create and edit only there. The three shared edits (`live.ts`, `engineClient.ts`, one appended line in `backend/phiuto/knowledge/__init__.py`) are exact-string edits made only after the announcement of FE0a Task 1 and FE0b Task 0.
- **A red test file is visible to peers.** Between RED and GREEN a test file may fail collection for another session's full `pytest`. Keep that window to one task; never stop a task in RED (report `BLOCKED` and quarantine, section 11); never leave a half-written module that fails to import.
- **Ports and builds.** Never run `npm run build` in `frontend/` while a peer may serve `.next`; FE0b Task 0 builds in a private copy. Never start a server on a port you did not choose; the browser plan uses its own.
- **Caches.** Every Python command carries `PYTHONDONTWRITEBYTECODE=1`; nothing is deleted.
- **A peer reports breakage** you caused: stop, fix or quarantine within the same task, tell the controller.
- **iCloud conflict copies.** The repository is in iCloud Drive. A file rewritten while its upload is in flight can grow a copy named `name 2.ext` (pytest collects `test_x 2.py`, tsc includes `x 2.ts`), and iCloud may silently keep the older version. The controller runs `sdd-sweep.sh` (Appendix A) before every review package and every gate: a conflict copy of an owned file that is not newer than its live file is moved to `$WS/strays/`; a copy NEWER than its live file is reported INSPECT and stops the task until the controller has compared the two with `diff`. After every mutation restore the implementer's GREEN re-run is the check that the restore stuck. A founder gate asks whether to move the repository out of iCloud Drive.
- **Mutations in the shared tree.** A mutant lives for seconds: apply, run only the named test, restore at once. Mutate only files the task itself created; shared files are mutated in an overlay copy (Global Constraints, mutation procedure). Never leave a mutant in place when the task stops for any reason.
- **Scratch scripts never follow symlinks into the repository.** A bulk rewrite or extraction script runs only on a copy inside the workspace or scratch directory; it never writes through a symlink to a live file.
- **`git status` noise** is not ours. Compare only the owned patterns.

## 11. Quarantine, rollback and recovery

- **Quarantine, do not delete.** To take a half-built file out of the way of a peer's test run, rename it: `mv <path> <path>.wip` (it is no longer collected or imported). Deleting a file other than a git-ignored cache is the founder's call (section 6.2, item 4).
- **Undo an edit to a shared file** by the inverse `Edit` of the plan, or by restoring `$WS/before/<path>` over it with `cp` after the founder agrees. Never with git.
- **Abandoning a task**: quarantine its new files, record `<id>: abandoned (reason)` and the file list in the ledger, ask the founder what to do with the files.
- **Crash or lost context**: the ledger is the memory. Read `$WS/progress.md`; a task with a `complete` line is done and is never re-dispatched; a task whose last line is a fix round resumes at the next round; a task with a dispatch line and no report is re-dispatched with its snapshot retaken after checking the owned files for partial output.
- **Stray detection**: after any task, `sdd-package.sh` lists changed files outside the owned patterns. A file there that no peer owns is investigated before the next task starts.

## 12. Gates and the end of the program

### 12.1 Task Definition of Done

A task is complete only when: every step is checked and its expected output was seen; RED then GREEN with the reason stated; every mutation row run; output pristine; the S0 fitness checks, the layering net and the static guard that exist by then are green; the footprint equals the declared files; no standards rule of the engineering standards is violated; the review verdicts are ✅ and Approved (or the breaker rulings are ledgered); the ledger line is written.

### 12.2 Plan (lane) gate

The plan's own exit-gate checklist, run by the controller, then the lane review (7.3). A lane that has deferred minors lists them to the lane reviewer. Stress tests of a lane run at the lane gate in their default (small) scale; the deep scale is for the exit gate and for a founder's request.

### 12.3 Program exit gate

The index's "Verification: the W1 exit gate" section, in full. Then the cross-lane review of the interface files and the golden fixture. Then `shasum -a 256 -c` of the plan lock again (no plan file changed), and `git status --short` filtered to the owned patterns (every file there is expected; nothing else of ours exists).

### 12.4 The hand-off report to the founder

One message, written for the founder, with: what was built (counts of files, tests, checks); the gates and their results (exact counts); "what W1 does not prove" (copied from the index, updated); **Rulings I made** (every `Ruling:` line of the ledger, each with what it costs if wrong); deferred and parked findings; open founder gates and the tasks they block; the exact list of the three shared-file edits and how to inspect them (`diff -u $WS/before/<path> <path>` equivalents); and the instruction that nothing is staged or committed. Do not delete the workspace until the founder confirms they have landed the files.

## 13. Ledger format

```
# SDD ledger — plan: docs/superpowers/plans/2026-10-06-phiuto-superagent-implementation-index.md
Preflight: P1-P13 complete <date> (plan lock ok; HEAD <sha7>; branch main; backend baseline <p> passed <f> failed <x> xfailed; frontend typecheck/lint <ok|red: n>)
Ruling: <what> — <why> — <what it costs if wrong>
K0a-T1: dispatched sonnet <time> (agent <id>)
K0a-T1: report DONE (<n> tests, output pristine); package <path>; footprint 3 files, 0 stray
K0a-T1: review spec ✅ quality Approved
K0a-T1: complete (footprint 3 files; review clean)
K0a-T3: fix round 1/5 (2 addressed, 0 open: <one-liners>)
K0a-T4: minor (deferred): <one-liner>
FE0a-T2: BLOCKED-ON-GATE security-ack
K0a: lane gate green; lane review: <verdict>
```

## Appendix A. The three scripts (create with the `Write` tool in `$WS/tools/`; they are tested and read-only on the repo)

**`sdd-snapshot.sh`** (run it with `bash`; it writes only inside `$WS`):

```bash
#!/usr/bin/env bash
# sdd-snapshot.sh WS: copy every OWNED working-tree file into WS/before/ (replacing the previous snapshot) and record a hash
# manifest of everything else that differs from the index (a peer's files) in WS/before.manifest.
#   WS/owned.txt   one extended regex per line, anchored with ^ : the repo-relative paths this program may create or edit
set -euo pipefail
ws=$1
root=$(git rev-parse --show-toplevel)
cd "$root"
[ -s "$ws/owned.txt" ] || { echo "missing or empty $ws/owned.txt" >&2; exit 2; }

case "$ws" in */.superpowers/sdd/*) ;; *) echo "refusing: $ws is not a .superpowers/sdd workspace" >&2; exit 2 ;; esac
[ -d "$ws" ] || { echo "no such workspace: $ws" >&2; exit 2; }
rm -rf "$ws/before"   # the one deletion this program makes: the snapshot directory of its own git-ignored workspace
mkdir -p "$ws/before"

n=0
while IFS= read -r path; do
  [ -f "$path" ] || continue
  mkdir -p "$ws/before/$(dirname "$path")"
  cp -p "$path" "$ws/before/$path"
  n=$((n + 1))
done < <(git ls-files -c -o --exclude-standard | grep -E -f "$ws/owned.txt" | LC_ALL=C sort -u || true)

: > "$ws/before.manifest"
while IFS= read -r path; do
  [ -f "$path" ] && printf '%s  %s\n' "$(git hash-object -- "$path")" "$path" >> "$ws/before.manifest"
done < <(git ls-files -m -o --exclude-standard | grep -Ev -f "$ws/owned.txt" | LC_ALL=C sort -u || true)

echo "snapshot: $n owned file(s) copied to $ws/before; $(wc -l < "$ws/before.manifest" | tr -d ' ') other changed file(s) recorded"
```

**`sdd-package.sh`**:

```bash
#!/usr/bin/env bash
# sdd-package.sh WS OUTFILE: the review package for the task that ran since the last sdd-snapshot.sh. No commits involved.
#   1. Footprint: owned files whose content now differs from WS/before (new, edited, or deleted).
#   2. Stray report: files outside the owned patterns whose hash changed or that appeared since the snapshot.
#   3. Diff: unified, 10 lines of context, one section per footprint file.
set -euo pipefail
ws=$1 out=$2
root=$(git rev-parse --show-toplevel)
cd "$root"
[ -d "$ws/before" ] || { echo "no snapshot in $ws/before: run sdd-snapshot.sh first" >&2; exit 2; }

owned_now=$(mktemp); others_now=$(mktemp)
trap 'rm -f "$owned_now" "$others_now"' EXIT
{ git ls-files -c -o --exclude-standard | grep -E -f "$ws/owned.txt" || true; (cd "$ws/before" && find . -type f | sed 's|^\./||'); } | LC_ALL=C sort -u > "$owned_now"
while IFS= read -r path; do
  [ -f "$path" ] && printf '%s  %s\n' "$(git hash-object -- "$path")" "$path"
done < <(git ls-files -m -o --exclude-standard | grep -Ev -f "$ws/owned.txt" | LC_ALL=C sort -u || true) > "$others_now"

foot=(); stray=()
while IFS= read -r path; do
  [ -n "$path" ] || continue
  if [ -f "$path" ] && [ -f "$ws/before/$path" ]; then cmp -s "$path" "$ws/before/$path" || foot+=("$path")
  elif [ -f "$path" ] || [ -f "$ws/before/$path" ]; then foot+=("$path")
  fi
done < "$owned_now"
while IFS= read -r line; do stray+=("${line#*  }"); done < <(comm -13 <(LC_ALL=C sort "$ws/before.manifest") <(LC_ALL=C sort "$others_now"))

{
  echo "# Review package (no commits)"
  echo
  echo "## Footprint: owned files created, edited or deleted by this task (${#foot[@]})"
  for p in "${foot[@]:-}"; do
    [ -n "$p" ] || continue
    if [ ! -f "$ws/before/$p" ]; then s=new; elif [ ! -f "$p" ]; then s=deleted; else s=edited; fi
    printf -- '- %s (%s)\n' "$p" "$s"
  done
  echo
  echo "## Outside the owned patterns: changed since the snapshot (${#stray[@]}): a peer's edit, or a stray"
  for p in "${stray[@]:-}"; do [ -n "$p" ] && printf -- '- %s\n' "$p"; done
  echo
  echo "## Diff"
  for p in "${foot[@]:-}"; do
    [ -n "$p" ] || continue
    echo
    echo "### $p"
    a="$ws/before/$p"; b="$p"
    [ -f "$a" ] || a=/dev/null
    [ -f "$b" ] || b=/dev/null
    diff -u -U10 --label "before/$p" --label "after/$p" "$a" "$b" || true
  done
} > "$out"
echo "wrote $out: ${#foot[@]} footprint file(s), ${#stray[@]} outside the owned patterns"
```

**`sdd-sweep.sh`** (iCloud conflict copies; it moves, never deletes; run as `bash $WS/tools/sdd-sweep.sh $WS [--dry-run]`; exit 1 means a copy newer than its live file needs inspection):

```bash
#!/usr/bin/env bash
# sdd-sweep.sh WS [--dry-run]: iCloud conflict copies ("name 2.ext") of OWNED files. A copy that is not newer than its live file is
# moved (never deleted) to WS/strays/; a copy NEWER than its live file is reported INSPECT (exit 1); a peer's copy is only reported.
set -uo pipefail
ws=$1; dry=${2:-}
root=$(git rev-parse --show-toplevel); cd "$root"
moved=0; inspect=0; others=0
while IFS= read -r -d '' f; do
  rel=${f#./}; dir=$(dirname "$rel"); name=$(basename "$rel")
  if [[ "$name" =~ ^(.*)\ ([0-9]+)(\.[^.]+)?$ ]]; then live="$dir/${BASH_REMATCH[1]}${BASH_REMATCH[3]:-}"; else continue; fi
  [ -e "$live" ] || continue
  if ! grep -Eq -f "$ws/owned.txt" <<< "$live"; then echo "PEER (not ours, left alone): $rel"; others=$((others + 1)); continue; fi
  if [ "$rel" -nt "$live" ]; then echo "INSPECT (newer than live): $rel"; inspect=$((inspect + 1)); continue; fi
  if [ "$dry" = "--dry-run" ]; then echo "would move: $rel"; else mkdir -p "$ws/strays/$dir" && mv "$rel" "$ws/strays/$rel" && echo "moved: $rel"; fi
  moved=$((moved + 1))
done < <(find . \( -path ./.git -o -path '*/node_modules' -o -path '*/.next' -o -path '*/.venv' -o -path ./graphify-out -o -path ./.superpowers -o -path '*/__pycache__' \) -prune -o -type f -name '* [0-9]*' -print0 2>/dev/null)
echo "sdd-sweep: $moved owned copy(ies) handled, $inspect to inspect, $others peer copy(ies) left alone"
[ "$inspect" -eq 0 ]
```

All three were exercised on a throwaway repository with a tracked file edited by a "peer" before the task, a tracked file the task edited, new files, an appended file, a deleted file, a peer's concurrent edit, an implementer's stray file, and conflict copies older and newer than their live files; each landed in the right list. They have **not** been run in this repository's tree.

## Appendix B. Owned patterns (`$WS/owned.txt`, one extended regex per line)

Write these lines to `$WS/owned.txt` (the same list is in the index, section "Owned paths"). A path outside every pattern is a stray or a peer's edit.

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

## Appendix C. Existing-code preflight

Save this script as `$WS/tools/preflight.py` and run it from anywhere in the repo with `python3 $WS/tools/preflight.py` (standard library only, read-only: it parses with `ast` and never imports repository code). Every row must print `ok`; a `MISSING`, `SIGNATURE` or `COUNT` row means a peer changed code a plan relies on: stop and ask the founder. The rows were derived from the plans' text and all printed `ok` against the live tree on 2026-10-07.

```python
"""preflight.py: existing-code preflight for the Ask Phiuto plans (read-only; standard library only).

Two kinds of check, one line each in CHECKS:
  ("py",   "backend/phiuto/htmltext.py", "grounds_claim", ("text", "claim"))   a top-level def, class or assignment must exist;
                                                                               for a def, the listed parameter names must be a prefix
  ("text", "frontend/src/app/scout/live.ts", "export const SCOUT_OPEN", 1)    an exact string must occur exactly N times
Run from anywhere inside the repository. Prints one line per check (ok, MISSING, SIGNATURE or COUNT) and exits 1 if any is not ok.
It parses with `ast` and never imports repository code, so it has no side effects.
"""
from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

CHECKS: list[tuple] = [
    ('py', 'backend/phiuto/htmltext.py', 'normalise', ('s',)),
    ('py', 'backend/phiuto/htmltext.py', 'grounds_claim', ('quote', 'visible_text')),
    ('py', 'backend/phiuto/htmltext.py', 'is_grounded', ('quote', 'visible_text')),
    ('py', 'backend/phiuto/htmltext.py', 'fold_letters', ('text',)),
    ('py', 'backend/phiuto/htmltext.py', 'MIN_QUOTE'),
    ('py', 'backend/phiuto/htmltext.py', 'MIN_QUOTE_WORDS'),
    ('py', 'backend/phiuto/htmltext.py', '_BEST_SENTENCES_TEXT_MAX'),
    ('py', 'backend/phiuto/htmltext.py', '_CF_RANGES'),
    ('text', 'backend/phiuto/htmltext.py', 'MIN_QUOTE = 12\n', 1),
    ('text', 'backend/phiuto/htmltext.py', 'MIN_QUOTE_WORDS = 2\n', 1),
    ('text', 'backend/phiuto/htmltext.py', '_BEST_SENTENCES_TEXT_MAX = 150_000', 1),
    ('py', 'backend/phiuto/untrusted.py', 'withhold_instructions', ('text',)),
    ('py', 'backend/phiuto/untrusted.py', 'shown', ('text', 'limit')),
    ('py', 'backend/phiuto/untrusted.py', '_readings', ('text',)),
    ('py', 'backend/phiuto/claimcheck.py', 'numbers', ('text',)),
    ('py', 'backend/phiuto/claimcheck.py', 'check', ('text', 'facts', 'allowed')),
    ('py', 'backend/phiuto/claimcheck.py', 'sentences', ('text',)),
    ('py', 'backend/phiuto/claimcheck.py', 'Verdict'),
    ('py', 'backend/phiuto/namesafe.py', 'has_name', ('text', 'allow', 'known')),
    ('py', 'backend/phiuto/namesafe.py', 'has_contact', ('text',)),
    ('py', 'backend/phiuto/namesafe.py', 'fold', ('word',)),
    ('py', 'backend/phiuto/namesafe.py', 'clean', ('text',)),
    ('py', 'backend/phiuto/namesafe.py', 'firm_set', ()),
    ('py', 'backend/phiuto/namesafe.py', 'vouchable', ()),
    ('py', 'backend/phiuto/namesafe.py', 'allow_set', ()),
    ('py', 'backend/phiuto/namesafe.py', 'LEGAL_FORMS'),
    ('py', 'backend/phiuto/contact.py', 'phone', ('text',)),
    ('py', 'backend/phiuto/contact.py', 'has_contact', ('text',)),
    ('py', 'backend/phiuto/redact.py', 'mask_personnummer', ('text',)),
    ('py', 'backend/phiuto/gateway.py', 'check_url_shape', ('url',)),
    ('py', 'backend/phiuto/gateway.py', 'GatewayRefused'),
    ('py', 'backend/phiuto/auth.py', 'rate_limit', ('scope', 'hosting')),
    ('py', 'backend/phiuto/auth.py', '_CONFIGURED_LIMITS'),
    ('text', 'backend/phiuto/auth.py', '"run_start.ip": "runs_per_ip_hour", "run_start_daily.ip": "runs_per_ip_day"', 1),
    ('py', 'backend/phiuto/hosting.py', 'Hosting'),
    ('text', 'backend/phiuto/hosting.py', '    payload_retention_days: int = 2', 1),
    ('text', 'backend/phiuto/hosting.py', '    anon_retention_days: int = 30', 1),
    ('text', 'backend/phiuto/hosting.py', '    runs_per_ip_hour: int = 5', 1),
    ('text', 'backend/phiuto/hosting.py', '    runs_per_ip_day: int = 20', 1),
    ('py', 'backend/phiuto/config.py', 'PRICES_USD'),
    ('py', 'backend/phiuto/config.py', 'USD_PER_WEB_SEARCH_CALL'),
    ('py', 'backend/phiuto/config.py', 'USD_TO_EUR'),
    ('py', 'backend/phiuto/publicview.py', 'STRICT'),
    ('py', 'backend/phiuto/publicview.py', 'EURO'),
    ('py', 'backend/phiuto/publicview.py', 'PUBLIC_VOCAB'),
    ('py', 'backend/phiuto/api/bodies.py', 'PUBLIC_SIGNAL_TYPES'),
    ('py', 'backend/tests/test_public_mode.py', 'public_config'),
    ('text', 'backend/phiuto/control.py', 'import', None),
    ('text', 'backend/phiuto/tenancy.py', 'import', None),
    ('text', 'backend/phiuto/publicplane.py', 'import', None),
    ('text', 'backend/phiuto/hosting.py', 'import', None),
    ('py', 'backend/tests/conftest.py', '_metadata_unreachable'),
    ('py', 'backend/tests/conftest.py', '_health_answers_are_not_repeated_in_tests'),
    ('py', 'backend/tests/conftest.py', '_provider_health_is_per_test'),
    ('py', 'backend/tests/conftest.py', '_full_spine'),
    ('py', 'backend/tests/conftest.py', 'pytest_configure'),
    ('text', 'frontend/src/app/scout/ui.tsx', 'export const VISUALLY_HIDDEN: CSSProperties', 1),
    ('text', 'frontend/src/app/scout/ui.tsx', 'export function buttonClass(', 1),
    ('text', 'frontend/src/app/scout/ui.tsx', 'export function safeHttpUrl(', 1),
    ('text', 'frontend/src/app/scout/ui.tsx', 'export function ExternalLink(', 1),
    ('text', 'frontend/src/app/scout/ui.tsx', 'export function useInterval(', 1),
    ('text', 'frontend/src/app/scout/ui.tsx', 'export function formatDuration(', 1),
    ('text', 'frontend/src/app/scout/types.ts', 'export const LANES: readonly Lane[] = [', 1),
    ('text', 'frontend/src/app/scout/types.ts', 'export function isScoutId(', 1),
    ('text', 'frontend/src/app/scout/types.ts', 'export const SCOUT_PATH = "/scout";', 1),
    ('text', 'frontend/src/components/Proof.tsx', 'export function Mark(', 1),
    ('text', 'frontend/src/components/Proof.tsx', 'export function Tick(', 1),
    ('text', 'frontend/src/app/scout/live.ts', 'export const SCOUT_OPEN = SCOUT_LIVE && PRIVACY_URL !== "";', 1),
    ('text', 'frontend/src/app/scout/live.ts', 'export const ENGINE_URL = ', 1),
    ('text', 'frontend/src/app/scout/live.ts', ' *                                     positive whole number; anything else means the default, 30.', 1),
    ('text', 'frontend/src/app/scout/engineClient.ts', ' * frontend/ calls a backend" to exactly this). The address comes from `live.ts`.', 1),
    ('text', 'frontend/src/app/scout/engineClient.ts', 'function failure(status: number, code: string, message = "", retryAfter?: number): EngineError {', 1),
    ('text', 'frontend/src/app/scout/engineClient.ts', 'function isRecord(value: unknown): value is Record<string, unknown> {', 1),
    ('text', 'frontend/src/app/scout/engineClient.ts', 'async function call<T>(path: string, init: RequestInit, parse: (body: unknown) => T | null): Promise<EngineResult<T>> {', 1),
    ('text', 'frontend/src/app/scout/engineClient.ts', 'function writeInit(method: "POST" | "DELETE", body?: unknown, headers: Record<string, string> = {}): RequestInit {', 1),
    ('regex', 'frontend/src/app/scout/engineClient.ts', '^export (async )?function probeCapacity\\b', 1),
    ('regex', 'frontend/src/app/scout/engineClient.ts', '^export (async )?function readBrief\\b', 1),
    ('regex', 'frontend/src/app/scout/engineClient.ts', '^export (async )?function startRun\\b', 1),
    ('regex', 'frontend/src/app/scout/engineClient.ts', '^export (async )?function getRun\\b', 1),
    ('regex', 'frontend/src/app/scout/engineClient.ts', '^export (async )?function getSources\\b', 1),
    ('regex', 'frontend/src/app/scout/engineClient.ts', '^export (async )?function exportUrl\\b', 1),
    ('regex', 'frontend/src/app/scout/engineClient.ts', '^export (async )?function deleteRun\\b', 1),
    ('regex', 'frontend/src/app/scout/engineClient.ts', '^export (async )?function openEvents\\b', 1),
    ('regex', 'frontend/src/app/scout/engineClient.ts', '^export (async )?function parseRetryAfter\\b', 1),
    ('regex', 'frontend/src/app/scout/engineClient.ts', '^export (async )?function parseLedgerEvent\\b', 1),
    ('regex', 'frontend/src/app/scout/engineClient.ts', '^export (async )?function cleanWire\\b', 1),
    ('regex', 'frontend/src/app/scout/engineClient.ts', '^export (async )?function forgetDeleteToken\\b', 1),
    ('regex', 'frontend/src/app/scout/engineClient.ts', '^export (async )?function hasDeleteToken\\b', 1),
    ('regex', 'frontend/src/app/scout/engineClient.ts', '^export (async )?function startedInThisTab\\b', 1),
    ('text', 'tools/checks/README.md', '  `build-output-hosts.txt` defeats the shipped-bundle check with a green CI.', 1),
    ('text', 'tools/checks/README.md', 'node tools/checks/check-guard-manifest.mjs\n\x60\x60\x60', 1),
    ('text', 'tools/checks/README.md', 'Repo root, both — from anywhere else each one fails loudly rather than passing on an empty scan.', 1),
    ('text', 'tools/checks/README.md', 'Each finding prints as `file:line  ->  target  (kind)`; exit 1 on any, 0 clean.', 1),
    ('text', 'docs/adr/README.md', '| Accepted — extends 0010 | 2026-10-04 |', 1),
    ('text', 'docs/adr/README.md', '**Next free number: 0020**', 1),
    ('text', 'docs/adr/0003-no-test-suite-the-build-is-the-gate.md', '**Date:** 2026-09-10 (documents a decision pre-dating this ADR; the mitigations are dated below)', 1),
    ('text', 'docs/superpowers/specs/2026-10-06-phiuto-superagent-design.md', '> # ADR-0021', 1),
    ('text', 'docs/superpowers/specs/2026-10-06-phiuto-superagent-design.md', '**Status:** Proposed 2026-10-06 for founder approval.', 1),
    ('text', 'docs/superpowers/specs/2026-10-06-phiuto-superagent-design.md', '**Decided:** pending founder approval (date set on acceptance).', 1),
    ('text', 'identity/01-identity.md', '- **Not a general-purpose agent.** Phiuto does one job: find, qualify and keep track of the people a seller should be talking to.', 1),
    ('text', 'identity/01-identity.md', '**v2.2 — 2026-09-09.**', 1),
    ('text', 'identity/01-identity.md', 'Locked as the v2 baseline.**', 1),
    ('text', 'identity/00-README.md', '**Version: 2.6 — pivot', 1),
    ('text', 'identity/00-README.md', 'reachability class (2.6), 2026-09-12. The v2 core set is the baseline.**', 1),
    ('text', 'identity/00-README.md', 'capability vocabularies; changelog added to `10`. |', 1),
    ('text', '.claude/CLAUDE.md', '**The site has no test suite — a green production build IS its gate**; `backend/` does have one.', 1),
    ('text', 'AGENTS.md', 'There is no test suite — a green production build IS the gate.', 1),
    ('text', 'docs/legal/privacy-notice.DRAFT.md', '- We set **no cookie** and use **no local or session storage**; there is no analytics and no third-party script on these pages.', 1),
    ('text', 'backend/phiuto/keycheck.py', "Hosted Phiuto runs on the **client's own key**", 1),
    ('text', 'backend/deploy/docker-compose.yml', 'the bring-your-own-key product, dormant', 1),
    ('text', 'backend/phiuto/ui/start.js', 'Checking — one tiny call on your key…', 1),
    ('text', 'backend/phiuto/ui/start.js', '/api/key/check', 3),
    ('text', 'AGENTS.md', "on the client's own OpenAI key", 1),
    ('text', 'docs/security/internal/SECURITY-IMPROVEMENT-WORKPACKAGES.md', 'ADR-0020 (or the next free number)', 1),
]


def repo_root() -> Path:
    out = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True)
    return Path(out.stdout.strip())


def top_level(tree: ast.Module) -> dict[str, ast.AST]:
    names: dict[str, ast.AST] = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names[node.name] = node
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    names[target.id] = node
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names[node.target.id] = node
    return names


def check_py(root: Path, rel: str, name: str, params: tuple[str, ...] | None) -> str:
    path = root / rel
    if not path.is_file():
        return f"MISSING   {rel} (no such file)"
    found = top_level(ast.parse(path.read_text(encoding="utf-8")))
    node = found.get(name)
    if node is None:
        return f"MISSING   {rel}::{name}"
    if params is not None and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        have = tuple(a.arg for a in node.args.posonlyargs + node.args.args)
        if have[: len(params)] != params:
            return f"SIGNATURE {rel}::{name} has {have}, the plan expects it to start with {params}"
    return f"ok        {rel}::{name}"


def check_text(root: Path, rel: str, needle: str, count: int) -> str:
    path = root / rel
    if not path.is_file():
        return f"MISSING   {rel} (no such file)"
    got = path.read_text(encoding="utf-8").count(needle)
    short = needle if len(needle) <= 60 else needle[:57] + "..."
    return f"ok        {rel} has {short!r} x{got}" if got == count else f"COUNT     {rel}: {short!r} occurs {got} times, the plan expects {count}"


def main() -> int:
    root = repo_root()
    bad = 0
    for check in CHECKS:
        kind = check[0]
        if kind == "py":
            line = check_py(root, check[1], check[2], check[3] if len(check) > 3 else None)
        elif kind == "text":
            line = check_text(root, check[1], check[2], check[3])
        else:
            line = f"MISSING   unknown check kind {kind!r}"
        bad += not line.startswith("ok")
        print(line)
    print(f"{len(CHECKS) - bad} ok, {bad} not ok")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
```
