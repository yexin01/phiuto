"""The owner's runs and playbook (spec §8): ``/api/runs*`` — list, start, read, the event stream, approve, cancel, mark an
outcome, export, sources — and ``/api/strategy*``. Moved verbatim from ``server.py`` (WP23). The recruiting policy a start
is held to is ``policy.py``; the stream's framing is ``api/streams.py``, shared with the public stream."""

from __future__ import annotations

import asyncio
import hashlib
import json
from typing import Any

from fastapi import Depends, FastAPI, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, ValidationError

from .. import auth, documents, keycheck, marks, matrix, tenancy, watch
from ..auth import Principal
from ..continuation import NotContinuable, earlier_marks
from ..models import ProductModel, RunOptions, size_range_problem
from ..outcomes import REASONS, reason_allowed
from ..store import OUTCOME_MARKS, Store
from ..tenancy import RunRefused
from ..understand import review_questions
from ..urls import seller_key
from . import streams, views
from .bodies import (ApproveBody, OutcomeBody, StartBody, acceptable_use_or_400, invalid, refuse_unstorable,
                     website_or_400)
from .deps import ENGINE_ID, audit, document_or_404, enforce, require_principal, run_or_404, store_of
from .errors import Problem, from_refusal
from .exports import crm_export, run_export
from .memory import lead_id_or_404
from .registry import Routes
from .responses import JSONResponse, text_bytes
from .session import workspace_view
from .streams import MAX_SEQ
from .streams import STREAM_MAX_S
from .streams import TICK_S as _STREAM_TICK_S

routes = Routes()         # registered directly on every app built (api/registry.py)


def install(app: FastAPI) -> None:
    routes.install(app)


_MAX_MERGED = 500                       # target_list / exclusions after the uploaded lists are merged in
# The event stream (api/streams.py). One response lives at most STREAM_MAX_S, then ends WITHOUT an "end" frame;
# the browser's EventSource reconnects after the "retry" it was given and resumes from Last-Event-ID. So a
# shutdown never waits on a stream for longer than that, and a reconnect re-checks the session. STREAM_MAX_S and
# _STREAM_TICK_S are imported above under these names; run_events reads all three when a stream starts.
_SESSION_RECHECK_TICKS = 10              # hosted: the session is read again about every five seconds
# A stream holds one of the server's places (Guards, Hosting.limit_concurrency) for as long as its run is live, so
# without a bound of their own one client's streams take them all and nobody else is answered, sign-in included:
# so many for one workspace, and never more than half the places for all workspaces together. The run page goes on by
# polling when it is refused (ui/run.js).
_STREAMS_PER_WORKSPACE = 8
_STREAMS_BUSY = "Too many live run views are open at once. Close one, or wait a moment and try again."
_STREAMS_RETRY_S = 5
# For an API client, which has to re-read the run itself. The browser writes its own sentence for this
# code, because by the time the seller reads it the UI has already reloaded the pause (ui/run.js).
_REVIEW_STALE = ("The playbook changed while you were reviewing it — an erasure or a deleted document rewrote what "
                 "Phiuto stored. Nothing was saved and the run is still waiting. Read the run again, then make your "
                 "corrections from what it holds now.")


# ── the playbook (spec §8) ───────────────────────────────────────────────────


@routes.get("/api/strategy")
def latest_strategy(request: Request, principal: Principal = Depends(require_principal)) -> dict[str, Any]:
    found = store_of(request, principal).latest_strategy()
    if not found:
        raise Problem(404, "This workspace has no playbook yet. A run writes one.", code="not_found")
    return found


@routes.get("/api/strategy/export.md")
def export_strategy(request: Request, principal: Principal = Depends(require_principal)) -> Response:
    """Markdown needs the seller's Product Model beside the playbook, so this exports the latest run
    that has both."""
    from ..strategy import GtmStrategy, to_markdown

    store = store_of(request, principal)
    for listed in store.list_runs(limit=30):
        run = store.get_run(listed["id"])
        if run and run.get("model") and run.get("strategy"):
            try:
                text = to_markdown(GtmStrategy.model_validate(run["strategy"]), ProductModel.model_validate(run["model"]))
            except ValidationError:
                continue        # a row from an older shape: look further back rather than fail the export
            return Response(text_bytes(text), media_type="text/markdown; charset=utf-8",
                            headers={"Content-Disposition": 'attachment; filename="phiuto-playbook.md"'})
    raise Problem(404, "This workspace has no playbook yet. A run writes one.", code="not_found")


# ── runs ─────────────────────────────────────────────────────────────────────


def _merged(own: list[str], uploaded: list[str]) -> list[str]:
    seen: dict[str, str] = {}
    for entry in [*own, *uploaded]:
        entry = entry.strip()
        if entry:
            seen.setdefault(entry.casefold(), entry)
    return list(seen.values())[:_MAX_MERGED]


def _run_documents(store: Store, asked: list[str] | None) -> list[dict[str, Any]]:
    """The documents a run reads: the ones asked for — each verified to be in THIS workspace — or
    every document that is ready or waiting for its transcription."""
    if asked is None:
        return [d for d in store.list_documents() if d["status"] in {"ready", "needs_transcription"}]
    return [document_or_404(store, doc_id) for doc_id in dict.fromkeys(asked)]


@routes.get("/api/runs")
def list_runs(request: Request, principal: Principal = Depends(require_principal)) -> list[dict[str, Any]]:
    store = store_of(request, principal)
    standing = watch.standing_run_ids(store)        # a standing scout's runs are labelled as such (watch.py)
    return [{**run, "standing": True} if run["id"] in standing else run for run in store.list_runs()]


@routes.post("/api/runs")
async def start_run(request: Request, body: StartBody,
                    principal: Principal = Depends(require_principal)) -> Response:
    state = request.app.state
    enforce(request, "run_start.workspace", principal.workspace_id)
    refused = refuse_unstorable(body.model_dump(), "body")
    if refused:
        return refused
    website = website_or_400(body.website)
    # the workspace's saved defaults where this request said nothing, before the lists are merged in
    options = tenancy.with_saved_defaults(workspace_view(request, principal)["profile"], body.options)
    acceptable_use_or_400(options.brief, *options.persona_titles)
    store = store_of(request, principal)
    docs = _run_documents(store, body.document_ids)
    # the stored text of a list IS its company list (documents.storable_text): read back, never re-parsed
    def companies(doc: dict[str, Any]) -> list[str]:
        return documents.stored_companies((store.get_document(doc["id"], with_text=True) or {}).get("text") or "")

    lists = {kind: [company for doc in docs if doc["kind"] == kind for company in companies(doc)]
             for kind in ("targets", "exclusions")}
    if lists["targets"] or lists["exclusions"]:
        options = options.model_copy(update={"target_list": _merged(options.target_list, lists["targets"]),
                                             "exclusions": _merged(options.exclusions, lists["exclusions"])})
    extras = {"document_ids": [d["id"] for d in docs], "strategy": body.strategy, "refresh": body.refresh,
              "user_id": principal.user_id, "workspace_id": principal.workspace_id}
    try:
        # the order this route charges and refuses in is its own and stays so (a signed-in client's start); the
        # public start validates, charges the address and refunds a refusal (api/public.py)
        run_id = state.runs.start(principal, website, options, extras=extras)
    except RunRefused as exc:
        raise from_refusal(exc) from None
    except ValueError as exc:
        raise Problem(400, str(exc), code="bad_run") from None
    audit(request, principal.workspace_id, principal.user_id, "run.started",
           {"run_id": run_id, "documents": len(docs), "strategy": body.strategy})
    return JSONResponse({"run_id": run_id})


class ContinueBody(BaseModel):
    """The ceilings the seller approves for the rest of a stopped run; left out, what that run is known to have left."""

    budget_eur: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    max_minutes: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    review: bool = False        # stop at the plan again before anything is searched


def _saved_exclusions(request: Request, principal: Principal) -> list[str]:
    """The workspace's saved default exclusions as they are now: a continuation keeps them, as a new run would."""
    return tenancy.with_saved_defaults(workspace_view(request, principal)["profile"], RunOptions()).exclusions


@routes.post("/api/runs/{run_id}/continue")
async def continue_run(request: Request, run_id: str, body: ContinueBody | None = None,
                       principal: Principal = Depends(require_principal)) -> Response:
    state = request.app.state
    enforce(request, "run_start.workspace", principal.workspace_id)
    run_or_404(store_of(request, principal), run_id)
    body = body or ContinueBody()
    try:
        new_id = state.runs.continue_run(principal, run_id, budget_eur=body.budget_eur, max_minutes=body.max_minutes,
                                         review=body.review, user_id=principal.user_id,
                                         saved_exclusions=_saved_exclusions(request, principal))
    except NotContinuable as exc:
        raise Problem(409, exc.message, code="not_continuable") from None
    except RunRefused as exc:
        raise from_refusal(exc) from None
    except ValueError as exc:
        raise Problem(400, str(exc), code="bad_run") from None
    audit(request, principal.workspace_id, principal.user_id, "run.continued", {"run_id": new_id, "continues": run_id})
    return JSONResponse({"run_id": new_id})


@routes.get("/api/spend")
def get_spend(request: Request, principal: Principal = Depends(require_principal)) -> dict[str, float]:
    return request.app.state.runs.spend(principal.workspace_id)


def _review_token(run: dict[str, Any]) -> str:
    """What a review editor is built from: the run's STORED Product Model and playbook, hashed. An
    approval that carries an edit must carry the token of the copy it was made from. An erasure or a
    deleted document rewrites that copy while the run is parked, and a browser still holding the old
    one would otherwise post the removed person (or document) back — as the seller's own edit, into a
    new approved playbook version that every later run reuses. Nothing short of the copy it was made
    from can tell a restored quote from a correction: the erasure index holds hashes, not names."""
    blob = json.dumps([run.get("model"), run.get("strategy")], sort_keys=True, ensure_ascii=True,
                      separators=(",", ":"))
    return hashlib.sha256(blob.encode("ascii")).hexdigest()[:32]


@routes.get("/api/runs/{run_id}")
def get_run(request: Request, run_id: str, principal: Principal = Depends(require_principal)) -> dict[str, Any]:
    store = store_of(request, principal)
    run = run_or_404(store, run_id)
    run["review_token"] = _review_token(run)
    wanted = [i for i in (run.get("extras") or {}).get("document_ids", []) if isinstance(i, str) and ENGINE_ID.fullmatch(i)]
    run["documents"] = [doc for doc in (store.get_document(i) for i in wanted) if doc]
    help_ = keycheck.explain_error_text(run.get("error"))
    # a server on the operator's key: its client reads neither a remedy for the key's owner nor the provider's words
    if request.app.state.hosting.internet_facing and (ours := keycheck.operators_fault(run.get("error"))):
        help_, run["error"] = ours, ours[1]
    run["error_help"] = {"code": help_[0], "message": help_[1]} if help_ else None
    run["continuation"] = request.app.state.runs.continuation_offer(principal.workspace_id, run,
                                                                    _saved_exclusions(request, principal))
    run["outcome_reasons"] = marks.reasons(store, run_id)        # beside ``outcomes``: why, where the seller said
    run["earlier_marks"] = earlier_marks(store, run)                # a continuation's carried leads, marked before
    if (run.get("extras") or {}).get("continues"):
        # for a new search made from this one: its own ceilings are only what the stopped run had left (ui/run.js)
        own = watch.first_of(store, run).get("options") or {}
        run["first_ceilings"] = {name: own.get(name) for name in ("budget_eur", "max_minutes")}
    if (run["status"], run.get("stage")) == ("awaiting_user", "model") and run.get("model"):
        run["questions"] = review_questions(ProductModel.model_validate(run["model"]),
                                            RunOptions.model_validate(run.get("options") or {}))
    table = matrix.grid(run.get("result"), run.get("goal"))
    if table:                           # the seller's own view only: a public scout is read through publicview
        run["grid"] = table
    return run


def _tick(store: Store, run_id: str, seq: int) -> tuple[bool, list[dict[str, Any]]]:
    # liveness BEFORE the batch: a run that ends between the two reads is caught next tick, with its
    # last events, instead of being closed without them. One indexed id query — the full row (a
    # result can be megabytes) is read once, at the end.
    return run_id in store.active_run_ids(), store.events_after(run_id, seq)


def _still_signed_in(state: Any, token: str, principal: Principal) -> bool:
    found = state.control.get_session(token)
    return found is not None and found[1].id == principal.user_id and found[2].id == principal.workspace_id


@routes.get("/api/runs/{run_id}/events")
async def run_events(request: Request, run_id: str, after: int = Query(default=0, ge=0, le=MAX_SEQ),
                     principal: Principal = Depends(require_principal)) -> StreamingResponse:
    """The run's ledger as server-sent events. Ends on every terminal status, ``interrupted``
    included, so a stream never outlives its run. A reconnecting browser sends ``Last-Event-ID``.

    One response lasts at most ``STREAM_MAX_S`` and then closes without an ``end`` frame; the
    browser reconnects (``retry``) from the last id it saw, with no event twice. So a shutdown waits
    on no stream for longer than that, and every reconnect checks the session again. Hosted, the
    session is also re-read about every five seconds: a stream whose session ended (a password
    change, a reset, a sign-out, ``admin disable``) says ``signed_out`` and stops. The store is read
    off the event loop — an erasure in the same workspace can hold its connection for a while. The framing is
    ``api.streams``', shared with the public stream."""
    state = request.app.state
    store = store_of(request, principal)
    run_or_404(store, run_id)
    token = auth.session_token(request, state.hosting) if state.hosting.hosted and state.control is not None else ""
    open_streams, workspace_id = state.event_streams, principal.workspace_id
    if open_streams[workspace_id] >= _STREAMS_PER_WORKSPACE or \
            open_streams.total() >= state.hosting.limit_concurrency // 2:
        raise Problem(429, _STREAMS_BUSY, code="streams_busy", headers={"Retry-After": str(_STREAMS_RETRY_S)})

    async def tick(seq: int) -> tuple[bool, list[dict[str, Any]]]:
        live, events = await asyncio.to_thread(_tick, store, run_id, seq)
        if state.hosting.internet_facing:       # as ``get_run`` does: the ledger kept the provider's words
            for event in events:
                if event["kind"] == "error" and (ours := keycheck.operators_fault(event["message"])):
                    event["message"] = ours[1]
        return live, events

    async def final_status() -> str:
        return ((await asyncio.to_thread(store.get_run, run_id)) or {}).get("status", "")

    async def still_signed_in() -> bool:
        return await asyncio.to_thread(_still_signed_in, state, token, principal)

    # this module's clock, read now: a test that sets STREAM_MAX_S or the tick here reaches this stream
    timing = streams.StreamTiming(STREAM_MAX_S, _STREAM_TICK_S, _SESSION_RECHECK_TICKS)
    frames = streams.event_stream(start=streams.resume_from(request, after), tick=tick, final_status=final_status,
                                  is_disconnected=request.is_disconnected, timing=timing,
                                  still_allowed=still_signed_in if token else None)

    async def closed() -> None:
        open_streams[workspace_id] -= 1
        if not open_streams[workspace_id]:
            del open_streams[workspace_id]

    open_streams[workspace_id] += 1     # no await since the check: two requests cannot both take the last place
    # the response gives the place back however it ends, a client that goes away included (sse_response's finally)
    return streams.sse_response(frames, on_close=closed)


def _offer_and_personas(model: dict[str, Any] | None,
                        playbook: dict[str, Any] | None) -> tuple[set[str], set[str]]:
    """The words of a Product Model and a playbook that say what is sold, and to whom, as stored or as edited."""
    model, playbook = model or {}, playbook or {}
    personas: set[str] = set()
    for part in [model, *(playbook.get("segments") or [])]:
        for role in part.get("buying_group") or []:
            personas.update([role.get("function") or "", *(role.get("titles") or [])])
    return {(model.get("offer") or {}).get("value") or ""}, personas


@routes.post("/api/runs/{run_id}/approve")
async def approve_run(request: Request, run_id: str, body: ApproveBody,
                      principal: Principal = Depends(require_principal)) -> Response:
    """Releases a run parked at a review pause. Everything the client edited is validated BEFORE
    the run is released; a body that does not validate answers 422 and the run stays parked. The
    answer must be for the pause the run is waiting at: approving ``model`` when it waits at ``plan``
    (a stale second tab) saves nothing and releases nothing — ``{"ok": false}``. An edit made from a
    copy that is no longer the stored one (``review_token``) answers 409 ``review_stale``, saves
    nothing and leaves the run parked."""
    state = request.app.state
    store = store_of(request, principal)
    run = run_or_404(store, run_id)
    refused = refuse_unstorable(body.model_dump(), "body")
    if refused:
        return refused
    edits: dict[str, Any] = {}
    if body.model:
        try:
            edited = ProductModel.model_validate(body.model)
        except ValidationError as exc:
            return invalid(list(exc.errors()), "body.model.")
        if problem := size_range_problem(edited.icp.size_min, edited.icp.size_max):
            raise Problem(422, f"{problem} Nothing was saved.", code="validation")
        edits["model"] = edited.model_dump()
    if body.options:
        try:
            parsed = RunOptions.model_validate(body.options)
        except ValidationError as exc:
            return invalid(list(exc.errors()), "body.options.")
        clamped = tenancy.clamp_options(parsed, state.hosting, state.settings)
        edits["options"] = {name: getattr(clamped, name) for name in parsed.model_fields_set}
    playbook: dict[str, Any] | None = None
    if body.strategy:
        from ..strategy import validate_edited

        stored = run.get("strategy") or {}
        try:
            # ``stored``: an item the seller changed becomes stated/seller_edit; one left alone keeps the
            # provenance the draft gave it, and the draft's own meta fields (content key, sources, cost)
            # win over whatever the browser posted back
            playbook = validate_edited(body.strategy, sources_read=stored.get("sources_read"),
                                       stored=stored or None).model_dump()
        except ValidationError as exc:
            return invalid(list(exc.errors()), "body.strategy.")
    if run["status"] != "awaiting_user" or state.runs.parked_stage(principal.workspace_id, run_id) != body.stage:
        return JSONResponse({"ok": False})       # not parked at THIS pause: nothing is saved, nothing released
    if body.stage == "plan" and (body.model or body.strategy):
        # the search reads neither after the first review: saying "ok" would tell the seller an edit took that did not
        raise Problem(422, "The offer and the playbook can only be changed at the first review (stage \"model\"). At "
                           "the plan review only options can be edited. Nothing was saved.", code="validation")
    if body.model or body.strategy:
        # the edit must have been made from what is stored NOW (_review_token). No await separates the
        # read of `run` above from the writes below, and an erasure of this workspace that is running in
        # its thread refuses the approval outright — so no rewrite can land between the check and the save.
        if state.workspaces.erasing(principal.workspace_id) or body.review_token != _review_token(run):
            raise Problem(409, _REVIEW_STALE, code="review_stale")
    # What the client typed at this pause is a brief like any other. Of the offer and the personas, only what differs
    # from the stored copy: the page posts both back whole, and what the engine read on the site is not the client's.
    options = edits.get("options", {})
    offers, personas = _offer_and_personas(edits.get("model"), playbook)
    read_offers, read_personas = _offer_and_personas(run.get("model"), run.get("strategy"))
    acceptable_use_or_400(options.get("brief", ""), *options.get("persona_titles", []), *(personas - read_personas),
                          offers=offers - read_offers)
    try:
        # every refusal comes BEFORE anything is saved: the client is told "nothing was saved"
        edits = state.runs.bounded_edits(edits)
    except ValueError as exc:
        raise Problem(422, str(exc), code="validation") from None
    if playbook is not None:
        # an approved edit is a NEW immutable version — the STORED key first: the posted one came
        # back from the browser and is the client's to change
        # the seller's website travels with it: how a later run finds it once what is read has changed
        saved = {**playbook, "seller_site": seller_key(run["website"])}
        version = store.save_strategy(str(stored.get("content_key") or playbook.get("content_key") or ""), saved,
                                      status="approved", run_id=run_id)
        # the run's own copy is what the search reads; it carries the version it now is, so the run's
        # Playbook tab, the export and GET /api/strategy agree
        playbook["version"] = version
        store.set_run_strategy(run_id, playbook)
        edits["strategy"] = playbook
        audit(request, principal.workspace_id, principal.user_id, "strategy.approved",
               {"run_id": run_id, "version": version})
    try:
        ok = state.runs.approve(principal.workspace_id, run_id, body.stage, edits)
    except ValueError as exc:
        raise Problem(422, str(exc), code="validation") from None
    return JSONResponse({"ok": ok})


@routes.post("/api/runs/{run_id}/cancel")
async def cancel_run(request: Request, run_id: str, principal: Principal = Depends(require_principal)) -> dict[str, bool]:
    run_or_404(store_of(request, principal), run_id)
    return {"ok": request.app.state.runs.cancel(principal.workspace_id, run_id)}


@routes.post("/api/runs/{run_id}/leads/{lead_id}/outcome")
def set_outcome(request: Request, run_id: str, lead_id: str, body: OutcomeBody,
                principal: Principal = Depends(require_principal)) -> dict[str, bool]:
    store = store_of(request, principal)
    run_or_404(store, run_id)
    if body.mark not in OUTCOME_MARKS:
        raise Problem(400, f"mark must be one of {', '.join(sorted(OUTCOME_MARKS))}.", code="bad_mark")
    if not reason_allowed(body.mark, body.reason):
        allowed = ", ".join(REASONS.get(body.mark, ())) or "none"
        raise Problem(400, f"reason for {body.mark} must be one of: {allowed}.", code="bad_reason")
    try:
        marks.record(store, request.app.state.settings, run_id, lead_id_or_404(lead_id), body.mark, reason=body.reason,
                     actor=principal.user_id)
    except marks.UnknownLead:
        raise Problem(404, "There is no such lead in this run.", code="not_found") from None
    return {"ok": True}


@routes.get("/api/runs/{run_id}/export/{fmt}")
def export_run(request: Request, run_id: str, fmt: str, principal: Principal = Depends(require_principal)) -> Response:
    """The owner's export: the stored row as it is (``api.exports.run_export``, the public export's builder too)."""
    store = store_of(request, principal)
    run = run_or_404(store, run_id)
    run["outcome_reasons"] = marks.reasons(store, run_id)
    return run_export(run, fmt, stem=f"phiuto-leads-{run_id}", public=False)


@routes.get("/api/runs/{run_id}/export/crm/{preset}")
def export_run_crm(request: Request, run_id: str, preset: str,
                   principal: Principal = Depends(require_principal)) -> Response:
    """The owner's leads as a CRM import file (HubSpot, Pipedrive, the Nordic layout). Owner-only: a visitor's share link
    never offers it, because the file carries the person columns a CRM matches contacts on."""
    return crm_export(run_or_404(store_of(request, principal), run_id), preset, stem=f"phiuto-leads-{run_id}",
                      triage=bool(getattr(request.app.state.settings, "crm_triage_columns", True)))


@routes.get("/api/runs/{run_id}/sources")
def run_sources(request: Request, run_id: str, lane: str = Query(default="", max_length=40),
                after: int = Query(default=0, ge=0, le=MAX_SEQ), limit: int = Query(default=views.PAGE_DEFAULT),
                principal: Principal = Depends(require_principal)) -> dict[str, Any]:
    """The owner's provenance record, a page at a time, as it is stored — the public route's shape
    (``api.views.sources_page``), so the operator's console can read it with the same code."""
    lane = views.lane_or_400(lane)
    store = store_of(request, principal)
    run_or_404(store, run_id)
    return views.sources_page(store.sources_after(run_id, after, lane=lane, limit=views.page_limit(limit)), after,
                              store.source_counts(run_id))
