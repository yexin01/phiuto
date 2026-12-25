# Phiuto's own key, a client who pays nothing — product pivot design

**Date:** 2026-09-23 · **Status:** approved in conversation, awaiting written review ·
**Supersedes:** `2026-09-21-hosted-byok-product-design.md` §5.3–5.5 (the client's key), §7 (the
key panel), and its cost language throughout. Everything else in that spec — isolation by file,
accounts, request guards, the runs supervisor, documents, the playbook, erasure, retention — stands.
**Authority it answers to:** `identity/01`, `02`, `08`, `12`, `13`, `14`; `docs/adr/0009`, `0010`,
`0011`, `0012`. Departures are listed in §12 and will be recorded in **ADR-0013**.

> **Update 2026-12-25:** the start-up key check of §4.2 refuses the start only for a fault of the key or the account
> (invalid, a missing permission, no credit, no usable model, an unsupported region), in hosted and public mode. OpenAI
> being unreachable or rate-limiting at that moment is logged as a warning and the server starts.

## 1. The ask

The founder's words, 2026-09-23: make the app *"more user friendly … straightforward"*; it *"has to
gather all the possible leads with 0 money by default"*; *"use our api key only"* — locally from
`.env`, in production from the deployment's environment; *"all the llm usage etc, is from phiuto …
everything else is found using our expenses for the clients"*; the client *"only focus on giving us
info about their selling point, product, company etc. but everything is option[al] … really basic
signup, the rest is magic we have to perform for them."*

### Decisions taken in the design conversation

| Question | Decision |
|---|---|
| Where the backend runs | **Three projects, in order: A → B → C.** This spec is **A**: the product pivot on the current host (Fly / Compose). **B** (the backend as a Vercel container + Sandbox, SQLite → Postgres) opens as a *spike* after A lands. **C** (the client app at `phiuto.com/app`, backend at its own domain) follows B. Nothing in A is thrown away by B. |
| Who may sign up | **Invite-only.** Once Phiuto pays for every run, an open signup is an open tab. The invite flow exists and is tested. |
| "All the leads" vs. Phiuto's wallet | **Universe free, qualify in batches, more on request.** The register count is shown at no cost; a batch (operator-set, default 25) is qualified per run; the client presses *Find more* for the next batch. Spend is predictable per click and nothing runs unattended. |
| The first experience | **One confirmation, then magic.** Signup → Phiuto reads the site while they watch → one screen: "here's what we understood — right?" (everything editable, everything optional) → *Find companies* → leads. |
| How invasive to the engine | **Reshape, not rebuild.** The run stays the unit of work; the engine's existing review pause is the confirmation screen; a per-workspace register cursor and delivered-set make *Find more* continue instead of repeat. BYOK is removed outright, not made optional. |

## 2. Constraints

Unchanged from the 2026-09-21 spec: **no new Python dependency** (`pyproject.toml` / `uv.lock`
are HARD STOP paths); **no new npm dependency, no edits under `frontend/`** (C is where the site
changes, under its own ADR); **never commit, never branch** — the founder lands history; **never
run the engine against the live internet or a real key** during the build; everything ADR-0009
lists as "not reduced" stays, including *evasion off*.

Changed: the client's OpenAI key is **gone**, so the constraint that produced "never stored" (no
`cryptography`) no longer bites — there is nothing to store. The operator's key is an environment
variable in both modes, exactly as `PHIUTO_MODE=local` has always read it.

What "€0 by default" means, precisely: **the client is never asked about money and never pays.**
Phiuto's cost per batch is bounded by the per-run ceiling (`PHIUTO_BUDGET_EUR`, default €4, hard
max `PHIUTO_MAX_BUDGET_EUR`) and the daily run cap (`PHIUTO_RUNS_PER_DAY`, default 20). Free
discovery rungs run first, as ADR-0010 built them; the LLM's per-company qualification is the
unavoidable cost, and it is Phiuto's.

## 3. Architecture in one page

```
 browser ── TLS ── Caddy ──▶ FastAPI (server.py)      OPENAI_API_KEY: one variable, read once at boot
   │                          │  hosting.py: hosted REQUIRES the key (and checks it once, as operator)
   │  no key header,          │  auth.py: invite → signup(email, password, WEBSITE) → session
   │  no budget field,        │           ↳ the same request starts run #1 with review=True
   │  no strategy picker      ├─ control.py ─▶ var/control.sqlite3  (workspaces.website now filled)
   ▼                          ├─ tenancy.py ─▶ var/ws/<id>/phiuto.sqlite3
 #/run/<id>                  │      + register_cursor  (per workspace, per query: where paging got to)
   "Here's what we            │      + delivered set   (derived from earlier runs' result_json + outcomes)
    understood — right?"      │   Runs: same caps; a parked run is released under pressure and resumes
   [Find companies]           │         from the STORED model at no model cost
   … leads …                  └─ Engine ─▶ understand (pause at "model" when review) ─▶ plan ─▶ find
   "2,140 match in SE/NO/FI                 (cursor-seeded, delivered-excluded) ─▶ qualify ─▶ deliver
    · 25 checked · Find 25 more"
```

Two modes, one code path, still. `local` is the founder's own demo: no login, key from
`backend/.env`. `hosted` adds accounts, workspaces and the internet-facing guards. **They now
differ by nothing else** — the key comes from the same place in both.

## 4. One key, two modes

### 4.1 `hosting.py`

- `load_hosting` **inverts** the `OPENAI_API_KEY` check: hosted mode refuses to boot *without* a
  key of plausible shape (`redact.looks_like_key`). The message names `backend/.env` locally and
  the deployment's secret store in production (`DEPLOY.md`, `fly.toml`).
- **Still refused** in hosted mode, unchanged and for the same reasons: `OPENAI_LOG` (writes every
  prompt — the pages and the people in them — into a log no erasure reaches); the six proxy
  variables, matched case-insensitively (routing); `PHIUTO_STEALTH` / `PHIUTO_PROXIES` (evasion).
- **Newly allowed:** `OPENAI_ORG_ID`, `OPENAI_PROJECT_ID`. They attribute spend to Phiuto's own
  organisation and project, which is now the correct attribution rather than a re-attribution of a
  client's requests. `OPENAI_ADMIN_KEY`, `OPENAI_CUSTOM_HEADERS`, `OPENAI_WEBHOOK_SECRET`,
  `OPENAI_API_TYPE`, `OPENAI_API_VERSION` and the three `AZURE_OPENAI_*` variables stay refused:
  no code reads them, so a value can only be a leftover.
- `OPENAI_BASE_URL` stays **pinned in code** (`hosting.OPENAI_BASE_URL`, passed explicitly by
  `llm.OpenAILLM` and `keycheck.check_key`): the environment still cannot choose where the key is
  sent. The refusal of the variable itself stays, for visibility.
- The `_OPENAI_ENV` comment is rewritten: it explained refusals in terms of "re-routing a client's
  requests"; the reason is now "an operator's leftover from another project silently changes where
  Phiuto's own spend goes."

### 4.2 The key check becomes an operator check

`keycheck.check_key` is kept and runs **once at startup, in hosted mode only**. A key that is
invalid, has no credit, or cannot reach the configured models **refuses boot** with `check_key`'s
own sentence — the same fail-closed posture as every other hosting check. Offline fixtures and the
test suite skip it exactly as they skip the terms-URL check (`PHIUTO_OFFLINE`). **Local mode is
not changed by this**: the founder's demo keeps today's behaviour, where a bad key fails the first
run with the provider's own error rather than refusing to start. The per-client route
`POST /api/key/check` (`server.py:892`), its `key_check.workspace` rate bucket and
`state.key_http_client` are removed.

### 4.3 Removed from the request path

- `server.KEY_HEADER = "X-OpenAI-Key"` (`server.py:75`) and `_client_key` (`server.py:504`).
- The `api_key` parameter of `Runs.start` (`tenancy.py:601`) and of `_admit` (`tenancy.py:637`);
  `_admit`'s two `no_key` refusals collapse into one, phrased for the operator ("`OPENAI_API_KEY`
  is not set …"), since a booted hosted server always has one.
- The per-run `dataclasses.replace(…, openai_api_key=api_key, …)` (`tenancy.py:142–145`) drops the
  key field and keeps everything else: `data_dir` = the workspace directory, `stealth=False`,
  `stealth_proxies=[]`, `seller_crawl_pages=1`.
- `server.py:1749–1752`, which strips `openai_api_key` from `Settings` in hosted mode, is deleted.
- `/api/session` drops `has_key` (`server.py:769`) — a booted server always has one — and drops
  `budget_eur`, `max_minutes`, `default_n_leads`, `max_n_leads` (§8).
- The transcription route reads the key from settings, as local mode already does.

### 4.4 The browser

`backend/phiuto/ui/start.js` loses `keyPanel`, `keyReportView`, `envKeyPanel`, `KEY_CODE`, and every
`sessionStorage` / `localStorage` key handling; `backend/phiuto/ui/app.js`'s `api()` stops attaching the header.
The "Remember on this device" tick-box goes with it. Nothing key-shaped is ever in the browser again.

## 5. Signup starts the first run

### 5.1 `SignupBody` (`server.py:204`)

```
email, password, website, invite, accept_terms
```

- `website` is **required** and is run through the gateway's own URL policy (`gateway._check_url`)
  at signup: a private or loopback address, a bare word, a non-http(s) scheme or a `DENY_HOSTS`
  entry is refused with a 400 naming the problem — *here*, not ten seconds later inside a run.
- `workspace_name` is removed. The workspace's name is derived from the registrable domain
  (`models.registrable_domain`: `acme.se` → "Acme"); the account page lets the client rename it.
  `control.sign_up` (`control.py:484`) writes `website` into the column that already exists
  (`workspaces.website`, `control.py:66`).

### 5.2 The same request starts run #1

After `sign_up`'s transaction commits and the session cookie is set, the handler calls
`Runs.start(ws_id, website, RunOptions(review=True))` and returns `{run_id}` beside the session.
The browser navigates to `#/run/<id>`.

**Signup must never fail because the run queue is full.** If `_admit` refuses (`at_capacity`,
`workspace_busy`), the account exists, the response carries `run_id: null` and a `run_refused`
reason, and the run screen shows "We'll start reading your site in a minute" with a retry that
calls `POST /api/runs` with the same options. The refusal is not an error to the client.

### 5.3 Terms

The acceptance text (`backend/phiuto/ui/auth.js TERMS_ACCEPTANCE`, `docs/legal/byok-disclosure.md` block 2) is
rewritten. It keeps: acceptance on behalf of the organisation; the processor terms for uploads; the
confirmation that the client may lawfully upload their material; that the version and time are
recorded; that people in public sources are handled per the privacy notice; **and the DRAFT /
not-professionally-reviewed marker.** It loses every sentence about the client's OpenAI key and
OpenAI's terms on key sharing. It gains one sentence: Phiuto reads public pages and uses OpenAI's
API, under Phiuto's own account, to do the work. `hosting.TERMS_VERSION` bumps; the release-blocking
test that pins the version to the text (`test_hosting.py`) is updated with it.

## 6. The confirmation screen

The engine already pauses when `options.review` is set (`engine.py:205`): status
`awaiting_user`, stage `model`, the model emitted as an event, edits accepted through
`POST /api/runs/{id}/approve` with a `review_token` and a 409 `review_stale` guard. **None of that
changes.** What changes is what the browser makes of it.

### 6.1 The screen (`backend/phiuto/ui/run.js reviewPause`, rebuilt)

- Headline: **"Here's what we understood from acme.se."** A one-line note beneath: "Read from
  {n} pages of your site" (`model.pages_read`), and — when a stored model was reused — the existing
  "read the same as on {date}" sentence.
- Three cards, each a sentence built from the model with an inline edit:
  - **What you sell** — `offer.value`, `category.value`, the first three `value_props`.
  - **Who buys it** — `icp.sectors`, the size band from `icp.size_min/size_max`, the
    `buying_group` titles.
  - **Where** — `icp.geographies`. When the site does not say, the existing open-question logic
    already produces "Sweden only — the country you operate from" with its cost-of-default; the
    screen shows it **as a choice the client confirms**, never as a value silently applied.
- One collapsed row, **"Add anything we couldn't see"** → the existing document upload
  (`PUT /api/documents`), a free-text note (→ `RunOptions.brief`), named competitors, a
  do-not-contact list. Every field optional; the row is closed by default.
- One button: **Find companies.** No ceiling, no euro figure, no JSON editor, no playbook on this
  screen. The playbook is still derived and stays under its own tab afterwards.
- Edits are posted as they are today (`body.model` / `body.strategy` with `review_token`); the
  three cards write into the model JSON the server already validates with
  `ProductModel.model_validate`.

### 6.2 The parked run

A run parked at review holds one of `max_runs_per_workspace` and `max_runs_global`. Today's
`PARKED_LIMIT_S = 10 min` (`tenancy.py:78`) releases a parked run **only under global pressure**
(`_release_parked`, `tenancy.py:670`). That stays. Two additions:

- **An approved edit is persisted before the run continues.** Today `engine.py:208–216` writes an
  edited model to the run row only; `seller_models` keeps the *derived* version, and `_stored_model`
  (`understand.py:693`) reads only that. So a release, or a later run, would silently resume from
  the model the client had just corrected. Fix, with precedent: on approve with a model edit, the
  engine calls `store.save_seller_model(key, edited, status="approved")` — a new row, as
  `save_strategy` already writes approved playbooks as new versions. `latest_seller_model`
  (`store.py:1108`) returns the **newest** row for a content key regardless of status, so the
  approved row wins on the next run with no change to `_stored_model`, and a later explicit
  `refresh` (a newer `derived` row) still wins over it. The engine learns the content key from a
  new `Ctx.content_key` field that `derive_product_model` sets. The client's corrections are the
  workspace's model from then on.
- When a parked run is released, the engine closes it as `cancelled` (the existing path,
  `tenancy.py:703`), the ledger event carries `reason="parked_released"`, and the screen says: **"We paused to let another client through — your reading is saved. Press
  Find companies to continue."** Pressing it starts a fresh run with `review=False` and the
  released run's `options_json`; `understand` reuses the approved Product Model at **no model
  cost**, and the plan proceeds from it.
- A parked run older than **24 hours** is released regardless of pressure, with the same message,
  by the sweep that already runs retention. A client can walk away for a day; nothing is lost and
  nothing is paid twice.

## 7. Batches and *Find more*

### 7.1 The register cursor (per-workspace `Store`)

New table in `store.py`, beside `seller_models`:

```sql
CREATE TABLE IF NOT EXISTS register_cursor (
  country TEXT NOT NULL, register TEXT NOT NULL, codes_hash TEXT NOT NULL,
  next_page INTEGER NOT NULL, updated_at TEXT NOT NULL,
  PRIMARY KEY (country, register, codes_hash)
);
```

`Discovery._register_page` (`discover.py:253`, today a per-run dict) is **seeded** from this table
when the discovery is built and **written back** as each page is consumed
(`discover.py:520–527`). `codes_hash` is a hash of the sorted NACE codes the query uses, so a
changed sector starts fresh only where the query is genuinely new and resumes everywhere else.
Isolation by file is preserved: the cursor is the workspace's own.

### 7.2 The delivered set (derived, not stored)

At run start, `tenancy` builds the set of registrable domains of every lead in this workspace's
earlier runs (`runs.result_json`) plus every company in `outcomes`, and passes it into the run as
exclusions through the path that already carries the customers list. A company already delivered
is **never re-qualified on Phiuto's bill**, and never shown twice. The universe count is unaffected
(it is a register total); "checked so far" counts delivered leads.

### 7.3 The batch

`Settings.default_n_leads` (`config.py:109`, today 10) becomes **the batch**, default **25**, from
`PHIUTO_N_LEADS`. `max_n_leads` (50) stays as the operator's hard ceiling. The client's `n_leads`
disappears from the UI, and `clamp_options` ignores it if a client sends it.

### 7.4 *Find more*

On the leads screen: **"2,140 companies match in SE, NO and FI · 25 checked · Find 25 more."**
The count comes from `Discovery.register_total` and the per-country split from `coverage()`,
both already surfaced through `universe_note()` (`discover.py:449`); uncovered countries keep
their Wikidata caveat. The button posts `POST /api/runs` with `review=False` **and the previous
run's `options_json`**. That second part is load-bearing: `strategy.content_key`
(`strategy.py:2138`) hashes the site text, `geographies`, `brief`, `capacity_per_week` and
`competitors` — the very fields the confirmation screen can set — so a *Find more* that sent
fresh defaults would miss the key and re-derive the model on Phiuto's bill. Sending the approved
options (and the approved model now being the stored one, §6.2) makes the reuse exact. The server
does this itself: the client's *Find more* carries no options, and the handler copies them from
the workspace's latest completed run. Same admission rules. When every register's cursor has
reached its end for the current query, the button reads **"That's everyone in the register"** and
stays disabled until the model changes.

### 7.5 Discovery order

Unchanged: registers → self-hosted SearXNG → job ads, exhausted first (ADR-0010, ADR-0012), with
yesterday's `_RESOLVE_SEARCH_SHARE` reservation keeping half the free budget for signal research.
`PHIUTO_PAID_SEARCH` (`fallback | always | never`, default `fallback`) is unchanged and is now an
operator's cost lever: `never` makes discovery itself €0. `thorough` (OpenAI's long-running
agentic search) leaves `RunOptions` for the client and becomes an operator-only setting.

## 8. What the client never sees

Removed from every client-facing screen and **ignored by `clamp_options`** when sent:
`budget_eur`, `max_minutes`, `n_leads`, `thorough`, the strategy mode. They are operator settings:

| Setting | Source | Default |
|---|---|---|
| Per-run ceiling | `PHIUTO_BUDGET_EUR`, capped by `PHIUTO_MAX_BUDGET_EUR` | €4 / €25 |
| Per-run wall clock | `PHIUTO_MAX_MINUTES`, capped by `PHIUTO_MAX_RUN_MINUTES` | 20 / 45 min |
| Batch | `PHIUTO_N_LEADS`, capped by `max_n_leads` | 25 / 50 |
| Runs per workspace per day | `PHIUTO_RUNS_PER_DAY` | 20 |
| Playbook mode | none — the client's picker is removed and `strategy.choose_mode`'s `auto` applies; an operator override is a follow-up (§11) | `auto` |
| Paid search rung | `PHIUTO_PAID_SEARCH` | `fallback` |

**Honest limit:** in hosted mode these are **service-wide**. `clamp_options` (`tenancy.py:157`)
reads a per-workspace ceiling only in local mode; the `workspaces.profile_json` column exists but
nothing sets it. A per-workspace override (`admin limits <ws> --batch --budget`) is a named
follow-up (§11), not part of A.

The ledger, per-run spend and token counts stay in the data — for the operator, through the
`admin` CLI and the audit log — and leave every client screen. **The client sees counts, never
euros.** `backend/phiuto/ui/start.js`'s `STRATEGY_MODES`, the budget and minutes inputs, and `run.js`'s "€ is this
run's hard ceiling … your OpenAI dashboard is the record" line are removed.

## 9. Legal and documentation

- **ADR-0013 — "Phiuto's own key; the client pays nothing."** Records the decisions in §1's table;
  supersedes ADR-0011 **decision 3** entirely and the key-related sentences of decisions **1**
  (the key from `backend/.env` is now both modes), **6** (a run no longer carries a client key),
  **9** ("on your key" in the playbook's cost language) and **10** (`store=false` is now on Phiuto's
  account; the background exception stands). ADR-0011 gets the supersession banner 0009 and 0010
  carry. ADR-0013 states, as an **open reviewer question and not a conclusion**, that Phiuto's own
  OpenAI account now processes prospects' public data, which changes the controller/processor
  analysis the drafts were written against.
- `docs/legal/byok-disclosure.md` → marked **withdrawn** at the top, kept for the record, its blocks
  no longer rendered anywhere.
- `processor-terms.DRAFT.md`: §2 *Details of the processing* (OpenAI under Phiuto's account),
  §5 *Sub-processors* (OpenAI is Phiuto's sub-processor for all model calls, not the client's own
  provider), §14 *Acceptance* (the new text). `privacy-notice.DRAFT.md`: A.1 (nothing key-shaped
  is held), A.4 (OpenAI as our processor), B.4 (recipients). E6: §12 *The processor flow* and §13
  *Recipients* amended; the change added to §16's reviewer questions. Every document keeps its
  DRAFT marker; none claims a review that has not happened.
- `2026-09-21-hosted-byok-product-design.md` gets a superseded banner pointing here. `backend/README.md`,
  `backend/DEPLOY.md` (the secret sequence gains `OPENAI_API_KEY`; the "NEVER set it" comment in
  `fly.toml` inverts), `AGENTS.md`, `.claude/CLAUDE.md`, root `README.md`: BYOK sentences replaced.
- `identity/12–14` remain the authority; this is a departure recorded per the repo's rule.

## 10. Testing and verification

**Deleted:** `tests/test_byok.py`; the key-panel and `/api/key/check` tests; "hosted refuses
`OPENAI_API_KEY`" (`test_hosting.py`, inverted to *requires*); every `X-OpenAI-Key` header in
`test_golden_hosted.py` and `test_api_hosted.py` fixtures.

**New — each written first and watched to fail:**
- Hosted refuses to boot without a key; boots with `OPENAI_ORG_ID` set; still refuses `OPENAI_LOG`,
  `Https_Proxy`, `PHIUTO_STEALTH`.
- Startup key check refuses boot on `invalid_key` / `no_credit`; is skipped under `PHIUTO_OFFLINE`.
- Signup with a website creates the workspace with `website` set and starts a run with
  `review=True`; a private-address website is refused at signup; signup still succeeds when
  `_admit` refuses, with `run_id: null` and `run_refused`.
- Approve with card edits changes the model the plan reads.
- Cursor: two consecutive runs consume register pages 0 and 1 with no overlap; a changed
  `codes_hash` starts at 0 for the new query only.
- Delivered set: a domain in run 1's result never appears among run 2's candidates.
- An approved model edit is stored as `status="approved"` and is what the next run reuses — the
  corrected value, not the derived one, and no `product.model` LLM call (`reused="product_model"`
  event).
- Parked release closes the run `cancelled` with a ledger event `reason="parked_released"`; the
  next run reuses the approved model at no model cost. A parked run older than 24 h is released
  by the sweep even on a quiet service.
- *Find more* copies the previous run's `options_json`; a run started that way has the same
  `content_key` as its predecessor (asserted directly), so the model is reused.
- `clamp_options` ignores client-sent `budget_eur`, `max_minutes`, `n_leads`, `thorough`.
- `TERMS_VERSION` bump against the new acceptance text (the release-blocking test exists).
- `/api/session` carries no key or money fields.

**Gate unchanged:** `cd backend && uv run pytest` — offline, no key, no network. The frontend gate
is untouched because `frontend/` is untouched.

**Browser pass**, against the offline fixture web with Playwright: invite → signup → "reading your
site" → confirmation → edit one card → *Find companies* → leads → *Find more* → the second batch
excludes the first. Yesterday's record is that three defects in this UI were invisible to tests and
to a diff; this pass is the gate for the journey, not the suite.

## 11. What this does not settle

- **B and C** (§1): the Vercel backend and the client app on `phiuto.com/app`. B opens as a spike.
- **Per-workspace limits in hosted mode** (§8): service-wide only in A. The same follow-up would
  give the operator a playbook-mode override, which has no setting today.
- **E6 professional review** — still not done; still blocks a first client (ADR-0009's trigger,
  ADR-0011's "what this does not settle"). The controller/processor question is now *different*,
  not resolved.
- **Never run live** — no latency, cost or hit-rate figure in this document was measured.
- **Scheduled or monitored runs** would need the key while nobody is watching; with Phiuto's own
  key that is no longer a vault question, but it is still a caps-and-abuse question. Not in A.
- **DNS rebinding** in the gateway remains an open residual risk (documented 2026-09-23).

## 12. Departures, for ADR-0013

| From | Departure | Why |
|---|---|---|
| ADR-0011 d.3 | The client's key is gone; Phiuto's key from the environment in both modes | The founder's decision: Phiuto pays; the client supplies a website and nothing else |
| ADR-0011 d.1, 6, 9, 10 | Key-related sentences superseded | Follow from the above |
| `identity/12` (client-supplied credentials) | None supplied | Same |
| `hosting._OPENAI_ENV` | `OPENAI_ORG_ID`, `OPENAI_PROJECT_ID` allowed | They now attribute Phiuto's own spend correctly |
| Spec 2026-09-21 §7 (key panel) | Removed | Nothing key-shaped in the browser |
| Client-visible run options | `budget_eur`, `max_minutes`, `n_leads`, `thorough`, strategy mode become operator-only | "The client only focuses on their selling point" |
| `Settings.default_n_leads` semantics | From "how many leads" to "the batch" | Batches, more on request |
| Per-run register paging | Per-workspace cursor | *Find more* must continue, not repeat |

## 13. File map

For the implementation plan — which files each area owns, so parallel work cannot collide:

| Area | Files |
|---|---|
| Key & modes | `hosting.py`, `keycheck.py` (startup call site in `server.py` lifespan), `tenancy.py` (`start`, `_admit`, per-run settings), `server.py` (header, `_client_key`, `/api/key/check`, `/api/session`, lifespan), `llm.py` (no change expected), `tests/test_hosting.py`, `tests/test_keycheck.py`, `tests/test_tenancy.py` |
| Signup | `server.py` (`SignupBody`, signup route), `control.py` (`sign_up`), `auth.py` (if the session response changes), `backend/phiuto/ui/auth.js`, `tests/test_api_hosted.py`, `tests/test_auth.py`, `tests/test_control.py` |
| Confirmation | `backend/phiuto/ui/run.js`, `backend/phiuto/ui/app.css`, `tenancy.py` (parked release + 24 h rule), `engine.py` (persist the approved edit; release reason), `understand.py` (`_stored_model` prefers `approved`), `store.py` (`latest_seller_model` by status — exists), `tests/test_lifecycle.py`, `tests/test_understand_documents.py` |
| Batches | `store.py` (cursor table + migration), `discover.py` (seed/write-back), `tenancy.py` (delivered set), `config.py` (`PHIUTO_N_LEADS`), `backend/phiuto/ui/run.js` (universe line, *Find more*), `tests/test_discover.py`, `tests/test_store_hosted.py`, `tests/test_golden_hosted.py` |
| Operator-only options | `tenancy.py` (`clamp_options`), `models.py` (`RunOptions.thorough` removal for clients), `backend/phiuto/ui/start.js`, `__main__.py` (no new command in A) |
| Docs & legal | `docs/adr/0013-*.md` (new), `docs/adr/0011-*.md` (banner), `docs/adr/README.md`, `docs/legal/*`, `docs/superpowers/specs/2026-09-21-*.md` (banner), `backend/README.md`, `backend/DEPLOY.md`, `backend/deploy/fly.toml`, `backend/deploy/hosted.env.example`, `AGENTS.md`, `.claude/CLAUDE.md`, `README.md` |
| Removed | `tests/test_byok.py`; `backend/phiuto/ui/start.js` key panel; `docs/legal/byok-disclosure.md` (withdrawn, not deleted) |
