"""phiuto.sources — the cost ladder's one answer to "may this company be researched for free, or must it be bought?"."""

from types import SimpleNamespace

import pytest

from phiuto import discover, research, sources
from phiuto.sources import Sources
from phiuto.websearch import RunSearch


class _Backend:
    async def search(self, query, **_):
        return []


def _web(*, used: int = 0, cap: int = 5, broken: bool = False) -> RunSearch:
    web = RunSearch(_Backend(), cap=cap)
    web.used = used
    if broken:
        web._consecutive = 3               # the circuit is open: down, not spent
    return web


@pytest.mark.parametrize("paid_search, web, free, paid_ok", [
    ("fallback", None, False, True),                        # no free tier: the client's search is the ladder's next rung
    ("fallback", "open", True, True),                       # a free tier answers: the paid one is not attached
    ("fallback", "spent", False, False),                    # the cap is used up: an answer ("nothing more"), not an outage
    ("fallback", "broken", False, True),                    # the tier is down: ADR-0010 still lets that fall back
    ("always", "open", False, True),                        # "always": the metered search everywhere, the free tier only adds candidates
    ("always", "spent", False, True),
    ("never", None, False, False),
    ("never", "open", True, False),
    ("never", "spent", False, False),
])
def test_the_ladders_answer_for_one_company(paid_search, web, free, paid_ok):
    made = {"open": lambda: _web(), "spent": lambda: _web(used=5), "broken": lambda: _web(broken=True), None: lambda: None}[web]()
    got_free, got_paid = Sources(web=made, paid_search=paid_search).company_search()
    assert (got_free is not None, got_paid) == (free, paid_ok)
    assert got_free is None or got_free is made


@pytest.mark.parametrize("paid_search", ["fallback", "always", "never"])
@pytest.mark.parametrize("web", [None, "open", "spent", "broken"])
def test_it_agrees_with_the_derivation_the_playbook_still_makes(paid_search, web):
    """research.free_cap_spent, and the ``paid`` strategy._specialist_tools derives: until it adopts company_search it
    may not disagree with it. people.explore_for_person adopted it (Q1 REVISION 4), so its half of this pin is gone."""
    made = {"open": _web(), "spent": _web(used=5), "broken": _web(broken=True), None: None}[web]
    src = Sources(web=made, paid_search=paid_search)
    ctx = SimpleNamespace(sources=src)
    assert src.free_cap_spent is research.free_cap_spent(ctx)
    free, paid_ok = src.company_search()
    playbook_paid = free is None and src.paid_allowed and not research.free_cap_spent(ctx)     # strategy.py
    assert (free is None and paid_ok) == playbook_paid


def test_the_old_locations_still_name_the_same_objects():
    """Moved 2026-09-29; queued briefs cite discover.*, so the names stay until 2026-10-13."""
    assert discover.Sources is sources.Sources and discover.make_sources is sources.make_sources
    assert discover.PaidSearch is sources.PaidSearch


def test_context_no_longer_reaches_into_discover_for_a_type():
    import inspect

    from phiuto import context
    assert "from .discover" not in inspect.getsource(context)
