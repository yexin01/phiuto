"""A harness that drives the real ``Engine._process_wave`` — its semaphore, its admission gate, its handlers — with
scripted companies, so concurrency and fault scenarios can be run hundreds of times in seconds, offline, with no
timing in them (docs/PIPELINE-STEP-3-4-DISCOVER-SPINE.md §6.5).

What is scripted is only what a company DOES between the engine's seams: how many times it yields to the loop, whether
it is rejected, whether its owner is found, whether something raises. What is real is everything the change touches:
``_process_wave``, ``_Held``, ``RankedGate``, ``Engine._signals`` and the handlers for budget, clock and key failures."""
from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

from phiuto import engine as engine_module
from phiuto.config import Settings
from phiuto.engine import Engine, _CURRENT_HELD, _FindState
from phiuto.llm import BudgetExceeded, LLMUnavailable, OutOfTime
from phiuto.models import Company, Confidence, GoalSpec, Lead, Person, Rejected
from phiuto.seed import Exclusions


@dataclass
class Script:
    """One company's behaviour. ``steps``: loop turns spent in each stage."""
    reject: bool = False
    owner: bool = True
    route: bool = True
    fit: str = "fit"
    fail: str = ""                    # "", "budget", "clock", "fatal", "error", "after_gate_error"
    steps: tuple[int, int, int] = (1, 1, 1)
    prior: float = 0.5


@dataclass
class World:
    n: int
    scripts: dict[str, Script]
    settings: Settings
    state: _FindState = None            # type: ignore[assignment]
    entered_deep: list[str] = field(default_factory=list)
    admitted_uncounted: int = 0
    events: list[tuple] = field(default_factory=list)


async def _turns(count: int) -> None:
    for _ in range(count):
        await asyncio.sleep(0)


def random_scripts(rng: random.Random, domains: list[str], *, p_reject=0.2, p_owner=0.6, p_route=0.5,
                   faults: dict[str, float] | None = None) -> dict[str, Script]:
    faults = faults or {}
    out: dict[str, Script] = {}
    for domain in domains:
        roll, fail = rng.random(), ""
        for kind, probability in faults.items():
            if roll < probability:
                fail = kind
                break
            roll -= probability
        out[domain] = Script(reject=rng.random() < p_reject, owner=rng.random() < p_owner,
                             route=rng.random() < p_route, fit=rng.choice(["fit", "fit", "uncertain"]), fail=fail,
                             steps=(rng.randint(0, 4), rng.randint(0, 4), rng.randint(0, 4)),
                             prior=rng.random())
    return out


def build(n: int, scripts: dict[str, Script], *, concurrency=6, slack=1, people=True,
          **flags: Any) -> tuple[Engine, World, list[Company]]:
    settings = Settings(offline=True, company_concurrency=concurrency, deep_slack=slack, **flags)
    engine = Engine.__new__(Engine)             # the wave needs only settings; no store, no handles
    engine.s = settings
    goal = GoalSpec(statement="x", n_leads=n, geographies=["Sweden"], criteria=[], persona=[])
    world = World(n=n, scripts=scripts, settings=settings)
    world.state = _FindState(goal=goal, model=None, rejected=[], people=people)       # type: ignore[arg-type]
    queue = []
    for domain in scripts:
        company = Company(id=domain, name=domain.split(".")[0].title(), domain=domain, website=f"https://{domain}")
        company._prior = scripts[domain].prior
        queue.append(company)

    async def process_company(self, ctx, state, excl, company):
        script, held = world.scripts[company.domain], _CURRENT_HELD.get()
        await _turns(script.steps[0])
        if script.fail == "error":
            raise RuntimeError("scripted failure")
        state.saw_assessed(company)
        held.assessed = True
        if script.reject:
            return Rejected(company_name=company.name, domain=company.domain, reason_code="failed_hard_criterion",
                            reason="scripted", stage="criteria")
        owner = Person(id="p", name="Scripted Person", title="CEO", seniority="executive") if script.owner else None
        assessed = SimpleNamespace(fit=script.fit, company=company)
        if owner is not None and script.route:
            owner.contact_route = SimpleNamespace()           # only its presence is read
        await _turns(script.steps[1])
        research = await self._signals(ctx, state, assessed, owner, held)
        if research is None:
            return Rejected(company_name=company.name, domain=company.domain, reason_code="not_attempted",
                            stage="queue", reason=f"Not researched further — {self._why_not(ctx, state)}.")
        if state.people:
            state.named += int(owner is not None)           # counted before the slot is given back, as in the engine
        await _turns(script.steps[2])
        if script.fail == "after_gate_error":
            raise RuntimeError("scripted failure after the gate")
        if owner is None:
            world.admitted_uncounted += 1
        # a run that names nobody counts the fitting company once it is DELIVERED (state.counted reads the leads)
        status = "company_only" if not state.people or owner is None else "qualifying"
        return Lead(id=company.id, status=status, company=company, person=owner if state.people else None,
                    confidence=Confidence())

    async def company_signals(ctx, goal, model, assessed, extra_pages=None):
        await _turns(world.scripts[assessed.company.domain].steps[1])
        return "partial"

    async def finish(ctx, goal, model, assessed, owner, partial):
        script = world.scripts[assessed.company.domain]
        world.entered_deep.append(assessed.company.domain)
        await _turns(script.steps[2])
        if script.fail == "budget":
            raise BudgetExceeded("scripted")
        if script.fail == "clock":
            raise OutOfTime("scripted")
        if script.fail == "fatal":
            raise LLMUnavailable("scripted", fatal=True)
        return "research"

    async def find_signals(ctx, goal, model, assessed, owner, extra_pages=None):
        return await finish(ctx, goal, model, assessed, owner, await company_signals(ctx, goal, model, assessed))

    world.patches = (process_company, company_signals, finish, find_signals)       # type: ignore[attr-defined]
    return engine, world, queue


class _Ctx:
    """The few things the wave reads of a run: a clock that can run out, and a ledger that collects events."""

    cancelled = False
    max_minutes = 20.0
    elapsed = 0.0
    moderation = None
    time_left = 1200.0

    def __init__(self, out_of_time=lambda: False) -> None:
        self._out = out_of_time
        self.events: list[tuple] = []
        self.llm = SimpleNamespace(meter=SimpleNamespace(exhausted=False))
        self.untrusted = SimpleNamespace(withheld=0)

    @property
    def out_of_time(self) -> bool:
        return bool(self._out())

    def emit(self, kind, message, **data) -> None:
        self.events.append((kind, message, data))


def make_ctx(out_of_time=lambda: False) -> Any:
    return _Ctx(out_of_time)


async def run_wave(engine: Engine, world: World, queue: list[Company], ctx: Any = None, *, timeout=30.0) -> Any:
    """Run one wave of the real ``_process_wave`` against the scripted companies; a deadlock is a timeout, never a hang."""
    ctx = ctx or make_ctx()
    before = asyncio.all_tasks()
    process_company, company_signals, finish, find_signals = world.patches            # type: ignore[attr-defined]
    original = (Engine._process_company, engine_module.find_company_signals, engine_module.finish_signals,
                Engine._snapshot, engine_module.find_signals)
    Engine._process_company = process_company                            # type: ignore[assignment]
    engine_module.find_company_signals = company_signals                 # type: ignore[assignment]
    engine_module.finish_signals = finish                                # type: ignore[assignment]
    engine_module.find_signals = find_signals                            # type: ignore[assignment]
    Engine._snapshot = lambda self, ctx, state, **kw: None               # type: ignore[assignment]
    try:
        async with asyncio.timeout(timeout):
            await engine._process_wave(ctx, world.state, Exclusions(world.state.goal), queue)
        await asyncio.sleep(0)
        leftover = [t for t in asyncio.all_tasks() if t is not asyncio.current_task() and t not in before]
        assert not leftover, f"{len(leftover)} task(s) outlived the wave"                                  # I3
    finally:
        (Engine._process_company, engine_module.find_company_signals, engine_module.finish_signals,
         Engine._snapshot, engine_module.find_signals) = original
    return ctx


def assert_invariants(world: World, queue: list[Company], *, expect_goal_cap: bool = True, ctx: Any = None) -> None:
    """The master invariants (§6.2): conservation, no leak, the cap on what counts, no refusal while the goal is open."""
    state = world.state
    delivered = [lead.company.domain for lead in state.leads]
    turned_away = [r.domain for r in state.rejected]
    everyone = delivered + turned_away + [None] * state.left_out
    assert len(everyone) == len(queue), f"{len(everyone)} outcomes for {len(queue)} candidates"       # I1: exactly once…
    assert len(set(delivered + turned_away)) == len(delivered + turned_away), "a candidate ended twice"
    assert set(delivered + turned_away) == {c.domain for c in queue}                                  # …and every one
    assert state.gate is None
    if expect_goal_cap:
        assert state.counted <= world.n + world.settings.deep_slack, (state.counted, world.n)         # I4
    refused = [r for r in state.rejected if r.stage == "queue" and "Not researched further" in r.reason]
    if refused:                                                   # nothing is refused while the goal is open and all is well
        assert (state.counted >= world.n or state.budget_hit or state.time_hit or state.fatal is not None
                or (ctx is not None and ctx.out_of_time))
