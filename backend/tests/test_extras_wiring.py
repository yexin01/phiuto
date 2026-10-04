"""X1b: the per-company extras are CALLED (INTEGRATION-extras §2.1, §2.2 per company, §14 step 2 and its suggested tests).

``signals.find_signals`` asks the facade once per fit company, records its provenance rows outside person scope, and hands
the facts and the group result on; ``engine._process_company`` stores them on the lead. The company here is phiuto-12's
synthetic one (``tests/fixtures/extras/extras``): a Greenhouse embed, an RSS feed with an appointment that names a person,
a partnership item and a how-to, hreflang alternates and a JSON-LD founder ``Person`` with an e-mail. Offline: a
``MockTransport`` answers the extras' one client and a dict of pages answers the gateway; no key, no network.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from phiuto import engine as engine_module
from phiuto import extras, publicview, sitefacts
from phiuto.api.exports import run_export
from phiuto.config import Settings, get_settings
from phiuto.context import Ctx
from phiuto.engine import Engine, _FindState
from phiuto.extras import ExtrasFlags
from phiuto.llm import BudgetExceeded, SearchHit
from phiuto.models import Lead, RunOptions, RunResult
from phiuto.schemas import QuoteCheckOut, ResearchOut
from phiuto.signals import find_signals
from phiuto.store import SOURCE_LANES, Store
from tests.test_extras import PERSON, SITE, quiet_upstreams, world  # noqa: F401 — the autouse fixture resets the pacing
from tests.test_extras_seam import _ALL_OFF
from tests.test_publicview import TOKEN

NAME, EMAIL = "Exempel", "person@example.com"


class _LLM:
    """The two seams ``find_signals`` uses besides the extras: the research finds nothing, a quote is not supported."""

    def __init__(self) -> None:
        self.meter = SimpleNamespace(note_free=lambda *a, **k: None, refused=lambda *a, **k: None)

    async def structured(self, *_a: Any, **_k: Any) -> QuoteCheckOut:
        return QuoteCheckOut(supported=False, quote="", date="")

    async def search(self, *_a: Any, **_k: Any) -> tuple[ResearchOut, list[SearchHit]]:
        return ResearchOut(signals=[], person_mentions=[]), []


def _scout(tmp_path: Path, flags: ExtrasFlags | None = None, *, visitor: bool = True):
    """``find_signals`` for the synthetic company in a real context over a real store (so the record's lane check is
    the store's own), the extras' one client answered by the fixture transport."""
    flags = ExtrasFlags() if flags is None else flags
    w = world(flags)
    settings = Settings(offline=True, data_dir=tmp_path, per_domain_interval_s=0.0, visitor=visitor,
                        people=not visitor, linkedin_lookup=False, extras_flags=flags)
    store = Store(settings.db_path)
    store.create_run("r1", SITE, {})
    ctx = Ctx(run_id="r1", s=settings, gw=w.gw, llm=_LLM(), store=store)  # type: ignore[arg-type]
    ctx.extras_run = w.run
    ctx.clear_domain(w.assessed.company.domain)
    result = asyncio.run(find_signals(ctx, w.goal, w.model, w.assessed, None))
    return result, ctx, w, store


# ── item 1: the one call in find_signals ──────────────────────────────────────


def test_a_fit_company_gets_its_hiring_site_and_newsroom_facts_and_the_group_result(tmp_path):
    result, _ctx, w, _store = _scout(tmp_path)
    assert {"ats", "sitefacts", "newsroom"} <= set(result.extra_facts)
    assert result.extra_facts["ats"]["vendor"] == "greenhouse"
    assert {m["code"] for m in result.extra_facts["sitefacts"]["markets"]} == {"SE", "NO", "DK"}
    assert result.group_result is not None and "group" in result.extra_facts
    assert w.seen                               # the extras' client was asked


def test_the_extras_signals_join_the_research_sorted_and_the_ats_board_supersedes_the_careers_line(tmp_path):
    result, *_ = _scout(tmp_path)
    kinds = [s.type for s in result.signals]
    assert kinds.count("hiring_relevant_role") == 1             # the board, read properly, not the careers page too
    hiring = next(s for s in result.signals if s.type == "hiring_relevant_role")
    assert hiring.evidence[0].source_kind == "job_post"
    assert [s.strength for s in result.signals] == sorted((s.strength for s in result.signals), reverse=True)


def test_a_public_scout_carries_no_leadership_change_and_the_how_to_is_news_at_most_once(tmp_path):
    result, *_ = _scout(tmp_path)
    assert "leadership_change" not in [s.type for s in result.signals]
    how_to = [s for s in result.signals if any("sa-mater-du-kvalitet" in e.url for e in s.evidence)]
    assert len(how_to) <= 1 and all(s.type == "news_mention" for s in how_to)


def test_every_extras_row_is_recorded_in_a_lane_the_store_accepts(tmp_path):
    _result, ctx, _w, store = _scout(tmp_path)
    rows = store.sources_after("r1", 0, limit=500)
    assert ctx.sources_dropped == 0
    assert rows and {r["lane"] for r in rows} <= SOURCE_LANES
    assert any(r["lane"] == "job_ads" for r in rows)


def test_the_extras_rows_are_recorded_by_title_although_the_research_runs_in_person_scope(tmp_path, monkeypatch):
    """``find_signals`` runs inside ``person_scope_on()`` when an owner was found; the facade's rows are not about
    anyone, so they keep their titles (the facade turns the scope off for its own tasks and its record)."""
    from phiuto import context
    w = world(ExtrasFlags())
    settings = Settings(offline=True, data_dir=tmp_path, per_domain_interval_s=0.0, extras_flags=ExtrasFlags())
    store = Store(settings.db_path)
    store.create_run("r1", SITE, {})
    ctx = Ctx(run_id="r1", s=settings, gw=w.gw, llm=_LLM(), store=store)  # type: ignore[arg-type]
    ctx.extras_run = w.run
    with context.person_scope_on():
        asyncio.run(find_signals(ctx, w.goal, w.model, w.assessed, None))
    extra_rows = [r for r in store.sources_after("r1", 0, limit=500) if r["lane"] == "job_ads"]
    assert extra_rows and not any((r["meta"] or {}).get("redacted") for r in extra_rows)


# ── item 4: what leaves — the public view, its CSV and its HTML ───────────────


def _stored_lead(result, w) -> Lead:
    return Lead(id="l1", status="qualifying", company=w.assessed.company, signals=result.signals,
                competitor_view=result.competitor_view, extra_facts=result.extra_facts)


def test_the_public_view_its_csv_and_its_html_hold_neither_the_founders_name_nor_the_e_mail(tmp_path):
    result, _ctx, w, store = _scout(tmp_path)
    assert NAME not in json.dumps(result.extra_facts, ensure_ascii=False)
    stored = RunResult(leads=[_stored_lead(result, w)], people=False)
    store.update_run("r1", result_json=stored.model_dump(), status="done")
    run = store.get_run("r1")
    assert run is not None
    view = publicview.public_view(run, token=TOKEN)
    surfaces = {"json": json.dumps(view, ensure_ascii=False)}
    for fmt in ("csv", "html"):
        surfaces[fmt] = run_export(view, fmt, stem="scout", public=True).body.decode("utf-8")
    for fmt, text in surfaces.items():
        assert NAME not in text and EMAIL not in text and "anna-exempel" not in text, fmt
    lead = view["result"]["leads"][0]
    assert lead["hiring"]["vendor"] == "greenhouse" and lead["site"] and lead["newsroom"]["format"] == "rss"


def test_a_surname_the_run_learns_later_is_cut_from_an_extras_address_by_the_snapshot(tmp_path):
    """A visitor's scout re-screens every lead when it stores the result (``Engine._snapshot``) with every name the run
    knows by then — the extras' URLs included."""
    result, ctx, w, store = _scout(tmp_path)
    lead = _stored_lead(result, w)
    lead.extra_facts["newsroom"]["url"] = f"{SITE}/nyheter/karlsson-tar-over/"
    ctx.known_names.add("karlsson")
    state = _FindState(goal=w.goal, model=w.model, rejected=[], leads=[lead], people=False)
    ctx.llm.meter = SimpleNamespace(lines={}, total_eur=0.0)            # what _totals reads of a real run
    ctx.gw = SimpleNamespace(fetches=0, cache_hits=0, renders=0, blocked=0, stealth_used=False)
    Engine(ctx.s, store)._snapshot(ctx, state, termination="goal_satisfied", final=True)
    run = store.get_run("r1")
    assert run is not None
    stored = run["result"]["leads"][0]["extra_facts"]["newsroom"]["url"]
    assert "karlsson" not in stored.casefold() and stored.startswith(SITE)


# ── PHIUTO_EXTRAS=0 ───────────────────────────────────────────────────────────


def test_the_master_switch_off_sends_no_extras_request_and_stores_no_extras_key(tmp_path, monkeypatch):
    monkeypatch.setenv("PHIUTO_EXTRAS", "0")
    flags = get_settings().extras_flags
    assert isinstance(flags, ExtrasFlags) and not flags.any_company
    result, _ctx, w, _store = _scout(tmp_path, flags)
    assert w.seen == [] and result.extra_facts == {} and result.group_result is None


# ── item 2: the engine stores what the call found ─────────────────────────────


def _offline_run(tmp: Path, **over: Any) -> dict[str, Any]:
    settings = Settings(offline=True, data_dir=tmp, per_domain_interval_s=0.0, **over)
    store = Store(settings.db_path)

    async def go() -> str:
        engine = Engine(settings, store)
        run_id = engine.start("nordlys.example", RunOptions(n_leads=4))
        await engine.handles[run_id].task
        return run_id

    run = store.get_run(asyncio.run(go()))
    assert run is not None and run["status"] == "done", run and run.get("error")
    return run


def _decisions(run: dict[str, Any]) -> tuple[list, list]:
    result = run["result"]
    return (sorted((l["company"]["domain"], l["status"]) for l in result["leads"]),
            sorted((r["domain"], r["reason_code"], r["stage"]) for r in result["rejected"]))


@pytest.mark.parametrize("shape", ["local", "visitor"])
@pytest.mark.full_spine
def test_an_offline_run_stores_the_site_facts_of_each_fit_lead_and_decides_exactly_as_without_extras(tmp_path, shape):
    """Offline, only sitefacts runs (no client, no page read for an extra): it reads the pages the run holds. The
    engine's DECISIONS — which companies lead, with which status, and which were rejected why — do not move."""
    over = {"visitor": True, "people": False, "linkedin_lookup": False} if shape == "visitor" else {}
    on = _offline_run(tmp_path / "on", extras_flags=ExtrasFlags(), **over)
    off = _offline_run(tmp_path / "off", extras_flags=_ALL_OFF, **over)
    assert _decisions(on) == _decisions(off)
    fit = [l for l in on["result"]["leads"] if l["status"] != "undecidable"]
    assert fit and all(set(l["extra_facts"]) <= {"sitefacts"} for l in on["result"]["leads"])
    assert any("sitefacts" in l["extra_facts"] for l in fit)
    assert all(l["extra_facts"] == {} for l in off["result"]["leads"])


def test_an_offline_run_with_the_master_switch_off_stores_no_extras_key(tmp_path, monkeypatch):
    monkeypatch.setenv("PHIUTO_EXTRAS", "0")
    run = _offline_run(tmp_path, extras_flags=get_settings().extras_flags)
    assert all(l["extra_facts"] == {} for l in run["result"]["leads"])


# ── item 5: an extra never fails a company or a run ──────────────────────────


def test_a_facade_that_breaks_whole_costs_the_company_only_its_extras_and_is_counted(tmp_path, monkeypatch):
    async def broken(*_a: Any, **_k: Any):
        raise RuntimeError("the facade broke")

    monkeypatch.setattr(extras, "company_extras", broken)
    result, ctx, *_ = _scout(tmp_path)
    assert result.extra_facts == {} and result.group_result is None
    assert ctx.extras_failed == 1


def test_one_extra_that_breaks_is_counted_and_the_others_still_land(tmp_path, monkeypatch):
    async def broken(*_a: Any, **_k: Any):
        raise RuntimeError("sitefacts broke")

    monkeypatch.setattr(sitefacts, "extract_async", broken)
    result, ctx, *_ = _scout(tmp_path)
    assert "sitefacts" not in result.extra_facts and "ats" in result.extra_facts
    assert ctx.extras_failed == 1


def test_the_runs_budget_stop_still_stops_the_run(tmp_path, monkeypatch):
    async def spent(*_a: Any, **_k: Any):
        raise BudgetExceeded("spent")

    monkeypatch.setattr(extras, "company_extras", spent)
    with pytest.raises(BudgetExceeded):
        _scout(tmp_path)


def test_an_offline_run_whose_extras_all_break_still_finishes_with_the_same_decisions(tmp_path, monkeypatch):
    async def broken(*_a: Any, **_k: Any):
        raise RuntimeError("the facade broke")

    off = _offline_run(tmp_path / "off", extras_flags=_ALL_OFF)
    monkeypatch.setattr(extras, "company_extras", broken)
    on = _offline_run(tmp_path / "on", extras_flags=ExtrasFlags())
    assert _decisions(on) == _decisions(off)


def test_the_engine_module_still_imports_and_the_settings_survive_a_replace():
    assert engine_module.find_signals is find_signals
    assert dataclasses.replace(Settings(), visitor=True).extras_flags is None
