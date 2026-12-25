"""What earlier runs cost and yielded (``phiuto/history.py``, docs/adr/0029): the estimate the seller approves, the
order discovery works in, remembered websites, and the report. Every company here is invented, on ``.example``."""

from __future__ import annotations

import asyncio
import functools
import json
import random
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from phiuto import engine as engine_module
from phiuto import history, marks
from phiuto.adaptive import Ledger
from phiuto.config import Settings, get_settings
from phiuto.discover import Discovery
from phiuto.engine import Engine
from phiuto.evalkit.__main__ import main as evalkit_main
from phiuto.llm import CostLine, LLMUnavailable
from phiuto.models import (BuyingRole, Company, GoalSpec, ModelField, Plan, PlanPreview, ProductModel, RunOptions,
                           now_iso)
from phiuto.offline import OfflineLLM
from phiuto.plan import _EST, build_plan, preview_from_probe
from phiuto.seed import angle_origin
from phiuto.store import Store
from phiuto.websearch import WebResult
from phiuto.yields import SourceBandit, YieldEstimator
from tests.test_discovery_fixes import _discovery, _hit, _page, _Search

NOW = datetime(2027, 3, 1, tzinfo=timezone.utc)
SOURCES = {"angle 1": "search", "angle 2": "lookalike", "angle 3": "signal_first"}


def _stamp(days_ago: float = 0.0, now: datetime = NOW) -> str:
    return (now - timedelta(days=days_ago)).isoformat(timespec="seconds")


def _record(store: Store, run_id: str, *, planned: dict[str, float], seams: dict[str, float], comparable: int = 1,
            offline: int = 1, ts: str = "", manifest: str = "{}") -> None:
    ts = ts or now_iso()
    store.write("INSERT INTO run_records(run_id,ts,offline,comparable,planned_json,manifest_json) VALUES(?,?,?,?,?,?)",
                (run_id, ts, offline, comparable, json.dumps(planned), manifest))
    for seam, cost in seams.items():
        store.write("INSERT INTO seam_costs(run_id,ts,seam,calls,cost_eur) VALUES(?,?,?,1,?)", (run_id, ts, seam, cost))


def _obs(store: Store, run_id: str, kind: str, key: str, *, ts: str = "", offline: int = 1, country: str = "SE",
         candidates: int = 0, fit: int = 0, miss: int = 0, delivered: int = 0, leads: tuple[str, ...] = (),
         page: str = "") -> None:
    store.write("INSERT INTO yield_obs(run_id,ts,offline,kind,key,country,candidates,fit,miss,delivered,leads_json,"
                "page) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (run_id, ts or now_iso(), offline, kind, key, country,
                                                          candidates or fit + miss, fit, miss, delivered,
                                                          json.dumps(list(leads)), page))


def _visitor(settings: Settings) -> Settings:
    return Settings(offline=True, data_dir=settings.data_dir, visitor=True, people=False, per_domain_interval_s=0.0)


def _rows(store: Store, table: str) -> list[dict[str, Any]]:
    return [dict(row) for row in store.rows(f"SELECT * FROM {table}")]


def _everything(store: Store) -> str:
    return json.dumps([_rows(store, t) for t in ("seam_costs", "run_records", "yield_obs", "resolved_sites")])


# ── the arithmetic of a unit cost ────────────────────────────────────────────


def test_a_unit_cost_is_the_median_shrunk_toward_the_shipped_one_and_bounded():
    assert history.shrunk([], 0.006) == 0.006
    # median 0.03 of three runs, the shipped 0.006 worth three more: (3·0.03 + 3·0.006) / 6
    assert history.shrunk([0.02, 0.03, 0.10], 0.006) == pytest.approx(0.018)
    assert history.shrunk([0.01], 0.006) == pytest.approx((0.01 + 3 * 0.006) / 4)
    assert history.shrunk([1.0] * 3, 0.006) == pytest.approx(4 * 0.006)          # never above four times
    assert history.shrunk([0.0] * 20, 0.006) == pytest.approx(0.25 * 0.006)      # never below a quarter


def test_units_are_priced_from_comparable_runs_of_the_same_mode_over_the_planned_counts(settings, store):
    planned = {"seed_query": 4, "assess": 10, "people": 5.0, "signals": 5.0, "approach": 5, "study_themes": 1,
               "study_search": 0}
    seams = {"seed.search": 0.40, "replan.angles": 0.08, "company.assess": 0.10, "qualify.composite_pass": 0.02,
             "jev.evaluate": 0.03, "page.find_people": 0.04, "approach.draft": 0.20, "product.model": 9.0,
             "strategy.market": 9.0}
    for i in range(2):
        _record(store, f"r{i}", planned=planned, seams=seams)
    assert history.unit_costs(store, settings) == history.UnitCosts(runs=2)       # two runs say nothing yet
    _record(store, "r2", planned=planned, seams=seams)
    _record(store, "cut", planned=planned, seams={"company.assess": 50.0}, comparable=0)
    _record(store, "live", planned=planned, seams={"company.assess": 50.0}, offline=0)

    costs = history.unit_costs(store, settings)

    assert costs.runs == 3 and costs.priced_runs == 3
    # seeds: (0.40 + 0.08) / 4 planned = 0.12, shrunk with 0.06; assess takes the unnamed seam: (0.10+0.02+0.03)/10
    assert costs.units["seed_query"] == pytest.approx((3 * 0.12 + 3 * _EST["seed_query"]) / 6)
    assert costs.units["assess"] == pytest.approx((3 * 0.015 + 3 * _EST["assess"]) / 6)
    assert costs.units["approach"] == pytest.approx((3 * 0.04 + 3 * _EST["approach"]) / 6)
    assert costs.units["study_search"] == _EST["study_search"]      # nothing planned: the shipped one stands
    assert costs.units["signals"] == pytest.approx(0.5 * _EST["signals"])    # planned and never spent: halfway to none
    assert history.unit_costs(store, _visitor(settings)) == history.UnitCosts()


def test_only_the_newest_twenty_comparable_runs_are_read(settings, store):
    for i in range(50):
        _record(store, f"r{i}", planned={"assess": 10}, seams={"company.assess": 0.05 if i < 30 else 0.02},
                ts=_stamp(100 - i))
    costs = history.unit_costs(store, settings)
    assert costs.runs == 20
    assert costs.units["assess"] == pytest.approx((20 * 0.002 + 3 * _EST["assess"]) / 23)


def test_a_priced_preview_and_plan_use_the_learned_units_and_say_so():
    goal = GoalSpec(statement="x", n_leads=4, geographies=["Sweden"])
    plain = preview_from_probe(goal, 8, 6, 6, 5, 4, 1)
    assert "from your last" not in plain.narrative and "default estimate" not in plain.narrative
    assert set(plain.model_dump()) >= {"cost_scale", "time_scale"}
    assert not {"history_runs", "same_count_at_review"} & set(plain.model_dump())     # stored as it always was

    doubled = {key: value * 2 for key, value in _EST.items()}
    priced = preview_from_probe(goal, 8, 6, 6, 5, 4, 1, unit_costs=doubled, history_runs=5,
                                basis=history.UnitCosts(runs=5, units=doubled).basis)
    assert priced.est_cost_eur == pytest.approx(2 * plain.est_cost_eur, abs=0.02)
    assert "(from your last 5 runs)" in priced.narrative and priced.model_dump()["history_runs"] == 5
    assert history.UnitCosts(runs=2).basis == " (default estimate)" and history.UnitCosts().basis == ""
    assert "from your last" not in preview_from_probe(goal, 8, 6, 6, 5, 4, 1, visitor=True,
                                                      basis=" (from your last 5 runs)").narrative

    field = ModelField(value="x", status="stated")
    model = ProductModel(seller_name="S", seller_domain="nordlys.example", offer=field, category=field)
    goal.persona = [BuyingRole(function="operations", titles=["Head of operations"])]
    rungs = build_plan(goal, model, 4).rungs
    dearer = build_plan(goal, model, 4, unit_costs=doubled).rungs
    assert [r.est_cost_eur for r in dearer] == pytest.approx([2 * r.est_cost_eur for r in rungs], abs=0.02)


def test_an_estimate_priced_from_history_does_not_feed_the_correction_of_the_constants(store):
    def finished(run_id: str, **preview: Any) -> None:
        store.create_run(run_id, "https://nordlys.example", {})
        store.update_run(run_id, status="done",
                         plan_json={"preview": {"est_cost_eur": 2.0, "est_minutes": 5.0, **preview}},
                         result_json={"elapsed_seconds": 600, "costs": [{"seam": "company.assess", "est_eur": 1.0}],
                                      "gap_report": {"termination": "goal_satisfied"}})

    for i in range(3):
        finished(f"h{i}", history_runs=3)
    assert store.estimate_calibration() == (1.0, 2.0)          # their minutes still count, their cost does not
    for i in range(3):
        finished(f"c{i}")
    assert store.estimate_calibration() == (0.5, 2.0)


def test_a_run_that_did_a_part_of_its_plan_corrects_nothing(store):
    def finished(run_id: str, **extras: Any) -> None:
        store.create_run(run_id, "https://nordlys.example", {})
        store.set_run_extras(run_id, extras)
        store.update_run(run_id, status="done", plan_json={"preview": {"est_cost_eur": 2.0, "est_minutes": 5.0}},
                         result_json={"elapsed_seconds": 60, "costs": [{"seam": "company.assess", "est_eur": 0.1}],
                                      "gap_report": {"termination": "diminishing_returns"}})

    for i in range(3):
        finished(f"cont{i}", continues="r0")
        finished(f"watch{i}", watch_id="w0")
    assert store.estimate_calibration() == (1.0, 1.0)      # six small spends against whole estimates say nothing
    for i in range(3):
        finished(f"whole{i}", document_ids=[])
    assert store.estimate_calibration() == (0.25, 0.25)     # an ordinary run with something in its extras still does


# ── through the engine ───────────────────────────────────────────────────────


async def _finish(settings: Settings, store: Store, **options: Any) -> dict[str, Any]:
    engine = Engine(settings, store)
    run_id = engine.start("nordlys.example", RunOptions(**{"n_leads": 4, "include_seen": True, **options}))
    await engine.handles[run_id].task
    run = store.get_run(run_id)
    assert run is not None and run["status"] == "done", run.get("error")
    run["llm"] = engine.handles[run_id].ctx.llm
    return run


@pytest.mark.full_spine
def test_the_fourth_run_is_priced_from_the_first_three_and_every_run_records_what_made_it(settings, store):
    runs = [asyncio.run(_finish(settings, store)) for _ in range(4)]
    previews = [run["plan"]["preview"] for run in runs]
    assert "history_runs" not in previews[0] and "default estimate" not in previews[0]["narrative"]
    assert "(default estimate)" in previews[1]["narrative"] and "(default estimate)" in previews[2]["narrative"]
    assert "(from your last 3 runs)" in previews[3]["narrative"] and previews[3]["history_runs"] == 3
    assert previews[3]["cost_scale"] == 1.0
    assert previews[3]["est_cost_eur"] != previews[0]["est_cost_eur"]

    records = _rows(store, "run_records")
    stamp, manifest = marks.version_stamp(settings)
    assert len(records) == 4 and all(r["manifest"] == stamp and r["manifest_json"] == manifest for r in records)
    assert all(r["comparable"] and json.loads(r["planned_json"])["assess"] > 0 for r in records)

    first = {r["seam"]: r for r in _rows(store, "seam_costs") if r["run_id"] == runs[0]["id"]}
    lines = runs[0]["llm"].meter.lines
    assert set(first) == set(lines)
    assert first["company.assess"]["cost_eur"] == pytest.approx(lines["company.assess"].est_eur)
    assert first["company.assess"]["unit"] == "companies read" and first["company.assess"]["units"] > 0
    assert first["approach.draft"]["units"] == lines["approach.draft"].calls
    origins = [r for r in _rows(store, "yield_obs") if r["run_id"] == runs[0]["id"] and r["kind"] == "origin"]
    result = runs[0]["result"]
    named = [lead for lead in result["leads"] if lead["person"]]
    assert sum(r["delivered"] for r in origins) == len(named) > 0
    assert {i for r in origins for i in json.loads(r["leads_json"])} == {lead["id"] for lead in named}


@pytest.mark.full_spine
def test_a_workspace_with_no_history_plans_and_delivers_as_one_that_keeps_none(tmp_path):
    made = {}
    for name, keep in (("with", True), ("without", False)):
        settings = Settings(offline=True, data_dir=tmp_path / name, per_domain_interval_s=0.0, history=keep)
        store = Store(settings.db_path)
        run = asyncio.run(_finish(settings, store))
        made[name] = (run["plan"], [lead["company"]["domain"] for lead in run["result"]["leads"]],
                      sorted(r["domain"] for r in run["result"]["rejected"]))
        assert bool(_rows(store, "seam_costs")) is keep and bool(_rows(store, "run_records")) is keep
    made["with"][0]["preview"].pop("est_minutes"), made["without"][0]["preview"].pop("est_minutes")
    assert made["with"] == made["without"]


@pytest.mark.full_spine
def test_a_public_scout_reads_and_writes_nothing(settings, store):
    visitor = _visitor(settings)
    for i in range(3):
        _record(store, f"r{i}", planned={"assess": 10}, seams={"company.assess": 0.5})
    _obs(store, "r0", "origin", "lookalike", fit=4, delivered=4)
    _obs(store, "r0", "list_host", "forbundet.example", fit=2, delivered=2, page="https://forbundet.example/medlemmar")
    before = _everything(store)

    assert history.unit_costs(store, visitor) == history.UnitCosts()
    assert history.source_history(store, visitor, ["SE"], multiplier=4) == history.SourceHistory()
    history.remember_site(store, visitor, _hit("Berg Metall AB", "", orgnr="556123-4567"), "v", "https://x.example/",
                          "number", erased_since=history.erasure_mark(store))
    run = asyncio.run(_finish(visitor, store))

    assert _everything(store) == before
    assert "from your last" not in run["plan"]["preview"]["narrative"]


@pytest.mark.parametrize("partial", [False, True])
def test_a_partial_run_is_recorded_and_prices_nothing(settings, store, partial):
    preview = preview_from_probe(GoalSpec(statement="x", n_leads=4, geographies=["Sweden"]), 8, 6, 6, 5, 4, 1)
    history.record_run(store, settings, "r1", plan=Plan(preview=preview), termination="goal_satisfied", reviewed=False,
                       countries=["SE"], companies=[], leads=[], fit=set(), missed=set(),
                       lines={"company.assess": CostLine(seam="company.assess", model="m", calls=2, est_eur=0.1)},
                       failed={}, assessed=2, fits=1, ledger=Ledger(), erased_since=history.erasure_mark(store),
                       partial=partial)
    (record,) = _rows(store, "run_records")
    assert record["comparable"] == (0 if partial else 1)


@pytest.mark.full_spine
def test_a_reviewed_run_calibrates_cost_only_when_the_lead_count_was_left_alone(settings, store):
    async def reviewed(patch: dict[str, Any]) -> dict[str, Any]:
        engine = Engine(settings, store)
        run_id = engine.start("nordlys.example", RunOptions(review=True, n_leads=4, include_seen=True))
        for stage, edits in (("model", {}), ("plan", {"options": patch} if patch else {})):
            for _ in range(3000):
                run = store.get_run(run_id)
                if run["status"] == "awaiting_user" and run["stage"] == stage:
                    break
                assert run["status"] not in ("failed", "cancelled"), run.get("error")
                await asyncio.sleep(0.01)
            assert engine.approve(run_id, stage, edits)
        await engine.handles[run_id].task
        return store.get_run(run_id)

    kept = asyncio.run(reviewed({}))
    raised = asyncio.run(reviewed({"n_leads": 6}))

    assert kept["plan"]["preview"]["same_count_at_review"] is True
    assert "same_count_at_review" not in raised["plan"]["preview"]
    comparable = {r["run_id"]: r["comparable"] for r in _rows(store, "run_records")}
    assert comparable == {kept["id"]: 1, raised["id"]: 0}


# ── what the sources yielded ─────────────────────────────────────────────────


def test_a_past_source_counts_half_and_half_again_for_every_ninety_days(settings, store):
    _obs(store, "new", "origin", "lookalike", ts=_stamp(0), fit=6, miss=2, delivered=6)
    _obs(store, "old", "origin", "lookalike", ts=_stamp(180), fit=0, miss=8)
    _obs(store, "de", "origin", "lookalike", ts=_stamp(0), country="DE", miss=40)        # another market
    _obs(store, "live", "origin", "lookalike", ts=_stamp(0), offline=0, miss=40)          # a fixture run says nothing

    past = history.source_history(store, settings, ["SE"], multiplier=4, now=NOW)

    assert past.assessed == {"lookalike": pytest.approx(0.5 * 8 + 0.125 * 8)}
    assert past.counted == {"lookalike": pytest.approx(0.5 * 6)}
    assert past.prior_rate == pytest.approx((3 + 8 / 4) / (5 + 8))
    assert past.list_pages == ()


def test_no_history_however_long_outweighs_forty_companies(settings, store):
    _obs(store, "a", "origin", "search", ts=_stamp(0), fit=200, delivered=200)
    past = history.source_history(store, settings, ["SE"], multiplier=4, now=NOW)
    assert past.assessed == {"search": 40.0} and past.counted == {"search": 40.0}


def test_a_lead_later_marked_a_bad_fit_counts_against_the_source_that_found_it(settings, store):
    _obs(store, "a", "origin", "search", ts=_stamp(0), fit=4, delivered=4, leads=("l1", "l2", "l3", "l4"))
    for lead_id, reason in (("l1", "wrong_sector"), ("l2", ""), ("l3", "already_customer"), ("elsewhere", "")):
        store.write("INSERT INTO mark_events(ts,run_id,lead_id,mark,reason) VALUES(?,?,?,'bad_fit',?)",
                    (now_iso(), "a", lead_id, reason))

    past = history.source_history(store, settings, ["SE"], multiplier=4, now=NOW)

    assert past.counted == {"search": pytest.approx(0.5 * 2)}       # "already a customer" did fit
    assert past.assessed == {"search": pytest.approx(0.5 * 4)}

    # "contacted", or a deal lost, says nothing about whether it fitted: what was said before stands
    for lead_id, mark in (("l1", "contact"), ("l2", "lost")):
        store.write("INSERT INTO mark_events(ts,run_id,lead_id,mark,reason) VALUES(?,?,?,?,'')",
                    (now_iso(), "a", lead_id, mark))
    assert history.source_history(store, settings, ["SE"], multiplier=4, now=NOW).counted == past.counted


def test_list_pages_that_paid_come_best_first_and_a_dry_or_foreign_one_is_left_out(settings, store):
    def listed(run_id: str, host: str, **more: Any) -> None:
        _obs(store, run_id, "list_host", host, page=more.pop("page", f"https://{host}/medlemmar"), **more)

    listed("a", "good.example", ts=_stamp(10), fit=4, delivered=4)
    listed("a", "fair.example", ts=_stamp(10), fit=1, miss=3, delivered=1)
    listed("a", "barren.example", ts=_stamp(10), miss=6)
    listed("a", "spent.example", ts=_stamp(10), fit=5, delivered=5)
    listed("b", "spent.example", ts=_stamp(1), page="")                       # mined again: nothing new on it
    listed("a", "abroad.example", ts=_stamp(10), fit=5, delivered=5, country="DE")

    past = history.source_history(store, settings, ["SE"], multiplier=4, now=NOW)

    assert past.list_pages == ("https://good.example/medlemmar", "https://fair.example/medlemmar")


def test_the_origin_that_paid_is_asked_first_and_one_never_tried_still_gets_its_turn(settings, store):
    _obs(store, "a", "origin", "search", ts=_stamp(0), fit=2, miss=10, delivered=1)
    _obs(store, "a", "origin", "lookalike", ts=_stamp(0), fit=8, delivered=8)
    past = history.source_history(store, settings, ["SE"], multiplier=4, now=NOW)
    angles = list(SOURCES)

    ranked = [SourceBandit(random.Random(seed)).rank(angles, SOURCES.__getitem__, past.assessed, past.counted)
              for seed in range(200)]

    plain = [SourceBandit(random.Random(1), floor=0).rank(angles, SOURCES.__getitem__, past.assessed, past.counted)]
    assert plain == [["angle 2", "angle 3", "angle 1"]]          # paid, then untried, then what did not pay
    firsts = [order[0] for order in ranked]
    assert firsts.count("angle 2") > 150 and "angle 3" in firsts and "angle 1" in firsts


def test_a_learned_prior_speaks_before_the_run_has_read_anything():
    assert YieldEstimator(prior_rate=0.5).multiplier(4) == 4
    assert YieldEstimator(prior_rate=0.5, learned=True).multiplier(4) == 2
    assert YieldEstimator(prior_rate=0.14, learned=True).multiplier(4) == 8


@pytest.mark.full_spine
def test_the_next_run_asks_the_angle_that_paid_first_and_starts_from_the_learned_rate(settings, store, monkeypatch):
    asked: list[str] = []
    real = OfflineLLM.search

    async def spy(self, seam, system, user, schema, **kw):
        if seam == "seed.search":
            asked.append(angle_origin(user.split("SEARCH ANGLE FOR THIS CALL: ")[-1]))
        return await real(self, seam, system, user, schema, **kw)

    built: list[dict[str, Any]] = []

    def estimator(**kwargs: Any) -> YieldEstimator:
        built.append(kwargs)
        return YieldEstimator(**kwargs)

    monkeypatch.setattr(OfflineLLM, "search", spy)
    monkeypatch.setattr(engine_module, "YieldEstimator", estimator)
    monkeypatch.setattr(engine_module, "SourceBandit", functools.partial(SourceBandit, floor=0))
    asyncio.run(_finish(settings, store))
    without = asked[1]                                    # [0] is the probe's, asked before the loop
    assert without != "lookalike" and built[-1] == {"prior_rate": 0.25, "learned": False}

    store.write("DELETE FROM yield_obs")
    _obs(store, "a", "origin", "search", fit=1, miss=20)
    _obs(store, "a", "origin", "lookalike", fit=12, delivered=12)
    asked.clear()
    asyncio.run(_finish(settings, store))

    assert asked[1] == "lookalike"
    assert built[-1]["learned"] is True and built[-1]["prior_rate"] != 0.25


@pytest.mark.full_spine
def test_list_pages_that_paid_are_mined_before_anything_else_is_searched(settings, store, monkeypatch):
    page, unread = "https://forbundet.example/medlemmar", "https://borta.example/medlemmar"
    _obs(store, "a", "list_host", "forbundet.example", fit=3, delivered=3, page=page, country="SE")
    _obs(store, "a", "list_host", "borta.example", fit=1, miss=3, delivered=1, page=unread, country="SE")
    order: list[Any] = []
    real_wave = Discovery.wave

    async def mine_many(self, urls, *, why="", tier=""):
        order.append(("mined", urls, why))
        self._looked.add(page)                  # opened, and nothing on it; the other did not load
        return []

    async def wave(self, number, *args, **kwargs):
        order.append(("wave", number))
        return await real_wave(self, number, *args, **kwargs)

    monkeypatch.setattr(Discovery, "mine_many", mine_many)
    monkeypatch.setattr(Discovery, "wave", wave)
    asyncio.run(_finish(settings, store))

    assert order[:3] == [("wave", 0), ("mined", [page, unread], "On a list page that yielded leads in an earlier run"),
                         ("wave", 1)]
    assert sum(1 for step in order if step[0] == "mined") == 1
    # it gave nothing this time, so that look counts and it is not mined for ever
    dry = [r for r in _rows(store, "yield_obs") if r["key"] == "forbundet.example" and r["run_id"] != "a"]
    assert [(r["asked"], r["candidates"]) for r in dry] == [(1, 0)]
    assert history.source_history(store, settings, ["SE"], multiplier=4).list_pages == (unread,)


# ── what is written ──────────────────────────────────────────────────────────


def _company(domain: str, **more: Any) -> Company:
    return Company(id=domain, name=domain, domain=domain, website=f"https://{domain}/", **more)


def test_a_querys_words_are_never_stored_and_a_page_address_keeps_no_query(settings, store):
    query = "suppliers to Kundfirma Exempel AB"
    ledger = Ledger()
    ledger.asked(query, "companies")
    ledger.accepted(query, 1)
    ledger.learn(query, True)
    companies = [
        _company("direct.example", origin="search", found_via=f"q:{Ledger.key(query)}"),
        _company("listed.example", origin="directory", found_via="l:forbundet.example",
                 source_url="https://forbundet.example/sok?q=kundfirma+exempel#kundfirma"),
        _company("mine.example", origin="seller_list"),
    ]
    preview = PlanPreview()
    preview._planned = {"assess": 4}

    history.record_run(store, settings, "r1", plan=Plan(preview=preview), termination="goal_satisfied", reviewed=False,
                       countries=["SE"], companies=companies, leads=[], fit={"direct.example", "listed.example"},
                       missed=set(), lines={"company.assess": CostLine(seam="company.assess", calls=3, est_eur=0.2)},
                       failed={"company.assess": 1}, assessed=2, fits=2, ledger=ledger,
                       erased_since=history.erasure_mark(store))

    assert "kundfirma" not in _everything(store).casefold()
    rows = {(r["kind"], r["key"]): r for r in _rows(store, "yield_obs")}
    assert rows[("query_family", history.family(query))]["fit"] == 1
    assert history.family("Exempel AB Kundfirma to suppliers") == history.family(query)
    assert rows[("list_host", "forbundet.example")]["page"] == "https://forbundet.example/sok"
    assert ("origin", "seller_list") not in rows
    [seam] = _rows(store, "seam_costs")
    assert (seam["calls"], seam["units"]) == (2, 2)                  # a failed call is not a unit of work


def test_a_run_a_ceiling_cut_short_is_recorded_and_prices_nothing(settings, store):
    preview = PlanPreview()
    preview._planned = {"assess": 4}
    history.record_run(store, settings, "r1", plan=Plan(preview=preview), termination="budget_ceiling", reviewed=False,
                       countries=[], companies=[], leads=[], fit=set(), missed=set(),
                       lines={"company.assess": CostLine(seam="company.assess", calls=1, est_eur=0.2)}, failed={},
                       assessed=1, fits=0, ledger=Ledger(), erased_since=history.erasure_mark(store))
    assert [r["comparable"] for r in _rows(store, "run_records")] == [0]
    assert len(_rows(store, "seam_costs")) == 1


# ── websites of register rows ────────────────────────────────────────────────


def _named_site(url: str):
    return _page(url, "Berg Metall AB i Lund", "Org.nr 556123-4567")


def test_a_website_confirmed_once_is_not_looked_up_again_until_it_is_old(settings, store):
    hit = _hit("Berg Metall AB", "", orgnr="556123-4567")
    first = _discovery(settings, store, pages=(_named_site("https://bergmetall.se/"),), run_id="one")
    found = asyncio.run(first._resolve_website(hit))
    assert found == ("https://bergmetall.se/", "number")
    assert asyncio.run(first._resolve_website(hit)) == found          # its own run reads no memory of its own

    later = _discovery(settings, store, run_id="two")                 # serves no page at all
    assert asyncio.run(later._resolve_website(hit)) == found
    assert later.ctx.gw.asked == []

    store.write("UPDATE resolved_sites SET ts=?", (_stamp(200, datetime.now(timezone.utc)),))
    stale = _discovery(settings, store, run_id="three")
    assert asyncio.run(stale._resolve_website(hit)) == ("", "")


def test_a_lookup_that_found_nothing_is_not_repeated_for_two_weeks(settings, store):
    hit = _hit("Berg Metall AB", "", orgnr="556123-4567")
    answers = {"Berg": [WebResult(url="https://katalog-berg.example/", title="Någon annan")]}
    search = _Search(answers)
    assert asyncio.run(_discovery(settings, store, search=search, run_id="one")._resolve_website(hit)) == ("", "")
    again = _Search(answers)
    assert asyncio.run(_discovery(settings, store, search=again, run_id="two")._resolve_website(hit)) == ("", "")
    assert search.queries and not again.queries

    store.write("UPDATE resolved_sites SET ts=?", (_stamp(15, datetime.now(timezone.utc)),))
    later = _Search(answers)
    asyncio.run(_discovery(settings, store, search=later, run_id="three")._resolve_website(hit))
    assert later.queries


def test_a_search_that_answered_nothing_is_not_remembered_as_a_failure(settings, store):
    hit = _hit("Berg Metall AB", "", orgnr="556123-4567")
    asyncio.run(_discovery(settings, store, search=_Search(), run_id="one")._resolve_website(hit))
    assert _rows(store, "resolved_sites") == []


def test_a_lookup_that_passed_over_a_company_already_taken_up_is_not_a_failure(settings, store):
    hit = _hit("Berg Metall AB", "", orgnr="556123-4567")
    search = _Search({"Berg": [WebResult(url="https://bergmetall-group.example/", title="Berg Metall"),
                               WebResult(url="https://katalog-berg.example/", title="Någon annan")]})
    disc = _discovery(settings, store, search=search, run_id="one")
    disc.known.add("bergmetall-group.example")
    assert asyncio.run(disc._resolve_website(hit)) == ("", "")
    assert _rows(store, "resolved_sites") == []


def test_a_proven_page_that_was_never_looked_at_has_shown_nothing(settings, store):
    empty, members = "https://forbundet.example/a", "https://forbundet.example/b"
    gone, unasked = "https://forbundet.example/c", "https://forbundet.example/d"
    linked = [(f"Bolag {i}", f"https://bolag{i}.example/") for i in range(5)]
    disc = _discovery(settings, store, pages=(_page(empty, "Medlemmar"), _page(members, "Medlemmar", links=linked)))

    async def fails(seam, *args, **kwargs):
        raise LLMUnavailable("down")

    asyncio.run(disc.mine_many([empty, gone]))                  # one has nothing on it, one does not load
    disc.ctx.llm.structured = fails
    asyncio.run(disc.mine_many([members]))                      # loaded, but the model could not be asked
    assert disc.looked_at((empty, members, gone, unasked)) == [empty]


def test_only_a_limited_companys_number_is_ever_kept(settings, store):
    identity_number = "811218" + "-" + "9876"                  # built here: a sole trader's number is their own
    for name, orgnr, country in (("Karin Testperson Konsult AB", identity_number, "SE"),
                                 ("Berg och Dal Handelsbolag", "969667-0001", "SE"),
                                 ("Berg Metall", "556123-4567", "SE"),          # no legal form: may be anyone's
                                 ("Berg Metall AB", "556123-4568", "SE")):      # not a valid number
        hit = _hit(name, "", orgnr=orgnr, country=country)
        history.remember_site(store, settings, hit, "r", "https://x.example/", "number",
                              erased_since=history.erasure_mark(store))
    assert _rows(store, "resolved_sites") == []
    history.remember_site(store, settings, _hit("Fjord Stål A/S", "", orgnr="912 345 678", country="NO"), "r",
                          "https://fjord.example/", "number", erased_since=history.erasure_mark(store))
    assert [(r["orgnr"], r["country"]) for r in _rows(store, "resolved_sites")] == [("912345678", "NO")]


# ── the workspace's own, and no longer than it says ──────────────────────────


def test_history_is_kept_400_days_exported_erased_and_one_workspaces_own(settings, store, tmp_path):
    now = datetime.now(timezone.utc)
    for run_id, age in (("old", 401), ("new", 1)):
        _record(store, run_id, planned={"assess": 1}, seams={"company.assess": 0.1}, ts=_stamp(age, now))
        _obs(store, run_id, "list_host", "karin-testperson.example", ts=_stamp(age, now), fit=1, delivered=1,
             page="https://karin-testperson.example/medlemmar")
        _obs(store, run_id, "list_host", "forbundet.example", ts=_stamp(age, now), fit=1, delivered=1,
             page="https://forbundet.example/karin-testperson")
    for orgnr, site in (("5561234567", "https://karin-testperson.example/"), ("5560000001", "https://ok.example/")):
        store.write("INSERT INTO resolved_sites(orgnr,website,how,ts) VALUES(?,?,'number',?)", (orgnr, site, now_iso()))

    swept = store.sweep(payload_days=14, result_days=180)
    assert (swept["run_records"], swept["seam_costs"], swept["yield_obs"]) == (1, 1, 2)
    exported = store.export_all()
    assert {t: len(exported[t]) for t in ("run_records", "seam_costs", "yield_obs", "resolved_sites")} == {
        "run_records": 1, "seam_costs": 1, "yield_obs": 2, "resolved_sites": 2}

    other = Store(tmp_path / "other" / "phiuto.sqlite3")
    assert history.source_history(other, settings, ["SE"], multiplier=4) == history.SourceHistory()
    assert history.unit_costs(other, settings) == history.UnitCosts()

    store.erase_person("Karin Testperson", "karin-testperson.example")

    assert [(r["key"], r["page"]) for r in _rows(store, "yield_obs")] == [("forbundet.example", "")]
    assert [r["website"] for r in _rows(store, "resolved_sites")] == ["https://ok.example/"]
    assert "karin" not in _everything(store).casefold()


def test_what_a_run_read_before_an_erasure_is_not_written_after_it(settings, store):
    hit = _hit("Berg Metall AB", "", orgnr="556123-4567")
    listed = _company("listed.example", origin="directory", found_via="l:forbundet.example",
                      source_url="https://forbundet.example/medlemmar")

    def write(run_id: str, since: tuple[int, int]) -> set[str]:
        history.record_run(store, settings, run_id, plan=Plan(), termination="goal_satisfied", reviewed=False,
                           countries=["SE"], companies=[listed], leads=[], fit={"listed.example"}, missed=set(),
                           lines={}, failed={}, assessed=1, fits=1, ledger=Ledger(), erased_since=since,
                           proven=["https://annat-forbund.example/medlemmar"])
        return {r["kind"] for r in _rows(store, "yield_obs") if r["run_id"] == run_id}

    assert write("before", history.erasure_mark(store)) == {"origin", "list_host"}
    for run_id in ("first", "repeated"):          # the same request again adds nothing to the erasure index
        running = history.erasure_mark(store)
        disc = _discovery(settings, store, pages=(_named_site("https://bergmetall.se/"),), run_id=run_id)
        store.erase_person("Karin Testperson", "karin-testperson.example")
        assert asyncio.run(disc._resolve_website(hit)) == ("https://bergmetall.se/", "number")
        assert write(run_id, running) == {"origin"}
    assert _rows(store, "resolved_sites") == []
    assert write("after", history.erasure_mark(store)) == {"origin", "list_host"}


@pytest.mark.full_spine
def test_an_erasure_while_a_run_is_going_keeps_its_list_pages_out_of_the_history(settings, store, monkeypatch):
    _obs(store, "a", "list_host", "forbundet.example", fit=3, delivered=3, country="SE",
         page="https://forbundet.example/medlemmar")

    async def mine_many(self, urls, *, why="", tier=""):
        self._looked.update(urls)
        self.ctx.store.erase_person("Karin Testperson", "karin-testperson.example")
        return []

    monkeypatch.setattr(Discovery, "mine_many", mine_many)
    run = asyncio.run(_finish(settings, store))

    assert {r["kind"] for r in _rows(store, "yield_obs") if r["run_id"] == run["id"]} >= {"origin"}
    assert [r["run_id"] for r in _rows(store, "yield_obs") if r["kind"] == "list_host"] == ["a"]


def test_history_can_be_switched_off(monkeypatch, tmp_path, store, settings):
    monkeypatch.setenv("PHIUTO_DATA_DIR", str(tmp_path))
    assert get_settings().history is True
    monkeypatch.setenv("PHIUTO_HISTORY", "0")
    off = get_settings()
    assert off.history is False and not history.remembers(off)


# ── reading it ───────────────────────────────────────────────────────────────


def test_the_report_gives_cost_per_seam_and_the_sources_that_paid(monkeypatch, capsys, tmp_path, settings, store):
    for i in range(2):
        _record(store, f"r{i}", planned={"assess": 4}, seams={})
        store.write("INSERT INTO seam_costs(run_id,ts,seam,calls,cost_eur,unit,units) "
                    "VALUES(?,?,'company.assess',4,0.1,'companies read',5)", (f"r{i}", now_iso()))
        _obs(store, f"r{i}", "origin", "search", fit=1, miss=1, delivered=1)
        _obs(store, f"r{i}", "list_host", "forbundet.example", fit=2, delivered=2)
    store.close()

    from phiuto.__main__ import main

    monkeypatch.setenv("PHIUTO_DATA_DIR", str(tmp_path))
    assert main(["history"]) == 0
    report = json.loads(capsys.readouterr().out)

    assert report["workspace"] == "local" and report["runs"]["recorded"] == 2
    assert report["seams"] == [{"seam": "company.assess", "unit": "companies read", "runs": 2, "calls": 8,
                                "cost_eur": 0.2, "units": 10, "cost_eur_per_unit": 0.02}]
    assert [(s["kind"], s["key"], s["delivered"]) for s in report["sources"]] == [
        ("list_host", "forbundet.example", 4), ("origin", "search", 2)]

    hosted = tmp_path / "ws" / ("a" * 12)
    Store(hosted / "phiuto.sqlite3").close()
    assert history.workspace_report(tmp_path, "a" * 12)["sources"] == []
    for workspace in ("b" * 12, "../escape"):
        assert main(["history", workspace]) == 2
    assert capsys.readouterr().err


@pytest.mark.full_spine
def test_a_scorecard_says_what_made_the_runs_when_the_database_recorded_it(settings, store, capsys):
    run = asyncio.run(_finish(settings, store))
    recorded = {"git_head": "a" * 40, "prompts": {"company.assess": "0" * 16}, "models": {"strong": "s"}}
    store.write("UPDATE run_records SET manifest_json=?", (json.dumps(recorded),))
    capsys.readouterr()

    assert evalkit_main(["scorecard", str(settings.db_path), "--run-id", run["id"]]) == 0
    card = json.loads(capsys.readouterr().out)
    assert card["manifest"] == recorded and card["source"]["manifest"] == "recorded with the runs"

    other = asyncio.run(_finish(settings, store))           # made by another version: the card cannot name one
    capsys.readouterr()
    assert evalkit_main(["scorecard", str(settings.db_path), "--run-id", run["id"], "--run-id", other["id"]]) == 0
    assert json.loads(capsys.readouterr().out)["source"]["manifest"] == "of the code that built the card"
