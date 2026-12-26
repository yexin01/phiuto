# Phiuto lead engine — the hosted image (docs/superpowers/specs/2026-09-21-hosted-byok-product-design.md §13).
# Operator guide: backend/DEPLOY.md.
#
#   cd backend && docker build -f Dockerfile -t phiuto-app .
#
# What this file will not do, on purpose (docs/SUPPLY-CHAIN.md):
#   - no `# syntax=` line: that directive pulls an unpinned Dockerfile frontend at build time;
#   - no installer piped into a shell: uv is COPYed out of its official image, tini comes from
#     Debian's signed archive;
#   - no source builds: `uv sync --no-build` installs wheels only, from the committed, hash-pinned
#     uv.lock, and `--locked` fails the build if that lock is stale against pyproject.toml;
#   - no secret and no .env in any layer: configuration arrives at run time
#     (deploy/hosted.env.example). Dockerfile.dockerignore is an allow-list, so a stray .env or
#     var/ (personal data) cannot even enter the build context.
#
# Base images are pinned by INDEX digest (multi-arch: linux/amd64 and linux/arm64 resolve from the
# same pin). Resolved 2026-09-21 with `docker buildx imagetools inspect <image>`:
#   python:3.13-slim-trixie      Python 3.13.15 on Debian 13, image created 2026-09-19
#   ghcr.io/astral-sh/uv:0.11.1  the uv version this repo develops with (docs/adr/0008)
# A digest never moves, so it also never receives a security rebuild. Bumping these two lines is
# a reviewed change with an owner, like a lockfile delta — see DEPLOY.md "Residual risk".
ARG PYTHON_IMAGE=python:3.13-slim-trixie@sha256:8d9d0b8bcf6506481eae4907c18f5e3e7902e629f5f6d684f9e7c32e85e3ddf0
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.11.1@sha256:fc93e9ecd7218e9ec8fba117af89348eef8fd2463c50c13347478769aaedd0ce

FROM ${UV_IMAGE} AS uv

# ── deps: the virtualenv, built from the lock ────────────────────────────────────────────────────
FROM ${PYTHON_IMAGE} AS deps
COPY --from=uv /uv /bin/uv
# UV_PYTHON_DOWNLOADS=0: use the image's interpreter, never fetch another one.
# UV_COMPILE_BYTECODE=1: .pyc files are written now, because the runtime filesystem is read-only.
ENV UV_PYTHON_DOWNLOADS=0 \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_NO_DEV=1 \
    UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app
# backend/ is a *virtual* uv project (no [build-system] in pyproject.toml): there is nothing to
# build or install for the project itself, so this installs the locked dependencies and nothing
# else. --no-install-project states that intent and keeps it true if a build-system ever appears.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=.python-version,target=.python-version \
    uv sync --locked --no-build --no-dev --no-install-project

# ── runtime: no uv, no compiler, no pytest ───────────────────────────────────────────────────────
FROM ${PYTHON_IMAGE} AS runtime
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/app/.venv/bin:$PATH" \
    PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright \
    HOME=/home/phiuto \
    PHIUTO_DATA_DIR=/data \
    # 0.0.0.0 inside the container, which is how anything reaches it — but the app answers only
    # peers on loopback while it runs in LOCAL mode, and a published port does not arrive as one:
    # `docker run -p 127.0.0.1:8000:8000` (the keyless demo) answers 403 unless you add
    # PHIUTO_ALLOW_LAN=1, and then you open http://localhost:8000 on the Docker host itself. The
    # switch opens local mode to no browser on another device (a LAN address gets 421), and it has no
    # sign-in: publish the port on 127.0.0.1 only, and use hosted mode or a tunnel with its own
    # sign-in for another device.
    # Hosted mode has no such switch: it is meant to be reached, and guards itself with accounts,
    # the host allow-list and TLS (DEPLOY.md).
    PHIUTO_HOST=0.0.0.0 \
    PHIUTO_PORT=8000
WORKDIR /app
COPY --from=deps /app/.venv /app/.venv
# Chromium: exactly what `scrapling install` runs (scrapling/cli.py: `playwright install chromium`
# then `playwright install-deps chromium`), minus its TLD-list network refresh and its marker
# file, which only `scrapling install` itself reads. --no-shell skips the headless-shell build:
# Scrapling launches the full `chromium` channel.
# RESIDUAL (DEPLOY.md): this step downloads the Chromium binary from Playwright's CDN. It is tied
# to the hash-pinned playwright wheel only through that wheel's browser revision number; nothing
# in uv.lock or tools/guard verifies the download itself. The apt packages (tini plus Chromium's
# shared libraries) are whatever Debian trixie serves on the build day, verified by apt's
# signatures and not pinned. So two builds on two days are not the same image. Prefer to build
# once, push, and deploy that digest. Building on the server is supported — it is the path
# DEPLOY.md walks through, because this repo has no CI build yet — and it means this residual
# applies again on every rebuild (DEPLOY.md "Residual risk" 2).
RUN apt-get update \
 && apt-get install -y --no-install-recommends tini \
 && python -m playwright install --with-deps --no-shell chromium \
 && rm -rf /var/lib/apt/lists/* \
 && chmod -R a+rX /opt/ms-playwright \
 && useradd --uid 10001 --user-group --create-home --home-dir /home/phiuto \
            --shell /usr/sbin/nologin phiuto \
 && mkdir -p /data \
 && chown 10001:10001 /data
# The code and the synthetic fixtures stay root-owned and read-only to the app user.
# tests/fixtures is runtime data, not test code: PHIUTO_OFFLINE=1 serves its invented web and its
# canned model answers, which is the keyless, network-less smoke test after a deploy.
COPY --chown=root:root phiuto /app/phiuto
COPY --chown=root:root tests/fixtures /app/tests/fixtures
# The weekly refresh of Sweden's company-register index (docs/adr/0012). It is the command of the
# `register-sync` service in deploy/docker-compose.yml, which runs THIS image: baked in, so that
# service mounts nothing from the checkout. Standard library only.
COPY --chown=root:root deploy/register-sync.py /app/deploy/register-sync.py
# A checkout made under a strict umask would otherwise ship files uid 10001 cannot read.
RUN chmod -R a+rX /app/phiuto /app/tests /app/deploy

# /data is the only path that must persist: the control database, one directory per workspace,
# uploads. It holds personal data. A named volume mounted here inherits the uid 10001 ownership.
# $HOME and /tmp are expected to be tmpfs mounts (deploy/docker-compose.yml): Chromium writes its
# profile and, because Playwright passes --disable-dev-shm-usage, its shared memory to /tmp.
VOLUME ["/data"]
USER 10001:10001
EXPOSE 8000

# Standard library only — the image has no curl. /healthz is exempt from the Host allow-list,
# reveals nothing but {"ok": true}, and answers 503 when the control database cannot be read — so
# it is the only probe: no fallback route that could answer 200 while the database is gone.
# Measured 2026-09-22 (Docker 29.5.3): "healthy" about 5 s after start — Docker probes every 5 s
# during the start period.
HEALTHCHECK --interval=30s --timeout=6s --start-period=30s --retries=3 \
  CMD ["python", "-c", "import sys, urllib.request as u\ntry:\n    sys.exit(0 if u.urlopen('http://127.0.0.1:8000/healthz', timeout=4).status == 200 else 1)\nexcept Exception:\n    sys.exit(1)"]

# tini is PID 1: it forwards SIGTERM and reaps the zombie processes a crashed Chromium leaves
# behind. It is baked in so the image behaves the same where `docker run --init` is unavailable.
# Do not also set `init: true` in compose — tini would then not be PID 1.
STOPSIGNAL SIGTERM
ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["python", "-m", "phiuto", "serve", "--host", "0.0.0.0", "--port", "8000"]
