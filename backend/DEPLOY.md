# Deploying hosted Phiuto — the operator's guide

This is for the person who runs Phiuto for external clients. It covers one supported shape —
**one Docker host in the EU, four containers** — and one untested alternative (Fly.io).

Design: [`docs/superpowers/specs/2026-09-21-hosted-byok-product-design.md`](../docs/superpowers/specs/2026-09-21-hosted-byok-product-design.md)
(§13 deployment, §5.5 egress, §9 operator CLI). The decision record is **ADR-0011**, listed in
[`docs/adr/README.md`](../docs/adr/README.md). Supply-chain posture:
[`docs/SUPPLY-CHAIN.md`](../docs/SUPPLY-CHAIN.md).

> **Status on 2026-09-22 — read this first.**
> The files in `backend/deploy/` were built and exercised on a workstation (Docker 29.5.3,
> Compose v5.1.4, linux/arm64, Docker Desktop), on **offline fixtures only** — no OpenAI key, no
> live site, no register download. **Nothing here has been deployed to a server, and no client has
> used it.** On 2026-09-22 the hosted server ran end to end inside this compose stack, behind this
> Caddyfile: `/healthz`, sign-up by an `admin invite` link, sessions, a run with its event stream,
> a stop with a run parked at a review pause (it became `interrupted`), an upgrade by `up -d`, and
> every `admin` command including `backup`. `python -m phiuto serve` now runs the refuse-to-boot
> checks itself: with `PHIUTO_MODE=hosted` and `OPENAI_API_KEY`, `OPENAI_BASE_URL` and
> `PHIUTO_STEALTH` set it exited 2 and listed all three (measured before `OPENAI_API_KEY` became
> required, docs/adr/0013 — today it is refused for being ABSENT or malformed, not for being set;
> `OPENAI_BASE_URL` and `PHIUTO_STEALTH` are unchanged). What that pass did **not** exercise — the
> egress rules, a real certificate, a real host — is in
> "[Verified and not verified](#verified-and-not-verified)" at the end, which is the exact list.
>
> Two things block a first real client and are **not engineering**: the written
> legitimate-interest assessment, and a legal read of the processor terms
> ([`docs/legal/`](../docs/legal/README.md), drafts, not legal advice).

## What hosted mode is

`PHIUTO_MODE=local` (the default) is the demo in [`README.md`](README.md): loopback only, no
login, your own key in `backend/.env`. `PHIUTO_MODE=hosted` is the product for external clients.

**The image serves local mode on every address, so local mode refuses a peer that is not
loopback** — 403 `peer_refused`, with a sentence saying what `PHIUTO_ALLOW_LAN=1` is for: a published
port opened from the Docker host itself, at a loopback address. The switch opens local mode to no browser on
another device: it sends an address the host check refuses (421). A program that reaches the port and writes
`Host: localhost` itself does get in, so publish it on `127.0.0.1` only. Measured 2026-09-22: a container with a published port and no `PHIUTO_MODE`
answered 403 from the host on `/` **and on `/healthz`**, because the peer check runs ahead of the
host allow-list. The image's own `HEALTHCHECK` is unaffected (it calls from inside the container),
but an external monitor pointed at a published local-mode port sees 403, not 200. Do not publish
a local-mode port to anything but `127.0.0.1`; for anyone else, run hosted mode.

- Clients sign in. Each client is a **workspace**, and each workspace is a **directory**,
  `/data/ws/<id>`, with its own SQLite database, its own page cache and its own uploads. Accounts,
  sessions, invitations and the global erasure index are in `/data/control.sqlite3`.
- **Every run uses the deployment's own `OPENAI_API_KEY`.** Clients supply no key, and none is taken
  from a browser. Hosted mode **refuses to boot without it** and checks it once at start-up
  ([the decision](../docs/superpowers/specs/2026-09-23-phiuto-key-zero-cost-client-design.md), section 4):
  a key or account that cannot work (refused, out of credit, no access to the models) stops the start,
  while OpenAI being down, out of reach or rate-limiting is logged as a warning and the server starts.
  Set it as a secret (`fly secrets set` / your secrets manager), never written into a committed file. Hosted mode still refuses to boot if any other
  variable the OpenAI SDK reads by itself is set (`OPENAI_BASE_URL`, `OPENAI_ADMIN_KEY`,
  `OPENAI_CUSTOM_HEADERS`, `OPENAI_WEBHOOK_SECRET`,
  `OPENAI_API_TYPE`, `OPENAI_API_VERSION`, `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`,
  `AZURE_OPENAI_AD_TOKEN`, `OPENAI_LOG` — `phiuto/hosting.py`). `OPENAI_LOG` re-routes nothing: at
  `debug` the SDK writes every request's options into the container log, the prompts with it, so
  page text and people's names land where neither an erasure nor the retention sweep reaches.
- **No HTTP proxy variable either** (`HTTPS_PROXY`, `HTTP_PROXY`, `ALL_PROXY` and their lower-case
  spellings): the HTTP library reads them by itself, so one of them would put an endpoint you chose
  inside every client's OpenAI request and every page fetch. Hosted mode refuses to boot with any
  of them set; control egress with the firewall of step 9, which is outside the TLS session.
- Evasion (`PHIUTO_STEALTH`, `PHIUTO_PROXIES`) is unreachable: hosted mode refuses to boot with
  either.
- It is **one process in one container.** Approvals waiting for a client live in that process's
  memory. There is no second instance, no scale-out, no zero-downtime deploy.

What `/data` holds once clients run searches: names, job titles and employer-published work
addresses of real people. Treat the volume, its backups and the host as personal-data systems.

## Where to host it, and why

**Recommendation: a virtual server you control, in an EU data centre, from an EU provider —
4 vCPU / 8 GB RAM, Debian 13, x86-64 or arm64.** Three reasons:

1. **Data at rest stays in the EU**, on a disk you can name. Whether that is *sufficient* for
   your clients is a legal question this guide does not answer.
2. **Chromium's sandbox can be switched on.** Phiuto renders pages chosen by strangers. Chromium's
   own sandbox only starts inside a container if the container gets a custom **seccomp profile**
   and the **`SYS_CHROOT`** capability. Measured here: without the profile Chromium answers
   "sandboxing failed"; without `SYS_CHROOT` it crashes on launch; with both, renderer processes
   run in their own user namespace. Managed platforms that run your image for you (Render,
   Railway) expose neither setting, so there the browser runs **unsandboxed** next to the
   personal data. On your own Docker host it is four lines in `docker-compose.yml`.
3. **You control the network and the stop signal**: the egress rules of §5.5 need a host
   firewall, and only you can decide to wait for a quiet moment before a deploy.

**Debian or Ubuntu.** Reason 2 is the point of hosting it yourself, and Ubuntu 24.04 put a question mark
behind it. Its release notes (read 2026-09-21, <https://documentation.ubuntu.com/release-notes/24.04/>): "the
Ubuntu kernel now restricts the use of unprivileged user namespaces. This affects all programs on the system that
are unprivileged and unconfined" — through AppArmor and the sysctl `kernel.apparmor_restrict_unprivileged_userns`.
Ubuntu's announcement (<https://ubuntu.com/blog/ubuntu-23-10-restricted-unprivileged-user-namespaces>) names the
two ways in: a `userns,` rule in the program's AppArmor profile, or `CAP_SYS_ADMIN`. An unprivileged user namespace
is exactly what Chromium's sandbox is built on, and the app container has no `CAP_SYS_ADMIN` and runs under Docker's
`docker-default` profile. **Measured 2026-10-06:** on Ubuntu 24.04.4 LTS (kernel 6.8.0-134-generic, arm64, Docker
29.8.2 from Docker's repository) with that sysctl at its default `1`, the app container, started by the compose file
as written, passed `sandbox-probe.py` (`SANDBOX PROBE OK`, 6 of 12 Chromium processes in their own user namespace, no
`--no-sandbox`) and the kernel log held no AppArmor denial: **no extra profile is needed there.** **Debian 13** (trixie, kernel 6.12.95+deb13-cloud-arm64, `kernel.unprivileged_userns_clone = 1`, no AppArmor restriction) passed the same probe the same way, so on this evidence the two are equal choices.
Both were virtual machines on an Apple Silicon Mac (arm64), not a hosting provider: your provider's kernel flavour
and an x86-64 build are what is left, so [step 10](#10-prove-the-chromium-sandbox-on-this-host) stays the gate on the
server you really use.

The price is that you operate it: OS patches, the firewall, backups, monitoring. If that is not
acceptable, see "[The managed alternative](#the-managed-alternative-flyio--untested)" and read
what you give up.

## What is in `backend/deploy/`

| File | What it is |
|---|---|
| `../Dockerfile`, `../Dockerfile.dockerignore` | The image. Multi-stage, base images pinned by digest, wheels only from `uv.lock`, Chromium, `tini` as PID 1, uid 10001. The ignore file is an allow-list: `.env`, `var/` and `.venv` cannot enter the build. It is not named `.dockerignore` because the repo's commit guard refuses new dotfiles. |
| `docker-compose.yml` | `app` + `caddy` + `searxng` + `register-sync`. Only Caddy publishes ports, on IPv4 only. |
| `Caddyfile` | TLS, HSTS, plain reverse proxy, no access log, client data stripped from Caddy's error log. |
| `seccomp-chromium.json` | Playwright's seccomp profile — see "[Provenance](#provenance-of-pinned-artefacts)". |
| `hosted.env.example` | Every setting the app reads, with the ones the boot checks refuse. |
| `compose.env.example` | The four values compose itself needs: domain, ACME e-mail, SearXNG secret, the path of the app's settings file. |
| `egress-firewall.sh`, `phiuto-egress.service` | Host firewall rules that drop container traffic to private address space (keeping DNS alive where the host's resolver is itself private) and let the sync sidecar speak HTTPS and DNS only; and the systemd unit that re-applies them at boot. |
| `register-sync.py` | The loop of the `register-sync` service: builds Sweden's company-register index at first start, refreshes it weekly. Baked into the image. See "[Scheduled jobs](#scheduled-jobs)". |
| `smoke.py` | Keyless, network-less end-to-end test of an image. |
| `sandbox-probe.py` | Proves, on *your* host, that Chromium's sandbox is really on. |
| `firewall-flow-test.sh` | Rehearses `egress-firewall.sh` packet by packet inside one throwaway container, no server needed (27 checks). |
| `prove-egress.sh` | Step 9's three proofs, run for you on the host: PASS or FAIL, exit status 0 only if all pass. Run it as root after `docker compose up -d` and the firewall. |
| `fly.toml` | The managed alternative. Untested. |

## Step by step on a fresh Debian / Ubuntu server

Commands run as root unless they say otherwise. `app.example.com` stands for your host name.

### 1. The server

Create the server in an EU region. Log in with an SSH key, switch password login off, apply
updates (`apt update && apt full-upgrade`), enable unattended security updates. Nothing else
should run on this host: the firewall rules below assume it.

### 2. Docker — from Docker's apt repository, not from an installer script

Never pipe an installer into a shell on this host. Docker's own documentation says its
convenience script "isn't recommended for production environments". The repository route, as
read on 2026-09-21 at <https://docs.docker.com/engine/install/debian/> (for Ubuntu replace
`debian` with `ubuntu` twice and use `${UBUNTU_CODENAME:-$VERSION_CODENAME}` —
<https://docs.docker.com/engine/install/ubuntu/>):

```bash
apt update && apt install ca-certificates curl
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc   # to a FILE
chmod a+r /etc/apt/keyrings/docker.asc
tee /etc/apt/sources.list.d/docker.sources <<EOF
Types: deb
URIs: https://download.docker.com/linux/debian
Suites: $(. /etc/os-release && echo "$VERSION_CODENAME")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF
apt update
apt install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

On a brand-new cloud image the first minutes can hold the apt lock: `E: Could not get lock
/var/lib/apt/lists/lock ... held by process ... (apt-get)` is cloud-init still installing. It hit both
rehearsal runs of 2026-10-06; wait with `cloud-init status --wait` and run the commands again. Docker's
repository served 29.8.2 and Compose v5.6.0 for Debian 13 ("trixie") and Ubuntu 24.04 ("noble") that day.

Your distribution's own Docker packages also work **if** they bring Compose v2 and Buildx: the
Dockerfile needs BuildKit (`RUN --mount`, `Dockerfile.dockerignore`). Package names differ per
release and were not checked here.

Do not add anyone to the `docker` group who should not be root: membership is root-equivalent,
and `docker inspect` shows `PHIUTO_SECRET`.

### 3. Host firewall: 22, 80 and 443 in — nothing else

```bash
apt install ufw
ufw default deny incoming && ufw default allow outgoing
ufw allow 22/tcp          # or your SSH port; better: only from your own address
ufw allow 80/tcp          # ACME HTTP-01 and the redirect to https
ufw allow 443/tcp
ufw enable
```

Know the limit: **ports that Docker publishes bypass ufw** (Docker's install page says so). That
is harmless here only because the compose file publishes exactly 80 and 443. It is the reason
you must **never add `ports:` to `app` or `searxng`** — ufw would not save you. If your provider
has a network firewall in front of the server, set the same three ports there as well; it is
the only layer Docker cannot reach. ufw and the egress script below were tested together on 2026-10-06 (Ubuntu 24.04, `ufw` allowing only 22, 80 and 443, the unit applied): `DOCKER-USER` kept its rules and every proof of step 9 still passed.

### 4. The code

```bash
install -d -m 0755 /opt/phiuto && cd /opt/phiuto
git clone <your remote> .            # a read-only deploy key is enough
git config core.hooksPath .githooks  # arms the repo's commit guard, as after any clone
cd backend/deploy
```

### 5. DNS

Point an **A** record for `app.example.com` at the server and wait until it resolves. Caddy asks
for the certificate the moment it starts; if DNS is not there yet it fails, and the certificate
authority rate-limits repeated failures.

**Do not add an AAAA record.** This deployment serves IPv4 only, on purpose: the compose
networks are IPv4-only and Caddy's ports are published on `0.0.0.0` only. Published without a
host address, Docker would bind `[::]` too, and — Docker's port-publishing page, read
2026-09-21 — "Ports on the host's IPv6 addresses will map to the container's IPv4 address if no
host IP is given in a port mapping, the bridge network is IPv4-only, and `--userland-proxy=true`
(default)". A userland proxy connects onward from its own address, so Caddy would see every
IPv6 visitor as the bridge gateway `172.28.0.1` (reasoning, not measured): one shared bucket for
every per-IP rate limit — five sign-ins a minute for all IPv6 users together — and a
meaningless client address in anything recorded. With an AAAA record and IPv4-only publishing,
IPv6-preferring clients would instead find nothing listening. Serving IPv6 properly is separate
work that is **not done and not tested**: `enable_ipv6` and IPv6 subnets on the compose networks,
the two ports published on `[::]` as well, `PHIUTO_SUBNETS6` for the egress script,
`FORWARDED_ALLOW_IPS` extended, and a test of the client address the app then sees.

**The record must be "DNS only", not proxied.** At a DNS provider that offers a proxy in front of the record (Cloudflare's
orange cloud, any CDN), Caddy would see the proxy's address for every visitor. The app then either puts every visitor in
one rate-limit bucket (the daily ceiling and the per-visitor share become one visitor's), or — if an operator "fixed" that
by trusting a client-address header — keys buckets by a value a visitor can forge (security plan RT-02, 2026-10-05).
`phiuto.com`'s nameservers are Cloudflare's: set the API's name (`api.…`) to *DNS only*. Check from outside, once the stack
is up: two requests from two different networks must be told apart, e.g. open the scout from a phone on mobile data and
from the office, start nothing, and read the refusal counters (or `docker compose logs app`); a proxied record shows one
address for both.

### 6. Configuration — two files, neither in git

```bash
cp compose.env.example .env && chmod 600 .env
install -D -m 600 hosted.env.example /etc/phiuto/hosted.env
```

- **`deploy/.env`** — what compose needs, all four required: `PHIUTO_DOMAIN=app.example.com`,
  `PHIUTO_ACME_EMAIL`, `SEARXNG_SECRET` (`openssl rand -hex 32`), and
  `PHIUTO_ENV_FILE=/etc/phiuto/hosted.env`. The name `.env` is covered by the repo's
  `.gitignore` and refused by its commit guard.
- **`/etc/phiuto/hosted.env`** — what the app and the `register-sync` service read. Set
  **`PHIUTO_SECRET`** (`python3 -c 'import secrets; print(secrets.token_urlsafe(48))'`),
  **`PHIUTO_CONTACT_URL`** (a page that says who runs this crawler and how to object — it goes
  into the User-Agent of every request made for a client), **`PHIUTO_CONTACT`** (the contact
  in the User-Agent sent to the open company registers, Wikidata and, weekly, the Swedish
  dataset host — usually the same value) and **`PHIUTO_USER_AGENT`**. The last one matters for
  the register sync: a client's run replaces the built-in demo User-Agent by itself, the sync does
  not. Checked in the image on 2026-09-22 — without `PHIUTO_USER_AGENT` a run's page fetches say
  `Phiuto/0.1.0 (+<PHIUTO_CONTACT_URL>; respects robots.txt)`, but the register sync says
  `PhiutoDemo/0.1 (open-data client; <PHIUTO_CONTACT>)`. Also set **`PHIUTO_TERMS_URL`** and
  **`PHIUTO_PRIVACY_URL`** (`https://` only, refused otherwise): the sign-up screen links them
  beside "I accept"; unset, a client accepts terms it cannot open from the page. **Those two are
  required at boot** — a live hosted server refuses to start without them, and only the keyless
  fixture demo (`PHIUTO_OFFLINE=1`) may omit them. `PHIUTO_USER_AGENT` and `PHIUTO_CONTACT` are not
  enforced at boot; treat them as required before the first real run.
  Everything else has a default (a limit set to something that is not a number above 0 stops the
  start, with its name); the file explains each — among them
  `PHIUTO_SESSION_DAYS` (14, sliding expiry) and `PHIUTO_SESSION_MAX_DAYS` (90, the absolute
  lifetime, at most 3650), `PHIUTO_SECRET_PREVIOUS` (only while rotating the secret, below), and
  `PHIUTO_CLIENT_IP_HEADER`, which must stay **unset** behind this Caddy: Caddy forwards request
  headers it does not set itself, so a header named there would be one the client chooses. Unset,
  the app ignored a forged `Fly-Client-IP` (measured 2026-09-22 — "[Verified](#verified-and-not-verified)").
  **It lives outside the checkout, and the compose file has no default path for it, on
  purpose:** a file named `deploy/hosted.env` is not refused by the repo's commit guard — only
  ignored by its `.gitignore` (`backend/deploy/*.env`), which `git add -f` overrides — and
  `PHIUTO_SECRET` has no shape a secret scanner recognises.

**Keep a copy of `PHIUTO_SECRET` somewhere that is not this server** (a password manager). A
restored backup is only half restored without it — see "[Rotating `PHIUTO_SECRET`](#rotating-phiuto_secret)".

**Set `OPENAI_API_KEY` here, as a secret — never inside the checkout.** Hosted mode now refuses to
boot WITHOUT it: every run spends Phiuto's own key (docs/adr/0013), checked once at start-up
alongside every other refuse-to-boot check. Hosted mode still refuses to boot if it sees any of the
OTHER SDK variables listed under "[What hosted mode is](#what-hosted-mode-is)".

**Do not set `HTTPS_PROXY`, `HTTP_PROXY` or `ALL_PROXY` either**, in any case. The HTTP library
reads them from the environment by itself, so one of them puts an endpoint you chose inside every
client's OpenAI request and every page fetch. Hosted mode refuses to boot with any of them set.
Egress is controlled at the network layer instead ([step 9](#9-egress-firewall--the-network-layer-half-of-the-ssrf-defence)),
which does not sit inside the TLS session.

Compose sets these itself, so leave them out of `hosted.env`: `PHIUTO_MODE` (`hosted` unless `deploy/.env` sets `PHIUTO_MODE=public` for the no-login scout, see `deploy/public.env.example`),
`PHIUTO_PUBLIC_URL=https://$PHIUTO_DOMAIN`, `PHIUTO_DATA_DIR=/data`, `PHIUTO_REGISTER_DIR=/data`,
`PHIUTO_CHROMIUM_SANDBOX=1`, `PHIUTO_SEARXNG_URL=http://searxng:8080`,
`FORWARDED_ALLOW_IPS=172.28.0.0/24`.

**The backup directory — once, on the host, before the first `up`.** `admin backup` refuses every
directory inside the data volume (a copy there dies with the volume and outlives the retention you
promise), so the compose file mounts a host directory at `/backups` in the app container:
`/var/backups/phiuto` unless `PHIUTO_BACKUP_DIR` in `deploy/.env` names another. Create it yourself,
owned by the container's user and closed to everyone else — ideally on another disk than
Docker's volumes:

```bash
install -d -m 0700 -o 10001 -g 10001 /var/backups/phiuto     # or the PHIUTO_BACKUP_DIR you set
```

Left to Docker, the directory is created owned by root and every backup fails on it. It holds
personal data, as the volume does ("[Backups](#backups)").

Before going live, read the top of [`searxng/settings.yml`](searxng/settings.yml): which upstream
search engines are switched on is a recorded decision (ADR-0010), and the default profile is thin.

### 7. Build, then smoke-test the image — no key, no network

```bash
docker compose build app
cd .. && docker run -d --rm --name phiuto-smoke --network none -e PHIUTO_OFFLINE=1 \
    --read-only --tmpfs /tmp --tmpfs /home/phiuto:uid=10001,gid=10001,mode=0700 phiuto-app
docker exec -i phiuto-smoke python - < deploy/smoke.py ; echo "exit=$?"
docker stop phiuto-smoke && cd deploy
```

`--network none` is the point: the container cannot reach anything. `PHIUTO_OFFLINE=1` serves a
synthetic web and canned model answers from the fixtures baked into the image; every company
and person in them is invented. Expect `SMOKE TEST OK` and exit 0 (2026-09-22: 8 leads, 4
rejected, the whole `docker exec` in 2.3 s). It proves the image starts,
writes its database and completes a run. It proves nothing about live sites, the OpenAI key,
speed or cost. Never set `PHIUTO_OFFLINE` on the production service.

**The public image has a second leg.** With `PHIUTO_MODE=public` the same script runs the public checks (no docs,
no operator facts, CSRF header, one whole scout, deleted with its secret). A public server answers 421 to any Host
but its own, and inside the container the script reaches it as `127.0.0.1`, so name the host:
`docker exec -e SMOKE_HOST=<the host of PHIUTO_PUBLIC_URL> -i phiuto-smoke python - < deploy/smoke.py`. Without it the
script stops at once and says so. Measured 2026-10-06 on Docker Desktop (kernel 7.0.12-linuxkit, arm64) with the
compose file's hardening flags (`--cap-drop ALL --cap-add SYS_CHROOT`, the committed seccomp profile, `--read-only`,
`--network none`): both legs `SMOKE TEST OK`, and `sandbox-probe.py` `SANDBOX PROBE OK` (6 of 12 Chromium processes in
another user namespace, no `--no-sandbox`). That is a Linux kernel in a VM, not your server: step 10 is still yours.

### 8. Preflight, then start it

```bash
# The refuse-to-boot checks, run by hand against the environment the app will get:
docker compose run --rm --no-deps app python -c \
  "from phiuto.hosting import load_hosting; load_hosting(); print('hosted configuration OK')"

docker compose up -d
docker compose ps                 # app must become "healthy"; caddy starts only after that
docker compose logs register-sync # first start: "the index does not exist yet — first sync"
curl -s https://app.example.com/healthz          # {"ok":true}
# GET, not HEAD: the app routes only GET on "/", so `curl -I` answers 405 (measured 2026-09-22).
curl -sD - -o /dev/null https://app.example.com/ | head -16   # 200, and the WHOLE security header set
# 16, not 8: the response carries 14 header lines, and strict-transport-security, x-content-type-options,
# referrer-policy and permissions-policy are all below line 8 (measured 2026-09-22). A shorter window
# shows a 200 and two headers and hides exactly the header whose absence this check exists to catch.
```

The preflight must print `hosted configuration OK`. It raises `HostingConfigError` with
**every** problem listed: a missing or short `PHIUTO_SECRET`, a public URL that is not
`https://`, a missing or malformed `OPENAI_API_KEY`, another OpenAI SDK variable present, an HTTP proxy variable,
`PHIUTO_STEALTH` or `PHIUTO_PROXIES`, an unknown `PHIUTO_SIGNUP`, a missing or non-`https://`
`PHIUTO_TERMS_URL` / `PHIUTO_PRIVACY_URL`. Run it again after every change to `hosted.env`.

**Read the last lines, not the exit code.** This one-liner lets the exception out, so a bad
environment exits **1** and prints a Python traceback whose final lines are the list of problems
(measured 2026-09-22). `python -m phiuto serve` — what the container actually runs — exits **2**
and prints the list on its own, with no traceback.

`python -m phiuto serve` runs the same checks before it listens, so a bad file no longer starts a
service — the preflight is the quicker way to read the reasons. Measured on 2026-09-22: the image
started with `PHIUTO_MODE=hosted` plus `OPENAI_API_KEY`, `OPENAI_BASE_URL` and `PHIUTO_STEALTH`
exited 2 after 1.3 s and named all three (the key's value was not printed) — measured before
`OPENAI_API_KEY` became required (docs/adr/0013): today it is `OPENAI_BASE_URL` and `PHIUTO_STEALTH`
that this combination would be named for, since a set `OPENAI_API_KEY` is no longer a problem. An
`http://` public
URL, a short secret, `PHIUTO_SIGNUP=anyone` and an `http://` terms URL were refused together. With
`PHIUTO_STEALTH=1` in the settings file, `docker compose up -d` exited 1 within 3 s ("dependency
failed to start: container … is unhealthy"): `app` restarting with exit 2 and the reasons in
`docker compose logs app`, `caddy` created but never started — so nothing answers on 443, not
even a 503. With a good file the preflight printed OK and exited 0.

`register-sync` downloads Sweden's company register on its first start (about 71 MB) and turns
`healthy` once the index exists — see "[Scheduled jobs](#scheduled-jobs)".

If every request answers **503**: Caddy proxies only while `GET /healthz` on the app succeeds,
and `/healthz` answers 503 when the app cannot read its control database (`server.py`; not
provoked in any test here). Look at `docker compose
ps` and `docker compose logs app`. The image's own `HEALTHCHECK` probes the same route and nothing
else; measured on 2026-09-22 it turned `healthy` about 5 s after the container started.

If `up` stops on the **SearXNG image** (registry down, a pinned tag withdrawn): the site does not
need SearXNG — without it a run falls through to the next discovery tier — but Compose does not
know that. Measured with Compose v5.1.4: when that image cannot be created, `docker compose up
-d` starts nothing, whether the dependency is marked `required: false` or removed altogether.
Bring the rest up with `docker compose up -d --no-deps app caddy register-sync`, and fix the
pin afterwards.

### 9. Egress firewall — the network-layer half of the SSRF defence

The app fetches URLs that clients and third-party pages choose. Its gateway refuses private,
loopback and link-local addresses, and — since 2026-09-29 — pins every page fetch, the browser, robots.txt
and the site crawler to the address it checked (`phiuto/egress.py`: one lookup per name, every answer must be
public, the connection goes to exactly that answer), so **DNS rebinding** (a name that resolves to a public
address when checked and to `169.254.169.254` when fetched) is closed in the app. What that does not cover is
the process's other connections (the fixed OpenAI and register hosts) and anything that bypasses the app
altogether, and a bug in the app is not a reason to lose the network layer, so `egress-firewall.sh` stays as the
second layer underneath: packets **from Phiuto's
three compose subnets** to RFC 1918, `169.254.0.0/16` (cloud metadata), `127.0.0.0/8`,
`100.64.0.0/10`, `0.0.0.0/8`, `192.0.0.0/24`, `198.18.0.0/15` and `224.0.0.0/3` (and the matching IPv6 ranges) are dropped in Docker's `DOCKER-USER` chain. Traffic between Phiuto's own
containers and replies to allowed connections pass. From the `sync` subnet (the register
sidecar) only tcp/443 and DNS get out at all. It only drops or returns — it cannot open anything.

**DNS is the one exception, and it stays, but it is not what keeps names resolving by default.** The script
reads the host's resolvers (`/etc/resolv.conf`, systemd-resolved's `/run/systemd/resolve/resolv.conf`, the `dns`
list of `/etc/docker/daemon.json`, `PHIUTO_DNS`) and, for each one inside a blocked range, lets **udp/53 and tcp/53
to that one address** through, and prints it. Port 80 on `169.254.169.254` stays dropped even where that address is
the resolver. Why it exists was first read from moby's `resolver.go` and measured with an explicit `--dns` on
2026-09-21 (the embedded resolver's forwarding sockets had the container's address as source, so the query is
forwarded traffic and goes through `DOCKER-USER`). **A second measurement on 2026-10-06 corrects how far that
reaches** (Ubuntu 24.04.4, Docker 29.8.2; `docker-compose.yml` sets no `dns:`): with Docker's default resolver
(`127.0.0.11`) the queries to the host's upstream resolver left from the **host's** address (`tcpdump` saw only the
host's address, on its own interface, and nothing on any docker or veth interface), so they never pass
`DOCKER-USER`. With the exception deleted names kept resolving, both behind the stock systemd-resolved stub (a host
loopback) and with a private, non-loopback resolver (`192.168.5.2`). The case that does break is the one the first
measurement saw: a container started with the private resolver set explicitly (what a compose `dns:` does) failed to
resolve after 8 s without the exception and answered at once with it. So keep the exception: a `dns:` line, or a
Docker version that forwards from the container, brings the failure back, and `prove-egress.sh` check 1b tests
exactly that case. If a compose service gets its own `dns:`, name those addresses in `PHIUTO_DNS`. Other Docker
versions were not tested.

```bash
./egress-firewall.sh --dry-run        # read what it will do
install -m 0755 -o root -g root egress-firewall.sh /usr/local/sbin/phiuto-egress-firewall
install -m 0644 -o root -g root phiuto-egress.service /etc/systemd/system/phiuto-egress.service
systemctl daemon-reload && systemctl enable --now phiuto-egress.service
systemctl status phiuto-egress.service     # exit status 3 = it printed a WARNING: read it
```

Run it **after** the first `docker compose up`: it cross-checks its subnets against the real
networks and warns if they differ. Read its "This host's DNS resolvers" lines. iptables rules
live in memory; the unit re-applies them after every Docker start — which is also when a changed
resolver is picked up; after a network change, run `systemctl restart phiuto-egress` yourself.
Then **prove it on your host**. The script has now run on two real hosts ("Verified and not verified"), but yours is the one that counts. `sudo ./prove-egress.sh` does all of this and a little more, prints PASS or FAIL for each check and exits non-zero on any failure; by hand, the three proofs are, all three:

```bash
# 1. Names still resolve — in EVERY container. This is the proof that fails if the DNS exception
#    is missing, and a broken resolver takes the whole service down, not one feature.
docker compose exec app python -c "import socket; print(socket.getaddrinfo('example.org', 443)[0][4])"
docker compose exec caddy nslookup example.org
docker compose exec searxng python3 -c "import socket; print(socket.getaddrinfo('example.org', 443)[0][4])"
docker compose exec register-sync python -c "import socket; print(socket.getaddrinfo('example.org', 443)[0][4])"

# 2. The metadata address is dropped BY THE RULE. A timeout alone proves nothing: on a host
#    with no metadata service it times out with or without the firewall. The packet counter
#    (first column) of the 169.254.0.0/16 DROP line must be HIGHER after the attempt than before.
iptables -nvxL PHIUTO-EGRESS | grep -F '169.254.0.0/16'
docker compose exec app python -c "import socket; socket.create_connection(('169.254.169.254', 80), 3)"   # must time out
iptables -nvxL PHIUTO-EGRESS | grep -F '169.254.0.0/16'

# 3. The public internet still answers:
docker compose exec app python -c "import socket; socket.create_connection(('1.1.1.1', 443), 5); print('ok')"
```

**Rehearse it first, without a server.** `firewall-flow-test.sh` (its header has the one `docker run` command) builds the
compose subnets, a control subnet, a fake metadata address, a private resolver and a public address as network namespaces
inside one container, proves every path works with no firewall, applies the real script and then checks the three proofs
above, plus RFC 1918, the sync subnet's tcp/443-and-DNS rule, "port 80 on the metadata address stays dropped even where it is
the resolver", and `--remove`. Measured 2026-10-06 on Docker Desktop (kernel 7.0.12-linuxkit, `iptables` 1.8.11 nf_tables), on
the image `Dockerfile` pins: **27 passed, 0 failed**, including a mutation (delete the DNS exception and DNS must fail) and a
control (the same metadata address is reachable from a subnet the firewall does not name). It does not replace the three
proofs on your host: Docker's own chains, your resolver, IPv6 and your distribution's iptables backend are not in it.

**A fuller rehearsal on a real distribution, still without a server.** Lima (`brew install lima`) boots Ubuntu 24.04 or
Debian 13 with no host directory mounted: `limactl start --name=rehearse --tty=false --vm-type=vz --cpus=4 --memory=6
--disk=40 --mount-none --containerd=none template:ubuntu-24.04` (`template:debian-13` for Debian). Put `backend/` in
with a `tar` stream over `limactl shell` or `limactl copy`, then follow steps 2 and 6 to 10 as written (dummy values and
`PHIUTO_OFFLINE=1`; generate the key-shaped value at run time so that no file holds one) and finish with `sudo
./prove-egress.sh`. That is how the 2026-10-06 runs in "Verified and not verified" were made. Two traps: run a
multi-line script inside the VM as a **file** (`limactl copy`, then `limactl shell NAME sudo bash /path`): piped into
`bash -s` its own stdin is eaten by `docker compose exec`; and `/tmp` is cleared by a reboot. Delete the VM with
`limactl delete -f rehearse` when you are done.

With Docker's default resolver proof 1 is passed by the host's own address and says nothing about the exception (see
above); `prove-egress.sh` adds check 1b for that, when this host's resolver is a private address.

If proof 1 fails, do not reach for `--remove` — that takes the SSRF control away. Look at the
script's resolver lines, put the address the containers really use into `PHIUTO_DNS`
(`Environment=PHIUTO_DNS=…` in the unit file), and run it again.

If you change the subnets in `docker-compose.yml`, change them everywhere: `FORWARDED_ALLOW_IPS`
in the compose file (the `edge` subnet), and for the script `PHIUTO_SUBNETS` (all three) and
`PHIUTO_HTTPS_ONLY_SUBNETS` (the `sync` subnet) — as `Environment=` lines in the unit file.

### 10. Prove the Chromium sandbox on this host

```bash
docker compose exec -T app python - < sandbox-probe.py ; echo "exit=$?"
```

Expect `SANDBOX PROBE OK`. The sandbox depends on the host kernel as well as on the compose
file. It passed on Ubuntu 24.04.4 and on Debian 13 (arm64 virtual machines, 2026-10-06: see "Verified and not verified"); your provider's kernel is the remaining variable. If Chromium answers "sandboxing
failed" although the compose file is untouched, look at the host, in this order:

- `sysctl kernel.apparmor_restrict_unprivileged_userns` — `1` on Ubuntu 24.04 by default
  ("[Where to host it](#where-to-host-it-and-why)"). Then the question is whether Docker's
  `docker-default` AppArmor profile lets the container create a user namespace: `dmesg | grep -i
  apparmor` shows a denial if it does not. The fix, if that is the cause, is an AppArmor profile
  for this one container that allows `userns` — not switching the restriction off for the host.
  Not needed on Ubuntu 24.04.4 (the probe passed with the sysctl at `1` and no denial in the log, 2026-10-06), so
  nobody has written that profile; if another kernel or Docker version does show the denial, that is the fix to write.
- `sysctl kernel.unprivileged_userns_clone` (Debian-family kernels) and
  `sysctl user.max_user_namespaces` — `0` in either switches unprivileged user namespaces off.
  (These two names, and the `dmesg` hint above, are from memory — not checked today.)

Do not quietly set `PHIUTO_CHROMIUM_SANDBOX=0`: running hostile pages in an unsandboxed browser
next to personal data is a decision — make it on purpose and record it.

### 11. The first client

Sign-up is by invitation (`PHIUTO_SIGNUP=invite`, the default). **Phiuto never sends e-mail** —
you deliver the link yourself, over a channel you trust: until it is used, it is a credential.

```bash
docker compose exec app python -m phiuto admin invite --name "Acme AB"
# Invitation created. It works once, for 168 hours, and creates the workspace "Acme AB".
# Send this link to the client yourself — Phiuto sends no e-mail:
# https://app.example.com/#/join/<token>
```

Measured on 2026-09-22 through Caddy: the link signed an account up (the answer set
`__Host-phiuto_session`, `HttpOnly; Secure; SameSite=lax; Path=/; Max-Age=1209600`), and a
second sign-up with the same link was refused with 400 `invite_invalid`. `admin workspaces
--users` then listed the workspace, its accepted terms version and the address.

The client opens it, chooses a password, accepts the terms and types their website. They are asked
for no OpenAI key: every run spends the deployment's `OPENAI_API_KEY`, so give that key its own OpenAI
project with a hard spend limit and an expiry date.

## Scheduled jobs

| What | Who runs it | When |
|---|---|---|
| **The Swedish company register** (below) | the `register-sync` service in the compose file | at first start, then every 7 days |
| The annual-report directory (below) | the same service, as a second step | at first start, then every 7 days |
| Backups — `admin backup` | **you**: a systemd timer or cron on the host ("[Backups](#backups)") | your RPO |
| Retention sweep | the app itself in hosted mode, at boot and every 24 h (`server.py`); `admin sweep` on demand | — |
| Egress rules | `phiuto-egress.service`, after every Docker start | — |
| Certificate renewal | Caddy | — |
| Base-image digest bumps | **you** — nothing reminds you (residual risk 3) | monthly is a reasonable start |

### The Swedish company register — built once, refreshed weekly

Sweden's tier of the free discovery ladder ([`docs/adr/0012`](../docs/adr/0012-sweden-first-bulk-register-job-ads-linkedin-via-search.md),
[`searxng/README.md`](searxng/README.md) "Tier 0") is not an API. It is a local index,
`/data/register_se.sqlite3`, built by `python -m phiuto.registers_se` from the free SCB /
Bolagsverket bulk file: about 71 MB to download, about 100 MB on the volume, under a minute to
build (that session's measurement; not repeated here). Only trading limited companies are
written — organisation number, name, town, registration date, industry codes. **Sole traders and
companies that opted out of advertising are never written to disk**, and the raw download is
deleted.

- **Why it must be scheduled.** Until the index exists the Swedish tier reports itself
  unavailable. Once it exists it goes stale: a stale index misses new companies and — worse —
  **new advertising opt-outs**. ADR-0012 records honouring that block as a condition of using
  SCB's register for a lead list, so "built once and forgotten" is not a harmless state.
- **How it is scheduled.** The `register-sync` service runs `deploy/register-sync.py` (baked
  into the image): it syncs when the index is missing or 7 days old — so a restarted container
  does not download again — and after a failure it waits 1 h, then 2, 4, 8, 16, at most 24 h.
  A failed sync never replaces the old index. No host cron, no timer, no new dependency.
  `PHIUTO_REGISTER_SYNC_DAYS` changes the interval (never below 1); `PHIUTO_REGISTERS=0` makes
  the service idle.
- **What it runs as.** The app image, uid 10001, the same `/data` volume, read-only root
  filesystem, every capability dropped, no published port, a network of its own from which the
  egress rules let out only tcp/443 and DNS. That is a port filter: it cannot name the dataset
  host. "One fixed `https://` URL, no redirects followed, size capped" is a property of
  `phiuto/registers_se.py`. The download is verified by TLS and by nothing else — there is no
  signature or checksum to check it against (residual risk 11).
- **It is shared, not tenant data.** One copy at the top of `/data`
  (`PHIUTO_REGISTER_DIR=/data`, set by the compose file for both services) however many
  workspaces there are. It is **not part of `admin backup`** and need not be: after a restore
  onto an empty volume the service rebuilds it at its next start.
- **The raw file is the sensitive part.** Per `phiuto/registers_se.py` it holds every sole
  trader in Sweden — people, whose identity number in that file is a personal identity number.
  The sync deletes it; a kill at the wrong moment would skip that, so the loop
  also removes it (and a half-built index) at start and after every attempt. Tested with a
  stand-in for the download.

```bash
docker compose ps register-sync                  # healthy = an index exists and is at most 9 days old
docker compose logs --tail 20 register-sync      # dates and counts only: no company, no person
docker compose exec register-sync python /app/deploy/register-sync.py --check
docker compose exec register-sync python /app/deploy/register-sync.py --once    # refresh now
```

`unhealthy` means no index, or one older than 9 days: opt-outs are being missed. Put it in your
monitoring beside `/healthz`. Keep about 300 MB free on the volume for a refresh: the download
and the new index exist beside the old index until the swap.

There is **no dry-run mode**: any argument other than `--check`, `--once` or `--once-filings` prints the script's
own description and exits 64 without syncing (`--help` measured so on 2026-09-22). `--once` is a
real sync.

**Not run:** the real download, from this service or anywhere in this deployment work. The
schedule, the back-off, the clean-up, the lock and the health check were exercised with the
container's network switched off; the rules that let it out were exercised with stand-in
addresses. In the 2026-09-22 stack it ran with `PHIUTO_OFFLINE=1` from the settings file, on a
network with no way out: it logged "PHIUTO_OFFLINE is set … Nothing to sync; idling", `--check`
answered `ok` with exit 0, and the service was `healthy`. The first real sync is yours — read its
log.

### The annual-report directory

The same service keeps `/data/filings_se.sqlite3` (`python -m phiuto.filings_se`): for each weekly part of
Bolagsverket's digitally filed annual reports (free, CC BY 4.0), the organisation number of every report and where it lies in
the part. It reads each part's table of contents only — about 100 KB a part, a few hundred requests for the first build, then
about sixty small probe requests a week (one 404 per week it re-checks) plus two or three for each new part — and never a
report. At run time the app reads one company's own report by byte range (a few
kilobytes), keeps its average head-count and net turnover, and uses the head-count for a company whose size the register
could not decide. Names of signatories and auditors are never read.

- **Failure costs a figure, never a run.** A missing or old directory (past 45 days) makes the lookup stand down; a run
  reads at most `PHIUTO_FILINGS_LOOKUP_CAP` reports (default 40) and stops after three failures in a row.
- **Its own back-off.** A failure waits 1 h, then 2, 4, … at most 24 h, and a sync cut short by its time limit is retried
  after that wait whatever the date says (the directory fills newest week first, so a cut-off loses the oldest weeks).
  `PHIUTO_FILINGS_SE=0` stops both the sync and the lookup. Not part of `--check`.
- **Coverage is partial by nature.** About half of limited companies file digitally, and many small reports tag no
  head-count; those companies are decided from their own pages as before.

```bash
docker compose exec register-sync python /app/deploy/register-sync.py --once-filings   # build or refresh now
```

## The operator CLI (design spec §9)

All commands work offline on the data directory, beside the running server:
`docker compose exec app python -m phiuto admin <command>`. Run them there, not on the host:
they need the environment the server runs with (`PHIUTO_MODE`, `PHIUTO_SECRET`,
`PHIUTO_PUBLIC_URL`, `PHIUTO_DATA_DIR`), because links and sessions are stored as HMACs under the
secret. Exit status: 0 done; 1 the command failed, with one sentence saying why (a walk over every
workspace goes on past a database it cannot read, then names it and exits 1); 2 the hosted
configuration is refused, or an account command was run outside hosted mode.

| Command | What it does |
|---|---|
| `invite --name "Acme" [--workspace <id>] [--ttl-hours 168]` | Prints a one-use sign-up URL. With `--workspace`, adds a user to an existing workspace. |
| `workspaces [--users]` | Lists workspaces: id, status, created, users, accepted terms version, name. `--users` adds each sign-in address and its last sign-in. |
| `disable <id>` · `enable <id>` | Disable signs the workspace's members out and refuses their sign-in; a run already in progress keeps going. Enable lets them sign in again; earlier sessions stay ended. |
| `delete <id> [--yes] [--force]` | Deletes the workspace: its directory (database, cache, uploads), accounts, sessions, invitations and reset links. Asks for the id to be typed again unless `--yes`. Disables the workspace first; refuses while runs are marked in progress unless `--force` (for leftovers of a stopped server). Audit rows and earlier backups keep it. |
| `reset-link <email>` | Prints a one-use password-reset link, valid 24 hours; using it signs the account out everywhere. There is no e-mail reset. |
| `erase --name "…" --domain "…"` | Erases a person in **every** workspace, adds them to the global index and blocks re-collection. Write the name in full and alone, first name first, and give the company's web address. Accents and hyphens do not matter; where a text also uses a middle name or an initial, file that spelling as well. A single letter, a company form ("AB"), a title ("VD"), more than the name ("Karin Lindqvist, inköpschef") or a company's name in place of its address is refused. Prints counts only; no figure above zero means nothing stored was changed. An erasure that did not finish (the process died, a database was locked) is named by its domain at the next server start, by `erase` and by `sweep`: file it again, which completes it. The index row is attributed to the operator (an empty workspace id), not to a client. A search going in the server at that moment works from its own copies and may write the person back: the command then prints **NOT finished**, names the workspace and exits 1. Run it again once that search has ended (one waiting for the seller's review ends when approved or cancelled, when its wait of 45 minutes runs out, or when the server restarts). |
| `erasures [--workspace <id>] [--limit N]` | Lists what the global erasure index suppresses — hash, date, and **which client asked** (`operator` for your own `erase`) — newest first, 100 by default. No `--workspace` reads across every workspace; `--workspace ""` is the operator's own; `--workspace <id>` is one client's. The hashes are peppered from `PHIUTO_SECRET` and name nobody, so the listing cannot be read back into a person. |
| `unerase <hash>` | Lifts one suppression so the person can be collected again. Takes the 64-character hex hash from `erasures` (upper case is accepted). Only the global index entry goes: what a workspace already erased stays erased, and the workspace that filed it still holds the person in its own index — what this undoes is the block on *re-collection* in the workspaces that never asked. Writes an `erasure.removed` audit row against the workspace the suppression was attributed to. Exits 1, changing nothing, if the hash is malformed or not in the index. |
| `sweep` | Runs the retention sweep now, and removes expired session, invitation and reset rows. Names any erasure that did not finish. |
| `backup <dir> [--keep-days N]` | Consistent copies of the control database and every workspace database, each integrity-checked, readable by its owner only. Each copy is written under a `.partial` name and renamed into place only once it passed its check, so a backup that fails half-way (a full disk) leaves nothing behind and the copy already there whole; a run that is killed (`kill -9`, out of memory, a SIGTERM) cannot clean up, and the next run removes what it left once it is more than a day old. In every mode `<dir>` must be **outside the data directory** (a copy there is lost with the volume and outlives the 30-day retention; in local mode the data directory itself holds the live database the copy would land on) — in the compose stack that is `/backups` (step 6). With `--keep-days` (1 to 36500), the copies go into a dated subdirectory of `<dir>` that gets its dated name only when every copy in it passed, and then dated copies older than N days are deleted — by one run at a time (a run that finds another pruning leaves it to that one), and a prune that fails says the backup above it succeeded: a backup holds scouts that visitors deleted, so pick N no larger than the retention you promise plus your restore window (the privacy notice must say what it is). |

Measured on 2026-09-22, each through `docker compose exec app` in the running stack:

- `invite` — see [step 11](#11-the-first-client). `reset-link` — the link reset the password
  through Caddy; the session that was open before stopped being signed in; a second use answered
  400 `reset_refused`; the new password signed in.
- `disable` — the open session read as signed out at once, `GET /api/runs` answered 401 and
  sign-in answered 401 with the ordinary "do not match" sentence. `enable` — sign-in worked again.
- `erase` — "Erased across 1 workspace(s): 4 stored run(s) rewritten, 4 person record(s) removed,
  6 cached page(s) purged"; no run read back through the API named the person any more, and a new
  run on the same synthetic web did not collect them again. Its last line now says what is true:
  "Not searched: the sellers' own uploaded documents. Stored Product Models and playbooks were
  searched and rewritten." (Reproduced in a throwaway container on the same image with a planted
  playbook sentence naming a person: it read `[erased on request] …` afterwards.)
- `sweep` — ran, nothing was old enough to remove. `delete <id> --yes` on a second workspace —
  its directory went, its open session read as signed out, `workspaces` listed one.
- `backup` — see "[Backups](#backups)".
- `erasures` and `unerase` were added after that pass and are **covered by the test suite, not yet
  by a measurement in the stack**. Exercise them once on a throwaway workspace before you need them.

## Backups

### A file copy of these databases looks fine and is incomplete

Phiuto's SQLite databases run in WAL mode: recent writes live in a `-wal` file beside the
database until a checkpoint moves them. Measured on 2026-09-22 on the running server, right after
a finished run: the workspace's `phiuto.sqlite3` was 548,864 bytes — unchanged since the last
clean stop — and `phiuto.sqlite3-wal` was 2,142,432 bytes. A plain `cp` of the main file passed
`PRAGMA integrity_check` and held four of the workspace's five runs: the newest was only in the
WAL. (On 2026-09-21, on an older tree, even a clean stop left the main file at 4,096 bytes, a bare
header; on 2026-09-22 a clean stop left no WAL file beside it.) So `cp`, `rsync`, `tar` of
`/data` and provider disk snapshots of a running server can all produce a backup that **looks
fine and silently lacks the newest writes** — or is torn, if the copy ran during a write.

`admin backup` uses SQLite's online backup (`sqlite3.Connection.backup()`), which is consistent
while the server is running, and runs `PRAGMA integrity_check` on every copy:

```bash
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
docker compose exec -T app python -m phiuto admin backup /backups/$STAMP
# /backups is the host directory of step 6: on the host the result is /var/backups/phiuto/$STAMP (or under your
# PHIUTO_BACKUP_DIR). Never /data/...: the command refuses any directory inside the data volume and writes nothing.
# To copy it somewhere else through Docker instead — to an ABSOLUTE path outside the checkout:
install -d -m 700 /root/phiuto-backups
docker compose cp app:/backups/$STAMP /root/phiuto-backups/
```

A run that is killed mid-way — `kill -9`, the out-of-memory killer, a timeout or systemd stopping it
— leaves its unfinished copy behind under a `.partial` name, and it may be a whole copy. The next
`admin backup` into the same directory removes every such leftover that is more than a day old
(younger ones may be a run that is copying now). Never restore from a name that ends in `.partial`.

Measured on 2026-09-22 with the server running: 1.2 s for two databases; the result is
`<dir>/control.sqlite3` and `<dir>/ws/<workspace id>/phiuto.sqlite3`, files mode 0600 in a 0700
directory. Copied to the host, both passed `PRAGMA integrity_check` again and held all four runs
that existed at that moment, their events, the account and its session; the canary OpenAI key
sent with that day's runs was in neither. The copies keep WAL mode in their header, so opening
one read-only (`?mode=ro`) fails with
"unable to open database file" when no `-shm` file is beside it; to inspect a copy, open it with
`?immutable=1` or work on a writable copy of it.

`docker compose cp` resolves a relative destination against the directory you run it in — in this
guide that is `deploy/`, inside the git checkout, and nothing ignores a `deploy/backup/` there
(found the hard way on 2026-09-22: a relative `backup/` landed in the checkout). A backup is
personal data: never let it land in the checkout.

- **It covers the databases**, which hold every run, every account and the text Phiuto kept of
  every uploaded document. Not included, and the command says so: PDF originals still waiting to
  be read (each workspace's `uploads/` directory — the only originals Phiuto keeps; they are
  deleted once transcribed). Copy `uploads/` yourself if a pending PDF must survive a restore;
  otherwise the client uploads it again. **Anonymous scouts' workspaces are left out on purpose** (decision 2026-10-07): they are
  disposable and kept 30 days, and a copy would hold what a visitor deleted, or retention removed,
  long after the promise ended. The control-plane copy still lists their hashed handles, so after
  a restore run `admin reapply-deletions`.
- **The register index is not in it, and need not be.** `register_se.sqlite3` is public company
  data that `register-sync` rebuilds by itself ("[Scheduled jobs](#scheduled-jobs)").
- **Get it off the host, encrypted before it leaves.** A backup on the same volume dies with the
  volume — which is why the command refuses one there — and `/var/backups/phiuto` dies with the
  host. Use a tool that encrypts on the client (restic is one, and is in Debian's archive), to
  storage in the EU. The backup holds the same personal data as the live system.
- **Schedule it** (a systemd timer or cron on the host), and **prune it**. The interval is your
  **RPO**: with a nightly backup, a lost host loses up to 24 hours of clients' results. State
  that number to clients. Keep retention short — 14 daily copies is a reasonable start — and
  put the same number in your privacy notice.
- **Rehearse a restore before the first client.** Nobody has restored one of these yet.

### Restore (designed, not rehearsed)

1. `docker compose stop app register-sync` — visitors meanwhile get **502 for the first 20–30 s**
   (Caddy's health check has not yet marked the app down: `health_interval` 10 s × `health_fails` 3),
   then 503. Measured twice on 2026-09-22 by polling every 4 s: the 502 window ran to 20 s in one
   run and to 22 s in the other, and recovery after `start` took 8.3 s and 8.5 s of 503 before the
   first 200. Neither code says anything about a restore, so put up your own maintenance page if
   the window will be long.
2. Move the current contents of the data volume aside, into a directory **inside the volume** such
   as `/data/pre-restore/` (so step 5 can read it); do not delete them yet. They are personal data:
   delete them once the restore is done and checked.
3. Put each database back where it came from — from a backup under `/var/backups/phiuto` (`/backups`
   inside the container), never from a directory or file whose name ends in `.partial`, which is a run
   that did not finish: the backup's `control.sqlite3` at the top of
   `/data`, and each `ws/<id>/phiuto.sqlite3` at `/data/ws/<id>/phiuto.sqlite3`. **Delete any `-wal` and `-shm` file left
   beside a restored database** — they belong to the old database, and SQLite would replay them
   into the restored one. Restore the `uploads/` directories if you copied them. Everything owned
   by `10001:10001`, the workspace directories mode 0700.
   `register_se.sqlite3` needs no restore: keep it if it survived, otherwise it is rebuilt.
4. **Before anything starts:** check that `PHIUTO_SECRET` in `hosted.env` is the one that was in
   use when the backup was taken (see below). With another secret no restored session, invite,
   reset link or erasure hash matches — people who asked to be forgotten can be collected again
   for as long as it runs that way. Then run the step 8 preflight.
5. **Re-apply what was undone after the backup.** A restore brings back not only data but decisions:
   a workspace or a document deleted since the backup is back, a password changed since then works
   again in its old form, and a session that was signed out is valid again. The old control database
   from step 2 still holds the audit rows that say what happened (they survive a workspace's
   deletion). List everything from the newest audit row in the restored database on (tested on
   2026-09-22 against a real backup; the docker wrapper itself was not run):

   ```bash
   docker compose run --rm -T --no-deps app python - <<'EOF'
   import sqlite3
   restored = sqlite3.connect("file:/data/control.sqlite3?mode=ro", uri=True)
   old = sqlite3.connect("file:/data/pre-restore/control.sqlite3?mode=ro", uri=True)
   (cut,) = restored.execute("SELECT MAX(ts) FROM audit").fetchone()
   # ">=": audit times are whole seconds, and replaying one of these actions twice is harmless
   for row in old.execute("SELECT ts, workspace_id, action, detail_json FROM audit WHERE ts >= ? AND action IN "
                          "('workspace.deleted', 'document.deleted', 'user.password_changed', 'user.password_reset') "
                          "ORDER BY ts", (cut or "",)):
       print(*row)
   EOF
   ```

   - `workspace.deleted` → `docker compose run --rm --no-deps app python -m phiuto admin delete <workspace_id> --yes --force`
   - `document.deleted` → **gap:** no operator command deletes a single document. The line names the
     document id; ask that workspace to delete it again before it starts a run, or delete it with
     them on the call.
   - `user.password_changed` / `user.password_reset` → tell that workspace's user to change the
     password again: the restored database accepts the old one.
   - **Every restore:** sign everyone out, because restored sessions are valid again —
     `admin disable <id>` then `admin enable <id>` for each workspace (`admin workspaces` lists them;
     disabling deletes the members' sessions, enabling does not bring them back).
6. `docker compose start app register-sync`; check `docker compose ps` and sign in.
7. **Re-apply erasures** — next section.
8. Tell clients what is gone: every run after the backup's timestamp.

### A restore brings erased people back

The erasure index lives inside `control.sqlite3`, and the tombstoned values live inside the
workspace databases — the very files a backup copies. Restoring last night's backup
**resurrects every person erased since last night**, and lets them be collected again.

- Keep your **own erasure log, outside Phiuto**: date, name, company domain for every erasure
  request you handle. After any restore, run `admin erase --name … --domain …` for each entry
  newer than the backup. That log is itself personal data: encrypt it, restrict it, and delete
  entries once they are older than your oldest remaining backup.
- **The suppression rows go back to what the backup held.** `erasure_global` is a table in
  `control.sqlite3`, so a restore rolls it back in both directions: a suppression filed *after* the
  backup is gone, and a suppression you *lifted* after the backup is back — that person is blocked
  from collection again, and the `erasure.removed` audit row recording that you lifted it is gone
  too. Run `admin erasures` right after a restore and compare it against your own log: `admin erase`
  for what is missing, `admin unerase <hash>` for what you had lifted. Each row still carries who
  asked (`workspace_id`), because that column is restored with it.
- **Gap, stated plainly:** clients can erase people themselves in the UI. The audit table
  records that it happened — workspace and count, never the person's values, by design. After a
  restore you therefore know *that* a workspace erased someone in the lost window, not *whom*.
  Nothing in Phiuto lets you replay those. The mitigations are frequent backups, short
  retention, and asking the affected clients to repeat the erasure.

### Rotating `PHIUTO_SECRET`

Avoid it unless the secret leaked. Stored session, invite and reset tokens are keyed with it,
and the pepper of the global erasure index is derived from it. Changing it **signs every client
out and invalidates outstanding invite and reset links** — that is the point of rotating.

It must not also forget who asked to be erased: the index holds no names — a row is the peppered
hash, the date, and the id of the workspace that asked (empty for your own `admin erase`) — and
nothing can re-derive a person from a hash to re-apply their erasure. So rotate in this order:

1. Put the **old** secret in `PHIUTO_SECRET_PREVIOUS` (comma-separated if there is already one) and
   the new one in `PHIUTO_SECRET`, in the same edit.
2. Restart the app. Erasure hashes made under the old secret are still recognised, in every
   workspace and in the global index; new ones are made under the new secret.
3. Re-issue invites and tell clients they have to sign in again.
4. Keep the old secret in `PHIUTO_SECRET_PREVIOUS` for as long as any erasure made under it matters
   — in practice, for as long as the data it protects might exist, backups included.

Forgetting step 1 is the one irreversible mistake here: re-apply your erasure log afterwards, with
the same gap as a restore.

**What a rotation does to a suppression row.** Nothing deletes or rewrites rows in the index:
`hash`, `created_at` and `workspace_id` are stored as they were, so `admin erasures` still lists
every suppression and still says which client filed it, whatever the current secret is, and
`admin unerase <hash>` still lifts any hash the listing shows. What changes is whether a row still
*bites*: with the old secret in `PHIUTO_SECRET_PREVIOUS` it does, everywhere. Without it, the old
rows become inert — a person's hash under the new secret is a different hash, so those rows
suppress nobody and re-applying the erasure writes a **new** row attributed to the operator, while
the inert row keeps the original asker's id. Clear inert rows with `admin unerase` once the
erasures are re-applied, one row at a time, reading the listing as you go.

## Upgrades, and what happens to runs in flight

**After the upgrade that changed how erasures match names (2026-12-26), file every erasure in your own erasure log
again** (`admin erase --name … --domain …`, "[A restore brings erased people back](#a-restore-brings-erased-people-back)").
An erasure filed before still keeps the person from being recorded as the one found, or as a colleague. What it misses is
what is stored already in another spelling (without accents, with another apostrophe or hyphen, in an address), a saved
default brief, and the sentences later searches write about that company: one filed before 2026-12-25 does not look for the
name in them at all. Filing it again covers all of these, now and in later searches. Ask clients to file theirs again too:
nothing records whom an erasure made in the app concerned.

```bash
cd /opt/phiuto && git pull            # read the diff: Dockerfile digests, deploy/, uv.lock
cd backend/deploy
# ONE chain: when the backup fails it exits 1 and says why, and nothing after it runs — an upgrade without its
# backup is the one thing this block must never do. `run`, not `exec`: a one-off container of the compose file just
# pulled, so /backups (step 6) is mounted even where the running container predates it.
docker compose run --rm --no-deps -T app python -m phiuto admin backup /backups/pre-upgrade-$(date -u +%Y%m%dT%H%M%SZ) \
  && docker tag phiuto-app phiuto-app:previous \
  && docker compose build app \
  && echo "backup and build done: now the smoke test of step 7 and the preflight of step 8"
```

Only after that last line printed — and the smoke test of step 7 against the new image and the
preflight of step 8 (it runs the NEW image) both passed:

```bash
docker compose up -d                  # stops the old containers, starts the new ones. register-sync runs
#                                       the same image, so it restarts too; it downloads nothing unless
#                                       the index is a week old
install -m 0755 -o root -g root egress-firewall.sh /usr/local/sbin/phiuto-egress-firewall   # if it changed
```

- **Every run in flight is interrupted.** A run takes up to 45 minutes; a container gets 60
  seconds (`stop_grace_period`). On `SIGTERM` uvicorn stops accepting, gives open requests up to
  25 s (an event-stream response ends by itself within 15 s), then the server cancels its runs,
  gives them 20 s to unwind and marks each one **`interrupted`**; the next boot marks any row it
  left behind the same way, and a run whose end could not be written (a full disk) is marked within a minute of
  there being room again. The progress stream ends, the partial result stays exportable, and
  the UI offers **Run again** — cheaper the second time because fetched pages are cached.
- **Measured on 2026-09-22** (offline fixtures, a run parked at its review pause):
  `docker compose stop app` took **13.8 s** with a browser-style event stream open — the stream
  ended on its own 15 s after it was opened, then the process exited — and **0.6 s** without one.
  Both ended by `SIGTERM`, not `SIGKILL`: exit code 143 is uvicorn re-raising the signal after its
  graceful shutdown (137 would be the kill). The run was `interrupted` in the database before the
  next start; after it, its stream ended with `{"status": "interrupted"}` and the client's session
  was still valid. The last line of its log is "Interrupted by a server restart — what was found
  so far is kept. Run again to continue.", and that is the ONLY line the shutdown adds: no "Run
  cancelled." is written, because the supervisor marks the run as being stopped by the server
  (`tenancy.py`) and the engine's cancel path then writes nothing (`engine.py`) — a client must
  not read a cancel nobody made. The status is `interrupted`. An upgrade
  by `docker compose up -d` onto a new image, with the same parked run and an open stream,
  recreated `app` and `register-sync`, left `caddy` and `searxng` running, returned after 22 s
  (it waits for the new `app` to be healthy) and served the next request. **Not measured:** a run
  stopped while it is fetching or rendering — offline runs finish in under a second — so whether
  20 s is enough for a busy Chromium to close is unknown; a run that outlasts it is still marked
  `interrupted` at shutdown.
- **There is no operator command that lists active runs.** `docker compose top app | grep -c chrome`
  tells you whether a browser is rendering right now; otherwise pick a quiet hour and tell
  clients beforehand. While the app is down Caddy refuses requests; it proxies again at its first
  passing health check (every 10 s) once it has marked the app down. Measured on the workstation:
  after a stop of under a second, requests got through again 2.1 s after `docker compose start
  app`; after the app had been down for about 40 s, Caddy answered 503 for 8.3 s after the start.
- **One instance only — never scale out.** Approvals waiting for a client live in the memory of
  the one process. A second container on the same volume would not see
  them, and two writers on one SQLite file is how data is lost. `docker compose up --scale app=2`
  is always a mistake; so is a second host on a copy of the volume.
- **Rollback:** `docker tag phiuto-app:previous phiuto-app && docker compose up -d`. If the new
  version changed a database, roll the data back too — that is a restore, with everything above.
- **The pre-upgrade copy is yours to delete.** `/backups/pre-upgrade-<stamp>` is not named like a dated backup (a bare
  `YYYYMMDDTHHMMSSZ`), so `admin backup --keep-days` never removes it, and it holds the same personal data as the live
  system. Once the upgrade has been verified and you no longer need the rollback, delete it by hand
  (`rm -rf /var/backups/phiuto/pre-upgrade-<stamp>`, or under your `PHIUTO_BACKUP_DIR`): left alone it outlives the
  retention your privacy notice states.
- **Building on the server is the simple path, not the strong one.** Two builds on two days are
  not the same image (see residual risk 2). The stronger path — build once in CI, push to a
  registry, put the `@sha256:` digest in `image:` — is not set up in this repo; CI workflows
  are a HARD STOP path and need their own approval.

## Sizing

One Chromium is started **per concurrent run**, so memory is the limit that matters.
**Measured on 2026-09-21, linux/arm64 under Docker Desktop, on trivial local pages — not on real
sites:** the app idles at 34–46 MB; one browser session rendering three tabs took 374 → 559 MB
and fell back to 45 MB after it closed. Real pages cost more; how much is **not measured**.
On 2026-09-22, idle in the stack after a restart (`docker stats`): `app` 48 MiB, `caddy` 60 MiB,
`searxng` 142 MiB (no upstream reachable), `register-sync` 10 MiB (idling, offline).

| Host RAM | `PHIUTO_MEM_LIMIT` (`deploy/.env`) | `PHIUTO_MAX_RUNS` (`hosted.env`) |
|---|---|---|
| 8 GB | `6g` (default) | `3` (default) |
| 4 GB | `3g` | `1`–`2` |

These are starting points from the numbers above, not tested capacity. `/tmp` is a 1 GB tmpfs
that counts against the limit (Chromium keeps its profile and shared memory there). At the
limit the kernel kills a process inside the container — usually a browser, which fails that
one run. `pids_limit` is 1024. Disk: the image is 2.08 GB unpacked (about 0.5 GB compressed);
each workspace may upload up to 200 MB by default; page bodies are swept after 2 days; the
shared register index takes about 100 MB, and about 300 MB while it is being refreshed.
Watch free space on the volume — SQLite on a full disk fails writes. `register-sync` has its own
512 MB memory limit; what a real sync needs was not measured.

### When a client is told to wait, and what that means

Three things in the app are shared across every workspace on the box, so one client cannot be
allowed to hold them. Each refusal is a plain sentence with a `Retry-After`, and none of them is
a fault to investigate unless a client sees one repeatedly with nothing else running.

| What the client sees | Code | Why the server said it |
|---|---|---|
| "An export of this workspace is already being prepared." | 429 `export_busy` | The workspace already has an export running. The export also has its own rate scope of **2 a minute** per workspace; a third in that minute is the ordinary rate refusal. |
| "Phiuto is preparing other exports at the moment." | 429 `exports_busy` | Eight exports (`EXPORTS_AT_ONCE`) are going for other workspaces. An export reads the whole workspace and is written as it is read, off the event loop; more at once is what makes the service slow for everyone. A download that is not finished after 30 minutes (`EXPORT_MAX_S`) is ended. |
| "Another upload to this workspace is still arriving." | 429 `upload_busy` | The workspace already has two uploads in flight (`UPLOADS_PER_WORKSPACE`), or its two uploads together hold its share of the receive buffer. |
| "Phiuto is receiving a lot of uploads at the moment." | 429 `uploads_busy` | The whole receive buffer is full. This one is about the box, not the client. |
| "The file stopped arriving before it was complete." | 408 `upload_too_slow` | Nothing arrived for 30 s, or the body averaged under 32 KiB/s over a 30 s window, or it passed the 5-minute deadline. Nothing was kept. A client on a bad connection sees this; it is also what stops a slow-drip body from holding buffer space for the deadline. |

A client who repeatedly cannot upload from a normal connection is worth a look at
`PHIUTO_MAX_RUNS` and the memory limit first — a box at its limit makes everything slower,
including reading a body.

## Logs and personal data

- **Caddy writes no access log.** Request URLs and client IP addresses are personal data. Its
  runtime log is filtered too: seen while testing, a failed request put the client's IP, URI and
  headers into an `http.log.error` entry, and a browser closing a progress stream logs a warning
  that carries a request object. The `log default { format filter … }` block deletes IP, port,
  URI and headers from both; after it, the test log held the host name and method only.
- **The app logs at `warning`**, with no access log. As of a code read on 2026-09-21 it can
  still log the URL of a page it failed to fetch — and a team-page URL can contain a name —
  and the text of an exception. Treat `docker compose logs app` as personal data.
- **`OPENAI_LOG` is refused at boot for this reason.** Set to `debug` it makes the OpenAI SDK log
  every request's options, which include the prompt — so the page text and the people named in it
  would be written to the container log, which no erasure and no retention sweep reaches. If you
  need to debug a model call, use `admin` commands and the app's own events, not SDK logging.
- **The OpenAI key must never appear in a log.** The server scrubs anything shaped like
  one from log records, stored errors and events (spec §5.3). If you ever see one, revoke it at
  OpenAI, set a new one, then find out why. Measured on 2026-09-22, when clients still sent their own:
  a canary key sent in
  `X-OpenAI-Key` with four runs through Caddy was in none of the four services' logs, in no file
  on the data volume and in no backup copy. (Offline, the model is canned, so the key was never
  sent onward: this proves storage and logging, not the provider path.)
- **What the logs held on 2026-09-22**, over a whole session of sign-ups, runs, stops, restarts
  and every `admin` command: the app only its start banner; Caddy its start-up, certificate and
  health-check lines, whose only addresses are the app container's and Docker's embedded
  resolver — no client address, URI or header.
- Logs are `json-file`, rotated at 10 MB × 5 per service (SearXNG: 1 MB × 1, because queries
  describe a client's market). They are deleted with the container. Do not ship them to a
  third-party log service without a processor agreement and a retention period.
- **The rotation is by size, not by age**, and the `json-file` driver has no age setting: a quiet service keeps
  its oldest lines for as long as it takes to write 50 MB, which can be longer than the 30 days the privacy
  notice promises for a scout (an app line can carry a fetched page's URL, and a team-page URL can carry a name).
  The age bound is the container's life: recreate the app on a schedule shorter than the retention you state,
  e.g. weekly from the host's cron or systemd timer —
  `cd /opt/phiuto/backend/deploy && docker compose up -d --force-recreate app caddy` — which starts a fresh log
  (scouts running at that moment are interrupted, so run it in the night; `touch /data/PAUSED` first and wait for
  the live ones to finish if you want none lost). Say in the privacy notice that operational logs are kept until
  the container is recreated, at most 7 days.
- `register-sync` logs dates, counts and the sync's own error line (a host name, an HTTP status,
  a resolver failure): how many companies were indexed, how many sole traders and opt-outs were
  skipped. No company name and no person.
- The audit table records identifiers and counts, never a person's values.

## The managed alternative: Fly.io — untested

[`deploy/fly.toml`](deploy/fly.toml) describes a single Machine with one volume in `arn`
(Stockholm), `auto_stop_machines = "off"` and `min_machines_running = 1`. **It has never been
deployed.** What you give up, compared with the compose host: the Chromium sandbox (no seccomp or
capability control — whether it starts inside a Fly microVM is unknown), the egress firewall
(no host to put it on, so DNS rebinding stays open at the network layer), the SearXNG tier (not
part of that file), the weekly register sync (nothing schedules it there), and any say over stop
time (300 s at most). A Fly volume is one disk on one physical server.

**Client addresses on Fly depend on one untested fact.** The file deliberately leaves
`FORWARDED_ALLOW_IPS` unset. Set to `*` — the obvious "fix" — uvicorn would take the *leftmost*
`X-Forwarded-For` entry as the client (uvicorn 0.52.4, `proxy_headers.py`), and Fly's
request-headers page (read 2026-09-21, <https://fly.io/docs/networking/request-headers/>) does
not say that a value sent by the client is removed; it points to its own `Fly-Client-IP` header
instead. The app reads a platform header only when told to (`PHIUTO_CLIENT_IP_HEADER`, spec §5.2,
`auth.client_ip`: believed only when it holds exactly one IP address), and `fly.toml` **ships
`PHIUTO_CLIENT_IP_HEADER` commented out**. So a deploy of that file as it stands has the per-IP
limits of spec §5.2 **shared by everyone** (one noisy client can lock the others out of sign-in,
and any four slow state-changing requests in flight at once — an upload, a transcription — make
every other client's state-changing request answer 429: `server.IN_FLIGHT_PER_ADDRESS` counts the
proxy's one address), which is the safer failure. Turning it on is safe **only if Fly's proxy overwrites** a
`Fly-Client-IP` the client sends — not documented, not tested. If it does not, every client picks
its own bucket and there is effectively no per-address limit at all: 5 failed sign-ins per forged
value, and with `PHIUTO_SIGNUP=open`, 5 new accounts per forged value per hour. The 10/hour
per-e-mail bucket goes with them — `auth.login_email_key` keys it by the account *and* the
caller's /64. What survives a forged header: the per-workspace scopes and the 100/hour
`login_any_ip.email` cap.

**So enable it in this order, never before:** deploy to a *staging* app, uncomment the line there,
run test 6 of the "UNKNOWN ON FLY" list at the foot of `fly.toml` (six failed sign-ins in a
minute, each with a different forged `Fly-Client-IP`; the sixth must answer **429**), and only if
it does, uncomment the line for production. If the sixth answers 401, the forgery survived: leave
it commented out. The file lists seven things to test on a staging app first; this is number 6,
with the test to run.

## Residual risk — what this deployment does not solve

1. **The Chromium binary is downloaded outside the lockfile and outside the repo's guard.**
   `playwright install` fetches it from Playwright's CDN during `docker build`. It is tied to
   the hash-pinned `playwright` wheel only through that wheel's browser revision number;
   nothing in `uv.lock` or `tools/guard` verifies the download. Accepted in writing for the
   local demo (`pyproject.toml`); it weighs more for a hosted product.
2. **The Debian packages in the image are not pinned** (`tini` plus about 110 shared libraries
   for Chromium). apt verifies signatures, not versions: two builds on two days differ. Building
   on the server makes this worse; building once and deploying by digest contains it.
3. **Image digests need an owner.** `python`, `uv`, `caddy` and `searxng` are pinned by digest,
   so they never change — and never receive a security rebuild. Somebody has to bump them on a
   schedule, read what changed, rebuild and redeploy. Nothing reminds you. None of these pulls
   is seen by `tools/guard`. Whether the repo's 14-day cooldown should apply to base images is
   undecided (the Python image pinned on 2026-09-21 was two days old).
4. **The firewall alone does not close DNS rebinding — it does only at the network layer, only on the compose
   host, and not for Phiuto's own containers. The app's own egress proxy (`phiuto/egress.py`, 2026-09-29) refuses
   those too: it judges the resolved address, private ones included, so the SearXNG/Caddy case below is refused by it.** The egress rules exempt the stack's own subnets — they have to, or
   the app could not reach SearXNG. A rebinding name that flips to SearXNG's address
   (`172.28.1.x:8080`, no authentication, no limiter) or to Caddy's is therefore **not**
   dropped, and no rule could tell that request from the app's own search queries: same source,
   same destination, same port. What it buys an attacker is searches on your SearXNG through
   the app's page reader; no secret and no personal data sit behind it. The rules also leave
   port 53 open to the host's own resolver where that is a private address. Beyond that: the
   script was exercised in network namespaces inside a throwaway container and, on 2026-10-06, on
   Ubuntu 24.04 and Debian 13 virtual machines (not on your provider's resolver and metadata service, nor x86-64). After a reboot there are a few seconds in which
   containers run and the rules are not yet applied. Traffic from a container to the host's
   **own** addresses goes through `INPUT`, not `DOCKER-USER`, and is governed by your host
   firewall. On Fly there is no such layer at all.
5. **The sandbox was verified on three kernels.** Docker Desktop (linux/arm64), Ubuntu 24.04.4 and Debian 13 virtual
   machines (2026-10-06). Not on x86-64, not on your provider's kernel. Run `sandbox-probe.py` on your host.
6. **One host is a single point of failure.** Host loss means downtime until a restore, and
   data loss back to the last off-host backup — your stated RPO. The restore has not been
   rehearsed by anyone.
7. **Backups and erasure conflict by construction**, and erasures made by clients in the lost
   window cannot be replayed by you (above). This needs an engineering answer, not a procedure.
8. **Secrets are environment variables.** `PHIUTO_SECRET` is readable through `docker inspect`
   by anyone in the `docker` group, and sits in a root-readable file. The `register-sync`
   container reads the same file, but its `environment:` blanks every secret in it (the OpenAI key
   and `PHIUTO_SECRET` among them): nothing there uses one. **A file named `deploy/hosted.env` is
   not refused by the commit guard**, whose forbidden environment-file names are `.env` and
   `.env.*`. The repo's `.gitignore` now carries
   `backend/deploy/*.env` (in the working tree on 2026-09-22; the two `.env.example` files do not
   match it), so a plain `git add` skips such a file — a `git add -f` would not. That is why the
   compose file still refuses to start without an explicit `PHIUTO_ENV_FILE` and the guide puts
   the file in `/etc/phiuto`.
9. **No monitoring ships with this.** You need at least: an external check on
   `https://<host>/healthz`, a disk-space alert for the volume, `docker compose ps` showing
   `register-sync` healthy, and a look at `systemctl status phiuto-egress` after every reboot.
10. **The x86-64 image was not built here.** `uv.lock` carries manylinux wheels for both
    architectures, so `--no-build` should hold; "should" is the honest word.
11. **The register file is a weekly download that nothing pins.** `register-sync` fetches it
    from one fixed `https://` URL at Bolagsverket; TLS is the only check — no signature, no
    checksum, outside `uv.lock` and outside `tools/guard`. A changed layout fails the sync
    loudly and keeps the old index; a wrong but well-formed file would be indexed. And if the
    host stays unreachable, the index ages: after 9 days the service shows `unhealthy`, and
    from then on newer advertising opt-outs are being missed until someone looks.
12. **The boot checks cover what is dangerous, not what is polite.** `python -m phiuto serve`
    refuses an operator key, the SDK's routing variables, the HTTP proxy variables, evasion, a
    weak secret, and — unless
    `PHIUTO_OFFLINE` is set — a missing or non-`https://` `PHIUTO_TERMS_URL` or
    `PHIUTO_PRIVACY_URL`, because a client accepts those at sign-up and the acceptance is worth
    nothing if the link does not open. It does **not** refuse a missing `PHIUTO_CONTACT_URL`,
    `PHIUTO_CONTACT` or `PHIUTO_USER_AGENT`: without them a site owner cannot reach you from the
    User-Agent and the weekly register sync introduces itself as `PhiutoDemo/0.1` (checked
    2026-09-22). Step 6 lists all of them; only the two link variables are enforced.
13. **IPv4 only.** No AAAA record, no IPv6 listener (step 5). IPv6-only visitors cannot reach it.

## Provenance of pinned artefacts

Resolved on 2026-09-21 with `docker buildx imagetools inspect <image>` (index digests,
multi-arch):

| Artefact | Pin | Notes |
|---|---|---|
| `python:3.13-slim-trixie` | `sha256:8d9d0b8bcf6506481eae4907c18f5e3e7902e629f5f6d684f9e7c32e85e3ddf0` | Python 3.13.15, image created 2026-09-19 |
| `ghcr.io/astral-sh/uv:0.11.1` | `sha256:fc93e9ecd7218e9ec8fba117af89348eef8fd2463c50c13347478769aaedd0ce` | the uv version the repo develops with (ADR-0008) |
| `caddy:2.11.4-alpine` | `sha256:de23def33b17fb5d1290b0f6c2add1d70780e52341896c00a4c8a2a2fe9d355e` | what `caddy:2` pointed at that day |
| `searxng/searxng:2026.9.20-2e624bed4` | `sha256:76f9ec5b3832921c8734c06c34248c9538d94a6cae0cf5e579fa5b41c8479789` | the tag `searxng/docker-compose.yml` names |
| `deploy/seccomp-chromium.json` | sha256 `cc3e61cabda6bbc1e53e54d27ba4d55a9d3be829b6dd1a596f4a7b31b1cc7849`, 12,997 bytes | see below |

**The seccomp profile** is Playwright's, unmodified, for the exact Playwright version in
`uv.lock` (**1.62.0**), fetched on 2026-09-21 from
<https://raw.githubusercontent.com/microsoft/playwright/v1.62.0/utils/docker/seccomp_profile.json>.
It is Docker's default profile of its day plus one rule that allows `clone`, `setns` and
`unshare` — what Chromium needs to build its namespace sandbox. JSON has no comments, so this
paragraph is its header. When `uv.lock` moves Playwright to another version, fetch that tag's
file, compare, and replace it in the same change. Check it: `shasum -a 256 deploy/seccomp-chromium.json`.
Chromium in the image built that day: Chrome for Testing 151.0.7922.34 (Playwright revision 1234);
the same in the 2026-09-22 image, whose server libraries were uvicorn 0.52.4, FastAPI 0.141.1 and
Starlette 1.6.0.

## Verified and not verified

**Run on 2026-09-22** (same workstation: Docker 29.5.3, Compose v5.1.4, linux/arm64, Docker
Desktop; offline fixtures only). The image was built from that day's tree (`docker build -f
Dockerfile -t phiuto-app:final .` from `backend/`; context 888 kB; 2.08 GB), then the real
`docker-compose.yml` was brought up under a throwaway project name with a scratch `.env`
(`PHIUTO_DOMAIN=localhost`, so Caddy issued the certificate from its **internal CA**, not ACME), a
scratch settings file (`PHIUTO_SECRET`, `PHIUTO_OFFLINE=1`, the contact and User-Agent values) and
a scratch override that did three things only: published Caddy on `127.0.0.1` high ports instead
of 80/443, pointed `app` and `register-sync` at the image under test, and marked the three
networks `internal: true` (Caddy got one extra network for its published ports) so that nothing
in the stack could leave the machine. **Egress was therefore not exercised in this pass.** All
four services came up; `app` was healthy about 5 s after its start. Through Caddy, with TLS
verified against Caddy's root:

- `/healthz` 200 `{"ok": true}` (7–28 ms), with one HSTS header, no `Server` header; port 80
  answered 308 to `https://`. At the app, a foreign `Host` got 421, `/healthz` with an IP for a
  Host 200. An unknown `Host` sent to Caddy never reaches the app: Caddy answers it itself with an
  empty 200 and `Server: Caddy`.
- CSRF: a state-changing request without `X-Phiuto-Request` got 403, one with a foreign `Origin`
  403. No browser was used (a browser at `https://localhost:18443` sends an `Origin` with the port,
  which the app rightly refuses against a public URL of `https://localhost`).
- Sign-up by an `admin invite` link, the cookie, one-use invites and `admin workspaces --users`:
  [step 11](#11-the-first-client). Sessions survived every restart.
- Runs: an offline run for `nordlys.example` finished with 8 leads and 4 rejected; a replay of
  its event stream carried 38 events and ended with `{"status": "done"}`. A run with `review` on
  parked at the `model` pause; one event-stream response delivered its first line in 6 ms and a
  keep-alive at 9.6 s, and closed **without** an end frame before a second keep-alive was due
  (the 15 s cap — two streams timed across a stop and an upgrade closed at 15.2 and 15.3 s);
  resumed with `after=<last id>`, it carried the remaining events after both approvals and ended
  with `{"status": "done"}`.
- Client addresses: six failed sign-ins, each with a different forged `X-Forwarded-For`,
  `X-Real-IP` and `Fly-Client-IP`, got 401 five times and then 429; a sign-in from a second address
  (another container on the published network) right after got 401, and the first address again
  429. So behind Caddy a forged header does not choose the rate-limit bucket, and each client
  address has its own.
- Stop, restart and upgrade with a parked run: "[Upgrades](#upgrades-and-what-happens-to-runs-in-flight)".
  Every `admin` command: "[The operator CLI](#the-operator-cli-design-spec-9)". Backup, the WAL
  measurement and the integrity checks: "[Backups](#backups)". Boot refusals: [step 8](#8-preflight-then-start-it).
- Hardening as applied (`docker inspect`): `app` — user 10001:10001, read-only root, `CapDrop
  ALL`, `CapAdd SYS_CHROOT`, `no-new-privileges`, the seccomp profile, memory 6 GiB = swap limit,
  pids 1024, tmpfs `/tmp` 1 GB and `$HOME` 256 MB, stop timeout 60 s, `SIGTERM`, no published port;
  PID 1 `tini`, every process uid 10001, effective capabilities none, bounding set `SYS_CHROOT`
  only, `NoNewPrivs 1`, seccomp filter mode; writes to `/app`, `/etc` and `/opt/ms-playwright`
  refused. `caddy` — read-only root, `CapDrop ALL`, `CapAdd NET_BIND_SERVICE`,
  `no-new-privileges`, 256 MiB, pids 128. `searxng` — `CapDrop ALL`, `CapAdd CHOWN SETGID
  SETUID`, `no-new-privileges`, 512 MiB, pids 256, writable root. `register-sync` — user 10001,
  read-only root, no capabilities at all, `no-new-privileges`, 512 MiB = swap limit, pids 64, stop
  timeout 20 s, alone on its network. (On this Docker Desktop a container without
  `stop_grace_period` gets a 1 s stop timeout — also a bare `docker create` — so the `caddy` and
  `searxng` values say nothing about a server's default.)
- `sandbox-probe.py` in the stack's `app`: `SANDBOX PROBE OK`, 6 of 12 Chromium processes in
  their own user namespace, no `--no-sandbox`. `smoke.py` on the image as in step 7: OK.
- `docker compose down -v` removed every container, network and volume of the project.

**Run on 2026-09-21** (Docker 29.5.3, Compose v5.1.4, linux/arm64, Docker Desktop; offline
fixtures only — no OpenAI key, no live site, no register download). Two passes that day: the
first build of these files, and a fix pass after review that re-ran the build, the hardened
run, the smoke test, the sandbox probe, `compose config` and the stack, and added the DNS,
sidecar and preflight items.

- `docker build` from `backend/` succeeds; the build context was under 1 MB (855 kB at the last
  build), so the allow-list ignore file is honoured under the name `Dockerfile.dockerignore`.
  Image 2.08 GB unpacked. No `.env`, no `uv`, no `pytest` in it; of `deploy/` only
  `register-sync.py`.
- Started with the compose file's hardening (uid 10001, read-only root, tmpfs `/tmp` and `$HOME`,
  `cap_drop ALL` + `SYS_CHROOT`, `no-new-privileges`, the seccomp profile, memory and pid
  limits): `/api/health` answered within 2 s and Docker's HEALTHCHECK went healthy; an offline
  run for `nordlys.example` through the API finished with
  8 leads and 4 rejected; PID 1 is `tini`, every process is uid 10001, the only capability in
  the bounding set is `SYS_CHROOT`; writes to `/app`, `/etc` and the browser directory fail with
  "Read-only file system"; the database is on the `/data` volume and survives a restart.
- Chromium with its sandbox **on** renders inside that container (6 of 12 processes in their own
  user namespace, no `--no-sandbox`); it fails without the seccomp profile and fails without
  `SYS_CHROOT`. The same passed when **compose** applied the profile from its relative path.
- `docker compose config` accepts the file and refuses to render without `PHIUTO_DOMAIN` and
  without `PHIUTO_ENV_FILE`; it renders Caddy's ports with `host_ip: 0.0.0.0` and the `searxng`
  dependency with `required: false`. With SearXNG's image made unobtainable, `up -d` failed and
  started nothing — with that flag and without any dependency — and `up -d --no-deps app caddy
  register-sync` brought the other three up. The stack came up under a test project name with Caddy's
  ports remapped — on a Docker without a `phiuto-app` image, so `up` built it first and then
  created `register-sync` from it: `app` healthy, `searxng` reachable from `app` by service name,
  **not** resolvable from `caddy`, nothing but Caddy published.
- `register-sync` in that stack: uid 10001, empty capability sets, read-only root, the same
  `/data` as `app` (it saw the app's database), `app`/`searxng`/`caddy` neither resolvable nor
  reachable from its network; `healthy` within a minute. There it ran with `PHIUTO_OFFLINE=1`,
  which makes it idle. Separately, **with the container's network switched off**: an empty
  volume → "first sync", the sync fails on name resolution, "next attempt in 1 h", `--check`
  exits 1; a fresh index → no sync, and a planted raw download is removed at start; an index
  8 days old → a sync is attempted and the old index stays; 10 days → `--check` exits 1;
  `PHIUTO_REGISTERS=0` → idle and healthy; `docker stop` under 1 s. With a stand-in for the
  download: a second `--once` is refused by the lock (exit 75) without touching the first one's
  files, and a stop in mid-sync ends the child and removes the raw file. **The real download
  was not run.**
- Docker 29.5.3 binds `"80:80"` on `0.0.0.0` **and** `[::]`, and `"0.0.0.0:80:80"` on `0.0.0.0`
  only (`docker port`). What an IPv6 client's address looks like behind the userland proxy was
  not measured — Docker Desktop's port path is not representative.
- The four name-resolution commands of step 9 (proof 1) were run in that stack with a compose
  service name in place of `example.org`: nothing in this work looked up a public name from
  the app image. `nslookup` exists in the pinned Caddy image, `python3` in the SearXNG one.
- The step 8 preflight: prints OK and exits 0 with a good file; with `OPENAI_API_KEY` and
  `PHIUTO_STEALTH` added it exits 1 and lists both. (That day `python -m phiuto serve` still
  started with both set; superseded — on 2026-09-22 it refuses, step 8. Both measurements predate
  `OPENAI_API_KEY` becoming required, docs/adr/0013: today it is `PHIUTO_STEALTH` alone that this
  combination would be refused for, since a set `OPENAI_API_KEY` is no longer a problem.)
- Caddy (pinned image) validates the Caddyfile — after the fix pass with `health_fails 3` and
  `health_passes 1`, which its adapted JSON shows — and starts under `read_only` + `cap_drop ALL` +
  `NET_BIND_SERVICE`. Through it: HTTPS 200 with one HSTS header and no `Server` header; a
  progress stream delivered its first byte in 16 ms and 4 events while the connection was
  open; Caddy-generated 503s carry HSTS; its log held no client IP, URI or header.
- `docker stop` of an idle container: 0.4 s. With a paused run and an open progress stream the
  server of that day took the full 30 s and ended in SIGKILL (it set no graceful-shutdown
  timeout); the database passed `integrity_check` afterwards. Superseded: on 2026-09-22 the
  same case stopped cleanly in 13.8 s ("[Upgrades](#upgrades-and-what-happens-to-runs-in-flight)").
- The DNS finding behind step 9: in a container on a user-defined network started with
  `--dns 10.255.255.53`, the embedded resolver's forwarding sockets (`/proc/net/udp`) had the
  container's address as local and `10.255.255.53:53` as remote — forwarded traffic, which the
  first version of the egress rules would have dropped.
- `egress-firewall.sh`: refuses without root; `--dry-run` works (it reported this workstation's
  own LAN resolver as inside a blocked range — the finding, on the first machine it met). In a
  privileged throwaway
  container (iptables 1.8.11, nf_tables) whose network namespaces stood in for the host,
  `app`, `caddy`, the sync sidecar, a private resolver, a metadata address that also answers
  DNS, a carrier-NAT host and the internet, with a stand-in `DOCKER-USER` chain and DNAT for a
  published port: the first version's rules dropped udp/53 to the private resolver (the finding,
  reproduced); after applying this version on top of them, all 20 connection checks came out as
  designed — metadata, RFC 1918 and carrier-NAT blocked; tcp/53 and udp/53 to the two private
  resolvers open while port 80 on the same addresses stayed blocked and udp/53 to a private
  address that is *not* a resolver stayed blocked; public 80 and 443 open from `app`; from the
  sync subnet 443 and DNS open, public port 80 and private 443 blocked; `app` → `caddy` and
  inbound clients on public and private addresses unaffected. A second run added nothing and
  left `iptables -S` byte-identical; the packet counter of the `169.254.0.0/16` DROP line rose
  from 6 to 8 on one blocked attempt (proof 2 of step 9); `--remove` followed by a fresh apply
  gave the same rule set and the same 20 results; a resolver that disappeared produced one
  WARNING per stale exception and exit 3; `daemon.json` `dns` and `PHIUTO_DNS` were picked up;
  `--remove` left only the stand-in rules and the metadata address reachable again; it refused
  when `DOCKER-USER` was missing. The ip6tables path was exercised for rules only (apply,
  second run identical, remove), without traffic.
- `smoke.py` and `sandbox-probe.py` ran as documented, including their failure paths; both
  passed again on the image of the fix pass (8 leads, 4 rejected; 6 of 12 Chromium processes in
  their own user namespace).

**With the tree as it was that day**, the image still ran the *local* server: `/healthz`
answered 404 (so Caddy, as committed, answered 503 — the proxy test above used a test-only copy
of the Caddyfile without the three health-check lines), a non-loopback `Host` got 421, and a
paused run stayed `awaiting_user` after a restart instead of becoming `interrupted`. All three
are superseded by the 2026-09-22 pass, which used the committed Caddyfile unchanged.

**A second pass on 2026-09-22, late**, on the finished tree, in the same shape (throwaway project,
scratch settings, `PHIUTO_OFFLINE=1`, nothing written into the checkout). It repeated the build
(3.4 s warm — the two expensive layers were cached, legitimately: `uv.lock`, `pyproject.toml` and
`.python-version` had not changed), the keyless smoke test (8 leads, 4 rejected, 2.3 s — the
documented numbers exactly), the whole stack through Caddy, sign-up by an invite link, an offline
run with a canary key in `X-OpenAI-Key` (absent afterwards from all nine files under `/data`), and
every `admin` command. What it added or corrected:

- **The new boot gate holds in the image.** With the terms and privacy links removed and
  `PHIUTO_OFFLINE` unset, the container exited 2 in 0.76 s and named both variables. With
  `OPENAI_LOG=debug` it refused as well, offline included.
- **Stopping with a run parked at review** took 14.4 s with an event stream freshly opened and
  0.45 s once the stream had self-closed (measured at 15.1 s, the documented cap). Both exits were
  143, both far inside the 60 s grace period; after `start`, both parked runs read `interrupted`.
- **Local mode on a published port** answers 403 on `/` and on `/healthz` — see
  "[What hosted mode is](#what-hosted-mode-is)".
- Corrected here from what it measured: the 502-then-503 window, the preflight one-liner's exit
  code, and `head -8` in step 8, which cut the header list off above HSTS.
- One operational note: running step 7's `docker compose build app` **moves the `phiuto-app:latest`
  tag** to the newly built image. If you keep a tagged image as your rollback, tag it by digest or
  by version first.

**Run on 2026-10-06 on two real Linux hosts** (Lima virtual machines on an Apple Silicon Mac, Apple's
Virtualization framework, arm64, no host directory mounted; offline fixtures only): **Ubuntu 24.04.4 LTS** (kernel
6.8.0-134-generic) and **Debian 13** (kernel 6.12.95+deb13-cloud-arm64). Docker 29.8.2 and Compose v5.6.0 were
installed by step 2's commands as written, the backend copied in, and steps 6 to 10 followed as written
(`PHIUTO_MODE=public`, dummy values, `PHIUTO_OFFLINE=1`).

- Step 2 worked unchanged on both, except the first-boot apt lock described there. `docker compose build app`
  (step 7) took 2 min 32 s on Ubuntu; the image was 2.08 GB, as before.
- Compose's `app` came up healthy with the hardening on (`docker-default` AppArmor, the committed seccomp profile,
  `cap_drop ALL` plus `SYS_CHROOT`, `no-new-privileges`, read-only root, tmpfs).
- `sandbox-probe.py`: `SANDBOX PROBE OK` on both (Ubuntu: 6 of 12 processes in their own user namespace,
  `kernel.apparmor_restrict_unprivileged_userns = 1`, no AppArmor denial in the kernel log). `smoke.py`'s public leg
  with `SMOKE_HOST=phiuto.example`: `SMOKE TEST OK (public)`.
- The egress firewall, installed with step 9's commands (the script and the systemd unit): the unit was
  `active (exited)` with status 0, and the proofs passed. Names resolved in `app` and in `register-sync`; the
  metadata address timed out and the `169.254.0.0/16` DROP counter rose (0 to 3); `1.1.1.1:443` answered; this
  host's private default gateway went from "connection refused" (reachable) before the firewall to a timeout after;
  the sync subnet reached tcp/443 and not tcp/80. `prove-egress.sh` is those checks automated: 9 passes, and each of
  five mutations of the live rules (the DNS exception, the metadata rule, the private-range rule, the sync subnet's
  HTTPS-only jump, the whole firewall) made it fail. A packet-level model of the same rules (`firewall-flow-test.sh`,
  27 checks) passed on the image `Dockerfile` pins.
- **The DNS rationale was wrong for Docker's default resolver** (step 9 has the finding): queries left from the host's
  address; only a container with an explicit `--dns` failed without the exception.
- `ufw` enabled with 22, 80 and 443 allowed, together with the unit: rules kept, proofs passed. `systemctl restart
  docker`: the unit (`PartOf=docker.service`) re-applied the rules, proofs passed. A real reboot (Ubuntu): the unit
  was enabled and active, the rules were back, `app` healthy, proofs passed. **There is a window of under a second**
  at boot: Docker restarted `app` at 22:50:43.86 and the unit finished at 22:50:44.54, so for that moment the
  container ran with no firewall (its own address checks and egress proxy are unaffected).
- Drill lever 1 of `docs/security/OPERATIONS-RUNBOOK.md` (pause new scouts) was rehearsed in the built image: the
  pause landed while a scout ran, `/api/health` said `accepting: false` (reason `closing`), a second start got 429,
  the running scout finished `done`, and resuming restored starts.

**Not run by anyone:** a real OpenAI key or a live site through the hosted server (so
nothing about the provider path, cost or speed); a real
certificate from a real CA; the egress rules at a hosting provider (a real VPC resolver and metadata service;
the 2026-10-06 hosts were virtual machines with a private resolver and no metadata service) and with Docker versions
other than 29.8.2; **the register download from the `register-sync` service**, and therefore its memory and disk
use; the Chromium sandbox on your provider's kernel; a stop while a run is fetching or rendering; a restore; an
x86-64 build of the whole image; IPv6; anything on Fly.
