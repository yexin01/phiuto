"""The workspace (spec §5.6): ``/api/workspace*`` — read, change, export, delete — and ``/api/erase``. Moved verbatim from
``server.py`` (WP23). The local workspace's small file is ``localprofile.py``."""

from __future__ import annotations

import asyncio
import sqlite3
from typing import Any, Iterator

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from pydantic import ValidationError

from .. import auth, keycheck, localprofile, tenancy
from ..auth import Principal
from ..control import ControlError
from ..models import RunOptions
from ..named import NAME_TOO_SHORT, can_erase
from ..store import NOT_AN_ADDRESS, Store, is_company_address
from ..tenancy import RunRefused
from .accounts import check_password
from .bodies import DeleteWorkspaceBody, EraseBody, WorkspacePatch, invalid, refuse_unstorable, website_or_400
from .deps import audit, enforce, give_back, hosted_only, require_principal, store_of
from .errors import Problem, from_refusal
from .registry import Routes
from .responses import HeldStream, JSONResponse, attachment, json_pieces
from .session import workspace_view

routes = Routes()         # registered directly on every app built (api/registry.py)


def install(app: FastAPI) -> None:
    routes.install(app)


# The workspace export reads and renders every run, ledger and document of a workspace: seconds of CPU, a run or a
# document in memory at a time. One export per workspace at a time, EXPORTS_AT_ONCE in the whole process, off the event
# loop — and a rate scope of its own (auth.AMENDED_RATE_LIMITS). A client that stops reading loses its place after
# middleware.SEND_IDLE_S, one that reads slowly after EXPORT_MAX_S: at 1 Mbit/s that is 200 MB.
EXPORTS_AT_ONCE = 8
EXPORT_MAX_S = 1_800.0
_EXPORT_BUSY = "An export of this workspace is already being prepared. Wait for it to finish, then try again."
_EXPORTS_BUSY = "Phiuto is preparing other exports at the moment. Try again in a minute."
_ERASURE_UNFINISHED = ("The erasure did not finish: something could not be written. What it had removed stays removed. "
                       "File it again to complete it.")


# ── the workspace (spec §5.6) ────────────────────────────────────────────────


@routes.get("/api/workspace")
def get_workspace(request: Request, principal: Principal = Depends(require_principal)) -> dict[str, Any]:
    store = store_of(request, principal)
    return {**workspace_view(request, principal),
            "usage": {"documents": len(store.list_documents()), "documents_bytes": store.documents_bytes(),
                      "active_runs": len(store.active_run_ids())}}


@routes.patch("/api/workspace")
def patch_workspace(request: Request, body: WorkspacePatch,
                    principal: Principal = Depends(require_principal)) -> Response:
    state = request.app.state
    refused = refuse_unstorable(body.model_dump(), "body")
    if refused:
        return refused
    changes: dict[str, Any] = {}
    if body.name is not None:
        changes["name"] = " ".join(body.name.split()) or "Workspace"
    if body.website is not None:
        changes["website"] = website_or_400(body.website) if body.website.strip() else ""
    if body.profile is not None:
        try:
            parsed = RunOptions.model_validate(body.profile)
        except ValidationError as exc:
            return invalid(list(exc.errors()), "body.profile.")
        clamped = tenancy.clamp_options(parsed, state.hosting, state.settings)
        # only what the client set: a default that is stored stops following the service's default
        changes["profile"] = {name: getattr(clamped, name) for name in sorted(parsed.model_fields_set)}
    if principal.local or state.control is None:
        localprofile.save(state.settings, {**localprofile.read(state.settings), **changes})
    elif changes:
        try:
            state.control.update_workspace(principal.workspace_id, **changes)
        except (ControlError, ValueError) as exc:
            raise Problem(400, str(exc) if isinstance(exc, ControlError) else "Those values cannot be stored.",
                          code="invalid_workspace") from None
        state.control.audit(principal.workspace_id, principal.user_id, "workspace.updated", {"fields": sorted(changes)})
    return JSONResponse(workspace_view(request, principal))


def _export(store: Store, view: dict[str, Any], email: str, *, internet_facing: bool) -> Iterator[tuple[str, Any]]:
    yield "workspace", view
    yield "user", {"email": email}
    for name, value in store.export_parts():
        yield name, map(_in_our_words, value) if name == "runs" and internet_facing else value


def _in_our_words(run: dict[str, Any]) -> dict[str, Any]:
    """A run as its page and its stream show it on a server on the operator's key: without what the provider said of it."""
    failures = [(run, "error"), *((event, "message") for event in run["events"] if event["kind"] == "error")]
    for holder, key in failures:
        if ours := keycheck.operators_fault(holder[key]):
            holder[key] = ours[1]
    return run


@routes.get("/api/workspace/export")
async def export_workspace(request: Request, principal: Principal = Depends(require_principal)) -> Response:
    """Everything that is the workspace owner's, as one JSON file (``Store.export_parts``): runs with
    their ledgers, documents as stored, seller models, playbooks, outcomes. No cached pages of other
    people's sites, no erasure hashes, no key — there is none to export.

    The heaviest answer the service gives, so it is written as it is read, off the event loop: one per workspace at
    a time, ``EXPORTS_AT_ONCE`` in the process, and a rate scope of its own. A refusal for being busy hands its token
    back. A failure half-way ends the connection, so the browser reports a failed download, never a complete file."""
    state = request.app.state
    ws_id = principal.workspace_id
    enforce(request, "export.workspace", ws_id)
    exporting: set[str] = state.exporting
    if ws_id in exporting or len(exporting) >= EXPORTS_AT_ONCE:
        give_back(request, "export.workspace", ws_id)
        own = ws_id in exporting
        raise Problem(429, _EXPORT_BUSY if own else _EXPORTS_BUSY, code="export_busy" if own else "exports_busy",
                      headers={"Retry-After": "10" if own else "30"})

    async def closed() -> None:
        exporting.discard(ws_id)

    exporting.add(ws_id)        # no await between the check and this line: the loop cannot let a twin in
    try:
        store = store_of(request, principal)
        parts = _export(store, workspace_view(request, principal), principal.email,
                        internet_facing=state.hosting.internet_facing)
        counts = await asyncio.to_thread(store.export_counts)
        audit(request, ws_id, principal.user_id, "workspace.exported", counts)      # before the first byte has left
    except BaseException:
        await closed()
        raise
    return HeldStream(json_pieces(parts), on_close=closed, deadline_s=EXPORT_MAX_S, media_type="application/json",
                      headers=attachment(f"phiuto-workspace-{ws_id}.json"))


@routes.delete("/api/workspace")
async def delete_workspace(request: Request, body: DeleteWorkspaceBody,
                           principal: Principal = Depends(require_principal)) -> JSONResponse:
    control = hosted_only(request)
    state = request.app.state
    await check_password(request, principal, body.password)
    try:
        # stops the workspace's runs and removes its directory with no gap a new run could slip into;
        # retired, so a request that was already past its session check cannot bring the directory back
        await state.runs.delete_workspace(principal.workspace_id, retire=True)
    except RunRefused as exc:
        raise from_refusal(exc, status=429) from None
    control.delete_workspace(principal.workspace_id)
    # the audit rows stay: identifiers only, and they are the record that the deletion happened
    control.audit(principal.workspace_id, principal.user_id, "workspace.deleted", {})
    response = JSONResponse({"ok": True})
    auth.clear_session_cookie(response, state.hosting)
    return response


# ── erasure (identity/03 constraint 8; spec §5.6) ────────────────────────────


@routes.post("/api/erase")
async def erase(request: Request, body: EraseBody, principal: Principal = Depends(require_principal)) -> dict[str, int]:
    """One primitive: tombstone every stored value about a person in THIS workspace and block
    re-collection in EVERY workspace (the hash goes to the global index, recorded against the
    workspace that asked, so the operator can see the entry and lift it)."""
    name, domain = body.name.strip(), body.domain.strip()
    if not name or not domain:
        raise Problem(400, "The person's name and their company's domain are both required.", code="bad_erasure")
    if not can_erase(name):
        raise Problem(400, NAME_TOO_SHORT, code="bad_erasure")
    if not is_company_address(domain):
        raise Problem(400, NOT_AN_ADDRESS, code="bad_erasure")
    enforce(request, "erase.workspace", principal.workspace_id)
    # a day's allowance too: the hash suppresses the person for EVERY workspace. The index does record
    # which workspace asked — a departure from identity/12:349, so the operator can lift an entry
    # (python -m phiuto admin erasures | unerase) — but that is after the fact, and the results are
    # blank meanwhile: one workspace must not be able to empty everyone's results
    try:
        enforce(request, "erase_daily.workspace", principal.workspace_id)
    except HTTPException:
        give_back(request, "erase.workspace", principal.workspace_id)
        raise
    # off the event loop: it reads every cached page and stored result that could hold the name
    try:
        report = await request.app.state.workspaces.erase_person(principal.workspace_id, name, domain)
    except (sqlite3.Error, OSError):
        raise Problem(503, _ERASURE_UNFINISHED, code="erasure_unfinished") from None
    audit(request, principal.workspace_id, principal.user_id, "person.erased", dict(report))   # counts, never the name
    return report
