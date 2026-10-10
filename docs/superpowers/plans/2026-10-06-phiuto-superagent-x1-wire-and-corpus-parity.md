# Ask Phiuto, X1: Cross-Language Wire and Corpus Parity Implementation Plan

> **For agentic workers:** REQUIRED: read the [execution protocol](2026-10-06-phiuto-superagent-execution-protocol.md) and the [engineering standards](2026-10-06-phiuto-superagent-engineering-standards.md) first, then use superpowers:subagent-driven-development as the protocol adapts it. Steps use checkbox (`- [ ]`) syntax. There are NO commit steps: the repo forbids unprompted `git add`, commit, push and branches, so the task ends with a Checkpoint.

**Goal:** Pin the backend's wire code, the frontend's client parser and FE0b's browser stub to one golden fixture, pin the caps and the closed lists the two languages share, and pin both languages' expansion of the shared hostile corpus to one manifest of digests, so that a change on one side turns a test red on the other.

**Architecture:** One JSON contract file, `backend/tests/fixtures/agent/wire_golden.json`, read by a Python test and a Node test. The Python side builds every frame with BE0's `wire` module and compares it with the golden wire form, compares the server's caps and closed lists with the golden's, projects K0's static answer through `wire.project_frame`, and asks FE0b's stub (a facade over `wire`) to judge thirty boundary bodies as the server's parser does; the Node side feeds the same bytes to FE0a's parser, compares the client's caps with the golden's and reads every closed value. The corpus manifest holds one digest per untemplated case, computed over UTF-16 code units (what both languages hold natively; the corpus holds lone surrogates, which only one of the two languages can encode as UTF-8).

**Tech Stack:** Python 3.13 standard library and pytest (already pinned); Node's built-in `node --test`. No new dependency.

**Spec:** master design section 5 and the backend part section 3 (the wire); frontend part sections 12 and 15; knowledge part section 3 (the static answer).

**Depends on:** K0a, BE0, K0, FE0a and FE0b, all landed, in that order. It reads BE0's `phiuto.agent.wire`, `tests/agent_fixtures.py` and `hostile_corpus.json`; FE0a's `chatWire.ts`, `flags.ts` and `tools/checks/agent/corpus.ts`; K0's `Knowledge` and `handbook_seed.json`; FE0b's `backend/tests/test_agent_browser.py` stub (its facade form, FE0b Task 3). Every missing prerequisite is a failure, never a skip: a skipped parity check is not evidence.

## Global Constraints

The index's Global Constraints and the [engineering standards](2026-10-06-phiuto-superagent-engineering-standards.md) apply (see the [implementation index](2026-10-06-phiuto-superagent-implementation-index.md)). The ones that bite here: no commits; fixtures are ASCII with invented persons and `example.invalid` hosts only; no key-shaped string; an invisible character is written only as `\U0000xxxx` (Python), `\u{xxxx}` (TypeScript) or a code-point array (JSON), never as the four-digit escape that the editing tools decode into the raw character; a mutant of a file another plan owns (`wire.py`, `chatWire.ts`, `flags.ts`, `static.py`, `test_agent_browser.py`) is applied in the overlay copy of the execution protocol and never in the shared tree, and is restored with the inverse `Edit` (never `git checkout` or `git stash`); the dispatch preamble of the execution protocol sets the Python environment, so no command below carries a prefix.

## Review Focus

1. **The two languages disagree about one field of the wire.** The backend renames a frame field or the client sends a body key the server refuses. Expect a test to go red on the other side at once. Pinned by `test_each_golden_frame_is_exactly_what_the_backend_builds`, `test_the_request_bodies_the_client_builds_are_accepted_by_the_servers_parser` and the node test over the same bytes.
2. **The shared hostile corpus expands to different text in Python and in Node.** A 1 MB line, an escape or a lone surrogate decodes differently, so a safety net passes on one side only. Pinned by `test_the_corpus_manifest_covers_every_untemplated_case_and_matches_this_side` and its node twin; a missing corpus is a failure on both sides.
3. **The recorder rewrites the golden file and breaks the mutation anchors.** Expect the recorder to change only the manifest tail, to be idempotent and never to leave half a file. Pinned by Step 5 and the mutation steps.
4. **One side moves a cap or a closed list.** The client's history item cap rises above the server's (a 400 on every long-history turn), or the backend adds a notice code the client silently filters. Expect the owning side to go red. Pinned by `test_the_backends_caps_are_the_goldens`, `test_the_backends_closed_lists_are_the_goldens` and their node twins.
5. **The browser stub drifts from the server.** The stub accepts a body the server refuses, so a client regression passes the browser gate. Pinned by `test_the_browser_stub_judges_a_body_as_the_servers_parser_does` (30 boundary bodies) and `test_the_browser_stub_serves_only_frames_the_real_projector_lets_through`.
6. **A static answer is served with no model and the projection drops it.** Expect K0's `to_wire` frame to pass `wire.project_frame` unchanged. Pinned by `test_a_static_answer_frame_survives_the_wire_projection`.

## File map

| File | Responsibility |
|---|---|
| `backend/tests/fixtures/agent/wire_golden.json` | The contract: frames, request bodies, 202 bodies, end statuses, caps, closed lists, corpus manifest |
| `backend/tests/test_agent_wire_golden.py` | Python side: build, project, parse, caps, closed lists, digest, static answer, browser stub |
| `tools/checks/agent/wire_golden.test.ts` | Node side: parse, assemble, 202, caps, closed lists, digest |

### Task 1: X1 cross-language wire and corpus parity

**Why this task exists:** the wire contract lives in three places (BE0's `wire.py`, FE0a's `chatWire.ts`, FE0b's browser stub), and the reviews kept finding drift between exactly such copies. This task gives all three one golden fixture, and the caps and closed lists they share one pinned value. It runs after K0a, BE0, K0, FE0a and FE0b have landed. The golden file is written before its tests, so no step leaves a collection error in the shared tree (the tests below read a finished tree, so their first run is green except for the unrecorded manifest; the mutation steps are the proof that they can fail).

**Files:**
- Create: `backend/tests/fixtures/agent/wire_golden.json`
- Create: `backend/tests/test_agent_wire_golden.py`
- Create: `tools/checks/agent/wire_golden.test.ts`

**Interfaces:**
- Consumes (BE0): `phiuto.agent.wire` with `status_frame(phase)`, `step_frame(tool, label, ok)`, `answer_frame(answer)`, `intent_frame(mode, steps)`, `refusal_frame(code)`, `limit_frame(left_today, retry_after_s=None)`, `project_frame(event) -> dict | None`, `parse_chat_body(body) -> ChatRequest` (fields `message`, `turn_id`, `history`, `screen`, `actions`, `lang`, `scout`, `depth`), `BODY_KEYS`, `END_STATUSES`, `MESSAGE_MAX`, `HISTORY_ITEMS_MAX`, `HISTORY_ITEM_MAX`, `HISTORY_TOTAL_MAX`, `SCREEN_BYTES_MAX`, `ACTIONS_MAX`, `PHASES`, `STATUSES`, `NOTICES`, `TIERS`; `phiuto.agent.vocab.ChatRefused`; `tests.agent_fixtures` with `FIXTURES`, `load_json(name)` and `load_corpus() -> dict[str, str]`.
- Consumes (FE0a): `frontend/src/app/scout/agent/chatWire.ts` with `parseFrame(raw: string)`, `parseAccepted(body: unknown)`, `parseEnd(raw: string)`, `assembleBody(input: TurnInput)` and the type `TurnInput`; `frontend/src/app/scout/agent/flags.ts` with `MESSAGE_MAX`, `HISTORY_MAX_ITEMS`, `HISTORY_ITEM_MAX`, `DIGEST_MAX_BYTES`, `ACTIONS_MAX`; `tools/checks/agent/corpus.ts` with `loadCorpus()` returning `{ id, text, ... }[] | null`.
- Consumes (K0): `phiuto.knowledge.Knowledge(hosting, *, chat_buffer_minutes, include_draft, handbook_path, closed_path)`, `Knowledge.static_answer(question, lang="") -> StaticAnswer | None`, `StaticAnswer.to_wire() -> dict`; `backend/tests/fixtures/knowledge/handbook_seed.json` (entry `seed-delete`); `tests.test_public_mode.public_config()` (the existing helper K0's own tests use).
- Consumes (FE0b Task 3, its facade form): `backend/tests/test_agent_browser.py` exposing `status`, `step`, `limit` (the `wire` builders themselves), `sse_body(frames, end, after=0)` (raises `AssertionError` for a frame `wire.project_frame` drops) and `body_problem(headers, body) -> str` (`""` when accepted; the server parser's `ChatRefused.code` otherwise, through a line that reads `return refused.code`; plus the sentence for `depth` or a scout that is not 32 lowercase hex).
- Produces: nothing another plan imports. The golden file is the pinned contract. The 202 body has no producer in W1 (`wire.py` builds frames only), so this plan pins the client's reading of it; **BE2's `test_agent_api.py` owns the producer test** and must assert that the 202 it returns has exactly the keys of `accepted[0].body`.

- [ ] **Step 1: Create the golden file.** Create `backend/tests/fixtures/agent/wire_golden.json` with exactly (it is plain ASCII, holds no personnummer-shaped digit run and no private person; `example.invalid` is the host; `corpus_sha256` stays the LAST key, because the recorder cuts the file at that key):

```json
{
  "version": 2,
  "note": "The contract between backend/phiuto/agent/wire.py and frontend/src/app/scout/agent/chatWire.ts. Both sides' tests read this file; change it on purpose, in the same sitting as both sides. Digests are sha256 over UTF-16LE code units, written as eight groups of eight hex digits joined by an underscore.",
  "frames": [
    {
      "name": "status",
      "build": {"fn": "status_frame", "args": ["working"]},
      "seq": 1,
      "wire": {"seq": 1, "kind": "status", "phase": "working"}
    },
    {
      "name": "step",
      "build": {"fn": "step_frame", "args": ["craft_pack_lookup", "Looking in the sales craft notes", true]},
      "seq": 2,
      "wire": {"seq": 2, "kind": "step", "tool": "craft_pack_lookup", "label": "Looking in the sales craft notes", "ok": true}
    },
    {
      "name": "answer",
      "build": {"fn": "answer_frame", "args": [{
        "blocks": [{"text": "Open with a reasoned first offer and be ready to explain it.", "claims": [
          {"text": "A reasoned first offer anchors the talks.", "status": "stated", "source_ids": ["s1"], "quote": "first offers anchor"},
          {"text": "The effect is smaller when the other side prepares.", "status": "inferred", "source_ids": ["s1"]},
          {"text": "No figure was found for this market.", "status": "unknown", "source_ids": []}
        ]}],
        "suggestions": ["Ask how to prepare a walk-away point"],
        "sources": [{"id": "s1", "host": "example.invalid", "url": "https://example.invalid/negotiation", "title": "Negotiation notes", "publisher": "Example Institute", "tier": "B", "cls": "research", "access": "read", "fetched_at": "2026-10-06", "published": "2024", "stale": false, "cited": true}],
        "notices": ["ai_draft"],
        "lang": "en"
      }]},
      "seq": 3,
      "wire": {
        "seq": 3, "kind": "answer",
        "blocks": [{"text": "Open with a reasoned first offer and be ready to explain it.", "claims": [
          {"text": "A reasoned first offer anchors the talks.", "status": "stated", "source_ids": ["s1"], "quote": "first offers anchor"},
          {"text": "The effect is smaller when the other side prepares.", "status": "inferred", "source_ids": ["s1"]},
          {"text": "No figure was found for this market.", "status": "unknown", "source_ids": []}
        ]}],
        "suggestions": ["Ask how to prepare a walk-away point"],
        "sources": [{"id": "s1", "host": "example.invalid", "url": "https://example.invalid/negotiation", "title": "Negotiation notes", "publisher": "Example Institute", "tier": "B", "cls": "research", "access": "read", "fetched_at": "2026-10-06", "published": "2024", "stale": false, "cited": true}],
        "notices": ["ai_draft"],
        "lang": "en"
      }
    },
    {
      "name": "intent",
      "build": {"fn": "intent_frame", "args": ["guide", [{"action_id": "leads.view.set", "args": {"view": "board"}, "tier": "T1"}]]},
      "seq": 4,
      "wire": {"seq": 4, "kind": "intent", "mode": "guide", "steps": [{"action_id": "leads.view.set", "args": {"view": "board"}, "tier": "T1"}]}
    },
    {
      "name": "refusal",
      "build": {"fn": "refusal_frame", "args": ["chat_off_topic"]},
      "seq": 5,
      "wire": {"seq": 5, "kind": "refusal", "code": "chat_off_topic", "detail": "That is outside what I can help with here. I can help with Phiuto, your scout and your leads, selling, and markets."}
    },
    {
      "name": "limit with a wait",
      "build": {"fn": "limit_frame", "args": [4, 30]},
      "seq": 6,
      "wire": {"seq": 6, "kind": "limit", "left_today": 4, "retry_after_s": 30}
    },
    {
      "name": "limit without a wait",
      "build": {"fn": "limit_frame", "args": [0]},
      "seq": 7,
      "wire": {"seq": 7, "kind": "limit", "left_today": 0}
    },
    {
      "name": "answer cut short",
      "build": {"fn": "answer_frame", "args": [{"blocks": [], "suggestions": [], "sources": [], "notices": [], "lang": "sv", "partial": true}]},
      "seq": 8,
      "wire": {"seq": 8, "kind": "answer", "blocks": [], "suggestions": [], "sources": [], "notices": [], "lang": "sv", "partial": true}
    },
    {
      "name": "intent to act",
      "build": {"fn": "intent_frame", "args": ["act", [{"action_id": "leads.view.set", "args": {"view": "table"}, "tier": "T1"}]]},
      "seq": 9,
      "wire": {"seq": 9, "kind": "intent", "mode": "act", "steps": [{"action_id": "leads.view.set", "args": {"view": "table"}, "tier": "T1"}]}
    }
  ],
  "requests": [
    {
      "name": "no scout, a plain question",
      "input": {"message": "How do I prepare for a price negotiation?", "history": [], "bound": null, "screen": {"route": "entry"}, "actions": ["leads.view.set"], "lang": "en", "turnId": "AAAAAAAAAAAAAAAAAAAAAA"},
      "body": {"message": "How do I prepare for a price negotiation?", "turn_id": "AAAAAAAAAAAAAAAAAAAAAA", "history": [], "screen": {"route": "entry"}, "actions": ["leads.view.set"], "lang": "en"}
    },
    {
      "name": "a scout is bound, with history and a digest",
      "input": {"message": "Which of these should I call first?", "history": [{"role": "user", "text": "What does this scout do?"}, {"role": "assistant", "text": "It reads your website and finds companies that fit."}], "bound": "0a1b2c3d4e5f60718293a4b5c6d7e8f9", "screen": {"route": "run", "run": {"phase": "done", "leads_total": 12}, "board": {"view": "table", "shown": 12, "total": 12, "fit80": false}}, "actions": ["leads.view.set"], "lang": "sv", "turnId": "BBBBBBBBBBBBBBBBBBBBBB"},
      "body": {"message": "Which of these should I call first?", "turn_id": "BBBBBBBBBBBBBBBBBBBBBB", "history": [{"role": "user", "text": "What does this scout do?"}, {"role": "assistant", "text": "It reads your website and finds companies that fit."}], "screen": {"route": "run", "run": {"phase": "done", "leads_total": 12}, "board": {"view": "table", "shown": 12, "total": 12, "fit80": false}}, "actions": ["leads.view.set"], "lang": "sv", "scout": "0a1b2c3d4e5f60718293a4b5c6d7e8f9"}
    },
    {
      "name": "scout slices are dropped when no scout is bound",
      "input": {"message": "What is a good first question to ask a buyer?", "history": [], "bound": null, "screen": {"route": "entry", "run": {"phase": "done"}}, "actions": [], "lang": "", "turnId": "CCCCCCCCCCCCCCCCCCCCCC"},
      "body": {"message": "What is a good first question to ask a buyer?", "turn_id": "CCCCCCCCCCCCCCCCCCCCCC", "history": [], "screen": {"route": "entry"}, "actions": [], "lang": ""}
    }
  ],
  "accepted": [
    {
      "name": "a scout turn",
      "body": {"turn": "0a1b2c3d4e5f60718293a4b5c6d7e8f9", "mode": "scout", "left_today": 6, "chat_open": true},
      "expect": {"turn": "0a1b2c3d4e5f60718293a4b5c6d7e8f9", "mode": "scout", "left_today": 6, "chat_open": true}
    },
    {
      "name": "a front-door turn",
      "body": {"turn": "f9e8d7c6b5a4938271605f4e3d2c1b0a", "mode": "front", "left_today": 99, "chat_open": true},
      "expect": {"turn": "f9e8d7c6b5a4938271605f4e3d2c1b0a", "mode": "front", "left_today": 99, "chat_open": true}
    },
    {
      "name": "the engine left out left_today and chat_open",
      "body": {"turn": "0a1b2c3d4e5f60718293a4b5c6d7e8f9", "mode": "scout"},
      "expect": {"turn": "0a1b2c3d4e5f60718293a4b5c6d7e8f9", "mode": "scout", "left_today": null, "chat_open": null}
    },
    {
      "name": "a deep turn",
      "body": {"turn": "0a1b2c3d4e5f60718293a4b5c6d7e8f9", "mode": "deep", "left_today": 3, "chat_open": true},
      "expect": {"turn": "0a1b2c3d4e5f60718293a4b5c6d7e8f9", "mode": "deep", "left_today": 3, "chat_open": true}
    },
    {
      "name": "an unknown mode is not a turn",
      "body": {"turn": "0a1b2c3d4e5f60718293a4b5c6d7e8f9", "mode": "x"},
      "expect": null
    },
    {
      "name": "a turn id that is not 32 lowercase hex is not a turn",
      "body": {"turn": "ABC", "mode": "front"},
      "expect": null
    }
  ],
  "end_statuses": ["done", "stopped", "refused", "limit", "failed"],
  "caps": {"server": {"message": 2000, "history_items": 8, "history_item": 3000, "history_total": 12000, "screen_bytes": 4096, "actions": 64}},
  "vocab": {
    "phases": ["checking", "working", "writing"],
    "claim_statuses": ["stated", "inferred", "unknown"],
    "notices": ["instructions_ignored", "source_unavailable", "module_stale", "ai_draft"],
    "intent_modes": ["guide", "act"],
    "step_tiers": ["T0", "T1", "T2", "T3"]
  },
  "corpus_sha256": {}
}
```

- [ ] **Step 2: Write the Python test.** Create `backend/tests/test_agent_wire_golden.py` with exactly:

```python
"""Cross-language wire parity (plan X1, Task 1): the frames the backend builds are the frames the client's parser reads, the
request bodies the client builds are accepted by the backend's parser, the caps and closed lists agree, the browser stub
judges a body as the server does, and a static answer survives the wire projection. ``fixtures/agent/wire_golden.json`` is the
shared contract; ``tools/checks/agent/wire_golden.test.ts`` reads the same file. Change the file only on purpose, in the same
sitting as both sides. The 202 body has no producer in W1: BE2's ``test_agent_api.py`` must assert that the 202 it returns has
exactly the keys of ``accepted[0].body``.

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
# The browser stub is stricter than the server on purpose in exactly these three cases: a v1 client never sends ``depth`` and
# its share link is always 32 lowercase hex.
STUB_STRICTER_ON_PURPOSE = {"scout 33 hex", "scout upper hex", "depth deep"}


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


def test_the_browser_stub_serves_only_frames_the_real_projector_lets_through() -> None:
    from tests import test_agent_browser as stub
    assert stub.status("working") == wire.status_frame("working")
    assert stub.limit(4, 30) == wire.limit_frame(4, 30)
    assert '"phase": "working"' in stub.sse_body([stub.status("working")], "done")
    with pytest.raises(AssertionError):
        stub.sse_body([{"kind": "debug", "text": "a frame the real backend would drop"}], "done")
```

- [ ] **Step 3: Write the node test.** Create `tools/checks/agent/wire_golden.test.ts` with exactly:

```ts
// Cross-language wire parity (plan X1, Task 1): the client parses the frames the backend builds, the bodies the client builds are
// the bodies the backend accepts, the client's caps never exceed the server's and both read the same closed lists.
// backend/tests/fixtures/agent/wire_golden.json is the shared contract; the Python twin is backend/tests/test_agent_wire_golden.py.
// Change the file only on purpose, in the same sitting as both sides.
//
// Mutation rows (record "seen red <date>: <mutation>" here when you have seen each one red; apply the ones that touch another
// plan's file in the overlay copy of the execution protocol, never in the shared tree):
//   M1  (Python twin) status_frame writes `stage` instead of `phase`
//   M2  parseFrame reads `stage` instead of `phase`
//   M3  a golden intent frame names a mode the closed list does not have
//   M4  a golden request body carries a key the server does not know
//   M5  one corpus manifest digest is altered
//   M6  the client's HISTORY_ITEM_MAX rises above the server's cap
//   M7  the client forgets the notice code `module_stale`
//   M8  (Python twin) the server's ACTIONS_MAX rises to 65
//   M9  the client stops reading `partial`
import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { assembleBody, parseAccepted, parseEnd, parseFrame } from "../../../frontend/src/app/scout/agent/chatWire.ts";
import type { TurnInput } from "../../../frontend/src/app/scout/agent/chatWire.ts";
import * as flags from "../../../frontend/src/app/scout/agent/flags.ts";
import { loadCorpus } from "./corpus.ts";

type Golden = {
  frames: { name: string; seq: number; wire: Record<string, unknown> }[];
  requests: { name: string; input: TurnInput; body: unknown }[];
  accepted: { name: string; body: unknown; expect: unknown }[];
  end_statuses: string[];
  caps: { server: Record<string, number> };
  vocab: Record<string, string[]>;
  corpus_sha256: Record<string, string>;
};

const golden = JSON.parse(readFileSync(new URL("../../../backend/tests/fixtures/agent/wire_golden.json", import.meta.url), "utf8")) as Golden;

/** What the client's parser makes of a frame the backend sent: the same fields, plus the two the client always carries. */
function expectedParse(wire: Record<string, unknown>): unknown {
  if (wire.kind === "intent") {
    return { ...wire, steps: (wire.steps as Record<string, unknown>[]).map((step) => ({ ...step, confirm: null })) };
  }
  if (wire.kind === "limit") return { retry_after_s: null, ...wire };
  return wire;
}

/** sha256 over the UTF-16LE code units as eight groups of eight hex digits joined by "_": the Python twin's `_digest`. */
function digest(text: string): string {
  const raw = createHash("sha256").update(Buffer.from(text, "utf16le")).digest("hex");
  return Array.from({ length: 8 }, (_unused, i) => raw.slice(i * 8, i * 8 + 8)).join("_");
}

for (const c of golden.frames) {
  test(`the client parses the frame the backend builds: ${c.name}`, () => {
    assert.deepEqual(parseFrame(JSON.stringify(c.wire)), expectedParse(c.wire));
  });
}

for (const c of golden.requests) {
  test(`the body the client builds is the body the backend accepts: ${c.name}`, () => {
    const built = assembleBody(c.input);
    assert.equal(built.ok, true);
    assert.deepEqual(built.ok ? built.body : null, c.body);
  });
}

for (const c of golden.accepted) {
  test(`the 202 is read as the backend sends it: ${c.name}`, () => {
    assert.deepEqual(parseAccepted(c.body), c.expect);
  });
}

test("every end status the backend sends is read as itself, and anything else is failed", () => {
  for (const status of golden.end_statuses) assert.equal(parseEnd(JSON.stringify({ status })), status);
  assert.equal(parseEnd(JSON.stringify({ status: "gone" })), "failed");
  assert.equal(parseEnd("not json"), "failed");
});

test("the client's caps never exceed the server's, and the message cap is the same number", () => {
  const s = golden.caps.server;
  assert.equal(flags.MESSAGE_MAX, s.message);
  assert.ok(flags.HISTORY_MAX_ITEMS <= s.history_items, "history items");
  assert.ok(flags.HISTORY_ITEM_MAX <= s.history_item, "history item length");
  assert.ok(flags.HISTORY_MAX_ITEMS * flags.HISTORY_ITEM_MAX <= s.history_total, "history total");
  assert.ok(flags.DIGEST_MAX_BYTES <= s.screen_bytes, "digest bytes");
  assert.ok(flags.ACTIONS_MAX <= s.actions, "actions");
});

test("every closed value the backend sends is read, and one it does not know is not", () => {
  const v = golden.vocab;
  const read = (kind: string, rest: Record<string, unknown>): Record<string, unknown> | null =>
    parseFrame(JSON.stringify({ seq: 1, kind, ...rest })) as Record<string, unknown> | null;
  const answer = (extra: Record<string, unknown>) => ({ blocks: [], suggestions: [], sources: [], notices: [], lang: "en", ...extra });
  for (const phase of v.phases) assert.equal(read("status", { phase })?.phase, phase, phase);
  assert.equal(read("status", { phase: "thinking" }), null);
  for (const notice of v.notices) assert.deepEqual(read("answer", answer({ notices: [notice] }))?.notices, [notice], notice);
  assert.deepEqual(read("answer", answer({ notices: ["not_a_notice"] }))?.notices, []);
  for (const status of v.claim_statuses) {
    const blocks = read("answer", answer({ blocks: [{ text: "t", claims: [{ text: "c", status, source_ids: [] }] }] }))?.blocks as { claims: { status: string }[] }[];
    assert.equal(blocks[0]?.claims[0]?.status, status, status);
  }
  const oneStep = [{ action_id: "leads.view.set", args: { view: "board" }, tier: "T1" }];
  for (const mode of v.intent_modes) assert.equal(read("intent", { mode, steps: oneStep })?.mode, mode, mode);
  assert.equal(read("intent", { mode: "show", steps: oneStep }), null);
  for (const tier of v.step_tiers) {
    const steps = read("intent", { mode: "guide", steps: [{ action_id: "leads.view.set", args: {}, tier }] })?.steps as { tier: string }[] | undefined;
    assert.equal(steps?.[0]?.tier, tier, tier);
  }
});

test("the hostile corpus expands to the same code units as the backend's loader", () => {
  const cases = loadCorpus();
  assert.notEqual(cases, null, "hostile_corpus.json is missing: plan X1 runs after BE0, so a missing corpus is a failure, never a skip");
  const recorded = Object.keys(golden.corpus_sha256).length;
  assert.ok(recorded > 0, "the manifest is not recorded: run the recording test once (plan X1, Task 1, Step 5)");
  let compared = 0;
  for (const c of cases ?? []) {
    const want = golden.corpus_sha256[c.id];
    if (want === undefined) continue; // a template case: only the backend expands those
    assert.equal(digest(c.text), want, c.id);
    compared += 1;
  }
  assert.equal(compared, recorded);
});
```
- [ ] **Step 4: Run both and expect everything but the manifest to pass.** `cd backend && uv run pytest tests/test_agent_wire_golden.py -o addopts="" -p no:warnings -v`: the frame, request, end-status, golden-file, caps, closed-list, static-answer and browser-stub tests pass (9 + 3 + 1 + 1 + 1 + 1 + 1 + 2 = 19), `test_the_corpus_manifest_covers_every_untemplated_case_and_matches_this_side` fails with "the manifest is not recorded", and the recording test is skipped (`19 passed, 1 failed, 1 skipped`). From the repo root `node --test tools/checks/agent/wire_golden.test.ts`: `# pass 21`, `# fail 1` (the corpus test, with the same message) and `# skipped 0`. If any other test fails, stop: either the plan's golden text or one side is wrong, and the failure names which. An `ImportError` for `tests.test_agent_browser` means FE0b Task 3 has not landed in its facade form: stop, plan X1 runs after FE0b.

- [ ] **Step 5: Make the golden's `detail` honest.** The refusal sentence is copied from the BE0 plan's `CHAT_VOCAB["chat_off_topic"]`. If the founder has since approved other wording, change it here and in `vocab.py` in the same sitting; the Python frame test names the mismatch.
- [ ] **Step 6: Record the corpus manifest.** From the repo root: `cd backend && PHIUTO_RECORD_WIRE_GOLDEN=1 uv run pytest tests/test_agent_wire_golden.py::test_record_the_corpus_manifest -o addopts="" -p no:warnings -v`. Expected: `1 passed`, and `corpus_sha256` in the golden file now holds one digest (eight groups of eight hex digits joined by `_`) per untemplated case id (templated cases carry a runtime check digit and only the backend expands them). Only the manifest tail of the file changes (every other line stays exactly as written, running the recorder twice changes nothing, and no `wire_golden.json.tmp` is left beside the file). Then run both suites again: the Python file reports `20 passed, 1 skipped` (the skip is the recorder, and exactly one skip is the bar) and the node file reports `# pass 22`, `# fail 0`, `# skipped 0`.
- [ ] **Step 7: Mutation M1 (the backend renames a frame field).** In the overlay copy, in `backend/phiuto/agent/wire.py` replace `return {"kind": "status", "phase": phase}` with `return {"kind": "status", "stage": phase}`; run `cd backend && uv run pytest tests/test_agent_wire_golden.py -o addopts="" -p no:warnings -v`; expect the `status` case of `test_each_golden_frame_is_exactly_what_the_backend_builds` RED (the projector reads `phase`, finds none and drops the frame) and `test_the_browser_stub_serves_only_frames_the_real_projector_lets_through` RED (it builds `status` through the same function); restore with the inverse `Edit`.
- [ ] **Step 8: Mutation M2 (the client renames the same field).** In the overlay copy, in `frontend/src/app/scout/agent/chatWire.ts` replace `const phase = pick(v.phase, ["checking", "working", "writing"] as const);` with `const phase = pick(v.stage, ["checking", "working", "writing"] as const);`; run `node --test tools/checks/agent/wire_golden.test.ts`; expect RED on `the client parses the frame the backend builds: status` and on `every closed value the backend sends is read, and one it does not know is not`; restore with the inverse `Edit`.
- [ ] **Step 9: Mutation M3 (a golden frame outside the closed list).** In `backend/tests/fixtures/agent/wire_golden.json` (this plan's own file) replace `"kind": "intent", "mode": "guide"` with `"kind": "intent", "mode": "show"`; run both test files; expect RED in both (Python: the built frame does not equal the golden; node: `parseFrame` returns `null` for an unknown mode); restore with the inverse `Edit`.
- [ ] **Step 10: Mutation M4 (a body key the server does not know).** In the same file, in the first request's `body`, replace `"actions": ["leads.view.set"], "lang": "en"}` with `"actions": ["leads.view.set"], "lang": "en", "mode": "x"}`; run both; expect RED in both (Python: the key is outside `BODY_KEYS`; node: the built body does not equal the golden); restore with the inverse `Edit`.
- [ ] **Step 11: Mutation M5 (a corpus digest altered).** Open the golden file, take the first value under `corpus_sha256` and change its first character to a different hex digit; run both files; expect RED in both on the corpus test (the case id is in the message); restore with the inverse `Edit`.
- [ ] **Step 12: Mutation M6 (the client's history cap rises above the server's).** In the overlay copy, in `frontend/src/app/scout/agent/flags.ts` replace `export const HISTORY_ITEM_MAX = 1_024;` with `export const HISTORY_ITEM_MAX = 4_000;`; run the node file; expect RED on `the client's caps never exceed the server's, and the message cap is the same number` and nothing in Python; restore.
- [ ] **Step 13: Mutation M7 (the client forgets a notice code).** In the overlay copy, in `chatWire.ts` replace `"module_stale", "ai_draft"] as const satisfies readonly NoticeCode[]` with `"ai_draft"] as const satisfies readonly NoticeCode[]`; run the node file; expect RED on `every closed value the backend sends is read, and one it does not know is not`; restore.
- [ ] **Step 14: Mutation M8 (the server's action cap rises).** In the overlay copy, in `backend/phiuto/agent/wire.py` replace `ACTIONS_MAX = 64` with `ACTIONS_MAX = 65`; run the Python file; expect RED on `test_the_backends_caps_are_the_goldens` and nothing in node; restore.
- [ ] **Step 15: Mutation M9 (the client stops reading `partial`).** In the overlay copy, in `chatWire.ts` replace `v.partial === true ? { partial: true } : {}` with `{}`; run the node file; expect RED on `the client parses the frame the backend builds: answer cut short`; restore.
- [ ] **Step 16: Mutation M10 (the static answer renames a source key).** In the overlay copy, in `backend/phiuto/knowledge/static.py` (`StaticAnswer.to_wire`) replace `"cls": "own"` with `"klass": "own"`; run the Python file; expect RED on `test_a_static_answer_frame_survives_the_wire_projection` (the projector drops the frame); restore.
- [ ] **Step 17: Mutation M11 (the browser stub stops asking the server's parser).** In the overlay copy, in `backend/tests/test_agent_browser.py` replace `return refused.code` with `return ""`; run the Python file; expect RED on `test_the_browser_stub_judges_a_body_as_the_servers_parser_does`; restore. If FE0b Task 3 spells that line differently, make the equivalent one-line edit (the stub must return the parser's refusal for a body the parser refuses) and say so in the report.
- [ ] **Step 18: Checkpoint.** `cd backend && uv run pytest tests/test_agent_wire_golden.py tests/test_agent_wire.py tests/test_agent_fixtures.py -o addopts="" -p no:warnings -v` green with exactly one skip (the fixture-hygiene tests of BE0 read every file of the fixtures directory, so they cover the golden file for a valid personnummer and for hosts outside `.invalid`; this plan's `test_the_golden_file_is_ascii_and_small` covers ASCII and size); `node --test "tools/checks/agent/*.test.ts"` green with `# skipped 0`. Report the two summary lines and that M1 to M11 were seen red on the owning side. Do not stage or commit.

## Exit gate checklist

- `cd backend && uv run pytest tests/test_agent_wire_golden.py -o addopts="" -p no:warnings -v` prints `20 passed, 1 skipped` (the skip is the recorder).
- `node --test tools/checks/agent/wire_golden.test.ts` prints `# pass 22`, `# fail 0`, `# skipped 0`.
- The Step 18 command (the X1 file with BE0's wire and fixture tests, and any other test file the controller adds) is green with exactly one skip.
- Re-running the recorder leaves `wire_golden.json` byte-identical and no `wire_golden.json.tmp` beside it.
- M1 to M11 were each seen red on the owning side and restored; `git status --short` shows only this plan's three files as new and nothing staged.

**How this task was checked before it was written down.** On 2026-10-07 I ran it in a scratch overlay (not in the real tree, which holds peer edits): the Python half against BE0's code blocks extracted from the BE0 plan, K0a's `limits.py` and `hygiene.py` extracted from the current K0a plan (the closed step labels, such as "Looking in the sales craft notes", come from there) and the rest of K0a and K0's code from the plan authors' scratch trees (K0 is not extractable from its plan), the live backend modules, and a stand-in for FE0b's facade stub written to FE0b's specification; the node half against FE0a's code blocks extracted from the FE0a plan and a copy of `live.ts` carrying `AGENT_FLAG`. Results: Step 4 `19 passed, 1 failed, 1 skipped` and node `# pass 21`, `# fail 1`; after the recorder (tail-only, byte-identical on a second run, no temporary file left) `20 passed, 1 skipped` and node `# pass 22`, `# skipped 0`; the Step 18 trio green with exactly one skip (the numbers of other plans' files change as those plans grow, so none is stated; the X1 file alone is `20 passed, 1 skipped`). All 34 untemplated corpus cases digest identically in Python and Node. M1 to M11 each turned red on the side that owns it (M1 also reddened the stub's frame test, as Step 7 says) and restoring returned both suites to green. The original version of this plan stayed green against six one-sided drift mutants (a client cap above the server's, a notice code added or dropped on one side, `act` unread, `partial` dropped, a server action cap raised); the caps, closed-list and frame additions catch all six. This proves the task's own text works against the plans' code, not the real tree.
