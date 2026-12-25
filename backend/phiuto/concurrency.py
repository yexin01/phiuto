"""Small helpers for running a run's work side by side (``docs/PIPELINE-STEP-3-4`` D6).

``Background`` starts an awaitable now and hands its result over later. It exists because ``asyncio.TaskGroup`` and
``gather`` wrap or reorder failures, and the engine's per-company handler tells ``BudgetExceeded``, ``OutOfTime`` and a
refused key apart by the exception's TYPE: whatever the background work raised must come out of ``result()`` as itself.
If nobody ever asks for the result (the company was rejected or cut off first) ``cancel()`` stops the work and waits for
it to end, so no task outlives the company and no failure goes unretrieved.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable
from typing import Any, Generic, TypeVar

T = TypeVar("T")


def _retrieved(task: "asyncio.Future[Any]") -> None:
    """Mark a finished task's exception as seen, so an abandoned failure is not reported as never retrieved."""
    if not task.cancelled():
        task.exception()


class Background(Generic[T]):
    def __init__(self, work: Awaitable[T]) -> None:
        self._task: asyncio.Future[T] = asyncio.ensure_future(work)
        self._task.add_done_callback(_retrieved)

    async def result(self) -> T:
        """The work's result, or the exception it raised — the same object, not a wrapper."""
        return await self._task

    async def cancel(self) -> None:
        """Stop the work if it is still running and wait until it has ended. Safe to call twice, and after ``result``."""
        if not self._task.done():
            self._task.cancel()
        # ``wait`` neither raises the task's own failure nor swallows OUR cancellation, which a bare ``await`` plus
        # ``suppress(CancelledError)`` would
        await asyncio.wait({self._task})


async def together(*work: Awaitable[T]) -> list[T]:
    """``asyncio.gather`` that leaves nothing running: when one of them fails the others are cancelled and awaited
    before the failure is passed on, as itself and not wrapped. A plain ``gather`` leaves them running, spending on a
    run that has already ended."""
    tasks = [asyncio.ensure_future(item) for item in work]
    try:
        return await asyncio.gather(*tasks)
    finally:
        running = [task for task in tasks if not task.done()]
        for task in running:
            task.cancel()
        if running:
            await asyncio.wait(running)
