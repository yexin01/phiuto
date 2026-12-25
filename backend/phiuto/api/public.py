"""The anonymous scout's routes, ``/api/public/*`` (the v1.0 plan; ledger Rulings 16-17, 21, 30, 32, 42, 45;
architecture plan §5). No cookie, no principal: a scout is opened by its share token (32 hex, in the path) and
deleted only with the delete token the browser that started it keeps (``X-Phiuto-Delete``). That token is the
owner's: it also marks a company of the scout and starts the next one from it ("scout again").

Each handler is the same few lines: body or token (``deps.scout_handle``, the only reader of a token) → the plane
(``publicplane.PublicPlane``, the only state they touch) → the one serializer (``publicview``) → the answer. The gate
(``deps.public_only``) is the table's, so these routes exist in every mode and answer 404 ``not_public`` on a server
that is not public."""

from __future__ import annotations

import re
from typing import Any

from fastapi import Depends, FastAPI, Header, Query, Request, Response
from fastapi.responses import StreamingResponse

from .. import publicview, scoutbrief
from ..publicplane import ScoutBusy, ScoutGone
from ..tenancy import RunRefused
from . import deps, streams, views
from .bodies import (PublicFeedbackBody, PublicStartBody, company_inputs_or_400, market_or_400, public_brief_or_400,
                     public_brief_readback, refuse_unstorable, website_or_400)
from .errors import Problem, from_refusal
from .exports import FORMATS, run_export
from .registry import Routes
from .responses import JSONResponse

public_routes = Routes(dependencies=[Depends(deps.public_only)])
_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


def install(app: FastAPI) -> None:
    public_routes.install(app)
    app.add_exception_handler(ScoutBusy, deps.scout_busy)


@public_routes.post("/api/public/brief")
async def read_brief(request: Request, body: PublicStartBody) -> JSONResponse:
    """Validate a brief without charging or creating a run, then return a public-safe read-back."""
    if refused := refuse_unstorable(body.model_dump(), "body"):
        return refused
    website_or_400(body.website, public=True)
    market = market_or_400(body.market)
    readback = public_brief_readback(body, market, most_leads=deps.app_settings(request).default_n_leads)
    return JSONResponse(readback, headers={"Cache-Control": "no-store"})


@public_routes.post("/api/public/runs", status_code=201)
async def start_scout(request: Request, body: PublicStartBody,
                      delete_token: str = Header(default="", alias="X-Phiuto-Delete")) -> JSONResponse:
    """A scout of the website, where the visitor said to look (C1: canonical place names only), narrowed by the short
    brief and the closed company inputs, and nothing else the body says (Ruling 12). Every field, the address first, is
    checked BEFORE a start is charged, the hour's and the day's starts are charged together, and a refusal — or a
    failure of ours — hands both back: nothing was started, so it costs the visitor nothing (Ruling 17 REVISED).
    201 ``{id, delete_token}``, once. Text SQLite cannot bind (a lone surrogate, ``"\\ud800"`` in JSON) is a 422 at
    the door: past it, the store raised after the start was charged, the refund handed the tokens back, and one address
    could make the server log a traceback 300 times a minute.

    ``based_on`` ("scout again"): the caller's earlier scout, for the holder of its delete token only — else the one
    404. The SERVER reads what that scout showed and how its companies were marked (``scoutbrief.again``): the shown
    companies are left out, the reasons of the "not a fit" marks become fixed sentences, and the market, brief and
    choices are kept where this request gives none. The website is the earlier scout's own, whatever this request
    says: the page shows an address cut to its host where the path reads as a name, and sends back what it shows.
    Caps, budget and admission are any scout's."""
    if refused := refuse_unstorable(body.model_dump(), "body"):
        return refused
    website = website_or_400(body.website, public=True)
    market = market_or_400(body.market)
    brief, personas, signals = public_brief_or_400(body)
    company = company_inputs_or_400(body)
    earlier = None if body.based_on is None else await deps.scout_owner(request, body.based_on, delete_token)
    ip = deps.client_ip(request)
    receipt = deps.charge_all(request, ("run_start.ip", ip), ("run_start_daily.ip", ip))
    try:
        plane = deps.get_plane(request)
        if earlier is not None:
            before = await plane.previous(earlier)
            website = before.website or website
            company = scoutbrief.again(company, before)
            market = list(before.market) if body.market is None else market
            if not (brief or personas or signals):
                brief, personas = before.brief, list(before.personas)
        asked: dict[str, Any] = (
            {"brief": brief, "personas": personas, "signals": signals} if brief or personas or signals else {})
        if company != scoutbrief.CompanyInputs():
            asked["company"] = company
        scout = await plane.start(website, client_ip=ip, market=market, **asked)
    except ScoutGone:                       # the earlier scout went between the ownership check and the read
        receipt.refund()
        raise deps.scout_not_found(request) from None
    except BaseException as exc:
        receipt.refund()
        if isinstance(exc, RunRefused):
            raise from_refusal(exc) from None
        raise
    return JSONResponse({"id": scout.token, "delete_token": scout.delete_token}, status_code=201,
                        headers={"Cache-Control": "no-store"})


@public_routes.get("/api/public/runs/{token}")
async def read_scout(request: Request, token: str) -> Response:
    """The scout as a visitor reads it, projected once per finished version of it (``api.projections``): a shared
    link read by many costs one projection, not one per read. Each projection is charged to the scout as well
    (``public_read.run``, by the link's hash; B2 review access-1) — the projection, not the read (B2f review m-7):
    a finished scout's repeat reads cost its allowance nothing, so one holder of the link cannot spend it for every
    other viewer, and what the allowance bounds is the CPU a link costs."""
    ref = await deps.scout_handle(request, token)
    stored = await deps.scout_run(request, ref)
    projection = await deps.get_projections(request).of(
        ref, stored, charge=lambda: deps.charge(request, "public_read.run", deps.scout_key(token)))
    return Response(projection.answer(token), media_type="application/json")


@public_routes.get("/api/public/runs/{token}/events")
async def scout_events(request: Request, token: str,
                       after: int = Query(default=0, ge=0, le=streams.MAX_SEQ)) -> StreamingResponse:
    """The ledger as server-sent events (``api.streams``), each entry through ``publicview.public_event``. Ends as
    the run ends — or ``gone`` once the scout has been deleted, even with the stream open. A response is bounded in
    time and in bytes (``streams.public_timing``) and ended from outside past its deadline, a blocked write included
    (``streams.public_deadline``); each ends without an end frame and the browser resumes from Last-Event-ID."""
    ref = await deps.scout_handle(request, token)
    reader, held = await deps.stream_reader(request, token, ref)
    plane = deps.get_plane(request)

    async def tick(seq: int) -> tuple[bool, list[dict[str, Any]]]:
        return await plane.is_live(ref), await reader.events_after(seq)

    async def final_status() -> str | None:
        """``gone`` only for a scout whose link opens nothing any more: a handle or a store that cannot be read at this
        moment is ``None`` — no end frame — because the site forgets a scout, and its delete token, on ``gone`` (B2
        review streams-06)."""
        try:
            if await plane.lookup(token) is None:
                return "gone"
        except ScoutBusy:
            return None
        return await reader.status() or None

    timing = streams.public_timing()
    frames = streams.event_stream(start=streams.resume_from(request, after), tick=tick, final_status=final_status,
                                  is_disconnected=request.is_disconnected, timing=timing,
                                  project=publicview.public_event)
    return streams.sse_response(frames, on_close=held.aclose, deadline_s=streams.public_deadline(timing))


@public_routes.get("/api/public/runs/{token}/sources")
async def scout_sources(request: Request, token: str, lane: str = Query(default="", max_length=40),
                        after: int = Query(default=0, ge=0, le=streams.MAX_SEQ),
                        limit: int = Query(default=views.PAGE_DEFAULT)) -> JSONResponse:
    """A page of the scout's provenance record — every search it asked, result it got and page it read (plan
    workstream D) — each row through ``publicview.public_source`` alone (Ruling 22, REVISIONS 6-7), with the
    totals per lane. The lane is checked before the token (a 400 that tells a guesser nothing); the rows are read
    through one of the plane's readers, and a scout gone since its lookup is the same 404 as any other. Each page is
    charged to the scout (``public_sources.run``, by the link's hash; B2f review m-12): it runs on the projections'
    two threads, which a few addresses paging one scout's record could otherwise hold ahead of every run view."""
    lane = views.lane_or_400(lane)
    ref = await deps.scout_handle(request, token)
    spent = deps.charge(request, "public_sources.run", deps.scout_key(token))
    try:
        with deps.refunded_if_busy(spent):
            async with deps.get_plane(request).reader(ref) as reader:
                items = await reader.sources_after(after, lane=lane, limit=views.page_limit(limit))
                counts = await reader.source_counts()
    except ScoutGone:
        raise deps.scout_not_found(request) from None
    # every title and snippet goes through the name net: on the projections' own threads, as the run view's does
    return await deps.get_projections(request).run(
        lambda: JSONResponse(views.sources_page(items, after, counts, project=publicview.public_source)))


@public_routes.get("/api/public/runs/{token}/export/{fmt}")
async def export_scout(request: Request, token: str, fmt: str) -> Response:
    """The scout's export. A format there is none of is the public 404 — the same bytes, charged, as every other
    (REVISION 3) — asked before the token, so it costs no lookup; ``run_export``'s own 404 is the signed-in route's.
    Charged to the scout apart from its reads (``public_export.run``), laid out from the kept projection, and named
    for the day the scout ran — never by a piece of its link (B2 review access-5). Once the scout has booking pages,
    each lead's page status and label are in it too — never a page's address, which is the owner's alone (K1:
    ``publicview.booking_export``; K1g M1)."""
    if fmt not in FORMATS:
        raise deps.scout_not_found(request)
    ref = await deps.scout_handle(request, token)
    spent = deps.charge(request, "public_export.run", deps.scout_key(token))
    plane = deps.get_plane(request)
    with deps.refunded_if_busy(spent):
        stored = await deps.scout_run(request, ref)
        try:
            pages = publicview.booking_export(await plane.booking(ref))
        except ScoutGone:
            raise deps.scout_not_found(request) from None
    kept = deps.get_projections(request)
    projection = await kept.of(ref, stored)         # its allowance is the export's: every export is charged
    stem = _export_stem(stored.row)
    return await kept.run(lambda: run_export(projection.view, fmt, stem=stem, public=True,
                                             lay_out=projection.result, booking=pages))


def _export_stem(run: dict[str, Any]) -> str:
    day = str(run.get("created_at") or "")[:10]
    return f"scout-{day}" if _DAY.fullmatch(day) else "scout"


@public_routes.post("/api/public/runs/{token}/leads/{lead_id}/feedback", status_code=204)
async def mark_lead(request: Request, token: str, lead_id: str, body: PublicFeedbackBody,
                    delete_token: str = Header(default="", alias="X-Phiuto-Delete")) -> Response:
    """The owner's mark on one company of their scout — "good_fit", "bad_fit" with an optional closed reason, or
    "clear" to take it back. Kept in the scout's own workspace, so deleting or expiring the scout removes it, and never
    part of what the link shows. A wrong or missing delete token, an unknown scout and a company the result does not
    hold are the same 404."""
    ref = await deps.scout_owner(request, token, delete_token)
    if body.reason is not None and body.mark != "bad_fit":
        raise Problem(400, "Only a company marked as not a fit takes a reason.", code="bad_reason")
    spent = deps.charge(request, "public_feedback.run", deps.scout_key(token))
    try:
        with deps.refunded_if_busy(spent):
            marked = await deps.get_plane(request).mark(ref, lead_id, body.mark, body.reason or "")
    except ScoutGone:
        raise deps.scout_not_found(request) from None
    if not marked:
        raise deps.scout_not_found(request)
    return Response(status_code=204)


@public_routes.delete("/api/public/runs/{token}", status_code=204)
async def delete_scout(request: Request, token: str,
                       delete_token: str = Header(default="", alias="X-Phiuto-Delete")) -> Response:
    """The owner's delete: the scout's run stopped, its workspace and its handle removed, the deletion recorded by
    ids. A wrong or missing delete token is the same 404 as an unknown scout; a run that will not stop, or a removal
    of it already under way, is 409; storage that cannot be read or removed right now is 503 (``deps.scout_busy``).

    The erase allowance (``public_erase.ip``) is charged first, as before — but handed back whenever the delete opens
    nothing: an unknown, malformed or deleted link, a wrong delete token, a lookup that could not be answered (B2
    review conformance-03: ten junk deletes from a shared address locked the owner out of erasing for minutes) — and
    when the removal could not finish (503; B2f review m-8), which the owner retries. What the routes kept of the
    scout goes with it (``Projections.forget``)."""
    spent = deps.charge(request, "public_erase.ip", deps.client_ip(request))
    try:
        ref = await deps.scout_handle(request, token)
    except BaseException:
        spent.refund()
        raise
    try:
        with deps.refunded_if_busy(spent):
            deleted = await deps.get_plane(request).delete(token, delete_token)
    except RunRefused as exc:
        raise from_refusal(exc, status=409) from None
    if not deleted:
        spent.refund()
        raise deps.scout_not_found(request)
    deps.get_projections(request).forget(ref)
    return Response(status_code=204)
