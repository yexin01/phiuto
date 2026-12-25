"""Standing scouts (``watch.py``, docs/adr/0025): ``/api/watches*``. Local mode only — a hosted or public server answers
every one of these 404, because whose key would pay for an unattended run there is not decided."""

from __future__ import annotations

from typing import Any, Callable, TypeVar

from fastapi import Depends, FastAPI, Request

from .. import watch
from ..auth import Principal
from ..store import Store
from .bodies import ConfirmBody, WatchBody, WatchTermsBody, refuse_unstorable
from .deps import (ENGINE_ID, app_moment, app_runs, app_settings, enforce, local_only, require_principal,
                   store_of)
from .errors import Problem
from .registry import Routes
from .responses import JSONResponse

R = TypeVar("R")


routes = Routes(dependencies=[Depends(local_only)])

_STATUS = {"not_found": 404, "bad_terms": 422}       # any other refusal is a conflict with how things stand


def install(app: FastAPI) -> None:
    routes.install(app)


def _asked(call: Callable[[], R]) -> R:
    try:
        return call()
    except watch.WatchRefused as exc:
        raise Problem(_STATUS.get(exc.code, 409), str(exc), code=exc.code) from None


def _scout(watch_id: str) -> str:
    if not ENGINE_ID.fullmatch(watch_id):
        raise Problem(404, "There is no such standing scout in this workspace.", code="not_found")
    return watch_id


def _view(request: Request, store: Store) -> JSONResponse:
    return JSONResponse(watch.listing(store, app_settings(request), app_moment(request)))


@routes.get("/api/watches")
def list_watches(request: Request, principal: Principal = Depends(require_principal)) -> JSONResponse:
    return _view(request, store_of(request, principal))


@routes.post("/api/watches")
def create_watch(request: Request, body: WatchBody,
                 principal: Principal = Depends(require_principal)) -> JSONResponse:
    """Without ``confirm``: 409 ``confirm_needed``, whose detail is the terms in words and whose answer writes nothing."""
    refused = refuse_unstorable(body.model_dump(), "body")
    if refused:
        return refused
    store, settings = store_of(request, principal), app_settings(request)
    run = store.get_run(body.run_id) if ENGINE_ID.fullmatch(body.run_id) else None
    terms = watch.default_terms(settings, run, body.cadence_days, body.budget_eur, body.max_minutes, body.month_cap_eur)
    watch_id = _asked(lambda: watch.create(store, settings, body.run_id if run else "", terms, confirm=body.confirm,
                                           now=app_moment(request)))
    return JSONResponse({"id": watch_id}, status_code=201)


@routes.patch("/api/watches/{watch_id}")
def change_watch(request: Request, watch_id: str, body: WatchTermsBody,
                 principal: Principal = Depends(require_principal)) -> JSONResponse:
    store = store_of(request, principal)
    _asked(lambda: watch.change(store, app_settings(request), _scout(watch_id), **body.model_dump()))
    return _view(request, store)


@routes.post("/api/watches/{watch_id}/approve")
def approve_watch(request: Request, watch_id: str, body: ConfirmBody,
                  principal: Principal = Depends(require_principal)) -> JSONResponse:
    store = store_of(request, principal)
    _asked(lambda: watch.approve(store, app_settings(request), _scout(watch_id), confirm=body.confirm,
                                 now=app_moment(request)))
    return _view(request, store)


@routes.post("/api/watches/{watch_id}/pause")
def pause_watch(request: Request, watch_id: str,
                principal: Principal = Depends(require_principal)) -> JSONResponse:
    store = store_of(request, principal)
    _asked(lambda: watch.pause(store, _scout(watch_id)))
    return _view(request, store)


@routes.post("/api/watches/{watch_id}/resume")
def resume_watch(request: Request, watch_id: str,
                 principal: Principal = Depends(require_principal)) -> JSONResponse:
    store = store_of(request, principal)
    _asked(lambda: watch.resume(store, _scout(watch_id), app_moment(request)))
    return _view(request, store)


@routes.post("/api/watches/{watch_id}/run")
async def run_watch(request: Request, watch_id: str,
                    principal: Principal = Depends(require_principal)) -> JSONResponse:
    """Run now, under the same ceilings and the same admission as a scheduled run. ``outcome`` says what happened."""
    enforce(request, "run_start.workspace", principal.workspace_id)
    store, settings = store_of(request, principal), app_settings(request)
    now = app_moment(request)
    _asked(lambda: watch.run_now(store, _scout(watch_id), now))
    start = watch.starter(app_runs(request), user_id=principal.user_id, workspace_id=principal.workspace_id)
    ticks = watch.run_due(store, settings, start, now=now, only=watch_id)
    tick = ticks[0] if ticks else watch.Tick(watch_id, "busy" if settings.has_key else "no_key")
    return JSONResponse({"outcome": tick.outcome, "run_id": tick.run_id})


@routes.delete("/api/watches/{watch_id}")
async def delete_watch(request: Request, watch_id: str,
                       principal: Principal = Depends(require_principal)) -> dict[str, Any]:
    """The scout goes, and a run it has in progress here is cancelled. What it spent stays counted."""
    store = store_of(request, principal)
    running = _asked(lambda: watch.remove(store, _scout(watch_id)))
    if running:
        app_runs(request).cancel(principal.workspace_id, running)
    return {"ok": True}
