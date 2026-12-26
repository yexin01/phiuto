# docs/legal — drafts for a professional to review

> **DRAFT — NOT LEGAL ADVICE — not reviewed by a qualified professional. identity/08 (E6) requires that review before the first run for any external client.**

**Draft set:** terms and sign-up text `2026-12-25-draft` (equal to `TERMS_VERSION` in
`backend/phiuto/hosting.py`) · E6 `E6-0.7-draft` · privacy notice `0.7-draft` · **Written:**
2026-09-21, corrected twice the same day after internal accuracy checks against the code;
**re-checked on 2026-09-22** against the finished code and its adversarial-review amendments (spec
§15), with every dated "not yet built" note replaced by what the code does, and corrected again
that day after a verification pass found statements wider than the code (E6 0.5, notice 0.5);
**corrected again on 2026-09-23** after a documentation-against-code audit (E6 0.7, notice 0.6; two
notes outside the disclosure blocks; processor terms §5.3 — see the change log) ·
**Reviewed by:** nobody yet.

These files were written by an AI coding agent during the hosted bring-your-own-key build
(`docs/superpowers/specs/2026-09-21-hosted-byok-product-design.md`, referred to below as "the
spec"). Nobody who wrote them is a lawyer. They reach no legal conclusion that anyone may rely on.

Their value is narrower and concrete: they say, precisely, **what the product does with data** —
what it collects, from where, where it is stored, who else receives it, how long it is kept, how it
is erased, and what is *not* built — so that a qualified professional has something specific to read,
correct and sign off, instead of a blank page.

## What is here

| File | What it is | Status |
|---|---|---|
| [`E6-legitimate-interest-assessment.DRAFT.md`](E6-legitimate-interest-assessment.DRAFT.md) | The written legitimate-interest assessment `identity/08` calls E6, for the **controller flow**: public professional information about people who appear in results. Purpose, necessity and balancing tests; a per-field table for both flows (§3.1 controller, §3.2 processor); the open questions, numbered (31). | Draft. Not read by a professional. |
| [`processor-terms.DRAFT.md`](processor-terms.DRAFT.md) | Processor terms for the **processor flow**: what a client uploads (documents; customer, target and exclusion lists). | Draft. Not read by a professional. Blanks to fill. |
| [`privacy-notice.DRAFT.md`](privacy-notice.DRAFT.md) | Privacy notice for (a) people who use the hosted app and (b) people who appear in results. | Draft. Not read by a professional. Blanks to fill. |
| [`byok-disclosure.md`](byok-disclosure.md) | **Product copy, not a legal draft:** the terms-acceptance text shown at sign-up (block 2), which the UI copies verbatim (`backend/phiuto/ui/auth.js`). Its block 1, about a client's own OpenAI key, is withdrawn and shown nowhere. | Block 2 rewritten 2026-12-25; its legal adequacy is unreviewed. |

`identity/03` constraint 8 and `identity/08` ("Personal data") allow **two flows, and only two**.
The E6 draft covers the first; the processor terms cover the second; the privacy notice speaks to
the people in both. `identity/13` goal G5 requires E6 to cover both flows, so the E6 draft also
summarises the processor flow and points at the processor terms.

## Why this exists now

`docs/adr/0009`'s review trigger is "the first run for a seller who is not us". At that moment,
it says, E6 "must exist first". The hosted build is that event. `identity/08` (E6) is explicit
about the order: *"if the assessment cannot justify the person-level fields in the canonical goal,
the fields change — before the first external run, not after."*

On 2026-09-22 the hosted product is built and tested against fixtures and mocked HTTP, and has
not been run for a real client or against the live internet (ADR-0011, "What this does not
settle"). Until the steps below are done, the app may be exercised with `PHIUTO_OFFLINE=1`
(synthetic fixtures, no real person), and by us, **locally** (`PHIUTO_MODE=local`), as `docs/adr/0009`
describes. ADR-0009 covers a local demo and nothing more: its review trigger includes "anything
where the output leaves this machine". **A hosted deployment that processes real people's data is
not covered by it**, whoever the seller is: it puts that data at a hosting provider that is still
a blank in these drafts, with no agreement in place, and it may send name-and-employer queries to
search engines (E6 question 16). Treat it as gated on the same steps. **The app may not be run for
an external client.** Nothing in code enforces these sentences; they are rules for people.

## Who must do what before the first external client

| # | What | Who | Done when |
|---|---|---|---|
| 1 | **E6 is read by someone who does this professionally**, corrected, and given a version id. `identity/12` §6.4(2) has `lawful_basis_ref` point at an assessment *version*, so the version id matters. The identity docs name no signer, only a professional reader; we recommend the document names the reviewer and the date. | Founder commissions; the reviewer reads | The E6 file carries a reviewer name, a date, a version without `-draft`, and every numbered question in its §16 has a recorded answer. If a field cannot be justified, the field changes in code first. |
| 2 | **The processor terms are finalised and signed or accepted.** `identity/08` says "a processor agreement signed at onboarding". The code records a click-through acceptance at sign-up — the version and time on the workspace, and an audit row — in one transaction with the account (`ControlPlane.sign_up`). Whether a click-through satisfies "signed" for these clients is a question for the reviewer. The terms now carry a draft acceptable-use clause (§7.6) the spec calls for; it needs the reviewer's words. | Founder + reviewer | The terms have no blanks, the reviewer has approved the acceptance mechanism, and `TERMS_VERSION` has been bumped to a non-draft value. **Release-blocking check:** `TERMS_VERSION` in `hosting.py` equals the version in the header of `processor-terms.DRAFT.md` and in `byok-disclosure.md` (processor terms, Annex B row 12). A test enforces it (`backend/tests/test_cli.py`, `test_the_terms_version_in_the_code_is_the_one_the_legal_drafts_name`), so a release with a red backend gate does not ship. |
| 3 | *Closed by design, 2026-12-25:* clients hand over no API key (`docs/superpowers/specs/2026-09-23-phiuto-key-zero-cost-client-design.md`), so no read of OpenAI's key-sharing terms is needed. Phiuto's own agreement with OpenAI is in the processor terms §5.2. | — | — |
| 4 | **A decision on geography beyond the Nordics.** `identity/08` locks the first market as Sweden with Nordic targets, and `identity/12` pins `jurisdiction="SE"`. The hosted app accepts any client website and any target geography (spec §12(i)). E6 as drafted describes the processing, not a jurisdiction-by-jurisdiction analysis. | Founder decides; reviewer says which jurisdictions E6 covers | Either the app restricts target geography to what E6 covers, or E6 is extended. Recorded in `docs/adr/0011`. |
| 5 | **Fill the blanks**: the operator's legal entity and address, the contact address for objections and erasure, the hosting provider and region, the supervisory authority, governing law, liability terms. They are marked `[TO FILL: …]` in each file. | Founder | `grep -n "TO FILL" docs/legal/*.DRAFT.md` returns nothing. |
| 6 | **Re-verify every factual claim in these drafts against the shipped code.** Done once, on 2026-09-22, against the finished code and its tests (E6 §17, processor terms Annex B, privacy notice Annex A). Other sessions were still editing some of those files that day, so it has to be done again against the release. | Engineering | Each row of each table is ticked against the release that will serve the first client. |
| 7 | **Staff the contact address.** The erasure route in the app needs a signed-in client; a person who appears in results has no account. Their only route is the contact address, and then the operator runs `admin erase`. `identity/12` sets a target of one working day. Nothing in the code or the spec sets one. | Founder | A named person reads that inbox, knows the command, and keeps the erasure log `backend/DEPLOY.md` prescribes. |
| 8 | **Decide backup retention and the re-erasure rule.** `admin backup` copies every workspace database (not PDF originals awaiting transcription; the command says so). A backup taken before an erasure still holds the erased person. No retention sweep reaches a backup either, so the 14- and 180-day periods do not apply to it (E6 §9). `backend/DEPLOY.md` describes restore and re-erasure, and suggests 14 daily copies as a start; it decides nothing, the application prunes nothing, and nobody has rehearsed a restore. | Engineering + founder | A backup retention period is chosen, written into the privacy notice (B.5) and the processor terms (§9.5), the operator's pruning job matches it, and one restore has been rehearsed with erasures re-applied. |
| 9 | **Publish the privacy notice and the processor terms** at public URLs. Put the notice's URL in `PHIUTO_CONTACT_URL`, which goes into the crawler's User-Agent, and in `PHIUTO_PRIVACY_URL`; put the terms' URL in `PHIUTO_TERMS_URL`. The last two make the words "privacy notice" and "processor terms" links on the sign-up screen (https only — hosted mode refuses to start with anything else). All three are optional: the service starts without them, the User-Agent then carries no contact at all, and the sign-up text names documents the client cannot open. Nothing enforces this step. | Founder | The URLs resolve, the User-Agent carries the notice's, and the sign-up screen links both. |
| 10 | **Take the four decisions ADR-0011 leaves open**, with the reviewer: how far one client's erasure reaches; whether sign-up may reveal that an address has an account; whether erasure must reach a workspace's saved default run options and the container logs; whether hosted mode defaults `PHIUTO_LINKEDIN_LOOKUP` off until E6 question 24 is answered. | Founder + reviewer | Each is recorded (E6 §16 questions 28–31 answered), and if the answer changes the code, the drafts change in the same change. |

### Engineering items these drafts raised (2026-09-21, status on 2026-09-22)

The drafts describe the code as it is, including where it falls short of what version 0.1 of them
claimed. Each item below is a gap between a sentence someone would want to be able to write and
what the code does. No code gap is fixed here: every code file named belongs to another track
(item h was a labelling gap and was closed inside `docs/legal`). Whoever closes one must change the
matching sentence in the drafts in the same change. On 2026-09-22 each item was re-checked
against the finished code; the "Status" column says what the code does now.

| # | Gap | Status on 2026-09-22 | Where | Draft text that depends on it |
|---|---|---|---|---|
| a | On the model path, a contact address is accepted if it is on the page and on the employer's domain. Nothing checks that it is *this* person's, and generic local parts (`info@`) are not filtered there, though they are on the two code paths. | **Open** — unchanged | `people._people_on_page` | E6 §3.1 row 1, question 11 |
| b | The deny-list is nine hosts. No other network is refused (`xing.com`, for one). | **Open** — unchanged | `gateway.DENY_HOSTS` | E6 §3, question 23; notice B.2 |
| c | A LinkedIn profile's **search result** is read, its link and up to 240 characters of displayed text are stored, and that alone marks a role as corroborated. Default on; hosted mode does not switch it off. | **Open, and a founder decision** (ADR-0011 records it). Which engines return such results is set in `backend/searxng/settings.yml` (E6 §13.2) | `research.profile_from_hits`, `signals.find_signals`, `config.linkedin_lookup`, `tenancy.run_settings` | E6 §3.1 row 16, questions 24 and 31; notice B.1, B.2 |
| d | Page HTML is cached, and page text is sent to OpenAI, unfiltered: whatever the page printed, phone numbers included. | **Open** — unchanged | `gateway.py` → `Store.put_payload`; `people.py`, `research.py`, `signals.py` | E6 §3, question 22; notice B.2 |
| e | Erasure reached only the lead's person, buying group, approach, gaps and three narrative lists. | **Mostly closed.** It now also strips the name from every string stored about that company (signals, quotes, rejected entries), the error text, the run's and the stored seller-model and playbook versions, and writes a workspace-level trace (E6 §10). **Still out of reach:** uploaded documents (on purpose), a run's options, goal, plan, extras and event messages (the `error` event included), strings about *other* companies in a result, the gap report, a workspace's saved default run options, container logs, backups. A suppression hash can now be removed — `admin unerase <hash>` / `ControlPlane.remove_erasure_hash`, operator only, index entry only, audited (item l). See item r for what suppression does not stop afterwards. | `Store.erase_person_report`, `_erase_from_run`, `_erase_from_versions`, `_tombstone` | E6 §10 limits 7–11; notice B.6 |
| f | The sweep emptied three columns of an old run and kept the brief and the error text; playbook versions were never swept. | **Mostly closed.** The sweep now empties every column but the history ones, deletes old seller-model and playbook versions, and keeps only the newest approved playbook (E6 §9). **Still:** no sweep reaches a backup, uploaded documents, saved defaults, outcome marks or audit rows. | `Store.sweep`; `admin backup` | E6 §9, question 9; notice B.5 |
| g | The audit table recorded one event, `user.signed_up`. | **Closed.** Nineteen distinct actions, identifiers and counts only (privacy notice A.1; processor terms Annex B row 11). See item l for what they reveal. | `server.py`, `control.py`, `__main__.py` | processor terms §10, Annex B row 11; notice A.1 |
| h | The texts had been relabelled `2026-09-21-draft.2` while `TERMS_VERSION` stayed `2026-09-21-draft`. | *Closed inside `docs/legal` on 2026-09-21*; the two are equal, and since 2026-09-22 a test keeps them so (`test_cli.py`). | `hosting.py` | next section; processor terms Annex B row 12 |
| i | A list uploaded as a PDF was kept whole until transcribed and then sent whole to OpenAI; the discard of originals was unverified. | **Closed.** A PDF is refused for every list kind and for lost deals; a kind can change only among the list kinds; the discard of originals and the 0600 mode are built and tested. A material PDF is still sent whole (processor terms §4.5). | `server._keep_upload`, `patch_document`; `documents.storable_text` | processor terms §4.3, §4.5, Annex B rows 3 and 13; E6 §12, question 27 |
| j | Nothing refused a recruiting-shaped goal, which `identity/12` §6.4(9) requires. | **Partly closed.** A phrase list on what the client types: the brief and the persona titles at run start and, since 2026-12-25, their edits at a review pause, a public scout's offer and personas, and a standing search before each run (E6 §1). Not checked: goals worded otherwise, the website and the documents. The processor terms carry a draft clause (§7.6). | `policy.recruiting_refusal`, `start_run`, `approve_run` | E6 §1, §15, question 25 |
| k | Sweden's advertising opt-out is honoured on the register tier only, and only as fresh as the last sync; the sync was an operator command. | **Partly closed.** The compose file's `register-sync` service refreshes the index every 7 days and reports unhealthy after 9; the web application still neither runs the sync nor refuses a stale index, and the other tiers do not consult the opt-out. | `registers_se.py`; `backend/deploy/register-sync.py`, `docker-compose.yml` | E6 §6, question 26; notice B.2 |
| l | **New.** Erasure attribution, contrary to `identity/12:349`. **Directly, since 2026-09-22:** the global index itself records who asked — `erasure_global(hash, created_at, workspace_id)`, empty `workspace_id` for the operator's own `admin erase`, `INSERT OR IGNORE` so the first asker is kept. **Indirectly, as before:** the requesting workspace's `erasure_index`, the `person.erased` audit row (which outlives the workspace) and the matching timestamps of that row and the global hash. | **Open as a departure, deliberate** — the column was added on purpose (`docs/adr/0011`): an entry blanks a person in every *other* workspace, so it may not be anonymous; the operator sees it with `admin erasures` and lifts it with `admin unerase`. The three indirect routes are what remains after a row is lifted. | `ControlPlane.add_erasure_hash`, `list_erasures`, `erasure_source`, `remove_erasure_hash`, `audit`; `store.erase_person_report` | E6 §10, question 12; processor terms §9.2 |
| m | **New.** The plan shown before every run still says "Stored locally in backend/var/ only", untrue when hosted. | **Closed 2026-09-22.** It now reads "Stored only in this workspace's own database, on the machine running Phiuto, and sent to your OpenAI account as part of the page text a step reads" — true in both modes, and it names the transfer the old sentence hid. | `plan.build_plan` (`personal_data`) | E6 §6 |
| n | **New.** `admin erase` prints "Not searched: the sellers' own uploaded documents and the playbooks derived from them", but the store does search and rewrite every playbook and seller-model version. The printed sentence understates what was done. | **Closed 2026-09-22.** It now prints "Not searched: the sellers' own uploaded documents. Stored Product Models and playbooks were searched and rewritten", with the count of versions rewritten. | `__main__._admin_erase` | E6 §10 step 4 |
| o | **New.** `backend/DEPLOY.md` still calls the operator CLI "being built; described as specified", and residual risk 12 says the boot refusals are "a manual step today" — but `python -m phiuto serve` now runs `load_hosting()` first. | **Closed 2026-09-22.** The status block records what the compose stack actually ran, and residual risk 12 now says what the boot checks do and do not refuse — including that `PHIUTO_TERMS_URL` and `PHIUTO_PRIVACY_URL` are enforced on a live hosted boot. | `backend/DEPLOY.md` | E6 §6 ("Hosted mode cannot enable evasion") |
| p | **New.** When no person is selected from the mapped pages, a lead still lists up to six people the pages named, whatever their role, as its buying group — and keeps that group beside a person the exploration loop finds afterwards. | **Open** — a data-minimisation question before it is a code change | `people._select`, `Engine._process_company` | E6 §3.1 row 18, question 18; notice B.1 |
| q | **New.** Whether SearXNG writes query text — for corroboration, a person's name and employer — to its container log was not checked. | **Open** — check before the first client | `backend/searxng/settings.yml`, `backend/deploy/docker-compose.yml` | E6 §13.2 |
| r | **New (verification pass, 2026-09-22).** Suppression is checked only where a person record is made and on result snapshots. After an erasure, any client's later run fetches and caches the person's employer's pages again, sends them to OpenAI with the name in them, and can store the name again in signals, quotes, explanation lines, rejected-company evidence and playbook or seller-model quotes; a run live during the erasure can write it back into its playbook and model copies and new versions. | **Open** — a reviewer question first (E6 question 12) | `people.py` (`is_erased`), `Store.update_run`, `_without_erased`, `set_run_strategy`, `save_seller_model`, `save_strategy`, `put_payload`; `gateway.fetch`; `signals.find_signals`; `strategy._gate` | E6 §10 "Global suppression", limit 11; notice B.5, B.6 |
| s | Cached page bodies are reused for 24 hours (`cache_ttl_hours`, not configurable) and read by nothing after that. **Closed 2026-09-22: the period came down from 14 days to 2** — the reuse window plus the sweep's daily interval. Cached register answers (company data) keep their own week. | **Narrowed**; whether 2 days is short enough is still E6 question 18 | `config.py`, `gateway._fresh`, `hosting.payload_retention_days` | E6 §3.1 row 12, §5, question 18; notice B.1, B.5 |
| t | **New.** Hosted mode does not refuse `OPENAI_LOG`, which the OpenAI SDK reads by itself; at `debug` the SDK logs every request's options, prompts with page text and names included, to the container log. Nor are the HTTP library's proxy variables (`HTTPS_PROXY`, `ALL_PROXY`) refused. | **Closed 2026-09-22.** `OPENAI_LOG` joined the refused SDK variables; the six proxy variables are refused in their own check, because httpx trusts the environment and one of them would put an operator-chosen endpoint inside every client's OpenAI request and every page fetch. Both are tested; `DEPLOY.md` says to use the egress firewall instead. | `hosting._OPENAI_ENV`, `hosting._PROXY_ENV` | E6 §6, §9, §13.1; `byok-disclosure.md` table |
| u | **New.** A run that stops on an unexpected error writes the exception's text into `runs.error`, into an `error` event and, with the traceback, into the app log (`log.exception`); an exception's text can quote a value. `server.py` avoids logging exception text for exactly that reason; the engine does not. Erasure rewrites `runs.error`, not the event. | **Closed 2026-09-22.** The engine records the exception's **type** only — in `runs.error`, in the event and in the log, where the traceback is reduced to its frames. No exception message reaches the ledger, which is not erasable. | `Engine._guarded` | E6 §3.1 row 22, §9, §10 limit 10 |
| v | **New.** The UI status lines say a remembered key is removed "until another account signs in here"; the code removes it only for an account of another workspace. | **Closed 2026-12-25.** The lines went with the key panel: no client enters a key. | `backend/phiuto/ui/` | `byok-disclosure.md`; notice A.2 |
| w | **New.** The erasure rate limit (50 a day per workspace) is held in memory and reset by every restart. | **Open** — a question of whether the bound E6 relies on must survive restarts | `auth.RateLimiter`, `AMENDED_RATE_LIMITS` | E6 §6, §8, question 28; notice B.6 |
| x | **New.** A deleted workspace is removed with `shutil.rmtree`, not overwritten. (The page-layout store this row also named is gone since 2026-12-26: nothing about a layout is kept.) | **Open** | `Workspaces.delete` | E6 §6, row 13; processor terms §9.2, Annex A.9 |
| y | **New.** On the paid path, a mention page is checked for the person's name only, not the company's; and the LinkedIn block sent to OpenAI's search is dropped when an account rejects the filter or has only the preview tool, after which OpenAI's LinkedIn citations are read as profile links. | **Open** | `signals.check_mention`; `llm._search_tool_spec`, `_degrade`; `signals.find_signals` | E6 §3.1 rows 7 and 16, questions 24 and 31; notice B.1 |
| z | **New.** The Fly.io alternative turns on 30-day provider snapshots of the whole volume, runs no register sync and no SearXNG. | **Open** — decide whether it is offered at all before a client | `backend/deploy/fly.toml` | E6 §9; processor terms §9.5; notice B.5 |

## `TERMS_VERSION` — what it is and how it is bumped

`backend/phiuto/hosting.py` holds one constant:

```python
TERMS_VERSION = "2026-12-25-draft"   # bump when docs/legal/processor-terms or the sign-up acceptance text changes
```

**In step on 2026-12-25.** That is the line as it stands in `hosting.py`, and the processor terms
and block 2 of `byok-disclosure.md` carry the same version; `backend/tests/test_cli.py`
(`test_the_terms_version_in_the_code_is_the_one_the_legal_drafts_name`) fails if the constant and
the two headers ever differ. For a few hours they did not: after
the first accuracy check the texts were relabelled `2026-09-21-draft.2`, while the constant — in a
file the legal track may not edit — stayed `2026-09-21-draft`. A recorded acceptance would then not
have said which text was shown. That bump bought nothing: nobody had accepted the first wording,
and nobody could have, because on 2026-09-21 there was no sign-up screen and no key panel
(`server.py` and `ui/` unchanged since 18 September). So the label went back to the constant's
value, and the corrections of that day are recorded below as changes *within* the version.

**The rule this leaves.** Before the first release served to a client, the texts may be corrected
under one version, because no acceptance can exist. From that release on, every change described
under "When to bump" changes the constant, and **the equality of the constant and the texts is a
release-blocking check** (processor terms, Annex B row 12; step 2 above). On 2026-09-22 the
sign-up screen exists in code (`backend/phiuto/ui/auth.js`) but no release has been served to a client (ADR-0011),
so that day's corrections to the processor terms were made under `2026-09-21-draft` too (change log
below). **If any hosted instance has already recorded an acceptance** — `admin workspaces` shows
each workspace's accepted version — this rule no longer holds, and the constant must be bumped
before those corrections count.

**What it versions.** The pair a client accepts at sign-up: `processor-terms.DRAFT.md` and block 2
of `byok-disclosure.md`. It does **not** version E6 (which has its own version id,
because `lawful_basis_ref` points at it) and it does not version the privacy notice (a notice is
given, not accepted).

**Where it lands** (spec §5.1 and §6; `backend/phiuto/server.py` and `control.py` as read on
2026-09-22):

- `GET /api/session` returns `terms_version`, and the sign-up screen puts it into block 2
  (`backend/phiuto/ui/auth.js`).
- `POST /api/auth/signup` requires `accept_terms: true` (400 `terms_required` otherwise). In one
  transaction with the new account, the control database then stores `workspaces.terms_version`
  and `workspaces.terms_accepted_at` — for a new workspace, or when a user joins a workspace whose
  recorded version differs — and writes an `audit` row (`user.signed_up`) whose detail carries the
  version. The audit row holds a user id, not an e-mail address.
- `admin workspaces` prints each workspace's accepted version.

**When to bump.** Any of:

1. a change to the wording of `processor-terms.DRAFT.md` that changes what either party agrees to (not a typo);
2. any change to the text inside the `terms-acceptance` block of `byok-disclosure.md`;
3. a change in what the product *does* that makes either text untrue — for example a server-side
   key vault (the spec's named follow-up), a new sub-processor, a new place the key travels, a
   changed retention default. Change the text first, then the code, then the constant.

**How.**

1. Edit the document. Add a row to the version log below.
2. Set `TERMS_VERSION` to the new value **in the same change** — `hosting.py` belongs to the
   engineering track, so a text change that needs a bump is handed over with the one-line patch,
   and is not finished until the patch is in. Format: the ISO date of the change, plus `-draft`
   for as long as the text has not been professionally reviewed (step 2 of the table above). Two
   changes on one day: append `.2`. The first reviewed version drops `-draft`; that is the only
   version an external client should ever accept.
3. If block 2 of `byok-disclosure.md` changed, re-copy it into the UI verbatim.
   While `TERMS_VERSION` ends in `-draft`, block 2 keeps its last sentence; remove that sentence in
   the same change that drops `-draft`.
4. Check that the constant, the header of `processor-terms.DRAFT.md` and the "Versioned by"
   paragraph of `byok-disclosure.md` say the same thing:
   `grep -n "TERMS_VERSION =" backend/phiuto/hosting.py; grep -n "2026-" docs/legal/processor-terms.DRAFT.md docs/legal/byok-disclosure.md | grep -i "version"`.
5. Run the backend gate: `cd backend && uv run pytest`.

**What a bump does not do — a known gap.** As read in `control.py` on 2026-09-22, acceptance is
recorded when a workspace is created, and again when a new user joins a workspace whose recorded
version differs. There is **no re-acceptance prompt for clients who are already signed up** —
neither in the spec nor in the code. After a bump, an existing workspace keeps its old `terms_version` until someone builds that
prompt. Until then the operator can list who is on which version from the control database and
must obtain re-acceptance outside the app. This is a question for the reviewer (E6 draft §16,
question 17).

### Version log

| `TERMS_VERSION` | Date | What it is | Reviewed by |
|---|---|---|---|
| `2026-09-21-draft` | 2026-09-21 (corrected 2026-09-22) | The processor terms, the key disclosure and the acceptance text as they stand after the changes listed below. No acceptance of any wording exists: the hosted product has not been run for a real client (ADR-0011). | Nobody |
| `2026-12-25-draft` | 2026-12-25 | No client supplies an OpenAI key: the acceptance text loses every sentence about one and says that Phiuto reads public pages and uses OpenAI's API under its own account; the processor terms' key clauses are rewritten (§7.5 removed); the key disclosure (block 1) is withdrawn. | Nobody |

### Change log within `2026-09-21-draft` — notes, not versions

| When | What changed |
|---|---|
| First accuracy check | **Block 2:** two sentences added — we have not verified that OpenAI's terms allow using a key with a hosted service; OpenAI's documentation says not to share a key; check your agreement. **Block 1:** "a project spend limit" became "a hard project spend limit". **Processor terms:** §4.6 "exclusions are never contacted" became "excluded from the search"; §7.5 carries the same disclosure as block 2; §1.4 and §5.4 became draft positions; §5.2–5.3 quote OpenAI's DPA §3.1 and its abuse-log sentence in full; §10 states the audit table as it is; Annex A.11 states egress as it is. For a few hours these texts were labelled `2026-09-21-draft.2`; see above. |
| Second accuracy check | **Block 1:** "OpenAI bills model usage to you" became "OpenAI bills model and web-search usage to you" — OpenAI bills its web-search tool per call. **Processor terms:** §4.7 rewritten to the spec's decision on originals (discarded after extraction; only a PDF awaiting transcription is kept); §4.3 gained limit (c), a list uploaded as a PDF, and §2, §4.5, §4.8, §7.4, §9.1, §9.3, §9.5 follow it; §5.4 names the *customers* list beside *targets*; §9.2 says the suppression hash is unlinked from the client only in the live system, not in earlier backups; Annex A.10 and Annex B rows 3, 12, 13 updated; question 9 added. **If the UI has copied block 1 before this change, it must copy it again.** |
| 2026-09-22, third check, against the finished code | **Blocks 1 and 2: no word changed** — each sentence was checked against the code and none had become untrue; the UI's copies (`backend/phiuto/ui/auth.js`) were compared word for word and are identical, so nothing needs re-syncing. `byok-disclosure.md` outside the blocks: where each sentence is now seen in code and tests; the terms and notice links (`PHIUTO_TERMS_URL`, `PHIUTO_PRIVACY_URL`); note 5 adds the release of a parked run. **Processor terms:** §2 and §4.3 — a PDF is now *refused* as a list or as lost deals, so limit (c) and its three notes are gone, and tables uploaded as material or lost deals lose their people; §4.1 upload timeouts and concurrency; §4.5 the transcription budget and the set-aside rule; §4.6 lists copied into run options; §4.7 metadata, de-duplication; §4.8–§4.9 what a run took, and typed inputs; §5.4 the named-targets search and the default engines; §7.4 no longer tells clients to avoid PDF lists (the product refuses them) but to check what was kept; **§7.6 added — a draft acceptable-use clause** the spec requires ("the terms state the same rule"); §8 erasure reaches seller descriptions and playbooks, not documents; **§9.1 — deleting a document now deletes the versions derived from it** (the old "limit" was untrue); **§9.2 — after workspace deletion, the audit row and the timestamps still tie a client to its erasures** (the old "no link to you in the live system" was untrue); §9.5, §10, §11, §12.2, §14.2, Annex A and Annex B brought to the code; reviewer questions 4 and 9 rewritten, 10 and 11 added. |
| 2026-09-22, verification pass | **Blocks 1 and 2: no word changed** — no sentence inside either had become untrue, so the UI needs no re-sync and the constant no bump. `byok-disclosure.md` outside the blocks: the UI's key status lines ("until another account signs in here") are flagged as saying more than the code (a key is scoped to the workspace, not the user); the table row on the SDK's variables named the eleven that were refused and noted `OPENAI_LOG`, which was not. **That last finding was closed later the same day** — see item **t** above: `OPENAI_LOG` joined `hosting._OPENAI_ENV` (with a refusal reason of its own, because it re-routes nothing), and the row in `byok-disclosure.md` now names **twelve**. *Corrected 2026-09-23: this row is what the pass found at the time, and it was left reading as if `OPENAI_LOG` were still unrefused.* **Processor terms:** §4.6 and §5.4 — the *exclusions* list, with customers, seller and competitors, is written into every OpenAI web-search seed request, up to 40 entries (the old text named only targets and customers, six at a time); §4.6 document file names go to OpenAI; §8 what the export contains; §9.1 deleting a document deletes the approved playbook read from it too, and does not touch the event log; §9.2 a deleted workspace's files are removed, not overwritten; §9.5 the Fly.io snapshots; Annex A.9 `secure_delete` covers two of the three database files; Annex B rows 7a, 7b; question 8 extended. **E6 0.5 and notice 0.5** carry the rest (their headers list it). |
| 2026-09-23, documentation-against-code audit | **Blocks 1 and 2: no word changed**, so `TERMS_VERSION` is not bumped and the UI needs no re-sync; every correction below is outside them. **Three claims were found that the code does not support, all in the same direction — the documents claimed less data was kept than is kept.** (1) **What OpenAI keeps.** The opt-in thorough search runs in background mode and is sent with `store=True` — a background answer is fetched back by id and only a stored one can be — so it is retained in the **client's own** OpenAI project under the 30-day application-state period, not "roughly 10 minutes" (that sentence is OpenAI's for a background request sent *without* storage). Corrected in E6 §13.1, notice B.4, processor terms §5.3 and note 4 of `byok-disclosure.md`. (2) **Register-answer retention.** E6 §9 put cached register answers in the 2-day page-body class; the sweep keeps them `max(payload_retention_days, 7)` days (`store._REGISTER_CACHE_DAYS`), so §9 now has a third class and §3.1 rows 12 and the §13 comparison say 7. (3) **The headerless-list warning** has no column-width test any more, so E6 §3.1 P4 no longer says it reaches only "two or more columns" — a single column of people's names is exactly the shape it exists for, and those names *are* stored as companies. Also: notice B.7 now says the right of access has no tool behind it (checked against `backend/phiuto/server.py`); item **t**'s row in the verification pass above no longer reads as if `OPENAI_LOG` were still unrefused; and the shorthand `ui/*.js` paths are written from the repository root so `tools/checks/check-doc-links.mjs` resolves them. |

## What we read on 2026-09-21, and what we could not

Nothing legal or contractual in these drafts is stated from memory. Where a sentence rests on an
outside source, the source is one of these, read on 2026-09-21. **On 2026-09-22 no outside source
was re-read**: that day's corrections rest on the repository alone — the code and tests under
`backend/`, the spec with its §15, `docs/adr/0010`–`0012`, `backend/README.md`, `backend/DEPLOY.md`
and `backend/searxng/settings.yml`.

| Source | URL | Used for |
|---|---|---|
| OpenAI — data controls in the OpenAI platform | https://developers.openai.com/api/docs/guides/your-data | Training use, abuse-monitoring retention, the `store` parameter ("at least 30 days"), background mode ("roughly 10 minutes"), Zero Data Retention approval, data residency — eligibility through sales, the 10% uplift, the Europe row's "MAM or ZDR required" footnote — and file-input scanning |
| OpenAI — API pricing | https://developers.openai.com/api/docs/pricing | "Web search (all models): $10.00 / 1k calls + Search content tokens billed at model rates" — `byok-disclosure.md` block 1, "model and web-search usage" |
| OpenAI — Data Processing Addendum, v.010126 (PDF, read in full, 4 pages; re-read for the corrections) | https://cdn.openai.com/pdf/openai-data-processing-addendum.pdf | Who the parties are; OpenAI's role; EEA contracting entity; data-subject requests; the Customer's §3.1 warranty on notices and authorisations; the definition of Customer Data; Schedule 1 §8.1 (SCC modules, UK data); transfers |
| OpenAI — API reference overview, Authentication | https://developers.openai.com/api/reference/overview | "Don't share it with others…"; where keys are managed |
| OpenAI — production best practices | https://developers.openai.com/api/docs/guides/production-best-practices | Key expiry recommendation; per-project rate and spend limits |
| OpenAI — spend limits | https://developers.openai.com/api/docs/guides/spend-limits | A hard limit returns 429 (`project_spend_limit_exceeded`); "Enforcement is not instantaneous"; "Spend alerts do not enforce a cap" — `byok-disclosure.md` block 1 and note 5 |
| OpenAI — safety best practices | https://developers.openai.com/api/docs/guides/safety-best-practices | What a `safety_identifier` is for — privacy notice A.1, E6 §13.1 |
| GDPR Articles 6, 14, 21, 28, 33 and Recital 47, as reproduced by gdpr-info.eu (an unofficial mirror) | https://gdpr-info.eu/art-6-gdpr/ · /art-14-gdpr/ · /art-21-gdpr/ · /art-28-gdpr/ · /art-33-gdpr/ · /recitals/no-47/ | Quoted wording only. The official text is on EUR-Lex; see below. |
| EDPB — Guidelines 1/2024 on processing of personal data based on Article 6(1)(f) GDPR, version 1.0, adopted 8 October 2024, marked "version for public consultation" (PDF, 37 pages; read in the afternoon of 2026-09-21) | https://www.edpb.europa.eu/system/files/2024-10/edpb_guidelines_202401_legitimateinterest_en.pdf — linked from https://www.edpb.europa.eu/our-work-tools/documents/public-consultations/2024/guidelines-12024-processing-personal-data-based_en | The three cumulative conditions and "assess and document … before" (E6, "How to read this"); paras. 114 and 117 on unsolicited electronic marketing (E6 §4); footnote 52, paras. 53 and 122 (E6 §18). **Structure and quotations only — E6 does not claim to apply the guidelines.** Whether a final version has replaced the consultation version, we did not establish. |
| UK ICO — how to apply legitimate interests in practice | https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/lawful-basis/legitimate-interests/how-do-we-apply-legitimate-interests-in-practice/ | The three-part structure of an LIA. The ICO is the UK authority; it is not the authority for Sweden or the EU. Used for structure only. |

**What we could not read** (each attempted on 2026-09-21):

| Page | Result | Consequence |
|---|---|---|
| OpenAI Services Agreement — https://openai.com/policies/services-agreement/ | HTTP 403 | Unread. The question it bore on, a customer handing its API key to a hosted service, no longer arises (step 3 above). |
| OpenAI help article, "Best practices for API key safety" — https://help.openai.com/en/articles/5112595-best-practices-for-api-key-safety | HTTP 403 | Same. |
| EUR-Lex, Regulation (EU) 2016/679 — https://eur-lex.europa.eu/eli/reg/2016/679/oj | Returned an empty page to our fetcher | GDPR wording is quoted from an unofficial mirror. The reviewer should read the official text. |
| EDPB Guidelines 1/2024 on Article 6(1)(f) | The morning's attempt recorded a DNS failure for `edpb.europa.eu`. In the afternoon the site answered (`https://www.edpb.europa.eu/…`; the bare host redirects) — see the table above. **No longer unread.** | Read in the afternoon for E6 0.3. E6 takes its three-step structure from them and quotes the passages listed above; it still does not *apply* them. The reviewer should. |
| The ePrivacy Directive; any national implementation of it; LinkedIn's terms; the licence texts of the SCB/Bolagsverket dataset, Brreg, PRH and the JobTech API | Not attempted | What the drafts say about those licences and about LinkedIn's `robots.txt` is what `docs/adr/0010` and `docs/adr/0012` say, attributed to them. |

Not attempted, and therefore **not stated anywhere in these drafts**: Swedish law on unsolicited
B2B marketing, the Swedish cookie rules, guidance from the Swedish authority (IMY), any other
member state's law, and any case law. Each appears in the drafts only as a question.

## Where the spec and the identity docs differ

The accuracy rule for these drafts: describe what the **code** does (and, where it agrees, the
spec), never a control the code does not implement, and flag every place where `identity/` says
something else. Where the code looks wrong, the drafts say so as a gap (the engineering table
above) and describe the code anyway. The full list is §15 of the E6 draft. The ones that matter
most:

- **Model provider.** `identity/12` §6.4(4) has model providers as *Phiuto's* processors under a
  DPA with standard contractual clauses. The design now matches: every run is on Phiuto's own
  OpenAI account (processor terms §5.2). E6 still describes the earlier design (see its errata).
- **Geography.** `identity/08`: Sweden. Spec: any.
- **Erasure key.** `identity/12`: a peppered hash of (name, organisation number). Spec and code:
  a peppered hash of (name, company web domain).
- **Retention.** `identity/12`: three classes (days / months / long). Spec and code: two numbers
  (2 days for cached page bodies, 180 days for run results and the model and playbook versions
  beside them), and some things with no expiry at all (E6 §9).
- **Processor agreement.** `identity/08`: "signed at onboarding". Spec: click-through, recorded.
- **Profiles.** `identity/08`: read "within platform terms", only to confirm a role. `docs/adr/0009`:
  never fetched. `docs/adr/0012` decision 6, and the code read on 2026-09-22: a LinkedIn profile
  is never requested, but its **search result** is read, its link stored, and the role marked
  corroborated on that alone — on by default, including when hosted; off with
  `PHIUTO_LINKEDIN_LOOKUP=0`. The ADR's review trigger says E6 "does not cover it yet"; ADR-0011
  leaves the hosted default to the founder. E6 §3.1 row 16, questions 24 and 31; privacy notice B.1.
- **Open company data.** `docs/adr/0012` adds Sweden's free SCB/Bolagsverket bulk file — limited
  companies only; sole traders, advertising opt-outs and address lines never written to the index
  (the raw file that holds them sits on the server's disk for each weekly sync and is then
  deleted) — and
  Arbetsförmedlingen's open job-ads API, beside Brreg, PRH and Wikidata (`docs/adr/0010`). E6 §5,
  §6, §13.3 and question 26; privacy notice B.2.
- **Recruiting-shaped goals.** `identity/12` §6.4(9): refused at compilation. Spec §7 and code: a
  brief that uses one of a short list of hiring phrases is refused at run start; since 2026-12-25 so
  are persona titles and what is typed at a review pause. A goal in other words is not. E6 §1 and
  question 25; processor terms §7.6 (draft).
- **Erasure attribution.** `identity/12:349`: the global index carries no record of who asked.
  Code: **a deliberate departure — the global table itself now records it.** `erasure_global` is
  `(hash, created_at, workspace_id)` (`control.py`, schema and `add_erasure_hash`); `workspace_id`
  is empty for the operator's own `admin erase`, and the insert is `INSERT OR IGNORE`, so the row
  keeps the *first* asker and a second workspace cannot take an existing suppression's attribution
  over. The founder's reason is in `docs/adr/0011`: an entry blanks a person in **every other**
  workspace, so it may not be anonymous — the operator must be able to see who filed it
  (`admin erasures`) and lift it (`admin unerase`). If a row is lifted, the three indirect routes
  remain: the requesting workspace's own `erasure_index`, the `person.erased` audit row (which
  outlives the workspace) and the matching timestamps. E6 §10 and question 12.
- **Per-lead notice and export tags.** `identity/12` §6.4(7) and §4.11 describe a
  `personal_data_notice` per lead and exports that tag personal fields by basis and retention.
  Neither the spec nor the code has either (re-checked 2026-09-22).
