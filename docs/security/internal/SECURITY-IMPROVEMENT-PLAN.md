# Phiuto — product security improvement plan (living document)

> **INTERNAL. Lists unfixed weaknesses. Never publish, mirror, attach to a questionnaire or share with a contractor** (same rule as `AUDIT-2026-09-28.md` next to it).
>
> **Status:** DRAFT v0.3 · 2026-10-06 · founder answered D1–D13 (section 12), a 3-lens red-team pass is merged (section 13), and the agent-doable items were implemented and tested (section 14); nothing is committed, and the founder-only and hard-stop items are still open. **Where sections 3 and 4 conflict with sections 12–14, the later sections win** until the next full rewrite.
> **Detail lives next door:** `SECURITY-IMPROVEMENT-WORKPACKAGES.md` (75 drafted work packages, steps and acceptance tests, by cluster C1–C7). This file is the decision layer: read this one first.

## 0. How to iterate on this document

- Reply in chat, or write `> founder: …` under any item. The next pass edits this file in place and appends to the changelog (section 11).
- Every item has a stable id (`SEC-C#-NN`, plus `D#` for decisions). Ids never get reused. Status values: `proposed` → `accepted` / `rejected` / `deferred` → `in progress` → `done (evidence)`.
- Section 4 (decisions) is where your answers change the plan most. Section 9 lists what I assumed and you should correct.
- "Evidence" labels used throughout: **code** = traced in the repo on 2026-10-05; **doc** = claimed only in a repo document; **web** = a source opened and fact-checked on 2026-10-05; **opinion** = judgement, no source.

## 1. The short version

**Where we are.** The 2026-09-29 programme did real work and it holds up better than its own register says. Re-reading the code on HEAD: spend is reserved before a scout starts and survives a crash, retries and timeouts are metered, per-address buckets, SSE and connection caps, body clocks, 128-bit tokens, exact-origin CORS and no cookies are all on the production path (code). The egress pinning proxy held against every address spelling the reviewer tried. The backend suite is green at HEAD: 13,512 passed, 2 failed (`test_ats` junk-items cap, `test_extras_seam` visitor case — both look like peer sessions' in-flight work), 15 xfailed.

**What is wrong.** Three kinds of problem, in this order:

1. **The approved fixes never landed.** The 2026-09-29 hard-stop bundle (Python advisory feed, backend tests in CI, guard hardening) cannot apply: `apply.sh` refuses because commit `90742d8` changed `allowlist.txt` and `SHA256SUMS` (code, reproduced). CI is also detection-only: every push to `main` deploys to production, whatever CI says.
2. **Surface added after the audit is unreviewed.** Jev/TypeSafe, the treg people-data seam, PixelRAG, adaptive discovery, free-text brief and personas on the public start route, the demo routes. Biggest single gap: **Jev switches itself on in public mode the moment `TYPESAFE_API_KEY` exists** — no boot gate, no pinned host, no DPA, no sub-processor record, and it bypasses the untrusted-text fence (code, skeptic: medium).
3. **The "last mile" to a real run is missing.** No deployable public-mode stack (compose hard-codes `PHIUTO_MODE: hosted`), no runtime kill switch, no monitoring or on-call, no OpenAI project hard cap yet, `phiuto.com` cannot receive or authenticate mail (no MX/SPF/DMARC/CAA/DNSSEC, `security.txt` is 404), and the Vercel design is silent on its own spend and abuse controls.

**Top 10, by 3-lens panel consensus** (details in section 3):

| # | Do this | Id(s) | Owner |
|---|---|---|---|
| 1 | Dedicated OpenAI project with a provider-side hard cap and prepaid credit, auto-recharge off | C1-01 | you, 1 hour |
| 2 | Phishing-resistant MFA, Sensitive env vars, a revoke-only deputy, before any real key exists | C5-03, C4-07 | you, 1 afternoon |
| 3 | Make the Chromium renderer sandbox a proven boot condition | C2-02 | you decide, agent builds |
| 4 | Runtime pause switch + provider-failure breaker | C1-02 | agent session |
| 5 | Kill the quadratic regex that freezes the server from one hostile `<img alt>` (reproduced: 7.6 s at 40k chars) | C2-01 | agent session, ~1 day |
| 6 | A deployable public-mode stack with a smoke test on the production path | C1-04 | agent session |
| 7 | One vendor registry + boot refusal: no optional third party reaches public mode by accident (Jev first) | C7-01 | agent session, ~1 day |
| 8 | Minimum detection loop (four signals that reach a human) and a drilled 3 a.m. runbook | C6-03, C6-01 | mixed |
| 9 | Egress canary on the real path | C2-03 | agent session |
| 10 | Re-stage and apply the approved guard/CI bundle | C5-01 | agent re-stages, you apply |

**This week, founder only, no code** (each ≤ 1 day): OpenAI project + cap + residency/ZDR choice (C1-01, C3-04) · MFA/passkeys on GitHub, Vercel, OpenAI, Cloudflare, mail (C5-03) · DNS: SPF `-all` and DMARC `p=reject` now (the domain sends no mail), CAA, DNSSEC (C4-06) · Vercel: Sensitive vars, spend ceiling, fork rules (C4-07) · remove user-level `Bash(python -c:*)` / `Bash(node -e:*)` allow rules (C5-05) · decide D1, D3, D4 below.

## 2. Baseline, what is strong and what is unknown

| Fact | Evidence |
|---|---|
| Public mode request layer is on the production path: reservation-before-start in SQLite, worst-case metering incl. timeouts/5xx/cancel, SDK retries redone under the meter, per-/64 buckets, 100-stream gauge, 200-request global cap, 3 s idle / 8 s body clock, exact CORS origin, no cookies, `/docs` `/openapi.json` `/` `/ui` absent | code |
| SSRF core: resolve once, pin the vetted IP through a per-run proxy, every hop re-checked; held against NAT64, 6to4, literals, trailing dot, IDNA | code |
| 22 of the register's public-API rows are now fixed; across eight domains the reviewers made ~160 overlapping row assessments: roughly 53 fixed, 43 partial, 30 open, 24 cannot-tell, 7 dormant. Treat as indicative, not final | code (reviewers) |
| Python advisory checker (staged), run read-only: 44 packages, 0 unacknowledged advisories, 2 acknowledged dev-only `pytest` ones | code |
| Next 15.5.25 is two patch releases behind 15.5.27 (30 Sep 2026). The React2Shell RCE (CVE-2025-55182 / Next CVE-2025-66478) is fixed in Next ≥ 15.5.7, so 15.5.25 already includes it. `react`/`react-dom` 19.1.1 are **not** the vulnerable packages. September 2026 advisories are mostly self-hosted, Pages Router or image-optimizer issues: low exposure, not proven zero | web |
| Production site is deployed (Cloudflare DNS, Vercel). `/scout`, `/demos`, `/internal/lead-engine-demo` return 200; `robots.txt` is `Allow: /`; no `X-Robots-Tag` anywhere; `security.txt` 404; no MX/SPF/DMARC/CAA/DS | code (live probe, 2026-10-05) |
| Repo is private on the GitHub Free plan: no rulesets, no required checks. The internal audit register is tracked and on `origin/main` | code |

**Unknown or stale:** nothing has run live (every cost, latency and abuse number is an estimate); the register is 6 days and many commits old; the 2 failing tests are unexplained.

## 3. Roadmap by gate

Gates, not weeks. **A** = before the first watched live run with a real key. **B** = before invite-only outside visitors. **C** = before anonymous public launch. **D** = continuous, or when a roadmap feature ships. The 75 drafted packages overlap heavily; the panel merged them into the lines below (ids point at the detail file).

### Gate A — first watched live run

| Id (canonical + merged) | What | Why, in one line | Effort | Gated by |
|---|---|---|---|---|
| **A0** new | Re-verify the register's open families on HEAD and write one go/no-go checklist for gate A | register is stale; P0 items are scattered across seven clusters | S | none |
| **C1-01** + C5-03, C4-07, C3-04 | Founder account and money package: OpenAI dedicated project, hard monthly limit, prepaid credit with auto-recharge off, key expiry, EU residency / ZDR decision *before* creating the project, DPA; passkey MFA everywhere; Sensitive env vars; deputy with revoke-only rights; rotate-on-exposure rule | the only hard cap is provider-side and not yet set; one human holds every lever (Vercel April 2026 incident shows the realistic path) | S–M | money (tens of EUR), founder |
| **C7-01** + C1-05, C2-04, C3-01, C5-04 | One vendor registry and a boot refusal for Jev, treg, PixelRAG in public mode; pin `TYPESAFE_BASE_URL`, `trust_env=False`, response cap; route Jev text through the untrusted fence and the personnummer mask; per-run Jev request cap | five clusters found the same hole (int-01/pub-01/data-01: medium after skeptic) | S–M | D3 (counsel for the DPA) |
| **C2-01** | Bound `_logo`/`_LOGO_SUFFIX` in `htmltext.py` before any regex; add a regex-timing test class | quadratic regex freezes the shared event loop (egress-01, **confirmed high, reproduced**) | S | none |
| **C2-02** | Prove the renderer sandbox: real-Chromium test through `Scraper` that reads argv, boot self-check, no `--no-sandbox` | sandbox is off by default (`scraping.py:358-364`); five Chrome zero-days exploited in 2026 per one vendor source; `sandbox-probe.py` proves the host, not the Scraper | M | D2 |
| **C1-04** + C4-10, C2-03 | A real public-mode stack (compose profile or `PHIUTO_MODE: ${PHIUTO_MODE:?}`), `public.env.example`, keyless public leg in `smoke.py`, egress canary dialling metadata, RFC1918 and a bridge gateway | the gates only run in public mode, and the only stack boots hosted (ops-01, egress-05/07) | M | D1; `backend/deploy` is not a hard-stop path |
| **C1-02** + C6-02 | Runtime pause switch (control-plane flag read by `_gate`) and provider breaker (`provider_down` after N fatal endings) | stopping spend today means env edit + restart, which kills live scouts (pub-03) | M | none |
| **C6-01** + C1-03, C6-03 | One-page operations runbook with three drilled levers (lower ceiling and restart, revoke key, stop container), plus four alert signals (spend per hour, 429 rate, egress refusals, process health) reaching a named human; canary tokens | neither runbook tells a founder how to stop spending at 3 am (ops-05); no detection exists | S–M | D9 (prober/mailbox) |
| **C5-01** | Agent re-stages `docs/security/staged-hardstop/` (refresh two BASE hashes, `mktemp` + `trap` in `apply.sh`, drop stale allowlist lines), you approve once and run `apply.sh` | approved fixes are stuck; the two register rows labelled STAGED that it never covered must be relabelled or staged (sc-02) | S | HARD STOP: `tools/guard/**`, `.github/**` |
| **C5-05** + C5-09, C6-11 | Harden the agent environment: replace broad `python -c`/`node -e` allow rules with exact commands, extend `safety-guard.sh` to refuse shell writes to hard-stop files, prune plugin marketplaces, tamper-evidence for hooks, one-use approval flags | the hard-stop hook sees only Write/Edit; Bash can write any hard-stop file (sc-05, **high**) | S–M | user-level settings are yours; hook edits are `warn`-mode paths |
| **C1-06** + C6-09 | Offline meter reconciliation with a small real spend, then the watched first live run as a measured drill (cost per scout, latency, Chromium memory, refusal reasons); fill `SLO.DRAFT.md` §3.5 | nothing has run live; the ceiling is an estimate | M | money; D4 |

### Gate B — invite-only beta

| Id | What | Why | Effort | Gated by |
|---|---|---|---|---|
| **C1-07** + C1-08, C4-09 | Edge layer: trust the right client-IP header on Vercel (`x-forwarded-for` is overwritten by Vercel), WAF rate-limit rules, platform spend cap (it only *pauses* production, with delay; it is an alarm, not a control), monitor slot monopoly, honest queue | three addresses can hold all three run slots; bucket keys are /64 (auth-02 open) | M | D1, plan tier |
| **C2-08** + C3-05, C2-09 | One choke point for untrusted text enforced by an inventory test; one outbound-text filter before every processor; close name-net gaps (`name-01` reproduced: `Svensson, Anna`, `Anna S.`, `A. Svensson, CFO`, lowercase pass); contact net (`a n n a @ …`, URL userinfo); moderation covers company names, quotes, summaries and decides fail-open vs closed | roles-only is the legal posture; gaps are reproduced | M | D11 |
| **C2-06** + C2-07 | Block non-GET from the page's route guard, cap requests per destination per render; move the DOM guard out of the page's world; cap renderer memory; cross-run per-domain limiter and a crawler UA with a contact URL | a rendered page is a blind POST relay through Phiuto's IP (egress-03); the DOM guard runs inside the hostile page and fails open (egress-02) | M | none |
| **C2-05** + C5-07, C5-06, C4-02 | Chromium/Debian/image freshness: weekly check of Playwright's Chromium revision vs stable, scheduled image rebuild; emergency security-patch lane under the freeze; bump Next to 15.5.27 (after the 14-day cooldown, about 2026-10-14) | digest-pinned images never receive security rebuilds; freeze must not block security fixes | M | HARD STOP: `audit.yml`, `dependabot.yml`, `frontend/package*.json`; D5 |
| **C5-02** + C5-08 | Make CI a gate: Vercel Deployment Checks and/or GitHub Team ruleset (≈ 4 USD/user/month, unverified); CODEOWNERS on guard paths; add unquoted `KEY=value` secret patterns (`TYPESAFE_API_KEY=…` is not flagged today); make `guard.sh history` finish (it ran 280 s+ and was killed) | detection-only CI means the guard never prevents anything (sc-01 narrowed to medium while only a static site ships; rises to high once the API deploys from `main`) | S | money; HARD STOP for guard edits; D6 |
| **C3-02** + C3-06, C3-07, C3-08 | One recipient register that code and docs must agree on (invariant test over every external host constant); retention proven, not promised (backups pruned and off-volume, log age limit, restore drill); erasure reach as a test over every store; stop writing the raw SCB zip (it holds sole-trader personnummer, default umask) | `SECURITY-OVERVIEW` §7 lists OpenAI as the only model-side recipient while Jev is wired at eight seams (data-06) | M | founder for off-host storage |
| **C3-03** + C3-10 | Per-vendor go-live checklists (TypeSafe, treg, PixelRAG, Brave, Vercel); a real `privacy@` mailbox and a data-subject-request runbook | Brave's terms forbid storing results and AI training; TypeSafe terms unread; treg has no first-party terms found | M | counsel for contract points |
| **C4-06** + C6-05 | DNS and mail baseline: SPF, DMARC, MX for the two role mailboxes, CAA, DNSSEC; `/.well-known/security.txt` (static file in `public/`) | the domain is spoofable and the promised security contact cannot receive mail (ops-03) | S | mail provider choice, D9 |
| **C4-01** + C7-03, C4-04, C4-03 | Decide the demo surface (sitemap, nav, `/internal`, robots, `X-Robots-Tag`); scout capability handling (remove legacy `?id=`, one shared display-text cleaner, one `ExternalLink`, delete-secret storage); one automated data-rendering invariant check | the "unlisted" rule no longer holds: `routes` feeds the sitemap and nav (fe-01) | S–M | D7 (ADR-0002) |
| **C6-06** + C6-07, C6-08, C3-11 | One invariant test per production boundary with a mutation-check rule; a claim-to-test gate so the trust pack cannot drift; the trust pack in the right order (overview, sub-processors, DPA template, data-flow diagram, `security.txt`, status) before any certification | the audit's recurring failure: green tests on the wrong layer | M | CI wiring is HARD STOP |
| **C6-04** | Rewrite the breach runbook for the product that will launch (name the incident lead, run the 72-hour IMY clock) | it describes accounts and sessions that no longer exist (ops-05) | M | counsel read |
| **C4-08** + C2-11 | Vercel-versus-compose decision record, split into the decision (needed now: it decides where gate A runs) and the spikes (only if Vercel is chosen) | design is unapproved; Sandbox firewall is deny-by-omission, metadata blocking undocumented | L | D1 |

### Gate C — anonymous public launch

| Id | What | Effort | Gated by |
|---|---|---|---|
| **C3-09** | Counsel package: DPIA, ROPA, privacy notice Part C, E6, Art. 14, the people-provider rule. Long lead time: start before gate A | L | counsel, money (estimate: low thousands EUR) |
| **C6-10** | Independent assurance in order: external pen test after known rows are closed (estimate EUR 5–12k plus 30–50 % retest, vendor-blog figures: get two quotes), certification only on buyer demand | L | money |
| **C1-09** | Visitor challenge on scout start (platform BotID, Turnstile or a hand-written proof-of-work; **no npm widget**). Decide after observing real abuse; consent needs counsel | M | D-privacy |
| **C2-10** | Offline hostile-corpus regression (mocked models) and corroboration for adaptive discovery | M | none |
| **C4-05** | CSP via a Report-Only SRI spike; say plainly that CSP does not stop XSS here while `script-src` needs `'unsafe-inline'` | M | none |
| **C5-10** | Repo exposure posture: what must be true before the repo is made public or shared with a contractor (internal register out of history) | M | D13 |

### Gate D — continuous or per feature

C1-10 keep wallet invariants true as features ship · C6-12 cadence (weekly dependency review, monthly access review, quarterly restore drill and tabletop) · C4-11 live-posture script · C2-12 address-policy table that survives Python upgrades · C5-11 secrets rules decided before a roadmap feature ships · **C7-02 amend the roadmap docs now** (no secrets in the browser, server-side webhook dispatch, per-feature definition of done) · C7-04 continuous watchers · C7-05 outbound webhooks (SSRF-safe delivery, Standard Webhooks signing, derived keys) · C7-06 CRM write-back: decide *not to store third-party tokens* before any adapter exists · C7-07 licensed people-data provider (counsel first; CNIL fined Kaspr EUR 240k in Dec 2024, CALOGA EUR 80k in 2025 for supplier checks that were "clearly insufficient") · C7-08 account mode: keep hosted dormant with a written entry checklist.

## 4. Decisions only you can make

Recommendation first; every item changes at least one work package.

| # | Decision | Recommendation | Changes |
|---|---|---|---|
| D1 | Where does the first live scout run: compose reference stack with a new public profile, or wait for the Vercel design? | **Compose public profile for gate A**; keep Vercel as the target, run its spikes in parallel | C1-04, C1-07, C4-08, C2-11 |
| D2 | Require the Chromium sandbox in public mode (needs seccomp profile and non-root), or accept it off with a microVM as compensating control? | **Require it on compose; revisit only with evidence from the Sandbox spike** | C2-02 |
| D3 | Jev/TypeSafe in public mode | **Off until the DPA is read and signed and `SUBPROCESSORS.md` has the row** | C7-01, C3-03 |
| D4 | How much money may be lost in month one? | **Set the OpenAI project limit and prepaid credit to that number; keep the in-app ceiling lower** | C1-01, C1-06 |
| D5 | Freeze policy: a security-patch lane (e.g. 72 h for critical Chromium/Next/Python advisories, written exception, extra review) against the 14-day cooldown | **Yes, with a written exception path** | C5-06, C2-05, C4-02 |
| D6 | Gate deploys on CI: Vercel Deployment Checks only, or GitHub Team ruleset | **Deployment Checks now; Team plan when a second person joins** | C5-02 |
| D7 | Demo routes (`/demos`, `/internal/lead-engine-demo`, `/product/*`): remove from production, or accept as public pages and amend ADR-0002 | **Accept `/demos` as public and fictional, drop the `/internal` duplicate**, add `X-Robots-Tag` | C4-01, C7-03 |
| D8 | Counsel budget and who (DPIA, E6, notice, breach runbook, people-provider) | **Approve before gate A; it is the longest lead time** | C3-09, C6-04 |
| D9 | Mail provider, who reads `security@`/`privacy@`, the revoke-only deputy, and whether a free external prober counts as an acceptable data-free sub-processor | **Yes to prober; name the deputy** | C4-06, C6-03, C6-05, C5-03 |
| D10 | CRM write-back: A = no stored tokens (CSV + signed webhook), B = vault | **A**; and accounts stay out of production | C7-06, C7-08 |
| D11 | Moderation fail mode for the public view | **Closed**: withhold unchecked model text | C2-09 |
| D12 | Delete-secret storage, and drop legacy `?id=` links | **Drop `?id=` (pre-launch, nothing to migrate); keep localStorage, document the residual** | C4-04 |
| D13 | Repo exposure policy | **Stay private; before it ever opens, move `internal/` out of history** | C5-10 |

## 5. Things I recommend against (and why)

Treating Vercel Spend Management as a hard cap (it pauses production after minutes and does not stop AI Gateway usage) · a prompt-injection classifier or phrase blocklist as the primary defence (adaptive attackers broke 12 published defences, >90 % success; fencing stays a probabilistic layer) · a CaMeL-style pipeline rewrite now · switching to a managed browser service now (adds a processor, does not fix egress) · domain allow-listing for rendered pages (breaks the product) · accounts or sign-in as a rate limit · any npm CAPTCHA or proof-of-work widget (freeze) · tuning breaker or ceiling thresholds before live data · treating HTTP 429 as robots disallow (RFC 9309 says nothing about 429) · citing a real denial-of-wallet incident (none found; do not invent one). Full list with reasons in the detail file.

## 6. Policy tensions to keep in view

1. **Freeze vs security patches** (D5). The freeze is a supply-chain control; unpatched Chromium and Next are the opposite risk. Resolve with a lane, not a loophole.
2. **Honest claims vs drift.** `SECURITY-OVERVIEW.md` §7 and `EVIDENCE.md` are already stale in places (recipient list, visitor free-text, deletion tooling). Buyer-facing claims need a test that fails when they drift (C6-07, C3-02).
3. **Static two-page site vs trust surfaces.** `security.txt`, `/privacy`, a trust page and a crawler info page each need a founder decision under ADR-0002.
4. **Visitor friction vs privacy.** A CAPTCHA or fingerprint may need consent; proof-of-work and platform bot checks differ (C1-09).
5. **Hard-stop paths vs speed.** Eleven work packages touch `tools/guard/**`, `.github/**` or manifests. Batch them into as few approval rounds as possible (C5-01 first, one more for the rest).

## 7. How we will know it works

Each work package carries a "Done when" in the detail file (a test, header, CI check or drill). Programme-level signals: gate-A go/no-go list all green (A0); a deliberate red CI run does not change the production alias (C5-02 drill); the kill-switch drill, a key-revocation drill and one restore rehearsal are logged with dates in `EVIDENCE.md`; `guard.sh tracked` and the advisory checker clean; every claim in the buyer overview maps to a test that fails on drift.

## 8. Method and limits (read before trusting this)

- Evidence: 8 read-only code-review domains (each top-2 medium-or-higher finding attacked by a skeptic; only `egress-01`, `int-01`, `data-01`, `sc-01`, `sc-03` have skeptic verdicts — the rest are "read and traced"), 10 online research topics with a citation fact-check, 7 cluster drafters, a 3-lens ranking panel, my own live checks (test suite, DNS, staged-bundle drift).
- The first run of this research died at the account's session limit with zero results; the second ran at roughly a third of the planned scale. **Four research topics were dropped: Python backend advisories (partly covered by the staged checker), security-testing tooling, domain/email best practice (the live probe covers facts, not the web guidance), and buyer expectations.** Work packages in those areas rest on code review and opinion; they are labelled.
- No live testing of any kind. No vendor contact. Legal points are research, not legal advice; each is marked for counsel.
- Fact-checking removed: eight claims that fabricated or over-reached sources (for example, that `react` 19.1.1 is in the React2Shell range; "eight exploited Chrome zero-days in 2025"; Vercel `subnets.deny`-only as "allow-all plus deny"). The corrections are in the detail file.
- Not done: an adversarial red-team review of this document, and a check that file:line citations in the detail file are still current (line numbers drift; re-verify before acting).

## 9. Assumptions to correct

Public mode only is deployed; no accounts ever in production (founder 2026-09-29) · "platform" = site + public scout + engine + CI/supply chain + hosting/ops + privacy, not the local demo as a product · first live run is operator-only and watched · the repo stays private · your appetite for money is small (tens of EUR for credit; low thousands only for counsel and a pen test) · you want this plan before any implementation.

## 10. Open questions

Plan tier on Vercel (Hobby or Pro) — it gates rate-limit rules, log retention, drains and Skew Protection · which registrar/DNS holds `phiuto.com` (Cloudflare nameservers observed) · whether `backend/deploy` should be added to the hard-stop list · why the two backend tests fail · whether Brave-derived text reaches disk in the deployed SearXNG profile · BotID behaviour for cross-origin calls from a static site (unverified) · whether OpenAI web search can be zero-retention in live mode (docs say only offline mode is ZDR-eligible).

## 11. Changelog

- 2026-10-05 v0.1 — first draft. Research and review as in section 8.
- 2026-10-05 v0.2 — founder answers to D1–D13 recorded (section 12); red-team pass (attacker, fact-check, feasibility) merged as section 13: gate A cut to 7 items, 8 new work items, 3 new decisions (D14–D16), 9 text corrections.

## 12. Founder answers (2026-10-05)

| # | Answer | Consequence |
|---|---|---|
| D1 | **Compose public profile** for the first run; Vercel stays the target | C1-04, C4-10, C2-03 are the gate-A critical path; C4-08/C2-11 spikes run in parallel, not blocking |
| D2 | **Require the Chromium sandbox** | C2-02 is a boot condition; acceptance test must cover **both** tiers (stealth never gets `chromium_sandbox`, `scraping.py:363`), or public mode refuses stealth |
| D3 | **Jev on now, paper later** (recommendation was: off until DPA) | **Accepted risk, owner: founder.** Page excerpts go to a processor with unread terms. Minimum mitigations that do not need the DPA and should still land before the first run: pin `TYPESAFE_BASE_URL`, `trust_env=False` and a response cap, route Jev text through the untrusted fence and the personnummer mask, per-run Jev request cap, `redact.scrub` extended for vendor keys, SUBPROCESSORS row marked "terms unread". Revisit at gate B: no outside visitor before the DPA is read |
| D4 | **EUR 50** first-month loss limit | OpenAI prepaid credit and project limit at EUR 50; in-app daily ceiling below it. **Correction (found by a test, 2026-10-05):** public mode refuses to boot unless one visitor's quarter of the day pays for one scout, so with the EUR 4 default scout the ceiling must be at least EUR 16. For EUR 50 use `PHIUTO_BUDGET_EUR=2` and `PHIUTO_MAX_DAILY_SPEND_EUR=8` until the meter is reconciled |
| D5 | **Patch lane with exception** | C5-06, C2-05, C4-02 proceed; needs hard-stop approval for `audit.yml`/`dependabot.yml` |
| D6 | **Vercel Deployment Checks** | C5-02 option (b) GitHub ruleset removed (see 13.1) |
| D7 | **Public demos, drop `/internal`** | amend ADR-0002; add `X-Robots-Tag`; C4-01 + C7-03 |
| D8 | **Counsel before first live run** | engage now; long lead time. Counsel items themselves land in gates B/C |
| D9 | **Hosted mailbox + free prober + named deputy** | see D16: a deputy needs a second human |
| D10 | No stored tokens, no accounts | C7-06 option A |
| D11 | Moderation **fail closed** | C2-09 |
| D12/13 | Drop `?id=`, keep localStorage, repo private | C4-04, C5-10 |

## 13. Red-team pass (2026-10-05): findings and edits

Three read-only passes: attacker, fact-check against the repo, feasibility. Raw reports: scratchpad `redteam/`. The fact-check confirmed all ten sampled claims TRUE against code (Jev ungated `engine.py:339`/`config.py:285`/`hosting.py:350`; `_logo` regex measured 8.6 s at 40k; sandbox off `scraping.py:358-364`; compose hard-codes hosted `docker-compose.yml:62`; secret-pattern miss; exactly two stale BASE hashes; no pause in `_gate` `tenancy.py:1098-1135`; `next` pinned 15.5.25 `package.json:13`; CI "reports, does not gate" `ci.yml:8-10`, no `ignoreCommand`; overview lists OpenAI only). Everything below is a **change to the plan**.

### 13.1 Plan errors to correct
1. **GitHub ruleset cannot work with a main-only workflow** (required checks gate PR merges). Removed from C5-02/D6/section 6. Options: Vercel Deployment Checks (chosen), deploy-from-CI (workflow edit under the CI hard stop plus a Vercel token), or accept detection-only for now.
2. **`security.txt` path:** `frontend/public/` does not exist and `guard.sh:158-165` rejects a new dot-directory (its allowlist is a hard-stop path). Serve via a `rewrites()` entry in `next.config.ts` to a non-dot file, or add one allowlist line to the C5-01 approval round. Test with `guard.sh staged` first.
3. **Gate A was padded** (C5-09, C6-11, C4-10, C4-07, C6-02 were gate B/P1–P2 in the detail file). C4-07 protects Vercel, but D1 puts gate A on compose; moved to B. Vercel plan tier (Hobby vs Pro) is now a fact to check, not an open question: spend ceiling and rate-limit rules may be Pro-only and Hobby may be non-commercial (unverified).
4. **C5-05 row mixed** an agent-doable change with a `SHA256SUMS` edit (guard hard stop). Split: removing the user-level `python -c`/`node -e` allow rules is founder-only and stays in gate A; hook extension moves to B. `safety-guard.sh` fails open, so extending it is a tripwire, not a control.
5. **"Revoke-only deputy" needs a second human.** For gate A replace with a break-glass sheet (where recovery codes live, how to revoke OpenAI/Vercel/GitHub keys alone). A named deputy is a later decision.
6. **C1-01 effort** is half to one day, not one hour; EU residency and ZDR may not be offered to a new account; the prepaid balance is the real hard cap, the project limit a second layer. The "tens of EUR" budget omitted hosting and a prober.
7. **C1-04 and C2-02 are bigger than M** (C1-04 holds three separable pieces and needs a real host; C2-02 is near L). Realistic gate A for a solo founder: **4–6 weeks** (estimate).
8. **Text fixes:** test-failure wording (sections 1 and 10 disagree: say "2 failing, unexplained"); register age is 7 days from the 09-28 audit; section 6's "eleven hard-stop packages" has no list (to be built, see 13.4); decision table omitted C2-04/C3-01/C5-04 under D3 and C4-10/C2-03 under D1; test and advisory numbers (13,512 / 44) are a 2026-10-05 run, not code evidence; `docs/security/SUBPROCESSORS.md` does not exist, use the real path when C3-02 cites it; "~160" row assessments is 157.
9. **Freeze contradictions:** C4-08 needs `@vercel/sandbox` (npm) → **D15** below; C1-09 has the static site fetching a challenge from the engine API (allowed only if hand-written); C5-10 is a history rewrite plus force push, founder-only.

### 13.2 New findings (attacker lens) → new work items
| New id | Finding | Gate | Evidence |
|---|---|---|---|
| **SEC-RT-01** | **Visitor free-text brief and personas reach the model unfenced** (`understand.py:658` interpolates directly while page text goes through `screen.text`; personas reach search lanes `understand.py:1190`, `discover.py:315`). Makes the public scout a paid person-lookup and `web_search` relay, and contradicts "roles-only". Fence, screen, cap per-run searches | **A** | code (interpolation); effect reasoned |
| **SEC-RT-02** | **Client-IP trust is gate A, not B.** `auth.client_ip` returns the ASGI peer unless `PHIUTO_CLIENT_IP_HEADER` is set (`auth.py:743-761`); `fly.toml:63-77` ships it commented out. Behind a CDN either all visitors share one bucket or buckets are spoofable. Add a forged-header smoke test to C1-04 | **A** | code |
| **SEC-RT-03** | **The new controls are DoS levers.** A breaker can be tripped by one hostile seed page; `_gate` reserves the whole run budget (`tenancy.py:1117-1119`) so slot-holding from many /64s trips `daily_cap` without real spend; the `storage` refusal (`tenancy.py:1123,1136`) can be filled with 30-day scouts. Design C1-02/C1-08 with these as attack targets; breaker counts provider faults only, not content failures; confirm `max_stored_scouts` default | B (design note in A) | code + reasoned |
| **SEC-RT-04** | Hostile site owner uses the product as an **injection-tuning oracle** (chooses the seed URL, sees output). Add to C2-10 and the threat model (T2) | C | reasoned |
| **SEC-RT-05** | **OpenAI project key not scoped**: restrict to Responses endpoint and a model allowlist where the dashboard allows; add a log-scrub invariant test for keys | A (dashboard part) | reasoned |
| **SEC-RT-06** | **Unmetered paid vendors** (Brave, Jev, Redis): per-vendor request caps and breakers, not only the euro ceiling (extends C1-05) | B | reasoned |
| **SEC-RT-07** | **Staged-bundle swap** between staging and `apply.sh`: founder approves a recomputed SHA-256 of the bundle; no web-reading agent shares a session with write access (extends C5-01) | A | reasoned |
| **SEC-RT-08** | Rendered pages as relay against third parties; move cross-run per-domain limiter (C2-06) and an abuse-intake address to gate A-light (limiter) / B (intake) | A/B | reasoned |

**Chain to drill in gate A (free outage plus metered spend, no alert):** RT-04/RT-01 inject → RT-03 trip breaker or hold slots → RT-02 collapsed buckets → no alert. The C6-01 drill should replay it.

### 13.3 Revised gate A (7 items, replaces the 11-line table in section 3)
Critical path: **D1 host → C1-04 stack (+C2-03 canary, RT-02 smoke) → C2-02 sandbox → funded OpenAI project + runbook → watched run (C1-06).** Everything else is parallel or deferred.

1. **A0 + C1-01 core + C5-03 core (founder, half a day to a day):** go/no-go list; OpenAI project with EUR 50 prepaid, auto-recharge off, key expiry, scoped key (RT-05); passkey MFA on GitHub, Vercel, OpenAI, Cloudflare, mail; break-glass sheet; remove user-level `python -c`/`node -e` allow rules (C5-05 half); delete `docs/security/internal 2` and `docs/security/staged-hardstop 2` (stray copies that could cause the wrong bundle to be applied; confirm first that they are duplicates).
2. **C7-01 reduced + D3 mitigations:** boot refusal/registry for optional vendors **with Jev allowed by explicit env acknowledgement** (D3), pinned host, `trust_env=False`, response cap, fence + personnummer mask, per-run cap, scrub (agent, no hard-stop).
3. **C2-01:** bound `_logo` regex + regex-timing test (agent, ~1 day).
4. **RT-01:** fence and screen visitor brief/personas (agent).
5. **C1-04 + C4-10 + C2-03 + RT-02:** public-mode compose stack, keyless smoke leg, egress canary, forged-header client-IP test (agent; needs a real host).
6. **C2-02:** sandbox as a boot condition, both tiers. **Fallback if it slips:** first watched run with the JS render tier off (verify the toggle exists first).
7. **C6-01 + minimal C6-03 + C1-06:** three drilled levers (lower ceiling and restart, revoke key, stop container) with alerts to the founder's phone, then the watched run with meter-versus-bill reconciliation.

**Moved to gate B** (risk unchanged because the first run is operator-only, prepaid-capped and watched): C1-02 pause switch + breaker (with RT-03), C5-01 guard/CI bundle, C5-09/C6-11 harness tamper-evidence, C4-07 Vercel hardening, hook extension, C2-04/Jev DPA, C6-04 breach runbook rewrite, DNS/mail baseline (still do SPF `-all` and DMARC `p=reject` **with an `rua` address** in an afternoon; reject without `rua` is blind). Use Cloudflare Email Routing (free) for the role mailboxes until a hosted mailbox is needed.

### 13.4 Hard-stop approval rounds (founder runs; one flag per category, 4-hour TTL)
Only the founder runs `apply.sh`, and only while no peer session is active (the flag is repo-wide). Round 1: C5-01 bundle (+ optional `.well-known` allowlist line). Round 2: C5-06/C2-05 (`audit.yml`, `dependabot.yml`), C5-08 secret patterns, C4-02 `frontend/package*.json` Next 15.5.27 (after the cooldown, about 2026-10-14). A flag-to-package table must be written before round 1 (open item).

### 13.5 New decisions
- **D14 (ADR-0002):** trust and crawler info live as a section on `/product` plus a file-route `security.txt`; **no third page.** Recommendation: yes.
- **D15:** is a freeze exception for `@vercel/sandbox` acceptable? Default **no** (compose stays the API host; revisit at gate C).
- **D16:** break-glass sheet now vs a named deputy later (needs a second human). Recommendation: sheet now.
- **Fact to check (not a decision):** Vercel plan tier. Collision note: frontend security items (C4-01, C4-04, C4-05, C6-05) collide with the design rebuild in the working tree and every push to `main` deploys production; sequence them after the rebuild lands or coordinate through a spec.

### 13.6 Limits of the red team
Three passes at about 10 tool calls each; no live testing; Vercel, GitHub and OpenAI plan features were **not** checked online (all marked VERIFY); several attacker findings are reasoned, not reproduced (RT-03 storage default, RT-04). A second pass with live reproduction of RT-01/RT-03 is worth doing once gate A code exists.

- 2026-10-06 v0.3 — implementation pass: the agent-doable gate-A/B items were built and tested (section 14); three errors in this plan found by the work are corrected in place (daily-ceiling arithmetic, the "stray copies" claim, one test claim).

## 14. Implementation log (2026-10-05 night → 2026-10-06)

**Method.** One item at a time: change, test, mutation-check (break the guard, see the test go red, restore), then the whole suite. Backend suite after all changes: **13,546 passed, 2 failed, 15 xfailed**. Both failures are outside these changes: `test_extras_seam … [visitor]` (an admission-timing difference, `max_inflight` 2 vs 3, already failing in the baseline run) and `test_golden … on_any_day` (a date calculation that disagrees across the midnight/timezone boundary, `age_days` 19 vs 20; first seen at 00:00 CEST). 21 mutants of the new guards were applied; all are killed except one that cannot be run (the regex fix: without it the test does not terminate, which is the red case). `guard.sh tracked`: clean. No commit, no branch, no `rm`, no hard-stop path edited.

| Plan item | Done | Where | Evidence |
|---|---|---|---|
| C2-01 quadratic regex | Attribute bounded before any regex | `htmltext.py` `_logo` | 2 tests; unguarded version does not finish in 120 s |
| D3 Jev mitigations (C7-01 reduced, C2-04, C3-01 partly) | `trust_env=False`, no redirects, 1 MB streamed answer cap, 400 requests and 8 in flight per run, stops when the run's budget is spent, personnummer mask at any depth, vendor numbers range-checked (probability 0–1, billed tokens clamped), error text scrubbed; **public/hosted boot refuses** a `TYPESAFE_BASE_URL` other than TypeSafe's, `TREG_TOKEN`, `PHIUTO_CAPTURE_XHR`, `PHIUTO_DOH` | `jev.py`, `hosting.py` | 9 tests + 4 boot-table rows |
| RT-01 visitor free text | Route refuses offer/personas with contact details, links, instructions, or (personas) names and anything over 80 chars, in a fixed sentence that never echoes input (`brief_not_roles`); offer passes the name net; the engine prompt now filters the offer like page text | `api/bodies.py`, `understand.py` | 8 route cases + prompt test |
| D2 sandbox required | Public mode no longer accepts "sandbox off, acknowledged" (hosted still does); a test pins that the on-switch reaches the browser the Scraper builds, via `run_settings` | `hosting.py` | 3 tests |
| C1-04 / C4-10 (partial) | Compose stack can run public mode (`PHIUTO_MODE: ${PHIUTO_MODE:-hosted}`); new `deploy/public.env.example`; a test boots public mode from it | `deploy/` | 2 tests |
| RT-02 client IP | The code was already right (forged headers ignored, tests exist). The gap was deployment: **the API's DNS name must be "DNS only", not proxied**; documented in `DEPLOY.md` step 5 and `public.env.example` | docs | n/a (founder DNS action) |
| C1-02 pause switch | `touch /data/PAUSED` stops new scouts with no restart; running scouts finish | `tenancy.py` | 1 test |
| D11 moderation fail closed | A public scout withholds any text its moderation check could not answer for; a later success lifts the hold | `moderation.py`, `extras.py` | 3 tests |
| int-02 secret scrubber | Recognises Basic/Token authorization, `X-Treg-Token`, `*_API_KEY=`, `client_secret`, `access_token`/`refresh_token`, cookies | `redact.py` | 9 tests |
| egress-03 / -04 / -08 | A rendered page may POST only to its own site, and is capped per render in all and per host; the politeness interval is now **per process**, not per run; the renderer's JS heap is capped at 512 MB | `scraping.py`, `gateway.py` | 3 tests |
| Docs (data-02, data-06, ops-05, C6-01) | `OPERATIONS-RUNBOOK.md` (four levers, drill, go/no-go, break-glass); TypeSafe row in `SUBPROCESSORS.md`; ROPA row 1, overview §1/§7/§8 corrected; README index | `docs/security/` | claims tests pass |
| Frontend items | **Not edited.** The onboarding and design sessions own those files; hand-off written | `docs/superpowers/specs/2026-10-05-security-frontend-handoff.md` | n/a |

**Corrections to this plan, found while building it**
1. **Daily ceiling.** Section 12 suggested EUR 10–15/day. Public mode refuses to boot unless one visitor's quarter of the day pays for one scout, so with the EUR 4 default the ceiling must be at least EUR 16. For a EUR 50 month use `PHIUTO_BUDGET_EUR=2` with `PHIUTO_MAX_DAILY_SPEND_EUR=8` (found by a test; fixed in 12, in `public.env.example` and in the runbook).
2. **"Stray directories".** `docs/security/internal 2` and `docs/security/staged-hardstop 2` are **empty** directories, not duplicate bundles; harmless, delete when convenient (I did not: no `rm` without your say-so).
3. **Staged-bundle drift.** Cause confirmed: commit `90742d8` added three allowlist lines for the staged copies. The fix is mechanical (the staged `allowlist.txt` = the current one minus the six workflow and hook lines, keep the three staged-copy lines; refresh the two `BASE.sha256` entries; `mktemp` + `trap` in `apply.sh`). **I attempted it and the permission classifier refused it** as a weakening of the guard allowlist, so I stopped and left it for you. It needs your explicit go-ahead.

**Not done, and why**
- **Founder-only:** OpenAI project and cap, MFA/passkeys, DNS records, Vercel settings, user-level `Bash(python -c:*)`/`node -e` allow rules, counsel, the TypeSafe terms, the drill. Checklist in `OPERATIONS-RUNBOOK.md` §5.
- **Hard stop (propose only):** staged bundle (above), CI gate via Vercel Deployment Checks (a Vercel setting, yours), `secret-patterns.txt` unquoted `KEY=value` rule, `audit.yml`/`dependabot.yml` patch lane, `next` 15.5.27 after about 2026-10-14.
- **Name-net gaps** (`Svensson, Anna`, `Anna S.`, `A. Svensson, CFO`, lowercase): left alone on purpose. The net's own notes list these as documented residuals, and changing a shared filter safely needs the 25k-line before/after false-positive run that built it. Mitigations that did land: the roles-only route screen and fail-closed moderation. Still open.
- **Provider breaker**: built in the second pass (14.1), counting only the account's own faults.
- **RT-06 (per-vendor caps), RT-07 (bundle swap), RT-08 (abuse intake), C2-07 (DOM guard out of the page's world), C2-08 (one untrusted-text choke point inventory), C3 retention/backups/erasure tests, C5 harness hardening, C6 detection beyond the runbook's four signals:** not started; see gates B and C.
- **Public-mode smoke leg** in `deploy/smoke.py` and a real-Chromium argv test: not built (needs a container and Chromium on this machine); the sandbox path is covered at the options level only.

### 14.1 Second implementation pass (2026-10-06, "everything from the code side")

| Plan item | Done | Where |
|---|---|---|
| C1-02 provider breaker | `ProviderHealth`: two account faults in a row (key refused, or out of money under ANY of OpenAI's codes: `credit_balance_exhausted`, `project_spend_limit_exceeded`, `organization_spend_limit_exceeded`, `organization_usage_limit_exceeded`, `insufficient_quota`; a peer session found the first four were not recognised and ended runs "done" with nothing, fixed 2026-10-06 and now one attempt, fatal) with no answered request between them close a public server to new scouts for 5 minutes (then one is let through); content errors, rate limits and timeouts never count, so a hostile page cannot trip it (answers RT-03) | `llm.py`, `tenancy.py` |
| jev-01 | Every string sent to TypeSafe also passes the instruction filter | `jev.py` |
| name-01 (partly) | Directory form "Svensson, Anna" is now a name after a Nordic-surname-ending word; a differential run over 47,000 comma-lines of this repo found no prose false positive (the first, looser version found two and was tightened). **Still open:** "Anna S.", "A. Svensson, CFO", lowercase, unlisted given names | `namesafe.py` |
| name-02 | Letter-by-letter addresses ("a n n a @ a c m e . s e") are contact; credentials in a URL are dropped by `safe_url` | `contact.py`, `namesafe.py` |
| data-04 | The raw SCB download is created mode 0600 from the first byte and replaces a leftover | `registers_se.py` |
| data-05 | `admin backup` refuses a destination inside the data directory on an internet-facing server; `--keep-days N` writes dated copies and prunes older ones | `__main__.py`, `DEPLOY.md` |
| mod-01 | Signal summaries are moderated (policy 40 → 41 paths) | `moderation.py` |
| llm-flip-01 | A refusal flips a run to stored state only when the provider's own opening words say so (first 160 characters), not when a page's words are quoted later in the message | `llm.py` |
| egress-07 | Host firewall also drops 0.0.0.0/8, 192.0.0.0/24, 198.18.0.0/15 and 224.0.0.0/3 (syntax-checked; not applied on a host) | `deploy/egress-firewall.sh` |
| ops-08 | The register-sync sidecar has the vendor secrets blanked | `deploy/docker-compose.yml` |

Still not done from the code side after the third pass: see 14.2. (The earlier list, in this paragraph's place, has been closed item by item.)

**Final state of the backend suite (2026-10-06 00:45): 13,589 passed, 15 xfailed, 0 failed** (the two earlier failures, `test_extras_seam [visitor]` and `test_golden` date check, passed on this run). Mutation note: edits within the same second and of the same length can leave a stale `.pyc` and make a mutant look alive or a fix look broken; clear `__pycache__` after a mutation run.

### 14.2 Third pass: the items that had been left open (2026-10-06)

| Item | Done | Evidence |
|---|---|---|
| egress-02 DOM guard | The size guard now measures and empties the page in an **isolated JavaScript world** through the DevTools protocol, so a page that redefines `getElementsByTagName` and `textContent` cannot hide its size (a page that did exactly that was read whole before; reproduced in real Chromium, then fixed), and it **fails closed**: a page that cannot be measured is not used. The measuring session's detach is bounded so a spinning renderer cannot hold the cancellation | 3 real-Chromium tests; 3 mutants killed; the existing "spinning page" test still passes |
| Real-Chromium sandbox test | The command lines of the real Chromium processes the gateway launches are read: **no `--no-sandbox` when the server says sandbox on**, and the control run (off) shows the flag, so the check can see what it looks for. Works on this macOS host; the Linux seccomp/namespace path still needs a Linux host (`DEPLOY.md` step 10) | 1 test |
| Public-mode smoke leg | `deploy/smoke.py` runs a public leg when the server says it is public: no docs/OpenAPI/UI/legacy run routes, no operator facts in `/api/health` or `/api/session`, a write without the CSRF header refused, an unknown link a 404, one whole scout over the fixtures, the view carries no run id or delete secret, wrong delete secret = 404, right one deletes, deleted = 404. Run against a real local public server by a test, plus a control that makes it fail | 1 integration test; 1 mutant killed |
| pub-04 health route | The anonymous health answer is repeated for one second per visitor (`Runs.HEALTH_CACHE_S`); a **start never uses it**, so no cap is ever stale for a scout. Tests turn it off by default (conftest) and one test puts it back | 1 test; 1 mutant killed |
| RT-06 per-vendor caps | Each run's data-source client stops at 600 requests in all and 400 to one host (the source is then "unavailable" for the rest of the run, as a failed one is); Jev already had its own | 1 test; 1 mutant killed |
| C3-07 erasure reach | A whole offline scout with the visitor's own words is run, deleted with the delete secret, and **every file under the data directory** (SQLite files, journals, caches) is read for those words, the share token and the delete secret: nothing survives (a control shows they ARE stored while it lives) | 1 test |

Backend suite after this pass: **13,623 passed, 15 xfailed, 0 failed**.

Still open, and only these: the Linux sandbox proof on a real host; Docker image build and `egress-firewall.sh` applied on a host; retention of container logs by age (needs the host's Docker log settings, `DEPLOY.md`); the hard-stop items; frontend items (hand-off written); name-net residuals ("Anna S.", "A. Svensson, CFO", lowercase, unlisted given names); dead Jev code that fails open (only tests call it); the founder-only list.

### 14.3 Fourth pass: everything else that could be done (2026-10-06)

| Item | Result |
|---|---|
| int-04 treg charge | A charge that is NaN, infinite, negative or above EUR 5 is not a price: the contract's estimate is booked instead. 5 tests, 1 mutant killed |
| int-03 Jev parse | A 200 whose body is nested past the parser, or JSON that is not an object (a list, a number), is a failed request, not a crash that ends the seam. 4 tests |
| name-01 rule (e) | "Anna S." and "A. Svensson" (a surname-ending word after the initial) are names; "Phase A. Intro" is not. Differential scan of 40,000 repo lines: only descriptions of names matched. Lowercase forms are **deliberately left**: reading lowercase words as names flags ordinary prose |
| Log age | `DEPLOY.md` now states that rotation is by size only and gives the age bound (recreate the containers weekly), plus the sentence the privacy notice needs |
| fe-02 | The dossier header's `ExternalLink` goes through `safeHttpUrl` (http(s) only, credentials dropped) and carries `nofollow ugc` |
| fe-06 | Every string of every engine answer is stripped of control, bidi and zero-width characters once, in `engineClient.call()`, before any parser sees it (the line break and tab are kept) |
| fe-05 | Registry links are checked at render time: https and an allow-listed host, or not shown |
| fe-03 | The legacy `?id=` share-token read and rewrite are removed; the token is read from the fragment only |
| fe-07 | `X-Robots-Tag: noindex, nofollow` on `/scout/run` and `/demos/*`, verified on a throwaway `next start` (`/product` stays indexable) |
| Items 1 and 6 | Done by the onboarding session (routes folded, `/internal` redirected); item 6 needs no code (localStorage kept, per D12) |

**Deliberately not changed**
- `resolve_corporate_entity` and `composite_company_evaluation` fail open to certainty when Jev is off. ADR-0018 records "fix with the first caller", there is no caller, and changing behaviour for code nothing uses would be inventing it.
- `ApiClient` still lets `RecursionError` through. A first attempt to catch it there broke two existing tests that rely on callers (`gleif`, `timeline`) naming it `malformed`; the finding was about `JevClient`, which is fixed.
- `security.txt` (frontend item 9): blocked on a real mailbox existing. Publishing a contact address that bounces is worse than none.
- Site copy (item 8): searched; nothing claims the CSP stops XSS.

**Gates**: backend suite **13,634 passed, 15 xfailed, 0 failed** (one load-related flake in a real-Chromium test failed once in a full run and passed on three solo runs, the whole browser group, and the next two full runs); frontend `typecheck`, `lint` and `build` green (the build was run from a copy in the scratchpad, because a peer's dev server on port 4123 would have been overwritten).

**What is left is only what needs you or a host**: hard-stop paths (staged bundle, secret patterns, CI, `audit.yml`, `next` 15.5.27), founder-only items, the Linux sandbox proof, applying the firewall on a host, `security.txt` after the mailbox exists, and the product decision on the two unused Jev functions.


### 14.4 Fifth pass: the items that were "open" (2026-10-06, evening)

| Item | Result |
|---|---|
| Guard bundle re-staged | `BASE.sha256` re-pinned: the only drift was the three `staged-hardstop/.github/*` lines that `90742d8` added to `allowlist.txt`, which the staged allowlist deliberately drops. Rehearsed three times in scratch copies of the repo (`apply.sh` end to end, then the guard on the result). **Not applied: a person runs `apply.sh`.** |
| Secret rule, unquoted `KEY=value` | Staged as `bare-env-secret`. Three real-shaped lines flagged; empty, `changeme`, `${VAR}`, `$VAR`, `<placeholder>`, `MAX_TOKEN = 4096` pass; 0 hits before and after over 850 working-tree files. In the rehearsal `guard.sh tracked` refuses a file holding `TYPESAFE_API_KEY=...` |
| Patch lane (D5) | Staged: Dependabot `npm` entry for security updates only; `patchage.mjs` (age of newer same-minor patches of `next`, `react`, `react-dom`; selftest, 3 mutants killed) with an expiring, hashed `patch-ack.txt` as the written exception; an `audit.yml` step. Policy in `docs/security/PATCH-LANE.md`. **Finding: `react` and `react-dom` 19.1.1 are 8 patches behind (first newer one out 307 days), so the first weekly run would be red.** Not checked: whether any of those patches matters to this static export |
| Unhashed guard files | `check-guard-manifest.mjs` (run by no workflow) showed four guard files with no entry in `SHA256SUMS`: `build-output-hosts.txt`, `cooldown-ack.txt`, `check-dead-css.mjs`, `verify-installed-tree.js`. The first two decide a CI gate's verdict. Staged: `apply.sh` hashes them; `SUPPLY-CHAIN.md`'s regeneration command now names every file |
| Docker image | Built (exit 0) and smoke-tested keyless: `SMOKE TEST OK` |
| Chromium sandbox, Linux | `sandbox-probe.py` `SANDBOX PROBE OK` under the compose file's hardening (`--cap-drop ALL --cap-add SYS_CHROOT`, committed seccomp profile, `--read-only`, `--network none`), kernel 7.0.12-linuxkit (Docker Desktop VM, arm64). **Not a server distribution**: DEPLOY step 10 on the real host is still open |
| Public image boots | With the compose hardening and the public env, the image refuses to start without `PHIUTO_PUBLIC_URL` and `FORWARDED_ALLOW_IPS` (as designed), then boots healthy |
| Smoke public leg, found and fixed | Inside the real image the public leg could not run: a public server answers 421 to the box's own address, and the script then waited 30 s and called it "no answer". `smoke.py` now takes `SMOKE_HOST`, stops at once on a 421 and says why. The public leg passes in the image (`SMOKE TEST OK (public)`). 1 new test, 2 mutants killed; `DEPLOY.md` step 7 documents it |
| Egress firewall on real iptables | In an isolated container (own network namespace): 25 rules loaded, a second run added 0, `--remove` left `DOCKER-USER` as it was, and the DNS-resolver exception was found. **Packet flow was not proven** (needs two namespaces or a real host); DEPLOY step 9's three proofs are still the host's |

**Slip, disclosed.** A rehearsal command chain lost its `cd` when `rsync` exited 23 on a transient file, and ran two test steps in the real repo: it appended a line to `tools/guard/cooldown-ack.txt` and briefly created and removed an untracked file. Both were reverted at once (no diff against HEAD in `tools/guard` or `.github`, nothing staged, the manifest and the bundle's base hashes verify). Later rehearsals run from a script that refuses to proceed outside the scratch copy.

**Still not done, and why**
- `next` 15.5.27: its 14-day cooldown ends **2026-10-14**; the lockfile edit needs the registry's integrity hashes and a hard-stop approval then.
- CI as a deploy gate: a Vercel project setting (Deployment Checks), not a file here.
- Everything founder-only and host-only listed in 14.3 and `OPERATIONS-RUNBOOK.md` section 5.

### 14.5 Sixth pass: "you do all of these opens" (2026-10-06, night)

| Item | Result |
|---|---|
| Apply the staged bundle | **Refused by the permission layer** (`[Modify Shared Resources]`) when run for real, after a clean pre-flight. The staged README already says a person runs it; I did not retry it in pieces or another form. State unchanged: `BASE.sha256` verifies, the bundle was rehearsed end to end in three scratch copies. Its README now has the order of operations after you apply |
| `react`, `react-dom`, `next` | Validated in three scratch copies (`react`+`react-dom` 19.1.9; `next` 15.5.27; all three): lock delta 2 / 10 / 12 entries and nothing else; `npm ci`, `typecheck`, `lint`, `build` (14 static pages) pass; `lock-signatures` passes; `lock-cooldown` passes for `react` and blocks `next` until 2026-10-14 as designed. React's changelog read through the headless browser: every 19.1.2 to 19.1.8 entry is React Server Components hardening; this site is a static export with no server runtime. **Decision (delegated to me): bump all three together on 2026-10-15; two time-boxed acknowledgements in the staged `patch-ack.txt` (expire 2026-10-21) keep the weekly audit green until then.** The real `package*.json` are untouched; `PATCH-LANE.md` has the commands |
| Vercel Deployment Checks | Read-only look at the account: the project `phiuto` exists in the personal scope, root `frontend`, production branch `main`, `phiuto.com`, no checks configured, GitHub-linked, automatic aliasing on. Vercel's documentation read (checks hold the production alias until they pass; Force Promote bypasses). The request body (`kind: git-provider`, `externalCheckName: verify`, blocks `deployment-alias`, production only) was written and validated offline against Vercel's published schema. **Not created, and it must wait:** replaying the job's steps (file-only half on the real tree, install and build half on a scratch copy) shows `verify` is **red today and at HEAD**: four unbaselined hostnames in the shipped bundle (`datacvr.virk.dk`, a real registry link that needs a deliberate re-baseline, and three demo-company domains, one of which, `fjordenergy.no`, is a live real domain), and two high advisories in the production tree (`sharp`, `source-map-js`; fixes are inside the cooldown until 2026-10-14). A gate would hold every deploy. Earliest honest date: after the 2026-10-15 bump |
| DNS | The zone is on Cloudflare (no credential here). Measured: no MX, SPF, DMARC, CAA or DNSSEC; no `security.txt`. `DNS-RECORDS.md` has the records to paste, the mailbox decision they depend on, and the CAA caution |
| Egress firewall, packet flow | `backend/deploy/firewall-flow-test.sh` (now in the repo): 27 checks on a real kernel, including a control subnet, a mutation (remove the DNS exception, DNS fails) and "port 80 on the metadata address stays dropped even where it is the resolver" |
| **Real hosts** | Lima virtual machines (Apple Virtualization, arm64, nothing mounted): **Ubuntu 24.04.4** (kernel 6.8.0-134, `kernel.apparmor_restrict_unprivileged_userns = 1`) and **Debian 13** (6.12.95). `DEPLOY.md` steps 2, 6, 7, 8, 9 and 10 followed as written, Docker 29.8.2 from Docker's repository. **The Chromium sandbox probe passes on both under the compose file's hardening, with no extra AppArmor profile**: the doc's reason for preferring Debian over Ubuntu is gone (both are fine). Public smoke leg passes. The firewall installed with the documented script and systemd unit: all three proofs pass; `ufw` together with the unit, a Docker restart and a real reboot all pass (a window of under a second at boot with no firewall). New `backend/deploy/prove-egress.sh` runs the proofs for you (9 passes on each host; five mutations of the live rules each caught; tests in `test_deploy.py`, two mutants killed) |
| **A documented claim was wrong** | `DEPLOY.md` said the DNS exception is needed because Docker's embedded resolver forwards from the container's address. Measured with `tcpdump`: with the default resolver (compose sets no `dns:`) the queries left from the **host's** address, never passed `DOCKER-USER`, and deleting the exception changed nothing, behind systemd-resolved and with a private non-loopback resolver alike. Only a container with an explicit `--dns` failed without it (8 s, then answered at once with it). The exception stays (a `dns:` line or another Docker version brings the case back) and `prove-egress.sh` check 1b tests it; `DEPLOY.md` and the script's header are corrected |
| Drill lever 1 (pause) | Rehearsed offline in the built public image: 8 of 8. The mechanism works; your stack and key are what the drill is for |
| Unhashed guard files | Confirmed against `docs/SUPPLY-CHAIN.md` residual-risk item 15, which calls the omission "awaiting approval": the bundle's hashing of the four files is that fix. The skill text that says they sit "deliberately outside" the manifest is stale and is listed for correction after the apply |
| `docs/SUPPLY-CHAIN.md` | A regeneration command I had edited to describe the applied tree was put back (one correct addition kept: `uvlockscan.mjs`, already in the manifest), so no document describes a tree you do not have |

**Still not done, and why:** the bundle itself, the Vercel check, DNS, the combined bump (all yours; each is one command or a form, in order, in `staged-hardstop/README.md`, `DNS-RECORDS.md` and `PATCH-LANE.md`), `prove-egress.sh` and `sandbox-probe.py` on your actual server (provider kernel, real resolver and metadata service, x86-64), and the founder-only accounts, MFA, counsel and key items.

**Addendum, same night: what the "CI reports, does not gate" state was hiding.** Because CI never gated anything, `verify` has been red since the big commit (90742d8) without any consequence, and the audit alone would have turned the weekly `audit.yml` red (it runs the same production audit). Fixes validated in scratch copies: the combined bump plus `npm audit fix --package-lock-only --ignore-scripts --omit=dev` (40 lock entries, production audit `found 0 vulnerabilities`, build passes, cooldown clears 2026-10-14); demo domains to `.example` (frontend sessions' file, handed off); `datacvr.virk.dk` re-baselined by you. I said earlier that the frontend gate was green: typecheck, lint and build are, `verify` as a whole was not.

**Update 2026-10-07 15:10.** Re-ran the `verify` replay on the current tree: the three demo-company domains are now `.example` (a frontend session did it); typecheck, lint and build still pass; the bundle-host check fails on **one** host, `datacvr.virk.dk`, whose baseline line is a hard-stop edit (proposed, scratch-validated: one added line). The production audit still reports `sharp` and `source-map-js` (cooldown until 2026-10-14). Nothing else changed: the bundle is still unapplied, no manifest or lock file moved.

**Update 2026-10-07 15:15.** Founder approved the one-line baseline edit: `.claude/.guard-approved` granted, `datacvr.virk.dk` added to `tools/guard/build-output-hosts.txt`, flag revoked (audit log has the `hard-stop-bypass`). The bundle-host check is now green on a scratch build; the manifest still verifies (the file is one of the four not yet hashed). `verify` remains red only for the `sharp` / `source-map-js` advisories until 2026-10-14. Separately, `guard.sh tracked` now refuses `backend/tests/test_namesafe.py:460` (a deliberate `user:pass@host` fixture URL in an uncommitted test edit; ownership was unclear, so on 2026-10-07 15:25 the guard's documented pragma `guard:allow-secret` was appended to that one line; `guard.sh tracked` is clean again and the 164 namesafe tests pass).

**Update 2026-10-07 15:30: the guard bundle is APPLIED.** The founder added a narrow permission rule for `bash docs/security/staged-hardstop/apply.sh`; it was rehearsed on a fresh scratch copy of the current tree (pass), then run for real (5/5). Verified after: manifest 23 OK, every guard file hashed, action pins OK, `guard.sh tracked` clean, patch lane exit 0, no approval flag, nothing staged. Residual-risk item 15 in `SUPPLY-CHAIN.md` is resolved. Still open: commit/push by the founder, `verify` green (needs the 2026-10-14 cooldown and the 2026-10-15 bump), then the Vercel check; DNS; real-server proofs; founder-only items.

**Update 2026-10-07 16:20: the new CI `backend` job would have been red, and is fixed.** Replaying the job's literal `run:` text in Docker on a scratch copy (a thing no earlier pass had done on today's tree) failed 7 tests: six browser tests (Chromium's profile socket path is `/tmp/pytest-of-root/pytest-0/<test>/tmp/org.chromium.<x>/SingletonSocket`, exactly 108 characters, Linux's limit), one wire-contract test that reads `frontend/src/app/scout/extras/types.ts` (not in the image), and the Chromium sandbox test (needs uid 10001, the seccomp profile and `SYS_CHROOT`). With the fix: 13,936 passed in the root run (sandbox test deselected) and 4 of 4 in a second run under the production hardening. Applied to `.github/workflows/ci.yml` with the founder's explicit approval (`.ci-approved` granted, three edits, revoked; audit log has the `hard-stop-bypass`; the file is byte-identical to the validated proposal). The `advisories` job was replayed too: green (44 packages, 2 acknowledged pytest advisories). Not proven: an x86-64 GitHub runner (the rehearsal was arm64); one load-sensitive flake seen once in four full runs (`test_people_off.py::test_the_companys_own_route_is_generic...`, passes alone 5 of 5; the machine load was 8-27).
