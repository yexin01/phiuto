"""Name resolution that a stranger's DNS server cannot turn against the rest of the process.

``loop.getaddrinfo`` runs on the event loop's default executor, which every other blocking call in the server
shares: SSE ticks, SQLite reads, document parsing, exports. A name whose authoritative server never answers
holds one of its threads for the system resolver's whole timeout (seconds), and ``wait_for`` gives the
*coroutine* back after its own timeout, not the thread. A hostile page that references a few dozen such names
therefore stalls every visitor's run (measured 2026-09-29: 40 stalled lookups, and an unrelated lookup then
waited 7 s). Names a page chooses reach three places — the gateway's pre-check, the browser's route guard and
the egress proxy — and all three resolve through a :class:`Resolver`:

* a pool of threads of its own, so what a hostile name can hold is not what the server needs;
* a small number of lookups per run (a *slot* is given back when the thread returns, not when the caller gives
  up), so one run cannot fill the pool for the others;
* one lookup per name per run, concurrent callers sharing it, so the address the pre-check judged is the very
  answer the proxy connects to — the decision and the connection are one lookup, whatever the name's TTL says.
  Only answers are kept: a failure is asked again.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import socket
import threading
import time
from collections.abc import Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .context import Ctx


POOL_THREADS = 16               # every run's lookups together; a run may hold SLOTS of them
SLOTS = 4                       # lookups ONE run may have in flight
TIMEOUT_S = 8.0                 # what a caller waits; the thread may outlive it, and keeps its slot until it ends
CACHE_MAX = 512                 # names remembered per run: a page can name as many as it likes

_pool: ThreadPoolExecutor | None = None
_pool_lock = threading.Lock()

Lookup = Callable[[str, int | None], Awaitable[list[Any]]]      # getaddrinfo-shaped answers, as ``loop.getaddrinfo``


def _shared_pool() -> ThreadPoolExecutor:
    global _pool
    with _pool_lock:
        if _pool is None:
            _pool = ThreadPoolExecutor(max_workers=POOL_THREADS, thread_name_prefix="phiuto-dns")
        return _pool


async def _pool_lookup(host: str, port: int | None) -> list[Any]:
    return await asyncio.get_running_loop().run_in_executor(
        _shared_pool(), lambda: socket.getaddrinfo(host, port, type=socket.SOCK_STREAM))


class Resolver:
    """One run's name resolution. ``addresses`` returns literals; every failure — no such name, a label ``idna``
    refuses, a timeout, no free slot in time — is an ``OSError`` (the last two a ``TimeoutError``, which is one), so
    callers keep the one ``except`` they had."""

    def __init__(self, *, slots: int = SLOTS, timeout_s: float = TIMEOUT_S, cache_max: int = CACHE_MAX,
                 lookup: Lookup | None = None) -> None:
        self._slots = asyncio.Semaphore(slots)
        self._timeout_s = timeout_s
        self._cache_max = cache_max
        self._lookup: Lookup = lookup or _pool_lookup       # a test replaces it: the answers of a name's DNS
        self._answers: dict[str, list[str]] = {}
        self._flying: dict[str, asyncio.Future[list[str]]] = {}
        self._tasks: set[asyncio.Task[None]] = set()

    async def addresses(self, host: str, port: int | None = None) -> list[str]:
        """The addresses of ``host`` as literals (an IPv6 scope id dropped: a scoped address is link-local, which
        every policy here refuses anyway). ``port`` only shapes the question; the answer is kept per name."""
        key = host.strip().lower().rstrip(".")
        if key in self._answers:
            return list(self._answers[key])
        loop = asyncio.get_running_loop()
        flight = self._flying.get(key)
        if flight is None:
            flight = self._flying[key] = loop.create_future()
            flight.add_done_callback(_retrieved)
            task = loop.create_task(self._resolve(key, port, flight))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)
        try:
            return list(await asyncio.wait_for(asyncio.shield(flight), self._timeout_s))
        except asyncio.TimeoutError as exc:
            raise TimeoutError(f"resolving {key[:120]} timed out") from exc

    async def _resolve(self, key: str, port: int | None, flight: asyncio.Future[list[str]]) -> None:
        """Runs to the end whether or not anybody still waits: the slot is the thread's, so it is given back when
        the thread returns and not when a caller loses patience."""
        try:
            try:
                await asyncio.wait_for(self._slots.acquire(), self._timeout_s)
            except asyncio.TimeoutError as exc:
                raise TimeoutError("resolver busy") from exc
            try:
                infos = await self._lookup(key, port)
            finally:
                self._slots.release()
            answers: list[str] = []
            for info in infos:
                literal = str(info[4][0]).split("%")[0]
                if literal not in answers:
                    answers.append(literal)
            if not answers:
                raise OSError(f"no address for {key[:120]}")
            if len(self._answers) >= self._cache_max:
                self._answers.pop(next(iter(self._answers)))
            self._answers[key] = answers
            flight.set_result(answers)
        except asyncio.CancelledError:
            flight.cancel()
            raise
        except UnicodeError:                        # a label longer than 63 characters, an empty one: not a name
            flight.set_exception(OSError(f"not a resolvable name: {key[:120]}"))
        except Exception as exc:                    # the waiters must hear of it, whatever it is
            flight.set_exception(exc if isinstance(exc, OSError) else OSError(type(exc).__name__))
        finally:
            self._flying.pop(key, None)


def _retrieved(flight: asyncio.Future[Any]) -> None:
    """Mark a failure as seen: with every waiter gone (timed out) nobody would, and asyncio would log it."""
    if not flight.cancelled():
        flight.exception()


@dataclass(frozen=True)
class EntityResolutionResult:
    relationship: str  # "direct_operating_entity" | "subsidiary_of_register" | "brand_name_of_register" | "unrelated_entity"
    confidence: float
    is_commercially_active: bool
    canonical_name: str
    canonical_orgnr: str


async def resolve_corporate_entity(
    ctx: Any,
    domain: str,
    page_text: str,
    register_name: str,
    register_orgnr: str,
) -> EntityResolutionResult:
    """Disambiguate holding companies, operating subsidiaries, and brand names in <100ms."""
    if not (getattr(ctx, "jev", None) and getattr(getattr(ctx, "s", None), "use_jev", False)):
        return EntityResolutionResult(
            relationship="direct_operating_entity",
            confidence=1.0,
            is_commercially_active=True,
            canonical_name=register_name,
            canonical_orgnr=register_orgnr,
        )

    if not page_text or len(page_text.strip()) < 50:
        return EntityResolutionResult(
            relationship="direct_operating_entity",
            confidence=0.5,
            is_commercially_active=False,
            canonical_name=register_name,
            canonical_orgnr=register_orgnr,
        )

    t0 = time.monotonic()

    state = (
        f"Domain: {domain}\n"
        f"Official Register Record: Name='{register_name}', Orgnr='{register_orgnr}'\n"
        f"Website Excerpt:\n{page_text[:4000]}"
    )
    options = [
        "direct_operating_entity",
        "subsidiary_of_register",
        "brand_name_of_register",
        "unrelated_entity",
    ]
    instruction = (
        f"Classify the exact legal/corporate relationship between the entity operating this website ({domain}) "
        f"and the official Swedish register entity '{register_name}' ({register_orgnr})."
    )

    try:
        choice, conf = await ctx.jev.evaluate_choice(
            state,
            options,
            instruction=instruction,
            meter=ctx.llm.meter if getattr(ctx, "llm", None) else None,
        )
        elapsed_ms = (time.monotonic() - t0) * 1000
        if hasattr(ctx, "emit_jev"):
            ctx.emit_jev(
                "resolve.entity_disambiguation",
                domain,
                elapsed_ms,
                choice,
                confidence=conf,
            )
        is_active = choice in ("direct_operating_entity", "subsidiary_of_register", "brand_name_of_register")
        return EntityResolutionResult(
            relationship=choice,
            confidence=conf,
            is_commercially_active=is_active,
            canonical_name=register_name,
            canonical_orgnr=register_orgnr,
        )
    except Exception:
        return EntityResolutionResult(
            relationship="direct_operating_entity",
            confidence=0.5,
            is_commercially_active=True,
            canonical_name=register_name,
            canonical_orgnr=register_orgnr,
        )

