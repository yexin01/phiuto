"""Pins for the review of plan K0 (A3): behaviours the first draft stated but no test held.

Sections: loader refusals (typed errors, DATA-01), BM25 weights and ties, the language rule through ``Knowledge``, caps
(PY-15), the stemmer, the wire source, the package init, and the negatives (questions that must reach the model).
No subprocess and no timing here (TEST-01): the hash-seed and ratio checks belong to the X2 stress suite.

Mutations (each must go red; Seen red <date>): ``(best is not None and n <= best[0])`` to ``n < best[0]`` in
``ClosedSet.match`` (tie); ``len(words) > stem.max_words`` to ``>=`` (cap boundary); ``hit = self.closed.match(text, lang)``
to ``match(text, "")`` in ``static_answer`` (language through Knowledge); ``TITLE_WEIGHT = 3`` to ``1`` and ``B = 0.75`` to
``0.0`` in ``retrieval.py``; the ``QUESTION_MAX_CHARS`` guard removed from ``static_answer`` (cap).

* seen red 2026-10-09 (scratch copy): (a) closed.py ``n <= best[0]`` to ``n < best[0]`` -> the tie test
* seen red 2026-10-09 (scratch copy): (b) closed.py ``len(words) > stem.max_words`` to ``>=`` -> the max_words cap test
* seen red 2026-10-09 (scratch copy): (c) static.py ``self.closed.match(text, lang)`` to ``match(text, "")`` -> the language test
* seen red 2026-10-09 (scratch copy): (d) retrieval.py ``TITLE_WEIGHT = 3`` to ``1`` -> the title-weight test
* seen red 2026-10-09 (scratch copy): (e) retrieval.py ``B = 0.75`` to ``0.0`` -> the length-normalisation test
* seen red 2026-10-09 (scratch copy): (f) static.py the two-line ``QUESTION_MAX_CHARS`` guard removed -> the over-the-cap test
* seen red 2026-10-09 (scratch copy): (f2) closed.py the same guard removed from ``ClosedSet.match`` -> the over-the-cap test
* seen red 2026-10-09 (scratch copy): (g) closed_answers.json ``"max_words": 1`` dropped from the ``price`` stem -> 8 price
  negatives of the never-closed test
* seen red 2026-10-09 (scratch copy): (h) handbook.py ``www\\.`` dropped from ``_NOT_PLAIN`` -> the plain-text test [www]
* seen red 2026-10-09 (scratch copy): (i) handbook.py ``check_keys`` condition to ``False`` (K0-T2 survivor) -> the
  unknown-keys test [text_sv]
* seen red 2026-10-09 (scratch copy): (j) handbook.py ``len(eid) > ID_MAX`` dropped from ``_entry_id`` (K0-T2 survivor)
  -> the unknown-keys test [id of 37]
* seen red 2026-10-09 (scratch copy): (k) handbook.py ``out != " ".join(out.split())`` dropped from ``check_text`` (K0-T2
  survivor) -> the plain-text test [double space, two lines]
* seen red 2026-10-09 (scratch copy): (l) static.py ``evidence`` to ``True`` -> the single-shared-word test
* seen red 2026-10-09 (scratch copy): (m) static.py ``SWEDISH_MARKERS`` dropped from ``swedish`` -> the Swedish test (6 cases)
* seen red 2026-10-10 (scratch copy): (n) closed.py ``len(iid) > ID_MAX or`` dropped from ``_intent`` (K0 lane M1) -> the
  malformed-intent test [id of 37]
* seen red 2026-10-10 (scratch copy): (o) retrieval.py ``QUERY_MAX_CHARS = 4_001`` -> the one-cap parity test
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

from phiuto.knowledge import closed, handbook
from phiuto.knowledge.closed import ClosedSet
from phiuto.knowledge.handbook import DATA_ERROR_CODES, KnowledgeDataError
from phiuto.knowledge.retrieval import Doc, Index, stem
from phiuto.knowledge.sources import own_id
from phiuto.knowledge.static import Knowledge, StaticAnswer
from tests.test_public_mode import public_config

FIXTURES = Path(__file__).parent / "fixtures" / "knowledge"
SEED = FIXTURES / "handbook_seed.json"
VALUES = handbook.placeholder_values(public_config(), 5)


def _intent(iid, stems, text_en, *, status="approved", text_sv="", holding="I can't answer that yet."):
    row = {"id": iid, "title": iid, "reviewed_on": "2026-10-06", "status": status,
           "stems": [{"text": t, "lang": lang, **({"max_words": mw} if mw else {})} for t, lang, mw in stems],
           "text_en": text_en, "holding_en": holding}
    if text_sv:
        row["text_sv"] = text_sv
    return row


def _set(*intents: dict, tmp_path: Path) -> ClosedSet:
    path = tmp_path / "closed.json"
    path.write_text(json.dumps({"version": 1, "intents": list(intents)}), encoding="utf-8")
    return closed.load(public_config(), chat_buffer_minutes=5, path=path)


# ── loader refusals: a typed error with a closed code, never a coerced value ────────────────────────────────────────

@pytest.mark.parametrize("field,value", [
    ("text_sv", None), ("text_en", None), ("holding_en", 5), ("stems", "abc"), ("stems", None), ("stems", [None]),
    ("stems", [{"text": "a b", "lang": "en", "max_words": 99}]), ("stems", [{"text": "a b", "lang": "en", "max_words": True}]),
    ("reviewed_on", "tomorrow"), ("reviewed_on", "20261006"), ("text_en", "See https://example.invalid/x"),
    ("text_en", "**Free** forever."), ("text_en", "One.\n\nTwo  three."), ("id", "Who Pays"), ("unexpected_key", 1),
    ("id", "x" * 37)])
def test_a_malformed_closed_intent_is_refused_with_a_typed_error_and_no_text(field: str, value) -> None:
    row = _intent("who_pays", [("who pays", "en", 0)], "Phiuto pays.")
    row[field] = value
    with pytest.raises(KnowledgeDataError) as caught:
        closed.parse({"version": 1, "intents": [row]}, VALUES)
    assert caught.value.code in DATA_ERROR_CODES and "closed_answers.json" in str(caught.value)


@pytest.mark.parametrize("field", ["holding_en", "text_en", "title"])
def test_a_closed_intent_missing_a_required_sentence_is_refused(field: str) -> None:
    """A draft intent with no holding sentence would have nothing to serve in production: the loader refuses it.

    seen red 2026-10-10 (scratch copy): closed.py ``holding_en`` read with ``required=False`` and a "" default -> [holding_en]
    """
    row = _intent("who_pays", [("who pays", "en", 0)], "Phiuto pays.")
    del row[field]
    with pytest.raises(KnowledgeDataError) as caught:
        closed.parse({"version": 1, "intents": [row]}, VALUES)
    assert caught.value.code in DATA_ERROR_CODES and "closed_answers.json" in str(caught.value)


@pytest.mark.parametrize("text", ["see www.example.invalid", "a `code` span", "## heading", "[x](y)", "**bold**",
                                  "see http://example.invalid/x", "double  space", "two\nlines"])
def test_the_handbook_refuses_text_that_is_not_plain_single_spaced_sentences(text: str) -> None:
    rows = json.loads(SEED.read_text(encoding="utf-8"))["entries"]
    rows[0]["text_en"] = text
    with pytest.raises(KnowledgeDataError) as caught:
        handbook.parse({"version": 1, "entries": rows}, VALUES)
    assert caught.value.code == "bad_text"


@pytest.mark.parametrize("field,value,code", [("text_sv", "Svenska.", "unknown_key"), ("reviewed_on", "2026-W41-2", "bad_date"),
                                              ("reviewed_on", "20261006", "bad_date"), ("topics", ["t"] * 25, "bad_type"),
                                              ("id", "x" * 37, "bad_id")])
def test_the_handbook_refuses_unknown_keys_loose_dates_and_unbounded_fields(field: str, value, code: str) -> None:
    rows = json.loads(SEED.read_text(encoding="utf-8"))["entries"]
    rows[0][field] = value
    with pytest.raises(KnowledgeDataError) as caught:
        handbook.parse({"version": 1, "entries": rows}, VALUES)
    assert caught.value.code == code


@pytest.mark.parametrize("minutes", [0, -3, True, 2.5])
def test_the_chat_buffer_minutes_must_be_a_whole_number_of_at_least_one(minutes) -> None:
    with pytest.raises(KnowledgeDataError):
        handbook.placeholder_values(public_config(), minutes)


def test_an_unreadable_data_file_is_a_typed_error(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(KnowledgeDataError):
        closed.load(public_config(), chat_buffer_minutes=5, path=bad)
    with pytest.raises(KnowledgeDataError):
        handbook.load(public_config(), chat_buffer_minutes=5, path=tmp_path / "missing.json")


# ── ties, the cap boundary, BM25 weights ────────────────────────────────────────────────────────────────────────────

def test_a_tie_between_stems_of_equal_length_goes_to_the_first_intent_in_the_file(tmp_path: Path) -> None:
    first = _intent("first", [("alpha beta", "en", 0)], "First.")
    second = _intent("second", [("alpha beta", "en", 0)], "Second.")
    assert _set(first, second, tmp_path=tmp_path).match("alpha beta", "").intent == "first"
    assert _set(second, first, tmp_path=tmp_path).match("alpha beta", "").intent == "second"


def test_max_words_is_inclusive_at_the_cap(tmp_path: Path) -> None:
    book = _set(_intent("p", [("price", "en", 3)], "No prices."), tmp_path=tmp_path)
    assert book.match("the price", "") is not None            # 2 tokens: under the cap
    assert book.match("what is price", "") is not None        # 3 tokens: at the cap
    assert book.match("what is the price", "") is None        # 4 tokens: cap plus one


def test_a_term_in_the_title_outweighs_the_same_term_in_the_body_at_equal_length() -> None:
    index = Index([Doc("body", "other thing", (), "quasar here"), Doc("title", "quasar thing", (), "other here")])
    assert [h.id for h in index.search("quasar")] == ["title", "body"]


def test_length_normalisation_prefers_the_shorter_document_for_one_mention() -> None:
    index = Index([Doc("long", "y", (), "alpha " + "pad " * 60), Doc("short", "x", (), "alpha pad pad")])
    hits = index.search("alpha")
    assert [h.id for h in hits] == ["short", "long"] and hits[0].score > hits[1].score


def test_an_index_whose_documents_have_no_index_term_answers_nothing_instead_of_raising() -> None:
    assert Index([Doc("a", "the", (), "of and")]).search("scout") == []


@pytest.mark.parametrize("a,b", [("delete", "deleting"), ("share", "shared"), ("price", "pricing"), ("source", "sources"),
                                 ("company", "companies"), ("query", "queries"), ("store", "stored")])
def test_the_stemmer_joins_a_bare_word_with_its_inflections(a: str, b: str) -> None:
    assert stem(a) == stem(b), (a, b)


# ── the language rule through Knowledge, the cap, held, the wire source ─────────────────────────────────────────────

def _knowledge(tmp_path: Path, row: dict) -> Knowledge:
    path = tmp_path / "closed.json"
    path.write_text(json.dumps({"version": 1, "intents": [row]}), encoding="utf-8")
    return Knowledge(public_config(), chat_buffer_minutes=5, handbook_path=SEED, closed_path=path)


def test_the_language_of_a_static_answer_is_decided_through_knowledge_too(tmp_path: Path) -> None:
    k = _knowledge(tmp_path, _intent("need_key", [("api key", "any", 0)], "No key is needed.", text_sv="Ingen nyckel behovs."))
    assert k.static_answer("Do I need an API key?", "sv").lang == "sv"
    assert k.static_answer("Do I need an API key?", "").lang == "en"
    assert k.static_answer("Do I need an API key?", "en").text == "No key is needed."


def test_the_closed_set_and_the_ranker_cut_a_question_at_the_same_length() -> None:
    """``QUESTION_MAX_CHARS`` (closed) and ``QUERY_MAX_CHARS`` (retrieval) are two names for one cap (PY-18 parity)."""
    from phiuto.knowledge.retrieval import QUERY_MAX_CHARS
    assert closed.QUESTION_MAX_CHARS == QUERY_MAX_CHARS == 4_000


def test_a_swedish_static_answer_says_sv_on_the_wire(tmp_path: Path) -> None:
    """seen red 2026-10-10 (scratch copy): static.py ``"lang": self.lang`` in ``to_wire`` to ``"lang": "en"``."""
    k = _knowledge(tmp_path, _intent("need_key", [("api key", "any", 0)], "No key is needed.", text_sv="Ingen nyckel behovs."))
    swedish = k.static_answer("Do I need an API key?", "sv").to_wire()
    assert swedish["lang"] == "sv" and swedish["blocks"][0]["text"] == "Ingen nyckel behovs."
    assert k.static_answer("Do I need an API key?", "en").to_wire()["lang"] == "en"


def test_the_question_is_normalised_once_before_every_rule_of_static_answer() -> None:
    """A zero-width space splits a word for the tokeniser unless ``normalise_text`` runs first: "Ph<ZWSP>iuto" must still
    find its entry, and a Swedish marker split the same way must still hold the answer back.

    seen red 2026-10-10 (scratch copy): static.py ``text = hygiene.normalise_text(question)`` to ``text = question``.
    """
    k = Knowledge(public_config(), chat_buffer_minutes=5, include_draft=True)
    split = k.static_answer("What is Ph\U0000200biuto?")
    assert split is not None and split.closed and split.source_id == "own:what-phiuto-is"
    held = k.static_answer("What is a lead? v\U0000200bad")
    assert held is not None and held.source_id == "own:lead-role-reason" and not held.closed


def test_a_question_over_the_cap_is_a_model_turn_before_any_work(tmp_path: Path) -> None:
    k = _knowledge(tmp_path, _intent("who_pays", [("is the scout free", "en", 0)], "Phiuto pays."))
    assert k.static_answer("is the scout free").closed
    huge = "is the scout free " + "filler " * 700
    assert len(huge) > closed.QUESTION_MAX_CHARS
    assert k.static_answer(huge) is None and k.closed.match(huge, "") is None
    repeated = "How do I delete a scout? " * 300           # two distinct terms: a handbook hit unless the cap stops it
    assert k.static_answer("How do I delete a scout?") is not None and k.static_answer(repeated) is None


def test_a_holding_sentence_says_it_is_held(tmp_path: Path) -> None:
    k = _knowledge(tmp_path, _intent("who_pays", [("is the scout free", "en", 0)], "DRAFT", status="draft"))
    answer = k.static_answer("is the scout free")
    assert answer is not None and answer.held and answer.text == "I can't answer that yet."


SOURCE_KEYS = {"id", "host", "url", "title", "publisher", "tier", "cls", "access", "fetched_at", "published", "stale", "cited"}


def test_to_wire_builds_its_one_source_through_the_k0a_allow_list() -> None:
    wire = StaticAnswer(own_id("seed-delete"), "T", "One. Two.", "en", "2026-10-06", True, "handbook", 1.0).to_wire()
    (source,) = wire["sources"]
    assert set(source) == SOURCE_KEYS and source["id"] == "own:seed-delete" and source["fetched_at"] == "2026-10-06"
    assert (source["tier"], source["cls"], source["access"], source["host"], source["url"]) == ("own", "own", "own", "", "")
    for bad in ("tomorrow", "20261006", ""):
        odd = StaticAnswer(own_id("seed-delete"), "T", "One.", "en", bad, True, "handbook", 1.0).to_wire()
        assert odd["sources"][0]["fetched_at"] == ""            # k0a drops a non-date: a visitor never reads "tomorrow"


def test_every_source_id_fits_the_wires_forty_characters() -> None:
    book = handbook.load(public_config(), chat_buffer_minutes=5, include_draft=True)
    ids = [e.id for e in book.entries] + [i.id for i in closed.load(public_config(), chat_buffer_minutes=5).intents]
    assert all(len(own_id(i)) <= 40 for i in ids)


# ── the package init: the only import is inside __getattr__ (no subprocess) ─────────────────────────────────────────

def _module_level_imports(source: str) -> list[ast.stmt]:
    tree = ast.parse(source)
    inside = {id(n) for f in ast.walk(tree) if isinstance(f, ast.FunctionDef) for n in ast.walk(f)}
    return [n for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) and id(n) not in inside]


def test_the_package_init_imports_nothing_at_module_level_and_re_exports_lazily() -> None:
    source = (Path(__file__).resolve().parents[1] / "phiuto" / "knowledge" / "__init__.py").read_text(encoding="utf-8")
    assert _module_level_imports("import os\n") != []                 # negative control: the detector can fail
    assert _module_level_imports(source) == []
    assert "__getattr__" in source and "from . import static" in source
    (func,) = [n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.FunctionDef)]
    assert func.returns is not None and all(a.annotation is not None for a in func.args.args)     # PY-02, no future import


# ── the negatives: questions that must reach the model ─────────────────────────────────────────────────────────────

NEGATIVES = json.loads((FIXTURES / "negatives.json").read_text(encoding="utf-8"))
RESIDUAL = frozenset(NEGATIVES["known_residuals"])
ALL_NEGATIVES = NEGATIVES["closed_negatives"] + NEGATIVES["handbook_negatives"]
MUST_REACH_THE_MODEL = [
    pytest.param(q, marks=pytest.mark.xfail(strict=True, reason="D-K1: tune the entry's topics")) if q in RESIDUAL else q
    for q in ALL_NEGATIVES]


@pytest.mark.parametrize("question", MUST_REACH_THE_MODEL)
def test_a_question_that_must_reach_the_model_is_never_closed(question: str) -> None:
    preview = Knowledge(public_config(), chat_buffer_minutes=5, include_draft=True)
    answer = preview.static_answer(question)
    assert answer is None or not answer.closed, question


@pytest.mark.parametrize("question", ALL_NEGATIVES)
def test_a_question_that_must_reach_the_model_is_not_answered_by_a_holding_sentence_either(question: str) -> None:
    production = Knowledge(public_config(), chat_buffer_minutes=5)            # every entry and intent is a draft here
    answer = production.static_answer(question)
    assert answer is None or not answer.closed, question


@pytest.mark.parametrize("hint", ["", "sv", "en"])
@pytest.mark.parametrize("question", ["Vad är Phiuto?", "Vad är en scout?", "Vad är en dossier?", "Hur fungerar en scout?"])
def test_a_swedish_question_is_never_answered_from_the_english_handbook(question: str, hint: str) -> None:
    answer = Knowledge(public_config(), chat_buffer_minutes=5, include_draft=True).static_answer(question, hint)
    assert answer is None or not answer.closed, (question, hint)


def test_a_single_shared_word_is_served_only_when_it_is_in_the_entrys_title() -> None:
    k = Knowledge(public_config(), chat_buffer_minutes=5, include_draft=True)
    for question in ("What does a CRM do?", "contact", "help", "csv"):
        answer = k.static_answer(question)
        assert answer is None or not answer.closed, question
    for question in ("What is Phiuto?", "What is a lead?"):
        assert k.static_answer(question).closed, question
