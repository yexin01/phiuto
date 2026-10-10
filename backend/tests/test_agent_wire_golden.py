"""Cross-language wire parity (plan X1, Task 1): the frames the backend builds are the frames the client's parser reads, the
request bodies the client builds are accepted by the backend's parser, the caps and closed lists agree, the browser stub
judges a body as the server does, and a static answer survives the wire projection. ``fixtures/agent/wire_golden.json`` is the
shared contract; ``tools/checks/agent/wire_golden.test.ts`` reads the same file. Change the file only on purpose, in the same
sitting as both sides. The 202 body has no producer in W1: BE2's ``test_agent_api.py`` must assert that the 202 it returns has
exactly the keys of ``accepted[0].body``.

The corpus manifest pins the SHARED expansion of ``hostile_corpus.json`` only (what both languages build from a descriptor or a
code-point array). The agent-side ``strip_links`` additionally drops the default-ignorable code points; the shared strip set does
not, and nothing here digests a stripped text.

Mutation rows (record ``seen red <date>: <mutation>`` here when you have seen each one red; apply the ones that touch another
plan's file in the overlay copy of the execution protocol, never in the shared tree):
  M1  ``status_frame`` writes ``stage`` instead of ``phase``
  M2  (node twin) ``parseFrame`` reads ``stage`` instead of ``phase``
  M3  a golden intent frame names a mode the closed list does not have
  M4  a golden request body carries a key the server does not know
  M5  one corpus manifest digest is altered
  M6  (node twin) the client's ``HISTORY_ITEM_MAX`` rises above the server's cap
  M7  (node twin) the client forgets the notice code ``module_stale``
  M8  the server's ``ACTIONS_MAX`` rises to 65
  M9  (node twin) the client stops reading ``partial``
  M10 ``StaticAnswer.to_wire`` renames the source key ``cls``
  M11 the browser stub's ``body_problem`` stops asking the server's parser

seen red 2026-10-09 (scratch copy): M1 (status case and the stub's frame test), M3, M4, M5, M8, M10 (``"cls"`` renamed in
``knowledge/sources.py``, the table ``to_wire`` builds its rows from), M11. The node twin saw M2, M3, M4, M5, M6, M7, M9 red.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

import pytest

from phiuto.agent import wire
from phiuto.agent.vocab import ChatRefused
from phiuto.knowledge import Knowledge
from tests.agent_fixtures import FIXTURES, load_corpus, load_json
from tests.test_public_mode import public_config

GOLDEN = load_json("wire_golden.json")
MARKER = '"corpus_sha256"'
SEED = FIXTURES.parent / "knowledge" / "handbook_seed.json"
HEADERS = {"x-phiuto-request": "1", "content-type": "application/json"}
# The browser stub is stricter than the server on purpose in exactly this case: a v1 client never sends ``depth``. (Its share
# link is always 32 lowercase hex, which the server's parser now requires too, so the scout cases no longer differ.)
STUB_STRICTER_ON_PURPOSE = {"depth deep"}


def _digest(text: str) -> str:
    """sha256 over the UTF-16LE code units of ``text`` as eight groups of eight hex digits joined by ``_``. Code units are what
    both languages hold natively (a lone surrogate included, and a high surrogate joined to a low one across a descriptor seam
    digests the same in both); the groups keep a digit run of ten or more out of the file, so ``mask_personnummer`` never reads
    a digest as a personnummer."""
    raw = hashlib.sha256(text.encode("utf-16-le", "surrogatepass")).hexdigest()
    return "_".join(raw[i:i + 8] for i in range(0, 64, 8))


@pytest.mark.parametrize("case", GOLDEN["frames"], ids=lambda c: c["name"])
def test_each_golden_frame_is_exactly_what_the_backend_builds(case: dict[str, Any]) -> None:
    built = getattr(wire, case["build"]["fn"])(*case["build"]["args"])
    assert wire.project_frame({"seq": case["seq"], **built}) == case["wire"]


@pytest.mark.parametrize("case", GOLDEN["requests"], ids=lambda c: c["name"])
def test_the_request_bodies_the_client_builds_are_accepted_by_the_servers_parser(case: dict[str, Any]) -> None:
    body = case["body"]
    assert set(body) <= wire.BODY_KEYS
    request = wire.parse_chat_body(body)
    assert request.message == body["message"]
    assert request.turn_id == body["turn_id"]
    assert request.history == tuple(body["history"])
    assert request.screen == body["screen"]
    assert request.actions == tuple(body["actions"])
    assert request.lang == body["lang"]
    assert request.scout == body.get("scout")


def test_the_end_statuses_are_the_same_set_on_both_sides() -> None:
    assert set(wire.END_STATUSES) == set(GOLDEN["end_statuses"])


def test_the_golden_file_is_ascii_and_small() -> None:
    raw = (FIXTURES / "wire_golden.json").read_bytes()
    assert raw.isascii() and len(raw) < 100 * 1024


def test_the_backends_caps_are_the_goldens() -> None:
    caps = GOLDEN["caps"]["server"]
    assert (wire.MESSAGE_MAX, wire.HISTORY_ITEMS_MAX, wire.HISTORY_ITEM_MAX, wire.HISTORY_TOTAL_MAX, wire.SCREEN_BYTES_MAX,
            wire.ACTIONS_MAX) == (caps["message"], caps["history_items"], caps["history_item"], caps["history_total"],
                                  caps["screen_bytes"], caps["actions"])


def test_the_backends_closed_lists_are_the_goldens() -> None:
    vocab = GOLDEN["vocab"]
    assert set(wire.PHASES) == set(vocab["phases"]) and set(wire.STATUSES) == set(vocab["claim_statuses"])
    assert set(wire.NOTICES) == set(vocab["notices"]) and set(wire.TIERS) == set(vocab["step_tiers"])
    steps = [{"action_id": "leads.view.set", "args": {"view": "board"}, "tier": "T1"}]
    for mode in vocab["intent_modes"]:              # the mode list is not a public constant: read it by behaviour
        assert wire.project_frame({"seq": 1, **wire.intent_frame(mode, steps)}) is not None, mode
    assert wire.project_frame({"seq": 1, **wire.intent_frame("show", steps)}) is None


def test_the_corpus_manifest_covers_every_untemplated_case_and_matches_this_side() -> None:
    manifest = GOLDEN["corpus_sha256"]
    assert manifest, "the manifest is not recorded: run the recording test once (plan X1, Task 1, Step 5)"
    corpus = load_corpus()
    ids = [c["id"] for c in load_json("hostile_corpus.json")["cases"] if "template" not in c]
    assert sorted(manifest) == sorted(ids), "the corpus ids changed: review the diff, then record the manifest again"
    for case_id in ids:
        assert manifest[case_id] == _digest(corpus[case_id]), case_id


@pytest.mark.skipif(not os.environ.get("PHIUTO_RECORD_WIRE_GOLDEN"), reason="records the corpus manifest; run it on purpose")
def test_record_the_corpus_manifest() -> None:
    """Rewrites only the ``corpus_sha256`` tail of the file, so every other line stays exactly as written and the mutation
    steps of plan X1 can still find their text. Idempotent; the write goes through a temporary file and ``os.replace``, so an
    interrupted run never leaves half a file."""
    corpus = load_corpus()
    manifest = {c["id"]: _digest(corpus[c["id"]])
                for c in load_json("hostile_corpus.json")["cases"] if "template" not in c}
    path = FIXTURES / "wire_golden.json"
    text = path.read_text(encoding="utf-8")
    assert text.count(MARKER) == 1, "the golden file must hold the corpus_sha256 key exactly once"
    tail = json.dumps(manifest, indent=2, ensure_ascii=True).replace("\n", "\n  ")
    scratch = path.with_name(path.name + ".tmp")
    scratch.write_text(text[:text.index(MARKER)] + MARKER + ": " + tail + "\n}\n", encoding="utf-8")
    os.replace(scratch, path)


def test_a_static_answer_frame_survives_the_wire_projection(tmp_path: Path) -> None:
    """K0's ``StaticAnswer.to_wire`` is served as an answer frame with no model in between, so the projection must pass it
    unchanged: a key renamed on either side would drop the frame (``project_frame`` returns ``None``)."""
    closed = tmp_path / "closed.json"
    closed.write_text(json.dumps({"version": 1, "intents": [
        {"id": "price", "title": "Price", "reviewed_on": "2026-10-06", "status": "approved",
         "stems": [{"text": "pricing", "lang": "en"}], "text_en": "Phiuto has not published prices.",
         "holding_en": "I can't answer that yet."}]}), encoding="utf-8")
    knowledge = Knowledge(public_config(), chat_buffer_minutes=5, handbook_path=SEED, closed_path=closed, include_draft=True)
    for question in ("How do I delete a scout?", "Show me the pricing"):
        answer = knowledge.static_answer(question)
        assert answer is not None, question
        event = {"seq": 1, "kind": "answer", **answer.to_wire()}
        assert wire.project_frame(event) == event, question


def _boundary_bodies() -> dict[str, Any]:
    """Thirty request bodies at and around every cap the server's parser applies, plus the shapes the browser stub once got
    wrong. ``good`` is accepted; each case changes one thing."""
    good: dict[str, Any] = {"message": "hi", "turn_id": "AAAAAAAAAAAAAAAAAAAAAA", "history": [], "screen": {"route": "entry"},
                            "actions": [], "lang": "en"}
    item: dict[str, str] = {"role": "user", "text": "x"}
    return {
        "good": good,
        "message 2000": {**good, "message": "x" * 2000}, "message 2001": {**good, "message": "x" * 2001},
        "message empty": {**good, "message": ""}, "message whitespace only": {**good, "message": "   "},
        "message zero-width only": {**good, "message": "\U0000200b"},
        "history 8 items": {**good, "history": [item] * 8}, "history 9 items": {**good, "history": [item] * 9},
        "history item 3000": {**good, "history": [{**item, "text": "x" * 3000}]},
        "history item 3001": {**good, "history": [{**item, "text": "x" * 3001}]},
        "history total 12000": {**good, "history": [{**item, "text": "x" * 3000}] * 4},
        "history total 12001": {**good, "history": [{**item, "text": "x" * 3000}] * 4 + [item]},
        "history item extra key": {**good, "history": [{**item, "tag": "y"}]},
        "history item empty text": {**good, "history": [{**item, "text": ""}]},
        "turn_id 7": {**good, "turn_id": "a" * 7}, "turn_id 8": {**good, "turn_id": "a" * 8},
        "turn_id 64": {**good, "turn_id": "a" * 64}, "turn_id 65": {**good, "turn_id": "a" * 65},
        "turn_id null": {**good, "turn_id": None},
        "lang fr": {**good, "lang": "fr"}, "lang null": {**good, "lang": None},
        "scout 32 hex": {**good, "scout": "a" * 32}, "scout 33 hex": {**good, "scout": "a" * 33},
        "scout upper hex": {**good, "scout": "A" * 32}, "depth deep": {**good, "depth": "deep"},
        "actions 64": {**good, "actions": ["leads.view.set"] * 64}, "actions 65": {**good, "actions": ["leads.view.set"] * 65},
        "actions non-string": {**good, "actions": [5]},
        "screen not an object": {**good, "screen": "x"},
        "screen over 4096 bytes": {**good, "screen": {"route": "entry", "entry": {"step": "x" * 3000, "blocked": "y" * 3000}}},
        "unknown key": {**good, "mode": "x"},
    }


def _server_accepts(body: Any) -> bool:
    try:
        wire.parse_chat_body(body)
    except ChatRefused:
        return False
    return True


def test_the_browser_stub_judges_a_body_as_the_servers_parser_does() -> None:
    """FE0b's stub (``tests/test_agent_browser.py``) is the third copy of the wire. It is a facade over ``wire``, so it may
    differ from the server only where a v1 client is stricter on purpose. A missing module fails here: it is never a skip."""
    from tests import test_agent_browser as stub
    bodies = _boundary_bodies()
    disagree = {name for name, body in bodies.items() if (stub.body_problem(HEADERS, body) == "") != _server_accepts(body)}
    assert disagree == STUB_STRICTER_ON_PURPOSE
    assert stub.body_problem({}, bodies["good"]) != "", "a request without the X-Phiuto-Request header must be refused"


def test_the_longest_own_source_id_the_knowledge_loaders_allow_fits_the_wire() -> None:
    """Three caps on one id along the path (K0 lane M2, BE0-T7): a handbook or closed id of ``ID_MAX`` (36) becomes
    ``own:`` + 36 = 40 characters, which must fit ``wire.SOURCE_ID_MAX`` (64, what ``knowledge.sources`` accepts), and a
    static answer citing it must cross ``project_frame`` whole.

    seen red 2026-10-10 (scratch copy): ``wire.SOURCE_ID_MAX = 39`` -> the 40-character id no longer fits.
    """
    from phiuto.knowledge.handbook import ID_MAX
    from phiuto.knowledge.sources import own_id
    from phiuto.knowledge.static import StaticAnswer

    longest = own_id("x" * ID_MAX)
    assert len(longest) == ID_MAX + len("own:") <= wire.SOURCE_ID_MAX
    frame = wire.project_frame({"kind": "answer", "seq": 1,
                                **StaticAnswer(longest, "T", "One.", "en", "2026-10-06", True, "handbook", 1.0).to_wire()})
    assert frame is not None and frame["sources"][0]["id"] == longest


def test_the_browser_stub_serves_only_frames_the_real_projector_lets_through() -> None:
    from tests import test_agent_browser as stub
    assert stub.status("working") == wire.status_frame("working")
    assert stub.limit(4, 30) == wire.limit_frame(4, 30)
    assert '"phase": "working"' in stub.sse_body([stub.status("working")], "done")
    with pytest.raises(AssertionError):
        stub.sse_body([{"kind": "debug", "text": "a frame the real backend would drop"}], "done")
