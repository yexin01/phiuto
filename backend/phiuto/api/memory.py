"""Taking a mark back, and the companies a workspace remembers (docs/adr/0024). Recording a mark is the outcome route in
``runs``. Signed-in routes only: none is under ``/api/public/``, and a public scout neither reads nor writes the memory.
A company is named in the request body, not in the path: a domain is not an id of this workspace, and two workspaces
hold the same ones."""

from __future__ import annotations

from typing import Any

from fastapi import Depends, FastAPI, Request

from .. import marks, memory
from ..auth import Principal
from .bodies import CompanyBody, SnoozeBody, refuse_unstorable
from .deps import app_settings, require_principal, run_or_404, store_of
from .errors import Problem
from .registry import Routes
from .responses import JSONResponse

routes = Routes()

_NOT_REMEMBERED = "This company is not remembered in this workspace."


def install(app: FastAPI) -> None:
    routes.install(app)


def lead_id_or_404(lead_id: str) -> str:
    """A lead id as a path may give it: short and printable, or there is no such lead."""
    if not 0 < len(lead_id) <= 64 or not lead_id.isascii() or not lead_id.isprintable():
        raise Problem(404, "There is no such lead in this run.", code="not_found")
    return lead_id


@routes.delete("/api/runs/{run_id}/leads/{lead_id}/outcome")
def remove_outcome(request: Request, run_id: str, lead_id: str,
                   principal: Principal = Depends(require_principal)) -> dict[str, bool]:
    """``ok`` False: the lead had no mark to take back."""
    store = store_of(request, principal)
    run_or_404(store, run_id)
    return {"ok": marks.withdraw(store, app_settings(request), run_id, lead_id_or_404(lead_id),
                                 actor=principal.user_id)}


@routes.get("/api/memory")
def list_memory(request: Request, principal: Principal = Depends(require_principal)) -> dict[str, Any]:
    """``enabled`` False: ``PHIUTO_MEMORY`` is off, and no run skips anything."""
    store = store_of(request, principal)
    return {"enabled": memory.remembers(app_settings(request)), "companies": memory.companies(store)}


@routes.post("/api/memory/forget")
def forget_company(request: Request, body: CompanyBody,
                   principal: Principal = Depends(require_principal)) -> JSONResponse:
    store = store_of(request, principal)
    refused = refuse_unstorable(body.model_dump(mode="json"), "body")
    if refused:
        return refused
    if not memory.forget(store, body.company_key):
        raise Problem(404, _NOT_REMEMBERED, code="not_found")
    return JSONResponse({"ok": True})


@routes.post("/api/memory/snooze")
def snooze_company(request: Request, body: SnoozeBody,
                   principal: Principal = Depends(require_principal)) -> JSONResponse:
    store = store_of(request, principal)
    refused = refuse_unstorable(body.model_dump(mode="json"), "body")
    if refused:
        return refused
    try:
        found = memory.snooze(store, body.company_key, body.until)
    except ValueError as exc:
        raise Problem(422, str(exc), code="validation") from None
    if not found:
        raise Problem(404, _NOT_REMEMBERED, code="not_found")
    return JSONResponse({"ok": True})
