"""Small defects seen while the first-wave fixes were made."""

from __future__ import annotations

from types import SimpleNamespace

from phiuto import searchapis
from phiuto.llm import OpenAILLM
from phiuto.websearch import Searxng

BROKEN = "http://[2"          # urlparse refuses it: an IPv6 bracket that never closes
GOOD = "https://acme.se/about"


def test_one_unreadable_address_costs_that_row_and_not_the_searxng_answer():
    search = Searxng("http://localhost:8888", user_agent="test")
    found = search._parse({"results": [{"url": BROKEN, "title": "broken"}, {"url": GOOD, "title": "Acme"}]}, 10)
    assert [r.url for r in found] == [GOOD]


def test_one_unreadable_address_costs_that_row_and_not_a_keyed_providers_answer():
    rows = [(BROKEN, "broken", "", ""), (GOOD, "Acme", "", "")]
    found = searchapis._results("linkup", rows, 10, False, frozenset())
    assert [r.url for r in found] == [GOOD]


def test_an_unreadable_address_the_model_search_reports_is_dropped_and_never_an_empty_hit():
    cited = SimpleNamespace(type="url_citation", url=BROKEN, title="broken")
    message = SimpleNamespace(type="message", content=[SimpleNamespace(annotations=[cited])])
    call = SimpleNamespace(type="web_search_call", action=SimpleNamespace(
        sources=[SimpleNamespace(url=BROKEN), SimpleNamespace(url=GOOD)], url=BROKEN))
    hits = OpenAILLM._hits(SimpleNamespace(output=[message, call]))
    assert [h.url for h in hits] == [GOOD]
