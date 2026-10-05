"""The funnel counters the supply and source feedback read (docs/PIPELINE-STEP-3-4-DISCOVER-SPINE.md D0c)."""
from phiuto.engine import _FindState
from phiuto.models import Company, Confidence, GoalSpec, Lead, Person


def _state(people=True):
    goal = GoalSpec(statement="x", n_leads=3, geographies=["Sweden"], criteria=[], persona=[])
    return _FindState(goal=goal, model=None, rejected=[], people=people)       # type: ignore[arg-type]


def _lead(origin="search", *, person=False, status="qualifying"):
    company = Company(id="c", name="A AB", domain="a.se", website="https://a.se", origin=origin)
    owner = Person(id="p", name="Test Person", title="CEO", seniority="executive") if person else None
    return Lead(id="l", company=company, person=owner, status=status, confidence=Confidence())


def test_assessed_and_counted_are_kept_by_origin():
    state = _state()
    for origin in ("search", "search", "lookalike"):
        state.saw_assessed(Company(id="c", name="A", domain="a.se", website="https://a.se", origin=origin))
    assert state.assessed == 3 and state.origin_assessed == {"search": 2, "lookalike": 1}
    assert state.saw_lead(_lead("search", person=True)) is True
    assert state.saw_lead(_lead("lookalike", person=False, status="company_only")) is False   # no owner: not counted
    assert state.origin_counted == {"search": 1}


def test_a_run_that_names_nobody_counts_the_fitting_company():
    state = _state(people=False)
    assert state.saw_lead(_lead(status="company_only")) is True
    assert state.saw_lead(_lead(status="undecidable")) is False


def test_find_signals_is_the_two_parts_in_order(monkeypatch):
    """The split (D0a) is behaviour-preserving: the wrapper runs the company part, then the news part with its result."""
    import asyncio
    from phiuto import signals

    calls: list[tuple] = []

    async def company(ctx, goal, model, assessed, extra_pages=None):
        calls.append(("company", extra_pages))
        return "partial"

    async def finish(ctx, goal, model, assessed, owner, partial):
        calls.append(("finish", owner, partial))
        return "done"

    monkeypatch.setattr(signals, "find_company_signals", company)
    monkeypatch.setattr(signals, "finish_signals", finish)
    assert asyncio.run(signals.find_signals(None, None, None, None, "owner", ["page"])) == "done"
    assert calls == [("company", ["page"]), ("finish", "owner", "partial")]


# ── D3: the candidate prior and the order of a wave's queue ─────────────────────────────────────────────────────────
from phiuto.priors import STRONG, clamp01, consensus_prior, deep_priority, prior_of, queue_key   # noqa: E402

_ORIGINS = {"seller_list": 0, "signal_first": 1, "lookalike": 2, "register": 2, "directory": 3, "search": 3}


def _company(origin="search", prior=None):
    company = Company(id="c", name="A AB", domain="a.se", website="https://a.se", origin=origin)
    if prior is not None:
        company._prior = prior
    return company


def test_the_queue_is_ordered_by_origin_then_by_the_likelier_fit():
    queue = [_company("search", 0.55), _company("lookalike", 0.2), _company("search", 0.95), _company("seller_list"),
             _company("search", 0.7)]
    ordered = sorted(queue, key=lambda c: queue_key(c, _ORIGINS))
    assert [(c.origin, prior_of(c)) for c in ordered] == [
        ("seller_list", 1.0), ("lookalike", 0.2), ("search", 0.95), ("search", 0.7), ("search", 0.55)]
    assert sorted(ordered, key=lambda c: queue_key(c, _ORIGINS)) == ordered           # stable
    assert len(ordered) == len(queue)                                                  # nothing lost


def test_a_prior_that_cannot_be_read_ranks_as_the_middle_and_nothing_raises():
    for bad in (float("nan"), float("inf"), -float("inf"), None):
        assert clamp01(bad) == 0.5                                                      # type: ignore[arg-type]
    assert prior_of(_company("register")) == 0.9 and prior_of(_company("search")) == 0.5


def test_consensus_raises_a_prior_up_to_one_and_never_below_the_middle():
    assert consensus_prior(0.0, 3, 60) == 0.5 and consensus_prior(-1, 3, 60) == 0.5
    assert consensus_prior(3 / 61, 3, 60) == 1.0 and consensus_prior(99.0, 3, 60) == 1.0
    assert 0.5 < consensus_prior(1 / 61, 3, 60) < 1.0 and consensus_prior(1.0, 0, 60) == 0.5


def test_a_wave_of_five_thousand_candidates_sorts_at_once():
    import time
    queue = [_company(["search", "lookalike", "directory"][i % 3], (i % 100) / 100) for i in range(5000)]
    started = time.perf_counter()
    ordered = sorted(queue, key=lambda c: queue_key(c, _ORIGINS))
    assert time.perf_counter() - started < 1.0 and len(ordered) == 5000


def test_a_company_deserves_the_dear_stage_by_fit_then_owner_then_route_then_prior():
    top = deep_priority("fit", True, 0.5, people=True, has_route=True)
    unreachable = deep_priority("fit", True, 0.5, people=True, has_route=False)
    nobody = deep_priority("fit", False, 0.5, people=True)
    uncertain = deep_priority("uncertain", True, 0.5, people=True, has_route=True)
    assert top > unreachable > nobody and top > uncertain
    assert top >= STRONG > unreachable                    # only a reachable named fit never waits for stronger ones
    assert deep_priority("fit", True, 0.9, people=True, has_route=True) > top
    assert deep_priority("fit", False, 0.5, people=False) == top   # a run that names nobody has no owner to miss


def test_a_companys_cap_does_not_run_while_it_waits_for_a_slot_and_resumes_with_what_was_left():
    import asyncio
    from phiuto.engine import _Held

    async def main():
        loop = asyncio.get_running_loop()
        cap = asyncio.timeout(0.3)
        held = _Held(cap=cap, run_deadline=loop.time() + 5)
        try:
            async with cap:
                await asyncio.sleep(0.05)
                remaining = held.stretch()
                assert 0.2 < remaining <= 0.26
                await asyncio.sleep(0.45)                    # longer than the whole cap: it did not run
                held.restore(remaining)
                assert not cap.expired()
                await asyncio.sleep(0.5)                     # now it runs again, and ends the company
        except TimeoutError:
            return "timed out after the wait"
        return "never timed out"
    assert asyncio.run(main()) == "timed out after the wait"


def test_a_cap_is_never_pushed_past_the_runs_own_deadline():
    import asyncio
    from phiuto.engine import _Held

    async def main():
        loop = asyncio.get_running_loop()
        cap = asyncio.timeout(1.0)
        held = _Held(cap=cap, run_deadline=loop.time() + 0.2)
        async with cap:
            held.stretch()
            assert cap.when() <= loop.time() + 0.21
            held.restore(10.0)
            assert cap.when() <= held.run_deadline + 1e-3
    asyncio.run(main())
