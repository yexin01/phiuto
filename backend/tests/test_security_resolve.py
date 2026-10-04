"""Name resolution a hostile DNS server cannot use against the rest of the process (phiuto.resolve).

The measured problem (2026-09-29, spikes by three independent reviewers): a name whose authoritative server never
answers holds a default-executor thread for the resolver's whole timeout, ``wait_for`` gives back the coroutine and
not the thread, and forty such names made an unrelated ``asyncio.to_thread`` call wait seconds — for every visitor's
run, since they share the process. ``socket.getaddrinfo`` is replaced by a stub that stalls for ``*.slow.test`` and
answers everything else at once, so no test here touches a network.
"""

import asyncio
import socket
import threading
import time

import pytest

from phiuto import resolve
from phiuto.resolve import Resolver

STALL_S = 1.5


@pytest.fixture
def dns(monkeypatch):
    """A stub for the system resolver: records concurrency and calls, stalls for *.slow.test, fails for *.gone.test."""
    state = {"calls": [], "now": 0, "peak": 0}
    lock = threading.Lock()
    real = socket.getaddrinfo

    def stub(host, port, *args, **kwargs):
        if not isinstance(host, str) or not host.endswith((".slow.test", ".gone.test", ".fast.test")):
            return real(host, port, *args, **kwargs)
        with lock:
            state["calls"].append(host)
            state["now"] += 1
            state["peak"] = max(state["peak"], state["now"])
        try:
            if host.endswith(".slow.test"):
                time.sleep(STALL_S)
            if host.endswith(".gone.test"):
                raise socket.gaierror(socket.EAI_NONAME, "no such name")
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port or 0))]
        finally:
            with lock:
                state["now"] -= 1
    monkeypatch.setattr(socket, "getaddrinfo", stub)
    return state


def test_forty_stalled_names_do_not_stall_the_rest_of_the_process(dns):
    async def go() -> float:
        resolver = Resolver(timeout_s=0.3)
        started = asyncio.get_running_loop().time()
        attempts = [asyncio.create_task(resolver.addresses(f"h{i}.slow.test")) for i in range(40)]
        await asyncio.sleep(0.15)                                  # every stalled lookup is in flight or queued
        # what the rest of the server does on the default executor, and a lookup of its own
        await asyncio.to_thread(lambda: None)
        await asyncio.get_running_loop().getaddrinfo("localhost", None)
        elapsed = asyncio.get_running_loop().time() - started
        results = await asyncio.gather(*attempts, return_exceptions=True)
        assert all(isinstance(r, OSError) for r in results)        # each caller got its answer at its own timeout
        return elapsed
    assert asyncio.run(go()) < STALL_S / 2                         # they were not queued behind a stalled name


def test_one_run_holds_at_most_its_slots_of_the_pool(dns):
    async def go() -> None:
        resolver = Resolver(slots=3, timeout_s=STALL_S * 10)
        await asyncio.gather(*(resolver.addresses(f"h{i}.slow.test") for i in range(9)))
    started = time.perf_counter()
    asyncio.run(go())
    assert dns["peak"] == 3 and len(dns["calls"]) == 9
    assert time.perf_counter() - started >= STALL_S * 3 * 0.9      # nine names, three at a time


def test_a_slot_is_the_threads_not_the_callers(dns):
    """The caller gave up at 0.2 s; the thread is still inside libc. Its slot stays taken until it returns, so a
    run that keeps naming stalled hosts cannot just keep spawning threads."""
    async def go() -> tuple[type[BaseException], type[BaseException], list[str]]:
        resolver = Resolver(slots=1, timeout_s=0.2)
        first = second = None
        try:
            await resolver.addresses("a.slow.test")
        except OSError as exc:
            first = type(exc)
        try:
            await resolver.addresses("b.fast.test")                # waits for the only slot, and the wait is bounded
        except OSError as exc:
            second = type(exc)
        await asyncio.sleep(STALL_S)                               # the stalled thread returns; the slot is free again
        return first, second, await resolver.addresses("c.fast.test")
    first, second, later = asyncio.run(go())
    assert first is TimeoutError and second is TimeoutError and later == ["93.184.216.34"]
    assert dns["calls"].count("b.fast.test") == 0 or dns["calls"].index("b.fast.test") > dns["calls"].index("a.slow.test")


def test_a_name_is_asked_once_per_run_and_concurrent_askers_share_the_answer(dns):
    async def go() -> list[list[str]]:
        resolver = Resolver()
        first = await asyncio.gather(*(resolver.addresses("x.fast.test") for _ in range(5)))
        return [*first, await resolver.addresses("X.fast.test."), await resolver.addresses("x.fast.test", 443)]
    answers = asyncio.run(go())
    assert dns["calls"] == ["x.fast.test"] and all(a == ["93.184.216.34"] for a in answers)


def test_a_failure_is_asked_again_and_only_answers_are_kept(dns):
    async def go() -> None:
        resolver = Resolver()
        for _ in range(2):
            with pytest.raises(OSError):
                await resolver.addresses("y.gone.test")
    asyncio.run(go())
    assert dns["calls"] == ["y.gone.test", "y.gone.test"]


@pytest.mark.parametrize("name", ["a" * 64 + ".example", "a..example", "", "å" * 70 + ".se"])
def test_a_name_that_is_not_a_name_is_an_oserror_like_any_other_failure(dns, name):
    async def go() -> None:
        with pytest.raises(OSError):
            await Resolver().addresses(name)
    asyncio.run(go())


def test_the_answers_kept_are_bounded_and_a_scope_id_is_dropped(dns, monkeypatch):
    async def go() -> None:
        resolver = Resolver(cache_max=3)
        for i in range(10):
            await resolver.addresses(f"n{i}.fast.test")
        assert len(resolver._answers) == 3
        scoped = Resolver(lookup=_answering([(socket.AF_INET6, 1, 6, "", ("fe80::1%en0", 0, 0, 2))]))
        assert await scoped.addresses("scoped.test") == ["fe80::1"]
    asyncio.run(go())


def _answering(infos):
    async def lookup(host, port):
        return infos
    return lookup


def test_the_pool_is_its_own_and_bounded(dns):
    pool = resolve._shared_pool()
    assert pool._max_workers == resolve.POOL_THREADS
    assert pool._thread_name_prefix == "phiuto-dns"
