"""X1c — the run-level extras in the engine (INTEGRATION-extras §2.2, §8, §10, §11, §14 steps 5, 7, 8): the market
card's study started beside the run and ended at delivery or by an early exit, the extras client closed with the run,
the corporate-group roll-up at delivery, and a public scout's content check (moderation §4 A to E), which fails open
to the name nets. Offline throughout: the market study's upstreams are the extras fixture transport, the moderation
endpoint is the real SDK client over a MockTransport."""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any

import httpx
import pytest
from openai import AsyncOpenAI

from phiuto import extras, moderation, publicview
from phiuto.config import Settings
from phiuto.deliver import scrub_rejected
from phiuto.engine import Engine
from phiuto.extras import ExtrasApiClient, ExtrasFlags, ExtrasRun, GroupRollup, extras_hosts
from phiuto.llm import BudgetExceeded
from phiuto.models import BuyingRole, GoalSpec, ModelField, ProductModel, Rejected, RunOptions
from phiuto.store import Store
from tests.test_extras import UA, _market_answer, quiet_upstreams  # noqa: F401 — the autouse fixture resets the pacing
from tests.test_extras_seam import _ALL_OFF
from tests.test_publicview import TOKEN

REPO = Path(__file__).resolve().parents[2]
TYPES_TS = REPO / "frontend" / "src" / "app" / "scout" / "extras" / "types.ts"
_PUBLIC = {"visitor": True, "people": False, "linkedin_lookup": False}


def _settings(tmp: Path, **over: Any) -> Settings:
    return Settings(offline=True, data_dir=tmp, per_domain_interval_s=0.0, **{**_PUBLIC, **over})


def _run(settings: Settings, *, during=None) -> tuple[dict[str, Any], Engine, str]:
    store = Store(settings.db_path)

    async def go() -> tuple[Engine, str]:
        engine = Engine(settings, store)
        run_id = engine.start("nordlys.example", RunOptions(n_leads=4))
        if during is not None:
            await during(engine, run_id)
        try:
            await engine.handles[run_id].task
        except asyncio.CancelledError:
            pass
        others = [t for t in asyncio.all_tasks() if t is not asyncio.current_task() and not t.done()]
        assert others == [], others                     # nothing the run started is still running
        return engine, run_id

    engine, run_id = asyncio.run(go())
    run = store.get_run(run_id)
    assert run is not None
    return run, engine, run_id


# ── the market card ──────────────────────────────────────────────────────────


def test_an_offline_public_scout_has_no_market_card_and_its_public_view_none_either(tmp_path):
    run, engine, run_id = _run(_settings(tmp_path, extras_flags=ExtrasFlags()))
    assert run["status"] == "done"
    assert run["result"]["market"] == {}
    assert engine.handles[run_id].market is None
    view = publicview.public_view(run, token=TOKEN)
    assert not any(k.startswith("market_") for k in view["result"]), sorted(view["result"])


def _online_market(monkeypatch, seen: list[httpx.Request], asked: list[dict[str, Any]]) -> None:
    """The real study over the extras' fixture statistics. Offline the fixture registers confirm no NACE class, so the
    division the engine passes (``disc.codes``) is empty; the stand-in records what the engine passed and asks for
    division 62, which the fixture statistics answer."""
    flags = ExtrasFlags()
    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return _market_answer(request)

    api = ExtrasApiClient(extras_hosts(flags), user_agent=UA, default_interval_s=0.0, intervals={},
                          transport=httpx.MockTransport(record))
    real = extras.start_run_extras

    def start(ctx, goal, model, *, country, nace_division, **kw):
        asked.append({"country": list(country), "nace_division": list(nace_division)})
        run = ExtrasRun.for_run(flags, user_agent=UA, api=api)     # the study's own; the companies' stay offline
        return real(ctx, goal, model, country=country, nace_division=nace_division or "62", run=run, **kw)

    monkeypatch.setattr(extras, "start_run_extras", start)


def test_an_online_capable_scout_stores_the_market_card_with_the_scouts_own_sentence(tmp_path, monkeypatch):
    seen: list[httpx.Request] = []
    asked: list[dict[str, Any]] = []
    _online_market(monkeypatch, seen, asked)
    run, _engine, run_id = _run(_settings(tmp_path, extras_flags=ExtrasFlags()))
    assert run["status"] == "done"
    assert asked == [{"country": ["SE"], "nace_division": []}]          # the discovery's countries and classes
    market = run["result"]["market"]
    assert market["market_size"] and market["market_size"][0]["country"] == "SE"
    assert market["market_scout"]                                       # counted over what this result delivered
    assert seen, "the study asked its upstream"
    rows = Store(_settings(tmp_path).db_path).sources_after(run_id, 0, lane="statistics", limit=1000)
    assert rows, "the study's requests are recorded, in the statistics lane"
    view = publicview.public_view(run, token=TOKEN)["result"]
    assert view["market_size"] and view["market_scout"] == market["market_scout"]
    assert "€" not in json.dumps(view, ensure_ascii=False)


def _ts_keys(name: str) -> set[str]:
    """The top-level keys ``type <name> = { ... }`` of ``types.ts`` declares (``key:`` or ``key?:``), comments skipped."""
    text = re.sub(r"/\*.*?\*/", "", TYPES_TS.read_text(encoding="utf-8"), flags=re.S)
    start = re.search(r"type " + name + r"\s*=\s*\{", text)
    assert start, name
    keys, depth, i = set(), 1, start.end()
    while depth:
        if text[i] in "{[(":
            depth += 1
        elif text[i] in "}])":
            depth -= 1
        elif depth == 1 and (m := re.match(r"(\w+)\??:", text[i:])) and not text[i - 1].isalnum():
            keys.add(m.group(1))
            i += m.end() - 1
        i += 1
    return keys


def test_the_market_and_moderation_keys_on_the_wire_are_exactly_those_the_frontend_declares(tmp_path, monkeypatch):
    """§11, field by field, for what X1c adds to the result: the result's extras keys, a market row's keys and the
    moderation fact. A difference here is for phiuto-12 (types.ts) — never fixed by editing the frontend from here."""
    _online_market(monkeypatch, [], [])
    monkeypatch.setattr(extras, "moderation_run", lambda ctx, flags=None: moderation.ModerationRun(_mod_client("CSRD")))
    run, _engine, _ = _run(_settings(tmp_path, extras_flags=ExtrasFlags()))
    view = publicview.public_view(run, token=TOKEN)["result"]
    added = {k for k in view if k.startswith("market_") or k == "moderation"}
    declared = {k for k in re.findall(r"^\s+(market_\w+|moderation)\??:", TYPES_TS.read_text(encoding="utf-8"), re.M)}
    assert added and added <= declared, added - declared
    row_keys = set().union(*(row.keys() for row in view["market_size"]))
    assert row_keys <= _ts_keys("MarketSizeFact"), row_keys - _ts_keys("MarketSizeFact")
    assert set(view["moderation"]) == _ts_keys("ModerationFact") == {"withheld"}


# ── the early exit: the study ends, the client closes, nothing keeps running ──


def _parked_study(monkeypatch, *, stop_raises: BaseException | None = None) -> dict[str, Any]:
    """A study that never ends by itself, and a run parked in its studies until the test cancels it."""
    seen: dict[str, Any] = {"closed": 0, "stopped": 0}

    class Study:
        def __init__(self) -> None:
            self.task = asyncio.ensure_future(asyncio.sleep(3600))
            seen["task"] = self.task

        async def result(self):
            raise AssertionError("an early exit never waits for the study's result")

        async def stop(self):
            seen["stopped"] += 1
            self.task.cancel()
            await asyncio.wait({self.task})
            if stop_raises is not None:
                raise stop_raises
            return extras.RunExtras(market={"market_size": [{"x": 1}]})

    monkeypatch.setattr(extras, "start_run_extras", lambda ctx, goal, model, **kw: Study())
    real_close = extras.close_run

    async def close(ctx):
        seen["closed"] += 1
        await real_close(ctx)

    monkeypatch.setattr(extras, "close_run", close)
    parked = asyncio.Event()

    async def studies(ctx, model, goal, into=None):
        parked.set()
        await asyncio.sleep(3600)

    monkeypatch.setattr("phiuto.engine.run_studies", studies)
    seen["parked"] = parked
    return seen


@pytest.mark.parametrize("stop_raises", [None, BudgetExceeded("spent"), RuntimeError("defect")])
def test_a_cancelled_scout_stops_its_study_closes_the_extras_client_and_leaves_no_task_running(tmp_path, monkeypatch,
                                                                                              stop_raises):
    seen = _parked_study(monkeypatch, stop_raises=stop_raises)

    async def cancel(engine, run_id):
        await asyncio.wait_for(seen["parked"].wait(), 30)
        assert engine.handles[run_id].market is not None
        assert engine.cancel(run_id)

    run, engine, run_id = _run(_settings(tmp_path, extras_flags=ExtrasFlags()), during=cancel)
    assert run["status"] == "cancelled"
    assert seen["stopped"] == 1 and seen["task"].done() and seen["closed"] == 1
    assert engine.handles[run_id].market is None


def test_a_scout_cancelled_while_waiting_for_its_studys_result_still_stops_the_study(tmp_path, monkeypatch):
    """Review X1c-1: the delivery wait must leave ``handle.market`` set, so the early exit still stops the study."""
    seen: dict[str, Any] = {"closed": 0, "stopped": 0}
    waiting = asyncio.Event()

    class Study:
        def __init__(self) -> None:
            self.task = asyncio.ensure_future(asyncio.sleep(3600))
            seen["task"] = self.task

        async def result(self):
            waiting.set()
            await asyncio.wait({self.task})         # waits, never cancels — like MarketStudyTask.result
            return extras.RunExtras(market={})

        async def stop(self):
            seen["stopped"] += 1
            self.task.cancel()
            await asyncio.wait({self.task})
            return extras.RunExtras(market={})

    monkeypatch.setattr(extras, "start_run_extras", lambda ctx, goal, model, **kw: Study())
    real_close = extras.close_run

    async def close(ctx):
        seen["closed"] += 1
        await real_close(ctx)

    monkeypatch.setattr(extras, "close_run", close)

    async def cancel(engine, run_id):
        await asyncio.wait_for(waiting.wait(), 30)
        assert engine.handles[run_id].market is not None
        assert engine.cancel(run_id)

    run, engine, run_id = _run(_settings(tmp_path, extras_flags=ExtrasFlags()), during=cancel)
    assert run["status"] == "cancelled"
    assert seen["stopped"] == 1 and seen["task"].done() and seen["closed"] == 1
    assert engine.handles[run_id].market is None


def test_a_scout_whose_budget_is_spent_before_the_study_starts_none(tmp_path, monkeypatch):
    started: list[int] = []
    monkeypatch.setattr(extras, "start_run_extras", lambda *a, **k: started.append(1))
    from types import SimpleNamespace
    ctx = SimpleNamespace(llm=SimpleNamespace(meter=SimpleNamespace(exhausted=True)), out_of_time=False, run_id="r")
    assert Engine._start_market(ctx, None, None, SimpleNamespace(countries=["SE"], codes=["62"])) is None
    ctx.llm.meter.exhausted, ctx.out_of_time = False, True
    assert Engine._start_market(ctx, None, None, SimpleNamespace(countries=["SE"], codes=["62"])) is None
    assert started == []


def test_a_market_study_that_fails_to_start_costs_the_card_only(tmp_path, monkeypatch):
    def boom(*_a, **_k):
        raise RuntimeError("defect")
    monkeypatch.setattr(extras, "start_run_extras", boom)
    run, _engine, _ = _run(_settings(tmp_path, extras_flags=ExtrasFlags()))
    assert run["status"] == "done" and run["result"]["market"] == {}


# ── the corporate-group roll-up at delivery ──────────────────────────────────


@pytest.mark.full_spine
def test_a_sister_company_is_merged_into_the_stronger_lead_and_listed_with_its_reason(tmp_path, monkeypatch):
    """No group result offline (GLEIF needs its client), so the roll-up is given one: the second lead is merged into
    the first. It leaves the leads, is listed at stage "group" with a reason naming the kept company, and the kept
    lead's group fact counts it."""
    asked: list[Any] = []

    def roll(ranked, groups, **kw):
        if len(ranked) < 2:                             # also asked as the leads arrive, to count each group once
            return GroupRollup(kept=[cid for cid, _ in ranked])
        if "known" in kw:                               # delivery's call: it names companies in its reasons
            asked.append((list(ranked), dict(groups)))
        (keep, keep_name), (merge, _), *rest = ranked
        return GroupRollup(kept=[keep, *(cid for cid, _ in rest)],
                           merged=[{"company_id": merge, "into_company_id": keep, "reason_code": "duplicate",
                                    "reason": f"A sister company of {keep_name}, in the same corporate group."}],
                           merged_counts={keep: 1})

    real = Engine._process_company

    async def with_group(self, ctx, state, excl, company):
        out = await real(self, ctx, state, excl, company)
        if hasattr(out, "extra_facts") and out.status != "undecidable":
            out.extra_facts["group"] = {"merged": 0}
            state.groups[out.company.id] = object()
        return out

    monkeypatch.setattr(Engine, "_process_company", with_group)
    monkeypatch.setattr(extras, "group_rollup", roll)
    run, _engine, _ = _run(_settings(tmp_path, extras_flags=ExtrasFlags()))
    assert run["status"] == "done" and asked
    ranked = asked[0][0]
    kept_id, merged_id = ranked[0][0], ranked[1][0]
    leads = {l["company"]["id"]: l for l in run["result"]["leads"]}
    assert merged_id not in leads and leads[kept_id]["extra_facts"]["group"]["merged"] == 1
    grouped = [r for r in run["result"]["rejected"] if r["stage"] == "group"]
    assert len(grouped) == 1 and leads[kept_id]["company"]["name"] in grouped[0]["reason"]


def test_a_merged_companys_reason_keeps_the_kept_companys_name_which_vouches_for_it():
    """deliver §8: "Erik Berg" reads as a person's name to the net; as the kept company's name (a brand, no legal
    form) it vouches for the reason of the company merged into it, and only for that one."""
    model = ProductModel(seller_name="Nordlys AB", seller_domain="nordlys.example", offer=ModelField(value="Software"),
                         category=ModelField(value="Software"))
    goal = GoalSpec(statement="x", persona=[BuyingRole(function="Data")])
    reason = "A sister company of Erik Berg, in the same corporate group."

    def one(vouch):
        r = Rejected(company_name="Glasbruket AB", domain="glasbruket.example", reason_code="duplicate",
                     reason=reason, stage="group")
        return scrub_rejected([r], model, goal, set(), vouch=vouch)[0].reason

    assert one(None) != reason                                          # the net alone blanks it
    assert one({"glasbruket.example": "Erik Berg"}) == reason
    assert one({"other.example": "Erik Berg"}) != reason                # vouches for its own merged company only


# ── moderation A to E ────────────────────────────────────────────────────────


def _mod_client(*markers: str, fail: bool = False) -> AsyncOpenAI:
    """The real SDK client over a MockTransport: an input holding a marker is flagged; ``fail`` answers 500."""
    def handler(request: httpx.Request) -> httpx.Response:
        if fail:
            return httpx.Response(500, json={"error": {"message": "down"}})
        body = json.loads(request.content)
        return httpx.Response(200, json={"id": "m", "model": body["model"], "results": [
            {"flagged": any(m in text for m in markers), "categories": {"harassment": any(m in text for m in markers)}}
            for text in body["input"]]})
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    key = "-".join(("sk", "test"))
    return AsyncOpenAI(api_key=key, base_url="https://api.openai.com/v1", max_retries=0, http_client=http)


def _moderated(monkeypatch, tmp: Path, client: AsyncOpenAI | None) -> dict[str, Any]:
    if client is not None:
        monkeypatch.setattr(extras, "moderation_run", lambda ctx, flags=None: moderation.ModerationRun(client)
                            if ctx.s.visitor else None)
    run, _engine, _ = _run(_settings(tmp, extras_flags=ExtrasFlags()))
    assert run["status"] == "done"
    return run


def test_a_flagged_line_is_withheld_in_the_stored_scout_and_its_public_view_and_counted(tmp_path, monkeypatch):
    """A: the model's offer ("CSRD reporting software ...") is flagged and stored withheld while the run still plans
    with it (it finds its leads); B/C/D: a lead's why line naming Köping is flagged and blanked; E: the record."""
    run = _moderated(monkeypatch, tmp_path, _mod_client("CSRD", "Köping"))
    assert run["model"]["offer"]["value"] == ""
    assert run["result"]["leads"], "the engine planned with the unscreened model"
    # the lines the check covers (moderation.POLICY: model-written why lines and the brief's facts); a page's own
    # quote and a signal's summary are the company's words and are not checked
    checked = [line for lead in run["result"]["leads"] for line in
               [*lead.get("why", []), *lead.get("why_not", []), *((lead.get("approach") or {}).get("facts_to_mention") or [])]]
    assert checked and not any("Köping" in line for line in checked)
    assert any(line == "" for line in checked)                          # withheld whole, never cut
    record = run["result"]["moderation"]
    assert record["flagged"] >= 2 and record["complete"] is True
    view = publicview.public_view(run, token=TOKEN)
    assert view["result"]["moderation"] == {"withheld": record["flagged"]}
    text = json.dumps(view, ensure_ascii=False)
    assert "harassment" not in text and "categories" not in text        # the operator's record stays the operator's


@pytest.mark.full_spine
def test_a_failing_content_check_fails_open_to_exactly_what_the_name_nets_keep_and_never_blocks_the_run(tmp_path,
                                                                                                       monkeypatch):
    off = _moderated(monkeypatch, tmp_path / "off", None)
    down = _moderated(monkeypatch, tmp_path / "down", _mod_client(fail=True))
    assert down["result"]["moderation"]["complete"] is False and down["result"]["moderation"]["flagged"] == 0
    view_off = publicview.public_view(off, token=TOKEN)["result"]
    view_down = publicview.public_view(down, token=TOKEN)["result"]
    assert "moderation" not in view_down                                # nothing held back: no sentence
    assert _timeless(view_down["leads"]) == _timeless(view_off["leads"])
    assert _timeless(view_down["rejected"]) == _timeless(view_off["rejected"])


def _timeless(value: Any) -> Any:
    """``value`` without the clock and the run's ids: what two runs of the same scout must agree on."""
    if isinstance(value, dict):
        return {k: _timeless(v) for k, v in value.items() if k not in ("fetched_at", "checked_at", "seen_at", "id", "lead_id")}
    if isinstance(value, list):
        return [_timeless(v) for v in value]
    return value


def test_a_check_that_raises_is_logged_and_the_scout_finishes(tmp_path, monkeypatch):
    class Broken:
        async def screen_run(self, *_a, **_k):
            raise RuntimeError("defect")

        async def check_run(self, *_a, **_k):
            raise RuntimeError("defect")

        def withhold_run(self, *_a, **_k):
            raise RuntimeError("defect")

        def meta(self):
            return {"complete": False, "flagged": 0}

    monkeypatch.setattr(extras, "moderation_run", lambda ctx, flags=None: Broken())
    run, _engine, _ = _run(_settings(tmp_path, extras_flags=ExtrasFlags()))
    assert run["status"] == "done" and run["result"]["leads"] and run["model"]["offer"]["value"]


def test_an_operators_run_and_an_offline_scout_are_not_moderated(tmp_path):
    local = _run(Settings(offline=True, data_dir=tmp_path / "local", per_domain_interval_s=0.0,
                          extras_flags=ExtrasFlags()))[0]
    scout = _run(_settings(tmp_path / "scout", extras_flags=ExtrasFlags()))[0]
    assert local["result"]["moderation"] is None and scout["result"]["moderation"] is None


def test_every_extra_off_still_finishes_with_no_market_and_no_moderation(tmp_path):
    run = _run(_settings(tmp_path, extras_flags=_ALL_OFF))[0]
    assert run["result"]["market"] == {} and run["result"]["moderation"] is None
