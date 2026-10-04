# Running the backend on Vercel — options, security consequences, spikes (DRAFT for decision)

Written 2026-09-29. **Founder chose (2026-09-29): both site and API on Vercel; re-architect the API.** Nothing is built for this yet. Every Vercel fact below comes from Vercel's own documentation as summarised by the project's Vercel skills on that date; items marked **SPIKE** are unverified and must be tried before committing to a design.

## 1. Why the backend cannot move as-is

| Backend assumption (`backend/`) | Vercel Functions/containers | Consequence |
|---|---|---|
| One long-lived process; € gate, run slots, rate limits, live-run handles in memory | Stateless, autoscaled, scale-to-zero, many instances; "never keep sessions, rooms or caches in process memory" | Gates would reset and multiply per instance |
| SQLite files per workspace under `var/ws/` | Filesystem ephemeral; state belongs in a database or Blob | Results, tokens, sweeps must move |
| A run is a background asyncio task (up to 20 min) | A function runs per request; max 800 s (30 min beta, Pro) | A run needs its own compute, or a workflow engine |
| Chromium with seccomp profile and sandbox, egress firewall on the host | No seccomp control; **Secure Compute / static IPs unsupported for container images** | Isolation and egress control must come from elsewhere |
| Secrets in the process environment | Environment visible to code in the function | A compromised parser reaches every secret unless separated |

## 2. Options

| | A. Control plane on Functions + **one Vercel Sandbox per scout** | B. Whole current backend inside one persistent Sandbox behind a Function proxy | C. Full serverless refactor (Postgres, Workflow, Queues) |
|---|---|---|---|
| Idea | Thin Function API (admission, tokens, reads); each scout runs the **existing engine** in its own Firecracker microVM (`persistent:false`, timeout ≈ 25 min), which posts events/results back | Keep FastAPI + SQLite + in-memory gates in one VM (`ports:[8000]`, restart every ≤ 24 h) | Rewrite the engine as durable steps |
| Reuse of today's code | **High**: engine, gateway, provenance, roles-only serializer; replace `tenancy`/`control`/`server` with a control plane | Highest | Lowest |
| Isolation of hostile pages | **Best**: per-scout VM, `networkPolicy`, ephemeral disk, nothing persists | One shared VM for all visitors | Depends on how fetch is done |
| Shared state | Redis (atomic € reservation, buckets, live counts) + Postgres/Blob (results, token hashes) — both Vercel Marketplace | None needed (single process) | Same as A |
| Weak points | New moving parts; per-scout cost and start latency unknown; Sandbox features may be beta | Single VM = single point of failure; sessions end ≤ 24 h and **kill runs**; state is a snapshot at stop, not continuous; the exposed URL is public and unauthenticated | Most work; long calls fit Workflow |
| Fit for anonymous scout | **Good** | Demo only | Good, later |
| Fit for hosted clients with uploads | Good (per-workspace sandbox or same pattern) | Poor | Good |

**Recommendation: A.** It keeps the engine (the valuable, reviewed part), turns Vercel's isolation into the security boundary, and removes the single-process assumptions instead of hoping they survive. B is a demo path, not a product.

## 3. Design sketch for A (security-relevant parts)

- **OpenAI key never enters a sandbox.** The engine calls an **LLM proxy Function** with a per-scout token; the proxy holds the operator key, enforces the per-scout budget and the daily ceiling **before** forwarding (so spend is accounted centrally: fixes crash-fail-open), strips nothing else. **SPIKE:** whether `networkPolicy` can combine an `allow` rule with a credential-brokering `transform` for `api.openai.com` *and* allow arbitrary public sites — if it can, the proxy is optional; if not, the proxy is required.
- **Egress:** `networkPolicy` denying private and link-local ranges (the platform equivalent of `egress-firewall.sh`), public allowed, everything else per policy. **SPIKE:** confirm a `subnets.deny` list works without a domain allow-list, that it blocks the metadata address and the sandbox's own gateway, and that IPv6 is covered. Domain rules are SNI-based (TLS only): raw-IP and non-TLS egress needs the subnet rules.
- **Ingest:** sandbox posts progress and the final result to a control-plane endpoint with a per-scout signed token that can write only that scout's stream; the token is short-lived and useless after the run.
- **No accounts** (founder 2026-09-29): the control plane serves the public scout only; there are no sessions, passwords, uploads or named people to design for.
- **The share token never appears in a URL the platform logs.** Vercel's request logs record paths; today's API takes the token in the path (`/api/public/runs/{token}`). On Vercel, send it in a request header and read the event stream with `fetch()` streaming instead of `EventSource` (which cannot send headers), or verify in writing that path logging can be disabled. **SPIKE 7.**
- **Tokens, gates, buckets:** `token_sha256` rows (Postgres) and Redis counters exactly as designed in `HANDOFF-v1-public-mode.md` (32-hex share token, separate delete secret, per-visitor caps, € reservation with `SET NX`/Lua so it is atomic across instances, TTLs for buckets).
- **Retention:** results stored with a TTL; a Vercel Cron Function sweeps expired rows and Blobs (30 days) and writes deletion audit rows; nothing personal is on a disk that outlives the scout.
- **Chromium:** baked into a custom sandbox image (Vercel Container Registry) pinned by digest, so the browser is patched by rebuilding the image (supersedes the Debian-package choice).
- **Streaming:** reads (SSE or polling) are served by Functions from Redis/Postgres; no function holds the run.
- **Region:** choose an EU region for sandboxes, database, Redis and Blob (GDPR: `SUBPROCESSORS.md` then names Vercel as hosting for both).

## 4. What no longer applies

The compose hardening (read-only root, `cap_drop`, seccomp file, Caddy, `egress-firewall.sh`, `tests/test_deploy.py` expectations, `HANDOFF-deploy.md` §1–§2 for a VPS, `DEPLOY.md` steps) describes the **reference VPS deployment** and stays valid for anyone self-hosting; it is not the Vercel deployment. The engine-level controls (gateway, robots, SSRF address check, grounding, serializer, ReDoS fixes, browser environment allowlist) carry over unchanged because they live in the code that runs inside the sandbox.

## 5. Spikes to run before the founder commits (one afternoon each, no production data)

1. **Egress policy** semantics and the metadata/loopback/gateway blocks (§3).
2. **Cost and latency of one scout**: sandbox create from a custom image, Chromium start, a full offline-fixture run; Hobby/Pro limits (concurrency 10 vs 10,000, session 45 min vs 24 h).
3. **OpenAI proxy**: streaming/background calls through a Function within the duration limit; budget enforcement correctness under concurrent scouts.
4. **Atomic € reservation** in Redis across concurrent Functions (no overshoot under 50 parallel starts).
5. **SSE/poll read path** from the store under reconnects.
6. **Marketplace store residency**: pick EU regions and record them.
7. **Request logging**: what Vercel records for a Function request (path, query, headers), for how long, and whether it can be turned off; decides §3's token transport.

Until spikes 1–3 pass: do not launch the public scout on Vercel, and keep the v1.0 code compatible with both (engine unchanged; control plane behind an interface).
