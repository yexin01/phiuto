"""The static front door: ``Knowledge.static_answer`` and ``StaticAnswer.to_wire`` (knowledge spec sections 2 and 3).

An answer is served with no model only when ``closed`` is true, so these tests pin the three ways it is not: a long
question, an action request, and an entry that is a draft, blocked or a pointer. Costs of a wrong route are one model
turn (false positive of the verb check) or one explanation without a ring (false negative); neither is a safety loss.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from phiuto.knowledge import Knowledge, StaticAnswer
from tests.test_public_mode import public_config

FIXTURES = Path(__file__).parent / "fixtures" / "knowledge"
SEED = FIXTURES / "handbook_seed.json"
TTL_MINUTES = 5

CLOSED = {"version": 1, "intents": [
    {"id": "price", "title": "Price", "reviewed_on": "2026-10-06", "status": "approved",
     "stems": [{"text": "pricing", "lang": "en"}, {"text": "pris", "lang": "sv"}],
     "text_en": "Phiuto has not published prices.", "holding_en": "I can't answer that yet."},
    {"id": "need_key", "title": "Key", "reviewed_on": "2026-10-06", "status": "draft",
     "stems": [{"text": "api key", "lang": "any"}], "text_en": "DRAFT WORDING", "holding_en": "I can't answer that yet."},
]}


@pytest.fixture
def knowledge(tmp_path: Path) -> Knowledge:
    closed = tmp_path / "closed.json"
    closed.write_text(json.dumps(CLOSED), encoding="utf-8")
    return Knowledge(public_config(), chat_buffer_minutes=TTL_MINUTES, handbook_path=SEED, closed_path=closed,
                     include_draft=True)


def _long(question: str, words: int) -> str:
    return question + " " + " ".join(["filler"] * (words - len(question.split())))


def test_the_knowledge_class_is_importable_from_the_package_root() -> None:
    import phiuto.knowledge as package
    assert package.Knowledge is Knowledge and package.StaticAnswer is StaticAnswer
    with pytest.raises(AttributeError):
        package.nothing_here


def test_to_wire_is_the_answer_frame_with_one_stated_claim_per_sentence_citing_one_own_source(
        knowledge: Knowledge) -> None:
    answer = knowledge.static_answer("How do I delete a scout?")
    assert answer is not None and answer.source_id == "own:seed-delete"
    wire = answer.to_wire()
    assert set(wire) == {"blocks", "suggestions", "sources", "notices", "lang"}
    (block,) = wire["blocks"]
    assert [c["text"] for c in block["claims"]] == [
        "Delete this scout stops it and erases it for everyone who has the link.",
        "A scout is deleted automatically after 30 days."]
    assert all(c["status"] == "stated" and c["source_ids"] == ["own:seed-delete"] for c in block["claims"])
    assert block["text"] == " ".join(c["text"] for c in block["claims"])
    assert wire["sources"] == [{"id": "own:seed-delete", "host": "", "url": "", "title": "Seed: deleting a scout",
                                "publisher": "Phiuto", "tier": "own", "cls": "own", "access": "own",
                                "fetched_at": "2026-10-06", "published": "", "stale": False, "cited": True}]
    assert wire["suggestions"] == [] and wire["notices"] == [] and wire["lang"] == "en"


def test_a_closed_answer_is_exempt_from_the_action_check_and_serves_the_sentence(knowledge: Knowledge) -> None:
    """"Show me the pricing" starts with a verb and is still a closed intent: it stays static.

    Mutation (must go red): apply ``is_action_request`` to the closed match too (in ``static_answer`` replace the
    closed branch's ``short,`` argument by ``short and not is_action_request(text, lang),``).
    Seen red 2026-10-08 (scratch copy).
    """
    answer = knowledge.static_answer("Show me the pricing")
    assert answer is not None and answer.closed and answer.kind == "closed" and answer.source_id == "own:price"
    assert answer.text == "Phiuto has not published prices."


def test_a_handbook_hit_that_starts_with_a_verb_is_returned_but_not_closed(tmp_path: Path) -> None:
    """Action requests stay with the model. A two-document corpus scores low (an unknown word weighs a lot), so this
    test lowers the threshold; the real threshold is calibrated in ``test_knowledge_retrieval.py``.

    Mutation (must go red): drop the ``is_action_request`` term from the handbook branch of ``static_answer``.
    Seen red 2026-10-08 (scratch copy).
    """
    closed = tmp_path / "closed.json"
    closed.write_text(json.dumps(CLOSED), encoding="utf-8")
    loose = Knowledge(public_config(), chat_buffer_minutes=TTL_MINUTES, handbook_path=SEED, closed_path=closed,
                      coverage_min=0.1)
    plain = loose.static_answer("How do I delete a scout?")
    verb = loose.static_answer("Show me how to delete a scout")
    assert plain is not None and plain.closed and plain.kind == "handbook"
    assert verb is not None and not verb.closed and verb.source_id == plain.source_id


def test_a_long_question_is_never_closed_even_when_a_closed_intent_matches(knowledge: Knowledge) -> None:
    """Review focus 5: 25 tokens may be answered with no model, 26 may not.

    Mutation (must go red): change ``<=`` to ``<`` in the ``short`` test of ``static_answer``.
    Seen red 2026-10-08 (scratch copy).
    """
    at_limit = knowledge.static_answer(_long("What is the pricing", 25))
    over = knowledge.static_answer(_long("What is the pricing", 26))
    assert at_limit is not None and at_limit.closed
    assert over is not None and over.kind == "closed" and not over.closed


def test_a_draft_intent_answers_its_holding_sentence_in_production_mode(tmp_path: Path) -> None:
    """Review focus 1: while the wording is a draft the visitor gets "I can't answer that yet", never the model."""
    closed = tmp_path / "closed.json"
    closed.write_text(json.dumps(CLOSED), encoding="utf-8")
    live = Knowledge(public_config(), chat_buffer_minutes=TTL_MINUTES, handbook_path=SEED, closed_path=closed)
    answer = live.static_answer("Do I need an API key?")
    assert answer is not None and answer.closed and answer.text == "I can't answer that yet."


def test_blocked_and_draft_entries_are_never_served_in_production_mode(tmp_path: Path) -> None:
    rows = json.loads(SEED.read_text(encoding="utf-8"))
    rows["entries"][1]["draft"] = True
    book = tmp_path / "book.json"
    book.write_text(json.dumps(rows), encoding="utf-8")
    closed = tmp_path / "closed.json"
    closed.write_text(json.dumps(CLOSED), encoding="utf-8")
    live = Knowledge(public_config(), chat_buffer_minutes=TTL_MINUTES, handbook_path=book, closed_path=closed)
    assert live.static_answer("How do I delete a scout?") is None                                  # a draft
    assert live.static_answer("Where is the privacy notice and what does it keep?") is None        # blocked
    preview = Knowledge(public_config(), chat_buffer_minutes=TTL_MINUTES, handbook_path=book, closed_path=closed,
                        include_draft=True)
    assert preview.static_answer("How do I delete a scout?") is not None


@pytest.mark.parametrize("question", ["", "   ", "\n\t", "the of and", "???", "zebra quokka wombat"])
def test_nothing_to_match_is_none_and_never_an_error(knowledge: Knowledge, question: str) -> None:
    assert knowledge.static_answer(question) is None


def test_a_giant_question_is_handled_and_never_closed(knowledge: Knowledge) -> None:
    answer = knowledge.static_answer("delete " * 3000)
    assert answer is None or not answer.closed


def test_the_visitors_question_is_normalised_before_matching(knowledge: Knowledge) -> None:
    assert knowledge.static_answer("pri\U0000200bcing?").source_id == "own:price"


def test_a_swedish_question_is_never_closed_by_the_handbook_whatever_the_hint(tmp_path: Path) -> None:
    """The handbook has no Swedish text (knowledge spec 3.1, SQ21): a Swedish question reaches the model. A Swedish
    function word, or the sv hint, keeps the English paragraph from being served closed. (The shipped data's
    "Vad är Phiuto?" is pinned in Task 11.)

    Mutation (must go red): drop ``not swedish`` from the ``closed`` line of ``static_answer``.
    Seen red 2026-10-08 (scratch copy).
    """
    closed = tmp_path / "closed.json"
    closed.write_text(json.dumps(CLOSED), encoding="utf-8")
    loose = Knowledge(public_config(), chat_buffer_minutes=TTL_MINUTES, handbook_path=SEED, closed_path=closed,
                      coverage_min=0.1)
    assert loose.static_answer("How do I delete a scout?").closed
    assert not loose.static_answer("How do I delete a scout?", "sv").closed
    assert not loose.static_answer("Hur kan jag delete a scout?", "").closed
    assert not loose.static_answer("Hur kan jag delete a scout?", "en").closed
