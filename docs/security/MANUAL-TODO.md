# What only you can do

One list. Mandatory items only. Written 2026-10-07. Tick as you go.
Details live in the linked files. This file replaces nothing; it points.

## 1. Now

- [ ] **Commit and push.** 200+ paths are uncommitted. Only you commit.
  - Run `bash tools/guard/guard.sh staged` first.
  - Expect to set `GUARD_ALLOW_*` for the Python packages and the lockfile.
  - Expect `verify` to stay red on `sharp` and `source-map-js` until step 2.
- [ ] **Watch the new CI jobs on the first push.** `backend` was fixed in a Docker rehearsal on arm64. It has never run on GitHub's x86 runner. Send me the log if it fails.
- [ ] **Delete the stray `frontend/src/lib/tokens 2.ts`.** It is the retired palette. Only you may `git rm`.
- [ ] **Optional cleanup.** `rm -rf docs/security/staged-hardstop` after you copy `vercel-deployment-check.json` out (step 3 needs it). Delete `.claude/settings.local.json`.

## 2. On 2026-10-15 (the cooldown ends 2026-10-14)

- [ ] **Bump `next` 15.5.27, `react` and `react-dom` 19.1.9 together.** Commands are in `docs/security/PATCH-LANE.md`.
  - Tell me and I run it. I need `.claude/.deps-approved` from you first.
  - Then the two `react` lines in `tools/guard/patch-ack.txt` go, and `SHA256SUMS` is regenerated.
- [ ] **Confirm `verify` is green on `main`.**

## 3. After `verify` is green

- [ ] **Create the Vercel Deployment Check.** Body: `docs/security/staged-hardstop/vercel-deployment-check.json`.
  - Scope is `xins-projects-40d9574f`, not your default.
  - Do not do this earlier. A red check would hold every deploy.

## 4. DNS (Cloudflare, I have no credential)

- [ ] **Decide: does `phiuto.com` receive mail?** Recommended: yes, one role mailbox via Cloudflare Email Routing.
- [ ] **Add SPF, DMARC and the mailbox.** Records are in `docs/security/DNS-RECORDS.md`.
- [ ] **Optional: CAA.** Read the two cautions in that file first.
- [ ] **Publish `security.txt`.** Draft: `docs/security/security.txt.DRAFT`. Only after the mailbox works.

## 5. Accounts and money (nothing live runs before these)

- [ ] **OpenAI.** Sign the DPA. Make a dedicated project with EU data residency. Ask for zero retention.
- [ ] **OpenAI key and cap.** Restricted key, Responses API only. Prepaid credit, auto-recharge off. Budget alert to your mailbox.
- [ ] **Set the numbers.** `PHIUTO_MAX_DAILY_SPEND_EUR` has no default; boot refuses without it. Recommended: a ceiling you can lose in a day, visitor share 25 %.
- [ ] **Hosting and Vercel.** Sign their data terms. Get encryption at rest in writing. Record the region.
- [ ] **Record it all** in `docs/security/SUBPROCESSORS.md`.
- [ ] **Turn on MFA** on every account above, plus GitHub, Cloudflare and your registrar.
- [ ] **Uptime monitor.** Choose an EU provider with a DPA, or self-host. It is a new sub-processor.

## 6. Legal and people

- [ ] **Counsel review** of privacy notice Part C, the DPIA and E6. Nothing external runs before it.
- [ ] **Publish `/privacy`** after that review.
- [ ] **Staff the inboxes.** Erasure and objection: a named person, one working day. Security: three working days.
- [ ] **TypeSafe terms.** Read them before Jev goes on for real. You accepted the risk (D3) until the DPA exists.
- [ ] **Break-glass sheet.** Where the keys and recovery codes live, on paper.

## 7. Decisions still open

- [ ] **Approve the Vercel design** (one sandbox per scout), then run the seven spikes. `docs/security/VERCEL-ARCHITECTURE.md`.
- [ ] **Reword the site copy** that implies customers. Item 12 in `docs/security/FOUNDER-ACTIONS.md`.
- [ ] **Two unused Jev functions fail open.** Fix with the first caller, or remove them now? Your call.

## 8. When the real server exists

- [ ] **Run `prove-egress.sh` and `sandbox-probe.py` on it.** `backend/DEPLOY.md` steps 9 and 10. Both passed on Ubuntu and Debian VMs. Your provider's kernel is untested.
- [ ] **Watch the first live scout.** Measure cost, latency, Chromium memory. Fill `docs/security/SLO.DRAFT.md`.
- [ ] **Rehearse one restore.** Record RPO and RTO.
- [ ] **Run the full breach drill once.** `docs/security/BREACH-RUNBOOK.md`.
