# phiuto v1.0 — a public, process-visible scout

**Date:** 2026-09-28 · **Status:** approved by the founder 2026-09-28, in implementation · **Owner of history:** the founder (never commit, never branch).

## Revision 1 — 2026-09-28 22:15 (read this first; it supersedes the text below where they differ)

Built so far: B1 (public mode core) and F1 (scout scaffolding) are done and reviewed. New inputs since approval, all recorded as numbered rulings in `.superpowers/sdd/2026-09-28-phiuto-v1-public-scout/progress.md`:

- **People-free public scouts (founder decision, option "Companies + roles only (Recommended)", 2026-09-28).** A public scout collects and shows companies and the *role* to reach, never a named person, profile link, personal contact route or an opener addressed to a person. `Settings.people=False` and `visitor=True`, forced only for a public run. The lead dossier is a company dossier; every fitting company is `company_only`; the engine's goal counting, confidence, routing, approach and gap report are adapted (task P1). Hosted and local are unchanged. One minimiser (`publicview.py`) is the only way anything leaves in public mode.
- **Share handle.** A 128-bit token (hashed at rest) plus a separate delete key; the token lives in the URL *fragment* (`/scout/run#<token>`), never a query string; the delete key stays in the creating tab. Identical 404s for malformed/unknown/wrong-key.
- **Admission.** One live scout per visitor, a per-visitor share of the daily ceiling, rate tokens refunded on refusal, a run watchdog, a total deadline on the robots fetch.
- **Public boot gates.** Chromium sandbox on, egress firewall attested, one worker, a client-IP header on Fly. Reason: a public website field is attacker-chosen, and the gateway's DNS-rebinding residual risk is closed only by the egress firewall.
- **Design system.** The redesign session landed "The Checked Proof" (DESIGN.md, PRODUCT.md): /scout follows it (sentence case, mono only for data, sheets on boards, Proof.tsx marks drawn from real events, no card grids, a Pause control for the live feed).
- **Indexing.** `/scout` is listed and indexable only when `NEXT_PUBLIC_ENGINE_URL` is set at build time; `/scout/run` is always noindex and no-referrer.
- **Money/provider text.** Whole-string withholding on the public surface plus visitor-appropriate text at the source.
- **Tasks.** B1b (handle/fairness/gates/watchdog), P1 (people-free engine), F1b (restyle + handle), then B2 (public routes + minimiser), B3 (provenance core + robots deadline), F2-F4, B4, B5, F5, S1 (site spine after the redesign session), D1 (ADR-0013 and docs), a browser pass, a final review.

## Context

The founder wants to release the lead engine as **v1.0**: any visitor types their company website, **no login**, and Phiuto does the rest on the **founder's own OpenAI key** deployed server-side. The visitor must **watch the process** (every search, scrape, study, source) in a futuristic, animated UI, then read the results "in a marketing way": insights to act on, leads to dig into.

What exists (verified in code this session):

- `backend/phiuto/` (20.6k lines, FastAPI + SQLite + OpenAI Responses + Scrapling) already runs `understand → plan (+cheap probe) → find (waves) → deliver` (`engine.py`) over a discovery ladder (SE register bulk file + Wikidata → SearXNG → JobTech job ads → OpenAI `web_search` as paid fallback), per-company qualification, people finding, signals (jobs, news, techdetect, competitor footprint, LinkedIn profile link from search results), three confidence dials, routing, opener drafts, gap report, CSV/JSON/HTML export, per-run € metering.
- The 2026-09-23 spec "Phiuto's own key, client pays nothing" is **half built**: hosted mode requires the operator's `OPENAI_API_KEY` at boot and checks it once; the client-key seam is gone (Tasks 1–4). Tasks 5–14 (signup-with-website, confirmation screen, batches, de-keyed UI, ADR-0013, browser pass) are **not** built. That spec assumed invite-only signup and no `frontend/` edits; today's decisions supersede both. `DEPLOY.md` already cites "ADR-0013" five times, but **no such file exists**.
- The backend's vanilla UI (`backend/phiuto/ui/*.js`, 2,067 lines) is an ops console that still calls the deleted `/api/key/check` and shows euros. Not the v1.0 surface.
- The Next.js site calls no backend (`AGENTS.md` forbids it). Its demo visuals (`ProductSourceGraph` canvas graph, `PlanModeDemo` stage pips, `SystemArchitecture` lighting trace, `LeadInspector`, `OutputViews`, the `/internal/lead-engine-demo` run panel) all run on **simulated** data.
- **Provenance gap.** The ledger (`events`) carries stages, counts, messages. It never records search queries, hits or fetched URLs; `websearch.RunSearch` keeps them in memory; fetched bodies sit in a URL-keyed `payloads` cache no route exposes. Lead-level `Evidence{url, quote, grounded, fetched_at, source_kind}` exists. "See every search and source" is a **new per-run provenance record**, not a UI change.
- **Cross-origin is refused**: no CORS; `auth.csrf_problem` demands `X-Phiuto-Request: 1`, `Origin == public_url`, `Sec-Fetch-Site: same-origin`; `_origin_allowed` has no allow-list for a second origin.
- **No login path exists in hosted mode**: every route needs a session principal; caps (`runs_per_day`, `run_start.workspace`) are per-workspace; `max_runs_global=3` is a Chromium-memory cap; **no service-wide € cap** exists (the Sweden spec calls it "a launch blocker").
- Everything under `backend/`, `docs/adr/0009–0012`, `docs/legal/`, `docs/superpowers/` is **staged, uncommitted** (207 paths).

## Decisions the founder took today (binding)

| Topic | Decision |
|---|---|
| LinkedIn | **Search results only, shown honestly.** ADR-0012 stands (robots `Disallow: /`, evasion off, LinkedIn terms, EU sanctions). `linkedin.com` stays in `gateway.DENY_HOSTS`. Copy: "read from search results; LinkedIn itself is never fetched". |
| Reddit | **Official Reddit Data API** (operator-registered OAuth app, `httpx`, no new dependency) when configured; **search-engine results as fallback**. `reddit.com` robots.txt is `User-agent: * / Disallow: /` (verified 2026-09-28), so the gateway refuses every page fetch; never bypassed. Commercial-use terms are the founder's to check (Reddit's help pages returned 403 to this session; rate limits below are recalled, not re-verified). |
| UI location | **In the Next.js site at `/scout`**, backend as an API at its own domain. Amends ADR-0002 (two pages, no forms) and "nothing in `frontend/` calls a backend" → ADR-0013. |
| Abuse posture | **Fully open, global caps only.** No visitor identity, cookie or email. Global daily € ceiling that pauses new runs, global concurrency cap, per-IP buckets. **The client sees counts, never euros.** |

Defaults this plan sets where the founder gave no number (env-tunable, founder can change at deploy): daily ceiling `PHIUTO_MAX_DAILY_SPEND_EUR` (no default, boot refuses without it), per-IP `run_start.ip` 5/hour and 20/day, anonymous run retention 30 days, public run envelope = `PHIUTO_BUDGET_EUR` 4 / 20 min / 10 leads (existing defaults).

## Standing constraints

- **No new npm dependency** (exactly `next`, `react`, `react-dom`); inline styles + `globals.css` keyframes + SVG/canvas + React 19 client components; build on `var(--…)` tokens and `lib/tokens.ts` exports only.
- **No new Python dependency** (`pyproject.toml`/`uv.lock` HARD STOP): fastapi, uvicorn, httpx, pydantic, openai, scrapling, lxml, sqlite3 only. `CORSMiddleware` ships inside FastAPI/Starlette.
- Evasion stays **off**; robots.txt + `DENY_HOSTS` hold in every posture; the engine is **never run live during the build** (offline fixture web only); **no first-party performance numbers** in copy.
- Gates: `cd frontend && npm run typecheck && npm run lint && npm run build` · `cd backend && uv run pytest` (offline, ~half a minute, ~1,118 tests) · a Playwright browser pass against the offline fixture web (`nordlys.example`).

## Concurrent session (agreed 19:22 with "phiuto-ed")

A second session is doing a **visual redesign** (new fonts, palette, radius) and owns `frontend/src/app/globals.css`, `lib/tokens.ts`, `layout.tsx`, `page.tsx`, `product/page.tsx`, `components/*`, `app/internal/lead-engine-demo/*`, plus `PRODUCT.md`/`DESIGN.md`/`.impeccable/`. **This plan owns everything under `backend/` and every new file it creates.** They keep the export names and props of `ProductSourceGraph`, `PlanModeDemo`, `SystemArchitecture`, `LeadInspector`, `OutputViews`, `RevealController` stable and message before changing one; they will not change behaviour in `backend/phiuto/ui/*.js`. This session appends a keyframes block to `globals.css` and adds one route + nav entry to `lib/site.ts` only **after** they say their pass has landed, re-reading both first. Consequence: the scout's components live under `app/scout/` (the `/internal/lead-engine-demo` precedent), not in `components/`.

---

## Architecture in one page

```
phiuto.com/scout (Vercel, static)            api.phiuto.com (VPS: compose = app + caddy + searxng + register-sync)
  ScoutEntry  ── POST /api/public/runs ──▶  server.py  PHIUTO_MODE=public
  /scout/run?id=<run_id>                       ├─ CORS: allow_origins=[PHIUTO_CLIENT_ORIGIN], credentials off
    EventSource /events  ◀── SSE ──            ├─ csrf: X-Phiuto-Request + Origin ∈ {public_url, client_origin}
    GET /sources?after=  (poll)                ├─ admit: daily € ceiling (control.run_spend) · max_runs_global · run_start.ip
    GET /runs/{id}       (snapshot)            ├─ ws_id = uuid4().hex[:12] per run → var/ws/<id>/  (isolation by file, unchanged)
                                               └─ Engine (unchanged loop) → events (R6-safe) + NEW sources (query|hit|fetch rows)
                                                    studies: website · registers · job_ads · web_search · linkedin(search) · reddit(API|search) · filings · tech · news
```

The run id (48 random bits) is the only credential; the share URL is the only way back. No cookie is ever set by the API.

---

## Definitive contract

### Ledger (`events`, existing; R6: identifiers, counts, messages only)

New kinds beside `stage|model|strategy|plan|await|replan|lead|rejected|info|warn|done|error`:

| kind | data | emitted by |
|---|---|---|
| `search` | `{lane, engine, tier, n_hits}` (no query text) | `websearch.RunSearch` sink, `llm.OpenAILLM.search` |
| `fetch` | `{lane, outcome, tier, cache_hit}` (no URL) | `Gateway.fetch` |
| `study` | `{study, n_hits, engine}` per named study | `research`, `signals`, `discover`, `reddit` |

`cost_eur` stays in `strategy|plan|done` server-side; the public serializer strips every `*cost*` / `*eur*` key (`_public_view`), and the TypeScript types never declare them.

### New table `sources` (per-workspace store, sibling of `events`)

```sql
CREATE TABLE IF NOT EXISTS sources (
  run_id TEXT NOT NULL, seq INTEGER NOT NULL, ts TEXT NOT NULL,
  kind TEXT NOT NULL,                 -- query | hit | fetch
  lane TEXT NOT NULL DEFAULT '',      -- website|registers|job_ads|web_search|linkedin|reddit|filings|tech|news
  engine TEXT NOT NULL DEFAULT '', tier TEXT NOT NULL DEFAULT '',
  query TEXT NOT NULL DEFAULT '',     -- '' when redacted (person-scoped seam) or unavailable (OpenAI web_search)
  url TEXT NOT NULL DEFAULT '', title TEXT NOT NULL DEFAULT '', snippet TEXT NOT NULL DEFAULT '',
  outcome TEXT NOT NULL DEFAULT '', bytes INTEGER NOT NULL DEFAULT 0, meta_json TEXT NOT NULL DEFAULT '{}',
  PRIMARY KEY (run_id, seq)
);
```

Rules: a query whose text can name a person (`people.explore` searches, `research.profile_from_hits`) is stored as `query=''` with `meta_json.redacted=true`; company/category/competitor/pain-vocabulary queries are stored verbatim. Retention: after `payload_retention_days` (2) the sweep blanks `title` and `snippet` (content-bearing, same class as `payloads`) and keeps `url|query|outcome|lane`, so the explorer still shows what was searched and fetched; the erasure sweep scrubs `title|snippet` by the same hashed-name index as `payloads`. Never store or serve raw HTML.

### Routes (all unauthenticated in public mode; `require_principal` untouched for local/hosted)

| route | body / notes |
|---|---|
| `POST /api/public/runs` | `{website}` only. Server fixes `RunOptions` (`n_leads`, `budget_eur`, `max_minutes` from settings; `review=False`, `thorough=False`, no documents). Mints `ws_id`, returns `{run_id}`. Refusals: `budget_paused` (new), `at_capacity`, `rate_limited` → 429 + `Retry-After`, `acceptable_use`, URL-shape 400. |
| `GET /api/public/runs/{run_id}` | today's run row through `_public_view` (no cost keys, no `extras`, `review_token` dropped). |
| `GET /api/public/runs/{run_id}/events` | identical SSE framing (`id: seq / data: {…}`, `retry: 1000`, `event: end`), no session re-check. |
| `GET /api/public/runs/{run_id}/sources?lane=&after=&limit=` | `{items:[…], next_after}` from `sources_after`; `limit ≤ 200`. |
| `GET /api/public/runs/{run_id}/export/{csv\|json\|html}` | existing export code path, public view. |
| `DELETE /api/public/runs/{run_id}` | capability-scoped: stops the run if live, deletes `var/ws/<id>/` (reuses `Runs.delete_workspace`). Scope `erase.ip`. |
| `GET /api/health` (existing) | gains `{accepting: bool, reason: ok\|daily_cap\|concurrency}`; still no euros. |
| `GET /` and `/ui/*` | 404 in public mode (the vanilla UI is not served; files stay for local mode). |

Run lookup in public mode: `run_id → ws_id` via a new `control.public_runs(run_id PK, workspace_id, created_at, client_ip_hash)` row written at start (no IP stored, only `HMAC(secret, ip)` for the daily per-IP count).

### CORS / CSRF / CSP

- `app.add_middleware(CORSMiddleware, allow_origins=[hosting.client_origin], allow_methods=[GET, POST, DELETE], allow_headers=[X-Phiuto-Request, Content-Type, Last-Event-ID], allow_credentials=False, max_age=600)` only when `client_origin` is set. Never a wildcard.
- `auth._origin_allowed`: `Origin ∈ {public_url, client_origin}`. `csrf_problem` check 3: when `Origin == client_origin`, accept `Sec-Fetch-Site: cross-site|same-site`; the `public_url` branch keeps `same-origin|none`. `client_origin=''` (local/hosted) short-circuits every new branch, so today's behaviour is byte-identical.
- `frontend/next.config.ts`: add **one** header, `Content-Security-Policy: connect-src 'self' <engine-origin>` — no `script-src` (Next inlines RSC payloads; a nonce policy is the trap the file's own comment warns about).

### Env vars

`PHIUTO_MODE=public` · `PHIUTO_CLIENT_ORIGIN` (https, required) · `PHIUTO_MAX_DAILY_SPEND_EUR` (>0, required) · `PHIUTO_ANON_RETENTION_DAYS` (default 30) · `PHIUTO_RUNS_PER_IP_HOUR` / `PHIUTO_RUNS_PER_IP_DAY` (5 / 20) · `REDDIT_CLIENT_ID` / `REDDIT_CLIENT_SECRET` / `REDDIT_USER_AGENT` (all three or none) · frontend `NEXT_PUBLIC_ENGINE_URL` (replaces the commented-out `NEXT_PUBLIC_API_URL` in root `.env.example`). Public mode keeps hosted's refusals (weak secret, http URL, `OPENAI_LOG`, proxies, stealth) and **drops** `PHIUTO_TERMS_URL`/`PHIUTO_PRIVACY_URL` as boot requirements (replaced by `PHIUTO_PRIVACY_URL` shown as a link on `/scout`; see blockers).

---

## Workstreams

### A · Public mode and anonymous run admission — `M`
**Files:** `backend/phiuto/hosting.py`, `auth.py`, `server.py`, `tenancy.py`, `control.py`
- `Hosting.mode: Literal["local","hosted","public"]`, `client_origin`, `max_daily_spend_eur`, `anon_retention_days`. `load_hosting()` public branch = hosted checks minus terms/privacy plus the new required vars.
- `auth.principal_dependency`: in public mode return a marker `Principal(user_id="", workspace_id="", local=False)`; the `/api/public/*` routes resolve `ws_id` from `control.public_runs`, never from a cookie.
- `server.py`: new `public_router` with the routes above; `PublicStartBody{website}`; `_public_view(run)` strips cost/extras/review_token; `run_settings` gets `safety_identifier=HMAC(secret, client_ip)` (attribution without storing IPs).
- `tenancy.Runs.start` gains a `public=True` path: mint `ws_id`, write `control.public_runs`; `_admit` skips `max_runs_per_workspace`/`runs_per_day` in public mode (fresh workspace each run; documented) and applies B's gates.
- Retention: `sweep_all` deletes public workspaces older than `anon_retention_days`.
- `GET /` → 404 in public mode; `/ui` mount only in local mode.
**Tests:** `tests/test_public_mode.py` — boot refuses without `PHIUTO_CLIENT_ORIGIN` / `PHIUTO_MAX_DAILY_SPEND_EUR`; two starts create two `var/ws/` dirs; `GET /api/runs` (authenticated family) still 401s; `GET /` 404s; a wrong `run_id` is 404 without leaking existence timing. Offline.

### B · Global governance: € ceiling, concurrency, per-IP — `S`
**Files:** `control.py`, `tenancy.py`, `auth.py`, `server.py`
- `control.run_spend(run_id PK, date, cost_eur, ts)`; `ControlPlane.record_spend()` (INSERT OR IGNORE) and `spend_today()`. Recorded in `Runs._finished` **and** `reconcile_interrupted` (crash path).
- `_admit` (public): `spend_today() + active_runs × budget_eur ≥ max_daily_spend_eur` → `RunRefused("budget_paused", "Phiuto has reached today's limit for new scouts. It opens again tomorrow.")` (committed budget counts, so a slow day cannot overshoot by the concurrency × per-run ceiling). `max_runs_global` stays the concurrency cap.
- `RATE_LIMITS` gains `run_start.ip` (hour) and `run_start_daily.ip` (day) keyed by `client_ip` (existing `ip_bucket` /64 normalisation), plus `erase.ip`.
- `/api/health` gains `{accepting, reason}`.
**Tests:** `tests/test_public_budget.py` — pause fires once at the ceiling, committed budget counted, spend recorded exactly once under a double `_finished`, per-IP bucket refuses the 6th start in an hour. Offline.

### C · Cross-origin client: CORS, CSRF, CSP — `S`
**Files:** `server.py`, `auth.py`, `hosting.py`, `frontend/next.config.ts`, root `.env.example`
- As in the contract. `auth.py` docstring "this service grants no CORS" rewritten to "…except to `client_origin`".
**Tests:** `tests/test_auth_csrf.py` — allowed origin + header + `cross-site` passes; a third origin fails preflight and `_origin_allowed`; credentials never allowed; local/hosted behaviour unchanged (`client_origin=''`). `npm run build` shows the single CSP header.

### D · Provenance: `sources` table, ledger aggregates, public read route — `L`
**Files:** `store.py`, `gateway.py`, `websearch.py`, `llm.py`, `context.py`, `engine.py`, `discover.py`, `research.py`, `signals.py`, `people.py`, `server.py`
- `Store.add_source()` / `sources_after()` mirror `add_event` / `events_after` (`store.py:694–716`); `redact.scrub` applied to `title|snippet|query`.
- `Ctx` gains `record_source(kind, **fields)` and `lane` context (a `ContextVar` set by each study, like `llm.cost_scope`).
- `Gateway` gains `run_id` + a sink; `_walk` / `fetch` (`gateway.py:321, 365`) write one `fetch` row per URL with `outcome` (`ok|blocked|robots_refused|gateway_refused|too_large|not_html|timeout|error|cache_hit`) and emit the aggregate `fetch` event.
- `websearch.RunSearch.search` (`websearch.py:141–204`) writes one `query` row (text or redacted) and one `hit` row per `WebResult`; emits `search`.
- `llm.OpenAILLM.search` (`llm.py:455–491`): `hit` rows from `web_search_call.action.sources`, `query=''`, `meta_json.provider="openai"`; emits `search{engine:"openai_web_search"}`.
- Registers / JobTech / filings / techdetect / news: each study wraps its work in the lane and emits `study{…}`; register hits become `hit` rows (`url` = resolved website, `title` = company name, engine `scb_bulk|wikidata|jobtech|filings_se|techdetect`).
- `GET /api/public/runs/{id}/sources`.
- Write a one-page note (`docs/superpowers/specs/2026-09-28-provenance-ledger-notes.md`) listing every seam and its redaction rule before coding; the R6 boundary is a judgment per seam.
**Tests:** `test_store_sources.py`, `test_gateway_provenance.py` (one row per hop on the fixture web; robots refusal recorded), `test_websearch_provenance.py` (a person-name query is never stored verbatim; a category query is), `test_llm_provenance.py` (fake transport), `test_sources_route.py` (pagination, `limit` cap, blanked after retention, scrubbed after erasure). The golden offline run (`conftest.run_engine`) asserts ≥1 row of each kind and lane coverage.

### E · Studies: Reddit (official API + fallback), LinkedIn-via-search, price table — `M`
**Files:** `reddit.py` (new), `apiclient.py`, `research.py`, `plan.py`/`engine.py` (one call site), `models.py`, `config.py`, `gateway.py`, `deploy/hosted.env.example`
- `reddit.py`: OAuth client-credentials via `ApiClient` (allowed hosts `www.reddit.com` for `/api/v1/access_token`, `oauth.reddit.com` for `/search` and `/r/{sub}/search`); `ApiClient.post_form()` added for the token exchange; token in memory only; `min_interval_s` politeness; `REDDIT_USER_AGENT` in Reddit's `platform:app_id:version (by /u/name)` shape. Queries = category, competitors, pain vocabulary from `ProductModel`/`GoalSpec` (never a person). Stored per hit: `title, url, subreddit, score, created_utc`; `author*` dropped at the adapter boundary. One fast-tier call summarises **titles only** into themes → `RunResult.studies["reddit"] = {n_hits, themes[], top[]}` (new optional field, no post bodies). Unconfigured → the same queries go through `RunSearch` with `site:reddit.com`, lane `reddit`, engine `search`; **never** `Gateway.fetch` on reddit.com. `gateway.DENY_HOSTS` gains `reddit.com` (defence in depth). Counts against `search_query_cap`.
- LinkedIn study (search results only): keep `research.profile_from_hits`; add `linkedin_company_from_hits` — one query per qualified company (`"<name>" linkedin`), accept only a `linkedin.com/company/` hit whose title carries the company name; store the snippet (often the size band / follower count) as `Evidence(grounded=False, source_kind="search")` on `Company`, lane `linkedin`, honesty label. Switchable with `PHIUTO_LINKEDIN_LOOKUP`.
- `config.PRICES_USD` gains `gpt-6-sol: (2.0, 0.20, 10.0)` and `gpt-6-luna: (0.10, 0.01, 0.50)` (developers.openai.com/api/docs/pricing, fetched 2026-09-28); prepend `gpt-6-sol` / `gpt-6-luna` to `STRONG_MODELS` / `FAST_MODELS` (the ladder falls through if the account lacks them).
**Tests:** `test_reddit.py` with `MockTransport` (token, 401 → refresh, `author` never leaks even when the fixture has it, fallback path, robots refusal unchanged); `test_research.py` addition for the company hit rule (namesake refused); `test_config_prices.py` round-trips the two rows. Offline.

### F · Frontend: route, typed client, reducer, entry and refusal states — `M`
**Files (all new):** `frontend/src/app/scout/page.tsx`, `app/scout/run/page.tsx`, `app/scout/engineClient.ts`, `app/scout/types.ts`, `app/scout/scoutReducer.ts`, `app/scout/ScoutApp.tsx`, `app/scout/ScoutEntry.tsx`, `app/scout/RunStatusBanner.tsx`; **edited after phiuto-ed lands:** `lib/site.ts` (`routes.scout`, nav "Scout", footer "Try Scout"), `app/sitemap.ts` derives it.
- `/scout` static, indexed, `pageMetadata()`; `/scout/run` static, `robots: {index:false, follow:false}`, reads `?id=` via `useSearchParams` under `Suspense` (keeps the site fully static; no dynamic route, no serverless function).
- `engineClient.ts` is the only importer of `NEXT_PUBLIC_ENGINE_URL`: `probeCapacity()` (`/api/health`), `startRun(website)` (POST, header `X-Phiuto-Request: 1`, `credentials: "omit"`), `getRun(id)`, `openEvents(id, onEvent)` (native `EventSource`; the browser resends `Last-Event-ID`), `getSources(id, lane, after)`, `deleteRun(id)`.
- `types.ts` hand-mirrors `Lead|Company|Person|Signal|Evidence|Rejected|GapReport|RunResult|Studies` — **no cost fields declared**.
- `scoutReducer.ts`: `stage|search|fetch|study|replan` update counters/lanes directly; `lead|rejected|done|error` debounce a snapshot refetch; 6 s fallback poll while live.
- `ScoutEntry`: one field + button; disabled with `RunStatusBanner` when `accepting=false`; refusal copy in words ("today's scouts are spoken for", "every scout is out, try in a minute", "slow down"), 429 honours `Retry-After` with client backoff; share URL shown with copy affordance the instant the run exists.
**Gate:** typecheck + lint + build; the reducer replayed by hand against a captured JSONL of fixture SSE frames.

### G · Frontend: live process view — `L`
**Files (new, forks):** `app/scout/ProcessView.tsx`, `StagePips.tsx` (from `PlanModeDemo`'s pip strip), `PipelineTrace.tsx` (from `SystemArchitecture`'s cell lighting), `SourceTerritory.tsx` + `useSourceTerritory.ts` (from `SourceGraph`'s canvas grammar; `Math.random()` odds replaced by real `search|fetch|hit` counts per lane; reduced-motion `settle()` kept), `RunFeed.tsx` (live message feed + count tiles), `app/scout/ui.tsx` (CAPS/CARD/StatTile ported from the demo's `ui.tsx`).
- Real stages only (understand, plan, find, deliver); no invented agent names; no two-run "memory" story; no first-party numbers. Originals untouched (they serve `/product` and belong to phiuto-ed). Keyframes appended to `globals.css` in a marked block after their pass; tokens via `var(--…)` only.
**Gate:** build; 360 px and reduced-motion manual checks; Playwright pass (M3).

### H · Frontend: sources explorer — `L`
**Files (new):** `app/scout/SourcesExplorer.tsx`, `SourceLane.tsx`, `EvidenceDrawer.tsx`, `HonestyLabel.tsx`
- Nine lanes; polls `/sources` every ~4 s while live, once when done; filters by lane/outcome; drawer shows `query → hits` or `url · outcome · retrieved at` and, for lead evidence, the quote and link. Labels: LinkedIn "Read from search results — LinkedIn itself is never fetched"; Reddit "Via the official Reddit API" or "Via search results — Reddit's pages are not fetched"; skipped lane "not attempted — budget/paused"; blanked rows "details kept for 2 days". Never renders HTML.

### I · Frontend: results — `L`
**Files (new):** `app/scout/InsightsNarrative.tsx`, `LeadTable.tsx` (fork of `OutputViews` pipeline tab), `LeadBoard.tsx` (new kanban by `routing.route`), `LeadDossier.tsx` (fork of `LeadInspector`), `RejectedSet.tsx`, `GapReport.tsx` (fork of the gap tab), `ExportPanel.tsx` (csv/json/html only), `ResultStats` reused for count-ups.
- Narrative from `ProductModel` (what you sell, who buys, where), `studies` (what buyers say on Reddit — themes + linked titles), timing signals, competitor view; then table/board/dossier; rejected set grouped by reason; gap report; delete-this-run.

### J · ADR-0013, docs, deploy — `S`
**Files:** `docs/adr/0013-phiuto-key-and-public-scout.md` (new), `docs/adr/README.md`, `docs/adr/0011` banner, `docs/superpowers/specs/2026-09-23-*.md` (status: Tasks 5–14 superseded by this plan), `AGENTS.md`, `.claude/CLAUDE.md`, `.claude/skills/phiuto-site-patterns/SKILL.md`, root `README.md`, `backend/README.md`, `backend/DEPLOY.md`, `deploy/hosted.env.example`, `deploy/compose.env.example`, `deploy/docker-compose.yml` (env pass-through), `deploy/smoke.py` (exercise `POST /api/public/runs` offline), `docs/legal/README.md` (anonymous-surface gap noted, not resolved), `frontend/.env.example`.
- ADR-0013 records: (1) the operator's key in both modes (built 09-23, cited by DEPLOY.md), (2) `PHIUTO_MODE=public`, ephemeral workspace per run, run id as capability, (3) the site amendment (ADR-0002 + "nothing in frontend calls a backend"), CORS to one origin, (4) LinkedIn search-only (ADR-0012), Reddit API + fallback, `reddit.com` denied, (5) abuse posture and the founder's numbers, (6) the legal flag: drafts assumed a signed-in accepting client; an anonymous visitor accepts nothing — **open, not resolved**.
- Egress firewall needs no script change (it drops private ranges only); `DEPLOY.md` documents the new outbound hosts.

---

## Sequencing (each milestone shippable and gated)

| # | Contents | Gate |
|---|---|---|
| **M0** | A + B + C | `uv run pytest` green offline; `npm run build` shows the CSP header |
| **M1** | D (independent of M0; can start in parallel) | `uv run pytest`; golden run has sources rows in every lane |
| **M2** | F against a captured SSE fixture log (buildable before M0 lands) | typecheck + lint + build |
| **M3** | G + H + I wired to M0+M1 | build; **Playwright pass**: backend `PHIUTO_MODE=public PHIUTO_OFFLINE=1` on :8000 (`client_origin=http://localhost:3000` allowed when offline/loopback), site `next start` on :3000 with `NEXT_PUBLIC_ENGINE_URL=http://127.0.0.1:8000`; type `nordlys.example` → watch stages/counters move → sources explorer fills → results render → open the share URL in a fresh cookie-less context → delete the run → 404. Screenshots to the scratchpad. Any screen containing "€", "budget" or "key" fails. |
| **M4** | E | `uv run pytest` against recorded fixtures; no network |
| **M5** | J | manual review; `docker build`; `smoke.py` offline |

Provenance + public mode + CORS first, UI second, studies third, docs/deploy last. No step runs the engine live. Frontend shared-spine edits (`site.ts`, `globals.css`) wait for phiuto-ed's landing message.

## Verification (end to end)

1. `cd backend && uv run pytest -p no:warnings` — green, no key, no network (three Chromium tests need `uv run scrapling install`).
2. `cd frontend && npm run typecheck && npm run lint && npm run build` — `/scout` and `/scout/run` prerendered; `/scout/run` noindexed; sitemap lists `/scout` only.
3. The M3 Playwright pass above (the render-auditor pattern), plus 360 px and `prefers-reduced-motion` checks.
4. `bash tools/guard/guard.sh staged` before the founder commits; scan new files with `tools/guard/secret-patterns.txt` (assemble any placeholder key at runtime, never as a literal).
5. `git status --porcelain` shows no stray `data/`, `tmp*/`, `var/` at the repo root after agent runs.

## What v1.0 does NOT build

Documents/lists/persona/thorough/review options for the public run (server-fixed) · the confirmation screen and *Find more* batches from the 09-23 spec (superseded) · outcome marking · per-visitor history (the share URL is the only handle) · cross-visitor reuse of a stored seller model (every public run starts cold; one `product.model` call, cents) · a server-side FIFO queue (honest refusal + `Retry-After` + client backoff instead) · CAPTCHA (contradicts the decision) · payments · a domain egress allow-list · deleting `backend/phiuto/ui/*` (stop serving it; cleanup later) · turning on SearXNG's result-page engines (ADR-0010's open founder decision; until then OpenAI `web_search` carries paid discovery via `PHIUTO_PAID_SEARCH=fallback`).

## Launch blockers the founder owns (code cannot close them)

1. **E6 legitimate-interest assessment** is a 0.7 draft "reviewed by nobody yet" and assumes a signed-in client who accepted terms. The anonymous surface is a third flow it does not model. Commission the review; until then `docs/legal/README.md` says the app may not be run for an external client.
2. **Reddit Data API commercial-use terms and app registration**; the code ships env-gated (fallback to search when unset).
3. **The numbers**: `PHIUTO_MAX_DAILY_SPEND_EUR`, per-IP limits, anonymous retention days, and which `PHIUTO_PRIVACY_URL` to link from `/scout` (the notice becomes the only disclosure; its `[TO FILL]` entity fields must be complete).
4. **First live run** measures what this plan only estimates: cost per run (`PRICES_USD` + call counts), latency, Chromium memory under concurrency, SearXNG yield.
5. **Landing history**: 207 uncommitted paths plus this work; the founder commits (scoped adds; `GUARD_ALLOW_NEW` for the Python packages as before).

## Open questions (only if the answer changes the build)

- Should the home page hero's primary CTA point at `/scout` (LinkedIn stops being the only CTA)? Default here: nav + footer link only; hero unchanged until the founder says.
- Reddit search depth per run (subreddits, pages) and whether to count it against `search_query_cap`. Default: `/r/all` + up to 3 subreddits named by the model, ≤ 6 queries, counted.

## Critical files

`backend/phiuto/{server,tenancy,auth,hosting,control,store,gateway,websearch,llm,research}.py` · `backend/phiuto/reddit.py` (new) · `frontend/src/app/scout/**` (new) · `frontend/src/lib/site.ts` · `frontend/next.config.ts` · `docs/adr/0013-phiuto-key-and-public-scout.md` (new)
