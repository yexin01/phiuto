# Hand-off: deployment, backups and operations (for the v1.0 session's D1/M5 and the founder)

> **2026-09-29 — hosting decision:** the founder chose Vercel for site and API (`VERCEL-ARCHITECTURE.md`). §1 (compose/Dockerfile) and §2 (VPS backups) describe the **reference VPS deployment** and remain valid for self-hosting; they are not the Vercel deployment. §3 (operator OpenAI key, logs, reset-link rule) and §4 apply to any host.

**From** `phiuto-5a` · **Written** 2026-09-29 · same rules as `HANDOFF-v1-public-mode.md`: re-verify against the tree first; ids point to `internal/AUDIT-2026-09-28.md`; no fix needs a new dependency. Files named are D1's (`backend/deploy/*`, `backend/Dockerfile`, `backend/DEPLOY.md`) unless marked *founder*.

## 1. Compose / Dockerfile

| Item | Ids | Change | Check |
|---|---|---|---|
| Descriptor limit | `infra-fd-exhaustion` (partial/medium) | `ulimits: nofile: {soft: 65536, hard: 65536}` on `app`; note it in DEPLOY.md "Sizing" (newer Docker/containerd default soft limits are low). Body deadlines are code (v1). | `tests/test_deploy.py` reads the compose file: assert the key |
| Self-healing | `availability-no-self-healing-no-alerting` *(unverified)* | Docker ignores health for restarts. Either an in-process watchdog (heartbeat task + daemon thread → SIGTERM, then `os._exit(70)` after 30 s; `tini` exits, `restart: unless-stopped` restarts) or a systemd unit that restarts on failed `/healthz`. Make `healthz` `async def`, add free-disk and one-fd checks. | Stall the loop in a test, assert exit |
| SearXNG hardening | `infra-defence-in-depth-gaps` | `read_only: true` + tmpfs `/tmp`, `/var/cache/searxng`, `memswap_limit` (staging check that the entrypoint does not write `/etc/searxng`). Pin Caddy's edge address (`ipv4_address`) and set `FORWARDED_ALLOW_IPS` to that single address, not the /24; add a test that the two agree. `request_body max_size 1MB` for everything but `/api/documents*`. | `tests/test_deploy.py` |
| Secret sprawl | `infra-register-sync-secret-sprawl` | `register-sync` receives `OPENAI_API_KEY` and `PHIUTO_SECRET` it never uses: set them (and `PHIUTO_SECRET_PREVIOUS`, any other secret in `hosted.env`) to empty strings in its `environment`; fix the comments in compose and `register-sync.py`. | grep test on the compose file |
| Mode guard | `infra-public-deploy-path-missing` | `PHIUTO_MODE: ${PHIUTO_MODE:?set hosted or public}` — never a default; pass `PHIUTO_CLIENT_ORIGIN`, `PHIUTO_MAX_DAILY_SPEND_EUR`, `PHIUTO_ANON_RETENTION_DAYS` with `:?` in public mode; a public leg in `smoke.py`; `public.env.example`. | `smoke.py` offline |
| Browser patching | `infra-chromium-patch-cadence` (partial/high), `supplychain-chromium-download-unverified` | The Chromium in the image is whatever Playwright 1.62.0 shipped and the lock freeze stops it moving. Auditor's option, no lock change: install Debian's `chromium` (receives `trixie-security` on rebuild), point Playwright at it (`executable_path`), keep `playwright install-deps` only for shared libraries. **Needs a live test inside the image**: I have not run it; Scrapling's support for an executable path and the seccomp/sandbox behaviour with the distro build must be checked with `deploy/sandbox-probe.py`. Second best: record a tree checksum per architecture in the Dockerfile and fail the build on mismatch. *Founder*: choose (a) Debian package, (b) a standing monthly reviewed Playwright bump (touches `uv.lock`, hard-stop), (c) accept. | `sandbox-probe.py` + `test_security_browser_env.py` in the image |
| Browser env, verified in image | mine | `scraping._browser_kwargs` now passes an allowlisted environment. Add to `smoke.py`/`sandbox-probe.py` a check that no Chromium process in the container has `OPENAI_API_KEY`/`PHIUTO_SECRET` in `/proc/<pid>/environ` (Linux; my test proved it on macOS only). | container run |
| Fly | `supplychain-fly-builds-working-tree`, `auth-01` | Public mode is **compose-only** (v1 agreed). If Fly stays for hosted: build from `git archive` of a pushed commit, `LABEL org.opencontainers.image.revision`, run the *UNKNOWN ON FLY 6* staging test, fix the "safer failure" wording. | manual |
| SearXNG keys | `supplychain-searxng-keys-in-tracked-file` | Keep `settings.yml` keyless; mount an untracked `/etc/phiuto/searxng-settings.yml` (mode 600) when Brave/Marginalia keys are wanted. | doc |

## 2. Backups, erasure and restore (`infra-backups-erasure-retention`, `gdpr-backups-outlive-anonymous-deletion`, `availability-public-deletions-not-restorable-safely`)

Today backups land **inside** the live volume, are never pruned or encrypted, and are outside erasure and retention; one restore has never been rehearsed.

1. `admin backup` refuses a destination inside `settings.data_dir` when internet-facing; DEPLOY.md gives a host bind-mount recipe (`install -d -m 700 -o 10001 …`).
2. A systemd timer nightly: `admin backup` → client-side encryption (`restic` from Debian, or `gpg --symmetric`) → EU storage → **prune to the shortest retention** (30 days: anonymous scouts). Or exclude public workspaces from backups (disposable, anonymous) — *founder chooses*.
3. Deletion audit rows (`public_run.deleted`, ids only) + `admin reapply-deletions --since <backup time>`; after any restore also re-run `admin erasures` and `sweep_public`.
4. **Rehearse one restore on a staging copy; write RPO/RTO into `SLO.DRAFT.md`.**

## 3. DEPLOY.md content to add

- **Disk encryption is required** (`infra-no-disk-encryption-requirement`): a provider whose block storage and snapshots are documented as encrypted at rest (name it, link the statement), or LUKS2 on the data volume with the passphrase off the server. Replace "whatever the provider gives" in E6 §11 and processor terms Annex A.
- **Operator OpenAI key** (`infra-operator-key-provisioning`, partial/medium): a dedicated OpenAI project for this deployment; EU data residency decided at creation; a **restricted** key (Responses API only); **prepaid credits with auto-recharge off** as the hard monetary backstop (the € ceiling in code is an estimate, not a bill); project budget alert to the founder's mailbox; rotation procedure (issue, deploy, revoke, verify boot); record project id and data-control settings in the sub-processor list.
- **Logs**: state a maximum log age and how it is enforced (`infra-logs-capability-and-retention`); size-based rotation alone keeps ids and URLs indefinitely.
- **Public mode is supported on the compose path only**; rebinding is closed in the app itself since 2026-09-29 (`phiuto/egress.py`: every page fetch, the browser, robots.txt and the spider connect to the address the policy vetted), with the egress firewall as the second layer — the boot tripwire proposed earlier was **not** built; the IPv6 /48 aggregate scope is a checklist item **before any AAAA record exists** (`auth-02`).
- Reset-link rule (`auth-05`): a reset link goes only to the account's registered address, as a new message; `admin reset-link` prints workspace name, member count and last login beside the link.

## 4. Two small code items I noticed for `hosting.py` / `deliver.py` owners

- `ssrf-09`: refuse `PHIUTO_CAPTURE_XHR` and `PHIUTO_DOH` in internet-facing modes (each weakens the render guard).
- `api-07`: the HTML export needs `<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:">` inside the file and `Content-Security-Policy: sandbox; default-src 'none'` on the response; API responses `Cross-Origin-Resource-Policy: same-origin` (or `same-site` if the site and API share a registrable domain).
