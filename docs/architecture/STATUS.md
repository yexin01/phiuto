# Refactor status — 2026-09-30 00:10

Companion to `REFACTOR-PLAN-2026-09-29.md` (kept stable while B2 runs). One row per work package; "trigger" is what has to happen before the next step.

| WP | What | State | Owner | Trigger / note |
|---|---|---|---|---|
| WP1 | B2 brief REVISION 10 (`api/` rules) | **adopted** (v1 Ruling 72) | v1 | B2 builds `api/` to §5 |
| WP2, WP3, WP14 | B1c amendments, brief notes, `llm.soft` in L1 | adopted | v1 | with B1c / B4 / L1 |
| WP4 | ADR for the split | with v1's D1 | v1 | — |
| WP5 | Founder hard-stop asks | drafted, tested (`security/staged-hardstop/`) | founder | run `apply.sh` |
| WP7 | B1c | **LANDED**, reviewed clean by v1; the security session's `NO_PROXY` boot refusal landed in `hosting.py` after it (15:28) | v1 | — |
| WP8, WP9 | B2 `api/` package, B4 `/sources` | B2 launched 15:25 (parallel with B3 and F5) | v1 | B4 after B2 + L1 |
| **WP10** | `untrusted.py` + strategy ladder fix | **LANDED 2026-09-29** (+ `shown.py`) | security | adoption at documents/understand/people rides with R3 (built); live prompt sites = v1's U1 |
| **WP11** | Config parsers (`env_flag`, `env_float`, `env_int`, `env_text`, `env_list`; `FLAG_YES`, `OFFLINE_YES`) | **LANDED 23:38** for config, hosting and the register sidecar (the truthy set was written 4 times and had drifted); `server.py`'s `PHIUTO_ALLOW_LAN` literal remains, guarded by a dated, self-removing exception in `tests/test_config.py` | security | server.py adopts with B4/B2f (or WP23) |
| WP12 | Shared test support | queued (last: moves helpers others import) | v1 | — |
| **WP13** (R3) | `urls.py` + `shown`/`untrusted` adoptions | **LANDED 2026-09-30** — `urls.py` (normalise_url, hostname, host_key, registrable_domain [v1's hardened version moved from `models`], page_key, same_site, is_or_under); 15 modules repointed; `people.explore_for_person` on `ShownUrls`; dated re-exports in `gateway`/`models` until 2026-10-13; `strategy.deny_hit`/`hosts_in` public for `reddit`; full suite 10 997 passed | security (released by v1, Ruling 82) | re-runnable: `land/r3.py` (imports) + `land/r3_manual.patch`; full suite green except v1's in-flight boot tests |
| **WP15a** | `sources.py`, `Sources.company_search()` | **LANDED 10:46** | security | adoption in research/signals/people/strategy = with B3 (`strategy` needs its `SimpleNamespace` test fakes updated) |
| WP15b | `studies/` runner, `Lane`/`LANE_POLICY` | queued | v1 (R4) | after B5 |
| **WP16** | `SIGNALS` / `SignalSpec` | **LANDED 10:46** | security | C2 adds a type = one Literal member + one entry |
| **WP17** | `geo.py` | **LANDED 10:46** | security | C1 adds `canonical_market` there |
| WP18 | Persistence/CLI hygiene (`sqlitefile.py`, erase, user-agent helpers, typed settings) | queued | v1 | (a) after B3 |
| WP19 | Contract parity test | queued | v1 | after B2 + F5 |
| WP20 | Public deploy docs | queued | v1 (D1) | when the variable set is stable |
| WP21, WP22 | Scout frontend consolidation, folder grouping | queued | v1 | after F5; folder move after the repo leaves iCloud |
| **WP23** | Verbatim split of `server.py` into `api/*` | **LANDED 2026-09-30** — `server.py` 1 985 → 300 lines (lifespan, sweep, boot self-test, `create_app`, re-exports); new `api/middleware.py` (Guards), `api/session.py`, `accounts.py`, `workspace.py` (+ `/api/erase`), `documents.py`, `runs.py`, `api.install(app)` in `api/__init__.py`; `bodies.py` gained the legacy bodies and the 422 mapping, `deps.py` the legacy helpers, `views.py` `session_limits`/`public_session`; top-level `localprofile.py` and `policy.py`. Every moved statement is AST-identical to the original up to renames (140 of 149; the 9 others are the intended edits: `UI_DIR`, `_BODY_TOO_LARGE` = `booking.REFUSALS`, `SAFE_METHODS`, two-dot imports, `api.install`); route table, middleware and handlers of the built app equal, `/api/erase` only moves earlier. NOT done (departures from the plan, all optional): `errors.Invalid`/`require_storable`/`validated`, `BODY_CAP_EXEMPT`/`HOST_EXEMPT` frozensets, `Hosting.discloses_spend`, `responses.attachment`, the split of `test_api_hosted.py`. Legacy route modules still read `request.app.state` (exempt from the leaf test's state rule, named in `tests/test_api_leaves.py`) | security | full suite on the real tree |
| WP24 | Remove BYOK code from `ui/` | queued | v1 | after B2 |
| — | `strategy.py` package split (2,738 lines) | **deliberately not done** | security | the review's critics: no behavioural payoff, and the file is live (Ruling 59). Revisit if a fifth specialist or a second playbook lands. |

Moved names keep their old import path until **2026-10-13** (`context.country_code`/`_ISO`, `discover.Sources`/`make_sources`/`PaidSearch`/`target_countries`/`_COUNTRY_TLD`/`_REGIONS`, `strategy.reads_as_instruction`); `tests/test_geo.py` and `tests/test_sources.py` pin each re-export to the object in its new home, so removing one is a deliberate test edit.

## Security packages since the review rounds (2026-09-29 evening)

| What | State |
|---|---|
| B1c review → B1d | v1 landed B1d 23:15 (the high, boot gates, removal durability); security spot-checked the gates by spike, the register carries each row's status |
| B2 review → privacy family | `contact.py`, `namesafe.safe_text`/`safe_url`/`has_name`/`firm_set` LANDED 23:15; `publicview.py` (12 hunks + the layer-3 contact net) and `tests/test_public_privacy.py` LANDED 23:26; `deliver._allow` hunk LANDED 2026-09-30 00:06 after L1 |
| B2 review → v1's B2f | streams-01/access-1 (projection cache + read scope), streams-02/03/06, access-2…5, conformance-03/09, privacy-05/06/07, test gaps: routed, runs after B4 |
| `gateway.check_url_shape` | trailing-dot host and malformed netloc fixed 23:22 |
| `strategy._record_capped` | B3 review I-1 part 2, landed 22:27 |
| Booking security review (K1/K1f) | done 2026-10-01 00:30: 0 critical/high in code; 4 medium (BK-M1…M4), low batch, test gaps BK-T; docs fixed, code fixes with v1; register section "Booking review" |
| Final review of the extras → shared nets | `contact.py` (rewritten: decode-first readings, bounded expressions) and `namesafe.py` (readings: unseen, decoded, drawn, small capitals, spread; `allow_set` vouches the pieces of a one-word name) LANDED 2026-09-30 ~02:00 with `tests/test_contact.py` / `tests/test_namesafe.py`; C1, C2 and the quadratic `safe_url` closed, register section "Final review of the extras"; `reddit.com/r/u_<name>` cut; `strategy._specialist_tools` names its stage on a cap-refused query (B4 items from v1) |
