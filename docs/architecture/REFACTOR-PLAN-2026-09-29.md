# Phiuto refactor plan: synthesis of the five area reviews (read-only, 2026-09-29 ~02:25)

> **Status 2026-09-29, 02:30.** Written by the security session from a read-only review: 5 analysts, 5 adversarial critics and 1 synthesis, each claim cited by file:line. Ownership follows the sessions' agreement: v1 builds B2 to §5, and the security session splits `server.py` (WP23) in the window v1 grants after B4. Spot-checked before publishing: `test_isolation.py:78-106` (the route walk rejects non-`APIRoute`s; public tokens must be handled per rule 12), FastAPI 0.141 `_IncludedRouter` (`routing.py:1586`), and `server._Routes` (`server.py:667`). Nothing in this document is built yet unless it says so.
>
> Two changes to the plan below: ADR-0013 (WP4) stays with v1's D1, which already owns it. For CI (WP5a), the staged, tested job in `docs/security/staged-hardstop/` replaces the setup-uv variant: it runs all tests, the Chromium ones included, in Docker, and adds no new action.


**Tree state checked against the inputs.**
- `backend/phiuto/api/` does not exist yet.
- `server.py` is still 1797 lines (mtime Sep 28 21:09).
- `tenancy.py` and `hosting.py` were edited at 02:16. The scout files were being written until 02:17.
- `B2-brief.md` now has REVISION 9 (02:20).
- `progress.md` has Rulings 59–69.
- Locked versions: fastapi 0.141.1, starlette 1.6.0 (`backend/uv.lock:156,569`).

**Correction that applies to every critique.** Ruling 59 (02:20) makes `start_public` pass `extras={"strategy": "auto"}`. Today `tenancy.py:892` still passes `extras={}`, so this is not built yet. Once it lands, `strategy.py`'s playbook, fetch tool and search ladder run in production. The critics' argument that strategy.py is dormant (engine P2/P4/P8/P13, P3 "dormant paths") therefore no longer holds for the playbook. It still holds for `people.py`, uploads and accounts (Ruling 51).

---

## 1. Assessment

- **The engine core is layered well.** `models.py` and `schemas.py` are leaf modules; `models` has 20 importers. Store, engine and deliver have 0 mode branches. Only `hosting.py` reads `PHIUTO_MODE`. Largest functions: `plan.build_plan` 110 lines, `strategy.enrich_model` 96, `llm._request` 95. There are no giant functions.
- **The HTTP layer is one 1797-line module.** It holds 30 routes (29 APIRoutes + `/ui`), the Guards middleware, 3 separate `{detail,code}` writers (`server.py:291`, `:359`, `:410`), 60 `Problem(` calls, `Depends(require_principal)` 22 times, `_store()` 18 times and `request.app.state` 32 times. Production imports it 0 times; uvicorn loads it by string at `__main__.py:71,80`. Nearly all of this repetition is in legacy account/local handlers, which are dormant under Ruling 51.
- **B2 has not started, and it will hit an import cycle.** Everything `api/public.py` needs is private to `server.py`: `Problem` :163, `_json_text` :135, `_website` :501, `_Routes` :667, and the SSE loop :1454-1503. REVISION 8 makes `server.py` import `api.public`. So these helpers must move into `api/` as B2's first step. Deferring them to the post-B4 window is not an option.
- **Some public-path logic is about to be written twice.**
  - RunRefused→HTTP mapping: 2 inconsistent copies today (`:977` always 429/60 s; `:1409` uses `http_status`). B2 would add 2 more (midnight Retry-After, and 409 on DELETE).
  - Error-text classifier: B2-brief:59's `_public_error` would be a second classifier next to `keycheck.explain_error_text`.
  - Health reason: B2-brief:21 lists 4 values, but `AdmissionReason` has 7 (`tenancy.py:106`). The frontend maps unknown values to "ok" (`engineClient.ts:96-104`).
- **`test_isolation.py` fails on B2's routes as currently specified:**
  - `:103` expects `not_found`, but the public routes answer `not_public`;
  - `:100` calls `path.format(run_id=)`, which raises KeyError on `{id}`;
  - the id-less walk at `:129-140` rejects `POST /api/public/runs`.

  REVISION 8's "keep every test untouched" cannot hold. The file needs a deliberate, ruled edit.
- **The brief contradicts itself on CORS.** B2-brief:28 puts CORS outermost; :30 says preflights must pass Guards. With CORS outermost, Starlette's `cors.py:91-94` answers the preflight itself.
- **`Runs` is overloaded, but splitting it now does not pay.** `tenancy.py:770-1537` is 768 lines and 50 methods, 23 of them (~357 lines) public-only. `ControlPlane` is 672 lines, 48% of it account code. Store and ControlPlane duplicate about 100 lines of SQLite plumbing, and 2 real drifts exist: pragma order (`control.py:308` vs `store.py:71-76`) and duplicate-column tolerance. The public half of `Runs` is what the Vercel option A replaces, so splitting it now is wasted churn.
- **Engine helpers have been copied and have drifted.**
  - URL identity is decided 3 ways and host identity 3 ways; `registrable_domain` slices strings (`models.py:80`, fix owned by B3).
  - There are 5 legal-form lists. A live bug follows: `seed._norm_name("Hallsta AB (publ)")` returns `"hallstapubl"`, so an excluded customer can come back as a lead (`seed.py:44-47`).
  - 11 soft-fail try/except blocks would swallow L1's coming "fatal" error class.
  - The signal vocabulary is declared in 5 places, and `deliver.py:262` raises KeyError on a missing key.
  - The injection filter lives only in `strategy.py`. Live prompts (`research.py:140-152`, qualify, understand corpus, discover anchors) receive raw page text.
- **The frontend has one contract module but duplicated semantics.**
  - `app/scout` is about 33 flat files, ~9k lines.
  - The error decision (deleted / not_public / 429) exists in 5 copies: `engineClient.ts:405`, `ScoutRun.tsx:528`, `useScoutRun.ts:69-80`, `RunStatusBanner.tsx:22-29`, `useSources.ts:219-231`.
  - `isRecord` has 3 copies. The scout H2 style has 7 copies and NOTE has 3.
  - `scout/ui.tsx` is marked `"use client"`, yet 20 of its 23 exports are server-safe, and the pure reducer imports from it (`scoutReducer.ts:31`).
  - There are 0 frontend tests.
- **Config parsing has a money-control bug.** `config._f` accepts `nan` (`config.py:42-46`), while `hosting._float` rejects it. `min(nan, 25)` is nan, so the € gates admit the run (`tenancy.py:194,959`). This was found by reading, not by running it.
- **Nothing automated protects any refactor.** `ci.yml` runs 0 Python steps against about 920 test functions. There are 60 references to ADR-0013 across 24 files, and that ADR does not exist. There are 135 "Ruling N" references across 39 files, and the ledger they cite is gitignored.
- **Overall.** The structure is sound where it will grow: engine, studies, public API. The debt sits at the seams: HTTP primitives, contract vocabularies, config, CI. Most restructuring the analysts proposed targets dormant code and is rejected. The leverage is in writing B2 right, before it exists.

---

## 2. Plan (execution order)

Legend: **Owner** is the session that edits. **Wait** is what must land first. Sizes: S < 150 lines changed, M < 500, L above that.

### Phase 0: now, brief and document edits only (no code collides)

**WP1. B2 brief REVISION 10 (the api/ package rules)**
- **Goal:** B2 builds the final HTTP structure once, so the post-B4 split drops into the same shape.
- **Files:** `.superpowers/sdd/.../B2-brief.md`, holding the text of §5 below. The security session writes that text to `docs/security/API-TARGET.md` (new) and v1 folds it in, per Ruling 58(ii).
- **Duplication prevented:** a second `_Routes`, the 3rd and 4th RunRefused mappings, the 2nd error classifier, the SSE and export copies, per-handler mode gates, per-handler token lookup.
- **Owner:** security session writes; v1 applies.
- **Wait:** must land before B2 starts.
- **Size:** S (text only).
- **Verification:** v1 reads it back; §5 lists B2's acceptance tests.

**WP2. B1c brief amendment**
- **(a) Scout-removal primitive.** Add `finish_scout_removal(workspaces, control, ws_id, run_id, *, reason: Literal["owner","retention","takedown","reapplied"])` to `tenancy.py`.
  - It runs `workspaces.purge` → `control.delete_public_run_row_by_run` → audit `PUBLIC_DELETED`, with the actor taken from one table: owner→visitor, retention→retention, takedown/reapplied→operator.
  - `Runs._delete_public` (`tenancy.py:1366-1380`) and `sweep_public` (`:1488-1517`) keep `retire` on the event loop and the wait for the store close. Only then do they call `to_thread(primitive)`.
  - The CLI's `admin delete-scout` / `reapply-deletions` call their own `retire`, then the primitive.
  - This removes 2 existing copies and prevents 2 new ones.
  - B1c-brief line 5 ("do not touch tenancy.py") must be lifted explicitly for this one function, after B1b releases the file.
- **(b) Deletion source.** `reapply-deletions` reads the `control.sqlite3` that a restore overwrites (`control.py:856-872`, `__main__.py:409`). It needs `--from <pre-restore control.sqlite3>`, or the runbook must keep the live audit table.
- **(c) nan fix.** Make `config._f` finite-only (move the logic of `hosting._float`). Catch `ValueError`/`OverflowError` in `config._i`. `PHIUTO_PORT=nan` crashes boot today, and a nan budget makes local `/api/session` 500 through `allow_nan=False` (`server.py:141,548`).
- **Owner:** v1.
- **Size:** S.
- **Verification:** existing `test_public_mode` deletion and retention tests unchanged; new tests `test_cli` takedown/reapplied audit actor, and `test_config` nan/inf → default.

**WP3. Queue-brief notes that name the shared homes before new code is written**
One message from v1 to itself, one line per brief:
- **B4-brief:52:** "22-char token" → 32 hex (`control.py:138-140`). Public `/sources` goes in `api/public.py`, legacy `/sources` in `server.py`; both use `api/views.sources_page`. B4 decides techdetect/filings wiring (B4-brief:26-29).
- **B5:** `reddit_study(ctx, model, goal) -> Study | None` is the RunStudy signature. C3 and C4 must use it. Merge `PROFILE_HOST` (`websearch.py:41`, `research.py:38`).
- **L1:** add `llm.soft(ctx, what, call, default, *, on_budget="raise")`, which re-raises fatal errors. It replaces the 11 soft-fail blocks (signals :230/264/282, research :154, people :522, deliver :555, discover :313/355/817, seed :113/146) with byte-identical warn text. Do not make LLMFatal a subclass of BudgetExceeded.
- **Q1:**
  - `MIN_QUOTE` and `_INVISIBLE` move into `htmltext.py`, and strategy imports them from there. The reverse direction would be a cycle, since `strategy.py:60` already imports htmltext.
  - `urls.is_or_under` replaces the private import of `techdetect._is_or_under`.
  - `namesafe.company_key()` + `LEGAL_FORMS`, used by `seed.Exclusions` and Q1 item 15. This fixes the "(publ)"/"Aktiebolaget" bug.
  - Unify `discover._fold` and `research._fold`.
  - Never share `store._fold` or `store._norm_name`: they feed stored erasure digests (`store.py:757,825,932`).
- **C1:** build the market allowlist on the new `geo.py` (WP17).
- **C2:** requires the SignalSpec table (WP16) first.
- **Owner:** v1. **Size:** S. **Verification:** none needed; these are briefs.

**WP4. Decision records**
- **Files:** `docs/adr/0013-operator-key-public-scout.md` (new); the status line of `docs/adr/0011...md`; the table and "next free number" in `docs/adr/README.md:31`; a note on `docs/adr/0003` for the CI change.
- **Owner:** the security session writes the new ADR. The orchestrator makes the 3 one-line status edits.
- **Wait:** none. **Size:** S.
- **Verification:** `tools/checks/check-doc-links.mjs`.

**WP5. Founder asks (HARD STOP paths), prepared in `docs/security/PROPOSALS-hard-stop.md`**
- **(a) CI backend job (X6).**
  - SHA-pinned `astral-sh/setup-uv`, then `uv sync --frozen --no-build`, then `uv run pytest --ignore` on the 4 Chromium modules: `test_scraping_live.py`, `test_crawl_live.py`, `test_security_browser_env.py`, `test_security_websocket.py`.
  - No `playwright install` and no `scrapling install`.
  - The job reports rather than gates (`ci.yml:6-9`).
  - ADR-0003 gets amended.
- **(b)** Delete `app/internal/lead-engine-demo` (FE-14; recoverable from `8a6ed59`) rather than gating it on env. Ruling 69 already flags it.
- **(c)** Permission for a `test` script in `frontend/package.json` (FE-11), or approval of a `tools/checks/*.mjs` runner instead.
- **(d)** fly.toml: keep it or drop it (X14).
- **Owner:** security session drafts; founder decides.
- **Size:** S.

**WP6. Design-session quick fixes**
- `frontend/src/lib/site.ts:25`: wrap the module-scope `console.warn` in `typeof window === "undefined" &&`. It is imported by client modules `Nav.tsx:7` and `error.tsx:7`, so today every visitor's console prints the warning on a Vercel fallback deploy.
- `frontend/eslint.config.mjs`: add core `no-restricted-imports` with 2 file-scoped rules: `components/**` must not import `@/app/*`; `app/scout/**` must not import `@/app/internal/*`.
- **Owner:** design. **Size:** S.
- **Verification:** `npm run lint`, `typecheck`, `build`. There are 0 current violations.

### Phase 1: v1's B-sequence (code)

**WP7. B1c as amended (WP2)**
- **Owner:** v1. **Wait:** B1b releases `tenancy.py` and `hosting.py`. **Size:** S–M.
- **Verification:** full `uv run pytest`.

**WP8. B2 builds the `api/` package** (rules in §5)
- **New modules:** `api/__init__.py`, `registry.py`, `errors.py`, `responses.py`, `bodies.py`, `deps.py`, `streams.py`, `exports.py`, `public.py`; `publicplane.py`, `publicview.py`.
- **server.py edits:**
  - import the leaf names back under their old names;
  - `router = Routes()`;
  - the legacy `run_events` and `export_run` call the shared helpers;
  - both RunRefused sites call `from_refusal` with explicit statuses that preserve today's behaviour;
  - install order in `create_app`.
- **tenancy.py:** add a `RunRefused.retry_after_s` property; move `PublicScout` and `AdmissionReason` to `publicplane.py` and re-export them.
- **keycheck.py:** add the `_OVERTIME` sentence (`tenancy.py:124`) to `_OUR_ERRORS`.
- **Duplication removed:** `_Routes` (−36 lines in server.py); 3 body writers become 1 builder for new code; 4 RunRefused mappings become 1; 2 SSE generators become 1; 2 export builders become 1; 2 error classifiers become 1; ~7 per-handler gates and token lookups become 1 group dependency and 1 `scout_handle`.
- **Owner:** v1. **Wait:** B1c. **Size:** L (it is B2).
- **Verification:**
  - The full suite, unchanged except `test_isolation.py` (deliberate edit, §5 rule 12).
  - The 4 stream monkeypatches (`test_api_hosted.py:1510-1511,1533-1534`) must still take effect. `StreamTiming` is built at call time from server's globals.
  - `test_api_hosted.py:1244` (the `_json_text` spy) and `:1246-1247` (export headers) stay green.
  - New tests:
    - `test_public_api.py`: gate-first with a well-formed body; byte-identical 404 for malformed, foreign and wrong-delete tokens; 429 and 500 responses carry ACAO; the preflight answers.
    - Stream-cap release when the client disconnects before the first frame.
    - End-frame bytes pinned.
    - A fake in-memory PublicPlane test that proves the seam.

**WP9. B4 `/sources`**
- Public route in `api/public.py`; legacy route in `server.py`. Both use `api/views.sources_page(items, after, counts, *, project=identity)`. The public route reads through the plane's stream-scoped reader.
- **Owner:** v1. **Wait:** B2. **Size:** M.
- **Verification:** B4's own tests, plus the `test_isolation` public matrix row for `/sources`.

### Phase 2: security session, its own files, in parallel with Phase 1

**WP10. `untrusted.py`, and the strategy search-ladder fix (live under Ruling 59)**
- **Goal:** one instruction filter, importable without cycles; stop the playbook buying paid search after the free cap is spent.
- **Moves:** `_INJECTION`, `reads_as_instruction`, `_instructs`, `_withhold_instructions`, `_shown`, `_visible` go from `strategy.py:807-1013` to a new `backend/phiuto/untrusted.py`, which depends only on `htmltext`. `_INVISIBLE` goes to `htmltext` (the WP3 Q1 note). `strategy.py` imports from `untrusted.py`.
- **Ladder fix:** `strategy.py:1678-1680` currently returns `paid = paid_allowed` without checking `free_cap_spent` or `paid_search`. It will use a per-company policy helper instead (it calls `research.free_cap_spent` until WP15 provides `Sources.company_search()`).
- **Hand-off:** tell v1 that live prompts (research, qualify, understand, discover anchors) get raw page text. v1 adopts `untrusted.render_*` per site after Q1 (Phase 2 of P3), with one test per site.
- **Owner:** security session (a new module plus `strategy.py`, which it owns under Ruling 57(c)). The call-site changes in `documents.py:1462` and `understand.py:61-64` are v1's and ride along with WP13.
- **Wait:** the Ruling 57(c) `strategy.py` edits. **Size:** M.
- **Verification:** `test_strategy.py` (it imports only public names plus `_url_key`, never monkeypatches strategy); a new `test_security_untrusted.py`; a new capped-RunSearch test for the ladder.

### Phase 3: after v1's current backend tasks land

**WP11. Config parsers (X4, part 2)**
- Add `env_flag`, `env_float` (finite), `env_int`, `env_text` and `env_list` to `config.py`, used by `config`, `hosting` and `server`.
- Align `backend/deploy/register-sync.py:58` to the server's truthy set `{1,true,yes}`, and add a test that the two sets are equal. Do not widen the server to accept "on".
- Move `PHIUTO_CLIENT_IP_HEADER` and `PHIUTO_ALLOW_LAN` into `Hosting`, so `create_app` stops calling `load_env` (`server.py:1753-1756`). Then delete the 3 test workarounds (`conftest.py:201`, `test_public_mode.py:945`, `test_api_local.py:135`).
- Removes the truthy set written 4 times and the 2 float parsers.
- **Owner:** v1. **Wait:** B2 (`hosting.py` quiet). **Size:** M.
- **Verification:** `test_hosting`, `test_config`, and `test_api_hosted.py:744-748` adapted to `load_hosting`.

**WP12. Shared test support (X7, narrowed)**
- Move only the names that are already imported across test modules:
  - `public_config`, `Clock`, `HeldEngine`, `held`, `public_runs`, `until`, `ws_dirs` and `VISITOR` go to `backend/tests/support/{hosting,clocks,engines,waits}.py`;
  - `Site` and `_gateway` go to `support/web.py`;
  - the fixtures `small` and `run_ladder` go to `conftest.py`, because pytest only discovers fixtures from conftest.
- Add `client=` to `conftest.serve`, and delete `_from` (`test_public_mode.py:940`) and `_peer` (`test_api_local.py:~126`).
- Removes 8 cross-module test imports and 3 app-builder copies.
- **Owner:** v1. **Wait:** v1's in-flight tests (`test_public_admission.py`, 02:13). **Size:** M.
- **Verification:** the suite passes with the same count.

**WP13. `urls.py` (P1, narrowed)**
- New stdlib-only module holding `normalise_url` (from gateway), `hostname`, `host_key`, `registrable_domain` (B3's fixed version, from models), `page_key`, `same_site` and `is_or_under` (from `techdetect.py:78`).
- Delete `people._site_of` (`people.py:445-449`).
- Update callers and tests in the same atomic change. Keep a re-export only for a name that a concurrently edited file still imports, and date its removal.
- Leave the sanitisers (`strategy._safe_url`, `llm._strip_tracking`, `namesafe.safe_url`) where they are.
- Switching `research.py:160-163`'s grounding comparison to `page_key` loosens a live gate. Do it as a separate commit with its own test.
- **Owner:** v1. **Wait:** B3, and before Q1. **Size:** M.
- **Verification:** full suite, plus a new `test_urls.py` covering the `?d=x.acme.se` case.

**WP14. `soft()` inside L1.** See the WP3 note. **Owner:** v1. **Size:** S. **Verification:** grep the tests for warn strings, which must stay byte-identical.

**WP15. `sources.py` and the RunStudy runner (after B5, before C3)**
- Move `Sources`, `make_sources` and `PaidSearch` from `discover.py:150-197` to `sources.py`. This also removes context's TYPE_CHECKING import of discover (`context.py:21`).
- Add `Sources.company_search() -> (free, paid_ok)`, used by research, signals, people and strategy. Discovery keeps its deficit rule, with a comment explaining why it differs.
- New `studies/__init__.py` holds a `RunStudy` Protocol, a static `RUN_STUDIES` tuple, and one runner. The runner applies the lane ContextVar, the `study` event, soft-fail, and the person-scope/retention lane check (Ruling 46).
- New `studies/reddit.py` is B5's study, moved in. Add a single `Lane` Literal plus a `LANE_POLICY` table (`snippet_public`, `title_name_filtered`, `person_scope`), read by `publicview`, retention and the runner.
- Add an `offline.py` seam-coverage test: every seam string used in `phiuto/` has an offline answer.
- **Owner:** v1 (the `strategy.py` call site is the security session's). **Size:** M.
- **Verification:** golden offline runs; lane-policy completeness test (`set(LANE_POLICY) == set(get_args(Lane))`).

**WP16. SignalSpec (before C2)**
- `SIGNALS: dict[SignalType, SignalSpec(base, half_life_days, public_label)]` in `models.py`.
- `signals._BASE`, `signals._HALF_LIFE_DAYS` and `deliver._SIGNAL_FALLBACK` are derived from it.
- `schemas.SignalOut.type` becomes `SignalType`, with the same enum order.
- **Owner:** v1. **Size:** S.
- **Verification:** new `set(SIGNALS) == set(get_args(SignalType))` test; strict-schema snapshot unchanged.

**WP17. `geo.py` (before C1)**
- Contents: `_ISO`, `country_code` (from `context.py:64-83`), and `_COUNTRY_TLD`, regions and `target_countries` (from `discover.py:95,137-143`).
- `discover` keeps a module-level `_COUNTRY_TLD` name for the monkeypatch at `test_sweden.py:327,359`.
- Delete the private import at `discover.py:39`.
- `search_options` stays in `seed.py` or moves to `geo.py`; never into `llm.py`.
- **Owner:** v1. **Size:** S. **Verification:** `test_sweden`, `test_discover`, C1's allowlist tests.

**WP18. Persistence and CLI hygiene**
- **(a) `control.py` point fixes:** `busy_timeout` before WAL (`:308`) and duplicate-column tolerance (`:325-328`). Wait for B3.
- **(b) Sqlite helpers:** module-level helpers in a new `sqlitefile.py` (`open_connection`, `checkpoint`, `backup_to`, `owner_only`, `add_columns`) used by `store.py` and `control.py`. Keep the `_db`/`_lock`/`_one` names. Extend the AST lock test at `test_store_hosted.py:1048-1058` to the helper module.
- **(c) CLI erasure** (DSR path, Ruling 55):
  - `tenancy.erase_person_checked(...)` is shared by `Workspaces.erase_person` and `__main__._admin_erase`. That drops the private imports at `__main__.py:280`, and the CLI gains the `erasure_incomplete` ledger entry.
  - A module-level `store.person_hash` drops the temp Store (`__main__.py:289-294`).
  - `Workspaces.sweep(hosting, failures)` replaces the throwaway `Runs` (`__main__.py:391-394`).
- **(d) Engine accessors** (after B5): `RunHandle.spent_eur` and `RunHandle.mark_shutdown()` replace the getattr chain (`tenancy.py:1222-1224`) and `:1316-1318`. The test fakes do not change.
- **(e) User-agent helpers:** move them from `tenancy.py:159-174` to `hosting.py`, and drop the lazy import at `registers_se.py:304`.
- **(f) Typed settings** (after `egress.py` and L1): `Settings.chromium_sandbox: bool` and `Settings.safety_identifier`, plus a compatibility read of `extra` for one release (`scraping.py:211`, `llm.py:297`).
- **Owner:** v1. Each item is its own attributable change. **Size:** M in total.
- **Verification:**
  - the full suite after each item;
  - a test that the `test_cli` ledger entry is written;
  - `test_public_mode.py:316-323` and `test_llm_contract.py:216` updated for (f).

**WP19. Contract parity test (X2-lite)**
- `backend/tests/test_public_contract.py`, stdlib only. It regex-extracts the top-level exported string-literal unions from `frontend/src/app/scout/types.ts` and checks them against:
  - `PUBLIC_VOCAB`, exported by `publicview`: ledger kinds, statuses, `error_help` codes, lanes, health reasons;
  - public refusal codes = `_PUBLIC_REFUSALS` values + `rate_limited`, **not** the full `RefusalCode`;
  - the literals `CSRF_HEADER` and `DELETE_HEADER` (`engineClient.ts:37,40`);
  - the backend STRICT alternation, which must be contained in `NOT_FOR_VISITORS` (`scoutReducer.ts:130`).
- It must fail loudly on a missing type, and skip only if `frontend/` is absent.
- Strike the stale lines `frontend-contract.md:59,73`.
- **Owner:** v1. **Wait:** B2 and F5, and it only really protects anything once WP5a CI lands. **Size:** S.

**WP20. Public deploy documentation (X5 + Ruling 67 D1)**
- `backend/deploy/public.env.example`: required variables first (`PHIUTO_CLIENT_ORIGIN`, `PHIUTO_MAX_DAILY_SPEND_EUR`), then optional ones.
- Public smoke leg in `backend/deploy/smoke.py`. Its `/api/health` call (`:51`) asserts that `anon_retention_days` and `privacy_notice_url` equal the expected frontend values; this replaces the rejected dev-console check.
- `docs/deploy/ENV.md` with owner, default, mode, and the cross-tier pair for each variable, plus a ~30-line completeness test that greps the `env.get` keys.
- A "Public scout / reference deployment" section in `DEPLOY.md`, with a header line saying production is Vercel.
- `frontend/.env.example`: 4 `NEXT_PUBLIC_*` variables plus `VERCEL_PROJECT_PRODUCTION_URL`, each naming its backend pair. Owner design; route it through the supply-chain guard's dotfile rule.
- Fix root `.env.example:9`, which lists the dead `NEXT_PUBLIC_API_URL`.
- **Owner:** v1 (D1), design for the frontend file. **Wait:** B2, when the variable set is stable. **Size:** S.

### Phase 4: frontend, after F5 lands (v1 owns `app/scout/**`)

**WP21. Scout consolidation**
Order: FE-3 → FE-1 → FE-8 → FE-7 → FE-9.
- **FE-3.** New `scout/http.ts`: `call`, `failure`, `EngineError`, `parseRetryAfter`, `isRecord` (3 copies become 1), and a table-driven `outcomeOf(err) -> 'gone'|'not_connected'|'rate_limited'|'invalid_input'|'transient'|'aborted'`. `code` stays `string`, or `call()` normalises unknown codes to `http_${status}` first (`engineClient.ts:326`). The 5 decision sites branch on `outcomeOf`; `bannerReasonFor` becomes outcome→copy only.
- **FE-1.** Split `ui.tsx` into `format.ts`, `url.ts` and `styles.ts` (all without a directive), `primitives.tsx` (no directive) and a client-only `ui.tsx` (`Stat`, `useRollingNumber`, `useReducedMotion`, `useInterval`). Point `scoutReducer.ts:31`, `RunStatusBanner.tsx:4` and the 20 importers directly at the new modules. No re-exports are needed, because nothing is in flight after F5. Skip the Note rename: F4 already aliases it.
- **FE-8.** Scout `H2`/`NOTE`/`LEDE` go into `styles.ts` (7 + 3 copies become 1), with call sites overriding margin.
- **FE-7.** `types.ts` is split: the wire types go to `contract.ts` with zero imports; `copy.ts` holds only the shared strings (`LANE_LABEL`, stage labels, `DELETION_NOTE`, the SEARCHED/STUDIED tables); `SCOUT_PATH` is deleted in favour of S1's `lib/site.ts` routes (Ruling 54c). The sentence composition stays in the reducer (Ruling 45).
- **FE-9.** Add a `NewTabLink` for `ScoutEntry.tsx:182-185` and `ScoutRun.tsx:487-491`, keeping `rel` exactly as it is.
- Also: when S1 lands, move `live.ts` to `lib/scoutEnv.ts`, because S1 makes `lib/site.ts` import it. F5's `next.config.ts` imports `engineBase` from it by relative path.
- **Owner:** v1. **Size:** M.
- **Verification:** `npm run typecheck`, `lint` and `build`; manual `/scout` smoke test; ESLint rules from WP6.

**WP22. Folder grouping and tests**
- Move the non-route files into `app/scout/_api`, `_state`, `_ui`, `_process`, `_sources` and `_results`. Add a one-line SKILL.md geometry exception next to `internal/lead-engine-demo`.
- Do this only after the repo leaves iCloud, or with `sweep-strays.sh` and a `cmp` right after (Ruling 56).
- FE-11: `node --test` with a `registerHooks` resolver in `tools/checks/`, covering the reducer, `outcomeOf`/`parseRetryAfter` and delete tokens. It needs WP5c and WP21 FE-1 first.
- **Owner:** v1 (skill doc: orchestrator). **Size:** M.
- **Verification:** typecheck, lint and build green; new node tests pass.

### Phase 5: the `server.py` split window (granted by v1 after B4)

**WP23. Verbatim split of `server.py` into `api/*` area modules**
- **Goal:** `server.py` goes from 1797 to about 200 lines (lifespan, sweep, `create_app`, `_make_llm`, lazy `app`, re-exports). Each area becomes one `Routes` instance.
- **Order, one atomic commit per step, full suite after each:**
  1. `bodies.py`: all request models, with the hand-kept `_known_fields` list plus a comment. Add `errors.Invalid`, `require_storable()` and `validated()` so the 3 `_refuse_unstorable` sites and 4 `_invalid` sites raise; the 4 forced `JSONResponse` wraps disappear.
  2. `api/middleware.py`: Guards moved verbatim; exemptions become the named frozensets `BODY_CAP_EXEMPT` and `HOST_EXEMPT`; `_SAFE_METHODS` is imported from auth, removing the copy at `server.py:79`. The unhandled-error logger stays named `phiuto.server` (asserted at `test_public_mode.py:930`, `test_hosting.py:344`).
  3. `api/session.py`: `/`, `/healthz`, `/api/session`, `/api/health`. `api/views.py` holds `_limits`, `_public_session`, `_workspace_view`, `_session_payload` and a `Hosting.discloses_spend` property used at the 4 disclosure sites. The `hosting.py` edit is v1's; ask for it.
  4. `api/accounts.py`: `/api/auth/*`. Optionally convert login, `_check_password` and erase to `deps.charge_all`.
  5. `api/workspace.py`: `/api/workspace*`, `/api/erase`. The 38 lines of local-file I/O (`:564-601`) move verbatim to a new `localprofile.py`; there is no strategy interface.
  6. `api/documents.py`: moved verbatim, with no restructuring of upload or transcription.
  7. `api/runs.py`: `/api/runs*`, `/api/strategy*`, legacy `/sources`. `_review_token` moves with it. The recruiting policy (`:172-193`) goes to a new `policy.py`, re-exported by `server.py`. `settings_for` and `NO_KEY_MESSAGE` are exported from tenancy (P11, a v1 ask).
- **Test edits in the same commits:**
  - Retarget the 14 `monkeypatch.setattr(server, ...)` lines to the new modules: `test_api_hosted.py` 1051, 1076, 1100, 1109, 1110, 1132, 1162, 1193, 1194 (upload constants), 1510, 1511, 1533, 1534 (stream constants), 1244 (`_json_text`).
  - Widen the prose test's module tuple at `test_isolation.py:234-238` to `(server, auth, api.workspace)`.
  - Split `test_api_hosted.py` per route module: `test_api_session`, `test_api_documents`, `test_api_runs`, `test_api_guards` (X15).
- **Keep:**
  - re-exports from `server.py`: `create_app`, `Problem`, `_store`, `MAX_JSON_BODY`, `recruiting_refusal`, `_field_errors`;
  - `_app` and the module `__getattr__("app")` (`test_api_local.py:238-240`);
  - the `app.state` attribute names (`conftest.py:201-203`);
  - the uvicorn string `phiuto.server:app` (`test_cli.py:484,502`).
- **Duplication removed:** about 150–200 lines; the 5 hand-built Content-Disposition headers become `responses.attachment`.
- **Owner:** security session (Ruling 58(iii)). The small `tenancy.py`/`hosting.py` asks go to v1.
- **Wait:** B4 landed and v1's grant.
- **Size:** L (~1,550 lines moved, ~150 new).
- **Verification:** full suite after each step; `cmp` against snapshots per Ruling 56; `graphify` fan-in check showing `api/*` never imports `server`.

**WP24. Remove BYOK code from `ui/` (X9)**
- Delete `start.js:24-127`, the `keyPanel`/`keyGet` family at `app.js:139-205`, and the `X-OpenAI-Key` header (`app.js:226`). `keyFromBrowser()` is deleted. `envKeyPanel` becomes a static line driven by `/api/session.ready`.
- This unblocks the hosted start button, whose gate at `start.js:295` never enables. About 170 lines deleted.
- **Owner:** v1. **Wait:** B2 (which gates `/ui` in public mode). **Size:** S.
- **Verification:** `test_api_local.py:229` and `test_api_hosted.py:667` (asset fetch); manual start in local and hosted modes.

---

## 3. Rejected or deferred

| Item | Decision | Critic's reason |
|---|---|---|
| API-1 `surface` tag on routes | Rejected | Duplicates the gate dependency and the hand-kept PUBLIC/SCOPED sets; exists only so a test can assert it exists. |
| API-5 / X1 `Workspace` context object, typed `app.state` accessors, `hosted_control` | Rejected | 22 dormant legacy handlers (Ruling 51); ~18 lines saved; turns 422 into 404 and reorders `_limit`/`_store`; `app.state` stays untyped anyway. |
| API-7 `_known_fields` derived from the registry | Rejected | Introspection machinery to avoid appending one class name to a list. |
| API-9b `WorkspaceProfiles` strategy | Rejected | An interface plus 2 implementations for 2 branch sites in dormant code; move the 38 lines verbatim instead. |
| API-11 generic `InFlight` for export/transcribe/uploads | Deferred | Dormant paths; the only deployed cap (public streams) belongs on the plane or limiter seam (Redis on Vercel). Upload byte accounting is pinned by 6 timing tests. |
| API-12 / P10 `parse_origin` unification | Deferred | B2 applies `_origin_parts` to both sides, so the claimed port mismatch does not exist; `[::1]` is unreachable after `urlparse().hostname`. Only the `_SAFE_METHODS` import happens (WP23). |
| API-14 restructuring upload/transcribe | Deferred | Dormant; timing-sensitive tests; move verbatim only. |
| API-15 changing legacy `start_run` charge order | Deferred | Observable behaviour in a dormant mode; docstring note only. |
| X1 `Code` Literal of ~55 codes; making auth exceptions subclass `Problem` | Rejected | No mypy or pyright anywhere; `_http_problem` already collects every carrier through `getattr(exc,'code')`; `auth.py` is being edited. |
| X1 `api/validation.py` one-function module | Rejected | Fragmentation; `website_or_400` lives in `api/bodies.py`. |
| X3 renaming the 429 refusal vocabulary | Rejected | `RefusalCode` is shared with hosted/local and pinned by B1b tests; only health widens to the 7 `AdmissionReason` values. |
| X4 widening `PHIUTO_OFFLINE` to accept "on"; the `FORWARDED_ALLOW_IPS` point | Rejected | Changes server behaviour; `FORWARDED_ALLOW_IPS` is uvicorn's own convention. |
| X5 dev-console env cross-check | Rejected | Nobody reads a production console; the check lives in `smoke.py`. |
| X10 `error_code` column and migration | Deferred | Widens B2 into 3 hot files; one classifier that reuses keycheck gets the benefit. |
| X13 hiding zero-count lanes | Rejected | Contradicts Ruling 8 ("not run in this scout"); B4 owns the wiring decision. |
| X14 deleting fly.toml; a public compose path | Deferred | Founder call (WP5d); Ruling 67 covers the public reference kit through D1. |
| Full rulings export / BYOK spec archive | Deferred | `progress.md` is a live ledger with raw deliberation; export a curated digest after v1 finishes. |
| P1 (domain) row TypedDicts | Rejected | They type the wrong boundary; the contract is `publicview`'s projection. |
| P3 `Runs` split into kernel + `PublicScouts` | Deferred | Subtle `_finished` ordering, ~28 `runs._live` test references; the code is what Vercel option A replaces. |
| P4 / P14 admission `decide()`, `SpendLedger`/`ScoutDirectory` Protocols | Deferred | Single implementation; a Redis plane needs an atomic `try_reserve` (spike 4), which reshapes the decision anyway. |
| P7 `erasure.py` extraction | Deferred | Legal-critical; justified only by a second results store that is not designed. |
| P8 `layout.py` | Rejected | Stable literals with no divergence; move only the fingerprint WHERE helper when `store.py` is next touched. |
| Engine P2 `agent_tools` factory | Deferred | `people.explore` is dormant (`people=False`, `tenancy.py:234`); hook semantics differ; Ruling 57 already routes `ShownUrls` to Q1. |
| Engine P8 `strategy/` package split | Deferred | Security-owned, being edited under Ruling 57(c), iCloud revert risk (Ruling 56). Even though Ruling 59 makes it live, a split has no behavioural payoff; take only what WP10/WP13 remove. |
| Engine P11 `is_denied` helper | Rejected | 8 one-token set-membership checks; churn. Only `PROFILE_HOST` merges (WP3 B5). |
| Engine P13 `text.py` | Rejected | 3 one-liners; `htmltext` is already the text module; `store`'s fold must stay private. |
| Engine P12 `search_options` into `llm.py` | Rejected | Inverts layering: `llm` imports only config, hosting and models. |
| Engine P14 `RunPolicy` | Rejected | Premature with 2 flags; add the `_goal`/`_plan` helpers only after Q1. |
| `CompanyStudy` Protocol | Deferred | `find_signals` interleaves the ladder, corroboration order and BudgetExceeded; build it at a 5th company-scoped study. |
| Permanent re-exports as a compatibility layer | Rejected | Two import paths per symbol is the repetition the founder asked to remove. Update callers and tests atomically; re-export only for concurrently edited importers or test-pinned server names. |
| FE-2 generated TS contract fixture | Deferred | Needs a deterministic offline serialization written into another session's tree; B2's golden leak test (B2-brief:45,78) already covers leaks. WP19's union/constant test covers vocabulary drift for less. |
| FE-4 four-way `engineClient` split | Deferred | Cohesive, and no second consumer exists; only `http.ts` is extracted. |
| FE-5 `config/env.ts` and the `process.env` lint ban | Rejected | `live.ts:46` already exports a pure `engineBase`; the ban polices 2 files and conflicts with an env gate. |
| FE-6 top-level `features/` | Deferred | Needs a second feature; colocated `_folders` instead. |
| FE-10 `useCapacity` / `useStartScout` hooks | Deferred | Single consumer; replace the reducer use with local state when the file is next edited. |
| FE-13 deleting token exports | Rejected | They are the palette mirror asserted by `check-token-parity.mjs:67-81`; only `Section.Kicker` goes (design, later). |
| FE-14 env gate for the demo | Rejected | Prefer deletion (WP5b). |
| Middleware split into `SecurityHeaders` + `RequestGuards` inside B2 | Deferred to WP23 | B1c is editing Guards; the §5 rule 9 ruling resolves the CORS contradiction without splitting. If split later, crash-to-500 must stay inside CORS. |

---

## 4. Target structure

```
backend/phiuto/
  __main__.py            CLI; admin cmds call tenancy primitives (finish_scout_removal, erase_person_checked, Workspaces.sweep)
  server.py              ~200 lines after WP23: lifespan+sweep, create_app (state init, handlers, middleware order,
                         api.install, /ui only when not public), _make_llm, lazy app, test re-exports
  api/
    __init__.py          install(app): session, accounts, workspace, documents, runs, public — fixed order
    registry.py          Routes(dependencies=[...]); .get/.post/.put/.patch/.delete(path, **route_kwargs); install(app) via add_api_route
    errors.py            Problem, problem_response(), _STATUS_CODES, http/validation handlers, from_refusal(exc, status=None),
                         Invalid/require_storable/validated (WP23), field_errors
    responses.py         json_text, JSONResponse, text_bytes, attachment()
    bodies.py            request models (PublicStartBody in B2; legacy bodies in WP23), website_or_400(raw, *, public)
    deps.py              client_ip, Limiter Protocol, charge/charge_all -> Charge receipts, public_only gate,
                         get_plane, scout_handle -> ScoutRef, scout_not_found (charges public_miss.ip), rate_limited
    streams.py           sse_frame, StreamTiming, event_stream(...), resume_from, sse_response(gen, on_close)
    exports.py           run_export(projected_run, fmt, *, stem, public)
    views.py             sources_page (B4); legacy session/workspace/limits views (WP23)
    public.py            /api/public/* incl. /sources
    middleware.py        (WP23) Guards verbatim + named exemption frozensets
    session.py accounts.py workspace.py documents.py runs.py   (WP23, verbatim moves)
  publicplane.py         async PublicPlane Protocol (ScoutRef, reader(ref) ctx, is_live, stream gauge), PublicScout,
                         AdmissionReason, LocalPublicPlane
  publicview.py          only public serializer: allow-list projections, PUBLIC_VOCAB, _public_error via keycheck
  policy.py              recruiting policy (WP23)        localprofile.py   local workspace.json I/O (WP23)
  untrusted.py           instruction filter (WP10)       urls.py           URL/host identity (WP13)
  geo.py                 countries/regions/TLDs (WP17)   sources.py        Sources, make_sources, PaidSearch, company_search (WP15)
  studies/__init__.py    RunStudy Protocol, RUN_STUDIES, runner, Lane + LANE_POLICY (WP15); studies/reddit.py, hn.py, ai_visibility.py
  sqlitefile.py          connection/checkpoint/backup/add_columns helpers (WP18b)
  config.py              Settings + env_* parsers (WP11)  hosting.py  Hosting (+client_ip_header, allow_lan, discloses_spend, UA helpers)
  tenancy.py             Workspaces(+sweep), Runs, run_settings/settings_for, finish_scout_removal, erase_person_checked,
                         RunRefused(+retry_after_s), re-exports PublicScout/AdmissionReason
  control.py store.py engine.py(RunHandle.spent_eur/mark_shutdown) context.py(Ctx, site map, lane)
  auth.py keycheck.py llm.py(+soft) models.py(+SIGNALS) schemas.py namesafe.py(+LEGAL_FORMS, company_key) htmltext.py(+MIN_QUOTE, _INVISIBLE)
  strategy.py discover.py research.py signals.py seed.py qualify.py understand.py deliver.py people.py documents.py …  (unchanged shape)
backend/tests/
  conftest.py (+serve(client=), small, run_ladder)   support/{hosting,clocks,waits,engines,web}.py
  test_public_api.py  test_public_contract.py  test_api_{session,documents,runs,guards}.py (WP23)

frontend/src/
  app/
    layout.tsx page.tsx product/ error.tsx global-error.tsx not-found.tsx robots.ts sitemap.ts opengraph-image.tsx globals.css  (design)
    scout/
      page.tsx  run/page.tsx                         thin server route files
      _api/     contract.ts http.ts(outcomeOf,isRecord) engineClient.ts
      _state/   scoutReducer.ts useScoutRun.ts useSources.ts useLaneMarks.ts *.test.ts
      _ui/      ui.tsx("use client": Stat, hooks) primitives.tsx styles.ts format.ts url.ts
      _process/ _sources/ _results/                  F2/F3/F4 components
      copy.ts                                        shared visitor strings only
    (internal/lead-engine-demo deleted — WP5b)
  components/                                        flat, design-owned
  lib/  site.ts(+routes, window-guarded warn) scoutEnv.ts(ex live.ts) tokens.ts content.ts intro.ts [typeRoles.ts later, design]
```

---

## 5. Brief for v1's B2 (REVISION 10: rules for `phiuto/api/{registry,deps,public}.py` and friends)

1. **Step 0: leaf moves before any route is written.**
   - `server._Routes` → `api/registry.Routes`.
   - `Problem`, the `{detail,code}` builder and `_STATUS_CODES` → `api/errors.py`.
   - `_json_text`, `JSONResponse`, `_text_bytes` → `api/responses.py`.
   - `_website` → `api/bodies.website_or_400(raw, *, public=False)`. With `public=True` it also runs `gateway.check_url_shape`; do not edit `gateway.py`.
   - `server.py` re-imports each under its **old** name (`from .api.responses import json_text as _json_text`, etc.). This keeps `test_lifecycle.py:472`, `test_api_hosted.py:22,913` and the `:1244` spy working.
   - **No module under `api/` may import `server`.**
2. **Registry.**
   - One `Routes` class. `server.py` deletes its own and does `router = Routes()`.
   - Constructor: `Routes(dependencies=None)`. Methods forward `**route_kwargs` (status_code, dependencies) to `add_api_route`.
   - Every route is registered directly, never through `APIRouter`/`include_router`: FastAPI 0.141.1 appends `_IncludedRouter` (`routing.py:3309`), which `test_isolation.py:85` rejects.
   - Install public routes in **every** mode.
   - No surface tags.
3. **Gate once per group.** `public_routes = Routes(dependencies=[Depends(public_only)])`. `public_only` answers the byte-identical 404 `not_public`. No handler tests `hosting.*` for availability. A malformed JSON body can still give 422 before the gate; test gate-first with well-formed bodies.
4. **Handler shape.** Body/token → `scout_handle` → plane → `publicview` → response.
   - About 5–10 lines per handler.
   - No inline `Problem(...)` for shared refusals.
   - No `request.app.state` reads outside `deps.py`.
   - No token parsing outside `scout_handle`, which validates with `control.is_public_token`, resolves through `plane.lookup`, and raises `scout_not_found` (charges `public_miss.ip`, byte-identical 404). This also gives the Vercel SPIKE 7 transport change a single seam.
5. **PublicPlane** (in `publicplane.py`, amending REVISION 4):
   - every method is `async def`;
   - `lookup(token) -> ScoutRef | None`, where `ScoutRef` is opaque and `ws_id`/`run_id` stay private;
   - the plane maps `ValueError`, `sqlite3.Error` and a missing workspace to `None`;
   - a stream-scoped `async with plane.reader(ref) as r: await r.events_after(seq)`, so one SSE response holds one Store connection. Otherwise each 0.5 s tick opens a Store, which runs the schema script, and closes it with a TRUNCATE checkpoint;
   - a live-stream gauge `claim()`/`release()` on the plane;
   - `PublicScout` and `AdmissionReason` live here and are re-exported from `tenancy`. `RunRefused` and `RefusalCode` stay in `tenancy`, because hosted paths raise them too;
   - no TypedDicts over store rows.
6. **Limits.** `deps.charge(request, scope, key)` and `deps.charge_all(request, *pairs) -> Receipt` (all-or-nothing, refund once), typed against a ~5-line `Limiter` Protocol (`allow`/`charge`), never against `RateLimiter` directly. Public start order: validate → charge `run_start.ip` + `run_start_daily.ip` → start → refund on `RunRefused`. The legacy `start_run` order stays as it is; add a docstring note.
7. **Refusals.**
   - Add `RunRefused.retry_after_s` in `tenancy.py`, next to `http_status` (`:147-153`): seconds to the next UTC midnight for `budget_paused`/`visitor_share`, 60 otherwise.
   - `errors.from_refusal(exc, status=None)` is the only mapping.
   - Public DELETE passes `status=409`.
   - Legacy `server.py:977` passes `status=429` and `server.py:1409` passes none, which preserves today's bytes.
8. **Streams** (`api/streams.py`):
   - `sse_frame`, `StreamTiming(max_s, tick_s, recheck_ticks)`, `event_stream(*, tick, final_status, is_disconnected, timing, project=identity, still_allowed=None)`, `resume_from(request, after)` (the one Last-Event-ID parser).
   - `sse_response(gen, *, on_close)`: a `StreamingResponse` subclass that runs `on_close` in `try/finally` around `__call__`. The gauge is released there, not in the generator's `finally`, because Starlette 1.6 can cancel before the first iteration (`responses.py:257-283`).
   - Legacy `run_events` switches to it and builds `StreamTiming(STREAM_MAX_S, _STREAM_TICK_S, _SESSION_RECHECK_TICKS)` from server's globals **at call time**, so the 4 monkeypatches still apply.
   - Pin the end-frame bytes in a test.
9. **Middleware ruling (resolves B2-brief:28 vs :30).**
   - `CORSMiddleware` (only when `hosting.client_origin` is set; `max_age >= 600`) is added after Guards, so it is outermost.
   - Guards stays one class, and B1c keeps its edits there. Guards reads `scope["app"].state.hosting` instead of a constructor copy.
   - Drop the "preflight carries security headers" requirement: a preflight has an empty body. Record in the B2 report that preflights are not charged to `default.ip` and skip the host check.
   - Required tests: 403, 413, 429 and 500 carry ACAO; the preflight answers with ACAO.
   - Any later split must keep crash-to-500 inside CORS.
10. **Exports.** `api/exports.run_export(run, fmt, *, stem, public)` takes an **already-projected** run. It owns the fmt 404, the `nothing_yet` 409 and the `stored_shape` 409, and adds the CSP sandbox + nosniff headers only when `public`. `responses.attachment()` builds Content-Disposition. Legacy calls it with `stem=f"phiuto-leads-{run_id}"`; public calls it with `scout-<8>` and `publicview`'s output, and its json branch serialises that projection.
11. **Health and errors.**
    - `/api/health` `reason` is the full `AdmissionReason` (all 7 values); amend B2-brief:21.
    - The frontend adds a `misconfigured`/unavailable fault banner, adds `visitor_busy`/`visitor_share` to `CAPACITY_REASONS`, and maps any unknown reason to fault, never "ok".
    - `publicview._public_error` calls `keycheck.explain_error_text` and maps code→sentence through one table.
    - `PUBLIC_VOCAB` is exported for WP19.
12. **`test_isolation.py`: a ruled, deliberate edit.**
    - The hosted MATRIX walk filters the `/api/public/` prefix.
    - `POST /api/public/runs` is added to PUBLIC.
    - A hosted-mode assertion that every `/api/public/*` route answers 404 `not_public`.
    - A new public-mode matrix: byte-identical 404 for malformed, foreign and wrong-delete tokens.
    - PUBLIC and SCOPED stay hand-listed.
13. **B4 hook.** Public `/sources` goes into `api/public.py`; legacy `/sources` stays in `server.py`; both use `api/views.sources_page(..., project=)`.
14. **Scope limits.** Touch no other legacy handler. Do not unify the origin parser: compare both origins with `auth._origin_parts`. Add no dependencies. `snap.sh diff B2` includes `backend/phiuto/api`. Every new file follows the leaf rule, so the WP23 area modules can be moved in without an import from `server`.

---

### Critical Files for Implementation
- /Users/xinye/Documents/GitHub/phiuto/.superpowers/sdd/2026-09-28-phiuto-v1-public-scout/B2-brief.md
- /Users/xinye/Documents/GitHub/phiuto/backend/phiuto/server.py
- /Users/xinye/Documents/GitHub/phiuto/backend/phiuto/tenancy.py
- /Users/xinye/Documents/GitHub/phiuto/backend/tests/test_isolation.py
- /Users/xinye/Documents/GitHub/phiuto/frontend/src/app/scout/engineClient.ts