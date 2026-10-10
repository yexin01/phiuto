"""A public scout is fail CLOSED (security plan D11: what nobody checked is not shown). A failed CHECK is already answered
inside ``ModerationRun`` (the unchecked line is withheld); what was left open was a defect in the screening ITSELF — an
exception out of ``withhold_run`` / ``screen_run`` — where both engine wrappers kept the raw lines "as before". They now
go out blank for a fail-closed run, and stay as they were for the fail-open ones (a hosted client's own run)."""

from __future__ import annotations

import asyncio
import copy
from types import SimpleNamespace

import pytest

from phiuto.engine import Engine
from phiuto.models import ModelField, ProductModel
from phiuto.moderation import ModerationRun
from phiuto.store import Store

RUN = {"result": {"leads": [{"company": {"name": "Acme Stål AB"}, "why": ["Hiring a CFO after the Q3 funding round"],
                             "signals": [{"summary": "Text the content check never cleared"}]}]}}


def _boom(*args, **kwargs):
    raise TypeError("a defect in the screening")


def _ctx(moderation, **more):
    return SimpleNamespace(run_id="r1", moderation=moderation, **more)


def test_a_fail_closed_runs_broken_screening_goes_out_blank(monkeypatch):
    moderation = ModerationRun(None, fail_closed=True)
    monkeypatch.setattr(moderation, "withhold_run", _boom)
    before = copy.deepcopy(RUN)
    out = Engine._withheld(_ctx(moderation), RUN)
    lead = out["result"]["leads"][0]
    assert lead["why"] == [""] and lead["signals"][0]["summary"] == "", "every checked line blank"
    assert lead["company"]["name"] == "Acme Stål AB", "a field the policy does not check is left alone"
    assert RUN == before, "a copy, never the caller's dict"


def test_a_fail_open_runs_broken_screening_keeps_its_lines(monkeypatch):
    moderation = ModerationRun(None, fail_closed=False)
    monkeypatch.setattr(moderation, "withhold_run", _boom)
    assert Engine._withheld(_ctx(moderation), RUN) == RUN


def test_a_stand_in_without_the_flag_is_read_as_fail_open(monkeypatch):
    stand_in = SimpleNamespace(withhold_run=_boom)
    assert Engine._withheld(_ctx(stand_in), RUN) == RUN


def test_blank_all_blanks_what_the_policy_names_and_only_that():
    out = ModerationRun(None, fail_closed=True).blank_all(RUN)
    assert out["result"]["leads"][0]["why"] == [""] and out["result"]["leads"][0]["company"]["name"] == "Acme Stål AB"


@pytest.mark.parametrize("closed, kept", [(True, False), (False, True)])
def test_the_stored_model_is_blank_when_a_fail_closed_screening_breaks(tmp_path, monkeypatch, closed, kept):
    store = Store(tmp_path / "phiuto.sqlite3")
    store.create_run("r1", "nordlys.example", {})
    moderation = ModerationRun(None, fail_closed=closed)
    monkeypatch.setattr(moderation, "screen_run", _boom)
    model = ProductModel(seller_name="Nordlys", seller_domain="nordlys.example",
                         offer=ModelField(value="ESG reporting software", status="stated"),
                         category=ModelField(value="Sustainability software"))
    asyncio.run(Engine._store_shown(_ctx(moderation, store=store), model_json=model))
    stored = store.get_run("r1")["model"]
    assert (stored["offer"]["value"] == "ESG reporting software") is kept
    assert (stored["seller_name"] == "Nordlys") is kept
