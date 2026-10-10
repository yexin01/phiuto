# Founder decisions and actions

Code cannot make these. Ordered by what they block. **Recommendation** in bold; blank = you choose.

**Settled 2026-09-29:** clients never sign in — the public scout is the only product (no accounts, uploads or named people in production); Phiuto holds the OpenAI key and pays for every scout; scouts show companies and roles only; hosting on Vercel; hard-stop #1–#3 approved.

## A. Decisions

| # | Decision | Blocks | Options | Recommendation |
|---|---|---|---|---|
| 1 | Can the person who holds a scout's link **delete** it, or only the browser that started it? | Copy in privacy notice Part C.3; the DELETE route | separate delete secret (built) / one link reads and deletes (approved plan) | **Separate.** Any recipient of a shared link can otherwise delete it. Reversible before launch. |
| 2 | Where the public privacy notice lives | Launch | — | **ANSWERED 2026-09-29: a static `/privacy` page.** Content = privacy notice Part C (draft); publish only after the legal review. |
| 3 | **The numbers — you pay for every scout**: daily € ceiling, per-scout budget, per-visitor share of the day, starts per address | `PHIUTO_MAX_DAILY_SPEND_EUR` has no default (boot refuses) | e.g. ceiling €40, budget €2–4, visitor share 25 %, 5/h 20/day | **Ceiling you can lose in a day; visitor share 25 %; prepaid OpenAI credit with auto-recharge off as the hard cap.** Nothing has been run live: costs are estimates. |
| 4 | Where the public engine runs | Deploy docs, boot gates | **ANSWERED 2026-09-29: Vercel for site and API, re-architect the API.** Recommended design: control plane on Functions + one Vercel Sandbox per scout (`VERCEL-ARCHITECTURE.md`). **Open:** approve that design (vs one persistent sandbox, vs full serverless), then seven spikes before launch. | Sandbox-per-scout; the VPS/compose path stays as the reference deployment. |
| 5 | Chromium patching | Residual browser risk | see `PROPOSALS-hard-stop.md` #6 | Answered: Debian package. **Superseded by the Vercel choice:** the browser lives in a custom sandbox image pinned by digest and rebuilt to patch. |
| 6 | Approve the hard-stop changes | Python advisory feed, backend in CI, guard hardening | `PROPOSALS-hard-stop.md` #1–#6 | **ANSWERED 2026-09-29: #1, #2, #3 approved.** Claude Code was refused permission to create the approval flags, so the tested changes are staged: **you run `bash docs/security/staged-hardstop/apply.sh`** (refuses on drift, regenerates the manifest, runs CI's checks, never commits). #4 when the domain is fixed. |
| 7 | Backups vs anonymous scouts | Erasure promise | prune everything to 30 days / exclude public workspaces from backups | **Exclude public workspaces** (anonymous, disposable); encrypt and prune the rest. **DONE 2026-10-07:** `admin backup` leaves anonymous scouts' workspaces out (`docs/DECISIONS-2026-10-07-OPEN-ITEMS.md`). |
| 8 | External uptime monitor (a new sub-processor) | SLO | EU hosted probe / self-hosted probe on a second small server | **Self-hosted or EU provider with a DPA; health endpoints carry no personal data.** |
| 9 | `/scout` indexable? It is a third public page (design session's note) | ADR-0002, sitemap | indexed / noindex until the design pass | **Noindex until reviewed**; `/scout/run` is already noindex. |
| 10 | Security contact and disclosure policy | `security.txt`, overview §9 | address you own, acknowledgement time | **A role mailbox on your domain (`security@…`), 3 working days.** Draft: `security.txt.DRAFT`. |
| 11 | ~~Hosted uploads before `llm-01`~~ | — | — | **Moot**: no accounts, no uploads. Revisit only if account mode is ever deployed. |
| 12 | Site copy that implies customers or first-party numbers: `ContactBand.tsx:60` "working with a small number of teams first", `HeroGalley.tsx:110` "Built first with small sales teams in Sweden", and the `/product` claims "CRM push HubSpot, Pipedrive", "every run is replayable" | Truthful marketing (PRODUCT.md: pre-launch, no customers) | keep / reword | **Reword** to future tense ("We will start with…", "Built for…") and drop features the scout does not have. The design session left these for you. |
| 13 | Delete the stray, tracked `frontend/src/lib/tokens 2.ts` (the retired palette, a Finder duplicate) | Nothing breaks today; an auto-import would bring the old palette back | delete / keep | **Delete** (a `git rm` only you may run). |

## B. Actions only you can take

1. **Commission the professional review** of privacy-notice **Part C**, the **DPIA** and **E6** (now: incidental processing of public page text only). The processor terms and Parts A–B are not needed at launch (no accounts, no named people). Nothing external runs before the review.
2. **OpenAI**: sign the data-processing addendum for *Phiuto's* organisation; create a dedicated project for this deployment with **EU data residency** (decide at creation) and ask for **zero data retention**; a restricted key (Responses API only); prepaid credit, auto-recharge **off**; a budget alert to your mailbox; record the project id in `SUBPROCESSORS.md`.
3. **Hosting provider and Vercel**: sign their data-processing terms; confirm volume encryption at rest in writing; record region.
4. **Staff the contact addresses** (objection/erasure inbox: a named person, a one-working-day target, the erasure log DEPLOY.md prescribes; security inbox).
5. **First live run**, watched: measure cost per scout, latency, Chromium memory under concurrency; fill `SLO.DRAFT.md` §3.5.
6. **Rehearse one restore** on a staging copy and record RPO/RTO.
7. **Commit**: 200+ paths are uncommitted across sessions; only you commit (scoped adds; `GUARD_ALLOW_NEW` for the Python packages as before). Run `bash tools/guard/guard.sh staged` first.
8. ~~Fly forged-header test~~ — moot (Vercel chosen, no accounts).
9. ~~**Apply the guard bundle**~~ **DONE 2026-10-07** (applied after you added the permission rule; see `staged-hardstop/README.md`, "Applied"). What is left of it is yours: commit and push, then optionally `rm -rf docs/security/staged-hardstop`. Original note: The permission layer refused it to Claude Code as "Modify Shared Resources". Its README now has the order of operations after it.
10. **Switch on the CI gate** (Vercel Deployment Checks, decision D6) **only after `verify` is green on `main`**, which it is not today and has not been since commit 7c83bd0 (a replay found two failing steps: unbaselined hostnames in the bundle (three demo domains, **fixed by a frontend session on 2026-10-07**; the last one, `datacvr.virk.dk`, was added to `tools/guard/build-output-hosts.txt` on 2026-10-07 with your approval, so that step is **green**), and two high advisories in `sharp` and `source-map-js` (fixes in cooldown until 2026-10-14); `staged-hardstop/README.md`, "Why the CI gate must wait"). Earliest: after the 2026-10-15 bump. The request body is ready and validated against Vercel's published schema; nothing has been sent.
11. **DNS**: `DNS-RECORDS.md`. The zone is on Cloudflare; today there is no SPF, DMARC, CAA or DNSSEC and no mailbox for `security.txt`. Decide first whether the domain receives mail (option 2 there gives you the `security@` address).
12. **2026-10-15: bump `next` 15.5.27, `react` and `react-dom` 19.1.9 together** (`PATCH-LANE.md`; validated in scratch copies, the cooldown ends 2026-10-14). Two acknowledgements in the staged `patch-ack.txt` expire 2026-10-21.
13. **On your real server (once it exists): `sudo ./prove-egress.sh` and `sandbox-probe.py`** (`backend/DEPLOY.md` steps 9 and 10). Everything that could be rehearsed without one was, on Ubuntu 24.04.4 and Debian 13 virtual machines on 2026-10-06 (both passed; either distribution is fine); what is left is your provider's kernel and a real resolver and metadata service.
