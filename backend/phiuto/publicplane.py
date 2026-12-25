"""The public scout's control plane, behind one interface (ledger Ruling 42; architecture plan §5 rule 5).

The ``/api/public/*`` routes (``api/public.py``) call :class:`PublicPlane` and nothing else that keeps state: start a
scout, resolve a share token, read a scout and its ledger, delete one, say whether a new one would be admitted, and
count the event streams open at once. :class:`LocalPublicPlane` is its one implementation — the in-process one:
``tenancy.Runs`` (the supervisor, its admission and its watchdog), ``control.ControlPlane`` (the handles and the
day's spend) and ``tenancy.Workspaces`` (one directory per scout, read on private connections).

**This is the seam a Redis/Postgres/Vercel-Sandbox implementation replaces** (docs/security/
VERCEL-ARCHITECTURE.md): the engine, the serializer (``publicview``) and the routes do not change. Its rules, for
any implementation:

* every method is ``async``: a remote plane waits on a network, and the local one on SQLite off the event loop;
* :meth:`PublicPlane.lookup` resolves a share token to an opaque :class:`ScoutRef` — the engine's run id and the
  workspace stay inside the plane — and maps every way a token opens nothing (never issued, deleted, past its
  retention, a workspace retired or removed under its row) to ``None``, so the routes answer them alike;
* :meth:`PublicPlane.read_run` answers the row with its version (:class:`StoredRun`), a value that changes whenever the
  row does: the routes keep one projection per finished version (``api.projections``);
* a database that cannot be read RIGHT NOW is not a token that opens nothing: every method raises :class:`ScoutBusy`
  for it, which the routes answer 503 (B2 review access-4) — the site drops a scout, and its owner's delete token,
  on any 404;
* one event stream holds ONE reader for its whole life (:meth:`PublicPlane.reader`): polled every half second, a
  connection per tick would run the schema script and a WAL checkpoint twice a second per viewer;
* the live-stream gauge (:meth:`PublicPlane.claim` / :meth:`PublicPlane.release`) bounds the streams the whole
  service holds open, whatever the per-address limits let through;
* a scout's booking link and its pages (K1, ledger Ruling 77) are the plane's too: the owner's capability is the
  delete token (:meth:`PublicPlane.owns`), a page is opened by its own token (:meth:`PublicPlane.booking_page`) —
  derived from the DELETE token (``booking.page_token``; K1g M1), kept as its SHA-256 only — and every way a page
  token opens nothing answers ``None``, as a share token's lookup does. A page opens only while BOTH its token is kept
  and its workspace row names it, so a set writes the tokens first and the rows last, and a revocation deletes the
  rows first and the tokens last: a write that fails half-way leaves no page that opens without being shown to its
  owner, and none that is shown without opening (K1g LOW a).

Rate limits are not the plane's: they stay in the request layer (``api/deps.py``), behind their own small
``Limiter`` surface."""

from __future__ import annotations

import asyncio
import dataclasses
import hashlib
import json
import sqlite3
import weakref
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, AsyncIterator, Callable, Literal, Mapping, Protocol, Sequence, TypeVar

from . import booking
from .booking import BookingLink

if TYPE_CHECKING:
    from .scoutbrief import CompanyInputs, PreviousScout
    from .store import Store
    from .tenancy import Runs, Workspaces

# why a new public scout would be refused right now (tenancy.Runs.admission_state / admission_state_for), in one
# word and never a sum; the two visitor_* reasons belong to one visitor, never to the service's answer, and
# "misconfigured" says no visitor could ever be admitted on this configuration (tenancy.Runs._misconfigured)
AdmissionReason = Literal["ok", "daily_cap", "concurrency", "closing", "visitor_busy", "visitor_share",
                          "misconfigured", "storage"]      # storage: B1d, audit R9 (tenancy.Runs._storage_full)

# Event streams the whole service holds open at once (ledger Ruling 32; HANDOFF §6 "Streams and bodies"): each is a
# held connection and a poll loop, and the per-address and per-scout limits bound one address's and one link's
# share, not the sum. Past it a new stream is refused with a wait; a closed one gives its place back.
LIVE_STREAMS_MAX = 100


@dataclass(frozen=True)
class PublicScout:
    """What starting an anonymous scout hands back, ONCE (ledger Ruling 16 REVISED): the share ``token`` that
    opens it, the separate ``delete_token`` that alone may delete it, and the engine's ``run_id`` — internal, never
    a visitor's handle. The control plane keeps only the SHA-256 of each token, so a lost token is lost; retention
    removes its scout regardless. Both tokens are left out of ``repr``: a log line that prints this object must not
    carry a working link."""

    token: str = field(repr=False)
    delete_token: str = field(repr=False)
    run_id: str


@dataclass(frozen=True)
class ScoutRef:
    """What :meth:`PublicPlane.lookup` resolves a share token to. Opaque to the routes: only the plane that made it
    reads it (the local plane keeps the workspace and the engine's run id here — both internal, so out of
    ``repr``)."""

    workspace_id: str = field(repr=False)
    run_id: str = field(repr=False)


@dataclass(frozen=True)
class StoredRun:
    """What :meth:`PublicPlane.read_run` answers: a scout's stored run row (``Store.get_run``'s shape) and its
    ``version`` — a value that changes whenever anything in the row does, which the routes keep a projection of it by
    (``api.projections``). The local plane digests the row where it read it (:func:`row_version`); another plane may
    answer a version its own store keeps, provided an erasure that rewrites a finished row changes it too."""

    row: dict[str, Any] = field(repr=False)
    version: str


def row_version(row: dict[str, Any]) -> str:
    """The stored row's content, digested — not ``(updated_at, status)``: ``updated_at`` has whole seconds while a live
    run writes its row several times a second, and an erasure or a forgotten document rewrites a finished run without
    touching it (``Store._erase_from_runs``), so a key on those two would serve an erased name for as long as it was
    kept. ASCII-escaped, so a lone surrogate in a stored string cannot make it unencodable, and ``str`` for anything
    JSON has no form for. Called in the worker thread that read the row, never on the event loop (B2f review m-13):
    about half a millisecond for a 300 KiB row, on every read and export."""
    text = json.dumps(row, ensure_ascii=True, separators=(",", ":"), default=str)
    return hashlib.sha256(text.encode("ascii")).hexdigest()


@dataclass(frozen=True)
class BookingPage:
    """One lead's booking page as the plane keeps it (K1): its lead, the ref the provider is told, its status, how
    many reports it had, and — for the verification call only — the invitees reports named, at most
    ``booking.MAX_REPORTED_INVITEES`` in the order reported (K1g M1.3; out of ``repr``: pseudonymous personal data,
    research record §A.2). No token: only its hash is kept, and the page's address is derived again from the OWNER's
    delete token (``booking.page_token``; K1g M1)."""

    lead_id: str
    ref: str
    status: str
    report_count: int = 0
    invitees: tuple[str, ...] = field(default=(), repr=False)


@dataclass(frozen=True)
class Booking:
    """A scout's booking link — ``provider`` and ``url`` empty when it has none — and its pages, in the order they
    were minted."""

    provider: str
    url: str
    pages: tuple[BookingPage, ...] = ()


@dataclass(frozen=True)
class OpenedPage:
    """What a booking page's token opens: the scout (opaque, as a :class:`ScoutRef` always is), its link as it is now,
    when the page expires, the page — and ``scout_key``, what the scout's own allowances are keyed by (its share
    token's SHA-256, ``api.deps.scout_key``'s key), so the page's opens pay into the scout's reads (K1g M2). Neither
    the scout nor its key is in ``repr``."""

    scout: ScoutRef = field(repr=False)
    provider: str
    url: str
    expires_at: str
    page: BookingPage
    scout_key: str = field(repr=False)


class ScoutGone(LookupError):
    """The scout a :class:`ScoutRef` named can no longer be read: deleted, retired or swept since the lookup."""


class ScoutBusy(Exception):
    """What the plane keeps could not be read or changed right now — a locked or failing database, a directory that
    would not go — and a retry may well succeed. Never "no such scout": it is raised before a token is known as much as
    after (a control plane that cannot be read answers every token alike), so it tells a guesser nothing. The routes
    answer it 503 (``api/public.py``)."""


class ScoutReader(Protocol):
    """One scout's ledger and provenance record, on one connection — for the life of one event stream, or of one
    page of the record."""

    async def events_after(self, after_seq: int) -> list[dict[str, Any]]:
        """The ledger entries after ``after_seq``, oldest first; ``[]`` when none — or when the store cannot be
        read this tick (the stream's end is decided by :meth:`PublicPlane.is_live` and the handle, not here)."""
        ...

    async def status(self) -> str:
        """The run's status now, ``""`` when it cannot be read."""
        ...

    async def sources_after(self, after_seq: int, *, lane: str = "", limit: int = 200) -> list[dict[str, Any]]:
        """A page of the record's rows after ``after_seq``, in order (``Store.sources_after``'s shape); raises
        :class:`ScoutBusy` when the store cannot be read — a page, unlike a stream's tick, is answered once."""
        ...

    async def source_counts(self) -> dict[str, dict[str, int]]:
        """``{lane: {kind: n}}`` over the whole record; raises :class:`ScoutBusy` as :meth:`sources_after` does."""
        ...


class PublicPlane(Protocol):
    async def start(self, website: str, *, client_ip: str, market: Sequence[str] = (), brief: str = "",
                    personas: Sequence[str] = (), signals: Sequence[str] = (),
                    company: CompanyInputs | None = None) -> PublicScout:
        """Admit and start a scout, or raise ``tenancy.RunRefused`` before anything of it exists. ``market``: where to
        look (C1), at most ``geo.MAX_MARKETS`` canonical names of ``geo.MARKETS`` — the run's geographies; ``company``:
        the closed narrowing of ``scoutbrief``. Any value outside those sets is a caller's mistake (``ValueError``),
        never a visitor's text passed on. Empty: the site says."""
        ...

    async def previous(self, ref: ScoutRef) -> PreviousScout:
        """What "scout again" carries over from this scout: what it showed, its marks and its closed choices. Raises
        :class:`ScoutGone` when the scout went since the lookup, :class:`ScoutBusy` as everywhere."""
        ...

    async def mark(self, ref: ScoutRef, lead_id: str, mark: str, reason: str) -> bool:
        """The owner's mark on a company of the stored result (``"clear"`` withdraws it), kept in the scout's own
        workspace and removed with it; False when the result holds no such lead. Raises as :meth:`previous` does."""
        ...

    async def lookup(self, token: str) -> ScoutRef | None:
        """The scout a share token opens, or ``None`` for every token that opens none; :class:`ScoutBusy` when the
        handles cannot be read right now."""
        ...

    async def read_run(self, ref: ScoutRef) -> StoredRun | None:
        """The stored run row and its version (:class:`StoredRun`), ``None`` when the scout is gone since the lookup,
        and :class:`ScoutBusy` when its store cannot be read right now."""
        ...

    def reader(self, ref: ScoutRef) -> AbstractAsyncContextManager[ScoutReader]:
        """``async with plane.reader(ref) as r``: raises :class:`ScoutGone` on entry when the scout is gone, and
        :class:`ScoutBusy` when its store cannot be opened right now."""
        ...

    async def is_live(self, ref: ScoutRef) -> bool:
        """Whether the scout may still write to its ledger — a stream keeps reading while this is true."""
        ...

    async def delete(self, token: str, delete_token: str) -> bool:
        """The owner's delete. ``False``, one answer for all, for a token or a delete token that opens nothing;
        ``tenancy.RunRefused("workspace_busy")`` when its run will not stop or another removal of it is under way;
        :class:`ScoutBusy` when its storage could not be read or removed — a directory that would not go (``OSError``),
        a record that could not be written — in which case the handle is kept and a retry finishes the job (B2 review
        conformance-09: those left a generic 500 with the scout already retired)."""
        ...

    async def admission_state_for(self, client_ip: str) -> tuple[bool, AdmissionReason]:
        """Whether a scout this caller started now would be admitted, and if not why, in one word — the service's
        reasons and the caller's own two. Never a sum of money."""
        ...

    async def claim(self) -> bool:
        """Take a place for one live event stream; ``False`` when the service holds its most already."""
        ...

    async def release(self) -> None:
        """Give a place :meth:`claim` took back — once per successful claim."""
        ...

    async def owns(self, token: str, delete_token: str) -> bool:
        """Whether ``delete_token`` is the one minted with this share token — the owner's capability, which a scout's
        booking link needs (K1). ``False``, one answer for all, for every pair that is not; :class:`ScoutBusy` when
        the handles cannot be read right now."""
        ...

    async def booking(self, ref: ScoutRef) -> Booking:
        """The scout's booking link and its pages; :class:`ScoutGone` when the scout is gone since its lookup."""
        ...

    async def set_booking(self, delete_token: str, ref: ScoutRef, link: BookingLink,
                          lead_ids: Sequence[str]) -> Booking:
        """Set (or change) the scout's link, and give each of ``lead_ids`` that has none a page — a fresh ref
        (``booking.mint_ref``), its token derived from the owner's ``delete_token`` (K1g M1) — kept until the scout's
        retention ends. A page already minted keeps its ref and token. The tokens are kept before the pages are
        written, so a set that fails half-way shows no page that does not open (K1g LOW a). :class:`ScoutGone` when
        the scout went meanwhile."""
        ...

    async def revoke_booking(self, ref: ScoutRef) -> None:
        """The link and every page gone: the pages first — from then on no page token opens anything — then their
        tokens, so a revocation that fails half-way never leaves a page that opens without being shown (K1g LOW a)."""
        ...

    async def booking_page(self, page_token: str, *, opening: bool = False) -> OpenedPage | None:
        """What a page token opens, or ``None`` for every token that opens nothing — malformed, never issued, revoked,
        expired, or its scout gone or past its retention. ``opening``: an issued page is marked opened."""
        ...

    async def report_booking(self, page_token: str, invitee: str) -> BookingPage | None:
        """A booking the page's browser reported — Calendly's invitee URI, already checked (``booking.validate_report``;
        its path names the event too): every report is counted, and up to ``booking.MAX_REPORTED_INVITEES`` distinct
        invitees are kept for a check (K1g M1.3). ``None`` as :meth:`booking_page`."""
        ...

    async def booking_verdicts(self, ref: ScoutRef, verdicts: Mapping[str, bool]) -> None:
        """What Calendly answered for reported pages, by ref: verified, or not confirmed."""
        ...


class _LocalReader:
    """A scout's store, opened by ``Workspaces.reading`` on a private connection: every read in a worker thread
    (the connection is ``check_same_thread=False`` and locked)."""

    def __init__(self, store: Store, run_id: str) -> None:
        self._store, self._run_id = store, run_id

    async def events_after(self, after_seq: int) -> list[dict[str, Any]]:
        try:
            return await asyncio.to_thread(self._store.events_after, self._run_id, after_seq)
        except sqlite3.Error:
            return []                   # its directory is being removed under it: the handle's end says "gone"

    async def status(self) -> str:
        try:
            run = await asyncio.to_thread(self._store.get_run, self._run_id)
        except sqlite3.Error:
            return ""
        return str((run or {}).get("status") or "")

    async def sources_after(self, after_seq: int, *, lane: str = "", limit: int = 200) -> list[dict[str, Any]]:
        try:
            return await asyncio.to_thread(self._store.sources_after, self._run_id, after_seq, lane=lane, limit=limit)
        except sqlite3.Error:
            raise ScoutBusy() from None

    async def source_counts(self) -> dict[str, dict[str, int]]:
        try:
            return await asyncio.to_thread(self._store.source_counts, self._run_id)
        except sqlite3.Error:
            raise ScoutBusy() from None


class LocalPublicPlane:
    """The in-process plane: one server process, its memory and its SQLite files. The control plane is reached
    through the supervisor (``Runs.public_lookup``, ``Runs.delete_public_run``), which owns it in public mode.

    A workspace id the supervisor refuses — retired by a removal, or its directory gone (``ValueError``) — is a scout
    that is gone; a SQLite error is a database that cannot be read right now (:class:`ScoutBusy`)."""

    def __init__(self, runs: Runs, workspaces: Workspaces, *, max_streams: int | None = None) -> None:
        self._runs, self._workspaces = runs, workspaces
        self._max_streams = LIVE_STREAMS_MAX if max_streams is None else max(0, max_streams)
        self._streams = 0
        # One booking write (set, revoke) at a time PER SCOUT, awaited on the loop before its worker thread (K1g LOW d;
        # audit L4-06: one process-wide threading lock, taken inside the thread, made every scout's write wait for any
        # other's, each holding a pool thread while it waited). Each write reads a scout's pages, then writes the
        # control plane and its workspace: two at once must not mint two refs for one lead or revive a page
        # mid-revocation. A scout's lock lives while a write holds or awaits it — weakly kept, so none is kept past.
        self._booking_locks: weakref.WeakValueDictionary[ScoutRef, asyncio.Lock] = weakref.WeakValueDictionary()

    async def start(self, website: str, *, client_ip: str, market: Sequence[str] = (), brief: str = "",
                    personas: Sequence[str] = (), signals: Sequence[str] = (),
                    company: CompanyInputs | None = None) -> PublicScout:
        # loop-affine, like the whole supervisor
        return self._runs.start_public(website, client_ip=client_ip, market=market, brief=brief, personas=personas,
                                       signals=signals, company=company)

    async def previous(self, ref: ScoutRef) -> PreviousScout:
        # here, not at the top: ``hosting`` imports this module, and marks reaches back to it
        from . import marks
        from .scoutbrief import previous_scout

        def read() -> PreviousScout:
            with self._workspaces.reading(ref.workspace_id) as store:
                row = store.get_run(ref.run_id)
                if row is None:
                    raise ValueError("the scout's run is gone")
                return previous_scout(row, marks.current(store, ref.run_id))
        return await _in_workspace(read)

    async def mark(self, ref: ScoutRef, lead_id: str, mark: str, reason: str) -> bool:
        from . import marks         # as in :meth:`previous`

        # a visitor's settings: company memory is off for them, so a mark is a row of this scout and nothing else
        settings = dataclasses.replace(self._runs.base, visitor=True)

        def write() -> bool:
            with self._workspaces.reading(ref.workspace_id) as store:
                leads = ((store.get_run(ref.run_id) or {}).get("result") or {}).get("leads") or []
                if not any(lead.get("id") == lead_id for lead in leads):
                    return False
                if mark == "clear":
                    marks.withdraw(store, settings, ref.run_id, lead_id)
                else:
                    marks.record(store, settings, ref.run_id, lead_id, mark, reason=reason)
                return True
        async with self._scout_lock(ref):
            return await _in_workspace(write)

    async def lookup(self, token: str) -> ScoutRef | None:
        try:
            found = await asyncio.to_thread(self._runs.public_lookup, token)
        except ValueError:
            return None
        except sqlite3.Error:
            raise ScoutBusy() from None
        return ScoutRef(*found) if found is not None else None

    async def read_run(self, ref: ScoutRef) -> StoredRun | None:
        def read() -> StoredRun | None:
            with self._workspaces.reading(ref.workspace_id) as store:
                row = store.get_run(ref.run_id)
            return StoredRun(row, row_version(row)) if row is not None else None
        try:
            return await asyncio.to_thread(read)
        except ValueError:
            return None
        except sqlite3.Error:
            raise ScoutBusy() from None

    @asynccontextmanager
    async def reader(self, ref: ScoutRef) -> AsyncIterator[ScoutReader]:
        try:
            opened = self._workspaces.reading(ref.workspace_id)
            store = await asyncio.to_thread(opened.__enter__)
        except ValueError:
            raise ScoutGone() from None
        except sqlite3.Error:
            raise ScoutBusy() from None
        try:
            yield _LocalReader(store, ref.run_id)
        finally:
            await asyncio.to_thread(opened.__exit__, None, None, None)

    async def is_live(self, ref: ScoutRef) -> bool:
        return self._runs.is_live(ref.workspace_id, ref.run_id)

    async def delete(self, token: str, delete_token: str) -> bool:
        from .control import ControlError      # here: control imports hosting, which imports this module
        try:
            return await self._runs.delete_public_run(token, delete_token)
        except (OSError, sqlite3.Error, ControlError):
            raise ScoutBusy() from None

    async def admission_state_for(self, client_ip: str) -> tuple[bool, AdmissionReason]:
        return self._runs.admission_state_for(client_ip)

    async def claim(self) -> bool:
        if self._streams >= self._max_streams:
            return False
        self._streams += 1              # no await since the check: two claims cannot both take the last place
        return True

    async def release(self) -> None:
        self._streams = max(0, self._streams - 1)

    # ── booking links (K1): every read and write in a worker thread; a workspace the supervisor refuses is a scout
    # that is gone, a SQLite error a store that cannot be read right now

    async def owns(self, token: str, delete_token: str) -> bool:
        try:
            return await asyncio.to_thread(self._runs.public_owner, token, delete_token)
        except sqlite3.Error:
            raise ScoutBusy() from None

    async def booking(self, ref: ScoutRef) -> Booking:
        def read() -> Booking:
            with self._workspaces.reading(ref.workspace_id) as store:
                return _booking(store.booking_link(ref.run_id), store.booking_pages(ref.run_id))
        return await _in_workspace(read)

    def _scout_lock(self, ref: ScoutRef) -> asyncio.Lock:
        lock = self._booking_locks.get(ref)
        if lock is None:
            lock = self._booking_locks[ref] = asyncio.Lock()
        return lock

    async def set_booking(self, delete_token: str, ref: ScoutRef, link: BookingLink,
                          lead_ids: Sequence[str]) -> Booking:
        def write() -> Booking:
            with self._workspaces.reading(ref.workspace_id) as store:
                # a lead's page keeps its ref; a lead with none is offered a fresh one
                have = {row["lead_id"]: row["ref"] for row in store.booking_pages(ref.run_id)}
                refs = {lead_id: have.get(lead_id) or booking.mint_ref() for lead_id in dict.fromkeys(lead_ids)}
                tokens = {lead_id: booking.page_token(delete_token, page_ref) for lead_id, page_ref in refs.items()}
                # the tokens FIRST — derived, so writing a kept one again changes nothing — and a page whose row is not
                # written yet opens nothing and is shown nowhere: a set failing past here leaves nothing shown
                if self._runs.issue_booking_tokens(ref.run_id, ref.workspace_id, tokens) is None:
                    raise ValueError("the scout was removed meanwhile")
                # the rows LAST: from here each page is shown to its owner and opens
                rows = store.set_booking(ref.run_id, link.provider, link.url, [
                    (lead_id, page_ref, booking.token_hash(tokens[lead_id])) for lead_id, page_ref in refs.items()])
                kept = store.booking_link(ref.run_id)
            return _booking(kept, rows)
        async with self._scout_lock(ref):
            return await _in_workspace(write)

    async def revoke_booking(self, ref: ScoutRef) -> None:
        def revoke() -> None:
            with self._workspaces.reading(ref.workspace_id) as store:
                store.revoke_booking(ref.run_id)            # FIRST: a page opens only while its row names its token
            self._runs.revoke_booking_tokens(ref.run_id)    # then the tokens, which open nothing any more
        async with self._scout_lock(ref):
            await _in_workspace(revoke)

    def _opened(self, page_token: str,
                act: Callable[[Store, str, str, str], dict[str, Any] | None]) -> OpenedPage | None:
        """Resolve a page token (control plane) and act on its row (workspace): ``act(store, run_id, lead_id,
        token_hash)`` answers the row as it now is. ``None`` for every token that opens nothing."""
        found = self._runs.booking_lookup(page_token)
        if found is None:
            return None
        ws_id, run_id, lead_id, expires_at, scout_key = found
        with self._workspaces.reading(ws_id) as store:
            link = store.booking_link(run_id)
            row = act(store, run_id, lead_id, booking.token_hash(page_token))
        if link is None or row is None:
            return None
        return OpenedPage(scout=ScoutRef(ws_id, run_id), provider=str(link["provider"]), url=str(link["url"]),
                          expires_at=expires_at, page=_page(row), scout_key=scout_key)

    async def booking_page(self, page_token: str, *, opening: bool = False) -> OpenedPage | None:
        try:
            return await _in_workspace(lambda: self._opened(page_token, lambda store, run_id, lead_id, digest:
                                                             store.booking_page(run_id, lead_id, digest,
                                                                                opening=opening)))
        except ScoutGone:
            return None

    async def report_booking(self, page_token: str, invitee: str) -> BookingPage | None:
        try:
            opened = await _in_workspace(lambda: self._opened(page_token, lambda store, run_id, lead_id, digest:
                                                               store.report_booking(run_id, lead_id, digest, invitee)))
        except ScoutGone:
            return None
        return opened.page if opened else None

    async def booking_verdicts(self, ref: ScoutRef, verdicts: Mapping[str, bool]) -> None:
        def write() -> None:
            with self._workspaces.reading(ref.workspace_id) as store:
                store.booking_verdicts(ref.run_id, verdicts)
        await _in_workspace(write)


T = TypeVar("T")


async def _in_workspace(work: Callable[[], T]) -> T:
    """``work()`` in a worker thread: a ``ValueError`` — a workspace retired or removed, a scout removed meanwhile — is
    :class:`ScoutGone`, and a SQLite error :class:`ScoutBusy`."""
    try:
        return await asyncio.to_thread(work)
    except ValueError:
        raise ScoutGone() from None
    except sqlite3.Error:
        raise ScoutBusy() from None


def _page(row: Mapping[str, Any]) -> BookingPage:
    return BookingPage(lead_id=str(row["lead_id"]), ref=str(row["ref"]), status=str(row["status"]),
                       report_count=int(row["report_count"]), invitees=tuple(str(i) for i in row["invitees"]))


def _booking(link: Mapping[str, Any] | None, rows: Sequence[Mapping[str, Any]]) -> Booking:
    if link is None:
        return Booking(provider="", url="")
    return Booking(provider=str(link["provider"]), url=str(link["url"]), pages=tuple(_page(row) for row in rows))
