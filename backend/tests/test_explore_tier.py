"""``PHIUTO_EXPLORE_TIER`` — the exploration loop's tier is a setting, and the default moves nothing.

``people.explore`` is the dearest per-company seam (a strong-tier tool loop). The plan defers cheap-model routing until
labelled leads exist, so the default stays "strong" and a call that never set the option names no tier at all — the
request is byte-identical to what it always was. An operator measuring the saving sets ``fast``.
"""

from __future__ import annotations

import pytest

import phiuto.config as config
from phiuto.offline import OfflineLLM


def _spy_explore(monkeypatch) -> list[dict]:
    seen: list[dict] = []
    real = OfflineLLM.agent

    async def spy(self, seam, system, user, schema, **kwargs):
        if seam == "people.explore":
            seen.append(dict(kwargs))
        return await real(self, seam, system, user, schema, **kwargs)

    monkeypatch.setattr(OfflineLLM, "agent", spy)
    return seen


def test_the_default_names_no_tier(settings, run_engine, monkeypatch):
    seen = _spy_explore(monkeypatch)
    run_engine()
    assert seen, "the offline corpus has a company whose pages name nobody, so the exploration runs"
    assert all("tier" not in kwargs for kwargs in seen)


def test_fast_is_passed_when_the_operator_sets_it(settings, run_engine, monkeypatch):
    settings.explore_tier = "fast"
    seen = _spy_explore(monkeypatch)
    run_engine()
    assert seen and all(kwargs.get("tier") == "fast" for kwargs in seen)


@pytest.mark.parametrize("raw,expected", [("fast", "fast"), (" FAST ", "fast"), ("strong", "strong"), ("", "strong"),
                                          ("cheap", "strong"), ("gpt-5", "strong")])
def test_the_environment_value_is_one_of_two_or_the_default(monkeypatch, tmp_path, raw, expected):
    monkeypatch.setattr(config, "load_env", lambda: {"PHIUTO_EXPLORE_TIER": raw, "PHIUTO_DATA_DIR": str(tmp_path)})
    assert config.get_settings().explore_tier == expected
