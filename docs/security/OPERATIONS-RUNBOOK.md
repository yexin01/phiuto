# Operations runbook — public scout (one page to use at 3 am, plus the checklist before the first run)

> **DRAFT 2026-10-05.** Written from the code, not from a live run: nothing here has been drilled yet. The drill (section 4) turns each lever from "designed" into "rehearsed"; record the date in `EVIDENCE.md` when it is. Owner: founder. Companion to `BREACH-RUNBOOK.md` (personal-data incidents) and `docs/INCIDENT-RESPONSE.md` (repo/CI compromise). Plan: `internal/SECURITY-IMPROVEMENT-PLAN.md`.

## 1. Something is wrong with the spend or the traffic — stop it, in this order

Each lever is stronger and more disruptive than the one before. Use the first that fixes it.

| # | Lever | Command (on the API host, in `backend/deploy`) | Effect | Cost of using it |
|---|---|---|---|---|
| 1 | **Pause new scouts** | `docker compose exec app touch /data/PAUSED` | No new scout is admitted (`/api/health` says `accepting: false`, reason `closing`; visitors are told the service is restarting). **Scouts already running finish.** Resume: `docker compose exec app rm /data/PAUSED`. | None. No restart, nothing killed. |
| 2 | **Lower the day's ceiling** | edit `PHIUTO_MAX_DAILY_SPEND_EUR` (and `PHIUTO_BUDGET_EUR`) in `/etc/phiuto/public.env`, then `docker compose up -d app` | Restart: live scouts are killed and their full reservation stays counted against the day. | Visible failures for running scouts. |
| 3 | **Revoke the key** | OpenAI dashboard → the Phiuto project → API keys → delete the key (or set the project's limit to its current spend) | Every model call fails at once; runs end `failed` honestly. Spend stops within minutes (provider enforcement is not instant). | Product down until a new key is created and the file edited. |
| 4 | **Stop the service** | `docker compose stop app` | Nothing answers. | Everything. |

**Automatic:** two refusals in a row from OpenAI that are the account's own (the key rejected, the project out of quota) close the service to new scouts for five minutes by themselves, with the same visitor message as lever 1; an answered request reopens it. A rate limit, a content error or a timeout never does.

**The key is the hard stop.** The in-app ceiling is an estimate; the prepaid OpenAI credit with auto-recharge OFF and the project's monthly limit are what actually cap the loss (plan decision D4: EUR 50 the first month).

**The site itself** has no kill switch short of a redeploy: whether the scout is offered is a build-time constant in the frontend (`SCOUT_OPEN`). Lever 1 makes the page say the service is closed; to remove the entry points, redeploy.

## 2. What tells you something is wrong (minimum signals)

Until a monitoring vendor is chosen (`SLO.DRAFT.md`, decision D9), these four, from least to most effort:

1. **External probe on `/api/health`** (a free uptime prober; it sees no visitor data). Alert on: unreachable, or `accepting: false` for more than 15 minutes when you did not pause.
2. **OpenAI project usage and limit alert** (dashboard): set the email alert at 50 % of the monthly limit; check the percentages the dashboard actually offers (unconfirmed). Check usage daily during the first week.
3. **`docker compose logs --since 1h app | grep -c "refus"`** (refusal counters by reason, logged without addresses): a jump in `daily_limit`, `at_capacity` or `visitor_*` is the abuse signal.
4. **Host health:** `docker compose ps`, `df -h /data` (the `storage` refusal fires when the volume or the stored-scout count is full).

A free canary token (canarytokens.org) placed beside the env file on the host tells you if someone reads around in it; it is a tripwire, not a control.

## 3. Break-glass sheet (fill in; keep a copy somewhere that is not this server and not this repo)

| Item | Where it is / who |
|---|---|
| Recovery codes for GitHub, Vercel, OpenAI, Cloudflare, mail | `[TO FILL — sealed, offline]` |
| Who can revoke the OpenAI key and the Vercel token if the founder is unreachable | `[TO FILL — a named second person with revoke-only rights; decision D16: until one exists, this row says "nobody", and that is the risk]` |
| Host access (SSH key location, provider console login) | `[TO FILL]` |
| Where `PHIUTO_SECRET` is backed up (a restored backup is half restored without it) | `[TO FILL]` |
| The 72-hour clock for a personal-data breach (IMY) | `BREACH-RUNBOOK.md`; incident lead `[TO FILL]` |

Rule: **any key seen in an agent transcript, a paste, a screenshot or a log is rotated, no judgement call.**

## 4. The drill (do it once before the first live run; log date and result)

On a stack with a throwaway key and a EUR 5 project limit:

1. Start a scout from a phone. While it runs, `touch /data/PAUSED`: the running scout must finish; a second start must be refused; `/api/health` must say `accepting: false`. Remove the file: starts work again. *(Lever 1)* Rehearsed offline in the built public image on 2026-10-06 (8 of 8: the pause landed while a scout was running; `/api/health` said `accepting: false`, reason `closing`; a second start got 429 `at_capacity`, "The service is restarting"; the running scout finished `done`; resuming restored starts). That proves the mechanism, not your stack or your key: still do the drill.
2. Lower the ceiling and restart: a running scout is interrupted, its reservation still counts. *(Lever 2)*
3. Revoke the key in the dashboard mid-run: the run must end `failed` with the honest sentence, and nothing may keep retrying. *(Lever 3)*
4. `docker compose stop app`; confirm the probe alerts you within its interval. *(Lever 4 + signal 1)*
5. **The chain to replay** (found by the red team, plan 13.2): a hostile seed page that makes scouts fail, plus several visitors holding all run slots from different addresses, plus a shared client address. Confirm that you would have been told, and that lever 1 stops it. If the answer to "would I have been told" is no, signal 3 is not enough: fix before launch.
6. Write the date and what surprised you into `EVIDENCE.md`.

## 5. Before the first live run — go/no-go (all must be true)

Technical (agent-doable, tracked in the plan): [x] Jev hardening and public-mode boot refusals · [x] `_logo` regex bounded · [x] visitor brief/personas screened and fenced · [x] pause switch · [x] sandbox required in public mode · [ ] sandbox proven on **your** host (`DEPLOY.md` step 10): it passed on Ubuntu 24.04.4 and on Debian 13 virtual machines on 2026-10-06, including with Ubuntu's AppArmor userns restriction on, so a failure on your server would be its kernel, not the design · [ ] public stack boots with `public.env.example` and the egress firewall (`DEPLOY.md` step 9), canary dialled (on 2026-10-06 the compose stack booted on Ubuntu 24.04.4 and Debian 13 virtual machines and `sudo ./prove-egress.sh` passed 9 of 9 on both, with a mutation of each rule caught; the firewall was also tested with `ufw`, a Docker restart and a reboot. Run it on **your** server: `backend/deploy/prove-egress.sh`) · [ ] API's DNS name is **DNS only** (not proxied) · [x] keyless smoke test passes on the built image, both legs (2026-10-06, Docker Desktop; re-run on the host's own build, with `SMOKE_HOST` for the public leg).

Founder-only: [ ] OpenAI project, EUR 50 prepaid credit, auto-recharge OFF, monthly limit, key expiry, key restricted to the endpoints used · [ ] passkey MFA on GitHub, Vercel, OpenAI, Cloudflare, mail · [ ] break-glass sheet filled · [ ] user-level `Bash(python -c:*)` / `Bash(node -e:*)` allow rules removed · [ ] SPF `-all` and DMARC `p=reject` (with `rua`) published for `phiuto.com` · [ ] counsel engaged · [ ] TypeSafe terms read, signed or Jev switched off (decision D3: a deliberate, accepted risk until then) · [ ] the drill above done.

The daily ceiling must pass the boot check: with the default EUR 4 scout, **at least EUR 16/day**, or lower the per-scout budget with it (`PHIUTO_BUDGET_EUR=2`, `PHIUTO_MAX_DAILY_SPEND_EUR=8` for a EUR 50 month).

## 6. After the first live run

Reconcile the meter against the real bill (OpenAI usage page, same day): the in-app estimate per scout, the real cost per scout, the difference. Write both numbers into `SLO.DRAFT.md` §3.5. Only then raise the ceiling.
