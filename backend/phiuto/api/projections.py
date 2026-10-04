"""A scout as a visitor reads it, projected once per version (B2 review streams-01 HIGH and access-1; B2f).

``publicview.public_view`` reads every string of a stored run through the name and contact nets — 60 to 170 ms of CPU
that holds the GIL — and every read and every export of a scout ran it again, charged to nothing but the reader's
address. A finished scout does not change, so its projection is kept: per scout and per VERSION of its stored row
(``publicplane.StoredRun``: the row's content, digested where it was read), with the JSON bytes of the run view
rendered once and, the first time an export asks, the result laid out for the CSV and HTML writers
(``exports.laid_out``). Readers asking at the same moment wait on one projection.

Only a FINISHED version is kept (B2f review m-6). A live scout's row changes between two polls, so each of its reads is
a version of its own: kept beside the finished ones, a few watched live scouts pushed every finished scout's projection
out within seconds, and a reader could churn the table on purpose with a scout of their own. A live projection is
shared while it is being made, then dropped. A scout that is deleted or swept is forgotten (:meth:`Projections.forget`):
never served again — its lookup answers 404 first — but not kept in memory past its retention either.

A projection is what the scout's read allowance pays for (``public_read.run``; B2f review m-7): ``of`` charges it only
when it has to project, so a finished link's repeat reads — and the reads that join one being made — spend nobody's
allowance, and one holder of a link cannot use it up for every other viewer.

No share link is kept: a projection is made with an empty ``id``, and each answer writes the link in front of the kept
bytes (:meth:`Projection.answer`) — no working link sits in this memory, as none is a key in the rate limiter's.

Every projection a public route makes runs on a pool of its own (:data:`WORKERS` threads, :meth:`Projections.run`):
on the event loop's default executor a burst of them queued ahead of every lookup and store read the routes make, and
each thread they held was one more contender for the GIL the health probe needs. At most :data:`ENTRIES` finished
versions are kept, the least recently read out first; one :class:`Projections` per app, closed with it
(``server._lifespan``)."""

from __future__ import annotations

import asyncio
import threading
from collections import OrderedDict
from collections.abc import Hashable
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from typing import Any, Callable, TypeVar

from .. import publicview
from ..models import RunResult
from ..publicplane import StoredRun
from ..store import TERMINAL
from .exports import laid_out
from .responses import json_text

WORKERS = 2
ENTRIES = 32
THREAD_PREFIX = "phiuto-projection"

T = TypeVar("T")


class Projection:
    """One version of a scout as a visitor reads it: the projection (its ``id`` empty), the run view's bytes without
    the link, and the result laid out for CSV and HTML once an export has asked for it."""

    def __init__(self, view: dict[str, Any]) -> None:
        self.view = view
        self.body = json_text({key: value for key, value in view.items() if key != "id"}).encode("utf-8")
        self._result: RunResult | None = None
        self._laying_out = threading.Lock()         # two exports at once, on two threads of the pool

    def answer(self, token: str) -> bytes:
        """The run view for ``token``: byte for byte what ``JSONResponse(publicview.public_view(run, token=token))``
        renders, the link first (``public_view`` puts it there) and the kept bytes after it."""
        rest = self.body[1:]                        # the kept object without its "{"
        return b'{"id":' + json_text(token).encode("utf-8") + (b"," + rest if rest != b"}" else rest)

    def result(self) -> RunResult:
        """The result as the CSV and HTML writers take it, validated the first time (a 409 ``stored_shape`` from
        ``exports.laid_out`` when it cannot be, asked again next time)."""
        with self._laying_out:
            if self._result is None:
                self._result = laid_out(self.view)
            return self._result


class Projections:
    """The kept projections, the ones being made, and the pool every public projection runs on. On the event loop
    only (the tables are not locked)."""

    def __init__(self, *, workers: int = WORKERS, entries: int = ENTRIES) -> None:
        self._pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix=THREAD_PREFIX)
        self._making: dict[Hashable, asyncio.Future[Projection]] = {}
        self._kept: OrderedDict[Hashable, Projection] = OrderedDict()
        self._room = max(1, entries)

    async def run(self, work: Callable[..., T], *args: Any) -> T:
        """``work(*args)`` on this pool: the projection of a run, of a page of the provenance record, an export's
        rendering — anything that reads a scout's strings through the nets."""
        return await asyncio.get_running_loop().run_in_executor(self._pool, work, *args)

    async def of(self, scout: Hashable, stored: StoredRun, *, charge: Callable[[], object] | None = None) -> Projection:
        """The projection of this version of the scout — ``scout`` being what the plane resolved the link to (an
        opaque, hashable ``publicplane.ScoutRef``) — made once, however many readers ask for it at the same moment.
        ``charge`` is called only when it has to be made, BEFORE it is started: whatever it raises (the 429 of a spent
        allowance) is raised here, and nothing is projected."""
        key = (scout, stored.version)
        kept = self._kept.get(key)
        if kept is not None:
            self._kept.move_to_end(key)
            return kept
        making = self._making.get(key)
        if making is None:
            if charge is not None:
                charge()
            making = asyncio.ensure_future(self.run(_project, stored.row))
            self._making[key] = making
            making.add_done_callback(partial(self._made, key, stored.row.get("status") in TERMINAL))
        # shielded: a reader who goes away mid-projection does not cancel it for the others waiting on it
        return await asyncio.shield(making)

    def _made(self, key: Hashable, finished: bool, done: asyncio.Future[Projection]) -> None:
        """A projection has settled: kept if it is of a finished version and succeeded — the next reader of a failed
        one tries again — and its exception read here either way, so asyncio never prints its message (it can quote
        a page) as an exception nobody retrieved. One forgotten while it was being made is not kept."""
        failed = done.cancelled() or done.exception() is not None
        if self._making.get(key) is not done:
            return
        del self._making[key]
        if finished and not failed:
            self._kept[key] = done.result()
            while len(self._kept) > self._room:
                self._kept.popitem(last=False)

    def forget(self, scout: Hashable) -> None:
        """Everything kept or being made of a scout that is gone: deleted by its owner (``api/public.py``) or swept
        past its retention (``server._sweep``)."""
        for table in (self._kept, self._making):
            for key in [key for key in table if key[0] == scout]:
                del table[key]

    def close(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)


def _project(run: dict[str, Any]) -> Projection:
    return Projection(publicview.public_view(run, token=""))
