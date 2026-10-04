# Availability — internal SLO (DRAFT, not a contractual SLA)

> **What can be honestly promised today:** business-hours (CET), best-effort support, restart-tolerant single server, **no contractual uptime, no credits.** The public scout is a free demo with no availability commitment. Do not quote a percentage to a buyer until §3 is built and one restore has been rehearsed.

## 1. Architecture facts that set the ceiling

One application container with SQLite (WAL) per workspace; one process by design (the € gate, run slots, rate limits and live-run handles are in its memory). Runs marked `interrupted` on restart, never `cancelled`; spend of interrupted runs is charged at boot. A run slot cap (`max_runs_global`, 3 by default) exists because each run may start a Chromium (~0.5 GB). Health is `/healthz` (process up) and `/api/health` (admission state). Docker restarts a crashed container but **not an unhealthy one**.

## 2. Proposed internal objectives

| Objective | Target | Measured by |
|---|---|---|
| Availability of `/healthz` | 99.0 % per month (≈ 7 h) | external monitor `[TO FILL: provider = new sub-processor]`, 1-minute probe |
| Scout start succeeds when accepting | 95 % of attempts while `/api/health` says accepting | server counters (to build) |
| RPO (data loss on host failure) | 24 h | nightly encrypted off-host backup |
| RTO (time to serve again) | 4 h | rehearsed restore on a staging copy, time recorded |
| Support | business hours CET, first reply next working day | — |

## 3. To build before any contractual SLA (in order)

1. **External uptime monitor** on `/healthz` and a `/readyz` that opens the control DB and one workspace store, alerting a named human `[TO FILL: on-call]`.
2. **Self-healing**: restart on failed health (systemd watchdog or a compose sidecar); today a wedged app answers 503 forever.
3. **Backups**: nightly `admin backup` to a host path outside the live volume, client-side encrypted (`restic` or `gpg --symmetric`), EU storage, **pruned to ≤ the shortest retention** (30 days for anonymous scouts), erasure and public deletions re-applied after any restore (`HANDOFF-v1-public-mode.md` §6, deletion audit rows).
4. **One rehearsed restore**, time recorded here.
5. **Capacity facts measured, not estimated**: Chromium memory under concurrency, per-run cost and latency — first live run (nothing has been run live).
6. **Provider-failure honesty**: OpenAI 429/quota/timeouts currently end runs as "internal error" or empty results; return a specific "temporarily unavailable" state and stop admitting.
7. **A backend incident runbook** (this folder: `BREACH-RUNBOOK.md` covers personal-data breaches; an outage runbook is still missing).

## 4. What a customer may be told now

"Phiuto runs on a single EU server with nightly backups `[once built]`. We monitor it `[once built]`. Support is best effort during Swedish business hours. There is no uptime guarantee yet; we will publish an SLA when we can measure one."
