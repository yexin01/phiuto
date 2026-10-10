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


def test_a_hostile_image_alt_does_not_stall_the_page_parser():
    # the logo-suffix pattern was quadratic on a long run of separators (40k dashes ~ 8 s) and a page may be 2.5 MB;
    # the attribute is now bounded before any regex runs, measured on the path production takes (the parser)
    from phiuto import htmltext

    for hostile in ("-" * 400_000, ":" * 400_000, "Acme " + "- " * 200_000 + "logo"):
        page = f"<html><body><main><img alt='{hostile}'><img title='{hostile}'></main></body></html>"
        assert _seconds(lambda: htmltext.extract(page, "https://example.test/")) < 1.0


def test_an_honest_logo_alt_still_yields_the_company_name():
    from phiuto import htmltext

    page = "<html><body><main><img alt='Acme AB logo'><img alt='Logo of Beta AB'></main></body></html>"
    names = htmltext.extract(page, "https://example.test/").logo_names
    assert "Acme AB" in names and "Beta AB" in names


# what htmltext stripped a logo's alt text with before it was made linear — the oracle for the parity test below
_OLD_LOGO = re.compile(r"(?i)[\s\-–—:]*\b(logo|logotype|logotyp)\s*$|^(logo|logotype|logotyp)\s+(of|for|för)\s+")


def test_a_page_of_image_alts_each_just_under_the_bound_does_not_stall_the_page_parser():
    # the bound was per attribute (240 characters) and the suffix pattern still quadratic below it: a 2.5 MB page of
    # maximal alts cost 4-7 s of parser CPU in the shared executor (review 2026-10-06). Every alt length up to that old
    # bound, so whatever the bound is now the longest alt it lets through is measured, on the path production takes —
    # against the same page with a letter where each separator was, which no backtracking can make slow
    from phiuto import htmltext

    def parse(alt: str) -> float:
        tag = f"<img alt='{alt}'>"
        page = "<html><body><main>" + tag * (2_500_000 // len(tag)) + "</main></body></html>"
        return _seconds(lambda: htmltext.extract(page, "https://example.test/"))

    for unit in ("-", ":", "- "):
        for length in (60, 84, 120, 240):
            hostile, control = parse((unit * length)[:length]), parse((unit.replace(unit[0], "x") * length)[:length])
            assert hostile < 2.0 and hostile < 2 * control + 0.25, (unit, length, hostile, control)


def test_the_logo_strip_still_strips_exactly_what_it_did():
    from phiuto import htmltext

    rng = random.Random(20261006)
    alphabet = ["logo", "Logo", "LOGOTYPE", "logotyp", "Logotype", " ", "  ", "\t", "-", "–", "—", ":", "of", "for", "för",
                "Acme", "AB", "x", ".", "_", "7", "é", "&"]
    for _ in range(6_000):
        text = htmltext._squash("".join(rng.choice(alphabet) for _ in range(rng.randint(0, 12))))
        assert htmltext._without_logo_words(text) == _OLD_LOGO.sub("", text), repr(text)
