"""The API and UI host — one code path for the local demo and the hosted product (``docs/adr/0011``).

``PHIUTO_MODE=local`` is the demo ``docs/adr/0009`` describes: loopback only, no login, the key from
``backend/.env``, one implicit workspace whose directory is the data dir, so ``var/phiuto.sqlite3``
keeps working. ``PHIUTO_MODE=hosted`` is the product for external clients: accounts, one workspace
per client, every run spending the **operator's own** OpenAI key from the environment
(``docs/superpowers/specs/2026-09-23-phiuto-key-zero-cost-client-design.md`` §12).
Every request resolves to a :class:`~phiuto.auth.Principal`; in local mode it is synthetic, which is what keeps the
two modes on one set of routes.

What this module is, and is not:

* It **wires**. The rules live where they can be tested without an app — ``auth.py`` (host, CSRF,
  headers, rate limits, passwords), ``control.py`` (accounts, sessions, the global erasure index),
  ``tenancy.py`` (workspaces, the run supervisor, clamps), ``documents.py`` (what may be read and
  what may be kept), ``keycheck.py`` (what a provider error means for the client).
* **The workspace comes from the session and only from the session.** No route takes a workspace
  id. A run or document id that is not in the caller's workspace is 404, never 403 — isolation is
  by file (one SQLite database per workspace), so another tenant's id simply does not exist here.
* **One key, the operator's.** ``OPENAI_API_KEY`` from the environment in both modes (the spec above, §12).
  Nothing key-shaped is read from a request, written anywhere or held by the browser.
* **Errors are sentences.** ``{"detail": "<what happened and what to do>", "code": "<for the UI>"}``.
  A validation error names field paths and nothing else: FastAPI's default echoes the request body,
  and a body can hold a secret.

Request guards run in the order spec §5.2 gives: body cap → host → CSRF → (rate limit) → route — with,
in local mode, a loopback-peer check before the host (the Host header alone is the client's word), and
the security headers go on every response, the refusals and the 500 included. They are a pure ASGI
middleware rather than ``BaseHTTPMiddleware`` so an event stream is never buffered.

``PHIUTO_MODE=public`` (the v1.0 scout) has no principal at all: every route here that needs one answers 404
``public_mode``, the anonymous scout's routes are ``api/public.py``'s (on a share token, through
``publicplane``, every answer through ``publicview``), the site's origin is granted CORS, and the demo UI is not
served. The HTTP layer's shared parts live in ``phiuto/api/`` and are re-imported here under their old names.

The server's parts (WP23): the guards are api/middleware.py; the routes are one module per area under api/ —
session, accounts, workspace, documents, runs, then the public public and booking — installed
in that order by api.install; a request's bodies and how a refused one is answered are api/bodies.py; the
local workspace's file is localprofile.py and the recruiting policy policy.py. What stays here is the app's life:
the lifespan, the retention sweep, the boot self-test and create_app. Nothing under api/ imports this module.
"""

from __future__ import annotations

import asyncio
import logging
from collections import Counter
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timezone
from typing import Any, AsyncIterator

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import __version__, api, auth, keycheck, redact, tenancy, watch
from .api.bodies import validation_problem
from .api.errors import http_problem
from .api.middleware import Guards, _RefusalLog, refusal_ticks
from .api.projections import Projections
from .api.responses import JSONResponse
from .api.session import UI_DIR
from .config import Settings, env_flag, get_settings, load_env
from .hosting import Hosting, load_hosting
from .publicplane import LocalPublicPlane, ScoutRef
from .tenancy import Runs

# Importable from here, as the tests and the CLI have always read them (the parts above moved in WP23)
from .api.bodies import field_errors as _field_errors, website_or_400 as _website  # noqa: F401
from .api.deps import store_of as _store  # noqa: F401
from .api.errors import Problem  # noqa: F401
from .api.middleware import MAX_JSON_BODY  # noqa: F401
from .policy import recruiting_refusal  # noqa: F401

log = logging.getLogger("phiuto.server")

SWEEP_EVERY_S = 24 * 60 * 60
RECONCILE_EVERY_S = 60
# what a start-up key check can answer that says nothing about the key or the account: the provider is down, out of
# reach or throttling at this moment
_PASSING_FAULTS = ("unreachable", "rate_limited")


# ── the app ──────────────────────────────────────────────────────────────────


def _sweep_once(app: FastAPI) -> dict[str, int]:
    swept = app.state.runs.sweep_all(results=app.state.hosting.internet_facing)
    if app.state.control is not None:
        swept["expired_tokens"] = app.state.control.purge_expired()
    log.info("retention sweep: %s", swept)
    return swept


async def _sweep(app: FastAPI) -> None:
    """The retention sweep, in its thread — then, in public mode, the anonymous scouts past their own
    retention, on the event loop, because only the supervisor knows which of them are still running.

    Raises nothing but its own cancellation, and each half fails on its own: an error in the first (a
    locked control plane in ``purge_expired``, outside the per-workspace isolation) must not skip the
    second, or one persistent fault would keep every anonymous scout past its retention. The error's
    type is logged, never its text; the next sweep — daily, after the one at boot — tries both again.
    What the public routes kept of each scout the sweep removed is forgotten with it (B2f review m-6)."""
    try:
        await asyncio.to_thread(_sweep_once, app)
    except Exception as exc:  # noqa: BLE001 — the other half, and every later sweep, must still run
        log.error("the retention sweep failed: %s; the next sweep will try again", type(exc).__name__)
    if app.state.hosting.public:
        swept: list[tuple[str, str]] = []
        try:
            deleted = await app.state.runs.sweep_public(swept=swept)
        except Exception as exc:  # noqa: BLE001 — as above
            log.error("the anonymous retention sweep failed: %s; the next sweep will try again", type(exc).__name__)
        else:
            log.info("anonymous retention sweep: %d scout(s) deleted", deleted)
        for ws_id, run_id in swept:             # this process's plane resolves a link to exactly this ScoutRef
            app.state.projections.forget(ScoutRef(ws_id, run_id))


async def _sweep_daily(app: FastAPI) -> None:
    """The first sweep as soon as the server is up, then one every SWEEP_EVERY_S — all of it behind the open port
    (audit, B1c review R9): at boot it walked every stored scout before the server listened, so a large store
    delayed readiness, and the platform's health probe with it."""
    while True:
        await _sweep(app)
        await asyncio.sleep(SWEEP_EVERY_S)


async def _close_lost_runs(app: FastAPI) -> None:
    """Once every RECONCILE_EVERY_S, runs that ended without being able to say so are closed
    (``Runs.reconcile_lost``). In a thread: an erasure can hold a workspace's store for a while."""
    while True:
        await asyncio.sleep(RECONCILE_EVERY_S)
        try:
            closed = await asyncio.to_thread(app.state.runs.reconcile_lost)
        except Exception as exc:  # noqa: BLE001 — the next minute tries again
            log.error("lost runs could not be looked for: %s", type(exc).__name__)
        else:
            if closed:
                log.warning("%d run(s) had stopped without finishing; they are now marked interrupted", closed)


_UNSENDABLE = ("{mode} mode cannot start: the crawler's User-Agent cannot be sent. A run's User-Agent and its "
               "open-data User-Agent are built from PHIUTO_CONTACT_URL, PHIUTO_USER_AGENT and PHIUTO_CONTACT, and "
               "each must be printable ASCII: a header that cannot be encoded fails every fetch of every run.")


def _crawler_headers_sendable(settings: Settings, hosting: Hosting) -> None:
    """The boot self-test of audit boot-03: build the two User-Agent headers a run of this server sends — exactly as
    a run gets them (``tenancy.run_settings``) — and encode them as ASCII, as httpx and curl_cffi will. The boot
    gates check each variable (``hosting._contact``, ``_hosted_fields``); this is what stops a server whose headers
    they did not reach (a hand-built ``Hosting``, a ``Settings`` field) before a visitor's scout dies of it."""
    per_run = tenancy.run_settings(settings, hosting, settings.data_dir)
    for header in (per_run.user_agent, per_run.open_data_user_agent):
        try:
            header.encode("ascii")
        except UnicodeEncodeError:
            raise RuntimeError(_UNSENDABLE.format(mode=hosting.mode.capitalize())) from None
        if not header.isprintable():
            raise RuntimeError(_UNSENDABLE.format(mode=hosting.mode.capitalize()))


WATCH_TICK_S = 300        # how often a server with PHIUTO_SCHEDULER looks for standing scouts that are due


def _tick_standing(app: FastAPI, *, reconcile_only: bool = False) -> None:
    """Local mode's standing scouts (watch.py): clear the claims nothing stands behind and, unless told only to do
    that, start what is due. A fault is logged by its type: the server starts, and the next tick tries again."""
    state = app.state
    try:
        now = state.clock() if state.clock else datetime.now(timezone.utc)
        store = state.workspaces.store_for(tenancy.LOCAL)
        if reconcile_only:
            watch.reconcile(store, now)
        else:
            for tick in watch.run_due(store, state.settings, watch.starter(state.runs), now=now):
                # nobody sees a tick's answer here; a busy workspace, or one at its ceiling, answers the same every time
                if tick.outcome not in {"started", "busy", "spend_ceiling"}:
                    log.warning("standing scout %s did not run: %s", tick.watch_id, tick.outcome)
    except Exception as exc:  # noqa: BLE001 — see the docstring
        log.error("the standing scouts could not be looked after: %s", type(exc).__name__)


async def _standing_scouts(app: FastAPI) -> None:
    while True:
        _tick_standing(app)
        await asyncio.sleep(WATCH_TICK_S)


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    state = app.state
    settings, hosting = state.settings, state.hosting
    redact.install_log_scrubbing()
    if hosting.internet_facing:
        _crawler_headers_sendable(settings, hosting)
    if hosting.sandbox_off_acknowledged:
        # the operator's recorded decision (hosting._sandbox_answer; B1c REVISION 6), said at every boot so it is
        # never forgotten
        log.warning("chromium sandbox OFF, acknowledged (PHIUTO_CHROMIUM_SANDBOX=0, "
                    "PHIUTO_ACK_UNSANDBOXED_CHROMIUM=1): this server renders pages it did not choose in a Chromium "
                    "without its sandbox (DEPLOY.md step 10).")
    scouts: asyncio.Task[None] | None = None
    # internet-facing (hosted, public): control.sqlite3 + Stores on the secret-derived pepper and the
    # global erasure index; local: no control plane, and the one Store keeps the pepper its own file holds
    state.control, state.workspaces = tenancy.open_tenancy(settings, hosting, clock=state.clock)
    if hosting.internet_facing and not settings.offline:
        # Once, as the operator: a key the provider rejects, or an account with no credit, serves
        # nobody, and finding that out on a client's first run is the wrong moment. The same
        # fail-closed rule as every hosting check — refuse to start, say why. A fault that passes
        # is not one of those: share links, results, deletion and sign-in call no provider, and a
        # restart during an outage must not take them down. A run meets a fault of the key itself
        # as every run does (llm.py). Offline fixtures reach no provider and skip the check,
        # exactly as they skip the terms-URL check.
        report = await keycheck.check_key(settings.openai_api_key, http_client=state.key_check_client,
                                          strong_models=[settings.model_strong] if settings.model_strong else None)
        if report.ok:
            log.info("startup key check: ok (%s)", report.code)
        elif report.code in _PASSING_FAULTS:
            log.warning("startup key check could not be done (%s); starting without it", report.code)
        else:
            raise RuntimeError(f"OPENAI_API_KEY was refused at startup — {report.code}: {report.message}. "
                               f"{hosting.mode.capitalize()} mode cannot start on a key that does not work.")
    # public mode's supervisor keeps each anonymous run's workspace and cost in the control plane
    state.runs = Runs(state.workspaces, settings, hosting, engine_factory=state.engine_factory, clock=state.clock,
                      control=state.control)
    interrupted = state.runs.reconcile_on_boot()
    if interrupted:
        log.warning("%d run(s) were in progress when the server last stopped; they are now marked interrupted",
                    interrupted)
    # the public routes' one collaborator (publicplane.py): this process's supervisor and workspaces, unless a test
    # put a plane of its own there before the app started
    own_plane = state.public is None
    if own_plane:
        state.public = LocalPublicPlane(state.runs, state.workspaces)
    # the public routes' kept projections and the threads every projection runs on (api/projections.py)
    state.projections = Projections()
    # retention at boot, then daily (identity/12 §6.4), in the background (_sweep_daily); a sweep that fails is logged and
    # never keeps every tenant offline (_sweep does not raise). A local server clears the page cache only
    sweeper = asyncio.create_task(_sweep_daily(app))
    closer = asyncio.create_task(_close_lost_runs(app))
    if not hosting.internet_facing:
        _tick_standing(app, reconcile_only=True)        # after the runs' own reconcile: stale claims go at boot
        if settings.scheduler:
            scouts = asyncio.create_task(_standing_scouts(app))
    ticker = asyncio.create_task(refusal_ticks(state.refusals))
    try:
        yield
    finally:
        for task in (sweeper, closer, scouts, ticker):
            if task is not None:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
        state.refusals.flush(final=True)        # what the last tick did not write, before the process goes
        await state.runs.shutdown()
        state.projections.close()
        state.projections = None
        if own_plane:
            state.public = None
        if state.control is not None:
            state.control.close()


def create_app(settings: Settings | None = None, hosting: Hosting | None = None) -> FastAPI:
    """The application. ``settings`` and ``hosting`` default to what the environment says
    (``load_hosting`` raises ``HostingConfigError`` for a misconfigured hosted mode — a half-configured
    internet-facing service must not start).

    Collaborators live on ``app.state``: ``settings``, ``hosting``, ``limiter`` from the start;
    ``control`` (``None`` in local mode), ``workspaces``, ``runs``, ``public`` (the public routes'
    ``publicplane.PublicPlane``) and ``projections`` (their ``api.projections.Projections``) once the lifespan has
    run. A test may replace, before the app starts: ``limiter`` (an injected clock), ``clock`` (the control plane's
    and the run supervisor's), ``engine_factory``, ``llm_factory``, ``key_check_client`` (an ``httpx.AsyncClient`` on a
    ``MockTransport`` for the hosted boot key check; ``None`` builds the SDK's own), ``public`` (a plane of
    its own; ``None`` builds the local one), ``booking_transport`` (the ``httpx`` transport of a booking
    verification's call to Calendly, ``api/booking.py``; ``None`` is httpx's own) and ``allow_lan``
    (``PHIUTO_ALLOW_LAN``: local mode answering peers that are not loopback).

    Every route is installed in every mode: the public ones answer 404 ``not_public`` on a server that is not
    public (``api/deps.public_only``). In public mode the site's origin (``Hosting.client_origin``) is granted
    CORS — that origin only, no credentials — by a middleware OUTSIDE ``Guards``, so a refusal of theirs is one
    the site's page can read; and the demo UI is not served at all."""
    hosting = load_hosting() if hosting is None else hosting
    settings = get_settings() if settings is None else settings

    # default_response_class: every JSON answer renders through json_text, so one unencodable string
    # in a stored row cannot turn a run, its export or the workspace export into a 500 for good
    app = FastAPI(title="Phiuto lead engine", version=__version__, lifespan=_lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None, default_response_class=JSONResponse)
    state = app.state
    state.settings, state.hosting = settings, hosting
    state.limiter = auth.RateLimiter()
    env = load_env()
    # the operator's opt-in (spec §5.2), as Hosting read it — the one reader, which public mode refuses it in
    state.client_ip_header = hosting.client_ip_header
    # local mode answers loopback peers only (Guards); the operator may drop that check for a container's published port
    state.allow_lan = env_flag(env, "PHIUTO_ALLOW_LAN")
    state.clock = None
    state.engine_factory = None
    state.llm_factory = _make_llm
    # None means keycheck.check_key builds its own httpx client; a test injects one on a MockTransport
    # before the app starts (create_app runs before the lifespan, so this is always set by then).
    state.key_check_client = None
    # the transport of the one call a booking verification makes to Calendly (api/booking.py); None is httpx's own,
    # a test puts a MockTransport here
    state.booking_transport = None
    state.transcribing = set()
    state.upload_slots = Counter()           # workspace → uploads being received right now
    state.upload_bytes = 0                   # bytes held by every upload being received
    state.upload_held = Counter()            # workspace → the part of upload_bytes its uploads hold
    state.upload_locks = {}                  # workspace → the lock the quota re-check and the write share
    state.exporting = set()                  # workspaces whose export is being read or rendered right now
    state.event_streams = Counter()          # workspace → its signed-in event streams open right now (api/runs.py)
    state.control = state.workspaces = state.runs = state.public = state.projections = None
    state.refusals = _RefusalLog()           # Guards' refusal counts; the lifespan flushes them (refusal_ticks)

    app.add_exception_handler(StarletteHTTPException, http_problem)        # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, validation_problem)  # type: ignore[arg-type]
    app.add_middleware(Guards, refusals=state.refusals)
    if hosting.public and hosting.client_origin:
        # added after Guards, so it is the OUTER one: a 403, 413, 429 or 500 of Guards' still carries the header
        # the site's page needs to read it. A preflight is answered here — it carries no body, is not charged to
        # default.ip and skips the host check, as any CORS preflight before its request.
        app.add_middleware(CORSMiddleware, allow_origins=[hosting.client_origin],
                           allow_methods=["GET", "POST", "PUT", "DELETE"],
                           allow_headers=[auth.CSRF_HEADER, "Content-Type", "Last-Event-ID", "X-Phiuto-Delete"],
                           expose_headers=["Retry-After"], allow_credentials=False, max_age=600)
    api.install(app)
    if not hosting.public:
        # scripts are served as files, never inlined, so the CSP can forbid inline script outright
        app.mount("/ui", StaticFiles(directory=UI_DIR), name="ui")
    return app


def _make_llm(settings: Settings, budget_eur: float) -> Any:
    from .engine import make_llm      # the same factory a run uses: OfflineLLM on fixtures, OpenAILLM otherwise

    return make_llm(settings, budget_eur)


_app: FastAPI | None = None


def __getattr__(name: str) -> Any:
    """``phiuto.server:app`` for uvicorn — built on first use rather than at import, so importing
    :func:`create_app` (a test, the CLI) neither reads ``backend/.env`` nor creates ``var/``."""
    global _app
    if name == "app":
        if _app is None:
            _app = create_app()
        return _app
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
