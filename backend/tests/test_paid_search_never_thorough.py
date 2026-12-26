"""Two leaks in the operator's switches, each closed by one line (review 2026-10-11).

* ``PHIUTO_PAID_SEARCH=never`` is the operator's word that nothing on the model key buys a search. Thorough search is
  the metered search run longer, and it checked only ``options.thorough`` — an option the CLIENT sets.
* A fixture run (``PHIUTO_OFFLINE``) must reach no third party. With ``TYPESAFE_API_KEY`` in the environment it still
  built a Jev client and sent page excerpts to TypeSafe.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from phiuto import engine as engine_module
from phiuto.config import Settings
from phiuto.engine import Engine
from phiuto.models import RunOptions
from phiuto.offline import OfflineLLM
from phiuto.store import Store


def _spy_deep_seed(monkeypatch) -> list[int]:
    calls: list[int] = []

    async def fake(ctx, goal, model, known, rejected):
        calls.append(1)
        return []

    monkeypatch.setattr(engine_module, "deep_seed", fake)
    return calls


def test_thorough_search_does_not_buy_a_search_when_paid_search_is_never(settings, run_engine, monkeypatch):
    calls = _spy_deep_seed(monkeypatch)
    settings.paid_search = "never"
    run, _result = run_engine(thorough=True)
    assert calls == []
    messages = [e["message"] for e in run["events"]]
    assert any("Thorough search was skipped" in m and "PHIUTO_PAID_SEARCH=never" in m for m in messages)


def test_thorough_search_still_runs_under_the_default_rule(settings, run_engine, monkeypatch):
    calls = _spy_deep_seed(monkeypatch)
    assert settings.paid_search == "fallback"
    run, _result = run_engine(thorough=True)
    assert calls == [1]
    assert not any("Thorough search was skipped" in e["message"] for e in run["events"])


@pytest.mark.parametrize(("ceiling", "runs"), [(0.5, False), (4.0, True)])
def test_the_thorough_search_starts_only_where_its_worst_case_fits_the_ceiling(settings, run_engine, monkeypatch,
                                                                              ceiling: float, runs: bool):
    """The meter admits a call of any size while anything is left: one job was booked at four times a small ceiling."""
    calls = _spy_deep_seed(monkeypatch)
    monkeypatch.setattr(OfflineLLM, "deep_search_worst_eur", lambda self, system, user, max_tool_calls: 2.731,
                        raising=False)
    run, result = run_engine(thorough=True, budget_eur=ceiling)
    assert calls == ([1] if runs else [])
    said = [e["message"] for e in run["events"] if e["message"].startswith("The thorough search you asked for")]
    narrative = run["plan"]["preview"]["narrative"]
    if runs:
        assert said == [] and "is not priced in that figure" in narrative
        return
    assert len(said) == 1 and "up to ≈€2.74, more than the €0." in said[0], said
    assert narrative.count("The thorough search you asked for does not run") == 1 and "€2.74" in narrative
    assert "not priced in that figure" not in narrative and result.gap_report is not None


def test_an_offline_run_builds_no_jev_client_even_when_a_key_is_set(tmp_path: Path):
    settings = Settings(offline=True, data_dir=tmp_path, per_domain_interval_s=0.0,
                        typesafe_api_key="k" * 32, use_jev=True)
    store = Store(settings.db_path)

    async def go():
        engine = Engine(settings, store)
        run_id = engine.start("nordlys.example", RunOptions())
        await engine.handles[run_id].task
        return engine.handles[run_id].ctx

    ctx = asyncio.run(go())
    assert ctx.jev is None
