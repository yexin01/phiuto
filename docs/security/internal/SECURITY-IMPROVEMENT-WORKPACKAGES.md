# Phiuto security plan — work packages by cluster (detail file)

> **INTERNAL.** Companion to `SECURITY-IMPROVEMENT-PLAN.md`, which holds the decisions, the gate roadmap and the merges. Drafted 2026-10-05 by seven cluster drafters from fact-checked research and skeptic-checked code review. 75 packages overlap on purpose: the main plan merges them (for example C1-05, C2-04, C3-01, C5-04 and C7-01 are one fix). `file:line` references date from 2026-10-05; re-verify before acting. Status of every package: `proposed`.
>
> **Update 2026-12-26:** PixelRAG is withdrawn and its adapter removed (`docs/adr/0014`), so no package below has anything left to do for it.

# C1 - Anonymous abuse, spend control and availability of the public scout

Date 2026-10-05. Status of evidence: code claims come from the 2026-10-05 read-only review (baseline/public-api.md, baseline/ops-live.md, skeptic file VERIFIED.md); web claims come from the audited research notes. Nothing has run live: every cost figure is an estimate and the meter is an estimate, not a bill.

**Shape of the plan.** The in-app wallet design is further along than the register says: spend is reserved before a scout starts, crash keeps the full reservation, retries are metered per attempt, timeouts and 5xx are booked at worst case, search fee follows the tool, SSE and connection caps exist, boot refuses to start without a daily ceiling (verified in code by the reviewer: tenancy.py:977, llm.py:193-279 and 817-864, publicplane.py:64, hosting.py). What is missing is (a) the provider-side hard cap the whole design leans on, (b) a way to stop the service while it is running, (c) a deployable public stack that proves those protections on the production path, (d) any edge layer in front of the in-app buckets, and (e) proof that the meter matches the bill.

### SEC-C1-01 - Provider-side hard cap on a dedicated OpenAI project
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| A | P0 | S | critical | founder | money (prepaid credit amount) |
**Why.** The in-app ceiling is an estimate; the only hard cap is what OpenAI refuses. ops-05 says the prepaid-credit step "is a founder action not yet done". OpenAI documents a monthly spend limit per org/project that returns 429 with `project_spend_limit_exceeded`, but enforcement is not instant.
**Do.**
1. Create a dedicated OpenAI project for the public scout (no other use). Create the operator key inside it.
2. Set the project monthly spend limit to a number the founder can lose (suggest 2x the intended first-month spend); keep prepaid credit with auto-recharge OFF at a similar size.
3. Set budget/usage email alerts to a mailbox a human reads (note ops-03: phiuto.com has no MX today, so use an existing external mailbox).
4. Record the key owner, limit and date in docs/security/FOUNDER-ACTIONS.md B2 (dashboard action; no code).
5. Confirm in the dashboard whether per-project model allowlists and restricted-key scopes exist; the audit could not verify scope names.
**Done when.** Screenshot or written note of project limit, credit balance, auto-recharge off, alert recipient; and one deliberate drill with a tiny limit on a test project shows `llm.py` ends the run as failed with the closed error vocabulary (see WP 06 step 4).
**Depends on.** none.  **Trade-offs.**
- A hit cap takes the whole service down (that is the point) so WP 02/03 must make that state honest to visitors.
- Enforcement lag means overshoot of a few minutes of spend is possible.
**Evidence.** ops-05; pub-03 (breaker); [OpenAI spend limits](https://developers.openai.com/api/docs/guides/spend-limits) (undated, verified); [OWASP API4:2023](https://api-security.owasp.org/) unrestricted resource consumption (2023, verified).

### SEC-C1-02 - Runtime kill switch, degraded mode and provider breaker
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| A | P0 | M | high | agent-session | none (backend/phiuto only; no new dependency) |
**Why.** pub-03 (low/medium, read-and-traced, skeptic "not verified"): `_gate` has reasons closing, daily_cap, visitor_*, storage, concurrency, but no operator-paused state; the only lever is edit env and restart, which kills live scouts and leaves their full reservation counted. `insufficient_quota` ends each run as failed (llm.py:808-812) but admission keeps accepting and reserving. Real-world pattern: a spent key or provider outage turns into a silent failure loop.
**Do.**
1. Add a control-plane flag (row in control.py, or flag file) read by `_gate` in tenancy.py:1098-1128 and reported as reason `paused`; admin CLI verbs `pause` / `resume` that do not touch in-flight runs.
2. Add a breaker: after N consecutive runs ending in `LLMFatal` (quota, auth), reason `provider_down`, auto half-open after a cooldown; show both words on `/api/health` using the existing reason vocabulary the site already renders.
3. Add a "drain" option: stop admission, let live scouts finish within the wall clock.
4. Tests: table-driven on the real `start_public` path (not `_gate` alone), mutation-checked by deleting the read of the flag.
**Done when.** `pytest backend/tests -k pause` is green AND the mutation check goes red; a smoke leg (WP 04) starts a scout, pauses, sees the next start refused with `paused`, the live scout completes, and `/api/health` shows the reason.
**Depends on.** none (feeds WP 03, 04).  **Trade-offs.**
- A pause flag is an admin surface: it must be CLI/host-local only, never an HTTP route.
- Breaker thresholds are guesses until WP 06 produces real failure data.
**Evidence.** pub-03, ops-05, imp-02 (public-api); availability-provider-failure-dishonest-and-no-breaker = partial; [OpenAI spend limits](https://developers.openai.com/api/docs/guides/spend-limits) (undated).

### SEC-C1-03 - 3 a.m. operations runbook, alerts and external probe
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| A | P0 | S | high | mixed | founder (who is on call; mailbox) |
**Why.** ops-05 (medium): BREACH-RUNBOOK is a GDPR runbook with [TO FILL] owners; INCIDENT-RESPONSE is repo compromise. Nothing says how to stop spending. ops-06: bus factor of one. availability-no-self-healing-no-alerting = open: refusal counts go to a log line only.
**Do.**
1. Write docs/security/OPERATIONS-RUNBOOK.md: symptom to lever table; levers in order: WP 02 pause, lower `PHIUTO_MAX_DAILY_SPEND_EUR` and restart (state the cost: in-flight runs die and keep their reservation), revoke key then reissue, `docker compose stop app` (or the Vercel equivalent from WP 07). Exact commands, expected output, in-flight behaviour. Link from the first lines of both existing runbooks.
2. State honestly that the compose path has no access log (Caddyfile:6-9), so source attribution is by refusal-reason counts only; decide whether that trade is kept.
3. External uptime probe on `/healthz` and `/api/health` (free tier is enough; detect-minimum-signals research names Healthchecks free tier of 20 jobs) alerting a named human; alert on refusal reason `daily_cap` or `paused`.
4. Name a second person or a sealed written copy of the levers (ops-06).
**Done when.** Each lever rehearsed once on the offline smoke stack with timings written into the runbook; a probe failure produces a message on the founder's phone within 5 minutes (drill: stop the container).
**Depends on.** SEC-C1-01, -02.  **Trade-offs.**
- Rehearsal costs half a day but is the only proof the lever works at 3 a.m.
- Healthchecks pricing/features beyond the free tier were only partly verified; do not budget money on it.
**Evidence.** ops-05, ops-06, imp-01/imp-03 (ops-live); [detection-response research, healthchecks](https://healthchecks.io/pricing/) (audit: verified free tier 20 jobs, 2026-10-05 audit).

### SEC-C1-04 - A deployable public-mode stack with a smoke test that proves the production path
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| A | P0 | M | high | agent-session | check backend/deploy against hard-stop-paths.json first; founder decision on hosting (Vercel vs compose) |
**Why.** ops-01 / infra-public-deploy-path-missing = open: docker-compose.yml:62 hard-codes `PHIUTO_MODE: hosted`, which wins over env_file; no public smoke leg. Every wallet protection verified above sits behind boot gates that only exist in public mode, so today none of them has a reviewed deployment path. Lesson 1 of the brief (guards one layer too high): green offline tests are not evidence about the path traffic takes.
**Do.**
1. Add a public profile to backend/deploy (mode set explicitly with no default; `PHIUTO_CLIENT_ORIGIN`, ceiling, visitor share, `FORWARDED_ALLOW_IPS` equal to the Caddy address).
2. Extend deploy/smoke.py with a public leg: spoofed XFF from outside is ignored; `/docs`, `/ui`, `/` are 404; the 6th start in an hour is 429; the 101st stream is refused; `/api/health` shows no money.
3. Run the load and abuse drill (imp-05): 100 concurrent clients over 100 fake addresses with a fake LLM; record which of run slots, stream gauge, event-loop lag (pub-04) or SQLite lock waits trips first and what the visitor sees.
4. Add a slowloris drill against Caddy (`read_header` default 1m, `read_body` no default, `read_body_idle` default 1m per audit; the app's 3 s/8 s clock is the real defence).
5. Add `ulimits: nofile` and a Caddy `request_body max_size` (infra-fd-exhaustion, infra-defence-in-depth-gaps = open).
6. If hosting becomes the Vercel design, repeat the same assertions there; the design is unapproved with unverified spikes (ops-07).
**Done when.** `python backend/deploy/smoke.py --public` (name to be chosen) passes against the built image; the same legs fail when XFF trust is set to `*` (mutation check).
**Depends on.** SEC-C1-02 (pause leg).  **Trade-offs.**
- If Vercel is chosen, parts of this are throw-away; keep the assertions, not the compose file.
- Drill numbers are for a laptop, not the real host; label them so.
**Evidence.** ops-01, imp-04, imp-05, infra-fd-exhaustion, public-sse-unbounded = fixed (control to keep); [Caddy options](https://caddyserver.com/docs/caddyfile/options) (undated, verified); [uvicorn settings](https://uvicorn.dev/settings/) (undated, verified; keep-alive 5 s).

### SEC-C1-05 - Close the third-party spend and data side door (Jev, optional vendors) in public mode
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| A | P0 | S | medium | agent-session | founder decision on TypeSafe use; TypeSafe terms/DPA unread (counsel/founder) |
**Why.** pub-01 / ops-02 (medium, read-and-traced): a `TYPESAFE_API_KEY` copied from backend/.env switches Jev on in public mode (engine.py:339, config.py:285,353-356; hosting.py:350 refuses only PIXELRAG). Jev spend is booked after the answer, never held (jev.py `note_spend`), so it escapes the wallet design. pub-05: `PHIUTO_CAPTURE_XHR`, `PHIUTO_DOH`, `TYPESAFE_BASE_URL` accepted silently. Privacy aspects belong to another cluster; here the point is spend and an unmetered path.
**Do.**
1. In hosting.py public boot checks, refuse `TYPESAFE_*`, `PHIUTO_USE_JEV`, `TREG_TOKEN`, `PHIUTO_PEOPLE_PROVIDER`, `PHIUTO_CAPTURE_XHR`, `PHIUTO_DOH` unless an explicit `PHIUTO_PUBLIC_ALLOW_<vendor>` is set (and the boot log lists active recipients).
2. Clear the key and `use_jev` in `run_settings` for public mode so the SDK path cannot see them.
3. If Jev is later allowed, add an admission hold for its worst-case spend so it counts inside the ceiling.
4. Table-driven boot test (imp-01) over every integration env var, asserting refuse/ignore/allow on the `run_settings` output.
**Done when.** `pytest backend/tests -k public_boot` red when any refusal line is deleted, green otherwise.
**Depends on.** none.  **Trade-offs.**
- A refusal can stop a boot on a shared env file; that is intended and cheap.
**Evidence.** pub-01, pub-05, ops-02, ops-08, imp-01, imp-07 (ops-live). Doc claim only: SECURITY-OVERVIEW says third-party flows are limited to listed subprocessors; reviewer found this untrue for Jev.

### SEC-C1-06 - Prove the meter against the bill, and a first watched live run protocol
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| A | P0 | M | high | mixed | money (small real spend); needs a separate admin/usage key; vendor terms unread |
**Why.** "A single call may still pass the ceiling by one worst case and the estimate is not reconciled with the real OpenAI bill; Jev and treg costs are not held" (public-api claims vs reality). Nothing has run live, so price table, Fast-mode estimate, web_search per-call fees and retry behaviour are untested guesses. Unknown models price high (config.py:133-151), which is the safe side, but staleness the other way (GPT-6 price table stale per memory) is possible.
**Do.**
1. Add an admin command `phiuto admin reconcile` that compares sum of `run_spend` to the project's OpenAI usage/costs for the same window and exits non-zero when real exceeds estimate by more than a set percentage (imp-03). Use a separate admin-scope key, never the run key; this makes the one live call per day outside the scout path.
2. First live run, watched, on the dedicated project with a deliberately tiny limit (WP 01): one scout, daily ceiling set very low, pause switch tested live.
3. Record per scout: tokens by model, number of search tool calls, retries, estimated vs actual euros, wall clock, Chromium renders.
4. Deliberately hit the cap (tiny project limit): confirm the run fails honestly, the breaker opens, the reservation stays counted, `/api/health` says why.
5. Kill the process mid-scout: confirm reservation survives (tenancy.py:1668) and the daily total does not shrink.
6. Write the measured numbers to docs (labelled measured, with date) and only then replace estimates in buyer-facing claims.
**Done when.** A one-page table of estimated vs billed spend for at least 10 scouts across at least 3 target sites, with the worst-case ratio stated; reconcile command exit status documented.
**Depends on.** SEC-C1-01, -02, -03, -04.  **Trade-offs.**
- Real money and a live key: do it with a cap you can lose.
- Ten scouts is a sample, not a guarantee; keep the 25 percent visitor share and ceiling conservative until more data.
**Evidence.** llm-04/availability-meter-misses-billed-work = fixed; imp-03, imp-07; [OpenAI safety best practices](https://developers.openai.com/api/docs/guides/safety-best-practices) (undated, verified: limit output tokens).

### SEC-C1-07 - Edge layer in front of the in-app buckets (client-IP trust, WAF rate limit, platform spend cap)
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B | P1 | M | high | mixed | founder decision on hosting (Vercel API unapproved); Vercel plan tier |
**Why.** ops-07 (medium): on the Vercel design "no edge layer exists" and a sandbox per anonymous start moves denial-of-wallet to Vercel's own bill. On compose, Caddy has no limiter. In-app buckets are keyed per visitor tag and evict oldest (api-03 partial), so rotating addresses are only bounded by the daily ceiling.
**Do.**
1. Client IP trust: the app boot already demands that XFF trust name a non-loopback proxy. Record, per hosting choice, which header is authoritative. Vercel documents `x-forwarded-for` as the client public IP and overwrites it; `x-vercel-forwarded-for` and `x-real-ip` are described as identical to it; Trusted Proxy is Enterprise only. Caddy trusts no proxy by default. Add a smoke assertion (WP 04) that a forged header is ignored.
2. If Vercel hosts the API: set Spend Management with a hard pause and alerts at 50/75/100 percent. Note it pauses only production deployments after a delay of several minutes and does not stop AI Gateway usage, so it is a backstop not a control.
3. WAF rate-limit rule on the start path and health (keys IP or JA4, windows 10 s to 10 min; Hobby 1 rule, Pro 40; counters are per region, so the limit is not global).
4. Optionally BotID Basic (free) on the start path; Deep Analysis is $1 per 1000 `checkBotId()` calls on Pro. Whether BotID works for a cross-origin call from the static site to the API was NOT verified in the audit: spike before relying on it.
5. Document that edge rules are in addition to, not instead of, the in-app ceiling.
**Done when.** From a test machine, a burst of N start requests gets 429 from the edge before the app logs a refusal; the Vercel spend pause drill (set a tiny amount in a test project) shows the 503 DEPLOYMENT_PAUSED response and the delay measured.
**Depends on.** hosting decision; SEC-C1-04.  **Trade-offs.**
- Per-region counters weaken a rate limit; do not describe it as global.
- Vercel features beyond free tier cost money; order of magnitude is low tens of dollars a month for Pro, unverified for this account.
**Evidence.** ops-07, api-03, availability-shared-bucket-behind-proxy-or-nat = fixed; [Vercel request headers](https://vercel.com/docs/headers/request-headers) (2025-12-13); [Vercel Spend Management](https://vercel.com/docs/spend-management) (2026-09-18); [Vercel WAF rate limiting](https://vercel.com/docs/vercel-firewall/vercel-waf/rate-limiting) (2026-08-28); [Vercel BotID](https://vercel.com/docs/botid) (2026-06-16); [Caddy options](https://caddyserver.com/docs/caddyfile/options) (undated).

### SEC-C1-08 - Slot monopoly and address-pool abuse: monitor, fair-share, honest queue
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B | P1 | M | medium | agent-session | founder decision on waiting-list UX |
**Why.** pub-06 / pub-07 (low, read-and-traced): visitor identity is an IPv6 /64 bucket, `PHIUTO_MAX_RUNS` defaults to 3, a visitor share is 0.25, so three addresses hold every slot for up to the 45 minute wall clock and four tags reserve the whole day. auth-02 = open (a /48 gives 65,536 buckets); dormant while the deploy publishes IPv4 only.
**Do.**
1. Count settled cost, not reservation, toward per-visitor share, so cheap scouts do not exhaust the day (pub-06 fix).
2. Emit refusal reasons per hour as a log line the WP 03 probe or a cron can read (monitor first; there is no data on real abuse yet).
3. Make the concurrency refusal a queue or "try again in about N minutes" answer rather than a flat refusal; shorten wall clock for scouts that make no progress.
4. Before any AAAA record is added: decide the IPv6 bucket width (the /56 suggestion in the register is the author's judgement, not source-backed; Cloudflare's "IP with NAT support" wording does not address IPv6 prefixes) and add a test.
**Done when.** Drill in WP 04 with three addresses holding slots shows honest visitors getting the queue answer, and a regression test fails if an AAAA record is added with the /64 key still in place.
**Depends on.** SEC-C1-04.  **Trade-offs.**
- Settled-cost accounting delays enforcement; keep reservation as the hard ceiling and use settled cost only for share.
**Evidence.** pub-06, pub-07, auth-02, public-ceiling-and-slot-exhaustion = partial.

### SEC-C1-09 - Proof-of-work or challenge on scout start (decision, not default)
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| C | P2 | M | high | founder | founder decision (privacy, accessibility); counsel for any consent-banner question; possible new dependency |
**Why.** No bot friction exists on the start path. Rotating residential addresses defeat per-address buckets; only the daily ceiling bounds the damage and then honest visitors are locked out until UTC midnight (pub-06).
**Do.**
1. Founder chooses: none (rely on WP 01/02/07), self-hosted proof-of-work (Altcha is described as cookie-free, open source core, licence not stated in the audited page), or a managed challenge (Turnstile, or BotID).
2. If PoW: implement server-side verification in Python with no new dependency if possible (a hash challenge is small); the site is static and has no backend, so the challenge must be fetched from the engine API and solved in the browser without adding an npm package.
3. Gate only the start call; measure solve time on a low-end phone.
**Done when.** Decision recorded as an ADR; if built, a script that skips the challenge gets a refusal before any reservation is taken.
**Depends on.** SEC-C1-07 results (is edge friction enough?).  **Trade-offs.**
- PoW costs the attacker CPU, not money; the benefit against rotating addresses is the author's reasoning, not source-backed.
- "Cookie-free so no consent banner" is a legal conclusion that needs review; do not state it.
**Evidence.** pub-06; [Altcha docs](https://altcha.org/docs) (undated, partly); [Cloudflare Turnstile](https://developers.cloudflare.com/turnstile/) (undated, partly).

### SEC-C1-10 - Keep the wallet invariants true as features ship (continuous)
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| D | P3 | M | high | agent-session | none; backend/pyproject.toml is HARD STOP if a dependency is ever needed |
**Why.** The 2026-09-23 lesson: green tests that covered the branch production never takes. New spend-bearing features landed on 2026-10-03/05 (Jev at eight seams, adaptive discovery, PixelRAG, a roadmap with continuous watchers) without being gated against the wallet.
**Do.**
1. Rule in the engineering checklist: every new paid or third-party call must go through the meter (hold before, book after, including retries) or be refused in public mode; add a grep-style test that lists every outbound client construction and fails on an unlisted one.
2. imp-06: make `create_app` refuse to start if more than one worker is detected, so launching uvicorn directly cannot split the ceiling.
3. Compose conformance tests (imp-04 ops-live): nofile ulimit, mode without default, Caddy body cap; mutation-check each.
4. Price-table staleness check: a dated field in config.py and a CI warning when older than N days; update SECURITY-OVERVIEW item 7 to match the code (imp-07 public-api).
5. Roadmap features (continuous watchers, webhooks) need their own spend design before they ship in public mode: they turn one-shot cost into recurring cost.
**Done when.** A new outbound client added without the meter fails the test; a second worker refuses to boot.
**Depends on.** none.  **Trade-offs.**
- Allowlist tests can annoy; keep the list in one file with a comment saying why.
**Evidence.** imp-06, imp-07 (public-api); imp-04 (ops-live); lessons in BRIEF section 3; [Prompt Security, denial of wallet](https://www.prompt.security/blog/denial-of-wallet-on-genai-apps-ddow) (2024-01-07, partly: wording "no single prompt, user, or agent should be able to trigger unbounded work"; no dollar figures).

## Not recommended
- **Per-target-domain caps and a takedown path as "evidence-backed".** The only source (Prompt Security) does not support them; they are design judgement and belong to the privacy cluster, not wallet control.
- **Reading Vercel Spend Management as a hard cap.** Verified docs say it pauses production deployments only after a delay of several minutes and does not stop AI Gateway usage; treat it as an alarm.
- **Trusted Proxy / Enterprise tier for IP trust.** Enterprise only; a forged-header smoke test plus the existing boot refusals is cheaper.
- **Account system or sign-in to rate-limit.** Contradicts the founder decision (no accounts in production).
- **Any npm CAPTCHA/PoW widget on the site.** Violates the no-new-npm-dependency rule; use a platform feature or hand-written code.
- **IPv6 /48 or /56 tiers adopted now as sourced advice.** Unsourced opinion and IPv6 is dormant; decide when an AAAA record is planned (WP 08 step 4).
- **A dollar-figure incident claim.** No real denial-of-wallet incident with a dollar figure was found; do not cite one.
- **Tuning thresholds (breaker N, share 0.25, ceiling) before WP 06 produces data.**

## Open questions for the founder
1. Hosting: compose host or Vercel Functions + Sandbox? WP 04 and 07 change shape; the Vercel design is unapproved (ops-07, six or seven unverified spikes). Overlaps cluster on hosting architecture.
2. What amount of money are you willing to lose in the first month? It sets the OpenAI project limit, prepaid credit and daily ceiling.
3. Who is the second person for the kill switch (ops-06), and which mailbox receives alerts while phiuto.com has no MX (ops-03, mail cluster)?
4. Do you want visitor friction (WP 09) at launch, or only after the first abuse is seen?
5. Is TypeSafe/Jev to be used in public mode at all? Terms and DPA are unread (vendor and privacy clusters).
6. Evidence I could not find: any real OpenAI per-scout bill (nothing has run live); whether the OpenAI dashboard offers per-project model allowlists; whether BotID protects cross-origin calls from the static site; the 503/overload behaviour of the OpenAI API (the audit did not check it); whether backend/deploy is in hard-stop-paths.json (check before WP 04).
7. Compose-path trade: no access log means no forensic record of an abuse source (Caddyfile:6-9). Keep that privacy choice, or add a short-lived hashed-IP counter?


---

## Cluster C2 - Hostile content: SSRF and egress, browser isolation, prompt injection, output integrity

Draft 2026-10-05. Read-only review; nothing implemented, nothing run live. Status key: "verified in code" = I re-read the line on 2026-10-05; "register/review" = from the code-review notes (only egress-01 got a full skeptic confirmation, int-01 was narrowed to medium, the rest are read-and-traced but not skeptic-verified); "web" = audited source.

**Shape of the plan.** The SSRF core (per-run pinning proxy, bounded resolver, address policy) holds against every form the reviewer tried; the remaining risk is one layer down. The server can be frozen by a hostile page (egress-01, reproduced), the renderer runs without its sandbox by default (verified in scraping.py:358-364), the public-mode egress gates have no deployment that runs them (egress-05), and Jev is a new egress and data path that skips the existing fences (int-01, jev-01, jev-02). Prompt injection cannot be filtered away (UK NCSC 2025-12-08; "Attacker Moves Second" 2025-10-10), so the plan favours architecture: one choke point for untrusted text, a boot refusal and an egress canary for the network, and corpus tests on the real path.

### SEC-C2-01 - Make one hostile HTML attribute unable to freeze the server
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| A | P0 | S | high | agent-session | none (backend/phiuto is not a HARD STOP path) |
**Why.** `_LOGO_SUFFIX` in htmltext.py:60 (verified in code) is quadratic on a long run of dashes or colons in an `<img alt>`: 1.0 s at 10k chars, 7.6 s at 40k, page cap 2.5 MB; sre holds the GIL so the event loop and the wall-clock watchdog stall for every run (egress-01, skeptic confirmed, high). The 2026-09-29 ReDoS fix covered only dom._SPLIT, so this is the same class arriving again with commit 8929cad.
**Do.**
1. In htmltext.py `_logo`, slice the attribute to a small bound (for example 4x `_MAX_LOGO`) before any regex and skip longer values; rewrite the suffix match without the leading unbounded class (strip trailing separators first, then test the ending).
2. Add a class-level guard: a single test that feeds a 200k-character hostile string (dashes, colons, spaces, repeated tags, nested brackets) to every regex-using function in htmltext.py, dom.py, deliver.py and publicview/namesafe, each under a time budget (say 50 ms).
3. Mutation-check: run the new test against the old pattern and confirm red.
4. Optional second layer: cap text length per attribute and per node inside `extract()`.
**Done when.** `cd backend && uv run pytest -k redos` is green, and reverting the pattern turns the new test red. A 300 KB `alt` page extracts in under 100 ms.
**Depends on.** none.  **Trade-offs.**
- A length slice can drop a legitimate very long alt (harmless for logo detection).
- A timing test can flake on a slow CI box; use a ratio against a short input rather than an absolute time.
**Evidence.** egress-01; register injection-redos-dom-split and injection-redos-citation (fixed, same class). Doc claim only for the 2026-09-29 fix scope; the 7.6 s figure is the reviewer's measurement.

### SEC-C2-02 - Turn the Chromium renderer sandbox into a proven boot condition
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| A | P0 | M | critical | mixed | founder decision (accept a no-sandbox render tier, or require the seccomp profile); deploy files are not HARD STOP |
**Why.** scraping.py:358-364 (verified in code) says Playwright launches Chromium with the renderer sandbox off unless `PHIUTO_CHROMIUM_SANDBOX=1`, and it is off by default; nothing proves the Scraper-built browser is sandboxed, because sandbox-probe.py launches Playwright itself (egress-07). Five Chrome zero-days were reported exploited in the wild in 2026 up to 9 June (SOC Prime, single vendor, 2026-06-09), and a hostile target page is exactly the delivery vector.
**Do.**
1. Decide: public mode requires the sandbox (recommended). Playwright's Docker page says to use a seccomp profile and a non-root user for untrusted sites and that running as root disables the sandbox.
2. Add to hosting.py a public-mode boot refusal when `chromium_sandbox != "1"`, mirroring the existing NO_PROXY refusal.
3. Add a boot-time probe that launches through the real Scraper path and reads the renderer's actual state (for example `chrome://sandbox` text or process args) rather than the probe-script path; refuse to boot on failure.
4. Add a unit test that the argv built on the Scraper path lacks `--no-sandbox` when the flag is on (mutation-check by flipping it).
5. Write the compose/seccomp/non-root recipe into backend/DEPLOY.md.
6. If the founder instead accepts no sandbox, record it in EVIDENCE.md section 8 and make the Vercel Sandbox microVM (SEC-C2-11) the compensating boundary; never describe the renderer as sandboxed.
**Done when.** Public-mode boot with the flag off exits non-zero with a named reason; on a real host the probe passes; the argv test is red against the unsandboxed build.
**Depends on.** founder decision.  **Trade-offs.**
- Without the seccomp profile Chromium refuses to start, so a mis-set host stops rendering JS pages (availability for safety).
- Whether the sandbox works inside a Vercel Sandbox microVM is unverified; a spike is needed.
**Evidence.** egress-07; register infra-chromium-inherits-secrets (fixed, env allowlist limits the blast radius). [Playwright Docker](https://playwright.dev/docs/docker) (undated); [SOC Prime on CVE-2026-11645](https://socprime.com/blog/cve-2026-11645-chrome-zero-day-vulnerability-exploited-in-the-wild/) (2026-06-09, single vendor; the claim that Playwright 1.61's bundle lags the fix is the note author's inference).

### SEC-C2-03 - Public-mode egress canary on the real path, plus a deployment that runs the gates
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| A | P0 | M | high | agent-session | founder decision on the first-run host |
**Why.** The only built stack sets `PHIUTO_MODE=hosted` (docker-compose.yml:62, fly.toml:60), so the public-only egress attestation, metadata tripwire and daily-ceiling gates never run on it (egress-05); the firewall returns early for everything inside Phiuto subnets including the bridge gateway, blocks only six ranges and has no self-test beyond one dial of 169.254.169.254:80 (egress-07). This is the "guard one layer too high" lesson: the guards exist, nothing shows they sit on the production path.
**Do.**
1. Add a public-mode compose profile/file (or flip the default) so the first live run boots `PHIUTO_MODE=public` and the gates execute.
2. Replace the single metadata dial with a boot canary that, through the production Scraper path (curl tier and Chromium tier), tries: 127.0.0.1, the Docker bridge gateway/host, 169.254.169.254, RFC1918, 0.0.0.0/8, 100.64/10, 198.18/15, 240/4, and an IPv6 loopback/ULA; every attempt must be refused; any success refuses boot. Test over the Chromium tier as well, since it is a separate path.
3. Extend egress-firewall.sh ranges (0.0.0.0/8, 192.0.0.0/24, 198.18/15, 240/4) and decide IPv6 explicitly (drop all or mirror).
4. Re-run the canary on a schedule while up (hourly) and on an unexpected result alert through the operator channel; keep the result in /health.
**Done when.** On the real host, `docker compose up` in public mode with the firewall deliberately removed refuses to boot; with it on, the canary log lists every target as refused.
**Depends on.** SEC-C2-02 (same boot gate code).  **Trade-offs.**
- The canary only proves what it dials; it does not prove an unknown range is blocked.
- Hourly probing adds a trivial load; keep targets internal only (never a third-party host).
**Evidence.** egress-05, egress-07; register ssrf-05 (fixed in code at hosting.py:479, unverified on the real path), egress-01..11 reconciliation. [OWASP SSRF cheat sheet](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html) (undated) supports the general threat only; the canary design is my proposal, not a sourced practice.

### SEC-C2-04 - Gate Jev (TypeSafe) behind a boot refusal and the hardened client
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| A | P0 | S | medium | agent-session | founder/counsel decision on the TypeSafe DPA (terms unread, unsigned) |
**Why.** engine.py:339-346 builds a JevClient whenever `TYPESAFE_API_KEY` is present and `PHIUTO_USE_JEV` defaults true; hosting.py refuses PIXELRAG but nothing for TypeSafe, so copying backend/.env into a production env file would send every visitor's page excerpts and the Bearer key to an unreviewed processor, possibly to any `TYPESAFE_BASE_URL` over http (int-01 narrowed to medium by the skeptic, jev-02, egress-06). The Jev client also lacks `trust_env=False`, a response cap and a total deadline (int-03), unlike ApiClient.
**Do.**
1. In hosting._internet_facing_problems refuse, in public and hosted modes, `TYPESAFE_API_KEY`, `TYPESAFE_BASE_URL` and `PHIUTO_USE_JEV` unless an explicit `PHIUTO_ALLOW_JEV=1` is set, and require an https URL on an allow-listed host when it is.
2. run_settings (tenancy.py:260-272) should force `use_jev=False` for public runs unless the allow flag is set.
3. Build the JevClient through the same hardened factory as ApiClient (trust_env False, response byte cap, total deadline, no redirects), and run its error text through redact.scrub with the new vendor credential shapes (int-02, jev-04).
4. Bound Jev fan-out per run and admit its spend before the call (jev-03; coordinate with the wallet cluster).
5. Add a public-mode boot test per switch (mutation-check by removing each refusal).
**Done when.** `PHIUTO_MODE=public` with `TYPESAFE_API_KEY` set and no allow flag fails to boot with a named reason; a test shows a 50 MB Jev response is cut at the cap.
**Depends on.** TypeSafe DPA decision (SUBPROCESSORS.md entry); wallet cluster for spend admission.  **Trade-offs.**
- Jev stays off in public mode until the processor decision is made, which loses its quality gains there.
- Local mode keeps the key working; the refusal must not break the local demo.
**Evidence.** int-01, jev-02, egress-06, int-02, int-03, jev-03, jev-04. Doc claim only: ADR-0018 states what is sent; TypeSafe terms were not read.

### SEC-C2-05 - Chromium and Playwright patch SLO with a freshness check
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B | P1 | M | high | mixed | HARD STOP paths (CI workflows, backend/pyproject.toml, backend/uv.lock): founder approval via the approval flow |
**Why.** Register items infra-chromium-patch-cadence and supplychain-chromium-download-unverified are still open; the browser downloads at build time without a checksum check and nothing says how fast a Chromium fix must land. Playwright 1.61 bundles Chromium 149.0.7827.55 while the V8 zero-day CVE-2026-11645 was fixed in 149.0.7827.102 (SOC Prime; combining the two is an inference, whether a later Playwright patch ships the fix was not checked).
**Do.**
1. State a patch SLO in the runbook: an actively exploited Chromium CVE gets a rebuild within 72 hours, others within 14 days (proposal numbers, not sourced).
2. Add a check to the existing weekly audit workflow that compares the bundled Chromium version (from the Playwright release notes) with the latest stable and fails or opens an alert when behind; proposal only, touches .github/workflows (HARD STOP: propose, state blast radius = CI only, wait for approval).
3. Pin the Chromium download digest in the image build, or verify the archive hash; record it in docs/SUPPLY-CHAIN.md.
4. Keep the emergency kill switch: the ability to disable the JS render tier (curl-only) within minutes, per SEC-C2-02 and the incident sheet.
**Done when.** A drill: bump a test version down, the weekly check fails; the image build fails on a hash mismatch.
**Depends on.** SEC-C2-02; the supply-chain cluster for the emergency patch lane.  **Trade-offs.**
- A Playwright bump may change Scrapling behaviour; the freeze procedure (cooldown 14 days) conflicts with a 72 h SLO and needs a written exception path.
- Overlaps the supply-chain cluster.
**Evidence.** register infra-chromium-patch-cadence, supplychain-chromium-download-unverified; [SOC Prime](https://socprime.com/blog/cve-2026-11645-chrome-zero-day-vulnerability-exploited-in-the-wild/) (2026-06-09); [Playwright release notes](https://playwright.dev/docs/release-notes) (undated; v1.61 = 149.0.7827.55).

### SEC-C2-06 - Stop the render tier being a blind request relay, and add a cross-run per-domain limiter
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B | P1 | M | medium | agent-session | none; the crawler UA wording touches counsel (privacy cluster) |
**Why.** A rendered page may send any method (POST) to any public host on 80/443 through Phiuto's proxy, up to 192 connections, with no per-destination rate or byte budget (egress-03, scraping.py:278-293, egress.py:335-361); politeness is per Gateway, so N concurrent runs aimed at one third-party domain give N times the rate (egress-04). A hostile visitor can therefore make Phiuto's IP the source of requests to a victim, and the operator carries the reputation.
**Do.**
1. In the route guard and the proxy, allow only GET and HEAD for subresources of rendered pages (non-GET only for the top-level navigation if needed); refuse others and count them.
2. Add a per-run byte budget and a per-destination request budget in egress.py.
3. Add a process-wide per-domain limiter (token bucket) shared by all Gateways, keyed on registrable domain, with a global default (for example 1 request/second/domain, a proposal number).
4. Send a UA with a product token and an info URL; honour robots 5xx as full disallow and 4xx as allowed (RFC 9309). Treat 429 as back-off by policy, not as an RFC rule.
5. Tests drive a real Scraper plus a local hostile page that POSTs and fans out; mutation-check each cap.
**Done when.** The hostile fixture's POST is refused and logged, and three concurrent runs against one domain stay under the global rate.
**Depends on.** none.  **Trade-offs.**
- Some legitimate pages use POST for analytics or consent; blocking them is harmless for scouting but may break a rare form-gated page.
- A global limiter slows concurrent runs on popular domains (for example a shared directory site).
**Evidence.** egress-03, egress-04. [RFC 9309](https://www.rfc-editor.org/rfc/rfc9309.html) (2022-09); [PortSwigger SSRF](https://portswigger.net/web-security/ssrf) (undated) for the relay threat in general.

### SEC-C2-07 - Move the DOM and resource guard out of the page's world, and cap the renderer
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B | P1 | M | medium | agent-session | none |
**Why.** The DOM-size guard (scraping.py:520-526) runs in the hostile page's own JavaScript world, measures nodes and textContent (not attributes or comments), can be defeated by monkeypatching getters, and fails open if the action throws; the post-check `oversized()` (gateway.py:556) runs after the content crossed CDP (egress-02). Scrapling's defaults weaken renderer controls and a browser whose close times out is abandoned, not killed (egress-08); the register notes availability-render-branch-no-size-cap as partial.
**Do.**
1. Enforce size outside the page: use Playwright's response and route handlers for byte budgets, and measure the serialised result in Python with a hard cut at the CDP boundary where possible; make the guard fail closed (exception means discard the page).
2. Kill the Chromium process group when close times out; add `--js-flags=--max-old-space-size=...` and a renderer count limit; remove the throttling-disabled defaults where they are not needed.
3. Add a memory ceiling on the container/cgroup so one page cannot take the host (sizes to be measured; none exist yet).
4. Test with a fixture that patches `textContent` and builds a 5M-node DOM; mutation-check.
**Done when.** The hostile fixture is discarded without stalling other runs and the Chromium process tree is gone afterward (`pgrep` empty).
**Depends on.** SEC-C2-01 (same availability class).  **Trade-offs.**
- Flag changes can break some pages; run the offline render corpus before and after.
- Real memory sizing needs a live measurement that does not exist yet.
**Evidence.** egress-02, egress-08; register availability-render-branch-no-size-cap (partial), ssrf-06 (partial).

### SEC-C2-08 - One choke point for untrusted text, enforced by an inventory test
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B | P1 | M | high | agent-session | none |
**Why.** untrusted.py/shown.py fence page text for the OpenAI path, but Jev calls take raw page text (qualify.py:287 and :523, research.py:355, proposition.py:57-59, signals.py:159 and :663), and excerpts reach Jev without the personnummer mask (jev-01, int-05). The model-facing rule should be the Meta "Rule of Two" for agents (Meta, 2025-10-31; Willison "lethal trifecta", 2025-06-16): Phiuto reads untrusted content and can reach sensitive data, so it must not also have a free outbound channel; that is what shown.py and the proxy provide, and a new vendor seam silently bypassed it.
**Do.**
1. Route every call that sends page-derived text to any model or vendor (OpenAI, Jev, future people-data or CRM seams) through one function in untrusted.py that fences, masks personnummer and caps length.
2. Add an inventory test: an AST scan (or a call-recording fixture) that fails if any module under backend/phiuto calls a model or vendor client with a string that did not pass through that function; mutation-check by adding a bare call.
3. Keep the invariant that the model may only open addresses the tools showed it (shown.py); extend the test to Jev-proposed URLs.
4. Treat vendor-stated numbers as untrusted: clamp probabilities and token counts (int-04) so a vendor cannot inflate confidence or spend.
5. Document the Rule of Two position in SECURITY-OVERVIEW.md only as an internal design invariant; do not claim injection is prevented.
**Done when.** The inventory test passes and goes red when a bare vendor call is added; a hostile-page fixture sent to Jev arrives fenced and masked in the recorded request.
**Depends on.** SEC-C2-04 for the Jev client factory.  **Trade-offs.**
- An AST scan can over-report; start with an explicit allow-list of call sites.
- Fencing is probabilistic (Microsoft MSRC); the deterministic part is the missing outbound channel and the evidence check, so fence is a layer, not the control.
**Evidence.** jev-01, int-05, int-04, int-02. [Meta, Agents Rule of Two](https://ai.meta.com/blog/practical-ai-agent-security/) (2025-10-31); [Willison](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/) (2025-06-16); [Microsoft MSRC](https://www.microsoft.com/en-us/msrc/blog/2025/07/how-microsoft-defends-against-indirect-prompt-injection-attacks) (2025-07-29). That Phiuto is "A and C" without B is the research author's analysis; the auditor did not check the code lines.

### SEC-C2-09 - Close the public output nets for the roles-only promise
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B | P1 | M | medium | agent-session | founder decision on how strong the public claim is |
**Why.** publicview.py is the single serializer and is strong, but the name net misses surname-first, lowercase, initial and rare single-name forms (name-01, reproduced), the contact net misses spaced-out emails and `safe_url` keeps URL userinfo (name-02, reproduced), and moderation skips company names, quotes, signal summaries and descriptions and fails open (mod-01). A hostile page can plant a person's name or address in a field the public view prints, which breaks the founder's people-free decision.
**Do.**
1. Fix name-02 first (strip userinfo in `safe_url`, normalise spaced and obfuscated emails before the contact net): cheap and deterministic.
2. Add the name-01 forms to the tests, using the differential before/after recipe from the earlier name-net work, and review the false-positive rate on company names.
3. Extend moderation to the skipped fields, and decide the fail mode: fail closed for the public view (drop the field) rather than open.
4. Harden exports: csv_safe covers leading `=`, `+`, `-`, `@`, tab and CR/LF (OWASP lists tab, CR, LF); confirm with a test; serve downloads as attachments with `nosniff` (header behaviour unverified here).
5. Keep the claim wording honest: "roles only, with automated screening", never "no personal data ever".
**Done when.** The reproduced strings from name-01/name-02 are refused in the public stream, sources and exports; a moderation outage drops, not shows, the unscreened fields.
**Depends on.** founder decision on moderation fail mode (privacy cluster overlap).  **Trade-offs.**
- Stricter nets raise false positives on company names that look like surnames.
- Fail-closed moderation lowers recall when the moderation call is down.
**Evidence.** name-01, name-02, mod-01, llm-flip-01 (suspected, low). [OWASP CSV injection](https://community.owasp.org/attacks/CSV_Injection) (undated); [OWASP LLM01](https://genai.owasp.org/llmrisk/llm01-prompt-injection/) (2025) for deterministic output validation; export CSP/attachment advice has no source.

### SEC-C2-10 - Offline hostile-corpus regression and corroboration for adaptive discovery
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| C | P2 | M | high | agent-session | none |
**Why.** Injection cannot be filtered away (NCSC, 2025-12-08; "Attacker Moves Second", 2025-10-10: most of 12 published defences broken above 90 percent by adaptive attackers), so defence is in the structure; but there is no corpus proving that hostile pages cannot change a lead's status or seed discovery. Adaptive discovery (ADR-0019) proposes follow-up queries from found companies' descriptions, an attacker-controlled input steering outbound search and spend; Jev "confirm" paths were not traced by anyone.
**Do.**
1. Build a hostile-page corpus (hidden text, fake quotes, instructions in alt/JSON-LD/comments, lookalike company claims) as offline fixtures with a fake model, asserting: no new URL outside shown.py, no status upgraded without a verbatim quote re-fetched from the cited page (signals.py:535-560 already requires that), no roles-only leak.
2. Run it in `uv run pytest` (no key, no network) and, optionally, garak-style probes against a local stub only.
3. Require a follow-up query from adaptive.py to be corroborated by two distinct companies or a register source before it fires, and cap follow-ups per run (proposal; not source-backed).
4. Trace the Jev confirm path in a test: a Jev "confirmed" sentence must exist verbatim on the page.
**Done when.** The corpus runs in CI, each attack class has a mutation that turns it red, and adaptive.py fan-out is capped by a test.
**Depends on.** SEC-C2-08.  **Trade-offs.**
- A corpus gives regression protection, not proof; adaptive attackers will find new forms.
- Corroboration reduces discovery yield on small niches.
**Evidence.** register llm-06 (partial); jev-01. [NCSC](https://www.ncsc.gov.uk/blog-post/prompt-injection-is-not-sql-injection) (2025-12-08); [Attacker Moves Second](https://arxiv.org/abs/2510.09023) (2025-10-10); [CaMeL](https://arxiv.org/abs/2503.18813) (2025-03-24, v2 2025-06-24); [garak docs](https://docs.garak.ai/garak) (undated). Source support for corroboration and provenance weighting is partial: only that filters are bypassable.

### SEC-C2-11 - Vercel Sandbox egress spike (only if the Vercel architecture is approved)
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| C | P2 | S | critical | mixed | founder approval of docs/security/VERCEL-ARCHITECTURE.md; a small Vercel spend |
**Why.** If scouts move to one Vercel Sandbox per scout, the egress policy defaults to allow-all; denied ranges remove access only an allow rule granted; `subnets.allow` leaves DNS unrestricted; HTTPS is matched on SNI only and plain HTTP cannot be filtered by domain; a policy with only `subnets.deny` behaves as deny-all (Vercel firewall docs, updated 2026-09-16). How a `*` domain rule plus `subnets.deny` treats literal-IP, non-SNI and plain-HTTP traffic is not documented, and whether Vercel blocks metadata and RFC1918 itself is unverified.
**Do.**
1. Spike inside a throwaway sandbox: apply a `*` allow rule plus `subnets.deny` for loopback, RFC1918, link-local, 100.64/10, and run the SEC-C2-03 canary through it: literal IPs, no-SNI TLS, plain HTTP, DNS to internal names.
2. Record results as pass/fail in VERCEL-ARCHITECTURE.md; do not publish any network claim before the spike passes.
3. If literal-IP or no-SNI traffic escapes, keep the per-run pinning proxy inside the sandbox as the real boundary and treat the firewall as defence in depth.
4. Check whether the Chromium sandbox works inside the microVM (SEC-C2-02).
**Done when.** A written pass/fail table for each canary target, run on 2026-xx-xx, stored in docs/security/.
**Depends on.** founder decision on hosting; SEC-C2-03.  **Trade-offs.**
- Cost is tiny (the docs' example is $0.0552 for 1 vCPU/2 GB, 1 hour at 10 percent CPU), but the spike needs a Vercel account.
- Credential brokering through transforms is SNI-dependent and unverified for non-SNI traffic.
**Evidence.** register hosting-architecture items (spike list). [Vercel Sandbox firewall](https://vercel.com/docs/sandbox/concepts/firewall) (2026-09-16); [Vercel Sandbox](https://vercel.com/docs/sandbox) (2026-09-22); [gVisor security model](https://gvisor.dev/docs/architecture_guide/security/) (undated).

### SEC-C2-12 - Address-policy hardening that survives a Python upgrade
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| D | P3 | S | low | agent-session | none |
**Why.** `check_url_shape` passes decimal, hex and octal hosts (`2130706433`, `0x7f.1`, `017700000001`); they are caught only because glibc getaddrinfo resolves them to loopback and the policy then refuses (reviewer note, defence in depth held); a different resolver or libc could change that. `is_global` semantics differ across Python versions (author-measured, not web-verifiable here), and hosting.py has no CAPTURE_XHR or DOH refusal (ssrf-09, open).
**Do.**
1. Make the shape check reject numeric-only and mixed-radix hosts outright and parse them explicitly.
2. Replace reliance on `is_global` with an explicit deny table (RFC 6890-style ranges plus the IPv6 transitional forms already tested), and a CI test that compares the table with `is_global` on the running Python to flag drift on upgrade.
3. Add the ssrf-09 refusals for the capture and DoH switches in public and hosted modes.
**Done when.** The table test passes on the pinned Python and a doubled-up run on the next Python minor shows any difference as a failure; the three numeric hosts are refused before resolution.
**Depends on.** none.  **Trade-offs.**
- An explicit table needs maintenance when IANA changes ranges; the drift test is the safeguard.
**Evidence.** reviewer note on check_url_shape (egress-browser.md), ssrf-09, ssrf-11 (fixed). [OWASP SSRF](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html) (undated); [PortSwigger SSRF](https://portswigger.net/web-security/ssrf) (undated).

## Not recommended
- **A prompt-injection classifier or phrase blocklist as the primary defence.** Adaptive attackers broke most published defences (Attacker Moves Second, 2025-10-10); it would add false confidence. Spotlighting and fencing stay as a probabilistic layer only (Microsoft MSRC).
- **CaMeL-style rewrite of the pipeline.** Strong results (77 percent of AgentDojo tasks with provable security) but a large redesign; the "heavy rewrite" cost claim was removed by the auditor as unsourced, so the real cost is unknown. Use its idea (data never chooses actions) via SEC-C2-08.
- **Moving to a managed browser service (for example Cloudflare Browser Run) now.** It adds a processor, cost and a UA that is not a reliable identifier (Cloudflare, 2026-06-16); it does not remove the egress or output problems. Revisit only if SEC-C2-02 cannot be met.
- **Treating 429 as a robots disallow "per RFC".** RFC 9309 does not mention 429; keep it as a back-off policy.
- **Domain allow-listing for rendered pages.** Breaks the product: the visitor chooses the target site.
- **Quoting 2025 Chrome zero-day totals.** Removed by the auditor (snippet only); cite only the single-vendor 2026 report.
- **A bug-bounty or paid scanner for this cluster before the offline corpus exists.** Money before a baseline; see the detection cluster.

## Open questions for the founder
1. Chromium sandbox: require it in public mode (needs the seccomp profile and non-root host) or accept it off with the microVM as compensating control? Decides SEC-C2-02.
2. Which host runs the first live scout: the existing docker/Caddy reference stack with a new public-mode profile (SEC-C2-03) or wait for the Vercel architecture (SEC-C2-11)?
3. TypeSafe/Jev: is it allowed in public mode at all before the DPA is read and signed? Until then SEC-C2-04 keeps it off.
4. Moderation fail mode for the public view: fail closed (drop field) or open (today)?
5. Is a 72 h Chromium patch SLO acceptable against the 14-day dependency cooldown? Needs an explicit written exception path (HARD STOP approval).
6. Not found: any live measurement of renderer memory, run times or abuse rates (nothing has run live); the status of other register items after 2026-09-29 was not re-verified; skeptic verdicts exist only for egress-01 and int-01, the other findings are read-and-traced.
7. Overlaps: SEC-C2-04 spend admission and SEC-C2-06 limiter touch the abuse/wallet cluster; SEC-C2-05 touches supply chain; SEC-C2-09 touches privacy (roles-only, moderation of people data); SEC-C2-11 touches hosting.


---

# C3 - Personal data, privacy engineering, third-party processors, legal prerequisites to go live

Date 2026-10-05. Research, not legal advice: every legal point is marked "needs counsel". Nothing has run live; all costs and retention figures are estimates or doc claims unless a file:line is given. Corrected severities follow the skeptic pass in baseline/VERIFIED.md (pub-01/ops-02 narrowed to medium because no deploy file sets the Jev key today; data-01/int-01 kept at high as the data-flow finding).

Split used throughout: **Engineering can prove** (boot refusals, retention reach, minimisation, what each vendor receives). **Only founder or counsel can do** (DPAs, residency, legal review, lawful basis).

### SEC-C3-01 - Close the Jev (TypeSafe) gate: boot refusal in public/hosted plus a pinned host
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| A-first-live-run | P0 | S | high | agent-session | none (backend/phiuto is not a HARD STOP path); founder decision on "Jev in public: never, or after WP-03" |
**Why.** `engine.py:339` builds a JevClient whenever a key is set and `use_jev` (default True, `config.py:285`) is on; `hosting.py:350` refuses only `PHIUTO_PIXELRAG_URL`. A key copied from `backend/.env` into the compose env_file would stream visitors' page excerpts (up to 4000 chars), search snippets, company names and criteria to a processor whose DPA is unsigned (data-01, int-01, pub-01, jev-02, ops-02). Same class as PixelRAG, which is already refused.
**Do.**
1. In `backend/phiuto/hosting.py` `_internet_facing_problems`, refuse boot in `hosted`/`public` if `TYPESAFE_API_KEY` or `TYPESAFE_BASE_URL` is set, or `PHIUTO_USE_JEV` is true (default-on must be explicitly turned off). Keep the refusal until WP-03 item "TypeSafe" is complete; then replace it with an allow flag naming the DPA date.
2. In `tenancy.run_settings` force `use_jev=False` for internet-facing modes (belt and braces on the path production takes).
3. Validate `TYPESAFE_BASE_URL` to the single https host in `jev.py` construction; route through the same egress path as other outbound calls or document why not (egress-06, int-03).
4. Add tests on the production path: boot with the key set in public mode must fail; a public run with a key in the environment must make zero calls (inject a recording transport at the SDK-built client level, not a fake injected client; lessons 1 and 2, mutation-check by removing the refusal).
**Done when.** `PHIUTO_MODE=public TYPESAFE_API_KEY=x uv run python -m phiuto serve` refuses to start with a named reason; `uv run pytest -k jev_gate` is green and red when the refusal is removed.
**Depends on.** none.  **Trade-offs.**
- Jev stays unusable in public until paperwork is done; local demo unaffected.
- Does not address visitor-facing disclosure; that is WP-02/03.
**Evidence.** data-01, int-01, pub-01, jev-02, ops-02, egress-06, int-03 (all in VERIFIED.md; code claims traced by the skeptic). [TypeSafe legal page](https://docs.typesafe.ai/legal) (undated, verified: MCA, DPA, privacy policy, ZDR for enterprise listed; terms not read).

### SEC-C3-02 - One recipient register that code and docs must agree on (invariant test)
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B-closed-beta | P1 | M | high | agent-session | docs edits must stay checkable (SECURITY-OVERVIEW claims rule) |
**Why.** SUBPROCESSORS.md, DPIA and ROPA omit TypeSafe, treg, PixelRAG, Brave and the visitor free-text brief (data-01, data-02, data-06); the overview/evidence drifted after 2026-10-03. A hand-kept list drifts again at the next integration. A test that ties the code's outbound hosts to the register removes the class.
**Do.**
1. Add `backend/tests/test_security_recipients.py`: collect every outbound host literal and env-configurable base URL under `backend/phiuto/` (httpx/openai/ApiClient/JevClient base URLs, search engines in the SearXNG profile) and assert each appears in a machine-readable block added to `docs/security/SUBPROCESSORS.md` (name, role, data sent, region, DPA status, modes in which it may be active).
2. Extend `test_security_claims.py` so SECURITY-OVERVIEW section 7 and EVIDENCE rows that name a vendor must be in that block.
3. Update ROPA row 1 and DPIA data list to include the optional visitor offer/persona text (up to 500 chars each, `api/bodies.py:56-64`) and each new recipient with its mode (treg local only; PixelRAG local only; Jev off in public per WP-01).
4. Mutation-check: add a fake host, test must go red.
**Done when.** `uv run pytest backend/tests/test_security_recipients.py` green; adding an unlisted host makes it red; docs list TypeSafe, treg, PixelRAG, Brave with status "not live / off in public".
**Depends on.** SEC-C3-01 (so the "modes" column is true).  **Trade-offs.**
- Test is a grep-level heuristic (misses hosts built at runtime); say so in the test docstring.
- Doc edits are claims: write "off in public mode, enforced at boot" only after WP-01 lands.
**Evidence.** data-01, data-02, data-06, pub-01. [Vercel DPA](https://vercel.com/legal/dpa) (2026-03-31, verified: applies to Pro and Enterprise plans).

### SEC-C3-03 - Per-vendor go-live checklists (TypeSafe, treg, PixelRAG, Brave, Vercel) with founder/counsel actions
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B-closed-beta | P1 | M | high | mixed | founder decision, counsel for contract points, possibly money |
**Why.** All vendor terms are unread or unsigned (ADR-0018 says DPA unsigned; treg has only a third-party blog; PixelRAG's hosted API has no published terms). Public evidence found: TypeSafe publishes MCA/DPA/ZDR (enterprise) but no SOC 2/ISO evidence was found (absence of evidence only); PixelRAG hosted api.pixelrag.ai is keyless with no terms in an Apache-2.0 repo; treg first-party terms not found. Supplier checks alone were "clearly insufficient" in the CNIL CALOGA decision.
**Do.** Create `docs/security/VENDOR-GATES.md` (new doc, not a HARD STOP path) with one checklist per vendor; a vendor flips from "off" to "allowed" only when every box has a date and a link.
1. **TypeSafe (needs counsel):** read MCA and DPA; sign DPA for Phiuto's organisation; ask whether ZDR is available and on which plan; ask for region of processing and sub-processor list; ask for SOC 2/ISO evidence or a security questionnaire; confirm no training on inputs in the contract text; record in SUBPROCESSORS. Until then WP-01 refusal stays.
2. **treg (needs counsel):** obtain first-party terms; ask upstream data sources and lawful-basis position; decide controller design (see WP-09). Keep local-only; no run with a real token until WP-09 is done. Engineering already shows the body sent is domain + one title + country (never a person; new-integrations review).
3. **PixelRAG:** it is refused at boot in hosted/public and local only; checklist is: no terms found, treat as unvetted; keep refusal; if ever wanted in public, require written terms from the operator and a recorded founder decision. Queries derive from visitor text so they count as visitor-derived data.
4. **Brave/SearXNG engines:** ask Brave whether a storage-rights licence exists; terms forbid caching beyond transient storage and AI training or evaluation use (verified), and Phiuto stores snippets in `sources`. Whether SearXNG's Brave engine is covered is unverified; either avoid keeping Brave-derived snippets beyond the run or obtain the licence.
5. **Vercel:** confirm the account is on a plan the DPA covers (Pro/Enterprise), accept the DPA, pick regions (WP-04).
**Done when.** VENDOR-GATES.md exists with every vendor row either "refused at boot" (engineering-proven by WP-01 and the existing PixelRAG refusal) or "terms read, DPA signed, date, link"; no row says "assumed".
**Depends on.** SEC-C3-01.  **Trade-offs.**
- Real cost: DPA/enterprise ZDR for TypeSafe may need a paid plan (order of magnitude: unknown, ask). Cheaper alternative: leave Jev off in public indefinitely.
- Checklists prove paperwork, not behaviour; WP-01 and WP-02 prove behaviour.
**Evidence.** ADR-0013, ADR-0018 (doc claims), data-01, jev-02, int-01. [TypeSafe legal](https://docs.typesafe.ai/legal) (undated), [PixelRAG repo](https://github.com/StarTrail-org/PixelRAG) (undated), [Brave API terms](https://api-dashboard.search.brave.com/terms-of-service) (undated, storage-rights plan unconfirmed), [treg blog, third party](https://notes.nicolasdeville.com/api/treg/) (undated), [CNIL CALOGA](https://www.cnil.fr/en/node/167223) (2025-05-15).

### SEC-C3-04 - OpenAI: sign the DPA, decide residency and zero-retention honestly
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| A-first-live-run | P0 | S | high | founder | founder; counsel for transfer wording; possibly OpenAI approval |
**Why.** OpenAI is Phiuto's processor on every call (SUBPROCESSORS.md, doc claim). Default API abuse-monitoring logs are kept up to 30 days; ZDR and EU residency need approval, and residency needs a Modified Retention amendment. OpenAI's docs describe only the offline/cache mode of web_search as ZDR-eligible, and Phiuto uses live search, so "zero retention" may not be available for the call that matters most.
**Do.**
1. Founder signs the OpenAI DPA for Phiuto's organisation and records date and transfer mechanism (DPF or SCCs) in SUBPROCESSORS (needs counsel to confirm wording).
2. Request ZDR / Modified Abuse Monitoring and EU data residency for the production project; ask OpenAI in writing whether live `web_search` is covered. Record the answer, whatever it is.
3. Until answered, privacy notice and overview must say "up to 30 days" and "US" (no zero-retention claim); `store=False` (code) is the only claim engineering can prove.
4. Residency applies to new projects only per the 2025-02 launch article: create the production project in the EU region before the first live run, not after.
**Done when.** SUBPROCESSORS OpenAI row has DPA date, region and retention statement quoting OpenAI's written answer; `grep -n "zero" docs/security/*.md` shows no unqualified claim.
**Depends on.** none.  **Trade-offs.**
- EU project may restrict features or models; test in a watched run (nothing measured yet).
- Order matters: project region cannot be retrofitted.
**Evidence.** [OpenAI your-data guide](https://developers.openai.com/api/docs/guides/your-data) (undated, verified), [TechCrunch EU residency](https://techcrunch.com/2025/02/06/openai-launches-data-residency-in-europe) (2025-02-06, partly: new projects only), [OpenAI trust portal](https://trust.openai.com) (undated, verified), [WilmerHale on DPF challenge, C-703/25 P](https://www.wilmerhale.com/en/insights/client-alerts/20251201-european-court-of-justice-to-review-challenge-to-eu-us-data-privacy-framework) (2025-12-01, verified: DPF upheld at General Court 2025-09-03, appeal lodged 2025-10-31; so keep an SCC fallback, needs counsel).

### SEC-C3-05 - Minimise at the choke point: one outbound-text filter in front of every processor
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B-closed-beta | P1 | M | medium | agent-session | none |
**Why.** Page excerpts reach Jev without the personnummer mask and the operating-company screen skips the untrusted fence (int-05, jev-01); visitor offer/persona text is stored in `runs.options_json` and sent to OpenAI (and Jev) with no e-mail/personnummer masking (data-02). Today masking exists per call site, not at the edge to each vendor, so every new seam repeats the gap.
**Do.**
1. Add one function (e.g. `outbound.prepare(text, vendor)`) in `backend/phiuto/` that applies `mask_personnummer`, the contact/e-mail mask and a length cap, and make OpenAI, Jev, treg and PixelRAG adapters call only it. No new dependency.
2. Apply the same filter to the visitor brief and persona fields before storing in `options_json` (or reject input containing an e-mail, phone or personnummer with a clear message).
3. Differential test (lesson 4): run the existing offline fixtures before/after and diff the text sent; add a test that no adapter module imports the transport without going through `prepare` (AST check).
4. `/scout` hint "do not enter personal data" is a frontend copy change on a page that already stretches the two-page rule: founder decision, no form backend.
**Done when.** Test posts a fixture containing a personnummer and an e-mail and asserts neither appears in the recorded outbound body for OpenAI and (when enabled) Jev; mutation: bypassing `prepare` turns it red.
**Depends on.** none (benefits SEC-C3-01).  **Trade-offs.**
- Masking can degrade grounding quality (an e-mail on a contact page is evidence for the role); measure on fixtures and keep the mask narrow.
- Regex masking is incomplete for names; the roles-only output (existing namesafe/contact) remains the second net.
**Evidence.** int-05, jev-01, data-02, data-01; ADR-0018 (doc claim).

### SEC-C3-06 - Retention that is proven, not promised: backups, logs and the restore drill
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B-closed-beta | P1 | M | high | mixed | founder for off-host storage choice (money, small) |
**Why.** The per-scout directory design gives real erasure for live data (rmtree at 30 days or on visitor DELETE; verified in the data-privacy review), but backups are not pruned by code and default into the live volume (data-05, ops-09), container logs are size-bound only with the age limit still "[TO FILL]" (data-03), and the restore has never been rehearsed (reapply-deletions CLI exists, `__main__.py:579`). A deletion promise that backups outlive is the Kaspr pattern: CNIL fined EUR 240k in 2024 partly for retention renewed on every update.
**Do.**
1. `backend/phiuto/__main__.py` backup command: add `--keep-days N` (default 14, below the 30-day promise), refuse a destination inside the data dir, and write a manifest with the backup date.
2. DEPLOY.md: require an off-host, encrypted copy (OS or `age`-style tooling run outside the repo deps; no Python dependency) with the same prune; add backups and logs rows with their real age limits to SECURITY-OVERVIEW section 6 only after the code enforces them.
3. Logs: set Docker log-opts `max-file`/size so the age is bounded in practice, or ship nothing off-host; compute and write the real worst-case age from the settings in `docker-compose.yml:94-98` into the overview instead of "[TO FILL]".
4. Restore drill: restore one backup to a scratch directory, run `reapply-deletions`, assert a previously deleted public run is absent; record date and result in HANDOFF-deploy.md.
5. Orphan rule uses control row `created_at`, not directory mtime.
**Done when.** `uv run pytest -k backup_prune` green (mutation: set keep-days huge, red); the drill log has a date; no doc states a retention figure the code does not enforce.
**Depends on.** hosting decision (Vercel design not approved; stores differ, see C-hosting cluster).  **Trade-offs.**
- 14-day backup horizon shortens disaster recovery depth.
- Off-host encrypted storage costs little (order EUR 1-5/month, estimate); Vercel's managed stores would change all of this, so redo the drill after any hosting change.
**Evidence.** data-03, data-05, ops-09. [CNIL Kaspr](https://www.cnil.fr/en/data-scraping-kaspr-fined-eu240000) (2024-12-05, verified; "injunction closed" claim unverified, not used).

### SEC-C3-07 - Erasure reach as an invariant test over every store
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B-closed-beta | P1 | S | medium | agent-session | none |
**Why.** Register recon says public-mode erasure is "fixed" via the per-scout directory, but the claim rests on review reading; each new store (adaptive.sqlite3, bookings, Jev ledger, sources meta with Reddit/HN titles) must be proven reachable. `control.sqlite3` keeps `run_spend` and `audit` forever (ids only, by design). The adaptive fingerprint `LIKE` has no ESCAPE (data-06 note; fails safe by over-deleting).
**Do.**
1. Test `test_security_erasure_reach.py`: create a public scout through the real code path with fixture data including a planted unique marker in options, sources, payloads, events and the adaptive store; run visitor DELETE and then `admin erase` for another marker; walk the whole data dir (including `-wal`, `-shm`, tmp) with a byte search for the marker; assert absent. Run it with a new store added to the fixture whenever a store is added (list stores in the test; fail if an unknown file type appears in the workspace).
2. Add ESCAPE to the fingerprint LIKE (`store.py:1208`, `tenancy.py:420`) with a test for `%`/`_` in a domain.
3. State in the overview exactly what survives deletion (spend rows, audit ids) with its justification.
**Done when.** The test passes on the production code path and fails when a store is excluded from `rmtree`/`erase` (mutation).
**Depends on.** none.  **Trade-offs.**
- Does not cover backups (WP-06) or vendor-side copies (OpenAI 30 days, TypeSafe unknown).
- Byte search can false-pass if data is compressed; fixtures should use plain markers.
**Evidence.** data-privacy review reconciliation (store table), data-06; [CNIL Kaspr](https://www.cnil.fr/en/data-scraping-kaspr-fined-eu240000) (2024-12-05).

### SEC-C3-08 - Sole-trader personnummer: stop writing the raw SCB zip, or document and shorten it
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B-closed-beta | P1 | S | medium | agent-session | founder call if the answer is "document, not fix" |
**Why.** `registers_se.py:14-24` says sole traders "never reach disk", but `download()` (lines 180-200) writes the entire zip, including every sole trader with a personnummer, to the shared data volume with the default umask; deletion is a plain unlink (data-04). Personnummer carry extra weight in Swedish law (needs counsel on the exact rule).
**Do.**
1. Download to a 0600 file on tmpfs (or a directory with 0700) and stream-parse; drop sole-trader rows in the parser before any write, so only limited-company rows reach `register_se.sqlite3`.
2. If the zip must touch the volume, unlink immediately after parse and add a startup sweep of leftovers (register-sync already removes leftovers; extend the test).
3. Fix the docstring to match what the code does; add an assertion test that `register_se.sqlite3` contains no personnummer-shaped values.
**Done when.** Fixture zip with a planted personnummer: after `register-sync`, a byte search of the data volume finds none; test red if parsing is moved after the write.
**Depends on.** none.  **Trade-offs.**
- Streaming parse is slightly more code; register is weekly so performance is irrelevant.
- Free-tier doc claim on sole traders "free weekly bulk file" is a memory/doc claim; lawful use is for counsel.
**Evidence.** data-04.

### SEC-C3-09 - Counsel package: DPIA, ROPA, notice, Art. 14, and the people-provider rule (before any treg token)
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| C-public-launch | P2 | L | critical | counsel | counsel review, money (order of a few thousand EUR for a focused Swedish privacy-lawyer review; estimate) |
**Why.** DPIA, ROPA and the privacy notice are drafts with `[TO FILL]` markers and no reviewer. Public scouts process companies' public pages that can name staff; CNIL's Kaspr (EUR 240k, 2024, late notice, English-only e-mail, retention renewed on update) and CALOGA (EUR 80k, 2025, "clearly insufficient" supplier checks) are the closest precedents for scraped contact data. Roles-only output is the strongest mitigation and is engineering-proven; the legal characterisation is not.
**Do (all needs counsel).**
1. Lawful basis and balancing for the public scout (legitimate interest) and for the page text processed incidentally; whether Art. 14 notice to named individuals is owed or an exception applies; what the privacy page and crawler identity (User-Agent contact URL) must say (privacy@ mailbox: see WP-10).
2. Review DPIA and ROPA after WP-02 corrections; add Art. 28 processor terms per WP-03/04.
3. Marketing-law point: roles-only output avoids named recipients; confirm that Phiuto's customers sending to role addresses at companies is outside e-mail consent rules, and whether sole traders count as natural persons (the Swedish rule requires prior consent for e-mail to natural persons; the sole-trader treatment is unconfirmed).
4. **People provider (treg) rule:** keep `PHIUTO_PEOPLE_PROVIDER` unset in anything but a single-key local demo until counsel signs off a controller design (who is controller, source disclosure, retention, objection handling, supplier due diligence beyond a vendor's say-so). Do not wire treg in hosted/public (ADR-0013 already says never public).
5. Transfers: keep an SCC fallback written down in case the DPF appeal (C-703/25 P) succeeds.
**Done when.** Written counsel opinion or marked-up DPIA/ROPA/notice with reviewer and date in the `[TO FILL: reviewer, date, decision]` fields; until then the overview section 8 keeps "not reviewed by a professional".
**Depends on.** SEC-C3-02, 03, 04.  **Trade-offs.**
- Longest lead-time item; start early, it gates public launch, not a watched private run.
- A cheaper first step is a 1-2 hour scoping call using the existing drafts.
**Evidence.** [CNIL Kaspr](https://www.cnil.fr/en/data-scraping-kaspr-fined-eu240000) (2024-12-05), [CNIL CALOGA](https://www.cnil.fr/en/node/167223) (2025-05-15), [GDPR Art 14](https://gdpr-text.com/sv/read/article-14) (verified; one-month rule), [Marknadsforingslagen 2008:486](https://lagen.nu/2008:486) (partly: cite the prior-consent sentence), [EDPB Opinion 28/2024 summary](https://cms.law/) (2024-12-17, partly; three-step wording unconfirmed), [WilmerHale DPF](https://www.wilmerhale.com/en/insights/client-alerts/20251201-european-court-of-justice-to-review-challenge-to-eu-us-data-privacy-framework) (2025-12-01). Repo: DPIA.DRAFT.md, ADR-0013 (doc claims).

### SEC-C3-10 - A real privacy@ mailbox and a data-subject request runbook
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B-closed-beta | P1 | S | medium | founder | founder (mail provider, small cost) |
**Why.** phiuto.com has no MX, SPF, DMARC or CAA (ops-03, reproduced 2026-10-05), so the promised privacy@ and security@ addresses do not exist; DPIA/notice say erasure is requested at `[TO FILL]`. A Kaspr-style complaint starts with an unanswered access or erasure request.
**Do.**
1. Founder sets up mail for the domain, SPF/DKIM/DMARC (overlaps cluster on domain/DNS) and creates privacy@.
2. Write `docs/security/DSAR-RUNBOOK.md`: identify the company/domain, run `admin erase` by name and domain (exists), confirm within one month (Art. 12 timing needs counsel), log in audit ids-only. Add a dry run drill: erase a planted marker and attach the output.
3. Fill the `[TO FILL]` contact in notice, DPIA and security.txt.DRAFT once the mailbox answers.
**Done when.** A test mail to privacy@ from outside arrives; drill output recorded; no `[TO FILL]` for the contact in published pages.
**Depends on.** SEC-C3-07 for a trustworthy erase.  **Trade-offs.**
- Adds an inbound channel that must be watched; fine for a beta, needs owner for launch.
**Evidence.** ops-03, data-privacy review (admin erase), [Kaspr](https://www.cnil.fr/en/data-scraping-kaspr-fined-eu240000) (2024-12-05).

### SEC-C3-11 - Re-run the privacy gate whenever an integration ships (continuous)
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| D-continuous | P3 | S | medium | agent-session | none |
**Why.** Within two days of the audit three new data recipients appeared (Jev, treg, PixelRAG) and a roadmap adds continuous watchers, HMAC webhooks and HubSpot/Salesforce/Attio write-back (docs/ROADMAP-*, doc claims). Each is a new processor or controller relationship.
**Do.**
1. Add a "New recipient" checklist to the ADR template: host, data sent, mode allowed, boot refusal, register row (WP-02 test enforces), DPA status (VENDOR-GATES), DPIA update.
2. Any roadmap CRM write-back sends Phiuto output to the client's own systems: record who is controller before building (counsel).
3. Review quarterly: OpenAI DPF/residency terms, Vercel DPA version, vendor terms changes.
**Done when.** The ADR template contains the checklist and WP-02's test is in CI (CI file edits are HARD STOP: propose; blast radius: workflow runs one more pytest file, no new secrets).
**Depends on.** SEC-C3-02.  **Trade-offs.** Process overhead for a tiny team; kept to a one-page checklist.
**Evidence.** ADR-0013, ADR-0018 and roadmap docs (doc claims); int-01, data-01.

## Not recommended
- **Buying a consent-management or privacy-compliance SaaS now:** no cookies, no analytics, no forms on the site; nothing to manage; costs money and adds a processor.
- **Treating the Kaspr "injunction closed 2026-03-04" detail as fact:** not on the cited CNIL page (auditor removed it).
- **Naming Neon/Upstash or "PDL" as processors/upstream in the register:** not verified by any opened source.
- **Claiming zero retention or EU-only processing in the privacy notice:** not available/proven; live web search is not ZDR-eligible per OpenAI docs.
- **Relying on a vendor's SOC 2 badge as the supplier check:** CALOGA says supplier checks alone were clearly insufficient; TypeSafe has no such evidence found anyway.
- **Building a general PII-detection model or DLP service:** disproportionate; the deterministic filter at the vendor edge (WP-05) plus roles-only output covers the realistic path.
- **Mapping NIS2, CRA, Data Act, EAA obligations in this cluster:** scope for a small SaaS is unconfirmed from primary sources; treat as hypotheses and take to counsel (belongs with the regulatory/supply-chain clusters).
- **Reddit approval-only claim as a blocker:** unsupported by any opened source; only a to-verify item (check Reddit's current API terms for commercial use).

## Open questions for the founder
1. Jev in public mode: permanently off, or only after DPA/ZDR is signed? (WP-01 assumes off until WP-03 completes.)
2. Does an OpenAI zero-retention/EU-residency approval matter enough to restrict to offline web search? Needs OpenAI's written answer on live `web_search`.
3. Who is the controller if treg is ever used for a client in hosted mode (Phiuto or client)? Counsel; blocks any people provider beyond local demo.
4. Is a lawyer budget approved for WP-09 before public launch? Which Swedish counsel?
5. Does Brave-derived text reach disk in the SearXNG profile actually deployed? Unverified; ask Brave and check the engine list.
6. Hosting (Vercel design, not approved) determines backup, region and store processors; WP-06 and the SUBPROCESSORS hosting row stay provisional until decided.

Overlaps with other clusters: int-02 (redact.scrub misses vendor credentials) and ops-08 (shared env_file) belong to secrets; ops-03 DNS/mail to domain; hosting regions to the hosting cluster; hard-stop edits only proposed (CI test inclusion).
Not found: privacy-notice.DRAFT.md public-mode content was not read by the baseline review (gdpr-notice-has-no-public-mode-content: cannot tell); TypeSafe, treg and PixelRAG terms were not read; no live numbers exist.


---

# Cluster C4 - Web platform, hosting architecture, domain and email

Status of the evidence (2026-10-05). Nothing has run live. The live probe (ops-live, curl/dig/openssl against phiuto.com, 21:06-21:08 UTC) is the only observation of production; every other point is code reading ("read-and-traced"), a doc claim, or a verified vendor doc. The research note for domain, email and DNS FAILED (digest: "skipped/failed"), so the DNS/email work package rests on the live probe and the ops-03 finding only, with no fetched web source. Costs and latencies for Vercel Sandbox are estimates from vendor price pages, not measurements. Vendor terms may be unread.

Shape of the plan. The site itself is in decent shape (CSP minus script nonce, HSTS preload, fragment token, hardened link component). What is weak is the drift between the rules in the repo and what production serves (demo routes public and in the sitemap, no X-Robots-Tag, legacy token path), the domain (no SPF, DMARC, MX, CAA, DNSSEC, security.txt), and a hosting decision that is unapproved and rests on seven-plus unrun spikes. Several vendor facts in VERCEL-ARCHITECTURE.md were corrected by the audit (egress policy semantics, persistence default, brokering is not a block, default region iad1). Gate summary: P0 none for this cluster (the site cannot reach an engine today, because NEXT_PUBLIC_ENGINE_URL is unset in the production build; so the first watched live run is local). P1 items block invite-only outside visitors.

---

### SEC-C4-01 - Decide and close the public demo surface (sitemap, nav, internal route, robots)

| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B | P1 | S | medium | founder (decision) then agent-session | Founder decision (ADR-0002 two-page rule); no HARD STOP path |

**Why.** The repo rule says `/internal/lead-engine-demo` is unlisted and nothing links to it, but production serves it with HTTP 200, `robots.txt` is `Allow: /`, there is no X-Robots-Tag, and the sitemap lists /demos, /demos/scout, /product/scout, /product/lead-engine and /demos/lead-engine (fe-01, fe-07, ops-04). The same CRM/webhook demo ships twice (/demos/lead-engine and the internal route). It contains a webhook URL and secret input; today CSP `connect-src 'self'` neuters it, but any later relaxation (Calendly, analytics, the engine origin) turns it into a POST tool (fe-01). Every new public page is a founder decision under ADR-0002, and four were added without one being recorded.
**Do.**
1. Founder decides: (a) demos stay public, are listed honestly as fictional and the "two pages" wording in `.claude/CLAUDE.md`/ADR-0002 is amended, or (b) demos are removed from `routes` in `frontend/src/lib/site.ts` (so out of `sitemap.ts` and nav) and only the unlisted preview remains.
2. Delete one of the two copies of the demo (`frontend/src/app/internal/lead-engine-demo` vs `frontend/src/app/demos/lead-engine`) so only one surface exists (imp-04).
3. Add an `X-Robots-Tag: noindex, nofollow` header for `/internal/:path*`, `/scout/run` and any noindex demo path in `frontend/next.config.ts` `headers()` (not a HARD STOP path). Do NOT add a robots.txt Disallow for the internal path: it would advertise it.
4. Add a unit-style check (tools/checks, see SEC-C4-03) that every route with `robots.index=false` is absent from `routes`, and that the demo component has no `fetch` to a user-supplied URL when the engine origin is the only allowed target.
5. Reconcile founder decision 9 (/scout noindex) with the sitemap: /scout is not listed today; keep it that way unless decided.
**Done when.** `curl -sI https://phiuto.com/internal/lead-engine-demo` shows `x-robots-tag: noindex`; `curl -s https://phiuto.com/sitemap.xml` contains only routes the decision allows; `npm run build` passes; the check fails when a noindex route is planted into `routes`.
**Depends on.** Founder decision (one line in ADR-0002).  **Trade-offs.**
- Removing the demos loses a sales asset; keeping them requires the "fictional" label to protect claim honesty.
- noindex via header protects only polite crawlers; the page is still reachable. It is a public-by-URL preview, not a secret (state this in docs; do not call it "internal" in buyer-facing text).
**Evidence.** fe-01, fe-07, ops-04; [Next.js docs on CSP](https://nextjs.org/docs/app/guides/content-security-policy) (2026-03-20, verified) for why connect-src is the only brake. Header recommendation is code reading (no fetched source).

---

### SEC-C4-02 - Move next to 15.5.27 and set a weekly advisory intake for the frozen dependency set

| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B | P1 | S | medium | founder approves; agent-session prepares | HARD STOP: `frontend/package.json` and `frontend/package-lock.json` (needs founder approval via the approval flow; blast radius: every Vercel production build, `npm ci` result, the guard's 14-day cooldown and SHA256SUMS) |

**Why.** The site pins next 15.5.25; the 15.5 line is at 15.5.27 (Sept 30 2026 release) and one September advisory, CVE-2026-94485 (metadata image routes ignoring dynamicParams, webpack builds, medium), can touch a site with opengraph-image routes (exposure low, not proven zero). The freeze does not mean "never update next"; it means no new packages. Precedent: React2Shell (CVE-2025-55182, CVSS 10.0, Dec 2025) hit Next via react-server-dom-*; Next 15.5.7 carries the fix, so 15.5.25 is already past it. Correction from the audit: react and react-dom 19.1.1 are NOT named as vulnerable; do not bump them for advisories. Dev-only OSV hits (brace-expansion, braces in the eslint chain) are not in the shipped bundle (imp-06).
**Do.**
1. Read the 15.5.26 and 15.5.27 notes, check the 14-day release-age cooldown in `tools/guard` (15.5.27 released 2026-09-30, so the cooldown ends about 2026-10-14; the guard will refuse earlier unless the founder sets the documented escape hatch, which the founder should not do for a medium advisory).
2. Prepare the lockfile bump as a proposal (package.json `next`, lockfile) for the founder to apply; run `cd frontend && npm run typecheck && npm run lint && npm run build` and `bash tools/guard/guard.sh staged` from the repo root.
3. Confirm after the build that `/opengraph-image` stays a static route (fe claims-vs-reality note): otherwise it becomes server-side egress to Google Fonts at runtime.
4. Add a weekly read-only OSV query of the lockfile to the existing audit workflow or a manual `tools/checks` script (a .github/workflows edit is a HARD STOP; the manual script is not). Triage rule: advisories on Pages Router, self-hosted, Cache Components, Draft Mode or `images.remotePatterns` are recorded as "not applicable" with the reason, so triage is cheap.
**Done when.** `next` resolves to 15.5.27 in the lockfile, build and guard are green, and a dated triage table of the September advisories exists in docs/security with one line each.
**Depends on.** Cooldown date; SEC-C3 supply-chain emergency-patch lane (other cluster).  **Trade-offs.**
- Bumping inside the cooldown trades patch speed for exposure to a bad release; waiting is cheap here because the site is static and no listed advisory applies directly.
- The "exploited in the wild" statement for React2Shell rests on an AWS blog title seen from the Next.js advisory only; do not quote it in buyer material.
**Evidence.** Web: [Next.js September 2026 security release](https://nextjs.org/blog/september-2026-security-release) (2026-09-30), [August 2026](https://nextjs.org/blog/august-2026-security-release) (2026-08-25), [React blog on CVE-2025-55182](https://react.dev/blog/2025/12/03/critical-security-vulnerability-in-react-server-components) (2025-12-03), [CVE-2025-66478](https://nextjs.org/blog/CVE-2025-66478) (2025-12-03). Code: imp-06 (frontend baseline). The "15.5.25 exists" fact comes from the brief.

---

### SEC-C4-03 - One automated invariant check for the data-rendering contract

| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B | P1 | M | medium | agent-session | None for a new `tools/checks/*.mjs` script; wiring it into CI is a HARD STOP (`.github/workflows/**`), proposal only |

**Why.** The site is safe against XSS-by-proxy today because every engine-supplied URL goes through `safeHttpUrl` + `ExternalLink` (ui.tsx:170-205), but that is a convention, not an invariant. A second, weaker `ExternalLink` already exists (fe-02, DossierHeader.tsx:10-23), registry links are written as protocol-relative strings to dodge the build-output host check (fe-05, a bypass of a control, not compliance), and bidi/control stripping exists only in `scout/extras/read.ts` (fe-06). One check that fails on the pattern removes the class.
**Do.**
1. Write `tools/checks/check-render-contract.mjs` (plain Node, no dependency; `check-frontend-innovations.mjs` is deleted in the working tree, so this is a replacement slot) failing on: `dangerouslySetInnerHTML` outside the allowlisted files; any `href={` built from a non-literal outside ui.tsx; `<img src`, `srcDoc`, `window.open`, `postMessage`; reads of delete-secret keys from `localStorage` outside engineClient.ts; any `process.env.NEXT_PUBLIC_` outside `live.ts`.
2. Delete the duplicate ExternalLink in `dossier/DossierHeader.tsx` and route `RegistryDeepLinks.tsx` through the one component; replace protocol-relative literals with a real scheme and add the registry hosts to the build-output allowlist (the allowlist file is under tools/guard: HARD STOP, proposal, blast radius = CI frontend build job).
3. Move the UNSEEN-character strip (controls, bidi, zero-width) and length caps into the `engineClient.ts` parse layer so every wire string passes it before React state (imp-03); test with a hostile fixture set.
4. Mutation-check: plant each violation, see the check go red, remove it.
**Done when.** `node tools/checks/check-render-contract.mjs` is green on main and red for each planted violation (recorded in the commit message); the hostile fixture test shows a bidi override in a company name is displayed neutralised.
**Depends on.** none.  **Trade-offs.**
- A grep-based check is crude and can be argued around; it is a tripwire for agents that write code quickly, not a proof.
- Sanitising on the client duplicates server-side work; do both (mirrored validation must be tested in both directions).
**Evidence.** fe-02, fe-05, fe-06, imp-02, imp-03, imp-05 (frontend baseline); "guards one layer too high" lesson in the brief. No web source (code reading).

---

### SEC-C4-04 - Scout capability handling before any visitor uses a live engine

| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B | P1 | M | medium | agent-session; founder decides the delete-secret storage | Founder decision (delete secret in localStorage); depends on Vercel spike 7 if the engine is on Vercel |

**Why.** The share link is a 32-hex token in the URL fragment (never sent to a server or Referer) with `no-referrer` on `/scout/run`, which is good. Remaining gaps: the legacy `?id=` query path is still accepted (fe-03; a query reaches Vercel request logs, which record Request Path and Search Params, retention 1 h Hobby, 1 day Pro, 30 days with Observability Plus, log URLs shareable with team members); the delete secret sits in localStorage, readable by any same-origin script, while CSP allows inline scripts (fe-04); and the API takes the token in the path (`/api/public/runs/{token}`), which any hosting log will record. Brief note: the code uses localStorage on purpose, so the XSS blast radius is wider than assumed.
**Do.**
1. Remove the `?id=` fallback in `frontend/src/app/scout/ScoutRun.tsx` (pre-launch there are no old links to honour); add a test that `?id=` is ignored.
2. Founder decides: keep the delete secret in localStorage (usable days later, exposed to same-origin XSS) or move it to sessionStorage (safer, deletion only from the same tab session) or show it once for the user to save. Record in SECURITY-OVERVIEW.md as a stated limit, not a hidden one.
3. For the Vercel path: carry the token in a request header and read events with `fetch()` streaming rather than `EventSource` (which cannot send headers), or prove in spike 7 (SEC-C4-08) that path logging can be disabled. Backend change is in the public-API cluster; this WP owns the front-end half and the test that no request URL contains the token.
4. Add a browser pass (Playwright/chrome-devtools in a session) that opens a run link and asserts no network request URL contains the 32-hex token.
**Done when.** The browser test shows zero requests with the token in path or query for the chosen transport; `grep -rn "?id=\|searchParams.get(\"id\")" frontend/src/app/scout` is empty.
**Depends on.** SEC-C4-08 spike 7 for the Vercel transport.  **Trade-offs.**
- Header transport defeats `EventSource` and adds reconnect code to maintain; it is the cost of keeping tokens out of logs.
- sessionStorage deletion UX is worse; many users will never delete.
**Evidence.** fe-03, fe-04, frontend-03/infra-run-id-in-query-string (partial); [Vercel runtime logs](https://vercel.com/docs/observability/runtime-logs) (2026-08-28, verified). The MDN Trusted Types page does not support token hygiene claims (audit removed that justification); this WP is code reading only.

---

### SEC-C4-05 - Tighten CSP and headers through a Report-Only spike; stop implying CSP blocks XSS

| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| C | P2 | M | low | agent-session | Founder decision if Calendly ships (new frame-src origin); no HARD STOP path (`frontend/next.config.ts`) |

**Why.** `script-src 'self' 'unsafe-inline'` is inherent while pages are static and Next inlines its RSC payload; the config comment and the frontend baseline say so honestly, so CSP is defence-in-depth against exfiltration (connect-src, form-action, base-uri), not a barrier to injected inline script. Vercel does not change that. Nonces require dynamic rendering (verified); the experimental SRI path keeps static generation with `script-src 'self'` but whether Next's inline RSC scripts then pass is NOT documented, so it is a spike, not a plan. Smaller gaps: X-Frame-Options is SAMEORIGIN while CSP says `frame-ancestors 'none'`; no `frame-src`, `media-src`, `worker-src`, `manifest-src`, or CORP (imp-01). Calendly is planned as an iframe, which needs `frame-src` and a sandboxed iframe.
**Do.**
1. On a Vercel preview deployment, add a second `Content-Security-Policy-Report-Only` header with `experimental.sri` enabled and `script-src 'self'`, open /, /product, /scout, /scout/run, and inspect the browser console for violations (Report-Only needs `report-to` or console inspection to be useful; the site has no backend, so use console only, do not add a collector).
2. If blocked scripts appear, record "SRI path not viable on this Next version", keep `unsafe-inline`, stop. If clean, propose it as the enforced policy.
3. Independently, ship: `frame-src 'none'` (changes to the Calendly origin only when booking ships), `media-src 'none'`, `worker-src 'none'`, `manifest-src 'self'`, `X-Frame-Options: DENY`, `Cross-Origin-Resource-Policy: same-site`.
4. Decide HSTS preload deliberately: the header already says `preload` with `includeSubDomains`; hstspreload.org requires every subdomain to serve HTTPS, and removal from the list is slow. Founder confirms no HTTP-only subdomain will ever exist, then submits (or removes the `preload` token).
5. State in SECURITY-OVERVIEW.md that CSP does not block injected inline script; claims must stay checkable.
**Done when.** `curl -sI https://phiuto.com/ | grep -i -E "content-security|x-frame"` shows the new directives; spike outcome recorded in docs/security with the browser console result per page.
**Depends on.** SEC-C4-01 (demo decision), booking decision.  **Trade-offs.**
- Experimental SRI may change build output and break on a Next minor; keep it behind Report-Only until stable.
- HSTS preload is effectively irreversible for months.
**Evidence.** [Next.js CSP guide](https://nextjs.org/docs/app/guides/content-security-policy) (2026-03-20, verified); [MDN CSP Report-Only](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy-Report-Only) (undated, verified); [hstspreload.org](https://hstspreload.org/) (undated, verified); live probe headers (ops-live); imp-01. The Calendly sandbox token list is unverified and not recommended here. Trusted Types is Baseline since Feb 2026 per [MDN](https://developer.mozilla.org/en-US/docs/Web/API/Trusted_Types_API) but is not recommended (see Not recommended).

---

### SEC-C4-06 - DNS and mail baseline for phiuto.com: make it unspoofable and give disclosure a contact path

| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B | P1 | S | medium | founder (DNS/registrar console) | Money: a mailbox provider (order of magnitude EUR 0-6 per mailbox per month, or a free forwarding alias); founder account access; security.txt needs a new public file (founder decision, see SEC-C4-01) |

**Why.** Live probe 2026-10-05: no MX, no TXT (so no SPF), no `_dmarc`, no `_mta-sts`, no CAA, no DS; NS is Cloudflare; /.well-known/security.txt is 404 (ops-03). Consequence: security@ and privacy@ named in the draft docs cannot receive mail (a bounced erasure request is a GDPR timing problem), and anyone can send mail that appears to come from @phiuto.com with no SPF/DMARC failure, which for a prospecting product that will contact buyers is a real brand and phishing risk. No fetched web source: the domain-email-dns research failed, so the specifics below are standard practice, which the founder should check against the DNS provider's current docs.
**Do.**
1. Now, if the domain sends no mail: add TXT `v=spf1 -all` at the apex and TXT `_dmarc` `v=DMARC1; p=reject; rua=mailto:<role address once it exists>`; start with `p=none` only if a mail service is about to be added.
2. Add real MX for the role mailboxes (security@, privacy@) at a provider or a forwarding service, then replace the SPF record with that provider's include and add its DKIM records; re-test with a test send. Never leave SPF `-all` in place after adding a sender.
3. Add CAA at the apex limited to the issuer the live cert shows (Let's Encrypt, YR2) after confirming Vercel's issuer; test before relying (a wrong CAA blocks renewal; the current cert expires 2026-12-06).
4. Enable DNSSEC in Cloudflare and publish the DS at the registrar (if the registrar is not Cloudflare, this is a manual step; a wrong DS takes the domain offline, so do it when the founder can watch).
5. Publish `/.well-known/security.txt` (contact, expiry one year out, canonical URL) from the existing DRAFT only once the mailbox receives a test mail. A dotfile path may trigger the guard's new-dotfile check; propose through the guard flow.
6. Record the registrar/Cloudflare account hardening (2FA hardware key, recovery) in FOUNDER-ACTIONS (cross: secrets-identity cluster).
**Done when.** `dig +short MX/TXT/CAA/DS phiuto.com` and `dig +short TXT _dmarc.phiuto.com` return the intended records; a test message to security@ arrives; a spoofed-From test is rejected or flagged (use a DMARC checker tool of the founder's choice); `curl -s https://phiuto.com/.well-known/security.txt` returns 200.
**Depends on.** Mail provider choice (founder).  **Trade-offs.**
- `p=reject` can drop legitimate mail from a forgotten sender; keep a list of every sender before turning it on.
- DNSSEC adds an outage mode (DS mismatch); benefit is modest for a marketing domain. It is the lowest-value item here; do it last.
**Evidence.** ops-03 (reproduced, live probe); ops-live imp-02; docs claim only for the mailbox promises (docs/security/security.txt.DRAFT:5). No web source verified.

---

### SEC-C4-07 - Vercel project hardening: sensitive environment variables, fork rules, spend ceiling, alerts

| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| A | P0 | S | high | founder (Vercel dashboard) | Money: Pro plan likely needed for several controls (order of tens of EUR per month; plan tier is NOT known from the evidence) |

**Why.** Every merge to main is a production deploy, and the moment a real key exists in the project (even for a watched run on a preview) its handling matters. Verified Vercel features: Sensitive Environment Variables (Production and Preview only), a team policy "Enforce Sensitive Environment Variables", build-log redaction for values of 32+ characters, fork authorization with a Git Fork Protection setting, Skew Protection (Pro/Enterprise only; set a Threshold or delete the deployment). Denial-of-wallet moves to Vercel's own bill in the sandbox design (ops-07): no spend cap or alert is designed. Founder-account 2FA and the Activity Log review are unverified items to check, not asserted facts.
**Do.**
1. Mark every secret a Sensitive variable (the OpenAI key must never be a plain variable); turn on the team policy; confirm the key is not scoped to Development.
2. Leave Git Fork Protection on; confirm forks cannot deploy with env access.
3. Set Spend Management with a hard pause and an alert threshold (doc claim from ops-07; verify the setting name and that pause is available on the plan in the dashboard before relying on it; this research pass did not audit the page).
4. Do NOT enable Deployment Protection "All Deployments" on production: it would gate the public site; use it for previews only. Production route-level gating is not offered; production-only IP protection is an Enterprise feature.
5. Record screenshots or dated notes of each setting in docs/security/EVIDENCE.md so claims are checkable.
**Done when.** A written checklist with each setting, its state and the date it was observed; a test deploy shows a Sensitive variable not readable in the dashboard after save and not echoed in build logs.
**Depends on.** Plan tier decision.  **Trade-offs.**
- Sensitive variables cannot be viewed again, so rotation procedures must not depend on reading them.
- A hard spend pause is an availability risk: a legitimate traffic spike pauses the site (accepted; the alternative is an unbounded bill).
**Evidence.** ops-07; [Sensitive environment variables](https://vercel.com/docs/environment-variables/sensitive-environment-variables) (2026-08-28, verified); [Git for Vercel / GitHub](https://vercel.com/docs/git/vercel-for-github) (2026-09-17, verified); [Deployment Protection](https://vercel.com/docs/security/deployment-protection) (2026-09-15, verified); [Skew Protection](https://vercel.com/docs/skew-protection) (2026-09-16, verified).

---

### SEC-C4-08 - Vercel-versus-compose decision record with security-evidence spikes

| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B | P1 | L | critical | mixed (founder decides; agent-session runs spikes on a throwaway Vercel project) | Founder decision; money (Sandbox usage, estimates only); new dependency for the control plane: `@vercel/sandbox` is an npm package, so the frozen site must NOT install it; it can only live in a separate, new project after a founder-approved exception to the freeze |

**Why.** The founder chose Vercel for site and API on 2026-09-29, but VERCEL-ARCHITECTURE.md is an unapproved draft with spikes that nobody has run, and the audit corrected several of its premises. A public scout on Vercel is only as safe as spikes 1-3 and 7 say it is; "green design review" is not evidence. Vercel Sandbox is a Firecracker microVM with a dedicated kernel per sandbox; EU regions exist (arn1, fra1, cdg1, dub1, lhr1); Pro allows 10,000 concurrent sandboxes and 24 h sessions. Corrections that change the spikes: (1) a policy with only `subnets.deny` blocks everything; "public minus private" must be `subnets.allow 0.0.0.0/0, ::/0` plus `subnets.deny`, and `subnets.allow` leaves DNS unrestricted; domain rules match SNI only and literal IPs bypass them; metadata (169.254.169.254), gateway and IPv6 default behaviour is NOT documented. (2) Sandboxes are persistent by default; snapshots live 30 days after last use. (3) Credential brokering never blocks: a non-matching request still reaches the domain, merely without the credential; path restriction needs a `forwardURL` rule to your own proxy. (4) Default region for sandboxes and Functions is iad1 (US). Lesson from the brief: a spike must run on the path production takes (the real engine in a sandbox with the real network policy), not a toy.
**Do.**
1. Write ADR-0020 (or the next free number) "Hosting for the public scout" listing options A (control plane + sandbox per scout), the compose+Caddy+egress-firewall VM (SEC-C4-10), and what "worse than compose" would mean (shared Redis/Postgres, vendor-controlled kernel patching, log exposure).
2. Run each spike on a throwaway project with fixture data only, no real key, and write the raw result to docs/security/spikes/ with the command and date:
   - S1 egress: apply `subnets.allow 0.0.0.0/0, ::/0` + `subnets.deny` (RFC1918, 169.254.0.0/16, 100.64.0.0/10, ::1, fc00::/7, fe80::/10), then from inside a sandbox attempt metadata, loopback, the gateway, an IPv6 private target, a literal IP on a non-TLS port, DNS to an internal resolver. Pass = all refused. Fail on any success.
   - S2 cost and latency of one scout from a custom image with Chromium, with the Pro rates (verified: $0.128 per active CPU-hour, $0.0212 per GB-hour, $0.60 per 1M creations, iad1 rates; other regions differ) as the arithmetic base.
   - S3 LLM path: pick brokering versus an LLM proxy Function. Test that the SDK trusts the per-sandbox CA, that a request to api.openai.com on a non-matching path is delivered without the key (expected, not blocked), and that forwarding via `forwardURL` to your own proxy is the only way to restrict paths.
   - S4 atomic euro reservation across concurrent Functions (50 parallel starts, no overshoot) with the real reservation code.
   - S5/S6 read-path under reconnects; marketplace store residency in an EU region, written down.
   - S7 request logging: confirm Request Path and Search Params appear, and how long (Hobby 1 h, Pro 1 day, 30 days with Observability Plus); decide token transport (SEC-C4-04).
   - S11 persistence off: confirm the exact SDK parameter for non-persistent sandboxes and that nothing from a prior run survives; confirm deletion.
3. Pin region to EU for sandboxes, Functions and every store; list failover regions as EU-only; record that control-plane metadata and log residency is NOT documented by Vercel and needs the DPA/plan terms read (counsel, SEC cluster privacy).
4. Decision gate: if S1 or S3 fails, Vercel is not the boundary and the compose VM becomes primary; say so in the ADR before the founder approves.
**Done when.** The ADR is signed off by the founder with each spike's raw result linked and a pass/fail line; no spike result is a doc quote.
**Depends on.** SEC-C4-07 (project hygiene), SEC-C4-09.  **Trade-offs.**
- Vercel gives per-scout kernel isolation and less ops; the cost is vendor lock-in, a US-default platform, shared stores and logs that record paths, and a bill that scales with anonymous abuse.
- E2B (Apache-2.0, Firecracker) is self-hostable but needs KVM, Postgres, Redis and ClickHouse and its single-machine option is "an evaluation package, not a production deployment pattern" (vendor README); so the fallback is the existing compose VM, not E2B.
- Statements that Modal or Cloudflare isolation is "weaker than a microVM" are vendor-source opinion; do not use them in the ADR as fact.
**Evidence.** ops-07, ops-live imp-06, VERCEL-ARCHITECTURE.md (doc claim); [Sandbox firewall](https://vercel.com/docs/sandbox/concepts/firewall) (2026-09-16), [Sandbox concepts](https://vercel.com/docs/sandbox/concepts) (2026-08-25), [pricing](https://vercel.com/docs/sandbox/pricing) (2026-09-10), [regions](https://vercel.com/docs/sandbox/concepts/regions) (2026-09-22), [Functions limits](https://vercel.com/docs/functions/limitations) (2026-08-24), all verified; [e2b-dev/infra](https://github.com/e2b-dev/infra) (undated, verified); [Fly.io sandbox providers](https://fly.io/learn/agent-sandbox-providers/) (undated, partly; vendor with interest).

---

### SEC-C4-09 - Edge abuse, per-scout capability and ingest hardening in the Vercel design (spikes 8 to 10)

| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B | P1 | M | high | agent-session designs and spikes; founder approves spend | Money: BotID Deep Analysis is $1 per 1,000 `checkBotId()` calls on Pro (verified); Basic free; Pro WAF has 40 rate-limit rules, Hobby 1 |

**Why.** The design protects the OpenAI key but is silent on edge limits, Vercel spend, alerts, and the trust path from a sandbox that rendered attacker pages back to the control plane (ops-07). A Chromium exploit inside a microVM still reaches whatever the network policy allows, including ingest and the LLM proxy. Per-IP in-app buckets do not stop rotation across addresses. Overlap with the abuse/wallet cluster: this WP owns the Vercel-specific controls only.
**Do.**
1. Spike 8: Vercel Firewall rate-limit rule on the scout-start path (keys IP and JA4; actions Log, Deny, Challenge; per-region counters), BotID on start; confirm client IP trust (which header, spoof-resistant) before the app's per-IP bucket uses it.
2. Spike 9: from sandbox A, prove it cannot reach another scout's ingest or LLM-proxy token, nor platform metadata.
3. Spike 10: per-scout token scope (ingest + LLM proxy for that run only), short TTL, revocation on abuse, schema-validated ingest with size caps; the ingest endpoint treats the sandbox as hostile.
4. Set the OpenAI project hard cap and prepaid credit with auto-recharge off (abuse cluster) and Vercel spend pause (SEC-C4-07) as the two independent brakes; add an alert to a named human.
5. Define a log policy: no share token, no criteria text in logs; drains need Pro or Enterprise and, if used, redact before export (Drains price listed as $0.50 volume, per-GB inferred).
**Done when.** A 10,000-request scripted burst on the throwaway project is stopped by the edge rule before any sandbox is created (count sandboxes created = rule-limited number); spike 9 and 10 results in docs/security/spikes/.
**Depends on.** SEC-C4-08.  **Trade-offs.**
- Challenges and BotID add friction to a no-login scout and can fail real users behind shared IPs.
- Deep Analysis cost scales with traffic: keep it to the start endpoint only.
**Evidence.** ops-07; [Rate limiting](https://vercel.com/docs/vercel-firewall/vercel-waf/rate-limiting) (2026-08-28, verified); [BotID](https://vercel.com/docs/botid) (2026-06-16, verified); [Log drains](https://vercel.com/docs/drains) (2026-09-01, verified).

---

### SEC-C4-10 - Make the compose fallback a real public-mode stack, not a hosted-mode one

| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B | P1 | M | high | agent-session | None for `backend/deploy/*` (not a HARD STOP); `uv.lock`/`pyproject.toml` not touched |

**Why.** The only built deployment is `backend/deploy/docker-compose.yml`, and line 62 hard-codes `PHIUTO_MODE: hosted`; the env examples carry no public-mode variables and `smoke.py` has no public leg (ops-01). If the Vercel spikes fail, the fallback is not deployable as the product the founder chose. The compose hardening (read-only root, cap_drop ALL, seccomp, Caddy, egress firewall) was reviewed for the app container, but it protects `hosted`. Also: register-sync shares the whole env_file, so every new vendor secret lands in the sidecar (ops-08), and the SearXNG settings come from a tracked file (supplychain-searxng-keys-in-tracked-file).
**Do.**
1. Make `PHIUTO_MODE` come from the env file with no default, with a `public` example env (operator key, daily ceiling, proxy settings the boot refusals require).
2. Add a public leg to `backend/phiuto/smoke.py` (or the deploy test harness) and assert in `tests/test_deploy.py`: PHIUTO_MODE has no hosted default, register-sync gets an allowlist of variables, SearXNG is `read_only`, Caddy has `request_body max_size`, app has a nofile ulimit. Mutation-check each assertion.
3. Move SearXNG settings to an untracked path.
4. Keep this path as the fallback and document it as such in HANDOFF-deploy.md; note it has no Vercel-style per-scout VM isolation (a Chromium escape reaches the app container, not a throwaway VM).
**Done when.** `cd backend && uv run pytest tests/test_deploy.py` is green and red when each planted regression is made; a compose `config` render for public mode contains no `hosted` literal.
**Depends on.** none (feeds SEC-C4-08).  **Trade-offs.**
- Maintaining two deployment paths costs attention; the fallback is only credible if it is tested.
- Single VM is a single point of failure; backups and restore are a separate cluster's work.
**Evidence.** ops-01, ops-08, ops-live reconciliation (infra-public-deploy-path-missing, infra-defence-in-depth-gaps, infra-register-sync-secret-sprawl); imp-04 of ops-live. Doc/code claim only; nothing deployed.

---

### SEC-C4-11 - Live-posture regression script: headers, DNS and routes versus the repo's rules

| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| D | P3 | S | low | agent-session | None (read-only requests to the founder's own site; not a vendor API) |

**Why.** The live probe found the repo's "unlisted" rule, the CSP's connect-src (engine origin unset in production, so /scout cannot reach any engine) and the sitemap all disagreeing in one afternoon. Drift between config and production is a class; one script makes it visible.
**Do.**
1. Add `tools/checks/live-posture.sh` (curl/dig only) that prints and asserts: security headers on /, /product, /scout/run; no `access-control-allow-origin` surprise beyond Vercel's static default (record as known); sitemap URLs versus the decided route list; noindex header on the internal route; SPF/DMARC/CAA/MX present once SEC-C4-06 lands; security.txt 200 and its Expires date in the future; cert not-after more than 14 days away.
2. Run it by hand after each production deploy and before each gate review; do not put it in CI (CI edit is a HARD STOP and would need network).
**Done when.** The script fails today on missing SPF/security.txt and passes after SEC-C4-01 and 06; the failing output is saved with date.
**Depends on.** SEC-C4-01, 06.  **Trade-offs.**
- Manual run means it can be skipped; cheap to run and cheap to ignore.
**Evidence.** ops-04, ops-03, ops-live probe 2026-10-05; method only.

---

## Not recommended

- **Nonce-based CSP via dynamic rendering or middleware.** Gives up static prerendering, adds a server on a site that is deliberately static, and the site has no per-request secrets to protect. Tracked instead as the SRI Report-Only spike (SEC-C4-05).
- **Trusted Types enforcement** (`require-trusted-types-for 'script'`). Baseline since Feb 2026, but Next's own inline scripts and hydration make an enforced policy a large risk of a broken site; the render-contract check (SEC-C4-03) closes the sink class cheaper.
- **Bumping react / react-dom for advisories.** The audit removed the claim that 19.1.1 is in the React2Shell range; only `react-server-dom-*` were affected and Next 15.5.7+ carries the fix.
- **"All Deployments" Deployment Protection or Password Protection on production.** Protects the whole project, not a route; it would break a public marketing site (Password Protection $20 per month per project on Pro, verified). Use for previews only.
- **robots.txt Disallow for the internal demo.** Advertises the path to anyone reading robots.txt.
- **A report-collector endpoint for CSP violations.** The site has no backend and must not imply one; console inspection in the spike suffices.
- **Installing `@vercel/sandbox` or any SDK into `frontend/`.** Violates the npm freeze. Any control plane must live in a separate project after an explicit founder exception.
- **E2B Embed as the fallback.** Vendor README calls it an evaluation package, not production; the compose VM is the tested fallback.
- **Claiming "Cloudflare/Modal isolation is weaker than a microVM", or "Kubernetes burden is high" as fact.** Unsourced or vendor opinion (auditor removed).
- **Sandbox-origin Calendly iframe token lists, 2FA setting names and Activity Log claims.** Not verified; check in the dashboard instead.
- **DNSSEC as an urgent item.** Modest benefit for a marketing domain and a self-inflicted-outage mode; done last in SEC-C4-06.

## Open questions for the founder

1. **Demo surface (ADR-0002).** Public and honestly fictional, or stripped from production? Who approved /demos, /demos/scout, /product/scout, /product/lead-engine and /demos/lead-engine as public routes? (SEC-C4-01.)
2. **Vercel plan tier.** Hobby or Pro? Rate-limit rule count, log retention, drains, Skew Protection and sandbox limits all depend on it; the evidence does not say which plan the site is on.
3. **Mail provider and mailbox ownership.** Who reads security@ and privacy@, and what is the response time promise? A bus factor of one (ops-06) applies. Which registrar holds phiuto.com (affects DNSSEC DS)?
4. **Delete-secret storage** (localStorage versus session) and acceptance of the residual same-origin XSS exposure (fe-04).
5. **Approval to bump next to 15.5.27** after the cooldown ends, through the approval flow.
6. **Is a Vercel exception to the npm freeze acceptable** for a separate control-plane project, or does the API stay on the compose VM until the freeze is revisited?
7. **Overlaps with other clusters.** Boot allowlist for Jev/treg/PixelRAG in public mode (ops-02, pub-01) belongs to the integrations/privacy cluster; abuse caps, OpenAI hard limit and per-IP buckets belong to the abuse/wallet cluster; the emergency patch lane and the CI/HARD STOP edits (OSV in the audit workflow, build-output allowlist) belong to the supply-chain cluster; backups and restore rehearsal (ops-09) belong to ops/resilience; Vercel sub-processor and transfer paperwork belongs to privacy/counsel.
8. **Evidence not found.** No researched, fetched source for DNS/mail hygiene (the research failed); no source for the Vercel Spend Management setting names; the primary Next.js July 2026 advisory page was not read; the "exploited in the wild" claim for React2Shell rests on an unopened article; Vercel's residency of control-plane metadata and logs is undocumented; vendor terms and DPAs for Vercel were not read; every Sandbox cost and latency is an estimate.


---

# C5 - Supply chain, CI/CD, secrets, identity and the AI-agent development environment

Draft 2026-10-05. Status: nothing here is implemented. Evidence labels: **code** = traced in the repo by the review and confirmed or narrowed by a skeptic; **doc** = claimed in a repo document only; **web** = a source whose audit status is verified or partly. Every edit under a HARD STOP path (tools/guard/**, .githooks/**, .github/workflows/**, .github/dependabot.yml, frontend/package*.json, backend/pyproject.toml, backend/uv.lock) is a proposal that needs founder approval via the approval flow (one item at a time, because the 4-hour flag is repo-wide).

Shape of the cluster: the guard machinery is good but it is (a) half-applied (the approved 2026-09-29 bundle never landed), (b) detection-only (CI reports, Vercel deploys anyway), and (c) blind to the things that changed since the audit (Chromium, new vendor keys, agent permissions). The plan lands the bundle, turns detection into a gate, closes the key and agent-permission gaps before a real key exists, then covers freshness and policy.

### SEC-C5-01 - Re-stage and apply the approved guard/CI bundle (and finish the two rows it never covered)
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| A | P0 | S | high | founder + agent-session | HARD STOP (tools/guard/**, .github/workflows/**); approval flow |

**Why.** The bundle approved 2026-09-29 (Python advisory feed, backend tests and image build in CI, guard hardening) has not landed: `apply.sh` refuses because commit 7c83bd0 changed `tools/guard/allowlist.txt` and `tools/guard/SHA256SUMS`, so two BASE hashes are stale (sc-02, supplychain-no-backend-vuln-intake, supplychain-backend-not-in-ci, supplychain-allowlist-disables-secret-scan, supplychain-uv-cooldown-skipped-in-ci, supplychain-env-secret-shapes-unguarded). Two register rows labelled STAGED (supplychain-bundle-check-wrong-bundle, supplychain-action-pins-behind) have no staged fix at all, and `apply.sh` is not atomic (sc-08).
**Do.**
1. Agent (allowed, it lives under docs/): in `docs/security/staged-hardstop/` rebuild the staged `allowlist.txt` from the current one minus the six workflow/hook lines, refresh the two BASE.sha256 entries, make `apply.sh` use `mktemp` + `trap` and print the `git checkout --` restore command on failure (sc-08).
2. Agent: either stage the missing fixes (bundle-destination check needs the final API domain in `tools/guard/build-output-hosts.txt`; action pins need an ls-remote comparison, see SEC-C5-06) or relabel the two register rows "open" in the register so nothing claims they are handled.
3. Founder: approve once, set the flag per APPROVAL-FLOW.md, run `apply.sh`; its step 4 runs `guard.sh tracked`. Read `git diff --stat -- tools .github` before anything is committed (founder commits).
4. After the first CI run, confirm the new `backend` job (40-minute timeout) and `advisories` job are green and that the weekly audit fails when OSV is unreachable (as designed).
**Done when.** `bash docs/security/staged-hardstop/apply.sh` exits 0 on a clean tree; `bash tools/guard/guard.sh staged` is clean; CI shows `verify`, `backend`, `advisories` jobs; `node tools/guard/pyadvisories.mjs` prints "no unacknowledged advisory" (the 2026-10-05 read-only run gave 44 packages, 0 unacknowledged, 2 acknowledged pytest advisories expiring 2026-12-31); the two register rows are either fixed or marked open.
**Depends on.** none for steps 1-3; step 2's bundle-destination fix depends on the final API domain (founder, Vercel decision).  **Trade-offs.**
- Blast radius: every commit runs the new guard; a false positive blocks commits until allow-listed; CI gains an outbound call to api.osv.dev (a check, not build input) and minutes of runtime.
- OSV is a third-party dependency for a check; the ack file with expiry is the escape hatch.
**Evidence.** code: sc-02, sc-08; register: supplychain-no-backend-vuln-intake (partial), supplychain-backend-not-in-ci, supplychain-allowlist-disables-secret-scan, supplychain-uv-cooldown-skipped-in-ci; doc: PROPOSALS-hard-stop.md items 1-4. No web source needed.

### SEC-C5-02 - Make CI a gate: stop deploys on red (server-side enforcement the repo cannot provide)
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B | P1 | S | high | founder | Money (GitHub Team about 4 USD/user/month per the review, unverified; Vercel plan) |

**Why.** CI "reports, does not gate": a push to main deploys regardless of a red run, and the layering table in SUPPLY-CHAIN.md still says CI is "Bypassable by you: No" (sc-01, narrowed by the skeptic to medium because the deployed artefact is a static site; it rises to high the moment the API ships from the same main). Precedent: tj-actions/changed-files (CVE-2025-30066) began with a stolen PAT and rewritten tags, so the controls that matter are the ones a stolen token cannot switch off.
**Do.**
1. Founder, pick one (or both): (a) Vercel Project > Settings > Git > Deployment Checks (or Ignored Build Step) requiring the GitHub check `CI / verify` (and `CI / backend`, `CI / advisories` after SEC-C5-01); keep job names stable; ensure Force Promote is limited to the owner; (b) GitHub branch ruleset on main (Settings > Rules > Rulesets): require status checks, require a pull request, block force pushes, restrict deletions. On the Free private-repo plan rulesets are unavailable per the review, so (b) needs an upgrade; confirm current plan limits first (not verified in the web audit).
2. Founder: Settings > Actions > General: workflow permissions "Read repository contents", untick "Allow GitHub Actions to create and approve pull requests", fork PR approval for outside collaborators.
3. Add CODEOWNERS covering `.github/workflows/`, `tools/guard/`, `.githooks/` and require code-owner review in the ruleset (GitHub's own secure-use page recommends CODEOWNERS on workflows). With a one-person team this only helps if a second reviewer or a deputy exists; otherwise skip and rely on 1.
4. Drill: push a branch-less trivial failing change on a scratch fork or temporarily force a check red and observe that Vercel does not promote.
**Done when.** A deliberately red `CI / verify` does not produce a production alias change (drill logged in docs/security/EVIDENCE.md with date); `gh api repos/<owner>/phiuto/rulesets` (or the Vercel project setting screenshot) shows the required checks; SUPPLY-CHAIN.md layering row is corrected to "reports, gated by Vercel/ruleset".
**Depends on.** SEC-C5-01 (so the required job names exist).  **Trade-offs.**
- Solo founder: required PRs add friction; Vercel Deployment Checks hold promotion without forcing PR workflow.
- Dependabot PRs on main trigger deploys; with the gate they wait for green. Force Promote remains an owner bypass by design.
**Evidence.** code: sc-01; doc: SUPPLY-CHAIN.md:10; [Vercel Deployment Checks](https://vercel.com/docs/deployment-checks) (2026-08-11, verified: holds promotion, Force Promote bypasses, job-name stability, automatic aliasing must be on); [GitHub secure use reference](https://docs.github.com/en/actions/reference/security/secure-use) (undated, verified); [Coralogix on CVE-2025-30066](https://www.coralogix.com/blog/github-action-supply-chain-attack-cve-2025-30066) (2025-03-14, verified). Plan limits and prices: not verified.

### SEC-C5-03 - Account and key hygiene before a real key exists (GitHub, Vercel, OpenAI, registrar)
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| A | P0 | S | critical | founder | Founder-only actions (accounts); OpenAI credit (money, order of tens of EUR prepaid) |

**Why.** Every secret and lever sits with one person (ops-06), and the Vercel April 2026 incident shows the realistic path: a third-party tool's OAuth grant led to takeover of an employee's Google then Vercel account and exposed non-sensitive env vars. The first real OpenAI key is also Phiuto's only hard monetary exposure, and the only hard cap (prepaid credit, auto-recharge off) is not yet done (ops-05 doc).
**Do.**
1. Passkey or authenticator-app MFA on GitHub, Vercel, OpenAI, Cloudflare/registrar and the mailbox provider; remove SMS fallback where offered (SMS removal is advice, not sourced); review connected OAuth apps and Google Workspace third-party grants on each.
2. OpenAI: dedicated project for the scout; project key with an expiry date and a hard monthly spend limit; prepaid credit with auto-recharge OFF; one key per environment; EU data-residency is a per-project choice at creation, so decide it BEFORE creating the project (EU availability of web_search/Responses is unverified; coordinate with the vendor cluster). Calendar entry to rotate before expiry.
3. Vercel: mark every secret env var "Sensitive" (Production and Preview only; team policy toggle under Security & Privacy, owner role) and never put the OpenAI key in a non-sensitive var; review Activity Log and Integrations.
4. Name a deputy with revoke-only rights (OpenAI project member, Vercel member) and keep a sealed copy of recovery codes (ops-06).
5. Rotate-on-exposure rule: any key seen in an agent transcript, paste or log is rotated, no judgement call.
**Done when.** A one-page checklist in docs/security/FOUNDER-ACTIONS.md with date and a yes/no per account; an OpenAI test: key revoked in the dashboard returns 401 from a read-only `models` call run by the founder; Vercel env list shows no non-Sensitive secret.
**Depends on.** none.  **Trade-offs.**
- Hard spend limits stop traffic: a legitimate burst fails closed (intended; denial-of-wallet is the top abuse risk).
- A deputy widens the trust circle; revoke-only scope limits it.
**Evidence.** code/doc: ops-06, ops-05; [Vercel April 2026 security incident bulletin](https://vercel.com/kb/bulletin/vercel-april-2026-security-incident) (2026-04, partly: date and malware detail unconfirmed); [Vercel Sensitive environment variables](https://vercel.com/docs/environment-variables/sensitive-environment-variables) (2026-08-28, verified); [OpenAI production best practices](https://developers.openai.com/api/docs/guides/production-best-practices) (undated, partly: expiry and spend limits verified, IP allowlisting NOT on the page, do not rely on it); [OpenAI your data](https://developers.openai.com/api/docs/guides/your-data) (undated, verified).

### SEC-C5-04 - Third-party keys cannot reach a public-mode process by accident (boot refusal, env segregation)
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| A | P0 | S | high | agent-session | none (backend/phiuto and backend/deploy are not HARD STOP); Jev terms are a founder/counsel item |

**Why.** One stray line in the shared env file turns on a processor whose terms are unread: Jev switches on whenever `TYPESAFE_API_KEY` is set (pub-01, ops-02: `engine.py:339`, `config.py:285,353`), `hosting.py` refuses only PixelRAG, and `register-sync` receives the whole `env_file` including every vendor token (ops-08, infra-register-sync-secret-sprawl). This is the same class as the audit's "guards one layer too high" lesson: the refusal must sit at boot, on the path production takes.
**Do.**
1. In `backend/phiuto/hosting.py` add one allowlist of optional vendors for public mode (Jev, treg, PixelRAG, Brave/Marginalia, Reddit) that refuses to boot, or ignores with a loud log, any not explicitly enabled by `PHIUTO_ALLOW_<VENDOR>=1`; print the active recipient list at boot.
2. Give `register-sync` a minimal env (blank the rest via `environment:` or a separate file) in `backend/deploy/docker-compose.yml`.
3. Add `backend/deploy/public.env.example` and make `PHIUTO_MODE` required with `:?` (ops-01) so the refusals are exercised by a committed deploy path.
4. Add the TypeSafe row to `docs/security/SUBPROCESSORS.md` before any live use (founder + counsel read the terms).
5. Tests in `backend/tests/test_security_*.py` and `test_deploy.py`; mutation-check each (revert the refusal, see red).
**Done when.** `cd backend && uv run pytest -k "hosting or deploy"` passes, and the mutation check (comment out the refusal, add `TYPESAFE_API_KEY=x` to a public-mode env) fails the test; compose assertion fails if register-sync gains `OPENAI_API_KEY`.
**Depends on.** none.  **Trade-offs.**
- Overlaps cluster owning new integrations and privacy (see conflicts); implement once, cross-reference.
- Operators must set an explicit flag to use an integration in public mode (intended friction).
**Evidence.** code: pub-01, ops-02, ops-08, ops-01; register: infra-register-sync-secret-sprawl, supplychain-searxng-keys-in-tracked-file (cannot-tell: not re-traced, verify). No web source.

### SEC-C5-05 - Harden the agent environment now: permissions, secret reads, shell writes
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| A | P0 | S | high | founder + agent-session | User-level ~/.claude/settings.json is the founder's; .claude/hooks and settings are NOT HARD STOP but hard-stop-paths.json lists them as warn-only |

**Why.** The hard-stop guard only sees Write/Edit tool calls, and the user-level allowlist pre-approves `python3 -c`, `python -c` and `node -e`, so an agent can rewrite tools/guard, .githooks, uv.lock or the hooks themselves with no prompt; `find:*` allows `-exec`/`-delete`; `safety-guard.sh` fails open and blocks shell writes only for package.json files; there is no deny on reading .env, ~/.ssh, ~/.aws (sc-05). Precedents: the s1ngularity attack began with phishing and then abused locally installed AI CLIs (Claude, Gemini, Q) to hunt for secrets; the Rules File Backdoor shows hidden-Unicode instructions in config files steering code agents.
**Do.**
1. Founder: delete the user-level prefix rules for `python3 -c`, `python -c`, `node -e`; replace with exact-command rules for the few commands actually used. Remove `find:*` from project settings or replace with `find <path> -name ...` patterns.
2. Add deny rules: Read of `**/.env`, `**/*.env`, `~/.ssh/**`, `~/.aws/**`, `backend/var/**`.
3. Agent: extend `.claude/hooks/safety-guard.sh` to refuse shell writes (redirects, tee, sed -i, python `open(...,'w')`, mv/cp onto) naming uv.lock, pyproject.toml, tools/guard, .githooks, .github, .claude/hooks, .claude/settings.json; make it fail closed on missing jq (document the trade-off).
4. Switch the `agent_harness` category in `.claude/hard-stop-paths.json` from warn to ask.
5. Keep real keys out of agent context: run live drills from a shell the agent cannot read, never paste a key into a session; create one canary credential (a Canarytokens AWS-key token, free) in an `.env`-looking decoy file the deny rule guards; alert goes to the founder's mail.
**Done when.** An agent attempt in a throwaway session to run `python -c "open('tools/guard/guard.sh','a')..."` produces a prompt or a block (record in .claude/logs); `Read backend/.env` is denied; the decoy canary fires when touched in a test.
**Depends on.** none.  **Trade-offs.**
- More permission prompts; offset by the 589-rule allowlist being replaced by exact rules for the recurring commands.
- A write-detecting hook is heuristic (shell can obfuscate); it removes the accidental and lazy path, the hard boundary is SEC-C5-02 plus the CI tamper check.
- `Bash-based edits are never audited` stays true; honest statement in SECURITY-OVERVIEW.
**Evidence.** code: sc-05, sc-06; memory: approval flags are repo-wide; [Okta on s1ngularity](https://www.okta.com/en-se/blog/threat-intelligence/the-s1ngularity-attack--when-attackers-prompt-your-ai-agents-to/) (published 2025-10-06, verified); [Pillar Security, Rules File Backdoor](https://pillar.security/blog/new-vulnerability-in-github-copilot-and-cursor-how-hackers-can-weaponize-code-agents) (2025-03, partly: attack confirmed, exact quoted phrase not); [Canarytokens guide](https://docs.canarytokens.org/guide/) (undated, verified).

### SEC-C5-06 - Dependency freeze versus security patches: an explicit emergency lane, explicit cooldown, verified pins
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B | P1 | S | high | founder (policy) + agent-session | HARD STOP for .github/dependabot.yml and any lockfile change; founder decision on policy |

**Why.** The freeze (no new npm deps; Python only via the freeze) is correct for supply-chain risk but says nothing about a CVE in the single runtime dependency (Next 15.5.x) or in lxml/starlette/curl-cffi that process attacker-chosen input. Dependabot's implicit cooldown is 3 days for version updates and security updates are exempt, so the 14-day policy lives only in the guard; the guard and Dependabot disagree silently. Action pins are checked for shape, not for being reachable from the commented tag (sc-09).
**Do.**
1. Founder: write a half-page "emergency patch lane" in docs/SUPPLY-CHAIN.md (not HARD STOP): a security-advisory patch of an EXISTING dependency may bypass the 14-day cooldown with a named exception line (package, advisory id, date, reviewer), still `--ignore-scripts`, still lock-diff review; it is not permission to add a dependency. Same for Python via `advisory-ack.txt` expiry. npm 12 (2026-07-08) defaults install scripts off; keep `--ignore-scripts` regardless.
2. Needs approval (dependabot.yml): add explicit `cooldown: default-days:` to the github-actions entry, plus the staged `uv`/`docker` entries with `open-pull-requests-limit: 0` (security PRs only). Verify `semver-major-days` is accepted for github-actions before adding it (the web audit could not confirm).
3. Agent, read-only now: `git ls-remote` the two pinned action repos and compare the tag object to the pinned SHAs for checkout and setup-node (sc-09); review the pending checkout 7.0.1 and setup-node 7.0.0 PRs' upstream diffs before the founder merges. Add the comparison to the weekly audit (HARD STOP, bundle with SEC-C5-01 or SEC-C5-05's later approval).
**Done when.** SUPPLY-CHAIN.md has the lane with one worked example; `git ls-remote https://github.com/actions/checkout <tag>` output matches the pinned SHA (recorded in the register); dependabot.yml diff shows the explicit cooldown.
**Depends on.** SEC-C5-01 (advisory feed supplies the trigger).  **Trade-offs.**
- A lane is a policy hole if abused; the dated exception line and the weekly audit make it visible.
- Dependabot `uv` honouring `exclude-newer` is unverified; with the PR limit at 0 it can only open security PRs, which are exempt from cooldown by design.
**Evidence.** code: sc-09, supplychain-action-pins-behind; [Dependabot options reference](https://docs.github.com/en/code-security/dependabot/working-with-dependabot/dependabot-options-reference) (undated, verified: 3-day default, security updates exempt; semver-major-days for github-actions not confirmed); [GitHub changelog, Dependabot default cooldown](https://github.blog/changelog/2026-07-14-dependabot-version-updates-introduce-default-package-cooldown/) (2026-07-14, verified); [The Hacker News on npm 12](https://thehackernews.com/2026/07/npm-12-disables-install-scripts-by.html) (2026-07-08, verified); [Securelist, Shai-Hulud 2.0](https://securelist.com/shai-hulud-2-0/118214/) (2025-12, verified: preinstall script, 800+ packages). The "comparable-team convention" claim is unsourced and not used.

### SEC-C5-07 - Chromium, Debian and image freshness: a weekly check and a rebuild cadence
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B | P1 | M | high | founder (approval) + agent-session | HARD STOP (.github/workflows/audit.yml, tools/guard/**); needs the deploy path decision (compose vs Vercel Sandbox) |

**Why.** The renderer that executes pages chosen by anonymous visitors is a Playwright-pinned Chromium downloaded at build time with no hash check, plus an unpinned Debian apt layer; the staged advisory checker only queries PyPI, and digests never receive security rebuilds (sc-03 narrowed to medium; infra-chromium-patch-cadence, supplychain-chromium-download-unverified). A Chromium n-day plus an attacker-chosen page is the realistic route to the container; the sandbox and egress firewall limit it, but nothing tells the operator the browser is behind.
**Do.**
1. Agent: a zero-dependency Node script (`tools/guard/freshness.mjs`, staged under docs/security/staged-hardstop/) that reads the Playwright version from `backend/uv.lock`, maps it to the Chromium revision, compares it to current stable (one HTTPS GET) and fails the weekly audit when behind by more than N days (founder sets N; suggest 14, an estimate); also reads a tracked `backend/deploy/IMAGE-REBUILT.date` and fails if older than 14 days.
2. Founder: fortnightly rebuild routine recorded in that date file; prefer building once in CI and deploying the digest (the Dockerfile comment already says so; no CI build exists until SEC-C5-01 lands).
3. Record the downloaded Chromium archive hash per release in a tracked file and verify in the CI `backend` job.
4. Same cadence applies to the Vercel Sandbox image if that design is approved (note as a spike).
**Done when.** The audit run goes red in a test where the date file is backdated 20 days (mutation check); the file records the Chromium revision and hash; the DEPLOY.md rebuild step names the command.
**Depends on.** SEC-C5-01.  **Trade-offs.**
- Weekly audit gains an outbound call and can fail for upstream reasons (it should fail closed with a message, like the OSV step).
- Pinning hashes adds a manual step per Playwright bump, which already happens through the freeze.
**Evidence.** code: sc-03, imp-03; register: infra-chromium-patch-cadence (open), supplychain-chromium-download-unverified (open). No web source (CVE feed for Chromium not fetched; stated as a gap).

### SEC-C5-08 - Close the secret-detection gaps and make the history scan finish
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B | P1 | S | medium | founder (approval) + agent-session | HARD STOP (tools/guard/secret-patterns.txt, secretscan.sh, guard.sh, SHA256SUMS) |

**Why.** Unquoted `KEY=value` lines are not flagged, including every new vendor key (TYPESAFE_API_KEY, TREG_TOKEN, BRAVE_API_KEY), in the current or the staged pattern set (sc-04); `guard.sh history` did not finish in 280 s on 32 commits and `tracked` silently skips files deleted in the working tree while printing "clean" (sc-07). A manual check found no key shapes in history (git grep over all revisions, 2026-10-05), so this is a prevention gap, not a known leak.
**Do.**
1. Agent stages in `docs/security/staged-hardstop/`: one pattern for unquoted assignments to `NAME_(API_KEY|TOKEN|SECRET)` with a 20+ char non-placeholder value, plus named patterns for the TypeSafe, treg, Brave and Marginalia variables; the existing `guard:allow-secret` pragma handles docs false positives.
2. Rewrite history mode to one `git log -p` pass; make an unreadable tracked file a counted failure (sc-07).
3. Founder decision on GitHub Secret Protection (push protection and secret scanning for private repos): the web audit confirms only a "$19 per active committer" docs example, not the real price or per-month basis, so get the current quote; partner-pattern revocation covers public repos and npm only, so it does not protect this private repo. Cheaper alternative: the guard pre-commit hook plus the canary from SEC-C5-05.
4. Bundle the approval with SEC-C5-01's follow-up, regenerate SHA256SUMS.
**Done when.** `printf 'TYPESAFE_API_KEY=%s\n' "$(head -c 24 /dev/zero | tr '\0' a)" | grep -E -f tools/guard/secret-patterns.txt` matches (synthetic value, no real key); `time bash tools/guard/guard.sh history` finishes in under a minute on the current repo; deleting a tracked file makes `guard.sh tracked` report it.
**Depends on.** SEC-C5-01.  **Trade-offs.**
- False positives in docs and fixtures; handled by the pragma and visible in review.
- Pattern scanning is shape-based and will never catch an unlabelled value; that is why rotation (SEC-C5-03) is the real remedy.
**Evidence.** code: sc-04, sc-07, imp-06; [About secret scanning for partners](https://docs.github.com/en/code-security/concepts/secret-security/about-secret-scanning-for-partners) (undated, verified: public repos and public npm only); [Estimating the price of Secret Protection](https://docs.github.com/en/code-security/securing-your-organization/understanding-your-organizations-exposure-to-leaked-secrets/estimating-the-price-of-secret-protection) (undated, example only; actual cost unverified).

### SEC-C5-09 - Tamper-evidence for the harness and approval flags (one-use, listed paths)
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B | P1 | M | medium | founder (approval for the manifest part) + agent-session | HARD STOP for adding hooks to the CI tamper manifest (tools/guard/SHA256SUMS) |

**Why.** `.claude/hooks/**` and `hard-stop-paths.json` are tracked but not hashed in SHA256SUMS; `.claude/settings.json` is gitignored so a change leaves no diff; and approval flags are repo-wide with a 4-hour TTL, so a concurrent session can use someone else's flag and Bash edits are never audited (sc-05, memory note on approval flags). Thirteen git-sourced plugin marketplaces and 59 enabled plugins run code with the developer's rights (sc-06, suspected, auto-update/pinning not verified).
**Do.**
1. Agent: make the approval flag carry the exact file list and consume it after one use or 15 minutes; log the session id (hook edit; not HARD STOP) (imp-04b).
2. Needs approval: add `.claude/hooks/**` and `.claude/hard-stop-paths.json` to the CI-verified manifest so a hook edit shows as a red tamper check (same limit as the guard: a coordinated edit of both passes, documented residual).
3. Founder: prune plugins to what the repo uses (CLAUDE.md names nine skills used out of 1,804); check whether marketplaces auto-update; pin where the client supports it; keep `remoteControlAtStartup` a conscious choice.
4. Founder/agent: store a hash of `.claude/settings.json` in a local-only file and have the SessionStart hook warn on drift (cheap; this file is gitignored so git cannot do it).
**Done when.** A second session that tries to use a flag for a path not in its list is refused; a one-byte change to a hook turns the CI tamper step red; the plugin list in user settings is down to the audited set (founder attests).
**Depends on.** SEC-C5-05, SEC-C5-02 (CI must gate for the tamper check to matter).  **Trade-offs.**
- A tamper check cannot stop an attacker who edits hook and manifest in one commit; SEC-C5-02 review rules are the mitigation.
- Pruning plugins removes convenience; reinstall on demand.
**Evidence.** code: sc-05, sc-06, imp-04, imp-04b; doc: memory notes on approval flags and agent harness tuning (UNVERIFIED in this pass beyond the review); [Okta on s1ngularity](https://www.okta.com/en-se/blog/threat-intelligence/the-s1ngularity-attack--when-attackers-prompt-your-ai-agents-to/) (2025-10-06, verified).

### SEC-C5-10 - Repo exposure posture and doc truthfulness before outside eyes (contractor, buyer, public launch)
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| C | P2 | M | medium | founder + counsel for notice wording | Founder decision on repo split; counsel for buyer-facing claims |

**Why.** Several repo docs claim more than the code does, and a buyer or contractor reads them (INCIDENT-RESPONSE.md:214 "no phiuto data plane to rotate" is true only of the site and CI; SUPPLY-CHAIN.md layering table; SLO.DRAFT backup claims) (register: supplychain-incident-runbook-no-backend, supplychain-doc-scope-stale, ops-06). Making the repo public or inviting a contractor exposes full history, including the unfixed-vulnerability register (AUDIT-2026-09-28.md is already in history on origin/main) (imp-05).
**Do.**
1. Agent: correct SUPPLY-CHAIN.md layering table and INCIDENT-RESPONSE.md body text to match SEC-C5-02's final state and the backend's key custody; every claim in SECURITY-OVERVIEW.md that depends on this cluster gets an EVIDENCE.md row with a command or screenshot, or moves to the "not true yet" section (section 8).
2. Founder: rule written in SUPPLY-CHAIN.md: the repo is never made public; a contractor gets a split repo containing frontend/ only with fresh history; internal/AUDIT, handoffs, legal drafts, identity/ and backend/ stay private; secret scanning and branch rules on before any invite.
3. Operational: rotate any key that ever sat in a local env file near the tree before inviting anyone.
**Done when.** `grep` of the docs for "Bypassable by you: No" and "no phiuto data plane" returns no unqualified hit; EVIDENCE.md has a dated row for each claim this cluster supports.
**Depends on.** SEC-C5-02, SEC-C5-03.  **Trade-offs.**
- Splitting the site into its own repo is a hosting decision (Vercel project wiring) and costs a day of care; only worth it when an outsider actually needs access.
- Honesty edits shrink the sales narrative short-term.
**Evidence.** code/doc: imp-05, register supplychain-incident-runbook-no-backend (partial), supplychain-doc-scope-stale (partial); doc claims only for the SLO text.

### SEC-C5-11 - Secrets and integration rules decided before a roadmap feature ships
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| D | P3 | S | medium | founder (decisions) + agent-session | Founder decision; any dependency is gated by the freeze |

**Why.** The roadmap docs plan HMAC webhooks and HubSpot/Salesforce/Attio write-back, which would introduce stored third-party tokens and signing keys into a product that today stores none (the "key never stored" decision came from the no-new-deps freeze). The research recommends deciding the rules first; the code-line claims in the research notes (for example PHIUTO_SECRET used raw at several call sites) were NOT re-verified in this pass.
**Do.**
1. ADR before the first CRM feature: default is do not store CRM tokens (user pastes per session or uses the CRM's own app); if storage is needed, choose a managed secret store or an approved dependency through the freeze (there is no stdlib AEAD, from general knowledge, not a fetched source).
2. If tokens are ever stored: OAuth per RFC 9700 (PKCE, rotated or sender-constrained refresh tokens).
3. Webhooks: server-side signing only (the demo's browser secret must never ship), constant-time compare, timestamp tolerance (5 minutes suggested), SSRF protection on destination URLs.
4. Derive per-purpose keys from PHIUTO_SECRET with HKDF (about ten lines over stdlib hmac; the stdlib has no HKDF) rather than using it raw; verify the call sites first.
**Done when.** ADR merged with the three rules; a test fails if a webhook signer is imported in a browser bundle.
**Depends on.** none.  **Trade-offs.** Constrains the CRM roadmap; saves a credential-store build.
**Evidence.** [RFC 9700](https://www.rfc-editor.org/rfc/rfc9700.html) (2025-01, verified); [Standard Webhooks spec](https://github.com/standard-webhooks/standard-webhooks/blob/main/spec/standard-webhooks.md) (undated, verified; "shown once" not confirmed); [RFC 5869](https://www.rfc-editor.org/rfc/rfc5869.html) (2010-05, verified); [Python hmac docs](https://docs.python.org/3/library/hmac.html) (undated, verified: constant-time compare). Code claims unverified here.

## Not recommended
- **Making the repo public for transparency or free secret scanning:** history carries the unfixed-vulnerability register; rewrite plus force push would be needed. Rejected by SUPPLY-CHAIN.md and imp-05.
- **Enabling npm Dependabot or any new npm tooling:** the freeze is the control; the 14-day guard cooldown plus `--ignore-scripts` already covers the install-script class that Shai-Hulud 2.0 used.
- **Paid secret-scanning add-on as a P0:** price unverified (only a docs example), partner revocation does not cover private repos; the guard plus rotation is cheaper first.
- **OpenAI IP allowlisting as a control:** not found on OpenAI's production page; Vercel egress IPs are dynamic. Do not claim it.
- **CRA/NIS2 evidence pack as a supply-chain work package:** the only source was a 404; keep as an unsourced idea for counsel (privacy cluster).
- **Invariant Labs / MCP-roundup style agent-threat claims:** removed by the auditor (no opened source).
- **Rewriting the guard in another language or adding a third-party scanner into CI:** adds a dependency and a new trust root for little gain.
- **Making SHA pinning the whole story:** a pin stops tag rewrites, not a bump to a bad commit; hence SEC-C5-06 verification and review.

## Open questions for the founder
1. Money: GitHub Team versus Vercel Deployment Checks only for SEC-C5-02? Which plan are you on for Vercel? Real prices and limits are not verified.
2. Is the site's static deploy-on-push risk acceptable until the API ships, or should SEC-C5-02 move to gate A? (Skeptic narrowed sc-01 to medium because the site is static; it rises if the API deploys from main.)
3. Deploy path: compose (built, but hard-codes hosted mode) or Vercel (unapproved)? SEC-C5-07 and the bundle-destination check differ by path.
4. Do you want a deputy with revoke-only rights, and who?
5. Jev/TypeSafe terms and DPA: unread and unsigned; SEC-C5-04 gives a boot refusal but not the legal answer.
6. How many days behind is acceptable for Chromium (N in SEC-C5-07)? I suggested 14 as an estimate, not a sourced figure.
7. Are plugin marketplaces auto-updating? Not verified; only you can read the client settings.

## Overlaps with other clusters
- SEC-C5-04 overlaps the new-integrations and public-API clusters (pub-01, ops-02): implement once.
- DNS, mail, security.txt (ops-03) and the operations runbook (ops-05) belong to the operations cluster; SEC-C5-03 only references the account side.
- Vercel architecture spend caps and Firewall (ops-07) belong to the hosting cluster.
- No python-backend research note existed on disk (neither .md nor .audited.md), so Python dependency risk rests on the code review and PROPOSALS-hard-stop.md only.


---

# C6 - Detection, incident response, independent assurance, testing and buyer-visible trust

Drafted 2026-10-05. Read-only pass: nothing implemented. Evidence labels: **code** = register/baseline finding traced in code, **doc** = rests on a repo doc claim only, **web** = verified source (audit status verified or partly).

**Gaps in my inputs.** The research notes `sdlc-testing` and `buyer-expectations` failed upstream (DIGEST: "skipped/failed"), so the test strategy rests on repo evidence only, and the ranking of "what a Nordic B2B buyer asks" is my reasoning, not a sourced survey. The `detection-response-trust` note's repo file:line claims were not re-verified by its auditor; I re-read the runbooks and EVIDENCE.md myself. Nothing has run live; every cost is a vendor-blog estimate.

**Shape.** The loop today is documents without sensors: BREACH-RUNBOOK describes the dormant accounts product, INCIDENT-RESPONSE describes repo compromise, SLO.DRAFT lists monitoring as "to build", the domain has no mailbox and no security.txt. The plan: (1) a one-page runbook and a tested kill switch, (2) four cheap signals that reach a human, (3) one table-driven invariant test plus a claim-to-test gate, (4) a disclosure channel, (5) a trust pack in the right order, (6) a pen test only after the known-open rows are closed.

---

### SEC-C6-01 - Operations runbook with three drilled kill switches
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| A-first-live-run | P0 | S | high | mixed (agent drafts, founder drills) | none (docs/ only); founder time for the drill |
**Why.** ops-05 (confirmed in the baseline): at 3am the founder would open INCIDENT-RESPONSE.md and find git-force-push triage while the OpenAI balance falls; BREACH-RUNBOOK containment still talks about `PHIUTO_SECRET` rotation and `var/ws/`, which belong to the dormant accounts product (VERIFIED "Claims vs reality"). ops-06: incident lead and notice time are `[TO FILL]`; a bus factor of one.
**Do.**
1. Write `docs/security/OPERATIONS-RUNBOOK.md`, one page, symptom -> lever -> exact command: (a) stop admissions (set `PHIUTO_MAX_DAILY_SPEND_EUR` to 0 and restart, or `docker compose stop app`; state what happens to in-flight runs: marked `interrupted`, spend charged at boot per SLO.DRAFT sec. 1); (b) revoke the OpenAI key first, then issue and deploy a new one (the app refuses to boot without a valid key); (c) delete a leaked share link (DELETE with its secret, or the `public_runs` row).
2. Put a pointer to it in the first lines of BREACH-RUNBOOK.md and INCIDENT-RESPONSE.md (these are under docs/, not hard-stop).
3. Name a deputy with revoke-only rights (OpenAI project member, host/Vercel member) and a phone number list; fill the `[TO FILL]` incident lead.
4. Drill each lever once offline against the smoke harness and record timings in the runbook.
5. If the Vercel design is approved, add a Vercel column (Spend Management pause, Firewall rule); mark it "not built" until it is.
**Done when.** A person who has never seen the repo executes lever (a) from the page alone in under 5 minutes, observed; the three drill timings are written in the file; a grep of both old runbooks finds the pointer.
**Depends on.** none for (a)-(c) on the compose path; Vercel column waits for the architecture decision.  **Trade-offs.**
- A runbook is not a control (INCIDENT-RESPONSE.md says so itself); it only pays if drilled.
- Lever (a) by env edit plus restart is crude; SEC-C6-02 adds a runtime switch.
**Evidence.** ops-05, ops-06, imp-01 (ops-live), claims-vs-reality rows on BREACH-RUNBOOK (code/doc). [NIST SP 800-61r3](https://csrc.nist.gov/pubs/sp/800/61/r3/final) (2025-04): framing of IR as part of risk management, verified.

---

### SEC-C6-02 - Runtime pause switch and provider-failure breaker
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| A-first-live-run | P1 | M | medium | agent-session | none (backend/phiuto/*.py, not hard-stop; no new dependency) |
**Why.** pub-03: the daily ceiling is read at boot; `_gate` (tenancy.py:1098-1128) has no operator-set "paused" state and no provider-health state, so stopping spend needs an env edit and restart. VERIFIED ops-live data also says OpenAI 429/quota currently end runs as "internal error" (SLO.DRAFT 3.6, doc).
**Do.**
1. Add a control-plane flag (row in control.sqlite3 or flag file) set by a new `admin pause on|off` subcommand (no HTTP admin surface exists and none should be added: EVIDENCE.md "No HTTP admin surface").
2. `_gate` returns reason `paused`; `/api/health` reports it.
3. Add a breaker: N consecutive `LLMFatal` run endings open it, reason `provider_down`, and the UI shows "temporarily unavailable".
4. Test it on the real path (through `load_hosting` + `tenancy.run_settings`, not an injected fake), and mutation-check: delete the `_gate` branch and see the test fail.
**Done when.** `admin pause on` makes a new start return `paused` within one request without restart; a fake provider returning fatal errors N times flips `/api/health` to `provider_down`; both tests are seen red under mutation.
**Depends on.** SEC-C6-01 (documents the command).  **Trade-offs.**
- A flag in the control DB is one more state to restore; keep it default-off and absent from backups' critical path.
- Breaker thresholds are guesses until the first live run (nothing measured).
**Evidence.** pub-03, ops-05 (code, read-and-traced; skeptic "not verified"). Lesson: guards one layer too high (BRIEF sec. 3).

---

### SEC-C6-03 - Minimum detection loop: four signals that reach a named human
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| A-first-live-run | P0 | S | high | founder (accounts) + agent (probe script) | founder decision: a monitoring vendor is a new sub-processor (SLO.DRAFT 2 says so) |
**Why.** availability-no-self-healing-no-alerting is open (docker restarts a crashed container, not an unhealthy one; refusal counts go to a log line only) and the compose Caddyfile keeps no access log on purpose, so there is no attribution record either (VERIFIED claims-vs-reality). Spend reconciliation is only a proposal (data-privacy/public-api imp-03). Real-world precedent: the sister repo incident in INCIDENT-RESPONSE.md was found by a person, not a sensor (doc).
**Do.**
1. Uptime: an external prober on `/healthz` and `/api/health` every minute, alert by email/push to the founder and deputy. Free tier of [Healthchecks.io](https://healthchecks.io/pricing/) (undated, verified: 20 jobs free, Business USD 20/month) fits a dead-man's-switch pattern; a self-hosted cron on a different host is the zero-vendor option. Record the vendor in SUBPROCESSORS.md (it sees only your own URL, no visitor data).
2. Spend: set the OpenAI project budget/usage email in the dashboard and keep prepaid credit with auto-recharge OFF (founder decision 2026-09-29, still a founder action). Per [OpenAI spend limits](https://developers.openai.com/api/docs/guides/spend-limits) (undated, verified) limits are monthly and enforcement is "not instantaneous"; the 50/80% thresholds were NOT confirmed, so read the dashboard and write what it actually offers. The daily euro ceiling in the engine is the fast control, the OpenAI cap is the backstop.
3. Reconcile: a daily `admin spend-check` comparing the meter's sum of `run_spend` with OpenAI's usage for the project, warn if real exceeds estimate by a set percentage (zero dependency; catches the "spend metered at run end" and Jev spend booked after answer gaps, pub-01).
4. Refusal counts: print admission refusal reasons per hour (the pub-03/ rate-limit residual says "add monitoring (refusal reasons per hour)") as one structured log line a cron greps; alert on a spike.
5. Tripwires, free: plant 2-3 [Canarytokens](https://help.canary.tools/hc/en-gb/articles/10905485310109-Canarytoken-Overview-and-Use-Cases) (undated, verified: free, one location per token; AWS-key, DNS, web-bug, document types) as a fake credential in the agent-readable places: a decoy `.env.bak` outside the repo tree and a decoy AWS-key file in the dev home. Never put a real value in notes. Whether the alert includes the attacker IP was not verified.
**Done when.** Drill: stop the app container; an alert reaches the founder's phone within 5 minutes. Drill: fire a canary; alert arrives. Drill: set the ceiling low and trip it; the refusal-spike line appears.
**Depends on.** SEC-C6-01 (what to do on alert). Uptime vendor decision.  **Trade-offs.**
- Every external monitor is one more third party; keep the payload to a URL.
- Alerts to one human at 3am are noise unless the runbook says what to do (hence dependency).
- Vercel Alerts need Enterprise or Pro + Observability Plus ([Vercel docs](https://vercel.com/docs/alerts), 2026-09-09, verified): paid, and not needed for this stage.
**Evidence.** availability-no-self-healing-no-alerting, ops-live imp-03, public-api imp-03, pub-03 (code); web as cited. [Sentry scrubbing](https://docs.sentry.io/security-legal-pii/scrubbing/) (verified server-side only): not recommended here, see Not recommended.

---

### SEC-C6-04 - Rewrite the breach runbook for the product that will actually launch
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B-closed-beta | P1 | M | high | mixed | counsel read of sec. 3; founder names lead/deputy |
**Why.** gdpr-no-personal-data-breach-procedure is only "partial": BREACH-RUNBOOK exists but its inventory lacks Jev/TypeSafe and the visitor brief, and it describes accounts, sessions and `var/ws/` (VERIFIED data-privacy and "Claims vs reality"). The 72-hour IMY clock cannot be run by an unreachable founder (ops-06).
**Do.**
1. Replace the "What holds personal data" list with the real stores for public mode: control DB, per-scout stores, share-token hashes, backups, container/Vercel logs, OpenAI and TypeSafe retained copies, and (if Vercel is chosen) Redis/Postgres/Blob and sandbox logs. Mark account-mode steps "dormant".
2. Fill the `[TO FILL]` fields (lead, deputy, contact point, promised client notice time). Create the `docs/security/internal/breach-register.md` template now.
3. Add the Swedish facts: IMY e-service, 72 hours from awareness, supplement within four weeks, and that notifications are official documents the public may request, so write only necessary details ([IMY](https://www.imy.se/en/organisations/forms-and-e-services/notification-of-a-personal-data-breach/), undated, verified).
4. Add a decision box for NIS2 applicability: Swedish law in force 2026-01-15, 24h early warning / 72h notification / one-month final report, thresholds 50 employees or EUR 10M turnover, smaller entities can be designated ([Lindahl](https://www.lindahl.se/en/expertise/national-security-trade-control/new-cybersecurity-act-implementation-of-the-nis2-directive-in-swedish-law/), 2025, verified). Phiuto is probably out of scope itself but a buyer in scope will flow duties down; counsel to confirm.
5. Run a 60-minute tabletop with a seeded scenario ("share link found indexed"), timing awareness-to-decision.
**Done when.** No `[TO FILL]` remains except counsel items; a tabletop produced a filled register row and a written IMY draft within 72 simulated hours; counsel has read sec. 3 (founder confirms).
**Depends on.** the hosting decision (stores differ); SEC-C6-01.  **Trade-offs.**
- Counsel time costs money (order of low thousands of EUR, estimate); the alternative is a self-read that the runbook itself marks as unreviewed.
- Writing the Vercel inventory before approval risks rework; write both and mark which is live.
**Evidence.** gdpr-no-personal-data-breach-procedure, ops-06, data-06 (code/doc); IMY, Lindahl (web).

---

### SEC-C6-05 - Disclosure channel: mailboxes, DNS hygiene, security.txt
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B-closed-beta | P1 | S | medium | founder (DNS, mail) + agent (static file) | founder decision on the mail provider; Vercel/Cloudflare DNS access |
**Why.** ops-03 (reproduced live 2026-10-05): phiuto.com has no MX, SPF, DMARC, CAA or DNSSEC and `/.well-known/security.txt` is 404, so the promised security@ and privacy@ addresses cannot receive mail, an erasure request would bounce (a GDPR deadline problem), and the domain is spoofable.
**Do.**
1. Founder DNS: SPF `v=spf1 -all` and DMARC `p=reject` until a real mail provider exists; then add MX for the two role mailboxes and re-open SPF; CAA for Let's Encrypt (verify the Vercel A records 64.29.17.65 / 216.198.79.65 first); enable Cloudflare DNSSEC and the DS at the registrar.
2. Create the mailboxes, forward to founder and deputy; test a mail from outside.
3. Add `frontend/public/.well-known/security.txt` from `docs/security/security.txt.DRAFT` per [RFC 9116](https://www.rfc-editor.org/rfc/rfc9116) (2022-04, verified): `Contact`, and `Expires` set under a year out (a recommendation, not a MUST). It is a static file, not a page, so the two-page rule is untouched. Next.js serves `public/` ([docs](https://nextjs.org/docs/app/api-reference/file-conventions/public-folder), 2025-06-16): that page says nothing on dot-directories, so verify the deployed URL returns 200 after the deploy; the founder lands the commit.
4. Add the Expires date to a quarterly reminder.
5. State a safe-harbour sentence only after counsel agrees (see disclose.io below). Do not open a paid bounty yet.
**Done when.** `curl -sI https://phiuto.com/.well-known/security.txt` returns 200 with the right content type; `dig` shows SPF, DMARC, CAA; a test mail to security@ arrives; a spoofed-From test is rejected by a mail-tester check.
**Depends on.** none.  **Trade-offs.**
- A published contact invites reports you must answer; set an acknowledgement time you can keep (the SLO says best effort, business hours).
- CERT-SE is only the 24/7 incident contact (cert@cert.se, 010-382 80 00, [cert.se](https://www.cert.se/), verified); it has no vulnerability intake, so do not cite it as a VDP.
**Evidence.** ops-03, ops-04 (code/live). [disclose.io](https://disclose.io/) (partly: wording differs, meaning supported); [Intigriti](https://www.intigriti.com/) (verified, offers a VDP, EU-hosting claim) as a later option.

---

### SEC-C6-06 - One invariant test per production boundary, with a mutation-check rule
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B-closed-beta | P1 | M | high | agent-session | none for tests (backend/tests/); wiring into CI is a HARD STOP (.github/workflows/**) |
**Why.** The recurring failure is green tests on the branch production never takes (BRIEF lesson 1). Concrete open case: pub-01/ops-02 show Jev switches on in public mode with only `TYPESAFE_API_KEY` set, and nothing refuses it; seven env vars introduced 2026-10-03..05 have no public-mode assertion (imp-01 and imp-05 in new-integrations). Backend tests do not run in CI at all (`ci.yml` has no backend job; the CI-and-image job is staged in the unapplied hard-stop bundle, sc-02), so a red backend suite never blocks a deploy (sc-01).
**Do.**
1. Add `backend/tests/test_security_public_wiring.py`: table-driven, goes through `load_hosting(public)` + `tenancy.run_settings` + `Engine`, one row per integration variable (`TYPESAFE_API_KEY`, `TYPESAFE_BASE_URL`, `PHIUTO_USE_JEV`, `TREG_TOKEN`, `PHIUTO_PEOPLE_PROVIDER`, `PHIUTO_PIXELRAG_URL`, Brave/Marginalia, Reddit) asserting the public-mode outcome (refuse boot, or no client built). The code fix for pub-01 is in another cluster; this test is its acceptance.
2. Add a "roles-only" end-to-end fuzz over the choke point (name-01/02 corpus, homoglyph, bidi, split variants through publicview) as one test (imp-01 data-privacy).
3. Add an OpenAI request-body canary test with a fake transport asserting `store=False`, output ceiling, `safety_identifier`, no `previous_response_id` (imp-05 data-privacy).
4. Mutation protocol: for each new invariant test, record in the test's docstring the one-line mutation that must turn it red (e.g. delete the refusal in `_internet_facing_problems`), and run it once by hand. A test never seen red is not counted as evidence in EVIDENCE.md.
5. Propose (founder approval, hard stop, blast radius = every CI run) adding the `backend` job to ci.yml; this is the same item as approved hard-stop #2 awaiting `apply.sh`.
6. No new dependency: pytest and the fake-transport pattern already exist; do not add hypothesis or mutmut (see Not recommended).
**Done when.** `cd backend && uv run pytest backend/tests/test_security_public_wiring.py` passes; reverting the pub-01 fix makes it fail; each new test's docstring names its mutation and the reviewer saw it red; (after founder approval) CI shows a backend job.
**Depends on.** pub-01 fix (other cluster) for the green state.  **Trade-offs.**
- Table tests rot when a new variable is added; item 1 should iterate over `Settings` fields so a new field with no row fails.
- Manual mutation is slower than a tool but adds no supply-chain surface.
**Evidence.** pub-01, ops-02, sc-01, sc-02, imp-01/05 (new-integrations, data-privacy) (code). No web source; the `sdlc-testing` research note failed upstream.

---

### SEC-C6-07 - Claim-to-test gate: the trust pack cannot drift silently
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B-closed-beta | P1 | M | high | agent-session | none (tools/checks/ is not a hard-stop path; wiring into CI is) |
**Why.** data-06: SECURITY-OVERVIEW and EVIDENCE.md already drifted three days after the audit (OpenAI listed as the only model-side recipient while Jev is wired at 8 seams; section 1 says a client gives only a website while brief and personas now exist; EVIDENCE rows name tests that do not cover the case, e.g. the booking token-not-logged row is success-path only). Buyers will check these claims; a false claim in a security questionnaire is worse than a missing one.
**Do.**
1. Add `tools/checks/check-security-evidence.mjs` (Node, zero dependency, like the existing `check-doc-links.mjs`): parse each EVIDENCE.md table row; fail if a named test file or symbol does not exist, or a code symbol in the "Evidence" column no longer greps.
2. Add a second check: every vendor named in `backend/phiuto/config.py` settings (TYPESAFE, TREG, PIXELRAG, BRAVE, MARGINALIA, REDDIT, CALENDLY, OPENAI) has a row in SUBPROCESSORS.md or is listed as "local only".
3. Give each overview sentence a status tag: `verified-in-code`, `doc-only`, or `not-built`. The 2026-10-05 `§8` stays the single list of "not true yet".
4. Fix the existing drift once (data-06 a-c) before the first outside visitor.
5. Add the check to `/checks`; wiring into CI needs founder approval (hard stop, same blast radius as SEC-C6-06 item 5).
**Done when.** Rename a test function referenced in EVIDENCE.md and the check goes red; add `TYPESAFE_API_KEY` handling without a SUBPROCESSORS row and it goes red; both seen red.
**Depends on.** none.  **Trade-offs.**
- It proves a symbol exists, not that the test is meaningful (that is SEC-C6-06's mutation rule).
- Parsing markdown tables is brittle; keep EVIDENCE.md's table format frozen.
**Evidence.** data-06 (code, read-and-traced), ops-02, claims-vs-reality rows (code). Lesson 3 of the BRIEF (mirrored claims).

---

### SEC-C6-08 - Trust pack in the right order, before any certification
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B-closed-beta | P1 | M | high | mixed | founder (what to publish, where); counsel for DPIA/ROPA/notice |
**Why.** A Nordic B2B buyer's first questions are, in my ranking (reasoning, no sourced survey): where does our data go and who are your subprocessors; does your AI vendor train on it and where is it stored; do you have a DPA and where are the servers; how do I report a vulnerability and who answers; what happens in a breach; do you have SOC 2 / ISO 27001. The first five are answerable with documents Phiuto already drafted but has not reviewed or published; certification comes last and is expensive.
**Do.**
1. Publish, in this order: SUBPROCESSORS.md (with TypeSafe added only once its DPA is read and signed, or a statement that it is off in production), SECURITY-OVERVIEW.md (with the section 8 "not true yet" list kept), EVIDENCE.md, security.txt (SEC-C6-05), a plain DPA/processor-terms draft reviewed by counsel, the DPIA/ROPA summaries after counsel read them. Where it lives is a founder decision: a new public page violates the two-page rule (ADR-0002); a link to a repository-hosted document or the existing `/privacy` page does not.
2. Fill one buyer-facing "Security at a glance" block of eight true sentences, each ending in a pointer to its EVIDENCE row; delete any sentence that points to "doc-only".
3. Prepare a questionnaire answer bank (SIG-lite style) where every answer cites a file; answers for unbuilt controls say "planned" with no date.
4. Do the free self-assessment [CSA STAR Level 1](https://cloudsecurityalliance.org/star) (verified: Level 1 self-assessment is free) only when a buyer asks; optional paid third-party add-ons exist but are not needed.
5. Do not claim SOC 2, ISO 27001, "GDPR compliant" or an SLA percentage. SLO.DRAFT's own rule: no uptime figure until a restore has been rehearsed.
**Done when.** A stranger can answer the six buyer questions from the published links alone, and each sentence in the glance block resolves to a passing EVIDENCE row (SEC-C6-07 check green).
**Depends on.** SEC-C6-05, SEC-C6-07, vendor DPA review (other cluster).  **Trade-offs.**
- Publishing sec. 8 shows weaknesses; it is also the cheapest credibility a small vendor can buy, and withholding it creates a checkable lie later.
- Publishing before counsel review risks a wrong statement; publish only what is traced to code and tag the rest "draft".
**Evidence.** data-06, SUBPROCESSORS gap (vendor-diligence: subprocessor-register-gap, typesafe-dpa-zdr, doc/code). CSA STAR (web, verified).

---

### SEC-C6-09 - Watched first live run as a measured drill
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| A-first-live-run | P0 | S | high | founder + agent | real key, prepaid credit with auto-recharge off (founder action) |
**Why.** Nothing has run live. Every figure in SLO.DRAFT, the egress review and the cost model is an estimate; the first run is the cheapest time to learn Chromium memory, per-run cost, latency and whether the alerts of SEC-C6-03 fire. The reference compose file sets `PHIUTO_MODE=hosted` and the public-mode attestations never run on it (egress-05/ssrf-04 partial), so the first run must say which stack it exercised.
**Do.**
1. Checklist before: dedicated OpenAI project, prepaid credit with a small amount, auto-recharge OFF, daily ceiling set low, Jev/treg/PixelRAG variables absent (verify in the boot log), runbook open.
2. One scout, founder watching, with the boot log, health endpoint and the OpenAI usage page side by side.
3. Record: real euro cost per scout versus the meter, peak memory, wall-clock, refusal reasons, anything the logs hold that should not be there (paths, ids).
4. Run lever (a) of SEC-C6-01 mid-run and record what happens to the run and to its spend.
5. Write the numbers into SLO.DRAFT sec. 3.5 and the Evidence note; remove "estimate" labels only where measured.
**Done when.** A filled one-page run report exists with real numbers, the reconciliation (SEC-C6-03 item 3) agrees within the chosen margin, and the kill-switch drill result is recorded.
**Depends on.** SEC-C6-01, SEC-C6-03; stack decision for which deployment is used.  **Trade-offs.**
- Spends real money (small; set by the prepaid amount); uses a real key before all gates are closed, so keep it to one scout and the founder's own company URL.
**Evidence.** SLO.DRAFT 3.5 (doc), ops-09, ssrf-04, claims-vs-reality compose row (code).

---

### SEC-C6-10 - Independent assurance sequence: pen test after the known rows, certification on demand
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| C-public-launch | P2 | L | high | founder + external tester | money (estimate EUR 5-12k plus 30-50% retest, vendor-blog); scope decision |
**Why.** A pen test finds what the register already lists if run too early, and the money is wasted. The known-open families (per-IP buckets, SSE caps, erasure reach, Chromium advisory intake, bundle destination check) should be closed first; a test of an unfixed list buys a copy of it.
**Do.**
1. Entry criteria: all P0/P1 from the other clusters closed, SEC-C6-06 green, one watched live run done, the staged hard-stop bundle applied.
2. Scope the test to what an outsider can reach: the public API start/stream/delete routes, the scout's URL-fetching path (SSRF through the pinning proxy and Chromium), prompt-injection to person-name leak (roles-only), share-link guessing, abuse/denial-of-wallet. Exclude the dormant accounts mode explicitly.
3. Get two quotes; ask for a retest in the price and a report you may share under NDA. Kolonell (2026) quotes EUR 5-12k with 30-50% retest and Hack23 (2025) quotes ISO 27001 at EUR 25-50k (SWEDAC-accredited bodies EUR 10-17k for 10-25 staff); these are vendor-blog estimates, not quotes.
4. SOC 2 / ISO 27001 only when a signed or near-signed customer requires it; the "USD 28-33k year one" figure belongs to a 30-employee scenario and is not a tiny-team number.
5. A cheaper interim signal: a managed VDP via security.txt (SEC-C6-05) and an offline pass with the egress canary.
**Done when.** A tester's report with the retest closed exists, findings mapped to register ids, and the summary is quotable in the trust pack only with the tester's consent.
**Depends on.** SEC-C6-06, SEC-C6-09 and the egress/abuse clusters.  **Trade-offs.**
- Tests the code as it is on the day; the codebase changes weekly with AI agents, so the report ages quickly. Re-test on any change to egress, browser or fetch path.
- A pen test is not a certification; do not describe it as one.
**Evidence.** [Kolonell pricing](https://kolonell.com/en/blog/web-application-security-audit-pricing-2026) (2026, verified), [Hack23](https://www.hack23.com/iso-27001-certification-costs-sweden.html) (2025, verified), [Drata pricing note](https://www.knowlee.ai/blog/tools/drata-pricing-2026) (2026-04, verified, figure context corrected); register: sc-01/02/03 (code).

---

### SEC-C6-11 - Detect tampering of the agent harness
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B-closed-beta | P2 | M | high | agent-session; founder for hook edits | HARD STOP if it touches `.claude/hooks`-listed paths or tools/guard; per-category approval flag |
**Why.** sc-05 (not skeptic-verified): permission rules allow `python -c` / `node -e`, so an agent that read a hostile page can rewrite hooks or `settings.json` to no-ops and later commits trust a weaker guard (VERIFIED sc-05, imp-04). Web evidence is thin: [GuardFall](https://aviatrix.ai/threat-research-center/guardfall-ai-coding-agents-shell-injection-2026/) (2026-06-30, verified) supports "text-based guards can be bypassed" and "monitor and log agent activity", not the specific design below, which is repo reasoning.
**Do.**
1. A read-only check script (outside tools/guard, under tools/checks/) that hashes `.claude/hooks/**`, `hard-stop-paths.json` and the settings files and compares to a tracked manifest, run at session start and in `/checks`; mismatch prints a loud warning.
2. Removal of the user-level `python -c` and `node -e` prefix rules is a founder-side change (user settings), not a repo change.
3. Optional: GitHub `CODEOWNERS` for the hard-stop paths plus a ruleset requiring review (needs the paid plan per imp-01 sc-supply-chain; confirm against `hard-stop-paths.json`).
**Done when.** Edit a hook by `python -c`, start a session: the warning fires. Seen red.
**Depends on.** supply-chain cluster (overlap).  **Trade-offs.**
- A hash check on the same machine can be edited by the same attacker; it catches accident and unsophisticated tampering only, and CI/remote comparison is the stronger half (needs founder approval).
**Evidence.** sc-05, imp-04, imp-04b (supply-chain, code; skeptic "not verified"). GuardFall (web, partly relevant).

---

### SEC-C6-12 - Continuous: programme cadence and drift review
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| D-continuous | P3 | S | medium | founder | none |
**Why.** Controls decay silently: the Actions schedule disables after 60 days without repository activity (audit.yml header says so), security.txt expires, DPAs and vendor terms change, and the audit register already moved in six days.
**Do.**
1. A one-page programme note in `docs/security/README.md`: owner, quarterly review date, the list of things that expire (security.txt `Expires`, DNS records, OpenAI key, DPA review dates, TLS cert 2026-12-06 auto-renews but check).
2. A new-integration gate: no vendor key may be set in public mode until its row exists in SUBPROCESSORS.md, a boot refusal exists (pub-01 pattern), and EVIDENCE has a row. Reuse the SEC-C6-07 check.
3. After any incident or near miss, add one failing test first (the repo rule in BREACH-RUNBOOK sec. 6), then update the runbook.
**Done when.** The quarterly review has a dated entry in the README and the list of expiries is empty of overdue items.
**Depends on.** SEC-C6-07.  **Trade-offs.**
- Opinion, not sourced: NIST SP 800-61r3 frames IR as part of CSF 2.0 risk management; the "Govern" cadence idea is general knowledge, not on the fetched page.
**Evidence.** audit.yml header (code), data-06; [NIST SP 800-61r3](https://csrc.nist.gov/pubs/sp/800/61/r3/final) (2025-04, verified).

---

## Not recommended
- **Sentry or another hosted error tracker on the backend.** Only server-side scrubbing was verified; SDK-side scrubbing and EU region were not. It would put request context in a new sub-processor against the "no access log, errors log type and frames" claim (EVIDENCE.md). Revisit only after a scrubbing test.
- **Vercel Alerts / Observability Plus now.** Paid, and the design is unapproved ([Vercel docs](https://vercel.com/docs/alerts), 2026-09-09). Use the free external probe first.
- **A paid bug-bounty programme or an Intigriti VDP now.** You cannot yet triage or fix at bounty speed; a security.txt and a mailbox are enough at this stage.
- **SOC 2 or ISO 27001 before a customer requires it.** Order-of-magnitude EUR 10-50k plus staff time; a trust pack and a pen test answer most Nordic questionnaires first.
- **Hypothesis / mutmut / any new test dependency.** Python dependencies only via the freeze; a manual mutation rule gets most of the value.
- **A SIEM or log pipeline.** No access log exists by design (privacy claim); a pipeline would contradict it. Targeted counters and a probe are the right scale.
- **Publishing an uptime percentage or an SLA.** SLO.DRAFT forbids it until a restore has been rehearsed and numbers measured.
- **Quoting the OpenAI "50/80% alert" thresholds.** The audit removed that claim as unconfirmed.
- **Citing CERT-SE as a vulnerability-reporting channel.** Verified only as an incident contact.

## Open questions for the founder
1. **Monitoring vendor**: accept a free external prober as a (data-free) sub-processor, or self-host a cron on a second host? (SEC-C6-03)
2. **Where do trust documents live** without breaking the two-page rule: a link to the repository documents, a section of `/privacy`, or a third page? (ADR-0002; SEC-C6-08)
3. **Deputy**: who gets revoke-only rights, and are they reachable at 3am? (ops-06)
4. **Counsel budget**: DPIA, ROPA, notice, breach runbook sec. 3 and any safe-harbour sentence need a professional; unreviewed status is the largest honesty risk in the pack.
5. **Hard-stop approvals** (propose, blast radius, wait): backend job and advisories in `ci.yml` (every CI run), manifest refresh and `apply.sh` (guard tooling: the staged bundle's BASE hashes drifted after commit 7c83bd0), secret-pattern additions (sc-04). `.github/CODEOWNERS` and the ruleset need the paid GitHub plan.
6. **Mail provider** for the role mailboxes (a cost and another processor).
7. **Evidence I could not find**: no verified source on what Nordic buyers actually ask (the `buyer-expectations` note failed); no verified OpenAI alert percentages; no pricing quote from any pen-test vendor; Canarytoken alert contents (attacker IP) unchecked; TypeSafe terms unread.

## Overlaps with other clusters
- Runtime pause and OpenAI hard cap overlap the abuse/wallet cluster (SEC-C6-02, -03 item 2).
- pub-01 boot refusal, SUBPROCESSORS rows and DPAs belong to the data/vendor clusters; this section only supplies their acceptance test and claim gate.
- Backups and restore rehearsal (ops-09, data imp-04) belong to the data/ops cluster; SEC-C6-09/-10 depend on them for any RPO/RTO claim.
- Harness hardening and the CI gate (sc-01, sc-05) belong to the supply-chain cluster.


---

# C7 - Security gates for roadmap features (watchers, webhooks, CRM write-back, people-data provider, accounts)

Status 2026-10-05. Plan only; nothing implemented. Nothing has run live, vendor terms are partly unread, all costs are estimates.
Labels: "code" = read in the repo by the baseline reviewers and attacked by skeptics; "doc" = claimed in a roadmap doc only; "web" = verified source.

## Shape of the risk

The roadmap (docs/NEXT-GEN-ROADMAP-CONTINUOUS-SCOUT-AND-CRM-INTEGRATION.md, SALES-WORKFLOW-AND-EXPORT-INTEGRATION-PLAN.md, ROADMAP-2026-AUTONOMOUS-LEAD-INTELLIGENCE.md, the 2026-10-04 spec) adds four new classes of risk. Today none is live: the webhook/CRM/watchlist code exists only as a client-side demo (frontend/src/app/internal/lead-engine-demo/webhookDispatcher.ts, webhookSigner.ts, crmAdapters.ts, watchlistStore.ts), the engine has no watcher, webhook or CRM module (checked: `ls backend/phiuto` shows none), and treg is local-mode only. The roadmap's own design is insecure in three places that can be fixed in the documents now, before anyone builds on them: it signs webhooks in the browser with `crypto.subtle` (the secret then lives in a page), it keeps the watchlist in `localStorage` with a "backend SQLite" later, and it fires webhooks "automatically" from a score threshold with no spend or destination controls.

Decision order for the founder: (1) are accounts ever in scope for production (default stays: no), (2) CRM write-back: do not store third-party tokens (recommended) or fund a vault, (3) people-data provider: counsel first, (4) what happens to the public /demos and /internal demo.

---

### SEC-C7-01 - One vendor registry and a public-mode boot gate for every optional third party (Jev first)
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| A-first-live-run | P0 | M | high | agent-session | None (backend/phiuto and backend/tests only, not hard-stop); DPA decision for TypeSafe is the founder's |
**Why.** `PHIUTO_USE_JEV` defaults on and `TYPESAFE_API_KEY` is not refused in public mode, so one copied env file sends visitors' page excerpts, snippets, company names and criteria text to a processor whose DPA is unsigned and absent from SUBPROCESSORS.md (pub-01, int-01, code, skeptic: narrowed, medium; hosting.py:350 refuses only PIXELRAG_URL). This is the "guard one layer too high" pattern again: every new vendor is a new unguarded recipient. Every roadmap feature below adds more vendors (CRMs, webhook targets), so the fix should be a choke point, not another one-off refusal.
**Do.**
1. Add a vendor table in backend/phiuto (new module, e.g. vendors.py): name, env names, fixed host, allowed modes, SUBPROCESSORS.md entry required. Seed with OpenAI, TypeSafe, treg, PixelRAG, Reddit, Brave/Marginalia, SearXNG, Calendly.
2. In hosting._internet_facing_problems refuse boot in hosted/public when a vendor not allowed in that mode has any env var set, unless `PHIUTO_ALLOW_<NAME>=1` is set after a recorded decision (pub-01 fix, imp-02). In tenancy.run_settings force `use_jev=False` for public the way it forces `people=False` (tenancy.py:260-272). Log the list of enabled recipients once at start.
3. Test that fails when config.py reads a new `*_KEY/_TOKEN/_SECRET/_URL` env var that is not in the table (imp-01).
4. Table-driven production-path test: load_hosting + run_settings + Engine for each variable, public mode (imp-05). Mutation-check: delete a refusal, see it red.
5. Build JevClient on ApiClient (fixed host, https only, no redirects, trust_env False, 4 MB cap, total deadline), catch RecursionError in ApiClient._json (int-02/03), bound vendor numbers with pydantic `ge/le/allow_inf_nan=False` (int-04).
6. Extend redact.scrub with the exact configured secret literals plus Basic, X-Treg-Token, client_secret, access_token forms (api-09, reproduced open; imp-02).
**Done when.** `cd backend && uv run pytest -k vendor_gate` is green, and deleting the TYPESAFE refusal turns it red; `PHIUTO_MODE=public TYPESAFE_API_KEY=x uv run python -m phiuto.hosting` (or the existing boot entry) refuses with the vendor named.
**Depends on.** None.  **Trade-offs.**
- A table is one more file to keep current; the config-scan test is what keeps it honest.
- Moving Jev onto ApiClient is a real refactor (M, not S); the boot refusal alone is S and unblocks gate A.
**Evidence.** pub-01, int-01 (VERIFIED new-integrations), api-09, int-02, int-03, int-04, imp-01/02/05; [TypeSafe legal page](https://docs.typesafe.ai/legal) (undated; DPA exists, terms unread, no SOC 2/ISO found, absence of evidence only).

### SEC-C7-02 - Amend the roadmap documents now: no secrets in the browser, server-side dispatch, definition-of-done per feature
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B-closed-beta | P1 | S | high | agent-session | Founder approval of the amendments (docs only, no hard-stop path) |
**Why.** The roadmap is the spec future agents will build from. It specifies browser-side HMAC with `crypto.subtle` (webhookSigner.ts) and a webhook secret entered into a page (LeadsPanel.tsx:555 requires `secretKey`), `localStorage` watchlist and history (watchlistStore.ts:42, webhookDispatcher.ts:40), and automatic webhook firing when the confluence score crosses 0.75 (doc, lines ~120-135). A secret held in a page is readable by any same-origin script, and the CSP allows `script-src 'unsafe-inline'` (fe-04, code; same weakness already accepted for the delete token). Doc claim only for the intent; the demo code is code.
**Do.**
1. Add a "Security gates" section to NEXT-GEN-ROADMAP-...md that states: signing and delivery happen only on the server; browser code never holds a webhook secret, CRM token or provider key; the demo signer is labelled demo-only with a throwaway secret.
2. Replace "automatically triggers the Webhook Dispatcher" with: fires only for an opted-in watch, within that watch's budget, with a per-destination rate limit and a human-visible delivery log.
3. Replace the SQLite-WAL-plus-localStorage watchlist wording with: server store owned by an account, same erasure and retention paths as scouts (see SEC-C7-04).
4. Add a one-page definition-of-done template (this file's checklists) that each feature PR must link: gate, tests on the production path, SUBPROCESSORS.md and privacy-notice entry, kill switch.
5. Add a cheap tripwire test (frontend or backend, no dependency) that fails if `frontend/src` outside `internal/` and `demos/` uses `crypto.subtle.sign` or stores a key named `secret`/`token` in storage.
**Done when.** `grep -n -E "crypto.subtle|localStorage" docs/NEXT-GEN-ROADMAP-CONTINUOUS-SCOUT-AND-CRM-INTEGRATION.md` shows each hit only in a "demo only" context; the tripwire fails when a fixture violates it.
**Depends on.** SEC-C7-03 for the demo decision.  **Trade-offs.**
- Documents drift; the tripwire test is the part that does not.
- Slows the roadmap by a day; costs less than rebuilding a browser-held-secret feature later.
**Evidence.** fe-04 (VERIFIED frontend); lead-engine-demo source (code); [Standard Webhooks spec](https://github.com/standard-webhooks/standard-webhooks/blob/main/spec/standard-webhooks.md) (undated; SSRF protection and constant-time compare); roadmap doc (doc only).

### SEC-C7-03 - Decide the fate of the webhook/CRM demo in the production bundle
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| B-closed-beta | P1 | S | medium | founder | Founder decision (two-page rule, ADR-0002); frontend/src and next.config.ts are not hard-stop |
**Why.** The "unlisted internal" demo is now in `routes`, sitemap, nav and /product links, and ships twice (fe-01, code, medium). A visitor can type a URL and secret into it. Today CSP `connect-src 'self' <engine origin>` neuters it (next.config.ts:48), but a later connect-src relaxation (Calendly, analytics) silently turns it into an arbitrary POST tool, and its fictional leads sit beside the real scout (claims honesty).
**Do.**
1. Founder picks: (a) remove from routes/sitemap/nav and keep at one URL, or (b) accept as public, drop "unlisted" wording and the duplicate /internal route, or (c) do not ship the webhook/CRM panel to production until the feature is real (recommended by the reviewer).
2. Whatever the pick: exclude noindex routes from sitemap.ts and add `X-Robots-Tag: noindex` for /demos/:path* and /internal/:path* in next.config.ts.
3. If kept, make the dispatcher fixed to a mock sink (no user URL field) and label every row "sample data".
4. Add a CSP regression check: a build-time assertion that connect-src has no host beyond self and the engine origin.
**Done when.** `curl -sI https://<site>/internal/lead-engine-demo | grep -i x-robots-tag` shows noindex; sitemap.xml lists no /demos or /internal path; the demo has no input that accepts a user URL.
**Depends on.** Founder decision.  **Trade-offs.**
- Removing the panel loses a sales demo asset; a recorded screen capture replaces it with no attack surface.
**Evidence.** fe-01, fe-04; [Vercel April 2026 incident bulletin](https://vercel.com/kb/bulletin/vercel-april-2026-security-incident) (2026-04; context for why browser/env-held secrets are the first thing taken, verified partly).

### SEC-C7-04 - Gate for continuous signal watchers (spend without a visitor)
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| D-continuous | P3 | L | high | mixed | Founder decision (first: who owns a watch; accounts or not); counsel for retention basis |
**Why.** A watcher is the first feature where Phiuto spends money and fetches third-party sites with no visitor present. Every current abuse control (per-IP buckets, run slots, reserve-before-start, daily euro ceiling) assumes a visitor starts a run. The roadmap has no owner, no budget, no kill switch and no erasure path for `watchlist_accounts`/`signal_ledger` (doc only). The spend ceiling and reservation exist and are real (code, tenancy.py:977, control.py:959) but would need a scheduler principal.
**Do.** Before shipping, all of:
1. Decision recorded: a watch has an owner (account) and cannot exist in public mode (no accounts in production is a standing founder decision; watchers therefore wait for SEC-C7-08).
2. Scheduler is a separate, boot-gated component: refuses to start without a daily euro ceiling and a per-watch monthly cap; reserves spend before each evaluation using the same meter as scouts; cadence floor (weekly) and a hard cap on watches per owner and in total.
3. Fetches go through the existing pinned egress path (egress.py + resolve.py), never a new client (lesson 1). Respect robots.txt via the existing code; per-domain rate limit that is cross-owner so ten owners watching one site do not ten-fold the load.
4. Hash-diff before any LLM call (doc design, keep) and cap LLM calls per watch per day.
5. Kill switch: one env or control-file flag stops the scheduler without a deploy; documented in docs/INCIDENT-RESPONSE.md.
6. Retention and erasure: signal rows expire (default 30 days like scouts) and are covered by the erasure path and by the backup story (register family "erasure not reaching every store" is still open).
7. Output stays roles-only; an alert never names a person.
**Done when.** Production-path tests: (a) scheduler refuses boot with no ceiling; (b) with the ceiling reached no evaluation runs and none is billed; (c) the kill flag stops a running scheduler within one tick; (d) deleting an owner deletes watch and ledger rows (counted by SQL); (e) a recorded-egress test shows every watch fetch used the pinning proxy. Mutation-check each.
**Depends on.** SEC-C7-01, SEC-C7-08; abuse-wallet cluster (meter-failed-and-tool-spend).  **Trade-offs.**
- Real cost: a scheduler is a new always-on process, which conflicts with the Vercel-Functions design (needs cron/queue; unverified spikes).
- Weekly floor reduces "real-time" appeal.
**Evidence.** Roadmap doc sections on WatchlistStore (doc only); code: tenancy.py:977, control.py:959 (VERIFIED public-api); [OpenAI rate limits guide](https://developers.openai.com/api/docs/guides/rate-limits) (undated; a hard spend limit returns 429, verified): useful as the last-resort cap, auto-recharge OFF.

### SEC-C7-05 - Gate for outbound webhooks (SSRF, signing, secrets)
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| D-continuous | P3 | M | high | agent-session | Not before SEC-C7-08 (needs an owner to receive hooks); no new dependency allowed |
**Why.** Today there is no server-side webhook (code: none in backend/phiuto) and the demo dispatcher is browser-side. The moment a server delivers to a user-supplied URL it is a classic SSRF primitive. The existing ApiClient is built so that "no URL from a page, model or user can reach it" (apiclient.py docstring, verified for registered vendors), so webhook delivery must not use it as-is and must not use a plain httpx call either.
**Do.** Before shipping:
1. A dedicated delivery client (zero dependency, reuse httpx and the pinning proxy/resolver): https only; resolve the name once, refuse non-public addresses with is_public_address, connect to the pinned IP, no redirects, no proxy variables, 5 s connect and 10 s total, 64 KB response read cap and body ignored, per-destination rate limit and circuit breaker.
2. Re-resolve at every delivery (DNS rebinding), not only at registration; refuse userinfo, non-443/8443 ports by default.
3. Sign per Standard Webhooks: `webhook-id`, `webhook-timestamp`, `webhook-signature`, HMAC-SHA256 over `id.timestamp.body`, 5-minute tolerance documented for receivers, space-delimited signatures during rotation. Compare with `hmac.compare_digest` in the published verify snippet.
4. Secret generated server-side, shown to the owner at creation, never returned again. Derive per-webhook signing keys from one master secret with HMAC (HKDF-style extract/expand per RFC 5869 built on stdlib `hmac`, since Python's hmac module has no HKDF) using a distinct `info` per purpose and a version so rotation does not need an encrypted-at-rest column. Master secret in a Vercel Sensitive variable or the reference stack's env file, never in the repo or in the browser.
5. Payload is roles-only and carries source links, never raw page text; the delivery log stores status and timing, not the body.
6. Spend and abuse: a per-owner delivery cap per day and a dead-letter table with expiry.
**Done when.** Tests on the production path: registration of `https://169.254.169.254/`, `https://localhost/`, a name resolving to 10.x, and a redirect to a private address are all refused; a rebinding fixture (first answer public, second private) is refused at delivery; a receiver verifying with the published snippet accepts a good signature and rejects a 6-minute-old timestamp and a flipped body byte; the secret never appears in any log line (scrub test) or API response after creation.
**Depends on.** SEC-C7-01, SEC-C7-08.  **Trade-offs.**
- Derived keys cannot be exported per webhook without the master secret; rotation is by version bump, which is simple but not per-receiver instant.
- Pinning to an IP breaks receivers behind some CDNs that require SNI; send the original host as SNI/Host.
**Evidence.** [Standard Webhooks spec](https://github.com/standard-webhooks/standard-webhooks/blob/main/spec/standard-webhooks.md) (undated, verified: headers, tolerance, rotation, SSRF); [RFC 5869](https://www.rfc-editor.org/rfc/rfc5869.html) (2010-05, verified); [Python hmac docs](https://docs.python.org/3/library/hmac.html) (undated, verified: constant-time compare, no HKDF); code: webhookSigner.ts (browser-side signing), apiclient.py; "shown once" is not a spec claim, it is our design choice.

### SEC-C7-06 - CRM write-back: decide "do not store third-party tokens" before any adapter is built
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| D-continuous | P3 | M | high | founder | Founder decision; if "store tokens" is chosen: money (vault or KMS) and a new dependency review |
**Why.** HubSpot/Salesforce/Attio write-back needs OAuth refresh tokens or API keys per customer. Python's standard library has no AEAD cipher, so encrypting them at rest means a new dependency (freeze procedure) or an external KMS/vault; storing them plain in SQLite means one backup leak hands over every customer's CRM. This is a stdlib limitation known from general knowledge, not a fetched source. The precedent is the Vercel April 2026 incident, where a third party's OAuth grant led to the compromise of an employee account and exposure of plaintext-readable env vars (web, bulletin; "infostealer" detail unconfirmed). crmAdapters.ts today only shapes payloads; there are no tokens in code yet (code).
**Do.**
1. Founder decision, written as an ADR: Option A (recommended): no write-back; offer CSV (exists, formula-guarded, deliver.py:958-1010, code) and the signed webhook (SEC-C7-05); the customer's own automation (Zapier/n8n/their CRM webhook) does the CRM write. Option B: write-back with tokens, which requires a vault/KMS decision, PKCE, scope minimisation, and per-tenant revocation.
2. If B: tokens never reach the browser; authorization-code flow with PKCE and exact redirect URI matching; refresh-token rotation or sender-constraint per RFC 9700; least scopes (write notes/tasks, not read-all contacts); revoke on account deletion; encrypted with a key outside the DB; token values added to the scrub literal set (SEC-C7-01).
3. CRM adapters never send person-level data in public/roles-only mode; map only company fields plus role titles.
4. Add the CRM vendor to the vendor registry and SUBPROCESSORS.md before the first connection.
**Done when.** ADR merged recording A or B. For A: a grep test shows no `refresh_token`/`client_secret` handling in backend/phiuto outside Reddit. For B: a database dump test shows no token in clear text, revoke-on-delete test passes, redirect-URI test refuses a near-match.
**Depends on.** SEC-C7-01, SEC-C7-08.  **Trade-offs.**
- A shifts integration work to the customer and loses "one-click CRM"; it removes the largest new secret class.
- B is the only way to get true two-way sync and costs a vault (order of tens of EUR/month for a managed KMS, an estimate) plus review time.
**Evidence.** [RFC 9700](https://www.rfc-editor.org/rfc/rfc9700.html) (2025-01, verified: PKCE MUST; public-client refresh tokens sender-constrained or rotated); [Vercel April 2026 bulletin](https://vercel.com/kb/bulletin/vercel-april-2026-security-incident) (2026-04, verified partly); crmAdapters.ts (code); roadmap (doc only).

### SEC-C7-07 - Gate for the licensed people-data provider (treg or a successor)
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| D-continuous | P2 | L | critical | counsel | Counsel review (controller design, Art 14, DPA); founder decision on whether named people are ever in scope; money (provider contract) |
**Why.** The seam is correctly off in public mode (code: run_settings forces people=False, visitor=True; sources._make_people and people.find_via_broker re-check, tenancy.py:272, sources.py:92, people.py:452) and treg is local only. The risk is the first hosted client who turns it on. The only evidence on treg is one third-party blog (about 60 providers, prepaid, blog itself notes GDPR exposure); no first-party terms were found. Regulators punish exactly this: CNIL fined Kaspr EUR 240,000 (late Art 14 notice, 5-year retention, generic access replies) and CALOGA EUR 80,000 (supplier checks "clearly insufficient").
**Do.** Before any hosted client can enable it:
1. Founder decision: named people stay out of public mode permanently (already decided); for hosted, the client is controller and Phiuto processor, or Phiuto is a controller; counsel picks.
2. Read and keep first-party terms/DPA of the actual upstream provider(s); until then the provider stays refused at boot in hosted/public (extend SEC-C7-01 table with `allowed modes: local`).
3. Per-person record carries source, lawful-basis note, collection date; Art 14 notice route (within one month) for the person; retention default no longer than the scout's; erasure index (exists, fail-closed, store.py:1160-1195) must reach the new store, backups and the CRM/webhook outputs.
4. Spend bounds before enabling: reject non-finite or negative provider charges and book the estimate; reserve the worst case before the call and book the ceiling on failure (int-04, imp-06).
5. Email only when the row states verified; never send a person's name to the provider (true today; keep as a test).
6. Update DPIA/ROPA drafts; they are still unreviewed by a professional.
**Done when.** Counsel sign-off on file; test that a hosted boot with TREG_TOKEN refuses until the allow flag is set; erasure test removes a person from DB, exports and backup restore; a body-recording test shows only domain, title, country and limit leave the process.
**Depends on.** SEC-C7-01; legal cluster (DPIA/ROPA/E6 notice).  **Trade-offs.**
- Weeks of counsel time; cheaper than a CNIL-scale fine plus lost trust, but real money for a pre-revenue team.
- Strong option: never enable it, keep roles-only. That removes the whole class.
**Evidence.** int-04, pub-01 context, imp-06 (VERIFIED new-integrations); [CNIL Kaspr fine](https://www.cnil.fr/en/data-scraping-kaspr-fined-eu240000) (2024-12-05, verified); [CNIL CALOGA decision](https://www.cnil.fr/en/node/167223) (2025-05-15, verified); [treg notes (third-party blog)](https://notes.nicolasdeville.com/api/treg/) (undated, verified as a blog only); [GDPR Art 14](https://gdpr-text.com/sv/read/article-14) (verified). The legal conclusions are research, not legal advice.

### SEC-C7-08 - Gate for account mode (hosted): keep it dormant, with a written entry checklist
| Gate | Priority | Effort | Impact | Owner | Gated by |
|---|---|---|---|---|---|
| D-continuous | P3 | L | high | mixed | Founder decision (accounts out of production today); pentest before first external tenant |
**Why.** Hosted mode exists in code but is dormant and not deployed; the founder decision is "no accounts or uploads in production". Accounts are the precondition for watchers, webhooks and CRM, so they are the real gate for everything above. The earlier hosted build's lesson applies: browser passes and production-path tests found what unit tests could not (memory: guards one layer too high).
**Do.** Entry checklist, each item a test or a drill:
1. Tenant isolation: every store query is workspace-scoped; a two-tenant test enumerates every route and asserts no cross-read or cross-delete (run through the real app, not injected fakes).
2. Bring-your-own OpenAI key is never stored (existing forced decision); if that changes, it falls under SEC-C7-06 Option B.
3. Sessions: HttpOnly, Secure, SameSite cookies; CSRF defence for state-changing routes; no tokens in URLs; account deletion deletes watches, hooks, tokens and exports.
4. Founder and operator accounts: MFA via authenticator app or passkeys on GitHub, Vercel, OpenAI, domain registrar; review third-party OAuth integrations quarterly (Vercel bulletin guidance). OpenAI project key with expiry and hard spend limit.
5. Hosted boot refusals stay (no daily ceiling, proxy variables, etc.) and gain the vendor registry.
6. The public site gains no login and no form (two-page and no-backend rules); the account UI lives on the engine origin or a separate approved app, a founder decision.
7. External pentest before the first non-founder tenant.
**Done when.** The two-tenant route-enumeration test is green and mutation-checked; a signed-off checklist exists in docs/security/; MFA is on for the four accounts (screenshot or admin export held by the founder).
**Depends on.** SEC-C7-01; hosting decision (Vercel design not approved).  **Trade-offs.**
- Accounts multiply the attack surface and the compliance load (Art 28 DPA with each client); staying roles-only public is the cheapest posture.
**Evidence.** hosting.py docstring lines 1-15 (code); [Vercel April 2026 bulletin](https://vercel.com/kb/bulletin/vercel-april-2026-security-incident) (2026-04, verified partly); [OpenAI production best practices](https://developers.openai.com/api/docs/guides/production-best-practices) (undated, verified: key expiry, hard spend limits; IP allowlisting NOT confirmed there); founder decisions in the brief.

---

## Not recommended
- **Client-side HMAC signing "because it is zero-dependency"** (roadmap Step 2.1): zero dependency is satisfied server-side with Python stdlib; the browser-side version puts the secret in the page. Wrong layer.
- **Encrypting stored tokens with a hand-written cipher or XOR/stream construction from stdlib primitives**: security theatre; use no storage (Option A) or a vetted KMS/AEAD via the freeze procedure.
- **Per-webhook secrets stored encrypted in SQLite as the first design**: needs AEAD, which stdlib lacks; derived keys (SEC-C7-05) avoid it.
- **A generic "allowlist of customer webhook domains" as the SSRF defence**: not workable for self-serve; resolve-pin-refuse-private is the control.
- **Buying a people-data licence to "see how it goes"**: the first controller-design questions are legal; spend after counsel.
- **Treating the OpenAI "IP allowlist" as a control**: not found on the cited page; do not cite it.
- **Reddit approval-only claim as a gate input**: unsupported by any opened source; verify with Reddit before relying on it.
- **Per-feature bespoke boot flags with no registry**: that is the pattern that left Jev ungated.

## Open questions for the founder
1. Are accounts ever in production? Default recommendation: no until a paying client demands watches; then SEC-C7-08 is the gate.
2. CRM write-back: Option A (no stored tokens, CSV plus signed webhook) or Option B (vault, spend, review)? Decide before any adapter work.
3. Demo fate (SEC-C7-03): remove, keep as public sales demo, or hide behind a mock sink? It touches the two-page rule.
4. TypeSafe: sign the DPA and list it as a subprocessor, or turn Jev off in public? Terms are unread; no SOC 2/ISO found (absence of evidence only). Overlaps the vendor-diligence cluster.
5. People-data: is any named-person feature in scope for hosted clients, and is Phiuto controller or processor? Counsel.
6. Which of the roadmap's hosting targets runs watchers (Vercel cron/queue vs the reference stack)? The Vercel design is unapproved with unverified spikes, so SEC-C7-04 effort is uncertain.
7. Overlaps with other clusters: the vendor registry (C7-01) with supply-chain/third-party clusters; retention and erasure for watch data with the privacy cluster; the wallet meter with the abuse cluster; the public-demo route with the web-platform cluster (fe-01).
8. Not found: any first-party treg terms; any evidence on how HubSpot/Salesforce/Attio token terms apply (no vendor sources were opened for CRMs); whether the status of pub-01 changed in commits after 2026-10-04 (verify before acting).


---

