"""What the public routes share (architecture plan §5 rules 3, 4 and 6): the one gate, the one reader of a share
token, the plane and the kept projections, the caller's address, the site's origin, the booking routes' switch,
Calendly client and share of Calendly, the rate-limit receipts and the answers they refuse with. No public handler
reads ``request.app.state``, tests a mode or parses a token itself — that is all here (``tests/test_api_leaves.py``).

Every public 404 is the SAME bytes (:func:`scout_not_found`) — malformed, never issued, deleted, past its retention, a
wrong delete token, a workspace gone under its row — so nothing tells a guesser which one it hit, and each one is
charged to the guesser's address (``public_miss.ip``, about 30 per ten minutes; HANDOFF §3.2). A 404 is ONLY that: a
store or a control plane that cannot be read right now is a 503 (:func:`scout_busy`; B2 review access-4), because the
site forgets a scout, and its owner's delete token, on any 404."""

from __future__ import annotations

import asyncio
import hashlib
import math
import re
from collections.abc import Awaitable, Callable, Iterator
from contextlib import AsyncExitStack, contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Protocol, TypeVar

import httpx
from fastapi import HTTPException, Request

from .. import auth, booking
from ..auth import Charge, Principal
from ..config import Settings
from ..control import ControlPlane, is_public_token          # the handle's one shape (control.py owns it)
from ..publicplane import OpenedPage, PublicPlane, ScoutBusy, ScoutGone, ScoutReader, ScoutRef, StoredRun
from ..store import Store
from ..tenancy import Runs, production_user_agent
from .errors import Problem, problem_response
from .projections import Projections
from .responses import JSONResponse

if TYPE_CHECKING:
    from ..apiclient import ApiClient

NO_SUCH_SCOUT = "There is no such scout."
NOT_PUBLIC = "This service does not serve public scouts."
STREAMS_BUSY = "Too many scouts are being watched live right now. Try again in a moment."
STREAMS_RETRY_S = 5
SCOUT_BUSY = "This scout cannot be read right now. Try again in a moment."
SCOUT_BUSY_RETRY_S = 5

T = TypeVar("T")


class Limiter(Protocol):
    """The part of ``auth.RateLimiter`` the routes use: a token spent with a receipt, or ``None`` when denied."""

    def charge(self, scope: str, key: str, *, limit: int, per_seconds: float) -> Charge | None: ...


@dataclass(frozen=True)
class Receipt:
    """The tokens :func:`charge_all` spent together; :meth:`refund` hands each back once (``Charge.refund``)."""

    charges: tuple[Charge, ...] = ()

    def refund(self) -> None:
        for spent in self.charges:
            spent.refund()


def client_ip(request: Request) -> str:
    return auth.client_ip(request, request.app.state.client_ip_header)


def _limiter(request: Request) -> Limiter:
    return request.app.state.limiter


def _denied(scope: str, request: Request) -> HTTPException:
    """429 for a scope with no token left. A denied receipt carries no wait of its own, so this answers the time one
    token takes to come back — the longest the caller can need to wait (B1b: an upper bound, never too short)."""
    limit, per = auth.rate_limit(scope, request.app.state.hosting)
    return auth.rate_limited(math.ceil(per / max(1, limit)))


def charge(request: Request, scope: str, key: str) -> Charge:
    """One token of ``scope`` for ``key``, or the 429. ``hosting`` is always passed: a scope whose limit the
    operator sets (``auth._CONFIGURED_LIMITS``) answers the deployment's number."""
    limit, per = auth.rate_limit(scope, request.app.state.hosting)
    spent = _limiter(request).charge(scope, key, limit=limit, per_seconds=per)
    if spent is None:
        raise _denied(scope, request)
    return spent


def charge_all(request: Request, *pairs: tuple[str, str]) -> Receipt:
    """A token of every ``(scope, key)`` or of none: a denial hands back what this call spent before it."""
    spent: list[Charge] = []
    try:
        for scope, key in pairs:
            spent.append(charge(request, scope, key))
    except HTTPException:
        Receipt(tuple(spent)).refund()
        raise
    return Receipt(tuple(spent))


async def public_only(request: Request) -> None:
    """The public routes' one gate (``Routes(dependencies=[Depends(public_only)])``): every public route is installed
    in every mode, and answers this 404 on a server that is not public — before it reads anything."""
    if not request.app.state.hosting.public:
        raise Problem(404, NOT_PUBLIC, code="not_public")


async def local_only(request: Request) -> None:
    """The gate of the local demo's own routes (standing scouts, docs/adr/0025): 404 on an internet-facing server,
    before anything is read."""
    if request.app.state.hosting.internet_facing:
        raise Problem(404, "Standing scouts run on your own machine only (local mode).", code="not_found")


def app_runs(request: Request) -> Runs:
    """The process's run supervisor."""
    return request.app.state.runs


def app_moment(request: Request) -> datetime:
    """Now, on the server's clock (``app.state.clock`` where one is set)."""
    clock = request.app.state.clock
    return clock() if clock else datetime.now(timezone.utc)


def get_plane(request: Request) -> PublicPlane:
    return request.app.state.public


def get_projections(request: Request) -> Projections:
    return request.app.state.projections


def site_origin(request: Request) -> str:
    """The site's origin (``Hosting.client_origin``): where a booking page lives, and whose host a framed Calendly page
    is told (``booking.embed_domain_of``)."""
    return request.app.state.hosting.client_origin


async def bookings_checked(request: Request) -> None:
    """The switch of the booking verification route (``PHIUTO_BOOKING_VERIFY``), a dependency of that route as
    :func:`public_only` is of every public one: off, it answers this 404 before the handler reads a body or a token
    (K1 review M-2; architecture plan §5 rule 3 — no handler tests ``hosting``)."""
    if request.app.state.hosting.booking_verify != "calendly_token":
        raise Problem(404, booking.REFUSALS["booking_verify_off"], code="booking_verify_off")


@dataclass(frozen=True)
class MapsCheck:
    """What the Google Maps check needs of the app (``api/places.py``)."""

    settings: Settings
    internet_facing: bool
    transport: httpx.AsyncBaseTransport | None      # a test's ``MockTransport``; ``None`` is httpx's own


def maps_check(request: Request) -> MapsCheck:
    state = request.app.state
    return MapsCheck(state.settings, state.hosting.internet_facing, getattr(state, "maps_transport", None))


def calendly_client(request: Request) -> ApiClient:
    """A client for the one call a booking verification makes (``booking.calendly_client``: api.calendly.com and
    nothing else), with the service's own user agent and the app's transport (``state.booking_transport``: a test's
    ``MockTransport``; ``None`` is httpx's own). The caller closes it."""
    state = request.app.state
    return booking.calendly_client(user_agent=production_user_agent(state.hosting), transport=state.booking_transport)


class CalendlyGate:
    """The booking verifications' share of Calendly, one per app (K1g M3; audit BK-M3 — fifteen addresses reached
    Calendly 246 times in 25 s and starved every honest owner): at most ``booking.VERIFY_AT_ONCE`` verifications talk to
    Calendly at once, process-wide (:attr:`slots`: a third waits its turn inside its own deadline), and a scout has at
    most one verification running (:meth:`claim`). The calls themselves are counted by the limiter
    (:func:`calendly_call`). On the event loop only, like the plane."""

    def __init__(self, at_once: int = booking.VERIFY_AT_ONCE) -> None:
        self.slots = asyncio.Semaphore(at_once)
        self._verifying: set[ScoutRef] = set()

    def claim(self, scout: ScoutRef) -> bool:
        """Mark ``scout`` as being verified; ``False`` when it is already (its owner's second check while one runs)."""
        if scout in self._verifying:
            return False
        self._verifying.add(scout)
        return True

    def release(self, scout: ScoutRef) -> None:
        self._verifying.discard(scout)


def calendly_gate(request: Request) -> CalendlyGate:
    """The app's :class:`CalendlyGate` — made the first time a verification asks, on the event loop that serves it (an
    asyncio semaphore belongs to one loop), and kept on the app's state from then on."""
    state = request.app.state
    gate = getattr(state, "calendly_gate", None)
    if gate is None:
        gate = state.calendly_gate = CalendlyGate()
    return gate


def calendly_call(request: Request) -> Charge | None:
    """One of the minute's calls to Calendly, all owners together (``booking_verify.calls``, the operator's
    PHIUTO_BOOKING_VERIFY_CALLS_PER_MIN) — taken before each call is made; ``None`` when the minute's are spent."""
    limit, per = auth.rate_limit("booking_verify.calls", request.app.state.hosting)
    return _limiter(request).charge("booking_verify.calls", "calendly", limit=limit, per_seconds=per)


def calendly_calls_spent(request: Request) -> HTTPException:
    """The 429 for a verification that could ask Calendly nothing: the minute's calls are spent."""
    return _denied("booking_verify.calls", request)


def _no_such_scout() -> HTTPException:
    return Problem(404, NO_SUCH_SCOUT, code="not_found")


def scout_not_found(request: Request) -> HTTPException:
    """The public 404, charged to the caller's address first (a spent allowance answers 429 instead)."""
    charge(request, "public_miss.ip", client_ip(request))
    return _no_such_scout()


async def scout_busy(_request: Request, _exc: Exception) -> JSONResponse:
    """The answer to ``publicplane.ScoutBusy`` on every public route (``public.install``): 503 with a wait, which
    the site retries — never the 404 after which it forgets the scout. Charged to nothing: nothing was answered. A
    lookup that could not be answered hands its guess back (:func:`scout_handle`), and a route that charged the scout
    or the caller before its store turned out unreadable hands that back too (:func:`refunded_if_busy`,
    :func:`stream_reader`; B2f review m-8) — else the site's retries through an outage drained the allowances every
    viewer of the scout shares."""
    return problem_response(503, SCOUT_BUSY, "scout_busy", {"Retry-After": str(SCOUT_BUSY_RETRY_S)})


@contextmanager
def refunded_if_busy(spent: Charge | Receipt) -> Iterator[None]:
    """``with refunded_if_busy(spent):`` around what a route does with the plane after charging — ``spent`` handed
    back when the plane raises ``ScoutBusy`` (:func:`scout_busy`: a 503 is charged to nothing)."""
    try:
        yield
    except ScoutBusy:
        spent.refund()
        raise


async def _resolved(request: Request, token: str, lookup: Callable[[], Awaitable[T | None]]) -> T:
    """What ``token`` opens by ``lookup``, or the public 404 — the guess charged to the caller's address BEFORE it is
    looked up, and handed back when it opens something or the lookup could not be answered (``ScoutBusy``)."""
    guess = charge(request, "public_miss.ip", client_ip(request))
    try:
        found = await lookup() if is_public_token(token) else None
    except BaseException:
        guess.refund()
        raise
    if found is None:
        raise _no_such_scout()
    guess.refund()
    return found


async def scout_handle(request: Request, token: str) -> ScoutRef:
    """The ONLY reader of a share token: its shape (``control``'s), then the plane's lookup; anything else is the
    public 404. The guess is charged to the caller's address BEFORE it is looked up (``public_miss.ip``; B2 review
    access-2), so that allowance bounds the guesses evaluated and not only the answers given; a token that opens a
    scout — or a lookup that could not be answered (``ScoutBusy``) — hands the charge back: only a miss costs. The
    token travels in the path; this is also the one seam a later transport (a header) would change."""
    return await _resolved(request, token, lambda: get_plane(request).lookup(token))


async def scout_owner(request: Request, token: str, delete_token: str) -> ScoutRef:
    """The scout a share token opens, for the holder of its delete token only — the owner's capability (Ruling 16
    REVISED), which a scout's booking link needs too (K1). A wrong or missing delete token is the same 404, charged
    the same, as an unknown scout."""
    ref = await scout_handle(request, token)
    if not await get_plane(request).owns(token, delete_token):
        raise scout_not_found(request)
    return ref


async def booking_page(request: Request, page_token: str, *, opening: bool = False) -> OpenedPage:
    """The ONLY reader of a booking page's token (K1), as :func:`scout_handle` is of a share token: the same shape,
    the same charged guess, the same 404 for every token that opens nothing — a share or delete token included.
    ``opening``: the page is marked opened."""
    return await _resolved(request, page_token,
                           lambda: get_plane(request).booking_page(page_token, opening=opening))


async def scout_run(request: Request, ref: ScoutRef) -> StoredRun:
    """The stored run of a scout :func:`scout_handle` resolved, with its version, or the public 404 when it went
    since."""
    stored = await get_plane(request).read_run(ref)
    if stored is None:
        raise scout_not_found(request)
    return stored


def scout_key(token: str) -> str:
    """What a per-scout allowance (``public_events.run``, ``public_read.run``, ``public_export.run``) — and a booking
    page's (``book_report.page``) — is keyed by: the token's hash, so no working link is ever a key in the limiter's
    memory."""
    return hashlib.sha256(token.encode("ascii", "replace")).hexdigest()


async def stream_reader(request: Request, token: str, ref: ScoutRef) -> tuple[ScoutReader, AsyncExitStack]:
    """What one public event stream holds for its life (ledger Ruling 32): the address's and the scout's stream
    allowance, charged BEFORE the stream exists; a place in the service's live-stream gauge (429 ``streams_busy``
    when it is full, which hands the allowance back — the service's capacity is not the visitor's fault); and ONE
    reader. The returned stack gives the place and the reader back when closed — by the response, whatever way it
    ends (``streams.sse_response``) — the place FIRST (B2 review streams-02): closing a reader waits on a worker
    thread, which a busy pool can make long, and the place is what every other viewer is waiting for. A reader that
    cannot open gives the place back, and — its store unreadable right now (``ScoutBusy``) — the allowance too."""
    ip = client_ip(request)
    receipt = charge_all(request, ("public_events.ip", ip), ("public_events.run", scout_key(token)))
    plane = get_plane(request)
    if not await plane.claim():
        receipt.refund()
        raise Problem(429, STREAMS_BUSY, code="streams_busy", headers={"Retry-After": str(STREAMS_RETRY_S)})
    held = AsyncExitStack()
    try:
        with refunded_if_busy(receipt):
            reader = await held.enter_async_context(plane.reader(ref))
    except BaseException as exc:
        await plane.release()
        if isinstance(exc, ScoutGone):
            raise scout_not_found(request) from None
        raise
    held.push_async_callback(plane.release)         # pushed last, so the stack runs it first
    return reader, held


# ── the account and local routes' helpers (moved verbatim from ``server.py``, WP23) ─────────────────────────────────
# Their handlers read ``request.app.state`` themselves (the dormant legacy surface, ledger Ruling 51: a typed accessor
# for each of ~100 reads was rejected in the plan, §3 API-5); what they share is here, the one place besides the public
# providers above that does.

ENGINE_ID = re.compile(r"[a-f0-9]{12}")       # run and document ids; anything else is "no such …" without a lookup
_LOCAL_ONLY_ACCOUNTS = "This Phiuto runs in local mode, where there are no accounts."


# ── small helpers the routes share ───────────────────────────────────────────


def require_principal(request: Request) -> Principal:
    """The caller. Local mode: the synthetic principal. Hosted: the session cookie, or 401. A plain
    ``def`` so FastAPI runs the SQLite read in its thread pool."""
    state = request.app.state
    return auth.principal_dependency(state.control, state.hosting)(request)


def enforce(request: Request, scope: str, key: str) -> None:
    limit, per = auth.rate_limit(scope)
    allowed, retry = request.app.state.limiter.allow(scope, key, limit=limit, per_seconds=per)
    if not allowed:
        raise auth.rate_limited(retry)


def give_back(request: Request, scope: str, key: str) -> None:
    limit, per = auth.rate_limit(scope)
    request.app.state.limiter.refund(scope, key, limit=limit, per_seconds=per)


def store_of(request: Request, principal: Principal) -> Store:
    try:
        return request.app.state.workspaces.store_for(principal.workspace_id)
    except ValueError:
        # the session was read just before its workspace was deleted: there is nobody to answer for
        raise Problem(401, "Sign in to continue.", code="sign_in") from None


def app_settings(request: Request) -> Settings:
    """The server's own settings, never one run's."""
    return request.app.state.settings


def audit(request: Request, workspace_id: str, actor: str, action: str, detail: dict[str, Any] | None = None) -> None:
    """Identifiers and counts only (``identity/12`` §6.4). Local mode keeps no audit log: there is one
    user, and the machine is theirs."""
    control: ControlPlane | None = request.app.state.control
    if control is not None:
        control.audit(workspace_id, actor, action, detail or {})


def hosted_only(request: Request) -> ControlPlane:
    control: ControlPlane | None = request.app.state.control
    if request.app.state.hosting.public:
        raise auth.NoAccounts()             # public mode has a control plane, and still no accounts
    if control is None or not request.app.state.hosting.hosted:
        raise Problem(404, _LOCAL_ONLY_ACCOUNTS, code="local_mode")
    return control


def run_or_404(store: Store, run_id: str) -> dict[str, Any]:
    run = store.get_run(run_id) if ENGINE_ID.fullmatch(run_id) else None
    if not run:
        raise Problem(404, "There is no such run in this workspace.", code="not_found")
    return run


def document_or_404(store: Store, doc_id: str, *, with_text: bool = False) -> dict[str, Any]:
    doc = store.get_document(doc_id, with_text=with_text) if ENGINE_ID.fullmatch(doc_id) else None
    if not doc:
        raise Problem(404, "There is no such document in this workspace.", code="not_found")
    return doc
