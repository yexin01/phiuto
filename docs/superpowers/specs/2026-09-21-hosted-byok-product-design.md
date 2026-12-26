# Hosted Phiuto — bring-your-own-key product design

**Date:** 2026-09-21 · **Status:** in build · **Supersedes nothing**; extends `docs/adr/0009`.
**Authority it answers to:** `identity/01`, `02`, `03`, `08`, `12`, `13`, `14`. Where this design
departs from them the departure is listed in §12 and recorded in the ADR that ships with it.

> **Update 2026-12-25:** the acceptable-use rule of §7 is applied wherever a brief enters, not to the start's brief
> alone: the brief and persona titles of a signed-in start, the offer and roles of a public one, and the brief, offer
> and job titles a client types at a review pause.

> **Update 2026-12-26:** nothing about a page's layout is kept any more, so the `adaptive.sqlite3`, the "Scrapling
> adaptive store" and the layout fingerprints named below no longer exist, and an erasure has none to clear.

> **Update 2026-12-26:** "talent sourcing" is no longer in the §7 list: it names a function, not a request. An offer
> says what somebody sells, so it is held only to the phrases that ask for people to hire or to recruit for the
> client; a brief and the job titles to reach are held to the whole list.

## 1. The ask

The founder's words: a product "deployable and usable for external clients", where the client
supplies **their OpenAI API key and their website**, may **upload documents**, and the agents
produce **the best go-to-market strategy and lead search** for them.

`docs/adr/0009`'s review trigger is exactly this event — "the first run for a seller who is not
us". Its decisions 1 (SQLite), 2 (OpenAI only) and 6 (one tenant, no auth) stop being demo
conveniences. This design is the successor decision.

### Non-negotiable constraints

1. **No new Python dependency.** `backend/pyproject.toml` and `backend/uv.lock` are HARD STOP
   paths and no approval is available. There is therefore **no** `cryptography`, **no**
   `python-multipart`, **no** `itsdangerous`, **no** PDF library. Available: stdlib (`hashlib.scrypt`,
   `hmac`, `secrets`, `sqlite3`, `zipfile`, `csv`), `openai` 2.54, `fastapi` 0.141 / `starlette` 1.6,
   `pydantic` 2.13, `httpx`, `lxml`, `scrapling` 0.4.15 (+ Playwright Chromium).
2. **No new npm dependency, no edits under `frontend/`.** The product UI stays the framework-free
   `backend/phiuto/ui/`. The marketing site is untouched (ADR-0002).
3. **Never commit, never branch.** The founder lands history.
4. **Never run the engine against the live internet or a real key** during the build. Offline
   fixtures and mocked HTTP only. No live latency, cost or hit-rate is ever stated.
5. **A concurrent session owns the lead-search pipeline** (see §2). This build does not edit its
   files except through the small anchored hooks in §11, applied last.
6. Everything `docs/adr/0009` lists as "not reduced" stays: grounding on every extracted value,
   observed-never-derived contact routes, three-dial confidence, the visible rejected set, hard
   budget and wall-clock ceilings, explicit termination, the gateway's SSRF rules, a synthetic
   corpus in git. **Evasion stays off**, and in hosted mode it is unreachable (§5.6).

## 2. Coordination boundary (2026-09-21)

Session `11be81f3…` was started one minute after this one with the task "review the search
pipeline … lowest client cost … implement". It is actively writing:

`apiclient.py · websearch.py · registers.py · discover.py · research.py · schemas.py · config.py ·
context.py · llm.py · engine.py · plan.py · qualify.py · signals.py · people.py · models.py` and
their tests, under a `docs/adr/0010` it will write. **Those files are theirs.** Search-quality work
(universe recall, directory harvesting, criteria worklist) is *their* scope and is dropped here.

**This build owns:** new modules `hosting.py`, `control.py`, `auth.py`, `tenancy.py`, `keycheck.py`,
`documents.py`, `strategy.py`, `redact.py`; and existing `server.py`, `store.py`, `__main__.py`,
`understand.py`, `deliver.py`, `offline.py`, `gateway.py`/`scraping.py`/`crawl.py` (security fixes
only), `ui/*`, `tests/conftest.py`, new test files, `backend/Dockerfile*`, `backend/deploy/*`,
`backend/README.md`, `backend/.env.example`, `docs/adr/0011-*`, `docs/legal/*`.

Rules for every agent working on this build:

- Write repo files with the **Write/Edit tools**, never a Bash heredoc — the file-claim hook and the
  HARD STOP audit only see tool writes.
- Never edit a file in the "theirs" list. If a change there seems necessary, stop and report it.
- Re-read any file immediately before editing it; another session may have changed it.
- Design so the contended files need nothing: integrate through `understand.py`, `store.py`,
  `deliver.py`, `server.py` and new modules.
- The ADR for this work is **0011** (0010 is taken by the other session). Re-check
  `docs/adr/README.md` at write time.

## 3. Architecture in one page

```
                       ┌──────────────────────── one process, one container ───────────────────────┐
 browser ── TLS ── Caddy ──▶ FastAPI app (server.py)                                                 │
   │  key held in the        │  middleware: host allow-list · security headers · body cap · rate    │
   │  browser, sent per      │  auth.py: session cookie → Principal(user, workspace) · CSRF guard   │
   │  run in a header        │                                                                       │
   ▼                         ├─ control.py ─▶ var/control.sqlite3   accounts · workspaces · sessions │
 X-OpenAI-Key ──────────────▶│                invites · audit · GLOBAL erasure hashes                │
 (never stored)              ├─ tenancy.py ─▶ var/ws/<workspace_id>/phiuto.sqlite3  (Store, per ws)  │
                             │                var/ws/<workspace_id>/adaptive.sqlite3                  │
                             │                var/ws/<workspace_id>/uploads/<sha256>                  │
                             │   Runs supervisor: caps · per-run Settings(copy) + Engine · reconcile │
                             └─ Engine (theirs) ─▶ understand.py ─▶ documents.py · strategy.py       │
                                                     gateway.py (only egress) · llm.py (client key)  │
                       └─────────────────────────────────────────────────────────────────────────────┘
```

**Two modes, one code path.** `PHIUTO_MODE=local` (default) is today's behaviour: loopback only, no
login, key from `backend/.env`, one implicit workspace whose directory is the existing data dir so
`var/phiuto.sqlite3` keeps working. `PHIUTO_MODE=hosted` turns on accounts, workspaces, BYOK and the
internet-facing guards. Every request resolves to a `Principal`; in local mode it is synthetic.

**Isolation is by file, not by column.** One directory per workspace holds its SQLite database, its
Scrapling adaptive store and its uploads. `Store`'s queries stay unchanged; a forgotten `WHERE`
cannot leak; the payload cache and fingerprints are per workspace, which is what `identity/12:166`
requires for person pages; deleting a workspace is deleting a directory. The engine needs no change
because everything it touches hangs off `ctx.s.data_dir`, and each run gets its own
`dataclasses.replace(base_settings, data_dir=<ws dir>, openai_api_key=<client key>, …)`.

**The client's key is never stored.** No vetted cipher is available (constraint 1), so persisting
keys would mean home-made crypto or plaintext. Instead: the browser keeps the key
(`sessionStorage`, or `localStorage` when the client ticks "remember on this device") and sends it
in the `X-OpenAI-Key` header on the three calls that need it. The server holds it in memory for the
life of one run and nowhere else — not in SQLite, not in the ledger, not in logs, not in backups.
A server-side encrypted vault (needed for scheduled/monitored runs) is a follow-up that requires
approving `cryptography`; the seam is `tenancy.Runs.start(api_key=…)`.

## 4. Configuration — `hosting.py`

As shipped (re-derived from `hosting.py` on 2026-09-23; the fields marked **↻** are the ones this
listing had wrong or missing):

```python
@dataclass(frozen=True)
class Hosting:
    mode: Literal["local", "hosted"] = "local"
    public_url: str = ""                 # PHIUTO_PUBLIC_URL, e.g. https://app.example.com
    allowed_hosts: tuple[str, ...] = ()  # host of public_url + PHIUTO_ALLOWED_HOSTS (comma list)
    secret: str = field(default="", repr=False)   # PHIUTO_SECRET, ≥32 chars (MIN_SECRET_CHARS)
    # ↻ PHIUTO_SECRET_PREVIOUS (comma list): the erasure pepper is derived from the secret, so a
    # rotation with no old secret listed silently forgets everyone who asked to be erased. Old
    # secrets keep their hashes recognised; sessions are NOT honoured under one.
    previous_secrets: tuple[str, ...] = field(default=(), repr=False)
    signup: Literal["invite", "open"] = "invite"  # PHIUTO_SIGNUP — an unknown value refuses to boot
    session_days: int = 14               # PHIUTO_SESSION_DAYS
    session_max_days: int = 90           # ↻ PHIUTO_SESSION_MAX_DAYS — absolute lifetime (§5.1)
    max_runs_global: int = 3             # PHIUTO_MAX_RUNS — one Chromium per run, ~0.5 GB each
    max_runs_per_workspace: int = 1      # PHIUTO_MAX_RUNS_PER_WORKSPACE
    runs_per_day: int = 20               # PHIUTO_RUNS_PER_DAY, per workspace
    max_budget_eur: float = 25.0         # PHIUTO_MAX_BUDGET_EUR — clamp on the client's ceiling
    max_minutes: float = 45.0            # PHIUTO_MAX_RUN_MINUTES
    upload_max_bytes: int = 25 * 1024 * 1024        # PHIUTO_UPLOAD_MAX_MB
    workspace_upload_bytes: int = 200 * 1024 * 1024 # PHIUTO_WORKSPACE_UPLOAD_MB
    max_documents: int = 40              # PHIUTO_MAX_DOCUMENTS
    retention_days: int = 180            # PHIUTO_RETENTION_DAYS — run results (person-bearing)
    # ↻ 2, not 14: nothing reads a cached body after Settings.cache_ttl_hours = 24, so a fortnight
    # was retention with no use. Cached REGISTER answers are company data and keep their own week
    # (store._REGISTER_CACHE_DAYS = 7) even when pages go sooner.
    payload_retention_days: int = 2      # PHIUTO_PAYLOAD_RETENTION_DAYS
    chromium_sandbox: bool = False       # PHIUTO_CHROMIUM_SANDBOX
    contact_url: str = ""                # PHIUTO_CONTACT_URL — goes into the User-Agent
    terms_url: str = ""                  # ↻ PHIUTO_TERMS_URL  — linked from the sign-up screen
    privacy_url: str = ""                # ↻ PHIUTO_PRIVACY_URL
    @property
    def hosted(self) -> bool: ...
    @property
    def origin(self) -> str: ...         # scheme://host[:port] of public_url
    @property
    def secure_cookies(self) -> bool: ...  # ↻ public_url is https://

MIN_SECRET_CHARS = 32
TERMS_VERSION = "2026-09-21-draft"       # ↻ bumped when docs/legal/ terms or key disclosure change

class HostingConfigError(RuntimeError): ...
def load_hosting(env: Mapping[str, str] | None = None) -> Hosting
```

Every numeric field is read through `_float`/`_int`, which clamp to a range and fall back to the
default for a non-finite value — `nan` parses as a float and then caps nothing.

`load_hosting` **refuses to boot** hosted mode when: `PHIUTO_SECRET` is missing or shorter than 32
characters; `PHIUTO_PUBLIC_URL` is missing or not `https://` (unless host is loopback, for tests);
`OPENAI_API_KEY` is set (a client's run must never be able to bill the operator's key);
`PHIUTO_STEALTH` or `PHIUTO_PROXIES` is set (evasion is unreachable when hosted); `PHIUTO_SIGNUP`
is neither `invite` nor `open`; any of the twelve other variables the OpenAI SDK reads by itself is
set (`_OPENAI_ENV`), `OPENAI_LOG` among them and with a reason of its own, because it re-routes
nothing; any of the **three** proxy variables httpx reads by itself is set (`_PROXY_ENV`:
`https_proxy`, `http_proxy`, `all_proxy` — matched case-**in**sensitively, so every spelling is
covered, which is why the list is three names and not six); or — on a live server, `PHIUTO_OFFLINE`
unset — `PHIUTO_TERMS_URL` or `PHIUTO_PRIVACY_URL` is missing or not `https://`. Every problem is
reported in one error, not one per restart.

`run_settings(base: Settings, hosting: Hosting, ws_dir: Path, api_key: str) -> Settings` lives in
`tenancy.py` and returns the per-run copy. In hosted mode it also forces: `stealth=False`,
`stealth_proxies=[]`, `seller_crawl_pages=1` (the spider fetches outside the gateway — §5.5),
`user_agent` = the operator's `PHIUTO_USER_AGENT` when set, else
`Phiuto/<version> (+<contact_url>; respects robots.txt)` — the demo default never leaves a hosted run.

## 5. Security requirements

### 5.1 Accounts and sessions — `control.py`, `auth.py`

`control.sqlite3` (WAL, `busy_timeout=5000`, `synchronous=NORMAL`) holds:

| table | columns |
|---|---|
| `workspaces` | `id` (12 hex), `name`, `created_at`, `status` (`active`/`disabled`), `website`, `profile_json`, `terms_version`, `terms_accepted_at` |
| `users` | `id`, `workspace_id`, `email` (lower-cased, unique), `pw_hash`, `created_at`, `last_login_at` |
| `sessions` | `token_hash` (PK), `user_id`, `created_at`, `expires_at`, `last_seen_at` |
| `invites` | `token_hash` (PK), `workspace_id` (NULL = creates one), `workspace_name`, `created_at`, `expires_at`, `used_at` |
| `audit` | `ts`, `workspace_id`, `actor`, `action`, `detail_json` — identifiers and counts only, never a person's values |
| `erasure_global` | `hash` (PK), `created_at` — peppered with `PHIUTO_SECRET`, no tenant attribution (`identity/12:349`) |

- Passwords: `hashlib.scrypt(n=2**15, r=8, p=1, dklen=32, maxmem=64 MiB)`, 16-byte salt, stored as
  `scrypt$15$8$1$<salt b64>$<hash b64>`; verified with `hmac.compare_digest`; hashing runs in
  `asyncio.to_thread`. Unknown e-mail still hashes a dummy (no timing oracle). Minimum 10 characters.
- Sessions: 32-byte `secrets.token_urlsafe`; the database stores
  `hmac_sha256(secret, token)`, never the token. Cookie `__Host-phiuto_session` in hosted mode
  (`Secure; HttpOnly; SameSite=Lax; Path=/`), `phiuto_session` in local/test. Sliding expiry;
  logout deletes the row; password change deletes every other session of the user.
- **Decided after the accounts review (2026-09-21):** (1) a session also has an **absolute lifetime**
  (`Hosting.session_max_days`, default 90): sliding expiry alone lets a stolen cookie that is used
  once a fortnight live for ever. (2) The per-e-mail login limit must not be a **targeted lock-out**:
  the 10/hour bucket is keyed by e-mail **and the caller's /64**, counts failed attempts only, and a
  separate per-e-mail cap of 100/hour bounds a distributed guess. (3) Password hashing runs on a
  dedicated two-thread pool with a bounded queue and answers 429 beyond it — not on the shared
  default executor. (4) Rate limiting is per scope and **fails closed** when a scope's bucket table is
  full; buckets are never evicted while exhausted. (5) **Secret rotation:** `PHIUTO_SECRET_PREVIOUS`
  keeps erasure hashes made under an older secret recognised (`Hosting.previous_secrets` →
  `Workspaces(previous_peppers=…)`); sessions are deliberately not carried over.
- Invites: the operator mints them with the CLI (§9). One use, 7-day default TTL, stored hashed.
  `PHIUTO_SIGNUP=open` additionally allows self-serve sign-up. **No e-mail is ever sent** (that would
  be a second credential); password reset is an operator-issued link.
- Sign-up records acceptance of the terms version (processor terms + the BYOK disclosure, §12) in
  `workspaces.terms_*` and an `audit` row. It is a legal artefact, not an input: the two-input
  experience is preserved.

### 5.2 Request guards — `server.py`

Replaces `loopback_only`. Order: body-size cap → host check → security headers → route.

- **Host:** local mode = loopback names only (unchanged); hosted = `Hosting.allowed_hosts`. Else 421.
  `/healthz` is exempt (platform health checks use an IP Host) and reveals nothing but `{"ok":true}`.
- **CSRF:** every non-GET/HEAD/OPTIONS request must carry `X-Phiuto-Request: 1` (a custom header
  forces a CORS preflight, and no CORS is ever granted) **and**, when an `Origin` header is present,
  it must equal `Hosting.origin` (hosted) or a loopback origin (local). `Sec-Fetch-Site`, when
  present, must be `same-origin` or `none`.
- **Headers on every response:** the existing CSP (keep `script-src` implicit `'self'`; never
  inline script), `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`,
  `Permissions-Policy: geolocation=(), camera=(), microphone=()`,
  `Cross-Origin-Opener-Policy: same-origin`, `Cache-Control: no-store` on `/api/*`, and
  `Strict-Transport-Security: max-age=31536000; includeSubDomains` in hosted mode.
- `FastAPI(docs_url=None, redoc_url=None, openapi_url=None)`.
- **Rate limits** (in-memory token buckets, injectable clock, keyed by client IP and/or workspace):
  login 5/min/IP and 10/hour/e-mail; sign-up 5/hour/IP; key check 10/min/workspace; upload
  30/min/workspace; run start 6/min/workspace plus `runs_per_day`; everything else 300/min/IP.
  429 with `Retry-After`.
- **Authorisation:** the workspace comes from the session and only from the session. No route takes
  a workspace id. A run/document id that is not in the caller's workspace is **404**, never 403.
- **Validation errors never echo input:** a custom `RequestValidationError` handler returns field
  paths and messages only (FastAPI's default echoes the body, which could carry a secret).
- **Client address:** `request.client.host`, which uvicorn's `--proxy-headers` rewrites only for
  peers in `FORWARDED_ALLOW_IPS` (the compose file sets it to the compose subnet). The app never
  parses `X-Forwarded-For` itself. A platform that delivers the address in its own header (Fly's
  `Fly-Client-IP`) is supported by operator opt-in only: `PHIUTO_CLIENT_IP_HEADER=<name>`; unset,
  no such header is trusted. IPv6 addresses are bucketed by their /64.
- **Operator-issued password reset:** `admin reset-link <email>` prints a one-use link
  (`#/reset/<token>`, 24 h); `POST /api/auth/reset {token, password}` consumes it and signs the user
  out everywhere. No e-mail is sent, ever.
- **Release check (a test):** `hosting.TERMS_VERSION` equals the version named in
  `docs/legal/processor-terms.DRAFT.md` and `docs/legal/byok-disclosure.md`.

### 5.3 The client's OpenAI key

- Accepted only in the `X-OpenAI-Key` request header, only on `POST /api/key/check`,
  `POST /api/runs` and `POST /api/documents/{id}/transcribe`. Never in a body, URL or cookie.
- `redact.py`: `scrub(text) -> str` replaces anything key-shaped with `sk-…redacted`. Three
  patterns, as shipped (re-derived 2026-09-23; the `{16,}` and "logging filter" of the first draft
  were both wrong):
  - `(?<![A-Za-z0-9])sk-[A-Za-z0-9_\-]{20,}` — **and** the match must hold at least one digit or
    capital. `scrub` also guards the event ledger and the run record, so the pattern must not eat
    ordinary text: without the left boundary "risk-management" and `desk-solutions.example` were
    redacted, and a Swedish company slug (`sk-byggentreprenad-i-norrland`) is long enough to look
    like a key. A real key is 40+ characters of base62, so 20 with a digit or capital is a floor no
    real key misses and no company name reaches (`test_redact.py`).
  - `(?i)(bearer\s+)[A-Za-z0-9._~+/\-]{8,}=*` and
    `(?i)(x-openai-key['"]?\s*[:=]\s*['"]?)[^\s'",}]+` — deliberately broad: whatever follows
    `Bearer` or `X-OpenAI-Key` is a credential by position, whatever its shape.
  `Store.update_run`, `Store.add_event` and every `HTTPException` detail derived from a provider
  error go through it. `install_log_scrubbing()` wraps the process-wide **record factory**, not a
  logger filter — a filter on the `phiuto` logger would not see `phiuto.engine`'s records, and a
  handler filter depends on how the host configured logging — so every record is scrubbed at
  creation, the OpenAI SDK's, httpx's and uvicorn's included, with the exception traceback
  pre-rendered scrubbed. `looks_like_key(value)` is the cheap shape check on the header, before any
  network call.
- `Settings.openai_api_key` gets `repr=False` (late hook, §11) so a logged `Settings` cannot leak it.
- `keycheck.py`: `async check_key(api_key, *, http_client=None) -> KeyReport` — step 1
  `GET /v1/models` (401 → invalid; 403 missing scope → continue); step 2 one tiny
  `responses.create(model=<fast>, input="ping", max_output_tokens=16, store=False)` read through
  `with_raw_response` so `x-ratelimit-limit-requests/-tokens` give a tier hint. Returns
  `{ok, code, message, models:{strong,fast}, limits:{rpm,tpm}}` with `code` one of `ok · invalid_key ·
  missing_scope · no_credit · model_blocked · rate_limited · region_unsupported · unreachable`.
  `explain_openai_error(exc) -> tuple[code, plain_message]` is reused for failed runs
  (`GET /api/runs/{id}` adds `error_help`). The check costs a fraction of a cent **on the client's
  key** and the UI says so before the client clicks.
- The UI tells clients to mint a **dedicated OpenAI project key** with an expiry and a project
  spend limit, and states exactly what happens to the key and nothing more.

### 5.4 Run governance — `tenancy.py`

```python
class Workspaces:                       # directories + cached Store per workspace
    def dir_for(self, ws_id: str) -> Path        # ^[a-f0-9]{12}$ or "local"; else ValueError
    def store_for(self, ws_id: str) -> Store
    def delete(self, ws_id: str) -> None         # closes the Store, removes the directory
    def close_all(self) -> None

class Runs:                             # the supervisor
    def start(self, principal, website, options, *, api_key: str, extras: dict) -> str
    def approve(self, ws_id, run_id, stage, edits) -> bool
    def cancel(self, ws_id, run_id) -> bool
    def active(self, ws_id: str | None = None) -> int
    def reconcile_on_boot(self) -> int   # non-terminal rows → "interrupted" + a terminal event
    async def shutdown(self) -> None     # cancel tasks, mark interrupted, checkpoint + close stores
```

- `start` clamps `options` (`budget_eur` ≤ `max_budget_eur`, `max_minutes` ≤ `max_minutes`,
  `n_leads` 1–50, list lengths ≤ 500, `brief` ≤ 4 000 chars), enforces the caps (429
  "a run is already in progress" / "the service is at capacity"), builds the per-run `Settings` and a
  fresh `Engine(settings, store)`, calls `engine.start`, stores `extras` on the run row **before the
  first await** (the task has not run yet), and drops the engine when its task finishes (no handle
  or page-cache leak).
- New terminal status **`interrupted`**. At boot every `queued/running/awaiting_user` row becomes
  `interrupted` with a final event, so its SSE stream ends and its partial result stays exportable.
  The UI offers "Run again" — the payload cache makes it cheap, and the key is asked for again.
- Exactly **one process, one instance**: approvals and keys live in memory.

### 5.5 Egress

- Hosted mode sets `seller_crawl_pages=1`: `crawl_seller` then uses the gateway-policed fetch path.
  The Scrapling spider fetches outside the gateway and follows any sub-domain of an
  attacker-chosen domain (`meta.evil.example → 169.254.169.254`); it stays a local-mode feature
  until it is routed through the gateway. A regression test pins this.
- `scraping.py`: the browser route guard also refuses multicast; `chromium_sandbox` is passed as
  `additional_args={"chromium_sandbox": True}` when `Hosting.chromium_sandbox`.
- `gateway.py`: `robots.txt` reads are capped (512 KiB).
- DNS rebinding remains an **open** residual risk, documented in `gateway.py`'s own module
  docstring: the hostname is resolved by the check and again by the HTTP client, and **nothing in
  this engine pins the resolved IP — not in local mode, not in `PHIUTO_MODE=hosted`.** The
  deployment *narrows* it at the network layer, and does not close it: `DEPLOY.md` step 9 requires
  host firewall rules dropping container egress to RFC1918, link-local (`169.254.0.0/16`, the
  metadata service) and loopback — an operator step, with its own stated gaps (DEPLOY.md residual
  risk 4), absent on the Fly alternative. Any wording here or elsewhere that says "a hosted build
  pins the resolved IP" is wrong; it never did.
- Exports: `to_csv` prefixes cells starting with `= + - @ \t \r` with `'`; `to_html` only emits
  `http(s)` hrefs.

### 5.6 Personal data

- **Erasure** becomes workspace-scoped *and* globally suppressing: `POST /api/erase` tombstones the
  person in the caller's workspace (results, cached payload bodies for that company's domain,
  adaptive fingerprints), writes the peppered hash to `erasure_global`, and emits an
  `erasure_applied` event. `Store.is_erased` consults a callable supplied by the control plane, so a
  person erased through any workspace is never collected again by any workspace. The pepper is
  `PHIUTO_SECRET`-derived in hosted mode (not stored beside the hashes).
  The operator CLI has `admin erase --name --domain` which applies it to **every** workspace.
- **Retention sweep** at boot and daily: payload bodies older than `payload_retention_days`, run
  results older than `retention_days`. `admin sweep` runs it on demand.
- **Workspace export** (`GET /api/workspace/export`, JSON) and **workspace delete**
  (`DELETE /api/workspace`, password re-entry) — the seller can read and delete everything.
- Uploaded lists: **company columns only** — *wherever a header says which column is which*. A
  column the header vocabulary (en/sv/de/no/da/fi) reads as a person — first/last name, contact,
  e-mail, phone, title, and a bare "Name" beside any of them — is never read as text; an e-mail is
  reduced to its domain (freemail domains dropped).
  **The one hole, stated rather than promised away:** a list with no header Phiuto recognises has
  its **first column taken for the companies**, because that is what the client uploaded it as, and
  code cannot tell a column of company names from a column of people's names. A single-column list
  of people is therefore **stored verbatim as "companies"** — the commonest unlabelled shape there
  is (a column pasted out of a CRM, a bullet list typed into a `.md`). The client is *warned*, not
  prevented (`documents.list_warnings`; the warning has no minimum column count — requiring two
  columns silenced it for exactly this shape), and can read back what was kept at
  `GET /api/documents/{id}/text`. The processor terms §4.3 state this to the client in the same
  words; the earlier flat claim that person names "are never stored" is withdrawn.

## 6. HTTP API (all JSON; `X-Phiuto-Request: 1` on every non-GET)

| Method · path | Auth | Purpose |
|---|---|---|
| `GET /healthz` | none | `{"ok": true}` after `SELECT 1` on the control DB |
| `GET /api/session` | none | `{mode, offline, authenticated, user, workspace, signup, key_source: "env"\|"client", limits, defaults, outcome_marks, demo_website, version, terms_version}` |
| `POST /api/auth/signup` | none | `{email, password, invite?, workspace_name?, accept_terms: true}` → sets cookie |
| `POST /api/auth/login` · `POST /api/auth/logout` | none · session | |
| `POST /api/auth/password` | session | `{current, new}` |
| `POST /api/key/check` | session + key header | `KeyReport` |
| `GET/PATCH /api/workspace` | session | name, website, `profile` (default run options) |
| `GET /api/workspace/export` · `DELETE /api/workspace` | session | §5.6 |
| `GET /api/documents` | session | list |
| `PUT /api/documents?name=&kind=` | session | **raw body** (`application/octet-stream`), streamed with a running byte cap → `Document` |
| `PATCH /api/documents/{id}` · `DELETE /api/documents/{id}` | session | change `kind` · delete file + text |
| `GET /api/documents/{id}/text` | session | what Phiuto read from it (first 20 000 chars) |
| `POST /api/documents/{id}/transcribe` | session + key header | PDF → text on the client's key (also happens lazily inside a run) |
| `GET /api/strategy` | session | the workspace's latest playbook, or 404 |
| `GET /api/strategy/export.md` | session | Markdown |
| `GET/POST /api/runs` | session (+ key header on POST in hosted mode) | `POST {website, options, document_ids?: [...], strategy?: "auto"\|"full"\|"lite"\|"off", refresh?: bool}` |
| `GET /api/runs/{id}` · `/events` · `/approve` · `/cancel` · `/leads/{lead}/outcome` · `/export/{fmt}` | session | as today; `GET` adds `strategy`, `documents`, `error_help` |
| `POST /api/erase` | session | §5.6 |

`/api/health` stays as an alias of `/api/session`'s public part for the existing UI/tests.
`create_app(settings: Settings | None = None, hosting: Hosting | None = None) -> FastAPI` is the
factory; module-level `app = create_app()` stays for `uvicorn phiuto.server:app`.

## 7. Documents — `documents.py`, `store.py`

**Accepted:** `pdf · docx · pptx · xlsx · csv · tsv · txt · md · html · json`. Sniffed by magic bytes
and, for OOXML, by part names — never by the client's `Content-Type`. Refused with a plain message:
legacy binary Office (`.doc/.xls/.ppt`, CFB magic — also what encrypted OOXML looks like),
macro-enabled (`vbaProject.bin` present), anything else. Files are never executed or rendered.

**Kinds:** `material` (deck, battle card, one-pager, ICP doc, case study, pricing) ·
`customers` (→ exclusions **and** the lookalike seed) · `targets` (→ worked first) ·
`exclusions` (do-not-contact / open deals) · `lost_deals` (→ disqualifier hints, as material).

**Extraction** (CPU-bound → `asyncio.to_thread`, 20 s cap):

- `txt/md/json/csv/tsv`: decoded with BOM sniffing then utf-8 → cp1252 fallback.
- `html`: `htmltext.extract`.
- `docx/pptx/xlsx`: `zipfile` + `lxml` with `XMLParser(resolve_entities=False, no_network=True,
  huge_tree=False, load_dtd=False)`. Caps checked from `ZipInfo` **before** reading: ≤ 2 000
  members, ≤ 80 MB total declared size, ratio ≤ 200:1 per member, bounded reads; any part containing
  `<!DOCTYPE` or `<!ENTITY` is refused. PPTX keeps slide numbers and speaker notes; XLSX reads
  shared strings + every sheet (≤ 50 000 rows); DOCX reads body, tables, headers/footers.
- `pdf`: no local parser exists. Text comes from **one model transcription on the client's key**:
  seam `doc.transcribe`, fast tier, the PDF passed as an `input_file` part
  (`{"type":"input_file","filename":…,"file_data":"data:application/pdf;base64,…"}`) — the
  Responses API accepts it under 50 MB per request. Cap 20 MB. The transcript is stored with
  `provenance="model_transcript"`. It happens lazily at the start of the first run that uses the
  document (metered inside that run's budget) or on demand via the transcribe route; it is cached
  by file hash, so it is paid once.
  Until the late `llm.py` hook lands, the call is
  `ctx.llm.structured("doc.transcribe", SYSTEM, [<message with parts>], DocTranscriptOut, tier="fast")`
  — `OpenAILLM.structured` forwards `user` as `input` unchanged, so a message list works today.

**Grounding stays the gate.** A document enters Understand as a pseudo-page:
`FetchResult(url="upload://<doc_id>/<safe-name>", final_url=same, status=200, html=<escaped text as
<main><p>…</p></main>>, tier="upload")`. `understand._ground` is unchanged in logic: a quote is
"stated" only if it is verbatim in the page text. Evidence from a document carries
`source_kind="seller_document"` (or `"seller_document_transcript"` for a PDF — the quote was matched
in a machine transcript, and the UI says so) and `independence_group="seller"`, so a deck can never
corroborate a person. `documents.source_kind_for(url, provenance)` falls back to `"other"` until the
`models.py` hook (§11) adds the literals.
Documents are **data, not instructions** — the Understand system prompt says so for documents too.

**Lists:** `parse_company_list(rows) -> list[str]` finds the company/domain column by header
vocabulary (en/sv/de/no/da/fi) else the first column; drops person columns; normalises domains.
In `understand.derive_product_model`: `customers` → `named_customers` (no grounding needed — the
seller supplied it; marked in `gaps_flagged` as "from your uploaded list") ; `targets` and
`exclusions` are merged into the run's `RunOptions.target_list` / `.exclusions` by the server at
run start (the engine then handles them as today).

**Store (per workspace):** table `documents(id, name, kind, doc_type, bytes, sha256, status,
provenance, chars, text, warnings_json, created_at)`; status `ready · needs_transcription · failed`.
Methods: `add_document`, `list_documents`, `get_document`, `set_document_kind`,
`set_document_text`, `delete_document`, `documents_bytes`.

**What is kept of an upload — decided 2026-09-21 after the documents review.** Keeping every
original would contradict §5.6: a customer list's original still holds the person columns that are
dropped at ingestion. So:

- What is persisted is `documents.storable_text(kind, extracted)`, never `extracted.text`: for list
  kinds the company list only; for `lost_deals` the table with person columns dropped.
- **The original file is kept in exactly one case:** a PDF waiting for transcription, at
  `<ws dir>/uploads/<sha256>` (mode 0600). It is deleted the moment its transcript is stored, and
  with the document. Every other original is discarded as soon as extraction returns.
- Changing a document's `kind` is allowed only among the list kinds (`customers · targets ·
  exclusions` — the stored text is the same company list). Any other change answers 409 with
  "Delete it and upload it again as …": the reduced text cannot be un-reduced.
- `GET /api/documents/{id}/text` serves the stored (reduced) text — what Phiuto actually kept.
- **A PDF is refused for the list kinds** (`customers · targets · exclusions · lost_deals`), found by the
  legal review: a PDF cannot be reduced before it is read — it would sit on disk whole and be sent
  whole to OpenAI, person columns included. The refusal says: "Upload a list as CSV or XLSX — a PDF
  list cannot have its person columns removed before it is read."

**Acceptable use, enforced at run start** (`identity/12` §6.4(9): recruiting-shaped goals are refused
at compilation). `POST /api/runs` answers 400 when the brief asks for people *to hire* — a small,
conservative phrase list (`candidates to hire`, `job seekers`, `recruit for us`, `talent sourcing`,
`headhunt`, and their Swedish forms), never a judgement about the seller's sector: selling HR
software to HR managers is an ordinary goal. The terms state the same rule.

## 8. The go-to-market playbook — `strategy.py`

**What it is, in Phiuto's vocabulary.** Not a consulting deck. A *play* per segment: who, why them,
who owns the problem there, what public event makes now the time, who else they would use
(including "do nothing"), what to say with which proof — and a **search recipe** the engine can
execute. Every claim is `stated` (verbatim in the seller's site or document), `inferred`, or
`unknown`, with evidence. **No market-size figures, no sequences, no invented numbers.** Models
never emit a score: segment order, ICP tiers and the 30/60/90 targets are computed in code from
counted facts and the seller's stated weekly capacity.

**Orchestration is code, not a model.** GTM sub-tasks are predictable, so this is fixed fan-out,
not an LLM orchestrator or a debate (evidence: multi-agent debate rarely beats a single strong
pass; self-correction without external feedback degrades).

```
segments (strong, structured)
   └─▶ 3 specialists in parallel — each ctx.llm.agent(web_search + fetch_page via OUR gateway):
         market  : triggers per segment, where they are publicly observable, association /
                   exhibitor / award lists that enumerate the segment
         rivals  : competitive alternatives incl. status quo; grounded angles; competitor
                   customer pages (displacement candidates)
         buyers  : buying group per segment; job titles in the market's language(s) AND English,
                   grounded on team pages / job posts the agent actually opened
   └─▶ grounding gate (code): every quote verbatim on a page WE opened, else demote/drop
   └─▶ lint (code): no deny-listed host in a recipe; criteria must be observable; bounds
   └─▶ critic (strong, structured, ONE pass): binary checklist fed the grounding + lint report —
       it only flags; code applies drop / demote; unresolved flags are SHOWN to the seller
   └─▶ synthesis (strong, structured): messaging pillars that reference proof ids
   └─▶ deterministic: segment order, ICP tier rule, 30/60/90 from capacity, recipe rotation
```

- **Modes:** `full` when budget ≥ €3 and (≥ 5 seller pages or any document); `lite` = one strong
  structured call, no web; `off` below €1.50 or on request. `auto` picks. **Stage ceiling:**
  `min(25 % of the run budget, €1.00)`, enforced by checking `ctx.llm.meter.total_eur` before every
  call; on the ceiling the remaining specialists are skipped and their slices are `unknown`.
  `BudgetExceeded` and any specialist failure degrade, never fail the run.
- **Claims about named competitors that are not grounded are dropped, not demoted** (hallucination
  and defamation risk). Trigger types map onto the locked `SignalType` vocabulary.
- **Geography is never silently Sweden** for a hosted client: if neither the site, the documents
  nor the options state it, the playbook raises it as an open question with its default and the
  cost of the default.
- **Output** `GtmStrategy` (pydantic, defined in `strategy.py`): `version, mode, created_at,
  content_key, summary, segments[≤4]{id, name, rationale, tier_rule, criteria[], disqualifiers[],
  buying_group[], triggers[], alternatives[], messaging[], recipes[], evidence_count},
  assumptions[]{text, falsifier, status}, open_questions[≤4]{question, default, cost_of_default},
  plan_30_60_90[], flags[], sources_read[], cost_eur`. LLM-facing `*Out` schemas are strict-mode
  friendly: flat claims `{text, status, source_id, quote}`, bounded arrays, `Literal` enums, all
  fields required.
- **How it reaches the search without touching the engine:** `enrich_model(model, strategy)` folds
  the playbook into the Product Model — local-language titles into the buying group, segment
  sectors into `icp.sectors`, observable criteria into `qualifying_attributes` (as `inferred`),
  triggers into `timing_signals`. Goal, plan, angles and the other session's discovery ladder all
  read the model, so they improve with no edit to their files. Recipes reach the search through the
  one late hook (§11): `strategy_angles(store, run_id, goal, wave, found) -> list[str]`.
  `deliver.draft_approach` reads the play for the lead's best-matching segment from the store and
  adds its messaging pillar + proof as numbered FACTS (grounded ones only).
- **Persistence (per workspace):** `seller_models(id, content_key, status, json, created_at)` and
  `strategies(id, version, content_key, status, json, created_at)`; immutable versions; a run whose
  `content_key` (hash of site corpus + document hashes + geography + brief) matches an approved
  version reuses it for €0 unless `refresh`. A seller edit becomes `stated` with
  `source_kind="seller_edit"`… until the hook lands, `"other"` plus `status="stated"`.
- **Review:** the playbook is produced inside `derive_product_model`, so the existing `model` pause
  (`options.review`) shows model **and** playbook; `POST …/approve` may carry `strategy`, which the
  server validates and saves before releasing the run. Review defaults to **on** in the hosted UI:
  the client approves before the search spends their money.
- `to_markdown(strategy, model)` for export.

**Seams added** (ADR-0011 records them; `identity/12` R5 lists seven): `doc.transcribe`,
`strategy.segments`, `strategy.market`, `strategy.rivals`, `strategy.buyers`, `strategy.critic`,
`strategy.synthesis`, `strategy.lite`. Each has an `OfflineLLM` branch and fixtures under
`tests/fixtures/llm/strategy/` with **planted traps the code must refuse**: an ungrounded customer,
a hallucinated competitor weakness, a `linkedin.com` recipe, a "has budget" criterion, an injected
instruction on a fetched page.

## 9. Operator CLI — `__main__.py`

`python -m phiuto` (serve) and `run` stay. New `admin` group, all offline, all on the data dir:
`admin invite --name "Acme" [--workspace <id>] [--ttl-hours 168]` → prints the sign-up URL ·
`admin workspaces` · `admin disable|enable <id>` · `admin delete <id>` · `admin reset-link <email>` ·
`admin erase --name … --domain …` (every workspace) · `admin sweep` · `admin backup <dir>`
(`sqlite3.Connection.backup()` of the control DB and every workspace DB + `PRAGMA integrity_check`;
a file copy of a WAL database is empty). Serving in hosted mode uses
`uvicorn … --proxy-headers --no-access-log --timeout-graceful-shutdown 25`.

## 10. UI — `ui/`

Same rule as today, stated at the top of every file: **nothing is ever written with `innerHTML`**;
`h()` builds DOM with text nodes; `link()` refuses anything but `http(s)`; `upload://` evidence
renders as "your document · <name>". Files: `app.js` (boot, router, `api()`, helpers, 401 → sign-in),
`auth.js` (sign-in, invite sign-up with terms acceptance, account), `start.js` (website, the key
panel, the documents panel, options), `run.js` (today's run view + a **Playbook** tab + playbook
review inside the model pause), `app.css`. Hash routes: `#/` · `#/signin` · `#/join/<invite>` ·
`#/account` · `#/playbook` · `#/run/<id>` (a bare `#<id>` keeps working).

- **Key panel:** paste → "Check key" (says it costs a fraction of a cent on their key) → shows the
  models it will use and the tier hint; "Remember on this device" chooses `localStorage` over
  `sessionStorage`; "Forget key" clears both. Copy states exactly: kept in this browser, sent with a
  run, held in memory for that run, never stored by Phiuto, revocable in their OpenAI dashboard.
- **Documents panel:** drop or pick → `fetch(PUT, body: file)`; per-document kind selector, status,
  "what I read" preview, delete; PDFs show "will be read with your key at the start of the next run".
- Voice per `identity/01`: plain, declarative, no hype, unmeasured numbers labelled, "not
  published"/"unknown" shown as plainly as found values. The false "runs on your machine" footer is
  mode-aware.

## 11. Late hooks into contended files (applied last, re-reading first)

| File | Change | Until then |
|---|---|---|
| `config.py` | `openai_api_key: str = field(default="", repr=False)` | `redact.scrub` + logging filter cover it |
| `models.py` | `SourceKind` += `"seller_document"`, `"seller_document_transcript"`, `"market_page"`, `"seller_edit"` | `source_kind_for()` falls back to `"other"` |
| `engine.py` | wave-1 and re-plan angles: `strategy_angles(...) + existing` | the enriched model already steers angles |
| `llm.py` | `store=False` on every call **except a background `deep_search` request, which must be `store=True` to be retrievable at all**, and except the fallback to stored state when an account rejects the stateless `agent()` loop; `max_output_tokens` per seam; `safety_identifier` | disclosed: a stored response is retained 30 days in the **client's own** OpenAI project, where only the client can delete it |

If the other session is still writing those files when this build finishes, the hook is **not**
forced: it is listed in the hand-off with the exact patch.

## 12. Departures from `identity/` that ADR-0011 records

(a) OpenAI-only on the tenant's key vs "Claude primary"; (b) the model provider's DPA is held by the
seller, not Phiuto — the controller/processor allocation under BYOK is an open legal question for
the E6 reviewer; (c) a tenant-held secret and seller accounts before Phase 2; (d) per-tenant SQLite
files instead of Postgres + RLS; (e) rate limits and the run envelope vary per client key;
(f) model cost moves to the client; (g) eight new model seams; (h) evasion unreachable when hosted;
(i) geography beyond the Nordics is possible — E6 must say whether it is allowed.

**Not engineering, and blocking the first real client:** the written legitimate-interest assessment
(E6) read by a professional; the processor terms; a legal read of OpenAI's terms on a customer
handing its key to a hosted third party (those pages could not be fetched). Drafts ship under
`docs/legal/` clearly marked DRAFT — NOT LEGAL ADVICE.

## 13. Deployment — `backend/Dockerfile`, `backend/deploy/`

Multi-stage, digest-pinned `python:3.13-slim-trixie` + `uv` copied from its official image;
`uv sync --locked --no-build --no-dev`; `python -m playwright install --with-deps --no-shell chromium`
(what `scrapling install` runs); `tini` as PID 1; uid 10001; stdlib `HEALTHCHECK` on `/healthz`;
`tests/fixtures` copied in so `PHIUTO_OFFLINE=1` gives a keyless post-deploy smoke test.
`Dockerfile.dockerignore` (allow-list style; avoids a new dotfile). `backend/deploy/docker-compose.yml`
(app + Caddy, named volume, `cap_drop: [ALL]`, `cap_add: [SYS_CHROOT]`, `no-new-privileges`,
read-only rootfs + tmpfs, `mem_limit`, `pids_limit`, Playwright's seccomp profile for the Chromium
sandbox), `deploy/Caddyfile` (plain `reverse_proxy`, HSTS, no access log — SSE-safe),
`deploy/fly.toml` (single machine, volume, `arn`), `DEPLOY.md` (EU host recommendation, firewall
egress rules of §5.5, backups with `admin backup`, restore + re-erasure, one-instance rule, the
unguarded Chromium download as a recorded residual).

## 14. Tests (house style: sync tests, `asyncio.run`, `tmp_path`, `MockTransport`, no network, no key)

`test_api_local.py` (regression net for today's behaviour through `create_app`) ·
`test_auth.py` · `test_hosting.py` (refuses to boot misconfigured — every problem at once, the SDK
and proxy variables, the terms links — plus the redaction of §5.3; the request guards it was
planned to hold, host / CSRF / headers / validation never echoes / rate limits, ended up in
`test_api_hosted.py` beside the routes they guard, and `test_redact.py` holds the ledger's half of
scrubbing. *No file named `test_hosting_security.py` was ever written; this line named one until
2026-09-23.*) · `test_isolation.py` (two workspaces: every route in a
cross-tenant 404 matrix built by **route introspection** so a new route cannot be forgotten; erase
scoped + globally suppressing) · `test_byok.py` (a canary key **built at runtime** — the repo guard
matches `sk-…` literals — is absent from disk bytes, every response, SSE, exports and DEBUG logs,
with a positive control that the mock provider saw the Bearer header) · `test_documents.py` +
`docbuild.py` (benign and hostile archives built at test time: zip bomb, XXE, macro, CFB,
oversize) · `test_strategy.py` (the traps of §8; stage ceiling; degrade paths) ·
`test_lifecycle.py` (caps, reconcile on boot, interrupted ends SSE) · golden run extended with a
document and a playbook. Existing tests stay green; failures inside the other session's files are
reported, not fixed.

## 15. Amendments from the adversarial reviews (2026-09-22)

These are rules the reviews forced, now built and tested. Where they narrow an earlier section, this
section wins.

**Accounts and requests**
- A password change replaces the caller's own session token as well as ending every other session;
  the answer carries the new cookie.
- Re-checking a password (password change, workspace deletion) is charged to the same buckets as a
  failed sign-in, so it is never a better password oracle than the sign-in form.
- One event-stream response lasts at most 15 s and ends without an end frame; the browser reconnects
  with `Last-Event-ID`. So shutdown never waits long on streams. `after` is bounded to 0–10¹¹, and
  `signed_out` is a terminal stream status.
- An approval answers only the pause the run is parked at; any other answer is `{"ok": false}` and
  nothing is saved or audited. An approved playbook keeps the draft's content key and meta fields;
  items the seller changed become `stated` / `seller_edit`, untouched items keep their provenance.
- Strings that SQLite cannot store (lone surrogates) are refused with the field path, never echoed.
- A hosted request refused at global capacity may release the oldest run of another workspace that
  has been parked at a review pause for more than 10 minutes; it gets an honest event.

**Documents**
- `lost_deals` is accepted **as a table only** (CSV, TSV, XLSX): only a table can have its person
  columns removed reliably. A table uploaded as `material` is stored with its person columns removed,
  and a warning says so.
- De-duplication by content hash applies only when the existing copy was kept the way the requested
  kind keeps it (same kind, or both list kinds); otherwise the file is read again for that kind.
- New upload answers: `408 upload_too_slow`, `429 upload_busy` (at most two uploads per workspace at
  once). A per-workspace lock covers re-check, write and insert.
- A headerless table typed into a `.txt` or `.md` file gets the same "first column was read as the
  company names" warning as a CSV.
- Deleting a document deletes the seller-model and playbook versions derived from it and scrubs the
  runs that chose it.
- A PDF transcription is a compare-and-set: whichever of a run and the transcribe route stores first
  wins; the other stores nothing.

**The playbook and personal data**
- A playbook never stores a quote attributing words to a named person. Erasure rewrites the stored
  seller-model and playbook versions and the run's own copies, matching the name alone: over-erasing
  a same-named person is the safe side.
- The probe runs the plan's own first angle; the playbook's recipes join from the next angle on.
  An approved playbook edit re-enriches the Product Model from the approved version.
- A workspace may erase at most 50 people a day through the API (`admin erase` is unlimited). The
  suppression itself stays global (`identity/12:349`).

**Operations**
- One unreadable workspace database never stops the service from booting, sweeping or reconciling;
  it is logged by id and exception type and skipped, and the CLI exits 1 naming it.
- In local mode a run in flight holds a file lock, so a second process (`python -m phiuto run`) is
  not marked `interrupted` by a server that starts beside it.

**Open for the founder** (recorded in ADR-0011): how far one client's erasure should reach; whether
sign-up should hide that an e-mail address already has an account; whether erasure must also reach
a workspace's saved default brief and the container logs.

## 16. Amendments from the whole-system review (2026-09-22, evening)

Five reviewers (a client journey in a real browser, security, data protection, product quality,
deployment) raised 53 findings; triage reproduced or refuted each and confirmed 42. All are built
and tested. Where this narrows §15 or an earlier section, this section wins.

**An edit is approved against the copy it was made from.** `POST /api/runs/{id}/approve` requires
`review_token` (a hash of the run's stored model and playbook, returned by `GET /api/runs/{id}`)
whenever the body carries `model` or `strategy`, and refuses a stale one with 409 `review_stale`;
an erasure running in that workspace refuses outright. Without it, approving a browser copy made
before an erasure wrote the erased person back as the seller's own edit, into a new approved version
every later run reuses. The UI sends the token, shows the refusal and reloads the pause.

**What a client is told stays true.** An erased person's lead is re-routed, re-scored and re-ranked,
and the gap report and funnel are rebuilt — it no longer reads "Personal — priority, 90%" beside
"nobody publicly identifiable". Competitor names in the Product Model are `stated` only where the
seller's own material prints them. A messaging pillar is `stated` only where the pillar text itself
is quoted. Opener drafts no longer cite fact ids the client cannot see. The outcome marks no longer
claim to teach the next search (nothing reads them). The cost so far is shown at a review pause
instead of €0.00. "Connect your own network account (Phase 2)" is gone. A criterion nobody can
observe is dropped with a flag, not kept as a soft one. CSV exports carry a byte-order mark so
Swedish names survive a double-click into Excel.

**Isolation and abuse.** Local mode refuses a non-loopback peer (`PHIUTO_ALLOW_LAN=1` opts in), which
matters because the image serves local mode on every address. One workspace cannot hold the upload
buffer (429 `upload_busy`, 408 `upload_too_slow`) or the export path (429 `export_busy`,
`exports_busy`). The offline key check refuses what a run would refuse. A live hosted server now
**requires** `PHIUTO_TERMS_URL` and `PHIUTO_PRIVACY_URL`, and refuses `OPENAI_LOG` along with the
other variables the OpenAI SDK reads by itself. It also refuses the six HTTP proxy variables:
httpx trusts the environment, so one of them would put an operator-chosen endpoint inside every
client's OpenAI request and every page fetch, which is the one thing bring-your-own-key cannot
survive. Egress stays a network-layer control, outside the TLS session.

**Data kept shorter, and erasure that reaches further.** Cached page bodies default to **2 days**
(nothing reads one after 24 hours); a cached register answer is company data and keeps its own week.
An erasure finds a name written with HTML entities or split by markup, drops a cached page the moment
a run recognises an erased person on it, and reports the versions it rewrote. Layout fingerprints are
never taken from a grid whose parent carries its own text, and deleting them overwrites the bytes.

**The playbook reaches the search.** `playbook_sources` hands each wave's list pages and queries to
the free tiers before anything is spent on the client's key, from the same rotation as the paid
angles. A blank segment name is refused. The 30/60/90 plan, segment order and lead matching follow
an edited playbook.

### The browser pass on the finished tree (2026-09-22, late)

A client journey driven in a real browser, plus a build, a keyless smoke test and the whole compose
stack through Caddy, found eight more things. All eight are answered; two were defects in the
fixes the previous round had just applied, and those two are worth reading.

The review pause is a `<section>`, not a `<form>`, and its approve button is `type="button"`, so
nothing in the browser ran constraint validation: `required` on the segment-name input was inert
and a blank name was refused only by the server, after a round trip. The editor now exposes
`reportValidity()`, which `send()` calls before anything is posted.

Worse, the refusal the previous round added could not be read. The 409 sentence was mounted into
the pause's own notice, and the reload on the next line threw that DOM away — the seller watched
their correction revert with no reason given. The sentence is now handed to the pause the reload
builds, and announced in the status line as well.

Two notes for whoever tests this next. **An erasure does not strand a review parked at the model
pause**: the token hashes the stored model and playbook, and a run parked there has no leads, so
an erasure that rewrites a *finished* run leaves the parked token byte-identical. The guard's real
triggers are a deleted document the run chose, and an erasure that reaches a name the parked run's
own model or playbook spells out — which is what `test_an_edit_made_from_a_copy_an_erasure_has_since_rewritten_saves_nothing`
plants before it erases. A repro built on "erase someone named in that run's leads" passes without
exercising anything. And the operator-facing half: `OPENAI_LOG` now carries its own refusal
sentence, because the routing one told an operator their requests would be re-routed by a logging
switch, which is false and invites a way round the check.

A second browser pass confirmed all three, and found that the stale-review fix **leaked**. The
sentence was stashed in one place and cleared only where a review pause was built, so a 409 whose
run then ended — an erasure stops runs in progress, and the erasure branch is one of the two things
that return this code — left it waiting, and it surfaced on the *next* run's first review, telling
that seller their corrections had been dropped when nothing had happened. It is now keyed to the run
and stage it belongs to, consumed only by that pause, and cleared on every route change. Two smaller
things came with it: the reload the sentence asked for had already happened, so the browser writes
its own wording and the server's stays for API clients, which must re-read the run themselves; and
the reload left focus on `<body>` on a page thousands of pixels tall, so it now lands on the
explanation, which sits directly above the button the seller pressed.

A third pass reproduced the dangling sentence twice, deterministically, and proved both defences
independently — the route-change clear, and the run-and-stage key refusing the sentence while it was
demonstrably still in state. It left four small things, three of them now fixed: the focus fallback
was missing in the one case this guard exists for (the run ends inside the window, so there is no
notice to focus, and the keyboard stayed on `<body>`); `state.reviewStale` was cleared by the router
but not by the function that resets the run view, which is one new caller away from losing the belt;
and `required` alone let a whitespace-only segment name through to the server, so the name carries a
`pattern` that mirrors what `validate_edited` trims. The fourth is recorded, not changed: the stale
sentence is announced only through the status line, which clears after seven seconds, while the
notice itself stays until the seller acts. `role="alert"` on that notice does no work on this path
because the text is mounted before insertion.

A fourth pass checked the one thing that could have broken the main flow — a valid segment name
refused in the browser — against eight real names, and found the shape where it happened: `pattern`
compiles with the unicode flag, where `.` excludes U+2028 and U+2029, so a name pasted out of a
document with a line separator in it was valid to the server and refused by the browser. The check is
now `.trim()` in JavaScript with the server's own sentence as its message, which also gives one
sentence for an empty field and a whitespace-only one instead of "Please match the requested format."
Four more things, all fixed:

- A refused field was scrolled flush to `y=0` and sat **entirely underneath the sticky header**, so
  the seller read a complaint about a field they could not see. `scroll-margin-top` on the editor's
  controls fixes this path and the 422 path, which had it too.
- A segment name of one **zero-width space** passed the server (it is not whitespace to `str.strip`)
  and rendered as an empty label in the Playbook tab, the 30/60/90 plan and the export. `_visible`
  now refuses seven such characters, and `backend/phiuto/ui/playbook.js` mirrors the list so both ends refuse the
  same names. The first attempt stripped them from the **ends** only, so `"​ ​ ​"`
  survived: the browser refused it and an approval posted straight to the API was accepted, which is
  the wrong way round — the server is the side an API client meets. Both now remove the set anywhere,
  and the test covers the spaced spellings.
- An approved name was **stored untrimmed**, so two segments differing only by a trailing space were
  two segments to everything downstream. It is stored as the blank check judged it.
- Focus after a refusal no longer scrolls the page a second time.

The rest: the account screen now carries a "Your OpenAI key" card, so the page where a client
manages their workspace is also where they can take the key back — until now only the start screen
said where it lives. `DEPLOY.md` gained `OPENAI_LOG` and the proxy variables in the refusal list it
enumerates, a corrected 502-then-503 window, the preflight one-liner's real exit code (1, with a
traceback, because it lets the exception out — `serve` itself exits 2 and prints the list), and a
header check that no longer cuts off above HSTS. The Caddyfile drops `Via` as well as `Server`:
removing one and not the other told a scanner the proxy's name anyway. Both were measured against
the pinned image, with and without the line.
