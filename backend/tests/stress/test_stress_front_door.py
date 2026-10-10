"""The knowledge front door under hostile questions and malformed data: ``retrieval`` (BM25), ``closed`` (the action
check, the closed answers), ``static.Knowledge.static_answer`` and the two loaders (K0).

Rules: ST-01 (a query four times its cap, and a question 250 times its cap, cost what the cap costs: the cut comes
first, PY-15), ST-03
(the stemmer keeps a prefix; a search is ranked, bounded and independent of corpus order; a static answer is closed
only when short, not an action and not Swedish, and its frame passes the projector; a loader fed a mutated file raises
only ``KnowledgeDataError`` with a closed code and never quotes the text, PY-06, DATA-01), ST-04 (the stemmer is
linear in one token). Review A3's stress candidates, without its subprocess and timing tests in the unit files (TEST-01).
"""

from __future__ import annotations

import copy
import json
from typing import Any

import pytest

from phiuto.agent import wire
from phiuto.knowledge import Knowledge, closed, handbook, retrieval
from phiuto.knowledge.closed import ACTION_WINDOW, ACTION_WORDS, SHORT_MAX_TOKENS, is_action_request, token_count
from phiuto.knowledge.handbook import DATA_ERROR_CODES, KnowledgeDataError
from phiuto.knowledge.retrieval import MIN_STEM, QUERY_MAX_CHARS, STOP, Doc, Index
from tests.stress.fuzz import LINEAR_RATIO_MAX, Fuzz, cpu_pair, cpu_ratio, scaled
from tests.test_public_mode import public_config

CAP_RATIO_MAX = 1.5               # [S] work past a cap is never read, so 4x the input past it costs about the same
LETTERS = "abcdefghijklmnopqrstuvwxyz" + "".join(map(chr, (0xE5, 0xE4, 0xF6, 0xE9, 0xFC, 0xF8, 0xE6)))
NOISE = ("about", "pricing", "today", "leads", "scout", "brief", "evidence", "market", "sweden", "export")
SENTINEL = "QQsentinelQQ"


def _knowledge() -> Knowledge:
    return Knowledge(public_config(), chat_buffer_minutes=5, include_draft=True)


def test_the_stemmer_and_the_tokeniser_keep_their_shape_on_hostile_words() -> None:
    stream = Fuzz("stem")
    for i in range(scaled(3_000)):
        word = "".join(stream.pick(LETTERS) for _ in range(stream.rng.randint(1, 16)))
        stemmed = retrieval.stem(word)
        stream.check(word.startswith(stemmed) and len(stemmed) >= min(len(word), MIN_STEM), i, word, "stem shape")
        text = stream.text(200)
        terms = retrieval.tokens(text)
        stream.check(all(len(t) > 1 and t not in STOP for t in terms), i, text, "a stop word or a one-letter term")
        stream.check(len(terms) <= len(retrieval.raw_tokens(text)), i, text, "more terms than words")


def test_the_stemmer_is_linear_in_the_length_of_one_token() -> None:
    assert cpu_ratio(retrieval.stem, lambda n: "s" * n, 20_000) < LINEAR_RATIO_MAX


def test_search_is_ranked_bounded_and_independent_of_the_order_of_the_corpus() -> None:
    entries = [e for e in _knowledge().handbook.entries if e.text_en]
    docs = [Doc(e.id, e.title, e.topics, e.text_en) for e in entries]
    forward, backward = Index(docs), Index(list(reversed(docs)))
    stream = Fuzz("search")
    for i in range(scaled(600)):
        body = stream.pick(docs).body.split()
        start = stream.rng.randrange(len(body))
        query = stream.text(200) if stream.rng.random() < 0.4 else " ".join(body[start:start + stream.rng.randint(1, 12)])
        limit = stream.rng.randint(0, 6)
        hits = forward.search(query, limit=limit)
        scores = [h.score for h in hits]
        stream.check(len(hits) <= limit and scores == sorted(scores, reverse=True), i, query, "not ranked or over the limit")
        stream.check(len({h.id for h in hits}) == len(hits) and all(0.0 <= h.coverage < 1.0 for h in hits), i, query, "ids or coverage")
        full = {(h.id, round(h.score, 9)) for h in forward.search(query, limit=len(docs))}
        stream.check(full == {(h.id, round(h.score, 9)) for h in backward.search(query, limit=len(docs))}, i, query, "order dependent")


def _words_query(n: int) -> str:
    stream = Fuzz("query_ratio", seed=11)
    return " ".join("".join(stream.pick(LETTERS[:26]) for _ in range(7)) for _ in range(n // 8 + 1))[:n]


def test_a_query_four_times_its_cap_costs_what_the_cap_costs() -> None:
    """Seen red 2026-10-09 (scratch copy; mutant: ``search`` tokenises ``query`` instead of ``query[:QUERY_MAX_CHARS]``)."""
    index = _knowledge().handbook.index
    assert cpu_ratio(lambda q: index.search(q), _words_query, QUERY_MAX_CHARS) < CAP_RATIO_MAX


def _obfuscate(stream: Fuzz, word: str) -> str:
    """``word`` with an unseen character inside it, as a visitor might paste it."""
    cut = stream.rng.randint(0, len(word))
    return word[:cut] + chr(stream.pick((0x200B, 0x200D, 0x2060, 0xFEFF, 0x202E, 0xE0041))) + word[cut:]


def test_the_action_check_reads_exactly_the_first_five_words_however_they_are_obfuscated() -> None:
    stream = Fuzz("action_window")
    for i in range(scaled(800)):
        verb = stream.pick(sorted(ACTION_WORDS))
        before = [stream.pick(NOISE) for _ in range(stream.rng.randint(0, ACTION_WINDOW + 2))]
        words = [_obfuscate(stream, w) if stream.rng.random() < 0.3 else w for w in [*before, verb, "the", "leads"]]
        question = " ".join(words)
        stream.check(is_action_request(question) == (len(before) < ACTION_WINDOW), i, question, "the five-word window")


def test_a_static_answer_is_closed_only_when_short_not_an_action_and_not_swedish() -> None:
    knowledge, stream = _knowledge(), Fuzz("static_answer")
    for i in range(scaled(400)):
        question = stream.text(stream.pick((30, 120, 4_200))) if stream.rng.random() < 0.6 else " ".join(
            stream.pick(NOISE + ("what", "is", "how", "do", "i", "phiuto", "a", "cost", "key")) for _ in range(stream.rng.randint(1, 30)))
        lang = stream.pick(("", "en", "sv", "SV", "de"))
        got = knowledge.static_answer(question, lang)
        stream.check(got == knowledge.static_answer(question, lang), i, question, "not deterministic")
        if got is None:
            continue
        stream.check(not got.closed or token_count(question) <= SHORT_MAX_TOKENS, i, question, "a long question was closed")
        if got.kind == "handbook" and got.closed:
            stream.check(not is_action_request(question) and lang != "sv", i, question, "an action or Swedish question was closed")
        stream.check(wire.project_frame({"seq": 1, **wire.answer_frame(got.to_wire())}) is not None, i, question, "frame refused")


def test_a_question_far_past_its_cap_costs_no_more_than_one_at_the_cap() -> None:
    """A megabyte question against one of 4,000 characters: closed.match and the search have caps of their own, so only
    a question far past the cap shows whether ``static_answer`` refuses it before normalising it.
    Seen red 2026-10-09 (scratch copy; mutant: ``static_answer`` without its ``len(question) > QUESTION_MAX_CHARS`` clause)."""
    knowledge, at_cap = _knowledge(), _words_query(closed.QUESTION_MAX_CHARS)
    assert cpu_pair(knowledge.static_answer, at_cap, (at_cap + " ") * 250) < CAP_RATIO_MAX


def _shipped(path: Any) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _mutate_row(stream: Fuzz, doc: dict[str, Any], rows: str) -> dict[str, Any]:
    """``doc`` with one field of one row (or, one time in ten, the top level) removed, replaced or added."""
    doc = copy.deepcopy(doc)
    node = doc if stream.rng.random() < 0.1 or not doc[rows] else stream.pick(doc[rows])
    roll = stream.rng.random()
    key = stream.pick(sorted(node))
    if roll < 0.2:
        node.pop(key)
    elif roll < 0.35:
        node[stream.key()] = stream.json_value(2, 3)
    elif roll < 0.5:
        node[key] = [node[key]] * stream.rng.randint(0, 40)
    elif roll < 0.6 and isinstance(node[key], str):
        node[key] = node[key] + stream.pick((" {nope}", "}", " **bold**", " https://x.example.invalid", "  two  spaces", "\n# head"))
    else:
        node[key] = stream.json_value(2, 4)
    return doc


@pytest.mark.parametrize(("name", "path", "rows", "parse"), [
    ("handbook", handbook.HANDBOOK_PATH, "entries", lambda raw, values: handbook.parse(raw, values)),
    ("closed", closed.CLOSED_PATH, "intents", lambda raw, values: closed.parse(raw, values)),
], ids=["handbook", "closed"])
def test_a_loader_fed_a_mutated_file_raises_only_its_typed_error(name: str, path: Any, rows: str, parse: Any) -> None:
    """Seen red 2026-10-09 (scratch copy; mutant: ``_topics`` without its ``not isinstance(raw, list)`` clause)."""
    doc, values = _shipped(path), handbook.placeholder_values(public_config(), 5)
    stream = Fuzz(f"loader_{name}")
    codes: set[str] = set()
    for i in range(scaled(600)):
        mutated = _mutate_row(stream, doc, rows)
        try:
            parse(mutated, values)
        except KnowledgeDataError as error:
            stream.check(error.code in DATA_ERROR_CODES, i, mutated, "a code outside the closed list")
            codes.add(error.code)
    assert len(codes) >= 5, codes                                  # the mutations reached the field rules, not only the shape


def test_a_loader_error_never_quotes_the_text_it_refused() -> None:
    doc, values = _shipped(handbook.HANDBOOK_PATH), handbook.placeholder_values(public_config(), 5)
    stream = Fuzz("loader_sentinel")
    for i in range(scaled(400)):
        mutated = copy.deepcopy(doc)
        entry = stream.pick(mutated["entries"])
        field = stream.pick(("title", "text_en", "stale_if", "id", "reviewed_on"))
        entry[field] = stream.pick((SENTINEL, SENTINEL + " https://x.example.invalid", "**" + SENTINEL, SENTINEL * 100, "  " + SENTINEL))
        try:
            handbook.parse(mutated, values)
        except KnowledgeDataError as error:
            stream.check(SENTINEL.casefold() not in str(error).casefold(), i, field, "the message quoted the text")
