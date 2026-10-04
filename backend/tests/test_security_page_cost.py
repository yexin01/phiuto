"""The work of reading people's cards off a page is bounded, whatever the page.

`find_similar` walks the whole document. It used to run once per job title found (up to 40), so a large team
page cost 40 full scans: measured 4.7 s of CPU for 0.5 MB on 2026-09-29, and far more at the 2.5 MB fetch cap,
on the event loop every visitor shares. A grid is now scanned once, and a page gets a fixed number of scans.
Counted, or compared as a ratio, never a wall-clock limit, so a test means the same on a fast laptop and a slow CI runner.
"""

import re
import string

import pytest
from scrapling.parser import Selector

from phiuto import dom

TITLE = re.compile(r"\b(vd|cfo|ceo|\w*chef|head of|manager|director)\b", re.I)


def _name(i: int) -> str:
    # letters only: a digit in a name fails dom._NAME, and the card is then never read at all
    s, i = "", i + 26 * 27
    while i:
        i, r = divmod(i, 26)
        s = string.ascii_lowercase[r] + s
    return "Anna " + s.capitalize()


def _card(i: int) -> str:
    return f'<div class="member"><h3>{_name(i)}</h3><p class="role">VD</p></div>'


@pytest.fixture
def scans(monkeypatch):
    calls: list[int] = []
    real = Selector.find_similar

    def counting(self, *args, **kwargs):
        calls.append(1)
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Selector, "find_similar", counting)
    return calls


def test_one_grid_is_scanned_once_however_many_titles_it_holds(scans):
    html = "<html><body><main><div class=grid>" + "".join(_card(i) for i in range(200)) + "</div></main></body></html>"
    cards = dom.people_cards(html, "https://acme.example/team", TITLE)
    assert len(cards) == 200          # the whole grid is still read
    assert len(scans) == 1            # ...from ONE scan, not one per title (it was 40)


def _seconds_for(cards: int) -> float:
    """Best of two: the page is parsed and read each time, and a busy machine only ever makes a run slower."""
    import time
    html = "<html><body><main><div class=grid>" + "".join(_card(i) for i in range(cards)) + "</div></main></body></html>"
    best = float("inf")
    for _ in range(2):
        started = time.perf_counter()
        dom.people_cards(html, "https://acme.example/team", TITLE)
        best = min(best, time.perf_counter() - started)
    return best


def test_one_huge_grid_at_the_fetch_cap_costs_in_proportion_to_its_size():
    # counting scans cannot see a quadratic step BETWEEN scans: the first version of this fix keyed nodes with
    # lxml getpath, which counts preceding siblings each call - 5.9 s for a 2.5 MB grid against 0.7 s linear.
    # A ratio between two sizes, not a wall-clock limit: it means the same on a busy machine, where a limit of
    # a few seconds failed once under load. 38,000 cards are 12.7x the work of 3,000 if the cost is linear,
    # and about 160x if it is quadratic; the line is between them.
    small, large = _seconds_for(3_000), _seconds_for(38_000)
    assert large < small * 40, f"{large:.2f}s for 38,000 cards against {small:.2f}s for 3,000"


def test_a_page_of_many_different_grids_gets_a_fixed_number_of_scans(scans):
    # each grid sits at its own depth, so no scan's similar set covers another grid's cards: the worst case
    grids = "".join("<section>" + "<div>" * k + "<div class=grid>" + "".join(_card(k * 100 + i) for i in range(5))
                    + "</div>" + "</div>" * k + "</section>" for k in range(40))
    dom.people_cards(f"<html><body><main>{grids}</main></body></html>", "https://acme.example/team", TITLE)
    assert len(scans) <= 4
