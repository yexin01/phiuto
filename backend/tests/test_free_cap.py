"""A spent free-search cap buys nothing, and every metered search is bounded
(docs/superpowers/specs/2026-09-24-phiuto-tech-sellers-sweden-design.md, S0.3; founder decision 3).

Before this, one run's cap of free queries being used up made ``Sources.free_search`` answer None —
the same None as "the free tier is down" — so signals research and the exploration agent quietly
moved to the strong model with metered web search, on Phiuto's bill, for every remaining company.
The founder's decision (2026-09-24): a spent cap means *the free tier answered*. A broken free tier
(the circuit breaker open) is still *unavailable*, and ADR-0010 still lets that fall back."""

import asyncio
import json

import httpx

from phiuto.config import Settings
from phiuto.discover import Sources
from phiuto.engine import Engine
from phiuto.llm import OpenAILLM, SearchOptions
from phiuto.models import GoalSpec, RunOptions
from phiuto.offline import OfflineLLM
from phiuto.schemas import CandidatesOut
from phiuto.seed import search_options
from phiuto.store import Store
from phiuto.websearch import RunSearch


class _Empty:
    async def search(self, query, **_kw):
        return []


class _Broken:
    async def search(self, query, **_kw):
        raise ConnectionError("down")


def test_a_spent_cap_is_not_the_same_thing_as_a_broken_tier():
    spent = RunSearch(_Empty(), cap=2)
    for q in ("a", "b", "c"):
        asyncio.run(spent.search(q))
    assert spent.used == 2 and spent.capped and not spent.available

    broken = RunSearch(_Broken(), cap=60)
    for q in ("a", "b", "c"):
        asyncio.run(broken.search(q))
    assert not broken.available and not broken.capped


def _run(tmp_path, web: RunSearch | None, monkeypatch):
    """The whole engine, offline, with the free search tier the test supplies."""
    agent_options: list[SearchOptions | None] = []
    original = OfflineLLM.agent

    async def spy(self, seam, *a, **kw):
        if seam == "people.explore":
            agent_options.append(kw.get("options"))
        return await original(self, seam, *a, **kw)
    monkeypatch.setattr(OfflineLLM, "agent", spy)

    settings = Settings(offline=True, data_dir=tmp_path, per_domain_interval_s=0.0)
    store = Store(settings.db_path)

    async def go():
        engine = Engine(settings, store)
        engine.sources_factory = lambda s, st: Sources(web=web)
        run_id = engine.start("nordlys.example", RunOptions(n_leads=4))
        await engine.handles[run_id].task
        return store.get_run(run_id), engine.handles[run_id].ctx.llm
    run, llm = asyncio.run(go())
    assert run["status"] == "done", run.get("error")
    return llm, agent_options


def test_with_the_cap_spent_no_company_buys_metered_research_or_a_metered_explore(tmp_path, monkeypatch):
    llm, agent_options = _run(tmp_path, RunSearch(_Empty(), cap=0), monkeypatch)
    assert "signals.research" not in llm.meter.lines, "a spent cap bought strong-model metered research"
    assert agent_options and all(o is None for o in agent_options), "explore was handed the metered search"
    assert llm.meter.refusals.get("search.free_cap_spent", 0) >= 1


def test_with_the_free_tier_broken_the_paid_fallback_still_runs(tmp_path, monkeypatch):
    llm, agent_options = _run(tmp_path, RunSearch(_Broken(), cap=60), monkeypatch)
    assert "signals.research" in llm.meter.lines           # ADR-0010: unavailable may fall back
    paid = [o for o in agent_options if o is not None]
    assert paid and all(o.max_tool_calls == 2 for o in paid)   # and a metered explore is capped per round


def test_every_metered_search_in_a_run_carries_a_tool_call_cap(run_engine):
    run, _result = run_engine(n_leads=4)
    calls = run["_llm"].search_calls
    assert calls, "the offline run makes metered searches (no free tier configured)"
    for seam, options in calls:
        assert options is not None and options.max_tool_calls, f"{seam} went out uncapped"


def test_search_options_carry_the_cap_they_are_given():
    goal = GoalSpec(statement="", geographies=["Sweden"])
    assert search_options(goal).max_tool_calls is None
    assert search_options(goal, max_tool_calls=6).max_tool_calls == 6


def _response(model: str, text: str) -> dict:
    return {"id": "resp_1", "object": "response", "created_at": 1, "status": "completed", "model": model,
            "output": [{"type": "message", "id": "m", "status": "completed", "role": "assistant",
                        "content": [{"type": "output_text", "text": text, "annotations": []}]}],
            "parallel_tool_calls": True, "tool_choice": "auto", "tools": [],
            "usage": {"input_tokens": 100, "output_tokens": 20, "total_tokens": 120,
                      "input_tokens_details": {"cached_tokens": 0}, "output_tokens_details": {"reasoning_tokens": 0}}}


def test_the_cap_reaches_the_wire_on_a_metered_search():
    sent: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200, json=_response(sent[-1]["model"], json.dumps({"candidates": []})))
    llm = OpenAILLM(Settings(openai_api_key="sk-test"), budget_eur=1.0,
                    http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    asyncio.run(llm.search("seed.search", "sys", "user", CandidatesOut,
                           options=SearchOptions(country="SE", max_tool_calls=6)))
    assert sent[0]["max_tool_calls"] == 6
    asyncio.run(llm.search("seed.search", "sys", "user", CandidatesOut, options=SearchOptions(country="SE")))
    assert "max_tool_calls" not in sent[1]                  # no cap asked for, none sent


# ── one company's outcome is its own (review 2026-09-24) ─────────────────────

def _ctx(settings, web: RunSearch):
    from types import SimpleNamespace

    from phiuto.context import Ctx
    counts: dict[str, int] = {}
    meter = SimpleNamespace(note_free=lambda *a, **k: None,
                            refused=lambda gate, n=1: counts.__setitem__(gate, counts.get(gate, 0) + n))
    llm = SimpleNamespace(meter=meter)
    ctx = Ctx(run_id="r1", s=settings, gw=None, llm=llm,
              store=SimpleNamespace(add_event=lambda *a, **k: None, is_erased=lambda *a, **k: False),
              sources=Sources(web=web))
    return ctx, counts


def _research(ctx, name: str):
    from phiuto.models import BuyingRole, Company, ModelField, ProductModel
    from phiuto.research import free_research
    goal = GoalSpec(statement="", persona=[BuyingRole(function="Operations", titles=["Driftchef"])])
    model = ProductModel(seller_name="Nordlys", seller_domain="nordlys.example",
                         offer=ModelField(value="reporting"), category=ModelField(value="software"))
    domain = name.split()[0].lower() + ".example"
    return free_research(ctx, goal, model, Company(id=domain, name=name, domain=domain, website=f"https://{domain}/"), None)


class _FailsFor:
    """Answers "nothing" to every query, except that queries about one company raise."""

    def __init__(self, word: str) -> None:
        self.word = word

    async def search(self, query, **_kw):
        await asyncio.sleep(0)
        if self.word in query:
            raise TimeoutError("upstream timed out")
        return []


def test_another_companys_failed_query_does_not_make_this_companys_empty_answer_unavailable(settings):
    web = RunSearch(_FailsFor("Beta"), cap=60)
    ctx, _counts = _ctx(settings, web)

    async def both():
        return await asyncio.gather(_research(ctx, "Alfa Konsult AB"), _research(ctx, "Beta Bygg AB"))
    alfa, beta = asyncio.run(both())
    assert alfa is not None and alfa[0].signals == []      # a clean "nothing found": nothing is bought
    assert beta is None                                     # its OWN queries failed: unavailable, may fall back


def test_a_query_that_fails_on_the_last_free_slot_still_counts_as_the_cap_being_spent(settings):
    web = RunSearch(_FailsFor("Alfa"), cap=1)
    ctx, counts = _ctx(settings, web)
    out = asyncio.run(_research(ctx, "Alfa Konsult AB"))
    assert web.capped and out is not None and out[0].signals == []
    assert counts.get("search.free_cap_spent") == 1


def test_the_agent_loop_sends_the_cap_carried_on_its_search_options():
    from phiuto.llm import ToolSpec
    from phiuto.schemas import PersonMentionsOut
    sent: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200, json=_response(sent[-1]["model"], json.dumps({"mentions": []})))

    async def fetch_page(args: dict) -> str:
        return "nothing"
    spec = ToolSpec("fetch_page", "Open a page", {"type": "object", "additionalProperties": False, "required": ["url"],
                                                    "properties": {"url": {"type": "string"}}}, fetch_page)
    llm = OpenAILLM(Settings(openai_api_key="sk-test"), budget_eur=1.0,
                    http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    asyncio.run(llm.agent("people.explore", "sys", "user", PersonMentionsOut, tools=[spec],
                          options=SearchOptions(country="SE", max_tool_calls=2), max_rounds=1))
    assert sent[0]["max_tool_calls"] == 2
