# Ask Phiuto, W0: Decisions and Documents Implementation Plan

> **For agentic workers:** REQUIRED: read the [execution protocol](2026-10-06-phiuto-superagent-execution-protocol.md) and the [engineering standards](2026-10-06-phiuto-superagent-engineering-standards.md) first, then use superpowers:subagent-driven-development as the protocol adapts it. Steps use checkbox (`- [ ]`) syntax. There are NO commit steps: the repo forbids unprompted `git add`, commit, push and branches, so every task ends with a Checkpoint. That overrides the planning skill's commit steps.

**Goal:** File the decisions and documents Ask Phiuto needs before anything user-facing merges: ADR 0021, the ADR-0003 update block, the identity charter line and changelog, and the proposals and messages for the owners of the legal, privacy and harness documents.

**Architecture:** Documentation and messages only; no source file is touched. Three tasks edit committed documents after a founder gate (G1 for ADR 0021 and the ADR-0003 block, G2 for the identity files); one task proposes an edit the founder may later ask for (gate G4); one task proposes wording; two tasks only send messages or raise items. The four tasks that send or raise something (W0-F, W0-D, W0-E, W0-G) are **controller tasks**: an implementer never messages anyone. None of it blocks W1 (everything in W1 is dark); it blocks merging anything a visitor can see.

**Tech Stack:** Markdown, `sed` and `grep` for verification, the `Edit` tool for every change. No new dependency.

**Spec:** `docs/superpowers/specs/2026-10-06-phiuto-superagent-design.md` (sections 6, 8, 10 and 12). The recommended defaults F0 to F19 were approved on 2026-10-06; that approval does NOT cover the gates below.

## Global Constraints

The index's Global Constraints apply to every task here (see the [implementation index](2026-10-06-phiuto-superagent-implementation-index.md)). The ones that bite in this plan: git is read-only (`status`, `diff`, `log`, `show`, `ls-files`, `check-ignore`, `rev-parse`, `grep`; nothing else), and no step of this plan deletes or moves a file; no task edits a path of `.claude/hard-stop-paths.json` (if a pre-write hook refuses an edit, stop and report BLOCKED; never create a `.claude/.*-approved` flag, never get around the hook, and never restate that list); documents the founder or another session owns are **proposed, never edited** (the exceptions are the edits the gates below release); every edit is an exact-string `Edit` whose anchor was counted first (expect exactly one match, otherwise stop and report); no secret or key-shaped string in any message; the dispatch preamble of the execution protocol sets the environment of every command, so none below carries a prefix.

**Who does what.** The founder grants gates in writing in the conversation; the controller relays the founder's exact words into the dispatch of the task the gate releases. An implementer edits files only in W0-A, W0-B and W0-C and only with the gate's words in its brief. The controller sends messages. If `ListAgents` or `SendMessage` is not available to the controller, it puts the message text in the checkpoint report for the founder to relay and writes `relay-pending` in the ledger.

**Gates.** G1: the founder accepts ADR 0021 in writing (as drafted in master section 12, or with their edits); it releases W0-A and W0-B. G2: the founder instructs in writing that the identity files may be edited by an agent (accepting the ADR alone is not G2); it releases W0-C. G3: the privacy notice is the founder's and the security session's; no agent edits it. G4: the founder asks in writing for the `.claude/CLAUDE.md` edit; it releases the one edit of W0-E. W0-F and W0-G need no gate. **The date `D`** used below is the date of the founder's acceptance message (YYYY-MM-DD); the controller states it in every dispatch of W0-A, W0-B and W0-C, so the three tasks carry one date.

## Review Focus

1. **Another session adds the 0020 or 0021 ADR row, or a 2.7 identity row, first.** Expect each task to read the current state before it edits, and to use the next free number instead of overwriting. Pinned by Task 2 Step 2 and Task 4 Step 1.
2. **The founder edits the ADR draft before accepting it.** Expect the founder's text to win over the master section 12 draft. Pinned by Task 2 Step 5 (apply their edits after the extraction).
3. **An anchor has moved by a line or a word** because a peer edited the same document. Expect a count other than 1 to stop the task, not a guess. Pinned by the `grep -cF` check at the start of Tasks 2, 3 and 4.
4. **The privacy notice sentence that says "no local or session storage" is already untrue today**, whatever chat does, and so is a replacement that counts only two storage entries (the home and product pages also write one, `phiuto-intro`). Expect the founder and the security session to be told, with a replacement that lists all three, after the grep of Task 5 Step 1 was re-run, and nothing edited. Pinned by Task 5.
5. **A message to a peer reveals more than it should** (a path list of protected files, a secret, an internal number). Expect only the text written in Task 1 and Task 6 to be sent. Pinned by those tasks' exact message text.

## File map

| File or message | Task | Change | Gate |
|---|---|---|---|
| (messages to the onboarding and security sessions) | 1 (W0-F) | Reserve ADR number 0021; ask the ADR-0020 author to add the rows | none; do first |
| (message to the design session) | 1 (W0-F) | The class and token wish list; W1 adds no CSS | none |
| `docs/adr/0021-ask-phiuto-a-scoped-assistant-inside-the-live-scout.md` | 2 (W0-A) | Create from master section 12 | G1 |
| `docs/adr/README.md` | 2 (W0-A) | Add the 0020 (if missing) and 0021 rows; next free number 0022 | G1 |
| `docs/adr/0003-no-test-suite-the-build-is-the-gate.md` | 3 (W0-B) | One dated update block | G1 |
| `identity/01-identity.md`, `identity/00-README.md` | 4 (W0-C) | Charter line, version bump, changelog row | G2 |
| `docs/legal/privacy-notice.DRAFT.md` | 5 (W0-D) | Proposal only; nothing edited | G3 (the notice is theirs) |
| `.claude/CLAUDE.md` | 6 (W0-E) | Proposal only; one edit only if the founder asks | G4 |
| (list to the owners) | 7 (W0-G) | Documentation drift, raised once; nothing edited | none |

**Order:** Task 1 first (it costs nothing and prevents an ADR-number collision). Tasks 2 and 3 only after G1, Task 4 only after G2. Tasks 5 to 7 are proposals and raises and can run any time. The task labels W0-A to W0-G are kept in the titles because the other plans cite them.

### Task 1: W0-F reserve the number and warn the owners (do this first; a controller task)

**Interfaces:** Consumes: documents only (the master section 12 draft, `docs/adr/README.md` as read). Produces: messages and ledger lines; no file.

- [ ] **Step 1: Find the sessions.** The controller checks which tools it has: `ListAgents` and `SendMessage`. If `ListAgents` exists, run it; otherwise read `.claude/agent-sessions/*.json` with `jq -r '[.session_id,.last_active]|@tsv' .claude/agent-sessions/*.json`. A session file's `task_summary` is the first 120 characters of that session's first prompt and never changes, so it identifies nothing; use the files a session has claimed (`.files_claimed`) instead: `frontend/src/app/scout/**` and `docs/adr/**` mean the onboarding and navigation session, `backend/phiuto/{hosting,tenancy,llm}.py` the security session, `globals.css` and `lib/tokens.ts` the design session. A session with no file is not proof it is not running (its file is deleted after 30 idle minutes): then the founder relays. Session labels change on restart (`phiuto-83`, `phiuto-df`, `1f41149e` have been used in this tree).
- [ ] **Step 2: Send this to both** (it reserves a number and changes no file): `phiuto superagent session: ADR number 0021 is reserved for "Ask Phiuto, a scoped assistant inside the live scout" (draft in docs/superpowers/specs/2026-10-06-phiuto-superagent-design.md section 12, status Proposed; nothing is filed). docs/adr/README.md has no 0020 row and still says "Next free number: 0020". Could the ADR-0020 author add the 0020 row, add the 0021 row (| [0021](0021-ask-phiuto-a-scoped-assistant-inside-the-live-scout.md) | Ask Phiuto, a scoped assistant inside the live scout | Proposed | 2026-10-06 |) and set the next free number to 0022? SECURITY-IMPROVEMENT-WORKPACKAGES.md:782 says "ADR-0020 (or the next free number)": that now means 0022 or later.`
- [ ] **Step 3: Send the design session its list** (it owns `globals.css`, the tokens and `components/*`; W1 adds no CSS and no token, and FE0b's dock uses inline styles on existing variables and classes). Message: `phiuto superagent session: the in-app assistant "Ask Phiuto" is approved at its defaults (docs/superpowers/specs/2026-10-06-phiuto-superagent-design.md). W1 adds no CSS and no tokens: the dock uses inline styles on existing variables and classes (.btn, .chip, .input, the Mark classes) until you reach the scout in your Phase 3. Wish list for your CSS and tokens, when you have room: classes agent-launcher, agent-dock, agent-dock-head, agent-log, agent-msg-user, agent-msg-assistant, agent-steps, agent-step, agent-claim (with data-status), agent-sources, agent-source, agent-composer, agent-starters, agent-limit, agent-banner (frontend spec section 10); .chip at min-height 44px for every pointer type (today only pointer: coarse); a .btn variant for a full-width bar; --agent-dock-w and --agent-dock-h as documented tokens; a decision on the modal-weight --shadow-lg for the panel; a --nav-h that equals the real header height. The guide ring is called AgentRing because PrioritySpotlight exists. No reply needed now.`
- [ ] **Step 4: Note that W1 sends its own announcements.** FE0a Task 1 and FE0b Task 0 contain the messages for the `live.ts`, `engineClient.ts` and `app/scout/layout.tsx` edits; do not send those from here.
- [ ] **Step 5: Relay fallback and checkpoint.** If a message could not be sent (no tool, no live session), print its exact text in the checkpoint report for the founder to relay and write `relay-pending <recipient>` in the ledger; the task is then complete except for the relay. The ledger line for a sent message names the recipient and the time.

### Task 2: W0-A file ADR 0021 (gate G1)

**Interfaces:** Consumes: documents only (master section 12 draft, `docs/adr/README.md`). Produces: `docs/adr/0021-...md` and two README rows; other plans cite "ADR 0021".

**Gate G1:** the founder accepts ADR 0021, as drafted in master section 12 or with their edits, in writing in the conversation. Without it, do nothing in this task.

**Files:** Create `docs/adr/0021-ask-phiuto-a-scoped-assistant-inside-the-live-scout.md`; Modify `docs/adr/README.md`.

- [ ] **Step 1: Take the date and the link baseline.** `D` is the date of the founder's acceptance message, as the dispatch states it (YYYY-MM-DD); use it wherever `$D` appears in this task and in W0-B and W0-C, written out in full in every edit (a shell variable does not survive between commands). Then, from the repo root, `node tools/checks/check-doc-links.mjs --quiet > "${TMPDIR:-/tmp}/w0-dl-before.txt"; echo $?`. Expected: exit `1` (older documents and the superagent plans cite paths that do not exist yet; 363 lines on 2026-10-07).
- [ ] **Step 2: Read the index state.** Run `grep -nE "^\| \[?00(20|21)|Next free number" docs/adr/README.md`. The onboarding session may already have added the 0020 and 0021 rows after the message of W0-F, and its 0021 row may read `Proposed` (that is the row the W0-F message asks for). If the 0021 row exists with `Accepted` and the next free number reads 0022, skip Steps 3, 3b and 4. If the 0021 row exists with `Proposed`, skip Step 3 and do Step 3b.
- [ ] **Step 3: Add the missing rows.** With the `Edit` tool, in `docs/adr/README.md` replace `| Accepted — extends 0010 | 2026-10-04 |` with the same text followed by a newline and the missing rows (this anchor is the end of the 0014 row, the last row of the table; run `grep -cF -- "| Accepted — extends 0010 | 2026-10-04 |" docs/adr/README.md` first and expect `1`):

```
| [0020](0020-public-route-table-and-call-to-action-pair.md) | The public route table, and the scout as the primary call to action | Accepted for implementation | 2026-10-05 |
| [0021](0021-ask-phiuto-a-scoped-assistant-inside-the-live-scout.md) | Ask Phiuto, a scoped assistant inside the live scout | Accepted | $D |
```

  Expand `$D` before pasting. If the 0020 row already exists, add only the 0021 row.
- [ ] **Step 3b: Settle a `Proposed` row.** Only if Step 2 found the 0021 row with `Proposed`: with the `Edit` tool replace that row's `| Proposed | 2026-10-06 |` (copy the row's own status and date cells exactly, and run `grep -cF` on the text first, expecting `1`) with `| Accepted | $D |`. The README must say Accepted beside an ADR that says Accepted.
- [ ] **Step 4: Set the next free number.** With the `Edit` tool replace `**Next free number: 0020**` with `**Next free number: 0022**` (skip this step if the line already reads 0022).
- [ ] **Step 5: Create the ADR file from the master's draft.** From the repo root (the command refuses to overwrite and was checked to give 46 lines with no leftover `>`):

```bash
test ! -e docs/adr/0021-ask-phiuto-a-scoped-assistant-inside-the-live-scout.md && sed -n '/^> # ADR-0021/,/^---$/p' docs/superpowers/specs/2026-10-06-phiuto-superagent-design.md | sed -e '/^---$/d' -e 's/^> \{0,1\}//' > docs/adr/0021-ask-phiuto-a-scoped-assistant-inside-the-live-scout.md && wc -l docs/adr/0021-ask-phiuto-a-scoped-assistant-inside-the-live-scout.md
```

  Expected: `46`. If the founder edited the draft, apply their edits to the new file after this step.
- [ ] **Step 6: Record the acceptance.** With the `Edit` tool in the new file replace `**Status:** Proposed 2026-10-06 for founder approval.` with `**Status:** Accepted $D.` and replace `**Decided:** pending founder approval (date set on acceptance).` with `**Decided:** $D`.
- [ ] **Step 7: Verify.** Run `head -8 docs/adr/0021-ask-phiuto-a-scoped-assistant-inside-the-live-scout.md | cut -c1-160` (the status line says Accepted and the decided line carries the date), `grep -c "Proposed" docs/adr/0021-ask-phiuto-a-scoped-assistant-inside-the-live-scout.md` (expect `0`), and the link check as a before and after comparison: `node tools/checks/check-doc-links.mjs --quiet > "${TMPDIR:-/tmp}/w0-dl-after.txt"; diff "${TMPDIR:-/tmp}/w0-dl-before.txt" "${TMPDIR:-/tmp}/w0-dl-after.txt" | grep -c '^>'`. Expected: `0` (no new miss; the only lines that change are the misses for `docs/adr/0021-...md` that now resolve, shown with `<`). Any `>` line is a new miss: fix its path or report it.
- [ ] **Step 8: Checkpoint.** Report the two changed files to the founder. Do not stage or commit.

### Task 3: W0-B ADR-0003 update block (gate G1)

**Interfaces:** Consumes: documents only (ADR-0003). Produces: one dated update block naming the checks outside `frontend/`.

**Files:** Modify `docs/adr/0003-no-test-suite-the-build-is-the-gate.md`.

- [ ] **Step 1: Confirm G1 and the anchor.** Run `grep -cF -- "**Date:** 2026-09-10 (documents a decision pre-dating this ADR; the mitigations are dated below)" docs/adr/0003-no-test-suite-the-build-is-the-gate.md`; expect `1`.
- [ ] **Step 2: Insert the dated block under the date line.** With the `Edit` tool replace that date line with itself followed by a blank line and (expand `$D`; the README's convention puts a dated update block immediately under the date line and never rewrites the record):

```
> **Update $D:** ADR-0021 allows checks and tests for the Ask Phiuto assistant that sit outside `frontend/`: `tools/checks/agent/*.test.ts` under Node's built-in `node --test`, and `backend/tests/test_agent_browser.py` under the Playwright already in `backend/uv.lock`. They add no npm dependency and no `test` script key, and they are not run in CI until the founder approves that one step. The site still has no test suite, and the green production build is still its gate.
```

- [ ] **Step 3: Checkpoint.** `sed -n 1,8p docs/adr/0003-no-test-suite-the-build-is-the-gate.md | cut -c1-140` shows the block under the date line. Report; do not stage.

### Task 4: W0-C the charter line and the identity changelog (gate G2)

**Interfaces:** Consumes: documents only (the two identity files). Produces: charter line, version bumps (01 to v2.3, set to 2.7) and one changelog row.

**Gate G2:** the founder instructs in writing that an agent may edit the identity files; the founder's acceptance of ADR 0021 (G1) is NOT G2 (master gate L1 says nobody in this set edits identity files unless the founder or the owner does, with the approval, so the instruction must say so). Without G2 do nothing in this task, and the controller asks the founder one question: "May an agent make the identity edit of W0-C, or will you or the owner make it from the text below?" If the founder prefers to make the edit, the task is a proposal and ends with the text of Steps 2 to 5 sent to the founder. The identity files are a locked baseline, and the change needs a changelog row and version bumps (ADR 0021, decision 1; the README rule is that a change to files 00 to 05 or 07 is recorded in the changelog).

**Files:** Modify `identity/01-identity.md`, `identity/00-README.md`.

- [ ] **Step 1: Check for a race.** Run `grep -n "2\.7" identity/00-README.md identity/01-identity.md`. If a peer already added a 2.7 row, use the next free number everywhere below and in the ADR text.
- [ ] **Step 2: Amend the charter line.** With the `Edit` tool in `identity/01-identity.md` replace `- **Not a general-purpose agent.** Phiuto does one job: find, qualify and keep track of the people a seller should be talking to.` with the same text followed by ` Ask Phiuto, the assistant inside the scout, is part of that job: it answers questions about the seller's leads, about selling and markets, and about this platform, and takes in-page steps the visitor could take by hand. It does nothing else.`
- [ ] **Step 3: Bump the identity header.** In `identity/01-identity.md` replace `**v2.2 — 2026-09-09.**` with `**v2.3 — $D.**` and replace `Locked as the v2 baseline.**` with `v2.3: Ask Phiuto, the in-scout assistant, named in "what we are not" (ADR-0021). Locked as the v2 baseline.**`.
- [ ] **Step 4: Bump the set's version line.** In `identity/00-README.md` replace `**Version: 2.6 — pivot` with `**Version: 2.7 — pivot` and replace `reachability class (2.6), 2026-09-12. The v2 core set is the baseline.**` with `reachability class (2.6), 2026-09-12; Ask Phiuto, one job with answers and in-page steps (2.7), $D. The v2 core set is the baseline.**`.
- [ ] **Step 5: Add the changelog row.** The table's last row is the last line of the file (74 lines). Run `grep -cF -- 'capability vocabularies; changelog added to `10`. |' identity/00-README.md`; expect `1`. With the `Edit` tool replace that text with itself followed by a newline and:

```
| $D | **2.7** | **Ask Phiuto: one job, now with answers and in-page steps.** *Evidence:* none of the evidence kinds that `08` names for a change to `00`–`05` or `07`; this is a product decision, the founder's request of 2026-10-05, recorded in ADR-0021. `01` line 63 is amended: the assistant inside the scout is part of the one job and does nothing else; it contacts nobody, looks at companies and roles only, and takes only in-page steps the visitor could take by hand. `08` is read, not edited: Ask Phiuto serves the canonical goal type, so the one-rule-for-scope line stands. |
```

- [ ] **Step 6: Checkpoint.** `git diff --stat -- identity` shows two files and a handful of lines. Report; do not stage. `PRODUCT.md` needs no edit: ADR 0021 states the reading of its line 65 (the visitor's own message is the human decision) and the founder's acceptance of the ADR is the approval; if the founder wants that sentence changed, the founder writes it.

### Task 5: W0-D the privacy notice storage line (gate G3, a proposal only; a controller task)

**Interfaces:** Consumes: documents only (the privacy draft, the grep of Step 1). Produces: a message; no file.

**Gate G3:** `docs/legal/privacy-notice.DRAFT.md` and the other legal drafts belong to the founder and the security session ("Document edits listed here are not ours to make alone", master section 6). This task proposes; it edits nothing.

- [ ] **Step 1: Quote the sentence that is already untrue.** Section C.1 of `docs/legal/privacy-notice.DRAFT.md` ends with: `- We set **no cookie** and use **no local or session storage**; there is no analytics and no third-party script on these pages.` It is untrue whatever chat does: the browser keeps the delete key of a scout in `localStorage` (`engineClient.ts`), the tags a visitor puts on leads in `sessionStorage` (`workflow/useSessionDisposition.ts`), and, on `/` and `/product`, a flag that the opening animation has played in `sessionStorage` under `phiuto-intro` (`lib/intro.ts`, inlined into `app/layout.tsx`). This task is the controller's. Before sending anything, re-run `grep -rnE "localStorage|sessionStorage|document\.cookie|indexedDB" frontend/src --include='*.ts' --include='*.tsx'` and expect exactly those three files plus the unlisted preview `app/internal/lead-engine-demo` (`watchlistStore.ts`, `webhookDispatcher.ts`: `localStorage`; the preview is publicly reachable at its URL, so tell the legal reviewer). Any other hit changes the sentence below.
- [ ] **Step 2: Send the founder and the security session this proposed replacement**, marked "wording is the legal reviewer's": `- We set **no cookie**. Your browser keeps three things for this site and nothing else: the code that lets you delete your scout, in this browser's local storage (so that only the browser that started a scout can delete it); if you tag leads, those tags in this tab's session storage until you close the tab; and, when the opening animation plays on the home or product page, a flag in this tab's session storage so that it does not play twice. There is no analytics and no third-party script on these pages.` Add, for the chat section (C.8 in the knowledge part): what is typed goes to the language model service that answers; the conversation lives only in the open page and is gone on reload; the server keeps a short per-turn buffer, stated in minutes from `TURN_TTL_S`; do not type names.
- [ ] **Step 3: Checkpoint.** The controller reports that the message was sent, or prints its exact text for the founder to relay and ledgers `relay-pending`. Do not edit the draft.

### Task 6: W0-E the verify line in `.claude/CLAUDE.md` (gate G4 for the one edit; a proposal and a controller task)

**Interfaces:** Consumes: documents only. Produces: a message; one edit of `.claude/CLAUDE.md` only after G4.

- [ ] **Step 1: Propose, do not edit.** The line `**The site has no test suite — a green production build IS its gate**; \`backend/\` does have one.` (line 55 today) would gain: ` Checks and tests for Ask Phiuto sit outside \`frontend/\` (\`tools/checks/agent/*.test.ts\` under \`node --test\`; \`backend/tests/test_agent_browser.py\`); the update block of ADR-0003 says why.` `AGENTS.md` section 4 says the same thing ("There is no test suite — a green production build IS the gate."): propose the same sentence to its owners. The controller sends the proposal to the founder (or prints it for the founder to relay). This task edits nothing. Only if the founder asks in writing for the edit (gate G4), the controller dispatches one exact-string `Edit` of that line with the founder's words in the brief; if the pre-write hook refuses, stop and report BLOCKED.

### Task 7: W0-G documentation drift to raise with the owners (do not edit; a controller task)

Master section 8 lists these as not ours to decide alone. The controller raises each once, with its owner (or prints the list for the founder to relay, ledger `relay-pending`), and moves on. Each item is named by a text anchor, never by a line number: peers edit these files and the lines move.

**Interfaces:** Consumes: documents only. Produces: a raised list; no file.

- `AGENTS.md` section 7 ("The backend": the sentence that says `PHIUTO_MODE=hosted` serves external clients "on the client's own OpenAI" key; the sentence wraps a line, so `grep -n "on the client's own OpenAI" AGENTS.md` is the anchor) still describes hosted mode as the client's own key (owner: the founder and the onboarding session's ADR-0020 sweep).
- The dangling "ADR-0013" citations for modes in `backend/phiuto/hosting.py`, `backend/phiuto/server.py` and `frontend/src/app/scout/engineClient.ts` (ADR 0013 is the people-data ADR; owner: the security session, a one-word fix in files it holds).
- The stale BYOK statements: in `backend/phiuto/keycheck.py` the module docstring "Hosted Phiuto runs on the **client's own key**"; in `backend/deploy/docker-compose.yml` the comments around `PHIUTO_MODE` (the line that calls hosted "the bring-your-own-key product, dormant" and the one that cites `docs/adr/0013` for the operator's key); in `backend/phiuto/ui/start.js` the key panel ("Checking — one tiny call on your key…" and the `/api/key/check` call, the retired UI). Find each with `grep -n` on that text before raising it.
- The "two pages" text swept by ADR-0020 rides that session's pass, not a second one.

## Exit gate checklist

- Messages: every message of Tasks 1, 5, 6 and 7 is sent or ledgered `relay-pending` with its exact text in the report.
- If G1 was granted: `test -f docs/adr/0021-ask-phiuto-a-scoped-assistant-inside-the-live-scout.md` succeeds; `grep -c "Proposed" ` on that file prints `0`; the README has a 0021 row reading `Accepted` and `**Next free number: 0022**`; the ADR-0003 block sits under the date line; the doc-link before/after `diff ... | grep -c '^>'` prints `0`.
- If G2 was granted: `git diff --stat -- identity` shows exactly two files; `grep -c "2\.7" identity/00-README.md` is at least 2.
- `git status --short` shows no change outside the files named in this plan's file map; nothing is staged or committed.
- Gates still open are listed at the top of the report.
