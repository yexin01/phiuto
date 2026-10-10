"""A key the content check refuses ends a public scout through the same route as a refused key (decision D2): the other
companies' tasks are told to stop, the partial result is kept, and nothing is left running after the run's task has ended."""

from __future__ import annotations

import asyncio
from pathlib import Path

from phiuto import extras
from phiuto.config import Settings
from phiuto.engine import Engine
from phiuto.llm import LLMFatal
from phiuto.models import RunOptions
from phiuto.store import Store


class _RefusedModeration:
    """What ``ModerationRun`` does for a key without the Moderations permission, in a fail-closed (public) run."""

    def __init__(self) -> None:
        self.checks = 0

    async def check_run(self, part, paths=None):
        self.checks += 1
        raise LLMFatal("OpenAI refused the content check (HTTP 401/403): the API key cannot use the moderation endpoint.")

    async def screen_run(self, run, paths=None):
        return run

    def withhold_run(self, run, paths=None):
        return run

    def meta(self):
        return {}


def test_a_refused_moderation_key_fails_the_run_cleanly_and_leaves_no_task_running(tmp_path: Path, monkeypatch):
    stub = _RefusedModeration()
    monkeypatch.setattr(extras, "moderation_run", lambda ctx, flags=None: stub)
    settings = Settings(offline=True, data_dir=tmp_path, per_domain_interval_s=0.0, visitor=True, people=False, linkedin_lookup=False)
    store = Store(settings.db_path)
    seen: dict = {}

    async def go() -> str:
        engine = Engine(settings, store)
        run_id = engine.start("nordlys.example", RunOptions(n_leads=4))
        await engine.handles[run_id].task
        await asyncio.sleep(0)
        seen["pending"] = [t for t in asyncio.all_tasks() if t is not asyncio.current_task() and not t.done()]
        return run_id

    run_id = asyncio.run(go())
    run = store.get_run(run_id)
    assert run is not None and run["status"] == "failed", run and run["status"]
    assert stub.checks >= 1
    assert seen["pending"] == []                                                # no sibling company task is still fetching
    assert run["result"] is not None and any(r.get("stage") == "fatal" for r in run["result"]["rejected"])      # the partial result is kept
