# The OpenAI key disclosure and the terms-acceptance text

> **DRAFT — NOT LEGAL ADVICE — not reviewed by a qualified professional. identity/08 (E6) requires that review before the first run for any external client.**

> **RETIRED 2026-09-29.** Since ADR-0013 no client enters an OpenAI key, so this disclosure and the key panel in the UI (`backend/phiuto/ui/auth.js`) describe a flow that no longer exists. Kept only because `TERMS_VERSION` is compared with the version below; the UI copy and `TERMS_ACCEPTANCE` (`hosting.py`) must be replaced by the session that owns them, and `TERMS_VERSION` bumped in the same change as the processor terms.

This file is **product copy, not a draft of law**. It holds the two texts the hosted app shows a
client: what happens to their OpenAI API key (before they enter one), and what they accept (at
sign-up). The wording is fixed for this build; whether it is *legally sufficient* is unreviewed,
which is why the banner above is here too.

**Versioned by** `TERMS_VERSION` in `backend/phiuto/hosting.py`. The two blocks below are version
**`2026-09-21-draft`**, which is what the constant read on 2026-09-21 and still reads on
2026-09-22; a test holds this file and the constant equal (`backend/tests/test_cli.py`). The blocks
were corrected several times on 2026-09-21 under the same version (`docs/legal/README.md`, change
log). **On 2026-09-22 every sentence of both blocks was checked against the finished code and none
had become untrue, so no word inside either block changed** (the table below says where each
sentence is seen). A second verification pass later that day corrected two notes *outside* the
blocks (the status lines below, and the table row on the SDK's variables) and again found no
sentence inside either block untrue. The sign-up screen and the key panel now exist and show both blocks; the hosted
product has not been run for a real client (ADR-0011), so no client has been shown, or has
accepted, any wording yet. **From the first release served to a client, changing a word inside
either block means bumping the constant** (`docs/legal/README.md`), and a release must not ship
while the constant and this file disagree.

**For the UI.** The text between each pair of `BEGIN`/`END` markers is copied **verbatim** —
same sentences, same order, nothing added, nothing softened, no exclamation marks — into
`backend/phiuto/ui/auth.js` (`KEY_DISCLOSURE`, `TERMS_ACCEPTANCE`; compared word for word on
2026-09-22: identical). Block 1 is shown in the key panel (`backend/phiuto/ui/start.js`) and behind "How your
OpenAI API key is handled" at sign-up; block 2 beside the "I accept" tick-box. Both are built with
text nodes, never `innerHTML` (spec §10). The only substitution allowed is `{terms_version}` in
block 2, filled from `terms_version` in `GET /api/session`. Do not add reassurance this file does
not contain ("bank-grade", "fully secure", "we never see your key" — the server does see it, for
the length of a run). *The key panel also shows short status lines of its own beside block 1 —
for example that a remembered key is kept "until you press “Forget key”, or until another account
signs in here" (`backend/phiuto/ui/start.js`), and, on the sign-in page, "if another account signs in, it is
removed" (`backend/phiuto/ui/auth.js`, `heldKeyNotice`). They are not part of the versioned text, and **they say
more than the code does**: a key is stored with the workspace's id, not the user's (`keyScope` in
`backend/phiuto/ui/app.js`), and `keyEntry` removes only an entry whose workspace differs. A colleague in the same
workspace who signs in on the same browser keeps the remembered key and uses it. The lines should
read "an account of another workspace" — a UI wording fix outside the blocks, which needs no
version bump.*

---

## Block 1 — shown in the key panel, before the client enters a key

Heading plus body: 168 words, counting "web-search" as one (limit 170).

<!-- BEGIN byok-disclosure -->
**Your OpenAI API key**

Phiuto runs on your own OpenAI key. It is used for three things only: the model calls in your runs, reading PDFs you upload, and checking that the key works.

- The key is kept in this browser: until you close this tab, or on this device if you tick "Remember on this device". "Forget key" removes it.
- It is sent to Phiuto over an encrypted connection with each run, key check or PDF transcription, and held in server memory only while that run or request lasts.
- Phiuto never writes it to disk, a database, a backup or a log.
- You can revoke it at any time in your OpenAI dashboard, under API keys.
- We recommend a dedicated OpenAI project key with an expiry date and a hard project spend limit.
- OpenAI bills model and web-search usage to you, not to Phiuto. Costs shown here are estimates; your OpenAI dashboard is the record.
- Checking the key costs a fraction of a cent, on your key.
<!-- END byok-disclosure -->

## Block 2 — shown at sign-up, beside the acceptance tick-box

One paragraph. The tick-box is required (`accept_terms: true`, spec §6); the box itself is
labelled "I accept".

<!-- BEGIN terms-acceptance -->
By creating an account you accept, on behalf of your organisation, Phiuto's processor terms (version {terms_version}) for the documents and lists you upload, and you confirm that you have read how your OpenAI API key is handled. You confirm that you may lawfully upload that material, and that using your OpenAI key with a hosted service is allowed under your agreement with OpenAI. We have not verified that for you: OpenAI's documentation tells customers not to share an API key with others, and we have had no legal review of whether OpenAI's terms allow this use. Check your agreement with OpenAI before you accept. We record the version you accepted and when. People found in public sources are handled as described in our privacy notice. These terms are a draft that has not yet had professional legal review.
<!-- END terms-acceptance -->

**The two sentences that begin "We have not verified that for you" are tied to
`docs/legal/README.md` step 3.** They are true for as long as nobody has given Phiuto a legal read
of OpenAI's terms on this point. Without them the client would be confirming something the
operator had looked into and the client had not been told about. When step 3 is done, replace
them with what the read found, and bump the version.

**The last sentence of block 2 is tied to the `-draft` suffix.** It is true for as long as
`TERMS_VERSION` ends in `-draft`, and it must be removed in the same change that drops the
suffix. No external client should ever see it: `docs/legal/README.md` step 2 comes first.

The words "processor terms" and "privacy notice" link to wherever the operator publishes
`processor-terms` and `privacy-notice`, given as `PHIUTO_TERMS_URL` and `PHIUTO_PRIVACY_URL`
(hosted mode refuses to start if either is set to anything but an `https://` address); when they
are not set, the words stay plain text and the sentence is unchanged (`termsText` in
`backend/phiuto/ui/auth.js`). "How your OpenAI API key is handled" shows block 1.

---

## Where each sentence of block 1 comes from

| Sentence | Source | Seen in code on 2026-09-22 |
|---|---|---|
| Used for runs, reading PDFs, and the key check — nothing else | Spec §5.3: the key is accepted only on `POST /api/runs`, `POST /api/documents/{id}/transcribe` and `POST /api/key/check`, only in the `X-OpenAI-Key` header, never in a body, URL or cookie | ✓ `_client_key` is read by exactly those three routes in `server.py` (`start_run`, `transcribe_document`, `check_key`); the UI adds the header only to those calls (`api(…, {key: …})` in `backend/phiuto/ui/app.js`, `backend/phiuto/ui/start.js`); `tests/test_byok.py` (`test_a_hosted_run_is_refused_without_a_key_and_the_key_goes_only_in_its_header`) |
| Kept in this browser; tab or device; "Forget key" | Spec §3, §10: `sessionStorage`, or `localStorage` when "Remember on this device" is ticked; "Forget key" clears both | ✓ `keySet`, `keyForget` in `backend/phiuto/ui/app.js`. Also removed: the tab copy on sign-out, and any key held for another workspace when an account of a different workspace signs in (`keyEntry`, `signOut`) — more removals than the sentence names, none fewer. A second user of the same workspace on the same browser uses the kept key; the sentence does not claim otherwise |
| Sent over an encrypted connection | Spec §4: hosted mode refuses to start unless `PHIUTO_PUBLIC_URL` is `https://` (a loopback address excepted, for tests) | ✓ `hosting.load_hosting`; `python -m phiuto serve` runs it before starting (`__main__._serve`) |
| Held in server memory only while that run or request lasts | Spec §3: "holds it in memory for the life of one run and nowhere else"; §5.4: the engine is dropped when its task finishes | ✓ `Runs.start`, `_finished` in `tenancy.py`; the transcribe and key-check routes hold it in local variables of one request. Note 5 below says how long "that run" can be |
| Never written to disk, a database, a backup or a log | Spec §3, §5.3: not in SQLite, the ledger, logs or backups; `redact.scrub` on everything persisted or logged as free text; validation errors never echo input | ✓ `redact.py` (every log record of the process is scrubbed at creation), `keycheck.py`; `tests/test_byok.py` plants a canary key built at runtime and asserts it is absent from the bytes on disk while running and after shutdown, from every response, the event stream, the exports, the audit log and DEBUG-level logs, with a positive control that the provider saw it |
| Revocable in the OpenAI dashboard, under API keys | OpenAI API reference, Authentication, links keys to `https://platform.openai.com/settings/organization/api-keys` (read 2026-09-21: https://developers.openai.com/api/reference/overview) | — |
| Dedicated project key, expiry, hard project spend limit | OpenAI: "We strongly recommend setting an expiration date when you create a project API key" and projects can "set custom rate and spend limits per project" (read 2026-09-21: https://developers.openai.com/api/docs/guides/production-best-practices). "Hard": OpenAI's spend-limits page says a project's monthly spend limit makes requests fail only when "Enforce a hard limit" is turned on; then "affected API requests return a `429` error with the `organization_spend_limit_exceeded` or `project_spend_limit_exceeded` code". It also says "Enforcement is not instantaneous, so recorded spend can slightly exceed the configured amount" and "Spend alerts do not enforce a cap" (read 2026-09-21: https://developers.openai.com/api/docs/guides/spend-limits). Spec §5.3 says "project spend limit"; the word "hard" is this file's. | — |
| OpenAI bills model and web-search usage to you, not Phiuto | Spec §4: hosted mode refuses to start if an operator `OPENAI_API_KEY` is set — and, as built, if any of the twelve other SDK variables listed in `hosting._OPENAI_ENV` is set (`OPENAI_BASE_URL`, `OPENAI_ORG_ID`, `OPENAI_PROJECT_ID`, `OPENAI_ADMIN_KEY`, `OPENAI_CUSTOM_HEADERS`, `OPENAI_WEBHOOK_SECRET`, `OPENAI_API_TYPE`, `OPENAI_API_VERSION`, `OPENAI_LOG` and three Azure variables); §12(f). `OPENAI_LOG` is on the list since 2026-09-22: it changes what the SDK logs (prompts, at `debug` — E6 §6), not who is billed. The six HTTP proxy variables are refused by a check of their own (`hosting._PROXY_ENV`), because httpx trusts the environment and one of them would carry every request to an endpoint the operator picked. "And web-search": OpenAI bills its web-search tool per call, apart from tokens — "Web search (all models): $10.00 / 1k calls + Search content tokens billed at model rates" (read 2026-09-21: https://developers.openai.com/api/docs/pricing). A client reading "model usage" alone would not expect that line on its invoice. How many searches a run makes depends on the operator's free search tiers (`docs/adr/0010`) and is unmeasured | `hosting.py` ✓; `USD_PER_WEB_SEARCH_CALL` in `config.py` and the meter in `llm.py` ✓ (another session's files) |
| Costs shown are estimates | `backend/README.md`: estimates from token counts at list prices; "your OpenAI dashboard is the truth" | — |
| The key check costs a fraction of a cent on your key | Spec §5.3: one `GET /v1/models`, then one request capped at 16 output tokens, `store=False`. **Unmeasured** — no live call was made during the build, so no figure is given | ✓ `keycheck.py`; rate-limited to 10 a minute per workspace |

## What the disclosure does not say, on purpose — for the reviewer

1. **OpenAI's own guidance points the other way.** Its API reference says: *"Remember that your
   API key is a secret. Don't share it with others or expose it in any client-side code such as
   browsers or apps."* This design keeps the client's own key in the client's own browser and
   sends it to a third party — us. We could not read OpenAI's Services Agreement (HTTP 403 on
   2026-09-21), so we do not know whether that is permitted. Block 2 makes the client confirm that
   it is; that moves the question to the client without answering it. Since the first accuracy
   check on 2026-09-21 block 2 also tells the client what we found and that we have had no legal
   read, so the confirmation is at least an informed one. It is still not an answer.
   `docs/legal/README.md` step 3.
2. **"Remember on this device" is a trade.** A key in `localStorage` is readable by any script
   that runs on the app's address. The mitigation in the spec is a content-security policy that
   allows no inline and no third-party script (§5.2), and a UI that never uses `innerHTML` (§10).
   The default is the tab-only option.
3. **Why the server does not store the key at all.** No vetted cipher is available under the
   dependency freeze, and the spec refuses home-made cryptography or plaintext (§3). The price is
   that a run interrupted by a restart needs the key again, and scheduled runs are impossible
   until a vault exists. If one is ever built, this text becomes false and must change first.
4. **What OpenAI keeps is not in block 1**, because block 1 is about the key, not the data. It is
   in the processor terms (§5.3) and the privacy notice (B.4): requests go out with `store=False`,
   with the two exceptions in E6 §13.1 — a run whose OpenAI account rejects the stateless tool
   loop falls back to stored state for every later request of that run, which OpenAI keeps for at
   least 30 days, and the opt-in thorough search runs in background mode and is therefore sent
   with `store=True` (its answer is fetched back by id, and only a stored one can be), which
   OpenAI likewise keeps for at least 30 days — both in the **client's own** OpenAI project, where
   only the client can delete them. *Corrected 2026-09-23: this note previously said the thorough
   search was stored "for roughly 10 minutes"; that is OpenAI's polling window for a background
   request sent without storage, which is not what the code sends (E6 §13.1).*
   OpenAI's abuse-monitoring logs are kept regardless — in OpenAI's words, "retained for up to 30
   days, unless longer retention is required by law, or is reasonably necessary to protect our
   services or any third party from harm"
   (https://developers.openai.com/api/docs/guides/your-data, read 2026-09-21). Thirty days is a
   default, not a ceiling, and Phiuto can neither shorten nor check it.
5. **Memory is not a vault.** "Held in server memory" means a process with the key in it for as
   long as the run lasts. That is the run's working time — 20 minutes by default, and a client can
   ask for more, clamped to 45 minutes when hosted (`Hosting.max_minutes`); the engine checks that
   ceiling between steps, it does not kill a run at it — **plus** any time the run waits for the
   client's approval. A waiting run does not use up its working time (`engine._await_user`), each
   wait lasts up to 45 minutes, and there are two of them (the model, then the plan) when review
   is on, which is the hosted default (spec §8). So the key can be in memory for roughly two hours
   and a quarter, not 45 minutes. One thing can shorten that, never lengthen it: when the service
   is at capacity and another client is waiting, a run of a different workspace that has been
   parked at a review pause for more than 10 minutes is ended as cancelled, and its engine — key
   included — is dropped (spec §15; `tenancy.PARKED_LIMIT_S`). Block 1's sentence — "only while
   that run or request lasts" — stays true. A memory dump or a compromised host during a run would expose the key. That is the
   reason for recommending a dedicated key with an expiry and a **hard** spend limit: together they
   bound what a leaked key is worth. A spend *alert* does not — OpenAI: "Spend alerts do not
   enforce a cap" — and even a hard limit is approximate: "Enforcement is not instantaneous, so
   recorded spend can slightly exceed the configured amount".
