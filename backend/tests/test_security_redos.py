"""Regexes that run over text a stranger's web page (or a model steered by one) wrote must be linear.

Everything here runs on the one event loop every client shares, so a pattern that backtracks costs all of
them, not just the run that fetched the page. Each test measures the pathological input on the path
production takes, not the pattern in isolation only, and the parity test pins that the linear form splits
exactly where the old one did on the inputs the old one could finish.
"""

import random
import re
import time

from scrapling.parser import Selector

from phiuto import dom

# what dom._SPLIT was before it was made linear — kept here as the oracle for the parity test
_OLD_SPLIT = re.compile(r"\s+[—–|•]\s+|\s+-\s+|\n")
TITLE = re.compile(r"\b(vd|cfo|ceo|\w*chef|head of|manager|director)\b", re.I)


def _seconds(fn) -> float:
    started = time.perf_counter()
    fn()
    return time.perf_counter() - started


def test_the_card_splitter_is_linear_on_a_long_run_of_whitespace():
    # the old pattern re-scanned the rest of a run from every position inside it: 32,000 spaces cost ~15 s
    hostile = "x" + " " * 32_000 + "y"
    assert _seconds(lambda: dom._SPLIT.split(hostile)) < 1.0


def test_a_hostile_team_page_does_not_stall_card_extraction():
    # the page sits under fetch_max_bytes (2.5 MB), so the gateway lets it through: one text node with
    # a long run of spaces inside a card that also holds a real title and a real name
    page = ("<html><body><main><div class=grid>"
            f"<div class=card><p>VD</p><p>Anna Andersson</p><p>x{' ' * 20_000}y</p></div>"
            "<div class=card><p>CFO</p><p>Olle Provsson</p></div>"
            "</div></main></body></html>")
    assert _seconds(lambda: dom.people_cards(page, "https://acme.example/team", TITLE)) < 2.0


def test_a_card_longer_than_a_card_can_be_is_not_read():
    # a person's card is a name, a title and a line or two. A text node this long is a section, and
    # every pattern downstream is spared it
    element = Selector("<div><p>Anna Andersson</p><p>" + "word " * 2_000 + "</p></div>").css("div")[0]
    assert dom._fragments(element) == []


def test_the_splitter_still_splits_exactly_where_it_did():
    rng = random.Random(20260928)
    alphabet = ["a", "b", "VD", " ", "  ", "\n", "\t", "-", "—", "–", "|", "•", ",", " "]
    for _ in range(4_000):
        text = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 24)))
        assert dom._SPLIT.split(text) == _OLD_SPLIT.split(text), repr(text)
