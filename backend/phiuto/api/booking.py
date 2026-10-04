"""A scout's booking links, ``/api/public/runs/{token}/booking`` — the share token's family, as every route it opens
(K1f, ruled) — and ``/api/public/book/{btoken}`` (K1; ledger Ruling 77; the research record's §B). Installed as
``api/public.py``'s routes are: the same gate (``deps.public_only``), the same one reader per kind of token, the plane
and nothing else that keeps state, ``publicview`` in front of every answer, what else a handler needs from ``deps``
(never ``request.app.state``), and every refusal a sentence of the public vocabulary (``booking.REFUSALS``).

Three capabilities, no login:

* the OWNER — whoever holds the scout's delete token (``X-Phiuto-Delete``, ``deps.scout_owner``) — sets the seller's
  link, revokes it, reads each lead's booking page address (derived again from the delete token:
  ``booking.page_token``), and may have reported bookings checked with Calendly;
* the SHARE link — read-only and meant to be forwarded — reads the link, each lead's status and the counts, never a
  page's address (K1g M1; audit BK-M1: the share link derived every page's token, so whoever it reached could open any
  page and report forged bookings on it);
* a PAGE token opens that one page — the prospect's — and lets its browser report a booking, which every surface then
  labels "Reported by the prospect's browser — not verified." (``booking.REPORTED``).

A token of one kind is never one of another: every miss is the one public 404, charged to the guesser
(``deps.scout_not_found``). A link is set on a FINISHED scout only — its leads are final then — so a live one answers
409 ``booking_scout_live``: the simpler of the brief's two options, and the site offers the link beside the results.
Whatever a route charged is handed back when the store cannot be read right now (``deps.refunded_if_busy``: a 503 is
charged to nothing; K1g M2)."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import Depends, FastAPI, Header, Request, Response

from .. import booking, publicview
from ..apiclient import ApiUnavailable
from ..booking import BookingLinkError, CalendlyRefused
from ..publicplane import BookingPage, ScoutBusy, ScoutGone, ScoutRef
from ..store import TERMINAL
from . import deps
from .bodies import json_object
from .errors import Problem
from .registry import Routes
from .responses import JSONResponse

booking_routes = Routes(dependencies=[Depends(deps.public_only)])

# what each body may weigh: a link of booking.MAX_LINK_CHARS, a report of booking.MAX_REPORT_BYTES of ids, a token of
# booking.MAX_CALENDLY_TOKEN_CHARS — each with room for its JSON and nothing more
LINK_BODY_BYTES = 2048
REPORT_BODY_BYTES = 2048
VERIFY_BODY_BYTES = 4096
# one verification's whole wall clock — its wait for a place among the checks talking to Calendly included
# (deps.CalendlyGate) — for up to booking.MAX_VERIFY answers, each with its own timeout
VERIFY_DEADLINE_S = 25.0
CALENDLY_RETRY_S = 60
# a reported page not yet verified, first — then one Calendly did not confirm, which a token of the right account may
_WAITING = ("reported_unverified", "verify_failed")


class _Stopped(Exception):
    """Why a verification stopped asking Calendly: a code of :data:`booking.REFUSALS`, ``calendly_budget`` (the
    minute's calls are spent) or ``""`` (this verification's own calls are)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def install(app: FastAPI) -> None:
    booking_routes.install(app)


def _refused(status: int, code: str, headers: dict[str, str] | None = None) -> Problem:
    return Problem(status, booking.REFUSALS[code], code=code, headers=headers)


def _lead_ids(run: dict[str, Any]) -> list[str]:
    """The ids of a finished run's leads, in their order — the leads a page is minted for."""
    result = run.get("result") if isinstance(run.get("result"), dict) else {}
    leads = result.get("leads") if isinstance(result.get("leads"), list) else []
    return [lead["id"] for lead in leads if isinstance(lead, dict) and isinstance(lead.get("id"), str)
            and booking.LEAD_ID.fullmatch(lead["id"])]


@booking_routes.put("/api/public/runs/{token}/booking")
async def set_booking(request: Request, token: str,
                      delete_token: str = Header(default="", alias="X-Phiuto-Delete")) -> JSONResponse:
    """The owner sets the seller's booking link — or changes it: every page already sent keeps working, with the new
    link — and each lead of the finished scout gets a page, its token keyed by the owner's delete token. The body
    ``{url}`` is checked first, before any token (a 400 tells a guesser nothing), and stored as
    ``booking.parse_booking_link`` rebuilt it. Answers what the owner reads (``publicview.public_booking``)."""
    body = await json_object(request, max_bytes=LINK_BODY_BYTES)
    if not isinstance(body.get("url"), str):
        raise _refused(400, "bad_body")
    try:
        link = booking.parse_booking_link(body["url"])
    except BookingLinkError as exc:
        raise _refused(400, exc.code) from None
    ref = await deps.scout_owner(request, token, delete_token)
    spent = deps.charge(request, "booking_owner.ip", deps.client_ip(request))
    with deps.refunded_if_busy(spent):
        stored = await deps.scout_run(request, ref)
        if stored.row.get("status") not in TERMINAL:
            spent.refund()
            raise _refused(409, "booking_scout_live")
        try:
            kept = await deps.get_plane(request).set_booking(delete_token, ref, link, _lead_ids(stored.row))
        except ScoutGone:
            raise deps.scout_not_found(request) from None
    return JSONResponse(publicview.public_booking(kept, delete_token=delete_token))


@booking_routes.get("/api/public/runs/{token}/booking")
async def read_booking(request: Request, token: str,
                       delete_token: str = Header(default="", alias="X-Phiuto-Delete")) -> JSONResponse:
    """The scout's booking link, each lead's status and label, and the counts, for whoever holds the share link — and
    each page's address beside them for its OWNER alone (``X-Phiuto-Delete``; a wrong one is the same charged 404 as
    every miss). The share link never reads an address: it is meant to be forwarded (K1g M1)."""
    if delete_token:
        ref = await deps.scout_owner(request, token, delete_token)
    else:
        ref = await deps.scout_handle(request, token)
    try:
        kept = await deps.get_plane(request).booking(ref)
    except ScoutGone:
        raise deps.scout_not_found(request) from None
    return JSONResponse(publicview.public_booking(kept, delete_token=delete_token))


@booking_routes.delete("/api/public/runs/{token}/booking", status_code=204)
async def revoke_booking(request: Request, token: str,
                         delete_token: str = Header(default="", alias="X-Phiuto-Delete")) -> Response:
    """The owner revokes the link: every page stops opening at once, and a link set later mints new pages."""
    ref = await deps.scout_owner(request, token, delete_token)
    spent = deps.charge(request, "booking_owner.ip", deps.client_ip(request))
    with deps.refunded_if_busy(spent):
        try:
            await deps.get_plane(request).revoke_booking(ref)
        except ScoutGone:
            raise deps.scout_not_found(request) from None
    return Response(status_code=204)


@booking_routes.post("/api/public/runs/{token}/booking/verify", dependencies=[Depends(deps.bookings_checked)])
async def verify_bookings(request: Request, token: str,
                          delete_token: str = Header(default="", alias="X-Phiuto-Delete")) -> JSONResponse:
    """The owner has reported Calendly bookings checked (``PHIUTO_BOOKING_VERIFY=calendly_token``, the route's own
    switch: ``deps.bookings_checked``): the body ``{calendly_token}`` — a personal access token, used in memory for
    this call only, never stored and never logged — asks Calendly about each reported invitee of the waiting pages
    (``booking.check_invitee``), at most ``booking.MAX_VERIFY`` calls; a page is confirmed when any of its invitees
    is. Counts only come back: ``{checked, verified, not_confirmed, left}``.

    Calendly is shared (K1g M3; ``deps.CalendlyGate``): each check is charged to the address AND to the scout
    (``booking_verify.ip``, ``booking_verify.run``), a scout has one check running at a time (a second is 409
    ``booking_verify_busy``), at most ``booking.VERIFY_AT_ONCE`` checks talk to Calendly at once, and every call spends
    one of the minute's calls, all owners together (``booking_verify.calls``). What decides a page decides that page
    only (K1g M1.2): a 401 is the token refused — 400 ``calendly_token_refused``, what was answered before it kept —
    and a 429, a 5xx, a redirect or the deadline ends the check with what was answered, or 503
    ``calendly_unavailable`` when nothing was; the minute's calls spent before any call is a 429. A check that asked
    Calendly nothing costs its owner nothing, and verdicts a busy workspace would not take are written once more
    before the check is handed back (K1g LOW h)."""
    body = await json_object(request, max_bytes=VERIFY_BODY_BYTES)
    secret = body.pop("calendly_token", None)
    if not booking.calendly_token_ok(secret):
        raise _refused(400, "calendly_token_invalid")
    ref = await deps.scout_owner(request, token, delete_token)
    spent = deps.charge_all(request, ("booking_verify.ip", deps.client_ip(request)),
                            ("booking_verify.run", deps.scout_key(token)))
    gate = deps.calendly_gate(request)
    if not gate.claim(ref):
        spent.refund()
        raise _refused(409, "booking_verify_busy")
    try:
        return await _verify(request, ref, secret, spent)
    finally:
        gate.release(ref)


async def _verify(request: Request, ref: ScoutRef, secret: str, spent: deps.Receipt) -> JSONResponse:
    """The verification of one scout, its place claimed and its charges ``spent`` (:func:`verify_bookings`)."""
    plane = deps.get_plane(request)
    with deps.refunded_if_busy(spent):
        try:
            kept = await plane.booking(ref)
        except ScoutGone:
            raise deps.scout_not_found(request) from None
    if kept.provider != "calendly":
        spent.refund()
        raise _refused(409, "booking_verify_provider")
    waiting = sorted((page for page in kept.pages if page.status in _WAITING and page.invitees),
                     key=lambda page: _WAITING.index(page.status))
    verdicts, stopped, asked = await _ask_calendly(request, secret, waiting)
    if verdicts:
        await _keep(request, ref, verdicts, spent)
    if stopped == "calendly_token_refused":
        raise _refused(400, stopped)
    if stopped and not verdicts:
        if not asked:
            spent.refund()              # Calendly was asked nothing: the service's capacity, not the owner's check
        if stopped == "calendly_budget":
            raise deps.calendly_calls_spent(request)
        raise _refused(503, "calendly_unavailable", {"Retry-After": str(CALENDLY_RETRY_S)})
    confirmed = sum(verdicts.values())
    return JSONResponse({"checked": len(verdicts), "verified": confirmed, "not_confirmed": len(verdicts) - confirmed,
                         "left": len(waiting) - len(verdicts)})


async def _keep(request: Request, ref: ScoutRef, verdicts: dict[str, bool], spent: deps.Receipt) -> None:
    """Calendly's answers written, once more when the workspace is busy the first time; still busy, the check is handed
    back (503 ``scout_busy``) — its answers were real, and a check whose results were lost must not cost a check
    (K1g LOW h)."""
    plane = deps.get_plane(request)
    try:
        try:
            await plane.booking_verdicts(ref, verdicts)
        except ScoutBusy:
            with deps.refunded_if_busy(spent):
                await plane.booking_verdicts(ref, verdicts)
    except ScoutGone:
        raise deps.scout_not_found(request) from None


async def _ask_calendly(request: Request, secret: str,
                        pages: list[BookingPage]) -> tuple[dict[str, bool], str, int]:
    """Calendly's answer for each page, by ref — ``True`` when any of its invitees is an active booking carrying its
    ref, asked in the order they were reported — until the check stops (:class:`_Stopped`: the token refused, Calendly
    out of reach — a redirect, never followed, a 429, a 5xx, the network — the deadline, the minute's calls spent, or
    this check's own :data:`booking.MAX_VERIFY`). A page decided before the stop keeps its verdict; the page it stopped
    in has none. Also why it stopped (``""`` when it did not, or on its own bound) and how many calls it made. It waits
    for a place among the checks talking to Calendly (``deps.CalendlyGate``) inside its deadline. The client reaches
    ``api.calendly.com`` and nothing else, and is closed here."""
    verdicts: dict[str, bool] = {}
    asked = 0
    if not pages:
        return verdicts, "", asked
    client = deps.calendly_client(request)

    async def confirmed(page: BookingPage) -> bool:
        nonlocal asked
        for invitee in page.invitees:
            if asked >= booking.MAX_VERIFY:
                raise _Stopped("")
            if deps.calendly_call(request) is None:
                raise _Stopped("calendly_budget")
            asked += 1
            try:
                if await booking.check_invitee(client, secret, invitee, page.ref):
                    return True
            except CalendlyRefused:
                raise _Stopped("calendly_token_refused") from None
            except ApiUnavailable:
                raise _Stopped("calendly_unavailable") from None
        return False

    stopped = ""
    try:
        async with asyncio.timeout(VERIFY_DEADLINE_S), deps.calendly_gate(request).slots:
            for page in pages:
                verdicts[page.ref] = await confirmed(page)
    except _Stopped as stop:
        stopped = stop.code
    except TimeoutError:
        stopped = "calendly_unavailable"
    finally:
        await client.aclose()
    return verdicts, stopped, asked


@booking_routes.get("/api/public/book/{btoken}")
async def read_book(request: Request, btoken: str) -> JSONResponse:
    """A booking page, for its prospect (``publicview.public_book``): read from the scout's kept projection, so every
    word passed the name, contact and money nets; the page is marked opened the first time. ``embed_domain`` is the
    site's host, which the page itself sets again from its own ``location.host`` — or none, when Calendly cannot be
    told it (an IPv6 literal: ``booking.embed_domain_of``), and then the page opens Calendly in a new tab. A projection
    the page has to make — a miss of the kept ones — is charged to its scout's reads, the same allowance its share
    link's reads pay into (``public_read.run``, keyed as ``deps.scout_key`` keys the share link; K1g M2)."""
    spent = deps.charge(request, "book_view.ip", deps.client_ip(request))
    kept = deps.get_projections(request)
    with deps.refunded_if_busy(spent):
        opened = await deps.booking_page(request, btoken, opening=True)
        stored = await deps.scout_run(request, opened.scout)
        projection = await kept.of(opened.scout, stored,
                                   charge=lambda: deps.charge(request, "public_read.run", opened.scout_key))
    site = booking.embed_domain_of(deps.site_origin(request))
    return JSONResponse(await kept.run(lambda: publicview.public_book(projection.view, opened, embed_domain=site)))


@booking_routes.post("/api/public/book/{btoken}/report")
async def report_booking(request: Request, btoken: str) -> JSONResponse:
    """What the page's browser saw: ``{provider, ids}`` — Calendly's ``event_uri`` and ``invitee_uri``
    (``booking.validate_report``), for the page's own provider only. Every report is charged to its address
    (``book_report.ip``), junk included; the page's own allowance (``book_report.page``: a few a page, however many
    addresses send them) only for a report the page takes — checked first, so junk from anywhere cannot shut the page
    to its prospect's real report (K1g M2; audit BK-M2). Every report is counted and up to three distinct invitees are
    kept (K1g M1.3). The answer is the page's status and its label — "Reported by the prospect's browser — not
    verified." — never "booked"."""
    body = await json_object(request, max_bytes=REPORT_BODY_BYTES)
    address = deps.charge(request, "book_report.ip", deps.client_ip(request))
    provider = body.get("provider")
    ids = booking.validate_report(provider, body.get("ids"))
    if ids is None:
        raise _refused(400, "booking_report_invalid")
    with deps.refunded_if_busy(address):
        opened = await deps.booking_page(request, btoken)
    if provider != opened.provider:
        raise _refused(400, "booking_report_invalid")
    spent = deps.Receipt((address, deps.charge(request, "book_report.page", deps.scout_key(btoken))))
    with deps.refunded_if_busy(spent):
        page = await deps.get_plane(request).report_booking(btoken, ids["invitee"])
    if page is None:
        raise deps.scout_not_found(request)
    return JSONResponse({"status": page.status, "label": booking.STATUS_LABELS[page.status]})
