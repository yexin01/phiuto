"""The background work beside a company's people search (docs/PIPELINE-STEP-3-4-DISCOVER-SPINE.md D6)."""
import asyncio

import pytest

from phiuto.concurrency import Background
from phiuto.llm import BudgetExceeded, LLMUnavailable, OutOfTime


async def _sleepy(value, gate: asyncio.Event | None = None):
    if gate is not None:
        await gate.wait()
    return value


def test_the_result_arrives_whenever_it_is_asked_for():
    async def main():
        gate = asyncio.Event()
        work = Background(_sleepy("done", gate))
        gate.set()
        assert await work.result() == "done" and await work.result() == "done"
        await work.cancel()                                  # after the result: harmless
    asyncio.run(main())


@pytest.mark.parametrize("error", [BudgetExceeded("x"), OutOfTime("x"), LLMUnavailable("x"), ValueError("v")])
def test_a_failure_comes_out_as_itself_and_never_as_a_group(error):
    async def boom():
        raise error

    async def main():
        work = Background(boom())
        with pytest.raises(type(error)) as caught:
            await work.result()
        assert caught.value is error
    asyncio.run(main())


def test_work_nobody_asks_for_is_cancelled_and_waited_for():
    async def main():
        started, ended = asyncio.Event(), []

        async def work():
            started.set()
            try:
                await asyncio.sleep(60)
            finally:
                ended.append("cleaned up")

        background = Background(work())
        await started.wait()
        await background.cancel()
        assert ended == ["cleaned up"]
        await background.cancel()                            # twice is fine
    asyncio.run(main())


def test_an_abandoned_failure_is_not_reported_as_never_retrieved(caplog):
    async def main():
        async def boom():
            raise RuntimeError("late")
        background = Background(boom())
        await asyncio.sleep(0.01)
        await background.cancel()
        import gc
        gc.collect()
    asyncio.run(main())
    assert "never retrieved" not in caplog.text


def test_our_own_cancellation_is_not_swallowed_while_we_wait_for_the_work():
    async def main():
        release = asyncio.Event()

        async def stubborn():
            while True:
                try:
                    await release.wait()
                    return
                except asyncio.CancelledError:
                    await release.wait()                      # refuses to stop until released
                    return

        background = Background(stubborn())
        await asyncio.sleep(0)
        waiting = asyncio.create_task(background.cancel())
        await asyncio.sleep(0.01)
        waiting.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiting
        release.set()
    asyncio.run(main())
