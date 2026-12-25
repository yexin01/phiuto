"""``/api/runs/{run_id}/leads/{lead_id}/maps-check`` — the Google Maps check on one lead (``phiuto/places_google.py``,
docs/adr/0022). The owner's routes only: nothing of this is public, and what Google says is answered and forgotten."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from fastapi import Depends, FastAPI, Request

from .. import places_google
from ..auth import Principal
from ..store import Store
from .deps import MapsCheck, enforce, maps_check, require_principal, run_or_404, store_of
from .errors import Problem
from .registry import Routes
from .responses import JSONResponse

routes = Routes()         # registered directly on every app built (api/registry.py)

_PATH = "/api/runs/{run_id}/leads/{lead_id}/maps-check"
_OFF = "The Google Maps check is not switched on here."


def install(app: FastAPI) -> None:
    routes.install(app)


def _company(store: Store, run_id: str, lead_id: str) -> dict[str, Any]:
    """The company of a lead of THIS run, or the 404 a stranger's run or lead gets."""
    result = run_or_404(store, run_id).get("result") or {}
    for lead in result.get("leads") or []:
        if isinstance(lead, dict) and lead.get("id") == lead_id and isinstance(lead.get("company"), dict):
            return lead["company"]
    raise Problem(404, "There is no such lead in this run.", code="not_found")


@routes.post(_PATH)
async def check_on_google_maps(request: Request, run_id: str, lead_id: str,
                               principal: Principal = Depends(require_principal),
                               maps: MapsCheck = Depends(maps_check)) -> JSONResponse:
    store = store_of(request, principal)
    company = _company(store, run_id, lead_id)       # first: another workspace's lead is "no such lead", switched on or not
    if not places_google.enabled(maps.settings, internet_facing=maps.internet_facing):
        raise Problem(409, _OFF, code="maps_check_off")
    enforce(request, "maps_check.workspace", principal.workspace_id)
    try:
        listing = await places_google.check(store, maps.settings, run_id=run_id, company=company,
                                            transport=maps.transport)
    except places_google.Refused as refused:
        raise Problem(refused.status, refused.message, code=refused.code) from None
    answer = {"found": False} if listing is None else {"found": True, "google": asdict(listing)}
    return JSONResponse(answer, headers={"Cache-Control": "no-store"})


@routes.delete(_PATH)
def forget_the_place(request: Request, run_id: str, lead_id: str,
                     principal: Principal = Depends(require_principal)) -> JSONResponse:
    """Removes the stored place ID. Works with the check switched off too: what was stored can always be removed."""
    store = store_of(request, principal)
    company = _company(store, run_id, lead_id)
    return JSONResponse({"removed": places_google.unlink(store, company)}, headers={"Cache-Control": "no-store"})
