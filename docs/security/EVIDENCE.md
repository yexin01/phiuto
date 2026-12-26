# Evidence for `SECURITY-OVERVIEW.md`

Where to check each claim. Line numbers drift, names do not: search the symbol. "Test" is the test that fails if the claim stops being true; `—` means the claim rests on review, not a test. Paths are relative to `backend/phiuto/` unless they start with `deploy/`, `tests/` or `frontend/`. Rows marked *(being built)* in the overview have no row here until the code exists.

| Claim (overview §) | Evidence | Test |
|---|---|---|
| Every run spends the operator's key; no route reads a client key (§1, §3) | `hosting.py` boot check `OPENAI_API_KEY is required`; `tenancy.py` `run_settings`; `llm.py` client construction | `tests/test_hosting.py` |
| Share link = 128-bit token; only SHA-256 stored; malformed/unknown/deleted answer alike (§2) | `control.py` `_PUBLIC_TOKEN`, `add_public_run`, `public_run` | `tests/test_security_claims.py`, `tests/test_public_handle.py` |
| Delete needs a second 128-bit secret, constant-time compare (§2) | `control.py` `public_delete_allowed` (`hmac.compare_digest`) | `tests/test_security_claims.py`, `tests/test_public_handle.py` |
| Deletions recorded, ids only (§2) | `control.py` `PUBLIC_DELETED`, `public_deletions_since` (the re-apply command is being built) | `tests/test_public_handle.py`, `tests/test_public_mode.py` |
| Token in the URL fragment; results page `no-referrer` (§2) | `frontend/src/app/scout/types.ts` scout link builder and `SCOUT_ID`; `frontend/src/app/scout/run/page.tsx` metadata `referrer` | — (reviewed 2026-09-29) |
| No HTTP admin surface (§2) | `__main__.py` `admin` subcommands | — |
| `no-store`, `no-referrer`, CSP, `nosniff`, HSTS on API responses (§3) | `auth.py` response security headers, applied in `server.py` `Guards` | `tests/test_api_hosted.py` |
| No access log; errors log type and frames only; log records scrubbed (§3) | `__main__.py` uvicorn `access_log=False`; `server.py` unhandled-error handler; `redact.py` record factory | `tests/test_redact.py` |
| Key never reaches the render process (§3) | `scraping.py` `_BROWSER_ENV` in `_browser_kwargs` | `tests/test_security_browser_env.py` (real process tree) |
| IP in memory only; keyed pseudonym to OpenAI (§3) | `auth.py` `RateLimiter`, `ip_bucket`; `tenancy.py` `_visitor_tag`; `control.py` schema (no IP column) | `tests/test_public_mode.py` |
| People not looked up in the scout (§3) | `tenancy.py` `run_settings` public branch (`people=False`, `linkedin_lookup=False`); `engine.py` `_process_company` | `tests/test_people_off.py` |
| Register import drops sole traders and non-company numbers (§3) | `registers_se.py` parse | `tests/test_sweden.py`, `tests/test_swedish_precision.py` |
| Job-ad and filings requests are non-personal (§3) | `jobs.py` field mask; `filings_se.py` tag whitelist | `tests/test_jobs_mask.py`, `tests/test_filings_se.py` |
| Gateway policy; public addresses only; IPv6 only in `2000::/3`; hop-by-hop redirects (§4) | `gateway.py` `check_url_shape`, `_check_url`, `_walk`; `scraping.py` `is_public_address` | `tests/test_gateway.py`, `tests/test_security_addresses.py` |
| Every live connection is pinned to the address that was vetted; robots.txt included; one bounded lookup per name per run; the proxy's refusals carry a per-run secret an origin cannot forge (§4) | `egress.py` `EgressProxy`, `_open_vetted`, `verdict`; `resolve.py` `Resolver`; `scraping.py` `Scraper.egress_proxy_url`, `http`, `browser`; `gateway.py` `_robots_client`, `_check_url` | `tests/test_security_egress.py`, `tests/test_security_resolve.py` |
| robots.txt honoured, fail-closed (§4) | `gateway.py` `_fetch_robots`, `_robots_allows` | `tests/test_gateway.py`, `tests/test_scraping_live.py` |
| Rendered pages: service workers, downloads and WebRTC blocked; route guard with its own deny-list check; no WebSocket from the page (a Worker's goes through the proxy); bounded profile, DOM size and render time (§4) | `scraping.py` `_install_route_guard`, `_refuse_websocket`, `_browser_kwargs`, `_BROWSER_FLAGS`, `browser`, `_watch_profile` | `tests/test_scraping_live.py`, `tests/test_security_websocket.py`, `tests/test_security_browser.py`, `tests/test_security_egress.py` (WebRTC) |
| OpenAI base URL pinned; proxy variables, `NO_PROXY` and `OPENAI_LOG` refused at boot (§4) | `llm.py` client; `hosting.py` `_internet_facing_problems` | `tests/test_hosting.py` |
| No contact detail (e-mail, phone, handle, profile link) and no name split over a line break, joined with a separator, hidden behind an invisible character or escaped reaches an anonymous reader, in any field (§4) | `contact.py`; `namesafe.py` `safe_text`, `has_name`, `safe_url`; `publicview.py` `_scrubbed`, `_contactless` | `tests/test_contact.py`, `tests/test_public_privacy.py` (field walk) |
| The model opens only addresses our tools showed it; instruction filter sees through invisible characters (§4) | `shown.py` `ShownUrls`; `strategy.py` `make_fetch_tool`, `_specialist_tools`; `untrusted.py` | `tests/test_security_shown.py`, `tests/test_security_untrusted.py`, `tests/test_strategy.py` ("cannot be steered") |
| Signals need a verbatim quote on a page Phiuto re-fetched (§4) | `signals.py` signal check | `tests/test_golden.py` |
| Linear regexes and bounded card extraction over page text (§4) | `dom.py` `_SPLIT`, `_MAX_GRID_SCANS`; `htmltext.py` `_EMAIL` | `tests/test_security_redos.py`, `tests/test_security_page_cost.py` |
| Daily ceiling required at boot; spend reserved before a scout; one live scout and a share of the day per visitor; concurrency cap (§4) | `hosting.py` `max_daily_spend_eur`; `control.py` spend reservation; `tenancy.py` `_gate`, `_admit_public` | `tests/test_public_admission.py`, `tests/test_public_mode.py` |
| Per-call output ceilings (§4) | `llm.py` `MAX_OUTPUT_TOKENS` | `tests/test_security_claims.py`, `tests/test_llm_contract.py` |
| CSV formula guard, HTML escaping, http(s) links only (§4) | `deliver.py` `csv_safe`, `to_html` | `tests/test_crm_export.py` |
| Retention 30 d / 2 d / 7 d (§6) | `hosting.py` `anon_retention_days`, `payload_retention_days`; `store.py` `_REGISTER_CACHE_DAYS`, `sweep`; `tenancy.py` `sweep_public` | `tests/test_security_claims.py`, `tests/test_lifecycle.py` |
| Erasure walks every scout; `secure_delete` (§6) | `store.py` erasure; `__main__.py` `admin erase` | `tests/test_store_hosted.py`, `tests/test_lifecycle.py` |
| No cookies, tracking storage, analytics or third-party script (§6) — until the booking page's Calendly frame ships (loaded on click; re-check then) | `frontend/src/**`, `frontend/next.config.ts` | — (reviewed 2026-09-29; `next/font` self-hosts) |
| A prospect's name, e-mail, answers or booking time are never stored, logged or shown; the visitor's Calendly token is never stored or logged; the Calendly call reaches `api.calendly.com` only, follows no redirect and ignores proxy variables; every wrong token of any kind gets the same 404 (§2, ROPA row 6) | `booking.py`, `api/booking.py`, `api/deps.py`, `apiclient.py`, `redact.py` | `tests/test_booking.py`, `tests/test_booking_routes.py`, `tests/test_isolation.py`. **Open gaps** (booking review 2026-10-01): the token-not-logged assertion covers the success path only; a revoke that lost its `run_id` filter would pass every test |
| Second layer under the app's own address checks: packets from Phiuto's compose subnets to private, link-local (cloud metadata), loopback and CGNAT space are dropped in `DOCKER-USER`; DNS to a private resolver still passes; the register-sync subnet reaches only tcp/443 and DNS (§4) | `backend/deploy/egress-firewall.sh` | `backend/deploy/prove-egress.sh` (the three proofs plus the gateway and sync-subnet checks, run for you; 9 passes on Ubuntu 24.04.4 and on Debian 13 virtual machines, 2026-10-06, each of five rule mutations caught) and `backend/deploy/firewall-flow-test.sh` (27 packet-flow checks, no server needed). **Run `prove-egress.sh` on your own server: provider kernels and resolvers differ.** |

## Releases taken inside the 14-day floor

- **2026-12-25, `next` 15.5.31** (published 2026-12-15 21:16 UTC; the floor would have passed 2026-12-29). Decided by the
  owner, for the Next.js security release of 15 December, which `npm audit` did not list yet. None of it looked
  reachable on this site. Checked before committing: the Sigstore attestations of the ten packages verify against the
  trust root shipped with npm and name Next.js's own release workflow at tag `v15.5.31`, with digests that match
  the files and the lockfile; no install scripts; in `next`, no added network module, `eval`, child process, environment
  read, file write or encoded blob, and the code changes match the fixes. Two automated reviews read the change. The
  native compiler binaries were not disassembled.

## Other changes to what is pinned, reviewed

All decided by the owner on 2026-12-26.

- **`certifi` 2026.7.22 to 2026.11.20** (published 2026-11-20: outside the 14-day floor, but newer than `exclude-newer`, hence
  the one line of `exclude-newer-package`). For GHSA-6q48-6c7w-9gw2: the old list trusts a root certificate below which
  private keys were stolen, and both of the engine's HTTP clients check every website and provider against this list.
  Checked: the lockfile changes in nothing else, its hash is the published file's, and PyPI's attestation names certifi's own
  release workflow. The code is the same but for the version number. The list lost eight roots (three of emSign, two each of
  Buypass and QuoVadis, one of Certigna) and gained none: a website that still depends on one of them is no longer read.
- **`pytest` 8.4.2 to 9.1.1** (published 2026-06-19). For CVE-2025-71176. Used for testing only: the production image installs
  no development packages. The lockfile changes in nothing else, and the whole suite passes with it.
- **`react` and `react-dom` 19.1.1 to 19.1.10** (published 2026-10-14). The weekly check had reported them as nine releases
  behind since its two exceptions ran out; those are deleted. The lockfile changes in nothing else, its hashes are the published
  files', and npm's provenance names React's own release workflow. Apart from version numbers and the address of React's
  repository, only `react-dom`'s server files changed. The site's pages run on the copy of React inside `next`; the two packages
  only reach the file for its older page system, which this site does not use. Seven pages at two widths show the same in a
  browser before and after, with no new errors.
- **Four notices about `orjson` 3.12.0, accepted until 2027-01-31** (`tools/guard/advisory-ack.txt`). No release is free of them
  yet. The package comes in through `scrapling`. Every call was recorded while the tests of fetching, the browser, parsing, the
  API and the public page ran: it reads only data files inside packages the lockfile pins, it is never asked to write, and
  nothing from a website, a provider or a visitor reaches it.
- **`actions/checkout` 4.4.0 to 7.0.1 and `actions/setup-node` 4.4.0 to 7.2.0**, the tools of the automatic build. The pinned
  commits are the ones the release tags point to. Their own source was read from version to version: they now run on Node 24,
  `checkout` keeps its token in a file outside `.git/config` (switched off here) and refuses a tag that was moved, and
  `setup-node` caches by itself only where a `package.json` at the root of the repository names npm, and there is none. The
  bundled files they ship were searched for hosts and for ways to run code, not read line by line.

## In the code, not deployed (account mode)

The founder decided on 2026-09-29 that clients never sign in. These controls exist for the dormant account mode and are **not** product claims: scrypt passwords (`auth.py`), HMAC-stored sessions with 14/90-day expiry and a `__Host-` cookie (`control.py`, `auth.py`), hashed fragment-delivered invite and reset links, three-part CSRF checks (`auth.py` `csrf_problem`), per-workspace isolation walked by `tests/test_isolation.py`, and hardened upload parsing (`documents.py`). Before account mode is ever deployed, its sign-in UI must stop asking for a client key and it needs its own review.
