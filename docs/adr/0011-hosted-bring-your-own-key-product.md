# ADR-0011 — The hosted product: one workspace per client, the client's own OpenAI key, never stored

**Status:** Accepted — built, **not yet run for a real client** (see "What this does not settle")
**Decided:** 2026-09-21

> **Update 2026-12-26:** what an erasure looks for in stored text and what its index entry holds against later text were
> two rules, and differed: an address written without accents came back with the next search, and "any few letters" as
> a case ending took a neighbour with a longer surname (Anna Lindberg for the erased Anna Lind). They are one rule now.
> An entry is made from the letters of the name as an address runs them together, so it is still one entry a person,
> which `admin erasures` lists and `admin unerase` lifts; entries filed before are still asked about as they were filed.
> A company's name in place of its web address is refused: it used to answer "Erased." and block nobody.

> **Update 2026-12-25:** an erasure changed in four ways. A name is matched from a word's start to its end, and a
> one-word name only as a whole word. It reaches the saved default run options, which "What erasure does not reach"
> below says it does not. The global index is written before the workspace is rewritten, not after. And it is noted as
> started (hash and domain) until it has finished, so one that died is reported and can be filed again.

> **Update 2026-12-25:** the review token of decision 9 did not by itself keep an erased person out: the server held its
> own copies from before a pause and wrote them after it. What a run read before a pause now comes from the store again
> before it is used or written (the run's row, and the stored Product Model version it was built on), and a run saves no
> approved Product Model once a document it was read from has been deleted.

> **Update 2026-12-25:** clients no longer bring an OpenAI key, so decision 3, the key sentences of decisions 1, 2, 6, 8
> and 9, and "the client's" project in decision 10 describe the past
> ([the key design](../superpowers/specs/2026-09-23-phiuto-key-zero-cost-client-design.md), sections 4 and 5.3). Every
> run uses the operator's `OPENAI_API_KEY` in both modes, hosted mode refuses to boot without it, no route takes a key
> from a request and the browser UI neither asks for one nor keeps one. The sign-up acceptance text says so
> (`TERMS_VERSION` `2026-12-25-draft`).

> **Update 2026-12-25:** the site spider of decision 7 no longer exists in any mode: the gateway is the one way a page is
> fetched ([ADR-0027](0027-polite-fetching-and-ai-use-preferences.md), third review).

> **Update 2026-12-25:** of decision 5's rate limits, the sign-in scopes still refuse new keys when full. Sign-up and
> password reset now forget their oldest bucket instead, as the public scopes do: each takes a 256-bit token, so a
> fresh allowance buys no guess, and refusing let whoever rotates addresses close both to everyone.

> **Update 2026-12-26:** a workspace holds no Scrapling adaptive store any more (decision 2): page layouts are not
> remembered in any mode ([ADR-0009](0009-local-single-key-demo-backend.md)), and a store an earlier version left is
> deleted when its workspace is opened.

**Review trigger:** any of — (1) a feature that needs the client's key while the client is away
(scheduled or monitored runs): that is the moment decision 3 stops fitting and a server-side vault,
and therefore the `cryptography` dependency, has to be decided; (2) a second application instance,
or a run that must survive a deploy: decisions 2 and 6 assume exactly one process; (3) the E6
reviewer's answer on who is controller and who is processor when prospects' public data passes
through the *client's* OpenAI account — if the answer is not the draft position in
`docs/legal/`, decisions 3 and 9 are reopened; (4) more than a handful of workspaces on one host, or
a client who needs an SLA: per-tenant SQLite files were chosen for isolation, not for scale.

## Context

`ADR-0009` built a local demo and named its own expiry: "the first run for a seller who is not us".
On 2026-09-21 the founder asked for exactly that — a product "deployable and usable for external
clients", where the client supplies **their OpenAI API key and their website**, may **upload
documents**, and the agents produce **a go-to-market strategy and the lead search**. At that moment
ADR-0009's decisions 1 (SQLite), 2 (OpenAI only) and 6 (one tenant, no auth) stopped being demo
conveniences.

Two constraints shaped everything below and neither was negotiable on the day:

- **No new Python dependency.** `backend/pyproject.toml` and `backend/uv.lock` are HARD STOP paths
  (ADR-0008) and no approval was available. So there was no `cryptography`, no `python-multipart`,
  no `itsdangerous`, no PDF library. What could be used: the standard library (`hashlib.scrypt`,
  `hmac`, `secrets`, `sqlite3`, `zipfile`, `csv`) and what was already locked (`openai`, `fastapi`,
  `pydantic`, `httpx`, `lxml`, `scrapling`).
- **A second session was rebuilding the lead-search pipeline in the same working tree** (ADR-0010,
  ADR-0012). This build therefore integrates through files it owns — `understand.py`, `store.py`,
  `deliver.py`, `server.py` and new modules — and touched the shared engine with one small hook.

The full design is `docs/superpowers/specs/2026-09-21-hosted-byok-product-design.md`. This record is
the list of decisions in it that a competent person could have taken differently.

## Decision

1. **Two modes, one code path.** `PHIUTO_MODE=local` (default) is ADR-0009's demo, unchanged for its
   user: loopback only, no login, key from `backend/.env`, the existing `var/phiuto.sqlite3`.
   `PHIUTO_MODE=hosted` adds accounts, workspaces, the client's key and the internet-facing guards.
   Every request resolves to a principal; in local mode it is synthetic. **Hosted mode refuses to
   boot when misconfigured** — no secret, no `https://` public URL, evasion switches set, or
   `OPENAI_API_KEY` (or any other variable the OpenAI SDK reads by itself, `OPENAI_LOG` included)
   or an HTTP proxy variable (httpx trusts the environment too) present in the environment: a
   client's run must never be able to bill, be routed by, or be logged by the operator. A **live**
   hosted server also refuses without `PHIUTO_TERMS_URL` and `PHIUTO_PRIVACY_URL`: the sign-up screen
   links a client to the processor terms and the privacy notice before the account exists, so an
   operator cannot take a client's data without having published what happens to it.
2. **Isolation is by file, not by column.** One directory per workspace holds its SQLite database,
   its Scrapling adaptive store and its pending uploads; a separate control-plane database holds
   accounts, sessions, invites, an audit log and the global erasure index. The engine was not edited
   for this: each run gets `dataclasses.replace(settings, data_dir=<workspace dir>,
   openai_api_key=<client key>, …)` and a fresh `Engine`. Deleting a workspace is deleting a directory.
   The Swedish register index (ADR-0012) is company data and is deliberately **shared**, not
   per-workspace.
3. **The client's OpenAI key is never stored.** The browser keeps it (`sessionStorage`, or
   `localStorage` when the client asks) and sends it in a request header on the three calls that need
   it; the server holds it in memory for the life of one run. It is not in SQLite, the ledger, logs,
   backups, or an error message — every string that is persisted or logged passes a redaction
   function, `Settings` no longer prints it, and validation errors never echo input.
4. **Accounts from the standard library.** `scrypt` password hashes on a small dedicated thread pool;
   opaque session tokens stored only as an HMAC; a `__Host-` cookie; sliding expiry with an absolute
   lifetime; invite-only sign-up by default; **no e-mail is ever sent** — invites and password resets
   are links the operator mints with the CLI. There is no admin web surface at all.
5. **Request guards replace "loopback only".** A host allow-list; a custom header plus `Origin` /
   `Sec-Fetch-Site` checks on every state-changing request (no CORS is ever granted); strict security
   headers; per-scope rate limits that fail closed; the workspace comes from the session and from
   nowhere else, and someone else's id is a 404.
6. **Runs are supervised, capped, and honest about restarts.** One live run per workspace and a
   global cap (one Chromium per run is a memory decision), a daily limit, client-supplied ceilings
   clamped — including non-finite numbers, which used to switch the "hard" budget ceiling off. A run
   that is alive when the process stops becomes `interrupted`: its partial result stays, its stream
   ends, and the client runs it again. There is no queue; at the cap the answer is a plain 429.
7. **Egress.** Hosted mode never uses the site spider, which fetches outside the gateway and would
   follow an attacker-chosen sub-domain to a metadata address; the gateway-policed fetch path reads
   the seller's site instead. One definition of "a public address" serves the gateway and the browser
   route guard (it now also refuses NAT64 forms and multicast). Evasion (`PHIUTO_STEALTH`) is
   unreachable. **DNS rebinding is an open residual risk, not a mitigated one.** Nothing in the
   engine pins the resolved IP — not in local mode and not in hosted mode — so the address the
   gateway checked and the address the HTTP client connects to can differ (`gateway.py` says so in
   its own words). The deployment *narrows* it at the network layer with firewall rules dropping
   container egress to private, link-local and loopback ranges; that is an operator step on a host
   the operator controls (`DEPLOY.md` step 9, whose residual risk 4 lists what those rules do not
   cover), it has never been exercised against real container traffic on a real Docker host, and on
   the untested Fly alternative there is no such layer at all. Pinning the resolved IP is the fix
   and has not been written. Chromium's renderer sandbox is turned on where the host can supply the
   seccomp profile it needs.
   **Amendment 2026-09-29 (the pinning has been written).** Every page fetch (curl and Chromium), the
   `robots.txt` read and the seller-site spider now connect through a per-run in-process proxy
   (`phiuto/egress.py`) that resolves each name once, requires every answer to be public and on port 80/443, and
   connects to exactly that answer; name resolution has its own bounded pool (`phiuto/resolve.py`). The
   residual risk above is closed for those paths; it stays true of the process's fixed-host clients (OpenAI, the
   register download), whose destinations are configuration. The firewall is now the second layer, not the only one.
8. **Documents are read locally; only PDFs go to the model.** Uploads are a raw request body with a
   running byte cap (no multipart parser exists). Office files and lists are parsed with
   `zipfile` + a hardened `lxml` parser under zip-bomb and entity guards. A PDF has no local parser,
   so its text is one model transcription on the client's key, passed inline so nothing stays in the
   Files API. **What is kept is reduced text, not the file:** lists keep company columns only, the
   original is discarded after extraction — except a PDF awaiting transcription — and a PDF is
   refused for list kinds because it cannot be reduced before it is read. A document enters the
   engine as a pseudo-page, so the same verbatim-quote gate decides what counts as "stated"; its
   evidence can never corroborate a person.
9. **The go-to-market playbook is code-orchestrated and grounded.** Segments, then three parallel
   specialists (market and triggers, competitive alternatives, buyers and local-language titles) that
   may only cite pages opened through our gateway, then a grounding gate and lint in code, one critic
   pass that may only flag, and a synthesis. Models never emit a score. Ungrounded claims about named
   competitors are dropped, not softened. It has its own spend ceiling — a quarter of the run budget,
   at most one euro — and degrades to a single call or to nothing rather than failing a run. It
   reaches the search by enriching the Product Model, so the discovery ladder improves without being
   edited; approved playbooks are versioned per workspace and reused, and each wave's verified list
   pages and queries are handed to the free tiers before anything is spent on the client's key.
   **An approval binds to the copy it was made from.** Approving with an edit carries a token derived
   from the stored model and playbook; a stale one is refused. Without that, a browser tab opened
   before an erasure could write the erased person back as the seller's own edit, into a version
   every later run reuses.
10. **Less is left at OpenAI — with two exceptions a client is told about, not two silences.**
    Requests are sent with `store=false`, an output ceiling and a hashed end-user identifier. The
    exceptions: **(a)** the tool loop replays its own transcript instead of relying on stored
    conversation state, and falls back to stored state for the rest of a run if an account refuses
    that; **(b)** the opt-in thorough search (`deep_search`) runs in **background mode**, and a
    background response is read back by id after it completes — only a *stored* response can be
    retrieved, an unstored one answers 404 for ever — so that one request is sent with
    **`store=true`** (`llm.py`). In both cases what is retained is retained **in the key owner's own
    OpenAI project — the client's, never the operator's**, since it is their key — under OpenAI's
    retention for stored responses (at least 30 days by default, until they delete it), not merely
    for the polling window. Phiuto can neither shorten nor check it. The cost meter now prices cache
    writes, the long-context surcharge and the pro models — it guards a client's money, so it may
    run high and never low.
11. **Erasure suppresses globally; retention is swept.** Erasing a person tombstones them in the
    caller's workspace, purges that company's cached pages, and records a peppered hash in the
    control plane so no workspace collects them again. A cached page body is kept **2 days** — long
    enough for a retry, short of any second use, because nothing reads one after the run that fetched
    it; a cached *register* answer is company data and keeps its own week. Erasure matches a name
    written with HTML entities or split by markup, and drops a cached page the moment a run
    recognises an erased person on it. A workspace can export and delete itself.
12. **Deployment is one container behind Caddy on a host the operator controls, in the EU.** Images
    pinned by digest, a non-root read-only container, all capabilities dropped but the one Chromium's
    sandbox needs, SearXNG (ADR-0010) on the private network only, a weekly register sync (ADR-0012)
    as a sidecar, backups through SQLite's backup API (a file copy of a WAL database is empty).

## Alternatives considered

**A server-side encrypted key vault** — the ordinary SaaS answer, and what scheduled runs will need.
It lost because no vetted cipher is installable under the dependency freeze, and the two ways around
that are both worse than not storing the key: a home-made construction from HMAC primitives (sound
on paper, exactly what every review rightly rejects), or plaintext. Holding the key in server memory
per *session* was also weighed; it loses the key on every deploy, and the browser-held form gives the
same guarantee with a better experience. The seam for a vault is one parameter of the run supervisor.

**Postgres with row-level security, per `identity/12`.** It remains the target. It lost here for the
same reason as in ADR-0009 — a service, a driver and a connection string — and because at this size
a file per tenant is the *stronger* isolation: a forgotten `WHERE` cannot leak across files.

**One SQLite database with a `workspace_id` column.** Less plumbing. It lost on the failure mode:
every one of the store's queries would become a place where one missing filter shows a client
another client's prospects, and erasure and deletion would become row surgery instead of `rmdir`.

**A hosted identity provider.** Lost to the product contract (the client brings a key and a URL —
not a second account) and to the freeze (no JWT or OAuth library is locked).

**E-mailed invitations and password resets.** Lost because sending mail is a second credential and a
second sub-processor. The operator-minted link is clumsier and has nothing to leak.

**`python-multipart`, a PDF library, OpenAI's vector stores.** The first two are dependencies. The
third was the README's own suggestion for uploaded decks; it lost on four facts read from the live
documentation: those endpoints keep data until deleted and are not eligible for zero retention, its
citations carry no text span to ground against, it cannot ingest a customer list, and the file-input
path truncates spreadsheets at a thousand rows.

**An LLM orchestrator, or a debate between agents, for the playbook.** Lost to evidence and to cost:
the sub-tasks of a go-to-market playbook are known in advance, multi-agent debate rarely beats one
strong pass, and self-correction without external feedback degrades. Code does the fan-out; the
critic is fed the grounding report, not its own opinion.

**A managed platform (Render, Railway).** Simpler to operate. They lost because neither exposes the
seccomp profile and capability that Chromium's sandbox needs, so untrusted pages would be rendered
unsandboxed next to clients' keys. Fly is documented as an untested alternative.

**A run queue.** Lost to honesty about restarts: a queued run still dies with the process, and a
queue that silently empties on deploy is worse than a refusal the client can see.

**Wiring the marketing site to this API.** Still rejected, for ADR-0002's reasons.

## Consequences

**What this buys.** A client can sign up with an invite, paste a key that is never stored, upload
what they have, approve a playbook before money is spent, and get leads whose every claim links to a
page — on a host the operator controls, with another client's data physically elsewhere.

**Departures from `identity/` this record owns:** OpenAI-only on the tenant's key instead of "Claude
primary"; the model provider's DPA is held by the *client*; a tenant-held secret and client accounts
before Phase 2; SQLite files instead of Postgres + RLS; rate limits and the run envelope vary with
each client's key; model cost moves to the client; eight new model seams beyond `identity/12` R5's
list (`doc.transcribe`, `strategy.segments`, `.market`, `.rivals`, `.buyers`, `.critic`,
`.synthesis`, `.lite`); evasion unreachable when hosted; geography beyond the Nordics is possible.
The identity documents have not been amended; that is the founder's edit to make.

## What this does not settle

- **E6 does not exist as a reviewed document.** `docs/legal/` holds drafts that describe truthfully
  what the product does with data; `identity/08` requires a professional to have read the assessment
  **before the first external run**. The processor terms, a legal read of OpenAI's terms on a
  customer handing its key to a hosted third party (those pages could not be fetched), and the
  geography decision are in the same state. None of this is engineering and all of it blocks.
- **Nothing here has run against the live internet or a real key.** Every behaviour is verified
  against the real OpenAI SDK through a fake HTTP layer, real Chromium against a local server, and a
  synthetic corpus. No latency, cost or hit-rate is known. The first supervised live run is the first
  measurement — of the playbook's spend, of PDF transcription fidelity, and of whether the stateless
  tool loop is accepted by the API.
- **`PHIUTO_LINKEDIN_LOOKUP` defaults to on** (ADR-0012), also in hosted mode, while the E6 draft's
  question about that field is unanswered. Whether hosted mode should default it off until the
  review is a founder decision.
- **How far one client's erasure reaches.** Built: an erasure through any workspace suppresses the
  person in every workspace (`identity/12:349` requires it), bounded to 50 erasures per workspace a
  day, with per-workspace counts in the audit log. The cost of that rule is that one client can stop
  another client's search from finding a person. The alternatives — write the global hash only when
  the erasure matched something in the caller's own workspace, and route every other request
  through the operator's `admin erase` — trade that for a slower path for the person asking. A
  founder decision, ideally with the E6 reviewer.

  > **Update 2026-09-23 — a deliberate departure from `identity/12:349`.** `12`'s data-residency
  > table requires the erasure index to be *"Shared, peppered hashes only, no values, **no tenant
  > attribution**"*. It no longer is: `erasure_global` carries a `workspace_id` beside the hash and
  > the timestamp — empty for the operator's own `admin erase`, which belongs to no workspace, and
  > written `INSERT OR IGNORE` so the row keeps the **first** asker and a later workspace cannot
  > take an existing suppression over. A control database written before the column exists is
  > migrated in place, its old rows attributed to nobody, which is what was in fact recorded.
  >
  > **Why, against the authority.** The cost this bullet already names was worse than it reads.
  > With no attribution, one tenant could file suppressions that blank every other tenant's results
  > **permanently, with no record of who filed them and no path to remove one** — the index was
  > insert-only and anonymous, so an accidental or malicious erasure was indistinguishable from a
  > legitimate one and unreversible. Attribution is what makes it accountable and reversible:
  > `ControlPlane.list_erasures()` shows what the index suppresses, who asked and when;
  > `erasure_source()` answers it for a single hash; `remove_erasure_hash()` lifts the index entry
  > and audits the lift against the workspace the row belonged to, so that client's own audit shows
  > what happened to their request. Lifting touches the shared index only — what a workspace already
  > tombstoned stays tombstoned; what it unblocks is *re-collection* in the workspaces that never
  > asked, which is exactly the harm an unaccountable insertion does. The operator command for
  > listing and lifting suppressions is the surface over those three calls.
  >
  > **What is given up** is real, and is what `12:349` was protecting: the shared index now records
  > that *some* workspace asked about *some* peppered hash. It still holds no name, no value and no
  > pepper — the hashes identify nobody without the derived pepper — but it is tenant attribution
  > in a table `12` said would carry none. Recorded here as a founder-visible decision, not an
  > oversight; `identity/12` has not been amended, and that is the founder's edit to make.
- **Sign-up tells an invitation holder whether an address already has an account** (`409
  email_taken`), because the spec keeps the invitation usable after that answer. A generic answer
  would hide it at the cost of a client not knowing why sign-up failed. A founder decision.
- **What erasure does not reach.** A workspace's saved default run options (a default brief or
  target list could name a person) and the container logs. The E6 draft decides only documents and
  playbooks. A decision for the E6 review.
- **Residual risks accepted in writing:** the Chromium binary is downloaded at image build outside
  the lockfile and outside the repo's guard; DNS rebinding is never closed — the engine pins no
  resolved IP in either mode, and the deployment's egress rules only narrow it, where an operator
  applied them; one
  host is one point of failure with the stated backup interval as its data-loss window; a restore can
  resurrect erased people unless erasures are re-applied, which the operator guide prescribes;
  rotating `PHIUTO_SECRET` without listing the old one in `PHIUTO_SECRET_PREVIOUS` voids the erasure
  index.

## Key files

| Path | Why it matters here |
|---|---|
| [`../superpowers/specs/2026-09-21-hosted-byok-product-design.md`](../superpowers/specs/2026-09-21-hosted-byok-product-design.md) | The design this record decides; interfaces, routes, tests |
| [`../../backend/phiuto/hosting.py`](../../backend/phiuto/hosting.py) | Decision 1: the modes, and every reason hosted mode refuses to boot |
| [`../../backend/phiuto/tenancy.py`](../../backend/phiuto/tenancy.py) | Decisions 2, 3 and 6: per-workspace directories, the per-run settings copy, the run supervisor |
| [`../../backend/phiuto/control.py`](../../backend/phiuto/control.py), [`auth.py`](../../backend/phiuto/auth.py) | Decisions 4 and 5 |
| [`../../backend/phiuto/redact.py`](../../backend/phiuto/redact.py), [`keycheck.py`](../../backend/phiuto/keycheck.py) | Decision 3: the last line against a leaked key; the key preflight |
| [`../../backend/phiuto/documents.py`](../../backend/phiuto/documents.py) | Decision 8 |
| [`../../backend/phiuto/strategy.py`](../../backend/phiuto/strategy.py) | Decision 9 |
| [`../../backend/phiuto/llm.py`](../../backend/phiuto/llm.py) | Decision 10 |
| [`../../backend/DEPLOY.md`](../../backend/DEPLOY.md), [`../../backend/deploy/`](../../backend/deploy/) | Decision 12, and the residual risks an operator inherits |
| [`../legal/`](../legal/) | The drafts a professional must review before the first external client |
| [`0009-local-single-key-demo-backend.md`](0009-local-single-key-demo-backend.md) | The record whose review trigger this is |
