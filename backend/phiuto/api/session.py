"""The demo UI's page, the platform's health check, and the session (``/``, ``/healthz``, ``/api/session``,
``/api/health``) — moved verbatim from ``server.py`` (WP23). What the answers say lives in ``api/views.py``."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .. import auth, history, localprofile, memory, places_google
from ..auth import Principal
from ..config import Settings
from ..control import ControlPlane
from ..hosting import Hosting
from .deps import client_ip
from .errors import Problem
from .registry import Routes
from .responses import JSONResponse
from .views import public_session

routes = Routes()         # registered directly on every app built (api/registry.py)


# ── the workspace and the session as they are answered (moved verbatim from ``server.py``, WP23) ───────────────────────


def workspace_view(request: Request, principal: Principal) -> dict[str, Any]:
    state = request.app.state
    if principal.local or state.control is None:
        return localprofile.read(state.settings)
    workspace = state.control.get_workspace(principal.workspace_id)
    if workspace is None:
        raise Problem(401, "Sign in to continue.", code="sign_in")
    return {"id": workspace.id, "name": workspace.name, "website": workspace.website, "profile": workspace.profile,
            "created_at": workspace.created_at, "terms_version": workspace.terms_version,
            "terms_accepted_at": workspace.terms_accepted_at}


def session_payload(request: Request, principal: Principal | None) -> dict[str, Any]:
    state = request.app.state
    payload = {**public_session(state.settings, state.hosting), "authenticated": principal is not None,
               "user": None, "workspace": None}
    if principal is not None:
        view = workspace_view(request, principal)
        payload["user"] = {"email": principal.email}
        payload["workspace"] = {key: view[key] for key in ("id", "name", "website", "profile")}
    # the UI offers its button only where the route would answer; absent everywhere else, the public server included
    if places_google.enabled(state.settings, internet_facing=state.hosting.internet_facing):
        payload["maps_check"] = True
    # off: the page must not promise that companies are skipped, or that a bad fit counts against its source
    payload["memory"], payload["history"] = memory.remembers(state.settings), history.remembers(state.settings)
    return payload



def install(app: FastAPI) -> None:
    routes.install(app)



UI_DIR = Path(__file__).resolve().parents[1] / "ui"


# ── health, session, the UI ──────────────────────────────────────────────────


@routes.get("/")
async def index(request: Request) -> FileResponse:
    """The demo UI's page — the local demo's and the hosted product's. A public server serves no page: the scout
    lives on the site, and ``/ui`` is not even mounted there (``create_app``; ledger Ruling 51)."""
    if request.app.state.hosting.public:
        raise StarletteHTTPException(404)
    return FileResponse(UI_DIR / "index.html", headers={"Cache-Control": "no-store"})


@routes.get("/healthz")
def healthz(request: Request) -> JSONResponse:
    """For the platform's health check: says nothing but whether the process can reach its database."""
    control: ControlPlane | None = request.app.state.control
    try:
        ok = control.ping() if control is not None else True
    except Exception:  # noqa: BLE001 — a closed or locked database is "not healthy", not a traceback
        ok = False
    return JSONResponse({"ok": ok}, status_code=200 if ok else 503)


@routes.get("/api/session")
def session(request: Request) -> JSONResponse:
    """Never 401: the UI asks this first to learn the mode and whether anyone is signed in. When
    someone is, the cookie is set again so the browser's copy slides with the server-side expiry."""
    state = request.app.state
    principal = auth.resolve_principal(request, state.control, state.hosting)
    try:
        payload = session_payload(request, principal)
    except HTTPException:       # the workspace went away between the two reads: that is "nobody is signed in"
        principal, payload = None, session_payload(request, None)
    response = JSONResponse(payload)
    if principal is not None and state.hosting.hosted:
        token = auth.session_token(request, state.hosting)
        auth.set_session_cookie(response, state.hosting, token, max_age_s=_session_seconds_left(state, token))
    return response


def _session_seconds_left(state: Any, token: str) -> int | None:
    """What the session row has left — which sliding keeps inside its absolute lifetime — so the
    re-issued cookie never claims more than the server will honour (day 89 of 90 is one day)."""
    found = state.control.get_session(token) if state.control is not None else None
    if found is None:
        return None
    now = (state.clock or (lambda: datetime.now(timezone.utc)))()
    try:
        return max(1, int((datetime.fromisoformat(found[0].expires_at) - now).total_seconds()))
    except (TypeError, ValueError):
        return None


@routes.get("/api/health")
async def health(request: Request) -> dict[str, Any]:
    """The public part of ``/api/session`` under the name the first UI and ``deploy/smoke.py`` call —
    unauthenticated in hosted mode too, so it must hold to the same rule ``public_session`` does
    (spec §4.2): local mode gets every key it has always returned, an internet-facing server (hosted or
    public) none of the six that would otherwise hand an anonymous caller what ``/api/session`` withholds —
    which models the operator's key runs included (HANDOFF §5 "Legacy surface").

    ``async``, so it runs on the event loop (ledger Ruling 31): the supervisor's admission state, which the public
    health answer reads, is loop-affine — from the thread pool, a walk over the live runs could meet the dict
    changing size under it.

    Public mode adds whether a scout started by THIS caller now would be admitted — ``accepting`` and ``reason``,
    one of the seven ``publicplane.AdmissionReason`` words, the caller's own two (``visitor_busy``,
    ``visitor_share``) included — and never a euro: the scout's page says it in its own words. The privacy notice's
    address is in the session part (``privacy_notice_url``), as in every mode."""
    s: Settings = request.app.state.settings
    hosting: Hosting = request.app.state.hosting
    payload = public_session(s, hosting)
    if not hosting.internet_facing:
        payload.update(models={"strong": s.model_strong or "auto", "fast": s.model_fast or "auto"},
                       has_key=bool(s.openai_api_key), default_n_leads=s.default_n_leads, max_n_leads=s.max_n_leads,
                       budget_eur=s.budget_eur, max_minutes=s.max_minutes)
    if hosting.public:
        accepting, reason = await request.app.state.public.admission_state_for(client_ip(request))
        payload.update(accepting=accepting, reason=reason)
    return payload
